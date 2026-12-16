"""04 정보성(꿀팁) 캐러셀: 전문가 채널 찾기 → 고조회수 소재 선별 → 7~9장 황금 공식 대본."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Callable

# 캐러셀 원본 패키지와 함께 쓸 때도, 독립 실행 시에도 동작하도록 임포트
try:
    from . import ai, kit, pipeline, rules, script, source
except ImportError:  # pragma: no cover
    CAROUSEL_ROOT = Path(r"C:\Users\USER\Desktop\볼케이노작업\캐러셀")
    if str(CAROUSEL_ROOT) not in sys.path:
        sys.path.insert(0, str(CAROUSEL_ROOT))
    from studio import ai, kit, pipeline, rules, script, source  # type: ignore


EXPERT_FILTER_PROMPT = """너는 인스타그램 정보성(꿀팁) 캐러셀 기획자다.
사용자의 계정 주제와 참고 예시를 바탕으로, 같은 분야의 신뢰할 수 있는 전문가 채널(변호사·노무사·의사·정비사·세무사 등 실무자/전문 채널)을 골라라.

[내 계정 주제] {topic}
[사용자가 준 참고 채널/링크] {ref_note}

규칙:
1. 계정의 결이 흐트러지지 않게 반드시 [{topic}] 주제에 딱 맞는 채널만 고른다.
2. 단순 예능·자극적 가십·주제 밖 채널은 제외한다.
3. 최대 {limit}개를 고르고, 각 채널이 왜 이 주제에 어울리는지 한 줄 이유(reason)를 적는다.

[후보 채널 목록]
{candidates}

JSON 형식:
{{"channels":[{{"channel":"","reason":""}}]}}
"""

TIP_WRITE_PROMPT = """너는 인스타그램 저장·공유 폭발 캐러셀 전문 시니어 에디터 AI다.
아래 [원본 재료]를 바탕으로, [벤치마킹 7~9장 황금 공식]과 규칙을 지켜 JSON으로만 응답하라.

[내 계정 주제] {topic}
[참고 채널/메모] {ref_note}
[원본 영상 제목] {title}
[원본 재료]
{transcript}

[벤치마킹 7~9장 황금 공식]
- 전체는 썸네일 1장 + 본문 6~8장(총 7~9장)으로 구성한다.
- 반드시 [{topic}] 계정의 결을 유지한다(주제에서 벗어난 내용 금지).
1. 1장(썸네일): 저장·공유를 부르는 아주 큰 글씨 딱 3줄. 주어·조사가 빠짐없는 자연스러운 한 문장. 한 줄 10자 안팎. «모르면 손해»·«충격»·«알고 보니»·«꼭 알아야» 같은 흔한 문구 금지. 핵심 답/비법 하나는 숨긴다.
2. 2장(공감·문제 제기): 독자가 흔히 겪는 실수·손해·불편을 짚어 «내 얘기네» 하게 만든다.
3. 3~6장(핵심 꿀팁 단계): 바로 써먹을 수 있는 구체적 기준·수치·방법을 한 장에 한 가지씩 명확히 전달한다.
4. 7~8장(주의사항·반전 팁): 흔히 하는 오해나 피해야 할 함정 1가지를 짚고, 썸네일에서 숨긴 핵심 답을 뒤쪽 3분의 1 장에서 공개한다.
5. 마지막 장(저장·공유 요약): 핵심 한 줄 정리로 저장해 두고 다시 꺼내 보게 마무리한다.

[문체·배치 규칙]
1. title_keyword: 썸네일 제목 안에 그대로 있는 핵심 낱말 하나(녹색 상자).
2. 본문은 6~8장. 장마다 1~2줄(한 줄 15자 안팎, 줄바꿈은 \\n).
3. 한 문장은 2~3장까지만 이어 쓰고 다음 장에서 새 문장을 시작한다. 문장 중간 장은 «~하면 / ~지만 / ~는데 / ~고 / ~니까 / ~더니» 로 끝내고, 문장 끝 장은 «~함 / ~됨 / ~했음 / ~임» 처럼 받침 ㅁ 으로 끝낸다. «~요·~다·~죠»·«~자» 금지.
4. 바로 앞 장과 같은 끝말 금지. «~는데·~다는데» 는 합쳐서 2번까지. 앞 장과 같은 낱말로 시작 금지.
5. keyword: 그 장 글 안에 그대로 있는 핵심 낱말 하나(녹색 글씨+밑줄).
6. scene: 그 장 사진에 보여야 할 대상(사람·장소·물건·상황)을 한국어로 구체적으로(특정인 정면 얼굴 없이: 손·뒷모습·현장·도구·화면 등).
7. search: 그 장면이 나올 영상을 찾을 한국어 검색어(2~4낱말, 영어·«뉴스»·«영화» 금지).
8. thumb_scene / thumb_search: 썸네일 사진 설명과 검색어.
9. topic_line: 이 캐러셀 주제를 한 줄로.
10. caption: 저장·공유를 부르는 인스타 설명글 2~3문장, hashtags: 해시태그 5개 한 줄.
11. 사실 지키기: 원본 재료에 없는 수치·법 조항·효과·인과관계를 지어내지 않는다.

