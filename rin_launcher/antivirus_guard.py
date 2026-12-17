"""360 安全软件卡死防护：检测、监护与「完全退出再启动」。

现象：Rin Launcher 比 360 安全软件先启动时，360 启动后本进程会偶发卡死
（主线程停转、日志停写、进程仍在）。让主实例在 360 之后重新启动一次即可
恢复，且重启后的实例本会话不再卡死。

这里负责三件事：

* **检测**：只读枚举进程 exe 路径，按安装目录（国际版 ``\\360\\Total
  Security\\``、国内版 ``\\360\\360Safe\\``）判定；路径没命中的可疑进程
  （极速版等）读 exe 的 ``CompanyName`` / ``ProductName`` 兜底。不结束、
  不修改 360 的进程与设置。
* **监护进程**：由主实例在首帧后拉起 ``RinLauncher.exe --guard360=<pid>``
  （同一 exe 的隐藏模式，不建窗口）。每 3 秒轮询，发现 360 在目标进程启动
  之后出现时，写入一次性跳过标记，结束旧的 ``RinLauncher.exe``（先发
  ``quit``，10 秒不退就 ``TerminateProcess``），再拉起一个普通新实例。
* **一次性标记**：新实例读到跳过标记就清理掉并跳过本次防护，避免循环；
  更新安装完成后写 ``update-restart.flag``，新实例读到即识别为「更新后
  重启」并照常参与检测。

手动重启（软件内的重启按钮）会带 ``--manual-restart`` 参数，主实例据此
跳过整个防护流程。
"""

import ctypes
import os
import subprocess
import sys
import tempfile
import time
from functools import lru_cache
from pathlib import Path

from rin_launcher import runtime

#: 通用页 / 配置文件里的开关名。
SETTING_KEY = "antivirusRestart"
#: 监护进程的轮询间隔（秒）。
POLL_INTERVAL = 3.0
#: 触发后等旧进程自行退出的时间（秒）；超过就结束它。
QUIT_TIMEOUT = 10.0
#: 主实例首帧后调用 ``--quit`` 的隐藏参数（手动重启不参与防护）。
MANUAL_RESTART_FLAG = "--manual-restart"
#: 触发重启前写入、新实例读到就跳过防护的一次性标记。
SKIP_MARKER_NAME = "guard360-skip.flag"
#: 更新安装完成后写入、新实例读到即识别「更新后重启」的一次性标记。
UPDATE_MARKER_NAME = "update-restart.flag"

#: 已知的 360 安全软件安装目录特征（归一化成小写、反斜杠后匹配）。
#: 国际版进程（QHSafeTray / QHActiveDefense / QHWatchdog / safesvr 等）都在
#: ``...\\360\\Total Security\\`` 下；国内版与极速版在 ``...\\360\\360Safe\\`` 下。
_KNOWN_360_DIR_MARKERS = (
    "\\360\\total security\\",
    "\\360\\360safe\\",
)

#: 版本信息兜底：产品名必须命中「360 安全卫士 / Total Security」一类，
#: 避免把 360 安全浏览器、360 压缩等无关进程也算进来。
_PRODUCT_MARKERS = ("安全卫士", "total security", "360 safe")
_COMPANY_MARKERS = ("360", "奇虎", "qihoo", "qihu")

_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_PROCESS_TERMINATE = 0x0001
_TH32CS_SNAPPROCESS = 0x00000002

if sys.platform == "win32":
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    _INVALID_HANDLE = ctypes.c_void_p(-1).value
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _kernel32.Process32FirstW.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    _kernel32.Process32FirstW.restype = wintypes.BOOL
    _kernel32.Process32NextW.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    _kernel32.Process32NextW.restype = wintypes.BOOL
    _kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD)]
    _kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    _kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _kernel32.TerminateProcess.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL
else:  # pragma: no cover - 项目只面向 Windows
    _kernel32 = None
    _INVALID_HANDLE = 0

#: 保留 QCoreApplication 的引用：发 ``quit`` 消息时不能让它被 GC 掉。
_qcore_app = None


# ----------------------------------------------------------------------
# 路径与版本信息判定（纯逻辑，可单测）
# ----------------------------------------------------------------------
def normalize_path(path: str) -> str:
    """归一化 exe 路径：去引号、规范分隔符、Windows 下转小写。"""
    text = str(path or "").strip().strip('"')
    if not text:
        return ""
    return os.path.normcase(os.path.normpath(text))


def is_known_360_path(path: str) -> bool:
    """路径是否落在已知的 360 安全软件安装目录里。"""
    normalized = normalize_path(path)
    if not normalized:
        return False
    return any(marker in normalized for marker in _KNOWN_360_DIR_MARKERS)


def looks_like_360(name: str, path: str) -> bool:
    """进程名 / 路径是否值得进一步读版本信息确认（极速版等兜底用）。"""
    lowered = str(name or "").lower()
    if "360" in lowered or "qh" in lowered:
        return True
    return "\\360\\" in normalize_path(path)


