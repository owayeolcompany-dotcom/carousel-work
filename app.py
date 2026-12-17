"""인스타 오토 스튜디오 (새 단순 화면) — 50~60대가 보기 편하게 큰 글씨·큰 버튼."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
                               QDialog, QFileDialog, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout,
                               QWidget)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from studio import ai, grid9, instagram, kit, phone, pipeline, recommend, updater  # noqa: E402
from studio.tips_page import TipsPage  # noqa: E402

SETTINGS = pipeline.DATA / "설정.json"
G = "#16A34A"
_UI_FONT = "Apple SD Gothic Neo" if sys.platform == "darwin" else "Malgun Gothic"

QSS = f"""
QWidget {{ background: #F4F5F7; color: #111827; font-family: '{_UI_FONT}', 'Malgun Gothic', 'Apple SD Gothic Neo', sans-serif; font-size: 21px; }}
QLabel#h1 {{ font-size: 34px; font-weight: 900; }}
QLabel#h2 {{ font-size: 26px; font-weight: 900; }}
QLabel#sub {{ color: #374151; font-size: 20px; }}
QLabel#h3 {{ font-size: 19px; font-weight: 800; color: #374151; }}
QLabel#small {{ font-size: 16px; color: #6B7280; }}
QLabel#warn {{ font-size: 18px; color: #B45309; font-weight: 700; }}
QFrame#prow {{ background: white; border: 2px solid #E5E7EB; border-radius: 16px; }}
QFrame#prow QLabel, QFrame#prow QCheckBox {{ background: white; }}
QFrame#prow QLineEdit {{ min-height: 34px; font-size: 18px; padding: 4px 10px; border-radius: 10px; }}
QWidget#plain {{ background: transparent; }}
QPushButton#seg {{ padding: 12px; font-size: 19px; }}
QPushButton#seg:checked {{ border: 3px solid {G}; background: #F0FDF4; color: {G}; }}
QPushButton#soft {{ background: #F0FDF4; border: 2px solid {G}; color: #15803D; }}
QCheckBox#toggle {{ background: white; font-size: 19px; font-weight: 800; spacing: 10px; }}
QCheckBox#toggle::indicator {{ width: 56px; height: 30px; border-radius: 15px; background: #D1D5DB; }}
QCheckBox#toggle::indicator:checked {{ background: {G}; }}
QComboBox {{ background: white; border: 2px solid #9CA3AF; border-radius: 14px; padding: 8px 16px; font-size: 21px; min-height: 52px; }}
QPlainTextEdit#term {{ background: #0F172A; color: #E2E8F0; border-radius: 14px; padding: 12px; font-family: Consolas, 'Malgun Gothic'; font-size: 16px; }}
QFrame#card {{ background: white; border: 2px solid #E5E7EB; border-radius: 20px; }}
QFrame#card QLabel {{ background: white; }}
QPushButton {{ background: white; border: 2px solid #9CA3AF; border-radius: 16px; padding: 18px; font-size: 22px; font-weight: 700; }}
QPushButton:hover {{ border-color: {G}; }}
QPushButton#big {{ background: {G}; color: white; border: none; font-size: 32px; font-weight: 900; padding: 26px; }}
QPushButton#big:disabled {{ background: #9CA3AF; }}
QPushButton#tile {{ text-align: left; padding: 20px; min-height: 120px; min-width: 200px; font-size: 22px; font-weight: 900; }}
QPushButton#pick {{ text-align: left; padding: 14px 20px; font-size: 21px; font-weight: 700; min-height: 84px; }}
QPushButton#pick:checked {{ border: 3px solid {G}; background: #F0FDF4; }}
QLineEdit {{ background: white; border: 2px solid #9CA3AF; border-radius: 14px; padding: 8px 16px; font-size: 22px; min-height: 52px; }}
QProgressBar {{ border: none; border-radius: 18px; background: #E5E7EB; height: 44px; text-align: center; font-size: 24px; font-weight: 900; }}
QProgressBar::chunk {{ background: {G}; border-radius: 18px; }}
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

    def __init__(self, url: str, account: str):
        super().__init__()
        self.url, self.account = url, account

    def run(self):
        try:
            out = pipeline.run(self.url, self.account, lambda p: self.progress.emit(p.step, p.percent, p.message))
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
    def __init__(self):
        super().__init__()
        self.setWindowTitle("인스타 오토 스튜디오")
        self.resize(1280, 900)
        self.s = load_settings()
        self.rec_page = 0
        self.stack = QStackedWidget()
        self.home = self.build_home()
        self.make = self.build_make()
        self.run_pg = self.build_progress()
        self.result = self.build_result()
        self.settings_pg = self.build_settings()
        self.phone_pg = self.build_phone()
        self.cookie_pg = self.build_cookie()
        self.tips_pg = TipsPage(lambda: self.s, self.save_tips_settings, self.start_from_tips)
        self.grid9_pg = self.build_grid9()
        for w in (self.home, self.make, self.run_pg, self.result, self.settings_pg, self.phone_pg, self.cookie_pg,
                  self.tips_pg, self.grid9_pg):
            self.stack.addWidget(w)
        root = QWidget()
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self.header())
        v.addWidget(self.stack)
        self.setCentralWidget(root)

    # ---------- 공통 머리 ----------
    def header(self) -> QWidget:
        h = QFrame()
        h.setObjectName("hdr")
        h.setStyleSheet("QFrame#hdr{background:white;border-bottom:2px solid #E5E7EB;} QLabel{background:white;border:none;}")
        l = QHBoxLayout(h)
        l.setContentsMargins(32, 14, 32, 14)
        logo = label("인", wrap=False)
        logo.setFixedSize(48, 48)
        logo.setAlignment(Qt.AlignCenter)
        logo.setStyleSheet(f"background:{G};color:white;border-radius:12px;font-size:24px;font-weight:900;")
        l.addWidget(logo)
        t = label("인스타 오토 스튜디오", wrap=False)
        t.setStyleSheet("font-size:28px;font-weight:900;")
        l.addWidget(t)
        l.addStretch(1)
        self.upd_btn = QPushButton("⬇ 업데이트")
        self.upd_btn.setObjectName("soft")
        self.upd_btn.clicked.connect(self.do_update)
        l.addWidget(self.upd_btn)
        QTimer.singleShot(1500, lambda: self.run_update(False))
        for text, fn in (("처음 화면", lambda: self.go(self.home)), ("폰 연결", self.open_phone),
                         ("설정", lambda: self.go(self.settings_pg))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            l.addWidget(b)
        return h

    def go(self, w):
        if self.stack.currentWidget() is self.run_pg and getattr(self, "busy", False):
            QMessageBox.information(self, "만드는 중", "지금 만드는 중이에요. 끝날 때까지 기다려 주세요.")
            return
        self.stack.setCurrentWidget(w)

    # ---------- 처음 화면 ----------
    def build_home(self):
        grid = QGridLayout()
        grid.setSpacing(18)
        tiles = [("1", "쿠키작업", self.open_cookie),
                 ("2", "캐러셀 만들기", lambda: self.go(self.make)),
                 ("3", "계정 결 잡기", lambda: self.go(self.settings_pg)),
                 ("4", "꿀팁 정보 캐러셀", self.open_tips),
                 ("5", "요즘 화제 이슈", self.open_issue),
                 ("6", "인스타 자동 올리기", lambda: self.go(self.settings_pg)),
                 ("7", "소재 폭 넓히기", self.open_widen),
                 ("8", "매일 자동으로", self.open_cookie),
                 ("9", "9칸 카드뉴스", lambda: self.go(self.grid9_pg))]
        for i, (no, name, fn) in enumerate(tiles):
            b = QPushButton(f"{no}.  {name}\n▶ 지금 사용 가능")
            b.setObjectName("tile")
            b.setStyleSheet(f"QPushButton{{border:3px solid {G};background:#F0FDF4;}}")
            b.clicked.connect(lambda _=False, f=fn: f())
            grid.addWidget(b, i // 4, i % 4)
        return page(label("무엇을 할까요?", "h1"), label("하고 싶은 일을 크게 한 번 누르세요.", "sub"), grid)

    # ---------- 만들기 ----------
    def build_make(self):
        self.rec_box = QVBoxLayout()
        self.rec_box.setSpacing(10)
        self.rec_cache: dict[str, list] = {}
        self.rec_page = 0
        self.rec_key = "yt"
        self.rec_title = label("오늘의 추천 소재", "h2")
        self.rec_msg = label("탭을 고르면 그 분야에서 요즘 잘 터진 소재를 찾아 드려요.", "sub")
        self.rec_tabs_grid = QGridLayout()
        self.rec_tabs_grid.setSpacing(8)
        self.rec_tab_btns = {}
        self.build_rec_tabs()
        tabs_w = QWidget()
        tabs_w.setObjectName("plain")
        tabs_w.setLayout(self.rec_tabs_grid)
        top = QHBoxLayout()
        top.addWidget(self.rec_title)
        top.addStretch(1)
        edit_btn = QPushButton("✏ 소재 고치기·추가")
        edit_btn.setObjectName("soft")
        edit_btn.clicked.connect(self.edit_rec_tabs)
        top.addWidget(edit_btn)
        self.rec_btn = QPushButton("↻ 추천 받기")
        self.rec_btn.clicked.connect(self.load_recs)
        top.addWidget(self.rec_btn)
        rec_card = card(top, tabs_w, self.rec_msg, self.rec_box)
        self.link = QLineEdit()
        self.link.setPlaceholderText("여기에 유튜브 링크를 붙여 넣으세요")
        self.account = QLineEdit(self.s["account"])
        link_card = card(label("직접 고른 유튜브 링크 (추천을 누르면 자동으로 채워져요)", "h2"), self.link,
                         label("내 계정 이름", "h2"), self.account)
        self.start = QPushButton("▶  캐러셀 만들기 시작")
        self.start.setObjectName("big")
        self.start.clicked.connect(self.begin)
        self.pick_tab("yt", fetch=False)
        return page(label("캐러셀 만들기", "h1"),
                    label("조회수 높은 뉴스 영상의 내용으로 새 캐러셀(썸네일 포함 5~10장, 내용에 맞게)을 만들어요.", "sub"),
                    rec_card, link_card, self.start,
                    label("버튼을 누르면 끝날 때까지 기다리기만 하면 됩니다 (보통 15~30분).", "sub"))

    def rec_fn(self, key):
        topic = self.s.get("topic", "")
        if key == "yt":
            return lambda: recommend.recommend(topic)
        if key.startswith("yt:"):
            return lambda q=key[3:]: recommend.recommend(q, by_views=False)
        name = key[3:]
        words = dict(self.rec_tabs()).get(name) or [w.strip() for w in topic.split(",") if w.strip()] or [topic]
        return lambda: recommend.insta_hot(words)

    def rec_tabs(self) -> list:
        """추천 소재 탭 목록 [(이름, [검색어…])]. 사용자가 고친 게 있으면 그것을 쓴다."""
        saved = self.s.get("rec_tabs")
        if saved:
            return [(n, list(w)) for n, w in saved]
        return [(n, list(w)) for n, w in recommend.INSTA_TABS]

    def build_rec_tabs(self):
        for b in self.rec_tab_btns.values():
            self.rec_tabs_grid.removeWidget(b)
            b.setParent(None)
            b.deleteLater()
        self.rec_tab_btns = {}
        items = [("yt", "📺 유튜브 인기 뉴스"), ("ig:내주제", "🔥 인스타 · 내 주제")] + \
                [(f"ig:{n}", f"🔥 {n}") for n, _ in self.rec_tabs()]
        for i, (key, text) in enumerate(items):
            b = QPushButton(text)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, k=key: self.pick_tab(k))
            self.rec_tab_btns[key] = b
            self.rec_tabs_grid.addWidget(b, i // 4, i % 4)

    def edit_rec_tabs(self):
        """추천 소재를 직접 고치거나 새로 넣는 창. 한 줄에 «이름: 검색어1, 검색어2»."""
        dlg = QDialog(self)
        dlg.setWindowTitle("오늘의 추천 소재 고치기")
        dlg.resize(720, 560)
        v = QVBoxLayout(dlg)
        v.addWidget(label("한 줄에 소재 하나씩 적어 주세요.", "h2"))
        v.addWidget(label("모양:  소재 이름: 찾을 말1, 찾을 말2\n예)  다이어트: 다이어트꿀팁, 살빼기\n"
                          "줄을 지우면 그 소재가 빠지고, 새 줄을 쓰면 새 소재가 생겨요.", "sub"))
        ed = QPlainTextEdit("\n".join(f"{n}: {', '.join(w)}" for n, w in self.rec_tabs()))
        ed.setStyleSheet("font-size:18px;")
        v.addWidget(ed, 1)
        row = QHBoxLayout()
        reset = QPushButton("처음 소재로 되돌리기")
        reset.setObjectName("soft")
        reset.clicked.connect(lambda: ed.setPlainText(
            "\n".join(f"{n}: {', '.join(w)}" for n, w in recommend.INSTA_TABS)))
        cancel = QPushButton("닫기")
        cancel.clicked.connect(dlg.reject)
        ok = QPushButton("저장")
        ok.setObjectName("big")
        ok.clicked.connect(dlg.accept)
        row.addWidget(reset)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(ok)
        v.addLayout(row)
        if dlg.exec() != QDialog.Accepted:
            return
        tabs = parse_rec_tabs(ed.toPlainText())
        if not tabs:
            QMessageBox.information(self, "소재", "소재가 하나도 없어요. 한 줄 이상 적어 주세요.")
            return
        self.s["rec_tabs"] = tabs
        save_settings(self.s)
        self.rec_cache = {k: v for k, v in self.rec_cache.items() if not k.startswith("ig:")}
        self.build_rec_tabs()
        self.pick_tab(self.rec_key if self.rec_key in self.rec_tab_btns else "yt", fetch=False)
        self.rec_msg.setText(f"추천 소재 {len(tabs)}개를 저장했어요. 탭을 누르면 그 소재로 찾아 드려요.")

    # ---------- 9번: 9칸 카드뉴스 (한 장) ----------
    def build_grid9(self):
        self.g9_ref = QLabel()
        self.g9_ref.setAlignment(Qt.AlignCenter)
        self.g9_ref_txt = label("", "sub")
        pick = QPushButton("🖼 레퍼런스 그림 고르기")
        pick.clicked.connect(self.g9_pick_ref)
        clear = QPushButton("레퍼런스 빼기")
        clear.setObjectName("soft")
        clear.clicked.connect(lambda: self.g9_set_ref(""))
        row = QHBoxLayout()
        row.addWidget(pick, 2)
        row.addWidget(clear, 1)
        self.g9_kind = QComboBox()
        for k, lay in grid9.LAYOUTS.items():
            self.g9_kind.addItem(lay["name"] + "  " + grid9.DESCS[k], k)
        self.g9_kind.setCurrentIndex(max(0, self.g9_kind.findData(self.s.get("grid9_kind", "grid9"))))
        self.g9_kind.currentIndexChanged.connect(self.g9_kind_changed)
        self.g9_topic = QLineEdit()
        self.g9_topic.setPlaceholderText("예) 나이 들수록 진짜 귀해지는 사람들")
        self.g9_sug_btn = QPushButton("💡 주제 추천 받기")
        self.g9_sug_btn.clicked.connect(self.g9_suggest)
        self.g9_sug_box = QGridLayout()
        self.g9_sug_box.setSpacing(8)
        sug_w = QWidget()
        sug_w.setObjectName("plain")
        sug_w.setLayout(self.g9_sug_box)
        self.g9_go = QPushButton()
        self.g9_go.setObjectName("big")
        self.g9_go.clicked.connect(self.g9_make)
        self.g9_msg = label("", "sub")
        self.g9_out = QLabel()
        self.g9_out.setAlignment(Qt.AlignCenter)
        self.g9_open = QPushButton("폴더 열기")
        self.g9_open.clicked.connect(lambda: open_folder(self.g9_folder))
        self.g9_open.hide()
        self.g9_set_ref(self.s.get("grid9_ref", ""))
        self.g9_kind_changed()
        return page(label("9칸 카드뉴스", "h1"),
                    label("한 장 안에 칸마다 짧은 말 + 같은 캐릭터 그림. 그림은 클로드가 그려요.", "sub"),
                    card(label("모양", "h2"),
                         label("9칸(3×3 번호) · 2×4 공감 체크리스트(몇 개 해당?) · 3×2 번호 고르기(몇 번 골라?) 중에서 고르세요.", "sub"),
                         self.g9_kind),
                    card(label("① 레퍼런스 그림 (선택)", "h2"),
                         label("따라 하고 싶은 카드뉴스 그림을 고르면 그 그림체·색을 맞춰 만들어요. 안 고르면 기본 웹툰 그림체예요.", "sub"),
                         row, self.g9_ref_txt, self.g9_ref),
                    card(label("② 주제", "h2"), label("직접 쓰거나, 추천을 받아 하나를 누르세요.", "sub"),
                         self.g9_topic, self.g9_sug_btn, sug_w),
                    self.g9_go, self.g9_msg, self.g9_out, self.g9_open)

    def g9_kind_changed(self, *_):
        k = self.g9_kind.currentData()
        self.s["grid9_kind"] = k
        save_settings(self.s)
        self.g9_go.setText("▶  " + grid9.LAYOUTS[k]["name"] + " 만들기")
        self.g9_topic.setPlaceholderText({"grid9": "예) 나이 들수록 진짜 귀해지는 사람들", "check8": "예) 집순이 공감되면 몇 개?",
                                          "pick6": "예) 무인도에 딱 하나 가져간다면?"}[k])

    def g9_set_ref(self, path):
        self.s["grid9_ref"] = path
        save_settings(self.s)
        if path and Path(path).is_file():
            self.g9_ref.setPixmap(QPixmap(path).scaledToHeight(240, Qt.SmoothTransformation))
            self.g9_ref_txt.setText("고른 그림: " + Path(path).name)
        else:
            self.g9_ref.clear()
            self.g9_ref_txt.setText("고른 레퍼런스 없음 (기본 그림체)")

    def g9_pick_ref(self):
        f, _ = QFileDialog.getOpenFileName(self, "레퍼런스 그림 고르기", str(Path.home() / "Desktop"),
                                           "그림 (*.png *.jpg *.jpeg *.webp)")
        if f:
            self.g9_set_ref(f)

    def g9_run(self, fn, done):
        if getattr(self, "g9_thread", None):
            return
        self.g9_thread = QThread()
        self.g9_worker = FnWorker(fn)
        self.g9_worker.moveToThread(self.g9_thread)
        self.g9_thread.started.connect(self.g9_worker.run)
        self.g9_worker.log.connect(self.g9_msg.setText)

        def fin(res, err):
            self.g9_thread.quit()
            self.g9_thread.wait()
            self.g9_thread = None
            done(res, err)
        self.g9_worker.done.connect(fin)
        self.g9_thread.start()

    def g9_suggest(self):
        self.g9_sug_btn.setEnabled(False)
        self.g9_msg.setText("주제 추천을 받는 중… (20~40초)")
        topic = self.s.get("topic", "")

        def done(rows, err):
            self.g9_sug_btn.setEnabled(True)
            while self.g9_sug_box.count():
                w = self.g9_sug_box.takeAt(0).widget()
                if w:
                    w.deleteLater()
            if err or not rows:
                self.g9_msg.setText("추천을 못 받았어요: " + (err or "결과 없음"))
                return
            self.g9_msg.setText("마음에 드는 주제를 누르면 위 칸에 들어가요. 고친 뒤 만들어도 돼요.")
            for i, t in enumerate(rows):
                b = QPushButton(t)
                b.setObjectName("seg")
                b.clicked.connect(lambda _=False, t=t: self.g9_topic.setText(t))
                self.g9_sug_box.addWidget(b, i // 2, i % 2)
        kind = self.g9_kind.currentData()
        self.g9_run(lambda say: grid9.suggest_topics(topic, kind), done)

    def g9_make(self):
        topic = self.g9_topic.text().strip()
        if not topic:
            QMessageBox.information(self, "주제", "주제를 쓰거나 «주제 추천 받기»에서 하나를 골라 주세요.")
            return
        ref = self.s.get("grid9_ref") or ""
        ref_p = Path(ref) if ref else None
        acc, acc_topic = self.s.get("account", ""), self.s.get("topic", "")
        kind = self.g9_kind.currentData()
        self.g9_go.setEnabled(False)
        self.g9_open.hide()
        self.g9_out.clear()

        def done(out, err):
            self.g9_go.setEnabled(True)
            if err:
                self.g9_msg.setText("❌ 못 만들었어요: " + err)
                return
            self.g9_folder = Path(out).parent
            self.g9_msg.setText("✅ 다 만들었어요!  " + str(out))
            self.g9_out.setPixmap(QPixmap(str(out)).scaledToWidth(560, Qt.SmoothTransformation))
            self.g9_open.show()
        self.g9_run(lambda say: grid9.make(topic, acc, acc_topic, ref_p, say, kind), done)

    # ---------- 3~8번 메뉴 바로가기 ----------
    def open_tips(self):
        self.tips_pg.refresh_from_settings()
        self.go(self.tips_pg)

    def save_tips_settings(self, s):
        self.s = s
        save_settings(s)

    def start_from_tips(self, url, account, topic):
        self.link.setText(url)
        self.account.setText(account)
        self.begin()

    def open_issue(self):
        self.go(self.make)
        names = [n for n, _ in self.rec_tabs()]
        key = next((f"ig:{n}" for n in names if "이슈" in n), "yt")
        self.pick_tab(key)

    def open_widen(self):
        self.go(self.make)
        self.edit_rec_tabs()

    def pick_tab(self, key, fetch=True):
        for k, b in self.rec_tab_btns.items():
            b.setChecked(k == key)
        self.rec_key, self.rec_page = key, 0
        if key in self.rec_cache:
            return self.show_recs()
        self.clear_recs()
        if key == "yt":
            self.rec_msg.setText(f"«{self.s.get('topic', '')}» 주제의 인기 뉴스 영상을 찾아 드려요. «추천 받기»를 누르세요.")
        if fetch:
            self.fetch_recs(key)

    def fetch_recs(self, key):
        if getattr(self, "rec_busy", False):
            return
        self.rec_busy = True
        self.rec_btn.setEnabled(False)
        name = "유튜브 인기 뉴스" if key == "yt" else (f"«{key[3:]}» 관련 유튜브 뉴스" if key.startswith("yt:")
                                                      else f"인스타 «{key[3:]}» 요즘 터진 릴스")
        self.rec_msg.setText(f"{name}를 찾는 중이에요… (10~30초)")
        self.rt = QThread()
        self.rw = RecWorker(key, self.rec_fn(key))
        self.rw.moveToThread(self.rt)
        self.rt.started.connect(self.rw.run)
        self.rw.done.connect(self.got_recs)
        self.rw.done.connect(self.rt.quit)
        self.rt.start()

    def load_recs(self):
        rows = self.rec_cache.get(self.rec_key)
        if rows and self.rec_page * 4 + 4 < len(rows):
            self.rec_page += 1
            return self.show_recs()
        self.rec_cache.pop(self.rec_key, None)
        self.rec_page = 0
        self.fetch_recs(self.rec_key)

    def got_recs(self, key, rows, err):
        self.rec_busy = False
        self.rec_btn.setEnabled(True)
        if err:
            if key == self.rec_key:
                self.rec_msg.setText("추천을 못 받았어요: " + err)
            return
        self.rec_cache[key] = rows
        if key == self.rec_key:
            self.rec_page = 0
            self.show_recs()

    def clear_recs(self):
        while self.rec_box.count():
            w = self.rec_box.takeAt(0).widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def show_recs(self):
        self.clear_recs()
        rows = self.rec_cache.get(self.rec_key, [])
        chunk = rows[self.rec_page * 4:self.rec_page * 4 + 4]
        more = len(rows) > self.rec_page * 4 + 4
        self.rec_btn.setText("↻ 다른 소재 보기" if more else "↻ 새로 찾기")
        insta = self.rec_key.startswith("ig:")
        if not chunk:
            self.rec_msg.setText("추천할 새 소재가 없어요. 다른 탭을 눌러 보세요.")
        elif insta:
            self.rec_msg.setText("인스타에서 요즘 잘 터진 릴스예요. 하나를 누르면 같은 내용의 유튜브 뉴스를 찾아 드려요.")
        elif self.rec_key.startswith("yt:"):
            self.rec_msg.setText(f"«{self.rec_key[3:]}» 관련 유튜브 뉴스예요. 하나를 누르면 아래 링크에 들어가요.")
        else:
            self.rec_msg.setText("아직 안 쓴 소재만 골랐어요. 하나를 누르세요.")
        for i, r in enumerate(chunk, self.rec_page * 4 + 1):
            if insta:
                age = "" if r["age"] > 3000 else f" · {r['age']:.0f}일 전"
                sub = f"{r['channel']} · 조회수 {r['views']:,}회" + (f" · 좋아요 {r['likes']:,}" if r["likes"] else "") + age
            else:
                sub = f"{r['channel']} · 조회수 {r['views']:,}회"
            b = QPushButton(f"{i}.  {r['title'][:46]}\n     {sub}")
            b.setObjectName("pick")
            b.setCheckable(True)
            if insta:
                b.clicked.connect(lambda _=False, r=r: self.from_insta(r))
            else:
                b.clicked.connect(lambda _=False, b=b, u=r["url"]: self.choose(b, u))
            self.rec_box.addWidget(b)

    def from_insta(self, r):
        q = recommend.topic_words(r["title"]) or recommend.topic_words(r["text"])
        if not q:
            QMessageBox.information(self, "소재", "이 릴스에서 검색어를 뽑지 못했어요. 다른 걸 골라 주세요.")
            return
        key = "yt:" + q
        for b in self.rec_tab_btns.values():
            b.setChecked(False)
        self.rec_key, self.rec_page = key, 0
        self.clear_recs()
        if key in self.rec_cache:
            return self.show_recs()
        self.fetch_recs(key)

    def choose(self, btn, url):
        for i in range(self.rec_box.count()):
            w = self.rec_box.itemAt(i).widget()
            if w is not btn:
                w.setChecked(False)
        btn.setChecked(True)
        self.link.setText(url)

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

    def begin(self):
        url = self.link.text().strip()
        if not url:
            QMessageBox.information(self, "링크 필요", "추천 소재를 하나 누르거나 유튜브 링크를 넣어 주세요.")
            return
        self.s["account"] = self.account.text().strip() or self.s["account"]
        save_settings(self.s)
        self.busy = True
        self.bar.setValue(0)
        self.p_msg.setText("시작하는 중…")
        self.t0 = self.last = time.time()
        self.timer.start(1000)
        self.on_progress(0, 0, "시작하는 중…")
        self.stack.setCurrentWidget(self.run_pg)
        self.th = QThread()
        self.wk = Worker(url, self.s["account"])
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
        self.busy = False
        self.timer.stop()
        QMessageBox.warning(self, "만들지 못했어요", "만들다가 멈췄어요.\n\n이유: " + msg)
        self.stack.setCurrentWidget(self.make)

    def on_done(self, folder):
        self.busy = False
        self.timer.stop()
        self.on_progress(len(pipeline.STEPS), 100, "다 만들었어요!")
        self.show_result(Path(folder))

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
        b2.clicked.connect(lambda: (self.link.clear(), self.go(self.make)))
        self.up_btn = QPushButton("📤 인스타에 올리기")
        self.up_btn.setObjectName("big")
        self.up_btn.clicked.connect(self.upload_now)
        btns.addWidget(self.up_btn, 2)
        btns.addWidget(b1, 2)
        btns.addWidget(b2, 1)
        self.up_msg = label("", "sub")
        return page(self.r_banner, self.r_title, self.r_grid, btns, self.up_msg)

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
