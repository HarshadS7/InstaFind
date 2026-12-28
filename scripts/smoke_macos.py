"""The macOS half of smoke_install.py: installing, and looking at the app from outside."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

INSTALLED = Path("/Applications/InstaFind.app")
APP = INSTALLED / "Contents" / "MacOS" / "InstaFind"
LIBRARY = Path.home() / "Library"
LOGS = LIBRARY / "Logs" / "dev.instafind.app"
DATA_DIRS = (LIBRARY / "Application Support" / "dev.instafind.app", LOGS)
LOG = LOGS / "engine.log"

# The menu bar icon is a window too, so only a window as wide as the search bar counts.
BAR_VISIBLE = """
ObjC.import("CoreGraphics");
const windows = $.CGWindowListCopyWindowInfo($.kCGWindowListOptionOnScreenOnly, 0);
ObjC.deepUnwrap(ObjC.castRefToObject(windows)).some(
  (w) => w.kCGWindowOwnerName === "InstaFind" && w.kCGWindowBounds.Width >= 680
);"""
PRESS_HOTKEY = 'tell application "System Events" to key code 49 using {option down, shift down}'


def script(source: str, language: str = "AppleScript") -> str:
    command = ["osascript", "-l", language, "-e", source]
    return subprocess.run(command, timeout=30, check=True, stdout=subprocess.PIPE, text=True).stdout


def install(installer: Path) -> None:
    """Copy the app out of the disk image, as a user would by dragging it."""
    with tempfile.TemporaryDirectory(prefix="instafind-image-") as mount:
        attach = ["hdiutil", "attach", installer, "-nobrowse", "-readonly", "-mountpoint", mount]
        subprocess.run(attach, timeout=180, check=True)
        try:
            subprocess.run(["ditto", Path(mount) / INSTALLED.name, INSTALLED], check=True)
        finally:
            subprocess.run(["hdiutil", "detach", mount, "-force"], timeout=60, check=True)
    # A broken seal is what makes a downloaded app "damaged" instead of just unverified.
    subprocess.run(["codesign", "--verify", "--deep", "--strict", INSTALLED], check=True)


def uninstall() -> None:
    shutil.rmtree(INSTALLED)


def bar_visible() -> bool:
    return script(BAR_VISIBLE, "JavaScript").strip() == "true"


def press_hotkey() -> None:
    script(PRESS_HOTKEY)
