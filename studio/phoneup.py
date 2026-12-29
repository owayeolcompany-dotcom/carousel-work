"""폰 업로드 — 만든 캐러셀·릴스를 폰의 인스타그램 앱으로 올린다 (안드로이드 + adb).

화면 읽기는 안드로이드가 주는 화면 구조(uiautomator dump: 글자·설명·위치)를 쓴다(그림 글자 인식보다 정확).
한글 설명글은 ADBKeyboard(한글 입력 앱)로 넣는다. 단계마다 폰 화면을 data/캡처 에 남긴다.
시험 모드면 공유 직전에 멈추고 만들던 게시물을 버린다.
"""
from __future__ import annotations

import base64
import random
import re
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import phone, pipeline, posts, winocr

CAP = pipeline.DATA / "캡처"
ADBKB = "com.android.adbkeyboard"
ADBKB_URL = "https://github.com/senzhk/ADBKeyBoard/raw/master/ADBKeyboard.apk"
REMOTE = "/sdcard/Pictures/CarouselUpload"


class UploadFail(RuntimeError):
    pass


class Blocked(RuntimeError):
    """인스타그램이 업로드를 막음 — 그 폰은 멈춘다."""


# ---------------- 준비물 ----------------
def has_keyboard(serial: str) -> bool:
    return phone.has_keyboard(serial)


KB_APK = phone.TOOLS / "ADBKeyboard.apk"


def download_keyboard() -> Path:
    """한글 입력 앱(ADBKeyboard) 파일을 받아 둔다."""
    if not KB_APK.is_file():
        KB_APK.parent.mkdir(parents=True, exist_ok=True)
        try:
            with urllib.request.urlopen(ADBKB_URL, timeout=120) as r:
                KB_APK.write_bytes(r.read())
        except OSError as exc:
            raise phone.PhoneError(f"한글 입력 앱 파일을 받지 못했어요 ({exc}).") from exc
    return KB_APK


def install_keyboard(serial: str) -> str:
    apk = download_keyboard()
    out = phone._adb("install", "-r", str(apk), serial=serial, timeout=180)
    if "Success" not in out:
        raise phone.PhoneError("한글 입력 앱 설치 실패: " + out.strip()[-200:])
    return "설치됨"


# ---------------- 화면 ----------------
@dataclass
class Node:
    text: str
    desc: str
    rid: str
    box: tuple[int, int, int, int]
    clickable: bool

    @property
    def center(self) -> tuple[int, int]:
        return (self.box[0] + self.box[2]) // 2, (self.box[1] + self.box[3]) // 2


_NODE = re.compile(r'<node [^>]*?text="([^"]*)"[^>]*?resource-id="([^"]*)"[^>]*?content-desc="([^"]*)"[^>]*?'
                   r'clickable="(true|false)"[^>]*?bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"')


class Screen:
    def __init__(self, serial: str, log: Callable[[str], None], stop: Callable[[], bool], tag: str):
        self.s, self.log, self.stop, self.tag = serial, log, stop, tag
        self.n = 0

    def sh(self, *a: str, timeout: int = 30) -> str:
        return phone._adb("shell", *a, serial=self.s, timeout=timeout)

    def nodes(self) -> list[Node]:
        """화면의 글자·단추와 위치. 화면 구조를 못 읽으면(영상이 움직이는 화면 등) 화면 사진을 한국어 글자 인식으로 읽는다."""
        self.sh("rm", "-f", "/sdcard/_ui.xml")
        self.sh("uiautomator", "dump", "/sdcard/_ui.xml")
        xml = self.sh("cat", "/sdcard/_ui.xml")
        found = [Node(m.group(1), m.group(3), m.group(2), tuple(map(int, m.groups()[4:8])), m.group(4) == "true")
                 for m in _NODE.finditer(xml)]
        if found:
            return found
        shot = self.snap("글자인식")
        try:
            return [Node(t, "", "", box, True) for t, box in winocr.read(shot)]
        except winocr.OcrError as exc:
            raise UploadFail("폰 화면을 읽지 못했어요: " + str(exc)) from exc

    def find(self, *words: str, rid: str = "") -> Node | None:
        for n in self.nodes():
            if rid and rid in n.rid:
                return n
            hay = n.text + " " + n.desc
            if words and any(w and w in hay for w in words):
                return n
        return None

    def tap(self, n: Node | tuple[int, int]):
        x, y = n.center if isinstance(n, Node) else n
        self.sh("input", "tap", str(x + random.randint(-4, 4)), str(y + random.randint(-4, 4)))
        self.pause(0.8, 1.6)

    def pause(self, a: float, b: float):
        end = time.time() + random.uniform(a, b)
        while time.time() < end:
            if self.stop():
                raise UploadFail("멈추기를 눌렀어요")
            time.sleep(0.2)

    def wait_tap(self, *words: str, rid: str = "", secs: float = 20, what: str = "") -> Node:
        end = time.time() + secs
        while time.time() < end:
            n = self.find(*words, rid=rid)
            if n:
                self.tap(n)
                return n
            self.pause(1.0, 1.5)
        self.snap("못찾음_" + (what or words[0] if words else rid))
        raise UploadFail(f"화면에서 «{what or '/'.join(words) or rid}» 을(를) 못 찾았어요")

    def snap(self, name: str) -> Path:
        CAP.mkdir(parents=True, exist_ok=True)
        self.n += 1
        p = CAP / f"{time.strftime('%m%d_%H%M%S')}_{self.tag}_{self.n:02d}_{re.sub(r'[^0-9A-Za-z가-힣_]', '', name)}.png"
        exe = phone.adb_path()
        import subprocess
        with p.open("wb") as f:
            subprocess.run([exe, "-s", self.s, "exec-out", "screencap", "-p"], stdout=f, timeout=30,
                           creationflags=phone._FLAGS)
        return p

    def blocked(self) -> str:
        for n in self.nodes():
            hay = n.text + n.desc
            for w in ("작업이 차단", "나중에 다시 시도", "제한되었", "Try Again Later", "Action Blocked"):
                if w in hay:
                    return hay[:80]
        return ""


