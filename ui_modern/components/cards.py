# -*- coding: utf-8 -*-
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ..theme import COLORS, dp, make_font


class Divider(QFrame):
    def __init__(self, vertical=False, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.NoFrame)
        if vertical:
            self.setFixedWidth(1)
            self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        else:
            self.setFixedHeight(1)
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setStyleSheet(f"background-color: {COLORS['divider']}; border: none;")


class ModernCard(QWidget):
    def __init__(self, padding=16, spacing=12, subtle=False, parent=None):
        super().__init__(parent)
        self.setObjectName("modernSubCard" if subtle else "modernCard")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self._lay = QVBoxLayout(self)
        p = dp(padding)
        self._lay.setContentsMargins(p, p, p, p)
        self._lay.setSpacing(dp(spacing))

    def content_layout(self):
        return self._lay


class SectionHeader(QWidget):
    def __init__(self, title, subtitle="", right_widget=None, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(dp(8))

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(dp(2))

        self.title_label = QLabel(title, self)
        self.title_label.setFont(make_font("card_title"))
        self.title_label.setStyleSheet(f"color: {COLORS['text_primary']};")
        left.addWidget(self.title_label)

        self.subtitle_label = QLabel(subtitle, self)
        self.subtitle_label.setFont(make_font("caption"))
        self.subtitle_label.setStyleSheet(f"color: {COLORS['text_secondary']};")
        self.subtitle_label.setWordWrap(True)
        self.subtitle_label.setVisible(bool(subtitle))
        left.addWidget(self.subtitle_label)

        lay.addLayout(left, 1)
        if right_widget is not None:
            lay.addWidget(right_widget)

    def set_title(self, title):
        self.title_label.setText(title)

    def set_subtitle(self, subtitle):
        self.subtitle_label.setText(subtitle)
        self.subtitle_label.setVisible(bool(subtitle))


class StatusPill(QLabel):
    _TONES = {
        "neutral": ("#F2F4F7", "#475467", "#E4E7EC"),
        "brand": ("#E8F3FF", "#1677FF", "#B7DAFF"),
        "success": ("#ECFDF3", "#16A34A", "#ABEFC6"),
        "warning": ("#FFFAEB", "#D97706", "#FEDF89"),
        "danger": ("#FEF2F2", "#DC2626", "#FECACA"),
        "pink": ("#FFF0F5", "#D6336C", "#FFD6E7"),
    }

    def __init__(self, text="", tone="neutral", parent=None):
        super().__init__(text, parent)
        self.setFont(make_font("small", weight=60))
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.set_tone(tone)

    def set_tone(self, tone):
        bg, fg, bd = self._TONES.get(tone, self._TONES["neutral"])
        self.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border: 1px solid {bd};"
            f" border-radius: {dp(10)}px; padding: {dp(2)}px {dp(9)}px;"
        )
