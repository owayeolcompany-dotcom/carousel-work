"""인스타 공식 API(Instagram API with Instagram Login)로 캐러셀을 컴퓨터에서 바로 올린다.

순서: 내 PC 터널로 그림 주소를 잠깐 엶 → 그림마다 «캐러셀 조각» 만들기 → 묶음 만들기(설명글 포함) → 게시 → 터널 닫기.
인스타 API 는 그림 파일을 직접 받지 않고 «인터넷 주소»로만 받기 때문에, 남의 보관소 대신 내 PC 터널(tunnel.py)을 쓴다.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

from .tunnel import Tunnel, TunnelError

API = "https://graph.instagram.com/v23.0"
MAX_ITEMS = 10          # 공식 API 캐러셀 최대 장수
MAX_CAPTION = 2200      # 설명글 최대 글자 수
MAX_TAGS = 5            # 해시태그는 5개까지만 올린다 (설명서 규칙)
WAIT_LIMIT_S = 180      # 조각 준비 기다리는 최대 시간


class UploadError(Exception):
    pass


def _call(method: str, url: str, params: dict | None = None, timeout: int = 60) -> dict:
    data = None
    if params:
        enc = urllib.parse.urlencode(params)
        if method == "GET":
            url += ("&" if "?" in url else "?") + enc
        else:
            data = enc.encode()
    req = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            msg = json.loads(body).get("error", {}).get("message", body)
        except ValueError:
            msg = body
        raise UploadError(_easy(msg)) from None
    except urllib.error.URLError as exc:
        raise UploadError(f"인터넷 연결을 확인해 주세요 ({exc.reason})") from None


def _easy(msg: str) -> str:
    low = msg.lower()
    if any(w in low for w in ("access token", "session has expired", "oauth", "decrypt", "invalid token")):
        return "연결 열쇠(토큰)가 틀렸거나 기한이 지났어요. 설정에서 새 토큰을 넣어 주세요."
    if "rate limit" in low or ("limit" in low and "post" in low):
        return "오늘 올릴 수 있는 개수(하루 100개)를 넘었어요. 내일 다시 해 주세요."
    if "media" in low and "url" in low:
        return "그림 주소를 인스타가 못 읽었어요. 잠시 뒤 다시 올려 주세요."
    return msg


def whoami(token: str) -> dict:
    """토큰 확인. {'user_id':…, 'username':…}"""
    if not token.strip():
        raise UploadError("설정에 인스타 연결 열쇠(토큰)를 먼저 넣어 주세요.")
    return _call("GET", f"{API}/me", {"fields": "user_id,username", "access_token": token.strip()})


def refresh_token(token: str) -> str:
    """60일짜리 토큰을 다시 60일로 늘린다 (만든 지 24시간 지난 토큰만 가능)."""
    r = _call("GET", "https://graph.instagram.com/refresh_access_token",
              {"grant_type": "ig_refresh_token", "access_token": token.strip()})
    return r.get("access_token", token)


def make_caption(text: str) -> str:
    """설명글을 규칙(2200자 · 해시태그 5개)에 맞춘다."""
    words, tags = [], 0
    for w in text.split(" "):
        if w.lstrip("\n").startswith("#"):
            tags += 1
            if tags > MAX_TAGS:
                continue
        words.append(w)
    return " ".join(words).strip()[:MAX_CAPTION]


def _wait_ready(cid: str, token: str, limit: int = WAIT_LIMIT_S) -> None:
    end = time.time() + limit
    while time.time() < end:
        st = _call("GET", f"{API}/{cid}", {"fields": "status_code", "access_token": token}).get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise UploadError("인스타가 그림을 받지 못했어요. 다시 올려 주세요.")
        time.sleep(3)
    raise UploadError("인스타 준비가 너무 오래 걸려요. 잠시 뒤 다시 올려 주세요.")


def carousel_files(folder: Path) -> list[Path]:
    return sorted(folder.glob("[0-9][0-9]_*.jpg"))[:MAX_ITEMS]


def publish(post, token: str, say: Callable[[str], None] = lambda m: None, test: bool = False) -> str:
    """PC 업로드 — 게시물(posts.Post: 사진 2~10장 캐러셀 또는 릴스 영상 하나)을 공식 API 로 올린다.

    test=True 면 인스타에 조각까지 넘기고 «게시» 직전에 멈춘다(올라가지 않음). 돌려주는 값: 게시물 주소 또는 «시험 성공».
    """
    token = token.strip()
    me = whoami(token)
    uid = me["user_id"]
    caption = make_caption(post.caption) if post.caption else ""
    files = [post.video] if post.reels else [f for f in post.images if f.suffix.lower() in (".jpg", ".jpeg")][:MAX_ITEMS]
    if not post.reels and len(files) < 2:
        raise UploadError("캐러셀은 JPG 사진이 2장 이상 있어야 올릴 수 있어요.")
    try:
        with Tunnel(files, say) as t:
            if post.reels:
                say("① 영상을 인스타로 넘기는 중")
                r = _call("POST", f"{API}/{uid}/media", {"media_type": "REELS", "video_url": t.urls[0], "caption": caption,
                                                         "access_token": token})
                say("② 인스타가 영상을 처리하는 중 (몇 분 걸릴 수 있어요)")
                _wait_ready(r["id"], token, limit=900)
                cid = r["id"]
            else:
                children = []
                for i, url in enumerate(t.urls, 1):
                    say(f"① 사진 {len(files)}장을 넣는 중 ({i}/{len(files)})")
                    children.append(_call("POST", f"{API}/{uid}/media", {"image_url": url, "is_carousel_item": "true",
                                                                          "access_token": token})["id"])
                for c in children:
                    _wait_ready(c, token)
                say("② 설명글 쓰고 캐러셀로 묶는 중")
                r = _call("POST", f"{API}/{uid}/media", {"media_type": "CAROUSEL", "children": ",".join(children),
                                                         "caption": caption, "access_token": token})
                _wait_ready(r["id"], token)
                cid = r["id"]
    except TunnelError as exc:
        raise UploadError(str(exc)) from None
    if test:
        return "✅ 시험 성공 (게시 직전에 멈췄어요 — 올라가지 않았어요)"
    say("공유 누름: " + post.name)
    pub = _call("POST", f"{API}/{uid}/media_publish", {"creation_id": cid, "access_token": token})
    return _call("GET", f"{API}/{pub['id']}", {"fields": "permalink", "access_token": token}).get("permalink", "")
