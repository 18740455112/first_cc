"""
计时引擎模块 - 基于 time.monotonic() 的高精度计时器
支持暂停/恢复、休眠检测、异常退出恢复
"""

import time
import uuid
from datetime import datetime
from typing import Any


class TimerEngine:
    """番茄钟计时引擎

    核心设计原则：
    - 使用 time.monotonic() 单调时钟，不受系统时间调整影响
    - 每次 tick 重新计算剩余时间，不依赖计数器递减
    - 暂停时记录偏移量，恢复时补偿

    Usage:
        engine = TimerEngine(storage)
        engine.start_session('focus', 25*60)
        while engine.get_remaining() > 0:
            time.sleep(0.1)
            state = engine.tick()
    """

    def __init__(self, storage):
        """初始化计时引擎

        Args:
            storage: storage 模块引用，用于持久化 session 数据
        """
        self.storage = storage
        self.session_id: str | None = None
        self.mode: str | None = None          # 'focus' | 'short_break' | 'long_break'
        self.duration: int = 0                # 计划时长（秒）
        self.session_start_time: float = 0    # time.monotonic() 开始时间
        self.paused_duration: float = 0       # 累计暂停时长（秒）
        self.paused_at: float = 0             # 本次暂停开始时间（monotonic）
        self.is_paused: bool = False
        self.is_running: bool = False
        self._pause_compensation: float = 0   # 暂停补偿偏移

    def start_session(self, mode: str, duration_seconds: int,
                      task_name: str = "") -> str | None:
        """开始一个新的专注/休息会话

        Args:
            mode: 'focus' | 'short_break' | 'long_break'
            duration_seconds: 计划时长（秒）
            task_name: 本轮任务描述（可选）

        Returns:
            session_id (UUID 字符串)，失败返回 None
        """
        self.session_id = str(uuid.uuid4())
        self.mode = mode
        self.duration = duration_seconds
        self.session_start_time = time.monotonic()
        self.paused_duration = 0
        self.paused_at = 0
        self.is_paused = False
        self.is_running = True
        self._pause_compensation = 0

        ok = self.storage.create_session(
            session_id=self.session_id,
            mode=mode,
            planned_duration=duration_seconds,
            start_time=datetime.now().isoformat(),
            task_name=task_name,
        )
        return self.session_id if ok else None

    def get_remaining(self) -> int:
        """获取当前会话剩余秒数（向上取整）

        Returns:
            剩余秒数（>= 0）
        """
        if not self.is_running:
            return 0
        elapsed = self._calc_elapsed()
        return max(0, int(self.duration - elapsed + 0.999))

    def get_elapsed(self) -> int:
        """获取当前会话已过去秒数

        Returns:
            已过去秒数
        """
        if not self.is_running:
            return 0
        return int(self._calc_elapsed())

    def get_progress(self) -> float:
        """获取当前进度（0.0 ~ 1.0）

        Returns:
            进度值
        """
        if not self.is_running or self.duration == 0:
            return 0.0
        elapsed = self._calc_elapsed()
        return min(elapsed / self.duration, 1.0)

    def _calc_elapsed(self) -> float:
        """计算实际经过时长（秒），包含暂停补偿"""
        if self.is_paused:
            return self.paused_at - self.session_start_time - self._pause_compensation
        return time.monotonic() - self.session_start_time - self._pause_compensation

    def pause(self):
        """暂停当前会话

        记录暂停时间点，用于恢复时补偿。
        """
        if not self.is_running or self.is_paused:
            return
        self.is_paused = True
        self.paused_at = time.monotonic()
        self.storage.update_session(
            self.session_id,
            status="paused",
        )

    def resume(self):
        """恢复已暂停的会话

        计算暂停持续时长，累加到补偿偏移中。
        """
        if not self.is_running or not self.is_paused:
            return
        pause_delta = time.monotonic() - self.paused_at
        self._pause_compensation += pause_delta
        self.paused_duration += pause_delta
        self.is_paused = False
        self.storage.update_session(
            self.session_id,
            status="running",
            pause_duration=int(self.paused_duration),
        )

    def abort(self):
        """中止当前会话（用户主动取消）

        标记为 interrupted，记录实际时长。
        """
        if not self.is_running:
            return
        elapsed = self._calc_elapsed()
        self.storage.update_session(
            self.session_id,
            status="interrupted",
            actual_duration=int(elapsed),
            end_time=datetime.now().isoformat(),
        )
        self.is_running = False

    def complete(self):
        """正常完成当前会话

        标记为 completed，更新 daily_stats。
        """
        if not self.is_running:
            return
        elapsed = self._calc_elapsed()
        now_iso = datetime.now().isoformat()
        self.storage.update_session(
            self.session_id,
            status="completed",
            actual_duration=int(elapsed),
            end_time=now_iso,
        )
        # 专注完成 → 更新每日统计
        if self.mode == "focus":
            self.storage.update_daily_stats(
                date=datetime.now().strftime("%Y-%m-%d"),
                completed_pomodoro=True,
                focus_seconds=int(elapsed),
            )
        self.is_running = False

    def tick(self) -> dict | None:
        """计时 tick 调用（每秒由主循环调用）

        核心逻辑：
        1. 计算剩余时间
        2. 检测休眠/长时间停顿（elapsed > duration + 5s 阈值）
        3. 如果超时 → 自动 complete
        4. 返回状态字典供 UI 刷新

        Returns:
            dict: {
                'remaining': int,   # 剩余秒数
                'elapsed': int,     # 已用秒数
                'progress': float,  # 进度 0~1
                'finished': bool,   # 是否刚完成
                'mode': str,        # 当前模式
            }
            paused 时返回 None
        """
        if not self.is_running:
            return None
        if self.is_paused:
            return None

        elapsed = self._calc_elapsed()

        # 检测系统休眠导致的时间跳跃
        # 如果 elapsed 超过 duration + 5 秒容差，视为跨休眠
        if elapsed > self.duration + 5:
            self.complete()
            return {
                'remaining': 0,
                'elapsed': int(elapsed),
                'progress': 1.0,
                'finished': True,
                'mode': self.mode,
            }

        remaining = max(0.0, self.duration - elapsed)

        if remaining <= 0.5:
            self.complete()
            return {
                'remaining': 0,
                'elapsed': int(elapsed),
                'progress': 1.0,
                'finished': True,
                'mode': self.mode,
            }

        return {
            'remaining': int(remaining + 0.999),  # 向上取整，避免显示 00:00 但计时还在跑
            'elapsed': int(elapsed),
            'progress': elapsed / self.duration,
            'finished': False,
            'mode': self.mode,
        }

    def check_unfinished(self) -> dict | None:
        """检查是否有未完成的会话（启动时调用）

        Returns:
            dict: {
                'session_id': str,
                'mode': str,
                'elapsed': int,          # 已过去秒数
                'remaining': int,        # 剩余秒数
                'planned_duration': int, # 计划总时长
            }
            如果没有未完成会话，返回 None
        """
        session = self.storage.get_running_session()
        if not session:
            return None

        start = datetime.fromisoformat(session["start_time"])
        elapsed_seconds = (datetime.now() - start).total_seconds()
        remaining = session["planned_duration"] - elapsed_seconds

        return {
            "session_id": session["id"],
            "mode": session["mode"],
            "elapsed": max(0, int(elapsed_seconds)),
            "remaining": max(0, int(remaining)),
            "planned_duration": session["planned_duration"],
        }

    def recover_session(self, session_id: str) -> bool:
        """恢复一个未完成的会话

        Args:
            session_id: 要恢复的会话 ID

        Returns:
            是否恢复成功
        """
        session = self.storage.get_session(session_id)
        if not session:
            return False

        self.session_id = session_id
        self.mode = session["mode"]
        self.duration = session["planned_duration"]
        self.is_paused = False
        self.is_running = True
        self._pause_compensation = 0

        # 根据实际经过时间反推 session_start_time
        start = datetime.fromisoformat(session["start_time"])
        real_elapsed = (datetime.now() - start).total_seconds()
        self.session_start_time = time.monotonic() - real_elapsed

        return True

    def get_state(self) -> dict:
        """获取计时器完整状态

        Returns:
            dict: {
                'is_running': bool,
                'is_paused': bool,
                'mode': str,
                'remaining': int,
                'elapsed': int,
                'progress': float,
            }
        """
        return {
            "is_running": self.is_running,
            "is_paused": self.is_paused,
            "mode": self.mode,
            "remaining": self.get_remaining(),
            "elapsed": self.get_elapsed(),
            "progress": self.get_progress(),
        }

    def reset(self):
        """重置引擎状态"""
        self.session_id = None
        self.mode = None
        self.duration = 0
        self.session_start_time = 0
        self.paused_duration = 0
        self.paused_at = 0
        self.is_paused = False
        self.is_running = False
        self._pause_compensation = 0
