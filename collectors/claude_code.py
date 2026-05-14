import json
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from collectors.subprocess_utils import run_hidden

try:
    import psutil

    _PSUTIL = True
except ImportError:
    _PSUTIL = False


CLAUDE_DIR = Path.home() / ".claude" / "projects"
STATE_FILE = Path.home() / ".claude" / "monitor_state.json"
RATE_LIMITS_FILE = Path.home() / ".claude" / "claude_usage_monitor_rate_limits.json"
CREDENTIALS_FILE = Path.home() / ".claude" / ".credentials.json"

# EN: Local fallback limits used only when official Claude usage is unavailable.
# ES: Limites locales de respaldo usados solo si el uso oficial de Claude no esta disponible.
SESSION_OUTPUT_LIMIT = 100_000
WEEKLY_OUTPUT_LIMIT = 700_000

# EN: Hook state older than this is ignored to recover from missed Stop events.
# ES: Un estado de hook mas antiguo se ignora para recuperarse de eventos Stop perdidos.
HOOK_STALE_SECONDS = 30

# EN: After a Stop hook, suppress CPU/log tails that are part of shutdown.
# ES: Tras un hook Stop, ignora colas de CPU/logs propias del cierre.
STOP_SUPPRESS_SECONDS = 12

# EN: CPU is accepted as generation only when Claude logs changed very recently.
# ES: La CPU se acepta como generacion solo si los logs de Claude cambiaron hace poco.
JSONL_ACTIVITY_SECONDS = 10

RATE_LIMITS_STALE_SECONDS = 600
OAUTH_USAGE_POLL_SECONDS = 60
OAUTH_TOKEN_REFRESH_BUFFER_SECONDS = 300
ANTHROPIC_BETA = "oauth-2025-04-20"
OAUTH_CLIENT_ID = "9d1c250a-e61b-44d9-88ed-5944d1962f5e"
OAUTH_USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
OAUTH_TOKEN_URL = "https://platform.claude.com/v1/oauth/token"
PROCESS_NAMES = {"claude", "claude.exe"}

# EN: CPU above this threshold is treated as active generation.
# ES: CPU por encima de este umbral se interpreta como generacion activa.
CPU_GENERATING_THRESHOLD = 3.0

JsonObject = dict[str, Any]

_usage_cache: dict[Path, dict] = {}
_usage_cache_window: tuple[datetime, datetime] | None = None
_official_usage_cache: dict | None = None
_official_usage_checked_at: datetime | None = None


def _read_json_file(path: Path) -> JsonObject:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _atomic_write_json(path: Path, data: JsonObject):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)


def _read_hook_state() -> dict:
    """Read state written by claude_hook.py. Returns {} if missing/stale/corrupt."""
    try:
        state = _read_json_file(STATE_FILE)
        ts_str = state.get("timestamp", "")
        ts = datetime.fromisoformat(ts_str)
        age = (datetime.now(timezone.utc) - ts).total_seconds()
        if age > HOOK_STALE_SECONDS:
            return {}
        state["_age_seconds"] = age
        return state
    except (TypeError, ValueError):
        return {}


def _read_rate_limits(now: datetime) -> dict:
    """Read cached official Claude Code account usage as a fallback."""
    try:
        state = _read_json_file(RATE_LIMITS_FILE)
        ts = datetime.fromisoformat(state.get("timestamp", ""))
        age = (now - ts).total_seconds()
        if age > RATE_LIMITS_STALE_SECONDS:
            return {}
        return state
    except (TypeError, ValueError):
        return {}


def _read_credentials() -> dict:
    return _read_json_file(CREDENTIALS_FILE)


def _write_credentials(data: dict):
    try:
        _atomic_write_json(CREDENTIALS_FILE, data)
    except OSError:
        pass


