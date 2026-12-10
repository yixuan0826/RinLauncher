"""构建信息与环境版本字符串：关于页的数据源。

QML 侧直接 ``getRuntimeInfo().buildInfo["键名"]``，字段名是契约 —— 改名或
漏键会让关于页那一块整片空白。这里钉三件事：十二个键一个不漏、manifest
里的 ``build`` 对象原样透传、源码模式拿不到 manifest 时的回退值。
"""

from __future__ import annotations

import json

from rin_launcher import __version__, build_info

FIELDS = (
    "version",
    "fileVersion",
    "buildType",
    "branch",
    "commit",
    "commitAuthor",
    "buildTime",
    "runner",
    "python",
    "pyside6",
    "nuitka",
    "upx",
    "ciRunUrl",
)


def test_字段清单与契约一致():
    assert build_info.BUILD_FIELDS == FIELDS
    assert build_info.FALLBACK == "—"


def test_buildType按有无CI链接区分(tmp_path):
    """CI 构建才有 ciRunUrl；本地打包和源码运行都要能被分辨出来。"""
    # 没有 manifest = 源码直接跑
    assert build_info.build_info(tmp_path)["buildType"] == "dev"

    # 有 manifest 但没有 CI run 链接 = 用户本地打包
    (tmp_path / "install-manifest.json").write_text(
        json.dumps({"build": {"version": "1.2.10-pre", "ciRunUrl": ""}}),
        encoding="utf-8")
    assert build_info.build_info(tmp_path)["buildType"] == "local"

    # 有 CI run 链接 = CI 构建
    (tmp_path / "install-manifest.json").write_text(
        json.dumps({"build": {
            "version": "1.2.10-pre",
            "ciRunUrl": "https://github.com/yixuan0826/RinLauncher/actions/runs/1",
        }}),
        encoding="utf-8")
    assert build_info.build_info(tmp_path)["buildType"] == "ci"


def test_manifest_build原样透传(tmp_path):
    payload = {key: f"值-{key}" for key in FIELDS}
    payload["extra"] = "保留"
    (tmp_path / "install-manifest.json").write_text(
        json.dumps({"build": payload}), encoding="utf-8")

    result = build_info.build_info(tmp_path)

    for key, value in payload.items():
        # buildType 由 ciRunUrl 推导（manifest 写合法值时才优先），
        # 不属于原样透传字段。
        if key == "buildType":
            continue
        assert result[key] == value, key


def test_manifest缺键时逐键回退(tmp_path, monkeypatch):
    monkeypatch.setattr(build_info, "git_short_commit", lambda: "3f5b423")
    monkeypatch.setattr(build_info, "git_branch", lambda: "main")
    (tmp_path / "install-manifest.json").write_text(
        json.dumps({"build": {"upx": "是"}}), encoding="utf-8")

    result = build_info.build_info(tmp_path)

    assert result["upx"] == "是"
    assert result["version"] == __version__
    # commit / branch 缺了就按 git 真值补，而不是留破折号。
    assert result["commit"] == "3f5b423"
    assert result["branch"] == "main"
    assert result["fileVersion"] == build_info.FALLBACK


def test_manifest损坏时不抛异常(tmp_path, monkeypatch):
    monkeypatch.setattr(build_info, "git_short_commit", lambda: "3f5b423")
    monkeypatch.setattr(build_info, "git_branch", lambda: "main")
    (tmp_path / "install-manifest.json").write_text("{", encoding="utf-8")

    result = build_info.build_info(tmp_path)

    assert result["runner"] == "local"
    assert result["commit"] == "3f5b423"


def test_源码模式回退到git真值(tmp_path, monkeypatch):
    monkeypatch.setattr(build_info, "git_short_commit", lambda: "3f5b423")
    monkeypatch.setattr(build_info, "git_branch", lambda: "main")

    result = build_info.build_info(tmp_path)

    assert result["version"] == __version__
    assert result["commit"] == "3f5b423"
    assert result["branch"] == "main"
    assert result["ciRunUrl"] == ""
    assert result["runner"] == "local"
    for key in ("fileVersion", "commitAuthor", "buildTime",
                "python", "pyside6", "nuitka", "upx"):
        assert result[key] == build_info.FALLBACK, key


def test_源码模式git不可用时回退破折号(tmp_path, monkeypatch):
    monkeypatch.setattr(build_info, "git_short_commit", lambda: "")
    monkeypatch.setattr(build_info, "git_branch", lambda: "")

    result = build_info.build_info(tmp_path)

    assert result["commit"] == build_info.FALLBACK
    assert result["branch"] == build_info.FALLBACK
    assert result["runner"] == "local"


def test_os版本字符串_用Caption():
    text = build_info.compose_os_version(
        caption="Microsoft Windows 11 教育版 Insider Preview",
        build="26340", ubr="10147")

    assert text == "Windows 11 教育版 Insider Preview(Build 26340.10147)"


def test_os版本字符串_Caption缺失走注册表():
    text = build_info.compose_os_version(
        caption="", product="Windows 10 Education", edition="Education",
        build="26340", ubr="10147", insider=True)

    assert text == "Windows 11 教育版 Insider Preview(Build 26340.10147)"


def test_os版本字符串_非Insider版():
    text = build_info.compose_os_version(
        caption="", product="Windows 11 Pro", edition="Pro",
        build="22631", ubr="4317", insider=False)

    assert text == "Windows 11 专业版(Build 22631.4317)"


def test_os版本字符串_英文Caption映射成中文版名():
    """本机 Caption 是英文的 ``Windows 11 Education``，显示的仍要是中文版名。"""
    text = build_info.compose_os_version(
        caption="Microsoft Windows 11 Education Insider Preview",
        build="26340", ubr="10147")

    assert text == "Windows 11 教育版 Insider Preview(Build 26340.10147)"


def test_os版本字符串_没有UBR时只写主Build号():
    text = build_info.compose_os_version(
        caption="Microsoft Windows 11 Pro", build="22631")

    assert text == "Windows 11 专业版(Build 22631)"


def test_os版本字符串_注册表也缺失时退回Build号():
    text = build_info.compose_os_version(
        caption="", product="", edition="", build="19045", ubr="4046")

    assert text == "Windows(Build 19045.4046)"


def test_getRuntimeInfo带出两个新字段(qapp, tmp_path, monkeypatch):
    """QML 读的就是这两个键：osVersion 是字符串，buildInfo 是 map。"""
    from rin_launcher.config_manager import ConfigManager

    monkeypatch.setattr(build_info, "windows_version_string", lambda: "Windows 测试版(Build 1.2)")
    manager = ConfigManager(config_dir=tmp_path)

    info = manager.getRuntimeInfo()

    assert info["osVersion"] == "Windows 测试版(Build 1.2)"
    assert set(build_info.BUILD_FIELDS) <= set(info["buildInfo"])
    assert info["buildInfo"]["version"] == __version__
