"""안드로이드 폰 연결(ADB)과 쿠키작업(새 계정 키우기).

- adb 는 PATH 에 있으면 그것을, 없으면 구글 공식 platform-tools 를 data/tools 에 받아 쓴다.
- 쿠키작업 한 번 = 인스타 앱을 열어 주제 태그·릴스를 사람처럼 둘러보다가 앱을 닫고 화면을 끈다.
"""
from __future__ import annotations

import io
import os
import random
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import pipeline

TOOLS = pipeline.DATA / "tools"
IG = "com.instagram.android"
_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
_URL = {"win32": "windows", "darwin": "darwin"}.get(sys.platform, "linux")


class PhoneError(RuntimeError):
    pass


def adb_path() -> str | None:
    exe = shutil.which("adb")
    if exe:
        return exe
    p = TOOLS / "platform-tools" / ("adb.exe" if os.name == "nt" else "adb")
    return str(p) if p.is_file() else None


def install_adb() -> str:
    """구글 공식 platform-tools 를 받아 data/tools 에 푼다."""
    url = f"https://dl.google.com/android/repository/platform-tools-latest-{_URL}.zip"
    TOOLS.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(url, timeout=120) as r:
            data = r.read()
    except OSError as exc:
        raise PhoneError(f"연결 도구를 받지 못했어요 ({exc}). 인터넷을 확인하세요.") from exc
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(TOOLS)
    exe = TOOLS / "platform-tools" / ("adb.exe" if os.name == "nt" else "adb")
    if os.name != "nt":
        for f in (TOOLS / "platform-tools").iterdir():
            f.chmod(0o755)
    if not exe.is_file():
        raise PhoneError("연결 도구 설치에 실패했어요.")
    return str(exe)


def _adb(*args: str, serial: str = "", timeout: int = 20) -> str:
    exe = adb_path()
    if not exe:
        raise PhoneError("폰 연결 도구(adb)가 없어요. «연결 도구 설치»를 먼저 누르세요.")
    cmd = [exe] + (["-s", serial] if serial else []) + list(args)
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, creationflags=_FLAGS)
    except subprocess.TimeoutExpired as exc:
        raise PhoneError("폰이 응답하지 않아요.") from exc
    return p.stdout


@dataclass
class Device:
    serial: str
    state: str          # device · unauthorized · offline
    model: str = ""
    has_ig: bool = False

    @property
    def label(self) -> str:
        if self.state == "unauthorized":
            return f"{self.serial} — 폰 화면에서 «USB 디버깅 허용»을 눌러 주세요"
        if self.state != "device":
            return f"{self.serial} — 연결이 불안정해요({self.state}). 케이블을 다시 꽂아 주세요"
        ig = "인스타 설치됨" if self.has_ig else "인스타 앱이 없어요"
        return f"{self.model or self.serial} — 연결됨 · {ig}"


def devices() -> list[Device]:
    out = _adb("devices")
    res = []
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 2:
            continue
        d = Device(parts[0], parts[1])
        if d.state == "device":
            d.model = _adb("shell", "getprop", "ro.product.model", serial=d.serial).strip()
            d.has_ig = IG in _adb("shell", "pm", "list", "packages", IG, serial=d.serial)
        res.append(d)
    return res


# ---------- 폰 상태 ----------
def screen_on(serial: str) -> bool:
    out = _adb("shell", "dumpsys", "power", serial=serial)
    return "mWakefulness=Awake" in out or "Display Power: state=ON" in out


def in_use(serial: str) -> bool:
    """화면이 켜져 있고 잠금이 풀려 있으면 사람이 쓰는 중으로 본다."""
    if not screen_on(serial):
        return False
    win = _adb("shell", "dumpsys", "window", serial=serial)
    locked = re.search(r"mDreamingLockscreen=true|isStatusBarKeyguard=true|mShowingLockscreen=true", win)
    return not locked


def _size(serial: str) -> tuple[int, int]:
    m = re.search(r"(\d+)x(\d+)", _adb("shell", "wm", "size", serial=serial))
    return (int(m.group(1)), int(m.group(2))) if m else (1080, 2340)


