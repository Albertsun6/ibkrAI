"""去掉整页翻页按钮后，顶部导航仍能到达全部页面（峰哥 2026-10-04 20:11）。"""

from __future__ import annotations

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"
HTML = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
JS = (WEB / "static" / "dashboard.js").read_text(encoding="utf-8")
CSS = (WEB / "static" / "app.css").read_text(encoding="utf-8")


def _pages() -> list[str]:
    block = JS.split("const PAGES = [", 1)[1].split("];", 1)[0]
    return re.findall(r'"([a-z0-9_-]+)"', block)


def test_every_hash_page_has_a_top_nav_link_and_section():
    pages = _pages()
    assert len(pages) == 13  # 去草稿化：期权并入持仓，草稿/下单统一收口到全生命周期订单与 Shift+T 全局抽屉
    nav = HTML.split('<nav class="page-nav"', 1)[1].split("</nav>", 1)[0]
    for page in pages:
        assert f'<a href="#{page}" data-page="{page}">' in nav, page
        assert f'id="page-{page}"' in HTML, page
    assert "hashchange" in JS


def test_page_pager_and_arrow_keys_are_gone():
    for text in ("上一页", "下一页", "page-indicator", "data-page-dir", "page-step", "page-meta"):
        assert text not in HTML, text
        assert text not in CSS, text
    for text in ("ArrowLeft", "ArrowRight", "data-page-dir", "function go("):
        assert text not in JS, text


def test_table_row_pager_is_kept():
    # 表格内「上页 / 下页」（出站节奏表、日报表）不是整页翻页，保留。
    assert "table-pager" in JS
    assert "paged-table" in HTML
