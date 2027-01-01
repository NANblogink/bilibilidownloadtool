#!/usr/bin/env python3

import re
from urllib.parse import parse_qs, urljoin, urlsplit

import requests


_LINK = re.compile(
    r"(?<![A-Za-z0-9_.-])(?:https?://)?(?:(?:[\w-]+\.)*bilibili\.com|(?:www\.)?b23\.tv|bili2233\.cn)"
    r"/[^\s<>，。；！？）】》]+", re.I,
)
_ID = re.compile(r"(?<![A-Za-z0-9])(?:BV1[a-z0-9]{9}|(?:av|ep|ss|au)[0-9]+)(?![A-Za-z0-9])", re.I)
_SHORT_HOSTS = {"b23.tv", "www.b23.tv", "bili2233.cn"}


def extract_media_link(text):
    if not isinstance(text, str):
        return ""
    match = _LINK.search(text)
    if match:
        return match.group().rstrip(".,;!?)]}\"'")
    if re.search(r"https?://", text, re.I):
        return ""
    match = _ID.search(text)
    if not match:
        return ""
    suffix = re.match(r"\?[^\s，。；！？）】》]*", text[match.end():])
    return match.group() + (suffix.group() if suffix else "")


def _failure(message):
    return {"type": "", "id": "", "error": message}


class VideoParser:
    def parse_media_url(self, url):
        link = extract_media_link(url)
        if not link:
            return _failure("无法解析链接类型")
        if _ID.fullmatch(link.split("?")[0]):
            link = "https://www.bilibili.com/" + link
        elif "://" not in link:
            link = "https://" + link

        # Inspect redirects individually so a short link never fetches an unrelated site.
        page = None
        for _ in range(5):
            try:
                parts = urlsplit(link)
                host = parts.hostname or ""
                if parts.scheme not in ("http", "https") or parts.username is not None:
                    return _failure("无效的链接地址")
                query = parse_qs(parts.query)
                if "p" in query:
                    raw = query["p"][0]
                    if not re.fullmatch(r"[0-9]{1,9}", raw) or not int(raw):
                        return _failure("分P编号必须为正整数")
                    page = int(raw)
                if host not in _SHORT_HOSTS:
                    break
                with requests.get(link, allow_redirects=False, stream=True, timeout=6) as response:
                    if not response.is_redirect:
                        return _failure(f"短链接未返回跳转地址（HTTP {response.status_code}）")
                    link = urljoin(link, response.headers["Location"])
            except (requests.RequestException, ValueError):
                return _failure("短链接解析失败，请检查网络或粘贴完整链接")
        else:
            return _failure("短链接跳转次数过多")

        if host != "bilibili.com" and not host.endswith(".bilibili.com"):
            return _failure("短链接目标不是 B 站地址")
        path = parts.path.strip("/")
        if host == "live.bilibili.com":
            match = re.match(r"(?:blanc/|h5/)?([0-9]+)(?:/|$)", path, re.I)
            if match:
                return {"type": "live", "id": match[1], "error": ""}
        if host == "space.bilibili.com":
            match = re.match(r"([0-9]+)(?:/|$)", path)
            if match:
                mid = match[1]
                listing = re.match(r"[0-9]+/lists/([0-9]+)(?:/|$)", path, re.I)
                if listing:
                    kind = "series" if query.get("type", [""])[0].lower() == "series" else "season"
                    return {"type": "space_list", "id": f"{mid}:{listing[1]}:{kind}", "error": ""}
                if path.lower() == mid + "/search":
                    return {"type": "space_search", "id": mid, "keyword": query.get("keyword", [""])[0].strip(), "error": ""}
                return {"type": "space", "id": mid, "error": ""}

        # Match path segments before query parameters. A BV suffix may itself contain "av123".
        code = next((part for part in path.split("/") if _ID.fullmatch(part)), None)
        if not code:
            for key, prefix in (("bvid", ""), ("aid", "av"), ("ep_id", "ep"), ("season_id", "ss")):
                value = prefix + query.get(key, [""])[0]
                if _ID.fullmatch(value):
                    code = value
                    break
        if not code and path.lower().startswith("audio") and query.get("sid", [""])[0].isdigit():
            code = "au" + query["sid"][0]
        if not code:
            return _failure("无法解析链接类型")
        prefix, value = code[:2].lower(), code[2:]
        if prefix == "bv":
            kind = "sponsor" if "sponsor" in link or "充电" in str(url) else "video"
            return {"type": kind, "id": "BV" + value, "page": page, "error": ""}
        if prefix == "av":
            return {"type": "av", "id": value, "page": page, "error": ""}
        if prefix == "au":
            return {"type": "audio", "id": value, "error": ""}
        kind = "cheese" if path.lower().startswith("cheese/") else "bangumi"
        return {"type": kind, "id": code.lower() if prefix == "ep" else value, "error": ""}

    def av2bv(self, aid):
        XOR_CODE = 23442827791579
        MASK_CODE = 2251799813685247
        MAX_AID = 1 << 51
        ALPHABET = "FcwAPNKTMug3GV5Lj7EJnHpWsx4tb8haYeviqBz6rkCy12mUSDQX9RdoZf"
        ENCODE_MAP = 8, 7, 0, 5, 1, 3, 2, 4, 6
        DECODE_MAP = tuple(reversed(ENCODE_MAP))

        BASE = len(ALPHABET)
        PREFIX = "BV1"
        PREFIX_LEN = len(PREFIX)
        CODE_LEN = len(ENCODE_MAP)

        if isinstance(aid, str):
            aid = int(aid)

        bvid = [""] * 9
        tmp = (MAX_AID | aid) ^ XOR_CODE
        for i in range(CODE_LEN):
            bvid[ENCODE_MAP[i]] = ALPHABET[tmp % BASE]
            tmp //= BASE
        return PREFIX + "".join(bvid)

    def bv2av(self, bvid):
        XOR_CODE = 23442827791579
        MASK_CODE = 2251799813685247
        MAX_AID = 1 << 51
        ALPHABET = "FcwAPNKTMug3GV5Lj7EJnHpWsx4tb8haYeviqBz6rkCy12mUSDQX9RdoZf"
        ENCODE_MAP = 8, 7, 0, 5, 1, 3, 2, 4, 6
        DECODE_MAP = tuple(reversed(ENCODE_MAP))

        BASE = len(ALPHABET)
        PREFIX = "BV1"
        PREFIX_LEN = len(PREFIX)
        CODE_LEN = len(ENCODE_MAP)

        assert bvid[:3] == PREFIX

        bvid = bvid[3:]
        tmp = 0
        for i in range(CODE_LEN):
            idx = ALPHABET.index(bvid[DECODE_MAP[i]])
            tmp = tmp * BASE + idx
        return (tmp & MASK_CODE) ^ XOR_CODE
