# 番茄钟桌面应用 V2 - 测试计划

## 测试策略

### 测试范围
- **timer_engine.py** — 全面单元测试 ✅
- **storage.py** — 全面单元测试 ✅
- **pomodoro.py** — 集成/手动测试
- **ui_components.py** — 手动测试
- **system_tray.py** — 手动测试

### 测试类型
- **单元测试**（pytest，28 个用例）：timer_engine + storage
- **集成测试**（手动）：pomodoro.py 主流程
- **边界测试**：特殊输入和异常场景
- **兼容性测试**：Windows 10/11

## 运行测试

```bash
cd E:/first_cc
python -m pytest tests/ -v
```

## 测试覆盖

### TimerEngine（15 个测试）
| 测试 | 验证点 |
|------|--------|
| test_start_session | 创建 session，UUID，状态正确 |
| test_get_remaining | 剩余时间随时间递减 |
| test_get_elapsed | 已用时间递增计算 |
| test_pause_resume | 暂停期间不计时，恢复后补偿 |
| test_multi_pause_resume | 多次暂停累计补偿正确 |
| test_abort | 中止后状态标记 interrupted |
| test_complete | 完成后标记 completed，更新 daily_stats |
| test_tick_returns_correct_values | tick 数据与 engine 状态一致 |
| test_tick_completes_overdue_session | 超时自动完成 |
| test_sleep_detection | 休眠后时间跳跃检测 |
| test_check_unfinished | 启动时检测未完成 session |
| test_recover_session | 恢复后剩余时间正确 |
| test_get_state | 返回完整状态字典 |
| test_reset | 重置清空所有状态 |

### Storage（13 个测试）
| 测试 | 验证点 |
|------|--------|
| test_init_db | 4 张表创建正确 |
| test_default_settings | 默认设置写入 |
| test_create_session | 创建记录 |
| test_get_session | 查询记录 |
| test_update_session | 更新记录 |
| test_get_running_session | 查询 running 状态的 session |
| test_get_sessions_by_date | 按日期过滤 |
| test_get_today_stats_empty | 初始值为 0 |
| test_update_daily_stats | 累加正确 |
| test_get_history | 最近 N 天 |
| test_setting_rw | 读写 + 默认值 |
| test_get_all_settings | 获取全部 |
| test_export_csv | CSV 导出格式正确 |
| test_backup_db | 备份文件创建 |

## 手动测试清单

### P0 核心功能
- [ ] 应用启动，窗口正常显示
- [ ] 点击「开始」倒计时运行
- [ ] 点击「暂停」时间暂停
- [ ] 点击「继续」从暂停处恢复
- [ ] 点击「重置」回到初始状态
- [ ] 倒计时到 0，弹出通知
- [ ] 点击通知「好的」自动切换模式
- [ ] 专注→短休→专注→长休 循环正确
- [ ] 4 个番茄后进入长休息
- [ ] 底部进度圆点正确填充

### 系统托盘
- [ ] 关闭窗口最小化到托盘
- [ ] 托盘图标显示不同状态（专注/休息/空闲）
- [ ] 托盘右键菜单工作正常（显示/隐藏/退出）
- [ ] 托盘提示文字显示剩余时间

### 设置
- [ ] 菜单→设置 打开设置对话框
- [ ] 修改专注时长，保存后生效
- [ ] 修改休息时长，保存后生效
- [ ] 切换主题，保存后提示重启
- [ ] 设置重启后持久化

### 统计
- [ ] 菜单→统计 打开统计面板
- [ ] 今日统计正确显示
- [ ] 最近 7 天历史显示
- [ ] 导出 CSV 文件可打开

### 异常恢复
- [ ] 正在计时时关闭→重启→提示恢复
- [ ] 选择恢复→计时从正确剩余时间继续
- [ ] 选择放弃→session 标记为 interrupted
- [ ] 已经超时的 session（>30分钟）自动标记

### 边界情况
- [ ] 专注时长 1 分钟，能正常跑完
- [ ] 专注时长 120 分钟，能正常跑完
- [ ] 电脑休眠 5 分钟后再唤醒，剩余时间正确
- [ ] 连续点击开始/暂停不会崩溃
- [ ] 同时打开多个实例（应该限制单实例或提示）
