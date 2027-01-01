# -*- coding: utf-8 -*-
import os
import threading
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..animations import SmoothProgressBar
from ..components.buttons import ModernButton
from ..components.cards import Divider, ModernCard, SectionHeader, StatusPill
from ..components.combo import ModernComboBox
from ..components.inputs import ModernLineEdit, ModernTextEdit
from ..components.window_chrome import ModernDialogBase
from ..icons import svg_pixmap
from ..theme import COLORS, dp, make_font


class ModernParseProgressDialog(ModernDialogBase):
    cancelRequested = pyqtSignal()

    def __init__(self, title="正在解析视频", parent=None):
        super().__init__(title=title, icon_name="search", resizable=False, parent=parent)
        self.setFixedWidth(dp(460))

        self.status_lbl = QLabel("正在连接 B站接口...", self.body_widget)
        self.status_lbl.setFont(make_font("body"))
        self.status_lbl.setStyleSheet(f"color: {COLORS['text_primary']};")
        self.status_lbl.setWordWrap(True)
        self.body_layout.addWidget(self.status_lbl)

        self.progress = SmoothProgressBar(self.body_widget)
        self.progress.setValue(10)
        self.body_layout.addWidget(self.progress)

        self.log_view = ModernTextEdit(mono=True, parent=self.body_widget)
        self.log_view.setReadOnly(True)
        self.log_view.setFixedHeight(dp(110))
        self.log_view.setVisible(False)
        self.body_layout.addWidget(self.log_view)

        fl = self.show_footer()
        self.toggle_log_btn = ModernButton("展开详情", role="text", compact=True, parent=self.footer_widget)
        self.toggle_log_btn.clicked.connect(self._toggle_log)
        fl.addWidget(self.toggle_log_btn)
        fl.addStretch(1)
        self.cancel_btn = ModernButton("取消解析", role="danger", parent=self.footer_widget)
        self.cancel_btn.clicked.connect(lambda: (self.cancelRequested.emit(), self.reject()))
        fl.addWidget(self.cancel_btn)
        self.adjustSize()

    def _toggle_log(self):
        vis = not self.log_view.isVisible()
        self.log_view.setVisible(vis)
        self.toggle_log_btn.setText("收起详情" if vis else "展开详情")
        self.adjustSize()

    def update_progress(self, pct, msg):
        self.progress.setValueSmooth(int(pct))
        if msg:
            self.status_lbl.setText(str(msg))
            self.log_view.appendPlainText(f"[{int(pct):3d}%] {msg}")


class ModernHelpDialog(ModernDialogBase):
    feedbackRequested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(title="使用帮助与常见问题", icon_name="help", resizable=True, parent=parent)
        self.resize(dp(600), dp(500))

        scroll = QScrollArea(self.body_widget)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 0, dp(6), 0)
        lay.setSpacing(dp(10))

        faqs = [
            ("支持哪些链接格式？", "支持 B站普通视频（BV / av 号）、番剧 / 影视（ss / ep 号）、课堂课程、合集、UP 主空间、直播间号以及音频 au 号。"),
            ("为什么最高只能看到 480P / 1080P？", "未登录状态下 B站仅返回 480P；登录普通账号可解锁 1080P，大会员账号可解锁 1080P+ / 4K / 杜比视界与 Hi-Res 音质。"),
            ("下载合并失败或提示缺少 FFmpeg？", "请打开「设置 → 工具与环境」点击「检查 / 安装工具」，自动补全 FFmpeg 与 Bento4 依赖即可。"),
            ("如何切换回原版界面？", "在「设置 → 界面与外观」中可随时在新版 UI 与原版 UI（含夜色主题）之间切换，配置与历史记录完全共享。"),
        ]
        for q, a in faqs:
            c = ModernCard(padding=14, spacing=4, subtle=True, parent=host)
            cl = c.content_layout()
            ql = QLabel(q, c)
            ql.setFont(make_font("button", px=14))
            ql.setStyleSheet(f"color: {COLORS['text_primary']};")
            al = QLabel(a, c)
            al.setFont(make_font("caption"))
            al.setStyleSheet(f"color: {COLORS['text_secondary']};")
            al.setWordWrap(True)
            cl.addWidget(ql)
            cl.addWidget(al)
            lay.addWidget(c)
        lay.addStretch(1)
        scroll.setWidget(host)
        self.body_layout.addWidget(scroll, 1)

        fl = self.show_footer()
        fb_btn = ModernButton("提交问题反馈", role="secondary", icon_name="info", parent=self.footer_widget)
        fb_btn.clicked.connect(lambda: (self.accept(), self.feedbackRequested.emit()))
        fl.addWidget(fb_btn)
        fl.addStretch(1)
        ok_btn = ModernButton("关闭", role="primary", parent=self.footer_widget)
        ok_btn.clicked.connect(self.accept)
        fl.addWidget(ok_btn)


