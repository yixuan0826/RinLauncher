"""更新器与备份：版本解析、安装脚本、Release 列表与自动备份策略。"""

import ast
import codecs
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

import rin_launcher.config_manager as cm
from rin_launcher import __version__, powershell
from rin_launcher.updater import UpdateManager, pick_channel_release
from rin_launcher.updater_release import (
    clean_release_notes,
    parse_release_notes,
    parse_releases,
    release_label,
    version_key,
)

ROOT = Path(__file__).resolve().parent.parent


def test_version_key_orders_prereleases_and_releases():
    assert version_key("v1.2.3") == version_key("1.2.3")
    assert version_key("v.1.1.2") == version_key("1.1.2")
    assert version_key("v2") == version_key("2.0.0")
    assert version_key("") < version_key("0.0.1")
    # 稳定版高于同号预发布：1.3.0-pre 必须能升到 1.3.0。
    assert version_key("1.3.0") > version_key("1.3.0-pre")
    assert version_key("1.3.0") > version_key("1.3.0-beta.1")
    # 老版本里的 beta.1 不能被当成比正式版更大的版本。
    assert version_key("1.2.3") > version_key("1.2.3-beta.1")
    # 预发布内部按段比较：alpha < beta；beta.1 < beta.2；beta < beta.1。
    assert version_key("1.2.3-beta.1") > version_key("1.2.3-alpha.9")
    assert version_key("1.2.3-beta.2") > version_key("1.2.3-beta.1")
    assert version_key("1.2.3-beta.1") > version_key("1.2.3-beta")
    # 数字段低于字母段。
    assert version_key("1.2.3-1") < version_key("1.2.3-alpha")
    # Release 列表按新到旧排序时，同号正式版排在预发布前面。
    releases = parse_releases([
        {"tag_name": "v1.3.0-pre", "assets": [], "published_at": "2026-12-01"},
        {"tag_name": "v1.3.0", "assets": [], "published_at": "2026-12-02"},
        {"tag_name": "v1.2.3-beta.1", "assets": [], "published_at": "2026-11-01"},
        {"tag_name": "v1.2.3", "assets": [], "published_at": "2026-11-02"},
    ])
    assert [item["version"] for item in releases] == [
        "1.3.0", "1.3.0-pre", "1.2.3", "1.2.3-beta.1"]


def test_release_notes_are_sanitized_for_markdown():
    body = "<!-- generated -->\n## 更新\n- 修复<br>问题\n"
    notes = clean_release_notes(body)
    assert "<!--" not in notes
    assert "<br>" not in notes
    assert notes.startswith("## 更新")
    assert "修复\n问题" in notes
    assert clean_release_notes(None) == ""


def test_parse_release_notes_builds_blocks():
    body = "\n".join([
        "# v1.1.0 更新说明",
        "",
        "正文里有 **加粗**、`code` 和 [链接](https://example.com)。",
        "",
        "## 新增",
        "- 第一项",
        "- 第二项",
        "",
        "1. 有序一",
        "2. 有序二",
        "",
        "> 引用",
        "",
        "```powershell",
        "RinLauncher.exe --version",
        "```",
        "",
        "---",
    ])
    blocks = parse_release_notes(body)
    assert [block["kind"] for block in blocks] == [
        "heading", "paragraph", "heading", "bullet", "bullet",
        "ordered", "ordered", "quote", "code", "rule",
    ]
    assert blocks[0]["level"] == 1
    assert blocks[2]["level"] == 2
    assert "<b>加粗</b>" in blocks[1]["html"]
    assert "<code>code</code>" in blocks[1]["html"]
    assert '<a href="https://example.com">链接</a>' in blocks[1]["html"]
    assert blocks[5]["html"].startswith("1. ")
    assert "RinLauncher.exe --version" in blocks[8]["html"]


def test_parse_release_notes_escapes_html():
    blocks = parse_release_notes("<script>alert(1)</script> & co")
    assert "<script>" not in blocks[0]["html"]
    assert "&lt;script&gt;" in blocks[0]["html"]


