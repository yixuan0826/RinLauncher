"""按天切分的日志文件，以及把最近日志打包导出。

日志落在 ``<数据目录>/logs/log-<年月日>.txt``（例如 ``log-261026.txt``），
超过 ``KEEP_DAYS`` 天的文件在启动、跨天切文件时清掉。导出会把最近 N 天的
日志压成一个 zip 放在数据目录下，用户拖走一个文件就能发反馈。

1.2.11 起为了「让日志真的能拿来查问题」补了三件事：

* 每次启动写一条 banner —— 按天切分的文件里本来就混着好几次运行，
  以前完全看不出从哪一行开始是新的一次；
* ``mark_phase()`` 记录启动分段耗时，定位「启动慢 / 首次开窗白屏」时
  不必再自己掐表；
* 退出时写一行本次运行的 ERROR / WARNING 计数（``summary()``），
  反馈问题时一眼能看出「这次跑到底报没报错」。
"""

import collections
import logging
import sys
import time
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

LOG_DIR_NAME = "logs"
KEEP_DAYS = 30
FILE_GLOB = "log-*.txt"
LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"

#: 分段计时基准。取本模块导入的时刻 —— 它跟着 ``rin_launcher.main`` 一起
#: 进来，在 Qt / RinUI 已经加载完之后，所以数字不含那一段的导入开销。
_PHASE_START = time.perf_counter()
#: 本次运行各级别的条数，退出时由 :func:`summary` 汇总成一行。
_COUNTS: collections.Counter = collections.Counter()


class _LevelCounter(logging.Handler):
    """只统计各级别出现次数，不产生任何输出。"""

    def emit(self, record: logging.LogRecord) -> None:
        _COUNTS[record.levelname] += 1


def mark_phase(name: str) -> None:
    """记一条启动分段，带从本模块导入到现在的毫秒数。

    在能写日志之前调用是无害的（log 记录被丢弃，计数照算），所以调用方
    不必关心 ``setup()`` 到底跑没跑。
    """
    elapsed = (time.perf_counter() - _PHASE_START) * 1000.0
    logging.getLogger("rin_launcher.startup").info(
        "[启动] %s：+%.0f ms", name, elapsed)


def summary() -> str:
    """本次运行的告警计数，一行文字。"""
    parts = [
        f"{level} {_COUNTS[level]}"
        for level in ("CRITICAL", "ERROR", "WARNING")
        if _COUNTS.get(level)
    ]
    if not parts:
        return "本次运行没有 CRITICAL / ERROR / WARNING"
    return "本次运行日志统计：" + "，".join(parts)


def log_dir(config_dir: Path | str) -> Path:
    """数据目录下的 logs 文件夹。"""
    return Path(config_dir) / LOG_DIR_NAME


def file_for(directory: Path | str, day: date | None = None) -> Path:
    """某一天的日志文件路径（默认今天）。"""
    day = day or date.today()
    return Path(directory) / f"log-{day:%y%m%d}.txt"


def _parse_day(path: Path) -> date | None:
    """从 ``log-261026.txt`` 里读回日期；不是这个命名就返回 None。"""
    stem = path.stem
    if not stem.startswith("log-") or len(stem) != 10:
        return None
    try:
        return datetime.strptime(stem[4:], "%y%m%d").date()
    except ValueError:
        return None


def cleanup(directory: Path | str, keep_days: int = KEEP_DAYS) -> int:
    """删除超过保留期的日志文件，返回删除数量。"""
    directory = Path(directory)
    if not directory.is_dir():
        return 0
    cutoff = date.today() - timedelta(days=max(1, int(keep_days)))
    removed = 0
    for path in directory.glob(FILE_GLOB):
        day = _parse_day(path)
        if day is None or day >= cutoff:
            continue
        try:
            path.unlink()
            removed += 1
        except OSError:
            logging.getLogger(__name__).debug("无法删除旧日志 %s", path, exc_info=True)
    return removed


