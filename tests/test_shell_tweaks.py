"""快捷方式小箭头：数据目录回退与只读目录容错。"""

from rin_launcher import shell_tweaks


def test_data_dir_uses_caller_provided_fallback(tmp_path):
    # 冻结包安装目录只读时，ConfigManager 传进来的 config_dir 是 %APPDATA% 回退目录；
    # 这里不能再按 is_frozen() 硬拼 app_dir()/data。
    assert shell_tweaks._data_dir(tmp_path) == tmp_path


def test_blank_icon_writes_payload(tmp_path):
    path = shell_tweaks._blank_icon(tmp_path)
    assert path == tmp_path / "shortcut-arrow-blank.ico"
    assert path.read_bytes() == shell_tweaks._BLANK_ICO


def test_blank_icon_returns_none_when_directory_unwritable(tmp_path):
    blocker = tmp_path / "not-a-directory"
    blocker.write_text("x", encoding="utf-8")
    assert shell_tweaks._blank_icon(blocker / "data") is None
