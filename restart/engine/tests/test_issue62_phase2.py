"""#62 阶段 2：持仓、期权、选股共用列配置，设置写在引擎数据目录。"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.list_layout import (
    default_layout,
    layout_path,
    load_layouts,
    normalize_layout,
    save_layout,
    visible_columns,
)
from ibkr_engine.web.app import create_app
from ibkr_engine.web.pages.lists import LIST_COLUMNS

ENGINE_ROOT = Path(__file__).resolve().parents[1]
LIST_JS = ENGINE_ROOT / "src" / "ibkr_engine" / "web" / "static" / "list-table.js"
WEB = ENGINE_ROOT / "src" / "ibkr_engine" / "web"


def test_defaults_hide_only_picks_english():
    picks = default_layout(LIST_COLUMNS["picks"])
    assert picks["hidden"] == ["name_en", "headquarters", "ceo_en", "day_range"]
    assert picks["order"] == [col["key"] for col in LIST_COLUMNS["picks"]]
    for page in ("positions", "options"):
        layout = default_layout(LIST_COLUMNS[page])
        if page == "positions":
            assert layout["hidden"] == ["delta", "gamma", "theta", "vega", "contract", "multiplier"]
        else:
            assert layout["hidden"] == []
        assert layout["order"] == [col["key"] for col in LIST_COLUMNS[page]]
    # 没存过 = 默认。显式 hidden 空数组 = 用户把英文列打开了。
    assert normalize_layout(LIST_COLUMNS["picks"], None)["hidden"] == picks["hidden"]
    shown = normalize_layout(LIST_COLUMNS["picks"], {"order": picks["order"], "hidden": []})
    assert shown["hidden"] == []
    assert len(visible_columns(LIST_COLUMNS["picks"], shown)) == 17


def test_normalize_drops_unknown_and_keeps_one_column():
    cols = LIST_COLUMNS["options"]
    keys = [col["key"] for col in cols]
    layout = normalize_layout(cols, {"order": ["nope", keys[1], keys[0]], "hidden": ["nope", keys[1]]})
    assert layout["order"][0] == keys[1]
    assert "nope" not in layout["order"] and "nope" not in layout["hidden"]
    assert keys[0] in layout["order"]
    blocked = normalize_layout(cols, {"order": keys, "hidden": keys})
    assert len(visible_columns(cols, blocked)) == 1


def test_save_roundtrip_and_page_uses_it(engine, tmp_path):
    engine.start()
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    assert client.put("/api/list-columns/orders", json={"order": [], "hidden": []}).status_code == 404
    keys = [col["key"] for col in LIST_COLUMNS["positions"]]
    order = [keys[1], keys[0], *keys[2:]]
    saved = client.put("/api/list-columns/positions", json={"order": order, "hidden": ["daily_pnl", "ghost"]})
    assert saved.status_code == 200
    body = saved.json()
    assert body["layout"]["hidden"] == ["daily_pnl"]
    assert [col["key"] for col in body["columns"]][:2] == [keys[1], keys[0]]
    disk = json.loads(layout_path(engine.cfg.data_dir).read_text(encoding="utf-8"))
    assert disk["positions"]["hidden"] == ["daily_pnl"]
    assert "panel-test-token" not in layout_path(engine.cfg.data_dir).read_text(encoding="utf-8")
    page = client.get("/").text
    table = page[page.index('id="positions-table"') : page.index("</table>", page.index('id="positions-table"'))]
    assert table.index('data-col="days_to_expiry"') < table.index('data-col="product"')
    assert 'data-label="当日盈亏"' not in table
    assert table.count('data-col="') == len(body["columns"])
    reset = client.post("/api/list-columns/positions/reset")
    assert reset.status_code == 200
    assert reset.json()["layout"]["hidden"] == ["delta", "gamma", "theta", "vega", "contract", "multiplier"]
    again = client.get("/").text
    pos = again[again.index('id="page-positions"') : again.index('id="page-orders"')]
    assert 'data-label="当日盈亏"' in pos
    assert load_layouts(layout_path(engine.cfg.data_dir))["positions"]["hidden"] == [
        "delta",
        "gamma",
        "theta",
        "vega",
        "contract",
        "multiplier",
    ]


def test_picks_default_page_and_shared_menu(engine):
    engine.start()
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    text = client.get("/picks").text
    assert text.count('id="column-config"') == 1
    assert "配置列" in text and "恢复默认" in text
    for page in ("positions", "picks"):
        assert f'data-column-config="{page}"' in text
    nav = text.split('<nav class="page-nav"', 1)[1].split("</nav>", 1)[0]
    assert "配置列" not in nav
    table = text[text.index('id="picks-table"') : text.index("</table>", text.index('id="picks-table"'))]
    assert table.count('data-col="') == 13
    assert 'data-label="名称"' in table and 'data-label="英文名"' not in table
    js = LIST_JS.read_text(encoding="utf-8")
    assert "contextmenu" in js and "data-column-reset" in js and "draggable" in js
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    block = css.split(".column-config {", 1)[1].split("table[data-list=\"positions\"]", 1)[0]
    import re

    sizes = [int(n) for n in re.findall(r"font-size:\s*(\d+)px", block)]
    assert sizes and min(sizes) >= 12
    assert 'input:not([type="checkbox"]):not([type="radio"])' in css
    assert "width: max-content" in block and "min-width: 280px" in block
    assert "max-width: min(90vw, 420px)" in block
    assert "color: var(--ink)" in block
    assert "white-space: nowrap" not in block
    assert "placeColumnMenu" in js and "maxHeight" in js


def test_group_row_follows_visible_order_in_js():
    script = r"""
