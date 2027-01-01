# -*- coding: utf-8 -*-
import ctypes
import sys

from PyQt5.QtCore import QEvent, QPoint, QRect, QSize, Qt
from PyQt5.QtGui import QCursor
from PyQt5.QtWidgets import (
    QApplication,
    QScrollArea,
    QSizePolicy,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..animations import AnimationConfig, animate_window_fade_in
from ..icons import svg_icon, svg_pixmap
from ..theme import COLORS, SIZES, apply_modern_theme, dp, make_font

_IS_WIN = sys.platform == "win32"

if _IS_WIN:
    import ctypes.wintypes as _wt

    _WM_NCHITTEST = 0x0084
    _HTLEFT = 10
    _HTRIGHT = 11
    _HTTOP = 12
    _HTTOPLEFT = 13
    _HTTOPRIGHT = 14
    _HTBOTTOM = 15
    _HTBOTTOMLEFT = 16
    _HTBOTTOMRIGHT = 17
    _DWMWA_WINDOW_CORNER_PREFERENCE = 33
    _DWMWCP_ROUND = 2


def _apply_win11_dwm_round(widget):
    if not _IS_WIN:
        return
    try:
        hwnd = int(widget.winId())
        pref = ctypes.c_int(_DWMWCP_ROUND)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd,
            _DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(pref),
            ctypes.sizeof(pref),
        )
    except Exception:
        pass


def _handle_win_nchittest(widget, event_type, message, resizable=True):
    """Handle WM_NCHITTEST before child widgets override the resize cursor."""
    if not _IS_WIN or not resizable:
        return None
    if widget.isMaximized() or widget.isFullScreen():
        return None
    if event_type not in (b"windows_generic_MSG", "windows_generic_MSG"):
        return None
    try:
        msg = _wt.MSG.from_address(int(message))
    except Exception:
        return None
    if msg.message != _WM_NCHITTEST:
        return None

    # Signed 16-bit extraction handles negative coordinates on multi-monitor layouts
    gx = ctypes.c_short(msg.lParam & 0xFFFF).value
    gy = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value

    rect = _wt.RECT()
    if not ctypes.windll.user32.GetWindowRect(int(widget.winId()), ctypes.byref(rect)):
        return None

    try:
        dpr = float(widget.devicePixelRatioF() or 1.0)
    except Exception:
        dpr = 1.0
    edge_m = max(6, int(round(7 * dpr)))
    corner_m = max(10, int(round(12 * dpr)))

    near_left = gx < rect.left + edge_m
    near_right = gx >= rect.right - edge_m
    near_top = gy < rect.top + edge_m
    near_bottom = gy >= rect.bottom - edge_m

    c_left = gx < rect.left + corner_m
    c_right = gx >= rect.right - corner_m
    c_top = gy < rect.top + corner_m
    c_bottom = gy >= rect.bottom - corner_m

    # Corners always take priority over straight edges
    if c_top and c_left and (near_top or near_left):
        return True, _HTTOPLEFT
    if c_top and c_right and (near_top or near_right):
        return True, _HTTOPRIGHT
    if c_bottom and c_left and (near_bottom or near_left):
        return True, _HTBOTTOMLEFT
    if c_bottom and c_right and (near_bottom or near_right):
        return True, _HTBOTTOMRIGHT

    if near_left:
        return True, _HTLEFT
    if near_right:
        return True, _HTRIGHT
    if near_top:
        return True, _HTTOP
    if near_bottom:
        return True, _HTBOTTOM
    return None