# ---------------- 폰 준비 ----------------
def wake(sc: Screen, pin: str):
    if not phone.unlock(sc.s, pin):
        raise UploadFail("잠금을 못 풀었어요 — «폰 연결 → 등록한 폰»의 잠금 PIN 을 확인해 주세요")


def push(sc: Screen, post: posts.Post) -> list[str]:
    """사진을 폰 갤러리에 넣는다. 갤러리는 최신이 앞에 오므로 마지막 장부터 넣어 01 이 맨 앞에 오게 한다."""
    sc.sh("rm", "-rf", REMOTE)
    sc.sh("mkdir", "-p", REMOTE)
    files = [post.video] if post.reels else list(post.images)
    stamp = time.strftime("%Y%m%d%H%M")
    remote = []
    for i, f in reversed(list(enumerate(files, 1))):
        dst = f"{REMOTE}/cu_{stamp}_{i:02d}{f.suffix.lower()}"
        out = phone._adb("push", str(f), dst, serial=sc.s, timeout=600)
        if "error" in out.lower():
            raise UploadFail("폰으로 파일을 못 보냈어요: " + out[-120:])
        sc.sh("touch", dst)
        sc.sh("am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE", "-d", "file://" + dst)
        remote.append(dst)
        time.sleep(1.1)                           # 만든 시각이 1초씩 차이 나게 (갤러리 순서)
    return remote


def type_korean(sc: Screen, text: str):
    """ADBKeyboard 로 한글 입력."""
    old = sc.sh("settings", "get", "secure", "default_input_method").strip()
    sc.sh("ime", "enable", f"{ADBKB}/.AdbIME")
    sc.sh("ime", "set", f"{ADBKB}/.AdbIME")
    sc.pause(0.6, 1.0)
    b64 = base64.b64encode(text.encode("utf-8")).decode()
    sc.sh("am", "broadcast", "-a", "ADB_INPUT_B64", "--es", "msg", b64)
    sc.pause(1.0, 1.6)
    if old and "adbkeyboard" not in old.lower():
        sc.sh("ime", "set", old)


def post_count(sc: Screen) -> int | None:
    """프로필의 게시물 수 (올리기 전·후 비교로 성공 확인)."""
    sc.sh("am", "start", "-a", "android.intent.action.VIEW", "-d", "instagram://user?username=", phone.IG)
    sc.pause(2.5, 3.5)
    prof = sc.find("프로필", "Profile")
    if prof:
        sc.tap(prof)
        sc.pause(2.0, 3.0)
    for n in sc.nodes():
        m = re.search(r"([\d,]+)\s*(게시물|posts)", n.text + " " + n.desc)
        if m:
            return int(m.group(1).replace(",", ""))
    return None


