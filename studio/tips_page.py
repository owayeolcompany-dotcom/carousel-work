"""app.py 용 4번 타일(꿀팁 정보 캐러셀) 화면 구현.

app.py 의 Main 클래스에 그대로 메서드로 합치거나, 믹스인으로 상속해 사용할 수 있다.
"""
from __future__ import annotations

import time
from PySide6.QtCore import QThread
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class TipsPageMixin:
    """4. 꿀팁 정보 캐러셀 화면 (계정 주제·참고 링크 질문 → 전문가 채널 추천/선택 → 고조회수 소재 → 7~9장 제작)."""

    def build_tips(self):
        self.tips_topic = QLineEdit(self.s.get("tips_topic") or self.s.get("topic", ""))
        self.tips_topic.setPlaceholderText("예: 법률 상식, 자동차 정비, 생활 꿀팁")

        self.tips_ref = QLineEdit(self.s.get("tips_ref", ""))
        self.tips_ref.setPlaceholderText("참고할 채널명이나 링크 (없으면 비워 두세요 — 전문가 채널을 찾아 드려요)")

        self.tips_account = QLineEdit(self.s.get("account", ""))

        btn_row = QHBoxLayout()
        self.tips_find_ch_btn = QPushButton("🔍 전문가 채널 찾기")
        self.tips_find_ch_btn.setObjectName("soft")
        self.tips_find_ch_btn.clicked.connect(lambda: self.fetch_tip_channels(more=False))

        self.tips_more_ch_btn = QPushButton("➕ 같은 분야 채널 더 찾기")
        self.tips_more_ch_btn.setEnabled(False)
        self.tips_more_ch_btn.clicked.connect(lambda: self.fetch_tip_channels(more=True))

        btn_row.addWidget(self.tips_find_ch_btn, 2)
        btn_row.addWidget(self.tips_more_ch_btn, 1)
        btn_row_w = QWidget()
        btn_row_w.setObjectName("plain")
        btn_row_w.setLayout(btn_row)

        step1 = self._card(
            self._label("① 내 계정 주제와 참고 채널/링크를 알려주세요", "h2"),
            self._label("정한 주제의 결이 흐트러지지 않게 같은 분야의 전문가 채널(변호사·노무사·의사·정비사 등)만 찾아요.", "sub"),
            self._label("내 계정 주제", "h3"),
            self.tips_topic,
            self._label("참고할 채널이나 링크 (선택)", "h3"),
            self.tips_ref,
            btn_row_w,
        )

        self.tips_ch_msg = self._label("위에서 주제를 적고 «전문가 채널 찾기»를 누르세요. 링크가 없어도 반응 좋은 채널을 골라 드려요.", "sub")
        self.tips_ch_box = QVBoxLayout()
        self.tips_ch_box.setSpacing(8)
        self.tips_channels: list[dict] = []
        self.tips_ch_checks: list[QCheckBox] = []

        self.tips_find_vid_btn = QPushButton("🔥 고른 채널에서 조회수 높았던 소재 찾기")
        self.tips_find_vid_btn.setObjectName("soft")
        self.tips_find_vid_btn.setEnabled(False)
        self.tips_find_vid_btn.clicked.connect(self.fetch_tip_videos)

        step2 = self._card(
            self._label("② 반응 좋은 전문가 채널 고르기", "h2"),
            self.tips_ch_msg,
            self.tips_ch_box,
            self.tips_find_vid_btn,
        )

        self.tips_vid_msg = self._label("채널을 고른 뒤 위 버튼을 누르면 조회수가 높았던 꿀팁 영상을 보여 드려요.", "sub")
        self.tips_vid_box = QVBoxLayout()
        self.tips_vid_box.setSpacing(8)
        step3 = self._card(
            self._label("③ 조회수 높았던 꿀팁 소재 고르기", "h2"),
            self.tips_vid_msg,
            self.tips_vid_box,
        )

        self.tips_link = QLineEdit()
        self.tips_link.setPlaceholderText("여기에 유튜브 링크를 붙여 넣거나 위 소재를 누르세요")
        self.tips_start = QPushButton("▶  꿀팁 캐러셀 만들기 시작 (7~9장 황금 공식)")
        self.tips_start.setObjectName("big")
        self.tips_start.clicked.connect(self.begin_tips)

        step4 = self._card(
            self._label("④ 선택한 소재 링크 & 내 계정 이름", "h2"),
            self.tips_link,
            self._label("내 계정 이름", "h3"),
            self.tips_account,
        )

        return self._page(
            self._label("꿀팁 정보 캐러셀", "h1"),
            self._label("저장·공유가 잘 되는 7~9장 황금 공식으로 정보성 캐러셀을 만들어요.", "sub"),
            step1,
            step2,
            step3,
            step4,
            self.tips_start,
        )

    def open_tips(self):
        self.tips_account.setText(self.s.get("account", ""))
        self.go(self.tips_pg)

    def _clear_layout(self, box: QVBoxLayout):
        while box.count():
            w = box.takeAt(0).widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def fetch_tip_channels(self, more: bool = False):
        if getattr(self, "tips_busy", False):
            return
        topic = self.tips_topic.text().strip()
        if not topic:
            QMessageBox.information(self, "주제 필요", "먼저 내 계정 주제(예: 법률 상식, 자동차 정비, 생활 꿀팁)를 적어 주세요.")
            return
        ref = self.tips_ref.text().strip()
        self.s["tips_topic"] = topic
        self.s["tips_ref"] = ref
        self._save_settings(self.s)

        exclude = [c["channel"] for c in self.tips_channels] if more else []
        self.tips_busy = True
        self.tips_find_ch_btn.setEnabled(False)
        self.tips_more_ch_btn.setEnabled(False)
        self.tips_ch_msg.setText(f"«{topic}» 분야에서 반응 좋은 전문가 채널을 찾는 중이에요… (10~30초)")

        from studio import tips as tips_mod
        self.tips_rt = QThread()
        self.tips_rw = self._rec_worker("more" if more else "init", lambda: tips_mod.find_expert_channels(topic, ref, exclude=exclude))
        self.tips_rw.moveToThread(self.tips_rt)
        self.tips_rt.started.connect(self.tips_rw.run)
        self.tips_rw.done.connect(lambda k, rows, err: self._got_tip_channels(k == "more", rows, err))
        self.tips_rw.done.connect(self.tips_rt.quit)
        self.tips_rt.start()

    def _got_tip_channels(self, more: bool, rows: list, err: str):
        self.tips_busy = False
        self.tips_find_ch_btn.setEnabled(True)
        if err:
            self.tips_ch_msg.setText("전문가 채널을 못 찾았어요: " + err)
            return
        if not more:
            self.tips_channels = rows
            self._clear_layout(self.tips_ch_box)
            self.tips_ch_checks = []
        else:
            existing = {c["channel"] for c in self.tips_channels}
            rows = [r for r in rows if r["channel"] not in existing]
            self.tips_channels.extend(rows)

        for r in rows:
            why = f" — {r['reason']}" if r.get("reason") else ""
            cb = QCheckBox(f"{r['channel']} (조회수 {r['views']:,}회 · {r['sample_title'][:32]}){why}")
            cb.setChecked(True)
            cb.setStyleSheet("QCheckBox{background:white;padding:8px;font-size:19px;font-weight:700;}")
            self.tips_ch_checks.append(cb)
            self.tips_ch_box.addWidget(cb)

        has_any = bool(self.tips_channels)
        self.tips_more_ch_btn.setEnabled(has_any)
        self.tips_find_vid_btn.setEnabled(has_any)
        if has_any:
            self.tips_ch_msg.setText(f"전문가 채널 {len(self.tips_channels)}개를 찾았어요. 쓸 채널만 체크한 뒤 아래 버튼을 누르세요.")
        else:
            self.tips_ch_msg.setText("조건에 맞는 전문가 채널을 못 찾았어요. 주제를 조금 더 구체적으로 적어 보세요.")

    def fetch_tip_videos(self):
        if getattr(self, "tips_busy", False):
            return
        topic = self.tips_topic.text().strip()
        ref = self.tips_ref.text().strip()
        selected = [c["channel"] for c, cb in zip(self.tips_channels, self.tips_ch_checks) if cb.isChecked()]
        if not selected:
            QMessageBox.information(self, "채널 선택", "최소 1개 이상의 전문가 채널을 체크해 주세요.")
            return
        self.tips_busy = True
        self.tips_find_vid_btn.setEnabled(False)
        self.tips_vid_msg.setText("고른 채널에서 조회수가 높았던 소재를 모으는 중이에요… (10~30초)")

        from studio import tips as tips_mod
        self.tips_vt = QThread()
        self.tips_vw = self._rec_worker("videos", lambda: tips_mod.find_tip_videos(topic, selected, ref))
        self.tips_vw.moveToThread(self.tips_vt)
        self.tips_vt.started.connect(self.tips_vw.run)
        self.tips_vw.done.connect(self._got_tip_videos)
        self.tips_vw.done.connect(self.tips_vt.quit)
        self.tips_vt.start()

    def _got_tip_videos(self, _key: str, rows: list, err: str):
        self.tips_busy = False
        self.tips_find_vid_btn.setEnabled(True)
        self._clear_layout(self.tips_vid_box)
        if err:
            self.tips_vid_msg.setText("소재를 못 찾았어요: " + err)
            return
        if not rows:
            self.tips_vid_msg.setText("아직 안 쓴 고조회수 소재가 없어요. «같은 분야 채널 더 찾기»를 눌러 보세요.")
            return
        self.tips_vid_msg.setText("조회수가 높았던 순서대로 모았어요. 하나를 누르면 아래 링크에 들어가요.")
        for i, r in enumerate(rows[:8], 1):
            b = QPushButton(f"{i}.  {r['title'][:46]}\n     {r['channel']} · 조회수 {r['views']:,}회")
            b.setObjectName("pick")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, btn=b, u=r["url"]: self._choose_tip_video(btn, u))
            self.tips_vid_box.addWidget(b)

    def _choose_tip_video(self, btn: QPushButton, url: str):
        for i in range(self.tips_vid_box.count()):
            w = self.tips_vid_box.itemAt(i).widget()
            if w and w is not btn:
                w.setChecked(False)
        btn.setChecked(True)
        self.tips_link.setText(url)

    def begin_tips(self):
        url = self.tips_link.text().strip()
        topic = self.tips_topic.text().strip()
        if not topic:
            QMessageBox.information(self, "주제 필요", "내 계정 주제를 입력해 주세요.")
            return
        if not url:
            QMessageBox.information(self, "링크 필요", "꿀팁 소재를 하나 고르거나 유튜브 링크를 넣어 주세요.")
            return
        acc = self.tips_account.text().strip() or self.s["account"]
        ref = self.tips_ref.text().strip()
        self.s.update(account=acc, tips_topic=topic, tips_ref=ref)
        self._save_settings(self.s)
        self.last_mode = "tips"
        self.busy = True
        self.bar.setValue(0)
        self.p_msg.setText("꿀팁 캐러셀 시작하는 중…")
        self.t0 = self.last = time.time()
        self.timer.start(1000)
        self.on_progress(0, 0, "시작하는 중…")
        self.stack.setCurrentWidget(self.run_pg)
        self.th = QThread()
        self.wk = self._worker(url, acc, mode="tips", topic=topic, ref_note=ref)
        self.wk.moveToThread(self.th)
        self.th.started.connect(self.wk.run)
        self.wk.progress.connect(self.on_progress)
        self.wk.finished.connect(self.on_done)
        self.wk.failed.connect(self.on_fail)
        self.wk.finished.connect(self.th.quit)
        self.wk.failed.connect(self.th.quit)
        self.th.start()
