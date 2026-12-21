"""내 PC 터널: 올릴 그림만 잠깐 인터넷 주소로 열어 인스타가 가져가게 한다.

- 내 PC 안에 작은 그림 서버를 띄운다(127.0.0.1, 이번 업로드 그림만 · 매번 새 비밀 경로).
- 클라우드플레어 무료 터널(cloudflared, 가입 불필요)로 https 주소를 잠깐 만든다.
- 업로드가 끝나면 서버와 터널을 모두 닫는다.
"""
from __future__ import annotations

import http.server
import os
import platform
import re
import secrets
import shutil
import subprocess
import tarfile
import threading
import time
import urllib.request
from pathlib import Path

from . import pipeline

TOOLS = pipeline.DATA / "tools"
_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
_REL = "https://github.com/cloudflare/cloudflared/releases/latest/download/"
URL_WAIT_S = 40      # 터널 주소가 나올 때까지
REACH_WAIT_S = 60    # 그 주소가 인터넷에서 열릴 때까지


class TunnelError(Exception):
    pass


def _asset() -> tuple[str, bool]:
    """(받을 파일 이름, 압축 여부)."""
    arm = platform.machine().lower() in ("arm64", "aarch64")
    if os.name == "nt":
        return "cloudflared-windows-amd64.exe", False
    if platform.system() == "Darwin":
        return ("cloudflared-darwin-arm64.tgz" if arm else "cloudflared-darwin-amd64.tgz"), True
    return ("cloudflared-linux-arm64" if arm else "cloudflared-linux-amd64"), False


def exe_path() -> Path:
    return TOOLS / ("cloudflared.exe" if os.name == "nt" else "cloudflared")


def install(say=lambda m: None) -> Path:
    exe = exe_path()
    if exe.is_file():
        return exe
    name, packed = _asset()
    say("터널 프로그램을 처음 한 번 받는 중… (약 1분)")
    TOOLS.mkdir(parents=True, exist_ok=True)
    tmp = TOOLS / (name + ".part")
    try:
        with urllib.request.urlopen(_REL + name, timeout=300) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f)
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        raise TunnelError(f"터널 프로그램을 받지 못했어요 ({exc}). 인터넷을 확인해 주세요.") from None
    if packed:
        with tarfile.open(tmp) as t:
            member = next(m for m in t.getmembers() if m.name.endswith("cloudflared"))
            with t.extractfile(member) as src, open(exe, "wb") as dst:
                shutil.copyfileobj(src, dst)
        tmp.unlink()
    else:
        tmp.replace(exe)
    if os.name != "nt":
        exe.chmod(0o755)
    return exe


class _Handler(http.server.BaseHTTPRequestHandler):
    files: dict[str, Path] = {}

    def _send(self, body: bool):
        f = self.files.get(self.path)
        if not f:
            self.send_error(404)
            return
        data = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", {".mp4": "video/mp4", ".mov": "video/quicktime", ".m4v": "video/mp4"}
                         .get(f.suffix.lower(), "image/jpeg"))
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if body:
            self.wfile.write(data)

    def do_GET(self):  # noqa: N802 — http.server 규칙
        self._send(True)

    def do_HEAD(self):  # noqa: N802
        self._send(False)

    def log_message(self, *a):
        pass


class Tunnel:
    """with Tunnel(files) as t:  t.urls → 그림마다 공개 주소."""

    def __init__(self, files: list[Path], say=lambda m: None):
        self.files, self.say = files, say
        self.urls: list[str] = []
        self._srv = self._proc = None

    def __enter__(self):
        exe = install(self.say)
        key = secrets.token_urlsafe(16)
        paths = {f"/{key}/{i:02d}{f.suffix.lower() or '.jpg'}": f for i, f in enumerate(self.files, 1)}
        handler = type("H", (_Handler,), {"files": paths})
        self._srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self._srv.serve_forever, daemon=True).start()
        port = self._srv.server_address[1]
        self.say("내 PC 터널 여는 중…")
        self._proc = subprocess.Popen([str(exe), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                                      encoding="utf-8", errors="replace", creationflags=_FLAGS)
        base = self._read_url()
        self.urls = [base + p for p in paths]
        self._wait_reachable(self.urls[0])
        return self

    def _read_url(self) -> str:
        found: list[str] = []

        def reader():
            for line in self._proc.stderr:
                m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line)
                if m and not found:
                    found.append(m.group(0))
        threading.Thread(target=reader, daemon=True).start()
        end = time.time() + URL_WAIT_S
        while time.time() < end and not found:
            if self._proc.poll() is not None:
                break
            time.sleep(0.3)
        if not found:
            self.close()
            raise TunnelError("터널을 열지 못했어요. 잠시 뒤 다시 올려 주세요. (백신이 막았다면 «허용»을 눌러 주세요)")
        return found[0]

    def _wait_reachable(self, url: str) -> None:
        end, last = time.time() + REACH_WAIT_S, ""
        while time.time() < end:   # 새 주소는 퍼지는 데 몇 초 걸려서 열릴 때까지 다시 확인
            try:
                req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "carousel-studio"})
                with urllib.request.urlopen(req, timeout=10) as r:
                    if r.status == 200:
                        return
                    last = f"응답 {r.status}"
            except OSError as exc:
                last = str(exc)
            time.sleep(2)
        self.close()
        raise TunnelError(f"터널 주소가 인터넷에서 열리지 않아요 ({last}). 잠시 뒤 다시 올려 주세요.")

    def close(self):
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(10)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        if self._srv:
            self._srv.shutdown()
            self._srv.server_close()
        self._proc = self._srv = None

    def __exit__(self, *exc):
        self.close()
