"""모든 화면이 같이 쓰는 모양(색·카드·글자)과 작은 부품."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from studio import pipeline

SETTINGS = pipeline.DATA / "설정.json"
G = "#7C3AED"          # 보라 (주 색)
O = "#F97316"          # 주황 (그라데이션 끝)
GRAD = f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {G}, stop:1 {O})"
OK = "#16A34A"
_UI_FONT = "Apple SD Gothic Neo" if sys.platform == "darwin" else "Malgun Gothic"

QSS = f"""
QWidget {{ background: #F5F6FA; color: #1F2330; font-family: '{_UI_FONT}', 'Malgun Gothic', 'Apple SD Gothic Neo', sans-serif; font-size: 18px; }}
QLabel#h1 {{ font-size: 30px; font-weight: 800; }}
QLabel#h2 {{ font-size: 21px; font-weight: 800; }}
QLabel#sub {{ color: #4B5263; font-size: 17px; }}
QLabel#h3 {{ font-size: 17px; font-weight: 700; color: #4B5263; }}
QLabel#small {{ font-size: 15px; color: #8A90A0; }}
QLabel#warn {{ font-size: 16px; color: #B45309; font-weight: 700; }}
QFrame#prow {{ background: white; border: 1px solid #E6E8EF; border-radius: 14px; }}
QFrame#prow QLabel, QFrame#prow QCheckBox {{ background: white; }}
QFrame#prow QLineEdit {{ min-height: 30px; font-size: 16px; padding: 4px 10px; border-radius: 10px; }}
QWidget#plain {{ background: transparent; }}
QPushButton#seg {{ padding: 10px; font-size: 17px; }}
QPushButton#seg:checked {{ border: 2px solid {G}; background: #F3EEFF; color: {G}; }}
QPushButton#topic {{ background: white; border: 2px solid #D5D8E1; border-radius: 14px; padding: 14px 8px; font-size: 18px; font-weight: 700; }}
QPushButton#topic:hover {{ border: 2px solid {G}; }}
QPushButton#topic:checked {{ background: {G}; border: 2px solid {G}; color: white; }}
QMenu {{ background: white; border: 1px solid #D5D8E1; padding: 6px; font-size: 18px; }}
QMenu::item {{ padding: 10px 22px; border-radius: 8px; }}
QMenu::item:selected {{ background: #F3EEFF; color: {G}; }}
QPushButton#soft {{ background: #F3EEFF; border: 1px solid #DCCFFD; color: {G}; }}
QCheckBox#toggle {{ background: white; font-size: 17px; font-weight: 700; spacing: 10px; }}
QCheckBox#toggle::indicator {{ width: 48px; height: 26px; border-radius: 13px; background: #D1D5DB; }}
QCheckBox#toggle::indicator:checked {{ background: {G}; }}
QComboBox {{ background: white; border: 1px solid #D5D8E1; border-radius: 12px; padding: 6px 14px; font-size: 18px; min-height: 44px; }}
QPlainTextEdit#term {{ background: #14151B; color: #E2E8F0; border-radius: 12px; padding: 12px; font-family: Consolas, 'Malgun Gothic'; font-size: 15px; }}
QFrame#card {{ background: white; border: 1px solid #E6E8EF; border-radius: 18px; }}
QFrame#card QLabel, QFrame#card QCheckBox {{ background: white; }}
QPushButton {{ background: white; border: 1px solid #D5D8E1; border-radius: 12px; padding: 12px 18px; font-size: 18px; font-weight: 700; }}
QPushButton:hover {{ border-color: {G}; color: {G}; }}
QPushButton:disabled {{ color: #A0A6B4; }}
QPushButton#big {{ background: {GRAD}; color: white; border: none; font-size: 22px; font-weight: 800; padding: 18px; border-radius: 14px; }}
QPushButton#big:hover {{ color: white; }}
QPushButton#big:disabled {{ background: #C5C9D3; }}
QPushButton#pick {{ text-align: left; padding: 12px 18px; font-size: 17px; font-weight: 600; min-height: 64px; }}
QPushButton#pick:checked {{ border: 2px solid {G}; background: #F3EEFF; }}
QLineEdit {{ background: white; border: 1px solid #D5D8E1; border-radius: 12px; padding: 6px 14px; font-size: 18px; min-height: 44px; }}
QLineEdit:focus, QComboBox:focus {{ border: 2px solid {G}; }}
QProgressBar {{ border: none; border-radius: 10px; background: #ECEEF4; height: 22px; text-align: center; font-size: 15px; font-weight: 800; color: #1F2330; }}
QProgressBar::chunk {{ background: {GRAD}; border-radius: 10px; }}
QFrame#side {{ background: #15161C; }}
QFrame#side QLabel {{ background: #15161C; color: white; }}
QPushButton#nav {{ background: transparent; color: #C9CCD6; border: none; border-radius: 10px; text-align: left; padding: 11px 14px; font-size: 17px; font-weight: 600; }}
QPushButton#nav:hover {{ background: #23252E; color: white; }}
QPushButton#nav:checked {{ background: #2B2D38; color: white; font-weight: 800; }}
QPushButton#oneclick {{ background: {GRAD}; color: white; border: none; border-radius: 14px; padding: 14px; font-size: 18px; font-weight: 800; text-align: left; }}
QFrame#hero {{ background: {GRAD}; border: none; border-radius: 20px; }}
QFrame#hero QLabel {{ background: transparent; color: white; }}
QFrame#stat {{ background: white; border: 1px solid #E6E8EF; border-radius: 16px; }}
QFrame#stat QLabel {{ background: white; }}
QPushButton#link {{ background: transparent; border: none; color: {G}; padding: 6px 4px; font-size: 16px; font-weight: 700; }}
QPushButton#link:hover {{ text-decoration: underline; }}
QPushButton#danger {{ background: white; border: 1px solid #FECACA; color: #DC2626; }}
QPushButton#danger:hover {{ background: #FEF2F2; color: #B91C1C; }}
QPushButton#stop {{ background: #6B7280; color: white; border: none; font-size: 22px; font-weight: 800; padding: 18px; border-radius: 14px; }}
QPushButton#stop:hover {{ background: #4B5563; color: white; }}
QPushButton#chip {{ background: #F3EEFF; border: 1px solid #DCCFFD; color: {G}; border-radius: 16px; padding: 6px 14px; font-size: 15px; font-weight: 700; }}
QPushButton#pickcard {{ background: white; border: 1px solid #E6E8EF; border-radius: 16px; padding: 16px; text-align: left; font-size: 16px; font-weight: 600; }}
QPushButton#pickcard:checked {{ border: 3px solid {G}; background: #FAF7FF; }}
QFrame#pickcard {{ background: white; border: 1px solid #E6E8EF; border-radius: 16px; }}
QFrame#pickcard QLabel {{ background: white; }}
QFrame#tile {{ background: white; border: 1px solid #E6E8EF; border-radius: 12px; }}
QFrame#tile QLabel, QFrame#tile QComboBox {{ background: white; }}
QFrame#bundle {{ background: #FAF7FF; border: 1px solid #DCCFFD; border-radius: 14px; }}
QFrame#bundle QLabel {{ background: #FAF7FF; }}
QFrame#failbox {{ background: #FEF2F2; border: 1px solid #FECACA; border-radius: 14px; }}
QFrame#failbox QLabel {{ background: #FEF2F2; color: #991B1B; }}
QFrame#okrow {{ background: #ECFDF3; border: 1px solid #BBF7D0; border-radius: 14px; }}
QFrame#okrow QLabel {{ background: #ECFDF3; }}
QFrame#badrow {{ background: #FEF2F2; border: 1px solid #FECACA; border-radius: 14px; }}
QFrame#badrow QLabel {{ background: #FEF2F2; }}
QLabel#dot_ok {{ background: {OK}; color: white; border-radius: 14px; min-width: 28px; max-width: 28px; min-height: 28px; max-height: 28px; qproperty-alignment: AlignCenter; font-weight: 900; }}
QLabel#dot_bad {{ background: #DC2626; color: white; border-radius: 14px; min-width: 28px; max-width: 28px; min-height: 28px; max-height: 28px; qproperty-alignment: AlignCenter; font-weight: 900; }}
QLabel#dot_no {{ background: #ECEEF4; color: #4B5263; border-radius: 14px; min-width: 28px; max-width: 28px; min-height: 28px; max-height: 28px; qproperty-alignment: AlignCenter; font-weight: 900; }}
"""


def open_folder(path: Path) -> None:
    if os.name == "nt":
        os.startfile(str(path))
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


def parse_rec_tabs(text: str) -> list:
    """«이름: 말1, 말2» 줄들을 [(이름, [말…])]로. 검색어가 없으면 이름을 검색어로 쓴다."""
    out, seen = [], set()
    for line in text.splitlines():
        name, _, rest = line.partition(":")
        name = name.strip()
        if not name or name in seen:
            continue
        words = [w.strip() for w in rest.replace("，", ",").split(",") if w.strip()] or [name]
        seen.add(name)
        out.append([name, words])
    return out


def load_settings() -> dict:
    if SETTINGS.is_file():
        return json.loads(SETTINGS.read_text("utf-8"))
    return {"account": "다시보기 연구소", "topic": "생활 정보"}


def save_settings(s: dict) -> None:
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(s, ensure_ascii=False, indent=1), "utf-8")


def label(text: str, name: str = "", wrap=True) -> QLabel:
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    l.setWordWrap(wrap)
    return l


def card(*widgets) -> QFrame:
    f = QFrame()
    f.setObjectName("card")
    v = QVBoxLayout(f)
    v.setContentsMargins(28, 24, 28, 24)
    v.setSpacing(16)
    for w in widgets:
        v.addWidget(w) if isinstance(w, QWidget) else v.addLayout(w)
    return f


def page(*widgets) -> QScrollArea:
    inner = QWidget()
    v = QVBoxLayout(inner)
    v.setContentsMargins(40, 28, 40, 40)
    v.setSpacing(20)
    for w in widgets:
        v.addWidget(w) if isinstance(w, QWidget) else v.addLayout(w)
    v.addStretch(1)
    s = QScrollArea()
    s.setWidgetResizable(True)
    s.setFrameShape(QFrame.NoFrame)
    s.setWidget(inner)
    return s


class FnWorker(QObject):
    """오래 걸리는 일 하나를 뒤에서 돌린다. fn(say) 의 결과를 돌려준다."""
    log = Signal(str)
    done = Signal(object, str)          # 결과, 오류

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn(self.log.emit), "")
        except Exception as exc:  # 화면에 쉬운 말로 보여 준다
            self.done.emit(None, str(exc))



class Relay(QObject):
    """뒤 스레드의 신호를 화면(주) 스레드에서 받게 하는 중계기.

    신호를 람다·일반 함수에 바로 이으면 Qt 는 그 함수를 신호를 낸 뒤 스레드에서 불러 버린다(화면을 건드리면 프로그램이 죽음).
    주 스레드에서 만든 이 객체의 메서드에 이으면 Qt 가 주 스레드로 넘겨 부른다."""

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def call(self, *args):
        self.fn(*args)


# ---------- 작은 부품 ----------
def plain(layout_cls=QHBoxLayout, *widgets, margins=0, spacing=8, stretch=False) -> QWidget:
    """배경 없는 줄(또는 칸) 하나에 위젯을 늘어놓는다."""
    w = QWidget()
    w.setObjectName("plain")
    lay = layout_cls(w)
    lay.setContentsMargins(margins, margins, margins, margins)
    lay.setSpacing(spacing)
    for x in widgets:
        lay.addWidget(x) if isinstance(x, QWidget) else lay.addLayout(x)
    if stretch:
        lay.addStretch(1)
    return w


def row(*widgets, stretch=False, spacing=8) -> QWidget:
    return plain(QHBoxLayout, *widgets, spacing=spacing, stretch=stretch)


def col(*widgets, spacing=8) -> QWidget:
    return plain(QVBoxLayout, *widgets, spacing=spacing)


def button(text: str, fn=None, name: str = "") -> QPushButton:
    b = QPushButton(text)
    if name:
        b.setObjectName(name)
    if fn:
        b.clicked.connect(lambda _=False: fn())
    return b


def toggle(text: str, on: bool, fn=None) -> QCheckBox:
    c = QCheckBox(text)
    c.setObjectName("toggle")
    c.setChecked(bool(on))
    if fn:
        c.toggled.connect(fn)
    return c


def seg(items, cur, fn) -> tuple[QWidget, dict]:
    """여러 개 중 하나 고르기 단추 줄. items=[(값, 글)]"""
    w = QWidget()
    w.setObjectName("plain")
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(6)
    btns = {}

    def pick(k):
        for kk, bb in btns.items():
            bb.setChecked(kk == k)
        fn(k)
    for k, t in items:
        b = QPushButton(t)
        b.setObjectName("seg")
        b.setCheckable(True)
        b.setChecked(k == cur)
        b.clicked.connect(lambda _=False, kk=k: pick(kk))
        btns[k] = b
        h.addWidget(b)
    return w, btns


def pill(text: str, kind: str = "ok") -> QLabel:
    l = QLabel(text)
    l.setStyleSheet(PILL[kind])
    l.setAlignment(Qt.AlignCenter)
    return l


PILL = {"ok": "background:#DCFCE7;color:#166534;border-radius:10px;padding:3px 10px;font-size:14px;font-weight:800;",
        "bad": "background:#FEE2E2;color:#B91C1C;border-radius:10px;padding:3px 10px;font-size:14px;font-weight:800;",
        "wait": "background:#FEF3C7;color:#92400E;border-radius:10px;padding:3px 10px;font-size:14px;font-weight:800;",
        "off": "background:#ECEEF4;color:#4B5263;border-radius:10px;padding:3px 10px;font-size:14px;font-weight:800;"}


def set_pill(l: QLabel, text: str, kind: str) -> None:
    l.setText(text)
    l.setStyleSheet(PILL[kind])


def note(text: str, kind: str = "soft") -> QLabel:
    """안내 상자 (soft=연보라 · warn=노랑 · bad=빨강)."""
    l = label(text)
    l.setTextFormat(Qt.RichText)
    l.setStyleSheet({"soft": "background:#F3EEFF;border:1px solid #DCCFFD;border-radius:12px;padding:12px 14px;font-size:16px;",
                     "warn": "background:#FFFBEB;border:1px solid #FDE68A;border-radius:12px;padding:12px 14px;font-size:16px;color:#78350F;",
                     "bad": "background:#FEF2F2;border:1px solid #FECACA;border-radius:12px;padding:12px 14px;font-size:16px;color:#991B1B;"}[kind])
    return l


def term(min_h: int = 220, empty: str = "아직 기록이 없어요") -> QPlainTextEdit:
    t = QPlainTextEdit()
    t.setReadOnly(True)
    t.setObjectName("term")
    t.setMinimumHeight(min_h)
    t.setPlaceholderText(empty)
    return t


def stamp() -> str:
    return time.strftime("%m-%d %H:%M:%S ")


def clear(layout) -> None:
    while layout.count():
        it = layout.takeAt(0)
        w = it.widget()
        if w:
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif it.layout():
            clear(it.layout())


def num(text: str, default: int, lo: int, hi: int) -> int:
    m = re.search(r"-?\d+", str(text or ""))
    return max(lo, min(hi, int(m.group(0)))) if m else default


def small_edit(val, width: int = 70) -> QLineEdit:
    e = QLineEdit(str(val))
    e.setFixedWidth(width)
    e.setAlignment(Qt.AlignCenter)
    return e
