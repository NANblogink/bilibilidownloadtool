# -*- coding: utf-8 -*-
import os
import re
import sys
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFont, QFontDatabase
from PyQt5.QtWidgets import QApplication

COLORS = {
    "bg": "#F5F7FA",
    "sidebar_bg": "#FFFFFF",
    "card_bg": "#FFFFFF",
    "surface_alt": "#F8FAFC",
    "brand": "#1677FF",
    "brand_hover": "#4096FF",
    "brand_active": "#0958D9",
    "brand_soft": "#E8F3FF",
    "brand_tint": "#F0F7FF",
    "brand_border": "#91CAFF",
    "bili_pink": "#FB7299",
    "bili_pink_soft": "#FFF0F5",
    "text_primary": "#1D2939",
    "text_regular": "#344054",
    "text_secondary": "#667085",
    "text_muted": "#8492A6",
    "text_on_brand": "#FFFFFF",
    "border": "#E4E7EC",
    "border_strong": "#D0D5DD",
    "divider": "#EEF1F5",
    "success": "#16A34A",
    "success_soft": "#ECFDF3",
    "success_border": "#ABEFC6",
    "warning": "#D97706",
    "warning_soft": "#FFFAEB",
    "warning_border": "#FEDF89",
    "danger": "#DC2626",
    "danger_hover": "#B91C1C",
    "danger_soft": "#FEF2F2",
    "danger_border": "#FECACA",
    "disabled_bg": "#F2F4F7",
    "disabled_text": "#98A2B3",
    "primary_disabled_bg": "#E8EFF9",
    "primary_disabled_border": "#D3E2F7",
    "primary_disabled_text": "#62758F",
    "hover_bg": "#F2F4F7",
    "pressed_bg": "#E4E7EC",
    "shadow": "rgba(16, 24, 40, 0.08)",
}

SPACING = {
    "xs": 4,
    "sm": 8,
    "md": 12,
    "lg": 16,
    "xl": 20,
    "xxl": 24,
}

RADIUS = {
    "sm": 6,
    "md": 8,
    "card": 12,
    "dialog": 14,
    "pill": 999,
}

SIZES = {
    "btn_h": 36,
    "btn_primary_h": 38,
    "btn_compact_h": 30,
    "input_h": 36,
    "hero_input_h": 40,
    "combo_h": 36,
    "nav_item_h": 40,
    "sidebar_w": 216,
    "titlebar_h": 44,
    "table_row_h": 42,
    "icon_sm": 16,
    "icon_md": 18,
    "icon_lg": 20,
}

FONTS = {
    "page_title": (20, QFont.DemiBold),
    "section_title": (16, QFont.DemiBold),
    "card_title": (15, QFont.DemiBold),
    "body": (14, QFont.Normal),
    "input": (14, QFont.Normal),
    "button": (14, QFont.Medium),
    "nav": (14, QFont.Medium),
    "caption": (13, QFont.Normal),
    "small": (12, QFont.Normal),
}

_SCALE = 1.0
_ANIMATIONS_ENABLED = True


def init_scale(config=None):
    global _SCALE, _ANIMATIONS_ENABLED
    custom = None
    if config is not None:
        try:
            v = config.get_app_setting("custom_ui_scale", 0)
            if v and float(v) >= 0.75:
                custom = min(1.6, max(0.75, float(v)))
        except Exception:
            pass
        try:
            _ANIMATIONS_ENABLED = bool(config.get_app_setting("modern_animations", True))
        except Exception:
            _ANIMATIONS_ENABLED = True
    if custom is not None:
        _SCALE = custom
        return _SCALE
    try:
        app = QApplication.instance()
        screen = app.primaryScreen() if app else None
        if screen is not None:
            # Qt already scales logical coordinates, so damp the extra DPI adjustment.
            dpi = float(screen.logicalDotsPerInch() or 96.0)
            if dpi > 110.0:
                _SCALE = max(0.95, min(1.35, (dpi / 96.0) ** 0.45))
            else:
                _SCALE = 1.0
            return _SCALE
    except Exception:
        pass
    _SCALE = 1.0
    return _SCALE


def get_scale():
    return _SCALE


