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
    if p.returncode != 0:
        why = _link_error(p.stderr)
        if why:
            raise PhoneError(why)
    return p.stdout


def _link_error(err: str) -> str:
    """adb 가 «폰에 닿지 못했다»고 한 경우의 쉬운 말. 폰 안 명령이 실패한 것(파일 없음 등)은 빈 글."""
    e = (err or "").lower()
    if "unauthorized" in e or "still authorizing" in e:
        return "폰에서 USB 디버깅을 아직 허용하지 않았어요. 폰 화면의 «허용»을 눌러 주세요."
    if "device offline" in e:
        return "폰 연결이 불안정해요. 케이블을 다시 꽂아 주세요."
    if re.search(r"device '[^']*' not found|no devices/emulators found", e):
        return "폰이 연결돼 있지 않아요. 케이블이나 무선 연결을 확인해 주세요."
    return ""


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


def states() -> dict[str, str]:
    """지금 컴퓨터에 보이는 폰과 상태 {고유번호: device·unauthorized·offline}. 폰에 말을 걸지 않아 빠르다."""
    if not adb_path():
        return {}
    rows = (line.split() for line in _adb("devices", timeout=10).splitlines()[1:])
    return {r[0]: r[1] for r in rows if len(r) >= 2}


def devices() -> list[Device]:
    out = _adb("devices")
    res = []
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 2:
            continue
        d = Device(parts[0], parts[1])
        if d.state == "device":
            try:
                d.model = _adb("shell", "getprop", "ro.product.model", serial=d.serial).strip()
                d.has_ig = IG in _adb("shell", "pm", "list", "packages", IG, serial=d.serial)
            except PhoneError:              # 살펴보는 사이에 빠진 폰 — 다른 폰 목록까지 막지 않는다
                d.state = "offline"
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


def locked(serial: str) -> bool:
    win = _adb("shell", "dumpsys", "window", serial=serial)
    return bool(re.search(r"mDreamingLockscreen=true|isStatusBarKeyguard=true|mShowingLockscreen=true|mKeyguardShowing=true", win))


