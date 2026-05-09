"""
数据存储模块 - SQLite 数据库层
提供番茄钟应用的所有数据持久化能力
"""

import sqlite3
import os
import csv
import shutil
from datetime import datetime, timedelta
from typing import Any


# ==================== 数据库操作 ====================

DB_PATH: str | None = None
_conn: sqlite3.Connection | None = None


def get_conn() -> sqlite3.Connection:
    """获取数据库连接（单例）"""
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(DB_PATH)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA foreign_keys=ON")
    return _conn


# ==================== 默认设置 ====================

DEFAULT_SETTINGS = {
    "focus_duration": "25",
    "short_break_duration": "5",
    "long_break_duration": "15",
    "pomodoros_before_long_break": "4",
    "theme": "warm",
    "auto_start_break": "true",
    "auto_start_focus": "false",
    "sound_enabled": "true",
    "tick_sound": "false",
}


# ==================== Schema ====================

CREATE_SESSIONS_TABLE = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    mode TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'running',
    planned_duration INTEGER NOT NULL,
    actual_duration INTEGER,
    task_name TEXT DEFAULT '',
    tags TEXT DEFAULT '',
    start_time TEXT NOT NULL,
    end_time TEXT,
    pause_duration INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now'))
);
"""

CREATE_SESSIONS_INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_sessions_start ON sessions(start_time);",
    "CREATE INDEX IF NOT EXISTS idx_sessions_status ON sessions(status);",
]

CREATE_DAILY_STATS_TABLE = """
CREATE TABLE IF NOT EXISTS daily_stats (
    date TEXT PRIMARY KEY,
    total_focus_sessions INTEGER DEFAULT 0,
    total_focus_seconds INTEGER DEFAULT 0,
    completed_pomodoros INTEGER DEFAULT 0,
    updated_at TEXT DEFAULT (datetime('now'))
);
"""

CREATE_SETTINGS_TABLE = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT DEFAULT (datetime('now'))
);
"""

CREATE_SCHEMA_VERSION_TABLE = """
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY,
    applied_at TEXT DEFAULT (datetime('now'))
);
"""


# ==================== 初始化 ====================

def init_db(db_path: str):
    """初始化数据库

    创建所有表和索引，写入默认设置（如果 settings 表为空）。

    Args:
        db_path: 数据库文件路径
    """
    global DB_PATH
    DB_PATH = db_path

    os.makedirs(os.path.dirname(db_path), exist_ok=True)

    conn = get_conn()
    conn.execute(CREATE_SESSIONS_TABLE)
    for idx in CREATE_SESSIONS_INDEXES:
        conn.execute(idx)
    conn.execute(CREATE_DAILY_STATS_TABLE)
    conn.execute(CREATE_SETTINGS_TABLE)
    conn.execute(CREATE_SCHEMA_VERSION_TABLE)
    conn.commit()

    # 写入默认设置
    existing = conn.execute("SELECT COUNT(*) FROM settings").fetchone()[0]
    if existing == 0:
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?)",
                (key, value),
            )
        conn.commit()


def close_db():
    """关闭数据库连接"""
    global _conn
    if _conn:
        _conn.close()
        _conn = None


# ==================== Sessions CRUD ====================

def create_session(
    session_id: str,
    mode: str,
    planned_duration: int,
    start_time: str,
    task_name: str = "",
    tags: str = "",
) -> bool:
    """创建专注会话记录

    Args:
        session_id: UUID
        mode: 'focus' | 'short_break' | 'long_break'
        planned_duration: 计划时长（秒）
        start_time: ISO 8601 格式开始时间
        task_name: 任务名（可选）
        tags: 逗号分隔标签（预留）

    Returns:
        是否成功
    """
    try:
        get_conn().execute(
            """INSERT INTO sessions
               (id, mode, status, planned_duration, start_time, task_name, tags)
               VALUES (?, ?, 'running', ?, ?, ?, ?)""",
            (session_id, mode, planned_duration, start_time, task_name, tags),
        )
        get_conn().commit()
        return True
    except Exception:
        return False


def update_session(session_id: str, **kwargs) -> bool:
    """更新会话记录

    Args:
        session_id: 会话 ID
        **kwargs: 要更新的字段键值对

    Returns:
        是否成功
    """
    if not kwargs:
        return False
    set_clause = ", ".join(f"{k} = ?" for k in kwargs.keys())
    values = list(kwargs.values()) + [session_id]
    try:
        get_conn().execute(
            f"UPDATE sessions SET {set_clause}, updated_at = datetime('now') WHERE id = ?",
            values,
        )
        get_conn().commit()
        return True
    except Exception:
        return False


def get_session(session_id: str) -> dict | None:
    """查询单个会话

    Args:
        session_id: 会话 ID

    Returns:
        会话字典或 None
    """
    row = get_conn().execute(
        "SELECT * FROM sessions WHERE id = ?", (session_id,)
    ).fetchone()
    return dict(row) if row else None


def get_running_session() -> dict | None:
    """查询状态为 running 的未完成会话

    Returns:
        会话字典或 None
    """
    row = get_conn().execute(
        "SELECT * FROM sessions WHERE status = 'running' ORDER BY start_time DESC LIMIT 1"
    ).fetchone()
    return dict(row) if row else None


