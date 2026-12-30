"""쿠키작업 회귀 검사 — 가짜 adb 로 돌린다(진짜 폰·저장된 설정은 건드리지 않는다).  실행: python test_cookie.py"""
from __future__ import annotations

import copy
import os
import re
import tempfile
import time
import types
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import app  # noqa: E402
from screens import command, common, oneclick, pc_up, phone_up, sched, settings_page  # noqa: E402
from studio import phone, phoneup  # noqa: E402

A, B, C, D = "SER1", "SER4", "SER3", "SER2"          # 등록 순서 (1번·4번·3번·2번폰)
NAMES = {A: "1번폰", B: "4번폰", C: "3번폰", D: "2번폰"}
QT = app.QApplication.instance() or app.QApplication([])


IG_MAIN = phone.IG + "/com.instagram.mainactivity.InstagramMainActivity"


class FakeAdb:
    def __init__(self, live=(), awake=False):
        self.st = {s: "device" for s in live}
        self.app = IG_MAIN              # 맨 앞 화면
        self.awake, self.sent = awake, []

    def run(self, cmd, **_kw):
        a = list(cmd[1:])
        ser = ""
        if a and a[0] == "-s":
            ser, a = a[1], a[2:]
        self.sent.append((ser, " ".join(a)))
        out = lambda o="", e="", rc=0: types.SimpleNamespace(stdout=o, stderr=e, returncode=rc)  # noqa: E731
        if a == ["devices"]:
            return out("List of devices attached\n" + "".join(f"{s}\t{v}\n" for s, v in self.st.items()))
        v = self.st.get(ser)
        if v is None:
            return out(e=f"adb: device '{ser}' not found", rc=1)
        if v != "device":
            return out(e=f"adb: device {v}." if v == "unauthorized" else "adb: device offline", rc=1)
        j = " ".join(a)
        if "dumpsys power" in j:
            return out("mWakefulness=" + ("Awake" if self.awake else "Asleep"))
        if "dumpsys window" in j:
            return out(f"  mCurrentFocus=Window{{1a u0 {self.app}}}\n")
        if "am start" in j:
            self.app = IG_MAIN
        if "wm size" in j:
            return out("Physical size: 1080x2340")
        if "cat /sdcard" in j:
            return out(e="cat: No such file or directory", rc=1)      # 폰 안 명령의 실패는 연결 오류가 아니다
        return out()


class Clock:
    """잠들지 않고 시간만 흐르는 시계."""
    def __init__(self):
        self.t = 1_800_000_000.0

    def time(self):
        self.t += 0.01
        return self.t

    def sleep(self, s):
        self.t += s


def patched(test, adb):
    for p in (patch.object(phone.subprocess, "run", adb.run), patch.object(phone, "adb_path", lambda: "adb")):
        p.start()
        test.addCleanup(p.stop)


class Engine(unittest.TestCase):
    def setUp(self):
        self.adb = FakeAdb([D])
        patched(self, self.adb)

    def session(self, topic="", minutes=5, serial=D, **kw):
        logs = []
        with patch.object(phone, "time", Clock()):
            msg = phone.session(serial, topic, minutes, logs.append, **kw)
        return msg, logs

    def test_missing_phone_is_error(self):
        for force in (True, False):
            with self.assertRaisesRegex(phone.PhoneError, "연결돼 있지"):
                self.session(serial=A, force=force)

    def test_unauthorized_and_offline(self):
        self.adb.st[D] = "unauthorized"
        with self.assertRaisesRegex(phone.PhoneError, "허용"):
            self.session()
        self.adb.st[D] = "offline"
        with self.assertRaisesRegex(phone.PhoneError, "불안정"):
            self.session()

    def test_command_failure_is_not_link_error(self):
        self.assertEqual(phone._adb("shell", "cat", "/sdcard/_ui.xml", serial=D), "")

    def test_all_has_no_tag(self):
        msg, logs = self.session("")
        self.assertTrue(msg.startswith("끝: 5분"), msg)
        self.assertFalse([x for x in self.adb.sent if "explore/tags" in x[1]])

    def test_topic_first_and_again(self):
        msg, logs = self.session("집밥, 요리 레시피", 20)
        urls = [x[1] for x in self.adb.sent if "instagram.com" in x[1]]
        self.assertIn("explore/tags", urls[0])
        self.assertGreaterEqual(sum("explore/tags" in u for u in urls), 2)
        self.assertEqual({w for w in ("집밥", "요리레시피") if any(urllib.parse.quote(w) in u for u in urls)}, {"집밥", "요리레시피"})
        self.assertIn("태그", msg)
        self.assertTrue(msg.startswith("끝: 20분") or msg.startswith("끝: 21분"), msg)

    def test_in_use_only_when_not_forced(self):
        self.adb.awake = True
        self.assertEqual(self.session(minutes=1)[0], phone.IN_USE)
        self.assertTrue(self.session(minutes=1, force=True)[0].startswith("끝"))

    def test_devices_survives_unplug(self):
        self.adb.st[A] = "device"
        real = phone._adb

        def flaky(*a, serial="", timeout=20):
            if serial == A:
                raise phone.PhoneError("빠짐")
            return real(*a, serial=serial, timeout=timeout)
        with patch.object(phone, "_adb", flaky):
            self.assertEqual({d.serial: d.state for d in phone.devices()}, {D: "device", A: "offline"})


