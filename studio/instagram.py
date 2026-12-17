"""인스타 공식 API(Instagram API with Instagram Login)로 캐러셀을 컴퓨터에서 바로 올린다.

순서: 그림을 잠깐 공개 주소에 올림 → 그림마다 «캐러셀 조각» 만들기 → 묶음 만들기(설명글 포함) → 게시.
인스타 API 는 그림 파일을 직접 받지 않고 «인터넷 주소»로만 받기 때문에 잠깐 쓰는 공개 보관소를 거친다.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Callable

API = "https://graph.instagram.com/v23.0"
HOST = "https://litterbox.catbox.moe/resources/internals/api.php"  # 잠깐 보관(1시간 뒤 자동 삭제)
MAX_ITEMS = 10          # 공식 API 캐러셀 최대 장수
MAX_CAPTION = 2200      # 설명글 최대 글자 수
MAX_TAGS = 30           # 해시태그 최대 개수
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


def _multipart(url: str, fields: list[tuple[str, str]], file_field: str, data: bytes) -> bytes:
    b = uuid.uuid4().hex
    parts = [f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields]
    parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{uuid.uuid4().hex}.jpg"\r\n'
                 f'Content-Type: image/jpeg\r\n\r\n'.encode() + data + b"\r\n")
    parts.append(f"--{b}--\r\n".encode())
    req = urllib.request.Request(url, data=b"".join(parts), method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={b}",
                                          "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def _litterbox(data: bytes) -> str:
    return _multipart(HOST, [("reqtype", "fileupload"), ("time", "1h")], "fileToUpload", data).decode().strip()


def _uguu(data: bytes) -> str:
    return json.loads(_multipart("https://uguu.se/upload", [], "files[]", data))["files"][0]["url"]


def _tmpfiles(data: bytes) -> str:
    url = json.loads(_multipart("https://tmpfiles.org/api/v1/upload", [], "file", data))["data"]["url"]
    return url.replace("tmpfiles.org/", "tmpfiles.org/dl/", 1).replace("http://", "https://", 1)


IMAGE_HOSTS = (_litterbox, _uguu, _tmpfiles)   # 앞의 곳이 막히면 다음 곳으로 (모두 잠깐만 보관)


def host_image(path: Path) -> str:
    """그림을 잠깐 쓰는 공개 주소에 올리고 주소를 돌려준다."""
    data, errs = path.read_bytes(), []
    for host in IMAGE_HOSTS:
        try:
            url = host(data)
        except (urllib.error.URLError, ValueError, KeyError, IndexError) as exc:
            errs.append(f"{host.__name__.strip('_')}: {exc}")
            continue
        if url.startswith("https://"):
            return url
        errs.append(f"{host.__name__.strip('_')}: {url[:60]}")
    raise UploadError("그림 임시 보관에 실패했어요. 잠시 뒤 다시 해 주세요. (" + " / ".join(errs) + ")")


def make_caption(text: str) -> str:
    """설명글을 인스타 규칙(2200자 · 해시태그 30개)에 맞춘다."""
    words, tags = [], 0
    for w in text.split(" "):
        if w.lstrip("\n").startswith("#"):
            tags += 1
            if tags > MAX_TAGS:
                continue
        words.append(w)
    return " ".join(words).strip()[:MAX_CAPTION]


def _wait_ready(cid: str, token: str) -> None:
    end = time.time() + WAIT_LIMIT_S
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


def publish_carousel(folder: Path, token: str, say: Callable[[str], None] = lambda m: None) -> str:
    """결과 폴더의 캐러셀을 올리고 게시물 주소를 돌려준다. 올린 기록은 폴더에 남긴다."""
    token = token.strip()
    done = folder / "인스타_업로드.json"
    if done.is_file():
        return json.loads(done.read_text("utf-8")).get("permalink", "")
    files = carousel_files(folder)
    if len(files) < 2:
        raise UploadError("캐러셀은 그림이 2장 이상 있어야 올릴 수 있어요.")
    me = whoami(token)
    uid = me["user_id"]
    cap_file = folder / "설명글.txt"
    caption = make_caption(cap_file.read_text("utf-8")) if cap_file.is_file() else ""
    children = []
    for i, f in enumerate(files, 1):
        say(f"그림 올리는 중… ({i}/{len(files)})")
        url = host_image(f)
        r = _call("POST", f"{API}/{uid}/media", {"image_url": url, "is_carousel_item": "true", "access_token": token})
        children.append(r["id"])
    for i, cid in enumerate(children, 1):
        say(f"인스타가 그림을 받는 중… ({i}/{len(children)})")
        _wait_ready(cid, token)
    say("캐러셀로 묶는 중…")
    r = _call("POST", f"{API}/{uid}/media", {"media_type": "CAROUSEL", "children": ",".join(children),
                                             "caption": caption, "access_token": token})
    _wait_ready(r["id"], token)
    say("게시하는 중…")
    pub = _call("POST", f"{API}/{uid}/media_publish", {"creation_id": r["id"], "access_token": token})
    link = _call("GET", f"{API}/{pub['id']}", {"fields": "permalink", "access_token": token}).get("permalink", "")
    done.write_text(json.dumps({"media_id": pub["id"], "permalink": link, "account": me.get("username"),
                                "time": time.strftime("%Y-%m-%d %H:%M")}, ensure_ascii=False, indent=1), "utf-8")
    return link
