"""올라갈 게시물 목록 — 폰 업로드·PC 업로드·원클릭이 같이 쓴다.

게시물 = 결과물 폴더 안의 폴더 하나(사진 01~10장 + 설명글.txt, 또는 릴스 영상 하나).
한 번 올린 게시물은 «업로드됨.json» 이 생기고 폰·PC 어느 쪽으로도 다시 올리지 않는다.
"""
from __future__ import annotations

import json
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

IMG = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".gif", ".bmp", ".tif", ".tiff"}
VID = {".mp4", ".mov", ".m4v"}
DONE = "업로드됨.json"


@dataclass
class Post:
    folder: Path
    images: list[Path] = field(default_factory=list)
    video: Path | None = None
    caption: str = ""
    uploaded: dict | None = None
    caption_set: bool = False        # 설명글 파일이 있음(비어 있어도 «설명글 없이» 로 정한 것)
    review: bool = False             # 검사에서 «확인할 곳» 이 남음 (원클릭은 올리지 않음)

    @property
    def name(self) -> str:
        return self.folder.name

    @property
    def reels(self) -> bool:
        return self.video is not None

    @property
    def cover(self) -> Path | None:
        return self.images[0] if self.images else None

    @property
    def has_caption(self) -> bool:
        return bool(self.caption.strip())


def read(folder: Path) -> Post | None:
    files = sorted(p for p in folder.iterdir() if p.is_file())
    imgs = [p for p in files if p.suffix.lower() in IMG and p.name[:2].isdigit()]
    if not imgs:   # 다른 곳에서 넣은 사진은 이름 순서 그대로
        imgs = [p for p in files if p.suffix.lower() in IMG and "미리보기" not in p.name]
    vids = [p for p in files if p.suffix.lower() in VID]
    if not imgs and not vids:
        return None
    cap = folder / "설명글.txt"
    if not cap.is_file():
        cap = next((p for p in files if p.suffix.lower() == ".txt" and p.name not in ("확인할 곳.txt",)), cap)
    done = folder / DONE
    if not done.is_file() and (folder / "인스타_업로드.json").is_file():   # 예전 버전에서 올린 기록
        done = folder / "인스타_업로드.json"
    return Post(folder=folder, images=[] if vids else imgs[:10], video=vids[0] if vids else None,
                caption=cap.read_text("utf-8", errors="ignore").strip() if cap.is_file() else "",
                uploaded=json.loads(done.read_text("utf-8")) if done.is_file() else None,
                caption_set=cap.is_file(), review=(folder / "확인할 곳.txt").is_file())


def scan(root: Path) -> list[Post]:
    """만든 순서(오래된 것 먼저)."""
    if not root.is_dir():
        return []
    out = []
    for d in sorted((p for p in root.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))),
                    key=lambda p: p.stat().st_mtime):
        p = read(d)
        if p:
            out.append(p)
    return out


def pending(root: Path) -> list[Post]:
    return [p for p in scan(root) if not p.uploaded]


def mark_uploaded(post: Post, where: str, who: str) -> None:
    (post.folder / DONE).write_text(json.dumps({"when": time.strftime("%Y-%m-%d %H:%M:%S"), "where": where, "who": who},
                                               ensure_ascii=False), "utf-8")


def trash(post: Post, root: Path) -> Path:
    """지운 게시물은 휴지통 폴더로 (되살리기 가능)."""
    t = root / "_휴지통"
    t.mkdir(parents=True, exist_ok=True)
    dst = t / post.name
    if dst.exists():
        dst = t / f"{post.name}_{int(time.time())}"
    shutil.move(str(post.folder), str(dst))
    return dst


def plan(posts: list[Post], targets: list[str], per: int, pins: dict[str, str]) -> tuple[dict[str, list[Post]], list[str]]:
    """게시물을 폰(또는 계정)에 나눈다.

    targets: 고른 폰·계정 이름(순서대로). per: 한 대에 몇 편(0 = 남김없이 고르게).
    pins: {게시물 이름: 폰 이름 | "skip"} — 직접 고른 것이 먼저 그 폰 몫으로 들어가고, «자동» 게시물이 남은 자리를 채운다.
    같은 게시물이 두 곳에 가지 않는다. 돌려주는 값: ({폰: [게시물…]}, 알림 글들)
    """
    notes: list[str] = []
    out: dict[str, list[Post]] = {t: [] for t in targets}
    auto: list[Post] = []
    for p in posts:
        pin = pins.get(p.name, "")
        if pin == "skip":
            continue
        if pin and pin not in out:
            notes.append(f"«{p.name}» 은(는) 체크 안 된 «{pin}» 으로 정해져 있어 이번엔 안 올라가요")
            continue
        (out[pin].append(p) if pin else auto.append(p))
    if not targets:
        return out, notes
    if per <= 0:
        i = 0
        for p in auto:   # 먼저 만든 것부터 가장 적게 받은 곳에
            t = min(targets, key=lambda k: (len(out[k]), targets.index(k)))
            out[t].append(p)
            i += 1
    else:
        rest = list(auto)
        progress = True
        while rest and progress:          # 한 바퀴에 한 편씩 돌아가며 — 자리가 남은 곳이 없으면 끝
            progress = False
            for t in targets:
                if rest and len(out[t]) < per:
                    out[t].append(rest.pop(0))
                    progress = True
        if rest:
            notes.append(f"{len(rest)}편은 편수가 차서 이번엔 안 올라가요")
        short = [t for t in targets if len(out[t]) < per]
        if short and not rest:
            notes.append("게시물이 모자라서 " + ", ".join(f"«{t}» {len(out[t])}편" for t in short) + " 만 올라가요")
    return out, notes


def summary(assign: dict[str, list[Post]], total_pending: int, way: str = "동시에") -> str:
    n = sum(len(v) for v in assign.values())
    used = [t for t, v in assign.items() if v]
    if not n:
        return f"안 올린 게시물 {total_pending}편 — 이번에 올라갈 게시물이 없어요."
    return (f"안 올린 게시물 {total_pending}편 가운데 {n}편을 올려요 — {len(used)}곳에 서로 다른 게시물로 나눠서 {way} "
            + " · ".join(f"«{t}» {len(v)}편" for t, v in assign.items() if v))
