"""设置 / 启动台 / 系统类 QML 接口的 mixin 拆分（1.2.12）。

按 1.2.8 拆 config_backup / config_notify / config_thumbs 的同一约定：
只搬运方法，不改 QML 看到的 Slot / Property 名称；共用状态仍在
``ConfigManager.__init__`` 里初始化，常量与工具函数从 ``config_manager`` 复用。
"""

import logging
import os
import shutil
import sys
import threading
from pathlib import Path
from typing import Any

from PySide6.QtCore import Property, QCoreApplication, QTimer, Signal, Slot
from PySide6.QtWidgets import QFileDialog

from rin_launcher import app_mode, notifications, risk_rules, start_menu
from rin_launcher.config_manager import (
    APP_VERSION,
    SLOT_ACTION,
    SLOT_PATH,
    _default_config,
    _human_size,
)
from rin_launcher.config_schema import AUTO_UPDATE_MODES, DEFAULT_SETTINGS
from rin_launcher.elevation import is_admin, restart_application, restart_elevated_delayed
from rin_launcher.system_theme import read_system_accent_color

logger = logging.getLogger(__name__)

#: updates/ 里不能当临时文件清掉的条目：修复包源与待安装 / 安装中状态。
PROTECTED_UPDATE_FILES = frozenset({
    "repair-next.zip", "pending-install.json", "update-in-progress.json",
})



