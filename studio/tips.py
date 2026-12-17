"""04 정보성(꿀팁) 캐러셀: 전문가 채널 발굴 · 조회수 높은 영상 선별 · 5~10장 공식 대본 · 전체 제작."""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
from pathlib import Path
from typing import Callable

from PIL import Image

try:
    from . import ai, frames, kit, pipeline, render, rules, source
except ImportError:  # scratch/carousel_tips_04 단독 실행 호환
    from studio import ai, frames, kit, pipeline, render, rules, source  # type: ignore

WRITE_TIP = """너는 인스타그램 저장·공유 폭발 캐러셀 전문 시니어 에디터 AI다.
아래 [계정 주제]의 결이 흐트러지지 않게, [원본 재료]를 바탕으로 **5~10장 공식**(썸네일 1장 + 본문 4~9장, 내용에 맞게 짧게)에 맞는 정보성(꿀팁) 캐러셀 대본을 JSON으로만 작성하라.
원본에 없는 숫자·법 조항·비용·이름·날짜는 지어내지 않는다.

[계정 주제] {topic}
[원본 영상 제목] {title}
[원본 재료]
{transcript}

규칙:
1. 썸네일 제목은 아주 큰 글씨 딱 3줄. 3줄을 이어 읽으면 주어·조사가 빠짐없는 자연스러운 한 문장. 저장·공유를 부르는 구체적 호기심/이득을 주되 «모르면 손해»·«충격»·«알고 보니»·«꼭 알아야» 같은 흔한 문구 금지. 핵심 결론/기준 하나는 숨긴다. 한 줄은 10자 안팎.
2. title_keyword: 썸네일 제목 안에 그대로 있는 핵심 낱말 하나(녹색 상자에 들어감).
3. 본문은 4~9장(썸네일 포함 총 5~10장). 군더더기 장으로 늘리지 말고 꼭 필요한 만큼만. 장마다 1~2줄(한 줄 15자 안팎, 줄바꿈은 \\n). 앞부분(2~3장)은 공감/문제 제기, 중간(4~6장)은 핵심 기준·방법, 마지막 1~2장에서 숨긴 핵심 답과 실전 적용 팁을 공개.
4. 한 문장은 2~3장까지만 이어 쓰고 다음 장에서 새 문장을 시작한다. 문장 중간 장은 «~하면 / ~지만 / ~는데 / ~고 / ~니까 / ~더니» 로 끝내고, 문장이 끝나는 장은 «~함 / ~됨 / ~했음 / ~임» 처럼 받침 ㅁ 으로 끝낸다. «~요·~다·~죠» 로 끝내지 않는다.
5. 바로 앞 장과 같은 끝말 금지. «~는데·~다는데» 는 합쳐서 2번까지. «~자» 처럼 권하는 말 금지. 앞 장과 같은 낱말로 시작 금지.
6. keyword: 그 장 글 안에 그대로 있는 핵심 낱말 하나(녹색 글씨+밑줄).
7. scene: 그 장 사진에 보여야 할 대상(사람·장소·물건·장면)을 한국어로 구체적으로. 특정인의 얼굴 정면 없이 뒷모습·손·휴대폰 화면·현장·도구 등 실제로 찍은 장면.
8. search: 그 장면이 나올 영상을 찾을 한국어 검색어(2~4낱말, 영어 금지, «뉴스»·«영화» 붙이지 않음).
9. thumb_scene / thumb_search: 썸네일 사진 — 제목 상황과 바로 이어지는 긴장감/현장감 있는 장면과 검색어.
10. topic_line: 이 캐러셀 주제를 한 줄로.
11. caption: 저장·공유를 부르는 인스타 설명글 2~3문장, hashtags: 해시태그 5개 한 줄.

JSON 형식:
{{"topic_line":"","title_lines":["","",""],"title_keyword":"","thumb_scene":"","thumb_search":"","slides":[{{"text":"","keyword":"","scene":"","search":""}}],"caption":"","hashtags":""}}
"""