def test_parse_release_notes_handles_empty_body():
    assert parse_release_notes("") == []


def test_install_script_preserves_data():
    script = UpdateManager._install_script()
    assert "data" in script
    assert "Copy-Item" in script
    assert "Start-Process" in script
    # 回滚机制已下线：脚本不再打包 old.zip，也不再生成 backup-*。
    assert "old.zip" not in script
    assert "Compress-Archive" not in script
    assert "backup-" not in script
    # 安装成功后把这次用的 zip 落到安装目录的 repair.zip。
    assert "repair.zip" in script
    assert "RepairNext" in script
    script.encode("ascii")  # 脚本内容保持 ASCII，避开 PowerShell 的编码坑


def test_auto_backups_keep_latest_eight_and_manual_is_kept(qapp):
    with tempfile.TemporaryDirectory() as raw:
        manager = cm.ConfigManager(config_dir=Path(raw))
        for _ in range(10):
            manager._create_backup(manual=False, silent=True)
        manager._create_backup(manual=True, silent=True)

        info = manager.getBackupInfo()
        assert info["autoCount"] == cm.AUTO_BACKUP_KEEP
        assert info["manualCount"] == 1
        assert info["autoKeep"] == 8


def test_mirror_url_and_auto_selection(qapp, tmp_path):
    manager = cm.ConfigManager(config_dir=tmp_path)
    updater = UpdateManager(manager)
    try:
        updater.setMirror("ghfast")
        assert updater._mirror_url("https://github.com/a/b") == (
            "https://ghfast.top/https://github.com/a/b")
        updater.setMirror("github")
        assert updater._mirror_url("https://github.com/a/b") == "https://github.com/a/b"

        updater._apply_speed_results([
            {"name": "github", "label": "GitHub", "ms": 300, "ok": True},
            {"name": "ghfast", "label": "ghfast", "ms": 100, "ok": True},
            {"name": "ghproxy", "label": "ghproxy", "ms": -1, "ok": False},
        ])
        assert manager.getSettings()["updateMirror"] == "ghfast"
        assert updater.mirror == "ghfast"
    finally:
        manager.stopWatching()


def test_install_archive_rejects_zip_slip(qapp, tmp_path):
    import zipfile

    manager = cm.ConfigManager(config_dir=tmp_path)
    updater = UpdateManager(manager)
    errors: list[str] = []
    updater.notify.connect(lambda message, _severity: errors.append(message))
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("../evil.exe", "x")
    try:
        updater._install_archive(archive)
    finally:
        manager.stopWatching()
    assert any("非法路径" in message for message in errors), errors


# ----------------------------------------------------------------------
# Release 列表
# ----------------------------------------------------------------------
def _release_payload() -> list[dict]:
    return [
        {
            "tag_name": "v1.1.8-pre",
            "name": "1.1.8-pre",
            "prerelease": True,
            "published_at": "2026-10-27T12:36:00Z",
            "html_url": "https://example.com/1.1.8-pre",
            "body": "## 1.1.8-pre\n\n- 修复",
            "assets": [{
                "name": "RinLauncher.zip",
                "browser_download_url": "https://example.com/a.zip",
                "digest": "sha256:abc",
            }],
        },
        {
            "tag_name": "v1.1.7-pre",
            "name": "1.1.7-pre",
            "prerelease": True,
            "published_at": "2026-10-27T01:00:00Z",
            "html_url": "https://example.com/1.1.7-pre",
            "assets": [],
        },
        {"tag_name": "v1.1.9", "draft": True, "assets": []},
        {"tag_name": ""},
        "not-a-dict",
    ]


