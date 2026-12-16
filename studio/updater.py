"""프로그램 안 «업데이트» 버튼. 깃허브에서 최신 코드를 받고 필요한 패키지를 맞춘다."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

from .pipeline import ROOT

_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


class UpdateError(RuntimeError):
    pass


def _git(*args: str, timeout: int = 120) -> str:
    exe = shutil.which("git")
    if not exe:
        raise UpdateError("Git 이 설치되어 있지 않아요. https://git-scm.com 에서 설치해 주세요.")
    p = subprocess.run([exe, *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout, creationflags=_FLAGS)
    if p.returncode != 0:
        raise UpdateError((p.stderr or p.stdout).strip()[:300] or "git 오류")
    return p.stdout.strip()


def version() -> str:
    try:
        return _git("log", "-1", "--format=%h · %cd", "--date=format:%Y-%m-%d %H:%M", timeout=15)
    except (UpdateError, OSError, subprocess.TimeoutExpired):
        return "알 수 없음"


def check() -> int:
    """깃허브에 새로 올라온 변경 개수."""
    _git("fetch", "-q", "origin", "main")
    return int(_git("rev-list", "--count", "HEAD..origin/main") or 0)


def apply() -> str:
    """최신 코드를 받고 패키지를 맞춘다. 돌려주는 값은 새 버전 글."""
    _git("pull", "--ff-only", "-q", "origin", "main")
    py = sys.executable
    if py.lower().endswith("pythonw.exe"):
        py = py[:-len("pythonw.exe")] + "python.exe"
    p = subprocess.run([py, "-m", "pip", "install", "-q", "-r", str(ROOT / "requirements.txt")], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
                       creationflags=_FLAGS)
    if p.returncode != 0:
        raise UpdateError("패키지 설치 실패: " + (p.stderr or p.stdout)[-300:])
    return version()


def restart() -> None:
    subprocess.Popen([sys.executable, str(ROOT / "app.py")], cwd=ROOT, creationflags=_FLAGS)
