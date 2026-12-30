"""인스타 오토 스튜디오 — 그라운드 설명서(66쪽) 화면 구성을 따른다. 50~60대가 보기 편하게 큰 글씨·큰 단추."""
from __future__ import annotations

import json
import random
import re
import sys
import time
from pathlib import Path

from PySide6.QtCore import QObject, QSize, QThread, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QStackedWidget, QToolButton,
                               QVBoxLayout, QWidget)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from screens.command import CommandMixin  # noqa: E402
from screens.common import (G, GRAD, QSS, _UI_FONT, FnWorker, Relay, button, card, clear, col, label, load_settings,  # noqa: E402
                            note, num, open_folder, page, pill, row, save_settings, seg, small_edit, stamp, term, toggle)
from screens.oneclick import OneClickMixin  # noqa: E402
from screens.pc_up import PcUpMixin  # noqa: E402
from screens.phone_up import PhoneUpMixin  # noqa: E402
from screens.sched import SchedMixin  # noqa: E402
from screens.settings_page import SettingsMixin  # noqa: E402
from studio import ai, community, phone, phoneup, pipeline, posts, preview, recommend, render, updater  # noqa: E402

CRITERIA = ["조회수 잘 나온 감동·화제 실화 사연", "외국인이 한국에 놀라는 이야기", "동물 감동 실화", "자동차 꿀팁", "생활 법률 상식",
            "연예인 미담 사연"]
FIELDS = ["연예", "사회", "스포츠", "정치", "경제", "세계", "IT·과학"]
MAX_TOPICS = 30
AUTO_DEFAULT = dict(v=2, mode="youtube", criterion=CRITERIA[0], kind="both", tags="", exclude="", min_views=100, months=36,
                    max_sec=180, korean_only=False, slides=10, hook="hide", field="연예", custom="", sites=list(community.SITES),
                    count=2)


class Worker(QObject):
    """캐러셀 한 편 만들기. halt 를 켜면 다음 진행 알림 때 멈춘다(만들던 편은 저장하지 않음)."""
    progress = Signal(int, int, str)
    finished = Signal(str)
    failed = Signal(str)

    def __init__(self, url: str, account: str, style: dict):
        super().__init__()
        self.url, self.account, self.style = url, account, dict(style)
        self.halt = False

    def report(self, p):
        if self.halt:
            raise pipeline.Stop("멈췄어요 (만들던 편은 저장하지 않았어요)")
        self.progress.emit(p.step, p.percent, p.message)

    def run(self):
        try:
            out = pipeline.run(self.url, self.account, self.report, self.style)
            self.finished.emit(str(out))
        except Exception as exc:  # 화면에 쉬운 말로 보여 준다
            self.failed.emit(str(exc))


CK_LOG = pipeline.DATA / "쿠키작업_기록.txt"


class CookieWorker(QObject):
    log = Signal(str, str)          # 폰, 글
    done = Signal(str, str)         # 폰, 결과

    def __init__(self, serial, minutes, force, pin, topic=""):
        super().__init__()
        self.serial, self.minutes, self.force, self.pin, self.topic = serial, minutes, force, pin, topic
        self.halt = False

    def run(self):
        try:
            msg = phone.session(self.serial, self.topic, self.minutes, log=lambda m: self.log.emit(self.serial, m), stop=lambda: self.halt,
                                force=self.force, pin=self.pin)
        except Exception as exc:  # 화면에 쉬운 말로 보여 준다
            msg = "멈췄어요: " + str(exc)
        self.done.emit(self.serial, msg)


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
        except Exception as exc:  # 화면에 쉬운 말로 보여 준다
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
        except Exception as exc:  # 화면에 쉬운 말로 보여 준다
            self.done.emit("", str(exc))


def cond_text(a: dict) -> str:
    """찾아올 영상 조건 한 줄 (예: 조회수 100만 이상 · 올린 지 3년 이내)."""
    parts = [f"조회수 {a['min_views']}만 이상" if a["min_views"] else "조회수 제한 없음"]
    m = a["months"]
    if m:
        parts.append(f"올린 지 {m // 12}년 이내" if m % 12 == 0 else f"올린 지 {m}개월 이내")
    if a["max_sec"]:
        parts.append(f"{a['max_sec'] // 60}분 이하" if a["max_sec"] % 60 == 0 else f"{a['max_sec']}초 이하")
    if a["korean_only"]:
        parts.append("한국어 제목만")
    if a["kind"] != "both":
        parts.append({"story": "사연(이야기)만", "info": "정보(꿀팁)만"}[a["kind"]])
    return " · ".join(parts)


