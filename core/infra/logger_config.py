import os
import sys
import logging
import zipfile
import re
import tempfile
from datetime import datetime, timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path

from platform_utils import IS_WINDOWS


def _get_app_dir():
    try:
        if getattr(sys, 'frozen', False):
            exe_dir = os.path.dirname(sys.executable)
            try:
                probe = os.path.join(exe_dir, '.std_internal_probe')
                with open(probe, 'w') as f:
                    f.write('ok')
                os.remove(probe)
                return exe_dir
            except Exception:
                pass
            try:
                base = os.environ.get('APPDATA') or os.path.expanduser('~\\AppData\\Roaming')
                app_dir = os.path.join(base, 'BilibiliDownloadTool')
                os.makedirs(app_dir, exist_ok=True)
                return app_dir
            except Exception:
                pass
    except Exception:
        pass
    return os.path.dirname(os.path.abspath(__file__))


def _package_root():
    """打包的桌面应用使用真实包目录，避免将虚拟 AppData 路径交给资源管理器。"""
    if IS_WINDOWS and getattr(sys, 'frozen', False) and os.environ.get('LOCALAPPDATA'):
        try:
            import ctypes
            name = ctypes.create_unicode_buffer(128)
            length = ctypes.c_uint32(len(name))
            if ctypes.windll.kernel32.GetCurrentPackageFamilyName(ctypes.byref(length), name) == 0:
                # 由其他打包应用启动的进程可能继承宿主身份，限定本项目清单。
                if name.value.casefold().startswith('80f5bbd6.b_'):
                    return Path(os.environ['LOCALAPPDATA']) / 'Packages' / name.value
        except (AttributeError, OSError):
            pass
    return None


_PACKAGE_ROOT = _package_root()
LOG_DIR = str(_PACKAGE_ROOT / 'LocalState' / 'log') if _PACKAGE_ROOT else os.path.join(_get_app_dir(), 'log')


def get_app_dir():
    return _get_app_dir()
LOG_FORMAT = '%(asctime)s | %(levelname)-7s | %(name)-20s | %(message)s'
LOG_DATE_FORMAT = '%Y-%m-%d %H:%M:%S'
MAX_LOG_SIZE = 10 * 1024 * 1024
BACKUP_COUNT = 10
KEEP_DAYS = 30


class _ColorFormatter(logging.Formatter):
    COLORS = {
        'DEBUG': '\033[36m',
        'INFO': '\033[32m',
        'WARNING': '\033[33m',
        'ERROR': '\033[31m',
        'CRITICAL': '\033[35;1m',
    }
    RESET = '\033[0m'
    BOLD = '\033[1m'
    DIM = '\033[2m'

    def format(self, record):
        level_color = self.COLORS.get(record.levelname, '')
        time_str = datetime.fromtimestamp(record.created).strftime('%H:%M:%S')
        name = record.name.split('.')[-1] if '.' in record.name else record.name
        msg = record.getMessage()
        
        if record.exc_info and record.exc_info[0]:
            exc_text = self.formatException(record.exc_info)
            return f"{self.DIM}{time_str}{self.RESET} {level_color}{record.levelname:<7}{self.RESET} {self.BOLD}{name:<18}{self.RESET} {msg}\n{exc_text}"
        
        if record.levelno >= logging.ERROR:
            return f"{self.DIM}{time_str}{self.RESET} {level_color}{record.levelname:<7}{self.RESET} {self.BOLD}{name:<18}{self.RESET} {level_color}{msg}{self.RESET}"
        elif record.levelno == logging.WARNING:
            return f"{self.DIM}{time_str}{self.RESET} {level_color}{record.levelname:<7}{self.RESET} {name:<18} {level_color}{msg}{self.RESET}"
        elif record.levelno == logging.DEBUG:
            return f"{self.DIM}{time_str}{self.RESET} \033[90mDEBUG   {self.RESET} {self.DIM}{name:<18}{self.RESET} {self.DIM}{msg}{self.RESET}"
        else:
            return f"{self.DIM}{time_str}{self.RESET} {level_color}\u2713{self.RESET}      {name:<18} {msg}"


