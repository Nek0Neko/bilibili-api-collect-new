"""用户动态API

基于 docs/dynamic/space.md
API: GET https://api.bilibili.com/x/polymer/web-dynamic/v1/feed/space
"""

import logging

from .client import BiliClient

logger = logging.getLogger(__name__)

DYNAMIC_SPACE_URL = "https://api.bilibili.com/x/polymer/web-dynamic/v1/feed/space"


def fetch_user_dynamics(client: BiliClient, mid: str, offset: str = "") -> tuple[list[dict], str]:
    """获取用户空间动态列表

    Args:
        client: B站客户端
        mid: 用户UID
        offset: 分页偏移量（首次为空）

    Returns:
        (动态列表, 下一页offset)
    """
    params = {
        "host_mid": mid,
        "platform": "web",
        "features": "itemOpusStyle,listOnlyfans,opusBigCover,onlyfansVote",
    }
    if offset:
        params["offset"] = offset

    data = client.get(DYNAMIC_SPACE_URL, params)
    if data.get("code") != 0:
        return [], ""

    items = data.get("data", {}).get("items", [])
    next_offset = data.get("data", {}).get("offset", "")
    has_more = data.get("data", {}).get("has_more", False)

    return items, next_offset if has_more else ""


def get_all_recent_dynamics(client: BiliClient, mid: str, max_pages: int = 3) -> list[dict]:
    """获取用户最近的动态（多页）"""
    all_items = []
    offset = ""
    for _ in range(max_pages):
        items, offset = fetch_user_dynamics(client, mid, offset)
        if not items:
            break
        all_items.extend(items)
        if not offset:
            break
    return all_items


def parse_dynamic_item(item: dict) -> dict:
    """解析动态item，提取关键信息"""
    dynamic_id = item.get("id_str", "")
    dynamic_type = item.get("type", "")
    basic = item.get("basic", {})
    comment_type = basic.get("comment_type", 0)
    comment_id = basic.get("comment_id_str", "")

    modules = item.get("modules", {})
    author = modules.get("module_author", {})
    dynamic_module = modules.get("module_dynamic", {})
    stat = modules.get("module_stat", {})

    # 提取文字内容
    title = ""
    desc = dynamic_module.get("desc", {})
    if desc:
        title = desc.get("text", "")
    major = dynamic_module.get("major", {})
    if major and major.get("type") == "MAJOR_TYPE_ARCHIVE":
        archive = major.get("archive", {})
        title = archive.get("title", title)

    return {
        "dynamic_id": dynamic_id,
        "type": dynamic_type,
        "comment_type": comment_type,
        "comment_oid": comment_id,
        "title": title[:200] if title else "",
        "author_name": author.get("name", ""),
        "author_mid": author.get("mid", 0),
        "pub_ts": author.get("pub_ts", 0),
    }
