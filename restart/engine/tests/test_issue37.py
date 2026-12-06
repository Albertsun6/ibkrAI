"""issue 37：统一列表、数量截断、合计、分组、名称对照、标题、白名单。"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.company_names import (
    clear_company_name_cache,
    display_company_name,
    load_company_names,
    parse_company_names,
)
from ibkr_engine.constants import ALLOWED_ECLIENT_METHODS
from ibkr_engine.ib.allowlist import MethodNotAllowed, assert_allowed
from ibkr_engine.ib.safe_client import OrderSubmitForbidden
from ibkr_engine.listfmt import cost_amount, format_money, format_qty_display, format_qty_full, is_fresh
from ibkr_engine.models import Position
from ibkr_engine.web.app import create_app
from ibkr_engine.web.pages.catalog import pages_of_kind
from ibkr_engine.web.pages.lists import group_by_underlying, sort_rows, totals_row

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "src" / "ibkr_engine" / "web" / "templates"
STATIC = ROOT / "src" / "ibkr_engine" / "web" / "static"
CODE_RE = re.compile(r"C0\d|[A-H]\d{2}")


def test_titles_have_no_function_codes():
    html = (TEMPLATES / "dashboard.html").read_text(encoding="utf-8")
    render = (STATIC / "panel-render.js").read_text(encoding="utf-8")
    for tag in ("h2", "h3"):
        for block in re.findall(rf"<{tag}[^>]*>(.*?)</{tag}>", html, flags=re.S):
            text = re.sub(r"<[^>]+>", "", block)
            assert CODE_RE.search(text) is None, text
    for old in ("持仓 C02", "E05", "D01", "D03", "B07", "B10", "G03", "H01", "G09", "A01", "E01"):
        assert old not in html
        assert old not in render


def test_page_kinds_cover_the_lists():
    kinds = {page.page_id: page.kind for page in pages_of_kind("list")}
    for page_id in ("positions", "orders", "drafts", "picks"):
        assert kinds[page_id] == "list"
    assert {page.page_id for page in pages_of_kind("summary")} == {"overview", "risk", "pacing", "status"}
    assert {page.page_id for page in pages_of_kind("chart")} == {"returns"}
    assert {page.page_id for page in pages_of_kind("doc")} == {"reports", "help"}


def test_qty_truncates_without_rounding_and_money_has_commas():
    assert format_qty_display(3.5761) == "3"
    assert format_qty_display(3023.909) == "3,023"
    assert format_qty_display(-1.9) == "-1"
    assert format_qty_full(3.5761) == "3.5761"
    assert format_money(32174.39) == "32,174.39"
    assert format_money(-265.52) == "-265.52"
    assert cost_amount(88.2, 3.5761) == pytest.approx(88.2 * 3.5761)
    # 期权 averageCost 已含乘数，成本只再乘数量。
    assert cost_amount(350, 1) == 350


def test_totals_stay_at_the_bottom_and_groups_sum():
    rows = [
        {"symbol": "TSLA", "sec_type": "STK", "market_value": 100, "unrealized_pnl": 5, "daily_pnl": 1, "weight_pct": 0.1, "display_name": "特斯拉公司"},
        {"symbol": "TSLA", "sec_type": "OPT", "market_value": 20, "unrealized_pnl": -2, "daily_pnl": -0.5, "weight_pct": 0.02, "display_name": "特斯拉公司"},
        {"symbol": "NOK", "sec_type": "STK", "market_value": 50, "unrealized_pnl": 3, "daily_pnl": None, "weight_pct": 0.05, "display_name": "诺基亚"},
    ]
    ordered = sort_rows(rows + [{"symbol": "合计", "is_total": True, "market_value": 0}], "market_value", "asc", "num")
    assert ordered[-1]["is_total"] is True
    assert [row["market_value"] for row in ordered[:-1]] == [20, 50, 100]
    groups = group_by_underlying(rows)
    tsla = next(group for group in groups if group["symbol"] == "TSLA")
    assert tsla["market_value"] == 120
    assert tsla["unrealized_pnl"] == 3
    assert tsla["daily_pnl"] == pytest.approx(0.5)
    assert tsla["weight_pct"] == pytest.approx(0.12)
    assert len(tsla["children"]) == 2
    total = totals_row(rows)
    assert total["market_value"] == 170
    assert total["unrealized_pnl"] == 6
    assert total["is_total"] is True


def test_company_name_formats_and_fallback(tmp_path):
    text = """
