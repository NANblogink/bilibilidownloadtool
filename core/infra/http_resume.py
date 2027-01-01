"""HTTP 文件传输。每个任务的每集、每种流独占一个断点，生命周期限于当前任务。"""
import logging
import os
import re
import shutil
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import requests

logger = logging.getLogger(__name__)
MiB = 1024 * 1024


class _RangeIgnored(Exception):
    pass


def _check_running(running):
    if running is not None and not running():
        raise Exception("下载已取消")


def _validator(headers):
    tag = headers.get("ETag", "")
    if tag.startswith('"'):
        return tag
    return headers.get("Last-Modified") or ""


def _range(response):
    match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)",
                         response.headers.get("Content-Range", "").strip(), re.I)
    if not match:
        raise ValueError("下载响应缺少有效的 Content-Range")
    start, end, total = map(int, match.groups())
    length = response.headers.get("Content-Length")
    if not start <= end < total or (length is not None and int(length) != end - start + 1):
        raise ValueError("下载响应的字节范围与文件长度不符")
    return start, end, total


class HttpTransfer:
    def __init__(self, request_slot=None):
        self._request_slot = request_slot
        self._lock = threading.Lock()
        self._closed = threading.Event()
        self._directory = None
        self._identity = None

    @contextmanager
    def _slot(self, running):
        if self._request_slot is None:
            yield
        else:
            with self._request_slot(running):
                yield

    def _clear(self):
        if self._directory is not None:
            try:
                self._directory.cleanup()
            except OSError as exc:
                logger.warning("清理下载断点失败：%s", exc)
            self._directory = None
        self._identity = None

    def close(self):
        # 取消操作在 UI 线程执行，不能等待仍在读取网络的工作线程。
        self._closed.set()
        if self._lock.acquire(blocking=False):
            try:
                self._clear()
            finally:
                self._lock.release()

    @contextmanager
    def _exclusive(self):
        with self._lock:
            try:
                if self._closed.is_set():
                    raise Exception("下载已取消")
                yield
            finally:
                if self._closed.is_set():
                    self._clear()

    def download(self, url, destination, headers, cookies, callback, running,
                 max_threads=4, retries=3):
        with self._exclusive():
            active = running

            def running():
                return not self._closed.is_set() and (active is None or active())

            _check_running(running)
            headers = {**headers, "Accept-Encoding": "identity"}
            with requests.Session() as session:
                session.trust_env = False
                session.cookies.update(cookies)
                # 首次单线程请求直接读取正文，恢复已有断点时仍要核验资源。
                max_threads = max(1, min(16, max_threads))
                if max_threads == 1 and self._identity is None:
                    total, validator, supports_range = 0, "", False
                else:
                    with self._slot(running):
                        total, validator, supports_range = self._probe(session, url, headers)
                _check_running(running)
                # 签名链接刷新后，仅在资源路径、验证器和总长度都匹配时复用。
                identity = (urlsplit(url).path if validator.startswith('"') else url,
                            validator, total)
                if self._identity != identity:
                    self._clear()
                if self._directory is None:
                    self._directory = tempfile.TemporaryDirectory(
                        dir=os.path.dirname(destination), prefix="http_parts_")
                    self._identity = identity
                    self._count = 1
                    if supports_range and total >= 5 * MiB:
                        self._count = max_threads
                directory = Path(self._directory.name)
                chunked = supports_range and total >= 2 * MiB
                if not supports_range:
                    self._count = 1
                try:
                    self._fetch(session, url, headers, directory, total, validator,
                                chunked, callback, running, retries)
                except _RangeIgnored:
                    # 服务器忽略 Range 或 If-Range 失效。绝不能把 200 的全量内容追加到旧文件。
                    logger.warning("服务器不再支持当前断点，重新请求完整文件")
                    self._clear()
                    self._directory = tempfile.TemporaryDirectory(
                        dir=os.path.dirname(destination), prefix="http_parts_")
                    self._count = 1
                    chunked = False
                    directory = Path(self._directory.name)
                    self._fetch(session, url, headers, directory, total, validator,
                                False, callback, running, retries)
                _check_running(running)
                if self._count == 1:
                    os.replace(directory / "0", destination)
                else:
                    with open(destination, "wb") as output:
                        for index in range(self._count):
                            _check_running(running)
                            with (directory / str(index)).open("rb") as part:
                                shutil.copyfileobj(part, output, 4 * MiB)
                size = os.path.getsize(destination)
                if not size or (total and size != total):
                    raise ValueError(f"文件大小不完整：{size}/{total}")
                self._clear()
                if callback:
                    callback(100, size)
                return chunked

    def _probe(self, session, url, headers):
        try:
            with session.get(url, headers={**headers, "Range": "bytes=0-0"},
                             timeout=(10, 15), stream=True) as response:
                response.raise_for_status()
                if response.status_code == 206:
                    start, end, total = _range(response)
                    if start == end == 0:
                        return total, _validator(response.headers), True
                elif response.status_code == 200:
                    return int(response.headers.get("Content-Length", 0)), _validator(response.headers), False
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code in (401, 403):
                raise
        except (requests.RequestException, ValueError):
            pass
        if self._identity is not None:
            # 探针网络错误不能导致已下载的数据丢失，交由上层重试。
            raise requests.ConnectionError("断点校验请求失败，已保留进度")
        return 0, "", False

    def _fetch(self, session, url, headers, directory, total, validator,
               chunked, callback, running, retries):
        count = self._count
        bounds = [total * i // count for i in range(count + 1)]
        parts = [directory / str(i) for i in range(count)]
        sizes = [p.stat().st_size if p.exists() else 0 for p in parts]
        progress_lock = threading.Lock()
        last = -1

        def report(index, size):
            nonlocal last
            with progress_lock:
                sizes[index] = size
                received = sum(sizes)
                pct = min(99.9, round(received * 100 / total, 1)) if total else 0
                if not callback or pct == last:
                    return
                last = pct
                if chunked:
                    values = [n * 100 // (bounds[i + 1] - bounds[i])
                              for i, n in enumerate(sizes)]
                    try:
                        callback(pct, received, values)
                        return
                    except TypeError:
                        pass
                callback(pct, received)

        def read(client, index, use_range, attempts):
            nonlocal total, validator
            path = parts[index]
            start, stop = bounds[index:index + 2]
            for attempt in range(attempts):
                _check_running(running)
                offset = path.stat().st_size if path.exists() else 0
                if total and offset == stop - start:
                    return
                request_headers = headers.copy()
                if use_range or offset:
                    end = str(stop - 1) if use_range else ""
                    request_headers["Range"] = f"bytes={start + offset}-{end}"
                    if validator:
                        request_headers["If-Range"] = validator
                try:
                    with self._slot(running), client.get(url, headers=request_headers, stream=True,
                                    timeout=(15, 60)) as response:
                        _check_running(running)
                        response.raise_for_status()
                        if response.status_code == 206:
                            a, b, length = _range(response)
                            if a != start + offset or (total and (length != total or b >= stop)):
                                raise ValueError("断点续传响应范围与请求不符")
                            expected = (stop if total else length) - start
                            limit = b + 1 - start
                        elif response.status_code == 200:
                            if use_range:
                                raise _RangeIgnored()
                            offset = 0
                            length = int(response.headers.get("Content-Length", 0))
                            if total and length and length != total:
                                raise ValueError("文件大小已变化，需要重新校验")
                            expected = limit = length or total
                        else:
                            raise ValueError(f"下载响应异常：{response.status_code}")
                        if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                            raise ValueError("无法按字节续传压缩响应")
                        current = _validator(response.headers)
                        if validator and current and current != validator:
                            raise ValueError("下载资源已变化，需要重新校验")
                        if count == 1 and not total:
                            total, validator = length, current
                            stop = total
                            self._identity = (urlsplit(url).path if validator.startswith('"') else url,
                                              validator, total)
                        if offset:
                            logger.info("分片%d从第%d字节继续下载", index, start + offset)
                            report(index, offset)
                        with path.open("ab" if offset else "wb") as output:
                            for data in response.iter_content(chunk_size=256 * 1024):
                                _check_running(running)
                                if not data:
                                    continue
                                if limit and offset + len(data) > limit:
                                    raise ValueError("下载数据超过声明的字节范围")
                                output.write(data)
                                offset += len(data)
                                report(index, offset)
                        if not offset or (expected and offset != expected):
                            raise requests.exceptions.ChunkedEncodingError(
                                f"分片{index}不完整：{offset}/{expected}")
                        return
                except (requests.ConnectionError, requests.Timeout,
                        requests.exceptions.ChunkedEncodingError) as exc:
                    _check_running(running)
                    if attempt + 1 >= attempts:
                        raise
                    wait = min(16, 0.5 * 2 ** min(attempt, 5))
                    logger.warning("分片%d连接中断，保留%d字节，%.1f秒后重试：%s",
                                   index, offset, wait, type(exc).__name__)
                    for _ in range(int(wait * 2)):
                        _check_running(running)
                        time.sleep(0.5)

        def worker(index):
            with requests.Session() as client:
                client.trust_env = False
                client.cookies.update(session.cookies)
                read(client, index, True, 5)

        if chunked:
            try:
                with ThreadPoolExecutor(max_workers=count) as executor:
                    list(executor.map(worker, range(count)))
                return
            except (requests.ConnectionError, requests.Timeout,
                    requests.exceptions.ChunkedEncodingError):
                _check_running(running)
                logger.warning("分片重试耗尽，转为顺序续传，已保留%d字节", sum(sizes))
        attempts = retries if chunked else 1 + retries
        for index in range(count):
            read(session, index, count > 1, max(1, attempts))