def animations_enabled():
    if not _ANIMATIONS_ENABLED:
        return False
    if sys.platform == "win32":
        try:
            import ctypes
            val = ctypes.c_int(1)
            ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(val), 0)
            if val.value == 0:
                return False
        except Exception:
            pass
    return True


def set_animations_enabled(enabled):
    global _ANIMATIONS_ENABLED
    _ANIMATIONS_ENABLED = bool(enabled)


def dp(value):
    v = int(round(value * _SCALE))
    if value > 0:
        return max(1, v)
    if value < 0:
        return min(-1, v)
    return 0


def scale_qss(qss):
    """Scale px values in QSS safely: 0px stays 0px, positive px clamps to >=1px."""
    if _SCALE == 1.0:
        return qss

    def _repl(m):
        raw = int(m.group(1))
        if raw == 0:
            return "0px"
        return f"{max(1, int(round(raw * _SCALE)))}px"

    return re.sub(r"(\d+)px", _repl, qss)


def font_family():
    if sys.platform == "win32":
        return "Microsoft YaHei UI"
    if sys.platform == "darwin":
        return "PingFang SC"
    return "Noto Sans CJK SC"


def font_stack_css():
    return '"Microsoft YaHei UI", "Segoe UI", "Microsoft YaHei", "PingFang SC", sans-serif'


def make_font(role="body", px=None, weight=None, mono=False):
    default_px, default_w = FONTS.get(role, FONTS["body"])
    size_px = dp(px if px is not None else default_px)
    w = weight if weight is not None else default_w
    fam = "Cascadia Code" if mono else font_family()
    f = QFont(fam)
    if mono and f.family() != fam:
        f = QFont("Consolas")
    f.setPixelSize(max(10, size_px))
    f.setWeight(w)
    return f


def color(name):
    return QColor(COLORS.get(name, name))


