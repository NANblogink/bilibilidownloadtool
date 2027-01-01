import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import _pathsetup  # noqa: F401
import pyqt5_bootstrap
from PyQt5.QtWidgets import QApplication
from audio_parser import AudioParser
from ui_modern.adapters.media_helpers import CoverLoader
from ui_modern.pages.audio_page import AudioPage
from ui_modern.pages.emoji_page import EmojiPage
from ui_modern.pages.live_page import LivePage
from ui_modern.pages.subtitle_page import SubtitlePage
from ui_modern.components.combo import ModernComboBox


class Extensions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        if sys.platform == "win32":
            pyqt5_bootstrap.ensure_qt_plugins()
        cls.app = QApplication.instance() or QApplication([])

    def wait_for(self, condition):
        end = time.monotonic() + 4
        while not condition() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.005)
        self.assertTrue(condition())

    def test_audio_formats(self):
        for raw in ("AU123", "au 123", "１２３", "分享 https://www.bilibili.com/audio/au123?from=2",
                    "audio/123", "?sid=123", "au\u200b123"):
            self.assertEqual(AudioParser.parse_auid(raw), "123")
        for raw in ("", "ma", "au", "au123abc", "BV123", "blah123"):
            self.assertFalse(AudioParser.parse_auid(raw))

    def test_chart_id_and_pasted_legacy_id(self):
        mid = "MA439558531180412871"
        page = AudioPage()
        page._parser = AudioParser()
        page._parser._get = Mock(side_effect=[
            dict(success=True, data={"list": {"2022": [{"ID": 38, "priod": 29}]}}),
            dict(success=True, data={"list": [dict(music_id=mid, music_title="Demo")]}),
        ])
        page.au_input.setText("au" + mid)
        page.query_btn.click()
        self.wait_for(lambda: not page.query_btn.is_loading())
        self.assertEqual(page._song_empty.title_label.text(), "Demo")
        self.assertEqual(page.au_input.text(), mid)
        self.assertIn(mid, page._song_empty.desc_label.text())
        page._on_rank_songs_ready([dict(music_id=mid, music_title="Test", singer="Name")])
        self.assertEqual(page.rank_table.item(0, 3).text(), mid)
        page._on_rank_double_click(0, 0)
        self.assertEqual(page._song_empty.title_label.text(), "Test")
        self.assertIn("Name", page._song_empty.desc_label.text())
        self.assertFalse(page.dl_btn.isEnabled())
        self.assertEqual(page._parser._get.call_count, 2)
        self.assertTrue(all("/toplist/" in c.args[0] for c in page._parser._get.call_args_list))

    def test_song_quality_and_stale_url(self):
        page = AudioPage()
        parser = page._parser = AudioParser()
        parser._get = Mock(return_value=dict(success=True, data=dict(id=42, title="Test")))
        page.au_input.setText("au42")
        page.query_btn.click()
        self.wait_for(lambda: page._current_song is not None)
        self.assertEqual(page.song_title.text(), "Test")
        parser._get.return_value = dict(success=True, data=dict(cdns=["fake"], type=0))
        page.quality_combo.setCurrentIndex(3)
        page.get_stream_btn.click()
        self.wait_for(lambda: page.dl_btn.isEnabled() and page.quality_combo.isEnabled())
        self.assertEqual(parser._get.call_args.args[1]["quality"], 0)
        parser._get.return_value = dict(success=False, error="unavailable")
        page.au_input.setText("au65")
        page.query_btn.click()
        self.wait_for(lambda: not page.query_btn.is_loading())
        self.assertFalse(page.stream_url_edit.text())
        self.assertFalse(page.dl_btn.isEnabled())
        self.assertIsNone(page._current_sid)

    def test_repeated_emoji_refresh_and_filter(self):
        page = EmojiPage(cover_loader=Mock())
        self.addCleanup(page.close)
        page.resize(1100, 750)
        page.show()
        page._parser = Mock()
        items = [dict(url=str(i), text=f"item{i}") for i in range(160)]
        packages = [dict(id=i, text=f"pkg{i}", emote=items) for i in range(1000)]
        page._parser.get_my_emojis.return_value = dict(success=True, data=packages)
        for _ in range(3):
            page.refresh_btn.click()
            self.wait_for(lambda: not page.refresh_btn.is_loading())
            self.assertEqual(page.pkg_list.count(), 1000)
            self.assertEqual(len(page._scroll.items), 160)
        grid = page._scroll
        self.assertGreater(grid._columns(), 1)
        grid._fetch_visible()
        self.assertLess(page._cover_loader.fetch.call_count, 160)
        page._cover_loader.fetch.reset_mock()
        bar = grid.verticalScrollBar()
        bar.setValue(bar.maximum())
        self.wait_for(lambda: page._cover_loader.fetch.called)
        self.assertIn(159, grid._visible())
        self.assertEqual(grid._index_at(grid._rect(159).center()), 159)
        self.assertLess(page._cover_loader.fetch.call_count, 160)
        page.btn_all.click()
        self.assertEqual(len(grid.selected), 160)
        page.pkg_search.setText("pkg991")
        self.assertEqual(page._current_pkg["id"], 991)
        page.emote_search.setText("item149")
        self.assertEqual(len(page._scroll.items), 1)
        with patch("emoji_tab.EmojiDownloadThread") as thread:
            page.dl_pkg_btn.click()
            self.assertEqual(len(thread.call_args.args[0]), 160)

    def test_emoji_details_and_stale_result(self):
        page = EmojiPage()
        page._parser = Mock()
        page._parser.get_package_detail.return_value = dict(success=True, data=[dict(id=7, emote=[dict(url="x")])])
        page._on_pkgs_loaded(0, [dict(id=7)])
        self.wait_for(lambda: len(page._scroll.items) == 1)
        page._on_subtab_changed(2)
        page._on_pkgs_loaded(0, [dict(id=8)])
        self.assertIsNone(page._current_pkg)
        self.assertEqual(page.refresh_btn.text(), "查询")

    def test_bounded_thumbnails(self):
        loader = CoverLoader()
        loader._start_fetch = Mock()
        for i in range(30):
            loader.fetch(str(i), Mock())
        loader.fetch("0", Mock())
        self.assertEqual(loader._start_fetch.call_count, 6)
        for i in range(30):
            loader._on_image_ready(str(i), None)
        self.assertEqual(loader._start_fetch.call_count, 30)
        self.assertFalse(loader._inflight)

    def test_cancel_offscreen_thumbnail(self):
        loader = CoverLoader()
        loader._start_fetch = Mock()
        for i in range(6):
            loader.fetch(str(i), Mock())
        callback = Mock()
        loader.fetch("//example.invalid/old", callback)
        loader.cancel("//example.invalid/old", callback)
        loader.fetch("new", Mock())
        loader._on_image_ready("0", None)
        loader._start_fetch.assert_called_with("new", None)
        self.assertNotIn("https://example.invalid/old", loader._inflight)
        callback.assert_not_called()

    def test_failed_image_leaves_no_partial_file(self):
        from emoji_tab import EmojiDownloadThread
        with tempfile.TemporaryDirectory() as folder, patch("emoji_tab.requests.Session") as session:
            get = session.return_value.__enter__.return_value.get
            get.return_value.__enter__.return_value.iter_content.side_effect = OSError("offline")
            thread = EmojiDownloadThread([], folder)
            ok, _ = thread._download_one("test", str(Path(folder) / "test.png"))
            self.assertFalse(ok)
            self.assertFalse(list(Path(folder).iterdir()))

    def test_live_responses(self):
        page = LivePage()
        parser = page._parser = Mock()
        parser.get_live_stream_url.return_value = dict(success=True, data=dict(
            stream_urls=[dict(qn=400, url="low"), dict(qn=10000, url="best")]))
        self.assertEqual(page._resolve_stream("1", 10000)["url"], "best")
        parser.get_replay_list.return_value = dict(success=True, data=dict(replay_list=[dict(title="Demo")]))
        page._fetch_replays()
        self.wait_for(lambda: not page.replay_fetch_btn.is_loading())
        self.assertEqual(page.replay_table.item(0, 0).text(), "Demo")

    def test_subtitle_only_selected_language(self):
        page = SubtitlePage()
        subs = [dict(lan="zh"), dict(lan="en")]
        with patch.object(page, "_preview_row"), patch("subtitle_tab.SubtitleDownloadThread") as thread:
            page._on_list_ready(dict(pages=[dict(page=1, subtitles=subs)]))
            page.page_table.cellWidget(0, 3).findChild(ModernComboBox).setCurrentIndex(1)
            page._download_selected()
            self.assertEqual(thread.call_args.args[0][0]["subtitles"], [subs[1]])
            self.assertEqual(len(subs), 2)
