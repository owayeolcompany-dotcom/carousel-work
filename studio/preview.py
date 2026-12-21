"""디자인 고르기 미리보기 — 보기용 예시 사진(해 지는 산)과 예시 글로 표지·내용 장을 그린다."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from . import render

SAMPLE_TITLE = ["퇴근길 지하철에서", "지갑을 주운 학생이", "한 뜻밖의 행동.."]
SAMPLE_BODY = ("학생은 곧바로\n역무실로 찾아갔음", "역무실")


def sample_photo(path: Path) -> Path:
    if path.is_file():
        return path
    w, h = 1600, 900
    im = Image.new("RGB", (w, h))
    dr = ImageDraw.Draw(im)
    top, bot = (58, 52, 110), (236, 140, 110)
    for y in range(h):
        t = y / h
        dr.line([(0, y), (w, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    dr.ellipse([980, 260, 1160, 440], fill=(255, 236, 200))
    dr.polygon([(0, 640), (300, 420), (620, 600), (900, 380), (1250, 620), (1600, 470), (1600, 900), (0, 900)], fill=(84, 70, 130))
    dr.polygon([(0, 760), (420, 600), (800, 730), (1200, 610), (1600, 740), (1600, 900), (0, 900)], fill=(48, 42, 88))
    im = im.filter(ImageFilter.GaussianBlur(1.2))
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, quality=92)
    return path


def draw(style: dict, out_dir: Path, account: str = "내 채널") -> tuple[Path, Path]:
    """지금 고른 값으로 표지·내용 장 미리보기 두 장."""
    out_dir.mkdir(parents=True, exist_ok=True)
    ph = sample_photo(out_dir / "sample.jpg")
    render.set_style(**{k: v for k, v in style.items() if k in render.DEFAULT_STYLE})
    a = render.thumbnail(ph, SAMPLE_TITLE, "", account)
    b = render.body(ph, SAMPLE_BODY[0], SAMPLE_BODY[1], account, 2, 6)
    pa, pb = out_dir / "preview_cover.jpg", out_dir / "preview_body.jpg"
    a.resize((360, 450), Image.LANCZOS).save(pa, quality=90)
    b.resize((360, 450), Image.LANCZOS).save(pb, quality=90)
    return pa, pb


def tiles(style: dict, out_dir: Path) -> dict[str, Path]:
    """디자인 10종 작은 그림 (강조색·바탕색은 지금 고른 값으로)."""
    out = {}
    for d in render.DESIGNS:
        st = dict(style, design=d, font="")
        render.set_style(**{k: v for k, v in st.items() if k in render.DEFAULT_STYLE})
        im = render.thumbnail(sample_photo(out_dir / "sample.jpg"), SAMPLE_TITLE, "", "그라운드")
        p = out_dir / f"tile_{d}.jpg"
        im.resize((150, 188), Image.LANCZOS).save(p, quality=88)
        out[d] = p
    return out
