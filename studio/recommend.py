"""오늘의 추천 소재: 계정 주제로 방송 뉴스 인기 영상을 찾되, 쓴 소재는 뺀다 (볼케이노킷 경유)."""
from __future__ import annotations

from . import frames, kit, pipeline


def age_days(published: str) -> float | None:
    """«7 hours ago», «3 weeks ago», «Streamed 2 days ago» 같은 글을 날 수로."""
    import re
    unit = {"minute": 1 / 1440, "hour": 1 / 24, "day": 1, "week": 7, "month": 30, "year": 365,
            "분": 1 / 1440, "시간": 1 / 24, "일": 1, "주": 7, "개월": 30, "달": 30, "년": 365}
    m = re.search(r"(\d+)\s*(minute|hour|day|week|month|year|분|시간|일|주|개월|달|년)", published or "")
    if not m:
        return None
    return int(m.group(1)) * unit[m.group(2)]


def recommend(topic: str, limit: int = 12, by_views: bool = True, min_views: int = 0, max_len: int = 900,
              months: int = 0, exclude: list[str] | tuple = (), news_only: bool = True, korean_only: bool = True,
              max_days: float = 0, queries: list[str] | tuple = ()) -> list[dict]:
    """by_views=False 면 검색 관련도 순서를 그대로 둔다(인스타 소재로 찾을 때).
    min_views·max_len(초, 0 = 제한 없음)·months·exclude 는 자동제작 «찾아올 영상 조건».
    news_only=False 면 방송 뉴스가 아닌 영상·쇼츠도 소재(이야기)로 쓴다(사진은 따로 고른다)."""
    import re
    rows = []
    seen = set()
    for q in (queries or ((topic + " 뉴스", topic) if news_only else (topic,))):
        for r in kit.youtube_search(q, 30):
            vid = (r.get("url") or "").rsplit("=", 1)[-1]
            if vid in seen or (news_only and not frames.is_news(r)):
                continue
            dur = r.get("duration") or 0
            if (max_len and dur > max_len) or (news_only and dur < 60):
                continue
            if int(r.get("views") or 0) < min_views:
                continue
            age = age_days(r.get("published", ""))
            if months and age is not None and age > months * 30:
                continue
            if max_days and (age is None or age > max_days):
                continue
            hay = (r.get("title") or "") + " " + (r.get("author") or "")
            if any(w and w in hay for w in exclude):
                continue
            if korean_only and len(re.findall(r"[가-힣]", r.get("title") or "")) < 5:
                continue
            if pipeline.used_before(vid):
                continue
            seen.add(vid)
            rows.append(dict(url=r["url"], title=r.get("title", ""), channel=r.get("author", ""),
                             views=int(r.get("views") or 0), seconds=dur))
    if by_views:
        rows.sort(key=lambda x: -x["views"])
    return rows[:limit]


# ---------- 자동제작: 소재 기준으로 찾기 (12시간 후보 기억 · 12시간에 새 검색 3번까지) ----------
CACHE_H = 12
MAX_SEARCH = 3


def _cache_file():
    return pipeline.DATA / "후보.json"


def _load_cache() -> dict:
    import json
    f = _cache_file()
    return json.loads(f.read_text("utf-8")) if f.is_file() else {}


def _save_cache(c: dict) -> None:
    import json
    f = _cache_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(c, ensure_ascii=False, indent=1), "utf-8")


