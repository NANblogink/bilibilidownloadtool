# -*- coding: utf-8 -*-
import os
from PyQt5.QtCore import QSize, Qt, pyqtSignal
from PyQt5.QtGui import QCursor
from PyQt5.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QSizePolicy,
    QSpinBox,
    QDoubleSpinBox,
    QWidget,
)

from ..icons import svg_icon, svg_pixmap
from ..theme import COLORS, SIZES, dp, make_font
from .buttons import IconButton, ModernButton


class ModernLineEdit(QLineEdit):
    def __init__(self, placeholder="", height=None, compact=False, parent=None):
        super().__init__(parent)
        if placeholder:
            self.setPlaceholderText(placeholder)
        if compact:
            self.setProperty("compact", "true")
        h = height if height is not None else (SIZES["btn_compact_h"] if compact else SIZES["input_h"])
        self.setFixedHeight(dp(h))
        self.setFont(make_font("input", px=13 if compact else 14))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)


class SearchInput(QWidget):
    textChanged = pyqtSignal(str)
    returnPressed = pyqtSignal()

    def __init__(self, placeholder="搜索...", height=None, compact=False, parent=None):
        super().__init__(parent)
        h = height if height is not None else (SIZES["btn_compact_h"] if compact else SIZES["input_h"])
        self._h = dp(h)
        self._focused = False
        self._hovered = False
        self.setFixedHeight(self._h)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("modernSearchWrap")

        lay = QHBoxLayout(self)
        lay.setContentsMargins(dp(10), 0, dp(6), 0)
        lay.setSpacing(dp(6))

        self._icon = QLabel(self)
        self._icon.setPixmap(svg_pixmap("search", size=15, color=COLORS["text_muted"]))
        self._icon.setFixedSize(dp(16), dp(16))
        self._icon.setAlignment(Qt.AlignCenter)
        lay.addWidget(self._icon)

        self.edit = QLineEdit(self)
        self.edit.setPlaceholderText(placeholder)
        self.edit.setFont(make_font("input", px=13 if compact else 14))
        self.edit.setStyleSheet(
            "QLineEdit { border: none; background: transparent; padding: 0px; }"
            "QLineEdit:focus { border: none; background: transparent; }"
        )
        self.edit.textChanged.connect(self._on_text_changed)
        self.edit.returnPressed.connect(self.returnPressed.emit)
        self.edit.installEventFilter(self)
        lay.addWidget(self.edit, 1)

        self._clear_btn = IconButton("x", tooltip="清空", size=22, icon_size=13, color=COLORS["text_muted"], parent=self)
        self._clear_btn.setVisible(False)
        self._clear_btn.clicked.connect(self.clear)
        lay.addWidget(self._clear_btn)

        self._apply_border()

    def _apply_border(self):
        if not self.isEnabled():
            bg, bd, bw = COLORS["disabled_bg"], COLORS["divider"], 1
        elif self._focused:
            bg, bd, bw = "#FFFFFF", COLORS["brand"], 1.5
        elif self._hovered:
            bg, bd, bw = "#FFFFFF", COLORS["brand_border"], 1
        else:
            bg, bd, bw = "#FFFFFF", COLORS["border"], 1
        r = dp(6 if self._h <= dp(32) else 8)
        self.setStyleSheet(
            f"QWidget#modernSearchWrap {{ background-color: {bg}; border: {bw}px solid {bd}; border-radius: {r}px; }}"
        )

    def eventFilter(self, obj, event):
        if obj is self.edit:
            t = event.type()
            if t == event.FocusIn:
                self._focused = True
                self._apply_border()
            elif t == event.FocusOut:
                self._focused = False
                self._apply_border()
        return super().eventFilter(obj, event)

    def enterEvent(self, event):
        self._hovered = True
        self._apply_border()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self._apply_border()
        super().leaveEvent(event)

    def _on_text_changed(self, text):
        self._clear_btn.setVisible(bool(text))
        self.textChanged.emit(text)

    def text(self):
        return self.edit.text()

    def setText(self, text):
        self.edit.setText(text)

    def clear(self):
        self.edit.clear()

    def setPlaceholderText(self, text):
        self.edit.setPlaceholderText(text)

    def setEnabled(self, enabled):
        super().setEnabled(enabled)
        self.edit.setEnabled(enabled)
        self._clear_btn.setEnabled(enabled)
        if not enabled:
            self._clear_btn.setVisible(False)
        else:
            self._clear_btn.setVisible(bool(self.edit.text()))
        self._apply_border()


