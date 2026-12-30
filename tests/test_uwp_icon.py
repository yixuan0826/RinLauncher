"""UWP 图标兜底与缓存。

两个已确认的缺陷：
1. 取不到图标时把空串也写进缓存 —— 一次失败（包正在更新、ACL 暂时读不到）
   就永久取不到。
2. 清单读不到 / Logo 路径解析失败时直接返回空串，其实包目录里就有可用图标。
"""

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


def test_apps_in_same_package_reuse_manifest_parse(monkeypatch, tmp_path):
    assets = tmp_path / "Assets"
    assets.mkdir()
    first = assets / "First.png"
    second = assets / "Second.png"
    first.write_bytes(_png(44, 44))
    second.write_bytes(_png(88, 88))
    (tmp_path / "AppxManifest.xml").write_text(
        '<Package><Applications>'
        '<Application Id="First"><VisualElements Square44x44Logo="Assets/First.png" />'
        '</Application>'
        '<Application Id="Second"><VisualElements Square44x44Logo="Assets/Second.png" />'
        '</Application>'
        '</Applications></Package>',
        encoding="utf-8",
    )
    monkeypatch.setattr(
        start_menu,
        "_load_package_roots",
        lambda: {"fake.app_abc": tmp_path},
    )

    def resolve(root, logo):
        return root / logo.replace("\\", "/")

    monkeypatch.setattr(start_menu, "_resolve_uwp_logo", resolve)
    original_parse = start_menu._parse_uwp_manifest
    parsed = 0

    def count_parse(root):
        nonlocal parsed
        parsed += 1
        return original_parse(root)

    monkeypatch.setattr(start_menu, "_parse_uwp_manifest", count_parse)
    start_menu._cached_uwp_manifest.cache_clear()
    start_menu._uwp_icon_cache.clear()

    assert start_menu._uwp_icon("Fake.App_abc!First") == f"file:{first}"
    assert start_menu._uwp_icon("Fake.App_abc!Second") == f"file:{second}"
    assert parsed == 1


def test_manifest_read_failure_can_be_retried(monkeypatch, tmp_path):
    asset = tmp_path / "Logo.png"
    monkeypatch.setattr(
        start_menu,
        "_load_package_roots",
        lambda: {"fake.family": tmp_path},
    )
    monkeypatch.setattr(start_menu, "_resolve_uwp_logo", lambda _root, _logo: asset)
    start_menu._cached_uwp_manifest.cache_clear()
    start_menu._uwp_icon_cache.clear()

    assert start_menu._uwp_icon("Fake.Family!App") == ""

    asset.write_bytes(_png(44, 44))
    (tmp_path / "AppxManifest.xml").write_text(
        '<Package><Applications><Application Id="App">'
        '<VisualElements Square44x44Logo="Logo.png" />'
        '</Application></Applications></Package>',
        encoding="utf-8",
    )
    assert start_menu._uwp_icon("Fake.Family!App") == f"file:{asset}"


def test_uwp_icon_cache_is_bounded_and_refreshes_recent_entries(monkeypatch, tmp_path):
    asset = tmp_path / "Logo.png"
    asset.write_bytes(_png(44, 44))
    monkeypatch.setattr(
        start_menu,
        "_load_package_roots",
        lambda: {"fake.family": tmp_path},
    )
    monkeypatch.setattr(
        start_menu,
        "_cached_uwp_manifest",
        lambda _root: ({}, (("fallback", ("Logo.png",)),)),
    )
    monkeypatch.setattr(start_menu, "_resolve_uwp_logo", lambda _root, _logo: asset)
    start_menu._uwp_icon_cache.clear()

    first = "fake.family!app0"
    for index in range(start_menu._UWP_ICON_CACHE_LIMIT + 1):
        assert start_menu._uwp_icon(f"fake.family!app{index}") == f"file:{asset}"

    assert len(start_menu._uwp_icon_cache) == start_menu._UWP_ICON_CACHE_LIMIT
    assert first not in start_menu._uwp_icon_cache
    assert start_menu._uwp_icon(first) == f"file:{asset}"
    assert first in start_menu._uwp_icon_cache
    assert "fake.family!app1" not in start_menu._uwp_icon_cache
