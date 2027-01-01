from urllib.parse import urlsplit

from PyQt5.QtCore import QObject, QTimer, pyqtSignal
from PyQt5.QtWidgets import QApplication

from core.parse_request import start_parse
from video_parser import VideoParser, extract_media_link


class LinkSelection(QObject):
    finished = pyqtSignal(object)

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.pending = None
        self.active = None
        self.closed = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._next)
        self.finished.connect(self._finish)
        self._previous_text = window.url_edit.text()
        window.url_edit.textEdited.connect(self._edited)
        window.url_edit.textChanged.connect(self._remember_text)

    def _remember_text(self, text):
        self._previous_text = text

    def enabled(self):
        return not self.closed and self.window.config is not None and self.window.config.get_app_setting("auto_select_link", True)

    def _edited(self, text):
        # textEdited excludes history, startup restoration and programmatic setText.
        if not self.enabled() or len(text) < 4:
            return
        clip = QApplication.clipboard().text().strip()
        # A single typed suffix (e.g. ?p=2) must not replay the previous URL.
        if clip and clip in self._previous_text and text.count(clip) <= self._previous_text.count(clip) and text != clip:
            return
        if clip and clip in text and self.offer(clip, pasted=True):
            link = extract_media_link(clip)
            if text != link:
                self.window.url_edit.setText(link)

    def offer(self, text, pasted=False):
        if not self.enabled():
            return False
        link = extract_media_link(text)
        if not link or ("/" not in link and (not pasted or link != text.strip())):
            return False
        try:
            host = urlsplit(link if "://" in link else "https://" + link).hostname
        except ValueError:
            return False
        if host not in ("b23.tv", "www.b23.tv", "bili2233.cn"):
            kind = VideoParser().parse_media_url(link).get("type")
            if kind not in ("video", "av", "sponsor", "bangumi", "cheese"):
                return False
        self.pending = link if link != self.active else None
        if not self.active and not self.timer.isActive():
            self.timer.start(120)
        return True

    def handles(self, text):
        return self.enabled() and bool(text) and extract_media_link(text) in (self.pending, self.active)

    def _next(self):
        if not self.enabled():
            self.pending = None
            return
        if self.active or not self.pending:
            return
        w = self.window
        bar = getattr(w, "parse_bar", None)
        if getattr(w, "_parsing", False) or (bar is None and not w.parse_btn.isEnabled()):
            self.timer.start(250)
            return
        self.active, self.pending = self.pending, None
        w.url_edit.setText(self.active)
        if bar is not None:
            w._parsing = True
            bar.set_parsing(True)
            bar.results_combo.hide()
            w._clear_parse_result()
            w.video_page.show_loading("正在解析链接并定位视频…")
        else:
            w.parse_btn.setEnabled(False)
            w.url_edit.setEnabled(False)
            w.current_video_info = None
            w.clear_parse_video_info()
        w.show_notification("正在解析链接并定位视频", "info")
        try:
            start_parse(w, w.parser, self.active, auto_result=self.finished)
        except Exception as exc:
            self._finish({"success": False, "error": str(exc)})

    def _finish(self, info):
        if self.closed:
            return
        w = self.window
        bar = getattr(w, "parse_bar", None)
        link = self.active
        try:
            if self.pending or not self.enabled() or w.url_edit.text().strip() != link:
                if bar is not None:
                    w.video_page.show_empty()
                return
            if not info.get("success"):
                if bar is not None:
                    w.video_page.show_empty()
                w.show_notification(info.get("error") or "自动解析失败", "warning")
                return
            w._select_link_result(info)
        except Exception as exc:
            w.show_notification(f"自动选中失败：{exc}", "error")
        finally:
            if bar is not None:
                bar.set_parsing(False)
                w._parsing = False
            else:
                w.url_edit.setEnabled(True)
                w.parse_btn.setEnabled(True)
            self.active = None
            if self.pending:
                self.timer.start(150)

    def shutdown(self):
        self.closed = True
        self.timer.stop()
        self.pending = None
