# -*- coding: utf-8 -*-
import os
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..adapters.business import episode_key
from ..adapters.business import extract_bilibili_link
from ..adapters.media_helpers import format_duration, format_episode_name
from ..components.buttons import ModernButton
from ..components.cards import StatusPill
from ..components.combo import ModernComboBox
from ..components.inputs import ModernTextEdit, SearchInput
from ..components.selection import ModernCheckBox
from ..components.tables import ModernTableWidget
from ..components.window_chrome import ModernDialogBase
from ..theme import COLORS, dp, make_font


class ModernEpisodeSelectionDialog(ModernDialogBase):
    def __init__(self, episodes, video_info=None, preselected=None, parent=None):
        super().__init__(title="选择要下载的集数", icon_name="list", resizable=True, show_max=True, parent=parent)
        self.resize(dp(760), dp(540))
        self.setMinimumSize(dp(580), dp(420))
        self._video_info = video_info
        self._raw = list(episodes or [])
        self._display = list(self._raw)

        pre_keys = {episode_key(e) for e in (self._raw if preselected is None else preselected)}
        self._selected_keys = set(pre_keys)

        tb = QHBoxLayout()
        tb.setSpacing(dp(8))
        self.search = SearchInput(placeholder="搜索分P / 剧集标题...", compact=True, parent=self.body_widget)
        self.search.textChanged.connect(lambda _t: self._refresh())
        tb.addWidget(self.search, 1)

        self.sort_combo = ModernComboBox(compact=True, parent=self.body_widget)
        self.sort_combo.setFixedWidth(dp(132))
        self.sort_combo.addItem("默认顺序", "default")
        self.sort_combo.addItem("时长升序", "dur_asc")
        self.sort_combo.addItem("时长降序", "dur_desc")
        self.sort_combo.addItem("标题排序", "title")
        self.sort_combo.currentIndexChanged.connect(lambda _i: self._refresh())
        tb.addWidget(self.sort_combo)

        for text, fn in (("全选", lambda: self._set_visible(True)), ("反选", self._invert_visible), ("清空", lambda: self._set_visible(False))):
            b = ModernButton(text, role="secondary", compact=True, parent=self.body_widget)
            b.clicked.connect(fn)
            tb.addWidget(b)
        self.body_layout.addLayout(tb)

        self.table = ModernTableWidget(["选择", "序号", "分P / 集数标题", "时长"], parent=self.body_widget)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Fixed)
        hh.setSectionResizeMode(1, QHeaderView.Fixed)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        hh.setSectionResizeMode(3, QHeaderView.Fixed)
        self.table.setColumnWidth(0, dp(56))
        self.table.setColumnWidth(1, dp(64))
        self.table.setColumnWidth(3, dp(88))
        self.table.cellClicked.connect(self._on_cell_clicked)
        self.body_layout.addWidget(self.table, 1)

        fl = self.show_footer()
        self.count_pill = StatusPill("已选 0 / 0", tone="brand", parent=self.footer_widget)
        fl.addWidget(self.count_pill)
        fl.addStretch(1)
        cancel_btn = ModernButton("取消", role="secondary", parent=self.footer_widget)
        cancel_btn.clicked.connect(self.reject)
        fl.addWidget(cancel_btn)
        ok_btn = ModernButton("确认选择", role="primary", icon_name="check", parent=self.footer_widget)
        ok_btn.clicked.connect(self.accept)
        fl.addWidget(ok_btn)

        self._refresh()

    @staticmethod
    def _key(ep):
        return episode_key(ep)

    def _refresh(self):
        kw = self.search.text().strip().lower()
        mode = self.sort_combo.currentData()
        items = list(self._raw)
        if kw:
            items = [e for e in items if kw in str(e.get("title") or e.get("ep_title") or "").lower()]
        if mode == "dur_asc":
            items.sort(key=lambda e: int(e.get("duration") or 0))
        elif mode == "dur_desc":
            items.sort(key=lambda e: int(e.get("duration") or 0), reverse=True)
        elif mode == "title":
            items.sort(key=lambda e: str(e.get("title") or e.get("ep_title") or ""))
        self._display = items

        self.table.setRowCount(len(items))
        total = len(self._raw)
        for row, ep in enumerate(items):
            k = self._key(ep)
            cb_wrap = QWidget()
            hl = QHBoxLayout(cb_wrap)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setAlignment(Qt.AlignCenter)
            cb = ModernCheckBox("", checked=(k in self._selected_keys), parent=cb_wrap)
            cb.toggled.connect(lambda st, key=k: self._on_toggle(key, st))
            hl.addWidget(cb)
            self.table.setCellWidget(row, 0, cb_wrap)

            ii = QTableWidgetItem(f"{row + 1:02d}")
            ii.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 1, ii)

            title = format_episode_name(ep, row, self._video_info, total=total)
            self.table.setItem(row, 2, QTableWidgetItem(title))

            dur = ep.get("duration_str") or format_duration(ep.get("duration", 0))
            di = QTableWidgetItem(str(dur))
            di.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table.setItem(row, 3, di)
        self._update_pill()

    def _on_toggle(self, key, checked):
        if checked:
            self._selected_keys.add(key)
        else:
            self._selected_keys.discard(key)
        self._update_pill()

    def _on_cell_clicked(self, row, col):
        if col == 0:
            return
        w = self.table.cellWidget(row, 0)
        cb = w.findChild(ModernCheckBox) if w else None
        if cb:
            cb.setChecked(not cb.isChecked())

    def _set_visible(self, checked):
        for r in range(self.table.rowCount()):
            w = self.table.cellWidget(r, 0)
            cb = w.findChild(ModernCheckBox) if w else None
            if cb:
                cb.setChecked(checked)

    def _invert_visible(self):
        for r in range(self.table.rowCount()):
            w = self.table.cellWidget(r, 0)
            cb = w.findChild(ModernCheckBox) if w else None
            if cb:
                cb.setChecked(not cb.isChecked())

    def _update_pill(self):
        self.count_pill.setText(f"已选 {len(self._selected_keys)} / {len(self._raw)}")

    def selected_episodes(self):
        return [e for e in self._raw if self._key(e) in self._selected_keys]


