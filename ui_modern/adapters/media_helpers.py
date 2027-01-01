# -*- coding: utf-8 -*-
import os
import re
import shutil
import threading
from collections import OrderedDict, deque

import requests
from PyQt5.QtCore import QObject, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QImage, QPainter, QPainterPath, QPixmap


def format_duration(seconds):
    try:
        s = max(0, int(float(seconds)))
    except Exception:
        return "--:--"
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{sec:02d}"
    return f"{m:02d}:{sec:02d}"


def format_bytes(size_bytes):
    try:
        n = float(size_bytes)
    except Exception:
        return "0 B"
    if n < 0:
        return "0 B"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(n)} B"
            return f"{n:.1f} {unit}"
        n /= 1024.0
    return "0 B"


def format_speed(bps):
    try:
        n = float(bps)
    except Exception:
        return "0 B/s"
    if n < 1024.0:
        return f"{int(n)} B/s"
    if n < 1024.0 * 1024.0:
        return f"{n / 1024.0:.1f} KB/s"
    return f"{n / (1024.0 * 1024.0):.2f} MB/s"


def format_episode_name(ep, index, video_info=None, total=None):
    is_bangumi = bool(video_info and (video_info.get("is_bangumi") or video_info.get("is_cheese")))
    if is_bangumi:
        ep_index = str(ep.get("ep_index") or "").strip()
        ep_title = ep.get("ep_title") or ep.get("title") or ep.get("name") or ""
        if ep_index:
            prefix = ep_index if "第" in ep_index else f"第{ep_index}集"
        else:
            prefix = f"第{index + 1}集"
        return f"{prefix} - {ep_title}" if ep_title else prefix
    page = ep.get("page", index + 1)
    title = ep.get("title") or ep.get("name") or ""
    if total is not None and int(total) <= 1:
        return title or (video_info or {}).get("title") or f"P{page}"
    return f"P{page} - {title}" if title else f"P{page}"


def make_rounded_pixmap(pixmap, width, height, radius=8, cover_crop=True):
    if pixmap is None or pixmap.isNull() or width <= 0 or height <= 0:
        return QPixmap()
    dpr = 2
    tw, th = width * dpr, height * dpr
    mode = Qt.KeepAspectRatioByExpanding if cover_crop else Qt.KeepAspectRatio
    scaled = pixmap.scaled(tw, th, mode, Qt.SmoothTransformation)
    out = QPixmap(tw, th)
    out.fill(Qt.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, tw, th), radius * dpr, radius * dpr)
    painter.setClipPath(path)
    sx = (tw - scaled.width()) // 2
    sy = (th - scaled.height()) // 2
    painter.drawPixmap(sx, sy, scaled)
    painter.end()
    out.setDevicePixelRatio(dpr)
    return out


class CoverLoader(QObject):
    """Shared async HTTP image fetcher with bounded LRU memory cache."""

    _loaded = pyqtSignal(str, object)

    def __init__(self, max_items=180, parent=None):
        super().__init__(parent)
        self._max_items = max_items
        self._cache = OrderedDict()
        self._callbacks = {}
        self._inflight = set()
        self._pending = deque()
        self._sessions = deque()
        self._active = 0
        self._loaded.connect(self._on_image_ready)

    def get_cached(self, url):
        if not url:
            return None
        pm = self._cache.get(url)
        if pm is not None:
            self._cache.move_to_end(url)
        return pm

    @staticmethod
    def _normalize_url(url):
        if url.startswith("//"):
            url = "https:" + url
        elif url.startswith("http://") and "hdslb.com" in url:
            url = "https://" + url[len("http://"):]
        return url

    def cancel(self, url, callback):
        callbacks = self._callbacks.get(self._normalize_url(url))
        if callbacks and callback in callbacks:
            callbacks.remove(callback)

    def fetch(self, url, callback, headers=None):
        if not url:
            return
        url = self._normalize_url(url)
        cached = self.get_cached(url)
        if cached is not None:
            try:
                callback(url, cached)
            except Exception:
                pass
            return
        self._callbacks.setdefault(url, []).append(callback)
        if url in self._inflight:
            return
        self._inflight.add(url)
        self._pending.append((url, headers))
        self._pump()

    def _pump(self):
        while self._pending and self._active < 6:
            url, headers = self._pending.popleft()
            if not self._callbacks.get(url):
                self._callbacks.pop(url, None)
                self._inflight.discard(url)
                continue
            self._active += 1
            self._start_fetch(url, headers)

    def _start_fetch(self, url, headers):
        req_headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36"
            ),
            "Referer": "https://www.bilibili.com/",
        }
        if headers:
            req_headers.update(headers)

        sess = self._sessions.pop() if self._sessions else requests.Session()
        sess.trust_env = False

        def _worker():
            data = b""
            try:
                resp = sess.get(url, headers=req_headers, timeout=10)
                if resp.status_code == 200:
                    data = resp.content
            except Exception:
                try:
                    resp = requests.get(url, headers=req_headers, timeout=10)
                    if resp.status_code == 200:
                        data = resp.content
                except Exception:
                    data = b""
            finally:
                self._sessions.append(sess)
            try:
                self._loaded.emit(url, QImage.fromData(data) if data else None)
            except RuntimeError:
                pass  # Window closed during the request.

        threading.Thread(target=_worker, daemon=True).start()

    def _on_image_ready(self, url, image):
        self._active -= 1
        self._inflight.discard(url)
        self._pump()
        pm = QPixmap.fromImage(image) if image is not None and not image.isNull() else QPixmap()
        if not pm.isNull():
            self._cache[url] = pm
            self._cache.move_to_end(url)
            while len(self._cache) > self._max_items:
                self._cache.popitem(last=False)
        cbs = self._callbacks.pop(url, [])
        for cb in cbs:
            try:
                cb(url, pm)
            except Exception:
                pass


def resolve_media_tool(tool="ffmpeg"):
    """Find ffmpeg / ffprobe / mpv bundled inside project or PATH."""
    exe = tool + (".exe" if os.name == "nt" and not tool.endswith(".exe") else "")
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    candidates = [
        os.path.join(root, "ffmpeg", "bin", exe),
        os.path.join(root, "ffmpeg", exe),
        os.path.join(root, "bento4", "bin", exe),
        os.path.join(root, "mpv", exe),
    ]
    for p in candidates:
        if os.path.isfile(p):
            return p
    found = shutil.which(tool) or shutil.which(exe)
    return found or ""
