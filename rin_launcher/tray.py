"""System tray icon.

Qt 没有 QML 托盘元素，所以托盘常驻 Python：一个 ``QSystemTrayIcon``。

右键菜单**不用**原生的 ``QMenu``：它在 Windows 上是方角系统窗口，QSS 的
圆角只会露出方形底色，和启动台右键菜单那套自绘浮层对不上。这里只把右键
事件和鼠标位置抛出去，交给 QML 用同一个 ``CompactMenuWindow`` 渲染。
左键单击 / 双击仍然转发成「切换小窗」。
"""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QCursor, QIcon
from PySide6.QtWidgets import QSystemTrayIcon

logger = logging.getLogger(__name__)


class TrayIcon(QObject):
    """Wraps QSystemTrayIcon and exposes its menu as signals."""

    toggleLauncherRequested = Signal()
    # 右键：全局坐标，交给 QML 弹菜单。
    contextMenuRequested = Signal(int, int)

    def __init__(self, icon_path: Path, parent: QObject | None = None):
        super().__init__(parent)
        self._icon_path = Path(icon_path)
        self._tray: QSystemTrayIcon | None = None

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

        self._tray = QSystemTrayIcon(icon, self)
        self._tray.setToolTip(title)
        # 不挂 contextMenu：挂了之后右键只弹原生菜单，收不到 activated(Context)。
        self._tray.activated.connect(self._on_activated)
        self._tray.show()
        logger.info("Tray icon ready")
        return True

    def stop(self) -> None:
        if self._tray is not None:
            self._tray.hide()
            self._tray.setContextMenu(None)
            self._tray = None

    def show_message(self, title: str, text: str) -> None:
        if self._tray is not None:
            self._tray.showMessage(title, text, QSystemTrayIcon.Information, 3000)

    def _on_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.toggleLauncherRequested.emit()
        elif reason == QSystemTrayIcon.Context:
            pos = QCursor.pos()
            self.contextMenuRequested.emit(pos.x(), pos.y())
