# -*- coding: utf-8 -*-
import os
import subprocess
import sys
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QHBoxLayout, QLabel, QVBoxLayout

from ..adapters.media_helpers import resolve_media_tool
from ..components.buttons import ModernButton
from ..components.cards import ModernCard, StatusPill
from ..components.inputs import ModernLineEdit
from ..components.window_chrome import ModernDialogBase
from ..theme import COLORS, dp, make_font


class ModernStreamPlayerDialog(ModernDialogBase):
    def __init__(self, stream_url="", title="直播流播放器", refresher=None, parent=None):
        super().__init__(title=title, icon_name="play_circle", resizable=False, parent=parent)
        self._stream_url = stream_url
        self._refresher = refresher
        self._proc = None
        self.setFixedWidth(dp(540))

        card = ModernCard(padding=14, spacing=8, subtle=True, parent=self.body_widget)
        cl = card.content_layout()
        top = QHBoxLayout()
        lbl = QLabel("播放引擎状态", card)
        lbl.setFont(make_font("button", px=13.5))
        lbl.setStyleSheet(f"color: {COLORS['text_primary']};")
        self.status_pill = StatusPill("就绪", tone="neutral", parent=card)
        top.addWidget(lbl, 1)
        top.addWidget(self.status_pill)
        cl.addLayout(top)

        self.url_edit = ModernLineEdit(placeholder="流地址...", parent=card)
        self.url_edit.setText(stream_url)
        cl.addWidget(self.url_edit)
        self.body_layout.addWidget(card)

        fl = self.show_footer()
        copy_btn = ModernButton("复制地址", role="secondary", icon_name="copy", parent=self.footer_widget)
        copy_btn.clicked.connect(lambda: QApplication.clipboard().setText(self.url_edit.text().strip()))
        fl.addWidget(copy_btn)
        fl.addStretch(1)

        self.stop_btn = ModernButton("停止播放", role="danger", icon_name="stop", parent=self.footer_widget)
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop)
        fl.addWidget(self.stop_btn)

        self.play_btn = ModernButton("启动播放器", role="primary", icon_name="play", parent=self.footer_widget)
        self.play_btn.clicked.connect(self._play)
        fl.addWidget(self.play_btn)

        self.adjustSize()

    def _play(self):
        url = self.url_edit.text().strip()
        if not url:
            return
        self._stop()
        mpv = resolve_media_tool("mpv")
        ffplay = resolve_media_tool("ffplay")
        if mpv:
            cmd = [
                mpv,
                f"--referrer=https://live.bilibili.com/",
                "--user-agent=Mozilla/5.0",
                "--title=" + self.windowTitle(),
                url,
            ]
            engine = "MPV"
        elif ffplay:
            cmd = [ffplay, "-headers", "Referer: https://live.bilibili.com/\r\n", url]
            engine = "FFplay"
        else:
            self.status_pill.setText("未找到 MPV / FFplay")
            self.status_pill.set_tone("danger")
            return
        try:
            self._proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0,
            )
            self.status_pill.setText(f"{engine} 播放中")
            self.status_pill.set_tone("success")
            self.stop_btn.setEnabled(True)
        except Exception:
            self.status_pill.setText("启动失败")
            self.status_pill.set_tone("danger")

    def _stop(self):
        if self._proc is not None:
            try:
                self._proc.terminate()
            except Exception:
                pass
            self._proc = None
        self.stop_btn.setEnabled(False)
        self.status_pill.setText("已停止")
        self.status_pill.set_tone("neutral")

    def closeEvent(self, event):
        self._stop()
        super().closeEvent(event)
