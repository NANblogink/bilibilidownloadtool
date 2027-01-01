# -*- coding: utf-8 -*-
from PyQt5.QtCore import QCoreApplication, QObject, QTimer, Qt, pyqtSignal, pyqtSlot


class _MainThreadInvoker(QObject):
    _invoke = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        app = QCoreApplication.instance()
        if app is not None:
            self.moveToThread(app.thread())
        self._invoke.connect(self._run, Qt.QueuedConnection)

    @pyqtSlot(object)
    def _run(self, fn):
        try:
            fn()
        except Exception:
            pass


_invoker = None


def ensure_main_thread_invoker():
    global _invoker
    if _invoker is None:
        _invoker = _MainThreadInvoker()
    return _invoker


def run_on_main_thread(fn):
    inv = ensure_main_thread_invoker()
    inv._invoke.emit(fn)


class ModernSignalEmitter(QObject):
    verify_cookie = pyqtSignal(str)
    cookie_verified = pyqtSignal(bool, str)
    load_user_info = pyqtSignal()
    user_info_updated = pyqtSignal(dict)
    avatar_loaded = pyqtSignal(object)

    check_hevc = pyqtSignal()
    hevc_checked = pyqtSignal(bool)
    install_hevc = pyqtSignal()
    hevc_download_progress = pyqtSignal(int)
    hevc_install_finished = pyqtSignal(bool, str)

    parse_start = pyqtSignal(str, bool, int, str)
    show_parse_progress = pyqtSignal()
    parse_progress = pyqtSignal(int, str)
    parse_finished = pyqtSignal(dict)
    show_space_videos = pyqtSignal(dict)

    start_download = pyqtSignal(dict)
    cancel_download = pyqtSignal()
    same_task_exists = pyqtSignal(dict)
    download_progress = pyqtSignal(int, str)

    show_notification = pyqtSignal(str, str)
    show_debug_window = pyqtSignal(str, str, str)
    announcements_ready = pyqtSignal(list)
    update_available = pyqtSignal(dict)