class PathPicker(QWidget):
    pathChanged = pyqtSignal(str)

    def __init__(
        self,
        path="",
        placeholder="选择保存目录...",
        mode="dir",
        file_filter="所有文件 (*)",
        button_text="浏览",
        height=None,
        parent=None,
    ):
        super().__init__(parent)
        self._mode = mode
        self._file_filter = file_filter
        h = height or SIZES["input_h"]
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(dp(8))

        self.edit = ModernLineEdit(placeholder=placeholder, height=h, parent=self)
        if path:
            self.edit.setText(path)
        self.edit.textChanged.connect(self.pathChanged.emit)
        lay.addWidget(self.edit, 1)

        self.browse_btn = ModernButton(button_text, role="secondary", icon_name="folder", height=h, parent=self)
        self.browse_btn.clicked.connect(self._browse)
        lay.addWidget(self.browse_btn)

    def _browse(self):
        cur = self.edit.text().strip()
        start_dir = cur if os.path.isdir(cur) else (os.path.dirname(cur) if os.path.isfile(cur) else "")
        if self._mode == "dir":
            chosen = QFileDialog.getExistingDirectory(self, "选择目录", start_dir)
        elif self._mode == "open_file":
            chosen, _ = QFileDialog.getOpenFileName(self, "选择文件", start_dir, self._file_filter)
        else:
            chosen, _ = QFileDialog.getSaveFileName(self, "保存文件", start_dir, self._file_filter)
        if chosen:
            self.edit.setText(os.path.normpath(chosen))

    def text(self):
        return self.edit.text().strip()

    def setText(self, text):
        self.edit.setText(text or "")

    def setEnabled(self, enabled):
        super().setEnabled(enabled)
        self.edit.setEnabled(enabled)
        self.browse_btn.setEnabled(enabled)


class ModernSpinBox(QSpinBox):
    """Clean spinbox with wheel-guard when unfocused and no broken native arrows."""

    def __init__(self, minimum=0, maximum=99999, special_zero=None, height=None, parent=None):
        super().__init__(parent)
        self.setRange(minimum, maximum)
        if special_zero is not None:
            self.setSpecialValueText(special_zero)
        self.setButtonSymbols(QSpinBox.NoButtons)
        self.setFixedHeight(dp(height or SIZES["input_h"]))
        self.setFont(make_font("input"))
        self.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.setFocusPolicy(Qt.StrongFocus)

    def wheelEvent(self, event):
        if not self.hasFocus():
            event.ignore()
            return
        super().wheelEvent(event)


class ModernDoubleSpinBox(QDoubleSpinBox):
    """Clean double spinbox with wheel-guard when unfocused."""

    def __init__(self, minimum=0.0, maximum=100.0, decimals=1, height=None, parent=None):
        super().__init__(parent)
        self.setRange(minimum, maximum)
        self.setDecimals(decimals)
        self.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.setFixedHeight(dp(height or SIZES["input_h"]))
        self.setFont(make_font("input"))
        self.setFocusPolicy(Qt.StrongFocus)

    def wheelEvent(self, event):
        if not self.hasFocus():
            event.ignore()
            return
        super().wheelEvent(event)


class ModernTextEdit(QPlainTextEdit):
    def __init__(self, placeholder="", mono=False, parent=None):
        super().__init__(parent)
        if placeholder:
            self.setPlaceholderText(placeholder)
        self.setFont(make_font("body", px=13 if mono else 14, mono=mono))