names:
  AAPL: 苹果
  SPCX:
    zh: 太空探索技术公司
    en: SpaceX
  ONLYEN:
    zh: ""
    en: Only English Ltd
"""
    table = parse_company_names(text)
    assert table["AAPL"].zh == "苹果"
    assert table["AAPL"].en == ""
    assert table["SPCX"].en == "SpaceX"
    assert display_company_name(table["AAPL"]) == "苹果"
    assert display_company_name(table["ONLYEN"]) == "Only English Ltd"
    assert display_company_name(table.get("NOPE")) == ""
    clear_company_name_cache()
    path = tmp_path / "names.yaml"
    path.write_text("names:\n  AAPL: 苹果\n", encoding="utf-8")
    first = load_company_names(path)
    # 缓存看 mtime：内容不变时第二次不再读盘。
    reads = {"n": 0}
    real = Path.read_text

    def wrapped(self, *args, **kwargs):
        if self == path:
            reads["n"] += 1
        return real(self, *args, **kwargs)

    from ibkr_engine import company_names as mod

    monkey = pytest.MonkeyPatch()
    monkey.setattr(Path, "read_text", wrapped)
    try:
        clear_company_name_cache()
        assert mod.cached_company_names(path)["AAPL"].zh == "苹果"
        assert mod.cached_company_names(path)["AAPL"].zh == "苹果"
        assert reads["n"] == 1
    finally:
        monkey.undo()
        clear_company_name_cache()
    assert first["AAPL"].zh == "苹果"


def test_official_names_and_pick_names_are_loaded():
    clear_company_name_cache()
    table = load_company_names(ROOT / "config" / "company_names_zh.yaml")
    assert table["NOK"].zh == "诺基亚"
    assert table["VWRA"].zh == "领航富时全球UCITS"
    assert table["INTC"].zh == "英特尔公司"
    assert table["TSLA"].zh == "特斯拉公司"
    assert table["IBKR"].zh == "盈透证券集团股份有限公司"
    assert table["SPCX"].zh == "太空探索技术公司"
    assert table["SPCX"].en == "SpaceX"
    picks = json.loads((ROOT / "config" / "stock_picks.json").read_text(encoding="utf-8"))
    # 规则名额原先 30 只。BE 改到电力组并写成「自选加入」后，规则名额剩 29 只，仍要和译名表一致。
    assert sum("自选加入" not in (s.get("reason") or "") for s in picks["stocks"]) == 29
    for stock in picks["stocks"]:
        entry = table[stock["symbol"]]
        # 没有公认中文名的（如 Lumentum、Nebius、CoreWeave）两边都留空，不编造。
        assert (entry.zh or "") == (stock["name_zh"] or "")
        assert entry.en
        assert entry.en in stock["name"]


def test_names_page_is_readonly_searchable(engine):
    engine.start()
    client = TestClient(create_app(engine))
    page = client.get("/")
    assert page.status_code == 200
    assert 'href="#picks"' in page.text
    assert 'href="#status"' in page.text
    assert 'href="#names"' not in page.text.split("</nav>", 1)[0]
    assert 'id="names-link"' not in page.text
    picks = client.get("/picks")
    assert picks.status_code == 200
    assert 'href="#picks"' in picks.text
    start = page.text.index('id="help-names"')
    chunk = page.text[start:page.text.index('id="stream-status"')]
    assert "名称对照" in chunk
    assert 'id="names-search"' in chunk
    assert "data-list-search" in chunk
    assert "sort-btn" in chunk
    assert "<form" not in chunk.lower()
    assert "盈透证券集团股份有限公司" in chunk
    assert "太空探索技术公司" in chunk
    assert "SpaceX" in chunk
    columns = json.loads(page.text.split('id="list-columns">', 1)[1].split("</script>", 1)[0])
    labels = [col["label"] for col in columns["positions"]["columns"]]
    assert labels[0] == "产品"
    assert "类型" not in labels
    assert "盈亏%" in labels
    assert "未实现盈亏百分比" not in labels


def test_positions_qty_tooltip_totals_badge_and_stale(engine, fake):
    now = datetime.now(timezone.utc)
    fake.set_positions(
        [
            Position(
                "IBKR",
                1,
                qty=3.5761,
                avg_cost=88.2,
                market_price=88.2,
                market_value=315.41,
                unrealized_pnl=-10.71,
                unrealized_pnl_pct=-0.033,
                weight_pct=0.0028,
                sec_type="STK",
            ),
            Position(
                "IBKR",
                2,
                qty=1,
                sec_type="OPT",
                expiry="2026-11-20",
                strike=90,
                right="PUT",
                multiplier=100,
                avg_cost=250,
                market_price=2.5,
                market_value=250,
            ),
            Position(
                "NOK",
                3,
                qty=3023.909,
                avg_cost=10.64,
                market_price=10.64,
                market_value=32174.39,
                unrealized_pnl=1125.45,
                weight_pct=0.2896,
                sec_type="STK",
                pnl_single_value=32180,
                pnl_single_at=now.isoformat(),
                daily_pnl=12.5,
            ),
        ]
    )
    engine.start()
    client = TestClient(create_app(engine))
    html = client.get("/").text
    pos = html[html.index('id="page-positions"') : html.index('id="page-orders"')]
    assert 'title="3.5761"' in pos
    assert ">3<" in pos
    assert 'title="3023.909"' in pos
    assert "3,023" in pos
    # #46：市值截断小数，被截断的悬停给精确值；32180 是精确数，不画虚线。
    assert ('title="32174.39">32,174<' in pos) or (">32,180<" in pos)
    assert "盈透证券集团股份有限公司" in pos
    assert "诺基亚" in pos
    assert 'class="opt-badge"' in pos
    assert 'data-option-symbol="IBKR"' in pos
    assert "合计" in pos
    assert 'class="list-total"' in pos
    assert "平铺" in pos and "按标的" in pos
    assert "更新于" not in pos
    assert "超额流动性" not in pos
    # 测试钟钉在周六：休市时市值和当日盈亏变灰，和断线一样。数字仍在，不改成横杠。
    # 没有每秒盈亏的 IBKR 也变灰。NOK 的每秒盈亏是新鲜的，休市仍然变灰，市值用 32180。
    assert "stale" in pos
    fresh_cut = pos.split("诺基亚", 1)[1]
    assert 'data-v="32180"' in fresh_cut
    assert "32,180" in fresh_cut
    assert "stale" in fresh_cut
    assert is_fresh(now.isoformat(), now=now) is True
    assert is_fresh((now - timedelta(minutes=6)).isoformat(), now=now) is False


def test_allowlist_permits_pnl_single_and_still_blocks_orders():
    assert "reqPnLSingle" in ALLOWED_ECLIENT_METHODS
    assert "cancelPnLSingle" in ALLOWED_ECLIENT_METHODS
    assert_allowed("reqPnLSingle")
    assert_allowed("cancelPnLSingle")
    for name in ("placeOrder", "cancelOrder", "reqGlobalCancel"):
        with pytest.raises(OrderSubmitForbidden):
            assert_allowed(name)
    with pytest.raises((OrderSubmitForbidden, MethodNotAllowed)):
        assert_allowed("exerciseOptions")
