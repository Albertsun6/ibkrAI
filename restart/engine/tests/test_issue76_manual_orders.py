"""网页/App 手动单：按 permId 分开、只读、刷新、成交时区。"""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.constants import DEFAULT_CLIENT_ID, RECONCILE_SEC_MAX, RECONCILE_SEC_MIN, DraftState
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.ib.safe_client import SafeBroker
from ibkr_engine.ib_time import parse_ib_time
from ibkr_engine.models import ObservedExecution, ObservedOrder, OrderIntent
from ibkr_engine.notify import WebhookNotifier
from ibkr_engine.runtime import Engine
from ibkr_engine.trading.submit import MANUAL_ORDER_ZH, amend_confirmed_order, cancel_confirmed_order
from ibkr_engine.us_session import last_us_equity_session
from ibkr_engine.web.app import create_app

from helpers import enabled_example_strategy
from test_ibapi_session import RecordingSession, _broker


def _contract(symbol: str, con_id: int):
    return SimpleNamespace(symbol=symbol, conId=con_id, secType="STK", currency="USD")


def _ib_order(*, perm_id: int, client_id: int, qty: float, limit: float, side: str = "BUY", ref: str = "", account: str = "DU00000000"):
    return SimpleNamespace(
        action=side,
        totalQuantity=qty,
        lmtPrice=limit,
        orderRef=ref,
        account=account,
        permId=perm_id,
        clientId=client_id,
        whatIf=False,
    )


def _state(status: str):
    return SimpleNamespace(status=status, warningText="")


def _push_manual(broker: IbapiBroker, *, perm_id: int, symbol: str, status: str, filled: float, remaining: float, qty: float, limit: float, client_id: int = 0):
    broker._on_open_order(
        0,
        _contract(symbol, 1000 + perm_id),
        _ib_order(perm_id=perm_id, client_id=client_id, qty=qty, limit=limit),
        _state(status),
    )
    broker._on_order_status(0, status, filled, remaining, perm_id=perm_id, client_id=client_id)


