"""전자책 규격 그대로 장을 그린다 (1080x1350)."""
from __future__ import annotations

import os
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

W, H = 1080, 1350
GREEN = (34, 197, 94)
GRAY = (160, 160, 160)
MARGIN = 72

if sys.platform == "darwin":
    _FONT_DIRS = [
        Path("/System/Library/Fonts"),
        Path("/System/Library/Fonts/Supplemental"),
        Path("/Library/Fonts"),
        Path.home() / "Library/Fonts",
    ]
else:
    _FONT_DIRS = [
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Windows/Fonts",
    ]
# 굵은 고딕 계열 (있는 것만 쓴다)
BOLD_GOTHIC = ["malgunbd.ttf", "GmarketSansTTFBold.ttf", "NanumGothicExtraBold.ttf", "NanumGothicBold.ttf",
               "NanumSquareB.ttf", "NanumSquareEB.ttf", "Pretendard-Bold.otf", "Pretendard-ExtraBold.otf",
               "SUIT-Bold.ttf", "esamanru Bold.ttf", "BlackHanSans-Regular.ttf", "S-CoreDream-7ExtraBold.otf"]
_MAC_FALLBACK_FONTS = ["AppleSDGothicNeo.ttc", "AppleGothic.ttf"]

_current = {"path": None}


def installed_fonts() -> list[Path]:
    out = []
    for name in BOLD_GOTHIC:
        for d in _FONT_DIRS:
            if (d / name).is_file():
                out.append(d / name)
                break
    if not out and sys.platform == "darwin":
        for name in _MAC_FALLBACK_FONTS:
            for d in _FONT_DIRS:
                if (d / name).is_file():
                    out.append(d / name)
                    break
    return out


def choose_font(seed: str | None = None) -> Path:
    fonts = installed_fonts()
    if not fonts:
        raise RuntimeError("굵은 한글 고딕 글꼴이 PC 에 없어요.")
    rnd = random.Random(seed)
    _current["path"] = rnd.choice(fonts)
    return _current["path"]


def font(size: int) -> ImageFont.FreeTypeFont:
    p = _current["path"] or choose_font()
    return ImageFont.truetype(str(p), size)


def cover(img: Image.Image, w: int, h: int) -> Image.Image:
    return ImageOps.fit(img.convert("RGB"), (w, h), Image.LANCZOS, centering=(0.5, 0.45))


def fade_bottom(img: Image.Image, start: float) -> Image.Image:
    """start(0~1) 아래로 점점 검게."""
    w, h = img.size
    grad = Image.new("L", (1, h))
    for y in range(h):
        r = (y / h - start) / (1 - start)
        grad.putpixel((0, y), int(255 * max(0.0, min(1.0, r)) ** 1.1))
    mask = grad.resize((w, h))
    return Image.composite(Image.new("RGB", (w, h), "black"), img, mask)


