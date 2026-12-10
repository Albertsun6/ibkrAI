from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.models import AccountPnL, ObservedExecution, ObservedOrder, Position
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "src" / "ibkr_engine" / "web" / "templates"
STATIC = ROOT / "src" / "ibkr_engine" / "web" / "static"

PAGES = (
    "overview",
    "positions",
    "orders",
    "fills",
    "risk",
    "pacing",
    "returns",
    "reports",
    "picks",
    "status",
)


def _client(engine) -> TestClient:
    engine.start()
    engine.tick()
    return TestClient(create_app(engine))


def test_no_login_page_left():
    assert not (TEMPLATES / "login.html").exists()
    for path in list(TEMPLATES.glob("*.html")) + list(STATIC.rglob("*.js")):
        text = path.read_text(encoding="utf-8")
        assert 'action="/login"' not in text
        assert 'href="/login"' not in text
        assert "location.href = \"/login\"" not in text


def test_dashboard_has_nine_hash_pages_and_controls():
    html = (TEMPLATES / "dashboard.html").read_text(encoding="utf-8")
    js = (STATIC / "dashboard.js").read_text(encoding="utf-8")
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    for page in PAGES:
        assert f'id="page-{page}"' in html
        assert f'href="#{page}"' in html
        assert f'data-page="{page}"' in html
    # 整页翻页按钮和页码已去掉（峰哥 2026-10-04 20:11），切页只走顶部导航。
    assert "上一页" not in html
    assert "下一页" not in html
    assert 'id="page-indicator"' not in html
    assert "data-page-dir" not in html
    assert 'name="token"' not in html
    assert 'action="/actions/submit"' not in html
    assert "ArrowLeft" not in js
    assert "ArrowRight" not in js
    assert "data-page-dir" not in js
    assert "location.hash" in js
    assert "location.reload" not in js
    assert "PanelPages" in js
    assert "sessionStorage" in js
    assert "panel-live.js" in html
    assert "panel-render.js" in html
    assert 'id="stream-status"' in html
    assert "paged-table" in html
    assert "data-page-size" in html
    assert "table-pager" in js
    assert "overflow: hidden" in css
    assert "page-nav" in css
    assert "panel-body" in css


def test_dashboard_keeps_existing_fields():
    html = (TEMPLATES / "dashboard.html").read_text(encoding="utf-8")
    for needle in (
        "<h3>净值</h3>",
        "<h3>当日盈亏</h3>",
        "<h3>超额流动性</h3>",
        "<h3>保证金</h3>",
        "IB 出站节奏",
        "Greeks 汇总",
        "<h2>挂单</h2>",
        "<h2>成交</h2>",
        "统一承载「活动委托 / 历史归档 / 成交明细」",
        "<h2>本地日报</h2>",
        "<h2>Flex</h2>",
        "<h2>净值曲线 · 历史盈亏 · 风险</h2>",
        "cushion_thresholds.phrase",
        "positions-scroll",
        "待峰哥确认",
        "infobar",
    ):
        assert needle in html, needle


def test_pacing_widget_lives_on_its_own_page_not_overview():
    html = (TEMPLATES / "dashboard.html").read_text(encoding="utf-8")
    js = (STATIC / "dashboard.js").read_text(encoding="utf-8")
    render = (STATIC / "panel-render.js").read_text(encoding="utf-8")
    overview = html.split('id="page-overview"', 1)[1].split('id="page-positions"', 1)[0]
    assert "IB 出站节奏" not in overview
    assert "pacing-summary" not in overview
    pacing = html.split('id="page-pacing"', 1)[1].split('id="page-returns"', 1)[0]
    assert "<h2>IB 出站节奏</h2>" in pacing
    assert 'id="pacing-summary"' in pacing
    assert 'id="pacing-body"' in pacing
    assert 'id="pacing-table"' in pacing
    assert 'data-page-size="8"' in pacing
    nav = html.split('<nav class="page-nav"', 1)[1].split("</nav>", 1)[0]
    assert '<a href="#pacing" data-page="pacing">出站节奏</a>' in nav
    assert '"pacing"' in js.split("const PAGES = [", 1)[1].split("];", 1)[0]
    # 刷新仍走原来的 renderPacing，不改计数口径。
    assert "function renderPacing(snap)" in render
    assert "renderPacing(snap);" in render


