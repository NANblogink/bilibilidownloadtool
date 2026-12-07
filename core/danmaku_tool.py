# -*- coding: utf-8 -*-
"""弹幕文件解析工具：把 xml / ass / srt / json 统一读成弹幕字典列表，便于再转成任意格式。

字段与 BilibiliParser.convert_danmaku_format 对齐：
progress(秒,float) / mode(int) / fontsize(int) / color(int) / ctime(int)
midHash(str) / pool(int) / idStr(str) / content(str)
"""

import io
import json
import os
import re
import xml.etree.ElementTree as ET

DANMAKU_EXTS = ('.xml', '.ass', '.srt', '.json')
DANMAKU_FILTER = "弹幕文件 (*.xml *.ass *.srt *.json);;所有文件 (*)"

# (播放器, 推荐格式, 说明)
PLAYER_PRESETS = [
    ("弹弹play", "XML", "原生识别 B 站 XML，弹幕样式与 B 站一致"),
    ("PotPlayer", "ASS", "支持外挂 ASS，滚动弹幕靠 \\move 实现"),
    ("VLC media player", "ASS", "支持外挂 ASS，需在字幕菜单里手动加载"),
    ("MPV", "ASS", "支持外挂 ASS，自动加载同名文件"),
    ("Kodi / 家庭影院", "ASS", "支持外挂 ASS"),
    ("电视盒子 / U 盘直插", "SRT", "多数盒子只认 SRT，兼容性最广"),
    ("B 站网页 / 手机端", "XML", "B 站系播放器只认 XML"),
    ("剪辑 / 字幕软件", "SRT", "可直接当字幕轨导入"),
    ("其他播放器（通用）", "XML", "通用格式，绝大多数工具可读"),
]

DANMAKU_FORMATS = ["XML", "ASS", "SRT", "JSON"]


def _item(progress=0.0, mode=1, fontsize=25, color=16777215, content="",
          ctime=0, mid_hash="", pool=0, did="0"):
    return {
        'progress': float(progress),
        'mode': int(mode),
        'fontsize': int(fontsize),
        'color': int(color),
        'ctime': int(ctime),
        'midHash': str(mid_hash),
        'pool': int(pool),
        'idStr': str(did),
        'content': content,
    }


def _int(value, default):
    try:
        return int(float(value))
    except Exception:
        return default


def _float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return default


_ASS_TIME = re.compile(r'(\d+):(\d{1,2}):(\d{1,2})[.:](\d{1,3})')
_SRT_TS = re.compile(r'(\d+):(\d{1,2}):(\d{1,2})[,.](\d{1,3})')


def _hms_to_sec(m):
    h, mi, s, ms = m
    frac = float('0.' + str(ms)) if str(ms) else 0.0
    return int(h) * 3600 + int(mi) * 60 + int(s) + frac


def parse_xml(text):
    items = []
    root = ET.fromstring(text)
    for d in root.iter('d'):
        p = (d.get('p') or '').split(',')
        if not p or not p[0]:
            continue
        progress = _float(p[0], None)
        if progress is None:
            continue
        # XML 里的 progress 是秒，内部统一用毫秒
        progress = progress * 1000.0
        mode = _int(p[1], 1) if len(p) > 1 else 1
        fontsize = _int(p[2], 25) if len(p) > 2 else 25
        color = _int(p[3], 16777215) if len(p) > 3 else 16777215
        ctime = _int(p[4], 0) if len(p) > 4 else 0
        pool = _int(p[5], 0) if len(p) > 5 else 0
        mid_hash = p[6] if len(p) > 6 else ''
        did = p[7] if len(p) > 7 else '0'
        items.append(_item(progress, mode, fontsize, color, d.text or '',
                           ctime, mid_hash, pool, did))
    return items


def parse_ass(text):
    items = []
    in_events = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith('['):
            in_events = line.lower().startswith('[events]')
            continue
        if not in_events or not line.lower().startswith('dialogue:'):
            continue
        body = line.split(':', 1)[1].strip()
        parts = body.split(',', 9)
        if len(parts) < 10:
            continue
        ms = _ASS_TIME.search(parts[1])
        if not ms:
            continue
        start = _hms_to_sec(ms.groups())
        raw_text = parts[9]
        plain = re.sub(r'\{[^}]*\}', '', raw_text)
        plain = plain.replace('\\N', ' ').replace('\\n', ' ').replace('\\h', ' ').strip()
        if not plain:
            continue
        if '\\move' in raw_text:
            mode = 1
        elif '\\an8' in raw_text or '\\a6' in raw_text:
            mode = 5
        elif '\\an2' in raw_text or '\\a2' in raw_text:
            mode = 4
        else:
            mode = 1
        color = 16777215
        cm = re.search(r'\\c&H([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})&', raw_text)
        if cm:
            bb, gg, rr = cm.group(1), cm.group(2), cm.group(3)
            color = int(bb + gg + rr, 16) & 0xFFFFFF
        items.append(_item(start * 1000, mode, 25, color, plain))
    return items


