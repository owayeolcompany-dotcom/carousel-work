"""04 정보성(꿀팁) 캐러셀 화면 — 주제·참고 채널/링크 → 전문가 채널 발굴 → 조회수 높은 영상 → 7~9장 제작."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
    QScrollArea, QVBoxLayout, QWidget, QFrame,
)

try:
    from . import tips
except ImportError:
    import tips  # type: ignore


def _label(text: str, name: str = "", wrap: bool = True) -> QLabel:
    lb = QLabel(text)
    if name:
        lb.setObjectName(name)
    lb.setWordWrap(wrap)
    return lb


def _card(*widgets) -> QFrame:
    f = QFrame()
    f.setObjectName("card")
    v = QVBoxLayout(f)
    v.setContentsMargins(28, 24, 28, 24)
    v.setSpacing(14)
    for w in widgets:
        v.addWidget(w) if isinstance(w, QWidget) else v.addLayout(w)
    return f


class _ChannelWorker(QObject):
    done = Signal(list, str)

    def __init__(self, topic: str, ref_input: str, exclude: list[str]):
        super().__init__()
        self.topic, self.ref_input, self.exclude = topic, ref_input, exclude

    def run(self):
        try:
            self.done.emit(tips.find_expert_channels(self.topic, self.ref_input, self.exclude), "")
        except Exception as exc:
            self.done.emit([], str(exc))


class _VideoWorker(QObject):
    done = Signal(list, str)

    def __init__(self, topic: str, channels: list[str]):
        super().__init__()
        self.topic, self.channels = topic, channels

    def run(self):
        try:
            self.done.emit(tips.find_tip_videos(self.topic, self.channels), "")
        except Exception as exc:
            self.done.emit([], str(exc))


class TipsPage(QScrollArea):
    """4번 메뉴: 꿀팁 정보 캐러셀 (7~9장 황금 공식)."""

    def __init__(self, get_settings: Callable[[], dict], save_settings: Callable[[dict], None],
                 on_start: Callable[[str, str, str], None], parent: QWidget | None = None):
        super().__init__(parent)
        self.get_settings = get_settings
        self.save_settings = save_settings
        self.on_start = on_start
        self._shown_channels: list[str] = []
        self._channel_btns: list[tuple[str, QPushButton]] = []
        self._busy = False
        self._ch_thread: QThread | None = None
        self._vid_thread: QThread | None = None

        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(40, 28, 40, 40)
        v.setSpacing(20)

        v.addWidget(_label("꿀팁 정보 캐러셀 만들기", "h1"))
        v.addWidget(_label("계정 주제에 맞는 전문가 채널을 찾고, 조회수 높은 영상으로 7~9장 황금 공식 캐러셀을 만들어요.", "sub"))

        # 1단계: 계정 주제 & 참고 채널/링크
        s = self.get_settings()
        self.topic_in = QLineEdit(s.get("topic", ""))
        self.topic_in.setPlaceholderText("예: 법률 상식, 자동차 정비, 생활 꿀팁")
        self.ref_in = QLineEdit()
        self.ref_in.setPlaceholderText("참고할 채널 이름이나 유튜브 링크 (없으면 비워 두세요)")

        ch_btns = QHBoxLayout()
        self.find_ch_btn = QPushButton("🔍 전문가 채널 찾기")
        self.find_ch_btn.setObjectName("soft")
        self.find_ch_btn.clicked.connect(lambda: self.search_channels(more=False))
        self.more_ch_btn = QPushButton("↻ 같은 분야 다른 전문가 더 찾기")
        self.more_ch_btn.clicked.connect(lambda: self.search_channels(more=True))
        self.more_ch_btn.setEnabled(False)
        ch_btns.addWidget(self.find_ch_btn)
        ch_btns.addWidget(self.more_ch_btn)

        v.addWidget(_card(
            _label("1. 내 계정 주제 (계정의 결을 유지해요)", "h2"),
            self.topic_in,
            _label("참고할 채널 또는 링크 (없으면 AI가 전문가 채널을 찾아 드려요)", "h3"),
            self.ref_in,
            ch_btns,
        ))

        # 2단계: 전문가 채널 고르기
        self.ch_msg = _label("위에서 «전문가 채널 찾기»를 누르면 변호사·노무사·의사·정비사 같은 채널을 보여 드려요.", "sub")
        self.ch_box = QVBoxLayout()
        self.ch_box.setSpacing(10)
        self.find_vid_btn = QPushButton("📺 고른 채널에서 조회수 높은 영상 찾기")
        self.find_vid_btn.setObjectName("soft")
        self.find_vid_btn.clicked.connect(self.search_videos)
        v.addWidget(_card(_label("2. 참고할 전문가 채널 고르기", "h2"), self.ch_msg, self.ch_box, self.find_vid_btn))

        # 3단계: 영상 고르기
        self.vid_msg = _label("전문가 채널을 고른 뒤 «조회수 높은 영상 찾기»를 누르세요.", "sub")
        self.vid_box = QVBoxLayout()
        self.vid_box.setSpacing(10)
        v.addWidget(_card(_label("3. 조회수 높은 꿀팁 영상 고르기", "h2"), self.vid_msg, self.vid_box))

        # 4단계: 만들기 시작
        self.link_in = QLineEdit()
        self.link_in.setPlaceholderText("여기에 유튜브 링크를 붙여 넣거나 위에서 영상을 고르세요")
        self.account_in = QLineEdit(s.get("account", ""))
        self.start_btn = QPushButton("▶  7~9장 꿀팁 캐러셀 만들기 시작")
        self.start_btn.setObjectName("big")
        self.start_btn.clicked.connect(self._begin)
        v.addWidget(_card(
            _label("4. 유튜브 링크 · 내 계정 이름", "h2"),
            self.link_in,
            _label("내 계정 이름", "h3"),
            self.account_in,
        ))
        v.addWidget(self.start_btn)
        v.addStretch(1)
        self.setWidget(inner)

    def refresh_from_settings(self) -> None:
        s = self.get_settings()
        if not self.topic_in.text().strip():
            self.topic_in.setText(s.get("topic", ""))
        self.account_in.setText(s.get("account", ""))

    def _clear_layout(self, lay: QVBoxLayout) -> None:
        while lay.count():
            w = lay.takeAt(0).widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def search_channels(self, more: bool = False) -> None:
        if self._busy:
            return
        topic = self.topic_in.text().strip()
        if not topic:
            QMessageBox.information(self, "주제 필요", "먼저 내 계정 주제(예: 자동차 정비, 법률 상식)를 적어 주세요.")
            return
        s = self.get_settings()
        s["topic"] = topic
        self.save_settings(s)

        if not more:
            self._shown_channels.clear()
        self._busy = True
        self.find_ch_btn.setEnabled(False)
        self.more_ch_btn.setEnabled(False)
        self.ch_msg.setText(f"«{topic}» 분야의 반응 좋은 전문가 채널을 찾는 중이에요… (15~30초)")

        self._ch_thread = QThread()
        self._ch_worker = _ChannelWorker(topic, self.ref_in.text().strip(), list(self._shown_channels))
        self._ch_worker.moveToThread(self._ch_thread)
        self._ch_thread.started.connect(self._ch_worker.run)
        self._ch_worker.done.connect(self._on_channels)
        self._ch_worker.done.connect(self._ch_thread.quit)
        self._ch_thread.start()

    def _on_channels(self, rows: list, err: str) -> None:
        self._busy = False
        self.find_ch_btn.setEnabled(True)
        self.more_ch_btn.setEnabled(True)
        if err:
            self.ch_msg.setText("전문가 채널을 찾지 못했어요: " + err)
            return
        self._clear_layout(self.ch_box)
        self._channel_btns.clear()
        if not rows:
            self.ch_msg.setText("새로 추천할 전문가 채널이 없어요. 주제를 조금 넓히거나 다시 눌러 보세요.")
            return
        self.ch_msg.setText("원하는 채널을 여러 개 눌러 고른 뒤 아래 «조회수 높은 영상 찾기»를 누르세요.")
        for idx, r in enumerate(rows):
            ch = r["channel"]
            self._shown_channels.append(ch)
            reason = r.get("reason") or "관련 분야 전문가"
            b = QPushButton(f"✔  {ch}\n     {reason}")
            b.setObjectName("pick")
            b.setCheckable(True)
            b.setChecked(idx < 2)
            self._channel_btns.append((ch, b))
            self.ch_box.addWidget(b)

    def search_videos(self) -> None:
        if self._busy:
            return
        topic = self.topic_in.text().strip()
        if not topic:
            QMessageBox.information(self, "주제 필요", "먼저 내 계정 주제를 적어 주세요.")
            return
        picked = [ch for ch, b in self._channel_btns if b.isChecked()]
        self._busy = True
        self.find_vid_btn.setEnabled(False)
        self.vid_msg.setText("조회수 높은 미사용 꿀팁 영상을 찾는 중이에요… (10~20초)")

        self._vid_thread = QThread()
        self._vid_worker = _VideoWorker(topic, picked)
        self._vid_worker.moveToThread(self._vid_thread)
        self._vid_thread.started.connect(self._vid_worker.run)
        self._vid_worker.done.connect(self._on_videos)
        self._vid_worker.done.connect(self._vid_thread.quit)
        self._vid_thread.start()

    def _on_videos(self, rows: list, err: str) -> None:
        self._busy = False
        self.find_vid_btn.setEnabled(True)
        if err:
            self.vid_msg.setText("영상을 찾지 못했어요: " + err)
            return
        self._clear_layout(self.vid_box)
        if not rows:
            self.vid_msg.setText("아직 안 쓴 꿀팁 영상이 없어요. 다른 전문가 채널을 더 찾아 보세요.")
            return
        self.vid_msg.setText("아직 안 쓴 조회수 높은 영상이에요. 하나를 누르면 아래 링크에 들어가요.")
        for i, r in enumerate(rows[:6], 1):
            sub = f"{r['channel']} · 조회수 {r['views']:,}회"
            b = QPushButton(f"{i}.  {r['title'][:46]}\n     {sub}")
            b.setObjectName("pick")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, btn=b, url=r["url"]: self._pick_video(btn, url))
            self.vid_box.addWidget(b)

    def _pick_video(self, btn: QPushButton, url: str) -> None:
        for i in range(self.vid_box.count()):
            w = self.vid_box.itemAt(i).widget()
            if w is not btn and isinstance(w, QPushButton):
                w.setChecked(False)
        btn.setChecked(True)
        self.link_in.setText(url)

    def _begin(self) -> None:
        url = self.link_in.text().strip()
        acc = self.account_in.text().strip()
        topic = self.topic_in.text().strip()
        if not url:
            QMessageBox.information(self, "링크 필요", "먼저 유튜브 링크를 넣거나 위에서 영상을 골라 주세요.")
            return
        if not acc:
            QMessageBox.information(self, "계정 이름 필요", "내 계정 이름을 적어 주세요.")
            return
        s = self.get_settings()
        s["account"] = acc
        if topic:
            s["topic"] = topic
        self.save_settings(s)
        self.on_start(url, acc, topic)
