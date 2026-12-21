"""➕ 내 캐러셀·릴스 넣기 — 다른 곳에서 만든 사진·릴스 영상을 «올라갈 게시물»에 넣는다 (설명서 9.7 · 9.8).

원본은 건드리지 않고 «올릴 게시물이 있는 폴더» 안에 사본을 만든다.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps
from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget)

from studio import ai, pipeline, posts

from .common import FnWorker, button, clear, label, note, row, save_settings, seg, toggle

PHOTO = "사진 (*.jpg *.jpeg *.png *.webp *.heic *.gif *.bmp *.tif *.tiff)"
VIDEO = "릴스 영상 (*.mp4 *.mov *.m4v)"
SHAPES = [("keep", "그대로 넣기"), ("45", "세로 4:5 로 맞추기 (안 잘림)"), ("11", "정사각으로 맞추기 (안 잘림)")]
_FLAGS = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0

CAPTION = """아래 인스타그램 {what}을 직접 보고 게시물 설명글을 쓴다. {seen_rule}
규칙: 첫 줄은 궁금하게 만드는 훅 한 줄, 빈 줄, 본문 2~3문장(«~음/~함» 말투, 문장마다 빈 줄), 빈 줄, 해시태그 정확히 5개 한 줄.
사진에 없는 내용은 지어내지 않는다. {hint}
JSON: {{"seen":"AI가 본 내용 한 줄","caption":"설명글 전체"}}"""


# ---------- 사진·영상 도구 ----------
def open_image(p: Path) -> Image.Image:
    if p.suffix.lower() == ".heic":
        try:
            import pillow_heif
            pillow_heif.register_heif_opener()
        except ImportError as exc:
            raise ValueError("HEIC(아이폰) 사진을 여는 부품이 없어요. «업데이트»를 눌러 부품을 받아 주세요.") from exc
    im = Image.open(p)
    im = ImageOps.exif_transpose(im)
    return im.convert("RGB")


def fit(im: Image.Image, shape: str) -> Image.Image:
    """사진 전체가 다 보이게 넣고, 남는 자리는 같은 사진을 흐리게 깔아 채운다."""
    if shape == "keep":
        return im
    w = 1080
    h = 1350 if shape == "45" else 1080
    bg = ImageOps.fit(im, (w, h)).filter(ImageFilter.GaussianBlur(40))
    fg = ImageOps.contain(im, (w, h))
    bg.paste(fg, ((w - fg.width) // 2, (h - fg.height) // 2))
    return bg


def _ff(name: str) -> str:
    exe = shutil.which(name)
    if not exe:
        raise ValueError(f"영상 도구({name})가 없어요.")
    return exe


def video_info(p: Path) -> dict:
    out = subprocess.run([_ff("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height:format=duration", "-of", "json", str(p)],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, creationflags=_FLAGS)
    d = json.loads(out.stdout or "{}")
    st = (d.get("streams") or [{}])[0]
    return dict(w=int(st.get("width") or 0), h=int(st.get("height") or 0), sec=float((d.get("format") or {}).get("duration") or 0),
                mb=p.stat().st_size / 1e6)


def video_frame(p: Path, at: float = 1.0) -> Path:
    """영상의 한 장면을 미리보기 그림으로 (한 번 뽑은 것은 다시 쓴다)."""
    key = hashlib.md5(f"{p}|{p.stat().st_mtime}|{at}".encode()).hexdigest()[:12]
    out = pipeline.DATA / "미리보기" / f"reels_{key}.jpg"
    if not out.is_file():
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([_ff("ffmpeg"), "-nostdin", "-y", "-ss", f"{at:.2f}", "-i", str(p), "-frames:v", "1", "-q:v", "3", str(out)],
                       capture_output=True, timeout=60, creationflags=_FLAGS)
    return out


def ai_caption(images: list[Path] = (), video: Path | None = None, hint: str = "") -> tuple[str, str]:
    """사진(또는 영상 장면 몇 장) 속 글과 그림을 직접 보고 설명글을 쓴다 → (본 내용, 설명글)."""
    if video:
        sec = max(1.0, video_info(video)["sec"])
        pics = [video_frame(video, sec * f) for f in (0.1, 0.35, 0.6, 0.85)]
        what, rule = "릴스 영상에서 뽑은 장면들", "장면 속 글(자막)과 그림을 보고 쓴다. 소리는 듣지 못했으니 말로만 나오는 내용은 쓰지 않는다."
    else:
        pics = list(images)[:10]
        what, rule = "캐러셀 사진들(순서대로)", "사진 속 글과 그림을 직접 읽고 쓴다."
    d = ai.ask_json(CAPTION.format(what=what, seen_rule=rule, hint=f"사용자 한마디: {hint}" if hint.strip() else ""),
                    [str(p) for p in pics], timeout=600)
    return str(d.get("seen", "")), str(d.get("caption", "")).strip()


def ai_captions(items: list[posts.Post], say=lambda m: None) -> int:
    """설명글 없는 게시물마다 AI가 써서 넣는다."""
    for i, p in enumerate(items, 1):
        say(f"✨ 설명글 쓰는 중 ({i}/{len(items)}) {p.name}")
        _seen, cap = ai_caption(p.images, p.video)
        (p.folder / "설명글.txt").write_text(cap, "utf-8")
    return len(items)


class Draft:
    """넣을 게시물 한 편 (사진 여러 장 또는 릴스 영상 하나)."""

    def __init__(self, files: list[Path], name: str = "", caption: str = ""):
        self.video = files[0] if files and files[0].suffix.lower() in posts.VID else None
        self.images = [] if self.video else list(files)[:10]
        self.name, self.caption, self.seen, self.shape, self.hint = name, caption, "", "keep", ""


def drafts_from_folder(folder: Path) -> list[Draft]:
    """폴더째 넣기 — 하위 폴더 하나가 게시물 하나(사진은 이름 순), 하위 폴더가 없으면 그 폴더가 한 편.
    영상은 하나하나가 릴스 한 편, 이름이 같은 .txt 가 있으면 그 설명글."""
    out: list[Draft] = []

    def one(d: Path):
        files = sorted(p for p in d.iterdir() if p.is_file())
        for v in (p for p in files if p.suffix.lower() in posts.VID):
            t = v.with_suffix(".txt")
            out.append(Draft([v], v.stem, t.read_text("utf-8", errors="ignore") if t.is_file() else ""))
        imgs = [p for p in files if p.suffix.lower() in posts.IMG]
        if imgs:
            txt = next((p for p in files if p.suffix.lower() == ".txt" and p.stem not in {v.stem for v in files if v.suffix.lower() in posts.VID}), None)
            out.append(Draft(imgs, d.name, txt.read_text("utf-8", errors="ignore") if txt else ""))
    subs = sorted(p for p in folder.iterdir() if p.is_dir())
    for d in subs or [folder]:
        one(d)
    return out


def save_draft(d: Draft, root: Path, ai_fill: bool) -> Path:
    """사본을 «올릴 게시물이 있는 폴더»에 만든다. 원본은 건드리지 않는다."""
    if ai_fill and not d.caption.strip():
        d.seen, d.caption = ai_caption(d.images, d.video, d.hint)
    safe = "".join(c for c in (d.name or "내 게시물") if c not in '\\/:*?"<>|').strip()[:30] or "내 게시물"
    out = root / f"{time.strftime('%m%d_%H%M%S')}_{safe}"
    out.mkdir(parents=True, exist_ok=False)
    if d.video:
        shutil.copy2(d.video, out / ("01" + d.video.suffix.lower()))
    else:
        for i, f in enumerate(d.images, 1):
            fit(open_image(f), d.shape).save(out / f"{i:02d}.jpg", quality=95)
    (out / "설명글.txt").write_text(d.caption.strip(), "utf-8")
    return out


class _AIJob(QObject):
    done = Signal(str, str, str)

    def __init__(self, d: Draft):
        super().__init__()
        self.d = d

    def run(self):
        try:
            seen, cap = ai_caption(self.d.images, self.d.video, self.d.hint)
            self.done.emit(seen, cap, "")
        except Exception as exc:  # 화면에 쉬운 말로 보여 준다
            self.done.emit("", "", str(exc))


class AddDialog(QDialog):
    def __init__(self, main, root: Path):
        super().__init__(main)
        self.main, self.root = main, root
        self.cfg = main.up_cfg()
        self.drafts: list[Draft] = []
        self.cur = 0
        self.setWindowTitle("➕ 내 캐러셀·릴스 넣기")
        self.resize(1100, 860)
        outer = QVBoxLayout(self)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        inner = QWidget()
        self.v = QVBoxLayout(inner)
        self.v.setSpacing(12)
        sc.setWidget(inner)
        outer.addWidget(sc)
        head = QHBoxLayout()
        head.addWidget(label("➕ 내 캐러셀·릴스 넣기", "h1"), 1)
        head.addWidget(button("닫기", self.accept))
        self.v.addLayout(head)
        self.v.addWidget(label("다른 곳에서 만든 캐러셀 사진을 넣으면, 프로그램이 만든 것과 똑같이 «올라갈 게시물»에 들어가요. "
                               "사진은 JPG · PNG · WEBP · HEIC(아이폰) · GIF · BMP · TIFF 등 어떤 형식이든 되고, 한 게시물에 <b>10장까지</b>예요. "
                               "릴스 영상(MP4 · MOV)도 넣을 수 있어요 — 영상 하나가 릴스 한 편이에요.", "sub"))
        self.v.addWidget(row(button("🖼 사진 고르기", self.pick_photos, "soft"), button("🎬 릴스 영상 고르기", self.pick_videos, "soft"),
                             button("📁 폴더째 넣기 (여러 편 한꺼번에)", self.pick_folder, "soft"), stretch=True))
        self.body = QVBoxLayout()
        self.v.addLayout(self.body)
        self.v.addStretch(1)
        self.render()

    # ---------- 고르기 ----------
    def pick_photos(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "사진 고르기", "", PHOTO)
        if fs:
            if self.drafts and not self.drafts[self.cur].video:
                d = self.drafts[self.cur]
                d.images = (d.images + sorted(map(Path, fs)))[:10]
            else:
                self.drafts.append(Draft(sorted(map(Path, fs))))
                self.cur = len(self.drafts) - 1
            self.render()

    def pick_videos(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "릴스 영상 고르기", "", VIDEO)
        for f in sorted(map(Path, fs)):
            self.drafts.append(Draft([f], f.stem))
        if fs:
            self.cur = len(self.drafts) - len(fs)
            self.render()

    def pick_folder(self):
        d = QFileDialog.getExistingDirectory(self, "폴더째 넣기")
        if d:
            found = drafts_from_folder(Path(d))
            if not found:
                QMessageBox.information(self, "폴더째 넣기", "그 폴더에 사진이나 영상이 없어요.")
                return
            self.drafts += found
            self.cur = len(self.drafts) - len(found)
            self.render()

    # ---------- 화면 ----------
    def render(self):
        clear(self.body)
        if not self.drafts:
            self.body.addWidget(label("위에서 사진이나 영상을 골라 주세요.", "sub"))
            return
        d = self.drafts[self.cur]
        n = len(self.drafts)
        if n > 1:
            nav = QHBoxLayout()
            nav.addWidget(button("◀ 앞 편", lambda: self.go(self.cur - 1)))
            nav.addWidget(label(f"<b>{self.cur + 1} / {n}편</b>", "h3", wrap=False))
            nav.addWidget(button("다음 편 ▶", lambda: self.go(self.cur + 1)))
            for i, x in enumerate(self.drafts):
                c = QPushButton(str(i + 1))
                c.setObjectName("chip")
                c.setCheckable(True)
                c.setChecked(i == self.cur)
                if x.caption.strip():
                    c.setStyleSheet("QPushButton{background:#DCFCE7;border-color:#86EFAC;}")
                c.clicked.connect(lambda _=False, i=i: self.go(i))
                nav.addWidget(c)
            nav.addStretch(1)
            rm = button("이 편 빼기", self.drop)
            rm.setObjectName("danger")
            nav.addWidget(rm)
            self.body.addLayout(nav)
        if d.video:
            info = video_info(d.video)
            self.body.addWidget(label(f"릴스 영상 길이 {int(info['sec']) // 60}:{int(info['sec']) % 60:02d} · {info['w']}×{info['h']} · "
                                      f"{info['mb']:.1f}MB — 영상은 손대지 않고 그대로 올려요", "sub"))
            warn = []
            if info["w"] > info["h"]:
                warn.append("가로 영상이에요. 릴스는 세로(9:16)를 권해요.")
            if info["sec"] > 180:
                warn.append("3분이 넘어요. 릴스는 3초~3분을 권해요.")
            if info["sec"] < 3:
                warn.append("3초보다 짧아요.")
            if warn:
                self.body.addWidget(note(" ".join(warn), "warn"))
            pic = QLabel()
            pic.setPixmap(QPixmap(str(video_frame(d.video))).scaledToHeight(260, Qt.SmoothTransformation))
            self.body.addWidget(pic)
            self.body.addWidget(label(d.video.name, "small"))
        else:
            self.body.addWidget(label(f"사진 {len(d.images)}장 · 왼쪽이 첫 장이에요. ◀ ▶ 로 순서를 바꾸고 ✕ 로 빼요", "h3"))
            strip = QHBoxLayout()
            sizes = []
            for i, f in enumerate(d.images):
                box = QVBoxLayout()
                try:
                    with Image.open(f) as im:
                        sizes.append(im.size)
                        res = f"{im.size[0]}×{im.size[1]}"
                except OSError:
                    res = "열 수 없음"
                pic = QLabel()
                pic.setPixmap(QPixmap(str(f)).scaled(120, 150, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                box.addWidget(label(f"<b>{i + 1}</b>", "small"))
                box.addWidget(pic)
                box.addWidget(label(res, "small"))
                box.addWidget(row(button("◀", lambda i=i: self.move(i, -1)), button("▶", lambda i=i: self.move(i, 1)),
                                  button("✕", lambda i=i: self.remove(i))))
                w = QWidget()
                w.setObjectName("plain")
                w.setLayout(box)
                strip.addWidget(w)
            if len(d.images) < 10:
                strip.addWidget(button("+ 사진 더 넣기", self.pick_photos))
            strip.addStretch(1)
            sw = QWidget()
            sw.setObjectName("plain")
            sw.setLayout(strip)
            self.body.addWidget(sw)
            self.body.addWidget(label("사진 모양", "h3"))
            sh = seg(SHAPES, d.shape, lambda k: (setattr(d, "shape", k), self.render()))
            self.body.addWidget(sh[0])
            self.body.addWidget(label({"keep": "사진을 손대지 않고 그대로 넣어요.",
                                       "45": "사진 전체가 다 보이게 세로 4:5 로 넣고, 남는 자리는 같은 사진을 흐리게 깔아 채워요.",
                                       "11": "사진 전체가 다 보이게 정사각으로 넣고, 남는 자리는 같은 사진을 흐리게 깔아 채워요."}[d.shape], "small"))
            ratios = {round(w / h, 2) for w, h in sizes if h}
            if d.shape == "keep" and sizes and (len(ratios) > 1 or min(w / h for w, h in sizes) < 0.8):
                self.body.addWidget(note("사진이 세로로 너무 길거나 사진마다 모양이 달라서 인스타가 잘라 버릴 수 있어요. "
                                         "«세로 4:5 로 맞추기»를 권해요.", "warn"))
        # 설명글
        self.body.addWidget(label("설명글 (선택) — 게시물 본문에 들어가는 글 · 비워 두면 설명글 없이 올라가요 · 해시태그는 <b>5개까지만</b> 올라가요", "h3"))
        hint = QLineEdit(d.hint)
        hint.setPlaceholderText("(선택) AI에게 한마디 — 예: 친근한 말투로, 맨 끝에 질문 한 줄")
        hint.editingFinished.connect(lambda: setattr(d, "hint", hint.text()))
        self.ai_btn = button("✨ AI로 다시 만들기" if d.seen else "✨ AI로 설명글 만들기", lambda: self.make_ai(hint), "big")
        self.body.addWidget(row(self.ai_btn, hint))
        self.body.addWidget(label("AI가 사진 속 글과 그림을 직접 읽고 써요. 사진에 없는 내용은 지어내지 않아요. (설정에서 연동한 클로드 코드·코덱스를 써요)"
                                  if not d.video else "AI가 영상에서 장면 몇 장을 뽑아 화면 속 글(자막)과 그림을 보고 써요. 소리는 듣지 못해요.", "small"))
        if d.seen:
            self.body.addWidget(note(f"AI가 본 내용: {d.seen} — 마음에 안 들면 고치거나 다시 눌러요."))
        self.cap = QPlainTextEdit(d.caption)
        self.cap.setMinimumHeight(170)
        self.cap.textChanged.connect(lambda: setattr(d, "caption", self.cap.toPlainText()))
        self.body.addWidget(self.cap)
        self.body.addWidget(toggle("비워 둔 설명글은 넣을 때 AI가 써서 넣기 (꺼 두면 설명글 없이 넣어요)", self.cfg["caption_ai"],
                                   lambda on: (self.cfg.update(caption_ai=on), save_settings(self.main.s))))
        self.body.addWidget(label("게시물 이름 (선택) — 목록에서 알아보기 위한 이름 · 인스타그램에는 올라가지 않아요", "h3"))
        nm = QLineEdit(d.name)
        nm.setPlaceholderText("예: 소방관 편지")
        nm.textChanged.connect(lambda t: setattr(d, "name", t))
        self.body.addWidget(nm)
        self.msg = label("", "sub")
        nocap = [x for x in self.drafts if not x.caption.strip()]
        where = f"넣는 곳: {self.root}" + (f" · 설명글이 없는 {len(nocap)}편은 설명글 없이 넣어요" if n > 1 and nocap and not self.cfg["caption_ai"] else "")
        self.body.addWidget(label(where, "small"))
        bottom = QHBoxLayout()
        if n > 1:
            if nocap:
                bottom.addWidget(button(f"✨ 설명글 없는 {len(nocap)}편 전부 AI로", self.ai_all, "soft"))
            bottom.addWidget(button("이 편만 넣기", lambda: self.save([d])))
            bottom.addWidget(button(f"전부 넣기 ({n}편)", lambda: self.save(list(self.drafts)), "big"))
        else:
            bottom.addWidget(button("올라갈 게시물에 넣기", lambda: self.save([d]), "big"))
        self.body.addLayout(bottom)
        self.body.addWidget(self.msg)

    def go(self, i: int):
        self.cur = max(0, min(len(self.drafts) - 1, i))
        self.render()

    def drop(self):
        self.drafts.pop(self.cur)
        self.cur = max(0, min(self.cur, len(self.drafts) - 1))
        self.render()

    def move(self, i: int, step: int):
        im = self.drafts[self.cur].images
        j = i + step
        if 0 <= j < len(im):
            im[i], im[j] = im[j], im[i]
            self.render()

    def remove(self, i: int):
        self.drafts[self.cur].images.pop(i)
        if not self.drafts[self.cur].images:
            self.drop()
        else:
            self.render()

    # ---------- AI ----------
    def make_ai(self, hint: QLineEdit):
        d = self.drafts[self.cur]
        d.hint = hint.text()
        self.ai_btn.setEnabled(False)
        self.ai_btn.setText("✨ 쓰는 중… (보통 1분 안팎)")
        self.th = QThread()
        self.job = _AIJob(d)
        self.job.moveToThread(self.th)
        self.th.started.connect(self.job.run)
        self.ai_draft = d
        self.job.done.connect(self.ai_got)       # 대화창(주 스레드)의 메서드에 이어야 화면을 안전하게 바꾼다
        self.th.start()

    def ai_got(self, seen: str, cap: str, err: str):
        self.ai_done(self.ai_draft, seen, cap, err)

    def ai_done(self, d: Draft, seen: str, cap: str, err: str):
        self.th.quit()
        self.th.wait()
        if err:
            QMessageBox.warning(self, "AI 설명글", "설명글을 못 만들었어요: " + err)
        else:
            d.seen, d.caption = seen, cap
        self.render()

    def ai_all(self):
        items = [x for x in self.drafts if not x.caption.strip()]
        self.msg.setText(f"✨ 설명글 없는 {len(items)}편을 AI가 차례로 쓰는 중…")

        def work(say):
            for i, x in enumerate(items, 1):
                say(f"✨ {i}/{len(items)}편 쓰는 중")
                x.seen, x.caption = ai_caption(x.images, x.video, x.hint)
            return len(items)
        self.main.run_bg(work, lambda _r: self.render(), self.msg.setText)

    # ---------- 넣기 ----------
    def save(self, items: list[Draft]):
        self.msg.setText("넣는 중…" + (" (비워 둔 설명글은 AI가 쓰는 중)" if self.cfg["caption_ai"] else ""))
        fill = self.cfg["caption_ai"]

        def work(say):
            out = []
            for i, x in enumerate(items, 1):
                say(f"넣는 중 ({i}/{len(items)})")
                out.append(save_draft(x, self.root, fill))
            return out

        def done(out):
            if out is None:
                return
            for x in items:
                if x in self.drafts:
                    self.drafts.remove(x)
            self.cur = 0
            self.render()
            self.msg.setText(f"✅ {len(out)}편을 «올라갈 게시물»에 넣었어요.")
            if not self.drafts:
                self.accept()
        self.main.run_bg(work, done, self.msg.setText)
