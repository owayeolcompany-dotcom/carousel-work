"""오늘의 추천 소재: 계정 주제로 방송 뉴스 인기 영상을 찾되, 쓴 소재는 뺀다 (볼케이노킷 경유)."""
from __future__ import annotations

from . import frames, kit, pipeline


def recommend(topic: str, limit: int = 12) -> list[dict]:
    rows = []
    seen = set()
    for q in (topic + " 뉴스", topic):
        for r in kit.youtube_search(q, 30):
            vid = (r.get("url") or "").rsplit("=", 1)[-1]
            if vid in seen or not frames.is_news(r):
                continue
            if not 60 <= (r.get("duration") or 0) <= 900:
                continue
            if pipeline.used_before(vid):
                continue
            seen.add(vid)
            rows.append(dict(url=r["url"], title=r.get("title", ""), channel=r.get("author", ""),
                             views=int(r.get("views") or 0)))
    rows.sort(key=lambda x: -x["views"])
    return rows[:limit]
