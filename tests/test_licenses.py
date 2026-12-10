"""关于 → 鸣谢页的四个许可证入口：本地文件必须真实存在且来自上游原文。

许可证内容不许自己编：RinLauncher 用仓库根 ``LICENSE``，RinUI 用 pip 包里
随包的 MIT 原文，LawnIcons 用仓库内已 vendor 的 Apache-2.0 原文，MiSans 用
字体目录里的授权声明。这几条都是「从哪抄」的锚点，抄错版本就等于改授权。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LICENSE_DIR = ROOT / "assets" / "licenses"

NAMES = (
    "LICENSE-RinLauncher.txt",
    "LICENSE-RinUI.txt",
    "LICENSE-LawnIcons.txt",
    "LICENSE-MiSans.txt",
)


def test_四个许可证文件都在且非空():
    for name in NAMES:
        path = LICENSE_DIR / name
        assert path.is_file(), f"{name} 不在 assets/licenses/ 下"
        assert path.stat().st_size > 0, f"{name} 是空文件"


def test_RinLauncher许可证就是仓库根的LICENSE():
    assert (LICENSE_DIR / "LICENSE-RinLauncher.txt").read_bytes() == (ROOT / "LICENSE").read_bytes()


def test_RinUI许可证是上游MIT原文():
    text = (LICENSE_DIR / "LICENSE-RinUI.txt").read_text(encoding="utf-8")
    assert text.startswith("MIT License")
    assert "RinLit" in text


def test_LawnIcons许可证是上游Apache2原文():
    text = (LICENSE_DIR / "LICENSE-LawnIcons.txt").read_text(encoding="utf-8")
    assert "Apache License" in text
    assert "Version 2.0" in text


def test_MiSans许可证搬到了新位置():
    text = (LICENSE_DIR / "LICENSE-MiSans.txt").read_text(encoding="utf-8")
    assert "MiSans" in text
    # 搬家而不是复制：字体目录别留副本，否则两份会各自漂移。
    assert not (ROOT / "assets" / "fonts" / "LICENSE-MiSans.txt").exists()


class _FakeDesktop:
    """替身：记下被打开的本地路径，不真的拉起系统程序。"""

    opened: list[str] = []

    @staticmethod
    def openUrl(url) -> bool:
        _FakeDesktop.opened.append(url.toLocalFile())
        return True


def _manager(qapp, tmp_path, monkeypatch):
    from rin_launcher import config_manager as cfg

    _FakeDesktop.opened = []
    monkeypatch.setattr(cfg, "QDesktopServices", _FakeDesktop)
    return cfg.ConfigManager(config_dir=tmp_path)


def test_openLicense四个名字都指向真实文件(qapp, tmp_path, monkeypatch):
    manager = _manager(qapp, tmp_path, monkeypatch)

    for name in ("rinlauncher", "rinui", "lawnicons", "misans"):
        _FakeDesktop.opened = []
        manager.openLicense(name)
        assert len(_FakeDesktop.opened) == 1, name
        target = Path(_FakeDesktop.opened[0])
        assert target.is_file(), f"{name} 指向的文件不存在：{target}"
        assert target.parent == LICENSE_DIR, name


def test_openLicense大小写不敏感(qapp, tmp_path, monkeypatch):
    manager = _manager(qapp, tmp_path, monkeypatch)

    manager.openLicense("RinUI")

    assert _FakeDesktop.opened[0].endswith("LICENSE-RinUI.txt")


def test_openLicense未知名字不抛也不打开(qapp, tmp_path, monkeypatch):
    manager = _manager(qapp, tmp_path, monkeypatch)

    manager.openLicense("nope")

    assert _FakeDesktop.opened == []
