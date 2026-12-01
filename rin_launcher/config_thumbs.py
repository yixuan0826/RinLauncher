"""开始菜单缩略图：队列、落盘与缓存维护。

从 ``config_manager`` 拆出来（1.2.8）。缩略图是纯文件活儿，慢且可失败，
单独成模块才好单独测。
"""

from __future__ import annotations

import logging
import shutil
import uuid
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QTimer, Slot
from PySide6.QtGui import QImage

logger = logging.getLogger(__name__)


class ThumbsMixin:
    """见模块说明。"""

    def _attach_cached_thumbs(self, apps: list[dict[str, Any]]) -> None:
        """把缩略图目录里已有的图直接挂到条目上（只查文件存在，不抽图）。"""
        for app in apps:
            if app.get("thumb"):
                continue
            cached = self._thumb_path(app)
            if cached is not None and cached.is_file():
                app["thumb"] = f"file:{cached}"

    def _needs_thumb(self, app: dict[str, Any]) -> bool:
        return not app.get("thumb")

    def _thumb_path(self, app: dict[str, Any]) -> Path | None:
        """按「来源路径 + 修改时间」算缓存键；同一个应用不会重复抽图标。"""
        source = Path(str(app.get("source") or ""))
        target = str(app.get("target") or "")
        stamp = ""
        if source.is_file():
            try:
                stamp = str(int(source.stat().st_mtime))
            except OSError:
                stamp = ""
        raw = f"{source}|{stamp}|{target}|{app.get('icon') or ''}"
        key = uuid.uuid5(uuid.NAMESPACE_URL, raw).hex
        return self.thumbnail_dir / f"{key}.png"

    @Slot()
    def startThumbnailQueue(self) -> None:
        """对话框关闭后再生缩略图：GUI 线程分批，不阻塞浏览。"""
        if not self._thumb_queue or self._thumb_timer is not None:
            return
        self._thumb_timer = QTimer(self)
        self._thumb_timer.setInterval(200)
        self._thumb_timer.timeout.connect(self._build_thumb_batch)
        self._thumb_timer.start()

    def _build_thumb_batch(self) -> None:
        if not self._thumb_queue:
            if self._thumb_timer is not None:
                self._thumb_timer.stop()
                self._thumb_timer.deleteLater()
                self._thumb_timer = None
            return
        changed = False
        for _ in range(2):
            if not self._thumb_queue:
                break
            app = self._thumb_queue.pop(0)
            cached = self._thumb_path(app)
            if cached is not None and cached.is_file():
                app["thumb"] = f"file:{cached}"
                changed = True
                continue
            key = self._make_thumb(app, cached)
            if key:
                app["thumb"] = key
                changed = True
        if changed:
            self._start_menu_view = None
            self.startMenuAppsChanged.emit()

    def _thumb_candidate(self, raw: str) -> Path | None:
        """把条目里的路径落成真实文件；``wsl.exe`` 这类裸命令走 PATH 解析。"""
        text = str(raw or "").strip().removeprefix("file:")
        if not text:
            return None
        path = Path(text)
        if path.is_file():
            return path
        found = shutil.which(text)
        return Path(found) if found else None

    @staticmethod
    def _save_thumbnail(origin: Path, target: Path) -> bool:
        """缩略图统一落成 PNG；小于 128 的源图放大，避免高分屏二次模糊。"""
        image = QImage(str(origin))
        if not image.isNull():
            if image.width() < 128 or image.height() < 128:
                image = image.scaled(
                    128, 128, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            return image.save(str(target), "PNG")
        try:
            shutil.copy2(origin, target)
            return True
        except OSError:
            logger.debug("缩略图缓存失败: %s", origin, exc_info=True)
            return False

    def _make_thumb(self, app: dict[str, Any], target: Path | None) -> str:
        if target is None:
            return ""
        icon = str(app.get("icon") or "")
        origin: Path | None = None
        temporary = False
        # 现成图片优先（UWP 包清单图标、WSA 的 IconLocation）。
        if icon.startswith("file:"):
            origin = self._thumb_candidate(icon)
        # 没有图片就从快捷方式 / 目标程序里抽：extract() 内部会依次试
        # IconLocation → 快捷方式本身 → 目标，覆盖 lnk / wsa / wsl。
        if origin is None:
            for candidate in (app.get("source"), app.get("target")):
                path = self._thumb_candidate(str(candidate or ""))
                if path is None:
                    continue
                extracted = self._icons.extract(str(path), notify=False)
                if extracted:
                    origin = Path(extracted.removeprefix("file:"))
                    temporary = True
                    break
        if origin is None:
            return ""
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if not self._save_thumbnail(origin, target):
                return ""
        finally:
            # 只有「为了缓存临时抽出来」的图标才删；用户图标库里的原图必须保留。
            if temporary and origin.parent == self.icon_dir and origin != target:
                origin.unlink(missing_ok=True)
        return f"file:{target}"