# ---------- 사람 같은 손동작 ----------
class Hand:
    def __init__(self, serial: str, log: Callable[[str], None], stop: Callable[[], bool]):
        self.s, self.log, self.stop = serial, log, stop
        self.w, self.h = _size(serial)

    def sh(self, *a: str):
        _adb("shell", *a, serial=self.s)

    def wait(self, a: float, b: float):
        end = time.time() + random.uniform(a, b)
        while time.time() < end and not self.stop():
            time.sleep(0.2)

    def _j(self, x: float, y: float, r: float = 0.04) -> tuple[int, int]:
        return (int(self.w * (x + random.uniform(-r, r))), int(self.h * (y + random.uniform(-r, r))))

    def swipe_up(self):
        x1, y1 = self._j(0.5, random.uniform(0.70, 0.82), 0.08)
        x2, y2 = self._j(0.5 + random.uniform(-0.06, 0.06), random.uniform(0.18, 0.32), 0.05)
        self.sh("input", "swipe", str(x1), str(y1), str(x2), str(y2), str(random.randint(180, 520)))

    def swipe_back(self):
        x1, y1 = self._j(0.5, 0.3, 0.06)
        x2, y2 = self._j(0.5, 0.75, 0.06)
        self.sh("input", "swipe", str(x1), str(y1), str(x2), str(y2), str(random.randint(250, 600)))

    def like(self):
        x, y = self._j(0.5, 0.45, 0.12)
        self.sh("input", "tap", str(x), str(y))
        time.sleep(random.uniform(0.08, 0.16))
        self.sh("input", "tap", str(x + random.randint(-6, 6)), str(y + random.randint(-6, 6)))

    def tap_desc(self, words: tuple[str, ...]) -> bool:
        """화면 요소 중 설명(content-desc)에 words 가 들어간 것을 눌러 본다."""
        self.sh("uiautomator", "dump", "/sdcard/_ui.xml")
        xml = _adb("shell", "cat", "/sdcard/_ui.xml", serial=self.s)
        for m in re.finditer(r'content-desc="([^"]*)"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', xml):
            if any(w in m.group(1) for w in words):
                x1, y1, x2, y2 = map(int, m.groups()[1:])
                self.sh("input", "tap", str(random.randint(x1, max(x1, x2 - 1))), str(random.randint(y1, max(y1, y2 - 1))))
                return True
        return False

    def back(self):
        self.sh("input", "keyevent", "4")


def _open(serial: str, url: str):
    _adb("shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", url, IG, serial=serial)


def session(serial: str, topic: str, minutes: float, log: Callable[[str], None],
            stop: Callable[[], bool] = lambda: False, force: bool = False) -> str:
    """쿠키작업 한 번. 돌려주는 값은 한 줄 결과."""
    if not force and in_use(serial):
        return "폰을 쓰는 중이라 건너뜀"
    h = Hand(serial, log, stop)
    h.sh("input", "keyevent", "224")                       # 화면 켜기
    h.sh("cmd", "media_session", "volume", "--stream", "3", "--set", "0")  # 소리 0
    words = [w for w in re.split(r"[,/·\n]+", topic or "") if w.strip()]
    tag = re.sub(r"\s+", "", random.choice(words)) if words else ""
    if tag and random.random() < 0.6:
        log(f"#{tag} 태그 둘러보기")
        _open(serial, f"https://www.instagram.com/explore/tags/{urllib.parse.quote(tag)}/")
        h.wait(3, 6)
        for _ in range(random.randint(2, 5)):
            h.swipe_up()
            h.wait(1.5, 5)
    log("릴스 보기 시작")
    _open(serial, "https://www.instagram.com/reels/")
    h.wait(3, 6)
    t0 = time.time()
    end = t0 + minutes * 60
    seen = likes = 0
    while time.time() < end and not h.stop():
        seen += 1
        r = random.random()
        if r < 0.30:
            h.wait(0.8, 2.5)            # 바로 넘기기
        elif r < 0.80:
            h.wait(3, 12)               # 몇 초 보다 넘기기
        else:
            h.wait(15, 40)              # 끝까지 보기
        a = random.random()
        if a < 0.08:
            h.like()
            likes += 1
            log(f"{seen}번째 영상 좋아요")
            h.wait(0.8, 2)
        elif a < 0.13:
            if h.tap_desc(("Comment", "댓글")):
                log(f"{seen}번째 영상 댓글창 열어 보기")
                h.wait(3, 9)
                h.back()
                h.wait(0.8, 2)
        elif a < 0.18:
            h.wait(4, 12)               # 잠깐 멈추기
        elif a < 0.22:
            h.swipe_back()              # 이전 영상으로 살짝 돌아가기
            h.wait(2, 6)
        h.swipe_up()
    h.sh("am", "force-stop", IG)
    h.sh("input", "keyevent", "223")                       # 화면 끄기
    return f"끝: {(time.time() - t0) / 60:.0f}분, 릴스 {seen}개, 좋아요 {likes}"


