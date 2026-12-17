"""9칸 카드뉴스 한 장 (예: «나이 들수록 진짜 귀해지는 사람들» 3×3 캐릭터 인포그래픽).

순서
1. 기획(클로드): 제목·강조 낱말·9칸 문구·칸마다 장면·맨 아래 한 줄·캐릭터 설정·대표 색.
   레퍼런스 그림을 주면 클로드가 그 그림을 직접 보고 그림체·색을 읽어 기획에 반영한다.
2. 그림(클로드): 칸마다 클로드가 SVG(코드로 그리는 그림)로 같은 주인공 캐릭터를 그린다(9칸 동시에).
   그림 안에는 글자를 넣지 않는다.
3. 짜기(이 PC): 9칸 그림에 제목·번호·칸 문구·테두리·맨 아래 한 줄을 직접 그린다(한글 깨짐 없음).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw, ImageFont

from concurrent.futures import ThreadPoolExecutor

from . import ai, character, pipeline, render

W, H = 1080, 1350                 # 인스타 세로 4:5
OUT_ROOT = pipeline.ROOT / "결과물"

# 모양: 9칸(3×3 번호) · 2×4 공감 체크리스트(빈 체크칸 · «몇 개 해당?» 댓글 유도)
LAYOUTS = {
    "grid9": {"name": "9칸 카드뉴스", "n": 9, "cols": 3, "rows": 3, "cell": (600, 600), "max_len": 9, "top": 35},
    "check8": {"name": "2×4 공감 체크리스트", "n": 8, "cols": 2, "rows": 4, "cell": (720, 384), "max_len": 12, "top": 48},
    "pick6": {"name": "3×2 번호 고르기", "n": 6, "cols": 3, "rows": 2, "cell": (420, 712), "max_len": 7, "top": 30},
}
TAGS = {"grid9": "9칸", "check8": "체크8칸", "pick6": "고르기6칸"}
DESCS = {"grid9": "(3×3 · 번호)", "check8": "(8칸 · «몇 개 해당?» 댓글 유도)", "pick6": "(6칸 · «몇 번 골라?» 댓글 유도)"}

KIND_NOTE = {
    "grid9": "",
    "check8": ("[모양: 2×4 공감 체크리스트] 보는 사람이 «나도 이거!» 하며 몇 개 해당되는지 세어 보게 만든다. "
               "title 은 «~ 공감되면 몇 개?», «~하는 사람 특징» 같은 체크 유도형. items 는 누구나 겪는 구체적 상황·습관을 "
               "짧게(예: «답장 미루다 까먹음»). bottom 은 댓글 유도 한 줄(예: «몇 개 해당되는지 댓글로 알려 주세요!»)."),
    "pick6": ("[모양: 3×2 번호 고르기] 보는 사람이 6개 중 하나를 골라 번호를 댓글로 달게 만든다. "
              "title 은 «당신의 선택은?», «~ 하나만 고른다면?» 같은 선택 유도형. items 는 서로 뚜렷이 다른 선택지 6개(취향·유형·상황 반응). "
              "bottom 은 댓글 유도 한 줄(예: «나는 몇 번? 댓글로 골라 주세요!»)."),
}

PLAN = """너는 인스타 «9칸 카드뉴스» 기획자다. [주제]로 한 장짜리 {cols}×{rows} 칸 캐릭터 인포그래픽을 기획해 JSON으로만 답하라.
{ref_note}
{kind_note}
[주제] {topic}
[계정 주제] {account_topic}

규칙:
1. title: 맨 위 큰 제목 한 줄(14~20자). 공감·저장하고 싶게, 흔한 «충격·모르면 손해» 금지.
2. highlight: title 안에 그대로 있는 강조 부분(2~8자). 밑줄로 강조된다.
3. items: 정확히 {n}개. 각 항목 lines 는 1~2줄 배열(한 줄 {max_len}자 이내, 합쳐서 자연스러운 한 구절). {n}개가 서로 겹치지 않게.
4. 각 항목 scene: 그 칸 그림 장면을 영어로 한 문장. 같은 주인공 캐릭터가 그 행동·태도를 보여 주는 구체적 장면(소품·상대 인물 가능). 글자·말풍선 글씨 금지.
5. bottom: 맨 아래 결론 한 줄(18~30자). 앞에 «*» 은 붙이지 않는다.
6. character: 모든 칸에 나올 주인공 캐릭터 설정을 영어로(나이대·체형·머리·옷 기본색).
7. style: 그림체를 영어로(예: cute flat korean webtoon illustration, thick clean outlines, soft pastel colors).
8. color: 테두리·번호·강조에 쓸 대표 색 #RRGGBB (밝은 배경 위에서 또렷한 색).
9. caption: 인스타 설명글 2~3문장, hashtags: 해시태그 5개 한 줄.

