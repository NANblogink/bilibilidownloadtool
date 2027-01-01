# -*- coding: utf-8 -*-
import os
import threading
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidgetItem,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ..adapters.business import open_path_in_explorer
from ..animations import CollapsibleContainer
from ..components.buttons import ModernButton
from ..components.cards import Divider, ModernCard, SectionHeader, StatusPill
from ..components.combo import ModernComboBox
from ..components.inputs import ModernTextEdit, PathPicker
from ..components.selection import ModernCheckBox, ModernRadioButton
from ..components.states import ToastManager
from ..components.tables import FileDropZone, ModernListWidget
from ..components.window_chrome import ModernFramelessWindow
from ..theme import COLORS, dp, make_font


try:
    from core.danmaku_tool import DANMAKU_FORMATS, PLAYER_PRESETS, load_danmaku_file
except Exception:
    try:
        from danmaku_tool import DANMAKU_FORMATS, PLAYER_PRESETS, load_danmaku_file
    except Exception:
        PLAYER_PRESETS = [("通用播放器", "XML", "标准 B站 XML 格式"), ("PotPlayer / MPV", "ASS", "支持彩色与滚动字幕")]
        DANMAKU_FORMATS = ["XML", "ASS", "SRT", "JSON"]

        def load_danmaku_file(path):
            raise RuntimeError("弹幕解析模块未就绪")