FIX_TIP = """아래 정보성 꿀팁 캐러셀 대본이 검사에서 불합격했다. 지적된 곳만 최소한으로 고치고, 문제없는 장은 글자 하나 바꾸지 마라.
고친 뒤에도 위 규칙(본문 4~9장, 끝말 «~함/~됨/~임» 또는 이어지는 말, 같은 끝말·첫 낱말 연속 금지, 핵심 낱말이 글 안에 있을 것, 원본에 없는 사실 금지)을 모두 지킨다.

[계정 주제] {topic}
[원본 재료]
{transcript}

[현재 대본]
{draft}

[불합격 이유]
- {errs}

같은 JSON 형식으로 대본 전체를 돌려줘라."""

READ_TIP = """아래는 정보성 꿀팁 인스타 캐러셀 글이다. 썸네일 제목 한 문장과 본문을 문장 단위로 끊어 한 줄씩 보여 준다.
한 문장씩 소리 내 읽듯 읽고 판정하라:
① 계정 주제({topic})의 결에서 벗어나지 않았는가
② 혼자 읽어도 말이 되고 정보가 정확한가
③ 원본에 없는 사실을 지어냈는가
④ 썸네일에서 숨긴 핵심 답이 너무 일찍(앞 절반에) 드러나지 않았는가.
하나라도 어색하면 ok=false 와 고칠 점을 적는다.

[원본 재료 일부]
{transcript}

[썸네일 제목 한 문장]
{title}

[본문 문장들]
{sentences}

JSON: {{"ok":true,"problems":["문제 설명"]}}
"""

CHANNEL_PICK = """아래 유튜브 검색 결과에서 [{topic}] 분야의 **신뢰할 수 있는 전문가·실무자 채널**(예: 변호사·노무사·의사·정비사·세무사·현직 전문가 등)을 최대 6개 골라라.
단순 예능·어그로·짜깁기·무관한 채널은 빼고, 정보성 꿀팁 캐러셀 소재로 쓰기 좋은 채널만 고른다.
{ref_note}
{exclude_note}

[검색 결과 목록]
{rows}

JSON 형식:
{{"channels":[{{"channel":"정확한 채널명","reason":"선정 이유 한 줄"}}]}}
"""


def _extract_vid(url: str) -> str:
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})", url or "")
    if m:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", (url or "").strip()):
        return url.strip()
    return ""


def code_check_tip(d: dict) -> list[str]:
    """정보성 꿀팁 캐러셀 대본 규칙 검사 (썸네일 1 + 본문 4~9장 = 총 5~10장)."""
    errs = rules.check_title(d.get("title_lines") or [], d.get("title_keyword", ""))
    sl = d.get("slides") or []
    if not (4 <= len(sl) <= 9):
        errs.append(f"본문이 {len(sl)}장 (4~9장 필요, 총 5~10장)")
    for k in ("thumb_scene", "thumb_search"):
        if not d.get(k):
            errs.append(f"{k} 비어 있음")
    for i, s in enumerate(sl, 2):
        if not s.get("search") or not s.get("scene"):
            errs.append(f"{i}장 사진 설명/검색어 비어 있음")
    return errs + rules.check_body(sl)


def _sentences(slides: list[dict]) -> list[str]:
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


