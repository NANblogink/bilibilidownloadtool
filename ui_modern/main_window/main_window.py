# -*- coding: utf-8 -*-
import os
import threading
import time
import requests
from PyQt5 import sip
from PyQt5.QtCore import QEvent, Qt, QTimer, QUrl, pyqtSignal
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtGui import QIcon, QPixmap
from PyQt5.QtWidgets import (
    QApplication,
    QFileDialog,
    QDialog,
    QHBoxLayout,
    QSizePolicy,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from ..adapters import (
    CoverLoader,
    ModernSignalEmitter,
    RealtimeStatsMonitor,
    extract_audio_qualities_from_info,
    extract_bilibili_link,
    extract_episodes_from_info,
    extract_qualities_from_info,
    format_episode_name,
    is_bilibili_url,
    run_on_main_thread,
)
from ..adapters.business import open_path_in_explorer
from ..animations import AnimatedPageStack
from ..components.menus import ModernMenu
from ..components.states import ToastManager
from ..components.window_chrome import ModernFramelessWindow, scrollable_content
from ..dialogs import (
    ModernAccountDialog,
    ModernAnnouncementDialog,
    ModernBatchParseDialog,
    ModernCertDialog,
    ModernDanmakuSelectionDialog,
    ModernEpisodeSelectionDialog,
    ModernFeedbackDialog,
    ModernHelpDialog,
    ModernLoginDialog,
    ModernParseProgressDialog,
    ModernSettingsDialog,
    ModernToolsDialog,
    ModernUpdateDialog,
    ask_confirm,
    show_error,
    show_info,
)
from ..icons import svg_icon
from ..pages import (
    AllInOnePage,
    AudioPage,
    CoverPage,
    DanmakuPage,
    EmojiPage,
    FavoritePage,
    HistoryPage,
    LivePage,
    ModernParseBar,
    SubtitlePage,
    SysInfoPage,
    VideoPage,
)
from ..theme import COLORS, dp, init_scale
from ..windows import (
    ModernBatchDownloadWindow,
    ModernDanmakuToolWindow,
    ModernRecordingTray,
    ModernStreamPlayerDialog,
    ModernTaskManagerWindow,
    ModernVideoToolWindow,
)
from .action_bar import ContextualActionBar
from .sidebar import ModernSidebar
from .title_bar import ModernTitleBar

try:
    from app_config import APP_NAME, load_version_info
except Exception:
    APP_NAME = "B站视频解析工具"

    def load_version_info():
        return {"version": "2.3.1", "description": APP_NAME}


class ModernMainWindow(ModernFramelessWindow):
    window_closed = pyqtSignal()
    v_voucher_captcha_requested = pyqtSignal(dict, object)

    _PARSE_BAR_PAGES = ("all_in_one", "video", "danmaku", "cover")

    def __init__(self, config, task_manager=None, download_manager=None, switch_ui_callback=None, parent=None):
        init_scale(config)
        self._ver_info = load_version_info()
        ver_str = str(self._ver_info.get("version") or "")
        desc = str(self._ver_info.get("description") or APP_NAME)
        super().__init__(title=f"{desc} {ver_str}".strip(), show_header=False, parent=parent)

        self.config = config
        self.task_manager = task_manager
        self.download_manager = download_manager
        self._switch_ui_callback = switch_ui_callback
        self.ui_style = "sidebar"
        self.parser = None

        from ..adapters.signals import ensure_main_thread_invoker
        ensure_main_thread_invoker()
        self.signal_emitter = ModernSignalEmitter(self)
        self.cover_loader = CoverLoader(max_items=200, parent=self)
        self.toast = ToastManager(self)
        self._settings_toast = None

        self.current_video_info = None
        self.current_danmaku_data = None
        self.selected_danmakus = []
        self._user_info = None
        self._avatar_pixmap = None
        self._logged_in = False
        self._last_clip = ""
        self._clipboard_enabled = False
        self._completed_notifications = set()
        self._active_parse_dlg = None
        self._parsing = False
        self._batch_stop = threading.Event()
        self.parse_cancelled = self.parse_stopped = False
        self._batch_results = []
        self._switching_ui = False
        self.batch_windows = {}
        self._task_win = None
        self._video_tool_win = None
        self._danmaku_tool_win = None
        self._stream_player_dlg = None
        self._recording_tray = None
        self._sys_tray = None
        self._login_dlg = None
        self._hist_gen = 0
        self._last_hist_sig = None
        self._prewarm_queue = []
        self._prewarm_timer = None

        self._setup_geometry()
        self._apply_app_icon()

        self.title_bar = ModernTitleBar(self, app_title=desc, version=ver_str, config=config, parent=self)
        self.title_bar.helpClicked.connect(self.open_help_dialog)
        self.title_bar.loginClicked.connect(self.open_login_dialog)
        self.title_bar.accountMenuRequested.connect(self._show_account_menu)
        self.title_bar.minimizeClicked.connect(self.showMinimized)
        self.title_bar.maximizeClicked.connect(self.toggle_maximize)
        self.title_bar.closeClicked.connect(self.custom_close)
        self.root_layout().addWidget(self.title_bar)

        body_shell = QWidget(self)
        body_lay = QHBoxLayout(body_shell)
        body_lay.setContentsMargins(0, 0, 0, 0)
        body_lay.setSpacing(0)

        self.sidebar = ModernSidebar(parent=body_shell)
        self.sidebar.pageSelected.connect(self.switch_page)
        self.sidebar.toolTriggered.connect(self._on_tool_triggered)
        self.sidebar.settingsTriggered.connect(lambda: self.open_settings())
        body_lay.addWidget(self.sidebar)

        self._workspace = QWidget(body_shell)
        self._workspace.setObjectName("modernWorkspace")
        self._workspace.setAttribute(Qt.WA_StyledBackground, True)
        ws_lay = QVBoxLayout(self._workspace)
        ws_lay.setContentsMargins(0, 0, 0, 0)
        ws_lay.setSpacing(0)

        self._inner_wrap = QWidget(self._workspace)
        inner_lay = QVBoxLayout(self._inner_wrap)
        inner_lay.setContentsMargins(dp(18), dp(14), dp(18), dp(14))
        inner_lay.setSpacing(dp(12))

        last_url = str(config.get_app_setting("last_parse_url", "") or "") if config else ""
        self.parse_bar = ModernParseBar(initial_url=last_url, parent=self._inner_wrap)
        self.parse_bar.parseRequested.connect(self.on_parse)
        self.parse_bar.batchParseRequested.connect(self.on_batch_parse)
        self.parse_bar.results_combo.currentIndexChanged.connect(self._select_batch_result)
        inner_lay.addWidget(self.parse_bar)

        self.page_stack = AnimatedPageStack(
            self._inner_wrap,
            duration=200,
            orientation="vertical",
            slide_px=10,
            bg_color=COLORS["bg"],
        )
        self._pages = {}
        self._page_order = []

        self.all_in_one_page = AllInOnePage(config=config, parent=self.page_stack)
        self.video_page = VideoPage(config=config, cover_loader=self.cover_loader, parent=self.page_stack)
        self.danmaku_page = DanmakuPage(parent=self.page_stack)
        self.favorite_page = FavoritePage(cover_loader=self.cover_loader, parent=self.page_stack)
        self.cover_page = CoverPage(cover_loader=self.cover_loader, parent=self.page_stack)
        self.history_page = HistoryPage(parent=self.page_stack)
        self.sysinfo_page = SysInfoPage(parent=self.page_stack)
        self.live_page = LivePage(config=config, cookie_provider=self._get_cookies_tuple, cover_loader=self.cover_loader, parent=self.page_stack)
        self.emoji_page = EmojiPage(config=config, cookie_provider=self._get_cookies_tuple, cover_loader=self.cover_loader, parent=self.page_stack)
        self.audio_page = AudioPage(config=config, cookie_provider=self._get_cookies_tuple, cover_loader=self.cover_loader, parent=self.page_stack)
        self.subtitle_page = SubtitlePage(config=config, cookie_provider=self._get_cookies_tuple, parent=self.page_stack)

        for key, page in (
            ("all_in_one", self.all_in_one_page),
            ("video", self.video_page),
            ("danmaku", self.danmaku_page),
            ("favorite", self.favorite_page),
            ("cover", self.cover_page),
            ("history", self.history_page),
            ("sysinfo", self.sysinfo_page),
            ("live", self.live_page),
            ("emoji", self.emoji_page),
            ("audio", self.audio_page),
            ("subtitle", self.subtitle_page),
        ):
            self._pages[key] = page
            self._page_order.append(key)
            self.page_stack.addWidget(scrollable_content(page))

        inner_lay.addWidget(self.page_stack, 1)
        ws_lay.addWidget(self._inner_wrap, 1)

        self.action_bar = ContextualActionBar(parent=self._workspace)
        ws_lay.addWidget(self.action_bar)

        body_lay.addWidget(self._workspace, 1)
        self.root_layout().addWidget(body_shell, 1)

        self.url_edit = self.parse_bar.url_edit
        self.episode_range_edit = self.parse_bar.episode_range_edit
        self.status_label = self.action_bar.status_label
        self.path_edit = self.video_page.path_picker.edit
        self.quality_combo = self.video_page.quality_combo
        self.audio_quality_combo = self.video_page.audio_combo
        self.download_btn = self.action_bar.download_btn
        self.download_video_btn = self.action_bar.download_video_btn
        self.download_audio_btn = self.action_bar.download_audio_btn
        self.cancel_btn = self.action_bar.cancel_btn

        self._connect_signals()
        from core.link_selection import LinkSelection
        self._link_selection = LinkSelection(self)

        self._stats_monitor = RealtimeStatsMonitor(self, parent=self)
        self._stats_monitor.stats_updated.connect(self._on_stats_updated)
        self._stats_monitor.start()

        self._bg_timer = QTimer(self)
        self._bg_timer.setInterval(1500)
        self._bg_timer.timeout.connect(self._sync_bg_task_indicator)
        self._bg_timer.start()

        self._init_system_tray()
        self.live_page.recordingChanged.connect(self._sync_recording_tray)
        self._sync_recording_tray()
        if config:
            self._apply_download_preferences({
                "danmaku_output_format": config.get_app_setting("danmaku_output_format", "XML")
            })

        self.switch_page("video", animate=False)

        QTimer.singleShot(400, self._post_init)

    def _setup_geometry(self):
        scr = QApplication.primaryScreen()
        if scr:
            sg = scr.availableGeometry()
            self.setMinimumSize(min(dp(660), sg.width()), min(dp(440), sg.height()))
            w = min(sg.width(), max(self.minimumWidth(), min(dp(1280), int(sg.width() * 0.78))))
            h = min(sg.height(), max(self.minimumHeight(), min(dp(820), int(sg.height() * 0.82))))
            self.resize(w, h)
            self.move(sg.left() + (sg.width() - w) // 2, sg.top() + (sg.height() - h) // 2)
        else:
            self.setMinimumSize(dp(660), dp(440))
            self.resize(dp(1280), dp(820))

    def _apply_app_icon(self):
        try:
            from icon_manager import get_effective_icon_path
            p = get_effective_icon_path(self.config)
            if p and os.path.isfile(p):
                self.setWindowIcon(QIcon(p))
        except Exception:
            pass

    def _handle_captcha(self, data, callback):
        from ui import BilibiliDownloader
        BilibiliDownloader._on_v_voucher_captcha_requested(self, data, callback)

    def _connect_signals(self):
        self.v_voucher_captcha_requested.connect(self._handle_captcha, Qt.QueuedConnection)
        self.all_in_one_page.savePathChanged.connect(self._sync_save_path)
        self.video_page.savePathChanged.connect(self._sync_save_path)

        self.video_page.saveCoverRequested.connect(self._save_main_cover)
        self.video_page.selectEpisodesRequested.connect(self.open_episode_selection)

        self.danmaku_page.selectDanmakuRequested.connect(self.open_danmaku_selection)
        self.danmaku_page.downloadDanmakuOnlyRequested.connect(lambda: self.on_download(3))

        self.favorite_page.loginRequested.connect(self.open_login_dialog)
        self.favorite_page.refreshFoldersRequested.connect(self.refresh_folders)
        self.favorite_page.folderSelected.connect(self._load_folder_contents)
        self.favorite_page.parseSelectedRequested.connect(self._parse_favorite_items)
        self.favorite_page.downloadCoversRequested.connect(self._download_favorite_covers)

        self.cover_page.saveCurrentRequested.connect(self._save_cover_dict)
        self.cover_page.batchDownloadRequested.connect(self._batch_save_covers)
        self.cover_page.coverAvailabilityChanged.connect(self.action_bar.set_cover_actions_enabled)

        self.history_page.reparseRequested.connect(self._reparse_url)
        self.history_page.clearHistoryRequested.connect(self._clear_history)
        self.history_page.deleteRecordRequested.connect(self._delete_history_record)

        self.sysinfo_page.installHevcRequested.connect(lambda: self.signal_emitter.install_hevc.emit())

        for pg in (self.live_page, self.emoji_page, self.audio_page, self.subtitle_page):
            pg.notifyRequested.connect(self.show_notification)
        self.live_page.playStreamRequested.connect(self.open_stream_player)

        self.action_bar.downloadAllInOneClicked.connect(self.on_all_in_one_download)
        self.action_bar.downloadFullVideoClicked.connect(lambda: self.on_download(0))
        self.action_bar.downloadVideoOnlyClicked.connect(lambda: self.on_download(2))
        self.action_bar.downloadAudioOnlyClicked.connect(lambda: self.on_download(1))
        self.action_bar.cancelDownloadClicked.connect(self.on_cancel_download)
        self.action_bar.downloadDanmakuClicked.connect(lambda: self.on_download(3))
        self.action_bar.selectDanmakuClicked.connect(self.open_danmaku_selection)
        self.action_bar.saveCoverClicked.connect(self._save_current_cover_from_bar)
        self.action_bar.batchCoverClicked.connect(lambda: self._batch_save_covers(self.cover_page.all_covers()))
        self.action_bar.openTaskManagerClicked.connect(self.open_task_manager)

        self.signal_emitter.show_notification.connect(self.show_notification)
        self.signal_emitter.show_debug_window.connect(self.show_debug_window)
        self.signal_emitter.user_info_updated.connect(self._on_user_info_updated)
        self.signal_emitter.cookie_verified.connect(self._on_cookie_verified)
        self.signal_emitter.hevc_checked.connect(self.sysinfo_page.set_hevc_status)
        self.signal_emitter.hevc_install_finished.connect(
            lambda ok, msg: self.show_notification(msg, "success" if ok else "error")
        )
        self.signal_emitter.parse_progress.connect(self._on_parse_progress)
        self.signal_emitter.parse_finished.connect(self._on_parse_finished)
        self.signal_emitter.download_progress.connect(self.update_download_progress)
        self.signal_emitter.update_available.connect(self._on_update_available)
        self.signal_emitter.announcements_ready.connect(self._on_announcements_ready)

        # Direct download_manager signals (in case launched standalone without main.py)
        if self.download_manager is not None:
            try:
                self.download_manager.global_progress_updated.connect(self.update_download_progress)
                self.download_manager.episode_progress_updated.connect(self.update_episode_progress)
                self.download_manager.episode_finished.connect(self.finish_episode)
                self.download_manager.task_status_changed.connect(self._on_task_status)
            except Exception:
                pass

    def _post_init(self):
        if self._switching_ui:
            return
        self._refresh_history()
        if self.config:
            self.title_bar.set_show_fps(bool(self.config.get_app_setting("show_titlebar_fps", False)))
            self.title_bar.set_show_speed(bool(self.config.get_app_setting("show_download_speed", True)))
        # 登录状态和 HEVC 检测由 main.init_tasks 统一发起。
        from app_config import IS_BETA_BUILD
        if IS_BETA_BUILD:
            from cloud_service import CloudService
            from ui import BetaAuthDialog
            cloud = CloudService()
            if BetaAuthDialog(self, cloud.client_id, cloud).exec_() != QDialog.Accepted:
                self.quit_directly()
                return
        if self.config:
            self._set_clipboard_detection(self.config.get_app_setting("clipboard_auto_detect", True))
            if self.config.get_app_setting("auto_check_update", True):
                self._check_update(silent=True)

        self._prewarm_queue = [p for k, p in self._pages.items() if k != self.active_page_key()]
        self._prewarm_timer = QTimer(self)
        self._prewarm_timer.setInterval(35)
        self._prewarm_timer.timeout.connect(self._prewarm_step)
        self._prewarm_timer.start()

    def _prewarm_step(self):
        if not self._prewarm_queue:
            if self._prewarm_timer is not None:
                self._prewarm_timer.stop()
            return
        page = self._prewarm_queue.pop(0)
        try:
            page.ensurePolished()
            sz = self.page_stack.size()
            if sz.width() > 24 and sz.height() > 24:
                page.resize(sz)
            lay = page.layout()
            if lay is not None:
                lay.activate()
            for child in page.findChildren(QWidget):
                child.ensurePolished()
        except Exception:
            pass

    def switch_page(self, key, animate=True):
        if key not in self._pages:
            return
        idx = self._page_order.index(key)
        if key == self.active_page_key() and self.page_stack.currentIndex() == idx:
            return
        self.sidebar.set_active(key, animate=animate)

        # Update the stack geometry before the transition to avoid a blank strip.
        want_pb = key in self._PARSE_BAR_PAGES
        old_pb = self.parse_bar.isVisible()
        old_ab = self.action_bar.isVisible()
        self.parse_bar.setVisible(want_pb)
        self.action_bar.set_page(key)
        if old_pb != self.parse_bar.isVisible() or old_ab != self.action_bar.isVisible():
            if self._workspace.layout() is not None:
                self._workspace.layout().activate()
            if self._inner_wrap.layout() is not None:
                self._inner_wrap.layout().activate()

        if animate:
            self.page_stack.switch_to(idx, animate=True)
        else:
            self.page_stack.setCurrentIndex(idx)

        if key == "history":
            self._refresh_history()
        elif key == "cover":
            self.cover_page.set_covers_from_video_info(self.current_video_info)
        elif key == "favorite":
            if self._logged_in and self.config and self.config.get_app_setting("favorites_refresh_mode", "manual") == "auto":
                self.refresh_folders()

    def active_page_key(self):
        return self.sidebar.active_key()

    def _on_tool_triggered(self, key):
        if key == "tool_task":
            self.open_task_manager()
        elif key == "tool_video":
            self.open_video_tool()
        elif key == "tool_danmaku":
            self.open_danmaku_tool()

    def _sync_save_path(self, path):
        if not path:
            return
        for page in (self.all_in_one_page, self.video_page):
            blocked = page.blockSignals(True)
            try:
                page.set_save_path(path)
            finally:
                page.blockSignals(blocked)
        if self.config and self.config.get_app_setting("last_save_path") != path:
            self.config.set_app_setting("last_save_path", path)

    def _on_task_status(self, task_id):
        if not self.task_manager or not self.config:
            return
        task = self.task_manager.get_task(task_id) or {}
        if task.get("status") != "completed":
            self._completed_notifications.discard(task_id)
            return
        if task_id in self._completed_notifications:
            return
        self._completed_notifications.add(task_id)
        if self.config.get_app_setting("play_sound_on_complete", False):
            QApplication.beep()
        if self.config.get_app_setting("auto_open_folder", False):
            path = task.get("save_path")
            if path and os.path.isdir(path):
                open_path_in_explorer(path)

    def on_parse(self):
        url = self.parse_bar.url()
        if self._link_selection.handles(url):
            return
        if not url:
            self.show_notification("请先输入 B站视频链接或 BV / av / ss 号", "warning")
            return
        self._start_parse([url])

    def _clear_parse_result(self):
        self.current_video_info = None
        self.all_in_one_page.set_video_info(None)
        self.cover_page.set_covers_from_video_info({})
        self._apply_danmaku([])
        self.action_bar.set_video_actions_enabled(False)

    def _start_parse(self, urls):
        if self._parsing or not urls:
            return
        self._parsing = True
        self._batch_results = []
        self._batch_stop.clear()
        self.parse_bar.results_combo.hide()
        self.parse_bar.results_combo.clear()
        url = urls[0]
        self.parse_bar.set_url(url)
        self._clear_parse_result()
        self.parse_bar.set_parsing(True, batch=len(urls) > 1)
        self.action_bar.set_status("正在解析视频链接...")
        self.action_bar.set_progress(15)
        self.video_page.show_loading("正在解析视频信息与清晰度...")
        if self.config:
            try:
                self.config.set_app_setting("last_parse_url", url)
            except Exception:
                pass

        mode = self.parse_bar.parse_mode()
        ep_page = self.parse_bar.episode_page()

        if len(urls) == 1 and self.signal_emitter.receivers(self.signal_emitter.parse_start) > 0:
            self.signal_emitter.parse_start.emit(url, False, ep_page, mode)
        else:
            from core.parse_request import start_parse
            start_parse(self, self.parser, urls if len(urls) > 1 else url, False, ep_page, mode, self._batch_stop)

    def _select_batch_result(self, index):
        if not 0 <= index < len(self._batch_results):
            return
        url, info = self._batch_results[index]
        self._clear_parse_result()
        self.parse_bar.set_url(url)
        self._display_result(info)

    def _show_batch_results(self, batch):
        self._batch_results = batch["results"]
        combo = self.parse_bar.results_combo
        combo.blockSignals(True)
        good = []
        for i, (link, result) in enumerate(self._batch_results):
            if result.get("success"):
                good.append(i)
                label = result.get("title") or link
            else:
                label = "失败 · " + link
            combo.addItem(f"{i+1}. {label}")
        index = good[0] if good else 0
        combo.setCurrentIndex(index)
        combo.blockSignals(False)
        combo.setVisible(bool(self._batch_results))
        if self._batch_results:
            self._select_batch_result(index)
        else:
            self.video_page.show_empty()
        count = len(self._batch_results)
        self.action_bar.set_progress(0, f"批量解析 {count}/{batch['total']}，成功 {len(good)}，失败 {count-len(good)}")

    def _on_parse_progress(self, pct, msg):
        self.action_bar.set_progress(pct, msg)
        if self._active_parse_dlg is not None and self._active_parse_dlg.isVisible():
            self._active_parse_dlg.update_progress(pct, msg)

    def _on_parse_finished(self, info):
        self._parsing = False
        self.parse_bar.set_parsing(False)
        if self._active_parse_dlg is not None:
            try:
                self._active_parse_dlg.accept()
            except Exception:
                pass
            self._active_parse_dlg = None

        if isinstance(info, dict) and info.get("type") == "batch":
            self._show_batch_results(info)
        else:
            self._display_result(info)

    def _display_result(self, info):
        if not isinstance(info, dict) or not info.get("success"):
            err = str(info.get("error") if isinstance(info, dict) and info.get("error") else "解析失败，请检查链接或网络状态")
            self.video_page.show_empty()
            self.action_bar.set_progress(0, f"解析失败：{err}")
            self.action_bar.set_video_actions_enabled(False)
            self.show_notification(err, "error")
            return

        kind = info.get("type")
        if kind in ("audio", "live", "space"):
            self.video_page.show_empty()
            self.action_bar.set_progress(0, "链接解析完成")
            if kind == "space":
                from ui import BilibiliDownloader
                BilibiliDownloader._on_show_space_videos_impl(self, info["space_info"], info)
            elif kind == "live":
                self.switch_page("live")
                self.live_page.sub_tabs.setCurrentIndex(0)
                self.live_page.room_input.setText(str(info["id"]))
                self.live_page._query_room()
            else:
                self.switch_page("audio")
                self.audio_page.sub_tabs.setCurrentIndex(0)
                self.audio_page.au_input.setText("au" + str(info["id"]))
                self.audio_page._query_song()
            return

        self.current_video_info = info
        self.video_page.set_video_info(info)
        self.all_in_one_page.set_video_info(info)
        self.cover_page.set_covers_from_video_info(info)

        has_video = bool(
            extract_qualities_from_info(info)
            or info.get("video_url")
            or info.get("dash")
            or info.get("durl")
            or extract_episodes_from_info(info)
        )
        has_audio = bool(
            extract_audio_qualities_from_info(info)
            or info.get("audio_url")
            or has_video
        )
        self.action_bar.set_video_actions_enabled(True, has_video=has_video, has_audio=has_audio)
        self.action_bar.set_progress(0, "解析成功 — 可选择清晰度、集数并开始下载")
        self.show_notification(f"解析成功：{info.get('title', '')[:40]}", "success")

        cid = info.get("cid")
        if cid and self.parser is not None:
            self._fetch_danmaku_async(cid, info.get("aid"))

        bv = info.get("bvid") or self.parse_bar.url()
        if bv:
            self.subtitle_page.source_input.setText(str(bv))

        if "linked_episode_index" not in info and not self._batch_results and self.video_page.full_mode_check.isChecked() and self.active_page_key() == "video":
            self.video_page.set_all_episodes_checked(True)
            QTimer.singleShot(200, lambda: self.on_download(0) if self.current_video_info is info else None)

    def start_batch_parse_with_urls(self, urls):
        self._start_parse(urls)

    def download_space_videos(self, *args):
        from ui import BilibiliDownloader
        if getattr(self, "parser_thread", None) and self.parser_thread.isRunning():
            self.show_notification("正在解析上一批作品，请稍后重试", "warning")
            return
        self.parse_cancelled = self.parse_stopped = False
        BilibiliDownloader.download_space_videos(self, *args)

    def on_space_videos_parsed(self, tasks, success_count, total_videos, space_info):
        if not tasks or self.download_manager is None:
            self.show_notification("没有可下载的任务", "error")
            return
        bw = self._get_or_create_batch_window(space_info.get("name") or "UP 主作品", tasks[0][3]["save_path"])
        bw.show()
        bw.raise_()
        self.action_bar.set_downloading(True)

        def submit(start):
            if self.parse_cancelled or self._switching_ui:
                return
            for video, episodes, task_id, params in tasks[start:start + 10]:
                self.batch_windows[task_id] = bw
                for i, ep in enumerate(episodes):
                    name = format_episode_name(ep, i, params.get("video_info") or video, total=len(episodes))
                    bw.add_episode(task_id, i, name, tooltip=ep.get("title") or name)
                self.download_manager.start_download(params)
            if start + 10 < len(tasks):
                QTimer.singleShot(10, lambda: submit(start + 10))
            else:
                self.show_notification(f"已提交 {success_count}/{total_videos} 个视频", "success")

        submit(0)

    def _fetch_danmaku_async(self, cid, aid=None):
        source = self.current_video_info

        def _worker():
            try:
                dm = self.parser.get_danmaku(cid, aid=aid)
                run_on_main_thread(lambda: self._apply_danmaku(dm) if self.current_video_info is source else None)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_danmaku(self, dm_payload):
        self.current_danmaku_data = dm_payload
        self.danmaku_page.set_danmaku_data(dm_payload)
        has_dm = bool(self.danmaku_page._all_items)
        self.action_bar.set_danmaku_actions_enabled(has_dm)

    def _reparse_url(self, url):
        if not url:
            return
        self.parse_bar.set_url(url)
        self.switch_page("video")
        QTimer.singleShot(100, self.on_parse)

    def on_batch_parse(self):
        if self._parsing:
            self._batch_stop.set()
            self.parse_bar.batch_btn.setEnabled(False)
            self.action_bar.set_status("当前链接完成后停止解析")
            return
        dlg = ModernBatchParseDialog(parent=self)
        if dlg.exec_() == dlg.Accepted:
            self._start_parse(dlg.urls())
        dlg.deleteLater()

    def _select_link_result(self, info):
        self._batch_results = []
        self._display_result(info)

    def on_all_in_one_download(self):
        if not self.current_video_info:
            self.show_notification("请先解析视频链接", "warning")
            return
        cfg = self.all_in_one_page.get_download_config()
        episodes = cfg["episodes"]
        if not episodes:
            self.show_notification("请先勾选至少一个分P / 集数", "warning")
            return
        if not any((cfg["download_video"], cfg["download_danmaku"], cfg["download_cover"], cfg["download_subtitle"])):
            self.show_notification("请至少勾选一项要下载的内容", "warning")
            return
        self._submit_download(
            episodes=episodes,
            qn=cfg["qn"],
            audio_q=self.video_page.selected_audio_quality(),
            save_path=cfg["save_path"],
            download_video=cfg["download_video"],
            download_danmaku=cfg["download_danmaku"],
            danmaku_format=cfg["danmaku_format"],
            download_cover=cfg["download_cover"],
            download_subtitle=cfg["download_subtitle"],
            content_type=0 if cfg["download_video"] else 3,
        )

    def on_download(self, content_type=0):
        """content_type: 0=完整视频, 1=仅音频, 2=仅画面, 3=仅弹幕"""
        if not self.current_video_info:
            self.show_notification("请先解析视频链接", "warning")
            return
        episodes = self.video_page.selected_episodes()
        if not episodes:
            self.show_notification("请先勾选要下载的视频集数", "warning")
            return

        download_video = content_type in (0, 2)
        qn = self.video_page.selected_qn() or 80
        audio_q = self.video_page.selected_audio_quality()
        save_path = self.video_page.save_path() or self.all_in_one_page.save_path()
        download_dm = (content_type == 3) or self.danmaku_page.download_with_video_check.isChecked()
        dm_fmt = self.danmaku_page.danmaku_format()

        self._submit_download(
            episodes=episodes,
            qn=qn,
            audio_q=audio_q,
            save_path=save_path,
            download_video=download_video,
            download_danmaku=download_dm,
            danmaku_format=dm_fmt,
            download_cover=False,
            download_subtitle=False,
            content_type=content_type,
        )

    def _submit_download(
        self,
        episodes,
        qn,
        audio_q,
        save_path,
        download_video,
        download_danmaku,
        danmaku_format,
        download_cover,
        download_subtitle,
        content_type,
    ):
        if not save_path:
            self.show_notification("请选择保存目录", "warning")
            return
        os.makedirs(save_path, exist_ok=True)
        task_id = str(int(time.time() * 1000))

        params = {
            "url": self.parse_bar.url(),
            "video_info": self.current_video_info,
            "qn": qn,
            "selected_codecid": 0,
            "video_output_codec": self.config.get_app_setting("video_output_codec", "h264") if self.config else "h264",
            "save_path": save_path,
            "episodes": episodes,
            "resume_download": True,
            "task_id": task_id,
            "download_danmaku": download_danmaku,
            "danmaku_format": danmaku_format,
            "download_video": download_video,
            "download_cover": download_cover,
            "download_subtitle": download_subtitle,
            "download_content_type": content_type,
            "video_format": self.config.get_app_setting("video_output_format", "mp4") if self.config else "mp4",
            "audio_format": self.config.get_app_setting("audio_output_format", "m4a") if self.config else "m4a",
            "audio_quality": audio_q,
        }

        bw = self._get_or_create_batch_window(self.current_video_info.get("title", "下载队列"), save_path)
        for i, ep in enumerate(episodes):
            ep_name = format_episode_name(ep, i, self.current_video_info, total=len(episodes))
            bw.add_episode(task_id, i, ep_name, tooltip=str(ep.get("title") or ep_name))
        self.batch_windows[task_id] = bw
        bw.show()
        bw.raise_()

        self.action_bar.set_downloading(True)
        self.action_bar.set_status(f"已提交下载任务（共 {len(episodes)} 项）...")

        if self.download_manager is not None:
            QTimer.singleShot(80, lambda: self.download_manager.start_download(params))
        else:
            self.show_notification("下载引擎未初始化", "error")

    def _get_or_create_batch_window(self, title, save_path):
        for w in self.batch_windows.values():
            if isinstance(w, ModernBatchDownloadWindow):
                w.set_save_path(save_path)
                return w
        bw = ModernBatchDownloadWindow(title=title, save_path=save_path, parent=None)
        bw.cancelAllRequested.connect(self.on_cancel_download)
        return bw

    def on_cancel_download(self):
        self.parse_cancelled = True
        if self.download_manager is not None:
            try:
                self.download_manager.cancel_all()
            except Exception:
                pass
        self.action_bar.set_downloading(False)
        self.action_bar.set_status("下载已取消")
        self.show_notification("已取消当前下载任务", "info")

    def update_download_progress(self, progress, message):
        run_on_main_thread(lambda: self.action_bar.set_progress(progress, message))

    def update_episode_progress(self, task_id, ep_idx, progress, status):
        def _upd():
            bw = self.batch_windows.get(str(task_id))
            if bw is not None:
                bw.update_episode_progress(task_id, ep_idx, progress, status)
        run_on_main_thread(_upd)

    def finish_episode(self, task_id, ep_idx, success, message):
        def _fin():
            bw = self.batch_windows.get(str(task_id))
            if bw is not None:
                bw.finish_episode(task_id, ep_idx, success, message)
            self._sync_bg_task_indicator()
            if success:
                self._record_history_entry(task_id, ep_idx, message, "success")
            else:
                self._record_history_entry(task_id, ep_idx, message, "failed")
            if self.active_page_key() == "history":
                self._refresh_history()
        run_on_main_thread(_fin)

    def _record_history_entry(self, task_id, ep_idx, msg, status):
        try:
            from download_history import DownloadHistory
            task = (self.task_manager.get_task(task_id) if self.task_manager else None) or {}
            vi = task.get("video_info") or self.current_video_info or {}
            episodes = task.get("episodes") or []
            ep = episodes[ep_idx] if 0 <= ep_idx < len(episodes) else {}
            DownloadHistory().add_record(
                bvid=str(ep.get("bvid") or vi.get("bvid") or ""),
                title=str(ep.get("title") or vi.get("title") or "B站视频"),
                url=task.get("url") or self.parse_bar.url(),
                save_path=task.get("save_path") or self.video_page.save_path(),
                file_path=ep.get("file_path", "") if status == "success" else "",
                quality=str(task.get("qn") or self.video_page.quality_combo.currentText()),
                status=status,
                error_msg="" if status == "success" else str(msg),
            )
        except Exception:
            pass

    def _sync_bg_task_indicator(self):
        cnt = 0
        if self.task_manager is not None:
            try:
                active = self.task_manager.get_tasks_by_status("downloading") or []
                cnt = len(active)
            except Exception:
                cnt = 0
        self.sidebar.set_task_badge(cnt)
        self.action_bar.set_background_task_count(cnt)
        self.action_bar.set_downloading(cnt > 0)

    def _save_main_cover(self):
        cov = self.cover_page.current_cover()
        if cov:
            self._save_cover_dict(cov)

    def _save_current_cover_from_bar(self):
        cov = self.cover_page.current_cover()
        if cov:
            self._save_cover_dict(cov)

    def _save_cover_dict(self, cov):
        url = cov.get("url") or ""
        title = cov.get("title") or "cover"
        if not url:
            return
        safe = "".join(c for c in title if c.isalnum() or c in " _-()（）【】").strip() or "cover"
        path, _ = QFileDialog.getSaveFileName(self, "保存封面原图", f"{safe}.jpg", "图片文件 (*.jpg *.png *.webp)")
        if not path:
            return

        def _worker():
            try:
                r = requests.get(url, timeout=15)
                r.raise_for_status()
                with open(path, "wb") as f:
                    f.write(r.content)
                self.signal_emitter.show_notification.emit(f"封面已保存：{os.path.basename(path)}", "success")
            except Exception as e:
                self.signal_emitter.show_notification.emit(f"封面保存失败：{e}", "error")

        threading.Thread(target=_worker, daemon=True).start()

    def _batch_save_covers(self, covers):
        if not covers:
            return
        folder = QFileDialog.getExistingDirectory(self, "选择封面批量保存目录", self.video_page.save_path())
        if not folder:
            return
        self.show_notification(f"正在批量保存 {len(covers)} 张封面...", "info")

        def _worker():
            ok = 0
            for i, c in enumerate(covers):
                try:
                    self._download_cover_worker(c["url"], f"{i + 1:02d}_{c['title']}", folder)
                    ok += 1
                except Exception:
                    pass
            self.signal_emitter.show_notification.emit(f"封面批量保存完成：成功 {ok} / {len(covers)} 张", "success")

        threading.Thread(target=_worker, daemon=True).start()

    @staticmethod
    def _download_cover_worker(url, title, folder):
        if url.startswith("//"):
            url = "https:" + url
        elif url.startswith("http://") and "hdslb.com" in url:
            url = "https://" + url[len("http://"):]
        sess = requests.Session()
        sess.trust_env = False
        r = sess.get(url, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.bilibili.com/"}, timeout=15)
        r.raise_for_status()
        safe = "".join(c for c in title if c.isalnum() or c in " _-()（）【】").strip() or "cover"
        ext = url.rsplit(".", 1)[-1].split("?")[0].lower() if "." in url else "jpg"
        if ext not in ("jpg", "jpeg", "png", "webp"):
            ext = "jpg"
        with open(os.path.join(folder, f"{safe}.{ext}"), "wb") as f:
            f.write(r.content)

    def open_episode_selection(self):
        if not self.current_video_info:
            return
        eps = extract_episodes_from_info(self.current_video_info)
        dlg = ModernEpisodeSelectionDialog(
            eps,
            video_info=self.current_video_info,
            preselected=self.video_page.selected_episodes(),
            parent=self,
        )
        try:
            if dlg.exec_() == dlg.Accepted:
                picked = dlg.selected_episodes()
                self.video_page.sync_selected_episodes(picked)
                self.show_notification(f"已选择 {len(picked)} 集", "info")
        finally:
            dlg.deleteLater()

    def open_danmaku_selection(self):
        items = self.danmaku_page._all_items
        if not items:
            self.show_notification("暂无可筛选的弹幕", "warning")
            return
        dlg = ModernDanmakuSelectionDialog(items, parent=self)
        try:
            if dlg.exec_() == dlg.Accepted:
                self.selected_danmakus = dlg.selected_danmakus()
                self.show_notification(f"已选定 {len(self.selected_danmakus)} 条弹幕", "success")
        finally:
            dlg.deleteLater()

    def refresh_folders(self):
        if self.parser is None or not self._logged_in:
            self.favorite_page.show_not_logged_in()
            return
        self.favorite_page.show_loading("正在加载收藏夹列表...")

        def _worker():
            try:
                res = self.parser.get_user_folders()
                if isinstance(res, dict) and res.get("success") is False:
                    err = str(res.get("error") or "加载失败")
                    run_on_main_thread(lambda: self.favorite_page.show_error(err))
                    return
                folders = res if isinstance(res, list) else (res.get("folders") or res.get("data") or [] if isinstance(res, dict) else [])
                run_on_main_thread(lambda: self.favorite_page.set_folders(list(folders)))
            except Exception as e:
                msg = str(e)
                run_on_main_thread(lambda: self.favorite_page.show_error(msg))

        threading.Thread(target=_worker, daemon=True).start()

    def _load_folder_contents(self, folder):
        if self.parser is None:
            return
        mid = folder.get("id") or folder.get("media_id")
        if not mid:
            return

        def _worker():
            try:
                res = self.parser.get_folder_content(mid, page=1, page_size=40, get_all=False)
                items = res if isinstance(res, list) else (res.get("medias") or res.get("items") or res.get("data") or [] if isinstance(res, dict) else [])
                run_on_main_thread(lambda: self.favorite_page.set_folder_items(list(items)))
            except Exception as e:
                msg = str(e)
                run_on_main_thread(lambda: self.favorite_page.show_error(msg))

        threading.Thread(target=_worker, daemon=True).start()

    def _parse_favorite_items(self, items):
        if not items:
            return
        urls = [item.get("bvid") or item.get("bv_id") for item in items]
        self.switch_page("video")
        self._start_parse([str(bv) for bv in urls if bv])

    def _download_favorite_covers(self, items):
        covers = [{"title": str(it.get("title") or "cover"), "url": str(it.get("cover") or it.get("pic") or "")} for it in items if it.get("cover") or it.get("pic")]
        self._batch_save_covers(covers)

    def _refresh_history(self):
        self._hist_gen += 1
        gen = self._hist_gen

        def _worker():
            try:
                from download_history import DownloadHistory
                records = list(DownloadHistory().get_all_records() or [])
            except Exception:
                records = []
            sig = (len(records), str(records[0].get("id") if records else ""), str(records[-1].get("id") if records else ""))

            def _apply():
                if gen != self._hist_gen or sip.isdeleted(self):
                    return
                if sig == self._last_hist_sig and self._last_hist_sig is not None:
                    return
                self._last_hist_sig = sig
                self.history_page.set_records(records)

            run_on_main_thread(_apply)

        threading.Thread(target=_worker, daemon=True).start()

    def _clear_history(self):
        if not ask_confirm(self, "清空下载历史", "确定要清空全部下载历史记录吗？", "此操作仅清除记录列表，不会删除磁盘上的本地文件。", confirm_text="清空历史", danger=True):
            return
        try:
            from download_history import DownloadHistory
            DownloadHistory().clear_records()
        except Exception:
            pass
        self._refresh_history()
        self.show_notification("下载历史已清空", "success")

    def _delete_history_record(self, rec):
        rid = rec.get("id")
        if rid is not None:
            try:
                from download_history import DownloadHistory
                DownloadHistory().delete_record(rid)
            except Exception:
                pass
        self._refresh_history()

    def _get_cookies_tuple(self):
        if self.parser is None:
            return ({}, "")
        cookies = dict(getattr(self.parser, "cookies", None) or {})
        csrf = str(cookies.get("bili_jct") or "")
        return (cookies, csrf)

    def _load_user_info_async(self):
        def _worker():
            try:
                if self.parser is not None:
                    info = self.parser.get_user_info()
                    self.signal_emitter.user_info_updated.emit(info if isinstance(info, dict) else {})
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _on_user_info_updated(self, info):
        if not isinstance(info, dict):
            return
        data = info.get("data") if isinstance(info.get("data"), dict) else info
        logged = bool(info.get("success") or info.get("isLogin") or data.get("isLogin") or data.get("uname"))
        if not logged and not info.get("login_expired") and (getattr(self.parser, "cookies", None) or {}).get("SESSDATA"):
            return
        self._logged_in = logged
        self._user_info = data if logged else None
        if logged:
            uname = str(data.get("uname") or "B站用户")
            is_vip = bool(data.get("vipStatus") == 1 or data.get("is_vip"))
            self.title_bar.set_login_state(True, uname=uname, is_vip=is_vip)
            face = data.get("face") or ""
            if face:
                self.cover_loader.fetch(face, self._on_avatar_ready)
            if self.active_page_key() == "favorite":
                self.refresh_folders()
        else:
            self.title_bar.set_login_state(False)
            self.favorite_page.show_not_logged_in()

    def _on_avatar_ready(self, _url, pm):
        if not self._logged_in or _url != (self._user_info or {}).get("face"):
            return
        if pm is not None and not pm.isNull():
            self._avatar_pixmap = pm
            self.title_bar.set_avatar_pixmap(pm)

    def _on_cookie_verified(self, ok, msg):
        if ok:
            self._load_user_info_async()
        elif msg and msg != "无Cookie":
            self.show_notification(f"登录状态提示：{msg}", "warning")

    def open_login_dialog(self):
        if self._login_dlg is not None and not sip.isdeleted(self._login_dlg):
            self._login_dlg.show()
            self._login_dlg.raise_()
            self._login_dlg.activateWindow()
            return
        dlg = ModernLoginDialog(self.parser, parent=self)
        dlg.setAttribute(Qt.WA_DeleteOnClose, True)
        dlg.loginSucceeded.connect(self._on_login_succeeded)
        self._login_dlg = dlg

        def _clear_ref():
            if self._login_dlg is dlg:
                self._login_dlg = None

        dlg.finished.connect(_clear_ref)
        dlg.destroyed.connect(_clear_ref)
        dlg.exec_()

    def _on_login_succeeded(self):
        self.show_notification("账号登录成功", "success")
        self._load_user_info_async()

    def _show_account_menu(self, global_pos):
        menu = ModernMenu(self)
        menu.add_modern_action("查看账号信息", self.open_account_dialog, icon_name="user")
        menu.add_modern_action("切换账号", self.open_login_dialog, icon_name="refresh")
        menu.addSeparator()
        menu.add_modern_action("退出登录", self._confirm_logout, icon_name="logout", danger=True)
        menu.exec_(global_pos)

    def open_account_dialog(self):
        dlg = ModernAccountDialog(self._user_info, avatar_pixmap=self._avatar_pixmap, parent=self)
        dlg.logoutRequested.connect(self._perform_logout)
        dlg.switchAccountRequested.connect(self.open_login_dialog)
        try:
            dlg.exec_()
        finally:
            dlg.deleteLater()

    def _confirm_logout(self):
        if ask_confirm(self, "退出登录", "确定要退出当前 B站账号吗？", "退出后将清除本地会话信息。", confirm_text="退出登录", danger=True):
            self._perform_logout()

    def _perform_logout(self):
        try:
            if self.parser is not None:
                self.parser.logout()
        except Exception as exc:
            self.show_notification(f"退出登录时清理本地登录信息失败：{exc}", "error")
            return
        self._logged_in = False
        self._user_info = None
        self._avatar_pixmap = None
        self.title_bar.set_login_state(False)
        self.favorite_page.show_not_logged_in()
        self.show_notification("已退出当前账号", "info")

    def open_task_manager(self):
        if self._task_win is None:
            self._task_win = ModernTaskManagerWindow(
                task_manager=self.task_manager,
                parser=self.parser,
                download_manager=self.download_manager,
                config=self.config,
                parent=None,
            )
        self._task_win.refresh_tasks()
        self._task_win.show()
        self._task_win.raise_()
        self._task_win.activateWindow()

    def open_video_tool(self):
        if self._video_tool_win is None:
            self._video_tool_win = ModernVideoToolWindow(
                config=self.config,
                task_manager=self.task_manager,
                main_window=self,
                parent=None,
            )
        self._video_tool_win.show()
        self._video_tool_win.raise_()
        self._video_tool_win.activateWindow()

    def open_danmaku_tool(self):
        if self._danmaku_tool_win is None:
            self._danmaku_tool_win = ModernDanmakuToolWindow(
                config=self.config,
                task_manager=self.task_manager,
                main_window=self,
                parent=None,
            )
        self._danmaku_tool_win.show()
        self._danmaku_tool_win.raise_()
        self._danmaku_tool_win.activateWindow()

    def open_stream_player(self, url, title="直播流播放器", refresher=None):
        self._stream_player_dlg = ModernStreamPlayerDialog(stream_url=url, title=title, refresher=refresher, parent=self)
        self._stream_player_dlg.show()
        self._stream_player_dlg.raise_()

    def open_settings(self, target_page=0):
        ver = str(self._ver_info.get("version") or "")
        dlg = ModernSettingsDialog(self.config, version_str=ver, initial_category=target_page or 0, parent=self)
        self._settings_toast = ToastManager(dlg)
        dlg.settingsSaved.connect(self._on_settings_saved)
        dlg.uiModeSwitchRequested.connect(self._request_ui_switch)
        dlg.checkUpdateRequested.connect(self._manual_check_update)
        dlg.manageToolsRequested.connect(self.install_tools)
        dlg.verifyCookieRequested.connect(self._verify_cookie_interactive)
        dlg.showAboutCertRequested.connect(self._show_cert_dialog)
        try:
            dlg.exec_()
        finally:
            self._settings_toast = None
            dlg.deleteLater()

    def _sync_recording_tray(self):
        enabled = self.config and self.config.get_app_setting("show_recording_tray", True)
        if not enabled:
            if self._recording_tray is not None:
                self._recording_tray.cleanup()
                self._recording_tray.deleteLater()
                self._recording_tray = None
            return
        if self._recording_tray is None:
            self._recording_tray = ModernRecordingTray(parent=self, visible=True)
            self._recording_tray.stopRequested.connect(lambda _: self.live_page._stop_record())
        self._recording_tray.set_recording(self.live_page._record_thread if self.live_page.has_active_recording() else None)

    def _apply_download_preferences(self, saved):
        page = self.all_in_one_page
        for key, check in (("auto_download_cover", page.cover_check), ("auto_download_danmaku", page.danmaku_check)):
            if key in saved:
                check.setChecked(saved[key])
        for key, combo in (("default_quality", page.qn_combo),
                           ("default_quality", self.video_page.quality_combo),
                           ("audio_quality", self.video_page.audio_combo),
                           ("danmaku_output_format", self.danmaku_page.format_combo),
                           ("danmaku_output_format", page.danmaku_fmt_combo)):
            if key in saved and combo.count():
                combo.setCurrentIndex(max(0, combo.findData(saved[key])))

    def _on_settings_saved(self, saved):
        self._apply_download_preferences(saved)
        if "clipboard_auto_detect" in saved:
            self._set_clipboard_detection(saved["clipboard_auto_detect"])
        if "show_recording_tray" in saved:
            self._sync_recording_tray()
        if "gpu_acceleration" in saved and self._video_tool_win is not None and self._video_tool_win.gpu_switch.isEnabled():
            self._video_tool_win.gpu_switch.setChecked(saved["gpu_acceleration"])
        if "show_titlebar_fps" in saved:
            self.title_bar.set_show_fps(bool(saved["show_titlebar_fps"]))
        if "show_download_speed" in saved:
            self.title_bar.set_show_speed(bool(saved["show_download_speed"]))
        if "max_threads" in saved and self.download_manager is not None:
            try:
                self.download_manager.set_max_threads(int(saved["max_threads"]))
            except Exception:
                pass
        if saved.get("default_save_path"):
            self._sync_save_path(saved["default_save_path"])

    def _request_ui_switch(self, target_theme):
        if self.live_page.has_active_recording():
            show_info(self, "界面版本已保存", "正在录制直播，本次保持当前界面，重启软件后切换。")
            return
        if callable(self._switch_ui_callback):
            self._switching_ui = True
            QTimer.singleShot(60, lambda: self._switch_ui_callback(target_theme))
        else:
            show_info(self, "需要重启生效", "界面版本配置已保存，重新启动应用即可进入目标界面。")

    def open_help_dialog(self):
        dlg = ModernHelpDialog(parent=self)
        dlg.feedbackRequested.connect(self.open_feedback_dialog)
        try:
            dlg.exec_()
        finally:
            dlg.deleteLater()

    def show_debug_window(self, error_msg, code_context="", file_path=""):
        import html
        import logging
        import re as _re
        from PyQt5.QtWidgets import QPlainTextEdit, QLabel, QApplication
        from ..components.window_chrome import ModernDialogBase
        from ..components.buttons import ModernButton
        logger = logging.getLogger(__name__)
        try:
            detail = str(error_msg or "")
            if code_context:
                plain_code = _re.sub(r"<[^>]+>", "", str(code_context))
                detail += "\n\n相关代码上下文（" + str(file_path) + "）：\n" + html.unescape(plain_code)
            dlg = ModernDialogBase(title="运行异常详情", icon_name="warning", resizable=True, show_max=True, parent=self)
            lay = dlg.body_layout
            tip = QLabel("程序捕获到一个未预期的异常（已记录在日志中）。您可以复制以下信息反馈：", dlg)
            tip.setWordWrap(True)
            lay.addWidget(tip)
            edit = QPlainTextEdit(detail, dlg)
            edit.setReadOnly(True)
            edit.setMinimumHeight(dp(220))
            edit.setMinimumWidth(dp(520))
            lay.addWidget(edit, 1)
            foot = dlg.show_footer()
            copy_btn = ModernButton("复制全部信息", role="secondary", parent=dlg)
            copy_btn.clicked.connect(lambda: (QApplication.clipboard().setText(edit.toPlainText()), self.show_notification("已复制异常详情", "success")))
            close_btn = ModernButton("关闭", role="primary", parent=dlg)
            close_btn.clicked.connect(dlg.accept)
            foot.addStretch(1)
            foot.addWidget(copy_btn)
            foot.addWidget(close_btn)
            dlg.setMinimumSize(dp(580), dp(380))
            dlg.resize(dp(760), dp(520))
            dlg.exec_()
        except Exception as exc:
            try:
                logger.error("显示现代调试窗口失败：%s\n原始异常：\n%s", exc, error_msg, exc_info=True)
            except Exception:
                pass

    def open_feedback_dialog(self):
        cloud = None
        try:
            from cloud_service import CloudService
            cloud = CloudService()
        except Exception:
            pass
        dlg = ModernFeedbackDialog(cloud_service=cloud, parent=self)
        try:
            if dlg.exec_() == dlg.Accepted:
                self.show_notification("感谢反馈，您的建议已提交", "success")
        finally:
            dlg.deleteLater()

    def install_tools(self):
        dlg = ModernToolsDialog(parent=self)
        try:
            dlg.exec_()
        finally:
            dlg.deleteLater()

    def _show_cert_dialog(self):
        dlg = ModernCertDialog(parent=self)
        try:
            dlg.exec_()
        finally:
            dlg.deleteLater()

    def _verify_cookie_interactive(self):
        if self.parser is None or not getattr(self.parser, "cookies", None):
            self.show_notification("当前尚未登录账号", "warning")
            return

        def _worker():
            try:
                ok, msg = self.parser.verify_cookie()
                self.signal_emitter.show_notification.emit(
                    "当前登录会话有效" if ok else f"会话校验未通过：{msg}",
                    "success" if ok else "warning",
                )
            except Exception as e:
                self.signal_emitter.show_notification.emit(f"检测异常：{e}", "error")

        threading.Thread(target=_worker, daemon=True).start()

    def _manual_check_update(self):
        self._check_update(silent=False)

    def _check_update(self, silent):
        if not silent:
            self.show_notification("正在检查新版本...", "info")

        def _worker():
            try:
                from cloud_service import CloudService
                from app_config import IS_BETA_BUILD
                res = CloudService().check_update(channel="beta" if IS_BETA_BUILD else "stable")
                if isinstance(res, dict) and res.get("has_update"):
                    self.signal_emitter.update_available.emit(res)
                elif not silent:
                    if not res or res.get("error"):
                        self.signal_emitter.show_notification.emit("无法连接更新服务，请稍后重试", "warning")
                    else:
                        self.signal_emitter.show_notification.emit("当前已是最新版本", "success")
            except Exception as e:
                if not silent:
                    self.signal_emitter.show_notification.emit(f"检查更新失败：{e}", "warning")

        threading.Thread(target=_worker, daemon=True).start()

    def _open_update_link(self, info):
        url = QUrl(str(info.get("download_url") or ""))
        if url.scheme() != "https" or not url.host() or not QDesktopServices.openUrl(url):
            self.show_notification("无法打开更新下载地址", "warning")

    def _on_update_available(self, info):
        if self._switching_ui:
            return
        dlg = ModernUpdateDialog(info, current_ver=str(self._ver_info.get("version") or ""), parent=self)
        dlg.downloadRequested.connect(self._open_update_link)
        try:
            dlg.exec_()
        finally:
            dlg.deleteLater()

    def _on_announcements_ready(self, items):
        if items:
            first = items[0]
            dlg = ModernAnnouncementDialog(first.get("title", "系统公告"), first.get("content", ""), parent=self)
            try:
                dlg.exec_()
            finally:
                dlg.deleteLater()

    def show_notification(self, message, kind="info"):
        (self._settings_toast or self.toast).show(str(message or ""), kind=kind)

    def _on_stats_updated(self, fps, up_bps, down_bps):
        self.title_bar.update_stats(fps, up_bps, down_bps)
        self.sysinfo_page.update_live_stats(fps, up_bps, down_bps)

    def _set_clipboard_detection(self, enabled):
        if self._clipboard_enabled == bool(enabled):
            return
        self._clipboard_enabled = bool(enabled)
        signal = QApplication.clipboard().dataChanged
        if enabled:
            self._last_clip = QApplication.clipboard().text() or ""
            signal.connect(self._on_clipboard_changed)
        else:
            signal.disconnect(self._on_clipboard_changed)

    def _on_clipboard_changed(self):
        if not self._clipboard_enabled:
            return
        try:
            txt = QApplication.clipboard().text() or ""
        except Exception:
            return
        if txt == self._last_clip:
            return
        if self._link_selection.offer(txt):
            self._last_clip = txt
            return
        if self._parsing or not self.isActiveWindow():
            return
        self._last_clip = txt
        if not is_bilibili_url(txt):
            return
        link = extract_bilibili_link(txt)
        if link and link != self.parse_bar.url():
            self.parse_bar.set_url(link)
            self.show_notification("已自动识别剪贴板中的 B站链接", "info")

    def _init_system_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        ic = self.windowIcon()
        if ic.isNull():
            ic = svg_icon("play_circle", size=18, color=COLORS["brand"])
        self._sys_tray = QSystemTrayIcon(ic, self)
        self._sys_tray.setToolTip(self.windowTitle())
        menu = self._tray_menu = ModernMenu()
        menu.add_modern_action("显示主窗口", self._restore_from_tray, icon_name="maximize")
        menu.add_modern_action("任务管理", self.open_task_manager, icon_name="tasks")
        menu.add_modern_action("设置", self.open_settings, icon_name="settings")
        menu.addSeparator()
        menu.add_modern_action("完全退出", self.quit_directly, icon_name="logout", danger=True)
        self._sys_tray.setContextMenu(menu)
        self._sys_tray.activated.connect(lambda r: self._restore_from_tray() if r == QSystemTrayIcon.DoubleClick else None)
        self._sys_tray.show()

    def _restore_from_tray(self):
        if self.isMaximized():
            self.showMaximized()
        else:
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def toggle_maximize(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()
        self.title_bar.sync_max_icon(self.isMaximized())

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.ActivationChange and self.isActiveWindow() and getattr(self, "_clipboard_enabled", False):
            self._on_clipboard_changed()
        if event.type() == QEvent.WindowStateChange:
            self.title_bar.sync_max_icon(self.isMaximized())
            if self.isMinimized():
                self._stats_monitor.stop()
                self._bg_timer.stop()
            elif not self._switching_ui:
                self._stats_monitor.start()
                self._bg_timer.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._stats_monitor.stop()
        self._bg_timer.stop()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._switching_ui:
            self._stats_monitor.start()
            self._bg_timer.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = self.width() < dp(900)
        if compact != getattr(self, "_compact", None):
            self._compact = compact
            self.sidebar.set_compact(compact)
            self.parse_bar.set_compact(compact)
            self.video_page.set_compact(compact)
            self.all_in_one_page.set_compact(compact)
            self.action_bar.set_compact(compact)
            x, y = (dp(8), dp(6)) if compact else (dp(18), dp(14))
            self._inner_wrap.layout().setContentsMargins(x, y, x, y)
        self.toast._reposition()

    def custom_close(self):
        self.close()

    def quit_directly(self):
        self._force_quit = True
        self.close()

    def _apply_pending_update_on_exit(self):
        pass

    def cleanup_for_switch(self):
        self.parse_cancelled = True
        self._switching_ui = True
        self._set_clipboard_detection(False)
        self._link_selection.shutdown()
        self._batch_stop.set()
        if self._prewarm_timer is not None:
            self._prewarm_timer.stop()
        self._stats_monitor.stop()
        self._bg_timer.stop()
        if self._login_dlg is not None and not sip.isdeleted(self._login_dlg):
            try:
                self._login_dlg.close()
            except Exception:
                pass
            self._login_dlg = None
        for pg in (self.live_page, self.emoji_page, self.audio_page, self.subtitle_page):
            try:
                pg.cleanup()
            except Exception:
                pass
        for win in (self._task_win, self._video_tool_win, self._danmaku_tool_win, self._stream_player_dlg):
            if win is not None:
                try:
                    win.close()
                except Exception:
                    pass
        if self._recording_tray is not None:
            self._recording_tray.cleanup()
        if self._sys_tray is not None:
            self._sys_tray.hide()
        if self.download_manager is not None:
            for sig, slot in (
                (self.download_manager.global_progress_updated, self.update_download_progress),
                (self.download_manager.episode_progress_updated, self.update_episode_progress),
                (self.download_manager.episode_finished, self.finish_episode),
                (self.download_manager.task_status_changed, self._on_task_status),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:
                    pass

    def closeEvent(self, event):
        if self._switching_ui:
            self.cleanup_for_switch()
            event.accept()
            return
        if not getattr(self, "_force_quit", False):
            if self._sys_tray is not None and self.config and self.config.get_app_setting("minimize_to_tray", True):
                event.ignore()
                self.hide()
                return
            if self.live_page.has_active_recording():
                if not ask_confirm(self, "正在录制直播", "当前有正在进行的直播录制，确定退出吗？", "退出将立即停止录制并尝试保存已录制片段。", confirm_text="确认退出", danger=True):
                    event.ignore()
                    return
        self.cleanup_for_switch()
        self.window_closed.emit()
        event.accept()
