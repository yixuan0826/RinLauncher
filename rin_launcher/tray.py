"""System tray icon.

Qt 没有 QML 托盘元素，所以托盘常驻 Python：一个 ``QSystemTrayIcon``。

右键菜单**不用**原生 ``QMenu`` 的外观：它在 Windows 上是方角系统窗口，QSS 的
圆角只会露出方形底色，和启动台右键菜单那套自绘浮层对不上。外观一律交给 QML 的
``CompactMenuWindow``，Python 这边只负责可靠地拿到「用户点了托盘」这件事，
用两条独立路径互为兜底：

* ``activated`` —— 左键 ``Trigger`` / 双击 ``DoubleClick`` / 右键 ``Context``。
* ``QMenu.aboutToShow`` —— 挂一个隐藏的空菜单，Qt 自己在右键时调它的
  ``popup()``，这个信号一定会到，不依赖托盘消息窗口。

为什么要两条：Windows 上 ``activated`` 的前提是托盘消息窗口收到
``WM_TRAYICON``，而任务栏 ``explorer.exe`` 以普通完整性运行，**不能**向以
管理员身份运行的进程发送该消息（UIPI 拦截）。那种情况下图标照样显示在托盘里，
点左键点右键却永远没有反应 —— 症状和「托盘坏了」一模一样。
``diagnostics()`` 把这个状态记进启动日志，省得下次再从零猜。
"""

import ctypes
import logging
import sys
import time
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QTimer, Signal
from PySide6.QtGui import QCursor, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

logger = logging.getLogger(__name__)

#: 两条右键路径触发同一件事时，这个时间窗内只认第一次。
_CONTEXT_DEDUPE_SECONDS = 0.25

#: ``QSystemTrayIcon.activated`` 的 reason 名字，日志里看着直观。
_REASON_NAMES = {
    QSystemTrayIcon.Trigger: "Trigger",
    QSystemTrayIcon.DoubleClick: "DoubleClick",
    QSystemTrayIcon.Context: "Context",
    QSystemTrayIcon.MiddleClick: "MiddleClick",
}


def _is_elevated() -> bool:
    """当前进程是否以管理员身份运行。

    非 Windows 恒为 False。取不到时也按 False 处理 —— 这条只用于诊断日志，
    不值得为它抛异常。
    """
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # pragma: no cover - 仅 Windows 且 API 异常时
        return False


def describe_tray_support() -> dict[str, object]:
    """托盘能力快照：启动日志与关于页的诊断区都用它。

    ``elevated`` 与 ``available`` 同时为真但点击没反应，就是 UIPI 拦了
    托盘消息，解决方案只能是让程序以普通权限运行。
    """
    info: dict[str, object] = {
        "available": QSystemTrayIcon.isSystemTrayAvailable(),
        "supportsMessages": QSystemTrayIcon.supportsMessages(),
        "elevated": _is_elevated(),
    }
    if sys.platform == "win32":
        try:
            info["sessionId"] = int(
                ctypes.windll.kernel32.WTSGetActiveConsoleSessionId())
        except Exception:
            info["sessionId"] = -1
    return info


class TrayIcon(QObject):
    """Wraps QSystemTrayIcon and exposes its menu as signals."""

    toggleLauncherRequested = Signal()
    # 右键：全局坐标，交给 QML 弹菜单。
    contextMenuRequested = Signal(int, int)

    def __init__(self, icon_path: Path, parent: QObject | None = None):
        super().__init__(parent)
        self._icon_path = Path(icon_path)
        self._tray: QSystemTrayIcon | None = None
        # 只管「右键被按下」，外观交给 QML；它从不显示出来。
        self._menu: QMenu | None = None
        self._last_context_at = 0.0

    @property
    def available(self) -> bool:
        return QSystemTrayIcon.isSystemTrayAvailable()

    @property
    def started(self) -> bool:
        """True while the icon is on screen (used to decide hide-vs-quit)."""
        return self._tray is not None

    def start(self, title: str = "Rin Launcher") -> bool:
        """Create and show the tray icon. Returns False when unsupported."""
        if self._tray is not None:
            return True
        if not self.available:
            logger.warning("No system tray on this platform, skipping the tray icon")
            return False

        icon = QIcon(str(self._icon_path)) if self._icon_path.is_file() else QIcon()
        if icon.isNull():
            # 图标是空的时托盘里会留一个不可见的占位，用户以为「程序没启动」。
            logger.warning("Tray icon resource is missing: %s", self._icon_path)

        self._tray = QSystemTrayIcon(icon, self)
        self._tray.setToolTip(title)
        self._tray.activated.connect(self._on_activated)

        # 第二条右键路径：Qt 在右键时会自己调这个菜单的 popup()，于是
        # aboutToShow 一定发出。菜单本身在下一轮事件循环里立刻收起，
        # 用户看不到系统方角菜单，只看得到 QML 浮层。
        self._menu = QMenu()
        self._menu.aboutToShow.connect(self._on_menu_about_to_show)
        self._tray.setContextMenu(self._menu)

        self._tray.show()
        support = describe_tray_support()
        logger.info("Tray icon ready: %s", support)
        if support["available"] and support["elevated"]:
            # 记一条 warning：这是「托盘点了没反应」最常见的原因。
            logger.warning(
                "程序以管理员身份运行；Windows 会拦截任务栏投递的托盘点击消息，"
                "鼠标点击可能完全没有反应。若出现该现象，请改用普通权限运行。")
        return True

    def stop(self) -> None:
        if self._menu is not None:
            self._menu.close()
            self._menu.deleteLater()
            self._menu = None
        if self._tray is not None:
            self._tray.hide()
            self._tray.setContextMenu(None)
            # 父对象还是 TrayIcon；不 deleteLater 的话反复开关托盘会攒下一串隐藏图标。
            self._tray.deleteLater()
            self._tray = None

    def show_message(self, title: str, text: str) -> None:
        if self._tray is not None:
            self._tray.showMessage(title, text, QSystemTrayIcon.Information, 3000)

    def diagnostics(self) -> dict[str, object]:
        """托盘当前状态，写进启动日志。"""
        info = describe_tray_support()
        info["started"] = self.started
        return info

    # ------------------------------------------------------------------
    # 事件
    # ------------------------------------------------------------------
    def _on_activated(self, reason) -> None:
        label = _REASON_NAMES.get(reason, str(reason))
        logger.info("Tray activated: %s", label)
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.toggleLauncherRequested.emit()
        elif reason == QSystemTrayIcon.Context:
            self._emit_context_menu()

    def _on_menu_about_to_show(self) -> None:
        # 原生菜单只用来收事件，立刻收起来，别让它真的挡在屏幕上。
        if self._menu is not None:
            QTimer.singleShot(0, self._hide_native_menu)
        logger.debug("Tray context menu requested via aboutToShow")
        self._emit_context_menu()

    def _hide_native_menu(self) -> None:
        if self._menu is not None:
            self._menu.hide()

    def _emit_context_menu(self) -> None:
        """两条路径汇聚点：同一时间窗内只发一次。"""
        now = time.monotonic()
        if now - self._last_context_at < _CONTEXT_DEDUPE_SECONDS:
            return
        self._last_context_at = now
        pos: QPoint = QCursor.pos()
        logger.info("Tray context menu at (%d, %d)", pos.x(), pos.y())
        self.contextMenuRequested.emit(pos.x(), pos.y())
