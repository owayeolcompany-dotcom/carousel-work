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
from PySide6.QtWidgets import (QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
                               QMessageBox, QProgressBar, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout,
                               QWidget)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from studio import ai, kit, pipeline, recommend  # noqa: E402

SETTINGS = pipeline.DATA / "설정.json"
G = "#16A34A"
_UI_FONT = "Apple SD Gothic Neo" if sys.platform == "darwin" else "Malgun Gothic"

QSS = f"""
QWidget {{ background: #F4F5F7; color: #111827; font-family: '{_UI_FONT}', 'Malgun Gothic', 'Apple SD Gothic Neo', sans-serif; font-size: 21px; }}
QLabel#h1 {{ font-size: 34px; font-weight: 900; }}
QLabel#h2 {{ font-size: 26px; font-weight: 900; }}
QLabel#sub {{ color: #374151; font-size: 20px; }}
QFrame#card {{ background: white; border: 2px solid #E5E7EB; border-radius: 20px; }}
QFrame#card QLabel {{ background: white; }}
QPushButton {{ background: white; border: 2px solid #9CA3AF; border-radius: 16px; padding: 18px; font-size: 22px; font-weight: 700; }}
QPushButton:hover {{ border-color: {G}; }}
QPushButton#big {{ background: {G}; color: white; border: none; font-size: 32px; font-weight: 900; padding: 26px; }}
QPushButton#big:disabled {{ background: #9CA3AF; }}
QPushButton#tile {{ text-align: left; padding: 20px; min-height: 120px; min-width: 200px; font-size: 25px; font-weight: 900; }}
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


class RecWorker(QObject):
    done = Signal(list, str)

    def __init__(self, topic):
        super().__init__()
        self.topic = topic

    def run(self):
        try:
            self.done.emit(recommend.recommend(self.topic), "")
        except Exception as exc:
            self.done.emit([], str(exc))


class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("인스타 오토 스튜디오")
        self.resize(1280, 900)
        self.s = load_settings()
        self.recs: list[dict] = []
        self.rec_page = 0
        self.stack = QStackedWidget()
        self.home = self.build_home()
        self.make = self.build_make()
        self.run_pg = self.build_progress()
        self.result = self.build_result()
        self.settings_pg = self.build_settings()
        for w in (self.home, self.make, self.run_pg, self.result, self.settings_pg):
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
        for text, fn in (("처음 화면", lambda: self.go(self.home)), ("설정", lambda: self.go(self.settings_pg))):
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
        tiles = [("1", "새 계정 키우기", None), ("2", "유튜브 영상 다시 만들기", "make"), ("3", "계정 결 잡기", None),
                 ("4", "꿀팁 정보 캐러셀", None), ("5", "요즘 화제 이슈", None), ("6", "폰으로 자동 올리기", None),
                 ("7", "소재 폭 넓히기", None), ("8", "매일 자동으로", None)]
        for i, (no, name, key) in enumerate(tiles):
            b = QPushButton(f"{no}.  {name}\n" + ("▶ 지금 사용 가능" if key else "준비 중"))
            b.setObjectName("tile")
            if key:
                b.setStyleSheet(f"QPushButton{{border:3px solid {G};background:#F0FDF4;}}")
                b.clicked.connect(lambda: self.go(self.make))
            else:
                b.setEnabled(False)
                b.setStyleSheet("QPushButton{color:#6B7280;}")
            grid.addWidget(b, i // 4, i % 4)
        return page(label("무엇을 할까요?", "h1"), label("하고 싶은 일을 크게 한 번 누르세요.", "sub"), grid)

    # ---------- 만들기 ----------
    def build_make(self):
        self.rec_box = QVBoxLayout()
        self.rec_box.setSpacing(10)
        self.rec_msg = label("「추천 받기」를 누르면 계정 주제에 맞는 인기 뉴스 영상을 찾아 드려요.", "sub")
        top = QHBoxLayout()
        top.addWidget(label("오늘의 추천 소재", "h2"))
        top.addStretch(1)
        self.rec_btn = QPushButton("↻ 추천 받기")
        self.rec_btn.clicked.connect(self.load_recs)
        top.addWidget(self.rec_btn)
        rec_card = card(top, self.rec_msg, self.rec_box)
        self.link = QLineEdit()
        self.link.setPlaceholderText("여기에 유튜브 링크를 붙여 넣으세요")
        self.account = QLineEdit(self.s["account"])
        link_card = card(label("직접 고른 유튜브 링크 (추천을 누르면 자동으로 채워져요)", "h2"), self.link,
                         label("내 계정 이름", "h2"), self.account)
        self.start = QPushButton("▶  캐러셀 만들기 시작")
        self.start.setObjectName("big")
        self.start.clicked.connect(self.begin)
        return page(label("유튜브 영상 다시 만들기", "h1"),
                    label("조회수 높은 뉴스 영상의 내용으로 새 캐러셀(썸네일 1장 + 본문 8장 이상)을 만들어요.", "sub"),
                    rec_card, link_card, self.start,
                    label("버튼을 누르면 끝날 때까지 기다리기만 하면 됩니다 (보통 15~30분).", "sub"))

    def load_recs(self):
        if self.recs and self.rec_page * 4 + 4 < len(self.recs):
            self.rec_page += 1
            return self.show_recs()
        self.rec_btn.setEnabled(False)
        self.rec_msg.setText(f"«{self.s['topic']}» 인기 뉴스 영상을 찾는 중이에요…")
        self.rt = QThread()
        self.rw = RecWorker(self.s["topic"])
        self.rw.moveToThread(self.rt)
        self.rt.started.connect(self.rw.run)
        self.rw.done.connect(self.got_recs)
        self.rw.done.connect(self.rt.quit)
        self.rt.start()

    def got_recs(self, rows, err):
        self.rec_btn.setEnabled(True)
        self.rec_btn.setText("↻ 다른 소재 보기")
        if err:
            self.rec_msg.setText("추천을 못 받았어요: " + err)
            return
        self.recs, self.rec_page = rows, 0
        self.show_recs()

    def show_recs(self):
        while self.rec_box.count():
            w = self.rec_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        chunk = self.recs[self.rec_page * 4:self.rec_page * 4 + 4]
        self.rec_msg.setText("아직 안 쓴 소재만 골랐어요. 하나를 누르세요." if chunk else "추천할 새 소재가 없어요. 설정에서 주제를 바꿔 보세요.")
        for i, r in enumerate(chunk, 1):
            b = QPushButton(f"{i}.  {r['title'][:46]}\n     {r['channel']} · 조회수 {r['views']:,}회")
            b.setObjectName("pick")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, b=b, u=r["url"]: self.choose(b, u))
            self.rec_box.addWidget(b)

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
        btns.addWidget(b1, 2)
        btns.addWidget(b2, 1)
        return page(self.r_banner, self.r_title, self.r_grid, btns)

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
        self.stack.setCurrentWidget(self.result)

    # ---------- 설정 ----------
    def build_settings(self):
        self.set_acc = QLineEdit(self.s["account"])
        self.set_topic = QLineEdit(self.s["topic"])
        save = QPushButton("저장하기")
        save.setObjectName("big")

        def do():
            self.s.update(account=self.set_acc.text().strip(), topic=self.set_topic.text().strip())
            save_settings(self.s)
            self.account.setText(self.s["account"])
            self.recs = []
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
                         label("내 계정 주제 (추천 소재를 찾을 때 써요)", "h2"), self.set_topic), save)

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

def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)
    app.setFont(QFont(_UI_FONT, 12))
    w = Main()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
