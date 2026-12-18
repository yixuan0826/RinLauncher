"""工作集整理（rin_launcher.memory）的回归测试。"""

import ctypes
import sys

from rin_launcher import memory


def test_trim_working_set_returns_bool():
    assert isinstance(memory.trim_working_set(), bool)


def test_trim_working_set_noop_off_windows(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    assert memory.trim_working_set() is False


def test_trim_working_set_survives_win32_failure(monkeypatch):
    def boom(*_args, **_kwargs):
        raise OSError("no psapi")

    monkeypatch.setattr(ctypes, "WinDLL", boom)
    assert memory.trim_working_set() is False
