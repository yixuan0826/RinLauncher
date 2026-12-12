"""冷启动分段计时（无头模式）。

用法::

    python scripts/bench_startup.py

不修改任何配置；窗口用 offscreen 平台渲染，只测「从进程开始到小窗可见」
这条主路径。数字只适合在同一台机器上做前后对比。
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

START = time.perf_counter()
MARKS: list[tuple[str, float]] = []


def mark(name: str) -> None:
    MARKS.append((name, (time.perf_counter() - START) * 1000))


mark("process-imports")

import RinUI  # noqa: E402,F401
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

mark("pyside-rinui-import")

from rin_launcher.main import Launcher  # noqa: E402

mark("app-imports")

app = QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
mark("qapplication")

launcher = Launcher(app)
mark("launcher-services")

if not launcher.create_compact_window():
    print("compact window failed", file=sys.stderr)
    raise SystemExit(1)
mark("compact-window-loaded")

launcher.show_compact()
app.processEvents()
mark("compact-window-visible")

# 首帧之后再量「用户点了设置 / 编辑」这条路径。三个窗口共享 QML 引擎之后，
# 这两段的耗时全看引擎里已经缓存了多少组件 —— 1.2.11 把 shared_engine 从
# False 改成 True，本机 offscreen 实测编辑窗口从 2334 ms 降到 840 ms。
launcher.create_editor_window()
app.processEvents()
mark("editor-window-loaded")

launcher.create_settings_window()
app.processEvents()
mark("settings-window-loaded")


def finish() -> None:
    launcher.quit()
    previous = 0.0
    for name, value in MARKS:
        print(f"{name:24s} {value:8.1f} ms  (+{value - previous:7.1f})")
        previous = value
    print(f"{'total':24s} {MARKS[-1][1]:8.1f} ms")


QTimer.singleShot(600, finish)
app.exec()