def test_three_zero_order_ids_stay_separate(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    _push_manual(broker, perm_id=101, symbol="AAPL", status="Submitted", filled=0, remaining=10, qty=10, limit=180)
    _push_manual(broker, perm_id=102, symbol="MSFT", status="PreSubmitted", filled=1, remaining=4, qty=5, limit=420)
    _push_manual(broker, perm_id=103, symbol="NVDA", status="Submitted", filled=0, remaining=2, qty=2, limit=130)
    broker._on_order_status(0, "Filled", 10, 0, perm_id=101, client_id=0)
    orders = {o.perm_id: o for o in broker.open_orders()}
    assert set(orders) == {101, 102, 103}
    assert orders[101].status == "Filled" and orders[101].filled == 10 and orders[101].symbol == "AAPL"
    assert orders[102].status == "PreSubmitted" and orders[102].filled == 1 and orders[102].symbol == "MSFT"
    assert orders[103].status == "Submitted" and orders[103].filled == 0 and orders[103].symbol == "NVDA"
    assert all(o.ib_order_id == 0 and o.client_id == 0 for o in orders.values())


def test_unsolicited_foreign_callbacks_show_in_snapshot_without_request(cfg, store, clock):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    assert sess.count("reqAllOpenOrders") == 0
    _push_manual(broker, perm_id=201, symbol="AAPL", status="Submitted", filled=0, remaining=3, qty=3, limit=190, client_id=0)
    _push_manual(broker, perm_id=202, symbol="TSLA", status="PreSubmitted", filled=0, remaining=1, qty=1, limit=250, client_id=8)
    broker._on_order_status(0, "Submitted", 1, 2, perm_id=201, client_id=0)
    assert sess.count("reqAllOpenOrders") == 0
    assert sess.count("reqOpenOrders") == 0
    assert sess.count("reqAutoOpenOrders") == 0
    eng = Engine(
        cfg,
        store,
        SafeBroker(broker),
        enabled_example_strategy(cfg.data_dir / "example_enabled.yaml"),
        notifier=WebhookNotifier("", ""),
        clock=clock,
    )
    snap = eng.snapshot()
    rows = {row["perm_id"]: row for row in snap["open_orders"]}
    assert set(rows) == {201, 202}
    assert rows[201]["symbol"] == "AAPL" and rows[201]["filled"] == 1 and rows[201]["status"] == "Submitted"
    assert rows[202]["symbol"] == "TSLA" and rows[202]["status"] == "PreSubmitted" and rows[202]["filled"] == 0
    assert rows[201]["source_zh"] == "手动单" and rows[201]["manual"] is True and rows[201]["can_act"] is False
    assert rows[202]["client_id"] == 8 and rows[202]["source_zh"] == "手动单"
    assert broker.last_foreign_order_at()
    app = create_app(eng)
    health = TestClient(app).get("/healthz").json()
    assert health["last_foreign_order_at"] == broker.last_foreign_order_at()
    assert health["master_client_id"] == 71


def test_engine_order_waits_on_client_and_order_id_then_merges_perm(cfg):
    broker = _broker(cfg)
    broker._on_open_order(
        15,
        _contract("AAPL", 265598),
        _ib_order(perm_id=0, client_id=71, qty=4, limit=188, ref="draft-abc"),
        _state("PreSubmitted"),
    )
    assert len(broker.open_orders()) == 1
    assert broker.open_orders()[0].perm_id == 0
    assert broker.open_orders()[0].symbol == "AAPL"
    broker._on_order_status(15, "Submitted", 1, 3, perm_id=555, client_id=71)
    orders = broker.open_orders()
    assert len(orders) == 1
    assert orders[0].perm_id == 555
    assert orders[0].ib_order_id == 15
    assert orders[0].client_id == 71
    assert orders[0].symbol == "AAPL"
    assert orders[0].filled == 1
    assert orders[0].status == "Submitted"
    assert orders[0].order_ref == "draft-abc"
    assert broker.last_foreign_order_at() == ""


def test_open_order_log_has_perm_not_account(cfg, caplog):
    broker = _broker(cfg)
    with caplog.at_level("INFO", logger="ibkr_engine.ib"):
        _push_manual(broker, perm_id=101, symbol="AAPL", status="Submitted", filled=0, remaining=1, qty=1, limit=10)
    text = caplog.text
    assert "permId=101" in text
    assert "clientId=0" in text
    assert "symbol=AAPL" in text
    assert "DU00000000" not in text


def test_manual_order_does_not_fuzzy_match_or_write_zero(store):
    intent = OrderIntent(
        idempotency_key="k-manual",
        strategy_id="owner_rules",
        rule_id="R1",
        symbol="TSLA",
        con_id=111,
        side="SELL",
        qty=1,
        order_type="LMT",
        limit_price=11.0,
        reason="测试",
        target_qty=0,
        current_qty=1,
        notional_usd=11.0,
        example=False,
    )
    draft, _ = store.create_draft(intent)
    draft = store.transition(draft.id, DraftState.PENDING_CONFIRM, "publish")
    manual = ObservedOrder(
        ib_order_id=0,
        symbol="TSLA",
        side="SELL",
        qty=1,
        filled=0,
        remaining=1,
        limit_price=11.0,
        status="PreSubmitted",
        con_id=111,
        perm_id=880,
        client_id=0,
    )
    assert store.match_open_order(manual, engine_client_id=71) is None
    assert store.observe_order(manual, engine_client_id=71) is None
    assert store.get_draft(draft.id).state == DraftState.PENDING_CONFIRM
    assert store.get_draft(draft.id).ib_order_id is None
    linked = ObservedOrder(
        ib_order_id=0,
        symbol="TSLA",
        side="SELL",
        qty=1,
        filled=0,
        remaining=1,
        limit_price=11.0,
        status="Submitted",
        order_ref=draft.id,
        con_id=111,
        perm_id=881,
        client_id=0,
    )
    matched = store.observe_order(linked, engine_client_id=71)
    assert matched is not None and matched.id == draft.id
    again = store.get_draft(draft.id)
    assert again.state == DraftState.PENDING_CONFIRM
    assert again.ib_order_id is None


def _voice(draft_id: str, **extra) -> dict:
    body = {
        "draft_id": draft_id,
        "channel": "voice",
        "confirmed_at": "2026-10-05T12:00:00+00:00",
        "actor": "fengge",
        "utterance": "把这张撤了",
    }
    body.update(extra)
    return body


def test_panel_and_voice_reject_manual_cancel_and_amend(store, cfg, fake):
    intent = OrderIntent(
        idempotency_key="k-reject",
        strategy_id="owner_rules",
        rule_id="R2",
        symbol="AAPL",
        con_id=265598,
        side="BUY",
        qty=2,
        order_type="LMT",
        limit_price=180.0,
        reason="测试",
        target_qty=2,
        current_qty=0,
        notional_usd=360.0,
        example=False,
    )
    draft, _ = store.create_draft(intent)
    store.transition(draft.id, DraftState.PENDING_CONFIRM, "publish")
    fake._connected = True
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=0,
            symbol="AAPL",
            side="BUY",
            qty=2,
            filled=0,
            remaining=2,
            limit_price=180.0,
            status="Submitted",
            order_ref=draft.id,
            perm_id=901,
            client_id=0,
        )
    )
    panel = {
        "channel": "panel",
        "confirmed_at": "2026-10-05T12:00:00+00:00",
        "actor": "fengge",
        "draft_id": draft.id,
    }
    voice = _voice(draft.id)
    for cred in (panel, voice):
        cancelled = cancel_confirmed_order(store, cfg, fake, draft.id, cred)
        assert cancelled.ok is False
        assert cancelled.message == MANUAL_ORDER_ZH
        amended = amend_confirmed_order(store, cfg, fake, draft.id, cred, limit_price=181)
        assert amended.ok is False
        assert amended.message == MANUAL_ORDER_ZH
    by_perm = cancel_confirmed_order(
        store, cfg, fake, "missing", _voice("missing", order_id="901", perm_id="901")
    )
    assert by_perm.ok is False
    assert by_perm.message == MANUAL_ORDER_ZH


