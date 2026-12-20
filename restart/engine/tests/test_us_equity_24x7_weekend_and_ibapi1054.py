"""ADR-0032：美股 24/7 周末全天候交易与 ibapi 1054.01 协议回归测试。"""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import ibapi
from ibapi.contract import Contract
from ibapi.order import Order
from ibapi.protobuf.Order_pb2 import Order as OrderProto
from ibapi.server_versions import MAX_CLIENT_VER

from ibkr_engine.api_health import ApiHealthTracker
from ibkr_engine.ib.ibapi_orders_execs import IbapiOrdersExecsMixin
from ibkr_engine.models import ObservedOrder
from ibkr_engine.order_policy import apply_order_policy
from ibkr_engine.order_presets import DEFAULT_ORDER_PRESETS, load_order_presets, save_order_presets, validate_asset_preset
from ibkr_engine.order_preview import canonicalize_ticket_payload, ticket_digest
from ibkr_engine.order_ticket import TicketMarket, prepare_ticket
from ibkr_engine.session_bands import in_regular_session, merge_session_bars
from ibkr_engine.trading.order_checks import negotiate_early_fields, verify_amend_outbound_parity
from ibkr_engine.trading.submit import OutboundOrder, SubmitPermit, _build_leg_order, _build_order
from ibkr_engine.us_session import session_status
from ibkr_engine.voice_order.parser import parse_voice_order

ET = ZoneInfo("America/New_York")


def test_ibapi_1054_version_and_protobuf_field_146_147():
    assert ibapi.__version__ == "1054.1"
    assert MAX_CLIENT_VER == 228
    o = Order()
    assert hasattr(o, "includeEarly")
    assert hasattr(o, "conditionsIncludeEarly")

    # 真实 Protobuf 编码验证 field 146 (includeEarly) 与 field 147 (conditionsIncludeEarly)
    pb = OrderProto()
    pb.includeEarly = True
    pb.conditionsIncludeEarly = True
    wire = pb.SerializeToString()
    pb2 = OrderProto()
    pb2.ParseFromString(wire)
    assert pb2.includeEarly is True
    assert pb2.conditionsIncludeEarly is True
    assert OrderProto.DESCRIPTOR.fields_by_name["includeEarly"].number == 146
    assert OrderProto.DESCRIPTOR.fields_by_name["conditionsIncludeEarly"].number == 147


def test_submit_negotiates_include_early_by_server_version():
    draft = SimpleNamespace(
        id="d-247",
        symbol="ANT",
        con_id=12345,
        side="BUY",
        qty=10,
        order_type="LMT",
        limit_price=150.68,
        extra={
            "source": "ticket",
            "sec_type": "STK",
            "tif": "DAY",
            "outside_rth": True,
            "include_early": True,
        },
    )
    permit = SubmitPermit("d-247", "place", 9001, True)
    contract = Contract()
    contract.symbol = "ANT"
    contract.secType = "STK"
    contract.exchange = "SMART"
    contract.currency = "USD"

    # 1) Gateway >= 228：原生发 includeEarly=True
    class _Client228:
        def serverVersion(self):
            return 228

    ord_228 = _build_order(draft, permit)
    assert ord_228.includeEarly is True
    assert ord_228.outsideRth is True
    negotiate_early_fields(_Client228(), ord_228)
    assert ord_228.includeEarly is True
    assert ord_228.includeOvernight is False

    # 2) 旧 Gateway < 228：自动降级为 includeOvernight=True, includeEarly=False
    class _Client226:
        def serverVersion(self):
            return 226

    ord_226 = _build_order(draft, permit)
    negotiate_early_fields(_Client226(), ord_226)
    assert ord_226.includeEarly is False
    assert ord_226.includeOvernight is True

    # 3) 括号单止损子腿绝不置 includeEarly
    sl_leg = {
        "role": "stop_loss",
        "side": "SELL",
        "qty": 10,
        "order_type": "STP LMT",
        "stop_price": 140.0,
        "limit_price": 139.5,
        "outside_rth": True,
        "include_early": True,
    }
    sl_ord = _build_leg_order(draft, permit, sl_leg, parent_id=9001, oca="oca-1", transmit=False)
    assert sl_ord.includeEarly is False


