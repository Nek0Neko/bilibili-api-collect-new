"""B站舆情监控系统 - 入口

启动定时调度器和Web仪表盘
"""

import logging
import sys
import threading
from pathlib import Path

import yaml
import uvicorn
from apscheduler.schedulers.background import BackgroundScheduler

from storage.database import init_db
from scheduler.jobs import poll_job
from notify.notifier import WebhookNotifier
from web.app import app

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

CONFIG_PATH = Path(__file__).parent / "config.yaml"


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        logger.error("配置文件不存在: %s", CONFIG_PATH)
        logger.error("请复制 config.example.yaml 为 config.yaml 并填写配置")
        sys.exit(1)
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def main():
    config = load_config()
    logger.info("配置加载完成，监控 %d 个用户", len(config.get("watch_users", [])))

    # 初始化数据库
    init_db()

    # 初始化通知器
    webhook_config = config.get("notify", {}).get("webhook", {})
    notifier = WebhookNotifier(
        url=webhook_config.get("url", ""),
        platform=webhook_config.get("platform", "wechat"),
    )

    # 启动定时任务
    interval = config.get("scheduler", {}).get("interval_minutes", 10)
    scheduler = BackgroundScheduler()
    scheduler.add_job(
        poll_job, "interval", minutes=interval,
        args=[config, notifier],
        id="poll_job",
        name="B站舆情轮询",
    )
    scheduler.start()
    logger.info("定时任务已启动，间隔 %d 分钟", interval)

    # 首次立即执行一次
    threading.Thread(target=poll_job, args=(config, notifier), daemon=True).start()

    # 启动Web服务
    web_config = config.get("web", {})
    host = web_config.get("host", "0.0.0.0")
    port = web_config.get("port", 8080)
    logger.info("Web仪表盘启动: http://%s:%d", host, port)

    try:
        uvicorn.run(app, host=host, port=port, log_level="info")
    except KeyboardInterrupt:
        logger.info("收到停止信号，正在关闭...")
    finally:
        scheduler.shutdown()
        logger.info("系统已停止")


if __name__ == "__main__":
    main()
