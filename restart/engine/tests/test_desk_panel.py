"""新面板骨架和详情栏（#171）。旧交易顶栏不再显示，巡检页从左侧「报告」进。"""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import unquote

from fastapi.testclient import TestClient

from ibkr_engine.web.app import create_app
from ibkr_engine.web.desk_boot import desk_boot

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
HTML = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
DESK_JS = (WEB / "static" / "desk.js").read_text(encoding="utf-8")
DESK_CMD = (WEB / "static" / "desk-cmd.js").read_text(encoding="utf-8")
DESK_STOCK_VIEW = (WEB / "static" / "desk-stock-view.js").read_text(encoding="utf-8")
DESK_PICKS_DATA = (WEB / "static" / "desk-picks-data.js").read_text(encoding="utf-8")
DESK_LOGOS = (WEB / "static" / "desk-logos.js").read_text(encoding="utf-8")
DESK_CHART_CFG = (WEB / "static" / "desk-chart-config.js").read_text(encoding="utf-8")
DESK_CHART = (WEB / "static" / "desk-chart.js").read_text(encoding="utf-8")
DESK_ANALYSIS = (WEB / "static" / "desk-analysis.js").read_text(encoding="utf-8")
DESK_GRID = (WEB / "static" / "desk-grid.js").read_text(encoding="utf-8")
DESK_ALL = "\n".join([DESK_LOGOS, DESK_CHART_CFG, DESK_CHART, DESK_ANALYSIS, DESK_GRID, DESK_CMD, DESK_STOCK_VIEW, DESK_PICKS_DATA, DESK_JS])
DESK_CSS = (WEB / "static" / "desk.css").read_text(encoding="utf-8")
TOKENS = (WEB / "static" / "desk-tokens.css").read_text(encoding="utf-8")
THEME = (WEB / "static" / "theme.js").read_text(encoding="utf-8")
BOOT = (WEB / "templates" / "theme_boot.html").read_text(encoding="utf-8")

REPORTS = ("日报", "保证金提醒", "状态", "出站节奏", "说明")


def _view(html: str) -> str:
    return html.split('id="vList"', 1)[1].split('id="detail"', 1)[0]


def test_desk_boot_keeps_symbol_name_group_only():
    payload = desk_boot(
        {
            "ok": True,
            "rows": [
                {
                    "symbol": "AAPL",
                    "display_name": "苹果",
                    "group": "科技",
                    "reason": "不该进启动数据",
                }
            ],
            "groups": [{"bucket": "科技"}],
            "watchlist": [{"symbol": "NVDA"}],
        }
    )
    assert payload["ok"] is True
    assert payload["rows"] == [{"symbol": "AAPL", "name": "苹果", "group": "科技"}]
    assert payload["groups"] == ["科技"]
    assert payload["watch"] == ["NVDA"]
    assert "reason" not in str(payload)


def test_book_is_requested_before_rows_exist_and_flash_follows_redraw():
    presence = DESK_JS.split("function syncPresence", 1)[1].split("function pullQuotes", 1)[0]
    assert "bookWanted()" in presence
    assert "bookShown()" not in presence
    pull = DESK_JS.split("function pullQuotes", 1)[1].split("function flashCell", 1)[0]
    assert pull.find("renderBody()") < pull.find("flashCell(")
    assert "syncPresence().then" in DESK_ALL


def test_missing_metrics_render_as_dash():
    assert 'METRIC_KEYS = ["pb", "dy", "r5", "r10", "r6m", "ytd", "industry", "pe", "eps", "mcap", "shares", "high52", "low52", "bps", "avg_vol", "sector", "hq", "ceo", "grp", "liq_score", "adv_usd", "spread_pct", "spread_src", "adr20", "atr20", "rvol", "rs", "iv", "iv_rank", "iv_pct", "tech_score", "tech_rating", "tech_rating_code", "tech_regime", "tech_regime_zh", "rsi14", "boll_pb", "boll_bw", "boll_bw_rank", "tech_defense_px", "tech_basis"]' in DESK_JS
    assert 'return value == null || value === "" ? "--"' in DESK_JS
    assert "/api/picks/metrics" in DESK_JS
    assert "DeskDetail.holdingBadgeHtml" in DESK_JS
    assert "closeView" in DESK_JS
    assert "page-lifecycle.js" in DESK_JS


