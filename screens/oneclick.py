"""🚀 원클릭 — 소재 찾기부터 만들기, 폰으로 인스타 올리기까지 한 번에 (설명서 11장)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QCheckBox, QComboBox, QFrame, QHBoxLayout, QMessageBox, QProgressBar, QVBoxLayout

from studio import ai, phone, posts, winocr

from .common import G, OK, button, card, clear, col, label, note, num, page, pill, row, save_settings, small_edit


class OneClickMixin:
    def oc_cfg(self) -> dict:
        o = self.s.setdefault("oneclick", {})
        o.setdefault("phones", [])
        o.setdefault("per", 1)
        o.setdefault("topics", {})
        return o

    def build_oneclick(self):
        o = self.oc_cfg()
        self.oc_running = False
        self.oc_stage = ""
        self.oc_checks: list = []
        self.oc_live: set[str] = set()
        self.oc_first = True
        self.oc_check_box = QVBoxLayout()
        self.oc_check_box.setSpacing(8)
        self.oc_check_sum = label("확인하는 중…", "sub")
        left = card(row(label("① 준비 점검", "h2"), button("↻ 다시 확인", self.oc_check), stretch=False),
                    self.oc_check_sum, col(self.oc_check_box),
                    label("· 폰의 인스타그램 앱에는 올릴 계정으로 미리 로그인해 두세요(이건 프로그램이 확인하지 못해요).\n"
                          "· 처음이라면 «폰 업로드» 화면에서 시험 모드로 한 번 올려 본 뒤에 쓰는 것을 권해요.", "small"))
        self.oc_sum = note("", "soft")
        self.oc_phone_box = QVBoxLayout()
        self.oc_phone_box.setSpacing(6)
        self.oc_bulk = QComboBox()
        self.oc_per = small_edit(o["per"])
        self.oc_per.editingFinished.connect(self.oc_save)
        self.oc_count = label("", "small")
        self.oc_go = button("🚀 원클릭 시작", self.oc_start, "big")
        self.oc_why = label("", "small")
        links = row(button("⚡ 소재·조건·주제 바꾸기 →", lambda: self.nav_to("auto")),
                    button("🎨 디자인·얼굴 바꾸기 →", lambda: self.nav_to("make")), stretch=True)
        for b in links.findChildren(type(self.oc_go)):
            b.setObjectName("link")
        right = card(label("② 이렇게 돌아가요", "h2"), self.oc_sum, links,
                     row(label("올릴 폰(계정) 여러 대를 골라도 돼요", "h3"), button("연결된 폰 전부 선택", self.oc_all_phones), stretch=False),
                     col(self.oc_phone_box),
                     row(label("체크한 폰 전부를", "sub"), self.oc_bulk, button("이 주제로", self.oc_bulk_set), stretch=True),
                     label("폰 이름 옆 칸에서 <b>그 폰에 올릴 주제</b>를 골라요. «지금 자동제작 설정» = 주제를 따로 정하지 않은 폰이에요. "
                           "주제는 «⚡ 자동제작»에서 더 저장할 수 있어요.", "small"),
                     row(label("폰 한 대에 몇 편씩 올릴까요?", "h3"), self.oc_per, label("편씩 (숫자를 적어요 · 1~10)", "small"), stretch=True),
                     self.oc_count, self.oc_go, self.oc_why,
                     note("⚠️ 만든 캐러셀을 <b>사람이 확인하지 않고 바로 인스타에 올려요.</b> 검사에서 «확인할 곳»이 남은 편은 올리지 않고 "
                          "결과물 폴더에 남겨 둬요. AI가 사실 확인·검사를 해도 틀릴 수 있어요. 걱정되면 «자동제작»으로 만들기만 하고 "
                          "직접 본 뒤 «폰 업로드»로 올리세요.", "warn"))
        # ③ 진행 상황
        self.oc_steps = []
        steps = QHBoxLayout()
        for t in ("① 소재 찾기 · 캐러셀 만들기", "② 폰으로 인스타에 올리기", "③ 끝"):
            l = label(t, "h3")
            l.setFixedHeight(56)
            self.oc_steps.append(l)
            steps.addWidget(l, 1)
        self.oc_now = label("아직 시작하지 않았어요.", "sub")
        self.oc_bar = QProgressBar()
        self.oc_bar.setRange(0, 100)
        self.oc_cancel = button("만든 뒤 올리기 취소", self.oc_cancel_upload)
        prog = card(label("③ 진행 상황", "h2"), steps, self.oc_now, self.oc_bar,
                    row(button("만드는 과정 자세히 보기 →", lambda: self.go(self.run_pg)),
                        button("올리는 과정 자세히 보기 →", lambda: self.nav_to("phone_up")), self.oc_cancel, stretch=True),
                    label("돌아가는 동안 컴퓨터와 폰을 끄지 말고 연결해 두세요. 프로그램 창은 닫지 마세요(다른 화면으로 가는 것은 괜찮아요).", "small"))
        self.mk_mirrors.append((self.oc_bar, self.oc_now))
        cols = QHBoxLayout()
        cols.setSpacing(16)
        cols.addWidget(left, 1)
        cols.addWidget(right, 1)
        self.oc_paint_steps()
        return page(label("🚀 원클릭 — 소재 찾기부터 업로드까지 한 번에", "h1"),
                    label("단추 한 번으로 ① AI가 소재를 찾고 → ② 캐러셀을 만들고 → ③ 폰의 인스타그램에 올려요. "
                          "«캐러셀 만들기»·«폰 연결»·«폰 업로드»를 한 번씩 해 본 뒤에 쓰는 것을 권해요.", "sub"),
                    cols, prog, self.sched_card("oneclick"))

    # ---------- 준비 점검 ----------
    def oc_refresh(self):
        self.oc_check()

    def oc_check(self):
        self.oc_check_sum.setText("확인하는 중…")

        def work(say):
            ai_ok, ai_msg = ai.status()
            tools = self.tools_status()
            ocr = winocr.installed()
            try:
                live = {d.serial for d in phone.devices() if d.state == "device"} if phone.adb_path() else set()
            except phone.PhoneError:
                live = set()
            return ai_ok, ai_msg, tools, ocr, live
        self.run_bg(work, self.oc_got_check, self.oc_check_sum.setText)

    def oc_got_check(self, r):
        if r is None:
            return
        self.oc_last = r
        ai_ok, ai_msg, tools, ocr, live = r
        self.oc_live = live
        o = self.oc_cfg()
        reg = self.s.get("phones", {})
        if self.oc_first:              # 처음 들어오면 지금 연결된 폰이 전부 체크
            o["phones"] = [s for s in reg if s in live] or [s for s in o["phones"] if s in reg]
            self.oc_first = False
            save_settings(self.s)
        miss = [n for n, ok in tools.items() if not ok]
        a = self.auto_cfg()
        auto_ok = bool(a["criterion"].strip()) if a["mode"] == "youtube" else bool(a["field"].strip() or a["custom"].strip())
        chosen = [s for s in o["phones"] if s in reg]
        off = [self.phone_name(s) for s in chosen if s not in live]
        busy = self.busy_reason("oneclick")
        self.oc_checks = [
            ("AI 연결", ai_ok, f"연결됨 — {ai_msg}" if ai_ok else "«설정»에서 클로드 코드나 코덱스의 «연동하기»", "settings"),
            ("필요한 도구 설치", not miss, "전부 설치됨" if not miss else "«설정» 맨 아래 «🧰 필요한 도구»의 «빠진 도구 설치» (" + ", ".join(miss) + ")", "settings"),
            ("한국어 글자 인식 (폰 업로드에 필요)", ocr, "설치됨" if ocr else "«설정»의 «🔤 한국어 글자 인식»에서 «설치하기»를 눌러 주세요.", "settings"),
            ("자동제작 설정 (어떤 소재를 찾을지)", auto_ok, self.auto_summary() if auto_ok else "«⚡ 자동제작»에서 어떤 소재를 찾을지(유튜브 또는 이슈)", "auto"),
            ("폰 등록", bool(reg), f"등록한 폰 {len(reg)}대" if reg else "«폰 연결»에서 폰을 연결하고 등록", "phone"),
            ("올릴 폰 연결", bool(chosen) and not off,
             (f"고른 폰 {len(chosen)}대 모두 연결됨 — " + ", ".join(f"«{self.phone_name(s)}»" for s in chosen)) if chosen and not off else
             (f"«{', '.join(off)}» 이(가) 지금 연결돼 있지 않아요. 폰을 켜고 USB 선을 꽂거나(무선이면 같은 와이파이) «폰 연결»에서 "
              "«다시 연결»을 눌러 주세요. 그 폰을 빼고 하려면 오른쪽 «올릴 폰»에서 체크를 빼면 돼요." if off else "오른쪽 «올릴 폰»에서 폰을 체크해 주세요."),
             "phone"),
        ]
        if busy:
            self.oc_checks.append(("다른 작업이 끝나야 해요", False, busy, "make"))
        clear(self.oc_check_box)
        for name, ok, sub, key in self.oc_checks:
            f = QFrame()
            f.setObjectName("okrow" if ok else "badrow")
            h = QHBoxLayout(f)
            h.addWidget(label("✓" if ok else "!", "dot_ok" if ok else "dot_bad", wrap=False))
            c = QVBoxLayout()
            c.addWidget(label(f"<b>{name}</b>"))
            c.addWidget(label(sub, "small"))
            h.addLayout(c, 1)
            if ok:
                h.addWidget(label("완료", "small", wrap=False))
            else:
                h.addWidget(button("하러 가기 →", lambda k=key: self.nav_to(k), "soft"))
            self.oc_check_box.addWidget(f)
        bad = [c for c in self.oc_checks if not c[1]]
        self.oc_check_sum.setText("✅ 전부 준비됐어요. 바로 시작할 수 있어요." if not bad else
                                  f"아직 <b>{len(bad)}가지</b>가 안 됐어요. 빨간 줄을 눌러서 하고 돌아오면 초록색으로 바뀌어요.")
        self.oc_draw()

    # ---------- 폰 · 주제 ----------
    def oc_draw(self):
        o = self.oc_cfg()
        reg = self.s.get("phones", {})
        topics = [t["name"] for t in self.topics()]
        clear(self.oc_phone_box)
        if not reg:
            self.oc_phone_box.addWidget(label("등록한 폰이 없어요.", "sub"))
        for s in reg:
            live = s in self.oc_live
            h = QHBoxLayout()
            c = QCheckBox(self.phone_name(s))
            c.setChecked(s in o["phones"])
            c.toggled.connect(lambda on, s=s: self.oc_pick(s, on))
            h.addWidget(c)
            h.addWidget(pill("연결됨", "ok") if live else pill("연결 안 됨", "wait"))
            h.addStretch(1)
            if topics:
                cb = QComboBox()
                cb.addItem("지금 자동제작 설정", "")
                for t in topics:
                    cb.addItem("📚 " + t, t)
                cb.setCurrentIndex(max(0, cb.findData(o["topics"].get(s, ""))))
                cb.currentIndexChanged.connect(lambda _=0, s=s, cb=cb: self.oc_topic(s, cb.currentData()))
                h.addWidget(cb)
            w = QFrame()
            w.setObjectName("prow")
            w.setLayout(h)
            self.oc_phone_box.addWidget(w)
        self.oc_bulk.clear()
        self.oc_bulk.addItem("지금 자동제작 설정", "")
        for t in topics:
            self.oc_bulk.addItem("📚 " + t, t)
        self.oc_bulk.parentWidget().setVisible(bool(topics))
        chosen = [s for s in o["phones"] if s in reg]
        per = o["per"]
        names = ", ".join(f"«{self.phone_name(s)}»" for s in chosen)
        tset = {o["topics"].get(s, "") for s in chosen}
        st = self.style_cfg()
        a = self.auto_cfg()
        face = {"none": "얼굴 가리기 안 함", "mosaic": "얼굴 모자이크", "blur": "얼굴 흐림"}[st["face_hide"]]
        if len(tset) > 1 or (tset and "" not in tset):
            per_topic = " · ".join(f"«{self.phone_name(s)}» → " + (f"📚 <b>{o['topics'].get(s)}</b>" if o["topics"].get(s) else "지금 자동제작 설정")
                                   for s in chosen)
            first = f"1. <b>폰마다 정한 주제</b>로 AI가 소재를 찾아요 · {per_topic}"
            second = f"2. 캐러셀 <b>{len(chosen) * per}편</b>을 <b>주제마다 저장해 둔 모양·디자인</b>으로 만들어요"
            tail = " — <b>그 주제로 만든 편은 그 주제의 폰에만</b> 올라가요"
        else:
            first = "1. " + self.auto_summary(first_line=True)
            second = (f"2. <b>{a['slides']}장</b>짜리 캐러셀 <b>{len(chosen) * per}편</b>을 «<b>{self.design_name()}</b>» 디자인으로 만들어요 ({face})")
            tail = ""
        music = "인기 음원 넣음" if self.up_cfg()["music"] else "음원 없이"
        self.oc_sum.setText(f"{first}<br>{second}<br>3. 다 만들면 폰 <b>{len(chosen)}대</b>({names or '고른 폰 없음'})의 인스타그램에 "
                            f"<b>{per}편씩 나눠서</b> 바로 올려요{tail} ({music})")
        self.oc_count.setText(f"폰 {len(chosen)}대 × {per}편 = 모두 <b>{len(chosen) * per}편</b>을 만들어요"
                              + (f" (주제 {len(tset)}가지)" if len(tset) > 1 else "")
                              + ". 폰마다 <b>서로 다른 캐러셀</b>이 올라가요. (한 편 만드는 데 5~15분) · 처음엔 1편을 권해요.")
        bad = [c[0] for c in self.oc_checks if not c[1]]
        self.oc_go.setEnabled(not bad and not self.oc_running and bool(self.oc_checks))
        self.oc_why.setText("" if not bad else "준비 점검이 전부 초록색이 되어야 단추가 눌려요. 먼저 해야 할 것: " + ", ".join(bad))

    def oc_pick(self, serial: str, on: bool):
        o = self.oc_cfg()
        o["phones"] = [s for s in self.s.get("phones", {}) if (s in o["phones"] and s != serial) or (on and s == serial)]
        save_settings(self.s)
        if getattr(self, "oc_last", None):
            self.oc_got_check(self.oc_last)     # 폰 체크만 바뀜 — 저장된 점검 결과로 다시 그린다

    def oc_all_phones(self):
        self.oc_cfg()["phones"] = [s for s in self.s.get("phones", {}) if s in self.oc_live]
        save_settings(self.s)
        self.oc_check()

    def oc_topic(self, serial: str, name: str):
        o = self.oc_cfg()
        if name:
            o["topics"][serial] = name
        else:
            o["topics"].pop(serial, None)
        save_settings(self.s)
        self.oc_draw()

    def oc_bulk_set(self):
        for s in self.oc_cfg()["phones"]:
            self.oc_topic(s, self.oc_bulk.currentData())

    def oc_save(self):
        o = self.oc_cfg()
        o["per"] = num(self.oc_per.text(), 1, 1, 10)
        self.oc_per.setText(str(o["per"]))
        save_settings(self.s)
        self.oc_draw()

    # ---------- 돌리기 ----------
    def oc_paint_steps(self):
        st = {"": (0, 0), "make": (1, 0), "upload": (2, 1), "done": (3, 2)}[self.oc_stage]
        for i, l in enumerate(self.oc_steps):
            if i < st[1] or (self.oc_stage == "done"):
                l.setStyleSheet("background:#DCFCE7;border:1px solid #86EFAC;border-radius:12px;padding:8px;")
            elif self.oc_stage and i == st[1]:
                l.setStyleSheet(f"background:white;border:3px solid {G};border-radius:12px;padding:8px;")
            else:
                l.setStyleSheet("background:#F5F6FA;border:1px solid #E6E8EF;border-radius:12px;padding:8px;")
        self.oc_cancel.setVisible(self.oc_stage == "make")

    def oc_start(self, auto: bool = False) -> tuple[bool, str]:
        if self.oc_running:
            return False, "원클릭이 이미 돌고 있어요"
        busy = self.busy_reason("oneclick")
        if busy:
            return False, busy
        o = self.oc_cfg()
        reg = self.s.get("phones", {})
        try:
            live = {d.serial for d in phone.devices() if d.state == "device"} if phone.adb_path() else set()
        except phone.PhoneError:
            live = set()
        chosen = [s for s in o["phones"] if s in reg and s in live]
        if not chosen:
            return False, "고른 폰이 하나도 연결돼 있지 않아요"
        if not auto and len(chosen) < len([s for s in o["phones"] if s in reg]):
            return False, "고른 폰 중 연결 안 된 폰이 있어요"
        if not auto:
            if QMessageBox.question(self, "📤 진짜로 올라가요",
                                    f"폰 {len(chosen)}대 × {o['per']}편을 만든 뒤, 사람이 확인하지 않고 바로 실제 인스타그램 계정에 올려요. "
                                    "시작할까요?") != QMessageBox.Yes:
                return False, "취소했어요"
        jobs = [{"src": "", "topic": o["topics"].get(s, ""), "phone": s} for _ in range(o["per"]) for s in chosen]
        self.oc_running, self.oc_stage, self.oc_skip_upload = True, "make", False
        self.oc_go.setEnabled(False)
        self.oc_paint_steps()
        self.oc_now.setText(f"캐러셀 {len(jobs)}편을 만드는 중…")
        self.mk_jobs_from(jobs, after=self.oc_made, show=False)
        return True, f"폰 {len(chosen)}대 × {o['per']}편 만들어 올리기"

    def oc_cancel_upload(self):
        self.oc_skip_upload = True
        self.oc_now.setText("만든 뒤 올리기를 취소했어요. 만들기만 끝내요.")

    def oc_made(self, done: list, fail: list):
        assign: dict = {}
        held = 0
        for folder, job in self.mk_done_jobs:
            p = posts.read(Path(folder))
            if not p:
                continue
            if p.review:
                held += 1
                continue
            assign.setdefault(job["phone"], []).append(p)
        msg = f"만들기 끝: {len(done)}편 완성" + (f", {len(fail)}편 실패" if fail else "") + \
            (f" (검사에서 확인할 곳이 남은 {held}편은 올리지 않고 남겨 뒀어요)" if held else "")
        if self.oc_skip_upload or not assign:
            self.oc_stage = "done"
            self.oc_running = False
            self.oc_now.setText(msg + (" · 올리기는 취소했어요." if self.oc_skip_upload else " · 올릴 편이 없어요."))
            self.oc_paint_steps()
            self.oc_draw()
            return
        self.oc_stage = "upload"
        self.oc_paint_steps()
        ok, why = self.pu_start(auto=True, assign=assign, test=False)
        n = sum(len(v) for v in assign.values())
        names = ", ".join(f"«{self.phone_name(s)}»" for s in assign)
        self.oc_now.setText(msg + (f" · 방금 만든 {n}편을 폰 {len(assign)}대({names})에 나눠 올리는 중" if ok else f" · 올리지 못했어요: {why}"))
        if not ok:
            self.oc_upload_done()

    def oc_upload_done(self):
        self.oc_stage = "done"
        self.oc_running = False
        self.oc_now.setText(self.oc_now.text() + " → 끝났어요. 실제로 올라갔는지는 «폰 업로드» 기록(✅ 올라감)에서 볼 수 있어요.")
        self.oc_paint_steps()
        self.oc_draw()
