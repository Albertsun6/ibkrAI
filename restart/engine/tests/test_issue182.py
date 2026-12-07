"""#182：列、筛选、多图改回纯图标；详情栏去掉关闭、关注、进入；列表右侧恢复隐藏/显示。"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
HTML = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
DESK_JS = (WEB / "static" / "desk.js").read_text(encoding="utf-8")
STOCK_VIEW_JS = (WEB / "static" / "desk-stock-view.js").read_text(encoding="utf-8")
DESK_CSS = (WEB / "static" / "desk.css").read_text(encoding="utf-8")


def _slice(text: str, start: str, end: str) -> str:
    return text.split(start, 1)[1].split(end, 1)[0]


def _button(html: str, button_id: str) -> str:
    match = re.search(rf'<button\b[^>]*\bid="{button_id}"[^>]*>.*?</button>', html)
    assert match, button_id
    return match.group(0)


def test_column_filter_grid_are_icons_without_han_text():
    row = _slice(HTML, 'id="vList"', 'id="detail"')
    for button_id in ("btn-cols", "btn-filter", "btn-grid"):
        button = _button(row, button_id)
        assert "<svg" in button
        visible = re.sub(r"<[^>]+>", "", button)
        assert visible.strip() == ""
    assert ">列</button>" not in row
    assert ">筛选</button>" not in row
    assert ">多图</button>" not in row


def test_side_toggle_is_on_the_list_edge_and_the_stock_page():
    row = _slice(HTML, 'id="vList"', 'id="detail"')
    assert 'class="tools"' in row
    assert row.index('class="tools"') < row.index('id="desk-tablewrap"')
    assert "sidebtn" in row and "data-side" in row and 'data-tip="隐藏"' in row
    stock = _slice(HTML, 'id="vStock"', 'id="s-detail"')
    assert "sidebtn" in stock and "data-side" in stock
    assert 'id="tipx"' in HTML


def test_detail_head_drops_close_follow_and_enter():
    head = _slice(DESK_JS, "function renderDetail", "function sessionLine")
    assert 'data-act="close"' not in head
    assert "关闭" not in head
    assert 'data-act="fav"' not in head
    assert "关注" not in head
    assert "进入" not in head
    assert "今开" in STOCK_VIEW_JS
    assert "DeskDetail.tradeBarHtml" in DESK_JS
    assert "desk-ticket-slot" in DESK_JS


def test_side_toggle_follows_the_demo():
    toggle = _slice(DESK_JS, "function toggleSide", "function tipGap")
    assert "visibleRows()" in toggle
    assert 'saveJSON("desk.sideHidden", sideHidden)' in toggle
    assert 'loadJSON("desk.sideHidden", false)' in DESK_JS
    assert 'sideShown() ? "隐藏" : "显示"' in DESK_JS
    assert "setTimeout(function () { showTip(el); }, 150)" in DESK_JS
    assert "sideHidden" in _slice(STOCK_VIEW_JS, "function fillStockSide", "function renderStock")
    assert ".tipx" in DESK_CSS
    assert "--c-side-hover" in DESK_CSS
    top = _slice(HTML, 'class="topbar"', "</header>")
    assert "hetian-logo-dark.svg" in top
    assert "hetian-logo-light.svg" in top
    assert "hetian-mark.svg" in HTML
