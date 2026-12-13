
import os
import sys
import json
import time
import logging
import subprocess
import threading
import re
import queue
import socket
import _pathsetup
from datetime import datetime

from PyQt5.QtCore import Qt, QThread, pyqtSignal, QTimer, QSize
from PyQt5.QtGui import QPixmap, QImage, QFont, QIcon, QColor
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
    QComboBox, QTextEdit, QProgressBar, QGroupBox, QScrollArea,
    QTableWidget, QTableWidgetItem, QHeaderView, QFileDialog,
    QMessageBox, QSplitter, QFrame, QSpinBox, QCheckBox, QTabWidget,
    QGridLayout, QSizePolicy, QSpacerItem, QSystemTrayIcon, QMenu
)
from PyQt5.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply

try:
    from live_parser import LiveParser, LIVE_STATUS_MAP, QUALITY_MAP
except ImportError:
    LiveParser = None

try:
    from platform_utils import IS_WINDOWS, exe, subprocess_no_window_kwargs, subprocess_low_priority_kwargs
except ImportError:
    import sys as _sys
    IS_WINDOWS = _sys.platform == 'win32'

    def exe(name):
        if IS_WINDOWS:
            return name if name.lower().endswith('.exe') else name + '.exe'
        return name[:-4] if name.lower().endswith('.exe') else name

    def subprocess_no_window_kwargs(): return {}
    def subprocess_low_priority_kwargs(): return {}

logger = logging.getLogger(__name__)

try:
    from ui import scale, scale_style
except ImportError:
    def scale(v): return int(v)
    def scale_style(s): return re.sub(r'(\d+)px', lambda m: str(int(m.group(1))) + 'px', s)


def _find_ffmpeg():
    """查找 ffmpeg 可执行文件路径"""
    if getattr(sys, 'frozen', False) or hasattr(sys, '_MEIPASS'):
        base = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else sys._MEIPASS
        for d in [os.path.join(base, '_internal', 'ffmpeg'),
                  os.path.join(base, 'ffmpeg'),
                  os.path.join(base, '_internal')]:
            p = os.path.join(d, exe('ffmpeg'))
            if os.path.exists(p):
                return p
    root_dir = _pathsetup.project_root()
    for d in [os.path.join(root_dir, 'ffmpeg', 'bin'),
              os.path.join(root_dir, 'ffmpeg'),
              root_dir]:
        p = os.path.join(d, exe('ffmpeg'))
        if os.path.exists(p):
            return p
    import shutil
    found = shutil.which('ffmpeg')
    return found


def _pick_record_stream(urls, format_type):
    """选择录制流：同画质优先 AVC(H.264)，兼容性最好；
    HLS 只取 ts/fmp4，FLV 只取 flv，取不到再退回全部。"""
    if not urls:
        return None
    if format_type == "flv":
        pool = [u for u in urls if u.get("format") == "flv"]
    else:
        pool = [u for u in urls if u.get("format") in ("ts", "fmp4")]
    if not pool:
        pool = list(urls)
    # 先保住请求到的最高画质，再在同画质里优先 AVC
    qns = [u.get("qn") or 0 for u in pool]
    max_qn = max(qns) if qns else 0
    if max_qn:
        pool = [u for u in pool if (u.get("qn") or 0) == max_qn]
    avc = [u for u in pool if (u.get("codec") or "").lower() == "avc"]
    return (avc or pool)[0]


