"""真机 UI 验证：在真实桌面上启动三个窗口并抓图。

测试窗口全部压到 Z 序最底（``HWND_BOTTOM`` + ``WS_EX_NOACTIVATE``），不会挡住
用户正在用的窗口；抓图走 ``QQuickWindow.grabWindow()``，窗口被别的窗口盖住也
能拿到内容。结果写到 ``build/verify-ui/``。

用法：``python scripts/verify_ui.py``
"""

# 先补好 sys.path 再导入项目包，和 main.py 一样整份文件豁免 E402。
# ruff: noqa: E402
import ctypes
import json
import sys
from ctypes import wintypes
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import RinUI  # noqa: F401
from PySide6.QtCore import QEventLoop, QMetaObject, QObject, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtQml import QQmlComponent, QQmlExpression
from PySide6.QtWidgets import QApplication

from rin_launcher import __version__
from rin_launcher.effects import apply_bottom_layer
from rin_launcher.main import Launcher, _setup_logging

OUTPUT_DIR = PROJECT_ROOT / "build" / "verify-ui"
DWMWA_WINDOW_CORNER_PREFERENCE = 33
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008
WS_EX_NOACTIVATE = 0x08000000


def wait(milliseconds: int) -> None:
    """跑事件循环等一会儿：窗口要真正渲染出第一帧才能抓图。"""
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()


def page_ready(settings: Any, object_name: str) -> bool:
    """NavigationView 的 currentPage 在替换前就更新了，要等 StackView 真的换成目标页。"""
    expression = QQmlExpression(
        settings.engine.rootContext(), settings.root_window,
        "(function () {"
        " function findStack(item) {"
        " var kids = item.children || [];"
        " for (var i = 0; i < kids.length; ++i) {"
        " var c = kids[i];"
        " if (c.currentItem !== undefined && c.busy !== undefined) return c;"
        " var r = findStack(c);"
        " if (r) return r;"
        " }"
        " return null;"
        " }"
        " var stack = findStack(navigationView);"
        " return !!(stack && !stack.busy && stack.currentItem"
        f" && stack.currentItem.objectName === '{object_name}');"
        "})()")
    value = expression.evaluate()
    return bool(value[0]) if isinstance(value, tuple) else bool(value)


def wait_for_page(settings: Any, url_suffix: str, object_name: str,
                  attempts: int = 40) -> bool:
    for _ in range(attempts):
        wait(150)
        current = str(settings.root_window.property("currentPageUrl") or "")
        if current.endswith(url_suffix) and page_ready(settings, object_name):
            return True
    return False


def grab(window: Any, name: str, background: str = "#cdd8e4") -> str:
    """抓窗口内容，并合成到一块纯色底上（云母背景在抓图里是透明的）。"""
    image = window.grabWindow()
    if image.isNull():
        return ""
    # grabWindow 的图带着 DPR；直接 drawImage 会按逻辑尺寸缩放，抓图会糊。
    image.setDevicePixelRatio(1.0)
    canvas = QImage(image.size(), QImage.Format_ARGB32)
    canvas.fill(QColor(background))
    painter = QPainter(canvas)
    painter.drawImage(0, 0, image)
    painter.end()
    path = OUTPUT_DIR / f"{name}.png"
    canvas.save(str(path))
    return str(path)


def actual_theme(window: Any) -> str:
    """从窗口引擎里读实际主题；抓图底色要跟着主题走，否则白字会糊在白底上。"""
    expression = QQmlExpression(
        window.engine.rootContext(), window.root_window, "ThemeManager.get_theme()")
    value = expression.evaluate()
    return str(value[0]) if isinstance(value, tuple) else str(value)


