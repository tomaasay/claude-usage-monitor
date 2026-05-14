import importlib.util
import subprocess
import sys
from pathlib import Path


def _bootstrap():
    """Install missing dependencies from requirements.txt before first import."""
    req_file = Path(__file__).parent / "requirements.txt"
    if not req_file.exists():
        return
    checks = {"pystray": "pystray", "PIL": "Pillow", "psutil": "psutil"}
    missing = [
        pkg for mod, pkg in checks.items() if importlib.util.find_spec(mod) is None
    ]
    if not missing:
        return
    kwargs = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--quiet", "-r", str(req_file)],
        **kwargs,
    )


_bootstrap()

import argparse
import threading
from collections.abc import Callable
from typing import Any

import pystray

from collectors import claude_code
from icon_gen import generate_icon, get_animation_frames
from widget import OverlayWidget

UsageData = dict[str, Any]

# EN: Full usage collection interval; this scans Claude JSONL history.
# ES: Intervalo de recoleccion completa; escanea el historial JSONL de Claude.
POLL_MS = 30_000

# EN: Lightweight status polling for hook/process state and icon refreshes.
# ES: Sondeo liviano para estado de hook/proceso y refresco del icono.
FAST_POLL_MS = 2_000


def _fmt_tokens(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def _session_output_label(claude: UsageData) -> str:
    return _fmt_tokens(claude["session"]["output"])


def _usage_pct_label(claude: UsageData) -> str:
    session_pct = claude["session"]["pct"]
    week_pct = claude["week"].get("pct", 0.0)
    session_prefix = "" if claude["session"].get("source") == "claude" else "L"
    week_prefix = "" if claude["week"].get("source") == "claude" else "L"
    return f"S:{session_prefix}{session_pct:.0f}% W:{week_prefix}{week_pct:.0f}%"


def _icon_usage_label(claude: UsageData) -> str:
    return f"S{claude['session']['pct']:.0f}"


def _usage_source_label(usage: UsageData) -> str:
    return "Claude" if usage.get("source") == "claude" else "local"


def _cc_status(claude: UsageData) -> str:
    if claude.get("connected") and claude.get("working"):
        return "RUN"
    if claude.get("connected"):
        return "ON"
    if claude.get("working"):
        return "WRK"
    return "--"


def _build_tooltip(claude: UsageData) -> str:
    cc = _cc_status(claude)
    out = _session_output_label(claude)
    week = _fmt_tokens(claude["week"]["output"])
    return f"Claude:{cc} | {_usage_pct_label(claude)} out:{out} wk:{week}"[:127]


def _build_menu(
    claude: UsageData,
    refresh_fn: Callable[..., None],
    quit_fn: Callable[..., None],
) -> pystray.Menu:
    connected = claude.get("connected", False)
    working = claude.get("working", False)
    if connected and working:
        cc_label = "Running (active)"
    elif connected:
        cc_label = "Running (idle)"
    elif working:
        cc_label = "Working (detached)"
    else:
        cc_label = "Inactive"
    pct = claude["session"]["pct"]
    week_pct = claude["week"].get("pct", 0.0)
    out_today = _fmt_tokens(claude["today"]["output"])
    out_week = _fmt_tokens(claude["week"]["output"])
    total_today = _fmt_tokens(claude["today"]["total"])
    total_week = _fmt_tokens(claude["week"]["total"])

    stats = [
        f"Claude Code: {cc_label}",
        f"  Session usage: {pct:.0f}% ({_usage_source_label(claude['session'])}; out:{_session_output_label(claude)})",
        f"  Weekly usage:  {week_pct:.0f}% ({_usage_source_label(claude['week'])}; out:{out_week})",
        f"  Output  today:{out_today}  week:{out_week}",
        f"  Total   today:{total_today}  week:{total_week}",
    ]
    items = [pystray.MenuItem(s, None, enabled=False) for s in stats]
    return pystray.Menu(
        *items,
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Refresh", refresh_fn),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", quit_fn),
    )


