"""「关于」与「鸣谢」两页的排版契约。

1.1.0 给每个依赖写了两句介绍，1.2.7-pre 加诊断字段后这两块都丢过。1.2.10 起
鸣谢单独成页（``AcknowledgementSettingsPage.qml``），关于页只留版本、运行环境、
构建信息与诊断。这里把两侧都钉住：

* 鸣谢页每条要有名称、一句介绍、官网与许可证键，并且真的渲染出来；
* 卡片上**不显示**许可证文本标签，也**不再有**「在本项目的作用」这种角色说明
  —— 1.2.11 按用户要求退回「左侧简介 + 右侧官网 / 许可证两个按钮」的旧样式；
* 关于页的诊断字段仍默认收在 ``Expander`` 里，不能铺在可见卡片上；
* 两页引用的字段名必须和 Python 侧契约一致 —— 改名在 QML 里是静默变空。
"""

from __future__ import annotations

import re
from pathlib import Path

from rin_launcher import build_info
from rin_launcher.config_manager import LICENSE_FILES

ROOT = Path(__file__).resolve().parent.parent
QML = ROOT / "qml"
SECTION = QML / "components" / "AboutSection.qml"
PAGE = QML / "pages" / "settings" / "AboutSettingsPage.qml"
BUILD_SECTION = QML / "components" / "BuildInfoSection.qml"
CREDITS_PAGE = QML / "pages" / "settings" / "AcknowledgementSettingsPage.qml"

CJK = re.compile(r"[\u4e00-\u9fff]")
CREDITS = re.compile(r"readonly property var credits:\s*\[(.*?)\n\s{4}\]", re.S)
ENTRY = re.compile(r"\{([^{}]*)\}", re.S)
FIELD = re.compile(r'"(\w+)":\s*(?:qsTr\()?"([^"]*)"')
FIELD_CALL = re.compile(r'\.field\("(\w+)"\)')
#: 鸣谢卡片里的许可键：{ "key": "misans" } 或 openLicense("rinlauncher")。
CREDIT_KEY = re.compile(r'"key":\s*"([^"]*)"')
OPEN_LICENSE = re.compile(r'openLicense\("([^"]*)"\)')

# 诊断字段读的是 ConfigManager.getRuntimeInfo() 里的键。
DIAGNOSTIC_FIELDS = (
    "runtime.executable",
    "runtime.appDir",
    "runtime.startupMode",
    "runtime.startupState",
)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _entries(pattern: re.Pattern[str], text: str) -> list[dict[str, str]]:
    block = pattern.search(text)
    assert block is not None, f"{pattern.pattern} 没匹配到"
    return [dict(FIELD.findall(entry)) for entry in ENTRY.findall(block.group(1))]


def test_关于页不再塞鸣谢列表():
    assert "readonly property var components" not in _read(SECTION)


def test_鸣谢页每项都有名称介绍官网与许可键():
    credits = _entries(CREDITS, _read(CREDITS_PAGE))

    assert len(credits) >= 3, credits
    for entry in credits:
        assert entry.get("name"), entry
        assert entry.get("intro", "").strip(), f"{entry.get('name')} 缺少介绍"
        assert entry.get("url", "").startswith("https://"), \
            f"{entry.get('name')} 缺少官网地址"
        assert entry.get("key"), f"{entry.get('name')} 缺少许可证键"


def test_鸣谢页渲染介绍与两个按钮():
    text = _read(CREDITS_PAGE)

    assert "modelData.intro" in text, "介绍写了没渲染"
    assert "modelData.url" in text, "官网按钮没接地址"
    assert "modelData.key" in text, "许可证按钮没接键"
    # 用户明确要求：卡片上回到「左侧简介 + 右侧两个按钮」，
    # 不再渲染许可证文本标签，也没有「在本项目的作用」这类角色说明。
    assert "modelData.license" not in text, "许可证文本标签又回来了"
    assert "modelData.role" not in text, "「在本项目的作用」又回来了"


def test_鸣谢页的许可键都在后端清单里():
    text = _read(CREDITS_PAGE)
    keys = set(CREDIT_KEY.findall(text))
    keys |= set(OPEN_LICENSE.findall(text))

    assert keys, "没有读到任何许可证键"
    unknown = keys - set(LICENSE_FILES)
    assert unknown == set(), f"QML 用了后端没有的许可键：{sorted(unknown)}"


def test_鸣谢页有独立的本项目许可证入口():
    text = _read(CREDITS_PAGE)

    assert 'openLicense("rinlauncher")' in text, "本项目许可证入口丢了"


def test_鸣谢页页底三行致谢都在():
    text = _read(CREDITS_PAGE)

    for needle in (
        "在此一并感谢为本项目提供灵感、技术和资金支持的朋友",
        "yixuan0826 和 DeepSeek",
        "还望 GitHub 上点亮 Star",
    ):
        assert needle in text, f"页底缺少：{needle}"


def test_鸣谢页许可证入口真的调后端():
    text = _read(CREDITS_PAGE)

    assert "ConfigManager.openLicense(" in text, "许可证按钮没用 openLicense"


def test_关于页诊断字段默认收在Expander里():
    text = _read(SECTION)
    start = text.index("Expander {")
    collapsed = text[start:]

    assert re.search(r"expanded:\s*false", collapsed), "Expander 默认必须收起"
    for field in DIAGNOSTIC_FIELDS:
        assert field in collapsed, f"{field} 丢了"
    assert "copyDiagnostics" in collapsed, "复制诊断信息的入口丢了"

    # 反过来：这些字段不能再直接铺在可见的「运行环境」分组里。
    visible = text[text.index('title: qsTr("运行环境")'):start]
    for field in DIAGNOSTIC_FIELDS:
        assert field not in visible, f"{field} 仍直接露在运行环境卡片上"


def test_关于页系统版本走后端osVersion():
    text = _read(SECTION)

    assert "runtime.osVersion" in text, "系统版本没接 osVersion"


def test_关于页用BuildInfoSection并喂buildInfo():
    text = _read(SECTION)

    assert "BuildInfoSection {" in text
    assert "buildInfo:" in text and "runtime.buildInfo" in text


def test_构建信息用到的键都在后端字段清单里():
    text = _read(BUILD_SECTION)
    used = set(FIELD_CALL.findall(text))
    if "buildInfo.ciRunUrl" in text:
        used.add("ciRunUrl")
    if "buildInfo.version" in text:
        used.add("version")

    assert used, "BuildInfoSection 没有读任何字段"
    unknown = used - set(build_info.BUILD_FIELDS)
    assert unknown == set(), f"QML 读了后端没有的键：{sorted(unknown)}"


def test_关于页宽度公式没被改():
    text = _read(PAGE)

    assert "width: Math.min(flick.width - 48, 860)" in text
    assert "x: Math.max(24, (flick.width - width) / 2)" in text
    assert "AboutSection {" in text and "aboutSection.reload()" in text


def test_中文文案都用qsTr包着():
    for path in (SECTION, PAGE, BUILD_SECTION, CREDITS_PAGE):
        for lineno, line in enumerate(_read(path).splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("//") or stripped.startswith("+"):
                continue
            if CJK.search(line) and re.search(r"(text|ToolTip\.text):", line):
                assert "qsTr(" in line, f"{path.name}:{lineno} 中文没包 qsTr"
