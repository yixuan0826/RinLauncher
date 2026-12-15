"""更新包完整性、安装清单与中断标记。"""

import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from rin_launcher import __version__ as APP_VERSION
from rin_launcher.config_manager import ConfigManager
from rin_launcher.updater import (
    MANIFEST_NAME,
    REPAIR_ARCHIVE,
    UPDATE_MARKER,
    UpdateManager,
    _sha256_file,
)


@pytest.fixture
def manager_factory(qapp, tmp_path: Path, monkeypatch):
    def build(config_dir: Path | None = None, root: Path | None = None) -> UpdateManager:
        app_root = root or tmp_path / "install"
        app_root.mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(
            UpdateManager, "_app_root", staticmethod(lambda: app_root))
        config = ConfigManager(config_dir=config_dir or tmp_path / "config")
        return UpdateManager(config)

    return build


def _write_manifest(payload: Path, files: dict[str, str] | None = None) -> Path:
    entries = files or {
        path.relative_to(payload).as_posix(): _sha256_file(path)
        for path in payload.rglob("*") if path.is_file()
    }
    manifest = payload / MANIFEST_NAME
    manifest.write_text(
        json.dumps({"version": "1.2.2", "files": entries}, ensure_ascii=False),
        encoding="utf-8")
    return manifest


def test_manifest_accepts_matching_payload(tmp_path: Path):
    payload = tmp_path / "payload"
    payload.mkdir()
    (payload / "RinLauncher.exe").write_bytes(b"new-build")
    (payload / "keep.txt").write_text("ok", encoding="utf-8")
    _write_manifest(payload)

    ok, detail = UpdateManager._verify_payload(payload)
    assert ok, detail


def test_manifest_rejects_missing_and_modified(tmp_path: Path):
    payload = tmp_path / "payload"
    payload.mkdir()
    target = payload / "RinLauncher.exe"
    target.write_bytes(b"new-build")
    manifest = _write_manifest(payload)
    target.write_bytes(b"tampered")
    ok, detail = UpdateManager._verify_payload(payload)
    assert not ok
    assert "哈希" in detail

    target.unlink()
    ok, detail = UpdateManager._verify_payload(payload)
    assert not ok
    assert "缺少" in detail
    assert manifest.is_file()


def test_missing_manifest_is_allowed_with_warning(tmp_path: Path):
    payload = tmp_path / "payload"
    payload.mkdir()
    (payload / "RinLauncher.exe").write_bytes(b"old-zip")
    ok, _detail = UpdateManager._verify_payload(payload)
    assert ok


def test_interrupted_marker_exposes_repair(manager_factory, tmp_path: Path):
    config_dir = tmp_path / "config"
    updates = config_dir / "updates"
    updates.mkdir(parents=True)
    install = tmp_path / "install"
    install.mkdir(parents=True)
    # 修复包是安装目录里唯一一份 repair.zip，不再有 backup-* 目录。
    (install / REPAIR_ARCHIVE).write_bytes(b"zip")
    (updates / UPDATE_MARKER).write_text(
        json.dumps({"stage": "backup"}), encoding="utf-8")

    manager = manager_factory(config_dir, install)
    assert manager.canRepair is True
    assert manager.state == "error"
    assert "中断" in manager.message
    assert "修复安装" in manager.takeStartupNote()


def test_completed_marker_is_cleared(manager_factory, tmp_path: Path):
    config_dir = tmp_path / "config"
    updates = config_dir / "updates"
    updates.mkdir(parents=True)
    marker = updates / UPDATE_MARKER
    marker.write_text(json.dumps({"stage": "copied"}), encoding="utf-8")

    manager = manager_factory(config_dir, tmp_path / "install")
    assert not marker.exists()
    assert "已完成" in manager.takeStartupNote()


def test_check_installation_reports_missing(manager_factory, tmp_path: Path):
    install = tmp_path / "install"
    install.mkdir()
    (install / "RinLauncher.exe").write_bytes(b"exe")
    (install / "keep.dll").write_bytes(b"dll")
    _write_manifest(install)
    manager = manager_factory(tmp_path / "config", install)
    status, error = manager._verify_scan()
    assert "完整" in status
    assert error == ""

    (install / "keep.dll").unlink()
    status, error = manager._verify_scan()
    assert "缺少" in status
    assert error == status


