"""状态页、顶栏一行、短表头、截断 -0、保证金阈值、告警进消息。"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.alarm_notices import panel_alarm_items
from ibkr_engine.analytics import cushion_level, cushion_threshold_phrase
from ibkr_engine.constants import DEFAULT_CUSHION_ORANGE, DEFAULT_CUSHION_RED, DEFAULT_CUSHION_YELLOW
from ibkr_engine.listfmt import trunc_parts
from ibkr_engine.models import Position
from ibkr_engine.web.app import create_app
from ibkr_engine.web.pages.lists import LIST_COLUMNS, trunc_html

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"


def test_top_bar_has_no_pills_and_does_not_wrap():
    html = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    js = (WEB / "static" / "dashboard.js").read_text(encoding="utf-8")
    header = html.split("<header", 1)[1].split("</header>", 1)[0]
    assert "合天" in header
    assert '{% include "fill_notices.html" %}' in header
    assert "pill" not in header
    assert "mode-badge" not in header
    assert "暂停" not in header
    assert "真实·可下单" not in html
    assert "真实账户只读" not in html
    assert 'href="#status"' in header
    assert 'href="#names"' not in header
    assert 'id="page-status"' in html
    top = css.split(".top {", 1)[1].split("}", 1)[0]
    tabs = css.split(".page-tabs {", 1)[1].split("}", 1)[0]
    nav = css.split(".page-nav {", 1)[1].split("}", 1)[0]
    assert "nowrap" in top and "flex-wrap: nowrap" in top
    assert "nowrap" in tabs and "flex-wrap: nowrap" in tabs
    assert "overflow-x: auto" in nav
    narrow = css.split("@media (max-width: 1100px)", 1)[1].split("}", 2)
    assert "flex-wrap: wrap" not in narrow[0]
    assert 'raw === "names"' in js or 'raw === "names"' in js
    assert "#help?s=names" in js


def test_short_headers_keep_full_names_for_hover_menu_and_csv():
    positions = {col["key"]: col for col in LIST_COLUMNS["positions"]}
    assert positions["unrealized_pnl"]["label"] == "盈亏"
    assert positions["unrealized_pnl"]["full"] == "未实现盈亏"
    assert positions["unrealized_pnl_pct"]["label"] == "盈亏%"
    assert positions["daily_pnl_pct"]["label"] == "日涨跌%"
    assert positions["daily_pnl_pct"]["full"] == "当日涨跌%"
    assert positions["cost_amount"]["label"] == "总成本"
    assert positions["cost_amount"]["full"] == "成本金额"
    options = {col["key"]: col for col in LIST_COLUMNS["options"]}
    assert "daily_pnl_pct" not in options
    assert options["contract"]["label"] == "合约"
    assert options["contract"]["full"] == "到期 / 行权 / 方向"
    orders = {col["key"]: col for col in LIST_COLUMNS["orders"]}
    assert orders["ib_order_id"]["label"] == "单号"
    assert orders["ib_order_id"]["full"] == "IB 单号"
    assert orders["match_zh"]["label"] == "草稿"
    drafts = [col["key"] for col in LIST_COLUMNS["drafts_done"]]
    assert drafts[drafts.index("symbol") + 1 : drafts.index("symbol") + 3] == ["side", "qty"]
    assert "side_qty" not in drafts
    picks = {col["key"]: col for col in LIST_COLUMNS["picks"]}
    assert picks["name_zh"]["label"] == "名称" and picks["name_zh"]["full"] == "公司名称"
    assert picks["headquarters_zh"]["full"] == "总部地址"
    assert picks["ceo_zh"]["label"] == "老板" and picks["ceo_zh"]["full"] == "CEO"
    assert picks["score"]["label"] == "流动性"
    names = {col["key"]: col for col in LIST_COLUMNS["names"]}
    assert names["en"]["label"] == "英文名" and names["en"]["full"] == "英文全名"
    js = (WEB / "static" / "list-table.js").read_text(encoding="utf-8")
    assert "csvHeaderName" in js
    assert "col.full || col.label" in js


def test_small_loss_truncates_to_plain_zero(engine, fake):
    assert trunc_parts(-0.4) == ("0", "-0.4", True)
    html = trunc_html(-0.4)
    assert ">0<" in html and "-0" not in html.split("title=", 1)[0]
    assert 'class="trunc"' in html and 'title="-0.4"' in html
    fake.set_positions(
        [Position("AAPL", 1, qty=1, market_value=10, unrealized_pnl=-0.4, sec_type="STK")]
    )
    engine.start()
    client = TestClient(create_app(engine))
    page = client.get("/").text
    pos = page[page.index('id="page-positions"') : page.index('id="page-orders"')]
    assert 'title="-0.4">0<' in pos
    cell = pos.split('data-k="unrealized_pnl"', 1)[1].split("</td>", 1)[0]
    assert "pnl-down" not in cell


def test_cushion_defaults_follow_five_percent_and_are_configurable():
    assert (DEFAULT_CUSHION_YELLOW, DEFAULT_CUSHION_ORANGE, DEFAULT_CUSHION_RED) == (0.05, 0.025, 0.0125)
    assert cushion_threshold_phrase(0.05, 0.025, 0.0125) == "Cushion 阈值黄 5% / 橙 2.5% / 红 1.25%"
    assert cushion_threshold_phrase(0.08, 0.04, 0.02) == "Cushion 阈值黄 8% / 橙 4% / 红 2%"
    assert cushion_level(0.05, DEFAULT_CUSHION_YELLOW, DEFAULT_CUSHION_ORANGE, DEFAULT_CUSHION_RED) == "yellow"
    assert cushion_level(0.06, DEFAULT_CUSHION_YELLOW, DEFAULT_CUSHION_ORANGE, DEFAULT_CUSHION_RED) == "ok"
    assert cushion_level(0.025, DEFAULT_CUSHION_YELLOW, DEFAULT_CUSHION_ORANGE, DEFAULT_CUSHION_RED) == "orange"
    assert cushion_level(0.0125, DEFAULT_CUSHION_YELLOW, DEFAULT_CUSHION_ORANGE, DEFAULT_CUSHION_RED) == "red"
    text = (ROOT / "defaults" / "engine.yaml").read_text(encoding="utf-8")
    assert "cushion_yellow: 0.05" in text
    assert "cushion_orange: 0.025" in text
    assert "cushion_red: 0.0125" in text


def test_dismissed_alarm_does_not_repop_until_it_happens_again(engine, fake):
    alarm = {"key": "err-1100", "code": 1100, "message": "与 IBKR 的连接丢失（1100）", "kind": "severe"}
    fake._stats["alarms"] = [alarm]
    payload = engine.fill_notice_payload()
    row = next(item for item in payload["notices"] if str(item["id"]).startswith("alarm:err-1100"))
    assert row["pinned"] is True
    assert payload["unread"] >= 1
    engine.clear_message(row["id"])
    gone = engine.fill_notice_payload()
    assert all(not str(item["id"]).startswith("alarm:err-1100") for item in gone["notices"])
    still = engine.fill_notice_payload()
    assert all(not str(item["id"]).startswith("alarm:err-1100") for item in still["notices"])
    fake._stats["alarms"] = []
    engine.fill_notice_payload()
    fake._stats["alarms"] = [alarm]
    again = engine.fill_notice_payload()
    back = [item for item in again["notices"] if str(item["id"]).startswith("alarm:err-1100")]
    assert len(back) == 1
    assert back[0]["read"] is False


def test_hint_354_is_not_a_hot_alarm_and_margin_is_severe():
    hints = panel_alarm_items(
        [{"key": "delayed-354", "code": 354, "message": "无实时权限，改延时", "kind": "hint"}],
        connected=True,
        saw_connection=True,
        severity="yellow",
        cushion=0.04,
        phrase="阈值",
    )
    kinds = {item["key"]: item["kind"] for item in hints}
    assert kinds["delayed-354"] == "hint"
    assert kinds["margin:yellow"] == "severe"
    down = panel_alarm_items([], connected=False, saw_connection=True, severity="ok", cushion=0.2, phrase="")
    assert down[0]["key"] == "connection:down" and down[0]["kind"] == "severe"
    cold = panel_alarm_items([], connected=False, saw_connection=False, severity="ok", cushion=None, phrase="")
    assert cold == []


def test_status_page_holds_pause_and_names_live_under_help(engine):
    engine.start()
    client = TestClient(create_app(engine))
    page = client.get("/").text
    header = page.split("<header", 1)[1].split("</header>", 1)[0]
    assert "pill" not in header
    status = page[page.index('id="page-status"') : page.index('id="page-help"')]
    assert "暂停运行" in status or "恢复运行" in status
    assert 'id="mode-badge"' in status
    assert 'id="status-readonly"' in status
    assert "真实·可下单" not in page
    help_names = page[page.index('id="help-names"') : page.index('id="stream-status"')]
    assert 'id="names-scroll"' in help_names
    assert 'data-list-toolbar="names"' in help_names
    columns = json.loads(page.split('id="list-columns">', 1)[1].split("</script>", 1)[0])
    pnl = next(col for col in columns["positions"]["catalog"] if col["key"] == "unrealized_pnl")
    assert pnl["label"] == "盈亏" and pnl["full"] == "未实现盈亏"
    pos = page[page.index('id="page-positions"') : page.index('id="page-orders"')]
    assert "更新于" not in pos
    assert 'id="positions-account-strip"' not in pos