class ModernFeedbackDialog(ModernDialogBase):
    def __init__(self, cloud_service=None, parent=None):
        super().__init__(title="提交问题反馈", icon_name="info", resizable=False, parent=parent)
        self._cloud = cloud_service
        self.setFixedWidth(dp(480))

        trow = QHBoxLayout()
        trow.setSpacing(dp(10))
        tl = QLabel("反馈类型", self.body_widget)
        tl.setFont(make_font("caption"))
        tl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        trow.addWidget(tl)
        self.type_combo = ModernComboBox(parent=self.body_widget)
        self.type_combo.setFixedWidth(dp(160))
        for lb, val in (("功能异常 / Bug", "bug"), ("功能建议", "feature"), ("界面体验", "ui"), ("其他问题", "other")):
            self.type_combo.addItem(lb, val)
        trow.addWidget(self.type_combo)
        trow.addStretch(1)
        self.body_layout.addLayout(trow)

        self.contact_edit = ModernLineEdit(placeholder="联系方式（QQ / 邮箱，选填）", parent=self.body_widget)
        self.body_layout.addWidget(self.contact_edit)

        self.content_edit = ModernTextEdit(placeholder="请简要描述遇到的问题、复现步骤或建议...", parent=self.body_widget)
        self.content_edit.setFixedHeight(dp(140))
        self.body_layout.addWidget(self.content_edit)

        self.status_lbl = QLabel("", self.body_widget)
        self.status_lbl.setFont(make_font("small"))
        self.status_lbl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        self.body_layout.addWidget(self.status_lbl)

        fl = self.show_footer()
        fl.addStretch(1)
        c_btn = ModernButton("取消", role="secondary", parent=self.footer_widget)
        c_btn.clicked.connect(self.reject)
        fl.addWidget(c_btn)
        self.submit_btn = ModernButton("提交反馈", role="primary", parent=self.footer_widget)
        self.submit_btn.clicked.connect(self._submit)
        fl.addWidget(self.submit_btn)
        self.adjustSize()

    def _submit(self):
        txt = self.content_edit.toPlainText().strip()
        if not txt:
            self.status_lbl.setStyleSheet(f"color: {COLORS['warning']};")
            self.status_lbl.setText("请填写反馈内容后再提交")
            return
        if self._cloud is not None and hasattr(self._cloud, "submit_feedback"):
            self.submit_btn.set_loading(True, "提交中...")
            kind = self.type_combo.currentData()
            contact = self.contact_edit.text().strip()

            def _worker():
                ok = False
                try:
                    res = self._cloud.submit_feedback(kind, txt, contact)
                    ok = bool(res)
                except Exception:
                    ok = False
                from ..adapters.signals import run_on_main_thread
                run_on_main_thread(lambda: self._on_done(ok))

            threading.Thread(target=_worker, daemon=True).start()
        else:
            self.accept()

    def _on_done(self, ok):
        self.submit_btn.set_loading(False)
        if ok:
            self.accept()
        else:
            self.status_lbl.setStyleSheet(f"color: {COLORS['danger']};")
            self.status_lbl.setText("提交失败，请检查网络连接后重试")


class ModernUpdateDialog(ModernDialogBase):
    downloadRequested = pyqtSignal(dict)

    def __init__(self, update_info, current_ver="", parent=None):
        super().__init__(title="发现新版本", icon_name="sparkles", resizable=True, parent=parent)
        self._info = update_info or {}
        self.resize(dp(500), dp(380))

        latest = str(self._info.get("latest_version") or self._info.get("version") or "新版")
        top = QHBoxLayout()
        top.setSpacing(dp(8))
        ttl = QLabel(f"最新版本 {latest}", self.body_widget)
        ttl.setFont(make_font("section_title", px=17))
        ttl.setStyleSheet(f"color: {COLORS['text_primary']};")
        top.addWidget(ttl)
        if current_ver:
            top.addWidget(StatusPill(f"当前 {current_ver}", tone="neutral", parent=self.body_widget))
        top.addStretch(1)
        self.body_layout.addLayout(top)

        notes = ModernTextEdit(parent=self.body_widget)
        notes.setReadOnly(True)
        notes.setPlainText(str(self._info.get("release_notes") or self._info.get("changelog") or "修复若干问题并优化使用体验。"))
        self.body_layout.addWidget(notes, 1)

        fl = self.show_footer()
        fl.addStretch(1)
        later = ModernButton("稍后提醒", role="secondary", parent=self.footer_widget)
        later.clicked.connect(self.reject)
        fl.addWidget(later)
        dl = ModernButton("打开更新下载页", role="primary", icon_name="download", parent=self.footer_widget)
        dl.clicked.connect(lambda: (self.downloadRequested.emit(self._info), self.accept()))
        fl.addWidget(dl)


