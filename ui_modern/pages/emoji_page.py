# -*- coding: utf-8 -*-
import os
import threading
from PyQt5.QtCore import QRect, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import (
    QFrame,
    QAbstractScrollArea,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..adapters.media_helpers import make_rounded_pixmap
from ..animations import SmoothProgressBar
from ..components.buttons import ModernButton
from ..components.cards import Divider, ModernCard, StatusPill
from ..components.combo import ModernComboBox
from ..components.inputs import ModernLineEdit, PathPicker, SearchInput
from ..components.segmented import ModernSubTabs
from ..components.states import EmptyStateWidget, LoadingStateWidget
from ..components.tables import ModernListWidget
from ..icons import svg_pixmap
from ..theme import COLORS, dp, make_font


class _EmojiGrid(QAbstractScrollArea):
    """Paint viewport rows only. Selection belongs to the data, never to a tile."""

    toggled = pyqtSignal()

    def __init__(self, loader, parent):
        super().__init__(parent)
        self.loader = loader
        self.items = []
        self.selected = set()
        self._images = {}
        self._callbacks = {}
        self._hover = -1
        self._placeholder = svg_pixmap("smile", size=24, color=COLORS["text_muted"])
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fetch_visible)
        self.setFrameShape(QFrame.NoFrame)
        self.setFont(make_font("small", px=11.5))
        self.setMouseTracking(True)
        self.verticalScrollBar().setSingleStep(dp(62))

    def set_items(self, items):
        self.items = items
        self.selected.clear()
        self._hover = -1
        self.verticalScrollBar().setValue(0)
        self._layout()

    def _columns(self):
        return max(1, (self.viewport().width() - dp(4)) // dp(116))

    def _layout(self):
        cols = self._columns()
        rows = (len(self.items) + cols - 1) // cols
        height = self.viewport().height()
        bar = self.verticalScrollBar()
        bar.setPageStep(height)
        bar.setRange(0, max(0, rows * dp(124) - height))
        self.viewport().update()
        self._timer.start(20)

    def suspend(self):
        self._timer.stop()
        for url, callback in self._callbacks.items():
            self.loader.cancel(url, callback)
        self._callbacks.clear()

    def hideEvent(self, event):
        self.suspend()
        super().hideEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._layout()

    def showEvent(self, event):
        super().showEvent(event)
        self._layout()

    def scrollContentsBy(self, dx, dy):
        self._hover = -1
        self.viewport().update()
        self._timer.start(45)

    def _visible(self, margin=0):
        top = self.verticalScrollBar().value()
        cols = self._columns()
        first = max(0, top // dp(124) - margin)
        end = (top + self.viewport().height() + dp(124) - 1) // dp(124) + margin
        return range(first * cols, min(end * cols, len(self.items)))

    def _rect(self, i):
        row, col = divmod(i, self._columns())
        stride = (self.viewport().width() - dp(4)) // self._columns()
        return QRect(dp(2) + col * stride + max(0, (stride - dp(106)) // 2),
                     dp(2) + row * dp(124) - self.verticalScrollBar().value(),
                     dp(106), dp(114))

    def _url(self, i):
        item = self.items[i]
        return item.get("url") or item.get("gif_url")

    def _fetch_visible(self):
        if not self.isVisible() or self.loader is None:
            return
        visible = self._visible()
        urls = dict.fromkeys(self._url(i) for i in visible)
        urls.update(dict.fromkeys(self._url(i) for i in self._visible(1)))
        self._images = {k: v for k, v in self._images.items() if k in urls}
        for url in self._callbacks.keys() - urls.keys():
            self.loader.cancel(url, self._callbacks.pop(url))
        for url in urls:
            if url in self._images or url in self._callbacks:
                continue
            def ready(_normalized, pm, key=url):
                self._callbacks.pop(key, None)
                if pm is not None and not pm.isNull():
                    self._images[key] = make_rounded_pixmap(pm, dp(64), dp(64), radius=dp(6), cover_crop=False)
                    self.viewport().update()
            self._callbacks[url] = ready
            self.loader.fetch(url, ready)

    def paintEvent(self, event):
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.Antialiasing)
        metrics = self.fontMetrics()
        for i in self._visible():
            rect = self._rect(i)
            if not event.rect().intersects(rect):
                continue
            selected = i in self.selected
            border = COLORS["brand"] if selected or i == self._hover else COLORS["divider"]
            painter.setPen(QPen(QColor(border), 2 if selected else 1))
            painter.setBrush(QColor(COLORS["brand_tint"] if selected else "#FFFFFF"))
            painter.drawRoundedRect(rect, dp(8), dp(8))
            pm = self._images.get(self._url(i), self._placeholder)
            size = dp(64) if pm is not self._placeholder else dp(24)
            painter.drawPixmap(QRect(rect.x() + (rect.width() - size) // 2,
                                     rect.y() + dp(12) + (dp(64) - size) // 2, size, size), pm)
            item = self.items[i]
            label = str(item.get("text") or item.get("name") or "表情").strip("[]")
            painter.setPen(QColor(COLORS["text_secondary"]))
            painter.drawText(rect.adjusted(dp(5), dp(80), -dp(5), -dp(6)), Qt.AlignCenter,
                             metrics.elidedText(label, Qt.ElideRight, rect.width() - dp(10)))
        painter.end()

    def _index_at(self, pos):
        col = (pos.x() - dp(2)) // max(1, (self.viewport().width() - dp(4)) // self._columns())
        row = (pos.y() + self.verticalScrollBar().value()) // dp(124)
        i = row * self._columns() + col
        return i if 0 <= i < len(self.items) and self._rect(i).contains(pos) else -1

    def mouseMoveEvent(self, event):
        i = self._index_at(event.pos())
        if i != self._hover:
            self._hover = i
            self.viewport().setCursor(Qt.PointingHandCursor if i >= 0 else Qt.ArrowCursor)
            self.viewport().setToolTip(str(self.items[i].get("text") or "") if i >= 0 else "")
            self.viewport().update()

    def leaveEvent(self, event):
        self._hover = -1
        self.viewport().update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        i = self._index_at(event.pos())
        if event.button() == Qt.LeftButton and i >= 0:
            self.selected.symmetric_difference_update({i})
            self.viewport().update(self._rect(i).adjusted(-2, -2, 2, 2))
            self.toggled.emit()


class EmojiPage(QWidget):
    notifyRequested = pyqtSignal(str, str)
    _pkgsLoaded = pyqtSignal(int, object)
    _detailLoaded = pyqtSignal(int, object, str)
    _loadError = pyqtSignal(int, str)

    def __init__(self, config=None, cookie_provider=None, cover_loader=None, parent=None):
        super().__init__(parent)
        self._config = config
        self._cookie_provider = cookie_provider
        self._cover_loader = cover_loader
        self._parser = None
        self._tab_index = 0
        self._packages_by_tab = {0: [], 1: [], 2: []}
        self._current_pkg = None
        self._all_emotes = []
        self._dl_thread = None

        self._request = 0
        self._detail_request = 0
        self._visible_packages = []
        self._detailLoaded.connect(self._on_detail)
        self._pkgsLoaded.connect(self._on_pkgs_loaded)
        self._loadError.connect(self._on_load_error)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(dp(12))

        card = ModernCard(padding=16, spacing=12, parent=self)
        cl = card.content_layout()

        self.sub_tabs = ModernSubTabs(["我的表情包", "所有表情包", "按 ID 查询"], parent=card)
        self.sub_tabs.currentIndexChanged.connect(self._on_subtab_changed)
        cl.addWidget(self.sub_tabs)

        tb = QHBoxLayout()
        tb.setContentsMargins(0, 0, 0, 0)
        tb.setSpacing(dp(10))

        self.refresh_btn = ModernButton("刷新列表", role="primary", icon_name="refresh", compact=True, parent=card)
        self.refresh_btn.clicked.connect(self._load_current_tab)
        tb.addWidget(self.refresh_btn)

        biz_lbl = QLabel("场景", card)
        biz_lbl.setFont(make_font("caption"))
        biz_lbl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        tb.addWidget(biz_lbl)

        self.biz_combo = ModernComboBox(compact=True, parent=card)
        self.biz_combo.setMinimumWidth(dp(92))
        self.biz_combo.setMaximumWidth(dp(120))
        self.biz_combo.addItem("评论区", "reply")
        self.biz_combo.addItem("动态", "dynamic")
        self.biz_combo.currentIndexChanged.connect(self._change_business)
        tb.addWidget(self.biz_combo)

        self.id_input = ModernLineEdit(placeholder="输入表情包 ID（多个用逗号分隔）", compact=True, parent=card)
        self.id_input.setMinimumWidth(dp(130))
        self.id_input.setMaximumWidth(dp(240))
        self.id_input.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.id_input.setVisible(False)
        self.id_input.returnPressed.connect(self._load_current_tab)
        tb.addWidget(self.id_input, 1)
        self._toolbar = tb

        self.login_pill = StatusPill("未登录 (仅免费包)", tone="warning", parent=card)
        tb.addWidget(self.login_pill)
        tb.addStretch(1)

        self.sel_pill = StatusPill("已选 0 个", tone="neutral", parent=card)
        tb.addWidget(self.sel_pill)
        cl.addLayout(tb)

        self._splitter = QSplitter(Qt.Horizontal, card)
        self._splitter.setHandleWidth(dp(10))

        left_wrap = QWidget(self._splitter)
        ll = QVBoxLayout(left_wrap)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(dp(8))
        left_wrap.setMinimumWidth(dp(210))
        left_wrap.setMaximumWidth(dp(300))

        self.pkg_search = SearchInput(placeholder="搜索表情包...", compact=True, parent=left_wrap)
        self.pkg_search.setEnabled(False)
        self.pkg_search.textChanged.connect(self._filter_pkg_list)
        ll.addWidget(self.pkg_search)

        self._pkg_stack = QStackedWidget(left_wrap)
        self._pkg_empty = EmptyStateWidget(
            icon_name="smile",
            title="暂无表情包",
            description="点击上方按钮加载表情包列表",
            compact=True,
            parent=self._pkg_stack,
        )
        self._pkg_stack.addWidget(self._pkg_empty)

        self.pkg_list = ModernListWidget(parent=self._pkg_stack)
        self.pkg_list.setUniformItemSizes(True)
        self.pkg_list.currentRowChanged.connect(self._on_pkg_clicked)
        self._pkg_stack.addWidget(self.pkg_list)
        self._pkg_stack.setCurrentWidget(self._pkg_empty)
        ll.addWidget(self._pkg_stack, 1)
        self._splitter.addWidget(left_wrap)

        right_wrap = QWidget(self._splitter)
        rl = QVBoxLayout(right_wrap)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(dp(8))

        self.emote_search = SearchInput(placeholder="搜索当前表情包内的表情...", compact=True, parent=right_wrap)
        self.emote_search.setEnabled(False)
        self.emote_search.textChanged.connect(lambda _t: self._render_current_pkg())
        rl.addWidget(self.emote_search)

        self._grid_stack = QStackedWidget(right_wrap)
        self._empty = EmptyStateWidget(
            icon_name="smile",
            title="点击「刷新列表」浏览表情包",
            description="在左侧选择表情包，勾选需要的表情后即可批量保存",
            parent=self._grid_stack,
        )
        self._grid_stack.addWidget(self._empty)

        self._loading = LoadingStateWidget("正在加载表情包...", parent=self._grid_stack)
        self._grid_stack.addWidget(self._loading)

        self._scroll = _EmojiGrid(self._cover_loader, self._grid_stack)
        self._scroll.toggled.connect(self._sync_sel)
        self._grid_stack.addWidget(self._scroll)
        rl.addWidget(self._grid_stack, 1)

        self._splitter.addWidget(right_wrap)
        self._splitter.setSizes([dp(230), dp(720)])
        self._splitter.setStretchFactor(0, 0)
        self._splitter.setStretchFactor(1, 1)
        cl.addWidget(self._splitter, 1)

        cl.addWidget(Divider(parent=card))

        self.progress_bar = SmoothProgressBar(card)
        self.progress_bar.setVisible(False)
        cl.addWidget(self.progress_bar)

        brow = QHBoxLayout()
        brow.setContentsMargins(0, 0, 0, 0)
        brow.setSpacing(dp(8))

        pl = QLabel("保存到", card)
        pl.setFont(make_font("caption"))
        pl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        brow.addWidget(pl)

        self.path_picker = PathPicker(path=self._default_save_dir(), height=34, parent=card)
        self.path_picker.setMinimumWidth(dp(120))
        self.path_picker.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.path_picker.edit.setMinimumWidth(dp(40))
        self.path_picker.edit.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        brow.addWidget(self.path_picker, 1)

        self.btn_all = ModernButton("全选", role="secondary", compact=True, parent=card)
        self.btn_all.setEnabled(False)
        self.btn_all.clicked.connect(lambda: self._set_all_selected(True))
        brow.addWidget(self.btn_all)

        self.btn_none = ModernButton("全不选", role="secondary", compact=True, parent=card)
        self.btn_none.setEnabled(False)
        self.btn_none.clicked.connect(lambda: self._set_all_selected(False))
        brow.addWidget(self.btn_none)

        self.dl_pkg_btn = ModernButton("下载整包", role="secondary", icon_name="layers", compact=True, parent=card)
        self.dl_pkg_btn.setEnabled(False)
        self.dl_pkg_btn.clicked.connect(lambda: self._start_download(whole_pkg=True))
        brow.addWidget(self.dl_pkg_btn)

        self.dl_sel_btn = ModernButton("下载选中", role="primary", icon_name="download", compact=True, parent=card)
        self.dl_sel_btn.setEnabled(False)
        self.dl_sel_btn.clicked.connect(lambda: self._start_download(whole_pkg=False))
        brow.addWidget(self.dl_sel_btn)

        self.cancel_btn = ModernButton("取消", role="danger", compact=True, parent=card)
        self.cancel_btn.setVisible(False)
        self.cancel_btn.clicked.connect(self._cancel_download)
        brow.addWidget(self.cancel_btn)

        cl.addLayout(brow)
        root.addWidget(card, 1)

    def _default_save_dir(self):
        if self._config:
            p = self._config.get_app_setting("emoji_last_save_path") or self._config.get_app_setting("default_save_path")
            if p:
                return p
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return os.path.join(root, "B站下载")

    def _get_parser(self):
        cookies, csrf = ({}, "")
        if callable(self._cookie_provider):
            cookies, csrf = self._cookie_provider()
        logged = bool(cookies.get("SESSDATA"))
        self.login_pill.setText("已登录" if logged else "未登录 (仅免费包)")
        self.login_pill.set_tone("success" if logged else "warning")
        if self._parser is None:
            from emoji_parser import EmojiParser
            self._parser = EmojiParser(config=self._config, cookies=cookies, csrf_token=csrf)
        else:
            self._parser.update_cookies(cookies, csrf)
        return self._parser

    def _change_business(self, _index):
        self._packages_by_tab = {0: [], 1: [], 2: []}
        self._on_subtab_changed(self._tab_index)
        if self._tab_index != 2 or self.id_input.text().strip():
            self._load_current_tab()

    def _on_subtab_changed(self, idx):
        self._request += 1
        self.refresh_btn.set_loading(False)
        self._tab_index = idx
        self.id_input.setVisible(idx == 2)
        self._toolbar.invalidate()
        self.refresh_btn.setText("查询" if idx == 2 else "刷新列表")
        self._current_pkg = None
        self._populate_pkg_list()

    def _load_current_tab(self):
        idx = self._tab_index
        biz = self.biz_combo.currentData() or "reply"
        ids_raw = self.id_input.text().strip()
        ids = [x.strip() for x in ids_raw.replace("，", ",").split(",") if x.strip()]
        if idx == 2 and (not ids or not all(x.isdecimal() for x in ids)):
            self.notifyRequested.emit("请输入至少一个表情包 ID", "warning")
            return
        self._request += 1
        request = self._request
        self._detail_request += 1
        try:
            p = self._get_parser()
        except Exception as exc:
            self._on_load_error(request, str(exc))
            return
        self.dl_pkg_btn.setEnabled(False)
        self.dl_sel_btn.setEnabled(False)
        self.btn_all.setEnabled(False)
        self.btn_none.setEnabled(False)
        self._pkg_stack.setEnabled(False)
        self.pkg_search.setEnabled(False)
        self.emote_search.setEnabled(False)
        self.refresh_btn.set_loading(True, "加载中...")
        self._grid_stack.setCurrentWidget(self._loading)

        def _worker():
            try:
                if idx == 0:
                    res = p.get_my_emojis(business=biz)
                elif idx == 1:
                    res = p.get_all_emojis(business=biz)
                else:
                    res = p.get_package_detail(ids, business=biz)
                if not res.get("success"):
                    raise ValueError(res.get("error") or "获取表情包失败")
                data = res.get("data") or []
                if isinstance(data, dict):
                    data = data.get("all_packages") or data.get("user_packages") or []
                self._pkgsLoaded.emit(request, [pkg for pkg in data if isinstance(pkg, dict)])
            except Exception as e:
                self._loadError.emit(request, str(e))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_pkgs_loaded(self, request, pkgs):
        if request != self._request:
            return
        self.refresh_btn.set_loading(False)
        self._packages_by_tab[self._tab_index] = pkgs
        self._current_pkg = None
        self._populate_pkg_list()

    def _on_load_error(self, request, err):
        if request != self._request:
            return
        self.refresh_btn.set_loading(False)
        self._populate_pkg_list()
        self.notifyRequested.emit(f"加载表情包失败：{err}", "error")

    def _populate_pkg_list(self):
        self._pkg_stack.setEnabled(True)
        self._filter_pkg_list(self.pkg_search.text())

    def _filter_pkg_list(self, kw):
        k = (kw or "").strip().lower()
        pkgs = self._packages_by_tab.get(self._tab_index, [])
        self.pkg_search.setEnabled(bool(pkgs))
        self._visible_packages = []
        names = []
        current = 0
        for pkg in pkgs:
            name = str(pkg.get("text") or pkg.get("name") or f"表情包 #{pkg.get('id', '')}")
            if k and k not in name.lower():
                continue
            cnt = len(pkg.get("emote") or [])
            if pkg is self._current_pkg:
                current = len(names)
            self._visible_packages.append(pkg)
            names.append(f"{name}  ({cnt or '待加载'})")
        # Keep nested emote dictionaries in Python, outside QVariant conversion.
        self.pkg_list.blockSignals(True)
        self.pkg_list.clear()
        self.pkg_list.addItems(names)
        self.pkg_list.setCurrentRow(current if names else -1)
        self.pkg_list.blockSignals(False)
        self._on_pkg_clicked(self.pkg_list.currentRow())
        if self.pkg_list.count() > 0:
            self._pkg_stack.setCurrentWidget(self.pkg_list)
        elif not pkgs:
            hint = "输入表情包 ID 后点击查询" if self._tab_index == 2 else "点击上方「刷新列表」加载表情包"
            self._pkg_empty.set_content("暂无表情包", hint, "smile")
            self._pkg_stack.setCurrentWidget(self._pkg_empty)
        else:
            self._pkg_empty.set_content("未找到匹配表情包", "尝试更换或清空搜索关键词", "search")
            self._pkg_stack.setCurrentWidget(self._pkg_empty)

    def _on_pkg_clicked(self, row):
        self._detail_request += 1
        request = self._detail_request
        pkg = self._visible_packages[row] if 0 <= row < len(self._visible_packages) else None
        self._current_pkg = pkg
        self._render_current_pkg()
        if not pkg or pkg.get("emote") or not pkg.get("id") or self._tab_index == 2 or pkg.get("emote_loaded"):
            return
        self._grid_stack.setCurrentWidget(self._loading)
        self.emote_search.setEnabled(False)
        parser = self._get_parser()
        biz = self.biz_combo.currentData() or "reply"

        def worker():
            try:
                res = parser.get_package_detail(pkg["id"], business=biz)
                if not res.get("success"):
                    raise ValueError(res.get("error") or "获取详情失败")
                detail = next((p for p in res.get("data") or [] if str(p.get("id")) == str(pkg["id"])), {})
                self._detailLoaded.emit(request, detail.get("emote") or [], "")
            except Exception as exc:
                self._detailLoaded.emit(request, [], str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_detail(self, request, emotes, error):
        if request != self._detail_request:
            return
        if error:
            self.notifyRequested.emit(f"加载表情详情失败：{error}", "error")
        else:
            self._current_pkg.update(emote=emotes, emote_loaded=True, emote_count=len(emotes))
            item = self.pkg_list.currentItem()
            if item:
                item.setText(f"{item.text().rsplit('  (', 1)[0]}  ({len(emotes)})")
        self._render_current_pkg()

    def _render_current_pkg(self):
        self._all_emotes = []
        if not self._current_pkg:
            self._scroll.set_items([])
            self.emote_search.setEnabled(False)
            if self._tab_index == 2:
                self._empty.set_content("输入 ID 查询指定表情包", "支持多个表情包 ID（使用逗号分隔），查询后勾选即可下载")
            else:
                self._empty.set_content("点击「刷新列表」浏览表情包", "在左侧选择表情包，勾选需要的表情后即可批量保存")
            self._grid_stack.setCurrentWidget(self._empty)
            self._sync_sel()
            return
        self.emote_search.setEnabled(True)
        kw = self.emote_search.text().strip().lower()
        self._all_emotes = [e for e in self._current_pkg.get("emote") or [] if e.get("url") or e.get("gif_url")]
        emotes = [e for e in self._all_emotes if kw in str(e.get("text") or "").lower()]
        if not emotes:
            self._scroll.set_items([])
            self._empty.set_content("该表情包暂无可下载图片", "尝试选择其他表情包或清空搜索关键词")
            self._grid_stack.setCurrentWidget(self._empty)
            self._sync_sel()
            return
        self._scroll.set_items(emotes)
        self._grid_stack.setCurrentWidget(self._scroll)
        self._sync_sel()

    def _set_all_selected(self, sel):
        self._scroll.selected = set(range(len(self._scroll.items))) if sel else set()
        self._scroll.viewport().update()
        self._sync_sel()

    def _sync_sel(self):
        total = len(self._scroll.items)
        sel_cnt = len(self._scroll.selected)
        self.sel_pill.setText(f"已选 {sel_cnt} 个")
        self.sel_pill.set_tone("brand" if sel_cnt > 0 else "neutral")
        self.btn_all.setEnabled(total > 0 and sel_cnt < total)
        self.btn_none.setEnabled(sel_cnt > 0)
        self.dl_sel_btn.setEnabled(sel_cnt > 0 and self._dl_thread is None)
        self.dl_pkg_btn.setEnabled(bool(self._all_emotes) and self._dl_thread is None)

    def _start_download(self, whole_pkg=False):
        if self._dl_thread is not None:
            return
        emotes = self._all_emotes if whole_pkg else [self._scroll.items[i] for i in sorted(self._scroll.selected)]
        if not emotes:
            self.notifyRequested.emit("请先勾选要下载的表情", "warning")
            return
        save_dir = self.path_picker.text()
        if not save_dir:
            self.notifyRequested.emit("请选择保存目录", "warning")
            return
        if self._config:
            self._config.set_app_setting("emoji_last_save_path", save_dir)

        from emoji_tab import EmojiDownloadThread
        pkg_name = str((self._current_pkg or {}).get("text") or "表情包")
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.cancel_btn.setVisible(True)
        self.dl_sel_btn.setEnabled(False)
        self.dl_pkg_btn.setEnabled(False)

        th = EmojiDownloadThread(emotes, save_dir, package_name=pkg_name)
        th.progress_updated.connect(lambda cur, tot, _n: self.progress_bar.setValueSmooth(int(cur * 100 / max(1, tot))))
        th.all_finished.connect(self._on_dl_finished)
        th.finished.connect(self._reset_download)
        th.error_occurred.connect(lambda e: self.notifyRequested.emit(f"下载失败：{e}", "error"))
        self._dl_thread = th
        th.start()

    def _cancel_download(self):
        if self._dl_thread is not None:
            self._dl_thread.stop()

    def _reset_download(self):
        self._dl_thread = None
        self.progress_bar.setVisible(False)
        self.cancel_btn.setVisible(False)
        self._sync_sel()

    def _on_dl_finished(self, ok_cnt, fail_cnt):
        if self._dl_thread and self._dl_thread._stop_flag:
            self.notifyRequested.emit("表情下载已取消", "warning")
            return
        self.notifyRequested.emit(f"表情下载完成：成功 {ok_cnt} 个，失败 {fail_cnt} 个", "success" if fail_cnt == 0 else "warning")

    def cleanup(self):
        self._request += 1
        self._detail_request += 1
        self._scroll.suspend()
        if self._dl_thread is not None and self._dl_thread.isRunning():
            try:
                self._dl_thread.stop()
            except Exception:
                pass
