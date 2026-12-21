"""🖥️ PC 업로드 — 폰 없이 이 컴퓨터에서 인스타그램에 올린다 (설명서 10장).

계정마다 처음 한 번 «인스타 연결 열쇠»를 넣으면 그 뒤로는 단추 한 번에 올라간다(인스타 공식 연결).
아이디·비밀번호는 프로그램에 적히지 않는다. 인스타 공식 연결에는 음원 넣기가 없다.
"""
from __future__ import annotations

import random
import threading
import time
import uuid
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import (QCheckBox, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLineEdit, QMessageBox,
                               QVBoxLayout)

from studio import instagram, posts

from .common import (button, card, clear, col, label, note, num, page, pill, row, save_settings, small_edit, stamp, term,
                     toggle)
from .phone_up import COLORS, Tile

MAX_ACC = 10


class PcRun(QObject):
    log = Signal(str)
    finished = Signal()

    def __init__(self, assign: list, opts: dict):
        super().__init__()
        self.assign, self.o = assign, opts          # [(계정, [게시물…])]
        self.halt = False

    def start(self):
        threading.Thread(target=self._main, daemon=True).start()

    def _sleep(self, sec):
        end = time.time() + sec
        while time.time() < end and not self.halt:
            time.sleep(0.5)

    def _main(self):
        self.log.emit(f"계정 {len(self.assign)}개에 나눠 올려요(계정마다 서로 다른 게시물, 한 계정씩 차례로): "
                      + ", ".join(f"«{a['name']}» {len(v)}편" for a, v in self.assign) + (" — 시험 모드" if self.o["test"] else ""))
        for acc, todo in self.assign:
            if self.halt:
                break
            name = acc["name"]
            self.log.emit(f"[{name}] PC 로 올릴 것 {len(todo)}편")
            for i, post in enumerate(todo):
                if self.halt:
                    break
                try:
                    res = instagram.publish(post, acc["token"], lambda m, n=name: self.log.emit(f"[{n}] {m}"), test=self.o["test"])
                except instagram.UploadError as exc:
                    self.log.emit(f"[{name}] ❌ 실패 {post.name} — {exc}")
                    if "토큰" in str(exc) or "막" in str(exc) or "개수" in str(exc):
                        self.log.emit(f"[{name}] 이 계정은 여기서 멈춰요")
                        break
                    continue
                if not self.o["test"]:
                    posts.mark_uploaded(post, "PC", name)
                    self.log.emit(f"[{name}] ✅ 올라감 {post.name}  {res}")
                else:
                    self.log.emit(f"[{name}] {res} {post.name}")
                if i < len(todo) - 1 and not self.halt:
                    wait = random.uniform(*self.o["rest"]) * 60
                    self.log.emit(f"[{name}] 다음 편까지 {wait:.0f}초 쉼")
                    self._sleep(wait)
        self.finished.emit()


