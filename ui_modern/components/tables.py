# -*- coding: utf-8 -*-
import os
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QCursor
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QListWidget,
    QSizePolicy,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from ..icons import svg_pixmap
from ..theme import COLORS, SIZES, dp, make_font


class ModernTableWidget(QTableWidget):
    def __init__(self, columns=None, parent=None):
        super().__init__(parent)
        self.setAlternatingRowColors(False)
        self.setShowGrid(False)
        self.setFocusPolicy(Qt.NoFocus)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(dp(SIZES["table_row_h"]))
        self.horizontalHeader().setHighlightSections(False)
        self.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.setFont(make_font("body", px=13.5))
        if columns:
            self.setColumnCount(len(columns))
            self.setHorizontalHeaderLabels(columns)


class ModernListWidget(QListWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSpacing(dp(2))
        self.setFont(make_font("body"))


class FileDropZone(QWidget):
    filesDropped = pyqtSignal(list)
    clicked = pyqtSignal()

    def __init__(self, title="拖放文件到此处", subtitle="或点击选择本地文件", accept_exts=None, parent=None):
        super().__init__(parent)
        self._exts = tuple(e.lower() for e in (accept_exts or ()))
        self._drag_over = False
        self.setAcceptDrops(True)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("modernDropZone")
        self.setMinimumHeight(dp(104))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignVCenter)
        lay.setContentsMargins(dp(14), dp(12), dp(14), dp(12))
        lay.setSpacing(dp(5))

        self._icon = QLabel(self)
        self._icon.setPixmap(svg_pixmap("upload", size=22, color=COLORS["brand"]))
        self._icon.setAlignment(Qt.AlignCenter)
        lay.addWidget(self._icon)

        self._title = QLabel(title, self)
        self._title.setFont(make_font("button", px=13.5))
        self._title.setAlignment(Qt.AlignCenter)
        self._title.setStyleSheet(f"color: {COLORS['text_primary']};")
        lay.addWidget(self._title)

        self._sub = QLabel(subtitle, self)
        self._sub.setFont(make_font("small"))
        self._sub.setAlignment(Qt.AlignCenter)
        self._sub.setWordWrap(True)
        self._sub.setStyleSheet(f"color: {COLORS['text_secondary']};")
        lay.addWidget(self._sub)

        self._apply_style()

    def _apply_style(self):
        if self._drag_over:
            bg, bd = COLORS["brand_soft"], COLORS["brand"]
        else:
            bg, bd = COLORS["surface_alt"], COLORS["border_strong"]
        self.setStyleSheet(
            f"QWidget#modernDropZone {{ background-color: {bg}; border: 1.5px dashed {bd}; border-radius: {dp(10)}px; }}"
        )

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            self._drag_over = True
            self._apply_style()
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragLeaveEvent(self, event):
        self._drag_over = False
        self._apply_style()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self._drag_over = False
        self._apply_style()
        paths = []
        for u in event.mimeData().urls():
            p = u.toLocalFile()
            if p and os.path.isfile(p):
                if not self._exts or os.path.splitext(p)[1].lower() in self._exts:
                    paths.append(p)
        if paths:
            self.filesDropped.emit(paths)
        event.acceptProposedAction()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)
