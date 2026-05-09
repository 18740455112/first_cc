"""
Pomodoro Timer - 桌面番茄钟 V2
模块化重构版本：基于 time.monotonic() 计时引擎 + SQLite 存储 + 系统托盘
"""

import tkinter as tk
from tkinter import messagebox
import os
import platform
import time
import threading
from datetime import datetime

# 项目模块
from timer_engine import TimerEngine
import storage as store
from ui_components import (
    show_settings_dialog, show_stats_dialog, show_about_dialog,
    get_colors, COLORS,
)

# 托盘（pystray 可能不存在）
try:
    from system_tray import SystemTray
    HAS_TRAY = True
except ImportError:
    HAS_TRAY = False


# ==================== 路径 ====================

def get_app_data_dir() -> str:
    """获取应用数据目录（跨平台）"""
    system = platform.system()
    if system == "Windows":
        base = os.environ.get("APPDATA", os.path.expanduser("~"))
    elif system == "Darwin":
        base = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    else:
        base = os.path.join(os.path.expanduser("~"), ".local", "share")
    path = os.path.join(base, "PomodoroTimer")
    os.makedirs(path, exist_ok=True)
    return path


# ==================== 工作区配置 ====================

# 这些值运行时从数据库加载
WORK_MINUTES = 25
SHORT_BREAK_MINUTES = 5
LONG_BREAK_MINUTES = 15
POMODOROS_BEFORE_LONG_BREAK = 4


# ==================== 主应用 ====================

