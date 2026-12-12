"""为打包目录生成 ``install-manifest.json``（路径 + SHA-256 + 构建信息）。

用法::

    python scripts/build_manifest.py dist/RinLauncher
    python scripts/build_manifest.py dist/RinLauncher --output other.json

* 只收录安装产物；``data/``（用户配置 / 日志 / 图标）、``updates/``、
  ``backup-*`` 与清单自身不进清单。
* 路径统一用 ``/``，跨平台可读。
* 清单带 ``build`` 对象（版本 / 提交 / 构建环境 / UPX 状态），运行时由
  ``ConfigManager.getRuntimeInfo()`` 读出来展示。CI 从 ``GITHUB_*`` 环境变量取，
  本地用 git 兜底；所有值都是运行时采集，没有写死。
* 生成后再跑一次校验，确保写出来的清单和磁盘一致。
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import subprocess
import sys
from importlib import metadata
from pathlib import Path

# 版本读取与四段式转换复用构建脚本里的同一份实现，避免两处规则漂移。
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_nuitka import numeric_version, read_version  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_NAME = "install-manifest.json"
EXCLUDED_DIRS = {"data", "updates", "backups", "logs", "thumbnails"}
EXCLUDED_PREFIXES = ("backup-",)
UNKNOWN = "—"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def iter_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        parts = relative.parts
        if parts and parts[0] in EXCLUDED_DIRS:
            continue
        if any(part.startswith(EXCLUDED_PREFIXES) for part in parts):
            continue
        if relative.as_posix() == MANIFEST_NAME:
            continue
        files.append(path)
    return sorted(files)


def _git(*args: str) -> str:
    try:
        result = subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=10, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    if result.returncode != 0:
        return ""
    return result.stdout.strip()


def _package_version(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return UNKNOWN


def _runner() -> str:
    image = os.environ.get("ImageOS", "").strip() or os.environ.get("RUNNER_OS", "").strip()
    return f"GitHub Actions {image}" if image else "local"


#: GitHub Actions 的 ``ImageOS`` → 构建机系统的人类可读名（覆盖当前用到的三种）。
IMAGE_OS_NAMES = {
    "win22": "Microsoft Windows Server 2022 Datacenter",
    "win19": "Microsoft Windows Server 2019 Datacenter",
    "win25": "Microsoft Windows Server 2025 Datacenter",
}

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _ci_environment() -> bool:
    """是否在 CI 里构建；``ImageOS`` / ``RUNNER_OS`` 只在 Actions 里出现。"""
    return (
        os.environ.get("GITHUB_ACTIONS", "").strip().lower() == "true"
        or bool(os.environ.get("ImageOS", "").strip())
        or bool(os.environ.get("RUNNER_OS", "").strip())
    )


def _windows_caption() -> str:
    """本机 ``Win32_OperatingSystem.Caption``（例如「Microsoft Windows 11 教育版」）。

    本脚本要能独立跑（CI / 本地都能直接 ``python scripts/build_manifest.py``），
    所以不能 import ``rin_launcher.build_info``，这里内联同一段 PowerShell。
    中文 Caption 在默认代码页下会乱码，先把控制台输出编码钉成 UTF-8 再解码。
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
            check=False,
            creationflags=_CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    if completed.returncode != 0:
        return ""
    return completed.stdout.decode("utf-8", errors="replace").strip()


def _build_os() -> str:
    """构建机的系统名：CI 按镜像映射，本地取 Windows Caption，取不到给占位符。"""
    if _ci_environment():
        mapped = IMAGE_OS_NAMES.get(os.environ.get("ImageOS", "").strip().lower())
        return mapped or platform.platform()
    return _windows_caption() or UNKNOWN


def _ci_run_url() -> str:
    server = os.environ.get("GITHUB_SERVER_URL", "").strip().rstrip("/")
    repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
    run_id = os.environ.get("GITHUB_RUN_ID", "").strip()
    if not (server and repo and run_id):
        return ""
    return f"{server}/{repo}/actions/runs/{run_id}"