def test_paged_dashboard_renders_and_serves_js(engine):
    client = _client(engine)
    page = client.get("/")
    assert page.status_code == 200
    assert "page-nav" in page.text
    assert 'id="page-overview"' in page.text
    assert 'id="page-returns"' in page.text
    assert 'id="page-reports"' in page.text
    assert "<h3>净值</h3>" in page.text
    assert "<h2>成交</h2>" in page.text
    assert 'id="page-fills"' in page.text
    assert 'id="theme-toggle"' in page.text
    assert 'id="fills-theme-light"' not in page.text
    assert "<h2>Flex</h2>" in page.text
    assert "/static/dashboard.js" in page.text
    assert "/static/panel-live.js" in page.text
    js = client.get("/static/dashboard.js")
    assert js.status_code == 200
    assert "ArrowLeft" not in js.text
    assert b"location.reload" not in js.content
    live = client.get("/static/panel-live.js")
    assert live.status_code == 200
    assert "EventSource" in live.text


def test_hash_and_still_query_do_not_break_dashboard(engine):
    client = _client(engine)
    for suffix in ("#returns", "#orders", "?still=1#risk"):
        page = client.get("/" + suffix.replace("#", "", 1) if suffix.startswith("?") else "/")
        assert page.status_code == 200
        assert "账户概览" in page.text
    still = client.get("/?still=1")
    assert still.status_code == 200
    assert 'data-refresh-ms="0"' in still.text
    assert "panel-live.js" in still.text
    assert "location.reload" not in still.text


def test_table_inner_paging_needed_when_many_executions(engine, fake, clock):
    for i in range(14):
        fake.inject_execution(
            ObservedExecution(
                f"ex-page-{i}",
                100 + i,
                "AAPL",
                "BOT",
                1,
                190.0 + i,
                time=datetime(2026, 10, 2, 15, 0, tzinfo=ZoneInfo("America/New_York")),
            )
        )
    client = _client(engine)
    page = client.get("/")
    assert page.status_code == 200
    assert "ex-page-0" in page.text
    assert "ex-page-13" in page.text
    assert 'id="executions-table"' in page.text
    assert 'data-list="executions"' in page.text
    assert 'id="executions-scroll"' in page.text


def test_positions_and_options_are_split_in_markup(engine, fake):
    fake.set_positions(
        [
            Position("AAPL", 265598, qty=10, market_price=190, market_value=1900, sec_type="STK"),
            Position(
                "AAPL",
                99,
                qty=2,
                sec_type="OPT",
                expiry="2026-10-16",
                strike=180,
                right="CALL",
                multiplier=100,
                market_price=3.5,
                market_value=700,
                local_symbol="AAPL  261016C00180000",
            ),
        ]
    )
    client = _client(engine)
    html = client.get("/").text
    pos_html = html[html.index('id="page-positions"') : html.index('id="page-orders"')]
    assert "AAPL" in pos_html
    assert "261016C00180000" in pos_html
    assert 'id="page-options"' not in html
    assert 'href="#options"' not in html.split("</nav>", 1)[0]