class PomodoroTimer:
    """番茄钟主程序"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("🍅 番茄钟")
        self.root.geometry("420x540")
        x = self.root.winfo_screenwidth() // 2 - 210
        y = self.root.winfo_screenheight() // 2 - 270
        self.root.geometry(f"+{x}+{y}")
        self.root.resizable(False, False)

        # 应用数据目录
        self.app_data_dir = get_app_data_dir()

        # 初始化数据库
        db_path = os.path.join(self.app_data_dir, "pomodoro.db")
        store.init_db(db_path)
        self.load_settings()

        # 当前主题
        self.current_theme = store.get_setting("theme", "warm")
        self.apply_theme()

        # 初始化计时引擎
        self.engine = TimerEngine(store)

        # 状态变量
        self.state = "idle"  # idle / running / paused
        self.mode = "work"   # work / short_break / long_break
        self.completed_pomodoros = 0
        self.today_completed = 0
        self._tick_after_id = None

        # 加载今日统计
        self.load_today_stats()

        # 构建界面
        self.setup_ui()

        # 设置窗口关闭事件
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        # 初始化系统托盘
        self.setup_tray()

        # 检查未完成 session
        self.root.after(500, self.check_unfinished)

        # 初始显示
        self.update_display()
        self.root.configure(bg=self.c["bg"])

    # ==================== 主题 ====================

    def apply_theme(self):
        """应用当前主题"""
        self.c = get_colors(self.current_theme)

    def load_settings(self):
        """从数据库加载设置"""
        global WORK_MINUTES, SHORT_BREAK_MINUTES, LONG_BREAK_MINUTES
        global POMODOROS_BEFORE_LONG_BREAK
        try:
            WORK_MINUTES = int(store.get_setting("focus_duration", "25"))
            SHORT_BREAK_MINUTES = int(store.get_setting("short_break_duration", "5"))
            LONG_BREAK_MINUTES = int(store.get_setting("long_break_duration", "15"))
            POMODOROS_BEFORE_LONG_BREAK = int(
                store.get_setting("pomodoros_before_long_break", "4")
            )
        except Exception:
            pass

    def load_today_stats(self):
        """加载今日统计数据"""
        today = store.get_today_stats()
        self.today_completed = today.get("completed_pomodoros", 0)
        self.completed_pomodoros = self.today_completed

    def get_timer_seconds(self) -> int:
        """获取当前模式对应的时长（秒）"""
        if self.mode == "work":
            return WORK_MINUTES * 60
        elif self.mode == "short_break":
            return SHORT_BREAK_MINUTES * 60
        else:
            return LONG_BREAK_MINUTES * 60

    # ==================== UI ====================

    def setup_ui(self):
        """构建所有界面元素"""
        self.root.configure(bg=self.c["bg"])

        # 菜单栏
        menubar = tk.Menu(self.root, bg=self.c["surface"], fg=self.c["fg"])
        self.root.config(menu=menubar)

        file_menu = tk.Menu(menubar, tearoff=0, bg=self.c["surface"], fg=self.c["fg"])
        file_menu.add_command(label="⚙ 设置", command=self.show_settings)
        file_menu.add_command(label="📊 统计", command=self.show_stats)
        file_menu.add_separator()
        file_menu.add_command(label="ℹ 关于", command=self.show_about)
        file_menu.add_separator()
        file_menu.add_command(label="退出", command=self.quit_app)
        menubar.add_cascade(label="菜单", menu=file_menu)

        # 模式切换按钮
        mode_frame = tk.Frame(self.root, bg=self.c["bg"])
        mode_frame.pack(pady=(15, 0))

        self.mode_btns = {}
        for key, text, color_key in [
            ("work", "专注", "focus"),
            ("short_break", "短休", "short_break"),
            ("long_break", "长休", "long_break"),
        ]:
            btn = tk.Button(
                mode_frame,
                text=text,
                font=("Segoe UI", 12),
                fg=self.c["subtext"],
                bg=self.c["surface"],
                bd=0, padx=16, pady=4,
                activebackground=self.c["surface_alt"],
                activeforeground=self.c[color_key],
                cursor="hand2",
                command=lambda k=key: self.switch_mode(k),
            )
            btn.pack(side="left", padx=4)
            self.mode_btns[key] = btn

        # 今日统计
        self.stats_label = tk.Label(
            self.root,
            text=f"今日完成  {self.today_completed} 个番茄",
            font=("Segoe UI", 11),
            fg=self.c["subtext"], bg=self.c["bg"],
        )
        self.stats_label.pack(pady=(6, 0))

        # Canvas 进度环
        canvas_size = 260
        self.canvas = tk.Canvas(
            self.root,
            width=canvas_size, height=canvas_size,
            bg=self.c["bg"],
            highlightthickness=0,
        )
        self.canvas.pack(pady=(15, 0))

        cx, cy = canvas_size // 2, canvas_size // 2
        outer_r = 110
        inner_r = 95

        self.canvas.create_oval(
            cx - outer_r, cy - outer_r,
            cx + outer_r, cy + outer_r,
            outline=self.c["surface"], width=8,
        )
        self.progress_arc = self.canvas.create_arc(
            cx - outer_r, cy - outer_r,
            cx + outer_r, cy + outer_r,
            start=90, extent=0,
            outline=self.c["focus"], width=8, style="arc",
        )
        self.canvas.create_oval(
            cx - inner_r, cy - inner_r,
            cx + inner_r, cy + inner_r,
            outline=self.c["surface_alt"], width=1,
        )
        self.time_text = self.canvas.create_text(
            cx, cy - 8,
            text="25:00",
            font=("Segoe UI", 44, "bold"),
            fill=self.c["fg"], anchor="center",
        )
        self.mode_text_label = self.canvas.create_text(
            cx, cy + 45,
            text="专注",
            font=("Segoe UI", 12),
            fill=self.c["subtext"], anchor="center",
        )

        # 进度环默认隐藏（避免 Windows tkinter 渲染 bug）
        self.canvas.itemconfig(self.progress_arc, state="hidden")

        # 控制按钮
        btn_frame = tk.Frame(self.root, bg=self.c["bg"])
        btn_frame.pack(pady=(10, 0))

        self.start_btn = self._make_btn(
            btn_frame, "开始", self.c["short_break"], self.toggle_start,
        )
        self.start_btn.pack(side="left", padx=6)

        self.reset_btn = self._make_btn(
            btn_frame, "重置", self.c["long_break"] if "long_break" in self.c else "#7a9eb3",
            self.reset_timer,
        )
        self.reset_btn.pack(side="left", padx=6)

        # 进度圆点
        bottom_frame = tk.Frame(self.root, bg=self.c["bg"])
        bottom_frame.pack(fill="x", padx=30, pady=(12, 20))

        self.dots_frame = tk.Frame(bottom_frame, bg=self.c["bg"])
        self.dots_frame.pack(side="left")
        self.dot_widgets = []
        for i in range(4):
            dot = tk.Canvas(
                self.dots_frame,
                width=12, height=12,
                bg=self.c["bg"], highlightthickness=0,
            )
            dot.create_oval(2, 2, 10, 10,
                            outline=self.c["surface_alt"], width=2)
            dot.pack(side="left", padx=3)
            self.dot_widgets.append(dot)

        self.highlight_mode("work")

    def _make_btn(self, parent, text, color, command):
        return tk.Button(
            parent,
            text=text,
            font=("Segoe UI", 12, "bold"),
            fg=color, bg=self.c["surface"],
            bd=0, padx=20, pady=6,
            activebackground=self.c["surface_alt"],
            activeforeground=color,
            cursor="hand2", command=command,
        )

    # ==================== 托盘 ====================

    def setup_tray(self):
        """初始化系统托盘"""
        self.tray = None
        if not HAS_TRAY:
            return

        self.tray = SystemTray(callbacks={
            "show_window": self.show_window,
            "hide_window": self.hide_window,
            "toggle_timer": self.toggle_start,
            "quit_app": self.quit_app,
        })

    def show_window(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def hide_window(self):
        self.root.withdraw()

    # ==================== 模式切换 ====================

    def highlight_mode(self, mode):
        colors = {
            "work": self.c["focus"],
            "short_break": self.c["short_break"],
            "long_break": self.c["long_break"],
        }
        for key, btn in self.mode_btns.items():
            if key == mode:
                btn.config(fg=colors[key], bg=self.c["surface_alt"])
            else:
                btn.config(fg=self.c["subtext"], bg=self.c["surface"])

    def switch_mode(self, mode):
        if self.state == "running":
            self.stop_tick()
            self.state = "idle"
        if self.state == "paused":
            self.stop_tick()
            self.state = "idle"
        # 切换模式时隐藏进度环，避免旧弧线闪烁
        self.canvas.itemconfig(self.progress_arc, state="hidden")
        self.highlight_mode(mode)
        self.set_mode(mode, reset=True)

    def set_mode(self, mode, reset=True):
        self.mode = mode
        names = {"work": "专注", "short_break": "短休", "long_break": "长休"}
        color_map = {
            "work": self.c["focus"],
            "short_break": self.c["short_break"],
            "long_break": self.c["long_break"],
        }

        self.canvas.itemconfig(self.progress_arc, outline=color_map[mode])
        self.canvas.itemconfig(self.mode_text_label, text=names[mode])

        if reset:
            self.engine.reset()
            self.state = "idle"
            self.start_btn.config(text="开始", fg=self.c["short_break"])
            self.update_display_static()
            self.update_arc(0)

    def update_display_static(self):
        """显示当前模式的总时长"""
        total_sec = self.get_timer_seconds()
        mins = total_sec // 60
        secs = total_sec % 60
        self.canvas.itemconfig(self.time_text, text=f"{mins:02d}:{secs:02d}")

    # ==================== 计时控制 ====================

    def toggle_start(self):
        if self.state == "idle" or self.state == "paused":
            self.start_timer()
        elif self.state == "running":
            self.pause_timer()

    def start_timer(self):
        if self.state == "idle":
            self.engine.start_session(
                mode=self.mode,
                duration_seconds=self.get_timer_seconds(),
            )
        elif self.state == "paused":
            self.engine.resume()

        # 原子操作：同时设置 extent=0 和 state="normal"，避免中间帧闪烁
        self.canvas.itemconfig(self.progress_arc, extent=0, state="normal")

        self.state = "running"
        self.start_btn.config(text="暂停", fg=self.c["long_break"]
                              if "long_break" in self.c else "#7a9eb3")
        self._start_tick()

    def pause_timer(self):
        if self.state != "running":
            return
        self.engine.pause()
        self.state = "paused"
        self.start_btn.config(text="继续", fg=self.c["focus"])
        self.stop_tick()

    def reset_timer(self):
        self.engine.reset()
        self.stop_tick()
        self.state = "idle"
        self.start_btn.config(text="开始", fg=self.c["short_break"])
        self.canvas.itemconfig(self.progress_arc, state="hidden")
        self.set_mode(self.mode, reset=True)

    # ==================== Tick 循环 ====================

    def _start_tick(self):
        """启动 tick 循环（延迟到下一事件循环，确保 UI 先刷新）"""
        self._tick_after_id = self.root.after(0, self._tick)

    def _tick(self):
        """每秒执行 5 次（200ms 间隔），检查计时器状态"""
        if self.state != "running":
            return

        result = self.engine.tick()
        if result is None:
            return

        if result["finished"]:
            self.time_finished(result)
            return

        # 更新显示
        remaining = result["remaining"]
        mins = remaining // 60
        secs = remaining % 60
        self.canvas.itemconfig(
            self.time_text,
            text=f"{mins:02d}:{secs:02d}",
        )
        self.update_arc(result["progress"])

        # 更新托盘
        if self.tray:
            self.tray.update_text(f"还剩 {mins:02d}:{secs:02d}")

        self._tick_after_id = self.root.after(200, self._tick)

    def stop_tick(self):
        """停止 tick 循环"""
        if self._tick_after_id:
            try:
                self.root.after_cancel(self._tick_after_id)
            except Exception:
                pass
            self._tick_after_id = None

    def update_arc(self, progress: float):
        extent = -360 * min(progress, 1.0)
        self.canvas.itemconfig(self.progress_arc, extent=extent)

    def update_display(self):
        """初始显示（首次运行时）"""
        self.update_display_static()

    # ==================== 计时结束 ====================

    def time_finished(self, result):
        self.state = "idle"
        self.start_btn.config(text="开始", fg=self.c["short_break"])

        # 震动 + 响铃
        self.flash_window()
        self._beep()

        if self.mode == "work":
            self.completed_pomodoros += 1
            self.today_completed += 1
            self.stats_label.config(
                text=f"今日完成  {self.today_completed} 个番茄"
            )
            self.update_dots()

            if self.completed_pomodoros % 4 == 0:
                next_mode = "long_break"
                msg = "已完成 4 个番茄，长休息一下吧！"
            else:
                next_mode = "short_break"
                msg = "专注结束，休息一下吧！"
        else:
            next_mode = "work"
            msg = "休息结束，开始新的专注！"

        self.show_notification(msg, next_mode)

    def _beep(self):
        def _run():
            for _ in range(3):
                print("\a", end="", flush=True)
                time.sleep(0.3)
        threading.Thread(target=_run, daemon=True).start()

    def flash_window(self):
        if platform.system() == "Windows":
            try:
                import ctypes
                ctypes.windll.user32.FlashWindow(
                    ctypes.windll.user32.GetParent(self.root.winfo_id()), True
                )
            except Exception:
                pass

        def shake():
            orig_x = self.root.winfo_x()
            for i in range(6):
                offset = 5 if i % 2 == 0 else -5
                self.root.geometry(f"+{orig_x + offset}+{self.root.winfo_y()}")
                time.sleep(0.05)
            self.root.geometry(f"+{orig_x}+{self.root.winfo_y()}")
        threading.Thread(target=shake, daemon=True).start()

    def show_notification(self, message, next_mode):
        dialog = tk.Toplevel(self.root)
        dialog.title("🍅 番茄钟")
        dialog.configure(bg=self.c["bg"])
        dialog.geometry(f"340x170+{self.root.winfo_x() + 40}+{self.root.winfo_y() + 100}")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.focus_set()
        dialog.attributes("-topmost", True)

        tk.Label(
            dialog,
            text="⏰ 时间到！",
            font=("Segoe UI", 18, "bold"),
            fg=self.c["focus"], bg=self.c["bg"],
        ).pack(pady=(20, 5))

        tk.Label(
            dialog,
            text=message,
            font=("Segoe UI", 12),
            fg=self.c["fg"], bg=self.c["bg"],
            wraplength=300,
        ).pack(pady=(0, 12))

        def on_ok():
            dialog.destroy()
            # 关闭通知窗口后自动切换模式
            self.switch_mode(next_mode)

        tk.Button(
            dialog,
            text="好的",
            font=("Segoe UI", 12, "bold"),
            fg=self.c["white"] if "white" in self.c else "#faf0e4",
            bg=self.c["short_break"],
            bd=0, padx=28, pady=4,
            cursor="hand2",
            command=on_ok,
        ).pack()

    # ==================== 进度圆点 ====================

    def update_dots(self):
        completed = self.completed_pomodoros % 4
        for i, dot in enumerate(self.dot_widgets):
            dot.delete("all")
            if i < completed:
                dot.create_oval(2, 2, 10, 10,
                                fill=self.c["focus"], outline=self.c["focus"], width=2)
            else:
                dot.create_oval(2, 2, 10, 10,
                                outline=self.c["surface_alt"], width=2)

    # ==================== 对话框 ====================

    def show_settings(self):
        current = store.get_all_settings()

        def on_save(settings):
            for key, value in settings.items():
                store.set_setting(key, value)
            # 触发设置更新
            self.load_settings()
            new_theme = settings.get("theme", self.current_theme)
            if new_theme != self.current_theme:
                self.current_theme = new_theme
                self.apply_theme()
                self.root.configure(bg=self.c["bg"])
                # 简化处理：提示重启
                messagebox.showinfo(
                    "主题已切换",
                    "主题已保存，重启应用后完全生效。",
                )
            if self.state == "idle":
                self.set_mode(self.mode, reset=True)
            messagebox.showinfo("设置已保存", "设置已保存成功！")

        show_settings_dialog(
            self.root, current, on_save, theme=self.current_theme,
        )

    def show_stats(self):
        show_stats_dialog(self.root, store, theme=self.current_theme)

    def show_about(self):
        show_about_dialog(self.root, theme=self.current_theme)

    # ==================== 异常恢复 ====================

    def check_unfinished(self):
        """检查是否有未完成的 session"""
        unfinished = self.engine.check_unfinished()
        if unfinished is None:
            return

        resp = messagebox.askyesnocancel(
            "发现未完成的番茄",
            f"检测到上次退出时有一个"
            f"{'专注' if unfinished['mode'] == 'focus' else '休息'}未完成\n"
            f"已过去 {unfinished['elapsed'] // 60} 分"
            f"{unfinished['elapsed'] % 60} 秒\n"
            f"是否恢复？",
        )
        if resp is True:
            # 恢复
            ok = self.engine.recover_session(unfinished["session_id"])
            if ok:
                self.mode = unfinished["mode"]
                self.highlight_mode(self.mode)
                # 显示进度环并设置正确的进度
                planned = unfinished["planned_duration"]
                remaining = unfinished["remaining"]
                progress = (planned - remaining) / planned if planned > 0 else 0
                self.canvas.itemconfig(
                    self.progress_arc,
                    extent=-360 * progress,
                    state="normal",
                )
                self.state = "running"
                self.start_btn.config(
                    text="暂停",
                    fg=self.c["long_break"] if "long_break" in self.c else "#7a9eb3",
                )
                self._start_tick()
        elif resp is False:
            # 放弃：标记为 interrupted
            store.update_session(unfinished["session_id"], status="interrupted")
        # None = 取消，什么都不做

    # ==================== 窗口事件 ====================

    def on_close(self):
        """关闭按钮：最小化到托盘或退出"""
        if self.tray:
            # 有托盘 → 最小化到托盘
            self.tray.start(mode=self.engine.mode or "idle")
            self.hide_window()
        else:
            # 无托盘 → 正常退出
            self.quit_app()

    def quit_app(self):
        """退出应用"""
        if self.state == "running" or self.state == "paused":
            if not messagebox.askokcancel(
                "确认退出",
                "计时进行中，确定要退出吗？\n未完成的计时将被中止。",
            ):
                return
            if self.state == "running":
                self.engine.abort()
            self.stop_tick()

        if self.tray:
            self.tray.stop()
        store.close_db()
        self.root.destroy()

    def run(self):
        """启动主事件循环"""
        try:
            self.root.mainloop()
        except KeyboardInterrupt:
            self.quit_app()


# ==================== 入口 ====================

if __name__ == "__main__":
    app = PomodoroTimer()
    app.run()
