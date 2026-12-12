"""关于 → 鸣谢页的四个许可证入口：本地文件必须真实存在且来自上游原文。

许可证内容不许自己编：RinLauncher 用仓库根 ``LICENSE``，RinUI 用 pip 包里
随包的 MIT 原文，LawnIcons 用仓库内已 vendor 的 Apache-2.0 原文，MiSans 用
官方发布的《MiSans 字体知识产权许可协议》PDF。这几条都是「从哪抄」的锚点，
抄错版本就等于改授权。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LICENSE_DIR = ROOT / "assets" / "licenses"

NAMES = (
    "LICENSE-RinLauncher.txt",
    "LICENSE-RinUI.txt",
    "LICENSE-LawnIcons.txt",
    "LICENSE-MiSans.pdf",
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


def test_MiSans许可证是官方PDF():
    path = LICENSE_DIR / "LICENSE-MiSans.pdf"
    assert path.is_file(), "MiSans 许可证应为官方 PDF"
    assert path.suffix.lower() == ".pdf", f"MiSans 许可证后缀不对：{path.name}"
    # 官方 PDF 自带文件头；读到别的说明拿错了文件。
    assert path.read_bytes().startswith(b"%PDF-"), "MiSans 许可证不是有效的 PDF"
    # 旧版随包的是纯文本声明；换成官方 PDF 后不能再留副本，否则两份会各自漂移。
    assert not (LICENSE_DIR / "LICENSE-MiSans.txt").exists(), "旧的 MiSans 文本许可证还留着"
    assert not (ROOT / "assets" / "fonts" / "LICENSE-MiSans.txt").exists()


def test_LICENSE_FILES的misans指向PDF():
    from rin_launcher.config_manager import LICENSE_FILES

    assert LICENSE_FILES["misans"] == "LICENSE-MiSans.pdf"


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
