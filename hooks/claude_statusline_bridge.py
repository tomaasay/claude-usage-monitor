"""
Claude Code statusline bridge.

Claude Code sends official account rate limits to statusLine commands. This
wrapper stores those limits for Claude Usage Monitor, then delegates to the user's
existing statusline command so their prompt stays unchanged.
"""

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

RATE_LIMITS_FILE = Path.home() / ".claude" / "claude_usage_monitor_rate_limits.json"
NEXT_COMMAND_FILE = Path.home() / ".claude" / "claude_usage_monitor_statusline_next.txt"
DEBUG_FILE = Path.home() / ".claude" / "claude_usage_monitor_statusline_debug.json"


def _atomic_write_json(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)


def _pct(value: Any) -> float | None:
    try:
        pct = float(value)
    except (TypeError, ValueError):
        return None
    if 0 <= pct <= 1:
        pct *= 100
    return max(0.0, min(100.0, pct))


def _candidate_label(path: list[str], obj: dict) -> str:
    labels = list(path)
    for key in ("name", "label", "title", "type", "window", "interval", "description"):
        value = obj.get(key)
        if isinstance(value, str):
            labels.append(value)
    return " ".join(labels).lower()


def _walk_rate_limits(obj: Any, path: list[str], candidates: list[dict]):
    if isinstance(obj, dict):
        pct_value = obj.get("used_percentage", obj.get("used_percent"))
        pct = _pct(pct_value)
        if pct is not None:
            candidates.append(
                {
                    "label": _candidate_label(path, obj),
                    "pct": pct,
                    "resets_at": obj.get("resets_at") or obj.get("reset_at"),
                    "raw": obj,
                }
            )
        for key, value in obj.items():
            _walk_rate_limits(value, [*path, str(key)], candidates)
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            _walk_rate_limits(value, [*path, str(index)], candidates)


def _reset_ts(candidate: dict) -> float:
    resets_at = candidate.get("resets_at")
    if not isinstance(resets_at, str):
        return float("inf")
    try:
        return datetime.fromisoformat(resets_at.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return float("inf")


def _pick(candidates: list[dict], words: tuple[str, ...]) -> dict | None:
    for candidate in candidates:
        label = candidate["label"]
        if any(word in label for word in words):
            return candidate
    return None


def _normalize(rate_limits: Any) -> dict:
    candidates: list[dict] = []
    _walk_rate_limits(rate_limits, ["rate_limits"], candidates)

    session = _pick(candidates, ("5h", "5-hour", "5 hour", "five", "session", "short"))
    week = _pick(candidates, ("7d", "7-day", "7 day", "week", "weekly"))

    if len(candidates) == 2 and (session is None or week is None):
        ordered = sorted(candidates, key=_reset_ts)
        session = session or ordered[0]
        week = week or ordered[1]

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "session": _public_limit(session),
        "week": _public_limit(week),
        "rate_limits": rate_limits,
    }


def _public_limit(candidate: dict | None) -> dict | None:
    if candidate is None:
        return None
    return {
        "pct": candidate["pct"],
        "resets_at": candidate.get("resets_at"),
        "label": candidate.get("label", ""),
    }


def _store_rate_limits(raw: str):
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        _write_debug({"invoked": True, "valid_json": False, "raw_length": len(raw)})
        return

    rate_limits = payload.get("rate_limits")
    _write_debug(
        {
            "invoked": True,
            "valid_json": True,
            "raw_length": len(raw),
            "top_level_keys": sorted(payload.keys()),
            "has_rate_limits": bool(rate_limits),
        }
    )
    if not rate_limits:
        return

    try:
        _atomic_write_json(RATE_LIMITS_FILE, _normalize(rate_limits))
    except OSError:
        pass


def _write_debug(data: dict):
    try:
        _atomic_write_json(
            DEBUG_FILE,
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                **data,
            },
        )
    except OSError:
        pass


def _delegate(command: str | None, raw: str):
    if not command:
        try:
            command = NEXT_COMMAND_FILE.read_text(encoding="utf-8").strip()
        except OSError:
            command = None
    if not command:
        return

    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    try:
        # EN: shell=True is intentional because Claude statusLine stores a user command string.
        # ES: shell=True es intencional porque statusLine guarda un comando de usuario como texto.
        result = subprocess.run(
            command,
            input=raw,
            text=True,
            capture_output=True,
            shell=True,
            timeout=5,
            **kwargs,
        )
    except (OSError, subprocess.SubprocessError):
        return

    if result.stdout:
        print(result.stdout, end="")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--next", dest="next_command")
    args = parser.parse_args()

    raw = sys.stdin.read()
    _store_rate_limits(raw)
    _delegate(args.next_command, raw)


if __name__ == "__main__":
    main()
