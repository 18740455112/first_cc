"""
UI 组件模块 - 设置对话框、统计面板、关于对话框
基于 tkinter 构建，复用 pomodoro.py 的配色体系
"""

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime


# ==================== 配色方案 ====================

COLORS = {
    "warm": {
        "bg": "#f5e0c8",
        "fg": "#5a3e2b",
        "primary": "#d4684a",
        "surface": "#e8ccae",
        "surface_alt": "#d4b89a",
        "subtext": "#8b7355",
        "white": "#faf0e4",
        "focus": "#d4684a",
        "short_break": "#7a9e6b",
        "long_break": "#7a9eb3",
    },
    "dark": {
        "bg": "#1a1a2e",
        "fg": "#e0e0e0",
        "primary": "#e94560",
        "surface": "#16213e",
        "surface_alt": "#0f3460",
        "subtext": "#a0a0a0",
        "white": "#e0e0e0",
        "focus": "#e94560",
        "short_break": "#4e9a6e",
        "long_break": "#4a8db7",
    },
}


def get_colors(theme: str = "warm") -> dict:
    """获取指定主题的配色字典

    Args:
        theme: 'warm' | 'dark'
    Returns:
        配色字典
    """
    return COLORS.get(theme, COLORS["warm"])


def _make_button(parent: tk.Widget, text: str, color: str, bg: str,
                 command, **kwargs) -> tk.Button:
    """创建统一样式按钮"""
    return tk.Button(
        parent,
        text=text,
        font=("Segoe UI", 11, "bold"),
        fg=color,
        bg=bg,
        bd=0,
        padx=20, pady=4,
        activebackground=bg,
        cursor="hand2",
        command=command,
        **kwargs,
    )


# ==================== 设置对话框 ====================

def show_settings_dialog(parent, current_settings: dict,
                         on_save_callback, theme: str = "warm"):
    """显示设置对话框

    Args:
        parent: 父窗口
        current_settings: 当前设置字典
        on_save_callback: 保存回调，接收 (settings_dict)
        theme: 主题名
    """
    c = get_colors(theme)
    dialog = tk.Toplevel(parent)
    dialog.title("⚙ 番茄钟设置")
    dialog.geometry("340x340")
    dialog.resizable(False, False)
    dialog.transient(parent)
    dialog.grab_set()
    dialog.configure(bg=c["bg"])

    frame = tk.Frame(dialog, bg=c["bg"], padx=20, pady=15)
    frame.pack(fill="both", expand=True)

    row = 0
    fields = [
        ("专注时长 (分钟):", "focus_duration", 1, 120),
        ("短休时长 (分钟):", "short_break_duration", 1, 60),
        ("长休时长 (分钟):", "long_break_duration", 1, 60),
        ("长休息前番茄数:", "pomodoros_before_long_break", 1, 10),
    ]

    vars_ = {}
    for label_text, key, _from, _to in fields:
        lbl = tk.Label(frame, text=label_text,
                       font=("Segoe UI", 10), fg=c["fg"], bg=c["bg"],
                       anchor="w")
        lbl.grid(row=row, column=0, sticky="w", pady=(6, 0))

        var = tk.StringVar(value=str(current_settings.get(key, "")))
        vars_[key] = var

        spin = tk.Spinbox(frame, from_=_from, to=_to, textvariable=var,
                          width=8, font=("Segoe UI", 10),
                          bg=c["surface"], fg=c["fg"],
                          buttonbackground=c["surface"])
        spin.grid(row=row, column=1, sticky="e", pady=(6, 0), padx=(10, 0))
        row += 1

    # 主题选择
    lbl_theme = tk.Label(frame, text="主题:", font=("Segoe UI", 10),
                         fg=c["fg"], bg=c["bg"], anchor="w")
    lbl_theme.grid(row=row, column=0, sticky="w", pady=(6, 0))

    theme_var = tk.StringVar(value="暖色" if theme == "warm" else "深色")
    theme_combo = ttk.Combobox(frame, textvariable=theme_var,
                                values=["暖色", "深色"], state="readonly",
                                width=10)
    theme_combo.grid(row=row, column=1, sticky="e", pady=(6, 0), padx=(10, 0))
    vars_["theme"] = theme_var
    row += 1

    # 按钮
    btn_frame = tk.Frame(frame, bg=c["bg"])
    btn_frame.grid(row=row, column=0, columnspan=2, pady=(20, 0))

    def on_save():
        settings = {}
        theme_map = {"暖色": "warm", "深色": "dark"}
        for key in ["focus_duration", "short_break_duration",
                     "long_break_duration", "pomodoros_before_long_break"]:
            settings[key] = vars_[key].get()
        settings["theme"] = theme_map.get(theme_var.get(), "warm")
        on_save_callback(settings)
        dialog.destroy()

    _make_button(btn_frame, "保存", c["white"], c["primary"],
                 on_save).pack(side="left", padx=5)
    _make_button(btn_frame, "取消", c["subtext"], c["surface"],
                 dialog.destroy).pack(side="left", padx=5)


# ==================== 统计对话框 ====================

