# -*- coding: utf-8 -*-
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QAction, QGraphicsDropShadowEffect, QMenu

from ..icons import svg_icon
from ..theme import COLORS, dp, font_stack_css


class ModernMenu(QMenu):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(self.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setStyleSheet(
            f"""
            QMenu {{
                background-color: #FFFFFF;
                border: 1px solid {COLORS["border"]};
                border-radius: {dp(10)}px;
                padding: {dp(6)}px;
                font-family: {font_stack_css()};
                font-size: {dp(13)}px;
                color: {COLORS["text_regular"]};
            }}
            QMenu::item {{
                padding: {dp(7)}px {dp(18)}px {dp(7)}px {dp(12)}px;
                border-radius: {dp(6)}px;
                margin: {dp(1)}px 0px;
                color: {COLORS["text_regular"]};
            }}
            QMenu::item:selected {{
                background-color: {COLORS["brand_soft"]};
                color: {COLORS["brand"]};
            }}
            QMenu::item:disabled {{
                color: {COLORS["disabled_text"]};
            }}
            QMenu::separator {{
                height: 1px;
                background-color: {COLORS["divider"]};
                margin: {dp(5)}px {dp(8)}px;
            }}
            QMenu::icon {{
                padding-left: {dp(4)}px;
            }}
            """
        )

    def add_modern_action(self, text, callback=None, icon_name=None, danger=False, enabled=True):
        act = QAction(text, self)
        if icon_name:
            col = COLORS["danger"] if danger else COLORS["text_secondary"]
            act.setIcon(svg_icon(icon_name, size=15, color=col))
        act.setEnabled(bool(enabled))
        if callback is not None:
            act.triggered.connect(callback)
        self.addAction(act)
        return act