def search_words(criterion: str, kind: str = "both", tags: str = "") -> list[str]:
    """소재 기준 문장을 유튜브 검색어 3~5개로 바꾼다 (AI · 같은 기준은 다시 묻지 않음)."""
    from . import ai
    c = _load_cache()
    key = f"words|{criterion}|{kind}|{tags}"
    if c.get(key):
        return c[key]
    k = {"story": "실제로 있었던 일 이야기(사연)만", "info": "꿀팁·상식·법률 같은 알려 주는 내용(정보)만"}.get(kind, "사연과 정보 둘 다")
    d = ai.ask_json(f"""유튜브에서 아래 [소재 기준]에 맞는, 조회수가 잘 나온 한국어 쇼츠·영상을 찾을 검색어를 만든다.
[소재 기준] {criterion}
[소재 종류] {k}
[꼭 찾아볼 해시태그] {tags or '없음 — 기준을 보고 알아서'}
검색어는 한국어 2~4낱말, 서로 다른 각도로 4개. 해시태그가 있으면 «#태그» 형태 검색어를 먼저 넣는다.
JSON: {{"words":["",""]}}""", timeout=180)
    words = [w.strip() for w in d.get("words", []) if str(w).strip()][:5] or [criterion]
    c[key] = words
    _save_cache(c)
    return words


