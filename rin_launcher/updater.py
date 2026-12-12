"""GitHub Releases 更新检查、下载与安装。

1.1.9 起不再是「自动挑一个最新版下载」，而是把 **Release 列表**整张交给界面：
用户在下拉里选一个版本（可新可旧，回滚就是这么做的）→ 下载 → 手动点安装。

安装仍是：写一个隐藏的 PowerShell 脚本，等主进程退出后把解压好的文件覆盖
到安装目录并重新启动。区别是：

* 脚本用 ``powershell.write_script`` 落盘（绕开冻结包里的 ``utf-8-sig`` 编码
  缺失）；
* 脚本自己写结果文件（OK / FAIL + 原因），下次启动时读回来显示在更新页；
* 复制带重试，失败也会把旧版本拉起来，不会把用户晾在那儿；
* 只有确认辅助进程真的起来了，主进程才退出。

**没有 old.zip 回滚了**：回滚 = 在列表里选一个旧版本重装。
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import threading
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from PySide6.QtCore import Property, QCoreApplication, QObject, QTimer, Signal, Slot
from PySide6.QtWidgets import QFileDialog

from rin_launcher import __version__ as APP_VERSION
from rin_launcher import atomic, cleanup, ecoqos, powershell, runtime
from rin_launcher.app_mode import CHANNEL_VALUES
from rin_launcher.config_manager import ConfigManager
from rin_launcher.config_schema import AUTO_UPDATE_MODES
from rin_launcher.updater_release import (
    API_ROOT,
    ASSET_NAME,
    MIRROR_LABELS,
    MIRRORS,
    RELEASE_LIST_LIMIT,
    SPEED_URLS,
    STATE_CHECKING,
    STATE_DOWNLOADING,
    STATE_ERROR,
    STATE_IDLE,
    STATE_INSTALLING,
    STATE_READY,
    STATE_UP_TO_DATE,
    USER_AGENT,
    clean_release_notes,
    parse_release_notes,
    parse_releases,
    release_label,
    version_tuple,
)

logger = logging.getLogger(__name__)

MANIFEST_NAME = "install-manifest.json"
UPDATE_MARKER = "update-in-progress.json"
#: 「下载后下次启动安装」模式的待安装记录，落在数据目录的 updates/ 下。
PENDING_INSTALL = "pending-install.json"
#: 安装目录里保留的唯一一份修复包，由安装脚本从 repair-next.zip 移入。
REPAIR_ARCHIVE = "repair.zip"
#: 安装前先把这次用的 zip 复制到这里（数据目录一定可写）。
REPAIR_NEXT = "repair-next.zip"
#: 离线包安装的确认短语：用户必须手动逐字输入，一个字符都不能改。
RISK_PHRASE = "我确认执行并自担风险"


def matches_risk_phrase(text: str) -> bool:
    """离线包安装确认：去掉首尾空白后精确相等，不做包含匹配。"""
    return str(text or "").strip() == RISK_PHRASE


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pick_channel_release(items: list[dict[str, Any]],
                          channel: str) -> dict[str, Any] | None:
    """按更新通道语义挑「自动提醒」的候选 Release。

    ``items`` 由 ``parse_releases`` 按版本号从新到旧排好：

    * ``stable`` —— 只取 ``prerelease == false`` 的 release；
    * ``prerelease`` —— 只取 ``prerelease == true`` 的 release（不含正式版）；
    * ``all`` —— 不按 prerelease 过滤，按发布时间取最新。

    没有匹配时返回 ``None``；未知通道按 ``stable`` 处理。
    """
    if channel == "all":
        dated = [item for item in items
                 if str(item.get("published") or "").strip()]
        if dated:
            return max(dated, key=lambda item: str(item.get("published") or ""))
        return items[0] if items else None
    want_prerelease = channel == "prerelease"
    return next(
        (item for item in items
         if bool(item.get("prerelease")) == want_prerelease),
        None,
    )


# Release 列表的解析与 Markdown 渲染在 updater_release.py；这里只留状态机。





class UpdateManager(QObject):
    changed = Signal()
    notify = Signal(str, str)

    _stateReady = Signal(str, str)
    _releasesReady = Signal(list)
    _downloadStart = Signal(str, str, str)
    _progressReady = Signal(float)
    _downloadFinished = Signal(bool, str, bool, str)
    _speedReady = Signal(list)
    # 安装完整性校验：进度与结果都从后台线程回主线程。
    _verifyProgress = Signal(int, int)
    _verifyReady = Signal(str, str)

    def __init__(self, config_manager: ConfigManager, parent: QObject | None = None):
        super().__init__(parent)
        self._config = config_manager
        self._state = STATE_IDLE
        self._message = "尚未检查更新"
        self._latest_version = ""
        self._releases: list[dict[str, Any]] = []
        self._selected = -1
        self._downloaded_version = ""
        self._release_blocks: list[dict[str, Any]] = []
        self._release_url = ""
        # 回滚列表与「更新版本」选择分开：顶部只负责更新，底部只管旧版本。
        self._rollback_index = -1
        self._rollback_blocks: list[dict[str, Any]] = []
        self._rollback_url = ""
        self._progress = 0.0
        self._silent = False
        self._digest_verified = False
        self._last_error = ""
        self._startup_note = ""
        self._stopped = False
        self._pending_proc: Any = None
        self._thread: threading.Thread | None = None
        self._mirror_speeds: list[dict[str, Any]] = []
        self._speed_testing = False
        self._installation_status = ""
        self._checking = False
        self._check_done = 0
        self._check_total = 0
        self._pending_repair_proc: Any = None
        # 下载后待安装记录：只在本进程内缓存，落盘在 updates/pending-install.json。
        self._pending: dict[str, Any] = {}
        # 最近一次下载记录的 GitHub digest（写 pending 时一起存）。
        self._download_digest = ""

        self._stateReady.connect(self._apply_state)
        self._releasesReady.connect(self._apply_releases)
        self._downloadStart.connect(self._apply_download_start)
        self._progressReady.connect(self._apply_progress)
        self._downloadFinished.connect(self._apply_download)
        self._speedReady.connect(self._apply_speed_results)
        self._verifyProgress.connect(self._apply_verify_progress)
        self._verifyReady.connect(self._apply_verify)

        # pending 必须先读：启动清理会把 updates 里的旧 zip 删掉，得先护住待安装包。
        self._pending = self._load_pending()
        self._cleanup_legacy()
        self._recover_interrupted_update()
        self._read_last_result()
        self._schedule_startup_install()

    # ------------------------------------------------------------------
    # QML 属性
    # ------------------------------------------------------------------
    @Property(str, notify=changed)
    def state(self) -> str:
        return self._state

    @Property(str, notify=changed)
    def message(self) -> str:
        return self._message

    @Property(str, constant=True)
    def currentVersion(self) -> str:
        return APP_VERSION

    @Property(str, constant=True)
    def riskPhrase(self) -> str:
        """离线包安装的确认短语（QML 弹窗用它校验输入）。"""
        return RISK_PHRASE

    @Property(str, notify=changed)
    def latestVersion(self) -> str:
        """可更新到的最新版本号；列表里没有比当前新的版本时为空串。

        空串让 QML 顶部显示「—」而不是一个更旧的版本号 —— 后者会被读成降级提示。
        """
        return self._latest_version

    @Property(str, notify=changed)
    def downloadedVersion(self) -> str:
        return self._downloaded_version

    @Property(str, notify=changed)
    def lastError(self) -> str:
        """最近一次失败的原因（下载 / 安装 / 上次更新遗留）。"""
        return self._last_error

    @Property("QVariantList", notify=changed)
    def releases(self) -> list[dict[str, Any]]:
        """Release 列表（不含正文，正文只在选中时解析）。"""
        return [{key: value for key, value in item.items() if key != "notes"}
                for item in self._releases]

    @Property("QStringList", notify=changed)
    def releaseLabels(self) -> list[str]:
        return [release_label(item) for item in self._releases]

    @Property(int, notify=changed)
    def selectedIndex(self) -> int:
        return self._selected

    @Property("QVariantMap", notify=changed)
    def selectedRelease(self) -> dict[str, Any]:
        item = self._current_release()
        if item is None:
            return {}
        return {key: value for key, value in item.items() if key != "notes"}

    @Property("QVariantList", notify=changed)
    def releaseNoteBlocks(self) -> list[dict[str, Any]]:
        return self._release_blocks

    @Property(str, notify=changed)
    def releaseUrl(self) -> str:
        return self._release_url

    @Property("QVariantList", notify=changed)
    def rollbackReleases(self) -> list[dict[str, Any]]:
        """严格低于当前版本的 Release；顶部更新与这里互不影响。"""
        current = version_tuple(APP_VERSION)
        return [
            {key: value for key, value in item.items() if key != "notes"}
            for item in self._releases
            if version_tuple(str(item.get("version") or "")) < current
        ]

    @Property("QStringList", notify=changed)
    def rollbackLabels(self) -> list[str]:
        current = version_tuple(APP_VERSION)
        return [
            release_label(item) for item in self._releases
            if version_tuple(str(item.get("version") or "")) < current
        ]

    @Property(int, notify=changed)
    def rollbackIndex(self) -> int:
        return self._rollback_index

    @Property("QVariantMap", notify=changed)
    def rollbackRelease(self) -> dict[str, Any]:
        item = self._rollback_release()
        if item is None:
            return {}
        return {key: value for key, value in item.items() if key != "notes"}

    @Property("QVariantList", notify=changed)
    def rollbackNoteBlocks(self) -> list[dict[str, Any]]:
        return self._rollback_blocks

    @Property(str, notify=changed)
    def rollbackNotes(self) -> str:
        item = self._rollback_release()
        return clean_release_notes(str((item or {}).get("notes") or ""))

    @Property(str, notify=changed)
    def rollbackUrl(self) -> str:
        return self._rollback_url

    @Property(bool, notify=changed)
    def canDownloadRollback(self) -> bool:
        item = self._rollback_release()
        return bool(item and item.get("downloadUrl")) and not self.busy

    @Property(float, notify=changed)
    def progress(self) -> float:
        return self._progress

    @Property(bool, notify=changed)
    def busy(self) -> bool:
        return self._state in (STATE_CHECKING, STATE_DOWNLOADING, STATE_INSTALLING)

    @Property(str, notify=changed)
    def installationStatus(self) -> str:
        """最近一次「检查安装完整性」的结论。"""
        return self._installation_status

    @Property(bool, notify=changed)
    def checking(self) -> bool:
        """安装完整性校验是否正在跑（界面据此禁用按钮、显示进度）。"""
        return self._checking

    @Property(float, notify=changed)
    def checkProgress(self) -> float:
        """完整性校验进度 0~1；未在校验时为 0。"""
        if not self._checking or self._check_total <= 0:
            return 0.0
        return min(1.0, self._check_done / self._check_total)

    @Property(bool, notify=changed)
    def canRepair(self) -> bool:
        """安装目录里有 repair.zip 时才允许一键修复（backup-* 已下线）。"""
        return self._repair_archive().is_file()

    @Property(bool, notify=changed)
    def canInstall(self) -> bool:
        """已下载好、且当前是打包运行，才允许点「安装」。"""
        return (self._state == STATE_READY
                and bool(runtime.is_frozen())
                and bool(self._downloaded_version)
                and self._archive_path(self._downloaded_version).is_file())

    @Property(bool, notify=changed)
    def digestVerified(self) -> bool:
        """下载包是否通过 GitHub API 提供的 sha256 校验（未提供值时为 False）。"""
        return self._digest_verified

    @Property(bool, notify=changed)
    def canDownload(self) -> bool:
        """顶部只下载「比当前新」的版本；旧版本走底部回滚区。"""
        item = self._current_release()
        return (
            bool(item and item.get("downloadUrl"))
            and version_tuple(str(item.get("version") or "")) > version_tuple(APP_VERSION)
            and not self.busy
        )

    @Property(str, notify=changed)
    def channel(self) -> str:
        channel = str(self._config.config["settings"].get("updateChannel", "stable"))
        return channel if channel in CHANNEL_VALUES else "stable"

    @Property(str, notify=changed)
    def autoUpdateMode(self) -> str:
        """自动更新四档：off / notify / download / install。"""
        mode = str(self._config.config["settings"].get("autoUpdateMode", "notify"))
        return mode if mode in AUTO_UPDATE_MODES else "notify"

    @Property(bool, notify=changed)
    def autoCheck(self) -> bool:
        """``main.py`` 仍用它判断启动时要不要检查；四档里只有 off 不检查。"""
        return self.autoUpdateMode != "off"

    @Property(str, notify=changed)
    def pendingInstallVersion(self) -> str:
        """已下载、等下次启动安装的版本号；没有待安装时是空串。"""
        version = str(self._pending.get("version") or "")
        if not version:
            return ""
        return version if Path(str(self._pending.get("archive") or "")).is_file() else ""

    @Property(str, notify=changed)
    def mirror(self) -> str:
        value = str(self._config.config["settings"].get("updateMirror", "github"))
        return value if value in MIRROR_LABELS else "github"

    @Property(bool, notify=changed)
    def mirrorAuto(self) -> bool:
        return bool(self._config.config["settings"].get("updateMirrorAuto", True))

    @Property("QVariantList", notify=changed)
    def mirrorSpeeds(self) -> list[dict[str, Any]]:
        return self._mirror_speeds

    @Property(bool, notify=changed)
    def speedTesting(self) -> bool:
        return self._speed_testing

    @Slot(str)
    def setChannel(self, channel: str) -> None:
        self._config.setUpdateChannel(channel)
        self._reset()
        self.changed.emit()

    @Slot(str)
    def setAutoUpdateMode(self, mode: str) -> None:
        self._config.setAutoUpdateMode(mode)
        self.changed.emit()

    @Slot(bool)
    def setAutoCheck(self, enabled: bool) -> None:
        """旧接口保留成薄包装：enabled → notify / off。"""
        self._config.setAutoCheckUpdates(enabled)
        self.changed.emit()

    @Slot(str)
    def setMirror(self, mirror: str) -> None:
        self._config.setUpdateMirror(mirror)
        self.changed.emit()

    @Slot(bool)
    def setMirrorAuto(self, enabled: bool) -> None:
        self._config.setUpdateMirrorAuto(enabled)
        self.changed.emit()

    def _mirror_url(self, url: str) -> str:
        base = MIRRORS.get(self.mirror)
        return f"{base.rstrip('/')}/{url}" if base else url

    @Slot()
    def testMirrors(self) -> None:
        """并行测速三个下载源；自动模式会切到最快且可用的那个。"""
        if self._speed_testing:
            return
        self._speed_testing = True
        self.changed.emit()
        threading.Thread(target=self._speed_worker, name="rin-mirror-speed",
                         daemon=True).start()

    @staticmethod
    def _measure(url: str) -> int:
        ecoqos.enable_current_thread()
        started = time.monotonic()
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=6) as response:
            response.read(4096)
        return int((time.monotonic() - started) * 1000)

    def _speed_worker(self) -> None:
        ecoqos.enable_current_thread()
        results: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = {
                pool.submit(self._measure, url): name
                for name, url in SPEED_URLS.items()
            }
            for future, name in futures.items():
                try:
                    ms = future.result()
                    results.append({"name": name, "label": MIRROR_LABELS[name],
                                    "ms": ms, "ok": True})
                except Exception:
                    results.append({"name": name, "label": MIRROR_LABELS[name],
                                    "ms": -1, "ok": False})
        order = {name: index for index, name in enumerate(MIRROR_LABELS)}
        results.sort(key=lambda item: order.get(item["name"], 99))
        self._speedReady.emit(results)

    def _apply_speed_results(self, results: list[dict[str, Any]]) -> None:
        self._mirror_speeds = results
        self._speed_testing = False
        best = min((item for item in results if item.get("ok")),
                   key=lambda item: item["ms"], default=None)
        if best is not None and self.mirrorAuto:
            self._config.setUpdateMirror(best["name"])
        self.changed.emit()

    # ------------------------------------------------------------------
    # 检查
    # ------------------------------------------------------------------
    @Slot()
    def checkForUpdates(self) -> None:
        self.check(silent=False)

    @Slot()
    def checkSilently(self) -> None:
        self.check(silent=True)

    def check(self, *, silent: bool = False) -> None:
        if self.busy:
            return
        if silent and not self.autoCheck:
            return
        self._silent = silent
        self._state = STATE_CHECKING
        self._message = "正在检查更新…"
        self.changed.emit()
        self._thread = threading.Thread(
            target=self._check_worker, name="rin-update-check", daemon=True)
        self._thread.start()

    def _api_request(self, url: str, timeout: float = 8.0) -> Any:
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/vnd.github+json",
            },
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def _api_get(self, path: str) -> Any:
        """先直连；镜像模式下再试一次镜像前缀（是否支持 API 取决于镜像）。"""
        sources = [path]
        if self.mirror != "github":
            sources.append(self._mirror_url(path))
        last_error: Exception | None = None
        for index, url in enumerate(sources):
            try:
                return self._api_request(url, 8.0 if index == 0 else 15.0)
            except Exception as exc:
                last_error = exc
        if last_error is not None:
            raise last_error
        return None

    def _check_worker(self) -> None:
        # 更新检查是纯后台工作：允许 Windows 用低功耗调度，省一点电。
        ecoqos.enable_current_thread()
        try:
            payload = self._api_get(f"{API_ROOT}?per_page={RELEASE_LIST_LIMIT + 10}")
            items = parse_releases(payload)
            if not items:
                self._safe_emit(self._stateReady, STATE_ERROR,
                                "没有拿到任何 Release，请检查网络或仓库地址")
                return
            self._safe_emit(self._releasesReady, items)
        except urllib.error.HTTPError as exc:
            self._safe_emit(self._stateReady, STATE_ERROR,
                            f"检查更新失败：HTTP {exc.code}")
        except Exception as exc:
            logger.exception("Update check failed")
            self._safe_emit(self._stateReady, STATE_ERROR, f"检查更新失败：{exc}")

    # ------------------------------------------------------------------
    # 版本列表
    # ------------------------------------------------------------------
    def _apply_releases(self, items: list) -> None:
        self._releases = [dict(item) for item in items if isinstance(item, dict)]
        if not self._releases:
            self._state = STATE_ERROR
            self._message = "没有拿到任何 Release"
            self._last_error = self._message
            self.changed.emit()
            return

        current = version_tuple(APP_VERSION)
        upgrade_index = next(
            (index for index, item in enumerate(self._releases)
             if version_tuple(str(item.get("version") or "")) > current),
            -1,
        )
        # 顶部「最新版本」只在确实存在可更新版本时有值。直接取列表第一条会在
        # 「已是最新版本」旁边摆一个更旧的版本号，看起来像在提示降级。
        self._latest_version = (
            str(self._releases[upgrade_index].get("version") or "")
            if upgrade_index >= 0 else "")
        # 默认选中「比当前新的最新一个」；没有更新的就选最新那个（选旧版就是回滚）。
        self._select(upgrade_index if upgrade_index >= 0 else 0, announce=False)
        self._select_rollback(0 if self._rollback_items() else -1)

        # 自动检查只提醒、不下载；通道决定提醒哪个版本。
        candidate = pick_channel_release(self._releases, self.channel)
        newer = (candidate is not None and version_tuple(
            str(candidate.get("version") or "")) > version_tuple(APP_VERSION))
        if newer:
            self._state = STATE_IDLE
            self._message = f"发现新版本 v{candidate['version']}，选择版本后点「下载」"
            self.notify.emit(
                f"发现新版本 v{candidate['version']}，可在设置 → 更新里下载", "info")
        else:
            self._state = STATE_UP_TO_DATE
            self._message = f"已是最新版本 v{APP_VERSION}"
        self.changed.emit()

    def _select(self, index: int, *, announce: bool = True) -> None:
        if not 0 <= index < len(self._releases):
            return
        self._selected = index
        item = self._releases[index]
        self._release_blocks = parse_release_notes(str(item.get("notes") or ""))
        self._release_url = str(item.get("url") or "")
        if announce and self._state not in (
                STATE_CHECKING, STATE_DOWNLOADING, STATE_INSTALLING):
            self._state = STATE_IDLE
            self._message = f"已选择 v{item.get('version')}，点「下载」开始"
        self.changed.emit()

    def _current_release(self) -> dict[str, Any] | None:
        if 0 <= self._selected < len(self._releases):
            return self._releases[self._selected]
        return None

    def _rollback_items(self) -> list[dict[str, Any]]:
        current = version_tuple(APP_VERSION)
        return [
            item for item in self._releases
            if version_tuple(str(item.get("version") or "")) < current
        ]

    def _rollback_release(self) -> dict[str, Any] | None:
        items = self._rollback_items()
        if 0 <= self._rollback_index < len(items):
            return items[self._rollback_index]
        return None

    def _select_rollback(self, index: int) -> None:
        items = self._rollback_items()
        if not 0 <= index < len(items):
            self._rollback_index = -1
            self._rollback_blocks = []
            self._rollback_url = ""
            self.changed.emit()
            return
        item = items[index]
        self._rollback_index = index
        self._rollback_blocks = parse_release_notes(str(item.get("notes") or ""))
        self._rollback_url = str(item.get("url") or "")
        self.changed.emit()

    @Slot(int)
    def selectRelease(self, index: int) -> None:
        self._select(int(index))

    @Slot(int)
    def selectRollback(self, index: int) -> None:
        self._select_rollback(int(index))

    def _download_item(self, item: dict[str, Any] | None) -> None:
        if self.busy:
            return
        if item is None:
            self.notify.emit("版本列表还没加载，先点「检查更新」", "warning")
            return
        version = str(item.get("version") or "")
        url = str(item.get("downloadUrl") or "")
        if not url:
            self.notify.emit(f"v{version} 没有 {ASSET_NAME} 更新包，请到 Release 页面手动下载",
                             "warning")
            return
        if version == APP_VERSION:
            self.notify.emit("这就是当前版本，不用重新下载", "info")
            return
        self._downloadStart.emit(self._mirror_url(url), version, str(item.get("digest") or ""))

    @Slot()
    def downloadSelected(self) -> None:
        """下载顶部选中的更新版本；下载完停在「已下载」，等用户点安装。"""
        item = self._current_release()
        if (item is not None
                and version_tuple(str(item.get("version") or ""))
                <= version_tuple(APP_VERSION)):
            self.notify.emit("旧版本请在页面底部的回滚区选择", "info")
            return
        self._download_item(item)

    @Slot()
    def downloadRollback(self) -> None:
        """下载底部选中的旧版本；与顶部更新互不改变选择。"""
        self._download_item(self._rollback_release())

    # ------------------------------------------------------------------
    # 下载
    # ------------------------------------------------------------------
    def _apply_download_start(self, download_url: str, version: str, digest: str) -> None:
        self._download_digest = str(digest or "")
        self._progress = 0.0
        self._last_error = ""
        self._state = STATE_DOWNLOADING
        self._message = f"正在下载 v{version}…"
        self.changed.emit()
        threading.Thread(
            target=self._download_worker, args=(download_url, version, digest),
            name="rin-update-download", daemon=True).start()

    def _apply_state(self, state: str, message: str) -> None:
        self._state = state
        self._message = message
        self.changed.emit()
        if state == STATE_ERROR and not self._silent:
            self.notify.emit(message, "error")

    def _apply_progress(self, progress: float) -> None:
        self._progress = max(0.0, min(1.0, progress))
        self.changed.emit()

    def _download_worker(self, url: str, version: str, digest: str) -> None:
        ecoqos.enable_current_thread()
        try:
            target_dir = self._updates_dir()
            target_dir.mkdir(parents=True, exist_ok=True)
            target = self._archive_path(version)
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            digest_hash = hashlib.sha256()
            with urllib.request.urlopen(request, timeout=60) as response, \
                    open(target, "wb") as handle:
                total = int(response.headers.get("Content-Length") or 0)
                read = 0
                while True:
                    if self._stopped:
                        raise RuntimeError("应用正在退出，下载已中止")
                    chunk = response.read(256 * 1024)
                    if not chunk:
                        break
                    handle.write(chunk)
                    digest_hash.update(chunk)
                    read += len(chunk)
                    if total > 0:
                        self._safe_emit(self._progressReady, read / total)
            verified = False
            if digest.startswith("sha256:"):
                expected = digest.split(":", 1)[1].strip().lower()
                if expected:
                    if digest_hash.hexdigest().lower() != expected:
                        target.unlink(missing_ok=True)
                        self._safe_emit(self._downloadFinished, False,
                                        "更新包校验失败，请重试", False, version)
                        return
                    verified = True
            self._safe_emit(self._downloadFinished, True, str(target), verified, version)
        except Exception as exc:
            logger.exception("Update download failed")
            self._safe_emit(self._downloadFinished, False,
                            f"下载更新失败：{exc}", False, version)

    def _apply_download(self, ok: bool, detail: str, verified: bool,
                        version: str) -> None:
        self._digest_verified = bool(ok and verified)
        if ok:
            self._downloaded_version = version
            self._state = STATE_READY
            suffix = "已校验" if verified else "未提供校验值"
            mode = self.autoUpdateMode
            if mode == "download":
                archive = self._archive_path(version)
                saved = self._save_pending(version, archive, self._download_digest)
            else:
                saved = False
            if mode == "download":
                self._message = (
                    f"v{version} 已下载（{suffix}），下次启动时安装"
                    if saved else
                    f"v{version} 已下载（{suffix}），但待安装记录没写成功，请点「安装」")
            elif mode == "install":
                self._message = f"v{version} 已下载（{suffix}），正在安装…"
            else:
                self._message = f"v{version} 已下载（{suffix}），点「安装」退出并替换"
            self._progress = 1.0
            self.changed.emit()
            hints = {"download": "下次启动时自动安装",
                     "install": "正在安装"}.get(mode, "可在更新页安装")
            self.notify.emit(f"v{version} 已下载，{hints}", "success")
            if mode == "install":
                self.installUpdate()
        else:
            self._state = STATE_ERROR
            self._last_error = detail
            self._message = detail
            self.changed.emit()
            self.notify.emit(detail, "error")

    # ------------------------------------------------------------------
    # 安装
    # ------------------------------------------------------------------
    @Slot()
    def installUpdate(self) -> None:
        if not runtime.is_frozen():
            self.notify.emit("源码模式不支持自动安装更新", "warning")
            return
        if self._state != STATE_READY or not self._downloaded_version:
            return
        archive = self._archive_path(self._downloaded_version)
        if not archive.is_file():
            self._fail("更新包不存在，请重新下载")
            return
        self._install_archive(archive)

    @Slot(result=str)
    def chooseUpdateArchive(self) -> str:
        """选一个本地 zip 并返回路径；取消时返回空串。

        安装动作拆成两步：先选文件，界面拿到路径后弹风险确认，确认通过才
        ``installUpdateFile``。这样确认短语是在「已经选完文件」之后输入的。
        """
        folder = self._updates_dir()
        folder.mkdir(parents=True, exist_ok=True)
        path, _ = QFileDialog.getOpenFileName(
            None, "选择更新包", str(folder), "更新包 (*.zip);;所有文件 (*)")
        return path or ""

    @Slot(str, result=bool)
    def installUpdateFile(self, path: str) -> bool:
        """安装已通过风险确认的本地 zip。"""
        if not runtime.is_frozen():
            self.notify.emit("源码模式不支持安装更新", "warning")
            return False
        archive = Path(str(path or ""))
        if not archive.is_file() or archive.stat().st_size == 0:
            self._fail("更新包不存在或为空")
            return False
        self._install_archive(archive)
        return True

    @Slot()
    def installFromFile(self) -> None:
        """高级用法：手动选一个 RinLauncher.zip（不推荐，仅作备份手段）。"""
        if not runtime.is_frozen():
            self.notify.emit("源码模式不支持安装更新", "warning")
            return
        folder = self._updates_dir()
        folder.mkdir(parents=True, exist_ok=True)
        path, _ = QFileDialog.getOpenFileName(
            None, "选择更新包", str(folder), "更新包 (*.zip);;所有文件 (*)")
        if path:
            self._install_archive(Path(path))
    # ------------------------------------------------------------------
    # 待安装（download 模式：下载后下次启动安装）
    # ------------------------------------------------------------------
    @Slot(result=bool)
    def installPending(self) -> bool:
        """安装上次下载后留待启动时处理的更新包。"""
        version = str(self._pending.get("version") or "")
        archive = Path(str(self._pending.get("archive") or ""))
        if not version or not archive.is_file():
            if self._pending:
                self._clear_pending()
                self.notify.emit("待安装的更新包已不存在，请重新下载", "warning")
            return False
        if not runtime.is_frozen():
            self.notify.emit("源码模式不支持自动安装更新", "warning")
            return False
        self._downloaded_version = version
        self._state = STATE_READY
        self._digest_verified = bool(self._pending.get("digest"))
        self._install_archive(archive)
        return True

    def _schedule_startup_install(self) -> None:
        """download / install 模式：启动后自动接手待安装的更新。

        只留一份更新包，「下次启动时安装」才不会因为重启而丢；真正的退出与
        覆盖仍走 ``_install_archive`` 的同一条路径（会先确认辅助进程活着）。
        """
        if not self._pending or not runtime.is_frozen():
            return
        if self.autoUpdateMode not in ("download", "install"):
            return
        if not Path(str(self._pending.get("archive") or "")).is_file():
            self._clear_pending()
            return
        self._startup_note = (
            f"更新器：v{self._pending.get('version')} 已下载，15 秒后自动安装")
        logger.info("Pending update %s will be installed on startup",
                    self._pending.get("version"))
        QTimer.singleShot(15000, self.installPending)

    def _install_archive(self, archive: Path) -> None:
        """校验并安装一个 zip；在线下载与「从文件安装」共用这一条路径。"""
        try:
            if not archive.is_file() or archive.stat().st_size == 0:
                self._fail("更新包不存在或为空")
                return
            staging = self._updates_dir() / f"staging-{int(time.time())}"
            with zipfile.ZipFile(archive) as bundle:
                # 防 Zip Slip：所有条目必须落在 staging 目录内。
                root = staging.resolve()
                for member in bundle.infolist():
                    destination = (staging / member.filename).resolve()
                    if root != destination and root not in destination.parents:
                        raise RuntimeError("更新包里包含非法路径")
                bundle.extractall(staging)
            exe = next(staging.rglob("RinLauncher.exe"), None)
            if exe is None:
                self._fail("更新包里没有 RinLauncher.exe")
                return
            payload = exe.parent
            ok, detail = self._verify_payload(payload)
            if not ok:
                self._fail(f"更新包完整性校验失败：{detail}")
                return
            # 先留一份修复包：数据目录一定可写，安装脚本校验通过后再落到
            # 安装目录的 repair.zip。复制失败就不动系统文件。
            try:
                repair_next = self._stage_repair_archive(archive)
            except OSError as exc:
                self._fail(f"无法准备修复包 repair.zip：{exc}")
                return
            target = runtime.app_dir()
            script = self._updates_dir() / "apply-update.ps1"
            result = self._result_file()
            marker = self._updates_dir() / UPDATE_MARKER
            try:
                result.unlink(missing_ok=True)
            except OSError:
                logger.debug("无法删除旧的安装结果文件", exc_info=True)
            marker.write_text(json.dumps({
                "stage": "pending",
                "version": self._downloaded_version,
                "started": time.strftime("%Y-%m-%d %H:%M:%S"),
                "target": str(target),
            }, ensure_ascii=False), encoding="utf-8")

            powershell.write_script(script, self._install_script())
            proc = powershell.spawn_hidden(script, [
                "-TargetPid", str(os.getpid()),
                "-Payload", str(payload),
                "-Target", str(target),
                "-Exe", exe.name,
                "-LogFile", str(result),
                "-Marker", str(marker),
                "-RepairNext", str(repair_next),
            ], cwd=target)
            logger.info(
                "Update helper started: pid=%s payload=%s target=%s",
                proc.pid, payload, target)
            self._pending_proc = proc
            self._state = STATE_INSTALLING
            self._message = "正在退出并安装更新…"
            self.changed.emit()
            # 700ms 后再确认辅助进程还活着：脚本立刻退出说明它根本没跑起来
            # （解析失败 / 被策略拦下），这时候绝不能把主程序关掉。
            QTimer.singleShot(700, self._confirm_install_started)
        except Exception as exc:
            logger.exception("Installing update failed")
            self._fail(f"安装更新失败：{exc}")

    @staticmethod
    def _verify_payload(payload: Path) -> tuple[bool, str]:
        """按 ``install-manifest.json`` 校验解压后的更新包。

        没有清单时仍然允许安装（旧版本 / 手动 zip），但会记一条警告；
        有清单时任何缺失或哈希不符都直接拒绝，避免把半套文件盖进去。
        """
        manifest = payload / MANIFEST_NAME
        if not manifest.is_file():
            logger.warning("更新包没有 %s，跳过文件级校验", MANIFEST_NAME)
            return True, ""
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
            files = data.get("files") if isinstance(data, dict) else None
            if not isinstance(files, dict) or not files:
                return False, "安装清单为空"
            for relative, expected in files.items():
                target = (payload / str(relative)).resolve()
                if payload.resolve() not in target.parents and target != payload.resolve():
                    return False, f"清单包含非法路径：{relative}"
                if not target.is_file():
                    return False, f"缺少文件：{relative}"
                if _sha256_file(target).lower() != str(expected).lower():
                    return False, f"哈希不符：{relative}"
        except (OSError, ValueError, TypeError) as exc:
            return False, f"安装清单读取失败：{exc}"
        return True, ""

    def _stage_repair_archive(self, archive: Path) -> Path:
        """把这次安装用的 zip 复制成 repair-next.zip（覆盖旧的一份）。

        数据目录一定可写；安装脚本在校验通过后把它 ``Move-Item`` 到安装目录
        的 ``repair.zip``，所以修复永远只需要这一份包。
        """
        staged = self._updates_dir() / REPAIR_NEXT
        staged.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(archive, staged)
        return staged

    @Slot()
    def checkInstallation(self) -> None:
        """检查当前安装目录是否与 ``install-manifest.json`` 一致。

        逐个文件算 sha256 是重活（整个安装目录几百 MB），必须在后台线程跑：
        以前这里是同步的，点一下按钮界面就卡死。
        """
        if self._checking:
            return
        self._checking = True
        self._check_done = 0
        self._check_total = 0
        self._installation_status = "正在校验安装文件…"
        self.changed.emit()
        threading.Thread(
            target=self._verify_worker, name="rin-verify-install", daemon=True).start()

    def _verify_scan(self, on_progress=None) -> tuple[str, str]:
        """同步扫描安装目录，返回 ``(状态文案, 错误文案)``。

        抽成纯函数是为了能脱离线程和事件循环直接测；进度经 ``on_progress``
        回调上报（worker 里就是发信号）。
        """
        root = self._app_root()
        manifest = root / MANIFEST_NAME
        if not manifest.is_file():
            return "没有安装清单（源码运行或旧版本安装）", ""
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError) as exc:
            return f"安装清单读取失败：{exc}", ""
        files = data.get("files") if isinstance(data, dict) else {}
        names = [str(name) for name in files]
        total = len(names)
        if on_progress is not None:
            on_progress(0, total)
        missing: list[str] = []
        bad: list[str] = []
        try:
            for index, name in enumerate(names, start=1):
                path = root / name
                if not path.is_file():
                    missing.append(name)
                elif _sha256_file(path).lower() != str(files[name]).lower():
                    bad.append(name)
                # 每 16 个文件报一次进度，别让信号把主线程淹了。
                if on_progress is not None and (index % 16 == 0 or index == total):
                    on_progress(index, total)
        except OSError as exc:
            return f"安装清单读取失败：{exc}", ""
        if missing or bad:
            detail = "；".join(
                [f"缺少 {len(missing)} 个文件"] * bool(missing)
                + [f"{len(bad)} 个文件损坏"] * bool(bad))
            status = f"安装不完整：{detail}"
            return status, status
        return f"安装完整（{total} 个文件）", ""

    def _verify_worker(self) -> None:
        ecoqos.enable_current_thread()
        status, error = self._verify_scan(
            lambda done, total: self._safe_emit(self._verifyProgress, done, total))
        self._safe_emit(self._verifyReady, status, error)

    def _apply_verify_progress(self, done: int, total: int) -> None:
        self._check_done = done
        self._check_total = total
        self.changed.emit()

    def _apply_verify(self, status: str, error: str) -> None:
        self._checking = False
        self._installation_status = status
        if error:
            self._last_error = error
        self.changed.emit()

    @Slot()
    def repairInstallation(self) -> None:
        """用安装目录里唯一一份 ``repair.zip`` 重装程序文件。

        ``repair.ps1`` 必须能在软件完全起不来时独立运行，所以它不等待 PID、
        也不重启程序；这里用一份一次性包装脚本补上这两步。
        """
        target = runtime.app_dir()
        if not self._repair_archive().is_file():
            self.notify.emit(
                "没有找到 repair.zip（上一次更新没有留下修复包），无法自动修复；"
                "请重新下载完整安装包，或运行安装目录下的 repair.ps1",
                "warning")
            return
        if not (target / "repair.ps1").is_file():
            self.notify.emit(
                "安装目录里没有 repair.ps1，无法自动修复；请重新下载完整安装包",
                "warning")
            return
        script = self._updates_dir() / "apply-repair.ps1"
        powershell.write_script(script, self._repair_wrapper_script())
        try:
            proc = powershell.spawn_hidden(script, [
                "-TargetPid", str(os.getpid()),
                "-Target", str(target),
                "-Exe", runtime.launch_target().name,
                "-LogFile", str(self._result_file()),
            ], cwd=target)
            logger.info("Repair helper started: pid=%s target=%s", proc.pid, target)
        except Exception as exc:
            logger.exception("Failed to start repair helper")
            self._fail(f"修复脚本没能启动：{exc}")
            return
        self._pending_repair_proc = proc
        self._state = STATE_INSTALLING
        self._message = "正在退出并用 repair.zip 重装程序文件…"
        self.changed.emit()
        QTimer.singleShot(700, self._confirm_repair_started)

    def _confirm_repair_started(self) -> None:
        proc = self._pending_repair_proc
        self._pending_repair_proc = None
        if proc is None:
            return
        if proc.poll() is None:
            QCoreApplication.quit()
            return
        detail = self._result_tail() or f"辅助进程退出码 {proc.returncode}"
        self._fail(f"修复脚本没能启动（{detail}）。程序未退出，可手动运行 repair.ps1。")

    def _repair_archive(self) -> Path:
        return self._app_root() / REPAIR_ARCHIVE

    def _marker_path(self) -> Path:
        return self._updates_dir() / UPDATE_MARKER

    def _recover_interrupted_update(self) -> None:
        """处理上次更新留下的 ``update-in-progress.json``。

        * ``stage == "copied"``：复制与校验都完成了，只是没来得及删标记；
        * 其它情况：复制中断（断电 / BSOD / 文件占用）。修复手段是安装目录
          里唯一一份 ``repair.zip``（没有就不再承诺能自动恢复）。
        """
        marker = self._marker_path()
        if not marker.is_file():
            return
        try:
            # PowerShell 5.1 的 Set-Content -Encoding UTF8 会写 BOM；手动去掉
            # （不用 utf-8-sig：冻结包里这个编码器不一定被收集）。
            text = marker.read_text(encoding="utf-8").lstrip("\ufeff")
            data = json.loads(text)
        except (OSError, ValueError):
            data = {}
        stage = str(data.get("stage") or "")
        if stage == "copied":
            self._startup_note = "更新器：上次更新已完成"
            try:
                marker.unlink(missing_ok=True)
            except OSError:
                logger.debug("无法删除更新完成标记", exc_info=True)
            return
        if self._repair_archive().is_file():
            self._startup_note = (
                "更新器：上次更新在复制阶段中断。可到「设置 → 更新」点「修复安装」"
                "用 repair.zip 重装程序文件，或运行安装目录下的 repair.ps1。")
        else:
            self._startup_note = (
                "更新器：上次更新在复制阶段中断，且安装目录里没有 repair.zip。"
                "请重新下载完整安装包，或运行安装目录下的 repair.ps1。")
        logger.warning("Interrupted update detected: %s", data)
        self._last_error = self._startup_note
        self._state = STATE_ERROR
        self._message = self._startup_note

    def _confirm_install_started(self) -> None:
        proc = self._pending_proc
        self._pending_proc = None
        if proc is None:
            return
        code = proc.poll()
        if code is None:
            logger.info("Update helper is alive; quitting for install")
            # 辅助进程确认活着才清待安装记录：安装脚本已接手这份 zip，重启后
            # 不会再把同一个版本装一遍（否则会循环）。
            self._clear_pending()
            QCoreApplication.quit()
            return
        detail = self._result_tail() or f"辅助进程退出码 {code}"
        logger.error("Update helper exited early: %s", detail)
        self._fail(f"更新脚本没能启动（{detail}）。程序未退出，可以打开下载目录手动替换。")

    def _fail(self, message: str) -> None:
        """统一的失败出口：留在程序里、把原因显示在更新页。"""
        self._state = STATE_ERROR
        self._last_error = message
        self._message = message
        self.changed.emit()
        self.notify.emit(message, "error")

    @staticmethod
    def _install_script() -> str:
        """等主进程退出 → 覆盖 → 校验 → 落 repair.zip → 重启。

        脚本内容必须保持 **ASCII**：它由 ``powershell.write_script`` 以带 BOM 的
        UTF-8 落盘，PowerShell 5.1 能正确解析；但日志与异常信息由系统语言环境
        决定，Python 侧读回来时按 UTF-8 容错解码。

        标记文件 ``update-in-progress.json`` 分阶段更新：

        * ``pending`` —— 刚拉起脚本，还没动文件；
        * ``copied`` —— 新文件已覆盖并通过清单校验；
        * 成功启动新版本后删除标记。

        ``backup-*`` 那套自动回滚已经下线：修复手段改成安装目录里唯一一份
        ``repair.zip``（本次安装用的包，脚本在校验通过后从数据目录移入）。
        启动时看到非 ``copied`` 的标记，就提示用户运行 ``repair.ps1``。
        """
        return "\n".join([
            "param(",
            "  [int]$TargetPid,",
            "  [string]$Payload,",
            "  [string]$Target,",
            "  [string]$Exe,",
            "  [string]$LogFile,",
            "  [string]$Marker = '',",
            "  [string]$RepairNext = ''",
            ")",
            "$ErrorActionPreference = 'Stop'",
            "function Write-Result([string]$Text) {",
            "  try {",
            "    Add-Content -LiteralPath $LogFile -Value $Text -Encoding UTF8",
            "  } catch {",
            "  }",
            "}",
            "function Write-Stage([string]$Stage) {",
            "  if (-not $Marker) { return }",
            "  try {",
            "    $payload = @{ stage = $Stage; version = '' } | ConvertTo-Json -Compress",
            "    Set-Content -LiteralPath $Marker -Value $payload -Encoding UTF8",
            "  } catch {",
            "  }",
            "}",
            "function Get-Sha256([string]$Path) {",
            "  $stream = [System.IO.File]::OpenRead($Path)",
            "  try {",
            "    $sha = [System.Security.Cryptography.SHA256]::Create()",
            "    try {",
            "      $bytes = $sha.ComputeHash($stream)",
            "      return ([System.BitConverter]::ToString($bytes) -replace '-', '').ToLower()",
            "    } finally {",
            "      $sha.Dispose()",
            "    }",
            "  } finally {",
            "    $stream.Dispose()",
            "  }",
            "}",
            "try {",
            "  Write-Result 'start'",
            "  try { Wait-Process -Id $TargetPid -Timeout 60 -ErrorAction SilentlyContinue } catch {",
            "  }",
            "  Start-Sleep -Milliseconds 1200",
            "  $payloadExe = Join-Path $Payload $Exe",
            "  if (-not (Test-Path -LiteralPath $payloadExe)) {",
            "    throw 'payload has no RinLauncher.exe'",
            "  }",
            "  $payloadData = Join-Path $Payload 'data'",
            "  if (Test-Path -LiteralPath $payloadData) {",
            "    Remove-Item -LiteralPath $payloadData -Recurse -Force -ErrorAction SilentlyContinue",
            "  }",
            "  $copied = $false",
            "  for ($i = 1; $i -le 10; $i++) {",
            "    try {",
            "      Copy-Item -Path (Join-Path $Payload '*') -Destination $Target -Recurse -Force -ErrorAction Stop",
            "      $copied = $true",
            "      break",
            "    } catch {",
            "      Write-Result ('copy-retry ' + $i + ': ' + $_.Exception.Message)",
            "      Start-Sleep -Milliseconds 800",
            "    }",
            "  }",
            "  if (-not $copied) { throw 'copy failed (files still locked)' }",
            "  $src = Get-Item -LiteralPath $payloadExe",
            "  $dst = Get-Item -LiteralPath (Join-Path $Target $Exe)",
            "  if ($src.Length -ne $dst.Length) {",
            "    throw ('exe size mismatch: ' + $src.Length + ' != ' + $dst.Length)",
            "  }",
            "  $manifest = Join-Path $Target 'install-manifest.json'",
            "  if (Test-Path -LiteralPath $manifest) {",
            "    $data = Get-Content -LiteralPath $manifest -Raw -Encoding UTF8 | ConvertFrom-Json",
            "    foreach ($entry in $data.files.PSObject.Properties) {",
            "      $file = Join-Path $Target $entry.Name",
            "      if (-not (Test-Path -LiteralPath $file)) { throw ('missing after copy: ' + $entry.Name) }",
            "      $hash = Get-Sha256 $file",
            "      if ($hash -ne $entry.Value.ToLower()) { throw ('hash mismatch: ' + $entry.Name) }",
            "    }",
            "  } else {",
            "    Write-Result 'manifest-missing'",
            "  }",
            "  if ($RepairNext -and (Test-Path -LiteralPath $RepairNext)) {",
            "    try {",
            "      Move-Item -LiteralPath $RepairNext -Destination (Join-Path $Target 'repair.zip') -Force -ErrorAction Stop",
            "      Write-Result 'repair'",
            "    } catch {",
            "      Write-Result ('repair-failed ' + $_.Exception.Message)",
            "    }",
            "  }",
            "  Write-Stage 'copied'",
            "  Write-Result 'copied'",
            "  Start-Process -FilePath (Join-Path $Target $Exe) -WorkingDirectory $Target",
            "  Write-Result 'started'",
            "  if ($Marker) { Remove-Item -LiteralPath $Marker -Force -ErrorAction SilentlyContinue }",
            "  Remove-Item -LiteralPath $Payload -Recurse -Force -ErrorAction SilentlyContinue",
            "  Write-Result 'OK'",
            "} catch {",
            "  Write-Result ('FAIL ' + $_.Exception.Message)",
            "  # Automatic rollback is gone: relaunch the old build and let the user",
            "  # run repair.ps1 (repair.zip is only placed after a verified copy).",
            "  if ($Marker) { Remove-Item -LiteralPath $Marker -Force -ErrorAction SilentlyContinue }",
            "  try {",
            "    Start-Process -FilePath (Join-Path $Target $Exe) -WorkingDirectory $Target",
            "  } catch {",
            "  }",
            "  exit 1",
            "}",
        ])

    @staticmethod
    def _repair_wrapper_script() -> str:
        """等主进程退出 → 调安装目录的 repair.ps1 -Restore → 重新启动。

        repair.ps1 自己必须能在软件完全起不来时独立运行，所以它不等待 PID、
        也不重启程序；这两件事由这份一次性包装脚本负责。脚本同样保持 ASCII。
        """
        return "\n".join([
            "param(",
            "  [int]$TargetPid,",
            "  [string]$Target,",
            "  [string]$Exe,",
            "  [string]$LogFile",
            ")",
            "$ErrorActionPreference = 'Stop'",
            "function Write-Result([string]$Text) {",
            "  try { Add-Content -LiteralPath $LogFile -Value $Text -Encoding UTF8 } catch { }",
            "}",
            "try {",
            "  Write-Result 'repair-start'",
            "  try { Wait-Process -Id $TargetPid -Timeout 60 -ErrorAction SilentlyContinue } catch {",
            "  }",
            "  Start-Sleep -Milliseconds 1200",
            "  $repair = Join-Path $Target 'repair.ps1'",
            "  if (-not (Test-Path -LiteralPath $repair)) { throw 'repair.ps1 not found' }",
            "  $shell = Join-Path $env:SystemRoot 'System32\\WindowsPowerShell\\v1.0\\powershell.exe'",
            "  $proc = Start-Process -FilePath $shell -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', $repair, '-Target', $Target, '-Restore', '-Force') -WindowStyle Hidden -Wait -PassThru",
            "  Write-Result ('repair-exit ' + $proc.ExitCode)",
            "  if ($proc.ExitCode -ne 0) { throw ('repair.ps1 exit ' + $proc.ExitCode) }",
            "  Start-Process -FilePath (Join-Path $Target $Exe) -WorkingDirectory $Target",
            "  Write-Result 'OK'",
            "} catch {",
            "  Write-Result ('FAIL ' + $_.Exception.Message)",
            "  exit 1",
            "}",
        ])

    # ------------------------------------------------------------------
    # 路径与清理
    # ------------------------------------------------------------------
    def _updates_dir(self) -> Path:
        return self._config.config_dir / "updates"

    def _archive_path(self, version: str) -> Path:
        safe = re.sub(r"[^0-9A-Za-z._-]", "_", str(version or "unknown"))
        return self._updates_dir() / f"RinLauncher-{safe}.zip"

    def _pending_file(self) -> Path:
        return self._updates_dir() / PENDING_INSTALL

    def _load_pending(self) -> dict[str, Any]:
        """读取待安装记录；坏文件 / 缺字段一律当作没有。"""
        try:
            # PowerShell 5.1 的 Set-Content 会带 BOM，手动剥掉（不用 utf-8-sig）。
            text = self._pending_file().read_text(encoding="utf-8").lstrip("\ufeff")
            data = json.loads(text)
        except (OSError, ValueError, TypeError):
            return {}
        if not isinstance(data, dict):
            return {}
        version = str(data.get("version") or "")
        archive = str(data.get("archive") or "")
        if not version or not archive:
            return {}
        return {
            "version": version,
            "archive": archive,
            "digest": str(data.get("digest") or ""),
            "savedAt": str(data.get("savedAt") or ""),
        }

    def _save_pending(self, version: str, archive: Path, digest: str) -> bool:
        """记下「已下载、等下次启动安装」的更新包。"""
        data = {
            "version": str(version),
            "archive": str(archive),
            "digest": str(digest or ""),
            "savedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        if not atomic.atomic_write_text(
                self._pending_file(),
                json.dumps(data, ensure_ascii=False)):
            logger.warning("无法写入待安装记录 %s", self._pending_file())
            return False
        self._pending = data
        return True

    def _clear_pending(self) -> None:
        self._pending = {}
        try:
            self._pending_file().unlink(missing_ok=True)
        except OSError:
            logger.debug("无法删除待安装记录", exc_info=True)
        self.changed.emit()

    def _result_file(self) -> Path:
        return self._config.log_dir / "update-apply.txt"

    def _result_tail(self, lines: int = 6) -> str:
        path = self._result_file()
        if not path.is_file():
            return ""
        try:
            text = powershell.read_text(path)
        except OSError:
            logger.debug("读取安装结果失败", exc_info=True)
            return ""
        rows = [row.strip() for row in text.splitlines() if row.strip()]
        return "\n".join(rows[-lines:])

    def _cleanup_legacy(self) -> None:
        """启动时清掉遗留产物（与设置 → 存储页共用 cleanup 模块的规则）。

        ``old.zip`` / ``backup-*`` / 旧修复脚本都已下线，留着只是白占几十 MB；
        唯一的例外是「下次启动时安装」的那份 zip。
        """
        try:
            items = cleanup.scan(self._app_root(), self._config.config_dir)["items"]
        except OSError:
            logger.debug("扫描可清理文件失败", exc_info=True)
            items = []
        pending_archive = str(self._pending.get("archive") or "")
        if pending_archive:
            items = [item for item in items
                     if str(item.get("path") or "") != pending_archive]
        removed = cleanup.run(items)["removed"]
        # 安装结果日志只留最近 5 份；更早的已经诊断不到，只会占空间。
        try:
            results = sorted(
                (path for path in self._config.log_dir.glob("update-apply-*.txt")
                 if path.is_file()),
                key=lambda path: path.stat().st_mtime, reverse=True)
            for stale in results[5:]:
                stale.unlink(missing_ok=True)
                removed.append(stale.name)
        except OSError:
            logger.debug("无法清理旧的更新结果日志", exc_info=True)
        if removed:
            logger.info("已清理旧的更新残留：%s", ", ".join(removed))

    @staticmethod
    def _app_root() -> Path:
        return runtime.app_dir()

    def _read_last_result(self) -> None:
        """读上一次安装脚本留下的结果：失败原因直接摆到更新页上。"""
        path = self._result_file()
        if not path.is_file():
            return
        try:
            text = powershell.read_text(path)
        except OSError:
            return
        rows = [row.strip() for row in text.splitlines() if row.strip()]
        failure = next((row for row in reversed(rows) if "FAIL" in row), "")
        if failure:
            reason = failure.partition("FAIL")[2].strip() or "安装脚本报告失败"
            self._last_error = f"上次更新失败：{reason}"
            self._message = self._last_error
            self._state = STATE_ERROR
            self._startup_note = f"更新器：{self._last_error}\n{chr(10).join(rows[-6:])}"
        elif rows:
            self._startup_note = f"更新器：上次安装结果 {rows[-1]}"
        # 见过一次就把文件改名归档，避免每次启动都重复提示。
        try:
            suffix = time.strftime("%Y%m%d-%H%M%S")
            path.rename(path.with_name(f"update-apply-{suffix}.txt"))
        except OSError:
            logger.debug("无法归档安装结果文件", exc_info=True)

    @Slot(result=str)
    def takeStartupNote(self) -> str:
        """启动时取走「上次更新」的结论（读一次就清空）。"""
        note = self._startup_note
        self._startup_note = ""
        return note

    @staticmethod
    def _safe_emit(signal: Any, *args: Any) -> None:
        """后台线程发信号：对象已销毁时 Qt 会抛 RuntimeError，这里吞掉。"""
        try:
            signal.emit(*args)
        except RuntimeError:
            logger.debug("Update signal dropped: receiver already deleted")

    @Slot()
    def openReleasePage(self) -> None:
        if self._release_url:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices

            QDesktopServices.openUrl(QUrl(self._release_url))

    @Slot()
    def openRollbackPage(self) -> None:
        if self._rollback_url:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices

            QDesktopServices.openUrl(QUrl(self._rollback_url))

    @Slot()
    def openDownloadFolder(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        folder = self._updates_dir()
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _reset(self) -> None:
        self._state = STATE_IDLE
        self._message = "尚未检查更新"
        self._latest_version = ""
        self._releases = []
        self._selected = -1
        self._downloaded_version = ""
        self._release_blocks = []
        self._release_url = ""
        self._rollback_index = -1
        self._rollback_blocks = []
        self._rollback_url = ""
        self._progress = 0.0
        self._digest_verified = False
        self._last_error = ""

    def stop(self) -> None:
        """标记退出：后台下载线程下一轮循环就会自己收手。"""
        self._stopped = True