def unlock(serial: str, pin: str = "") -> bool:
    """화면을 켜고 잠금을 푼다 (숫자 PIN). 풀렸으면 True."""
    _adb("shell", "input", "keyevent", "224", serial=serial)
    time.sleep(0.8)
    if not locked(serial):
        return True
    w, h = _size(serial)
    _adb("shell", "input", "swipe", str(w // 2), str(int(h * 0.85)), str(w // 2), str(int(h * 0.3)), "300", serial=serial)
    time.sleep(1.0)
    if pin:
        _adb("shell", "input", "text", pin, serial=serial)
        _adb("shell", "input", "keyevent", "66", serial=serial)
        time.sleep(1.6)
    return not locked(serial)


IN_USE = "폰 화면이 켜져 있어요(쓰는 중)"

# 쿠키작업 카테고리: 값 → (단추 글, 처음 검색어)
TOPICS = {
    "all": ("🌐 전체", ""),
    "health": ("💪 시니어·건강", "시니어건강, 건강정보, 건강관리, 스트레칭"),
    "celeb": ("🎤 연예·이슈", "연예뉴스, 연예인, 드라마, 예능"),
    "life": ("🏠 생활 꿀팁", "생활꿀팁, 살림꿀팁, 정리수납, 청소꿀팁"),
    "food": ("🍳 요리·맛집", "집밥, 요리레시피, 반찬, 맛집"),
    "car": ("🚗 자동차", "자동차, 자동차관리, 신차, 운전꿀팁"),
    "money": ("💰 재테크", "재테크, 절약, 부업, 경제공부"),
    "story": ("🥹 감동·사연", "감동, 감동실화, 사연, 강아지"),
    "custom": ("✏️ 직접 입력", ""),
}


def tag_words(topic: str) -> list[str]:
    """«집밥, 요리 레시피» → [집밥, 요리레시피] (태그에는 띄어쓰기와 # 가 없다)."""
    out = [re.sub(r"[\s#]+", "", w) for w in re.split(r"[,/·\n]+", topic or "")]
    return list(dict.fromkeys(w for w in out if w))


def session(serial: str, topic: str, minutes: float, log: Callable[[str], None],
            stop: Callable[[], bool] = lambda: False, force: bool = False, pin: str = "") -> str:
    """쿠키작업 한 번. 돌려주는 값은 한 줄 결과.
    topic(쉼표로 여러 개)이 있으면 그 태그 글을 먼저 둘러보고, 릴스를 보는 중간중간에도 다시 둘러본다."""
    if not force and in_use(serial):
        return IN_USE
    h = Hand(serial, log, stop)
    if not unlock(serial, pin):
        return "잠금을 못 풀었어요 — «폰 연결 → 등록한 폰»의 잠금 PIN 이 폰 비밀번호와 같은지 봐 주세요"
    h.sh("cmd", "media_session", "volume", "--stream", "3", "--set", "0")  # 소리 0
    tags = tag_words(topic)
    t0 = time.time()
    end = t0 + minutes * 60
    seen = likes = looked = 0

    def look_tag():
        tag = tags[looked % len(tags)]
        log(f"#{tag} 태그 둘러보기")
        _open(serial, f"https://www.instagram.com/explore/tags/{urllib.parse.quote(tag)}/")
        h.wait(3, 6)
        for _ in range(random.randint(3, 6)):
            if time.time() >= end or h.stop():
                break
            h.swipe_up()
            h.wait(1.5, 5)

    def open_reels():
        _open(serial, "https://www.instagram.com/reels/")
        h.wait(3, 6)

    if tags:
        random.shuffle(tags)
        look_tag()
        looked += 1
    log("릴스 보기 시작")
    open_reels()
    next_tag = random.randint(5, 9)
    while time.time() < end and not h.stop():
        if tags and seen >= next_tag:
            look_tag()
            looked += 1
            next_tag = seen + random.randint(5, 9)
            open_reels()
            continue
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
    return f"끝: {(time.time() - t0) / 60:.0f}분, 릴스 {seen}개, 좋아요 {likes}" + (f", 태그 {looked}번" if tags else "")


# ---------- 하루 일정 ----------
def plan_day(serials: list[str], per_day: tuple[int, int] = (2, 4), start_h: float = 7, end_h: float = 23.5,
             minutes: tuple[int, int] = (18, 32), fixed: list[str] | None = None, parallel: int = 3,
             seed: float | None = None) -> list[tuple[float, str, float]]:
    """오늘 (시작 시각, 폰, 분) 목록. 같은 폰은 겹치지 않고(앞 회차 끝 + 5분 뒤), 한꺼번에 도는 폰은 parallel 대까지.
    fixed 가 있으면(«09:15» 같은 시각 목록) 그 시각 근처(±10분)에서 켠 폰 전부가 한 번씩 돈다(넘치면 뒤로 밀림)."""
    rnd = random.Random(seed)
    day0 = time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1))
    slots: list[tuple[float, str, float]] = []

    def free(t, s, m):
        a, b = t, t + m * 60
        if any(s2 == s and a < t2 + m2 * 60 + 300 and t2 < b + 300 for t2, s2, m2 in slots):
            return False
        return sum(1 for t2, s2, m2 in slots if a < t2 + m2 * 60 and t2 < b) < max(1, parallel)

    for s in serials:
        if fixed:
            for hm in fixed:
                h, mm = (int(x) for x in hm.split(":"))
                m = rnd.uniform(*minutes)
                t = day0 + h * 3600 + mm * 60 + rnd.uniform(-600, 600)
                for _try in range(50):          # 한꺼번에 도는 폰이 넘치면 뒤로 밀어 엇갈리게
                    if free(t, s, m):
                        slots.append((t, s, m))
                        break
                    t += rnd.uniform(5, 12) * 60
            continue
        for _ in range(rnd.randint(*per_day)):
            m = rnd.uniform(*minutes)
            for _try in range(50):
                t = day0 + rnd.uniform(start_h, max(start_h, end_h - m / 60)) * 3600
                if free(t, s, m):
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


# ---------- 무선 (6자리 코드) ----------
def pair_code(addr: str, code: str) -> str:
    """«페어링 코드로 기기 페어링» 화면의 IP:포트 와 6자리 코드로 짝짓는다."""
    if not re.fullmatch(r"[\d.]+:\d+", addr.strip()) or not re.fullmatch(r"\d{6}", code.strip()):
        raise PhoneError("IP 주소·포트(예 192.168.0.51:37123)와 6자리 숫자를 그대로 적어 주세요.")
    out = _adb("pair", addr.strip(), code.strip(), timeout=30)
    if "Successfully paired" not in out:
        raise PhoneError("페어링에 실패했어요: " + out.strip()[:200])
    return "페어링됐어요. 이제 무선 디버깅 첫 화면 맨 위 «IP 주소 및 포트»를 적고 «연결»을 눌러 주세요."


def connect(addr: str) -> str:
    if not re.fullmatch(r"[\d.]+:\d+", addr.strip()):
        raise PhoneError("IP 주소와 포트를 «192.168.0.51:41235» 처럼 적어 주세요.")
    out = _adb("connect", addr.strip(), timeout=20)
    if "connected" not in out or "cannot" in out:
        raise PhoneError("연결하지 못했어요: " + out.strip()[:200])
    return "연결됐어요."


def reconnect() -> list[str]:
    """무선 다시 연결 — 이 PC와 짝지은 폰 중 지금 보이는 것을 다시 잇는다."""
    done = []
    for _n, t, a in _mdns():
        if "connect" in t and "connected" in _adb("connect", a, timeout=20):
            done.append(a)
    return done


def has_keyboard(serial: str) -> bool:
    return "com.android.adbkeyboard" in _adb("shell", "pm", "list", "packages", "com.android.adbkeyboard", serial=serial)