def node(rid="", desc="", box=(0, 0, 100, 100), text="", cls="android.view.View", selected=False):
    return (f'<node text="{text}" resource-id="{phone.IG}:id/{rid}" class="{cls}" content-desc="{desc}" selected="{str(selected).lower()}" '
            f'bounds="[{box[0]},{box[1]}][{box[2]},{box[3]}]"/>')


def screen(*nodes):
    return "<?xml version='1.0' encoding='UTF-8' standalone='yes' ?><hierarchy rotation=\"0\">" + "".join(nodes) + "</hierarchy>"


# 2026-12-30 실제 폰(인스타 460)에서 광고가 열렸던 화면 그대로의 이름·자리
AD_PHOTO = node("row_feed_photo_imageview", "광고 가게님의 사진, 좋아요 1,271개, 댓글 59개", (0, 100, 1080, 1273))
CTA = node("cta_container", "", (0, 1274, 1080, 1398))
LIKE = node("row_feed_button_like", "좋아요", (34, 1428, 102, 1496))
COMMENT = node("row_feed_button_comment", "댓글 달기", (233, 1398, 301, 1527))
REEL_POST = node("row_feed_photo_imageview", "추천 누구님의 릴스, 좋아요 24개, 댓글 395개, 12월 22일", (0, 100, 1080, 1273))
HOME_TABS = node("feed_tab", "홈", (56, 2070, 249, 2205), selected=True) + node("clips_tab", "릴스", (249, 2070, 442, 2205))
SHEET = node("layout_comment_thread_edittext", "", (100, 2100, 900, 2200), cls="android.widget.EditText")


class LivePhone(FakeAdb):
    """화면이 저절로 꺼지고, 누른 자리에 따라 화면이 바뀌는 가짜 폰."""
    SLEEP = 30

    def __init__(self, clock, feed, opens=True):
        super().__init__([D])
        self.clock, self.feed, self.opens = clock, feed, opens
        self.home, self.sheet, self.awake, self.last = True, False, True, clock.t
        self.slept, self.wrong, self.ads = 0, [], 0
        self.app = "com.android.settings/.Settings"

    def run(self, cmd, **kw):
        j = " ".join(cmd[3:])
        self.clock.t += 0.1
        if self.awake and self.clock.t - self.last > self.SLEEP:
            self.awake, self.slept = False, self.slept + 1
        inp = "shell input" in j
        if inp and "keyevent 223" in j:
            self.awake = False
        elif inp and (self.awake or "keyevent 224" in j):
            self.awake, self.last = True, self.clock.t
        if inp and "keyevent" not in j and not self.app.startswith(phone.IG):
            self.wrong.append((self.app, j))
        m = re.search(r"input tap (\d+) (\d+)", j)
        if m and self.app == IG_MAIN and not self.sheet:
            x, y = int(m[1]), int(m[2])
            if 249 <= x <= 442 and y >= 2070:
                self.home = False
            elif 233 <= x <= 301 and 1398 <= y <= 1527:
                self.sheet = self.opens
            elif y < 1398 and "광고" in self.feed:
                self.app, self.ads = "com.android.chrome/.Main", self.ads + 1
        if "keyevent 4" in j:
            if self.sheet:
                self.sheet = False
            else:
                self.app = "com.android.settings/.Settings"
        if "am start" in j:
            self.sheet = False
        if "force-stop" in j:
            self.app = "com.android.settings/.Settings"
        r = super().run(cmd, **kw)
        if "cat /sdcard" in j:
            r = types.SimpleNamespace(stdout=screen(SHEET if self.sheet else self.feed + (HOME_TABS if self.home else "")), stderr="", returncode=0)
        return r


