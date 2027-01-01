# -*- coding: utf-8 -*-
import os
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..adapters.business import open_path_in_explorer
from ..animations import SmoothProgressBar
from ..components.buttons import ModernButton
from ..components.cards import ModernCard, StatusPill
from ..components.window_chrome import ModernFramelessWindow
from ..theme import COLORS, dp, make_font


class _EpisodeProgressRow(QFrame):
    def __init__(self, ep_name, tooltip="", parent=None):
        super().__init__(parent)
        self.setObjectName("modernEpProgRow")
        self.setStyleSheet(
            f"QFrame#modernEpProgRow {{ background-color: #FFFFFF; border: 1px solid {COLORS['border']}; border-radius: {dp(8)}px; }}"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(dp(12), dp(8), dp(12), dp(8))
        lay.setSpacing(dp(6))

        top = QHBoxLayout()
        top.setSpacing(dp(8))
        self.title_lbl = QLabel(ep_name, self)
        self.title_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.title_lbl.setFont(make_font("button", px=13.5))
        self.title_lbl.setStyleSheet(f"color: {COLORS['text_primary']};")
        self.title_lbl.setToolTip(tooltip or ep_name)
        top.addWidget(self.title_lbl, 1)

        self.pill = StatusPill("等待中", tone="neutral", parent=self)
        top.addWidget(self.pill)
        lay.addLayout(top)

        self.bar = SmoothProgressBar(self)
        self.bar.setRange(0, 1000)
        self.bar.setFixedHeight(dp(5))
        lay.addWidget(self.bar)

        self.status_lbl = QLabel("排队准备中...", self)
        self.status_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.status_lbl.setFont(make_font("small"))
        self.status_lbl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        lay.addWidget(self.status_lbl)

    def update_progress(self, pct, status_text):
        val = max(0, min(100, float(pct or 0)))
        self.bar.setValueSmooth(round(val * 10))
        text = str(status_text or f"{val:.1f}%")
        if text.startswith("__CHUNKS__"):
            text = text.partition("__ ")[2]
        self.status_lbl.setText(text)
        self.status_lbl.setToolTip(text)
        if val >= 100:
            self.pill.setText("已完成")
            self.pill.set_tone("success")
        else:
            self.pill.setText(f"{val:.1f}%")
            self.pill.set_tone("brand")

    def mark_finished(self, ok, msg):
        if ok:
            self.bar.setValueSmooth(1000)
            self.pill.setText("已完成")
            self.pill.set_tone("success")
            self.status_lbl.setText(str(msg or "下载完成"))
        else:
            self.pill.setText("失败")
            self.pill.set_tone("danger")
            self.status_lbl.setText(str(msg or "下载失败"))


class ModernBatchDownloadWindow(ModernFramelessWindow):
    cancelAllRequested = pyqtSignal()
    windowClosed = pyqtSignal()

    def __init__(self, title="下载进度", save_path="", parent=None):
        super().__init__(title=f"下载进度 — {title}", icon_name="download", show_header=True, parent=parent)
        self._save_path = save_path
        self._rows = {}  # (task_id, ep_idx) -> _EpisodeProgressRow
        self.resize(dp(640), dp(440))
        self.setMinimumSize(dp(500), dp(320))

        body = QWidget(self)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(dp(16), dp(14), dp(16), dp(14))
        lay.setSpacing(dp(10))

        top = QHBoxLayout()
        self.summary_lbl = QLabel("正在初始化下载队列...", body)
        self.summary_lbl.setFont(make_font("caption"))
        self.summary_lbl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        top.addWidget(self.summary_lbl, 1)
        lay.addLayout(top)

        self._scroll = QScrollArea(body)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._host = QWidget()
        self._list_lay = QVBoxLayout(self._host)
        self._list_lay.setContentsMargins(0, 0, dp(4), 0)
        self._list_lay.setSpacing(dp(8))
        self._list_lay.addStretch(1)
        self._scroll.setWidget(self._host)
        lay.addWidget(self._scroll, 1)

        brow = QHBoxLayout()
        brow.setSpacing(dp(8))
        self.open_btn = ModernButton("打开保存目录", role="secondary", icon_name="folder_open", parent=body)
        self.open_btn.clicked.connect(self._open_dir)
        brow.addWidget(self.open_btn)
        brow.addStretch(1)
        self.cancel_btn = ModernButton("取消全部", role="danger", parent=body)
        self.cancel_btn.clicked.connect(self.cancelAllRequested.emit)
        brow.addWidget(self.cancel_btn)
        self.close_btn = ModernButton("后台运行", role="primary", parent=body)
        self.close_btn.clicked.connect(self.hide)
        brow.addWidget(self.close_btn)
        lay.addLayout(brow)

        self.root_layout().addWidget(body, 1)

    def set_save_path(self, path):
        if path:
            self._save_path = path

    def add_episode(self, task_id, ep_idx, ep_name, tooltip=""):
        key = (str(task_id), int(ep_idx))
        if key in self._rows:
            return
        row = _EpisodeProgressRow(ep_name, tooltip=tooltip, parent=self._host)
        self._rows[key] = row
        self._list_lay.insertWidget(self._list_lay.count() - 1, row)
        self.summary_lbl.setText(f"队列共 {len(self._rows)} 项任务")

    def update_episode_progress(self, task_id, ep_idx, progress, status):
        row = self._rows.get((str(task_id), int(ep_idx)))
        if row is not None:
            row.update_progress(progress, status)

    def finish_episode(self, task_id, ep_idx, success, message):
        row = self._rows.get((str(task_id), int(ep_idx)))
        if row is not None:
            row.mark_finished(success, message)

    def _open_dir(self):
        if self._save_path and os.path.isdir(self._save_path):
            open_path_in_explorer(self._save_path)

    def closeEvent(self, event):
        self.windowClosed.emit()
        super().closeEvent(event)
