"""
Pomodoro Timer - 桌面番茄钟
一个基于 Python tkinter 的番茄钟桌面应用。
使用番茄工作法：25 分钟专注工作，5 分钟短休息，15 分钟长休息。
"""

import tkinter as tk
from tkinter import messagebox
import time
import threading
import json
import os
from datetime import datetime
import platform

# ==================== 配置常量 ====================

WORK_MINUTES = 25          # 专注时长（分钟）
SHORT_BREAK_MINUTES = 5    # 短休息时长（分钟）
LONG_BREAK_MINUTES = 15    # 长休息时长（分钟）
POMODOROS_BEFORE_LONG_BREAK = 4  # 每完成几个番茄后进入长休息

# 暖色主题配色
# 参考图主色调 RGB(240, 208, 176) ≈ #f5e0c8
COLORS = {
    "bg": "#f5e0c8",         # 窗口背景色 - 暖杏色
    "fg": "#5a3e2b",         # 主要文字颜色 - 深棕色
    "primary": "#d4684a",    # 主色调 - 陶土红（专注模式）
    "surface": "#e8ccae",    # 控件背景 - 浅杏色
    "surface_alt": "#d4b89a", # 控件高亮背景 - 深杏色
    "subtext": "#8b7355",    # 辅助文字颜色 - 暖灰色
    "red": "#d4684a",        # 红色 - 专注模式
    "green": "#7a9e6b",      # 绿色 - 短休息模式
    "blue": "#7a9eb3",       # 蓝色 - 长休息模式
    "amber": "#c49050",      # 琥珀色 - 暂停/重置状态
    "white": "#faf0e4",      # 浅色文字（按钮文字）
}


# ==================== 主应用类 ====================