def test_orders_page_hides_buttons_on_manual_and_shows_source(engine, fake, clock):
    intent = OrderIntent(
        idempotency_key="k-btn",
        strategy_id="owner_rules",
        rule_id="R3",
        symbol="AAPL",
        con_id=265598,
        side="BUY",
        qty=2,
        order_type="LMT",
        limit_price=180.0,
        reason="测试",
        target_qty=2,
        current_qty=0,
        notional_usd=360.0,
        example=False,
    )
    draft, _ = engine.store.create_draft(intent)
    engine.store.transition(draft.id, DraftState.PENDING_CONFIRM, "publish")
    engine.store.transition(draft.id, DraftState.SUBMITTED, "submit", ib_order_id=15)
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=15,
            symbol="AAPL",
            side="BUY",
            qty=2,
            filled=0,
            remaining=2,
            limit_price=180.0,
            status="Submitted",
            order_ref=draft.id,
            perm_id=700,
            client_id=DEFAULT_CLIENT_ID,
        )
    )
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=0,
            symbol="MSFT",
            side="SELL",
            qty=1,
            filled=0,
            remaining=1,
            limit_price=400.0,
            status="Submitted",
            perm_id=701,
            client_id=0,
        )
    )
    engine.start()
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    page = client.get("/")
    assert "立即刷新" in page.text
    assert "来源" in page.text
    text = page.text
    aapl = text.split("MSFT")[0]
    assert "引擎单" in text
    assert "手动单" in text
    assert "确认撤单" in aapl
    assert "确认改价" in aapl
    msft = text.split("MSFT", 1)[1].split("</tr>", 1)[0]
    assert "确认撤单" not in msft
    assert "确认改价" not in msft


def test_refresh_endpoint_is_open_and_rate_limited(engine, fake):
    engine.start()
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    bad_ctype = client.post("/api/orders/refresh")
    assert bad_ctype.status_code == 415
    first = client.post("/api/orders/refresh", json={})
    assert first.status_code == 200
    assert first.json()["ok"] is True
    assert fake.open_order_refresh_calls == 1
    second = client.post("/api/orders/refresh", json={})
    assert second.status_code == 429
    assert "5 秒" in second.json()["error"]
    assert fake.open_order_refresh_calls == 1