class DailyFileHandler(logging.Handler):
    """按日期写文件；日期一变就换到新文件，并顺手清理过期日志。"""

    def __init__(self, directory: Path | str, keep_days: int = KEEP_DAYS):
        super().__init__()
        self.directory = Path(directory)
        self.keep_days = keep_days
        self._stream = None
        self._day: date | None = None

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._ensure_stream()
            if self._stream is not None:
                self._stream.write(self.format(record) + "\n")
                self._stream.flush()
        except Exception:  # pragma: no cover - 日志失败不能带走程序
            self.handleError(record)

    def _ensure_stream(self) -> None:
        today = date.today()
        if self._stream is not None and self._day == today:
            return
        self._close_stream()
        self.directory.mkdir(parents=True, exist_ok=True)
        self._stream = open(file_for(self.directory, today), "a", encoding="utf-8")
        self._day = today
        cleanup(self.directory, self.keep_days)

    def _close_stream(self) -> None:
        if self._stream is not None:
            try:
                self._stream.close()
            finally:
                self._stream = None

    def close(self) -> None:
        self._close_stream()
        super().close()


_BOOTSTRAP_LIMIT = 500
_bootstrap_records: list[logging.LogRecord] = []


class _BootstrapHandler(logging.Handler):
    """setup() 之前的临时缓冲：ConfigManager 读配置阶段的警告不能丢。"""

    def emit(self, record: logging.LogRecord) -> None:
        if len(_bootstrap_records) < _BOOTSTRAP_LIMIT:
            _bootstrap_records.append(record)


_bootstrap_handler = _BootstrapHandler()


def install_bootstrap() -> None:
    """在导入 Qt / 读配置之前挂一个内存日志缓冲（可重复调用）。"""
    root = logging.getLogger()
    if _bootstrap_handler not in root.handlers:
        root.addHandler(_bootstrap_handler)
    if root.level == logging.NOTSET or root.level > logging.INFO:
        root.setLevel(logging.INFO)


def setup(config_dir: Path | str, level: str = "INFO", *, console: bool = True) -> Path:
    """初始化根 logger，返回今天的日志文件路径。"""
    directory = log_dir(config_dir)
    directory.mkdir(parents=True, exist_ok=True)
    file_handler = DailyFileHandler(directory)
    formatter = logging.Formatter(LOG_FORMAT)
    file_handler.setFormatter(formatter)
    # 先把 setup 之前缓冲的日志写进文件（顺序早于本次启动 banner）。
    for record in _bootstrap_records:
        try:
            file_handler.handle(record)
        except Exception:
            pass
    _bootstrap_records.clear()

    handlers: list[logging.Handler] = [file_handler, _LevelCounter()]
    if console and sys.stdout is not None:
        stream = logging.StreamHandler()
        stream.setFormatter(formatter)
        handlers.append(stream)

    logging.basicConfig(
        level=getattr(logging, str(level).upper(), logging.INFO),
        handlers=handlers,
        force=True,
    )
    # 按天追加的文件里混着好几次运行，没有 banner 根本分不清边界。
    logging.getLogger("rin_launcher.startup").info(
        "===== Rin Launcher 启动 @ %s =====",
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    mark_phase("logging-ready")
    return file_for(directory)


def collect(config_dir: Path | str, days: int = KEEP_DAYS) -> list[Path]:
    """最近 ``days`` 天内的日志文件（按名称排序）。"""
    directory = log_dir(config_dir)
    if not directory.is_dir():
        return []
    cutoff = date.today() - timedelta(days=max(1, int(days)))
    files: list[Path] = []
    for path in sorted(directory.glob(FILE_GLOB)):
        day = _parse_day(path)
        if day is None or day >= cutoff:
            files.append(path)
    return files


def export(config_dir: Path | str, days: int = KEEP_DAYS) -> Path | None:
    """把最近 ``days`` 天的日志压成 zip；没有日志时返回 None。"""
    files = collect(config_dir, days)
    if not files:
        return None
    target = Path(config_dir) / f"RinLauncher-logs-{datetime.now():%y%m%d-%H%M%S}.zip"
    try:
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in files:
                archive.write(path, arcname=path.name)
    except OSError:
        logging.getLogger(__name__).exception("导出日志失败: %s", target)
        return None
    # 导出包不再无限累积：只保留最近 3 份。
    directory = Path(config_dir)
    old = []
    for path in directory.glob("RinLauncher-logs-*.zip"):
        try:
            old.append((path.stat().st_mtime, path))
        except OSError:
            continue
    old.sort(key=lambda row: row[0], reverse=True)
    for _mtime, path in old[3:]:
        try:
            path.unlink()
        except OSError:
            logging.getLogger(__name__).debug("无法清理旧日志包 %s", path, exc_info=True)
    return target