JSON 형식:
{{"title":"","highlight":"","items":[{{"lines":["",""],"scene":""}}],"bottom":"","character":"","style":"","color":"#E8792B","caption":"","hashtags":""}}
"""

REF_NOTE = ("[레퍼런스 그림] 함께 준 그림을 직접 보고 그 그림체(선 굵기·색감·캐릭터 비율)와 대표 색을 style·color·character 에 "
            "그대로 옮겨라. 그림 속 글 내용은 베끼지 말고 [주제]에 맞게 새로 쓴다.")

SUGGEST = """인스타 «9칸 카드뉴스»(한 장에 3×3 칸 · 칸마다 짧은 특징 하나 + 캐릭터 그림) 주제를 8개 추천하라.
예: «나이 들수록 진짜 귀해지는 사람들», «돈이 새는 집의 9가지 습관».
[계정 주제] {account_topic}
[이미 쓴 주제] {used}
조건: 9가지로 나열하기 좋은 주제, 공감·저장·공유가 잘 되는 생활·관계·돈·건강 쪽, 서로 겹치지 않게, 각 14~22자.
JSON: {{"topics":["", ...]}}"""


class Grid9Error(Exception):
    pass


# ---------- 기획 ----------
SUGGEST_CHECK = """인스타 «2×4 공감 체크리스트»(한 장에 8칸 · 칸마다 누구나 겪는 상황 하나 + 캐릭터 그림 · «몇 개 해당?» 댓글 유도) 주제를 8개 추천하라.
예: «연애할 때 나만 이런가? 공감 체크», «집순이 공감되면 몇 개?», «MBTI 극I 특징 체크».
[계정 주제] {account_topic}
[이미 쓴 주제] {used}
조건: 보는 사람이 자기 얘기라 느끼고 개수를 댓글로 달고 싶은 주제, 서로 겹치지 않게, 각 12~22자.
JSON: {{"topics":["", ...]}}"""


SUGGEST_PICK = """인스타 «3×2 번호 고르기»(한 장에 6칸 · 칸마다 선택지 하나 + 캐릭터 그림 · «몇 번 골라?» 댓글 유도) 주제를 8개 추천하라.
예: «무인도에 딱 하나 가져간다면?», «내 연애 스타일은 몇 번?», «주말에 제일 하고 싶은 것은?».
[계정 주제] {account_topic}
[이미 쓴 주제] {used}
조건: 6개 선택지로 나누기 좋고 누구나 하나쯤 고르고 싶은 주제, 서로 겹치지 않게, 각 12~22자.
JSON: {{"topics":["", ...]}}"""


def suggest_topics(account_topic: str, kind: str = "grid9") -> list[str]:
    used = [h.get("topic", "") for h in _history()][-20:]
    tpl = {"check8": SUGGEST_CHECK, "pick6": SUGGEST_PICK}.get(kind, SUGGEST)
    r = ai.ask_json(tpl.format(account_topic=account_topic or "생활 정보", used=", ".join(used) or "없음"),
                    timeout=300)
    return [t.strip() for t in (r.get("topics") or []) if isinstance(t, str) and t.strip()][:8]


def check_plan(d: dict, kind: str = "grid9") -> list[str]:
    lay = LAYOUTS[kind]
    errs = []
    if not d.get("title"):
        errs.append("제목 없음")
    if d.get("highlight") and d["highlight"] not in d.get("title", ""):
        errs.append("강조 부분이 제목 안에 없음")
    items = d.get("items") or []
    if len(items) != lay["n"]:
        errs.append(f"칸이 {len(items)}개 ({lay['n']}개 필요)")
    for i, it in enumerate(items, 1):
        lines = it.get("lines") or []
        if not 1 <= len(lines) <= 2 or any(not l.strip() or len(l) > lay["max_len"] for l in lines):
            errs.append(f"{i}칸 문구는 1~2줄·한 줄 {lay['max_len']}자 이내여야 함 ({lines})")
        if not it.get("scene"):
            errs.append(f"{i}칸 장면 설명 없음")
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", d.get("color", "")):
        errs.append("대표 색 형식이 #RRGGBB 가 아님")
    if not d.get("bottom"):
        errs.append("맨 아래 한 줄 없음")
    return errs


def make_plan(topic: str, account_topic: str, ref: Path | None, say=lambda m: None, kind: str = "grid9") -> dict:
    lay = LAYOUTS[kind]
    prompt = PLAN.format(topic=topic, account_topic=account_topic or "생활 정보",
                         ref_note=REF_NOTE if ref else "", kind_note=KIND_NOTE[kind],
                         n=lay["n"], cols=lay["cols"], rows=lay["rows"], max_len=lay["max_len"])
    images = [str(ref)] if ref else None
    errs: list[str] = []
    for n in range(3):
        say(f"{lay['name']} 기획 쓰는 중…" if n == 0 else f"기획 다시 쓰는 중… ({'; '.join(errs)[:60]})")
        p = prompt if n == 0 else prompt + "\n\n지난 답의 문제: " + "; ".join(errs) + "\n문제를 고쳐 다시 써라."
        d = ai.ask_json(p, images, timeout=600)
        errs = check_plan(d, kind)
        if not errs:
            return d
    raise Grid9Error("기획이 규칙을 못 맞췄어요: " + "; ".join(errs))


CELL_PROMPT = """인스타 «9칸 카드뉴스»의 한 칸 그림을 SVG 로 그려라.
[이 칸의 글] {text}
[보여야 할 장면] {scene}
[주인공(모든 칸 똑같이)] {character}
[그림 느낌] {style}

