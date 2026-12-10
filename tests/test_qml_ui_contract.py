"""界面组六项改动的源码契约（qml/**）。

这六项都是「文件里有没有这套结构」就能判定的：编辑窗口去侧栏、侧栏拆出
鸣谢、关于页接构建信息、鸣谢页、缩放开关、启动台圆角暴露。所以钉在源码
层面，不启 Qt、不开窗口。真正的渲染与布局由抓图脚本确认。
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QML = ROOT / "qml"


def _qml(*parts: str) -> str:
    path = QML.joinpath(*parts)
    assert path.exists(), f"{'/'.join(parts)} 还不存在"
    return path.read_text(encoding="utf-8")


def _exists(*parts: str) -> bool:
    return QML.joinpath(*parts).exists()


# ── 1. 编辑窗口去掉侧栏 ───────────────────────────────────────────

def test_编辑窗口改回FluentWindowBase且不留导航():
    text = _qml("LauncherEditorWindow.qml")
    assert re.search(r"^FluentWindowBase \{", text, re.M), "编辑窗口应为 FluentWindowBase"
    assert "navigationItems" not in text, "编辑窗口还留着导航项"
    assert "navigationView" not in text, "编辑窗口还留着导航栏"
    assert "titleEnabled: true" in text, "编辑窗口要保留标准标题栏"


def test_编辑窗口的关窗拦截与右键转交没丢():
    text = _qml("LauncherEditorWindow.qml")
    assert "signal closeRequested()" in text
    assert "onClosing" in text
    assert "pendingEdit" in text
    assert "materialFallback" in text


# ── 2. 设置侧栏拆出「鸣谢」 ───────────────────────────────────────

def test_设置侧栏九项且鸣谢排在关于之后():
    store = _qml("pages", "SettingsStore.qml")
    keys = re.findall(r'key:\s*"([A-Za-z]+)"', store)
    assert len(keys) == 9, keys
    assert keys[7] == "about" and keys[8] == "acknowledgement", keys
    assert re.search(r'"acknowledgement":\s*8', store), "selectSection 缺 acknowledgement=8"


def test_设置窗口页面数组与qmldir同步到九项():
    window = _qml("SettingsWindow.qml")
    pages = re.findall(r'Qt\.resolvedUrl\("pages/settings/([A-Za-z]+)\.qml"\)', window)
    assert len(pages) == 9, pages
    assert pages[7] == "AboutPage" and pages[8] == "AcknowledgementPage", pages

    qmldir = _qml("pages", "settings", "qmldir")
    for name in ("AboutPage", "AcknowledgementPage",
                 "AboutSettingsPage", "AcknowledgementSettingsPage"):
        assert re.search(rf"^{name} 1\.0 {name}\.qml$", qmldir, re.M), f"qmldir 缺 {name}"


# ── 3. 关于页改造 + 构建信息（Inkeys 排版） ──────────────────────

def test_关于页去掉RinUI文档按钮():
    about = _qml("components", "AboutSection.qml")
    assert "ic_fluent_book_20_regular" not in about, "关于页还留着 RinUI 文档按钮"
    assert "ui.rinlit.cn" not in about


def test_关于页系统版本改走后端osVersion():
    about = _qml("components", "AboutSection.qml")
    assert "runtime.osVersion" in about, "系统版本没接 osVersion"


def test_鸣谢列表已搬离关于页():
    about = _qml("components", "AboutSection.qml")
    assert "readonly property var components" not in about, "鸣谢列表还留在关于页"


def test_构建信息组件是单列等宽且无卡片套卡片():
    assert _exists("components", "BuildInfoSection.qml"), "构建信息组件还没建"
    text = _qml("components", "BuildInfoSection.qml")
    assert re.search(r'font\.family:\s*"[^"]*[Cc]onsolas[^"]*"', text), "构建信息不是等宽字体"
    assert "Typography.Caption" in text, "构建信息字号应为一档 Caption"
    assert "MenuSeparator" not in text and "Divider" not in text, "构建信息用了分隔线"


def test_构建信息按Inkeys顺序排且空行分组():
    text = _qml("components", "BuildInfoSection.qml")
    labels = ("构建分支", "构建提交", "构建提交者", "构建时间",
              "构建系统", "程序版本", "文件版本",
              "Python", "PySide6", "Nuitka", "UPX")
    positions = [text.index(label) for label in labels]
    assert positions == sorted(positions), "构建信息顺序与 Inkeys 不一致"
    assert len(re.findall(r'^\s*"",\s*$', text, re.M)) >= 2, "构建信息缺空行分组"


def test_构建信息顶部两个链接卡片():
    text = _qml("components", "BuildInfoSection.qml")
    assert "ciRunUrl" in text, "CI/CD 卡片没接 ciRunUrl"
    assert "https://github.com/yixuan0826/RinLauncher" in text, "构建仓库卡片缺链接"
    assert "hasCiRun" in text, "CI/CD 卡片没做空值隐藏"


def test_buildInfo取不到时整组隐藏():
    text = _qml("components", "BuildInfoSection.qml")
    assert "hasBuildInfo" in text, "整组没有存在性判断"
    assert re.search(r"visible:\s*\w*\.?hasBuildInfo", text), "整组没有绑定到存在性判断"


# ── 4. 鸣谢页 ───────────────────────────────────────────────────

def test_鸣谢页三项与四个许可证入口():
    assert _exists("pages", "settings", "AcknowledgementSettingsPage.qml"), "鸣谢内容页还没建"
    assert _exists("pages", "settings", "AcknowledgementPage.qml"), "鸣谢包装页还没建"
    text = _qml("pages", "settings", "AcknowledgementSettingsPage.qml")
    for name in ("MiSans", "RinUI", "Lawnicons"):
        assert name in text, f"鸣谢页缺 {name}"
    # 四个入口由 licenses 数组驱动，键名与后端 LICENSE_FILES 对齐。
    assert "ConfigManager.openLicense(modelData.key)" in text, "许可证入口没接 openLicense"
    for key in ("rinlauncher", "rinui", "lawnicons", "misans"):
        assert f'"key": "{key}"' in text, f"licenses 数组缺 {key}"


# ── 5. 缩放开关 ─────────────────────────────────────────────────

def test_窗口页有跟随系统缩放开关():
    text = _qml("pages", "settings", "WindowSettingsPage.qml")
    assert "windowScaleMode" in text, "窗口页没接 windowScaleMode"
    assert "跟随系统缩放" in text, "缺开关文案"
    assert '"system"' in text, "缺 system 取值"


# ── 6. Win10 圆角（QML 侧配合） ────────────────────────────────

def test_启动台圆角半径向窗口region暴露():
    text = _qml("CompactWindow.qml")
    assert "readonly property int surfaceRadius" in text, "surfaceRadius 丢了"
    assert "radius: compact.surfaceRadius" in text, "卡片圆角没跟 surfaceRadius 走"
    assert "regionRadiusChanged" in text, "surfaceRadius 变化没有对外信号"
    assert "_update_compact_region" in text, "没写清 Python 侧的 region 依赖"
