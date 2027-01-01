# -*- coding: utf-8 -*-
from PyQt5.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..icons import svg_pixmap
from ..theme import COLORS, animations_enabled, dp, make_font
from .buttons import ModernButton


class EmptyStateWidget(QWidget):
    def __init__(
        self,
        icon_name="info",
        title="",
        description="",
        action_text=None,
        on_action=None,
        compact=False,
        parent=None,
    ):
        super().__init__(parent)
        self._compact = bool(compact)
        self._icon_size = 22 if self._compact else 28
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        lay.setContentsMargins(dp(16 if compact else 24), dp(14 if compact else 20), dp(16 if compact else 24), dp(14 if compact else 20))
        lay.setSpacing(0)

        box_sz = dp(44 if compact else 60)
        box_rad = dp(12 if compact else 16)
        self._icon_wrap = QLabel(self)
        self._icon_wrap.setFixedSize(box_sz, box_sz)
        self._icon_wrap.setAlignment(Qt.AlignCenter)
        self._icon_wrap.setStyleSheet(
            f"background-color: {COLORS['brand_tint']}; border: 1px solid {COLORS['brand_soft']};"
            f" border-radius: {box_rad}px;"
        )
        self._icon_wrap.setPixmap(svg_pixmap(icon_name, size=self._icon_size, color=COLORS["brand"]))
        lay.addWidget(self._icon_wrap, 0, Qt.AlignCenter)
        lay.addSpacing(dp(10 if compact else 14))

        self.title_label = QLabel(title, self)
        self.title_label.setFont(make_font("card_title", px=14 if compact else 17))
        self.title_label.setAlignment(Qt.AlignCenter)
        self.title_label.setStyleSheet(f"color: {COLORS['text_primary']};")
        lay.addWidget(self.title_label)

        self.desc_label = QLabel(description, self)
        self.desc_label.setFont(make_font("caption", px=12.5 if compact else 13.5))
        self.desc_label.setAlignment(Qt.AlignCenter)
        self.desc_label.setWordWrap(True)
        self.desc_label.setMinimumWidth(dp(190 if compact else 340))
        self.desc_label.setMaximumWidth(dp(230 if compact else 410))
        self.desc_label.setStyleSheet(f"color: {COLORS['text_secondary']};")
        self.desc_label.setVisible(bool(description))
        if description:
            lay.addSpacing(dp(6 if compact else 7))
        lay.addWidget(self.desc_label, 0, Qt.AlignCenter)

        self.action_btn = None
        if action_text:
            lay.addSpacing(dp(14 if compact else 18))
            self.action_btn = ModernButton(action_text, role="primary", compact=compact, parent=self)
            if on_action:
                self.action_btn.clicked.connect(on_action)
            lay.addWidget(self.action_btn, 0, Qt.AlignCenter)

    def set_content(self, title=None, description=None, icon_name=None):
        if title is not None:
            self.title_label.setText(title)
        if description is not None:
            self.desc_label.setText(description)
            self.desc_label.setVisible(bool(description))
        if icon_name is not None:
            self._icon_wrap.setPixmap(svg_pixmap(icon_name, size=self._icon_size, color=COLORS["brand"]))


