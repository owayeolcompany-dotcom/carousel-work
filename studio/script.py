"""대본(썸네일 제목 3줄 + 본문 4~9장, 총 5~10장) 쓰기와 검사."""
from __future__ import annotations

import json

from . import ai, rules

WRITE = """너는 인스타그램 캐러셀 대본 작가다. 아래 [원본 재료](영상 자막 또는 같은 소식을 다룬 기사)는 소재로만 쓰고, 대본은 새로 재구성한다. 사실은 지어내지 않는다(원본에 없는 숫자·이름·날짜 금지).

[원본 영상 제목] {title}
[원본 재료]
{transcript}

규칙:
1. 썸네일 제목은 아주 큰 글씨 딱 3줄. 3줄을 이어 읽으면 주어·조사가 빠짐없는 자연스러운 한 문장. 원본 상황 그대로, 안 보면 손해·후회할 것 같은 말로 어그로를 끈다. «모르면 손해»·«충격»·«알고 보니»·«꼭 알아야» 같은 흔한 문구 금지. 핵심 하나는 숨긴다. 한 줄은 10자 안팎.
2. title_keyword: 썸네일 제목 안에 그대로 있는 핵심 낱말 하나(녹색 상자에 들어감).
3. 본문은 4~9장(썸네일 포함 총 5~10장). 내용이 짧으면 짧게 끝낸다 — 같은 말 되풀이·군더더기 장으로 늘리지 말고, 원본 재료에 꼭 필요한 내용만큼만 장을 쓴다. 장마다 글 2줄(한 줄 16자 이내, 줄바꿈은 \\n). 숨긴 핵심의 답은 뒤쪽 3분의 1 장에서만 공개.
4. 한 문장은 2~3장까지만 이어 쓰고 다음 장에서 새 문장을 시작한다. 문장 중간 장은 «~하면 / ~지만 / ~는데 / ~고 / ~니까 / ~더니» 로 끝내고, 문장이 끝나는 장은 «~함 / ~됨 / ~했음 / ~임» 처럼 받침 ㅁ 으로 끝낸다. «~요·~다·~죠» 로 끝내지 않는다.
5. 바로 앞 장과 같은 끝말 금지. «~는데·~다는데» 는 합쳐서 2번까지. «~자» 처럼 권하는 말 금지. 앞 장과 같은 낱말로 시작 금지.
6. keyword: 그 장 글 안에 그대로 있는 핵심 낱말 하나(녹색 글씨+밑줄).
7. scene: 그 장 사진에 보여야 할 대상(사람·장소·물건·장면)을 한국어로 구체적으로. 물건 확대 화면 말고 상황이 보이는 장면. 특정인의 얼굴·인터뷰가 필요한 장면은 쓰지 말고, 뒷모습·손·휴대폰 화면·장소처럼 뉴스·영화·드라마에 흔히 나오는 장면으로 정한다.
8. search: 그 장면이 나올 뉴스·영화·드라마 영상을 찾을 한국어 검색어(2~4낱말, 영어 금지, «뉴스»·«영화» 는 붙이지 않음).
9. thumb_scene / thumb_search: 썸네일 사진 — 제목 내용과 바로 이어지는 사람·장소가 보이는 긴장감 있는 장면과 그 검색어.
10. topic_line: 이 캐러셀 주제를 한 줄로. kind: 이 소재가 어떤 종류의 이야기인지 한 줄로(특정 사람·장소 이름 없이, 예: «위험한 순간에 남을 구한 사람의 실화») — 앞으로 비슷한 소재를 찾을 기준으로 쓴다.
11. caption: 인스타 설명글 — 첫 줄은 궁금하게 만드는 훅 한 줄, 빈 줄, 본문 2~3문장(«~음/~함» 말투). hashtags: 해시태그 정확히 5개 한 줄.
12. 사실 지키기: 원본 재료에 없는 방법·숫자·표현·인과관계를 덧붙이지 않는다(예: 원본이 «피해를 입었다» 면 «송금했다» 로 바꾸지 않음).
13. 한 사람의 사례(누구에게 일어난 일)와 일반적인 수법 설명을 섞지 않는다. 일반 설명으로 넘어갈 때는 그렇다는 걸 글에 밝힌다.
14. 각 장은 그 장만 읽어도 오해가 없게 필요한 조건을 넣는다(예: «악성앱이 깔린 폰으로 걸면»).

JSON 형식:
{{"topic_line":"","kind":"","title_lines":["","",""],"title_keyword":"","thumb_scene":"","thumb_search":"","slides":[{{"text":"","keyword":"","scene":"","search":""}}],"caption":"","hashtags":""}}
"""

