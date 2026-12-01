"""配置备份：手动 / 自动备份、恢复、清理。

从 ``config_manager`` 拆出来（1.2.8）：备份是独立的一条生命周期，只依赖
配置目录与 ``backups`` 模块，和 QML 门面无关。
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml
from PySide6.QtCore import Slot

from rin_launcher import backups as backup_store
from rin_launcher import drives, runtime
from rin_launcher.config_schema import _clamp_int

logger = logging.getLogger(__name__)

#: 备份文件要落盘的位置（与 config_manager 的 ASSETS_DIR 同一个根）。
ASSETS_DIR = runtime.bundle_root() / "assets"
#: 自动备份保留份数的上限，来自 backups 模块的唯一来源。
AUTO_BACKUP_KEEP = backup_store.AUTO_KEEP


def _human_size(size: float) -> str:
    """人类可读的体积文案；真正的格式化在 drives 里。"""
    return drives.human_size(size)


class BackupMixin:
    """见模块说明。"""

    @Slot(result=str)
    def backupNow(self) -> str:
        """手动备份一份配置，返回备份文件路径（失败为空串）。"""
        return self._create_backup(manual=True)

    @Slot(result="QVariantMap")
    def getBackupInfo(self) -> dict[str, Any]:
        info = backup_store.describe(self.backup_dir)
        info.update({
            "dir": str(self.backup_dir),
            "autoKeep": AUTO_BACKUP_KEEP,
            "autoEnabled": bool(self._config["settings"].get("autoBackupEnabled", True)),
            "intervalDays": self._backup_interval_days(),
            "keepCount": self._backup_keep(),
        })
        return info

    @Slot()
    def openBackupFolder(self) -> None:
        self._reveal(self.backup_dir)

    @Slot(result="QVariantList")
    def listBackups(self) -> list[dict[str, Any]]:
        """最近的备份（手动 + 自动），按时间倒序，供设置页列表用。"""
        return [
            {
                "name": entry["name"],
                "manual": entry["manual"],
                "size": _human_size(entry["size"]),
                "time": entry["time"],
            }
            for entry in backup_store.list_entries(self.backup_dir)
        ]

    @Slot(str, result=bool)
    def restoreBackup(self, name: str) -> bool:
        """用指定备份覆盖配置。只认 backups 目录里的 .yaml，恢复前先兜底一份。"""
        file_name = Path(str(name or "")).name
        target = self.backup_dir / file_name
        if not file_name or target.suffix != ".yaml" or not target.is_file():
            self.showToast.emit("找不到这份备份", "warning")
            return False
        try:
            with open(target, encoding="utf-8") as handle:
                data = yaml.safe_load(handle) or {}
        except (OSError, yaml.YAMLError):
            logger.exception("备份无法解析: %s", target)
            self.showToast.emit("这份备份读不出来，原配置没有改动", "error")
            return False
        if not isinstance(data, dict) or "launcher" not in data:
            self.showToast.emit("这不是 Rin Launcher 的配置备份", "warning")
            return False
        # 先把当前配置存一份手动备份：恢复错了还能退回来。
        self._create_backup(manual=True, silent=True)
        candidate = self._normalize(dict(data))
        if not self.save(candidate, changed="all"):
            self.showToast.emit("恢复失败，原配置未改动", "error")
            return False
        self.applyRuntimeSettings()
        logger.info("Restored backup %s", target.name)
        self.showToast.emit("已恢复备份", "success")
        return True

    @Slot(str, result=bool)
    def deleteBackup(self, name: str) -> bool:
        file_name = Path(str(name or "")).name
        target = self.backup_dir / file_name
        if not file_name or target.suffix != ".yaml" or not target.is_file():
            return False
        try:
            target.unlink()
        except OSError:
            logger.exception("Failed to delete backup %s", target)
            self.showToast.emit("备份删不掉，可能正在被占用", "error")
            return False
        self.backupChanged.emit()
        self.showToast.emit("已删除备份", "success")
        return True

    @Slot(result="QVariantMap")
    def clearBackups(self) -> dict[str, Any]:
        """清空全部备份；返回最新的存储占用。"""
        removed = backup_store.clear(self.backup_dir)
        self.backupChanged.emit()
        self.showToast.emit(f"已删除 {removed} 份备份", "success" if removed else "info")
        return self.getStorageUsage()

    def _rotate_backups(self, keep: int = 10) -> None:
        backup_store.rotate(self.backup_dir, self.config_file, keep)

    def _create_backup(self, *, manual: bool, silent: bool = False) -> str:
        if not self.config_file.is_file():
            return ""
        target = backup_store.create(self.backup_dir, self.config_file, manual=manual)
        if target is None:
            if not silent:
                self.showToast.emit("备份失败，可以看看日志", "error")
            return ""

        if not manual:
            backup_store.prune_auto(self.backup_dir, self._backup_keep())
        self.backupChanged.emit()
        if not silent:
            self.showToast.emit(
                "已创建手动备份" if manual else "已创建自动备份", "success")
        logger.info("Created %s backup: %s", "manual" if manual else "auto", target)
        return str(target)

    def _backup_keep(self) -> int:
        """自动备份保留份数：配置被手改坏时也不能让备份页/轮转抛异常。"""
        return _clamp_int(
            self._config["settings"].get("autoBackupKeep"), AUTO_BACKUP_KEEP, 1, 100)

    def _backup_interval_days(self) -> int:
        return _clamp_int(
            self._config["settings"].get("autoBackupIntervalDays"), 7, 1, 365)

    def _maybe_auto_backup(self) -> None:
        """按设置里的间隔补一份自动备份；启动与每 6 小时各检查一次。"""
        if not bool(self._config["settings"].get("autoBackupEnabled", True)):
            return
        age = backup_store.newest_age_seconds(self.backup_dir)
        if age is not None and age < self._backup_interval_days() * 24 * 60 * 60:
            return
        self._create_backup(manual=False, silent=True)
