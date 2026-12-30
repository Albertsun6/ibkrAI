"""2026-12-31 复评查出、核实属实的问题，每条留一个会在旧代码上失败的检查（全是虚构数据）。"""

from __future__ import annotations

from datetime import datetime
import json
import shutil
import subprocess
import threading
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from ibkr_engine.db import init_db, transaction
from ibkr_engine.order_preview import canonicalize_ticket_payload, frozen_payload_from_prepared, ticket_digest
from ibkr_engine.trader_reports import ET, build_subbook_report

STATIC = Path(__file__).resolve().parents[1] / "src/ibkr_engine/web/static"


def test_failed_write_in_a_worker_thread_does_not_lock_the_book(tmp_path):
    """写到一半出错，变量跟着异常回到主线程才回收：锁也要当场放掉，不然整个程序卡死。"""
    conn = init_db(tmp_path / "engine.db")
    box = []

    def work():
        try:
            with transaction(conn):
                cur = conn.execute("INSERT INTO engine_meta(key, value) VALUES ('k', 'v')")
                raise ValueError(cur.rowcount)
        except ValueError as exc:
            box.append(exc)

    t = threading.Thread(target=work)
    t.start()
    t.join()
    got = []
    reader = threading.Thread(target=lambda: got.append(conn.execute("SELECT COUNT(*) FROM engine_meta WHERE key='k'").fetchone()[0]), daemon=True)
    reader.start()
    reader.join(3)
    assert got == [0], "账本锁没有放开"


# ---------- 报单 ----------
def test_algo_choice_survives_the_preview():
    raw = {"symbol": "ABC", "side": "BUY", "qty": 1, "order_type": "LMT", "limit_price": 10}
    prepared = NS(symbol="ABC", side="BUY", qty=1, order_type="LMT", limit_price=10, use_price_mgmt_algo=None, algo_strategy="Adaptive", adaptive_priority="Urgent")
    frozen = frozen_payload_from_prepared(raw, prepared)
    assert (frozen["algo_strategy"], frozen["adaptive_priority"]) == ("Adaptive", "Urgent")
    assert ticket_digest(canonicalize_ticket_payload(frozen)) != ticket_digest(canonicalize_ticket_payload({**frozen, "algo_strategy": "", "adaptive_priority": ""}))
    prepared.use_price_mgmt_algo, prepared.algo_strategy = True, ""
    assert frozen_payload_from_prepared(raw, prepared)["use_price_mgmt_algo"] is True


def test_cancel_after_the_parent_filled_waits_for_the_children(store):
    from ibkr_engine.trading.order_ack import finalize_cancel_ack

    asked = []

    class Broker:
        def wait_order_ack(self, oid, timeout=3.0):
            asked.append(oid)
            return {"ack_cancel_fail": "Error 161 not cancellable"} if oid == 101 else None

        def request_open_orders(self, force=False):
            return True

    out = finalize_cancel_ack(
        Broker(), store, draft_id="d", order_id=100, actor="panel", channel="panel", targets=[101, 102], parent_filled=True, parent_id=100,
        outcome_dict={"ok": True, "status": "cancel_sent", "message": "", "warnings": []},
    )
    assert asked == [101] and out["ok"] is False


@pytest.mark.parametrize("ask, mark", [("request_open_orders", "_orders_snapshot"), ("request_completed_orders", "_completed_orders_snapshot")])
def test_refused_refresh_is_not_left_as_syncing(cfg, ask, mark):
    from ibkr_engine.ib.ibapi_session import IbapiBroker

    broker = IbapiBroker(cfg, session=NS(isConnected=lambda: True))
    broker._connected, broker._session = True, NS(isConnected=lambda: True)
    setattr(broker, mark, None)
    broker._send = lambda *a, **k: False
    broker.is_connected = lambda: True
    assert getattr(broker, ask)(force=True) is False and getattr(broker, mark) is None
    broker._send = lambda *a, **k: True
    assert getattr(broker, ask)(force=True) is True and getattr(broker, mark) is not None


