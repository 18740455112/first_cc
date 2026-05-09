# PRD: 番茄钟桌面应用 V2 重构

> 版本: v2.0
> 目标: 从单文件 tkinter 应用重构为模块化架构，补齐 MVP 必备能力
> 定位: ADHD/神经多样性友好的桌面专注伴侣

---

## 一、本次重构范围

### P0（必须有 — 上线前提）

| # | 功能 | 说明 |
|---|------|------|
| 1 | 计时引擎重构 | 改用 `time.monotonic()` 时间戳计算，消除休眠/卡顿误差 |
| 2 | SQLite 存储 | 替换 JSON，建 sessions/daily_stats/settings 表 |
| 3 | 系统托盘 | 最小化到托盘，右键菜单（显示/隐藏/退出），托盘显示剩余时间 |
| 4 | 自定义时长 | 用户可修改专注/短休/长休时长 |
| 5 | 设置持久化 | 所有设置保存到 SQLite，重启不丢失 |
| 6 | 异常退出恢复 | 启动时检测未完成 session，提示恢复或标记中断 |
| 7 | 今日统计 | 主界面显示今日完成番茄数+总专注时长 |
| 8 | 历史统计 | 简单周/月统计视图 |

### P1（最好有 — 上线后 1 个月迭代）

| # | 功能 | 说明 |
|---|------|------|
| 9 | 数据导出 CSV | 按日期范围导出专注记录 |
| 10 | 深色模式 | 至少 1 个深色主题 |
| 11 | 任务绑定 | 启动番茄时输入任务名，记录到 session |

### P2（本次不做）

白噪音、成就系统、悬浮窗、自动更新、多设备同步、AI 相关、社交/排行榜

---

## 二、模块架构

```
pomodoro.py          →  主入口 + App 类（glue 层）
├── timer_engine.py  →  计时核心（时间戳计算）
├── storage.py       →  数据层（SQLite）
├── ui_components.py →  设置面板 + 统计面板
└── system_tray.py   →  托盘 + 全局快捷键
```

各模块依赖关系：
- `pomodoro.py` 依赖其余四个模块
- `timer_engine.py` 依赖 `storage.py`
- `ui_components.py` 独立，被 `pomodoro.py` 调用
- `system_tray.py` 独立，被 `pomodoro.py` 调用
- `storage.py` 被 `timer_engine.py` 和 `pomodoro.py` 依赖

---

## 三、接口定义

### timer_engine.py

```python
def start_session(mode: str, duration_seconds: int) -> str
    """开始一个番茄/休息 session
    Args:
        mode: 'focus' | 'short_break' | 'long_break'
        duration_seconds: 计划时长（秒）
    Returns:
        session_id: UUID 字符串
    行为:
        - 记录 session_start_time = time.monotonic()
        - 在 storage 创建 session 记录 (status='running')
    """

def get_remaining_seconds() -> int
    """获取当前 session 剩余秒数
    计算方式: max(0, duration - (monotonic() - session_start_time))
    Returns:
        剩余秒数
    """

def get_elapsed_seconds() -> int
    """获取当前 session 已过去秒数
    Returns:
        已过去秒数
    """

def pause_session()
    """暂停当前 session
    行为:
        - 记录 pause_time = time.monotonic()
        - storage: session.status = 'paused'
        - 保存已累积的聚焦时间
    """

def resume_session()
    """恢复已暂停的 session
    行为:
        - 调整 session_start_time 补偿暂停期间
        - storage: session.status = 'running'
    """

def abort_session()
    """主动中止当前 session
    行为:
        - storage: session.status = 'interrupted'
        - 清理内部状态
    """

def complete_session()
    """正常完成当前 session
    行为:
        - storage: session.status = 'completed'
        - 更新 daily_stats
    """

def on_system_resume():
    """系统从休眠唤醒时调用
    行为:
        - 检查 session_start_time 和当前时间差
        - 如果超过 duration + 容忍阈值(5秒)，自动 complete
        - 如果在范围内，继续计时
    """

def check_unfinished_session() -> dict | None
    """启动时检测是否有未完成的 session
    Returns:
        {'session_id': str, 'mode': str, 'elapsed': int, 'remaining': int} | None
    """

def get_state() -> dict
    """获取计时器完整状态（用于 UI 刷新）
    Returns:
        {'mode': str, 'state': str, 'remaining': int, 'elapsed': int, 'progress': float}
    """
```

