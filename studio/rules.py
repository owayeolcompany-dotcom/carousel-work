"""전자책 2번 검사기 ①: 글 이어지기 규칙을 코드로 검사한다."""
from __future__ import annotations

CONNECT = ("하면", "지만", "는데", "고", "니까", "더니", "면", "서", "며", "자마자", "는데도", "다가", "려고", "도록", "니")
BANNED_END = ("자",)


def _strip(t: str) -> str:
    return t.strip().rstrip(".!?…~ \n\"'”’)")


def has_final_m(ch: str) -> bool:
    """마지막 글자 받침이 ㅁ 이면 «~함/~됨/~임/~했음» 같은 끝말."""
    code = ord(ch) - 0xAC00
    return 0 <= code < 11172 and code % 28 == 16


def kind(text: str) -> str:
    t = _strip(text)
    if not t:
        return "empty"
    if has_final_m(t[-1]):
        return "end"
    if any(t.endswith(c) for c in CONNECT):
        return "connect"
    return "bad"


def tail(text: str) -> str:
    return _strip(text)[-2:]


def first_word(text: str) -> str:
    w = text.split()
    return w[0] if w else ""


def check_body(slides: list[dict]) -> list[str]:
    errs: list[str] = []
    run = 0
    neunde = 0
    for i, s in enumerate(slides, 2):
        t = s["text"].replace("\n", " ")
        k = kind(t)
        if k == "bad":
            errs.append(f"{i}장 «{t}»: 끝말이 «~함/~됨/~임» 도 이어지는 말(~하면/~지만/~는데/~고/~니까/~더니)도 아님")
        if any(_strip(t).endswith(b) for b in BANNED_END):
            errs.append(f"{i}장: «~자» 처럼 권하는 말로 끝남")
        run = run + 1 if k == "connect" else 0
        if run >= 3:
            errs.append(f"{i}장: 문장이 끝나지 않고 3장 넘게 이어짐 (한 문장은 2~3장까지만)")
        if t.rstrip().endswith(("는데", "다는데")):
            neunde += 1
        if i > 2:
            prev = slides[i - 3]["text"].replace("\n", " ")
            if tail(prev) == tail(t):
                errs.append(f"{i}장: 바로 앞 장과 같은 끝말 «{tail(t)}»")
            if first_word(prev) == first_word(t):
                errs.append(f"{i}장: 앞 장과 같은 낱말 «{first_word(t)}» 로 시작")
        kw = (s.get("keyword") or "").strip()
        if not kw or kw not in t:
            errs.append(f"{i}장: 녹색 핵심 낱말 «{kw}» 이 글에 없음")
        if len(s["text"].split("\n")) > 2:
            errs.append(f"{i}장: 글이 2줄을 넘음")
    if neunde > 2:
        errs.append(f"«~는데·~다는데» 가 {neunde}번 (2번까지)")
    if slides and kind(slides[-1]["text"]) != "end":
        errs.append("마지막 장이 문장 끝(~함/~됨/~임)으로 끝나지 않음")
    return errs


def check_title(lines: list[str], keyword: str) -> list[str]:
    errs = []
    if len(lines) != 3:
        errs.append(f"썸네일 제목이 3줄이 아님 ({len(lines)}줄)")
    joined = " ".join(lines)
    if not keyword or keyword not in joined:
        errs.append(f"썸네일 핵심 낱말 «{keyword}» 이 제목에 없음")
    for bad in ("모르면 손해", "꼭 알아야", "충격", "알고 보니"):
        if bad in joined:
            errs.append(f"썸네일에 흔한 문구 «{bad}» 사용")
    return errs
