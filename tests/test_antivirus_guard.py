"""360 卡死防护：检测规则、一次性标记、监护循环、配置开关与界面开关。"""

import sys
from pathlib import Path

import rin_launcher.antivirus_guard as guard

ROOT = Path(__file__).resolve().parent.parent


# ── 检测：路径与版本信息 ────────────────────────────────────────────

def test_known_360_paths():
    assert guard.is_known_360_path(r"D:\360\Total Security\safemon\QHActiveDefense.exe")
    assert guard.is_known_360_path(
        r"C:\Program Files (x86)\360\360Safe\safemon\360Tray.exe")
    assert guard.is_known_360_path('"C:\\360\\Total Security\\QHSafeMain.exe"')
    assert not guard.is_known_360_path(r"C:\Program Files\RinLauncher\RinLauncher.exe")
    assert not guard.is_known_360_path(r"C:\360se6\360se.exe")
    assert not guard.is_known_360_path("")


def test_version_info_covers_extreme_edition_and_ignores_other_360_products():
    assert guard.matches_360_version_info(
        "Beijing Qihu Technology Co., Ltd.", "360安全卫士极速版")
    assert guard.matches_360_version_info("360.cn", "360安全卫士")
    assert guard.matches_360_version_info("Qihoo 360 Technology", "360 Total Security")
    # 360 浏览器之类的其它产品不算
    assert not guard.matches_360_version_info("360.cn", "360安全浏览器")
    assert not guard.matches_360_version_info("Other Corp", "360安全卫士")
    assert not guard.matches_360_version_info("", "")


def test_is_360_process_uses_path_without_reading_version_info():
    calls = []

    def reader(path):
        calls.append(path)
        return ("360.cn", "360安全卫士")

    assert guard.is_360_process(
        "QHActiveDefense.exe",
        r"D:\360\Total Security\safemon\QHActiveDefense.exe", reader)
    assert calls == []


def test_is_360_process_falls_back_to_version_info():
    def reader(path):
        return ("360.cn", "360安全卫士极速版")

    assert guard.is_360_process("360Tray.exe", r"E:\Somewhere\360Tray.exe", reader)
    assert not guard.is_360_process("explorer.exe", r"C:\Windows\explorer.exe", reader)
    assert not guard.is_360_process("360Tray.exe", "", reader)


# ── 一次性标记 ────────────────────────────────────────────────────

def test_skip_marker_is_one_shot(tmp_path):
    assert guard.consume_skip_marker(tmp_path) is False
    assert guard.write_skip_marker(tmp_path) is True
    assert guard.skip_marker_path(tmp_path).is_file()
    assert guard.consume_skip_marker(tmp_path) is True
    assert guard.consume_skip_marker(tmp_path) is False


def test_update_restart_marker_is_one_shot(tmp_path):
    assert guard.consume_update_restart_marker(tmp_path) is False
    (tmp_path / guard.UPDATE_MARKER_NAME).write_text("x", encoding="utf-8")
    assert guard.consume_update_restart_marker(tmp_path) is True
    assert guard.consume_update_restart_marker(tmp_path) is False


# ── 命令 ──────────────────────────────────────────────────────────

def test_guard_command_frozen(monkeypatch, tmp_path):
    exe = tmp_path / "RinLauncher.exe"
    monkeypatch.setattr(guard.runtime, "is_frozen", lambda: True)
    monkeypatch.setattr(guard.runtime, "launch_target", lambda: exe)
    monkeypatch.setattr(guard.runtime, "app_dir", lambda: tmp_path)

    command, cwd = guard.guard_command(4321)

    assert command == [str(exe), "--guard360=4321"]
    assert cwd == str(tmp_path)


def test_guard_command_source(monkeypatch, tmp_path):
    monkeypatch.setattr(guard.runtime, "is_frozen", lambda: False)
    monkeypatch.setattr(guard.runtime, "bundle_root", lambda: tmp_path)

    command, cwd = guard.guard_command(4321)

    assert command == [sys.executable, "-m", "rin_launcher.main", "--guard360=4321"]
    assert cwd == str(tmp_path)


def test_guard_command_passes_config_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(guard.runtime, "is_frozen", lambda: True)
    monkeypatch.setattr(guard.runtime, "launch_target", lambda: tmp_path / "RinLauncher.exe")
    monkeypatch.setattr(guard.runtime, "app_dir", lambda: tmp_path)

    command, _ = guard.guard_command(4321, tmp_path / "data")

    assert command[-1] == f"--config-dir={tmp_path / 'data'}"


# ── 监护循环 ──────────────────────────────────────────────────────

def _patch_guard(monkeypatch):
    state = {"alive": True}
    events = []
    monkeypatch.setattr(guard, "process_alive", lambda pid: state["alive"])
    monkeypatch.setattr(guard, "is_own_image", lambda pid: True)
    monkeypatch.setattr(guard, "_append_guard_log", lambda pid, message: events.append(message))
    return state, events


