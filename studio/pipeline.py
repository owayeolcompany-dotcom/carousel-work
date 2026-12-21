"""유튜브 링크 하나 → 캐러셀 한 세트. 단계마다 진행 상황을 알린다."""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PIL import Image

from . import ai, community, frames, kit, render, script, source

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "결과물"
DATA = ROOT / "data"
HISTORY = DATA / "사용한_소재.json"

STEPS = ["준비 확인", "영상 내용 읽기", "대본 쓰기·검사", "장면 사진 고르기", "장 그리기", "최종 검사"]
WEIGHT = [3, 15, 20, 45, 7, 10]


@dataclass
class Progress:
    step: int          # 0부터
    percent: int       # 0~100 전체
    message: str


class Stop(RuntimeError):
    pass


def history() -> list[dict]:
    if HISTORY.is_file():
        return json.loads(HISTORY.read_text("utf-8"))
    return []


def _tokens(s: str) -> set[str]:
    return set(re.findall(r"[가-힣A-Za-z0-9]{2,}", s))


def used_before(vid: str, topic: str = "") -> str:
    for h in history():
        if h.get("video_id") == vid:
            return f"이미 쓴 영상이에요 ({h.get('date')} «{h.get('topic_line')}»)"
        if topic:
            a, b = _tokens(topic), _tokens(h.get("topic_line", ""))
            if a and b and len(a & b) / len(a | b) >= 0.6:
                return f"이미 쓴 소재와 내용이 같아요 («{h.get('topic_line')}»)"
    return ""


def remember(entry: dict) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    h = history()
    h.append(entry)
    HISTORY.write_text(json.dumps(h, ensure_ascii=False, indent=1), "utf-8")


FINAL = """완성된 인스타 캐러셀 장들이다. 그림 파일을 Read 로 하나씩 직접 열어 보고 장마다 판정하라.
사진 기준:
{rules}
- 글씨가 화면 밖으로 나가거나 이름표·진행 막대와 겹치면 안 된다.
불합격이면 problem 에 어긴 기준을 한 줄로.
장 목록:
{items}
JSON: {{"slides":[{{"no":1,"ok":true,"problem":""}}]}}
"""


def _words(text) -> list[str]:
    return [w.strip() for w in str(text or "").split(",") if w.strip()]


