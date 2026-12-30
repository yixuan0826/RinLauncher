"""Configuration store for Rin Launcher.

Owns ``config.yaml`` and exposes it to QML through camelCase ``@Slot`` methods
(QML resolves the Python attribute name, so the QML-facing API *is* camelCase —
there is no separate snake_case layer).

改动只发对应的信号（``launcherChanged`` / ``settingsChanged``），不再一律发
``configChanged``：小窗、设置页各自只关心一块数据，少一次全量刷新就少一次
重复解析与重排。
"""

import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import weakref
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml
from PySide6.QtCore import (
    Property,
    QObject,
    Qt,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QDesktopServices, QGuiApplication

from rin_launcher import __codename__ as APP_CODENAME
from rin_launcher import __version__ as APP_VERSION
from rin_launcher import (
    app_mode,
    atomic,
    autostart,
    build_info,
    cleanup,
    drives,
    ecoqos,
    logging_setup,
    notifications,
    runtime,
    shell_tweaks,
    start_menu,
)
from rin_launcher import backups as backup_store
from rin_launcher.config_backup import BackupMixin
from rin_launcher.config_notify import NotifyMixin
from rin_launcher.config_schema import (
    AUTO_UPDATE_MODES,
    DEFAULT_SETTINGS,
    # 这两个是给调用方用的再导出（QML 门面、测试历来从这里取），
    # 本模块自己不再直接使用。
    NOTIFY_CATEGORIES,  # noqa: F401
    NOTIFY_CHANNELS,  # noqa: F401
    _action_steps,
    _clamp_int,
    _new_slot,
    _slot_row,
)
from rin_launcher.config_thumbs import ThumbsMixin
from rin_launcher.config_watcher import ConfigWatcher as _ConfigWatcher
from rin_launcher.elevation import (
    is_admin,
)
from rin_launcher.icon_store import IconStore
from rin_launcher.system_theme import read_system_accent_color

logger = logging.getLogger(__name__)

def _default_config_dir() -> Path:
    """用户配置目录：优先 %APPDATA%（漫游目录被企业重定向时也能跟着走）。"""
    roaming = os.environ.get("APPDATA", "").strip()
    base = Path(roaming) if roaming else Path.home() / "AppData" / "Roaming"
    return base / "RinLauncher"


DEFAULT_CONFIG_DIR = _default_config_dir()


def _normalize_bool(value: Any, default: bool) -> bool:
    """YAML 里写成字符串的布尔值（"false"）不能被 bool() 当成 True。"""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        text = value.strip().lower()
        if text == "true":
            return True
        if text == "false":
            return False
        return default
    if isinstance(value, (int, float)):
        return bool(value)
    return default
ASSETS_DIR = runtime.bundle_root() / "assets"
BUNDLED_ICON_DIR = ASSETS_DIR / "icons" / "lawnicons"
LICENSE_DIR = ASSETS_DIR / "licenses"
#: 鸣谢页的许可证入口：QML 传这个名字，映射到 assets/licenses/ 下的本地文件。
LICENSE_FILES = {
    "rinlauncher": "LICENSE-RinLauncher.txt",
    "rinui": "LICENSE-RinUI.txt",
    "lawnicons": "LICENSE-LawnIcons.txt",
    "misans": "LICENSE-MiSans.pdf",
}

# ── 常驻小窗的两块 ──────────────────────────────────────────────────
# 面板：一块「双行」的格子板（最多 PANEL_CAPACITY 格），小窗把它的槽位按行
# 平分渲染成上下两排；存储区：存储卡片 + 磁盘入口。槽位都写在 launcher.slots。
ROW_PANEL = 0        # 双行面板
ROW_STORAGE = 1      # 存储与磁盘
PANEL_CAPACITY = 10  # 面板最多固定几格

# 行语义随版本变化：<3 的配置里 0/1/2 是老的「常用应用 / 快捷功能 / 存储与
# 磁盘」，读入时按 ROW_ 常量迁到新模型（见 _normalize）。
CONFIG_VERSION = 3

SLOT_ACTION = "action"   # 一格完整的动作（程序 / 命令 / 网址 / 按键）
SLOT_TOOL = "tool"       # 内置功能
SLOT_PATH = "path"       # 打开任意文件 / 文件夹 / 磁盘
# U 盘不占槽位：小窗存储区固定画一张卡（见 CompactStorageRow.qml），
# 不可增删改。老配置里的 `kind: usb` 读入时直接丢掉。

SLOT_KINDS: tuple = (SLOT_ACTION, SLOT_TOOL, SLOT_PATH)

# 内置功能。(key, 标题, Fluent 图标名)
TOOL_CATALOG: tuple = (
    ("launcherPage", "启动台设置", "ic_fluent_apps_20_regular"),
    ("settings", "设置", "ic_fluent_settings_20_regular"),
    ("configFolder", "配置目录", "ic_fluent_folder_open_20_regular"),
    ("configFile", "配置文件", "ic_fluent_document_text_20_regular"),
    ("reload", "重载配置", "ic_fluent_arrow_sync_20_regular"),
    ("elevate", "提权重启", "ic_fluent_shield_20_regular"),
    ("hide", "隐藏小窗", "ic_fluent_eye_off_20_regular"),
    ("quit", "退出程序", "ic_fluent_power_20_regular"),
)
TOOL_ICONS: dict[str, str] = {key: icon for key, _title, icon in TOOL_CATALOG}
TOOL_TITLES: dict[str, str] = {key: title for key, title, _icon in TOOL_CATALOG}

# 槽位 kind 的展示信息，给编辑器的下拉用。
SLOT_KIND_LABELS: dict[str, str] = {
    SLOT_ACTION: "动作",
    SLOT_TOOL: "内置功能",
    SLOT_PATH: "打开路径",
}

# 槽位不再引用任何外部条目：动作直接写在槽位里（内联）。
ACTION_TYPES: tuple = ("file", "cmd", "url", "uwp", "keyboard")
# 旧版「键鼠模拟」已降级为「按键模拟」：读到旧类型名就迁成 keyboard，
# 旧字段 keymouse_steps 中的鼠标步骤直接跳过（执行端不再认识它）。
LEGACY_ACTION_TYPES: dict[str, str] = {"keymouse": "keyboard"}
# 用户自建图标的落盘目录（导入的 svg/png/ico、从程序里抽出来的图标都放这儿）。
ICON_STORE_NAME = "icons"
# 磁盘容量这种系统调用有成本；小窗每 2 秒轮询一次，缓存留 1.5 秒就够
# （同一次刷新里不重复问系统，又不会让插拔 U 盘等上半分钟）。
STORAGE_TTL = 1.5
# 槽位路径的 exists()/disk_usage() 会卡在断开的网络盘上；GUI 线程每 2.5 秒
# 解析一次全部槽位，这里给每个路径留一份短缓存，并把网络路径的容量读取跳过。
PATH_STATE_TTL = 8.0
UNREACHABLE_NETWORK_TTL = 60.0
PATH_CACHE_LIMIT = 256
UNREACHABLE_NETWORK_CACHE_LIMIT = 256
ACTION_WORKER_LIMIT = 4

# ── 备份 ────────────────────────────────────────────────────────
# 具体文件操作在 backups.py；这里只保留测试和界面会用到的常量别名。
AUTO_BACKUP_KEEP = backup_store.AUTO_KEEP

# 开始菜单缩略图按「来源 + mtime」去重，但图标换了会生成新文件；给磁盘缓存
# 留一个上限，避免常驻用户几年后 thumbnails/ 无限增长。启动时只清理最旧的
# 那部分，当前界面引用的图会按需重新生成。
THUMBNAIL_CACHE_LIMIT = 500


def _prune_thumbnail_cache(directory: Path, limit: int = THUMBNAIL_CACHE_LIMIT) -> int:
    """Delete the oldest ``*.png`` files above ``limit``; return removed count."""
    if limit <= 0:
        return 0
    try:
        files = sorted(
            (path for path in directory.glob("*.png") if path.is_file()),
            key=lambda path: path.stat().st_mtime,
        )
    except OSError:
        logger.debug("无法枚举缩略图缓存", exc_info=True)
        return 0
    removed = 0
    for path in files[:-limit]:
        try:
            path.unlink()
            removed += 1
        except OSError:
            logger.debug("无法删除缩略图 %s", path, exc_info=True)
    return removed


# 磁盘探测（卷标 / 类型 / 容量）已搬到 drives.py。保留同名别名，调用点与
# 测试都不用改；想单独测这部分纯函数直接 import rin_launcher.drives。
_human_size = drives.human_size
_drive_details = drives.drive_details
_find_removable_drive = drives.find_removable_drive
_list_drives = drives.list_drives
_removable_devices = drives.removable_devices


def _dir_writable(path: Path) -> bool:
    """试着往目录里写一个探针文件，判断能不能落盘（Program Files 下会给 False）。"""
    probe = path / ".write-test"
    try:
        probe.write_text("", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def _migrate_legacy_data(data_dir: Path) -> None:
    """把老位置（%APPDATA%）的配置和图标拷进新的 data/ 目录；只在首次落地时做一次。"""
    if (data_dir / "config.yaml").exists():
        return
    old_config = DEFAULT_CONFIG_DIR / "config.yaml"
    if not old_config.is_file():
        return
    try:
        shutil.copy2(old_config, data_dir / "config.yaml")
        old_icons = DEFAULT_CONFIG_DIR / ICON_STORE_NAME
        if old_icons.is_dir():
            shutil.copytree(old_icons, data_dir / ICON_STORE_NAME, dirs_exist_ok=True)
    except OSError:
        logger.exception("迁移旧数据到 %s 失败，将使用全新数据目录", data_dir)
        return
    logger.info("已把旧数据从 %s 迁移到 %s", DEFAULT_CONFIG_DIR, data_dir)


def peek_config_dir() -> Path:
    """抢单实例锁前的只读预判：不建目录、不迁移数据。

    冻结包的数据目录还没落地时返回 ``%APPDATA%``；第一次真正启动后
    ``resolve_config_dir`` 会建好 ``data/``，下一次启动这里就能看到。
    """
    override = os.environ.get("RINLAUNCHER_CONFIG_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    if not runtime.is_frozen():
        return DEFAULT_CONFIG_DIR
    data_dir = runtime.app_dir() / "data"
    if data_dir.is_dir() and _dir_writable(data_dir):
        return data_dir
    return DEFAULT_CONFIG_DIR


def resolve_config_dir() -> Path:
    """决定这次运行用哪个数据目录。

    * 打包的 exe：exe 同级的 ``data/``（拷走文件夹数据就跟着走）；目录建不出来
      或不可写（例如被放进 Program Files）时退回 ``%APPDATA%\\RinLauncher``。
    * 源码运行：仍是 ``%APPDATA%\\RinLauncher``，开发习惯不变。
    * ``RINLAUNCHER_CONFIG_DIR`` 可显式覆盖，供 UI 验收 / 自动化测试使用。
    """
    override = os.environ.get("RINLAUNCHER_CONFIG_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    if not runtime.is_frozen():
        return DEFAULT_CONFIG_DIR
    data_dir = runtime.app_dir() / "data"
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        logger.warning("数据目录 %s 建不出来，回退到 %s", data_dir, DEFAULT_CONFIG_DIR)
        return DEFAULT_CONFIG_DIR
    if not _dir_writable(data_dir):
        logger.warning("数据目录 %s 不可写，回退到 %s", data_dir, DEFAULT_CONFIG_DIR)
        return DEFAULT_CONFIG_DIR
    _migrate_legacy_data(data_dir)
    return data_dir


# 字段默认值（DEFAULT_SETTINGS）与通知类别/渠道表都在 config_schema.py。


def _sanitize_inline_action(raw: Any) -> dict[str, Any] | None:
    """把外部写进来的内联动作修回可用状态；不合法（或为空）返回 None。"""
    if not isinstance(raw, dict):
        return None
    kind = str(raw.get("type") or "").strip()
    kind = LEGACY_ACTION_TYPES.get(kind, kind)
    if kind not in ACTION_TYPES:
        return None
    action: dict[str, Any] = {
        "type": kind,
        "target": str(raw.get("target") or ""),
        "arguments": str(raw.get("arguments") or ""),
        "working_dir": str(raw.get("working_dir") or ""),
        "run_as": "admin" if raw.get("run_as") == "admin" else "user",
        "keyboard_steps": [],
    }
    if kind == "keyboard":
        action["keyboard_steps"] = _action_steps(raw)
    return action


def _default_slots() -> list[dict[str, Any]]:
    """首次运行只生成一份空启动台，具体内容交给 OOBE / 用户自己添加。"""
    return []


def _default_config() -> dict[str, Any]:
    """Build a fresh default config."""
    return {
        "version": CONFIG_VERSION,
        "launcher": {
            "slots": _default_slots(),
            "storagePath": "",
        },
        "settings": dict(DEFAULT_SETTINGS),
        "notifications": notifications.defaults(),
    }


# 监听器在 config_watcher.py；ConfigManager 只在 startWatching 时用观察者。


# 两个 mixin 必须在这里才导入：它们从本模块取常量与工具函数，而这些定义都在
# 类定义之前完成，circular import 才拿得到完整名字（同 config_backup 的约定）。
from rin_launcher.config_launcher import LauncherMixin  # noqa: E402
from rin_launcher.config_system import SystemMixin  # noqa: E402


class ConfigManager(BackupMixin, NotifyMixin, ThumbsMixin, LauncherMixin, SystemMixin, QObject):
    """Loads/saves ``config.yaml`` and serves it to QML.

    备份 / 通知 / 缩略图三块从 1.2.8 起拆在 ``config_backup`` /
    ``config_notify`` / ``config_thumbs`` 里，以 mixin 形式组合回来 ——
    QML 看到的接口（``@Slot`` 方法名）完全不变。
    """

    showToast = Signal(str, str)
    # 整份配置换了（外部修改 / 导入 / 重置）时发这一个。
    configChanged = Signal()
    # 分块信号：各页面只订阅自己关心的那一块，避免无谓重算。
    launcherChanged = Signal()
    settingsChanged = Signal()
    # The window / tray / hotkey owner listens to these and applies the change.
    hotkeyChanged = Signal(str)
    trayEnabledChanged = Signal(bool)
    # 强调色：各窗口共用 QML 引擎但仍各自持有 Theme/Utils 绑定，靠这个信号通知更新。
    accentColorChanged = Signal(str)
    # 页面 / 窗口级的请求：QML 侧的页面够不到窗口对象，统一从这里转给 main.py。
    pageRequested = Signal(str)
    # 小窗右键「编辑」：带上原始行号与原始下标，交给启动台编辑页打开对话框。
    editSlotRequested = Signal(int, int)
    # 设置页分组跳转（标题栏「…」菜单里选一个分区）。
    settingsSectionRequested = Signal(str)
    # 任务计划状态的后台刷新完成（启动方式下拉据此回填真实值）。
    startupStateChanged = Signal()
    # 手动 / 自动备份完成后通知设置页刷新。
    backupChanged = Signal()
    # 通知渠道开关被改动（设置页的「通知」分区）。
    notificationsChanged = Signal()
    # 工作线程 → GUI 线程的内部通道；QTimer.singleShot 在工作线程里没有事件
    # 循环，不会触发，必须走队列信号。
    _startMenuScanDone = Signal(int, object)
    # watchdog 线程 → GUI 线程：配置热重载只在主线程改 _config。
    _externalChangeDetected = Signal()

    def __init__(self, config_dir: Path | None = None, parent: QObject | None = None,
                 app_mode_root: Path | None = None):
        super().__init__(parent)
        # 打包后数据目录是 exe 同级的 data/（不可写则回退 %APPDATA%），
        # 源码运行保持 %APPDATA%；首次切换到 data/ 时会把老数据迁过去。
        self.config_dir = Path(config_dir) if config_dir else resolve_config_dir()
        self.config_file = self.config_dir / "config.yaml"
        self.backup_dir = self.config_dir / "backups"
        self.icon_dir = self.config_dir / ICON_STORE_NAME
        self.log_dir = logging_setup.log_dir(self.config_dir)
        self.thumbnail_dir = self.config_dir / "thumbnails"
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self.icon_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.thumbnail_dir.mkdir(parents=True, exist_ok=True)
        # 缩略图清理要遍历整个 cache 目录，放到首帧之后再跑；用户配置很大时
        # 这段同步 stat 会直接吃掉冷启动的几百毫秒。
        self._prune_timer = QTimer(self)
        self._prune_timer.setSingleShot(True)
        self._prune_timer.setInterval(6000)
        self._prune_timer.timeout.connect(
            lambda: _prune_thumbnail_cache(self.thumbnail_dir))
        self._prune_timer.start()

        self.action_executor = None
        # watchdog 的 Observer 是延迟导入的，这里只留一个不透明的句柄。
        self._observer: Any | None = None
        self._watcher: _ConfigWatcher | None = None
        self._quiet_until = 0.0  # ignores the watcher echo of our own writes
        # 360 卡死防护的开关：用户在本会话里手动关掉后不再自动打开
        # （main.py 的 360 轮询读这个标记）。
        self.antivirus_manual_off = False
        self._icons = IconStore(self.icon_dir, BUNDLED_ICON_DIR,
                                notify=self._icon_notify)
        # 磁盘容量缓存：(取值时间, 数据)。
        self._storage_cache: tuple[float, dict[str, Any]] | None = None
        # 可移动磁盘缓存：枚举驱动器有系统调用成本，刷新时只问一次。
        self._removable_cache: tuple[float, list[dict[str, Any]]] | None = None
        # 槽位路径状态缓存：路径文本 -> (时间, exists, is_file, total, free, percent)。
        self._path_cache: OrderedDict[
            str, tuple[float, bool, bool, int, int, int]
        ] = OrderedDict()
        self._unreachable_network_paths: OrderedDict[str, float] = OrderedDict()
        self._action_slots = threading.BoundedSemaphore(ACTION_WORKER_LIMIT)
        # 设置窗口刚建出来时信号可能还没接上，分类请求先存一份（见 takePendingSettingsSection）。
        self._pending_settings_section: str = ""
        # 托盘气泡的投递出口：main.py 在托盘真正起来之后接进来。
        self._tray_sink: Callable[[str, str], Any] | None = None
        # appmodset.conf：启动模式与发布通道的单一来源。
        # 安装目录不可写时，写操作会退到用户数据目录的一份覆盖文件；这里把
        # 覆盖文件里的所有键读回来（first-run / channel / recovery / failsafe），
        # 否则「设置成功但重启后又变回去」。
        values, problems, path = app_mode.load_effective(app_mode_root, self.config_dir)
        self._app_mode_values = values
        self._app_mode_problems = problems
        self.app_mode_path = path
        # 恢复类模式（failsafe / recovery）只保留恢复窗口，不跑后台维护：
        # 缩略图清理与自动备份都不该在这个进程里触发。
        self._recovery_only = app_mode.effective_mode(values).recovery_only
        if self._recovery_only:
            self._prune_timer.stop()
        self._config = self._load()
        # channel 由 appmodset.conf 决定；设置页的旧字段保留但不再覆盖它。
        self._config["settings"]["updateChannel"] = app_mode.effective_mode(values).channel
        # 后台线程的 EcoQoS 开关：只影响之后新建的工作线程。
        ecoqos.set_enabled(bool(self._config["settings"].get("ecoQosEnabled", True)))
        # 运行时副作用只在「值真的变了」时重放，避免每次 reload 都动计划任务
        # 或重写注册表。
        self._applied_startup_mode = str(self._config["settings"].get("startupMode", "off"))
        self._applied_shell_arrow = bool(
            self._config["settings"].get("shortcutArrowGlobal", True))
        # 开始菜单：扫描在后台线程里跑，结果回到主线程后才发给界面。
        self._start_menu_apps: list[dict[str, Any]] = []
        # 开始菜单磁盘缓存：全量扫描实测约 12 秒，不能每次开对话框都重扫。
        try:
            start_menu.set_cache_path(self.config_dir / "start-menu-cache.json")
        except Exception:
            logger.debug("设置开始菜单缓存路径失败", exc_info=True)
        self._start_menu_loading = False
        # 列表缓存：QML 每次读 startMenuApps 不再深拷贝几百条。
        self._start_menu_view: list[dict[str, Any]] | None = None
        self._start_menu_timeout = 0
        self._start_menu_token = 0
        self._start_menu_scan_inflight = False
        self._thumb_queue: list[dict[str, Any]] = []
        self._thumb_timer: QTimer | None = None
        self._startMenuScanDone.connect(self._apply_start_menu_apps, Qt.QueuedConnection)
        self._externalChangeDetected.connect(self._onExternalChange, Qt.QueuedConnection)
        # 任务计划状态不再在构造时预热：schtasks 子进程会跟小窗抢启动资源，
        # 等主界面稳定后由 main.py 延迟刷新（或第一次打开设置页时再查）。
        # 7 天一次的自动备份：启动先检查，之后每 6 小时再看一次。
        # 备份会压 config.yaml / icons，放到首帧之后，避免和小窗加载抢磁盘。
        self._auto_backup_start = QTimer(self)
        self._auto_backup_start.setSingleShot(True)
        self._auto_backup_start.setInterval(8000)
        self._auto_backup_start.timeout.connect(self._maybe_auto_backup)
        if not self._recovery_only:
            self._auto_backup_start.start()
        self._backup_timer = QTimer(self)
        self._backup_timer.setInterval(6 * 60 * 60 * 1000)
        self._backup_timer.timeout.connect(self._maybe_auto_backup)
        if not self._recovery_only:
            self._backup_timer.start()

        # 跟随系统强调色：注册表读取很轻，几秒一次就够；变化时通知所有窗口。
        self._last_system_accent = (
            read_system_accent_color()
            if self._config["settings"].get("accentColorMode") == "system" else "")
        self._accent_timer = QTimer(self)
        self._accent_timer.setInterval(6000)
        self._accent_timer.setTimerType(Qt.CoarseTimer)
        self._accent_timer.timeout.connect(self._poll_system_accent)
        self._accent_timer.start()

    @property
    def config(self) -> dict[str, Any]:
        return self._config

    @property
    def app_mode(self) -> app_mode.Mode:
        """本次启动的生效模式（含 appmodset.conf 的诊断信息）。"""
        return app_mode.effective_mode(self._app_mode_values)

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def _load(self) -> dict[str, Any]:
        if not self.config_file.exists():
            config = _default_config()
            self.save(config, changed="all")
            return config
        try:
            with open(self.config_file, encoding="utf-8") as handle:
                raw = yaml.safe_load(handle) or {}
            # _normalize 会就地把旧键 pop 掉，所以先记下「读到过旧库」。
            had_legacy_library = "actions" in raw or "categories" in raw
            raw_settings = raw.get("settings") or {}
            try:
                old_version = int(raw.get("version") or 1)
            except TypeError, ValueError:
                old_version = 1
            new_keys = {
                "compactMode", "windowCorner", "windowOffsetX", "windowOffsetY",
                "compactTransparency", "miniTransparency",
                "backdropMode", "shortcutArrowGlobal",
            }
            needs_rewrite = (
                had_legacy_library
                or old_version != CONFIG_VERSION
                or "updateChannel" not in raw_settings
                or "autoCheckUpdates" not in raw_settings
                or "autoUpdateMode" not in raw_settings
                or "notifications" not in raw
                or bool(new_keys - set(raw_settings))
                or bool(set(raw_settings) - set(DEFAULT_SETTINGS))
            )
            config = self._normalize(raw)
            # 旧版「快捷操作」库 / 分区、已下线的设置项、缺失的新设置：
            # 读到就立刻写回一份干净的配置，不用等用户下次改设置。
            if needs_rewrite:
                self.save(config, changed="all")
            return config
        except Exception:
            logger.exception("Failed to read %s, trying the latest backup", self.config_file)
            return self._recover_config()

    def _recover_config(self) -> dict[str, Any]:
        """配置读不出来时的恢复路径。

        坏文件改名保留（用户还能回传排查），依次尝试最近的
        ``config.yaml.bak.*`` 与 ``config-*.yaml`` 备份；全都不可用才回退默认值。
        任何一步失败都不抛异常 —— 启动流程不能被一份坏 YAML 挡住。
        """
        stamp = time.strftime("%Y%m%d-%H%M%S")
        broken = self.config_file.with_name(f"config.yaml.broken-{stamp}")
        try:
            self.config_file.replace(broken)
            logger.warning("Preserved broken config as %s", broken.name)
        except OSError:
            logger.debug("无法保留坏配置 %s", self.config_file, exc_info=True)

        candidates: list[Path] = []
        try:
            candidates.extend(sorted(
                self.backup_dir.glob("config.yaml.bak.*"),
                key=lambda path: path.stat().st_mtime, reverse=True))
        except OSError:
            logger.debug("无法列举轮转备份", exc_info=True)
        candidates.extend(reversed(
            backup_store.files(self.backup_dir, backup_store.ALL_PREFIX)))

        for candidate in candidates:
            try:
                with open(candidate, encoding="utf-8") as handle:
                    raw = yaml.safe_load(handle) or {}
                if not isinstance(raw, dict) or "launcher" not in raw:
                    continue
                config = self._normalize(raw)
            except Exception:
                logger.debug("备份不可用: %s", candidate, exc_info=True)
                continue
            if self.save(config, changed="all"):
                logger.warning("Recovered config from %s", candidate)
                return config

        logger.error("No usable config backup; using defaults")
        config = _default_config()
        self.save(config, changed="all")
        return config

    def _normalize(self, data: dict[str, Any]) -> dict[str, Any]:
        # 版本号决定 launcher 的行语义：<3 是老的「三行」模型（0 常用应用 /
        # 1 快捷功能 / 2 存储与磁盘），>=3 是「双行面板」模型（0 面板 /
        # 1 存储与磁盘）。只在读入时迁移一次，下次写盘才落成新版本号。
        try:
            version = int(data.get("version") or 1)
        except TypeError, ValueError:
            version = 1
        # 「快捷操作」已整体下线：旧配置里的动作库 / 分区不再读入，
        # 下一次写盘就会从 config.yaml 里消失。引用了动作库的旧槽位
        # 在 _normalize_slot 里因为拿不到内联动作而被丢弃。
        data.pop("actions", None)
        data.pop("categories", None)
        # settings keys added by newer builds get their default value
        raw_settings = dict(data.get("settings") or {})
        # 只保留当前版本认识的键：旧版遗留的 language / searchEngine /
        # gridColumns / itemSize / blurBackground 等不再读入，下次保存就消失。
        settings = {key: value for key, value in raw_settings.items()
                    if key in DEFAULT_SETTINGS}
        settings = {**DEFAULT_SETTINGS, **settings}
        # ── 类型兜底 ──
        # 这些键要么会被界面直接拿来运算，要么会进文件系统路径；用户手改
        # config.yaml 写坏一个值不应该让设置页抛异常。范围型数值统一夹取。
        for key in ("showTray", "startMinimized", "animationEnabled",
                    "adminAutoElevate", "confirmAdminActions",
                    "autoBackupEnabled", "autoCheckUpdates",
                    "updateMirrorAuto", "shortcutArrowGlobal", "ecoQosEnabled",
                    "antivirusRestart"):
            settings[key] = _normalize_bool(
                settings.get(key), bool(DEFAULT_SETTINGS.get(key, False)))
        settings["autoBackupKeep"] = _clamp_int(
            settings.get("autoBackupKeep"), 8, 1, 100)
        settings["autoBackupIntervalDays"] = _clamp_int(
            settings.get("autoBackupIntervalDays"), 7, 1, 365)
        log_level = str(settings.get("logLevel") or "INFO").upper()
        settings["logLevel"] = (
            log_level if log_level in ("DEBUG", "INFO", "WARNING", "ERROR")
            else "INFO")
        if settings.get("theme") not in ("system", "light", "dark"):
            settings["theme"] = "system"
        accent = str(settings.get("accentColor") or "").strip().upper()
        if accent and not accent.startswith("#"):
            accent = f"#{accent}"
        if re.fullmatch(r"#[0-9A-F]{6}|#[0-9A-F]{8}", accent):
            settings["accentColor"] = (
                f"#{accent[3:]}" if len(accent) == 9 and accent[1:3] == "FF"
                else accent)
        else:
            settings["accentColor"] = str(DEFAULT_SETTINGS["accentColor"]).upper()
        # 强调色模式：旧配置没有这个键。旧版颜色选择器的默认可写回红色，
        # 读到 #ff0000 且没有显式模式时视为被写坏，迁到「跟随系统」。
        raw_mode = str(raw_settings.get("accentColorMode") or "").strip()
        if raw_mode not in ("system", "custom"):
            legacy_accent = str(raw_settings.get("accentColor") or "").lower()
            raw_mode = "system" if legacy_accent in ("", "#ff0000") else "custom"
        settings["accentColorMode"] = raw_mode
        if settings.get("updateMirror") not in ("github", "ghfast", "ghproxy"):
            settings["updateMirror"] = "github"
        settings["updateMirrorAuto"] = bool(settings.get("updateMirrorAuto", True))
        # 旧版「开机自动启动」布尔值迁进三态启动方式（关闭 / 登录时启动 / 管理员自启动）。
        if "startupMode" not in raw_settings and raw_settings.get("autoStart"):
            settings["startupMode"] = "normal"
        if settings.get("startupMode") not in ("off", "normal", "admin"):
            settings["startupMode"] = "off"
        if settings.get("updateChannel") not in app_mode.CHANNEL_VALUES:
            settings["updateChannel"] = "stable"
        # 自动更新四档：旧布尔键只用于迁移。只有配置里没有 autoUpdateMode 时
        # 才按 autoCheckUpdates 的旧值推断；之后 autoCheckUpdates 只是派生
        # 值（main.py 仍在读它决定启动时要不要检查）。
        if "autoUpdateMode" not in raw_settings:
            settings["autoUpdateMode"] = (
                "notify" if bool(settings.get("autoCheckUpdates", True)) else "off")
        elif settings.get("autoUpdateMode") not in AUTO_UPDATE_MODES:
            settings["autoUpdateMode"] = "notify"
        settings["autoCheckUpdates"] = settings["autoUpdateMode"] != "off"
        if settings.get("tileSize") not in ("small", "medium", "large"):
            settings["tileSize"] = "medium"
        # 界面缩放：0.8~1.4 之间的两位小数；写坏了回 1.0。
        try:
            scale = round(float(settings.get("windowScale", 1.0)), 2)
        except TypeError, ValueError:
            scale = 1.0
        settings["windowScale"] = max(0.8, min(1.4, scale))
        # 缩放来源：system 时 QML 固定 1.0、只跟 Windows DPI；写坏了回 custom。
        if settings.get("windowScaleMode") not in ("custom", "system"):
            settings["windowScaleMode"] = "custom"
        if settings.get("compactMode") not in ("normal", "mini"):
            # 悬浮球已下线：旧配置里的 floating 退回迷你模式，其余非法值回完整模式。
            settings["compactMode"] = (
                "mini" if settings.get("compactMode") == "floating" else "normal")
        if settings.get("windowCorner") not in ("bottom-right", "bottom-left"):
            settings["windowCorner"] = "bottom-right"
        if settings.get("backdropMode") not in ("auto", "mica", "acrylic"):
            settings["backdropMode"] = "auto"
        settings["windowOffsetX"] = _clamp_int(settings.get("windowOffsetX"), 0, -2000, 2000)
        settings["windowOffsetY"] = _clamp_int(settings.get("windowOffsetY"), 0, -2000, 2000)
        for key, default in (("compactTransparency", 82),
                             ("miniTransparency", 30)):
            settings[key] = _clamp_int(settings.get(key), default, 0, 90)
        data["settings"] = settings
        # 通知开关：按类别补齐渠道，写坏的键直接忽略（旧配置没有这一段）。
        data["notifications"] = notifications.normalize(data.get("notifications"))
        # launcher 段必须一起规范化：旧格式迁移、坏槽位剔除、内联动作清洗
        # 都靠这一句，漏掉它读回来的就是没洗过的原始字典。
        data["launcher"] = self._normalize_launcher(data, legacy_rows=version < CONFIG_VERSION)
        data["version"] = CONFIG_VERSION
        return data

    def _normalize_launcher(self, data: dict[str, Any],
                            legacy_rows: bool = False) -> dict[str, Any]:
        """把 launcher 段补成合法槽位列表，并兼容旧版（固定 apps/tools）格式。"""
        raw = data.get("launcher") or {}
        slots = self._migrate_slots(raw, legacy_rows)
        return {
            "slots": [slot for slot in slots if slot["kind"] in SLOT_KINDS],
            "storagePath": str(raw.get("storagePath") or ""),
        }

    def _migrate_slots(self, raw: dict[str, Any],
                       legacy_rows: bool = False) -> list[dict]:
        """产出槽位列表。

        ``launcher.slots`` 是新格式；只有 ``apps`` / ``tools`` 的老配置按老结构
        逐格翻译成槽位，空位直接丢掉（新模型里「空位」没有意义）。
        ``legacy_rows`` 为真时按老的「三行」语义迁移：第一行 + 第二行合并成面板
        （第一行的内容排前面），第三行变成存储区。
        """
        # 空列表也是「新格式」：首次运行 deliberately 生成空启动台，不能被
        # 当成旧格式又塞回内置条目（重启后槽位会自己长出来）。
        if isinstance(raw.get("slots"), list):
            items = list(raw["slots"])
            if legacy_rows:
                # 稳定按原行号排序：老配置里第一行（0）的槽位要排在第二行（1）
                # 前面，合并进面板后顺序才符合用户的直觉。
                items = [item for _index, item in sorted(
                    enumerate(items), key=lambda pair: _slot_row(pair[1], pair[0]))]
            slots: list[dict[str, Any]] = []
            for index, item in enumerate(items):
                slot = self._normalize_slot(item, index, legacy_rows)
                if slot is not None:
                    slots.append(slot)
            panel_count = sum(1 for slot in slots if slot["row"] == ROW_PANEL)
            if panel_count > PANEL_CAPACITY:
                logger.warning("Panel has %d slots, only %d are shown",
                               panel_count, PANEL_CAPACITY)
            return slots

        if not raw:
            return _default_slots()

        # ── 旧格式迁移 ──
        # 老配置的 apps 引用的是已经下线的快捷操作库，没法再还原成内联动作，
        # 直接跳过；老「功能按钮」里还在 catalog 的照常保留。
        migrated: list[dict[str, Any]] = []
        for key in raw.get("tools") or []:
            if key in TOOL_ICONS:
                migrated.append(_new_slot(SLOT_TOOL, ROW_PANEL, key=str(key)))
        if not migrated:
            return _default_slots()
        return migrated

    def _normalize_slot(self, item: Any, index: int,
                        legacy_rows: bool = False) -> dict[str, Any] | None:
        """把外部写坏的槽位修回可用状态；实在修不了就丢掉（返回 None）。"""
        if not isinstance(item, dict):
            return None
        kind = str(item.get("kind") or "").strip()
        if kind not in SLOT_KINDS:
            return None

        row = _slot_row(item, index)
        if legacy_rows:
            # 老模型 0/1 是两块独立内容，都并进面板；第三行之后归存储区。
            row = ROW_PANEL if row <= 1 else ROW_STORAGE
        else:
            row = ROW_PANEL if row <= ROW_PANEL else ROW_STORAGE

        slot = _new_slot(kind, row)
        slot["label"] = str(item.get("label") or "")
        slot["icon"] = str(item.get("icon") or "")
        if kind == SLOT_ACTION:
            # 动作必须自带完整定义：引用动作库的老槽位（只有 ref）已经没法还原，
            # 直接丢弃，避免小窗上留下一个点了没反应的格子。
            inline = _sanitize_inline_action(item.get("action"))
            if inline is None:
                return None
            slot["action"] = inline
        elif kind == SLOT_TOOL:
            key = str(item.get("key") or "")
            if key not in TOOL_ICONS:   # 老配置里可能留着已经下线的 key
                return None
            slot["key"] = key
        elif kind == SLOT_PATH:
            slot["path"] = str(item.get("path") or "")
            target = Path(slot["path"]).expanduser() if slot["path"] else None
            path_type = str(item.get("pathType") or "")
            if path_type not in ("disk", "file"):
                path_type = "file" if target and target.is_file() else "disk"
            slot["pathType"] = path_type
        return slot

    def save(self, config: dict[str, Any] | None = None, *, changed: str = "all",
             force: bool = False) -> bool:
        """落盘。

        ``changed`` 指哪一块变了：``launcher`` / ``settings`` / ``all``，
        据此只发对应的信号。``force=True`` 时即使内容没变也真的写一遍
        （显式恢复备份用，写失败必须报失败）。
        """
        target = config if config is not None else self._config
        self._storage_cache = None
        try:
            text = yaml.dump(target, allow_unicode=True, sort_keys=False, indent=2)
            encoded = text.encode("utf-8")
            try:
                unchanged = (self.config_file.is_file()
                             and self.config_file.read_bytes() == encoded)
            except OSError:
                unchanged = False
            # 内容没变就不写盘、不轮转备份：定时保存 / 重复点同一选项时零文件扰动，
            # 实时防护（360 等）不会因为无意义的临时文件反复扫描而卡主线程。
            if force:
                unchanged = False
            if not unchanged:
                if self.config_file.exists():
                    self._rotate_backups()
                self._quiet_until = time.monotonic() + 1.0
                if not atomic.atomic_write_text(self.config_file, text):
                    return False
        except Exception:
            logger.exception("Failed to write %s", self.config_file)
            return False

        # 写盘成功之后才替换内存里的配置：写失败时 restore/import 的调用方
        # 可以保持原状态，界面提示「原配置未改动」才是真的。
        if config is not None:
            self._config = config

        if changed == "all":
            self.configChanged.emit()
            self.launcherChanged.emit()
            self.settingsChanged.emit()
        elif changed == "launcher":
            self.launcherChanged.emit()
        elif changed == "settings":
            self.settingsChanged.emit()
        return True


    # ------------------------------------------------------------------
    # Backups (manual + 7-day automatic)
    # ------------------------------------------------------------------







    # ── 备份恢复 ──────────────────────────────────────────────────────




    # ── 日志 ──────────────────────────────────────────────────────────
    @Slot(result=str)
    def exportLogs(self) -> str:
        """把最近 30 天日志打包成 zip；返回路径（没有日志时为空串）。"""
        target = logging_setup.export(self.config_dir, logging_setup.KEEP_DAYS)
        if target is None:
            self.showToast.emit("还没有日志可以打包", "warning")
            return ""
        self.showToast.emit(f"日志已打包：{target.name}", "success")
        self._reveal(target)
        return str(target)

    @Slot()
    def openLogFolder(self) -> None:
        self._reveal(self.log_dir)

    @Slot(result=bool)
    def clearLogs(self) -> bool:
        """删除历史日志（当前正在写的文件会被跳过）。"""
        removed = 0
        for path in self.log_dir.glob(logging_setup.FILE_GLOB):
            try:
                path.unlink()
                removed += 1
            except OSError:
                logger.debug("无法删除日志 %s", path, exc_info=True)
        self.showToast.emit(
            f"已清理 {removed} 个日志文件" if removed else "没有可清理的日志",
            "success" if removed else "info")
        return True

    # ── 存储占用 / 诊断 ──────────────────────────────────────────────
    def _app_root(self) -> Path:
        """安装目录：打包后是 exe 同级，源码是仓库根目录。"""
        return runtime.app_dir()

    @Slot(result="QVariantMap")
    def getStorageUsage(self) -> dict[str, Any]:
        def usage(directory: Path, pattern: str) -> tuple[int, int]:
            count = size = 0
            for path in directory.glob(pattern):
                if not path.is_file():
                    continue
                count += 1
                try:
                    size += path.stat().st_size
                except OSError:
                    pass
            return count, size

        log_count, log_size = usage(self.log_dir, logging_setup.FILE_GLOB)
        backup_count, backup_size = usage(self.backup_dir, "config-*.yaml")
        return {
            "configDir": str(self.config_dir),
            "logDir": str(self.log_dir),
            "logCount": log_count,
            "logSize": _human_size(log_size),
            "backupCount": backup_count,
            "backupSize": _human_size(backup_size),
        }
    # ── 自动清理（设置 → 存储 / 恢复窗口） ───────────────────────────
    @Slot(result="QVariantMap")
    def autocleanScan(self) -> dict[str, Any]:
        """扫描可清理的遗留文件；``autocleanRun`` 负责真正删除。"""
        return cleanup.scan(self._app_root(), self.config_dir)

    @Slot("QVariantList", result="QVariantMap")
    def autocleanRun(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        result = cleanup.run(items)
        if result["freed"] > 0:
            self.showToast.emit(f"已清理 {_human_size(result['freed'])}", "success")
        elif result["removed"]:
            self.showToast.emit(f"已清理 {len(result['removed'])} 项", "success")
        elif result["failed"]:
            self.showToast.emit("没有可清理的文件（部分文件删不掉）", "warning")
        else:
            self.showToast.emit("没有可清理的文件", "info")
        return result

    @Slot(result=bool)
    def copyDiagnostics(self) -> bool:
        """把关于页展示的诊断信息复制到剪贴板。"""
        text = str(self.getRuntimeInfo().get("diagnostics") or "")
        if not text or not self.copyText(text):
            return False
        self.showToast.emit("诊断信息已复制", "success")
        return True

    @Slot(str, result=bool)
    def copyText(self, text: str) -> bool:
        """把一段文本复制到剪贴板（更新页复制错误详情等）。"""
        value = str(text or "").strip()
        if not value:
            return False
        clipboard = QGuiApplication.clipboard()
        if clipboard is None:
            return False
        clipboard.setText(value)
        return True

    def _write_to(self, path: Path) -> bool:
        try:
            text = yaml.dump(
                self._config, allow_unicode=True, sort_keys=False, indent=2)
        except yaml.YAMLError:
            logger.exception("Failed to serialize config for %s", path)
            return False
        if not atomic.atomic_write_text(path, text):
            logger.error("Failed to export config to %s", path)
            return False
        return True

    def _read_from(self, path: Path) -> bool:
        try:
            with open(path, encoding="utf-8") as handle:
                data = yaml.safe_load(handle) or {}
        except OSError, yaml.YAMLError:
            logger.exception("Failed to import config from %s", path)
            return False
        if not isinstance(data, dict):
            self.showToast.emit("这不是 Rin Launcher 的配置文件", "warning")
            return False
        candidate = self._normalize(dict(data))
        # save() 只在写盘成功后替换 self._config；失败时内存状态原封不动。
        if not self.save(candidate, changed="all"):
            self.showToast.emit("导入失败，原配置未改动", "error")
            return False
        self.applyRuntimeSettings()
        self.showToast.emit("配置已导入", "success")
        return True

    # ------------------------------------------------------------------
    # Read API (called from QML)
    # ------------------------------------------------------------------
    @Slot(result="QVariantMap")
    def getSettings(self) -> dict[str, Any]:
        """A detached copy, so the settings dialog can edit it before saving."""
        return dict(self._config["settings"])

    @Property(str, notify=accentColorChanged)
    def accentColor(self) -> str:
        """当前强调色（``#RRGGBB``）；跟随系统时实时读 Windows 设置。"""
        settings = self._config["settings"]
        if settings.get("accentColorMode", "custom") == "system":
            system = read_system_accent_color()
            if system:
                return system
        value = str(settings.get("accentColor") or "")
        return value or str(DEFAULT_SETTINGS["accentColor"])

    @Slot("QVariantMap", result=bool)
    def updateSettings(self, settings: dict) -> bool:
        settings = dict(settings)
        if "accentColor" in settings:
            accent = str(settings.get("accentColor") or "").strip().upper()
            if accent and not accent.startswith("#"):
                accent = f"#{accent}"
            if re.fullmatch(r"#[0-9A-F]{6}|#[0-9A-F]{8}", accent):
                settings["accentColor"] = (
                    f"#{accent[3:]}" if len(accent) == 9 and accent[1:3] == "FF"
                    else accent)
            else:
                settings.pop("accentColor", None)
        previous = self._config["settings"]
        snapshot = dict(previous)
        old_accent = str(previous.get("accentColor") or "")
        old_mode = str(previous.get("accentColorMode") or "")
        had_antivirus = bool(previous.get("antivirusRestart"))

        # 启动方式不走这里：三态切换要碰注册表 / 任务计划，走 setStartupMode()。
        settings.pop("autoStart", None)
        settings.pop("startupMode", None)

        previous.update(settings)
        saved = self.save(changed="settings")
        if not saved:
            # 写盘失败时把内存里的配置恢复原样，别让界面与磁盘各说各话。
            previous.clear()
            previous.update(snapshot)
            return False

        if saved:
            if "ecoQosEnabled" in settings:
                ecoqos.set_enabled(bool(self._config["settings"].get(
                    "ecoQosEnabled", True)))
            if "globalHotkey" in settings:
                self.hotkeyChanged.emit(str(previous["globalHotkey"]))
            if "showTray" in settings:
                self.trayEnabledChanged.emit(bool(previous["showTray"]))
            if "shortcutArrowGlobal" in settings:
                self._applied_shell_arrow = bool(
                    self._config["settings"].get("shortcutArrowGlobal", True))
                self.applyShellPreferences()
            # settingsChanged 已由 save(changed="settings") 发过一次；这里再发
            # 会让设置页和小窗把同一份配置重载两遍。
            mode_changed = ("accentColorMode" in settings
                            and self._config["settings"].get("accentColorMode") != old_mode)
            if mode_changed or ("accentColor" in settings
                                and self.accentColor != old_accent):
                if self._config["settings"].get("accentColorMode") == "system":
                    self._last_system_accent = read_system_accent_color()
                self.accentColorChanged.emit(self.accentColor)
            if "antivirusRestart" in settings:
                # 手动关：本会话不再自动打开（main.py 的 360 轮询会读这个标记）。
                if self._config["settings"].get("antivirusRestart"):
                    self.antivirus_manual_off = False
                elif had_antivirus:
                    self.antivirus_manual_off = True
        return saved

    @Slot()
    def _poll_system_accent(self) -> None:
        """只在跟随系统时读注册表；颜色变了就通知界面。"""
        if self._config["settings"].get("accentColorMode", "custom") != "system":
            return
        color = read_system_accent_color()
        if color and color != self._last_system_accent:
            self._last_system_accent = color
            self.accentColorChanged.emit(color)

    # ── 启动方式（关闭 / 登录时启动 / 管理员自启动）─────────────────
    @Slot(str, result="QVariantMap")
    def setStartupMode(self, mode: str) -> dict[str, Any]:
        """切换三态启动方式；需要管理员的重活交给提权后的辅助进程。

        创建 / 删除「最高权限」的计划任务需要管理员：先记下期望值、把活派给
        ``--set-startup-mode`` 辅助分支（会弹一次 UAC），界面过几秒回查真实
        状态自愈（``getStartupState``）。
        """
        mode = mode if mode in ("off", "normal", "admin") else "off"
        self._config["settings"]["startupMode"] = mode
        self.save(changed="settings")
        self._applied_startup_mode = mode
        # 走 30 秒缓存（启动预热 / 上次切换都会更新）：force=True 会在 GUI
        # 线程里起一个 schtasks 子进程，点一下下拉要卡 70–200ms。
        needs_admin = mode == "admin" or autostart.task_exists()
        if needs_admin and not is_admin():
            autostart.spawn_apply_elevated(mode)
            return {"mode": mode, "state": autostart.startup_state(), "pending": True}

        # 实际应用会调 schtasks（删除旧任务前还要 force 查询一次）；放后台线程，
        # 别让点一下「启动方式」卡住界面。
        def work() -> None:
            try:
                if not autostart.apply_startup_mode(mode):
                    logger.warning("启动方式调整失败: %s", mode)
                    self.showToast.emit("启动方式调整失败，可以看看日志", "error")
            except Exception:
                logger.exception("应用启动方式失败: %s", mode)
                self.showToast.emit("启动方式调整失败，可以看看日志", "error")

        threading.Thread(target=work, name="rin-startup-mode", daemon=True).start()
        return {"mode": mode, "state": autostart.startup_state(), "pending": True}

    @Slot(result="QVariantMap")
    def getStartupState(self) -> dict[str, Any]:
        """配置里期望的启动方式 + 系统里的真实状态（读缓存，绝不阻塞界面）。

        ``known`` 表示系统状态是否已探测过。未探测时 ``state`` 只是回落值，
        界面据此只显示 ``mode``、不要误报「启动项失效」。
        """
        return {
            "mode": str(self._config["settings"].get("startupMode", "off")),
            "state": autostart.startup_state(),
            "known": autostart.task_state_known(),
        }

    def _start_startup_prefetch(self) -> None:
        """后台预热任务计划状态（由 main.py 在小窗稳定后延迟调用）。

        保留成独立方法，方便设置页 / 启动阶段按需复用；内部仍是异步线程，
        不会阻塞界面。
        """
        if sys.platform != "win32":
            return
        autostart.refresh_task_exists_async(self._startup_refresh_callback())

    @Slot()
    def refreshStartupState(self) -> None:
        """异步刷新任务计划状态；刷完经 ``startupStateChanged`` 通知界面。"""
        autostart.refresh_task_exists_async(self._startup_refresh_callback())

    def _startup_refresh_callback(self) -> Callable[[bool], None]:
        """后台线程只拿弱引用，别让它在页面退出后还攥着 ConfigManager。

        弱引用还不够：刷新线程是 daemon，退出时 C++ 侧可能已经先一步析构，
        这时 ``obj.startupStateChanged.emit()`` 会抛
        ``RuntimeError: Signal source has been deleted``（退出日志里的噪音）。
        与 ``updater._safe_emit`` 同一处理方式。
        """
        ref = weakref.ref(self)

        def done(_value: bool) -> None:
            obj = ref()
            if obj is None:
                return
            try:
                obj.startupStateChanged.emit()
            except RuntimeError:
                logger.debug("启动状态信号的目标已析构，跳过 emit", exc_info=True)

        return done

    @Slot(result=bool)
    def reloadConfig(self) -> bool:
        """Re-read config.yaml from disk and replay every runtime side effect."""
        self._config = self._load()
        self.applyRuntimeSettings()
        return True

    def applyRuntimeSettings(self) -> None:
        """整份配置被替换（reload / restore / import / reset）后的统一收尾。

        分块信号只让界面重画；热键、托盘、启动项、shell 箭头这些 OS 级状态
        必须在这里重新对齐，否则界面显示的是新值、系统里跑的还是旧值。
        """
        self._storage_cache = None
        self._path_cache.clear()
        self._removable_cache = None
        # 整份配置被替换（导入 / 重载 / 恢复 / 重置）后重新检测 360。
        self.antivirus_manual_off = False
        self.configChanged.emit()
        self.launcherChanged.emit()
        self.settingsChanged.emit()
        self.accentColorChanged.emit(self.accentColor)
        settings = self._config["settings"]
        ecoqos.set_enabled(bool(settings.get("ecoQosEnabled", True)))
        self.hotkeyChanged.emit(str(settings.get("globalHotkey", "")))
        self.trayEnabledChanged.emit(bool(settings.get("showTray", True)))
        arrow = bool(settings.get("shortcutArrowGlobal", True))
        if arrow != self._applied_shell_arrow:
            self._applied_shell_arrow = arrow
            self.applyShellPreferences()
        startup = str(settings.get("startupMode", "off"))
        if startup != self._applied_startup_mode:
            self._applied_startup_mode = startup
            self._apply_startup_mode_async(startup)

    def _apply_startup_mode_async(self, mode: str) -> None:
        """不在 GUI 线程跑 schtasks：查询 / 删除任务计划都放后台线程。"""
        if sys.platform != "win32":
            return

        def work() -> None:
            try:
                needs_admin = mode == "admin" or autostart.task_exists(force=True)
                if needs_admin and not is_admin():
                    autostart.spawn_apply_elevated(mode)
                    return
                if not autostart.apply_startup_mode(mode):
                    logger.warning("应用启动方式失败: %s", mode)
            except Exception:
                logger.exception("应用启动方式失败: %s", mode)

        threading.Thread(target=work, name="rin-startup-mode", daemon=True).start()


    # ── 通知分类 × 渠道 ──────────────────────────────────────────────





    @Slot(result="QVariantMap")
    def applyShellPreferences(self) -> dict[str, Any]:
        """把「去快捷方式小箭头」偏好应用到当前用户；不自动重启资源管理器。"""
        enabled = bool(self._config["settings"].get("shortcutArrowGlobal", True))
        result = shell_tweaks.set_hidden(enabled, data_dir=self.config_dir)
        if result.get("changed"):
            self.showToast.emit(str(result.get("message") or ""),
                                "info" if result.get("ok") else "error")
        elif not result.get("ok"):
            logger.warning("应用快捷方式箭头设置失败: %s", result.get("message"))
        return result

    @Slot(result=bool)
    def restartExplorer(self) -> bool:
        """重启资源管理器，让快捷方式箭头设置立即生效。"""
        ok = shell_tweaks.restart_explorer()
        self.showToast.emit("资源管理器已重启" if ok else "重启资源管理器失败",
                            "success" if ok else "error")
        return ok


    # ------------------------------------------------------------------
    @Slot()
    def openConfigFolder(self) -> None:
        self._reveal(self.config_dir)

    @Slot()
    def openConfigFile(self) -> None:
        self._reveal(self.config_file)

    @Slot()
    def openIconFolder(self) -> None:
        self._reveal(self.icon_dir)

    @Slot(str)
    def openLicense(self, name: str) -> None:
        """鸣谢页的「查看许可证」：把本地文件交给系统默认程序打开。"""
        filename = LICENSE_FILES.get(str(name or "").strip().lower())
        if filename is None:
            logger.warning("Unknown license name: %r", name)
            return
        path = LICENSE_DIR / filename
        if not path.is_file():
            logger.warning("License file is missing: %s", path)
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    @Slot(result="QVariantMap")
    def getRuntimeInfo(self) -> dict[str, Any]:
        """关于页要显示的运行环境信息（含可一键复制的诊断文本）。

        结果在进程内缓存：1.2.11 及更早每次实例化「关于」页都会同步跑 WMI
        caption 查询与 git 子进程，切一次页卡 250 ms 以上，装 360 的机器上
        还会更久。进程运行期这些值不会变。
        """
        cached = getattr(self, "_runtime_info_cache", None)
        if cached is not None:
            return dict(cached)
        import platform

        from PySide6 import __version__ as pyside_version
        from PySide6.QtCore import qVersion

        windows_build = ""
        if sys.platform == "win32":
            try:
                windows_build = f"Build {sys.getwindowsversion().build}"
            except Exception:
                windows_build = ""
        # 发布通道由 appmodset.conf 决定；界面上仍用 Release / Pre-Release 这种
        # 人话，而不是内部的 stable / prerelease。
        channel = "Pre-Release" if self.app_mode.channel == "prerelease" else "Release"

        system = f"{platform.system()} {platform.release()}"
        if windows_build:
            system = f"{system} ({windows_build})"
        log_file = logging_setup.file_for(self.log_dir)
        startup_mode = str(self.config["settings"].get("startupMode", "off"))
        try:
            startup_state = autostart.startup_state()
        except Exception:
            startup_state = "unknown"
        info: dict[str, Any] = {
            "version": APP_VERSION,
            "codename": APP_CODENAME,
            "branch": channel,
            "python": platform.python_version(),
            "qt": qVersion(),
            "pyside": pyside_version,
            "system": system,
            "windowsBuild": windows_build or platform.version(),
            "configDir": str(self.config_dir),
            "configFile": str(self.config_file),
            "iconDir": str(self.icon_dir),
            "logDir": str(self.log_dir),
            "logFile": str(log_file),
            "executable": str(runtime.launch_target()),
            "appDir": str(runtime.app_dir()),
            "startupMode": startup_mode,
            "startupState": startup_state,
            "backend": "RinUI 0.5.0（pip 依赖，MIT）",
        }
        # 关于页「系统版本」与「构建信息」：字段名是 QML 契约，见 build_info。
        info["osVersion"] = build_info.windows_version_string()
        info["buildInfo"] = build_info.build_info()
        info["diagnostics"] = (
            f"Rin Launcher {APP_VERSION} ({APP_CODENAME}, {channel})\n"
            f"Python {platform.python_version()}\n"
            f"Qt {qVersion()} / PySide6 {pyside_version}\n"
            f"Windows {platform.release()} {info['windowsBuild']}\n"
            f"Exe: {info['executable']}\n"
            f"Install: {info['appDir']}\n"
            f"Startup: {startup_mode} (system={startup_state})\n"
            f"Config: {self.config_dir}\n"
            f"Log: {log_file}"
        )
        self._runtime_info_cache = info
        return dict(info)

    @staticmethod
    def _reveal(path: Path) -> None:
        """打开目录；传入文件时打开所在目录并选中它。"""
        if path.is_file():
            if sys.platform == "win32":
                subprocess.Popen(["explorer.exe", "/select,", str(path)])
                return
            path = path.parent
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    # ------------------------------------------------------------------
    # External change watching
    # ------------------------------------------------------------------
    def startWatching(self) -> None:
        if self._observer is not None:
            return
        try:
            from watchdog.observers import Observer
        except Exception:
            logger.exception("watchdog is unavailable; config hot reload is disabled")
            return
        self._observer = Observer()
        # 观察器回调只发队列信号：真正读文件 / 改 _config 必须在 GUI 线程做。
        self._watcher = _ConfigWatcher(self._externalChangeDetected.emit)
        self._observer.schedule(self._watcher, str(self.config_dir), recursive=False)
        self._observer.start()
        logger.info("Watching %s for external changes", self.config_file)

    def stopWatching(self) -> None:
        if self._watcher is not None:
            self._watcher.cancel()
            self._watcher = None
        if self._observer is None:
            return
        self._observer.stop()
        self._observer.join()
        self._observer = None

    def _onExternalChange(self) -> None:
        if time.monotonic() < self._quiet_until:  # we just wrote it ourselves
            return
        logger.info("Config changed on disk, reloading")
        self.reloadConfig()
