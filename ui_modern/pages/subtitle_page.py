# -*- coding: utf-8 -*-
import os
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..adapters.media_helpers import format_duration
from ..animations import AnimatedPageStack, SmoothProgressBar
from ..components.buttons import ModernButton
from ..components.cards import Divider, ModernCard, SectionHeader, StatusPill
from ..components.combo import ModernComboBox
from ..components.inputs import ModernLineEdit, PathPicker
from ..components.selection import ModernCheckBox
from ..components.states import EmptyStateWidget, LoadingStateWidget
from ..components.tables import ModernTableWidget
from ..theme import COLORS, dp, make_font


class SubtitlePage(QWidget):
    notifyRequested = pyqtSignal(str, str)

    def __init__(self, config=None, cookie_provider=None, parent=None):
        super().__init__(parent)
        self._config = config
        self._cookie_provider = cookie_provider
        self._pages_data = []
        self._video_title = ""
        self._threads = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(dp(12))

        card = ModernCard(padding=16, spacing=12, parent=self)
        cl = card.content_layout()

        srow = QHBoxLayout()
        srow.setSpacing(dp(10))
        sl = QLabel("视频来源", card)
        sl.setFont(make_font("button", px=13.5))
        sl.setStyleSheet(f"color: {COLORS['text_regular']};")
        srow.addWidget(sl)

        self.source_input = ModernLineEdit(placeholder="输入 BV / av 号或视频链接以拉取 CC 字幕（主界面解析视频时也会自动同步）", parent=card)
        self.source_input.returnPressed.connect(lambda: self.parse_source(self.source_input.text()))
        srow.addWidget(self.source_input, 1)

        self.parse_btn = ModernButton("拉取字幕", role="primary", icon_name="search", parent=card)
        self.parse_btn.clicked.connect(lambda: self.parse_source(self.source_input.text()))
        srow.addWidget(self.parse_btn)
        cl.addLayout(srow)

        self._main_stack = AnimatedPageStack(card, duration=190, orientation="vertical", slide_px=8, bg_color=COLORS["card_bg"])
        self._main_stack.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        self._main_empty = EmptyStateWidget(
            icon_name="subtitles",
            title="暂无字幕信息",
            description="在上方输入视频链接点击「拉取字幕」，或先在视频解析页解析带 CC 字幕的视频",
            parent=self._main_stack,
        )
        self._main_stack.addWidget(self._main_empty)

        self._main_loading = LoadingStateWidget("正在拉取分P字幕列表...", parent=self._main_stack)
        self._main_stack.addWidget(self._main_loading)

        splitter = QSplitter(Qt.Vertical, self._main_stack)
        splitter.setHandleWidth(dp(10))

        top_w = QWidget(splitter)
        tl = QVBoxLayout(top_w)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(dp(8))

        self.page_count_pill = StatusPill("0 个分P", tone="neutral", parent=top_w)
        tl.addWidget(SectionHeader("分P 字幕列表", "点击分P行可在下方预览对应语言字幕", right_widget=self.page_count_pill, parent=top_w))

        self.page_table = ModernTableWidget(["选择", "P", "分P 标题", "字幕语言"], parent=top_w)
        hh = self.page_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Fixed)
        hh.setSectionResizeMode(1, QHeaderView.Fixed)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        hh.setSectionResizeMode(3, QHeaderView.Fixed)
        self.page_table.setColumnWidth(0, dp(56))
        self.page_table.setColumnWidth(1, dp(56))
        self.page_table.setColumnWidth(3, dp(190))
        self.page_table.cellClicked.connect(self._on_page_clicked)
        tl.addWidget(self.page_table, 1)
        splitter.addWidget(top_w)

        bot_w = QWidget(splitter)
        bl = QVBoxLayout(bot_w)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(dp(8))
        self.preview_count_pill = StatusPill("0 条", tone="neutral", parent=bot_w)
        bl.addWidget(SectionHeader("字幕时间轴预览", "", right_widget=self.preview_count_pill, parent=bot_w))

        self._prev_stack = QStackedWidget(bot_w)
        self._prev_empty = EmptyStateWidget(
            icon_name="file",
            title="选择分P以预览字幕",
            description="点击上方包含字幕的分P行查看时间轴与台词内容",
            compact=True,
            parent=self._prev_stack,
        )
        self._prev_stack.addWidget(self._prev_empty)

        self.preview_table = ModernTableWidget(["序号", "时间区间", "字幕内容"], parent=self._prev_stack)
        ph = self.preview_table.horizontalHeader()
        ph.setSectionResizeMode(0, QHeaderView.Fixed)
        ph.setSectionResizeMode(1, QHeaderView.Fixed)
        ph.setSectionResizeMode(2, QHeaderView.Stretch)
        self.preview_table.setColumnWidth(0, dp(64))
        self.preview_table.setColumnWidth(1, dp(164))
        self._prev_stack.addWidget(self.preview_table)
        self._prev_stack.setCurrentWidget(self._prev_empty)
        bl.addWidget(self._prev_stack, 1)

        splitter.addWidget(bot_w)
        splitter.setSizes([dp(230), dp(250)])
        self._main_stack.addWidget(splitter)
        self._main_stack.setCurrentIndex(0)
        cl.addWidget(self._main_stack, 1)

        cl.addWidget(Divider(parent=card))

        self.dl_progress = SmoothProgressBar(card)
        self.dl_progress.setVisible(False)
        cl.addWidget(self.dl_progress)

        brow = QHBoxLayout()
        brow.setSpacing(dp(8))

        self.btn_all = ModernButton("全选", role="secondary", compact=True, parent=card)
        self.btn_all.setEnabled(False)
        self.btn_all.clicked.connect(lambda: self._set_all_checked(True))
        brow.addWidget(self.btn_all)

        self.btn_none = ModernButton("全不选", role="secondary", compact=True, parent=card)
        self.btn_none.setEnabled(False)
        self.btn_none.clicked.connect(lambda: self._set_all_checked(False))
        brow.addWidget(self.btn_none)

        pl = QLabel("保存到", card)
        pl.setFont(make_font("caption"))
        pl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        brow.addWidget(pl)

        self.path_picker = PathPicker(path=self._default_save_dir(), height=34, parent=card)
        brow.addWidget(self.path_picker, 1)

        self.dl_btn = ModernButton("下载选中字幕", role="primary", icon_name="download", height=34, parent=card)
        self.dl_btn.setEnabled(False)
        self.dl_btn.clicked.connect(self._download_selected)
        brow.addWidget(self.dl_btn)

        cl.addLayout(brow)
        root.addWidget(card, 1)

    def _default_save_dir(self):
        if self._config:
            p = self._config.get_app_setting("last_save_path") or self._config.get_app_setting("default_save_path")
            if p:
                return p
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return os.path.join(root, "B站下载")

    def _get_cookies(self):
        if callable(self._cookie_provider):
            cookies, _csrf = self._cookie_provider()
            return cookies or {}
        return {}

    def _track(self, th):
        self._threads = [t for t in self._threads if t.isRunning()]
        self._threads.append(th)

    def auto_parse_from_main(self, url_or_bv):
        if url_or_bv and url_or_bv != self.source_input.text().strip():
            self.source_input.setText(url_or_bv)
            self.parse_source(url_or_bv, silent=True)

    def parse_source(self, text, silent=False):
        s = (text or "").strip()
        if not s:
            if not silent:
                self.notifyRequested.emit("请输入视频链接或 BV 号", "warning")
            return
        self._list_request = None
        self._preview_request = None
        self._pages_data = []
        self.dl_btn.setEnabled(False)
        self.preview_count_pill.setText("0 条")
        self._prev_stack.setCurrentWidget(self._prev_empty)
        self.parse_btn.set_loading(True, "拉取中...")
        self._main_stack.switch_to(1, animate=True)
        from subtitle_tab import SubtitleListThread
        th = SubtitleListThread(self._get_cookies(), s)
        self._list_request = th
        th.list_ready.connect(lambda data: self._on_list_ready(data) if th is self._list_request else None)
        th.error_occurred.connect(lambda e: self._on_list_error(e, silent) if th is self._list_request else None)
        self._track(th)
        th.start()

    def _on_list_error(self, err, silent=False):
        self.parse_btn.set_loading(False)
        self._main_empty.set_content("获取字幕失败", str(err or "请检查网络或视频链接后重试"))
        self._main_stack.switch_to(0, animate=True)
        self.btn_all.setEnabled(False)
        self.btn_none.setEnabled(False)
        self.dl_btn.setEnabled(False)
        if not silent:
            self.notifyRequested.emit(f"拉取字幕失败：{err}", "error")

    def _on_list_ready(self, data):
        self.parse_btn.set_loading(False)
        self._video_title = str(data.get("title") or "subtitle")
        pages = list(data.get("pages") or [])
        self._pages_data = pages
        if not pages:
            self.page_count_pill.setText("无字幕")
            self.page_count_pill.set_tone("neutral")
            self._main_empty.set_content("该视频暂无可用 CC 字幕", "部分视频需登录账号后才能读取 AI 字幕或外挂字幕")
            self._main_stack.switch_to(0, animate=True)
            self.btn_all.setEnabled(False)
            self.btn_none.setEnabled(False)
            self.dl_btn.setEnabled(False)
            return

        self.page_table.setRowCount(len(pages))
        has_any_sub = False
        for row, p in enumerate(pages):
            subs = p.get("subtitles") or []
            if subs:
                has_any_sub = True
            cb_wrap = QWidget()
            hl = QHBoxLayout(cb_wrap)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setAlignment(Qt.AlignCenter)
            cb = ModernCheckBox("", checked=bool(subs), parent=cb_wrap)
            cb.setEnabled(bool(subs))
            hl.addWidget(cb)
            self.page_table.setCellWidget(row, 0, cb_wrap)

            pi = QTableWidgetItem(f"P{p.get('page', row + 1)}")
            pi.setTextAlignment(Qt.AlignCenter)
            self.page_table.setItem(row, 1, pi)

            ti = QTableWidgetItem(str(p.get("part") or p.get("title") or f"P{row + 1}"))
            self.page_table.setItem(row, 2, ti)

            combo = ModernComboBox(placeholder="无字幕", compact=True)
            combo.setFixedWidth(dp(174))
            for sub in subs:
                combo.addItem(str(sub.get("lan_doc") or sub.get("lan") or "字幕"), sub)
            combo.setEnabled(bool(subs))
            combo.currentIndexChanged.connect(lambda _idx, r=row: self._preview_row(r))
            cwrap = QWidget()
            cl = QHBoxLayout(cwrap)
            cl.setContentsMargins(dp(4), 0, dp(4), 0)
            cl.setAlignment(Qt.AlignCenter)
            cl.addWidget(combo)
            self.page_table.setCellWidget(row, 3, cwrap)

        self.page_count_pill.setText(f"{len(pages)} 个分P")
        self.page_count_pill.set_tone("brand" if has_any_sub else "warning")
        self.btn_all.setEnabled(has_any_sub)
        self.btn_none.setEnabled(has_any_sub)
        self.dl_btn.setEnabled(has_any_sub and self.dl_progress.isHidden())
        self._main_stack.switch_to(2, animate=True)
        if has_any_sub:
            for r, p in enumerate(pages):
                if p.get("subtitles"):
                    self._preview_row(r)
                    break
        else:
            self._prev_empty.set_content("当前视频无可用字幕", "已加载分P列表，但未检测到外挂或 CC 字幕轨道")
            self._prev_stack.setCurrentWidget(self._prev_empty)

    def _on_page_clicked(self, row, _col):
        self._preview_row(row)

    def _preview_row(self, row):
        self._preview_request = None
        self.preview_count_pill.setText("0 条")
        self._prev_stack.setCurrentWidget(self._prev_empty)
        w = self.page_table.cellWidget(row, 3)
        if not w:
            return
        combo = w.findChild(ModernComboBox)
        sub = combo.currentData() if combo else None
        if not sub:
            self._prev_stack.setCurrentWidget(self._prev_empty)
            return
        from subtitle_tab import SubtitleContentThread
        th = SubtitleContentThread(sub)
        self._preview_request = th
        th.content_ready.connect(lambda lines, sub: self._on_content_ready(lines, sub)
                                 if th is self._preview_request else None)
        th.error_occurred.connect(lambda e: self.notifyRequested.emit(f"预览字幕失败：{e}", "error")
                                  if th is self._preview_request else None)
        self._track(th)
        th.start()

    def _on_content_ready(self, lines, _sub):
        if not lines:
            self.preview_count_pill.setText("0 条")
            self._prev_stack.setCurrentWidget(self._prev_empty)
            return
        show_n = min(len(lines), 400)
        self.preview_table.setRowCount(show_n)
        for i in range(show_n):
            item = lines[i]
            idx_i = QTableWidgetItem(str(i + 1))
            idx_i.setTextAlignment(Qt.AlignCenter)
            self.preview_table.setItem(i, 0, idx_i)
            t1 = format_duration(item.get("from", 0))
            t2 = format_duration(item.get("to", 0))
            ti = QTableWidgetItem(f"{t1} → {t2}")
            ti.setTextAlignment(Qt.AlignCenter)
            self.preview_table.setItem(i, 1, ti)
            self.preview_table.setItem(i, 2, QTableWidgetItem(str(item.get("content") or "")))
        self.preview_count_pill.setText(f"{len(lines)} 条")
        self.preview_count_pill.set_tone("brand")
        self._prev_stack.setCurrentWidget(self.preview_table)

    def _set_all_checked(self, checked):
        for r in range(self.page_table.rowCount()):
            w = self.page_table.cellWidget(r, 0)
            if w:
                cb = w.findChild(ModernCheckBox)
                if cb and cb.isEnabled():
                    cb.setChecked(checked)

    def _download_selected(self):
        picked = []
        for r in range(min(self.page_table.rowCount(), len(self._pages_data))):
            cw = self.page_table.cellWidget(r, 0)
            cb = cw.findChild(ModernCheckBox) if cw else None
            if not cb or not cb.isChecked():
                continue
            lw = self.page_table.cellWidget(r, 3)
            combo = lw.findChild(ModernComboBox) if lw else None
            sub = combo.currentData() if combo else None
            if sub:
                p = dict(self._pages_data[r])
                p["subtitles"] = [sub]
                picked.append(p)
        if not picked:
            self.notifyRequested.emit("请先勾选包含字幕的分P", "warning")
            return
        save_dir = self.path_picker.text()
        if not save_dir:
            self.notifyRequested.emit("请选择保存目录", "warning")
            return
        from subtitle_tab import SubtitleDownloadThread
        self.dl_progress.setVisible(True)
        self.dl_progress.setValue(0)
        self.dl_btn.setEnabled(False)
        th = SubtitleDownloadThread(picked, save_dir, self._video_title)
        th.progress_updated.connect(lambda pct, _m: self.dl_progress.setValueSmooth(pct))
        th.download_finished.connect(
            lambda ok, m: (
                self.dl_progress.setVisible(False),
                self.dl_btn.setEnabled(any(p.get("subtitles") for p in self._pages_data)),
                self.notifyRequested.emit(f"字幕下载{'完成' if ok else '失败'}：{m}", "success" if ok else "error"),
            )
        )
        self._track(th)
        th.start()

    def cleanup(self):
        pass
