"""情感分析模块 - SnowNLP初筛 + 大模型二次确认"""

import json
import logging

from snownlp import SnowNLP

logger = logging.getLogger(__name__)


def analyze_sentiment_snownlp(text: str) -> float:
    """SnowNLP情感分析，返回0~1（0=负面，1=正面）"""
    if not text or not text.strip():
        return 0.5
    try:
        return SnowNLP(text).sentiments
    except Exception:
        return 0.5


def analyze_sentiment_llm(texts: list[str], config: dict) -> list[dict]:
    """使用大模型批量分析负面评论

    Returns:
        [{text, is_negative, severity, reason}]
    """
    try:
        import anthropic
    except ImportError:
        logger.warning("anthropic package not installed, skipping LLM analysis")
        return [{"text": t, "is_negative": True, "severity": "unknown", "reason": ""} for t in texts]

    api_key = config.get("api_key", "")
    model = config.get("model", "claude-haiku-4-5-20251001")
    batch_size = config.get("batch_size", 20)

    if not api_key:
        logger.warning("LLM API key not configured, skipping LLM analysis")
        return [{"text": t, "is_negative": True, "severity": "unknown", "reason": ""} for t in texts]

    client = anthropic.Anthropic(api_key=api_key)
    results = []

    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        numbered = "\n".join(f"{j+1}. {t}" for j, t in enumerate(batch))

        prompt = f"""分析以下评论的情感倾向。对每条评论判断：
1. is_negative: 是否为负面评论（true/false）
2. severity: 严重程度（mild/moderate/severe）
3. reason: 负面原因简述（如"吐槽质量差"、"恶意攻击"等），正面则留空

评论列表：
{numbered}

请以JSON数组格式返回，每个元素包含 index、is_negative、severity、reason 字段。只返回JSON，不要其他文字。"""

        try:
            response = client.messages.create(
                model=model,
                max_tokens=2000,
                messages=[{"role": "user", "content": prompt}],
            )
            text_resp = response.content[0].text.strip()
            # 提取JSON部分
            if text_resp.startswith("```"):
                text_resp = text_resp.split("\n", 1)[1].rsplit("```", 1)[0]
            parsed = json.loads(text_resp)

            for item in parsed:
                idx = item.get("index", 0) - 1
                if 0 <= idx < len(batch):
                    results.append({
                        "text": batch[idx],
                        "is_negative": item.get("is_negative", True),
                        "severity": item.get("severity", "unknown"),
                        "reason": item.get("reason", ""),
                    })
        except Exception as e:
            logger.error("LLM analysis failed for batch: %s", e)
            results.extend([{"text": t, "is_negative": True, "severity": "unknown", "reason": ""} for t in batch])

    return results


def analyze_comments(comments: list[dict], llm_config: dict | None = None) -> list[dict]:
    """混合情感分析：SnowNLP初筛 → 大模型确认负面

    Args:
        comments: [{content, ...}]
        llm_config: LLM配置（为None或enabled=False时仅用SnowNLP）

    Returns:
        comments with added sentiment_score, llm_confirmed, llm_severity, llm_reason
    """
    negative_threshold = 0.4

    # 第一阶段：SnowNLP打分
    for c in comments:
        c["sentiment_score"] = analyze_sentiment_snownlp(c.get("content", ""))

    # 第二阶段：大模型确认负面评论
    if llm_config and llm_config.get("enabled"):
        negative_comments = [c for c in comments if c["sentiment_score"] < negative_threshold]
        if negative_comments:
            negative_texts = [c["content"] for c in negative_comments]
            llm_results = analyze_sentiment_llm(negative_texts, llm_config)

            # 建立text→结果的映射
            llm_map = {r["text"]: r for r in llm_results}

            for c in negative_comments:
                llm_result = llm_map.get(c["content"])
                if llm_result:
                    c["llm_confirmed"] = 1 if llm_result["is_negative"] else 0
                    c["llm_severity"] = llm_result.get("severity", "")
                    c["llm_reason"] = llm_result.get("reason", "")
                    # 如果大模型判定不是负面，调整分数
                    if not llm_result["is_negative"]:
                        c["sentiment_score"] = 0.5

            logger.info("LLM confirmed %d/%d negative comments",
                        sum(1 for c in negative_comments if c.get("llm_confirmed")),
                        len(negative_comments))

    return comments


def compute_snapshot_stats(comments: list[dict]) -> dict:
    """计算情感快照统计"""
    if not comments:
        return {
            "total": 0, "avg_sentiment": 0.5,
            "positive_ratio": 0, "negative_ratio": 0,
            "top_negative": [],
        }

    scores = [c.get("sentiment_score", 0.5) for c in comments]
    total = len(scores)
    avg = sum(scores) / total
    positive = sum(1 for s in scores if s > 0.6) / total
    negative = sum(1 for s in scores if s < 0.4) / total

    # 取top负面评论
    negative_comments = sorted(
        [c for c in comments if c.get("sentiment_score", 0.5) < 0.4],
        key=lambda c: c.get("sentiment_score", 0.5)
    )[:10]

    top_negative = [
        {
            "content": c["content"][:100],
            "score": round(c.get("sentiment_score", 0), 3),
            "username": c.get("username", ""),
            "severity": c.get("llm_severity", ""),
        }
        for c in negative_comments
    ]

    return {
        "total": total,
        "avg_sentiment": round(avg, 4),
        "positive_ratio": round(positive, 4),
        "negative_ratio": round(negative, 4),
        "top_negative": top_negative,
    }


def detect_fluctuation(snapshots: list[dict], threshold: float = 0.15,
                       neg_ratio_threshold: float = 0.20) -> dict | None:
    """检测舆情波动

    Args:
        snapshots: 按时间倒序排列的快照列表（至少需要2个）
        threshold: 平均情感下降阈值
        neg_ratio_threshold: 负面比例上升阈值

    Returns:
        波动信息dict，或None
    """
    if len(snapshots) < 2:
        return None

    current = snapshots[0]
    previous = snapshots[1]

    reasons = []

    # 检查平均情感下降
    sentiment_drop = previous["avg_sentiment"] - current["avg_sentiment"]
    if sentiment_drop > threshold:
        reasons.append(
            f"平均情感分下降 {sentiment_drop:.3f} "
            f"({previous['avg_sentiment']:.3f} → {current['avg_sentiment']:.3f})"
        )

    # 检查负面比例上升
    neg_rise = current["negative_ratio"] - previous["negative_ratio"]
    if neg_rise > neg_ratio_threshold:
        reasons.append(
            f"负面评论比例上升 {neg_rise:.1%} "
            f"({previous['negative_ratio']:.1%} → {current['negative_ratio']:.1%})"
        )

    if reasons:
        return {
            "item_id": current["item_id"],
            "reasons": reasons,
            "current_snapshot": current,
            "previous_snapshot": previous,
        }

    return None
