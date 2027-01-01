import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import time
from unittest import TestCase
from unittest.mock import Mock, patch

import _pathsetup  # noqa: F401
from core.downloader import DownloadManager
from core.task_manager import TaskManager


class DownloadTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.parser = Mock()
        settings = {"max_retry": 0, "batch_download_first": True}
        self.parser.config.get_app_setting.side_effect = lambda k, d=None: settings.get(k, d)
        with patch.object(TaskManager, "_load_tasks", return_value=[]), patch.object(DownloadManager, "_schedule_tasks"):
            self.tm = TaskManager()
            self.tm.tasks_file = str(self.root / "tasks.json")
            self.dm = DownloadManager(self.parser, self.tm, config=self.parser.config)
        self.addCleanup(self.tm.save_tasks)
        self.params = dict(
            task_id="t", url="test", video_info=dict(title="fixture", bvid="BVexample", type="video"),
            episodes=[dict(page=1, title="first", cid=101)], qn=80, save_path=tmp.name,
        )

    def finish(self):
        deadline = time.monotonic() + 5
        while self.dm.active_tasks and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertFalse(self.dm.active_tasks)
        return self.tm.get_task("t")

    def test_shared_http_limit_releases_on_error_and_accepts_cancellation(self):
        self.dm.set_max_threads(1)
        with self.assertRaisesRegex(RuntimeError, "broken"):
            with self.dm._http_slot(lambda: True):
                with self.assertRaisesRegex(Exception, "已取消"):
                    with self.dm._http_slot(lambda: False):
                        self.fail("cancelled transfer acquired a slot")
                raise RuntimeError("broken")
        self.assertEqual(self.dm._http_in_use, 0)

    def test_dedup_uses_pages_and_content(self):
        for page, mode in [(1, 0), (2, 0), (2, 1), (2, 1)]:
            self.dm.start_download(dict(self.params, episodes=[dict(page=page)], download_content_type=mode))
        self.assertEqual(len(self.dm.task_queue), 3)

    def test_network_retry_is_bounded(self):
        self.dm._get_media_urls = Mock(side_effect=Exception("Read timed out"))
        with self.assertRaisesRegex(Exception, "Read timed out"):
            self.dm._get_media_urls_with_retry("BVexample", dict(page=1))
        self.dm._get_media_urls.assert_called_once()

    def test_deferred_merge(self):
        self.params["episodes"].append(dict(page=2, title="second", cid=102))
        self.dm._get_media_urls_with_retry = lambda bv, ep: (f"v{ep['cid']}", f"a{ep['cid']}", None)

        def download(url, progress_callback, **kwargs):
            path = self.root / url
            path.write_bytes(url.encode())
            progress_callback(100, len(url))
            return str(path)

        def merge(video, audio, output, kid, progress_callback, **kwargs):
            progress_callback(50)
            Path(output).write_bytes(Path(video).read_bytes() + Path(audio).read_bytes())
            return True, ""

        self.parser.download_file.side_effect = download
        self.parser.merge_media.side_effect = merge
        self.dm._execute_task(self.params)
        task = self.finish()
        self.assertEqual(task["status"], "completed")
        self.assertEqual(task["completed_episodes"], 2)
        self.assertEqual(self.parser.download_file.call_count, 4)
        self.assertEqual(self.parser.merge_media.call_count, 2)
        self.assertEqual({p.read_bytes() for p in self.root.glob("*.mp4")}, {b"v101a101", b"v102a102"})
        self.assertEqual(json.loads(Path(self.tm.tasks_file).read_text("utf-8"))[0]["progress"], 100)

    def test_pause_and_resume_skips_finished_episode(self):
        paused = Event()
        started = Event()
        self.params["episodes"].append(dict(page=2, title="second", cid=102))

        def run(tid, idx, ep):
            if idx == 0:
                self.dm.active_tasks[tid]["downloaded_episodes"].append(ep)
                started.set()
                return True, "已完成"
            if not paused.is_set():
                paused.wait(3)
                return False, "TASK_PAUSED"
            return True, "已完成"

        self.dm._download_episode = Mock(side_effect=run)
        self.dm._execute_task(self.params)
        self.assertTrue(started.wait(2))
        self.dm.pause_task("t")
        paused.set()
        for future in self.dm.paused_tasks["t"]["futures"]:
            if not future.cancelled():
                future.result(timeout=3)
        self.assertEqual(self.tm.get_task("t")["status"], "paused")
        self.dm.resume_task("t")
        task = self.finish()
        self.assertEqual(task["completed_episodes"], 2)
        self.assertEqual(task["status"], "completed")
        self.assertEqual(self.dm._download_episode.call_args.args[1], 1)

    def test_attachments(self):
        self.parser.get_danmaku.return_value = {"data": {"danmaku": [{"content": "hello"}]}, "error": ""}
        self.parser.convert_danmaku_format.return_value = "<i>hello</i>"
        self.parser.session.get.return_value.status_code = 200
        sub = {"lan": "zh", "subtitle_url": "//example.invalid/sub"}
        self.parser.session.get.return_value.json.return_value = {"data": {"subtitle": {"subtitles": [sub]}}}
        cover = Mock(content=b"fake image")
        subtitle = Mock()
        subtitle.json.return_value = {"body": [{"from": 1, "to": 2.5, "content": "hello"}]}
        self.params["video_info"]["pic"] = "https://example.invalid/test.jpg"
        with patch("requests.get", side_effect=[cover, subtitle]):
            self.dm._execute_task(dict(self.params, download_content_type=3, download_danmaku=True,
                                       download_cover=True, download_subtitle=True))
            task = self.finish()
        self.assertEqual(task["status"], "completed")
        self.assertEqual(next(self.root.glob("*.jpg")).read_bytes(), b"fake image")
        self.assertIn("hello", next(self.root.glob("*.xml")).read_text("utf-8"))
        self.assertIn("00:00:02,500", next(self.root.glob("*.srt")).read_text("utf-8"))
        self.parser.download_file.assert_not_called()

    def test_missing_attachment_does_not_report_success(self):
        self.dm._execute_task(dict(self.params, download_content_type=3, download_cover=True))
        task = self.finish()
        self.assertEqual(task["status"], "failed")
        self.assertLess(task["progress"], 100)
        self.assertEqual(task["downloaded_episodes"], [])
