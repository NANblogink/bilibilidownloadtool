# -*- coding: utf-8 -*-
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..adapters.media_helpers import make_rounded_pixmap
from ..animations import AnimatedPageStack
from ..components.buttons import ModernButton
from ..components.cards import ModernCard, SectionHeader, StatusPill
from ..components.states import EmptyStateWidget
from ..icons import svg_pixmap
from ..theme import COLORS, dp, make_font


class _ThumbItem(QFrame):
    clicked = pyqtSignal(int)

    def __init__(self, index, title, url, cover_loader=None, parent=None):
        super().__init__(parent)
        self.index = index
        self.url = url
        self._selected = False
        self.setObjectName("modernCoverThumb")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(dp(156), dp(122))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(dp(6), dp(6), dp(6), dp(6))
        lay.setSpacing(dp(4))

        self.img = QLabel(self)
        self.img.setFixedSize(dp(144), dp(84))
        self.img.setAlignment(Qt.AlignCenter)
        self.img.setStyleSheet(f"background-color: {COLORS['surface_alt']}; border-radius: {dp(6)}px;")
        self.img.setPixmap(svg_pixmap("image", size=18, color=COLORS["text_muted"]))
        lay.addWidget(self.img)

        lbl = QLabel(title, self)
        lbl.setFont(make_font("small", px=11.5))
        lbl.setStyleSheet(f"color: {COLORS['text_regular']};")
        lbl.setToolTip(title)
        lay.addWidget(lbl)

        self._apply_style()
        if url and cover_loader is not None:
            cover_loader.fetch(url, self._on_img)

    def _on_img(self, _u, pm):
        if pm is not None and not pm.isNull():
            self.img.setPixmap(make_rounded_pixmap(pm, dp(144), dp(84), radius=dp(6), cover_crop=True))

    def set_selected(self, sel):
        self._selected = bool(sel)
        self._apply_style()

    def _apply_style(self):
        if self._selected:
            bg, bd, bw = COLORS["brand_tint"], COLORS["brand"], 1.5
        else:
            bg, bd, bw = "#FFFFFF", COLORS["border"], 1
        self.setStyleSheet(
            f"QFrame#modernCoverThumb {{ background-color: {bg}; border: {bw}px solid {bd}; border-radius: {dp(8)}px; }}"
            f"QFrame#modernCoverThumb:hover {{ border-color: {COLORS['brand']}; }}"
        )

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit(self.index)
        super().mouseReleaseEvent(event)


