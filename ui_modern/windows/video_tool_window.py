# -*- coding: utf-8 -*-
import json
import os
import re
import subprocess
import sys
import threading
import uuid
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidgetItem,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..adapters.business import detect_gpu_encoders, open_path_in_explorer
from ..adapters.media_helpers import format_bytes, format_duration, resolve_media_tool
from ..animations import AnimatedPageStack, CollapsibleContainer, SmoothProgressBar
from ..components.buttons import ModernButton
from ..components.cards import Divider, ModernCard, SectionHeader, StatusPill
from ..components.combo import ModernComboBox
from ..components.inputs import ModernLineEdit, ModernSpinBox, ModernTextEdit, PathPicker
from ..components.menus import ModernMenu
from ..components.segmented import ModernSubTabs
from ..components.selection import ModernCheckBox, ModernSlider, ModernToggleSwitch
from ..components.states import ToastManager
from ..components.tables import FileDropZone, ModernListWidget
from ..components.window_chrome import ModernFramelessWindow
from ..dialogs.selection_dialogs import ModernHistoryPickerDialog
from ..theme import COLORS, dp, make_font


class ModernVideoToolWindow(ModernFramelessWindow):
    _logLine = pyqtSignal(str)
    _progUpdate = pyqtSignal(int, str)
    _probeDone = pyqtSignal(str, dict)
    _convDone = pyqtSignal(bool, str)

    def __init__(self, config=None, task_manager=None, main_window=None, parent=None):
        super().__init__(title="视频工具", icon_name="film", show_header=True, parent=parent)
        self.config = config
        self.task_manager = task_manager
        self._main_window = main_window
        self._files = []
        self._process = None
        self._stop_flag = False
        self._running = False
        self._toast = ToastManager(self)

        self._logLine.connect(self._append_log)
        self._progUpdate.connect(self._on_progress)
        self._probeDone.connect(self._on_probe_done)
        self._convDone.connect(self._on_conv_done)

        self.resize(dp(1060), dp(700))
        self.setMinimumSize(dp(820), dp(560))

        body = QWidget(self)
        root = QVBoxLayout(body)
        root.setContentsMargins(dp(16), dp(14), dp(16), dp(14))
        root.setSpacing(dp(12))

        splitter = QSplitter(Qt.Horizontal, body)
        splitter.setHandleWidth(dp(10))

        left_card = ModernCard(padding=14, spacing=10, parent=splitter)
        left_card.setMinimumWidth(dp(280))
        left_card.setMaximumWidth(dp(380))
        ll = left_card.content_layout()

        self.queue_pill = StatusPill("0 个文件", tone="neutral", parent=left_card)
        ll.addWidget(SectionHeader("待处理队列", "拖放视频或从下载历史导入", right_widget=self.queue_pill, parent=left_card))

        self.drop_zone = FileDropZone(
            title="拖放视频文件到此处",
            subtitle="支持 MP4 / MKV / FLV / MOV / AVI / WEBM / TS",
            accept_exts=(".mp4", ".mkv", ".flv", ".mov", ".avi", ".webm", ".ts", ".m4v", ".wmv", ".m4s"),
            parent=left_card,
        )
        self.drop_zone.filesDropped.connect(self._add_paths)
        self.drop_zone.clicked.connect(self._browse_files)
        ll.addWidget(self.drop_zone)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(dp(6))
        b_add = ModernButton("添加文件", role="secondary", icon_name="plus", compact=True, parent=left_card)
        b_add.clicked.connect(self._browse_files)
        b_hist = ModernButton("从历史选择", role="secondary", icon_name="history", compact=True, parent=left_card)
        b_hist.clicked.connect(self._pick_from_history)
        self.clear_btn = ModernButton("清空", role="text", compact=True, parent=left_card)
        self.clear_btn.setEnabled(False)
        self.clear_btn.clicked.connect(self._clear_files)
        btn_row.addWidget(b_add)
        btn_row.addWidget(b_hist)
        btn_row.addStretch(1)
        btn_row.addWidget(self.clear_btn)
        ll.addLayout(btn_row)

        self.file_list = ModernListWidget(parent=left_card)
        self.file_list.currentRowChanged.connect(self._on_file_selected)
        self.file_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.file_list.customContextMenuRequested.connect(self._on_file_menu)
        ll.addWidget(self.file_list, 1)

        info_sub = ModernCard(padding=10, spacing=4, subtle=True, parent=left_card)
        isl = info_sub.content_layout()
        ih = QLabel("媒体信息", info_sub)
        ih.setFont(make_font("small", weight=60))
        ih.setStyleSheet(f"color: {COLORS['text_secondary']};")
        isl.addWidget(ih)
        self.info_lbl = QLabel("选中队列中的视频以查看编码、分辨率与码率信息", info_sub)
        self.info_lbl.setFont(make_font("small"))
        self.info_lbl.setStyleSheet(f"color: {COLORS['text_muted']};")
        self.info_lbl.setWordWrap(True)
        isl.addWidget(self.info_lbl)
        ll.addWidget(info_sub)

        splitter.addWidget(left_card)

        right_card = ModernCard(padding=16, spacing=12, parent=splitter)
        rl = right_card.content_layout()

        self.param_tabs = ModernSubTabs(["基础", "视频", "音频", "高级"], parent=right_card)
        self.param_tabs.currentIndexChanged.connect(lambda i: self.param_stack.switch_to(i, animate=True))
        rl.addWidget(self.param_tabs)

        self.param_stack = AnimatedPageStack(
            right_card,
            duration=180,
            orientation="horizontal",
            slide_px=8,
            bg_color=COLORS["card_bg"],
        )
        self.param_stack.addWidget(self._build_basic_tab())
        self.param_stack.addWidget(self._build_video_tab())
        self.param_stack.addWidget(self._build_audio_tab())
        self.param_stack.addWidget(self._build_advanced_tab())
        rl.addWidget(self.param_stack, 1)

        rl.addWidget(Divider(parent=right_card))

        log_bar = QHBoxLayout()
        log_bar.setContentsMargins(0, 0, 0, 0)
        self.status_lbl = QLabel("就绪 — 请添加视频文件并配置输出参数", right_card)
        self.status_lbl.setFont(make_font("caption"))
        self.status_lbl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        log_bar.addWidget(self.status_lbl, 1)

        self.toggle_log_btn = ModernButton("展开转换日志", role="text", icon_name="terminal", compact=True, parent=right_card)
        self.toggle_log_btn.clicked.connect(self._toggle_log)
        log_bar.addWidget(self.toggle_log_btn)
        rl.addLayout(log_bar)

        self._log_wrap = CollapsibleContainer(expanded_height=124, parent=right_card)
        self.log_view = ModernTextEdit(placeholder="FFmpeg 转换日志将显示于此...", mono=True, parent=self._log_wrap)
        self.log_view.setReadOnly(True)
        self._log_wrap.content_layout().addWidget(self.log_view)
        rl.addWidget(self._log_wrap)

        self.progress = SmoothProgressBar(right_card)
        self.progress.setFixedHeight(dp(4))
        self.progress.setVisible(False)
        rl.addWidget(self.progress)

        act_row = QHBoxLayout()
        act_row.setSpacing(dp(10))
        self.open_out_btn = ModernButton("打开输出目录", role="secondary", icon_name="folder_open", parent=right_card)
        self.open_out_btn.clicked.connect(self._open_out_dir)
        act_row.addWidget(self.open_out_btn)
        act_row.addStretch(1)

        self.stop_btn = ModernButton("停止转换", role="danger", icon_name="stop", parent=right_card)
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop_conversion)
        act_row.addWidget(self.stop_btn)

        self.start_btn = ModernButton("开始转换", role="primary", icon_name="play", parent=right_card)
        self.start_btn.setEnabled(False)
        self.start_btn.clicked.connect(self._start_conversion)
        act_row.addWidget(self.start_btn)
        rl.addLayout(act_row)

        splitter.addWidget(right_card)
        splitter.setSizes([dp(320), dp(700)])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        root.addWidget(splitter, 1)
        self.root_layout().addWidget(body, 1)

        threading.Thread(target=self._probe_gpu, daemon=True).start()

    def _form_label(self, text, parent):
        lb = QLabel(text, parent)
        lb.setFont(make_font("caption"))
        lb.setStyleSheet(f"color: {COLORS['text_secondary']};")
        lb.setFixedWidth(dp(84))
        return lb

    def _build_basic_tab(self):
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(0, dp(8), 0, 0)
        g.setHorizontalSpacing(dp(12))
        g.setVerticalSpacing(dp(12))

        g.addWidget(self._form_label("输出格式", w), 0, 0)
        self.format_combo = ModernComboBox(parent=w)
        self.format_combo.setFixedWidth(dp(260))
        for lb, v in (("MP4 (通用)", "mp4"), ("MKV (多轨封装)", "mkv"), ("MOV", "mov"), ("WebM", "webm"), ("MP3 (仅音频)", "mp3"), ("FLAC (无损音频)", "flac")):
            self.format_combo.addItem(lb, v)
        g.addWidget(self.format_combo, 0, 1)

        g.addWidget(self._form_label("视频编码", w), 1, 0)
        self.vcodec_combo = ModernComboBox(parent=w)
        self.vcodec_combo.setFixedWidth(dp(260))
        for lb, v in (("直接复制流 (无损极速)", "copy"), ("H.264 / AVC (兼容性最佳)", "libx264"), ("H.265 / HEVC (体积更小)", "libx265"), ("VP9", "libvpx-vp9"), ("AV1", "libaom-av1")):
            self.vcodec_combo.addItem(lb, v)
        self.vcodec_combo.setCurrentIndex(1)
        g.addWidget(self.vcodec_combo, 1, 1)

        g.addWidget(self._form_label("音频编码", w), 2, 0)
        self.acodec_combo = ModernComboBox(parent=w)
        self.acodec_combo.setFixedWidth(dp(260))
        for lb, v in (("直接复制流", "copy"), ("AAC (推荐)", "aac"), ("MP3", "libmp3lame"), ("Opus", "libopus"), ("FLAC 无损", "flac")):
            self.acodec_combo.addItem(lb, v)
        self.acodec_combo.setCurrentIndex(1)
        g.addWidget(self.acodec_combo, 2, 1)

        g.addWidget(self._form_label("GPU 加速", w), 3, 0)
        gpu_row = QHBoxLayout()
        gpu_row.setSpacing(dp(10))
        use_gpu = self.config is None or self.config.get_app_setting("gpu_acceleration", True) is not False
        self.gpu_switch = ModernToggleSwitch(checked=use_gpu, parent=w)
        self.gpu_pill = StatusPill("探测中...", tone="neutral", parent=w)
        gpu_row.addWidget(self.gpu_switch)
        gpu_row.addWidget(self.gpu_pill)
        gpu_row.addStretch(1)
        g.addLayout(gpu_row, 3, 1, 1, 2)

        g.addWidget(self._form_label("输出目录", w), 4, 0)
        self.out_picker = PathPicker(placeholder="留空则输出到源文件同目录", parent=w)
        g.addWidget(self.out_picker, 4, 1, 1, 2)

        g.setColumnStretch(2, 1)
        g.setRowStretch(5, 1)
        return w

    def _build_video_tab(self):
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(0, dp(8), 0, 0)
        g.setHorizontalSpacing(dp(12))
        g.setVerticalSpacing(dp(12))

        g.addWidget(self._form_label("分辨率", w), 0, 0)
        self.res_combo = ModernComboBox(parent=w)
        self.res_combo.setFixedWidth(dp(260))
        for lb, v in (("保持原分辨率", ""), ("3840×2160 (4K)", "3840:2160"), ("2560×1440 (2K)", "2560:1440"), ("1920×1080 (1080P)", "1920:1080"), ("1280×720 (720P)", "1280:720"), ("854×480 (480P)", "854:480")):
            self.res_combo.addItem(lb, v)
        g.addWidget(self.res_combo, 0, 1)

        g.addWidget(self._form_label("帧率", w), 1, 0)
        self.fps_combo = ModernComboBox(parent=w)
        self.fps_combo.setFixedWidth(dp(260))
        for lb, v in (("保持原帧率", ""), ("60 fps", "60"), ("30 fps", "30"), ("24 fps", "24")):
            self.fps_combo.addItem(lb, v)
        g.addWidget(self.fps_combo, 1, 1)

        g.addWidget(self._form_label("码率模式", w), 2, 0)
        self.brmode_combo = ModernComboBox(parent=w)
        self.brmode_combo.setFixedWidth(dp(260))
        for lb, v in (("CRF 恒定质量 (推荐)", "crf"), ("ABR 目标码率", "abr")):
            self.brmode_combo.addItem(lb, v)
        g.addWidget(self.brmode_combo, 2, 1)

        g.addWidget(self._form_label("CRF 画质", w), 3, 0)
        crf_row = QHBoxLayout()
        self.crf_slider = ModernSlider(14, 32, parent=w)
        self.crf_slider.setValue(22)
        self.crf_slider.setFixedWidth(dp(260))
        self.crf_val = QLabel("22（推荐平衡）", w)
        self.crf_val.setFont(make_font("small"))
        self.crf_val.setStyleSheet(f"color: {COLORS['text_secondary']};")
        self.crf_slider.valueChanged.connect(lambda v: self.crf_val.setText(f"{v}（数值越小画质越高）"))
        crf_row.addWidget(self.crf_slider)
        crf_row.addWidget(self.crf_val)
        crf_row.addStretch(1)
        g.addLayout(crf_row, 3, 1, 1, 2)

        g.setColumnStretch(2, 1)
        g.setRowStretch(4, 1)
        return w

    def _build_audio_tab(self):
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(0, dp(8), 0, 0)
        g.setHorizontalSpacing(dp(12))
        g.setVerticalSpacing(dp(12))

        g.addWidget(self._form_label("采样率", w), 0, 0)
        self.sr_combo = ModernComboBox(parent=w)
        self.sr_combo.setFixedWidth(dp(260))
        for lb, v in (("保持原采样率", ""), ("48000 Hz", "48000"), ("44100 Hz", "44100"), ("32000 Hz", "32000")):
            self.sr_combo.addItem(lb, v)
        g.addWidget(self.sr_combo, 0, 1)

        g.addWidget(self._form_label("音频码率", w), 1, 0)
        self.abr_combo = ModernComboBox(parent=w)
        self.abr_combo.setFixedWidth(dp(260))
        for lb, v in (("自动", ""), ("320 kbps", "320k"), ("256 kbps", "256k"), ("192 kbps", "192k"), ("128 kbps", "128k")):
            self.abr_combo.addItem(lb, v)
        self.abr_combo.setCurrentIndex(3)
        g.addWidget(self.abr_combo, 1, 1)

        g.addWidget(self._form_label("声道数", w), 2, 0)
        self.ch_combo = ModernComboBox(parent=w)
        self.ch_combo.setFixedWidth(dp(260))
        for lb, v in (("保持原声道", ""), ("立体声 (2.0)", "2"), ("单声道 (1.0)", "1"), ("5.1 环绕", "6")):
            self.ch_combo.addItem(lb, v)
        g.addWidget(self.ch_combo, 2, 1)

        g.setColumnStretch(2, 1)
        g.setRowStretch(3, 1)
        return w

    def _build_advanced_tab(self):
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(0, dp(8), 0, 0)
        g.setHorizontalSpacing(dp(12))
        g.setVerticalSpacing(dp(12))

        g.addWidget(self._form_label("画面旋转", w), 0, 0)
        self.rotate_combo = ModernComboBox(parent=w)
        self.rotate_combo.setFixedWidth(dp(260))
        for lb, v in (("不旋转", ""), ("顺时针 90°", "transpose=1"), ("顺时针 180°", "transpose=1,transpose=1"), ("逆时针 90°", "transpose=2")):
            self.rotate_combo.addItem(lb, v)
        g.addWidget(self.rotate_combo, 0, 1)

        g.addWidget(self._form_label("编码预设", w), 1, 0)
        self.preset_combo = ModernComboBox(parent=w)
        self.preset_combo.setFixedWidth(dp(260))
        for lb, v in (("极速 (veryfast)", "veryfast"), ("较快 (fast)", "fast"), ("均衡 (medium)", "medium"), ("高质量 (slow)", "slow")):
            self.preset_combo.addItem(lb, v)
        self.preset_combo.setCurrentIndex(2)
        g.addWidget(self.preset_combo, 1, 1)

        g.addWidget(self._form_label("截取起止", w), 2, 0)
        trim_row = QHBoxLayout()
        trim_row.setSpacing(dp(8))
        self.trim_start = ModernLineEdit(placeholder="开始时间 如 00:00:10", parent=w)
        self.trim_start.setFixedWidth(dp(150))
        self.trim_end = ModernLineEdit(placeholder="结束时间 如 00:02:00", parent=w)
        self.trim_end.setFixedWidth(dp(150))
        trim_row.addWidget(self.trim_start)
        trim_row.addWidget(QLabel("至", w))
        trim_row.addWidget(self.trim_end)
        trim_row.addStretch(1)
        g.addLayout(trim_row, 2, 1, 1, 2)

        g.addWidget(self._form_label("外挂字幕", w), 3, 0)
        self.sub_picker = PathPicker(placeholder="可选：选择 .srt / .ass 字幕文件", mode="open_file", file_filter="字幕文件 (*.srt *.ass *.vtt);;所有文件 (*)", parent=w)
        g.addWidget(self.sub_picker, 3, 1, 1, 2)

        g.addWidget(self._form_label("覆盖选项", w), 4, 0)
        self.overwrite_check = ModernCheckBox("输出文件已存在时自动覆盖", checked=False, parent=w)
        g.addWidget(self.overwrite_check, 4, 1, 1, 2)

        g.setColumnStretch(2, 1)
        g.setRowStretch(5, 1)
        return w

    def _probe_gpu(self):
        info = detect_gpu_encoders()
        from ..adapters.signals import run_on_main_thread

        def _apply():
            self._gpu_info = info
            if info["available"]:
                self.gpu_pill.setText("硬件加速可用")
                self.gpu_pill.set_tone("success")
                self.gpu_pill.setToolTip(info["reason"])
                self.gpu_switch.setEnabled(True)
            else:
                self.gpu_pill.setText("仅 CPU 编码")
                self.gpu_pill.set_tone("neutral")
                self.gpu_pill.setToolTip(info["reason"])
                self.gpu_switch.setChecked(False)
                self.gpu_switch.setEnabled(False)

        run_on_main_thread(_apply)

    def _toggle_log(self):
        want = not self._log_wrap.is_expanded()
        self._log_wrap.set_expanded(want, animate=True)
        self.toggle_log_btn.setText("收起转换日志" if want else "展开转换日志")

    def _append_log(self, line):
        self.log_view.appendPlainText(line)

    def _browse_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择视频或音频文件", "", "媒体文件 (*.mp4 *.mkv *.flv *.mov *.avi *.webm *.ts *.m4s *.m4a *.mp3);;所有文件 (*)"
        )
        if paths:
            self._add_paths(paths)

    def _pick_from_history(self):
        try:
            from download_history import DownloadHistory
            records = DownloadHistory().get_all_records()
        except Exception:
            records = []
        dlg = ModernHistoryPickerDialog(records, parent=self)
        if dlg.exec_() == dlg.Accepted:
            self._add_paths(dlg.selected_paths())

    def _add_paths(self, paths):
        existing = {f["path"] for f in self._files}
        added = 0
        for p in paths:
            p = os.path.abspath(p)
            if not os.path.isfile(p) or p in existing:
                continue
            existing.add(p)
            entry = {"path": p, "name": os.path.basename(p), "size": os.path.getsize(p), "probe": None}
            self._files.append(entry)
            it = QListWidgetItem(f"{entry['name']}  ({format_bytes(entry['size'])})")
            it.setToolTip(p)
            self.file_list.addItem(it)
            added += 1
            threading.Thread(target=self._probe_media, args=(p,), daemon=True).start()
        self._sync_queue_controls()
        if added and self.file_list.currentRow() < 0:
            self.file_list.setCurrentRow(0)

    def _sync_queue_controls(self):
        has_files = bool(self._files)
        self.queue_pill.setText(f"{len(self._files)} 个文件")
        self.queue_pill.set_tone("brand" if has_files else "neutral")
        self.clear_btn.setEnabled(has_files and not self._running)
        self.start_btn.setEnabled(has_files and not self._running)

    def _probe_media(self, path):
        ffprobe = resolve_media_tool("ffprobe")
        if not ffprobe:
            return
        try:
            out = subprocess.check_output(
                [ffprobe, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", path],
                timeout=8,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0,
            ).decode("utf-8", errors="ignore")
            data = json.loads(out)
            self._probeDone.emit(path, data)
        except Exception:
            pass

    def _on_probe_done(self, path, data):
        for i, f in enumerate(self._files):
            if f["path"] == path:
                f["probe"] = data
                if i == self.file_list.currentRow():
                    self._show_probe_info(f)
                break

    def _on_file_selected(self, row):
        if 0 <= row < len(self._files):
            self._show_probe_info(self._files[row])

    def _show_probe_info(self, entry):
        pr = entry.get("probe")
        if not pr:
            self.info_lbl.setText(f"文件：{entry['name']}\n大小：{format_bytes(entry['size'])}\n正在探测编码信息...")
            return
        fmt = pr.get("format") or {}
        dur = format_duration(float(fmt.get("duration") or 0))
        vinfo, ainfo = "无", "无"
        for st in pr.get("streams") or []:
            if st.get("codec_type") == "video" and vinfo == "无":
                vinfo = f"{st.get('codec_name', '?').upper()} · {st.get('width', '?')}×{st.get('height', '?')}"
            elif st.get("codec_type") == "audio" and ainfo == "无":
                ainfo = f"{st.get('codec_name', '?').upper()} · {st.get('sample_rate', '?')}Hz"
        self.info_lbl.setText(f"时长：{dur}   大小：{format_bytes(entry['size'])}\n视频：{vinfo}\n音频：{ainfo}")

    def _on_file_menu(self, pos):
        row = self.file_list.row(self.file_list.itemAt(pos))
        if row < 0:
            return
        menu = ModernMenu(self)
        menu.add_modern_action("打开源文件位置", lambda: open_path_in_explorer(self._files[row]["path"], select_file=True), icon_name="folder_open")
        menu.add_modern_action("移出队列", lambda: self._remove_row(row), icon_name="trash", danger=True)
        menu.exec_(self.file_list.mapToGlobal(pos))

    def _remove_row(self, row):
        if 0 <= row < len(self._files):
            self._files.pop(row)
            self.file_list.takeItem(row)
            self._sync_queue_controls()
            if not self._files:
                self.info_lbl.setText("选中队列中的视频以查看编码、分辨率与码率信息")

    def _clear_files(self):
        self._files.clear()
        self.file_list.clear()
        self._sync_queue_controls()
        self.info_lbl.setText("选中队列中的视频以查看编码、分辨率与码率信息")

    def _open_out_dir(self):
        d = self.out_picker.text()
        if not d and self._files:
            d = os.path.dirname(self._files[0]["path"])
        if d and os.path.isdir(d):
            open_path_in_explorer(d)
        else:
            self._toast.show("请先添加文件或选择输出目录", "warning")

    def _build_cmd(self, ffmpeg, entry, out_path, allow_gpu=True):
        cmd = [ffmpeg, "-y" if self.overwrite_check.isChecked() else "-n"]
        t_start = self.trim_start.text().strip()
        t_end = self.trim_end.text().strip()
        if t_start:
            cmd += ["-ss", t_start]
        if t_end:
            cmd += ["-to", t_end]
        cmd += ["-i", entry["path"]]

        ext = self.format_combo.currentData() or "mp4"
        if ext in ("mp3", "flac"):
            cmd += ["-vn"]
        else:
            vc = self.vcodec_combo.currentData() or "libx264"
            if allow_gpu and self.gpu_switch.isChecked() and getattr(self, "_gpu_info", {}).get("available") and vc in ("libx264", "libx265"):
                encs = self._gpu_info["encoders"]
                if vc == "libx264":
                    for cand in ("h264_nvenc", "h264_qsv", "h264_amf"):
                        if cand in encs:
                            vc = cand
                            break
                elif vc == "libx265":
                    for cand in ("hevc_nvenc", "hevc_qsv", "hevc_amf"):
                        if cand in encs:
                            vc = cand
                            break
            cmd += ["-c:v", vc]
            if vc != "copy":
                vfs = []
                res = self.res_combo.currentData()
                if res:
                    vfs.append(f"scale={res}")
                rot = self.rotate_combo.currentData()
                if rot:
                    vfs.append(rot)
                if vfs:
                    cmd += ["-vf", ",".join(vfs)]
                fps = self.fps_combo.currentData()
                if fps:
                    cmd += ["-r", fps]
                if vc in ("libx264", "libx265"):
                    cmd += ["-crf", str(self.crf_slider.value()), "-preset", self.preset_combo.currentData() or "medium"]

        ac = self.acodec_combo.currentData() or "aac"
        if ext == "mp3":
            ac = "libmp3lame"
        elif ext == "flac":
            ac = "flac"
        cmd += ["-c:a", ac]
        if ac != "copy":
            sr = self.sr_combo.currentData()
            if sr:
                cmd += ["-ar", sr]
            abr = self.abr_combo.currentData()
            if abr and ac != "flac":
                cmd += ["-b:a", abr]
            ch = self.ch_combo.currentData()
            if ch:
                cmd += ["-ac", ch]
        cmd.append(out_path)
        return cmd

    def _start_conversion(self):
        if not self._files:
            self._toast.show("请先添加需要转换的视频文件", "warning")
            return
        ffmpeg = resolve_media_tool("ffmpeg")
        if not ffmpeg:
            self._toast.show("未检测到 FFmpeg，请先在「设置 → 工具与环境」安装", "error")
            return
        self._stop_flag = False
        self._running = True
        self._sync_queue_controls()
        self.stop_btn.setEnabled(True)
        self.progress.setVisible(True)
        self.progress.setValue(0)
        files = list(self._files)
        out_dir_custom = self.out_picker.text()
        ext = self.format_combo.currentData() or "mp4"

        # Read all Qt controls on the GUI thread before starting work.
        overwrite = self.overwrite_check.isChecked()
        jobs = []
        for entry in files:
            base = out_dir_custom if os.path.isdir(out_dir_custom) else os.path.dirname(entry["path"])
            stem = os.path.splitext(entry["name"])[0]
            output = os.path.join(base, f"{stem}_converted.{ext}")
            src_abs = os.path.normcase(os.path.abspath(entry["path"]))
            suffix_idx = 2
            while os.path.normcase(os.path.abspath(output)) == src_abs:
                output = os.path.join(base, f"{stem}_converted_{suffix_idx}.{ext}")
                suffix_idx += 1
            partial = os.path.join(base, f".bili_{uuid.uuid4().hex}.{ext}")
            primary = self._build_cmd(ffmpeg, entry, partial)
            software = self._build_cmd(ffmpeg, entry, partial, allow_gpu=False)
            jobs.append((entry, output, primary, software))

        def _worker():
            ok_cnt = 0
            fail_cnt = 0
            for idx, (entry, out_path, cmd, fallback) in enumerate(jobs):
                if self._stop_flag:
                    break
                if not overwrite and os.path.exists(out_path):
                    self._logLine.emit(f"[跳过] 文件已存在：{out_path}")
                    fail_cnt += 1
                    continue
                self._logLine.emit(f"[{idx + 1}/{len(files)}] 开始转换：{entry['name']} -> {os.path.basename(out_path)}")
                self._progUpdate.emit(int(idx * 100 / max(1, len(files))), f"正在转换 ({idx + 1}/{len(files)})：{entry['name']}")
                dur = 0.0
                try:
                    dur = float(((entry.get("probe") or {}).get("format") or {}).get("duration") or 0)
                except Exception:
                    dur = 0.0
                try:
                    commands = [cmd] if cmd == fallback else [cmd, fallback]
                    for attempt, args in enumerate(commands):
                        if attempt:
                            self._logLine.emit("[重试] 硬件编码失败，使用 CPU 编码")
                            if os.path.exists(cmd[-1]):
                                os.remove(cmd[-1])
                        proc = subprocess.Popen(
                            args,
                            stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT,
                            universal_newlines=True,
                            encoding="utf-8",
                            errors="replace",
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0,
                        )
                        self._process = proc
                        for line in proc.stdout:
                            if self._stop_flag:
                                proc.terminate()
                                break
                            if "time=" in line and dur > 0:
                                m = re.search(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)", line)
                                if m:
                                    cur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
                                    pct = min(99, int((idx + min(1.0, cur / dur)) * 100 / len(files)))
                                    self._progUpdate.emit(pct, f"正在转换 ({idx + 1}/{len(files)})：{entry['name']} ({min(100, int(cur * 100 / dur))}%)")
                        rc = proc.wait()
                        self._process = None
                        if rc == 0 or self._stop_flag:
                            break
                    if rc == 0 and not self._stop_flag and os.path.getsize(cmd[-1]) > 0:
                        if not overwrite and os.path.exists(out_path):
                            raise FileExistsError(out_path)
                        os.replace(cmd[-1], out_path)
                        ok_cnt += 1
                        self._logLine.emit(f"[完成] {os.path.basename(out_path)}")
                    else:
                        fail_cnt += 1
                        self._logLine.emit(f"[失败] {entry['name']} (退出码 {rc})")
                except Exception as e:
                    fail_cnt += 1
                    self._logLine.emit(f"[异常] {entry['name']}：{e}")
                finally:
                    self._process = None
                    if os.path.isfile(cmd[-1]):
                        try:
                            os.remove(cmd[-1])
                        except OSError as exc:
                            self._logLine.emit(f"清理临时文件失败：{exc}")
            self._convDone.emit(fail_cnt == 0 and not self._stop_flag, f"转换结束：成功 {ok_cnt} 个，失败 {fail_cnt} 个")

        threading.Thread(target=_worker, daemon=True).start()

    def _stop_conversion(self):
        self._stop_flag = True
        if self._process is not None:
            try:
                self._process.terminate()
            except Exception:
                pass
        self._toast.show("正在停止转换...", "warning")

    def _on_progress(self, pct, msg):
        self.progress.setValueSmooth(pct)
        self.status_lbl.setText(msg)

    def _on_conv_done(self, ok, msg):
        self._running = False
        self._sync_queue_controls()
        self.stop_btn.setEnabled(False)
        self.progress.setValueSmooth(100 if ok else 0)
        if not ok:
            self.progress.setVisible(False)
        self.status_lbl.setText(msg)
        self._toast.show(msg, "success" if ok else "warning")

    def closeEvent(self, event):
        self._stop_flag = True
        if self._process is not None:
            try:
                self._process.terminate()
            except Exception:
                pass
        super().closeEvent(event)
