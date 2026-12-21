"""캐러셀 장 그리기 (1080x1350).

디자인 10종 · 글꼴 10종 · 강조색 · 바탕색 · 글자 테두리 · 채널 이름 · 넘겨보기 문구 · 얼굴 가리기.
표지(첫 장)는 제목 3줄(마지막 줄이 강조색), 내용 장은 1~2줄 글(핵심 낱말이 강조색)이다.
영상 캡처는 가로로 긴 사진이라 세로 화면 전체를 덮으면 크게 늘어나 흐려진다 → 사진은 늘림 1.3배 이하로 깔고 나머지는 바탕색으로 부드럽게 이어 준다.
"""
from __future__ import annotations

import os
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

W, H = 1080, 1350
GREEN = (34, 197, 94)
GRAY = (160, 160, 160)
MARGIN = 72
FONT_DIR = Path(__file__).resolve().parent / "fonts"

DESIGNS = {
    "card": "카드",
    "soak": "스며든 사진",
    "box": "강조 박스",
    "poster": "큰 글씨 포스터",
    "lines": "줄마다 글상자",
    "panel": "둥근 글판",
    "band": "사선 띠",
    "frame": "색 테두리",
    "outline": "굵은 테두리 글씨",
    "center": "가운데 글씨",
}
DESIGN_HELP = {
    "card": "큰 사진 카드가 위, 글은 아래 가운데",
    "soak": "사진이 바탕에 스며들고 글은 아래 왼쪽",
    "box": "마지막 줄을 강조색 상자로",
    "poster": "위쪽 강조색 판에 아주 큰 글씨",
    "lines": "줄마다 흰 글상자",
    "panel": "아래쪽 흰 둥근 글판",
    "band": "아래쪽 기울어진 강조색 띠",
    "frame": "강조색 테두리 액자",
    "outline": "굵은 검은 테두리 글씨",
    "center": "어둡게 깐 사진 위 가운데 글씨",
}
# 디자인마다 어울리는 기본 글꼴
DESIGN_FONT = {"card": "GmarketSansTTFBold.ttf", "soak": "NanumGothic-ExtraBold.ttf", "box": "GmarketSansTTFBold.ttf",
               "poster": "BlackHanSans-Regular.ttf", "lines": "GothicA1-Black.ttf", "panel": "GmarketSansTTFBold.ttf",
               "band": "BlackHanSans-Regular.ttf", "frame": "IBMPlexSansKR-Bold.ttf", "outline": "BlackHanSans-Regular.ttf",
               "center": "NanumMyeongjo-ExtraBold.ttf"}
FONTS = {"GmarketSansTTFBold.ttf": "G마켓 산스", "NanumGothic-ExtraBold.ttf": "나눔고딕", "NanumMyeongjo-ExtraBold.ttf": "나눔명조",
         "BlackHanSans-Regular.ttf": "검은고딕", "GothicA1-Black.ttf": "고딕 A1", "IBMPlexSansKR-Bold.ttf": "IBM 플렉스 산스",
         "DoHyeon-Regular.ttf": "도현", "Jua-Regular.ttf": "주아", "Sunflower-Bold.ttf": "해바라기", "YeonSung-Regular.ttf": "연성"}
ACCENTS = {"노랑": "#FFD400", "주황": "#FF8A3D", "분홍": "#FF5A7A", "빨강": "#FF4040", "초록": "#4ADE80", "하늘": "#6EC6FF", "흰색": "#FFFFFF"}
BGS = {"기본": None, "검정": "#000000", "흰색": "#FFFFFF", "남색": "#0F1B2D", "베이지": "#F4EEE3", "노랑": "#FFD400"}

DEFAULT_STYLE = dict(design="card", font="", accent="#FFD400", bg="", stroke="none", channel="", swipe="넘겨서 확인하기",
                     face_big="avoid", face_hide="none")
_style: dict = dict(DEFAULT_STYLE)
_current = {"path": None}

