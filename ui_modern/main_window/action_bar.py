# -*- coding: utf-8 -*-
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ..animations import SmoothProgressBar
from ..components.buttons import ModernButton
from ..components.cards import StatusPill
from ..theme import COLORS, dp, make_font


class ContextualActionBar(QWidget):
    downloadAllInOneClicked = pyqtSignal()
    downloadFullVideoClicked = pyqtSignal()
    downloadVideoOnlyClicked = pyqtSignal()
    downloadAudioOnlyClicked = pyqtSignal()
    cancelDownloadClicked = pyqtSignal()
    downloadDanmakuClicked = pyqtSignal()
    selectDanmakuClicked = pyqtSignal()
    saveCoverClicked = pyqtSignal()
    batchCoverClicked = pyqtSignal()
    openTaskManagerClicked = pyqtSignal()

    _BAR_PAGES = ("all_in_one", "video", "danmaku", "cover")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("modernActionBar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self._page_key = "video"
        self._active_bg_tasks = 0
        self._downloading = False
        self._progress_val = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(dp(20), dp(10), dp(20), dp(12))
        root.setSpacing(dp(8))

        self.progress_bar = SmoothProgressBar(self)
        self.progress_bar.setFixedHeight(dp(4))
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        root.addWidget(self.progress_bar)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(dp(10))

        self.status_label = QLabel("就绪 — 请在上方输入链接并解析", self)
        self.status_label.setFont(make_font("caption"))
        self.status_label.setStyleSheet(f"color: {COLORS['text_secondary']};")
        self.status_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.status_label.setWordWrap(False)
        self.status_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._actions = row
        row.addWidget(self.status_label, 1)

        self.bg_task_btn = ModernButton("后台任务进行中", role="subtle", icon_name="tasks", compact=True, parent=self)
        self.bg_task_btn.setVisible(False)
        self.bg_task_btn.clicked.connect(self.openTaskManagerClicked.emit)
        row.addWidget(self.bg_task_btn)

        self.all_download_btn = ModernButton("开始综合下载", role="primary", icon_name="download", parent=self)
        self.all_download_btn.setEnabled(False)
        self.all_download_btn.clicked.connect(self.downloadAllInOneClicked.emit)
        row.addWidget(self.all_download_btn)

        self.download_btn = ModernButton("下载完整视频", role="primary", icon_name="download", parent=self)
        self.download_btn.setEnabled(False)
        self.download_btn.clicked.connect(self.downloadFullVideoClicked.emit)
        row.addWidget(self.download_btn)

        self.download_video_btn = ModernButton("仅下载画面", role="secondary", parent=self)
        self.download_video_btn.setEnabled(False)
        self.download_video_btn.clicked.connect(self.downloadVideoOnlyClicked.emit)
        row.addWidget(self.download_video_btn)

        self.download_audio_btn = ModernButton("仅下载音频", role="secondary", parent=self)
        self.download_audio_btn.setEnabled(False)
        self.download_audio_btn.clicked.connect(self.downloadAudioOnlyClicked.emit)
        row.addWidget(self.download_audio_btn)

        self.cancel_btn = ModernButton("取消", role="danger", parent=self)
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self.cancelDownloadClicked.emit)
        row.addWidget(self.cancel_btn)

        self.select_dm_btn = ModernButton("筛选弹幕", role="secondary", icon_name="sliders", parent=self)
        self.select_dm_btn.setEnabled(False)
        self.select_dm_btn.clicked.connect(self.selectDanmakuClicked.emit)
        row.addWidget(self.select_dm_btn)

        self.download_dm_btn = ModernButton("下载弹幕", role="primary", icon_name="download", parent=self)
        self.download_dm_btn.setEnabled(False)
        self.download_dm_btn.clicked.connect(self.downloadDanmakuClicked.emit)
        row.addWidget(self.download_dm_btn)

        self.batch_cover_btn = ModernButton("批量下载封面", role="secondary", icon_name="download", parent=self)
        self.batch_cover_btn.setEnabled(False)
        self.batch_cover_btn.clicked.connect(self.batchCoverClicked.emit)
        row.addWidget(self.batch_cover_btn)

        self.save_cover_btn = ModernButton("保存当前封面", role="primary", icon_name="image", parent=self)
        self.save_cover_btn.setEnabled(False)
        self.save_cover_btn.clicked.connect(self.saveCoverClicked.emit)
        row.addWidget(self.save_cover_btn)

        root.addLayout(row)
        self.set_page("video")

    def set_compact(self, compact):
        if compact == getattr(self, "_compact", False):
            return
        self._compact = compact
        self._actions.setSpacing(dp(6 if compact else 10))
        if compact:
            self._actions.removeWidget(self.status_label)
            self.layout().insertWidget(1, self.status_label)
        else:
            self.layout().removeWidget(self.status_label)
            self._actions.insertWidget(0, self.status_label, 1)

    def set_page(self, page_key):
        self._page_key = page_key
        is_all = page_key == "all_in_one"
        is_vid = page_key == "video"
        is_dm = page_key == "danmaku"
        is_cov = page_key == "cover"

        self.all_download_btn.setVisible(is_all)
        self.download_btn.setVisible(is_vid)
        self.download_video_btn.setVisible(is_vid)
        self.download_audio_btn.setVisible(is_vid)
        self.cancel_btn.setVisible(is_all or is_vid)
        self.select_dm_btn.setVisible(is_dm)
        self.download_dm_btn.setVisible(is_dm)
        self.batch_cover_btn.setVisible(is_cov)
        self.save_cover_btn.setVisible(is_cov)

        self._update_bar_visibility()

    def set_background_task_count(self, count):
        self._active_bg_tasks = max(0, int(count or 0))
        if self._active_bg_tasks > 0:
            self.bg_task_btn.setText(f"后台任务 ({self._active_bg_tasks})")
            self.bg_task_btn.setVisible(True)
        else:
            self.bg_task_btn.setVisible(False)
        self._update_bar_visibility()

    def _update_bar_visibility(self):
        needs_bar = (self._page_key in self._BAR_PAGES) or (self._active_bg_tasks > 0)
        self.setVisible(needs_bar)
        has_active_progress = self._downloading or (0 < self._progress_val < 100) or (self._active_bg_tasks > 0)
        show_progress = has_active_progress and ((self._page_key in ("all_in_one", "video")) or (self._active_bg_tasks > 0))
        self.progress_bar.setVisible(show_progress)

    def set_status(self, text):
        self.status_label.setText(str(text or ""))
        self.status_label.setToolTip(self.status_label.text())

    def set_progress(self, value, message=None):
        val = max(0, min(100, float(value)))
        self._progress_val = val
        self.progress_bar.setValueSmooth(round(val * 10))
        if message is not None:
            self.set_status(message)
        self._update_bar_visibility()

    def set_video_actions_enabled(self, enabled, has_video=None, has_audio=None):
        en = bool(enabled)
        hv = en if has_video is None else (en and bool(has_video))
        ha = en if has_audio is None else (en and bool(has_audio))
        self.all_download_btn.setEnabled(en)
        self.download_btn.setEnabled(hv)
        self.download_video_btn.setEnabled(hv)
        self.download_audio_btn.setEnabled(ha)

    def set_danmaku_actions_enabled(self, enabled):
        en = bool(enabled)
        self.select_dm_btn.setEnabled(en)
        self.download_dm_btn.setEnabled(en)

    def set_cover_actions_enabled(self, single_enabled, batch_enabled=False):
        self.save_cover_btn.setEnabled(bool(single_enabled))
        self.batch_cover_btn.setEnabled(bool(batch_enabled))

    def set_downloading(self, active):
        self._downloading = bool(active)
        self.cancel_btn.setEnabled(self._downloading)
        if not self._downloading and self._progress_val >= 100:
            self._progress_val = 0
        self._update_bar_visibility()