def test_us_session_24x7_weekend_early_and_holiday_guard():
    sat = session_status(datetime(2026, 12, 19, 14, 0, tzinfo=ET))
    assert sat["kind"] == "weekend_24_7"
    assert sat["label"] == "24/7·周末"
    assert sat["closed"] is False and sat["extended"] is True and sat["show_ext"] is True and sat["ats_only"] is True

    early = session_status(datetime(2026, 12, 16, 20, 30, tzinfo=ET))
    assert early["kind"] == "early"
    assert early["label"] == "24/7·夜盘"
    assert early["closed"] is False and early["ats_only"] is True

    # 圣诞节（2026-12-25 周五）与次日周六（12-26）：Bruce ATS 不开放 -> 休市·假日
    xmas_eve_night = session_status(datetime(2026, 12, 24, 20, 30, tzinfo=ET))
    assert xmas_eve_night["kind"] == "holiday" and xmas_eve_night["closed"] is True
    xmas_sat = session_status(datetime(2026, 12, 26, 12, 0, tzinfo=ET))
    assert xmas_sat["kind"] == "holiday" and xmas_sat["closed"] is True and xmas_sat["ats_only"] is False


def test_saturday_bars_never_pollute_rth_session_bucket():
    merged = merge_session_bars(
        smart_bars=[
            {"date": "2026-12-19", "time": "10:00", "open": 150, "high": 151, "low": 149, "close": 150.5, "volume": 100},
            {"date": "2026-12-16", "time": "20:30", "open": 150, "high": 150.5, "low": 149.8, "close": 150.2, "volume": 50},
        ],
        overnight_bars=[],
    )
    assert len(merged) == 2
    for row in merged:
        assert row["session"] == "overnight"
        assert in_regular_session(row) is False


def test_presets_ticket_policy_and_digest_for_24x7(tmp_path):
    assert DEFAULT_ORDER_PRESETS["STK"]["include_early"] is True
    assert DEFAULT_ORDER_PRESETS["STK"]["trading_session"] == "24_7"
    assert DEFAULT_ORDER_PRESETS["OPT"]["include_early"] is False

    # 旧磁盘自动迁移
    migrated = validate_asset_preset("STK", {"default_qty": 50, "order_type": "LMT", "tif": "GTC", "outside_rth": True})
    assert migrated["include_early"] is True and migrated["trading_session"] == "24_7"

    # 显式保存 extended / outside_rth=False 保留不覆盖
    saved = save_order_presets(tmp_path, {"STK": {"trading_session": "extended"}})
    assert saved["STK"]["outside_rth"] is True and saved["STK"]["include_early"] is False
    saved2 = save_order_presets(tmp_path, {"STK": {"outside_rth": False}})
    assert saved2["STK"]["outside_rth"] is False and saved2["STK"]["include_early"] is False
    assert load_order_presets(tmp_path)["STK"]["trading_session"] == "rth"

    # 票据门禁与核对单
    mkt = TicketMarket(name="AAPL", sec_type="STK", last=200.0, bid=199.9, ask=200.1)
    now = datetime(2026, 12, 19, 14, 0, tzinfo=ET)
    ok_t, err = prepare_ticket(
        {"symbol": "AAPL", "side": "BUY", "qty": 10, "order_type": "LMT", "limit_price": 200.0, "tif": "DAY", "outside_rth": True, "include_early": True},
        mkt,
        now=now,
    )
    assert err == "" and ok_t is not None and ok_t.include_early is True
    assert any("24/7 含周末" in r[1] for r in ok_t.sheet["rows"] if r[0] == "有效期")

    # 摘要锁区分 include_early
    d1 = ticket_digest(canonicalize_ticket_payload({"symbol": "AAPL", "side": "BUY", "qty": 10, "order_type": "LMT", "limit_price": 200.0, "tif": "DAY", "outside_rth": True, "include_early": False}))
    d2 = ticket_digest(canonicalize_ticket_payload({"symbol": "AAPL", "side": "BUY", "qty": 10, "order_type": "LMT", "limit_price": 200.0, "tif": "DAY", "outside_rth": True, "include_early": True}))
    assert d1 != d2

    # 硬门禁：STP LMT / GTD / VWRA / OPT 拦截
    _, err_stp = prepare_ticket({"symbol": "AAPL", "side": "BUY", "qty": 10, "order_type": "STP LMT", "stop_price": 201.0, "limit_price": 201.5, "tif": "DAY", "include_early": True}, mkt, now=now)
    assert "24/7" in err_stp
    _, err_vwra = prepare_ticket({"symbol": "VWRA", "side": "BUY", "qty": 10, "order_type": "LMT", "limit_price": 120.0, "tif": "DAY", "include_early": True}, TicketMarket(name="VWRA", last=120.0), now=now)
    assert "VWRA" in err_vwra
    pol_opt = apply_order_policy({"symbol": "AAPL", "sec_type": "OPT", "order_type": "LMT", "include_early": True}, qty=1, raw_limit=2.0, now=now)
    assert pol_opt.ok is False


