# -*- coding: utf-8 -*-
from PyQt5.QtCore import (
    QEasingCurve,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    pyqtProperty,
    pyqtSignal,
)
from PyQt5.QtGui import QColor, QCursor, QFontMetrics, QPainter, QPen
from PyQt5.QtWidgets import QAbstractButton, QCheckBox, QRadioButton, QSizePolicy, QSlider, QWidget

from ..icons import svg_pixmap
from ..animations import AnimationConfig
from ..theme import COLORS, animations_enabled, dp, make_font


class ModernCheckBox(QCheckBox):
    def __init__(self, text="", checked=False, parent=None):
        super().__init__(text, parent)
        self.setChecked(bool(checked))
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFont(make_font("body"))
        self._hovered = False

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def sizeHint(self):
        fm = QFontMetrics(self.font())
        box = dp(18)
        tw = fm.horizontalAdvance(self.text()) if self.text() else 0
        gap = dp(8) if tw else 0
        return QSize(box + gap + tw + dp(4), max(dp(26), fm.height() + dp(6)))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        box = dp(18)
        y = (self.height() - box) // 2
        rect = QRectF(dp(1), y, box, box)
        rad = dp(5)
        enabled = self.isEnabled()
        checked = self.isChecked()

        if checked:
            fill = QColor(COLORS["brand"] if enabled else COLORS["disabled_text"])
            painter.setPen(Qt.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(rect, rad, rad)
            pm = svg_pixmap("check", size=12, color="#FFFFFF", stroke_width=2.4)
            px = dp(12)
            painter.drawPixmap(int(rect.left() + (box - px) / 2), int(rect.top() + (box - px) / 2), pm)
        else:
            bg = QColor(COLORS["disabled_bg"] if not enabled else (COLORS["brand_tint"] if self._hovered else "#FFFFFF"))
            bd = QColor(COLORS["divider"] if not enabled else (COLORS["brand"] if self._hovered else COLORS["border_strong"]))
            painter.setPen(QPen(bd, 1.3))
            painter.setBrush(bg)
            painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), rad, rad)

        if self.text():
            painter.setFont(self.font())
            painter.setPen(QColor(COLORS["disabled_text"] if not enabled else COLORS["text_regular"]))
            tr = QRect(dp(1) + box + dp(8), 0, max(0, self.width() - box - dp(10)), self.height())
            painter.drawText(tr, Qt.AlignLeft | Qt.AlignVCenter, self.text())
        painter.end()


class ModernRadioButton(QRadioButton):
    def __init__(self, text="", checked=False, parent=None):
        super().__init__(text, parent)
        self.setChecked(bool(checked))
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFont(make_font("body"))
        self._hovered = False

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def sizeHint(self):
        fm = QFontMetrics(self.font())
        d = dp(18)
        tw = fm.horizontalAdvance(self.text()) if self.text() else 0
        gap = dp(8) if tw else 0
        return QSize(d + gap + tw + dp(4), max(dp(26), fm.height() + dp(6)))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        d = dp(18)
        y = (self.height() - d) // 2
        outer = QRectF(dp(1), y, d, d)
        enabled = self.isEnabled()
        checked = self.isChecked()

        if checked:
            col = QColor(COLORS["brand"] if enabled else COLORS["disabled_text"])
            painter.setPen(Qt.NoPen)
            painter.setBrush(col)
            painter.drawEllipse(outer)
            inner_d = dp(7)
            painter.setBrush(QColor("#FFFFFF"))
            painter.drawEllipse(
                QRectF(outer.left() + (d - inner_d) / 2, outer.top() + (d - inner_d) / 2, inner_d, inner_d)
            )
        else:
            bg = QColor(COLORS["disabled_bg"] if not enabled else "#FFFFFF")
            bd = QColor(COLORS["divider"] if not enabled else (COLORS["brand"] if self._hovered else COLORS["border_strong"]))
            painter.setPen(QPen(bd, 1.4))
            painter.setBrush(bg)
            painter.drawEllipse(outer.adjusted(0.7, 0.7, -0.7, -0.7))

        if self.text():
            painter.setFont(self.font())
            painter.setPen(QColor(COLORS["disabled_text"] if not enabled else COLORS["text_regular"]))
            tr = QRect(dp(1) + d + dp(8), 0, max(0, self.width() - d - dp(10)), self.height())
            painter.drawText(tr, Qt.AlignLeft | Qt.AlignVCenter, self.text())
        painter.end()


class ModernToggleSwitch(QAbstractButton):
    def __init__(self, checked=False, text="", parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(bool(checked))
        self.setText(text)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFont(make_font("body"))
        self._pos = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"thumbPos", self)
        self._anim.setDuration(AnimationConfig.SWITCH_MS)
        self._anim.setEasingCurve(AnimationConfig.EASE_OUT)
        self._hovered = False
        self.toggled.connect(self._animate_to)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def _get_pos(self):
        return self._pos

    def _set_pos(self, v):
        self._pos = float(v)
        self.update()

    thumbPos = pyqtProperty(float, _get_pos, _set_pos)

    def _animate_to(self, checked):
        target = 1.0 if checked else 0.0
        if self._anim.state() == QPropertyAnimation.Running:
            self._anim.stop()
        if not animations_enabled() or not self.isVisible():
            self._pos = target
            self.update()
            return
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(target)
        self._anim.start()

    def setChecked(self, checked):
        super().setChecked(bool(checked))
        if not animations_enabled():
            self._pos = 1.0 if checked else 0.0
            self.update()

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def sizeHint(self):
        track_w, track_h = dp(40), dp(22)
        tw = QFontMetrics(self.font()).horizontalAdvance(self.text()) if self.text() else 0
        gap = dp(8) if tw else 0
        return QSize(track_w + gap + tw + dp(2), max(track_h + dp(4), dp(26)))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        tw, th = dp(40), dp(22)
        ty = (self.height() - th) / 2.0
        track = QRectF(0, ty, tw, th)
        enabled = self.isEnabled()

        c_off = QColor(COLORS["disabled_bg"] if not enabled else ("#CBD5E1" if not self._hovered else "#94A3B8"))
        c_on = QColor(COLORS["disabled_text"] if not enabled else (COLORS["brand_hover"] if self._hovered else COLORS["brand"]))
        r = int(c_off.red() + (c_on.red() - c_off.red()) * self._pos)
        g = int(c_off.green() + (c_on.green() - c_off.green()) * self._pos)
        b = int(c_off.blue() + (c_on.blue() - c_off.blue()) * self._pos)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(r, g, b))
        painter.drawRoundedRect(track, th / 2.0, th / 2.0)

        pad = dp(3)
        kd = th - pad * 2
        kx = pad + (tw - kd - pad * 2) * self._pos
        ky = ty + pad
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(QRectF(kx, ky, kd, kd))

        if self.text():
            painter.setFont(self.font())
            painter.setPen(QColor(COLORS["disabled_text"] if not enabled else COLORS["text_regular"]))
            painter.drawText(QRect(tw + dp(8), 0, self.width() - tw - dp(8), self.height()), Qt.AlignLeft | Qt.AlignVCenter, self.text())
        painter.end()


class ModernSlider(QSlider):
    """Horizontal slider with wheel-guard when unfocused."""

    def __init__(self, minimum=0, maximum=100, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self.setRange(minimum, maximum)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFocusPolicy(Qt.StrongFocus)

    def wheelEvent(self, event):
        if not self.hasFocus():
            event.ignore()
            return
        super().wheelEvent(event)
