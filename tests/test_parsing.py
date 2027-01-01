import logging
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

import _pathsetup  # noqa: F401
from bilibili_parser import BilibiliParser
from core import cli
from core.parse_request import start_parse
from downloader import DownloadManager, EpisodeDownloadThread
from video_parser import VideoParser


BV = "BV13s2wzoER8"


def setUpModule():
    old_level = logging.root.manager.disable
    unittest.addModuleCleanup(logging.disable, old_level)
    logging.disable(logging.CRITICAL)


class LinkTests(unittest.TestCase):
    def setUp(self):
        self.parse = VideoParser().parse_media_url

    @patch("video_parser.requests.get", side_effect=AssertionError("unexpected network request"))
    def test_local_inputs(self, get):
        for link, kind, mid in [
            ("bv13s2wzoER8", "video", BV),
            ("BV1av1234567", "video", "BV1av1234567"),
            (f"【分享】https://m.bilibili.com/video/{BV}?from=av234。", "video", BV),
            ("av123", "av", "123"), ("ss123", "bangumi", "123"),
            ("EP23", "bangumi", "ep23"), ("au123", "audio", "123"),
            ("https://www.bilibili.com/cheese/play/ep33", "cheese", "ep33"),
            ("https://www.bilibili.com/bangumi/play/ss23?from=ep2", "bangumi", "23"),
            ("live.bilibili.com/blanc/42", "live", "42"),
            ("space.bilibili.com/42/lists/2?type=series", "space_list", "42:2:series"),
        ]:
            with self.subTest(link=link):
                r = self.parse(link)
                self.assertEqual((r["type"], r["id"]), (kind, mid))
        get.assert_not_called()

    def test_keyword_decoded_once(self):
        r = self.parse("https://space.bilibili.com/42/search?keyword=a%252Bb")
        self.assertEqual(r["keyword"], "a%2Bb")

    @patch("video_parser.requests.get")
    def test_short_share(self, get):
        redirect = get.return_value.__enter__.return_value
        redirect.is_redirect = True
        redirect.headers = {"Location": f"https://www.bilibili.com/video/{BV}?p=2"}
        result = self.parse("【标题】 https://b23.tv/av1234，复制链接")
        self.assertEqual((result["id"], result["page"]), (BV, 2))
        self.assertEqual(get.call_args.args[0], "https://b23.tv/av1234")
        redirect.headers = {"Location": "https://example.org/av123"}
        self.assertTrue(self.parse("b23.tv/demo")["error"])
        self.assertEqual(get.call_count, 2)

    @patch("video_parser.requests.get")
    def test_invalid_inputs(self, get):
        for value in ("", None, "av", "pass123", BV + "extra", BV + "?p=0", BV + "?p=x",
                      "https://example.org/av123", "https://example.org/"):
            with self.subTest(value=value):
                self.assertTrue(self.parse(value)["error"])
        get.assert_not_called()


def make_parser():
    parser = BilibiliParser.__new__(BilibiliParser)
    parser.video_parser = VideoParser()
    parser._wait_session_ready = Mock()
    parser.config = None
    parser._get_series_info = Mock(return_value=[])
    parser.get_user_info = Mock(return_value={"is_vip": False})
    parser._get_play_info = Mock(return_value={
        "success": True, "video_urls": {(80, 7): "video"}, "audio_url": "audio",
        "qualities": [(80, 7, "1080P")], "is_vip": False, "has_hevc": False,
    })
    info = {"title": "demo", "bvid": BV, "cid": 101, "pic": "cover",
            "pages": [{"page": i, "part": f"part{i}", "cid": 100+i, "duration": 10*i}
                      for i in range(1, 4)]}
    parser._get_video_main_info = Mock(return_value=info)
    parser._get_av_info = Mock(return_value=info)
    return parser