class SystemMixin:
    """风险提示 / 恢复模式 / 重启 / 更新通道入口的 QML 接口。"""

    # QML 绑定与后台扫描线程都靠这两个信号；随 mixin 一起搬过来。
    startMenuAppsChanged = Signal()
    startMenuLoadingChanged = Signal()

    # ── 风险提示 ─────────────────────────────────────────────────────
    @Slot("QVariantMap", result="QVariantMap")
    def checkSlotRisk(self, slot: dict) -> dict[str, Any]:
        """编辑器保存前问一句：这一格会不会动到系统要害。

        只给提示，不拦截；命中后由界面弹二次确认。
        """
        try:
            return risk_rules.check(dict(slot or {}))
        except Exception:
            logger.exception("Risk check failed")
            return {"level": "", "reasons": []}

    # ── 恢复模式 ─────────────────────────────────────────────────────
    @Slot(result=str)
    def getLaunchMode(self) -> str:
        """本次启动的模式：normal / recovery / safe / diagnostic。

        命令行旗标优先于 ``appmodset.conf``；两者都没写时是正常模式。
        """
        args = [str(item) for item in sys.argv[1:]]
        if "--recovery" in args:
            return "recovery"
        if "--safe-mode" in args:
            return "safe"
        if "--diagnostic" in args:
            return "diagnostic"
        return self.app_mode.launch_mode

    @Slot(result=bool)
    def isFirstRun(self) -> bool:
        """是否应该展示 OOBE（appmodset.conf 的 first-run）。"""
        return self.app_mode.first_run

    @Slot("QVariantMap", result=bool)
    def completeOobe(self, settings: dict) -> bool:
        """OOBE 完成：保存设置并把 first-run 写回 false。"""
        payload = dict(settings or {})
        # 启动方式不走 updateSettings（要碰注册表 / 任务计划），单独提出来。
        startup = payload.pop("startupMode", None)
        if payload:
            self.updateSettings(payload)
        if startup in ("off", "normal", "admin"):
            self.setStartupMode(str(startup))
        ok = app_mode.mark_first_run_done(self.app_mode_path.parent)
        if not ok:
            # 安装目录不可写：退到用户数据目录的一份覆盖配置，下次启动仍然生效。
            ok = app_mode.update(self.config_dir, {"first-run": False}, partial=True)
        if ok:
            self._app_mode_values["first-run"] = False
            self.showToast.emit("首次设置已完成", "success")
        else:
            self.showToast.emit("首次设置已应用，但配置目录不可写", "warning")
        self.applyShellPreferences()
        self.settingsChanged.emit()
        return ok

    @Slot()
    def openOobe(self) -> None:
        self.pageRequested.emit("oobe")

    @Slot(result="QVariantMap")
    def getAppModeInfo(self) -> dict[str, Any]:
        """设置页 / 关于页展示的启动配置摘要。"""
        mode = self.app_mode
        return {
            "path": str(self.app_mode_path),
            "firstRun": mode.first_run,
            "normalBoot": bool(self._app_mode_values.get("normal-boot", True)),
            "failsafe": mode.safe_mode,
            "debug": mode.debug,
            "channel": mode.channel,
            "recovery": bool(self._app_mode_values.get("recovery", False)),
            "launchMode": mode.launch_mode,
            "problems": list(self._app_mode_problems),
        }

    @Slot(result=bool)
    def resetAppSettings(self) -> bool:
        """只重置设置与通知开关，保留启动台槽位、图标与备份。"""
        self._create_backup(manual=True, silent=True)
        self._config["settings"] = dict(DEFAULT_SETTINGS)
        # channel 由 appmodset.conf 决定，重置后也不能把界面通道改回 stable。
        self._config["settings"]["updateChannel"] = app_mode.effective_mode(
            self._app_mode_values).channel
        self._config["notifications"] = notifications.defaults()
        saved = self.save(changed="settings")
        if saved:
            self.notificationsChanged.emit()
            self.applyRuntimeSettings()
            self.showToast.emit("应用设置已重置", "success")
        return saved

    @Slot(result="QVariantMap")
    def cleanTempFiles(self) -> dict[str, Any]:
        """清掉 updates/ 里的下载包与解包残留，返回删了几个、腾出多少。"""
        updates_dir = self.config_dir / "updates"
        removed = 0
        freed = 0
        legacy = self._app_root() / "old.zip"
        if legacy.is_file():
            try:
                freed += legacy.stat().st_size
                legacy.unlink()
                removed += 1
            except OSError:
                logger.debug("无法清理历史回滚包 %s", legacy, exc_info=True)
        if updates_dir.is_dir():
            for path in sorted(updates_dir.iterdir()):
                # 这些是更新 / 修复流程的运行期状态，删掉会丢修复包或下一次启动的
                # 待安装记录（AGENTS 硬约束 8）。
                if path.name in PROTECTED_UPDATE_FILES:
                    continue
                try:
                    if path.is_dir():
                        size = sum(item.stat().st_size
                                   for item in path.rglob("*") if item.is_file())
                        shutil.rmtree(path, ignore_errors=True)
                    else:
                        size = path.stat().st_size
                        path.unlink()
                except OSError:
                    logger.debug("无法清理临时文件 %s", path, exc_info=True)
                    continue
                removed += 1
                freed += size
        message = (f"已清理 {removed} 个临时文件，释放 {_human_size(freed)}"
                   if removed else "没有可清理的临时文件")
        self.showToast.emit(message, "success" if removed else "info")
        return {"removed": removed, "freed": _human_size(freed)}

    @Slot(result="QVariantMap")
    def getRecoveryInfo(self) -> dict[str, Any]:
        """恢复模式窗口的首屏信息。"""
        backups = self.listBackups()
        usage = self.getStorageUsage()
        return {
            "version": APP_VERSION,
            "launchMode": self.getLaunchMode(),
            "configDir": str(self.config_dir),
            "logDir": str(self.log_dir),
            "backupDir": str(self.backup_dir),
            "backupCount": len(backups),
            "latestBackup": backups[0]["name"] if backups else "",
            "latestBackupTime": backups[0]["time"] if backups else "",
            "logSize": usage.get("logSize", ""),
        }

    @Slot(str, result=bool)
    def restartWithMode(self, mode: str) -> bool:
        """带启动模式参数重启：recovery / safe / diagnostic / normal。"""
        mode = str(mode)
        # appmodset.conf 的 recovery / failsafe 优先级高于命令行之外的一切。
        # 去恢复模式必须先把 recovery==true 落盘：重启等待期间命令行参数只是
        # 一次性提示，文件标记才是「自动拉起后仍在恢复模式」的保证。
        if mode == "recovery":
            if not self._write_app_mode({"recovery": True, "failsafe": False}):
                self.showToast.emit(
                    "无法写入恢复标记（安装目录与数据目录不可写），程序不会重启",
                    "error")
                return False
        # 「继续使用」必须先把这两个标记清掉，否则重启后还是恢复进程。
        elif mode == "normal" and (self._app_mode_values.get("recovery")
                                   or self._app_mode_values.get("failsafe")):
            if not self._write_app_mode({"recovery": False, "failsafe": False}):
                # 两个位置都写不进去：重启只会再进恢复模式，先把原因说清楚。
                self.showToast.emit(
                    "无法清除恢复标记（安装目录与数据目录不可写），程序不会重启",
                    "error")
                return False
        flag = {"recovery": "--recovery", "safe": "--safe-mode",
                "diagnostic": "--diagnostic"}.get(mode, "")
        # 手动重启：新实例不参与 360 卡死防护（避免用户点一次重启又被重启）。
        extra = ["--manual-restart"]
        if flag:
            extra.insert(0, flag)
        if not restart_application(extra):
            self.showToast.emit("重启失败，可以看看日志", "error")
            return False
        # 先返回 QML，再退出事件循环：从托盘菜单 / 嵌套弹层里直接 quit
        # 偶尔会留下未关闭的事件循环，辅助脚本等不到旧 PID 消失。
        QTimer.singleShot(0, QCoreApplication.quit)
        return True

    @Slot(str)
    def requestPage(self, page: str) -> None:
        """QML 页面请求切到某一页（由 main.py 落到完整窗口上）。"""
        self.pageRequested.emit(str(page))

    @Slot(str)
    def requestSettingsSection(self, name: str) -> None:
        """标题栏「…」菜单里点设置分区：切到设置页对应的分类。"""
        name = str(name or "")
        self._pending_settings_section = name
        self.settingsSectionRequested.emit(name)

    @Slot(result=str)
    def takePendingSettingsSection(self) -> str:
        """设置页刚建好时取走待切的分类（读一次就清空）。"""
        value = self._pending_settings_section
        self._pending_settings_section = ""
        return value

    @Slot(result=str)
    def systemAccentColor(self) -> str:
        """当前 Windows 用户的系统强调色（``#RRGGBB``）；读不到时返回空串。"""
        return read_system_accent_color()

    @Slot(result=bool)
    def resetToDefaults(self) -> bool:
        """清空全部配置；先备份，再把热键 / 托盘 / 启动项等副作用收回默认。"""
        self._create_backup(manual=True, silent=True)
        config = _default_config()
        config["settings"]["updateChannel"] = app_mode.effective_mode(
            self._app_mode_values).channel
        if not self.save(config, changed="all"):
            self.showToast.emit("重置失败，原配置未改动", "error")
            return False
        self.notificationsChanged.emit()
        self.applyRuntimeSettings()
        self.showToast.emit("已重置全部配置", "success")
        return True

    @Slot(result=bool)
    def restartApplication(self) -> bool:
        """延迟 2 秒普通重启，给单实例锁留出释放时间。"""
        if not restart_application(["--manual-restart"]):
            self.showToast.emit("重启失败，可以看看日志", "error")
            return False
        QTimer.singleShot(0, QCoreApplication.quit)
        return True

    @Slot(result=bool)
    def restartAsAdmin(self) -> bool:
        if is_admin():
            return self.restartApplication()
        if not restart_elevated_delayed(["--manual-restart"]):
            self.showToast.emit("提权重启失败，可以看看日志", "error")
            return False
        QTimer.singleShot(0, QCoreApplication.quit)
        return True

    def _write_app_mode(self, updates: dict[str, Any]) -> bool:
        """写 appmodset.conf；安装目录不可写时退到数据目录的覆盖文件。

        返回是否至少有一处写成功。修改 ``_app_mode_values`` 是让本次进程里
        的 ``app_mode`` 立即反映新值，不用等重启。
        """
        ok = app_mode.update(self.app_mode_path.parent, updates)
        if not ok:
            override_dir = self.config_dir
            if override_dir.resolve() != self.app_mode_path.parent.resolve():
                ok = app_mode.update(override_dir, updates, partial=True)
        if ok:
            self._app_mode_values.update(updates)
        return ok

    @Slot(str, result=bool)
    def setUpdateChannel(self, channel: str) -> bool:
        channel = channel if channel in app_mode.CHANNEL_VALUES else "stable"
        settings = self._config["settings"]
        if settings.get("updateChannel") == channel:
            return True
        previous = settings.get("updateChannel", "stable")
        settings["updateChannel"] = channel
        # appmodset.conf 是通道的单一来源：界面改了要同步写回去，否则重启后
        # 又会被文件里的旧值覆盖。写不进去时把界面值退回去，不留「看起来
        # 成功、重启变回去」的假象。
        if not self._write_app_mode({"channel": channel}):
            settings["updateChannel"] = previous
            self.showToast.emit("更新通道没能保存，安装目录与数据目录都不可写", "error")
            return False
        return self.save(changed="settings")

    @Slot(str, result=bool)
    def setAutoUpdateMode(self, mode: str) -> bool:
        """自动更新四档：off / notify / download / install。"""
        mode = mode if mode in AUTO_UPDATE_MODES else "notify"
        settings = self._config["settings"]
        if settings.get("autoUpdateMode") == mode:
            return True
        settings["autoUpdateMode"] = mode
        # 保留键同步成派生值：main.py 仍按 autoCheckUpdates 决定启动时检查。
        settings["autoCheckUpdates"] = mode != "off"
        return self.save(changed="settings")

    @Slot(bool, result=bool)
    def setAutoCheckUpdates(self, enabled: bool) -> bool:
        """旧接口保留成薄包装：``updater.py`` / ``main.py`` 还在引用。"""
        return self.setAutoUpdateMode("notify" if bool(enabled) else "off")

    @Slot(str, result=bool)
    def setUpdateMirror(self, mirror: str) -> bool:
        mirror = mirror if mirror in ("github", "ghfast", "ghproxy") else "github"
        if self._config["settings"].get("updateMirror") == mirror:
            return True
        self._config["settings"]["updateMirror"] = mirror
        return self.save(changed="settings")

    @Slot(bool, result=bool)
    def setUpdateMirrorAuto(self, enabled: bool) -> bool:
        enabled = bool(enabled)
        if bool(self._config["settings"].get("updateMirrorAuto", True)) == enabled:
            return True
        self._config["settings"]["updateMirrorAuto"] = enabled
        return self.save(changed="settings")

    @Slot(result=bool)
    def importConfig(self) -> bool:
        path, _ = QFileDialog.getOpenFileName(
            None, "导入配置", str(self.config_dir), "YAML (*.yaml *.yml)")
        return bool(path) and self._read_from(Path(path))

    @Slot(result=bool)
    def exportConfig(self) -> bool:
        path, _ = QFileDialog.getSaveFileName(
            None, "导出配置", str(self.config_file), "YAML (*.yaml *.yml)")
        return bool(path) and self._write_to(Path(path))

    @Slot(result=str)
    def pickFile(self) -> str:
        """Native file picker used by the entry editor's "browse" button."""
        path, _ = QFileDialog.getOpenFileName(None, "选择文件或程序", str(Path.home()))
        return path or ""

    @Slot(result=str)
    def pickShortcut(self) -> str:
        """挑一个开始菜单快捷方式（.lnk）。"""
        start = str(Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows"
                    / "Start Menu" / "Programs")
        path, _ = QFileDialog.getOpenFileName(
            None, "选择快捷方式", start, "快捷方式 (*.lnk);;所有文件 (*)")
        return path or ""

    @Property("QVariantList", notify=startMenuAppsChanged)
    def startMenuApps(self) -> list[dict]:
        """最近一次扫描结果（界面绑定这个，不要在主线程里直接扫）。"""
        if self._start_menu_view is None:
            self._start_menu_view = [dict(item) for item in self._start_menu_apps]
        return self._start_menu_view

    @Property(bool, notify=startMenuLoadingChanged)
    def startMenuLoading(self) -> bool:
        return self._start_menu_loading

    @Slot()
    def refreshStartMenuApps(self) -> None:
        """后台重新扫描开始菜单，完成后经 ``startMenuAppsChanged`` 通知。"""
        if self._start_menu_loading:
            return
        if self._start_menu_scan_inflight:
            self.showToast.emit("开始菜单扫描仍在后台运行，请稍后重试", "warning")
            return
        # 先用内存 / 磁盘缓存秒开（不扫盘），再后台强制刷新。
        quick = start_menu.cached_start_menu_apps()
        if quick:
            self._attach_cached_thumbs(quick)
            self._start_menu_apps = quick
            self._start_menu_view = None
            self.startMenuAppsChanged.emit()
        self._start_menu_loading = True
        self.startMenuLoadingChanged.emit()
        self._start_menu_token += 1
        token = self._start_menu_token
        self.startMenuAppsChanged.emit()

        # 超时兜底：扫描卡住时也要把加载态放掉，否则对话框永远转圈。
        self._start_menu_timeout += 1
        timeout_token = self._start_menu_timeout
        self._start_menu_scan_inflight = True

        def expire() -> None:
            if (timeout_token != self._start_menu_timeout
                    or not self._start_menu_loading):
                return
            logger.warning("开始菜单扫描超时，先按空结果返回")
            self._start_menu_loading = False
            self.startMenuLoadingChanged.emit()
            self.startMenuAppsChanged.emit()

        QTimer.singleShot(20000, expire)

        def worker() -> None:
            try:
                apps = start_menu.list_start_menu_apps(force=True)
            except Exception:
                logger.exception("开始菜单扫描失败")
                apps = []
            # 跨线程 emit 会自动排队到接收者所在线程（GUI）。
            self._startMenuScanDone.emit(token, apps)

        thread = threading.Thread(target=worker, name="rin-start-menu", daemon=True)
        try:
            thread.start()
        except RuntimeError:
            self._start_menu_scan_inflight = False
            self._start_menu_loading = False
            logger.exception("无法启动开始菜单扫描线程")
            self.showToast.emit("系统资源不足，开始菜单扫描未能启动", "error")
            self.startMenuLoadingChanged.emit()

    def _apply_start_menu_apps(self, token: int, apps: list[dict[str, Any]]) -> None:
        if token != self._start_menu_token:
            return
        self._start_menu_scan_inflight = False
        # 已经在磁盘上的缩略图首帧就挂回去，对话框重开时不会先闪一列类型图标。
        self._attach_cached_thumbs(apps)
        self._start_menu_apps = apps
        self._start_menu_view = None
        self._start_menu_loading = False
        self.startMenuLoadingChanged.emit()
        self.startMenuAppsChanged.emit()
        # 剩下的缩略图不在打开对话框的瞬间跑：先备好队列，等界面关闭后由
        # startThumbnailQueue() 启动，避免一边浏览一边抽图标卡主线程。
        self._thumb_queue = [app for app in apps if self._needs_thumb(app)]









    @Slot("QVariantList", str, result="QVariantMap")
    def searchStartMenu(self, apps: list, pattern: str) -> dict[str, Any]:
        """开始菜单选择框的正则过滤（只匹配应用名称，Unicode 原生）。"""
        hits, message = start_menu.filter_apps(apps, pattern)
        return {"apps": hits, "message": message}

    @Slot(str, result="QVariantMap")
    def parseShortcut(self, path: str) -> dict:
        app = start_menu.parse_shortcut(path)
        return dict(app) if app else {}

    @Slot("QVariantMap", int, result=bool)
    def addAppSlot(self, app: dict, row: int) -> bool:
        """把开始菜单条目直接建成一格；扫描阶段拿到的图标会一并入库。"""
        kind = str(app.get("kind") or "lnk")
        name = str(app.get("name") or "").strip()
        target = str(app.get("target") or "").strip()
        if not target:
            return False
        if kind == "uwp":
            action = {"type": "uwp", "target": target, "arguments": "",
                      "working_dir": "", "run_as": "user", "keyboard_steps": []}
        elif kind == "wsl":
            action = {"type": "cmd", "target": target,
                      "arguments": str(app.get("arguments") or ""),
                      "working_dir": "", "run_as": "user", "keyboard_steps": []}
        else:
            action = {"type": "file", "target": target,
                      "arguments": str(app.get("arguments") or ""),
                      "working_dir": str(app.get("working_dir") or ""),
                      "run_as": "user", "keyboard_steps": []}
        icon = ""
        source_icon = str(app.get("icon") or "")
        if source_icon.startswith("file:"):
            # 扫描阶段已经定位到真实图片：UWP 的包清单图标、WSA 的 LocalState .ico。
            # 直接入库，不再从 target 里瞎猜。
            icon = self._icon_from_path(
                Path(source_icon[len("file:"):]), notify=False)
        elif kind in ("lnk", "wsa"):
            # 没有现成图片时退回快捷方式：WSA 的正确图标在 .lnk 的 IconLocation
            # 里，传 target 只会拿到 WsaClient.exe 的通用图标。
            icon = self._extract_icon_file(
                str(app.get("source") or target), notify=False)
        payload = {"kind": SLOT_ACTION, "label": name, "icon": icon, "action": action}
        return self.addLauncherSlot(int(row), payload)

    @Slot("QVariantMap")
    def executeAction(self, action: dict) -> None:
        name = action.get("name", "")
        if self.action_executor is None:
            self.showToast.emit("动作执行器未初始化", "error")
            return
        if not self._action_slots.acquire(blocking=False):
            self.showToast.emit("操作过于频繁，请稍后重试", "warning")
            return
        # 启动程序 / 打开网址也可能卡在 shell 解析或网络路径上；统一放后台线程，
        # 小窗点击后立刻回收事件；信号量限制并发，防止快速点击无限拉线程。
        if action.get("type") in ("keyboard", "keymouse"):
            self.showToast.emit(f"按键序列已开始: {name}", "info")
        thread = threading.Thread(
            target=self._execute_action_worker,
            args=(dict(action), name), name="rin-action", daemon=True,
        )
        try:
            thread.start()
        except RuntimeError:
            self._action_slots.release()
            logger.exception("无法启动动作执行线程")
            self.showToast.emit("系统资源不足，操作未能启动", "error")

    def _execute_action_worker(self, action: dict, name: str) -> None:
        try:
            ok = self.action_executor.execute(action) if self.action_executor else False
        except Exception:
            logger.exception("Background action failed")
            ok = False
        finally:
            self._action_slots.release()
        self.showToast.emit(
            f"已执行: {name}" if ok else f"执行失败: {name}",
            "success" if ok else "error")

    @Slot("QVariantMap", result=bool)
    def runLauncherSlot(self, slot: dict) -> bool:
        """执行小窗上的一个槽位。

        ``tool`` 类槽位牵扯窗口操作，由 QML 自己处理；这里只管能把活儿干完的
        ``action`` / ``path``。
        """
        kind = str(slot.get("kind") or "")
        if kind == SLOT_ACTION:
            inline = slot.get("action")
            if not isinstance(inline, dict) or not inline:
                self.showToast.emit("这一格还没有配置动作", "warning")
                return False
            if inline.get("type") != "keyboard" \
                    and not str(inline.get("target") or "").strip():
                self.showToast.emit("这一格还没有配置目标", "warning")
                return False
            payload = dict(inline)
            payload["name"] = str(slot.get("name") or "")
            self.executeAction(payload)
            return True
        if kind == SLOT_PATH:
            return self.openSlot(str(slot.get("path") or ""))
        return False

    @Slot("QVariantMap", result=bool)
    def runLauncherSlotAsAdmin(self, slot: dict) -> bool:
        """右键「以管理员身份运行」：只对 file / cmd 动作有意义。"""
        kind = str(slot.get("kind") or "")
        inline = slot.get("action")
        if kind != SLOT_ACTION or not isinstance(inline, dict) or not inline:
            self.showToast.emit("这一格没有可提权运行的动作", "warning")
            return False
        action_type = str(inline.get("type") or "")
        if action_type not in ("file", "cmd"):
            self.showToast.emit("只有程序或命令动作支持管理员运行", "warning")
            return False
        payload = dict(inline)
        payload["run_as"] = "admin"
        payload["name"] = str(slot.get("name") or "")
        self.executeAction(payload)
        return True

    @Slot(int, int)
    def requestEditSlot(self, row: int, index: int) -> None:
        """小窗右键「编辑」→ main.py 打开启动台编辑窗口并定位到这一格。"""
        self.editSlotRequested.emit(int(row), int(index))

    @Slot(result="QVariantList")
    def refreshRemovableDevices(self) -> list[dict]:
        """右键「刷新」：丢掉 U 盘缓存再读一次。"""
        self._removable_cache = None
        return self.getRemovableDevices()

    # ------------------------------------------------------------------
    # Shell integration