def test_parse_releases_skips_drafts_and_sorts_newest_first():
    items = parse_releases(_release_payload())
    assert [item["version"] for item in items] == ["1.1.8-pre", "1.1.7-pre"]
    first = items[0]
    assert first["downloadUrl"] == "https://example.com/a.zip"
    assert first["digest"] == "sha256:abc"
    assert first["prerelease"] is True
    assert first["published"] == "2026-10-27"
    assert first["current"] is False
    # 没有更新包的版本也要保留：界面会标出来，引导用户去 Release 页手动下载。
    assert items[1]["downloadUrl"] == ""


def test_parse_releases_marks_current_version():
    payload = [{"tag_name": f"v{__version__}", "assets": [], "published_at": "2026-10-28"}]
    assert parse_releases(payload)[0]["current"] is True


def test_release_asset_selection_ignores_setup():
    payload = [{
        "tag_name": "v1.3.0",
        "prerelease": False,
        "assets": [
            {"name": "RinLauncher-Setup-1.3.0.exe",
             "browser_download_url": "https://example.com/setup.exe"},
            {"name": "RinLauncher.zip",
             "browser_download_url": "https://example.com/portable.zip"},
        ],
    }]
    item = parse_releases(payload)[0]
    # 安装器资产不能抢走自更新入口；名字比较忽略大小写。
    assert item["assetName"] == "RinLauncher.zip"
    assert item["downloadUrl"] == "https://example.com/portable.zip"


def test_parse_releases_tolerates_garbage_and_limit():
    assert parse_releases(None) == []
    assert parse_releases({"message": "Not Found"}) == []
    many = [{"tag_name": f"v1.0.{index}"} for index in range(50)]
    assert len(parse_releases(many, limit=5)) == 5


def test_release_label_marks_current_and_missing_asset():
    label = release_label({"version": "1.1.8-pre", "current": True, "prerelease": True,
                           "published": "2026-10-27", "downloadUrl": ""})
    assert "v1.1.8-pre" in label
    assert "当前" in label
    assert "预发布" in label
    assert "无更新包" in label


def _zip_asset(name: str = "RinLauncher.zip") -> list[dict]:
    return [{"name": name, "browser_download_url": f"https://example.com/{name}"}]


def test_update_and_rollback_lists_are_separate(qapp, tmp_path):
    payload = [
        {"tag_name": "v99.0.0", "assets": _zip_asset()},
        {"tag_name": "v1.2.2", "assets": _zip_asset()},
        {"tag_name": "v1.2.1-pre", "prerelease": True, "assets": _zip_asset()},
    ]
    manager = cm.ConfigManager(config_dir=tmp_path)
    updater = UpdateManager(manager)
    try:
        updater._apply_releases(parse_releases(payload))
        # 顶部默认选中较新的更新，但回滚列表只收低于当前版本的 Release。
        assert updater.selectedRelease["version"] == "99.0.0"
        assert updater.canDownload is True
        assert [item["version"] for item in updater.rollbackReleases] == [
            "1.2.2", "1.2.1-pre"]
        assert updater.rollbackIndex == 0
        assert updater.rollbackRelease["version"] == "1.2.2"

        updater.selectRollback(1)
        assert updater.rollbackRelease["version"] == "1.2.1-pre"
        assert updater.selectedRelease["version"] == "99.0.0"
        assert updater.canDownloadRollback is True
    finally:
        manager.stopWatching()


def test_older_only_release_is_not_a_top_update(qapp, tmp_path):
    manager = cm.ConfigManager(config_dir=tmp_path)
    updater = UpdateManager(manager)
    try:
        updater._apply_releases(parse_releases(_release_payload()))
        assert updater.canDownload is False
        assert updater.rollbackLabels
        assert updater.rollbackRelease["version"] == "1.1.8-pre"
    finally:
        manager.stopWatching()


