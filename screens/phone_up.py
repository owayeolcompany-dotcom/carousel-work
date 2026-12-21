"""📤 폰 업로드 — 만든 캐러셀·릴스를 폰의 인스타그램 앱으로 올린다 (설명서 9장)."""
from __future__ import annotations

import random
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QVBoxLayout, QWidget)

from studio import phone, phoneup, pipeline, posts

from .common import (G, button, card, clear, col, label, note, num, page, row, save_settings, seg, small_edit, stamp, term,
                     toggle)

COLORS = ["#7C3AED", "#F97316", "#0EA5E9", "#16A34A", "#DB2777", "#CA8A04", "#0D9488", "#6366F1", "#DC2626", "#65A30D"]
REC = {"rest": [2, 7], "way": "together", "gap": [15, 40]}


def thumb(post: posts.Post, w: int = 150, h: int = 188) -> QPixmap:
    src = post.cover
    if post.reels:
        from . import add_post
        src = add_post.video_frame(post.video)
    pm = QPixmap(str(src)) if src else QPixmap()
    return pm.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation).copy(0, 0, w, h) if not pm.isNull() else pm


class Tile(QFrame):
    """게시물 하나 (표지 · 이번에 올라갈 폰 딱지 · 고르기 원 · 배정 칸)."""

    def __init__(self, post: posts.Post, idx: int, on_click):
        super().__init__()
        self.post, self.idx, self.on_click = post, idx, on_click
        self.setObjectName("tile")
        self.setFixedWidth(170)
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(6)
        self.img = QLabel()
        self.img.setFixedSize(150, 188)
        self.img.setPixmap(thumb(post))
        self.badge = QLabel(self.img)
        self.badge.move(6, 6)
        self.tick = QLabel(self.img)
        self.tick.setFixedSize(26, 26)
        self.tick.move(118, 6)
        self.tick.setAlignment(Qt.AlignCenter)
        v.addWidget(self.img)
        name = label(("🎬 릴스 · " if post.reels else "") + post.name[:22], "small")
        v.addWidget(name)
        self.combo = QComboBox()
        self.combo.setStyleSheet("font-size:14px;min-height:30px;padding:2px 8px;")
        v.addWidget(self.combo)

    def mousePressEvent(self, e):  # noqa: N802 — Qt 이름
        self.on_click(self.idx, bool(e.modifiers() & Qt.ShiftModifier))

    def show_state(self, badge: str, color: str, selected: bool):
        self.badge.setText(badge)
        self.badge.setStyleSheet(f"background:{color};color:white;border-radius:8px;padding:2px 7px;font-size:13px;font-weight:800;")
        self.badge.adjustSize()
        self.tick.setText("✔" if selected else "")
        self.tick.setStyleSheet(f"background:{G if selected else 'rgba(255,255,255,200)'};color:white;border-radius:13px;"
                                f"border:2px solid {G if selected else '#D5D8E1'};font-weight:900;")
        self.setStyleSheet(f"QFrame#tile{{background:white;border:{3 if selected else 1}px solid {G if selected else '#E6E8EF'};"
                           "border-radius:12px;}} QFrame#tile QLabel{background:transparent;}")