def test_inbound_overnight_day_echo_amend_parity_voice_and_ats_watchdog(tmp_path):
    # 1) 入站解码 OVERNIGHT + DAY 与 ticketOwnerSession
    mixin = IbapiOrdersExecsMixin()
    contract = SimpleNamespace(symbol="ANT", conId=777, secType="STK", localSymbol="ANT", multiplier="", strike=0, right="", lastTradeDateOrContractMonth="")
    order = SimpleNamespace(orderId=1, action="BUY", totalQuantity=10, lmtPrice=150.68, auxPrice=None, orderType="LMT", tif="OVERNIGHT + DAY", outsideRth=True, includeEarly=False, includeOvernight=True, permId=464159397, clientId=71, orderRef="d-ant", account="U123456", ocaGroup="", ocaType=0, parentId=0, conditions=[])
    state = SimpleNamespace(status="Submitted", ticketOwnerSession="EARLY", completedTime="", completedStatus="")
    obs = mixin._build_observed_order(1, contract, order, state, completed=False)
    assert obs.include_early is True
    assert obs.ticket_owner_session == "EARLY"

    # 2) 改单 parity：本地 DAY + include_early=True 与网关回显 OVERNIGHT + DAY 等价放行
    draft = SimpleNamespace(symbol="ANT", con_id=777, side="BUY", qty=10, order_type="LMT", extra={"sec_type": "STK", "tif": "DAY", "outside_rth": True, "include_early": True})
    assert verify_amend_outbound_parity(draft, None, "parent", obs) == ""
    mismatch = ObservedOrder(ib_order_id=1, symbol="ANT", side="BUY", qty=10, filled=0, remaining=10, limit_price=150.68, status="Submitted", con_id=777, order_type="LMT", tif="DAY", outside_rth=True, include_early=False)
    assert "24/7" in verify_amend_outbound_parity(draft, None, "parent", mismatch)

    # 3) 语音周末口令默认 include_early=True
    parsed = parse_voice_order("周末限价150买入10股ANT", now=datetime(2026, 12, 19, 14, 0, tzinfo=ET))
    assert parsed["ok"] is True
    assert parsed["payload"]["include_early"] is True
    assert parsed["payload"]["outside_rth"] is True

    # 4) ats_only=True 豁免 0-Tick 静默断流告警
    tracker = ApiHealthTracker(tmp_path)
    tracker.note_connected(now_mono=10.0)
    sat_sess = session_status(datetime(2026, 12, 19, 14, 0, tzinfo=ET))
    stalled = tracker.check_stream_liveness(
        connected=True,
        session_closed=bool(sat_sess.get("closed") or sat_sess.get("ats_only")),
        in_maintenance=False,
        active_stream_count=5,
        now_mono=500.0,
    )
    assert stalled is False


