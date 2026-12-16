"""볼케이노킷(127.0.0.1:8777) 연결. 틱허브·유튜브 검색·자막은 모두 여기를 거친다."""
from __future__ import annotations

import json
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


def youtube_search(keyword: str, n: int = 20) -> list[dict]:
    """틱허브 유튜브 검색(볼케이노킷 경유)."""
    r = _post("/tikhub", {"op": "search", "args": {"keyword": keyword, "platform": "youtube", "n": n}})
    if not r.get("ok"):
        raise KitError("유튜브 검색 실패: " + str(r.get("err") or r))
    return r.get("rows") or []


def search(keyword: str, platform: str, n: int = 30) -> list[dict]:
    """틱허브 검색(볼케이노킷 경유). platform: youtube · instagram · tiktok."""
    r = _post("/tikhub", {"op": "search", "args": {"keyword": keyword, "platform": platform, "n": n}})
    if not r.get("ok"):
        raise KitError(f"{platform} 검색 실패: " + str(r.get("err") or r))
    return r.get("rows") or []


def youtube_details(video_id: str) -> dict:
    r = _post("/tikhub", {"op": "youtube_details", "args": {"video_id": video_id}})
    return r if r.get("ok") else {}


def transcript(video_id: str) -> str:
    """유튜브 자막(한국어). 없으면 빈 문자열."""
    r = _post("/tabless", {"op": "youtube_innertube", "args": {"sub_op": "transcript", "video_id": video_id, "lang": "ko"}}, timeout=60)
    if not r.get("ok"):
        return ""
    for key in ("text", "transcript"):
        if isinstance(r.get(key), str) and r[key].strip():
            return r[key]
    segs = r.get("segments") or r.get("rows") or r.get("lines") or []
    return " ".join(str(s.get("text", s) if isinstance(s, dict) else s) for s in segs).strip()