def _refresh_oauth_token(creds: dict, oauth: dict) -> dict | None:
    refresh_token = oauth.get("refreshToken")
    if not refresh_token:
        return None

    scopes = oauth.get("scopes") or [
        "user:profile",
        "user:inference",
        "user:sessions:claude_code",
        "user:mcp_servers",
        "user:file_upload",
    ]
    body = urllib.parse.urlencode(
        {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": OAUTH_CLIENT_ID,
            "scope": " ".join(scopes),
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        OAUTH_TOKEN_URL,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError):
        return None

    refreshed = {
        "accessToken": payload.get("access_token", oauth.get("accessToken")),
        "refreshToken": payload.get("refresh_token", refresh_token),
        "expiresAt": int(datetime.now(timezone.utc).timestamp() * 1000)
        + int(payload.get("expires_in", 3600)) * 1000,
        "scopes": payload.get("scope", " ".join(scopes)).split(),
        "subscriptionType": oauth.get("subscriptionType"),
        "rateLimitTier": oauth.get("rateLimitTier"),
    }
    creds["claudeAiOauth"] = refreshed
    _write_credentials(creds)
    return refreshed


def _oauth_tokens() -> dict | None:
    creds = _read_credentials()
    oauth = creds.get("claudeAiOauth")
    if not oauth or not oauth.get("accessToken"):
        return None

    expires_at = oauth.get("expiresAt")
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    if (
        isinstance(expires_at, int)
        and expires_at - now_ms < OAUTH_TOKEN_REFRESH_BUFFER_SECONDS * 1000
    ):
        refreshed = _refresh_oauth_token(creds, oauth)
        if refreshed:
            return refreshed
    return oauth


def _usage_limit(limit: dict | None) -> dict | None:
    if not limit or limit.get("utilization") is None:
        return None
    try:
        pct = float(limit["utilization"])
    except (TypeError, ValueError):
        return None
    if 0 <= pct <= 1:
        pct *= 100
    return {
        "pct": max(0.0, min(100.0, pct)),
        "resets_at": limit.get("resets_at"),
    }


def _fetch_official_usage() -> dict:
    oauth = _oauth_tokens()
    if not oauth:
        return {}

    req = urllib.request.Request(
        OAUTH_USAGE_URL,
        headers={
            "Authorization": f"Bearer {oauth['accessToken']}",
            "anthropic-beta": ANTHROPIC_BETA,
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError):
        return {}

    session = _usage_limit(data.get("five_hour"))
    week = _usage_limit(data.get("seven_day"))
    if not session and not week:
        return {}
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "session": session,
        "week": week,
        "raw": data,
    }


def _official_usage(now: datetime) -> dict:
    global _official_usage_cache, _official_usage_checked_at

    if _official_usage_checked_at is not None:
        age = (now - _official_usage_checked_at).total_seconds()
        if age < OAUTH_USAGE_POLL_SECONDS:
            return _official_usage_cache or {}

    _official_usage_checked_at = now
    official = _fetch_official_usage()
    if official:
        _official_usage_cache = official
        try:
            _atomic_write_json(RATE_LIMITS_FILE, official)
        except OSError:
            pass
    return _official_usage_cache or {}


def collect_fast() -> dict:
    """Cheap poll: hook state + process state only."""
    process_running, cpu_generating = _check_claude_processes()
    hook_state = _read_hook_state()
    recent_jsonl_activity = _has_recent_jsonl_activity(datetime.now(timezone.utc))
    working = _is_working(hook_state, cpu_generating, recent_jsonl_activity)
    return {
        "active": process_running or working,
        "working": working,
        "connected": process_running,
    }


_cpu_cache: dict[int, "psutil.Process"] = {}


def _check_claude_processes() -> tuple[bool, bool]:
    """Returns (any_running, any_generating_via_cpu)."""
    if not _PSUTIL:
        return _is_process_running_tasklist(), False
    try:
        current_pids: set[int] = set()
        found = False
        generating = False

        for proc in psutil.process_iter(["pid", "name"]):
            try:
                if proc.info["name"] and proc.info["name"].lower() in PROCESS_NAMES:
                    pid = proc.info["pid"]
                    found = True
                    current_pids.add(pid)
                    if pid not in _cpu_cache:
                        _cpu_cache[pid] = proc
                        # EN: First call primes psutil; the next poll has a real delta.
                        # ES: La primera llamada prepara psutil; el siguiente sondeo ya tiene delta real.
                        proc.cpu_percent(interval=None)
                    else:
                        cpu = _cpu_cache[pid].cpu_percent(interval=None)
                        if cpu > CPU_GENERATING_THRESHOLD:
                            generating = True
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        # EN: Drop exited processes so CPU readings do not leak stale state.
        # ES: Elimina procesos cerrados para no conservar lecturas antiguas de CPU.
        for pid in list(_cpu_cache):
            if pid not in current_pids:
                del _cpu_cache[pid]

        return found, generating
    except Exception:
        return _is_process_running_tasklist(), False


def _is_process_running_tasklist() -> bool:
    try:
        result = run_hidden(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        output_lower = result.stdout.lower()
        return any(name in output_lower for name in PROCESS_NAMES)
    except (OSError, subprocess.SubprocessError):
        return False


def _has_recent_jsonl_activity(now: datetime) -> bool:
    if not CLAUDE_DIR.exists():
        return False

    cutoff = now.timestamp() - JSONL_ACTIVITY_SECONDS
    try:
        for jsonl_path in CLAUDE_DIR.rglob("*.jsonl"):
            try:
                if jsonl_path.stat().st_mtime >= cutoff:
                    return True
            except OSError:
                continue
    except OSError:
        return False
    return False


def _extract_usage(record: dict) -> dict | None:
    msg = record.get("message", {})
    usage = msg.get("usage") if isinstance(msg, dict) else None
    if usage and "output_tokens" in usage:
        return usage
    return None


def _record_time(record: dict) -> datetime | None:
    ts = record.get("timestamp")
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def _usage_key(record: dict) -> str:
    msg = record.get("message", {})
    if isinstance(msg, dict) and msg.get("id"):
        return f"msg:{msg['id']}"
    if record.get("requestId"):
        return f"req:{record['requestId']}"
    return f"uuid:{record.get('uuid', id(record))}"


def _input_tokens(usage: dict) -> int:
    return (
        usage.get("input_tokens", 0)
        + usage.get("cache_creation_input_tokens", 0)
        + usage.get("cache_read_input_tokens", 0)
    )


def _pct(used: int, limit: int) -> float:
    if limit <= 0:
        return 0.0
    return min(100.0, used / limit * 100)


def _file_usage_summary(
    path: Path, today_start: datetime, week_start: datetime
) -> dict:
    global _usage_cache_window

    window = (today_start, week_start)
    if _usage_cache_window != window:
        _usage_cache.clear()
        _usage_cache_window = window

    try:
        stat = path.stat()
        signature = (stat.st_mtime_ns, stat.st_size)
    except OSError:
        return _empty_file_summary()

    cached = _usage_cache.get(path)
    if cached and cached.get("signature") == signature:
        return cached["summary"]

    file_tokens_in = 0
    file_tokens_out = 0
    today_tokens_in = 0
    today_tokens_out = 0
    week_tokens_in = 0
    week_tokens_out = 0
    file_last: datetime | None = None
    seen: set[str] = set()

    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue

                usage = _extract_usage(rec)
                if not usage:
                    continue
                key = _usage_key(rec)
                if key in seen:
                    continue
                seen.add(key)

                t = _record_time(rec)
                if t is None:
                    continue

                inp = _input_tokens(usage)
                out = usage.get("output_tokens", 0)
                file_tokens_in += inp
                file_tokens_out += out

                if t >= week_start:
                    week_tokens_in += inp
                    week_tokens_out += out
                if t >= today_start:
                    today_tokens_in += inp
                    today_tokens_out += out

                if file_last is None or t > file_last:
                    file_last = t
    except OSError:
        return _empty_file_summary()

    session_tokens_in = file_tokens_in if file_last and file_last >= today_start else 0
    session_tokens_out = (
        file_tokens_out if file_last and file_last >= today_start else 0
    )
    summary = {
        "last_activity": file_last,
        "session": {
            "input": session_tokens_in,
            "output": session_tokens_out,
            "total": session_tokens_in + session_tokens_out,
        },
        "today": {
            "input": today_tokens_in,
            "output": today_tokens_out,
            "total": today_tokens_in + today_tokens_out,
        },
        "week": {
            "input": week_tokens_in,
            "output": week_tokens_out,
            "total": week_tokens_in + week_tokens_out,
        },
    }
    _usage_cache[path] = {"signature": signature, "summary": summary}
    return summary


def _empty_file_summary() -> dict:
    return {
        "last_activity": None,
        "session": {"input": 0, "output": 0, "total": 0},
        "today": {"input": 0, "output": 0, "total": 0},
        "week": {"input": 0, "output": 0, "total": 0},
    }


def _usage_snapshot(now: datetime) -> dict:
    session_tokens_in = 0
    session_tokens_out = 0
    today_tokens_in = 0
    today_tokens_out = 0
    week_tokens_in = 0
    week_tokens_out = 0
    last_activity: datetime | None = None
    latest_session_activity: datetime | None = None

    if CLAUDE_DIR.exists():
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        week_start = today_start - timedelta(days=today_start.weekday())
        cutoff = now - timedelta(days=7)

        for jsonl_path in CLAUDE_DIR.rglob("*.jsonl"):
            try:
                mtime = datetime.fromtimestamp(
                    jsonl_path.stat().st_mtime,
                    tz=timezone.utc,
                )
            except OSError:
                continue
            if mtime < cutoff:
                continue

            summary = _file_usage_summary(jsonl_path, today_start, week_start)
            today_tokens_in += summary["today"]["input"]
            today_tokens_out += summary["today"]["output"]
            week_tokens_in += summary["week"]["input"]
            week_tokens_out += summary["week"]["output"]

            file_last = summary["last_activity"]
            if file_last and (last_activity is None or file_last > last_activity):
                last_activity = file_last
            if (
                file_last
                and file_last >= today_start
                and (
                    latest_session_activity is None
                    or file_last > latest_session_activity
                )
            ):
                latest_session_activity = file_last
                session_tokens_in = summary["session"]["input"]
                session_tokens_out = summary["session"]["output"]

    session_total = session_tokens_in + session_tokens_out
    today_total = today_tokens_in + today_tokens_out
    week_total = week_tokens_in + week_tokens_out
    rate_limits = _official_usage(now) or _read_rate_limits(now)
    session_rate = rate_limits.get("session") or {}
    week_rate = rate_limits.get("week") or {}
    session_pct = session_rate.get(
        "pct", _pct(session_tokens_out, SESSION_OUTPUT_LIMIT)
    )
    week_pct = week_rate.get("pct", _pct(week_tokens_out, WEEKLY_OUTPUT_LIMIT))

    return {
        "last_activity": last_activity,
        "session": {
            "input": session_tokens_in,
            "output": session_tokens_out,
            "total": session_total,
            "pct": session_pct,
            "source": "claude" if session_rate else "local",
            "resets_at": session_rate.get("resets_at"),
        },
        "today": {
            "input": today_tokens_in,
            "output": today_tokens_out,
            "total": today_total,
        },
        "week": {
            "input": week_tokens_in,
            "output": week_tokens_out,
            "total": week_total,
            "pct": week_pct,
            "source": "claude" if week_rate else "local",
            "resets_at": week_rate.get("resets_at"),
        },
    }


def _with_status(usage: dict, connected: bool, working: bool) -> dict:
    return {
        **usage,
        "active": connected or working,
        "working": working,
        "connected": connected,
    }


def _is_working(
    hook_state: dict,
    cpu_generating: bool,
    recent_jsonl_activity: bool,
) -> bool:
    # EN: A positive hook is authoritative, but a fresh Stop event must not hide
    # EN: CPU activity from text generation that happens outside tool hooks.
    # ES: Un hook positivo manda, pero un Stop reciente no debe ocultar actividad
    # ES: de CPU durante generacion de texto fuera de hooks de herramientas.
    if hook_state.get("working"):
        return True

    if (
        hook_state.get("event") == "Stop"
        and hook_state.get("_age_seconds", HOOK_STALE_SECONDS) <= STOP_SUPPRESS_SECONDS
    ):
        return False

    # EN: Some idle Claude Code processes can burn CPU; require fresh log writes
    # EN: before treating CPU alone as active generation.
    # ES: Algunos procesos idle de Claude Code consumen CPU; se exigen escrituras
    # ES: recientes de logs antes de tratar solo CPU como generacion activa.
    return cpu_generating and recent_jsonl_activity


def collect() -> dict:
    now = datetime.now(timezone.utc)
    process_running, cpu_generating = _check_claude_processes()
    hook_state = _read_hook_state()
    usage = _usage_snapshot(now)
    recent_jsonl_activity = _has_recent_jsonl_activity(now)
    working = _is_working(hook_state, cpu_generating, recent_jsonl_activity)
    return _with_status(usage, connected=process_running, working=working)
