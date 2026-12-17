import sys
from dataclasses import dataclass

import pytest

from engine.index.power import WindowsConditions, heavy_work_allowed, system_conditions


@dataclass
class Fixed:
    ac: bool
    idle: float

    def on_ac_power(self):
        return self.ac

    def idle_seconds(self):
        return self.idle


@pytest.mark.parametrize(
    ("ac", "idle", "allowed"),
    [(True, 0, True), (False, 0, False), (False, 59, False), (False, 60, True)],
)
def test_heavy_work_allowed(ac, idle, allowed):
    assert heavy_work_allowed(Fixed(ac, idle), idle_after=60) is allowed


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 power APIs")
def test_windows_conditions_read_real_values():
    c = WindowsConditions()
    assert isinstance(c.on_ac_power(), bool)
    assert c.idle_seconds() >= 0
    assert isinstance(system_conditions(), WindowsConditions)