def test_codex_review_f1_to_f9_regressions():
    from ibkr_engine.models import Quote
    from ibkr_engine.order_ticket import normalize_trading_session
    from ibkr_engine.quote_display import apply_position_quote
    from ibkr_engine.trading.order_checks import verify_bound_manual_order_terms

    sat_now = datetime(2026, 12, 19, 14, 0, tzinfo=ET)

    # F1: 语音否定词「不含周末」绝不被周末默认或关键词反置为 include_early=True
    p_no_wk = parse_voice_order("不含周末限价150买入10股ANT", now=sat_now)
    assert p_no_wk["ok"] is True
    assert p_no_wk["payload"]["include_early"] is False

    # F2 & F7: trading_session 三档统一归一化 + 冲突拦截 + 摘要锁区分 trading_session
    assert normalize_trading_session({"trading_session": "extended"}) == (True, False, "")
    assert normalize_trading_session({"trading_session": "24_7"}) == (True, True, "")
    assert normalize_trading_session({"trading_session": "rth"}) == (False, False, "")
    assert normalize_trading_session({"trading_session": "24_7", "outside_rth": False})[2] != ""
    d_247 = ticket_digest(canonicalize_ticket_payload({"symbol": "ANT", "side": "BUY", "qty": 10, "order_type": "LMT", "limit_price": 150.0, "tif": "DAY", "trading_session": "24_7"}))
    d_rth = ticket_digest(canonicalize_ticket_payload({"symbol": "ANT", "side": "BUY", "qty": 10, "order_type": "LMT", "limit_price": 150.0, "tif": "DAY", "trading_session": "rth"}))
    assert d_247 != d_rth

    # F3: clientId=0 手动单绑定改单校验 orig_include_early / orig_outside_rth 防静默升档
    contract = SimpleNamespace(conId=101)
    ib_ord = SimpleNamespace(permId=555, action="BUY", orderType="LMT", totalQuantity=10, lmtPrice=150.0, auxPrice=0.0, ocaGroup="", ocaType=0, parentId=0, tif="DAY", outsideRth=True, includeEarly=True, includeOvernight=False)
    err_f3 = verify_bound_manual_order_terms(
        contract,
        ib_ord,
        perm_id=555,
        target_con_id=101,
        qty=10,
        expected_terms={"side": "BUY", "order_type": "LMT", "orig_qty": 10, "orig_limit_price": 150.0, "orig_tif": "DAY", "orig_outside_rth": True, "orig_include_early": False},
    )
    assert "24/7" in err_f3

    # F4: 周六遇到周五盘后残余 SMART 盘口（非当前周末交易日）绝不重估持仓盈亏
    fri_post_dt = datetime(2026, 12, 18, 19, 55, tzinfo=ET)
    view = {"sec_type": "STK", "symbol": "ANT", "con_id": 101, "qty": 10, "multiplier": 1, "avg_cost": 140.0, "market_price": 149.0, "market_value": 1490.0, "unrealized_pnl": 90.0, "daily_pnl": 10.0}
    stale_q = Quote("ANT", 101, last=155.0, bid=154.0, ask=156.0, close=149.0, market_data_type=1, last_ts=int(fri_post_dt.timestamp()), ts=fri_post_dt)
    apply_position_quote(view, stale_q, None, session_status(sat_now), connected=True, nlv=10000.0, cache=None, now=sat_now)
    assert view["market_value"] == 1490.0
    assert "ext_text" not in view


def test_legacy_gateway_precheck_blocks_24x7_gtc_only():
    now = datetime(2026, 12, 19, 14, 0, tzinfo=ET)
    base = {"symbol": "ANT", "side": "BUY", "qty": 10, "order_type": "LMT", "limit_price": 150.56, "outside_rth": True, "include_early": True}

    # 1) 极旧网关 (<189，v188) -> 24/7 下 DAY 与 GTC 均拦截，提示取消 24/7 或升级 10.54
    mkt_188 = TicketMarket(name="ANT", sec_type="STK", last=150.56, bid=150.5, ask=150.6, gateway_server_version=188)
    for tif_v in ("DAY", "GTC"):
        t_188, err_188 = prepare_ticket({**base, "tif": tif_v}, mkt_188, now=now)
        assert t_188 is None and "v189" in err_188 and "取消勾选 24/7" in err_188

    # 2) 中间旧网关 (189..227，v189 与 v226) -> GTC 拦截，DAY 放行
    for sv_mid in (189, 226):
        mkt_mid = TicketMarket(name="ANT", sec_type="STK", last=150.56, bid=150.5, ask=150.6, gateway_server_version=sv_mid)
        t_blk, err_blk = prepare_ticket({**base, "tif": "GTC"}, mkt_mid, now=now)
        assert t_blk is None
        assert "10.54" in err_blk and "GTC" in err_blk
        t_day, err_day = prepare_ticket({**base, "tif": "DAY"}, mkt_mid, now=now)
        assert err_day == "" and t_day is not None and t_day.include_early is True

    # 3) 新网关 (>=228) 及默认未握手 (0) + 24/7 + GTC -> 正常放行
    for sv in (228, 0):
        mkt_ok = TicketMarket(name="ANT", sec_type="STK", last=150.56, bid=150.5, ask=150.6, gateway_server_version=sv)
        t_ok, err_ok = prepare_ticket({**base, "tif": "GTC"}, mkt_ok, now=now)
        assert err_ok == "" and t_ok is not None and t_ok.include_early is True


