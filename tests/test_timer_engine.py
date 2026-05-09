"""
TimerEngine 单元测试
"""

import pytest
import time
import os
import tempfile
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from timer_engine import TimerEngine
import storage as store


@pytest.fixture
def db():
    """创建临时内存数据库"""
    db_path = os.path.join(tempfile.gettempdir(), f"test_pomodoro_{int(time.time())}.db")
    store.init_db(db_path)
    yield store
    try:
        store.close_db()
        os.remove(db_path)
    except Exception:
        pass


def test_start_session(db):
    """正常开始一个 session"""
    engine = TimerEngine(store)
    sid = engine.start_session("focus", 1500)
    assert sid is not None
    assert len(sid) > 20  # UUID
    assert engine.is_running
    assert engine.mode == "focus"
    assert engine.duration == 1500


def test_get_remaining(db):
    """剩余时间计算正确"""
    engine = TimerEngine(store)
    engine.start_session("focus", 60)
    time.sleep(0.3)
    remaining = engine.get_remaining()
    assert 55 <= remaining <= 60  # 约 0.3s 过去了


def test_get_elapsed(db):
    """已用时间计算正确"""
    engine = TimerEngine(store)
    engine.start_session("focus", 60)
    time.sleep(0.3)
    elapsed = engine.get_elapsed()
    assert 0 <= elapsed <= 5  # 约 0.3s, int 截断后是 0


def test_pause_resume(db):
    """暂停/恢复后剩余时间正确"""
    engine = TimerEngine(store)
    engine.start_session("focus", 60)
    time.sleep(0.2)
    r1 = engine.get_remaining()

    engine.pause()
    time.sleep(0.5)
    engine.resume()
    time.sleep(0.2)

    r2 = engine.get_remaining()
    # 暂停的 0.5s 不应计入，总共过了约 0.4s
    assert abs(r2 - r1) <= 1


def test_multi_pause_resume(db):
    """多次暂停/恢复的累计补偿正确"""
    engine = TimerEngine(store)
    engine.start_session("focus", 60)

    for _ in range(3):
        time.sleep(0.1)
        engine.pause()
        time.sleep(0.2)
        engine.resume()

    remaining = engine.get_remaining()
    # 3 次暂停累计 0.6s 暂停，实际跑了约 0.3s
    assert 55 <= remaining <= 60


def test_abort(db):
    """中止后状态标记正确"""
    engine = TimerEngine(store)
    sid = engine.start_session("focus", 1500)
    time.sleep(0.1)
    engine.abort()
    assert not engine.is_running

    s = store.get_session(sid)
    assert s["status"] == "interrupted"


def test_complete(db):
    """完成后状态标记正确，统计更新"""
    engine = TimerEngine(store)
    sid = engine.start_session("focus", 60)
    time.sleep(0.3)
    engine.complete()
    assert not engine.is_running

    s = store.get_session(sid)
    assert s["status"] == "completed"
    assert s["actual_duration"] >= 0
    # 专注完成后每日统计应更新
    today_stats = store.get_today_stats()
    assert today_stats["completed_pomodoros"] >= 1


def test_tick_returns_correct_values(db):
    """tick 返回的剩余时间与 get_remaining 一致"""
    engine = TimerEngine(store)
    engine.start_session("focus", 60)
    time.sleep(0.1)

    result = engine.tick()
    assert result is not None
    assert result["remaining"] == engine.get_remaining()
    assert result["elapsed"] == engine.get_elapsed()
    assert 0 <= result["progress"] <= 1
    assert not result["finished"]


def test_tick_completes_overdue_session(db):
    """tick 在 session 超时时自动 complete"""
    engine = TimerEngine(store)
    engine.start_session("focus", 60)

    # 模拟时间已过去 61 秒
    engine.session_start_time = time.monotonic() - 61

    result = engine.tick()
    assert result is not None
    assert result["finished"]
    s = store.get_session(engine.session_id)
    assert s["status"] == "completed"


def test_sleep_detection(db):
    """休眠检测：时间跳跃 > duration + 5s → 自动 complete"""
    engine = TimerEngine(store)
    engine.start_session("focus", 60)

    # 模拟时间跳跃：直接修改 session_start_time
    engine.session_start_time = time.monotonic() - 70  # 70s 前

    result = engine.tick()
    assert result is not None
    assert result["finished"]
    # session 应该被自动 complete
    s = store.get_session(engine.session_id)
    assert s["status"] == "completed"


def test_check_unfinished(db):
    """启动时检测未完成 session"""
    engine = TimerEngine(store)
    engine.start_session("focus", 1500)
    time.sleep(0.1)

    unfinished = engine.check_unfinished()
    assert unfinished is not None
    assert unfinished["mode"] == "focus"
    assert unfinished["remaining"] > 0

    # 中止后不应再检测到
    engine.abort()
    unfinished2 = engine.check_unfinished()
    assert unfinished2 is None


def test_recover_session(db):
    """恢复 session 后剩余时间正确"""
    engine = TimerEngine(store)
    sid = engine.start_session("focus", 120)
    time.sleep(0.3)

    # 模拟崩溃后恢复
    engine2 = TimerEngine(store)
    ok = engine2.recover_session(sid)
    assert ok

    remaining = engine2.get_remaining()
    assert 110 <= remaining <= 120  # 约 0.3s 过去了
    assert engine2.is_running


def test_get_state(db):
    """get_state 返回完整状态"""
    engine = TimerEngine(store)
    engine.start_session("focus", 1500)

    state = engine.get_state()
    assert state["is_running"]
    assert state["mode"] == "focus"
    assert "remaining" in state
    assert "elapsed" in state
    assert "progress" in state

    engine.pause()
    state2 = engine.get_state()
    assert state2["is_paused"]


def test_reset(db):
    """reset 清理所有状态"""
    engine = TimerEngine(store)
    engine.start_session("focus", 1500)
    engine.reset()

    assert not engine.is_running
    assert engine.session_id is None
    assert engine.mode is None
