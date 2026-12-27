"""Install InstaFind on a clean Windows machine, use it, and uninstall it.

Usage: uv run python scripts/smoke_install.py <installer.exe>
Made for the CI machine. It refuses to run where InstaFind is already installed.
"""

from __future__ import annotations

import ctypes
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
from collections.abc import Callable
from pathlib import Path

from smoke_engine import Client

LOCAL = Path(os.environ["LOCALAPPDATA"])
APP = LOCAL / "InstaFind" / "InstaFind.exe"
DATA_DIRS = (LOCAL / "dev.instafind.app", Path(os.environ["APPDATA"]) / "dev.instafind.app")
LOG = DATA_DIRS[0] / "logs" / "engine.log"
HOTKEY = (0x12, 0x10, 0x20)  # Alt, Shift, Space
KEY_UP = 2


def wait[T](what: str, check: Callable[[], T], seconds: float = 60.0) -> T:
    started = time.monotonic()
    while time.monotonic() - started < seconds:
        if value := check():
            print(f"{what}: {time.monotonic() - started:.1f} s")
            return value
        time.sleep(0.25)
    log = LOG.read_text(errors="replace") if LOG.exists() else "(no engine log)"
    raise SystemExit(f"{what}: not within {seconds:.0f} s\n{log}")


def engine_url() -> str | None:
    found = re.findall(r"http://127\.0\.0\.1:\d+", LOG.read_text()) if LOG.exists() else []
    return found[-1] if found else None


def bar_visible() -> bool:
    user32 = ctypes.windll.user32
    return bool(user32.IsWindowVisible(user32.FindWindowW(None, "InstaFind")))


def press_hotkey() -> None:
    for key in HOTKEY:
        ctypes.windll.user32.keybd_event(key, 0, 0, 0)
    for key in reversed(HOTKEY):
        ctypes.windll.user32.keybd_event(key, 0, KEY_UP, 0)


def stopped(client: Client) -> bool:
    try:
        client.call("/status")
    except (urllib.error.URLError, ConnectionError):
        return True
    return False


def use(folder: Path) -> None:
    app = subprocess.Popen([APP])
    try:
        client = Client(wait("engine started", engine_url))
        wait("welcome window shown", bar_visible)
        client.check(folder)

        shown = bar_visible()
        press_hotkey()
        wait("hotkey toggles the window", lambda: bar_visible() != shown, 10)

        subprocess.run([APP], timeout=20, check=True)  # must hand over and end by itself
        wait("second launch shows the first copy", bar_visible, 10)
        if app.poll() is not None:
            raise SystemExit("the first copy stopped")
    finally:
        app.kill()
    wait("engine stops with the app", lambda: stopped(client), 20)


def main() -> None:
    if existing := [path for path in (APP, *DATA_DIRS) if path.exists()]:
        raise SystemExit(f"not a clean machine: {existing[0]} exists")
    subprocess.run([Path(sys.argv[1]).resolve(), "/S"], timeout=180, check=True)
    wait("installed", APP.exists)
    with tempfile.TemporaryDirectory(prefix="instafind-install-") as tmp:
        use(Path(tmp) / "docs")
    subprocess.run([APP.parent / "uninstall.exe", "/S"], timeout=60, check=True)
    wait("uninstalled", lambda: not APP.exists())
    print("the installer works")


if __name__ == "__main__":
    main()
