"""「设置 → 关于与鸣谢」的排版契约。

1.1.0 的关于页给每个依赖项目写了一两句介绍，1.2.7-pre 加了诊断字段后
这两块都丢了。这里把两件事钉在源码层面：依赖介绍必须在，诊断字段必须在
一个默认收起的 `Expander` 里，不能直接铺在可见的「运行环境」卡片上。
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECTION = ROOT / "qml" / "components" / "AboutSection.qml"
PAGE = ROOT / "qml" / "pages" / "settings" / "AboutSettingsPage.qml"

CJK = re.compile(r"[\u4e00-\u9fff]")
COMPONENTS = re.compile(r"readonly property var components:\s*\[(.*?)\n\s*\]", re.S)
ENTRY = re.compile(r"\{([^{}]*)\}", re.S)
FIELD = re.compile(r'"(\w+)":\s*"([^"]*)"')

# 诊断字段读的是 ConfigManager.getRuntimeInfo() 里的键。
DIAGNOSTIC_FIELDS = (
    "runtime.executable",
    "runtime.appDir",
    "runtime.startupMode",
    "runtime.startupState",
)


def _section() -> str:
    return SECTION.read_text(encoding="utf-8")


def _components() -> list[dict[str, str]]:
    block = COMPONENTS.search(_section())
    assert block is not None, "AboutSection.qml 里找不到 components 列表"
    return [dict(FIELD.findall(entry)) for entry in ENTRY.findall(block.group(1))]


def test_每项依赖都有介绍():
    components = _components()
    assert len(components) >= 4, components
    for entry in components:
        assert entry.get("name"), entry
        assert entry.get("url", "").startswith("https://"), entry
        assert entry.get("license"), entry
        # 1.1.0 的 note 就是「各项目的简单介绍」，不能只留名字和许可证。
        assert entry.get("note", "").strip(), f"{entry.get('name')} 缺少介绍文本"


def test_介绍文本真的渲染出来():
    text = _section()
    # delegate 只读 modelData.name / license 时，note 写了也看不见。
    delegate = text[text.index("delegate: Frame {"):text.index('label: qsTr("本项目许可证")')]
    assert "modelData.note" in delegate, "鸣谢列表没有渲染 note"


def test_诊断字段默认收在Expander里():
    text = _section()
    start = text.index("Expander {")
    end = text.index("── 鸣谢与许可证 ──")
    collapsed = text[start:end]
    assert re.search(r"expanded:\s*false", collapsed), "Expander 默认必须收起"
    for field in DIAGNOSTIC_FIELDS:
        assert field in collapsed, f"{field} 丢了"
    assert "copyDiagnostics" in collapsed, "复制诊断信息的入口丢了"

    # 反过来：这些字段不能再直接铺在可见的「运行环境」分组里。
    visible = text[text.index('title: qsTr("运行环境")'):start]
    for field in DIAGNOSTIC_FIELDS:
        assert field not in visible, f"{field} 仍直接露在运行环境卡片上"


def test_关于页宽度公式没被改():
    text = PAGE.read_text(encoding="utf-8")
    assert "width: Math.min(flick.width - 48, 860)" in text
    assert "x: Math.max(24, (flick.width - width) / 2)" in text
    assert "AboutSection {" in text and "aboutSection.reload()" in text


def test_中文文案都用qsTr包着():
    for path in (SECTION, PAGE):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("//") or stripped.startswith("+"):
                continue
            if CJK.search(line) and re.search(r"(text|ToolTip\.text):", line):
                assert "qsTr(" in line, f"{path.name}:{lineno} 中文没包 qsTr"