class ParseTests(unittest.TestCase):
    def setUp(self):
        self.p = make_parser()

    def gui(self, url, page=0, mode="auto", spec=""):
        emitter = Mock()
        edit = Mock()
        edit.text.return_value = spec
        window = SimpleNamespace(signal_emitter=emitter, parse_bar=SimpleNamespace(episode_range_edit=edit))
        thread = start_parse(window, self.p, url, False, page, mode)
        thread.join(3)
        self.assertFalse(thread.is_alive())
        emitter.parse_finished.emit.assert_called_once()
        return emitter.parse_finished.emit.call_args.args[0]

    def test_worker_and_page_priority(self):
        for url, page, mode, spec, expected in [
            (BV, 0, "auto", "", [1, 2, 3]),
            (BV + "?p=2", 0, "auto", "", [2]),
            (BV + "?p=2", 3, "auto", "", [3]),
            (BV + "?p=2", 0, "video_only", "", [1, 2, 3]),
            (BV + "?p=2", 0, "collection", "", [1, 2, 3]),
            (BV + "?p=2", 0, "page_only", "3", [2]),
            (BV, 0, "page_only", "", [1]),
            ("av123?p=2", 0, "auto", "1，3", [1, 3]),
            ("av123?p=2", 0, "auto", "", [2]),
            (BV, 0, "video_only", "3 - 2", [2, 3]),
        ]:
            with self.subTest(url=url, mode=mode, page=page, spec=spec):
                info = self.gui(url, page, mode, spec)
                self.assertTrue(info["success"], info.get("error"))
                self.assertEqual([e["page"] for e in info["episodes"]], expected)
                self.assertEqual(info["cid"], 100 + expected[0])
                self.assertEqual(self.p._get_play_info.call_args.args[2], info["cid"])
                self.assertEqual(info["total_duration"], 10 * sum(expected))
                self.assertEqual(info["pic"], "cover")

    def test_reject_invalid_selection_before_play(self):
        for page, spec in [(4, ""), (0, "4-7"), (0, "0"), (0, "1-999999"), (0, "-1"), (0, "x")]:
            self.assertFalse(self.gui(BV, page, spec=spec)["success"])
        self.p._get_play_info.assert_not_called()

    def test_ugc_member_and_range(self):
        self.p._get_video_main_info.return_value["ugc_season"] = {
            "sections": [{"episodes": [{"title": "other", "bvid": "other",
                "pages": [{"cid": 9, "duration": 10}, {"cid": 10, "duration": 12}]}]}]}
        self.assertEqual(self.gui(BV + "?p=2")["cid"], 102)
        info = self.gui(BV)
        self.assertEqual([ep["cid"] for ep in info["episodes"]], [9, 10])
        self.assertEqual(info["total_duration"], 22)
        selected = self.gui(BV, spec="2")
        self.assertEqual((selected["bvid"], selected["cid"]), ("other", 10))

    def test_series_selection_before_play(self):
        for kind in ("bangumi", "cheese"):
            series = {"success": True, "payment": {"price": 0}, "season_title": "series",
                      "episodes": [{"cid": i, "ep_id": i, "bvid": BV, "ep_index": f"第{i}集"}
                                   for i in (1, 2, 3)]}
            setattr(self.p, f"_get_{kind}_full_info", Mock(return_value=series))
            self.p._get_play_info.reset_mock()
            info = self.p.parse_media(kind, "ep1", episode_page=3, parse_mode="page_only")
            self.assertTrue(info["success"], info.get("error"))
            self.assertEqual(info["cid"], 3)
            self.assertEqual(len(info["episodes"]), 1)
            self.p._get_play_info.assert_called_once()
            self.assertEqual(self.p._get_play_info.call_args.kwargs["ep_id"], 3)
            self.assertEqual(len(series["episodes"]), 3)
            self.p._get_play_info.reset_mock()
            info = self.p.parse_media(kind, "ep1", episode_range="2-3")
            self.assertEqual([ep["cid"] for ep in info["episodes"]], [2, 3])
            self.assertEqual([c.args[2] for c in self.p._get_play_info.call_args_list], [2, 3])
            self.assertFalse(self.p.parse_media(kind, "ep1", episode_page=8)["success"])

    def test_redirect_preserves_options(self):
        self.p._get_video_main_info.return_value["redirect_url"] = "https://www.bilibili.com/bangumi/play/ep90"
        self.p._get_bangumi_full_info = Mock(return_value={
            "success": True, "season_title": "series",
            "episodes": [{"cid": i, "bvid": BV, "ep_id": 90+i} for i in (1, 2)]})
        info = self.gui(BV, page=2, mode="page_only")
        self.assertEqual(info["cid"], 2)
        self.assertEqual(len(info["episodes"]), 1)

    def test_metadata_error_and_cancellation(self):
        self.p._get_video_main_info.side_effect = ValueError("视频不可用")
        self.assertEqual(self.gui(BV)["error"], "视频不可用")
        self.assertTrue(self.p.parse_media("video", BV, cancel_check=lambda: True)["cancelled"])
        self.p._get_play_info.assert_not_called()


