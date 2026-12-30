"""开始菜单应用扫描：传统 .lnk、UWP / WSA（AUMID）与 WSL 发行版。

只负责「列出能启动什么」并定位条目图标（UWP 读包清单、WSA 读快捷方式
``IconLocation``）；图标入库与动作落盘交给 ConfigManager。结果短缓存，避免每次
打开选择器都重新解析几百个快捷方式。
"""

import codecs
import json
import locale
import logging
import os
import re
import subprocess
import sys
import time
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_CACHE_TTL = 30.0
# 磁盘缓存跨进程 / 跨重启复用：全量扫描实测要 12 秒，不能每次打开对话框都重扫。
_DISK_CACHE_TTL = 86400.0
_cache: tuple[float, list[dict[str, Any]]] | None = None
_cache_path: Path | None = None


def set_cache_path(path: Path | str | None) -> None:
    """由 ConfigManager 在启动时指定磁盘缓存位置。"""
    global _cache_path
    _cache_path = Path(path) if path else None


def _load_disk_cache() -> list[dict[str, Any]] | None:
    if _cache_path is None or not _cache_path.is_file():
        return None
    try:
        data = json.loads(_cache_path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    if time.time() - float(data.get("stamp") or 0) > _DISK_CACHE_TTL:
        return None
    apps = data.get("apps")
    return apps if isinstance(apps, list) else None


def _save_disk_cache(apps: list[dict[str, Any]]) -> None:
    if _cache_path is None:
        return
    try:
        _cache_path.parent.mkdir(parents=True, exist_ok=True)
        _cache_path.write_text(
            json.dumps({"stamp": time.time(), "apps": apps}, ensure_ascii=False),
            encoding="utf-8")
    except OSError:
        logger.debug("开始菜单磁盘缓存写入失败", exc_info=True)

_START_MENU_DIRS = (
    Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
    Path(os.environ.get("PROGRAMDATA", "C:/ProgramData"))
    / "Microsoft" / "Windows" / "Start Menu" / "Programs",
)
_SKIP_WORDS = ("uninstall", "卸载", "unins")
# 快捷方式自己的 IconLocation 是图片时可以直接拿来预览（WSA 的安卓应用就是
# 这样：一个普通的 .lnk，图标放在 LocalState 里的 .ico）。
_IMAGE_ICON_SUFFIXES = (".ico", ".png", ".svg", ".jpg", ".jpeg", ".bmp")

# UWP 的图标不在快捷方式里：每个应用的 ``uap:VisualElements`` 写在包清单
# AppxManifest.xml 的 ``Square44x44Logo`` / ``Square150x150Logo`` 上，清单在
# 包的安装目录里。安装目录可以从 HKCU 的 AppModel 包仓库一次全部读出来，
# 比逐个跑 Get-AppxPackage 快一个数量级。
_PACKAGE_REPOSITORY = (
    r"Software\Classes\Local Settings\Software\Microsoft\Windows"
    r"\CurrentVersion\AppModel\Repository\Packages"
)
_package_roots: dict[str, Path] | None = None
# AUMID 的图标只在第一次扫描时解析；两级缓存都有上限，避免长期运行无限保留。
_UWP_ICON_CACHE_LIMIT = 256
_UWP_MANIFEST_CACHE_LIMIT = 64
_uwp_icon_cache: OrderedDict[str, str] = OrderedDict()


def _clean_icon_location(raw: str) -> str:
    """``"C:\\x\\app.ico,0"`` / ``"%windir%\\system32\\imageres.dll,-114"`` → 文件路径。

    只认真实存在的文件；``,0`` 这种资源索引会被丢掉（Qt 这边不按索引取图标）。
    """
    text = str(raw or "").strip()
    if not text:
        return ""
    if "," in text:
        text = text.rsplit(",", 1)[0]
    text = os.path.expandvars(text.strip().strip('"'))
    return text if text and Path(text).is_file() else ""


def _is_wsa(target: str, arguments: str) -> bool:
    """WSA 安卓应用的快捷方式，目标都是 WsaClient.exe + wsa:// 参数。"""
    lowered = f"{target} {arguments}".lower()
    return ("wsaclient.exe" in lowered
            or "windowssubsystemforandroid" in lowered
            or "wsa://" in lowered)



def _decode(raw: bytes) -> str:
    """解码子进程输出。

    顺序很关键：旧实现把 ``utf-16-le`` 排在 ``mbcs`` 之前，而 GBK / CP1252 的
    中文输出只要字节数是偶数就会被「成功」解成 UTF-16 乱码（如 启动 → 鍟姩）。
    只有真的带 NUL 字节（wsl.exe 的 UTF-16 输出）才按 UTF-16 解；其余先严格
    UTF-8，再退回 Windows 系统 ANSI 代码页，最后才 latin-1 兜底。
    """
    if raw.startswith(codecs.BOM_UTF8):
        return raw[3:].decode("utf-8", errors="replace")
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return raw.decode("utf-16", errors="replace")
    if b"\x00" in raw[:64] and len(raw) % 2 == 0:
        try:
            return raw.decode("utf-16-le")
        except UnicodeDecodeError:
            pass
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    for encoding in ("mbcs", locale.getpreferredencoding(False)):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError, LookupError:
            continue
    return raw.decode("latin-1", errors="replace")


def filter_apps(apps: list[dict[str, Any]],
                pattern: str) -> tuple[list[dict[str, Any]], str]:
    """开始菜单选择框的正则过滤：只看应用名称。

    返回 ``(命中列表, 提示文案)``。空模式返回全部；非法正则（如单个 ``(``）
    按字面量回退匹配，并给出提示而不是把整张列表清空。Python 的 ``re`` 原生
    按 Unicode 处理 ``str``，``re.IGNORECASE`` 对非 ASCII 字母同样生效，
    不会出现按字节匹配时的截断 / 乱码问题。
    """
    text = str(pattern or "").strip()
    if not text:
        return [app for app in (apps or []) if isinstance(app, dict)], ""
    message = ""
    try:
        regex = re.compile(text, re.IGNORECASE)
    except re.error:
        regex = re.compile(re.escape(text), re.IGNORECASE)
        message = "正则表达式无效，已按普通文本匹配"
    hits = [
        app for app in (apps or [])
        if isinstance(app, dict)
        and regex.search(str(app.get("name") or "")) is not None
    ]
    return hits, message


def _run(command: list[str], timeout: float = 8.0) -> str:
    if sys.platform != "win32":
        return ""
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return _decode(completed.stdout or b"")
    except Exception:
        logger.debug("Command failed: %s", command, exc_info=True)
        return ""


def _should_skip(name: str, target: str) -> bool:
    lowered = f"{name} {target}".lower()
    return any(word in lowered for word in _SKIP_WORDS)


def _read_package_repo(hive: int) -> dict[str, Path]:
    """从某个注册表根读包仓库；读不到就返回空表。"""
    roots: dict[str, Path] = {}
    try:
        import winreg

        with winreg.OpenKey(hive, _PACKAGE_REPOSITORY) as key:
            index = 0
            while True:
                try:
                    full_name = winreg.EnumKey(key, index)
                except OSError:
                    break
                index += 1
                # 键名是 PackageFullName：Name_Version_Arch_ResourceId_PublisherId，
                # 包族名只保留 Name 与 PublisherId。
                parts = full_name.split("_")
                if len(parts) < 2:
                    continue
                try:
                    with winreg.OpenKey(key, full_name) as entry:
                        root = winreg.QueryValueEx(entry, "PackageRootFolder")[0]
                except OSError:
                    continue
                roots[f"{parts[0]}_{parts[-1]}".lower()] = Path(str(root))
    except OSError, ImportError:
        logger.debug("Cannot read the AppModel package repository", exc_info=True)
    return roots


def _load_package_roots() -> dict[str, Path]:
    """包族名 → 安装目录。先读 HKCU，再补 HKLM（系统级预装应用）。

    只读 HKCU 会漏掉只注册在机器范围的包，那些 UWP 应用就永远拿不到图标。
    """
    global _package_roots
    if _package_roots is not None:
        return _package_roots
    roots: dict[str, Path] = {}
    if sys.platform == "win32":
        import winreg

        # HKLM 先读，HKCU 后读：同族名时以当前用户的安装位置为准。
        roots.update(_read_package_repo(winreg.HKEY_LOCAL_MACHINE))
        roots.update(_read_package_repo(winreg.HKEY_CURRENT_USER))
    _package_roots = roots
    return roots


def _asset_rank(path: Path) -> tuple[int, int, int]:
    """图标变体的优先级：普通版优先，尺寸越大越靠前。"""
    name = path.stem.lower()
    # 高对比度与浅色（单色）变体不适合当应用图标，排在后面。
    plain = 1 if ("contrast" in name or "altform" in name) else 0
    target = re.search(r"targetsize-(\d+)", name)
    if target:
        return (plain, 0, -int(target.group(1)))
    scale = re.search(r"scale-(\d+)", name)
    if scale:
        return (plain, 1, -int(scale.group(1)))
    return (plain, 2, 0)


def _xml_attr(node: Any, name: str) -> str:
    """按本地名取属性：清单里偶有 ``uap:Square44x44Logo`` 这种带命名空间的写法。"""
    for key, value in node.attrib.items():
        if key.split("}")[-1] == name and value:
            return str(value)
    return ""


def _parse_uwp_manifest(root: Path) -> tuple[
    dict[str, tuple[str, ...]], tuple[tuple[str, tuple[str, ...]], ...]
]:
    """提取每个应用的 Logo 名称，避免缓存整棵 XML 树。"""
    import xml.etree.ElementTree as ET

    tree = ET.parse(root / "AppxManifest.xml")
    applications: list[tuple[str, tuple[str, ...]]] = []
    by_id: dict[str, tuple[str, ...]] = {}
    for node in tree.iter():
        if node.tag.split("}")[-1] != "Application":
            continue
        visual = next(
            (child for child in node.iter()
             if child.tag.split("}")[-1] == "VisualElements"),
            None,
        )
        if visual is None:
            continue
        logos = tuple(dict.fromkeys(
            value
            for value in (
                _xml_attr(visual, name)
                for name in ("Square150x150Logo", "Square44x44Logo", "Logo")
            )
            if value
        ))
        application_id = node.get("Id", "").lower()
        applications.append((application_id, logos))
        if application_id and logos:
            by_id.setdefault(application_id, logos)
    return by_id, tuple(applications)


@lru_cache(maxsize=_UWP_MANIFEST_CACHE_LIMIT)
def _cached_uwp_manifest(root: Path) -> tuple[
    dict[str, tuple[str, ...]], tuple[tuple[str, tuple[str, ...]], ...]
]:
    """同一包的多个 AUMID 共用清单解析结果；异常不会进入 lru_cache。"""
    return _parse_uwp_manifest(root)


def _image_area(path: Path) -> int:
    """PNG 的像素面积；读不出来时返回 0（UWP 资源基本都是 PNG）。"""
    try:
        with open(path, "rb") as handle:
            header = handle.read(24)
    except OSError:
        return 0
    if (len(header) >= 24 and header.startswith(b"\x89PNG\r\n\x1a\n")
            and header[12:16] == b"IHDR"):
        width = int.from_bytes(header[16:20], "big")
        height = int.from_bytes(header[20:24], "big")
        return max(0, width) * max(0, height)
    return 0


def _resolve_uwp_logo(root: Path, logo: str) -> Path | None:
    """把清单里的 Logo 属性解析成实际图片文件（含 scale / targetsize 变体）。

    同一个 Logo 往往有 44 / 88 / 150 / 300 多个变体；这里按真实像素面积取
    最大的那张，而不是按文件名里 targetsize / scale 的类别拍脑袋。
    """
    text = str(logo or "").strip()
    if not text:
        return None
    if text.lower().startswith("ms-resource:"):
        # ms-resource:///Files/Assets/Logo.png → Assets\\Logo.png
        tail = text.split(":", 1)[1].replace("/", "\\").lstrip("\\")
        marker = "files\\"
        index = tail.lower().find(marker)
        text = tail[index + len(marker):] if index >= 0 else tail
    path = root / text.replace("/", "\\")
    if path.suffix.lower() not in _IMAGE_ICON_SUFFIXES:
        return None
    directory = path.parent
    if not directory.is_dir():
        return None
    # 清单只写基名，磁盘上是 Base.scale-200.png / Base.targetsize-48.png 这类变体。
    try:
        candidates = [
            item for item in directory.iterdir()
            if item.is_file()
            and item.suffix.lower() == path.suffix.lower()
            and (item.stem == path.stem or item.stem.startswith(path.stem + "."))
        ]
    except OSError:
        # 个别包目录有 ACL 限制：读不到变体就用清单里的原始路径兜底。
        return path if path.is_file() else None
    if not candidates:
        return path if path.is_file() else None
    return min(candidates, key=lambda item: (
        -_image_area(item), *_asset_rank(item)))


def _fallback_uwp_logo(root: Path) -> Path | None:
    """清单读不到 / Logo 属性解析失败时的兜底：包目录里挑最大的 Logo 类 PNG。

    ``AppxManifest.xml`` 在某些 ACL 限制下读不出来，但包目录本身可读；这时
    与其交给界面显示占位字形，不如按文件名挑一张最像应用图标的。
    """
    assets = root / "Assets"
    search_root = assets if assets.is_dir() else root
    best: Path | None = None
    best_area = 0
    try:
        for item in search_root.rglob("*.png"):
            stem = item.stem.lower()
            if "logo" not in stem and "squircle" not in stem:
                continue
            if "contrast" in stem:
                continue
            area = _image_area(item)
            if area > best_area:
                best, best_area = item, area
    except OSError:
        return None
    return best


def _uwp_icon(app_id: str) -> str:
    """AUMID → ``file:<图标路径>``；取不到时返回空串（界面退回占位字形）。"""
    key = app_id.lower()
    cached = _uwp_icon_cache.get(key)
    if cached is not None:
        _uwp_icon_cache.move_to_end(key)
        return cached
    icon = ""
    family, _, application = app_id.partition("!")
    root = _load_package_roots().get(family.lower())
    if root is not None and application:
        try:
            by_id, applications = _cached_uwp_manifest(root)
        except Exception:
            logger.debug("Cannot read the manifest of %s", root, exc_info=True)
            by_id, applications = {}, ()
        application_key = application.lower()
        logos = by_id.get(application_key)
        if not logos:
            logos = next(
                (values for app_key, values in applications
                 if app_key != application_key and values),
                (),
            )
        best: Path | None = None
        best_area = -1
        for logo in logos:
            asset = _resolve_uwp_logo(root, logo)
            if asset is None:
                continue
            area = _image_area(asset)
            if area > best_area:
                best = asset
                best_area = area
        if best is not None:
            icon = f"file:{best}"
        else:
            spare = _fallback_uwp_logo(root) if root is not None else None
            if spare is not None:
                icon = f"file:{spare}"
    # 只缓存成功结果：清单读不到可能是暂时的（包正在更新 / 文件被占用），
    # 缓存空串会让这个应用永远拿不到图标。
    if icon:
        _uwp_icon_cache[key] = icon
        _uwp_icon_cache.move_to_end(key)
        if len(_uwp_icon_cache) > _UWP_ICON_CACHE_LIMIT:
            _uwp_icon_cache.popitem(last=False)
    return icon


def _parse_lnk(shell: Any, path: Path) -> dict[str, Any] | None:
    try:
        shortcut = shell.CreateShortcut(str(path))
        target = os.path.expandvars(str(shortcut.TargetPath or "").strip())
        if not target:
            return None
        arguments = str(shortcut.Arguments or "").strip()
        working_dir = os.path.expandvars(str(shortcut.WorkingDirectory or "").strip())
        # 名称一律用 .lnk 文件名（Deepseek.lnk → Deepseek），不再优先取
        # 快捷方式里的 Description：那个字段常被安装器写成「某某 快捷方式」。
        # 过滤仍把 Description 算进去，卸载 / 帮助类条目还是会被跳过。
        name = path.stem
        if _should_skip(f"{name} {shortcut.Description or ''}", target):
            return None
        # WSA 安卓应用不是 UWP：它们只是普通的 .lnk（目标 WsaClient.exe），
        # 正确的应用图标写在快捷方式自己的 IconLocation 里。跟随 target 去抽
        # 只会拿到 WsaClient 的通用图标，所以这里把 IconLocation 一起带出去。
        try:
            icon_location = _clean_icon_location(str(shortcut.IconLocation or ""))
        except Exception:
            icon_location = ""
        icon = ""
        if (icon_location
                and Path(icon_location).suffix.lower() in _IMAGE_ICON_SUFFIXES):
            icon = f"file:{icon_location}"
        return {
            "kind": "wsa" if _is_wsa(target, arguments) else "lnk",
            "name": name,
            "target": target,
            "arguments": arguments,
            "working_dir": working_dir,
            "icon": icon,
            "icon_location": icon_location,
            "source": str(path),
        }
    except Exception:
        logger.debug("Cannot parse shortcut %s", path, exc_info=True)
        return None


def _list_shortcuts() -> list[dict[str, Any]]:
    if sys.platform != "win32":
        return []
    try:
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        shell = win32com.client.Dispatch("WScript.Shell")
    except Exception:
        logger.debug("pywin32 shortcut parsing is unavailable", exc_info=True)
        return []

    apps: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for root in _START_MENU_DIRS:
        if not root.is_dir():
            continue
        for path in root.rglob("*.lnk"):
            app = _parse_lnk(shell, path)
            if app is None:
                continue
            key = (app["target"].lower(), app["arguments"])
            if key in seen:
                continue
            seen.add(key)
            apps.append(app)
    return apps


def _list_uwp() -> list[dict[str, Any]]:
    output = _run([
        "powershell.exe", "-NoProfile", "-Command",
        # 强制 UTF-8 输出：系统代码页在国际版 Windows 上是 CP1252 之类，
        # 直接管道输出会把中文应用名变成问号；UWP 名称多数来自商店清单。
        "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); "
        "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress",
    ])
    if not output.strip():
        return []
    try:
        payload = json.loads(output)
    except json.JSONDecodeError:
        logger.debug("Cannot parse Get-StartApps output", exc_info=True)
        return []
    if isinstance(payload, dict):
        payload = [payload]
    apps: list[dict[str, Any]] = []
    for item in payload:
        app_id = str(item.get("AppID") or "").strip()
        name = str(item.get("Name") or "").strip()
        # AUMID 一定带包族名 + '!'；普通桌面程序的 AppID 不是我们要的。
        if not app_id or "!" not in app_id or not name:
            continue
        apps.append({
            "kind": "uwp",
            "name": name,
            "target": app_id,
            "arguments": "",
            "working_dir": "",
            # 包清单里的应用图标；解析不出来时为空，界面用类型占位图。
            "icon": _uwp_icon(app_id),
            "source": "shell:AppsFolder",
        })
    return apps


def _list_wsl() -> list[dict[str, Any]]:
    output = _run(["wsl.exe", "-l", "-q"])
    apps: list[dict[str, Any]] = []
    for line in output.splitlines():
        distro = line.strip().replace("\x00", "")
        if not distro or distro.lower().startswith("windows subsystem"):
            continue
        apps.append({
            "kind": "wsl",
            "name": f"{distro} (WSL)",
            "target": "wsl.exe",
            "arguments": f'-d "{distro}"',
            "working_dir": "",
            "icon": "",
            "source": "wsl",
        })
    return apps


def cached_start_menu_apps() -> list[dict[str, Any]] | None:
    """只读缓存（内存 / 磁盘），永不扫盘。界面用它先秒出列表。"""
    if _cache is not None:
        return [dict(item) for item in _cache[1]]
    cached = _load_disk_cache()
    return [dict(item) for item in cached] if cached is not None else None


def list_start_menu_apps(force: bool = False) -> list[dict[str, Any]]:
    """返回开始菜单里可添加的应用。

    ``force=False``：内存缓存（30s）→ 磁盘缓存（1 天）→ 才真正扫盘。
    ``force=True``：后台刷新用，必定重扫。
    """
    global _cache
    now = time.monotonic()
    if not force and _cache is not None and now - _cache[0] < _CACHE_TTL:
        return [dict(item) for item in _cache[1]]
    if not force:
        cached = _load_disk_cache()
        if cached is not None:
            _cache = (now, cached)
            return [dict(item) for item in cached]
    apps = _list_shortcuts() + _list_uwp() + _list_wsl()
    apps.sort(key=lambda item: str(item.get("name") or "").lower())
    _cache = (now, apps)
    _save_disk_cache(apps)
    return [dict(item) for item in apps]


def parse_shortcut(path: str) -> dict[str, Any] | None:
    """解析用户手动挑选的 .lnk（绕过缓存）。"""
    if sys.platform != "win32" or not path:
        return None
    try:
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        shell = win32com.client.Dispatch("WScript.Shell")
    except Exception:
        return None
    return _parse_lnk(shell, Path(path))


def shortcut_icon_path(path: str | Path) -> str:
    """只读快捷方式自己的 IconLocation；不存在或不是 .lnk 时返回空串。

    WSA 安卓应用把正确的应用图标写在这里（LocalState 目录下的 .ico），目标
    ``WsaClient.exe`` 只有一张通用图标 —— 抽图标时要先看这里。
    """
    if sys.platform != "win32":
        return ""
    source = Path(path)
    if source.suffix.lower() != ".lnk":
        return ""
    try:
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        shortcut = win32com.client.Dispatch("WScript.Shell").CreateShortcut(str(source))
        return _clean_icon_location(str(shortcut.IconLocation or ""))
    except Exception:
        logger.debug("Cannot read the icon location of %s", source, exc_info=True)
        return ""
