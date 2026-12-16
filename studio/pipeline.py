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

from . import ai, frames, kit, render, script, source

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


def run(url: str, account: str, report: Callable[[Progress], None] = lambda p: None) -> Path:
    done_w = 0

    def at(step: int, frac: float, msg: str):
        pct = int(sum(WEIGHT[:step]) + WEIGHT[step] * max(0.0, min(1.0, frac)))
        report(Progress(step, min(pct, 99), msg))

    # 1. 준비
    at(0, 0, "볼케이노킷·도구 확인 중")
    ok, why = kit.ready()
    if not ok:
        raise Stop(why)
    for tool in ("claude",):
        if not shutil.which(tool):
            raise Stop(f"{tool} 이 설치되어 있지 않아요.")
    vid = source.video_id(url)
    dup = used_before(vid)
    if dup:
        raise Stop(dup)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    # 같은 영상으로 하다 멈춘 작업이 있으면 그 폴더를 이어서 쓴다 (통과한 대본·고른 사진 재사용)
    old = sorted((DATA / "작업").glob(f"*_{vid}"), reverse=True) if (DATA / "작업").is_dir() else []
    work = next((w for w in old if (w / "대본.json").is_file()), None) or DATA / "작업" / f"{stamp}_{vid}"
    work.mkdir(parents=True, exist_ok=True)

    # 2. 받아쓰기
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
        d = script.write(info.get("title") or "", text, lambda m: at(2, 0.4, m))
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
        if attempt == 3:
            raise Stop("최종 검사 불합격: " + " / ".join(f"{b['no']}번 {b.get('problem')}" for b in bad))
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
    meta = dict(source=url, video=info, script=d, photos=[{"file": str(p[0]), "from": p[1], "why": p[2]} for p in picks],
                font=str(render._current["path"]), checks="모두 통과")
    (out / "검사결과.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), "utf-8")
    remember(dict(video_id=vid, topic_line=d["topic_line"], date=stamp, folder=str(out)))
    report(Progress(5, 100, "다 만들었어요!"))
    return out