def badge(dr: ImageDraw.ImageDraw, base: Image.Image, account: str) -> tuple[int, int, int, int]:
    f = font(40)
    tw = dr.textlength(account, font=f)
    x0, y0, hgt = 40, 40, 76
    x1 = int(x0 + 12 + 56 + 16 + tw + 28)
    ov = Image.new("RGBA", base.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    od.rounded_rectangle([x0, y0, x1, y0 + hgt], radius=hgt // 2, fill=(0, 0, 0, 150))
    base.paste(Image.alpha_composite(base.convert("RGBA"), ov).convert("RGB"))
    cx, cy = x0 + 12 + 28, y0 + hgt // 2
    dr.ellipse([cx - 28, cy - 28, cx + 28, cy + 28], fill=GREEN)
    f2 = font(32)
    ch = account.strip()[:1] or "?"
    dr.text((cx, cy), ch, font=f2, fill="white", anchor="mm")
    dr.text((x0 + 12 + 56 + 16, cy), account, font=f, fill="white", anchor="lm")
    return (x0, y0, x1, y0 + hgt)


def progress(dr: ImageDraw.ImageDraw, idx: int, total: int) -> tuple[int, int, int, int]:
    f = font(40)
    label = f"{idx:02d} / {total:02d}"
    lw = dr.textlength(label, font=f)
    y = H - 62
    x1 = int(W - MARGIN - lw - 28)
    dr.rounded_rectangle([MARGIN, y - 4, x1, y + 4], radius=4, fill=(60, 60, 60))
    done = MARGIN + (x1 - MARGIN) * idx / total
    dr.rounded_rectangle([MARGIN, y - 4, int(done), y + 4], radius=4, fill=GREEN)
    dr.text((W - MARGIN, y), label, font=f, fill=GRAY, anchor="rm")
    return (MARGIN, y - 30, W - MARGIN, y + 30)


class LayoutError(RuntimeError):
    pass


def body(photo: Path, text: str, keyword: str, account: str, idx: int, total: int) -> Image.Image:
    img = Image.new("RGB", (W, H), "black")
    ph_h = int(H * 0.60)
    ph = fade_bottom(cover(Image.open(photo), W, ph_h), 0.55)
    img.paste(ph, (0, 0))
    dr = ImageDraw.Draw(img)
    b = badge(dr, img, account)
    dr = ImageDraw.Draw(img)
    p = progress(dr, idx, total)
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    max_w = W - MARGIN * 2 - 40
    size = 76
    while size >= 50:
        f = font(size)
        if all(dr.textlength(l, font=f) <= max_w for l in lines):
            break
        size -= 2
    else:
        raise LayoutError(f"{idx}장 글이 화면을 넘어요: {text}")
    f = font(size)
    lh = int(size * 1.38)
    block = lh * len(lines)
    top_area, bot_area = ph_h - 40, p[1] - 30
    y0 = top_area + (bot_area - top_area - block) // 2
    if y0 < b[3] or y0 + block > p[1]:
        raise LayoutError(f"{idx}장 글이 이름표·진행 막대와 겹쳐요")
    tx = MARGIN + 40
    dr.rectangle([MARGIN, y0 + 6, MARGIN + 12, y0 + block - 6], fill=GREEN)
    kw_done = False
    for i, line in enumerate(lines):
        y = y0 + i * lh
        k = line.find(keyword) if keyword and not kw_done else -1
        if k < 0:
            dr.text((tx, y), line, font=f, fill="white")
            continue
        pre, mid, post = line[:k], keyword, line[k + len(keyword):]
        x = tx
        dr.text((x, y), pre, font=f, fill="white"); x += dr.textlength(pre, font=f)
        dr.text((x, y), mid, font=f, fill=GREEN)
        mw = dr.textlength(mid, font=f)
        dr.rectangle([x, y + size + 8, x + mw, y + size + 14], fill=GREEN)
        x += mw
        dr.text((x, y), post, font=f, fill="white")
        kw_done = True
    if keyword and not kw_done:
        raise LayoutError(f"{idx}장 핵심 낱말이 글에 없어요")
    return img


def arrow(dr: ImageDraw.ImageDraw, x: int, y: int, size: int, color="white"):
    """글꼴에 없는 화살표는 직접 그린다."""
    dr.line([x, y, x + size, y], fill=color, width=6)
    dr.polygon([(x + size + 4, y), (x + size - 16, y - 14), (x + size - 16, y + 14)], fill=color)


def thumbnail(photo: Path, lines: list[str], keyword: str, account: str) -> Image.Image:
    # 영상 캡처는 가로로 긴 사진이라 세로 화면 전체를 덮으면 1.9배로 늘어나 흐려진다
    # → 본문 장처럼 위쪽에만 깔고(늘림 1.2배 이하) 아래는 검은 바탕에 제목
    img = Image.new("RGB", (W, H), "black")
    img.paste(fade_bottom(cover(Image.open(photo), W, int(H * 0.66)), 0.55), (0, 0))
    dr = ImageDraw.Draw(img)
    badge(dr, img, account)
    dr = ImageDraw.Draw(img)
    max_w = W - MARGIN * 2
    size = 128
    while size >= 80:
        f = font(size)
        if all(dr.textlength(l, font=f) + (40 if keyword in l else 0) <= max_w for l in lines):
            break
        size -= 4
    else:
        raise LayoutError("썸네일 제목이 화면을 넘어요")
    f = font(size)
    lh = int(size * 1.25)
    foot = font(42)
    foot_y = H - 78
    y0 = foot_y - 70 - lh * len(lines)
    done = False
    for i, line in enumerate(lines):
        y = y0 + i * lh
        k = line.find(keyword) if not done else -1
        x = MARGIN
        if k < 0:
            dr.text((x, y), line, font=f, fill="white", stroke_width=6, stroke_fill="black")
            continue
        pre, post = line[:k], line[k + len(keyword):]
        dr.text((x, y), pre, font=f, fill="white", stroke_width=6, stroke_fill="black")
        x += dr.textlength(pre, font=f)
        kw = dr.textlength(keyword, font=f)
        dr.rounded_rectangle([x + 6, y + 6, x + kw + 34, y + size * 1.18], radius=22, fill=GREEN)
        dr.text((x + 20, y), keyword, font=f, fill="black")
        x += kw + 40
        dr.text((x, y), post, font=f, fill="white", stroke_width=6, stroke_fill="black")
        done = True
    label = "넘겨서 확인하기"
    lw = dr.textlength(label, font=foot)
    ax = W - MARGIN - 56
    dr.text((ax - 18, foot_y), label, font=foot, fill="white", anchor="rm", stroke_width=3, stroke_fill="black")
    arrow(dr, ax, foot_y, 50)
    if not done:
        raise LayoutError("썸네일 핵심 낱말이 제목에 없어요")
    if lw + MARGIN > W:
        raise LayoutError("썸네일 아래 글이 넘쳐요")
    return img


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
