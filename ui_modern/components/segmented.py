# -*- coding: utf-8 -*-
"""Reuse each animation so a new click can redirect it mid-transition."""
from PyQt5.QtCore import (
    QPropertyAnimation,
    QRect,
    QRectF,
    Qt,
    pyqtProperty,
    pyqtSignal,
)
from PyQt5.QtGui import QColor, QCursor, QFontMetrics, QPainter, QPen
from PyQt5.QtWidgets import QSizePolicy, QWidget

from ..animations import AnimationConfig
from ..theme import COLORS, animations_enabled, dp, make_font


class ModernSegmentedControl(QWidget):
    currentIndexChanged = pyqtSignal(int)
    currentKeyChanged = pyqtSignal(str)

    def __init__(self, items, compact=False, parent=None):
        """
        items: list of str or list of (key, label) tuples.
        """
        super().__init__(parent)
        self._items = [(it, it) if isinstance(it, str) else (it[0], it[1]) for it in items]
        self._index = 0
        self._hover_idx = -1
        self._compact = compact
        self._ind_x = 0.0
        self._ind_w = 0.0
        self._rects = []

        self._anim_x = QPropertyAnimation(self, b"indX", self)
        self._anim_x.setDuration(AnimationConfig.SEGMENTED_MS)
        self._anim_x.setEasingCurve(AnimationConfig.EASE_OUT)
        self._anim_w = QPropertyAnimation(self, b"indW", self)
        self._anim_w.setDuration(AnimationConfig.SEGMENTED_MS)
        self._anim_w.setEasingCurve(AnimationConfig.EASE_OUT)

        self._font = make_font("button", px=13 if compact else 13.5, weight=50)
        self._font_active = make_font("button", px=13 if compact else 13.5, weight=63)
        self.setFixedHeight(dp(32 if compact else 36))
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setMouseTracking(True)
        self._compute_rects()
        self.setFixedWidth(self._total_w)
        if self._rects:
            self._ind_x = float(self._rects[0].x())
            self._ind_w = float(self._rects[0].width())

    def _compute_rects(self):
        pad = dp(3)
        h = self.height() - pad * 2
        fm = QFontMetrics(self._font)
        x = pad
        self._rects = []
        for _k, label in self._items:
            w = max(dp(56), fm.horizontalAdvance(label) + dp(22))
            self._rects.append(QRect(x, pad, w, h))
            x += w + dp(2)
        self._total_w = x - dp(2) + pad if self._items else dp(80)

    def update_labels(self, key_to_label):
        changed = False
        new_items = []
        for k, old_lbl in self._items:
            nl = str(key_to_label.get(k, old_lbl))
            if nl != old_lbl:
                changed = True
            new_items.append((k, nl))
        if not changed:
            return
        self._items = new_items
        self._compute_rects()
        self.setFixedWidth(self._total_w)
        if 0 <= self._index < len(self._rects):
            r = self._rects[self._index]
            if not self.is_animating():
                self._ind_x = float(r.x())
                self._ind_w = float(r.width())
        self.update()

    def _get_ind_x(self):
        return self._ind_x

    def _set_ind_x(self, v):
        self._ind_x = float(v)
        self.update()

    def _get_ind_w(self):
        return self._ind_w

    def _set_ind_w(self, v):
        self._ind_w = float(v)
        self.update()

    indX = pyqtProperty(float, _get_ind_x, _set_ind_x)
    indW = pyqtProperty(float, _get_ind_w, _set_ind_w)

    def is_animating(self):
        return (
            self._anim_x.state() == QPropertyAnimation.Running
            or self._anim_w.state() == QPropertyAnimation.Running
        )

    def indicator_geometry(self):
        return (self._ind_x, self._ind_w)

    def currentIndex(self):
        return self._index

    def currentKey(self):
        if 0 <= self._index < len(self._items):
            return self._items[self._index][0]
        return ""

    def setCurrentIndex(self, idx, emit=True, animate=True):
        if not (0 <= idx < len(self._items)) or idx == self._index:
            return
        self._index = idx
        target = self._rects[idx]
        tx, tw = float(target.x()), float(target.width())

        if self._anim_x.state() == QPropertyAnimation.Running:
            self._anim_x.stop()
        if self._anim_w.state() == QPropertyAnimation.Running:
            self._anim_w.stop()

        if animate and animations_enabled() and self.isVisible():
            self._anim_x.setStartValue(self._ind_x)
            self._anim_x.setEndValue(tx)
            self._anim_w.setStartValue(self._ind_w)
            self._anim_w.setEndValue(tw)
            self._anim_x.start()
            self._anim_w.start()
        else:
            self._ind_x = tx
            self._ind_w = tw
            self.update()
        if emit:
            self.currentIndexChanged.emit(idx)
            self.currentKeyChanged.emit(self._items[idx][0])

    def setCurrentKey(self, key, emit=True, animate=True):
        for i, (k, _l) in enumerate(self._items):
            if k == key:
                self.setCurrentIndex(i, emit=emit, animate=animate)
                return

    def mouseMoveEvent(self, event):
        hi = -1
        for i, r in enumerate(self._rects):
            if r.contains(event.pos()):
                hi = i
                break
        if hi != self._hover_idx:
            self._hover_idx = hi
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hover_idx = -1
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            for i, r in enumerate(self._rects):
                if r.contains(event.pos()):
                    self.setCurrentIndex(i, emit=True, animate=True)
                    break
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        rad = dp(8)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(COLORS["disabled_bg"]))
        painter.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), rad, rad)

        if self._rects:
            pad = dp(3)
            ind_rect = QRectF(self._ind_x, pad, self._ind_w, self.height() - pad * 2)
            painter.setPen(QPen(QColor(COLORS["border"]), 1.0))
            painter.setBrush(QColor("#FFFFFF"))
            painter.drawRoundedRect(ind_rect.adjusted(0.5, 0.5, -0.5, -0.5), dp(6), dp(6))

        for i, ((_k, label), r) in enumerate(zip(self._items, self._rects)):
            active = i == self._index
            painter.setFont(self._font_active if active else self._font)
            if active:
                c = QColor(COLORS["brand"])
            elif i == self._hover_idx:
                c = QColor(COLORS["text_primary"])
            else:
                c = QColor(COLORS["text_secondary"])
            painter.setPen(c)
            painter.drawText(r, Qt.AlignCenter, label)
        painter.end()