def test_selecting_release_updates_notes_and_url(qapp, tmp_path):
    manager = cm.ConfigManager(config_dir=tmp_path)
    updater = UpdateManager(manager)
    try:
        updater._apply_releases(parse_releases(_release_payload()))
        assert updater.selectedIndex == 0
        assert updater.selectedRelease["version"] == "1.1.8-pre"
        assert updater.releaseUrl.endswith("1.1.8-pre")

        updater.selectRelease(1)
        assert updater.selectedIndex == 1
        assert updater.selectedRelease["version"] == "1.1.7-pre"
        assert updater.releaseUrl.endswith("1.1.7-pre")
        # 选中的版本没有更新包，就不该允许下载
        assert updater.canDownload is False
    finally:
        manager.stopWatching()


# ----------------------------------------------------------------------
# 脚本落盘（1.1.6~1.1.8 的崩溃点）
# ----------------------------------------------------------------------
def test_write_script_does_not_use_dynamic_codec(tmp_path):
    path = tmp_path / "apply.ps1"
    powershell.write_script(path, "Write-Host '中文'\n")
    assert path.read_bytes().startswith(codecs.BOM_UTF8)
    assert powershell.read_text(path) == "Write-Host '中文'\n"


def test_no_utf8_sig_encoding_anywhere_in_package():
    """utf-8-sig 在冻结包里会抛 LookupError —— 源代码里不许再出现。"""
    offenders: list[str] = []
    for path in (ROOT / "rin_launcher").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            for keyword in node.keywords:
                if (keyword.arg == "encoding"
                        and isinstance(keyword.value, ast.Constant)
                        and keyword.value.value == "utf-8-sig"):
                    offenders.append(f"{path.name}:{node.lineno}")
    assert offenders == [], offenders


def test_old_zip_api_is_gone():
    assert not hasattr(UpdateManager, "rollbackUpdate")
    assert not hasattr(UpdateManager, "canRollback")
    assert not hasattr(cm.ConfigManager, "deleteOldVersion")


# ----------------------------------------------------------------------
# 真实安装脚本（只在 Windows 上跑）
# ----------------------------------------------------------------------
@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell 安装脚本只在 Windows 可用")
def test_install_script_replaces_files_and_reports_ok(tmp_path):
    target = tmp_path / "target"
    payload = tmp_path / "payload"
    logs = tmp_path / "logs"
    target.mkdir()
    payload.mkdir()
    logs.mkdir()

    # 旧版本
    (target / "RinLauncher.cmd").write_text("@echo old> marker.txt\r\n", encoding="ascii")
    (target / "keep.txt").write_text("old", encoding="ascii")
    (target / "data").mkdir()
    (target / "data" / "config.yaml").write_text("keep-me", encoding="ascii")
    # 新版本（payload 里的 data 不能被拷过去）
    (payload / "RinLauncher.cmd").write_text("@echo new> marker.txt\r\n", encoding="ascii")
    (payload / "keep.txt").write_text("new", encoding="ascii")
    (payload / "extra.txt").write_text("extra", encoding="ascii")
    (payload / "data").mkdir()
    (payload / "data" / "config.yaml").write_text("should-not-copy", encoding="ascii")
    repair_next = tmp_path / "repair-next.zip"
    repair_next.write_bytes(b"repair-package")

    result = logs / "update-apply.txt"
    script = powershell.write_script(tmp_path / "apply-update.ps1",
                                     UpdateManager._install_script())
    fake_pid = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.2)"])
    try:
        proc = powershell.spawn_hidden(script, [
            "-TargetPid", str(fake_pid.pid),
            "-Payload", str(payload),
            "-Target", str(target),
            "-Exe", "RinLauncher.cmd",
            "-LogFile", str(result),
            "-RepairNext", str(repair_next),
        ])
        assert proc.wait(timeout=90) == 0
    finally:
        fake_pid.wait(timeout=30)

    assert (target / "extra.txt").read_text(encoding="ascii") == "extra"
    assert (target / "keep.txt").read_text(encoding="ascii") == "new"
    # 数据目录永远不跟随更新包覆盖
    assert (target / "data" / "config.yaml").read_text(encoding="ascii") == "keep-me"
    # 不再生成 old.zip / backup-*；这次用的 zip 变成唯一一份 repair.zip。
    assert not (target / "old.zip").exists()
    assert not list(target.glob("backup-*"))
    assert (target / "repair.zip").read_bytes() == b"repair-package"
    assert not repair_next.exists()

    text = powershell.read_text(result)
    assert "copied" in text
    assert "OK" in text

    # 新程序被拉起来了（.cmd 会在工作目录里写 marker.txt）。文件先出现、
    # 内容后写完，所以等到内容也出来再断言，避免竞态。
    marker = target / "marker.txt"
    marker_text = ""
    for _ in range(100):
        if marker.exists():
            marker_text = marker.read_text(encoding="ascii").strip()
            if marker_text:
                break
        time.sleep(0.1)
    assert marker_text == "new"