def run(url: str, account: str, report: Callable[[Progress], None] = lambda p: None, style: dict | None = None) -> Path:
    """url: 유튜브 영상 또는 커뮤니티 글 주소. style: {design, accent} (설정의 디자인 고르기)."""
    style = style or {}
    render.set_style(**{k: v for k, v in style.items() if k in render.DEFAULT_STYLE})   # 사진 고를 때(얼굴 큰 장면 피하기)부터 쓴다
    url = (url or "").strip()
    how = style.get("find") or {}
    issue = ""
    if not url and how.get("how") == "issue":
        from . import recommend
        report(Progress(0, 1, "요즘 이슈 찾는 중"))
        pick = recommend.find_issue(how.get("field", ""), how.get("custom", ""), list(how.get("sites") or []),
                                    _words(how.get("exclude")), lambda m: report(Progress(0, 2, m)), react=how.get("react", True))
        url, issue = pick["url"], pick.get("issue", "")
    elif not url or (not url.startswith("http") and not re.fullmatch(r"[A-Za-z0-9_-]{11}", url)):
        # 소재 기준(문장·낱말)으로 유튜브에서 터진 영상 중 안 쓴 것을 고른다
        from . import recommend
        crit = url or how.get("criterion", "")
        if not crit:
            raise Stop("찾을 소재가 없어요. 링크를 넣거나 «자동제작»에서 소재 기준을 적어 주세요.")
        report(Progress(0, 1, f"«{crit}» 소재 찾는 중"))
        row = recommend.find(crit, {k: how.get(k) for k in ("min_views", "months", "max_sec", "korean_only", "exclude", "kind", "tags")},
                             lambda m: report(Progress(0, 2, m)))
        url = row["url"]
    # 유튜브가 아닌 주소(커뮤니티 글·뉴스 기사)는 그 글을 읽어 재료로 쓴다
    is_post = community.is_community(url) or (url.startswith("http") and not re.search(r"youtu\.?be", url))
    done_w = 0

    def at(step: int, frac: float, msg: str):
        pct = int(sum(WEIGHT[:step]) + WEIGHT[step] * max(0.0, min(1.0, frac)))
        report(Progress(step, min(pct, 99), msg))

    # 1. 준비
    at(0, 0, "볼케이노킷·도구 확인 중")
    ok, why = kit.ready()
    if not ok:
        raise Stop(why)
    for tool in ("codex" if ai.engine() == "codex" else "claude",):
        if not shutil.which(tool):
            raise Stop(f"{tool} 이 설치되어 있지 않아요.")
    vid = community.post_id(url) if is_post else source.video_id(url)
    dup = used_before(vid)
    if dup:
        raise Stop(dup)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    # 같은 영상으로 하다 멈춘 작업이 있으면 그 폴더를 이어서 쓴다 (통과한 대본·고른 사진 재사용)
    old = sorted((DATA / "작업").glob(f"*_{vid}"), reverse=True) if (DATA / "작업").is_dir() else []
    work = next((w for w in old if (w / "대본.json").is_file()), None) or DATA / "작업" / f"{stamp}_{vid}"
    work.mkdir(parents=True, exist_ok=True)

    # 2. 받아쓰기
    if is_post:
        at(1, 0, "커뮤니티 글 읽는 중")
        info, text = community.material(url, work, lambda m: at(1, 0.3, m))
    else:
        at(1, 0, "영상 정보 읽는 중")
        info = source.meta(vid)
        text = source.material(info, work, lambda m: at(1, 0.3, m))

    # 3. 대본
    at(2, 0, "대본 쓰는 중")
    saved = work / "대본.json"
    if saved.is_file():
        at(2, 0.9, "검사를 통과한 대본을 이어서 사용")
        d = json.loads(saved.read_text("utf-8"))
    else:
        note = ""
        if issue:
            note = (f"[이슈 방식] 주 소재: {issue}. 그날 소식을 그대로 옮기지 말고 주 소재 안의 이야기 하나(일이 시작된 계기, "
                    "한쪽이 했던 뜻밖의 대응, 당사자가 했던 말 같은 것)로 쓴다. 주변 사람 근황이나 비슷한 다른 사건으로 넘어가지 않는다. "
                    "기사로 확인되는 사실만 쓴다.")
        d = script.write(info.get("title") or "", text, lambda m: at(2, 0.4, m), count=style.get("slides"),
                         hook=style.get("hook") or "hide", rules=list(style.get("rules") or []), note=note)
    dup = used_before("", d["topic_line"])
    if dup:
        raise Stop(dup)
    (work / "대본.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")

    # 4. 사진
    used: set[str] = set()
    jobs = [("썸네일", " ".join(d["title_lines"]), d["thumb_scene"], d["thumb_search"])]
    jobs += [(f"{i}장", s["text"].replace("\n", " "), s["scene"], s["search"]) for i, s in enumerate(d["slides"], 2)]
    pick_file = work / "고른사진.json"
    picks = [(Path(p[0]), p[1], p[2]) if p else None for p in json.loads(pick_file.read_text("utf-8"))] if pick_file.is_file() else []
    # 자리는 그대로 두고, 사진 파일이 없어진 장만 다시 고른다(순서가 밀리지 않게)
    picks = [p if p and p[0].is_file() else None for p in (picks + [None] * len(jobs))[:len(jobs)]]
    for p in picks:
        if p:
            used.add(frames.digest(p[0]))
    def find(name, txt, scene, search, banned, say, why=""):
        """정한 장면 → 안 나오면 글에 어울리는 다른 장면 2개로 다시 찾기.
        최종 검사에서 떨어진 장(why 있음)은 같은 후보 더미에서 또 고르지 않고 바로 다른 장면으로 찾는다."""
        try:
            if why:
                raise frames.FrameError(f"최종 검사 불합격: {why}")
            return frames.pick_for(txt, scene, search, work, used, banned, say)
        except frames.FrameError as first:
            say("다른 장면으로 바꿔 찾는 중")
            alt = ai.ask_json(f"인스타 캐러셀 한 장의 글: «{txt}». 원래 정한 사진 장면 «{scene}» 으로는 맞는 사진을 못 얻었다({first}). "
                              "이 글에 어울리면서 영상에 흔히 나오는 다른 장면 2개(특정인 얼굴 없이: 뒷모습·손·휴대폰 화면·장소 등)와 각 장면을 찾을 한국어 검색어(2~4낱말, 영어·«뉴스» 금지)를 정해라. "
                              "JSON: {\"options\":[{\"scene\":\"\",\"search\":\"\"}]}")
            last = first
            for o in alt.get("options", [])[:2]:
                try:
                    return frames.pick_for(txt, o["scene"], o["search"], work, used, banned, say)
                except frames.FrameError as exc:
                    last = exc
            raise Stop(f"{name}: {last}")

    for n, (name, txt, scene, search) in enumerate(jobs):
        if picks[n]:
            continue

        def say(m, n=n, name=name):
            at(3, n / len(jobs), f"{name} 사진 ({n + 1}/{len(jobs)}) · {m}")
        picks[n] = find(name, txt, scene, search, set(), say)
        pick_file.write_text(json.dumps([(str(p[0]), p[1], p[2]) if p else None for p in picks], ensure_ascii=False), "utf-8")

    # 5. 그리기
    title_clean = re.sub(r"[\\/:*?\"<>|]", "", " ".join(d["title_lines"]))[:40].strip()
    run_stamp = "_".join(work.name.split("_")[:2])  # 이어서 해도 결과 폴더는 하나
    out = OUT / f"{run_stamp}_{title_clean.replace(' ', '_')}"
    out.mkdir(parents=True, exist_ok=True)
    st = render.set_style(**{k: v for k, v in style.items() if k in render.DEFAULT_STYLE})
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

    # 6. 최종 검사 — 처음엔 전체, 그 뒤엔 바꾼 장만 다시 본다 (통과한 장을 다시 흔들지 않게)
    todo = list(range(total))
    remaining: list[str] = list(d.get("remaining") or [])
    for attempt in range(1, 4):
        at(5, 0.1 + 0.25 * (attempt - 1), "완성된 장을 직접 보고 검사 중" if attempt == 1 else f"바꾼 장 다시 검사 중 ({attempt - 1}번째)")
        # 코드로 먼저: 어두워서 알아볼 수 없는 사진은 AI 판정 없이 불합격
        dark = [{"no": k + 1, "ok": False, "problem": "사진이 너무 어두움"} for k in todo
                if frames.too_dark(Image.open(picks[k][0]))]
        rest = [k for k in todo if k + 1 not in {d["no"] for d in dark}]
        r = ai.ask_json(FINAL.format(rules=frames.PHOTO_RULES, items="\n".join(f"{k + 1}번 그림 {files[k]} — 글: {jobs[k][1]}" for k in rest)),
                        [str(files[k]) for k in rest], timeout=900) if rest else {"slides": []}
        bad = dark + [b for b in r.get("slides", []) if not b.get("ok") and int(b.get("no", 0)) - 1 in rest]
        if not bad:
            break
        if attempt == 3:   # 고쳐도 남으면 가장 잘된 판으로 저장하고 남은 곳을 «확인할 곳.txt» 에 적는다
            remaining += [f"{b['no']}번 장: {b.get('problem')}" for b in bad]
            break
        todo = []
        for b in bad:
            k = int(b["no"]) - 1
            name, txt, scene, search = jobs[k]
            at(5, 0.2 + 0.25 * (attempt - 1), f"{name} 사진 바꾸는 중 ({b.get('problem')})")
            banned = {picks[k][1].rsplit("=", 1)[-1]}
            picks[k] = find(name, txt, scene, search, banned, lambda m, name=name: at(5, 0.3, f"{name} · {m}"), why=b.get("problem") or "불합격")
            pick_file.write_text(json.dumps([(str(p[0]), p[1], p[2]) if p else None for p in picks], ensure_ascii=False), "utf-8")
            files[k] = draw(k)
            todo.append(k)

    render.contact(files, out / "전체_미리보기.jpg")
    (out / "설명글.txt").write_text(d.get("caption", "") + "\n\n" + d.get("hashtags", ""), "utf-8")
    if remaining:
        (out / "확인할 곳.txt").write_text("검사에서 끝까지 남은 곳이에요. 그 장만 보고 괜찮으면 그대로 쓰세요.\n\n- "
                                       + "\n- ".join(remaining) + "\n", "utf-8")
    meta = dict(source=url, video=info, script=d, photos=[{"file": str(p[0]), "from": p[1], "why": p[2]} for p in picks],
                font=str(render._current["path"]), style=render.style(),
                account=account, checks="확인할 곳 있음" if remaining else "모두 통과", remaining=remaining)
    (out / "검사결과.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), "utf-8")
    remember(dict(video_id=vid, topic_line=d["topic_line"], date=stamp, folder=str(out)))
    report(Progress(5, 100, "다 만들었어요!"))
    return out


def cover_info(folder: Path) -> dict:
    """표지 고치기 화면에 보여 줄 지금 표지 정보."""
    m = json.loads((folder / "검사결과.json").read_text("utf-8"))
    d = m["script"]
    return dict(title_lines=d["title_lines"], keyword=d["title_keyword"], photo=m["photos"][0]["file"],
                photos=[p["file"] for p in m["photos"]], account=m.get("account", ""), style=m.get("style") or {})


def redraw_cover(folder: Path, title_lines: list[str], keyword: str, photo: str | None = None,
                 account: str | None = None) -> Path:
    """표지(01번)만 새 글·사진으로 다시 그린다. 본문 장은 건드리지 않는다."""
    meta_f = folder / "검사결과.json"
    m = json.loads(meta_f.read_text("utf-8"))
    lines = [l.strip() for l in title_lines if l.strip()]
    if not lines:
        raise ValueError("표지 글을 한 줄 이상 적어 주세요.")
    if not keyword or not any(keyword in l for l in lines):
        raise ValueError("강조할 낱말은 표지 글 안에 그대로 있어야 해요.")
    ph = Path(photo or m["photos"][0]["file"])
    if not ph.is_file():
        raise ValueError("고른 사진 파일이 없어요.")
    st = m.get("style") or {}
    render.set_style(**{k: v for k, v in st.items() if k in render.DEFAULT_STYLE})
    acc = account if account is not None else m.get("account", "")
    im = render.thumbnail(ph, lines, keyword, acc)
    out = next(iter(sorted(folder.glob("01_*.jpg"))), folder / "01_썸네일.jpg")
    im.save(out, quality=95)
    m["script"]["title_lines"], m["script"]["title_keyword"] = lines, keyword
    m["photos"][0]["file"] = str(ph)
    meta_f.write_text(json.dumps(m, ensure_ascii=False, indent=1), "utf-8")
    files = sorted(p for p in folder.glob("[0-9][0-9]_*.jpg"))
    render.contact(files, folder / "전체_미리보기.jpg")
    return out