class StayInside(unittest.TestCase):
    """광고를 누르지 않고, 인스타 안에 머물고, 정한 시간을 채운다."""

    def go(self, feed, minutes=10, opens=True, topic="", hook=None, seed=0):
        clock = Clock()
        adb = LivePhone(clock, feed, opens)
        if hook:
            hook(adb, clock)
        logs = []
        phone.random.seed(seed)
        with patch.object(phone, "time", clock), patch.object(phone, "adb_path", lambda: "adb"), patch.object(phone.subprocess, "run", adb.run):
            t0 = clock.t
            try:
                msg = phone.session(D, topic, minutes, logs.append, force=True)
            except phone.PhoneError as exc:
                msg = str(exc)
        return adb, msg, logs, (clock.t - t0) / 60

    def test_real_ad_screen_has_no_target(self):
        items = phone.parse_items(screen(AD_PHOTO, CTA, LIKE, COMMENT, HOME_TABS))
        self.assertTrue(phone.is_ad(items))
        self.assertEqual(phone.comment_button(items).box, (233, 1398, 301, 1527))
        self.assertIsNone(phone.comment_button(phone.parse_items(screen(AD_PHOTO, REEL_POST))))
        self.assertFalse(phone.is_ad(phone.parse_items(screen(REEL_POST, LIKE, COMMENT, node(desc="Adele님의 프로필")))))

    def test_liked_post_is_not_unliked(self):
        for n in (node("like_button", "좋아요 취소"), node("like_button", "Unlike"), node("like_button", "좋아요", selected=True)):
            self.assertIsNone(phone.like_button(phone.parse_items(screen(n))))

    def test_ads_are_never_tapped(self):
        for seed in range(12):
            adb, msg, _, _ = self.go(AD_PHOTO + CTA + LIKE + COMMENT, seed=seed)
            self.assertEqual((adb.ads, adb.wrong), (0, []))
            self.assertTrue(msg.startswith("끝: 10분"), msg)
            self.assertNotIn("되돌아온", msg)

    def test_full_time_without_screen_timeout(self):
        for minutes in (2, 5, 10):
            for seed in range(6):
                adb, msg, _, took = self.go(REEL_POST + LIKE + COMMENT, minutes, seed=seed)
                self.assertEqual((adb.slept, adb.wrong), (0, []))
                self.assertTrue(minutes <= took < minutes + 0.6, (minutes, took))
                self.assertFalse(adb.home)                          # 홈이 아니라 릴스 탭에서 돈다

    def test_comment_and_back(self):
        used = 0
        for seed in range(12):
            for opens in (True, False):                             # 댓글창이 안 열리면 뒤로가기도 없다
                adb, msg, logs, _ = self.go(REEL_POST + LIKE + COMMENT, opens=opens, seed=seed)
                backs = [c for _s, c in adb.sent if c.endswith("keyevent 4")]
                self.assertNotIn("되돌아온", msg)
                if opens:
                    used += len(backs)
                    self.assertEqual(len(backs), sum("댓글창" in x for x in logs))
                else:
                    self.assertEqual(backs, [])
        self.assertGreater(used, 0)

    def test_comes_back_when_pushed_out(self):
        def hook(adb, clock):
            real, out_at = adb.run, [clock.t + 60, clock.t + 200]

            def run(cmd, **kw):
                if out_at and clock.t > out_at[0] and "dumpsys window" in " ".join(cmd):
                    out_at.pop(0)
                    adb.app = "com.android.chrome/.Main"
                return real(cmd, **kw)
            adb.run = run
        adb, msg, logs, _ = self.go(REEL_POST, hook=hook)
        self.assertEqual(adb.wrong, [])
        self.assertIn("되돌아온 횟수 2", msg)
        self.assertTrue(any("com.android.chrome" in x for x in logs))

    def test_gives_up_with_reason(self):
        def hook(adb, _clock):
            real = adb.run

            def run(cmd, **kw):
                r = real(cmd, **kw)
                adb.app = "com.android.chrome/.Main"
                return r
            adb.run = run
        adb, msg, _, took = self.go(REEL_POST, hook=hook)
        self.assertIn("돌아가지 못했어요", msg)
        self.assertIn("com.android.chrome", msg)
        self.assertIn("10분 중", msg)
        self.assertLess(took, 1)
        self.assertEqual(adb.wrong, [])
        self.assertIn("keyevent 223", adb.sent[-2][1])

    def test_screen_goes_off_before_closing(self):
        adb, _, _, _ = self.go(REEL_POST, 2)
        self.assertEqual([c for _s, c in adb.sent[-2:]], ["shell input keyevent 223", f"shell am force-stop {phone.IG}"])


