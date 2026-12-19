"""Rin Launcher entry point.

Run with ``python -m rin_launcher.main`` (or ``python rin_launcher/main.py``).
"""

# 这个文件刻意「先做运行期准备（sys.path、流兜底）再导入」，整份文件豁免 E402。
# ruff: noqa: E402

import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

# 入口必须先确定仓库根/资源根，再导入 rin_launcher 包：直接跑
# ``python rin_launcher/main.py`` 时 sys.path[0] 是 rin_launcher/ 而不是仓库根。
# Nuitka 不设 sys.frozen，只注入 __compiled__，所以这里先做一次最小引导；
# 导入 runtime 之后再统一成同一套路径规则。
if "__compiled__" in globals() or getattr(sys, "frozen", False):
    _BOOT_ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
else:
    _BOOT_ROOT = Path(__file__).resolve().parent.parent

# RinUI 启动时会 print 一个带 emoji 的横幅。老终端（cmd.exe 的 GBK 代码页）编码
# 装不下那个字符时 print 会抛 UnicodeEncodeError，把整个程序带走 —— 这里给两个
# 流加一层兜底：编不出来的字符用占位符代替，中文输出不受影响。
for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(errors="replace")
        except Exception:  # 流不支持重配置（被其它程序包了一层）时忽略
            pass

# RinUI 现在是 pip 依赖（不再是内联目录）；项目根仍要可导入，
# 直接以脚本方式运行时才能找到 rin_launcher 包。
if str(_BOOT_ROOT) not in sys.path:
    sys.path.insert(0, str(_BOOT_ROOT))

from rin_launcher import runtime  # noqa: E402

# Nuitka standalone 会把 sys.executable 设成启动时的 argv[0]；旧快捷方式 /
# 改名副本 / 8.3 短路径可能指向一个早已删除的 python.exe。先归一到安装目录
# 的 RinLauncher.exe，后面的自启动、重启、更新与通知注册才不会复制坏路径。
try:
    _ADOPTED_EXECUTABLE = runtime.adopt_canonical_executable()
except Exception:  # 路径异常不该拖垮整个启动
    _ADOPTED_EXECUTABLE = None

def _try_early_cli() -> int | None:
    """处理隐藏命令行入口；命中则不进 Qt / RinUI。

    --guard360 会常驻整个主进程生命周期：先导入 Qt + RinUI 会让这个隐藏的
    监护进程白占上百 MB 内存。--runtime-info / --set-startup-mode / --quit
    也在这之前返回。
    """
    args = [str(item) for item in sys.argv[1:]]
    for arg in args:
        if arg.startswith("--runtime-info"):
            from rin_launcher import __version__
            _, _, raw_path = arg.partition("=")
            payload = runtime.describe()
            payload["version"] = __version__
            text = json.dumps(payload, ensure_ascii=False, indent=2)
            if raw_path:
                try:
                    Path(raw_path).write_text(text, encoding="utf-8")
                except OSError as exc:
                    print(f"cannot write runtime info: {exc}", file=sys.stderr)
                    return 1
            else:
                print(text)
            return 0
    for arg in args:
        if arg.startswith("--guard360="):
            from rin_launcher.antivirus_guard import run_guard

            try:
                target_pid = int(arg.split("=", 1)[1].strip())
            except ValueError:
                return 2
            config_dir = None
            for other in args:
                if other.startswith("--config-dir="):
                    config_dir = Path(other.split("=", 1)[1]).expanduser()
            if config_dir is None:
                override = os.environ.get("RINLAUNCHER_CONFIG_DIR", "").strip()
                if override:
                    config_dir = Path(override).expanduser()
                elif runtime.is_frozen() and (runtime.app_dir() / "data").is_dir():
                    config_dir = runtime.app_dir() / "data"
                else:
                    roaming = os.environ.get("APPDATA", "").strip()
                    base = Path(roaming) if roaming else Path.home() / "AppData" / "Roaming"
                    config_dir = base / "RinLauncher"
            return run_guard(target_pid, config_dir)
    for arg in args:
        if arg.startswith("--set-startup-mode="):
            from rin_launcher.autostart import apply_startup_mode

            mode = arg.split("=", 1)[1].strip()
            return 0 if apply_startup_mode(mode) else 1
    if "--quit" in args:
        from PySide6.QtCore import QCoreApplication

        from rin_launcher.single_instance import notify_running_instance

        QCoreApplication.instance() or QCoreApplication(sys.argv)
        notify_running_instance("quit")
        return 0
    return None


_EARLY_CLI = _try_early_cli()
if _EARLY_CLI is not None:
    raise SystemExit(_EARLY_CLI)

# 日志文件要等 ConfigManager 读完配置才能按用户目录 / 级别落位；在那之前先把
# 日志缓冲在内存里（配置损坏恢复等警告都在这一段），setup 时再一并写进文件。
from rin_launcher import logging_setup as _bootstrap_logging  # noqa: E402

_bootstrap_logging.install_bootstrap()

PROJECT_ROOT = runtime.bundle_root()
COMPACT_ENTRY = PROJECT_ROOT / "qml" / "CompactWindow.qml"
EDITOR_ENTRY = PROJECT_ROOT / "qml" / "LauncherEditorWindow.qml"
SETTINGS_ENTRY = PROJECT_ROOT / "qml" / "SettingsWindow.qml"
RECOVERY_ENTRY = PROJECT_ROOT / "qml" / "RecoveryWindow.qml"
OOBE_ENTRY = PROJECT_ROOT / "qml" / "OobeWindow.qml"
ICON_FILE = PROJECT_ROOT / "assets" / "icon.ico"

# RinUI 导入期就要把 HiDPI 配好，必须早于任何 QApplication 的创建。
import RinUI  # noqa: F401
from PySide6.QtCore import QObject, QStandardPaths, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication
from RinUI import RinUIWindow
from RinUI.core import BackdropEffect, is_windows
from RinUI.core.config import RinConfig, init_config, is_win11

from rin_launcher import __version__, antivirus_guard, atomic, effects, logging_setup
from rin_launcher.action_executor import ActionExecutor
from rin_launcher.config_manager import ConfigManager
from rin_launcher.hotkey import GlobalHotkey
from rin_launcher.key_recorder import KeyRecorder
from rin_launcher.main_support import (
    TrayMenuBridge,
    _install_bundled_font,
    _install_crash_handler,
    _install_qml_logging,
    _log_runtime_info,
    _setup_logging,
)
from rin_launcher.single_instance import (
    SingleInstanceServer,
    acquire_single_instance,
    notify_running_instance,
)
from rin_launcher.system_controls import SystemControls
from rin_launcher.tray import TrayIcon
from rin_launcher.updater import UpdateManager

