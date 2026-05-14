import ctypes
import ctypes.wintypes
import json
import tkinter as tk
from collections.abc import Callable
from pathlib import Path

CONFIG_FILE = Path(__file__).parent / "widget_pos.json"

user32 = ctypes.windll.user32

# EN: Make the overlay size match physical Windows pixels on high-DPI screens.
# ES: Ajusta el widget a pixeles fisicos de Windows en pantallas high-DPI.
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass

WS_EX_APPWINDOW = 0x00040000
WS_EX_TOOLWINDOW = 0x00000080
GWL_EXSTYLE = -20
HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010

TASKBAR_CLASS = "Shell_TrayWnd"

BG = "#1e1e1e"
FG_WHITE = "#f0f0f0"
FG_ORANGE = "#ff8c32"
FG_GRAY = "#9a9a9a"
FG_DIM = "#707070"


def _fmt_tokens(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def _usage_pct_label(claude: dict) -> str:
    session_pct = claude["session"]["pct"]
    week_pct = claude["week"].get("pct", 0.0)
    session_prefix = "" if claude["session"].get("source") == "claude" else "L"
    week_prefix = "" if claude["week"].get("source") == "claude" else "L"
    return f"S{session_prefix}{session_pct:.0f} W{week_prefix}{week_pct:.0f}"


def _get_taskbar_rect() -> ctypes.wintypes.RECT:
    hwnd = user32.FindWindowW(TASKBAR_CLASS, None)
    rect = ctypes.wintypes.RECT()
    if hwnd:
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
    else:
        rect.left = 0
        rect.top = user32.GetSystemMetrics(1) - 40
        rect.right = user32.GetSystemMetrics(0)
        rect.bottom = user32.GetSystemMetrics(1)
    return rect


def _load_pos() -> int | None:
    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        x = data.get("x")
        return x if isinstance(x, int) else None
    except (OSError, json.JSONDecodeError):
        return None


def _save_pos(x: int):
    try:
        tmp = CONFIG_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"x": x}), encoding="utf-8")
        tmp.replace(CONFIG_FILE)
    except OSError:
        pass


class OverlayWidget:
    W = 132

    def __init__(self, on_quit: Callable[[], None] | None = None):
        self._on_quit_cb = on_quit
        self._refresh_cb: Callable[[], None] | None = None
        self._drag_start_x = 0

        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=BG)
        self.root.attributes("-alpha", 0.92)

        self._build_ui()
        self.root.update_idletasks()
        self._apply_window_styles()
        self._position()
        self._bind_events()

    def _apply_window_styles(self):
        # EN: Keep the overlay out of Alt-Tab while staying above the taskbar.
        # ES: Oculta el widget de Alt-Tab y lo mantiene sobre la barra de tareas.
        hwnd = self.root.winfo_id()
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(
            hwnd,
            GWL_EXSTYLE,
            (style | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW,
        )
        user32.SetWindowPos(
            hwnd,
            HWND_TOPMOST,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
        )

    def _build_ui(self):
        frame = tk.Frame(self.root, bg=BG, padx=8, pady=0)
        frame.place(relx=0, rely=0.5, relwidth=1, anchor="w")

        top = tk.Frame(frame, bg=BG)
        top.pack(fill="x")

        self._lbl_title = tk.Label(
            top, text="CC", font=("Segoe UI", 8, "bold"), bg=BG, fg=FG_WHITE, anchor="w"
        )
        self._lbl_title.pack(side="left")

        self._lbl_usage = tk.Label(
            top, text=" 0", font=("Segoe UI", 8), bg=BG, fg=FG_ORANGE, anchor="w"
        )
        self._lbl_usage.pack(side="left")

        self._all_widgets = [self.root, frame, top, self._lbl_title, self._lbl_usage]

    def _position(self):
        tb = _get_taskbar_rect()
        h = tb.bottom - tb.top
        y = tb.top
        x = _load_pos()
        if x is None:
            # EN: Default position leaves room for the Windows start button area.
            # ES: La posicion inicial deja espacio para el area de inicio de Windows.
            x = 160
        x = max(0, min(x, tb.right - self.W))
        self.root.geometry(f"{self.W}x{h}+{x}+{y}")
        self.root.lift()
        self._apply_window_styles()

    def _bind_events(self):
        for w in self._all_widgets:
            w.bind("<ButtonPress-1>", self._drag_start)
            w.bind("<B1-Motion>", self._drag_move)
            w.bind("<ButtonRelease-1>", self._drag_end)
            w.bind("<Button-3>", self._show_menu)

        self._menu = tk.Menu(self.root, tearoff=0)
        self._menu.add_command(label="Refresh", command=self._request_refresh)
        self._menu.add_separator()
        self._menu.add_command(label="Quit", command=self._quit)

    def _drag_start(self, event):
        self._drag_start_x = event.x_root - self.root.winfo_x()

    def _drag_move(self, event):
        tb = _get_taskbar_rect()
        new_x = event.x_root - self._drag_start_x
        new_x = max(0, min(new_x, tb.right - self.W))
        self.root.geometry(f"+{new_x}+{tb.top}")

    def _drag_end(self, event):
        _save_pos(self.root.winfo_x())

    def _show_menu(self, event):
        self._menu.tk_popup(event.x_root, event.y_root)

    def _request_refresh(self):
        if self._refresh_cb:
            self._refresh_cb()

    def _quit(self):
        if self._on_quit_cb:
            self._on_quit_cb()
        self.root.quit()

    def set_refresh_callback(self, cb: Callable[[], None]):
        self._refresh_cb = cb

    def update(self, claude: dict):
        usage = _usage_pct_label(claude)
        cc_active = claude["active"]

        self._lbl_usage.config(text=f" {usage}", fg=FG_ORANGE if cc_active else FG_DIM)
        self._lbl_title.config(fg=FG_WHITE if cc_active else FG_GRAY)

    def schedule_update(self, delay_ms: int, fn):
        self.root.after(delay_ms, fn)

    def run(self):
        self.root.mainloop()
