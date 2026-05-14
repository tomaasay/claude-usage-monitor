import subprocess
import sys


def run_hidden(*popenargs, **kwargs):
    """Run a command without showing a console window on Windows."""
    if sys.platform == "win32":
        # EN: Background polling should not flash console windows.
        # ES: El sondeo en segundo plano no debe abrir ventanas de consola.
        kwargs.setdefault("creationflags", subprocess.CREATE_NO_WINDOW)
    return subprocess.run(*popenargs, **kwargs)
