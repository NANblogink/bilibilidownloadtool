# -*- coding: utf-8 -*-
from PyQt5.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt, pyqtProperty, pyqtSignal
from PyQt5.QtGui import QColor, QCursor, QPainter
from PyQt5.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..animations import AnimationConfig
from ..components.cards import Divider
from ..icons import svg_pixmap
from ..theme import COLORS, SIZES, animations_enabled, dp, make_font


CORE_NAV_ITEMS = [
    ("all_in_one", "综合下载", "grid"),
    ("video", "视频解析", "play_circle"),
    ("danmaku", "弹幕解析", "danmaku"),
    ("favorite", "收藏夹", "bookmark"),
    ("cover", "封面下载", "image"),
    ("history", "下载历史", "history"),
    ("sysinfo", "系统信息", "cpu"),
]

EXT_NAV_ITEMS = [
    ("live", "直播", "live"),
    ("emoji", "表情包", "smile"),
    ("audio", "音频解析", "music"),
    ("subtitle", "字幕解析", "subtitles"),
]

TOOL_NAV_ITEMS = [
    ("tool_task", "任务管理", "tasks"),
    ("tool_video", "视频工具", "film"),
    ("tool_danmaku", "弹幕工具", "sliders"),
]


class _NavItemWidget(QWidget):
    clicked = pyqtSignal(str)

    def __init__(self, key, title, icon_name, parent=None):
        super().__init__(parent)
        self.key = key
        self._title = title
        self._icon_name = icon_name
        self._selected = False
        self._hovered = False
        self._badge_count = 0

        self.setFixedHeight(dp(SIZES["nav_item_h"]))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setMouseTracking(True)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(dp(14), 0, dp(10), 0)
        lay.setSpacing(dp(10))

        self._icon_lbl = QLabel(self)
        self._icon_lbl.setFixedSize(dp(18), dp(18))
        self._icon_lbl.setAlignment(Qt.AlignCenter)
        lay.addWidget(self._icon_lbl)

        self._font_normal = make_font("nav", weight=50)
        self._font_selected = make_font("nav", weight=63)
        self._text_lbl = QLabel(title, self)
        self._text_lbl.setFont(self._font_normal)
        lay.addWidget(self._text_lbl, 1)

        self._badge_lbl = QLabel("", self)
        self._badge_lbl.setFont(make_font("small", px=11, weight=60))
        self._badge_lbl.setAlignment(Qt.AlignCenter)
        self._badge_lbl.setFixedHeight(dp(18))
        self._badge_lbl.setMinimumWidth(dp(20))
        self._badge_lbl.setStyleSheet(
            f"background-color: {COLORS['brand']}; color: #FFFFFF; border-radius: {dp(9)}px; padding: 0 {dp(5)}px;"
        )
        self._badge_lbl.setVisible(False)
        lay.addWidget(self._badge_lbl)

        self._refresh_visual()

    def set_badge(self, count):
        self._badge_count = max(0, int(count or 0))
        if self._badge_count > 0:
            self._badge_lbl.setText("99+" if self._badge_count > 99 else str(self._badge_count))
            self._badge_lbl.setVisible(not self._text_lbl.isHidden())
        else:
            self._badge_lbl.setVisible(False)

    def set_selected(self, selected):
        sel = bool(selected)
        if self._selected != sel:
            self._selected = sel
            self._refresh_visual()

    def _refresh_visual(self):
        if self._selected:
            fg = COLORS["brand"]
            f = self._font_selected
        elif self._hovered:
            fg = COLORS["text_primary"]
            f = self._font_normal
        else:
            fg = COLORS["text_regular"]
            f = self._font_normal
        self._text_lbl.setFont(f)
        self._text_lbl.setStyleSheet(f"color: {fg}; background: transparent;")
        ic_col = COLORS["brand"] if self._selected else (COLORS["text_primary"] if self._hovered else COLORS["text_secondary"])
        self._icon_lbl.setPixmap(svg_pixmap(self._icon_name, size=17, color=ic_col))
        self.update()

    def enterEvent(self, event):
        self._hovered = True
        self._refresh_visual()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self._refresh_visual()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit(self.key)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        # The container paints the selection across rows. Items paint hover only.
        if not self._selected and self._hovered:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.Antialiasing, True)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(COLORS["hover_bg"]))
            painter.drawRoundedRect(QRectF(0, dp(1), self.width(), self.height() - dp(2)), dp(8), dp(8))
            painter.end()


