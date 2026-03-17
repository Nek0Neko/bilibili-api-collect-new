"""评论抓取API

基于 docs/comment/list.md + docs/comment/readme.md
主评论: GET https://api.bilibili.com/x/v2/reply
子评论: GET https://api.bilibili.com/x/v2/reply/reply

评论区类型代码:
  1  = 视频 (oid=avid)
  11 = 相簿/图片动态 (oid=相簿id)
  17 = 纯文字/转发动态 (oid=动态id)
"""

import logging

from .client import BiliClient

logger = logging.getLogger(__name__)

REPLY_URL = "https://api.bilibili.com/x/v2/reply"
REPLY_REPLY_URL = "https://api.bilibili.com/x/v2/reply/reply"


def fetch_comments_page(client: BiliClient, oid: int, type_code: int,
                        page: int = 1, page_size: int = 20, sort: int = 0) -> dict:
    """获取单页评论

    Args:
        oid: 评论区对象id
        type_code: 评论区类型 (1=视频, 11=图片动态, 17=文字动态)
        page: 页码
        page_size: 每页数量 (1-20)
        sort: 排序 (0=时间, 1=点赞, 2=回复数)
    """
    params = {
        "type": type_code,
        "oid": oid,
        "pn": page,
        "ps": min(page_size, 20),
        "sort": sort,
        "nohot": 1,
    }
    return client.get(REPLY_URL, params)


def fetch_sub_comments_page(client: BiliClient, oid: int, type_code: int,
                            root_rpid: int, page: int = 1) -> dict:
    """获取指定评论的子评论"""
    params = {
        "type": type_code,
        "oid": oid,
        "root": root_rpid,
        "pn": page,
        "ps": 20,
    }
    return client.get(REPLY_REPLY_URL, params)


def fetch_all_comments(client: BiliClient, oid: int, type_code: int,
                       max_comments: int = 1000) -> list[dict]:
    """全量抓取评论（主评论 + 子评论）

    Args:
        oid: 评论区对象id
        type_code: 评论区类型
        max_comments: 最大抓取评论数

    Returns:
        评论列表 [{rpid, mid, username, content, like, ctime, is_sub}]
    """
    all_comments = []
    page = 1

    while len(all_comments) < max_comments:
        data = fetch_comments_page(client, oid, type_code, page=page)
        if data.get("code") != 0:
            break

        replies = data.get("data", {}).get("replies")
        if not replies:
            break

        for reply in replies:
            comment = _parse_reply(reply, is_sub=False)
            all_comments.append(comment)

            # 抓取子评论
            if reply.get("rcount", 0) > 0:
                sub_comments = _fetch_all_sub_comments(
                    client, oid, type_code, reply["rpid"],
                    max_count=max_comments - len(all_comments)
                )
                all_comments.extend(sub_comments)

            if len(all_comments) >= max_comments:
                break

        total_pages = _calc_total_pages(data)
        if page >= total_pages:
            break
        page += 1

    logger.info("Fetched %d comments for oid=%s type=%s", len(all_comments), oid, type_code)
    return all_comments[:max_comments]


def _fetch_all_sub_comments(client: BiliClient, oid: int, type_code: int,
                            root_rpid: int, max_count: int = 200) -> list[dict]:
    """抓取一条主评论下的所有子评论"""
    sub_comments = []
    page = 1
    while len(sub_comments) < max_count:
        data = fetch_sub_comments_page(client, oid, type_code, root_rpid, page)
        if data.get("code") != 0:
            break
        replies = data.get("data", {}).get("replies")
        if not replies:
            break
        for reply in replies:
            sub_comments.append(_parse_reply(reply, is_sub=True))
        page_info = data.get("data", {}).get("page", {})
        total = page_info.get("count", 0)
        if page * 20 >= total:
            break
        page += 1
    return sub_comments[:max_count]


def _parse_reply(reply: dict, is_sub: bool) -> dict:
    """解析单条评论"""
    member = reply.get("member", {})
    content = reply.get("content", {})
    return {
        "rpid": reply.get("rpid", 0),
        "mid": reply.get("mid", 0),
        "username": member.get("uname", ""),
        "content": content.get("message", ""),
        "like": reply.get("like", 0),
        "ctime": reply.get("ctime", 0),
        "is_sub": is_sub,
    }


def _calc_total_pages(data: dict) -> int:
    """计算总页数"""
    page_info = data.get("data", {}).get("page", {})
    count = page_info.get("count", 0)
    size = page_info.get("size", 20)
    if size <= 0:
        return 1
    return (count + size - 1) // size