def test_shell_hides_old_trading_nav_and_keeps_report_entry():
    assert 'class="panel-body desk-body"' in HTML
    assert 'class="sidenav"' in HTML
    assert 'data-nav="list"' in HTML
    assert 'data-nav="overview"' in HTML
    assert '<span class="nvl">报告</span>' in HTML
    assert '<span class="nvl">设置</span>' in HTML
    assert '<span class="nvl">系统</span>' not in HTML
    assert 'data-nav="reports" title="设置"' in HTML
    assert "M10 3v2M10 15v2" not in HTML
    assert 'id="fly-reports"' in HTML
    fly = HTML.split('id="fly-reports"', 1)[1].split("</div>", 1)[0]
    for label in REPORTS:
        assert label in fly
    assert 'id="btn-ai"' in HTML
    assert HTML.index('id="btn-ai"') < HTML.index('id="detail"')
    detail = HTML.split('id="detail"', 1)[1].split("</aside>", 1)[0]
    assert "AI" not in detail
    assert 'id="cmd"' in HTML
    assert 'id="desk-tablewrap"' in HTML
    view = _view(HTML)
    for phrase in ("行情截止", "数据来源", "正在向", "点差为估算", "只写草稿"):
        assert phrase not in view
    assert ".desk-body header.top > :not(.top-tools) { display: none !important; }" in DESK_CSS
    assert ".desk-body:not(.desk-legacy) .shell { display: none; }" in DESK_CSS
    assert ".qt th, .qt td" in DESK_CSS
    assert "font-size: var(--fs-base)" in DESK_CSS
    assert "font-size: 11px" not in DESK_CSS
    assert DESK_CSS.count("font-size: 10px") == 1
    assert ".desk-app .bbo .tg" in DESK_CSS


def test_picks_topbar_matches_demo_height_without_full_mark():
    """选股页顶栏回到演示的 28px，不放完整合天标和「合天」二字。左栏 30px 简化标保留。"""
    topbar = HTML.split('<div class="topbar">', 1)[1].split('<header class="top">', 1)[0]
    assert "brand-inline" not in topbar
    assert "hetian-logo-dark.svg" not in topbar
    assert "hetian-logo-light.svg" not in topbar
    assert "<strong>合天</strong>" not in topbar
    sidenav = HTML.split('<nav class="sidenav"', 1)[1].split("</nav>", 1)[0]
    assert 'src="/static/brand/hetian-mark.svg"' in sidenav
    assert ".sidenav .logo { width: 30px; height: 30px;" in DESK_CSS
    assert "--topbar-h: 48px" not in DESK_CSS
    assert "--topbar-h: 28px;" in TOKENS
    assert "height: var(--topbar-h);" in DESK_CSS


def test_dark_tokens_are_placeholders_and_theme_follows_system():
    assert "深色占位" in TOKENS
    assert 'html[data-theme="dark"]' in TOKENS
    assert "--c-bg: #121418;" in TOKENS
    assert "prefers-color-scheme" in THEME
    assert "prefers-color-scheme: light" in BOOT
    assert "explicitTheme" in THEME


def test_grid_periods_put_quarter_and_year_after_month():
    assert 'src="/static/desk-chart-config.js?v=' in HTML
    assert 'id="g-ctools"' in HTML
    assert '["intraday", "分时"]' in DESK_CHART_CFG and '["d5", "5 日"]' in DESK_CHART_CFG
    assert '["quarter", "季 K"]' in DESK_CHART_CFG and '["year", "年 K"]' in DESK_CHART_CFG
    assert DESK_CHART_CFG.index('["month", "月 K"]') < DESK_CHART_CFG.index('["quarter", "季 K"]') < DESK_CHART_CFG.index('["year", "年 K"]') < DESK_CHART_CFG.index('["1min", "1 分"]')
    render = DESK_GRID.split("function renderGrid", 1)[1].split("function renderScreener", 1)[0]
    assert "cfg.renderPeriodsBarHtml" in render
    assert "mountGridChartChrome" in render
    stock = DESK_STOCK_VIEW.split("function renderStock", 1)[1].split("function switchStockTab", 1)[0]
    assert "PERIODS.map" in stock
    load = DESK_CHART.split("function loadChart", 1)[1].split("function redrawGridChart", 1)[0]
    assert 'view === "quarter"' in load and 'view === "year"' in load
    assert "el._bars = null" in load
    assert "watch=0" in load