### storage.py

```python
def init_db(db_path: str):
    """初始化/迁移数据库
    行为:
        - 创建 sessions/daily_stats/settings/schema_version 表
        - 执行 schema 迁移
    """

# --- sessions CRUD ---

def create_session(
    session_id: str,
    mode: str,
    planned_duration: int,
    start_time: str,
    task_name: str = "",
    tags: str = ""
) -> bool:
    """创建 session 记录"""

def update_session(session_id: str, **kwargs):
    """更新 session 记录（status, actual_duration, end_time 等）"""

def get_session(session_id: str) -> dict | None:
    """查询单个 session"""

def get_running_session() -> dict | None:
    """查询状态为 'running' 的 session（用于恢复）"""

def get_sessions(
    date_from: str,
    date_to: str,
    mode: str | None = None
) -> list[dict]:
    """按日期范围查询 sessions"""

# --- stats ---

def get_today_stats() -> dict:
    """获取今日统计
    Returns:
        {'total_focus': int, 'completed_pomodoros': int, 'total_seconds': int}
    """

def update_daily_stats(date: str, completed_pomodoro: bool = False, focus_seconds: int = 0):
    """更新或创建当日统计"""

def get_history(days: int = 30) -> list[dict]:
    """获取历史每日统计
    Returns:
        [{'date': str, 'completed_pomodoros': int, 'total_seconds': int}, ...]
    """

# --- settings ---

def get_setting(key: str, default: Any = None) -> Any:
    """读取设置项"""

def set_setting(key: str, value: Any):
    """写入设置项"""

def get_all_settings() -> dict:
    """获取所有设置"""

# --- export ---

def export_csv(filepath: str, date_from: str, date_to: str) -> bool:
    """导出 session 数据到 CSV 文件"""

# --- backup ---

def backup_db(backup_dir: str) -> str:
    """备份数据库文件
    Returns: 备份文件路径
    """
```

### ui_components.py

```python
def show_settings_dialog(parent, on_save_callback):
    """显示设置对话框
    功能:
        - 专注时长输入（min）
        - 短休时长输入（min）
        - 长休时长输入（min）
        - 长休息前番茄数输入
        - 主题选择（下拉）
        - 点击保存时调用 on_save_callback(settings_dict)
    """

def show_stats_dialog(parent):
    """显示统计对话框（新窗口）
    功能:
        - 今日：完成番茄数、总专注时长
        - 本周：每日专注时长柱状图（可用 Canvas 绘制）
        - 本月：日历热力图或列表
        - 总计：总番茄数、总专注时长
        - 点击导出按钮调用 export_csv
    """

def show_about_dialog(parent):
    """显示关于对话框"""
```

### system_tray.py

```python
def create_tray(app, callbacks: dict):
    """创建系统托盘图标
    Args:
        app: tkinter root 引用
        callbacks: {
            'show_window': callable,   # 显示主窗口
            'hide_window': callable,   # 隐藏主窗口
            'toggle_timer': callable,  # 开始/暂停
            'quit_app': callable       # 退出应用
        }
    Returns:
        tray_icon 对象引用
    """

def update_tray_text(text: str):
    """更新托盘图标的文字提示（显示剩余时间）
    Args:
        text: 如 "还剩 18:32"
    """

def set_tray_icon(mode: str):
    """切换托盘图标样式
    Args:
        mode: 'focus' | 'break' | 'idle'
    """

def remove_tray():
    """移除托盘图标（应用退出时调用）"""
```

---

## 四、数据模型

### SQLite 表结构

