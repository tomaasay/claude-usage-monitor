# Claude Usage Monitor

![Platform](https://img.shields.io/badge/platform-Windows-0078D4)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)

Windows system tray app for monitoring **Claude Code** status and token usage in real time.

It shows whether Claude Code is idle, connected, or actively generating, and surfaces session/week usage from Claude's local logs and official OAuth usage endpoint.

## Table of Contents

- [Features](#features)
- [Status Indicators](#status-indicators)
- [Requirements](#requirements)
- [Quick Start](#quick-start)
- [Claude Code Hooks](#claude-code-hooks)
- [Official Usage](#official-usage)
- [Configuration](#configuration)
- [Build Artifacts](#build-artifacts)
- [Privacy](#privacy)
- [Architecture](#architecture)
- [Data Sources](#data-sources)

## Features

- System tray icon with live Claude Code state.
- Real-time activity detection through Claude hooks plus conservative CPU/log fallback.
- Token usage tracking for current session, today, and week.
- Official session and weekly percentages through Claude Code OAuth usage.
- Optional draggable overlay widget with `--widget`.
- First-run dependency bootstrap from `requirements.txt`.
- No admin rights required for the provided installer flow.

## Status Indicators

### Tray Dot

| Color | Meaning |
| --- | --- |
| Yellow | Claude is generating or using tools |
| Green | Claude process is running but idle |
| Grey | Claude is not running |

### Tooltip

```text
Claude:RUN | S:42% W:27% out:42K wk:189K
```

| Code | Meaning |
| --- | --- |
| `RUN` | Claude is running and actively generating |
| `ON` | Claude is running and idle |
| `WRK` | Generation detected, but process detection is unavailable |
| `--` | Claude is not running |

> `S` and `W` use Claude Code's official OAuth usage endpoint when available. If the endpoint cannot be reached, values fall back to local JSONL-based estimates and are marked with `L`.

## Requirements

| Requirement | Notes |
| --- | --- |
| Windows | The tray, widget, and installer scripts target Windows. |
| Python 3.10+ | `pythonw.exe` is preferred for silent background execution. |
| Claude Code | CLI or VS Code extension using `claude` / `claude.exe`. |
| Python packages | `pystray`, `Pillow`, and `psutil`; installed automatically on first launch. |
| Inno Setup | Optional; only required to build the `.exe` installer. |

## Quick Start

```bash
git clone https://github.com/<owner>/claude-usage-monitor.git
cd claude-usage-monitor
```

Run in the background:

```bat
run.bat
```

Run with the overlay widget:

```bat
run.bat --widget
```

Run with a console for debugging:

```bat
run_debug.bat
```

Run directly with Python:

```bash
python main.py
python main.py --widget
```

Optional PowerShell install:

```powershell
powershell -ExecutionPolicy Bypass -File .\Install.ps1 -Startup -Desktop
```

Optional installer build, requires Inno Setup 5 or 6:

```bat
build_installer.bat
```

## Claude Code Hooks

Hooks provide the most reliable real-time activity signal for prompt submission, tool use, and stop events. Add this to `~/.claude/settings.json`, replacing the path with your local project path:

```json
{
  "hooks": {
    "UserPromptSubmit": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "python \"/path/to/hooks/claude_hook.py\""
          }
        ]
      }
    ],
    "PreToolUse": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "python \"/path/to/hooks/claude_hook.py\""
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "python \"/path/to/hooks/claude_hook.py\""
          }
        ]
      }
    ],
    "Stop": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "python \"/path/to/hooks/claude_hook.py\""
          }
        ]
      }
    ]
  }
}
```

The hook writes state to:

```text
~/.claude/monitor_state.json
```

Without hooks, Claude Usage Monitor falls back to conservative CPU detection plus recent JSONL activity.

## Official Usage

To match Claude Code's **Account & Usage** values, the app reads Claude's local OAuth credentials from:

```text
~/.claude/.credentials.json
```

It may refresh the local OAuth token if Claude's credentials are near expiry, then calls:

```text
https://api.anthropic.com/api/oauth/usage
```

Cached official usage is stored locally at:

```text
~/.claude/claude_usage_monitor_rate_limits.json
```

## Configuration

Edit constants in [`collectors/claude_code.py`](collectors/claude_code.py):

| Constant | Default | Description |
| --- | ---: | --- |
| `SESSION_OUTPUT_LIMIT` | `100_000` | Local fallback output-token limit for session usage `S`. |
| `WEEKLY_OUTPUT_LIMIT` | `700_000` | Local fallback output-token limit for weekly usage `W`. |
| `JSONL_ACTIVITY_SECONDS` | `10` | Recent JSONL window required for CPU-only generation detection. |
| `STOP_SUPPRESS_SECONDS` | `12` | Suppresses CPU/log tail activity after a `Stop` hook. |
| `OAUTH_USAGE_POLL_SECONDS` | `60` | Seconds between official usage API calls. |
| `RATE_LIMITS_STALE_SECONDS` | `600` | Age after which cached official usage is considered stale. |
| `HOOK_STALE_SECONDS` | `30` | Age after which hook state is ignored. |
| `CPU_GENERATING_THRESHOLD` | `3.0` | CPU candidate threshold for fallback generation detection. |

## Build Artifacts

Generated files are intentionally ignored by Git:

- `app.ico`
- `build/`
- `dist/`
- `installer_output/`
- `*.log`
- `*.lnk`
- `widget_pos.json`
- virtual environments and tool caches

Regenerate the PyInstaller/Inno icon with:

```bash
python make_ico.py
```

Build the Inno Setup installer with:

```bat
build_installer.bat
```

## Privacy

Claude Usage Monitor does **not** commit credentials, tokens, logs, shortcuts, virtual environments, generated installers, or editor/assistant state.

Runtime data remains in the user's profile, primarily under:

```text
~/.claude/
```

## Architecture

```text
main.py
  tray icon, menu, polling loops
  fast loop: hook/process/CPU/recent JSONL state -> icon color
  slow loop: JSONL scan -> token stats + menu

collectors/
  claude_code.py         Claude JSONL usage, process detection, OAuth usage
  subprocess_utils.py    Windows hidden subprocess helper

hooks/
  claude_hook.py                 Claude Code hook state writer
  claude_statusline_bridge.py    Optional statusLine rate-limit bridge

icon_gen.py              Pillow tray icon generation and animation overlay
widget.py                Draggable tkinter taskbar overlay
```

## Data Sources

| Signal | Source | Typical Latency |
| --- | --- | ---: |
| Process running | `psutil` process scan | 2s |
| Prompt/tool activity | Claude Code hooks | near-instant |
| Text generation fallback | CPU + recent JSONL activity | 2s |
| Session/week usage | Claude OAuth usage endpoint | 60s |
| Token totals | `~/.claude/projects/**/*.jsonl` | 30s |
