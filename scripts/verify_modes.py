"""三种窗口形态、OOBE 与个性化设置的真机验收。

配置目录切到 build/verify-modes/data，不碰用户的真实设置。
"""

# 先补 sys.path 再导入项目包，导入顺序由这里显式豁免。
# ruff: noqa: E402, I001

import json
import shutil
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PySide6.QtCore import QEventLoop, QObject, QTimer
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtQml import QQmlExpression
from PySide6.QtWidgets import QApplication

import RinUI  # noqa: F401
import rin_launcher.config_manager as cm_module
from rin_launcher.main import Launcher, _setup_logging

OUTPUT = PROJECT_ROOT / "build" / "verify-modes"
DATA = OUTPUT / "data"


def wait(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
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


def actual_theme(window: Any) -> str:
    """从窗口引擎里读实际主题；抓图底色要跟着主题走，否则白字会糊在白底上。"""
    expression = QQmlExpression(
        window.engine.rootContext(), window.root_window, "ThemeManager.get_theme()")
    value = expression.evaluate()
    return str(value[0]) if isinstance(value, tuple) else str(value)


def grab(window: Any, name: str, background: str = "#cdd8e4") -> str:
    image = window.grabWindow()
    if image.isNull():
        return ""
    image.setDevicePixelRatio(1.0)
    canvas = QImage(image.size(), QImage.Format_ARGB32)
    canvas.fill(QColor(background))
    painter = QPainter(canvas)
    painter.drawImage(0, 0, image)
    painter.end()
    path = OUTPUT / f"{name}.png"
    canvas.save(str(path))
    return str(path)


def main() -> int:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(DATA, ignore_errors=True)
    DATA.mkdir(parents=True, exist_ok=True)
    cm_module.resolve_config_dir = lambda: DATA

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    launcher = Launcher(app)
    _setup_logging(launcher.config_manager)
    cm = launcher.config_manager
    cm.updateSettings({
        "compactMode": "normal", "windowCorner": "bottom-right",
        "windowOffsetX": 0, "windowOffsetY": 0,
        "compactTransparency": 82, "miniTransparency": 30,
        "shortcutArrowGlobal": False,
        "startMinimized": False,
    })
    # 迷你模式只取前三个固定应用；没有槽位就看不出单行布局。
    report: dict[str, Any] = {"screenshots": {}, "modes": {}, "failures": []}
    added: list[str] = []
    for name, target in (("记事本", "notepad.exe"),
                         ("资源管理器", "explorer.exe"),
                         ("计算器", "calc.exe")):
        ok = cm.addLauncherSlot(0, {
            "kind": "action", "label": name,
            "action": {"type": "file", "target": target},
        })
        if ok:
            added.append(name)
        else:
            report["failures"].append(f"添加槽位失败: {name}")
    report["slots_added"] = added
    if not launcher.create_compact_window():
        return 1
    launcher.show_compact()
    wait(900)
    compact = launcher.compact.root_window
    report["theme"] = actual_theme(launcher.compact)
    backdrop = "#1f1f1f" if report["theme"] == "Dark" else "#f3f3f3"
    report["screenshots"]["normal"] = grab(compact, "normal", backdrop)
    # 云母背景在抓图里是透明的：合成底色必须跟主题一致，否则深色主题的浅色文字
    # 会被糊在默认的浅蓝灰底上，截图根本看不清。
    cm.updateSettings({"compactMode": "mini"})
    wait(700)
    launcher.show_compact()
    wait(500)
    report["modes"]["mini"] = {
        "width": compact.width(), "height": compact.height(),
        "mode": compact.property("windowMode"),
    }
    report["screenshots"]["mini"] = grab(compact, "mini", backdrop)

    cm.updateSettings({"compactMode": "normal"})
    wait(500)

    # OOBE：四步都抓一遍；关掉再打开必须回到第 0 步并重读配置。
    if launcher.show_oobe():
        oobe = launcher.oobe.root_window
        wait(800)
        steps: list[int] = []
        for step in range(4):
            oobe.setProperty("step", step)
            wait(350)
            steps.append(int(oobe.property("step")))
            report["screenshots"][f"oobe-step{step}"] = grab(
                oobe, f"oobe-step{step}", backdrop)
        report["oobe_steps"] = steps
        if steps != [0, 1, 2, 3]:
            report["failures"].append(f"OOBE 步骤切换异常: {steps}")
        oobe.setProperty("step", 3)
        oobe.hide()
        wait(350)
        if not launcher.show_oobe():
            report["failures"].append("OOBE 第二次打开失败")
        else:
            wait(500)
            report["oobe_reopen_step"] = int(oobe.property("step"))
            if report["oobe_reopen_step"] != 0:
                report["failures"].append(
                    f"OOBE 重开后没有回到第 0 步: {report['oobe_reopen_step']}")
            report["screenshots"]["oobe"] = grab(oobe, "oobe", backdrop)
            oobe.hide()
    else:
        report["failures"].append("OOBE 窗口打开失败")

    # 个性化页
    if launcher.ensure_settings_window():
        launcher.settings.root_window.show()
        wait(900)
        page = launcher.settings.root_window.findChild(QObject, "settingsPage")
        if page is not None:
            page.setProperty("currentIndex", 1)
            # 切页是异步的：currentPageUrl 在 StackView.replace 之前就更新了，
            # 要等 StackView.currentItem 真换成目标页（与 verify_ui 同一套判断）。
            if not wait_for_page(launcher.settings, "PersonalizationPage.qml",
                                 "PersonalizationPage"):
                report["failures"].append("个性化页切页超时")
            wait(350)
            report["screenshots"]["personalization"] = grab(
                launcher.settings.root_window, "personalization", backdrop)
        else:
            report["failures"].append("找不到 settingsPage 代理对象")
        launcher.settings.root_window.hide()
    else:
        report["failures"].append("设置窗口创建失败")

    report["ok"] = not report["failures"]
    (OUTPUT / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    launcher.quit()
    wait(300)
    sys.stdout.flush()
    # 同 verify_ui：RinUI 的浅色/深色监听线程在解释器退出时来不及收尾，
    # 会把退出码带成 0xC0000409。报告已经落盘，直接结束进程。
    import os

    os._exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    raise SystemExit(main())
