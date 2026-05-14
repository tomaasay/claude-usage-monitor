"""
Claude Code hook handler — writes real-time working state to ~/.claude/monitor_state.json.

Registered in ~/.claude/settings.json for UserPromptSubmit, PreToolUse,
PostToolUse, and Stop events.
Exit code must be 0; non-zero blocks Claude Code execution.
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

STATE_FILE = Path.home() / ".claude" / "monitor_state.json"
WORKING_EVENTS = {"UserPromptSubmit", "PreToolUse", "PostToolUse"}
STOP_EVENTS = {"Stop"}


def _atomic_write_json(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)


def main():
    try:
        raw = sys.stdin.read()
        event = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        event = {}

    event_name = event.get("hook_event_name", "")
    tool_name = event.get("tool_name", "")
    session_id = event.get("session_id", "")
    now = datetime.now(timezone.utc).isoformat()

    if event_name in WORKING_EVENTS:
        state = {
            "working": True,
            "event": event_name,
            "tool": tool_name,
            "session_id": session_id,
            "timestamp": now,
        }
    elif event_name in STOP_EVENTS:
        state = {
            "working": False,
            "event": event_name,
            "tool": "",
            "session_id": session_id,
            "timestamp": now,
        }
    else:
        return

    try:
        # EN: Atomic replace avoids half-written state when Claude exits quickly.
        # ES: El reemplazo atomico evita estados incompletos si Claude cierra rapido.
        _atomic_write_json(STATE_FILE, state)
    except OSError:
        pass


if __name__ == "__main__":
    main()
