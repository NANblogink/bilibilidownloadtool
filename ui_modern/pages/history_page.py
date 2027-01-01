# -*- coding: utf-8 -*-
import os
from PyQt5.QtCore import Qt, pyqtSignal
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

from ..adapters.business import open_path_in_explorer
from ..adapters.media_helpers import format_bytes
from ..animations import AnimatedPageStack
from ..components.buttons import IconButton, ModernButton
from ..components.cards import ModernCard, StatusPill
from ..components.inputs import SearchInput
from ..components.menus import ModernMenu
from ..components.segmented import ModernSegmentedControl
from ..components.states import EmptyStateWidget
from ..components.tables import ModernTableWidget
from ..theme import COLORS, dp, make_font


class HistoryPage(QWidget):
    reparseRequested = pyqtSignal(str)
    clearHistoryRequested = pyqtSignal()
    deleteRecordRequested = pyqtSignal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._records = []
        self._filtered = []
        self._status_filter = "all"

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(dp(12))

        card = ModernCard(padding=16, spacing=12, parent=self)
        cl = card.content_layout()

        tb = QHBoxLayout()
        tb.setContentsMargins(0, 0, 0, 0)
        tb.setSpacing(dp(10))

        self.search_input = SearchInput(placeholder="搜索标题、BV号或保存路径...", parent=card)
        self.search_input.setMinimumWidth(dp(220))
        self.search_input.setMaximumWidth(dp(380))
        self.search_input.textChanged.connect(lambda _t: self._apply_filter())
        tb.addWidget(self.search_input, 1)

        self.filter_seg = ModernSegmentedControl(
            [("all", "全部"), ("success", "成功"), ("failed", "失败")],
            parent=card,
        )
        self.filter_seg.currentKeyChanged.connect(self._on_filter_changed)
        tb.addWidget(self.filter_seg)

        tb.addStretch(1)

        self.clear_btn = ModernButton("清空历史", role="danger", icon_name="trash", height=36, parent=card)
        self.clear_btn.setEnabled(False)
        self.clear_btn.clicked.connect(self.clearHistoryRequested.emit)
        tb.addWidget(self.clear_btn)

        cl.addLayout(tb)

        self._stack = AnimatedPageStack(card, duration=190, orientation="vertical", slide_px=8, bg_color=COLORS["card_bg"])
        self._stack.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        self._empty = EmptyStateWidget(
            icon_name="history",
            title="暂无下载历史",
            description="完成下载后将自动记录在这里，支持快速定位文件或重新解析",
            parent=self._stack,
        )
        self._stack.addWidget(self._empty)

        self._no_match = EmptyStateWidget(
            icon_name="search",
            title="没有找到匹配的记录",
            description="尝试更换搜索关键词，或清除当前的筛选条件",
            action_text="清除筛选",
            on_action=self._reset_filters,
            parent=self._stack,
        )
        self._stack.addWidget(self._no_match)

        self.table = ModernTableWidget(["视频标题", "清晰度", "状态", "保存时间", "操作"], parent=self._stack)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.Fixed)
        hh.setSectionResizeMode(2, QHeaderView.Fixed)
        hh.setSectionResizeMode(3, QHeaderView.Fixed)
        hh.setSectionResizeMode(4, QHeaderView.Fixed)
        self.table.setColumnWidth(1, dp(104))
        self.table.setColumnWidth(2, dp(88))
        self.table.setColumnWidth(3, dp(154))
        self.table.setColumnWidth(4, dp(108))
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._on_context_menu)
        self.table.cellDoubleClicked.connect(self._on_double_click)
        self._stack.addWidget(self.table)

        cl.addWidget(self._stack, 1)

        self.footer_label = QLabel("共 0 条记录", card)
        self.footer_label.setFont(make_font("small"))
        self.footer_label.setStyleSheet(f"color: {COLORS['text_muted']};")
        cl.addWidget(self.footer_label)

        root.addWidget(card, 1)
        self._stack.setCurrentWidget(self._empty)

    def set_records(self, records):
        self._records = list(records or [])
        self._apply_filter()

    def _on_filter_changed(self, key):
        self._status_filter = key
        self._apply_filter()

    def _reset_filters(self):
        self.search_input.clear()
        self.filter_seg.setCurrentKey("all", emit=False)
        self._status_filter = "all"
        self._apply_filter()

    def _apply_filter(self):
        kw = self.search_input.text().strip().lower()
        st = self._status_filter
        out = []
        for r in self._records:
            rec_st = str(r.get("status") or "success").lower()
            if st == "success" and rec_st not in ("success", "completed"):
                continue
            if st == "failed" and rec_st in ("success", "completed"):
                continue
            if kw:
                hay = " ".join(
                    str(r.get(k) or "") for k in ("title", "bvid", "url", "save_path", "file_path", "quality")
                ).lower()
                if kw not in hay:
                    continue
            out.append(r)

        self._filtered = out
        self.clear_btn.setEnabled(bool(self._records))

        if not self._records:
            self._stack.switch_to(0, animate=True)
            self.footer_label.setText("共 0 条记录")
            return
        if not self._filtered:
            self._stack.switch_to(1, animate=True)
            self.footer_label.setText(f"筛选到 0 / {len(self._records)} 条记录")
            return

        self.table.setRowCount(len(self._filtered))
        for row, rec in enumerate(self._filtered):
            title = str(rec.get("title") or rec.get("bvid") or "未命名")
            t_item = QTableWidgetItem(title)
            tip = title
            fp = rec.get("file_path") or rec.get("save_path") or ""
            if fp:
                tip += f"\n位置：{fp}"
            t_item.setToolTip(tip)
            self.table.setItem(row, 0, t_item)

            q_item = QTableWidgetItem(str(rec.get("quality") or "-"))
            q_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 1, q_item)

            rec_st = str(rec.get("status") or "success").lower()
            ok = rec_st in ("success", "completed")
            pill_wrap = QWidget()
            pl = QHBoxLayout(pill_wrap)
            pl.setContentsMargins(dp(4), 0, dp(4), 0)
            pl.setAlignment(Qt.AlignCenter)
            pl.addWidget(StatusPill("成功" if ok else "失败", tone="success" if ok else "danger", parent=pill_wrap))
            self.table.setCellWidget(row, 2, pill_wrap)

            ts = str(rec.get("timestamp") or rec.get("time") or rec.get("created_at") or "-")
            ts_item = QTableWidgetItem(ts[:19])
            ts_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 3, ts_item)

            act_wrap = QWidget()
            al = QHBoxLayout(act_wrap)
            al.setContentsMargins(dp(4), 0, dp(4), 0)
            al.setSpacing(dp(4))
            al.setAlignment(Qt.AlignCenter)

            b_open = IconButton("folder_open", tooltip="打开文件所在位置", size=28, icon_size=15, parent=act_wrap)
            b_open.clicked.connect(lambda _c=False, r=rec: self._open_rec(r))
            al.addWidget(b_open)

            b_re = IconButton("refresh", tooltip="重新解析此链接", size=28, icon_size=15, parent=act_wrap)
            b_re.clicked.connect(lambda _c=False, r=rec: self._reparse_rec(r))
            al.addWidget(b_re)

            b_del = IconButton("trash", tooltip="移除此记录", size=28, icon_size=15, color=COLORS["danger"], parent=act_wrap)
            b_del.clicked.connect(lambda _c=False, r=rec: self.deleteRecordRequested.emit(r))
            al.addWidget(b_del)

            self.table.setCellWidget(row, 4, act_wrap)

        self._stack.switch_to(2, animate=True)
        if len(self._filtered) == len(self._records):
            self.footer_label.setText(f"共 {len(self._records)} 条记录")
        else:
            self.footer_label.setText(f"显示 {len(self._filtered)} / {len(self._records)} 条记录")

    def _open_rec(self, rec):
        fp = rec.get("file_path") or ""
        sp = rec.get("save_path") or ""
        if fp and os.path.exists(fp):
            open_path_in_explorer(fp, select_file=True)
        elif sp and os.path.exists(sp):
            open_path_in_explorer(sp, select_file=False)

    def _reparse_rec(self, rec):
        url = rec.get("url") or rec.get("bvid") or ""
        if url:
            self.reparseRequested.emit(str(url))

    def _on_double_click(self, row, _col):
        if 0 <= row < len(self._filtered):
            self._open_rec(self._filtered[row])

    def _on_context_menu(self, pos):
        row = self.table.rowAt(pos.y())
        if not (0 <= row < len(self._filtered)):
            return
        rec = self._filtered[row]
        menu = ModernMenu(self)
        menu.add_modern_action("打开文件所在位置", lambda: self._open_rec(rec), icon_name="folder_open")
        menu.add_modern_action("重新解析此链接", lambda: self._reparse_rec(rec), icon_name="refresh")
        menu.addSeparator()
        menu.add_modern_action("移除此历史记录", lambda: self.deleteRecordRequested.emit(rec), icon_name="trash", danger=True)
        menu.exec_(self.table.viewport().mapToGlobal(pos))
