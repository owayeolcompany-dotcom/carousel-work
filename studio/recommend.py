"""오늘의 추천 소재: 계정 주제로 방송 뉴스 인기 영상을 찾되, 쓴 소재는 뺀다 (볼케이노킷 경유)."""
from __future__ import annotations

from . import frames, kit, pipeline


def age_days(published: str) -> float | None:
    """«7 hours ago», «3 weeks ago», «Streamed 2 days ago» 같은 글을 날 수로."""
    import re
    m = re.search(r"(\d+)\s*(minute|hour|day|week|month|year)", published or "")
    if not m:
        return None
    return int(m.group(1)) * {"minute": 1 / 1440, "hour": 1 / 24, "day": 1, "week": 7, "month": 30, "year": 365}[m.group(2)]


def recommend(topic: str, limit: int = 12, by_views: bool = True, min_views: int = 0, max_len: int = 900,
              months: int = 0, exclude: list[str] | tuple = ()) -> list[dict]:
    """by_views=False 면 검색 관련도 순서를 그대로 둔다(인스타 소재로 찾을 때).
    min_views·max_len(초)·months·exclude 는 자동제작 «찾아올 영상 조건»."""
    rows = []
    seen = set()
    for q in (topic + " 뉴스", topic):
        for r in kit.youtube_search(q, 30):
            vid = (r.get("url") or "").rsplit("=", 1)[-1]
            if vid in seen or not frames.is_news(r):
                continue
            if not 60 <= (r.get("duration") or 0) <= max_len:
                continue
            if int(r.get("views") or 0) < min_views:
                continue
            age = age_days(r.get("published", ""))
            if months and age is not None and age > months * 30:
                continue
            if any(w and w in (r.get("title") or "") for w in exclude):
                continue
            if len(__import__("re").findall(r"[가-힣]", r.get("title") or "")) < 5:
                continue                      # 한국어 영상만
            if pipeline.used_before(vid):
                continue
            seen.add(vid)
            rows.append(dict(url=r["url"], title=r.get("title", ""), channel=r.get("author", ""),
                             views=int(r.get("views") or 0)))
    if by_views:
        rows.sort(key=lambda x: -x["views"])
    return rows[:limit]


# ---------- 인스타 핫한 소재 (탭별) ----------
INSTA_TABS = [
    ("생활꿀팁", ("생활꿀팁", "살림꿀팁")),
    ("돈·재테크", ("재테크", "돈모으기")),
    ("건강", ("건강정보", "건강꿀팁")),
    ("연예·이슈", ("연예뉴스", "이슈")),
    ("요리", ("간단요리", "자취요리")),
    ("육아", ("육아꿀팁", "육아정보")),
]


def insta_hot(keywords: tuple[str, ...] | list[str], limit: int = 12, days: int = 60) -> list[dict]:
    """인스타 릴스 중 최근 잘 터진 것. 최근 days 일 안의 것을 먼저, 조회수 순."""
    import time
    rows, seen = [], set()
    now = time.time()
    for kw in keywords:
        for r in kit.search(kw, "instagram", 30):
            rid = r.get("id") or r.get("url")
            if not rid or rid in seen or pipeline.used_before(rid):
                continue
            seen.add(rid)
            try:
                age = (now - time.mktime(time.strptime(r.get("published") or "", "%Y-%m-%d"))) / 86400
            except ValueError:
                age = 9999
            title = (r.get("title") or r.get("text") or "").split("\n")[0].strip()
            rows.append(dict(url=r.get("url", ""), title=title or "(제목 없음)", channel="@" + (r.get("author") or ""),
                             views=int(r.get("views") or 0), likes=int(r.get("likes") or 0), age=age,
                             text=r.get("text") or "", insta=True))
    fresh = [r for r in rows if r["age"] <= days]
    pool = fresh if len(fresh) >= 4 else rows
    pool.sort(key=lambda x: -x["views"])
    return pool[:limit]


def topic_words(text: str) -> str:
    """인스타 글에서 유튜브로 찾을 짧은 검색어를 뽑는다(해시태그·이모지 제거)."""
    import re
    first = text.split("\n")[0]
    first = re.sub(r"#\S+|@\S+|[ㄱ-ㅎㅏ-ㅣ]+|[^\w\s가-힣]", " ", first)
    words = [w for w in first.split() if len(w) > 1][:5]
    return " ".join(words)
