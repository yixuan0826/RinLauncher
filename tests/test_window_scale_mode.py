"""启动台缩放的来源开关。

``custom``（默认）用 ``windowScale`` 的 0.8～1.4；``system`` 表示固定 1.0、只
跟随 Windows DPI。QML 侧按这个键决定缩放来源，写坏了必须落回 ``custom``，
否则窗口会用一个不存在的模式去算尺寸。
"""

from __future__ import annotations

from pathlib import Path

import yaml

from rin_launcher.config_manager import ConfigManager
from rin_launcher.config_schema import DEFAULT_SETTINGS


def _write_config(tmp_path: Path, settings: dict) -> None:
    (tmp_path / "config.yaml").write_text(
        yaml.safe_dump({
            "version": 3,
            "launcher": {"slots": [], "storagePath": ""},
            "settings": settings,
        }, allow_unicode=True),
        encoding="utf-8")


def test_默认是自定义缩放():
    assert DEFAULT_SETTINGS["windowScaleMode"] == "custom"


def test_system模式被保留(qapp, tmp_path):
    _write_config(tmp_path, {"windowScaleMode": "system"})

    manager = ConfigManager(config_dir=tmp_path)

    assert manager.config["settings"]["windowScaleMode"] == "system"


def test_写坏的值兜底成custom(qapp, tmp_path):
    _write_config(tmp_path, {"windowScaleMode": "跟随系统"})

    manager = ConfigManager(config_dir=tmp_path)

    assert manager.config["settings"]["windowScaleMode"] == "custom"


def test_非字符串脏值也兜底(qapp, tmp_path):
    _write_config(tmp_path, {"windowScaleMode": 42})

    manager = ConfigManager(config_dir=tmp_path)

    assert manager.config["settings"]["windowScaleMode"] == "custom"


def test_getSettings带出缩放模式(qapp, tmp_path):
    manager = ConfigManager(config_dir=tmp_path)

    settings = manager.getSettings()

    assert settings["windowScaleMode"] == "custom"