class _FallbackEdgeResizeController:
    """Non-Windows fallback edge resizer using QWindow.startSystemResize()."""

    EDGE_MARGIN = 7

    def __init__(self, target):
        self._w = target
        self._resizing = False
        self._resize_edges = 0
        self._resize_start_pos = QPoint()
        self._resize_start_geo = QRect()

    def _hit_edges(self, pos):
        if self._w.isMaximized() or self._w.isFullScreen():
            return 0
        m = dp(self.EDGE_MARGIN)
        edges = 0
        if pos.x() <= m:
            edges |= Qt.LeftEdge
        elif pos.x() >= self._w.width() - m:
            edges |= Qt.RightEdge
        if pos.y() <= m:
            edges |= Qt.TopEdge
        elif pos.y() >= self._w.height() - m:
            edges |= Qt.BottomEdge
        return edges

    @staticmethod
    def _cursor_for_edges(edges):
        if edges in (Qt.LeftEdge | Qt.TopEdge, Qt.RightEdge | Qt.BottomEdge):
            return Qt.SizeFDiagCursor
        if edges in (Qt.RightEdge | Qt.TopEdge, Qt.LeftEdge | Qt.BottomEdge):
            return Qt.SizeBDiagCursor
        if edges in (Qt.LeftEdge, Qt.RightEdge):
            return Qt.SizeHorCursor
        if edges in (Qt.TopEdge, Qt.BottomEdge):
            return Qt.SizeVerCursor
        return None

    def handle_press(self, event):
        if event.button() == Qt.LeftButton:
            edges = self._hit_edges(event.pos())
            if edges:
                wh = self._w.windowHandle()
                if wh is not None and hasattr(wh, "startSystemResize"):
                    if wh.startSystemResize(Qt.Edges(edges)):
                        return True
                self._resizing = True
                self._resize_edges = edges
                self._resize_start_pos = event.globalPos()
                self._resize_start_geo = self._w.geometry()
                return True
        return False

    def handle_move(self, event):
        if self._resizing:
            delta = event.globalPos() - self._resize_start_pos
            g = QRect(self._resize_start_geo)
            min_w = max(self._w.minimumWidth(), dp(320))
            min_h = max(self._w.minimumHeight(), dp(220))
            if self._resize_edges & Qt.RightEdge:
                g.setRight(max(g.left() + min_w, g.right() + delta.x()))
            if self._resize_edges & Qt.BottomEdge:
                g.setBottom(max(g.top() + min_h, g.bottom() + delta.y()))
            if self._resize_edges & Qt.LeftEdge:
                g.setLeft(min(g.right() - min_w, g.left() + delta.x()))
            if self._resize_edges & Qt.TopEdge:
                g.setTop(min(g.bottom() - min_h, g.top() + delta.y()))
            self._w.setGeometry(g)
            return True
        edges = self._hit_edges(event.pos())
        cur = self._cursor_for_edges(edges)
        if cur is not None:
            self._w.setCursor(QCursor(cur))
        else:
            self._w.unsetCursor()
        return False

    def handle_release(self):
        if self._resizing:
            self._resizing = False
            self._resize_edges = 0
            self._w.unsetCursor()
            return True
        return False


class WindowCloseButton(QPushButton):
    def __init__(self, size=30, icon_size=14, parent=None):
        super().__init__("", parent)
        self._icon_size = icon_size
        self.setObjectName("winCloseBtn")
        self.setFixedSize(dp(size), dp(size))
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setIcon(svg_icon("x", size=self._icon_size, color=COLORS["text_secondary"]))
        self.setIconSize(QSize(dp(self._icon_size), dp(self._icon_size)))
        self.setToolTip("关闭")

    def enterEvent(self, event):
        self.setIcon(svg_icon("x", size=self._icon_size, color="#FFFFFF"))
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setIcon(svg_icon("x", size=self._icon_size, color=COLORS["text_secondary"]))
        super().leaveEvent(event)


