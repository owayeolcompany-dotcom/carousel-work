"""⏰ 자동 시작 — 정해 둔 시각에 캐러셀 만들기·쿠키작업·폰 업로드·PC 업로드·원클릭을 알아서 시작한다 (설명서 12장).

같은 «⏰ 자동 시작» 칸이 각 화면 아래에도 있고, 어디서 바꿔도 같은 데이터다.
"""
from __future__ import annotations

import ctypes
import datetime as dt
import os
import sys
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QComboBox, QFrame, QGridLayout, QHBoxLayout, QMessageBox, QPushButton, QVBoxLayout, QWidget

from .common import (G, button, card, clear, col, label, note, num, page, pill, row, save_settings, set_pill, small_edit,
                     term, toggle)

KINDS = {"oneclick": "🚀 원클릭", "make": "🖼️ 캐러셀 만들기", "cookie": "🍪 쿠키작업", "phone_up": "📤 폰 업로드",
         "pc_up": "🖥️ PC 업로드"}
UPLOADS = ("oneclick", "phone_up", "pc_up")
DAYS = "월화수목금토일"
MAX_TIMES = 12
RETRY_MIN = 30


def next_run(cfg: dict, now: float | None = None) -> float | None:
    """다음 시작 시각 (켜져 있고 시각이 있을 때)."""
    if not cfg.get("on") or not cfg.get("times"):
        return None
    base = dt.datetime.fromtimestamp(now or time.time())
    for d in range(8):
        day = base + dt.timedelta(days=d)
        if day.weekday() not in cfg["days"]:
            continue
        for t in sorted(cfg["times"]):
            hh, mm = map(int, t.split(":"))
            ts = day.replace(hour=hh, minute=mm, second=0, microsecond=0).timestamp()
            if ts > (now or time.time()) and ts > cfg.get("armed", 0):
                return ts
    return None


def when_text(ts: float | None) -> str:
    if not ts:
        return "없음"
    d = dt.datetime.fromtimestamp(ts)
    diff = (d.date() - dt.date.today()).days
    day = {0: "오늘", 1: "내일", 2: "모레"}.get(diff, f"{d.month}월 {d.day}일")
    return f"{day} {d:%H:%M}"


def summary(cfg: dict) -> str:
    if not cfg.get("on"):
        return "꺼져 있어요."
    days = cfg["days"]
    dtxt = "매일" if len(days) == 7 else "·".join(DAYS[i] for i in sorted(days)) + "요일"
    times = ", ".join(sorted(cfg["times"])) or "시각 없음"
    extra = " + 프로그램을 켤 때" if cfg.get("launch") else ""
    return f"{dtxt} {times}{extra} · 다음: {when_text(next_run(cfg))}"