class LiveRecordThread(QThread):
    """直播持续录制：每段写独立 .ts，结束后用 concat 解复用器拼接并转 mp4"""
    status_changed = pyqtSignal(str)
    progress_updated = pyqtSignal(int, str)
    record_finished = pyqtSignal(bool, str)
    error_occurred = pyqtSignal(str)

    def __init__(self, stream_url, output_path, format_type="hls", duration=0,
                 url_refresher=None, room_id="", content_type=0, is_hevc=False):
        super().__init__()
        self.stream_url = stream_url
        self.output_path = output_path
        self.format_type = format_type
        self.duration = duration
        self.url_refresher = url_refresher
        self.room_id = room_id
        self.content_type = content_type
        self._is_hevc = bool(is_hevc)
        self._stop_flag = False
        self._pause_flag = False
        self._segment_media = 0.0
        self._total_media = 0.0
        self._retry_count = 0
        self._max_retries = 20
        self._empty_segments = 0
        self.process = None
        self.start_time = 0
        self._segment_count = 0
        self._part_paths = []

    def run(self):
        ffmpeg_path = _find_ffmpeg()
        if not ffmpeg_path or not os.path.exists(ffmpeg_path):
            self.error_occurred.emit("未找到 ffmpeg，无法录制")
            return

        base, ext = os.path.splitext(self.output_path)
        current_url = self.stream_url
        self.start_time = time.time()

        while not self._stop_flag:
            if self._pause_flag:
                self._do_pause()
                if self._stop_flag:
                    break
                continue

            temp_path = f"{base}_part_{self._segment_count:03d}.ts"
            self._segment_media = 0.0
            reason = self._record_segment(ffmpeg_path, current_url, temp_path)

            self._total_media += self._segment_media
            seg_media = self._segment_media
            self._segment_media = 0.0

            seg_size = self._keep_part(temp_path)

            if self._stop_flag:
                break

            if self._pause_flag:
                continue

            # 达到设定时长，正常结束
            if self.duration > 0 and self._total_media >= self.duration:
                logger.info(f"[录制] 已达到设定时长 {self.duration} 秒，结束录制")
                break

            # 连续拿到空分段，说明直播已不可用，避免无限空转
            if seg_size > 0:
                self._empty_segments = 0
            else:
                self._empty_segments += 1
                if self._empty_segments >= 2:
                    logger.warning("[录制] 连续两段没有数据，直播可能已结束，停止录制")
                    self.status_changed.emit("直播已结束或无数据，录制停止")
                    break

            if reason == 'stop':
                break

            # 长时间稳定的分段不计入重连次数，避免长直播被误判
            if seg_media >= 60:
                self._retry_count = 0

            # 不管是 URL 失效还是 ffmpeg 意外退出，都刷新地址后继续录
            logger.info(f"[录制] 分段结束（{reason}），刷新地址并重连")
            new_url = self._handle_retry(current_url)
            if new_url is None:
                break
            current_url = new_url
            self._segment_count += 1

        if self._stop_flag:
            logger.info("[录制] 收到停止请求，正在收尾")
            self.status_changed.emit("录制已停止")

        self._remux_to_target()
        ok = os.path.exists(self.output_path) and os.path.getsize(self.output_path) > 1024
        if ok:
            self.record_finished.emit(True, f"录制结束: {self.output_path}")
        else:
            self.record_finished.emit(
                False, "录制结束，但重封装失败，分段文件已保留在保存目录")

    def _emit_progress(self, seg_sec):
        self._segment_media = seg_sec
        total_sec = self._total_media + seg_sec
        ih = int(total_sec // 3600)
        im = int((total_sec % 3600) // 60)
        time_str = f"{ih:02d}:{im:02d}:{total_sec % 60:05.2f}"
        self.progress_updated.emit(int(total_sec), time_str)

    def _record_segment(self, ffmpeg_path, stream_url, output_path):
        """录制一个分段到临时 .ts 文件。

        返回分段结束原因：'stop' 停止/暂停、'url' URL 失效（403/404）、
        'eof' ffmpeg 自行退出（断流/直播结束/读超时）、'stall' 长时间无输出、'error' 异常。
        """
        try:
            cmd = [ffmpeg_path, '-y',
                   '-progress', 'pipe:1', '-nostats',
                   '-rw_timeout', '20000000',
                   '-timeout', '20000000',
                   '-user_agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                                  'AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
                   '-headers', 'Referer: https://live.bilibili.com/\r\n'
                               'Origin: https://live.bilibili.com\r\n']

            if self.format_type == "hls":
                cmd += ['-protocol_whitelist', 'concat,file,http,https,tcp,tls,crypto',
                        '-max_reload', '3',
                        '-m3u8_hold_counters', '3',
                        '-i', stream_url,
                        '-reconnect', '1',
                        '-reconnect_streamed', '1',
                        '-reconnect_delay_max', '5']
            else:
                cmd += ['-reconnect', '1',
                        '-reconnect_streamed', '1',
                        '-reconnect_delay_max', '5',
                        '-i', stream_url]

            if self.duration > 0:
                remaining = self.duration - self._total_media
                if remaining <= 0:
                    return 'eof'
                cmd += ['-t', str(int(remaining))]

            cmd += ['-c', 'copy',
                    '-f', 'mpegts',
                    output_path]

            self.status_changed.emit("正在连接直播流...")
            logger.info(f"[录制] 分段 {self._segment_count}: {stream_url[:60]}...")

            self.process = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                **subprocess_low_priority_kwargs()
            )

            q = queue.Queue()
            def reader():
                try:
                    for line in iter(self.process.stdout.readline, b''):
                        q.put(line)
                except Exception:
                    pass
                q.put(None)

            t = threading.Thread(target=reader, daemon=True)
            t.start()

            url_expired = False
            stalled = False
            expired_at = None
            last_output = time.time()
            last_size_check = 0.0
            last_size = 0

            while True:
                try:
                    line = q.get(timeout=1.0)
                    last_output = time.time()
                    if line is None:
                        break
                    if self._stop_flag or self._pause_flag:
                        break

                    line_text = line.decode('utf-8', errors='ignore').strip()
                    if not line_text:
                        continue

                    # -progress pipe:1 的结构化进度，每 0.5 秒一行，
                    # 不依赖 ffmpeg 的 \r 刷新，管道里也能及时读到
                    if line_text.startswith(('out_time_ms=', 'out_time_us=', 'out_time=')):
                        val = line_text.split('=', 1)[1].strip()
                        seg_sec = None
                        if line_text.startswith('out_time=') and ':' in val:
                            try:
                                h, m, s = val.split(':')
                                seg_sec = int(h) * 3600 + int(m) * 60 + float(s)
                            except Exception:
                                seg_sec = None
                        elif val.isdigit():
                            seg_sec = int(val) / 1_000_000.0
                        if seg_sec is not None:
                            self._emit_progress(seg_sec)
                        continue

                    # ffmpeg 进度行里带码率等数字（如 bitrate=1404.3 中含 404），
                    # 不能拿整行做关键字匹配：先解析时间，再跳过错误判断。
                    is_stats = ('frame=' in line_text and 'time=' in line_text) \
                        or ('size=' in line_text and 'time=' in line_text)
                    if is_stats:
                        time_match = re.search(r'time=(\d+):(\d+):(\d+\.?\d*)', line_text)
                        if time_match:
                            h, m, s = time_match.groups()
                            self._emit_progress(float(h) * 3600 + float(m) * 60 + float(s))
                        continue

                    low = line_text.lower()
                    if re.search(r'http error (403|404)|server returned (403|404)|'
                                 r'403 forbidden|404 not found|failed to open|no such file', low):
                        url_expired = True
                        if expired_at is None:
                            expired_at = time.time()
                        logger.warning(f"[录制] URL失效: {line_text}")
                    elif 'error' in low or 'failed' in low:
                        logger.warning(f"ffmpeg: {line_text}")

                except queue.Empty:
                    if self._stop_flag or self._pause_flag:
                        break
                    if url_expired and expired_at and (time.time() - expired_at > 6):
                        break
                    now = time.time()
                    # 兜底：不管 ffmpeg 打没打进度，只要分段文件还在长就不算卡住
                    if now - last_size_check >= 2:
                        last_size_check = now
                        try:
                            cur_size = os.path.getsize(output_path)
                            if cur_size > last_size:
                                last_size = cur_size
                                last_output = now
                        except OSError:
                            pass
                    if now - last_output > 30:
                        logger.warning("[录制] 30秒无输出，准备重连")
                        stalled = True
                        break

            self._graceful_stop()
            if self._stop_flag or self._pause_flag:
                return 'stop'
            if url_expired:
                return 'url'
            if stalled:
                return 'stall'
            return 'eof'

        except Exception as e:
            logger.warning(f"[录制] 分段异常: {e}")
            self._kill_process()
            return 'error'

    def _graceful_stop(self):
        """发送 q 让 ffmpeg 优雅退出，保证 .ts 文件完整"""
        proc = self.process
        if proc is None:
            return
        try:
            if proc.poll() is None:
                try:
                    proc.stdin.write(b'q\n')
                    proc.stdin.flush()
                except Exception:
                    pass
                try:
                    proc.wait(timeout=10)
                    self.process = None
                    return
                except Exception:
                    pass
        except Exception:
            pass
        self._kill_process()

    def _kill_process(self):
        proc = self.process
        if proc is None:
            return
        self.process = None
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except Exception:
                    proc.kill()
                    try:
                        proc.wait(timeout=3)
                    except Exception:
                        pass
        except Exception as e:
            logger.warning(f"终止进程失败: {e}")

    def _keep_part(self, temp_path):
        """保留本段临时文件，录制结束后用 concat 解复用器统一拼接。

        不再边录边把 .ts 二进制追加到主文件：每次 ffmpeg 重新起进程时
        视频 PTS 都会从接近 0 重新开始，硬拼出来的文件在部分播放器里
        会“画面停在开头的几秒、声音继续走”。
        """
        if not os.path.exists(temp_path) or os.path.getsize(temp_path) < 1024:
            try:
                if os.path.exists(temp_path):
                    os.remove(temp_path)
            except Exception:
                pass
            return 0

        try:
            seg_size = os.path.getsize(temp_path)
            self._part_paths.append(temp_path)
            logger.info(f"[录制] 分段 {len(self._part_paths) - 1} 已保存: {temp_path} "
                        f"({seg_size//1024}KB)")
            return seg_size
        except Exception as e:
            logger.warning(f"[录制] 保存分段失败: {e}")
            return 0

    def _remux_to_target(self):
        """最终把各分段合并并重封装/提取为用户选择的格式"""
        parts = [p for p in getattr(self, '_part_paths', [])
                 if os.path.exists(p) and os.path.getsize(p) >= 1024]
        if not parts:
            return

        list_path = None
        try:
            ffmpeg_path = _find_ffmpeg()
            ext = os.path.splitext(self.output_path)[1].lower()

            if len(parts) == 1:
                input_args = ['-i', parts[0]]
            else:
                list_path = f"{os.path.splitext(self.output_path)[0]}_concat.txt"
                with open(list_path, 'w', encoding='utf-8', newline='\n') as f:
                    for p in parts:
                        # concat 解复用器按文件持续时间顺延时间戳，避免分段 PTS 归零
                        f.write("file '%s'\n" % p.replace('\\', '/').replace("'", "'\\''"))
                input_args = ['-f', 'concat', '-safe', '0', '-i', list_path]

            if self.content_type == 1:
                cmd = [ffmpeg_path, '-y'] + input_args + \
                      ['-vn', '-c:a', 'copy', self.output_path]
            elif self.content_type == 2:
                cmd = [ffmpeg_path, '-y'] + input_args + \
                      ['-an', '-c:v', 'copy', self.output_path]
            elif ext in ['.mp4']:
                cmd = [ffmpeg_path, '-y'] + input_args + ['-c', 'copy']
                # HEVC 用 hvc1 标记，Windows 自带播放器/部分硬件解码器
                # 对 hev1 支持不好，会出现有声音、画面停住
                if getattr(self, '_is_hevc', False):
                    cmd += ['-tag:v', 'hvc1']
                cmd += ['-movflags', '+faststart', self.output_path]
            else:
                cmd = [ffmpeg_path, '-y'] + input_args + \
                      ['-c', 'copy', self.output_path]

            proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                **subprocess_low_priority_kwargs())
            try:
                out, _ = proc.communicate(timeout=300)
            except subprocess.TimeoutExpired:
                proc.kill()
                logger.warning("[录制] 重封装超时，分段文件已保留")
                return

            if proc.returncode != 0:
                tail = (out or b'').decode('utf-8', 'ignore').strip().splitlines()[-8:]
                logger.warning(f"[录制] 重封装失败({proc.returncode}): {' | '.join(tail)}")
                return

            if os.path.exists(self.output_path) and os.path.getsize(self.output_path) > 1024:
                for p in parts:
                    try:
                        os.remove(p)
                    except Exception:
                        pass
                if list_path and os.path.exists(list_path):
                    try:
                        os.remove(list_path)
                    except Exception:
                        pass
                logger.info(f"[录制] 已转封装: {self.output_path}")
        except Exception as e:
            logger.warning(f"[录制] 重封装失败: {e}")

    def _handle_retry(self, current_url):
        """直播流中断后刷新地址，返回新URL；刷新失败返回None结束录制"""
        if not self.url_refresher:
            logger.warning("[录制] 直播流中断，且未配置URL刷新，结束录制")
            self.status_changed.emit("直播流中断，录制结束")
            return None
        if self._retry_count >= self._max_retries:
            logger.warning(f"[录制] 已重连 {self._retry_count} 次仍未恢复，结束录制")
            self.status_changed.emit("多次重连失败，录制结束")
            return None

        self._retry_count += 1
        self.status_changed.emit(
            f"直播流中断，正在重连 ({self._retry_count}/{self._max_retries})...")

        new_url = None
        for _ in range(3):
            try:
                new_url = self.url_refresher()
                if new_url:
                    break
            except Exception as e:
                logger.warning(f"[录制] 刷新URL失败: {e}")
            time.sleep(2)

        if new_url:
            logger.info("[录制] 已获取新URL，继续录制")
            self.status_changed.emit("已获取新URL，继续录制...")
            return new_url

        logger.warning("[录制] 刷新直播流地址失败（可能已下播），结束录制")
        self.status_changed.emit("刷新URL失败，录制结束")
        return None

    def _do_pause(self):
        self.status_changed.emit("暂停录制中...")
        while self._pause_flag and not self._stop_flag:
            time.sleep(0.5)
        if not self._stop_flag:
            self.status_changed.emit("继续录制中...")

    def stop(self):
        self._stop_flag = True
        self._pause_flag = False

    def pause(self):
        self._pause_flag = True

    def resume(self):
        self._pause_flag = False


class ReplayDownloadThread(QThread):
    """直播回放下载线程"""
    progress_updated = pyqtSignal(int, str)
    download_finished = pyqtSignal(bool, str)
    error_occurred = pyqtSignal(str)

    def __init__(self, url, output_path, use_ffmpeg=False, content_type=0):
        super().__init__()
        self.url = url
        self.output_path = output_path
        self.use_ffmpeg = use_ffmpeg
        self.content_type = content_type
        self._stop_flag = False

    def run(self):
        if self.use_ffmpeg:
            self._download_with_ffmpeg()
        else:
            self._download_with_http()

    def _download_with_http(self):
        """使用HTTP直接下载"""
        try:
            import requests
            self.progress_updated.emit(0, "开始下载回放...")
            resp = requests.get(self.url, stream=True, timeout=30,
                                headers={'User-Agent': 'Mozilla/5.0'})
            resp.raise_for_status()

            total = int(resp.headers.get('content-length', 0))
            downloaded = 0
            start_time = time.time()

            with open(self.output_path, 'wb') as f:
                for chunk in resp.iter_content(chunk_size=1024 * 1024):
                    if self._stop_flag:
                        break
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total > 0:
                            pct = int(downloaded * 100 / total)
                            speed = downloaded / (time.time() - start_time + 0.1) / 1024 / 1024
                            self.progress_updated.emit(pct, f"下载中 {pct}%  {speed:.1f} MB/s")
                        else:
                            speed = downloaded / (time.time() - start_time + 0.1) / 1024 / 1024
                            self.progress_updated.emit(-1, f"已下载 {downloaded/1024/1024:.1f} MB  {speed:.1f} MB/s")

            if self._stop_flag:
                self.download_finished.emit(False, "下载已取消")
            else:
                if self.content_type != 0:
                    self._post_process()
                self.download_finished.emit(True, f"下载完成: {self.output_path}")

        except Exception as e:
            self.error_occurred.emit(f"下载失败: {str(e)}")

    def _post_process(self):
        """下载完成后按 content_type 提取音频或去除音频"""
        ffmpeg_path = _find_ffmpeg()
        if not ffmpeg_path or not os.path.exists(ffmpeg_path):
            logger.warning("[回放] 未找到 ffmpeg，跳过后处理")
            return
        try:
            tmp_path = self.output_path + ".tmp"
            if self.content_type == 1:
                cmd = [ffmpeg_path, '-y', '-i', self.output_path,
                       '-vn', '-c:a', 'copy', tmp_path]
            elif self.content_type == 2:
                cmd = [ffmpeg_path, '-y', '-i', self.output_path,
                       '-an', '-c:v', 'copy', tmp_path]
            else:
                return
            proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                **subprocess_low_priority_kwargs())
            proc.wait(timeout=300)
            if os.path.exists(tmp_path) and os.path.getsize(tmp_path) > 1024:
                os.replace(tmp_path, self.output_path)
                logger.info(f"[回放] 已后处理: {self.output_path}")
            else:
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass
        except Exception as e:
            logger.warning(f"[回放] 后处理失败: {e}")

    def _download_with_ffmpeg(self):
        """使用ffmpeg下载"""
        ffmpeg_path = _find_ffmpeg()
        if not ffmpeg_path or not os.path.exists(ffmpeg_path):
            self._download_with_http()
            return

        try:
            base_cmd = [ffmpeg_path, '-y',
                        '-protocol_whitelist', 'concat,file,http,https,tcp,tls,crypto',
                        '-i', self.url]
            if self.content_type == 1:
                cmd = base_cmd + ['-vn', '-c:a', 'copy', self.output_path]
            elif self.content_type == 2:
                cmd = base_cmd + ['-an', '-c:v', 'copy', self.output_path]
            else:
                cmd = base_cmd + ['-c', 'copy', '-bsf:a', 'aac_adtstoasc',
                                  '-movflags', '+faststart', self.output_path]

            self.progress_updated.emit(0, "开始下载回放（ffmpeg）...")
            logger.info(f"ffmpeg下载回放: {' '.join(cmd[:6])}...")

            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                **subprocess_low_priority_kwargs()
            )

            for line in iter(process.stdout.readline, b''):
                if self._stop_flag:
                    break
                line_text = line.decode('utf-8', errors='ignore').strip()
                if line_text:
                    time_match = re.search(r'time=(\d+):(\d+):(\d+\.\d+)', line_text)
                    if time_match:
                        h, m, s = time_match.groups()
                        time_str = f"{int(h):02d}:{int(m):02d}:{int(s):05.2f}"
                        self.progress_updated.emit(-1, f"下载中 {time_str}")

            if self._stop_flag:
                try:
                    process.terminate()
                    process.wait(timeout=5)
                except Exception:
                    try:
                        process.kill()
                    except Exception:
                        pass
                self.download_finished.emit(False, "下载已取消")
            else:
                ret = process.wait()
                if ret == 0:
                    self.download_finished.emit(True, f"下载完成: {self.output_path}")
                else:
                    self.error_occurred.emit(f"ffmpeg下载失败（代码 {ret}）")

        except Exception as e:
            self.error_occurred.emit(f"ffmpeg下载错误: {str(e)}")

    def stop(self):
        self._stop_flag = True