def find_expert_channels(topic: str, ref_input: str = "", exclude: list[str] | None = None) -> list[dict]:
    """계정 주제에 맞는 전문가 채널을 찾는다. 참고 링크/채널이 있으면 같은 결의 채널까지 넓혀 준다."""
    topic = (topic or "").strip()
    if not topic:
        raise ValueError("계정 주제를 먼저 입력해 주세요.")
    excl_set = {c.strip().lower() for c in (exclude or []) if c and c.strip()}

    ref_channel = ""
    ref_text = (ref_input or "").strip()
    if ref_text:
        vid = _extract_vid(ref_text)
        if vid:
            try:
                info = source.meta(vid)
                ref_channel = (info.get("channel") or "").strip()
            except Exception:
                ref_channel = ""
        elif not ref_text.startswith("http"):
            ref_channel = ref_text

    queries = [f"{topic} 전문가 꿀팁", f"{topic} 현실 조언"]
    if ref_channel:
        queries.insert(0, f"{ref_channel} {topic}")

    pool: list[dict] = []
    seen_ch: set[str] = set()
    for q in queries:
        for r in kit.youtube_search(q, 20):
            ch = (r.get("author") or "").strip()
            if not ch or ch.lower() in excl_set or ch.lower() in seen_ch:
                continue
            seen_ch.add(ch.lower())
            pool.append({
                "channel": ch,
                "title": r.get("title", ""),
                "views": int(r.get("views") or 0),
                "url": r.get("url", ""),
            })

    if not pool:
        return []

    rows_txt = "\n".join(
        f"- {p['channel']} | 제목: {p['title'][:50]} | 조회수: {p['views']:,}"
        for p in pool[:30]
    )
    ref_note = (
        f"참고 채널 예시: {ref_channel} (이와 비슷하거나 같은 분야의 전문가 채널을 찾으세요)"
        if ref_channel else
        "참고 채널이 없으므로 주제에 딱 맞는 대표 전문가 채널을 고르세요."
    )
    exclude_note = f"제외할 채널(이미 보여줌): {', '.join(sorted(excl_set))}" if excl_set else ""

    res = ai.ask_json(CHANNEL_PICK.format(
        topic=topic, ref_note=ref_note, exclude_note=exclude_note, rows=rows_txt
    ))
    picked = res.get("channels") if isinstance(res, dict) else []
    by_ch = {p["channel"].lower(): p for p in pool}
    out: list[dict] = []
    seen_out: set[str] = set()
    for item in picked or []:
        ch = (item.get("channel") or "").strip()
        if not ch or ch.lower() in excl_set or ch.lower() in seen_out:
            continue
        seen_out.add(ch.lower())
        meta = by_ch.get(ch.lower(), {})
        out.append({
            "channel": ch,
            "reason": (item.get("reason") or "").strip(),
            "url": meta.get("url", ""),
            "views": meta.get("views", 0),
        })
    return out


def find_tip_videos(topic: str, channels: list[str] | None = None, limit: int = 12) -> list[dict]:
    """선택한 전문가 채널과 주제로 조회수 높은 미사용 꿀팁 영상을 찾는다."""
    topic = (topic or "").strip()
    ch_list = [c.strip() for c in (channels or []) if c and c.strip()]
    ch_set = {c.lower() for c in ch_list}

    queries = [f"{c} {topic}" for c in ch_list[:4]] if ch_list else []
    if not queries:
        queries = [f"{topic} 꿀팁", topic]

    rows: list[dict] = []
    seen_vid: set[str] = set()
    for q in queries:
        for r in kit.youtube_search(q, 25):
            url = r.get("url") or ""
            vid = _extract_vid(url) or url.rsplit("=", 1)[-1].rsplit("/", 1)[-1]
            if not vid or vid in seen_vid:
                continue
            dur = int(r.get("duration") or 0)
            if dur and not (60 <= dur <= 1800):
                continue
            if pipeline.used_before(vid):
                continue
            seen_vid.add(vid)
            author = (r.get("author") or "").strip()
            rows.append({
                "url": url,
                "video_id": vid,
                "title": r.get("title", ""),
                "channel": author,
                "views": int(r.get("views") or 0),
                "is_target_ch": author.lower() in ch_set,
            })

    rows.sort(key=lambda x: (0 if x["is_target_ch"] else 1, -x["views"]))
    return rows[:limit]


def write_tip_script(title: str, transcript: str, topic: str = "", say=lambda m: None, tries: int = 5) -> dict:
    """5~10장 공식 꿀팁 대본 작성 + 코드 검사 + 읽기 검사."""
    src = (transcript or "")[:14000]
    topic_label = topic.strip() or "정보성 꿀팁"
    errs: list[str] = []
    d: dict = {}
    for n in range(1, tries + 1):
        if n == 1:
            say("꿀팁 대본 쓰는 중 (5~10장 공식)")
            d = ai.ask_json(WRITE_TIP.format(topic=topic_label, title=title, transcript=src))
        else:
            say(f"검사에서 걸린 곳 고치는 중 ({n - 1}번째)")
            d = ai.ask_json(FIX_TIP.format(
                topic=topic_label, transcript=src,
                draft=json.dumps(d, ensure_ascii=False), errs="\n- ".join(errs),
            ))
        errs = code_check_tip(d)
        if errs:
            continue
        say("꿀팁 대본 읽기 검사 중")
        r = ai.ask_json(READ_TIP.format(
            topic=topic_label, transcript=src,
            title=" ".join(d["title_lines"]),
            sentences="\n".join(_sentences(d["slides"])),
        ))
        if r.get("ok"):
            d["checks"] = {"code": "통과", "read": "통과", "tries": n}
            return d
        errs = ["읽기 검사: " + p for p in r.get("problems", [])] or ["읽기 검사 불합격"]
    raise ai.AIError(f"대본이 검사를 {tries}번 통과하지 못했어요:\n- " + "\n- ".join(errs))