FIX = """아래 인스타 캐러셀 대본이 검사에서 불합격했다. 지적된 곳만 최소한으로 고치고, 문제없는 장은 글자 하나 바꾸지 마라.
고친 뒤에도 위 규칙(끝말 «~함/~됨/~임» 또는 이어지는 말, 같은 끝말 연속 금지, 핵심 낱말이 글 안에 있을 것, 원본에 없는 사실 금지)을 모두 지킨다. 장 수는 본문 4~9장 안에서 내용에 맞게 정한다(군더더기 장 금지).

[원본 재료]
{transcript}

[현재 대본]
{draft}

[불합격 이유]
- {errs}

같은 JSON 형식으로 대본 전체를 돌려줘라."""

READ = """아래는 인스타 캐러셀 글이다. 썸네일 제목 한 문장과 본문을 문장 단위로 끊어 한 줄씩 보여 준다.
한 문장씩 소리 내 읽듯 읽고 판정하라: ① 혼자 읽어도 말이 되는가 ② 앞뒤 문장의 이유·결과가 맞는가 ③ 원본에 없는 사실을 지어냈는가 ④ 썸네일에서 숨긴 답이 뒤쪽 3분의 1 장 전에 드러났는가.
하나라도 어색하면 ok=false 와 고칠 점을 적는다.

[원본 재료 일부]
{transcript}

[썸네일 제목 한 문장]
{title}

[본문 문장들]
{sentences}

JSON: {{"ok":true,"problems":["문제 설명"]}}
"""


def sentences(slides: list[dict]) -> list[str]:
    out, cur = [], []
    for i, s in enumerate(slides, 2):
        t = s["text"].replace("\n", " ").strip()
        cur.append(f"[{i}장] {t}")
        if rules.kind(t) == "end":
            out.append(" ".join(cur))
            cur = []
    if cur:
        out.append(" ".join(cur))
    return out


BODY_MIN, BODY_MAX = 4, 9   # 썸네일 포함 총 5~10장 (인스타 공식 API 최대 10장)


def code_check(d: dict, count: int | None = None) -> list[str]:
    errs = rules.check_title(d.get("title_lines") or [], d.get("title_keyword", ""))
    sl = d.get("slides") or []
    if count and len(sl) != count - 1:
        errs.append(f"본문이 {len(sl)}장 (표지 포함 총 {count}장 = 본문 {count - 1}장이어야 함)")
    elif not BODY_MIN <= len(sl) <= BODY_MAX:
        errs.append(f"본문이 {len(sl)}장 (본문 {BODY_MIN}~{BODY_MAX}장, 총 {BODY_MIN + 1}~{BODY_MAX + 1}장 필요)")
    for k in ("thumb_scene", "thumb_search"):
        if not d.get(k):
            errs.append(f"{k} 비어 있음")
    for i, s in enumerate(sl, 2):
        if not s.get("search") or not s.get("scene"):
            errs.append(f"{i}장 사진 설명/검색어 비어 있음")
    return errs + rules.check_body(sl)


HOOK = {"hide": "[첫 장 어그로: 숨기기] 썸네일 제목은 결과를 숨겨 궁금하게 만들고 마지막 줄을 «..» 로 끝낸다 (예: «...공주의 결혼 발표..»).",
        "summary": "[첫 장 어그로: 요약] 썸네일 제목은 핵심을 한눈에 알 수 있게 요약한다 (예: «왕족 신분 버리고 평민과 결혼한 일본 공주»)."}