class ModernDanmakuSelectionDialog(ModernDialogBase):
    _PAGE_SIZE = 100

    def __init__(self, danmakus, parent=None):
        super().__init__(title="筛选弹幕", icon_name="danmaku", resizable=True, parent=parent)
        self.resize(dp(740), dp(520))
        self._all = list(danmakus or [])
        self._filtered = list(self._all)
        self._selected_idx = set(range(len(self._all)))
        self._page = 0

        tb = QHBoxLayout()
        tb.setSpacing(dp(8))
        self.search = SearchInput(placeholder="按关键词筛选弹幕...", compact=True, parent=self.body_widget)
        self.search.textChanged.connect(lambda _t: self._apply())
        tb.addWidget(self.search, 1)

        self.mode_combo = ModernComboBox(compact=True, parent=self.body_widget)
        self.mode_combo.setFixedWidth(dp(110))
        self.mode_combo.addItem("全部类型", 0)
        self.mode_combo.addItem("滚动弹幕", 1)
        self.mode_combo.addItem("顶部弹幕", 5)
        self.mode_combo.addItem("底部弹幕", 4)
        self.mode_combo.currentIndexChanged.connect(lambda _i: self._apply())
        tb.addWidget(self.mode_combo)

        btn_all = ModernButton("全选", role="secondary", compact=True, parent=self.body_widget)
        btn_all.clicked.connect(lambda: self._select_all(True))
        btn_none = ModernButton("清空", role="secondary", compact=True, parent=self.body_widget)
        btn_none.clicked.connect(lambda: self._select_all(False))
        tb.addWidget(btn_all)
        tb.addWidget(btn_none)
        self.body_layout.addLayout(tb)

        self.table = ModernTableWidget(["选择", "时间", "弹幕内容"], parent=self.body_widget)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Fixed)
        hh.setSectionResizeMode(1, QHeaderView.Fixed)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setColumnWidth(0, dp(56))
        self.table.setColumnWidth(1, dp(84))
        self.body_layout.addWidget(self.table, 1)

        prow = QHBoxLayout()
        self.prev_btn = ModernButton("上一页", role="secondary", compact=True, parent=self.body_widget)
        self.prev_btn.clicked.connect(lambda: self._goto(self._page - 1))
        self.page_lbl = QLabel("1 / 1", self.body_widget)
        self.page_lbl.setFont(make_font("small"))
        self.page_lbl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        self.next_btn = ModernButton("下一页", role="secondary", compact=True, parent=self.body_widget)
        self.next_btn.clicked.connect(lambda: self._goto(self._page + 1))
        prow.addWidget(self.prev_btn)
        prow.addWidget(self.page_lbl)
        prow.addWidget(self.next_btn)
        prow.addStretch(1)
        self.sel_pill = StatusPill("", tone="brand", parent=self.body_widget)
        prow.addWidget(self.sel_pill)
        self.body_layout.addLayout(prow)

        fl = self.show_footer()
        fl.addStretch(1)
        c_btn = ModernButton("取消", role="secondary", parent=self.footer_widget)
        c_btn.clicked.connect(self.reject)
        fl.addWidget(c_btn)
        ok_btn = ModernButton("确认选用", role="primary", icon_name="check", parent=self.footer_widget)
        ok_btn.clicked.connect(self.accept)
        fl.addWidget(ok_btn)

        self._apply()

    def _apply(self):
        kw = self.search.text().strip().lower()
        mode = self.mode_combo.currentData() or 0
        out = []
        for idx, it in enumerate(self._all):
            txt = str((it.get("content") or it.get("text") or "") if isinstance(it, dict) else it)
            if kw and kw not in txt.lower():
                continue
            if mode and isinstance(it, dict) and int(it.get("mode", 1) or 1) != mode:
                continue
            out.append((idx, it))
        self._filtered = out
        self._page = 0
        self._render_page()

    def _goto(self, p):
        max_p = max(0, (len(self._filtered) - 1) // self._PAGE_SIZE)
        self._page = max(0, min(max_p, p))
        self._render_page()

    def _render_page(self):
        total = len(self._filtered)
        max_p = max(1, (total + self._PAGE_SIZE - 1) // self._PAGE_SIZE)
        s = self._page * self._PAGE_SIZE
        chunk = self._filtered[s : s + self._PAGE_SIZE]
        self.table.setRowCount(len(chunk))
        for r, (orig_i, it) in enumerate(chunk):
            cb_wrap = QWidget()
            hl = QHBoxLayout(cb_wrap)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setAlignment(Qt.AlignCenter)
            cb = ModernCheckBox("", checked=(orig_i in self._selected_idx), parent=cb_wrap)
            cb.toggled.connect(lambda st, oi=orig_i: self._toggle(oi, st))
            hl.addWidget(cb)
            self.table.setCellWidget(r, 0, cb_wrap)

            t_val = it.get("progress", it.get("time", 0)) if isinstance(it, dict) else 0
            try:
                t_val = float(t_val)
                if t_val > 86400:
                    t_val /= 1000.0
            except Exception:
                t_val = 0
            ti = QTableWidgetItem(format_duration(t_val))
            ti.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(r, 1, ti)

            txt = str((it.get("content") or it.get("text") or "") if isinstance(it, dict) else it)
            self.table.setItem(r, 2, QTableWidgetItem(txt))

        self.page_lbl.setText(f"第 {self._page + 1} / {max_p} 页")
        self.prev_btn.setEnabled(self._page > 0)
        self.next_btn.setEnabled(self._page + 1 < max_p)
        self.sel_pill.setText(f"已选 {len(self._selected_idx)} / {len(self._all)}")

    def _toggle(self, idx, checked):
        if checked:
            self._selected_idx.add(idx)
        else:
            self._selected_idx.discard(idx)
        self.sel_pill.setText(f"已选 {len(self._selected_idx)} / {len(self._all)}")

    def _select_all(self, checked):
        for orig_i, _ in self._filtered:
            if checked:
                self._selected_idx.add(orig_i)
            else:
                self._selected_idx.discard(orig_i)
        self._render_page()

    def selected_danmakus(self):
        return [self._all[i] for i in sorted(self._selected_idx) if 0 <= i < len(self._all)]


class ModernBatchParseDialog(ModernDialogBase):
    def __init__(self, parent=None):
        super().__init__(title="批量解析视频链接", icon_name="layers", resizable=True, parent=parent)
        self.resize(dp(580), dp(400))

        hint = QLabel("每行粘贴一个 B站视频链接、BV / av / ss / ep 号，支持自动提取混合文本中的有效链接。", self.body_widget)
        hint.setFont(make_font("caption"))
        hint.setStyleSheet(f"color: {COLORS['text_secondary']};")
        hint.setWordWrap(True)
        self.body_layout.addWidget(hint)

        self.text_edit = ModernTextEdit(
            placeholder="例如：\nhttps://www.bilibili.com/video/BV1GJ411x7h7\nBV1xx411c7mD\nss12345",
            parent=self.body_widget,
        )
        self.text_edit.textChanged.connect(self._update_count)
        self.body_layout.addWidget(self.text_edit, 1)

        fl = self.show_footer()
        self.count_pill = StatusPill("已识别 0 条链接", tone="neutral", parent=self.footer_widget)
        fl.addWidget(self.count_pill)
        fl.addStretch(1)

        c_btn = ModernButton("取消", role="secondary", parent=self.footer_widget)
        c_btn.clicked.connect(self.reject)
        fl.addWidget(c_btn)

        self.start_btn = ModernButton("开始批量解析", role="primary", icon_name="search", parent=self.footer_widget)
        self.start_btn.setEnabled(False)
        self.start_btn.clicked.connect(self.accept)
        fl.addWidget(self.start_btn)

    def _update_count(self):
        urls = self.urls()
        self.count_pill.setText(f"已识别 {len(urls)} 条链接")
        self.count_pill.set_tone("brand" if urls else "neutral")
        self.start_btn.setEnabled(bool(urls))

    def urls(self):
        out = []
        seen = set()
        for line in self.text_edit.toPlainText().splitlines():
            s = line.strip()
            if not s:
                continue
            link = extract_bilibili_link(s)
            if link and link not in seen:
                seen.add(link)
                out.append(link)
        return out


class ModernHistoryPickerDialog(ModernDialogBase):
    def __init__(self, records, parent=None):
        super().__init__(title="从下载历史选择文件", icon_name="history", resizable=True, parent=parent)
        self.resize(dp(680), dp(460))
        self._existing = [r for r in (records or []) if r.get("file_path") and os.path.isfile(r["file_path"])]
        self._selected_paths = set()

        self.table = ModernTableWidget(["选择", "标题", "本地路径"], parent=self.body_widget)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Fixed)
        hh.setSectionResizeMode(1, QHeaderView.Interactive)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setColumnWidth(0, dp(56))
        self.table.setColumnWidth(1, dp(220))
        self.table.setRowCount(len(self._existing))
        for r, rec in enumerate(self._existing):
            fp = rec["file_path"]
            w = QWidget()
            hl = QHBoxLayout(w)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setAlignment(Qt.AlignCenter)
            cb = ModernCheckBox("", checked=False, parent=w)
            cb.toggled.connect(lambda st, p=fp: (self._selected_paths.add(p) if st else self._selected_paths.discard(p)))
            hl.addWidget(cb)
            self.table.setCellWidget(r, 0, w)
            self.table.setItem(r, 1, QTableWidgetItem(str(rec.get("title") or os.path.basename(fp))))
            self.table.setItem(r, 2, QTableWidgetItem(fp))
        self.body_layout.addWidget(self.table, 1)

        fl = self.show_footer()
        fl.addStretch(1)
        c_btn = ModernButton("取消", role="secondary", parent=self.footer_widget)
        c_btn.clicked.connect(self.reject)
        fl.addWidget(c_btn)
        ok_btn = ModernButton("添加选中文件", role="primary", icon_name="plus", parent=self.footer_widget)
        ok_btn.clicked.connect(self.accept)
        fl.addWidget(ok_btn)

    def selected_paths(self):
        return sorted(self._selected_paths)