# ----------------------------------------------------------------------
# 上次安装结果回显 / 遗留清理
# ----------------------------------------------------------------------
def test_startup_reports_last_failed_install(qapp, tmp_path):
    manager = cm.ConfigManager(config_dir=tmp_path)
    result = manager.log_dir / "update-apply.txt"
    result.write_bytes(codecs.BOM_UTF8 + b"start\ncopy-retry 1\nFAIL files still locked\n")

    updater = UpdateManager(manager)
    assert "上次更新失败" in updater.lastError
    assert "files still locked" in updater.lastError
    # 读过的结果会改名归档，避免每次启动重复提示
    assert not result.exists()
    assert list(manager.log_dir.glob("update-apply-*.txt"))
    assert "上次更新失败" in updater.takeStartupNote()
    assert updater.takeStartupNote() == ""


def test_startup_cleans_legacy_update_residue(qapp, tmp_path):
    manager = cm.ConfigManager(config_dir=tmp_path)
    updates = manager.config_dir / "updates"
    (updates / "staging-1").mkdir(parents=True)
    (updates / "staging-1" / "a.bin").write_bytes(b"0")
    (updates / "rollback-123.zip").write_bytes(b"0")

    UpdateManager(manager)
    assert not (updates / "staging-1").exists()
    assert not (updates / "rollback-123.zip").exists()


def test_cleanup_removes_downloads_and_keeps_recovery_marker(qapp, tmp_path, monkeypatch):
    import rin_launcher.updater as updater_module

    app_root = tmp_path / "app"
    app_root.mkdir()
    config_dir = tmp_path / "data"
    manager = cm.ConfigManager(config_dir=config_dir)
    updates = config_dir / "updates"
    updates.mkdir(parents=True, exist_ok=True)

    (app_root / "old.zip").write_bytes(b"0")
    for index, name in enumerate(("backup-old", "backup-mid", "backup-new")):
        folder = app_root / name
        folder.mkdir()
        (folder / "x.bin").write_bytes(b"0")
        os.utime(folder, (1000 + index, 1000 + index))
    (updates / "staging-1").mkdir()
    (updates / "RinLauncher-1.2.3.zip").write_bytes(b"0")
    (updates / "apply-update.ps1").write_text("old", encoding="ascii")
    marker = updates / "update-in-progress.json"
    marker.write_text("{}", encoding="utf-8")
    for index in range(1, 8):
        log = manager.log_dir / f"update-apply-{index}.txt"
        log.write_text("start", encoding="utf-8")
        os.utime(log, (1000 + index, 1000 + index))

    monkeypatch.setattr(updater_module.runtime, "app_dir", lambda: app_root)
    UpdateManager(manager)

    assert not (app_root / "old.zip").exists()
    assert not (updates / "staging-1").exists()
    assert not (updates / "RinLauncher-1.2.3.zip").exists()
    assert not (updates / "apply-update.ps1").exists()
    # 标记文件是恢复 / 回滚的依据，清理不能碰。
    assert marker.is_file()
    # backup-* 那套修复机制已整体下线：启动清理全部删掉。
    assert not list(app_root.glob("backup-*"))
    remaining = sorted(path.name for path in manager.log_dir.glob("update-apply-*.txt"))
    assert remaining == [f"update-apply-{index}.txt" for index in range(3, 8)]


