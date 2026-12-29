"""⚙ 설정 — AI 연동 · 결과물 폴더 · 필요한 도구(한국어 글자 인식 포함) · 기록·데이터 (설명서 4장 · 14장)."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QComboBox, QFileDialog, QFrame, QHBoxLayout, QLineEdit, QMessageBox, QVBoxLayout

from studio import ai, kit, phone, phoneup, pipeline, tunnel, winocr

from .common import (G, button, card, clear, col, label, note, open_folder, page, pill, row, save_settings, set_pill, stamp,
                     term)

TOOLS = ["폰 연결 도구 (adb)", "사이트 읽기 도구 (볼케이노킷)", "한글 입력 앱 파일 (ADBKeyboard)", "PC 업로드 연결 도구 (cloudflared)",
         "영상 도구 (ffmpeg)"]
GET = {"claude": "https://claude.com/claude-code", "codex": "https://developers.openai.com/codex/cli"}


class SettingsMixin:
    def ai_cfg(self) -> dict:
        a = self.s.setdefault("ai", {})
        a.setdefault("engine", "claude")
        a.setdefault("model", "")
        return a

    def tools_status(self) -> dict[str, bool]:
        return {TOOLS[0]: bool(phone.adb_path()), TOOLS[1]: kit.ready()[0], TOOLS[2]: phoneup.KB_APK.is_file(),
                TOOLS[3]: tunnel.exe_path().is_file(), TOOLS[4]: bool(shutil.which("ffmpeg"))}

    def build_settings(self):
        a = self.ai_cfg()
        ai.configure(a["engine"], a["model"])
        # 🤖 AI 연동
        self.ai_rows = {}
        boxes = QHBoxLayout()
        for key, name in ai.ENGINES.items():
            f = QFrame()
            f.setObjectName("pickcard")
            v = QVBoxLayout(f)
            st = pill("확인 중", "wait")
            msg = label("", "small")
            model = QComboBox()
            for mk, mn in ai.MODELS[key]:
                model.addItem(mn, mk)
            model.setCurrentIndex(max(0, model.findData(a["model"] if a["engine"] == key else "")))
            model.currentIndexChanged.connect(lambda _=0, k=key, m=model: self.ai_use(k, m.currentData()))
            link = button("연동하기", lambda k=key: self.ai_link(k), "soft")
            use = button("이걸로 쓰기", lambda k=key, m=model: self.ai_use(k, m.currentData()))
            v.addWidget(row(label(f"<b>{name}</b>", "h2"), st, stretch=True))
            v.addWidget(msg)
            v.addWidget(row(label("모델", "h3"), model, stretch=False))
            v.addWidget(row(link, use, stretch=True))
            v.addWidget(label(f"받는 곳: {GET[key]}", "small"))
            self.ai_rows[key] = (f, st, msg)
            boxes.addWidget(f, 1)
        aic = card(label("🤖 AI 연동", "h2"),
                   label("글쓰기·검사·설명글·명령하기를 맡을 AI를 골라요. 구독 계정으로 로그인한 클로드 코드나 코덱스를 써요(API 키는 쓰지 않아요). "
                         "한쪽이 사용량 한도에 걸리면 다른 쪽으로 바꿔 «이걸로 쓰기»를 누르세요.", "small"),
                   boxes)
        # 📁 결과물 폴더
        self.out_edit = QLineEdit(str(pipeline.OUT))
        self.out_edit.setReadOnly(True)
        outc = card(label("📁 결과물 폴더", "h2"), label("만든 캐러셀이 저장되는 곳이에요.", "small"),
                    row(self.out_edit, button("바꾸기", self.set_out_dir), button("열기", lambda: open_folder(pipeline.OUT))))
        # 🧰 필요한 도구 + 🔤 한국어 글자 인식
        self.tool_box = QVBoxLayout()
        self.tool_log = term(120)
        self.ocr_pill = pill("확인 중", "wait")
        self.ocr_btn = button("설치하기 (관리자 권한 창이 떠요)", self.ocr_install, "soft")
        toolc = card(label("🧰 필요한 도구", "h2"), col(self.tool_box),
                     row(button("빠진 도구 설치", self.tools_install, "soft"), button("↻ 다시 확인", self.tools_refresh), stretch=True),
                     self.tool_log,
                     label("🔤 한국어 글자 인식 (폰 업로드에 필요)", "h2"),
                     row(self.ocr_pill, label("폰 업로드에서 폰 화면의 글자를 읽을 때 써요. 없으면 설치해 주세요.", "small"), stretch=True),
                     self.ocr_btn)
        # 📁 기록·데이터
        datac = card(label("📁 기록·데이터", "h2"),
                     row(button("작업 기록 폴더 열기", lambda: open_folder(pipeline.DATA)), stretch=True),
                     label(f"데이터 위치: {pipeline.DATA}", "small"),
                     label("업로드 중 폰 화면 사진은 이 폴더 안의 «캡처» 폴더에 남아요. 문제가 계속되면 «기록.txt»를 만든 사람에게 보내 주세요. "
                           "설정은 컴퓨터마다 따로 저장돼요.", "small"))
        QTimer.singleShot(400, self.settings_refresh)
        return page(label("⚙ 설정", "h1"), aic, outc, toolc, datac)

    # ---------- AI ----------
    def settings_refresh(self):
        self.ai_refresh()
        self.tools_refresh()

    def ai_refresh(self):
        def work(say):
            return {k: ai.status(k) for k in ai.ENGINES}
        self.run_bg(work, self.ai_show, lambda m: None)

    def ai_show(self, res):
        if not res:
            return
        cur = self.ai_cfg()["engine"]
        for k, (f, st, msg) in self.ai_rows.items():
            ok, why = res[k]
            set_pill(st, ("사용 중 · " if k == cur else "") + ("연동됨" if ok else "연동 안 됨"), "ok" if ok else "bad")
            msg.setText(why)
            f.setStyleSheet(f"QFrame#pickcard{{background:white;border:{3 if k == cur else 1}px solid {G if k == cur else '#E6E8EF'};border-radius:16px;}}"
                            "QFrame#pickcard QLabel{background:white;}")
        self.ai_state = res.get(cur, (False, ""))

    def ai_link(self, key: str):
        try:
            ai.open_login(key)
        except ai.AIError as exc:
            QMessageBox.warning(self, "AI 연동", f"{exc}\n받는 곳: {GET[key]} 에서 설치한 뒤 다시 눌러 주세요.")
            return
        QMessageBox.information(self, "AI 연동", "새로 열린 창에서 구독 계정으로 로그인을 마친 뒤 확인을 누르세요.")
        self.ai_use(key, self.ai_cfg()["model"] if self.ai_cfg()["engine"] == key else "")

    def ai_use(self, key: str, model: str):
        a = self.ai_cfg()
        a.update(engine=key, model=model or "")
        ai.configure(key, model or "")
        save_settings(self.s)
        self.ai_refresh()

    # ---------- 결과물 폴더 ----------
    def set_out_dir(self):
        d = QFileDialog.getExistingDirectory(self, "결과물 폴더", str(pipeline.OUT))
        if not d:
            return
        self.s["out_dir"] = d
        pipeline.OUT = Path(d)
        self.out_edit.setText(d)
        u = self.up_cfg()
        if QMessageBox.question(self, "결과물 폴더", "«폰 업로드»의 «올릴 게시물이 있는 폴더»도 이 폴더로 바꿀까요?") == QMessageBox.Yes:
            u["folder"] = d
            self.pu_folder.setText(d)
        save_settings(self.s)

    # ---------- 도구 ----------
    def tools_refresh(self):
        self.run_bg(lambda say: (self.tools_status(), winocr.installed()), self.tools_show, lambda m: None)

    def tools_show(self, r):
        if not r:
            return
        st, ocr = r
        clear(self.tool_box)
        for name, ok in st.items():
            f = QFrame()
            f.setObjectName("prow")
            h = QHBoxLayout(f)
            h.addWidget(label(name), 1)
            h.addWidget(pill("설치됨", "ok") if ok else pill("없음", "bad"))
            self.tool_box.addWidget(f)
        set_pill(self.ocr_pill, "설치됨" if ocr else "없음", "ok" if ocr else "bad")
        self.ocr_btn.setVisible(not ocr)

    def tools_say(self, m: str):
        self.tool_log.appendPlainText(stamp() + m)

    def tools_install(self):
        st = self.tools_status()

        def work(say):
            done = []
            if not st[TOOLS[0]]:
                say("폰 연결 도구(adb) 받는 중…")
                phone.install_adb()
                done.append("adb")
            if not st[TOOLS[2]]:
                say("한글 입력 앱 파일 받는 중…")
                phoneup.download_keyboard()
                done.append("ADBKeyboard")
            if not st[TOOLS[3]]:
                say("PC 업로드 연결 도구 받는 중…")
                tunnel.install(say)
                done.append("cloudflared")
            if not st[TOOLS[4]]:
                say("영상 도구(ffmpeg) 설치 중… (몇 분 걸려요)")
                if sys.platform == "darwin":
                    raise RuntimeError("맥에서는 터미널에 «brew install ffmpeg» 를 넣어 설치해 주세요. (brew 가 없으면 https://brew.sh 에서 먼저 설치)")
                if not shutil.which("winget"):
                    raise RuntimeError("영상 도구를 설치할 수 없어요(winget 없음). https://ffmpeg.org 에서 받아 주세요.")
                p = subprocess.run(["winget", "install", "-e", "--id", "Gyan.FFmpeg", "--silent", "--accept-package-agreements",
                                    "--accept-source-agreements"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                                   timeout=1200, creationflags=subprocess.CREATE_NO_WINDOW)
                if p.returncode != 0:
                    raise RuntimeError("영상 도구 설치 실패: " + (p.stdout + p.stderr).strip()[-200:])
                done.append("ffmpeg (프로그램을 다시 켜면 잡혀요)")
            if not st[TOOLS[1]]:
                say("볼케이노킷은 크롬 확장이라 여기서 설치할 수 없어요. 크롬에서 볼케이노킷을 켜 주세요.")
            return done

        def fin(done):
            self.tools_say(("✅ 설치했어요: " + ", ".join(done)) if done else ("빠진 도구가 없어요." if done is not None else "설치하지 못했어요."))
            self.tools_refresh()
        self.run_bg(work, fin, self.tools_say)

    def ocr_install(self):
        self.tools_say("한국어 글자 인식 설치 창을 여는 중… 윈도우 «사용자 계정 컨트롤» 창에서 «예»를 눌러 주세요. 몇 분 걸려요.")
        def work(say):
            winocr.install()
            return "ok"

        def fin(r):
            if r == "ok":
                self.tools_say("✅ 한국어 글자 인식을 설치했어요.")
            self.tools_refresh()
        self.run_bg(work, fin, self.tools_say)
