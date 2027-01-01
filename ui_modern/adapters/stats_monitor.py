# -*- coding: utf-8 -*-
import time
from PyQt5.QtCore import QEvent, QObject, QTimer, pyqtSignal

try:
    import psutil
except Exception:
    psutil = None


class RealtimeStatsMonitor(QObject):
    """Emits (fps: int, up_bps: float, down_bps: float) once per second."""

    stats_updated = pyqtSignal(int, float, float)

    def __init__(self, target_widget=None, parent=None):
        super().__init__(parent or target_widget)
        self._target = target_widget
        self._paint_count = 0
        self._last_time = time.monotonic()
        self._last_net = self._read_net()
        self._running = False
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)
        if self._target is not None:
            self._target.installEventFilter(self)

    @staticmethod
    def _read_net():
        if psutil is None:
            return None
        try:
            io = psutil.net_io_counters()
            return (io.bytes_sent, io.bytes_recv)
        except Exception:
            return None

    def eventFilter(self, obj, event):
        if obj is self._target and event.type() == QEvent.Paint:
            self._paint_count += 1
        return False

    def start(self):
        if self._running:
            return
        self._running = True
        self._last_time = time.monotonic()
        self._last_net = self._read_net()
        self._paint_count = 0
        self._timer.start()

    def stop(self):
        self._running = False
        self._timer.stop()

    def _tick(self):
        if self._target is not None and (not self._target.isVisible() or self._target.isMinimized()):
            self._paint_count = 0
            return
        now = time.monotonic()
        dt = max(0.1, now - self._last_time)
        fps = int(round(self._paint_count / dt))
        self._paint_count = 0
        self._last_time = now

        up_bps = 0.0
        down_bps = 0.0
        cur_net = self._read_net()
        if cur_net is not None and self._last_net is not None:
            up_bps = max(0.0, (cur_net[0] - self._last_net[0]) / dt)
            down_bps = max(0.0, (cur_net[1] - self._last_net[1]) / dt)
        self._last_net = cur_net
        self.stats_updated.emit(fps, up_bps, down_bps)
