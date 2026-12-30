"""设置 / 启动台 / 系统类 QML 接口的 mixin 拆分（1.2.12）。

按 1.2.8 拆 config_backup / config_notify / config_thumbs 的同一约定：
只搬运方法，不改 QML 看到的 Slot / Property 名称；共用状态仍在
``ConfigManager.__init__`` 里初始化，常量与工具函数从 ``config_manager`` 复用。
"""

import logging
import shutil
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any

from PySide6.QtCore import Slot
from PySide6.QtWidgets import QFileDialog

from rin_launcher.config_manager import (
    PANEL_CAPACITY,
    PATH_CACHE_LIMIT,
    PATH_STATE_TTL,
    ROW_PANEL,
    ROW_STORAGE,
    SLOT_ACTION,
    SLOT_KIND_LABELS,
    SLOT_KINDS,
    SLOT_PATH,
    SLOT_TOOL,
    STORAGE_TTL,
    TOOL_CATALOG,
    TOOL_ICONS,
    TOOL_TITLES,
    UNREACHABLE_NETWORK_CACHE_LIMIT,
    UNREACHABLE_NETWORK_TTL,
    _drive_details,
    _human_size,
    _list_drives,
    _new_slot,
    _removable_devices,
    _sanitize_inline_action,
)
from rin_launcher.config_schema import _derive_action_name
from rin_launcher.icon_store import IconStore

logger = logging.getLogger(__name__)



