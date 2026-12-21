"""볼케이노킷(127.0.0.1:8777) 연결. 틱허브·유튜브 검색·자막은 모두 여기를 거친다."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8777"


class KitError(RuntimeError):
    pass


def _post(path: str, body: dict, timeout: int = 90) -> dict:
    """크롬 탭이 잠깐 응답하지 않을 수 있어 시간 초과만 한 번 더 시도한다."""
    try:
        return _post_once(path, body, timeout)
    except KitError as exc:
        if "timed out" not in str(exc):
            raise
        return _post_once(path, body, timeout)


def _post_once(path: str, body: dict, timeout: int) -> dict:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + path, data, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:  # 볼케이노킷은 실패도 JSON 으로 알려 준다
        try:
            return json.loads(exc.read().decode("utf-8"))
        except ValueError:
            raise KitError(f"볼케이노킷 오류 ({exc.code})") from exc
    except OSError as exc:
        raise KitError(f"볼케이노킷에 연결할 수 없어요 ({exc}). 크롬과 볼케이노킷이 켜져 있는지 확인하세요.") from exc


def status() -> dict:
    try:
        with urllib.request.urlopen(BASE + "/status", timeout=5) as r:
            return json.loads(r.read().decode("utf-8"))
    except OSError as exc:
        raise KitError("볼케이노킷이 꺼져 있어요. 크롬을 켜고 볼케이노킷을 실행하세요.") from exc


def ready() -> tuple[bool, str]:
    try:
        s = status()
    except KitError as exc:
        return False, str(exc)
    if not s.get("extension"):
        return False, "크롬의 볼케이노킷 확장이 연결되지 않았어요."
    if s.get("stopped"):
        return False, "볼케이노킷이 멈춤 상태예요."
    return True, "볼케이노킷 연결됨"


SEARCH_JS = r"""(()=>{const out=[];const walk=o=>{if(!o||typeof o!=='object')return;if(o.videoRenderer){out.push(o.videoRenderer);return;}
for(const k in o)walk(o[k]);};walk(window.ytInitialData||{});
const t=x=>x?(x.simpleText||(x.runs||[]).map(r=>r.text).join('')):'';
return JSON.stringify(out.map(v=>({id:v.videoId,title:t(v.title),author:t(v.ownerText),views:t(v.viewCountText),
 len:t(v.lengthText),published:t(v.publishedTimeText),text:t((v.detailedMetadataSnippets||[{}])[0].snippetText)})));})()"""


def _secs(s: str) -> int:
    n = 0
    for part in (s or "").strip().split(":"):
        n = n * 60 + int(part) if part.isdigit() else n
    return n


def youtube_search(keyword: str, n: int = 20) -> list[dict]:
    """유튜브 검색 — 볼케이노킷 탭에서 유튜브 검색 화면을 열어 결과 목록을 읽는다(볼케이노킷 업데이트와 무관)."""
    import urllib.parse
    url = "https://www.youtube.com/results?hl=en&gl=KR&search_query=" + urllib.parse.quote(keyword)
    with Tab(url) as t:
        t.go(url, 3500)
        raw = t.run(SEARCH_JS, timeout=30)
    rows = []
    for v in json.loads(raw or "[]"):
        if not v.get("id") or not v.get("len"):          # 생방송·재생목록 빼기
            continue
        rows.append({"id": "youtube:" + v["id"], "platform": "youtube", "url": "https://www.youtube.com/watch?v=" + v["id"],
                     "title": v.get("title", ""), "author": v.get("author", ""), "duration": _secs(v["len"]),
                     "views": int(re.sub(r"\D", "", v.get("views") or "") or 0), "published": v.get("published", ""),
                     "text": v.get("text", "")})
    return rows[:n]


def search(keyword: str, platform: str, n: int = 30) -> list[dict]:
    """틱허브 검색(볼케이노킷 경유). platform: youtube · instagram · tiktok."""
    r = _post("/tikhub", {"op": "search", "args": {"keyword": keyword, "platform": platform, "n": n}})
    if not r.get("ok"):
        raise KitError(f"{platform} 검색 실패: " + str(r.get("err") or r))
    return r.get("rows") or r.get("data") or []


DETAILS_JS = r"""(()=>{const p=window.ytInitialPlayerResponse||{};const d=p.videoDetails||{};const m=(p.microformat||{}).playerMicroformatRenderer||{};
return JSON.stringify({video_id:d.videoId,title:d.title,author:d.author,description:d.shortDescription,length_seconds:d.lengthSeconds,
 view_count:d.viewCount,publish_date:m.publishDate||'',keywords:d.keywords||[]});})()"""


def youtube_details(video_id: str) -> dict:
    """영상 정보(제목·채널·길이·조회수·설명) — 볼케이노킷 탭에서 영상 화면을 열어 읽는다. 못 읽으면 KitError."""
    url = f"https://www.youtube.com/watch?v={video_id}"
    with Tab(url) as t:
        t.go(url, 3500)
        d = json.loads(t.run(DETAILS_JS, timeout=30) or "{}")
    if d.get("video_id") != video_id or not d.get("title"):
        raise KitError("영상 정보를 못 읽었어요 (영상이 없거나 비공개일 수 있어요)")
    return d


PANEL_JS = r"""(async()=>{const sl=ms=>new Promise(r=>setTimeout(r,ms));
const ex=document.querySelector('tp-yt-paper-button#expand, #description-inline-expander #expand');if(ex){ex.click();await sl(800);}
const b=document.querySelector('ytd-video-description-transcript-section-renderer button');if(!b)return '';b.click();
for(let i=0;i<24;i++){await sl(500);const s=[...document.querySelectorAll('transcript-segment-view-model, ytd-transcript-segment-renderer')]
 .map(e=>e.innerText.split('\n').filter(l=>!/^\s*(\d+:)?\d+:\d\d\s*$/.test(l)&&!/^\s*(\d+시간\s*)?(\d+분\s*)?(\d+초)?\s*$/.test(l)).join(' ').trim()).filter(Boolean);
 if(s.length)return s.join(' ');}
return '';})()"""


def transcript_panel(video_id: str) -> str:
    """유튜브 영상 화면의 «스크립트 표시» 칸을 볼케이노킷 탭에서 열어 자막 글을 읽는다(사람이 누르는 것과 같은 길)."""
    url = f"https://www.youtube.com/watch?v={video_id}"
    with Tab(url) as t:
        t.go(url, 5000)
        return str(t.run(PANEL_JS, timeout=40) or "").strip()


def transcript(video_id: str) -> str:
    """유튜브 자막(한국어). 탭리스 자막 → 영상 화면의 스크립트 칸 순서. 둘 다 없으면 빈 문자열."""
    r = _post("/tabless", {"op": "youtube_innertube", "args": {"sub_op": "transcript", "video_id": video_id, "lang": "ko"}}, timeout=60)
    if not r.get("ok"):
        return transcript_panel(video_id)
    for key in ("text", "transcript"):
        if isinstance(r.get(key), str) and r[key].strip():
            return r[key]
    segs = r.get("segments") or r.get("rows") or r.get("lines") or []
    return " ".join(str(s.get("text", s) if isinstance(s, dict) else s) for s in segs).strip()


class Tab:
    """볼케이노킷 크롬 탭 하나를 열어 그 탭에서만 이동·읽기를 하고, 끝나면 닫는다.
    (탭 번호 없이 navigate 하면 매번 새 탭이 열리고, eval 은 사람이 보고 있는 탭에서 돌아 버린다.)"""

    def __init__(self, url: str = "about:blank"):
        self.url, self.id = url, None

    def __enter__(self):
        r = _post("/browser", {"op": "control_tab", "args": {"action": "open", "url": self.url, "owner": "carousel"}}, timeout=90)
        if not r.get("ok"):
            raise KitError("크롬 탭을 열지 못했어요: " + str(r.get("err")))
        self.id = r["v"]["id"]
        return self

    def go(self, url: str, wait_ms: int = 2000) -> dict:
        r = _post("/browser", {"op": "navigate", "args": {"url": url, "wait_ms": wait_ms, "tab_id": self.id, "owner": "carousel"}}, timeout=90)
        if not r.get("ok"):
            raise KitError("페이지를 열지 못했어요: " + str(r.get("err")))
        return r.get("v") or {}

    def run(self, expr: str, timeout: int = 60):
        r = _post("/browser", {"op": "eval", "args": {"expr": expr, "tab_id": self.id, "owner": "carousel"}}, timeout=timeout + 30)
        if not r.get("ok"):
            raise KitError("페이지 읽기 실패: " + str(r.get("err")))
        return r.get("v")

    def __exit__(self, *exc):
        if self.id is not None:
            try:
                _post("/browser", {"op": "control_tab", "args": {"action": "close", "tab_id": self.id, "owner": "carousel"}}, timeout=30)
            except KitError as e:              # 탭 닫기 실패는 결과에 영향이 없어 기록만 남긴다
                print("볼케이노킷 탭 닫기 실패:", e)
