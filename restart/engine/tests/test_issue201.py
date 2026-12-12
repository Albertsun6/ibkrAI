"""#201：并行个股接口在没有行情行时不 500；详情和列表样式按期望值。

顶栏「退出」不压住「AI」、顶栏不放「真实 / 只写草稿」是 #198 已经做的，这里只锁住，不改回去。
状态页的「真实」标签仍在。列表字号仍是 14px。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
CSS = (WEB / "static" / "desk.css").read_text(encoding="utf-8")
TOKENS = (WEB / "static" / "desk-tokens.css").read_text(encoding="utf-8")
HTML = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")


def _block(selector: str) -> str:
    needle = selector + " {"
    assert needle in CSS, selector
    return CSS.split(needle, 1)[1].split("}", 1)[0]


def _topbar() -> str:
    return HTML.split('<div class="topbar">', 1)[1].split("<header", 1)[0]


def test_parallel_stock_api_without_quote_row_is_not_500(engine, fake):
    fake.set_quotes([])
    fake.fail_next_connect()
    engine.start()
    assert engine.broker.is_connected() is False
    assert engine.broker.quotes() == []
    app = create_app(engine)
    symbols = ["TSM", "MU", "SNDK", "AMD", "AMAT", "NVDA"]

    def hit(index: int):
        symbol = symbols[index % len(symbols)]
        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.get(f"/api/stock/{symbol}")
        try:
            body = response.json()
        except Exception:
            body = {"raw": response.text[:400]}
        return response.status_code, symbol, body

    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(hit, range(32)))

    assert rows
    for code, symbol, body in rows:
        assert code == 200, (symbol, code, body)
        assert body["ok"] is True
        assert body["symbol"] == symbol
        assert body["connected"] is False
        quote = body["quote"]
        assert quote["status"] == "none"
        assert quote["last"] is None
        assert "quote" in body and "chart" in body


def test_topbar_padding_and_issue198_labels_stay():
    top = _block(".topbar")
    assert "padding: 0 8px" in top
    assert "88px" not in top
    assert "gap: 4px" in top
    bar = _topbar()
    assert "只写草稿" not in bar
    assert "真实" not in bar
    assert "mode-banner" not in bar
    assert "draft-badge" not in bar
    status = HTML.split('id="page-status"', 1)[1].split('id="page-help"', 1)[0]
    assert 'id="mode-badge"' in status
    assert "mode-banner" in status


def test_quote_grid_is_eight_columns_with_4px_gap():
    grid = _block(".qg-lb")
    assert "grid-template-columns: minmax(0, auto) minmax(0, 1fr) minmax(0, auto) minmax(0, 1fr)" in grid
    assert "column-gap: 6px" in grid
    assert "repeat(4, max-content" not in grid


def test_price_change_letter_and_depth_metrics():
    price = _block(".desk-app .dp .px")
    assert "font-size: var(--fs-price)" in price
    assert "line-height: 36px" in price
    assert "letter-spacing: -0.5px" in price
    change = _block(".desk-app .dp .ch")
    assert "font-size: var(--fs-base)" in change
    assert "font-weight: var(--fw-semibold)" in change
    assert "line-height: 17px" in change
    assert "--fs-base: 14px" in TOKENS
    assert "--fw-semibold: 600" in TOKENS
    cells = _block("#desk-tbl th,\n#desk-tbl td")
    assert "font-size: var(--fs-base)" in cells
    letter = _block(".lg")
    assert "width: 22px" in letter
    assert "font-size: var(--fs-sm)" in letter
    assert "font-weight: 700" in letter
    depth = _block(".lv, .tk")
    assert "height: var(--book-row-h)" in depth
    assert "font-size: var(--fs-detail)" in depth
    assert "--book-row-h: 22px" in TOKENS
    assert "--fs-detail: 12px" in TOKENS
    mini = _block(".mini")
    assert "height: 92px" in mini
    assert "min-height: 92px" in mini
    head = _block(".gh")
    assert "height: 20px" in head
    assert "align-items: baseline" in head
    bar = _block(".gbar")
    assert "height: 30px" in bar
    cells_grid = _block(".grid")
    assert "gap: 1px" in cells_grid
    card = _block(".gc")
    assert "border-radius: 0" in card


def test_flash_colors_duration_and_selected_row_bottom_edge():
    assert "animation: desk-flash-up 0.9s linear" in CSS
    assert "animation: desk-flash-down 0.9s linear" in CSS
    up = CSS.split("@keyframes desk-flash-up", 1)[1].split("@keyframes desk-flash-down", 1)[0]
    down = CSS.split("@keyframes desk-flash-down", 1)[1].split("}", 1)[0]
    assert "var(--c-flash-up)" in up
    assert "var(--c-flash-down)" in down
    assert "color-mix" not in up
    assert "color-mix" not in down
    assert "0.6s" not in CSS.split(".td-flash-up", 1)[1].split(".td-flash-down", 1)[0]
    light = TOKENS.split("html[data-theme=\"dark\"]", 1)[0]
    assert "--c-flash-up: #DDF5F3" in light
    assert "--c-flash-down: #FEE3EB" in light
    selected = _block(".qt tbody tr.sel td")
    assert "inset 0 -1px 0 var(--c-active-line)" in selected
    assert "inset 0 1px 0" not in selected
    assert "--c-active-line: #17BDBD" in TOKENS


def test_books_search_drops_leaked_padding_and_radius():
    box = _block("#desk-q,\n#books-q,\n#cmdq,\n#ai-q")
    assert "padding: 0" in box
    assert "border-radius: 0" in box
    assert "border-radius: 8px" not in box
    assert "padding: 8px 10px" not in box
    assert 'id="books-q"' in HTML