def _upx_packed(exe: Path) -> bool:
    """PE 节名以 ``UPX`` 开头就认为已压缩；UPX 会把节名改成 UPX0 / UPX1。"""
    try:
        data = exe.read_bytes()
    except OSError:
        return False
    if len(data) < 0x40 or data[:2] != b"MZ":
        return False
    pe = int.from_bytes(data[0x3C:0x40], "little")
    if pe + 24 > len(data) or data[pe:pe + 4] != b"PE\0\0":
        return False
    coff = pe + 4
    sections = int.from_bytes(data[coff + 2:coff + 4], "little")
    optional = int.from_bytes(data[coff + 16:coff + 18], "little")
    table = coff + 20 + optional
    for index in range(sections):
        start = table + index * 40
        if start + 8 > len(data):
            return False
        if data[start:start + 8].startswith(b"UPX"):
            return True
    return False


def _git_dirty() -> bool:
    """工作区是否有未提交改动。

    CI 上是干净的；本地打包时经常带着改动构建，那时 commit 只记 HEAD 会让人
    以为这份产物就是那个提交的内容，所以额外标一个 ``-dirty``。
    """
    return bool(_git("status", "--porcelain"))


def collect_build(root: Path, version: str = "") -> dict[str, str]:
    """采集本次构建的元数据；CI 读环境变量，本地用 git 与当前解释器兜底。"""
    resolved = version or read_version()
    sha = os.environ.get("GITHUB_SHA", "").strip()
    timestamp = dt.datetime.now(dt.UTC).replace(microsecond=0)
    # CI 用 GITHUB_SHA（跟 tag 对得上）；本地取 HEAD，带未提交改动时标 -dirty。
    commit = sha[:7] if sha else _git("rev-parse", "--short=7", "HEAD")
    if commit and not sha and _git_dirty():
        commit = f"{commit}-dirty"
    return {
        "version": resolved,
        "fileVersion": numeric_version(resolved),
        # 源码模式不会生成 manifest，dev 由运行期 build_info.py 推导；
        # 这里只区分「CI 发布」与「用户本地打包」。
        "buildType": "ci" if os.environ.get("GITHUB_ACTIONS", "").lower() == "true" else "local",
        "branch": os.environ.get("GITHUB_REF_NAME", "").strip()
        or _git("rev-parse", "--abbrev-ref", "HEAD"),
        "commit": commit,
        "commitAuthor": _git("log", "-1", "--format=%an"),
        "buildTime": timestamp.isoformat().replace("+00:00", "Z"),
        "runner": _runner(),
        "buildOs": _build_os(),
        "python": platform.python_version(),
        "pyside6": _package_version("PySide6"),
        "nuitka": _package_version("nuitka"),
        "upx": "是" if _upx_packed(root / "RinLauncher.exe") else "否",
        "ciRunUrl": _ci_run_url(),
    }


def build(root: Path, output: Path, version: str = "",
          build_info: dict[str, str] | None = None) -> dict:
    files = {
        path.relative_to(root).as_posix(): sha256(path)
        for path in iter_files(root)
    }
    info = dict(build_info) if build_info is not None else collect_build(root, version)
    manifest = {
        "version": version or info.get("version", ""),
        "build": info,
        "files": files,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    return manifest


def verify(root: Path, manifest_path: Path) -> list[str]:
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    problems: list[str] = []
    for relative, expected in (data.get("files") or {}).items():
        target = root / relative
        if not target.is_file():
            problems.append(f"missing: {relative}")
        elif sha256(target).lower() != str(expected).lower():
            problems.append(f"hash mismatch: {relative}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="打包目录（含 RinLauncher.exe）")
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--version", default="")
    parser.add_argument("--check", action="store_true",
                        help="只校验，不重新生成")
    args = parser.parse_args(argv)

    root = args.root.resolve()
    if not root.is_dir():
        print(f"not a directory: {root}", file=sys.stderr)
        return 2
    output = (args.output or (root / MANIFEST_NAME)).resolve()
    if args.check:
        if not output.is_file():
            print(f"manifest not found: {output}", file=sys.stderr)
            return 2
        problems = verify(root, output)
        for problem in problems:
            print(problem, file=sys.stderr)
        print(f"manifest: {len(problems)} problem(s)")
        return 1 if problems else 0

    manifest = build(root, output, args.version)
    problems = verify(root, output)
    info = manifest["build"]
    print(f"manifest: {len(manifest['files'])} files -> {output}")
    print(f"build: {info['version']} {info['commit']} runner={info['runner']} "
          f"upx={info['upx']}")
    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