def _ensure_log_dir():
    os.makedirs(LOG_DIR, exist_ok=True)


def _open_log_handler():
    global LOG_DIR
    filename = datetime.now().strftime('%Y-%m-%d.log')
    for directory in (Path(LOG_DIR), Path.home() / 'BilibiliDownloadTool' / 'log'):
        try:
            directory.mkdir(parents=True, exist_ok=True)
            handler = RotatingFileHandler(directory / filename, maxBytes=MAX_LOG_SIZE,
                                          backupCount=BACKUP_COUNT, encoding='utf-8')
        except OSError as error:
            last_error = error
            continue
        LOG_DIR = str(directory)
        return handler
    raise last_error


def setup_logging():
    file_handler = _open_log_handler()
    log_filepath = file_handler.baseFilename
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)
    for h in list(root_logger.handlers):
        root_logger.removeHandler(h)

    if sys.stdout is not None:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.DEBUG)
        console_handler.setFormatter(_ColorFormatter())
        try:
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass
        root_logger.addHandler(console_handler)

    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(
        fmt=LOG_FORMAT,
        datefmt=LOG_DATE_FORMAT
    ))
    root_logger.addHandler(file_handler)
    
    logging.getLogger('PyQt5').setLevel(logging.ERROR)
    logging.getLogger('PyQt5.QtCore').setLevel(logging.ERROR)
    logging.getLogger('PyQt5.QtWidgets').setLevel(logging.ERROR)
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    
    logger = logging.getLogger(__name__)
    logger.info("日志系统初始化完成，日志文件: %s", log_filepath)


def get_log_dir():
    return LOG_DIR


def get_log_files():
    _ensure_log_dir()
    files = []
    if os.path.exists(LOG_DIR):
        for f in os.listdir(LOG_DIR):
            if not _LOG_NAME.fullmatch(f):
                continue
            fp = os.path.join(LOG_DIR, f)
            if os.path.isfile(fp):
                stat = os.stat(fp)
                files.append({
                    'name': f,
                    'path': fp,
                    'size': stat.st_size,
                    'modified': datetime.fromtimestamp(stat.st_mtime),
                })
    files.sort(key=lambda x: x['modified'], reverse=True)
    return files


def get_log_total_size():
    total = 0
    for f in get_log_files():
        total += f['size']
    return total


def clear_old_logs(days=KEEP_DAYS):
    _ensure_log_dir()
    cutoff = datetime.now() - timedelta(days=days)
    removed = 0
    freed = 0
    for f in get_log_files():
        if f['modified'] < cutoff:
            try:
                size = f['size']
                os.remove(f['path'])
                removed += 1
                freed += size
            except Exception:
                pass
    if os.path.exists(LOG_DIR):
        for f in os.listdir(LOG_DIR):
            if not f.lower().endswith('.zip'):
                continue
            fp = os.path.join(LOG_DIR, f)
            try:
                if os.path.isfile(fp) and datetime.fromtimestamp(os.path.getmtime(fp)) < cutoff:
                    size = os.path.getsize(fp)
                    os.remove(fp)
                    removed += 1
                    freed += size
            except Exception:
                pass
    logger = logging.getLogger(__name__)
    logger.info("清理了 %d 个旧日志文件，释放 %.2f MB", removed, freed / (1024 * 1024))
    return removed, freed


_LOG_NAME = re.compile(r'(?:\d{4}-\d{2}-\d{2}|bilidown_startup_error)\.log(?:\.\d+)?$', re.I)
_SECRET = re.compile(
    r"""(?i)(?<!\w)(?:cookie|set-cookie|authorization|sessdata|bili_jct|dedeuserid|"""
    r"""refresh_token|access_token|access_key|token|csrf|password|qrcode_key|x-csrf-token)["']?\s*[:=：]"""
)
_QUERY = re.compile(r"""(https?://[^\s?"'<>]+)\?[^\s"'<>]+""", re.I)


