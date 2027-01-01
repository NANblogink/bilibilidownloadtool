# -*- coding: utf-8 -*-
import os
import threading
import time
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..adapters.media_helpers import make_rounded_pixmap
from ..animations import AnimatedPageStack, SmoothProgressBar
from ..components.buttons import ModernButton
from ..components.cards import Divider, ModernCard, SectionHeader, StatusPill
from ..components.combo import ModernComboBox
from ..components.inputs import ModernLineEdit, ModernSpinBox, PathPicker
from ..components.segmented import ModernSubTabs
from ..components.states import EmptyStateWidget
from ..components.tables import ModernTableWidget
from ..icons import svg_pixmap
from ..theme import COLORS, dp, make_font


class LivePage(QWidget):
    notifyRequested = pyqtSignal(str, str)
    recordingChanged = pyqtSignal()
    playStreamRequested = pyqtSignal(str, str, object)  # url, title, refresher_fn
    _roomReady = pyqtSignal(dict)
    _roomError = pyqtSignal(str)
    _streamReady = pyqtSignal(dict)
    _streamError = pyqtSignal(str)
    _replayListReady = pyqtSignal(list)
    _replayError = pyqtSignal(str)

    def __init__(self, config=None, cookie_provider=None, cover_loader=None, parent=None):
        super().__init__(parent)
        self._config = config
        self._cookie_provider = cookie_provider
        self._cover_loader = cover_loader
        self._parser = None
        self._current_room = None
        self._current_stream_url = ""
        self._record_thread = None
        self._replay_thread = None
        self._replays = []

        self._roomReady.connect(self._on_room_ready)
        self._roomError.connect(self._on_room_error)
        self._streamReady.connect(self._on_stream_ready)
        self._streamError.connect(self._on_stream_error)
        self._replayListReady.connect(self._on_replay_list_ready)
        self._replayError.connect(lambda e: self.notifyRequested.emit(f"获取回放失败：{e}", "error"))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(dp(12))

        card = ModernCard(padding=16, spacing=12, parent=self)
        cl = card.content_layout()

        self.sub_tabs = ModernSubTabs(["直播间信息", "直播录制", "回放下载"], parent=card)
        self.sub_tabs.currentIndexChanged.connect(lambda i: self.stack.switch_to(i))
        cl.addWidget(self.sub_tabs)

        self.stack = AnimatedPageStack(
            card,
            duration=180,
            orientation="horizontal",
            slide_px=8,
            bg_color=COLORS["card_bg"],
        )
        self.stack.addWidget(self._build_info_tab())
        self.stack.addWidget(self._build_record_tab())
        self.stack.addWidget(self._build_replay_tab())
        cl.addWidget(self.stack, 1)

        root.addWidget(card, 1)

    def _get_parser(self):
        cookies = {}
        csrf = ""
        if callable(self._cookie_provider):
            cookies, csrf = self._cookie_provider()
        if self._parser is None:
            from live_parser import LiveParser
            self._parser = LiveParser(config=self._config, cookies=cookies, csrf_token=csrf)
        else:
            self._parser.update_cookies(cookies, csrf)
        return self._parser

    def _default_save_dir(self):
        if self._config:
            p = self._config.get_app_setting("last_save_path") or self._config.get_app_setting("default_save_path")
            if p:
                return p
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return os.path.join(root, "B站下载")

    def _build_info_tab(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, dp(4), 0, 0)
        lay.setSpacing(dp(14))

        qrow = QHBoxLayout()
        qrow.setSpacing(dp(10))
        qlbl = QLabel("房间号", page)
        qlbl.setFont(make_font("button", px=13.5))
        qlbl.setStyleSheet(f"color: {COLORS['text_regular']};")
        qrow.addWidget(qlbl)

        self.room_input = ModernLineEdit(placeholder="输入直播间号或 live.bilibili.com 链接，回车查询", parent=page)
        self.room_input.returnPressed.connect(self._query_room)
        qrow.addWidget(self.room_input, 1)

        self.query_btn = ModernButton("查询直播间", role="primary", icon_name="search", height=36, parent=page)
        self.query_btn.clicked.connect(self._query_room)
        qrow.addWidget(self.query_btn)
        lay.addLayout(qrow)

        self._info_stack = QStackedWidget(page)
        self._info_empty = EmptyStateWidget(
            icon_name="live",
            title="输入直播间号查询状态",
            description="支持短号、真实房间号及直播间网址，查询后可获取高清流、预览或发起录制",
            parent=self._info_stack,
        )
        self._info_stack.addWidget(self._info_empty)

        info_body = QWidget(self._info_stack)
        ibl = QVBoxLayout(info_body)
        ibl.setContentsMargins(0, 0, 0, 0)
        ibl.setSpacing(dp(14))

        media = ModernCard(padding=14, spacing=12, subtle=True, parent=info_body)
        ml = media.content_layout()
        mrow = QHBoxLayout()
        mrow.setSpacing(dp(16))

        self.room_cover = QLabel(media)
        self.room_cover.setFixedSize(dp(208), dp(126))
        self.room_cover.setAlignment(Qt.AlignCenter)
        self.room_cover.setStyleSheet(f"background-color: #FFFFFF; border: 1px solid {COLORS['divider']}; border-radius: {dp(8)}px;")
        self.room_cover.setPixmap(svg_pixmap("live", size=26, color=COLORS["text_muted"]))
        mrow.addWidget(self.room_cover)

        rcol = QVBoxLayout()
        rcol.setSpacing(dp(8))

        trow = QHBoxLayout()
        trow.setSpacing(dp(8))
        self.room_title = QLabel("", media)
        self.room_title.setFont(make_font("section_title", px=16))
        self.room_title.setStyleSheet(f"color: {COLORS['text_primary']};")
        self.room_title.setWordWrap(True)
        trow.addWidget(self.room_title, 1)
        self.live_status_pill = StatusPill("未开播", tone="neutral", parent=media)
        trow.addWidget(self.live_status_pill)
        rcol.addLayout(trow)

        grid = QGridLayout()
        grid.setHorizontalSpacing(dp(18))
        grid.setVerticalSpacing(dp(6))

        def _kv(row, col, k):
            kl = QLabel(k, media)
            kl.setFont(make_font("small"))
            kl.setStyleSheet(f"color: {COLORS['text_muted']};")
            vl = QLabel("-", media)
            vl.setFont(make_font("body", px=13.5))
            vl.setStyleSheet(f"color: {COLORS['text_primary']};")
            grid.addWidget(kl, row, col * 2)
            grid.addWidget(vl, row, col * 2 + 1)
            return vl

        self.val_anchor = _kv(0, 0, "主播")
        self.val_area = _kv(0, 1, "分区")
        self.val_roomid = _kv(1, 0, "房间号")
        self.val_online = _kv(1, 1, "人气")
        self.val_start_time = _kv(2, 0, "开播时间")
        self.val_short_id = _kv(2, 1, "短号")
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        rcol.addLayout(grid)
        mrow.addLayout(rcol, 1)
        ml.addLayout(mrow)
        ibl.addWidget(media)

        srow = QHBoxLayout()
        srow.setSpacing(dp(10))
        slbl = QLabel("直播画质", info_body)
        slbl.setFont(make_font("caption"))
        slbl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        srow.addWidget(slbl)

        self.quality_combo = ModernComboBox(parent=info_body)
        self.quality_combo.setFixedWidth(dp(150))
        for label, qn in (("原画 (10000)", 10000), ("蓝光 (400)", 400), ("超清 (250)", 250), ("高清 (150)", 150), ("流畅 (80)", 80)):
            self.quality_combo.addItem(label, qn)
        srow.addWidget(self.quality_combo)
        srow.addStretch(1)

        self.get_stream_btn = ModernButton("获取直播流", role="primary", icon_name="link", parent=info_body)
        self.get_stream_btn.clicked.connect(self._fetch_stream)
        srow.addWidget(self.get_stream_btn)

        self.copy_stream_btn = ModernButton("复制地址", role="secondary", icon_name="copy", parent=info_body)
        self.copy_stream_btn.setEnabled(False)
        self.copy_stream_btn.clicked.connect(self._copy_stream)
        srow.addWidget(self.copy_stream_btn)

        self.play_stream_btn = ModernButton("播放器查看", role="secondary", icon_name="play", parent=info_body)
        self.play_stream_btn.setEnabled(False)
        self.play_stream_btn.clicked.connect(self._play_stream)
        srow.addWidget(self.play_stream_btn)
        ibl.addLayout(srow)

        self.stream_url_edit = ModernLineEdit(placeholder="获取直播流后将在此展示拉流地址", parent=info_body)
        self.stream_url_edit.setReadOnly(True)
        ibl.addWidget(self.stream_url_edit)
        ibl.addStretch(1)

        self._info_stack.addWidget(info_body)
        self._info_stack.setCurrentWidget(self._info_empty)
        lay.addWidget(self._info_stack, 1)
        return page

    def _build_record_tab(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, dp(4), 0, 0)
        lay.setSpacing(dp(14))

        lay.addWidget(SectionHeader("录制参数", "独立配置直播录制房间、封装格式与保存目录", parent=page))

        form = QGridLayout()
        form.setHorizontalSpacing(dp(12))
        form.setVerticalSpacing(dp(12))

        def _fl(t):
            l = QLabel(t, page)
            l.setFont(make_font("caption"))
            l.setStyleSheet(f"color: {COLORS['text_secondary']};")
            l.setFixedWidth(dp(72))
            return l

        form.addWidget(_fl("房间号"), 0, 0)
        self.rec_room_input = ModernLineEdit(placeholder="输入直播间号（留空则使用当前查询的房间）", parent=page)
        form.addWidget(self.rec_room_input, 0, 1, 1, 3)

        form.addWidget(_fl("录制格式"), 1, 0)
        self.rec_format_combo = ModernComboBox(parent=page)
        self.rec_format_combo.setFixedWidth(dp(150))
        for label, fmt in (("MP4 (推荐)", "mp4"), ("FLV", "flv"), ("MKV", "mkv"), ("TS", "ts")):
            self.rec_format_combo.addItem(label, fmt)
        form.addWidget(self.rec_format_combo, 1, 1)

        form.addWidget(_fl("录制画质"), 1, 2)
        self.rec_quality_combo = ModernComboBox(parent=page)
        self.rec_quality_combo.setFixedWidth(dp(150))
        for label, qn in (("原画 (10000)", 10000), ("蓝光 (400)", 400), ("超清 (250)", 250), ("高清 (150)", 150)):
            self.rec_quality_combo.addItem(label, qn)
        form.addWidget(self.rec_quality_combo, 1, 3)

        form.addWidget(_fl("时长限制"), 2, 0)
        self.rec_duration_spin = ModernSpinBox(0, 86400, special_zero="不限制 (秒)", parent=page)
        self.rec_duration_spin.setFixedWidth(dp(150))
        form.addWidget(self.rec_duration_spin, 2, 1)

        form.addWidget(_fl("保存目录"), 3, 0)
        self.rec_path_picker = PathPicker(path=self._default_save_dir(), parent=page)
        form.addWidget(self.rec_path_picker, 3, 1, 1, 3)
        form.setColumnStretch(3, 1)
        lay.addLayout(form)

        lay.addWidget(Divider(parent=page))

        st_card = ModernCard(padding=14, spacing=10, subtle=True, parent=page)
        stl = st_card.content_layout()
        top = QHBoxLayout()
        self.rec_status_pill = StatusPill("空闲", tone="neutral", parent=st_card)
        self.rec_status_lbl = QLabel("未开始录制", st_card)
        self.rec_status_lbl.setFont(make_font("caption"))
        self.rec_status_lbl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        top.addWidget(self.rec_status_pill)
        top.addWidget(self.rec_status_lbl, 1)
        stl.addLayout(top)
        self.rec_progress = SmoothProgressBar(st_card)
        stl.addWidget(self.rec_progress)
        lay.addWidget(st_card)

        brow = QHBoxLayout()
        brow.setSpacing(dp(10))
        brow.addStretch(1)
        self.rec_pause_btn = ModernButton("暂停录制", role="secondary", icon_name="pause", parent=page)
        self.rec_pause_btn.setEnabled(False)
        self.rec_pause_btn.clicked.connect(self._toggle_pause_record)
        brow.addWidget(self.rec_pause_btn)

        self.rec_stop_btn = ModernButton("停止录制", role="danger", icon_name="stop", parent=page)
        self.rec_stop_btn.setEnabled(False)
        self.rec_stop_btn.clicked.connect(self._stop_record)
        brow.addWidget(self.rec_stop_btn)

        self.rec_start_btn = ModernButton("开始录制", role="primary", icon_name="video", parent=page)
        self.rec_start_btn.clicked.connect(self._start_record)
        brow.addWidget(self.rec_start_btn)
        lay.addLayout(brow)
        lay.addStretch(1)
        return page

    def _build_replay_tab(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, dp(4), 0, 0)
        lay.setSpacing(dp(12))

        top = QHBoxLayout()
        top.setSpacing(dp(10))
        self.replay_uid_edit = ModernLineEdit(placeholder="输入主播 UID 查询他人回放（留空则查询本人直播回放）", parent=page)
        self.replay_uid_edit.returnPressed.connect(self._fetch_replays)
        top.addWidget(self.replay_uid_edit, 1)

        self.replay_fetch_btn = ModernButton("加载回放列表", role="primary", icon_name="refresh", parent=page)
        self.replay_fetch_btn.clicked.connect(self._fetch_replays)
        top.addWidget(self.replay_fetch_btn)
        lay.addLayout(top)

        self._replay_stack = QStackedWidget(page)
        self._replay_empty = EmptyStateWidget(
            icon_name="film",
            title="暂无直播回放",
            description="点击「加载回放列表」获取可下载的直播回放（查询本人回放需先登录账号）",
            parent=self._replay_stack,
        )
        self._replay_stack.addWidget(self._replay_empty)

        self.replay_table = ModernTableWidget(["回放标题", "开始时间", "时长", "状态"], parent=self._replay_stack)
        hh = self.replay_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.Fixed)
        hh.setSectionResizeMode(2, QHeaderView.Fixed)
        hh.setSectionResizeMode(3, QHeaderView.Fixed)
        self.replay_table.setColumnWidth(1, dp(160))
        self.replay_table.setColumnWidth(2, dp(90))
        self.replay_table.setColumnWidth(3, dp(90))
        self._replay_stack.addWidget(self.replay_table)
        self._replay_stack.setCurrentWidget(self._replay_empty)
        lay.addWidget(self._replay_stack, 1)

        prow = QHBoxLayout()
        prow.setSpacing(dp(10))
        pl = QLabel("保存目录", page)
        pl.setFont(make_font("caption"))
        pl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        prow.addWidget(pl)
        self.replay_path_picker = PathPicker(path=self._default_save_dir(), parent=page)
        prow.addWidget(self.replay_path_picker, 1)
        self.replay_dl_btn = ModernButton("下载选中回放", role="primary", icon_name="download", parent=page)
        self.replay_dl_btn.setEnabled(False)
        self.replay_dl_btn.clicked.connect(self._download_selected_replay)
        prow.addWidget(self.replay_dl_btn)
        lay.addLayout(prow)

        self.replay_progress = SmoothProgressBar(page)
        self.replay_progress.setVisible(False)
        lay.addWidget(self.replay_progress)
        return page

    @staticmethod
    def _extract_room_id(text):
        import re
        s = (text or "").strip()
        m = re.search(r"live\.bilibili\.com/(\d+)", s)
        if m:
            return m.group(1)
        digits = re.sub(r"\D+", "", s)
        return digits

    def _query_room(self):
        rid = self._extract_room_id(self.room_input.text())
        if not rid:
            self.notifyRequested.emit("请输入有效的直播间号或直播间链接", "warning")
            return
        self.query_btn.set_loading(True, "查询中...")

        def _worker():
            try:
                p = self._get_parser()
                info = p.get_room_info(rid)
                if info and info.get("success", True) and not info.get("error"):
                    self._roomReady.emit(info)
                else:
                    self._roomError.emit(str((info or {}).get("error") or "未找到该直播间"))
            except Exception as e:
                self._roomError.emit(str(e))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_room_ready(self, info):
        self.query_btn.set_loading(False)
        self._current_room = info
        data = info.get("data") if isinstance(info.get("data"), dict) else info
        self.room_title.setText(str(data.get("title") or "未命名直播间"))
        live_st = int(data.get("live_status", 0) or 0)
        if live_st == 1:
            self.live_status_pill.setText("直播中")
            self.live_status_pill.set_tone("success")
        elif live_st == 2:
            self.live_status_pill.setText("轮播中")
            self.live_status_pill.set_tone("warning")
        else:
            self.live_status_pill.setText("未开播")
            self.live_status_pill.set_tone("neutral")

        self.val_anchor.setText(str(data.get("uname") or data.get("anchor_name") or "-"))
        self.val_area.setText(str(data.get("area_name") or data.get("parent_area_name") or "-"))
        self.val_roomid.setText(str(data.get("room_id") or "-"))
        self.val_online.setText(str(data.get("online", "-")))
        self.val_start_time.setText(str(data.get("live_time") or "-"))
        self.val_short_id.setText(str(data.get("short_id") or "-"))
        if not self.rec_room_input.text().strip() and data.get("room_id"):
            self.rec_room_input.setText(str(data.get("room_id")))

        pic = data.get("user_cover") or data.get("keyframe") or data.get("cover") or ""
        if pic and self._cover_loader is not None:
            self._cover_loader.fetch(pic, self._on_cover_ready)

        self._info_stack.setCurrentIndex(1)

    def _on_cover_ready(self, _url, pm):
        if pm is not None and not pm.isNull():
            self.room_cover.setPixmap(make_rounded_pixmap(pm, dp(208), dp(126), radius=dp(8), cover_crop=True))

    def _on_room_error(self, err):
        self.query_btn.set_loading(False)
        self.notifyRequested.emit(f"查询直播间失败：{err}", "error")

    def _resolve_stream(self, rid, qn):
        parser = self._get_parser()
        result = parser.get_live_stream_url(rid, qn=qn)
        data = result.get("data") or result
        streams = [s for s in data.get("stream_urls") or [] if s.get("url")]
        if streams:
            return next((s for s in streams if str(s.get("qn")) == str(qn)), streams[0])
        if data.get("url"):
            return data
        best = parser.get_best_live_stream(rid)
        stream = best.get("data") or best
        if not stream.get("url"):
            raise ValueError(result.get("error") or best.get("error") or "当前直播间暂无可用流")
        return stream

    def _fetch_stream(self):
        rid = self._extract_room_id(self.room_input.text())
        if not rid and self._current_room:
            d = self._current_room.get("data") if isinstance(self._current_room.get("data"), dict) else self._current_room
            rid = str(d.get("room_id") or "")
        if not rid:
            self.notifyRequested.emit("请先查询直播间", "warning")
            return
        qn = self.quality_combo.currentData() or 10000
        self.get_stream_btn.set_loading(True, "获取中...")

        def _worker():
            try:
                self._streamReady.emit(self._resolve_stream(rid, qn))
            except Exception as e:
                self._streamError.emit(str(e))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_stream_ready(self, res):
        self.get_stream_btn.set_loading(False)
        url = str(res.get("url") or "")
        self._current_stream_url = url
        self.stream_url_edit.setText(url)
        self.copy_stream_btn.setEnabled(bool(url))
        self.play_stream_btn.setEnabled(bool(url))
        self.notifyRequested.emit("直播流地址获取成功", "success")

    def _on_stream_error(self, err):
        self.get_stream_btn.set_loading(False)
        self.notifyRequested.emit(f"获取直播流失败：{err}", "error")

    def _copy_stream(self):
        if self._current_stream_url:
            QApplication.clipboard().setText(self._current_stream_url)
            self.notifyRequested.emit("直播流链接已复制到剪贴板", "success")

    def _play_stream(self):
        if not self._current_stream_url:
            return
        title = self.room_title.text() or "直播流播放"
        rid = self._extract_room_id(self.room_input.text())
        qn = self.quality_combo.currentData() or 10000

        def _refresher():
            try:
                return self._resolve_stream(rid, qn)["url"]
            except Exception:
                return ""

        self.playStreamRequested.emit(self._current_stream_url, title, _refresher)

    def _start_record(self):
        rid = self._extract_room_id(self.rec_room_input.text() or self.room_input.text())
        if not rid:
            self.notifyRequested.emit("请输入要录制的直播间号", "warning")
            return
        save_dir = self.rec_path_picker.text()
        if not save_dir:
            self.notifyRequested.emit("请选择录制保存目录", "warning")
            return
        try:
            os.makedirs(save_dir, exist_ok=True)
        except OSError as exc:
            self.notifyRequested.emit(f"创建目录失败：{exc}", "error")
            return
        qn = self.rec_quality_combo.currentData() or 10000
        fmt = self.rec_format_combo.currentData() or "mp4"
        dur = int(self.rec_duration_spin.value())

        self.rec_start_btn.set_loading(True, "连接中...")
        self.rec_status_pill.setText("准备中")
        self.rec_status_pill.set_tone("brand")

        def _prep():
            try:
                stream = self._resolve_stream(rid, qn)
                url = stream["url"]
                protocol = "hls" if "hls" in stream.get("protocol", "") or ".m3u8" in url else "flv"
                ts = time.strftime("%Y%m%d_%H%M%S")
                out_path = os.path.join(save_dir, f"live_{rid}_{ts}.{fmt}")
                from ..adapters.signals import run_on_main_thread
                run_on_main_thread(lambda: self._launch_record_thread(rid, url, out_path, protocol, dur, qn))
            except Exception as e:
                from ..adapters.signals import run_on_main_thread
                msg = str(e)
                run_on_main_thread(lambda: self._on_rec_prep_failed(msg))

        threading.Thread(target=_prep, daemon=True).start()

    def _on_rec_prep_failed(self, msg):
        self.rec_start_btn.set_loading(False)
        self.rec_status_pill.setText("失败")
        self.rec_status_pill.set_tone("danger")
        self.rec_status_lbl.setText(msg)
        self.notifyRequested.emit(f"录制启动失败：{msg}", "error")

    def _launch_record_thread(self, rid, url, out_path, fmt, dur, qn):
        from live_tab import LiveRecordThread

        def _refresher():
            try:
                return self._resolve_stream(rid, qn)["url"]
            except Exception:
                return ""

        self._rec_paused = False
        th = LiveRecordThread(url, out_path, format_type=fmt, duration=dur, url_refresher=_refresher, room_id=rid)
        th.status_changed.connect(lambda s: self.rec_status_lbl.setText(s))
        self.rec_progress.setValue(0)
        def update_progress(seconds, message):
            if dur:
                self.rec_progress.setValueSmooth(min(100, int(seconds * 100 / dur)))
            self.rec_status_lbl.setText(message)

        th.progress_updated.connect(update_progress)
        th.record_finished.connect(self._on_record_finished)
        th.error_occurred.connect(lambda e: self._on_record_finished(False, e))
        self._record_thread = th
        th.finished.connect(self.recordingChanged.emit)
        th.start()
        self.recordingChanged.emit()
        self.rec_start_btn.set_loading(False)
        self.rec_start_btn.setEnabled(False)
        self.rec_pause_btn.setEnabled(True)
        self.rec_stop_btn.setEnabled(True)
        self.rec_status_pill.setText("录制中")
        self.rec_status_pill.set_tone("success")

    def _toggle_pause_record(self):
        if self._record_thread is None:
            return
        if not getattr(self, "_rec_paused", False):
            self._record_thread.pause()
            self._rec_paused = True
            self.rec_pause_btn.setText("继续录制")
            self.rec_pause_btn.set_icon("play")
            self.rec_status_pill.setText("已暂停")
            self.rec_status_pill.set_tone("warning")
        else:
            self._record_thread.resume()
            self._rec_paused = False
            self.rec_pause_btn.setText("暂停录制")
            self.rec_pause_btn.set_icon("pause")
            self.rec_status_pill.setText("录制中")
            self.rec_status_pill.set_tone("success")

    def _stop_record(self):
        if self._record_thread is not None:
            self._record_thread.stop()
            self.rec_stop_btn.setEnabled(False)

    def _on_record_finished(self, ok, msg):
        self.rec_start_btn.setEnabled(True)
        self.rec_pause_btn.setEnabled(False)
        self.rec_stop_btn.setEnabled(False)
        self.rec_pause_btn.setText("暂停录制")
        self.rec_pause_btn.set_icon("pause")
        self.rec_status_pill.setText("已完成" if ok else "已停止")
        self.rec_status_pill.set_tone("success" if ok else "neutral")
        self.rec_status_lbl.setText(str(msg or ""))
        self.notifyRequested.emit(f"录制结束：{msg}", "success" if ok else "info")

    def _fetch_replays(self):
        uid = self.replay_uid_edit.text().strip()
        if self.replay_fetch_btn.is_loading():
            return
        self.replay_fetch_btn.set_loading(True, "加载中...")

        def _worker():
            try:
                p = self._get_parser()
                res = p.get_other_replay_list(uid) if uid else p.get_replay_list()
                if not res.get("success"):
                    raise ValueError(res.get("error") or "查询回放失败")
                items = (res.get("data") or {}).get("replay_list") or []
                self._replayListReady.emit([item for item in items if isinstance(item, dict)])
            except Exception as e:
                self._replayError.emit(str(e))
                self._replayListReady.emit([])

        threading.Thread(target=_worker, daemon=True).start()

    def _on_replay_list_ready(self, items):
        self.replay_fetch_btn.set_loading(False)
        self._replays = items
        if not items:
            self._replay_stack.setCurrentWidget(self._replay_empty)
            self.replay_dl_btn.setEnabled(False)
            return
        self.replay_table.setRowCount(len(items))
        for r, it in enumerate(items):
            self.replay_table.setItem(r, 0, QTableWidgetItem(str(it.get("title") or it.get("live_key") or "直播回放")))
            self.replay_table.setItem(r, 1, QTableWidgetItem(str(it.get("start_time") or "-")))
            self.replay_table.setItem(r, 2, QTableWidgetItem(str(it.get("duration") or "-")))
            self.replay_table.setItem(r, 3, QTableWidgetItem(str(it.get("status_text") or "可下载")))
        self._replay_stack.setCurrentWidget(self.replay_table)
        self.replay_dl_btn.setEnabled(not self.replay_dl_btn.is_loading())

    def _download_selected_replay(self):
        row = self.replay_table.currentRow()
        if not (0 <= row < len(self._replays)):
            self.notifyRequested.emit("请先在列表中选择一条回放记录", "warning")
            return
        it = self._replays[row]
        save_dir = self.replay_path_picker.text()
        if not save_dir:
            self.notifyRequested.emit("请选择保存目录", "warning")
            return
        try:
            os.makedirs(save_dir, exist_ok=True)
        except OSError as exc:
            self.notifyRequested.emit(f"创建目录失败：{exc}", "error")
            return
        self.replay_dl_btn.set_loading(True, "请求中...")

        def _req():
            try:
                from ..adapters.signals import run_on_main_thread
                url = it.get("download_url")
                if not url:
                    res = self._get_parser().request_replay_download(
                        record_id=it.get("replay_id") or it.get("record_id"), live_key=it.get("live_key"))
                    data = res.get("data") or {}
                    url = data.get("download_url")
                    if not url:
                        raise ValueError(res.get("error") or data.get("toast") or
                                         ("回放处理中，请稍后重试" if data.get("is_processing") else "未获取到回放下载地址"))
                out = os.path.join(save_dir, f"replay_{int(time.time())}.mp4")
                run_on_main_thread(lambda: self._start_replay_thread(url, out))
            except Exception as e:
                from ..adapters.signals import run_on_main_thread
                msg = str(e)
                run_on_main_thread(lambda: (self.replay_dl_btn.set_loading(False), self.notifyRequested.emit(f"回放下载失败：{msg}", "error")))

        threading.Thread(target=_req, daemon=True).start()

    def _start_replay_thread(self, url, out_path):
        from live_tab import ReplayDownloadThread
        self.replay_progress.setVisible(True)
        self.replay_progress.setValue(0)
        th = ReplayDownloadThread(url, out_path)
        th.progress_updated.connect(lambda pct, _m: self.replay_progress.setValueSmooth(pct))
        th.download_finished.connect(self._on_replay_finished)
        th.error_occurred.connect(lambda err: self._on_replay_finished(False, err))
        self._replay_thread = th
        th.start()

    def _on_replay_finished(self, ok, message):
        self.replay_dl_btn.set_loading(False, restore_enabled=bool(self._replays))
        self.replay_progress.setVisible(False)
        self.notifyRequested.emit(f"回放下载{'完成' if ok else '失败'}：{message}", "success" if ok else "error")

    def has_active_recording(self):
        return self._record_thread is not None and self._record_thread.isRunning()

    def cleanup(self):
        if self._record_thread is not None and self._record_thread.isRunning():
            try:
                self._record_thread.stop()
            except Exception:
                pass
        if self._replay_thread is not None and self._replay_thread.isRunning():
            try:
                self._replay_thread.stop()
            except Exception:
                pass
