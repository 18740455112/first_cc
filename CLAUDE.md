# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Single-file Pomodoro Timer desktop app built with Python tkinter. Follows the Pomodoro Technique: 25 min focus, 5 min short break, 15 min long break, with a 4-pomodoro cycle before long break.

## Architecture

- **`pomodoro.py`** — Entire application in one file (~515 lines)
- **`.pomodoro_stats.json`** — Auto-generated daily stats (date + count), gitignored

### Class: `PomodoroTimer`

| Method | Responsibility |
|---|---|
| `setup_ui()` | Builds all tkinter widgets: mode buttons, Canvas (arc + text), control buttons, progress dots |
| `switch_mode()` / `set_mode()` | Mode switching (work/short_break/long_break) with timer reset |
| `toggle_start()` / `start_timer()` / `pause_timer()` | Timer lifecycle via `root.after(1000, self.tick)` |
| `tick()` | 1-second countdown loop, calls `update_display()` |
| `update_display()` | Updates time text (`MM:SS`) and progress arc (`extent=-360*progress`) |
| `time_finished()` | Completion logic: stats save, auto next-mode, notification |
| `flash_window()` | Window shake + Windows `FlashWindow` API via ctypes |
| `show_notification()` | Modal `Toplevel` dialog with auto-advance on confirm |
| `update_dots()` | Redraws 4 progress dots (filled/empty) |
| `load_stats()` / `save_stats()` | JSON-based daily pomodoro count persistence |

### Color System

Warm beige/cream palette defined in `COLORS` dict. Mode-specific colors: red (focus), green (short break), blue (long break), amber (pause/reset).

## Commands

```bash
# Run the app
python pomodoro.py
```

No build system, no tests, no dependencies beyond Python standard library (tkinter, json, threading, ctypes, datetime, platform).