# ----------------------------------------------------------------------
# 更新通道三档：stable / prerelease / all
# ----------------------------------------------------------------------
def _channel_items() -> list[dict]:
    return [
        {"version": "1.6.0-pre", "prerelease": True, "published": "2026-12-10"},
        {"version": "1.5.0", "prerelease": False, "published": "2026-12-05"},
        {"version": "1.4.0", "prerelease": False, "published": "2026-11-01"},
        {"version": "1.3.0", "prerelease": False, "published": "2026-10-01"},
    ]


def test_channel_stable_only_takes_formal_releases():
    item = pick_channel_release(_channel_items(), "stable")
    assert item["version"] == "1.5.0"


def test_channel_prerelease_only_takes_prereleases():
    """prerelease 不是「含正式版」：只取 prerelease == true 的那条。"""
    item = pick_channel_release(_channel_items(), "prerelease")
    assert item["version"] == "1.6.0-pre"


def test_channel_all_ignores_prerelease_and_uses_publish_time():
    items = [
        {"version": "1.6.0-pre", "prerelease": True, "published": "2026-11-01"},
        {"version": "1.5.0", "prerelease": False, "published": "2026-12-05"},
    ]
    assert pick_channel_release(items, "all")["version"] == "1.5.0"


def test_channel_returns_none_without_matching_release():
    assert pick_channel_release([], "stable") is None
    only_pre = [{"version": "1.6.0-pre", "prerelease": True, "published": ""}]
    assert pick_channel_release(only_pre, "stable") is None


def test_updater_channel_property_accepts_all(qapp, tmp_path):
    manager = cm.ConfigManager(config_dir=tmp_path, app_mode_root=tmp_path)
    updater = UpdateManager(manager)
    try:
        manager.config["settings"]["updateChannel"] = "all"
        assert updater.channel == "all"
        manager.config["settings"]["updateChannel"] = "nonsense"
        assert updater.channel == "stable"
    finally:
        manager.stopWatching()


def test_apply_releases_reminds_by_channel(qapp, tmp_path):
    payload = [
        {"tag_name": "v1.6.0-pre", "prerelease": True, "assets": _zip_asset(),
         "published_at": "2026-12-10"},
        {"tag_name": "v1.5.0", "prerelease": False, "assets": _zip_asset(),
         "published_at": "2026-12-05"},
    ]
    manager = cm.ConfigManager(config_dir=tmp_path, app_mode_root=tmp_path)
    try:
        manager.config["settings"]["updateChannel"] = "prerelease"
        updater = UpdateManager(manager)
        updater._apply_releases(parse_releases(payload))
        assert "1.6.0-pre" in updater.message
        manager.config["settings"]["updateChannel"] = "stable"
        updater._apply_releases(parse_releases(payload))
        assert "1.5.0" in updater.message
    finally:
        manager.stopWatching()


# ----------------------------------------------------------------------
# 自动更新四档：off / notify / download / install
# ----------------------------------------------------------------------
def _auto_updater(tmp_path, mode=None):
    manager = cm.ConfigManager(config_dir=tmp_path, app_mode_root=tmp_path)
    if mode is not None:
        manager.config["settings"]["autoUpdateMode"] = mode
    return manager, UpdateManager(manager)


def _pending_file(manager) -> Path:
    return manager.config_dir / "updates" / "pending-install.json"


def _archive(manager, version: str = "1.3.0") -> Path:
    archive = manager.config_dir / "updates" / f"RinLauncher-{version}.zip"
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.write_bytes(b"zip")
    return archive


def test_auto_check_property_follows_mode(qapp, tmp_path):
    manager, updater = _auto_updater(tmp_path)
    try:
        for mode, expected in (("off", False), ("notify", True),
                               ("download", True), ("install", True)):
            manager.config["settings"]["autoUpdateMode"] = mode
            assert updater.autoCheck is expected
    finally:
        manager.stopWatching()