class _DraggableHeader(QWidget):
    def __init__(self, target_window, title="", icon_name=None, show_min=False, show_max=False, parent=None):
        super().__init__(parent)
        self._win = target_window
        self._drag_pos = None
        self._show_max = show_max
        self.setObjectName("modernTitleBar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(dp(SIZES["titlebar_h"]))

        lay = QHBoxLayout(self)
        lay.setContentsMargins(dp(16), 0, dp(8), 0)
        lay.setSpacing(dp(8))

        if icon_name:
            ic = QLabel(self)
            ic.setPixmap(svg_pixmap(icon_name, size=18, color=COLORS["brand"]))
            ic.setFixedSize(dp(20), dp(20))
            ic.setAlignment(Qt.AlignCenter)
            lay.addWidget(ic)

        self.title_label = QLabel(title, self)
        self.title_label.setFont(make_font("card_title", px=14.5))
        self.title_label.setStyleSheet(f"color: {COLORS['text_primary']};")
        lay.addWidget(self.title_label)

        self.extra_layout = QHBoxLayout()
        self.extra_layout.setContentsMargins(0, 0, 0, 0)
        self.extra_layout.setSpacing(dp(8))
        lay.addLayout(self.extra_layout)

        lay.addStretch(1)

        btn_sz = dp(30)
        if show_min:
            self.min_btn = QPushButton("", self)
            self.min_btn.setObjectName("winCtrlBtn")
            self.min_btn.setFixedSize(btn_sz, btn_sz)
            self.min_btn.setCursor(QCursor(Qt.PointingHandCursor))
            self.min_btn.setIcon(svg_icon("minus", size=14, color=COLORS["text_secondary"]))
            self.min_btn.setIconSize(QSize(dp(14), dp(14)))
            self.min_btn.setToolTip("最小化")
            self.min_btn.clicked.connect(self._win.showMinimized)
            lay.addWidget(self.min_btn)

        if show_max:
            self.max_btn = QPushButton("", self)
            self.max_btn.setObjectName("winCtrlBtn")
            self.max_btn.setFixedSize(btn_sz, btn_sz)
            self.max_btn.setCursor(QCursor(Qt.PointingHandCursor))
            self.max_btn.setIcon(svg_icon("maximize", size=13, color=COLORS["text_secondary"]))
            self.max_btn.setIconSize(QSize(dp(13), dp(13)))
            self.max_btn.setToolTip("最大化")
            self.max_btn.clicked.connect(self._toggle_max)
            lay.addWidget(self.max_btn)

        self.close_btn = WindowCloseButton(size=30, icon_size=14, parent=self)
        self.close_btn.clicked.connect(self._win.close)
        lay.addWidget(self.close_btn)

    def _toggle_max(self):
        if self._win.isMaximized():
            self._win.showNormal()
        else:
            self._win.showMaximized()
        self.sync_max_icon()

    def sync_max_icon(self):
        if hasattr(self, "max_btn"):
            ic = "restore" if self._win.isMaximized() else "maximize"
            self.max_btn.setIcon(svg_icon(ic, size=13, color=COLORS["text_secondary"]))
            self.max_btn.setToolTip("还原" if self._win.isMaximized() else "最大化")

    def _is_interactive_child(self, pos):
        w = self.childAt(pos)
        while w is not None and w is not self:
            if isinstance(w, QPushButton):
                return True
            w = w.parentWidget()
        return False

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self._is_interactive_child(event.pos()):
            wh = self._win.windowHandle()
            if wh is not None and hasattr(wh, "startSystemMove"):
                if wh.startSystemMove():
                    event.accept()
                    return
            self._drag_pos = event.globalPos() - self._win.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and (event.buttons() & Qt.LeftButton):
            if self._win.isMaximized():
                ratio = event.pos().x() / max(1, self.width())
                self._win.showNormal()
                self.sync_max_icon()
                self._drag_pos = QPoint(int(self._win.width() * ratio), event.pos().y())
            self._win.move(event.globalPos() - self._drag_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self._show_max and event.button() == Qt.LeftButton and not self._is_interactive_child(event.pos()):
            self._toggle_max()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


def scrollable_content(content):
    """Keep fixed controls reachable when a page is larger than the viewport."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
    area.setStyleSheet("QScrollArea { background: transparent; border: none; }")
    area.viewport().setAutoFillBackground(False)
    area.setWidget(content)
    content.setAutoFillBackground(False)
    return area


def _fit_window(window, layout):
    screen = window.screen() or QApplication.primaryScreen()
    if screen is None:
        return
    bounds = screen.availableGeometry()
    limit = bounds.size()
    minimum = window.minimumSize().boundedTo(limit)
    body = layout.itemAt(1).widget() if layout.count() > 1 else None
    hint = window.minimumSizeHint()
    if body is not None and (hint.width() > limit.width() or hint.height() > limit.height()):
        if window._resizable:
            minimum.setWidth(min(minimum.width(), dp(640)))
            minimum.setHeight(min(minimum.height(), dp(420)))
        layout.removeWidget(body)
        layout.insertWidget(1, scrollable_content(body), 1)
        layout.activate()
    window.setMinimumSize(minimum)
    window.resize(window.size().boundedTo(limit))
    window.move(max(bounds.left(), min(window.x(), bounds.right() - window.width() + 1)),
                max(bounds.top(), min(window.y(), bounds.bottom() - window.height() + 1)))


class ModernFramelessWindow(QMainWindow):
    def __init__(self, title="", icon_name=None, show_header=True, resizable=True, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window | Qt.WindowMinMaxButtonsHint)
        self.setWindowTitle(title)
        self._resizable = bool(resizable)
        self._edge_ctrl = None if _IS_WIN else (_FallbackEdgeResizeController(self) if self._resizable else None)
        apply_modern_theme(self)

        self._outer = QWidget(self)
        self._outer.setObjectName("modernWindowShell")
        self._outer.setAttribute(Qt.WA_StyledBackground, True)
        self._outer.setStyleSheet(
            f"QWidget#modernWindowShell {{ background-color: {COLORS['bg']}; border: 1px solid {COLORS['border_strong']}; }}"
        )
        self.setCentralWidget(self._outer)

        self._root_layout = QVBoxLayout(self._outer)
        self._root_layout.setContentsMargins(1, 1, 1, 1)
        self._root_layout.setSpacing(0)

        self.header = None
        if show_header:
            self.header = _DraggableHeader(self, title=title, icon_name=icon_name, show_min=True, show_max=True, parent=self._outer)
            self._root_layout.addWidget(self.header)

    def root_layout(self):
        return self._root_layout

    def nativeEvent(self, eventType, message):
        hit = _handle_win_nchittest(self, eventType, message, resizable=self._resizable)
        if hit is not None:
            return hit
        return super().nativeEvent(eventType, message)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange:
            if self.header is not None:
                self.header.sync_max_icon()
            m = 0 if self.isMaximized() else 1
            self._root_layout.setContentsMargins(m, m, m, m)

    def mousePressEvent(self, event):
        if self._edge_ctrl is not None and self._edge_ctrl.handle_press(event):
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._edge_ctrl is not None and self._edge_ctrl.handle_move(event):
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._edge_ctrl is not None and self._edge_ctrl.handle_release():
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        if not getattr(self, "_first_shown", False):
            self._first_shown = True
            if self.header is not None:
                _fit_window(self, self._root_layout)
            _apply_win11_dwm_round(self)
            animate_window_fade_in(self, duration=AnimationConfig.DIALOG_SHOW_MS)


class ModernDialogBase(QDialog):
    def __init__(self, title="", icon_name=None, resizable=True, show_max=False, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setWindowTitle(title)
        self._resizable = bool(resizable)
        self._edge_ctrl = None if _IS_WIN else (_FallbackEdgeResizeController(self) if self._resizable else None)
        apply_modern_theme(self)

        outer_lay = QVBoxLayout(self)
        outer_lay.setContentsMargins(0, 0, 0, 0)
        outer_lay.setSpacing(0)

        # Let DWM draw corners and shadows to avoid translucent resize artifacts.
        self._shell = QFrame(self)
        self._shell.setObjectName("modernDialogShell")
        rad_css = "" if _IS_WIN else f" border-radius: {dp(10)}px;"
        self._shell.setStyleSheet(
            f"QFrame#modernDialogShell {{ background-color: {COLORS['card_bg']};"
            f" border: 1px solid {COLORS['border_strong']};{rad_css} }}"
        )
        outer_lay.addWidget(self._shell)

        self._shell_lay = QVBoxLayout(self._shell)
        self._shell_lay.setContentsMargins(1, 1, 1, 1)
        self._shell_lay.setSpacing(0)

        self.header = _DraggableHeader(self, title=title, icon_name=icon_name, show_min=False, show_max=show_max, parent=self._shell)
        self._shell_lay.addWidget(self.header)

        self.body_widget = QWidget(self._shell)
        self.body_widget.setObjectName("modernDialogBody")
        self.body_widget.setStyleSheet("QWidget#modernDialogBody { background: transparent; }")
        self.body_layout = QVBoxLayout(self.body_widget)
        self.body_layout.setContentsMargins(dp(20), dp(16), dp(20), dp(16))
        self.body_layout.setSpacing(dp(14))
        self._shell_lay.addWidget(self.body_widget, 1)

        self.footer_widget = QWidget(self._shell)
        self.footer_widget.setObjectName("modernDialogFooter")
        self.footer_widget.setAttribute(Qt.WA_StyledBackground, True)
        self.footer_widget.setStyleSheet(
            f"QWidget#modernDialogFooter {{ background-color: {COLORS['surface_alt']};"
            f" border-top: 1px solid {COLORS['divider']}; }}"
        )
        self.footer_layout = QHBoxLayout(self.footer_widget)
        self.footer_layout.setContentsMargins(dp(20), dp(12), dp(20), dp(12))
        self.footer_layout.setSpacing(dp(10))
        self.footer_widget.setVisible(False)
        self._shell_lay.addWidget(self.footer_widget)

    def show_footer(self):
        self.footer_widget.setVisible(True)
        return self.footer_layout

    def center_on_parent(self):
        p = self.parentWidget()
        if p is not None and p.isVisible():
            pg = p.frameGeometry()
            self.move(pg.center().x() - self.width() // 2, pg.center().y() - self.height() // 2)
        else:
            scr = QApplication.primaryScreen()
            if scr:
                sg = scr.availableGeometry()
                self.move(sg.center().x() - self.width() // 2, sg.center().y() - self.height() // 2)

    def nativeEvent(self, eventType, message):
        hit = _handle_win_nchittest(self, eventType, message, resizable=self._resizable)
        if hit is not None:
            return hit
        return super().nativeEvent(eventType, message)

    def mousePressEvent(self, event):
        if self._edge_ctrl is not None and self._edge_ctrl.handle_press(event):
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._edge_ctrl is not None and self._edge_ctrl.handle_move(event):
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._edge_ctrl is not None and self._edge_ctrl.handle_release():
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        if not getattr(self, "_first_shown", False):
            self._first_shown = True
            self.center_on_parent()
            _fit_window(self, self._shell_lay)
            _apply_win11_dwm_round(self)
            animate_window_fade_in(self, duration=AnimationConfig.DIALOG_SHOW_MS)
