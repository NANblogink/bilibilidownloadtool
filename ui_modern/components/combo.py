# -*- coding: utf-8 -*-
from PyQt5.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    pyqtProperty,
    pyqtSignal,
)
from PyQt5.QtGui import (
    QColor,
    QCursor,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt5.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..icons import svg_pixmap
from ..theme import COLORS, SIZES, animations_enabled, dp, make_font


_ACTIVE_POPUP = None


class _ComboOptionRow(QWidget):
    clicked = pyqtSignal(int)
    hovered = pyqtSignal(int)

    def __init__(self, index, text, selected=False, parent=None):
        super().__init__(parent)
        self.index = index
        self._text = text
        self._selected = selected
        self._highlighted = False
        self.setFixedHeight(dp(36))
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setMouseTracking(True)
        self.setToolTip(text)

    def set_selected(self, selected):
        if self._selected != selected:
            self._selected = selected
            self.update()

    def set_highlighted(self, highlighted):
        if self._highlighted != highlighted:
            self._highlighted = highlighted
            self.update()

    def enterEvent(self, event):
        self.hovered.emit(self.index)
        super().enterEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit(self.index)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        r = self.rect().adjusted(dp(4), dp(1), -dp(4), -dp(1))
        rad = dp(6)

        if self._selected:
            bg = QColor(COLORS["brand_soft"])
            if self._highlighted:
                bg = QColor("#DCEBFF")
            painter.setPen(Qt.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(QRectF(r), rad, rad)
        elif self._highlighted:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(COLORS["hover_bg"]))
            painter.drawRoundedRect(QRectF(r), rad, rad)

        font = make_font("body", px=14, weight=60 if self._selected else 50)
        painter.setFont(font)
        painter.setPen(QColor(COLORS["brand"] if self._selected else COLORS["text_regular"]))

        check_space = dp(24) if self._selected else dp(8)
        text_rect = QRect(r.left() + dp(10), r.top(), max(10, r.width() - dp(12) - check_space), r.height())
        fm = QFontMetrics(font)
        elided = fm.elidedText(self._text, Qt.ElideRight, text_rect.width())
        painter.drawText(text_rect, Qt.AlignLeft | Qt.AlignVCenter, elided)

        if self._selected:
            pm = svg_pixmap("check", size=15, color=COLORS["brand"], stroke_width=2.2)
            px_w = dp(15)
            cx = r.right() - px_w - dp(8)
            cy = r.top() + (r.height() - px_w) // 2
            painter.drawPixmap(cx, cy, pm)

        painter.end()


class _ComboPopup(QWidget):
    optionSelected = pyqtSignal(int)
    popupClosed = pyqtSignal()

    def __init__(self, owner):
        super().__init__(owner, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self._owner = owner
        self._rows = []
        self._highlight_idx = -1
        self._anim = None
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.StrongFocus)

        outer = QVBoxLayout(self)
        margin = dp(8)
        outer.setContentsMargins(margin, margin, margin, margin)
        outer.setSpacing(0)

        self._card = QFrame(self)
        self._card.setObjectName("modernComboPopupCard")
        self._card.setStyleSheet(
            f"QFrame#modernComboPopupCard {{"
            f"  background-color: #FFFFFF;"
            f"  border: 1px solid {COLORS['border']};"
            f"  border-radius: {dp(10)}px;"
            f"}}"
        )
        shadow = QGraphicsDropShadowEffect(self._card)
        shadow.setBlurRadius(dp(18))
        shadow.setOffset(0, dp(4))
        shadow.setColor(QColor(16, 24, 40, 32))
        self._card.setGraphicsEffect(shadow)
        outer.addWidget(self._card)

        card_lay = QVBoxLayout(self._card)
        card_lay.setContentsMargins(dp(2), dp(5), dp(2), dp(5))
        card_lay.setSpacing(0)

        self._scroll = QScrollArea(self._card)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollArea > QWidget > QWidget { background: transparent; }"
            "QScrollBar:vertical { background: transparent; width: 6px; margin: 2px 1px; }"
            "QScrollBar::handle:vertical { background: #CBD5E1; border-radius: 3px; min-height: 24px; }"
            "QScrollBar::handle:vertical:hover { background: #94A3B8; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }"
        )

        self._container = QWidget()
        self._list_lay = QVBoxLayout(self._container)
        self._list_lay.setContentsMargins(0, 0, 0, 0)
        self._list_lay.setSpacing(dp(2))
        self._scroll.setWidget(self._container)
        card_lay.addWidget(self._scroll)

    def populate(self, items, current_index):
        for r in self._rows:
            self._list_lay.removeWidget(r)
            r.deleteLater()
        self._rows = []

        for idx, (text, _data) in enumerate(items):
            row = _ComboOptionRow(idx, text, selected=(idx == current_index), parent=self._container)
            row.clicked.connect(self._on_row_clicked)
            row.hovered.connect(self._set_highlight)
            self._list_lay.addWidget(row)
            self._rows.append(row)

        self._highlight_idx = current_index if 0 <= current_index < len(self._rows) else (0 if self._rows else -1)
        if 0 <= self._highlight_idx < len(self._rows):
            self._rows[self._highlight_idx].set_highlighted(True)

    def _set_highlight(self, idx):
        if idx == self._highlight_idx:
            return
        if 0 <= self._highlight_idx < len(self._rows):
            self._rows[self._highlight_idx].set_highlighted(False)
        self._highlight_idx = idx
        if 0 <= self._highlight_idx < len(self._rows):
            self._rows[self._highlight_idx].set_highlighted(True)
            self._scroll.ensureWidgetVisible(self._rows[self._highlight_idx], 0, dp(8))

    def _on_row_clicked(self, idx):
        self.optionSelected.emit(idx)
        self.close()

    def show_for(self, trigger_widget):
        global _ACTIVE_POPUP
        if _ACTIVE_POPUP is not None and _ACTIVE_POPUP is not self:
            try:
                _ACTIVE_POPUP.close()
            except Exception:
                pass
        _ACTIVE_POPUP = self

        count = len(self._rows)
        if count == 0:
            return
        row_h = dp(38)
        pad_v = dp(10)
        shadow_m = dp(8)
        max_visible = min(count, 8)
        ideal_content_h = count * row_h + pad_v
        target_card_h = min(ideal_content_h, max_visible * row_h + pad_v)

        fm = QFontMetrics(make_font("body", px=14))
        max_text_w = max((fm.horizontalAdvance(r._text) for r in self._rows), default=80)
        popup_card_w = max(trigger_widget.width(), min(max_text_w + dp(56), dp(420)))

        top_left = trigger_widget.mapToGlobal(QPoint(0, 0))
        app = QApplication.instance()
        screen = app.screenAt(top_left) if app else None
        if screen is None and app:
            screen = app.primaryScreen()
        avail = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)

        gap = dp(5)
        space_below = avail.bottom() - (top_left.y() + trigger_widget.height() + gap)
        space_above = (top_left.y() - gap) - avail.top()

        open_up = False
        if space_below < target_card_h and space_above > space_below:
            open_up = True
            target_card_h = min(target_card_h, max(dp(80), space_above - shadow_m))
        else:
            target_card_h = min(target_card_h, max(dp(80), space_below - shadow_m))

        total_w = popup_card_w + shadow_m * 2
        total_h = target_card_h + shadow_m * 2

        x = top_left.x() - shadow_m
        if x + total_w > avail.right():
            x = max(avail.left(), avail.right() - total_w)
        if x < avail.left():
            x = avail.left()

        if open_up:
            y = top_left.y() - gap - target_card_h - shadow_m
        else:
            y = top_left.y() + trigger_widget.height() + gap - shadow_m

        self.setFixedSize(total_w, total_h)
        self.move(x, y)

        if animations_enabled():
            self.setWindowOpacity(0.0)
            self.show()
            anim = QPropertyAnimation(self, b"windowOpacity", self)
            anim.setDuration(140)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            self._anim = anim
            anim.start(QPropertyAnimation.DeleteWhenStopped)
        else:
            self.setWindowOpacity(1.0)
            self.show()

        if 0 <= self._highlight_idx < len(self._rows):
            self._scroll.ensureWidgetVisible(self._rows[self._highlight_idx], 0, dp(8))

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_Escape:
            self.close()
            event.accept()
            return
        if key == Qt.Key_Down and self._rows:
            self._set_highlight((self._highlight_idx + 1) % len(self._rows))
            event.accept()
            return
        if key == Qt.Key_Up and self._rows:
            self._set_highlight((self._highlight_idx - 1) % len(self._rows))
            event.accept()
            return
        if key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            if 0 <= self._highlight_idx < len(self._rows):
                self._on_row_clicked(self._highlight_idx)
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        global _ACTIVE_POPUP
        if _ACTIVE_POPUP is self:
            _ACTIVE_POPUP = None
        self.popupClosed.emit()
        super().closeEvent(event)