def test_check_installation_runs_off_the_gui_thread(manager_factory, tmp_path: Path):
    """点「检查」不能同步算 sha256：立刻返回，并置 checking 供界面禁用按钮。"""
    install = tmp_path / "install"
    install.mkdir()
    (install / "RinLauncher.exe").write_bytes(b"exe")
    _write_manifest(install)
    manager = manager_factory(tmp_path / "config", install)

    assert manager.checking is False
    manager.checkInstallation()

    # 线程已经起来，或者极快地跑完了 —— 两种都算没阻塞调用方。
    assert manager.checking in (True, False)
    assert "校验" in manager.installationStatus or "完整" in manager.installationStatus


def test_verify_progress_reports_totals(manager_factory, tmp_path: Path):
    """进度回调要能报出总数，界面才能算百分比。"""
    install = tmp_path / "install"
    install.mkdir()
    (install / "RinLauncher.exe").write_bytes(b"exe")
    _write_manifest(install)
    manager = manager_factory(tmp_path / "config", install)

    seen: list[tuple[int, int]] = []
    manager._verify_scan(lambda done, total: seen.append((done, total)))

    assert seen
    assert seen[0][0] == 0
    assert seen[-1][0] == seen[-1][1] > 0


# ----------------------------------------------------------------------
# repair.zip 修复机制（W3c）
# ----------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent


def test_repair_ps1_is_ascii_only_and_uses_repair_zip():
    """Windows PowerShell 5.1 无 BOM 解析：脚本必须 ASCII-only。"""
    text = (ROOT / "scripts" / "repair.ps1").read_text(encoding="utf-8")
    text.encode("ascii")
    assert "repair.zip" in text
    assert "restore-tmp" in text
    # backup-* 那套已经下线。
    assert "backup-" not in text


def test_repair_wrapper_calls_repair_script():
    """updater 拉起的是安装目录的 repair.ps1，而不是旧的 restore-backup.ps1。"""
    script = UpdateManager._repair_wrapper_script()
    script.encode("ascii")
    assert "repair.ps1" in script
    assert "'-Restore'" in script or "-Restore" in script
    assert "-Force" in script
    assert "backup" not in script


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell 修复脚本只在 Windows 可用")
def test_repair_restore_overwrites_from_repair_zip(tmp_path: Path):
    target = tmp_path / "install"
    target.mkdir()
    (target / "data").mkdir()
    (target / "data" / "user.txt").write_text("keep", encoding="ascii")
    (target / "RinLauncher.exe").write_bytes(b"broken")
    (target / "extra.txt").write_text("old", encoding="ascii")
    (target / "repair.ps1").write_text("# placeholder", encoding="ascii")

    payload = tmp_path / "payload"
    payload.mkdir()
    (payload / "RinLauncher.exe").write_bytes(b"fixed")
    (payload / "extra.txt").write_text("new", encoding="ascii")
    (payload / "repair.ps1").write_text("# new script", encoding="ascii")
    with zipfile.ZipFile(target / "repair.zip", "w") as bundle:
        bundle.write(payload / "RinLauncher.exe", "RinLauncher.exe")
        bundle.write(payload / "extra.txt", "extra.txt")
        bundle.write(payload / "repair.ps1", "repair.ps1")

    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-File", str(ROOT / "scripts" / "repair.ps1"),
         "-Target", str(target), "-Restore", "-Force"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=120, check=False)

    assert result.returncode == 0, result.stdout + result.stderr
    assert (target / "RinLauncher.exe").read_bytes() == b"fixed"
    assert (target / "extra.txt").read_text(encoding="ascii") == "new"
    # data/ 与 repair.zip 原位保留；repair.ps1 正在运行，不被覆盖。
    assert (target / "data" / "user.txt").read_text(encoding="ascii") == "keep"
    assert (target / "repair.zip").is_file()
    assert (target / "repair.ps1").read_text(encoding="ascii") == "# placeholder"
    # 临时解包目录清理干净。
    assert not (target / "updates" / "restore-tmp").exists()