def run_tip(url: str, account: str, topic: str = "",
            report: Callable[[pipeline.Progress], None] = lambda p: None) -> Path:
    """꿀팁 유튜브 링크 하나 -> 5~10장 캐러셀 한 세트 제작."""
    def at(step: int, frac: float, msg: str):
        pct = int(sum(pipeline.WEIGHT[:step]) + pipeline.WEIGHT[step] * max(0.0, min(1.0, frac)))
        report(pipeline.Progress(step, min(pct, 99), msg))

    at(0, 0, "볼케이노킷·도구 확인 중")
    ok, why = kit.ready()
    if not ok:
        raise pipeline.Stop(why)
    if not shutil.which("claude"):
        raise pipeline.Stop("claude 이 설치되어 있지 않아요.")

    vid = source.video_id(url)
    dup = pipeline.used_before(vid)
    if dup:
        raise pipeline.Stop(dup)

    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    old = sorted((pipeline.DATA / "작업").glob(f"*_{vid}"), reverse=True) if (pipeline.DATA / "작업").is_dir() else []
    work = next((w for w in old if (w / "대본.json").is_file()), None) or pipeline.DATA / "작업" / f"{stamp}_{vid}"
    work.mkdir(parents=True, exist_ok=True)

    at(1, 0, "영상 정보 읽는 중")
    info = source.meta(vid)
    text = source.material(info, work, lambda m: at(1, 0.3, m))

    at(2, 0, "꿀팁 대본 쓰는 중")
    saved = work / "대본.json"
    if saved.is_file():
        at(2, 0.9, "검사를 통과한 대본을 이어서 사용")
        d = json.loads(saved.read_text("utf-8"))
    else:
        d = write_tip_script(info.get("title") or "", text, topic=topic, say=lambda m: at(2, 0.4, m))
    dup = pipeline.used_before("", d["topic_line"])
    if dup:
        raise pipeline.Stop(dup)
    saved.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")

    used: set[str] = set()
    jobs = [("썸네일", " ".join(d["title_lines"]), d["thumb_scene"], d["thumb_search"])]
    jobs += [(f"{i}장", s["text"].replace("\n", " "), s["scene"], s["search"]) for i, s in enumerate(d["slides"], 2)]
    pick_file = work / "고른사진.json"
    picks = [(Path(p[0]), p[1], p[2]) if p else None for p in json.loads(pick_file.read_text("utf-8"))] if pick_file.is_file() else []
    picks = [p if p and p[0].is_file() else None for p in (picks + [None] * len(jobs))[:len(jobs)]]
    for p in picks:
        if p:
            used.add(frames.digest(p[0]))

    def find_photo(name, txt, scene, search_kw, banned, say, why=""):
        try:
            if why:
                raise frames.FrameError(f"최종 검사 불합격: {why}")
            return frames.pick_for(txt, scene, search_kw, work, used, banned, say)
        except frames.FrameError as first:
            say("다른 장면으로 바꿔 찾는 중")
            alt = ai.ask_json(
                f"인스타 캐러셀 한 장의 글: «{txt}». 원래 정한 사진 장면 «{scene}» 으로는 맞는 사진을 못 얻었다({first}). "
                "이 글에 어울리면서 영상에 흔히 나오는 다른 장면 2개(특정인 얼굴 없이: 뒷모습·손·휴대폰 화면·장소 등)와 각 장면을 찾을 한국어 검색어(2~4낱말, 영어·«뉴스» 금지)를 정해라. "
                "JSON: {\"options\":[{\"scene\":\"\",\"search\":\"\"}]}"
            )
            last = first
            for o in alt.get("options", [])[:2]:
                try:
                    return frames.pick_for(txt, o["scene"], o["search"], work, used, banned, say)
                except frames.FrameError as exc:
                    last = exc
            raise pipeline.Stop(f"{name}: {last}")

    for n, (name, txt, scene, search_kw) in enumerate(jobs):
        if picks[n]:
            continue
        picks[n] = find_photo(
            name, txt, scene, search_kw, set(),
            lambda m, n=n, name=name: at(3, n / len(jobs), f"{name} 사진 ({n + 1}/{len(jobs)}) · {m}"),
        )
        pick_file.write_text(json.dumps([(str(p[0]), p[1], p[2]) if p else None for p in picks], ensure_ascii=False), "utf-8")

    title_clean = re.sub(r"[\\/:*?\"<>|]", "", " ".join(d["title_lines"]))[:40].strip()
    run_stamp = "_".join(work.name.split("_")[:2])
    out = pipeline.OUT / f"{run_stamp}_{title_clean.replace(' ', '_')}"
    out.mkdir(parents=True, exist_ok=True)
    render.choose_font(stamp)
    total = len(jobs)

    def draw(k: int) -> Path:
        p = out / (f"{k + 1:02d}_썸네일.jpg" if k == 0 else f"{k + 1:02d}_본문.jpg")
        if k == 0:
            im = render.thumbnail(picks[0][0], d["title_lines"], d["title_keyword"], account)
        else:
            s = d["slides"][k - 1]
            im = render.body(picks[k][0], s["text"], s["keyword"], account, k + 1, total)
        im.save(p, quality=95)
        return p

    files = []
    for k in range(total):
        at(4, k / total, f"{k + 1}/{total}장 그리는 중")
        files.append(draw(k))

    todo = list(range(total))
    for attempt in range(1, 4):
        at(5, 0.1 + 0.25 * (attempt - 1), "완성된 장을 직접 보고 검사 중" if attempt == 1 else f"바꾼 장 다시 검사 중 ({attempt - 1}번째)")
        dark = [{"no": k + 1, "ok": False, "problem": "사진이 너무 어두움"} for k in todo
                if frames.too_dark(Image.open(picks[k][0]))]
        rest = [k for k in todo if k + 1 not in {x["no"] for x in dark}]
        r = ai.ask_json(pipeline.FINAL.format(
            rules=frames.PHOTO_RULES,
            items="\n".join(f"{k + 1}번 그림 {files[k]} — 글: {jobs[k][1]}" for k in rest),
        ), [str(files[k]) for k in rest], timeout=900) if rest else {"slides": []}
        bad = dark + [b for b in r.get("slides", []) if not b.get("ok") and int(b.get("no", 0)) - 1 in rest]
        if not bad:
            break
        if attempt == 3:
            raise pipeline.Stop("최종 검사 불합격: " + " / ".join(f"{b['no']}번 {b.get('problem')}" for b in bad))
        todo = []
        for b in bad:
            k = int(b["no"]) - 1
            name, txt, scene, search_kw = jobs[k]
            at(5, 0.2 + 0.25 * (attempt - 1), f"{name} 사진 바꾸는 중 ({b.get('problem')})")
            banned = {picks[k][1].rsplit("=", 1)[-1]}
            picks[k] = find_photo(
                name, txt, scene, search_kw, banned,
                lambda m, name=name: at(5, 0.3, f"{name} · {m}"),
                why=b.get("problem") or "불합격",
            )
            pick_file.write_text(json.dumps([(str(p[0]), p[1], p[2]) if p else None for p in picks], ensure_ascii=False), "utf-8")
            files[k] = draw(k)
            todo.append(k)

    render.contact(files, out / "전체_미리보기.jpg")
    (out / "설명글.txt").write_text(d.get("caption", "") + "\n\n" + d.get("hashtags", ""), "utf-8")
    meta = dict(
        mode="tips_04", topic=topic, source=url, video=info, script=d,
        photos=[{"file": str(p[0]), "from": p[1], "why": p[2]} for p in picks],
        font=str(render._current["path"]), checks="모두 통과",
    )
    (out / "검사결과.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), "utf-8")
    pipeline.remember(dict(video_id=vid, topic_line=d["topic_line"], date=stamp, folder=str(out)))
    report(pipeline.Progress(5, 100, "다 만들었어요!"))
    return out
