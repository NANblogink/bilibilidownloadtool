# -*- coding: utf-8 -*-
from PyQt5.QtCore import QSize, Qt
from PyQt5.QtGui import QCursor
from PyQt5.QtWidgets import QPushButton, QSizePolicy

from ..icons import svg_icon
from ..theme import COLORS, SIZES, dp, make_font


class ModernButton(QPushButton):
    def __init__(
        self,
        text="",
        role="secondary",
        icon_name=None,
        compact=False,
        height=None,
        parent=None,
    ):
        super().__init__(text, parent)
        self._role = role
        self._icon_name = icon_name
        self._compact = compact
        self._orig_text = text
        self._orig_icon = icon_name
        self._loading = False

        self.setProperty("role", role)
        self.setProperty("loading", "false")
        if compact:
            self.setProperty("compact", "true")
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFont(make_font("button", px=13 if compact else 14))

        if height is None:
            if compact:
                h = SIZES["btn_compact_h"]
            elif role == "primary":
                h = SIZES["btn_primary_h"]
            else:
                h = SIZES["btn_h"]
        else:
            h = height
        self.setFixedHeight(dp(h))
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

        if icon_name:
            self.set_icon(icon_name)

    def _icon_color(self):
        if self._loading and self._role in ("primary", "danger-solid"):
            return "#FFFFFF"
        if not self.isEnabled():
            if self._role == "primary":
                return COLORS["primary_disabled_text"]
            return COLORS["disabled_text"]
        if self._role in ("primary", "danger-solid"):
            return "#FFFFFF"
        if self._role == "danger":
            return COLORS["danger"]
        return COLORS["text_regular"]

    def set_icon(self, icon_name, size=None):
        self._icon_name = icon_name
        if not self._loading:
            self._orig_icon = icon_name
        if not icon_name:
            self.setIcon(svg_icon("info", 1, "transparent"))
            self.setIconSize(QSize(0, 0))
            return
        sz = size or (14 if self._compact else 16)
        self.setIcon(svg_icon(icon_name, size=sz, color=self._icon_color()))
        self.setIconSize(QSize(dp(sz), dp(sz)))

    def _repolish(self):
        st = self.style()
        if st is not None:
            st.unpolish(self)
            st.polish(self)
        self.update()

    def setEnabled(self, enabled):
        super().setEnabled(enabled)
        if self._icon_name:
            self.set_icon(self._icon_name)
        self.update()

    def set_role(self, role):
        self._role = role
        self.setProperty("role", role)
        self._repolish()
        if self._icon_name:
            self.set_icon(self._icon_name)

    def is_loading(self):
        return self._loading

    def set_loading(self, loading, loading_text="正在处理...", restore_enabled=True):
        want = bool(loading)
        if want:
            if not self._loading:
                self._orig_text = self.text()
                self._orig_icon = self._icon_name
            self._loading = True
            self.setProperty("loading", "true")
            self.setText(loading_text)
            self.set_icon("refresh")
            self.setEnabled(False)
            self._repolish()
        else:
            was_loading = self._loading
            self._loading = False
            self.setProperty("loading", "false")
            if was_loading:
                self.setText(self._orig_text)
                self.set_icon(self._orig_icon)
            self.setEnabled(bool(restore_enabled))
            self._repolish()


class IconButton(QPushButton):
    def __init__(self, icon_name, tooltip="", size=32, icon_size=16, color=None, parent=None):
        super().__init__("", parent)
        self._icon_name = icon_name
        self._icon_size = icon_size
        self._icon_color = color or COLORS["text_secondary"]
        self.setProperty("role", "icon")
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFixedSize(dp(size), dp(size))
        if tooltip:
            self.setToolTip(tooltip)
        self._refresh_icon()

    def _refresh_icon(self):
        c = COLORS["disabled_text"] if not self.isEnabled() else self._icon_color
        self.setIcon(svg_icon(self._icon_name, size=self._icon_size, color=c))
        self.setIconSize(QSize(dp(self._icon_size), dp(self._icon_size)))

    def set_icon(self, icon_name, color=None):
        self._icon_name = icon_name
        if color is not None:
            self._icon_color = color
        self._refresh_icon()

    def setEnabled(self, enabled):
        super().setEnabled(enabled)
        self._refresh_icon()