class LiveTab(QWidget):
    """直播功能 Tab 页"""

    _query_done_signal = pyqtSignal(bool, object)
    _stream_done_signal = pyqtSignal(bool, object)
    _record_error_signal = pyqtSignal(str)
    _start_record_signal = pyqtSignal(str, str, str, int)
    _replay_list_signal = pyqtSignal(object)
    _replay_url_signal = pyqtSignal(object, str, str, int)
    _error_signal = pyqtSignal(str)

    def __init__(self, config=None, parent=None):
        super().__init__(parent)
        self.config = config
        self.parent_window = parent
        self.live_parser = None
        self.record_threads = {}
        self._record_task_counter = 0
        self.replay_download_thread = None
        self._recording_session_id = None
        self._init_parser()
        self._init_ui()
        self._init_network()

        self._query_done_signal.connect(self._on_query_done)
        self._stream_done_signal.connect(self._on_stream_done)
        self._record_error_signal.connect(self._on_record_error_main)
        self._start_record_signal.connect(self._do_start_record)
        self._replay_list_signal.connect(self._on_replay_list_loaded)
        self._replay_url_signal.connect(self._on_replay_url_ready)
        self._error_signal.connect(self._on_error_msg)

    def _load_cookie_txt(self):
        """从 cookie.txt 读取完整登录 cookie"""
        cookies = {}
        csrf_token = ""
        cookie_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cookie.txt")
        if not os.path.exists(cookie_path):
            cookie_path = os.path.join(os.getcwd(), "cookie.txt")
        if os.path.exists(cookie_path):
            try:
                with open(cookie_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                if isinstance(data, list):
                    for item in data:
                        if isinstance(item, dict) and "name" in item and "value" in item:
                            name = item["name"].strip()
                            value = item["value"]
                            if name:
                                cookies[name] = value
                                if name == 'bili_jct':
                                    csrf_token = value
            except Exception as e:
                logger.warning(f"读取 cookie.txt 失败: {e}")
        return cookies, csrf_token

    def _get_cookies_from_parent(self):
        """合并主窗口 parser 与 cookie.txt 的 cookie，确保登录态完整"""
        cookies = {}
        csrf_token = ""
        sources = []

        file_cookies, file_csrf = self._load_cookie_txt()
        if file_cookies:
            cookies.update(file_cookies)
            if file_csrf:
                csrf_token = file_csrf
            sources.append("cookie.txt")

        parent = getattr(self, 'parent_window', None)
        parent_parser = getattr(parent, 'parser', None) if parent else None
        essential_keys = {'SESSDATA', 'bili_jct', 'DedeUserID', 'DedeUserID__ckMd5'}
        if parent_parser and hasattr(parent_parser, 'cookies') and parent_parser.cookies:
            for k, v in parent_parser.cookies.items():
                if k in essential_keys and k in file_cookies and file_cookies[k]:
                    continue
                cookies[k] = v
                if k == 'bili_jct':
                    csrf_token = v
            sources.append("parent_parser")

        if not cookies and self.config:
            cookie_str = self.config.get_app_setting("cookie", "") or ""
            if cookie_str:
                for pair in cookie_str.split(';'):
                    pair = pair.strip()
                    if '=' in pair:
                        k, v = pair.split('=', 1)
                        k = k.strip()
                        v = v.strip()
                        if k:
                            cookies[k] = v
                            if k == 'bili_jct':
                                csrf_token = v
                if cookies:
                    sources.append("config")

        return cookies, csrf_token, "+".join(sources) if sources else "none"

    def _init_parser(self):
        """初始化直播解析器"""
        if LiveParser is None:
            return
        cookies, csrf_token, source = self._get_cookies_from_parent()
        self.live_parser = LiveParser(config=self.config, cookies=cookies, csrf_token=csrf_token)
        logger.info(f"直播Tab初始化，来源={source}, Cookie字段数: {len(cookies)}")

    def _refresh_cookies(self):
        """刷新直播解析器的Cookie"""
        if not self.live_parser:
            return
        cookies, csrf_token, source = self._get_cookies_from_parent()
        if cookies:
            self.live_parser.update_cookies(cookies, csrf_token)
            logger.info(f"直播Tab Cookie已刷新，来源={source}, 字段数: {len(cookies)}")

    def _init_network(self):
        """初始化网络管理器"""
        self.network_manager = QNetworkAccessManager()
        self._pending_covers = {}

    def _init_ui(self):
        """初始化UI"""
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(scale(2))
        main_layout.setContentsMargins(scale(0), scale(0), scale(0), scale(0))

        self.sub_tabs = QTabWidget()
        self.sub_tabs.setStyleSheet(scale_style("""
            QTabWidget { background-color: white; }
            QTabBar { background-color: #f8f9fa; border-bottom: 1px solid #dee2e6; }
            QTabBar::tab {
                background-color: #f8f9fa; color: #6c757d;
                padding: 6px 16px; border: 1px solid #dee2e6; border-bottom: none;
                border-top-left-radius: 4px; border-top-right-radius: 4px;
                margin-right: 2px; font-size: 12px;
            }
            QTabBar::tab:hover { background-color: #e9ecef; color: #495057; }
            QTabBar::tab:selected { background-color: white; color: #2563eb; border-color: #409eff; border-bottom-color: white; }
            QTabWidget::pane {
                background-color: white; border: 1px solid #dee2e6; border-top: none;
                border-radius: 0 0 4px 4px; padding: 0px;
            }
        """))

        self.sub_tabs.addTab(self._create_info_tab(), "直播间信息")
        self.sub_tabs.addTab(self._create_record_tab(), "直播录制")
        self.sub_tabs.addTab(self._create_replay_tab(), "回放下载")

        main_layout.addWidget(self.sub_tabs)

        self.status_label = QLabel("就绪")
        self.status_label.setStyleSheet(scale_style("font-size: 11px; color: #6c757d; padding: 1px;"))
        main_layout.addWidget(self.status_label)

    _GB = """
        QGroupBox {
            font-size: 12px; font-weight: 600; color: #555;
            border: 1px solid #e0e4ea; border-radius: 6px;
            margin-top: 12px; padding: 8px;
        }
        QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; }
    """

    def _create_info_tab(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(scale(10))
        layout.setContentsMargins(scale(12), scale(12), scale(12), scale(12))

        input_group = QGroupBox("查询直播间")
        input_group.setStyleSheet(scale_style(self._GB))
        input_layout = QHBoxLayout(input_group)
        input_layout.setSpacing(scale(8))
        input_layout.setContentsMargins(scale(10), scale(14), scale(10), scale(10))

        input_layout.addWidget(QLabel("房间号:"))
        self.room_id_input = QLineEdit()
        self.room_id_input.setPlaceholderText("输入房间号")
        self.room_id_input.setMinimumHeight(scale(30))
        self.room_id_input.setStyleSheet(scale_style("padding: 4px 8px;"))
        self.room_id_input.returnPressed.connect(self._query_room_info)
        input_layout.addWidget(self.room_id_input, stretch=1)

        self.query_btn = QPushButton("查询")
        self.query_btn.setStyleSheet(scale_style(
            "padding: 6px 16px; background-color: #00a1d6; color: white; border: none; border-radius: 4px; font-size: 12px; font-weight: 500;"))
        self.query_btn.setMinimumHeight(scale(30))
        self.query_btn.clicked.connect(self._query_room_info)
        input_layout.addWidget(self.query_btn)

        layout.addWidget(input_group)

        info_group = QGroupBox("直播间信息")
        info_group.setStyleSheet(scale_style(self._GB))
        info_layout = QGridLayout(info_group)
        info_layout.setSpacing(scale(8))
        info_layout.setContentsMargins(scale(10), scale(14), scale(10), scale(10))

        self.cover_label = QLabel()
        self.cover_label.setFixedSize(scale(120), scale(80))
        self.cover_label.setStyleSheet(scale_style("border: 1px solid #dee2e6; border-radius: 4px; background: #f8f9fa;"))
        self.cover_label.setAlignment(Qt.AlignCenter)
        self.cover_label.setText("封面")
        info_layout.addWidget(self.cover_label, 0, 0, 4, 1)

        self.info_labels = {}
        fields = [
            ("title", "标题"), ("uname", "主播"), ("room_id", "房间号"),
            ("short_id", "短号"), ("live_status_text", "状态"),
            ("area_name", "分区"), ("online", "人气"),
            ("live_time", "开播时间"), ("description", "简介"),
        ]
        for i, (key, label) in enumerate(fields):
            row = i % 4
            col = (i // 4) * 2 + 1
            lbl = QLabel(f"{label}:")
            lbl.setStyleSheet(scale_style("font-size: 11px;"))
            info_layout.addWidget(lbl, row, col)
            val_label = QLabel("-")
            val_label.setStyleSheet(scale_style("font-size: 11px;"))
            self.info_labels[key] = val_label
            info_layout.addWidget(val_label, row, col + 1)

        layout.addWidget(info_group)

        stream_group = QGroupBox("直播流")
        stream_group.setStyleSheet(scale_style(self._GB))
        stream_layout = QVBoxLayout(stream_group)
        stream_layout.setSpacing(scale(8))
        stream_layout.setContentsMargins(scale(10), scale(14), scale(10), scale(10))

        q_layout = QHBoxLayout()
        q_layout.setSpacing(scale(8))
        q_layout.addWidget(QLabel("画质:"))
        self.quality_combo = QComboBox()
        self.quality_combo.setMinimumWidth(scale(100))
        self.quality_combo.setMinimumHeight(scale(30))
        self.quality_combo.setStyleSheet(scale_style("padding: 2px 6px;"))
        q_layout.addWidget(self.quality_combo)
        q_layout.addStretch()

        self.get_stream_btn = QPushButton("获取直播流")
        self.get_stream_btn.setStyleSheet(scale_style(
            "padding: 6px 14px; background-color: #28a745; color: white; border: none; border-radius: 4px; font-size: 12px; font-weight: 500;"))
        self.get_stream_btn.setMinimumHeight(scale(30))
        self.get_stream_btn.clicked.connect(self._get_live_stream)
        q_layout.addWidget(self.get_stream_btn)

        self.copy_url_btn = QPushButton("复制URL")
        self.copy_url_btn.setStyleSheet(scale_style(
            "padding: 6px 14px; background-color: #6c757d; color: white; border: none; border-radius: 4px; font-size: 12px;"))
        self.copy_url_btn.setMinimumHeight(scale(30))
        self.copy_url_btn.clicked.connect(self._copy_stream_url)
        q_layout.addWidget(self.copy_url_btn)

        self.play_in_player_btn = QPushButton("播放器查看")
        self.play_in_player_btn.setStyleSheet(scale_style(
            "padding: 6px 14px; background-color: #e6a23c; color: white; border: none; border-radius: 4px; font-size: 12px;"))
        self.play_in_player_btn.setMinimumHeight(scale(30))
        self.play_in_player_btn.clicked.connect(self._play_in_stream_player)
        q_layout.addWidget(self.play_in_player_btn)

        stream_layout.addLayout(q_layout)

        self.stream_url_text = QTextEdit()
        self.stream_url_text.setReadOnly(True)
        self.stream_url_text.setMaximumHeight(scale(50))
        self.stream_url_text.setStyleSheet(scale_style("font-size: 10px; background: #f8f9fa;"))
        stream_layout.addWidget(self.stream_url_text)

        layout.addWidget(stream_group)
        layout.addStretch()
        scroll.setWidget(tab)
        return scroll

    def _query_room_info(self):
        """查询直播间信息"""
        raw_input = self.room_id_input.text().strip()
        if not raw_input:
            QMessageBox.warning(self, "提示", "请输入房间号")
            return
        match = re.search(r'live\.bilibili\.com/(\d+)', raw_input, re.IGNORECASE)
        room_id = match.group(1) if match else raw_input
        if room_id != raw_input:
            self.room_id_input.setText(room_id)
        if not self.live_parser:
            QMessageBox.warning(self, "提示", "直播解析器未初始化")
            return

        self.query_btn.setEnabled(False)
        self.status_label.setText("正在查询...")
        logger.info(f"开始查询直播间，房间号: {room_id}")

        self._refresh_cookies()

        def worker():
            try:
                init_result = self.live_parser.room_init(room_id)
                if not init_result["success"]:
                    logger.warning(f"room_init 失败: {init_result.get('error')}")
                    self._query_done_signal.emit(False, init_result.get("error", "查询失败"))
                    return

                init_data = init_result["data"]
                real_room_id = init_data["room_id"]
                self._room_id = real_room_id
                uid = init_data["uid"]
                logger.info(f"room_init 成功: 真实房间号={real_room_id}, 主播UID={uid}")

                info_result = self.live_parser.get_room_info(real_room_id)
                if not info_result["success"]:
                    logger.warning(f"get_room_info 失败: {info_result.get('error')}")
                    self._query_done_signal.emit(False, info_result.get("error", "查询失败"))
                    return

                room_data = info_result["data"]
                logger.info(f"get_room_info 成功: 标题={room_data.get('title')}, 状态={room_data.get('live_status_text')}")

                master_result = self.live_parser.get_master_info(uid)
                if master_result["success"]:
                    master_data = master_result["data"]
                    room_data["uname"] = master_data.get("uname", "-")
                    room_data["face"] = master_data.get("face", "")
                    logger.info(f"get_master_info 成功: 主播={room_data['uname']}")
                else:
                    room_data["uname"] = "-"
                    room_data["face"] = ""
                    logger.warning(f"get_master_info 失败: {master_result.get('error')}")

                self._query_done_signal.emit(True, room_data)
            except Exception as e:
                logger.exception("查询直播间异常")
                self._query_done_signal.emit(False, f"内部错误: {e}")

        threading.Thread(target=worker, daemon=True).start()

    def _on_query_done(self, success, data):
        """查询完成回调"""
        logger.info(f"_on_query_done 被调用: success={success}")
        self.query_btn.setEnabled(True)
        if not success:
            self.status_label.setText(f"查询失败: {data}")
            return

        self.status_label.setText("查询成功")
        self._current_room_data = data

        try:
            for key, label in self.info_labels.items():
                val = data.get(key, "-")
                if key == "online" and isinstance(val, (int, float)) and val > 0:
                    label.setText(f"{val:,}")
                else:
                    label.setText(str(val) if val else "-")

            cover_url = data.get("user_cover", "")
            if cover_url:
                self._load_cover_image(cover_url)

            if data.get("live_status") == 1:
                self.status_label.setText("直播中！自动获取直播流...")
                QTimer.singleShot(300, self._get_live_stream)
            else:
                self.status_label.setText(f"当前状态: {data.get('live_status_text', '未知')}")
        except Exception as e:
            logger.exception("更新直播间UI失败")
            self.status_label.setText(f"显示失败: {e}")

    def _on_error_msg(self, msg):
        """通用错误消息处理"""
        self.status_label.setText(msg)

    def _load_cover_image(self, url):
        """异步加载封面图"""
        if not url:
            return
        try:
            from PyQt5.QtCore import QUrl
            reply = self.network_manager.get(QNetworkRequest(QUrl(url)))
            self._pending_covers[reply] = self.cover_label
            reply.finished.connect(lambda: self._on_cover_loaded(reply))
        except Exception as e:
            logger.warning(f"加载封面失败: {e}")

    def _on_cover_loaded(self, reply):
        """封面图加载完成"""
        label = self._pending_covers.pop(reply, None)
        if not label:
            reply.deleteLater()
            return
        try:
            if reply.error() == QNetworkReply.NoError:
                data = reply.readAll()
                pixmap = QPixmap()
                if pixmap.loadFromData(data):
                    label.setPixmap(pixmap.scaled(
                        label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        except Exception as e:
            logger.warning(f"封面显示失败: {e}")
        finally:
            reply.deleteLater()

    def _get_live_stream(self):
        """获取直播流"""
        if not hasattr(self, '_current_room_data') or not self._current_room_data:
            QMessageBox.warning(self, "提示", "请先查询直播间信息")
            return

        room_data = self._current_room_data
        if room_data.get("live_status") != 1:
            QMessageBox.warning(self, "提示", "当前未在直播中")
            return

        room_id = room_data.get("room_id")
        if not room_id:
            return

        self.get_stream_btn.setEnabled(False)
        self.status_label.setText("获取直播流中...")

        self._refresh_cookies()

        def worker():
            try:
                qn = self.quality_combo.currentData()
                if qn is None:
                    qn = 10000
                logger.info(f"开始获取直播流，房间号: {room_id}, 画质: {qn}")
                result = self.live_parser.get_live_stream_url(room_id, platform="h5", qn=qn)
                if not result["success"]:
                    self._stream_done_signal.emit(False, result.get("error", "获取失败"))
                    return

                data = result["data"]
                self._stream_done_signal.emit(True, data)
            except Exception as e:
                logger.exception("获取直播流异常")
                self._stream_done_signal.emit(False, f"内部错误: {e}")

        threading.Thread(target=worker, daemon=True).start()

    def _on_stream_done(self, success, data):
        """获取直播流完成"""
        try:
            self.get_stream_btn.setEnabled(True)
            if not success:
                self.status_label.setText(f"获取失败: {data}")
                return

            if isinstance(data, dict) and data.get("for_playback"):
                url = data.get("stream_url", "")
                if url:
                    parent = self.parent_window
                    if parent and hasattr(parent, 'open_stream_player'):
                        parent.open_stream_player(url)
                        self.status_label.setText("已打开回放播放器")
                    else:
                        from PyQt5.QtWidgets import QApplication
                        QApplication.clipboard().setText(url)
                        QMessageBox.information(self, "提示", "播放器未加载，URL已复制到剪贴板")
                return

            prev_qn = self.quality_combo.currentData()
            self.quality_combo.clear()
            quality_desc = data.get("quality_description", [])
            current_qn_found = False
            for q in quality_desc:
                qn_val = int(q.get("qn", 0))
                desc = q.get("desc", "")
                self.quality_combo.addItem(f"{desc} ({qn_val})", qn_val)
                if prev_qn is not None and qn_val == prev_qn:
                    current_qn_found = True
                    self.quality_combo.setCurrentIndex(self.quality_combo.count() - 1)
            
            if not current_qn_found:
                current_qn = data.get("current_qn")
                if current_qn:
                    for i in range(self.quality_combo.count()):
                        if self.quality_combo.itemData(i) == current_qn:
                            self.quality_combo.setCurrentIndex(i)
                            break

            stream_urls = data.get("stream_urls", [])
            if stream_urls:
                def _sort_key(u):
                    fmt = u.get("format", "")
                    codec = u.get("codec", "")
                    fmt_prio = 2 if "fmp4" in fmt else (1 if "ts" in fmt or "hls" in fmt.lower() else 0)
                    codec_prio = 0 if "avc" in codec or "h264" in codec else 1
                    return (-fmt_prio, -codec_prio)
                sorted_urls = sorted(stream_urls, key=_sort_key)
                url_text = "\n".join(
                    f"[{u.get('cdn_name', '?')}/{u.get('format', '?')}/{u.get('codec', '?')}] {u['url']}"
                    for u in sorted_urls
                )
                self.stream_url_text.setPlainText(url_text)
                self._current_stream_url = sorted_urls[0]["url"]
                self._current_actual_qn = data.get("current_qn")
                self._current_requested_qn = prev_qn
                self.status_label.setText("获取成功，自动打开播放器...")
                QTimer.singleShot(200, self._play_in_stream_player)
            else:
                self.stream_url_text.setPlainText("未获取到直播流URL")
                self.status_label.setText("未获取到直播流")
        except Exception as e:
            logger.exception("显示直播流失败")
            self.status_label.setText(f"显示失败: {e}")

    def _copy_stream_url(self):
        """复制流URL到剪贴板"""
        url = getattr(self, '_current_stream_url', '')
        if not url:
            QMessageBox.warning(self, "提示", "没有可复制的URL")
            return
        from PyQt5.QtWidgets import QApplication
        QApplication.clipboard().setText(url)
        self.status_label.setText("URL已复制到剪贴板")

    def _play_in_stream_player(self):
        """在流媒体播放器中查看"""
        url = getattr(self, '_current_stream_url', '')
        if not url:
            QMessageBox.warning(self, "提示", "请先获取直播流URL")
            return
        parent = self.parent_window
        if parent and hasattr(parent, 'open_stream_player'):
            def refresher():
                try:
                    room_id = getattr(self, '_room_id', '')
                    if not room_id:
                        return None
                    qn = self.quality_combo.currentData()
                    result = self.live_parser.get_live_stream_url(room_id, platform="h5", qn=qn)
                    if result.get("success"):
                        urls = result.get("data", {}).get("stream_urls", [])
                        if urls:
                            hls_urls = [u for u in urls if "fmp4" in u.get("format", "") or "ts" in u.get("format", "")]
                            best = hls_urls[0] if hls_urls else urls[0]
                            new_url = best["url"]
                            self._current_stream_url = new_url
                            return new_url
                    return None
                except Exception as e:
                    logger.warning(f"[live_tab] 刷新直播流URL失败: {e}")
                    return None
            parent.open_stream_player(url, url_refresher=refresher)
            self.status_label.setText("已打开流媒体播放器")
        else:
            from PyQt5.QtWidgets import QApplication
            QApplication.clipboard().setText(url)
            QMessageBox.information(self, "提示", "流媒体播放器未加载，URL已复制到剪贴板")

    def _create_record_tab(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(scale(10))
        layout.setContentsMargins(scale(12), scale(12), scale(12), scale(12))

        settings_group = QGroupBox("录制设置")
        settings_group.setStyleSheet(scale_style(self._GB))
        settings_layout = QGridLayout(settings_group)
        settings_layout.setSpacing(scale(10))
        settings_layout.setContentsMargins(scale(12), scale(16), scale(12), scale(12))
        settings_layout.setVerticalSpacing(scale(12))

        settings_layout.addWidget(QLabel("房间号:"), 0, 0)
        self.record_room_input = QLineEdit()
        self.record_room_input.setPlaceholderText("直播间房间号")
        self.record_room_input.setMinimumHeight(scale(32))
        self.record_room_input.setStyleSheet(scale_style("padding: 4px 8px;"))
        settings_layout.addWidget(self.record_room_input, 0, 1)

        settings_layout.addWidget(QLabel("流格式:"), 0, 2)
        self.format_combo = QComboBox()
        self.format_combo.addItem("FLV (http-flv，推荐)", "flv")
        self.format_combo.addItem("HLS (m3u8)", "hls")
        self.format_combo.setMinimumHeight(scale(32))
        self.format_combo.setToolTip("FLV 为单进程连续录制，稳定性最好；HLS 断流时会分段录制后自动拼接")
        self.format_combo.setStyleSheet(scale_style("padding: 2px 6px;"))
        settings_layout.addWidget(self.format_combo, 0, 3)

        settings_layout.addWidget(QLabel("画质:"), 1, 0)
        self.record_quality_combo = QComboBox()
        self.record_quality_combo.addItem("杜比", 30000)
        self.record_quality_combo.addItem("4K", 20000)
        self.record_quality_combo.addItem("原画", 10000)
        self.record_quality_combo.addItem("蓝光", 400)
        self.record_quality_combo.addItem("超清", 250)
        self.record_quality_combo.addItem("高清", 150)
        self.record_quality_combo.addItem("流畅", 80)
        self.record_quality_combo.setCurrentIndex(2)
        self.record_quality_combo.setMinimumHeight(scale(32))
        self.record_quality_combo.setStyleSheet(scale_style("padding: 2px 6px;"))
        settings_layout.addWidget(self.record_quality_combo, 1, 1)

        settings_layout.addWidget(QLabel("录制时长:"), 1, 2)
        duration_layout = QHBoxLayout()
        self.duration_spin = QSpinBox()
        self.duration_spin.setRange(0, 86400)
        self.duration_spin.setSuffix(" 秒")
        self.duration_spin.setValue(0)
        self.duration_spin.setMinimumHeight(scale(32))
        self.duration_spin.setToolTip("0 = 一直录制直到手动停止")
        duration_layout.addWidget(self.duration_spin)
        self.duration_label = QLabel("(0=手动停止)")
        self.duration_label.setStyleSheet(scale_style("font-size: 11px; color: #6c757d;"))
        duration_layout.addWidget(self.duration_label)
        settings_layout.addLayout(duration_layout, 1, 3)

        settings_layout.addWidget(QLabel("保存到:"), 2, 0)
        self.save_path_input = QLineEdit()
        default_path = os.path.join(os.getcwd(), "直播录制")
        self.save_path_input.setText(default_path)
        self.save_path_input.setMinimumHeight(scale(32))
        self.save_path_input.setStyleSheet(scale_style("padding: 4px 8px;"))
        settings_layout.addWidget(self.save_path_input, 2, 1, 1, 2)

        self.browse_btn = QPushButton("浏览...")
        self.browse_btn.setMinimumHeight(scale(32))
        self.browse_btn.setStyleSheet(scale_style("padding: 4px 12px; border: 1px solid #d9d9d9; border-radius: 4px; background: #fff;"))
        self.browse_btn.clicked.connect(self._browse_save_path)
        settings_layout.addWidget(self.browse_btn, 2, 3)

        layout.addWidget(settings_group)

        control_layout = QHBoxLayout()
        control_layout.setSpacing(scale(10))
        self.start_record_btn = QPushButton("开始录制")
        self.start_record_btn.setStyleSheet(scale_style(
            "padding: 8px 20px; background-color: #dc3545; color: white; border: none; border-radius: 4px; font-size: 13px; font-weight: bold;"))
        self.start_record_btn.setMinimumHeight(scale(36))
        self.start_record_btn.clicked.connect(self._start_recording)
        control_layout.addWidget(self.start_record_btn)

        self.pause_record_btn = QPushButton("暂停")
        self.pause_record_btn.setStyleSheet(scale_style(
            "padding: 8px 16px; background-color: #ffc107; color: #333; border: none; border-radius: 4px; font-size: 13px;"))
        self.pause_record_btn.setMinimumHeight(scale(36))
        self.pause_record_btn.clicked.connect(self._pause_recording)
        self.pause_record_btn.setEnabled(False)
        control_layout.addWidget(self.pause_record_btn)

        self.stop_record_btn = QPushButton("停止录制")
        self.stop_record_btn.setStyleSheet(scale_style(
            "padding: 8px 20px; background-color: #6c757d; color: white; border: none; border-radius: 4px; font-size: 13px;"))
        self.stop_record_btn.setMinimumHeight(scale(36))
        self.stop_record_btn.clicked.connect(self._stop_recording)
        self.stop_record_btn.setEnabled(False)
        control_layout.addWidget(self.stop_record_btn)

        control_layout.addStretch()
        layout.addLayout(control_layout)

        status_group = QGroupBox("录制状态")
        status_group.setStyleSheet(scale_style(self._GB))
        status_layout = QVBoxLayout(status_group)
        status_layout.setSpacing(scale(10))
        status_layout.setContentsMargins(scale(12), scale(16), scale(12), scale(12))

        self.record_status_label = QLabel("未开始录制")
        self.record_status_label.setStyleSheet(scale_style("font-size: 13px; font-weight: bold; color: #6c757d;"))
        self.record_status_label.setAlignment(Qt.AlignCenter)
        status_layout.addWidget(self.record_status_label)

        self.record_time_label = QLabel("00:00:00")
        self.record_time_label.setStyleSheet(scale_style("font-size: 24px; font-weight: bold; color: #00a1d6;"))
        self.record_time_label.setAlignment(Qt.AlignCenter)
        status_layout.addWidget(self.record_time_label)

        self.record_progress = QProgressBar()
        self.record_progress.setRange(0, 100)
        self.record_progress.setMinimumHeight(scale(20))
        status_layout.addWidget(self.record_progress)

        layout.addWidget(status_group)
        layout.addStretch()
        scroll.setWidget(tab)
        return scroll

    def _browse_save_path(self):
        """浏览保存路径"""
        path = QFileDialog.getExistingDirectory(self, "选择保存目录", self.save_path_input.text())
        if path:
            self.save_path_input.setText(path)

    def _start_recording(self):
        """开始录制"""
        room_id = self.record_room_input.text().strip()
        if not room_id:
            QMessageBox.warning(self, "提示", "请输入房间号")
            return

        save_path = self.save_path_input.text().strip()
        if not save_path or not os.path.isdir(save_path):
            QMessageBox.warning(self, "提示", "请选择有效的保存目录")
            return

        if not self.live_parser:
            QMessageBox.warning(self, "提示", "直播解析器未初始化")
            return

        self.start_record_btn.setEnabled(False)
        self.pause_record_btn.setEnabled(True)
        self.stop_record_btn.setEnabled(True)
        self.record_status_label.setText("正在获取直播流...")
        self.record_time_label.setText("00:00:00")

        self._refresh_cookies()
        self.record_progress.setValue(0)

        format_type = self.format_combo.currentData()
        qn = self.record_quality_combo.currentData()
        duration = self.duration_spin.value()

        def worker():
            init_result = self.live_parser.room_init(room_id)
            if not init_result["success"]:
                self._on_record_error(init_result.get("error", "房间号查询失败"))
                return

            real_room_id = init_result["data"]["room_id"]
            live_status = init_result["data"]["live_status"]

            if live_status != 1:
                self._on_record_error("当前未在直播中")
                return

            platform = "h5" if format_type == "hls" else "web"
            stream_result = self.live_parser.get_live_stream_url(real_room_id, platform=platform, qn=qn)
            if not stream_result["success"]:
                self._on_record_error(stream_result.get("error", "获取直播流失败"))
                return

            stream_urls = stream_result["data"].get("stream_urls", [])
            if not stream_urls:
                self._on_record_error("未获取到直播流URL")
                return

            picked = _pick_record_stream(stream_urls, format_type)
            if not picked:
                self._on_record_error("未获取到可用的直播流")
                return
            if format_type == "flv" and picked.get("format") != "flv":
                # 该场直播没有 FLV 源，自动退回 HLS 录制
                format_type = "hls"
                platform = "h5"
            stream_url = picked["url"]
            is_hevc = (picked.get("codec") or "").lower() == "hevc" \
                or "hevc" in stream_url.lower()

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            ext = "mp4"
            filename = f"live_{room_id}_{timestamp}.{ext}"
            output_path = os.path.join(save_path, filename)

            def url_refresher():
                try:
                    result = self.live_parser.get_live_stream_url(real_room_id, platform=platform, qn=qn)
                    if result.get("success"):
                        urls = result.get("data", {}).get("stream_urls", [])
                        best = _pick_record_stream(urls, format_type)
                        if best:
                            return best["url"]
                    return None
                except Exception as e:
                    logger.warning(f"[录制] 刷新URL失败: {e}")
                    return None

            title = f"直播间 {room_id}"
            try:
                info_result = self.live_parser.get_room_info(real_room_id)
                if info_result.get("success"):
                    title = info_result["data"].get("title", title)
            except Exception:
                pass

            self._pending_record_info = {
                "room_id": room_id, "title": title,
                "output_path": output_path, "stream_url": stream_url,
                "format_type": format_type, "duration": duration,
                "is_hevc": is_hevc,
            }

            self._start_ffmpeg_record(stream_url, output_path, format_type, duration)

        threading.Thread(target=worker, daemon=True).start()

    def _on_record_error(self, msg):
        """录制错误回调"""
        self._record_error_signal.emit(msg)

    def _on_record_error_main(self, msg):
        self.start_record_btn.setEnabled(True)
        self.pause_record_btn.setEnabled(False)
        self.stop_record_btn.setEnabled(False)
        self.record_status_label.setText(f"错误: {msg}")
        self.record_status_label.setStyleSheet(scale_style("font-size: 14px; font-weight: bold; color: #dc3545;"))
        self.status_label.setText(msg)
        self._cleanup_recording_session()

    def _start_ffmpeg_record(self, stream_url, output_path, format_type, duration):
        """启动 ffmpeg 录制"""
        self._start_record_signal.emit(stream_url, output_path, format_type, duration)

    def _do_start_record(self, stream_url, output_path, format_type, duration):
        """主线程：启动录制线程 + 注册托盘会话 + 发送通知"""
        info = getattr(self, '_pending_record_info', {})
        room_id = info.get("room_id", self.record_room_input.text().strip())
        title = info.get("title", f"直播间 {room_id}")
        rec_output_path = info.get("output_path", output_path)

        platform = "h5" if format_type == "hls" else "web"
        qn = self.record_quality_combo.currentData()
        is_hevc = bool(info.get("is_hevc", False))

        def url_refresher():
            try:
                if not self.live_parser:
                    return None
                init_result = self.live_parser.room_init(room_id)
                if not init_result.get("success"):
                    return None
                real_room_id = init_result["data"]["room_id"]
                result = self.live_parser.get_live_stream_url(real_room_id, platform=platform, qn=qn)
                if result.get("success"):
                    urls = result.get("data", {}).get("stream_urls", [])
                    best = _pick_record_stream(urls, format_type)
                    if best:
                        return best["url"]
                return None
            except Exception as e:
                logger.warning(f"[录制] 刷新URL失败: {e}")
                return None

        self._record_task_counter += 1
        task_id = self._record_task_counter
        thread = LiveRecordThread(
            stream_url, output_path, format_type, duration,
            url_refresher=url_refresher, room_id=room_id, is_hevc=is_hevc)
        thread.status_changed.connect(self._on_record_status)
        thread.progress_updated.connect(self._on_record_progress)
        thread.record_finished.connect(lambda ok, msg, tid=task_id: self._on_record_finished(ok, msg, tid))
        thread.error_occurred.connect(self._on_record_error_main)
        thread.start()
        self.record_threads[task_id] = thread
        self._record_start_time = time.time()

        self._register_recording_to_parent(room_id, title, rec_output_path)

        self.record_status_label.setText("录制中（后台持续录制）")
        self.record_status_label.setStyleSheet(scale_style("font-size: 14px; font-weight: bold; color: #28a745;"))

    def _register_recording_to_parent(self, room_id, title, output_path):
        """通过父窗口注册到录播工具托盘，并发送气泡通知"""
        parent = self.parent_window
        tray = getattr(parent, 'recording_tray', None) if parent else None

        if tray:
            session_id = tray.add_session(room_id=room_id, title=title, output_path=output_path)
            self._recording_session_id = session_id
            logger.info(f"[live_tab] 已注册托盘会话: {session_id}")
            tray.notify(
                "录播工具",
                f"正在录制「{title}」\n点击托盘图标可查看状态和控制",
                QSystemTrayIcon.Information)
        else:
            from PyQt5.QtWidgets import QMessageBox
            QMessageBox.information(
                self, "提示",
                "录制已在后台开始进行！\n\n关闭直播页面不影响录制，"
                "可通过系统托盘的「录播工具」图标控制。")

    def _cleanup_recording_session(self):
        """清理当前录制会话"""
        sid = self._recording_session_id
        if not sid:
            return
        parent = self.parent_window
        tray = getattr(parent, 'recording_tray', None) if parent else None
        if tray:
            tray.remove_session(sid)
        self._recording_session_id = None

    def _on_record_status(self, status):
        self.record_status_label.setText(status)
        self.record_status_label.setStyleSheet(scale_style("font-size: 14px; font-weight: bold; color: #00a1d6;"))
        self.status_label.setText(status)

    def _on_record_progress(self, seconds, time_str):
        self.record_time_label.setText(time_str)
        if hasattr(self, '_record_start_time') and self.duration_spin.value() > 0:
            total = self.duration_spin.value()
            pct = min(int(seconds * 100 / total), 100)
            self.record_progress.setValue(pct)

    def _on_record_finished(self, success, msg, task_id=None):
        if task_id:
            self.record_threads.pop(task_id, None)
        any_recording = any(t.isRunning() for t in self.record_threads.values())
        if not any_recording:
            self.start_record_btn.setEnabled(True)
            self.pause_record_btn.setEnabled(False)
            self.pause_record_btn.setText("暂停")
            self.stop_record_btn.setEnabled(False)
        if success:
            self.record_status_label.setText(msg)
            self.record_status_label.setStyleSheet(scale_style("font-size: 14px; font-weight: bold; color: #28a745;"))
        else:
            self.record_status_label.setText(msg)
            self.record_status_label.setStyleSheet(scale_style("font-size: 14px; font-weight: bold; color: #dc3545;"))
        self.status_label.setText(msg)
        self._cleanup_recording_session()

    def _stop_recording(self):
        """停止录制"""
        any_stopped = False
        for tid, t in list(self.record_threads.items()):
            if t.isRunning():
                t.stop()
                any_stopped = True
        if not any_stopped:
            QMessageBox.information(self, "提示", "没有正在进行的录制")
        else:
            self.stop_record_btn.setEnabled(False)
            self.pause_record_btn.setEnabled(False)
            self.record_status_label.setText("正在停止...")

    def _pause_recording(self):
        """暂停/继续录制"""
        running = [t for t in self.record_threads.values() if t.isRunning()]
        if not running:
            return
        if self.pause_record_btn.text() == "暂停":
            for t in running:
                t.pause()
            self.pause_record_btn.setText("继续")
            self.pause_record_btn.setStyleSheet(scale_style(
                "padding: 10px 20px; background-color: #28a745; color: white; border: none; border-radius: 4px; font-size: 14px;"))
            self.record_status_label.setText("已暂停")
            self.record_status_label.setStyleSheet(scale_style("font-size: 14px; font-weight: bold; color: #ffc107;"))
            sid = self._recording_session_id
            parent = self.parent_window
            if sid and parent:
                tray = getattr(parent, 'recording_tray', None)
                if tray:
                    tray.pause_session(sid)
        else:
            for t in running:
                t.resume()
            self.pause_record_btn.setText("暂停")
            self.pause_record_btn.setStyleSheet(scale_style(
                "padding: 10px 20px; background-color: #ffc107; color: #333; border: none; border-radius: 4px; font-size: 14px;"))
            self.record_status_label.setText("录制中（后台持续录制）")
            self.record_status_label.setStyleSheet(scale_style("font-size: 14px; font-weight: bold; color: #28a745;"))
            sid = self._recording_session_id
            parent = self.parent_window
            if sid and parent:
                tray = getattr(parent, 'recording_tray', None)
                if tray:
                    tray.resume_session(sid)

    def handle_tray_stop(self, session_id):
        """父窗口转发的：托盘请求停止录制"""
        for rid, t in self.record_threads.items():
            if t.isRunning():
                t.stop()
        self.stop_record_btn.setEnabled(False)
        self.pause_record_btn.setEnabled(False)
        self.record_status_label.setText("正在停止...")

    def handle_tray_pause(self, session_id):
        """父窗口转发的：托盘请求暂停录制"""
        for rid, t in self.record_threads.items():
            if t.isRunning():
                t.pause()
        self.pause_record_btn.setText("继续")
        self.pause_record_btn.setStyleSheet(scale_style(
            "padding: 10px 20px; background-color: #28a745; color: white; border: none; border-radius: 4px; font-size: 14px;"))
        self.record_status_label.setText("已暂停")
        self.record_status_label.setStyleSheet(scale_style("font-size: 14px; font-weight: bold; color: #ffc107;"))

    def handle_tray_resume(self, session_id):
        """父窗口转发的：托盘请求继续录制"""
        for rid, t in self.record_threads.items():
            if t.isRunning() and t._pause_flag:
                t.resume()
        self.pause_record_btn.setText("暂停")
        self.pause_record_btn.setStyleSheet(scale_style(
            "padding: 10px 20px; background-color: #ffc107; color: #333; border: none; border-radius: 4px; font-size: 14px;"))
        self.record_status_label.setText("录制中（后台持续录制）")
        self.record_status_label.setStyleSheet(scale_style("font-size: 14px; font-weight: bold; color: #28a745;"))

    def _create_replay_tab(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(scale(10))
        layout.setContentsMargins(scale(12), scale(12), scale(12), scale(12))

        list_group = QGroupBox("直播回放列表")
        list_group.setStyleSheet(scale_style(self._GB))
        list_layout = QVBoxLayout(list_group)
        list_layout.setSpacing(scale(8))
        list_layout.setContentsMargins(scale(10), scale(14), scale(10), scale(10))

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(scale(8))
        self.refresh_replay_btn = QPushButton("刷新回放列表")
        self.refresh_replay_btn.setStyleSheet(scale_style(
            "padding: 6px 14px; background-color: #00a1d6; color: white; border: none; border-radius: 4px; font-size: 12px; font-weight: 500;"))
        self.refresh_replay_btn.setMinimumHeight(scale(32))
        self.refresh_replay_btn.clicked.connect(self._load_replay_list)
        btn_layout.addWidget(self.refresh_replay_btn)

        self.load_other_replay_btn = QPushButton("查询他人回放")
        self.load_other_replay_btn.setStyleSheet(scale_style(
            "padding: 6px 14px; background-color: #17a2b8; color: white; border: none; border-radius: 4px; font-size: 12px; font-weight: 500;"))
        self.load_other_replay_btn.setMinimumHeight(scale(32))
        self.load_other_replay_btn.clicked.connect(self._load_other_replay)
        btn_layout.addWidget(self.load_other_replay_btn)

        btn_layout.addStretch()
        list_layout.addLayout(btn_layout)

        search_layout = QHBoxLayout()
        search_layout.setSpacing(scale(6))
        search_layout.addWidget(QLabel("搜索:"))
        self.replay_search_input = QLineEdit()
        self.replay_search_input.setPlaceholderText("过滤标题/直播时间/状态...")
        self.replay_search_input.setMinimumHeight(scale(28))
        self.replay_search_input.setStyleSheet(scale_style("padding: 4px 8px;"))
        self.replay_search_input.textChanged.connect(self._filter_replay_table)
        search_layout.addWidget(self.replay_search_input, stretch=1)
        self.replay_search_clear_btn = QPushButton("清除")
        self.replay_search_clear_btn.setStyleSheet(scale_style(
            "padding: 4px 12px; background-color: #6c757d; color: white; border: none; border-radius: 4px; font-size: 12px;"))
        self.replay_search_clear_btn.setMinimumHeight(scale(28))
        self.replay_search_clear_btn.clicked.connect(lambda: self.replay_search_input.clear())
        search_layout.addWidget(self.replay_search_clear_btn)
        list_layout.addLayout(search_layout)

        self.replay_table = QTableWidget(0, 6)
        self.replay_table.setHorizontalHeaderLabels(["标题", "直播时间", "时长", "状态", "回放ID", "操作"])
        self.replay_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.replay_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.replay_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.replay_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.replay_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.replay_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.replay_table.setAlternatingRowColors(True)
        self.replay_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.replay_table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.replay_table.customContextMenuRequested.connect(self._show_replay_context_menu)
        list_layout.addWidget(self.replay_table)

        layout.addWidget(list_group)

        dl_settings_group = QGroupBox("下载设置")
        dl_settings_group.setStyleSheet(scale_style(self._GB))
        dl_settings_layout = QHBoxLayout(dl_settings_group)
        dl_settings_layout.setSpacing(scale(10))
        dl_settings_layout.setContentsMargins(scale(10), scale(14), scale(10), scale(10))

        dl_settings_layout.addWidget(QLabel("保存到:"))
        self.replay_save_path_input = QLineEdit()
        default_replay_path = os.path.join(os.getcwd(), "回放下载")
        self.replay_save_path_input.setText(default_replay_path)
        self.replay_save_path_input.setMinimumHeight(scale(32))
        self.replay_save_path_input.setStyleSheet(scale_style("padding: 4px 8px;"))
        dl_settings_layout.addWidget(self.replay_save_path_input, stretch=1)

        self.replay_browse_btn = QPushButton("浏览...")
        self.replay_browse_btn.setStyleSheet(scale_style(
            "padding: 6px 14px; background-color: #6c757d; color: white; border: none; border-radius: 4px; font-size: 12px;"))
        self.replay_browse_btn.setMinimumHeight(scale(32))
        self.replay_browse_btn.clicked.connect(self._browse_replay_save_path)
        dl_settings_layout.addWidget(self.replay_browse_btn)

        layout.addWidget(dl_settings_group)

        dl_group = QGroupBox("下载状态")
        dl_group.setStyleSheet(scale_style(self._GB))
        dl_layout = QVBoxLayout(dl_group)
        dl_layout.setSpacing(scale(10))
        dl_layout.setContentsMargins(scale(10), scale(14), scale(10), scale(10))

        self.replay_dl_status = QLabel("就绪")
        self.replay_dl_status.setStyleSheet(scale_style("font-size: 12px; color: #6c757d;"))
        dl_layout.addWidget(self.replay_dl_status)

        progress_layout = QHBoxLayout()
        progress_layout.setSpacing(scale(10))
        self.replay_dl_progress = QProgressBar()
        self.replay_dl_progress.setMinimumHeight(scale(20))
        progress_layout.addWidget(self.replay_dl_progress, stretch=1)

        self.replay_cancel_btn = QPushButton("取消下载")
        self.replay_cancel_btn.setStyleSheet(scale_style(
            "padding: 6px 14px; background-color: #dc3545; color: white; border: none; border-radius: 4px; font-size: 12px;"))
        self.replay_cancel_btn.setMinimumHeight(scale(32))
        self.replay_cancel_btn.clicked.connect(self._cancel_replay_download)
        self.replay_cancel_btn.setEnabled(False)
        progress_layout.addWidget(self.replay_cancel_btn)

        dl_layout.addLayout(progress_layout)

        layout.addWidget(dl_group)
        layout.addStretch()
        scroll.setWidget(tab)
        return scroll

    def _load_replay_list(self):
        """加载自己的回放列表"""
        if not self.live_parser:
            QMessageBox.warning(self, "提示", "直播解析器未初始化")
            return

        self._refresh_cookies()

        self.refresh_replay_btn.setEnabled(False)
        self.status_label.setText("正在获取回放列表...")

        def worker():
            result = self.live_parser.get_replay_list(page=1, page_size=30)
            self._replay_list_signal.emit(result)

        threading.Thread(target=worker, daemon=True).start()

    def _on_replay_list_loaded(self, result):
        self.refresh_replay_btn.setEnabled(True)
        if not result["success"]:
            self.status_label.setText(f"获取失败: {result.get('error')}")
            QMessageBox.warning(self, "提示", f"获取回放列表失败: {result.get('error')}")
            return

        replay_list = result["data"]["replay_list"]
        self._replay_all_list = list(replay_list or [])
        self._replay_data = {}
        if hasattr(self, 'replay_search_input'):
            self.replay_search_input.blockSignals(True)
            self.replay_search_input.clear()
            self.replay_search_input.blockSignals(False)
        self._populate_replay_table(replay_list or [])

        if not replay_list:
            self.status_label.setText("没有回放记录")
        else:
            self.status_label.setText(f"共 {len(replay_list)} 条回放记录")

    def _populate_replay_table(self, replay_list):
        """填充回放表格"""
        self.replay_table.setRowCount(0)
        if not replay_list:
            return
        status_map = {0: "未生成", 2: "已完成", 30: "合成中"}
        for i, replay in enumerate(replay_list):
            self.replay_table.insertRow(i)
            self.replay_table.setItem(i, 0, QTableWidgetItem(replay.get("title", "未知")))
            self.replay_table.setItem(i, 1, QTableWidgetItem(replay.get("live_time", "-")))

            duration = replay.get("duration", 0)
            duration_str = f"{duration//60}分{duration%60}秒" if duration > 0 else "-"
            self.replay_table.setItem(i, 2, QTableWidgetItem(duration_str))

            status = replay.get("replay_status", 0)
            self.replay_table.setItem(i, 3, QTableWidgetItem(status_map.get(status, str(status))))

            replay_id = replay.get("replay_id", "")
            self.replay_table.setItem(i, 4, QTableWidgetItem(str(replay_id)))

            btn_widget = QWidget()
            btn_layout_cell = QHBoxLayout(btn_widget)
            btn_layout_cell.setContentsMargins(scale(2), scale(2), scale(2), scale(2))
            btn_layout_cell.setSpacing(scale(4))

            dl_video_btn = QPushButton("下载画面")
            dl_video_btn.setStyleSheet(scale_style(
                "padding: 2px 8px; background-color: #17a2b8; color: white; border: none; border-radius: 3px; font-size: 12px;"))
            dl_video_btn.clicked.connect(lambda checked, r=replay: self._download_replay(r, 2))
            btn_layout_cell.addWidget(dl_video_btn)

            dl_audio_btn = QPushButton("下载音频")
            dl_audio_btn.setStyleSheet(scale_style(
                "padding: 2px 8px; background-color: #fd7e14; color: white; border: none; border-radius: 3px; font-size: 12px;"))
            dl_audio_btn.clicked.connect(lambda checked, r=replay: self._download_replay(r, 1))
            btn_layout_cell.addWidget(dl_audio_btn)

            dl_btn = QPushButton("下载完整视频")
            dl_btn.setStyleSheet(scale_style(
                "padding: 2px 8px; background-color: #28a745; color: white; border: none; border-radius: 3px; font-size: 12px;"))
            dl_btn.clicked.connect(lambda checked, r=replay: self._download_replay(r, 0))
            btn_layout_cell.addWidget(dl_btn)

            play_btn = QPushButton("播放")
            play_btn.setStyleSheet(scale_style(
                "padding: 2px 10px; background-color: #e6a23c; color: white; border: none; border-radius: 3px; font-size: 12px;"))
            play_btn.clicked.connect(lambda checked, r=replay: self._play_replay(r))
            btn_layout_cell.addWidget(play_btn)

            self.replay_table.setCellWidget(i, 5, btn_widget)

            self._replay_data[replay_id] = replay

    def _filter_replay_table(self):
        """按搜索关键词过滤回放表格"""
        all_list = getattr(self, '_replay_all_list', []) or []
        keyword = self.replay_search_input.text().strip().lower()
        if not keyword:
            self._populate_replay_table(all_list)
            self.status_label.setText(f"共 {len(all_list)} 条回放记录")
            return
        status_map = {0: "未生成", 2: "已完成", 30: "合成中"}
        filtered = []
        for replay in all_list:
            title = (replay.get("title", "") or "").lower()
            live_time = (replay.get("live_time", "") or "").lower()
            status_str = status_map.get(replay.get("replay_status", 0), "").lower()
            if keyword in title or keyword in live_time or keyword in status_str:
                filtered.append(replay)
        self._populate_replay_table(filtered)
        self.status_label.setText(f"过滤结果：{len(filtered)} / {len(all_list)} 条回放记录")

    def _show_replay_context_menu(self, pos):
        """回放表格右键菜单"""
        from PyQt5.QtWidgets import QApplication
        item = self.replay_table.itemAt(pos)
        if not item:
            return
        row = item.row()
        id_item = self.replay_table.item(row, 4)
        if not id_item:
            return
        replay_id = id_item.text()
        replay = self._replay_data.get(replay_id) if hasattr(self, '_replay_data') else None
        if not replay:
            return
        menu = QMenu(self)
        title = replay.get("title", "")
        replay_id_val = replay.get("replay_id", "")
        status = replay.get("replay_status", 0)

        act_copy_title = menu.addAction("复制标题")
        act_copy_id = menu.addAction("复制回放ID")
        menu.addSeparator()
        act_play = menu.addAction("播放回放")
        if status == 2:
            act_dl_video = menu.addAction("下载画面")
            act_dl_audio = menu.addAction("下载音频")
            act_dl_full = menu.addAction("下载完整视频")
        else:
            act_dl_video = act_dl_audio = act_dl_full = None

        action = menu.exec_(self.replay_table.viewport().mapToGlobal(pos))
        if action == act_copy_title:
            QApplication.clipboard().setText(title)
            self.status_label.setText("已复制标题")
        elif action == act_copy_id:
            QApplication.clipboard().setText(str(replay_id_val))
            self.status_label.setText(f"已复制回放ID: {replay_id_val}")
        elif action == act_play:
            self._play_replay(replay)
        elif act_dl_video is not None and action == act_dl_video:
            self._download_replay(replay, 2)
        elif act_dl_audio is not None and action == act_dl_audio:
            self._download_replay(replay, 1)
        elif act_dl_full is not None and action == act_dl_full:
            self._download_replay(replay, 0)

    def _extract_uid_from_text(self, text):
        """从UID数字或B站主页链接中提取UID"""
        text = text.strip()
        if not text:
            return None
        if text.isdigit():
            return int(text)
        import re
        match = re.search(r'space\.bilibili\.com/(\d+)', text)
        if match:
            return int(match.group(1))
        match = re.search(r'live\.bilibili\.com/(\d+)', text)
        if match:
            return int(match.group(1))
        return None

    def _load_other_replay(self):
        """查询他人回放"""
        from PyQt5.QtWidgets import QInputDialog
        text, ok = QInputDialog.getText(self, "查询他人回放", "请输入主播UID或主页链接:")
        if not ok or not text.strip():
            return

        uid = self._extract_uid_from_text(text.strip())
        if uid is None:
            QMessageBox.warning(self, "提示", "无法识别输入内容，请输入数字UID或B站主页链接\n例如：https://space.bilibili.com/123456")
            return

        self._refresh_cookies()

        self.load_other_replay_btn.setEnabled(False)
        self.status_label.setText(f"正在获取主播 {uid} 的回放列表...")

        def worker():
            result = self.live_parser.get_other_replay_list(uid, time_range=3)
            self._replay_list_signal.emit(result)

        threading.Thread(target=worker, daemon=True).start()

    def _download_replay(self, replay_info, content_type=0):
        """下载回放"""
        replay_id = replay_info.get("replay_id")
        live_key = replay_info.get("live_key", "")
        title = replay_info.get("title", f"replay_{replay_id}")

        if not replay_id and not live_key:
            QMessageBox.warning(self, "提示", "缺少回放ID或直播key")
            return

        if self.replay_download_thread and self.replay_download_thread.isRunning():
            QMessageBox.warning(self, "提示", "已有回放在下载中，请等待完成或取消当前下载")
            return

        save_dir = self.replay_save_path_input.text().strip()
        if not save_dir or not os.path.isdir(save_dir):
            save_dir = os.path.join(os.getcwd(), "回放下载")
            os.makedirs(save_dir, exist_ok=True)
            self.replay_save_path_input.setText(save_dir)

        safe_title = re.sub(r'[\\/:*?"<>|]', '_', title)
        if content_type == 1:
            ext = "m4a"
        elif content_type == 2:
            ext = "mp4"
        else:
            ext = "mp4"
        save_path = os.path.join(save_dir, f"{safe_title}.{ext}")

        self.replay_dl_status.setText("正在请求回放下载链接...")
        self.replay_dl_progress.setValue(0)
        self.replay_cancel_btn.setEnabled(True)

        def worker():
            result = self.live_parser.request_replay_download(
                record_id=replay_id, live_key=live_key)
            self._replay_url_signal.emit(result, save_path, title, content_type)

        threading.Thread(target=worker, daemon=True).start()

    def _play_replay(self, replay_info):
        """在流媒体播放器中播放回放"""
        replay_id = replay_info.get("replay_id")
        live_key = replay_info.get("live_key", "")
        title = replay_info.get("title", "回放")

        if not replay_id and not live_key:
            QMessageBox.warning(self, "提示", "缺少回放ID或直播key")
            return

        self.status_label.setText("正在获取回放播放链接...")

        def worker():
            try:
                result = self.live_parser.request_replay_download(
                    record_id=replay_id, live_key=live_key)
                if not result["success"]:
                    self._error_signal.emit(f"获取回放链接失败: {result.get('error')}")
                    return

                data = result["data"]
                if data.get("is_processing"):
                    self._error_signal.emit("回放正在合成中，请稍后再试")
                    return

                download_url = data.get("download_url", "")
                url_list = data.get("download_url_list", [])
                if not download_url and url_list:
                    download_url = url_list[0] if isinstance(url_list, list) else str(url_list)

                if not download_url:
                    self._error_signal.emit("未获取到回放播放链接")
                    return

                self._stream_done_signal.emit(True, {"stream_url": download_url, "for_playback": True})
            except Exception as e:
                self._error_signal.emit(f"获取回放链接失败: {e}")

        threading.Thread(target=worker, daemon=True).start()

    def _on_replay_url_ready(self, result, save_path, title, content_type=0):
        if not result["success"]:
            self.replay_dl_status.setText(f"请求失败: {result.get('error')}")
            self.replay_cancel_btn.setEnabled(False)
            return

        data = result["data"]
        if data.get("is_processing"):
            estimated = data.get("estimated_time", 0)
            current = data.get("current_time", 0)
            wait_sec = max(estimated - current, 0)
            self.replay_dl_status.setText(
                f"回放正在合成中，预计还需 {wait_sec} 秒，请稍后重试")
            self.replay_cancel_btn.setEnabled(False)
            if wait_sec > 0 and wait_sec <= 300:
                QTimer.singleShot((wait_sec + 5) * 1000, lambda: self._auto_retry_replay(save_path, title))
            return

        download_url = data.get("download_url", "")
        url_list = data.get("download_url_list", [])

        if not download_url and url_list:
            download_url = url_list[0] if isinstance(url_list, list) else str(url_list)

        if not download_url:
            self.replay_dl_status.setText("未获取到下载链接")
            self.replay_cancel_btn.setEnabled(False)
            return

        use_ffmpeg = '.m3u8' in download_url or 'm3u8' in download_url.lower()

        self.replay_dl_status.setText("开始下载...")
        self.replay_download_thread = ReplayDownloadThread(download_url, save_path, use_ffmpeg=use_ffmpeg, content_type=content_type)
        self.replay_download_thread.progress_updated.connect(self._on_replay_dl_progress)
        self.replay_download_thread.download_finished.connect(self._on_replay_dl_finished)
        self.replay_download_thread.error_occurred.connect(self._on_replay_dl_error)
        self.replay_download_thread.start()

    def _auto_retry_replay(self, save_path, title):
        """自动重试回放下载"""
        if self.replay_download_thread and self.replay_download_thread.isRunning():
            return
        self.replay_dl_status.setText("自动重试获取回放下载链接...")
        self.replay_dl_status.setText("回放可能已合成完成，请重新点击下载")

    def _on_replay_dl_progress(self, pct, status):
        if pct >= 0:
            self.replay_dl_progress.setValue(pct)
        self.replay_dl_status.setText(status)

    def _on_replay_dl_finished(self, success, msg):
        self.replay_cancel_btn.setEnabled(False)
        if success:
            self.replay_dl_progress.setValue(100)
            self.replay_dl_status.setText(msg)
            self.status_label.setText("回放下载完成")
        else:
            self.replay_dl_status.setText(msg)

    def _on_replay_dl_error(self, msg):
        self.replay_cancel_btn.setEnabled(False)
        self.replay_dl_status.setText(f"下载错误: {msg}")

    def _cancel_replay_download(self):
        """取消回放下载"""
        if self.replay_download_thread and self.replay_download_thread.isRunning():
            self.replay_download_thread.stop()
            self.replay_cancel_btn.setEnabled(False)
            self.replay_dl_status.setText("正在取消下载...")

    def _browse_replay_save_path(self):
        """浏览回放保存路径"""
        path = QFileDialog.getExistingDirectory(self, "选择保存目录", self.replay_save_path_input.text())
        if path:
            self.replay_save_path_input.setText(path)

    def cleanup(self):
        """清理资源"""
        for rid, t in self.record_threads.items():
            if t.isRunning():
                t.stop()
                t.wait(3000)
        self.record_threads.clear()
        if self.replay_download_thread and self.replay_download_thread.isRunning():
            self.replay_download_thread.stop()
            self.replay_download_thread.wait(3000)
