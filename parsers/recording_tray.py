
import os
import sys
import time
import logging

from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QObject, QPoint
from PyQt5.QtGui import QIcon, QPixmap, QPainter, QColor, QFont
from PyQt5.QtWidgets import (
    QSystemTrayIcon, QMenu, QAction, QDialog, QVBoxLayout,
    QHBoxLayout, QLabel, QPushButton, QFrame, QApplication,
    QGraphicsDropShadowEffect, QStyle
)

logger = logging.getLogger(__name__)

try:
    from ui import scale, scale_style
except ImportError:
    def scale(v): return int(v)
    def scale_style(s): return s


class RecordingSession:
    """单个录制会话的信息"""
    def __init__(self, session_id, room_id, title, output_path):
        self.session_id = session_id
        self.room_id = room_id
        self.title = title or f"直播间 {room_id}"
        self.output_path = output_path
        self.start_time = time.time()
        self.paused = False
        self.pause_start_time = None
        self.total_paused_duration = 0

    def get_elapsed_seconds(self):
        if self.paused and self.pause_start_time:
            elapsed = self.pause_start_time - self.start_time - self.total_paused_duration
        else:
            elapsed = time.time() - self.start_time - self.total_paused_duration
        return max(0, int(elapsed))

    def get_elapsed_str(self):
        sec = self.get_elapsed_seconds()
        h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
        return f"{h:02d}:{m:02d}:{s:02d}"

    def pause(self):
        if not self.paused:
            self.paused = True
            self.pause_start_time = time.time()

    def resume(self):
        if self.paused and self.pause_start_time:
            self.total_paused_duration += time.time() - self.pause_start_time
            self.paused = False
            self.pause_start_time = None


