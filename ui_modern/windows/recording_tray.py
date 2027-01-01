# -*- coding: utf-8 -*-
from PyQt5.QtCore import QObject, Qt, pyqtSignal
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QSystemTrayIcon, QVBoxLayout

from ..components.buttons import ModernButton
from ..components.cards import ModernCard, StatusPill
from ..components.menus import ModernMenu
from ..components.states import EmptyStateWidget
from ..components.window_chrome import ModernDialogBase
from ..icons import svg_icon
from ..theme import COLORS, dp, make_font


class ModernRecordingPanel(ModernDialogBase):
    stopRequested = pyqtSignal(str)
    pauseRequested = pyqtSignal(str)
    resumeRequested = pyqtSignal(str)

    def __init__(self, sessions=None, parent=None):
        super().__init__(title="直播录制状态", icon_name="live", resizable=False, parent=parent)
        self.setFixedWidth(dp(440))
        self._sessions = dict(sessions or {})
        self._render()

    def _render(self):
        while self.body_layout.count():
            it = self.body_layout.takeAt(0)
            if it and it.widget():
                it.widget().deleteLater()
        if not self._sessions:
            self.body_layout.addWidget(EmptyStateWidget("live", "当前无正在进行的录制", "在「直播 → 直播录制」发起录制后可在此快速管理", parent=self.body_widget))
        else:
            for sid, sess in self._sessions.items():
                c = ModernCard(padding=12, spacing=6, subtle=True, parent=self.body_widget)
                cl = c.content_layout()
                row = QHBoxLayout()
                t = QLabel(str(getattr(sess, "title", sid)), c)
                t.setFont(make_font("button", px=13.5))
                t.setStyleSheet(f"color: {COLORS['text_primary']};")
                row.addWidget(t, 1)
                row.addWidget(StatusPill("录制中", tone="success", parent=c))
                stop_b = ModernButton("停止", role="danger", compact=True, parent=c)
                stop_b.clicked.connect(lambda _c=False, k=sid: self.stopRequested.emit(k))
                row.addWidget(stop_b)
                cl.addLayout(row)
                self.body_layout.addWidget(c)
        self.adjustSize()


class ModernRecordingTray(QObject):
    stopRequested = pyqtSignal(str)

    def __init__(self, parent=None, visible=True):
        super().__init__(parent)
        self._sessions = {}
        self._panel = None
        self._tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self._tray = QSystemTrayIcon(svg_icon("live", size=18, color=COLORS["brand"]), parent)
            self._tray.setToolTip("B站视频解析工具 · 录播状态")
            menu = self._menu = ModernMenu()
            menu.add_modern_action("打开录播面板", self.show_panel, icon_name="live")
            self._tray.setContextMenu(menu)
            self._tray.activated.connect(lambda r: self.show_panel() if r == QSystemTrayIcon.DoubleClick else None)
            if visible:
                self._tray.show()

    def set_recording(self, thread):
        self._sessions = {f"直播间 {thread.room_id}": thread} if thread else {}
        if self._panel is not None:
            self._panel._sessions = dict(self._sessions)
            self._panel._render()

    def show_panel(self):
        if self._panel is None:
            self._panel = ModernRecordingPanel(self._sessions)
            self._panel.stopRequested.connect(self.stopRequested.emit)
        self._panel.show()
        self._panel.raise_()

    def cleanup(self):
        if self._panel is not None:
            try:
                self._panel.close()
                self._panel.deleteLater()
                self._panel = None
            except Exception:
                pass
        if self._tray is not None:
            try:
                self._tray.hide()
                self._tray.deleteLater()
                self._tray = None
            except Exception:
                pass