class ServiceTests(unittest.TestCase):
    @patch("builtins.print")
    def test_cli_cover_and_danmaku(self, _print):
        parser = make_parser()
        parser.download_file = Mock()
        parser.get_danmaku = Mock(return_value={"data": {"danmaku": [{"content": "A & B"}]}, "error": ""})
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(cli, "get_save_path", return_value=tmp),
            patch.object(cli, "get_parser", return_value=parser),
            patch("builtins.input", side_effect=[BV + "?p=2", BV + "?p=2", "0", "1"]),
        ):
            cli.do_download_cover()
            self.assertEqual(parser.download_file.call_args.args[0], "cover")
            cli.do_download_danmaku()
            parser.get_danmaku.assert_called_once_with(102, aid=None)
            xml = next(Path(tmp).glob("*.xml"))
            self.assertIn("A &amp; B", xml.read_text(encoding="utf-8"))

    def test_quality_selection(self):
        urls = {(80, 7): "1080p", (64, 12): "720p"}
        for engine in (DownloadManager, EpisodeDownloadThread):
            self.assertEqual(engine._find_video_url(None, urls, "64"), ("720p", 12))
            self.assertEqual(engine._find_video_url(None, urls, 120), ("1080p", 7))
        ep = {"cid": 42}
        worker = EpisodeDownloadThread(0, ep, {"type": "video"}, 80, ".", make_parser())
        self.assertEqual(worker._get_media_urls(BV, ep)[:2], ("video", "audio"))

    def test_cache_and_logout(self):
        p = make_parser()
        p._api_cache_lock = threading.Lock()
        p._api_cache = {}
        p._enforce_request_interval = Mock()
        p.session = MagicMock()
        p.session.headers = {"Cookie": "test", "X-CSRF-Token": "dummy"}
        p.session.get.return_value = Mock(status_code=200, text='{"code":0,"data":{}}', cookies={})
        self.assertTrue(p._api_request("https://example.org", max_retries=0, use_cache=False)[0])
        self.assertFalse(p._api_cache)
        self.assertTrue(p._api_request("https://example.org")[0])
        self.assertTrue(p._api_cache)
        with tempfile.TemporaryDirectory() as tmp:
            p.cookie_path = str(Path(tmp) / "cookie.txt")
            for path in (p.cookie_path, p._browser_env_path()):
                Path(path).write_text("dummy")
            p.logout()
            self.assertEqual(list(Path(tmp).iterdir()), [])
        self.assertFalse(p._api_cache)
        self.assertNotIn("Cookie", p.session.headers)
        self.assertNotIn("X-CSRF-Token", p.session.headers)
        p.session.cookies.clear.assert_called_once()


if __name__ == "__main__":
    unittest.main()
