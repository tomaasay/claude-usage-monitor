# Claude Usage Monitor

Windows system tray app that shows real-time Claude Code status and tracks Claude token consumption.

## Features

- System tray icon with live Claude status
- Real-time detection of Claude Code activity via CPU monitoring + hooks
- Token consumption tracking (current chat / today / week) from Claude Code JSONL logs
- Official session and weekly percentages from the Claude Code OAuth API
- Optional draggable overlay widget (`--widget` flag)
- Auto-installs dependencies on first run

## Status Indicators

Claude has a colored status indicator in the tray icon:

| Color | Meaning |
|-------|---------|
| Yellow | Generating response or using tools |
| Green | Process running, idle |
| Grey | Not running |

Tooltip format: `Claude:RUN | S:42% W:27% out:42K wk:189K`

Note: `S` and `W` use the official `api/oauth/usage` endpoint with Claude Code's local OAuth credentials. If the API is unavailable, the monitor temporarily falls back to the local calculation based on `SESSION_OUTPUT_LIMIT`, `WEEKLY_OUTPUT_LIMIT`, and JSONL output tokens; in that case the tooltip marks values with `L`.

| Code | State |
|------|-------|
| `RUN` | Running + actively generating |
| `ON` | Running, idle |
| `WRK` | Generating (process not detected) |
| `--` | Not running |

## Requirements

- Python 3.10+
- Claude Code CLI (`claude` / VS Code extension `anthropic.claude-code`)
- Dependencies install automatically on first run: `pystray`, `Pillow`, `psutil`

## Installation

```bash
git clone https://github.com/<owner>/claude-usage-monitor.git
cd claude-usage-monitor
```

No manual `pip install` needed — dependencies install automatically on first launch.

## Running

```bat
run.bat           # silent background (pythonw, no console)
run_debug.bat     # with console window (shows errors)
run.bat --widget  # with draggable overlay widget
```

Or directly:

```bash
python main.py
python main.py --widget
```

## Claude Code Hook Integration

For real-time working state (yellow dot during generation), register hooks in `~/.claude/settings.json`:

```json
{
  "hooks": {
    "UserPromptSubmit": [
      {
        "matcher": "",
        "hooks": [{ "type": "command", "command": "python \"/path/to/hooks/claude_hook.py\"" }]
      }
    ],
    "PreToolUse": [
      {
        "matcher": "",
        "hooks": [{ "type": "command", "command": "python \"/path/to/hooks/claude_hook.py\"" }]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "",
        "hooks": [{ "type": "command", "command": "python \"/path/to/hooks/claude_hook.py\"" }]
      }
    ],
    "Stop": [
      {
        "matcher": "",
        "hooks": [{ "type": "command", "command": "python \"/path/to/hooks/claude_hook.py\"" }]
      }
    ]
  }
}
```

The hook writes to `~/.claude/monitor_state.json`. Without hooks, active generation is detected with a conservative CPU + recent JSONL activity fallback. JSONL file timestamps are also used for token/activity history.

## Official Claude Usage

To make `S` and `W` match **Account & Usage**, the monitor reads `~/.claude/.credentials.json` and calls `https://api.anthropic.com/api/oauth/usage`. The result is cached in `~/.claude/claude_usage_monitor_rate_limits.json`.

## Privacy

Claude Usage Monitor does not include credentials, tokens, logs, shortcuts, virtual environments, generated installers, or local editor/assistant state in the repository. Runtime data stays under the user's home directory, mainly `~/.claude/`, and generated project artifacts are covered by `.gitignore`.

## Configuration

Edit constants at the top of `collectors/claude_code.py`:

| Constant | Default | Description |
|----------|---------|-------------|
| `SESSION_OUTPUT_LIMIT` | `100_000` | Output tokens for the local session usage `S` |
| `WEEKLY_OUTPUT_LIMIT` | `700_000` | Output tokens for the local weekly usage `W` |
| `JSONL_ACTIVITY_SECONDS` | `10` | Recent JSONL window required for CPU-only generation detection |
| `STOP_SUPPRESS_SECONDS` | `12` | Seconds to suppress CPU/log tail activity after a `Stop` hook |
| `OAUTH_USAGE_POLL_SECONDS` | `60` | Seconds between official usage API calls |
| `RATE_LIMITS_STALE_SECONDS` | `600` | Seconds before cached official data is considered stale as fallback |
| `HOOK_STALE_SECONDS` | `30` | Hook state older than this is ignored |
| `CPU_GENERATING_THRESHOLD` | `3.0` | CPU% candidate threshold for fallback generation detection |

## Build Artifacts

Generated files such as `app.ico`, `installer_output/`, `dist/`, `build/`, logs, shortcuts, virtual environments, and local assistant/editor state are intentionally ignored by Git. To regenerate `app.ico` for PyInstaller, run:

```bash
python make_ico.py
```

## Architecture

```
main.py                  — tray icon, menu, poll loops
  ├── fast loop (2s)     — CPU check + hook state → icon color
  └── slow loop (30s)    — JSONL scan → token stats + menu

collectors/
  claude_code.py         — Claude Code: JSONL tokens + process + CPU + hook state
  subprocess_utils.py    — run_hidden() for no-console subprocesses

hooks/
  claude_hook.py         — Claude Code hook handler, writes ~/.claude/monitor_state.json
  claude_statusline_bridge.py — experimental statusLine wrapper, not required by default

icon_gen.py              — Pillow 64x64 RGBA icon, GIF animation, status indicator
widget.py                — Draggable tkinter overlay widget
```

## Data Sources

| Signal | Source | Latency |
|--------|--------|---------|
| Process running | `psutil` | 2s |
| Generating (tool use) | Claude Code hooks | ~instant |
| Generating (text) | CPU monitoring + recent JSONL activity via `psutil` | 2s |
| Session/week usage | `https://api.anthropic.com/api/oauth/usage` | 60s |
| Token counts | `~/.claude/projects/**/*.jsonl` | 30s |