def window_info(window: Any) -> dict[str, Any]:
    """窗口样式与 Win11 圆角偏好。"""
    hwnd = int(window.winId())
    user32 = ctypes.windll.user32
    ex_style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    corner = ctypes.c_int(-1)
    try:
        ctypes.windll.dwmapi.DwmGetWindowAttribute(
            hwnd, DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(corner), ctypes.sizeof(corner))
    except Exception:
        pass
    return {
        "hwnd": hwnd,
        "rect": [rect.left, rect.top, rect.right, rect.bottom],
        "noactivate": bool(ex_style & WS_EX_NOACTIVATE),
        "toolwindow": bool(ex_style & WS_EX_TOOLWINDOW),
        "topmost": bool(ex_style & WS_EX_TOPMOST),
        "corner_preference": corner.value,
    }


def pin_to_bottom(window: Any) -> None:
    """真机测试专用：窗口不抢焦点、不盖住用户窗口。"""
    window.setFlags(window.flags() | Qt.WindowStaysOnBottomHint
                    | Qt.WindowDoesNotAcceptFocus)
    window.show()
    apply_bottom_layer(window)


def main() -> int:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    launcher = Launcher(app)
    _setup_logging(launcher.config_manager)
    report: dict[str, Any] = {"version": __version__, "screenshots": {}}

    # ── 小窗 ──
    if not launcher.create_compact_window():
        report["error"] = "compact window failed"
        (OUTPUT_DIR / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return 1
    launcher.show_compact()
    wait(900)
    compact = launcher.compact.root_window
    backdrop = "#1f1f1f" if actual_theme(launcher.compact) == "Dark" else "#f3f3f3"
    report["theme"] = actual_theme(launcher.compact)
    report["compact"] = window_info(compact)
    report["screenshots"]["compact"] = grab(compact, "compact", backdrop)

    # 迷你形态留一张图，方便回归单行布局。
    compact.setProperty("windowMode", "mini")
    wait(320)
    report["screenshots"]["compact-mini"] = grab(compact, "compact-mini", backdrop)
    compact.setProperty("windowMode", "normal")
    wait(320)

    storage = launcher.config_manager.getStorageInfo()
    report["storage"] = {
        "label": storage.get("label"),
        "path": storage.get("path"),
        "isDrive": storage.get("isDrive"),
        "available": storage.get("available"),
    }

    slots = launcher.config_manager.getLauncherSlots()
    report["slots"] = {
        "panel": len([slot for slot in slots if slot.get("row") == 0]),
        "storage": len([slot for slot in slots if slot.get("row") == 1]),
    }

    # ── 磁贴三档：切换档位后看面板算出来的每行格数与行数 ──
    panel = compact.findChild(QObject, "panel")
    if panel is not None:
        tiles: dict[str, Any] = {}
        for mode in ("small", "medium", "large"):
            compact.setProperty("tileSizeMode", mode)
            wait(120)
            tiles[mode] = {
                "perLine": panel.property("perLine"),
                "rows": panel.property("rows"),
                "tile": round(float(panel.property("tileSize") or 0), 1),
            }
        compact.setProperty("tileSizeMode", "medium")
        wait(120)
        report["tiles"] = tiles

    # ── 开始菜单数据 + UWP 图标入库 ──
    # 1.1.11 起扫描在后台线程，验收脚本要先触发并等它完成。
    launcher.config_manager.refreshStartMenuApps()
    for _ in range(30):
        wait(500)
        if not launcher.config_manager.startMenuLoading:
            break
    apps = launcher.config_manager.startMenuApps
    kinds: dict[str, int] = {}
    for item in apps:
        kinds[item["kind"]] = kinds.get(item["kind"], 0) + 1
    uwp = [item for item in apps if item["kind"] == "uwp"]
    report["start_menu"] = {
        "total": len(apps),
        "kinds": kinds,
        "uwp_with_icon": sum(1 for item in uwp if item.get("icon")),
        "uwp_total": len(uwp),
    }
    if uwp and uwp[0].get("icon"):
        source = Path(str(uwp[0]["icon"])[len("file:"):])
        key = launcher.config_manager._icon_from_path(source, notify=False)
        report["uwp_icon_import"] = {
            "app": uwp[0]["name"],
            "key": key,
            "exists": bool(key) and Path(key[len("file:"):]).is_file(),
        }
        if key:
            Path(key[len("file:"):]).unlink(missing_ok=True)

    # ── 编辑窗口 + 开始菜单选择器 ──
    if launcher.ensure_editor_window():
        editor = launcher.editor
        pin_to_bottom(editor.root_window)
        wait(700)
        report["editor"] = window_info(editor.root_window)
        report["screenshots"]["editor"] = grab(editor.root_window, "editor", backdrop)

        # 开始菜单对话框改成按需加载：先让编辑页把 Loader 激活，对象才会出现在树里。
        editor_page = editor.root_window.findChild(QObject, "launcherSettingsPage")
        if editor_page is not None:
            QQmlExpression(editor.engine.rootContext(), editor_page,
                           "openStartMenu()").evaluate()
            wait(500)
        dialog = editor.root_window.findChild(QObject, "startMenuDialog")
        report["start_menu_dialog_found"] = dialog is not None
        if dialog is not None:
            if not bool(dialog.property("visible")):
                QMetaObject.invokeMethod(dialog, "open")
            wait(800)
            visible = dialog.property("apps") or []
            filtered = dialog.property("visibleApps")
            try:
                filtered_count = len(filtered.toVariant())
            except Exception:
                filtered_count = -1
            app_list = editor.root_window.findChild(QObject, "startMenuAppList")
            report["start_menu_dialog"] = {
                "visible": bool(dialog.property("visible")),
                "apps": len(visible),
                "filtered": filtered_count,
                "listCount": app_list.property("count") if app_list is not None else -1,
            }
            report["screenshots"]["start_menu_dialog"] = grab(
                editor.root_window, "start-menu-dialog", backdrop)
            # 1.2.12 起搜索只剩这里的正则过滤：非法正则按字面量回退并显示提示。
            search_field = editor.root_window.findChild(QObject, "startMenuSearchField")
            report["start_menu_search_field"] = search_field is not None
            if search_field is not None:
                hint = editor.root_window.findChild(QObject, "startMenuSearchHint")
                total = len(dialog.property("apps") or [])
                search_field.setProperty("text", "(")
                wait(250)
                app_list = editor.root_window.findChild(QObject, "startMenuAppList")
                hits = int(app_list.property("count")) if app_list is not None else -1
                report["start_menu_search"] = {
                    "total": total,
                    "invalidQuery": "(",
                    "fallbackHits": hits,
                    "listCount": hits,
                    "hint": str(hint.property("text")) if hint is not None else "",
                }
                search_field.setProperty("text", "")
                wait(200)
            QMetaObject.invokeMethod(dialog, "reject")
            wait(150)

        editor.root_window.hide()
    else:
        report["editor_error"] = True

    # ── 设置窗口 ──
    if launcher.ensure_settings_window():
        settings = launcher.settings
        pin_to_bottom(settings.root_window)
        wait(800)
        report["settings"] = window_info(settings.root_window)
        report["screenshots"]["settings"] = grab(
            settings.root_window, "settings", backdrop)

        # 更新页：真拉一次 Release 列表，确认能拿到版本、下拉有内容。
        updater = launcher.update_manager
        try:
            updater._check_worker()
        except Exception as exc:  # 断网时不该把整个验收带崩
            report["update_error"] = str(exc)
        wait(400)
        report["update"] = {
            "labels": list(updater.releaseLabels),
            "selected": updater.selectedRelease.get("version", ""),
            "state": updater.state,
            "message": updater.message,
            "lastError": updater.lastError,
        }

        page = settings.root_window.findChild(QObject, "settingsPage")
        report["notifications"] = launcher.config_manager.getNotificationSettings()[
            "categories"]
        if page is not None:
            # sections 顺序：0 通用 / 1 个性化 / 2 窗口 / 3 通知 / 4 更新 /
            # 5 备份 / 6 存储 / 7 关于 / 8 鸣谢。
            names = ["general", "personalization", "window", "notification",
                     "update", "backup", "storage", "about", "acknowledgement"]
            targets = ["GeneralPage.qml", "PersonalizationPage.qml",
                       "WindowPage.qml", "NotificationPage.qml", "UpdatePage.qml",
                       "BackupPage.qml", "StoragePage.qml", "AboutPage.qml",
                       "AcknowledgementPage.qml"]
            # 切页是异步的：只写 currentIndex 时左侧高亮立刻变、右侧内容还没跟上；
            # 只查 currentPageUrl 也不够 —— 它在 stackView.replace 之前就更新了，
            # 页面组件还没建好时会抓到上一页。要等 StackView 的 currentItem 真换成目标页。
            stalled: list[str] = []
            for index, section in enumerate(names):
                name = f"settings-{section}"
                page.setProperty("currentIndex", index)
                if not wait_for_page(settings, targets[index],
                                     targets[index].removesuffix(".qml")):
                    stalled.append(name)
                # 页面到位之后再给一帧，让布局与图片解码落定。
                wait(350)
                report["screenshots"][name] = grab(
                    settings.root_window, name, backdrop)
            report["settings_page_stalled"] = stalled
            page.setProperty("currentIndex", 0)
            wait(600)

        # 离线包安装确认弹窗只在「选择本地 zip」之后出现，验收脚本碰不到那条
        # 真实路径，这里单独造一个实例抓图 —— 它在 1.2.11 崩过一次。
        risk_component = QQmlComponent(
            settings.engine,
            QUrl.fromLocalFile(str(PROJECT_ROOT / "qml" / "dialogs"
                                   / "RiskConfirmDialog.qml")))
        if risk_component.isError():
            report["risk_dialog_error"] = [
                error.toString() for error in risk_component.errors()]
        else:
            risk = risk_component.create()
            if risk is not None:
                risk.setProperty("phrase", "我确认执行并自担风险")
                risk.setProperty("x", 240)
                risk.setProperty("y", 180)
                risk.setProperty("visible", True)
                wait(400)
                report["screenshots"]["risk-dialog"] = grab(
                    risk, "risk-dialog", backdrop)
                risk.deleteLater()

        # 最小尺寸 900×620 下再抓一次更新页：AGENTS.md 5.3 要求最后一张卡片
        # 能滚到、不被底边裁切，而更新页是全套设置里最长的一页。
        settings.root_window.resize(900, 620)
        wait(600)
        if page is not None:
            page.setProperty("currentIndex", 4)
            wait_for_page(settings, "UpdatePage.qml", "UpdatePage")
        wait(350)
        report["screenshots"]["settings-update-min"] = grab(
            settings.root_window, "settings-update-900x620", backdrop)
        settings.root_window.resize(1040, 760)
        wait(400)
        settings.root_window.hide()
    else:
        report["settings_error"] = True

    # ── 恢复模式窗口 ──
    if launcher.create_recovery_window():
        recovery = launcher.recovery
        pin_to_bottom(recovery.root_window)
        wait(700)
        report["recovery"] = {
            "window": window_info(recovery.root_window),
            "info": launcher.config_manager.getRecoveryInfo(),
        }
        report["screenshots"]["recovery"] = grab(
            recovery.root_window, "recovery", backdrop)
        recovery.root_window.hide()
    else:
        report["recovery_error"] = True

    # ── 动作执行（不弹窗的安全命令） ──
    report["action_exec"] = launcher.config_manager.action_executor.execute({
        "type": "file",
        "target": "cmd.exe",
        "arguments": "/c exit 0",
        "working_dir": "",
        "run_as": "user",
    })

    (OUTPUT_DIR / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))

    launcher.quit()
    wait(250)
    sys.stdout.flush()
    # RinUI 的浅色/深色监听线程在解释器退出时偶尔来不及收尾，直接结束进程
    # 避免 “QThread: Destroyed while thread is still running” 把退出码带成 1。
    import os

    os._exit(0)


if __name__ == "__main__":
    sys.exit(main())