class _Spinner(QWidget):
    def __init__(self, size=28, parent=None):
        super().__init__(parent)
        self._size = dp(size)
        self._angle = 0
        self.setFixedSize(self._size, self._size)
        self._timer = QTimer(self)
        self._timer.setInterval(24)
        self._timer.timeout.connect(self._tick)

    def _tick(self):
        self._angle = (self._angle + 10) % 360
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._timer.stop()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        pen_w = dp(3)
        rect = QRectF(pen_w, pen_w, self.width() - pen_w * 2, self.height() - pen_w * 2)
        painter.setPen(QPen(QColor(COLORS["divider"]), pen_w, Qt.SolidLine, Qt.RoundCap))
        painter.drawEllipse(rect)
        painter.setPen(QPen(QColor(COLORS["brand"]), pen_w, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(rect, -self._angle * 16, 110 * 16)
        painter.end()


class LoadingStateWidget(QWidget):
    def __init__(self, message="正在加载...", parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        lay.setSpacing(dp(12))
        self._spinner = _Spinner(30, self)
        lay.addWidget(self._spinner, 0, Qt.AlignCenter)
        self.msg_label = QLabel(message, self)
        self.msg_label.setFont(make_font("body"))
        self.msg_label.setStyleSheet(f"color: {COLORS['text_secondary']};")
        self.msg_label.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.msg_label)

    def set_message(self, msg):
        self.msg_label.setText(msg)


class ErrorStateWidget(QWidget):
    def __init__(self, title="加载失败", detail="", retry_text="重试", on_retry=None, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        lay.setContentsMargins(dp(24), dp(32), dp(24), dp(32))
        lay.setSpacing(dp(10))

        icon = QLabel(self)
        icon.setFixedSize(dp(56), dp(56))
        icon.setAlignment(Qt.AlignCenter)
        icon.setStyleSheet(
            f"background-color: {COLORS['danger_soft']}; border: 1px solid {COLORS['danger_border']};"
            f" border-radius: {dp(14)}px;"
        )
        icon.setPixmap(svg_pixmap("alert", size=26, color=COLORS["danger"]))
        lay.addWidget(icon, 0, Qt.AlignCenter)

        self.title_label = QLabel(title, self)
        self.title_label.setFont(make_font("card_title"))
        self.title_label.setAlignment(Qt.AlignCenter)
        self.title_label.setStyleSheet(f"color: {COLORS['text_primary']};")
        lay.addWidget(self.title_label)

        self.detail_label = QLabel(detail, self)
        self.detail_label.setFont(make_font("caption"))
        self.detail_label.setAlignment(Qt.AlignCenter)
        self.detail_label.setWordWrap(True)
        self.detail_label.setMaximumWidth(dp(440))
        self.detail_label.setStyleSheet(f"color: {COLORS['text_secondary']};")
        self.detail_label.setVisible(bool(detail))
        lay.addWidget(self.detail_label)

        self.retry_btn = ModernButton(retry_text, role="secondary", icon_name="refresh", parent=self)
        if on_retry:
            self.retry_btn.clicked.connect(on_retry)
        lay.addWidget(self.retry_btn, 0, Qt.AlignCenter)

    def set_error(self, title, detail=""):
        self.title_label.setText(title)
        self.detail_label.setText(detail)
        self.detail_label.setVisible(bool(detail))


class _ToastItem(QFrame):
    _META = {
        "info": ("info", COLORS["brand"], COLORS["brand_soft"]),
        "success": ("check_circle", COLORS["success"], COLORS["success_soft"]),
        "warning": ("alert", COLORS["warning"], COLORS["warning_soft"]),
        "error": ("x_circle", COLORS["danger"], COLORS["danger_soft"]),
    }

    def __init__(self, message, kind="info", parent=None):
        super().__init__(parent)
        self.setObjectName("modernToast")
        icon_name, accent, soft = self._META.get(kind, self._META["info"])
        self.setStyleSheet(
            f"QFrame#modernToast {{"
            f"  background-color: #FFFFFF;"
            f"  border: 1px solid {COLORS['border']};"
            f"  border-left: 3px solid {accent};"
            f"  border-radius: {dp(10)}px;"
            f"}}"
        )
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(dp(16))
        shadow.setOffset(0, dp(4))
        shadow.setColor(QColor(16, 24, 40, 28))
        self.setGraphicsEffect(shadow)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(dp(12), dp(10), dp(14), dp(10))
        lay.setSpacing(dp(10))

        ic = QLabel(self)
        ic.setPixmap(svg_pixmap(icon_name, size=18, color=accent))
        ic.setFixedSize(dp(18), dp(18))
        lay.addWidget(ic)

        lbl = QLabel(str(message), self)
        lbl.setFont(make_font("body", px=13.5))
        lbl.setStyleSheet(f"color: {COLORS['text_primary']}; background: transparent;")
        lbl.setWordWrap(True)
        lbl.setMaximumWidth(dp(360))
        lay.addWidget(lbl)
        self.adjustSize()


class ToastManager:
    def __init__(self, parent_window):
        self._parent = parent_window
        self._toasts = []

    def show(self, message, kind="info", duration_ms=3200):
        if not self._parent or not message:
            return
        while len(self._toasts) >= 4:
            old = self._toasts.pop(0)
            try:
                old.setGraphicsEffect(None)
                old.hide()
                old.deleteLater()
            except Exception:
                pass
        toast = _ToastItem(message, kind=kind, parent=self._parent)
        self._toasts.append(toast)
        toast.show()
        toast.raise_()
        self._reposition()
        QTimer.singleShot(max(1200, int(duration_ms)), lambda t=toast: self._dismiss(t))

    def _dismiss(self, toast):
        if toast in self._toasts:
            self._toasts.remove(toast)
        try:
            toast.setGraphicsEffect(None)
            toast.hide()
            toast.deleteLater()
        except Exception:
            pass
        self._reposition()

    def _reposition(self):
        if not self._parent:
            return
        y = dp(56)
        right_margin = dp(20)
        for t in list(self._toasts):
            try:
                t.adjustSize()
                x = max(dp(16), self._parent.width() - t.width() - right_margin)
                t.move(x, y)
                t.raise_()
                y += t.height() + dp(8)
            except Exception:
                pass
