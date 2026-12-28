"""The Windows half of smoke_install.py: installing, and looking at the app from outside."""

from __future__ import annotations

import ctypes
import os
import subprocess
from pathlib import Path

LOCAL = Path(os.environ["LOCALAPPDATA"])
INSTALLED = LOCAL / "InstaFind" / "InstaFind.exe"
APP = INSTALLED
DATA_DIRS = (LOCAL / "dev.instafind.app", Path(os.environ["APPDATA"]) / "dev.instafind.app")
LOG = DATA_DIRS[0] / "logs" / "engine.log"
HOTKEY = (0x12, 0x10, 0x20)  # Alt, Shift, Space
KEY_UP = 2


def install(installer: Path) -> None:
    subprocess.run([installer, "/S"], timeout=180, check=True)


def uninstall() -> None:
    subprocess.run([APP.parent / "uninstall.exe", "/S"], timeout=60, check=True)


def bar_visible() -> bool:
    user32 = ctypes.windll.user32
    return bool(user32.IsWindowVisible(user32.FindWindowW(None, "InstaFind")))


def press_hotkey() -> None:
    for key in HOTKEY:
        ctypes.windll.user32.keybd_event(key, 0, 0, 0)
    for key in reversed(HOTKEY):
        ctypes.windll.user32.keybd_event(key, 0, KEY_UP, 0)