class ModernAnnouncementDialog(ModernDialogBase):
    def __init__(self, title, content, parent=None):
        super().__init__(title=title or "系统公告", icon_name="info", resizable=True, parent=parent)
        self.resize(dp(500), dp(340))
        view = ModernTextEdit(parent=self.body_widget)
        view.setReadOnly(True)
        view.setPlainText(str(content or ""))
        self.body_layout.addWidget(view, 1)
        fl = self.show_footer()
        fl.addStretch(1)
        ok = ModernButton("我知道了", role="primary", parent=self.footer_widget)
        ok.clicked.connect(self.accept)
        fl.addWidget(ok)


class ModernToolsDialog(ModernDialogBase):
    _prog = pyqtSignal(int, str)
    _done = pyqtSignal(bool, str)

    def __init__(self, parent=None):
        super().__init__(title="媒体工具管理", icon_name="film", resizable=False, parent=parent)
        self.setFixedWidth(dp(480))
        self._prog.connect(lambda p, m: (self.progress.setValueSmooth(p), self.status_lbl.setText(m)))
        self._done.connect(self._on_done)

        self.ffmpeg_pill = StatusPill("检测中...", tone="neutral", parent=self.body_widget)
        self.bento_pill = StatusPill("检测中...", tone="neutral", parent=self.body_widget)

        card = ModernCard(padding=14, spacing=8, subtle=True, parent=self.body_widget)
        cl = card.content_layout()
        for name, pill in (("FFmpeg（音视频混流与转码）", self.ffmpeg_pill), ("Bento4（加密流解密工具）", self.bento_pill)):
            row = QHBoxLayout()
            lb = QLabel(name, card)
            lb.setFont(make_font("body"))
            lb.setStyleSheet(f"color: {COLORS['text_primary']};")
            row.addWidget(lb, 1)
            row.addWidget(pill)
            cl.addLayout(row)
        self.body_layout.addWidget(card)

        self.status_lbl = QLabel("点击下方按钮可重新安装或修复缺失组件", self.body_widget)
        self.status_lbl.setFont(make_font("small"))
        self.status_lbl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        self.body_layout.addWidget(self.status_lbl)

        self.progress = SmoothProgressBar(self.body_widget)
        self.progress.setVisible(False)
        self.body_layout.addWidget(self.progress)

        fl = self.show_footer()
        fl.addStretch(1)
        close_btn = ModernButton("关闭", role="secondary", parent=self.footer_widget)
        close_btn.clicked.connect(self.reject)
        fl.addWidget(close_btn)
        self.install_btn = ModernButton("安装缺失工具", role="primary", icon_name="download", parent=self.footer_widget)
        self.install_btn.clicked.connect(self._install)
        fl.addWidget(self.install_btn)

        self._check()
        self.adjustSize()

    def _check(self):
        try:
            from tool_manager import get_tool_manager
            st = get_tool_manager().check_tools_installed()
            ff_ok = bool(st.get("ffmpeg_exists"))
            b4_ok = bool(st.get("bento4_exists"))
            self.ffmpeg_pill.setText("已就绪" if ff_ok else "未安装")
            self.ffmpeg_pill.set_tone("success" if ff_ok else "danger")
            self.bento_pill.setText("已就绪" if b4_ok else "未安装")
            self.bento_pill.set_tone("success" if b4_ok else "warning")
        except Exception as e:
            self.status_lbl.setText(f"状态检测失败：{e}")

    def _install(self):
        self.install_btn.set_loading(True, "安装中...")
        self.progress.setVisible(True)
        self.progress.setValue(5)

        def _worker():
            try:
                from tool_manager import get_tool_manager
                tm = get_tool_manager()
                result = tm.install_tools(force=False, progress_callback=lambda p, m="": self._prog.emit(int(p), str(m)))
                ok = bool(result.get("success"))
                self._done.emit(ok, result.get("message") or ("工具安装完成" if ok else "工具安装未完成，请检查网络或本地工具包"))
            except Exception as e:
                self._done.emit(False, f"安装异常：{e}")

        threading.Thread(target=_worker, daemon=True).start()

    def _on_done(self, ok, msg):
        self.install_btn.set_loading(False)
        self.progress.setVisible(False)
        self.status_lbl.setText(msg)
        self._check()


class ModernCertDialog(ModernDialogBase):
    def __init__(self, parent=None):
        super().__init__(title="软件著作权证书", icon_name="shield", resizable=True, parent=parent)
        self.resize(dp(560), dp(680))
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        cert_path = os.path.join(root, "assets", "copyright", "ruanzhu_certificate.png")

        lbl = QLabel(self.body_widget)
        lbl.setAlignment(Qt.AlignCenter)
        if os.path.isfile(cert_path):
            pm = QPixmap(cert_path).scaled(dp(500), dp(580), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            lbl.setPixmap(pm)
        else:
            lbl.setText("未找到证书图片文件")
        self.body_layout.addWidget(lbl, 1)

        fl = self.show_footer()
        fl.addStretch(1)
        ok = ModernButton("关闭", role="primary", parent=self.footer_widget)
        ok.clicked.connect(self.accept)
        fl.addWidget(ok)