class ModernComboBox(QWidget):
    currentIndexChanged = pyqtSignal(int)
    currentTextChanged = pyqtSignal(str)
    activated = pyqtSignal(int)

    def __init__(self, placeholder="请选择", compact=False, height=None, parent=None):
        super().__init__(parent)
        self._items = []  # list[(text, data)]
        self._current_index = -1
        self._placeholder = placeholder
        self._compact = compact
        self._hovered = False
        self._open = False
        self._arrow_angle = 0.0
        self._arrow_anim = QPropertyAnimation(self, b"arrowAngle", self)
        self._arrow_anim.setDuration(155)
        self._arrow_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._popup = None

        h = height if height is not None else (SIZES["btn_compact_h"] if compact else SIZES["combo_h"])
        self.setFixedHeight(dp(h))
        self.setMinimumWidth(dp(84))
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setMouseTracking(True)
        self._font = make_font("body", px=13 if compact else 14)

    def _get_arrow_angle(self):
        return self._arrow_angle

    def _set_arrow_angle(self, val):
        self._arrow_angle = float(val)
        self.update()

    arrowAngle = pyqtProperty(float, _get_arrow_angle, _set_arrow_angle)

    def _animate_arrow(self, target_deg):
        if self._arrow_anim.state() == QPropertyAnimation.Running:
            self._arrow_anim.stop()
        if not animations_enabled():
            self._arrow_angle = float(target_deg)
            self.update()
            return
        self._arrow_anim.setStartValue(self._arrow_angle)
        self._arrow_anim.setEndValue(float(target_deg))
        self._arrow_anim.start()

    def addItem(self, text, userData=None):
        self._items.append((str(text), userData))
        if self._current_index == -1:
            self._current_index = 0
        self._sync_tooltip()
        self.update()

    def addItems(self, texts):
        for t in texts:
            self._items.append((str(t), None))
        if self._current_index == -1 and self._items:
            self._current_index = 0
        self._sync_tooltip()
        self.update()

    def clear(self):
        self._items.clear()
        self._current_index = -1
        self._sync_tooltip()
        self.update()

    def count(self):
        return len(self._items)

    def currentIndex(self):
        return self._current_index

    def currentText(self):
        if 0 <= self._current_index < len(self._items):
            return self._items[self._current_index][0]
        return ""

    def currentData(self, _role=Qt.UserRole):
        if 0 <= self._current_index < len(self._items):
            return self._items[self._current_index][1]
        return None

    def itemText(self, index):
        if 0 <= index < len(self._items):
            return self._items[index][0]
        return ""

    def itemData(self, index, _role=Qt.UserRole):
        if 0 <= index < len(self._items):
            return self._items[index][1]
        return None

    def setItemData(self, index, value, _role=Qt.UserRole):
        if 0 <= index < len(self._items):
            self._items[index] = (self._items[index][0], value)

    def findData(self, data):
        for i, (_t, d) in enumerate(self._items):
            if d == data:
                return i
        return -1

    def findText(self, text, _flags=Qt.MatchExactly):
        for i, (t, _d) in enumerate(self._items):
            if t == text:
                return i
        return -1

    def setCurrentIndex(self, index):
        if not (0 <= index < len(self._items)):
            if index == -1:
                if self._current_index != -1:
                    self._current_index = -1
                    self._sync_tooltip()
                    self.update()
                    if not self.signalsBlocked():
                        self.currentIndexChanged.emit(-1)
                        self.currentTextChanged.emit("")
            return
        if index == self._current_index:
            return
        self._current_index = index
        self._sync_tooltip()
        self.update()
        if not self.signalsBlocked():
            self.currentIndexChanged.emit(index)
            self.currentTextChanged.emit(self._items[index][0])

    def setCurrentText(self, text):
        idx = self.findText(text)
        if idx >= 0:
            self.setCurrentIndex(idx)

    def _sync_tooltip(self):
        t = self.currentText()
        if t and not getattr(self, "_custom_tooltip", False):
            super().setToolTip(t)

    def setToolTip(self, tip):
        self._custom_tooltip = bool(tip)
        super().setToolTip(tip)

    def sizeHint(self):
        fm = QFontMetrics(self._font)
        max_w = max((fm.horizontalAdvance(t) for t, _ in self._items), default=fm.horizontalAdvance(self._placeholder))
        return QSize(max(dp(96), min(max_w + dp(46), dp(320))), self.height())

    def showPopup(self):
        if not self.isEnabled() or not self._items:
            return
        if self._open:
            self.hidePopup()
            return
        if self._popup is None:
            self._popup = _ComboPopup(self)
            self._popup.optionSelected.connect(self._on_option_selected)
            self._popup.popupClosed.connect(self._on_popup_closed)
        self._popup.populate(self._items, self._current_index)
        self._open = True
        self._animate_arrow(180.0)
        self.update()
        self._popup.show_for(self)

    def hidePopup(self):
        if self._popup is not None and self._popup.isVisible():
            self._popup.close()

    def _on_option_selected(self, idx):
        changed = idx != self._current_index
        if changed:
            self._current_index = idx
            self._sync_tooltip()
            self.update()
            if not self.signalsBlocked():
                self.currentIndexChanged.emit(idx)
                self.currentTextChanged.emit(self._items[idx][0])
        if not self.signalsBlocked():
            self.activated.emit(idx)

    def _on_popup_closed(self):
        self._open = False
        self._animate_arrow(0.0)
        self.update()

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def focusInEvent(self, event):
        self.update()
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.update()
        super().focusOutEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.isEnabled():
            self.setFocus(Qt.MouseFocusReason)
            self.showPopup()
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if not self.isEnabled():
            return
        key = event.key()
        if key in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter, Qt.Key_F4):
            self.showPopup()
            event.accept()
            return
        if key == Qt.Key_Down and self._items:
            self.setCurrentIndex(min(len(self._items) - 1, self._current_index + 1))
            event.accept()
            return
        if key == Qt.Key_Up and self._items:
            self.setCurrentIndex(max(0, self._current_index - 1))
            event.accept()
            return
        super().keyPressEvent(event)

    def wheelEvent(self, event):
        # Prevent accidental option change when scrolling a page!
        event.ignore()

    def hideEvent(self, event):
        self.hidePopup()
        super().hideEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        enabled = self.isEnabled()
        focused = self.hasFocus() or self._open
        rad = dp(6 if self._compact else 8)

        if not enabled:
            bg = QColor(COLORS["disabled_bg"])
            border_c = QColor(COLORS["divider"])
            border_w = 1.0
            text_c = QColor(COLORS["disabled_text"])
            arrow_c = COLORS["disabled_text"]
        elif focused:
            bg = QColor("#FFFFFF")
            border_c = QColor(COLORS["brand"])
            border_w = 1.5
            text_c = QColor(COLORS["text_primary"])
            arrow_c = COLORS["brand"]
        elif self._hovered:
            bg = QColor(COLORS["surface_alt"])
            border_c = QColor(COLORS["brand_border"])
            border_w = 1.0
            text_c = QColor(COLORS["text_primary"])
            arrow_c = COLORS["brand"]
        else:
            bg = QColor("#FFFFFF")
            border_c = QColor(COLORS["border"])
            border_w = 1.0
            text_c = QColor(COLORS["text_primary"])
            arrow_c = COLORS["text_secondary"]

        inset = border_w / 2.0 + 0.5
        rect = QRectF(inset, inset, self.width() - inset * 2, self.height() - inset * 2)
        painter.setPen(QPen(border_c, border_w))
        painter.setBrush(bg)
        painter.drawRoundedRect(rect, rad, rad)

        disp = self.currentText()
        if not disp:
            disp = self._placeholder
            text_c = QColor(COLORS["text_muted"])
        painter.setFont(self._font)
        painter.setPen(text_c)
        pad_l = dp(12)
        arrow_zone = dp(32)
        text_rect = QRect(pad_l, 0, max(8, self.width() - pad_l - arrow_zone), self.height())
        fm = QFontMetrics(self._font)
        elided = fm.elidedText(disp, Qt.ElideRight, text_rect.width())
        painter.drawText(text_rect, Qt.AlignLeft | Qt.AlignVCenter, elided)

        chev_sz = 14 if self._compact else 15
        pm = svg_pixmap("chevron_down", size=chev_sz, color=arrow_c, stroke_width=2.0)
        icon_px = dp(chev_sz)
        cx = self.width() - dp(12) - icon_px / 2.0
        cy = self.height() / 2.0
        painter.save()
        painter.translate(cx, cy)
        painter.rotate(self._arrow_angle)
        painter.drawPixmap(int(-icon_px / 2), int(-icon_px / 2), pm)
        painter.restore()

        painter.end()
