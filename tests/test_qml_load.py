"""QML 加载门禁：``qml/`` 下每个文件都要能被真实引擎编译。

``qmllint`` 不校验「给不存在的属性赋值」。1.2.11 的 ``RiskConfirmDialog.qml`` 在
``TextInput`` 上写了 ``placeholderText``：lint 59 个文件全绿、CI 全绿，用户点开
更新页直接白屏。这里把同一份检查挂进 pytest，本地忘记跑脚本也跑不掉。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_every_qml_file_compiles() -> None:
    """脚本自身非零退出即失败；它内部会打印出具体文件与 Qt 报错。"""
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "check_qml_load.py")],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=ROOT, check=False)
    assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
