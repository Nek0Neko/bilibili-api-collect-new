"""定时任务调度"""

import logging
import time

from bilibili.client import BiliClient
from bilibili.dynamics import get_all_recent_dynamics, parse_dynamic_item
from bilibili.videos import fetch_user_videos, parse_video_item
from bilibili.comments import fetch_all_comments
from analysis.sentiment import analyze_comments, compute_snapshot_stats, detect_fluctuation
from storage.database import (
    upsert_monitored_item, item_exists, save_comments, save_snapshot,
    get_recent_snapshots, save_notification, get_all_monitored_items,
)
from notify.notifier import WebhookNotifier, format_fluctuation_message

logger = logging.getLogger(__name__)


def poll_job(config: dict, notifier: WebhookNotifier):
    """主轮询任务：拉取新内容 → 抓评论 → 分析 → 检测波动 → 通知"""
    client = BiliClient(config["bilibili"]["sessdata"])
    max_comments = config.get("scheduler", {}).get("max_comments_per_item", 1000)
    llm_config = config.get("sentiment", {}).get("llm")
    fluctuation_threshold = config.get("sentiment", {}).get("fluctuation_threshold", 0.15)
    neg_ratio_threshold = config.get("sentiment", {}).get("negative_ratio_threshold", 0.20)

    for user in config.get("watch_users", []):
        mid = user["mid"]
        name = user.get("name", str(mid))
        logger.info("Polling user: %s (mid=%s)", name, mid)

        try:
            _process_dynamics(client, mid, max_comments, llm_config)
            _process_videos(client, mid, max_comments, llm_config)
        except Exception as e:
            logger.error("Error processing user %s: %s", name, e, exc_info=True)

    # 检测所有监控项的波动
    _check_fluctuations(notifier, fluctuation_threshold, neg_ratio_threshold)
    logger.info("Poll job completed")


def _process_dynamics(client: BiliClient, mid: int, max_comments: int, llm_config: dict | None):
    """处理用户动态"""
    dynamics = get_all_recent_dynamics(client, str(mid), max_pages=2)
    logger.info("Found %d dynamics for mid=%s", len(dynamics), mid)

    for item in dynamics:
        parsed = parse_dynamic_item(item)
        dynamic_id = parsed["dynamic_id"]

        if not dynamic_id or not parsed["comment_oid"]:
            continue

        is_new = not item_exists(dynamic_id)
        upsert_monitored_item(
            item_id=dynamic_id,
            mid=mid,
            item_type="dynamic",
            title=parsed["title"],
            comment_type=parsed["comment_type"],
            comment_oid=int(parsed["comment_oid"]) if parsed["comment_oid"] else 0,
            created_at=parsed["pub_ts"],
        )

        if is_new or _should_recrawl(dynamic_id):
            _crawl_and_analyze(client, dynamic_id, int(parsed["comment_oid"]),
                               parsed["comment_type"], max_comments, llm_config)


def _process_videos(client: BiliClient, mid: int, max_comments: int, llm_config: dict | None):
    """处理用户视频"""
    videos, _ = fetch_user_videos(client, mid, page=1)
    logger.info("Found %d videos for mid=%s", len(videos), mid)

    for video in videos[:10]:  # 只处理最新10个
        parsed = parse_video_item(video)
        aid = str(parsed["aid"])

        if not aid or aid == "0":
            continue

        is_new = not item_exists(aid)
        upsert_monitored_item(
            item_id=aid,
            mid=mid,
            item_type="video",
            title=parsed["title"],
            comment_type=1,  # 视频评论区type=1
            comment_oid=parsed["aid"],
            created_at=parsed["created"],
        )

        if is_new or _should_recrawl(aid):
            _crawl_and_analyze(client, aid, parsed["aid"], 1, max_comments, llm_config)


def _crawl_and_analyze(client: BiliClient, item_id: str, oid: int,
                       type_code: int, max_comments: int, llm_config: dict | None):
    """抓取评论并分析"""
    logger.info("Crawling comments for item=%s oid=%s type=%s", item_id, oid, type_code)
    raw_comments = fetch_all_comments(client, oid, type_code, max_comments=max_comments)

    if not raw_comments:
        logger.info("No comments found for item=%s", item_id)
        return

    # 情感分析
    analyzed = analyze_comments(raw_comments, llm_config)

    # 保存评论
    save_comments(item_id, analyzed)

    # 生成快照
    stats = compute_snapshot_stats(analyzed)
    save_snapshot(
        item_id=item_id,
        total=stats["total"],
        avg_sentiment=stats["avg_sentiment"],
        positive_ratio=stats["positive_ratio"],
        negative_ratio=stats["negative_ratio"],
        negative_comments=stats["top_negative"],
    )
    logger.info("Item %s: %d comments, avg=%.3f, neg=%.1f%%",
                item_id, stats["total"], stats["avg_sentiment"], stats["negative_ratio"] * 100)


def _should_recrawl(item_id: str) -> bool:
    """判断是否需要重新抓取（距上次抓取超过30分钟则重新抓取）"""
    snapshots = get_recent_snapshots(item_id, limit=1)
    if not snapshots:
        return True
    last_time = snapshots[0].get("snapshot_time", 0)
    return time.time() - last_time > 1800


def _check_fluctuations(notifier: WebhookNotifier, threshold: float, neg_threshold: float):
    """检查所有监控项的波动"""
    items = get_all_monitored_items()
    for item in items:
        snapshots = get_recent_snapshots(item["id"], limit=5)
        if len(snapshots) < 2:
            continue

        fluctuation = detect_fluctuation(snapshots, threshold, neg_threshold)
        if fluctuation:
            title_text = item.get("title", item["id"])
            title, content = format_fluctuation_message(fluctuation, title_text)
            notifier.send(title, content)
            save_notification(item["id"], "; ".join(fluctuation["reasons"]))
            logger.warning("Fluctuation detected for %s: %s", item["id"], fluctuation["reasons"])