규칙:
- <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}"> 로 시작. 배경은 밝은 단색이나 아주 단순한 배경으로 화면 전체를 채운다.
- 위쪽 {top}%는 글 두 줄이 들어갈 자리라 비워 둔다(배경색만 · 머리·소품도 넘어오지 않게). 주인공과 소품은 아래 {rest}%에 크게.
- 주인공 생김새(머리·얼굴·체형·옷 색)는 위 설정 그대로. 귀엽고 둥근 웹툰 캐릭터, 굵은 외곽선, 볼터치.
- 글이 말하는 행동·태도가 그림만 봐도 보이게(표정·몸짓·소품).
- 그림 안에 글자·숫자·로고를 넣지 않는다. <text>, <image>, 외부 링크, filter 금지. path·circle·ellipse·rect·polygon·gradient 만.
- 실제 사람·연예인을 닮게 그리지 않는다.
답은 ```svg 블록 하나만."""


def draw_cells(d: dict, folder: Path, say=lambda m: None, kind: str = "grid9") -> list[Path]:
    """클로드가 칸 그림을 SVG 로 그린다(동시에 · 이미 그린 칸은 건너뜀). 칸마다 3번까지 다시 시도."""
    character._qt()   # 그림 변환 창구는 주 스레드에서 먼저 만든다
    folder.mkdir(parents=True, exist_ok=True)
    n, (cw, ch), top = LAYOUTS[kind]["n"], LAYOUTS[kind]["cell"], LAYOUTS[kind]["top"]
    outs = [folder / f"칸{i + 1}.png" for i in range(n)]
    done = [sum(o.is_file() for o in outs)]

    def one(i: int) -> Path:
        if outs[i].is_file():
            return outs[i]
        it, last = d["items"][i], None
        for k in range(3):
            try:
                svg = character._svg_from(ai.ask_text(CELL_PROMPT.format(
                    text=" ".join(it["lines"]), scene=it["scene"], character=d["character"],
                    style=d["style"], w=cw, h=ch, top=top, rest=100 - top), timeout=900))
                outs[i].with_suffix(".svg").write_text(svg, "utf-8")
                character.svg_to_png(svg, outs[i], (cw, ch))
                done[0] += 1
                say(f"클로드가 칸 그림 그리는 중… {done[0]}/{n}")
                return outs[i]
            except (character.CharError, ai.AIError) as exc:
                last = exc
                time.sleep(2 * (k + 1))
        raise Grid9Error(f"{i + 1}칸 그림을 못 그렸어요: {last}")

    say(f"클로드가 칸 그림 그리는 중… 0/{n} (2~5분)")
    with ThreadPoolExecutor(max_workers=n) as ex:
        return list(ex.map(one, range(n)))


# ---------- 짜기 ----------
def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(render.installed_fonts()[0]), size)


def _fit(draw: ImageDraw.ImageDraw, text: str, max_w: int, size: int, min_size: int = 18) -> ImageFont.FreeTypeFont:
    while size > min_size and draw.textlength(text, font=_font(size)) > max_w:
        size -= 2
    return _font(size)


def _hex(c: str) -> tuple[int, int, int]:
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def compose(d: dict, cells: list[Image.Image], account: str, out: Path, kind: str = "grid9") -> Path:
    lay = LAYOUTS[kind]
    cols, rows = lay["cols"], lay["rows"]
    col = _hex(d["color"])
    im = Image.new("RGB", (W, H), "white")
    dr = ImageDraw.Draw(im)
    # 제목 (강조 부분 아래 굵은 색 밑줄)
    title, hl = d["title"], d.get("highlight", "")
    tf = _fit(dr, title, W - 80, 66)
    tw = dr.textlength(title, font=tf)
    x0, y0 = (W - tw) / 2, 34
    if hl and hl in title:
        hx = x0 + dr.textlength(title[:title.index(hl)], font=tf)
        hw = dr.textlength(hl, font=tf)
        bb = dr.textbbox((x0, y0), title, font=tf)
        dr.rectangle((hx, bb[3] + 4, hx + hw, bb[3] + 12), fill=col)
    dr.text((x0, y0), title, font=tf, fill=(17, 17, 17))
    if account:
        af = _font(22)
        handle = "@" + account.lstrip("@")
        dr.text((W - 44 - dr.textlength(handle, font=af), 118), handle, font=af, fill=(90, 90, 90))
    # 칸 격자
    gx, gy, gap = 40, 152, 18
    cw = (W - gx * 2 - gap * (cols - 1)) // cols
    bottom_h = 80
    chh = (H - gy - bottom_h - gap * (rows - 1) - 10) // rows
    nf = _font(26)
    for i, (it, cell) in enumerate(zip(d["items"], cells)):
        r, c = divmod(i, cols)
        x, y = gx + c * (cw + gap), gy + r * (chh + gap)
        pic = cell.copy()
        scale = max(cw / pic.width, chh / pic.height)
        pic = pic.resize((int(pic.width * scale) + 1, int(pic.height * scale) + 1), Image.LANCZOS)
        left, top = (pic.width - cw) // 2, (pic.height - chh) // 2
        im.paste(pic.crop((left, top, left + cw, top + chh)), (x, y))
        dr.rectangle((x, y, x + cw, y + chh), outline=col, width=6)
        if kind == "check8":   # 빈 체크칸 — 보는 사람이 마음속으로 체크
            dr.rounded_rectangle((x + 12, y + 12, x + 48, y + 48), radius=6, fill="white", outline=col, width=4)
        else:
            dr.ellipse((x + 10, y + 10, x + 50, y + 50), fill=col)
            num = str(i + 1)
            dr.text((x + 30 - dr.textlength(num, font=nf) / 2, y + 13), num, font=nf, fill="white")
        lines = [l.strip() for l in it["lines"] if l.strip()]
        size = min(_fit(dr, l, cw - 74, 36).size for l in lines)
        lf = _font(size)
        ly = y + 20
        for l in lines:
            lw = dr.textlength(l, font=lf)
            dr.text((max(x + (cw - lw) / 2, x + 58), ly), l, font=lf, fill=(17, 17, 17),
                    stroke_width=3, stroke_fill="white")
            ly += size + 8
    # 맨 아래 한 줄
    bt = "*" + d["bottom"].lstrip("*")
    bf = _fit(dr, bt, W - 80, 36)
    dr.text(((W - dr.textlength(bt, font=bf)) / 2, H - bottom_h + 14), bt, font=bf, fill=col)
    im.save(out, quality=95)
    return out


# ---------- 전체 ----------
def _history() -> list[dict]:
    f = pipeline.DATA / "grid9_history.json"
    return json.loads(f.read_text("utf-8")) if f.is_file() else []


def _remember(topic: str, folder: Path) -> None:
    f = pipeline.DATA / "grid9_history.json"
    h = _history() + [{"topic": topic, "folder": str(folder), "date": time.strftime("%Y-%m-%d %H:%M")}]
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(h[-200:], ensure_ascii=False, indent=1), "utf-8")


def make(topic: str, account: str, account_topic: str, ref: Path | None,
         say: Callable[[str], None] = lambda m: None, kind: str = "grid9") -> Path:
    if kind not in LAYOUTS:
        raise Grid9Error(f"모르는 모양이에요: {kind}")
    tag = TAGS[kind]
    topic = topic.strip()
    if not topic:
        raise Grid9Error("주제를 넣거나 추천에서 골라 주세요.")
    if ref and not ref.is_file():
        raise Grid9Error("레퍼런스 그림 파일을 찾을 수 없어요. 다시 골라 주세요.")
    d = make_plan(topic, account_topic, ref, say, kind)
    d["kind"] = kind
    safe = re.sub(r"[^0-9A-Za-z가-힣]+", "_", d["title"]).strip("_")[:40]
    folder = OUT_ROOT / f"{time.strftime('%Y%m%d_%H%M%S')}_{tag}_{safe}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "기획.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
    paths = draw_cells(d, folder / "칸그림", say, kind)
    say("칸에 글자 넣는 중…")
    cells = []
    for c in paths:
        with Image.open(c) as g:
            cells.append(g.convert("RGB"))
    out = compose(d, cells, account, folder / f"{tag}카드.jpg", kind)
    (folder / "설명글.txt").write_text(d.get("caption", "") + "\n\n" + d.get("hashtags", ""), "utf-8")
    _remember(topic, folder)
    return out
