# -*- coding: utf-8 -*-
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

from ..adapters.media_helpers import format_duration
from ..animations import AnimatedPageStack
from ..components.buttons import ModernButton
from ..components.cards import ModernCard, StatusPill
from ..components.combo import ModernComboBox
from ..components.inputs import SearchInput
from ..components.selection import ModernCheckBox
from ..components.states import EmptyStateWidget
from ..components.tables import ModernTableWidget
from ..theme import COLORS, dp, make_font


_DM_MODE_MAP = {
    1: "滚动",
    4: "底部",
    5: "顶部",
    6: "逆向",
    7: "高级",
    8: "代码",
    9: "BAS",
}


class DanmakuPage(QWidget):
    selectDanmakuRequested = pyqtSignal()
    downloadDanmakuOnlyRequested = pyqtSignal()

    _PAGE_SIZE = 300

    def __init__(self, parent=None):
        super().__init__(parent)
        self._all_items = []
        self._filtered_items = []
        self._rendered_count = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(dp(12))

        card = ModernCard(padding=16, spacing=12, parent=self)
        cl = card.content_layout()

        tb = QHBoxLayout()
        tb.setContentsMargins(0, 0, 0, 0)
        tb.setSpacing(dp(10))

        self.count_pill = StatusPill("未解析弹幕", tone="neutral", parent=card)
        tb.addWidget(self.count_pill)

        fmt_lbl = QLabel("导出格式", card)
        fmt_lbl.setFont(make_font("caption"))
        fmt_lbl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        tb.addWidget(fmt_lbl)

        self.format_combo = ModernComboBox(compact=True, parent=card)
        self.format_combo.setFixedWidth(dp(96))
        self.format_combo.addItem("XML", "XML")
        self.format_combo.addItem("ASS", "ASS")
        self.format_combo.addItem("JSON", "JSON")
        self.format_combo.setEnabled(False)
        tb.addWidget(self.format_combo)

        self.download_with_video_check = ModernCheckBox("随视频一同下载", checked=False, parent=card)
        self.download_with_video_check.setEnabled(False)
        tb.addWidget(self.download_with_video_check)

        tb.addStretch(1)

        self.search_input = SearchInput(placeholder="搜索弹幕内容...", compact=True, parent=card)
        self.search_input.setFixedWidth(dp(240))
        self.search_input.setEnabled(False)
        self.search_input.textChanged.connect(self._apply_filter)
        tb.addWidget(self.search_input)

        cl.addLayout(tb)

        self._stack = AnimatedPageStack(card, duration=190, orientation="vertical", slide_px=8, bg_color=COLORS["card_bg"])
        self._stack.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        self._empty = EmptyStateWidget(
            icon_name="danmaku",
            title="暂无弹幕内容",
            description="在上方解析视频链接后，可在此预览时间轴与全部弹幕内容",
            parent=self._stack,
        )
        self._stack.addWidget(self._empty)

        table_wrap = QWidget(self._stack)
        tw_lay = QVBoxLayout(table_wrap)
        tw_lay.setContentsMargins(0, 0, 0, 0)
        tw_lay.setSpacing(dp(8))

        self.table = ModernTableWidget(["时间", "类型", "弹幕内容"], parent=table_wrap)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Fixed)
        hh.setSectionResizeMode(1, QHeaderView.Fixed)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setColumnWidth(0, dp(88))
        self.table.setColumnWidth(1, dp(76))
        tw_lay.addWidget(self.table, 1)

        foot = QHBoxLayout()
        foot.setContentsMargins(0, 0, 0, 0)
        self.footer_label = QLabel("", table_wrap)
        self.footer_label.setFont(make_font("small"))
        self.footer_label.setStyleSheet(f"color: {COLORS['text_secondary']};")
        foot.addWidget(self.footer_label)
        foot.addStretch(1)
        self.load_more_btn = ModernButton("加载更多", role="secondary", compact=True, parent=table_wrap)
        self.load_more_btn.setVisible(False)
        self.load_more_btn.clicked.connect(self._append_next_chunk)
        foot.addWidget(self.load_more_btn)
        tw_lay.addLayout(foot)

        self._stack.addWidget(table_wrap)
        self._stack.setCurrentWidget(self._empty)
        cl.addWidget(self._stack, 1)

        root.addWidget(card, 1)

    def set_danmaku_data(self, payload):
        items = []
        if isinstance(payload, dict):
            data = payload.get("data")
            if isinstance(data, dict):
                items = data.get("danmaku") or []
            elif isinstance(data, list):
                items = data
            elif isinstance(payload.get("danmaku"), list):
                items = payload.get("danmaku")
        elif isinstance(payload, list):
            items = payload

        self._all_items = list(items)
        has_dm = bool(self._all_items)
        self.format_combo.setEnabled(has_dm)
        self.download_with_video_check.setEnabled(has_dm)
        self.search_input.setEnabled(has_dm)

        if not has_dm:
            self.search_input.blockSignals(True)
            self.search_input.clear()
            self.search_input.blockSignals(False)
            self.count_pill.setText("未解析弹幕")
            self.count_pill.set_tone("neutral")
            self._empty.set_content("暂无弹幕内容", "在上方解析视频链接后，可在此预览时间轴与全部弹幕内容")
            self._stack.switch_to(0, animate=True)
            return

        self.count_pill.setText(f"共 {len(self._all_items)} 条弹幕")
        self.count_pill.set_tone("brand")
        self._apply_filter(self.search_input.text())

    def _apply_filter(self, keyword):
        if not self._all_items:
            return
        kw = (keyword or "").strip().lower()
        if not kw:
            self._filtered_items = self._all_items
        else:
            self._filtered_items = [
                it for it in self._all_items
                if kw in str((it.get("content") or it.get("text") or "") if isinstance(it, dict) else it).lower()
            ]
        self.table.setRowCount(0)
        self._rendered_count = 0
        if not self._filtered_items:
            self._empty.set_content("未找到匹配弹幕", "尝试更换搜索关键词或清空搜索框")
            self._stack.switch_to(0, animate=True)
            return
        self._stack.switch_to(1, animate=True)
        self._append_next_chunk()

    def _append_next_chunk(self):
        start = self._rendered_count
        end = min(len(self._filtered_items), start + self._PAGE_SIZE)
        if start >= end:
            return
        self.table.setRowCount(end)
        for row in range(start, end):
            it = self._filtered_items[row]
            if isinstance(it, dict):
                t_sec = it.get("progress")
                if t_sec is None:
                    t_sec = it.get("time", 0)
                else:
                    # Bilibili proto progress is often in ms if > 100000
                    try:
                        val = float(t_sec)
                        t_sec = val / 1000.0 if val > 86400 else val
                    except Exception:
                        t_sec = 0
                mode = _DM_MODE_MAP.get(int(it.get("mode", 1) or 1), "滚动")
                content = str(it.get("content") or it.get("text") or "")
            else:
                t_sec, mode, content = 0, "滚动", str(it)

            t_item = QTableWidgetItem(format_duration(t_sec))
            t_item.setTextAlignment(Qt.AlignCenter)
            m_item = QTableWidgetItem(mode)
            m_item.setTextAlignment(Qt.AlignCenter)
            c_item = QTableWidgetItem(content)
            c_item.setToolTip(content)
            self.table.setItem(row, 0, t_item)
            self.table.setItem(row, 1, m_item)
            self.table.setItem(row, 2, c_item)
        self._rendered_count = end
        rem = len(self._filtered_items) - self._rendered_count
        self.footer_label.setText(f"已显示 {self._rendered_count} / {len(self._filtered_items)} 条弹幕")
        self.load_more_btn.setVisible(rem > 0)
        if rem > 0:
            self.load_more_btn.setText(f"加载更多（剩余 {rem} 条）")

    def danmaku_format(self):
        return self.format_combo.currentData() or "XML"
