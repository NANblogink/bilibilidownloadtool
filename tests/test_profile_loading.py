import os
import time
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import _pathsetup
import pyqt5_bootstrap
pyqt5_bootstrap.ensure_qt_plugins()
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication, QWidget
from bilibili_parser import BilibiliParser
from ui import BilibiliDownloader, CookieTestDialog, ProfileDialog
from ui_modern.dialogs.login_dialog import ModernLoginDialog


def make_parser():
    p = BilibiliParser.__new__(BilibiliParser)
    p.config = Mock()
    p.config.get_api_url.return_value = "https://example.invalid/nav"
    p.cookies = {"SESSDATA": "demo"}
    p.user_info = None
    p.session = Mock(headers={})
    p._enforce_request_interval = Mock()
    return p


OK = (True, {"code": 0, "data": {"isLogin": True, "uname": "demo", "mid": 8}})


class AccountRequestTests(unittest.TestCase):
    def test_limited_response_does_not_sleep_or_start_interactive_check(self):
        for status, code in [(429, 0), (412, 0), (200, -799), (200, -509), (200, -352)]:
            p = make_parser()
            p.session.get.return_value = Mock(status_code=status, cookies={}, text='{"code":%s}' % code)
            with patch("bilibili_parser.time.sleep") as delay, patch.object(p, "_generate_bili_ticket") as ticket:
                info = p.get_user_info()
                self.assertFalse(info["success"])
                self.assertFalse(info.get("login_expired"))
                p.get_user_info()
                p.session.get.assert_called_once()
                self.assertEqual(p.session.get.call_args.kwargs["timeout"], (2, 3))
                delay.assert_not_called()
                ticket.assert_not_called()

    def test_verification_reuses_login_response(self):
        p = make_parser()
        p._api_request = Mock(return_value=OK)
        self.assertTrue(p.verify_cookie()[0])
        self.assertEqual(p.get_user_info()["uname"], "demo")
        p._api_request.assert_called_once()

    def test_concurrent_requests_share_result(self):
        p = make_parser()
        entered, release = threading.Event(), threading.Event()

        def fetch(*args, **kwargs):
            entered.set()
            release.wait(2)
            return OK

        p._api_request = Mock(side_effect=fetch)
        with ThreadPoolExecutor(6) as pool:
            jobs = [pool.submit(p.get_user_info) for _ in range(6)]
            self.assertTrue(entered.wait(1))
            release.set()
            self.assertTrue(all(job.result()["success"] for job in jobs))
        p._api_request.assert_called_once()

    def test_switched_account_ignores_old_response(self):
        p = make_parser()

        def fetch(*args, **kwargs):
            p.cookies = {"SESSDATA": "other"}
            return OK

        p._api_request = fetch
        self.assertFalse(p.get_user_info()["success"])
        self.assertIsNone(p.user_info)

    def test_login_does_not_wait_for_initialization(self):
        p = make_parser()
        p._wait_session_ready = Mock()
        p.save_cookies = Mock(return_value=True)
        p._api_request = Mock(return_value=OK)
        self.assertTrue(p._finalize_login(p.cookies)["success"])
        p._wait_session_ready.assert_not_called()


class AccountWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wait_for(self, predicate, seconds=1.5):
        end = time.monotonic() + seconds
        while not predicate() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.005)
        self.assertTrue(predicate())

    def test_cached_first_single_window_and_late_reply(self):
        owner = QWidget()
        self.addCleanup(owner.deleteLater)
        owner.parser = make_parser()
        owner.parser.user_info = {"success": True, "uname": "cached", "mid": "8"}
        release = threading.Event()
        self.addCleanup(release.set)
        started = threading.Event()

        def slow():
            started.set()
            release.wait(3)
            return {"success": True, "name": "updated", "mid": "8"}

        owner.parser.get_user_detail = Mock(side_effect=slow)
        with patch("ui._get_web_engine_view_cls") as web:
            BilibiliDownloader.on_user_info_click(owner)
            first = owner._profile_dialog
            self.assertEqual(first.name_label.text(), "cached")
            BilibiliDownloader.on_user_info_click(owner)
            self.assertIs(owner._profile_dialog, first)
            beat = []
            QTimer.singleShot(25, lambda: beat.append(True))
            self.wait_for(lambda: beat and started.is_set())
            self.assertFalse(first.retry.isEnabled())
            owner.parser.get_user_detail.assert_called_once()
            first.close()
            self.assertIsNone(owner._profile_dialog)
            BilibiliDownloader.on_user_info_click(owner)
            second = owner._profile_dialog
            self.assertIsNot(first, second)
            release.set()
            self.wait_for(lambda: second.name_label.text() == "updated")
            second.close()
            web.assert_not_called()

    def test_timeout_preserves_cache_and_discards_stale_data(self):
        p = make_parser()
        p.user_info = {"uname": "cached", "success": True}
        p.get_user_detail = Mock(return_value={"success": True, "name": "late"})
        dialog = ProfileDialog(p, None)
        self.addCleanup(dialog.close)
        dialog.refresh()
        dialog._timeout()
        self.app.processEvents()
        self.assertTrue(dialog.retry.isEnabled())
        self.assertEqual(dialog.name_label.text(), "cached")
        dialog._finish(1, {"success": True, "name": "old"})
        self.assertEqual(dialog.name_label.text(), "cached")

    def test_hung_account_request_has_deadline_and_can_retry(self):
        p = make_parser()
        release = threading.Event()
        self.addCleanup(release.set)
        p._api_request = Mock(side_effect=lambda *args, **kwargs: (release.wait(8), OK)[1])
        dialog = ProfileDialog(p, None)
        self.addCleanup(dialog.close)
        dialog.show()
        beats = []
        pulse = QTimer(dialog)
        pulse.timeout.connect(lambda: beats.append(True))
        pulse.start(50)
        dialog.refresh()
        self.wait_for(dialog.retry.isEnabled, seconds=6.5)
        self.assertGreater(len(beats), 20)
        self.assertIn("稍后刷新", dialog.status.text())
        release.set()
        p._api_request = Mock(side_effect=[OK, (True, {"code": 0, "data": {"mid": 8, "name": "fresh"}})])
        dialog.retry.click()
        self.wait_for(lambda: dialog.name_label.text() == "fresh")

    def test_avatar_error_does_not_trigger_another_fetch(self):
        window = Mock(_avatar_url="current")
        BilibiliDownloader.on_avatar_loaded(window, "previous", b"")
        window.load_default_avatar.assert_not_called()
        with patch("ui.requests.get") as request:
            BilibiliDownloader.load_default_avatar(window)
            request.assert_not_called()
        self.assertIsNone(window._avatar_url)

    def test_cookie_diagnostics_fetch_off_main_thread(self):
        p = make_parser()
        p.verify_cookie = Mock(return_value=(True, "ok"))
        threads = []

        def load():
            threads.append(threading.current_thread())
            return {"success": True, "uname": "cached"}

        p.get_user_info = load
        dlg = CookieTestDialog(p)
        self.addCleanup(dlg.deleteLater)
        dlg.test_cookie()
        self.wait_for(lambda: dlg.test_btn.isEnabled())
        self.assertIn("cached", dlg.result_text.toPlainText())
        self.assertNotEqual(threads, [threading.main_thread()])

    def test_modern_qr_timer_does_not_overlap(self):
        dlg = Mock(_qr_key="test", _qr_gen=1, _poll_pending=None)
        with patch("ui_modern.dialogs.login_dialog.threading.Thread") as thread:
            ModernLoginDialog._poll_qr(dlg)
            ModernLoginDialog._poll_qr(dlg)
            thread.return_value.start.assert_called_once()
            dlg._alive.return_value = False
            ModernLoginDialog._on_qr_poll_result(dlg, 1, {})
            self.assertIsNone(dlg._poll_pending)
