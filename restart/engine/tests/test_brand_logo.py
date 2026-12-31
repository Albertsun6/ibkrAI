"""合天 logo 接入面板（#110，峰哥 2026-10-05 选定 B 方案）。

定稿规范见 restart/brand/README.md；面板用的 SVG 复制在 web/static/brand/（部署只拷 restart/engine）。
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]  # restart/engine
BRAND_SRC = ROOT.parent / "brand"  # restart/brand（源文件）
WEB = ROOT / "src" / "ibkr_engine" / "web"
STATIC_BRAND = WEB / "static" / "brand"
PANEL_SVGS = [
    "hetian-icon-16.svg",
    "hetian-icon-32-dark.svg",
    "hetian-icon-32-light.svg",
    "hetian-logo-dark.svg",
    "hetian-logo-light.svg",
]
FAVICON = '<link rel="icon" type="image/svg+xml" href="/static/brand/hetian-icon-16.svg">'


def test_dashboard_has_favicon_and_top_bar_logo(engine):
    engine.start()
    client = TestClient(create_app(engine))
    html = client.get("/").text
    assert FAVICON in html
    brand = re.search(r'<div class="brand">(.*?)</div>\s*</div>', html, re.S)
    assert brand, "顶栏 .brand 没找到"
    block = brand.group(1)
    # #120：顶栏放大到 32px，改用带细节的完整版 logo（小图标版只给 16/32px 的 favicon 一类场景）。
    assert re.search(r'<img class="brand-logo brand-logo-dark" src="/static/brand/hetian-logo-dark.svg" width="32" height="32"', block)
    assert re.search(r'<img class="brand-logo brand-logo-light" src="/static/brand/hetian-logo-light.svg" width="32" height="32"', block)
    assert "hetian-icon-32" not in block
    # logo 在「合天」左边
    assert block.index("hetian-logo-dark.svg") < block.index("<strong>合天</strong>")


@pytest.mark.parametrize("name", ["dashboard", "report", "reports"])
def test_every_page_template_has_favicon(name):
    html = (WEB / "templates" / f"{name}.html").read_text(encoding="utf-8")
    assert html.count(FAVICON) == 1
    assert html.index(FAVICON) < html.index("</head>")


@pytest.mark.parametrize("name", PANEL_SVGS)
def test_brand_svg_served_without_login(engine, name):
    client = TestClient(create_app(engine))
    r = client.get(f"/static/brand/{name}")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/svg+xml")
    assert r.text.lstrip().startswith("<svg")


@pytest.mark.parametrize("name", PANEL_SVGS)
def test_panel_svg_matches_brand_source(name):
    """面板里的副本必须和 restart/brand/ 定稿一致；改了定稿要同步过来。"""
    src = BRAND_SRC / name
    if not src.exists():
        pytest.skip("部署机只有 restart/engine，没有 restart/brand")
    assert (STATIC_BRAND / name).read_bytes() == src.read_bytes()


def test_logo_css_sizes_and_brand_font_unchanged():
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    assert ".brand-logo { display: block; flex: 0 0 auto; width: 32px; height: 32px; }" in css
    assert ".login-brand" not in css
    assert ".login-card" not in css
    # 「合天」字号不变
    assert ".panel-body .brand strong { font-size: 14px; letter-spacing: 0.04em; }" in css


def test_favicon_still_the_16px_icon():
    for name in ("dashboard", "report", "reports"):
        html = (WEB / "templates" / f"{name}.html").read_text(encoding="utf-8")
        assert FAVICON in html


def test_theme_css_switches_logo():
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    assert ".brand-logo-light { display: none; }" in css
    assert 'html[data-theme="light"] .brand-logo-dark { display: none; }' in css
    assert 'html[data-theme="light"] .brand-logo-light { display: block; }' in css


def test_brand_svgs_packaged():
    toml = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"web/static/brand/*"' in toml


def test_font_is_bundled_and_served_without_login(engine):
    """数字和英文的字体跟着合天走，不靠外网；安装包也要带上。"""
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    name = re.search(r'url\("(fonts/[^"]+)"\)', css).group(1)
    res = TestClient(create_app(engine)).get(f"/static/{name}")
    assert res.status_code == 200 and res.content[:4] == b"wOF2"
    assert (WEB / "static" / "fonts" / "Inter-LICENSE.txt").exists()
    assert '"web/static/fonts/*"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
