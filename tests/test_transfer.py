from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from unittest.mock import Mock, patch

import requests

import _pathsetup  # noqa: F401
from bilibili_parser import BilibiliParser


class Handler(BaseHTTPRequestHandler):
    payloads = {"/a": b"first", "/b": b"second", "/large": bytes(range(256)) * 22000}

    def log_message(self, *args):
        pass

    def do_GET(self):
        rng = self.headers.get("Range")
        self.server.ranges.append(rng)
        data = self.payloads[self.path]
        if rng:
            bounds = rng.split("=")[1].split("-")
            start, end = int(bounds[0]), int(bounds[1] or len(data)-1)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
            data = data[start:end+1]
        else:
            self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.path == "/interrupted" and not rng and self.server.drop_once:
            self.server.drop_once = False
            data = data[:262144]
            self.close_connection = True
        self.wfile.write(data)
        if self.path == "/interrupted_chunk" and rng and rng.startswith("bytes=0-") and self.server.drop_once:
            self.server.drop_once = False
            self.close_connection = True


class TransferTests(TestCase):
    @classmethod
    def setUpClass(cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.server = server
        cls.url = f"http://127.0.0.1:{server.server_port}"
        Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)

    def download(self, paths, threads=2, same_directory=False):
        self.server.ranges = []
        p = BilibiliParser.__new__(BilibiliParser)
        p.config = Mock()
        p.config.get_app_setting.return_value = threads
        p.session = requests.Session()
        self.addCleanup(p.session.close)
        with TemporaryDirectory() as tmp, patch("bilibili_parser.get_safe_temp_dir", return_value=tmp):
            dst = Path(tmp) / "output.bin"
            parts = [self.url + part for part in paths]
            progress = Mock()
            result = p.download_file(parts[0] if len(parts) == 1 else parts, tmp if same_directory else str(dst), progress, "cover")
            if same_directory:
                dst = Path(result)
                self.assertEqual(dst.parent, Path(tmp))
            self.assertEqual(result, str(dst))
            self.assertEqual(dst.read_bytes(), b"".join(Handler.payloads[path] for path in paths))
            self.assertEqual(progress.call_args.args[:2], (100, dst.stat().st_size))
            self.assertEqual(list(Path(tmp).iterdir()), [dst])
            return [call.args[0] for call in progress.call_args_list]

    def test_single(self):
        self.download(["/a"])

    def test_concurrent_ranges(self):
        self.download(["/large"])

    def test_multiple_segments(self):
        self.download(["/a", "/b"])

    def test_single_thread_stream_when_threads_1(self):
        progress = self.download(["/large"], threads=1, same_directory=True)
        self.assertEqual(self.server.ranges, [None])
        self.assertTrue(any(0 < p < 100 and p != int(p) for p in progress))
        self.assertEqual(progress, sorted(progress))

    def test_multithread_ranges_when_threads_4(self):
        progress = self.download(["/large"], threads=4, same_directory=True)
        self.assertEqual(self.server.ranges[0], "bytes=0-0")
        self.assertEqual(len(self.server.ranges), 5)
        self.assertTrue(all(r and r.startswith("bytes=") for r in self.server.ranges[1:]))
        self.assertTrue(any(0 < p < 100 and p != int(p) for p in progress))
        self.assertEqual(progress, sorted(progress))

    def test_resume_after_interrupted_stream(self):
        import time
        Handler.payloads["/interrupted"] = Handler.payloads["/large"]
        self.server.drop_once = True
        t0 = time.monotonic()
        self.download(["/interrupted"], threads=1)
        elapsed = time.monotonic() - t0
        self.assertEqual(self.server.ranges, [None, "bytes=262144-"])
        self.assertLess(elapsed, 3.0, "断流续传应在一秒内恢复，而不是指数退避卡几秒")
