"""ADR-0014 全市场百亿高波双轨扫描与旧 65 只主池无偏重评测试套件。"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from fastapi.testclient import TestClient

from ibkr_engine.ai_tools_core import _tool_picks_screener_rank
from ibkr_engine.constants import ALLOWED_ECLIENT_METHODS, FORBIDDEN_SUBMIT_METHODS, WRITE_ACCESS_METHODS
from ibkr_engine.ib.ibapi_scanner import SCANNER_CHANNELS
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.picks_volatility import clean_ohlcv_bars, compute_adr20
from ibkr_engine.company_names import load_company_names
from ibkr_engine.universe_scanner import (
    compute_adr5,
    compute_universe_bar_metrics,
    dedupe_dual_class,
    evaluate_high_vol_eligibility,
    is_excluded_security,
    load_largecap_universe,
    merge_universe_with_radar,
    normalize_nasdaq_symbol,
    score_universe_liquidity,
    to_yahoo_symbol,
)
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
REAL_PICKS = ROOT / "config" / "stock_picks.json"
REAL_UNIVERSE = ROOT / "config" / "universe_largecap_hv.json"
REAL_NAMES = ROOT / "config" / "company_names_zh.yaml"


class _RecorderSession:
    def __init__(self, *, auto_finish: bool = True, delay_finish: float = 0.0) -> None:
        self.calls: list[tuple[str, tuple]] = []
        self.auto_finish = auto_finish
        self.delay_finish = delay_finish
        self.broker: IbapiBroker | None = None

    def reqScannerSubscription(self, req_id, sub, filter_opts, tag_values) -> None:
        self.calls.append(("reqScannerSubscription", (req_id, sub, filter_opts, tag_values)))
        if not self.auto_finish or self.broker is None:
            return

        def _emit() -> None:
            if self.delay_finish > 0:
                time.sleep(self.delay_finish)
            sym = {"HOT_BY_VOLUME": "RKLB", "OPT_VOLUME_MOST_ACTIVE": "PLTR"}.get(sub.scanCode, "NVDA")
            detail = SimpleNamespace(
                contract=SimpleNamespace(symbol=sym),
                longName=f"{sym} Corp",
            )
            self.broker._on_scanner_data(req_id, 0, detail, "", "", "", "")
            self.broker._on_scanner_data_end(req_id)

        threading.Thread(target=_emit, daemon=True).start()

    def cancelScannerSubscription(self, req_id) -> None:
        self.calls.append(("cancelScannerSubscription", (req_id,)))

    def __getattr__(self, name: str):
        def _record(*args, **kwargs):
            self.calls.append((name, args))

        return _record


def _make_bars(
    start: date,
    n_days: int,
    *,
    base_close: float = 100.0,
    daily_amp: float = 0.05,
    recent_amp: float | None = None,
    volume: float = 5_000_000.0,
) -> list[dict]:
    out: list[dict] = []
    cur = start
    px = base_close
    while len(out) < n_days:
        if cur.weekday() < 5:
            amp = recent_amp if (recent_amp is not None and len(out) >= n_days - 5) else daily_amp
            low = round(px * (1.0 - amp * 0.5), 2)
            high = round(low * (1.0 + amp), 2)
            out.append(
                {
                    "date": cur.strftime("%Y-%m-%d"),
                    "open": round(px, 2),
                    "high": high,
                    "low": low,
                    "close": round(px * 1.001, 2),
                    "volume": volume,
                }
            )
            px *= 1.001
        cur += timedelta(days=1)
    return out


def test_l0_symbol_filters_keep_unh_and_adr_but_drop_derivatives_and_dups():
    assert normalize_nasdaq_symbol("BRK/B") == "BRK.B"
    assert to_yahoo_symbol("BRK.B") == "BRK-B"
    assert normalize_nasdaq_symbol("ORCL^D") is None

    # 单词边界防误杀：UNH / UAL / ARM / TSM 必须保留，ETF/优先股/权证/票据剔除
    assert is_excluded_security("UNH", "UnitedHealth Group Incorporated Common Stock") is False
    assert is_excluded_security("UAL", "United Airlines Holdings, Inc. Common Stock") is False
    assert is_excluded_security("ARM", "Arm Holdings plc American Depositary Shares") is False
    assert is_excluded_security("TSM", "Taiwan Semiconductor Manufacturing Company Ltd. ADR") is False
    assert is_excluded_security("ORCL^D", "Oracle Preferred Series D") is True
    assert is_excluded_security("FOOW", "Foo Corp Warrants") is True
    assert is_excluded_security("FOOU", "Foo Acquisition Corp Units") is True
    assert is_excluded_security("QQQ", "Invesco QQQ Trust", is_etf=True) is True
    assert is_excluded_security("BONDX", "Example 5.25% Notes due 2032") is True

    deduped = dedupe_dual_class(
        [
            {"symbol": "GOOG", "name": "Alphabet Inc. Class C Capital Stock", "mcap": 2_000_000_000_000, "adv_usd": 3e9},
            {"symbol": "GOOGL", "name": "Alphabet Inc. Class A Common Stock", "mcap": 2_000_000_000_000, "adv_usd": 4e9},
            {"symbol": "BRK/A", "name": "Berkshire Hathaway Inc. Class A", "mcap": 950_000_000_000, "adv_usd": 1e9},
            {"symbol": "BRK/B", "name": "Berkshire Hathaway Inc. Class B", "mcap": 950_000_000_000, "adv_usd": 2e9},
        ]
    )
    syms = {r["symbol"] for r in deduped}
    assert syms == {"GOOGL", "BRK.B"}


def test_l0_metrics_agree_with_picks_volatility_preserve_ibkr_spread_and_drop_dead_water():
    as_of = date(2026, 12, 7)
    bars_hv = _make_bars(date(2026, 7, 15), 103, base_close=100.0, daily_amp=0.05, volume=4_000_000.0)
    cleaned = clean_ohlcv_bars(bars_hv)
    m_cs = compute_universe_bar_metrics(bars_hv, as_of=as_of)
    assert m_cs["adr20"] == compute_adr20(cleaned, as_of=as_of, rth_open=False)
    assert m_cs["adr5"] == compute_adr5(cleaned, as_of=as_of, rth_open=False)
    assert m_cs["spread_source"] == "Corwin-Schultz 63日估算"

    m_ib = compute_universe_bar_metrics(
        bars_hv,
        as_of=as_of,
        existing_spread_pct=0.018,
        existing_spread_source="IBKR 盘中点差 2026-12-07",
    )
    assert m_ib["spread_pct"] == pytest.approx(0.018)
    assert m_ib["spread_source"] == "IBKR 盘中点差 2026-12-07"

    # 横盘收购死水股：前 15 天高波（ADR20 > 3%），最近 5 天收窄到 0.4%（ADR5 < 1.5%）
    bars_dead = _make_bars(date(2026, 7, 15), 103, base_close=80.0, daily_amp=0.06, recent_amp=0.004, volume=5_000_000.0)
    m_dead = compute_universe_bar_metrics(bars_dead, as_of=as_of)
    assert m_dead["adr20"] and m_dead["adr20"] >= 3.0
    assert m_dead["adr5"] is not None and m_dead["adr5"] < 1.5

    scored = score_universe_liquidity(
        [
            {"symbol": "HVOL", "mcap": 50e9, **m_ib},
            {"symbol": "DEAD", "mcap": 50e9, **m_dead},
            {"symbol": "SMLL", "mcap": 8e9, **m_ib},
        ]
    )
    by_sym = {r["symbol"]: r for r in scored}
    ok_hv, reasons_hv = evaluate_high_vol_eligibility(by_sym["HVOL"])
    ok_dead, reasons_dead = evaluate_high_vol_eligibility(by_sym["DEAD"])
    ok_small, reasons_small = evaluate_high_vol_eligibility(by_sym["SMLL"])
    assert ok_hv is True and reasons_hv == []
    assert ok_dead is False and any("死水" in r for r in reasons_dead)
    assert ok_small is False and any("市值不足" in r for r in reasons_small)


def test_l1_ibkr_scanner_mixin_readonly_cooldown_single_cancel_and_162_suppression(cfg):
    assert {"reqScannerSubscription", "cancelScannerSubscription"} <= ALLOWED_ECLIENT_METHODS
    assert not (ALLOWED_ECLIENT_METHODS & (FORBIDDEN_SUBMIT_METHODS | WRITE_ACCESS_METHODS))

    sess = _RecorderSession(auto_finish=True)
    broker = IbapiBroker(cfg, session=sess)
    sess.broker = broker
    broker._connected = True
    broker._accounts = ["DU00000000"]
    broker._last_heartbeat = time.monotonic()

    snap = broker.scanner_snapshot(min_mcap_usd=10_000_000_000.0, timeout_sec=1.5, cooldown_sec=5.0)
    assert snap["ok"] is True
    assert snap["status"] == "ok"
    assert snap["cached"] is False
    assert set(snap["scans"]) == {c for c, _ in SCANNER_CHANNELS}
    assert "RKLB" in snap["hits"] and "PLTR" in snap["hits"]
    assert "放量异动" in snap["hits"]["RKLB"]["tags"]

    req_calls = [args for name, args in sess.calls if name == "reqScannerSubscription"]
    cancel_calls = [args for name, args in sess.calls if name == "cancelScannerSubscription"]
    assert len(req_calls) == 4
    assert len(cancel_calls) == 4
    # 关键约束：usdMarketCapAbove 以真实美元值传给 IBKR（百亿美元为 10000000000），且不得发出任何行情/K线请求
    for _rid, sub, _opts, tag_vals in req_calls:
        assert sub.instrument == "STK"
        assert sub.locationCode == "STK.US.MAJOR"
        assert [(tv.tag, tv.value) for tv in tag_vals] == [("usdMarketCapAbove", "10000000000")]
    assert not any(name in {"reqMktData", "reqHistoricalData"} for name, _ in sess.calls)

    # 迟到 162 scanner subscription cancelled 必须被静音消警，不进 alarms
    req_id_1 = req_calls[0][0]
    before_suppressed = broker._suppressed_late_cancel_errors
    broker.on_ib_error(req_id_1, 162, "Historical Market Data Service error message:API scanner subscription cancelled")
    assert broker._suppressed_late_cancel_errors == before_suppressed + 1
    assert broker.monitor.snapshot().get("active_alarm_count", 0) == 0

    # 5 秒冷却期内连点只返回内存缓存，不重复发 reqScannerSubscription
    snap2 = broker.scanner_snapshot(min_mcap_usd=10_000_000_000.0, timeout_sec=1.5, cooldown_sec=5.0)
    assert snap2["cached"] is True
    assert len([c for c in sess.calls if c[0] == "reqScannerSubscription"]) == 4

    # 超时未返回也必须在 finally 中对每路仅撤一次
    sess_t = _RecorderSession(auto_finish=False)
    broker_t = IbapiBroker(cfg, session=sess_t)
    broker_t._connected = True
    broker_t._accounts = ["DU00000000"]
    broker_t._last_heartbeat = time.monotonic()
    snap_t = broker_t.scanner_snapshot(scan_codes=["HOT_BY_VOLUME", "OPT_VOLUME_MOST_ACTIVE"], timeout_sec=0.22, cooldown_sec=0.0)
    assert len([c for c in sess_t.calls if c[0] == "reqScannerSubscription"]) == 2
    assert len([c for c in sess_t.calls if c[0] == "cancelScannerSubscription"]) == 2
    assert snap_t["ok"] is True and snap_t["hits"] == {}


def test_http_universe_routes_ai_tool_and_manual_watch_isolation(engine, fake):
    u_file = engine.cfg.data_dir / "universe_sample.json"
    u_file.write_text(
        json.dumps(
            {
                "version": 1,
                "generated_at": "2026-12-07T08:30:00-05:00",
                "data_as_of": "2026-12-06",
                "rows": [
                    {
                        "symbol": "RKLB",
                        "name": "Rocket Lab USA, Inc.",
                        "name_zh": "火箭实验室",
                        "sector": "工业",
                        "industry": "工业 / Aerospace",
                        "bucket": "AI 产业链",
                        "mcap": 15_000_000_000,
                        "adr20": 7.2,
                        "adr5": 5.8,
                        "atr20": 7.5,
                        "rs": 88.0,
                        "rvol": 1.8,
                        "adv_usd": 320_000_000,
                        "avg_volume": 12_000_000,
                        "spread_pct": 0.09,
                        "liq_score": 9,
                        "eligible": True,
                    },
                    {
                        "symbol": "PLTR",
                        "name": "Palantir Technologies Inc.",
                        "name_zh": "Palantir",
                        "sector": "科技",
                        "industry": "科技 / Software",
                        "bucket": "AI 产业链",
                        "mcap": 180_000_000_000,
                        "adr20": 5.1,
                        "adr5": 4.2,
                        "atr20": 5.3,
                        "rs": 92.0,
                        "rvol": 1.6,
                        "adv_usd": 3_500_000_000,
                        "avg_volume": 45_000_000,
                        "spread_pct": 0.03,
                        "liq_score": 10,
                        "eligible": True,
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    engine.cfg = replace(engine.cfg, stock_picks_path=REAL_PICKS, universe_largecap_path=u_file)
    engine.start()
    client = TestClient(create_app(engine))

    # 1) 在线态：GET 只读 L0，POST universe-scan 合流 L1 雷达标签，不触发 detail_feed
    fake.set_scanner_results(
        {"HOT_BY_VOLUME": ["RKLB", "NEWBIE"], "OPT_VOLUME_MOST_ACTIVE": ["PLTR"]},
    )
    fake.set_contract_choices(
        "NEWBIE",
        [{"con_id": 990001, "symbol": "NEWBIE", "sec_type": "STK", "primary_exchange": "NASDAQ", "company": "Newbie Corp"}],
    )
    before_detail = (len(fake.detail_wanted), len(fake._detail), len(fake._detail_lines))
    r_get = client.get("/api/picks/universe")
    assert r_get.status_code == 200
    d_get = r_get.json()
    assert d_get["ok"] is True and d_get["total"] == 2
    assert d_get["radar_status"] == "idle"

    r_scan = client.post("/api/picks/universe-scan")
    assert r_scan.status_code == 200
    d_scan = r_scan.json()
    assert d_scan["ok"] is True
    assert d_scan["radar_status"] == "ok"
    assert d_scan["radar_hit_count"] == 3
    by_sym = {row["symbol"]: row for row in d_scan["rows"]}
    assert "放量异动" in by_sym["RKLB"]["in_play_tags"]
    assert by_sym["NEWBIE"]["radar_only"] is True and by_sym["NEWBIE"]["in_pool"] is False
    assert (len(fake.detail_wanted), len(fake._detail), len(fake._detail_lines)) == before_detail
    assert len(fake.scanner_calls) == 1

    # 2) 单向人工 + 关注（写入 watchlist_panel，不篡改常驻 stock_picks.json）
    picks_before = REAL_PICKS.read_text(encoding="utf-8")
    r_watch = client.post("/api/watchlist", json={"symbol": "NEWBIE", "auto_pick": True})
    assert r_watch.status_code == 200 and r_watch.json()["ok"] is True
    assert "NEWBIE" in engine.watchlist_public()["symbols"]
    assert REAL_PICKS.read_text(encoding="utf-8") == picks_before

    # 3) 只读 AI 工具 scope="universe" 支持全市场高波榜与排序
    ai_res = _tool_picks_screener_rank(
        engine,
        {"scope": "universe", "preset": "high_vol_large_cap", "sort_by": "adr20", "limit": 5},
    )
    assert ai_res["ok"] is True and ai_res["scope"] == "universe"
    assert [r["symbol"] for r in ai_res["rows"]] == ["RKLB", "PLTR"]

    # 4) 离线降级：网关断开后 POST universe-scan 自动降级 offline_l0_only，仍返回 200 与 L0 数据
    fake.disconnect()
    r_off = client.post("/api/picks/universe-scan")
    assert r_off.status_code == 200
    d_off = r_off.json()
    assert d_off["ok"] is True
    assert d_off["radar_status"] == "offline_l0_only"
    assert d_off["total"] == 2

    # verify pure merge_universe_with_radar helper does not mutate inputs
    base_doc = load_largecap_universe(u_file)
    joined = merge_universe_with_radar(base_doc, None, picks_syms={"PLTR"}, watch_syms={"RKLB"})
    assert joined["total"] == 2
    assert {r["symbol"]: (r["in_pool"], r["in_watch"]) for r in joined["rows"]} == {
        "RKLB": (False, True),
        "PLTR": (True, False),
    }


def test_real_universe_and_unbiased_rebuilt_pool_integrity():
    u_doc = load_largecap_universe(REAL_UNIVERSE)
    assert u_doc["ok"] is True
    assert u_doc["total"] >= 700
    u_syms = {r["symbol"]: r for r in u_doc["rows"]}
    # 核心百亿常见普通股与 ADR 不得被正则误删
    for core_sym in ("UNH", "UAL", "TSM", "ARM", "BABA", "NVDA", "TSLA", "MU", "PLTR", "RKLB"):
        assert core_sym in u_syms, core_sym
        assert float(u_syms[core_sym]["mcap"]) >= 10_000_000_000.0

    picks = json.loads(REAL_PICKS.read_text(encoding="utf-8"))
    pick_syms = {s["symbol"] for s in picks["stocks"]}
    assert len(pick_syms) >= 41
    # 旧 65 只免检包袱中低波或不足百亿标的必须已被无偏淘汰
    for eliminated in ("AAPL", "MSFT", "JPM", "DUK", "ZION", "OKLO", "SMR"):
        assert eliminated not in pick_syms, eliminated
    assert picks.get("watchlist") and any(w.get("symbol") == "NOK" for w in picks["watchlist"])

    # 所有主池 + watchlist 标的都已在 company_names_zh.yaml 对齐
    names_raw = yaml.safe_load(REAL_NAMES.read_text(encoding="utf-8"))
    table = load_company_names(REAL_NAMES)
    assert isinstance(names_raw, dict)
    for sym in pick_syms | {"NOK"}:
        assert sym in table and table[sym].en, sym


def test_desk_bridge_exposes_universe_hooks_and_preset_cleanup():
    """防止 screenerCtx 调用 deskBridge() 时漏掉全市场雷达回调（18789 浏览器端到端回归）。"""
    static_dir = ROOT / "src" / "ibkr_engine" / "web" / "static"
    desk_js = (static_dir / "desk.js").read_text(encoding="utf-8")
    bridge_body = desk_js.split("function deskBridge()", 1)[1].split("function visibleRows()", 1)[0]
    for required in (
        "getUniverseDoc:",
        "isUniverseBusy:",
        "isUniverseRadarBusy:",
        "getUniverseWatchMsg:",
        "fetchUniverse:",
        "runUniverseRadarScan:",
    ):
        assert required in bridge_body, required

    grid_js = (static_dir / "desk-grid.js").read_text(encoding="utf-8")
    assert "_autoUniPreset" in grid_js
    assert 'nextSource === "picks" && scrState._autoUniPreset' in grid_js