def seed_demo_snapshot(engine, fake, clock) -> None:
    """给截图用的示例数据。账户号只用占位 U00000000。"""
    fake.set_pnl(
        AccountPnL(
            daily_pnl=1842.55,
            unrealized_pnl=2260.0,
            realized_pnl=410.0,
            net_liquidation=252_430.18,
            excess_liquidity=41_200.0,
            init_margin=18_500.0,
            maint_margin=14_200.0,
            cushion=0.082,
            highest_severity="Yellow",
            updated_at=clock.now_utc().isoformat(),
        )
    )
    fake.set_positions(
        [
            Position("AAPL", 265598, qty=40, avg_cost=180, market_price=190.2, market_value=7608, unrealized_pnl=408, weight_pct=0.030, unrealized_pnl_pct=0.056),
            Position("MSFT", 272093, qty=20, avg_cost=400, market_price=428.1, market_value=8562, unrealized_pnl=562, weight_pct=0.034, unrealized_pnl_pct=0.070),
            Position("NVDA", 4815747, qty=15, avg_cost=110, market_price=124.4, market_value=1866, unrealized_pnl=216, weight_pct=0.007, unrealized_pnl_pct=0.131),
            Position("SPY", 756733, qty=30, avg_cost=510, market_price=524.8, market_value=15744, unrealized_pnl=444, weight_pct=0.062, unrealized_pnl_pct=0.029),
            Position("TLT", 15547841, qty=50, avg_cost=88, market_price=86.2, market_value=4310, unrealized_pnl=-90, weight_pct=0.017, unrealized_pnl_pct=-0.020),
            Position("XLE", 4215309, qty=40, avg_cost=90, market_price=93.5, market_value=3740, unrealized_pnl=140, weight_pct=0.015, unrealized_pnl_pct=0.039),
            Position(
                "AAPL",
                101,
                qty=2,
                sec_type="OPT",
                expiry="2026-10-16",
                strike=190,
                right="CALL",
                multiplier=100,
                market_price=4.10,
                market_value=820,
                unrealized_pnl=120,
                local_symbol="AAPL  261016C00190000",
                weight_pct=0.003,
                delta=0.42,
                gamma=0.03,
                theta=-0.08,
                vega=0.12,
            ),
            Position(
                "SPY",
                102,
                qty=-1,
                sec_type="OPT",
                expiry="2026-10-16",
                strike=530,
                right="CALL",
                multiplier=100,
                market_price=3.20,
                market_value=-320,
                unrealized_pnl=40,
                local_symbol="SPY   261016C00530000",
                weight_pct=-0.001,
                delta=0.28,
                gamma=0.02,
                theta=-0.05,
                vega=0.09,
            ),
        ]
    )
    fake.inject_open_order(ObservedOrder(4101, "AAPL", "BUY", 10, 0, 10, 188.5, "Submitted"))
    fake.inject_open_order(ObservedOrder(4102, "MSFT", "SELL", 5, 0, 5, 430.0, "Submitted"))
    fake.inject_open_order(ObservedOrder(4103, "SPY", "BUY", 8, 2, 6, 522.0, "PreSubmitted"))
    now = clock.now_utc()
    # 夹具时钟是周六美东中午。成交落在上一个交易日（周五），成交页才看得到。
    session_fill = datetime(2026, 10, 2, 15, 0, tzinfo=ZoneInfo("America/New_York"))
    for i, sym in enumerate(["AAPL", "MSFT", "SPY", "NVDA", "TLT", "XLE", "AAPL", "SPY", "MSFT", "NVDA", "TLT", "AAPL"]):
        fake.inject_execution(
            ObservedExecution(
                f"ex-demo-{i:02d}",
                5000 + i,
                sym,
                "BOT" if i % 2 == 0 else "SLD",
                2 + i % 3,
                100 + i,
                time=session_fill,
            )
        )
    fake._stats["per_method_total"] = {
        "reqMktData": 28,
        "reqAccountSummary": 2,
        "reqPnL": 1,
        "reqAllOpenOrders": 3,
        "reqExecutions": 3,
    }
    fake._stats["per_method_last_minute"] = {"reqMktData": 2, "reqPnL": 0}
    fake._stats["msgs_last_second"] = 4
    fake._stats["msgs_last_minute"] = 22
    fake._stats["alarms"] = [{"key": "farm", "message": "示例：行情农场延迟（截图用，不是实盘告警）"}]
    start = date(2026, 1, 5)
    nav = 230_000.0
    rows = []
    for i in range(80):
        day = start + timedelta(days=i)
        if day.weekday() >= 5:
            continue
        nav = nav * (1.0 + (0.004 if i % 7 else -0.006) + (0.001 if i % 3 == 0 else 0))
        rows.append((day.isoformat(), round(nav, 2)))
    engine.store.merge_flex_nav(rows, [("2026-03-16", 5000.0)])
    engine.store.set_meta("flex.last_result", "ok")
    engine.store.set_meta("flex.last_ok_at", now.isoformat())
    engine.store.set_meta("flex.coverage_from", rows[0][0])
    engine.store.set_meta("flex.coverage_to", rows[-1][0])
    engine.store.set_meta("flex.nav_count", str(len(rows)))
    for offset in range(12):
        day = (date(2026, 10, 3) - timedelta(days=offset)).isoformat()
        engine.store.save_daily_report(day, f"# 日报 {day}\n示例，不会自动发送。")


def test_demo_seed_renders_all_pages(engine, fake, clock):
    seed_demo_snapshot(engine, fake, clock)
    client = _client(engine)
    html = client.get("/").text
    assert "252430.18" in html
    assert "AAPL  261016C00190000" in html
    assert "ex-demo-11" in html
    assert "示例：行情农场延迟" in html
    assert "2026-10-03" in html
    assert "<h2>Flex</h2>" in html