def test_run_guard_does_not_restart_when_360_preceded(monkeypatch, tmp_path):
    """360 在启动时已经在运行（360 先启动）→ 不触发；目标退出后监护结束。"""
    state, events = _patch_guard(monkeypatch)
    sleeps = {"count": 0}

    def sleeper(_seconds):
        sleeps["count"] += 1
        if sleeps["count"] >= 3:
            state["alive"] = False

    result = guard.run_guard(
        1234, tmp_path, poll=0, quit_timeout=0,
        detector=lambda: True,
        notifier=lambda: events.append("notify"),
        launcher=lambda: (events.append("launch") or True),
        sleeper=sleeper)

    assert result == 0
    assert "notify" not in events and "launch" not in events
    assert not guard.skip_marker_path(tmp_path).exists()


def test_run_guard_restarts_when_360_appears_later(monkeypatch, tmp_path):
    state, events = _patch_guard(monkeypatch)
    readings = [False, True]

    def detector():
        return readings.pop(0) if readings else True

    def notifier():
        events.append("notify")
        state["alive"] = False

    result = guard.run_guard(
        1234, tmp_path, poll=0, quit_timeout=0,
        detector=detector, notifier=notifier,
        launcher=lambda: (events.append("launch") or True),
        sleeper=lambda _seconds: None)

    assert result == 0
    assert "notify" in events and "launch" in events
    assert guard.skip_marker_path(tmp_path).is_file()
    assert guard.consume_skip_marker(tmp_path) is True


def test_run_guard_exits_when_target_is_gone(monkeypatch, tmp_path):
    state, events = _patch_guard(monkeypatch)
    state["alive"] = False

    result = guard.run_guard(1234, tmp_path, poll=0, quit_timeout=0,
                             detector=lambda: True,
                             notifier=lambda: events.append("notify"),
                             launcher=lambda: (events.append("launch") or True),
                             sleeper=lambda _seconds: None)

    assert result == 0
    assert "launch" not in events


# ── 配置开关 ──────────────────────────────────────────────────────

def test_antivirus_setting_defaults_false():
    from rin_launcher.config_schema import DEFAULT_SETTINGS

    assert DEFAULT_SETTINGS["antivirusRestart"] is False


def test_manual_off_blocks_auto_enable_for_this_session(qapp, tmp_path):
    from rin_launcher.config_manager import ConfigManager

    manager = ConfigManager(config_dir=tmp_path, app_mode_root=tmp_path)
    try:
        assert manager.getSettings()["antivirusRestart"] is False
        assert manager.antivirus_manual_off is False
        # 自动打开 / 用户打开
        assert manager.updateSettings({"antivirusRestart": True})
        assert manager.antivirus_manual_off is False
        # 用户手动关掉 → 本会话不再自动打开
        assert manager.updateSettings({"antivirusRestart": False})
        assert manager.antivirus_manual_off is True
        # 重新打开 → 解除标记
        assert manager.updateSettings({"antivirusRestart": True})
        assert manager.antivirus_manual_off is False
    finally:
        manager.stopWatching()


# ── 重启参数 / 更新脚本 ───────────────────────────────────────────

def test_restart_target_strips_manual_restart_flag(monkeypatch, tmp_path):
    import rin_launcher.elevation as elevation

    monkeypatch.setattr(elevation.runtime, "_is_compiled", lambda: False)
    monkeypatch.setattr(elevation.runtime, "bundle_root", lambda: tmp_path)
    monkeypatch.setattr(elevation.sys, "executable", "python.exe", raising=False)
    monkeypatch.setattr(
        elevation.sys, "argv", ["x", "--manual-restart", "--keep"], raising=False)

    _target, args, _cwd = elevation._restart_target()

    assert args == ["-m", "rin_launcher.main", "--keep"]


def test_install_script_writes_update_restart_marker():
    from rin_launcher.updater import UpdateManager

    script = UpdateManager._install_script()
    assert "update-restart.flag" in script
    assert script.index("update-restart.flag") < script.index(
        "Start-Process -FilePath (Join-Path $Target $Exe)")


# ── 界面开关 ──────────────────────────────────────────────────────

def test_general_page_and_oobe_expose_antivirus_switch():
    general = (ROOT / "qml" / "pages" / "settings" / "GeneralSettingsPage.qml")
    text = general.read_text(encoding="utf-8")
    assert "antivirusRestartSwitch" in text
    assert 'apply("antivirusRestart"' in text
    assert "model.antivirusRestart === true" in text

    oobe = (ROOT / "qml" / "OobeWindow.qml").read_text(encoding="utf-8")
    assert "antivirusSwitch" in oobe
    assert '"antivirusRestart": antivirusSwitch.checked' in oobe


def test_oobe_has_guide_page():
    oobe = (ROOT / "qml" / "OobeWindow.qml").read_text(encoding="utf-8")
    assert "lastStep: 3" in oobe
    assert "几件常用的事" in oobe
