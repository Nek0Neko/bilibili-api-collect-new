"""SQLite数据库操作"""

import json
import logging
import sqlite3
import time
from pathlib import Path

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent.parent / "data" / "sentiment.db"


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """初始化数据库表"""
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS monitored_items (
            id TEXT PRIMARY KEY,
            mid INTEGER NOT NULL,
            type TEXT NOT NULL,
            title TEXT,
            comment_type INTEGER,
            comment_oid INTEGER,
            created_at INTEGER,
            last_crawled_at INTEGER
        );

        CREATE TABLE IF NOT EXISTS comments (
            rpid INTEGER PRIMARY KEY,
            item_id TEXT NOT NULL,
            mid INTEGER,
            username TEXT,
            content TEXT NOT NULL,
            sentiment_score REAL,
            llm_confirmed INTEGER DEFAULT 0,
            llm_severity TEXT,
            llm_reason TEXT,
            like_count INTEGER,
            ctime INTEGER,
            created_at REAL DEFAULT (strftime('%s','now')),
            FOREIGN KEY (item_id) REFERENCES monitored_items(id)
        );

        CREATE TABLE IF NOT EXISTS sentiment_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id TEXT NOT NULL,
            snapshot_time INTEGER,
            total_comments INTEGER,
            avg_sentiment REAL,
            positive_ratio REAL,
            negative_ratio REAL,
            negative_comments TEXT,
            FOREIGN KEY (item_id) REFERENCES monitored_items(id)
        );

        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id TEXT,
            trigger_reason TEXT,
            sent_at REAL DEFAULT (strftime('%s','now'))
        );

        CREATE INDEX IF NOT EXISTS idx_comments_item ON comments(item_id);
        CREATE INDEX IF NOT EXISTS idx_snapshots_item ON sentiment_snapshots(item_id);
        CREATE INDEX IF NOT EXISTS idx_snapshots_time ON sentiment_snapshots(snapshot_time);
    """)
    conn.commit()
    conn.close()
    logger.info("Database initialized at %s", DB_PATH)


def upsert_monitored_item(item_id: str, mid: int, item_type: str, title: str,
                          comment_type: int, comment_oid: int, created_at: int):
    conn = get_connection()
    conn.execute("""
        INSERT INTO monitored_items (id, mid, type, title, comment_type, comment_oid, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET title=excluded.title, last_crawled_at=?
    """, (item_id, mid, item_type, title, comment_type, comment_oid, created_at, int(time.time())))
    conn.commit()
    conn.close()


def item_exists(item_id: str) -> bool:
    conn = get_connection()
    row = conn.execute("SELECT 1 FROM monitored_items WHERE id = ?", (item_id,)).fetchone()
    conn.close()
    return row is not None


def save_comments(item_id: str, comments: list[dict]):
    """批量保存评论（跳过已存在的）"""
    conn = get_connection()
    for c in comments:
        conn.execute("""
            INSERT OR IGNORE INTO comments (rpid, item_id, mid, username, content, sentiment_score,
                                            llm_confirmed, llm_severity, llm_reason, like_count, ctime)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (c["rpid"], item_id, c.get("mid"), c.get("username"), c["content"],
              c.get("sentiment_score"), c.get("llm_confirmed", 0),
              c.get("llm_severity"), c.get("llm_reason"),
              c.get("like", 0), c.get("ctime", 0)))
    conn.commit()
    conn.close()


def save_snapshot(item_id: str, total: int, avg_sentiment: float,
                  positive_ratio: float, negative_ratio: float,
                  negative_comments: list[dict]):
    conn = get_connection()
    conn.execute("""
        INSERT INTO sentiment_snapshots (item_id, snapshot_time, total_comments,
                                         avg_sentiment, positive_ratio, negative_ratio, negative_comments)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (item_id, int(time.time()), total, avg_sentiment, positive_ratio,
          negative_ratio, json.dumps(negative_comments, ensure_ascii=False)))
    conn.commit()
    conn.close()


def get_recent_snapshots(item_id: str, limit: int = 10) -> list[dict]:
    conn = get_connection()
    rows = conn.execute("""
        SELECT * FROM sentiment_snapshots
        WHERE item_id = ?
        ORDER BY snapshot_time DESC
        LIMIT ?
    """, (item_id, limit)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_all_monitored_items() -> list[dict]:
    conn = get_connection()
    rows = conn.execute("SELECT * FROM monitored_items ORDER BY created_at DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_item_comments(item_id: str, limit: int = 50) -> list[dict]:
    conn = get_connection()
    rows = conn.execute("""
        SELECT * FROM comments WHERE item_id = ?
        ORDER BY ctime DESC LIMIT ?
    """, (item_id, limit)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def save_notification(item_id: str, reason: str):
    conn = get_connection()
    conn.execute("INSERT INTO notifications (item_id, trigger_reason) VALUES (?, ?)",
                 (item_id, reason))
    conn.commit()
    conn.close()


def get_recent_notifications(limit: int = 20) -> list[dict]:
    conn = get_connection()
    rows = conn.execute("""
        SELECT n.*, m.title, m.mid FROM notifications n
        LEFT JOIN monitored_items m ON n.item_id = m.id
        ORDER BY n.sent_at DESC LIMIT ?
    """, (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_snapshots_for_chart(item_id: str, limit: int = 50) -> list[dict]:
    conn = get_connection()
    rows = conn.execute("""
        SELECT snapshot_time, avg_sentiment, positive_ratio, negative_ratio, total_comments
        FROM sentiment_snapshots
        WHERE item_id = ?
        ORDER BY snapshot_time ASC
        LIMIT ?
    """, (item_id, limit)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_items_by_mid(mid: int) -> list[dict]:
    conn = get_connection()
    rows = conn.execute("""
        SELECT * FROM monitored_items WHERE mid = ? ORDER BY created_at DESC
    """, (mid,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]
