# -*- coding: utf-8 -*-
import io
import threading
from PyQt5 import sip
from PyQt5.QtCore import QEvent, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QCursor, QImage, QPixmap
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..adapters.media_helpers import make_rounded_pixmap
from ..animations import AnimatedPageStack, AnimationConfig
from ..components.buttons import ModernButton
from ..components.cards import Divider, ModernCard, StatusPill
from ..components.combo import ModernComboBox
from ..components.inputs import ModernLineEdit
from ..components.segmented import ModernSubTabs
from ..components.window_chrome import ModernDialogBase
from ..icons import svg_icon, svg_pixmap
from ..theme import COLORS, dp, make_font
from .common_dialogs import ask_confirm


class _SecretLineEdit(QWidget):
    textChanged = pyqtSignal(str)
    returnPressed = pyqtSignal()

    def __init__(self, placeholder="", height=38, parent=None):
        super().__init__(parent)
        self._hovered = False
        self._focused = False
        self._revealed = False
        self._h = dp(height)

        self.setObjectName("modernSecretWrap")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(self._h)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(dp(12), 0, dp(6), 0)
        lay.setSpacing(dp(6))

        self.edit = QLineEdit(self)
        self.edit.setPlaceholderText(placeholder)
        self.edit.setEchoMode(QLineEdit.Password)
        self.edit.setFont(make_font("input"))
        self.edit.setStyleSheet(
            "QLineEdit { border: none; background: transparent; padding: 0px; }"
            "QLineEdit:focus { border: none; }"
        )
        self.edit.textChanged.connect(self.textChanged.emit)
        self.edit.returnPressed.connect(self.returnPressed.emit)
        self.edit.installEventFilter(self)
        lay.addWidget(self.edit, 1)

        self.toggle_btn = QPushButton("", self)
        self.toggle_btn.setProperty("role", "icon")
        self.toggle_btn.setFixedSize(dp(26), dp(26))
        self.toggle_btn.setFocusPolicy(Qt.NoFocus)
        self.toggle_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.toggle_btn.setToolTip("显示内容")
        self.toggle_btn.clicked.connect(self._toggle_reveal)
        lay.addWidget(self.toggle_btn)

        self._sync_eye_icon()
        self._apply_border()

    def _sync_eye_icon(self):
        ic = "eye_off" if self._revealed else "eye"
        self.toggle_btn.setIcon(svg_icon(ic, size=15, color=COLORS["text_secondary"]))
        self.toggle_btn.setIconSize(QSize(dp(15), dp(15)))
        self.toggle_btn.setToolTip("隐藏内容" if self._revealed else "显示内容")

    def _toggle_reveal(self):
        self._revealed = not self._revealed
        self.edit.setEchoMode(QLineEdit.Normal if self._revealed else QLineEdit.Password)
        self._sync_eye_icon()

    def _apply_border(self):
        if not self.isEnabled():
            bg, bd, bw = COLORS["disabled_bg"], COLORS["divider"], 1
        elif self._focused:
            bg, bd, bw = "#FFFFFF", COLORS["brand"], 1.5
        elif self._hovered:
            bg, bd, bw = "#FFFFFF", COLORS["brand_border"], 1
        else:
            bg, bd, bw = "#FFFFFF", COLORS["border"], 1
        self.setStyleSheet(
            f"QWidget#modernSecretWrap {{ background-color: {bg}; border: {bw}px solid {bd}; border-radius: {dp(8)}px; }}"
        )

    def eventFilter(self, obj, event):
        if obj is self.edit:
            t = event.type()
            if t == QEvent.FocusIn:
                self._focused = True
                self._apply_border()
            elif t == QEvent.FocusOut:
                self._focused = False
                self._apply_border()
        return super().eventFilter(obj, event)

    def enterEvent(self, event):
        self._hovered = True
        self._apply_border()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self._apply_border()
        super().leaveEvent(event)

    def text(self):
        return self.edit.text()

    def setText(self, text):
        self.edit.setText(text)

    def clear(self):
        self.edit.clear()

    def setEchoMode(self, mode):
        self._revealed = mode == QLineEdit.Normal
        self.edit.setEchoMode(mode)
        self._sync_eye_icon()

    def setEnabled(self, enabled):
        super().setEnabled(enabled)
        self.edit.setEnabled(enabled)
        self.toggle_btn.setEnabled(enabled)
        self._apply_border()


