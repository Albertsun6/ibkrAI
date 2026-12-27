"""分支 1/2/3 与消息中心升级专项回归测试。"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from ibkr_engine.api_health import ApiHealthTracker
from ibkr_engine.chart_math import annotate
from ibkr_engine.constants import DEFAULT_PACING_PER_MIN, DEFAULT_PACING_PER_SEC
from ibkr_engine.ib import detail_feed
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.models import Position

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
STATIC = WEB / "static"


def test_ib2150_silenced_and_ib2148_redacted_migrated_and_deduped(tmp_path, engine):
    anom_path = tmp_path / "api_anomalies.json"
    now_iso = datetime.now(timezone.utc).isoformat()
    anom_path.write_text(
        json.dumps(
            {
                "updated_at": now_iso,
                "anomalies": [
                    {
                        "key": "ib:2150:global",
                        "source": "ibkr",
                        "category": "unknown_new_code",
                        "severity": "alarm",
                        "code": "2150",
                        "count": 2,
                        "first_at": now_iso,
                        "last_at": now_iso,
                        "sample_message": "Invalid position trade derived value",
                    },
                    {
                        "key": "ib:2148:global",
                        "source": "ibkr",
                        "category": "unknown_new_code",
                        "severity": "alarm",
                        "code": "2148",
                        "count": 1,
                        "first_at": now_iso,
                        "last_at": now_iso,
                        "sample_message": "ALERT: Account " + "DU" + "00000000 Margin Cushion level less than 10%",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    tracker = ApiHealthTracker(tmp_path)
    # 2150 启动迁移已被清理；2148 已迁移且账户号脱敏，且不再触发 degraded
    assert tracker.record_ib_error(2150, "Invalid position trade derived value") is None
    snap = tracker.snapshot()
    codes = [r["code"] for r in snap["anomalies"]]
    assert "2150" not in codes
    assert "2148" in codes
    rec_2148 = next(r for r in snap["anomalies"] if r["code"] == "2148")
    assert ("DU" + "00000000") not in rec_2148["sample_message"]
    assert "[账户]" in rec_2148["sample_message"]
    assert tracker.summary()["status"] == "ok"
    assert tracker.summary()["unknown_code_count"] == 0

    # 引擎自有 margin:* 未激活且缓冲 < 10.5% 时，输出独立 key 中文提醒（不含建议/请查看）
    items = tracker.alarm_items(has_engine_margin_alarm=False, cushion=0.08)
    assert len(items) == 1
    assert items[0]["key"] == "ib-2148:cushion"
    assert not items[0]["key"].startswith("margin:")
    assert "10%" in items[0]["message"]
    assert "建议" not in items[0]["message"] and "请查看" not in items[0]["message"]

    # 引擎自有 margin:* 已激活或缓冲恢复 >= 10.5% 时去重抑制
    assert tracker.alarm_items(has_engine_margin_alarm=True, cushion=0.08) == []
    assert tracker.alarm_items(has_engine_margin_alarm=False, cushion=0.15) == []

    # 历史 engine.db 中残留的 api-unknown:2148/2150 经 _sync_alarms 自动退役
    engine.store.sync_alarm_notices(
        [
            {"key": "api-unknown:2150", "code": 2150, "kind": "alarm", "message": "旧 2150"},
            {"key": "api-unknown:2148", "code": 2148, "kind": "alarm", "message": "旧 2148"},
        ]
    )
    assert len(engine.store.list_alarm_notices()) == 2
    engine.api_health = tracker
    engine.start()
    engine.tick()
    remaining_keys = {row["alarm_key"] for row in engine.store.list_alarm_notices()}
    assert "api-unknown:2150" not in remaining_keys
    assert "api-unknown:2148" not in remaining_keys


def test_option_greeks_model_tick_13_and_83_protected_from_non_model_and_none(cfg):
    broker = IbapiBroker(cfg, session=object())
    pos = Position(
        symbol="NVDA",
        con_id=9001,
        qty=2.0,
        avg_cost=5.0,
        market_price=5.5,
        market_value=1100.0,
        unrealized_pnl=100.0,
        sec_type="OPT",
        expiry="20261218",
        strike=140.0,
        right="C",
        multiplier=100,
    )
    broker._positions["NVDA:9001"] = pos
    broker._greeks_req[701] = 9001

    # 先收到 tick 13 模型值
    broker._on_option_greeks(701, 0.55, 0.04, -0.12, 0.18, tick_type=13)
    cur = broker._positions["NVDA:9001"]
    assert cur.delta == pytest.approx(0.55)
    assert cur.gamma == pytest.approx(0.04)

    # 后到 tick 12 (LAST) 过期值或 sentinel (-2 / None) 不得覆盖模型值
    broker._on_option_greeks(701, 0.21, 0.01, -0.05, 0.09, tick_type=12)
    cur2 = broker._positions["NVDA:9001"]
    assert cur2.delta == pytest.approx(0.55)
    assert cur2.theta == pytest.approx(-0.12)

    # tick 83 (DELAYED_MODEL) 更新非空字段，None 字段保留原值不擦除
    broker._on_option_greeks(701, 0.58, None, -0.11, None, tick_type=83)
    cur3 = broker._positions["NVDA:9001"]
    assert cur3.delta == pytest.approx(0.58)
    assert cur3.gamma == pytest.approx(0.04)
    assert cur3.theta == pytest.approx(-0.11)
    assert cur3.vega == pytest.approx(0.18)


def test_refresh_existing_spreads_preserves_all_groups():
    script_path = ROOT.parent / "screening" / "picks" / "refresh_existing_spreads.py"
    spec = importlib.util.spec_from_file_location("refresh_existing_spreads", script_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)

    picks_doc = json.loads((ROOT / "config" / "stock_picks.json").read_text(encoding="utf-8"))
    quotes_doc = {
        "session_date": "2026-12-07",
        "samples": 3,
        "quotes": {
            "NVDA": {"spread_pct": 0.015, "n": 3},
            "TSLA": {"spread_pct": 0.042, "n": 3},
        },
    }
    merged, updated, total = mod.apply_live_spreads(picks_doc, quotes_doc)
    assert updated == 2
    assert total >= len(picks_doc["stocks"])
    assert len(merged["stocks"]) == len(picks_doc["stocks"])
    assert [s["symbol"] for s in merged["stocks"]] == [s["symbol"] for s in picks_doc["stocks"]]
    nvda = next(s for s in merged["stocks"] if s["symbol"] == "NVDA")
    assert nvda["spread_pct"] == pytest.approx(0.015)
    assert "2026-12-07" in nvda["spread_source"]


def test_refresh_existing_spreads_ibkr_sampler_batches_and_releases_lease():
    script_path = ROOT.parent / "screening" / "picks" / "refresh_existing_spreads.py"
    spec = importlib.util.spec_from_file_location("refresh_existing_spreads_ibkr", script_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)

    calls: list[tuple[str, str, dict | None]] = []
    sample_idx = {"NVDA": 0, "AAPL": 0, "JPM": 0}
    series = {
        "NVDA": [(100.00, 100.02), (100.00, 100.01), (100.00, 100.03)],
        "AAPL": [(200.00, 200.04), (200.00, 200.02), (200.00, 200.06)],
        "JPM": [(300.00, 300.30), (300.00, 300.15), (300.00, 300.45)],
    }

    def fake_http(url: str, *, method: str = "GET", payload: dict | None = None, timeout: float = 8.0):
        calls.append((method, url, payload))
        if method == "POST" and url.endswith("/api/picks/presence"):
            return {"ok": True}
        if method == "GET" and "/api/picks/quotes" in url:
            if "symbols=" not in url:
                return {
                    "ok": True,
                    "connected": True,
                    "session": {"kind": "rth", "closed": False, "trade_date": "2026-12-07"},
                    "rows": [],
                }
            rows = []
            for sym in ("NVDA", "AAPL", "JPM", "DEL"):
                if sym in url:
                    if sym == "DEL":
                        rows.append({"symbol": "DEL", "bid": 10.0, "ask": 10.01, "delayed": True, "stale": False})
                    else:
                        idx = sample_idx[sym]
                        sample_idx[sym] += 1
                        b, a = series[sym][idx]
                        rows.append({"symbol": sym, "bid": b, "ask": a, "delayed": False, "stale": False})
            return {"ok": True, "connected": True, "rows": rows}
        raise AssertionError(f"unexpected call: {method} {url}")

    qdoc = mod.sample_ibkr_engine_quotes(
        ["NVDA", "AAPL", "DEL", "JPM"],
        batch_size=2,
        warmup_s=0.0,
        samples=3,
        sample_gap_s=0.0,
        batch_cooldown_s=0.0,
        http_json_fn=fake_http,
        sleep_fn=lambda _: None,
    )
    assert qdoc["source"] == "ibkr"
    assert qdoc["session_date"] == "2026-12-07"
    assert qdoc["market_states"] == ["REGULAR"]
    assert "DEL" not in qdoc["quotes"]
    assert qdoc["quotes"]["NVDA"]["spread_pct"] == pytest.approx((0.02 / 100.01) * 100.0, rel=1e-4)
    assert qdoc["quotes"]["AAPL"]["spread_pct"] == pytest.approx((0.04 / 200.02) * 100.0, rel=1e-4)
    assert qdoc["quotes"]["JPM"]["spread_pct"] == pytest.approx((0.30 / 300.15) * 100.0, rel=1e-4)

    presence_posts = [p for m, u, p in calls if m == "POST" and u.endswith("/api/picks/presence")]
    assert [bool(p["active"]) for p in presence_posts] == [True, False, True, False]
    assert all(p["tab_id"] == mod.SAMPLER_TAB_ID for p in presence_posts)

    # 异常中断时 finally 仍必须释放 active=False 租约
    release_seen: list[bool] = []

    def boom_http(url: str, *, method: str = "GET", payload: dict | None = None, timeout: float = 8.0):
        if method == "GET" and "symbols=" not in url:
            return {"ok": True, "connected": True, "session": {"kind": "rth", "closed": False, "trade_date": "2026-12-07"}}
        if method == "POST" and url.endswith("/api/picks/presence"):
            release_seen.append(bool((payload or {}).get("active")))
            return {"ok": True}
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        mod.sample_ibkr_engine_quotes(
            ["NVDA"],
            warmup_s=0.0,
            samples=1,
            sample_gap_s=0.0,
            http_json_fn=boom_http,
            sleep_fn=lambda _: None,
        )
    assert release_seen == [True, False]

    # apply_live_spreads 对 source="ibkr" 使用 IBKR 盘中实时报价标签，按每股有效样本数标注且不覆盖 data_as_of
    picks_before = {
        "data_as_of": "2026-12-06",
        "stocks": [
            {"symbol": "NVDA", "spread_pct": 0.9, "spread_source": "旧"},
            {"symbol": "BADNAN", "spread_pct": 1.2, "spread_source": "Corwin-Schultz 63日估算"},
        ],
        "watchlist": [],
    }
    qdoc_mix = {
        "source": "ibkr",
        "session_date": "2026-12-07",
        "samples": 3,
        "quotes": {
            "NVDA": {"spread_pct": 0.015, "n": 2},
            "BADNAN": {"spread_pct": float("nan"), "n": 1},
        },
    }
    merged, updated, total = mod.apply_live_spreads(picks_before, qdoc_mix)
    assert updated == 1 and total == 2
    assert merged["data_as_of"] == "2026-12-06"
    assert merged["spread_as_of"] == "2026-12-07"
    assert "IBKR 盘中实时报价" in merged["stocks"][0]["spread_source"]
    assert "2 次取中间值" in merged["stocks"][0]["spread_source"]
    assert merged["stocks"][1]["spread_source"] == "Corwin-Schultz 63日估算"
    assert "IBKR 盘中实时报价" in merged["spread_status"]
    assert mod._calc_spread_pct(float("nan"), 100.0) is None
    assert mod._calc_spread_pct(100.0, float("inf")) is None

    # 盘中采样期间若会话切换为非 RTH（如收盘）必须中止
    def closed_midway_http(url: str, *, method: str = "GET", payload: dict | None = None, timeout: float = 8.0):
        if method == "GET" and "symbols=" not in url:
            return {"ok": True, "connected": True, "session": {"kind": "rth", "closed": False, "trade_date": "2026-12-07"}}
        if method == "POST" and url.endswith("/api/picks/presence"):
            return {"ok": True, "symbols": ["NVDA"]}
        if method == "GET" and "symbols=" in url:
            return {"ok": True, "connected": True, "session": {"kind": "post", "closed": False, "trade_date": "2026-12-07"}, "rows": []}
        raise AssertionError(url)

    with pytest.raises(RuntimeError, match="离开 RTH"):
        mod.sample_ibkr_engine_quotes(
            ["NVDA"],
            warmup_s=0.0,
            samples=1,
            sample_gap_s=0.0,
            http_json_fn=closed_midway_http,
            sleep_fn=lambda _: None,
        )


def test_chart_vma_and_alert_line_and_notices_tabs_node():
    bars = [
        {"date": f"2026-11-{i+1:02d}", "open": 100 + i, "high": 102 + i, "low": 99 + i, "close": 101 + i, "volume": 1000 + i * 100}
        for i in range(25)
    ]
    enriched = annotate(bars, volume_lot=False, line=False)
    assert enriched[4]["vma5"] is not None
    assert enriched[19]["vma20"] is not None
    assert enriched[24]["vma5"] == pytest.approx((3000 + 3100 + 3200 + 3300 + 3400) / 5)

    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const bars = JSON.parse(process.argv[1]);
const sandbox = {
  window: {},
  location: { hash: "" },
  addEventListener() {},
  removeEventListener() {},
  document: { readyState: "complete", addEventListener() {}, getElementById() { return null; } }
};
sandbox.window = sandbox;
vm.runInNewContext(fs.readFileSync(process.argv[2].replace("stock-detail.js", "stock-detail-chart.js"), "utf8"), sandbox, { filename: "stock-detail-chart.js" });
vm.runInNewContext(fs.readFileSync(process.argv[2], "utf8"), sandbox, { filename: "stock-detail.js" });
const svg = sandbox.StockDetail.chartSvg(bars, { line: false, prev_close: 100 }, 0, {
  w: 680, h: 320, sub: "vol", overlay: "ma",
  refLines: [{ kind: "alert", price: 112.5, label: "预警 112.50" }]
});
if (!svg.includes("sd-vma5") || !svg.includes("sd-vma20")) throw new Error("missing vol MA paths");
if (!svg.includes("sd-ref-alert") || !svg.includes("预警 112.50")) throw new Error("missing alert ref line");
console.log("ok");
"""
    proc = subprocess.run(
        [node, "-e", script, json.dumps(enriched), str(STATIC / "stock-detail.js")],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout


def test_engine_yaml_pacing_matches_constants_adr0013(cfg):
    raw = yaml.safe_load((ROOT / "defaults" / "engine.yaml").read_text(encoding="utf-8"))
    ib_raw = raw["ib"]
    assert float(ib_raw["pacing_per_sec"]) == pytest.approx(DEFAULT_PACING_PER_SEC)
    assert float(ib_raw["pacing_per_min"]) == pytest.approx(DEFAULT_PACING_PER_MIN)
    assert cfg.pacing_per_sec == pytest.approx(DEFAULT_PACING_PER_SEC)
    assert cfg.pacing_per_min == pytest.approx(DEFAULT_PACING_PER_MIN)


def test_ib2151_ib2110_and_162_hist_cancel_governance(tmp_path, engine, cfg):
    anom_path = tmp_path / "api_anomalies.json"
    now_iso = datetime.now(timezone.utc).isoformat()
    anom_path.write_text(
        json.dumps(
            {
                "updated_at": now_iso,
                "anomalies": [
                    {
                        "key": "ib:2151:global",
                        "source": "ibkr",
                        "category": "unknown_new_code",
                        "severity": "alarm",
                        "code": "2151",
                        "count": 4,
                        "first_at": now_iso,
                        "last_at": now_iso,
                        "sample_message": "Positions info is not available yet.",
                    },
                    {
                        "key": "ib:2110:global",
                        "source": "ibkr",
                        "category": "unknown_new_code",
                        "severity": "alarm",
                        "code": "2110",
                        "count": 2,
                        "first_at": now_iso,
                        "last_at": now_iso,
                        "sample_message": "Connectivity between Trader Workstation and server is broken. It will be restored automatically.",
                    },
                    {
                        "key": "ib:162:global",
                        "source": "ibkr",
                        "category": "pacing_or_cap",
                        "severity": "warn",
                        "code": "162",
                        "count": 32,
                        "first_at": now_iso,
                        "last_at": now_iso,
                        "sample_message": "Historical Market Data Service error message:API historical data query cancelled: 1052",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    tracker = ApiHealthTracker(tmp_path)
    snap = tracker.snapshot()
    by_code = {r["code"]: r for r in snap["anomalies"]}
    assert "2151" not in by_code
    assert "162" not in by_code
    assert "2110" in by_code
    assert by_code["2110"]["category"] == "connectivity"
    assert by_code["2110"]["severity"] == "warn"
    assert tracker.summary()["unknown_code_count"] == 0
    assert tracker.summary()["status"] == "ok"

    # 新到 2151 与主动取消历史查询 162 均不写入；真实 162 pacing 正常落盘
    assert tracker.record_ib_error(2151, "Positions info is not available yet.") is None
    assert (
        tracker.record_ib_error(
            162,
            "Historical Market Data Service error message:API historical data query cancelled: 1052",
            req_id=1052,
        )
        is None
    )
    real_162 = tracker.record_ib_error(
        162,
        "Historical Market Data Service error message:Historical data request pacing violation",
        req_id=1053,
        symbol="AAPL",
    )
    assert real_162 is not None
    assert real_162["category"] == "pacing_or_cap"
    assert real_162["severity"] == "warn"

    # 历史 engine.db 中残留的 api-unknown:2151/2110 经 tick 自动退役
    retired_keys = set(tracker.known_retired_unknown_keys())
    assert {"api-unknown:2151", "api-unknown:2110"}.issubset(retired_keys)
    engine.store.sync_alarm_notices(
        [
            {"key": "api-unknown:2151", "code": 2151, "kind": "alarm", "message": "旧 2151"},
            {"key": "api-unknown:2110", "code": 2110, "kind": "alarm", "message": "旧 2110"},
        ]
    )
    engine.api_health = tracker
    engine.start()
    engine.tick()
    remaining_keys = {row["alarm_key"] for row in engine.store.list_alarm_notices()}
    assert "api-unknown:2151" not in remaining_keys
    assert "api-unknown:2110" not in remaining_keys

    # IbapiBroker 主动 cancelHistoricalData 后收到迟到 162：静默压制、不污订单消息、不写 api_health
    class _FakeSess:
        def __init__(self):
            self.cancelled = []

        def cancelHistoricalData(self, req_id: int) -> None:
            self.cancelled.append(req_id)

    sess = _FakeSess()
    broker = IbapiBroker(cfg, session=sess)
    broker._session = sess
    broker._connected = True
    broker._socket_dead = False
    assert broker._send("cancelHistoricalData", 1052) is True
    assert sess.cancelled == [1052]
    assert 1052 in broker._recent_cancelled_mkt
    before_anomalies = len(broker.api_health.snapshot()["anomalies"])
    broker.on_ib_error(
        1052,
        162,
        "Historical Market Data Service error message:API historical data query cancelled: 1052",
    )
    assert broker._suppressed_late_cancel_errors == 1
    assert len(broker.api_health.snapshot()["anomalies"]) == before_anomalies
    assert 1052 not in broker.order_warnings()

    # detail_feed 不将主动取消历史查询 162 误判为权限缺失
    assert (
        detail_feed._is_permission_error(
            162, "Historical Market Data Service error message:API historical data query cancelled: 1052"
        )
        is False
    )
    assert (
        detail_feed._is_permission_error(
            162, "Historical Market Data Service error message:No market data permissions"
        )
        is True
    )
