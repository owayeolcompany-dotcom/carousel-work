"""9칸 카드뉴스 한 장 (예: «나이 들수록 진짜 귀해지는 사람들» 3×3 캐릭터 인포그래픽).

순서
1. 기획(클로드): 제목·강조 낱말·9칸 문구·칸마다 장면·맨 아래 한 줄·캐릭터 설정·대표 색.
   레퍼런스 그림을 주면 클로드가 그 그림을 직접 보고 그림체·색을 읽어 기획에 반영한다.
2. 그림(구글 플로우 · 볼케이노킷 /flow): 9장면을 3×3 한 장으로 한 번에 그린다(같은 캐릭터 유지 · 요청 1번).
   레퍼런스 그림은 플로우에 참조로 붙여 그림체를 맞춘다. 그림 안에는 글자를 넣지 않는다.
3. 짜기(이 PC): 그림을 9칸으로 자르고 제목·번호·칸 문구·테두리·맨 아래 한 줄을 직접 그린다(한글 깨짐 없음).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw, ImageFont

from . import ai, kit, pipeline, render

W, H = 1080, 1350                 # 인스타 세로 4:5
MODEL = "Nano Banana 2.1"
PROJ_FILE = pipeline.DATA / "grid9_flow_project.json"
OUT_ROOT = pipeline.ROOT / "결과물"
FIND_TRIES = 40                   # 그림 나올 때까지 확인 횟수(4.5초 간격 · 약 3분)

PLAN = """너는 인스타 «9칸 카드뉴스» 기획자다. [주제]로 한 장짜리 3×3 캐릭터 인포그래픽을 기획해 JSON으로만 답하라.
{ref_note}
[주제] {topic}
[계정 주제] {account_topic}

규칙:
1. title: 맨 위 큰 제목 한 줄(14~20자). 공감·저장하고 싶게, 흔한 «충격·모르면 손해» 금지.
2. highlight: title 안에 그대로 있는 강조 부분(2~8자). 밑줄로 강조된다.
3. items: 정확히 9개. 각 항목 lines 는 1~2줄 배열(한 줄 8자 이내, 합쳐서 자연스러운 한 구절). 9개가 서로 겹치지 않게.
4. 각 항목 scene: 그 칸 그림 장면을 영어로 한 문장. 같은 주인공 캐릭터가 그 행동·태도를 보여 주는 구체적 장면(소품·상대 인물 가능). 글자·말풍선 글씨 금지.
5. bottom: 맨 아래 결론 한 줄(18~30자). 앞에 «*» 은 붙이지 않는다.
6. character: 9칸 모두에 나올 주인공 캐릭터 설정을 영어로(나이대·체형·머리·옷 기본색).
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
def suggest_topics(account_topic: str) -> list[str]:
    used = [h.get("topic", "") for h in _history()][-20:]
    r = ai.ask_json(SUGGEST.format(account_topic=account_topic or "생활 정보", used=", ".join(used) or "없음"),
                    timeout=300)
    return [t.strip() for t in (r.get("topics") or []) if isinstance(t, str) and t.strip()][:8]


def check_plan(d: dict) -> list[str]:
    errs = []
    if not d.get("title"):
        errs.append("제목 없음")
    if d.get("highlight") and d["highlight"] not in d.get("title", ""):
        errs.append("강조 부분이 제목 안에 없음")
    items = d.get("items") or []
    if len(items) != 9:
        errs.append(f"칸이 {len(items)}개 (9개 필요)")
    for i, it in enumerate(items, 1):
        lines = it.get("lines") or []
        if not 1 <= len(lines) <= 2 or any(not l.strip() or len(l) > 9 for l in lines):
            errs.append(f"{i}칸 문구는 1~2줄·한 줄 9자 이내여야 함 ({lines})")
        if not it.get("scene"):
            errs.append(f"{i}칸 장면 설명 없음")
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", d.get("color", "")):
        errs.append("대표 색 형식이 #RRGGBB 가 아님")
    if not d.get("bottom"):
        errs.append("맨 아래 한 줄 없음")
    return errs


def make_plan(topic: str, account_topic: str, ref: Path | None, say=lambda m: None) -> dict:
    prompt = PLAN.format(topic=topic, account_topic=account_topic or "생활 정보",
                         ref_note=REF_NOTE if ref else "")
    images = [str(ref)] if ref else None
    errs: list[str] = []
    for n in range(3):
        say("9칸 기획 쓰는 중…" if n == 0 else f"기획 다시 쓰는 중… ({'; '.join(errs)[:60]})")
        p = prompt if n == 0 else prompt + "\n\n지난 답의 문제: " + "; ".join(errs) + "\n문제를 고쳐 다시 써라."
        d = ai.ask_json(p, images, timeout=600)
        errs = check_plan(d)
        if not errs:
            return d
    raise Grid9Error("기획이 규칙을 못 맞췄어요: " + "; ".join(errs))


