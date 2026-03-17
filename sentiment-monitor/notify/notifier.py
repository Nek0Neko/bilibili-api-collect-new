"""Webhook通知模块

支持：企业微信、钉钉、飞书、Telegram Bot
"""

import json
import logging

import requests

logger = logging.getLogger(__name__)


class WebhookNotifier:
    def __init__(self, url: str, platform: str = "wechat"):
        self.url = url
        self.platform = platform

    def send(self, title: str, content: str) -> bool:
        """发送通知

        Args:
            title: 通知标题
            content: 通知内容（支持markdown）

        Returns:
            是否发送成功
        """
        if not self.url:
            logger.warning("Webhook URL not configured, skipping notification")
            return False

        try:
            payload = self._build_payload(title, content)
            resp = requests.post(self.url, json=payload, timeout=10)
            resp.raise_for_status()
            logger.info("Notification sent: %s", title)
            return True
        except Exception as e:
            logger.error("Failed to send notification: %s", e)
            return False

    def _build_payload(self, title: str, content: str) -> dict:
        full_text = f"## {title}\n\n{content}"

        if self.platform == "wechat":
            return {
                "msgtype": "markdown",
                "markdown": {"content": full_text}
            }
        elif self.platform == "dingtalk":
            return {
                "msgtype": "markdown",
                "markdown": {"title": title, "text": full_text}
            }
        elif self.platform == "feishu":
            return {
                "msg_type": "interactive",
                "card": {
                    "header": {"title": {"tag": "plain_text", "content": title}},
                    "elements": [{"tag": "markdown", "content": content}]
                }
            }
        elif self.platform == "telegram":
            return {
                "text": f"*{title}*\n\n{content}",
                "parse_mode": "Markdown",
            }
        else:
            return {"title": title, "content": content}


def format_fluctuation_message(fluctuation: dict, item_title: str = "") -> tuple[str, str]:
    """格式化舆情波动通知

    Returns:
        (title, content)
    """
    title = f"舆情波动预警 - {item_title or fluctuation['item_id']}"

    current = fluctuation["current_snapshot"]
    reasons = "\n".join(f"- {r}" for r in fluctuation["reasons"])

    neg_comments_text = ""
    neg_data = current.get("negative_comments")
    if neg_data:
        try:
            neg_list = json.loads(neg_data) if isinstance(neg_data, str) else neg_data
            for i, nc in enumerate(neg_list[:5], 1):
                neg_comments_text += f"\n{i}. {nc.get('content', '')[:60]}（分数: {nc.get('score', '')}）"
        except (json.JSONDecodeError, TypeError):
            pass

    content = f"""**触发原因:**
{reasons}

**当前数据:**
- 总评论数: {current.get('total_comments', 'N/A')}
- 平均情感分: {current.get('avg_sentiment', 'N/A'):.3f}
- 正面比例: {current.get('positive_ratio', 0):.1%}
- 负面比例: {current.get('negative_ratio', 0):.1%}

**典型负面评论:**{neg_comments_text or ' 无'}
"""
    return title, content
