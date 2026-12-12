"""托盘：右键双路径、去重时间窗、诊断字段与 QML 桥。

托盘本体需要真实任务栏，测试里跑不了，所以这里只覆盖能脱离系统验证的部分：
reason 名字映射、提权探测的降级、``describe_tray_support`` 的键集合、
右键去重时间窗，以及 ``TrayMenuBridge`` 能否把坐标原样送进 QML。
"""

from __future__ import annotations

from PySide6.QtWidgets import QSystemTrayIcon

from rin_launcher import tray


def test_reason_names_cover_all_activation_reasons():
    for reason in (
        QSystemTrayIcon.Trigger,
        QSystemTrayIcon.DoubleClick,
        QSystemTrayIcon.Context,
        QSystemTrayIcon.MiddleClick,
    ):
        assert reason in tray._REASON_NAMES, f"{reason!r} 缺日志名字"


def test_is_elevated_is_false_off_windows(monkeypatch):
    monkeypatch.setattr(tray.sys, "platform", "linux")
    assert tray._is_elevated() is False


def test_describe_tray_support_has_required_keys(qapp):
    info = tray.describe_tray_support()
    assert set(info) >= {"available", "supportsMessages", "elevated"}
    assert isinstance(info["available"], bool)
    assert isinstance(info["supportsMessages"], bool)


def test_diagnostics_reports_started_state(qapp, tmp_path):
    icon = tray.TrayIcon(tmp_path / "missing.png")
    info = icon.diagnostics()
    assert info["started"] is False
    assert "available" in info


def test_start_returns_false_without_system_tray(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(
        tray.QSystemTrayIcon, "isSystemTrayAvailable",
        staticmethod(lambda: False))
    icon = tray.TrayIcon(tmp_path / "icon.png")
    assert icon.start() is False
    assert icon.started is False
    # 没起来时 stop() 必须是安全的空操作。
    icon.stop()


def test_context_menu_dedupes_within_window(qapp, tmp_path):
    icon = tray.TrayIcon(tmp_path / "missing.png")
    seen: list[tuple[int, int]] = []
    icon.contextMenuRequested.connect(lambda x, y: seen.append((x, y)))

    icon._emit_context_menu()
    icon._emit_context_menu()
    assert len(seen) == 1, "activated 与 aboutToShow 同时到达时只该弹一次"

    # 时间窗过去后允许再次弹出。
    icon._last_context_at -= tray._CONTEXT_DEDUPE_SECONDS * 2
    icon._emit_context_menu()
    assert len(seen) == 2


def test_tray_bridge_forwards_coordinates(qapp):
    """main.TrayMenuBridge 是 invokeMethod 的替代品，必须原样转发坐标。"""
    from rin_launcher.main import TrayMenuBridge

    bridge = TrayMenuBridge()
    seen: list[tuple[int, int]] = []
    bridge.showMenu.connect(lambda x, y: seen.append((x, y)))
    bridge.showMenu.emit(123, 456)
    bridge.showMenu.emit(-1, 0)
    assert seen == [(123, 456), (-1, 0)]
