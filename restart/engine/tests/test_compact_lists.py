"""紧凑列表（峰哥 2026-10-04 20:14 / 20:15）：字号一律不改，只移走说明文字和多余的行。"""

from __future__ import annotations

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"
HTML = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
CSS = (WEB / "static" / "app.css").read_text(encoding="utf-8")
COMPACT = CSS.split("/* ---- 紧凑列表", 1)[1]


def _section(page: str) -> str:
    start = HTML.index(f'id="page-{page}"')
    nxt = HTML.find('<section class="page', start + 1)
    return HTML[start : nxt if nxt > 0 else len(HTML)]


def test_compact_css_does_not_touch_font_sizes_of_existing_elements():
    # 新增样式里只有说明页自己的小标题设了字号（和面板标题一样 13px）。
    sizes = re.findall(r"([^{}]+)\{[^}]*font-size:\s*([0-9.]+px)", COMPACT)
    for selector, size in sizes:
        assert ".help-section" in selector or ".help-link" in selector, selector
        assert size in {"12px", "13px"}
    assert "line-height" not in COMPACT


def test_nav_is_in_the_top_bar_and_has_help():
    top = HTML.split('<header class="top">', 1)[1].split("</header>", 1)[0]
    assert '<nav class="page-nav"' in top
    assert '<a href="#help" data-page="help">说明</a>' in top
    assert 'id="page-help"' in HTML


def test_list_pages_put_toolbar_in_the_title_row_and_drop_long_notes():
    for page in ("orders", "picks"):
        sec = _section(page)
        assert 'class="list-head"' in sec, page
    assert "{{ lists.toolbar_positions }}" in HTML.split('class="positions-head"', 1)[1].split("</div>\n      <div", 1)[0]
    moved = (
        "期权不再单独占一页",
        "统一承载「活动委托 / 历史归档 / 成交明细」",
        "交易默认预设统一在「状态 → 交易默认预设」管理",
        "只读。有中文名显示中文名",
        "顶部横幅在每一页都保留",
        "每天收盘后生成 Markdown",
        "下单开关关着，发不出订单",
    )
    help_sec = _section("help")
    for text in moved:
        assert text in help_sec, text
        assert HTML.count(text) == 1, text
    assert "picks-footnotes" not in HTML
    assert "<details>" not in _section("picks")


def test_picks_rows_are_single_line_and_options_contract_does_not_wrap():
    assert ".page-picks .picks-table { table-layout: fixed; }" in COMPACT
    assert ".page-picks .picks-row td { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }" in COMPACT
    assert '#positions-table td[data-k="contract"] { white-space: nowrap; }' in COMPACT
    lists = (WEB / "pages" / "lists.py").read_text(encoding="utf-8")
    assert '_plain_cell("headquarters", str(row.get("headquarters") or ""))' in lists  # 总部英文列悬停看全文
    assert 'class="product-name" title=' in lists


def test_greeks_summary_lives_in_the_toolbar_not_a_card():
    """#118：Greeks 汇总不再是表格上方的卡片，而是工具栏里一行不折行的紧凑内容。"""
    assert 'id="positions-greeks"' not in HTML
    assert "greeks-panel" not in HTML and "greeks-toggle" not in CSS
    assert ".toolbar-greeks {" in CSS
    block = CSS.split(".toolbar-greeks {", 1)[1].split("}", 1)[0]
    assert "white-space: nowrap" in block and "font-size: 12px" in block
    render = (WEB / "static" / "panel-render.js").read_text(encoding="utf-8")
    assert 'setHtml("positions-greeks", greeksToolbarInner(snap.greeks))' in render
    assert "greeks-block" not in render
