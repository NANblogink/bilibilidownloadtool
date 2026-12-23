# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for building BilibiliDownloader.app on macOS.

Usage (from repository root):
    pyinstaller --noconfirm --clean packaging/macos/BilibiliDownloader.spec

Environment variables:
    BILI_TOOLS_DIR   Directory containing ffmpeg/, mpv/, bento4/ (default: repo root)
    BILI_ICON        Path to .icns file (default: packaging/macos/AppIcon.icns)
"""
import json
import os
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parents[1] if 'SPECPATH' in globals() else Path.cwd()
if not (ROOT / 'main.py').is_file():
    ROOT = Path.cwd()
TOOLS_DIR = Path(os.environ.get('BILI_TOOLS_DIR', str(ROOT))).resolve()
ICON = os.environ.get('BILI_ICON', str(ROOT / 'packaging' / 'macos' / 'AppIcon.icns'))

version_info = {'version': '2.3.0'}
try:
    version_info = json.loads((ROOT / 'version_info.json').read_text(encoding='utf-8'))
except Exception:
    pass
APP_VERSION = str(version_info.get('version', '2.3.0'))

MODULE_DIRS = [
    ROOT,
    ROOT / 'core',
    ROOT / 'core' / 'infra',
    ROOT / 'parsers',
]

hiddenimports = []
for _dir in MODULE_DIRS:
    for _f in sorted(_dir.glob('*.py')):
        if _f.name != '__init__.py':
            hiddenimports.append(_f.stem)
hiddenimports += [
    'PyQt5.QtWebEngineWidgets',
    'PyQt5.QtWebEngineCore',
    'PyQt5.QtPrintSupport',
    'curl_cffi',
    'curl_cffi.requests',
    'browser_cookie3',
    'Crypto.Cipher.AES',
    'Crypto.Cipher.PKCS1_OAEP',
    'Crypto.Hash.SHA1',
    'Crypto.PublicKey.RSA',
    'PIL.Image',
    'PIL.ImageOps',
    'qrcode',
    'rsa',
    'orjson',
    'aiohttp',
    'brotli',
    'psutil',
]
hiddenimports = sorted(set(hiddenimports))

datas = [
    (str(ROOT / 'assets'), 'assets'),
    (str(ROOT / 'version_info.json'), '.'),
    (str(ROOT / 'logo.png'), '.'),
    (str(ROOT / 'logo.ico'), '.'),
    (str(ROOT / 'warning_icon.png'), '.'),
    (str(ROOT / 'THIRD_PARTY_LICENSES.txt'), '.'),
    (str(ROOT / 'LICENSE'), '.'),
]
for _sub in ('ffmpeg', 'mpv', 'bento4'):
    _p = TOOLS_DIR / _sub
    if _p.is_dir():
        datas.append((str(_p), _sub))
    else:
        print(f'[spec][warn] 未找到工具目录: {_p}')

a = Analysis(
    [str(ROOT / 'main.py')],
    pathex=[str(p) for p in MODULE_DIRS],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'matplotlib',
        'numpy',
        'pandas',
        'scipy',
        'PyQt6',
        'PySide2',
        'PySide6',
        'wx',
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
    icon=ICON,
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

app = BUNDLE(
    coll,
    name='BilibiliDownloader.app',
    icon=ICON,
    bundle_identifier='cn.bilidown.BilibiliDownloader',
    version=APP_VERSION,
    info_plist={
        'CFBundleDisplayName': 'B站视频解析工具',
        'CFBundleName': 'BilibiliDownloader',
        'CFBundleShortVersionString': APP_VERSION,
        'CFBundleVersion': APP_VERSION,
        'LSMinimumSystemVersion': '12.0',
        'NSHighResolutionCapable': True,
        'NSPrincipalClass': 'NSApplication',
        'LSApplicationCategoryType': 'public.app-category.video',
        'NSHumanReadableCopyright': '© 2026 寒烟似雪. All rights reserved.',
        'NSAppTransportSecurity': {'NSAllowsArbitraryLoads': True},
    },
)