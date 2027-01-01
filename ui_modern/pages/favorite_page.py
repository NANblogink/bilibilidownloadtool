# -*- coding: utf-8 -*-
from PyQt5.QtCore import QSize, Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidgetItem,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..adapters.media_helpers import format_duration, make_rounded_pixmap
from ..animations import AnimatedPageStack
from ..components.buttons import IconButton, ModernButton
from ..components.cards import ModernCard, StatusPill
from ..components.inputs import SearchInput
from ..components.states import EmptyStateWidget, ErrorStateWidget, LoadingStateWidget
from ..components.tables import ModernListWidget
from ..icons import svg_pixmap
from ..theme import COLORS, dp, make_font


class _FavVideoCard(QFrame):
    clicked = pyqtSignal(dict)
    doubleClicked = pyqtSignal(dict)

    def __init__(self, item_data, cover_loader=None, parent=None):
        super().__init__(parent)
        self.data = item_data
        self._selected = False
        self.setObjectName("modernFavCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(dp(196), dp(192))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(dp(8), dp(8), dp(8), dp(8))
        lay.setSpacing(dp(6))

        self.cover = QLabel(self)
        self.cover.setFixedSize(dp(180), dp(112))
        self.cover.setAlignment(Qt.AlignCenter)
        self.cover.setStyleSheet(
            f"background-color: {COLORS['surface_alt']}; border-radius: {dp(8)}px;"
        )
        self.cover.setPixmap(svg_pixmap("image", size=22, color=COLORS["text_muted"]))
        lay.addWidget(self.cover)

        title = str(item_data.get("title") or "未命名视频")
        self.title_lbl = QLabel(title, self)
        self.title_lbl.setFont(make_font("body", px=13, weight=55))
        self.title_lbl.setStyleSheet(f"color: {COLORS['text_primary']};")
        self.title_lbl.setWordWrap(True)
        self.title_lbl.setMaximumHeight(dp(38))
        self.title_lbl.setToolTip(title)
        lay.addWidget(self.title_lbl)

        meta = QHBoxLayout()
        meta.setContentsMargins(0, 0, 0, 0)
        up = str((item_data.get("upper") or {}).get("name") or item_data.get("author") or "")
        up_lbl = QLabel(up, self)
        up_lbl.setFont(make_font("small", px=11.5))
        up_lbl.setStyleSheet(f"color: {COLORS['text_muted']};")
        meta.addWidget(up_lbl, 1)

        dur = format_duration(item_data.get("duration", 0))
        dur_lbl = QLabel(dur, self)
        dur_lbl.setFont(make_font("small", px=11.5))
        dur_lbl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        meta.addWidget(dur_lbl)
        lay.addLayout(meta)

        self._apply_style()
        pic = item_data.get("cover") or item_data.get("pic") or ""
        if pic and cover_loader is not None:
            cover_loader.fetch(pic, self._on_cover)

    def _on_cover(self, _url, pm):
        if pm is not None and not pm.isNull():
            self.cover.setPixmap(make_rounded_pixmap(pm, dp(180), dp(112), radius=dp(8), cover_crop=True))

    def set_selected(self, selected):
        self._selected = bool(selected)
        self._apply_style()

    def is_selected(self):
        return self._selected

    def _apply_style(self):
        if self._selected:
            bg, bd, bw = COLORS["brand_tint"], COLORS["brand"], 1.5
        else:
            bg, bd, bw = "#FFFFFF", COLORS["border"], 1
        self.setStyleSheet(
            f"QFrame#modernFavCard {{ background-color: {bg}; border: {bw}px solid {bd}; border-radius: {dp(10)}px; }}"
            f"QFrame#modernFavCard:hover {{ border-color: {COLORS['brand']}; }}"
        )

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.set_selected(not self._selected)
            self.clicked.emit(self.data)
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.doubleClicked.emit(self.data)
        super().mouseDoubleClickEvent(event)


class FavoritePage(QWidget):
    loginRequested = pyqtSignal()
    refreshFoldersRequested = pyqtSignal()
    folderSelected = pyqtSignal(dict)
    parseSelectedRequested = pyqtSignal(list)
    downloadCoversRequested = pyqtSignal(list)

    def __init__(self, cover_loader=None, parent=None):
        super().__init__(parent)
        self._cover_loader = cover_loader
        self._folders = []
        self._items = []
        self._cards = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._splitter = QSplitter(Qt.Horizontal, self)
        self._splitter.setHandleWidth(dp(10))
        root.addWidget(self._splitter, 1)

        left_card = ModernCard(padding=14, spacing=10, parent=self._splitter)
        left_card.setMinimumWidth(dp(230))
        left_card.setMaximumWidth(dp(360))
        ll = left_card.content_layout()

        lh = QHBoxLayout()
        lh.setContentsMargins(0, 0, 0, 0)
        lh.setSpacing(dp(8))
        lt = QLabel("收藏夹", left_card)
        lt.setFont(make_font("card_title"))
        lt.setStyleSheet(f"color: {COLORS['text_primary']};")
        lh.addWidget(lt)
        self.folder_count_pill = StatusPill("0", tone="neutral", parent=left_card)
        lh.addWidget(self.folder_count_pill)
        lh.addStretch(1)
        self.refresh_btn = IconButton("refresh", tooltip="刷新收藏夹列表", size=30, icon_size=15, parent=left_card)
        self.refresh_btn.clicked.connect(self.refreshFoldersRequested.emit)
        lh.addWidget(self.refresh_btn)
        ll.addLayout(lh)

        self.folder_search = SearchInput(placeholder="搜索收藏夹...", compact=True, parent=left_card)
        self.folder_search.textChanged.connect(self._filter_folders)
        ll.addWidget(self.folder_search)

        self._left_stack = QStackedWidget(left_card)
        self._left_empty = EmptyStateWidget(
            icon_name="bookmark",
            title="暂未登录",
            description="登录账号后显示收藏夹列表",
            compact=True,
            parent=self._left_stack,
        )
        self._left_stack.addWidget(self._left_empty)

        self.folder_list = ModernListWidget(parent=self._left_stack)
        self.folder_list.setStyleSheet(
            "QListWidget { border: none; background: transparent; padding: 0px; }"
        )
        self.folder_list.itemClicked.connect(self._on_folder_clicked)
        self._left_stack.addWidget(self.folder_list)
        ll.addWidget(self._left_stack, 1)

        self._splitter.addWidget(left_card)

        right_card = ModernCard(padding=14, spacing=10, parent=self._splitter)
        right_card.setMinimumWidth(dp(420))
        rl = right_card.content_layout()

        rh = QHBoxLayout()
        rh.setContentsMargins(0, 0, 0, 0)
        rh.setSpacing(dp(8))
        self.content_title = QLabel("收藏内容", right_card)
        self.content_title.setFont(make_font("card_title"))
        self.content_title.setStyleSheet(f"color: {COLORS['text_primary']};")
        rh.addWidget(self.content_title)

        self.sel_pill = StatusPill("已选 0 项", tone="neutral", parent=right_card)
        rh.addWidget(self.sel_pill)
        rh.addStretch(1)

        self.btn_sel_all = ModernButton("全选", role="secondary", compact=True, parent=right_card)
        self.btn_sel_all.setEnabled(False)
        self.btn_sel_all.clicked.connect(lambda: self._set_all_selected(True))
        rh.addWidget(self.btn_sel_all)

        self.btn_clear_sel = ModernButton("取消选择", role="secondary", compact=True, parent=right_card)
        self.btn_clear_sel.setEnabled(False)
        self.btn_clear_sel.clicked.connect(lambda: self._set_all_selected(False))
        rh.addWidget(self.btn_clear_sel)

        self.btn_dl_cover = ModernButton("下载选中封面", role="secondary", icon_name="image", compact=True, parent=right_card)
        self.btn_dl_cover.setEnabled(False)
        self.btn_dl_cover.clicked.connect(lambda: self.downloadCoversRequested.emit(self.selected_items()))
        rh.addWidget(self.btn_dl_cover)

        self.btn_parse_sel = ModernButton("解析选中", role="primary", icon_name="play_circle", compact=True, parent=right_card)
        self.btn_parse_sel.setEnabled(False)
        self.btn_parse_sel.clicked.connect(lambda: self.parseSelectedRequested.emit(self.selected_items()))
        rh.addWidget(self.btn_parse_sel)
        rl.addLayout(rh)

        self._stack = AnimatedPageStack(right_card, duration=190, orientation="vertical", slide_px=8, bg_color=COLORS["card_bg"])

        self._st_login = EmptyStateWidget(
            icon_name="lock",
            title="登录后查看收藏夹",
            description="登录您的 B站账号，浏览全部收藏夹并批量解析视频或封面",
            action_text="立即登录",
            on_action=self.loginRequested.emit,
            parent=self._stack,
        )
        self._stack.addWidget(self._st_login)

        self._st_loading = LoadingStateWidget("正在加载收藏夹内容...", parent=self._stack)
        self._stack.addWidget(self._st_loading)

        self._st_empty = EmptyStateWidget(
            icon_name="bookmark",
            title="请选择左侧收藏夹",
            description="点击左侧任意收藏夹即可查看并批量选择其中的视频",
            parent=self._stack,
        )
        self._stack.addWidget(self._st_empty)

        self._st_error = ErrorStateWidget(
            title="收藏夹加载失败",
            detail="",
            retry_text="重新加载",
            on_retry=self.refreshFoldersRequested.emit,
            parent=self._stack,
        )
        self._stack.addWidget(self._st_error)

        self._grid_scroll = QScrollArea(self._stack)
        self._grid_scroll.setWidgetResizable(True)
        self._grid_scroll.setFrameShape(QFrame.NoFrame)
        self._grid_host = QWidget()
        self._grid_lay = QGridLayout(self._grid_host)
        self._grid_lay.setContentsMargins(dp(2), dp(2), dp(6), dp(8))
        self._grid_lay.setSpacing(dp(12))
        self._grid_lay.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self._grid_scroll.setWidget(self._grid_host)
        self._stack.addWidget(self._grid_scroll)

        rl.addWidget(self._stack, 1)
        self._splitter.addWidget(right_card)
        self._splitter.setSizes([dp(260), dp(760)])
        self._splitter.setStretchFactor(0, 0)
        self._splitter.setStretchFactor(1, 1)

        self.show_not_logged_in()

    def show_not_logged_in(self):
        self._folders = []
        self._items = []
        self.folder_list.clear()
        self.folder_count_pill.setText("0")
        self.folder_search.setEnabled(False)
        self.refresh_btn.setEnabled(False)
        self._left_empty.set_content("暂未登录", "登录账号后显示收藏夹列表", "lock")
        self._left_stack.setCurrentWidget(self._left_empty)
        self._stack.switch_to(self._stack.indexOf(self._st_login), animate=True)
        self._update_sel_state()

    def show_loading(self, msg="正在加载收藏夹内容..."):
        self._st_loading.set_message(msg)
        self._stack.switch_to(self._stack.indexOf(self._st_loading), animate=True)

    def show_error(self, detail):
        self._st_error.set_error("收藏夹加载失败", str(detail or "请检查网络连接或登录状态"))
        self._stack.switch_to(self._stack.indexOf(self._st_error), animate=True)

    def show_empty(self, title="暂无收藏内容", desc="当前收藏夹为空，或可选择左侧其他收藏夹"):
        self._st_empty.set_content(title, desc)
        self._stack.switch_to(self._stack.indexOf(self._st_empty), animate=True)

    def set_folders(self, folders):
        self._folders = list(folders or [])
        self.folder_count_pill.setText(str(len(self._folders)))
        self.folder_search.setEnabled(bool(self._folders))
        self.refresh_btn.setEnabled(True)
        self._filter_folders(self.folder_search.text())
        if self._folders and self._stack.currentWidget() in (self._st_login, self._st_loading):
            self.show_empty("请选择左侧收藏夹", "点击左侧任意收藏夹即可加载视频内容")

    def _filter_folders(self, keyword):
        kw = (keyword or "").strip().lower()
        self.folder_list.clear()
        for f in self._folders:
            title = str(f.get("title") or "未命名收藏夹")
            cnt = f.get("media_count", 0)
            if kw and kw not in title.lower():
                continue
            it = QListWidgetItem(f"{title}  ({cnt})")
            it.setData(Qt.UserRole, f)
            it.setToolTip(f"{title} · 共 {cnt} 项")
            self.folder_list.addItem(it)
        if self.folder_list.count() > 0:
            self._left_stack.setCurrentWidget(self.folder_list)
        elif not self._folders:
            self._left_empty.set_content("暂无收藏夹", "当前账号还没有收藏夹，可点击右上角刷新", "bookmark")
            self._left_stack.setCurrentWidget(self._left_empty)
        else:
            self._left_empty.set_content("未找到匹配收藏夹", "请尝试更换或清空搜索关键词", "search")
            self._left_stack.setCurrentWidget(self._left_empty)

    def _on_folder_clicked(self, item):
        data = item.data(Qt.UserRole)
        if isinstance(data, dict):
            self.content_title.setText(str(data.get("title") or "收藏内容"))
            self.show_loading("正在加载收藏夹视频...")
            self.folderSelected.emit(data)

    def set_folder_items(self, items):
        self._items = list(items or [])
        for c in self._cards:
            self._grid_lay.removeWidget(c)
            c.deleteLater()
        self._cards = []

        if not self._items:
            self.show_empty("该收藏夹暂无视频", "尝试切换其他收藏夹或点击刷新")
            self._update_sel_state()
            return

        for data in self._items:
            card = _FavVideoCard(data, cover_loader=self._cover_loader, parent=self._grid_host)
            card.clicked.connect(lambda _d: self._update_sel_state())
            card.doubleClicked.connect(lambda d: self.parseSelectedRequested.emit([d]))
            self._cards.append(card)

        self._relayout_cards()
        self._stack.switch_to(self._stack.indexOf(self._grid_scroll), animate=True)
        self._update_sel_state()

    def _relayout_cards(self):
        if not self._cards:
            return
        avail = max(dp(220), self._grid_scroll.viewport().width() - dp(16))
        cols = max(1, avail // dp(208))
        for idx, card in enumerate(self._cards):
            self._grid_lay.addWidget(card, idx // cols, idx % cols)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._relayout_cards()

    def _set_all_selected(self, selected):
        for c in self._cards:
            c.set_selected(selected)
        self._update_sel_state()

    def selected_items(self):
        return [c.data for c in self._cards if c.is_selected()]

    def _update_sel_state(self):
        total = len(self._cards)
        cnt = len(self.selected_items())
        self.sel_pill.setText(f"已选 {cnt} 项")
        self.sel_pill.set_tone("brand" if cnt > 0 else "neutral")
        self.btn_sel_all.setEnabled(total > 0 and cnt < total)
        self.btn_clear_sel.setEnabled(cnt > 0)
        self.btn_dl_cover.setEnabled(cnt > 0)
        self.btn_parse_sel.setEnabled(cnt > 0)
