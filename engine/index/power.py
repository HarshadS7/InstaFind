"""Is now a good time for heavy background work? Plugged in, or nobody using the laptop."""

from __future__ import annotations

import ctypes
import sys
from typing import Protocol


class Conditions(Protocol):
    def on_ac_power(self) -> bool: ...

    def idle_seconds(self) -> float: ...


class _SystemPowerStatus(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", ctypes.c_ulong),
        ("BatteryFullLifeTime", ctypes.c_ulong),
    ]


class _LastInputInfo(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_ulong)]


_NO_BATTERY = 128  # BatteryFlag: desktop PC


class WindowsConditions:
    """Reads power and input state from Win32. Errors read as plugged in and busy."""

    def on_ac_power(self) -> bool:
        status = _SystemPowerStatus()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
            return True
        return status.ACLineStatus == 1 or status.BatteryFlag == _NO_BATTERY

    def idle_seconds(self) -> float:
        info = _LastInputInfo(cbSize=ctypes.sizeof(_LastInputInfo))
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return 0.0
        now = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
        return ((now - info.dwTime) & 0xFFFFFFFF) / 1000.0  # tick count wraps every 49.7 days


class AlwaysReady:
    """For platforms without detection: plugged in, never idle."""

    def on_ac_power(self) -> bool:
        return True

    def idle_seconds(self) -> float:
        return 0.0


def system_conditions() -> Conditions:
    return WindowsConditions() if sys.platform == "win32" else AlwaysReady()


def heavy_work_allowed(conditions: Conditions, idle_after: float) -> bool:
    """Plugged in, or on battery with no keyboard/mouse input for `idle_after` seconds."""
    return conditions.on_ac_power() or conditions.idle_seconds() >= idle_after
