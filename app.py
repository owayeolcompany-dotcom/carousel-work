"""인스타 오토 스튜디오 (새 단순 화면) — 50~60대가 보기 편하게 큰 글씨·큰 버튼."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QObject, QSize, QThread, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
                               QDialog, QFileDialog, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout,
                               QWidget)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from studio import ai, community, instagram, kit, phone, pipeline, preview, recommend, render, updater  # noqa: E402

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


class Worker(QObject):
    progress = Signal(int, int, str)
    finished = Signal(str)
    failed = Signal(str)

    def __init__(self, url: str, account: str, style: dict | None = None):
        super().__init__()
        self.url, self.account, self.style = url, account, dict(style or {})

    def run(self):
        try:
            out = pipeline.run(self.url, self.account, lambda p: self.progress.emit(p.step, p.percent, p.message), self.style)
            self.finished.emit(str(out))
        except Exception as exc:  # 화면에 쉬운 말로 보여 준다
            self.failed.emit(str(exc))


class UploadWorker(QObject):
    log = Signal(str)
    done = Signal(str, str)             # 게시물 주소, 오류

    def __init__(self, folder: Path, token: str):
        super().__init__()
        self.folder, self.token = folder, token

    def run(self):
        try:
            self.done.emit(instagram.publish_carousel(self.folder, self.token, self.log.emit), "")
        except Exception as exc:  # 화면에 쉬운 말로 보여 준다
            self.done.emit("", str(exc))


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


class RecWorker(QObject):
    done = Signal(str, list, str)       # 탭 열쇠, 결과, 오류

    def __init__(self, key, fn):
        super().__init__()
        self.key, self.fn = key, fn

    def run(self):
        try:
            self.done.emit(self.key, self.fn(), "")
        except Exception as exc:
            self.done.emit(self.key, [], str(exc))


class CookieWorker(QObject):
    log = Signal(str)
    done = Signal(str)

    def __init__(self, serial, topic, minutes, force):
        super().__init__()
        self.args = (serial, topic, minutes)
        self.force = force
        self.halt = False

    def run(self):
        try:
            msg = phone.session(*self.args, log=self.log.emit, stop=lambda: self.halt, force=self.force)
        except Exception as exc:
            msg = "멈췄어요: " + str(exc)
        self.done.emit(msg)


class UpdWorker(QObject):
    done = Signal(int, str, str)       # 새 변경 개수, 새 버전, 오류

    def __init__(self, apply):
        super().__init__()
        self.apply = apply

    def run(self):
        try:
            n = updater.check()
            ver = updater.apply() if (self.apply and n) else ""
            self.done.emit(n, ver, "")
        except Exception as exc:
            self.done.emit(0, "", str(exc))


class PairWorker(QObject):
    log = Signal(str)
    done = Signal(str, str)

    def __init__(self, name, pw):
        super().__init__()
        self.name, self.pw, self.halt = name, pw, False

    def run(self):
        try:
            self.done.emit(phone.wireless_pair(self.name, self.pw, lambda: self.halt, self.log.emit), "")
        except Exception as exc:
            self.done.emit("", str(exc))


class Main(QMainWindow):
    NAV = [("home", "🏠  홈"), ("make", "🖼  캐러셀 만들기"), ("auto", "⚡  자동제작"), ("cookie", "🍪  쿠키작업"),
           ("phone_up", "📱  폰 업로드"), ("pc_up", "💻  PC 업로드"), ("sched", "⏰  자동 시작"),
           ("phone", "🔌  폰 연결"), ("command", "💬  명령하기"), ("settings", "⚙  설정")]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("인스타 오토 스튜디오")
        self.resize(1360, 900)
        self.s = load_settings()
        self.rec_page = 0
        self.stack = QStackedWidget()
        self.pages = {}
        self.make = self.build_make()
        self.run_pg = self.build_progress()
        self.result = self.build_result()
        self.settings_pg = self.build_settings()
        self.phone_pg = self.build_phone()
        self.cookie_pg = self.build_cookie()
        self.auto_pg = self.build_auto()
        self.phone_up_pg = self.build_phone_up()
        self.pc_up_pg = self.build_pc_up()
        self.sched_pg = self.build_sched()
        self.command_pg = self.build_command()
        self.home = self.build_home()
        self.pages = {"home": self.home, "make": self.make, "auto": self.auto_pg, "cookie": self.cookie_pg,
                      "phone_up": self.phone_up_pg, "pc_up": self.pc_up_pg, "sched": self.sched_pg,
                      "phone": self.phone_pg, "command": self.command_pg, "settings": self.settings_pg}
        for w in list(self.pages.values()) + [self.run_pg, self.result]:
            self.stack.addWidget(w)
        root = QWidget()
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(self.sidebar())
        h.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.nav_to("home")

    # ---------- 왼쪽 메뉴 ----------
    def sidebar(self) -> QWidget:
        f = QFrame()
        f.setObjectName("side")
        f.setFixedWidth(250)
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 22, 16, 18)
        v.setSpacing(4)
        top = QHBoxLayout()
        logo = label("인", wrap=False)
        logo.setFixedSize(42, 42)
        logo.setAlignment(Qt.AlignCenter)
        logo.setStyleSheet(f"background:{GRAD};color:white;border-radius:12px;font-size:20px;font-weight:900;")
        top.addWidget(logo)
        name = label("인스타\n오토 스튜디오", wrap=False)
        name.setStyleSheet("font-size:15px;font-weight:800;line-height:110%;")
        top.addWidget(name, 1)
        v.addLayout(top)
        v.addSpacing(18)
        self.nav_btns = {}
        for key, text in self.NAV:
            b = QPushButton(text)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, k=key: self.nav_to(k))
            self.nav_btns[key] = b
            v.addWidget(b)
        v.addStretch(1)
        one = QPushButton("🚀  원클릭\n만들기 → 올리기를 한 번에")
        one.setObjectName("oneclick")
        one.clicked.connect(self.open_oneclick)
        v.addWidget(one)
        v.addSpacing(8)
        self.upd_btn = QPushButton("⬇ 업데이트")
        self.upd_btn.setObjectName("nav")
        self.upd_btn.clicked.connect(self.do_update)
        v.addWidget(self.upd_btn)
        QTimer.singleShot(1500, lambda: self.run_update(False))
        return f

    def nav_to(self, key):
        w = self.pages.get(key)
        if w is None:
            return
        if not self.go(w):
            return
        for k, b in self.nav_btns.items():
            b.setChecked(k == key)
        hook = {"home": self.refresh_home, "cookie": self.open_cookie_refresh, "phone": self.open_phone_refresh,
                "phone_up": self.pu_refresh, "pc_up": self.pc_refresh, "sched": self.sched_refresh}.get(key)
        if hook:
            hook()

    def go(self, w):
        if self.stack.currentWidget() is self.run_pg and getattr(self, "busy", False) and w is not self.run_pg:
            QMessageBox.information(self, "만드는 중", "지금 만드는 중이에요. 끝날 때까지 기다려 주세요.")
            return False
        self.stack.setCurrentWidget(w)
        if hasattr(self, "nav_btns"):
            key = next((k for k, pw in self.pages.items() if pw is w), None)
            for k, b in self.nav_btns.items():
                b.setChecked(k == key)
        return True

    # ---------- 홈 ----------
    def build_home(self):
        hero = QFrame()
        hero.setObjectName("hero")
        hv = QHBoxLayout(hero)
        hv.setContentsMargins(30, 26, 30, 26)
        ht = QVBoxLayout()
        t1 = label("오늘도 연금처럼 꾸준히 💰", wrap=False)
        t1.setStyleSheet("font-size:26px;font-weight:900;")
        t2 = label("캐러셀 만들기부터 계정 키우기, 업로드까지 여기서 한 번에 할 수 있어요.")
        t2.setStyleSheet("font-size:16px;")
        ht.addWidget(t1)
        ht.addWidget(t2)
        hv.addLayout(ht, 1)
        go = QPushButton("✨ 캐러셀 만들러 가기")
        go.setStyleSheet("QPushButton{background:white;color:#5B21B6;border:none;border-radius:12px;padding:12px 18px;font-weight:800;}")
        go.clicked.connect(lambda: self.nav_to("make"))
        hv.addWidget(go)
        self.stat_labels = {}
        stats = QHBoxLayout()
        stats.setSpacing(14)
        for key, icon, name in (("ai", "🤖", "AI 연동"), ("kit", "🧰", "볼케이노킷"), ("phones", "📱", "등록된 폰"),
                                ("made", "🖼", "만든 캐러셀")):
            f = QFrame()
            f.setObjectName("stat")
            g = QHBoxLayout(f)
            g.setContentsMargins(18, 14, 18, 14)
            ic = label(icon, wrap=False)
            ic.setStyleSheet("font-size:26px;")
            g.addWidget(ic)
            col = QVBoxLayout()
            col.addWidget(label(name, "small"))
            val = label("…", "h2")
            col.addWidget(val)
            g.addLayout(col, 1)
            self.stat_labels[key] = val
            stats.addWidget(f, 1)
        self.check_box = QVBoxLayout()
        self.check_box.setSpacing(8)
        self.recent_grid = QGridLayout()
        self.recent_grid.setSpacing(10)
        cols = QHBoxLayout()
        cols.setSpacing(16)
        cols.addWidget(card(label("시작하기 체크리스트", "h2"), label("위에서부터 하나씩 하면 돼요. 끝난 일은 «완료»로 바뀌어요.", "small"),
                            self.check_box), 1)
        cols.addWidget(card(label("최근 만든 캐러셀", "h2"), self.recent_grid), 1)
        return page(hero, stats, cols)

    def refresh_home(self):
        ai_ok, _ = ai.status()
        kit_ok, _ = kit.ready()
        try:
            phones = [d for d in phone.devices() if d.state == "device"] if phone.adb_path() else []
        except phone.PhoneError:
            phones = []
        made = sorted((p for p in pipeline.OUT.glob("*/검사결과.json")), key=lambda p: p.stat().st_mtime, reverse=True)
        self.stat_labels["ai"].setText("연동됨" if ai_ok else "연동 필요")
        self.stat_labels["kit"].setText("연결됨" if kit_ok else "꺼져 있음")
        self.stat_labels["phones"].setText(f"{len(phones)}대")
        self.stat_labels["made"].setText(f"{len(made)}편")
        steps = [("필요한 도구 확인 (볼케이노킷)", kit_ok, "settings"), ("AI 연동 (클로드 코드)", ai_ok, "settings"),
                 ("첫 캐러셀 만들기", bool(made), "make"), ("폰 연결하고 등록하기", bool(phones), "phone"),
                 ("쿠키작업 2분 시험해 보기", bool(self.s.get("cookie_tested")), "cookie")]
        while self.check_box.count():
            w = self.check_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        for i, (name, ok, key) in enumerate(steps, 1):
            b = QPushButton(("✅  " if ok else f"{i}.  ") + name + ("   완료" if ok else "   하러 가기 →"))
            b.setObjectName("pick")
            b.setStyleSheet("QPushButton{background:#ECFDF3;border:1px solid #BBF7D0;color:#166534;}" if ok else "")
            b.clicked.connect(lambda _=False, k=key: self.nav_to(k))
            self.check_box.addWidget(b)
        if all(ok for _, ok, _ in steps):
            done = QPushButton("🎉 준비가 다 됐습니다! — 🚀 원클릭으로 시작하기")
            done.setObjectName("big")
            done.clicked.connect(self.open_oneclick)
            self.check_box.addWidget(done)
        while self.recent_grid.count():
            w = self.recent_grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        for i, m in enumerate(made[:6]):
            thumb = next(iter(sorted(m.parent.glob("01_*.jpg"))), None)
            if not thumb:
                continue
            b = QPushButton()
            b.setFixedSize(132, 165)
            b.setStyleSheet(f"QPushButton{{border:none;border-image:url('{thumb.as_posix()}') 0 0 0 0 stretch stretch;border-radius:10px;}}")
            b.setToolTip(m.parent.name)
            b.clicked.connect(lambda _=False, f=m.parent: self.show_result(f))
            self.recent_grid.addWidget(b, i // 3, i % 3)
        if not made:
            self.recent_grid.addWidget(label("아직 만든 캐러셀이 없어요.", "sub"), 0, 0)

    # ---------- 만들기 ----------
    def style_cfg(self) -> dict:
        st = self.s.setdefault("style", {})
        for k, v in dict(render.DEFAULT_STYLE, slides=0, count=1).items():
            st.setdefault(k, v)
        return st

    def build_make(self):
        st = self.style_cfg()
        # 왼쪽: 무엇을 만들까요?
        self.link = QLineEdit()
        self.link.setPlaceholderText("유튜브 쇼츠·영상 주소 / 뉴스 기사 주소 / 커뮤니티 글 주소 / 이슈 낱말")
        self.account = QLineEdit(self.s["account"])
        self.mk_count = QComboBox()
        for n in range(1, 21):
            self.mk_count.addItem(f"{n}편", n)
        self.mk_count.setCurrentIndex(max(0, int(st.get("count") or 1) - 1))
        self.mk_slides = QComboBox()
        self.mk_slides.addItem("내용에 맞게 (5~10장)", 0)
        for n in range(5, 11):
            self.mk_slides.addItem(f"{n}장 (표지 포함)", n)
        self.mk_slides.setCurrentIndex(max(0, self.mk_slides.findData(int(st.get("slides") or 0))))
        self.face_big_btns = self.seg_row([("avoid", "피하기"), ("ok", "써도 됨")], st["face_big"], "face_big")
        self.face_hide_btns = self.seg_row([("none", "안 함"), ("mosaic", "모자이크"), ("blur", "흐림")], st["face_hide"], "face_hide")
        self.start = QPushButton("▶  만들기 시작")
        self.start.setObjectName("big")
        self.start.clicked.connect(self.begin)
        comm = QPushButton("🔥 요즘 이슈 + 커뮤니티에서 고르기")
        comm.setObjectName("soft")
        comm.clicked.connect(lambda: self.nav_to("auto"))
        left = card(label("무엇을 만들까요?", "h2"),
                    label("쓰고 싶은 소재를 직접 넣으세요. 비워 두면 «자동제작»에서 정한 조건으로 AI가 소재를 찾아요.", "small"),
                    self.link, comm,
                    self.pair_row("몇 편 만들까요?", self.mk_count, "몇 장으로?", self.mk_slides),
                    label("내 채널 이름 (이름표)", "h3"), self.account,
                    label("사진 속 사람 얼굴  (누르면 바로 저장돼요)", "h2"),
                    self.pair_row("얼굴 큰 장면", self.face_big_btns[0], "얼굴 가리기", self.face_hide_btns[0]),
                    label("· 글과 상관없는 사람 얼굴이 크게 나온 장면은 고르지 않아요.\n"
                          "· 모자이크·흐림은 사진에 나온 얼굴을 찾아서 전부 가려요. 옆얼굴·아주 작은 얼굴은 놓칠 수 있으니 올리기 전에 꼭 확인하세요.\n"
                          "· 다음에 만드는 캐러셀부터 적용돼요.", "small"),
                    self.start)

        # 오른쪽: 디자인 고르기
        self.dz_dir = pipeline.DATA / "미리보기"
        self.dz_tiles = {}
        grid = QGridLayout()
        grid.setSpacing(8)
        for i, (key, name) in enumerate(render.DESIGNS.items()):
            b = QPushButton(name)
            b.setCheckable(True)
            b.setFixedSize(118, 172)
            b.setToolTip(render.DESIGN_HELP[key])
            b.clicked.connect(lambda _=False, k=key: self.set_style("design", k))
            self.dz_tiles[key] = b
            grid.addWidget(b, i // 5, i % 5)
        grid_w = QWidget()
        grid_w.setObjectName("plain")
        grid_w.setLayout(grid)
        self.pv_cover, self.pv_body = QLabel(), QLabel()
        pv = QHBoxLayout()
        for lab, cap in ((self.pv_cover, "표지(첫 장)"), (self.pv_body, "내용 장")):
            col = QVBoxLayout()
            lab.setFixedSize(216, 270)
            col.addWidget(lab)
            c = label(cap, "small")
            c.setAlignment(Qt.AlignCenter)
            col.addWidget(c)
            pv.addLayout(col)
        pv.addStretch(1)
        self.dz_font = QComboBox()
        self.dz_font.addItem("이 디자인의 기본 글꼴", "")
        for f, n in render.FONTS.items():
            self.dz_font.addItem(n, f)
        self.dz_font.setCurrentIndex(max(0, self.dz_font.findData(st.get("font", ""))))
        self.dz_font.currentIndexChanged.connect(lambda _: self.set_style("font", self.dz_font.currentData()))
        self.acc_row = self.swatches(list(render.ACCENTS.values()), "accent")
        self.bg_row = self.swatches([""] + [v for v in render.BGS.values() if v], "bg")
        self.stroke_btns = self.seg_row([("none", "없음"), ("thin", "얇게"), ("thick", "굵게")], st["stroke"], "stroke")
        self.dz_channel = QLineEdit(st.get("channel", ""))
        self.dz_channel.setPlaceholderText("비우면 안 넣어요")
        self.dz_channel.editingFinished.connect(lambda: self.set_style("channel", self.dz_channel.text().strip()))
        self.dz_swipe = QLineEdit(st.get("swipe", ""))
        self.dz_swipe.setPlaceholderText("비우면 안 넣어요")
        self.dz_swipe.editingFinished.connect(lambda: self.set_style("swipe", self.dz_swipe.text().strip()))
        self.dz_help = label("", "small")
        right = card(label("🎨 디자인 고르기  10가지 · 누르면 바로 바뀌어요", "h2"), grid_w, pv,
                     label("글꼴 (전부 상업용 무료 글꼴)", "h3"), self.dz_font,
                     label("강조색", "h3"), self.acc_row, label("바탕색", "h3"), self.bg_row,
                     label("글자 테두리 (흰 글자가 사진에 묻혀 안 읽힐 때)", "h3"), self.stroke_btns[0],
                     self.pair_row("표지에 넣을 채널 이름 (비우면 안 넣어요)", self.dz_channel,
                                   "표지 넘겨보기 문구 (비우면 안 넣어요)", self.dz_swipe),
                     self.dz_help)
        cols = QHBoxLayout()
        cols.setSpacing(16)
        cols.addWidget(left, 5)
        cols.addWidget(right, 6)
        cols_w = QWidget()
        cols_w.setObjectName("plain")
        cols_w.setLayout(cols)
        QTimer.singleShot(200, self.refresh_design)
        return page(label("캐러셀 만들기", "h1"),
                    label("소재를 넣고 디자인을 고른 뒤 «만들기 시작»을 누르세요. 한 편에 보통 15~30분 걸려요.", "sub"), cols_w)

    def pair_row(self, a_lab, a, b_lab, b):
        g = QGridLayout()
        g.addWidget(label(a_lab, "h3"), 0, 0)
        g.addWidget(label(b_lab, "h3"), 0, 1)
        g.addWidget(a, 1, 0)
        g.addWidget(b, 1, 1)
        w = QWidget()
        w.setObjectName("plain")
        w.setLayout(g)
        return w

    def seg_row(self, items, cur, key):
        w = QWidget()
        w.setObjectName("plain")
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        btns = {}
        for k, t in items:
            b = QPushButton(t)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setChecked(k == cur)
            b.clicked.connect(lambda _=False, kk=k: self.set_style(key, kk))
            btns[k] = b
            h.addWidget(b)
        return w, btns

    def swatches(self, colors, key):
        w = QWidget()
        w.setObjectName("plain")
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        for c in colors:
            b = QPushButton("기본" if not c else "")
            b.setFixedSize(64 if not c else 44, 44)
            b.setProperty("val", c)
            b.setStyleSheet(f"QPushButton{{background:{c or 'white'};border:2px solid #D5D8E1;border-radius:10px;padding:0;font-size:14px;}}")
            b.clicked.connect(lambda _=False, v=c: self.set_style(key, v))
            h.addWidget(b)
        plus = QPushButton("+")
        plus.setFixedSize(44, 44)
        plus.clicked.connect(lambda: self.pick_color(key))
        h.addWidget(plus)
        h.addStretch(1)
        return w

    def pick_color(self, key):
        from PySide6.QtWidgets import QColorDialog
        c = QColorDialog.getColor(parent=self)
        if c.isValid():
            self.set_style(key, c.name())

    def set_style(self, key, val):
        st = self.style_cfg()
        st[key] = val
        save_settings(self.s)
        btns = {"face_big": self.face_big_btns[1], "face_hide": self.face_hide_btns[1], "stroke": self.stroke_btns[1]}.get(key)
        if btns:
            for k, b in btns.items():
                b.setChecked(k == val)
        if key in ("face_big", "face_hide"):
            return
        self.refresh_design(tiles=key in ("accent", "bg"))

    def refresh_design(self, tiles=True):
        st = self.style_cfg()
        try:
            if tiles or not getattr(self, "dz_tiles_ready", False):
                for k, path in preview.tiles(st, self.dz_dir).items():
                    b = self.dz_tiles[k]
                    b.setIcon(QIcon(str(path)))
                    b.setIconSize(QSize(104, 130))
                self.dz_tiles_ready = True
            pa, pb = preview.draw(st, self.dz_dir, st.get("channel") or self.s.get("account", ""))
        except Exception as exc:  # 미리보기 실패는 만들기를 막지 않는다
            self.dz_help.setText("미리보기를 그리지 못했어요: " + str(exc))
            return
        for k, b in self.dz_tiles.items():
            b.setChecked(k == st["design"])
            b.setStyleSheet(f"QPushButton{{padding:4px;font-size:14px;}} QPushButton:checked{{border:3px solid {G};background:#F3EEFF;}}")
        self.pv_cover.setPixmap(QPixmap(str(pa)).scaled(216, 270, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.pv_body.setPixmap(QPixmap(str(pb)).scaled(216, 270, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        for row, key in ((self.acc_row, "accent"), (self.bg_row, "bg")):
            for b in row.findChildren(QPushButton):
                v = b.property("val")
                if v is None:
                    continue
                sel = (v or "") == (st.get(key) or "")
                b.setStyleSheet(f"QPushButton{{background:{v or 'white'};border:{3 if sel else 2}px solid {G if sel else '#D5D8E1'};"
                                "border-radius:10px;padding:0;font-size:14px;}")
        self.dz_help.setText(f"지금 고른 디자인: {render.DESIGNS[st['design']]} — {render.DESIGN_HELP[st['design']]}. "
                             "다음에 만드는 캐러셀부터 이 모양으로 나와요 (이미 만든 건 안 바뀌어요).")

    # ---------- 자동제작 ----------
    def auto_cfg(self) -> dict:
        a = self.s.setdefault("auto", {})
        a.setdefault("mode", "topic")                  # topic: 주제로 유튜브 뉴스 · issue: 요즘 이슈 + 커뮤니티
        a.setdefault("topics", self.s.get("topic", ""))
        a.setdefault("min_views", 10000)
        a.setdefault("months", 3)
        a.setdefault("max_len", 15)
        a.setdefault("exclude", "")
        a.setdefault("sites", list(community.SITES))
        a.setdefault("per_site", 8)
        return a

    def build_auto(self):
        a = self.auto_cfg()
        self.au_mode = self.seg_row2([("topic", "📺 주제로 찾기 (유튜브 뉴스)"), ("issue", "🔥 요즘 이슈 + 커뮤니티")], a["mode"],
                                     lambda k: self.au_set_mode(k))
        self.au_topics = QLineEdit(a["topics"])
        self.au_topics.setPlaceholderText("예: 생활 정보, 보이스피싱, 건강 (쉼표로 여러 개 · 편마다 돌아가며 써요)")
        self.au_views = QLineEdit(str(a["min_views"]))
        self.au_months = QLineEdit(str(a["months"]))
        self.au_len = QLineEdit(str(a["max_len"]))
        self.au_ex = QLineEdit(a["exclude"])
        self.au_ex.setPlaceholderText("이 낱말이 들어간 소재는 빼요 (쉼표로)")
        self.topic_box = card(label("① 어떤 소재를 찾을까요?", "h2"), self.au_topics,
                              label("② 찾아올 영상 조건  (링크를 직접 넣어 만드는 편에는 적용하지 않아요)", "h2"),
                              self.pair_row("최소 조회수", self.au_views, "최근 몇 개월 안", self.au_months),
                              self.pair_row("영상 최대 길이(분)", self.au_len, "빼고 싶은 낱말", self.au_ex))
        # 커뮤니티
        self.au_site_chk = {}
        sg = QGridLayout()
        for i, name in enumerate(community.SITES):
            c = QCheckBox(name)
            c.setChecked(name in a["sites"])
            self.au_site_chk[name] = c
            sg.addWidget(c, i // 5, i % 5)
        sg_w = QWidget()
        sg_w.setObjectName("plain")
        sg_w.setLayout(sg)
        self.au_list = QVBoxLayout()
        self.au_list.setSpacing(6)
        self.au_msg = label("«인기글 불러오기»를 누르면 지금 커뮤니티에서 뜨는 글을 모아 와요 (볼케이노킷 크롬 사용, 1~2분).", "small")
        load = QPushButton("↻ 인기글 불러오기")
        load.clicked.connect(self.au_load_issue)
        self.issue_box = card(label("국내 커뮤니티 인기글", "h2"),
                              label("커뮤니티 글은 사실이 아닐 수 있어서, 만들 때 같은 소식을 다룬 기사로 한 번 더 확인해요.", "small"),
                              sg_w, load, self.au_msg, self.au_list)
        # 만드는 모양 · 이대로 만들기
        save = QPushButton("저장")
        save.clicked.connect(self.au_save)
        go = QPushButton("⚡ 이대로 만들기")
        go.setObjectName("big")
        go.clicked.connect(self.au_go)
        bottom = card(label("③ 만드는 모양", "h2"),
                      label("디자인·장수·얼굴 처리는 «캐러셀 만들기» 화면에서 고른 그대로 써요. 링크를 넣어 만들 때도 똑같이 적용돼요.", "small"),
                      label("④ 이대로 만들기", "h2"),
                      label("«캐러셀 만들기»에서 고른 편수만큼, 안 쓴 소재를 골라 차례로 만들어요.", "small"), save, go)
        self.au_set_mode(a["mode"], save=False)
        return page(label("⚡ 자동제작", "h1"), label("AI가 소재를 알아서 찾아 만들어요. 찾는 방법을 고르세요.", "sub"),
                    self.au_mode[0], self.topic_box, self.issue_box, bottom)

    def seg_row2(self, items, cur, fn):
        w = QWidget()
        w.setObjectName("plain")
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        btns = {}
        for k, t in items:
            b = QPushButton(t)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setChecked(k == cur)
            b.clicked.connect(lambda _=False, kk=k: fn(kk))
            btns[k] = b
            h.addWidget(b)
        return w, btns

    def au_set_mode(self, k, save=True):
        for kk, b in self.au_mode[1].items():
            b.setChecked(kk == k)
        self.topic_box.setVisible(k == "topic")
        self.issue_box.setVisible(k == "issue")
        if save:
            self.auto_cfg()["mode"] = k
            save_settings(self.s)

    def au_save(self, quiet=False):
        a = self.auto_cfg()

        def num(w, d):
            try:
                return max(0, int(float(w.text().replace(",", ""))))
            except ValueError:
                return d
        a.update(topics=self.au_topics.text().strip(), min_views=num(self.au_views, 10000), months=num(self.au_months, 3),
                 max_len=num(self.au_len, 15), exclude=self.au_ex.text().strip(),
                 sites=[n for n, c in self.au_site_chk.items() if c.isChecked()])
        save_settings(self.s)
        if not quiet:
            QMessageBox.information(self, "자동제작", "저장했어요.")

    def au_load_issue(self):
        self.au_save(quiet=True)
        a = self.auto_cfg()
        if getattr(self, "au_busy", False):
            return
        self.au_busy = True
        self.au_msg.setText("커뮤니티 인기글을 모으는 중… (1~2분)")
        ex = [w.strip() for w in a["exclude"].split(",") if w.strip()]
        self.au_th = QThread()
        self.au_wk = FnWorker(lambda say: community.hot(a["sites"], a["per_site"], ex, say))
        self.au_wk.moveToThread(self.au_th)
        self.au_th.started.connect(self.au_wk.run)
        self.au_wk.log.connect(self.au_msg.setText)
        self.au_wk.done.connect(self.au_got_issue)
        self.au_th.start()

    def au_got_issue(self, rows, err):
        self.au_th.quit()
        self.au_th.wait()
        self.au_busy = False
        while self.au_list.count():
            w = self.au_list.takeAt(0).widget()
            if w:
                w.deleteLater()
        if err:
            self.au_msg.setText("❌ 못 불러왔어요: " + err)
            return
        rows = [r for r in rows if not pipeline.used_before(community.post_id(r["url"]), r["title"])]
        self.au_rows = rows
        self.au_msg.setText(f"{len(rows)}개를 모았어요. 만들 글을 누르면 바로 만들기 시작해요.")
        for r in rows:
            b = QPushButton(f"[{r['site']}]  {r['title'][:60]}")
            b.setObjectName("pick")
            b.clicked.connect(lambda _=False, u=r["url"]: self.begin(u, 1))
            self.au_list.addWidget(b)

    def au_go(self):
        self.au_save(quiet=True)
        a = self.auto_cfg()
        if a["mode"] == "issue":
            rows = getattr(self, "au_rows", [])
            if not rows:
                QMessageBox.information(self, "자동제작", "먼저 «인기글 불러오기»를 눌러 주세요.")
                return
            n = self.mk_count.currentData() or 1
            self.mk_slides_sync()
            self.mk_jobs_from(list(r["url"] for r in rows[:n]))
            return
        if not a["topics"]:
            QMessageBox.information(self, "자동제작", "① 어떤 소재를 찾을지 적어 주세요.")
            return
        self.begin("")

    def mk_slides_sync(self):
        st = self.style_cfg()
        st["slides"] = self.mk_slides.currentData() or 0
        save_settings(self.s)

    def mk_jobs_from(self, urls, after=None):
        if getattr(self, "busy", False):
            QMessageBox.information(self, "만드는 중", "지금 만드는 중이에요.")
            return
        self.mk_jobs, self.mk_done, self.mk_fail, self.mk_after = list(urls), [], [], after
        self.next_job()

    # ---------- 진행 ----------
    def build_progress(self):
        self.p_title = label("캐러셀을 만들고 있어요", "h1")
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setFormat("%p%")
        self.p_msg = label("", "h2")
        self.p_clock = label("", "sub")
        self.step_labels = []
        steps = QVBoxLayout()
        for i, s in enumerate(pipeline.STEPS):
            l = label(f"○  {i + 1}단계 · {s}")
            l.setStyleSheet("font-size:24px;color:#6B7280;background:white;")
            self.step_labels.append(l)
            steps.addWidget(l)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        note = label("창을 닫지 마세요. 멈춘 것처럼 보여도 위의 «지난 시간» 시계가 움직이면 정상으로 일하는 중이에요.", "sub")
        return page(self.p_title, card(self.bar, self.p_msg, self.p_clock), card(steps), note)

    def begin(self, url: str | None = None, count: int | None = None, after=None):
        """만들기 시작. url 이 비면 자동제작 조건(주제)으로 소재를 찾는다. count 편을 차례로 만든다."""
        if getattr(self, "busy", False):
            QMessageBox.information(self, "만드는 중", "지금 만드는 중이에요. 끝난 뒤 다시 눌러 주세요.")
            return
        st = self.style_cfg()
        st["slides"] = self.mk_slides.currentData() or 0
        st["count"] = self.mk_count.currentData() or 1
        self.s["account"] = self.account.text().strip() or self.s["account"]
        save_settings(self.s)
        src = (url if url is not None else self.link.text()).strip()
        if not src:
            src = self.auto_topic()
            if not src:
                QMessageBox.information(self, "소재 필요", "소재를 넣거나, «자동제작»에서 찾을 소재(주제)를 먼저 정해 주세요.")
                return
        n = count or (1 if src.startswith("http") else st["count"])
        self.mk_jobs = [src] * n
        self.mk_done, self.mk_fail, self.mk_after = [], [], after
        self.next_job()

    def auto_topic(self) -> str:
        a = self.s.get("auto", {})
        words = [w.strip() for w in (a.get("topics") or self.s.get("topic", "")).split(",") if w.strip()]
        if not words:
            return ""
        i = self.s.get("auto_i", 0) % len(words)
        self.s["auto_i"] = i + 1
        return words[i]

    def next_job(self):
        if not self.mk_jobs:
            self.busy = False
            self.timer.stop()
            if self.mk_after:
                self.mk_after(self.mk_done, self.mk_fail)
            elif self.mk_done:
                self.show_result(Path(self.mk_done[-1]))
            return
        src = self.mk_jobs.pop(0)
        total = len(self.mk_done) + len(self.mk_fail) + len(self.mk_jobs) + 1
        self.p_title.setText(f"캐러셀을 만들고 있어요 ({len(self.mk_done) + len(self.mk_fail) + 1}/{total}편)")
        self.busy = True
        self.bar.setValue(0)
        self.p_msg.setText("시작하는 중…")
        self.t0 = self.last = time.time()
        self.timer.start(1000)
        self.on_progress(0, 0, "시작하는 중…")
        self.stack.setCurrentWidget(self.run_pg)
        self.th = QThread()
        a = self.auto_cfg()
        style = dict(self.style_cfg(), min_views=a["min_views"], months=a["months"], max_len=a["max_len"], exclude=a["exclude"])
        self.wk = Worker(src, self.s["account"], style)
        self.wk.moveToThread(self.th)
        self.th.started.connect(self.wk.run)
        self.wk.progress.connect(self.on_progress)
        self.wk.finished.connect(self.on_done)
        self.wk.failed.connect(self.on_fail)
        self.wk.finished.connect(self.th.quit)
        self.wk.failed.connect(self.th.quit)
        self.th.start()

    def tick(self):
        e = int(time.time() - self.t0)
        quiet = int(time.time() - self.last)
        extra = f"  ·  이 작업 {quiet}초째 진행 중" if quiet >= 10 else ""
        self.p_clock.setText(f"⏱ 지난 시간 {e // 60}분 {e % 60:02d}초{extra}")

    def on_progress(self, step, pct, msg):
        self.last = time.time()
        self.bar.setValue(pct)
        self.p_msg.setText(msg)
        for i, l in enumerate(self.step_labels):
            name = pipeline.STEPS[i]
            if i < step:
                l.setText(f"✔  {i + 1}단계 · {name}  — 끝")
                l.setStyleSheet(f"font-size:24px;color:{G};font-weight:700;background:white;")
            elif i == step:
                l.setText(f"▶  {i + 1}단계 · {name}  — 지금 하는 중")
                l.setStyleSheet("font-size:24px;color:#111827;font-weight:900;background:white;")
            else:
                l.setText(f"○  {i + 1}단계 · {name}")
                l.setStyleSheet("font-size:24px;color:#6B7280;background:white;")

    def on_fail(self, msg):
        self.mk_fail.append(msg)
        self.log_event("만들기 실패: " + msg)
        if self.mk_jobs or self.mk_after:
            return QTimer.singleShot(500, self.next_job)
        self.busy = False
        self.timer.stop()
        QMessageBox.warning(self, "만들지 못했어요", "만들다가 멈췄어요.\n\n이유: " + msg)
        self.go(self.make)

    def on_done(self, folder):
        self.mk_done.append(folder)
        self.log_event("만들기 완료: " + Path(folder).name)
        self.on_progress(len(pipeline.STEPS), 100, "다 만들었어요!")
        QTimer.singleShot(500, self.next_job)

    def log_event(self, msg):
        LOG = pipeline.DATA / "기록.txt"
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")

    # ---------- 결과 ----------
    def build_result(self):
        self.r_banner = label("", "h2")
        self.r_banner.setStyleSheet(f"background:#DCFCE7;border:3px solid {G};border-radius:18px;padding:20px;color:#14532D;font-size:28px;font-weight:900;")
        self.r_title = label("", "h1")
        self.r_grid = QGridLayout()
        self.r_grid.setSpacing(14)
        btns = QHBoxLayout()
        b1 = QPushButton("폴더 열기")
        b1.setObjectName("big")
        b1.clicked.connect(lambda: open_folder(self.r_folder))
        b2 = QPushButton("새로 만들기")
        b2.clicked.connect(lambda: (self.link.clear(), self.nav_to("make")))
        b3 = QPushButton("✏️ 표지 고치기")
        b3.clicked.connect(lambda: self.edit_cover(self.r_folder))
        self.up_btn = QPushButton("📤 인스타에 올리기")
        self.up_btn.setObjectName("big")
        self.up_btn.clicked.connect(self.upload_now)
        btns.addWidget(self.up_btn, 2)
        btns.addWidget(b1, 2)
        btns.addWidget(b3, 1)
        btns.addWidget(b2, 1)
        self.up_msg = label("", "sub")
        return page(self.r_banner, self.r_title, self.r_grid, btns, self.up_msg)

    def edit_cover(self, folder: Path):
        """표지 고치기 — 표지 글(줄마다)과 사진을 바꿔 첫 장만 다시 그린다."""
        try:
            info = pipeline.cover_info(folder)
        except (OSError, KeyError, ValueError) as exc:
            QMessageBox.warning(self, "표지 고치기", "이 캐러셀은 표지 정보를 읽을 수 없어요: " + str(exc))
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("✏️ 표지 고치기 (글 · 사진)")
        dlg.resize(980, 760)
        v = QHBoxLayout(dlg)
        shot = QLabel()
        shot.setFixedSize(400, 500)
        cover_f = next(iter(sorted(folder.glob("01_*.jpg"))), None)

        def show(path):
            shot.setPixmap(QPixmap(str(path)).scaled(400, 500, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        if cover_f:
            show(cover_f)
        v.addWidget(shot)
        col = QVBoxLayout()
        text = QPlainTextEdit("\n".join(info["title_lines"]))
        text.setFixedHeight(130)
        col.addWidget(label("표지 글 (엔터로 줄을 나눠요 · 마지막 줄이 강조색)", "h3"))
        col.addWidget(text)
        state = {"photo": info["photo"]}
        pics = QGridLayout()
        pics.setSpacing(6)
        for i, ph in enumerate(info["photos"][:12]):
            b = QPushButton()
            b.setFixedSize(120, 68)
            b.setIcon(QIcon(ph))
            b.setIconSize(QSize(116, 64))
            b.setCheckable(True)
            b.setChecked(ph == info["photo"])
            b.clicked.connect(lambda _=False, x=ph: state.update(photo=x))
            pics.addWidget(b, i // 4, i % 4)
        col.addWidget(label("표지 사진 바꾸기 (이 캐러셀에 쓴 사진 중에서)", "h3"))
        col.addLayout(pics)
        mine = QPushButton("내 사진 고르기 (JPG·PNG·WEBP)")
        mine.clicked.connect(lambda: state.update(photo=QFileDialog.getOpenFileName(dlg, "사진", "", "그림 (*.jpg *.jpeg *.png *.webp)")[0] or state["photo"]))
        col.addWidget(mine)
        msg = label("", "small")
        col.addWidget(msg)
        row = QHBoxLayout()
        apply = QPushButton("미리 보고 저장")
        apply.setObjectName("big")
        close = QPushButton("닫기")
        close.clicked.connect(dlg.accept)
        row.addWidget(apply, 2)
        row.addWidget(close, 1)
        col.addStretch(1)
        col.addLayout(row)
        v.addLayout(col, 1)

        def do():
            lines = [l for l in text.toPlainText().splitlines() if l.strip()]
            try:
                out = pipeline.redraw_cover(folder, lines, lines[-1] if lines else "", state["photo"])
            except (ValueError, render.LayoutError, OSError) as exc:
                msg.setText("❌ " + str(exc))
                return
            show(out)
            msg.setText("✅ 표지를 고쳐 저장했어요. 본문 장은 그대로예요.")
            if self.stack.currentWidget() is self.result:
                self.show_result(folder)
        apply.clicked.connect(do)
        dlg.exec()

    def upload_now(self):
        if getattr(self, "up_thread", None):
            return
        if not self.s.get("ig_token"):
            QMessageBox.information(self, "인스타 연결", "설정 화면의 «인스타 자동 올리기»에 연결 열쇠(토큰)를 먼저 넣어 주세요.\n"
                                    "받는 방법은 «인스타_자동업로드_안내.md»에 적어 두었어요.")
            return
        self.up_btn.setEnabled(False)
        self.up_msg.setText("인스타에 올리는 중…")
        self.up_thread = QThread()
        self.up_worker = UploadWorker(self.r_folder, self.s["ig_token"])
        self.up_worker.moveToThread(self.up_thread)
        self.up_thread.started.connect(self.up_worker.run)
        self.up_worker.log.connect(self.up_msg.setText)
        self.up_worker.done.connect(self.upload_done)
        self.up_thread.start()

    def upload_done(self, link, err):
        self.up_thread.quit()
        self.up_thread.wait()
        self.up_thread = None
        if err:
            self.up_btn.setEnabled(True)
            self.up_msg.setText("❌ 못 올렸어요: " + err)
            return
        self.up_btn.setText("✅ 인스타에 올렸어요")
        self.up_msg.setText("올린 게시물: " + link)

    def show_result(self, folder: Path):
        self.r_folder = folder
        files = sorted(folder.glob("[0-9][0-9]_*.jpg"))
        self.r_banner.setText(f"✔  다 만들었어요! {len(files)}장 모두 검사 통과")
        meta = json.loads((folder / "검사결과.json").read_text("utf-8"))
        self.r_title.setText(" ".join(meta["script"]["title_lines"]))
        while self.r_grid.count():
            w = self.r_grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        for i, f in enumerate(files):
            box = QVBoxLayout()
            img = QLabel()
            img.setPixmap(QPixmap(str(f)).scaledToWidth(216, Qt.SmoothTransformation))
            cap = label("썸네일" if i == 0 else f"{i + 1}장")
            cap.setAlignment(Qt.AlignCenter)
            w = QWidget()
            w.setLayout(box)
            box.addWidget(img)
            box.addWidget(cap)
            self.r_grid.addWidget(w, i // 5, i % 5)
        posted = (folder / "인스타_업로드.json").is_file()
        self.up_btn.setEnabled(not posted)
        self.up_btn.setText("✅ 인스타에 올렸어요" if posted else "📤 인스타에 올리기")
        self.up_msg.setText("")
        self.stack.setCurrentWidget(self.result)
        if not posted and self.s.get("ig_auto") and self.s.get("ig_token"):
            self.upload_now()

    # ---------- 설정 ----------
    def build_settings(self):
        self.set_acc = QLineEdit(self.s["account"])
        self.set_topic = QLineEdit(self.s["topic"])
        self.set_token = QLineEdit(self.s.get("ig_token", ""))
        self.set_token.setEchoMode(QLineEdit.Password)
        self.set_token.setPlaceholderText("인스타 연결 열쇠(토큰)를 붙여 넣으세요 (IGAA… 로 시작)")
        self.set_auto = QCheckBox("캐러셀이 다 만들어지면 인스타에 바로 자동으로 올리기")
        self.set_auto.setChecked(bool(self.s.get("ig_auto")))
        self.ig_state = label("", "sub")
        ig_check = QPushButton("연결 확인하기")
        ig_check.clicked.connect(self.check_ig)
        save = QPushButton("저장하기")
        save.setObjectName("big")

        def do():
            self.s.update(account=self.set_acc.text().strip(), topic=self.set_topic.text().strip(),
                          ig_token=self.set_token.text().strip(), ig_auto=self.set_auto.isChecked())
            save_settings(self.s)
            self.account.setText(self.s["account"])
            self.rec_cache = {}
            QMessageBox.information(self, "저장", "저장했어요.")
        save.clicked.connect(do)

        self.ai_state = label("확인 중…", "sub")
        self.kit_state = label("확인 중…", "sub")
        login = QPushButton("클로드 로그인하기")
        login.clicked.connect(self.claude_login)
        check = QPushButton("다시 확인하기")
        check.clicked.connect(self.check_links)
        row = QHBoxLayout()
        row.addWidget(login)
        row.addWidget(check)
        row_w = QWidget()
        row_w.setLayout(row)
        links = card(label("연결 상태", "h2"),
                     label("클로드 (글쓰기·검사를 맡아요)", "sub"), self.ai_state,
                     label("볼케이노킷 (유튜브 찾기·자막을 맡아요)", "sub"), self.kit_state, row_w)
        QTimer.singleShot(300, self.check_links)
        return page(label("설정", "h1"), links,
                    card(label("내 계정 이름 (캐러셀 왼쪽 위 이름표에 들어가요)", "h2"), self.set_acc,
                         label("내 계정 주제 (추천 소재를 찾을 때 써요)", "h2"), self.set_topic),
                    card(label("📤 인스타 자동 올리기 (아이폰·안드로이드 모두 · 폰 필요 없음)", "h2"),
                         label("인스타 공식 API로 이 컴퓨터에서 바로 올려요. 프로페셔널 계정(비즈니스·크리에이터)만 돼요.\n"
                               "열쇠(토큰) 받는 방법은 프로그램 폴더의 «인스타_자동업로드_안내.md»를 보세요.", "sub"),
                         self.set_token, self.set_auto, ig_check, self.ig_state), save)

    def check_ig(self):
        self.ig_state.setText("확인 중…")
        QApplication.processEvents()
        try:
            me = instagram.whoami(self.set_token.text())
            self.ig_state.setText(f"✅ 연결됐어요: @{me.get('username')}  («저장하기»도 눌러 주세요)")
            self.ig_state.setStyleSheet(f"color:{G};font-weight:700;")
        except instagram.UploadError as exc:
            self.ig_state.setText("❌ " + str(exc))
            self.ig_state.setStyleSheet("color:#DC2626;font-weight:700;")

    def check_links(self):
        for lab in (self.ai_state, self.kit_state):
            lab.setText("확인 중…")
            lab.setStyleSheet("")
        QApplication.processEvents()
        for lab, (ok, msg) in ((self.ai_state, ai.status()), (self.kit_state, kit.ready())):
            lab.setText(("✅ " if ok else "❌ ") + msg)
            lab.setStyleSheet(f"color:{G if ok else '#DC2626'};font-weight:700;")

    def claude_login(self):
        try:
            ai.open_login()
        except ai.AIError as exc:
            QMessageBox.warning(self, "클로드", str(exc) + "\nhttps://claude.com/claude-code 에서 설치해 주세요.")
            return
        QMessageBox.information(self, "클로드 로그인", "새로 열린 창에서 로그인을 마친 뒤 «다시 확인하기»를 누르세요.")

    # ---------- 폰 연결 ----------
    def build_phone(self):
        self.adb_state = label("", "sub")
        self.dev_list = label("", "sub")
        inst = QPushButton("연결 도구 설치")
        inst.clicked.connect(self.install_adb)
        ref = QPushButton("다시 찾기")
        ref.clicked.connect(self.refresh_phones)
        row = QHBoxLayout()
        row.addWidget(inst)
        row.addWidget(ref)
        row_w = QWidget()
        row_w.setLayout(row)
        guide = label("1. «설정 → 개발자 옵션»에서 «USB 디버깅»을 켜세요.\n"
                      "2. USB 케이블로 PC에 꽂고, 폰에 뜨는 «USB 디버깅 허용»에서 «항상 허용»을 누르세요.\n"
                      "3. 아래 «다시 찾기»를 누르세요.", "sub")
        self.qr_img = QLabel()
        self.qr_img.setAlignment(Qt.AlignCenter)
        self.qr_img.setStyleSheet("background:white;")
        self.qr_msg = label("", "sub")
        qr_btn = QPushButton("🔄 QR 새로 만들기 (그림이 안 보이거나 3분이 지났을 때)")
        qr_btn.setObjectName("soft")
        qr_btn.clicked.connect(self.make_qr)
        wguide = label("케이블 없이 와이파이로 연결해요 (안드로이드 11 이상).\n"
                       "1. 폰과 이 컴퓨터를 같은 와이파이에 연결하세요.\n"
                       "2. «설정 → 개발자 옵션 → 무선 디버깅»을 켜고, 그 글자를 눌러 안으로 들어가세요.\n"
                       "3. «QR 코드로 기기 페어링»을 누르면 폰 카메라가 켜져요. 그 카메라로 아래에 있는 QR 그림을 찍으세요.\n"
                       "   (QR 그림은 이 프로그램이 이미 만들어 두었어요. 따로 만들 필요 없어요.)\n"
                       "4. 잠시 뒤 «연결됐어요»가 뜨면 끝이에요.", "sub")
        iphone = label("아이폰은 이 프로그램과 연결할 수 없어요.\n\n"
                       "• 아이폰에는 «개발자 옵션»·«USB 디버깅»·«무선 디버깅» 설정이 아예 없어요. 그래서 찾아도 안 보이는 게 정상이에요.\n"
                       "• 애플은 다른 프로그램이 아이폰 화면을 대신 누르고 넘기는 길을 막아 두었어요.\n"
                       "\n"
                       "그래서 쿠키작업을 하시려면 중고 안드로이드 폰 한 대를 쿠키작업 전용으로 쓰는 방법을 권해요. "
                       "인스타 계정은 아이폰과 안드로이드에 같이 로그인해 둘 수 있어요.\n"
                       "캐러셀 만들기(처음 화면 2번)는 폰 없이 이 컴퓨터에서 되니까 아이폰이어도 그대로 쓸 수 있어요.", "sub")
        dev_opt = label("먼저 한 번만: 폰 «설정 → 휴대전화 정보 → 소프트웨어 정보»에서 «빌드번호» 글자를 손가락으로 톡톡톡… 7번 연달아 누르세요 (숫자 7을 누르는 게 아니에요). "
                        "잠금 비밀번호를 물으면 넣어 주세요. «개발자 모드를 켰습니다»가 뜨면 «설정» 맨 아래에 «개발자 옵션»이 생겨요.", "sub")
        self.os_android = QWidget()
        self.os_android.setObjectName("plain")
        av = QVBoxLayout(self.os_android)
        av.setContentsMargins(0, 0, 0, 0)
        av.setSpacing(20)
        av.addWidget(card(label("① 개발자 옵션 켜기", "h2"), dev_opt))
        av.addWidget(card(label("② 📶 무선으로 연결 (QR) — 케이블 없이", "h2"), wguide, qr_btn, self.qr_img, self.qr_msg))
        av.addWidget(card(label("② 🔌 또는 USB 케이블로 연결", "h2"), guide))
        av.addWidget(card(label("연결 도구", "h2"), self.adb_state, label("연결된 폰", "h2"), self.dev_list, row_w))
        self.os_iphone = card(label("🍎 아이폰 연결", "h2"), iphone)
        self.os_btns = {}
        seg = QHBoxLayout()
        for key, text in (("android", "🤖 안드로이드"), ("iphone", "🍎 아이폰")):
            b = QPushButton(text)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, k=key: self.pick_os(k))
            self.os_btns[key] = b
            seg.addWidget(b)
        seg_w = QWidget()
        seg_w.setObjectName("plain")
        seg_w.setLayout(seg)
        self.pick_os("android")
        return page(label("폰 연결", "h1"), label("내 폰 종류를 먼저 고르세요.", "sub"), seg_w,
                    self.os_android, self.os_iphone)

    def pick_os(self, key):
        for k, b in self.os_btns.items():
            b.setChecked(k == key)
        self.os_android.setVisible(key == "android")
        self.os_iphone.setVisible(key == "iphone")
        if key == "android" and getattr(self, "phone_pg", None) is not None \
                and self.stack.currentWidget() is self.phone_pg:
            self.auto_qr()

    def auto_qr(self):
        """폰 연결 화면을 열면 QR 을 미리 만들어 둔다 (사용자는 찍기만 하면 됨)."""
        if getattr(self, "pair_worker", None):
            return
        if not phone.adb_path():
            self.qr_msg.setText("아래 «연결 도구 설치»를 먼저 누르면 여기에 QR 그림이 바로 나와요.")
            return
        self.make_qr()

    def make_qr(self):
        if not phone.adb_path():
            self.install_adb()
            if not phone.adb_path():
                return
        if getattr(self, "pair_worker", None):
            self.pair_worker.halt = True
            self.pair_thread.quit()
            self.pair_thread.wait()
        text, name, pw = phone.qr_payload()
        try:
            png = phone.qr_png(text, pipeline.DATA / "pair_qr.png")
        except ImportError:
            self.qr_msg.setText("QR 그리는 부품(qrcode)이 없어요. «업데이트» 버튼을 눌러 부품을 받아 주세요.")
            return
        self.qr_img.setPixmap(QPixmap(str(png)).scaledToWidth(320, Qt.SmoothTransformation))
        self.qr_msg.setText("폰의 «QR 코드로 기기 페어링» 화면으로 이 그림을 찍어 주세요. (3분 안에)")
        self.pair_thread = QThread()
        self.pair_worker = PairWorker(name, pw)
        self.pair_worker.moveToThread(self.pair_thread)
        self.pair_thread.started.connect(self.pair_worker.run)
        self.pair_worker.log.connect(self.qr_msg.setText)
        self.pair_worker.done.connect(self.pair_done)
        self.pair_thread.start()

    def pair_done(self, addr, err):
        self.pair_thread.quit()
        self.pair_thread.wait()
        self.pair_worker = None
        self.qr_img.clear()
        if err:
            self.qr_msg.setText("❌ " + err + "\n«QR 새로 만들기»를 누르면 새 그림이 나와요.")
            return
        self.qr_msg.setText(f"✅ 연결됐어요 ({addr}). 다음부터는 폰의 무선 디버깅만 켜 두면 «다시 찾기»로 이어져요.")
        self.refresh_phones()

    def open_phone(self):
        self.go(self.phone_pg)
        self.refresh_phones()
        if self.os_android.isVisible() and not self.phones:
            self.auto_qr()

    def refresh_phones(self):
        exe = phone.adb_path()
        self.adb_state.setText("✅ 설치됨" if exe else "❌ 아직 없어요. «연결 도구 설치»를 누르세요.")
        self.phones = []
        if exe:
            try:
                self.phones = phone.devices()
            except phone.PhoneError as exc:
                self.dev_list.setText("❌ " + str(exc))
                return
        ok = [d for d in self.phones if d.state == "device"]
        self.dev_list.setText("\n".join(("✅ " if d.state == "device" else "⚠️ ") + d.label for d in self.phones)
                              or "연결된 폰이 없어요.")
        if hasattr(self, "ck_list"):
            self.ck_render_phones()

    def install_adb(self):
        self.adb_state.setText("받는 중… (1분쯤 걸려요)")
        QApplication.processEvents()
        try:
            phone.install_adb()
        except phone.PhoneError as exc:
            QMessageBox.warning(self, "연결 도구", str(exc))
        self.refresh_phones()
        if phone.adb_path() and not self.phones and self.stack.currentWidget() is self.phone_pg:
            QTimer.singleShot(0, self.auto_qr)

    # ---------- 쿠키작업 (전자책 33쪽 화면 구성) ----------
    def ck_cfg(self) -> dict:
        c = self.s.setdefault("cookie", {})
        c.setdefault("phones", {})
        c.setdefault("mode", "random")
        c.setdefault("start", "09:00")
        c.setdefault("end", "23:00")
        c.setdefault("fixed", "10:00, 20:00")
        c.setdefault("per_day", [1, 2])
        c.setdefault("minutes", [10, 20])
        c.setdefault("keywords", self.s.get("topic", ""))
        return c

    def build_cookie(self):
        c = self.ck_cfg()
        # 왼쪽: 쿠키작업 할 폰 + 언제 돌릴까요?
        self.ck_list = QVBoxLayout()
        self.ck_list.setSpacing(10)
        list_w = self.ck_list_w = QWidget()
        list_w.setObjectName("plain")
        list_w.setLayout(self.ck_list)
        self.ck_mode_r = QPushButton("🎲 무작위 시간에")
        self.ck_mode_f = QPushButton("🕘 시각을 직접 정해서")
        for b in (self.ck_mode_r, self.ck_mode_f):
            b.setCheckable(True)
            b.setObjectName("seg")
        self.ck_mode_r.clicked.connect(lambda: self.ck_set_mode("random"))
        self.ck_mode_f.clicked.connect(lambda: self.ck_set_mode("fixed"))
        seg = QHBoxLayout()
        seg.addWidget(self.ck_mode_r)
        seg.addWidget(self.ck_mode_f)
        seg_w = QWidget()
        seg_w.setObjectName("plain")
        seg_w.setLayout(seg)
        self.ck_start = QLineEdit(c["start"])
        self.ck_end = QLineEdit(c["end"])
        self.ck_fixed = QLineEdit(c["fixed"])
        self.ck_cnt = QLineEdit(f"{c['per_day'][0]}~{c['per_day'][1]}")
        self.ck_len = QLineEdit(f"{c['minutes'][0]}~{c['minutes'][1]}")
        self.ck_kw = QLineEdit(c["keywords"])
        self.ck_kw.setPlaceholderText("예: 다이어트 요리, 다이어트식단, 닭가슴살요리")

        def pair(a_lab, a, b_lab, b):
            g = QGridLayout()
            g.addWidget(label(a_lab, "h3"), 0, 0)
            g.addWidget(label(b_lab, "h3"), 0, 1)
            g.addWidget(a, 1, 0)
            g.addWidget(b, 1, 1)
            w = QWidget()
            w.setObjectName("plain")
            w.setLayout(g)
            return w
        self.ck_rand_box = pair("하루 시작 시각", self.ck_start, "하루 끝 시각", self.ck_end)
        self.ck_fix_box = QWidget()
        self.ck_fix_box.setObjectName("plain")
        fb = QVBoxLayout(self.ck_fix_box)
        fb.setContentsMargins(0, 0, 0, 0)
        fb.addWidget(label("돌릴 시각 (쉼표로 구분 · 매번 앞뒤 10분 안에서 흔들어요)", "h3"))
        fb.addWidget(self.ck_fixed)
        save = QPushButton("저장")
        save.clicked.connect(self.ck_save)
        left = card(label("쿠키작업 할 폰", "h2"), list_w,
                    label("언제 돌릴까요?", "h2"), seg_w, self.ck_rand_box, self.ck_fix_box,
                    pair("하루 몇 번 (폰마다)", self.ck_cnt, "한 번에 몇 분", self.ck_len),
                    label("내 계정 주제·검색어 (2~5개, 쉼표로)", "h3"), self.ck_kw, save)

        # 오른쪽: 실행
        self.ck_pick = QComboBox()
        test = QPushButton("▶ 2분 시험")
        test.setObjectName("soft")
        test.clicked.connect(lambda: self.cookie_run(self.ck_pick.currentData(), 2, True))
        trow = QHBoxLayout()
        trow.addWidget(self.ck_pick, 1)
        trow.addWidget(test)
        trow_w = QWidget()
        trow_w.setObjectName("plain")
        trow_w.setLayout(trow)
        stop = QPushButton("■ 멈추기")
        stop.clicked.connect(self.cookie_stop)
        self.ck_auto = QPushButton()
        self.ck_auto.setObjectName("soft")
        self.ck_auto.clicked.connect(self.toggle_auto)
        self.ck_plan = label("", "sub")
        self.ck_log = QPlainTextEdit()
        self.ck_log.setReadOnly(True)
        self.ck_log.setObjectName("term")
        self.ck_log.setMinimumHeight(300)
        right = card(label("실행", "h2"), label("먼저 2분만 시험해 보세요", "h3"), trow_w, stop, self.ck_auto,
                     label("쿠키작업 시작 → 처음엔 시키면 바로 돌아요. 시작을 눌러 두면 매일 정한 횟수만큼 "
                           "시각을 바꿔 가며 돌려요. 폰을 쓰는 중이면 건너뛰고, 끝나면 앱을 닫고 화면을 꺼요.", "small"),
                     self.ck_plan, self.ck_log)
        cols = QHBoxLayout()
        cols.setSpacing(18)
        cols.addWidget(left, 1)
        cols.addWidget(right, 1)
        cols_w = QWidget()
        cols_w.setObjectName("plain")
        cols_w.setLayout(cols)

        self.ck_worker = None
        self.ck_queue: list = []
        self.ck_timer = QTimer(self)
        self.ck_timer.timeout.connect(self.cookie_tick)
        self.ck_timer.start(30000)
        self.ck_set_mode(c["mode"], save=False)
        self.update_auto()
        return page(label("쿠키작업", "h1"),
                    label("등록한 폰으로 하루 여러 번, 사람처럼 릴스를 보고 가끔 좋아요를 눌러요. "
                          "새 계정은 만든 뒤 2~3일은 게시물 없이 이것만 돌리세요.", "sub"),
                    label("⚠️ 인스타는 자동 조작을 금지해요. 계정이 제한될 수 있어요. "
                          "매일 자동은 이 프로그램이 켜져 있는 동안만 돌아가요.", "warn"),
                    cols_w)

    def ck_set_mode(self, mode, save=True):
        self.ck_mode_r.setChecked(mode == "random")
        self.ck_mode_f.setChecked(mode == "fixed")
        self.ck_rand_box.setVisible(mode == "random")
        self.ck_fix_box.setVisible(mode == "fixed")
        if save:
            self.ck_cfg()["mode"] = mode
            save_settings(self.s)
            self.ck_day = ""

    def ck_render_phones(self):
        c = self.ck_cfg()
        while self.ck_list.count():
            w = self.ck_list.takeAt(0).widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self.ck_pick.clear()
        ok = [d for d in getattr(self, "phones", []) if d.state == "device"]
        if not ok:
            self.ck_list.addWidget(label("연결된 폰이 없어요. 위 «폰 연결»에서 먼저 연결하세요.", "sub"))
        for n, d in enumerate(ok, 1):
            pc = c["phones"].setdefault(d.serial, {"name": f"폰{n}", "on": True, "account": "", "created": ""})
            self.ck_pick.addItem(pc["name"], d.serial)
            row = QFrame()
            row.setObjectName("prow")
            row.setMinimumHeight(150)
            g = QGridLayout(row)
            g.addWidget(label("📱", wrap=False), 0, 0, 2, 1)
            name = QLineEdit(pc["name"])
            name.setFixedWidth(150)
            g.addWidget(name, 0, 1)
            g.addWidget(label(f"{d.model} · {d.serial}" + ("" if d.has_ig else " · 인스타 앱 없음"), "small"), 1, 1)
            acc = QLineEdit(pc["account"])
            acc.setPlaceholderText("계정 @아이디")
            made = QLineEdit(pc["created"])
            made.setPlaceholderText("만든 날 예: 12-16")
            g.addWidget(acc, 0, 2)
            g.addWidget(made, 1, 2)
            tog = QCheckBox("쿠키작업")
            tog.setObjectName("toggle")
            tog.setChecked(pc["on"])
            g.addWidget(tog, 0, 3, 2, 1)
            days = self.ck_days(pc["created"])
            if days is not None:
                g.addWidget(label(f"만든 지 {days}일째 — " + ("아직 게시물은 올리지 마세요" if days <= 3 else "이제 올려도 돼요"),
                                  "small"), 2, 1, 1, 3)

            def keep(_=None, ser=d.serial, nm=name, ac=acc, md=made, tg=tog):
                c["phones"][ser].update(name=nm.text().strip() or ser, account=ac.text().strip(),
                                        created=md.text().strip(), on=tg.isChecked())
                save_settings(self.s)
                self.ck_day = ""
            for w in (name, acc, made):
                w.editingFinished.connect(keep)
            tog.toggled.connect(keep)
            self.ck_list.addWidget(row)
        self.ck_list_w.setMinimumHeight(max(60, len(ok) * 172))

    @staticmethod
    def ck_days(created: str):
        m = __import__("re").match(r"(?:(\d{4})-)?(\d{1,2})-(\d{1,2})$", created.strip())
        if not m:
            return None
        y = int(m.group(1) or time.strftime("%Y"))
        t = time.mktime((y, int(m.group(2)), int(m.group(3)), 0, 0, 0, 0, 0, -1))
        return int((time.time() - t) // 86400) + 1

    def ck_save(self):
        c = self.ck_cfg()

        def rng(txt, lo, hi):
            nums = [int(x) for x in __import__("re").findall(r"\d+", txt)][:2] or [lo]
            a, b = nums[0], nums[-1]
            return [max(lo, min(a, b)), min(hi, max(a, b))]

        def hm(txt):
            m = __import__("re").match(r"\s*(\d{1,2})(?::(\d{2}))?\s*$", txt)
            return f"{int(m.group(1)):02d}:{int(m.group(2) or 0):02d}" if m and int(m.group(1)) < 24 else None
        times = [hm(x) for x in self.ck_fixed.text().split(",") if x.strip()]
        if None in times or (hm(self.ck_start.text()) is None) or (hm(self.ck_end.text()) is None):
            QMessageBox.warning(self, "쿠키작업", "시각은 «10:00» 처럼 적어 주세요.")
            return
        c.update(start=hm(self.ck_start.text()), end=hm(self.ck_end.text()), fixed=", ".join(times),
                 per_day=rng(self.ck_cnt.text(), 1, 6), minutes=rng(self.ck_len.text(), 2, 60),
                 keywords=self.ck_kw.text().strip())
        save_settings(self.s)
        self.ck_cnt.setText(f"{c['per_day'][0]}~{c['per_day'][1]}")
        self.ck_len.setText(f"{c['minutes'][0]}~{c['minutes'][1]}")
        self.ck_day = ""
        self.ck_say("설정 저장")
        self.cookie_tick()

    def open_cookie(self):
        self.go(self.cookie_pg)
        self.refresh_phones()
        self.ck_render_phones()

    def ck_say(self, msg):
        self.ck_log.appendPlainText(time.strftime("%m-%d %H:%M:%S ") + msg)

    def ck_name(self, serial):
        return self.ck_cfg()["phones"].get(serial, {}).get("name", serial)

    def cookie_run(self, serial, minutes, force):
        if self.ck_worker:
            self.ck_say("이미 돌아가는 중이에요.")
            return
        if not serial:
            QMessageBox.information(self, "쿠키작업", "연결된 폰이 없어요. «폰 연결»을 먼저 해 주세요.")
            return
        self.ck_cur = serial
        self.ck_say(f"{self.ck_name(serial)} 시작 ({minutes:.0f}분)")
        self.ck_thread = QThread()
        self.ck_worker = CookieWorker(serial, self.ck_cfg()["keywords"], minutes, force)
        self.ck_worker.moveToThread(self.ck_thread)
        self.ck_thread.started.connect(self.ck_worker.run)
        self.ck_worker.log.connect(lambda m: self.ck_say(f"{self.ck_name(self.ck_cur)} {m}"))
        self.ck_worker.done.connect(self.cookie_done)
        self.ck_thread.start()

    def cookie_done(self, msg):
        self.ck_say(f"{self.ck_name(self.ck_cur)} {msg}")
        self.ck_thread.quit()
        self.ck_thread.wait()
        self.ck_worker = None

    def cookie_stop(self):
        if self.ck_worker:
            self.ck_worker.halt = True
            self.ck_say("멈추는 중…")

    def toggle_auto(self):
        self.s["cookie_auto"] = not self.s.get("cookie_auto")
        save_settings(self.s)
        self.ck_day = ""
        self.update_auto()
        self.ck_say("매일 자동 시작" if self.s["cookie_auto"] else "매일 자동 멈춤")
        self.cookie_tick()

    def update_auto(self):
        on = self.s.get("cookie_auto")
        self.ck_auto.setText("⏸ 매일 자동 멈추기" if on else "⚡ 지금 바로 시작 (매일 자동)")
        if not on:
            self.ck_plan.setText("매일 자동이 꺼져 있어요.")

    def cookie_tick(self):
        if not self.s.get("cookie_auto"):
            return
        c = self.ck_cfg()
        today = time.strftime("%Y-%m-%d")
        if getattr(self, "ck_day", "") != today:
            self.ck_day = today
            try:
                live = {d.serial for d in phone.devices() if d.state == "device" and d.has_ig}
            except phone.PhoneError:
                live = set()
            serials = [s for s, p in c["phones"].items() if p.get("on") and s in live]
            h = lambda t: int(t[:2]) + int(t[3:]) / 60  # noqa: E731
            fixed = [x.strip() for x in c["fixed"].split(",") if x.strip()] if c["mode"] == "fixed" else None
            now = time.time()
            lt = time.localtime(now)
            start = max(h(c["start"]), lt.tm_hour + lt.tm_min / 60 + 0.1)   # 오늘은 지금 이후로만 잡는다
            self.ck_queue = [x for x in phone.plan_day(serials, tuple(c["per_day"]), start, max(start, h(c["end"])),
                                                       tuple(c["minutes"]), fixed) if x[0] > now]
            self.ck_say("오늘 계획: " + (", ".join(f"{self.ck_name(s)} " + time.strftime("%H:%M", time.localtime(t))
                                                 + f"({m:.0f}분)" for t, s, m in self.ck_queue) or "남은 차례 없음"))
        nxt = self.ck_queue[0] if self.ck_queue else None
        self.ck_plan.setText(f"다음 차례: {self.ck_name(nxt[1])} " + time.strftime("%H:%M", time.localtime(nxt[0]))
                             if nxt else "오늘 차례는 끝났어요.")
        if nxt and time.time() >= nxt[0] and not self.ck_worker:
            self.ck_queue.pop(0)
            self.cookie_run(nxt[1], nxt[2], False)

    # ---------- 업데이트 ----------
    def run_update(self, apply, manual=False):
        if getattr(self, "upd_thread", None):
            return
        self.upd_manual = manual
        self.upd_btn.setEnabled(False)
        self.upd_btn.setText("⏳ 받는 중…" if apply else "⏳ 확인 중…")
        self.upd_thread = QThread()
        self.upd_worker = UpdWorker(apply)
        self.upd_worker.moveToThread(self.upd_thread)
        self.upd_thread.started.connect(self.upd_worker.run)
        self.upd_worker.done.connect(self.update_done)
        self.upd_thread.start()

    def do_update(self):
        if self.ck_worker or getattr(self, "busy", False):
            QMessageBox.information(self, "업데이트", "지금 돌아가는 작업이 끝난 뒤에 눌러 주세요.")
            return
        self.run_update(bool(getattr(self, "upd_new", 0)), manual=True)

    def update_done(self, n, ver, err):
        self.upd_thread.quit()
        self.upd_thread.wait()
        self.upd_thread = None
        self.upd_btn.setEnabled(True)
        ver_now = updater.version()
        if err:
            self.upd_btn.setText("⬇ 업데이트")
            self.upd_btn.setToolTip("업데이트 확인 실패: " + err)
            if self.upd_manual:
                QMessageBox.warning(self, "업데이트", "업데이트를 확인하지 못했어요.\n" + err)
            return
        if ver:
            QMessageBox.information(self, "업데이트", f"새 버전({ver})을 받았어요. 프로그램을 다시 켤게요.")
            updater.restart()
            QApplication.quit()
            return
        self.upd_new = n
        if n:
            self.upd_btn.setText(f"🔔 새 버전 받기 ({n})")
            self.upd_btn.setStyleSheet("QPushButton{background:#F59E0B;color:white;border:none;}")
        else:
            self.upd_btn.setText("✅ 최신 버전")
            self.upd_btn.setStyleSheet("")
            if self.upd_manual:
                QMessageBox.information(self, "업데이트", f"이미 최신 버전이에요.\n({ver_now})")
        self.upd_btn.setToolTip(f"지금 버전: {ver_now}")

def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)
    app.setFont(QFont(_UI_FONT, 12))
    w = Main()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
