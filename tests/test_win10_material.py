"""Win10 材质分支与 rin_ui.json 恢复（不依赖真实 DWM）。"""

from __future__ import annotations

import json
from pathlib import Path

from rin_launcher import main


def test_window_backdrop_by_role(monkeypatch):
    launcher = object.__new__(main.Launcher)
    launcher.compact = object()
    other = object()

    monkeypatch.setattr(main, "is_win11", lambda: False)
    # Win10 上**任何**窗口都不铺系统材质，启动台也不例外。
    # Acrylic 由 DWM 单独合成、不遵守 SetWindowRgn，圆角和材质没法同时成立；
    # 1.2.10 起选圆角。这里对 compact 也断言 none：它曾经是 acrylic，导致
    # 每次 show_compact() 都把刚降级的材质重新铺回去。
    assert main.Launcher._window_backdrop(launcher, launcher.compact) == "none"
    assert main.Launcher._window_backdrop(launcher, other) == "none"

    monkeypatch.setattr(main, "is_win11", lambda: True)
    # Win11：启动台仍走 Acrylic（置底挂件用云母会变成实色灰），其它窗口云母。
    assert main.Launcher._window_backdrop(launcher, launcher.compact) == "acrylic"
    assert main.Launcher._window_backdrop(launcher, other) == "mica"


def test_disable_dwm_frame_is_a_noop_off_windows(monkeypatch):
    """非 Windows 上必须安静返回 False，不能抛异常。"""
    from rin_launcher import effects

    monkeypatch.setattr(effects.sys, "platform", "linux")
    assert effects.disable_dwm_frame(object()) is False


def test_disable_dwm_frame_tolerates_missing_handle(monkeypatch):
    from rin_launcher import effects

    class _NoHandle:
        def winId(self):
            raise RuntimeError("window destroyed")

    assert effects.disable_dwm_frame(_NoHandle()) is False


def test_corrupt_rinui_json_restored_from_backup(tmp_path: Path, monkeypatch):
    config = tmp_path / "rin_ui.json"
    config.write_text("{ definitely broken", encoding="utf-8")
    (tmp_path / "rin_ui.json.bak").write_text(
        json.dumps({"theme": {"current_theme": "Dark"}, "backdrop_effect": "mica"}),
        encoding="utf-8")
    monkeypatch.setattr(
        main.Launcher, "_rinui_config_path", classmethod(lambda cls: config))
    monkeypatch.setattr(main, "init_config", lambda: None)

    main.Launcher._prepare_rinui_config()

    data = json.loads(config.read_text(encoding="utf-8"))
    assert data["theme"]["current_theme"] == "Dark"
    assert list(tmp_path.glob("rin_ui.json.corrupt-*")), "坏文件应被保留"


def test_corrupt_rinui_json_without_backup_is_removed(tmp_path: Path, monkeypatch):
    config = tmp_path / "rin_ui.json"
    config.write_text("{ broken", encoding="utf-8")
    monkeypatch.setattr(
        main.Launcher, "_rinui_config_path", classmethod(lambda cls: config))
    monkeypatch.setattr(main, "init_config", lambda: None)

    main.Launcher._prepare_rinui_config()

    assert not config.exists()
    assert list(tmp_path.glob("rin_ui.json.corrupt-*"))
