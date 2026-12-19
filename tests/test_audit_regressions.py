"""1.3.1 清查修复的静态契约与纯逻辑回归。"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QML = ROOT / "qml"


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_dialog_loaders_stack_above_page_content():
    """AppDialog 的 z 只在 Loader 内部生效；Loader 自身必须有更高层级。"""
    editor_page = _read("qml/pages/LauncherSettingsPage.qml")
    slot_dialog = _read("qml/dialogs/SlotEditorDialog.qml")
    toast = _read("qml/components/RinToast.qml")

    for text, loader_id in (
        (editor_page, "slotEditorLoader"),
        (editor_page, "startMenuLoader"),
        (slot_dialog, "iconPickerLoader"),
        (slot_dialog, "startMenuPickerLoader"),
    ):
        start = text.index(f"id: {loader_id}")
        block = text[start:start + 400]
        assert "z: 2000" in block, f"{loader_id} 缺少 z: 2000"
    assert "z: 3000" in toast


def test_no_empty_working_set_left_in_ui_path():
    """EmptyWorkingSet 会造成工作集骤降后 page-in 暴涨并阻塞 UI 线程。"""
    assert not (ROOT / "rin_launcher" / "memory.py").exists()
    for path in list((ROOT / "rin_launcher").glob("*.py")) + list(QML.rglob("*.qml")):
        text = path.read_text(encoding="utf-8")
        assert "trimWorkingSet" not in text, path
        assert "EmptyWorkingSet" not in text, path


def test_heavy_rinui_controls_are_not_used_directly():
    """设置页不再直接实例化这些重控件（都有轻量替代品）。"""
    forbidden = {
        "SpinBox": "AppSpinBox",
        "Slider": "AppSlider",
        "ProgressBar": "AppProgressBar",
        "DropDownColorPicker": "ColorSwatch",
        "CheckBox": "AppCheckBox",
        "TextField": "AppTextField",
    }
    files = [
        QML / "pages" / "settings" / name
        for name in (
            "GeneralSettingsPage.qml", "PersonalizationSettingsPage.qml",
            "WindowSettingsPage.qml", "NotificationSettingsPage.qml",
            "UpdateSettingsPage.qml", "BackupSettingsPage.qml",
            "StorageSettingsPage.qml", "AcknowledgementSettingsPage.qml",
        )
    ] + [
        QML / "components" / "ActionForm.qml",
        QML / "components" / "SlotTargetFields.qml",
        QML / "components" / "KeyboardStepsEditor.qml",
        QML / "dialogs" / "StartMenuDialog.qml",
        QML / "dialogs" / "IconPickerDialog.qml",
        QML / "dialogs" / "SlotEditorDialog.qml",
    ]
    for path in files:
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("//"):
                continue
            for control in forbidden:
                # 匹配 `<Control> {` 但不匹配 RinComboBox / 自定义前缀控件。
                assert f" {control} {{" not in stripped, f"{path.name}: {stripped}"
                assert f"\t{control} {{" not in stripped, f"{path.name}: {stripped}"


def test_static_contracts_for_recent_fixes():
    settings_store = _read("qml/pages/SettingsStore.qml")
    assert "signal toastRequested(string message, string severity)" in settings_store
    assert "navigationView.currentItem" not in _read("qml/SettingsWindow.qml")
    assert "lineHeightMode: Text.FixedHeight" in _read(
        "qml/components/BuildInfoSection.qml")
    # 每个窗口按已应用模式缓存 Theme，模式不变不重建 Light/Dark 对象。
    for name in ("CompactWindow.qml", "SettingsWindow.qml",
                 "LauncherEditorWindow.qml", "RecoveryWindow.qml", "OobeWindow.qml"):
        assert "appliedThemeMode" in _read(f"qml/{name}"), name
    # 弹窗取消按钮要有 objectName，验收脚本靠真实点击验证弹窗可点。
    for name, button in (
        ("SlotEditorDialog.qml", "slotEditorCancelButton"),
        ("StartMenuDialog.qml", "startMenuCancelButton"),
        ("IconPickerDialog.qml", "iconPickerCancelButton"),
    ):
        assert f'objectName: "{button}"' in _read(f"qml/dialogs/{name}")


def test_drives_skip_wmi_when_no_removable_drive(monkeypatch):
    from rin_launcher import drives

    calls = []
    monkeypatch.setattr(drives, "_native_usb_names", lambda: {})
    monkeypatch.setattr(drives, "_has_removable_drive", lambda: False)
    monkeypatch.setattr(drives, "_USB_NAME_CACHE", None)
    monkeypatch.setattr(drives, "_run_powershell",
                        lambda *_a, **_k: calls.append(1) or "")
    assert drives.usb_device_names() == {}
    assert calls == []


class _FakeSlotManager:
    """只借用 LauncherMixin.moveLauncherSlot 的纯 Python 主机。"""

    def __init__(self, slots):
        self.slots = slots
        self.resolvable = {id(slot) for slot in slots if slot.get("key")}

    def _slots(self):
        return self.slots

    def _row_slot(self, row, index):
        peers = [slot for slot in self.slots if slot["row"] == row]
        return peers[index] if 0 <= index < len(peers) else None

    def _resolve_slot(self, slot):
        return {"slot": slot} if id(slot) in self.resolvable else None

    def save(self, changed=None):
        return True


def test_move_slot_skips_unresolvable_neighbours():
    from rin_launcher.config_launcher import LauncherMixin

    good_a = {"row": 0, "kind": "tool", "key": "settings"}
    bad = {"row": 0, "kind": "action"}          # 没有 action 定义 -> 界面不显示
    good_b = {"row": 0, "kind": "tool", "key": "hide"}
    fake = _FakeSlotManager([good_a, bad, good_b])

    # 往后移一格：跳过坏槽，与下一格有效槽交换。
    assert LauncherMixin.moveLauncherSlot(fake, 0, 0, 1) is True
    assert fake.slots == [good_b, bad, good_a]
    # 再挪回：同样跳过中间的坏槽。
    assert LauncherMixin.moveLauncherSlot(fake, 0, 0, 1) is True
    assert fake.slots == [good_a, bad, good_b]
