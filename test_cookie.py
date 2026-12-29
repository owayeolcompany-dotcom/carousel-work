"""쿠키작업 회귀 검사 — 가짜 adb 로 돌린다(진짜 폰·저장된 설정은 건드리지 않는다).  실행: python test_cookie.py"""
from __future__ import annotations

import copy
import os
import time
import types
import unittest
import urllib.parse
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import app  # noqa: E402
from screens import command, common, oneclick, pc_up, phone_up, sched, settings_page  # noqa: E402
from studio import phone, phoneup  # noqa: E402

A, B, C, D = "SER1", "SER4", "SER3", "SER2"          # 등록 순서 (1번·4번·3번·2번폰)
NAMES = {A: "1번폰", B: "4번폰", C: "3번폰", D: "2번폰"}
QT = app.QApplication.instance() or app.QApplication([])


class FakeAdb:
    def __init__(self, live=(), awake=False):
        self.st = {s: "device" for s in live}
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
        ps = [patch.object(phone, "session", session), patch.object(app, "load_settings", lambda: copy.deepcopy(s)),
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
