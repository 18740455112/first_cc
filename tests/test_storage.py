"""
Storage 单元测试
"""

import pytest
import os
import tempfile
import time
import csv
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import storage as store


@pytest.fixture
def db():
    """初始化临时数据库"""
    db_path = os.path.join(tempfile.gettempdir(), f"test_storage_{int(time.time())}.db")
    store.init_db(db_path)
    yield
    try:
        store.close_db()
        os.remove(db_path)
    except Exception:
        pass


def test_init_db(db):
    """init_db 建表正确"""
    conn = store.get_conn()
    tables = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    names = [r["name"] for r in tables]
    assert "sessions" in names
    assert "daily_stats" in names
    assert "settings" in names
    assert "schema_version" in names


def test_default_settings(db):
    """首次初始化时默认设置已写入"""
    assert store.get_setting("focus_duration") == "25"
    assert store.get_setting("short_break_duration") == "5"
    assert store.get_setting("long_break_duration") == "15"
    assert store.get_setting("pomodoros_before_long_break") == "4"
    assert store.get_setting("theme") == "warm"


def test_create_session(db):
    """创建 session"""
    ok = store.create_session("test-1", "focus", 1500, "2026-05-09T10:00:00")
    assert ok


def test_get_session(db):
    """查询 session"""
    store.create_session("test-2", "focus", 1500, "2026-05-09T10:00:00")
    s = store.get_session("test-2")
    assert s is not None
    assert s["mode"] == "focus"
    assert s["planned_duration"] == 1500
    assert s["status"] == "running"


def test_update_session(db):
    """更新 session"""
    store.create_session("test-3", "focus", 1500, "2026-05-09T10:00:00")
    store.update_session("test-3", status="completed", actual_duration=1500)
    s = store.get_session("test-3")
    assert s["status"] == "completed"
    assert s["actual_duration"] == 1500


def test_get_running_session(db):
    """获取 running 状态的 session"""
    store.create_session("test-4", "focus", 1500, "2026-05-09T10:00:00")
    store.create_session("test-5", "focus", 1500, "2026-05-09T10:01:00")
    store.update_session("test-4", status="completed")

    running = store.get_running_session()
    assert running is not None
    assert running["id"] == "test-5"
    assert running["status"] == "running"


def test_get_sessions_by_date(db):
    """按日期范围查询"""
    store.create_session("s1", "focus", 1500, "2026-05-01T10:00:00")
    store.create_session("s2", "focus", 1500, "2026-05-03T10:00:00")
    store.create_session("s3", "focus", 1500, "2026-05-05T10:00:00")

    result = store.get_sessions("2026-05-02", "2026-05-04")
    ids = [r["id"] for r in result]
    assert "s1" not in ids
    assert "s2" in ids
    assert "s3" not in ids


def test_get_today_stats_empty(db):
    """初始时今日统计为 0"""
    stats = store.get_today_stats()
    assert stats["completed_pomodoros"] == 0
    assert stats["total_focus_seconds"] == 0


def test_update_daily_stats(db):
    """更新后统计累加正确"""
    from datetime import datetime
    today = datetime.now().strftime("%Y-%m-%d")

    store.update_daily_stats(today, completed_pomodoro=True, focus_seconds=1500)
    stats1 = store.get_today_stats()
    assert stats1["completed_pomodoros"] == 1
    assert stats1["total_focus_seconds"] == 1500

    store.update_daily_stats(today, completed_pomodoro=True, focus_seconds=1500)
    stats2 = store.get_today_stats()
    assert stats2["completed_pomodoros"] == 2
    assert stats2["total_focus_seconds"] == 3000


def test_get_history(db):
    """获取最近 N 天历史"""
    store.update_daily_stats("2026-05-07", completed_pomodoro=True, focus_seconds=1500)
    store.update_daily_stats("2026-05-08", completed_pomodoro=True, focus_seconds=1500)
    store.update_daily_stats("2026-05-09", completed_pomodoro=True, focus_seconds=1500)

    hist = store.get_history(30)
    dates = [r["date"] for r in hist]
    assert "2026-05-09" in dates
    assert len(hist) >= 3


def test_setting_rw(db):
    """设置读写正确"""
    store.set_setting("test_str", "hello")
    store.set_setting("test_int", "42")

    assert store.get_setting("test_str") == "hello"
    assert store.get_setting("test_int") == "42"
    assert store.get_setting("non_existent", "default") == "default"


def test_get_all_settings(db):
    """获取全部设置"""
    all_set = store.get_all_settings()
    assert "focus_duration" in all_set
    assert len(all_set) >= 5  # 默认有至少 5 项设置


def test_export_csv(db):
    """导出 CSV 文件可正常读取"""
    store.create_session("csv-1", "focus", 1500, "2026-05-09T10:00:00")
    store.create_session("csv-2", "short_break", 300, "2026-05-09T10:25:00")
    store.update_session("csv-1", status="completed", actual_duration=1500)

    csv_path = os.path.join(tempfile.gettempdir(), "test_export.csv")
    ok = store.export_csv(csv_path, "2026-05-01", "2026-05-09")
    assert ok

    with open(csv_path, encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        rows = list(reader)
    assert len(rows) >= 2  # header + 至少 1 行
    assert rows[0][0] == "开始时间"  # 中文表头

    os.remove(csv_path)


def test_backup_db(db):
    """数据库备份"""
    backup_dir = tempfile.gettempdir()
    backup_path = store.backup_db(backup_dir)
    assert backup_path is not None
    assert os.path.exists(backup_path)
    os.remove(backup_path)