class SchedCard(QFrame):
    """⏰ 자동 시작 칸 하나 (compact=True 면 접었다 펼 수 있음)."""

    def __init__(self, main, kind: str, compact: bool = True):
        super().__init__()
        self.main, self.kind, self.compact = main, kind, compact
        self.open = not compact
        self.setObjectName("card")
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(22, 18, 22, 18)
        self.v.setSpacing(10)
        self.render()

    def render(self):
        m, k = self.main, self.kind
        cfg = m.sched_cfg(k)
        clear(self.v)
        title = ("⏰ 자동 시작" if self.compact else f"⏰ {KINDS[k]} 자동 시작")
        head = QHBoxLayout()
        head.addWidget(label(title, "h2"))
        head.addWidget(pill("켜짐", "ok") if cfg["on"] else pill("꺼짐", "off"))
        head.addStretch(1)
        sw = toggle("", cfg["on"], lambda on: m.sched_switch(k, on, self))
        head.addWidget(sw)
        self.v.addLayout(head)
        s = QHBoxLayout()
        s.addWidget(label(summary(cfg), "sub"), 1)
        if self.compact:
            b = button("접기 ▲" if self.open else "펼치기 ▼", self.flip)
            b.setObjectName("link")
            s.addWidget(b)
        self.v.addLayout(s)
        if not self.open:
            return
        what = QHBoxLayout()
        what.addWidget(label("👉 <b>그 시각에</b>: " + m.sched_what(k)), 1)
        go = button("바꾸러 가기 →", lambda: m.sched_goto(k))
        go.setObjectName("link")
        what.addWidget(go)
        self.v.addLayout(what)
        self.v.addWidget(label("시작할 시각 여러 개 넣을 수 있어요 · 시는 0~23 (오후 3시 = 15)", "small"))
        if not cfg["times"]:
            self.v.addWidget(label("아직 넣은 시각이 없어요. «+ 시각 추가»를 눌러 주세요.", "small"))
        for i, t in enumerate(sorted(cfg["times"])):
            hh, mm = t.split(":")
            eh, em = small_edit(int(hh), 60), small_edit(mm, 60)
            r = QHBoxLayout()
            r.addWidget(label(f"{i + 1}", "h3"))
            r.addWidget(eh)
            r.addWidget(label("시", "sub"))
            r.addWidget(em)
            r.addWidget(label("분", "sub"))
            rm = button("지우기", lambda t=t: m.sched_time(k, t, None))
            rm.setObjectName("danger")
            r.addWidget(rm)
            r.addStretch(1)
            for e in (eh, em):
                e.editingFinished.connect(lambda t=t, a=eh, b=em: m.sched_time(k, t, f"{num(a.text(), 0, 0, 23):02d}:{num(b.text(), 0, 0, 59):02d}"))
            self.v.addLayout(r)
        add = button("+ 시각 추가", lambda: m.sched_time(k, None, "09:00"))
        add.setEnabled(len(cfg["times"]) < MAX_TIMES)
        self.v.addWidget(add)
        self.v.addWidget(label("요일 색이 칠해진 요일에만 돌아요", "small"))
        chips = QHBoxLayout()
        for i, d in enumerate(DAYS):
            c = QPushButton(d)
            c.setObjectName("chip")
            c.setCheckable(True)
            c.setChecked(i in cfg["days"])
            c.clicked.connect(lambda _=False, i=i: m.sched_day(k, i))
            chips.addWidget(c)
        every = QPushButton("매일")
        every.setObjectName("chip")
        every.setCheckable(True)
        every.setChecked(len(cfg["days"]) == 7)
        every.clicked.connect(lambda _=False: m.sched_day(k, -1))
        chips.addWidget(every)
        chips.addStretch(1)
        self.v.addLayout(chips)
        if k == "make":
            cnt = small_edit(cfg["count"])
            cnt.editingFinished.connect(lambda: m.sched_set(k, count=num(cnt.text(), 4, 1, 20)))
            self.v.addWidget(row(label("한 번에 몇 편 만들까요?", "h3"), cnt, label("편 (숫자를 적어요 · 1~20)", "small"), stretch=True))
            tp = QComboBox()
            tp.addItem("지금 자동제작 설정", "")
            for t in m.topics():
                tp.addItem("📚 " + t["name"], t["name"])
            tp.setCurrentIndex(max(0, tp.findData(cfg.get("topic", ""))))
            tp.currentIndexChanged.connect(lambda _: m.sched_set(k, topic=tp.currentData()))
            self.v.addWidget(row(label("어떤 주제로 만들까요?", "h3"), tp, stretch=True))
        self.v.addWidget(toggle("프로그램을 켤 때도 시작 (켜고 1분 뒤에)", cfg.get("launch"),
                                lambda on: m.sched_set(k, launch=on)))
        last = cfg.get("last") or "아직 자동으로 시작한 적이 없어요."
        bottom = QHBoxLayout()
        bottom.addWidget(label(last, "small"), 1)
        if self.compact:
            all_ = button("자동 시작 전체 보기 →", lambda: m.nav_to("sched"))
            all_.setObjectName("link")
            bottom.addWidget(all_)
        self.v.addLayout(bottom)

    def flip(self):
        self.open = not self.open
        self.render()