def test_auto_update_mode_property_normalizes(qapp, tmp_path):
    manager, updater = _auto_updater(tmp_path)
    try:
        assert updater.autoUpdateMode == "notify"
        manager.config["settings"]["autoUpdateMode"] = "nonsense"
        assert updater.autoUpdateMode == "notify"
        manager.config["settings"]["autoUpdateMode"] = "install"
        assert updater.autoUpdateMode == "install"
    finally:
        manager.stopWatching()


def test_pending_install_roundtrip(qapp, tmp_path):
    manager, updater = _auto_updater(tmp_path)
    archive = _archive(manager)
    try:
        assert updater.pendingInstallVersion == ""
        assert updater._save_pending("1.3.0", archive, "sha256:abc")
        data = json.loads(_pending_file(manager).read_text(encoding="utf-8"))
        assert data["version"] == "1.3.0"
        assert data["archive"] == str(archive)
        assert data["digest"] == "sha256:abc"
        assert data["savedAt"]
        assert updater.pendingInstallVersion == "1.3.0"
        # 源码模式（未打包）不安装，pending 留给真正的安装包。
        assert updater.installPending() is False
        assert updater.pendingInstallVersion == "1.3.0"
        updater._clear_pending()
        assert updater.pendingInstallVersion == ""
        assert not _pending_file(manager).exists()
    finally:
        manager.stopWatching()


def test_pending_install_is_loaded_on_restart(qapp, tmp_path):
    manager, updater = _auto_updater(tmp_path)
    archive = _archive(manager)
    try:
        updater._save_pending("1.3.0", archive, "")
        again = UpdateManager(manager)
        assert again.pendingInstallVersion == "1.3.0"
    finally:
        manager.stopWatching()


def test_download_mode_saves_pending(qapp, tmp_path):
    manager, updater = _auto_updater(tmp_path, "download")
    archive = _archive(manager)
    try:
        updater._download_digest = "sha256:abc"
        updater._apply_download(True, str(archive), True, "1.3.0")
        assert updater.pendingInstallVersion == "1.3.0"
        assert "下次启动时安装" in updater.message
        data = json.loads(_pending_file(manager).read_text(encoding="utf-8"))
        assert data["digest"] == "sha256:abc"
        assert data["archive"] == str(archive)
    finally:
        manager.stopWatching()


def test_install_mode_starts_install_immediately(qapp, tmp_path, monkeypatch):
    manager, updater = _auto_updater(tmp_path, "install")
    archive = _archive(manager)
    calls: list[str] = []
    monkeypatch.setattr(updater, "installUpdate", lambda: calls.append("install"))
    try:
        updater._apply_download(True, str(archive), True, "1.3.0")
        assert calls == ["install"]
        # 立即安装不依赖 pending 文件。
        assert updater.pendingInstallVersion == ""
    finally:
        manager.stopWatching()


def test_notify_mode_does_not_save_pending(qapp, tmp_path):
    manager, updater = _auto_updater(tmp_path, "notify")
    archive = _archive(manager)
    try:
        updater._apply_download(True, str(archive), True, "1.3.0")
        assert updater.pendingInstallVersion == ""
        assert not _pending_file(manager).exists()
    finally:
        manager.stopWatching()


def test_broken_pending_file_is_ignored(qapp, tmp_path):
    manager = cm.ConfigManager(config_dir=tmp_path, app_mode_root=tmp_path)
    target = _pending_file(manager)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("{not json", encoding="utf-8")
    try:
        updater = UpdateManager(manager)
        assert updater.pendingInstallVersion == ""
    finally:
        manager.stopWatching()


