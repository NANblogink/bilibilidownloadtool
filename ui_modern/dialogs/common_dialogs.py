# -*- coding: utf-8 -*-
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..components.buttons import ModernButton
from ..components.inputs import ModernLineEdit, ModernTextEdit
from ..components.selection import ModernCheckBox
from ..components.window_chrome import ModernDialogBase
from ..icons import svg_pixmap
from ..theme import COLORS, dp, make_font


class ModernMessageDialog(ModernDialogBase):
    _TONES = {
        "info": ("info", COLORS["brand"], COLORS["brand_soft"]),
        "success": ("check_circle", COLORS["success"], COLORS["success_soft"]),
        "warning": ("alert", COLORS["warning"], COLORS["warning_soft"]),
        "error": ("x_circle", COLORS["danger"], COLORS["danger_soft"]),
        "danger": ("alert", COLORS["danger"], COLORS["danger_soft"]),
    }

    def __init__(
        self,
        title,
        message,
        detail="",
        tone="info",
        confirm_text="确定",
        cancel_text=None,
        danger_confirm=False,
        checkbox_text=None,
        checkbox_default=False,
        parent=None,
    ):
        super().__init__(title=title, icon_name=self._TONES.get(tone, self._TONES["info"])[0], resizable=False, parent=parent)
        self.setMinimumWidth(dp(420))
        self.setMaximumWidth(dp(540))

        icon_name, accent, soft_bg = self._TONES.get(tone, self._TONES["info"])

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(dp(14))

        ic_box = QLabel(self.body_widget)
        ic_box.setFixedSize(dp(42), dp(42))
        ic_box.setAlignment(Qt.AlignCenter)
        ic_box.setStyleSheet(f"background-color: {soft_bg}; border-radius: {dp(10)}px;")
        ic_box.setPixmap(svg_pixmap(icon_name, size=22, color=accent))
        row.addWidget(ic_box, 0, Qt.AlignTop)

        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(dp(6))

        msg_lbl = QLabel(str(message), self.body_widget)
        msg_lbl.setFont(make_font("card_title", px=14.5))
        msg_lbl.setStyleSheet(f"color: {COLORS['text_primary']};")
        msg_lbl.setWordWrap(True)
        col.addWidget(msg_lbl)

        if detail:
            det_lbl = QLabel(str(detail), self.body_widget)
            det_lbl.setFont(make_font("caption"))
            det_lbl.setStyleSheet(f"color: {COLORS['text_secondary']};")
            det_lbl.setWordWrap(True)
            col.addWidget(det_lbl)

        self.extra_checkbox = None
        if checkbox_text:
            col.addSpacing(dp(4))
            self.extra_checkbox = ModernCheckBox(checkbox_text, checked=checkbox_default, parent=self.body_widget)
            col.addWidget(self.extra_checkbox)

        row.addLayout(col, 1)
        self.body_layout.addLayout(row)

        fl = self.show_footer()
        fl.addStretch(1)
        if cancel_text:
            self.cancel_btn = ModernButton(cancel_text, role="secondary", parent=self.footer_widget)
            self.cancel_btn.clicked.connect(self.reject)
            fl.addWidget(self.cancel_btn)

        role = "danger-solid" if danger_confirm else "primary"
        self.confirm_btn = ModernButton(confirm_text, role=role, parent=self.footer_widget)
        self.confirm_btn.clicked.connect(self.accept)
        fl.addWidget(self.confirm_btn)

        self.adjustSize()

    def is_extra_checked(self):
        return bool(self.extra_checkbox and self.extra_checkbox.isChecked())


class ModernInputDialog(ModernDialogBase):
    def __init__(self, title, prompt="", initial_text="", placeholder="", multiline=False, confirm_text="确定", parent=None):
        super().__init__(title=title, icon_name="terminal", resizable=multiline, parent=parent)
        self.setMinimumWidth(dp(460))
        if multiline:
            self.resize(dp(540), dp(360))

        if prompt:
            lbl = QLabel(prompt, self.body_widget)
            lbl.setFont(make_font("caption"))
            lbl.setStyleSheet(f"color: {COLORS['text_secondary']};")
            lbl.setWordWrap(True)
            self.body_layout.addWidget(lbl)

        self._multiline = multiline
        if multiline:
            self.input_widget = ModernTextEdit(placeholder=placeholder, parent=self.body_widget)
            if initial_text:
                self.input_widget.setPlainText(initial_text)
            self.body_layout.addWidget(self.input_widget, 1)
        else:
            self.input_widget = ModernLineEdit(placeholder=placeholder, parent=self.body_widget)
            if initial_text:
                self.input_widget.setText(initial_text)
            self.input_widget.returnPressed.connect(self.accept)
            self.body_layout.addWidget(self.input_widget)

        fl = self.show_footer()
        fl.addStretch(1)
        c_btn = ModernButton("取消", role="secondary", parent=self.footer_widget)
        c_btn.clicked.connect(self.reject)
        fl.addWidget(c_btn)
        ok_btn = ModernButton(confirm_text, role="primary", parent=self.footer_widget)
        ok_btn.clicked.connect(self.accept)
        fl.addWidget(ok_btn)
        if not multiline:
            self.adjustSize()

    def value(self):
        if self._multiline:
            return self.input_widget.toPlainText()
        return self.input_widget.text()


def show_info(parent, title, message, detail=""):
    dlg = ModernMessageDialog(title, message, detail=detail, tone="info", confirm_text="知道了", parent=parent)
    dlg.exec_()


def show_warning(parent, title, message, detail=""):
    dlg = ModernMessageDialog(title, message, detail=detail, tone="warning", confirm_text="知道了", parent=parent)
    dlg.exec_()


def show_error(parent, title, message, detail=""):
    dlg = ModernMessageDialog(title, message, detail=detail, tone="error", confirm_text="知道了", parent=parent)
    dlg.exec_()


def ask_confirm(parent, title, message, detail="", confirm_text="确定", cancel_text="取消", danger=False):
    dlg = ModernMessageDialog(
        title,
        message,
        detail=detail,
        tone="danger" if danger else "warning",
        confirm_text=confirm_text,
        cancel_text=cancel_text,
        danger_confirm=danger,
        parent=parent,
    )
    return dlg.exec_() == ModernDialogBase.Accepted


def ask_delete_with_files(parent, title, message, detail="默认仅移除列表记录，不会删除磁盘上的已下载文件。"):
    """Returns (accepted: bool, delete_local_files: bool)."""
    dlg = ModernMessageDialog(
        title,
        message,
        detail=detail,
        tone="danger",
        confirm_text="确认删除",
        cancel_text="取消",
        danger_confirm=True,
        checkbox_text="同时永久删除磁盘上的本地文件（此操作不可撤销）",
        checkbox_default=False,
        parent=parent,
    )
    ok = dlg.exec_() == ModernDialogBase.Accepted
    return ok, dlg.is_extra_checked()