# ---------------- 한 편 올리기 ----------------
def add_music(sc: Screen, log: Callable[[str], None]):
    """마지막 «공유» 화면의 «음악 추가» 바로 밑에 인스타가 골라 준 추천곡 중 첫 곡을 누른다."""
    row = next((n for n in sc.nodes() if n.text.strip() in ("음악 추가", "Add music")), None)
    if not row:
        log("음악 추가 칸이 없어 음원 없이 올려요")
        return
    chips = [n for n in sc.nodes() if n.clickable and row.box[3] <= n.box[1] < row.box[3] + 260 and (n.box[2] - n.box[0]) > 200]
    if not chips:
        log("인스타 추천곡이 없어 음원 없이 올려요")
        return
    pick = min(chips, key=lambda n: n.box[0])
    sc.tap(pick)
    sc.pause(2.0, 3.0)
    name = " ".join(t for t in (pick.text, pick.desc) if t).strip()
    if not sc.find("공유", "Share"):              # 곡 화면이 열렸으면 «완료»로 닫는다
        done = next((n for n in sc.nodes() if n.clickable and (n.text or n.desc).strip() in ("완료", "Done")), None)
        if done:
            sc.tap(done)
            sc.pause(1.5, 2.5)
        else:
            sc.sh("input", "keyevent", "4")
            sc.pause(1.0, 1.5)
    log("음원(인스타 추천): " + (name or "첫 추천곡"))


def pick_photos(sc: Screen, need: int) -> int:
    """«여러 항목 선택»을 켠 갤러리에서 맨 앞(최근) 사진부터 need 장을 순서대로 고른다. 고른 장수를 돌려준다.
    폰으로 보낸 사진이 가장 최근이라 맨 앞에 있다(카메라 칸은 사진이 아니라 빠진다). 사진의 동그라미를 누르고,
    한 화면에 다 안 보이면 갤러리를 조금 올려 가며 고른다."""
    def state():
        thumbs = sorted((n for n in sc.nodes() if n.rid.endswith("gallery_grid_item_thumbnail")), key=lambda n: (n.box[1], n.box[0]))
        got = max((int(m) for n in thumbs for m in re.findall(r"번호 (\d+)", n.desc)), default=0)
        return thumbs, got
    thumbs, got = state()
    for _round in range(6):
        for n in thumbs:
            if got >= need:
                return got
            if "선택한" in n.desc or n.box[3] - n.box[1] < 200:
                continue                        # 이미 골랐거나 화면 끝에 잘린 칸
            sc.tap((n.box[2] - 40, n.box[1] + 40))
            sc.pause(0.5, 0.9)
            got += 1
        thumbs, got = state()                   # 눌린 결과를 다시 읽어 확인
        if got >= need:
            return got
        sc.sh("input", "swipe", "540", "2100", "540", "1750", "500")      # 갤러리를 한 줄쯤 올린다
        sc.pause(0.8, 1.2)
        thumbs, got = state()
    return got


