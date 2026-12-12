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

def test_鸣谢页三张项目卡片带官网与许可证():
    assert _exists("pages", "settings", "AcknowledgementSettingsPage.qml"), "鸣谢内容页还没建"
    assert _exists("pages", "settings", "AcknowledgementPage.qml"), "鸣谢包装页还没建"
    text = _qml("pages", "settings", "AcknowledgementSettingsPage.qml")
    for name in ("MiSans", "RinUI", "Lawnicons"):
        assert name in text, f"鸣谢页缺 {name}"
    # 每张卡片补了官网与许可证键；键名必须与后端 LICENSE_FILES 对齐，
    # QML 侧改名不会报错，只会静默打开失败。
    for url in ("https://hyperos.mi.com/font/", "https://ui.rinlit.cn",
                "https://github.com/LawnchairLauncher/lawnicons"):
        assert url in text, f"鸣谢页缺官网 {url}"
    for key in ("misans", "rinui", "lawnicons"):
        assert f'"key": "{key}"' in text, f"credits 数组缺 {key}"
    assert "ConfigManager.openLicense(modelData.key)" in text, "许可证入口没接 openLicense"
    assert "Qt.openUrlExternally(modelData.url)" in text, "官网按钮没接 url"


def test_鸣谢页保留本项目许可证与页底三行():
    text = _qml("pages", "settings", "AcknowledgementSettingsPage.qml")

    # 独立的「本项目许可证」卡片：一行 MIT + 一个打开全文的按钮。
    assert 'title: qsTr("本项目许可证")' in text
    assert 'label: "Rin Launcher"' in text
    assert 'description: "MIT"' in text
    assert 'ConfigManager.openLicense("rinlauncher")' in text, "本项目许可证没接 openLicense"
    # 旧的四行「许可证」分组整块删掉：卡片上不再显示许可证文本标签，
    # 「在本项目」那种角色说明也不要了。
    assert "readonly property var licenses" not in text, "旧的 licenses 数组还在"
    assert '"role"' not in text, "鸣谢卡片还留着角色说明"
    # 页底三行是独立 Text（不是一整块），左对齐；❤️ 用原字符而不是 emoji 图片。
    for line in ("在此一并感谢为本项目提供灵感、技术和资金支持的朋友！",
                 "RinLauncher，由 yixuan0826 和 DeepSeek 用❤️编写",
                 "如果您觉得本项目用着还不错，还望 GitHub 上点亮 Star，谢谢！"):
        assert line in text, f"页底缺「{line}」"
    assert "其他依赖：pycaw" in text, "其他依赖的说明丢了"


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


# ── 7. 小窗存储卡：U 盘名两行、三张卡等高 ───────────────────────

def test_U盘卡名称两行且卡片高度自适应():
    text = _qml("components", "CompactStorageRow.qml")

    # U 盘名常常比卡片还宽：两行标题的写法照 CompactTile 抄，长单词照样能断。
    assert "wrapMode: Text.WrapAtWordBoundaryOrAnywhere" in text, "U 盘名没开两行"
    assert "maximumLineCount: 2" in text, "U 盘名没限制在两行"
    assert "elide: Text.ElideRight" in text, "第二行溢出没有省略号"
    assert "lineHeightMode: Text.FixedHeight" in text, "两行行高没有钉死"
    assert "lineHeight: root.nameLineHeight" in text, "行高没跟主题 token 走"
    # 占用信息那行仍是单行。
    assert "elide: Text.ElideMiddle" in text, "占用信息被改了换行"
    # 三张卡（固定存储 / U 盘 / 遗留路径）共用同一个高度，不能只有 U 盘卡变高。
    assert text.count("height: root.cardHeight") == 3, "三张卡片没有共用 cardHeight"
    # 高度不再是死值 66：按「名称两行 + 占用信息 + 占用条」算，再与旧值取大。
    assert "readonly property int cardHeight: Math.max(" in text, "cardHeight 还是死值"
    assert re.search(r"implicitHeight:[^=]{0,200}root\.cardHeight", text), "容器高度没跟着卡片长高"


# ── 8. 构建信息：本地构建警示卡与 buildOs ──────────────────────

def test_本地构建把CICD卡换成警示卡():
    text = _qml("components", "BuildInfoSection.qml")

    assert "isLocalBuild" in text, "没有本地构建判断"
    # 警示卡：caution 系配色 + 警告图标 + 去官方 Releases 的入口。
    assert "ic_fluent_warning_20_regular" in text, "警示卡没有警告图标"
    assert "systemCautionColor" in text, "警示卡没用 caution 配色"
    assert "https://github.com/yixuan0826/RinLauncher/releases/latest" in text
    assert "非官方分发版本，请到 GitHub Releases 下载官方构建以确保使用安全" in text
    # CI 构建的卡片内容保持原样，只在本地构建时让位。
    assert "visible: section.hasCiRun && !section.isLocalBuild" in text, "CI/CD 卡没按构建类型隐藏"


def test_构建系统显示buildOs且runner单独一行():
    text = _qml("components", "BuildInfoSection.qml")

    assert 'section.field("buildOs")' in text, "构建系统没接 buildOs"
    assert 'section.field("runner")' in text, "runner 丢了"
    assert text.index('field("buildOs")') < text.index('field("runner")'), \
        "buildOs 应排在 runner 之前"