# Scope these styles to #modernRoot to keep the classic UI unchanged.
def build_modern_qss():
    c = COLORS
    ff = font_stack_css()
    qss = f"""
    QWidget#modernRoot, QDialog#modernRoot, QMainWindow#modernRoot {{
        background-color: {c["bg"]};
        color: {c["text_primary"]};
        font-family: {ff};
        font-size: 14px;
    }}
    QWidget#modernRoot QWidget {{
        font-family: {ff};
    }}
    QWidget#modernRoot QLabel {{
        background: transparent;
        color: {c["text_regular"]};
    }}
    QWidget#modernRoot QToolTip {{
        background-color: {c["text_primary"]};
        color: #FFFFFF;
        border: 1px solid #344054;
        border-radius: 6px;
        padding: 6px 10px;
        font-size: 12px;
    }}

    QWidget#modernCard {{
        background-color: {c["card_bg"]};
        border: 1px solid {c["border"]};
        border-radius: 12px;
    }}
    QWidget#modernSubCard {{
        background-color: {c["surface_alt"]};
        border: 1px solid {c["divider"]};
        border-radius: 10px;
    }}
    QWidget#modernTitleBar {{
        background-color: {c["sidebar_bg"]};
        border-bottom: 1px solid {c["divider"]};
    }}
    QWidget#modernSidebar {{
        background-color: {c["sidebar_bg"]};
        border-right: 1px solid {c["divider"]};
    }}
    QWidget#modernNavFooter {{
        background-color: {c["sidebar_bg"]};
        border-top: 1px solid {c["divider"]};
    }}
    QWidget#modernWorkspace {{
        background-color: {c["bg"]};
    }}
    QWidget#modernActionBar {{
        background-color: {c["card_bg"]};
        border-top: 1px solid {c["border"]};
    }}
    QWidget#modernParseBar {{
        background-color: {c["card_bg"]};
        border: 1px solid {c["border"]};
        border-radius: 12px;
    }}

    QWidget#modernRoot QLineEdit,
    QWidget#modernRoot QPlainTextEdit,
    QWidget#modernRoot QTextEdit {{
        background-color: #FFFFFF;
        color: {c["text_primary"]};
        border: 1px solid {c["border"]};
        border-radius: 8px;
        padding: 6px 12px;
        font-size: 14px;
        selection-background-color: {c["brand_soft"]};
        selection-color: {c["brand"]};
    }}
    QWidget#modernRoot QLineEdit:hover,
    QWidget#modernRoot QPlainTextEdit:hover,
    QWidget#modernRoot QTextEdit:hover {{
        border-color: {c["brand_border"]};
    }}
    QWidget#modernRoot QLineEdit:focus,
    QWidget#modernRoot QPlainTextEdit:focus,
    QWidget#modernRoot QTextEdit:focus {{
        border: 1.5px solid {c["brand"]};
        background-color: #FFFFFF;
    }}
    QWidget#modernRoot QLineEdit:disabled,
    QWidget#modernRoot QPlainTextEdit:disabled,
    QWidget#modernRoot QTextEdit:disabled {{
        background-color: {c["disabled_bg"]};
        color: {c["disabled_text"]};
        border-color: {c["divider"]};
    }}
    QWidget#modernRoot QLineEdit[compact="true"] {{
        padding: 3px 10px;
        border-radius: 6px;
        font-size: 13px;
    }}

    QWidget#modernRoot QSpinBox,
    QWidget#modernRoot QDoubleSpinBox {{
        background-color: #FFFFFF;
        color: {c["text_primary"]};
        border: 1px solid {c["border"]};
        border-radius: 8px;
        padding: 5px 10px;
        font-size: 14px;
        selection-background-color: {c["brand_soft"]};
        selection-color: {c["brand"]};
    }}
    QWidget#modernRoot QSpinBox:hover,
    QWidget#modernRoot QDoubleSpinBox:hover {{
        border-color: {c["brand_border"]};
    }}
    QWidget#modernRoot QSpinBox:focus,
    QWidget#modernRoot QDoubleSpinBox:focus {{
        border: 1.5px solid {c["brand"]};
    }}
    QWidget#modernRoot QSpinBox:disabled,
    QWidget#modernRoot QDoubleSpinBox:disabled {{
        background-color: {c["disabled_bg"]};
        color: {c["disabled_text"]};
        border-color: {c["divider"]};
    }}

    QWidget#modernRoot QPushButton {{
        background-color: #FFFFFF;
        color: {c["text_regular"]};
        border: 1px solid {c["border"]};
        border-radius: 8px;
        padding: 6px 14px;
        font-size: 14px;
        font-weight: 500;
    }}
    QWidget#modernRoot QPushButton:hover {{
        background-color: {c["surface_alt"]};
        border-color: {c["brand_border"]};
        color: {c["brand"]};
    }}
    QWidget#modernRoot QPushButton:pressed {{
        background-color: {c["brand_soft"]};
        border-color: {c["brand"]};
        color: {c["brand_active"]};
    }}
    QWidget#modernRoot QPushButton:disabled {{
        background-color: {c["disabled_bg"]};
        color: {c["disabled_text"]};
        border-color: {c["divider"]};
    }}
    QWidget#modernRoot QPushButton:focus {{
        outline: none;
    }}

    QWidget#modernRoot QPushButton[role="primary"] {{
        background-color: {c["brand"]};
        color: #FFFFFF;
        border: 1px solid {c["brand"]};
        font-weight: 500;
    }}
    QWidget#modernRoot QPushButton[role="primary"]:hover {{
        background-color: {c["brand_hover"]};
        border-color: {c["brand_hover"]};
        color: #FFFFFF;
    }}
    QWidget#modernRoot QPushButton[role="primary"]:pressed {{
        background-color: {c["brand_active"]};
        border-color: {c["brand_active"]};
        color: #FFFFFF;
    }}
    QWidget#modernRoot QPushButton[role="primary"]:disabled {{
        background-color: {c["primary_disabled_bg"]};
        border-color: {c["primary_disabled_border"]};
        color: {c["primary_disabled_text"]};
    }}
    QWidget#modernRoot QPushButton[role="primary"][loading="true"]:disabled {{
        background-color: {c["brand"]};
        border-color: {c["brand"]};
        color: #FFFFFF;
    }}

    QWidget#modernRoot QPushButton[role="secondary"] {{
        background-color: #FFFFFF;
        color: {c["text_regular"]};
        border: 1px solid {c["border_strong"]};
    }}
    QWidget#modernRoot QPushButton[role="secondary"]:hover {{
        background-color: {c["brand_tint"]};
        border-color: {c["brand"]};
        color: {c["brand"]};
    }}
    QWidget#modernRoot QPushButton[role="secondary"]:pressed {{
        background-color: {c["brand_soft"]};
        color: {c["brand_active"]};
    }}
    QWidget#modernRoot QPushButton[role="secondary"]:disabled {{
        background-color: {c["disabled_bg"]};
        color: {c["disabled_text"]};
        border-color: {c["divider"]};
    }}

    QWidget#modernRoot QPushButton[role="subtle"] {{
        background-color: {c["surface_alt"]};
        color: {c["text_regular"]};
        border: 1px solid {c["divider"]};
    }}
    QWidget#modernRoot QPushButton[role="subtle"]:hover {{
        background-color: {c["brand_soft"]};
        border-color: {c["brand_border"]};
        color: {c["brand"]};
    }}
    QWidget#modernRoot QPushButton[role="subtle"]:disabled {{
        background-color: {c["disabled_bg"]};
        color: {c["disabled_text"]};
        border-color: {c["divider"]};
    }}

    QWidget#modernRoot QPushButton[role="text"] {{
        background-color: transparent;
        color: {c["text_secondary"]};
        border: 1px solid transparent;
        padding: 4px 10px;
    }}
    QWidget#modernRoot QPushButton[role="text"]:hover {{
        background-color: {c["hover_bg"]};
        color: {c["brand"]};
    }}
    QWidget#modernRoot QPushButton[role="text"]:pressed {{
        background-color: {c["brand_soft"]};
        color: {c["brand_active"]};
    }}
    QWidget#modernRoot QPushButton[role="text"]:disabled {{
        background-color: transparent;
        color: {c["disabled_text"]};
        border-color: transparent;
    }}

    QWidget#modernRoot QPushButton[role="danger"] {{
        background-color: #FFFFFF;
        color: {c["danger"]};
        border: 1px solid {c["danger_border"]};
    }}
    QWidget#modernRoot QPushButton[role="danger"]:hover {{
        background-color: {c["danger"]};
        color: #FFFFFF;
        border-color: {c["danger"]};
    }}
    QWidget#modernRoot QPushButton[role="danger"]:pressed {{
        background-color: {c["danger_hover"]};
        color: #FFFFFF;
        border-color: {c["danger_hover"]};
    }}
    QWidget#modernRoot QPushButton[role="danger"]:disabled {{
        background-color: {c["disabled_bg"]};
        color: {c["disabled_text"]};
        border-color: {c["divider"]};
    }}

    QWidget#modernRoot QPushButton[role="danger-solid"] {{
        background-color: {c["danger"]};
        color: #FFFFFF;
        border: 1px solid {c["danger"]};
    }}
    QWidget#modernRoot QPushButton[role="danger-solid"]:hover {{
        background-color: {c["danger_hover"]};
        border-color: {c["danger_hover"]};
    }}
    QWidget#modernRoot QPushButton[role="danger-solid"]:disabled {{
        background-color: {c["disabled_bg"]};
        color: {c["disabled_text"]};
        border-color: {c["divider"]};
    }}

    QWidget#modernRoot QPushButton[role="icon"] {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 4px;
    }}
    QWidget#modernRoot QPushButton[role="icon"]:hover {{
        background-color: {c["hover_bg"]};
    }}
    QWidget#modernRoot QPushButton[role="icon"]:disabled {{
        background-color: transparent;
        border-color: transparent;
    }}
    }}
    QWidget#modernRoot QPushButton[role="icon"]:pressed {{
        background-color: {c["pressed_bg"]};
    }}

    QWidget#modernRoot QPushButton[compact="true"] {{
        padding: 3px 10px;
        border-radius: 6px;
        font-size: 13px;
    }}

    QWidget#modernRoot QPushButton#winCtrlBtn {{
        background: transparent;
        border: none;
        border-radius: 6px;
        padding: 0px;
    }}
    QWidget#modernRoot QPushButton#winCtrlBtn:hover {{
        background-color: {c["hover_bg"]};
    }}
    QWidget#modernRoot QPushButton#winCloseBtn {{
        background: transparent;
        border: none;
        border-radius: 6px;
        padding: 0px;
    }}
    QWidget#modernRoot QPushButton#winCloseBtn:hover {{
        background-color: {c["danger"]};
    }}

    QWidget#modernRoot QScrollArea {{
        border: none;
        background: transparent;
    }}
    QWidget#modernRoot QScrollArea > QWidget > QWidget {{
        background: transparent;
    }}

    QWidget#modernRoot QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 2px 1px 2px 1px;
    }}
    QWidget#modernRoot QScrollBar::handle:vertical {{
        background: #CBD5E1;
        border-radius: 3px;
        min-height: 28px;
    }}
    QWidget#modernRoot QScrollBar::handle:vertical:hover {{
        background: #94A3B8;
    }}
    QWidget#modernRoot QScrollBar:horizontal {{
        background: transparent;
        height: 8px;
        margin: 1px 2px 1px 2px;
    }}
    QWidget#modernRoot QScrollBar::handle:horizontal {{
        background: #CBD5E1;
        border-radius: 3px;
        min-width: 28px;
    }}
    QWidget#modernRoot QScrollBar::handle:horizontal:hover {{
        background: #94A3B8;
    }}
    QWidget#modernRoot QScrollBar::add-line,
    QWidget#modernRoot QScrollBar::sub-line,
    QWidget#modernRoot QScrollBar::add-page,
    QWidget#modernRoot QScrollBar::sub-page {{
        width: 0px;
        height: 0px;
        background: transparent;
    }}

    QWidget#modernRoot QListWidget,
    QWidget#modernRoot QTreeWidget,
    QWidget#modernRoot QTableWidget,
    QWidget#modernRoot QTableView {{
        background-color: #FFFFFF;
        border: 1px solid {c["border"]};
        border-radius: 10px;
        outline: none;
        gridline-color: {c["divider"]};
        selection-background-color: {c["brand_soft"]};
        selection-color: {c["brand"]};
    }}
    QWidget#modernRoot QListWidget::item {{
        padding: 8px 12px;
        border-radius: 6px;
        color: {c["text_regular"]};
    }}
    QWidget#modernRoot QListWidget::item:hover {{
        background-color: {c["surface_alt"]};
    }}
    QWidget#modernRoot QListWidget::item:selected {{
        background-color: {c["brand_soft"]};
        color: {c["brand"]};
    }}
    QWidget#modernRoot QTableWidget::item,
    QWidget#modernRoot QTableView::item {{
        padding: 6px 10px;
        border-bottom: 1px solid {c["divider"]};
        color: {c["text_regular"]};
    }}
    QWidget#modernRoot QTableWidget::item:selected,
    QWidget#modernRoot QTableView::item:selected {{
        background-color: {c["brand_soft"]};
        color: {c["brand"]};
    }}
    QWidget#modernRoot QHeaderView::section {{
        background-color: {c["surface_alt"]};
        color: {c["text_secondary"]};
        border: none;
        border-bottom: 1px solid {c["border"]};
        padding: 8px 10px;
        font-size: 13px;
        font-weight: 600;
    }}

    QWidget#modernRoot QSplitter::handle {{
        background-color: transparent;
    }}
    QWidget#modernRoot QSplitter::handle:hover {{
        background-color: {c["brand_border"]};
        border-radius: 2px;
    }}

    QWidget#modernRoot QProgressBar {{
        border: none;
        border-radius: 3px;
        background-color: {c["divider"]};
        color: transparent;
        min-height: 6px;
        max-height: 6px;
    }}
    QWidget#modernRoot QProgressBar::chunk {{
        border-radius: 3px;
        background-color: {c["brand"]};
    }}

    QWidget#modernRoot QSlider::groove:horizontal {{
        height: 4px;
        background: {c["border"]};
        border-radius: 2px;
    }}
    QWidget#modernRoot QSlider::sub-page:horizontal {{
        background: {c["brand"]};
        border-radius: 2px;
    }}
    QWidget#modernRoot QSlider::handle:horizontal {{
        background: #FFFFFF;
        border: 2px solid {c["brand"]};
        width: 14px;
        height: 14px;
        margin: -6px 0;
        border-radius: 8px;
    }}
    QWidget#modernRoot QSlider::handle:horizontal:hover {{
        background: {c["brand_soft"]};
    }}
    """
    return scale_qss(qss)


def apply_modern_theme(widget):
    widget.setObjectName("modernRoot")
    widget.setAttribute(Qt.WA_StyledBackground, True)
    widget.setStyleSheet(build_modern_qss())