@pytest.mark.parametrize("kind", ["MKT", "STP", "LIT", "MIT", "LOC", "MOC", "STP LMT", "LMT"])
def test_max_quantity_can_be_tried_for_every_type(monkeypatch, kind):
    from ibkr_engine.trading import flatten_max, submit

    seen = []

    def detail(store, cfg, client, draft, *, actor):
        order = submit._build_order(draft, submit.SubmitPermit("d", "whatif", 1, True, channel="panel"))
        seen.append(order)
        return NS(ok=True, meta={}, message=""), {}

    monkeypatch.setattr(submit, "preview_what_if_detail", detail)
    rt = NS(store=None, cfg=None, order_client=None, broker=None)
    ok, *_ = flatten_max._probe_whatif(
        rt, symbol="ABC", con_id=1, primary_exchange="X", side="BUY", qty=1, order_type=kind, limit_price=10.0, tif="DAY", outside_rth=False, actor="panel", stop_price=9.0,
    )
    assert ok and seen[0].orderType == kind
    if kind in {"STP", "STP LMT", "LIT", "MIT"}:
        assert seen[0].auxPrice == 9.0


def test_flatten_says_trading_is_off_instead_of_crashing(monkeypatch):
    from ibkr_engine.trading import confirm_token, flatten_gate, order_ack, submit

    monkeypatch.setattr(submit, "_open_confirmed", lambda *a, **k: (NS(extra={}), None))
    monkeypatch.setattr(submit, "_ticket_owner_block", lambda *a: "")
    monkeypatch.setattr(order_ack, "paper_account_guard_error", lambda *a: "")
    monkeypatch.setattr(confirm_token, "consume_confirm_token", lambda *a, **k: "")
    store = NS(clock=NS(now_utc=lambda: datetime.now(ET)))
    assert flatten_gate.flatten_precheck_reason(store, NS(trading_enabled=False), None, "d", {})


# ---------- 账目 ----------
def _x(eid, side, qty, price, day, symbol="ABC", **kw):
    return {
        "exec_id": eid, "perm_id": abs(hash(eid)) % 10**8 + 1, "symbol": symbol, "side": side, "qty": qty, "price": price, "commission": 0.0,
        "realized_pnl": 0.0, "currency": "USD", "multiplier": 1.0, "sec_type": "STK", "exec_time": f"{day}T15:00:00+00:00", "trade_date": day,
        "exchange": "ARCA", "fx_rate_to_base": 1.0, **kw,
    }  # fmt: skip


def _report(execs, **kw):
    return build_subbook_report(
        raw_executions=execs, manual_pairings=None, assignments={}, trader_config={}, settlements=[], start_str="2026-01-01", end_str="2026-12-31", trader_filter="all", **kw,
    )


def test_one_stock_report_does_not_show_other_stocks_open_pnl():
    live = [{"symbol": s, "sec_type": "STK", "currency": "USD", "qty": 10, "avg_cost": 10.0, "market_price": 10.0 + up, "unrealized_pnl": 10.0 * up} for s, up in (("ABC", 1), ("XYZ", 5))]
    execs = [_x("a.01", "BOT", 10, 10, "2026-09-01"), _x("x.01", "BOT", 10, 10, "2026-09-01", "XYZ")]
    both, one = _report(execs, live_positions=live), _report(execs, live_positions=live, symbol_filter="ABC")
    assert both["cards"]["all"]["unrealized_pnl_usd"] == pytest.approx(60)
    assert one["cards"]["all"]["unrealized_pnl_usd"] == pytest.approx(10) == one["open_summary"]["unrealized_pnl_usd"]