def test_search_pick_adds_current_group_and_does_not_open_stock():
    enter = DESK_CMD.split('if (event.key === "Enter" && suggList[suggIdx])', 1)[1].split(
        'if (event.key === "Escape")', 1
    )[0]
    assert "takeSugg" in enter
    assert "stock/" not in enter
    click = DESK_CMD.split('sugg.addEventListener("mousedown"', 1)[1].split('var cmdl = $("cmdl")', 1)[0]
    assert "takeSugg" in click
    assert 'location.hash = "stock/"' not in click
    assert "function addToGroup" in DESK_CMD
    assert "/api/picks/groups" in DESK_CMD
    assert "rowInGroup" in DESK_ALL
    assert "manual_watch" in DESK_JS
    assert "boot.catalog" in DESK_CMD
    heart = click.split("data-w", 1)[1].split("return;", 1)[0]
    assert "toggleWatch" in heart
    assert "addToGroup" not in heart


def test_dashboard_serves_desk_shell(engine):
    engine.start()
    client = TestClient(create_app(engine))
    page = client.get("/")
    assert page.status_code == 200
    assert 'id="desk-app"' in page.text
    assert 'id="desk-boot"' in page.text
    assert "/static/desk.js" in page.text
    assert "/static/order-ticket.css" in page.text
    assert "<title>合天 · " in page.text
    picks = client.get("/picks")
    assert "<title>选股</title>" in picks.text
    assert 'id="vList"' in picks.text


def _fn(source: str, name: str, nxt: str) -> str:
    return source.split(f"function {name}", 1)[1].split(f"function {nxt}", 1)[0]


def test_company_logos_overlay_letter_marks_without_image_files():
    """选股列表、详情、搜索、多图：官网图标叠在字母圆上。IBM 用蓝色条纹字标，不存商标文件。"""
    domains = re.search(r"var LOGO_DOMAINS = \{([\s\S]*?)\n  \};", DESK_LOGOS)
    assert domains
    body = domains.group(1)
    picks = json.loads((ROOT / "config" / "stock_picks.json").read_text(encoding="utf-8"))
    symbols = [row["symbol"] for row in picks["stocks"]] + [row["symbol"] for row in picks["watchlist"]]
    for sym in symbols:
        assert re.search(rf'(?:^|\s)(?:"{re.escape(sym)}"|{re.escape(sym)}):', body), sym
    assert 'UNH: "uhc.com"' in body
    assert 'XOM: "exxon.com"' in body
    assert 'WMT: "corporate.walmart.com"' in body
    assert "ibm.com" not in DESK_LOGOS.lower()
    src = re.search(r'IBM: "(data:image/svg\+xml,[^"]+)"', DESK_LOGOS)
    assert src
    svg = unquote(src.group(1).split(",", 1)[1])
    assert "fill='#0F62FE'" in svg
    assert "width='256'" in svg
    assert "<svg" in svg
    assert "LOGO_MIN = 32" in DESK_LOGOS
    assert "im.naturalWidth >= LOGO_MIN" in DESK_LOGOS
    assert "t1.gstatic.com/faviconV2?client=SOCIAL&type=FAVICON&fallback_opts=TYPE,SIZE,URL&url=https://" in DESK_LOGOS
    logo_fn = DESK_LOGOS.split("function logoHtml", 1)[1].split("document.addEventListener", 1)[0]
    assert "logoURL(domain)" in logo_fn
    assert "LOGO_SRC[key]" in logo_fn
    for source, name, nxt in (
        (DESK_PICKS_DATA, "renderBody", "renderStatus"),
        (DESK_JS, "renderDetail", "sessionLine"),
        (DESK_STOCK_VIEW, "fillStockSide", "renderStock"),
        (DESK_GRID, "renderGrid", "renderScreener"),
        (DESK_CMD, "renderCmd", "openCmd"),
    ):
        chunk = _fn(source, name, nxt)
        assert "logoHtml(row)" in chunk, name
    sugg = DESK_CMD.split("function paintSugg", 1)[1].split("if (q) q.addEventListener", 1)[0]
    assert "logoHtml(row)" in sugg
    assert "logoHtml(grow)" in DESK_GRID
    lgi = DESK_CSS.split(".lg .lgi {", 1)[1].split("}", 1)[0]
    assert "position: absolute" in lgi
    assert "inset: 0" in lgi
    assert "border-radius: 50%" in lgi
    assert "opacity: 0" in lgi
    assert ".lg .lgi.ok { opacity: 1; }" in DESK_CSS
    assert ".lg .lgi.wm { padding: 0; }" in DESK_CSS
    assert "overflow: hidden;" in DESK_CSS.split(".lg {", 1)[1].split("}", 1)[0]
    static = WEB / "static"
    for path in static.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico"}:
            raise AssertionError(f"商标或图标位图不入库: {path}")
        if path.suffix.lower() == ".svg" and not path.name.startswith("hetian-"):
            raise AssertionError(f"公司商标图不入库: {path}")
