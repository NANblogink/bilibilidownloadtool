# -*- coding: utf-8 -*-
import os
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QStackedWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..adapters.media_helpers import format_duration, make_rounded_pixmap
from ..animations import AnimatedPageStack, SmoothProgressBar
from ..components.buttons import ModernButton
from ..components.cards import Divider, ModernCard, SectionHeader, StatusPill
from ..components.combo import ModernComboBox
from ..components.inputs import ModernLineEdit, ModernTextEdit, PathPicker
from ..components.segmented import ModernSubTabs
from ..components.selection import ModernCheckBox
from ..components.states import EmptyStateWidget
from ..components.tables import ModernTableWidget
from ..icons import svg_pixmap
from ..theme import COLORS, dp, make_font


class AudioPage(QWidget):
    notifyRequested = pyqtSignal(str, str)

    def __init__(self, config=None, cookie_provider=None, cover_loader=None, parent=None):
        super().__init__(parent)
        self._config = config
        self._cookie_provider = cookie_provider
        self._cover_loader = cover_loader
        self._parser = None
        self._current_sid = None
        self._current_song = None
        self._current_stream_url = ""
        self._threads = []
        self._rank_songs = []
        self._chart_by_id = {}
        self._dl_thread = None
        self._lyric_sid = None
        self._stream_type = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(dp(12))

        card = ModernCard(padding=16, spacing=12, parent=self)
        cl = card.content_layout()

        self.sub_tabs = ModernSubTabs(["歌曲解析", "歌词获取", "音频榜单"], parent=card)
        self.sub_tabs.currentIndexChanged.connect(lambda i: self.stack.switch_to(i))
        cl.addWidget(self.sub_tabs)

        self.stack = AnimatedPageStack(
            card,
            duration=180,
            orientation="horizontal",
            slide_px=8,
            bg_color=COLORS["card_bg"],
        )
        self.stack.addWidget(self._build_parse_tab())
        self.stack.addWidget(self._build_lyric_tab())
        self.stack.addWidget(self._build_rank_tab())
        cl.addWidget(self.stack, 1)

        root.addWidget(card, 1)
        self.quality_combo.currentIndexChanged.connect(self._clear_stream)
        self.full_api_check.toggled.connect(self._clear_stream)

    def _get_parser(self):
        cookies, csrf = ({}, "")
        if callable(self._cookie_provider):
            cookies, csrf = self._cookie_provider()
        if self._parser is None:
            from audio_parser import AudioParser
            self._parser = AudioParser(config=self._config, cookies=cookies, csrf_token=csrf)
        else:
            self._parser.update_cookies(cookies, csrf)
        return self._parser

    def _default_save_dir(self):
        if self._config:
            p = self._config.get_app_setting("audio_last_save_path") or self._config.get_app_setting("default_save_path")
            if p:
                return p
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return os.path.join(root, "B站下载")

    def _track_thread(self, th):
        self._threads = [t for t in self._threads if t.isRunning()]
        self._threads.append(th)

    def _build_parse_tab(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, dp(4), 0, 0)
        lay.setSpacing(dp(12))

        qrow = QHBoxLayout()
        qrow.setSpacing(dp(10))
        lbl = QLabel("音频 au 号", page)
        lbl.setFont(make_font("button", px=13.5))
        lbl.setStyleSheet(f"color: {COLORS['text_regular']};")
        qrow.addWidget(lbl)

        self.au_input = ModernLineEdit(placeholder="输入 au 号、数字 ID、音频链接或榜单 MA 编号", parent=page)
        self.au_input.returnPressed.connect(self._query_song)
        qrow.addWidget(self.au_input, 1)

        self.query_btn = ModernButton("查询歌曲", role="primary", icon_name="search", height=36, parent=page)
        self.query_btn.clicked.connect(self._query_song)
        qrow.addWidget(self.query_btn)
        lay.addLayout(qrow)

        self._song_stack = QStackedWidget(page)
        self._song_empty = EmptyStateWidget(
            icon_name="music",
            title="输入音频 au 号开始解析",
            description="查询音频详情、高音质音频流与歌词，也可从「音频榜单」双击歌曲载入",
            parent=self._song_stack,
        )
        self._song_empty.desc_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._song_stack.addWidget(self._song_empty)

        body = QWidget(self._song_stack)
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(dp(12))

        mcard = ModernCard(padding=14, spacing=10, subtle=True, parent=body)
        ml = mcard.content_layout()
        mrow = QHBoxLayout()
        mrow.setSpacing(dp(16))

        self.song_cover = QLabel(mcard)
        self.song_cover.setFixedSize(dp(124), dp(124))
        self.song_cover.setAlignment(Qt.AlignCenter)
        self.song_cover.setStyleSheet(f"background-color: #FFFFFF; border: 1px solid {COLORS['divider']}; border-radius: {dp(10)}px;")
        self.song_cover.setPixmap(svg_pixmap("music", size=28, color=COLORS["text_muted"]))
        mrow.addWidget(self.song_cover)

        rcol = QVBoxLayout()
        rcol.setSpacing(dp(8))
        self.song_title = QLabel("", mcard)
        self.song_title.setFont(make_font("section_title", px=16))
        self.song_title.setStyleSheet(f"color: {COLORS['text_primary']};")
        self.song_title.setWordWrap(True)
        rcol.addWidget(self.song_title)

        self.song_sub = QLabel("", mcard)
        self.song_sub.setFont(make_font("caption"))
        self.song_sub.setStyleSheet(f"color: {COLORS['text_secondary']};")
        rcol.addWidget(self.song_sub)

        s_pills = QHBoxLayout()
        s_pills.setSpacing(dp(8))
        self.pill_dur = StatusPill("时长 -", tone="neutral", parent=mcard)
        self.pill_play = StatusPill("播放 -", tone="neutral", parent=mcard)
        self.pill_collect = StatusPill("收藏 -", tone="neutral", parent=mcard)
        self.pill_coin = StatusPill("投币 -", tone="neutral", parent=mcard)
        for p in (self.pill_dur, self.pill_play, self.pill_collect, self.pill_coin):
            s_pills.addWidget(p)
        s_pills.addStretch(1)
        rcol.addLayout(s_pills)

        self.song_intro = QLabel("", mcard)
        self.song_intro.setFont(make_font("small"))
        self.song_intro.setStyleSheet(f"color: {COLORS['text_secondary']};")
        self.song_intro.setWordWrap(True)
        self.song_intro.setMaximumHeight(dp(44))
        rcol.addWidget(self.song_intro)

        mrow.addLayout(rcol, 1)
        ml.addLayout(mrow)
        bl.addWidget(mcard)

        crow = QHBoxLayout()
        crow.setSpacing(dp(10))
        ql = QLabel("音质", body)
        ql.setFont(make_font("caption"))
        ql.setStyleSheet(f"color: {COLORS['text_secondary']};")
        crow.addWidget(ql)

        self.quality_combo = ModernComboBox(parent=body)
        self.quality_combo.setMinimumWidth(dp(130))
        self.quality_combo.setMaximumWidth(dp(170))
        for label, qn in (("FLAC 无损 (3)", 3), ("高音质 320K (2)", 2), ("标准 192K (1)", 1), ("流畅 128K (0)", 0)):
            self.quality_combo.addItem(label, qn)
        self.quality_combo.setCurrentIndex(2)
        crow.addWidget(self.quality_combo)

        self.full_api_check = ModernCheckBox("使用完整接口（需大会员权限）", checked=False, parent=body)
        crow.addWidget(self.full_api_check)
        crow.addStretch(1)

        self.get_stream_btn = ModernButton("获取音频流", role="secondary", icon_name="link", parent=body)
        self.get_stream_btn.clicked.connect(self._fetch_stream)
        crow.addWidget(self.get_stream_btn)

        self.copy_url_btn = ModernButton("复制链接", role="secondary", icon_name="copy", parent=body)
        self.copy_url_btn.setEnabled(False)
        self.copy_url_btn.clicked.connect(self._copy_stream)
        crow.addWidget(self.copy_url_btn)
        bl.addLayout(crow)

        self.stream_url_edit = ModernLineEdit(placeholder="点击「获取音频流」获取音频地址", parent=body)
        self.stream_url_edit.setReadOnly(True)
        bl.addWidget(self.stream_url_edit)

        prow = QHBoxLayout()
        prow.setSpacing(dp(10))
        pl = QLabel("保存到", body)
        pl.setFont(make_font("caption"))
        pl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        prow.addWidget(pl)
        self.save_picker = PathPicker(path=self._default_save_dir(), parent=body)
        prow.addWidget(self.save_picker, 1)

        self.dl_btn = ModernButton("下载音频", role="primary", icon_name="download", parent=body)
        self.dl_btn.setEnabled(False)
        self.dl_btn.clicked.connect(self._download_audio)
        prow.addWidget(self.dl_btn)

        self.cancel_btn = ModernButton("取消", role="danger", parent=body)
        self.cancel_btn.setVisible(False)
        self.cancel_btn.clicked.connect(self._cancel_audio_dl)
        prow.addWidget(self.cancel_btn)
        bl.addLayout(prow)

        self.dl_progress = SmoothProgressBar(body)
        self.dl_progress.setVisible(False)
        bl.addWidget(self.dl_progress)
        bl.addStretch(1)

        self._song_stack.addWidget(body)
        self._song_stack.setCurrentWidget(self._song_empty)
        lay.addWidget(self._song_stack, 1)
        return page

    def _build_lyric_tab(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, dp(4), 0, 0)
        lay.setSpacing(dp(12))

        top = QHBoxLayout()
        top.setSpacing(dp(10))
        self.lyric_au_input = ModernLineEdit(placeholder="输入 au 号（留空则使用当前解析歌曲）", parent=page)
        self.lyric_au_input.returnPressed.connect(self._fetch_lyric)
        top.addWidget(self.lyric_au_input, 1)

        self.lyric_fetch_btn = ModernButton("获取歌词", role="primary", icon_name="search", parent=page)
        self.lyric_fetch_btn.clicked.connect(self._fetch_lyric)
        top.addWidget(self.lyric_fetch_btn)

        self.lyric_copy_btn = ModernButton("复制歌词", role="secondary", icon_name="copy", parent=page)
        self.lyric_copy_btn.clicked.connect(self._copy_lyric)
        top.addWidget(self.lyric_copy_btn)

        self.lyric_save_btn = ModernButton("保存 LRC", role="secondary", icon_name="download", parent=page)
        self.lyric_save_btn.clicked.connect(self._save_lyric)
        top.addWidget(self.lyric_save_btn)
        lay.addLayout(top)

        self.lyric_view = ModernTextEdit(placeholder="获取歌词后将在此清晰展示 LRC 歌词文本...", parent=page)
        self.lyric_view.setReadOnly(True)
        lay.addWidget(self.lyric_view, 1)
        return page

    def _build_rank_tab(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, dp(4), 0, 0)
        lay.setSpacing(dp(12))

        tb = QHBoxLayout()
        tb.setSpacing(dp(10))
        tl = QLabel("榜单类型", page)
        tl.setFont(make_font("caption"))
        tl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        tb.addWidget(tl)

        self.rank_type_combo = ModernComboBox(parent=page)
        self.rank_type_combo.setFixedWidth(dp(140))
        self.rank_type_combo.addItem("热歌榜", 1)
        self.rank_type_combo.addItem("原创榜", 2)
        self.rank_type_combo.addItem("新人榜", 3)
        tb.addWidget(self.rank_type_combo)

        pl = QLabel("期数", page)
        pl.setFont(make_font("caption"))
        pl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        tb.addWidget(pl)

        self.rank_period_combo = ModernComboBox(placeholder="请先加载期数", parent=page)
        self.rank_period_combo.setFixedWidth(dp(190))
        self.rank_period_combo.currentIndexChanged.connect(self._load_rank_list)
        tb.addWidget(self.rank_period_combo)

        self.rank_load_btn = ModernButton("加载榜单", role="primary", icon_name="refresh", parent=page)
        self.rank_load_btn.clicked.connect(self._load_rank_periods)
        tb.addWidget(self.rank_load_btn)
        tb.addStretch(1)
        lay.addLayout(tb)

        self._rank_stack = QStackedWidget(page)
        self._rank_empty = EmptyStateWidget(
            icon_name="music",
            title="点击「加载榜单」查看热门音频",
            description="双击榜单中任意歌曲即可自动载入「歌曲解析」页面",
            parent=self._rank_stack,
        )
        self._rank_stack.addWidget(self._rank_empty)

        self.rank_table = ModernTableWidget(["排名", "歌曲标题", "歌手", "音乐编号"], parent=self._rank_stack)
        hh = self.rank_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Fixed)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.Fixed)
        hh.setSectionResizeMode(3, QHeaderView.Fixed)
        self.rank_table.setColumnWidth(0, dp(64))
        self.rank_table.setColumnWidth(2, dp(160))
        self.rank_table.setColumnWidth(3, dp(196))
        self.rank_table.cellDoubleClicked.connect(self._on_rank_double_click)
        self._rank_stack.addWidget(self.rank_table)
        self._rank_stack.setCurrentWidget(self._rank_empty)
        lay.addWidget(self._rank_stack, 1)
        return page

    def _clear_stream(self):
        self._current_stream_url = ""
        self._stream_type = None
        self.stream_url_edit.clear()
        self.copy_url_btn.setEnabled(False)
        self.dl_btn.setEnabled(False)

    def _query_song(self):
        if self.query_btn.is_loading() or self.get_stream_btn.is_loading():
            self.notifyRequested.emit("正在查询，请稍后再试", "warning")
            return
        p = self._get_parser()
        sid = p.parse_auid(self.au_input.text().strip())
        if not sid:
            self.notifyRequested.emit("请输入有效的 au 号或音频链接", "warning")
            return
        self._clear_stream()
        self._current_song = None
        self._current_sid = None
        self._song_stack.setCurrentIndex(0)
        if sid.startswith("MA"):
            self.au_input.setText(sid)
            if sid in self._chart_by_id:
                self._show_chart_song(sid, self._chart_by_id[sid])
                return
            self._song_empty.set_content("正在查询音频榜单", sid)
        else:
            self._song_empty.set_content("正在查询歌曲", f"au{sid}")
            self._current_sid = sid
        self.query_btn.set_loading(True, "查询中...")
        from audio_tab import AudioInfoThread
        th = AudioInfoThread(p, sid, include_extras=False)
        if sid.startswith("MA"):
            th.info_ready.connect(lambda song: self._show_chart_song(sid, song))
        else:
            th.info_ready.connect(self._on_song_ready)
        th.error_occurred.connect(self._on_query_error)
        self._track_thread(th)
        th.start()

    def _show_chart_song(self, sid, song):
        self.query_btn.set_loading(False)
        if song:
            self._chart_by_id[sid] = song
        title = song.get("music_title") or song.get("title") or "版权音乐库条目"
        artist = song.get("singer") or song.get("author")
        bv = song.get("mv_bvid") or song.get("creation_bvid")
        details = [sid]
        if artist:
            details.append(str(artist))
        if bv:
            details.append(f"关联稿件 {bv}")
        if not song:
            details.append("默认和最新热榜未找到该条目，请加载对应期数后再查询")
        details.append("MA 编号不支持 au 取流和歌词查询，请使用数字 au 号")
        self._song_empty.set_content(str(title), " · ".join(details))

    def _on_query_error(self, error):
        self._current_sid = None
        self.query_btn.set_loading(False)
        self._song_empty.set_content("查询歌曲失败", error)
        self.notifyRequested.emit(f"查询歌曲失败：{error}", "error")

    def _on_song_ready(self, info):
        self.query_btn.set_loading(False)
        self._current_song = info
        self.song_title.setText(str(info.get("title") or f"au{self._current_sid}"))
        author = info.get("author") or info.get("uname") or "-"
        up = info.get("uname") or "-"
        self.song_sub.setText(f"作者：{author}   ·   UP主：{up}   ·   au{info.get('id', self._current_sid)}")
        self.pill_dur.setText(f"时长 {format_duration(info.get('duration', 0))}")
        stat = info.get("statistic") or {}
        self.pill_play.setText(f"播放 {stat.get('play', info.get('play', '-'))}")
        self.pill_collect.setText(f"收藏 {stat.get('collect', info.get('collect', '-'))}")
        self.pill_coin.setText(f"投币 {info.get('coin_num', '-')}")
        intro = str(info.get("intro") or "").strip()
        self.song_intro.setText(intro or "暂无歌曲简介")
        self.song_intro.setToolTip(intro)

        self.song_cover.setPixmap(svg_pixmap("music", size=28, color=COLORS["text_muted"]))
        pic = info.get("cover") or ""
        if pic and self._cover_loader is not None:
            self._cover_loader.fetch(pic, lambda u, pm: self._on_cover_ready(u, pm) if info is self._current_song else None)
        self._song_stack.setCurrentIndex(1)

    def _on_cover_ready(self, _u, pm):
        if pm is not None and not pm.isNull():
            self.song_cover.setPixmap(make_rounded_pixmap(pm, dp(124), dp(124), radius=dp(10), cover_crop=True))

    def _fetch_stream(self):
        if not self._current_sid:
            self.notifyRequested.emit("请先查询歌曲信息", "warning")
            return
        self._clear_stream()
        self.quality_combo.setEnabled(False)
        self.full_api_check.setEnabled(False)
        self.get_stream_btn.set_loading(True, "获取中...")
        from audio_tab import AudioStreamThread
        qn = self.quality_combo.currentData()
        use_full = self.full_api_check.isChecked()
        parser = self._get_parser()
        mid = str(parser.cookies.get("DedeUserID", ""))
        th = AudioStreamThread(parser, self._current_sid, quality=qn, use_full_api=use_full,
                               mid=int(mid) if mid.isdecimal() else 0)
        th.finished.connect(lambda: (self.quality_combo.setEnabled(True), self.full_api_check.setEnabled(True)))
        th.stream_ready.connect(self._on_stream_ready)
        th.error_occurred.connect(lambda e: (self.get_stream_btn.set_loading(False), self.notifyRequested.emit(f"获取音频流失败：{e}", "error")))
        self._track_thread(th)
        th.start()

    def _on_stream_ready(self, data):
        self.get_stream_btn.set_loading(False)
        self._stream_type = data.get("type", self.quality_combo.currentData())
        cdns = data.get("cdns") or []
        url = cdns[0] if cdns else (data.get("url") or "")
        self._current_stream_url = str(url)
        self.stream_url_edit.setText(self._current_stream_url)
        self.copy_url_btn.setEnabled(bool(self._current_stream_url))
        self.dl_btn.setEnabled(bool(self._current_stream_url) and self._dl_thread is None)
        if self._current_stream_url:
            self.notifyRequested.emit("音频流获取成功", "success")
        else:
            self.notifyRequested.emit("未能获取到可用音频流地址", "warning")

    def _copy_stream(self):
        if self._current_stream_url:
            QApplication.clipboard().setText(self._current_stream_url)
            self.notifyRequested.emit("音频链接已复制到剪贴板", "success")

    def _download_audio(self):
        if not self._current_stream_url:
            return
        save_dir = self.save_picker.text()
        if not save_dir:
            self.notifyRequested.emit("请选择保存目录", "warning")
            return
        try:
            os.makedirs(save_dir, exist_ok=True)
        except OSError as exc:
            self.notifyRequested.emit(f"创建目录失败：{exc}", "error")
            return
        if self._config:
            self._config.set_app_setting("audio_last_save_path", save_dir)
        title = str((self._current_song or {}).get("title") or f"au{self._current_sid}")
        safe = "".join(c for c in title if c.isalnum() or c in " _-()（）【】").strip() or f"au{self._current_sid}"
        ext = "flac" if self._stream_type == 3 else "m4a"
        out_path = os.path.join(save_dir, f"{safe}.{ext}")

        from audio_tab import AudioDownloadThread
        self.dl_progress.setVisible(True)
        self.dl_progress.setValue(0)
        self.dl_btn.setEnabled(False)
        self.cancel_btn.setVisible(True)
        th = AudioDownloadThread(self._get_parser(), self._current_stream_url, out_path)
        th.progress_updated.connect(lambda pct, _m: self.dl_progress.setValueSmooth(pct))
        th.download_finished.connect(self._on_audio_dl_done)
        th.error_occurred.connect(lambda e: self._on_audio_dl_done(False, e))
        self._dl_thread = th
        self._track_thread(th)
        th.start()

    def _cancel_audio_dl(self):
        th = getattr(self, "_dl_thread", None)
        if th is not None:
            th.stop()

    def _on_audio_dl_done(self, ok, msg):
        self._dl_thread = None
        self.dl_progress.setVisible(False)
        self.cancel_btn.setVisible(False)
        self.dl_btn.setEnabled(bool(self._current_stream_url))
        self.notifyRequested.emit(f"音频下载{'完成' if ok else '失败'}：{msg}", "success" if ok else "error")

    def _fetch_lyric(self):
        p = self._get_parser()
        raw = self.lyric_au_input.text().strip()
        sid = p.parse_auid(raw) if raw else self._current_sid
        if not sid:
            self.notifyRequested.emit("请先输入 au 号或查询一首歌曲", "warning")
            return
        if self.lyric_fetch_btn.is_loading():
            return
        self.lyric_view.clear()
        if sid.startswith("MA"):
            self.notifyRequested.emit("MA 是版权音乐库编号，查询歌词需要数字 au 号", "warning")
            return
        self._lyric_sid = sid
        self.lyric_fetch_btn.set_loading(True, "获取中...")
        from audio_tab import LyricThread
        th = LyricThread(p, sid)
        th.lyric_ready.connect(lambda txt: (self.lyric_fetch_btn.set_loading(False), self.lyric_view.setPlainText(txt or "该歌曲暂无歌词")))
        th.error_occurred.connect(lambda e: (self.lyric_fetch_btn.set_loading(False), self.notifyRequested.emit(f"获取歌词失败：{e}", "error")))
        self._track_thread(th)
        th.start()

    def _copy_lyric(self):
        txt = self.lyric_view.toPlainText().strip()
        if txt:
            QApplication.clipboard().setText(txt)
            self.notifyRequested.emit("歌词已复制到剪贴板", "success")

    def _save_lyric(self):
        txt = self.lyric_view.toPlainText().strip()
        if not txt:
            self.notifyRequested.emit("暂无可保存的歌词", "warning")
            return
        path, _ = QFileDialog.getSaveFileName(self, "保存歌词", f"au{self._lyric_sid or 'lyric'}.lrc", "LRC 歌词 (*.lrc);;文本文件 (*.txt)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(txt)
            self.notifyRequested.emit("歌词已保存", "success")

    def _load_rank_periods(self):
        lt = self.rank_type_combo.currentData() or 1
        self.rank_load_btn.set_loading(True, "加载中...")
        from audio_tab import RankPeriodsThread
        th = RankPeriodsThread(self._get_parser(), list_type=lt)
        th.periods_ready.connect(self._on_periods_ready)
        th.error_occurred.connect(lambda e: (self.rank_load_btn.set_loading(False), self.notifyRequested.emit(f"获取榜单期数失败：{e}", "error")))
        self._track_thread(th)
        th.start()

    def _on_periods_ready(self, data):
        self.rank_load_btn.set_loading(False)
        self.rank_period_combo.blockSignals(True)
        self.rank_period_combo.clear()
        items = []
        if isinstance(data, dict):
            for _yr, plist in data.items():
                if isinstance(plist, list):
                    items.extend(plist)
        elif isinstance(data, list):
            items = data
        self._on_rank_songs_ready([])
        items.sort(key=lambda it: it.get("publish_time") or 0, reverse=True)
        for it in items:
            lid = it.get("list_id") or it.get("id")
            title = it.get("title") or f"第 {it.get('period') or it.get('priod') or lid} 期"
            if lid:
                self.rank_period_combo.addItem(str(title), lid)
        self.rank_period_combo.blockSignals(False)
        if self.rank_period_combo.count() > 0:
            self._load_rank_list(0)

    def _load_rank_list(self, _idx=0):
        lid = self.rank_period_combo.currentData()
        if not lid:
            return
        from audio_tab import RankMusicListThread
        th = RankMusicListThread(self._get_parser(), lid)
        self._rank_request = th
        th.music_list_ready.connect(lambda songs: self._on_rank_songs_ready(songs) if self._rank_request is th else None)
        th.error_occurred.connect(lambda e: self.notifyRequested.emit(f"加载榜单歌曲失败：{e}", "error"))
        self._track_thread(th)
        th.start()

    def _on_rank_songs_ready(self, songs):
        self._rank_songs = list(songs or [])
        if not self._rank_songs:
            self._rank_stack.setCurrentWidget(self._rank_empty)
            return
        self.rank_table.setRowCount(len(self._rank_songs))
        for r, s in enumerate(self._rank_songs):
            rk = QTableWidgetItem(f"{r + 1:02d}")
            rk.setTextAlignment(Qt.AlignCenter)
            self.rank_table.setItem(r, 0, rk)
            self.rank_table.setItem(r, 1, QTableWidgetItem(str(s.get("music_title") or s.get("title") or "-")))
            self.rank_table.setItem(r, 2, QTableWidgetItem(str(s.get("singer") or s.get("author") or s.get("uname") or "-")))
            mid = str(s.get("music_id") or s.get("id") or "").strip().upper()
            if mid.startswith("AUMA"):
                mid = mid[2:]
            if mid.startswith("MA"):
                self._chart_by_id[mid] = s
            au = QTableWidgetItem(f"au{mid}" if mid.isdigit() else mid)
            au.setTextAlignment(Qt.AlignCenter)
            self.rank_table.setItem(r, 3, au)
        self._rank_stack.setCurrentWidget(self.rank_table)

    def _on_rank_double_click(self, row, _col):
        if 0 <= row < len(self._rank_songs):
            s = self._rank_songs[row]
            mid = s.get("music_id") or s.get("id")
            if mid:
                self.au_input.setText(self.rank_table.item(row, 3).text())
                self.sub_tabs.setCurrentIndex(0)
                self._query_song()

    def cleanup(self):
        for t in self._threads:
            if t.isRunning() and hasattr(t, "stop"):
                try:
                    t.stop()
                except Exception:
                    pass