class ModernDanmakuToolWindow(ModernFramelessWindow):
    _logLine = pyqtSignal(str)
    _done = pyqtSignal(int, int, str)

    def __init__(self, config=None, task_manager=None, main_window=None, parent=None):
        super().__init__(title="弹幕工具", icon_name="sliders", show_header=True, parent=parent)
        self.config = config
        self.task_manager = task_manager
        self._main_window = main_window
        self._files = []
        self._toast = ToastManager(self)

        self._logLine.connect(self.log_view_append)
        self._done.connect(self._on_done)

        self.resize(dp(920), dp(580))
        self.setMinimumSize(dp(740), dp(480))

        body = QWidget(self)
        root = QVBoxLayout(body)
        root.setContentsMargins(dp(16), dp(14), dp(16), dp(14))
        root.setSpacing(dp(12))

        splitter = QSplitter(Qt.Horizontal, body)
        splitter.setHandleWidth(dp(10))

        left_card = ModernCard(padding=14, spacing=10, parent=splitter)
        left_card.setMinimumWidth(dp(270))
        left_card.setMaximumWidth(dp(370))
        ll = left_card.content_layout()

        self.file_pill = StatusPill("0 个文件", tone="neutral", parent=left_card)
        ll.addWidget(SectionHeader("弹幕文件队列", "批量转换本地弹幕格式", right_widget=self.file_pill, parent=left_card))

        self.drop_zone = FileDropZone(
            title="拖放弹幕文件到此处",
            subtitle="XML · ASS · SRT · JSON",
            accept_exts=(".xml", ".ass", ".srt", ".json"),
            parent=left_card,
        )
        self.drop_zone.filesDropped.connect(self._add_paths)
        self.drop_zone.clicked.connect(self._browse_files)
        ll.addWidget(self.drop_zone)

        brow = QHBoxLayout()
        brow.setSpacing(dp(8))
        b_add = ModernButton("添加文件", role="secondary", icon_name="plus", compact=True, parent=left_card)
        b_add.clicked.connect(self._browse_files)
        self.clear_btn = ModernButton("清空列表", role="text", compact=True, parent=left_card)
        self.clear_btn.setEnabled(False)
        self.clear_btn.clicked.connect(self._clear_files)
        brow.addWidget(b_add)
        brow.addStretch(1)
        brow.addWidget(self.clear_btn)
        ll.addLayout(brow)

        self.file_list = ModernListWidget(parent=left_card)
        ll.addWidget(self.file_list, 1)
        splitter.addWidget(left_card)

        right_card = ModernCard(padding=16, spacing=12, parent=splitter)
        rl = right_card.content_layout()
        rl.addWidget(SectionHeader("转换配置", "选择目标播放器自动推荐最佳弹幕格式", parent=right_card))

        g = QGridLayout()
        g.setHorizontalSpacing(dp(12))
        g.setVerticalSpacing(dp(12))

        def _fl(t):
            lb = QLabel(t, right_card)
            lb.setFont(make_font("caption"))
            lb.setStyleSheet(f"color: {COLORS['text_secondary']};")
            lb.setFixedWidth(dp(82))
            return lb

        g.addWidget(_fl("目标播放器"), 0, 0)
        self.player_combo = ModernComboBox(parent=right_card)
        self.player_combo.setFixedWidth(dp(260))
        for item in PLAYER_PRESETS:
            name, rec_fmt, tip = item[0], item[1], item[2]
            self.player_combo.addItem(name, (rec_fmt, tip))
        self.player_combo.currentIndexChanged.connect(self._on_player_changed)
        g.addWidget(self.player_combo, 0, 1)

        g.addWidget(_fl("输出格式"), 1, 0)
        self.format_combo = ModernComboBox(parent=right_card)
        self.format_combo.setFixedWidth(dp(260))
        for fmt in DANMAKU_FORMATS:
            self.format_combo.addItem(fmt, fmt)
        g.addWidget(self.format_combo, 1, 1)
        g.setColumnStretch(2, 1)
        rl.addLayout(g)

        self.tip_card = ModernCard(padding=10, spacing=2, subtle=True, parent=right_card)
        self.tip_lbl = QLabel("", self.tip_card)
        self.tip_lbl.setFont(make_font("small"))
        self.tip_lbl.setStyleSheet(f"color: {COLORS['brand']};")
        self.tip_lbl.setWordWrap(True)
        self.tip_card.content_layout().addWidget(self.tip_lbl)
        rl.addWidget(self.tip_card)

        rl.addWidget(Divider(parent=right_card))

        rl.addWidget(SectionHeader("输出位置", parent=right_card))
        self.out_group = QButtonGroup(self)
        self.radio_same = ModernRadioButton("保存到源文件同目录", checked=True, parent=right_card)
        self.radio_custom = ModernRadioButton("保存到指定目录", checked=False, parent=right_card)
        self.out_group.addButton(self.radio_same, 0)
        self.out_group.addButton(self.radio_custom, 1)
        rl.addWidget(self.radio_same)

        custom_row = QHBoxLayout()
        custom_row.setSpacing(dp(10))
        custom_row.addWidget(self.radio_custom)
        self.out_picker = PathPicker(placeholder="选择目标输出目录...", parent=right_card)
        self.out_picker.setEnabled(False)
        custom_row.addWidget(self.out_picker, 1)
        self.radio_custom.toggled.connect(self.out_picker.setEnabled)
        rl.addLayout(custom_row)

        ov_col = QVBoxLayout()
        ov_col.setContentsMargins(0, dp(2), 0, 0)
        ov_col.setSpacing(dp(3))
        self.overwrite_check = ModernCheckBox("覆盖同名文件", checked=False, parent=right_card)
        ov_col.addWidget(self.overwrite_check)
        ov_hint = QLabel("未勾选时自动重命名保存；勾选后将直接替换输出目录中的同名弹幕文件", right_card)
        ov_hint.setFont(make_font("small"))
        ov_hint.setStyleSheet(f"color: {COLORS['warning']}; padding-left: {dp(24)}px;")
        ov_hint.setWordWrap(True)
        ov_col.addWidget(ov_hint)
        rl.addLayout(ov_col)

        rl.addWidget(Divider(parent=right_card))

        lbar = QHBoxLayout()
        self.status_lbl = QLabel("就绪 — 请先添加待转换的弹幕文件", right_card)
        self.status_lbl.setFont(make_font("caption"))
        self.status_lbl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        lbar.addWidget(self.status_lbl, 1)
        self.toggle_log_btn = ModernButton("展开日志", role="text", icon_name="terminal", compact=True, parent=right_card)
        self.toggle_log_btn.clicked.connect(self._toggle_log)
        lbar.addWidget(self.toggle_log_btn)
        rl.addLayout(lbar)

        self._log_wrap = CollapsibleContainer(expanded_height=116, parent=right_card)
        self.log_view = ModernTextEdit(placeholder="转换记录...", mono=True, parent=self._log_wrap)
        self.log_view.setReadOnly(True)
        self._log_wrap.content_layout().addWidget(self.log_view)
        rl.addWidget(self._log_wrap)

        rl.addStretch(1)

        arow = QHBoxLayout()
        arow.setSpacing(dp(10))
        self.open_dir_btn = ModernButton("打开输出目录", role="secondary", icon_name="folder_open", parent=right_card)
        self.open_dir_btn.clicked.connect(self._open_out_dir)
        arow.addWidget(self.open_dir_btn)
        arow.addStretch(1)
        self.start_btn = ModernButton("开始转换", role="primary", icon_name="play", parent=right_card)
        self.start_btn.setEnabled(False)
        self.start_btn.clicked.connect(self._start_convert)
        arow.addWidget(self.start_btn)
        rl.addLayout(arow)

        splitter.addWidget(right_card)
        splitter.setSizes([dp(300), dp(580)])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        root.addWidget(splitter, 1)
        self.root_layout().addWidget(body, 1)

        self._on_player_changed(0)

    def _toggle_log(self):
        want = not self._log_wrap.is_expanded()
        self._log_wrap.set_expanded(want, animate=True)
        self.toggle_log_btn.setText("收起日志" if want else "展开日志")

    def log_view_append(self, text):
        self.log_view.appendPlainText(text)

    def _on_player_changed(self, idx):
        data = self.player_combo.itemData(idx)
        if not data:
            return
        rec_fmt, tip = data
        i = self.format_combo.findData(rec_fmt)
        if i >= 0:
            self.format_combo.setCurrentIndex(i)
        self.tip_lbl.setText(f"推荐格式：{rec_fmt}  ·  {tip}")

    def _browse_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "选择弹幕文件", "", "弹幕文件 (*.xml *.ass *.srt *.json);;所有文件 (*)")
        if paths:
            self._add_paths(paths)

    def _add_paths(self, paths):
        allowed = (".xml", ".ass", ".srt", ".json")
        added = 0
        for p in paths:
            p = os.path.abspath(p)
            if os.path.isfile(p) and os.path.splitext(p)[1].lower() in allowed and p not in self._files:
                self._files.append(p)
                it = QListWidgetItem(os.path.basename(p))
                it.setToolTip(p)
                self.file_list.addItem(it)
                added += 1
        self._sync_queue_controls()
        if added:
            self.status_lbl.setText(f"已添加 {added} 个文件，当前共 {len(self._files)} 个")

    def _sync_queue_controls(self):
        has_files = bool(self._files)
        self.file_pill.setText(f"{len(self._files)} 个文件")
        self.file_pill.set_tone("brand" if has_files else "neutral")
        self.clear_btn.setEnabled(has_files)
        if not self.start_btn.is_loading():
            self.start_btn.setEnabled(has_files)

    def _clear_files(self):
        self._files.clear()
        self.file_list.clear()
        self._sync_queue_controls()
        self.status_lbl.setText("就绪 — 请先添加待转换的弹幕文件")

    def _open_out_dir(self):
        d = self.out_picker.text() if self.radio_custom.isChecked() else (os.path.dirname(self._files[0]) if self._files else "")
        if d and os.path.isdir(d):
            open_path_in_explorer(d)
        else:
            self._toast.show("输出目录尚不可用", "warning")

    def _get_parser(self):
        if self._main_window is not None and getattr(self._main_window, "parser", None) is not None:
            return self._main_window.parser
        from bilibili_parser import BilibiliParser
        return BilibiliParser(self.config)

    def _start_convert(self):
        if not self._files:
            self._toast.show("请先添加要转换的弹幕文件", "warning")
            return
        out_dir = None
        if self.radio_custom.isChecked():
            out_dir = self.out_picker.text()
            if not out_dir or not os.path.isdir(out_dir):
                self._toast.show("请先选择有效的指定输出目录", "warning")
                return
        fmt = self.format_combo.currentData() or "XML"
        overwrite = self.overwrite_check.isChecked()
        files = list(self._files)
        self.start_btn.set_loading(True, "转换中...")
        if not self._log_wrap.is_expanded():
            self._toggle_log()

        def _worker():
            ok = fail = 0
            parser = self._get_parser()
            for path in files:
                try:
                    items, _src = load_danmaku_file(path)
                    content = parser.convert_danmaku_format(items, fmt)
                    if not content:
                        raise ValueError("转换无输出内容")
                    base_dir = out_dir or os.path.dirname(path)
                    stem = os.path.splitext(os.path.basename(path))[0]
                    ext = "." + fmt.lower()
                    target = os.path.join(base_dir, stem + ext)
                    if os.path.abspath(target) == os.path.abspath(path):
                        target = os.path.join(base_dir, stem + "_转换" + ext)
                    if os.path.exists(target) and not overwrite:
                        i = 1
                        while os.path.exists(os.path.join(base_dir, f"{stem}_{i}{ext}")):
                            i += 1
                        target = os.path.join(base_dir, f"{stem}_{i}{ext}")
                    with open(target, "w", encoding="utf-8", newline="\n") as f:
                        f.write(content)
                    ok += 1
                    self._logLine.emit(f"[成功] {os.path.basename(path)} → {os.path.basename(target)}")
                except Exception as e:
                    fail += 1
                    self._logLine.emit(f"[失败] {os.path.basename(path)}：{e}")
            self._done.emit(ok, fail, fmt)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_done(self, ok, fail, fmt):
        self.start_btn.set_loading(False, restore_enabled=bool(self._files))
        self._sync_queue_controls()
        msg = f"转换完成：成功 {ok} 个，失败 {fail} 个（目标格式 {fmt}）"
        self.status_lbl.setText(msg)
        self._toast.show(msg, "success" if fail == 0 else "warning")