```sql
-- 番茄钟会话记录
CREATE TABLE sessions (
    id TEXT PRIMARY KEY,              -- UUID v4
    mode TEXT NOT NULL,               -- 'focus', 'short_break', 'long_break'
    status TEXT NOT NULL DEFAULT 'running',  -- 'running', 'paused', 'completed', 'interrupted'
    planned_duration INTEGER NOT NULL,       -- 计划时长（秒）
    actual_duration INTEGER,                 -- 实际时长（秒）
    task_name TEXT DEFAULT '',               -- 任务名（可选）
    tags TEXT DEFAULT '',                    -- 标签（逗号分隔，预留）
    start_time TEXT NOT NULL,                -- ISO 8601
    end_time TEXT,                           -- ISO 8601
    pause_duration INTEGER DEFAULT 0,        -- 暂停总时长（秒，用于计时恢复）
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now'))
);

CREATE INDEX idx_sessions_start ON sessions(start_time);
CREATE INDEX idx_sessions_status ON sessions(status);

-- 每日统计缓存
CREATE TABLE daily_stats (
    date TEXT PRIMARY KEY,              -- '2026-05-09'
    total_focus_sessions INTEGER DEFAULT 0,
    total_focus_seconds INTEGER DEFAULT 0,
    completed_pomodoros INTEGER DEFAULT 0,
    updated_at TEXT DEFAULT (datetime('now'))
);

-- 应用设置
CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT DEFAULT (datetime('now'))
);

-- Schema 版本控制
CREATE TABLE schema_version (
    version INTEGER PRIMARY KEY,
    applied_at TEXT DEFAULT (datetime('now'))
);
```

### 默认设置

```json
{
    "focus_duration": "25",
    "short_break_duration": "5",
    "long_break_duration": "15",
    "pomodoros_before_long_break": "4",
    "theme": "warm",
    "auto_start_break": "true",
    "auto_start_focus": "false",
    "sound_enabled": "true",
    "tick_sound": "false"
}
```

### 数据库文件位置

```
Windows: %APPDATA%/PomodoroTimer/pomodoro.db
macOS:   ~/Library/Application Support/PomodoroTimer/pomodoro.db
Linux:   ~/.local/share/PomodoroTimer/pomodoro.db
```

---

## 五、用户故事

### US-01：计时引擎重构
```
As a 用户
I want 计时器在电脑休眠/卡顿后仍然显示正确时间
So that 我不丢失专注记录

Acceptance Criteria:
- 电脑休眠 5 分钟后唤醒，剩余时间正确减少了 5 分钟
- 系统时间手动调整后，计时不受影响
- 定时器 1 小时内漂移不超过 1 秒
```

### US-02：SQLite 存储
```
As a 用户
I want 我的专注数据安全地存储在本地
So that 不因程序崩溃丢失数据

Acceptance Criteria:
- 程序异常崩溃后，已完成 session 数据不丢失
- 可通过备份文件恢复数据
- 数据库文件被锁定时优雅降级
```

### US-03：系统托盘
```
As a 桌面用户
I want 应用可以最小化到系统托盘
So that 不占用任务栏空间，后台持续运行

Acceptance Criteria:
- 点击关闭按钮默认最小化到托盘而非退出
- 托盘图标显示番茄/休息不同状态
- 鼠标悬停显示剩余时间提示
- 右键菜单包含：显示窗口/隐藏窗口/开始暂停/退出
```

### US-04：自定义时长
```
As a 用户
I want 自定义专注和休息时长
So that 适应不同类型的工作

Acceptance Criteria:
- 设置中可分别修改专注/短休/长休时长（1-120 分钟）
- 修改后立即生效
- 下次启动保留修改值
```

### US-05：异常退出恢复
```
As a 用户
I want 程序启动时检测未完成的番茄
So that 不会因意外关闭丢失进度

Acceptance Criteria:
- 番茄进行中程序被关闭，重启后弹窗提示"检测到未完成的专注"
- 提供"恢复"和"放弃"选项
- 选择恢复后继续计时，剩余时间正确
- 超过 30 分钟的旧 session 自动标记为 interrupted
```

### US-06：今日统计
```
As a 用户
I want 在主界面看到今日专注数据
So that 了解当天进展

Acceptance Criteria:
- 主界面显示今日已完成番茄数
- 显示今日总专注时长（时:分）
- 番茄完成后数字即时更新
```

### US-07：历史统计
```
As a 用户
I want 查看过去几天的专注统计
So that 了解自己的专注趋势

Acceptance Criteria:
- 可查看最近 7 天 / 30 天的每日专注时长
- 显示总番茄数、总专注时长
- 数据随新 session 自动更新
```

### US-08：数据导出
```
As a 深度用户
I want 导出专注数据为 CSV
So that 在 Excel 中做进一步分析

Acceptance Criteria:
- 可选择日期范围导出
- CSV 包含：日期、开始时间、结束时间、模式、时长、任务名、状态
- 中文表头
```

### US-09：深色模式
```
As a 夜间用户
I want 使用深色主题
So that 夜间使用时减少眼睛疲劳

Acceptance Criteria:
- 设置中可选择"暖色"和"深色"主题
- 切换后立即生效
- 所有 UI 组件适配深色配色
```

