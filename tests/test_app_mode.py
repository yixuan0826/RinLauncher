"""appmodset.conf 与首次运行 / 窗口新设置的回归。"""

from rin_launcher import app_mode, drives


def test_parse_is_strict_about_booleans_and_unknown_keys():
    values, problems = app_mode.parse(
        "# comment\n"
        "first-run==false\n"
        "normal-boot==yes\n"
        "channel==beta\n"
        "debug==TRUE\n"
        "mystery==true\n")
    assert values["first-run"] is False
    assert values["debug"] is True
    # 写坏的项保留默认值，并给出可读诊断。
    assert values["normal-boot"] is True
    # 默认通道是正式版（1.2.0 起），坏值不应覆盖它。
    assert values["channel"] == "stable"
    assert len(problems) == 3


def test_channel_txt_migrates_once_and_keeps_legacy_file(tmp_path):
    (tmp_path / "channel.txt").write_text("Pre-Release", encoding="utf-8")
    values, problems, path = app_mode.load(tmp_path)
    assert problems == []
    assert values["channel"] == "prerelease"
    assert path.is_file()
    assert (tmp_path / "channel.txt").is_file()


def test_update_preserves_comments_and_unknown_lines(tmp_path):
    path = tmp_path / "appmodset.conf"
    path.write_text("# my note\nfirst-run==true\nextra-line\n", encoding="utf-8")
    assert app_mode.update(tmp_path, {"first-run": False, "debug": True})
    text = path.read_text(encoding="utf-8")
    assert "# my note" in text
    assert "extra-line" in text
    assert "first-run==false" in text
    assert "debug==true" in text


def test_load_effective_merges_data_dir_override(tmp_path):
    install = tmp_path / "app"
    install.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    app_mode.update(install, {"recovery": True, "channel": "stable"})
    app_mode.update(data, {"recovery": False, "channel": "prerelease"}, partial=True)

    values, problems, path = app_mode.load_effective(install, data)

    assert values["recovery"] is False
    assert values["channel"] == "prerelease"
    assert problems == []
    assert path == install / app_mode.CONF_NAME


def test_partial_override_keeps_untouched_install_keys(tmp_path):
    """数据目录覆盖文件只写改过的键，不能把安装目录里的 recovery 冲回默认。"""
    install = tmp_path / "app"
    install.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    app_mode.update(install, {"recovery": True, "channel": "prerelease"})
    app_mode.update(data, {"first-run": False}, partial=True)

    override_text = (data / app_mode.CONF_NAME).read_text(encoding="utf-8")
    assert app_mode.PARTIAL_MARKER in override_text
    assert "recovery==" not in override_text
    assert "channel==" not in override_text

    values, _, _ = app_mode.load_effective(install, data)
    assert values["first-run"] is False
    assert values["recovery"] is True
    assert values["channel"] == "prerelease"


def test_legacy_full_override_only_applies_non_default_keys(tmp_path):
    """旧版覆盖文件带齐整份模板：默认值条目不应冲掉安装目录的设置。"""
    install = tmp_path / "app"
    install.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    app_mode.update(install, {"recovery": True, "channel": "prerelease"})
    # 模拟旧版 update() 从 _TEMPLATE 起写出的整份覆盖文件。
    (data / app_mode.CONF_NAME).write_text(
        "first-run==false\nnormal-boot==true\nfailsafe==false\n"
        "debug==false\nchannel==stable\nrecovery==false\n",
        encoding="utf-8")

    values, _, _ = app_mode.load_effective(install, data)
    assert values["first-run"] is False
    assert values["recovery"] is True
    assert values["channel"] == "prerelease"


def test_load_effective_ignores_missing_override(tmp_path):
    install = tmp_path / "app"
    install.mkdir()
    app_mode.update(install, {"recovery": True})

    values, _, _ = app_mode.load_effective(install, tmp_path / "absent")

    assert values["recovery"] is True


def test_effective_mode_priority():
    mode = app_mode.effective_mode({
        "first-run": True, "failsafe": True, "recovery": True, "debug": True,
    })
    assert mode.launch_mode == "safe"
    assert mode.recovery_only is True
    assert mode.safe_mode is True
    assert mode.debug is True

    mode = app_mode.effective_mode({"recovery": True, "first-run": True})
    assert mode.launch_mode == "recovery"
    assert mode.recovery_only is True

    mode = app_mode.effective_mode({"first-run": True, "debug": True})
    assert mode.launch_mode == "normal"
    assert mode.first_run is True
    assert mode.debug is True


def test_complete_oobe_writes_first_run_false(qapp, tmp_path):
    from rin_launcher.config_manager import ConfigManager

    manager = ConfigManager(config_dir=tmp_path, app_mode_root=tmp_path)
    try:
        assert manager.isFirstRun() is True
        assert manager.completeOobe({"theme": "dark"})
        assert manager.isFirstRun() is False
        assert manager.getSettings()["theme"] == "dark"
        text = (tmp_path / "appmodset.conf").read_text(encoding="utf-8")
        assert "first-run==false" in text
    finally:
        manager.stopWatching()


