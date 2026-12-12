"""``RiskConfirmDialog`` 的行为：离线包安装前必须逐字输入确认短语。

这个弹窗在 1.2.11 崩过一次（``TextInput.placeholderText`` 不存在），而
``tests/test_qml_load.py`` 只保证「能编译」。这里补一层真实实例化：加载 QML、
调用 ``ask()``、喂输入、看 ``matches`` 与回调。
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DIALOG = ROOT / "qml" / "dialogs" / "RiskConfirmDialog.qml"


@pytest.fixture(scope="module")
def engine(qapp):
    from PySide6.QtQml import QQmlEngine

    spec = importlib.util.find_spec("RinUI")
    assert spec is not None and spec.origin
    qml_engine = QQmlEngine()
    qml_engine.addImportPath(str(Path(spec.origin).resolve().parent.parent))
    qml_engine.addImportPath(str(ROOT / "qml"))
    yield qml_engine


@pytest.fixture(scope="module")
def dialog(engine):
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent

    component = QQmlComponent(engine, QUrl.fromLocalFile(str(DIALOG)))
    assert not component.isError(), [e.toString() for e in component.errors()]
    window = component.create()
    assert window is not None, [e.toString() for e in component.errors()]
    yield window
    window.deleteLater()


def _callback(engine, calls: list[int]):
    """把 Python 记数器包成真正的 JS 函数。

    直接把 callable ``setProperty`` 进 ``var`` 属性不行：属性里存的还是
    ``PySide`` 的包装对象，QML 侧 ``callback()`` 会报
    ``Property 'callback' ... is not a function``。
    """
    from PySide6.QtCore import QObject, Slot

    class Probe(QObject):
        @Slot()
        def hit(self) -> None:
            calls.append(1)

    probe = Probe()
    engine.globalObject().setProperty("__riskProbe", engine.newQObject(probe))
    return engine.evaluate("(function () { __riskProbe.hit() })"), probe


def _pump(app) -> None:
    app.processEvents()


def _type(window, text: str) -> None:
    from PySide6.QtCore import QObject

    field = window.findChild(QObject, "riskPhraseInput")
    assert field is not None
    field.setProperty("text", text)


def test_ask_requires_exact_phrase(qapp, engine, dialog) -> None:
    phrase = "我确认执行并自担风险"
    dialog.ask("测试说明", phrase, None)
    _pump(qapp)

    assert dialog.property("visible") is True
    assert dialog.property("phrase") == phrase
    assert dialog.property("matches") is False

    _type(dialog, "我确认执行")
    _pump(qapp)
    assert dialog.property("matches") is False, "短语必须完整，不能靠包含匹配放行"

    _type(dialog, phrase)
    _pump(qapp)
    assert dialog.property("matches") is True


def test_untrimmed_phrase_still_matches(qapp, engine, dialog) -> None:
    """与 ``updater.matches_risk_phrase()`` 一致：只去首尾空白，不做其它宽容。"""
    phrase = "我确认执行并自担风险"
    dialog.ask("测试说明", phrase, None)
    _pump(qapp)

    _type(dialog, f"  {phrase}\n")
    _pump(qapp)
    assert dialog.property("matches") is True


def test_accept_runs_callback_once(qapp, engine, dialog) -> None:
    calls: list[int] = []
    phrase = "我确认执行并自担风险"
    callback, probe = _callback(engine, calls)  # noqa: F841  probe 持有 JS 对象的生命周期
    dialog.ask("测试说明", phrase, callback)
    _pump(qapp)

    _type(dialog, phrase)
    _pump(qapp)
    dialog.accept()
    _pump(qapp)

    assert calls == [1]
    assert dialog.property("visible") is False


def test_accept_ignored_when_phrase_mismatched(qapp, engine, dialog) -> None:
    calls: list[int] = []
    callback, probe = _callback(engine, calls)  # noqa: F841
    dialog.ask("测试说明", "我确认执行并自担风险", callback)
    _pump(qapp)

    _type(dialog, "随便写点")
    _pump(qapp)
    dialog.accept()
    _pump(qapp)

    assert calls == []
    assert dialog.property("visible") is True
    dialog.reject()


def test_placeholder_only_while_empty(qapp, engine, dialog) -> None:
    """占位提示用独立 Text 实现（TextInput 没有 placeholderText），空输入时才显示。"""
    from PySide6.QtCore import QObject

    dialog.ask("测试说明", "我确认执行并自担风险", None)
    _pump(qapp)
    placeholder = dialog.findChild(QObject, "riskPhrasePlaceholder")
    assert placeholder is not None
    assert placeholder.property("visible") is True

    _type(dialog, "我")
    _pump(qapp)
    assert placeholder.property("visible") is False
    dialog.reject()
