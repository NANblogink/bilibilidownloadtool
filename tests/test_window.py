import os
import sys
import time
import unittest
from unittest.mock import Mock, patch

import _pathsetup  # noqa: F401
import pyqt5_bootstrap
from PyQt5.QtWidgets import QApplication
from core.parse_request import start_parse
from ui_modern import ModernMainWindow
from test_parsing import BV, make_parser


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        if sys.platform == "win32":
            pyqt5_bootstrap.ensure_qt_plugins()
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        config = Mock()
        config.get_app_setting.side_effect = lambda k, d=None: False if k in (
            "show_recording_tray", "modern_animations") else d
        for method in ("_post_init", "_init_system_tray", "_fetch_danmaku_async"):
            mock = patch.object(ModernMainWindow, method)
            mock.start()
            self.addCleanup(mock.stop)
        w = self.w = ModernMainWindow(config)
        self.addCleanup(w.cleanup_for_switch)
        w.cover_loader.fetch = Mock()
        w.parser = make_parser()
        w.signal_emitter.parse_start.connect(lambda *args: start_parse(w, w.parser, *args))

    def wait_for(self, predicate):
        deadline = time.monotonic() + 3
        while not predicate() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.005)
        self.assertTrue(predicate())

    def parse(self, url):
        self.w.parse_bar.set_url(url)
        self.w.parse_bar.parse_btn.click()
        self.wait_for(lambda: not self.w._parsing)

    def test_parse_then_error(self):
        w = self.w
        self.parse(BV)
        self.assertEqual([ep["cid"] for ep in w.video_page.selected_episodes()], [101])
        self.assertEqual(w.video_page.selected_qn(), 80)
        w.parse_bar.episode_range_edit.setText("2")
        self.parse(BV)
        self.assertEqual(w.current_video_info["cid"], 102)
        w.parse_bar.episode_range_edit.clear()
        self.parse(BV + "?p=99")
        self.assertIsNone(w.current_video_info)
        self.assertFalse(w.video_page.selected_episodes())
        self.assertFalse(w.all_in_one_page.get_download_config()["episodes"])
        self.assertFalse(w.download_btn.isEnabled())

    def test_parse_button_checks_only_linked_video_in_22_item_collection(self):
        w = self.w
        w._submit_download = Mock()
        target = "BV16xkkzCEjK"
        entries = [dict(page=i, bvid=f"other{i}", cid=i, title=f"part{i}") for i in range(1, 23)]
        entries[20].update(bvid=target, cid=44127881335)
        w.parser._get_video_main_info.return_value.update(bvid=target, cid=44127881335, pages=[])
        w.parser._get_collection_info = Mock(return_value=entries)
        self.parse(f"https://www.bilibili.com/video/{target}/?share_source=web_copy")
        self.assertEqual(w.video_page.sel_count_pill.text(), "已选 1 / 22")
        self.assertEqual([c.index for c in w.video_page._ep_cards if c.check.isChecked()], [20])
        self.assertEqual(w.all_in_one_page._checked_indices, {20})
        w._submit_download.assert_not_called()

    def test_selection_beyond_inline_limit(self):
        w = self.w
        episodes = [{"page": i, "cid": i, "title": str(i)} for i in range(1, 155)]
        w.current_video_info = {"success": True, "episodes": episodes}
        w.video_page.set_video_info(w.current_video_info)
        self.assertEqual(w.video_page.selected_episodes(), episodes[:1])
        w.video_page.set_all_episodes_checked(True)
        self.assertEqual(w.video_page.selected_episodes(), episodes)
        w.video_page.sync_selected_episodes(episodes[-1:])
        self.assertEqual(w.video_page.selected_episodes(), episodes[-1:])
        w.video_page.set_all_episodes_checked(False)
        w._submit_download = Mock()
        w.on_download()
        w._submit_download.assert_not_called()

    def test_emoji_response(self):
        page = self.w.emoji_page
        parser = Mock()
        package = {"id": 42, "text": "demo", "emote": []}
        parser.get_all_emojis.return_value = {"success": True, "data": {"all_packages": [package]}}
        page._get_parser = Mock(return_value=parser)
        page._on_subtab_changed(1)
        page._load_current_tab()
        self.wait_for(lambda: page.pkg_list.count() == 1)
        self.assertEqual(page._current_pkg, package)

    def test_live_and_audio_routing(self):
        w = self.w
        w.live_page._query_room = Mock()
        w.audio_page._query_song = Mock()
        self.parse("https://live.bilibili.com/123")
        self.assertEqual(w.live_page.room_input.text(), "123")
        w.live_page._query_room.assert_called_once()
        self.parse("au123")
        self.assertEqual(w.audio_page.au_input.text(), "au123")
        w.audio_page._query_song.assert_called_once()
        w.parser._get_play_info.assert_not_called()

    def test_batch_continue_and_switch(self):
        w = self.w
        w._start_parse([BV + "?p=99", BV + "?p=2", BV + "?p=3"])
        self.wait_for(lambda: not w._parsing)
        combo = w.parse_bar.results_combo
        self.assertEqual(combo.count(), 3)
        self.assertEqual(w.current_video_info["cid"], 102)
        combo.setCurrentIndex(2)
        self.assertEqual(w.current_video_info["cid"], 103)
        self.assertEqual(w.parse_bar.url(), BV + "?p=3")
        combo.setCurrentIndex(0)
        self.assertIsNone(w.current_video_info)
        self.parse(BV)
        self.assertEqual(combo.count(), 0)
        self.assertTrue(w.current_video_info["success"])

    def test_responsive_pages_and_windows(self):
        w = self.w
        w._refresh_history = Mock()
        w.show()
        self.addCleanup(w.hide)
        self.parse(BV)
        w.action_bar.set_background_task_count(1)
        w.action_bar.set_progress(30, "进度" * 120)
        for width, height in ((1280, 800), (800, 550), (660, 440), (1200, 750)):
            w.resize(width, height)
            for page in w._page_order:
                w.switch_page(page, animate=False)
                self.app.processEvents()
                self.assertEqual(w.active_page_key(), page)
                self.assertGreater(w.page_stack.currentWidget().viewport().height(), 0)
                if page == "video":
                    self.assertTrue(w.download_btn.isVisible())
                    self.assertGreater(w.parse_bar.url_edit.width(), 50)
            self.assertEqual((w.width(), w.height()), (width, height))
        from ui_modern.dialogs.settings_dialog import ModernSettingsDialog
        settings = ModernSettingsDialog(w.config, parent=w)
        settings.show()
        self.addCleanup(settings.hide)
        for i in range(len(settings._cat_btns)):
            settings._select_category(i, animate=False)
            self.app.processEvents()
            self.assertEqual(settings._stack.currentIndex(), i)
        self.assertLessEqual(settings.width(), settings.screen().availableGeometry().width())

    def test_open_task_manager_mid_transfer(self):
        from core.downloader import DownloadManager
        from core.task_manager import TaskManager
        w = self.w
        with patch.object(TaskManager, "_load_tasks", return_value=[]), patch.object(DownloadManager, "_schedule_tasks"):
            tm = w.task_manager = TaskManager()
            tm._write_tasks = Mock()
            dm = w.download_manager = DownloadManager(w.parser, tm)
        tm.add_task(dict(id="task", status="downloading", title="test"))
        self.addCleanup(tm.save_tasks)
        dm.active_tasks["task"] = dict(total_episodes=2, dual_streams={0, 1})
        dm._report_episode_progress("task", 0, 50, "视频下载中", "video")
        w.open_task_manager()
        win = w._task_win
        self.addCleanup(win.hide)
        self.app.processEvents()
        row = win._rows["task"]
        self.assertEqual(row.pct_lbl.text(), "23.0%")
        dm._report_episode_progress("task", 1, 25, "第2个视频", "video")
        self.assertEqual(row.pct_lbl.text(), "37.0%")
        dm._report_episode_progress("task", 0, 10, "音频下载中", "audio")
        self.assertEqual(row.pct_lbl.text(), "37.4%")
        self.assertIn("音频下载中", row.meta_lbl.text())
        dm._merge_progress("task", 0, 50)
        self.assertEqual(row.pct_lbl.text(), "61.2%")
        win.hide()
        dm._report_episode_progress("task", 0, 100, "完成")
        win.show()
        self.assertEqual(row.pct_lbl.text(), "64.0%")
        dm.pause_task("task")
        self.assertEqual(row._cur_status, "paused")
        dm.cancel_task("task")
        self.assertEqual(row._cur_status, "cancelled")

    def test_auto_selection_clipboard_paste_queue(self):
        from PyQt5.QtTest import QTest
        w = self.w
        w._submit_download = Mock()
        w.video_page.full_mode_check.setChecked(True)
        w.parse_bar.episode_range_edit.setText("3")
        clip = Mock()
        with patch.object(QApplication, "clipboard", return_value=clip):
            clip.text.return_value = "old"
            w._set_clipboard_detection(True)
            clip.text.return_value = f"分享 https://www.bilibili.com/video/{BV}?p=2"
            w._on_clipboard_changed()
            w.url_edit.textEdited.emit(clip.text())
            clip.text.return_value = f"https://www.bilibili.com/video/{BV}"
            w._on_clipboard_changed()
            w._set_clipboard_detection(False)
        self.wait_for(lambda: w.current_video_info is not None and not w._parsing)
        QTest.qWait(280)
        w._submit_download.assert_not_called()
        self.assertEqual(len(w.current_video_info["episodes"]), 3)
        self.assertEqual([ep["cid"] for ep in w.video_page.selected_episodes()], [101])
        self.assertEqual(w.all_in_one_page.get_download_config()["episodes"], w.video_page.selected_episodes())

    def test_collection_selects_matching_bv_not_first_row(self):
        w = self.w
        w._submit_download = Mock()
        w.parser._get_collection_info = Mock(return_value=[
            {"page": 1, "bvid": "BV1av1234567", "cid": 99, "title": "other"},
            {"page": 2, "bvid": BV, "cid": 101, "title": "part1"},
            {"page": 3, "bvid": BV, "cid": 102, "sub_page": 2, "title": "part2"},
        ])
        for suffix, cid in [("", 101), ("?p=2", 102)]:
            w._link_selection.offer(f"https://www.bilibili.com/video/{BV}{suffix}")
            self.wait_for(lambda: not w._link_selection.pending and not w._parsing)
            self.assertEqual(w.all_in_one_page.table.rowCount(), 3)
            self.assertEqual([ep["cid"] for ep in w.video_page.selected_episodes()], [cid])
            self.assertEqual(w.all_in_one_page.get_download_config()["episodes"], w.video_page.selected_episodes())
            w._submit_download.assert_not_called()

    def test_single_link_selected_without_download(self):
        w = self.w
        w._submit_download = Mock()
        w.parser._get_video_main_info.return_value["pages"] = [{"page": 1, "cid": 101}]
        w._link_selection.offer(f"https://www.bilibili.com/video/{BV}")
        self.wait_for(lambda: w.current_video_info is not None)
        self.assertEqual(len(w.video_page.selected_episodes()), 1)
        self.assertEqual(w.all_in_one_page.get_download_config()["episodes"], w.video_page.selected_episodes())
        w._submit_download.assert_not_called()

    def test_auto_selection_paste_without_monitor(self):
        w = self.w
        w._submit_download = Mock()
        url = f"https://www.bilibili.com/video/{BV}?p=3"
        w.url_edit.setText(url)
        self.assertFalse(w._link_selection.pending)
        with patch.object(QApplication, "clipboard") as clipboard:
            clipboard.return_value.text.return_value = url
            w.url_edit.textEdited.emit(url)
            w.url_edit.returnPressed.emit()
        self.wait_for(lambda: w.current_video_info is not None)
        self.assertEqual(len(w.video_page._ep_cards), 3)
        self.assertEqual([c.check.isChecked() for c in w.video_page._ep_cards], [False, False, True])
        self.assertEqual([ep["cid"] for ep in w.video_page.selected_episodes()], [103])
        self.assertEqual(w.all_in_one_page.get_download_config()["episodes"], w.video_page.selected_episodes())
        w._submit_download.assert_not_called()
        w.on_download()
        self.assertEqual([ep["cid"] for ep in w._submit_download.call_args.kwargs["episodes"]], [103])

    def test_editing_previously_copied_link_is_not_paste(self):
        w = self.w
        url = f"https://www.bilibili.com/video/{BV}"
        w.url_edit.setText(url)
        with patch.object(QApplication, "clipboard") as clipboard:
            clipboard.return_value.text.return_value = url
            w.url_edit.textEdited.emit(url + "?p=2")
        self.assertFalse(w._link_selection.pending)

    def test_auto_selection_filters_and_failure(self):
        w = self.w
        w._submit_download = Mock()
        for url in ("https://example.org/video/" + BV, "https://live.bilibili.com/123",
                    "https://www.bilibili.com/audio/au123", "https://space.bilibili.com/1"):
            self.assertFalse(w._link_selection.offer(url))
        self.assertTrue(w._link_selection.offer(f"https://www.bilibili.com/video/{BV}?p=99"))
        self.wait_for(lambda: not w._link_selection.pending and not w._parsing)
        w._submit_download.assert_not_called()
        w.config.get_app_setting.side_effect = lambda key, default=None: False
        self.assertFalse(w._link_selection.offer(f"https://www.bilibili.com/video/{BV}"))

    def test_classic_clipboard_only_selects_linked_part(self):
        from PyQt5.QtWidgets import QWidget, QComboBox, QLineEdit, QListWidget, QPushButton
        from ui import BilibiliDownloader, SignalEmitter
        from core.link_selection import LinkSelection

        class Classic(QWidget):
            _on_clipboard_changed = BilibiliDownloader._on_clipboard_changed
            _extract_bilibili_link = staticmethod(BilibiliDownloader._extract_bilibili_link)
            _is_bilibili_url = staticmethod(BilibiliDownloader._is_bilibili_url)
            _select_link_result = BilibiliDownloader._select_link_result
            _populate_all_in_one_tab = BilibiliDownloader._populate_all_in_one_tab
            set_selected_episodes = BilibiliDownloader.set_selected_episodes
            _sync_cards_from_episodes = BilibiliDownloader._sync_cards_from_episodes
            on_download = BilibiliDownloader.on_download
            _on_all_download_clicked = BilibiliDownloader._on_all_download_clicked

        w = Classic()
        w.config = self.w.config
        w.signal_emitter = SignalEmitter()
        w.parser = make_parser()
        w._clipboard = Mock()
        w._last_clipboard_url = ""
        w._clipboard.text.return_value = f"https://www.bilibili.com/video/{BV}?p=2"
        w.parse_btn = QPushButton(w)
        w.url_edit = QLineEdit(w)
        w.select_episode_btn = QPushButton(w)
        w.all_episode_list = QListWidget(w)
        w.all_qn_combo = QComboBox(w)
        w.path_edit = QLineEdit("demo", w)
        w.batch_windows = {}
        w.tab_widget = Mock()
        w.tab_widget.currentIndex.return_value = 0
        w.update_ui = Mock()
        w.clear_parse_video_info = Mock()
        w.show_notification = Mock()
        w._set_download_buttons_enabled = Mock()
        w.on_cancel_download = Mock()
        w.check_save_path_permission = Mock(return_value=(True, "demo"))
        w.download_manager = Mock()
        w._link_selection = LinkSelection(w)
        from PyQt5.QtCore import Qt
        w.on_download = Mock()
        w._on_clipboard_changed()
        self.wait_for(lambda: not w._link_selection.pending and not w._link_selection.active)
        self.assertEqual([ep["cid"] for ep in w.selected_episodes], [102])
        self.assertEqual(w.all_episode_list.count(), 3)
        self.assertEqual([i for i in range(3) if w.all_episode_list.item(i).checkState() == Qt.Checked], [1])
        w.on_download.assert_not_called()
        w.download_manager.start_download.assert_not_called()
