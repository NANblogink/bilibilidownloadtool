# -*- coding: utf-8 -*-
from .main_window import ModernMainWindow
from .theme import COLORS, FONTS, RADIUS, SIZES, SPACING, apply_modern_theme, init_scale


def is_modern_theme(config):
    return bool(config and config.get_app_setting("theme", "style-classic") == "community-modern")


def create_main_window(config, task_manager=None, download_manager=None, switch_ui_callback=None):
    return ModernMainWindow(
        config=config,
        task_manager=task_manager,
        download_manager=download_manager,
        switch_ui_callback=switch_ui_callback,
    )


__all__ = [
    "is_modern_theme",
    "ModernMainWindow",
    "create_main_window",
    "COLORS",
    "FONTS",
    "RADIUS",
    "SIZES",
    "SPACING",
    "apply_modern_theme",
    "init_scale",
]
