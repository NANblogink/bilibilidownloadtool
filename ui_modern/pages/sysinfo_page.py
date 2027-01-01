# -*- coding: utf-8 -*-
import threading
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..adapters.business import collect_system_info
from ..adapters.media_helpers import format_speed
from ..components.buttons import ModernButton
from ..components.cards import Divider, ModernCard, SectionHeader, StatusPill
from ..icons import svg_pixmap
from ..theme import COLORS, dp, make_font


class _InfoTile(QWidget):
    def __init__(self, icon_name, label, value="检测中...", detail="", parent=None):
        super().__init__(parent)
        self.setMinimumHeight(dp(56))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(dp(4), dp(8), dp(4), dp(8))
        lay.setSpacing(dp(12))
        lay.setAlignment(Qt.AlignVCenter)

        ic_wrap = QLabel(self)
        ic_wrap.setFixedSize(dp(34), dp(34))
        ic_wrap.setAlignment(Qt.AlignCenter)
        ic_wrap.setStyleSheet(
            f"background-color: {COLORS['brand_tint']}; border-radius: {dp(8)}px;"
        )
        ic_wrap.setPixmap(svg_pixmap(icon_name, size=17, color=COLORS["brand"]))
        lay.addWidget(ic_wrap, 0, Qt.AlignVCenter)

        mid = QVBoxLayout()
        mid.setContentsMargins(0, 0, 0, 0)
        mid.setSpacing(dp(2))

        lbl = QLabel(label, self)
        lbl.setFont(make_font("small"))
        lbl.setFixedHeight(dp(17))
        lbl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        mid.addWidget(lbl)

        self.val_lbl = QLabel(value, self)
        self.val_lbl.setFont(make_font("button", px=13.5))
        self.val_lbl.setMinimumHeight(dp(20))
        self.val_lbl.setStyleSheet(f"color: {COLORS['text_primary']};")
        self.val_lbl.setWordWrap(True)
        self.val_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        mid.addWidget(self.val_lbl)

        lay.addLayout(mid, 1)

        self.detail_lbl = QLabel(detail, self)
        self.detail_lbl.setFont(make_font("small"))
        self.detail_lbl.setStyleSheet(f"color: {COLORS['text_muted']};")
        self.detail_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lay.addWidget(self.detail_lbl, 0, Qt.AlignRight | Qt.AlignVCenter)

    def set_value(self, value, detail=""):
        self.val_lbl.setText(str(value or "-"))
        self.detail_lbl.setText(str(detail or ""))


