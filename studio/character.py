"""캐릭터 그림 방식 — 볼케이노킷·그림 도구 없이 클로드(구독)만으로 장면 그림을 만든다.

클로드가 SVG(코드로 그리는 그림)를 쓰고, PySide6 로 PNG 로 바꾼다.
모든 장에 같은 등장인물 설정(CAST)을 넘겨 장마다 인물이 바뀌지 않게 한다.
"""
from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

from . import ai

W, H = 1440, 1080  # 캡처 사진과 비슷한 가로 그림 (장 화면 위쪽에 깔린다)

STYLES = {
    "웹툰": "귀여운 둥근 웹툰 캐릭터. 머리가 크고(2~2.5등신) 둥근 얼굴, 굵은 검은 외곽선(6~8px), 밝고 선명한 단색 채우기, 볼터치, 감정은 큰 눈·입·땀방울·느낌표 같은 만화 기호로 과장.",
    "일러스트": "깔끔한 플랫 일러스트. 외곽선 없이 면으로만, 차분한 파스텔·중간 톤 색 4~6가지, 6~7등신에 가까운 단순한 사람 모양, 얼굴은 점 눈 정도로 단순하게, 배경은 단순한 도형으로 공간감.",
    "3D": "3D 렌더 느낌의 둥근 캐릭터(장난감·클레이 인형 느낌). 모든 면에 radialGradient·linearGradient 로 밝은 면과 그림자를 넣어 입체감, 바닥에 부드러운 그림자 타원, 외곽선 없음, 반짝이는 하이라이트.",
}

CAST = """등장인물(모든 장에서 생김새를 똑같이 유지):
- 할머니(피해자 역): 흰 짧은 파마머리, 동그란 안경, 분홍 카디건, 노란 휴대폰.
- 사기범: 검은 모자를 깊게 눌러 쓴 남자, 회색 점퍼, 얼굴은 모자 그늘로 눈만 보임(실제 사람처럼 보이지 않게).
나머지 사물(휴대폰 화면·택배 상자·건물·전화기 등)은 장면에 맞게 그린다."""

PROMPT = """인스타그램 캐러셀 한 장의 위쪽에 들어갈 장면 그림을 SVG 로 그려라.
[이 장의 글] {text}
[보여야 할 장면] {scene}
[그림 느낌] {style}
{cast}

규칙:
- <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}"> 로 시작. 배경을 화면 전체에 꽉 채운다.
- 글이 말하는 상황이 그림만 봐도 한눈에 보이게. 주인공은 화면 가운데~위쪽에 크게(아래 25% 는 글이 덮이니 중요한 것을 두지 않는다).
- 그림 안에 글자·숫자·로고를 넣지 않는다(휴대폰 화면은 아이콘·색 블록으로만 표현).
- <text>, <image>, 외부 링크, 필터(filter) 를 쓰지 않는다. path·circle·ellipse·rect·polygon·gradient 만.
- 실제 사람·연예인·실존 기관 로고를 닮게 그리지 않는다.
답은 ```svg 블록 하나만."""


class CharError(RuntimeError):
    pass


_app = None


def _qt():
    global _app
    _app = QGuiApplication.instance() or QGuiApplication([])
    return _app


def svg_to_png(svg: str, out: Path, size: tuple[int, int] = (W, H)) -> Path:
    _qt()
    w, h = size
    r = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    if not r.isValid():
        raise CharError("그림 코드(SVG)를 읽지 못했어요")
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(QColor("white"))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    r.render(p, QRectF(0, 0, w, h))
    p.end()
    if not img.save(str(out)):
        raise CharError(f"그림 저장 실패: {out}")
    return out


def _svg_from(answer: str) -> str:
    m = re.search(r"<svg\b.*?</svg>", answer, re.S)
    if not m:
        raise CharError("AI 답에 SVG 그림이 없어요")
    return m.group(0)


def draw_one(text: str, scene: str, style: str, out: Path, tries: int = 3, model: str = "") -> Path:
    last = None
    for k in range(tries):
        try:
            svg = _svg_from(ai.ask_text(PROMPT.format(text=text, scene=scene, style=STYLES[style], cast=CAST, w=W, h=H),
                                        timeout=900, model=model))
            out.with_suffix(".svg").write_text(svg, "utf-8")
            return svg_to_png(svg, out)
        except (CharError, ai.AIError) as exc:
            last = exc
            if k + 1 < tries:
                time.sleep(2 * (k + 1))
    raise CharError(f"{out.name}: {last}")


def draw_all(jobs: list[tuple[str, str]], style: str, folder: Path, say=lambda m: None, workers: int = 11, model: str = "") -> list[Path]:
    """jobs = [(글, 장면)…] → 같은 순서의 PNG 목록. 이미 그린 장은 다시 그리지 않는다."""
    folder.mkdir(parents=True, exist_ok=True)
    _qt()  # QGuiApplication 은 주 스레드에서 먼저 만든다
    outs = [folder / f"{i + 1:02d}.png" for i in range(len(jobs))]
    todo = [i for i, o in enumerate(outs) if not o.is_file()]
    done = [len(outs) - len(todo)]

    def one(i: int) -> Path:
        p = draw_one(jobs[i][0], jobs[i][1], style, outs[i], model=model)
        done[0] += 1
        say(f"{style} 그림 {done[0]}/{len(outs)}장 완성")
        return p

    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(one, todo))
    return outs

