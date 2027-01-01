import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import _pathsetup  # noqa: F401
import pyqt5_bootstrap
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from config import ConfigLoader
from ui_modern import ModernMainWindow, is_modern_theme
from ui_modern.dialogs.settings_dialog import ModernSettingsDialog
from ui_modern.components.buttons import ModernButton
from ui_modern.theme import dp


class SettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        if sys.platform == "win32":
            pyqt5_bootstrap.ensure_qt_plugins()
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        profile = patch("config._get_app_dir", return_value=self.root)
        profile.start()
        self.addCleanup(profile.stop)
        self.cfg = ConfigLoader()
        self.assertTrue(self.cfg.set_app_settings(dict(
            theme="community-modern", ui_style="sidebar", show_recording_tray=False,
            auto_check_update=False, modern_animations=False, clipboard_auto_detect=False,
            custom_ui_scale="1.1", last_save_path=self.root, update_policy="ask",
        )))

    def dialog(self):
        dlg = ModernSettingsDialog(self.cfg)
        self.addCleanup(dlg.deleteLater)
        return dlg

    def window(self):
        for method in ("_post_init", "_init_system_tray", "_fetch_danmaku_async"):
            stub = patch.object(ModernMainWindow, method)
            stub.start()
            self.addCleanup(stub.stop)
        win = ModernMainWindow(self.cfg)
        self.addCleanup(win.deleteLater)
        self.addCleanup(win.cleanup_for_switch)
        return win

    def test_settings_roundtrip_preserves_legacy(self):
        dlg = self.dialog()
        self.assertEqual(dlg._widgets["custom_ui_scale"][1].currentData(), 1.1)
        self.assertEqual(set(dlg._defaults), set(dlg._widgets) - {"theme"})
        for key in ("remember_login", "permission_denied_retries", "show_merge_window", "update_policy"):
            self.assertNotIn(key, dlg._widgets)
        dlg._widgets["max_threads"][1].setValue(7)
        dlg._widgets["default_save_path"][1].setText(self.root)
        saved = Mock()
        dlg.settingsSaved.connect(saved)
        dlg.reject()
        again = ConfigLoader()
        self.assertEqual(again.get_app_setting("max_threads"), 7)
        self.assertEqual(again.get_app_setting("custom_ui_scale"), "1.1")
        self.assertEqual(again.get_app_setting("update_policy"), "ask")
        self.assertEqual(again.get_app_setting("default_save_path"), self.root)
        self.assertNotIn("theme", saved.call_args.args[0])

    def test_automatic_save_and_close(self):
        with patch.object(self.cfg, "set_app_settings", wraps=self.cfg.set_app_settings) as commit:
            dlg = self.dialog()
            dlg.show()
            self.app.processEvents()
            self.assertNotIn("保存并应用", [b.text() for b in dlg.findChildren(ModernButton)])
            commit.assert_not_called()
            dlg._widgets["auto_open_folder"][1].click()
            self.assertTrue(ConfigLoader().get_app_setting("auto_open_folder"))
            self.assertTrue(dlg.isVisible())
            commit.reset_mock()
            edit = dlg._widgets["filename_template"][1]
            edit.setText("a")
            edit.setText("abc")
            commit.assert_not_called()
            QTest.qWait(600)
            commit.assert_called_once_with({"filename_template": "abc"})
            self.assertTrue(dlg.isVisible())
            edit.setText("final")
            QTest.keyClick(dlg, Qt.Key_Escape)
            self.assertFalse(dlg.isVisible())
            self.assertEqual(ConfigLoader().get_app_setting("filename_template"), "final")
            self.assertFalse(dlg._save_timer.isActive())

    def test_classic_themes_available(self):
        for style in ("style-classic", "style-classic-dark"):
            self.cfg.set_app_settings(dict(theme="community-modern", ui_style="sidebar"))
            dlg = self.dialog()
            switched = Mock()
            dlg.uiModeSwitchRequested.connect(switched)
            dlg._ui_mode_combo.setCurrentIndex(dlg._ui_mode_combo.findData(style))
            switched.assert_called_once_with(style)
            loaded = ConfigLoader()
            self.assertFalse(is_modern_theme(loaded))
            self.assertEqual(loaded.get_app_setting("theme"), style)
            self.assertEqual(loaded.get_app_setting("ui_style"), "classic")

    def test_failed_save_does_not_apply_or_switch(self):
        dlg = self.dialog()
        before = Path(self.cfg.config_file).read_bytes()
        saved = Mock()
        dlg.settingsSaved.connect(saved)
        with patch("config.os.replace", side_effect=PermissionError()), patch(
            "ui_modern.dialogs.settings_dialog.show_info"
        ) as warning:
            dlg._ui_mode_combo.setCurrentIndex(1)
            warning.assert_called_once()
        self.assertEqual(dlg._ui_mode_combo.currentData(), "community-modern")
        saved.assert_not_called()
        self.assertEqual(Path(self.cfg.config_file).read_bytes(), before)
        self.assertTrue(is_modern_theme(self.cfg))
        self.assertEqual(dlg.result(), 0)

    def test_reset_applies_once_and_preserves_theme(self):
        self.cfg.set_app_settings(dict(filename_template="X", auto_open_folder=True, max_threads=9))
        dlg = self.dialog()
        with patch("ui_modern.dialogs.settings_dialog.ask_confirm", return_value=True), patch.object(
            self.cfg, "set_app_settings", wraps=self.cfg.set_app_settings
        ) as commit:
            dlg._on_reset_defaults()
        commit.assert_called_once()
        self.assertEqual(self.cfg.get_app_setting("max_threads"), 4)
        values = dlg._values()
        self.assertEqual(values.pop("theme"), "community-modern")
        from config import _default_download_dir
        self.assertEqual(values, {**dlg._defaults, "default_save_path": _default_download_dir()})
        dlg.reject()
        self.assertEqual(ConfigLoader().get_app_setting("filename_template"), "")

    def test_apply_download_and_display_options(self):
        win = self.window()
        dlg = self.dialog()
        dlg.settingsSaved.connect(win._on_settings_saved)
        data = dict(success=True, title="demo", qualities=[(80, "1080P"), (64, "720P")],
                    audio_qualities=[(30280, "192K"), (30216, "64K")], episodes=[dict(page=1)])
        win.video_page.set_video_info(data)
        win.all_in_one_page.set_video_info(data)
        for key, value in (("default_quality", 64), ("audio_quality", 30216), ("danmaku_output_format", "ASS")):
            combo = dlg._widgets[key][1]
            combo.setCurrentIndex(combo.findData(value))
        for key in ("show_download_speed", "show_titlebar_fps", "auto_download_cover",
                    "auto_download_danmaku", "clipboard_auto_detect"):
            dlg._widgets[key][1].click()
        self.assertTrue(win._clipboard_enabled)
        win._set_clipboard_detection(False)
        self.assertFalse(win._clipboard_enabled)
        win.title_bar.resize(dp(1300), dp(45))
        win.title_bar.set_show_speed(False)
        self.assertFalse(win.title_bar.stats_widget.isHidden())
        self.assertFalse(win.title_bar._fps_wrap.isHidden())
        self.assertTrue(win.title_bar._up_lbl.parentWidget().isHidden())
        self.assertFalse(win.all_in_one_page.cover_check.isChecked())
        self.assertTrue(win.all_in_one_page.danmaku_check.isChecked())
        self.assertEqual(win.all_in_one_page.danmaku_fmt_combo.currentData(), "ASS")
        self.assertEqual(win.danmaku_page.danmaku_format(), "ASS")
        for _ in range(2):
            self.assertEqual(win.all_in_one_page.qn_combo.currentData(), 64)
            self.assertEqual(win.video_page.selected_qn(), 64)
            self.assertEqual(win.video_page.selected_audio_quality(), 30216)
            win.video_page.set_video_info(data)
            win.all_in_one_page.set_video_info(data)

    def test_settings_action_buttons(self):
        dlg = self.dialog()
        for label, signal in [("检查更新", dlg.checkUpdateRequested), ("查看软著证书", dlg.showAboutCertRequested),
                              ("检测当前登录状态", dlg.verifyCookieRequested), ("检查 / 安装工具", dlg.manageToolsRequested)]:
            slot = Mock()
            signal.connect(slot)
            next(b for b in dlg.findChildren(ModernButton) if b.text() == label).click()
            slot.assert_called_once_with()

    def test_completed_task_notifies_once(self):
        win = self.window()
        self.cfg.set_app_settings(dict(play_sound_on_complete=True, auto_open_folder=True))
        win.task_manager = Mock()
        with patch("ui_modern.main_window.main_window.open_path_in_explorer") as folder, patch.object(
            QApplication, "beep"
        ) as beep:
            for state in ("downloading", "failed", "completed", "completed"):
                win.task_manager.get_task.return_value = dict(status=state, save_path=self.root)
                win._on_task_status("12")
            beep.assert_called_once()
            folder.assert_called_once_with(self.root)

    def test_recording_tray_switch_and_stop(self):
        win = self.window()
        thread = Mock(room_id="123")
        thread.isRunning.return_value = True
        win.live_page._record_thread = thread
        with patch("ui_modern.windows.recording_tray.QSystemTrayIcon.isSystemTrayAvailable", return_value=False):
            self.cfg.set_app_setting("show_recording_tray", True)
            win._on_settings_saved({"show_recording_tray": True})
            tray = win._recording_tray
            self.assertIn("直播间 123", tray._sessions)
            tray.stopRequested.emit("直播间 123")
            thread.stop.assert_called_once()
            thread.isRunning.return_value = False
            win.live_page.recordingChanged.emit()
            self.assertFalse(tray._sessions)
            self.cfg.set_app_setting("show_recording_tray", False)
            win._on_settings_saved({"show_recording_tray": False})
            self.assertIsNone(win._recording_tray)

    def test_no_switch_during_recording(self):
        win = self.window()
        win._switch_ui_callback = Mock()
        with patch.object(win.live_page, "has_active_recording", return_value=True), patch(
            "ui_modern.main_window.main_window.show_info"
        ) as alert:
            win._request_ui_switch("style-classic")
            alert.assert_called_once()
        self.assertFalse(win._switching_ui)
        win._switch_ui_callback.assert_not_called()

    def test_update_only_opens_valid_link_when_requested(self):
        win = self.window()
        with patch("ui_modern.main_window.main_window.QDesktopServices.openUrl") as open_url:
            win._open_update_link({"download_url": "file:///tmp/foo"})
            open_url.assert_not_called()
            win._open_update_link({"download_url": "https://example.invalid/update"})
            open_url.assert_called_once()

    def test_tools_failed_install_shows_failure(self):
        from ui_modern.dialogs.info_dialogs import ModernToolsDialog
        with patch("tool_manager.get_tool_manager") as manager, patch(
            "ui_modern.dialogs.info_dialogs.threading.Thread"
        ) as thread:
            manager.return_value.check_tools_installed.return_value = {}
            manager.return_value.install_tools.return_value = {"success": False, "message": "offline"}
            dlg = ModernToolsDialog()
            self.addCleanup(dlg.deleteLater)
            dlg._install()
            thread.call_args.kwargs["target"]()
            self.assertEqual(dlg.status_lbl.text(), "offline")
            self.assertFalse(dlg.install_btn.is_loading())