class _NavListContainer(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._item_y = -100.0
        self._item_h = float(dp(SIZES["nav_item_h"]))
        self._ind_h = float(dp(18))
        self._ind_visible = False
        self._active_widget = None
        self._anim = QPropertyAnimation(self, b"indY", self)
        self._anim.setDuration(AnimationConfig.NAV_INDICATOR_MS)
        self._anim.setEasingCurve(AnimationConfig.EASE_OUT)

    def _get_ind_y(self):
        return self._item_y

    def _set_ind_y(self, v):
        self._item_y = float(v)
        self.update()

    indY = pyqtProperty(float, _get_ind_y, _set_ind_y)

    def is_animating(self):
        return self._anim.state() == QPropertyAnimation.Running

    def move_indicator_to(self, item_widget, animate=True):
        self._active_widget = item_widget
        if item_widget is None:
            self._ind_visible = False
            self.update()
            return
        pos = item_widget.mapTo(self, item_widget.rect().topLeft())
        target_y = float(pos.y())
        self._item_h = float(item_widget.height() or dp(SIZES["nav_item_h"]))
        first = not self._ind_visible
        self._ind_visible = True
        if self._anim.state() == QPropertyAnimation.Running:
            self._anim.stop()
        if animate and not first and animations_enabled() and abs(target_y - self._item_y) > 0.5:
            self._anim.setStartValue(self._item_y)
            self._anim.setEndValue(target_y)
            self._anim.start()
        else:
            self._item_y = target_y
            self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._active_widget is not None and self._ind_visible and not self.is_animating():
            pos = self._active_widget.mapTo(self, self._active_widget.rect().topLeft())
            self._item_y = float(pos.y())
            self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self._ind_visible:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        left_m = dp(12)
        right_m = dp(10)
        pill_w = max(0, self.width() - left_m - right_m)
        pill_rect = QRectF(left_m, self._item_y + dp(1), pill_w, self._item_h - dp(2))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(COLORS["brand_soft"]))
        painter.drawRoundedRect(pill_rect, dp(8), dp(8))

        bar_w = dp(3)
        bar_x = left_m + dp(2)
        bar_y = self._item_y + (self._item_h - self._ind_h) / 2.0
        painter.setBrush(QColor(COLORS["brand"]))
        painter.drawRoundedRect(QRectF(bar_x, bar_y, bar_w, self._ind_h), bar_w / 2.0, bar_w / 2.0)
        painter.end()


class ModernSidebar(QWidget):
    pageSelected = pyqtSignal(str)
    toolTriggered = pyqtSignal(str)
    settingsTriggered = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("modernSidebar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedWidth(dp(SIZES["sidebar_w"]))
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)

        self._page_items = {}
        self._tool_items = {}
        self._active_key = ""

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        self._inner = _NavListContainer()
        lay = QVBoxLayout(self._inner)
        lay.setContentsMargins(dp(12), dp(14), dp(10), dp(12))
        lay.setSpacing(dp(2))

        self._group_titles = []

        def _add_group_title(text):
            lbl = QLabel(text, self._inner)
            lbl.setFont(make_font("small", weight=60))
            lbl.setStyleSheet(
                f"color: {COLORS['text_muted']}; padding-left: {dp(10)}px; padding-top: {dp(4)}px; padding-bottom: {dp(4)}px;"
            )
            self._group_titles.append(lbl)
            lay.addWidget(lbl)
            return lbl

        _add_group_title("功能导航")
        for key, label, icon in CORE_NAV_ITEMS:
            it = _NavItemWidget(key, label, icon, self._inner)
            it.clicked.connect(self._on_page_clicked)
            lay.addWidget(it)
            self._page_items[key] = it

        lay.addSpacing(dp(6))
        lay.addWidget(Divider(parent=self._inner))
        lay.addSpacing(dp(6))

        _add_group_title("扩展功能")
        for key, label, icon in EXT_NAV_ITEMS:
            it = _NavItemWidget(key, label, icon, self._inner)
            it.clicked.connect(self._on_page_clicked)
            lay.addWidget(it)
            self._page_items[key] = it

        lay.addSpacing(dp(6))
        lay.addWidget(Divider(parent=self._inner))
        lay.addSpacing(dp(6))

        _add_group_title("工具")
        for key, label, icon in TOOL_NAV_ITEMS:
            it = _NavItemWidget(key, label, icon, self._inner)
            it.clicked.connect(self._on_tool_clicked)
            lay.addWidget(it)
            self._tool_items[key] = it

        lay.addStretch(1)
        self._scroll.setWidget(self._inner)
        outer.addWidget(self._scroll, 1)

        footer = QWidget(self)
        footer.setObjectName("modernNavFooter")
        footer.setAttribute(Qt.WA_StyledBackground, True)
        f_lay = QVBoxLayout(footer)
        f_lay.setContentsMargins(dp(12), dp(8), dp(10), dp(10))
        f_lay.setSpacing(0)
        self.settings_item = _NavItemWidget("tool_settings", "设置", "settings", footer)
        self.settings_item.clicked.connect(lambda _k: self.settingsTriggered.emit())
        f_lay.addWidget(self.settings_item)
        outer.addWidget(footer)

    def set_compact(self, compact):
        if compact == getattr(self, "_compact", False):
            return
        self._compact = compact
        self.setFixedWidth(dp(78 if compact else SIZES["sidebar_w"]))
        for label in self._group_titles:
            label.setVisible(not compact)
        for item in [*self._page_items.values(), *self._tool_items.values(), self.settings_item]:
            item._text_lbl.setVisible(not compact)
            item.setToolTip(item._text_lbl.text() if compact else "")
            item.set_badge(item._badge_count)
        self._inner.layout().activate()
        if self._active_key in self._page_items:
            self._inner.move_indicator_to(self._page_items[self._active_key], animate=False)

    def _on_page_clicked(self, key):
        self.set_active(key, animate=True)
        self.pageSelected.emit(key)

    def _on_tool_clicked(self, key):
        self.toolTriggered.emit(key)

    def set_active(self, key, animate=True):
        if key not in self._page_items:
            return
        self._active_key = key
        for k, it in self._page_items.items():
            it.set_selected(k == key)
        self._inner.move_indicator_to(self._page_items[key], animate=animate)

    def active_key(self):
        return self._active_key

    def set_task_badge(self, count):
        it = self._tool_items.get("tool_task")
        if it is not None:
            it.set_badge(count)

    def showEvent(self, event):
        super().showEvent(event)
        if self._active_key in self._page_items:
            self._inner.move_indicator_to(self._page_items[self._active_key], animate=False)