class Upload(unittest.TestCase):
    def setUp(self):
        self.adb = FakeAdb([D])
        patched(self, self.adb)
        p = patch.object(phoneup, "time", Clock())
        p.start()
        self.addCleanup(p.stop)

    def test_retry_continues_when_phone_gone(self):
        n = []

        def one(serial, post, **kw):
            n.append(1)
            self.adb.st.pop(D, None)
            if len(n) < 3:
                raise phoneup.UploadFail("화면 못 찾음")
            return "✅ 올라감"
        with patch.object(phoneup, "upload_one", one):
            self.assertEqual(phoneup.upload_with_retry(D, None, log=lambda m: None), "✅ 올라감")
        self.assertEqual(len(n), 3)

    def test_no_double_post_after_share(self):
        """«공유»를 누른 직후 연결이 끊기면 다시 올리지 않는다."""
        taps = []
        node = phoneup.Node("공유", "", "", (0, 0, 10, 10), True)

        def tap(sc, n):
            taps.append(n)
            raise phone.PhoneError("끊김")
        post = types.SimpleNamespace(reels=False, images=["a"], video=None, caption="")
        S = phoneup.Screen
        with patch.object(phoneup, "has_keyboard", lambda s: True), patch.object(phoneup, "wake", lambda *a: None), \
                patch.object(phoneup, "push", lambda *a: []), patch.object(phoneup, "post_count", lambda sc: 1), \
                patch.object(phoneup, "pick_photos", lambda sc, n: n), patch.object(S, "snap", lambda *a: None), \
                patch.object(S, "blocked", lambda s: ""), patch.object(S, "wait_tap", lambda *a, **k: node), \
                patch.object(S, "find", lambda s, *w, **k: node if "공유" in w else None), patch.object(S, "tap", tap):
            with self.assertRaisesRegex(phoneup.Blocked, "두 번"):
                phoneup.upload_with_retry(D, post, music=False, test=False, log=lambda m: None)
        self.assertEqual(len(taps), 1)

    def test_push_and_keyboard(self):
        self.assertFalse(phone.has_keyboard(D))
        with self.assertRaises(phone.PhoneError):
            phoneup.Screen(A, print, lambda: False, "t").sh("rm", "-f", "x")


