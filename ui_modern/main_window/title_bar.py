# -*- coding: utf-8 -*-
from PyQt5.QtCore import QPoint, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QCursor, QPixmap
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizePolicy, QWidget

from ..adapters.media_helpers import format_speed, make_rounded_pixmap
from ..components.cards import StatusPill
from ..components.window_chrome import WindowCloseButton
from ..icons import svg_icon, svg_pixmap
from ..theme import COLORS, SIZES, dp, make_font


class _AccountChipWidget(QWidget):
    clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("modernAccountBtn")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFixedHeight(dp(32))
        self.setStyleSheet(
            f"QWidget#modernAccountBtn {{ background: transparent; border-radius: {dp(8)}px; }}"
            f"QWidget#modernAccountBtn:hover {{ background-color: {COLORS['hover_bg']}; }}"
        )

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class ModernTitleBar(QWidget):
    helpClicked = pyqtSignal()
    loginClicked = pyqtSignal()
    accountMenuRequested = pyqtSignal(QPoint)
    minimizeClicked = pyqtSignal()
    maximizeClicked = pyqtSignal()
    closeClicked = pyqtSignal()

    def __init__(self, target_window, app_title="B站视频解析工具", version="", config=None, parent=None):
        super().__init__(parent)
        self._win = target_window
        self._config = config
        self._drag_pos = None
        self._logged_in = False
        self._show_speed = bool(config.get_app_setting("show_download_speed", True)) if config else True
        self._show_fps = bool(config.get_app_setting("show_titlebar_fps", False)) if config else False

        self.setObjectName("modernTitleBar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(dp(SIZES["titlebar_h"]))

        lay = QHBoxLayout(self)
        lay.setContentsMargins(dp(14), 0, dp(8), 0)
        lay.setSpacing(dp(8))

        self.logo_label = QLabel(self)
        self.logo_label.setFixedSize(dp(22), dp(22))
        self.logo_label.setAlignment(Qt.AlignCenter)
        self.refresh_logo()
        lay.addWidget(self.logo_label)

        self.title_label = QLabel(app_title, self)
        self.title_label.setFont(make_font("card_title", px=14.5))
        self.title_label.setStyleSheet(f"color: {COLORS['text_primary']};")
        lay.addWidget(self.title_label)

        if version:
            ver_text = version if str(version).lower().startswith("v") else f"v{version}"
            self.ver_pill = StatusPill(ver_text, tone="neutral", parent=self)
            lay.addWidget(self.ver_pill)

        self.author_label = QLabel("作者：寒烟似雪(逸雨)", self)
        self.author_label.setFont(make_font("small"))
        self.author_label.setStyleSheet(f"color: {COLORS['text_muted']};")
        lay.addWidget(self.author_label)

        self.help_btn = QPushButton(" 帮助与反馈", self)
        self.help_btn.setProperty("role", "text")
        self.help_btn.setProperty("compact", "true")
        self.help_btn.setFixedHeight(dp(28))
        self.help_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.help_btn.setFont(make_font("small", weight=50))
        self.help_btn.setIcon(svg_icon("help", size=14, color=COLORS["text_secondary"]))
        self.help_btn.setIconSize(QSize(dp(14), dp(14)))
        self.help_btn.setToolTip("查看常见问题、使用帮助或提交反馈")
        self.help_btn.clicked.connect(self.helpClicked.emit)
        lay.addWidget(self.help_btn)

        lay.addStretch(1)

        self.stats_widget = QWidget(self)
        self.stats_widget.setObjectName("modernStatsWrap")
        self.stats_widget.setStyleSheet("QWidget#modernStatsWrap { background: transparent; }")
        s_lay = QHBoxLayout(self.stats_widget)
        s_lay.setContentsMargins(dp(4), 0, dp(8), 0)
        s_lay.setSpacing(dp(10))

        self._fps_wrap = QWidget(self.stats_widget)
        fl = QHBoxLayout(self._fps_wrap)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(dp(3))
        fi = QLabel(self._fps_wrap)
        fi.setPixmap(svg_pixmap("activity", size=13, color=COLORS["text_muted"]))
        self._fps_lbl = QLabel("-- FPS", self._fps_wrap)
        self._fps_lbl.setFont(make_font("small"))
        self._fps_lbl.setStyleSheet(f"color: {COLORS['text_muted']};")
        fl.addWidget(fi)
        fl.addWidget(self._fps_lbl)
        self._fps_wrap.setVisible(self._show_fps)
        s_lay.addWidget(self._fps_wrap)

        for attr, icon_n, init_t in (
            ("_up_lbl", "arrow_up", "0 B/s"),
            ("_down_lbl", "arrow_down", "0 B/s"),
        ):
            w = QWidget(self.stats_widget)
            w.setVisible(self._show_speed)
            wl = QHBoxLayout(w)
            wl.setContentsMargins(0, 0, 0, 0)
            wl.setSpacing(dp(3))
            ic = QLabel(w)
            ic.setPixmap(svg_pixmap(icon_n, size=13, color=COLORS["text_muted"]))
            lb = QLabel(init_t, w)
            lb.setFont(make_font("small"))
            lb.setStyleSheet(f"color: {COLORS['text_secondary']};")
            lb.setMinimumWidth(dp(54))
            wl.addWidget(ic)
            wl.addWidget(lb)
            setattr(self, attr, lb)
            s_lay.addWidget(w)

        self.stats_widget.setToolTip("实时网络上行 / 下行速率（可在设置中切换帧率显示）")
        lay.addWidget(self.stats_widget)

        self.account_btn = _AccountChipWidget(self)
        self.account_btn.clicked.connect(self._on_account_clicked)
        a_lay = QHBoxLayout(self.account_btn)
        a_lay.setContentsMargins(dp(6), dp(2), dp(8), dp(2))
        a_lay.setSpacing(dp(6))

        self.avatar_label = QLabel(self.account_btn)
        self.avatar_label.setFixedSize(dp(24), dp(24))
        self.avatar_label.setAlignment(Qt.AlignCenter)
        self._set_default_avatar()
        a_lay.addWidget(self.avatar_label)

        self.user_name_label = QLabel("登录账号", self.account_btn)
        self.user_name_label.setFont(make_font("button", px=13))
        self.user_name_label.setStyleSheet(f"color: {COLORS['text_regular']};")
        self.user_name_label.setMaximumWidth(dp(108))
        a_lay.addWidget(self.user_name_label)

        self.vip_badge = StatusPill("大会员", tone="pink", parent=self.account_btn)
        self.vip_badge.setVisible(False)
        a_lay.addWidget(self.vip_badge)

        self.account_caret = QLabel(self.account_btn)
        self.account_caret.setPixmap(svg_pixmap("chevron_down", size=12, color=COLORS["text_muted"]))
        self.account_caret.setVisible(False)
        a_lay.addWidget(self.account_caret)

        lay.addWidget(self.account_btn)

        btn_sz = dp(30)
        self.min_btn = QPushButton("", self)
        self.min_btn.setObjectName("winCtrlBtn")
        self.min_btn.setFixedSize(btn_sz, btn_sz)
        self.min_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.min_btn.setIcon(svg_icon("minus", size=14, color=COLORS["text_secondary"]))
        self.min_btn.setIconSize(QSize(dp(14), dp(14)))
        self.min_btn.setToolTip("最小化")
        self.min_btn.clicked.connect(self.minimizeClicked.emit)
        lay.addWidget(self.min_btn)

        self.max_btn = QPushButton("", self)
        self.max_btn.setObjectName("winCtrlBtn")
        self.max_btn.setFixedSize(btn_sz, btn_sz)
        self.max_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.max_btn.setIcon(svg_icon("maximize", size=13, color=COLORS["text_secondary"]))
        self.max_btn.setIconSize(QSize(dp(13), dp(13)))
        self.max_btn.setToolTip("最大化")
        self.max_btn.clicked.connect(self.maximizeClicked.emit)
        lay.addWidget(self.max_btn)

        self.close_btn = WindowCloseButton(size=30, icon_size=14, parent=self)
        self.close_btn.clicked.connect(self.closeClicked.emit)
        lay.addWidget(self.close_btn)

    def refresh_logo(self):
        pm = QPixmap()
        try:
            from icon_manager import get_app_icon_pixmap
            pm = get_app_icon_pixmap(self._config, dp(20), dp(20))
        except Exception:
            pass
        if pm is not None and not pm.isNull():
            self.logo_label.setPixmap(pm)
        else:
            self.logo_label.setPixmap(svg_pixmap("play_circle", size=20, color=COLORS["brand"]))

    def _set_default_avatar(self):
        self.avatar_label.setStyleSheet(
            f"background-color: {COLORS['brand_soft']}; border-radius: {dp(12)}px;"
        )
        self.avatar_label.setPixmap(svg_pixmap("user", size=14, color=COLORS["brand"]))

    def set_avatar_pixmap(self, pm):
        if pm is None or pm.isNull():
            self._set_default_avatar()
            return
        self.avatar_label.setStyleSheet("background: transparent;")
        self.avatar_label.setPixmap(make_rounded_pixmap(pm, dp(24), dp(24), radius=dp(12), cover_crop=True))

    def set_login_state(self, logged_in, uname="", is_vip=False):
        self._logged_in = bool(logged_in)
        if self._logged_in:
            self.user_name_label.setText(uname or "B站用户")
            self.user_name_label.setStyleSheet(f"color: {COLORS['text_primary']};")
            self.vip_badge.setVisible(bool(is_vip))
            self.account_caret.setVisible(True)
        else:
            self.user_name_label.setText("登录账号")
            self.user_name_label.setStyleSheet(f"color: {COLORS['text_regular']};")
            self.vip_badge.setVisible(False)
            self.account_caret.setVisible(False)
            self._set_default_avatar()

    def _sync_stats_visibility(self):
        self.stats_widget.setVisible((self._show_speed or self._show_fps) and self.width() >= dp(960))

    def set_show_fps(self, show):
        self._show_fps = bool(show)
        self._fps_wrap.setVisible(self._show_fps)
        self._sync_stats_visibility()

    def set_show_speed(self, show):
        self._show_speed = bool(show)
        for label in (self._up_lbl, self._down_lbl):
            label.parentWidget().setVisible(self._show_speed)
        self._sync_stats_visibility()

    def update_stats(self, fps, up_bps, down_bps):
        if self._show_fps:
            self._fps_lbl.setText(f"{fps} FPS")
        self._up_lbl.setText(format_speed(up_bps))
        self._down_lbl.setText(format_speed(down_bps))

    def sync_max_icon(self, maximized):
        ic = "restore" if maximized else "maximize"
        self.max_btn.setIcon(svg_icon(ic, size=13, color=COLORS["text_secondary"]))
        self.max_btn.setToolTip("还原" if maximized else "最大化")

    def _on_account_clicked(self):
        if self._logged_in:
            pos = self.account_btn.mapToGlobal(QPoint(0, self.account_btn.height() + dp(4)))
            self.accountMenuRequested.emit(pos)
        else:
            self.loginClicked.emit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.author_label.setVisible(self.width() >= dp(1140))
        if hasattr(self, "ver_pill"):
            self.ver_pill.setVisible(self.width() >= dp(780))
        self._sync_stats_visibility()

    def _is_interactive_child(self, pos):
        w = self.childAt(pos)
        while w is not None and w is not self:
            if isinstance(w, (QPushButton, _AccountChipWidget)):
                return True
            w = w.parentWidget()
        return False

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self._is_interactive_child(event.pos()):
            wh = self._win.windowHandle()
            if wh is not None and hasattr(wh, "startSystemMove"):
                if wh.startSystemMove():
                    event.accept()
                    return
            self._drag_pos = event.globalPos() - self._win.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and (event.buttons() & Qt.LeftButton):
            if self._win.isMaximized():
                ratio = event.pos().x() / max(1, self.width())
                self._win.showNormal()
                self.sync_max_icon(False)
                self._drag_pos = QPoint(int(self._win.width() * ratio), event.pos().y())
            self._win.move(event.globalPos() - self._drag_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and not self._is_interactive_child(event.pos()):
            self.maximizeClicked.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)