class CoverPage(QWidget):
    saveCurrentRequested = pyqtSignal(dict)
    batchDownloadRequested = pyqtSignal(list)
    coverAvailabilityChanged = pyqtSignal(bool, bool)

    def __init__(self, cover_loader=None, parent=None):
        super().__init__(parent)
        self._cover_loader = cover_loader
        self._covers = []  # list[{title, url}]
        self._current_index = -1
        self._current_pixmap = None
        self._thumbs = []
        self._last_info_ref = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._stack = AnimatedPageStack(self, duration=190, orientation="vertical", slide_px=8, bg_color=COLORS["bg"])
        root.addWidget(self._stack, 1)

        empty_card = ModernCard(padding=24, spacing=0, parent=self._stack)
        self._empty = EmptyStateWidget(
            icon_name="image",
            title="暂无可预览封面",
            description="解析视频链接后，可高清预览并保存单张或批量下载原图封面",
            parent=empty_card,
        )
        empty_card.content_layout().addWidget(self._empty, 1)
        self._stack.addWidget(empty_card)

        content = QWidget(self._stack)
        c_lay = QVBoxLayout(content)
        c_lay.setContentsMargins(0, 0, 0, 0)
        c_lay.setSpacing(dp(12))

        self._splitter = QSplitter(Qt.Vertical, content)
        self._splitter.setHandleWidth(dp(10))

        prev_card = ModernCard(padding=16, spacing=10, parent=self._splitter)
        pl = prev_card.content_layout()

        self.res_pill = StatusPill("原图", tone="neutral", parent=prev_card)
        self._header = SectionHeader("封面预览", "", right_widget=self.res_pill, parent=prev_card)
        pl.addWidget(self._header)

        self.preview_label = QLabel(prev_card)
        self.preview_label.setAlignment(Qt.AlignCenter)
        self.preview_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.preview_label.setMinimumHeight(dp(220))
        self.preview_label.setStyleSheet(
            f"background-color: {COLORS['surface_alt']}; border: 1px solid {COLORS['divider']}; border-radius: {dp(10)}px;"
        )
        pl.addWidget(self.preview_label, 1)
        self._splitter.addWidget(prev_card)

        self._strip_card = ModernCard(padding=14, spacing=8, parent=self._splitter)
        sl = self._strip_card.content_layout()
        self._strip_header = SectionHeader("封面列表", "", parent=self._strip_card)
        sl.addWidget(self._strip_header)

        self._thumb_scroll = QScrollArea(self._strip_card)
        self._thumb_scroll.setWidgetResizable(True)
        self._thumb_scroll.setFrameShape(QFrame.NoFrame)
        self._thumb_scroll.setFixedHeight(dp(138))
        self._thumb_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._thumb_host = QWidget()
        self._thumb_lay = QHBoxLayout(self._thumb_host)
        self._thumb_lay.setContentsMargins(0, 0, 0, dp(4))
        self._thumb_lay.setSpacing(dp(10))
        self._thumb_lay.addStretch(1)
        self._thumb_scroll.setWidget(self._thumb_host)
        sl.addWidget(self._thumb_scroll)

        self._splitter.addWidget(self._strip_card)
        self._splitter.setStretchFactor(0, 1)
        self._splitter.setStretchFactor(1, 0)
        c_lay.addWidget(self._splitter, 1)

        self._stack.addWidget(content)
        self._stack.setCurrentIndex(0)

    def set_covers_from_video_info(self, video_info):
        if video_info is self._last_info_ref and (video_info is not None or not self._covers):
            return
        self._last_info_ref = video_info
        covers = []
        seen_urls = set()

        def _add(title, url):
            if not url:
                return
            if url.startswith("//"):
                url = "https:" + url
            if url in seen_urls:
                return
            seen_urls.add(url)
            covers.append({"title": title or "视频封面", "url": url})

        if isinstance(video_info, dict) and video_info.get("success"):
            _add(video_info.get("title") or "主封面", video_info.get("pic") or "")
            for sec_key in ("bangumi_info", "cheese_info"):
                sec = video_info.get(sec_key)
                if isinstance(sec, dict):
                    _add(sec.get("title") or "主封面", sec.get("cover") or "")
                    for ep in sec.get("episodes") or []:
                        _add(ep.get("ep_title") or ep.get("title") or "分集封面", ep.get("cover") or "")
            for ep in (video_info.get("episodes") or []) + (video_info.get("collection") or []):
                if isinstance(ep, dict):
                    _add(ep.get("title") or "分P封面", ep.get("cover") or ep.get("pic") or "")

        self._covers = covers
        for t in self._thumbs:
            self._thumb_lay.removeWidget(t)
            t.deleteLater()
        self._thumbs = []
        self._current_index = -1
        self._current_pixmap = None

        if not self._covers:
            self._stack.switch_to(0, animate=True)
            self.coverAvailabilityChanged.emit(False, False)
            return

        multi = len(self._covers) > 1
        self._strip_card.setVisible(multi)
        self._strip_header.set_title(f"封面列表（共 {len(self._covers)} 张）")

        if multi:
            for i, c in enumerate(self._covers):
                th = _ThumbItem(i, c["title"], c["url"], cover_loader=self._cover_loader, parent=self._thumb_host)
                th.clicked.connect(self._select_cover)
                self._thumb_lay.insertWidget(self._thumb_lay.count() - 1, th)
                self._thumbs.append(th)

        self._stack.switch_to(1, animate=True)
        self._select_cover(0)
        self.coverAvailabilityChanged.emit(True, multi)

    def _select_cover(self, idx):
        if not (0 <= idx < len(self._covers)):
            return
        self._current_index = idx
        for t in self._thumbs:
            t.set_selected(t.index == idx)
        item = self._covers[idx]
        self._header.set_subtitle(item["title"])
        self.res_pill.setText("加载中...")
        self.preview_label.setPixmap(svg_pixmap("image", size=34, color=COLORS["text_muted"]))
        if self._cover_loader is not None:
            self._cover_loader.fetch(item["url"], lambda u, pm, expected=idx: self._on_preview_loaded(expected, pm))

    def _on_preview_loaded(self, idx, pm):
        if idx != self._current_index:
            return
        if pm is None or pm.isNull():
            self.res_pill.setText("加载失败")
            self.res_pill.set_tone("danger")
            return
        self._current_pixmap = pm
        self.res_pill.setText(f"{pm.width()} × {pm.height()}")
        self.res_pill.set_tone("neutral")
        self._render_preview()

    def _render_preview(self):
        if self._current_pixmap is None or self._current_pixmap.isNull():
            return
        w = max(dp(120), self.preview_label.width() - dp(24))
        h = max(dp(120), self.preview_label.height() - dp(24))
        scaled = self._current_pixmap.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.preview_label.setPixmap(make_rounded_pixmap(scaled, scaled.width(), scaled.height(), radius=dp(8), cover_crop=False))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._render_preview()

    def _emit_save_current(self):
        if 0 <= self._current_index < len(self._covers):
            self.saveCurrentRequested.emit(self._covers[self._current_index])

    def current_cover(self):
        if 0 <= self._current_index < len(self._covers):
            return self._covers[self._current_index]
        return None

    def all_covers(self):
        return list(self._covers)
