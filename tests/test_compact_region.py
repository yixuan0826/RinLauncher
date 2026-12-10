"""Win10 的小窗圆角：region 几何换算 + 重算触发点。

Win11 有 ``DWMWA_WINDOW_CORNER_PREFERENCE``，Win10 只能 ``SetWindowRgn``。
region 用的是**物理像素**，所以逻辑尺寸与半径都要乘 DPR；半径还不能超过半高，
否则 ``CreateRoundRectRgn`` 画出来的不是圆角是两端尖的梭形。

本机是 Win11，像素级效果无法在这里验证；这里钉的是换算与重算路径，
Win10 真机复测仍在人工清单里。
"""

from __future__ import annotations

from pathlib import Path

from rin_launcher import effects

ROOT = Path(__file__).resolve().parent.parent
MAIN = ROOT / "rin_launcher" / "main.py"


def test_region几何按DPR换算成物理像素():
    assert effects.region_geometry(100, 50, 8, 1.5) == (150, 75, 12)


def test_region半径不超过半高():
    # 20 高、半径 40 只能取 10，再大就不是圆角了。
    assert effects.region_geometry(100, 20, 40, 1.0) == (100, 20, 10)


def test_region尺寸非法时返回None():
    assert effects.region_geometry(0, 50, 8, 1.0) is None
    assert effects.region_geometry(100, 0, 8, 1.0) is None


def test_region半径为0时不需要裁剪():
    assert effects.region_geometry(100, 50, 0, 1.0) == (100, 50, 0)


def test_region跟随QML半径信号重算():
    """QML 的 surfaceRadius 变化（形态 / 圆角调整）必须能触发重设。"""
    text = MAIN.read_text(encoding="utf-8")
    assert "regionRadiusChanged" in text, "main.py 没监听 QML 的圆角半径变化"


def test_region跟随屏幕DPI重算():
    text = MAIN.read_text(encoding="utf-8")
    assert "devicePixelRatioChanged" in text, "main.py 没监听屏幕 DPI 变化"
