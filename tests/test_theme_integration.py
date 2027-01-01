import os
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import _pathsetup
import pyqt5_bootstrap

pyqt5_bootstrap.ensure_qt_plugins()
from PyQt5.QtWidgets import QApplication
import ui
from ui_modern import ModernMainWindow, is_modern_theme
from ui_modern.dialogs.settings_dialog import ModernSettingsDialog


class ThemeIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.config = Mock()
        self.settings = dict(theme="community-modern", ui_style="sidebar", modern_animations=False,
                             show_recording_tray=False, default_save_path="D:/Videos",
                             last_save_path="D:/Videos", auto_check_update=False)
        self.config.get_app_setting.side_effect = self.settings.get
        self.config.set_app_settings.side_effect = lambda changes: self.settings.update(changes) or True
        self.addCleanup(ui.set_theme, "style-classic")

    def modern(self):
        with patch.object(ModernMainWindow, "_init_system_tray"), patch.object(ModernMainWindow, "_post_init"):
            w = ui.create_themed_window(self.config)
        self.assertIsInstance(w, ModernMainWindow)
        self.addCleanup(w.cleanup_for_switch)
        return w

    def test_theme_pack_and_space_pagination(self):
        w = self.modern()
        self.assertTrue(is_modern_theme(self.config))
        self.assertTrue(ui.theme_needs_restart("community-modern"))
        self.assertEqual(ui._THEMES["community-modern"]["meta"]["name"], "现代侧栏")
        self.assertGreater(w.receivers(w.v_voucher_captcha_requested), 0)
        videos = [dict(bvid=f"BV{i}", title=str(i)) for i in range(65)]
        w._display_result(dict(type="space", success=True, space_info=dict(mid="1", name="测试"),
                               videos=videos, total=len(videos)))
        dialog = w._space_dialog
        self.addCleanup(dialog.reject)
        self.assertEqual(dialog.table.rowCount(), 30)
        dialog.page_number.setValue(3)
        self.assertEqual(dialog.table.rowCount(), 5)

    def test_legacy_layouts_remain_separate(self):
        for theme in ["style-sidebar", "style-classic", "style-classic-dark"]:
            self.settings["theme"] = theme
            self.assertFalse(is_modern_theme(self.config))
            with patch.object(ui, "BilibiliDownloader") as classic:
                self.assertIs(ui.create_themed_window(self.config), classic.return_value)

    def test_missing_theme_restores_classic(self):
        with patch.object(ui, "_THEMES", {}), patch.object(ui, "load_user_themes"), \
                patch.object(ui, "BilibiliDownloader") as classic, patch.object(ui.logger, "exception"):
            self.assertIs(ui.create_themed_window(self.config), classic.return_value)
        self.assertEqual(self.settings["theme"], "style-classic")
        self.assertEqual(self.settings["ui_style"], "classic")

    def test_pending_download_defers_restart(self):
        ui.load_user_themes()
        window = Mock(config=self.config)
        window.download_manager.active_tasks = {"task": {}}
        with patch.object(ui.QMessageBox, "question") as prompt:
            self.assertTrue(ui.BilibiliDownloader._apply_theme_by_id(window, "community-modern"))
            prompt.assert_not_called()
            window._restart_app.assert_not_called()

    def test_save_and_restart(self):
        ui.load_user_themes()
        self.settings.update(theme="style-classic", ui_style="classic")
        self.assertTrue(ui.set_theme("community-modern", self.config, apply_now=False))
        self.assertEqual(self.settings["ui_style"], "sidebar")
        self.assertTrue(is_modern_theme(self.config))
        self.config.set_app_settings.side_effect = lambda data: False
        self.assertFalse(ui.set_theme("style-classic", self.config, apply_now=False))

    def test_transient_login_failure(self):
        w = self.modern()
        w.parser = Mock(cookies={"SESSDATA": "test"})
        w._on_user_info_updated({"success": True, "uname": "demo"})
        w._on_user_info_updated({"success": False, "error": "timeout"})
        self.assertTrue(w._logged_in)
        w._on_user_info_updated({"success": False, "login_expired": True})
        self.assertFalse(w._logged_in)

    def test_log_controls_use_shared_paths(self):
        window = self.modern()
        dialog = ModernSettingsDialog(self.config, parent=window)
        self.addCleanup(dialog.deleteLater)
        with patch("logger_config.get_log_dir", return_value=str(Path.cwd())), \
                patch("ui_modern.dialogs.settings_dialog.open_path_in_explorer") as reveal:
            dialog._open_logs_dir()
            reveal.assert_called_once_with(str(Path.cwd()))
        with patch.object(ui, "_export_support_logs") as export:
            dialog._export_logs(None)
            export.assert_called_once_with(window, button=None)
