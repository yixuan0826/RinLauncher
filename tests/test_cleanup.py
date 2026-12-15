"""可清理文件扫描与删除（不启 Qt）。"""

from pathlib import Path

from rin_launcher import cleanup


def _touch(path: Path, size: int = 0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    return path


def _sample(tmp_path: Path) -> tuple[Path, Path]:
    app_root = tmp_path / "app"
    config = tmp_path / "data"
    app_root.mkdir()
    config.mkdir()
    _touch(app_root / "_internal" / "a.bin", 10)
    _touch(app_root / "backup-20260101" / "b.bin", 5)
    _touch(app_root / "old.zip", 3)
    _touch(config / "updates" / "staging-1" / "c.bin", 7)
    _touch(config / "updates" / "rollback-1.zip", 2)
    _touch(config / "updates" / "RinLauncher-1.2.3.zip", 4)
    _touch(config / "updates" / "apply-update.ps1", 1)
    _touch(config / "updates" / "restore-backup.ps1", 1)
    _touch(config / "updates" / "repair-next.zip", 6)
    _touch(config / "thumbnails" / "t.png", 8)
    return app_root, config


def test_scan_finds_each_kind_and_sums_bytes(tmp_path):
    app_root, config = _sample(tmp_path)
    info = cleanup.scan(app_root, config)

    assert set(item["kind"] for item in info["items"]) == {
        "legacy", "backup", "update", "thumb"}
    # repair-next.zip 是更新器管理的修复包源，不归 autoclean 管。
    assert info["bytes"] == 10 + 5 + 3 + 7 + 2 + 4 + 1 + 1 + 8
    names = {item["name"] for item in info["items"]}
    assert "repair-next.zip" not in names
    assert (config / "updates" / "repair-next.zip").is_file()
    for item in info["items"]:
        assert item["name"]
        assert Path(item["path"]).is_absolute()
        assert isinstance(item["bytes"], int)


def test_scan_missing_paths_is_empty(tmp_path):
    info = cleanup.scan(tmp_path / "nope", tmp_path / "also-nope")
    assert info == {"items": [], "bytes": 0}


def test_scan_counts_nested_directory_bytes(tmp_path):
    app_root = tmp_path / "app"
    nested = app_root / "backup-1" / "deep"
    _touch(nested / "one.bin", 4)
    _touch(nested / "two.bin", 6)
    info = cleanup.scan(app_root, tmp_path / "data")
    assert info["bytes"] == 10
    assert [item["kind"] for item in info["items"]] == ["backup"]


def test_run_removes_items_and_reports_freed(tmp_path):
    file = _touch(tmp_path / "old.zip", 5)
    folder = tmp_path / "staging-1"
    _touch(folder / "a.bin", 3)
    items = [
        {"name": "old.zip", "path": str(file), "bytes": 5, "kind": "legacy"},
        {"name": "staging-1", "path": str(folder), "bytes": 3, "kind": "update"},
    ]

    result = cleanup.run(items)

    assert result["freed"] == 8
    assert set(result["removed"]) == {"old.zip", "staging-1"}
    assert result["failed"] == []
    assert not file.exists()
    assert not folder.exists()


def test_run_swallows_errors_and_keeps_going(tmp_path):
    good = _touch(tmp_path / "old.zip", 2)
    items = [
        {"name": "old.zip", "path": str(good), "bytes": 2, "kind": "legacy"},
        {"name": "absent", "path": str(tmp_path / "absent"), "bytes": 9, "kind": "update"},
    ]

    result = cleanup.run(items)

    # 删不掉的记 failed，绝不抛异常；删成功的照常计释放字节。
    assert result["freed"] == 2
    assert result["removed"] == ["old.zip"]
    assert result["failed"] == ["absent"]


def test_run_ignores_empty_payload():
    assert cleanup.run([]) == {"freed": 0, "removed": [], "failed": []}


def test_scan_after_run_is_clean(tmp_path):
    app_root, config = _sample(tmp_path)
    info = cleanup.scan(app_root, config)
    result = cleanup.run(info["items"])
    assert result["failed"] == []
    assert cleanup.scan(app_root, config) == {"items": [], "bytes": 0}
    # 清理不能顺手把修复包源删掉（1.2.11 的 autoclean 就误删过它）。
    assert (config / "updates" / "repair-next.zip").is_file()


def test_cleanup_module_does_not_import_qt():
    source = Path(cleanup.__file__).read_text(encoding="utf-8")
    assert "PySide6" not in source
    assert "QtCore" not in source
