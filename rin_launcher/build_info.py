"""构建期写入的构建信息，以及关于页显示的 Windows 版本字符串。

``scripts/build_manifest.py`` 把 ``build`` 对象写进 ``install-manifest.json``，
运行时从安装目录原样读给 QML。源码模式没有 manifest，只能回退：能拿真值的
（``version`` 与 git 的 ``commit`` / ``branch``）给真值，拿不到的给 ``—``。

QML 侧按 key 直取 ``getRuntimeInfo().buildInfo``，字段名是契约，见
``BUILD_FIELDS``；改名或漏键会让关于页那一块整片空白。

「系统版本」不用 ``ProductName`` 拼接：部分机器（含本机）的注册表还写着
``Windows 10 Education``，而实际系统是 Windows 11 Insider。``Win32_OperatingSystem``
的 ``Caption`` 才是对的，注册表只在 Caption 取不到时兜底。
"""

from __future__ import annotations

import codecs
import functools
import json
import logging
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any

from rin_launcher import __version__ as APP_VERSION

logger = logging.getLogger(__name__)

MANIFEST_NAME = "install-manifest.json"

#: 关于页「构建信息」的字段与显示顺序；QML 按同名 key 取值。
BUILD_FIELDS = (
    "version",
    "fileVersion",
    "buildType",
    "branch",
    "commit",
    "commitAuthor",
    "buildTime",
    "runner",
    "buildOs",
    "python",
    "pyside6",
    "nuitka",
    "upx",
    "ciRunUrl",
)

#: ``buildType`` 的三种取值：CI 发布、用户本地打包、源码直接跑。
BUILD_TYPE_CI = "ci"
BUILD_TYPE_LOCAL = "local"
BUILD_TYPE_DEV = "dev"

#: 拿不到真值时的占位符（全角破折号，与界面其它占位一致）。
FALLBACK = "—"

_CURRENT_VERSION_KEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
_SELFHOST_KEY = r"SOFTWARE\Microsoft\WindowsSelfHost\Applicability"
_WIN11_BUILD = 22000
_BRANDS = ("Windows 11", "Windows 10")
_EDITION_NAMES = {
    "Education": "教育版",
    "Pro": "专业版",
    "Professional": "专业版",
    "Enterprise": "企业版",
    "Home": "家庭版",
    "Core": "家庭版",
}
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ----------------------------------------------------------------------
# install-manifest.json
# ----------------------------------------------------------------------
def read_manifest_build(app_dir: Path | None = None) -> dict[str, str]:
    """读 ``install-manifest.json`` 里的 ``build`` 对象；读不到返回空表。"""
    if app_dir is None:
        from rin_launcher import runtime

        app_dir = runtime.app_dir()
    path = Path(app_dir) / MANIFEST_NAME
    try:
        payload: Any = json.loads(_read_json_text(path))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        logger.warning("Cannot parse %s; build info falls back", path, exc_info=True)
        return {}
    build = payload.get("build") if isinstance(payload, dict) else None
    if not isinstance(build, dict):
        return {}
    return {str(key): str(value) for key, value in build.items() if value is not None}


def _read_json_text(path: Path) -> str:
    """读文本并剥掉 BOM。

    不用 ``encoding="utf-8-sig"``：冻结包里编码器按名字动态查找，那个名字
    没被静态收集时会抛 ``LookupError``（见 ``powershell.py`` 的说明）。
    """
    data = path.read_bytes()
    if data.startswith(codecs.BOM_UTF8):
        data = data[len(codecs.BOM_UTF8):]
    return data.decode("utf-8")


def build_info(app_dir: Path | None = None) -> dict[str, str]:
    """补全十三个字段的构建信息；manifest 缺什么就逐键回退。"""
    build = read_manifest_build(app_dir)
    info = {key: build.get(key, FALLBACK) for key in BUILD_FIELDS}
    info["version"] = build.get("version") or APP_VERSION
    # commit / branch 即使没有 manifest 也拿得到真值，别退回占位符。
    info["commit"] = build.get("commit") or git_short_commit() or FALLBACK
    info["branch"] = build.get("branch") or git_branch() or FALLBACK
    info["ciRunUrl"] = build.get("ciRunUrl", "")
    info["runner"] = build.get("runner") or BUILD_TYPE_LOCAL
    # buildType 优先用 manifest 显式写的合法值；没写才推导。1.2.9 及更早产出
    # 的旧 manifest 没有这个字段，也得正确显示成「本地构建」，不能整片回退。
    manifest_type = build.get("buildType")
    if manifest_type in (BUILD_TYPE_CI, BUILD_TYPE_LOCAL, BUILD_TYPE_DEV):
        info["buildType"] = manifest_type
    elif not build:
        info["buildType"] = BUILD_TYPE_DEV
    elif info["ciRunUrl"]:
        info["buildType"] = BUILD_TYPE_CI
    else:
        info["buildType"] = BUILD_TYPE_LOCAL
    # manifest 里的额外键原样带上；QML 不认识的键会被忽略。
    for key, value in build.items():
        info.setdefault(key, value)
    return info