def test_todays_broker_number_is_not_compared_with_an_earlier_day():
    execs = [_x("a.01", "BOT", 10, 10, "2026-09-01"), _x("a.02", "SLD", 10, 20, "2026-09-02", realized_pnl=100.0)]
    assert _report(execs, live_positions=[], broker_daily_realized_usd=0.0)["reconcile"]["has_gap"] is False
    # 休市日券商还留着上个交易日的数：不算差。今天在别处平了仓、这边一笔都没收到：要报差
    assert _report(execs, live_positions=[], broker_daily_realized_usd=100.0)["reconcile"]["has_gap"] is False
    assert _report(execs, live_positions=[], broker_daily_realized_usd=-40.0)["reconcile"]["gap_usd"] == pytest.approx(-40)
    today = datetime.now(ET).date().isoformat()
    execs[1] = _x("a.02", "SLD", 10, 20, today, realized_pnl=100.0)
    kw = {"live_positions": [], "broker_daily_realized_usd": 0.0}
    r = build_subbook_report(raw_executions=execs, manual_pairings=None, assignments={}, trader_config={}, settlements=[], start_str="2026-01-01", end_str=today, trader_filter="all", **kw)
    assert r["reconcile"]["has_gap"] is True


def test_gift_shares_cannot_be_matched_by_hand(store):
    from ibkr_engine.gifted_stock import without_gifts
    from ibkr_engine.pnl_reports import _normalize_all_fills

    store.save_trader_config({"gifted_stocks": {"ABC": 5.0}})
    fills = _normalize_all_fills([_x("b.01", "BOT", 10, 10, "2026-09-01"), _x("s.01", "SLD", 15, 12, "2026-09-02")])
    assert {f["exec_id"]: f["qty"] for f in without_gifts(fills, store)} == {"b.01": 10, "s.01": 10}


def test_archive_names_auto_trade():
    from ibkr_engine.order_archive_query import _classify_archive_source

    names = {c: _classify_archive_source(client_id=c, engine_client_id=11, first_source="")[1] for c in (0, 75, 77)}
    assert names[75] == names[77] == "自动交易" != names[0]


def test_failed_import_leaves_no_new_keys(monkeypatch, tmp_path):
    """导入写到一半不行：原来有的放回去，原来没有的去掉；有一条放不回去，别的照样放。"""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from ibkr_engine import packaged, transfer
    from ibkr_engine.packaged import boot
    from ibkr_engine.web import routes_transfer as rt

    held = {"flex-token": "old", "panel-token": "old2", "webhook-url": "?"}
    new = {"flex-token": "a", "panel-token": "b", "gemini-api-key": "c", "webhook-url": "d"}
    stuck = []

    def save(entry, value):
        if stuck and entry == "flex-token":
            raise rt.SecretError("锁住了")
        held[entry] = value

    def broken(*_):
        stuck.append(1)
        raise packaged.PackagedError("没成")

    monkeypatch.setattr(transfer, "read_keychain", lambda e: None if e == "webhook-url" else held.get(e))  # 有这条，但没读出来
    monkeypatch.setattr(rt, "has_keychain", held.__contains__)
    monkeypatch.setattr(rt, "save_secret", save)
    monkeypatch.setattr(rt, "remove_secret", held.pop)
    monkeypatch.setattr(rt, "guard_panel_write", lambda *a, **k: None)
    monkeypatch.setattr(transfer, "take_in", lambda *a: (new, "x"))
    monkeypatch.setattr(boot, "request_restore", broken)
    monkeypatch.setenv(packaged.BASE_ENV, str(tmp_path))
    app = FastAPI()
    engine = NS(store=None, auto_updater=NS(switch=lambda _e, work: work()))
    rt.register_transfer_routes(app, engine, deny_panel_api=None, actor_of=str, ip_of=str)
    TestClient(app).post("/api/transfer/import", data={"password": "p"}, files={"file": ("a", b"x")})
    assert stuck and held == {"flex-token": "a", "panel-token": "old2", "webhook-url": "d"}


