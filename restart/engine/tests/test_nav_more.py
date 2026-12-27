"""顶栏收纳和方案 A 配色（#145，峰哥 2026-10-05）。

挂单草稿、AI 草稿仍留在顶栏（成交和下单之间），不进「更多」。
"""

from __future__ import annotations

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"
HTML = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
JS = (WEB / "static" / "dashboard.js").read_text(encoding="utf-8")
CSS = (WEB / "static" / "app.css").read_text(encoding="utf-8")

TOP = [
    "overview",
    "positions",
    "orders",
    "fills",
    "news",
    "picks",
    "follow",
]
MORE = ["reports", "returns", "risk", "pacing", "status", "status", "help"]  # 第二个 status 是「提建议 / 报问题」
MORE_LABEL = {
    "reports": "日报",
    "returns": "收益曲线",
    "risk": "保证金提醒",
    "pacing": "出站节奏",
    "status": "状态",
    "help": "说明",
}


def _nav() -> str:
    return HTML.split('<nav class="page-nav"', 1)[1].split("</nav>", 1)[0]


def _block(text: str, start: str) -> str:
    return text.split(start, 1)[1].split("}", 1)[0]


def test_top_tabs_stay_and_more_menu_holds_the_rest():
    nav = _nav()
    tabs = nav.split('<ol class="page-tabs">', 1)[1].split("</ol>", 1)[0]
    panel = nav.split('id="nav-more-panel"', 1)[1].split("</div>", 1)[0]
    assert re.findall(r'href="#([^"]+)"', tabs) == TOP
    assert re.findall(r'href="#([^"]+)"', panel) == MORE
    for page, label in MORE_LABEL.items():
        assert f'<a href="#{page}" data-page="{page}">{label}</a>' in panel
    assert 'id="nav-more-btn"' in nav
    assert 'id="nav-more-label">更多</span>' in nav
    assert "<p" not in panel
    assert "aria-haspopup=\"true\"" in nav
    # 菜单里只有入口，没有说明文字。
    assert "旧链接" not in panel
    assert "帮助" not in panel


def test_more_pages_keep_hash_routes_and_highlight_the_menu():
    pages = re.findall(r'"([a-z0-9_-]+)"', JS.split("const PAGES = [", 1)[1].split("];", 1)[0])
    for page in TOP + MORE:
        assert page in pages
        assert f'id="page-{page}"' in HTML
    assert 'id="page-place"' not in HTML
    assert 'id="page-drafts"' not in HTML
    assert 'id="page-ai-drafts"' not in HTML
    assert 'id="btn-quick-order"' not in HTML
    assert "MORE_LABEL" in JS
    assert 'label.textContent = name ? "更多 · " + name : "更多"' in JS
    assert "setMoreOpen" in JS
    assert "location.hash" in JS
    assert 'querySelectorAll(".page-nav a[data-page], #nav-more-panel a[data-page]")' in JS


def test_tools_stay_outside_the_page_menu():
    header = HTML.split("<header", 1)[1].split("</header>", 1)[0]
    nav = _nav()
    notices = (WEB / "templates" / "fill_notices.html").read_text(encoding="utf-8")
    assert '{% include "fill_notices.html" %}' in header
    assert 'id="theme-toggle"' in notices and 'id="fill-notices-bell"' in notices
    assert 'id="theme-toggle"' not in nav and 'id="fill-notices-bell"' not in nav
    assert "session_badge" in header and "session_badge" not in nav


def test_scheme_a_brand_cyan_is_nav_only():
    root = _block(CSS, ":root {")
    light = _block(CSS, 'html[data-theme="light"] {')
    assert "--brand: #2BA8C8;" in root
    assert "--top-bg: #090e14;" in root
    assert "--gold: #d4b36a;" in root
    assert "--bg: #0e141b;" in root
    assert "--bg-2: #15202b;" in root
    assert "--brand: #168AA8;" in light
    assert "--top-bg: #e6eef6;" in light
    assert "--gold: #8a5a12;" in light
    assert "--bg: #f4f7fb;" in light
    top = _block(CSS, ".top {")
    assert "background: var(--top-bg)" in top
    active = _block(CSS, ".page-tabs a.is-active,")
    assert "var(--brand)" in active
    assert "var(--gold)" not in active
    badge = _block(CSS, ".fill-notices-badge {")
    assert "background: var(--gold)" in badge
    # 内容区链接仍用金色，不改成品牌青。
    assert "a { color: var(--gold); }" in CSS