def test_stage_repair_archive_keeps_single_copy(qapp, tmp_path):
    manager, updater = _auto_updater(tmp_path)
    archive = _archive(manager)
    try:
        staged = updater._stage_repair_archive(archive)
        assert staged == manager.config_dir / "updates" / "repair-next.zip"
        assert staged.read_bytes() == b"zip"
        # 每次更新覆盖旧的一份，只留一份。
        archive.write_bytes(b"new-build")
        updater._stage_repair_archive(archive)
        assert staged.read_bytes() == b"new-build"
    finally:
        manager.stopWatching()


# ----------------------------------------------------------------------
# 离线包确认短语（W3e）
# ----------------------------------------------------------------------
def test_risk_phrase_requires_exact_match():
    from rin_launcher.updater import RISK_PHRASE, matches_risk_phrase

    # 用户拍板的原文，一个字都不能改。
    assert RISK_PHRASE == "我确认执行并自担风险"
    assert matches_risk_phrase(RISK_PHRASE)
    # 只允许首尾空白：粘贴时多一个换行不算绕过。
    assert matches_risk_phrase(f"  {RISK_PHRASE}\n")
    # 包含 / 多一个字符 / 中间多空格都不通过。
    assert not matches_risk_phrase("请" + RISK_PHRASE)
    assert not matches_risk_phrase(RISK_PHRASE + "！")
    assert not matches_risk_phrase("我确认执行 并自担风险")
    assert not matches_risk_phrase("我确认执行并自担风险吗")
    assert not matches_risk_phrase("")


def test_risk_phrase_is_exposed_to_qml(qapp, tmp_path):
    manager, updater = _auto_updater(tmp_path)
    try:
        assert updater.riskPhrase == "我确认执行并自担风险"
    finally:
        manager.stopWatching()


def test_install_update_file_requires_frozen(qapp, tmp_path):
    manager, updater = _auto_updater(tmp_path)
    archive = _archive(manager)
    errors: list[str] = []
    updater.notify.connect(lambda message, _severity: errors.append(message))
    try:
        assert updater.installUpdateFile(str(archive)) is False
        assert any("源码模式" in message for message in errors)
    finally:
        manager.stopWatching()


def test_progress_uses_dedicated_signal(qapp, tmp_path):
    """下载进度只发 progressChanged，不去轰炸挂在 changed 上的整页绑定。"""
    manager, updater = _auto_updater(tmp_path)
    try:
        events = []
        updater.changed.connect(lambda: events.append("changed"))
        updater.progressChanged.connect(lambda: events.append("progress"))
        updater._apply_progress(0.5)
        assert abs(updater.progress - 0.5) < 1e-6
        assert events == ["progress"]
    finally:
        manager.stopWatching()


def test_set_channel_refuses_while_busy(qapp, tmp_path, monkeypatch):
    manager, updater = _auto_updater(tmp_path)
    try:
        calls = []
        notes = []
        monkeypatch.setattr(manager, "setUpdateChannel",
                            lambda channel: calls.append(channel) or True)
        updater.notify.connect(lambda msg, sev: notes.append((msg, sev)))
        updater._state = "downloading"
        updater.setChannel("prerelease")
        assert calls == []
        assert notes and "切换通道" in notes[0][0]
    finally:
        manager.stopWatching()


def test_pending_install_rejects_changed_archive(qapp, tmp_path, monkeypatch):
    """待安装包在重启期间被换掉时，按 pending 里的 sha256 重新校验并拒绝安装。"""
    import rin_launcher.updater as updater_module

    manager, updater = _auto_updater(tmp_path)
    archive = _archive(manager)
    try:
        updater._save_pending("1.3.0", archive, "sha256:" + "0" * 64)
        monkeypatch.setattr(updater_module.runtime, "is_frozen", lambda: True)
        installed = []
        monkeypatch.setattr(updater, "_install_archive",
                            lambda path: installed.append(path))
        assert updater.installPending() is False
        assert installed == []
        assert updater.pendingInstallVersion == ""
        assert not _pending_file(manager).exists()
    finally:
        manager.stopWatching()