class LauncherMixin:
    """启动台槽位 / 图标 / 槽位编辑 / 存储卡片的 QML 接口。"""

    # ── 启动台槽位 ────────────────────────────────────────────────────
    @staticmethod
    def _is_network_path(path: Path) -> bool:
        text = str(path)
        return text.startswith("\\\\") or text.startswith("//")

    def _path_state(self, target: Path) -> tuple[bool, bool, int, int, int]:
        """路径的 exists/is_file/容量，带 TTL 缓存。

        GUI 线程（小窗 2.5 秒轮询、编辑页每敲一个字符）不能反复对一个断开的
        UNC 共享做同步 I/O：失败结果也缓存一分钟，网络路径不再读 disk_usage。
        """
        key = str(target)
        now = time.monotonic()
        cached = self._path_cache.get(key)
        if cached is not None and now - cached[0] < PATH_STATE_TTL:
            self._path_cache.move_to_end(key)
            return cached[1], cached[2], cached[3], cached[4], cached[5]
        self._path_cache.pop(key, None)
        blocked = self._unreachable_network_paths.get(key)
        if blocked is not None and now - blocked < UNREACHABLE_NETWORK_TTL:
            self._unreachable_network_paths.move_to_end(key)
            return False, False, 0, 0, 0
        self._unreachable_network_paths.pop(key, None)

        started = time.monotonic()
        try:
            exists = target.exists()
            is_file = bool(exists and target.is_file())
        except OSError:
            exists = is_file = False
        if self._is_network_path(target):
            # 网络路径首查失败或慢：60 秒内不再重试，避免小窗定时器反复卡住。
            if not exists or time.monotonic() - started > 0.5:
                self._unreachable_network_paths[key] = now
                self._unreachable_network_paths.move_to_end(key)
                for path, stamp in tuple(self._unreachable_network_paths.items()):
                    if now - stamp >= UNREACHABLE_NETWORK_TTL:
                        del self._unreachable_network_paths[path]
                while len(self._unreachable_network_paths) > UNREACHABLE_NETWORK_CACHE_LIMIT:
                    self._unreachable_network_paths.popitem(last=False)

        total = free = percent = 0
        usage_path = target.parent if is_file else target
        if exists and not self._is_network_path(usage_path):
            try:
                usage = shutil.disk_usage(usage_path)
            except OSError:
                logger.debug("Cannot read usage of %s", usage_path)
            else:
                total = usage.total
                free = usage.free
                percent = round(usage.used / usage.total * 100) if usage.total else 0
        self._path_cache[key] = (now, exists, is_file, total, free, percent)
        self._path_cache.move_to_end(key)
        for path, value in tuple(self._path_cache.items()):
            if now - value[0] >= PATH_STATE_TTL:
                del self._path_cache[path]
        while len(self._path_cache) > PATH_CACHE_LIMIT:
            self._path_cache.popitem(last=False)
        return exists, is_file, total, free, percent

    def _resolve_slot(self, slot: dict[str, Any]) -> dict[str, Any] | None:
        """把槽位解析成界面直接能画的一条数据；动作不完整时返回 None。"""
        kind = slot["kind"]
        resolved = dict(slot)
        override_icon = slot.get("icon") or ""
        override_label = slot.get("label") or ""

        if kind == SLOT_ACTION:
            inline = slot.get("action")
            if not isinstance(inline, dict) or not inline:
                return None
            resolved.update(
                name=override_label or _derive_action_name(inline),
                icon=override_icon or "",
                type=inline.get("type", ""),
                target=inline.get("target", ""),
                arguments=inline.get("arguments", ""),
                working_dir=inline.get("working_dir", ""),
                keyboard_steps=inline.get("keyboard_steps") or [],
                admin=inline.get("run_as") == "admin",
                inlineAction=True,
            )
        elif kind == SLOT_TOOL:
            key = slot.get("key", "")
            resolved.update(
                name=override_label or TOOL_TITLES.get(key, key),
                icon=override_icon or TOOL_ICONS.get(key, ""),
            )
        elif kind == SLOT_PATH:
            raw = str(slot.get("path") or "")
            expanded = str(Path(raw).expanduser()) if raw else ""
            target = Path(expanded) if expanded else None
            exists, is_file, total, free, percent = self._path_state(target) if target \
                else (False, False, 0, 0, 0)
            path_type = str(slot.get("pathType") or ("file" if is_file else "disk"))
            total_text = _human_size(total) if total else ""
            free_text = _human_size(free) if free else ""
            resolved.update(
                name=override_label or (
                    target.name if target else "未设置路径"),
                icon=override_icon or (
                    "ic_fluent_document_20_regular" if is_file
                    else "ic_fluent_folder_open_20_regular"),
                path=expanded,
                pathType=path_type,
                isFile=is_file,
                exists=exists,
                total=total_text,
                free=free_text,
                percent=percent,
            )
        if resolved.get("inlineAction"):
            resolved["kindLabel"] = "动作"
        else:
            resolved["kindLabel"] = SLOT_KIND_LABELS.get(kind, kind)
        return resolved

    @Slot(result="QVariantList")
    def getLauncherSlots(self) -> list[dict]:
        """小窗要画的所有槽位（按配置顺序，带 row）；引用失效的会被跳过。

        结果里带上 ``rowIndex``（这一格在本行**原始**列表里的序号）：界面上显示的
        是解析后的列表，编辑 / 删除时要用原始下标才能对上配置里的同一个对象。
        """
        resolved = []
        row_counters: dict[int, int] = {}
        for slot in self._config["launcher"]["slots"]:
            row = int(slot.get("row", 0))
            index = row_counters.get(row, 0)
            row_counters[row] = index + 1
            item = self._resolve_slot(slot)
            if item is not None:
                item["rowIndex"] = index
                resolved.append(item)
        return resolved

    @Slot(result="QVariantList")
    def getToolCatalog(self) -> list[dict]:
        return [{"key": key, "title": title, "icon": icon}
                for key, title, icon in TOOL_CATALOG]

    @Slot(result="QVariantList")
    def getDrives(self) -> list[dict]:
        """本机磁盘列表，给「磁盘」槽位的选择器用。"""
        return _list_drives()

    @Slot(result="QVariantList")
    def getRawLauncherSlots(self) -> list[dict]:
        """编辑器用的原始槽位（不做解析），编辑时要按 row 分组的原始下标。"""
        return [dict(slot) for slot in self._config["launcher"]["slots"]]

    @Slot(result=str)
    def getLauncherStoragePath(self) -> str:
        """第三行那张存储卡片配置的目录（原始值，空串表示用主目录）。"""
        return str(self._config["launcher"].get("storagePath") or "")

    @Slot(result="QVariantMap")
    def getStorageInfo(self) -> dict[str, Any]:
        """第三行的存储卡片：路径、显示名与容量。结果带短缓存，避免反复问系统。

        盘根显示卷标（如 ``课件``），普通文件夹显示目录名 —— 两者都不显示盘符。
        配置的路径不可用时只标记 ``available=False``，不再偷偷换成主目录，免得
        用户以为自己在看另一块盘。
        """
        now = time.monotonic()
        if self._storage_cache and now - self._storage_cache[0] < STORAGE_TTL:
            return self._storage_cache[1]

        path = self._storagePath()
        drive = _drive_details(path)
        label = (drive.get("label") or drive.get("kindLabel") or "磁盘") if drive \
            else (path.name or str(path))
        info: dict[str, Any] = {
            "path": str(path),
            "label": label,
            "isDrive": bool(drive),
            "drive": drive.get("root", ""),
            "kind": drive.get("kind", ""),
            "kindLabel": drive.get("kindLabel", ""),
            "free": "",
            "total": "",
            "percent": 0,
            "available": False,
        }
        if self._is_network_path(path):
            # 网络路径不读容量：断开的 SMB 会让 GUI 线程卡到超时。exists()
            # 也走同一份缓存，失败结果一分钟内不再重试。
            info["available"] = self._path_state(path)[0]
        else:
            try:
                usage = shutil.disk_usage(path)
            except OSError:
                logger.warning("Cannot read disk usage of %s", path)
            else:
                info["available"] = True
                info["free"] = _human_size(usage.free)
                info["total"] = _human_size(usage.total)
                info["percent"] = round(usage.used / usage.total * 100) if usage.total else 0

        self._storage_cache = (now, info)
        return info

    @Slot(result="QVariantMap")
    def refreshStorageInfo(self) -> dict[str, Any]:
        """丢掉缓存重新读一次（磁盘挂载/卸载后手动刷新用）。

        小窗可见时每 2.5 秒调一次：本地路径缓存可以失效（U 盘刚插上要立刻出现），
        但断网 / 不可达网络路径的 60 秒负缓存必须保留，否则死 UNC 路径会每 2.5 秒
        在 GUI 线程重新做一次 SMB 超时。
        """
        self._storage_cache = None
        self._removable_cache = None
        self._path_cache = OrderedDict(
            (key, value) for key, value in self._path_cache.items()
            if self._is_network_path(Path(key))
        )
        return self.getStorageInfo()

    def _storagePath(self) -> Path:
        """存储卡片配置的路径；留空表示用户主目录。"""
        raw = str(self._config["launcher"].get("storagePath") or "").strip()
        return Path(raw).expanduser() if raw else Path.home()

    @Slot(result=str)
    def pickFolder(self) -> str:
        path = QFileDialog.getExistingDirectory(None, "选择文件夹", str(Path.home()))
        return path or ""

    @Slot(str)
    def openPath(self, path: str) -> None:
        target = Path(path).expanduser()
        if not target.exists():
            self.showToast.emit(f"路径不存在：{target}", "warning")
            return
        self._reveal(target)

    @Slot(str, result=bool)
    def openSlot(self, path: str) -> bool:
        """打开一个 path 类槽位的目标，找不到就报一句。"""
        if not path:
            self.showToast.emit("这一格还没有设置目标", "warning")
            return False
        target = Path(path).expanduser()
        if not target.exists():
            self.showToast.emit(f"路径不存在：{target}", "warning")
            return False
        self._reveal(target)
        return True

    def _removable_devices(self) -> list[dict[str, Any]]:
        """可移动磁盘（按物理设备分组），带短缓存。"""
        now = time.monotonic()
        if self._removable_cache and now - self._removable_cache[0] < STORAGE_TTL:
            return self._removable_cache[1]
        devices = _removable_devices()
        self._removable_cache = (now, devices)
        return devices

    @Slot(result="QVariantList")
    def getRemovableDevices(self) -> list[dict]:
        """U 盘设备列表：设备名、合并容量与全部分区。"""
        return [dict(item) for item in self._removable_devices()]

    @Slot(result=bool)
    def openRemovableDrive(self) -> bool:
        """打开第一个 U 盘（含多分区）的全部盘符。"""
        devices = self._removable_devices()
        paths = list(devices[0].get("paths") or []) if devices else []
        if not paths:
            self.showToast.emit("没有检测到可移动磁盘", "warning")
            return False
        for raw in paths:
            path = Path(raw)
            if path.exists():
                self._reveal(path)
        return True

    # ── 图标 ──────────────────────────────────────────────────────────
    @Slot(result="QStringList")
    def getBundledIcons(self) -> list[str]:
        """Names of the icon marks shipped under assets/icons/lawnicons."""
        return self._icons.bundled()

    @Slot(result="QVariantList")
    def getCustomIcons(self) -> list[dict]:
        """用户自己的图标库：导入的位图/矢量 + 从程序里抽出来的。"""
        return self._icons.custom()

    def _icon_notify(self, message: str, severity: str) -> None:
        self.showToast.emit(message, severity)

    def _import_icon_file(self, path: str, notify: bool = True) -> str:
        """把一张图片（svg / png / ico / …）复制进图标库，返回它的 icon key。"""
        return self._icons.import_file(path, notify=notify)

    @Slot(result=str)
    def importIcon(self) -> str:
        """把用户挑的图片复制进图标库，返回它的 icon key。"""
        path = IconStore.pick_image()
        return self._import_icon_file(path) if path else ""

    def _icon_from_path(self, source: Path, notify: bool) -> str:
        """从一个具体文件取图标；取不到返回空串。"""
        return self._icons.from_path(source, notify)

    def _extract_icon_file(self, path: str, notify: bool = True) -> str:
        """从程序 / 快捷方式 / DLL 里抽出图标，落成文件存进图标库。"""
        return self._icons.extract(path, notify=notify)

    @Slot(str, result=str)
    def acquireIcon(self, path: str) -> str:
        """「从文件获取图标」的统一入口：程序走提取，图片走导入。

        支持 exe / dll / lnk（跟随快捷方式目标）与 ico / svg / png / jpg / bmp。
        """
        return self._icons.acquire(path)

    @Slot(result=str)
    def pickIconSource(self) -> str:
        """挑一个「图标来源」文件：程序、快捷方式或图片都行。"""
        return IconStore.pick_source()

    @Slot(str, result=bool)
    def deleteCustomIcon(self, key: str) -> bool:
        """删掉图标库里的一张图；配置里还在引用它的地方会退回默认图标。"""
        return self._icons.delete(key)

    # ------------------------------------------------------------------
    # Write API (called from QML)
    # ------------------------------------------------------------------
    # ── 槽位编辑 ──────────────────────────────────────────────────────
    def _slots(self) -> list[dict[str, Any]]:
        return self._config["launcher"]["slots"]

    def _build_slot(self, kind: str, row: int, payload: dict[str, Any]) -> dict[str, Any] | None:
        """按编辑器提交的表单拼一个合法槽位；kind 决定保留哪些字段。

        拼不出合法槽位时返回 None（调用方拒绝这次写入）。动作槽位必须带自己
        的完整定义 —— 以前缺内容时会静默换成「第一个条目」，相当于把用户刚
        填的东西吃掉，所以现在宁可保存失败也不替换。
        """
        created = _new_slot(kind, row)
        created["label"] = str(payload.get("label") or "")
        created["icon"] = str(payload.get("icon") or "")
        if kind == SLOT_ACTION:
            inline = _sanitize_inline_action(payload.get("action"))
            if inline is None:
                return None
            created["action"] = inline
        elif kind == SLOT_TOOL:
            key = str(payload.get("key") or "")
            if key not in TOOL_ICONS:
                return None
            created["key"] = key
        elif kind == SLOT_PATH:
            path = str(payload.get("path") or "").strip()
            if not path:
                return None
            target = Path(path).expanduser()
            path_type = str(payload.get("pathType") or "").strip()
            if path_type not in ("disk", "file"):
                path_type = "file" if target.is_file() else "disk"
            created["path"] = path
            created["pathType"] = path_type

        # 没指定图标时替程序 / 快捷方式抽一张，省得小窗上全是空白格子。
        # 抽图标是「顺手好事」，不能因为它失败就毁掉整个保存。
        try:
            self._auto_fill_icon(created)
        except Exception:
            logger.exception("Auto icon extraction failed for %r", created.get("label"))
        return created

    def _auto_fill_icon(self, slot: dict[str, Any]) -> None:
        """槽位没图标时，试着从它的目标文件里抽一张（只认程序 / 快捷方式）。"""
        if slot.get("icon"):
            return
        action = slot.get("action") if slot["kind"] == SLOT_ACTION else None
        if isinstance(action, dict) and action.get("type") == "file":
            target = str(action.get("target") or "").strip().strip('"')
        elif slot["kind"] == SLOT_PATH:
            target = str(slot.get("path") or "")
        else:
            return
        # 带占位符 / 环境变量的目标现在解不出来，抽图标留到下次编辑再说。
        if not target or "{" in target or "%" in target:
            return
        path = Path(target).expanduser()
        if not path.is_file() or path.suffix.lower() not in (".exe", ".lnk", ".ico"):
            return
        key = self._extract_icon_file(str(path), notify=False)
        if key:
            slot["icon"] = key

    def _panel_slots(self) -> list[dict[str, Any]]:
        """面板上的槽位（小窗按行平分渲染成上下两排）。"""
        return [slot for slot in self._slots() if slot["row"] == ROW_PANEL]

    def _panel_full(self) -> bool:
        return len(self._panel_slots()) >= PANEL_CAPACITY

    @Slot(result="QVariantMap")
    def getLauncherPanelUsage(self) -> dict[str, Any]:
        """面板的容量与占用，给编辑器判断「还能不能再加一格」。"""
        return {"capacity": PANEL_CAPACITY, "used": len(self._panel_slots())}

    @Slot(int, "QVariantMap", result=bool)
    def addLauncherSlot(self, row: int, slot: dict) -> bool:
        """在面板末尾追加一格（或给存储区加一个入口）。面板满时拒绝并提示。"""
        slot = dict(slot)
        kind = str(slot.get("kind") or SLOT_ACTION)
        if kind not in SLOT_KINDS:
            return False
        row = ROW_PANEL if int(row) <= ROW_PANEL else ROW_STORAGE
        if row == ROW_STORAGE:
            # 存储行两张卡片（存储位置 + U 盘）钉死：不新增、不删除、不移动。
            return False
        if row == ROW_PANEL and self._panel_full():
            self.showToast.emit(f"面板最多放 {PANEL_CAPACITY} 格，先删一格再加。", "warning")
            return False
        built = self._build_slot(kind, row, slot)
        if built is None:
            return False
        self._slots().append(built)
        return self.save(changed="launcher")

    @Slot(int, int, "QVariantMap", result=bool)
    def updateLauncherSlot(self, row: int, index: int, slot: dict) -> bool:
        """改第 ``row`` 行第 ``index`` 个槽位（index 是该行内的原始序号）。

        类型也可以改：``kind`` 变了就按新类型重建字段，旧的无关字段会被丢掉。
        """
        target = self._row_slot(row, index)
        if target is None or int(row) == ROW_STORAGE:
            # 存储行只允许通过 setLauncherStoragePath 改路径，卡片本身不动。
            return False
        slot = dict(slot)
        kind = str(slot.get("kind") or target.get("kind") or SLOT_ACTION)
        if kind not in SLOT_KINDS:
            return False
        updated = self._build_slot(kind, int(target.get("row", 0)), slot)
        if updated is None:
            return False
        target.clear()
        target.update(updated)
        return self.save(changed="launcher")

    @Slot(int, int, result=bool)
    def deleteLauncherSlot(self, row: int, index: int) -> bool:
        target = self._row_slot(row, index)
        if target is None or int(row) == ROW_STORAGE:
            return False
        self._slots().remove(target)
        return self.save(changed="launcher")

    @Slot(int, int, int, result=bool)
    def moveLauncherSlot(self, row: int, index: int, delta: int) -> bool:
        """在第 ``row`` 行内前后挪一格。"""
        target = self._row_slot(row, index)
        if target is None or int(row) == ROW_STORAGE:
            return False
        slots = self._slots()
        position = slots.index(target)
        peers = [i for i, s in enumerate(slots) if s["row"] == row]
        order = peers.index(position)
        step = 1 if delta > 0 else -1
        other = -1
        target_order = order + step
        # 跳过解析不出来的坏槽位：界面上它们不显示，和它们交换等于没动。
        while 0 <= target_order < len(peers):
            candidate = peers[target_order]
            if self._resolve_slot(slots[candidate]) is not None:
                other = candidate
                break
            target_order += step
        if other < 0:
            return False
        # 和同行的另一格交换位置，行内顺序就是列表顺序。
        slots[position], slots[other] = slots[other], slots[position]
        return self.save(changed="launcher")

    def _row_slot(self, row: int, index: int) -> dict[str, Any] | None:
        """按「行的第几个」定位槽位，返回列表里的同一个对象（可直接改）。"""
        peers = [slot for slot in self._slots() if slot["row"] == row]
        if not 0 <= index < len(peers):
            return None
        return peers[index]

    @Slot(str, result=bool)
    def setLauncherStoragePath(self, path: str) -> bool:
        self._config["launcher"]["storagePath"] = str(path or "")
        return self.save(changed="launcher")