class PhoneRun(QObject):
    """여러 폰에 서로 다른 게시물을 나눠 올린다 (동시에 또는 한 대씩 차례로)."""
    log = Signal(str)
    fail = Signal(str, str, str, str)     # 폰 고유번호, 폰 이름, 게시물 폴더, 이유
    ok = Signal(str)
    finished = Signal()

    def __init__(self, assign: dict, names: dict, pins: dict, opts: dict):
        super().__init__()
        self.assign, self.names, self.pins, self.o = assign, names, pins, opts
        self.halt = False

    def start(self):
        threading.Thread(target=self._main, daemon=True).start()

    def _sleep(self, sec: float):
        end = time.time() + sec
        while time.time() < end and not self.halt:
            time.sleep(0.5)

    def _main(self):
        serials = [s for s, v in self.assign.items() if v]
        way = "동시에" if self.o["way"] == "together" else "한 대씩 차례로"
        self.log.emit(f"폰 {len(serials)}대에 나눠 올려요(폰마다 서로 다른 게시물, {way}): "
                      + " · ".join(f"«{self.names[s]}» {len(self.assign[s])}편" for s in serials)
                      + (" — 시험 모드" if self.o["test"] else ""))
        if self.o["way"] == "together":
            ths, delay = [], 0.0
            for i, s in enumerate(serials):
                if i:
                    delay += random.uniform(*self.o["gap"])
                t = threading.Thread(target=self._phone, args=(s, delay), daemon=True)
                t.start()
                ths.append(t)
            for t in ths:
                t.join()
        else:
            for i, s in enumerate(serials):
                if i:
                    self._sleep(random.uniform(*self.o["gap"]))
                if self.halt:
                    break
                self._phone(s, 0)
        self.finished.emit()

    def _phone(self, serial: str, delay: float):
        self._sleep(delay)
        name = self.names[serial]
        todo = self.assign[serial]
        self.log.emit(f"[{name}] 올릴 것 {len(todo)}편")
        fails = 0
        for i, post in enumerate(todo):
            if self.halt:
                break
            try:
                res = phoneup.upload_with_retry(serial, post, pin=self.pins.get(serial, ""), music=self.o["music"],
                                                test=self.o["test"], log=lambda m, n=name: self.log.emit(f"[{n}] {m}"),
                                                stop=lambda: self.halt, tag=name)
            except phoneup.Blocked as exc:
                self.log.emit(f"[{name}] ❌ 실패 {post.name} — {exc} → 이 폰은 여기서 멈춰요")
                self.fail.emit(serial, name, str(post.folder), str(exc))
                break
            except (phoneup.UploadFail, phone.PhoneError) as exc:
                if self.halt:
                    break
                fails += 1
                self.log.emit(f"[{name}] ❌ 실패 {post.name} — {exc}")
                self.fail.emit(serial, name, str(post.folder), str(exc))
                if self.o["test"]:
                    self.log.emit(f"[{name}] 시험 모드라 실패하면 바로 멈춰요")
                    break
                if fails >= 3:
                    self.log.emit(f"[{name}] 3편이 실패해서 이 폰은 멈춰요")
                    break
                continue
            if not self.o["test"]:
                posts.mark_uploaded(post, "폰", name)
            self.log.emit(f"[{name}] {res} {post.name}")
            self.ok.emit(str(post.folder))
            if i < len(todo) - 1 and not self.halt:
                wait = random.uniform(*self.o["rest"]) * 60
                self.log.emit(f"[{name}] 다음 편까지 {wait:.0f}초 쉼")
                self._sleep(wait)