def show_stats_dialog(parent, stats_provider, theme: str = "warm"):
    """显示专注统计对话框

    Args:
        parent: 父窗口
        stats_provider: 统计提供者对象，需提供方法:
            - get_today_stats() -> dict
            - get_history(days) -> list[dict]
            - export_csv(filepath, date_from, date_to) -> bool
        theme: 主题名
    """
    c = get_colors(theme)
    dialog = tk.Toplevel(parent)
    dialog.title("📊 专注统计")
    dialog.geometry("520x460")
    dialog.transient(parent)
    dialog.configure(bg=c["bg"])

    main_frame = tk.Frame(dialog, bg=c["bg"], padx=20, pady=15)
    main_frame.pack(fill="both", expand=True)

    # —— 今日统计 ——
    today = stats_provider.get_today_stats()
    today_frame = tk.LabelFrame(main_frame, text="今日统计",
                                font=("Segoe UI", 11, "bold"),
                                fg=c["fg"], bg=c["bg"],
                                foreground=c["primary"])
    today_frame.pack(fill="x", pady=(0, 10))

    tk.Label(today_frame,
             text=f"完成番茄: {today.get('completed_pomodoros', 0)} 个  |  "
                  f"总专注: {today.get('total_focus_seconds', 0) // 60} 分钟",
             font=("Segoe UI", 11), fg=c["fg"], bg=c["bg"]).pack(pady=8, padx=10)

    # —— 历史统计 ——
    history = stats_provider.get_history(7)
    hist_frame = tk.LabelFrame(main_frame, text="最近 7 天",
                               font=("Segoe UI", 11, "bold"),
                               fg=c["fg"], bg=c["bg"],
                               foreground=c["primary"])
    hist_frame.pack(fill="both", expand=True, pady=(0, 10))

    # 表头
    header = tk.Frame(hist_frame, bg=c["surface_alt"])
    header.pack(fill="x", padx=5, pady=(5, 0))
    for col, w in [("日期", 100), ("番茄数", 80), ("专注时长", 100), ("状态", 80)]:
        tk.Label(header, text=col, font=("Segoe UI", 9, "bold"),
                 fg=c["fg"], bg=c["surface_alt"], width=w // 10).pack(side="left", padx=4, pady=2)

    # 列表
    list_frame = tk.Frame(hist_frame, bg=c["bg"])
    list_frame.pack(fill="both", expand=True, padx=5, pady=(2, 5))

    if history:
        for entry in history:
            minutes = entry.get("total_focus_seconds", 0) // 60
            row_bg = c["bg"]
            row = tk.Frame(list_frame, bg=row_bg)
            row.pack(fill="x")
            tk.Label(row, text=entry.get("date", ""),
                     font=("Segoe UI", 9), fg=c["fg"], bg=row_bg,
                     width=12, anchor="w").pack(side="left", padx=4)
            tk.Label(row, text=str(entry.get("completed_pomodoros", 0)),
                     font=("Segoe UI", 9), fg=c["fg"], bg=row_bg,
                     width=8, anchor="center").pack(side="left")
            tk.Label(row, text=f"{minutes} 分钟",
                     font=("Segoe UI", 9), fg=c["fg"], bg=row_bg,
                     width=12, anchor="center").pack(side="left")
            status_text = "✅" if entry.get("completed_pomodoros", 0) > 0 else ""
            tk.Label(row, text=status_text,
                     font=("Segoe UI", 9), bg=row_bg,
                     width=8, anchor="center").pack(side="left")
    else:
        tk.Label(list_frame, text="暂无数据",
                 font=("Segoe UI", 10), fg=c["subtext"], bg=c["bg"]).pack(pady=20)

    # —— 导出按钮 ——
    def do_export():
        from tkinter import filedialog
        fp = filedialog.asksaveasfilename(
            parent=dialog,
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            title="导出专注数据",
        )
        if fp:
            ok = stats_provider.export_csv(fp, "", "")
            if ok:
                messagebox.showinfo("导出成功", f"数据已导出到:\n{fp}", parent=dialog)
            else:
                messagebox.showerror("导出失败", "导出过程中出现错误", parent=dialog)

    btn_bar = tk.Frame(main_frame, bg=c["bg"])
    btn_bar.pack(fill="x")

    _make_button(btn_bar, "📥 导出数据", c["white"], c["primary"],
                 do_export).pack(side="left", padx=5)
    _make_button(btn_bar, "关闭", c["subtext"], c["surface"],
                 dialog.destroy).pack(side="right", padx=5)


# ==================== 关于对话框 ====================

def show_about_dialog(parent, theme: str = "warm"):
    """显示关于对话框

    Args:
        parent: 父窗口
        theme: 主题名
    """
    c = get_colors(theme)
    dialog = tk.Toplevel(parent)
    dialog.title("关于番茄钟")
    dialog.geometry("320x200")
    dialog.resizable(False, False)
    dialog.transient(parent)
    dialog.grab_set()
    dialog.configure(bg=c["bg"])

    frame = tk.Frame(dialog, bg=c["bg"], padx=20, pady=20)
    frame.pack(fill="both", expand=True)

    tk.Label(frame, text="🍅 番茄钟",
             font=("Segoe UI", 18, "bold"),
             fg=c["primary"], bg=c["bg"]).pack(pady=(0, 5))

    tk.Label(frame, text="版本 2.0",
             font=("Segoe UI", 10),
             fg=c["subtext"], bg=c["bg"]).pack()

    tk.Label(frame, text="一个为分心大脑设计的桌面专注伴侣\n"
                         "温和 · 低压力 · 不评判",
             font=("Segoe UI", 10), fg=c["fg"], bg=c["bg"],
             justify="center").pack(pady=(10, 15))

    _make_button(frame, "确定", c["white"], c["primary"],
                 dialog.destroy).pack()
