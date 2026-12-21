"""요즘 이슈 + 커뮤니티 — 국내 커뮤니티 인기글을 모아 캐러셀 소재로 쓴다.

모든 접속은 볼케이노킷 크롬 탭 하나(kit.Tab)로만 한다. 글 목록 → 글 본문 → 같은 소식 기사(사실 확인)까지.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from . import kit

# 이름, 인기글 목록 주소, 글 주소 모양, 본문 칸(앞에서부터 찾는다)
SITES = {
    "네이트판": ("https://pann.nate.com/talk/ranking", r"pann\.nate\.com/talk/\d{6,}$", ["#contentArea", ".posting"]),
    "더쿠": ("https://theqoo.net/hot", r"theqoo\.net/hot/\d{8,}$", [".xe_content", "article"]),
    "에펨코리아": ("https://www.fmkorea.com/best", r"fmkorea\.com/best/\d{6,}$", [".xe_content", "article"]),
    "디시 실베": ("https://gall.dcinside.com/board/lists/?id=dcbest", r"board/view/\?id=dcbest&no=\d+", [".write_div", ".writing_view_box"]),
    "루리웹": ("https://bbs.ruliweb.com/best/humor_only", r"ruliweb\.com/best/board/\d+/read/\d+", [".view_content", ".board_main_view"]),
    "인스티즈": ("https://www.instiz.net/pt", r"instiz\.net/pt/\d+", ["#memo_content_1", ".memo_content"]),
    "클리앙": ("https://www.clien.net/service/group/clien_all?od=T33", r"clien\.net/service/board/park/\d+", [".post_article", ".post_content"]),
    "뽐뿌": ("https://www.ppomppu.co.kr/hot.php", r"ppomppu\.co\.kr/zboard/(?:view|zboard)\.php\?id=(?:freeboard|issue|humor)&no=\d+", ["td.board-contents", ".board-contents", "#realArticleView"]),
    "보배드림": ("https://m.bobaedream.co.kr/board/new_writing/best", r"bobaedream\.co\.kr/board/bbs_view/best/\d+", [".article-body", ".content02", "article"]),
}

LIST_JS = """(()=>{const o=[];document.querySelectorAll('a[href]').forEach(a=>{const t=(a.innerText||'').trim().replace(/\\s+/g,' ');if(t.length>=6&&t.length<=120)o.push([t,a.href])});return JSON.stringify(o.slice(0,500))})()"""

BODY_JS = """((sels)=>{for(const s of sels){const e=document.querySelector(s);if(e)return JSON.stringify({t:document.title,b:e.innerText.trim().slice(0,6000),i:[...e.querySelectorAll('img')].map(x=>x.src).filter(Boolean).slice(0,20)})}
let best=null,n=0;document.querySelectorAll('article,div,td').forEach(e=>{if(/comment|reply|cmt|recommend|side|header|footer|nav|menu|chart|hot|list/i.test((e.id||'')+' '+e.className))return;const l=(e.innerText||'').length-60*e.querySelectorAll('a').length;if(l>n&&l<20000){n=l;best=e}});
return JSON.stringify({t:document.title,b:best?best.innerText.trim().slice(0,6000):'',i:[]})})"""

# 공지·광고·이벤트처럼 소재가 아닌 글
_SKIP = re.compile(r"공지|필독|이용 ?규칙|이벤트|광고|쿠폰|룰렛|정답|당첨|규정|안내|할인|무배|선물하기|\(가격다양\)")


def _clean(site: str, title: str) -> str:
    t = re.sub(r"\s*\[\d+\]\s*$", "", title)                        # 에펨 댓글 수
    t = re.sub(r"^\[[^\]]{1,6}갤\]\s*", "", t)                       # 디시 갤 이름
    t = re.sub(r"^(모공|새로운소식|사는얘기)\s+", "", t)                # 클리앙 게시판 이름
    t = re.split(r"\s+(이미지|동영상|모바일)\s+", t)[0]                  # 보배 꼬리표
    t = re.sub(r"\s*\(\d+\)\s*$|\s+\d+(\s+\d+)?$", "", t)              # 끝에 붙은 댓글 수
    if site == "루리웹":
        t = re.sub(r"^\d{1,2}\s+", "", t)                               # 순위 번호
    if site == "인스티즈":
        t = re.sub(r"^\d+\s+", "", t)
        t = re.sub(r"(?<=[^\d\s.])\d{1,4}$", "", t)                     # 끝에 붙은 댓글 수
    return t.strip()


def hot(sites: list[str] | None = None, per_site: int = 10, exclude: list[str] | None = None, say=lambda m: None) -> list[dict]:
    """커뮤니티 인기글 목록. [{site, title, url}]"""
    ex = [w for w in (exclude or []) if w]
    out, seen = [], set()
    with kit.Tab() as tab:
        for name in sites or list(SITES):
            if name not in SITES:
                continue
            url, pat, _ = SITES[name]
            say(f"{name} 인기글 읽는 중")
            try:
                tab.go(url, 2500)
                rows = json.loads(tab.run(LIST_JS) or "[]")
            except (kit.KitError, ValueError) as exc:
                say(f"{name} 못 읽음: {exc}")
                continue
            n = 0
            for title, href in rows:
                if not re.search(pat, href) or href in seen:
                    continue
                t = _clean(name, title)
                if len(re.findall(r"[가-힣A-Za-z]", t)) < 5 or _SKIP.search(t) or any(w in t for w in ex):
                    continue
                seen.add(href)
                out.append(dict(site=name, title=t, url=href))
                n += 1
                if n >= per_site:
                    break
    return out


def site_of(url: str) -> str:
    for name, (_, pat, _) in SITES.items():
        if re.search(pat, url or ""):
            return name
    return ""


def is_community(url: str) -> bool:
    return bool(site_of(url))


def post_id(url: str) -> str:
    return "c" + hashlib.md5(url.encode("utf-8")).hexdigest()[:10]


def read_post(url: str) -> dict:
    """글 제목·본문. {title, body, site}"""
    name = site_of(url)
    sels = SITES[name][2] if name else ["article"]
    with kit.Tab() as tab:
        tab.go(url, 2500)
        d = json.loads(tab.run(BODY_JS + "(" + json.dumps(sels) + ")") or "{}")
    title = re.sub(r"\s*[-|:]\s*(네이트 판|더쿠|에펨코리아|디시인사이드|루리웹|인스티즈|클리앙|뽐뿌|보배드림).*$", "", d.get("t") or "").strip()
    body = re.sub(r"\n{3,}", "\n\n", d.get("b") or "").strip()
    return dict(title=title, body=body, site=name, images=d.get("i") or [])


def material(url: str, work: Path, say=lambda m: None) -> tuple[dict, str]:
    """캐러셀 대본 재료: 글 본문 + 같은 소식 기사(사실 확인용)."""
    cache = work / "재료.txt"
    meta_f = work / "글정보.json"
    if cache.is_file() and meta_f.is_file():
        return json.loads(meta_f.read_text("utf-8")), cache.read_text("utf-8")
    say("커뮤니티 글 읽는 중 (볼케이노킷)")
    p = read_post(url)
    say("같은 소식을 다룬 기사로 사실 확인 중 (볼케이노킷)")
    parts = []
    try:
        r = kit._post("/research", {"query": p["title"], "top_n": 3, "hl": "ko", "max_chars": 2000}, timeout=150)
        for s in ((r.get("v") or {}).get("summaries") or []):
            u, ex = s.get("url", ""), (s.get("excerpt") or "").strip()
            if len(ex) > 200 and not any(k in u for k in ("youtube.com", "instagram.com")):
                parts.append(f"[기사] {s.get('title', '')}\n출처: {u}\n{ex}")
    except kit.KitError as exc:   # 기사 확인을 못 해도 글 본문으로는 만들 수 있다 — 대신 화면에 알리고 대본에 «사실 미확인» 을 적는다
        say(f"기사 확인 실패: {exc}")
        parts.append("[기사 확인 실패] 같은 소식 기사를 읽지 못했다. 글 내용은 모두 «~라는 글이 화제» 처럼 전해 들은 말로만 쓴다.")
    if len(p["body"]) < 40 and not parts:
        raise kit.KitError("이 글은 글이 거의 없고(사진만 있는 글) 같은 소식 기사도 못 찾았어요. 다른 글을 골라 주세요.")
    body = (f"[커뮤니티 글 · {p['site']}]\n제목: {p['title']}\n{p['body']}\n\n"
            "※ 커뮤니티 글은 사실이 확인되지 않았을 수 있다. 아래 기사와 맞는 내용만 사실로 쓰고, "
            "확인 안 되는 부분은 «~라는 글이 화제» 처럼 전해 들은 말로 쓴다.\n\n" + "\n\n".join(parts))
    info = dict(id=post_id(url), title=p["title"], channel=p["site"], description="", duration=0, view_count=None)
    cache.write_text(body, "utf-8")
    meta_f.write_text(json.dumps(info, ensure_ascii=False), "utf-8")
    return info, body