class PomodoroTimer:
    """番茄钟主程序"""

    def __init__(self):
        """初始化：创建窗口、设置变量、加载数据、构建界面"""
        # -------- 创建主窗口 --------
        self.root = tk.Tk()
        self.root.title("🍅 番茄钟")
        self.root.geometry("420x520")  # 固定窗口大小

        # 将窗口居中显示在屏幕中央
        x = self.root.winfo_screenwidth() // 2 - 210
        y = self.root.winfo_screenheight() // 2 - 260
        self.root.geometry(f"+{x}+{y}")

        self.root.configure(bg=COLORS["bg"])       # 设置背景色
        self.root.resizable(False, False)           # 禁止调整窗口大小

        # -------- 状态变量 --------
        self.state = "idle"   # 计时器状态：idle(空闲) / running(运行中) / paused(已暂停)
        self.mode = "work"    # 当前模式：work(专注) / short_break(短休) / long_break(长休)
        self.completed_pomodoros = 0   # 今日完成的番茄数量
        self.time_left = WORK_MINUTES * 60   # 剩余秒数（初始为 25 分钟）
        self.total_time = WORK_MINUTES * 60  # 当前模式总秒数（用于计算进度百分比）
        self.timer_running = False   # 计时器是否正在运行

        # -------- 统计数据持久化 --------
        self.stats_file = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            ".pomodoro_stats.json"
        )
        self.load_stats()  # 读取今日已完成番茄数

        # 窗口关闭按钮事件绑定
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        # 构建界面元素
        self.setup_ui()
        # 初始显示
        self.update_display()

    # ==================== UI 构建 ====================

    def setup_ui(self):
        """构建所有界面元素"""

        # === 顶部：模式切换按钮（专注 / 短休 / 长休） ===
        mode_frame = tk.Frame(self.root, bg=COLORS["bg"])
        mode_frame.pack(pady=(20, 0))  # 顶部留白 20px

        self.mode_btns = {}  # 存储三个模式按钮的引用
        for key, text, color in [
            ("work", "专注", COLORS["red"]),
            ("short_break", "短休", COLORS["green"]),
            ("long_break", "长休", COLORS["blue"]),
        ]:
            btn = tk.Button(
                mode_frame,
                text=text,
                font=("Segoe UI", 12),
                fg=COLORS["subtext"],         # 未选中时灰色文字
                bg=COLORS["surface"],          # 浅杏色背景
                bd=0,                           # 无边框
                padx=16, pady=4,
                activebackground=COLORS["surface_alt"],
                activeforeground=color,
                cursor="hand2",
                command=lambda k=key: self.switch_mode(k),  # 点击切换模式
            )
            btn.pack(side="left", padx=4)  # 水平排列，间距 4px
            self.mode_btns[key] = btn

        # === 今日统计 ===
        self.stats_label = tk.Label(
            self.root,
            text=f"今日完成  {self.today_completed} 个番茄",
            font=("Segoe UI", 11),
            fg=COLORS["subtext"],
            bg=COLORS["bg"],
        )
        self.stats_label.pack(pady=(6, 0))

        # === 进度环 + 时间显示 (使用 Canvas 绘制) ===
        canvas_size = 260  # 画布宽高
        self.canvas = tk.Canvas(
            self.root,
            width=canvas_size,
            height=canvas_size,
            bg=COLORS["bg"],
            highlightthickness=0,  # 去掉 Canvas 默认边框
        )
        self.canvas.pack(pady=(15, 0))

        cx, cy = canvas_size // 2, canvas_size // 2  # 画布中心坐标
        outer_r = 110  # 外圈半径
        inner_r = 95   # 内圈半径

        # ---- 绘制外圈背景圆环 ----
        self.canvas.create_oval(
            cx - outer_r, cy - outer_r,
            cx + outer_r, cy + outer_r,
            outline=COLORS["surface"],
            width=8,
        )
        # ---- 绘制进度弧（会随计时更新角度） ----
        self.progress_arc = self.canvas.create_arc(
            cx - outer_r, cy - outer_r,
            cx + outer_r, cy + outer_r,
            start=90, extent=0,       # 从 90 度（12 点钟方向）开始，默认 0 度
            outline=COLORS["red"],
            width=8,
            style="arc",              # 圆弧样式（非扇形）
        )
        # ---- 绘制内圈装饰 ----
        self.canvas.create_oval(
            cx - inner_r, cy - inner_r,
            cx + inner_r, cy + inner_r,
            outline=COLORS["surface_alt"],
            width=1,
        )

        # ---- 在 Canvas 正中央绘制时间文字 ----
        # 使用 create_text 而非 Label，保证始终与画布中心对齐
        self.time_text = self.canvas.create_text(
            cx, cy - 8,                # 略微上移，为下方模式标签留空间
            text="25:00",
            font=("Segoe UI", 44, "bold"),
            fill=COLORS["fg"],
            anchor="center",
        )
        # ---- 在 Canvas 上绘制当前模式标签（专注/短休/长休） ----
        self.mode_text = self.canvas.create_text(
            cx, cy + 45,
            text="专注",
            font=("Segoe UI", 12),
            fill=COLORS["subtext"],
            anchor="center",
        )

        # === 控制按钮（开始 + 重置） ===
        btn_frame = tk.Frame(self.root, bg=COLORS["bg"])
        btn_frame.pack(pady=(10, 0))

        self.start_btn = self.make_btn(
            btn_frame, "开始", COLORS["green"], self.toggle_start,
        )
        self.start_btn.pack(side="left", padx=6)

        self.reset_btn = self.make_btn(
            btn_frame, "重置", COLORS["amber"], self.reset_timer,
        )
        self.reset_btn.pack(side="left", padx=6)

        # === 底部：番茄进度圆点 ===
        bottom_frame = tk.Frame(self.root, bg=COLORS["bg"])
        bottom_frame.pack(fill="x", padx=30, pady=(12, 20))

        self.dots_frame = tk.Frame(bottom_frame, bg=COLORS["bg"])
        self.dots_frame.pack(side="left")
        self.dot_widgets = []  # 存储 4 个圆点 Canvas 的引用
        for i in range(POMODOROS_BEFORE_LONG_BREAK):
            dot = tk.Canvas(
                self.dots_frame,
                width=12, height=12,
                bg=COLORS["bg"],
                highlightthickness=0,
            )
            dot.create_oval(2, 2, 10, 10, outline=COLORS["surface_alt"], width=2)
            dot.pack(side="left", padx=3)
            self.dot_widgets.append(dot)

        # 初始化：高亮"专注"模式按钮
        self.highlight_mode("work")

    def make_btn(self, parent, text, color, command):
        """创建统一样式的按钮"""
        return tk.Button(
            parent,
            text=text,
            font=("Segoe UI", 12, "bold"),
            fg=color,
            bg=COLORS["surface"],
            bd=0,
            padx=20, pady=6,
            activebackground=COLORS["surface_alt"],
            activeforeground=color,
            cursor="hand2",
            command=command,
        )

    # ==================== 模式切换 ====================

    def highlight_mode(self, mode):
        """高亮当前选中的模式按钮，取消其他按钮的高亮"""
        colors = {
            "work": COLORS["red"],
            "short_break": COLORS["green"],
            "long_break": COLORS["blue"],
        }
        for key, btn in self.mode_btns.items():
            if key == mode:
                # 选中的按钮：用对应颜色文字 + 深色背景
                btn.config(fg=colors[key], bg=COLORS["surface_alt"])
            else:
                # 未选中的按钮：灰色文字 + 浅色背景
                btn.config(fg=COLORS["subtext"], bg=COLORS["surface"])

    def switch_mode(self, mode):
        """用户点击模式按钮时调用，切换到指定模式"""
        if self.state == "running":
            # 如果计时器正在运行，先停止
            self.timer_running = False
            self.state = "idle"
        self.highlight_mode(mode)  # 更新按钮高亮状态
        self.set_mode(mode, reset=True)

    # ==================== 计时器控制 ====================

    def toggle_start(self):
        """开始/暂停切换按钮"""
        if self.state == "idle" or self.state == "paused":
            self.start_timer()
        elif self.state == "running":
            self.pause_timer()

    def start_timer(self):
        """开始计时"""
        self.state = "running"
        self.start_btn.config(text="暂停", fg=COLORS["amber"])
        self.timer_running = True
        # 启动 1 秒循环：每隔 1000ms 调用一次 tick()
        self.root.after(1000, self.tick)

    def pause_timer(self):
        """暂停计时"""
        self.state = "paused"
        self.start_btn.config(text="继续", fg=COLORS["blue"])
        self.timer_running = False

    def reset_timer(self):
        """重置计时器到当前模式的初始状态"""
        self.timer_running = False
        self.state = "idle"
        self.start_btn.config(text="开始", fg=COLORS["green"])
        self.set_mode(self.mode, reset=True)

    def set_mode(self, mode, reset=True):
        """设置当前模式（专注/短休/长休），可选项：是否重置时间"""
        self.mode = mode
        # 各模式对应的中文名称和颜色
        names = {"work": "专注", "short_break": "短休", "long_break": "长休"}
        colors = {"work": COLORS["red"], "short_break": COLORS["green"], "long_break": COLORS["blue"]}
        times = {
            "work": WORK_MINUTES * 60,
            "short_break": SHORT_BREAK_MINUTES * 60,
            "long_break": LONG_BREAK_MINUTES * 60,
        }

        # 更新进度环颜色和模式标签文字
        self.canvas.itemconfig(self.progress_arc, outline=colors[mode])
        self.canvas.itemconfig(self.mode_text, text=names[mode])

        if reset:
            # 重置时间到当前模式的完整时长
            self.total_time = times[mode]
            self.time_left = times[mode]
            self.state = "idle"
            self.timer_running = False
            self.start_btn.config(text="开始", fg=COLORS["green"])
            self.update_display()

    # ==================== 计时循环 ====================

    def tick(self):
        """每秒执行一次的计时逻辑"""
        if not self.timer_running:
            return  # 如果已暂停或停止，跳过本次 tick

        if self.time_left > 0:
            self.time_left -= 1          # 剩余秒数减 1
            self.update_display()         # 更新界面显示
            self.root.after(1000, self.tick)  # 再次调度 1 秒后的 tick
        else:
            # 倒计时结束
            self.timer_running = False
            self.time_finished()

    def update_display(self):
        """更新时间显示和进度环的角度"""
        # 将秒数转为 MM:SS 格式
        mins = self.time_left // 60
        secs = self.time_left % 60
        self.canvas.itemconfig(self.time_text, text=f"{mins:02d}:{secs:02d}")

        # 计算进度百分比并更新圆弧角度
        # progress 范围 0~1，extent 为负值表示顺时针绘制
        progress = 1 - (self.time_left / self.total_time) if self.total_time > 0 else 0
        extent = -360 * progress
        self.canvas.itemconfig(self.progress_arc, extent=extent)

    # ==================== 计时结束处理 ====================

    def time_finished(self):
        """倒计时结束时的回调：提示、统计、自动切换模式"""
        self.state = "idle"
        self.start_btn.config(text="开始", fg=COLORS["green"])

        # 窗口闪烁 + 声音提示
        self.flash_window()
        self.root.bell()
        def beep():
            for _ in range(3):
                print("\a", end="", flush=True)  # 控制台响铃
                time.sleep(0.3)
        threading.Thread(target=beep, daemon=True).start()

        if self.mode == "work":
            # 专注结束时：增加番茄计数，保存统计，更新圆点
            self.completed_pomodoros += 1
            self.today_completed += 1
            self.save_stats()
            self.update_dots()
            self.stats_label.config(text=f"今日完成  {self.today_completed} 个番茄")

            # 判断应该进入短休息还是长休息
            if self.completed_pomodoros % POMODOROS_BEFORE_LONG_BREAK == 0:
                next_mode = "long_break"
                msg = "已完成 4 个番茄，长休息一下吧！"
            else:
                next_mode = "short_break"
                msg = "专注结束，休息一下吧！"
        else:
            # 休息结束时：回到专注模式
            next_mode = "work"
            msg = "休息结束，开始新的专注！"

        # 弹出提示对话框
        self.show_notification(msg, next_mode)

    def flash_window(self):
        """通过窗口闪烁和抖动来吸引注意力"""
        if platform.system() == "Windows":
            try:
                import ctypes
                # 调用 Windows API 让任务栏按钮闪烁
                ctypes.windll.user32.FlashWindow(
                    ctypes.windll.user32.GetParent(self.root.winfo_id()), True
                )
            except Exception:
                pass

        # 窗口左右抖动 3 次
        def shake():
            orig_x = self.root.winfo_x()
            for i in range(6):
                offset = 5 if i % 2 == 0 else -5
                self.root.geometry(f"+{orig_x + offset}+{self.root.winfo_y()}")
                time.sleep(0.05)
            self.root.geometry(f"+{orig_x}+{self.root.winfo_y()}")
        threading.Thread(target=shake, daemon=True).start()

    def show_notification(self, message, next_mode):
        """显示计时结束的提示对话框"""
        dialog = tk.Toplevel(self.root)
        dialog.title("🍅 番茄钟")
        dialog.configure(bg=COLORS["bg"])

        # 对话框位置：在主窗口右下方偏移
        dialog.geometry(f"340x170+{self.root.winfo_x() + 40}+{self.root.winfo_y() + 100}")
        dialog.resizable(False, False)
        dialog.transient(self.root)  # 设置为父窗口的临时对话框
        dialog.grab_set()            # 模态：阻止操作父窗口
        dialog.focus_set()
        dialog.attributes("-topmost", True)  # 置顶

        # 标题
        tk.Label(
            dialog,
            text="⏰ 时间到！",
            font=("Segoe UI", 18, "bold"),
            fg=COLORS["red"],
            bg=COLORS["bg"],
        ).pack(pady=(20, 5))

        # 提示信息
        tk.Label(
            dialog,
            text=message,
            font=("Segoe UI", 12),
            fg=COLORS["fg"],
            bg=COLORS["bg"],
            wraplength=300,
        ).pack(pady=(0, 12))

        # 确认按钮
        def on_ok():
            dialog.destroy()
            self.switch_mode(next_mode)  # 关闭对话框后自动切换模式

        tk.Button(
            dialog,
            text="好的",
            font=("Segoe UI", 12, "bold"),
            fg=COLORS["white"],
            bg=COLORS["green"],
            bd=0,
            padx=28, pady=4,
            activebackground=COLORS["green"],
            cursor="hand2",
            command=on_ok,
        ).pack()

    # ==================== 番茄进度圆点 ====================

    def update_dots(self):
        """更新底部圆点：当前周期内完成几个番茄就亮几个"""
        # 取模运算：每 4 个番茄一个周期
        completed = self.completed_pomodoros % POMODOROS_BEFORE_LONG_BREAK

        for i in range(POMODOROS_BEFORE_LONG_BREAK):
            dot = self.dot_widgets[i]
            dot.delete("all")  # 清除原有绘制内容
            if i < completed:
                # 已完成的番茄：实心红色圆点
                dot.create_oval(2, 2, 10, 10,
                    fill=COLORS["red"], outline=COLORS["red"], width=2)
            else:
                # 未完成的番茄：空心灰色圆点
                dot.create_oval(2, 2, 10, 10,
                    outline=COLORS["surface_alt"], width=2)

    # ==================== 统计持久化 ====================

    def load_stats(self):
        """从 JSON 文件加载今日已完成番茄数"""
        self.today_completed = 0
        try:
            if os.path.exists(self.stats_file):
                with open(self.stats_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                # 只读取今天的数据（非今天的数据重置为 0）
                if data.get("date") == datetime.now().strftime("%Y-%m-%d"):
                    self.today_completed = data.get("count", 0)
        except Exception:
            pass  # 文件不存在或格式错误时静默处理

    def save_stats(self):
        """将今日已完成番茄数保存到 JSON 文件"""
        try:
            today = datetime.now().strftime("%Y-%m-%d")
            with open(self.stats_file, "w", encoding="utf-8") as f:
                json.dump({"date": today, "count": self.today_completed}, f)
        except Exception:
            pass

    # ==================== 窗口事件 ====================

    def on_close(self):
        """点击关闭按钮时确认退出"""
        if messagebox.askokcancel("退出", "确定要退出番茄钟吗？\n未完成的计时将丢失。"):
            self.timer_running = False
            self.root.destroy()

    def run(self):
        """启动应用程序的主事件循环"""
        self.root.mainloop()


# ==================== 程序入口 ====================

if __name__ == "__main__":
    app = PomodoroTimer()
    app.run()
