"""Shared GUI parse worker. Read all Qt controls on the calling thread."""
import logging
import threading

logger = logging.getLogger(__name__)


def resolve_page(result, page, mode, episode_range):
    """Explicit choices take priority over the link's p parameter."""
    if page:
        return page
    if not episode_range and mode not in ("video_only", "collection"):
        return result.get("page")
    return None


def linked_episode_index(info, source, episodes, page):
    """Match the actual video, never the global row number in a collection."""
    ep_id = source.get("current_ep_id")
    bvid = info.get("bvid")
    cid = info.get("cid")
    if ep_id:
        return next((i for i, ep in enumerate(episodes) if str(ep.get("ep_id")) == str(ep_id)), None)
    matches = [(i, ep) for i, ep in enumerate(episodes)
               if not bvid or not ep.get("bvid") or ep["bvid"] == bvid]
    if cid:
        for i, ep in matches:
            if str(ep.get("cid")) == str(cid):
                return i
    if page:
        for i, ep in matches:
            if (ep.get("sub_page") or (ep.get("page") if len(matches) == len(episodes) else 1)) == page:
                return i
        return None
    return matches[0][0] if matches else None


def initial_episode_index(info, episodes):
    index = info.get("linked_episode_index")
    if isinstance(index, int) and 0 <= index < len(episodes):
        return index
    source = info.get("bangumi_info") or info.get("cheese_info") or info
    return linked_episode_index(info, source, episodes, None)


def start_parse(window, parser, url, is_tv_mode=False, episode_page=0, parse_mode=None, stop=None, auto_result=None):
    emitter = window.signal_emitter
    bar = getattr(window, "parse_bar", None)
    if auto_result is not None:
        parse_mode = "link_selection"
    range_edit = getattr(bar if bar is not None else window, "episode_range_edit", None)
    mode = None if parse_mode in ("auto", "", None) else parse_mode
    episode_range = range_edit.text().strip() if range_edit is not None and mode not in ("page_only", "link_selection") else ""

    batch = isinstance(url, (list, tuple))

    def parse(link, progress):
        if parser is None:
            return {"success": False, "error": "解析器未初始化，请重启应用"}
        result = parser.parse_media_url(link) or {}
        if result.get("error") or not result.get("type") or not result.get("id"):
            return {"success": False, "error": result.get("error") or "未识别到有效媒体 ID"}
        kind, media_id = result["type"], result["id"]
        if auto_result is not None and kind not in ("video", "av", "sponsor", "bangumi", "cheese"):
            return {"success": False, "error": "此链接不支持自动选中视频"}
        if batch and kind not in ("av", "video", "sponsor", "bangumi", "cheese"):
            return {"success": False, "error": "批量解析仅支持视频、番剧和课程"}
        if bar is not None:
            if kind in ("live", "audio"):
                return {"success": True, "type": kind, "id": media_id}
            if kind in ("space", "space_list", "space_search"):
                progress(20, "正在获取 UP 主作品...")
                if kind == "space_list":
                    mid, list_id, list_type = str(media_id).split(":")
                    data = parser.get_space_list(mid, list_id, list_type)
                    space = dict(mid=mid, name=data.get("title") or "合集", is_list=True,
                                 list_id=list_id, list_type=list_type)
                else:
                    keyword = (result.get("keyword") or "").strip()
                    space = parser.get_space_info(media_id)
                    if not space.get("success"):
                        return space
                    space = dict(space, mid=media_id, search_keyword=keyword)
                    if keyword:
                        space["name"] = f'{space.get("name", "")} · 搜索“{keyword}”'
                    data = parser.get_space_videos(media_id, keyword=keyword)
                return dict(data, type="space", space_info=space)

        page = resolve_page(result, episode_page, mode, episode_range)
        info = parser.parse_media(
            kind, media_id, is_tv_mode, progress,
            episode_page=page, parse_mode=mode, episode_range=episode_range,
        )

        if auto_result is not None and info and info.get("success"):
            source = info.get("bangumi_info") or info.get("cheese_info") or info
            episodes = source.get("episodes") or source.get("collection") or []
            index = linked_episode_index(info, source, episodes, page)
            if index is None:
                return {"success": False, "error": "未在列表中找到链接对应的视频，请手动解析"}
            info = dict(info, linked_episode_index=index)
        return info

    def parse_one(link, index, total):
        def progress(percent, message):
            if batch:
                message = f"[{index + 1}/{total}] {message}"
                percent = (100 * index + percent) / total
            emitter.parse_progress.emit(int(percent), str(message))

        try:
            progress(0, "正在识别链接...")
            info = parse(link, progress)
            if isinstance(info, dict):
                return info
            return {"success": False, "error": "解析返回异常"}
        except Exception as exc:
            logger.exception("解析媒体信息失败")
            return {"success": False, "error": f"解析失败：{exc}"}

    def worker():
        if batch:
            results = []
            for index, link in enumerate(url):
                if stop is not None and stop.is_set():
                    break
                results.append((link, parse_one(link, index, len(url))))
            info = {"type": "batch", "results": results, "total": len(url)}
        else:
            info = parse_one(url, 0, 1)
        try:
            if auto_result is not None:
                auto_result.emit(info)
            else:
                emitter.parse_finished.emit(info)
        except RuntimeError:
            # The originating window may have been deleted during a theme change.
            logger.debug("解析窗口已关闭", exc_info=True)

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    return thread