def _git(*args: str) -> str:
    """跑一条 git 查询；不在仓库里、没装 git、超时都返回空串。"""
    root = Path(__file__).resolve().parent.parent
    try:
        completed = subprocess.run(
            ["git", *args],
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            creationflags=_CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        logger.debug("git %s failed", args, exc_info=True)
        return ""
    if completed.returncode != 0:
        return ""
    return completed.stdout.strip()


def git_short_commit() -> str:
    """当前提交的短 SHA；源码模式下这是 buildInfo 的 commit 真值来源。"""
    return _git("rev-parse", "--short", "HEAD")


def git_branch() -> str:
    """当前分支名；分离 HEAD 时 git 会返回 ``HEAD``，按原样透传。"""
    return _git("rev-parse", "--abbrev-ref", "HEAD")


# ----------------------------------------------------------------------
# 系统版本字符串
# ----------------------------------------------------------------------
def compose_os_version(
    caption: str = "",
    product: str = "",
    edition: str = "",
    build: str = "",
    ubr: str = "",
    insider: bool = False,
) -> str:
    """把系统名与 build 号拼成关于页显示的单行串。

    ``caption`` 是 ``Win32_OperatingSystem.Caption``（可能中英混排）；它缺失时
    才用注册表的 ``product`` / ``edition``。两者都空时退化成 ``Windows(Build x)``。
    """
    raw = str(caption or "").strip()
    if raw.startswith("Microsoft "):
        raw = raw[len("Microsoft "):]

    brand = ""
    tail = ""
    if raw:
        brand, tail = _split_brand(raw)
        if not brand:
            # 认不出的 caption（例如某些 Server 版的怪名字）原样用，只补 build。
            return raw + _build_suffix(build, ubr)

    if not brand:
        product = str(product or "").strip()
        brand, tail = _split_brand(product)
        if not brand:
            brand, tail = "Windows", ""

    # 注册表的 ProductName 会在 Win11 机器上仍写 Windows 10，按 build 号纠正。
    if brand == "Windows 10" and _build_number(build) >= _WIN11_BUILD:
        brand = "Windows 11"

    insider = bool(insider) or "Insider Preview" in tail
    tail = tail.replace("Insider Preview", "").strip()
    name = f"{brand} {_localized_edition(tail, edition)}".strip()
    if insider:
        name = f"{name} Insider Preview"
    return name + _build_suffix(build, ubr)


def windows_version_string() -> str:
    """关于页的「系统版本」：Caption 为主，注册表兜底。"""
    if sys.platform != "win32":
        return f"{platform.system()} {platform.release()}".strip()
    values = _registry_values()
    return compose_os_version(
        caption=_caption(),
        product=str(values.get("ProductName") or ""),
        edition=str(values.get("EditionID") or ""),
        build=str(values.get("CurrentBuildNumber") or ""),
        ubr=str(values.get("UBR") or ""),
        insider=_is_insider(),
    )


def _split_brand(text: str) -> tuple[str, str]:
    """把 ``Windows 11 Education`` 拆成 ``("Windows 11", "Education")``。"""
    for brand in _BRANDS:
        if text.startswith(brand):
            return brand, text[len(brand):].strip()
    return "", text


def _localized_edition(tail: str, edition: str) -> str:
    """英文版名映射成中文；caption 已经是中文时原样返回。"""
    key = tail or str(edition or "")
    if key in _EDITION_NAMES:
        return _EDITION_NAMES[key]
    return tail


def _build_number(build: str) -> int:
    try:
        return int(str(build).strip())
    except (TypeError, ValueError):
        return 0


def _build_suffix(build: str, ubr: str) -> str:
    build = str(build or "").strip()
    if not build:
        return ""
    ubr = str(ubr or "").strip()
    return f"(Build {build}.{ubr})" if ubr else f"(Build {build})"


@functools.lru_cache(maxsize=1)
def _caption() -> str:
    """``Win32_OperatingSystem.Caption``；注册表的 ProductName 在部分机器上是错的。

    PowerShell 默认按系统代码页输出，中文 Caption 会乱码，所以脚本里先把
    控制台输出编码钉成 UTF-8，再按 UTF-8 解码。查询结果进程内缓存 ——
    打开关于页不该每次都等一次 CIM 调用。
    """
    if sys.platform != "win32":
        return ""
    script = (
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
        "(Get-CimInstance Win32_OperatingSystem).Caption"
    )
    try:
        completed = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            timeout=15,
            creationflags=_CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        logger.debug("WMI caption query failed", exc_info=True)
        return ""
    if completed.returncode != 0:
        logger.debug("WMI caption query exited with %s", completed.returncode)
        return ""
    return (completed.stdout or b"").decode("utf-8", errors="replace").strip()


def _registry_values() -> dict[str, Any]:
    """注册表里的 ProductName / EditionID / CurrentBuildNumber / UBR。"""
    values: dict[str, Any] = {}
    if sys.platform != "win32":
        return values
    try:
        import winreg
    except ImportError:
        return values
    for name in ("ProductName", "EditionID", "CurrentBuildNumber", "UBR"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _CURRENT_VERSION_KEY) as key:
                value, _kind = winreg.QueryValueEx(key, name)
        except OSError:
            continue
        values[name] = value
    return values


def _is_insider() -> bool:
    """Windows Insider 判定：``IsBuildFlightingEnabled==1 && IsRetailOS==0``。"""
    if sys.platform != "win32":
        return False
    try:
        import winreg
    except ImportError:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _SELFHOST_KEY) as key:
            flighting, _kind = winreg.QueryValueEx(key, "IsBuildFlightingEnabled")
            retail, _kind = winreg.QueryValueEx(key, "IsRetailOS")
    except OSError:
        return False
    try:
        return int(flighting) == 1 and int(retail) == 0
    except (TypeError, ValueError):
        return False