class SysInfoPage(QWidget):
    _infoReady = pyqtSignal(dict)
    _infoFailed = pyqtSignal(str)
    installHevcRequested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._hevc_ok = None
        self._cols = 2
        self._infoReady.connect(self._apply_info)
        self._infoFailed.connect(self._on_fail)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        host = QWidget()
        h_lay = QVBoxLayout(host)
        h_lay.setContentsMargins(0, 0, dp(4), dp(8))
        h_lay.setSpacing(dp(14))

        top_actions = QWidget(host)
        tal = QHBoxLayout(top_actions)
        tal.setContentsMargins(0, 0, 0, 0)
        tal.setSpacing(dp(8))
        self.status_pill = StatusPill("运行正常", tone="success", parent=top_actions)
        tal.addWidget(self.status_pill)
        self.refresh_btn = ModernButton("刷新检测", role="secondary", icon_name="refresh", compact=True, parent=top_actions)
        self.refresh_btn.clicked.connect(self.refresh)
        tal.addWidget(self.refresh_btn)

        h_lay.addWidget(SectionHeader("系统与环境信息", "查看本机硬件配置、依赖组件与实时运行指标", right_widget=top_actions, parent=host))

        self._grid = QGridLayout()
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(dp(14))
        self._grid.setVerticalSpacing(dp(14))

        self._hw_card = ModernCard(padding=16, spacing=0, parent=host)
        hl = self._hw_card.content_layout()
        self._hw_header = SectionHeader("系统与硬件", parent=self._hw_card)
        self._hw_header.setFixedHeight(dp(28))
        hl.addWidget(self._hw_header)
        hl.addSpacing(dp(8))
        self.tile_os = _InfoTile("monitor", "操作系统", parent=self._hw_card)
        self.tile_cpu = _InfoTile("cpu", "处理器", parent=self._hw_card)
        self.tile_mem = _InfoTile("hard_drive", "系统内存", parent=self._hw_card)
        self.tile_gpu = _InfoTile("layers", "显卡", parent=self._hw_card)
        self.tile_dev = _InfoTile("terminal", "设备名称", parent=self._hw_card)
        for i, t in enumerate((self.tile_os, self.tile_cpu, self.tile_mem, self.tile_gpu, self.tile_dev)):
            if i > 0:
                hl.addWidget(Divider(parent=self._hw_card))
            hl.addWidget(t)
        hl.addStretch(1)

        self._env_card = ModernCard(padding=16, spacing=0, parent=host)
        el = self._env_card.content_layout()
        self._env_header = SectionHeader("显示与运行环境", parent=self._env_card)
        self._env_header.setFixedHeight(dp(28))
        el.addWidget(self._env_header)
        el.addSpacing(dp(8))
        self.tile_disp = _InfoTile("monitor", "主显示器", parent=self._env_card)
        self.tile_py = _InfoTile("terminal", "Python 运行时", parent=self._env_card)
        self.tile_ffmpeg = _InfoTile("film", "FFmpeg 媒体引擎", parent=self._env_card)
        self.tile_hevc = _InfoTile("video", "HEVC (H.265) 支持", "检测中...", parent=self._env_card)
        for i, t in enumerate((self.tile_disp, self.tile_py, self.tile_ffmpeg, self.tile_hevc)):
            if i > 0:
                el.addWidget(Divider(parent=self._env_card))
            el.addWidget(t)

        hevc_row = QHBoxLayout()
        hevc_row.setContentsMargins(0, dp(8), 0, 0)
        hevc_row.addStretch(1)
        self.install_hevc_btn = ModernButton("安装 HEVC 扩展", role="secondary", icon_name="download", compact=True, parent=self._env_card)
        self.install_hevc_btn.setVisible(False)
        self.install_hevc_btn.clicked.connect(self.installHevcRequested.emit)
        hevc_row.addWidget(self.install_hevc_btn)
        el.addLayout(hevc_row)
        el.addStretch(1)

        self._perf_card = ModernCard(padding=16, spacing=10, parent=host)
        pl = self._perf_card.content_layout()
        pl.addWidget(SectionHeader("实时性能监控", "查看界面重绘频率与实时网络传输速率，可在设置中开关顶栏显示", parent=self._perf_card))

        perf_row = QHBoxLayout()
        perf_row.setContentsMargins(0, 0, 0, 0)
        perf_row.setSpacing(dp(12))

        def _metric_box(icon_name, title, init_val, tip=""):
            box = ModernCard(padding=12, spacing=4, subtle=True, parent=self._perf_card)
            box.setFixedHeight(dp(74))
            if tip:
                box.setToolTip(tip)
            bl = box.content_layout()
            top = QHBoxLayout()
            top.setContentsMargins(0, 0, 0, 0)
            top.setSpacing(dp(6))
            ic = QLabel(box)
            ic.setFixedSize(dp(16), dp(16))
            ic.setAlignment(Qt.AlignCenter)
            ic.setPixmap(svg_pixmap(icon_name, size=15, color=COLORS["brand"]))
            lb = QLabel(title, box)
            lb.setFont(make_font("small"))
            lb.setStyleSheet(f"color: {COLORS['text_secondary']};")
            top.addWidget(ic)
            top.addWidget(lb)
            top.addStretch(1)
            bl.addLayout(top)
            val = QLabel(init_val, box)
            val.setFont(make_font("section_title", px=18))
            val.setFixedHeight(dp(26))
            val.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            val.setStyleSheet(f"color: {COLORS['text_primary']};")
            bl.addWidget(val)
            return box, val

        b1, self.metric_fps = _metric_box("activity", "界面重绘帧率", "-- FPS", "统计主窗口每秒实际重绘次数，静止时自动保持低占用")
        b2, self.metric_up = _metric_box("arrow_up", "实时上行", "0 B/s", "当前系统实时网络上传速率")
        b3, self.metric_down = _metric_box("arrow_down", "实时下行", "0 B/s", "当前系统实时网络下载速率")
        for b in (b1, b2, b3):
            perf_row.addWidget(b, 1)
        pl.addLayout(perf_row)

        self._place_cards(2)
        h_lay.addLayout(self._grid)
        h_lay.addStretch(1)
        scroll.setWidget(host)
        root.addWidget(scroll, 1)

        self.refresh()

    def _place_cards(self, cols):
        self._cols = cols
        for w in (self._hw_card, self._env_card, self._perf_card):
            self._grid.removeWidget(w)
        if cols >= 2:
            self._grid.addWidget(self._hw_card, 0, 0)
            self._grid.addWidget(self._env_card, 0, 1)
            self._grid.addWidget(self._perf_card, 1, 0, 1, 2)
            self._grid.setColumnStretch(0, 1)
            self._grid.setColumnStretch(1, 1)
        else:
            self._grid.addWidget(self._hw_card, 0, 0)
            self._grid.addWidget(self._env_card, 1, 0)
            self._grid.addWidget(self._perf_card, 2, 0)
            self._grid.setColumnStretch(0, 1)
            self._grid.setColumnStretch(1, 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        want = 2 if self.width() >= dp(780) else 1
        if want != self._cols:
            self._place_cards(want)

    def refresh(self):
        self.refresh_btn.set_loading(True, "检测中...")
        self.status_pill.setText("检测中")
        self.status_pill.set_tone("neutral")

        def _worker():
            try:
                data = collect_system_info()
                self._infoReady.emit(data)
            except Exception as e:
                try:
                    self._infoFailed.emit(str(e))
                except RuntimeError:
                    # The user closed the window before the system query returned.
                    return

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_info(self, d):
        self.refresh_btn.set_loading(False)
        self.status_pill.setText("运行正常")
        self.status_pill.set_tone("success")
        self.tile_os.set_value(d.get("os"), d.get("os_detail"))
        self.tile_cpu.set_value(d.get("cpu"), d.get("cpu_detail"))
        self.tile_mem.set_value(d.get("memory"), d.get("memory_detail"))
        self.tile_gpu.set_value(d.get("gpu"), d.get("gpu_detail"))
        self.tile_dev.set_value(d.get("device"), d.get("arch"))
        self.tile_disp.set_value(d.get("display"), d.get("display_detail"))
        self.tile_py.set_value(f"Python {d.get('python')}", d.get("python_detail"))
        self.tile_ffmpeg.set_value(d.get("ffmpeg"), "")
        self.tile_ffmpeg.val_lbl.setToolTip(d.get("ffmpeg_path") or "")

    def _on_fail(self, err):
        self.refresh_btn.set_loading(False)
        self.status_pill.setText("部分信息获取失败")
        self.status_pill.set_tone("warning")
        self.tile_os.set_value("获取失败", err[:60])

    def set_hevc_status(self, supported):
        self._hevc_ok = bool(supported)
        if self._hevc_ok:
            self.tile_hevc.set_value("已支持", "可正常播放 H.265/HEVC 视频")
            self.install_hevc_btn.setVisible(False)
        else:
            self.tile_hevc.set_value("未检测到扩展", "建议安装以兼容 4K/HEVC")
            self.install_hevc_btn.setVisible(True)

    def update_live_stats(self, fps, up_bps, down_bps):
        self.metric_fps.setText(f"{fps} FPS")
        self.metric_up.setText(format_speed(up_bps))
        self.metric_down.setText(format_speed(down_bps))