const s = require(process.argv[1]);
const group = {
  symbol: "AAPL", display_name: "苹果", market_value: 10, cost_amount: 8,
  unrealized_pnl: 2, unrealized_pnl_pct: 0.25, daily_pnl: 1, weight_pct: 0.1,
  market_value_stale: false, daily_pnl_stale: false,
};
const cols = [
  { key: "qty", type: "qty", sort_type: "num", sort_key: "qty", align: "num" },
  { key: "product", type: "product", sort_type: "text", sort_key: "symbol" },
  { key: "market_value", type: "money", sort_type: "num", sort_key: "market_value" },
];
const html = s.buildGroupRow(cols, group, false);
const cells = html.split("<td").slice(1);
if (cells.length !== 3) { console.error("count " + cells.length); process.exit(1); }
if (cells[0].indexOf("AAPL") >= 0) { console.error("label in qty"); process.exit(1); }
if (cells[1].indexOf("AAPL") < 0) { console.error("label not on product"); process.exit(1); }
const hidden = [
  { key: "qty", type: "qty", sort_type: "num", sort_key: "qty", align: "num" },
  { key: "market_value", type: "money", sort_type: "num", sort_key: "market_value" },
];
const folded = s.buildGroupRow(hidden, group, true);
const foldedCells = folded.split("<td").slice(1);
if (foldedCells.length !== 2) process.exit(1);
if (foldedCells[0].indexOf("AAPL") < 0) { console.error("hidden product"); process.exit(1); }
const moved = s.moveVisible(["a", "h", "b", "c"], ["h"], "c", "b");
if (moved.join(",") !== "a,h,c,b") { console.error(moved.join(",")); process.exit(1); }
"""
    proc = subprocess.run(["node", "-e", script, str(LIST_JS)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout


def test_corrupt_file_falls_back(tmp_path: Path):
    path = tmp_path / "list_columns.json"
    path.write_text("{", encoding="utf-8")
    assert load_layouts(path) == {}
    save_layout(path, "picks", default_layout(LIST_COLUMNS["picks"]))
    assert load_layouts(path)["picks"]["hidden"] == ["name_en", "headquarters", "ceo_en", "day_range"]