# ---------- 하루 일정 ----------
def plan_day(serials: list[str], per_day: tuple[int, int] = (1, 2), start_h: float = 9, end_h: float = 23,
             minutes: tuple[int, int] = (10, 20), fixed: list[str] | None = None,
             seed: float | None = None) -> list[tuple[float, str, float]]:
    """오늘 (시작 시각, 폰, 분) 목록. 폰끼리 겹치지 않게 엇갈린다.
    fixed 가 있으면(«10:00» 같은 시각 목록) 그 시각 근처(±10분)에서 시작한다."""
    rnd = random.Random(seed)
    day0 = time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1))
    slots: list[tuple[float, str, float]] = []

    def free(t, m):
        return all(abs(t - t2) > (m2 + m) * 60 + 300 for t2, _, m2 in slots)

    for s in serials:
        if fixed:
            for hm in fixed:
                h, mm = (int(x) for x in hm.split(":"))
                m = rnd.uniform(*minutes)
                t = day0 + h * 3600 + mm * 60 + rnd.uniform(-600, 600)
                for _try in range(50):          # 다른 폰과 겹치면 뒤로 밀어 엇갈리게
                    if free(t, m):
                        slots.append((t, s, m))
                        break
                    t += rnd.uniform(5, 12) * 60
            continue
        for _ in range(rnd.randint(*per_day)):
            m = rnd.uniform(*minutes)
            for _try in range(50):
                t = day0 + rnd.uniform(start_h, end_h) * 3600
                if free(t, m):
                    slots.append((t, s, m))
                    break
    return sorted(slots)


# ---------- 무선 연결 (QR) — 안드로이드 11 이상 «무선 디버깅 → QR 코드로 기기 페어링» ----------
def qr_payload() -> tuple[str, str, str]:
    """(QR 글, 서비스 이름, 비밀번호)."""
    name = f"insta-studio-{random.randint(1000, 9999)}"
    pw = f"{random.randint(0, 999999):06d}"
    return f"WIFI:T:ADB;S:{name};P:{pw};;", name, pw


def qr_png(text: str, path: Path) -> Path:
    import qrcode
    img = qrcode.make(text, box_size=10, border=3)
    img.save(str(path))
    return path


def _mdns() -> list[tuple[str, str, str]]:
    rows = []
    for line in _adb("mdns", "services").splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1].startswith("_adb-tls"):
            rows.append((parts[0], parts[1], parts[2]))
    return rows


def wireless_pair(name: str, pw: str, stop: Callable[[], bool], log: Callable[[str], None],
                  timeout: int = 180) -> str:
    """폰이 QR 을 찍을 때까지 기다렸다가 짝짓고 연결한다. 돌려주는 값은 연결된 주소."""
    end = time.time() + timeout
    log("폰에서 QR 을 찍어 주세요…")
    addr = ""
    while time.time() < end and not stop():
        hit = [a for n, t, a in _mdns() if n == name and "pairing" in t]
        if hit:
            addr = hit[0]
            break
        time.sleep(1.5)
    if not addr:
        raise PhoneError("시간 안에 QR 을 찍지 않았어요. 다시 «QR 만들기»를 눌러 주세요.")
    log("짝짓는 중…")
    out = _adb("pair", addr, pw, timeout=30)
    if "Successfully paired" not in out:
        raise PhoneError("짝짓기에 실패했어요: " + out.strip()[:200])
    ip = addr.rsplit(":", 1)[0]
    log("연결하는 중…")
    while time.time() < end and not stop():
        hit = [a for _n, t, a in _mdns() if "connect" in t and a.rsplit(":", 1)[0] == ip]
        if hit:
            out = _adb("connect", hit[0], timeout=20)
            if "connected" in out:
                return hit[0]
        time.sleep(1.5)
    raise PhoneError("짝짓기는 됐는데 연결을 못 했어요. 폰의 «무선 디버깅»이 켜져 있는지 보고 «다시 찾기»를 누르세요.")
