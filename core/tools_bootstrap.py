# -*- coding: utf-8 -*-
import os
import platform
import shutil
import sys
import tarfile

from platform_utils import IS_MACOS, exe

_TOOL_DIRS = ("ffmpeg", "mpv", "bento4")


def _mpv_paths(root):
    paths = [os.path.join(root, "mpv", exe("mpv"))]
    if IS_MACOS:
        paths.append(os.path.join(root, "mpv", "mpv.app", "Contents", "MacOS", "mpv"))
    return paths


def _required_files():
    return (
        ("ffmpeg", "bin", exe("ffmpeg")),
        ("ffmpeg", "bin", exe("ffprobe")),
        ("bento4", "bin", exe("mp4decrypt")),
    )


def _macos_arch():
    m = (platform.machine() or '').lower()
    return 'arm64' if m in ('arm64', 'aarch64') else 'x86_64'


def _tools_archive_names():
    if IS_MACOS:
        return ("tools-macos-%s.tar.xz" % _macos_arch(),)
    return ("tools.tar.xz",)


def app_root():
    if getattr(sys, "frozen", False):
        if IS_MACOS and hasattr(sys, "_MEIPASS"):
            # macOS .app: PyInstaller 将资源放在 Contents/Frameworks (sys._MEIPASS)
            return sys._MEIPASS
        base = os.path.dirname(sys.executable)
        internal = os.path.join(base, "_internal")
        return internal if os.path.isdir(internal) else base
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _ready(root):
    if not all(os.path.isfile(os.path.join(root, *parts)) for parts in _required_files()):
        return False
    return any(os.path.isfile(p) for p in _mpv_paths(root))


def _find_archive(root):
    for name in _tools_archive_names():
        path = os.path.join(root, name)
        if os.path.isfile(path):
            return path
    return None


def ensure_tools():
    root = app_root()
    if _ready(root):
        return root

    archive = _find_archive(root)
    if not archive:
        if IS_MACOS:
            print("[tools] 未找到 tools-macos-%s.tar.xz，可稍后在程序内自动下载运行组件"
                  % _macos_arch())
        else:
            print("[tools] 未找到 tools.tar.xz，沿用现有工具目录")
        return root

    print("[tools] 首次运行，解压运行组件...")
    temp_dir = os.path.join(root, ".tools_tmp")
    shutil.rmtree(temp_dir, ignore_errors=True)
    os.makedirs(temp_dir, exist_ok=True)
    try:
        with tarfile.open(archive, "r:xz") as tar:
            for member in tar.getmembers():
                name = member.name.replace("\\", "/")
                if not name.startswith(_TOOL_DIRS) or ".." in name.split("/"):
                    raise RuntimeError("运行组件压缩包路径异常: %s" % member.name)
            try:
                tar.extractall(temp_dir, filter="tar")
            except TypeError:
                tar.extractall(temp_dir)
        for name in _TOOL_DIRS:
            src = os.path.join(temp_dir, name)
            dst = os.path.join(root, name)
            if os.path.isdir(src):
                shutil.rmtree(dst, ignore_errors=True)
                shutil.move(src, dst)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

    if not _ready(root):
        raise RuntimeError("运行组件解压不完整，请检查 %s" % os.path.basename(archive))
    print("[tools] 运行组件就绪")
    return root