class PhoneUpMixin:
    def up_cfg(self) -> dict:
        u = self.s.setdefault("upload", {})
        for k, v in dict(phones=[], per=2, folder=str(pipeline.OUT), pins={}, rest=list(REC["rest"]), way=REC["way"],
                         gap=list(REC["gap"]), music=True, test=True, caption_ai=True, failed=[]).items():
            u.setdefault(k, v)
        return u

    def phone_color(self, serial: str) -> str:
        keys = list(self.s.get("phones", {}))
        return COLORS[keys.index(serial) % len(COLORS)] if serial in keys else "#6B7280"

    # ---------- 화면 ----------
    def build_phone_up(self):
        u = self.up_cfg()
        self.pu_running = False
        self.pu_sel: list[str] = []
        self.pu_last = -1
        self.pu_phone_box = QVBoxLayout()
        self.pu_phone_box.setSpacing(6)
        allb = button("연결된 폰 전부 선택", self.pu_all_phones)
        self.pu_folder = QLineEdit(u["folder"])
        self.pu_folder.setReadOnly(True)
        chg = button("바꾸기", self.pu_pick_folder)
        self.pu_per = small_edit(u["per"])
        self.pu_per.editingFinished.connect(self.pu_save)
        self.pu_sum = note("", "soft")
        # 쉬는 시간 · 올리는 방식
        self.pu_r1, self.pu_r2 = small_edit(u["rest"][0]), small_edit(u["rest"][1])
        self.pu_g1, self.pu_g2 = small_edit(u["gap"][0]), small_edit(u["gap"][1])
        for e in (self.pu_r1, self.pu_r2, self.pu_g1, self.pu_g2):
            e.editingFinished.connect(self.pu_save)
        self.pu_way = seg([("together", "동시에 (추천)"), ("one", "한 대씩 차례로")], u["way"],
                          lambda k: (self.up_cfg().update(way=k), self.pu_save()))
        self.pu_rec = button("↻ 추천 값으로", self.pu_recommend)
        self.pu_rec.setObjectName("link")
        self.pu_rest_note = note("", "soft")
        self.pu_warn = label("", "small")
        self.pu_warn.setStyleSheet("color:#DC2626;font-weight:700;")
        rest = card(row(label("쉬는 시간 · 올리는 방식", "h2"), self.pu_rec, stretch=False),
                    row(label("편 사이 쉬는 시간 (추천 2~7분)", "h3"), self.pu_r1, label("분 ~", "sub"), self.pu_r2, label("분", "sub"), stretch=True),
                    row(label("폰이 여러 대일 때", "h3"), self.pu_way[0], stretch=True),
                    row(label("폰 사이 간격 (추천 15~40초)", "h3"), self.pu_g1, label("초 ~", "sub"), self.pu_g2, label("초", "sub"), stretch=True),
                    self.pu_rest_note, self.pu_warn)
        self.pu_music = toggle("인기 음원 자동으로 넣기  (릴스는 영상 소리 그대로 올려요)", u["music"],
                               lambda on: (self.up_cfg().update(music=on), save_settings(self.s)))
        self.pu_test = toggle("시험 모드 (공유 직전에 멈추고 올리지 않음)", u["test"],
                              lambda on: (self.up_cfg().update(test=on), save_settings(self.s)))
        self.pu_go = button("📤 올리기 시작", self.pu_toggle, "big")
        left = col(card(label("올리기 설정", "h2"),
                        label("① 올릴 폰(계정) 여러 대 가능 — «연결됨» 붙은 폰만 올릴 수 있어요", "h3"),
                        col(self.pu_phone_box), allb,
                        label("올릴 게시물이 있는 폴더", "h3"), row(self.pu_folder, chg),
                        row(label("③ 폰 한 대에 몇 편씩 올릴까요?", "h3"), self.pu_per,
                            label("편씩 (숫자를 적어요 · 0 = 안 올린 것 전부를 나눠서)", "small"), stretch=True),
                        self.pu_sum),
                   rest,
                   card(self.pu_music, self.pu_test, self.pu_go,
                        label("같은 게시물이 두 폰에 올라가지 않아요. 한 번 올린 게시물은 다시 올리지 않아요.", "small"),
                        label("⚠️ 올리는 동안 폰을 만지지 마세요 (프로그램이 화면을 보고 누르는 중이에요). "
                              "중간 과정 폰 화면 사진은 data/캡처 폴더에 남아요.", "warn")),
                   self.sched_card("phone_up"), spacing=16)
        # 오른쪽: 올라갈 게시물
        add = button("➕ 내 캐러셀·릴스 넣기", self.pu_add, "soft")
        auto = button("전부 자동으로", self.pu_all_auto)
        ref = button("↻ 새로고침", self.pu_refresh)
        self.pu_bundle = QHBoxLayout()
        self.pu_bundle_w = QWidget()
        self.pu_bundle_w.setObjectName("bundle")
        self.pu_bundle_w.setLayout(self.pu_bundle)
        self.pu_nocap = QHBoxLayout()
        self.pu_nocap_w = QWidget()
        self.pu_nocap_w.setObjectName("plain")
        self.pu_nocap_w.setLayout(self.pu_nocap)
        self.pu_grid = QGridLayout()
        self.pu_grid.setSpacing(10)
        self.pu_log = term(220)
        self.pu_fail_box = QFrame()
        self.pu_fail_box.setObjectName("failbox")
        fv = QVBoxLayout(self.pu_fail_box)
        self.pu_fail_title = label("", "h2")
        self.pu_fail_list = label("", "sub")
        self.pu_retry = button("🔁 실패한 것만 다시 올리기", self.pu_retry_failed, "big")
        clr = button("목록 지우기", self.pu_clear_failed)
        fv.addWidget(self.pu_fail_title)
        fv.addWidget(self.pu_fail_list)
        fv.addWidget(row(self.pu_retry, clr))
        fv.addWidget(label("단추를 누르면 그 게시물만, 실패했던 그 폰으로 다시 올려요. «시험 모드»가 켜져 있으면 시험으로만 해요.", "small"))
        right = card(row(label("올라갈 게시물", "h2"), add, auto, ref, stretch=False),
                     label("<b>여러 편을 한 번에 묶으려면</b> 사진을 눌러 고른 뒤(처음 사진을 누르고 <b>Shift</b> 를 누른 채 마지막 사진을 누르면 "
                           "그 사이가 한꺼번에 골라져요) 아래 줄에서 폰 이름을 누르세요. 한 편씩은 게시물 아래 칸에서 골라요. "
                           "사진 위 표시가 이번에 올라갈 폰이에요. «☑ 전부 선택»으로 한꺼번에 고르고, 필요 없는 게시물은 고른 뒤 "
                           "«🗑 고른 것 삭제»로 지워요(휴지통으로 가요).", "small"),
                     self.pu_bundle_w, self.pu_nocap_w, self.pu_grid,
                     label("진행 기록", "h2"), self.pu_log, self.pu_fail_box)
        cols = QHBoxLayout()
        cols.setSpacing(16)
        cols.addWidget(left, 5)
        cols.addWidget(right, 7)
        self.pu_show_failed()
        return page(label("📤 폰 업로드", "h1"),
                    label("만든 캐러셀을 폰의 인스타그램 앱으로 올려요. 사람이 누르는 것처럼 천천히 하고, 인기 음원도 넣어요. "
                          "처음 한 번: «설정 → 필요한 도구»에서 한국어 글자 인식 설치, «폰 연결»에서 한글 입력 앱 ✅ 확인, "
                          "폰 언어 한국어 · 인스타그램 앱에 올릴 계정으로 로그인.", "sub"), cols)

    # ---------- 상태 ----------
    def pu_live(self) -> set[str]:
        try:
            return {d.serial for d in phone.devices() if d.state == "device"} if phone.adb_path() else set()
        except phone.PhoneError:
            return set()

    def pu_refresh(self):
        u = self.up_cfg()
        self.pu_live_set = self.pu_live()
        clear(self.pu_phone_box)
        reg = self.s.get("phones", {})
        if not reg:
            self.pu_phone_box.addWidget(label("등록한 폰이 없어요. «폰 연결»에서 폰을 연결하고 «등록하기»를 눌러 주세요.", "sub"))
        for serial in reg:
            live = serial in self.pu_live_set
            c = QCheckBox(f"{self.phone_name(serial)}   [{'연결됨' if live else '연결 안 됨'}]")
            c.setStyleSheet(f"color:{'#166534' if live else '#92400E'};font-weight:700;background:white;")
            c.setChecked(serial in u["phones"])
            c.toggled.connect(lambda on, s=serial: self.pu_check_phone(s, on))
            self.pu_phone_box.addWidget(c)
        self.pu_posts = [p for p in posts.pending(Path(u["folder"]))]
        self.pu_sel = [n for n in self.pu_sel if any(p.name == n for p in self.pu_posts)]
        self.pu_draw()

    def pu_check_phone(self, serial: str, on: bool):
        u = self.up_cfg()
        u["phones"] = [s for s in u["phones"] if s != serial] + ([serial] if on else [])
        u["phones"] = [s for s in self.s.get("phones", {}) if s in u["phones"]]
        save_settings(self.s)
        self.pu_draw()

    def pu_all_phones(self):
        u = self.up_cfg()
        u["phones"] = [s for s in self.s.get("phones", {}) if s in getattr(self, "pu_live_set", set())]
        save_settings(self.s)
        self.pu_refresh()

    def pu_pick_folder(self):
        d = QFileDialog.getExistingDirectory(self, "올릴 게시물이 있는 폴더", self.up_cfg()["folder"])
        if d:
            self.up_cfg()["folder"] = d
            self.pu_folder.setText(d)
            save_settings(self.s)
            self.pu_refresh()

    def pu_save(self):
        u = self.up_cfg()
        u["per"] = num(self.pu_per.text(), 2, 0, 99)
        r1, r2 = num(self.pu_r1.text(), 2, 1, 120), num(self.pu_r2.text(), 7, 1, 120)
        g1, g2 = num(self.pu_g1.text(), 15, 0, 600), num(self.pu_g2.text(), 40, 0, 600)
        u["rest"], u["gap"] = [r1, max(r1, r2)], [g1, max(g1, g2)]       # 최대를 최소보다 작게 적으면 최소에 맞춤
        for e, v in ((self.pu_per, u["per"]), (self.pu_r1, r1), (self.pu_r2, u["rest"][1]), (self.pu_g1, g1), (self.pu_g2, u["gap"][1])):
            e.setText(str(v))
        save_settings(self.s)
        self.pu_draw()

    def pu_recommend(self):
        u = self.up_cfg()
        u.update(rest=list(REC["rest"]), way=REC["way"], gap=list(REC["gap"]))
        save_settings(self.s)
        for e, v in ((self.pu_r1, 2), (self.pu_r2, 7), (self.pu_g1, 15), (self.pu_g2, 40)):
            e.setText(str(v))
        for k, b in self.pu_way[1].items():
            b.setChecked(k == REC["way"])
        self.pu_draw()

    def pu_plan(self):
        u = self.up_cfg()
        ready = [p for p in getattr(self, "pu_posts", []) if p.caption_set]
        return posts.plan(ready, list(u["phones"]), u["per"], u["pins"])

    def pu_draw(self):
        u = self.up_cfg()
        assign, notes = self.pu_plan()
        where = {p.name: s for s, v in assign.items() for p in v}
        pend = getattr(self, "pu_posts", [])
        way = "동시에" if u["way"] == "together" else "한 대씩 차례로"
        txt = posts.summary({self.phone_name(s): v for s, v in assign.items()}, len(pend), way)
        pinned = sum(1 for p in pend if u["pins"].get(p.name) not in (None, "", "skip"))
        if pinned:
            txt += f"<br>📌 직접 고른 게시물 {pinned}편은 고른 폰으로 올라가요."
        nocap = [p for p in pend if not p.caption_set]
        if notes:
            txt += "<br>" + "<br>".join(notes)
        self.pu_sum.setText(txt)
        r, g = u["rest"], u["gap"]
        self.pu_rest_note.setText(f"한 폰에서 한 편을 올린 뒤 <b>{r[0]}~{r[1]}분</b> 사이에서 매번 다르게 쉬고 다음 편을 올려요. "
                                  + (f"폰이 여러 대면 <b>{g[0]}~{g[1]}초</b>씩 간격을 두고 시작해서 같이 올려요."
                                     if u["way"] == "together" else f"폰이 여러 대면 앞 폰이 끝난 뒤 <b>{g[0]}~{g[1]}초</b> 쉬고 다음 폰이 시작해요."))
        self.pu_rec.setVisible(r != REC["rest"] or g != REC["gap"] or u["way"] != REC["way"])
        self.pu_warn.setText("⚠ 쉬는 시간이 2분보다 짧아요. 너무 자주 올리면 인스타가 기계로 볼 수 있어요." if r[0] < 2 else "")
        # 묶음 줄
        clear(self.pu_bundle)
        n = len(self.pu_sel)
        self.pu_bundle.addWidget(button("☑ 전부 선택", lambda: self.pu_select_all(True)))
        self.pu_bundle.addWidget(button("선택 풀기", lambda: self.pu_select_all(False)))
        self.pu_bundle.addWidget(label(f"고른 <b>{n}편</b>을 →" if n else "사진을 눌러 고른 뒤 →", "sub", wrap=False))
        for s in self.s.get("phones", {}):
            b = button(self.phone_name(s), lambda s=s: self.pu_assign_sel(s))
            b.setStyleSheet(f"QPushButton{{background:{self.phone_color(s)};color:white;border:none;border-radius:14px;padding:6px 12px;font-size:15px;}}")
            b.setEnabled(bool(n))
            self.pu_bundle.addWidget(b)
        for t, v in (("자동으로", ""), ("올리지 않음", "skip")):
            b = button(t, lambda v=v: self.pu_assign_sel(v))
            b.setEnabled(bool(n))
            self.pu_bundle.addWidget(b)
        self.pu_bundle.addStretch(1)
        dl = button(f"🗑 고른 {n}편 삭제", self.pu_delete_sel)
        dl.setObjectName("danger")
        dl.setEnabled(bool(n) and not self.pu_running)
        self.pu_bundle.addWidget(dl)
        # 설명글 없는 게시물
        clear(self.pu_nocap)
        if nocap:
            self.pu_nocap.addWidget(label(f"⚠ 설명글이 없는 게시물 {len(nocap)}편은 올라가지 않아요 →", "warn", wrap=False))
            self.pu_nocap.addWidget(button("설명글 없이 올리기", lambda: self.pu_nocap_fix(nocap, False)))
            self.pu_nocap.addWidget(button("✨ AI로 설명글 만들기", lambda: self.pu_nocap_fix(nocap, True), "soft"))
            self.pu_nocap.addStretch(1)
        self.pu_nocap_w.setVisible(bool(nocap))
        # 게시물 격자
        clear(self.pu_grid)
        self.pu_tiles = []
        if not pend:
            self.pu_grid.addWidget(label("올릴 게시물이 없어요. 캐러셀을 만들거나 «➕ 내 캐러셀·릴스 넣기»로 넣어 주세요.", "sub"), 0, 0)
        for i, p in enumerate(pend):
            t = Tile(p, i, self.pu_click)
            pin = u["pins"].get(p.name, "")
            t.combo.addItem("자동으로 나누기", "")
            for s in self.s.get("phones", {}):
                t.combo.addItem(self.phone_name(s), s)
            t.combo.addItem("올리지 않음", "skip")
            t.combo.setCurrentIndex(max(0, t.combo.findData(pin)))
            t.combo.currentIndexChanged.connect(lambda _=0, p=p, c=t.combo: self.pu_pin([p.name], c.currentData()))
            if not p.caption_set:
                badge, color = "⚠ 설명글 없음", "#B45309"
            elif pin == "skip":
                badge, color = "올리지 않음", "#4B5263"
            elif pin and pin not in u["phones"]:
                badge, color = "체크 안 됨", "#9CA3AF"
            elif p.name in where:
                s = where[p.name]
                badge, color = ("📌 " if pin else "→ ") + self.phone_name(s)[:9], self.phone_color(s)
            else:
                badge, color = "이번엔 안 올라감", "#9CA3AF"
            t.show_state(badge, color, p.name in self.pu_sel)
            self.pu_tiles.append(t)
            self.pu_grid.addWidget(t, i // 4, i % 4)

    def pu_click(self, idx: int, shift: bool):
        names = [p.name for p in self.pu_posts]
        if shift and self.pu_last >= 0:
            a, b = sorted((self.pu_last, idx))
            for n in names[a:b + 1]:
                if n not in self.pu_sel:
                    self.pu_sel.append(n)
        else:
            n = names[idx]
            self.pu_sel = [x for x in self.pu_sel if x != n] if n in self.pu_sel else self.pu_sel + [n]
        self.pu_last = idx
        self.pu_draw()

    def pu_select_all(self, on: bool):
        self.pu_sel = [p.name for p in self.pu_posts] if on else []
        self.pu_draw()

    def pu_pin(self, names: list[str], target):
        u = self.up_cfg()
        for n in names:
            if target:
                u["pins"][n] = target
            else:
                u["pins"].pop(n, None)
        if target and target != "skip" and target not in u["phones"]:     # 그 폰이 체크돼 있지 않으면 같이 체크
            u["phones"] = [s for s in self.s.get("phones", {}) if s in u["phones"] + [target]]
            save_settings(self.s)
            return self.pu_refresh()
        save_settings(self.s)
        self.pu_draw()

    def pu_assign_sel(self, target):
        self.pu_pin(list(self.pu_sel), target)

    def pu_all_auto(self):
        self.up_cfg()["pins"] = {}
        save_settings(self.s)
        self.pu_draw()

    def pu_delete_sel(self):
        if self.pu_running:
            QMessageBox.information(self, "폰 업로드", "올리는 중에는 지울 수 없어요.")
            return
        pick = [p for p in self.pu_posts if p.name in self.pu_sel]
        if not pick or QMessageBox.question(self, "삭제", f"고른 {len(pick)}편을 휴지통으로 옮길까요? (되살리기 가능)") != QMessageBox.Yes:
            return
        root = Path(self.up_cfg()["folder"])
        for p in pick:
            posts.trash(p, root)
        self.pu_sel = []
        self.pu_refresh()

    def pu_nocap_fix(self, items: list, use_ai: bool):
        if not use_ai:
            for p in items:
                (p.folder / "설명글.txt").write_text("", "utf-8")
            return self.pu_refresh()
        from . import add_post
        self.run_bg(lambda say: add_post.ai_captions(items, say), lambda _r: self.pu_refresh(), self.pu_say)

    def pu_add(self):
        from .add_post import AddDialog
        AddDialog(self, Path(self.up_cfg()["folder"])).exec()
        self.pu_refresh()

    def pu_say(self, msg: str):
        color = "#22C55E" if "✅" in msg else ("#F87171" if "❌" in msg else "")
        safe = (stamp() + msg).replace("&", "&amp;").replace("<", "&lt;")
        self.pu_log.appendHtml(f'<span style="color:{color}">{safe}</span>' if color else safe)

    # ---------- 올리기 ----------
    def pu_toggle(self):
        if self.pu_running:
            self.pu_run.halt = True
            self.pu_say("멈추는 중… (지금 하던 동작이 끝나면 멈춰요)")
            return
        self.pu_start()

    def pu_start(self, auto: bool = False, assign: dict | None = None, test: bool | None = None) -> tuple[bool, str]:
        """auto=True 면 자동 시작·원클릭: 확인 창 없이 진짜로, 연결된 폰만."""
        if self.pu_running:
            return False, "폰 업로드가 이미 돌고 있어요"
        if getattr(self, "pc_running", False):
            return False, "PC 업로드가 돌고 있어요 (같은 게시물을 올리므로 동시에 돌릴 수 없어요)"
        u = self.up_cfg()
        if not hasattr(self, "pu_posts") or auto:
            self.pu_refresh()
        live = self.pu_live_set
        test = (False if auto else u["test"]) if test is None else test
        if assign is None:
            phones = [s for s in u["phones"] if s in live] if auto else list(u["phones"])
            if not phones:
                msg = "올릴 폰을 체크해 주세요." if not u["phones"] else "고른 폰이 하나도 연결돼 있지 않아요."
                if not auto:
                    QMessageBox.information(self, "폰 업로드", msg)
                return False, msg
            off = [self.phone_name(s) for s in phones if s not in live]
            if off:
                msg = f"«{', '.join(off)}» 이(가) 지금 연결돼 있지 않아요. 체크를 빼거나 «폰 연결»에서 연결해 주세요."
                QMessageBox.information(self, "폰 업로드", msg)
                return False, msg
            ready = [p for p in self.pu_posts if p.caption_set]
            assign, _ = posts.plan(ready, phones, u["per"], u["pins"])
        assign = {s: v for s, v in assign.items() if v}
        if not assign:
            msg = "올릴 게시물이 없어요."
            if not auto:
                QMessageBox.information(self, "폰 업로드", msg)
            return False, msg
        no_kb = [self.phone_name(s) for s in assign if not phone.has_keyboard(s)]
        if no_kb:
            msg = f"«{', '.join(no_kb)}» 에 한글 입력 앱이 없어요. «폰 연결»에서 «한글 입력 앱 설치»를 눌러 주세요."
            if not auto:
                QMessageBox.information(self, "폰 업로드", msg)
            return False, msg
        if not test and not auto:
            who = ", ".join(f"«{self.phone_name(s)}» {len(v)}편" for s, v in assign.items())
            if QMessageBox.question(self, "📤 진짜로 올라가요",
                                    f"{who} — 폰 {len(assign)}대의 실제 인스타그램 계정에 게시물이 올라가요. 계속할까요?\n"
                                    "(시험만 하려면 «시험 모드»를 켜세요)") != QMessageBox.Yes:
                return False, "취소했어요"
        opts = dict(music=u["music"], test=test, rest=u["rest"], gap=u["gap"], way=u["way"])
        names = {s: self.phone_name(s) for s in assign}
        pins = {s: self.s.get("phones", {}).get(s, {}).get("pin", "") for s in assign}
        self.pu_run = PhoneRun(assign, names, pins, opts)
        self.pu_run.log.connect(self.pu_say)
        self.pu_run.fail.connect(self.pu_got_fail)
        self.pu_run.ok.connect(self.pu_got_ok)
        self.pu_run.finished.connect(self.pu_finished)
        self.pu_running = True
        self.pu_go.setText("■ 멈추기")
        self.pu_go.setObjectName("stop")
        self.pu_go.setStyleSheet("")
        self.pu_show_failed()
        self.pu_run.start()
        return True, " · ".join(f"{names[s]} {len(v)}편" for s, v in assign.items()) + (" (시험)" if test else "")

    def pu_got_ok(self, folder: str):
        u = self.up_cfg()
        u["failed"] = [f for f in u["failed"] if f[2] != folder]
        save_settings(self.s)
        self.pu_show_failed()

    def pu_got_fail(self, serial, name, folder, why):
        u = self.up_cfg()
        u["failed"] = [f for f in u["failed"] if f[2] != folder] + [[serial, name, folder, why]]
        save_settings(self.s)
        self.pu_show_failed()

    def pu_show_failed(self):
        f = self.up_cfg()["failed"]
        self.pu_fail_box.setVisible(bool(f))
        self.pu_fail_title.setText(f"❌ 올리지 못한 게시물 {len(f)}편")
        self.pu_fail_list.setText("\n".join(f"«{x[1]}» {Path(x[2]).name} — {x[3]}" for x in f))
        self.pu_retry.setText("🔁 끝나는 대로 실패한 것 다시 올리기" + (" (눌러 둠 — 다시 누르면 취소)" if getattr(self, "pu_retry_after", False) else "")
                              if self.pu_running else "🔁 실패한 것만 다시 올리기")

    def pu_retry_failed(self):
        if self.pu_running:
            self.pu_retry_after = not getattr(self, "pu_retry_after", False)
            self.pu_show_failed()
            return
        u = self.up_cfg()
        assign: dict = {}
        for serial, _name, folder, _why in u["failed"]:
            p = posts.read(Path(folder)) if Path(folder).is_dir() else None
            if p and not p.uploaded:
                assign.setdefault(serial, []).append(p)
        if not assign:
            self.pu_clear_failed()
            return
        self.pu_start(assign=assign)

    def pu_clear_failed(self):
        self.up_cfg()["failed"] = []
        save_settings(self.s)
        self.pu_show_failed()

    def pu_finished(self):
        self.pu_running = False
        self.pu_go.setText("📤 올리기 시작")
        self.pu_go.setObjectName("big")
        self.pu_go.setStyleSheet("")
        self.pu_say("끝났어요.")
        self.pu_refresh()
        if getattr(self, "oc_stage", "") == "upload":
            self.oc_upload_done()
        if getattr(self, "pu_retry_after", False):
            self.pu_retry_after = False
            self.pu_retry_failed()
