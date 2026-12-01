"""UWP 图标兜底与缓存。

两个已确认的缺陷：
1. 取不到图标时把空串也写进缓存 —— 一次失败（包正在更新、ACL 暂时读不到）
   就永久取不到。
2. 清单读不到 / Logo 路径解析失败时直接返回空串，其实包目录里就有可用图标。
"""

from __future__ import annotations

from rin_launcher import start_menu


def _png(width: int, height: int) -> bytes:
    """够 ``_image_area`` 解析的最小 PNG 头（16~24 字节是宽高）。"""
    return (b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x0d" + b"IHDR"
            + width.to_bytes(4, "big") + height.to_bytes(4, "big")
            + b"\x08\x06\x00\x00\x00")


def test_fallback_picks_largest_logo_png(tmp_path):
    assets = tmp_path / "Assets"
    assets.mkdir()
    (assets / "Logo.scale-100.png").write_bytes(_png(44, 44))
    (assets / "Logo.scale-200.png").write_bytes(_png(88, 88))
    (assets / "Other.png").write_bytes(_png(999, 999))

    best = start_menu._fallback_uwp_logo(tmp_path)

    assert best is not None
    assert best.name == "Logo.scale-200.png"


def test_fallback_skips_contrast_variants(tmp_path):
    assets = tmp_path / "Assets"
    assets.mkdir()
    (assets / "Logo.contrast-white.png").write_bytes(_png(300, 300))
    (assets / "Logo.scale-100.png").write_bytes(_png(44, 44))

    best = start_menu._fallback_uwp_logo(tmp_path)

    assert best is not None
    assert "contrast" not in best.name


def test_fallback_returns_none_without_candidates(tmp_path):
    (tmp_path / "AppxManifest.xml").write_text("<x/>", encoding="utf-8")
    assert start_menu._fallback_uwp_logo(tmp_path) is None


def test_missing_icon_is_not_cached(monkeypatch):
    """取不到时不能缓存，否则包更新完也永远拿不到图标。"""
    start_menu._uwp_icon_cache.clear()
    monkeypatch.setattr(start_menu, "_load_package_roots", lambda: {})

    assert start_menu._uwp_icon("Fake.App_1.0_x64__abc!App") == ""
    assert start_menu._uwp_icon_cache == {}
