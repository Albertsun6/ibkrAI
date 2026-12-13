"""模块 1「选股 · 大盘高波」（WBS 1.1.3 / 1.2.1 / 1.3.1）后端量化引擎、IV 链路、双端阈值配置与前端筛选器回归测试。"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.constants import TICK_OPTION_IMPLIED_VOL, UNDERLYING_IV_GENERIC_TICKS
from ibkr_engine.ib.detail_feed import DetailFeed, cache_dir_for, market_cache_file
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.list_metrics import build_metrics
from ibkr_engine.picks_volatility import (
    ADR_ADS_SHARES,
    clean_ohlcv_bars,
    compute_adr20,
    compute_atr20_pct,
    compute_cross_sectional_rs,
    compute_friction_metrics,
    compute_iv_metrics,
    compute_rs_raw,
    compute_rvol,
    corwin_schultz_spread_pct,
    load_screening_config,
    normalize_screening_config,
    reset_screening_config,
    resolve_adr_usd_cap,
    save_screening_config,
)
from ibkr_engine.stock_picks import load_stock_picks
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
EXAMPLE = ROOT / "tests" / "fixtures" / "stock_picks_example.json"
ET = ZoneInfo("America/New_York")


def _make_bars(
    start: date,
    days: int,
    *,
    close: float = 100.0,
    high_mult: float = 1.04,
    low_mult: float = 0.96,
    volume: float = 1_000_000.0,
    step_close: float = 0.0,
) -> list[dict]:
    out = []
    cur = start
    px = close
    while len(out) < days:
        if cur.weekday() < 5:
            out.append(
                {
                    "date": cur.isoformat(),
                    "open": px,
                    "high": round(px * high_mult, 4),
                    "low": round(px * low_mult, 4),
                    "close": round(px, 4),
                    "volume": volume,
                }
            )
            px += step_close
        cur += timedelta(days=1)
    return out


def test_adr20_atr20_with_overnight_gap_and_incomplete_bar_strip():
    bars = _make_bars(date(2026, 8, 3), 25, close=100.0, high_mult=1.04, low_mult=1.00)
    as_of = date.fromisoformat(bars[-1]["date"])
    # 制造一次隔夜向上跳空（前收 100 -> 当日 low=106, high=110，TR = 110 - 100 = 10）
    bars[-2]["high"] = 110.0
    bars[-2]["low"] = 106.0
    bars[-2]["close"] = 108.0
    # 最后一根设成盘中未收盘极窄 bar，验证 rth_open=True 时会被剥离不拉低 ADR%
    bars[-1]["high"] = 100.1
    bars[-1]["low"] = 100.0
    cleaned = clean_ohlcv_bars(bars)

    adr_rth = compute_adr20(cleaned, as_of=as_of, rth_open=True)
    adr_closed = compute_adr20(cleaned, as_of=as_of, rth_open=False)
    assert adr_rth is not None and adr_closed is not None
    assert adr_rth > adr_closed

    atr_pct = compute_atr20_pct(cleaned, ref_price=100.0, as_of=as_of, rth_open=True)
    assert atr_pct is not None and atr_pct > 4.0  # 含隔夜跳空 TR=10，明显高于 4% 日内波幅

    # 过期日 K 返回 None
    stale_as_of = as_of + timedelta(days=20)
    assert compute_adr20(cleaned, as_of=stale_as_of) is None
    assert compute_atr20_pct(cleaned, ref_price=100.0, as_of=stale_as_of) is None


def test_rvol_intraday_pace_and_offline_last_bar():
    bars = _make_bars(date(2026, 8, 3), 25, volume=1_000_000.0)
    # 最近一根完整日放量 2.5 倍
    bars[-1]["volume"] = 2_500_000.0
    as_of = date.fromisoformat(bars[-1]["date"])
    cleaned = clean_ohlcv_bars(bars)

    # 休市/周末：用最后一根完整日 ÷ 其前 20 日均量 = 2.50x
    weekend = datetime(as_of.year, as_of.month, as_of.day, 18, 0, tzinfo=ET)
    assert compute_rvol(cleaned, as_of=as_of, moment=weekend) == 2.5

    # 常规盘中（美东 11:00 = 开盘 90 分钟，占 390 分钟的 90/390）：实时成交量 450,000 -> 折算 1,950,000 -> 1.95x
    intraday = datetime(as_of.year, as_of.month, as_of.day, 11, 0, tzinfo=ET)
    assert compute_rvol(cleaned, as_of=as_of, moment=intraday, live_vol=450_000.0) == 1.95


def test_cross_sectional_rs_percentile_and_min_pool():
    start = date(2026, 3, 2)
    raw = {}
    for sym, step in [("S1", 0.0), ("S2", 0.2), ("S3", 0.5), ("S4", 1.0), ("S5", 2.0)]:
        bars = _make_bars(start, 140, close=100.0, step_close=step)
        as_of = date.fromisoformat(bars[-1]["date"])
        raw[sym] = compute_rs_raw(clean_ohlcv_bars(bars), as_of=as_of)
    rs = compute_cross_sectional_rs(raw)
    assert rs["S5"] > rs["S4"] > rs["S3"] > rs["S2"] > rs["S1"]
    assert 0.0 <= rs["S1"] < rs["S5"] <= 100.0
    # 池太小（<5）不伪造百分位
    assert compute_cross_sectional_rs({"A": 10.0, "B": 20.0}) == {"A": None, "B": None}


def test_iv_metrics_never_fabricates_when_missing():
    assert compute_iv_metrics(None, []) == {"iv": None, "iv_rank": None, "iv_pct": None}
    # 仅有实时 IV 但无 60 天以上历史序列：只给 iv，不伪造 iv_rank / iv_pct
    only_live = compute_iv_metrics(0.425, [])
    assert only_live == {"iv": 42.5, "iv_rank": None, "iv_pct": None}

    # 完整 100 天 IV 序列：最低 0.20 (20%)、最高 0.60 (60%)，当前 0.30 (30%) -> IV Rank = 25.0
    iv_bars = [{"date": f"2026-01-{i+1:02d}", "close": 0.20 + (0.40 * i / 99.0)} for i in range(100)]
    res = compute_iv_metrics(0.30, iv_bars)
    assert res["iv"] == 30.0
    assert res["iv_rank"] == 25.0
    assert res["iv_pct"] is not None and 20.0 <= res["iv_pct"] <= 30.0


def test_tsm_adr_usd_mcap_fallback_and_30_manual_friction():
    mcap, shares, src = resolve_adr_usd_cap("TSM", None, None, 400.0)
    assert src == "adr_ads_shares"
    assert shares == ADR_ADS_SHARES["TSM"]
    assert abs(mcap - 400.0 * ADR_ADS_SHARES["TSM"]) < 1.0
    # 已有美元市值时不覆盖
    assert resolve_adr_usd_cap("TSM", 1_500_000_000_000.0, 5_000_000_000.0, 400.0) == (
        1_500_000_000_000.0,
        5_000_000_000.0,
        "",
    )
    # 30 只手工股兜底：Corwin-Schultz 负值截断 >= 0 并按 pool_scores.csv 打出 1-10 分
    bars = _make_bars(date(2026, 6, 1), 70, close=150.0, high_mult=1.02, low_mult=0.98, volume=10_000_000.0)
    cleaned = clean_ohlcv_bars(bars)
    cs = corwin_schultz_spread_pct(cleaned)
    assert cs is not None and cs >= 0.0
    fric = compute_friction_metrics({"symbol": "VST"}, cleaned)
    assert fric["spread_src"] == "market_cache_cs"
    assert fric["adv_usd"] is not None and fric["adv_usd"] > 1e9
    assert fric["liq_score"] is not None and 1 <= fric["liq_score"] <= 10
    # 无日 K 时返 None
    assert compute_friction_metrics({"symbol": "AES"}, [])["spread_pct"] is None


def test_screening_config_yaml_override_and_manual_scan_api(engine, tmp_path):
    engine.cfg = replace(engine.cfg, stock_picks_path=EXAMPLE)
    cache = cache_dir_for(engine.cfg.data_dir)
    cache.mkdir(parents=True, exist_ok=True)
    bars = _make_bars(date(2026, 6, 1), 80, close=100.0, high_mult=1.05, low_mult=0.99, volume=5_000_000.0)
    market_cache_file(cache, "AAPL").write_text(json.dumps({"bars": bars, "contract": {}}), encoding="utf-8")

    # 校验越界清洗
    cleaned = normalize_screening_config({"min_mcap_yi_usd": -5, "min_adr20_pct": 999, "min_liquidity_score": 12})
    assert cleaned["min_mcap_yi_usd"] == 100.0
    assert cleaned["min_adr20_pct"] == 3.0
    assert cleaned["min_liquidity_score"] == 6

    engine.start()
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})

    r_get = client.get("/api/picks/screening-config")
    assert r_get.status_code == 200
    assert r_get.json()["config"]["min_mcap_yi_usd"] == 100.0

    r_put = client.put(
        "/api/picks/screening-config",
        json={"min_mcap_yi_usd": 250, "min_adr20_pct": 4.5, "max_spread_pct": 1.8, "min_liquidity_score": 7},
    )
    assert r_put.status_code == 200
    saved = r_put.json()["config"]
    assert saved["min_mcap_yi_usd"] == 250.0
    assert saved["min_adr20_pct"] == 4.5
    assert saved["min_liquidity_score"] == 7

    # 人工点击「手动扫描」按钮接口
    r_scan = client.post("/api/picks/scan")
    assert r_scan.status_code == 200
    scan_body = r_scan.json()
    assert scan_body["ok"] is True
    assert scan_body["scanned_at"]
    assert scan_body["screening"]["last_scan_at"] == scan_body["scanned_at"]
    assert scan_body["screening"]["min_mcap_yi_usd"] == 250.0

    # 恢复默认保留上次手动扫描时间
    r_rst = client.post("/api/picks/screening-config/reset")
    assert r_rst.status_code == 200
    assert r_rst.json()["config"]["min_mcap_yi_usd"] == 100.0
    assert r_rst.json()["config"]["last_scan_at"] == scan_body["scanned_at"]


def test_ibapi_tick_generic_24_and_picks_generic_tick_106_and_detail_iv_bars(cfg, tmp_path):
    class RecordingSession:
        def __init__(self) -> None:
            self.calls: list[tuple[str, tuple]] = []

        def __getattr__(self, name: str):
            def _record(*args, **kwargs):
                self.calls.append((name, args))

            return _record

    sess = RecordingSession()
    broker = IbapiBroker(cfg, session=sess)
    broker._connected = True
    broker.set_desk_market_data(["NVDA", "AMD"], active=True, indices=False)
    sent = [args for name, args in sess.calls if name == "reqMktData"]
    assert sent
    nvda_call = next(args for args in sent if getattr(args[1], "symbol", "") == "NVDA")
    assert nvda_call[2] == UNDERLYING_IV_GENERIC_TICKS

    # 模拟 tickGeneric(reqId, 24, 0.425) -> 写入 Quote.implied_vol
    req_id = nvda_call[0]
    broker._on_tick(req_id, TICK_OPTION_IMPLIED_VOL, 0.425)
    quotes = {q.symbol: q for q in broker.quotes()}
    assert quotes["NVDA"].implied_vol == 0.425

    # DetailFeed 空闲时低优拉取 OPTION_IMPLIED_VOLATILITY 并落盘 iv_bars
    feed = DetailFeed(cache_dir=tmp_path)
    bars = _make_bars(date(2026, 6, 1), 90, close=120.0)
    as_of_dt = datetime.fromisoformat(bars[-1]["date"]).replace(tzinfo=timezone.utc)
    market_cache_file(tmp_path, "NVDA").write_text(json.dumps({"bars": bars, "bars_at": as_of_dt.timestamp()}), encoding="utf-8")
    feed._wall = lambda: as_of_dt.timestamp() + 60.0
    feed.queue_iv_bars(["NVDA"])
    issued: list[tuple] = []
    seq = iter(range(9000, 9100))

    def _send(name, *args, **kwargs):
        issued.append((name, args))
        return True

    feed.pump(_send, lambda: next(seq), lambda sym, cid: SimpleNamespace(symbol=sym, conId=cid))
    iv_reqs = [args for name, args in issued if name == "reqHistoricalData" and args[5] == "OPTION_IMPLIED_VOLATILITY"]
    assert len(iv_reqs) == 1
    iv_req_id = iv_reqs[0][0]
    feed.on_hist_bar(iv_req_id, SimpleNamespace(date="20261001", close=0.35))
    feed.on_hist_bar(iv_req_id, SimpleNamespace(date="20261002", close=0.45))
    feed.on_hist_end(iv_req_id)
    saved = json.loads(market_cache_file(tmp_path, "NVDA").read_text(encoding="utf-8"))
    assert len(saved["iv_bars"]) == 2
    assert saved["iv_bars"][-1]["close"] == 0.45


def test_frontend_picks_columns_and_screener_strict_missing_rejection_in_node():
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const elems = {};
const ls = {};
function makeEl(id) {
  return {
    id,
    innerHTML: "",
    _listeners: {},
    addEventListener(n, fn) { (this._listeners[n] = this._listeners[n] || []).push(fn); },
    querySelectorAll() { return []; },
    classList: { toggle() {}, add() {}, remove() {} },
  };
}
elems.scr = makeEl("scr");
const window = {
  location: { hash: "#screener" },
  document: {
    readyState: "complete",
    body: { appendChild() {} },
    getElementById(id) { return elems[id] || null; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    addEventListener() {},
  },
  fetch() { return Promise.resolve({ ok: true, json() { return Promise.resolve({ ok: true, tables: {} }); } }); },
  setTimeout() { return 1; },
  clearTimeout() {},
  localStorage: {
    getItem(k) { return Object.prototype.hasOwnProperty.call(ls, k) ? ls[k] : null; },
    setItem(k, v) { ls[k] = String(v); },
  },
};
window.window = window;
vm.createContext(window);
for (const p of process.argv.slice(1)) {
  vm.runInContext(fs.readFileSync(p, "utf8"), window);
}
const PD = window.DeskPicksData;
const DG = window.DeskGrid;

// 1) 9 个新列与高波/期权预设完整存在
const colKeys = PD.COLS.map(c => c.k);
for (const k of ["liq_score", "adv_usd", "spread_pct", "adr20", "atr20", "iv", "iv_rank", "rs", "rvol"]) {
  if (!colKeys.includes(k)) throw new Error("missing col " + k);
}
const presetIds = PD.PICKS_SCHEMA.presets.map(p => p.id);
if (!presetIds.includes("high_vol") || !presetIds.includes("options_watch")) {
  throw new Error("missing picks presets: " + presetIds.join(","));
}
if (PD.cellText({ symbol: "NVDA" }, { k: "adr20" }, { NVDA: { adr20: 6.21 } }, {}) !== "6.21%") {
  throw new Error("adr20 format failed");
}
if (PD.cellText({ symbol: "NVDA" }, { k: "iv" }, { NVDA: { iv: null } }, { NVDA: { iv: 42.5 } }) !== "42.5%") {
  throw new Error("live iv override failed");
}

// 2) Screener 边界：cap=100 放行、cap=99.9 淘汰、cap=null 淘汰、pct=null 淘汰今日大涨
const rows = [
  { symbol: "PASS100", name: "达标百亿" },
  { symbol: "SUB99", name: "不足百亿" },
  { symbol: "NOCAP", name: "缺市值" },
  { symbol: "LOWVOL", name: "低波防守" },
  { symbol: "WIDESP", name: "宽点差" },
];
const metrics = {
  PASS100: { mcap: 100e8, adr20: 4.5, spread_pct: 1.2, liq_score: 8, rs: 80 },
  SUB99: { mcap: 99.9e8, adr20: 9.0, spread_pct: 1.5, liq_score: 7, rs: 90 },
  NOCAP: { mcap: null, adr20: 8.0, spread_pct: 1.0, liq_score: 8, rs: 70 },
  LOWVOL: { mcap: 5000e8, adr20: 1.8, spread_pct: 0.4, liq_score: 9, rs: 30 },
  WIDESP: { mcap: 300e8, adr20: 5.0, spread_pct: 3.2, liq_score: 7, rs: 60 },
};
const quotes = {
  PASS100: { last: 100, pct: 2.0 },
  SUB99: { last: 50, pct: 3.0 },
  NOCAP: { last: 20, pct: null },
  LOWVOL: { last: 200, pct: 0.2 },
  WIDESP: { last: 80, pct: 1.5 },
};
let scrState = { preset: 0, sectors: [], cap: ["100", ""], adr20: ["3", ""], spread: ["", "2.5"], liq: ["6", ""], ivr: ["", ""], rs: ["", ""], pe: ["", ""], dy: ["", ""], up: false, page: 0 };
const ctx = {
  rows, metrics, quotes,
  getScrState: () => scrState,
  getScreeningCfg: () => ({ min_mcap_yi_usd: 150, mega_mcap_yi_usd: 2000, min_adr20_pct: 3.5, max_spread_pct: 2.5, min_liquidity_score: 6, last_scan_at: "2026-12-06 16:00 ET" }),
  isScanBusy: () => false,
  priceTone: () => "",
  fmtNum: PD.fmtNum,
  fmtPct: PD.fmtPct,
  fVol: PD.fVol,
  derived: (row, key) => PD.derived(row, key, metrics, quotes),
};
DG.renderScreener(ctx);
const matched = elems.scr._allRows.map(r => r.symbol);
if (matched.join(",") !== "PASS100") {
  throw new Error("expected only PASS100, got " + matched.join(","));
}
if (!elems.scr.innerHTML.includes("手动扫描") || !elems.scr.innerHTML.includes("阈值设置") || !elems.scr.innerHTML.includes("2026-12-06 16:00 ET")) {
  throw new Error("missing manual scan or config button in screener HTML");
}
// 动态配置检查：预设 0 应读取自定义 150 亿与 3.5%
if (elems.scr._presets[0].f.cap[0] !== "150" || elems.scr._presets[0].f.adr20[0] !== "3.5") {
  throw new Error("preset did not read dynamic screeningCfg");
}
// f.up 遇到 pct=null 必须淘汰
scrState = { preset: 3, sectors: [], cap: ["", ""], adr20: ["", ""], spread: ["", ""], liq: ["", ""], ivr: ["", ""], rs: ["", ""], pe: ["", ""], dy: ["", ""], up: true, page: 0 };
DG.renderScreener(ctx);
const upSyms = elems.scr._allRows.map(r => r.symbol);
if (upSyms.includes("NOCAP") || upSyms.includes("LOWVOL") || !upSyms.includes("PASS100")) {
  throw new Error("f.up missing pct check failed: " + upSyms.join(","));
}
console.log("ok");
"""
    proc = subprocess.run(
        [
            node,
            "-e",
            script,
            str(WEB / "static" / "desk-core.js"),
            str(WEB / "static" / "desk-table.js"),
            str(WEB / "static" / "desk-picks-data.js"),
            str(WEB / "static" / "desk-grid.js"),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout
    desk_js = (WEB / "static" / "desk.js").read_text(encoding="utf-8")
    assert "function derived(row, key)" in desk_js
    assert "PD.derived(row, key, metrics, quotes)" in desk_js