def get_sessions(date_from: str, date_to: str,
                 mode: str | None = None) -> list[dict]:
    """按日期范围查询会话

    Args:
        date_from: 起始日期 'YYYY-MM-DD'
        date_to: 结束日期 'YYYY-MM-DD'
        mode: 筛选模式，None 表示全部

    Returns:
        会话字典列表
    """
    if mode:
        rows = get_conn().execute(
            """SELECT * FROM sessions
               WHERE date(start_time) BETWEEN ? AND ? AND mode = ?
               ORDER BY start_time DESC""",
            (date_from, date_to, mode),
        ).fetchall()
    else:
        rows = get_conn().execute(
            """SELECT * FROM sessions
               WHERE date(start_time) BETWEEN ? AND ?
               ORDER BY start_time DESC""",
            (date_from, date_to),
        ).fetchall()
    return [dict(r) for r in rows]


# ==================== 每日统计 ====================

def get_today_stats() -> dict:
    """获取今日统计

    Returns:
        {'completed_pomodoros': int, 'total_focus_sessions': int,
         'total_focus_seconds': int}
    """
    today = datetime.now().strftime("%Y-%m-%d")
    row = get_conn().execute(
        "SELECT * FROM daily_stats WHERE date = ?", (today,)
    ).fetchone()
    if row:
        return dict(row)
    return {"completed_pomodoros": 0, "total_focus_sessions": 0,
            "total_focus_seconds": 0, "date": today}


def update_daily_stats(date: str, completed_pomodoro: bool = False,
                       focus_seconds: int = 0):
    """更新当日统计

    如果当日记录不存在则创建，存在则累加。

    Args:
        date: 'YYYY-MM-DD'
        completed_pomodoro: 是否完成了一个番茄
        focus_seconds: 本次专注增加的秒数
    """
    conn = get_conn()
    existing = conn.execute(
        "SELECT * FROM daily_stats WHERE date = ?", (date,)
    ).fetchone()

    if existing:
        if completed_pomodoro:
            conn.execute(
                "UPDATE daily_stats SET completed_pomodoros = completed_pomodoros + 1, "
                "total_focus_sessions = total_focus_sessions + 1, "
                "updated_at = datetime('now') WHERE date = ?",
                (date,),
            )
        if focus_seconds > 0:
            conn.execute(
                "UPDATE daily_stats SET total_focus_seconds = total_focus_seconds + ?, "
                "updated_at = datetime('now') WHERE date = ?",
                (focus_seconds, date),
            )
    else:
        conn.execute(
            """INSERT INTO daily_stats
               (date, total_focus_sessions, completed_pomodoros, total_focus_seconds)
               VALUES (?, ?, ?, ?)""",
            (date,
             1 if completed_pomodoro else 0,
             1 if completed_pomodoro else 0,
             focus_seconds),
        )
    conn.commit()


def get_history(days: int = 30) -> list[dict]:
    """获取历史每日统计

    Args:
        days: 最近 N 天

    Returns:
        每日统计字典列表，按日期降序
    """
    since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    rows = get_conn().execute(
        """SELECT * FROM daily_stats
           WHERE date >= ?
           ORDER BY date DESC""",
        (since,),
    ).fetchall()
    return [dict(r) for r in rows]


# ==================== 设置管理 ====================

def get_setting(key: str, default: Any = None) -> Any:
    """读取设置项

    Args:
        key: 设置键名
        default: 不存在时的默认值

    Returns:
        设置值（字符串）或默认值
    """
    row = get_conn().execute(
        "SELECT value FROM settings WHERE key = ?", (key,)
    ).fetchone()
    if row:
        return row["value"]
    return default


def set_setting(key: str, value: Any):
    """写入/更新设置项

    Args:
        key: 设置键名
        value: 设置值
    """
    conn = get_conn()
    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value, updated_at) VALUES (?, ?, datetime('now'))",
        (key, str(value)),
    )
    conn.commit()


def get_all_settings() -> dict:
    """获取所有设置

    Returns:
        设置字典
    """
    rows = get_conn().execute("SELECT key, value FROM settings").fetchall()
    return {r["key"]: r["value"] for r in rows}


# ==================== 数据导出 ====================

def export_csv(filepath: str, date_from: str = "",
               date_to: str = "") -> bool:
    """导出专注数据到 CSV 文件

    Args:
        filepath: 导出文件路径
        date_from: 起始日期，空表示不限
        date_to: 结束日期，空表示不限

    Returns:
        是否成功
    """
    try:
        if not date_from:
            date_from = "2000-01-01"
        if not date_to:
            date_to = datetime.now().strftime("%Y-%m-%d")

        rows = get_conn().execute(
            """SELECT start_time, end_time, mode, status,
                      planned_duration, actual_duration, task_name
               FROM sessions
               WHERE date(start_time) BETWEEN ? AND ?
               ORDER BY start_time DESC""",
            (date_from, date_to),
        ).fetchall()

        with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["开始时间", "结束时间", "模式", "状态",
                             "计划时长(秒)", "实际时长(秒)", "任务名"])
            for r in rows:
                writer.writerow([
                    r["start_time"], r["end_time"],
                    r["mode"], r["status"],
                    r["planned_duration"],
                    r["actual_duration"] or "",
                    r["task_name"],
                ])
        return True
    except Exception:
        return False


# ==================== 备份 ====================

def backup_db(backup_dir: str) -> str | None:
    """备份数据库文件

    Args:
        backup_dir: 备份目录

    Returns:
        备份文件路径，失败返回 None
    """
    if not DB_PATH or not os.path.exists(DB_PATH):
        return None
    os.makedirs(backup_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(backup_dir, f"pomodoro_backup_{timestamp}.db")
    try:
        shutil.copy2(DB_PATH, backup_path)
        return backup_path
    except Exception:
        return None
