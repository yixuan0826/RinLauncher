"""升级前安装目录可写性检查：探针、canInstall 与 installUpdate 的前置拒绝。"""

import rin_launcher.config_manager as cm
import rin_launcher.runtime as runtime
import rin_launcher.updater as updater_module
from rin_launcher.updater import STATE_READY, UpdateManager


def test_app_dir_writable_true_for_writable_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(runtime, "app_dir", lambda: tmp_path)
    assert runtime.app_dir_writable() is True
    # 探针文件要删干净，不能在安装目录留垃圾。
    assert list(tmp_path.iterdir()) == []


def test_app_dir_writable_false_for_missing_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(runtime, "app_dir", lambda: tmp_path / "missing")
    assert runtime.app_dir_writable() is False


def test_app_dir_writable_is_cached(monkeypatch, tmp_path):
    """绑定每帧刷进度时不能反复写删探针文件；force=True 才重新探测。"""
    calls = []
    real_mkstemp = runtime.tempfile.mkstemp

    def counting_mkstemp(*args, **kwargs):
        calls.append(1)
        return real_mkstemp(*args, **kwargs)

    monkeypatch.setattr(runtime, "app_dir", lambda: tmp_path)
    monkeypatch.setattr(runtime.tempfile, "mkstemp", counting_mkstemp)
    monkeypatch.setattr(runtime, "_WRITABLE_CACHE", None)

    assert runtime.app_dir_writable() is True
    assert runtime.app_dir_writable() is True
    assert len(calls) == 1
    assert runtime.app_dir_writable(force=True) is True
    assert len(calls) == 2


def test_canInstall_requires_writable_install_dir(qapp, tmp_path, monkeypatch):
    manager = cm.ConfigManager(config_dir=tmp_path / "data")
    updater = UpdateManager(manager)
    archive = updater._archive_path("9.9.9")
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.write_bytes(b"zip")
    updater._downloaded_version = "9.9.9"
    updater._state = STATE_READY

    monkeypatch.setattr(updater_module.runtime, "is_frozen", lambda: True)
    monkeypatch.setattr(updater_module.runtime, "app_dir_writable", lambda: True)
    assert updater.canInstall is True
    assert updater.installDirWritable is True

    monkeypatch.setattr(updater_module.runtime, "app_dir_writable", lambda: False)
    assert updater.canInstall is False
    assert updater.installDirWritable is False


def test_install_update_refuses_when_install_dir_not_writable(qapp, tmp_path, monkeypatch):
    manager = cm.ConfigManager(config_dir=tmp_path / "data")
    updater = UpdateManager(manager)
    archive = updater._archive_path("9.9.9")
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.write_bytes(b"zip")
    updater._downloaded_version = "9.9.9"
    updater._state = STATE_READY

    monkeypatch.setattr(updater_module.runtime, "is_frozen", lambda: True)
    monkeypatch.setattr(updater_module.runtime, "app_dir_writable", lambda: False)
    updater.installUpdate()
    assert updater.lastError == "安装目录不可写，请把程序移到用户目录后重试"


def test_verify_scan_reports_unwritable_install_dir(qapp, tmp_path, monkeypatch):
    manager = cm.ConfigManager(config_dir=tmp_path / "data")
    updater = UpdateManager(manager)
    app_root = tmp_path / "app"
    app_root.mkdir()
    (app_root / "install-manifest.json").write_text('{"files": {}}', encoding="utf-8")

    monkeypatch.setattr(updater, "_app_root", lambda: app_root)
    monkeypatch.setattr(updater_module.runtime, "app_dir_writable", lambda: False)
    status, error = updater._verify_scan()
    assert "安装目录不可写" in status
    assert "安装目录不可写" in error