# ---------- 语音 ----------
@pytest.mark.parametrize("say, mode, side", [("买一价买入100股AAPL", "bid", "BUY"), ("对手价卖出50股NVDA", "natural", "SELL"), ("中间价买入10股NVDA", "mid", "BUY")])
def test_say_a_book_price_instead_of_a_number(say, mode, side):
    from ibkr_engine.voice_order.parser import parse_voice_order
    from ibkr_engine.voice_order.safety import _apply_explicit_bbo_flag

    got = parse_voice_order(say, names={})
    assert got["ok"], got
    p = got["payload"]
    assert (p["price_mode"], p["side"], p["limit_price"]) == (mode, side, None)
    assert _apply_explicit_bbo_flag(say, p) is True  # 只认实时报价


def test_gemini_key_under_other_names_is_kept_out_of_backups(monkeypatch):
    from ibkr_engine.packaged import archive

    monkeypatch.setenv("GEMINI_API_KEY", "made-up-key-123")
    monkeypatch.setattr("ibkr_engine.secrets.read_keychain", lambda *_: None)
    assert b"made-up-key-123" in archive.known_secrets()


# ---------- 界面 ----------
def _node(body: str) -> dict:
    if not shutil.which("node"):
        pytest.skip("没有 node")
    done = subprocess.run(["node", "-e", body + "\nconsole.log(JSON.stringify(out));", str(STATIC)], capture_output=True, text=True, timeout=20)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_rebuilt_tables_do_not_pile_up_listeners():
    out = _node("""
const on = {}; let n = 0;
global.window = global; global.addEventListener = (k, f) => { n++; (on[k] = on[k] || []).push(f); };
global.document = { addEventListener() { n++; }, querySelector: () => null, querySelectorAll: () => [], readyState: "complete", hidden: false };
require(process.argv[1] + "/desk-core.js");
const base = n, el = () => { const l = {}; return { l, addEventListener(k, f) { l[k] = f; }, contains: () => false }; };
let released = 0; const tables = [];
for (let i = 0; i < 5; i++) { const t = el(); tables.push(t); DeskCore.bindTableInteraction(t, { onPointerRelease() { released++; } }); }
const out = { added: n - base };
tables[3].l.pointerdown({ button: 0, target: {} }); out.down = tables[3]._dcPointerDown;
on.pointerup.forEach((f) => f({}));
setTimeout(() => { out.up = tables[3]._dcPointerDown; out.released = released; console.log(JSON.stringify(out)); process.exit(0); }, 20);
""")
    assert out == {"added": 6, "down": True, "up": False, "released": 1}


def test_universe_failure_stops_until_retry():
    out = _node("""
global.window = global; global.document = { getElementById: () => null, querySelector: () => null, addEventListener() {} };
let calls = 0, busy = false, failed = false;
global.fetch = () => { calls++; return Promise.resolve({ ok: false }); };
require(process.argv[1] + "/desk-screener-data.js");
const api = Object.values(global).find((v) => v && v.fetchUniverse);
const ctx = { isUniverseBusy: () => busy, setUniverseBusy: (v) => { busy = v; }, setUniverseFailed: (v) => { failed = v; }, setUniverseDoc() {},
  renderScreener() { if (!busy && !failed && calls < 50) api.fetchUniverse(false, ctx); } };
const out = {}; api.fetchUniverse(false, ctx);
setTimeout(() => { out.calls = calls; out.failed = failed; console.log(JSON.stringify(out)); process.exit(0); }, 30);
""")
    assert out == {"calls": 1, "failed": True}


def test_order_window_counts_as_open():
    out = _node("""
global.window = global; global.addEventListener = () => {};
const el = { getClientRects: () => [1] };
global.document = { addEventListener() {}, querySelector: () => null, readyState: "complete", hidden: false, querySelectorAll: (q) => q.includes(".otmask.on") ? [el] : [] };
require(process.argv[1] + "/desk-core.js");
const out = { open: DeskCore.modalOpen() }; console.log(JSON.stringify(out)); process.exit(0);
""")
    assert out == {"open": True}


def test_no_undeclared_record_limit():
    src = (STATIC / "voice-ptt.js").read_text(encoding="utf-8")
    assert "MAX_REC_MS" not in src and "var MAX_RECORD_MS" in src
