"""소재 영상: 정보와 대본 재료(자막 또는 같은 소식 기사 본문). 모두 볼케이노킷 경유."""
from __future__ import annotations

import re
from pathlib import Path

from . import kit


class SourceError(RuntimeError):
    pass


def video_id(url: str) -> str:
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})", url or "")
    if m:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", (url or "").strip()):
        return url.strip()
    raise SourceError("유튜브 링크를 알아볼 수 없어요.")


def meta(vid: str) -> dict:
    r = kit._post("/tikhub", {"op": "youtube_details", "args": {"video_id": vid, "language_code": "ko-KR"}}, timeout=120)
    d = (r or {}).get("data") or {}
    if not r.get("ok") or not d.get("title"):
        raise SourceError("영상 정보를 못 읽었어요: " + str(r.get("err") or "")[:200])
    return dict(id=vid, title=d.get("title", ""), channel=d.get("author", ""), description=d.get("description", ""),
                duration=int(float(d.get("length_seconds") or 0)), view_count=d.get("view_count"))


def _clean(t: str) -> str:
    t = re.sub(r"\[[^\]]*\]|\([^)]*\)|/.*$", " ", t)
    return re.sub(r"\s+", " ", t).strip(" .'\"")


def material(info: dict, work: Path, say=lambda m: None) -> str:
    """대본 재료. 자막이 있으면 자막, 없으면 같은 소식을 다룬 기사 본문(볼케이노킷 구글 검색)."""
    cache = work / "재료.txt"
    if cache.is_file() and cache.stat().st_size > 200:
        return cache.read_text("utf-8")
    say("영상 자막 확인 중 (볼케이노킷)")
    text = kit.transcript(info["id"])
    if len(text) >= 300:
        body = "[영상 자막]\n" + text
    else:
        say("자막이 없어서 같은 소식을 다룬 기사를 찾는 중 (볼케이노킷)")
        queries = [_clean(info["title"])]
        for line in (info.get("description") or "").splitlines():
            m = re.match(r"\s*\d{1,2}:\d{2}(?::\d{2})?\s+(.+)", line)
            if m:
                queries.append(_clean(m.group(1)))
        parts, seen = [], set()
        for q in queries[:5]:
            if not q:
                continue
            say(f"기사 읽는 중: {q[:30]}")
            r = kit._post("/research", {"query": q, "top_n": 3, "hl": "ko", "max_chars": 2500}, timeout=150)
            for s in ((r.get("v") or {}).get("summaries") or []):
                u = s.get("url", "")
                if "youtube.com" in u or "instagram.com" in u or u in seen:
                    continue
                seen.add(u)
                ex = (s.get("excerpt") or "").strip()
                if len(ex) > 200:
                    parts.append(f"[기사] {s.get('title', '')}\n출처: {u}\n{ex}")
        body = "[영상 설명]\n" + (info.get("description") or "") + "\n\n" + "\n\n".join(parts)
        if not parts:
            raise SourceError("이 영상은 자막이 없고, 같은 소식을 다룬 기사도 찾지 못했어요. 다른 영상을 골라 주세요.")
    cache.write_text(body, "utf-8")
    return body
