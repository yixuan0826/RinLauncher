"""可清理文件的扫描与删除（纯逻辑，不 import Qt）。

设置 → 存储页与恢复窗口共用：先 ``scan`` 出「可清理」清单与占用字节，用户
确认后 ``run`` 删除。所有删除都吞 ``OSError`` 并记进 ``failed``，绝不因一个
文件删不掉而中断整轮清理。

清理目标：

* ``<app_root>/_internal/`` —— PyInstaller 1.2.3 及更早的遗留目录；
* ``<app_root>/backup-*`` —— 旧修复机制的备份目录（已改用 repair.zip）；
* ``<app_root>/old.zip`` —— 1.1.8 及更早的回滚包；
* ``<config_dir>/updates/`` 下的下载包、解包目录与残留脚本；
* ``<config_dir>/thumbnails/`` —— 开始菜单缩略图缓存。
"""

import logging
import shutil
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

#: ``updates/`` 下固定名字的残留（旧安装 / 恢复脚本）。
#: 不包含 ``repair-next.zip``：它是「本次更新要落成 repair.zip」的原始包，
#: 安装脚本落盘失败时还要靠它补生成，清理或启动 autoclean 误删会让修复能力
#: 永久丢失。安装脚本成功后自己会删掉它。
UPDATE_FILES: tuple[str, ...] = (
    "apply-update.ps1",
    "restore-backup.ps1",
)


def _size(path: Path) -> int:
    """文件取 st_size，目录递归求和；读不到的部分按 0 算，不抛异常。"""
    try:
        if path.is_file():
            return int(path.stat().st_size)
        if not path.is_dir():
            return 0
        total = 0
        for child in path.rglob("*"):
            try:
                if child.is_file():
                    total += int(child.stat().st_size)
            except OSError:
                continue
        return total
    except OSError:
        return 0


def _entry(path: Path, kind: str) -> dict[str, Any]:
    return {
        "name": path.name,
        "path": str(path),
        "bytes": _size(path),
        "kind": kind,
    }


def scan(app_root: Path, config_dir: Path) -> dict[str, Any]:
    """列出可清理项；不存在的路径直接跳过。"""
    root = Path(app_root)
    config = Path(config_dir)
    items: list[dict[str, Any]] = []

    def add(path: Path, kind: str) -> None:
        try:
            if not path.exists():
                return
        except OSError:
            return
        items.append(_entry(path, kind))

    add(root / "_internal", "legacy")
    for path in sorted(root.glob("backup-*")):
        add(path, "backup")
    add(root / "old.zip", "legacy")

    updates = config / "updates"
    if updates.is_dir():
        for path in sorted(updates.glob("staging-*")):
            add(path, "update")
        for path in sorted(updates.glob("rollback-*.zip")):
            add(path, "update")
        for path in sorted(updates.glob("RinLauncher-*.zip")):
            add(path, "update")
        for name in UPDATE_FILES:
            add(updates / name, "update")

    add(config / "thumbnails", "thumb")

    return {"items": items, "bytes": sum(item["bytes"] for item in items)}


def run(items: list[dict[str, Any]]) -> dict[str, Any]:
    """删除 ``scan`` 给出的项，返回实际释放字节与成功 / 失败的名字。"""
    freed = 0
    removed: list[str] = []
    failed: list[str] = []
    for item in items or []:
        row = item if isinstance(item, dict) else {}
        name = str(row.get("name") or "")
        raw = str(row.get("path") or "")
        if not raw:
            failed.append(name)
            continue
        path = Path(raw)
        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
        except OSError:
            logger.debug("无法删除 %s", path, exc_info=True)
            failed.append(name or path.name)
            continue
        freed += max(0, int(row.get("bytes") or 0))
        removed.append(name or path.name)
    return {"freed": freed, "removed": removed, "failed": failed}