logger = logging.getLogger(__name__)

import rin_launcher.main_support as _main_support  # noqa: E402

_main_support._ADOPTED_EXECUTABLE = _ADOPTED_EXECUTABLE

# 三个窗口统一用云母；Win10 或调用失败时由 apply_backdrop 回退到不透明。
BACKDROP_EFFECT = BackdropEffect.Mica

# 恢复类的启动参数。命中任意一个就进入「独立恢复进程」：不建小窗、不装托盘与
# 全局热键、不跑系统轮询、不抢单实例锁，只留一个恢复窗口。
RECOVERY_FLAGS = ("--recovery", "--safe-mode", "--diagnostic")


class Launcher:
    """Owns the windows plus the OS-level pieces (tray, hotkey, window flags)."""

    def __init__(self, app: QApplication):
        self.app = app
        self.config_manager = ConfigManager()
        self.config_manager.action_executor = ActionExecutor(self.config_manager)
        self.config_manager.editSlotRequested.connect(self.open_editor_slot)

        # 三个 QML 根：桌面小窗、启动台编辑窗口、设置窗口。后两个按需创建。
        self.compact: RinUIWindow | None = None
        # 小窗右键 / 「更多」菜单是独立顶层窗口，需要单独裁圆角。
        self._compact_menu: QObject | None = None
        self.editor: RinUIWindow | None = None
        self.settings: RinUIWindow | None = None
        self.recovery: RinUIWindow | None = None
        self.oobe: RinUIWindow | None = None
        # 当前已经连过信号的那块主屏：同一个屏不重复断连，否则 PySide 会
        # 刷“Failed to disconnect”警告（它只是 warning，try/except 抦不住）。
        self._attached_screen = None
        # 小窗 region 已接过的屏幕：Win10 靠它把 DPI 变化接到重算上。
        self._dpi_screen = None
        self.tray = TrayIcon(ICON_FILE)
        # 托盘右键 → QML 浮层。信号而不是 invokeMethod，理由见 TrayMenuBridge。
        self.tray_bridge = TrayMenuBridge()
        # 退出摘要只写一次（quit() 会被调用两次）。
        self._quit_logged = False
        # 只在小窗第一次显示时记一条启动分段，之后每次 show 都记没有意义。
        self._compact_shown_once = False
        # 360 卡死防护：监护子进程 + 自动打开开关的轮询（首帧后启动）。
        self._av_guard_started = False
        self._av_guard_proc = None
        self._av_timer = None
        # 360 检测放到后台线程，定时器只读结果；避免每 3 秒在主线程全量枚举进程。
        self._av_detect_running = False
        self._av_detect_found = False
        self.hotkey = GlobalHotkey()
        # 系统控制（音量 / Wi-Fi / 移动热点），小窗底部那排卡片用。
        self.system_controls = SystemControls()
        # GitHub Releases 更新检查 / 下载 / 安装。
        self.update_manager = UpdateManager(self.config_manager)
        # 按键序列编辑器用：全局录制键盘输入（QML 侧名字是 KeyRecorder）。
        self.key_recorder = KeyRecorder()
        # 单实例消息服务端（见 start_single_instance_server）。
        self._single_server: SingleInstanceServer | None = None
        self._tray_wired = False
        self._screen_wired = False
        # 安全模式：不装全局热键钩子、不跑系统状态轮询与配置监听。
        self.launch_mode = self.config_manager.getLaunchMode()

        self._pin_rinui_backdrop()
        self._wire_config()

    @staticmethod
    def _rinui_config_path() -> Path:
        """RinUI 自己算 ``rin_ui.json`` 路径的同一套规则。"""
        base = QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)
        root = Path(base) if base else Path.home() / ".RinUI"
        return root / "RinUI" / "config" / "rin_ui.json"

    @classmethod
    def _prepare_rinui_config(cls) -> Path:
        """``init_config()`` 之前先检查 ``rin_ui.json``。

        RinUI 0.5.0 的 ``load_config()`` 直接 ``json.load``：BSOD / 断电留下
        半截 JSON 时它会抛 ``JSONDecodeError``，把整个启动流程带走。这里在
        init 之前把坏文件改名保留、优先用 ``.bak`` 恢复，再让 RinUI 自己跑。
        """
        path = cls._rinui_config_path()
        backup = path.with_name(f"{path.name}.bak")
        if path.is_file():
            try:
                with open(path, encoding="utf-8") as handle:
                    json.load(handle)
            except OSError, ValueError:
                logger.warning("rin_ui.json 无法解析，保留坏文件并尝试恢复")
                stamp = time.strftime("%Y%m%d-%H%M%S")
                try:
                    path.replace(path.with_name(f"{path.name}.corrupt-{stamp}"))
                except OSError:
                    logger.debug("无法重命名损坏的 rin_ui.json", exc_info=True)
                restored = False
                if backup.is_file():
                    try:
                        with open(backup, encoding="utf-8") as handle:
                            json.load(handle)
                        shutil.copyfile(backup, path)
                        restored = True
                    except OSError, ValueError:
                        logger.debug("rin_ui.json.bak 也不可用", exc_info=True)
                if not restored:
                    try:
                        path.unlink(missing_ok=True)
                    except OSError:
                        logger.debug("无法移除损坏的 rin_ui.json", exc_info=True)
        try:
            init_config()
        except Exception:
            logger.exception("RinUI init_config failed; backdrop pinning skipped")
            return path
        # 当前文件是合法的：留一份 .bak，下一次 BSOD 截断时有东西可回退。
        try:
            if path.is_file():
                shutil.copyfile(path, backup)
        except OSError:
            logger.debug("无法备份 rin_ui.json", exc_info=True)
        return path

    def _install_rinui_atomic_writer(self) -> None:
        """把 RinUI 的 ``RinConfig.save_config`` 换成原子写。

        RinUI 0.5.0 在每次窗口激活时都会 ``save_config()``，内部是直接
        ``open("w")``；BSOD / 断电正好撞上就会留下半截 JSON。上游不在本仓库，
        这里在运行期换掉这一个方法，写入走同目录临时文件 + ``os.replace``。
        """
        path = self._rinui_config_path()

        last_saved: list[str | None] = [None]

        def save_config() -> None:
            try:
                text = json.dumps(RinConfig.config, ensure_ascii=False, indent=4)
            except TypeError, ValueError:
                logger.debug("RinUI config is not serializable", exc_info=True)
                return
            # RinUI 在每次窗口激活时都会 save_config()。内容没变就别写：每次
            # 激活都新建临时文件 + os.replace 会被实时防护扫描（360 上偶发卡顿）。
            if text == last_saved[0]:
                return
            try:
                if path.is_file() and path.read_bytes() == text.encode("utf-8"):
                    last_saved[0] = text
                    return
            except OSError:
                pass
            if atomic.atomic_write_text(path, text):
                last_saved[0] = text

        RinConfig.save_config = save_config

    def _pin_rinui_backdrop(self) -> None:
        """把 RinUI 的全局材质钉在云母（Win10 钉在不透明）。

        RinUI 的 WinEventFilter 会在窗口**激活**时把 ``RinConfig["backdrop_effect"]``
        刷给所有已注册窗口（``ThemeManager.windows`` 是类级列表）。旧版本设置页
        写过 acrylic，那份值会一直残留 —— 这就是编辑窗口时有时无的亚克力来源。

        必须先 ``init_config()``：它会把磁盘上的 ``rin_ui.json`` 读回来，
        覆盖掉之前写进内存的值。旧代码在 init 之前赋值，于是每次启动都被
        RinUI 的默认 ``acrylic`` 冲掉 —— Win10 设置窗口全透明的根因。
        """
        try:
            self._prepare_rinui_config()
            self._install_rinui_atomic_writer()
            desired = (
                BackdropEffect.Mica.value if is_win11()
                else BackdropEffect.None_.value)
            # 只在值真的不同时写：避免每次启动重写 JSON（BSOD 截断风险）。
            if RinConfig["backdrop_effect"] != desired:
                RinConfig["backdrop_effect"] = desired
        except Exception:
            logger.debug("Failed to pin RinUI backdrop", exc_info=True)

    def _wire_screen(self) -> None:
        """主屏 / 分辨率 / 任务栏变化时重新贴角。"""
        if self._screen_wired:
            return
        self._screen_wired = True
        # primaryScreenChanged 是 QGuiApplication 的实例信号；直接拿类属性
        # 是 Signal 描述符，没有 connect()。
        app = QGuiApplication.instance()
        if app is not None:
            app.primaryScreenChanged.connect(self._on_primary_screen_changed)
        self._attach_primary_screen()

    def _on_primary_screen_changed(self, _screen=None) -> None:
        self._attach_primary_screen()
        self.sync_primary_screen()

    def _attach_primary_screen(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        # 主屏没变就别碰信号：同一块屏重复 disconnect 会打印 libpyside 警告。
        previous, self._attached_screen = self._attached_screen, screen
        if previous is screen:
            return
        if previous is not None:
            for signal in (previous.availableGeometryChanged, previous.geometryChanged):
                try:
                    signal.disconnect(self.sync_primary_screen)
                except RuntimeError, TypeError:
                    pass
        for signal in (screen.availableGeometryChanged, screen.geometryChanged):
            signal.connect(self.sync_primary_screen)

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------
    def _wire_config(self) -> None:
        """Re-apply the OS-level settings whenever they change in the UI."""
        settings = self.config_manager.config["settings"]
        self.config_manager.hotkeyChanged.connect(self.apply_hotkey)
        self.config_manager.trayEnabledChanged.connect(self.apply_tray)
        # 材质模式 / 透明度变化后，重新给所有窗口套一次背景。
        self.config_manager.settingsChanged.connect(self.apply_backdrop)
        # 360 兼容开关被手动关掉 / 打开时，对齐本次会话的监护进程。
        self.config_manager.settingsChanged.connect(self._sync_antivirus_guard)
        # QML 里的页面够不到窗口对象，页面级请求统一从后端转上来。
        self.config_manager.pageRequested.connect(self.show_page)
        # 托盘气泡是「通知」的一个渠道，由 ConfigManager 按类别分发；
        # 直接把 showToast 转发给托盘会让每条提示都多出一份气泡。
        self.config_manager.attachTraySink(
            lambda message, _severity: self.tray.show_message("Rin Launcher", message))
        # 系统控制与更新器的提示走各自的通知类别。
        self.system_controls.notify.connect(
            lambda message, severity: self.config_manager.notifyEvent(
                "system", message, severity))
        self.update_manager.notify.connect(
            lambda message, severity: self.config_manager.notifyEvent(
                "update", message, severity))

        # 热键与托盘放到小窗首帧之后：pynput 的全局键盘钩子和 QSystemTrayIcon
        # 都要跟系统打交道，没必要挡在「小窗可见」这条关键路径上。
        # 恢复模式是独立救命通道：不注册热键、不装托盘、不跑系统状态轮询。
        if self.recovery_only:
            logger.warning("%s 模式：跳过热键、托盘与系统状态轮询", self.launch_mode)
            return
        QTimer.singleShot(120, lambda: self.apply_hotkey(
            str(settings.get("globalHotkey", ""))))
        QTimer.singleShot(120, lambda: self.apply_tray(
            bool(settings.get("showTray", True))))

    @property
    def safe_mode(self) -> bool:
        return self.launch_mode == "safe" or self.config_manager.app_mode.safe_mode

    @property
    def recovery_only(self) -> bool:
        """恢复类启动：整个进程只为恢复窗口存在，不建常驻组件。"""
        return self.launch_mode in ("recovery", "safe", "diagnostic")

    def _wire_tray(self) -> None:
        # 托盘可以在设置里反复开关，重复连接会让一次点击触发多次。
        if self._tray_wired:
            return
        self._tray_wired = True
        self.tray.toggleLauncherRequested.connect(self.toggle_compact)
        self.tray.contextMenuRequested.connect(self.show_tray_menu)

    # ------------------------------------------------------------------
    # Window creation
    # ------------------------------------------------------------------
    def _create_window(self, entry: Path) -> RinUIWindow | None:
        """创建一个窗口（三个窗口共享同一个 QML 引擎），并注入所有后端对象。"""
        if not entry.is_file():
            logger.error("QML entry point is missing: %s", entry)
            return None

        # 共享引擎：三个窗口复用同一个 QQmlApplicationEngine，组件解析结果与
        # RinUI 单例（Theme / Utils）被缓存下来。本机 offscreen 实测依次创建
        # 小窗 / 编辑 / 设置的总耗时从 3696 ms 降到 1449 ms，编辑窗口单独看
        # 从 2334 ms 降到 840 ms —— 「首次打开设置或启动台编辑界面卡顿」
        # 主要就是这里。
        #
        # 代价：Theme / Utils 从「每个窗口一份」变成「全局一份」。这两个单例
        # 承载的本来就是全局设置（主题、强调色），各窗口里的 applyAccentColor()
        # / applyThemeSetting() 写的也是同一份值，共享反而消掉了「某个窗口
        # 没跟上主题」这类不一致。
        window = RinUIWindow(shared_engine=True)
        context = window.engine.rootContext()
        context.setContextProperty("ConfigManager", self.config_manager)
        context.setContextProperty("KeyRecorder", self.key_recorder)
        context.setContextProperty("SystemControls", self.system_controls)
        context.setContextProperty("UpdateManager", self.update_manager)
        context.setContextProperty("TrayBridge", self.tray_bridge)
        # QML 侧少数几处要按系统代际分流（Win10 没有系统材质与系统圆角）。
        # 用 context property 而不是往 ConfigManager 上加属性：后者是配置门面，
        # 不该混进系统能力探测，而且 getRuntimeInfo() 会触发一次 WMI 查询。
        context.setContextProperty("IsWin11", bool(is_win11()))
        window.load(entry)

        if window.root_window is None:
            for error in window.engine.errors():
                logger.error("QML: %s", error.toString())
            logger.error("Failed to load %s", entry)
            return None
        if ICON_FILE.is_file():
            window.setIcon(ICON_FILE)
        # RinUI 刷过全局材质之后，把整套按窗口角色重新铺一遍（启动台回亚克力）。
        self.apply_backdrop()
        self._settle_backdrop(window)
        return window

    def create_compact_window(self) -> bool:
        window = self._create_window(COMPACT_ENTRY)
        if window is None:
            return False

        self.compact = window
        root = window.root_window
        # 小窗是独立的 QML 根，跨窗口的请求统一走信号回到这里。
        root.openMainRequested.connect(self.show_page)
        root.hideRequested.connect(self.hide_compact)
        root.quitRequested.connect(self.quit)
        self._wire_compact_menu(root)

        # 小窗不是 RinUI 的 FluentWindow，需要手动把 hwnd 注册给 ThemeManager，
        # 之后才能用和完整窗口同一套云母 / 增强云母。
        window.theme_manager.set_window(root)

        # 桌面挂件：沉底、不抢焦点，窗口本体按 Win11 的 8px 圆角裁切。
        effects.apply_no_focus_tool_window(root)
        effects.apply_bottom_layer(root)
        effects.apply_win11_round_corners(root)
        # QML 侧要知道自己在哪一代系统上：Win10 没有系统圆角也没有系统材质，
        # 卡片必须自己铺满不透明底色，透明度设置也得禁掉。
        root.setProperty("win11", bool(is_win11()))
        self.apply_backdrop(window)
        # Win10 的 Acrylic 画在整个矩形窗口上，必须用 region 把圆角外裁掉。
        # 尺寸 / 形态 / DPI 变化后半径都会变，统一在这些信号里重设。
        self._update_compact_region()
        root.widthChanged.connect(self._update_compact_region)
        root.heightChanged.connect(self._update_compact_region)
        try:
            root.screenChanged.connect(self._update_compact_region)
        except AttributeError, TypeError:
            logger.debug("screenChanged is unavailable", exc_info=True)
        # 形态 / 圆角变化不一定改窗口尺寸，QML 侧专门发了 regionRadiusChanged；
        # 界面还没提供这个信号时静默跳过。
        region_signal = getattr(root, "regionRadiusChanged", None)
        if region_signal is not None:
            try:
                region_signal.connect(self._update_compact_region)
            except AttributeError, TypeError:
                logger.debug("regionRadiusChanged is not connectable", exc_info=True)
        # 先把主屏几何灌进去，再让 QML 自己贴边（height 绑定会触发重算）。
        self._wire_screen()
        self.sync_primary_screen()
        return True

    def _update_compact_region(self, *_args) -> None:
        """Win10：按当前尺寸 / DPR / 圆角把小窗裁成与 QML 卡片一致的圆角。"""
        if self.compact is None or self.compact.root_window is None:
            return
        if is_win11():
            return
        root = self.compact.root_window
        try:
            radius = int(root.property("surfaceRadius") or 8)
        except TypeError, ValueError:
            radius = 8
        # 同一块屏上改缩放时只有 devicePixelRatioChanged 会响，漏接就会按旧
        # DPR 算出偏小的圆角。换屏后要换连接。
        self._attach_region_screen(root)
        ratio = float(root.devicePixelRatio()) if hasattr(
            root, "devicePixelRatio") else 1.0
        geometry = effects.region_geometry(
            float(root.width()), float(root.height()), radius, ratio)
        try:
            dark = bool(self.compact.theme_manager.is_dark_theme())
        except Exception:
            dark = False
        region_ok = effects.apply_round_window_region(root, radius)
        if not region_ok:
            logger.warning("SetWindowRgn failed; compact window goes opaque")
        # Win10 的 Acrylic 由 DWM 单独合成，**不遵守窗口 region**：region 裁掉的
        # 只是内容层，材质层仍然是矩形，四角照样露出直角色块。圆角优先，无论
        # region 成败都把材质降级成不透明，让 QML 卡片自己的 radius 成为唯一的
        # 圆角来源。Win11 走 DWM 圆角，不进这里。
        effects.apply_backdrop(root, BackdropEffect.None_.value, dark)
        root.setProperty("backdropActive", False)
        # 光裁客户区还不够：DWM 仍会给顶层窗口画一圈非客户区边框，那圈边框不受
        # SetWindowRgn 影响，浅色主题下就是「圆角外一圈方角白底」。
        # DWMWA_BORDER_COLOR 只在 Win11 有，Win10 只能关掉非客户区渲染。
        frame_ok = effects.disable_dwm_frame(root)
        if not frame_ok:
            logger.debug(
                "DWM frame removal unavailable; a 1px border may remain visible")
        logger.debug(
            "Compact region applied (opaque): %s region=%s frame=%s",
            geometry, region_ok, frame_ok)

    def _attach_region_screen(self, root: QObject) -> None:
        """把当前屏幕的 DPI 变化接到 region 重算上（只连一次，换屏时换连接）。"""
        try:
            screen = root.screen() if hasattr(root, "screen") else None
        except AttributeError, TypeError:
            screen = None
        if screen is self._dpi_screen:
            return
        previous = self._dpi_screen
        self._dpi_screen = screen
        if previous is not None:
            try:
                previous.devicePixelRatioChanged.disconnect(self._update_compact_region)
            except RuntimeError, TypeError:
                logger.debug("Cannot detach DPI handler", exc_info=True)
        if screen is None:
            return
        try:
            screen.devicePixelRatioChanged.connect(self._update_compact_region)
        except AttributeError, TypeError:
            logger.debug("devicePixelRatioChanged is unavailable", exc_info=True)

    def _wire_compact_menu(self, root: QObject) -> None:
        """给小窗里的独立菜单窗口补圆角。

        菜单是不透明顶层窗口，圆角不能再靠「窗口透明 + QML 圆角矩形」，
        否则透明表面一旦丢帧，整块菜单会变成透明的。Win11 让 DWM 裁，
        Win10 用窗口 region 裁，和启动台本体同一套策略。
        """
        menu = root.findChild(QObject, "compactMenuWindow")
        if menu is None:
            logger.warning("Compact menu window is missing")
            return
        self._compact_menu = menu
        effects.apply_win11_round_corners(menu)
        for signal_name in ("widthChanged", "heightChanged", "visibleChanged"):
            signal = getattr(menu, signal_name, None)
            if signal is not None:
                signal.connect(self._update_compact_menu_region)
        self._update_compact_menu_region()

    def _update_compact_menu_region(self, *_args) -> None:
        """Win10：菜单显示 / 改尺寸时重设圆角 region。"""
        menu = self._compact_menu
        if menu is None or is_win11():
            return
        try:
            height = int(menu.property("height") or 0)
            visible = bool(menu.property("visible"))
        except TypeError, ValueError:
            return
        # 收起时 height 会回到 8；此时留着上一份 region，避免下次 show()
        # 前把菜单裁成一条。真正显示前一定还会再调一次。
        if height <= 8 and not visible:
            return
        try:
            radius = int(menu.property("surfaceRadius") or 8)
        except TypeError, ValueError:
            radius = 8
        if not effects.apply_round_window_region(menu, radius):
            logger.debug("Failed to apply compact menu region")

    def sync_primary_screen(self, *_args) -> None:
        """把主显示器的可用区域同步给小窗。

        QML 里的 ``Screen`` 跟着窗口当前所在屏幕走，多显示器时用它算「主屏右下角」
        会跑到别的屏上；这里统一用 ``QGuiApplication.primaryScreen()``。
        """
        if self.compact is None or self.compact.root_window is None:
            return
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        rect = screen.availableGeometry()
        root = self.compact.root_window
        root.setProperty("primaryX", rect.x())
        root.setProperty("primaryY", rect.y())
        root.setProperty("primaryWidth", rect.width())
        root.setProperty("primaryHeight", rect.height())

    def create_editor_window(self) -> bool:
        # 幂等：预热与用户点击可能撞在一起，重复创建会把手里的引用换掉、
        # 旧窗口泄漏，而且用户看到的是「点了两次才出来」。
        if self.editor is not None:
            return True
        window = self._create_window(EDITOR_ENTRY)
        if window is None:
            return False
        self.editor = window
        window.root_window.closeRequested.connect(
            lambda: self._close_window(window))
        self.apply_backdrop(window)
        return True

    def prewarm_editor_window(self) -> None:
        """启动后预热编辑窗口（失败只记日志，不弹托盘气泡）。"""
        if self.editor is not None:
            return
        logging_setup.mark_phase("prewarm-editor:start")
        if not self.create_editor_window():
            logger.warning("启动预热：编辑窗口创建失败，首次打开会更慢")
            return
        logging_setup.mark_phase("prewarm-editor:done")

    def prewarm_settings_window(self) -> None:
        """启动后预热设置窗口（失败只记日志，不弹托盘气泡）。"""
        if self.settings is not None:
            return
        logging_setup.mark_phase("prewarm-settings:start")
        if not self.create_settings_window():
            logger.warning("启动预热：设置窗口创建失败，首次打开会更慢")
            return
        logging_setup.mark_phase("prewarm-settings:done")

    def create_settings_window(self) -> bool:
        # 同 create_editor_window：预热和用户点击共用这条路径，必须幂等。
        if self.settings is not None:
            return True
        window = self._create_window(SETTINGS_ENTRY)
        if window is None:
            return False
        self.settings = window
        window.root_window.closeRequested.connect(
            lambda: self._close_window(window))
        self.apply_backdrop(window)
        return True

    def ensure_editor_window(self) -> bool:
        if self.editor is not None:
            return True
        if not self.create_editor_window():
            self.tray.show_message("Rin Launcher", "启动台编辑窗口加载失败，可以看看日志")
            return False
        return True

    def ensure_settings_window(self) -> bool:
        if self.settings is not None:
            return True
        if not self.create_settings_window():
            self.tray.show_message("Rin Launcher", "设置窗口加载失败，可以看看日志")
            return False
        return True

    def create_oobe_window(self) -> bool:
        window = self._create_window(OOBE_ENTRY)
        if window is None:
            return False
        self.oobe = window
        if window.root_window is not None:
            window.root_window.closeRequested.connect(
                lambda: self._close_window(window))
        self.apply_backdrop(window)
        return True

    def ensure_oobe_window(self) -> bool:
        if self.oobe is not None:
            return True
        return self.create_oobe_window()

    def show_oobe(self) -> bool:
        if not self.ensure_oobe_window():
            return False
        root = self.oobe.root_window
        if root is None:
            return False
        root.show()
        root.raise_()
        root.requestActivate()
        self._settle_backdrop(self.oobe)
        return True

    def create_recovery_window(self) -> bool:
        window = self._create_window(RECOVERY_ENTRY)
        if window is None:
            return False
        self.recovery = window
        if window.root_window is not None:
            window.root_window.closeRequested.connect(
                lambda: self._close_window(window))
        self.apply_backdrop(window)
        return True

    def ensure_recovery_window(self) -> bool:
        if self.recovery is not None:
            return True
        if not self.create_recovery_window():
            self.tray.show_message("Rin Launcher", "恢复模式窗口加载失败，可以看看日志")
            return False
        return True

    def show_recovery(self) -> bool:
        if not self.ensure_recovery_window():
            return False
        root = self.recovery.root_window
        if root is None:
            return False
        root.show()
        root.raise_()
        root.requestActivate()
        self._settle_backdrop(self.recovery)
        return True

    def start_single_instance_server(self) -> None:
        """守着单实例的本地套接字：第二个进程请求「亮出小窗」时照办。"""
        self._single_server = SingleInstanceServer(self.app)
        self._single_server.showRequested.connect(self.show_compact)
        self._single_server.quitRequested.connect(self.quit)

    # ------------------------------------------------------------------
    # OS integration
    # ------------------------------------------------------------------
    def apply_hotkey(self, sequence: str) -> None:
        if not self.hotkey.register(sequence):
            logger.info("No global hotkey registered (configured value: %r)", sequence)

    def _window_backdrop(self, window: RinUIWindow | None) -> str:
        """每个窗口用哪种材质，看窗口角色，不看设置。

        * Win11 启动台 → Acrylic：它是置底、不激活的桌面挂件，云母在非激活窗口上
          会被合成成一块实色，只有亚克力能把壁纸真正透出来。
        * Win11 其它窗口（设置 / OOBE / 编辑 / 恢复）→ 经典云母。
        * Win10 → 一律不铺材质。
        """
        # 顺序很关键：``not is_win11()`` 必须排在 compact 分支**前面**。
        # 排在后面时，show_compact() 的调用链是
        #   _update_compact_region()  → 材质降级成 None_、backdropActive=False
        #   _settle_backdrop()        → apply_backdrop() 又把 Acrylic 铺回去
        # 于是每次显示小窗都自我推翻一次，1.2.10 的「Win10 放弃材质换圆角」
        # 在真机上等于没生效 —— 用户看到的仍是圆角卡片下面垫着一块方角材质。
        if not is_win11():
            return BackdropEffect.None_.value
        if window is self.compact:
            return BackdropEffect.Acrylic.value
        return BACKDROP_EFFECT.value

    def apply_backdrop(self, target: RinUIWindow | None = None) -> None:
        """给窗口套系统材质（默认全部窗口）。"""
        if not is_windows():
            return
        targets = (target,) if target is not None else (
            self.compact, self.editor, self.settings, self.recovery, self.oobe)
        for window in targets:
            if window is None or window.root_window is None:
                continue
            effect = self._window_backdrop(window)
            try:
                dark = bool(window.theme_manager.is_dark_theme())
            except Exception:
                dark = False
            # 启动台走旧接口的 Acrylic 模糊：系统版 Acrylic 只给激活窗口绘制，
            # 置底挂件用它会被合成成一块实色灰。
            ok = effects.apply_backdrop(
                window.root_window, effect, dark,
                legacy_acrylic=window is self.compact)
            applied = bool(ok and effect != BackdropEffect.None_.value)
            if window is self.compact:
                window.root_window.setProperty("backdropActive", applied)
                # 小窗的卡片本身就有不透明下限，不需要额外的兜底层。
                window.root_window.setProperty("materialFallback", False)
            else:
                # 材质失败（DWM 关闭 / 远程桌面）时，QML 侧铺一层实色背景，
                # 否则 RinUI 的 FluentWindowBase 会按 backdropEnabled=true
                # 把窗口画成全透明。
                window.root_window.setProperty("materialFallback", not applied
                                               and effect != BackdropEffect.None_.value)

    def _settle_backdrop(self, window: RinUIWindow | None) -> None:
        """窗口可见之后再补一次材质。

        DWM 的 SystemBackdrop 属性在窗口首次合成之前设置会被丢掉 —— 表现就是
        桌面小窗永远是一块灰色实底。show() 之后同步补一次、稍后再补一次最稳。
        """
        if window is None or window.root_window is None:
            return
        self.apply_backdrop(window)
        QTimer.singleShot(120, lambda: self.apply_backdrop(window))

    def apply_tray(self, enabled: bool) -> None:
        if enabled:
            if self.tray.start():
                self._wire_tray()
                logger.info("Tray diagnostics: %s", self.tray.diagnostics())
        else:
            self.tray.stop()

    # ------------------------------------------------------------------
    # Window operations (also invoked from the tray)
    # ------------------------------------------------------------------
    @staticmethod
    def _visible(window: RinUIWindow | None) -> bool:
        return (
            window is not None
            and window.root_window is not None
            and window.root_window.isVisible()
        )

    def show_compact(self) -> None:
        if self.compact is None or self.compact.root_window is None:
            return
        root = self.compact.root_window
        root.show()
        # 窗口刚显示时 DPI / 几何才最终确定，Win10 的圆角裁剪要再补一次。
        self._update_compact_region()
        # 小窗可见时才需要系统状态轮询；隐藏期间不碰 WinRT。
        if not self.safe_mode:
            self.system_controls.setActive(True)
        # 小窗带 WindowDoesNotAcceptFocus，requestActivate() 是无效调用（Qt 会打一条
        # 警告）。置底窗口不能 raise_()（那会把它翻到别的窗口上面），显示完再向
        # 系统兜一次底，防止刚显示时被抬到前台。
        effects.apply_bottom_layer(root)
        # 置底之后再补亚克力：材质属性在窗口可见前设会被 DWM 丢掉。
        self._settle_backdrop(self.compact)
        if not self._compact_shown_once:
            self._compact_shown_once = True
            logging_setup.mark_phase("compact-window-visible")
            # 主窗口首帧：360 卡死防护从这里开始计时/启动监护。
            QTimer.singleShot(0, self._start_antivirus_guard)

    # ------------------------------------------------------------------
    # 360 卡死防护（见 rin_launcher/antivirus_guard.py）
    # ------------------------------------------------------------------
    def _start_antivirus_guard(self) -> None:
        """首帧（或最小化启动完成）后启动 360 监护与开关轮询。

        跳过条件：恢复类模式、手动重启（``--manual-restart``）、防循环标记。
        """
        if self._av_guard_started or self.recovery_only:
            return
        if antivirus_guard.MANUAL_RESTART_FLAG in sys.argv[1:]:
            logger.info("手动重启：本次跳过 360 卡死防护")
            return
        config_dir = self.config_manager.config_dir
        if antivirus_guard.consume_skip_marker(config_dir):
            logger.info("读到 360 防循环标记：本次跳过卡死防护")
            return
        if antivirus_guard.consume_update_restart_marker(config_dir):
            logger.info("本次启动来自更新后重启")
        self._av_guard_started = True
        self._spawn_antivirus_guard()
        self._av_timer = QTimer()
        self._av_timer.setInterval(3000)
        self._av_timer.timeout.connect(self._poll_antivirus_guard)
        self._av_timer.start()
        QTimer.singleShot(0, self._poll_antivirus_guard)

    def _spawn_antivirus_guard(self) -> None:
        if self._av_guard_proc is not None and self._av_guard_proc.poll() is None:
            return
        command, cwd = antivirus_guard.guard_command(
            os.getpid(), self.config_manager.config_dir)
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            self._av_guard_proc = subprocess.Popen(
                command, cwd=cwd, creationflags=flags)
            logger.info("360 卡死防护监护进程已启动：pid=%s", self._av_guard_proc.pid)
        except OSError:
            logger.exception("无法启动 360 卡死防护监护进程")
            self._av_guard_proc = None

    def _stop_antivirus_guard(self) -> None:
        process = self._av_guard_proc
        self._av_guard_proc = None
        if process is None:
            return
        try:
            if process.poll() is None:
                process.terminate()
        except OSError:
            logger.debug("终止 360 监护进程失败", exc_info=True)

    def _sync_antivirus_guard(self) -> None:
        """设置变化后对齐监护进程：手动关掉开关就停掉本次会话的防护。"""
        if not self._av_guard_started:
            return
        if self.config_manager.antivirus_manual_off:
            if self._av_guard_proc is not None:
                logger.info("用户手动关闭了 360 卡死防护，停止本次会话的监护")
            self._stop_antivirus_guard()
        else:
            self._spawn_antivirus_guard()

    def _poll_antivirus_guard(self) -> None:
        """检测到 360 在运行且开关为关时自动打开开关并写回配置。

        进程枚举（每个 PID 一次 OpenProcess）放在后台线程里跑，定时器只读结果；
        否则设置关着时主线程每 3 秒就要卡一下。
        """
        if not self._av_guard_started:
            return
        if self.config_manager.antivirus_manual_off:
            return
        if bool(self.config_manager.config["settings"].get(antivirus_guard.SETTING_KEY)):
            return
        if self._av_detect_found:
            self._av_detect_found = False
            self.config_manager.updateSettings({antivirus_guard.SETTING_KEY: True})
            logger.info("检测到 360 安全软件在运行，已自动打开 360 兼容重启开关")
            return
        if self._av_detect_running:
            return
        self._av_detect_running = True

        def work() -> None:
            try:
                found = bool(antivirus_guard.is_360_running())
            except Exception:
                logger.debug("360 检测失败", exc_info=True)
                found = False
            self._av_detect_found = found
            self._av_detect_running = False

        threading.Thread(target=work, name="rin-av-detect", daemon=True).start()

    def hide_compact(self) -> None:
        if self.compact is not None and self.compact.root_window is not None:
            self.compact.root_window.hide()
            self.system_controls.setActive(False)

    def toggle_compact(self) -> None:
        if self._visible(self.compact):
            self.hide_compact()
        else:
            self.show_compact()

    def show_editor(self) -> None:
        if not self.ensure_editor_window():
            return
        root = self.editor.root_window
        if root is None:
            return
        root.show()
        root.raise_()
        root.requestActivate()
        self._settle_backdrop(self.editor)

    def open_editor_slot(self, row: int, index: int) -> None:
        """小窗右键「编辑」：打开启动台编辑窗口并弹出对应格子的编辑器。"""
        self.show_editor()
        if self.editor is None or self.editor.root_window is None:
            return
        self.editor.root_window.setProperty(
            "pendingEdit", {"row": int(row), "index": int(index)})

    def show_settings(self, section: str = "") -> None:
        if not self.ensure_settings_window():
            return
        root = self.settings.root_window
        if root is None:
            return
        root.show()
        root.raise_()
        root.requestActivate()
        self._settle_backdrop(self.settings)
        if section:
            # 新窗口的 QML 连接可能还没建好，稍等一拍再滚到目标分组。
            QTimer.singleShot(
                180, lambda: self.config_manager.requestSettingsSection(section))

    def show_page(self, page: str) -> None:
        """兼容旧路由：launcher 开编辑窗口，about 进设置分类，其余都进设置窗口。"""
        if page == "launcher":
            self.show_editor()
        elif page == "compact":
            self.show_compact()
        elif page == "hide":
            self.hide_compact()
        elif page == "quit":
            self.quit()
        elif page == "recovery":
            self.enter_recovery_mode()
        elif page == "about":
            self.show_settings("about")
        elif page == "oobe":
            self.show_oobe()
        else:
            self.show_settings()

    def show_tray_menu(self, x: int, y: int) -> None:
        """托盘右键：交给小窗引擎渲染，和启动台右键菜单共用同一个浮层。

        原生 QMenu 在 Windows 上是方角系统窗口，做不出启动台那套圆角与
        间距，所以菜单项与样式全部由 QML 的 ``CompactMenuWindow`` 负责。
        走信号不走 ``invokeMethod``：QML 函数的松类型参数是 QVariant，
        ``Q_ARG(int, …)`` 匹配失败时调用会静默什么都不做。
        """
        if self.compact is None or self.compact.root_window is None:
            logger.warning("托盘菜单需要小窗引擎，但小窗尚未创建")
            return
        logger.debug("Forwarding tray context menu to QML at (%d, %d)", x, y)
        self.tray_bridge.showMenu.emit(int(x), int(y))

    def enter_recovery_mode(self) -> None:
        """重启到独立的恢复进程。

        恢复窗口不再和主程序共存：先拉起一个 ``--recovery`` 进程，再退出当前
        进程。回调函数也走这里，所以已经是恢复进程时只把窗口抬到前面。
        """
        if self.recovery_only:
            self.show_recovery()
            return
        self.config_manager.restartWithMode("recovery")

    def _close_window(self, window: RinUIWindow) -> None:
        """编辑 / 设置窗口的关闭按钮只收起自己 —— 小窗还在，程序不退出。"""
        if window.root_window is not None:
            window.root_window.hide()
        if (not self.tray.started and not self._visible(self.compact)
                and not self._visible(self.editor) and not self._visible(self.settings)
                and not self._visible(self.recovery) and not self._visible(self.oobe)):
            self.quit()

    def _auto_check_updates(self) -> None:
        if self.config_manager.config["settings"].get("autoCheckUpdates", True):
            self.update_manager.checkSilently()

    def log_startup_notes(self) -> None:
        """把上次更新的结论写进日志（日志初始化在这之后，所以单独调）。"""
        note = self.update_manager.takeStartupNote()
        if not note:
            return
        if "失败" in note:
            logger.warning("%s", note)
        else:
            logger.info("%s", note)

    def _check_startup_mismatch(self) -> None:
        """设置里开了自启动、系统里却没有（或指向旧程序）时提示一次。

        旧版本用坏的 ``sys.executable`` 创建的任务 / Run 值会指向
        ``python.exe``；这里只在启动后查一次，避免每帧读注册表。
        """
        if self.recovery_only or self.config_manager.isFirstRun():
            return
        configured = str(self.config_manager.config["settings"].get(
            "startupMode", "off"))
        if configured == "off":
            return
        from rin_launcher import autostart

        try:
            actual = autostart.startup_state()
        except Exception:
            logger.debug("检查启动项状态失败", exc_info=True)
            return
        if actual == configured:
            return
        logger.warning("启动项与设置不一致：设置=%s，实际=%s", configured, actual)
        self.config_manager.showToast.emit(
            "自启动项已失效，可能还指向旧版本；请在设置 → 通用 → 启动方式里重新选择一次。",
            "warning")

    def quit(self) -> None:
        if self._av_timer is not None:
            self._av_timer.stop()
        self._stop_antivirus_guard()
        self.key_recorder.stop()
        self.hotkey.unregister()
        self.tray.stop()
        self.system_controls.stop()
        self.update_manager.stop()
        self.config_manager.stopWatching()
        # quit() 会被「关掉最后一个窗口」和 run() 的 finally 各调一次，
        # 摘要只写一遍，否则日志尾部会出现两条一样的统计。
        if not self._quit_logged:
            self._quit_logged = True
            logger.info("%s", logging_setup.summary())
        self.app.quit()

    def run(self) -> int:
        # 恢复类启动只开恢复窗口，小窗 / 托盘 / 热键一概不建。
        if self.recovery_only:
            if not self.show_recovery():
                logger.error("恢复模式窗口加载失败，退出进程")
                return 1
        elif self.config_manager.isFirstRun():
            # 首次运行只开 OOBE；小窗已经建好但先藏着，完成引导后再亮出来。
            logger.info("首次运行：展示 OOBE")
            self.show_oobe()
        elif not (self.config_manager.config["settings"].get("startMinimized", False)
                  or self.config_manager.app_mode.start_minimized):
            self.show_compact()
        if not self.recovery_only and not self.config_manager.isFirstRun():
            self.config_manager.applyShellPreferences()
            if (self.config_manager.config["settings"].get("startMinimized", False)
                    or self.config_manager.app_mode.start_minimized):
                # 启动时最小化：小窗没有首帧，加载流程走完就开始 360 监护。
                QTimer.singleShot(0, self._start_antivirus_guard)
        # 这些都不是「小窗可见」的必要条件，推迟到首帧之后：
        #   * watchdog 的导入与文件监听（几十毫秒）；
        #   * schtasks 子进程查任务计划状态；
        #   * 静默更新检查（本来就在 5 秒后）。
        if not self.recovery_only:
            # 1.2.12：整体往后挪一点，避开启动瞬间与实时防护的扫描高峰。
            QTimer.singleShot(2500, self.config_manager.startWatching)
            QTimer.singleShot(6000, self.config_manager._start_startup_prefetch)
            QTimer.singleShot(8000, self._auto_check_updates)
            # 编辑 / 设置窗口现在共享 QML 引擎，但首次创建仍要走一遍实例化
            # （本机 offscreen 实测：编辑 840 ms、设置 310 ms）。首帧之后错开
            # 建好再 hide()，用户点「设置」时就只剩 show()。
            # 时间点分开是刻意的：两者放在同一个事件循环轮次里会各卡一次主线程；
            # 挪到 10 s 之后，避开启动阶段那串本来就排着的一次性任务。
            QTimer.singleShot(14000, self.prewarm_editor_window)
            QTimer.singleShot(18000, self.prewarm_settings_window)
            QTimer.singleShot(16000, self._check_startup_mismatch)

        try:
            return self.app.exec()
        finally:
            self.quit()


def main() -> int:
    # 隐藏入口（--runtime-info / --guard360 / --set-startup-mode / --quit）在模块
    # 顶部 _try_early_cli() 里、导入 Qt 与 RinUI 之前就已经处理并退出。
    _install_crash_handler()
    app = QApplication(sys.argv)
    app.setApplicationName("Rin Launcher")
    app.setApplicationVersion(__version__)
    app.setOrganizationName("RinLauncher")
    app.setQuitOnLastWindowClosed(False)  # the tray keeps the app alive

    # 单实例：已经有实例在跑就把「亮出小窗」交给它，本进程直接退出。
    # 恢复类模式是救命通道，不抢锁也不被旧实例拦截。
    recovery_mode = any(arg in RECOVERY_FLAGS for arg in sys.argv[1:])
    # appmodset.conf 的 failsafe / recovery 也属于恢复类启动，同样不抢单实例锁。
    # 只读安装目录不够：Program Files 下恢复标记会写到数据目录的覆盖文件，
    # 必须在抢锁之前就把覆盖值叠进来，否则恢复模式会被旧实例挡掉。
    from rin_launcher import app_mode as _app_mode
    from rin_launcher.config_manager import peek_config_dir

    conf_mode = _app_mode.effective_mode(
        _app_mode.load_effective(None, peek_config_dir())[0])
    recovery_mode = recovery_mode or conf_mode.recovery_only
    if not recovery_mode:
        guard = acquire_single_instance()
        if guard is None:
            notify_running_instance()
            return 0

    launcher = Launcher(app)
    _setup_logging(launcher.config_manager)
    # Launcher 的构造（读配置、QFileIconProvider、更新器、系统控制）是最重的
    # 一段同步工作，它的耗时到这一步才落得进日志。
    logging_setup.mark_phase("launcher-ready")
    _install_bundled_font()
    logging_setup.mark_phase("bundled-font-loaded")
    _log_runtime_info()
    _install_qml_logging()
    launcher.log_startup_notes()
    if launcher.recovery_only:
        logger.warning("%s 模式：独立进程，只加载恢复窗口（无小窗/托盘/热键）",
                       launcher.launch_mode)

    # 正常启动先建好小窗；恢复模式只建恢复窗口，连小窗都不建。
    if not recovery_mode:
        if not launcher.create_compact_window():
            return 1
        logging_setup.mark_phase("compact-window-created")
        launcher.start_single_instance_server()
        launcher.hotkey.activated.connect(launcher.toggle_compact)
    code = launcher.run()
    # 事件循环已经结束，ConfigManager 随时可能析构：先等在途的启动状态刷新把
    # 回调跑完，否则它会往已删除的 QObject 上 emit（退出日志的噪音）。
    from rin_launcher import autostart

    autostart.flush_pending_refresh()
    return code


if __name__ == "__main__":
    sys.exit(main())
