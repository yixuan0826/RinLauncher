"""通知：类别 × 渠道的投递与设置。

从 ``config_manager`` 拆出来（1.2.8）：通知只依赖 ``notifications`` 与
``notification_registration``，和配置读写本身无关。
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Slot

from rin_launcher import notification_registration, notifications, runtime, toast
from rin_launcher.config_schema import NOTIFY_CATEGORIES, NOTIFY_CHANNELS

logger = logging.getLogger(__name__)

#: 随包资源根；注册系统通知时要取这里的图标。
ASSETS_DIR = runtime.bundle_root() / "assets"


class NotifyMixin:
    """见模块说明。"""

    @Slot(str, str)
    def notify(self, message: str, severity: str = "info") -> None:
        """Let QML raise a toast through the same path the backend uses."""
        self.notifyEvent("system", message, severity)

    def attachTraySink(self, sink: Callable[[str, str], Any] | None) -> None:
        """登记托盘气泡的出口；托盘关掉时传 None 即可。"""
        self._tray_sink = sink

    def notifyEvent(self, category: str, message: str,
                    severity: str = "info") -> None:
        """按「类别 × 渠道」投递一条通知。

        错误与警告强制补一条应用内提示：渠道全关时用户至少还能在界面上看到。
        托盘 / 系统通知失败都不影响应用内提示。
        """
        text = str(message or "").strip()
        if not text:
            return
        category = category if category in NOTIFY_CATEGORIES else "system"
        channels = dict(self._notification_channels(category))
        if severity in ("error", "warning"):
            channels["toast"] = True
        if channels.get("toast"):
            self.showToast.emit(text, severity)
        if channels.get("tray"):
            sink = self._tray_sink
            if sink is not None:
                try:
                    sink(text, severity)
                except Exception:
                    logger.debug("Tray notification failed", exc_info=True)
        if channels.get("native"):
            toast.show("Rin Launcher", text)

    def _notification_channels(self, category: str) -> dict[str, bool]:
        return notifications.channels_for(self._config, category)

    @Slot(result="QVariantMap")
    def getNotificationSettings(self) -> dict[str, Any]:
        """通知设置页的数据：类别列表、渠道列表，以及每个格子的当前值。"""
        section = self._config.get("notifications")
        values = section if isinstance(section, dict) else {}
        categories: list[dict[str, Any]] = []
        for key, label in NOTIFY_CATEGORIES.items():
            channels = values.get(key) if isinstance(values.get(key), dict) else {}
            categories.append({
                "key": key,
                "label": label,
                "channels": {name: bool(channels.get(name, name == "toast"))
                             for name in NOTIFY_CHANNELS},
            })
        return {
            "categories": categories,
            "channels": [{"key": key, "label": label}
                         for key, label in NOTIFY_CHANNELS.items()],
            "nativeAvailable": sys.platform == "win32",
        }

    @Slot(result="QVariantMap")
    def registerSystemNotification(self) -> dict[str, Any]:
        """创建带 AUMID 的开始菜单快捷方式，并立即发一条测试通知。"""
        result = notification_registration.register(str(ASSETS_DIR / "icon.ico"))
        self.showToast.emit(str(result.get("message") or ""),
                            "success" if result.get("ok") else "error")
        return result

    @Slot(str, str, bool, result=bool)
    def setNotificationChannel(self, category: str, channel: str,
                               enabled: bool) -> bool:
        if category not in NOTIFY_CATEGORIES or channel not in NOTIFY_CHANNELS:
            return False
        section = self._config.setdefault("notifications", notifications.defaults())
        if not isinstance(section, dict):
            section = notifications.defaults()
            self._config["notifications"] = section
        entry = section.setdefault(category, {"toast": True, "tray": False,
                                              "native": False})
        entry[channel] = bool(enabled)
        saved = self.save(changed="settings")
        if saved:
            self.notificationsChanged.emit()
        return saved