class ClaudeUsageMonitor:
    def __init__(self, show_widget: bool = False):
        self._claude: UsageData = {}
        self._state_lock = threading.RLock()
        self._icon: pystray.Icon | None = None
        self._widget: OverlayWidget | None = None
        self._show_widget = show_widget
        self._anim_stop: threading.Event | None = None
        self._anim_thread: threading.Thread | None = None
        self._poll_stop = threading.Event()
        self._poll_thread: threading.Thread | None = None

    def _snapshot(self) -> UsageData:
        with self._state_lock:
            return dict(self._claude)

    def _collect(self) -> UsageData:
        data = claude_code.collect()
        with self._state_lock:
            self._claude = data
        return data

    def _merge_fast_status(self) -> UsageData:
        fast = claude_code.collect_fast()
        with self._state_lock:
            self._claude = {**self._claude, **fast}
            return dict(self._claude)

    def _stop_animation(self):
        if self._anim_stop:
            self._anim_stop.set()
        if self._anim_thread and self._anim_thread.is_alive():
            self._anim_thread.join(timeout=0.5)
        self._anim_stop = None
        self._anim_thread = None

    def _start_animation(self, frames: list, durations: list[int]):
        if self._anim_thread and self._anim_thread.is_alive():
            return

        self._stop_animation()
        self._anim_stop = threading.Event()
        stop = self._anim_stop

        def loop():
            i = 0
            while not stop.is_set():
                if self._icon:
                    self._icon.icon = frames[i]
                stop.wait(durations[i] / 1000.0)
                i = (i + 1) % len(frames)

        self._anim_thread = threading.Thread(target=loop, daemon=True)
        self._anim_thread.start()

    def _start_poll_thread(self):
        if self._poll_thread and self._poll_thread.is_alive():
            return
        self._poll_thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._poll_thread.start()
        fast = threading.Thread(target=self._fast_poll_loop, daemon=True)
        fast.start()

    def _fast_poll_loop(self):
        while not self._poll_stop.wait(FAST_POLL_MS / 1000.0):
            claude = self._merge_fast_status()
            if self._icon:
                self._icon.title = _build_tooltip(claude)
            self._update_icon_only(claude)

    def _fast_poll(self):
        claude = self._merge_fast_status()
        if self._icon:
            self._icon.title = _build_tooltip(claude)
        self._update_icon_only(claude)
        self._update_widget(claude)
        if self._widget:
            self._widget.schedule_update(FAST_POLL_MS, self._fast_poll)

    def _update_icon_only(self, claude: UsageData | None = None):
        if not self._icon:
            return
        claude = claude or self._snapshot()
        frames, durations = get_animation_frames(claude)
        if frames and claude.get("working"):
            self._start_animation(frames, durations)
            return
        self._stop_animation()
        self._icon.icon = generate_icon(claude, _icon_usage_label(claude))

    def _tray_setup(self, icon: pystray.Icon):
        icon.visible = True
        self._collect()
        self._update_tray()
        if not self._show_widget:
            self._start_poll_thread()

    def _update_tray(self):
        if not self._icon:
            return
        claude = self._snapshot()
        self._icon.title = _build_tooltip(claude)
        self._icon.menu = _build_menu(
            claude,
            self._on_refresh,
            self._on_quit,
        )
        frames, durations = get_animation_frames(claude)
        if frames and claude.get("working"):
            self._start_animation(frames, durations)
            return
        self._stop_animation()
        self._icon.icon = generate_icon(claude, _icon_usage_label(claude))

    def _update_widget(self, claude: UsageData | None = None):
        if self._widget:
            self._widget.update(claude or self._snapshot())

    def _on_refresh(self, *_):
        self._collect()
        self._update_tray()
        self._update_widget()

    def _on_quit(self, *_):
        self._poll_stop.set()
        self._stop_animation()
        if self._icon:
            self._icon.stop()
        if self._widget:
            self._widget.root.quit()

    def _poll(self):
        claude = self._collect()
        self._update_tray()
        self._update_widget(claude)
        if self._widget:
            self._widget.schedule_update(POLL_MS, self._poll)

    def _poll_loop(self):
        while not self._poll_stop.wait(POLL_MS / 1000.0):
            self._collect()
            self._update_tray()

    def run(self):
        self._collect()

        claude = self._snapshot()

        # EN: The tray icon owns the native Windows notification area state.
        # ES: El icono de bandeja controla el estado nativo del area de notificacion.
        self._icon = pystray.Icon(
            name="claude-usage-monitor",
            icon=generate_icon(claude, _icon_usage_label(claude)),
            title=_build_tooltip(claude),
            menu=_build_menu(
                claude,
                self._on_refresh,
                self._on_quit,
            ),
        )
        if self._show_widget:
            try:
                self._icon.run_detached(setup=self._tray_setup)
            except AttributeError:
                t = threading.Thread(
                    target=self._icon.run,
                    kwargs={"setup": self._tray_setup},
                    daemon=True,
                )
                t.start()

            # EN: Tkinter must stay on the main thread.
            # ES: Tkinter debe ejecutarse en el hilo principal.
            self._widget = OverlayWidget(on_quit=self._on_quit)
            self._widget.set_refresh_callback(self._on_refresh)
            self._widget.update(claude)
            self._widget.schedule_update(POLL_MS, self._poll)
            self._widget.schedule_update(FAST_POLL_MS, self._fast_poll)
            self._widget.run()
            return

        self._icon.run(setup=self._tray_setup)


def _parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--widget",
        action="store_true",
        help="Show the draggable overlay widget above the taskbar.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    ClaudeUsageMonitor(show_widget=args.widget).run()
