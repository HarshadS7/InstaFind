"""Install InstaFind on a clean machine, use it, and uninstall it.

Usage: uv run python scripts/smoke_install.py <installer.exe or .dmg>
Made for the CI machine. It refuses to run where InstaFind is already installed.
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import time
import urllib.error
from collections.abc import Callable
from pathlib import Path

from smoke_engine import Client

if sys.platform == "darwin":
    import smoke_macos as system
else:
    import smoke_windows as system


def wait[T](what: str, check: Callable[[], T], seconds: float = 60.0) -> T:
    started = time.monotonic()
    while time.monotonic() - started < seconds:
        if value := check():
            print(f"{what}: {time.monotonic() - started:.1f} s")
            return value
        time.sleep(0.25)
    log = system.LOG.read_text(errors="replace") if system.LOG.exists() else "(no engine log)"
    raise SystemExit(f"{what}: not within {seconds:.0f} s\n{log}")


def engine_url() -> str | None:
    log = system.LOG.read_text() if system.LOG.exists() else ""
    found = re.findall(r"http://127\.0\.0\.1:\d+", log)
    return found[-1] if found else None


def stopped(client: Client) -> bool:
    try:
        client.call("/status")
    except (urllib.error.URLError, ConnectionError):
        return True
    return False


def use(folder: Path) -> None:
    app = subprocess.Popen([system.APP])
    try:
        client = Client(wait("engine started", engine_url))
        wait("welcome window shown", system.bar_visible)
        client.check(folder)

        shown = system.bar_visible()
        system.press_hotkey()
        wait("hotkey toggles the window", lambda: system.bar_visible() != shown, 10)

        subprocess.run([system.APP], timeout=20, check=True)  # must hand over and end by itself
        wait("second launch shows the first copy", system.bar_visible, 10)
        if app.poll() is not None:
            raise SystemExit("the first copy stopped")
    finally:
        app.kill()
    wait("engine stops with the app", lambda: stopped(client), 20)


def main() -> None:
    if existing := [path for path in (system.INSTALLED, *system.DATA_DIRS) if path.exists()]:
        raise SystemExit(f"not a clean machine: {existing[0]} exists")
    system.install(Path(sys.argv[1]).resolve())
    wait("installed", system.APP.exists)
    with tempfile.TemporaryDirectory(prefix="instafind-install-") as tmp:
        use(Path(tmp) / "docs")
    system.uninstall()
    wait("uninstalled", lambda: not system.APP.exists())
    print("the installer works")


if __name__ == "__main__":
    main()
