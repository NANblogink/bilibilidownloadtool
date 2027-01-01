# -*- coding: utf-8 -*-
import os
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from core.parse_request import initial_episode_index
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QSizePolicy,
    QStackedWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..adapters.business import extract_episodes_from_info, extract_qualities_from_info
from ..adapters.media_helpers import format_duration, format_episode_name
from ..animations import AnimatedPageStack
from ..components.buttons import ModernButton
from ..components.cards import Divider, ModernCard, SectionHeader, StatusPill
from ..components.combo import ModernComboBox
from ..components.inputs import PathPicker
from ..components.selection import ModernCheckBox
from ..components.states import EmptyStateWidget
from ..components.tables import ModernTableWidget
from ..theme import COLORS, dp, make_font


class AllInOnePage(QWidget):
    savePathChanged = pyqtSignal(str)

    def __init__(self, config=None, parent=None):
        super().__init__(parent)
        self._config = config
        self._video_info = None
        self._episodes = []
        self._checked_indices = set()

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(dp(12))

        card = ModernCard(padding=16, spacing=12, parent=self)
        cl = card.content_layout()

        tb = QHBoxLayout()
        tb.setContentsMargins(0, 0, 0, 0)
        tb.setSpacing(dp(10))

        self.video_check = ModernCheckBox("下载视频", checked=True, parent=card)
        self.video_check.toggled.connect(self._sync_video_enabled)
        tb.addWidget(self.video_check)

        qn_lbl = QLabel("清晰度", card)
        qn_lbl.setFont(make_font("caption"))
        qn_lbl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        tb.addWidget(qn_lbl)

        self.qn_combo = ModernComboBox(placeholder="默认清晰度", compact=True, parent=card)
        self.qn_combo.setFixedWidth(dp(156))
        self.qn_combo.addItem("1080P", 80)
        self.qn_combo.addItem("720P", 64)
        self.qn_combo.addItem("480P", 32)
        self.qn_combo.addItem("360P", 16)
        tb.addWidget(self.qn_combo)

        self.count_pill = StatusPill("未解析", tone="neutral", parent=card)
        tb.addWidget(self.count_pill)

        opts = QHBoxLayout()
        opts.setSpacing(dp(10))
        opts.addStretch(1)

        self.select_all_btn = ModernButton("全选", role="secondary", compact=True, parent=card)
        self.select_all_btn.setEnabled(False)
        self.select_all_btn.clicked.connect(lambda: self._set_all_checked(True))
        opts.addWidget(self.select_all_btn)

        self.deselect_all_btn = ModernButton("取消全选", role="secondary", compact=True, parent=card)
        self.deselect_all_btn.setEnabled(False)
        self.deselect_all_btn.clicked.connect(lambda: self._set_all_checked(False))
        opts.addWidget(self.deselect_all_btn)

        sort_lbl = QLabel("排序", card)
        sort_lbl.setFont(make_font("caption"))
        sort_lbl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        opts.addWidget(sort_lbl)

        self.sort_combo = ModernComboBox(compact=True, parent=card)
        self.sort_combo.setFixedWidth(dp(132))
        self.sort_combo.addItem("默认顺序", "default")
        self.sort_combo.addItem("按时长升序", "dur_asc")
        self.sort_combo.addItem("按时长降序", "dur_desc")
        self.sort_combo.addItem("按标题排序", "title")
        self.sort_combo.setEnabled(False)
        self.sort_combo.currentIndexChanged.connect(self._apply_sort)
        opts.addWidget(self.sort_combo)

        self._toolbar = QVBoxLayout()
        self._toolbar.setContentsMargins(0, 0, 0, 0)
        self._toolbar.setSpacing(dp(8))
        self._toolbar.addLayout(tb)
        self._toolbar.addLayout(opts)
        self._toolbar.setDirection(QVBoxLayout.LeftToRight)
        cl.addLayout(self._toolbar)

        self._stack = AnimatedPageStack(card, duration=190, orientation="vertical", slide_px=8, bg_color=COLORS["card_bg"])
        self._stack.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        self._empty = EmptyStateWidget(
            icon_name="download",
            title="还没有解析视频",
            description="在上方粘贴视频链接或 BV 号并解析，一站式下载视频、弹幕、封面与字幕",
            parent=self._stack,
        )
        self._stack.addWidget(self._empty)

        self.table = ModernTableWidget(["选择", "序号", "分P / 集数标题", "时长"], parent=self._stack)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Fixed)
        hh.setSectionResizeMode(1, QHeaderView.Fixed)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        hh.setSectionResizeMode(3, QHeaderView.Fixed)
        self.table.setColumnWidth(0, dp(56))
        self.table.setColumnWidth(1, dp(64))
        self.table.setColumnWidth(3, dp(88))
        self.table.cellClicked.connect(self._on_cell_clicked)
        self._stack.addWidget(self.table)
        self._stack.setCurrentWidget(self._empty)

        cl.addWidget(self._stack, 1)
        cl.addWidget(Divider(parent=card))

        extra_row = QHBoxLayout()
        extra_row.setContentsMargins(0, 0, 0, 0)
        extra_row.setSpacing(dp(14))

        ex_lbl = QLabel("附加内容", card)
        ex_lbl.setFont(make_font("button", px=13.5))
        ex_lbl.setStyleSheet(f"color: {COLORS['text_regular']};")
        ex_lbl.setFixedWidth(dp(64))
        extra_row.addWidget(ex_lbl)

        auto_dm = bool(config.get_app_setting("auto_download_danmaku", False)) if config else False
        self.danmaku_check = ModernCheckBox("弹幕", checked=auto_dm, parent=card)
        self.danmaku_check.toggled.connect(self._sync_danmaku_fmt)
        extra_row.addWidget(self.danmaku_check)

        fmt_lbl = QLabel("格式", card)
        fmt_lbl.setFont(make_font("caption"))
        fmt_lbl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        extra_row.addWidget(fmt_lbl)

        self.danmaku_fmt_combo = ModernComboBox(compact=True, parent=card)
        self.danmaku_fmt_combo.setFixedWidth(dp(92))
        self.danmaku_fmt_combo.addItem("XML", "XML")
        self.danmaku_fmt_combo.addItem("ASS", "ASS")
        self.danmaku_fmt_combo.addItem("JSON", "JSON")
        self.danmaku_fmt_combo.setEnabled(auto_dm)
        extra_row.addWidget(self.danmaku_fmt_combo)

        extra_row.addSpacing(dp(10))

        auto_cov = bool(config.get_app_setting("auto_download_cover", True)) if config else True
        self.cover_check = ModernCheckBox("封面", checked=auto_cov, parent=card)
        extra_row.addWidget(self.cover_check)

        extra_row.addSpacing(dp(6))

        self.subtitle_check = ModernCheckBox("字幕", checked=False, parent=card)
        extra_row.addWidget(self.subtitle_check)

        extra_row.addStretch(1)
        cl.addLayout(extra_row)

        path_row = QHBoxLayout()
        path_row.setContentsMargins(0, 0, 0, 0)
        path_row.setSpacing(dp(10))

        p_lbl = QLabel("保存路径", card)
        p_lbl.setFont(make_font("button", px=13.5))
        p_lbl.setStyleSheet(f"color: {COLORS['text_regular']};")
        p_lbl.setFixedWidth(dp(64))
        path_row.addWidget(p_lbl)

        default_path = self._resolve_default_path()
        self.path_picker = PathPicker(path=default_path, placeholder="选择下载保存目录...", parent=card)
        self.path_picker.pathChanged.connect(self.savePathChanged.emit)
        path_row.addWidget(self.path_picker, 1)

        cl.addLayout(path_row)
        root.addWidget(card, 1)

    def set_compact(self, compact):
        self._toolbar.setDirection(QVBoxLayout.TopToBottom if compact else QVBoxLayout.LeftToRight)

    def _resolve_default_path(self):
        if self._config:
            p = self._config.get_app_setting("last_save_path") or self._config.get_app_setting("default_save_path")
            if p:
                return p
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return os.path.join(root, "B站下载")

    def _sync_video_enabled(self, checked):
        self.qn_combo.setEnabled(checked)

    def _sync_danmaku_fmt(self, checked):
        self.danmaku_fmt_combo.setEnabled(checked)

    def set_save_path(self, path):
        if path and self.path_picker.text() != path:
            self.path_picker.setText(path)

    def save_path(self):
        return self.path_picker.text()

    def _sync_list_controls(self):
        has_eps = bool(self._episodes)
        self.select_all_btn.setEnabled(has_eps)
        self.deselect_all_btn.setEnabled(has_eps and bool(self._checked_indices))
        self.sort_combo.setEnabled(len(self._episodes) > 1)

    def set_video_info(self, video_info):
        self._video_info = video_info
        if not video_info or not video_info.get("success"):
            self._episodes = []
            self._raw_episodes = []
            self._checked_indices.clear()
            self.table.setRowCount(0)
            self._stack.switch_to(0, animate=True)
            self.count_pill.setText("未解析")
            self.count_pill.set_tone("neutral")
            self._sync_list_controls()
            return

        quals = extract_qualities_from_info(video_info)
        self.qn_combo.blockSignals(True)
        self.qn_combo.clear()
        if quals:
            for qn, desc in quals:
                self.qn_combo.addItem(desc, qn)
        else:
            self.qn_combo.addItem("1080P", 80)
            self.qn_combo.addItem("720P", 64)
            self.qn_combo.addItem("480P", 32)
        if self._config:
            pref = self._config.get_app_setting("default_quality", 0)
            self.qn_combo.setCurrentIndex(max(0, self.qn_combo.findData(pref)))
        self.qn_combo.blockSignals(False)

        self._raw_episodes = extract_episodes_from_info(video_info)
        self._episodes = list(self._raw_episodes)
        linked = initial_episode_index(video_info, self._episodes)
        self._checked_indices = {linked} if linked is not None else set()
        self._render_table()
        if linked is not None:
            QTimer.singleShot(0, lambda: self.table.scrollToItem(self.table.item(linked, 1))
                              if self._video_info is video_info else None)
        self._sync_list_controls()
        self._stack.switch_to(1, animate=True)

    def _apply_sort(self, _idx=0):
        if not getattr(self, "_raw_episodes", None):
            return
        mode = self.sort_combo.currentData()
        eps = list(self._raw_episodes)
        if mode == "dur_asc":
            eps.sort(key=lambda e: int(e.get("duration") or 0))
        elif mode == "dur_desc":
            eps.sort(key=lambda e: int(e.get("duration") or 0), reverse=True)
        elif mode == "title":
            eps.sort(key=lambda e: str(e.get("title") or e.get("ep_title") or ""))
        selected = {id(self._episodes[i]) for i in self._checked_indices}
        self._episodes = eps
        self._checked_indices = {i for i, ep in enumerate(eps) if id(ep) in selected}
        self._render_table()

    def _render_table(self):
        total = len(self._episodes)
        self.table.setRowCount(total)
        for row, ep in enumerate(self._episodes):
            cb_wrap = QWidget()
            hl = QHBoxLayout(cb_wrap)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setAlignment(Qt.AlignCenter)
            cb = ModernCheckBox("", checked=(row in self._checked_indices), parent=cb_wrap)
            cb.toggled.connect(lambda st, r=row: self._on_row_toggled(r, st))
            hl.addWidget(cb)
            self.table.setCellWidget(row, 0, cb_wrap)

            idx_item = QTableWidgetItem(f"{row + 1:02d}")
            idx_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 1, idx_item)

            title = format_episode_name(ep, row, self._video_info, total=total)
            t_item = QTableWidgetItem(title)
            t_item.setToolTip(title)
            self.table.setItem(row, 2, t_item)

            dur = ep.get("duration_str") or format_duration(ep.get("duration", 0))
            d_item = QTableWidgetItem(str(dur))
            d_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table.setItem(row, 3, d_item)
        self._update_count_pill()

    def _on_row_toggled(self, row, checked):
        if checked:
            self._checked_indices.add(row)
        else:
            self._checked_indices.discard(row)
        self._update_count_pill()
        self._sync_list_controls()

    def _on_cell_clicked(self, row, col):
        if col == 0:
            return
        w = self.table.cellWidget(row, 0)
        if w:
            cb = w.findChild(ModernCheckBox)
            if cb:
                cb.setChecked(not cb.isChecked())

    def _set_all_checked(self, checked):
        for row in range(self.table.rowCount()):
            w = self.table.cellWidget(row, 0)
            if w:
                cb = w.findChild(ModernCheckBox)
                if cb:
                    cb.setChecked(checked)
        self._update_count_pill()

    def _update_count_pill(self):
        total = len(self._episodes)
        sel = len(self._checked_indices)
        if total == 0:
            self.count_pill.setText("未解析")
            self.count_pill.set_tone("neutral")
        else:
            self.count_pill.setText(f"已选 {sel} / {total}")
            self.count_pill.set_tone("brand" if sel > 0 else "warning")

    def get_download_config(self):
        selected = [self._episodes[i] for i in sorted(self._checked_indices) if 0 <= i < len(self._episodes)]
        return {
            "episodes": selected,
            "download_video": self.video_check.isChecked(),
            "qn": self.qn_combo.currentData() or 80,
            "download_danmaku": self.danmaku_check.isChecked(),
            "danmaku_format": self.danmaku_fmt_combo.currentData() or "XML",
            "download_cover": self.cover_check.isChecked(),
            "download_subtitle": self.subtitle_check.isChecked(),
            "save_path": self.path_picker.text(),
        }