if sys.platform == "darwin":
    _FONT_DIRS = [Path("/System/Library/Fonts"), Path("/System/Library/Fonts/Supplemental"), Path("/Library/Fonts"),
                  Path.home() / "Library/Fonts"]
else:
    _FONT_DIRS = [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
                  Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Windows/Fonts"]


# ---------------- 색 ----------------
def rgb(c) -> tuple[int, int, int]:
    if isinstance(c, tuple):
        return c[:3]
    c = str(c).strip()
    if c in ACCENTS:
        c = ACCENTS[c]
    c = c.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def bright(c) -> bool:
    r, g, b = rgb(c)
    return (r * 299 + g * 587 + b * 114) / 1000 > 150


def on(c):
    """그 색 위에서 잘 보이는 글씨 색."""
    return (17, 17, 17) if bright(c) else (255, 255, 255)


# ---------------- 설정 ----------------
def set_style(design: str = "card", accent: str | None = None, **kw) -> dict:
    """디자인 고르기 값. 옛 호출(design, 색 이름)도 받는다."""
    st = dict(DEFAULT_STYLE)
    st.update({k: v for k, v in kw.items() if k in DEFAULT_STYLE and v is not None})
    st["design"] = design if design in DESIGNS else "card"
    if accent:
        st["accent"] = accent
    try:
        rgb(st["accent"])
    except ValueError:
        st["accent"] = DEFAULT_STYLE["accent"]
    _style.clear()
    _style.update(st)
    f = FONT_DIR / (st["font"] or DESIGN_FONT[st["design"]])
    if f.is_file():
        _current["path"] = f
    return st


def style() -> dict:
    return dict(_style)


def _acc():
    return rgb(_style["accent"])


def _bg():
    """바탕색. «기본»이면 틀의 원래 바탕(검정)."""
    b = _style.get("bg")
    return rgb(BGS.get(b, b)) if b and BGS.get(b, b) else (8, 8, 10)


def _fg():
    return on(_bg())


def _stroke() -> int:
    return {"thin": 3, "thick": 7}.get(_style.get("stroke"), 0)


# ---------------- 글꼴 ----------------
def installed_fonts() -> list[Path]:
    return [p for p in (FONT_DIR / n for n in FONTS) if p.is_file()]


def choose_font(seed: str | None = None) -> Path:
    """디자인이 정한 글꼴(또는 고른 글꼴). 없으면 PC 의 굵은 고딕."""
    want = FONT_DIR / (_style.get("font") or DESIGN_FONT.get(_style["design"], ""))
    if want.is_file():
        _current["path"] = want
        return want
    fonts = installed_fonts()
    if not fonts:
        for d in _FONT_DIRS:
            if (d / "malgunbd.ttf").is_file():
                fonts = [d / "malgunbd.ttf"]
    if not fonts:
        raise RuntimeError("한글 글꼴이 없어요.")
    _current["path"] = random.Random(seed).choice(fonts)
    return _current["path"]


def font(size: int) -> ImageFont.FreeTypeFont:
    p = _current["path"] or choose_font()
    return ImageFont.truetype(str(p), size)


# ---------------- 얼굴 ----------------
_det = {}


def faces(img: Image.Image) -> list[tuple[int, int, int, int]]:
    """사진 속 얼굴 상자 [(x, y, w, h)] (원본 좌표). 도구가 없으면 빈 목록."""
    os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
    try:
        import cv2
        import numpy as np
    except ImportError:
        return []
    model = Path(__file__).resolve().parent / "models" / "face_yunet.onnx"
    if not model.is_file() or not hasattr(cv2, "FaceDetectorYN"):
        return []
    a = np.array(img.convert("RGB"))[:, :, ::-1]
    scale = min(1.0, 960 / max(a.shape[:2]))
    if scale < 1:
        a = cv2.resize(a, None, fx=scale, fy=scale)
    h, w = a.shape[:2]
    if "d" not in _det:
        buf = np.frombuffer(model.read_bytes(), np.uint8)       # 한글 경로는 OpenCV 가 못 읽어서 내용을 넘긴다
        _det["d"] = cv2.FaceDetectorYN.create("onnx", buf, np.array([], np.uint8), (w, h), 0.7)
    d = _det["d"]
    d.setInputSize((w, h))
    _, fs = d.detect(np.ascontiguousarray(a))
    if fs is None:
        return []
    return [(int(f[0] / scale), int(f[1] / scale), int(f[2] / scale), int(f[3] / scale)) for f in fs]


def face_center(img: Image.Image) -> tuple[float, float] | None:
    fs = faces(img)
    if not fs:
        return None
    big = max(f[2] * f[3] for f in fs)
    fs = [f for f in fs if f[2] * f[3] >= big * 0.25]
    x0 = min(f[0] for f in fs); x1 = max(f[0] + f[2] for f in fs)
    y0 = min(f[1] for f in fs); y1 = max(f[1] + f[3] for f in fs)
    return (x0 + x1) / 2 / img.width, (y0 + y1) / 2 / img.height


def big_face(img: Image.Image) -> bool:
    """얼굴이 크게 나온 장면(얼굴 높이가 사진의 25% 이상)."""
    return any(f[3] >= img.height * 0.25 for f in faces(img))


def hide_faces(img: Image.Image, how: str) -> Image.Image:
    if how not in ("mosaic", "blur"):
        return img
    img = img.convert("RGB").copy()
    for x, y, w, h in faces(img):
        pad = int(max(w, h) * 0.18)
        box = (max(0, x - pad), max(0, y - pad), min(img.width, x + w + pad), min(img.height, y + h + pad))
        part = img.crop(box)
        if how == "mosaic":
            n = max(6, (box[2] - box[0]) // 14)
            part = part.resize((max(1, part.width // n), max(1, part.height // n)), Image.BILINEAR).resize(part.size, Image.NEAREST)
        else:
            part = part.filter(ImageFilter.GaussianBlur(max(8, (box[2] - box[0]) // 8)))
        m = Image.new("L", part.size, 0)
        ImageDraw.Draw(m).ellipse([0, 0, part.width - 1, part.height - 1], fill=255)
        img.paste(part, box[:2], m)
    return img


# ---------------- 사진 ----------------
def _open(photo) -> Image.Image:
    im = Image.open(photo).convert("RGB")
    return hide_faces(im, _style.get("face_hide", "none"))


def cover(img: Image.Image, w: int, h: int) -> Image.Image:
    """칸에 맞춰 자른다. 얼굴이 있으면 얼굴이 잘리지 않게 그쪽을 가운데로."""
    img = img.convert("RGB")
    fc = face_center(img)
    c = (min(max(fc[0], 0.0), 1.0), min(max(fc[1] - 0.05, 0.0), 1.0)) if fc else (0.5, 0.45)
    return ImageOps.fit(img, (w, h), Image.LANCZOS, centering=c)


def fade_to(img: Image.Image, start: float, color, top: float | None = None) -> Image.Image:
    """start(0~1) 아래로 점점 color 로. top 이 있으면 위쪽도 그만큼 흐려 준다."""
    w, h = img.size
    g = Image.new("L", (1, h))
    for y in range(h):
        t = y / h
        r = max(0.0, (t - start) / (1 - start)) if t > start else 0.0
        if top is not None and t < top:
            r = max(r, (top - t) / top)
        g.putpixel((0, y), int(255 * min(1.0, r) ** 1.1))
    return Image.composite(Image.new("RGB", (w, h), color), img, g.resize((w, h)))


def fade_bottom(img: Image.Image, start: float) -> Image.Image:
    return fade_to(img, start, (0, 0, 0))


def _photo_layer(src: Image.Image, y: int, h: int, x: int = 0, w: int = W, fade: float | None = 0.55, color=None) -> Image.Image:
    ph = cover(src, w, h)
    return fade_to(ph, fade, color or _bg()) if fade is not None else ph


# ---------------- 글 ----------------
def _fit(dr, lines, max_w, big, small, step=2):
    size = big
    while size >= small:
        f = font(size)
        if all(dr.textlength(l, font=f) <= max_w for l in lines):
            return size
        size -= step
    raise LayoutError("글이 화면을 넘어요: " + " / ".join(lines))


def _text(dr, xy, s, f, fill, anchor="la", stroke=None):
    sw = _stroke() if stroke is None else stroke
    if sw:
        dr.text(xy, s, font=f, fill=fill, anchor=anchor, stroke_width=sw, stroke_fill=(0, 0, 0))
    else:
        dr.text(xy, s, font=f, fill=fill, anchor=anchor)


def _line_parts(line: str, kw: str):
    k = line.find(kw) if kw else -1
    return (line, "", "") if k < 0 else (line[:k], kw, line[k + len(kw):])


def _draw_line(dr, x, y, line, f, fg, acc, kw="", whole=False, align="l", max_w=W, stroke=None):
    """한 줄. whole=True 면 줄 전체 강조색, 아니면 kw 낱말만 강조색."""
    tw = dr.textlength(line, font=f)
    x0 = x if align == "l" else (x + (max_w - tw) / 2)
    if whole:
        _text(dr, (x0, y), line, f, acc, stroke=stroke)
        return
    pre, mid, post = _line_parts(line, kw)
    _text(dr, (x0, y), pre, f, fg, stroke=stroke)
    x1 = x0 + dr.textlength(pre, font=f)
    if mid:
        _text(dr, (x1, y), mid, f, acc, stroke=stroke)
        x1 += dr.textlength(mid, font=f)
        _text(dr, (x1, y), post, f, fg, stroke=stroke)


def _box_line(dr, x, y, line, f, size, fill, color, pad=14, r=10, align="l", max_w=W):
    tw = dr.textlength(line, font=f)
    x0 = x if align == "l" else x + (max_w - tw) / 2
    dr.rounded_rectangle([x0 - pad, y - 4, x0 + tw + pad, y + size * 1.16], radius=r, fill=fill)
    dr.text((x0, y), line, font=f, fill=color)


# ---------------- 표지·이름표·진행 ----------------
def badge(dr: ImageDraw.ImageDraw, base: Image.Image, account: str, xy=(40, 40), dark=True) -> tuple[int, int, int, int]:
    name = (_style.get("channel") or account or "").strip()
    if not name:
        return (xy[0], xy[1], xy[0], xy[1])
    f = font(34)
    tw = dr.textlength(name, font=f)
    x0, y0, hgt = xy[0], xy[1], 64
    x1 = int(x0 + 10 + 46 + 14 + tw + 24)
    ov = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(ov).rounded_rectangle([x0, y0, x1, y0 + hgt], radius=hgt // 2,
                                         fill=(0, 0, 0, 150) if dark else (255, 255, 255, 220))
    base.paste(Image.alpha_composite(base.convert("RGBA"), ov).convert("RGB"))
    dr = ImageDraw.Draw(base)
    cx, cy = x0 + 10 + 23, y0 + hgt // 2
    dr.ellipse([cx - 23, cy - 23, cx + 23, cy + 23], fill=_acc())
    dr.text((cx, cy), name[:1], font=font(26), fill=on(_acc()), anchor="mm")
    dr.text((x0 + 10 + 46 + 14, cy), name, font=f, fill="white" if dark else (17, 17, 17), anchor="lm")
    return (x0, y0, x1, y0 + hgt)


def arrow(dr: ImageDraw.ImageDraw, x: int, y: int, size: int, color="white"):
    dr.line([x, y, x + size, y], fill=color, width=5)
    dr.polygon([(x + size + 4, y), (x + size - 14, y - 12), (x + size - 14, y + 12)], fill=color)


def swipe(dr, color, y=H - 70, x_right=W - MARGIN):
    s = (_style.get("swipe") or "").strip()
    if not s:
        return
    f = font(34)
    ax = x_right - 46
    dr.text((ax - 16, y), s, font=f, fill=color, anchor="rm")
    arrow(dr, ax, y, 40, color)


def progress(dr: ImageDraw.ImageDraw, idx: int, total: int, light=False) -> tuple[int, int, int, int]:
    f = font(34)
    lab = f"{idx:02d} / {total:02d}"
    lw = dr.textlength(lab, font=f)
    y = H - 60
    x1 = int(W - MARGIN - lw - 28)
    dr.rounded_rectangle([MARGIN, y - 4, x1, y + 4], radius=4, fill=(215, 215, 210) if light else (60, 60, 60))
    dr.rounded_rectangle([MARGIN, y - 4, int(MARGIN + (x1 - MARGIN) * idx / total), y + 4], radius=4, fill=_acc())
    dr.text((W - MARGIN, y), lab, font=f, fill=(120, 120, 120) if light else GRAY, anchor="rm")
    return (MARGIN, y - 30, W - MARGIN, y + 30)


class LayoutError(RuntimeError):
    pass


# ---------------- 틀 ----------------
def _compose(photo, lines: list[str], kw: str, cover_page: bool, account: str, idx=1, total=1) -> Image.Image:
    """디자인 하나로 한 장을 그린다. cover_page=True 면 표지(마지막 줄 강조), 아니면 내용 장(kw 강조)."""
    d = _style["design"]
    acc, bg = _acc(), _bg()
    src = _open(photo)
    img = Image.new("RGB", (W, H), bg)
    fg = _fg()
    light = bright(bg)
    big, small = (124, 76) if cover_page else (84, 50)
    if d == "poster" and cover_page:
        big = 140
    max_w = W - MARGIN * 2
    lh_k = 1.22 if cover_page else 1.36

    def whole(i):
        return cover_page and i == len(lines) - 1

    def kwf(i):
        return "" if cover_page else kw

    def ensure_kw():
        if not cover_page and kw and not any(kw in l for l in lines):
            raise LayoutError(f"{idx}장 핵심 낱말이 글에 없어요")

    ensure_kw()
    dr = ImageDraw.Draw(img)
    bottom = H - (110 if cover_page else 120)       # 넘겨보기·진행 막대 자리

    if d in ("card",):
        ph_h = int(H * 0.56)
        ph = cover(src, W - 80, ph_h)
        m = Image.new("L", ph.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, ph.width - 1, ph.height - 1], radius=34, fill=255)
        img.paste(ph, (40, 40), m)
        dr = ImageDraw.Draw(img)
        size = _fit(dr, lines, max_w, big - 14, small)
        f, lh = font(size), int(size * lh_k)
        y0 = 40 + ph_h + (bottom - 40 - ph_h - lh * len(lines)) // 2
        for i, l in enumerate(lines):
            _draw_line(dr, MARGIN, y0 + i * lh, l, f, fg, acc, kwf(i), whole(i), "c", max_w)
        badge(dr, img, account, (64, 64))
    elif d in ("soak", "box", "outline", "lines"):
        ph_h = int(H * 0.70)
        img.paste(_photo_layer(src, 0, ph_h, fade=0.45), (0, 0))
        dr = ImageDraw.Draw(img)
        size = _fit(dr, lines, max_w - 30, big, small)
        f, lh = font(size), int(size * (lh_k + (0.12 if d == "lines" else 0)))
        y0 = bottom - lh * len(lines) - 10
        for i, l in enumerate(lines):
            y = y0 + i * lh
            if d == "lines":
                hi = whole(i) or (not cover_page and kw and kw in l)
                _box_line(dr, MARGIN, y, l, f, size, acc if hi else (255, 255, 255), on(acc) if hi else (17, 17, 17))
            elif d == "box" and (whole(i) or (not cover_page and kw and kw in l)):
                if cover_page:
                    _box_line(dr, MARGIN, y, l, f, size, acc, on(acc))
                else:
                    pre, mid, post = _line_parts(l, kw)
                    _text(dr, (MARGIN, y), pre, f, fg)
                    x = MARGIN + dr.textlength(pre, font=f)
                    mw = dr.textlength(mid, font=f)
                    dr.rounded_rectangle([x + 2, y - 2, x + mw + 22, y + size * 1.16], radius=10, fill=acc)
                    dr.text((x + 12, y), mid, font=f, fill=on(acc))
                    _text(dr, (x + mw + 26, y), post, f, fg)
            else:
                st = 8 if d == "outline" else None
                _draw_line(dr, MARGIN, y, l, f, (255, 255, 255) if d == "outline" else fg, acc, kwf(i), whole(i), stroke=st)
        badge(dr, img, account)
    elif d == "poster":
        band_h = int(H * 0.42) if cover_page else int(H * 0.34)
        img.paste(_photo_layer(src, 0, H - band_h, fade=0.82), (0, band_h))
        dr = ImageDraw.Draw(img)
        dr.rectangle([0, 0, W, band_h], fill=acc)
        size = _fit(dr, lines, max_w, big, small)
        f, lh = font(size), int(size * 1.14)
        y0 = 120 + (band_h - 120 - lh * len(lines)) // 2
        for i, l in enumerate(lines):
            y = y0 + i * lh
            if whole(i):
                _box_line(dr, MARGIN, y, l, f, size, (17, 17, 17), acc, pad=12, r=6)
            else:
                _draw_line(dr, MARGIN, y, l, f, on(acc), (17, 17, 17) if bright(acc) else (255, 255, 255), kwf(i), False, stroke=0)
        badge(dr, img, account, (40, 36), dark=not bright(acc))
    elif d == "panel":
        ph_h = int(H * 0.62)
        img.paste(_photo_layer(src, 0, ph_h, fade=None), (0, 0))
        dr = ImageDraw.Draw(img)
        top = ph_h - 60
        panel = (255, 255, 255) if not _style.get("bg") else bg
        dr.rounded_rectangle([30, top, W - 30, H - 30], radius=44, fill=panel)
        pfg = on(panel)
        size = _fit(dr, lines, max_w - 40, big - 20, small)
        f, lh = font(size), int(size * lh_k)
        y0 = top + (H - 30 - 90 - top - lh * len(lines)) // 2 + 10
        for i, l in enumerate(lines):
            y = y0 + i * lh
            # 형광펜처럼: 강조할 부분 아래쪽 절반에 강조색을 먼저 칠하고 글씨를 위에 쓴다
            if whole(i):
                x, mw = MARGIN + 10, dr.textlength(l, font=f)
            elif not cover_page and kw and kw in l:
                pre, mid, _ = _line_parts(l, kw)
                x, mw = MARGIN + 10 + dr.textlength(pre, font=f), dr.textlength(mid, font=f)
            else:
                mw = 0
            if mw:
                dr.rectangle([x, y + size * 0.62, x + mw, y + size * 1.08], fill=acc)
            dr.text((MARGIN + 10, y), l, font=f, fill=pfg)
        badge(dr, img, account)
        dr = ImageDraw.Draw(img)
        if cover_page:
            swipe(dr, (90, 90, 90), H - 76, W - MARGIN - 10)
        else:
            progress(dr, idx, total, light=True)
        return img
    elif d == "band":
        img.paste(_photo_layer(src, 0, int(H * 0.72), fade=0.6), (0, 0))
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        size = _fit(dr, lines, max_w - 20, big - 10, small)
        lh = int(size * lh_k)
        bh = lh * len(lines) + 90
        yb = bottom - bh - 30
        od.polygon([(0, yb + 50), (W, yb - 10), (W, yb + bh - 20), (0, yb + bh + 30)], fill=acc + (255,))
        img = Image.alpha_composite(img.convert("RGBA"), ov.rotate(0)).convert("RGB")
        dr = ImageDraw.Draw(img)
        f = font(size)
        y0 = yb + 45
        for i, l in enumerate(lines):
            y = y0 + i * lh
            if whole(i):
                _box_line(dr, MARGIN, y, l, f, size, (17, 17, 17), acc, pad=10, r=6)
            else:
                _draw_line(dr, MARGIN, y, l, f, on(acc), (17, 17, 17) if not bright(acc) else (0, 0, 0), kwf(i), False, stroke=0)
                if not cover_page and kw and kw in l:
                    pre, mid, _ = _line_parts(l, kw)
                    x = MARGIN + dr.textlength(pre, font=f)
                    dr.rectangle([x, y + size + 6, x + dr.textlength(mid, font=f), y + size + 12], fill=on(acc))
        badge(dr, img, account)
        dr = ImageDraw.Draw(img)
        if cover_page:
            swipe(dr, _fg())
        else:
            progress(dr, idx, total, light=bright(_bg()))
        return img
    elif d == "frame":
        img = Image.new("RGB", (W, H), acc)
        inner = Image.new("RGB", (W - 56, H - 56), bg)
        ph_h = int(H * 0.62)
        inner.paste(_photo_layer(src, 0, ph_h, w=W - 56, fade=0.5), (0, 0))
        img.paste(inner, (28, 28))
        dr = ImageDraw.Draw(img)
        size = _fit(dr, lines, max_w - 20, big - 10, small)
        f, lh = font(size), int(size * lh_k)
        y0 = bottom - lh * len(lines) - 10
        for i, l in enumerate(lines):
            _draw_line(dr, MARGIN, y0 + i * lh, l, f, fg, acc, kwf(i), whole(i), "c", max_w)
        badge(dr, img, account, (56, 56))
    elif d == "center":
        bgimg = cover(src, W, H).filter(ImageFilter.GaussianBlur(3))
        img = Image.blend(bgimg, Image.new("RGB", (W, H), bg), 0.62)
        dr = ImageDraw.Draw(img)
        size = _fit(dr, lines, max_w - 40, big - 26, small)
        f, lh = font(size), int(size * (lh_k + 0.12))
        y0 = (H - lh * len(lines)) // 2
        dr.line([W // 2 - 40, y0 - 50, W // 2 + 40, y0 - 50], fill=acc, width=4)
        for i, l in enumerate(lines):
            _draw_line(dr, MARGIN, y0 + i * lh, l, f, on(bg), acc, kwf(i), whole(i), "c", max_w)
        dr.line([W // 2 - 40, y0 + lh * len(lines) + 30, W // 2 + 40, y0 + lh * len(lines) + 30], fill=acc, width=4)
        name = (_style.get("channel") or account or "").strip()
        if name:
            dr.text((W // 2, y0 - 100), name, font=font(30), fill=(200, 200, 200), anchor="mm")
        if cover_page:
            swipe(dr, (220, 220, 220), y0 + lh * len(lines) + 90, W // 2 + 150)
        else:
            progress(dr, idx, total, light=bright(bg))
        return img
    dr = ImageDraw.Draw(img)
    if cover_page:
        swipe(dr, fg)
    else:
        progress(dr, idx, total, light=bright(bg))
    return img


def thumbnail(photo: Path, lines: list[str], keyword: str, account: str) -> Image.Image:
    """표지(첫 장). 마지막 줄이 강조색."""
    lines = [l.strip() for l in lines if l.strip()]
    if not lines:
        raise LayoutError("표지 글이 비어 있어요")
    return _compose(photo, lines, keyword, True, account)


def body(photo: Path, text: str, keyword: str, account: str, idx: int, total: int) -> Image.Image:
    """내용 장. 핵심 낱말이 강조색."""
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    return _compose(photo, lines, keyword, False, account, idx, total)


def contact(paths: list[Path], out: Path) -> Path:
    cols = 5
    tw, th = 324, 405
    rows = (len(paths) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * 16, rows * th + (rows + 1) * 16), (20, 20, 24))
    for i, p in enumerate(paths):
        im = Image.open(p).resize((tw, th), Image.LANCZOS)
        sheet.paste(im, (16 + (i % cols) * (tw + 16), 16 + (i // cols) * (th + 16)))
    sheet.save(out, quality=90)
    return out