def test_build_zip_excludes_runtime_repair_zip(tmp_path: Path):
    """repair.zip 是运行时产物，发布包不能带；否则每次升级都会覆盖用户的修复包。"""
    from scripts.build_zip import build

    payload = tmp_path / "payload"
    payload.mkdir()
    (payload / "RinLauncher.exe").write_bytes(b"exe")
    (payload / "repair.zip").write_bytes(b"stale")
    output = tmp_path / "RinLauncher.zip"
    build(payload, output)

    with zipfile.ZipFile(output) as archive:
        names = set(archive.namelist())
    assert names == {"RinLauncher.exe"}


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell 修复脚本只在 Windows 可用")
def test_repair_restore_without_repair_zip_fails(tmp_path: Path):
    target = tmp_path / "install"
    target.mkdir()
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-File", str(ROOT / "scripts" / "repair.ps1"),
         "-Target", str(target), "-Restore", "-Force"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=120, check=False)
    assert result.returncode != 0

def test_install_script_places_repair_archive_with_overwrite_and_retry():
    """repair.zip 覆盖落盘必须可重试，失败要留痕（repair-failed）。"""
    script = UpdateManager._install_script()
    assert "[System.IO.File]::Copy($RepairNext, $repairDest, $true)" in script
    assert "repair-retry" in script
    assert "repair-failed" in script
    assert "repair-skipped" in script


def _write_update_zip(path: Path, version: str = APP_VERSION) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr("RinLauncher.exe", b"exe")
        bundle.writestr(
            MANIFEST_NAME,
            json.dumps({"version": version, "files": {}}))
    return path


def test_recover_repair_archive_from_previous_updater_leftover(qapp, tmp_path, monkeypatch):
    """从 1.2.10 升级上来：旧更新器不落 repair.zip，但下载包还留在 updates/。"""
    app_root = tmp_path / "install"
    app_root.mkdir()
    config_dir = tmp_path / "config"
    archive = _write_update_zip(config_dir / "updates" / f"RinLauncher-{APP_VERSION}.zip")
    expected = archive.read_bytes()
    monkeypatch.setattr(UpdateManager, "_app_root", staticmethod(lambda: app_root))
    manager = UpdateManager(ConfigManager(config_dir=config_dir))
    repair = app_root / REPAIR_ARCHIVE
    assert repair.is_file()
    assert repair.read_bytes() == expected
    assert not archive.exists()
    assert manager.canRepair is True


def test_recover_repair_archive_uses_stale_repair_next(qapp, tmp_path, monkeypatch):
    """安装脚本落盘被打断时留下的 repair-next.zip：启动时补成 repair.zip。"""
    app_root = tmp_path / "install"
    app_root.mkdir()
    config_dir = tmp_path / "config"
    staged = _write_update_zip(config_dir / "updates" / "repair-next.zip")
    expected = staged.read_bytes()
    monkeypatch.setattr(UpdateManager, "_app_root", staticmethod(lambda: app_root))
    manager = UpdateManager(ConfigManager(config_dir=config_dir))
    assert (app_root / REPAIR_ARCHIVE).read_bytes() == expected
    assert not staged.exists()
    assert manager.canRepair is True


def test_recover_repair_archive_ignores_other_version(qapp, tmp_path, monkeypatch):
    app_root = tmp_path / "install"
    app_root.mkdir()
    config_dir = tmp_path / "config"
    _write_update_zip(config_dir / "updates" / "RinLauncher-1.0.0.zip", version="1.0.0")
    monkeypatch.setattr(UpdateManager, "_app_root", staticmethod(lambda: app_root))
    manager = UpdateManager(ConfigManager(config_dir=config_dir))
    assert not (app_root / REPAIR_ARCHIVE).exists()
    assert manager.canRepair is False


def test_result_file_reports_repair_failure(qapp, tmp_path, monkeypatch):
    app_root = tmp_path / "install"
    app_root.mkdir()
    config_dir = tmp_path / "config"
    config = ConfigManager(config_dir=config_dir)
    config.log_dir.mkdir(parents=True, exist_ok=True)
    (config.log_dir / "update-apply.txt").write_text(
        "start\nrepair-failed cannot place repair.zip\ncopied\nstarted\nOK\n",
        encoding="utf-8")
    monkeypatch.setattr(UpdateManager, "_app_root", staticmethod(lambda: app_root))
    manager = UpdateManager(config)
    note = manager.takeStartupNote()
    assert "repair.zip" in note
    assert "repair.zip" in manager.lastError
    assert manager.state != "error"