def test_restart_with_mode_persists_recovery(qapp, tmp_path, monkeypatch):
    """重启到恢复模式必须写 recovery==true，否则新进程又回到普通模式。"""
    from rin_launcher import config_manager as manager_module

    manager = manager_module.ConfigManager(config_dir=tmp_path, app_mode_root=tmp_path)
    calls = []

    class _DummyApp:
        @staticmethod
        def quit():
            calls.append("quit")

    from rin_launcher import config_system

    monkeypatch.setattr(
        config_system, "restart_application",
        lambda extra=(): calls.append(list(extra)) or True)
    monkeypatch.setattr(config_system, "QCoreApplication", _DummyApp)
    try:
        assert manager.restartWithMode("recovery") is True
        qapp.processEvents()
        values, _, _ = app_mode.load(tmp_path)
        assert values["recovery"] is True
        assert values["failsafe"] is False
        assert calls == [["--recovery", "--manual-restart"], "quit"]

        assert manager.restartWithMode("normal") is True
        qapp.processEvents()
        values, _, _ = app_mode.load(tmp_path)
        assert values["recovery"] is False
        assert values["failsafe"] is False
        assert calls[-2:] == [["--manual-restart"], "quit"]
    finally:
        manager.stopWatching()


def test_window_settings_are_normalized(qapp, tmp_path):
    from rin_launcher.config_manager import ConfigManager

    manager = ConfigManager(config_dir=tmp_path, app_mode_root=tmp_path)
    try:
        manager.updateSettings({
            "compactMode": "floating",
            "windowCorner": "left-top",
            "windowOffsetX": 99999,
            "compactTransparency": -5,
            "miniTransparency": 999,
            "backdropMode": "glass",
        })
        # 归一化在写盘 / 读盘时发生：重新读一遍才能看到夹紧后的值。
        manager._config = manager._normalize(manager._config)
        settings = manager.getSettings()
        # 悬浮球已下线：旧配置里的 floating 迁移为 mini。
        assert settings["compactMode"] == "mini"
        assert settings["windowCorner"] == "bottom-right"
        assert settings["windowOffsetX"] == 2000
        assert settings["compactTransparency"] == 0
        assert settings["miniTransparency"] == 90
        assert settings["backdropMode"] == "auto"
    finally:
        manager.stopWatching()


def test_usb_names_parse_powershell_payload(monkeypatch):
    payload = (
        '[{"model":"TransMemory","letters":["E:","F:"]},'
        '{"model":"USB DISK","letters":"G:"}]'
    )
    monkeypatch.setattr(drives, "_native_usb_names", lambda: {})
    monkeypatch.setattr(drives, "_has_removable_drive", lambda: True)
    monkeypatch.setattr(drives, "_run_powershell", lambda *_a, **_k: payload)
    monkeypatch.setattr(drives, "_USB_NAME_CACHE", None)
    names = drives.usb_device_names()
    assert names == {"E:": "TransMemory", "F:": "TransMemory", "G:": "USB DISK"}
    # 第二次走缓存，不再启动 PowerShell。
    assert drives.usb_device_names() == names


def test_usb_names_skips_powershell_without_removable_drive(monkeypatch):
    calls = []
    monkeypatch.setattr(drives, "_native_usb_names", lambda: {})
    monkeypatch.setattr(drives, "_has_removable_drive", lambda: False)
    monkeypatch.setattr(drives, "_run_powershell",
                        lambda *_a, **_k: calls.append(1) or "")
    monkeypatch.setattr(drives, "_USB_NAME_CACHE", None)

    assert drives.usb_device_names() == {}
    assert calls == []
    # 空结果缓存：短时间内重复调用不会再走原生/CIM 路径。
    monkeypatch.setattr(drives, "_has_removable_drive",
                        lambda: (_ for _ in ()).throw(AssertionError("should cache")))
    assert drives.usb_device_names() == {}


def test_appmodset_generated_on_first_run(tmp_path):
    """安装包里不再带 appmodset.conf：首次启动要自己生成。"""
    values, problems, path = app_mode.load(tmp_path)
    assert path.is_file()
    assert problems == []
    assert values["first-run"] is True
    assert values["channel"] == "stable"


def test_appmodset_upgrade_keeps_existing_file(tmp_path):
    """覆盖式升级必须保留旧文件，否则每次更新都会重走 OOBE。"""
    path = tmp_path / "appmodset.conf"
    original = "first-run==false\nchannel==prerelease\n"
    path.write_text(original, encoding="utf-8")
    values, problems, loaded = app_mode.load(tmp_path)
    assert loaded == path
    assert problems == []
    assert values["first-run"] is False
    assert path.read_text(encoding="utf-8") == original


def test_channel_accepts_three_values(tmp_path):
    """通道三档：stable / prerelease / all。旧值仍然合法，不需要迁移代码。"""
    values, problems = app_mode.parse("channel==all\n")
    assert values["channel"] == "all"
    assert problems == []
    assert app_mode.CHANNEL_VALUES == ("stable", "prerelease", "all")

    for legacy in ("stable", "prerelease"):
        values, problems = app_mode.parse(f"channel=={legacy}\n")
        assert values["channel"] == legacy
        assert problems == []


def test_template_documents_three_channels(tmp_path):
    """生成的模板注释要写清三档取值，避免用户手改时又写坏。"""
    values, problems, path = app_mode.load(tmp_path)
    assert problems == []
    assert values["channel"] == "stable"
    text = path.read_text(encoding="utf-8")
    assert "stable / prerelease / all" in text
    assert "channel==stable" in text
