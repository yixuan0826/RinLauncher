"""修复包（repair.zip）的落盘补全逻辑（1.2.12 自 updater.py 拆出）。

旧版更新器不会落 repair.zip；安装脚本落盘被打断时也会留下 repair-next.zip。
这两条路径都在启动时由本 mixin 兜底，候选包必须是「当前版本」的完整发布包。
"""

import json
import logging
import os
import shutil
import zipfile
from pathlib import Path

from rin_launcher import __version__ as APP_VERSION

logger = logging.getLogger(__name__)

MANIFEST_NAME = "install-manifest.json"
#: 安装目录里保留的唯一一份修复包，由安装脚本从 repair-next.zip 移入。
REPAIR_ARCHIVE = "repair.zip"
#: 安装前先把这次用的 zip 复制到这里（数据目录一定可写）。
REPAIR_NEXT = "repair-next.zip"


class UpdaterRepairMixin:
    """repair.zip 的候选校验、补生成与暂存；状态全部来自宿主 UpdateManager。"""

    def _is_valid_repair_candidate(self, archive: Path) -> bool:
        """候选 zip 必须是「当前版本」的完整发布包：含 exe 与同版本安装清单。"""
        try:
            with zipfile.ZipFile(archive) as bundle:
                names = bundle.namelist()
                if not any(name.endswith("RinLauncher.exe") for name in names):
                    return False
                manifest_name = next(
                    (name for name in names if name.endswith(MANIFEST_NAME)), "")
                if not manifest_name:
                    return False
                data = json.loads(bundle.read(manifest_name).decode("utf-8"))
                version = str(data.get("version") or "")
                return version == APP_VERSION
        except OSError, ValueError, KeyError, zipfile.BadZipFile:
            logger.debug("不是可用的修复包候选：%s", archive, exc_info=True)
            return False

    def _recover_repair_archive(self) -> None:
        """安装目录缺 repair.zip 时，从 updates/ 里这次用过的 zip 补生成。

        覆盖两种现场：1.2.11 之前的更新器不会落 repair.zip；安装脚本里落盘
        那一步被占用 / 杀软打断，残留的 repair-next.zip 被下次启动清掉。
        """
        target = self._repair_archive()
        if target.is_file():
            return
        updates = self._updates_dir()
        candidates: list[Path] = []
        staged = updates / REPAIR_NEXT
        pending = Path(str(self._pending.get("archive") or ""))
        if pending.name:
            candidates.append(pending)
        candidates.append(staged)
        try:
            downloads = sorted(
                (path for path in updates.glob("RinLauncher-*.zip") if path.is_file()),
                key=lambda path: path.stat().st_mtime, reverse=True)
        except OSError:
            downloads = []
        candidates.extend(downloads)
        for candidate in candidates:
            if not candidate.is_file() or not self._is_valid_repair_candidate(candidate):
                continue
            temp = target.with_name(target.name + ".tmp")
            try:
                shutil.copyfile(candidate, temp)
                os.replace(temp, target)
            except OSError:
                logger.warning("无法从 %s 补齐 repair.zip", candidate, exc_info=True)
                try:
                    temp.unlink(missing_ok=True)
                except OSError:
                    pass
                continue
            logger.info("已从 %s 补齐 repair.zip", candidate)
            if candidate == staged:
                try:
                    staged.unlink(missing_ok=True)
                except OSError:
                    logger.debug("无法删除已采用的 repair-next.zip", exc_info=True)
            return

    def _stage_repair_archive(self, archive: Path) -> Path:
        """把这次安装用的 zip 复制成 repair-next.zip（覆盖旧的一份）。

        数据目录一定可写；安装脚本在校验通过后把它 ``Move-Item`` 到安装目录
        的 ``repair.zip``，所以修复永远只需要这一份包。
        """
        staged = self._updates_dir() / REPAIR_NEXT
        staged.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(archive, staged)
        return staged
