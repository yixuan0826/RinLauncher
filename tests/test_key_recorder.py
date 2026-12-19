"""按键录制：原始事件 -> 可回放步骤的分类规则。"""

from rin_launcher.key_recorder import _build_steps


def _event(down: bool, name: str, gap: float = 0.0, vk: int = 0) -> dict:
    return {"down": down, "name": name, "vk": vk, "gap": gap}


def test_tap_becomes_click():
    steps = _build_steps([
        _event(True, "A", 0.0, 65),
        _event(False, "A", 0.08, 65),
    ])
    assert steps == [{
        "type": "key", "key": "A", "action": "click",
        "duration": 0.0, "vk": 65,
    }]


def test_hold_becomes_press_and_release():
    steps = _build_steps([
        _event(True, "Shift", 0.0, 16),
        _event(True, "A", 0.4, 65),
        _event(False, "A", 0.05, 65),
        _event(False, "Shift", 0.05, 16),
    ])
    # Shift 按下后不是立刻抬起 -> press；A 是点按；Shift 抬起 -> release。
    assert [step["action"] for step in steps] == ["press", "click", "release"]
    assert [step["key"] for step in steps] == ["Shift", "A", "Shift"]


def test_auto_repeat_is_dropped():
    steps = _build_steps([
        _event(True, "W", 0.0, 87),
        _event(True, "W", 0.03, 87),
        _event(True, "W", 0.03, 87),
        _event(False, "W", 0.05, 87),
    ])
    # 自动重复不单独成步；按住期间的抬起记成 release。
    assert [step["action"] for step in steps] == ["press", "release"]
    assert len(steps) == 2


def test_unmatched_release_is_ignored():
    steps = _build_steps([_event(False, "Ctrl", 0.0, 17)])
    assert steps == []


def test_recorder_start_and_stop_are_exposed_to_qml(qapp):
    """QML 里调用 KeyRecorder.start()/stop()；没挂 @Slot 会在运行时 TypeError。"""
    from rin_launcher.key_recorder import KeyRecorder

    recorder = KeyRecorder()
    meta = recorder.metaObject()
    assert meta.indexOfMethod("start()") >= 0
    assert meta.indexOfMethod("stop()") >= 0
    # 未在录制时 stop() 是安全空操作，且不会发信号。
    recorder.stop()


def test_recorded_raw_events_are_bounded(qapp, monkeypatch):
    from rin_launcher import key_recorder

    recorder = key_recorder.KeyRecorder()

    class _Key:
        def __init__(self, name, vk):
            self.name = name
            self.vk = vk
            self.char = None

    monkeypatch.setattr(recorder, "_listener", object())
    for index in range(key_recorder._MAX_RAW_EVENTS + 50):
        recorder._record(True, _Key("A", 65))
        recorder._record(False, _Key("A", 65))
    assert len(recorder._raw) <= key_recorder._MAX_RAW_EVENTS
