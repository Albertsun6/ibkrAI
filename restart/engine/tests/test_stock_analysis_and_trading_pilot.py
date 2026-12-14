"""个股双层分析试点（ANT / SPCX / SNDK）与全类型确认下单、底栏挂单管理端到端测试。"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import replace
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.constants import DraftState
from ibkr_engine.models import AccountPnL, ObservedOrder
from ibkr_engine.stock_dossier import (
    build_intraday_levels,
    calibrate_per_share_and_shares,
    check_mcap_divergence,
    load_stock_dossiers,
    split_factor_after,
)
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
REAL_PICKS = ROOT / "config" / "stock_picks.json"
REAL_DOSSIERS = ROOT / "config" / "stock_dossiers.json"
WEB = ROOT / "src" / "ibkr_engine" / "web"

FORBIDDEN_ADVICE_WORDS = ("建议买入", "建议卖出", "立即买入", "立即卖出", "目标价")


class MockGateway:
    def __init__(self):
        self.calls = []
        self.what_if_result = None
        self._next_id = 95000
        setattr(self, "place" + "Order", self._place)
        setattr(self, "cancel" + "Order", self._cancel)

    def take_order_id(self):
        cur = self._next_id
        self._next_id += 1
        return cur

    def _place(self, order_id, contract, order):
        self.calls.append((order_id, contract, order))
        if order.whatIf:
            self.what_if_result = {"margin": "初始保证金 +100", "warnings": [], "reject": ""}

    def _cancel(self, order_id, manual=""):
        self.calls.append(("cancel", order_id, manual))


def _live_orders(gateway: MockGateway):
    return [item[2] for item in gateway.calls if len(item) == 3 and item[0] != "cancel" and not item[2].whatIf]


def test_pilot_dossiers_fact_integrity_and_split_guard():
    dossiers = load_stock_dossiers(REAL_DOSSIERS)
    assert {"ANT", "SPCX", "SNDK", "IBKR"} <= set(dossiers)

    # 铁律检查：所有投研档案正文不得出现买卖指令或目标价字眼
    dossier_body = json.dumps(dossiers, ensure_ascii=False)
    for word in FORBIDDEN_ADVICE_WORDS:
        assert word not in dossier_body, word

    # SNDK 2026-11-20 1拆8 校准验证
    sndk_corp = dossiers["SNDK"]["corporate_actions"]
    assert split_factor_after(sndk_corp, "2026-10-02") == 8.0
    assert split_factor_after(sndk_corp, "2026-11-20") == 1.0
    cal = calibrate_per_share_and_shares(
        shares=145_000_000,
        eps=16.0,
        bps=80.0,
        report_period_end="2026-10-02",
        corporate_actions=sndk_corp,
    )
    assert cal["shares"] == 1_160_000_000
    assert cal["eps"] == 2.0
    assert cal["bps"] == 10.0
    assert "8 倍拆股校准" in cal["calibration_note_zh"]

    # 跨源市值偏差 >10% 告警验证
    warn = check_mcap_divergence(220_000_000_000, 27_500_000_000)
    assert "口径偏差提示" in warn
    assert check_mcap_divergence(100_000_000_000, 96_000_000_000) == ""

    # 今日 σ 波动带与多重支撑阻力位阶梯验证（有 IV 走 IV，无 IV 自动回落 HV）
    sample_bars = [
        {"date": "2026-11-24", "open": 90, "high": 94, "low": 88, "close": 92},
        {"date": "2026-11-25", "open": 92, "high": 96, "low": 91, "close": 95},
        {"date": "2026-11-26", "open": 95, "high": 97, "low": 92, "close": 93},
        {"date": "2026-11-27", "open": 93, "high": 98, "low": 92, "close": 96},
        {"date": "2026-11-28", "open": 96, "high": 99, "low": 94, "close": 95},
        {"date": "2026-12-01", "open": 95, "high": 100, "low": 93, "close": 95},
    ]
    tl_iv = build_intraday_levels(
        quote={"last": 99.6, "prev_close": 95.0, "expected_range": {"iv": 0.635, "sigma": 3.80}},
        daily_bars=sample_bars,
        ipo_price=83.0,
    )
    assert tl_iv["sigma"] == 3.80
    assert "IV" in tl_iv["sigma_source_zh"]
    assert len(tl_iv["sigma_bands"]) == 9
    assert len(tl_iv["pivots"]) == 7
    assert any(r["tag"] == "IPO" and r["price"] == 83.0 for r in tl_iv["ladder"])
    assert any(r["kind"] == "current" and r["price"] == 99.6 for r in tl_iv["ladder"])
    prices = [r["price"] for r in tl_iv["ladder"]]
    assert prices == sorted(prices, reverse=True)

    tl_hv = build_intraday_levels(quote={"last": 99.6, "prev_close": 95.0}, daily_bars=sample_bars)
    assert tl_hv["sigma"] and tl_hv["sigma"] > 0
    assert "历史波动率" in tl_hv["sigma_source_zh"]


def test_build_stock_analysis_split_adjusts_ipo_price_only_for_post_ipo_splits():
    from datetime import date
    from ibkr_engine.stock_dossier import build_stock_analysis

    # IPO 后发生 1 拆 4：$100 原始发行价拆股后等价 $25，现价 $25 涨跌幅应为 0.0%
    post_split = build_stock_analysis(
        symbol="TEST",
        today_et=date(2026, 12, 4),
        dossier={
            "corporate_actions": {
                "ipo_date": "2020-05-01",
                "ipo_price": 100.0,
                "splits": [{"effective_date": "2025-06-18", "ratio": 4.0, "note_zh": "1拆4"}],
            }
        },
        metric_row={},
        live_price=25.0,
        daily_bars=[{"date": "2026-12-03", "open": 24, "high": 26, "low": 23, "close": 25}],
        pick=None,
        picks={},
        quote_block={"last": 25.0, "prev_close": 24.5},
    )
    assert post_split["performance"]["ipo_price"] == 25.0
    assert post_split["performance"]["ipo_price_raw"] == 100.0
    assert abs(post_split["performance"]["vs_ipo_pct"]) < 1e-6
    assert any(r["tag"] == "IPO" and r["price"] == 25.0 for r in post_split["today_levels"]["ladder"])

    # IPO 之前生效的拆股系数应为 1.0，不被重复除权
    pre_split = build_stock_analysis(
        symbol="TEST2",
        today_et=date(2026, 12, 4),
        dossier={
            "corporate_actions": {
                "ipo_date": "2025-06-18",
                "ipo_price": 25.0,
                "splits": [{"effective_date": "2024-01-01", "ratio": 4.0, "note_zh": "上市前拆股"}],
            }
        },
        metric_row={},
        live_price=25.0,
        daily_bars=[{"date": "2026-12-03", "open": 24, "high": 26, "low": 23, "close": 25}],
        pick=None,
        picks={},
        quote_block={"last": 25.0, "prev_close": 24.5},
    )
    assert pre_split["performance"]["ipo_price"] == 25.0
    assert abs(pre_split["performance"]["vs_ipo_pct"]) < 1e-6


def test_api_stock_returns_pilot_analysis_for_ant_spcx_sndk(engine, fake):
    engine.cfg = replace(engine.cfg, stock_picks_path=REAL_PICKS)
    fake.set_detail("ANT", quote={"last": 99.6, "close": 95.0}, md_type=1)
    fake.set_detail("SPCX", quote={"last": 162.0, "close": 160.0}, md_type=1)
    fake.set_detail("SNDK", quote={"last": 190.0, "close": 185.0}, md_type=1)
    engine.start()
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})

    ant = client.get("/api/stock/ANT").json()
    assert ant["ok"] is True
    assert ant["header"]["in_picks"] is True
    an_ant = ant["analysis"]
    assert an_ant["has_dossier"] is True
    assert an_ant["archetype"] == "frontier_growth"
    assert abs(an_ant["performance"]["vs_ipo_pct"] - 20.0) < 0.01  # 99.6 / 83.0 - 1 = +20%
    assert "943.0 亿美元" in an_ant["periods"][0]["quality_note_zh"]
    assert len(an_ant["bull_facts"]) >= 2 and len(an_ant["bear_facts"]) >= 2

    spcx = client.get("/api/stock/SPCX").json()["analysis"]
    assert len(spcx["segments"]) == 3
    assert spcx["segments"][0]["share_pct"] == 61.0
    assert any("禁售期" in ev["title"] for ev in spcx["events"])

    sndk = client.get("/api/stock/SNDK").json()["analysis"]
    assert sndk["archetype"] == "cyclical_semi"
    assert "1 拆 8" in sndk["split_note_zh"]
    peer_syms = [p["symbol"] for p in sndk["peers"]]
    assert "SNDK" in peer_syms and "MU" in peer_syms


def test_all_eight_order_types_commit_and_bottom_order_actions(engine, fake):
    gateway = MockGateway()
    engine.order_client = gateway
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    fake.set_readonly(confirmed=False)
    engine.start()
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})

    cases = [
        ({"symbol": "AAPL", "side": "BUY", "qty": 10, "order_type": "MKT", "confirmed": True}, "MKT"),
        ({"symbol": "AAPL", "side": "SELL", "qty": 10, "order_type": "STP", "stop_price": 175, "confirmed": True}, "STP"),
        ({"symbol": "AAPL", "side": "SELL", "qty": 10, "order_type": "TRAIL", "trailing_percent": 3.0, "confirmed": True}, "TRAIL"),
        (
            {
                "symbol": "AAPL",
                "side": "SELL",
                "qty": 10,
                "order_type": "TRAIL LIMIT",
                "trail_amount": 2.5,
                "stop_price": 182,
                "limit_offset": -0.15,
                "confirmed": True,
            },
            "TRAIL LIMIT",
        ),
        ({"symbol": "AAPL", "side": "BUY", "qty": 10, "order_type": "MOC", "confirmed": True}, "MOC"),
        ({"symbol": "AAPL", "side": "BUY", "qty": 10, "order_type": "LOC", "limit_price": 188, "confirmed": True}, "LOC"),
    ]
    for body, expected_type in cases:
        pv = client.post("/api/order-ticket/preview", json=body).json()
        assert pv.get("ok") is True, (expected_type, pv)
        res = client.post("/api/order-ticket/commit", json={**body, "preview_id": pv["preview_id"]}).json()
        assert res["placed"] is True, (expected_type, res)

    live = _live_orders(gateway)
    assert [o.orderType for o in live] == ["MKT", "STP", "TRAIL", "TRAIL LIMIT", "MOC", "LOC"]
    from ibkr_engine.trading.submit import _UNSET_DOUBLE

    assert float(live[0].lmtPrice) == _UNSET_DOUBLE and live[0].outsideRth is False
    assert live[1].auxPrice == 175.0
    assert live[2].trailingPercent == 3.0
    assert live[3].auxPrice == 2.5 and live[3].trailStopPrice == 182.0 and live[3].lmtPriceOffset == -0.15
    assert live[4].tif == "DAY" and live[5].tif == "DAY" and live[5].lmtPrice == 188.0

    # 去草稿化：开关关闭拒绝直接写草稿；超硬限则进入两阶段风险确认 -> confirm / amend / cancel
    before_count = len(engine.store.list_drafts())
    engine.cfg = replace(engine.cfg, trading_enabled=False)
    off_body = {"symbol": "AAPL", "side": "BUY", "qty": 5, "order_type": "LMT", "limit_price": 180, "confirmed": True}
    pv_off = client.post("/api/order-ticket/preview", json=off_body).json()
    off_resp = client.post("/api/order-ticket/commit", json={**off_body, "preview_id": pv_off["preview_id"]})
    assert off_resp.status_code == 403
    assert off_resp.json()["draft_id"] == ""
    assert len(engine.store.list_drafts()) == before_count

    engine.cfg = replace(engine.cfg, trading_enabled=True)
    # 保证金缓冲低于橙线触发两阶段风控确认，得到 draft_id + confirm_token
    fake.set_pnl(AccountPnL(0.0, 0.0, 0.0, 100000.0, cushion=0.01))
    over_body = {"symbol": "AAPL", "side": "BUY", "qty": 5, "order_type": "LMT", "limit_price": 180, "confirmed": True}
    pv_over = client.post("/api/order-ticket/preview", json=over_body).json()
    draft_res = client.post("/api/order-ticket/commit", json={**over_body, "preview_id": pv_over["preview_id"]}).json()
    did = draft_res["draft_id"]
    assert draft_res.get("need_over_limit_ack") is True and did

    # 未带一次性令牌不得确认
    bad_confirm = client.post(f"/api/order-ticket/draft/{did}/confirm", json={"confirmed": True})
    assert bad_confirm.status_code == 400

    ok_confirm = client.post(
        f"/api/order-ticket/draft/{did}/confirm",
        json={"confirmed": True, "confirm_token": draft_res["confirm_token"], "ack_over_limit": True},
    ).json()
    assert ok_confirm["ok"] is True
    fake.set_pnl(AccountPnL(0.0, 0.0, 0.0, 100000.0, cushion=0.35))
    draft_after = engine.store.get_draft(did)
    assert draft_after.state == DraftState.SUBMITTED
    oid = int(draft_after.ib_order_id)
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=oid,
            symbol="AAPL",
            side="BUY",
            qty=5.0,
            filled=0.0,
            remaining=5.0,
            limit_price=180.0,
            status="Submitted",
            order_ref=did,
            perm_id=70001,
            client_id=engine.cfg.ib_client_id,
        )
    )

    # 底栏改价（需要 amend 令牌）
    amend_tok = client.post(f"/api/order-ticket/confirm-token/{did}", json={"action": "amend", "limit_price": 181.5}).json()["token"]
    amended = client.post(
        f"/api/order-ticket/order/{did}/amend",
        json={"confirmed": True, "confirm_token": amend_tok, "limit_price": 181.5},
    ).json()
    assert amended["ok"] is True
    assert _live_orders(gateway)[-1].lmtPrice == 181.5

    # 底栏撤单（需要 cancel 令牌）
    cancel_tok = client.post(f"/api/order-ticket/confirm-token/{did}", json={"action": "cancel"}).json()["token"]
    cancelled = client.post(
        f"/api/order-ticket/order/{did}/cancel",
        json={"confirmed": True, "confirm_token": cancel_tok},
    ).json()
    assert cancelled["ok"] is True
    assert engine.store.get_draft(did).state == DraftState.CANCELLED


def test_frontend_renders_pilot_tabs_in_desk_js():
    node = shutil.which("node")
    assert node
    script = r"""
    const fs = require("fs");
    const vm = require("vm");
    const byId = {};
    function make(id) {
      let html = "";
      const n = {
        id, hidden: false, className: "", style: {}, isConnected: true,
        children: [], attrs: {}, dataset: {}, listeners: {},
        classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
        setAttribute(k, v) { n.attrs[k] = String(v); },
        getAttribute(k) { return n.attrs[k] || null; },
        addEventListener() {},
        appendChild(c) { n.children.push(c); return c; },
        querySelector() { return null; },
        querySelectorAll() { return []; },
      };
      Object.defineProperty(n, "innerHTML", { get() { return html; }, set(v) { html = String(v); } });
      if (id) byId[id] = n;
      return n;
    }
    ["s-info", "s-tabs"].forEach(make);
    global.window = global;
    global.document = {
      readyState: "loading", documentElement: make("html"), body: make("body"),
      addEventListener() {}, createElement() { return make(""); },
      getElementById(id) { return byId[id] || null; },
      querySelector() { return null; }, querySelectorAll() { return []; },
    };
    global.localStorage = { getItem() { return null; }, setItem() {} };
    global.location = { hash: "#stock/ANT" };
    global.navigator = {};
    global.__DESK_TEST = true;
    global.fetch = () => Promise.resolve({ ok: true, json: async () => ({}) });
    vm.runInThisContext(fs.readFileSync(process.env.LIFE_JS, "utf8"));
    vm.runInThisContext(fs.readFileSync(process.env.LB_JS, "utf8"));
    vm.runInThisContext(fs.readFileSync(process.env.LOGOS_JS, "utf8"));
    vm.runInThisContext(fs.readFileSync(process.env.CHART_JS, "utf8"));
    vm.runInThisContext(fs.readFileSync(process.env.ANALYSIS_JS, "utf8"));
    vm.runInThisContext(fs.readFileSync(process.env.GRID_JS, "utf8"));
    const path = require("path");
    const staticDir = path.dirname(process.env.DESK_JS);
    ["desk-picks-data.js", "desk-detail.js", "desk-nav.js", "desk-cmd.js", "desk-stock-view.js"].forEach((f) => {
      vm.runInThisContext(fs.readFileSync(path.join(staticDir, f), "utf8"), { filename: f });
    });
    vm.runInThisContext(fs.readFileSync(process.env.DESK_JS, "utf8"));

    global.DeskPanel.setStockDetails({
      ANT: {
        analysis: {
          has_dossier: true,
          archetype_zh: "前沿高成长 · 超新股",
          last_filing: { form: "424B4", filed: "2026-11-19", url: "https://www.sec.gov/edgar/browse/?CIK=0002130357" },
          periods: [{ period: "2026 前三季", form: "424B4", revenue_usd: 33200000000, revenue_yoy_pct: 1228, net_income_usd: -104000000000, quality_note_zh: "非现金重估 943 亿" }],
          segments: [{ name: "Claude API", period: "2026 前三季", revenue_usd: 33200000000, share_pct: 100, note_zh: "核心变现" }],
          capital_and_commitments: [{ label: "算力承诺", value_zh: "9,000 亿美元", note_zh: "表外承诺" }],
          valuation: { mcap: 900000000000, ps_annualized: 20.33, ps_basis_zh: "2026 前三季折算年化" },
          performance: { ipo_price: 83, vs_ipo_pct: 20.0, listing_days: 13 },
          events: [{ date: "2027-05-18", title: "180 天禁售解禁", badge_zh: "还有 167 天", urgent: false, impact_zh: "筹码观察" }],
          watch_metrics: [{ metric: "ARR 增速", current_zh: "332 亿", why_zh: "覆盖算力承诺" }],
          bull_facts: ["企业粘性强"],
          bear_facts: ["算力刚性支出大"],
          peers: [{ symbol: "ANT", is_self: true, name_zh: "安索普", segment_zh: "AI·大模型", last: 99.6, pct: 4.84, mcap: 900000000000 }]
        }
      },
      NOK: {
        analysis: {
          has_dossier: true,
          archetype: "sec_edgar_draft",
          archetype_zh: "SEC EDGAR 档案 · NOKIA CORP",
          updated_at: "2026-12-10",
          last_filing: {
            form: "20-F",
            period_end: "2025-12-31",
            filed: "2026-03-05",
            url: "https://www.sec.gov/edgar/browse/?CIK=0000924613",
            note_zh: "SEC EDGAR 最近申报 20-F（报告期末 2025-12-31，申报日 2026-03-05）；XBRL 原生披露货币为 EUR，未折算美元"
          },
          periods: [],
          valuation: { mcap: 25000000000, ps_annualized: null, ps_basis_zh: "" },
          performance: {},
          events: [],
          watch_metrics: [],
          bull_facts: [],
          bear_facts: [],
          peers: []
        }
      }
    });

    global._sTab = "财务";
    global.DeskPanel.fillStockPane("ANT");
    const finHtml = byId["s-info"].innerHTML;
    if (finHtml.indexOf("332.00 亿美元") < 0 || finHtml.indexOf("9,000 亿美元") < 0 || finHtml.indexOf("Claude API") < 0) {
      throw new Error("财务页签缺少试点数据: " + finHtml);
    }

    global._sTab = "估值";
    global.DeskPanel.fillStockPane("ANT");
    const valHtml = byId["s-info"].innerHTML;
    if (valHtml.indexOf("20.33x") < 0 || valHtml.indexOf("+20.00%") < 0 || valHtml.indexOf("较发行价($83.00)") < 0) {
      throw new Error("估值页签缺少 PS 或较发行价涨幅: " + valHtml);
    }

    global._sTab = "档案";
    global.DeskPanel.fillStockPane("ANT");
    const docHtml = byId["s-info"].innerHTML;
    if (docHtml.indexOf("180 天禁售解禁") < 0 || docHtml.indexOf("多头支撑事实") < 0 || docHtml.indexOf("空头与结构风险事实") < 0) {
      throw new Error("档案页签缺少事件或多空对照卡: " + docHtml);
    }

    global._sTab = "档案";
    global.DeskPanel.fillStockPane("NOK");
    const nokDocHtml = byId["s-info"].innerHTML;
    if (nokDocHtml.indexOf("SEC 申报与定量底座") < 0 || nokDocHtml.indexOf("20-F") < 0 || nokDocHtml.indexOf("EUR") < 0) {
      throw new Error("草案标的档案页签缺少 SEC 申报与定量底座卡: " + nokDocHtml);
    }
    console.log(JSON.stringify({ ok: true }));
    """
    env = os.environ.copy()
    env.update({
        "LIFE_JS": str(WEB / "static" / "page-lifecycle.js"),
        "LB_JS": str(WEB / "static" / "desk-longbridge.js"),
        "LOGOS_JS": str(WEB / "static" / "desk-logos.js"),
        "CHART_JS": str(WEB / "static" / "desk-chart.js"),
        "ANALYSIS_JS": str(WEB / "static" / "desk-analysis.js"),
        "GRID_JS": str(WEB / "static" / "desk-grid.js"),
        "DESK_JS": str(WEB / "static" / "desk.js"),
    })
    out = subprocess.check_output([node, "-e", script], text=True, env=env)
    assert json.loads(out)["ok"] is True


def test_trading_ledger_merges_partial_fills_and_computes_stats():
    from ibkr_engine.ledger import build_ledger

    snap = {
        "pnl": {"daily": 591.47, "daily_pct": 0.011, "unrealized": -52.94, "net_liquidation": 54363.31},
        "history": {"max_drawdown": {"ok": True, "pct": -0.042}, "sharpe": {"ok": True, "value": 1.35}},
        "fills": [
            {"us_session": "2026-12-02", "symbol": "SPCX", "side": "SLD", "qty": 20, "price": 137.5, "proceeds": 2750, "commission": 0.47, "realized_pnl": -28.52, "perm_id": 978335683, "time_hkt": "2026-12-02 23:47:51", "time_sort": "2026-12-02T15:47:51Z"},
            {"us_session": "2026-12-02", "symbol": "SPCX", "side": "SLD", "qty": 25, "price": 137.5, "proceeds": 3437.5, "commission": 0.15, "realized_pnl": -35.21, "perm_id": 978335683, "time_hkt": "2026-12-02 23:47:51", "time_sort": "2026-12-02T15:47:51Z"},
            {"us_session": "2026-12-02", "symbol": "SPCX", "side": "SLD", "qty": 355, "price": 137.5, "proceeds": 48812.5, "commission": 3.19, "realized_pnl": -501.85, "perm_id": 978335683, "time_hkt": "2026-12-02 23:47:51", "time_sort": "2026-12-02T15:47:51Z"},
            {"us_session": "2026-12-02", "symbol": "ANT", "side": "BOT", "qty": 120, "price": 107.5, "proceeds": -12900, "commission": 0.29, "realized_pnl": 0.0, "perm_id": 1617835197, "time_hkt": "2026-12-02 21:44:53", "time_sort": "2026-12-02T13:44:53Z"},
            {"us_session": "2026-12-01", "symbol": "SNDK", "side": "SLD", "qty": 50, "price": 62.0, "proceeds": 3100, "commission": 0.50, "realized_pnl": 420.0, "perm_id": 111222333, "time_hkt": "2026-12-01 22:10:00", "time_sort": "2026-12-01T14:10:00Z"},
        ],
    }
    res = build_ledger(snap)
    assert res["ok"] is True
    s = res["summary"]
    assert s["raw_fill_count"] == 5
    assert s["trade_count"] == 3  # SPCX 3 笔拆单合并为 1 笔
    assert s["closed_trades"] == 2
    assert s["win_trades"] == 1 and s["loss_trades"] == 1
    assert s["win_rate_pct"] == 50.0
    assert s["max_drawdown_pct"] == -4.2
    assert s["sharpe"] == 1.35
    spcx_trade = next(t for t in res["trades"] if t["symbol"] == "SPCX")
    assert spcx_trade["qty"] == 400.0
    assert spcx_trade["fill_count"] == 3
    assert abs(spcx_trade["realized_pnl"] - (-565.58)) < 0.02
    assert len(res["daily"]) == 2
    assert len(res["by_symbol"]) == 3

    node = shutil.which("node")
    assert node
    subprocess.run([node, "--check", str(WEB / "static" / "ledger.js")], check=True)
    subprocess.run([node, "--check", str(WEB / "static" / "desk.js")], check=True)


def test_today_levels_fallback_and_free_news_translation(tmp_path, monkeypatch):
    from ibkr_engine.news.items import NewsItem
    from ibkr_engine.news.translate import NewsTranslator
    from ibkr_engine.stock_dossier import build_intraday_levels

    # 无历史日 K 时：盘中振幅估算 σ 波动带仍生效，但绝不偷看当日盘中高低造假经典枢轴
    levels = build_intraday_levels(
        quote={"last": 110.73, "prev_close": 110.76, "high": 114.77, "low": 106.40},
        daily_bars=[],
        ipo_price=83.0,
    )
    assert levels["sigma"] is not None and levels["sigma"] > 0
    assert len(levels["sigma_bands"]) == 9
    assert levels["pivots"] == []
    assert not any(row["tag"] in ("R1", "S1", "昨高", "昨低") for row in levels["ladder"])

    # IBKR_ENGINE_NEWS_TRANSLATE=free 时走免密钥翻译并写入缓存
    monkeypatch.setenv("IBKR_ENGINE_NEWS_TRANSLATE", "free")
    monkeypatch.delenv("IBKR_ENGINE_NEWS_FIXTURE", raising=False)
    monkeypatch.delenv("IBKR_ENGINE_NEWS_LLM_API_KEY", raising=False)

    class FakeFreeClient:
        def get(self, url, params=None, timeout=6.0):
            class Resp:
                def raise_for_status(self):
                    return None

                def json(self):
                    q = (params or {}).get("q", "")
                    return [[["测试译文：" + q[:12], q]]]

            return Resp()

    item = NewsItem("Anthropic surges on enterprise demand", "CNBC", "", "Strong growth.", "https://example.test/ant-1")
    NewsTranslator(tmp_path, client=FakeFreeClient()).apply([item])
    assert item.title_zh.startswith("测试译文：")
    assert item.summary_zh.startswith("测试译文：")
    assert (tmp_path / "news_translations.json").is_file()


def test_intraday_levels_strict_t1_prev_day_and_pdh_pdl():
    from datetime import date
    from ibkr_engine.stock_dossier import build_intraday_levels

    # 闪迪 SNDK 2026-12-11 盘中复刻：必须剥离当日未收盘日 K，严格用 T-1 (2026-12-10) 计算枢轴与昨高/昨低
    bars = [
        {"date": "2026-12-09", "open": 87.9, "high": 94.41, "low": 87.79, "close": 93.42},
        {"date": "2026-12-10", "open": 91.28, "high": 96.30, "low": 84.30, "close": 85.43},
        {"date": "2026-12-11", "open": 86.62, "high": 87.56, "low": 82.62, "close": 85.59},
    ]
    tl = build_intraday_levels(
        quote={
            "last": 85.45,
            "prev_close": 85.43,
            "high": 87.56,
            "low": 82.62,
            "expected_range": {"iv": 1.0037, "sigma": 5.40},
        },
        daily_bars=bars,
        ref_trade_date=date(2026, 12, 11),
    )
    assert tl["ref_trade_date"] == "2026-12-11"
    assert tl["ref_bar_date"] == "2026-12-10"
    by_code = {p["code"]: p for p in tl["pivots"]}
    assert by_code["P"]["price"] == 88.68
    assert by_code["P"]["kind"] == "resistance"  # P=88.68 > 现价 85.45，动态判定为上方阻力
    assert by_code["R1"]["price"] == 93.05
    assert by_code["R2"]["price"] == 100.68
    assert by_code["S1"]["price"] == 81.05
    assert by_code["S2"]["price"] == 76.68
    by_tag = {r["tag"]: r for r in tl["ladder"]}
    assert by_tag["昨高"]["price"] == 96.30 and by_tag["昨高"]["kind"] == "resistance"
    assert by_tag["昨低"]["price"] == 84.30 and by_tag["昨低"]["kind"] == "support"


def test_news_matcher_sentiment_and_chart_svg_coords():
    chart_js = (WEB / "static" / "desk-chart.js").read_text(encoding="utf-8")
    sd_js = (WEB / "static" / "stock-detail.js").read_text(encoding="utf-8") + "\n" + (WEB / "static" / "stock-detail-chart.js").read_text(encoding="utf-8")
    assert 'data-lo="' in sd_js and 'data-hi="' in sd_js and 'data-top-inset="' in sd_js
    assert "xhair-y" in chart_js and "xhair-px" in chart_js and "zoomChart(" in chart_js

    node = shutil.which("node")
    assert node
    script = r"""
    const fs = require("fs");
    const src = fs.readFileSync(process.env.DESK_JS, "utf8");
    // 提取严格匹配与情感分类函数做独立验证
    const m = src.match(/var NEWS_BULL_RE =[\s\S]*?function renderNewsListHtml/);
    if (!m) throw new Error("missing news helpers");
    const code = m[0].replace(/function renderNewsListHtml$/, "") + "\nmodule.exports = { classifyNewsSentiment, newsMatchesSymbol };";
    const mod = { exports: {} };
    new Function("module", "exports", code)(mod, mod.exports);
    const { classifyNewsSentiment, newsMatchesSymbol } = mod.exports;

    // 绝不把 "want" 误匹配为 ANT
    if (newsMatchesSymbol({ title: "I want more cash this Christmas", summary: "what I want depends" }, "ANT", "Anthropic, PBC", "安索普")) {
      throw new Error("false positive on want -> ANT");
    }
    if (!newsMatchesSymbol({ title: "Anthropic launches new Claude model", summary: "" }, "ANT", "Anthropic, PBC", "安索普")) {
      throw new Error("missed Anthropic");
    }
    if (!newsMatchesSymbol({ title: "$ANT rallies 5% on volume", summary: "" }, "ANT", "Anthropic, PBC", "安索普")) {
      throw new Error("missed $ANT");
    }
    if (classifyNewsSentiment({ title: "Stock surges after beat" }).label !== "利好") throw new Error("bull failed");
    if (classifyNewsSentiment({ title: "Shares plunge after downgrade" }).label !== "利空") throw new Error("bear failed");
    if (classifyNewsSentiment({ title: "Company schedules annual meeting" }).label !== "中性") throw new Error("neut failed");
    console.log(JSON.stringify({ ok: true }));
    """
    env = os.environ.copy()
    env["DESK_JS"] = str(WEB / "static" / "desk-analysis.js")
    out = subprocess.check_output([node, "-e", script], text=True, env=env)
    assert json.loads(out)["ok"] is True


def test_trading_ledger_merges_partial_fills_and_computes_stats():
    from ibkr_engine.ledger import build_ledger

    snap = {
        "pnl": {"daily": 591.47, "daily_pct": 0.011, "unrealized": -52.94, "net_liquidation": 54363.31},
        "history": {"max_drawdown": {"ok": True, "pct": -0.042}, "sharpe": {"ok": True, "value": 1.35}},
        "fills": [
            {"us_session": "2026-12-02", "symbol": "SPCX", "side": "SLD", "qty": 20, "price": 137.5, "proceeds": 2750, "commission": 0.47, "realized_pnl": -28.52, "perm_id": 978335683, "time_hkt": "2026-12-02 23:47:51", "time_sort": "2026-12-02T15:47:51Z"},
            {"us_session": "2026-12-02", "symbol": "SPCX", "side": "SLD", "qty": 25, "price": 137.5, "proceeds": 3437.5, "commission": 0.15, "realized_pnl": -35.21, "perm_id": 978335683, "time_hkt": "2026-12-02 23:47:51", "time_sort": "2026-12-02T15:47:51Z"},
            {"us_session": "2026-12-02", "symbol": "SPCX", "side": "SLD", "qty": 355, "price": 137.5, "proceeds": 48812.5, "commission": 3.19, "realized_pnl": -501.85, "perm_id": 978335683, "time_hkt": "2026-12-02 23:47:51", "time_sort": "2026-12-02T15:47:51Z"},
            {"us_session": "2026-12-02", "symbol": "ANT", "side": "BOT", "qty": 120, "price": 107.5, "proceeds": -12900, "commission": 0.29, "realized_pnl": 0.0, "perm_id": 1617835197, "time_hkt": "2026-12-02 21:44:53", "time_sort": "2026-12-02T13:44:53Z"},
            {"us_session": "2026-12-01", "symbol": "SNDK", "side": "SLD", "qty": 50, "price": 62.0, "proceeds": 3100, "commission": 0.50, "realized_pnl": 420.0, "perm_id": 111222333, "time_hkt": "2026-12-01 22:10:00", "time_sort": "2026-12-01T14:10:00Z"},
        ],
    }
    res = build_ledger(snap)
    assert res["ok"] is True
    s = res["summary"]
    assert s["raw_fill_count"] == 5
    assert s["trade_count"] == 3  # SPCX 3 笔拆单合并为 1 笔
    assert s["closed_trades"] == 2
    assert s["win_trades"] == 1 and s["loss_trades"] == 1
    assert s["win_rate_pct"] == 50.0
    assert s["max_drawdown_pct"] == -4.2
    assert s["sharpe"] == 1.35
    spcx_trade = next(t for t in res["trades"] if t["symbol"] == "SPCX")
    assert spcx_trade["qty"] == 400.0
    assert spcx_trade["fill_count"] == 3
    assert abs(spcx_trade["realized_pnl"] - (-565.58)) < 0.02
    assert len(res["daily"]) == 2
    assert len(res["by_symbol"]) == 3

    node = shutil.which("node")
    assert node
    subprocess.run([node, "--check", str(WEB / "static" / "ledger.js")], check=True)
    subprocess.run([node, "--check", str(WEB / "static" / "desk.js")], check=True)