class ModernSubTabs(QWidget):
    currentIndexChanged = pyqtSignal(int)

    def __init__(self, labels, parent=None):
        super().__init__(parent)
        self._labels = list(labels)
        self._index = 0
        self._hover_idx = -1
        self._ind_x = 0.0
        self._ind_w = 0.0
        self._rects = []

        self._anim_x = QPropertyAnimation(self, b"indX", self)
        self._anim_x.setDuration(AnimationConfig.SUBTAB_UNDERLINE_MS)
        self._anim_x.setEasingCurve(AnimationConfig.EASE_OUT)
        self._anim_w = QPropertyAnimation(self, b"indW", self)
        self._anim_w.setDuration(AnimationConfig.SUBTAB_UNDERLINE_MS)
        self._anim_w.setEasingCurve(AnimationConfig.EASE_OUT)

        self._font = make_font("button", px=14, weight=50)
        self._font_active = make_font("button", px=14, weight=63)
        self.setFixedHeight(dp(40))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setMouseTracking(True)
        self._compute_rects()
        if self._rects:
            self._ind_x = float(self._rects[0].x() + dp(10))
            self._ind_w = float(self._rects[0].width() - dp(20))

    def _compute_rects(self):
        fm = QFontMetrics(self._font)
        x = 0
        self._rects = []
        for lb in self._labels:
            w = max(dp(64), fm.horizontalAdvance(lb) + dp(28))
            self._rects.append(QRect(x, 0, w, self.height() - dp(2)))
            x += w + dp(4)

    def _get_ind_x(self):
        return self._ind_x

    def _set_ind_x(self, v):
        self._ind_x = float(v)
        self.update()

    def _get_ind_w(self):
        return self._ind_w

    def _set_ind_w(self, v):
        self._ind_w = float(v)
        self.update()

    indX = pyqtProperty(float, _get_ind_x, _set_ind_x)
    indW = pyqtProperty(float, _get_ind_w, _set_ind_w)

    def is_animating(self):
        return (
            self._anim_x.state() == QPropertyAnimation.Running
            or self._anim_w.state() == QPropertyAnimation.Running
        )

    def indicator_geometry(self):
        return (self._ind_x, self._ind_w)

    def currentIndex(self):
        return self._index

    def setCurrentIndex(self, idx, emit=True, animate=True):
        if not (0 <= idx < len(self._labels)) or idx == self._index:
            return
        self._index = idx
        target = self._rects[idx]
        tx = float(target.x() + dp(10))
        tw = float(target.width() - dp(20))

        if self._anim_x.state() == QPropertyAnimation.Running:
            self._anim_x.stop()
        if self._anim_w.state() == QPropertyAnimation.Running:
            self._anim_w.stop()

        if animate and animations_enabled() and self.isVisible():
            self._anim_x.setStartValue(self._ind_x)
            self._anim_x.setEndValue(tx)
            self._anim_w.setStartValue(self._ind_w)
            self._anim_w.setEndValue(tw)
            self._anim_x.start()
            self._anim_w.start()
        else:
            self._ind_x, self._ind_w = tx, tw
            self.update()
        if emit:
            self.currentIndexChanged.emit(idx)

    def mouseMoveEvent(self, event):
        hi = -1
        for i, r in enumerate(self._rects):
            if r.contains(event.pos()):
                hi = i
                break
        if hi != self._hover_idx:
            self._hover_idx = hi
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hover_idx = -1
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            for i, r in enumerate(self._rects):
                if r.contains(event.pos()):
                    self.setCurrentIndex(i, emit=True, animate=True)
                    break
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        painter.setPen(QPen(QColor(COLORS["divider"]), 1.0))
        painter.drawLine(0, self.height() - 1, self.width(), self.height() - 1)

        for i, (lb, r) in enumerate(zip(self._labels, self._rects)):
            active = i == self._index
            if i == self._hover_idx and not active:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(COLORS["brand_tint"]))
                painter.drawRoundedRect(QRectF(r.adjusted(dp(2), dp(4), -dp(2), -dp(4))), dp(6), dp(6))
            painter.setFont(self._font_active if active else self._font)
            painter.setPen(
                QColor(
                    COLORS["brand"]
                    if active
                    else (COLORS["text_primary"] if i == self._hover_idx else COLORS["text_secondary"])
                )
            )
            painter.drawText(r, Qt.AlignCenter, lb)

        if self._rects:
            bar_h = dp(2.5)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(COLORS["brand"]))
            painter.drawRoundedRect(
                QRectF(self._ind_x, self.height() - bar_h, self._ind_w, bar_h),
                bar_h / 2.0,
                bar_h / 2.0,
            )
        painter.end()