def upload_one(serial: str, post: posts.Post, *, pin: str = "", music: bool = True, test: bool = True,
               log: Callable[[str], None] = print, stop: Callable[[], bool] = lambda: False, tag: str = "폰") -> str:
    sc = Screen(serial, log, stop, tag)
    if not has_keyboard(serial):
        raise UploadFail("한글 입력 앱이 없어요. «폰 연결»에서 «한글 입력 앱 설치»를 눌러 주세요.")
    wake(sc, pin)
    log("사진을 폰으로 보내는 중" if not post.reels else "영상을 폰으로 보내는 중")
    push(sc, post)
    before = post_count(sc) if not test else None
    sc.sh("monkey", "-p", phone.IG, "-c", "android.intent.category.LAUNCHER", "1")
    sc.pause(3.0, 4.5)
    sc.snap("인스타_열기")
    why = sc.blocked()
    if why:
        raise Blocked("인스타그램이 막았어요: " + why)
    # ① 새 게시물 만들기
    sc.wait_tap("만들기", "새 게시물", "Create", "New post", what="+ 만들기 단추")
    sc.pause(1.5, 2.5)
    tab = sc.find("릴스", "REEL") if post.reels else sc.find("게시물", "POST")
    if tab and tab.box[1] > 0.7 * phone._size(serial)[1]:
        sc.tap(tab)                                   # 아래쪽 «게시물 / 릴스» 탭
    sc.snap("새게시물")
    # ② 사진 고르기
    if not post.reels:
        if len(post.images) > 1:
            sc.wait_tap("여러 항목 선택", "여러 개 선택", "Select multiple", "SELECT MULTIPLE", what="여러 항목 선택")
        need = len(post.images)
        picked = pick_photos(sc, need)
        if picked < need:
            sc.snap("사진목록부족")
            raise UploadFail(f"갤러리에서 사진 {need}장을 다 고르지 못했어요 ({picked}장)")
        log(f"사진 {need}장 고름 (사진 순서 맞추기)")
    else:
        grid = [n for n in sc.nodes() if "gallery_grid" in n.rid or (("동영상" in n.desc or "Video" in n.desc) and n.clickable)]
        if not grid:
            raise UploadFail("갤러리에서 영상을 못 찾았어요")
        sc.tap(sorted(grid, key=lambda n: (n.box[1], n.box[0]))[0])
    sc.snap("사진고름")
    sc.wait_tap("다음", "Next", what="다음")
    sc.pause(2.0, 3.0)
    nxt = sc.find("다음", "Next")
    if nxt:
        sc.tap(nxt)
        sc.pause(2.0, 3.0)
    # ④ 설명글
    if post.caption:
        box = sc.find("문구 입력", "문구를 입력", "Write a caption", "Add a caption", rid="caption_input")
        if not box:
            raise UploadFail("설명글 칸을 못 찾았어요")
        sc.tap(box)
        type_korean(sc, post.caption)
        sc.sh("input", "keyevent", "4")             # 키보드 내리기
    sc.snap("설명글")
    share = sc.find("공유", "Share")
    if not share:          # 새 인스타: 설명글(캡션) 화면 오른쪽 위 ✓ 를 누르면 «공유» 화면이 나온다
        top = [n for n in sc.nodes() if n.clickable and n.box[3] < 330 and (n.text or n.desc).strip() in ("완료", "Done", "다음", "Next")]
        ok = top[0] if top else None              # 위 막대의 ✓ 만 (설명글 글자 속 낱말과 헷갈리지 않게)
        if ok:
            sc.tap(ok)
            sc.pause(2.0, 3.0)
            share = sc.find("공유", "Share")
    if share and music and not post.reels:
        add_music(sc, log)
        share = sc.find("공유", "Share")
    sc.snap("공유직전")
    if not share:
        raise UploadFail("«공유» 단추를 못 찾았어요")
    if test:
        log("시험 모드 — 공유 직전에 멈추고 만들던 게시물을 버려요")
        for _ in range(6):
            sc.sh("input", "keyevent", "4")
            sc.pause(0.8, 1.2)
            d = sc.find("삭제", "버리기", "Discard", "취소하기")
            if d:
                sc.tap(d)
        return "✅ 시험 성공"
    try:
        sc.tap(share)
        sc.pause(8, 12)
        why = sc.blocked()
        if why:
            raise Blocked("인스타그램이 막았어요: " + why)
        after = post_count(sc)
        sc.snap("올린뒤")
    except phone.PhoneError as exc:              # 이미 올라갔을 수 있다 — 다시 올리면 같은 글이 두 번 올라간다
        raise Blocked(f"«공유»를 누른 뒤 폰 연결이 끊겼어요({exc}). 올라갔는지 폰에서 확인해 주세요 — 두 번 올라가지 않게 다시 올리지 않았어요") from exc
    if before is not None and after is not None and after <= before:
        raise UploadFail(f"올린 뒤에도 게시물 수가 그대로예요 ({before}→{after})")
    return f"✅ 올라감 ({before}→{after})" if before is not None and after is not None else "✅ 올라감"


def upload_with_retry(serial: str, post: posts.Post, tries: int = 5, **kw) -> str:
    """실패하면 화면을 처음으로 돌린 뒤 같은 게시물을 다시 (한 게시물에 5번까지). 시험 모드는 바로 멈춘다."""
    log = kw.get("log", print)
    last = None
    for n in range(1, (1 if kw.get("test") else tries) + 1):
        try:
            return upload_one(serial, post, **kw)
        except Blocked:
            raise
        except (UploadFail, phone.PhoneError) as exc:
            last = exc
            if "멈추기" in str(exc):
                raise
            log(f"❌ 실패 ({n}번째) 원인: {exc} → 인스타를 처음 화면으로 돌리고 다시")
            try:
                phone._adb("shell", "am", "force-stop", phone.IG, serial=serial)
            except phone.PhoneError as gone:     # 잠깐 끊긴 폰은 다음 시도에서 다시 확인한다
                log(f"인스타를 닫지 못했어요: {gone}")
            time.sleep(3)
    raise UploadFail(str(last))