def test_reconcile_sec_clamped_to_30_60(tmp_path, monkeypatch, isolate_from_deployment_env):
    monkeypatch.setenv("IBKR_ENGINE_PANEL_TOKEN", "t")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_TOKEN", "a")
    monkeypatch.setenv("IBKR_ENGINE_RECONCILE_SEC", "10")
    from ibkr_engine.config import load_config

    low = load_config(data_dir=tmp_path / "a", load_dotenv=False)
    assert low.reconcile_sec == RECONCILE_SEC_MIN == 30
    monkeypatch.setenv("IBKR_ENGINE_RECONCILE_SEC", "300")
    high = load_config(data_dir=tmp_path / "b", load_dotenv=False)
    assert high.reconcile_sec == RECONCILE_SEC_MAX == 60
    monkeypatch.setenv("IBKR_ENGINE_RECONCILE_SEC", "45")
    mid = load_config(data_dir=tmp_path / "c", load_dotenv=False)
    assert mid.reconcile_sec == 45


def test_parse_hong_kong_and_monday_morning_session(engine, fake, clock):
    hong_kong = parse_ib_time("20261005 08:44:15 Asia/Hong_Kong")
    assert hong_kong == datetime(2026, 10, 5, 0, 44, 15, tzinfo=timezone.utc)
    eastern = parse_ib_time("20261002 10:00:00 US/Eastern")
    assert eastern == datetime(2026, 10, 2, 14, 0, tzinfo=timezone.utc)
    assert parse_ib_time("20261002-14:00:00") == datetime(2026, 10, 2, 14, 0, tzinfo=timezone.utc)
    assert parse_ib_time("20261002 14:00:00") == datetime(2026, 10, 2, 14, 0, tzinfo=timezone.utc)
    # 周一早上香港 09:00，美东仍是周日 21:00。最近交易日是周五。
    clock.instant = datetime(2026, 10, 5, 9, 0, tzinfo=ZoneInfo("Asia/Hong_Kong"))
    assert clock.now_et().weekday() == 6
    assert last_us_equity_session(clock.now_et()).isoformat() == "2026-10-02"
    friday_fill = parse_ib_time("20261003 04:00:00 Asia/Hong_Kong")
    assert friday_fill is not None
    assert friday_fill.astimezone(ZoneInfo("America/New_York")).date().isoformat() == "2026-10-02"
    sunday_fill = parse_ib_time("20261005 08:44:15 Asia/Hong_Kong")
    fake._connected = True
    fake.inject_execution(
        ObservedExecution(
            "ex-fri",
            0,
            "AAPL",
            "BOT",
            1,
            190.0,
            time=friday_fill,
            perm_id=301,
            client_id=0,
        )
    )
    fake.inject_execution(
        ObservedExecution(
            "ex-sun",
            0,
            "MSFT",
            "BOT",
            1,
            400.0,
            time=sunday_fill,
            perm_id=302,
            client_id=0,
        )
    )
    engine.start()
    rows = {row["exec_id"]: row for row in engine.snapshot()["executions_today"]}
    # 23×5：美东周日 21:00 ET 已进入周一 2026-10-05 夜盘，当日成交展示归属周一的 ex-sun，不混入上周五 ex-fri
    assert "ex-sun" in rows
    assert "ex-fri" not in rows
    assert rows["ex-sun"]["perm_id"] == 302
    assert rows["ex-sun"]["client_id"] == 0
    saved = engine.store.observe_execution(
        ObservedExecution(
            "ex-db",
            0,
            "AAPL",
            "BOT",
            1,
            10.0,
            time=friday_fill,
            perm_id=303,
            client_id=0,
        )
    )
    assert saved is None
    row = engine.store.conn.execute(
        "SELECT perm_id, client_id FROM observed_executions WHERE exec_id = ?",
        ("ex-db",),
    ).fetchone()
    assert int(row["perm_id"]) == 303
    assert int(row["client_id"]) == 0


def test_holiday_rolls_back_to_previous_session():
    thanksgiving = datetime(2026, 11, 26, 15, 0, tzinfo=ZoneInfo("America/New_York"))
    assert last_us_equity_session(thanksgiving).isoformat() == "2026-11-25"