def flow_prompt(d: dict, has_ref: bool) -> str:
    cells = "\n".join(f"Panel {i} ({'top' if i <= 3 else 'middle' if i <= 6 else 'bottom'} row): {it['scene']}"
                      for i, it in enumerate(d["items"], 1))
    ref = ("Match the art style, line weight, coloring and character proportions of the attached reference image "
           "exactly, but do not copy its text or layout borders. ") if has_ref else ""
    return (f"A square image divided into an exact 3x3 grid of nine equal square panels separated by thin plain white gaps. "
            f"{ref}Style: {d['style']}. The same main character appears in every panel: {d['character']}. "
            f"In every panel keep the top 35% as plain soft light background with no objects (space for a caption), "
            f"and place the character and props in the lower 65%. Absolutely no text, letters, numbers, speech-bubble "
            f"words, logos or watermarks anywhere.\n{cells}")


# ---------- 구글 플로우 (볼케이노킷 /flow) ----------
def _profile() -> str:
    s = kit.status()
    profs = s.get("profiles") or []
    if not profs:
        raise Grid9Error("크롬의 볼케이노킷 확장이 연결되지 않았어요. 크롬을 켜 주세요.")
    d = s.get("default_profile")
    return d if d in profs else profs[0]


def _flow(op: str, args: dict, timeout: int = 180):
    r = kit._post("/flow", {"op": op, "args": args, "timeout_s": timeout, "profile": _profile()}, timeout=timeout + 30)
    if not r.get("ok"):
        err = str(r.get("err") or r)
        if any(k in err.lower() for k in ("refus", "거부", "동의", "consent", "멈춤", "stopped")):
            raise Grid9Error("구글 플로우가 이번 요청을 받지 않았어요. 잠시 뒤 직접 다시 눌러 주세요. (" + err[:120] + ")")
        raise Grid9Error(f"구글 플로우 {op} 실패: {err[:200]}")
    return r.get("v")


def _project() -> str:
    if PROJ_FILE.is_file():
        proj = json.loads(PROJ_FILE.read_text("utf-8")).get("project")
        if proj:
            _flow("open", {"project": proj}, 120)
            return proj
    opened = _flow("open", {"title": "carousel_grid9"}, 120) or {}
    proj = opened.get("project") or opened.get("url")
    if not proj:
        raise Grid9Error("구글 플로우 프로젝트를 열지 못했어요.")
    PROJ_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROJ_FILE.write_text(json.dumps({"project": proj}, ensure_ascii=False), "utf-8")
    return proj


def draw_grid(prompt: str, ref: Path | None, out: Path, say=lambda m: None) -> Path:
    """구글 플로우로 3×3 그림 한 장. 거절되면 다시 보내지 않고 알린다(몰아 보내기 금지)."""
    say("구글 플로우 여는 중…")
    proj = _project()
    _flow("settings", {"project": proj, "kind": "image", "aspect": "1:1", "model": MODEL}, 90)
    refs = []
    if ref:
        say("레퍼런스 그림을 플로우에 올리는 중…")
        up = _flow("upload", {"project": proj, "path": str(ref.resolve())}, 200) or {}
        if not up.get("id"):
            raise Grid9Error("레퍼런스 그림을 플로우에 올리지 못했어요.")
        refs.append(up["id"])
    say("구글 플로우가 9칸 그림을 그리는 중… (1~3분)")
    sent = _flow("submit", {"project": proj, "prompt": prompt, "refs": refs, "expect_chip": [MODEL]}, 180) or {}
    if not sent.get("accepted"):
        raise Grid9Error("구글 플로우가 그리기 요청을 받지 않았어요. 플로우 창을 확인한 뒤 다시 눌러 주세요.")
    after = float(sent["clicked_at"])
    args = {"project": proj, "prompt": " ".join(prompt.split()), "after": after}
    for _ in range(FIND_TRIES):
        res = _flow("find", args, 60) or {}
        if res.get("refusals"):
            raise Grid9Error("구글 플로우가 이 그림을 거절했어요. 주제를 바꾸거나 잠시 뒤 다시 해 주세요.")
        for hit in res.get("hits") or []:
            if hit.get("kind") != "image" or float(hit.get("t") or 0) < after * 1000 - 4000:
                continue
            if hit.get("fail"):
                raise Grid9Error(f"구글 플로우 그림 실패: {hit['fail']}")
            if hit.get("id") and (hit.get("src") or hit.get("url")):
                got = _flow("fetchmedia", {"url": hit.get("src") or hit.get("url"), "id": hit["id"]}, 180) or {}
                src = Path(got.get("file") or "")
                if not src.is_file():
                    raise Grid9Error("플로우 그림을 내려받지 못했어요.")
                out.write_bytes(src.read_bytes())
                src.unlink(missing_ok=True)
                return out
        time.sleep(4.5)
    raise Grid9Error("구글 플로우 그림이 시간 안에 나오지 않았어요. 플로우 창을 확인해 주세요.")