class PcUpMixin:
    def pc_cfg(self) -> dict:
        p = self.s.setdefault("pc", {})
        p.setdefault("accounts", [])
        p.setdefault("checked", [])
        p.setdefault("per", 2)
        p.setdefault("rest", [2, 7])
        p.setdefault("test", True)
        if not p["accounts"] and self.s.get("ig_token"):          # 예전 설정의 연결 열쇠를 «계정 1»로 옮긴다
            p["accounts"].append({"id": "acc1", "name": "계정 1", "token": self.s.pop("ig_token")})
            self.s.pop("ig_auto", None)
            save_settings(self.s)
        return p

    def build_pc_up(self):
        p = self.pc_cfg()
        self.pc_running = False
        self.pc_state: dict[str, str] = {}
        self.pc_acc_box = QVBoxLayout()
        self.pc_acc_box.setSpacing(8)
        self.pc_msg = label("", "sub")
        add = button("➕ 계정 추가", self.pc_add)
        self.pc_per = small_edit(p["per"])
        self.pc_per.editingFinished.connect(self.pc_save)
        self.pc_sum = note("", "soft")
        self.pc_r1, self.pc_r2 = small_edit(p["rest"][0]), small_edit(p["rest"][1])
        for e in (self.pc_r1, self.pc_r2):
            e.editingFinished.connect(self.pc_save)
        self.pc_test = toggle("시험 모드 (공유 직전에 멈추고 올리지 않음)", p["test"],
                              lambda on: (self.pc_cfg().update(test=on), save_settings(self.s)))
        self.pc_go = button("🖥️ 올리기 시작", self.pc_toggle, "big")
        self.pc_folder_l = label("", "small")
        left = col(card(row(label("① 올릴 인스타 계정 여러 개 가능", "h2"), add, stretch=False),
                        label("이름을 누르면 내가 알아보기 쉬운 별명으로 바꿀 수 있어요. 계정마다 처음 한 번 «연결 열쇠 넣기»를 해 주세요 "
                              "(받는 방법: 프로그램 폴더의 «인스타_자동업로드_안내.md»). 아이디·비밀번호는 프로그램에 적히지 않아요.", "small"),
                        col(self.pc_acc_box), self.pc_msg),
                   card(label("② 올리기 설정", "h2"),
                        label("③ 「연결됨」인 계정만 체크할 수 있어요 (위 목록의 ☑).", "small"),
                        self.pc_folder_l,
                        row(label("④ 계정 하나에 몇 편씩 올릴까요?", "h3"), self.pc_per,
                            label("편씩 (숫자를 적어요 · 0 = 안 올린 것 전부를 나눠서)", "small"), stretch=True),
                        self.pc_sum,
                        row(label("⑥ 편 사이 쉬는 시간", "h3"), self.pc_r1, label("분 ~", "sub"), self.pc_r2, label("분", "sub"), stretch=True),
                        label("처음 값 그대로 두는 것을 권해요. 너무 짧으면 인스타가 막을 수 있어요.", "small"),
                        self.pc_test, self.pc_go,
                        note("올리는 동안 이 컴퓨터는 그대로 써도 돼요. 인스타 공식 연결에는 음원 넣기가 없어서 <b>음원은 들어가지 않아요</b>"
                             "(음원을 넣으려면 «폰 업로드»). 한 번 올린 게시물은 폰·PC 어느 쪽으로도 다시 올리지 않아요.", "warn")),
                   self.sched_card("pc_up"), spacing=16)
        self.pc_grid = QGridLayout()
        self.pc_grid.setSpacing(10)
        self.pc_log = term(220)
        right = card(row(label("올라갈 게시물", "h2"), button("↻ 새로고침", self.pc_refresh), stretch=False),
                     label("만든 순서대로 올라가요. 사진 위 표시가 이번에 올라갈 계정이에요. 다른 곳에서 만든 캐러셀·릴스는 "
                           "«폰 업로드» 화면의 «➕ 내 캐러셀·릴스 넣기»로 넣으면 여기에도 나와요.", "small"),
                     self.pc_grid, label("진행 기록", "h2"), self.pc_log)
        cols = QHBoxLayout()
        cols.setSpacing(16)
        cols.addWidget(left, 5)
        cols.addWidget(right, 7)
        return page(label("🖥️ PC 업로드 — 폰 없이 컴퓨터로", "h1"),
                    label("폰 없이 이 컴퓨터에서 인스타그램에 올려요. 계정마다 처음 한 번만 연결하면 그 뒤로는 단추 한 번에 올라가요. "
                          "캐러셀과 릴스 둘 다 돼요. (프로페셔널 계정 — 비즈니스·크리에이터 — 만 돼요)", "sub"), cols)

    # ---------- 계정 ----------
    def pc_add(self):
        p = self.pc_cfg()
        if len(p["accounts"]) >= MAX_ACC:
            QMessageBox.information(self, "PC 업로드", f"계정은 {MAX_ACC}개까지예요.")
            return
        n = len(p["accounts"]) + 1
        p["accounts"].append({"id": uuid.uuid4().hex[:8], "name": f"계정 {n}", "token": ""})
        save_settings(self.s)
        self.pc_refresh()

    def pc_login(self, acc: dict):
        tok, ok = QInputDialog.getText(self, f"«{acc['name']}» 연결 열쇠 넣기",
                                       "인스타 연결 열쇠(토큰)를 붙여 넣으세요 (IGAA… 로 시작).\n받는 방법: 프로그램 폴더의 «인스타_자동업로드_안내.md»",
                                       QLineEdit.Password)
        if not ok or not tok.strip():
            return
        self.pc_msg.setText(f"⏳ «{acc['name']}» 연결을 확인하는 중…")
        self.pc_state[acc["id"]] = "wait"
        self.pc_render_accounts()

        def done(me):
            if me is None:
                self.pc_state[acc["id"]] = "bad"
                self.pc_msg.setText("❌ 연결 열쇠가 맞지 않아요. 다시 넣어 주세요.")
            else:
                acc["token"] = tok.strip()
                self.pc_state[acc["id"]] = "ok"
                if acc["name"].startswith("계정 ") and me.get("username"):
                    acc["name"] = "@" + me["username"]
                save_settings(self.s)
                self.pc_msg.setText(f"✅ 연결을 확인했어요 (@{me.get('username')}).")
            self.pc_refresh()
        self.run_bg(lambda say: instagram.whoami(tok), done, self.pc_msg.setText)

    def pc_remove(self, acc: dict):
        if QMessageBox.question(self, "계정 빼기", f"«{acc['name']}» 을(를) 목록에서 빼고 이 PC의 연결 열쇠도 지울까요?\n"
                                "(인스타 계정 자체는 그대로예요)") != QMessageBox.Yes:
            return
        p = self.pc_cfg()
        p["accounts"] = [a for a in p["accounts"] if a["id"] != acc["id"]]
        p["checked"] = [c for c in p["checked"] if c != acc["id"]]
        save_settings(self.s)
        self.pc_refresh()

    def pc_check_tokens(self):
        """열쇠가 있는 계정을 뒤에서 한 번 확인 (화면을 열 때)."""
        todo = [a for a in self.pc_cfg()["accounts"] if a["token"] and a["id"] not in self.pc_state]
        if not todo:
            return

        def work(say):
            out = {}
            for a in todo:
                try:
                    instagram.whoami(a["token"])
                    out[a["id"]] = "ok"
                except instagram.UploadError:
                    out[a["id"]] = "bad"
            return out
        self.run_bg(work, lambda r: (self.pc_state.update(r or {}), self.pc_render_accounts(), self.pc_draw()), self.pc_msg.setText)

    def pc_render_accounts(self):
        p = self.pc_cfg()
        clear(self.pc_acc_box)
        if not p["accounts"]:
            self.pc_acc_box.addWidget(label("아직 계정이 없어요. «➕ 계정 추가»를 눌러 주세요.", "sub"))
        for i, a in enumerate(p["accounts"]):
            st = self.pc_state.get(a["id"], "wait" if a["token"] else "bad")
            f = QFrame()
            f.setObjectName("prow")
            h = QHBoxLayout(f)
            c = QCheckBox()
            c.setChecked(a["id"] in p["checked"] and st == "ok")
            c.setEnabled(st == "ok")
            c.toggled.connect(lambda on, a=a: self.pc_check(a["id"], on))
            h.addWidget(c)
            nm = QLineEdit(a["name"])
            nm.setFixedWidth(200)
            nm.editingFinished.connect(lambda a=a, nm=nm: (a.update(name=nm.text().strip() or a["name"]), save_settings(self.s), self.pc_draw()))
            h.addWidget(nm)
            h.addWidget({"ok": pill("연결됨", "ok"), "bad": pill("연결 필요", "bad"), "wait": pill("확인 중", "wait")}[st])
            h.addStretch(1)
            h.addWidget(button("다시 넣기" if st == "ok" else "연결 열쇠 넣기", lambda a=a: self.pc_login(a), "" if st == "ok" else "soft"))
            rm = button("🗑", lambda a=a: self.pc_remove(a))
            rm.setObjectName("danger")
            h.addWidget(rm)
            self.pc_acc_box.addWidget(f)

    def pc_check(self, acc_id: str, on: bool):
        p = self.pc_cfg()
        p["checked"] = [x["id"] for x in p["accounts"] if x["id"] in set(p["checked"]) - {acc_id} | ({acc_id} if on else set())]
        save_settings(self.s)
        self.pc_draw()

    # ---------- 게시물 ----------
    def pc_refresh(self):
        self.pc_render_accounts()
        self.pc_check_tokens()
        self.pc_draw()

    def pc_save(self):
        p = self.pc_cfg()
        p["per"] = num(self.pc_per.text(), 2, 0, 99)
        r1, r2 = num(self.pc_r1.text(), 2, 1, 120), num(self.pc_r2.text(), 7, 1, 120)
        p["rest"] = [r1, max(r1, r2)]
        self.pc_per.setText(str(p["per"]))
        self.pc_r2.setText(str(p["rest"][1]))
        save_settings(self.s)
        self.pc_draw()

    def pc_plan(self):
        p = self.pc_cfg()
        folder = Path(self.up_cfg()["folder"])
        pend = posts.pending(folder)
        accs = [a for a in p["accounts"] if a["id"] in p["checked"] and self.pc_state.get(a["id"]) == "ok"]
        assign, notes = posts.plan([x for x in pend if x.caption_set], [a["id"] for a in accs], p["per"], {})
        return pend, accs, assign, notes

    def pc_draw(self):
        pend, accs, assign, notes = self.pc_plan()
        names = {a["id"]: a["name"] for a in self.pc_cfg()["accounts"]}
        self.pc_folder_l.setText("올릴 게시물이 있는 폴더: " + self.up_cfg()["folder"] + "  (바꾸려면 «폰 업로드»의 «바꾸기»)")
        txt = posts.summary({names[k]: v for k, v in assign.items()}, len(pend), "한 계정씩 차례로")
        self.pc_sum.setText(txt + ("<br>" + "<br>".join(notes) if notes else ""))
        where = {x.name: k for k, v in assign.items() for x in v}
        order = [a["id"] for a in self.pc_cfg()["accounts"]]
        clear(self.pc_grid)
        if not pend:
            self.pc_grid.addWidget(label("올릴 게시물이 없어요.", "sub"), 0, 0)
        for i, x in enumerate(pend):
            t = Tile(x, i, lambda *_: None)
            t.combo.hide()
            k = where.get(x.name)
            if not x.caption_set:
                t.show_state("⚠ 설명글 없음", "#B45309", False)
            elif k:
                t.show_state("→ " + names[k][:10], COLORS[order.index(k) % len(COLORS)], False)
            else:
                t.show_state("이번엔 안 올라감", "#9CA3AF", False)
            self.pc_grid.addWidget(t, i // 4, i % 4)

    def pc_say(self, msg: str):
        color = "#22C55E" if "✅" in msg else ("#F87171" if "❌" in msg else "")
        safe = (stamp() + msg).replace("&", "&amp;").replace("<", "&lt;")
        self.pc_log.appendHtml(f'<span style="color:{color}">{safe}</span>' if color else safe)

    def pc_toggle(self):
        if self.pc_running:
            self.pc_job.halt = True
            self.pc_say("멈추는 중…")
            return
        self.pc_start()

    def pc_start(self, auto: bool = False) -> tuple[bool, str]:
        if self.pc_running:
            return False, "PC 업로드가 이미 돌고 있어요"
        if getattr(self, "pu_running", False):
            return False, "폰 업로드가 돌고 있어요 (같은 게시물을 올리므로 동시에 돌릴 수 없어요)"
        if auto:
            self.pc_state = {}
            for a in self.pc_cfg()["accounts"]:
                try:
                    instagram.whoami(a["token"])
                    self.pc_state[a["id"]] = "ok"
                except instagram.UploadError:
                    self.pc_state[a["id"]] = "bad"
        pend, accs, assign, _ = self.pc_plan()
        todo = [(a, assign.get(a["id"], [])) for a in accs if assign.get(a["id"])]
        if not todo:
            msg = "«연결됨» 계정을 체크해 주세요." if not accs else "올릴 게시물이 없어요."
            if not auto:
                QMessageBox.information(self, "PC 업로드", msg)
            return False, msg
        test = False if auto else self.pc_cfg()["test"]
        if not test and not auto:
            who = ", ".join(f"«{a['name']}» {len(v)}편" for a, v in todo)
            if QMessageBox.question(self, "📤 진짜로 올라가요", f"{who} — 실제 인스타그램 계정에 게시물이 올라가요. 계속할까요?\n"
                                    "(시험만 하려면 «시험 모드»를 켜세요)") != QMessageBox.Yes:
                return False, "취소했어요"
        self.pc_job = PcRun(todo, dict(test=test, rest=self.pc_cfg()["rest"]))
        self.pc_job.log.connect(self.pc_say)
        self.pc_job.finished.connect(self.pc_finished)
        self.pc_running = True
        self.pc_go.setText("■ 멈추기")
        self.pc_go.setObjectName("stop")
        self.pc_go.setStyleSheet("")
        self.pc_job.start()
        return True, ", ".join(f"{a['name']} {len(v)}편" for a, v in todo) + (" (시험)" if test else "")

    def pc_finished(self):
        self.pc_running = False
        self.pc_go.setText("🖥️ 올리기 시작")
        self.pc_go.setObjectName("big")
        self.pc_go.setStyleSheet("")
        self.pc_say("끝났어요.")
        self.pc_draw()
