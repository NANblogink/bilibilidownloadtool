# -*- coding: utf-8 -*-
import os
import platform
import subprocess
import sys

from PyQt5.QtWidgets import QApplication

from .media_helpers import resolve_media_tool


def is_bilibili_url(text):
    return bool(extract_bilibili_link(text))


def extract_bilibili_link(text):
    from parsers.video_parser import extract_media_link
    return extract_media_link(text)


def open_path_in_explorer(path, select_file=False):
    if not path:
        return False
    p = os.path.normpath(path)
    if not os.path.exists(p):
        parent = os.path.dirname(p)
        if parent and os.path.isdir(parent):
            p = parent
            select_file = False
        else:
            return False
    try:
        if sys.platform == "win32":
            if select_file and os.path.isfile(p):
                subprocess.Popen(["explorer", "/select,", p])
            else:
                os.startfile(p)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", p] if select_file else ["open", p])
        else:
            target = os.path.dirname(p) if os.path.isfile(p) else p
            subprocess.Popen(["xdg-open", target])
        return True
    except Exception:
        return False


def episode_key(ep):
    return (ep.get("bvid"), ep.get("cid"), ep.get("page"), ep.get("ep_id"))


def extract_episodes_from_info(video_info):
    if not isinstance(video_info, dict):
        return []
    if video_info.get("is_bangumi") and isinstance(video_info.get("bangumi_info"), dict):
        eps = video_info["bangumi_info"].get("episodes") or []
        if eps:
            return list(eps)
    if video_info.get("is_cheese") and isinstance(video_info.get("cheese_info"), dict):
        eps = video_info["cheese_info"].get("episodes") or []
        if eps:
            return list(eps)
    for key in ("episodes", "collection", "pages"):
        seq = video_info.get(key)
        if isinstance(seq, list) and seq:
            return list(seq)
    return [
        {
            "page": 1,
            "cid": video_info.get("cid", ""),
            "bvid": video_info.get("bvid", ""),
            "title": video_info.get("title", "当前视频"),
            "duration": video_info.get("total_duration", 0),
            "cover": video_info.get("pic", ""),
        }
    ]


def extract_qualities_from_info(video_info):
    if not isinstance(video_info, dict):
        return []
    seen = {}
    for item in video_info.get("qualities") or []:
        if isinstance(item, (list, tuple)):
            if len(item) >= 3:
                qn, _codec, desc = item[0], item[1], item[2]
            elif len(item) == 2:
                qn, desc = item[0], item[1]
            else:
                continue
            if qn not in seen:
                seen[qn] = str(desc)
    return sorted(seen.items(), key=lambda x: int(x[0]), reverse=True)


def extract_audio_qualities_from_info(video_info):
    if not isinstance(video_info, dict):
        return []
    seen = {}
    for item in video_info.get("audio_qualities") or []:
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            aid, desc = item[0], item[1]
            if aid not in seen:
                seen[aid] = str(desc)
    return sorted(seen.items(), key=lambda x: int(x[0]), reverse=True)


def collect_system_info():
    info = {
        "os": f"{platform.system()} {platform.release()}",
        "os_detail": platform.version(),
        "arch": platform.machine() or "64位",
        "python": platform.python_version(),
        "python_detail": platform.architecture()[0],
        "cpu": platform.processor() or "未知处理器",
        "cpu_detail": f"{os.cpu_count() or 1} 逻辑核心",
        "memory": "未知",
        "memory_detail": "",
        "gpu": "未知",
        "gpu_detail": "",
        "device": platform.node() or "本地主机",
        "display": "未知",
        "display_detail": "",
        "ffmpeg": "已就绪" if resolve_media_tool("ffmpeg") else "未检测到",
        "ffmpeg_path": resolve_media_tool("ffmpeg") or "请在「设置 → 工具」中安装",
    }

    try:
        app = QApplication.instance()
        scr = app.primaryScreen() if app else None
        if scr is not None:
            g = scr.geometry()
            rate = int(round(scr.refreshRate() or 60))
            dpi = int(round(scr.logicalDotsPerInch() or 96))
            info["display"] = f"{g.width()} × {g.height()}"
            info["display_detail"] = f"{rate}Hz · {int(round(dpi / 96 * 100))}% DPI ({dpi})"
    except Exception:
        pass

    try:
        import psutil

        vm = psutil.virtual_memory()
        total_gb = vm.total / (1024 ** 3)
        avail_gb = vm.available / (1024 ** 3)
        info["memory"] = f"{total_gb:.1f} GB"
        info["memory_detail"] = f"可用 {avail_gb:.1f} GB ({100 - vm.percent:.0f}% 空闲)"
        phys = psutil.cpu_count(logical=False) or os.cpu_count() or 1
        logi = psutil.cpu_count(logical=True) or phys
        freq = psutil.cpu_freq()
        freq_s = f" · {freq.max / 1000:.2f} GHz" if freq and freq.max else ""
        info["cpu_detail"] = f"{phys} 核 {logi} 线程{freq_s}"
    except Exception:
        pass

    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Windows NT\CurrentVersion",
            ) as k:
                prod = winreg.QueryValueEx(k, "ProductName")[0]
                disp = ""
                try:
                    disp = winreg.QueryValueEx(k, "DisplayVersion")[0]
                except Exception:
                    pass
                build = int(winreg.QueryValueEx(k, "CurrentBuildNumber")[0])
                if build >= 22000 and "Windows 10" in prod:
                    prod = prod.replace("Windows 10", "Windows 11")
                info["os"] = prod
                info["os_detail"] = f"{disp} · Build {build}" if disp else f"Build {build}"
        except Exception:
            pass
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as k:
                cpu_name = str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
                if cpu_name:
                    info["cpu"] = cpu_name
        except Exception:
            pass
        try:
            out = subprocess.check_output(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "(Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name) -join ' | '",
                ],
                timeout=4,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                stderr=subprocess.DEVNULL,
            ).decode("utf-8", errors="ignore").strip()
            if out:
                info["gpu"] = out
        except Exception:
            pass
    return info


_GPU_CACHE = None


def detect_gpu_encoders():
    global _GPU_CACHE
    if _GPU_CACHE is not None:
        return _GPU_CACHE
    ffmpeg = resolve_media_tool("ffmpeg")
    res = {"available": False, "encoders": [], "reason": "未检测到 FFmpeg"}
    if not ffmpeg:
        _GPU_CACHE = res
        return res
    try:
        out = subprocess.check_output(
            [ffmpeg, "-hide_banner", "-encoders"],
            timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0,
            stderr=subprocess.DEVNULL,
        ).decode("utf-8", errors="ignore")
        found = []
        for enc in ("h264_nvenc", "hevc_nvenc", "h264_qsv", "hevc_qsv", "h264_amf", "hevc_amf"):
            if enc not in out:
                continue
            # A build can list NVENC, QSV and AMF on a machine without those devices.
            try:
                probe = subprocess.run(
                    [ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=size=320x240:rate=1",
                     "-frames:v", "1", "-c:v", enc, "-f", "null", "-"],
                    timeout=5, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if probe.returncode == 0:
                    found.append(enc)
            except (OSError, subprocess.TimeoutExpired):
                continue
        res = {
            "available": bool(found),
            "encoders": found,
            "reason": ("可用编码器：" + ", ".join(found)) if found else "未检测到硬件编码器，将使用 CPU 编码",
        }
    except Exception as e:
        res = {"available": False, "encoders": [], "reason": f"探测失败：{e}"}
    _GPU_CACHE = res
    return res
