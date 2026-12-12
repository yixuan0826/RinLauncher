"""QML 静态加载检查：用真实 QQmlEngine 编译 ``qml/`` 下每一个文件。

``qmllint`` 不校验「给不存在的属性赋值」这类类型错误 —— 1.2.11 的
``RiskConfirmDialog.qml`` 在 ``TextInput`` 上写 ``placeholderText`` 就是这么漏出去的：
qmllint 59 个文件全绿、CI 全绿，用户一开更新页直接白屏。
Qt 自己在 QQmlComponent 编译阶段就会抛
``Cannot assign to non-existent property``，所以这里把每个文件都喂给引擎编一遍。

不去 ``import RinUI``：CI 的 Windows runner 是无交互会话，执行 RinUI 的包初始化
会直接抛异常（``lint_qml.py`` 的 ``find_spec`` 也是同一个理由）。RinUI 的
``Theme`` / ``Utils`` 都是 QML 单例，只靠 import path 就够。

用法：``python scripts/check_qml_load.py``；有问题时非零退出。
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

# 引擎只要 QGuiApplication，不需要窗口；无头机器也能跑。
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QUrl  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlComponent, QQmlEngine  # noqa: E402

QML_ROOT = ROOT / "qml"


def find_rinui_root() -> Path | None:
    """定位 pip 安装的 RinUI，**不执行它的初始化代码**（同 ``lint_qml.py``）。"""
    spec = importlib.util.find_spec("RinUI")
    if spec is None or not spec.origin:
        return None
    return Path(spec.origin).resolve().parent.parent


def main() -> int:
    rinui_root = find_rinui_root()
    if rinui_root is None:
        print("RinUI is not installed; run pip install -r requirements.txt", file=sys.stderr)
        return 2

    files = sorted(QML_ROOT.rglob("*.qml"))
    if not files:
        print("no QML files found", file=sys.stderr)
        return 2

    app = QGuiApplication(sys.argv)  # noqa: F841  引擎需要 QCoreApplication 先存在
    engine = QQmlEngine()
    # `import RinUI` 解析的是 site-packages 下那个同名目录，所以 import path 要指到它的父级。
    engine.addImportPath(str(rinui_root))
    engine.addImportPath(str(QML_ROOT))

    in_ci = os.environ.get("GITHUB_ACTIONS") == "true"
    failures: list[tuple[str, list[str]]] = []
    for path in files:
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(path)))
        # 引用了其它组件的文件可能是异步加载，等它到底再判断。
        while component.isLoading():
            app.processEvents()
        if component.isError():
            failures.append((path.relative_to(ROOT).as_posix(),
                             [error.toString().strip() for error in component.errors()]))

    if failures:
        for name, errors in failures:
            if in_ci:
                print(f"::error file={name},line=1::QML load failed")
            print(f"--- {name}", file=sys.stderr)
            for error in errors:
                print(f"  {error}", file=sys.stderr)
        print(f"QML load: {len(files)} files, {len(failures)} failed", file=sys.stderr)
        return 1

    print(f"QML load: {len(files)} files, 0 failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