class Screen(unittest.TestCase):
    def make(self, on=(D,), live=(D,), awake=False, **ck):
        self.adb = FakeAdb(live, awake)
        patched(self, self.adb)
        s = {"phones": {k: {"name": n, "pin": ""} for k, n in NAMES.items()},
             "cookie": {"v": 2, "phones": {k: {"on": k in on} for k in NAMES}, "mode": "random", "start": "00:00", "end": "23:59", **ck}}
        self.calls, self.box = [], []

        def session(serial, topic, minutes, log, stop=lambda: False, force=False, pin=""):
            self.calls.append(types.SimpleNamespace(serial=serial, topic=topic, minutes=minutes, force=force))
            end = time.time() + 5
            while not stop() and time.time() < end and serial not in self.finish:
                time.sleep(0.01)
            return "끝: 0분, 릴스 1개, 좋아요 0"
        self.finish = set()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ck_file = Path(tmp.name) / "기록.txt"
        ps = [patch.object(app, "CK_LOG", self.ck_file), patch.object(phone, "session", session), patch.object(app, "load_settings", lambda: copy.deepcopy(s)),
              patch.object(app.QMessageBox, "information", lambda *a: self.box.append(a[-1])),
              patch.object(app.Main, "run_update", lambda *a, **k: None),
              patch.object(app.Main, "refresh_design", lambda *a: None)]     # 표지 미리보기 그리기(몇 초)는 이 검사와 상관없다
        ps += [patch.object(m, "save_settings", lambda s: None) for m in
               (app, common, command, oneclick, pc_up, phone_up, sched, settings_page) if hasattr(m, "save_settings")]
        for p in ps:
            p.start()
            self.addCleanup(p.stop)
        w = app.Main()
        w.ck_timer.stop()
        self.addCleanup(self.close, w)
        w.nav_to("cookie")
        self.until(lambda: not w.ck_scanning)
        return w

    def until(self, ok, secs=15):
        end = time.time() + secs
        while time.time() < end:
            QT.processEvents()
            if ok():
                return
            time.sleep(0.005)
        self.fail("기다리던 상태가 되지 않았어요")

    def close(self, w):
        w.ck_stop_all()
        self.until(lambda: not w.ck_runs and not w.bg)
        w.deleteLater()

    def ran(self):
        return [c.serial for c in self.calls]

    # ① 폰 고르기
    def test_default_pick_is_on_and_connected(self):
        w = self.make()
        self.assertEqual(w.ck_pick.currentData(), D)
        self.assertIn("연결됨", w.ck_pick.currentText())
        self.assertIn("연결 안 됨", w.ck_pick.itemText(0))
        self.assertIn("2번폰", w.ck_target.text())

    def test_pick_survives_redraw(self):
        w = self.make(live=(A, D))
        w.ck_pick.setCurrentIndex(w.ck_pick.findData(C))
        w.ck_pick.activated.emit(w.ck_pick.currentIndex())
        w.ck_changed()
        w.ck_refresh()
        self.until(lambda: not w.ck_scanning)
        self.assertEqual(w.ck_pick.currentData(), C)

    def test_test_blocked_when_not_connected(self):
        w = self.make()
        ok, why = w.cookie_test(A, 2)
        self.assertFalse(ok)
        self.assertIn("2번폰", why)
        self.assertEqual((self.ran(), len(self.box)), ([], 1))

    def test_now_uses_only_on_and_connected(self):
        w = self.make(awake=True)
        self.assertTrue(w.ck_start(now=True)[0])
        self.until(lambda: self.calls)
        self.assertEqual(self.ran(), [D])
        self.assertTrue(self.calls[0].force)

    def test_now_runs_every_phone_within_parallel(self):
        w = self.make(on=NAMES, live=NAMES, parallel=3)
        w.ck_start(now=True)
        self.until(lambda: len(self.calls) == 3)
        self.assertEqual(len(w.ck_runs), 3)
        self.finish.add(self.calls[0].serial)
        self.until(lambda: len(self.calls) == 4)
        self.assertEqual(set(self.ran()), set(NAMES))
        self.assertTrue(all(c.force for c in self.calls))
        self.assertFalse(w.ck_now_set)

    def test_now_works_after_day_end(self):
        w = self.make(mode="fixed", fixed=[])
        w.ck_cfg().update(mode="random", start="00:00", end="00:01")
        w.ck_start(now=True)
        self.until(lambda: self.calls)
        self.assertEqual(self.ran(), [D])

    def test_start_blocked_when_none_connected(self):
        w = self.make(live=(A,))
        for now in (True, False):
            ok, why = w.ck_start(now=now)
            self.assertFalse(ok)
            self.assertIn("1번폰", why)
        self.assertFalse(w.s["cookie_auto"])
        self.assertEqual(self.ran(), [])

    def test_scheduled_run_is_not_forced(self):
        w = self.make()
        w.ck_start()
        self.assertEqual(self.ran(), [])
        w.ck_queue = [(time.time() - 1, D, 20.0)]
        w.cookie_tick()
        self.until(lambda: self.calls)
        self.assertFalse(self.calls[0].force)

    def test_switch_off_stops_only_that_phone(self):
        w = self.make(on=(A, D), live=(A, D))
        w.ck_start(now=True)
        self.until(lambda: len(self.calls) == 2)
        w.ck_phone(D, False)
        self.until(lambda: D not in w.ck_runs)
        self.assertIn(A, w.ck_runs)
        self.assertFalse([x for x in w.ck_queue if x[1] == D])

    # ② 카테고리
    def test_topic_goes_to_engine_and_is_kept(self):
        w = self.make()
        w.ck_topic_b["food"].click()
        self.assertEqual([k for k, b in w.ck_topic_b.items() if b.isChecked()], ["food"])
        w.ck_words.setText("집밥, 반찬")
        w.ck_words.editingFinished.emit()
        w.ck_topic_b["car"].click()
        w.ck_topic_b["food"].click()
        self.assertEqual(w.ck_words.text(), "집밥, 반찬")
        self.assertIn("요리·맛집", w.ck_target.text())
        w.ck_start(now=True)
        self.until(lambda: self.calls)
        self.assertEqual(self.calls[0].topic, "집밥, 반찬")

    def test_topic_default_all(self):
        w = self.make()
        w.cookie_test(D, 2)
        self.until(lambda: self.calls)
        self.assertEqual(self.calls[0].topic, "")

    def test_topic_card_is_first_and_open(self):
        w = self.make()
        w.show()
        QT.processEvents()
        top = lambda x: x.mapTo(w, x.rect().topLeft()).y()  # noqa: E731
        self.assertTrue(all(b.isVisible() for b in w.ck_topic_b.values()))
        self.assertLess(max(top(b) for b in w.ck_topic_b.values()), top(w.ck_pick))
        w.hide()

    @unittest.skipIf(os.environ["QT_QPA_PLATFORM"] == "offscreen", "화면 없는 방식은 글자 폭이 실제와 달라 QT_QPA_PLATFORM=windows 로 잰다")
    def test_small_window_is_not_cut(self):
        """1100px 창에서 가로로 잘리지 않는다 (폰 이름이 길고 모두 연결 안 됐을 때)."""
        old = QT.styleSheet(), QT.font()
        QT.setStyleSheet(app.QSS)
        QT.setFont(app.QFont(app._UI_FONT, 12))
        self.addCleanup(lambda: (QT.setStyleSheet(old[0]), QT.setFont(old[1])))
        with patch.dict(NAMES, {k: f"{n}(0000-0000)" for k, n in NAMES.items()}):
            w = self.make(on=NAMES, live=())
        w.setAttribute(app.Qt.WA_DontShowOnScreen)
        w.resize(1100, 920)
        w.show()
        w.ck_cfg()["test_min"] = 60
        w.ck_show_target()
        QT.processEvents()
        p = w.cookie_pg
        self.assertLessEqual(p.widget().minimumSizeHint().width(), p.viewport().width())
        w.hide()

    # ③ 시험 시간
    def test_menu_choices_start_at_once(self):
        w = self.make()
        w.ck_test_menu()
        texts = [a.text() for a in w.ck_menu.actions() if a.text()]
        self.assertEqual([t.replace("✓ ", "") for t in texts], ["2분 시험", "5분 시험", "10분 시험", "15분 시험", "직접 입력…"])
        next(a for a in w.ck_menu.actions() if a.text() == "5분 시험").trigger()
        w.ck_menu.close()
        self.until(lambda: self.calls)
        self.assertEqual((self.calls[0].serial, self.calls[0].minutes, self.calls[0].force), (D, 5, True))
        self.assertIn("5분 시험", w.ck_test_b.text())
        self.assertIn("5분", w.ck_test_h.text())
        self.finish.add(D)
        self.until(lambda: not w.ck_runs)
        self.assertTrue(w.s["cookie_tested"])

    def test_custom_minutes(self):
        w = self.make()
        with patch.object(app.QInputDialog, "getInt", lambda *a: (37, True) if a[-2:] == (1, 60) else (0, False)):
            w.ck_test_ask()
        self.until(lambda: self.calls)
        self.assertEqual(self.calls[0].minutes, 37)

    def test_log_is_kept_in_file(self):
        w = self.make()
        w.cookie_test(D, 5)
        self.until(lambda: self.calls)
        w.ck_stop_all()
        self.until(lambda: not w.ck_runs)
        text = self.ck_file.read_text(encoding="utf-8")
        for want in ("2번폰 시험 시작 (5분", "끝: 0분", "직접 멈춰서"):
            self.assertIn(want, text)

    def test_stopped_test_is_not_a_pass(self):
        w = self.make()
        w.cookie_test(D, 5)
        self.until(lambda: self.calls)
        w.ck_stop_all()
        self.until(lambda: not w.ck_runs)
        self.assertFalse(w.s.get("cookie_tested"))

    def test_command_minutes(self):
        w = self.make()
        ok, msg, _ = w.cm_do("cookie_test", {"phone": "2번폰", "minutes": 7})
        self.assertTrue(ok and "7분" in msg)
        ok, msg, _ = w.cm_do("cookie_test", {"phone": "1번폰"})
        self.assertFalse(ok)
        self.assertEqual(self.box, [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