def _safe_log_line(line):
    # 请求头可能包含多个凭证，整个字段之后都不写入支持包。
    match = _SECRET.search(line)
    if match:
        line = line[:match.start()] + '[敏感信息已隐藏]\n'
    return _QUERY.sub(r'\1?[参数已隐藏]', line)


def _support_files():
    dirs = [Path(LOG_DIR)]
    if _PACKAGE_ROOT:
        # 兼容升级前 Windows 将 Roaming 重定向到 LocalCache 的日志。
        dirs.append(_PACKAGE_ROOT / 'LocalCache' / 'Roaming' / 'BilibiliDownloadTool' / 'log')
    files = []
    for directory in dirs:
        try:
            for path in directory.iterdir():
                if _LOG_NAME.fullmatch(path.name) and not path.is_symlink() and path.is_file():
                    stat = path.stat()
                    if stat.st_size:
                        files.append((stat.st_mtime, stat.st_size, path))
        except OSError:
            continue
    return sorted(files, reverse=True)


def package_logs(output_path=None):
    for handler in logging.getLogger().handlers:
        if isinstance(handler, logging.FileHandler):
            handler.flush()
    files = _support_files()
    if not files:
        return None
    if output_path is None:
        output_path = Path(LOG_DIR) / datetime.now().strftime('logs_%Y%m%d_%H%M%S_%f.zip')
    target = Path(output_path).absolute()
    if target.suffix.lower() != '.zip':
        raise ValueError("日志压缩包必须保存为 .zip 文件")
    target.parent.mkdir(parents=True, exist_ok=True)
    remaining = 50 * 1024 * 1024
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as temp:
        tmp = Path(temp.name)
    try:
        with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as archive:
            for _, size, path in files:
                if remaining <= 0:
                    break
                prefix = 'logs' if path.parent == Path(LOG_DIR) else 'logs/previous'
                try:
                    source = path.open('rb')
                except OSError:
                    continue
                with source:
                    # 只截取开始打包时的快照，避免一直追着活动日志读取。
                    if size > remaining:
                        source.seek(size - remaining)
                        source.readline()
                    data = source.read(min(size, remaining))
                if data:
                    text = data.decode('utf-8', errors='replace')
                    archive.writestr(f'{prefix}/{path.name}', ''.join(
                        _safe_log_line(line) for line in text.splitlines(keepends=True)))
                    remaining -= len(data)
            if not archive.namelist():
                return None
        os.replace(tmp, target)
        return str(target)
    finally:
        tmp.unlink(missing_ok=True)


def copy_logs_to_clipboard():
    try:
        path = package_logs()
        return bool(path and _copy_path_to_clipboard(path))
    except Exception:
        logger.exception("日志打包失败")
        return False


def _copy_path_to_clipboard(file_path):
    """只有文件 URL 成功写入才提示可直接粘贴，纯文本路径不能作为附件。"""
    try:
        from PyQt5.QtWidgets import QApplication
        from PyQt5.QtCore import QMimeData, QUrl, QThread
        app = QApplication.instance()
        if not app or QThread.currentThread() != app.thread() or not os.path.isfile(file_path):
            return False
        clipboard = app.clipboard()
        url = QUrl.fromLocalFile(os.path.abspath(file_path))
        mime_data = QMimeData()
        mime_data.setUrls([url])
        clipboard.setMimeData(mime_data)
        actual = clipboard.mimeData()
        return bool(actual and url in actual.urls())
    except Exception:
        logger.exception("复制日志文件失败")
        return False


def clear_all_logs():
    _ensure_log_dir()
    removed = 0
    freed = 0
    for f in get_log_files():
        try:
            size = f['size']
            os.remove(f['path'])
            removed += 1
            freed += size
        except Exception:
            pass
    logger = logging.getLogger(__name__)
    logger.info("已清理全部 %d 个日志文件，释放 %.2f MB", removed, freed / (1024 * 1024))
    return removed, freed


logger = logging.getLogger(__name__)