def _build_note_card(icon_name, title, lines, parent):
    card = ModernCard(padding=12, spacing=6, subtle=True, parent=parent)
    cl = card.content_layout()
    hdr = QHBoxLayout()
    hdr.setContentsMargins(0, 0, 0, 0)
    hdr.setSpacing(dp(6))
    ic = QLabel(card)
    ic.setFixedSize(dp(15), dp(15))
    ic.setAlignment(Qt.AlignCenter)
    ic.setPixmap(svg_pixmap(icon_name, size=14, color=COLORS["brand"]))
    t = QLabel(title, card)
    t.setFont(make_font("small", weight=60))
    t.setStyleSheet(f"color: {COLORS['text_primary']};")
    hdr.addWidget(ic)
    hdr.addWidget(t)
    hdr.addStretch(1)
    cl.addLayout(hdr)
    for line in lines:
        lb = QLabel(line, card)
        lb.setFont(make_font("small"))
        lb.setStyleSheet(f"color: {COLORS['text_secondary']};")
        lb.setWordWrap(True)
        cl.addWidget(lb)
    return card


class ModernLoginDialog(ModernDialogBase):
    loginSucceeded = pyqtSignal()
    _qrReady = pyqtSignal(int, dict)
    _qrPollResult = pyqtSignal(int, dict)
    _smsSendResult = pyqtSignal(int, bool, str)
    _actionDone = pyqtSignal(int, bool, str)

    def __init__(self, parser, parent=None):
        super().__init__(title="登录哔哩哔哩账号", icon_name="user", resizable=False, parent=parent)
        self._parser = parser
        self._closed = False
        self._submitting = False
        self._sending_sms = False
        self._qr_gen = 0
        self._poll_pending = None
        self._auth_gen = 0
        self._qr_key = ""
        self._captcha_key = ""

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(2000)
        self._poll_timer.timeout.connect(self._poll_qr)

        self._sms_countdown = 0
        self._sms_timer = QTimer(self)
        self._sms_timer.setInterval(1000)
        self._sms_timer.timeout.connect(self._tick_sms)

        self._qrReady.connect(self._on_qr_ready)
        self._qrPollResult.connect(self._on_qr_poll_result)
        self._smsSendResult.connect(self._on_sms_send_result)
        self._actionDone.connect(self._on_action_done)

        self.setFixedSize(dp(464), dp(468))

        self.body_layout.setContentsMargins(dp(22), dp(12), dp(22), dp(18))
        self.body_layout.setSpacing(dp(12))

        self.tabs = ModernSubTabs(["扫码登录", "短信登录", "密码登录", "Cookie 登录"], parent=self.body_widget)
        self.tabs.currentIndexChanged.connect(self._on_tab_changed)
        self.body_layout.addWidget(self.tabs)

        self.stack = AnimatedPageStack(
            self.body_widget,
            duration=AnimationConfig.LOGIN_TAB_MS,
            orientation="horizontal",
            slide_px=8,
            bg_color=COLORS["card_bg"],
        )
        self.stack.addWidget(self._build_qr_tab())
        self.stack.addWidget(self._build_sms_tab())
        self.stack.addWidget(self._build_pwd_tab())
        self.stack.addWidget(self._build_cookie_tab())
        self.body_layout.addWidget(self.stack, 1)

        self.feedback_lbl = QLabel("", self.body_widget)
        self.feedback_lbl.setFont(make_font("small", px=12.5))
        self.feedback_lbl.setWordWrap(True)
        self.feedback_lbl.setAlignment(Qt.AlignCenter)
        self.feedback_lbl.setVisible(False)
        self.body_layout.addWidget(self.feedback_lbl)

        self._sync_form_buttons()
        self._fetch_qr()

    def _alive(self):
        return (not self._closed) and (not sip.isdeleted(self))

    def _set_feedback(self, msg, tone="info"):
        if not self._alive():
            return
        if not msg:
            self.feedback_lbl.setVisible(False)
            return
        styles = {
            "success": (COLORS["success"], COLORS["success_soft"], COLORS["success_border"]),
            "error": (COLORS["danger"], COLORS["danger_soft"], COLORS["danger_border"]),
            "warning": (COLORS["warning"], COLORS["warning_soft"], COLORS["warning_border"]),
            "info": (COLORS["brand"], COLORS["brand_tint"], COLORS["brand_soft"]),
        }
        fg, bg, bd = styles.get(tone, styles["info"])
        self.feedback_lbl.setStyleSheet(
            f"color: {fg}; background-color: {bg}; border: 1px solid {bd};"
            f" border-radius: {dp(8)}px; padding: {dp(6)}px {dp(10)}px;"
        )
        self.feedback_lbl.setText(str(msg))
        self.feedback_lbl.setVisible(True)

    def _build_qr_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, dp(10), 0, dp(4))
        lay.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        lay.setSpacing(dp(12))

        self.qr_frame = QLabel(w)
        self.qr_frame.setFixedSize(dp(196), dp(196))
        self.qr_frame.setAlignment(Qt.AlignCenter)
        self.qr_frame.setStyleSheet(
            f"background-color: #FFFFFF; border: 1px solid {COLORS['border']}; border-radius: {dp(12)}px;"
        )
        self.qr_frame.setPixmap(svg_pixmap("qrcode", size=44, color=COLORS["text_muted"]))
        lay.addWidget(self.qr_frame, 0, Qt.AlignCenter)

        self.qr_status_pill = StatusPill("正在生成二维码...", tone="neutral", parent=w)
        lay.addWidget(self.qr_status_pill, 0, Qt.AlignCenter)

        hint = QLabel("打开哔哩哔哩手机 App 扫一扫即可安全登录", w)
        hint.setFont(make_font("caption"))
        hint.setStyleSheet(f"color: {COLORS['text_secondary']};")
        hint.setAlignment(Qt.AlignCenter)
        lay.addWidget(hint)

        self.qr_refresh_btn = ModernButton("刷新二维码", role="secondary", icon_name="refresh", compact=True, parent=w)
        self.qr_refresh_btn.clicked.connect(self._fetch_qr)
        lay.addWidget(self.qr_refresh_btn, 0, Qt.AlignCenter)
        lay.addStretch(1)
        return w

    def _build_sms_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(dp(2), dp(14), dp(2), dp(4))
        lay.setSpacing(dp(14))

        row1 = QHBoxLayout()
        row1.setSpacing(dp(8))
        self.cid_combo = ModernComboBox(height=38, parent=w)
        self.cid_combo.setFixedWidth(dp(116))
        for label, cid in (("中国 +86", 86), ("香港 +852", 852), ("澳门 +853", 853), ("台湾 +886", 886), ("美国 +1", 1)):
            self.cid_combo.addItem(label, cid)
        row1.addWidget(self.cid_combo)

        self.phone_input = ModernLineEdit(placeholder="请输入手机号", height=38, parent=w)
        self.phone_input.textChanged.connect(self._sync_form_buttons)
        row1.addWidget(self.phone_input, 1)
        lay.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(dp(8))
        self.sms_code_input = ModernLineEdit(placeholder="请输入 6 位短信验证码", height=38, parent=w)
        self.sms_code_input.textChanged.connect(self._sync_form_buttons)
        self.sms_code_input.returnPressed.connect(self._do_sms_login)
        row2.addWidget(self.sms_code_input, 1)

        self.send_sms_btn = ModernButton("获取验证码", role="secondary", height=38, parent=w)
        self.send_sms_btn.setFixedWidth(dp(116))
        self.send_sms_btn.clicked.connect(self._do_send_sms)
        row2.addWidget(self.send_sms_btn)
        lay.addLayout(row2)

        self.sms_login_btn = ModernButton("短信登录", role="primary", height=41, parent=w)
        self.sms_login_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.sms_login_btn.clicked.connect(self._do_sms_login)
        lay.addWidget(self.sms_login_btn)

        lay.addSpacing(dp(6))
        lay.addWidget(
            _build_note_card(
                "info",
                "短信验证说明",
                [
                    "• 验证码 60 秒内仅可发送一次，请确保手机信号畅通。",
                    "• 若 B站接口触发人机滑块风控，建议切换至「扫码登录」免验证一步完成。",
                ],
                w,
            )
        )
        lay.addStretch(1)
        return w

    def _build_pwd_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(dp(2), dp(14), dp(2), dp(4))
        lay.setSpacing(dp(14))

        self.user_input = ModernLineEdit(placeholder="手机号 / 邮箱", height=38, parent=w)
        self.user_input.textChanged.connect(self._sync_form_buttons)
        lay.addWidget(self.user_input)

        self.pwd_input = _SecretLineEdit(placeholder="请输入密码", height=38, parent=w)
        self.pwd_input.textChanged.connect(self._sync_form_buttons)
        self.pwd_input.returnPressed.connect(self._do_pwd_login)
        lay.addWidget(self.pwd_input)

        self.pwd_login_btn = ModernButton("密码登录", role="primary", height=41, parent=w)
        self.pwd_login_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.pwd_login_btn.clicked.connect(self._do_pwd_login)
        lay.addWidget(self.pwd_login_btn)

        lay.addSpacing(dp(6))
        lay.addWidget(
            _build_note_card(
                "shield",
                "账号安全保护",
                [
                    "• 密码仅使用 B站官方 RSA 公钥加密后直接提交至官方接口。",
                    "• 请妥善保管本地登录凭据，分享日志前请检查敏感信息。",
                ],
                w,
            )
        )
        lay.addStretch(1)
        return w

    def _build_cookie_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(dp(2), dp(14), dp(2), dp(4))
        lay.setSpacing(dp(14))

        self.cookie_input = _SecretLineEdit(placeholder="粘贴包含 SESSDATA 的 Cookie 字符串", height=38, parent=w)
        self.cookie_input.textChanged.connect(self._sync_form_buttons)
        self.cookie_input.returnPressed.connect(self._do_cookie_login)
        lay.addWidget(self.cookie_input)

        self.cookie_login_btn = ModernButton("使用 Cookie 登录", role="primary", icon_name="shield", height=41, parent=w)
        self.cookie_login_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.cookie_login_btn.clicked.connect(self._do_cookie_login)
        lay.addWidget(self.cookie_login_btn)

        lay.addSpacing(dp(6))
        lay.addWidget(
            _build_note_card(
                "key",
                "Cookie 格式与隐私说明",
                [
                    "• 支持从浏览器复制的 key=value; 格式或 JSON 格式 Cookie 文本。",
                    "• 输入框默认掩码显示，可点击右侧眼睛图标核对。",
                ],
                w,
            )
        )
        lay.addStretch(1)
        return w

    def _sync_form_buttons(self):
        if not self._alive():
            return
        phone_ok = len(self.phone_input.text().strip()) >= 6
        code_ok = len(self.sms_code_input.text().strip()) >= 4
        user_ok = bool(self.user_input.text().strip())
        pwd_ok = bool(self.pwd_input.text())
        cookie_ok = len(self.cookie_input.text().strip()) >= 8

        if not self._sending_sms and self._sms_countdown <= 0:
            self.send_sms_btn.setEnabled(phone_ok and not self._submitting)
        if not self.sms_login_btn.is_loading():
            self.sms_login_btn.setEnabled(phone_ok and code_ok and not self._submitting)
        if not self.pwd_login_btn.is_loading():
            self.pwd_login_btn.setEnabled(user_ok and pwd_ok and not self._submitting)
        if not self.cookie_login_btn.is_loading():
            self.cookie_login_btn.setEnabled(cookie_ok and not self._submitting)

    def _on_tab_changed(self, idx):
        self.stack.switch_to(idx, animate=True)
        self._set_feedback("")
        self._sync_form_buttons()
        if idx == 0:
            if not self._qr_key:
                self._fetch_qr()
            elif not self._poll_timer.isActive():
                self._poll_timer.start()
        else:
            self._poll_timer.stop()

    def _fetch_qr(self):
        if not self._alive():
            return
        if self._parser is None:
            self.qr_status_pill.setText("解析器未就绪")
            self.qr_status_pill.set_tone("danger")
            return
        self._poll_timer.stop()
        self._qr_gen += 1
        gen = self._qr_gen
        self._qr_key = ""
        self.qr_frame.setPixmap(svg_pixmap("qrcode", size=44, color=COLORS["text_muted"]))
        self.qr_status_pill.setText("正在生成二维码...")
        self.qr_status_pill.set_tone("neutral")
        self.qr_refresh_btn.setEnabled(False)
        self._set_feedback("")

        def _worker():
            try:
                res = self._parser.get_qrcode()
                payload = res if isinstance(res, dict) else {"success": False, "error": "二维码接口返回异常"}
            except Exception as e:
                payload = {"success": False, "error": str(e)}
            if self._alive():
                self._qrReady.emit(gen, payload)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_qr_ready(self, gen, res):
        if not self._alive() or gen != self._qr_gen:
            return
        self.qr_refresh_btn.setEnabled(True)
        url = res.get("url") or (res.get("data") or {}).get("url") if isinstance(res, dict) else ""
        key = res.get("qrcode_key") or (res.get("data") or {}).get("qrcode_key") if isinstance(res, dict) else ""
        if not url or not key:
            self.qr_status_pill.setText("二维码获取失败")
            self.qr_status_pill.set_tone("danger")
            self._set_feedback(str(res.get("error") or res.get("message") or "请检查网络后点击刷新"), "error")
            return
        self._qr_key = key
        try:
            import qrcode
            img = qrcode.make(url)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            qimg = QImage()
            qimg.loadFromData(buf.getvalue())
            pm = QPixmap.fromImage(qimg).scaled(dp(178), dp(178), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.qr_frame.setPixmap(pm)
        except Exception:
            self.qr_frame.setText("请安装 qrcode 库")
        self.qr_status_pill.setText("等待手机扫码...")
        self.qr_status_pill.set_tone("brand")
        self._set_feedback("")
        if self.tabs.currentIndex() == 0:
            self._poll_timer.start()

    def _poll_qr(self):
        if not self._alive() or not self._qr_key or self._parser is None or not self.isVisible():
            return
        key = self._qr_key
        gen = self._qr_gen
        if self._poll_pending == gen:
            return
        self._poll_pending = gen

        def _worker():
            try:
                res = self._parser.poll_login_status(key)
            except Exception:
                res = {}
            if self._alive():
                self._qrPollResult.emit(gen, res if isinstance(res, dict) else {})

        threading.Thread(target=_worker, daemon=True).start()

    def _on_qr_poll_result(self, gen, res):
        if self._poll_pending == gen:
            self._poll_pending = None
        if not self._alive() or gen != self._qr_gen or not self.isVisible():
            return
        code = res.get("code")
        status = str(res.get("status") or "")
        if res.get("success") or code == 0 or status == "success":
            self._poll_timer.stop()
            self.qr_status_pill.setText("登录成功")
            self.qr_status_pill.set_tone("success")
            self.loginSucceeded.emit()
            self.accept()
        elif code == 86090 or status == "scanned":
            self.qr_status_pill.setText("已扫码，请在手机端确认")
            self.qr_status_pill.set_tone("warning")
        elif code == 86038 or status == "expired":
            self._poll_timer.stop()
            self._qr_key = ""
            self.qr_status_pill.setText("二维码已过期，请点击刷新")
            self.qr_status_pill.set_tone("danger")

    def _do_send_sms(self):
        if self._sending_sms or self._sms_countdown > 0 or self._submitting:
            return
        tel = self.phone_input.text().strip()
        if len(tel) < 6:
            self._set_feedback("请先输入有效手机号", "warning")
            return
        if self._parser is None:
            self._set_feedback("解析器未就绪", "error")
            return
        cid = self.cid_combo.currentData() or 86
        self._sending_sms = True
        self._auth_gen += 1
        gen = self._auth_gen
        self.send_sms_btn.setEnabled(False)
        self.send_sms_btn.setText("发送中...")
        self._set_feedback("正在请求发送验证码...", "info")

        def _worker():
            try:
                cap = self._parser.get_captcha()
                token = (cap or {}).get("token", "")
                res = self._parser.send_sms_code(cid, tel, token, "", "")
                if isinstance(res, dict) and (res.get("success") or res.get("captcha_key")):
                    ck = res.get("captcha_key") or (res.get("data") or {}).get("captcha_key", "")
                    self._captcha_key = ck
                    if self._alive():
                        self._smsSendResult.emit(gen, True, "验证码已发送，请查收短信")
                else:
                    msg = str((res or {}).get("error") or (res or {}).get("message") or "需要人机验证，请使用扫码登录")
                    if self._alive():
                        self._smsSendResult.emit(gen, False, msg)
            except Exception as e:
                if self._alive():
                    self._smsSendResult.emit(gen, False, f"发送失败：{e}")

        threading.Thread(target=_worker, daemon=True).start()

    def _on_sms_send_result(self, gen, ok, msg):
        if not self._alive() or gen != self._auth_gen:
            return
        self._sending_sms = False
        if ok:
            self._sms_countdown = 60
            self.send_sms_btn.setEnabled(False)
            self.send_sms_btn.setText("60s 后重试")
            self._sms_timer.start()
            self._set_feedback(msg, "success")
        else:
            self.send_sms_btn.setText("获取验证码")
            self._set_feedback(msg, "error")
            self._sync_form_buttons()

    def _tick_sms(self):
        if not self._alive():
            self._sms_timer.stop()
            return
        self._sms_countdown -= 1
        if self._sms_countdown <= 0:
            self._sms_timer.stop()
            self._sms_countdown = 0
            self.send_sms_btn.setText("获取验证码")
            self._sync_form_buttons()
        else:
            self.send_sms_btn.setText(f"{self._sms_countdown}s 后重试")

    def _do_sms_login(self):
        if self._submitting:
            return
        tel = self.phone_input.text().strip()
        code = self.sms_code_input.text().strip()
        if not tel or not code:
            self._set_feedback("请输入手机号与短信验证码", "warning")
            return
        if self._parser is None:
            self._set_feedback("解析器未就绪", "error")
            return
        cid = self.cid_combo.currentData() or 86
        self._submitting = True
        self._auth_gen += 1
        gen = self._auth_gen
        self.sms_login_btn.set_loading(True, "正在登录...")
        self._sync_form_buttons()

        def _worker():
            try:
                res = self._parser.login_with_sms(cid, tel, code, self._captcha_key)
                ok = bool(isinstance(res, dict) and res.get("success"))
                msg = "登录成功" if ok else str((res or {}).get("error") or (res or {}).get("message") or "短信登录失败")
            except Exception as e:
                ok, msg = False, str(e)
            if self._alive():
                self._actionDone.emit(gen, ok, msg)

        threading.Thread(target=_worker, daemon=True).start()

    def _do_pwd_login(self):
        if self._submitting:
            return
        u = self.user_input.text().strip()
        p = self.pwd_input.text()
        if not u or not p:
            self._set_feedback("请输入账号与密码", "warning")
            return
        if self._parser is None:
            self._set_feedback("解析器未就绪", "error")
            return
        self._submitting = True
        self._auth_gen += 1
        gen = self._auth_gen
        self.pwd_login_btn.set_loading(True, "正在登录...")
        self._sync_form_buttons()

        def _worker():
            try:
                cap = self._parser.get_captcha()
                token = (cap or {}).get("token", "")
                res = self._parser.login_with_password(u, p, token, "", "")
                ok = bool(isinstance(res, dict) and res.get("success"))
                msg = "登录成功" if ok else str((res or {}).get("error") or (res or {}).get("message") or "账号登录需要人机验证，建议使用扫码登录")
            except Exception as e:
                ok, msg = False, str(e)
            if self._alive():
                self._actionDone.emit(gen, ok, msg)

        threading.Thread(target=_worker, daemon=True).start()

    def _do_cookie_login(self):
        if self._submitting:
            return
        raw = self.cookie_input.text().strip()
        if not raw:
            self._set_feedback("请粘贴有效的 Cookie 字符串", "warning")
            return
        if self._parser is None:
            self._set_feedback("解析器未就绪", "error")
            return
        self._submitting = True
        self._auth_gen += 1
        gen = self._auth_gen
        self.cookie_login_btn.set_loading(True, "正在登录...")
        self._sync_form_buttons()

        def _worker():
            try:
                saved = self._parser.save_cookies(raw)
                if not saved:
                    if self._alive():
                        self._actionDone.emit(gen, False, "Cookie 格式无效，请检查后重试")
                    return
                ok, msg = self._parser.verify_cookie()
                if self._alive():
                    self._actionDone.emit(gen, bool(ok), "登录验证通过" if ok else (msg or "Cookie 已过期或无效"))
            except Exception as e:
                if self._alive():
                    self._actionDone.emit(gen, False, f"验证异常：{e}")

        threading.Thread(target=_worker, daemon=True).start()

    def _on_action_done(self, gen, ok, msg):
        if not self._alive() or gen != self._auth_gen:
            return
        self._submitting = False
        self.sms_login_btn.set_loading(False, restore_enabled=False)
        self.pwd_login_btn.set_loading(False, restore_enabled=False)
        self.cookie_login_btn.set_loading(False, restore_enabled=False)
        self._sync_form_buttons()
        if ok:
            self._set_feedback(msg, "success")
            self.loginSucceeded.emit()
            self.accept()
        else:
            self._set_feedback(msg, "error")

    def _stop_all_async(self):
        self._closed = True
        self._poll_timer.stop()
        self._sms_timer.stop()
        try:
            self.stack._cancel_transition()
        except Exception:
            pass

    def closeEvent(self, event):
        self._stop_all_async()
        super().closeEvent(event)

    def reject(self):
        self._stop_all_async()
        super().reject()

    def accept(self):
        self._stop_all_async()
        super().accept()


class ModernAccountDialog(ModernDialogBase):
    """Account profile & session dialog (never exposes raw cookies/tokens)."""

    logoutRequested = pyqtSignal()
    switchAccountRequested = pyqtSignal()

    def __init__(self, user_info, avatar_pixmap=None, parent=None):
        super().__init__(title="账号信息", icon_name="user", resizable=False, parent=parent)
        self.setFixedWidth(dp(420))

        u = user_info or {}
        top = QHBoxLayout()
        top.setSpacing(dp(14))

        av = QLabel(self.body_widget)
        av.setFixedSize(dp(56), dp(56))
        av.setAlignment(Qt.AlignCenter)
        if avatar_pixmap is not None and not avatar_pixmap.isNull():
            av.setPixmap(make_rounded_pixmap(avatar_pixmap, dp(56), dp(56), radius=dp(28), cover_crop=True))
        else:
            av.setStyleSheet(f"background-color: {COLORS['brand_soft']}; border-radius: {dp(28)}px;")
            av.setPixmap(svg_pixmap("user", size=26, color=COLORS["brand"]))
        top.addWidget(av)

        col = QVBoxLayout()
        col.setSpacing(dp(4))
        name = QLabel(str(u.get("uname") or "B站用户"), self.body_widget)
        name.setFont(make_font("section_title", px=16))
        name.setStyleSheet(f"color: {COLORS['text_primary']};")
        col.addWidget(name)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(dp(6))
        mid = u.get("mid")
        if mid:
            meta_row.addWidget(StatusPill(f"UID {mid}", tone="neutral", parent=self.body_widget))
        lv = (u.get("level_info") or {}).get("current_level")
        if lv is not None:
            meta_row.addWidget(StatusPill(f"LV{lv}", tone="brand", parent=self.body_widget))
        if u.get("vipStatus"):
            meta_row.addWidget(StatusPill("大会员", tone="pink", parent=self.body_widget))
        meta_row.addStretch(1)
        col.addLayout(meta_row)
        top.addLayout(col, 1)
        self.body_layout.addLayout(top)

        self.body_layout.addWidget(Divider(parent=self.body_widget))

        note = QLabel("会话凭据保存在本地，请勿分享 Cookie 或令牌。", self.body_widget)
        note.setFont(make_font("small"))
        note.setStyleSheet(f"color: {COLORS['text_secondary']};")
        note.setWordWrap(True)
        self.body_layout.addWidget(note)

        fl = self.show_footer()
        sw_btn = ModernButton("切换账号", role="secondary", icon_name="refresh", parent=self.footer_widget)
        sw_btn.clicked.connect(self._on_switch)
        fl.addWidget(sw_btn)
        fl.addStretch(1)

        out_btn = ModernButton("退出登录", role="danger", icon_name="logout", parent=self.footer_widget)
        out_btn.clicked.connect(self._on_logout)
        fl.addWidget(out_btn)

    def _on_switch(self):
        self.switchAccountRequested.emit()
        self.accept()

    def _on_logout(self):
        if ask_confirm(
            self,
            "确认退出登录",
            "确定要退出当前 B站账号并清除本地登录态吗？",
            "退出后将无法下载 1080P+ 及大会员专属画质，随时可重新扫码登录。",
            confirm_text="退出登录",
            danger=True,
        ):
            self.logoutRequested.emit()
            self.accept()