# ---------- 짜기 ----------
def split9(img: Image.Image) -> list[Image.Image]:
    """3×3 그림을 9칸으로. 칸 사이 흰 틈은 가장자리 3%를 잘라 없앤다."""
    w, h = img.size
    cw, ch = w / 3, h / 3
    m = 0.03
    return [img.crop((int(c * cw + cw * m), int(r * ch + ch * m), int((c + 1) * cw - cw * m), int((r + 1) * ch - ch * m)))
            for r in range(3) for c in range(3)]


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(render.installed_fonts()[0]), size)


def _fit(draw: ImageDraw.ImageDraw, text: str, max_w: int, size: int, min_size: int = 18) -> ImageFont.FreeTypeFont:
    while size > min_size and draw.textlength(text, font=_font(size)) > max_w:
        size -= 2
    return _font(size)


def _hex(c: str) -> tuple[int, int, int]:
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def compose(d: dict, cells: list[Image.Image], account: str, out: Path) -> Path:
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
    # 3×3 칸
    gx, gy, gap = 40, 152, 18
    cw = (W - gx * 2 - gap * 2) // 3
    bottom_h = 80
    chh = (H - gy - bottom_h - gap * 2 - 10) // 3
    nf = _font(26)
    for i, (it, cell) in enumerate(zip(d["items"], cells)):
        r, c = divmod(i, 3)
        x, y = gx + c * (cw + gap), gy + r * (chh + gap)
        pic = cell.copy()
        scale = max(cw / pic.width, chh / pic.height)
        pic = pic.resize((int(pic.width * scale) + 1, int(pic.height * scale) + 1), Image.LANCZOS)
        left, top = (pic.width - cw) // 2, (pic.height - chh) // 2
        im.paste(pic.crop((left, top, left + cw, top + chh)), (x, y))
        dr.rectangle((x, y, x + cw, y + chh), outline=col, width=6)
        dr.ellipse((x + 10, y + 10, x + 50, y + 50), fill=col)
        num = str(i + 1)
        dr.text((x + 30 - dr.textlength(num, font=nf) / 2, y + 13), num, font=nf, fill="white")
        lines = [l.strip() for l in it["lines"] if l.strip()]
        size = min(_fit(dr, l, cw - 70, 36).size for l in lines)
        lf = _font(size)
        ly = y + 20
        for l in lines:
            lw = dr.textlength(l, font=lf)
            dr.text((x + (cw - lw) / 2 + 12, ly), l, font=lf, fill=(17, 17, 17),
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
         say: Callable[[str], None] = lambda m: None) -> Path:
    topic = topic.strip()
    if not topic:
        raise Grid9Error("주제를 넣거나 추천에서 골라 주세요.")
    if ref and not ref.is_file():
        raise Grid9Error("레퍼런스 그림 파일을 찾을 수 없어요. 다시 골라 주세요.")
    d = make_plan(topic, account_topic, ref, say)
    safe = re.sub(r"[^0-9A-Za-z가-힣]+", "_", d["title"]).strip("_")[:40]
    folder = OUT_ROOT / f"{time.strftime('%Y%m%d_%H%M%S')}_9칸_{safe}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "기획.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
    raw = draw_grid(flow_prompt(d, bool(ref)), ref, folder / "플로우_원본.png", say)
    say("9칸으로 자르고 글자 넣는 중…")
    with Image.open(raw) as g:
        cells = split9(g.convert("RGB"))
    out = compose(d, cells, account, folder / "9칸카드.jpg")
    (folder / "설명글.txt").write_text(d.get("caption", "") + "\n\n" + d.get("hashtags", ""), "utf-8")
    _remember(topic, folder)
    return out
