import re
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.infra.http_resume import HttpTransfer, MiB


BLOCK = 256 * 1024
DATA = (bytes(range(251)) * 26000)[:6 * MiB + 123]


class Server(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        state = self.server.state
        data = state.data
        requested = self.headers.get("Range")
        probe = requested == "bytes=0-0"
        if not probe:
            state.calls.append(requested)
        if state.reject and not probe:
            self.send_error(state.reject)
            return
        if state.ignore and not probe:
            requested = None
        if requested:
            a, b = re.fullmatch(r"bytes=(\d+)-(\d*)", requested).groups()
            start, end = int(a), int(b) if b else len(data) - 1
            self.send_response(206)
            if state.bad_range and not probe:
                start += 1
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
        else:
            start, end = 0, len(data) - 1
            self.send_response(200)
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("ETag", state.tag)
        self.end_headers()
        if state.breaks and not probe and start < state.cutoff:
            state.breaks -= 1
            end = min(end, start + BLOCK - 1)
        try:
            self.wfile.write(data[start:end + 1])
        except OSError:
            pass


class ResumeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/test.bin"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def setUp(self):
        self.server.state = self
        self.calls = []
        self.data = DATA
        self.tag = '"v1"'
        self.ignore = self.bad_range = False
        self.breaks = self.reject = 0
        self.cutoff = len(DATA)
        self.stream = HttpTransfer()
        work = tempfile.TemporaryDirectory()
        self.dest = Path(work.name) / "out"
        self.addCleanup(work.cleanup)
        self.addCleanup(self.stream.close)
        delay = patch("core.infra.http_resume.time.sleep", return_value=None)
        delay.start()
        self.addCleanup(delay.stop)

    def fetch(self, threads=1, callback=None, suffix=""):
        self.stream.download(self.url + suffix, str(self.dest), {}, {},
                             callback, None, max_threads=threads)
        self.assertEqual(self.dest.read_bytes(), self.data)
        self.assertEqual(list(self.dest.parent.iterdir()), [self.dest])

    def pause(self):
        def pause_after_block(percent, size, *args):
            if size >= BLOCK:
                raise Exception("TASK_PAUSED")
        with self.assertRaisesRegex(Exception, "TASK_PAUSED"):
            self.fetch(callback=pause_after_block)
        self.assertFalse(self.dest.exists())

    def test_five_resets_then_sequential(self):
        # 2-5 MiB 走单分片 Range，仍可验证分片耗尽后切换为顺序续传。
        self.data = DATA[:4 * MiB]
        self.breaks = 5
        progress = []
        self.fetch(threads=4, callback=lambda p, n, *args: progress.append(n))
        self.assertEqual(self.calls[5], f"bytes={5 * BLOCK}-")
        self.assertEqual(progress, sorted(progress))
        self.assertEqual(progress[-1], len(self.data))

    def test_no_progress_loss_across_outer_retry(self):
        self.data = DATA[:4 * MiB]
        self.breaks = 8
        with self.assertRaises(requests.RequestException):
            self.fetch(threads=4)
        self.fetch(threads=4)
        self.assertTrue(self.calls[8].startswith(f"bytes={8 * BLOCK}-"))

    def test_multi_part_fills_only_gaps(self):
        self.breaks = 5
        self.cutoff = len(DATA) // 2
        self.fetch(threads=2)
        self.assertEqual(self.calls.count(f"bytes={self.cutoff}-{len(DATA)-1}"), 1)
        self.assertIn(f"bytes={5 * BLOCK}-{self.cutoff-1}", self.calls)

    def test_pause_and_resume_after_url_refresh(self):
        self.pause()
        self.fetch(suffix="?new=1")
        self.assertTrue(self.calls[-1].startswith(f"bytes={BLOCK}-"))

    def test_changed_entity_discards_old_bytes(self):
        self.pause()
        self.tag = '"v2"'
        self.data = DATA[::-1]
        self.fetch()
        self.assertTrue(self.calls[-1].startswith("bytes=0-"))

    def test_range_ignored_restarts_safely(self):
        self.pause()
        self.ignore = True
        self.fetch()
        self.assertIsNone(self.calls[-1])

    def test_bad_offset_never_appends(self):
        self.pause()
        self.bad_range = True
        with self.assertRaises(ValueError):
            self.fetch()
        self.bad_range = False
        self.fetch()
        self.assertTrue(self.calls[-1].startswith(f"bytes={BLOCK}-"))

    def test_416_is_not_completion(self):
        self.pause()
        self.reject = 416
        with self.assertRaises(requests.HTTPError):
            self.fetch()
        self.assertFalse(self.dest.exists())

    def test_regular_download_retries(self):
        self.data = DATA[:MiB]
        self.breaks = 1
        self.fetch()
        self.assertEqual(self.calls, [None, f"bytes={BLOCK}-"])

    def test_manager_pause_and_resume(self):
        import _pathsetup
        from types import SimpleNamespace
        from unittest.mock import Mock
        from PyQt5.QtCore import QMutex
        from downloader import DownloadManager
        import bilibili_parser

        parser = object.__new__(bilibili_parser.BilibiliParser)
        parser.session = SimpleNamespace(cookies={})
        parser.config = Mock()
        parser.config.get_app_setting.side_effect = lambda key, default: 1 if key == 'max_threads' else default
        task = dict(parser=parser, executor=Mock(), save_path=str(self.dest.parent),
                    transfers={}, is_paused=False, is_cancelled=False)
        manager = SimpleNamespace(
            parser_template=parser, active_tasks={1: task}, paused_tasks={}, config=None, _mutex=QMutex(),
            task_manager=None, episode_progress_updated=Mock(), global_progress_updated=Mock())
        task['total_episodes'] = 4
        manager._report_episode_progress = DownloadManager._report_episode_progress.__get__(manager)
        manager._http_condition = threading.Condition()
        manager._http_in_use = 0
        manager.max_threads = 1
        manager._http_slot = DownloadManager._http_slot.__get__(manager)
        manager._download_media = DownloadManager._download_media.__get__(manager)

        def run():
            return DownloadManager._download_media_with_retry(
                manager, 1, self.url, "video", "", 3)

        def stop(*args):
            if not task["is_paused"]:
                DownloadManager.pause_task(manager, 1)

        with patch.object(bilibili_parser, "get_safe_temp_dir", return_value=str(self.dest.parent)), \
                patch.object(bilibili_parser, "hide_file"):
            manager.episode_progress_updated.emit.side_effect = stop
            with self.assertRaisesRegex(Exception, "TASK_PAUSED"):
                run()
            self.assertIn((3, "video"), task["transfers"])
            manager.episode_progress_updated.emit.side_effect = None
            episodes = [dict(ep_index=i + 1) for i in range(4)]
            task.update(episodes=episodes, downloaded_episodes=episodes[:3])
            manager.max_threads = 1
            manager._monitor_tasks = Mock()
            manager._download_episode = lambda *args: run()
            DownloadManager.resume_task(manager, 1)
            self.addCleanup(task["executor"].shutdown)
            self.assertEqual(len(task["futures"]), 1)
            future = task["futures"][0]
            self.assertEqual(future.episode_index, 3)
            result = future.result(timeout=10)
            self.assertTrue(self.calls[-1].startswith(f"bytes={BLOCK}-"))
            self.assertEqual(Path(result).read_bytes(), DATA)
            self.assertFalse(list(self.dest.parent.glob("http_parts_*")))

    def test_cancel_during_read(self):
        def cancel(*args):
            self.stream.close()
        with self.assertRaisesRegex(Exception, "下载已取消"):
            self.fetch(callback=cancel)
        self.assertEqual(list(self.dest.parent.iterdir()), [])

    def test_cancel_discards_parts(self):
        self.pause()
        self.stream.close()
        self.assertEqual(list(self.dest.parent.iterdir()), [])

    def test_forbidden_is_not_retried(self):
        self.reject = 403
        with self.assertRaises(requests.HTTPError):
            self.fetch()
        self.assertEqual(len(self.calls), 1)


if __name__ == "__main__":
    unittest.main()