class RecordingTrayManager(QObject):
    """录播工具托盘管理器"""

    stop_requested = pyqtSignal(str)
    pause_requested = pyqtSignal(str)
    resume_requested = pyqtSignal(str)

    def __init__(self, parent=None, visible=True):
        super().__init__(parent)
        self.sessions = {}
        self._next_id = 0
        self.tray_icon = None
        self.tray_menu = None
        self._timer = None
        self._panel = None
        self._visible = visible
        self._init_tray()

    def _init_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            logger.warning("系统不支持系统托盘")
            return

        self.tray_icon = QSystemTrayIcon()

        pixmap = QPixmap(32, 32)
        pixmap.fill(QColor(0, 0, 0, 0))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor(220, 53, 69))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(2, 2, 28, 28)
        painter.setPen(QColor(255, 255, 255))
        font = QFont("Arial", 8, QFont.Bold)
        painter.setFont(font)
        painter.drawText(pixmap.rect(), Qt.AlignCenter, "REC")
        painter.end()

        self.tray_icon.setIcon(QIcon(pixmap))
        self.tray_icon.setToolTip("录播工具")

        self.tray_menu = QMenu()
        self._rebuild_menu()
        self.tray_icon.setContextMenu(self.tray_menu)
        # 菜单收起后再刷新，避免展开期间重建导致菜单项在鼠标下移位
        self.tray_menu.aboutToHide.connect(lambda: QTimer.singleShot(0, self._rebuild_menu))

        self.tray_icon.activated.connect(self._on_tray_activated)

        self._apply_visibility()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._update_display)
        self._timer.start(1000)

    def _apply_visibility(self):
        """根据设置开关和当前任务状态决定托盘图标显示/隐藏"""
        if not self.tray_icon:
            return
        if self._visible and self.sessions:
            self.tray_icon.show()
        else:
            self.tray_icon.hide()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.show_panel()

    def _rebuild_menu(self):
        # 菜单展开期间重建会把正在点击的“停止/暂停”等项清掉，
        # 原生菜单可能就此卡住、整个窗口点不动；收起后再重建。
        if self.tray_menu and self.tray_menu.isVisible():
            return
        self.tray_menu.clear()
        _style = QApplication.style()
        _icon_play = _style.standardIcon(QStyle.SP_MediaPlay)
        _icon_pause = _style.standardIcon(QStyle.SP_MediaPause)
        _icon_stop = _style.standardIcon(QStyle.SP_MediaStop)
        _icon_folder = _style.standardIcon(QStyle.SP_DirIcon)

        if not self.sessions:
            a = self.tray_menu.addAction("当前无录制任务")
            a.setEnabled(False)
        else:
            for sid, session in self.sessions.items():
                status = "暂停中" if session.paused else "录制中"
                elapsed = session.get_elapsed_str()
                sub = self.tray_menu.addMenu(f"{status} {session.title} [{elapsed}]")
                if session.paused:
                    sub.addAction(_icon_play, "继续").triggered.connect(
                        lambda checked, s=sid: self.resume_requested.emit(s))
                else:
                    sub.addAction(_icon_pause, "暂停").triggered.connect(
                        lambda checked, s=sid: self.pause_requested.emit(s))
                sub.addAction(_icon_stop, "停止").triggered.connect(
                    lambda checked, s=sid: self.stop_requested.emit(s))
                sub.addAction(_icon_folder, "文件夹").triggered.connect(
                    lambda checked, p=session.output_path: self._open_folder(p))

    def _update_display(self):
        if not self.sessions:
            self.tray_icon.setToolTip("录播工具 - 无录制任务")
            return
        active = sum(1 for s in self.sessions.values() if not s.paused)
        paused = len(self.sessions) - active
        parts = []
        if active:
            parts.append(f"{active}个录制中")
        if paused:
            parts.append(f"{paused}个暂停")
        self.tray_icon.setToolTip(f"录播工具 - {'、'.join(parts)}")
        # 菜单展开时重建会让菜单项在鼠标下移位（点“打开文件夹”可能落到“停止”上）
        if self.tray_menu and not self.tray_menu.isVisible():
            self._rebuild_menu()
        if self._panel and not self._panel.isHidden():
            self._panel.refresh()

    def show_panel(self):
        """在托盘附近弹出录制工具条"""
        if not self.sessions and not self._panel:
            return

        if self._panel:
            self._panel.close()
            self._panel = None

        self._panel = RecordingPanel(self)
        geo = QApplication.primaryScreen().availableGeometry()
        tray_geo = self.tray_icon.geometry()
        x = tray_geo.x()
        y = tray_geo.y() - self._panel.height() - 5
        if y < geo.y():
            y = tray_geo.y() + tray_geo.height() + 5
        if x + self._panel.width() > geo.x() + geo.width():
            x = geo.x() + geo.width() - self._panel.width() - 5
        self._panel.move(x, y)
        self._panel.show()
        self._panel.activateWindow()
        self._panel.raise_()

    def close_panel(self):
        if self._panel:
            self._panel.close()
            self._panel = None


    def notify(self, title, msg, icon=QSystemTrayIcon.Information):
        """发送气泡通知"""
        if self.tray_icon and QSystemTrayIcon.supportsMessages():
            self.tray_icon.showMessage(title, msg, icon, 5000)


    def add_session(self, room_id, title, output_path):
        session_id = f"rec_{self._next_id}"
        self._next_id += 1
        session = RecordingSession(session_id, room_id, title, output_path)
        self.sessions[session_id] = session
        self._apply_visibility()
        self._rebuild_menu()
        logger.info(f"[录播工具] 注册会话: {session_id} 房间={room_id}")
        return session_id

    def set_visible(self, visible):
        """设置托盘图标是否启用"""
        self._visible = visible
        if not visible:
            self.close_panel()
        self._apply_visibility()
        logger.info(f"[录播工具] 托盘图标{'启用' if visible else '关闭'}")

    def is_visible(self):
        return self._visible

    def remove_session(self, session_id):
        if session_id in self.sessions:
            sess = self.sessions.pop(session_id)
            logger.info(f"[录播工具] 移除会话: {session_id} 时长={sess.get_elapsed_str()}")
            self._rebuild_menu()
            if not self.sessions:
                self.tray_icon.setToolTip("录播工具 - 无录制任务")
                self._apply_visibility()

    def get_session(self, session_id):
        return self.sessions.get(session_id)

    def pause_session(self, session_id):
        s = self.sessions.get(session_id)
        if s:
            s.pause()
            self._rebuild_menu()

    def resume_session(self, session_id):
        s = self.sessions.get(session_id)
        if s:
            s.resume()
            self._rebuild_menu()

    def has_active_sessions(self):
        """是否有活跃的录制会话"""
        return bool(self.sessions)

    def get_active_count(self):
        return len(self.sessions)

    def stop_all(self):
        """停止所有录制"""
        for sid in list(self.sessions.keys()):
            self.stop_requested.emit(sid)

    def _open_folder(self, filepath):
        try:
            folder = os.path.dirname(os.path.abspath(filepath))
            if os.path.isdir(folder):
                from platform_utils import reveal_in_file_manager
                if not reveal_in_file_manager(folder):
                    logger.warning(f"当前平台不支持自动打开文件夹: {folder}")
        except Exception as e:
            logger.warning(f"打开文件夹失败: {e}")

    def cleanup(self):
        if self._timer:
            self._timer.stop()
        self.close_panel()
        if self.tray_icon:
            self.tray_icon.hide()


