# -*- mode: python ; coding: utf-8 -*-
import os
import sys

from PyInstaller.utils.hooks import collect_dynamic_libs

_SPEC_DIR = os.path.abspath(SPECPATH)
PROJECT_ROOT = _SPEC_DIR

binaries = []
binaries += collect_dynamic_libs('curl_cffi')

datas = []


def _add(src_rel, dest):
    src = os.path.join(PROJECT_ROOT, src_rel)
    if os.path.exists(src):
        datas.append((src, dest))


_add('version_info.json', '.')
_add('logo.ico', '.')
_add('logo.png', '.')
_add('warning_icon.png', '.')
_add('assets/icons', 'assets/icons')
_add('assets/images', 'assets/images')
_add('assets/copyright', 'assets/copyright')

# themes/ 目录必须存在：ui._themes_dir() 是按 __file__ 同级目录找的。
# 注意 themes/主题制作说明.md 是本地参考文档，刻意不打包、不入库。
_add('themes/components.json', 'themes')
_add('themes/community-modern.zip', 'themes')
if os.path.isdir(os.path.join(PROJECT_ROOT, 'themes', '_previews')):
    _add('themes/_previews', 'themes/_previews')

# 第一方模块：由 _pathsetup 动态注入 sys.path，PyInstaller 静态分析不到，
# 必须显式 hiddenimports，否则 onedir 里会缺这些模块（历史上"缺斤少两"的根因之一）。
import importlib
_FIRST_PARTY = [
    'platform_utils', 'error_codes', 'logger_config', 'api_request',
    'wbi_sign', 'pyqt5_bootstrap', 'cert_installer',
    'config', 'downloader', 'task_manager', 'download_history',
    'cloud_service', 'icon_manager', 'env_checker', 'tool_manager',
    'utils', 'app_config', 'cli', 'toast_winrt',
    'bilibili_parser', 'video_parser', 'audio_parser', 'audio_tab',
    'live_parser', 'live_tab', 'emoji_parser', 'emoji_tab',
    'subtitle_tab', 'recording_tray', 'stream_player',
]
# 仅打包本机确实存在、且能导入的模块，避免因环境少装某第三方库而整体失败。
_builtin_hidden = []
import importlib.util as _ilu  # noqa: E402
_hide_cand = [
    'requests', 'certifi', 'curl_cffi', 'curl_cffi.requests',
    'qrcode', 'qrcode.constants', 'qrcode.main',
    'PIL', 'PIL.Image', 'PIL.ImageOps', 'PIL.ImageDraw', 'PIL.ImageFont',
    'psutil', 'orjson', 'cryptography', 'Crypto', 'browser_cookie3',
    'PyQt5.sip', 'PyQt5.QtCore', 'PyQt5.QtGui', 'PyQt5.QtWidgets',
    'PyQt5.QtWebEngineWidgets', 'PyQt5.QtWebChannel', 'PyQt5.QtNetwork',
    'PyQt5.QtPrintSupport', 'PyQt5.QtMultimedia', 'PyQt5.QtMultimediaWidgets',
]
for _m in _hide_cand:
    if _ilu.find_spec(_m) is not None:
        _builtin_hidden.append(_m)

hiddenimports = _FIRST_PARTY + _builtin_hidden
# 把第一方源码目录加入 pathex，确保 Analysis 能找到它们
for _p in (os.path.join(PROJECT_ROOT, 'core'),
           os.path.join(PROJECT_ROOT, 'core', 'infra'),
           os.path.join(PROJECT_ROOT, 'parsers')):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.append(_p)

_version_file = os.path.join(PROJECT_ROOT, 'version_info.win')
if not os.path.exists(_version_file):
    _version_file = None

_icon = os.path.join(PROJECT_ROOT, 'logo.ico')
if not os.path.exists(_icon):
    _icon = None

a = Analysis(
    [os.path.join(PROJECT_ROOT, 'main.py')],
    pathex=[
        PROJECT_ROOT,
        os.path.join(PROJECT_ROOT, 'core'),
        os.path.join(PROJECT_ROOT, 'core', 'infra'),
        os.path.join(PROJECT_ROOT, 'parsers'),
        os.path.join(PROJECT_ROOT, 'build'),
    ],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'matplotlib', 'numpy', 'pandas', 'scipy', 'streamlit', 'rich', 'tkinter',
        'IPython', 'jedi', 'parso', 'prompt_toolkit', 'pyreadline3', 'traitlets',
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='BilibiliDownloader',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version=_version_file,
    icon=[_icon, _icon] if _icon else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='BilibiliDownloader',
)