def options(count: int | None = None, hook: str = "hide", rules: list[str] | None = None, note: str = "") -> str:
    """사용자가 고른 장수·어그로 방식·«내 지시»를 대본 지시 끝에 붙인다 (고정 양식은 지시로 바뀌지 않음)."""
    out = ""
    if count:
        out += f"\n\n[장수 지정] 본문은 정확히 {count - 1}장(표지 포함 총 {count}장)으로 쓴다."
    if hook in HOOK:
        out += "\n\n" + HOOK[hook]
    if rules:
        out += ("\n\n[사용자 지시 — 위 규칙 1~14(글 2줄·한 줄 16자·«~함» 말투·사실 지키기)와 부딪히면 위 규칙을 따른다]\n- "
                + "\n- ".join(r.strip() for r in rules if r.strip()))
    if note:
        out += "\n\n" + note
    return out


def write(title: str, transcript: str, say=lambda m: None, tries: int = 10, count: int | None = None,
          hook: str = "hide", rules: list[str] | None = None, note: str = "") -> dict:
    """처음 한 번 쓰고, 불합격이면 지적된 곳만 고친다 (매번 새로 쓰면 다른 곳이 또 틀린다).

    count: 표지 포함 총 장수(5~10, 비우면 내용에 맞게). 10번 고쳐도 남으면 가장 잘된 판을 돌려주고
    남은 곳을 d["remaining"] 에 적는다(결과 폴더 «확인할 곳.txt»).
    """
    count = max(BODY_MIN + 1, min(BODY_MAX + 1, int(count))) if count else None
    extra = options(count, hook, rules, note)
    best: tuple[int, dict, list[str]] | None = None
    src = transcript[:14000]
    errs: list[str] = []
    d: dict = {}
    for n in range(1, tries + 1):
        if n == 1:
            say("대본 쓰는 중")
            d = ai.ask_json(WRITE.format(title=title, transcript=src) + extra)
        else:
            say(f"검사에서 걸린 곳 고치는 중 ({n - 1}번째)")
            d = ai.ask_json(FIX.format(transcript=src, draft=json.dumps(d, ensure_ascii=False), errs="\n- ".join(errs)) + extra)
        errs = code_check(d, count)
        if not errs:
            say("대본 문장 읽기 검사 중")
            r = ai.ask_json(READ.format(transcript=src, title=" ".join(d["title_lines"]),
                                        sentences="\n".join(sentences(d["slides"]))))
            if r.get("ok"):
                d["checks"] = {"code": "통과", "read": "통과", "tries": n}
                return d
            errs = ["읽기 검사: " + p for p in r.get("problems", [])] or ["읽기 검사 불합격"]
        if _drawable(d) and (best is None or len(errs) < best[0]):
            best = (len(errs), json.loads(json.dumps(d, ensure_ascii=False)), list(errs))
    if best is None:
        raise ai.AIError(f"대본이 검사를 {tries}번 통과하지 못했어요:\n- " + "\n- ".join(errs))
    d = best[1]
    d["checks"] = {"code": "확인 필요", "read": "확인 필요", "tries": tries}
    d["remaining"] = ["대본: " + e for e in best[2]]
    say(f"{tries}번 고쳐도 남은 곳이 있어 가장 잘된 판으로 저장해요 (확인할 곳에 적어요)")
    return d


def _drawable(d: dict) -> bool:
    """그림으로 그릴 수 있는 모양인지 (제목 줄·본문 장·낱말이 다 있음)."""
    try:
        return bool(d["title_lines"]) and bool(d["title_keyword"]) and 4 <= len(d["slides"]) <= 9 \
            and all(s.get("text") and s.get("keyword") and s.get("search") for s in d["slides"])
    except (KeyError, TypeError, AttributeError):
        return False