class RecordingPanel(QDialog):
    """点击托盘弹出的录制工具条"""

    def __init__(self, tray_manager, parent=None):
        super().__init__(parent, Qt.Tool | Qt.FramelessWindowHint)
        self.tray_manager = tray_manager
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._setup_ui()
        self._refresh_timer = QTimer(self)
        self._refresh_timer.timeout.connect(self.refresh)
        self._refresh_timer.start(500)

    def _setup_ui(self):
        container = QFrame(self)
        container.setObjectName("recording_panel_container")
        container.setStyleSheet("""
            QFrame#recording_panel_container {
                background: white;
                border: 1px solid #dee2e6;
                border-radius: 10px;
            }
        """)
        layout_outer = QVBoxLayout(self)
        layout_outer.setContentsMargins(1, 1, 1, 1)
        layout_outer.addWidget(container)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setColor(QColor(0, 0, 0, 60))
        shadow.setOffset(0, 4)
        container.setGraphicsEffect(shadow)

        layout = QVBoxLayout(container)
        layout.setSpacing(scale(8))
        layout.setContentsMargins(scale(16), scale(14), scale(16), scale(14))

        header = QHBoxLayout()
        title_lbl = QLabel("录播工具")
        title_lbl.setStyleSheet("font-size: 15px; font-weight: bold; color: #dc3545;")
        header.addWidget(title_lbl)
        header.addStretch()

        close_btn = QLabel("\u2715")
        close_btn.setStyleSheet(
            "font-size: 14px; color: #999; padding: 4px 6px;"
            "border-radius: 4px;"
        )
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.mousePressEvent = lambda e: self.close()
        header.addWidget(close_btn)
        layout.addLayout(header)

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet("background: #e9ecef;")
        line.setFixedHeight(1)
        layout.addWidget(line)

        self.session_widgets = {}
        sessions = self.tray_manager.sessions
        for sid, session in sessions.items():
            w = self._make_session_widget(sid, session)
            layout.addWidget(w)
            self.session_widgets[sid] = w

        if not sessions:
            lbl = QLabel("当前无录制任务")
            lbl.setStyleSheet("color: #999; font-size: 13px;")
            lbl.setAlignment(Qt.AlignCenter)
            layout.addWidget(lbl)

        hint = QLabel("录制将在后台持续进行，关闭此窗口不影响录制")
        hint.setStyleSheet("color: #adb5bd; font-size: 11px;")
        hint.setAlignment(Qt.AlignCenter)
        layout.addWidget(hint)

        self.setFixedWidth(scale(340))

    def _make_session_widget(self, sid, session):
        frame = QFrame()
        frame.setStyleSheet("""
            QFrame {
                background: #f8f9fa;
                border: 1px solid #e9ecef;
                border-radius: 8px;
            }
        """)
        lyt = QVBoxLayout(frame)
        lyt.setSpacing(scale(5))
        lyt.setContentsMargins(scale(10), scale(8), scale(10), scale(8))

        hdr = QHBoxLayout()
        stxt = "已暂停" if session.paused else "正在录制"
        scolor = "#e0a800" if session.paused else "#dc3545"
        sl = QLabel(stxt)
        sl.setStyleSheet(f"font-weight:bold;font-size:12px;color:{scolor};")
        hdr.addWidget(sl)
        tl = QLabel(session.title)
        tl.setStyleSheet("font-weight:bold;font-size:13px;color:#333;")
        hdr.addWidget(tl)
        hdr.addStretch()
        lyt.addLayout(hdr)

        tm = QLabel(session.get_elapsed_str())
        tm.setStyleSheet("font-size:26px;font-weight:bold;color:#00a1d6;")
        tm.setAlignment(Qt.AlignCenter)
        lyt.addWidget(tm)

        pl = QLabel(os.path.basename(session.output_path))
        pl.setStyleSheet("color:#888;font-size:11px;")
        pl.setToolTip(session.output_path)
        pl.setAlignment(Qt.AlignCenter)
        lyt.addWidget(pl)

        btns = QHBoxLayout()
        btns.setSpacing(scale(6))

        if session.paused:
            rb = QPushButton("继续")
            rb.setStyleSheet("""padding:5px 18px;background:#28a745;color:white;
                border:none;border-radius:5px;font-size:12px;font-weight:bold;""")
            rb.clicked.connect(lambda checked, s=sid: self._on_resume(s))
            btns.addWidget(rb)
        else:
            pb = QPushButton("暂停")
            pb.setStyleSheet("""padding:5px 18px;background:#ffc107;color:#333;
                border:none;border-radius:5px;font-size:12px;font-weight:bold;""")
            pb.clicked.connect(lambda checked, s=sid: self._on_pause(s))
            btns.addWidget(pb)

            sb = QPushButton("停止")
            sb.setStyleSheet("""padding:5px 18px;background:#dc3545;color:white;
                border:none;border-radius:5px;font-size:12px;font-weight:bold;""")
            sb.clicked.connect(lambda checked, s=sid: self._on_stop(s))
            btns.addWidget(sb)

        btns.addStretch()
        lyt.addLayout(btns)

        frame._sl = sl
        frame._tm = tm
        return frame

    def _on_stop(self, sid):
        self.tray_manager.stop_requested.emit(sid)
        self.close()

    def _on_pause(self, sid):
        self.tray_manager.pause_requested.emit(sid)
        self.close()

    def _on_resume(self, sid):
        self.tray_manager.resume_requested.emit(sid)
        self.close()

    def refresh(self):
        sessions = self.tray_manager.sessions
        for sid, w in list(self.session_widgets.items()):
            s = sessions.get(sid)
            if not s:
                continue
            w._tm.setText(s.get_elapsed_str())
            stxt = "已暂停" if s.paused else "正在录制"
            scolor = "#e0a800" if s.paused else "#dc3545"
            w._sl.setText(stxt)
            w._sl.setStyleSheet(f"font-weight:bold;font-size:12px;color:{scolor};")

    def closeEvent(self, event):
        self._refresh_timer.stop()
        super().closeEvent(event)