def parse_srt(text):
    items = []
    blocks = re.split(r'\r?\n\s*\r?\n', text.strip())
    for block in blocks:
        lines = [ln for ln in block.splitlines() if ln.strip() != '']
        if len(lines) < 2:
            continue
        ts_idx = 0
        if not _SRT_TS.search(lines[0]) and _SRT_TS.search(lines[1] if len(lines) > 1 else ''):
            ts_idx = 1
        m = _SRT_TS.search(lines[ts_idx])
        if not m:
            continue
        start = _hms_to_sec(m.groups())
        plain = ' '.join(ln.strip() for ln in lines[ts_idx + 1:]).strip()
        if not plain:
            continue
        items.append(_item(start * 1000, 1, 25, 16777215, plain))
    return items


def parse_json(text):
    data = json.loads(text)
    if isinstance(data, dict):
        for key in ('danmakus', 'elems', 'danmaku', 'data', 'comments'):
            if isinstance(data.get(key), list):
                data = data[key]
                break
        else:
            data = []
    if not isinstance(data, list):
        return []
    items = []
    for it in data:
        if not isinstance(it, dict):
            continue
        progress = it.get('progress', it.get('time', it.get('stime', 0)))
        progress = _float(progress, 0.0)
        # B站接口是毫秒；本地自建 JSON 常是秒，按 10 小时阈值区分
        if progress <= 36000:
            progress = progress * 1000.0
        content = it.get('content', it.get('text', it.get('msg', '')))
        if content is None:
            content = ''
        items.append(_item(
            progress,
            _int(it.get('mode', 1), 1),
            _int(it.get('fontsize', it.get('font_size', 25)), 25),
            _int(it.get('color', 16777215), 16777215),
            str(content),
            _int(it.get('ctime', 0), 0),
            str(it.get('midHash', it.get('mid_hash', '')) or ''),
            _int(it.get('pool', 0), 0),
            str(it.get('idStr', it.get('id', '0')) or '0'),
        ))
    return items


def detect_format(path, text=None):
    ext = os.path.splitext(path)[1].lower()
    if ext in ('.xml',):
        return 'XML'
    if ext == '.ass':
        return 'ASS'
    if ext == '.srt':
        return 'SRT'
    if ext == '.json':
        return 'JSON'
    if text:
        head = text.lstrip()[:400]
        if head.startswith('<?xml') or head.startswith('<i>'):
            return 'XML'
        if '[Script Info]' in text[:2000] or '[Events]' in text[:4000]:
            return 'ASS'
        if '-->' in text[:2000]:
            return 'SRT'
        if head.startswith('[') or head.startswith('{'):
            return 'JSON'
    return 'XML'


def load_danmaku_file(path):
    """读取弹幕文件，返回 (items, 源格式)。解析失败抛 ValueError。"""
    with io.open(path, 'r', encoding='utf-8-sig', errors='replace') as f:
        text = f.read()
    if not text.strip():
        raise ValueError('文件为空')
    fmt = detect_format(path, text)
    try:
        if fmt == 'XML':
            items = parse_xml(text)
        elif fmt == 'ASS':
            items = parse_ass(text)
        elif fmt == 'SRT':
            items = parse_srt(text)
        else:
            items = parse_json(text)
    except ET.ParseError as e:
        raise ValueError('XML 解析失败：%s' % e)
    except json.JSONDecodeError as e:
        raise ValueError('JSON 解析失败：%s' % e)
    if not items:
        raise ValueError('未从文件中读到任何弹幕')
    items.sort(key=lambda x: x['progress'])
    return items, fmt


def format_summary(items):
    if not items:
        return '0 条'
    dur = max(i['progress'] for i in items) / 1000.0
    m, s = int(dur // 60), int(dur % 60)
    scroll = sum(1 for i in items if i['mode'] == 1)
    top = sum(1 for i in items if i['mode'] == 5)
    bottom = sum(1 for i in items if i['mode'] == 4)
    return '共 %d 条，时长 %02d:%02d，滚动 %d / 顶部 %d / 底部 %d' % (
        len(items), m, s, scroll, top, bottom)