---

## 六、验收标准清单

### 结构验收
- [ ] 项目目录包含 `pomodoro.py`, `timer_engine.py`, `storage.py`, `ui_components.py`, `system_tray.py`
- [ ] 各模块 import 链正确，无循环依赖
- [ ] SQLite 数据库在首次启动时自动创建
- [ ] 旧 JSON 数据不强制迁移（新数据直接走 SQLite）
- [ ] 应用在 Windows 10/11 上可运行

### P0 功能验收
- [ ] 计时器：25 分钟倒计时，结束后自动切换
- [ ] 计时器：电脑休眠再唤醒，剩余时间正确
- [ ] 计时器：暂停/恢复功能正常
- [ ] 计时器：系统时间手动调整不影响显示
- [ ] 托盘：最小化到托盘，双击/左键显示窗口
- [ ] 托盘：右键菜单功能完整
- [ ] 托盘：不同状态（专注/休息/空闲）图标不同
- [ ] 设置：可修改专注时长并生效
- [ ] 设置：修改后重启应用，值保持
- [ ] 异常恢复：程序关闭后重启提示恢复
- [ ] 异常恢复：选择恢复后计时正确
- [ ] 异常恢复：超过 30 分钟自动标记中断
- [ ] 今日统计：完成后番茄数 +1
- [ ] 今日统计：显示总专注时长
- [ ] 历史统计：查看 7 天数据
- [ ] 历史统计：查看 30 天数据
- [ ] 4 个番茄后自动进入长休息
- [ ] 窗口关闭按钮默认最小化到托盘（非退出）

### P1 功能验收
- [ ] CSV 导出：选择日期范围后导出文件可正常打开
- [ ] CSV 导出：数据字段完整
- [ ] 深色主题：切换后所有 UI 适配
- [ ] 任务绑定：启动番茄时输入任务名
- [ ] 任务绑定：session 记录中保存任务名
- [ ] 历史统计中展示任务名信息

### 边界条件验收
- [ ] 专注时长设为 1 分钟，工作正常
- [ ] 专注时长设为 120 分钟，工作正常
- [ ] 连续完成 100 个番茄，数据正常
- [ ] 数据库文件被删除后，自动重建
- [ ] 多实例运行不冲突（建议限制单实例）
- [ ] 屏幕 DPI 缩放不影响 UI 布局

### 非功能验收
- [ ] 空闲时内存占用 < 40MB
- [ ] 托盘运行 CPU 占用 < 1%
- [ ] 计时误差 < 1 秒/小时
- [ ] 打包后安装包 < 50MB

---

## 七、设计要点说明

### 计时器核心逻辑

```python
# 核心原则：每次 tick 都重新计算，不依赖计数器
def tick(self):
    now = time.monotonic()
    # 处理暂停补偿
    if self.pause_duration > 0:
        self.session_start_time += (now - self.pause_resume_time)
        self.pause_duration = 0

    elapsed = now - self.session_start_time
    remaining = max(0, self.duration - elapsed)

    if remaining <= 0:
        self.complete_session()
        return

    self.update_display(remaining)
    self.root.after(200, self.tick)  # 200ms 轮询
```

### 暂停/恢复处理

```
pause:
    - 记录 paused_at = time.monotonic()
    - 停止 tick 循环

resume:
    - pause_duration = time.monotonic() - paused_at
    - 在下次 tick 时: session_start_time += pause_duration
    - 恢复 tick 循环
```

### 休眠唤醒处理

```
Windows 监听:
    - 使用 ctypes 注册 WM_POWERBROADCAST 事件
    - PBT_APMRESUMEAUTOMATIC 事件触发 → 调用 on_system_resume()

简单方案（推荐当前使用）:
    - 每次 tick 检测 elapsed > planned_duration + tolerance(5s)
    - 如果成立 → 自动 complete session（超时完成）
```

### 主题定义

```python
THEMES = {
    "warm": {
        "bg": "#f5e0c8",
        "fg": "#5a3e2b",
        "primary": "#d4684a",
        "surface": "#e8ccae",
        "surface_alt": "#d4b89a",
        "subtext": "#8b7355",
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
        "focus": "#e94560",
        "short_break": "#4e9a6e",
        "long_break": "#4a8db7",
    },
}
```