def matches_360_version_info(company: str, product: str) -> bool:
    """根据 exe 版本信息判断是否是 360 安全软件。"""
    company_text = str(company or "").lower()
    product_text = str(product or "").lower()
    if not any(marker in product_text for marker in _PRODUCT_MARKERS):
        return False
    if not company_text.strip():
        return True
    return any(marker in company_text for marker in _COMPANY_MARKERS)


@lru_cache(maxsize=64)
def _version_strings_cached(normalized_path: str) -> tuple[str, str]:
    if sys.platform != "win32" or not normalized_path:
        return "", ""
    try:
        from win32api import GetFileVersionInfo
    except ImportError:
        return "", ""
    try:
        translations = GetFileVersionInfo(normalized_path, r"\VarFileInfo\Translation")
    except Exception:
        return "", ""
    try:
        lang, codepage = translations[0]
    except IndexError, TypeError, ValueError:
        return "", ""

    def read(key: str) -> str:
        try:
            value = GetFileVersionInfo(
                normalized_path,
                f"\\StringFileInfo\\{int(lang):04x}{int(codepage):04x}\\{key}")
        except Exception:
            return ""
        return str(value or "")

    return read("CompanyName"), read("ProductName")


def version_strings(path: str) -> tuple[str, str]:
    """``(CompanyName, ProductName)``；读不到时返回空串。"""
    return _version_strings_cached(normalize_path(path))


def is_360_process(name: str, path: str, version_reader=None) -> bool:
    """一个进程是否属于 360 安全软件（国际版 / 国内版 / 极速版）。"""
    if is_known_360_path(path):
        return True
    if not path or not looks_like_360(name, path):
        return False
    reader = version_reader or version_strings
    try:
        company, product = reader(path)
    except Exception:
        return False
    return matches_360_version_info(str(company or ""), str(product or ""))


# ----------------------------------------------------------------------
# 进程枚举与结束（Windows API）
# ----------------------------------------------------------------------
def process_image(pid: int) -> str:
    """进程的 exe 路径；读不到（权限 / 已退出）时返回空串。"""
    if sys.platform != "win32" or _kernel32 is None or pid <= 0:
        return ""
    handle = _kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(32768)
        buffer = ctypes.create_unicode_buffer(size.value)
        if _kernel32.QueryFullProcessImageNameW(
                handle, 0, buffer, ctypes.byref(size)):
            return buffer.value
        return ""
    finally:
        _kernel32.CloseHandle(handle)


def process_alive(pid: int) -> bool:
    """目标 PID 是否还是同一份程序。"""
    if pid <= 0:
        return False
    if sys.platform != "win32":
        return False
    return bool(process_image(pid))


def enumerate_processes() -> list[tuple[int, str, str]]:
    """枚举 ``(pid, 进程名, exe 路径)``；读不到路径的条目路径为空串。"""
    if sys.platform != "win32" or _kernel32 is None:
        return []
    snapshot = _kernel32.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
    if not snapshot or snapshot == _INVALID_HANDLE:
        return []
    entries: list[tuple[int, str, str]] = []
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        more = _kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            pid = int(entry.th32ProcessID)
            entries.append((pid, entry.szExeFile, process_image(pid)))
            more = _kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        _kernel32.CloseHandle(snapshot)
    return entries


def find_360_processes() -> list[dict[str, object]]:
    """当前运行的 360 安全软件进程列表（pid / name / path）。"""
    found: list[dict[str, object]] = []
    for pid, name, path in enumerate_processes():
        if is_360_process(name, path):
            found.append({"pid": pid, "name": name, "path": path})
    return found


def is_360_running() -> bool:
    """是否有 360 安全软件（国际版 / 国内版 / 极速版）在运行。"""
    for _pid, name, path in enumerate_processes():
        if is_360_process(name, path):
            return True
    return False


def is_own_image(pid: int) -> bool:
    """PID 的进程映像是否就是本程序（避免 PID 复用后误杀别的进程）。"""
    image = process_image(pid)
    if not image:
        return False
    current = runtime.process_image() or runtime.launch_target()
    return normalize_path(image) == normalize_path(str(current))


