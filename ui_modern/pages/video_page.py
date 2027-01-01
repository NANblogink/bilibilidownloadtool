# -*- coding: utf-8 -*-
import os
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from core.parse_request import initial_episode_index
from PyQt5.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..adapters.business import (
    episode_key,
    extract_audio_qualities_from_info,
    extract_episodes_from_info,
    extract_qualities_from_info,
)
from ..adapters.media_helpers import format_duration, format_episode_name, make_rounded_pixmap
from ..animations import AnimatedPageStack
from ..components.buttons import ModernButton
from ..components.cards import Divider, ModernCard, SectionHeader, StatusPill
from ..components.combo import ModernComboBox
from ..components.inputs import PathPicker
from ..components.selection import ModernCheckBox
from ..components.states import EmptyStateWidget, LoadingStateWidget
from ..icons import svg_pixmap
from ..theme import COLORS, dp, make_font


class _EpisodeRowCard(QFrame):
    toggled = pyqtSignal(int, bool)

    def __init__(self, index, title, duration_text, checked=True, parent=None):
        super().__init__(parent)
        self.index = index
        self.setObjectName("modernEpCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(dp(44))

        lay = QHBoxLayout(self)
        lay.setContentsMargins(dp(12), dp(6), dp(12), dp(6))
        lay.setSpacing(dp(10))

        self.check = ModernCheckBox("", checked=checked, parent=self)
        self.check.toggled.connect(self._on_toggle)
        lay.addWidget(self.check)

        num = QLabel(f"{index + 1:02d}", self)
        num.setFont(make_font("small", weight=60))
        num.setStyleSheet(f"color: {COLORS['text_muted']};")
        num.setFixedWidth(dp(26))
        lay.addWidget(num)

        self.title_lbl = QLabel(title, self)
        self.title_lbl.setFont(make_font("body", px=13.5))
        self.title_lbl.setStyleSheet(f"color: {COLORS['text_primary']};")
        self.title_lbl.setToolTip(title)
        lay.addWidget(self.title_lbl, 1)

        dur = QLabel(duration_text, self)
        dur.setFont(make_font("small"))
        dur.setStyleSheet(f"color: {COLORS['text_secondary']};")
        lay.addWidget(dur)

        self._apply_style()

    def _on_toggle(self, state):
        self._apply_style()
        self.toggled.emit(self.index, state)

    def _apply_style(self):
        if self.check.isChecked():
            bg, bd = COLORS["brand_tint"], COLORS["brand_border"]
        else:
            bg, bd = "#FFFFFF", COLORS["divider"]
        self.setStyleSheet(
            f"QFrame#modernEpCard {{ background-color: {bg}; border: 1px solid {bd}; border-radius: {dp(8)}px; }}"
            f"QFrame#modernEpCard:hover {{ border-color: {COLORS['brand']}; }}"
        )

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.check.setChecked(not self.check.isChecked())
        super().mouseReleaseEvent(event)


class VideoPage(QWidget):
    saveCoverRequested = pyqtSignal()
    selectEpisodesRequested = pyqtSignal()
    savePathChanged = pyqtSignal(str)
    qualityChanged = pyqtSignal(object)

    def __init__(self, config=None, cover_loader=None, parent=None):
        super().__init__(parent)
        self._config = config
        self._cover_loader = cover_loader
        self._video_info = None
        self._episodes = []
        self._ep_cards = []
        self._selected_indices = set()
        self._cover_pixmap = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._stack = AnimatedPageStack(self, duration=195, orientation="vertical", slide_px=10, bg_color=COLORS["bg"])
        root.addWidget(self._stack, 1)

        empty_card = ModernCard(padding=24, spacing=0, parent=self._stack)
        self._empty = EmptyStateWidget(
            icon_name="play_circle",
            title="还没有解析视频",
            description="粘贴视频链接、BV / av / ss / ep 号并按回车解析，获取画质、音质与分P列表",
            parent=empty_card,
        )
        empty_card.content_layout().addWidget(self._empty, 1)
        self._stack.addWidget(empty_card)

        load_card = ModernCard(padding=24, spacing=0, parent=self._stack)
        self._loading = LoadingStateWidget("正在解析视频信息...", parent=load_card)
        load_card.content_layout().addWidget(self._loading, 1)
        self._stack.addWidget(load_card)

        content = QWidget(self._stack)
        c_lay = QVBoxLayout(content)
        c_lay.setContentsMargins(0, 0, 0, 0)
        c_lay.setSpacing(dp(12))

        info_card = ModernCard(padding=16, spacing=14, parent=content)
        il = info_card.content_layout()

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(dp(16))

        cov_col = QVBoxLayout()
        cov_col.setContentsMargins(0, 0, 0, 0)
        cov_col.setSpacing(dp(8))

        self.cover_label = QLabel(info_card)
        self.cover_label.setFixedSize(dp(224), dp(140))
        self.cover_label.setAlignment(Qt.AlignCenter)
        self.cover_label.setStyleSheet(
            f"background-color: {COLORS['surface_alt']}; border: 1px solid {COLORS['divider']}; border-radius: {dp(10)}px;"
        )
        self.cover_label.setPixmap(svg_pixmap("image", size=28, color=COLORS["text_muted"]))
        cov_col.addWidget(self.cover_label)

        self.save_cover_btn = ModernButton("保存封面", role="secondary", icon_name="image", compact=True, parent=info_card)
        self.save_cover_btn.setEnabled(False)
        self.save_cover_btn.clicked.connect(self.saveCoverRequested.emit)
        cov_col.addWidget(self.save_cover_btn)
        cov_col.addStretch(1)
        top_row.addLayout(cov_col)

        detail_col = QVBoxLayout()
        detail_col.setContentsMargins(0, 0, 0, 0)
        detail_col.setSpacing(dp(10))

        self.video_title = QLabel("", info_card)
        self.video_title.setFont(make_font("section_title", px=16))
        self.video_title.setStyleSheet(f"color: {COLORS['text_primary']};")
        self.video_title.setWordWrap(True)
        detail_col.addWidget(self.video_title)

        meta_row = QHBoxLayout()
        meta_row.setContentsMargins(0, 0, 0, 0)
        meta_row.setSpacing(dp(8))
        self.type_pill = StatusPill("普通视频", tone="brand", parent=info_card)
        self.duration_pill = StatusPill("00:00", tone="neutral", parent=info_card)
        self.size_pill = StatusPill("预估大小 -", tone="neutral", parent=info_card)
        self.ep_count_pill = StatusPill("1 集", tone="neutral", parent=info_card)
        for p in (self.type_pill, self.duration_pill, self.ep_count_pill, self.size_pill):
            meta_row.addWidget(p)
        meta_row.addStretch(1)
        detail_col.addLayout(meta_row)

        form = QGridLayout()
        form.setContentsMargins(0, dp(2), 0, 0)
        form.setHorizontalSpacing(dp(12))
        form.setVerticalSpacing(dp(10))

        def _flbl(text):
            lb = QLabel(text, info_card)
            lb.setFont(make_font("caption"))
            lb.setStyleSheet(f"color: {COLORS['text_secondary']};")
            lb.setFixedWidth(dp(56))
            return lb

        form.addWidget(_flbl("清晰度"), 0, 0)
        self.quality_combo = ModernComboBox(placeholder="请选择清晰度", parent=info_card)
        self.quality_combo.setMinimumWidth(dp(160))
        self.quality_combo.setMaximumWidth(dp(260))
        self.quality_combo.setEnabled(False)
        self.quality_combo.currentIndexChanged.connect(self._on_quality_changed)
        form.addWidget(self.quality_combo, 0, 1)

        form.addWidget(_flbl("音质"), 0, 2)
        self.audio_combo = ModernComboBox(placeholder="请选择音质", parent=info_card)
        self.audio_combo.setMinimumWidth(dp(160))
        self.audio_combo.setMaximumWidth(dp(260))
        self.audio_combo.setEnabled(False)
        form.addWidget(self.audio_combo, 0, 3)

        self.select_ep_btn = ModernButton("选择集数", role="secondary", icon_name="list", parent=info_card)
        self.select_ep_btn.setEnabled(False)
        self.select_ep_btn.clicked.connect(self.selectEpisodesRequested.emit)
        self._quality_form = form
        form.addWidget(self.select_ep_btn, 0, 4)
        form.setColumnStretch(5, 1)

        detail_col.addLayout(form)

        fm_row = QHBoxLayout()
        fm_row.setContentsMargins(0, 0, 0, 0)
        fm_row.setSpacing(dp(8))
        self.full_mode_check = ModernCheckBox("完全模式", checked=False, parent=info_card)
        fm_hint = QLabel("开启后自动全选所有分P/集数并直接提交下载队列", info_card)
        fm_hint.setWordWrap(True)
        fm_hint.setFont(make_font("small"))
        fm_hint.setStyleSheet(f"color: {COLORS['text_muted']};")
        fm_row.addWidget(self.full_mode_check)
        fm_row.addWidget(fm_hint, 1)
        detail_col.addLayout(fm_row)

        top_row.addLayout(detail_col, 1)
        il.addLayout(top_row)
        il.addWidget(Divider(parent=info_card))

        pr = QHBoxLayout()
        pr.setContentsMargins(0, 0, 0, 0)
        pr.setSpacing(dp(10))
        pl = QLabel("保存路径", info_card)
        pl.setFont(make_font("button", px=13.5))
        pl.setStyleSheet(f"color: {COLORS['text_regular']};")
        pl.setFixedWidth(dp(64))
        pr.addWidget(pl)
        self.path_picker = PathPicker(path=self._resolve_default_path(), parent=info_card)
        self.path_picker.pathChanged.connect(self.savePathChanged.emit)
        pr.addWidget(self.path_picker, 1)
        il.addLayout(pr)

        c_lay.addWidget(info_card)

        ep_card = ModernCard(padding=16, spacing=10, parent=content)
        el = ep_card.content_layout()

        ep_actions = QWidget(ep_card)
        eal = QHBoxLayout(ep_actions)
        eal.setContentsMargins(0, 0, 0, 0)
        eal.setSpacing(dp(8))
        self.sel_count_pill = StatusPill("已选 0 / 0", tone="brand", parent=ep_actions)
        eal.addWidget(self.sel_count_pill)
        btn_all = ModernButton("全选", role="secondary", compact=True, parent=ep_actions)
        btn_all.clicked.connect(lambda: self.set_all_episodes_checked(True))
        btn_none = ModernButton("全不选", role="secondary", compact=True, parent=ep_actions)
        btn_none.clicked.connect(lambda: self.set_all_episodes_checked(False))
        eal.addWidget(btn_all)
        eal.addWidget(btn_none)

        el.addWidget(SectionHeader("已解析分P / 剧集", "勾选需要下载的内容", right_widget=ep_actions, parent=ep_card))

        self._ep_scroll = QScrollArea(ep_card)
        self._ep_scroll.setWidgetResizable(True)
        self._ep_scroll.setFrameShape(QFrame.NoFrame)
        self._ep_host = QWidget()
        self._ep_lay = QVBoxLayout(self._ep_host)
        self._ep_lay.setContentsMargins(0, 0, dp(4), 0)
        self._ep_lay.setSpacing(dp(6))
        self._ep_lay.addStretch(1)
        self._ep_scroll.setWidget(self._ep_host)
        el.addWidget(self._ep_scroll, 1)

        c_lay.addWidget(ep_card, 1)
        self._stack.addWidget(content)
        self._stack.setCurrentIndex(0)

    def set_compact(self, compact):
        self.cover_label.setFixedSize(dp(144 if compact else 224), dp(90 if compact else 140))
        if self._cover_pixmap is not None:
            self._on_cover_ready("", self._cover_pixmap)
        form = self._quality_form
        form.removeWidget(self.select_ep_btn)
        if compact:
            form.addWidget(self.select_ep_btn, 1, 1, 1, 3, Qt.AlignLeft)
        else:
            form.addWidget(self.select_ep_btn, 0, 4)
        for combo in (self.quality_combo, self.audio_combo):
            combo.setMinimumWidth(dp(122 if compact else 160))

    def _resolve_default_path(self):
        if self._config:
            p = self._config.get_app_setting("last_save_path") or self._config.get_app_setting("default_save_path")
            if p:
                return p
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return os.path.join(root, "B站下载")

    def set_save_path(self, path):
        if path and self.path_picker.text() != path:
            self.path_picker.setText(path)

    def save_path(self):
        return self.path_picker.text()

    def show_loading(self, msg="正在解析视频信息..."):
        self._loading.set_message(msg)
        self._stack.switch_to(1, animate=True)

    def show_empty(self):
        self._video_info = None
        self._episodes = []
        self._selected_indices.clear()
        self._stack.switch_to(0, animate=True)

    def set_video_info(self, video_info):
        self._video_info = video_info
        if not video_info or not video_info.get("success"):
            self.show_empty()
            return

        self.video_title.setText(video_info.get("title") or "未命名视频")
        if video_info.get("is_bangumi"):
            mtype = "番剧 / 影视"
        elif video_info.get("is_cheese"):
            mtype = "课堂课程"
        elif video_info.get("is_collection"):
            mtype = "合集视频"
        else:
            mtype = "普通视频"
        self.type_pill.setText(mtype)
        self.duration_pill.setText(format_duration(video_info.get("total_duration", 0)))
        est = video_info.get("estimated_size") or "-"
        self.size_pill.setText(f"预估 {est}")

        quals = extract_qualities_from_info(video_info)
        self.quality_combo.blockSignals(True)
        self.quality_combo.clear()
        for qn, desc in quals:
            self.quality_combo.addItem(desc, qn)
        self.quality_combo.setEnabled(bool(quals))
        if quals and self._config:
            pref = self._config.get_app_setting("default_quality", 0)
            if pref:
                idx = self.quality_combo.findData(pref)
                if idx >= 0:
                    self.quality_combo.setCurrentIndex(idx)
        self.quality_combo.blockSignals(False)

        audios = extract_audio_qualities_from_info(video_info)
        self.audio_combo.blockSignals(True)
        self.audio_combo.clear()
        if audios:
            for aid, desc in audios:
                self.audio_combo.addItem(desc, aid)
        else:
            self.audio_combo.addItem("默认最佳音质", 30280)
        if self._config:
            pref = self._config.get_app_setting("audio_quality", 30280)
            self.audio_combo.setCurrentIndex(max(0, self.audio_combo.findData(pref)))
        self.audio_combo.setEnabled(True)
        self.audio_combo.blockSignals(False)

        self._episodes = extract_episodes_from_info(video_info)
        linked = initial_episode_index(video_info, self._episodes)
        self._selected_indices = {linked} if linked is not None else set()
        self.ep_count_pill.setText(f"{len(self._episodes)} 集")
        self.select_ep_btn.setEnabled(len(self._episodes) >= 1)
        self._populate_episode_cards(linked)

        pic = video_info.get("pic") or ""
        if not pic and isinstance(video_info.get("bangumi_info"), dict):
            pic = video_info["bangumi_info"].get("cover") or ""
        self._cover_pixmap = None
        self.save_cover_btn.setEnabled(bool(pic))
        self.cover_label.setPixmap(svg_pixmap("image", size=28, color=COLORS["text_muted"]))
        if pic and self._cover_loader is not None:
            self._cover_loader.fetch(pic, self._on_cover_ready)

        self._stack.switch_to(2, animate=True)

    def _on_cover_ready(self, _url, pm):
        if pm is not None and not pm.isNull():
            self._cover_pixmap = pm
            self.cover_label.setPixmap(make_rounded_pixmap(pm, self.cover_label.width(), self.cover_label.height(), radius=dp(10), cover_crop=True))
            self.save_cover_btn.setEnabled(True)

    def _populate_episode_cards(self, linked):
        for c in self._ep_cards:
            self._ep_lay.removeWidget(c)
            c.deleteLater()
        self._ep_cards = []
        total = len(self._episodes)
        show_limit = min(total, 150)
        start = max(0, linked - show_limit + 1) if linked is not None else 0
        for i in range(start, start + show_limit):
            ep = self._episodes[i]
            title = format_episode_name(ep, i, self._video_info, total=total)
            dur = ep.get("duration_str") or format_duration(ep.get("duration", 0))
            card = _EpisodeRowCard(i, title, dur, checked=i in self._selected_indices, parent=self._ep_host)
            card.toggled.connect(self._toggle_episode)
            self._ep_lay.insertWidget(self._ep_lay.count() - 1, card)
            self._ep_cards.append(card)
        if linked is not None:
            # Wait until the stack has shown the cards and Qt has laid out the list.
            card = self._ep_cards[linked - start]
            QTimer.singleShot(0, lambda: self._ep_scroll.ensureWidgetVisible(card)
                              if card in self._ep_cards and self._video_info else None)
        self._update_selected_count()

    def _update_selected_count(self):
        total = len(self._episodes)
        sel = len(self._selected_indices)
        self.sel_count_pill.setText(f"已选 {sel} / {total}")
        self.sel_count_pill.set_tone("brand" if sel > 0 else "warning")

    def _toggle_episode(self, index, checked):
        if checked:
            self._selected_indices.add(index)
        else:
            self._selected_indices.discard(index)
        self._update_selected_count()

    def _sync_checks(self):
        for card in self._ep_cards:
            card.check.setChecked(card.index in self._selected_indices)
        self._update_selected_count()

    def set_all_episodes_checked(self, checked):
        self._selected_indices = set(range(len(self._episodes))) if checked else set()
        self._sync_checks()

    def sync_selected_episodes(self, selected_eps):
        keys = {episode_key(e) for e in selected_eps or []}
        self._selected_indices = {i for i, ep in enumerate(self._episodes) if episode_key(ep) in keys}
        self._sync_checks()

    def selected_episodes(self):
        return [self._episodes[i] for i in sorted(self._selected_indices)]

    def selected_qn(self):
        return self.quality_combo.currentData()

    def selected_audio_quality(self):
        return self.audio_combo.currentData() or 30280

    def _on_quality_changed(self, _idx):
        self.qualityChanged.emit(self.selected_qn())