JSON 형식:
{{"topic_line":"","title_lines":["","",""],"title_keyword":"","thumb_scene":"","thumb_search":"","slides":[{{"text":"","keyword":"","scene":"","search":""}}],"caption":"","hashtags":""}}
"""

TIP_FIX_PROMPT = """아래 정보성 꿀팁 인스타 캐러셀 대본이 검사에서 불합격했다. 지적된 곳만 최소한으로 고치고, 문제없는 장은 글자 하나 바꾸지 마라.
고친 뒤에도 7~9장 구성(썸네일 1장 + 본문 6~8장), 끝말 «~함/~됨/~임» 또는 이어지는 말, 같은 끝말/첫 낱말 연속 금지, 핵심 낱말 포함, 원본에 없는 사실 금지를 모두 지킨다.

[원본 재료]
{transcript}

[현재 대본]
{draft}

[불합격 이유]
- {errs}

같은 JSON 형식으로 대본 전체를 돌려줘라."""


def _parse_ref(ref_input: str) -> tuple[str, str]:
    """참고 입력이 유튜브 링크면 (채널/제목 메모, 영상ID) 를 뽑고, 아니면 (원문, '') 를 돌려준다."""
    raw = (ref_input or "").strip()
    if not raw:
        return "없음 (이 분야에서 반응 좋은 전문가 채널을 직접 찾아 추천)", ""
    try:
        vid = source.video_id(raw)
        info = source.meta(vid)
        note = f"참고 영상: {info.get('channel', '')} — {info.get('title', '')} ({raw})"
        return note, vid
    except (source.SourceError, kit.KitError):
        return raw, ""


def find_expert_channels(
    topic: str,
    ref_input: str = "",
    exclude: list[str] | None = None,
    limit: int = 8,
) -> list[dict]:
    """계정 주제에 맞는 반응 좋은 전문가 채널을 찾는다(링크가 없어도 자동 탐색)."""
    topic = (topic or "").strip()
    if not topic:
        raise ValueError("먼저 내 계정 주제를 입력해 주세요.")

    ref_note, _ = _parse_ref(ref_input)
    excluded = {c.strip().lower() for c in (exclude or []) if c and c.strip()}
    queries = [f"{topic} 전문가", f"{topic} 꿀팁", f"{topic} 상식"]
    if ref_input.strip() and "http" not in ref_input:
        queries.insert(0, f"{ref_input.strip()} {topic}")

    by_channel: dict[str, dict] = {}
    for q in queries:
        for r in kit.youtube_search(q, 25):
            ch = (r.get("author") or "").strip()
            if not ch or ch.lower() in excluded:
                continue
            dur = int(r.get("duration") or 0)
            if not 60 <= dur <= 2400:
                continue
            views = int(r.get("views") or 0)
            prev = by_channel.get(ch)
            if not prev or views > prev["views"]:
                by_channel[ch] = {
                    "channel": ch,
                    "url": r.get("url", ""),
                    "sample_title": (r.get("title") or "").strip(),
                    "views": views,
                    "reason": "",
                }

    pool = sorted(by_channel.values(), key=lambda x: -x["views"])[:24]
    if not pool:
        return []

    cand_lines = "\n".join(
        f"- {c['channel']} | 대표 영상: {c['sample_title']} | 조회수: {c['views']:,}회"
        for c in pool
    )
    picked = ai.ask_json(
        EXPERT_FILTER_PROMPT.format(
            topic=topic,
            ref_note=ref_note,
            limit=limit,
            candidates=cand_lines,
        )
    )
    by_name = {c["channel"]: c for c in pool}
    out: list[dict] = []
    seen: set[str] = set()
    for item in picked.get("channels") or []:
        name = (item.get("channel") or "").strip()
        if name in by_name and name not in seen:
            row = dict(by_name[name])
            row["reason"] = (item.get("reason") or "").strip()
            out.append(row)
            seen.add(name)
    if not out:
        out = pool[:limit]
    return out[:limit]


def find_tip_videos(
    topic: str,
    channels: list[str] | None = None,
    ref_input: str = "",
    limit: int = 12,
) -> list[dict]:
    """고른 전문가 채널(또는 참고 링크)에서 조회수가 높았던 꿀팁 소재 영상을 찾는다."""
    topic = (topic or "").strip()
    if not topic:
        raise ValueError("내 계정 주제를 입력해 주세요.")

    chosen = [c.strip() for c in (channels or []) if c and c.strip()]
    queries = [f"{ch} {topic}" for ch in chosen[:6]]
    if not queries:
        queries = [f"{topic} 꿀팁", f"{topic} 전문가"]
    if ref_input.strip() and "http" not in ref_input:
        queries.append(f"{ref_input.strip()} {topic}")

    rows: list[dict] = []
    seen: set[str] = set()
    chosen_lower = {c.lower() for c in chosen}

    for q in queries:
        for r in kit.youtube_search(q, 25):
            url = r.get("url") or ""
            try:
                vid = source.video_id(url)
            except source.SourceError:
                vid = url.rsplit("=", 1)[-1]
            if not vid or vid in seen:
                continue
            dur = int(r.get("duration") or 0)
            if not 60 <= dur <= 2400:
                continue
            if pipeline.used_before(vid):
                continue
            seen.add(vid)
            ch = (r.get("author") or "").strip()
            rows.append({
                "url": url,
                "title": (r.get("title") or "").strip(),
                "channel": ch,
                "views": int(r.get("views") or 0),
                "duration": dur,
                "matched_channel": ch.lower() in chosen_lower,
            })

    rows.sort(key=lambda x: (not x["matched_channel"], -x["views"]))
    return rows[:limit]


def code_check_tip(d: dict) -> list[str]:
    """7~9장 황금 공식(썸네일 1장 + 본문 6~8장)과 글 이어지기 규칙을 검사한다."""
    errs = rules.check_title(d.get("title_lines") or [], d.get("title_keyword", ""))
    sl = d.get("slides") or []
    if not (6 <= len(sl) <= 8):
        errs.append(f"본문이 {len(sl)}장 (7~9장 구성을 위해 본문 6~8장 필요)")
    for k in ("thumb_scene", "thumb_search"):
        if not d.get(k):
            errs.append(f"{k} 비어 있음")
    for i, s in enumerate(sl, 2):
        if not s.get("search") or not s.get("scene"):
            errs.append(f"{i}장 사진 설명/검색어 비어 있음")
    return errs + rules.check_body(sl)


def write_tip_script(
    title: str,
    transcript: str,
    topic: str,
    ref_note: str = "",
    say: Callable[[str], None] = lambda m: None,
    tries: int = 5,
) -> dict:
    """정보성 꿀팁 7~9장 황금 공식 대본 쓰기와 코드+읽기 검사."""
    src = transcript[:14000]
    prompt = TIP_WRITE_PROMPT.format(
        topic=topic.strip() or "생활 꿀팁",
        ref_note=ref_note.strip() or "없음",
        title=title,
        transcript=src,
    )
    errs: list[str] = []
    d: dict = {}
    for n in range(1, tries + 1):
        if n == 1:
            say("꿀팁 대본(7~9장 황금 공식) 쓰는 중")
            d = ai.ask_json(prompt)
        else:
            say(f"검사에서 걸린 곳 고치는 중 ({n - 1}번째)")
            d = ai.ask_json(
                TIP_FIX_PROMPT.format(
                    transcript=src,
                    draft=json.dumps(d, ensure_ascii=False),
                    errs="\n- ".join(errs),
                )
            )
        errs = code_check_tip(d)
        if errs:
            continue
        say("대본 문장 읽기 검사 중")
        r = ai.ask_json(
            script.READ.format(
                transcript=src,
                title=" ".join(d["title_lines"]),
                sentences="\n".join(script.sentences(d["slides"])),
            )
        )
        if r.get("ok"):
            d["checks"] = {"code": "통과", "read": "통과", "tries": n, "formula": "7~9장 꿀팁"}
            return d
        errs = ["읽기 검사: " + p for p in r.get("problems", [])] or ["읽기 검사 불합격"]
    raise ai.AIError(f"꿀팁 대본이 검사를 {tries}번 통과하지 못했어요:\n- " + "\n- ".join(errs))


def run_tip(
    url: str,
    account: str,
    topic: str,
    ref_note: str = "",
    report: Callable = lambda p: None,
) -> Path:
    """유튜브 꿀팁 영상 하나 → 7~9장 정보성 캐러셀 한 세트 완성."""
    return pipeline.run(
        url,
        account,
        report,
        script_fn=lambda title, text, say: write_tip_script(title, text, topic, ref_note, say=say),
        mode="tips",
        extra_meta={"topic": topic, "ref_note": ref_note},
    )
