# -*- coding: utf-8 -*-
import os
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..adapters.business import open_path_in_explorer
from ..animations import AnimatedPageStack
from ..components.buttons import ModernButton
from ..components.cards import Divider, ModernCard, SectionHeader, StatusPill
from ..components.combo import ModernComboBox
from ..components.inputs import ModernLineEdit, ModernSpinBox, PathPicker
from ..components.selection import ModernToggleSwitch
from ..components.window_chrome import ModernDialogBase
from ..icons import svg_pixmap
from ..theme import COLORS, dp, make_font, set_animations_enabled
from .common_dialogs import ask_confirm, show_info


class _SettingRow(QWidget):
    def __init__(self, title, description="", control=None, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(dp(4), dp(10), dp(4), dp(10))
        lay.setSpacing(dp(16))

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(dp(2))

        t = QLabel(title, self)
        t.setFont(make_font("button", px=14))
        t.setStyleSheet(f"color: {COLORS['text_primary']};")
        left.addWidget(t)

        if description:
            d = QLabel(description, self)
            d.setFont(make_font("small"))
            d.setStyleSheet(f"color: {COLORS['text_secondary']};")
            d.setWordWrap(True)
            left.addWidget(d)

        lay.addLayout(left, 1)
        if control is not None:
            lay.addWidget(control, 0, Qt.AlignRight | Qt.AlignVCenter)


class _CatButton(QWidget):
    clicked = pyqtSignal(int)

    def __init__(self, index, title, icon_name, parent=None):
        super().__init__(parent)
        self.index = index
        self._icon_name = icon_name
        self._selected = False
        self.setFixedHeight(dp(38))
        self.setCursor(Qt.PointingHandCursor)
        self.setObjectName("modernSetCat")
        self.setAttribute(Qt.WA_StyledBackground, True)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(dp(12), 0, dp(10), 0)
        lay.setSpacing(dp(10))

        self._ic = QLabel(self)
        self._ic.setFixedSize(dp(16), dp(16))
        lay.addWidget(self._ic)

        self._lbl = QLabel(title, self)
        self._lbl.setFont(make_font("nav", px=13.5))
        lay.addWidget(self._lbl, 1)
        self._refresh()

    def set_selected(self, sel):
        self._selected = bool(sel)
        self._refresh()

    def _refresh(self):
        if self._selected:
            bg, fg, ic = COLORS["brand_soft"], COLORS["brand"], COLORS["brand"]
        else:
            bg, fg, ic = "transparent", COLORS["text_regular"], COLORS["text_secondary"]
        self.setStyleSheet(
            f"QWidget#modernSetCat {{ background-color: {bg}; border-radius: {dp(8)}px; }}"
            f"QWidget#modernSetCat:hover {{ background-color: {COLORS['brand_soft'] if self._selected else COLORS['hover_bg']}; }}"
        )
        self._lbl.setStyleSheet(f"color: {fg}; background: transparent;")
        self._ic.setPixmap(svg_pixmap(self._icon_name, size=16, color=ic))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit(self.index)
        super().mouseReleaseEvent(event)


class ModernSettingsDialog(ModernDialogBase):
    settingsSaved = pyqtSignal(dict)
    uiModeSwitchRequested = pyqtSignal(str)
    checkUpdateRequested = pyqtSignal()
    manageToolsRequested = pyqtSignal()
    verifyCookieRequested = pyqtSignal()
    showAboutCertRequested = pyqtSignal()

    _CATEGORIES = [
        ("常规", "settings"),
        ("下载", "download"),
        ("界面与外观", "palette"),
        ("网络", "globe"),
        ("账号与隐私", "shield"),
        ("工具与环境", "film"),
        ("高级", "sliders"),
        ("关于", "info"),
    ]

    def __init__(self, config, version_str="", initial_category=0, parent=None):
        super().__init__(title="设置", icon_name="settings", resizable=True, show_max=False, parent=parent)
        self._config = config
        self._version_str = version_str
        self._widgets = {}
        self._defaults = {}
        self._cat_btns = []

        self.resize(dp(860), dp(620))
        self.setMinimumSize(dp(720), dp(500))
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(0)

        shell = QHBoxLayout()
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        nav = QWidget(self.body_widget)
        nav.setObjectName("modernSettingsNav")
        nav.setAttribute(Qt.WA_StyledBackground, True)
        nav.setFixedWidth(dp(186))
        nav.setStyleSheet(
            f"QWidget#modernSettingsNav {{ background-color: {COLORS['surface_alt']}; border-right: 1px solid {COLORS['divider']}; }}"
        )
        nl = QVBoxLayout(nav)
        nl.setContentsMargins(dp(10), dp(14), dp(10), dp(14))
        nl.setSpacing(dp(3))
        for i, (title, icon) in enumerate(self._CATEGORIES):
            btn = _CatButton(i, title, icon, parent=nav)
            btn.clicked.connect(self._select_category)
            nl.addWidget(btn)
            self._cat_btns.append(btn)
        nl.addStretch(1)
        shell.addWidget(nav)

        self._stack = AnimatedPageStack(
            self.body_widget,
            duration=185,
            orientation="vertical",
            slide_px=8,
            bg_color=COLORS["bg"],
        )
        self._stack.setObjectName("modernSettingsStack")
        self._stack.setStyleSheet(f"QStackedWidget#modernSettingsStack {{ background-color: {COLORS['bg']}; }}")
        self._stack.addWidget(self._wrap_scroll(self._build_general_page()))
        self._stack.addWidget(self._wrap_scroll(self._build_download_page()))
        self._stack.addWidget(self._wrap_scroll(self._build_appearance_page()))
        self._stack.addWidget(self._wrap_scroll(self._build_network_page()))
        self._stack.addWidget(self._wrap_scroll(self._build_privacy_page()))
        self._stack.addWidget(self._wrap_scroll(self._build_tools_page()))
        self._stack.addWidget(self._wrap_scroll(self._build_advanced_page()))
        self._stack.addWidget(self._wrap_scroll(self._build_about_page()))
        shell.addWidget(self._stack, 1)
        self._initial = self._values()

        self.body_layout.addLayout(shell, 1)

        fl = self.show_footer()
        self.reset_btn = ModernButton("恢复默认", role="text", icon_name="refresh", parent=self.footer_widget)
        self.reset_btn.clicked.connect(self._on_reset_defaults)
        fl.addWidget(self.reset_btn)
        fl.addStretch(1)

        self._status = QLabel("更改将自动保存", self.footer_widget)
        self._status.setFont(make_font("caption"))
        self._status.setStyleSheet(f"color: {COLORS['text_secondary']};")
        fl.addWidget(self._status)
        close_btn = ModernButton("关闭", role="secondary", parent=self.footer_widget)
        close_btn.clicked.connect(self.close)
        fl.addWidget(close_btn)

        # Bind only after populating the form, so opening settings never writes it.
        self._updating = False
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(450)
        self._save_timer.timeout.connect(self._apply_changes)
        for kind, widget in self._widgets.values():
            if kind == "bool":
                widget.toggled.connect(self._apply_changes)
            elif kind == "combo":
                widget.currentIndexChanged.connect(self._apply_changes)
            elif kind == "int":
                widget.valueChanged.connect(self._schedule_save)
                widget.editingFinished.connect(self._apply_changes)
            else:
                edit = widget.edit if kind == "path" else widget
                edit.textChanged.connect(self._schedule_save)
                edit.editingFinished.connect(self._apply_changes)

        self._select_category(max(0, min(len(self._CATEGORIES) - 1, int(initial_category or 0))), animate=False)

    def _get(self, key, default=None):
        if self._config is None:
            return default
        try:
            v = self._config.get_app_setting(key, default)
            return default if v is None else v
        except Exception:
            return default

    def _wrap_scroll(self, inner):
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setWidget(inner)
        return sc

    def _make_page_host(self, title, subtitle=""):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(dp(20), dp(18), dp(20), dp(20))
        lay.setSpacing(dp(14))
        lay.addWidget(SectionHeader(title, subtitle, parent=w))
        return w, lay

    def _add_card_rows(self, parent_lay, rows):
        card = ModernCard(padding=14, spacing=2)
        cl = card.content_layout()
        for i, row in enumerate(rows):
            if i > 0:
                cl.addWidget(Divider(parent=card))
            cl.addWidget(row)
        parent_lay.addWidget(card)
        return card

    def _sw(self, key, default=False):
        self._defaults[key] = default
        s = ModernToggleSwitch(checked=bool(self._get(key, default)))
        self._widgets[key] = ("bool", s)
        return s

    def _combo(self, key, options, default=None, width=180):
        self._defaults[key] = default
        cb = ModernComboBox()
        cb.setFixedWidth(dp(width))
        for label, val in options:
            cb.addItem(label, val)
        cur = self._get(key, default)
        if isinstance(default, (int, float)) and isinstance(cur, str):
            try:
                cur = float(cur)
            except ValueError:
                cur = default
        idx = cb.findData(cur)
        if idx < 0 and key == "custom_ui_scale" and isinstance(cur, (int, float)) and 0.75 <= cur <= 1.6:
            cb.addItem(f"{cur * 100:g}% 自定义", cur)
            idx = cb.findData(cur)
        if idx < 0:
            idx = cb.findData(default)
        if idx >= 0:
            cb.setCurrentIndex(idx)
        self._widgets[key] = ("combo", cb)
        return cb

    def _spin(self, key, lo, hi, default=0, width=110):
        self._defaults[key] = default
        sp = ModernSpinBox(lo, hi)
        sp.setFixedWidth(dp(width))
        try:
            sp.setValue(int(self._get(key, default)))
        except Exception:
            sp.setValue(int(default))
        self._widgets[key] = ("int", sp)
        return sp

    def _path(self, key, default="", width=310):
        self._defaults[key] = default
        pp = PathPicker(path=str(self._get(key, default) or ""))
        pp.setFixedWidth(dp(width))
        self._widgets[key] = ("path", pp)
        return pp

    def _build_general_page(self):
        w, lay = self._make_page_host("常规设置", "窗口行为、托盘、通知与剪贴板交互")
        self._add_card_rows(
            lay,
            [
                _SettingRow("启动时最大化窗口", "程序打开时自动铺满主工作区", self._sw("start_maximized", True)),
                _SettingRow("关闭主窗口时最小化到托盘", "保持后台下载任务继续运行，可从系统托盘重新打开", self._sw("minimize_to_tray", True)),
                _SettingRow("剪贴板链接自动识别", "监听新复制的 B站链接，关闭后仍可手动粘贴", self._sw("clipboard_auto_detect", True)),
                _SettingRow("自动选中链接对应的视频", "复制或粘贴链接后仅勾选对应视频，保留完整列表，手动开始下载", self._sw("auto_select_link", True)),
                _SettingRow("下载完成播放提示音", "每个任务成功完成时发出系统提示音", self._sw("play_sound_on_complete", False)),
                _SettingRow("下载完成自动打开目录", "每个任务成功完成后打开保存目录", self._sw("auto_open_folder", False)),
                _SettingRow("显示录播托盘图标", "使用直播录制时在托盘显示独立录播控制入口", self._sw("show_recording_tray", True)),
                _SettingRow("自动检查软件更新", "启动时静默检测是否存在新版本", self._sw("auto_check_update", True)),
            ],
        )
        lay.addStretch(1)
        return w

    def _build_download_page(self):
        w, lay = self._make_page_host("下载设置", "默认保存目录、画质偏好、并发数与文件命名规则")
        self._add_card_rows(
            lay,
            [
                _SettingRow("默认保存目录", "新任务的默认输出文件夹", self._path("default_save_path", "")),
                _SettingRow("最大并发线程数", "最大并发下载任务数（建议 2~8）", self._spin("max_threads", 1, 16, 4)),
                _SettingRow(
                    "默认优先清晰度",
                    "解析成功后自动选中的目标清晰度",
                    self._combo(
                        "default_quality",
                        [
                            ("自动最高清晰度", 0),
                            ("8K 超高清", 127),
                            ("4K 超清", 120),
                            ("1080P60 高帧率", 116),
                            ("1080P+ 高码率", 112),
                            ("1080P 高清", 80),
                            ("720P 高清", 64),
                            ("480P 清晰", 32),
                        ],
                        0,
                    ),
                ),
                _SettingRow(
                    "默认优先音质",
                    "下载音频或混流时优先选择的音质档位",
                    self._combo("audio_quality", [("Hi-Res / 最高", 30251), ("192K 高音质", 30280), ("132K 标准", 30232), ("64K 低码率", 30216)], 30280),
                ),
                _SettingRow(
                    "视频封装格式",
                    "合并音视频后的默认容器格式",
                    self._combo("video_output_format", [("MP4 (通用推荐)", "mp4"), ("MKV", "mkv"), ("MOV", "mov")], "mp4"),
                ),
                _SettingRow(
                    "视频优先编码",
                    "多编码可用时优先下载的编码格式",
                    self._combo("video_output_codec", [("H.264 / AVC (兼容性最佳)", "h264"), ("H.265 / HEVC", "hevc"), ("AV1", "av1")], "h264"),
                ),
                _SettingRow(
                    "默认弹幕格式",
                    "导出弹幕时默认选中的文件格式",
                    self._combo("danmaku_output_format", [("XML", "XML"), ("ASS", "ASS"), ("JSON", "JSON")], "XML", width=130),
                ),
                _SettingRow("自动附带下载封面", "在综合下载页默认勾选封面下载", self._sw("auto_download_cover", True)),
                _SettingRow("自动附带下载弹幕", "在综合下载页默认勾选弹幕下载", self._sw("auto_download_danmaku", False)),
            ],
        )

        tpl_edit = ModernLineEdit(placeholder="留空使用默认规则，如 {seq}. {title}", parent=w)
        tpl_edit.setFixedWidth(dp(260))
        tpl_edit.setText(str(self._get("filename_template", "") or ""))
        self._defaults["filename_template"] = ""
        self._widgets["filename_template"] = ("text", tpl_edit)

        self._add_card_rows(
            lay,
            [
                _SettingRow("文件名包含分P / 集数", "多集视频自动添加序号前缀", self._sw("add_episode_to_filename", True)),
                _SettingRow(
                    "序号补零位数",
                    "例如 2 位显示为 01、02",
                    self._combo("filename_sequence_digits", [("不补零", 0), ("2 位 (01)", 2), ("3 位 (001)", 3), ("4 位 (0001)", 4)], 2, width=140),
                ),
                _SettingRow("文件名包含 UP 主名称", "在输出文件名中追加作者署名", self._sw("filename_add_author", False)),
                _SettingRow("按 UP 主自动分目录", "为不同 UP 主自动创建子文件夹", self._sw("use_author_folder", False)),
                _SettingRow("按合集自动分目录", "合集/番剧自动归档到独立文件夹", self._sw("use_collection_folder", False)),
                _SettingRow("自定义文件名模板", "支持 {title} {author} {bvid} {seq} 等变量", tpl_edit),
                _SettingRow(
                    "收藏夹刷新方式",
                    "切换到收藏夹页时是否自动拉取列表",
                    self._combo("favorites_refresh_mode", [("手动点击刷新", "manual"), ("切页时自动刷新", "auto")], "manual", width=160),
                ),
            ],
        )
        lay.addStretch(1)
        return w

    def _build_appearance_page(self):
        w, lay = self._make_page_host("界面与外观", "切换界面主题、顶栏显示项、缩放比例与动效")
        self._orig_theme = str(self._get("theme", "community-modern") or "community-modern")
        self._ui_mode_combo = ModernComboBox()
        self._ui_mode_combo.setFixedWidth(dp(268))
        self._ui_mode_combo.addItem("现代侧栏", "community-modern")
        self._ui_mode_combo.addItem("原版 UI（经典顶部标签页）", "style-classic")
        self._ui_mode_combo.addItem("原版·夜色（经典深色模式）", "style-classic-dark")
        self._ui_mode_combo.addItem("原版侧栏", "style-sidebar")
        idx = self._ui_mode_combo.findData(self._orig_theme)
        self._ui_mode_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self._widgets["theme"] = ("combo", self._ui_mode_combo)

        scale_cb = self._combo(
            "custom_ui_scale",
            [("自动跟随系统 DPI", 0), ("90% 紧凑", 0.9), ("100% 标准", 1.0), ("115% 适中", 1.15), ("125% 大号", 1.25)],
            0,
            width=180,
        )

        self._add_card_rows(
            lay,
            [
                _SettingRow("界面版本与主题", "选择后自动保存，完全退出并重启软件后生效", self._ui_mode_combo),
                _SettingRow("标题栏显示实时网速", "显示上行和下行速率，窗口较窄时自动隐藏", self._sw("show_download_speed", True)),
                _SettingRow("标题栏显示实时帧率 (FPS)", "在标题栏同步显示帧率，窗口较窄时自动隐藏", self._sw("show_titlebar_fps", False)),
                _SettingRow("启用界面平滑过渡动效", "包含导航指示器滑动、下拉面板淡入与分段控制器动画", self._sw("modern_animations", True)),
                _SettingRow("界面缩放倍率", "保存后重启软件生效", scale_cb),
            ],
        )
        lay.addStretch(1)
        return w

    def _build_network_page(self):
        w, lay = self._make_page_host("网络设置", "超时时间与失败自动重试策略")
        self._add_card_rows(
            lay,
            [
                _SettingRow("请求超时时间（秒）", "视频解析和下载请求的超时设置", self._spin("network_timeout", 5, 120, 15)),
                _SettingRow("失败最大重试次数", "网络异常时的重试上限，设为 0 时仍会尝试首次请求", self._spin("max_retry", 0, 10, 3)),
            ],
        )
        lay.addStretch(1)
        return w

    def _build_privacy_page(self):
        w, lay = self._make_page_host("账号与隐私", "检测当前账号的登录状态，退出登录请使用主窗口的账号菜单")
        verify_btn = ModernButton("检测当前登录状态", role="secondary", icon_name="shield", compact=True)
        verify_btn.clicked.connect(lambda: self.verifyCookieRequested.emit())
        self._add_card_rows(
            lay,
            [
                _SettingRow("会话有效性检测", "向 B站服务器校验当前登录凭证是否仍有效", verify_btn),
            ],
        )
        lay.addStretch(1)
        return w

    def _build_tools_page(self):
        w, lay = self._make_page_host("工具与环境", "FFmpeg / Bento4 媒体处理引擎、GPU 硬件加速与日志")
        manage_btn = ModernButton("检查 / 安装工具", role="secondary", icon_name="download", compact=True)
        manage_btn.clicked.connect(lambda: self.manageToolsRequested.emit())

        log_btn = ModernButton("打开日志目录", role="secondary", icon_name="folder_open", compact=True)
        log_btn.clicked.connect(self._open_logs_dir)
        export_btn = ModernButton("导出日志", role="secondary", compact=True)
        export_btn.clicked.connect(lambda: self._export_logs(export_btn))

        self._add_card_rows(
            lay,
            [
                _SettingRow("启用 GPU 硬件加速", "视频工具转码时优先使用 NVENC / QSV / AMF 硬件编码器", self._sw("gpu_acceleration", True)),
                _SettingRow("FFmpeg 与 Bento4 工具", "检测并安装缺失的媒体工具", manage_btn),
                _SettingRow("导出诊断日志", "选择保存位置，打包为 ZIP 文件", export_btn),
            _SettingRow("运行日志目录", "排查问题或提交反馈时可在此获取日志文件", log_btn),
            ],
        )
        lay.addStretch(1)
        return w

    def _build_advanced_page(self):
        w, lay = self._make_page_host("高级设置", "缓存位置、合并策略与批量队列行为")
        self._add_card_rows(
            lay,
            [
                _SettingRow("临时缓存目录", "留空则使用默认临时目录，下载音视频合并前暂存于此", self._path("cache_dir", "")),
                _SettingRow("MP4 快速起播", "复制模式下将索引移至文件开头，适合网页播放，会增加合并时间", self._sw("mp4_faststart", False)),
                _SettingRow("全部下载后再合并", "批量下载时先下载各集音视频，再依次合并", self._sw("batch_download_first", False)),
                _SettingRow("保留原始标题字符", "尽量减少文件名过滤替换（仍会移除非法路径字符）", self._sw("raw_title", False)),
            ],
        )
        lay.addStretch(1)
        return w

    def _build_about_page(self):
        w, lay = self._make_page_host("关于本软件", "版本信息、软件著作权与更新检查")
        card = ModernCard(padding=18, spacing=12, parent=w)
        cl = card.content_layout()

        top = QHBoxLayout()
        top.setSpacing(dp(14))
        ic = QLabel(card)
        ic.setFixedSize(dp(48), dp(48))
        ic.setAlignment(Qt.AlignCenter)
        ic.setStyleSheet(f"background-color: {COLORS['brand_soft']}; border-radius: {dp(12)}px;")
        ic.setPixmap(svg_pixmap("play_circle", size=26, color=COLORS["brand"]))
        top.addWidget(ic)

        info_col = QVBoxLayout()
        info_col.setSpacing(dp(4))
        name = QLabel(f"B站视频解析工具  {self._version_str}", card)
        name.setFont(make_font("section_title", px=17))
        name.setStyleSheet(f"color: {COLORS['text_primary']};")
        info_col.addWidget(name)
        author = QLabel("作者：寒烟似雪(逸雨)  ·  新版 UI 基于 Fluent Design 独立重构", card)
        author.setFont(make_font("caption"))
        author.setStyleSheet(f"color: {COLORS['text_secondary']};")
        info_col.addWidget(author)
        top.addLayout(info_col, 1)
        cl.addLayout(top)

        cl.addWidget(Divider(parent=card))
        brow = QHBoxLayout()
        brow.setSpacing(dp(10))
        upd_btn = ModernButton("检查更新", role="primary", icon_name="refresh", compact=True, parent=card)
        upd_btn.clicked.connect(lambda: self.checkUpdateRequested.emit())
        brow.addWidget(upd_btn)

        cert_btn = ModernButton("查看软著证书", role="secondary", icon_name="shield", compact=True, parent=card)
        cert_btn.clicked.connect(lambda: self.showAboutCertRequested.emit())
        brow.addWidget(cert_btn)
        brow.addStretch(1)
        cl.addLayout(brow)

        lay.addWidget(card)
        lay.addStretch(1)
        return w

    def _open_logs_dir(self):
        from logger_config import get_log_dir
        log_dir = get_log_dir()
        os.makedirs(log_dir, exist_ok=True)
        open_path_in_explorer(log_dir)

    def _export_logs(self, button):
        from ui import _export_support_logs
        _export_support_logs(self.parent() or self, button=button)

    def _select_category(self, idx, animate=True):
        if animate:
            self._stack.switch_to(idx, animate=True)
        else:
            self._stack.setCurrentIndex(idx)
        for b in self._cat_btns:
            b.set_selected(b.index == idx)

    def _on_reset_defaults(self):
        if not ask_confirm(self, "恢复默认设置", "恢复新版设置的默认值？界面版本与主题将保持不变。", "不会影响您的登录状态和已下载历史记录。", confirm_text="恢复默认", danger=True):
            return
        self._set_values(self._defaults)
        self._apply_changes()

    def _set_values(self, values):
        self._updating = True
        try:
            for key, value in values.items():
                kind, widget = self._widgets[key]
                if kind == "bool":
                    widget.setChecked(value)
                elif kind == "int":
                    widget.setValue(value)
                elif kind == "combo":
                    widget.setCurrentIndex(widget.findData(value))
                else:
                    widget.setText(value)
        finally:
            self._updating = False

    def _schedule_save(self):
        if not self._updating:
            self._status.setText("正在编辑…")
            self._save_timer.start()

    def done(self, result):
        # Also flush edits on Escape, the title-bar close button and Alt+F4.
        if self._apply_changes():
            super().done(result)

    def _values(self):
        saved = {}
        for key, (kind, w) in self._widgets.items():
            if kind == "bool":
                val = w.isChecked()
            elif kind == "int":
                val = int(w.value())
            elif kind == "combo":
                val = w.currentData()
            elif kind == "path":
                val = w.text()
            else:
                val = w.text().strip()
            saved[key] = val
        return saved

    def _apply_changes(self):
        if self._updating:
            return True
        self._save_timer.stop()
        saved = {k: v for k, v in self._values().items() if v != self._initial[k]}
        if not saved:
            if self._status.text() == "正在编辑…":
                self._status.setText("更改将自动保存")
            return True
        new_theme = saved.get("theme")
        if "theme" in saved:
            saved["ui_style"] = "sidebar" if new_theme in ("community-modern", "style-sidebar") else "classic"
        if "default_save_path" in saved:
            if not saved["default_save_path"]:
                from config import _default_download_dir
                saved["default_save_path"] = _default_download_dir()
            saved["last_save_path"] = saved["default_save_path"]
        if self._config is not None:
            try:
                if self._config.set_app_settings(saved) is False:
                    raise OSError("请检查配置文件所在目录的写入权限。")
            except Exception as exc:
                self._set_values(self._initial)
                self._status.setText("保存失败，已恢复上次设置")
                show_info(self, "设置保存失败", str(exc))
                return False
        if "default_save_path" in saved and not self._widgets["default_save_path"][1].text():
            self._set_values({"default_save_path": saved["default_save_path"]})
        self._initial = self._values()
        self._status.setText("已自动保存，缩放将在重启后生效" if "custom_ui_scale" in saved else "已自动保存")
        if "modern_animations" in saved:
            set_animations_enabled(saved["modern_animations"])
        self.settingsSaved.emit(saved)
        if new_theme:
            super().done(self.Accepted)
            self.uiModeSwitchRequested.emit(new_theme)
        return True
