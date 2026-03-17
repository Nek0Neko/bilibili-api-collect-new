"""用户视频列表API

基于 docs/user/space.md
API: GET https://api.bilibili.com/x/space/wbi/arc/search
"""

import logging

from .client import BiliClient
from .wbi import enc_wbi, get_wbi_keys

logger = logging.getLogger(__name__)

VIDEO_SEARCH_URL = "https://api.bilibili.com/x/space/wbi/arc/search"


def fetch_user_videos(client: BiliClient, mid: int, page: int = 1, page_size: int = 30) -> tuple[list[dict], int]:
    """获取用户投稿视频列表

    Args:
        client: B站客户端
        mid: 用户UID
        page: 页码
        page_size: 每页数量

    Returns:
        (视频列表, 视频总数)
    """
    img_key, sub_key = get_wbi_keys(client.sessdata)
    params = enc_wbi(
        params={"mid": mid, "pn": page, "ps": page_size, "order": "pubdate"},
        img_key=img_key,
        sub_key=sub_key,
    )

    data = client.get(VIDEO_SEARCH_URL, params)
    if data.get("code") != 0:
        return [], 0

    vlist = data.get("data", {}).get("list", {}).get("vlist", [])
    total = data.get("data", {}).get("page", {}).get("count", 0)
    return vlist, total


def parse_video_item(video: dict) -> dict:
    """解析视频item，提取关键信息"""
    return {
        "aid": video.get("aid", 0),
        "bvid": video.get("bvid", ""),
        "title": video.get("title", ""),
        "mid": video.get("mid", 0),
        "created": video.get("created", 0),
        "play": video.get("play", 0),
        "comment_count": video.get("comment", 0),
        "description": video.get("description", ""),
    }
