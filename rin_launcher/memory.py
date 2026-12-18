"""进程内存整理：把工作集页交还给系统。

QML 页面销毁后，Qt / 系统堆往往把释放的内存留在进程工作集里不还给系统；
设置页这类「一次创建几千个 QML 对象、切换时整页销毁重建」的界面尤其明显。
``EmptyWorkingSet`` 把当前进程的工作集页换出（数据仍在提交内存里，访问时
由系统按需换回），任务管理器里的「内存」随之回落。

只在明确的空闲点（切换设置页后、关闭设置 / 编辑窗口后、卸载重对话框后）
调用一次；不要在渲染循环或鼠标事件里反复调。
"""

import logging
import sys

logger = logging.getLogger(__name__)


def trim_working_set() -> bool:
    """Windows 上把当前进程的工作集页换出；其他平台无操作。"""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        handle = kernel32.GetCurrentProcess()
        empty = getattr(kernel32, "K32EmptyWorkingSet", None)
        if empty is None:
            empty = ctypes.WinDLL("psapi", use_last_error=True).EmptyWorkingSet
        empty.argtypes = [wintypes.HANDLE]
        empty.restype = wintypes.BOOL
        return bool(empty(handle))
    except (OSError, AttributeError):
        logger.debug("无法整理工作集（EmptyWorkingSet 调用失败）", exc_info=True)
        return False