class Main(QMainWindow, SchedMixin, PhoneUpMixin, PcUpMixin, OneClickMixin, CommandMixin, SettingsMixin):
    NAV = [("home", "🏠  홈"), ("make", "🖼️  캐러셀 만들기"), ("auto", "      ⚡ 자동제작"), ("cookie", "🍪  쿠키작업"),
           ("phone_up", "📤  폰 업로드"), ("pc_up", "🖥️  PC 업로드"), ("sched", "⏰  자동 시작"), ("phone", "📱  폰 연결"),
           ("command", "💬  명령하기"), ("settings", "⚙️  설정")]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("인스타 오토 스튜디오")
        self.resize(1400, 920)
        self.s = load_settings()
        if self.s.get("out_dir"):
            pipeline.OUT = Path(self.s["out_dir"])
        self.s["cookie_auto"] = False           # 쿠키작업은 프로그램을 끄면 같이 멈춘다 — 켤 때 새로 시작
        self.migrate()
        self.bg: list = []
        self.busy = False
        self.mk_mirrors: list = []
        self.mk_done_jobs: list = []
        self.ck_runs: dict = {}
        self.ck_tests: set = set()
        self.ck_queue: list = []
        self.ck_now_set: set = set()            # «지금 바로 시작»을 눌러 첫 회차를 기다리는 폰
        self.ck_states: dict = {}               # 마지막으로 본 연결 상태 {고유번호: device…}
        self.ck_sel = ""                        # 시험할 폰으로 직접 고른 폰
        self.ck_scanning = False
        self.ck_day = ""
        self.stack = QStackedWidget()
        self.pages = {}
        self.make = self.build_make()
        self.auto_pg = self.build_auto()
        self.cookie_pg = self.build_cookie()
        self.phone_up_pg = self.build_phone_up()
        self.pc_up_pg = self.build_pc_up()
        self.phone_pg = self.build_phone()
        self.command_pg = self.build_command()
        self.settings_pg = self.build_settings()
        self.oneclick_pg = self.build_oneclick()
        self.sched_pg = self.build_sched()
        self.home = self.build_home()
        self.pages = {"home": self.home, "make": self.make, "auto": self.auto_pg, "cookie": self.cookie_pg,
                      "phone_up": self.phone_up_pg, "pc_up": self.pc_up_pg, "sched": self.sched_pg, "phone": self.phone_pg,
                      "command": self.command_pg, "settings": self.settings_pg, "oneclick": self.oneclick_pg}
        for w in self.pages.values():
            self.stack.addWidget(w)
        root = QWidget()
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(self.sidebar())
        h.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.sched_status()
        self.nav_to("home")

    def migrate(self):
        """예전 설정을 새 화면 구조로 옮긴다 (한 번만)."""
        s = self.s
        s.setdefault("phones", {})
        old = s.get("cookie", {}).get("phones", {})
        if not s["phones"] and old:
            for ser, p in old.items():
                s["phones"][ser] = {"name": p.get("name") or ser, "pin": ""}
        a = s.get("auto", {})
        if a.get("v") != 2:
            crit = (a.get("topics") or s.get("topic") or "").strip()
            s["auto"] = dict(AUTO_DEFAULT, sites=list(community.SITES), criterion=crit or CRITERIA[0])
        c = s.get("cookie", {})
        if c.get("v") != 2:
            on = {ser: {"on": bool(p.get("on", True))} for ser, p in c.get("phones", {}).items()}
            fixed = c.get("fixed")
            times = [t.strip() for t in fixed.split(",")] if isinstance(fixed, str) else list(fixed or [])
            s["cookie"] = dict(v=2, phones=on, mode=c.get("mode", "random"), start="07:00", end="23:30", per_day=[2, 4],
                               minutes=[18, 32], parallel=3, fixed=[t for t in times if re.fullmatch(r"\d{2}:\d{2}", t)])
        if s.get("account") and not s.get("style", {}).get("channel"):     # 예전 «내 채널 이름»은 표지 채널 이름으로
            s.setdefault("style", {})["channel"] = s["account"]
        save_settings(s)

    # ---------- 공용 ----------
    def run_bg(self, fn, done=None, say=None):
        """fn(say) 를 뒤에서 돌리고 결과를 done(결과) 로 받는다. 실패하면 say 로 알리고 done(None)."""
        th = QThread()
        wk = FnWorker(fn)
        wk.moveToThread(th)
        th.started.connect(wk.run)
        log = Relay(say or (lambda m: None))
        wk.log.connect(log.call)

        def fin(res, err):
            th.quit()
            th.wait()
            self.bg.remove(item)
            if err and say:
                say("❌ " + err)
            if done:
                done(None if err else res)
        end = Relay(fin)
        wk.done.connect(end.call)
        item = (th, wk, log, end)
        self.bg.append(item)
        th.start()

    def phone_name(self, serial: str) -> str:
        return self.s.get("phones", {}).get(serial, {}).get("name") or serial

    def phone_by_name(self, name: str) -> str | None:
        name = str(name or "").strip()
        for s, p in self.s.get("phones", {}).items():
            if name and (name == p.get("name") or name in p.get("name", "") or name == s):
                return s
        return None

    def topics(self) -> list[dict]:
        return self.s.setdefault("topics", [])

    def log_event(self, msg):
        f = pipeline.DATA / "기록.txt"
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a", encoding="utf-8") as fh:
            fh.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")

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
        name.setStyleSheet("font-size:15px;font-weight:800;")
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
        one = QPushButton("🚀  원클릭\n소재 찾기 → 만들기 → 업로드\n단추 한 번으로 끝까지")
        one.setObjectName("oneclick")
        one.clicked.connect(lambda: self.nav_to("oneclick"))
        v.addWidget(one)
        v.addSpacing(8)
        self.upd_btn = QPushButton("v" + updater.version())
        self.upd_btn.setObjectName("nav")
        self.upd_btn.clicked.connect(self.do_update)
        v.addWidget(self.upd_btn)
        QTimer.singleShot(1500, lambda: self.run_update(False))
        return f

    def nav_to(self, key):
        w = self.pages.get(key)
        if w is None:
            return
        self.stack.setCurrentWidget(w)
        for k, b in self.nav_btns.items():
            b.setChecked(k == key)
        hook = {"home": self.refresh_home, "make": self.mk_gallery, "cookie": self.ck_refresh, "phone": self.ph_refresh,
                "phone_up": self.pu_refresh, "pc_up": self.pc_refresh, "sched": self.sched_refresh, "oneclick": self.oc_refresh,
                "auto": self.au_show_summary}.get(key)
        if hook:
            hook()

    # ---------- 홈 ----------
    def build_home(self):
        hero = QFrame()
        hero.setObjectName("hero")
        hv = QHBoxLayout(hero)
        hv.setContentsMargins(30, 26, 30, 26)
        ht = QVBoxLayout()
        t1 = label("오늘도 연금처럼 꾸준히 💰", wrap=False)
        t1.setStyleSheet("font-size:26px;font-weight:900;")
        t2 = label("캐러셀 만들기부터 계정 키우기, 업로드까지 여기서 전부 할 수 있어요.")
        t2.setStyleSheet("font-size:16px;")
        ht.addWidget(t1)
        ht.addWidget(t2)
        hv.addLayout(ht, 1)
        go = QPushButton("✨ 캐러셀 만들러 가기")
        go.setStyleSheet("QPushButton{background:white;color:#5B21B6;border:none;border-radius:12px;padding:12px 18px;font-weight:800;}")
        go.clicked.connect(lambda: self.nav_to("make"))
        hv.addWidget(go)
        self.stat_vals = {}
        stats = QHBoxLayout()
        stats.setSpacing(14)
        for key, icon, name in (("ai", "🤖", "AI 연동"), ("tools", "🧰", "필요한 도구"), ("phones", "📱", "등록한 폰"),
                                ("made", "🖼️", "만든 캐러셀")):
            f = QFrame()
            f.setObjectName("stat")
            g = QHBoxLayout(f)
            g.setContentsMargins(18, 14, 18, 14)
            ic = label(icon, wrap=False)
            ic.setStyleSheet("font-size:26px;")
            g.addWidget(ic)
            c = QVBoxLayout()
            c.addWidget(label(name, "small"))
            val = label("…", "h2")
            c.addWidget(val)
            g.addLayout(c, 1)
            self.stat_vals[key] = val
            stats.addWidget(f, 1)
        self.check_box = QVBoxLayout()
        self.check_box.setSpacing(8)
        self.check_title = label("시작하기 체크리스트", "h2")
        self.recent_grid = QGridLayout()
        self.recent_grid.setSpacing(10)
        self.recent_grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        cols = QHBoxLayout()
        cols.setSpacing(16)
        cols.addWidget(card(self.check_title, label("위에서부터 하나씩 하면 돼요. 끝난 건 초록색으로 바뀌어요.", "small"),
                            self.check_box), 1)
        cols.addWidget(card(label("최근 만든 캐러셀", "h2"), self.recent_grid), 1)
        return page(hero, stats, cols)

    def made_folders(self) -> list[Path]:
        if not pipeline.OUT.is_dir():
            return []
        return sorted((p.parent for p in pipeline.OUT.glob("*/검사결과.json")), key=lambda p: p.stat().st_mtime, reverse=True)

    def refresh_home(self):
        def work(say):
            return ai.status(), self.tools_status()
        self.run_bg(work, self.home_show, lambda m: None)

    def home_show(self, r):
        if not r:
            return
        (ai_ok, _), tools = r
        tools_ok = all(tools.values())
        made = self.made_folders()
        phones = self.s.get("phones", {})
        for key, text, ok in (("ai", "연동됨" if ai_ok else "연동 필요", ai_ok), ("tools", "준비됨" if tools_ok else "설치 필요", tools_ok)):
            self.stat_vals[key].setText(text)
            self.stat_vals[key].setStyleSheet(f"color:{'#16A34A' if ok else '#DC2626'};")
        self.stat_vals["phones"].setText(f"{len(phones)}대")
        self.stat_vals["made"].setText(f"{len(made)}편")
        steps = [("필요한 도구 설치", tools_ok, "settings"), ("AI 연동 (클로드 코드·코덱스)", ai_ok, "settings"),
                 ("첫 캐러셀 만들기", bool(made), "make"), ("폰 연결하고 등록하기", bool(phones), "phone"),
                 ("쿠키작업 짧게 시험해 보기", bool(self.s.get("cookie_tested")), "cookie")]
        clear(self.check_box)
        done_all = all(ok for _, ok, _ in steps)
        self.check_title.setText("준비가 다 됐습니다!" if done_all else "시작하기 체크리스트")
        for i, (name, ok, key) in enumerate(steps, 1):
            f = QFrame()
            f.setObjectName("okrow" if ok else "prow")
            h = QHBoxLayout(f)
            h.addWidget(label("✓" if ok else str(i), "dot_ok" if ok else "dot_no", wrap=False))
            h.addWidget(label(f"<b>{name}</b>"), 1)
            if ok:
                h.addWidget(label("완료", "small", wrap=False))
            else:
                b = button("하러 가기 →", lambda k=key: self.nav_to(k))
                b.setObjectName("link")
                h.addWidget(b)
            self.check_box.addWidget(f)
        if done_all:
            self.check_box.addWidget(button("🚀 원클릭으로 시작하기", lambda: self.nav_to("oneclick"), "big"))
        clear(self.recent_grid)
        for i, folder in enumerate(made[:8]):
            self.recent_grid.addWidget(self.thumb_btn(folder, 132), i // 4, i % 4)
        if not made:
            self.recent_grid.addWidget(label("아직 만든 캐러셀이 없어요.", "sub"), 0, 0)

    def thumb_btn(self, folder: Path, w: int) -> QPushButton:
        cover = next(iter(sorted(folder.glob("01*.jpg")) + sorted(folder.glob("01*.png"))), None)
        b = QPushButton()
        b.setFixedSize(w, int(w * 1.25))
        if cover:
            b.setStyleSheet(f"QPushButton{{border:none;border-image:url('{cover.as_posix()}') 0 0 0 0 stretch stretch;border-radius:10px;}}")
        b.setToolTip(folder.name + " — 누르면 폴더가 열려요")
        b.clicked.connect(lambda _=False, f=folder: open_folder(f))
        return b

    # ---------- 캐러셀 만들기 ----------
    def style_cfg(self) -> dict:
        st = self.s.setdefault("style", {})
        for k, v in render.DEFAULT_STYLE.items():
            st.setdefault(k, v)
        return st

    def design_name(self) -> str:
        return render.DESIGNS.get(self.style_cfg()["design"], "")

    def build_make(self):
        st = self.style_cfg()
        self.link = QLineEdit()
        self.link.setPlaceholderText("유튜브·기사 주소 또는 이슈 낱말")
        self.mk_article = seg([("react", "커뮤니티 반응까지 찾아서"), ("as_is", "넣은 글 그대로")], self.s.get("article", "react"),
                              lambda k: (self.s.update(article=k), save_settings(self.s)))
        self.mk_count = small_edit(self.s.get("make_count", 1))
        self.mk_count.editingFinished.connect(lambda: (self.s.update(make_count=num(self.mk_count.text(), 1, 1, 20)),
                                                       self.mk_count.setText(str(self.s["make_count"])), save_settings(self.s)))
        self.face_big = seg([("avoid", "피하기"), ("ok", "써도 됨")], st["face_big"], lambda k: self.set_style("face_big", k))
        self.face_hide = seg([("none", "안 함"), ("mosaic", "모자이크"), ("blur", "흐림")], st["face_hide"], lambda k: self.set_style("face_hide", k))
        self.face_help = label("", "small")
        self.start = button("✨ 만들기 시작", self.mk_toggle, "big")
        self.mk_sum = note("", "soft")
        self.mk_sum.setOpenExternalLinks(False)
        self.mk_sum.linkActivated.connect(lambda _k: self.nav_to("auto"))
        left = card(label("무엇을 만들까요?", "h2"),
                    label("링크나 이슈 (선택 — 비우면 «자동제작»에서 정한 대로 AI가 소재를 찾아요)", "h3"), self.link,
                    label("· 유튜브 쇼츠 주소 → 그 영상의 이야기로<br>· 뉴스 기사·웹 글 주소 → 그 글의 이슈로<br>"
                          "· 주소가 아닌 낱말(사람 이름·사건 이름) → 그 이슈를 두고 커뮤니티에서 반응이 큰 이야기로", "small"),
                    label("기사 주소일 때", "h3"), self.mk_article[0],
                    label("· 커뮤니티 반응까지 찾아서 = 기사가 다루는 이슈의 <b>주 소재를 인터넷 전체에서 찾아, 그 안의 이야기</b>로 만들어요. "
                          "여러 편을 적으면 이야기를 바꿔 가며 이어 만들어요.<br>· 넣은 글 그대로 = 기사 내용 그대로 1편", "small"),
                    row(label("몇 편 만들까요?", "h3"), self.mk_count, label("편 (숫자를 적어요 · 1~20) · 처음엔 1편을 권해요", "small"), stretch=True),
                    label("사진 속 사람 얼굴  (누르면 바로 저장돼요)", "h2"),
                    row(label("얼굴 큰 장면", "h3"), self.face_big[0], stretch=True),
                    row(label("얼굴 가리기", "h3"), self.face_hide[0], stretch=True),
                    self.face_help, self.start,
                    label("한 편에 보통 5~15분 걸려요. 그동안 다른 일을 하셔도 돼요.", "small"), self.mk_sum)
        # 오른쪽: 디자인 고르기 (만드는 동안엔 한 줄로 접힘) + 진행 상황
        self.dz_dir = pipeline.DATA / "미리보기"
        self.dz_tiles = {}
        grid = QGridLayout()
        grid.setSpacing(8)
        for i, (key, name) in enumerate(render.DESIGNS.items()):
            b = QToolButton()
            b.setText(name)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)     # 이름은 그림 아래 (옆에 두면 글이 잘림)
            b.setCheckable(True)
            b.setFixedSize(118, 172)
            b.setToolTip(render.DESIGN_HELP[key])
            b.clicked.connect(lambda _=False, k=key: self.set_style("design", k))
            self.dz_tiles[key] = b
            grid.addWidget(b, i // 5, i % 5)
        self.pv_cover, self.pv_body = QLabel(), QLabel()
        pv = QHBoxLayout()
        for lab, cap in ((self.pv_cover, "표지(첫 장)"), (self.pv_body, "내용 장")):
            c = QVBoxLayout()
            lab.setFixedSize(216, 270)
            c.addWidget(lab)
            cl = label(cap, "small")
            cl.setAlignment(Qt.AlignCenter)
            c.addWidget(cl)
            pv.addLayout(c)
        pv.addStretch(1)
        self.dz_font = QComboBox()
        self.dz_font.addItem("이 디자인의 기본 글꼴", "")
        for f, n in render.FONTS.items():
            self.dz_font.addItem(n, f)
        self.dz_font.setCurrentIndex(max(0, self.dz_font.findData(st.get("font", ""))))
        self.dz_font.currentIndexChanged.connect(lambda _: self.set_style("font", self.dz_font.currentData()))
        self.acc_row = self.swatches(list(render.ACCENTS.values()), "accent")
        self.bg_row = self.swatches([""] + [v for v in render.BGS.values() if v], "bg")
        self.stroke = seg([("none", "없음"), ("thin", "얇게"), ("thick", "굵게")], st["stroke"], lambda k: self.set_style("stroke", k))
        self.dz_channel = QLineEdit(st.get("channel", ""))
        self.dz_channel.setPlaceholderText("비우면 안 넣어요")
        self.dz_channel.editingFinished.connect(lambda: self.set_style("channel", self.dz_channel.text().strip()))
        self.dz_swipe = QLineEdit(st.get("swipe", ""))
        self.dz_swipe.setPlaceholderText("비우면 안 넣어요")
        self.dz_swipe.editingFinished.connect(lambda: self.set_style("swipe", self.dz_swipe.text().strip()))
        self.dz_help = label("", "small")
        self.dz_body = col(self._wrap(grid), self._wrap(pv),
                           label("글꼴 (전부 상업용 무료 글꼴)", "h3"), self.dz_font,
                           label("강조색", "h3"), self.acc_row, label("바탕색", "h3"), self.bg_row,
                           label("글자 테두리 (흰 글자가 사진에 묻혀 안 읽힐 때)", "h3"), self.stroke[0],
                           label("표지에 넣을 채널 이름 (비우면 안 넣어요)", "h3"), self.dz_channel,
                           label("표지 넘겨보기 문구 (비우면 안 넣어요)", "h3"), self.dz_swipe, self.dz_help, spacing=12)
        self.dz_open = True
        self.dz_head = label("", "h2")
        self.dz_fold = button("접기 ▲", self.dz_toggle)
        self.dz_fold.setObjectName("link")
        design = card(row(self.dz_head, self.dz_fold, stretch=False), self.dz_body)
        # 진행 상황
        self.p_pct = label("", "h1", wrap=False)
        self.p_pct.setStyleSheet(f"font-size:34px;font-weight:900;color:{G};")
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.p_msg = label("", "sub")
        self.p_clock = label("", "small", wrap=False)
        self.step_row = QHBoxLayout()
        self.step_labels = []
        for s in pipeline.STEPS:
            l = label(s, "small")
            l.setAlignment(Qt.AlignCenter)
            self.step_labels.append(l)
            self.step_row.addWidget(l, 1)
        self.p_log = term(220)
        self.prog = card(row(label("진행 상황", "h2"), self.p_pct, stretch=False), self.bar, row(self.p_msg, self.p_clock, stretch=False),
                         self._wrap(self.step_row), self.p_log)
        self.prog.hide()
        self.done_box = QVBoxLayout()
        self.done_w = col()
        self.done_w.layout().addLayout(self.done_box)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        right = col(design, self.prog, self.done_w, spacing=16)
        cols = QHBoxLayout()
        cols.setSpacing(16)
        cols.addWidget(left, 5)
        cols.addWidget(right, 6)
        # 만든 캐러셀 갤러리
        self.gal = QGridLayout()
        self.gal.setSpacing(12)
        self.gal.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        gallery = card(row(label("만든 캐러셀", "h2"), button("📁 결과물 폴더 열기", lambda: open_folder(pipeline.OUT)),
                           button("↻ 새로고침", self.mk_gallery), stretch=False),
                       label("올리기 전에 꼭 한 번 읽어 보세요 (사람 이름·숫자·사진). 그림을 누르면 그 캐러셀 폴더가 열려요.", "small"),
                       self.gal)
        QTimer.singleShot(200, self.refresh_design)
        self.face_text()
        self.mk_summary()
        return page(label("🖼️ 캐러셀 만들기", "h1"),
                    label("소재를 넣고 디자인을 고른 뒤 «만들기 시작»을 누르세요. 칸을 비우면 «자동제작»에서 정한 대로 AI가 소재를 찾아요.", "sub"),
                    cols, gallery)

    @staticmethod
    def _wrap(layout) -> QWidget:
        w = QWidget()
        w.setObjectName("plain")
        w.setLayout(layout)
        return w

    def dz_toggle(self, show: bool | None = None):
        vis = (not self.dz_open) if show is None else show
        self.dz_open = vis
        self.dz_body.setVisible(vis)
        self.dz_fold.setText("접기 ▲" if vis else "디자인·색·글꼴 바꾸기 ▾")
        self.dz_head.setText("🎨 디자인 고르기  10가지 · 누르면 바로 바뀌어요" if vis else f"🎨 디자인: {self.design_name()}")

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
        btns = {"face_big": self.face_big[1], "face_hide": self.face_hide[1], "stroke": self.stroke[1]}.get(key)
        if btns:
            for k, b in btns.items():
                b.setChecked(k == val)
        if key in ("face_big", "face_hide"):
            self.face_text()
            return
        self.refresh_design(tiles=key in ("accent", "bg"))

    def face_text(self):
        st = self.style_cfg()
        lines = []
        if st["face_big"] == "avoid":
            lines.append("· 글과 상관없는 사람 얼굴이 크게 나온 장면은 고르지 않아요. (이야기 주인공은 괜찮아요)")
        else:
            lines.append("· 얼굴이 크게 나와도 글과 어울리면 써요.")
        if st["face_hide"] == "none":
            lines.append("· 얼굴은 가리지 않고 그대로 나와요.")
        else:
            how = "모자이크" if st["face_hide"] == "mosaic" else "흐리게"
            lines.append(f"· 사진에 나온 얼굴을 찾아서 <b>전부 {how}</b> 해요(주인공 포함). ⚠️ 옆얼굴·아주 작은 얼굴은 놓칠 수 있으니 "
                         "올리기 전에 꼭 확인하세요.")
        lines.append("· 다음에 만드는 캐러셀부터 적용돼요.")
        self.face_help.setText("<br>".join(lines))
        if hasattr(self, "mk_sum"):
            self.mk_summary()

    def refresh_design(self, tiles=True):
        st = self.style_cfg()
        self.dz_font.blockSignals(True)
        self.dz_font.setCurrentIndex(max(0, self.dz_font.findData(st.get("font", ""))))
        self.dz_font.blockSignals(False)
        self.dz_channel.setText(st.get("channel", ""))
        self.dz_swipe.setText(st.get("swipe", ""))
        for k, b in self.stroke[1].items():
            b.setChecked(k == st["stroke"])
        for k, b in self.face_big[1].items():
            b.setChecked(k == st["face_big"])
        for k, b in self.face_hide[1].items():
            b.setChecked(k == st["face_hide"])
        try:
            if tiles or not getattr(self, "dz_tiles_ready", False):
                for k, path in preview.tiles(st, self.dz_dir).items():
                    b = self.dz_tiles[k]
                    b.setIcon(QIcon(str(path)))
                    b.setIconSize(QSize(104, 130))
                self.dz_tiles_ready = True
            pa, pb = preview.draw(st, self.dz_dir, st.get("channel", ""))
        except (OSError, ValueError, render.LayoutError) as exc:   # 미리보기 실패는 만들기를 막지 않는다 — 화면에 알린다
            self.dz_help.setText("미리보기를 그리지 못했어요: " + str(exc))
            return
        for k, b in self.dz_tiles.items():
            b.setChecked(k == st["design"])
            b.setStyleSheet(f"QToolButton{{padding:4px;font-size:14px;background:white;border:1px solid #D5D8E1;border-radius:10px;}} QToolButton:checked{{border:3px solid {G};background:#F3EEFF;}}")
        self.pv_cover.setPixmap(QPixmap(str(pa)).scaled(216, 270, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.pv_body.setPixmap(QPixmap(str(pb)).scaled(216, 270, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        for r, key in ((self.acc_row, "accent"), (self.bg_row, "bg")):
            for b in r.findChildren(QPushButton):
                v = b.property("val")
                if v is None:
                    continue
                sel = (v or "") == (st.get(key) or "")
                b.setStyleSheet(f"QPushButton{{background:{v or 'white'};border:{3 if sel else 2}px solid {G if sel else '#D5D8E1'};"
                                "border-radius:10px;padding:0;font-size:14px;}")
        self.dz_help.setText(f"지금 고른 디자인: {render.DESIGNS[st['design']]} — {render.DESIGN_HELP[st['design']]}")
        self.dz_toggle(self.dz_open)
        self.mk_summary()

    def ai_line(self) -> str:
        a = self.s.get("ai", {})
        eng = ai.ENGINES.get(a.get("engine", "claude"), "클로드 코드")
        model = dict(ai.MODELS.get(a.get("engine", "claude"), [])).get(a.get("model", ""), "기본")
        return f"{eng}(구독) {model.split(' —')[0]}"

    def mk_summary(self):
        a, st = self.auto_cfg(), self.style_cfg()
        n = a["slides"]
        where = f"🎯 소재: {a['criterion']}<br>🔎 찾는 조건: {cond_text(a)}" if a["mode"] == "youtube" else \
            f"🎯 소재: 요즘 이슈 + 커뮤니티 · «{a['custom'] or a['field']}»"
        self.mk_sum.setText(f"🤖 AI: {self.ai_line()}<br>📄 {n}장 (썸네일 1 + 내용 {n - 1}) · 어그로로 "
                            f"{'숨기기' if a['hook'] == 'hide' else '요약'}<br>🎨 디자인: {self.design_name()} (오른쪽에서 골라요)<br>"
                            f"{where}<br>📁 {pipeline.OUT}<br>"
                            "<a href='auto' style='color:#7C3AED;font-weight:700;'>⚡ 자동제작에서 바꾸기 →</a>")

    # ---------- 만들기 진행 ----------
    def job_style(self, topic: str = "") -> dict:
        """만들 때 쓸 설정 = 지금 자동제작 ①~③ + 디자인 (주제를 고르면 그 주제에 저장해 둔 것)."""
        a, st = dict(self.auto_cfg()), dict(self.style_cfg())
        t = next((x for x in self.topics() if x["name"] == topic), None) if topic else None
        if t:
            a.update(t.get("auto", {}))
            st.update(t.get("style", {}))
        find = {"how": "issue" if a["mode"] == "issue" else "youtube", "criterion": a["criterion"], "min_views": a["min_views"] * 10000,
                "months": a["months"], "max_sec": a["max_sec"], "korean_only": a["korean_only"], "exclude": a["exclude"],
                "kind": a["kind"], "tags": a["tags"], "field": a["field"], "custom": a["custom"], "sites": a["sites"]}
        return dict(st, slides=a["slides"], hook=a["hook"], rules=list(self.rules()), find=find)

    def mk_toggle(self):
        if self.busy:
            self.mk_stop()
            return
        src = self.link.text().strip()
        n = num(self.mk_count.text(), 1, 1, 20)
        job = {"src": src, "topic": "", "phone": ""}
        if src and re.search(r"youtu\.?be", src):
            n = 1                                   # 유튜브 주소는 그 영상 이야기 1편
        elif src.startswith("http"):
            if self.s.get("article", "react") == "as_is":
                n = 1
            else:
                job.update(src="", find={"how": "issue", "custom": src, "react": True, "field": "", "sites": list(community.SITES)})
        elif src:
            job.update(src="", find={"how": "issue", "custom": src, "react": True, "field": "",
                                     "sites": self.auto_cfg()["sites"] or list(community.SITES)})
        else:
            a = self.auto_cfg()
            if a["mode"] == "youtube" and not a["criterion"].strip():
                QMessageBox.information(self, "소재 필요", "소재를 넣거나, «자동제작»에서 찾을 소재(소재 기준)를 먼저 정해 주세요.")
                return
        self.mk_jobs_from([dict(job) for _ in range(n)])

    def make_auto(self, count: int, topic: str = "", show: bool = True) -> tuple[bool, str]:
        """자동제작 설정(또는 저장한 주제)으로 count 편 만들기 — 자동 시작·명령하기·자동제작 화면이 부른다."""
        a = self.auto_cfg()
        if not topic and a["mode"] == "youtube" and not a["criterion"].strip():
            return False, "«자동제작»에서 소재 기준을 먼저 적어 주세요"
        return self.mk_jobs_from([{"src": "", "topic": topic, "phone": ""} for _ in range(max(1, count))], show=show)

    def mk_jobs_from(self, jobs: list, after=None, show: bool = True) -> tuple[bool, str]:
        if self.busy:
            return False, "캐러셀 만들기가 이미 돌고 있어요"
        self.mk_jobs, self.mk_total = list(jobs), len(jobs)
        self.mk_done, self.mk_fail, self.mk_done_jobs, self.mk_after = [], [], [], after
        self.p_log.clear()
        clear(self.done_box)
        if show:
            self.nav_to("make")
        self.next_job()
        return True, f"캐러셀 {len(jobs)}편 만들기"

    def mk_stop(self):
        if getattr(self, "wk", None):
            self.wk.halt = True
        self.mk_jobs = []
        self.p_msg.setText("멈추는 중… (지금 하던 일이 끝나는 대로 멈춰요)")

    def set_busy(self, on: bool):
        self.busy = on
        for b, idle in ((self.start, "✨ 만들기 시작"), (self.au_go_btn, "✨ 자동으로 만들기 시작")):
            b.setText("■ 멈추기" if on else idle)
            b.setObjectName("stop" if on else "big")
            b.setStyleSheet("")
        self.au_go_note.setText("지금 만드는 중이에요. «■ 멈추기»를 누르면 멈춰요(만들던 편은 저장하지 않아요)." if on else "")
        self.prog.setVisible(True)
        self.dz_toggle(not on)

    def next_job(self):
        if not self.mk_jobs:
            self.set_busy(False)
            self.timer.stop()
            self.mk_gallery()
            after, self.mk_after = self.mk_after, None
            if after:
                after(self.mk_done, self.mk_fail)
            return
        job = self.mk_jobs.pop(0)
        k = len(self.mk_done) + len(self.mk_fail) + 1
        self.mk_k = k
        self.set_busy(True)
        self.bar.setValue(0)
        self.t0 = self.t_step = time.time()
        self.cur_step = -1
        self.timer.start(1000)
        style = self.job_style(job.get("topic", ""))
        if job.get("find"):
            style["find"] = dict(style["find"], **job["find"])
        self.p_say(f"── {k}/{self.mk_total}편째 시작" + (f" · 주제 📚 {job['topic']}" if job.get("topic") else ""))
        if not job["src"] and style["find"]["how"] == "youtube" and not job.get("find"):
            a = style["find"]
            self.p_say(f"🎯 이런 소재를 찾을게요: {a['criterion']}")
        self.on_progress(0, 0, "시작하는 중…")
        self.cur_job = job
        self.th = QThread()
        self.wk = Worker(job["src"], style.get("channel", ""), style)
        self.wk.moveToThread(self.th)
        self.th.started.connect(self.wk.run)
        self.wk.progress.connect(self.on_progress)
        self.wk.finished.connect(self.on_done)
        self.wk.failed.connect(self.on_fail)
        self.wk.finished.connect(self.th.quit)
        self.wk.failed.connect(self.th.quit)
        self.th.start()

    def p_say(self, msg: str):
        color = "#22C55E" if ("✅" in msg or "통과" in msg or "완성" in msg) else ("#F87171" if "❌" in msg else "")
        safe = (stamp() + msg).replace("&", "&amp;").replace("<", "&lt;")
        self.p_log.appendHtml(f'<span style="color:{color}">{safe}</span>' if color else safe)

    def tick(self):
        e = int(time.time() - self.t_step)
        self.p_clock.setText(f"⏱ {e // 60}분 {e % 60:02d}초 지남" if e >= 60 else f"⏱ {e}초 지남")

    def on_progress(self, step, pct, msg):
        if step != self.cur_step:
            self.cur_step, self.t_step = step, time.time()
        if msg and msg != getattr(self, "last_msg", ""):
            self.last_msg = msg
            self.p_say(msg)
        self.bar.setValue(pct)
        self.p_pct.setText(f"약 {pct}%")
        name = pipeline.STEPS[min(step, len(pipeline.STEPS) - 1)]
        self.p_msg.setText(f"지금: <b>{name}</b> 하는 중 ({msg})")
        for i, l in enumerate(self.step_labels):
            if i < step:
                l.setStyleSheet(f"background:#DCFCE7;color:#166534;border-radius:8px;padding:6px;font-weight:700;")
            elif i == step:
                l.setStyleSheet(f"background:{GRAD};color:white;border-radius:8px;padding:6px;font-weight:900;")
            else:
                l.setStyleSheet("background:#ECEEF4;color:#6B7280;border-radius:8px;padding:6px;")
        line = f"{self.mk_total}편 중 {self.mk_k}편째 · 지금: {msg}"
        for bar, lab in self.mk_mirrors:
            bar.setValue(pct)
            lab.setText(line)

    def on_fail(self, msg):
        self.mk_fail.append(msg)
        self.p_say("❌ " + msg)
        self.log_event("만들기 실패: " + msg)
        QTimer.singleShot(500, self.next_job)

    def on_done(self, folder):
        self.mk_done.append(folder)
        self.mk_done_jobs.append((folder, self.cur_job))
        self.log_event("만들기 완료: " + Path(folder).name)
        self.on_progress(len(pipeline.STEPS), 100, "다 됐어요!")
        self.p_say(f"✅ 저장: {Path(folder).name}")
        self.show_done(Path(folder))
        QTimer.singleShot(500, self.next_job)

    def show_done(self, folder: Path):
        """완성 카드 — 표지 · 표지 문구 · 본문 앞 3줄 · 이 편의 소재 종류."""
        try:
            meta = json.loads((folder / "검사결과.json").read_text("utf-8"))
        except (OSError, ValueError) as exc:
            self.p_say(f"❌ 완성 정보를 못 읽었어요: {exc}")
            return
        sc = meta.get("script", {})
        f = QFrame()
        f.setObjectName("bundle")
        h = QHBoxLayout(f)
        h.addWidget(self.thumb_btn(folder, 150))
        v = QVBoxLayout()
        warn = " · ⚠️ 확인할 곳이 남았어요 («확인할 곳.txt»)" if meta.get("remaining") else ""
        v.addWidget(label(f"<b>✅ 완성!</b>{warn}", "h2"))
        v.addWidget(label(" ".join(sc.get("title_lines") or []), "h3"))
        v.addWidget(label("<br>".join(s["text"].replace("\n", " ") for s in (sc.get("slides") or [])[:3]), "small"))
        kind = (sc.get("kind") or "").strip()
        if kind:
            v.addWidget(note(f"🎯 이 편의 소재 종류: <b>{kind}</b><br>이런 소재가 마음에 들면, 앞으로 AI가 이런 종류를 찾아오게 할 수 있어요.", "soft"))
            v.addWidget(button("앞으로 이런 소재로 찾기", lambda k=kind: self.use_kind(k)))
        v.addWidget(row(button("📁 폴더 열기", lambda: open_folder(folder)), button("✏️ 표지 고치기 (글·사진)", lambda: self.edit_cover(folder)),
                        stretch=True))
        h.addLayout(v, 1)
        self.done_box.insertWidget(0, f)

    def use_kind(self, kind: str):
        a = self.auto_cfg()
        a.update(criterion=kind, mode="youtube")
        self.au_changed()
        QMessageBox.information(self, "소재 기준", f"앞으로 «{kind}» 소재를 찾아올게요. («⚡ 자동제작»의 소재 기준이 바뀌었어요)")

    def mk_gallery(self):
        clear(self.gal)
        made = self.made_folders()
        if not made:
            self.gal.addWidget(label("아직 만든 캐러셀이 없어요.", "sub"), 0, 0)
        for i, folder in enumerate(made[:24]):
            p = posts.read(folder)
            f = QFrame()
            f.setObjectName("tile")
            f.setFixedWidth(186)
            v = QVBoxLayout(f)
            v.setContentsMargins(8, 8, 8, 8)
            top = QHBoxLayout()
            up = bool(p and p.uploaded)
            top.addWidget(pill("업로드됨" if up else "대기", "ok" if up else "off"))
            if p and p.review:
                top.addWidget(pill("확인할 곳", "wait"))
            top.addStretch(1)
            ed = button("✏️", lambda fo=folder: self.edit_cover(fo))
            ed.setToolTip("표지 고치기")
            ed.setFixedWidth(48)
            top.addWidget(ed)
            v.addLayout(top)
            v.addWidget(self.thumb_btn(folder, 150), 0, Qt.AlignCenter)
            v.addWidget(label(f"{folder.name} · {len(p.images) if p else 0}장", "small"))
            self.gal.addWidget(f, i // 6, i % 6)

    # ---------- 표지 고치기 ----------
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
        c = QVBoxLayout()
        c.addWidget(label("뒷장은 그대로 두고 <b>첫 장(표지)의 글과 사진</b>만 바꿔요. «저장»을 눌러야 실제로 바뀝니다.", "small"))
        text = QPlainTextEdit("\n".join(info["title_lines"]))
        text.setFixedHeight(130)
        c.addWidget(label("표지 글 — 엔터(Enter)로 줄을 나눠요 · 세 줄까지 · 마지막 줄이 강조색", "h3"))
        c.addWidget(text)
        state = {"photo": info["photo"]}
        pics = QGridLayout()
        pics.setSpacing(6)
        for i, ph in enumerate(info["photos"][:15]):
            b = QPushButton()
            b.setFixedSize(120, 68)
            b.setIcon(QIcon(ph))
            b.setIconSize(QSize(116, 64))
            b.setCheckable(True)
            b.setChecked(ph == info["photo"])
            b.clicked.connect(lambda _=False, x=ph: state.update(photo=x))
            pics.addWidget(b, i // 5, i % 5)
        c.addWidget(label("🔗 다른 장면에서 고르기 (만들 때 뽑아 둔 장면)", "h3"))
        c.addLayout(pics)
        mine = QPushButton("🖼 내 사진으로 바꾸기 (JPG·PNG·WEBP)")
        mine.clicked.connect(lambda: state.update(photo=QFileDialog.getOpenFileName(dlg, "사진", "", "그림 (*.jpg *.jpeg *.png *.webp)")[0] or state["photo"]))
        back = QPushButton("↩ 원래 사진으로")
        back.clicked.connect(lambda: state.update(photo=info["photo"]))
        c.addWidget(row(mine, back, stretch=True))
        msg = label("", "small")
        c.addWidget(msg)
        btns = QHBoxLayout()
        apply = button("저장", None, "big")
        close = QPushButton("닫기")
        close.clicked.connect(dlg.accept)
        btns.addWidget(close, 1)
        btns.addWidget(apply, 2)
        c.addStretch(1)
        c.addLayout(btns)
        v.addLayout(c, 1)

        def do():
            lines = [l for l in text.toPlainText().splitlines() if l.strip()][:3]
            try:
                out = pipeline.redraw_cover(folder, lines, lines[-1] if lines else "", state["photo"])
            except (ValueError, render.LayoutError, OSError) as exc:
                msg.setText("❌ " + str(exc))
                return
            show(out)
            msg.setText("✅ 표지를 고쳐 저장했어요. 나머지 장과 설명글은 그대로예요.")
            self.mk_gallery()
        apply.clicked.connect(do)
        dlg.exec()

    # ---------- 자동제작 ----------
    def auto_cfg(self) -> dict:
        a = self.s.setdefault("auto", dict(AUTO_DEFAULT))
        for k, v in AUTO_DEFAULT.items():
            a.setdefault(k, list(v) if isinstance(v, list) else v)
        return a

    def auto_summary(self, first_line: bool = False) -> str:
        a = self.auto_cfg()
        if a["mode"] == "issue":
            what = f"«{a['custom']}» 이슈" if a["custom"] else f"«{a['field'] or '사회'}» 분야에서 지금 화제인 이슈"
            text = f"요즘 이슈 + 커뮤니티 — {what} · 커뮤니티 {len(a['sites'])}곳"
            return f"AI가 {what}를 찾아 그 안의 이야기로 만들어요 (커뮤니티 {len(a['sites'])}곳)" if first_line else text
        if first_line:
            return f"AI가 유튜브에서 «<b>{a['criterion']}</b>» 소재를 찾아요 ({cond_text(a)})"
        return f"{a['criterion']} · {cond_text(a)}"

    def topic_summary(self, t: dict) -> str:
        a = dict(self.auto_cfg(), **t.get("auto", {}))
        st = t.get("style", {})
        if a["mode"] == "issue":
            head = f"요즘 이슈 + 커뮤니티 · «{a['custom'] or a['field']}» · 커뮤니티 {len(a['sites'])}곳"
        else:
            head = f"{a['criterion']} · {cond_text(a)}"
        tail = f" · {a['slides']}장 · 디자인 {render.DESIGNS.get(st.get('design', ''), '')}"
        return head + tail + (f" · 표지 이름 {st['channel']}" if st.get("channel") else "")

    def build_auto(self):
        a = self.auto_cfg()
        # ⑤ 저장한 주제
        self.tp_name = QLineEdit()
        self.tp_name.setPlaceholderText("주제 이름 — 예: 동물 감동, 연예 이슈, 자동차 꿀팁")
        self.tp_list = QVBoxLayout()
        self.tp_list.setSpacing(8)
        topics = card(label("📚 저장한 주제  폰마다 다른 주제로 올릴 때 써요", "h2"),
                      label("아래 ①~③과 «캐러셀 만들기» 화면의 디자인·표지 이름까지, <b>지금 설정을 이름을 붙여 통째로 저장</b>해 두는 곳이에요. "
                            "저장한 주제를 «🚀 원클릭»에서 폰마다 골라 주면, <b>그 폰에는 그 주제로 만든 캐러셀만</b> 올라가요. "
                            "«⏰ 자동 시작»에서 어떤 주제로 만들지 고를 때도 써요.", "small"),
                      row(self.tp_name, button("💾 지금 설정을 이 이름으로 저장", self.tp_save, "soft")), col(self.tp_list))
        # ① 소재를 찾는 곳
        self.au_where = {}
        wr = QHBoxLayout()
        for k, t in (("youtube", "📺 유튜브에서 터진 영상\n조회수가 잘 나온 쇼츠를 찾아서 그 이야기를 캐러셀로 만들어요"),
                     ("issue", "🔥 요즘 이슈 + 커뮤니티\n유튜브 뉴스 채널에서 지금 조회수가 높은 이슈를 찾고, 그 이슈를 인터넷 전체에서\n찾아 그 안의 이야기로 만들어요")):
            b = QPushButton(t)
            b.setObjectName("pickcard")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, kk=k: self.au_set("mode", kk))
            self.au_where[k] = b
            wr.addWidget(b, 1)
        # 유튜브 칸
        self.au_crit = QPlainTextEdit(a["criterion"])
        self.au_crit.setFixedHeight(80)
        self.au_crit_t = QTimer(self)
        self.au_crit_t.setSingleShot(True)
        self.au_crit_t.timeout.connect(lambda: self.au_set("criterion", self.au_crit.toPlainText().strip(), redraw=False))
        self.au_crit.textChanged.connect(lambda: self.au_crit_t.start(600))
        chips = QGridLayout()
        for i, t in enumerate(CRITERIA):
            b = QPushButton(t)
            b.setObjectName("chip")
            b.clicked.connect(lambda _=False, tt=t: self.au_crit.setPlainText(tt))
            chips.addWidget(b, i // 3, i % 3)
        self.au_like = QLineEdit()
        self.au_like.setPlaceholderText("예시 영상 주소 — https://www.youtube.com...")
        self.au_like_btn = button("이 영상 같은 소재로", self.au_like_go, "soft")
        self.au_like_msg = label("", "small")
        self.au_kind = seg([("both", "둘 다"), ("story", "사연(이야기)만"), ("info", "정보(꿀팁)만")], a["kind"], lambda k: self.au_set("kind", k))
        self.au_tags = QLineEdit(a["tags"])
        self.au_tags.setPlaceholderText("예: 감동실화, 미담")
        self.au_tags.editingFinished.connect(lambda: self.au_set("tags", self.au_tags.text().strip(), redraw=False))
        self.au_ex = QLineEdit(a["exclude"])
        self.au_ex.setPlaceholderText("예: 광고, 협찬")
        self.au_ex.editingFinished.connect(lambda: self.au_set("exclude", self.au_ex.text().strip(), redraw=False))
        self.au_yt = col(label("소재 기준 (AI가 이 말에 맞는 유튜브 쇼츠를 찾아요)", "h3"), self.au_crit, self._wrap(chips),
                         note("<b>뭘 적어야 할지 모르겠다면</b> — 마음에 드는 유튜브 쇼츠 주소를 하나 넣어 보세요. AI가 그 영상이 "
                              "<b>어떤 종류의 소재</b>인지 알아내서 위 칸에 적어 줘요. (구독 사용량을 조금 써요)", "soft"),
                         row(self.au_like, self.au_like_btn), self.au_like_msg,
                         label("소재 종류", "h3"), self.au_kind[0],
                         label("사연 = 실제로 있었던 일 이야기 / 정보 = 꿀팁·상식·법률 같은 알려 주는 내용", "small"),
                         label("꼭 찾아볼 해시태그 (선택 — 쉼표로 나눠 적어요)", "h3"), self.au_tags,
                         label("비우면 AI가 소재 기준을 보고 알아서 정해요. 적으면 이 해시태그가 붙은 쇼츠부터 찾아요.", "small"),
                         label("빼고 싶은 낱말 (선택 — 쉼표로 나눠 적어요)", "h3"), self.au_ex,
                         label("영상 제목이나 채널 이름에 이 낱말이 들어 있으면 가져오지 않아요.", "small"), spacing=10)
        # 이슈 칸
        self.au_field = QLineEdit(a["field"])
        self.au_field.setPlaceholderText("예: 연예")
        self.au_field.editingFinished.connect(lambda: self.au_set("field", self.au_field.text().strip()))
        fchips = QHBoxLayout()
        for t in FIELDS:
            b = QPushButton(t)
            b.setObjectName("chip")
            b.clicked.connect(lambda _=False, tt=t: (self.au_field.setText(tt), self.au_set("field", tt)))
            fchips.addWidget(b)
        fchips.addStretch(1)
        self.au_custom = QLineEdit(a["custom"])
        self.au_custom.setPlaceholderText("예: 사람 이름, 사건 이름 (유튜브·기사 주소도 돼요)")
        self.au_custom.editingFinished.connect(lambda: self.au_set("custom", self.au_custom.text().strip()))
        self.au_sites = {}
        sg = QGridLayout()
        for i, name in enumerate(community.SITES):
            c = QCheckBox(name)
            c.setChecked(name in a["sites"])
            c.toggled.connect(lambda _=False: self.au_set("sites", [n for n, cb in self.au_sites.items() if cb.isChecked()], redraw=False))
            self.au_sites[name] = c
            sg.addWidget(c, i // 2, i % 2)
        self.au_issue = col(label("이슈 분야 (어떤 분야의 이슈를 찾을지 적어요)", "h3"), self.au_field, self._wrap(fchips),
                            label("한 분야를 일주일쯤 올려 보고, 반응이 없으면 다른 분야로 바꿔 보세요. (연예 → 정치 → 사회 순서로 시험)", "small"),
                            label("직접 정한 이슈 (선택 — 비우면 유튜브 뉴스 채널 조회수로 AI가 골라요)", "h3"), self.au_custom,
                            label("적어 두면 <b>그 이슈 하나만</b> 가지고 이야기를 바꿔 가며 만들어요. 유튜브 영상이나 기사 주소를 넣으면 "
                                  "그 영상·기사의 <b>주 소재(누구와 누구의 무슨 일인지)</b> 안에서만 이야기를 찾아요. 다 만들었으면 꼭 비워 두세요.", "small"),
                            row(label("찾아볼 커뮤니티 (여러 곳을 고를 수 있어요)", "h3"), button("전부 고르기", self.au_all_sites), stretch=False),
                            self._wrap(sg),
                            note("🔥 <b>이렇게 찾아요</b><br>1. 유튜브 뉴스 채널에서 <b>최근 48시간 동안 조회수가 높은 영상</b>을 보고 지금 화제인 이슈를 골라요.<br>"
                                 "2. 그 이슈의 <b>주 소재</b>(누구와 누구의 무슨 일인지)를 잡고, 그 이름으로 찾아요.<br>"
                                 "3. 그날 소식을 그대로 옮기지 않고, <b>주 소재 안의 서로 다른 이야기</b>로 만들어요.<br>"
                                 "4. 커뮤니티 글은 그대로 믿지 않고, <b>기사로 확인되는 사실만</b> 써요.", "warn"), spacing=10)
        find = card(label("① 어떤 소재를 찾을까요?", "h2"), label("소재를 찾는 곳", "h3"), self._wrap(wr), self.au_yt, self.au_issue)
        # ② 찾아올 영상 조건
        self.au_views, self.au_months, self.au_sec = small_edit(a["min_views"], 90), small_edit(a["months"], 90), small_edit(a["max_sec"], 90)
        for e, k, d, hi in ((self.au_views, "min_views", 100, 100000), (self.au_months, "months", 36, 600), (self.au_sec, "max_sec", 180, 3600)):
            e.editingFinished.connect(lambda e=e, k=k, d=d, hi=hi: self.au_set(k, num(e.text(), d, 0, hi)))
        self.au_lang = seg([(False, "상관없음"), (True, "한국어 제목만")], a["korean_only"], lambda k: self.au_set("korean_only", k))
        self.au_cond = note("", "soft")
        self.au_cond_card = card(label("② 찾아올 영상 조건  링크를 직접 넣어 만드는 편에는 적용하지 않아요", "h2"),
                                 row(label("조회수", "h3"), self.au_views, label("만 회 이상 (100 = 100만 · 0 = 제한 없음)", "small"), stretch=True),
                                 row(label("올린 날짜 · 최근", "h3"), self.au_months, label("개월 안에 올린 영상 (24 = 2년 · 0 = 제한 없음)", "small"), stretch=True),
                                 row(label("영상 길이", "h3"), self.au_sec, label("초 이하 (60 = 1분 · 0 = 제한 없음)", "small"), stretch=True),
                                 row(label("제목 언어", "h3"), self.au_lang[0], stretch=True), self.au_cond)
        # ③ 만드는 모양
        self.au_slides = small_edit(a["slides"])
        self.au_slides.editingFinished.connect(lambda: self.au_set("slides", num(self.au_slides.text(), 10, 5, 10)))
        self.au_hook = {}
        hr = QHBoxLayout()
        for k, t in (("hide", "숨기기 [기본]\n결과를 숨겨 궁금하게 — «...공주의 결혼 발표..»"),
                     ("summary", "요약\n핵심을 한눈에 — «왕족 신분 버리고 평민과 결혼한 일본 공주»")):
            b = QPushButton(t)
            b.setObjectName("pickcard")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, kk=k: self.au_set("hook", kk))
            self.au_hook[k] = b
            hr.addWidget(b, 1)
        shape = card(label("③ 만드는 모양  링크를 넣어 만들 때도 똑같이 적용돼요", "h2"),
                     row(label("장수 (썸네일 포함)", "h3"), self.au_slides, label("장 (5~10)", "small"), stretch=True),
                     label("첫 장(썸네일) 어그로", "h3"), self._wrap(hr),
                     label("🎨 디자인·색·글꼴과 사람 얼굴 가리기는 «캐러셀 만들기» 화면에서 골라요.", "small"))
        # ④ 이대로 만들기
        self.au_sum = note("", "soft")
        self.au_count = small_edit(a["count"])
        self.au_count.editingFinished.connect(lambda: self.au_set("count", num(self.au_count.text(), 2, 1, 20), redraw=False))
        self.au_go_btn = button("✨ 자동으로 만들기 시작", self.au_go, "big")
        self.au_go_note = label("", "small")
        self.au_bar = QProgressBar()
        self.au_bar.setRange(0, 100)
        self.au_now = label("아직 만들고 있지 않아요.", "small")
        self.mk_mirrors.append((self.au_bar, self.au_now))
        go = card(label("④ 이대로 만들기", "h2"), self.au_sum,
                  row(self.au_count, label("편 만들기 (숫자를 적어요 · 1~20)", "small"), stretch=True), self.au_go_btn, self.au_go_note,
                  card(label("캐러셀 만들기 진행", "h3"), self.au_bar, self.au_now,
                       row(button("만드는 과정 자세히 보기 →", lambda: self.nav_to("make")), stretch=True)),
                  label("여기서는 <b>만들기만</b> 해요(올리지는 않아요). 자세한 기록과 완성본은 «캐러셀 만들기» 화면에 있어요. "
                        "올리기까지 한 번에 하려면 왼쪽 아래 «🚀 원클릭»을 쓰세요.", "small"))
        self.au_draw()
        return page(label("⚡ 자동제작 — AI가 소재를 알아서 찾게 하기", "h1"),
                    label("«캐러셀 만들기»에서 링크 칸을 비우면 AI가 소재를 찾아요. <b>어디서, 무엇을, 어떤 조건으로</b> 찾을지 여기서 정해요. "
                          "누르거나 적으면 바로 저장되고, 다음 캐러셀부터 적용돼요.", "sub"),
                    topics, find, self.au_cond_card, shape, go, self.sched_card("make"))

    def au_set(self, key, val, redraw=True):
        self.auto_cfg()[key] = val
        save_settings(self.s)
        if redraw:
            self.au_draw()
        else:
            self.au_show_summary()

    def au_changed(self):
        save_settings(self.s)
        self.au_draw()

    def au_draw(self):
        """설정값을 화면 칸에 다시 채운다 (명령하기·주제 불러오기 뒤에도)."""
        a = self.auto_cfg()
        for k, b in self.au_where.items():
            b.setChecked(k == a["mode"])
        self.au_yt.setVisible(a["mode"] == "youtube")
        self.au_issue.setVisible(a["mode"] == "issue")
        self.au_cond_card.setVisible(a["mode"] == "youtube")
        if self.au_crit.toPlainText().strip() != a["criterion"]:
            self.au_crit.blockSignals(True)
            self.au_crit.setPlainText(a["criterion"])
            self.au_crit.blockSignals(False)
        for e, k in ((self.au_tags, "tags"), (self.au_ex, "exclude"), (self.au_field, "field"), (self.au_custom, "custom"),
                     (self.au_views, "min_views"), (self.au_months, "months"), (self.au_sec, "max_sec"), (self.au_slides, "slides"),
                     (self.au_count, "count")):
            e.setText(str(a[k]))
        for k, b in self.au_kind[1].items():
            b.setChecked(k == a["kind"])
        for k, b in self.au_lang[1].items():
            b.setChecked(k == a["korean_only"])
        for k, b in self.au_hook.items():
            b.setChecked(k == a["hook"])
        for n, c in self.au_sites.items():
            c.blockSignals(True)
            c.setChecked(n in a["sites"])
            c.blockSignals(False)
        self.tp_draw()
        self.au_show_summary()

    def au_show_summary(self):
        a, st = self.auto_cfg(), self.style_cfg()
        self.au_cond.setText(f"지금 조건: <b>{cond_text(a)}</b><br>· 조건이 까다로울수록 후보가 줄어요. 만들다가 «후보가 없어요»가 나오면 "
                             "조회수를 낮추거나 기간을 늘려 보세요.")
        face = {"none": "얼굴 가리기 안 함", "mosaic": "얼굴 모자이크", "blur": "얼굴 흐림"}[st["face_hide"]]
        where = f"🎯 찾을 소재: {a['criterion']}<br>🔎 조건: {cond_text(a)}" if a["mode"] == "youtube" else f"🎯 찾을 소재: {self.auto_summary()}"
        self.au_sum.setText(f"{where}<br>📄 {a['slides']}장 (썸네일 1 + 내용 {a['slides'] - 1}) · 어그로 "
                            f"{'숨기기' if a['hook'] == 'hide' else '요약'} · 디자인 {self.design_name()} · {face}<br>"
                            f"🤖 AI: {self.ai_line()} · 📁 {pipeline.OUT}")
        if hasattr(self, "mk_sum"):
            self.mk_summary()

    def au_all_sites(self):
        self.au_set("sites", list(community.SITES))

    def au_like_go(self):
        url = self.au_like.text().strip()
        if not re.search(r"youtu\.?be", url):
            self.au_like_msg.setText("유튜브 쇼츠 주소를 넣어 주세요.")
            return
        self.au_like_btn.setEnabled(False)
        self.au_like_msg.setText("AI가 영상을 보고 소재 종류를 적는 중… (10~30초)")

        def done(text):
            self.au_like_btn.setEnabled(True)
            if text:
                self.au_set("criterion", text)
                self.au_like_msg.setText("✅ 위 «소재 기준» 칸에 적었어요.")
        self.run_bg(lambda say: recommend.criterion_from(url), done, self.au_like_msg.setText)

    def au_go(self):
        if self.busy:
            self.mk_stop()
            return
        a = self.auto_cfg()
        a["count"] = num(self.au_count.text(), 2, 1, 20)
        ok, why = self.make_auto(a["count"], "", show=False)
        if not ok:
            QMessageBox.information(self, "자동제작", why)

    # 저장한 주제
    def tp_snapshot(self) -> dict:
        a, st = self.auto_cfg(), self.style_cfg()
        keep = ("mode", "criterion", "kind", "tags", "exclude", "min_views", "months", "max_sec", "korean_only", "slides", "hook",
                "field", "custom", "sites")
        return {"auto": {k: a[k] for k in keep},
                "style": {k: st[k] for k in ("design", "font", "accent", "bg", "stroke", "channel", "swipe") if k in st}}

    def tp_save(self):
        name = self.tp_name.text().strip()
        if not name:
            QMessageBox.information(self, "저장한 주제", "주제 이름을 적어 주세요.")
            return
        ts = self.topics()
        old = next((t for t in ts if t["name"] == name), None)
        if old:
            old.update(self.tp_snapshot())
        elif len(ts) >= MAX_TOPICS:
            QMessageBox.information(self, "저장한 주제", f"주제는 {MAX_TOPICS}개까지예요.")
            return
        else:
            ts.append(dict(name=name, **self.tp_snapshot()))
        save_settings(self.s)
        self.tp_name.clear()
        self.tp_draw()

    def tp_load(self, t: dict):
        self.auto_cfg().update(t.get("auto", {}))
        self.style_cfg().update(t.get("style", {}))
        save_settings(self.s)
        self.au_draw()
        self.refresh_design()

    def tp_overwrite(self, t: dict):
        if QMessageBox.question(self, "저장한 주제", f"«{t['name']}» 을(를) 지금 화면 설정으로 바꿀까요?") == QMessageBox.Yes:
            t.update(self.tp_snapshot())
            save_settings(self.s)
            self.tp_draw()

    def tp_delete(self, t: dict):
        if QMessageBox.question(self, "저장한 주제", f"«{t['name']}» 을(를) 지울까요?\n그 주제로 정해 둔 폰과 자동 시작은 «지금 자동제작 설정»으로 돌아가요.") \
                != QMessageBox.Yes:
            return
        self.topics().remove(t)
        oc = self.s.get("oneclick", {}).get("topics", {})
        for k in [k for k, v in oc.items() if v == t["name"]]:
            oc.pop(k)
        mk = self.s.get("sched", {}).get("make", {})
        if mk.get("topic") == t["name"]:
            mk["topic"] = ""
        save_settings(self.s)
        self.tp_draw()

    def tp_draw(self):
        clear(self.tp_list)
        if not self.topics():
            self.tp_list.addWidget(label("아직 저장한 주제가 없어요.", "small"))
        for t in self.topics():
            f = QFrame()
            f.setObjectName("prow")
            h = QHBoxLayout(f)
            v = QVBoxLayout()
            v.addWidget(label(f"<b>📚 {t['name']}</b>"))
            v.addWidget(label(self.topic_summary(t), "small"))
            h.addLayout(v, 1)
            h.addWidget(button("불러오기", lambda t=t: self.tp_load(t)))
            h.addWidget(button("지금 설정으로 바꾸기", lambda t=t: self.tp_overwrite(t)))
            d = button("🗑", lambda t=t: self.tp_delete(t))
            d.setObjectName("danger")
            h.addWidget(d)
            self.tp_list.addWidget(f)

    # ---------- 폰 연결 ----------
    def build_phone(self):
        steps1 = label("1. 폰 «설정» → 맨 아래 «휴대전화 정보» → «소프트웨어 정보»<br>"
                       "2. «빌드번호»를 <b>7번 연달아</b> 누르세요. 잠금 비밀번호를 물으면 넣어요. «개발자 모드를 켰습니다»가 나오면 성공<br>"
                       "3. 설정 첫 화면 맨 아래에 «개발자 옵션»이 생겨요 (갤럭시 기준 · 다른 폰은 메뉴 이름이 조금 다를 수 있어요)", "sub")
        self.ph_tab = seg([("usb", "🔌 USB 선으로"), ("qr", "📶 무선 (QR 코드)"), ("code", "🔢 무선 (6자리 코드)")], "usb", self.ph_tab_set)
        usb = QHBoxLayout()
        for i, t in enumerate(("개발자 옵션 → <b>USB 디버깅</b> 켜기", "USB 선으로 폰과 컴퓨터 연결 (충전 전용 선은 안 돼요)",
                               "폰에 «USB 디버깅을 허용하시겠습니까?»가 뜨면 <b>이 컴퓨터에서 항상 허용</b> 체크 → <b>허용</b>",
                               "아래 «🔍 연결된 폰 찾기» 누르기"), 1):
            f = QFrame()
            f.setObjectName("prow")
            v = QVBoxLayout(f)
            v.addWidget(label(f"<b>{i}</b>", "h2"))
            v.addWidget(label(t, "small"))
            usb.addWidget(f, 1)
        self.ph_usb = self._wrap(usb)
        self.qr_img = QLabel()
        self.qr_img.setAlignment(Qt.AlignCenter)
        self.qr_img.setFixedSize(300, 300)
        self.qr_msg = label("", "small")
        self.ph_qr = col(label("1. 폰과 컴퓨터가 <b>같은 와이파이</b>에 연결돼 있어야 해요 (안드로이드 11 이상)<br>"
                               "2. 개발자 옵션 → <b>무선 디버깅</b> 켜기 (글자를 눌러 들어가기)<br>"
                               "3. <b>QR 코드로 기기 페어링</b> 누르기<br>4. 그때 폰에 뜨는 네모 칸으로 아래 QR 코드 비추기 → 자동 연결!", "sub"),
                         note("⚠ 폰의 <b>기본 카메라 앱</b>으로 찍으면 연결되지 않아요. 꼭 3번을 눌러서 뜬 화면으로 찍어 주세요.", "warn"),
                         button("QR 코드 만들기", self.make_qr, "big"), self.qr_img, self.qr_msg)
        self.pc_addr1, self.pc_code, self.pc_addr2 = QLineEdit(), QLineEdit(), QLineEdit()
        self.pc_addr1.setPlaceholderText("192.168.0.51:37123")
        self.pc_code.setPlaceholderText("482913")
        self.pc_addr2.setPlaceholderText("192.168.0.51:41235")
        self.code_msg = label("", "small")
        self.ph_code = col(label("1. 개발자 옵션 → <b>무선 디버깅</b> → <b>페어링 코드로 기기 페어링</b>", "sub"),
                           label("2. 폰에 나온 <b>IP 주소 및 포트</b>와 <b>6자리 코드</b>를 적고 «페어링»", "sub"),
                           row(self.pc_addr1, self.pc_code, button("페어링", self.ph_pair)),
                           label("3. 무선 디버깅 첫 화면 맨 위 <b>IP 주소 및 포트</b>를 적고 «연결» (아까와 <b>포트 숫자가 달라요</b>)", "sub"),
                           row(self.pc_addr2, button("연결", self.ph_connect)), self.code_msg,
                           note("💡 무선은 폰을 껐다 켜거나 와이파이가 바뀌면 끊겨요. 폰에서 무선 디버깅이 켜져 있는지 보고 «📶 무선 다시 연결»을 "
                                "누르세요. 자꾸 끊기면 USB 선을 쓰세요.", "soft"))
        self.dev_box = QVBoxLayout()
        self.dev_box.setSpacing(8)
        self.dev_msg = label("", "small")
        self.adb_btn = button("연결 도구 설치", self.install_adb, "soft")
        self.reg_box = QVBoxLayout()
        self.reg_box.setSpacing(8)
        self.ph_tab_set("usb")
        return page(label("📱 폰 연결", "h1"),
                    label("쿠키작업·업로드는 폰을 컴퓨터에 연결해야 해요. 처음 한 번만 하면 돼요.", "sub"),
                    card(label("① 폰에서 «개발자 옵션» 켜기", "h2"), steps1),
                    card(label("② 연결 방법 고르기", "h2"),
                         note("🔌 <b>USB 선으로 연결하는 것을 권장해요.</b> 무선 디버깅은 중간에 끊기거나 연결이 안 되는 오류가 많아요. "
                              "선을 쓸 수 없을 때만 무선을 써 주세요.", "warn"),
                         self.ph_tab[0], self.ph_usb, self.ph_qr, self.ph_code),
                    card(row(label("③ 연결된 폰", "h2"), button("📶 무선 다시 연결", self.ph_reconnect),
                             button("🔍 연결된 폰 찾기", self.ph_refresh), stretch=False),
                         self.adb_btn, col(self.dev_box), self.dev_msg),
                    card(label("④ 등록한 폰", "h2"),
                         label("등록한 폰이 쿠키작업·업로드에 쓰여요. 폰마다 인스타그램 앱에 로그인돼 있어야 해요. 잠금 PIN 은 프로그램이 폰 화면을 "
                               "켜고 잠금을 풀 때만 써요(잠금 없으면 비움 · 패턴·지문만 쓰는 폰은 숫자 PIN 으로 바꿔 주세요).", "small"),
                         col(self.reg_box)))

    def ph_tab_set(self, k):
        self.ph_usb.setVisible(k == "usb")
        self.ph_qr.setVisible(k == "qr")
        self.ph_code.setVisible(k == "code")

    def ph_refresh(self):
        exe = phone.adb_path()
        self.adb_btn.setVisible(not exe)
        self.ph_render_reg()
        if not exe:
            clear(self.dev_box)
            self.dev_box.addWidget(label("폰 연결 도구가 아직 없어요. «연결 도구 설치»를 눌러 주세요.", "sub"))
            return
        self.dev_msg.setText("폰을 찾는 중…")

        def work(say):
            devs = phone.devices()
            return [(d, phone.has_keyboard(d.serial) if d.state == "device" else False) for d in devs]
        self.run_bg(work, self.ph_show, self.dev_msg.setText)

    def ph_show(self, rows):
        if rows is None:
            return
        self.dev_msg.setText("")
        clear(self.dev_box)
        if not rows:
            self.dev_box.addWidget(label("연결된 폰이 없어요. 위 ②대로 연결한 뒤 «🔍 연결된 폰 찾기»를 눌러 주세요.", "sub"))
        reg = self.s.get("phones", {})
        for d, kb in rows:
            f = QFrame()
            f.setObjectName("prow")
            h = QHBoxLayout(f)
            wifi = ":" in d.serial or "adb-tls" in d.serial
            h.addWidget(label("📶" if wifi else "🔌", "h2", wrap=False))
            v = QVBoxLayout()
            v.addWidget(label(f"<b>{d.model or d.serial}</b>"))
            if d.state == "unauthorized":
                sub = f"{'무선' if wifi else 'USB'} · 고유번호 {d.serial} · <b>허용 필요</b> — 폰 화면의 «USB 디버깅 허용»에서 «허용»을 눌러 주세요"
            elif d.state != "device":
                sub = f"{'무선' if wifi else 'USB'} · 고유번호 {d.serial} · 연결이 불안정해요({d.state}) — 선을 다시 꽂아 주세요"
            else:
                sub = f"{'무선' if wifi else 'USB'} · 고유번호 {d.serial} · 인스타 {'✅' if d.has_ig else '❌'} · 한글 입력 앱 {'✅' if kb else '❌'}"
            v.addWidget(label(sub, "small"))
            h.addLayout(v, 1)
            if d.state == "device":
                if not kb:
                    h.addWidget(button("한글 입력 앱 설치", lambda s=d.serial: self.ph_kb(s), "soft"))
                if d.serial in reg:
                    h.addWidget(pill("등록됨", "ok"))
                else:
                    h.addWidget(button("등록하기", lambda dd=d: self.ph_register(dd), "big"))
            self.dev_box.addWidget(f)

    def ph_kb(self, serial):
        self.dev_msg.setText("한글 입력 앱 설치 중… 폰에 설치 확인이 뜨면 «허용»을 눌러 주세요.")

        def done(r):
            if r is not None:
                self.dev_msg.setText(f"✅ {r}")
            self.ph_refresh()
        self.run_bg(lambda say: phoneup.install_keyboard(serial), done, self.dev_msg.setText)

    def ph_register(self, d):
        reg = self.s.setdefault("phones", {})
        reg[d.serial] = {"name": f"폰{len(reg) + 1} ({d.model or d.serial})", "pin": ""}
        self.ck_cfg()["phones"].setdefault(d.serial, {"on": True})
        save_settings(self.s)
        self.ph_refresh()

    def ph_render_reg(self):
        clear(self.reg_box)
        reg = self.s.get("phones", {})
        if not reg:
            self.reg_box.addWidget(label("아직 등록한 폰이 없어요. 위 «③ 연결된 폰»에서 «등록하기»를 눌러 주세요.", "small"))
        for ser, p in reg.items():
            f = QFrame()
            f.setObjectName("prow")
            h = QHBoxLayout(f)
            h.addWidget(label("📱", "h2", wrap=False))
            v = QVBoxLayout()
            v.addWidget(label(f"고유번호 {ser}", "small"))
            nm = QLineEdit(p.get("name", ""))
            nm.setPlaceholderText("별명")
            v.addWidget(nm)
            h.addLayout(v, 2)
            pin = QLineEdit(p.get("pin", ""))
            pin.setPlaceholderText("잠금 PIN (없으면 비움)")
            pin.setEchoMode(QLineEdit.Password)
            h.addWidget(pin, 1)
            h.addWidget(button("저장", lambda s=ser, nm=nm, pin=pin: self.ph_save(s, nm.text(), pin.text())))
            dl = button("삭제", lambda s=ser: self.ph_delete(s))
            dl.setObjectName("danger")
            h.addWidget(dl)
            self.reg_box.addWidget(f)

    def ph_save(self, serial, name, pin):
        if pin.strip() and not pin.strip().isdigit():
            QMessageBox.information(self, "잠금 PIN", "잠금 PIN 은 숫자만 적어 주세요. (패턴·지문만 쓰는 폰은 숫자 PIN 으로 바꿔 주세요)")
            return
        p = self.s["phones"][serial]
        p.update(name=name.strip() or p["name"], pin=pin.strip())
        save_settings(self.s)
        self.dev_msg.setText(f"✅ «{p['name']}» 저장했어요.")

    def ph_delete(self, serial):
        if QMessageBox.question(self, "폰 삭제", f"«{self.phone_name(serial)}» 을(를) 등록에서 지울까요?") != QMessageBox.Yes:
            return
        self.s["phones"].pop(serial, None)
        self.ck_cfg()["phones"].pop(serial, None)
        for cfg in (self.up_cfg(), self.oc_cfg()):
            cfg["phones"] = [s for s in cfg["phones"] if s != serial]
        save_settings(self.s)
        self.ph_refresh()

    def ph_reconnect(self):
        self.dev_msg.setText("무선 폰에 다시 연결하는 중…")

        def done(r):
            if r is None:
                return
            self.dev_msg.setText(("✅ 다시 연결: " + ", ".join(r)) if r else
                                 "다시 연결할 무선 폰을 못 찾았어요. 폰에서 무선 디버깅이 켜져 있는지 봐 주세요.")
            self.ph_refresh()
        self.run_bg(lambda say: phone.reconnect(), done, self.dev_msg.setText)

    def ph_pair(self):
        addr, code = self.pc_addr1.text().strip(), self.pc_code.text().strip()
        if not re.fullmatch(r"[\d.]+:\d+", addr) or not re.fullmatch(r"\d{6}", code):
            self.code_msg.setText("IP 주소 및 포트(예 192.168.0.51:37123)와 6자리 숫자를 적어 주세요.")
            return
        self.code_msg.setText("페어링 중…")
        self.run_bg(lambda say: phone.pair_code(addr, code), lambda r: self.code_msg.setText(f"✅ {r} — 이제 3번 «연결»을 눌러 주세요.")
                    if r else None, self.code_msg.setText)

    def ph_connect(self):
        addr = self.pc_addr2.text().strip()
        if not re.fullmatch(r"[\d.]+:\d+", addr):
            self.code_msg.setText("IP 주소 및 포트(예 192.168.0.51:41235)를 적어 주세요.")
            return
        self.code_msg.setText("연결 중…")
        self.run_bg(lambda say: phone.connect(addr), lambda r: (self.code_msg.setText(f"✅ {r}"), self.ph_refresh()) if r else None,
                    self.code_msg.setText)

    def make_qr(self):
        if not phone.adb_path():
            self.qr_msg.setText("먼저 아래 «연결 도구 설치»를 눌러 주세요.")
            return
        if getattr(self, "pair_worker", None):
            self.pair_worker.halt = True
            self.pair_thread.quit()
            self.pair_thread.wait()
        text, name, pw = phone.qr_payload()
        try:
            png = phone.qr_png(text, pipeline.DATA / "pair_qr.png")
        except ImportError:
            self.qr_msg.setText("QR 그리는 부품(qrcode)이 없어요. 프로그램 업데이트를 받아 주세요.")
            return
        self.qr_img.setPixmap(QPixmap(str(png)).scaled(300, 300, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.qr_msg.setText("폰으로 찍어 주세요... (3분 안에)")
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
            self.qr_msg.setText("❌ " + err + " — «QR 코드 만들기»를 다시 누르면 새 그림이 나와요.")
            return
        self.qr_msg.setText(f"✅ 연결됐어요 ({addr})")
        self.ph_refresh()

    def install_adb(self):
        self.dev_msg.setText("폰 연결 도구 받는 중… (1분쯤 걸려요)")
        self.run_bg(lambda say: phone.install_adb(), lambda r: self.ph_refresh(), self.dev_msg.setText)

    # ---------- 쿠키작업 ----------
    def ck_cfg(self) -> dict:
        c = self.s.setdefault("cookie", {})
        for k, v in dict(v=2, phones={}, mode="random", start="07:00", end="23:30", per_day=[2, 4], minutes=[18, 32], parallel=3,
                         fixed=[], topic="all", words={}, test_min=2).items():
            c.setdefault(k, v)
        if c["topic"] not in phone.TOPICS:
            c["topic"] = "all"
        return c

    def build_topic_card(self) -> QFrame:
        """맨 위 «무엇을 볼까요?» — 카테고리는 접지 않고 큰 단추로 전부 보여 준다."""
        self.ck_topic_b = {}
        g = QGridLayout()
        g.setSpacing(10)
        for i, (k, (name, _w)) in enumerate(phone.TOPICS.items()):
            b = QPushButton(name)
            b.setObjectName("topic")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, k=k: self.ck_topic_pick(k))
            self.ck_topic_b[k] = b
            g.addWidget(b, i // 5, i % 5)
        self.ck_words = QLineEdit()
        self.ck_words.editingFinished.connect(self.ck_words_save)
        self.ck_topic_msg = label("", "small")
        self.ck_topic_draw()
        return card(label("🎯 무엇을 볼까요?  카테고리를 하나 골라 주세요", "h2"), g,
                    row(label("검색어", "h3", wrap=False), self.ck_words), self.ck_topic_msg)

    def ck_topic_words(self) -> str:
        """지금 카테고리로 둘러볼 검색어 (전체는 빈 글)."""
        c = self.ck_cfg()
        return "" if c["topic"] == "all" else c["words"].get(c["topic"], phone.TOPICS[c["topic"]][1])

    def ck_topic_name(self) -> str:
        c = self.ck_cfg()
        name = phone.TOPICS[c["topic"]][0].split(" ", 1)[1]
        tags = phone.tag_words(self.ck_topic_words())
        if c["topic"] == "all" or tags:
            return name + (f"({', '.join(tags[:3])})" if c["topic"] == "custom" else "")
        return name + "(검색어가 비어 전체와 같아요)"

    def ck_topic_draw(self):
        c = self.ck_cfg()
        for k, b in self.ck_topic_b.items():
            b.setChecked(k == c["topic"])
        every = c["topic"] == "all"
        self.ck_words.setEnabled(not every)
        self.ck_words.setText(self.ck_topic_words())
        self.ck_words.setPlaceholderText("전체는 검색어 없이 인스타가 추천하는 릴스를 봐요" if every else "보고 싶은 낱말을 쉼표로 적어 주세요 — 예: 집밥, 반찬, 요리레시피")
        self.ck_topic_msg.setText("카테고리를 고르면 그 검색어의 태그 글도 함께 둘러봐요." if every else
                                  "이 검색어의 태그 글을 먼저 보고, 릴스를 보는 중간에도 다시 둘러봐요. 릴스 자체는 인스타가 골라 줘요. 바꾸면 다음 회차부터 적용돼요.")

    def ck_topic_pick(self, key):
        self.ck_cfg()["topic"] = key
        save_settings(self.s)
        self.ck_topic_draw()
        self.ck_show_target()
        if key == "custom":
            self.ck_words.setFocus()

    def ck_words_save(self):
        c = self.ck_cfg()
        if c["topic"] == "all":
            return
        c["words"][c["topic"]] = self.ck_words.text().strip()
        save_settings(self.s)
        self.ck_show_target()

    def build_cookie(self):
        c = self.ck_cfg()
        topic_card = self.build_topic_card()
        self.ck_list = QVBoxLayout()
        self.ck_list.setSpacing(8)
        self.ck_mode = seg([("random", "🎲 무작위 시각"), ("fixed", "🕘 정한 시각")], c["mode"], lambda k: self.ck_set("mode", k))
        self.ck_sh, self.ck_sm, self.ck_eh, self.ck_em = (small_edit(x) for x in (c["start"][:2], c["start"][3:], c["end"][:2], c["end"][3:]))
        self.ck_n1, self.ck_n2 = small_edit(c["per_day"][0]), small_edit(c["per_day"][1])
        self.ck_m1, self.ck_m2 = small_edit(c["minutes"][0]), small_edit(c["minutes"][1])
        self.ck_par = small_edit(c["parallel"])
        for e in (self.ck_sh, self.ck_sm, self.ck_eh, self.ck_em, self.ck_n1, self.ck_n2, self.ck_m1, self.ck_m2, self.ck_par):
            e.editingFinished.connect(self.ck_save)
        self.ck_rand = col(row(label("하루 시작 시각", "h3"), self.ck_sh, label("시", "sub"), self.ck_sm, label("분", "sub"), stretch=True),
                           row(label("하루 끝 시각", "h3"), self.ck_eh, label("시", "sub"), self.ck_em, label("분", "sub"), stretch=True),
                           label("이 시간 안에서만 돌아요. 시는 0~23(오후 3시 = 15). 자는 시간은 안 돌게 정해 두세요.", "small"),
                           row(label("하루에 몇 번", "h3"), self.ck_n1, label("~", "sub"), self.ck_n2, label("번", "sub"), stretch=True),
                           label("시작~끝 시각 사이에서 폰마다 시각을 무작위로 골라요. 횟수를 «3 ~ 3»처럼 같게 적으면 매일 3번, «2 ~ 4»면 그 사이에서 "
                                 "날마다 달라져요.", "small"))
        self.ck_fix_box = QVBoxLayout()
        self.ck_fix_msg = label("", "small")
        self.ck_fix = col(self._wrap(self.ck_fix_box), row(button("+ 회차 추가", self.ck_fix_add), stretch=True),
                          label("적어 둔 시각마다 한 번씩 돌아요(쿠키작업을 켠 폰 전부). 시는 0~23(오후 3시 = 15).", "small"), self.ck_fix_msg)
        left = card(label("쿠키작업 할 폰", "h2"), col(self.ck_list),
                    label("언제 돌릴까요?", "h2"), self.ck_mode[0], self.ck_rand, self.ck_fix,
                    row(label("한 번에 몇 분", "h3"), self.ck_m1, label("~", "sub"), self.ck_m2, label("분 (3~120)", "sub"), stretch=True),
                    row(label("동시에 돌릴 폰 수", "h3"), self.ck_par, label("대 (1~10)", "sub"), stretch=True),
                    note("💡 폰 화면이 켜져 있으면(내가 쓰는 중) 그 회차는 15~40분 뒤로 미뤄요. «지금 바로 시작»과 시험은 미루지 않아요.<br>🔈 폰 소리는 자동으로 가장 작게 줄여요.", "warn"))
        self.ck_pick = QComboBox()
        self.ck_pick.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)      # 폰 이름이 길어도 칸이 창을 넓히지 않게
        self.ck_pick.setMinimumContentsLength(6)
        self.ck_pick.activated.connect(self.ck_pick_user)
        self.ck_test_h = label("", "h3")
        self.ck_test_b = button("", self.ck_test_menu, "soft")
        self.ck_test_l = label("", "small")
        self.ck_target = note("")
        self.ck_go = button("🍪 쿠키작업 시작", self.ck_toggle, "big")
        self.ck_now = button("⚡ 지금 바로 시작", lambda: self.ck_start(now=True), "soft")
        self.ck_plan_l = label("", "sub")
        self.ck_log = term(300)
        right = col(card(label("실행", "h2"), self.ck_test_h,
                         row(self.ck_pick, self.ck_test_b),
                         self.ck_test_l,
                         self.ck_target, self.ck_go, self.ck_now,
                         label("<b>쿠키작업 시작</b> = 정해진 시각이 되면 돌아요. <b>지금 바로 시작</b> = 왼쪽에서 켠 폰 중 연결된 폰의 첫 회차를 지금 바로 돌리고 "
                               "나머지는 정해진 대로 돌아요. 한 번 시작하면 <b>매일</b> 알아서 돌고, <b>이 프로그램을 끄면 같이 멈춰요</b> "
                               "(컴퓨터도 켜 둬야 해요).", "small"),
                         self.ck_plan_l),
                    self.sched_card("cookie"), card(label("진행 기록", "h2"), self.ck_log), spacing=16)
        cols = QHBoxLayout()
        cols.setSpacing(16)
        cols.addWidget(left, 1)
        cols.addWidget(right, 1)
        self.ck_timer = QTimer(self)
        self.ck_timer.timeout.connect(self.cookie_tick)
        self.ck_timer.start(30000)
        self.ck_draw()
        return page(label("🍪 쿠키작업 — 계정 키우기", "h1"),
                    label("등록한 폰으로 하루 여러 번 릴스를 보고 가끔 좋아요를 눌러요. 처음 값: 하루 2~4번, 한 번에 18~32분.", "sub"),
                    topic_card, cols)

    def ck_draw(self):
        c = self.ck_cfg()
        for k, b in self.ck_mode[1].items():
            b.setChecked(k == c["mode"])
        self.ck_rand.setVisible(c["mode"] == "random")
        self.ck_fix.setVisible(c["mode"] == "fixed")
        for e, v in ((self.ck_sh, c["start"][:2]), (self.ck_sm, c["start"][3:]), (self.ck_eh, c["end"][:2]), (self.ck_em, c["end"][3:]),
                     (self.ck_n1, c["per_day"][0]), (self.ck_n2, c["per_day"][1]), (self.ck_m1, c["minutes"][0]),
                     (self.ck_m2, c["minutes"][1]), (self.ck_par, c["parallel"])):
            e.setText(str(v))
        clear(self.ck_fix_box)
        for i, t in enumerate(c["fixed"]):
            hh, mm = small_edit(int(t[:2])), small_edit(t[3:])
            for e in (hh, mm):
                e.editingFinished.connect(self.ck_fix_save)
            d = button("지우기", lambda i=i: self.ck_fix_del(i))
            d.setObjectName("danger")
            self.ck_fix_box.addWidget(row(label(f"{i + 1}회차", "h3"), hh, label("시", "sub"), mm, label("분", "sub"), d, stretch=True))
        self.ck_draw_phones()
        running = bool(self.s.get("cookie_auto"))
        self.ck_go.setText("■ 멈추기" if running else "🍪 쿠키작업 시작")
        self.ck_go.setObjectName("stop" if running else "big")
        self.ck_go.setStyleSheet("")
        self.ck_show_next()

    def ck_is_on(self, serial) -> bool:
        return self.ck_cfg()["phones"].get(serial, {}).get("on", True)

    def ck_live(self, serial) -> bool:
        return self.ck_states.get(serial) == "device"

    def ck_state_text(self, serial) -> str:
        return {"device": "연결됨", "unauthorized": "폰에서 허용 필요", None: "연결 안 됨"}.get(self.ck_states.get(serial), "연결 불안정")

    def ck_draw_phones(self):
        """폰 목록과 «시험할 폰» 칸. 직접 고른 폰은 다시 그려도 그대로 두고, 고른 적이 없으면 켜져 있고 연결된 폰을 고른다."""
        clear(self.ck_list)
        self.ck_pick.clear()
        reg = self.s.get("phones", {})
        if not reg:
            self.ck_list.addWidget(label("등록한 폰이 없어요. «📱 폰 연결»에서 먼저 등록해 주세요.", "sub"))
        for ser, p in reg.items():
            self.ck_pick.addItem(f"{'🟢' if self.ck_live(ser) else '⚪'} {p['name']} · {self.ck_state_text(ser)}", ser)
            f = QFrame()
            f.setObjectName("prow")
            h = QHBoxLayout(f)
            h.addWidget(label("📱", "h2", wrap=False))
            v = QVBoxLayout()
            v.addWidget(label(f"<b>{p['name']}</b>"))
            v.addWidget(label(f"{ser} · " + ("잠금 PIN 있음" if p.get("pin") else "잠금 PIN 없음"), "small"))
            h.addLayout(v, 1)
            r = QVBoxLayout()                   # 연결 표시를 스위치 밑에 두어 작은 창에서도 두 칸이 다 보이게
            r.setSpacing(6)
            r.addWidget(toggle("켜기", self.ck_is_on(ser), lambda on, s=ser: self.ck_phone(s, on)), 0, Qt.AlignHCenter)
            r.addWidget(pill(self.ck_state_text(ser), "ok" if self.ck_live(ser) else "off"), 0, Qt.AlignHCenter)
            h.addLayout(r)
            self.ck_list.addWidget(f)
        if self.ck_sel not in reg:
            self.ck_sel = ""
        want = self.ck_sel or max(reg, key=lambda s: (self.ck_live(s), self.ck_is_on(s)), default="")
        self.ck_pick.setCurrentIndex(self.ck_pick.findData(want))
        self.ck_show_target()

    def ck_pick_user(self, _i):
        self.ck_sel = self.ck_pick.currentData() or ""

    def ck_show_target(self):
        """단추를 누르기 전에 어느 폰이 어떤 카테고리로 도는지 보여 준다."""
        n = self.ck_cfg()["test_min"]
        self.ck_test_h.setText(f"먼저 {n}분만 시험해 보세요")
        self.ck_test_b.setText(f"▶ {n}분 시험 ▾")
        self.ck_test_l.setText(f"단추를 누르면 시험 시간을 고를 수 있어요. 이 칸에서 고른 폰 화면이 켜지고 릴스가 넘어가면 성공이에요. 고른 시간(지금 {n}분)이 지나면 스스로 꺼져요.")
        on = [s for s in self.s.get("phones", {}) if self.ck_is_on(s)]
        live = [self.phone_name(s) for s in on if self.ck_live(s)]
        off = [self.phone_name(s) for s in on if not self.ck_live(s)]
        text = f"📱 이번 대상: <b>{', '.join(live) or '없음 (켜져 있고 연결된 폰이 없어요)'}</b><br>🎯 카테고리: <b>{self.ck_topic_name()}</b>"
        self.ck_target.setText(text + (f"<br>⚠️ 연결 안 돼 빠지는 폰: {', '.join(off)}" if off else ""))

    def ck_refresh(self):
        self.ck_draw()
        self.ck_scan()

    def ck_scan(self):
        """연결 상태를 뒤에서 살펴 바뀌었을 때만 폰 목록을 다시 그린다."""
        if self.ck_scanning:
            return
        self.ck_scanning = True

        def done(r):
            self.ck_scanning = False
            self.ck_set_states(r or {})
        self.run_bg(lambda say: phone.states(), done)

    def ck_set_states(self, states):
        if states != self.ck_states:
            self.ck_states = states
            self.ck_draw_phones()

    def ck_check(self):
        """시작 직전에 연결을 바로 확인한다."""
        try:
            now = phone.states()
        except phone.PhoneError as exc:
            self.ck_say(f"❌ {exc}")
            now = {}
        self.ck_set_states(now)

    def ck_offline_msg(self, names) -> str:
        live = [self.phone_name(s) for s in self.s.get("phones", {}) if self.ck_live(s)]
        return (f"«{', '.join(names)}» 이(가) 컴퓨터에 연결돼 있지 않아 시작하지 않았어요. " +
                (f"지금 연결된 폰: {', '.join(live)}" if live else "지금 연결된 등록 폰이 없어요. 케이블을 꽂아 주세요."))

    def ck_phone(self, serial, on):
        self.ck_cfg()["phones"][serial] = {"on": on}
        if not on:                              # 끄면 돌고 있던 것도 바로 멈춘다
            self.ck_now_set.discard(serial)
            self.ck_queue = [x for x in self.ck_queue if x[1] != serial]
            if serial in self.ck_runs:
                self.ck_runs[serial][1].halt = True
                self.ck_say(f"{self.phone_name(serial)} 스위치를 꺼서 멈추는 중")
        self.ck_changed()

    def ck_set(self, key, val):
        self.ck_cfg()[key] = val
        self.ck_changed()

    def ck_changed(self):
        save_settings(self.s)
        self.ck_day = ""                       # 돌고 있으면 오늘 남은 계획을 새 설정으로 다시 짠다
        self.ck_draw()
        self.sched_changed("cookie")

    def ck_save(self):
        c = self.ck_cfg()
        sh, sm = num(self.ck_sh.text(), 7, 0, 23), num(self.ck_sm.text(), 0, 0, 59)
        eh, em = num(self.ck_eh.text(), 23, 0, 23), num(self.ck_em.text(), 30, 0, 59)
        n1, n2 = num(self.ck_n1.text(), 2, 1, 10), num(self.ck_n2.text(), 4, 1, 10)
        m1, m2 = num(self.ck_m1.text(), 18, 3, 120), num(self.ck_m2.text(), 32, 3, 120)
        c.update(start=f"{sh:02d}:{sm:02d}", end=f"{eh:02d}:{em:02d}", per_day=[min(n1, n2), max(n1, n2)], minutes=[min(m1, m2), max(m1, m2)],
                 parallel=num(self.ck_par.text(), 3, 1, 10))
        self.ck_changed()

    def ck_fix_ok(self, times: list[str]) -> str:
        gap = self.ck_cfg()["minutes"][1] + 15
        mins = sorted(int(t[:2]) * 60 + int(t[3:]) for t in times)
        for a, b in zip(mins, mins[1:]):
            if b - a <= gap:
                return f"회차 사이는 «한 번 길이 + 15분»({gap}분)보다 넘게 띄워 주세요."
        return ""

    def ck_fix_save(self):
        times = []
        for i in range(self.ck_fix_box.count()):
            edits = self.ck_fix_box.itemAt(i).widget().findChildren(QLineEdit)
            times.append(f"{num(edits[0].text(), 9, 0, 23):02d}:{num(edits[1].text(), 0, 0, 59):02d}")
        why = self.ck_fix_ok(times)
        self.ck_fix_msg.setText(("⚠️ " + why) if why else "")
        if not why:
            self.ck_cfg()["fixed"] = sorted(times)
            self.ck_changed()

    def ck_fix_add(self):
        c = self.ck_cfg()
        if len(c["fixed"]) >= 10:
            self.ck_fix_msg.setText("회차는 10개까지예요.")
            return
        last = max((int(t[:2]) * 60 + int(t[3:]) for t in c["fixed"]), default=8 * 60)
        nxt = min(23 * 60 + 59, last + c["minutes"][1] + 30)
        times = c["fixed"] + [f"{nxt // 60:02d}:{nxt % 60:02d}"]
        why = self.ck_fix_ok(times)
        if why:
            self.ck_fix_msg.setText("⚠️ 오늘 안에 더 넣을 자리가 없어요. " + why)
            return
        c["fixed"] = sorted(times)
        self.ck_changed()

    def ck_fix_del(self, i):
        self.ck_cfg()["fixed"].pop(i)
        self.ck_changed()

    def ck_say(self, msg):
        color = "#22C55E" if msg.startswith(("끝", "✅")) or " 끝:" in msg else ("#F87171" if ("❌" in msg or "못" in msg) else "")
        safe = (stamp() + msg).replace("&", "&amp;").replace("<", "&lt;")
        self.ck_log.appendHtml(f'<span style="color:{color}">{safe}</span>' if color else safe)
        CK_LOG.parent.mkdir(parents=True, exist_ok=True)        # 화면 기록은 끄면 사라지므로 파일에도 남긴다
        if CK_LOG.is_file() and CK_LOG.stat().st_size > 1_000_000:
            CK_LOG.replace(CK_LOG.with_name("쿠키작업_기록_지난것.txt"))
        with CK_LOG.open("a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")

    def ck_toggle(self):
        if self.s.get("cookie_auto"):
            self.ck_stop_all()
        else:
            self.ck_start()

    def ck_start(self, now: bool = False, quiet: bool = False) -> tuple[bool, str]:
        on = [s for s in self.s.get("phones", {}) if self.ck_is_on(s)]
        if not on:
            msg = "쿠키작업을 켠 등록 폰이 없어요"
            if not quiet:
                QMessageBox.information(self, "쿠키작업", msg + ". «📱 폰 연결»에서 등록하고 스위치를 켜 주세요.")
            return False, msg
        if self.s.get("cookie_auto") and not now:
            return True, "쿠키작업이 이미 돌고 있어요"
        self.ck_check()
        live = [s for s in on if self.ck_live(s)]
        if not live:
            msg = self.ck_offline_msg([self.phone_name(s) for s in on])
            self.ck_say("❌ " + msg)
            if not quiet:
                QMessageBox.information(self, "쿠키작업", msg)
            return False, msg
        if now:
            self.ck_now_set = {s for s in live if s not in self.ck_runs}
        self.s["cookie_auto"] = True
        save_settings(self.s)
        self.ck_day = ""
        self.ck_say("쿠키작업 시작" + (f" — 지금 바로: {', '.join(self.phone_name(s) for s in live)}" if now else ""))
        self.cookie_tick()
        self.ck_draw()
        return True, "쿠키작업을 시작했어요"

    def ck_stop_all(self):
        self.s["cookie_auto"] = False
        save_settings(self.s)
        self.ck_queue = []
        self.ck_now_set.clear()
        for _th, wk in self.ck_runs.values():
            wk.halt = True
        self.ck_say("쿠키작업 멈춤")
        self.ck_draw()

    def ck_show_next(self):
        if not self.s.get("cookie_auto"):
            self.ck_plan_l.setText("쿠키작업이 꺼져 있어요.")
            return
        nxt = self.ck_queue[0] if self.ck_queue else None
        now_run = ", ".join(self.phone_name(s) for s in self.ck_runs)
        self.ck_plan_l.setText(("지금 도는 폰: " + now_run + " · " if now_run else "") +
                               (f"다음 차례: {self.phone_name(nxt[1])} " + time.strftime("%H:%M", time.localtime(nxt[0])) if nxt else "오늘 차례는 끝났어요."))

    def ck_test_menu(self):
        """시험 단추 → 시간 고르기 → 바로 시작."""
        m = QMenu(self)
        cur = self.ck_cfg()["test_min"]
        for n in (2, 5, 10, 15):
            m.addAction(f"{'✓ ' if n == cur else ''}{n}분 시험", lambda n=n: self.ck_test_go(n))
        m.addSeparator()
        m.addAction(f"{'' if cur in (2, 5, 10, 15) else f'✓ {cur}분 · '}직접 입력…", self.ck_test_ask)
        m.setMinimumWidth(self.ck_test_b.width())
        m.setAttribute(Qt.WA_DeleteOnClose)
        self.ck_menu = m
        m.popup(self.ck_test_b.mapToGlobal(self.ck_test_b.rect().bottomLeft()))

    def ck_test_ask(self):
        n, ok = QInputDialog.getInt(self, "시험 시간", "몇 분 동안 시험할까요? (1~60분)", self.ck_cfg()["test_min"], 1, 60)
        if ok:
            self.ck_test_go(n)

    def ck_test_go(self, minutes):
        serial = self.ck_pick.currentData()     # 연결을 다시 살피기 전에 «화면에 보이는» 폰으로 정한다
        self.ck_cfg()["test_min"] = minutes
        save_settings(self.s)
        self.ck_show_target()
        self.cookie_test(serial, minutes)

    def cookie_test(self, serial, minutes, quiet=False) -> tuple[bool, str]:
        """짧은 시험. 연결 안 된 폰이면 시작하지 않는다(다른 폰으로 바꾸지도 않는다)."""
        if not serial:
            msg = "등록한 폰이 없어요. «📱 폰 연결»을 먼저 해 주세요."
        else:
            self.ck_check()
            msg = "" if self.ck_live(serial) else self.ck_offline_msg([self.phone_name(serial)])
        if not msg and serial in self.ck_runs:
            msg = f"{self.phone_name(serial)} 은(는) 이미 돌아가는 중이에요."
        if msg:
            self.ck_say("❌ " + msg)
            if not quiet:
                QMessageBox.information(self, "쿠키작업", msg)
            return False, msg
        self.cookie_run(serial, minutes, True, test=True)
        return True, f"«{self.phone_name(serial)}» 로 {minutes}분 시험을 시작했어요"

    def cookie_run(self, serial, minutes, force, test=False):
        if serial in self.ck_runs:
            self.ck_say(f"{self.phone_name(serial)} 은(는) 이미 돌아가는 중이에요.")
            return
        self.ck_say(f"{self.phone_name(serial)} {'시험 ' if test else ''}시작 ({minutes:.0f}분 · {self.ck_topic_name()})")
        th = QThread()
        wk = CookieWorker(serial, minutes, force, self.s.get("phones", {}).get(serial, {}).get("pin", ""), self.ck_topic_words())
        wk.moveToThread(th)
        th.started.connect(wk.run)
        wk.log.connect(self.ck_wlog)
        wk.done.connect(self.cookie_done)
        if test:
            self.ck_tests.add(serial)
        self.ck_runs[serial] = (th, wk)
        th.start()
        self.ck_show_next()

    def ck_wlog(self, serial, msg):
        self.ck_say(f"{self.phone_name(serial)} {msg}")

    def cookie_done(self, serial, msg):
        test = serial in self.ck_tests
        self.ck_tests.discard(serial)
        th, wk = self.ck_runs.pop(serial)
        th.quit()
        th.wait()
        if msg == phone.IN_USE and self.s.get("cookie_auto") and not wk.halt:
            later = time.time() + random.uniform(15, 40) * 60
            self.ck_queue.append((later, serial, random.uniform(*self.ck_cfg()["minutes"])))
            self.ck_queue.sort()
            self.ck_say(f"{self.phone_name(serial)} {msg} — " + time.strftime("%H:%M", time.localtime(later)) + " 로 미뤘어요")
        else:
            self.ck_say(f"{self.phone_name(serial)} {msg}")
        if wk.halt:
            self.ck_say(f"{self.phone_name(serial)} 직접 멈춰서 정한 시간 전에 끝났어요")
        if test and msg.startswith("끝") and not wk.halt:
            self.s["cookie_tested"] = True
            save_settings(self.s)
        self.ck_show_next()
        if self.ck_now_set:                     # 동시에 돌릴 폰 수가 차서 기다리던 «지금 바로» 폰
            self.cookie_tick()

    def cookie_tick(self):
        if self.stack.currentWidget() is self.cookie_pg:
            self.ck_scan()
        if not self.s.get("cookie_auto"):
            return
        c = self.ck_cfg()
        today = time.strftime("%Y-%m-%d")
        if self.ck_day != today:
            self.ck_day = today
            self.ck_check()
            on = [s for s in self.s.get("phones", {}) if self.ck_is_on(s)]
            serials = [s for s in on if self.ck_live(s)]
            off = [self.phone_name(s) for s in on if not self.ck_live(s)]
            self.ck_now_set &= set(serials)
            if off:
                self.ck_say("❌ 연결 안 된 폰은 오늘 계획에서 뺐어요: " + ", ".join(off))
            h = lambda t: int(t[:2]) + int(t[3:]) / 60  # noqa: E731
            lt = time.localtime()
            start = max(h(c["start"]), lt.tm_hour + lt.tm_min / 60 + 0.05)     # 오늘은 지금 이후로만 잡는다
            plan = phone.plan_day(serials, tuple(c["per_day"]), start, max(start, h(c["end"])), tuple(c["minutes"]),
                                  c["fixed"] if c["mode"] == "fixed" else None, c["parallel"])
            self.ck_queue = [x for x in plan if x[0] > time.time() - 60]
            by = {}
            for t, s, m in self.ck_queue:
                by.setdefault(s, []).append(time.strftime("%H:%M", time.localtime(t)) + f"({m:.0f}분)")
            self.ck_say("오늘 계획: " + ("; ".join(f"{self.phone_name(s)} " + ",".join(v) for s, v in by.items()) or "남은 차례 없음"))
        now = time.time()
        for s in self.ck_now_set:               # «지금 바로» 폰은 저마다 첫 회차를 지금으로 당긴다(오늘 남은 차례가 없으면 새로 만든다)
            first = next((x for x in self.ck_queue if x[1] == s), None)
            if first:
                self.ck_queue.remove(first)
            self.ck_queue.append((min(now, first[0]) if first else now, s, first[2] if first else random.uniform(*c["minutes"])))
        self.ck_queue.sort()
        for item in list(self.ck_queue):
            if item[0] > now or len(self.ck_runs) >= c["parallel"]:
                continue
            if item[1] in self.ck_runs:
                continue
            self.ck_queue.remove(item)
            self.cookie_run(item[1], item[2], item[1] in self.ck_now_set)     # 직접 눌러 시작한 회차는 «쓰는 중»이어도 미루지 않는다
            self.ck_now_set.discard(item[1])
        self.ck_show_next()

    # ---------- 업데이트 ----------
    def run_update(self, apply, manual=False):
        if getattr(self, "upd_thread", None):
            return
        self.upd_manual = manual
        self.upd_btn.setEnabled(False)
        self.upd_thread = QThread()
        self.upd_worker = UpdWorker(apply)
        self.upd_worker.moveToThread(self.upd_thread)
        self.upd_thread.started.connect(self.upd_worker.run)
        self.upd_worker.done.connect(self.update_done)
        self.upd_thread.start()

    def do_update(self):
        if self.ck_runs or self.busy or self.pu_running or self.pc_running:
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
            self.upd_btn.setText("v" + ver_now)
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
        self.upd_btn.setText(f"🔔 새 버전 받기 ({n})" if n else "v" + ver_now)
        self.upd_btn.setToolTip(f"지금 버전: {ver_now}")
        if self.upd_manual and not n:
            QMessageBox.information(self, "업데이트", f"이미 최신 버전이에요.\n({ver_now})")


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)
    app.setFont(QFont(_UI_FONT, 12))
    w = Main()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
