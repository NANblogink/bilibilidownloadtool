# -*- coding: utf-8 -*-
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ..components.buttons import ModernButton
from ..components.combo import ModernComboBox
from ..components.inputs import ModernLineEdit, ModernSpinBox
from ..theme import COLORS, SIZES, dp, make_font


class ModernParseBar(QWidget):
    parseRequested = pyqtSignal()
    batchParseRequested = pyqtSignal()

    def __init__(self, initial_url="", parent=None):
        super().__init__(parent)
        self.setObjectName("modernParseBar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        root = QVBoxLayout(self)
        root.setContentsMargins(dp(16), dp(14), dp(16), dp(14))
        root.setSpacing(dp(10))

        row1 = QHBoxLayout()
        row1.setContentsMargins(0, 0, 0, 0)
        row1.setSpacing(dp(10))

        url_lbl = QLabel("视频链接", self)
        url_lbl.setFont(make_font("button", px=13.5))
        url_lbl.setStyleSheet(f"color: {COLORS['text_regular']};")
        url_lbl.setFixedWidth(dp(64))
        self.url_label = url_lbl
        row1.addWidget(url_lbl)

        self.url_edit = ModernLineEdit(
            placeholder="粘贴 B站链接、BV / av / ss / ep 号或 UP 主空间链接，回车开始解析",
            height=SIZES["hero_input_h"],
            parent=self,
        )
        if initial_url:
            self.url_edit.setText(initial_url)
            self.url_edit.setCursorPosition(0)
        self.url_edit.returnPressed.connect(self.parseRequested.emit)
        row1.addWidget(self.url_edit, 1)

        self.parse_btn = ModernButton("解析", role="primary", icon_name="search", height=SIZES["hero_input_h"], parent=self)
        self.parse_btn.setMinimumWidth(dp(92))
        self.parse_btn.clicked.connect(self.parseRequested.emit)
        row1.addWidget(self.parse_btn)

        self.batch_btn = ModernButton("批量解析", role="secondary", icon_name="layers", height=SIZES["hero_input_h"], parent=self)
        self.batch_btn.setMinimumWidth(dp(104))
        self.batch_btn.clicked.connect(self.batchParseRequested.emit)
        row1.addWidget(self.batch_btn)

        self.results_combo = ModernComboBox(parent=self)
        self.results_combo.setFixedWidth(dp(200))
        self.results_combo.setToolTip("切换批量解析结果")
        self.results_combo.hide()
        row1.addWidget(self.results_combo)

        root.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setContentsMargins(0, 0, 0, 0)
        row2.setSpacing(dp(10))

        def _lbl(t, w=None):
            l = QLabel(t, self)
            l.setFont(make_font("caption"))
            l.setStyleSheet(f"color: {COLORS['text_secondary']};")
            if w:
                l.setFixedWidth(dp(w))
            return l

        self.mode_label = _lbl("解析范围", 64)
        row2.addWidget(self.mode_label)

        self.parse_mode_combo = ModernComboBox(parent=self)
        self.parse_mode_combo.addItem("自动（合集 / 分P）", "auto")
        self.parse_mode_combo.addItem("仅当前视频分P", "video_only")
        self.parse_mode_combo.addItem("仅指定单集", "page_only")
        self.parse_mode_combo.addItem("完整合集", "collection")
        self.parse_mode_combo.setFixedWidth(dp(180))
        self.parse_mode_combo.setToolTip(
            "自动：按链接类型智能判断 | 仅当前分P：跳过合集 | 仅指定单集：只解析右侧指定分P | 完整合集：解析全部集数"
        )
        self.parse_mode_combo.currentIndexChanged.connect(self._sync_mode_controls)
        row2.addWidget(self.parse_mode_combo)

        row2.addSpacing(dp(8))
        row2.addWidget(_lbl("指定分P"))

        self.episode_page_spin = ModernSpinBox(0, 99999, special_zero="全部", parent=self)
        self.episode_page_spin.setValue(0)
        self.episode_page_spin.setFixedWidth(dp(88))
        self.episode_page_spin.setToolTip("0 = 全部；输入正整数则仅解析对应分P")
        row2.addWidget(self.episode_page_spin)

        row2.addSpacing(dp(8))
        row2.addWidget(_lbl("集数范围"))

        self.episode_range_edit = ModernLineEdit(placeholder="如 1-5,8,10-12", parent=self)
        self.episode_range_edit.setFixedWidth(dp(186))
        self.episode_range_edit.setToolTip("指定集数范围（如 1-5,8,10-12），留空则解析全部；大合集/番剧解析更快")
        row2.addWidget(self.episode_range_edit)

        row2.addStretch(1)
        root.addLayout(row2)
        self._sync_mode_controls()

    def set_compact(self, compact):
        self.url_label.setVisible(not compact)
        self.mode_label.setVisible(not compact)
        self.results_combo.setFixedWidth(dp(132 if compact else 200))
        self.parse_mode_combo.setFixedWidth(dp(156 if compact else 180))
        self.episode_range_edit.setFixedWidth(dp(120 if compact else 186))

    def _sync_mode_controls(self, _idx=0):
        mode = self.parse_mode_combo.currentData()
        if mode == "page_only":
            self.episode_page_spin.setEnabled(True)
            self.episode_range_edit.setEnabled(False)
        elif mode == "video_only":
            self.episode_page_spin.setEnabled(True)
            self.episode_range_edit.setEnabled(True)
        else:
            self.episode_page_spin.setEnabled(True)
            self.episode_range_edit.setEnabled(True)

    def set_parsing(self, parsing, batch=False):
        self.parse_btn.set_loading(parsing, "解析中...")
        self.batch_btn.setEnabled(not parsing or batch)
        self.batch_btn.setText("停止批量解析" if batch else "批量解析")
        self.url_edit.setEnabled(not parsing)

    def url(self):
        return self.url_edit.text().strip()

    def set_url(self, text):
        self.url_edit.setText(text or "")
        self.url_edit.setCursorPosition(0)

    def parse_mode(self):
        return self.parse_mode_combo.currentData() or "auto"

    def episode_page(self):
        return int(self.episode_page_spin.value())

    def episode_range(self):
        return self.episode_range_edit.text().strip()