def terminate_process(pid: int) -> bool:
    """结束指定 PID 的进程（调用方先用 :func:`is_own_image` 校验）。"""
    if sys.platform != "win32" or _kernel32 is None or pid <= 0:
        return False
    handle = _kernel32.OpenProcess(
        _PROCESS_TERMINATE | _PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return False
    try:
        return bool(_kernel32.TerminateProcess(handle, 0))
    finally:
        _kernel32.CloseHandle(handle)


# ----------------------------------------------------------------------
# 一次性标记与命令
# ----------------------------------------------------------------------
def skip_marker_path(config_dir: Path | str) -> Path:
    return Path(config_dir) / SKIP_MARKER_NAME


def update_marker_path(config_dir: Path | str) -> Path:
    return Path(config_dir) / UPDATE_MARKER_NAME


def _write_marker(path: Path) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
        return True
    except OSError:
        return False


def _consume_marker(path: Path) -> bool:
    try:
        if path.is_file():
            path.unlink(missing_ok=True)
            return True
    except OSError:
        return False
    return False


def write_skip_marker(config_dir: Path | str) -> bool:
    """触发重启前写：新实例读到就跳过本次防护并清除（防循环）。"""
    return _write_marker(skip_marker_path(config_dir))


def consume_skip_marker(config_dir: Path | str) -> bool:
    return _consume_marker(skip_marker_path(config_dir))


def consume_update_restart_marker(config_dir: Path | str) -> bool:
    """更新安装完成后写下的「更新后重启」标记；读到即清除并返回 True。"""
    return _consume_marker(update_marker_path(config_dir))


def guard_command(target_pid: int) -> tuple[list[str], str]:
    """拉起监护进程的命令与工作目录（隐藏的 ``--guard360=<pid>`` 模式）。"""
    if runtime.is_frozen():
        return (
            [str(runtime.launch_target()), f"--guard360={int(target_pid)}"],
            str(runtime.app_dir()),
        )
    return (
        [sys.executable, "-m", "rin_launcher.main", f"--guard360={int(target_pid)}"],
        str(runtime.bundle_root()),
    )


def launch_command() -> tuple[list[str], str]:
    """完全退出后重新拉起普通实例的命令与工作目录。"""
    if runtime.is_frozen():
        return [str(runtime.launch_target())], str(runtime.app_dir())
    return [sys.executable, "-m", "rin_launcher.main"], str(runtime.bundle_root())


# ----------------------------------------------------------------------
# 监护进程（--guard360=<pid>）
# ----------------------------------------------------------------------
def guard_log_path(target_pid: int) -> Path:
    """监护进程的事件日志（放在 %TEMP%，不进应用日志）。"""
    return Path(tempfile.gettempdir()) / f"rinlauncher-guard360-{int(target_pid)}.log"


def _append_guard_log(target_pid: int, message: str) -> None:
    try:
        path = guard_log_path(target_pid)
        stamp = time.strftime("%H:%M:%S")
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"{stamp} {message}\n")
    except OSError:
        pass


def notify_quit() -> bool:
    """向运行中的主实例发 ``quit`` 单实例消息。"""
    global _qcore_app
    try:
        from PySide6.QtCore import QCoreApplication

        if QCoreApplication.instance() is None:
            _qcore_app = QCoreApplication([])
        from rin_launcher.single_instance import notify_running_instance

        return bool(notify_running_instance("quit"))
    except Exception:
        return False


def launch_new_instance(launcher=None) -> bool:
    """拉起一个不带参数的新实例（普通启动，会照常参与 360 检测）。"""
    if launcher is not None:
        return bool(launcher())
    command, cwd = launch_command()
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen(command, cwd=cwd, creationflags=flags)
        return True
    except OSError:
        return False


def quit_target(target_pid: int, timeout: float = QUIT_TIMEOUT, *,
                notifier=None, note=None) -> bool:
    """先请旧进程退出（最多 *timeout* 秒），不退就结束自己的进程映像。"""
    log = note or (lambda _message: None)
    notify = notifier or notify_quit
    try:
        notify()
    except Exception:
        log("quit notification failed")
    deadline = time.monotonic() + max(0.0, float(timeout))
    while time.monotonic() < deadline:
        if not process_alive(target_pid):
            log("target exited gracefully")
            return True
        time.sleep(0.2)
    if not is_own_image(target_pid):
        log("target image mismatch; not terminating")
        return not process_alive(target_pid)
    if not terminate_process(target_pid):
        log("terminate_process failed")
        return not process_alive(target_pid)
    log("target terminated")
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        if not process_alive(target_pid):
            return True
        time.sleep(0.1)
    return not process_alive(target_pid)


def run_guard(target_pid: int, config_dir: Path | str | None, *,
              poll: float = POLL_INTERVAL, quit_timeout: float = QUIT_TIMEOUT,
              detector=None, notifier=None, launcher=None,
              sleeper=None) -> int:
    """监护进程主循环：360 在目标进程之后出现 → 完全退出 → 重新启动。"""
    target_pid = int(target_pid)
    sleep = sleeper or time.sleep
    detect = detector or is_360_running

    def note(message: str) -> None:
        _append_guard_log(target_pid, message)

    note(f"guard start target={target_pid}")
    if not process_alive(target_pid):
        note("target already gone")
        return 0
    try:
        previous = bool(detect())
    except Exception:
        previous = False
    note(f"baseline 360_running={previous}")
    appeared = False
    while True:
        sleep(poll)
        if not process_alive(target_pid):
            note("target gone")
            return 0
        try:
            current = bool(detect())
        except Exception:
            current = previous
        if current and not previous:
            appeared = True
        previous = current
        if appeared:
            break

    note("360 appeared: restarting target")
    if config_dir is not None:
        if write_skip_marker(config_dir):
            note("skip marker written")
        else:
            note("skip marker not written")
    if not quit_target(target_pid, quit_timeout, notifier=notifier, note=note):
        note("target still running after terminate; abort")
        return 1
    if not launch_new_instance(launcher):
        note("failed to launch new instance")
        return 1
    note("restart complete")
    return 0
