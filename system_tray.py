"""
系统托盘模块 - 番茄钟系统托盘图标
使用 pystray + PIL 实现系统托盘功能
"""

import threading
import pystray
from PIL import Image, ImageDraw


# 托盘图标颜色配置
TRAY_COLORS = {
    "focus": (212, 104, 74),     # 陶土红
    "short_break": (122, 158, 107),  # 绿色
    "long_break": (122, 158, 179),   # 蓝色
    "idle": (180, 160, 140),     # 灰色
}


def _create_tray_image(mode: str = "idle") -> Image.Image:
    """创建 16x16 托盘图标

    Args:
        mode: 'focus' | 'short_break' | 'long_break' | 'idle'
    Returns:
        PIL Image 对象
    """
    color = TRAY_COLORS.get(mode, TRAY_COLORS["idle"])
    image = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse([2, 2, 14, 14], fill=color + (255,))
    draw.polygon([(8, 2), (5, 0), (11, 0)], fill=(80, 160, 70, 255))
    return image


class SystemTray:
    """系统托盘管理

    使用 pystray 在系统托盘中创建图标，
    支持右键菜单和提示文字更新。

    Usage:
        tray = SystemTray(callbacks={
            'show_window': lambda: root.deiconify(),
            'hide_window': lambda: root.withdraw(),
            'toggle_timer': toggle_func,
            'quit_app': quit_func,
        })
        tray.start()
        tray.update_text("还剩 18:32")
        tray.update_icon("focus")
    """

    def __init__(self, callbacks: dict):
        """初始化托盘

        Args:
            callbacks: {
                'show_window': callable,   # 显示主窗口
                'hide_window': callable,   # 隐藏主窗口
                'toggle_timer': callable,  # 开始/暂停切换
                'quit_app': callable       # 退出应用
            }
        """
        self.callbacks = callbacks
        self.icon: pystray.Icon | None = None
        self._thread: threading.Thread | None = None

    def _create_menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem("显示窗口", lambda: self.callbacks["show_window"]()),
            pystray.MenuItem("隐藏窗口", lambda: self.callbacks["hide_window"]()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("开始/暂停", lambda: self.callbacks["toggle_timer"]()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出", lambda: self.callbacks["quit_app"]()),
        )

    def start(self, mode: str = "idle"):
        """在后台线程启动托盘图标

        Args:
            mode: 初始图标模式
        """
        if self.icon is not None:
            return

        def _run():
            self.icon = pystray.Icon(
                "pomodoro_timer",
                _create_tray_image(mode),
                "番茄钟",
                self._create_menu(),
            )
            self.icon.run()

        self._thread = threading.Thread(target=_run, daemon=True)
        self._thread.start()

    def update_text(self, text: str):
        """更新托盘图标的提示文字

        Args:
            text: 提示文字，如 "还剩 18:32"
        """
        if self.icon:
            self.icon.title = text

    def update_icon(self, mode: str):
        """更新托盘图标样式

        Args:
            mode: 'focus' | 'short_break' | 'long_break' | 'idle'
        """
        if self.icon:
            self.icon.icon = _create_tray_image(mode)

    def stop(self):
        """停止托盘图标"""
        if self.icon:
            self.icon.stop()
            self.icon = None