def find(criterion: str, cond: dict, say=lambda m: None) -> dict:
    """소재 기준에 맞는 안 쓴 영상 하나. 12시간 안에 찾아 둔 후보에서 먼저 고르고, 없을 때만 새로 검색한다."""
    import time
    c = _load_cache()
    key = "rows|" + criterion + "|" + "|".join(f"{k}={cond.get(k)}" for k in sorted(cond))
    ent = c.get(key) or {"t": 0, "searches": [], "rows": []}
    now = time.time()
    ent["searches"] = [t for t in ent["searches"] if now - t < CACHE_H * 3600]
    fresh = now - ent["t"] < CACHE_H * 3600
    rows = [r for r in ent["rows"] if not pipeline.used_before(r["url"].rsplit("=", 1)[-1], r.get("title", ""))] if fresh else []
    if not rows:
        if len(ent["searches"]) >= MAX_SEARCH:
            raise pipeline.Stop(f"같은 소재 기준으로 12시간에 {MAX_SEARCH}번까지만 새로 찾아요(유튜브가 막지 않게). "
                                "소재 기준을 바꾸거나 몇 시간 뒤 다시 해 주세요.")
        words = search_words(criterion, cond.get("kind", "both"), cond.get("tags", ""))
        say("유튜브에서 소재 찾는 중: " + ", ".join(words))
        ex = [w.strip() for w in str(cond.get("exclude") or "").split(",") if w.strip()]
        rows = recommend(criterion, limit=40, min_views=int(cond.get("min_views") or 0), max_len=int(cond.get("max_sec") or 0),
                         months=int(cond.get("months") or 0), exclude=ex, news_only=False,
                         korean_only=bool(cond.get("korean_only")), queries=words)
        ent = {"t": now, "searches": ent["searches"] + [now], "rows": rows}
        c[key] = ent
        _save_cache(c)
    if not rows:
        lower = max(0, int(cond.get("min_views") or 0) // 10)
        raise pipeline.Stop("소재 기준에 맞는 영상이 없었어요. «자동제작»의 찾아올 영상 조건을 낮춰 보세요"
                            + (f" (조회수 조건을 {lower // 10000}만 이상으로 낮추면 후보가 늘어요)." if lower else "."))
    return rows[0]


# ---------- 자동제작: 요즘 이슈 + 커뮤니티 ----------
def find_issue(field: str, custom: str, sites: list[str], exclude: list[str], say=lambda m: None, react: bool = True) -> dict:
    """유튜브 뉴스에서 최근 48시간 조회수 높은 이슈 + 커뮤니티 인기글 중, 고른 분야에서 지금 화제인 것 하나.

    custom(직접 정한 이슈)이 있으면 그 이슈만 쓴다. 유튜브 주소이거나 react=False(넣은 글 그대로)면 그 주소를 그대로,
    기사·웹 글 주소면 그 글의 이슈(제목)를 주 소재로 잡아 그 안의 이야기를 찾는다."""
    import re
    from . import ai, community
    c = custom.strip()
    if c.startswith("http"):
        if re.search(r"youtu\.?be", c) or not react:
            return {"url": c, "title": c, "issue": c}
        say("넣은 기사를 읽고 주 소재를 잡는 중")
        import hashlib
        work = pipeline.DATA / "작업" / ("_이슈글_" + hashlib.md5(c.encode("utf-8")).hexdigest()[:10])   # 주소마다 따로 (다른 글 재료가 섞이지 않게)
        work.mkdir(parents=True, exist_ok=True)
        info, _ = community.material(c, work, say)
        c = (info.get("title") or "").strip()
        if not c:
            return {"url": custom.strip(), "title": custom.strip(), "issue": custom.strip()}
    custom = c
    topic = custom or field.strip() or "사회"
    say(f"«{topic}» 유튜브 뉴스 이슈 찾는 중 (최근 48시간)")
    news = recommend(topic, limit=15, max_len=0, exclude=exclude, max_days=2 if not custom.strip() else 30)
    cands = [dict(url=r["url"], title=r["title"], where=f"유튜브 뉴스 · 조회수 {r['views']:,}") for r in news]
    if sites:
        say("커뮤니티 인기글 모으는 중")
        try:
            for r in community.hot(sites, 6, exclude, say):
                if not pipeline.used_before(community.post_id(r["url"]), r["title"]):
                    cands.append(dict(url=r["url"], title=r["title"], where=r["site"]))
        except kit.KitError as exc:     # 커뮤니티를 못 읽어도 뉴스 후보로는 고를 수 있다 — 화면에 알린다
            say(f"커뮤니티 인기글을 못 읽었어요: {exc}")
    if not cands:
        raise pipeline.Stop(f"«{topic}» 분야에서 지금 화제인 이슈를 못 찾았어요. 분야를 바꾸거나 직접 정한 이슈를 적어 주세요.")
    say("AI가 지금 가장 화제인 이슈를 고르는 중")
    d = ai.ask_json(f"""아래 후보 가운데 [{topic}] 분야에서 지금 가장 화제이고, 인스타 캐러셀(누가 누구와 무슨 일인지가 분명한 이야기)로
만들기 좋은 것 하나를 고른다. 실존 인물의 확인 안 된 범죄·비리 주장만 있는 것은 고르지 않는다.
{chr(10).join(f"{i}. [{c['where']}] {c['title']}" for i, c in enumerate(cands[:40]))}
JSON: {{"no":0,"issue":"주 소재 — 누구와 누구의 무슨 일인지 한 줄"}}""", timeout=240)
    i = int(d.get("no", 0))
    pick = cands[i] if 0 <= i < len(cands) else cands[0]
    pick["issue"] = d.get("issue") or pick["title"]
    return pick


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


LIKE = """아래 유튜브 쇼츠가 어떤 종류의 소재인지 한 문장으로 적어라. 특정 사람·장소·날짜 이름은 빼고, 같은 종류의 다른 영상을
유튜브에서 찾을 때 쓸 «소재 기준»이 되게 쓴다(예: «조회수 잘 나온 동물 구조 감동 실화», «외국인이 한국 생활에 놀라는 이야기»).
[제목] {title}
[채널] {channel}
[설명] {desc}
JSON: {{"criterion":""}}"""


def criterion_from(url: str) -> str:
    """«이 영상 같은 소재로» — 예시 영상이 어떤 종류의 소재인지 AI가 한 줄로 적는다 (영상 정보는 볼케이노킷 경유)."""
    from . import ai, source
    info = source.meta(source.video_id(url))
    d = ai.ask_json(LIKE.format(title=info["title"], channel=info["channel"], desc=(info["description"] or "")[:600]), timeout=180)
    text = str((d or {}).get("criterion") or "").strip() if isinstance(d, dict) else ""
    if not text:
        raise pipeline.Stop("AI가 소재 종류를 적지 못했어요. 다시 눌러 주세요.")
    return text