class SchedMixin:
    # ---------- 데이터 ----------
    def sched_root(self) -> dict:
        r = self.s.setdefault("sched", {})
        r.setdefault("login_start", False)
        r.setdefault("no_sleep", True)
        r.setdefault("log", [])
        return r

    def sched_cfg(self, kind: str) -> dict:
        c = self.sched_root().setdefault(kind, {})
        c.setdefault("on", False)
        c.setdefault("times", [])
        c.setdefault("days", list(range(7)))
        c.setdefault("launch", False)
        c.setdefault("armed", 0)
        c.setdefault("fired", [])
        if kind == "make":
            c.setdefault("count", 4)
            c.setdefault("topic", "")
        return c

    def sched_card(self, kind: str, compact: bool = True) -> SchedCard:
        c = SchedCard(self, kind, compact)
        self.__dict__.setdefault("sched_cards", {}).setdefault(kind, []).append(c)
        return c

    def sched_changed(self, kind: str):
        save_settings(self.s)
        for c in self.__dict__.get("sched_cards", {}).get(kind, []):
            c.render()
        self.sched_status()

    def sched_switch(self, kind: str, on: bool, src=None):
        cfg = self.sched_cfg(kind)
        if on and not cfg["times"] and not cfg.get("launch"):
            QMessageBox.information(self, "자동 시작", "시작할 시각을 먼저 넣어 주세요 («+ 시각 추가»).")
            self.sched_changed(kind)
            return
        if on and kind in UPLOADS and not cfg["on"]:
            if QMessageBox.question(self, "📤 진짜로 올라가요",
                                    f"{KINDS[kind]} 자동 시작을 켜면 그 시각이 되었을 때 확인 창 없이 실제 인스타그램 계정에 "
                                    "게시물이 올라가요. 켤까요?") != QMessageBox.Yes:
                self.sched_changed(kind)
                return
        cfg["on"] = on
        cfg["armed"] = time.time()
        self.sched_changed(kind)

    def sched_time(self, kind: str, old: str | None, new: str | None):
        cfg = self.sched_cfg(kind)
        times = [t for t in cfg["times"] if t != old]
        if new and new not in times and len(times) < MAX_TIMES:
            times.append(new)
        cfg["times"] = sorted(times)
        cfg["armed"] = time.time()          # 넣거나 고치기 전에 이미 지난 시각은 돌지 않는다
        if not cfg["times"] and not cfg.get("launch"):
            cfg["on"] = False
        self.sched_changed(kind)

    def sched_day(self, kind: str, i: int):
        cfg = self.sched_cfg(kind)
        if i < 0:
            cfg["days"] = [] if len(cfg["days"]) == 7 else list(range(7))
        else:
            cfg["days"] = sorted(set(cfg["days"]) ^ {i})
        self.sched_changed(kind)

    def sched_set(self, kind: str, **kw):
        self.sched_cfg(kind).update(kw)
        self.sched_changed(kind)

    def sched_what(self, kind: str) -> str:
        if kind == "make":
            c = self.sched_cfg("make")
            t = c.get("topic")
            return f"캐러셀 {c['count']}편을 만들어요(올리지는 않아요) · 주제: " + (f"📚 {t}" if t else "지금 자동제작 설정")
        if kind == "cookie":
            on = [s for s, p in self.ck_cfg()["phones"].items() if p.get("on")]
            return f"쿠키작업을 켠 폰 {len(on)}대로, «쿠키작업» 화면에 정해 둔 대로 돌아요(이미 돌고 있으면 그대로 둬요)"
        if kind == "phone_up":
            u = self.up_cfg()
            names = [self.phone_name(s) for s in u["phones"]]
            per = u["per"]
            return (f"«폰 업로드» 화면에서 고른 폰 {len(names)}대({', '.join(names) or '없음'})에 "
                    + (f"{per}편씩" if per else "안 올린 것 전부를 나눠서") + " 올려요")
        if kind == "pc_up":
            p = self.pc_cfg()
            names = [a["name"] for a in p["accounts"] if a["id"] in p["checked"]]
            return (f"«PC 업로드» 화면에서 고른 계정 {len(names)}개({', '.join(names) or '없음'})에 "
                    + (f"{p['per']}편씩" if p["per"] else "안 올린 것 전부를 나눠서") + " 올려요")
        if kind == "oneclick":
            o = self.oc_cfg()
            n = len(o["phones"])
            tps = {o["topics"].get(s, "") for s in o["phones"]}
            return f"«원클릭» 화면에서 고른 폰 {n}대 × {o['per']}편 = {n * o['per']}편을 만들어 바로 올려요" + \
                (f" · 주제 {len(tps)}가지" if len(tps) > 1 else "")
        return ""

    def sched_goto(self, kind: str):
        self.nav_to({"make": "auto", "cookie": "cookie", "phone_up": "phone_up", "pc_up": "pc_up",
                     "oneclick": "oneclick"}[kind])

    # ---------- 화면 ----------
    def build_sched(self):
        r = self.sched_root()
        self.sc_count = pill("", "ok")
        head = QHBoxLayout()
        head.addWidget(label("먼저 알아 두세요", "h2"))
        head.addStretch(1)
        head.addWidget(self.sc_count)
        tips = note("⏰ <b>이 프로그램이 켜져 있는 동안만</b> 돌아요. 창을 닫으면 자동 시작도 멈춰요(컴퓨터도 켜 둬야 해요).<br>"
                    "📤 폰 업로드·PC 업로드·원클릭은 그 시각이 되면 <b>확인 창 없이 진짜로 인스타그램에 올려요.</b><br>"
                    "📱 그 시각에 연결이 끊긴 폰은 빼고, <b>연결된 폰만으로</b> 돌아요.<br>"
                    "⏳ 그 시각에 다른 작업이 돌고 있어서 시작하지 못하면 <b>30분 동안 1분마다</b> 다시 해 보고, 그래도 안 되면 그 회차는 건너뛰어요.<br>"
                    "👉 무엇을 돌릴지는 <b>각 화면에서 마지막으로 고른 값 그대로</b>예요. 아래 칸마다 «그 시각에» 줄에 적혀 있어요.", "warn")
        t1 = toggle("컴퓨터를 켜면 이 프로그램도 같이 켜기 (윈도우에 로그인하면 이 프로그램이 같이 켜져요)", r["login_start"],
                    self.sched_login_start)
        t2 = toggle("자동 시작을 켜 둔 동안 컴퓨터가 절전으로 들어가지 않게 하기 (권장 — 절전에 들어가면 자동 시작도 멈춰요)",
                    r["no_sleep"], lambda on: (r.update(no_sleep=on), self.sched_changed("make")))
        first = card(head, tips, t1, t2)
        self.sc_log = term(260)
        refresh = button("↻ 새로고침", self.sched_show_log)
        logc = card(row(label("자동 시작 기록", "h2"), refresh, stretch=False), self.sc_log)
        left = col(self.sched_card("oneclick", False), self.sched_card("make", False), self.sched_card("cookie", False), spacing=16)
        right = col(self.sched_card("phone_up", False), self.sched_card("pc_up", False), logc, spacing=16)
        cols = QHBoxLayout()
        cols.setSpacing(16)
        cols.addWidget(left, 1)
        cols.addWidget(right, 1)
        self.sc_timer = QTimer(self)
        self.sc_timer.timeout.connect(self.sched_tick)
        self.sc_timer.start(20000)
        self.sc_wait: dict[str, float] = {}
        QTimer.singleShot(60000, self.sched_launch)
        QTimer.singleShot(500, self.sched_status)
        return page(label("⏰ 자동 시작", "h1"),
                    label("시각을 정해 두면 그 시각에 단추를 안 눌러도 시작해요. 작업마다 따로 켜고 시각도 따로 정해요.", "sub"),
                    first, cols)

    def sched_refresh(self):
        for cards in self.__dict__.get("sched_cards", {}).values():
            for c in cards:
                c.render()
        self.sched_show_log()

    def sched_show_log(self):
        self.sc_log.setPlainText("\n".join(reversed(self.sched_root()["log"][-300:])))

    def sched_status(self):
        n = sum(1 for k in KINDS if self.sched_cfg(k)["on"])
        if hasattr(self, "sc_count"):
            set_pill(self.sc_count, f"켜 둔 자동 시작 {n}개", "ok" if n else "off")
        b = getattr(self, "nav_btns", {}).get("sched")
        if b:
            b.setText("⏰  자동 시작" + ("   🟢" if n else ""))
        if os.name == "nt":   # 자동 시작이 하나라도 켜져 있으면 절전 막기 (화면만 꺼지는 것은 괜찮음)
            es = 0x80000000 | (0x00000001 if n and self.sched_root()["no_sleep"] else 0)
            ctypes.windll.kernel32.SetThreadExecutionState(es)

    def sched_login_start(self, on: bool):
        r = self.sched_root()
        if os.name != "nt":
            r["login_start"] = False
            save_settings(self.s)
            if on:
                QMessageBox.information(self, "자동 시작", "컴퓨터를 켤 때 같이 켜기는 윈도우에서만 돼요. 맥은 «시스템 설정 → 일반 → 로그인 항목»에 "
                                        "«인스타 캐러셀»을 넣어 주세요.")
            return
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE)
            if on:
                pyw = Path(sys.executable).with_name("pythonw.exe")
                exe = pyw if pyw.is_file() else Path(sys.executable)
                app = Path(__file__).resolve().parent.parent / "app.py"
                winreg.SetValueEx(key, "InstaAutoStudio", 0, winreg.REG_SZ, f'"{exe}" "{app}"')
            else:
                import contextlib
                with contextlib.suppress(FileNotFoundError):    # 원래 없으면 지울 것도 없다 (없는 게 바라는 상태)
                    winreg.DeleteValue(key, "InstaAutoStudio")
            winreg.CloseKey(key)
        except OSError as exc:
            QMessageBox.warning(self, "자동 시작", "윈도우 시작 프로그램에 넣지 못했어요: " + str(exc))
            return
        r["login_start"] = on
        save_settings(self.s)

    def sched_log(self, msg: str):
        r = self.sched_root()
        r["log"] = (r["log"] + [time.strftime("%m-%d %H:%M ") + msg])[-300:]
        save_settings(self.s)
        if hasattr(self, "sc_log"):
            self.sched_show_log()

    # ---------- 시각 확인 ----------
    def sched_tick(self):
        now = time.time()
        today = dt.date.today()
        for kind in KINDS:
            cfg = self.sched_cfg(kind)
            if not cfg["on"]:
                continue
            if today.weekday() not in cfg["days"]:
                continue
            for t in cfg["times"]:
                hh, mm = map(int, t.split(":"))
                ts = dt.datetime.combine(today, dt.time(hh, mm)).timestamp()
                key = f"{today} {t}"
                if ts > now or ts <= cfg["armed"] or key in cfg["fired"] or now - ts > (RETRY_MIN + 2) * 60:
                    continue
                self.sched_try(kind, key, ts, f"정한 시각 {t}")

    def sched_launch(self):
        for kind in KINDS:
            cfg = self.sched_cfg(kind)
            if cfg["on"] and cfg.get("launch"):
                self.sched_try(kind, f"launch {time.strftime('%Y-%m-%d %H:%M')}", time.time(), "프로그램을 켤 때", retry=True)

    def sched_try(self, kind: str, key: str, ts: float, why: str, retry: bool = False):
        cfg = self.sched_cfg(kind)
        busy = self.busy_reason(kind)
        if busy:
            if key not in self.sc_wait:
                self.sc_wait[key] = ts
                self.sched_log(f"[{KINDS[kind][2:]}] ⏳ 지금은 시작하지 못했어요 ({why}): {busy} — 30분 동안 1분마다 다시 해 봐요")
            if time.time() - ts >= RETRY_MIN * 60:
                cfg["fired"] = (cfg["fired"] + [key])[-60:]
                self.sc_wait.pop(key, None)
                cfg["last"] = time.strftime("%m-%d %H:%M ") + f"건너뜀 ({why}): {busy}"
                self.sched_log(f"[{KINDS[kind][2:]}] ⏭ 건너뛰었어요 ({why}): 30분 동안 {busy}")
                self.sched_changed(kind)
            elif retry:
                QTimer.singleShot(60000, lambda: self.sched_try(kind, key, ts, why, True))
            return
        ok, what = self.sched_start(kind)
        cfg["fired"] = (cfg["fired"] + [key])[-60:]
        self.sc_wait.pop(key, None)
        cfg["last"] = time.strftime("%m-%d %H:%M ") + (f"자동으로 시작했어요 ({why})" if ok else f"시작하지 못했어요 ({why}): {what}")
        self.sched_log(f"[{KINDS[kind][2:]}] " + (f"▶ 자동 시작 ({why}) — {what}" if ok else f"❌ 시작하지 못했어요 ({why}): {what}"))
        self.sched_changed(kind)

    def busy_reason(self, kind: str) -> str:
        making = getattr(self, "busy", False)
        pu = getattr(self, "pu_running", False)
        pc = getattr(self, "pc_running", False)
        oc = getattr(self, "oc_running", False)
        if kind == "cookie":
            return ""
        if kind in ("make", "oneclick") and making:
            return "캐러셀 만들기가 이미 돌고 있어요"
        if kind in ("phone_up", "pc_up", "oneclick") and (pu or pc):
            return "업로드가 이미 돌고 있어요"
        if oc:
            return "원클릭이 돌고 있어요"
        return ""

    def sched_start(self, kind: str) -> tuple[bool, str]:
        if kind == "make":
            c = self.sched_cfg("make")
            return self.make_auto(c["count"], c.get("topic", ""), show=False)
        if kind == "cookie":
            return self.ck_start(now=False, quiet=True)
        if kind == "phone_up":
            return self.pu_start(auto=True)
        if kind == "pc_up":
            return self.pc_start(auto=True)
        if kind == "oneclick":
            return self.oc_start(auto=True)
        return False, "알 수 없는 작업"
