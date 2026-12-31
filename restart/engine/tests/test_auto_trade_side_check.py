"""提交自动交易时先问盈透这个账户能不能买卖：只试算、不发单，不让做的写进确认框。数据都是编的。"""

import json
from dataclasses import replace

import pytest
from test_auto_trade_monitor import stage
from test_submit_failclosed_and_reconcile import _TransportFailGateway

from ibkr_engine.trading.side_check import check_sides

BODY = {"symbol": "AAPL", "shares": 30, "low": 100, "high": 104}


class _Account(_TransportFailGateway):
    """按买卖方向决定让不让做的盈透；只收试算。"""

    def __init__(self, refuse: dict[str, str]) -> None:
        super().__init__()
        self.refuse, self.asked = refuse, []

    def _place(self, order_id, contract, order) -> None:
        assert order.whatIf, "发了真单"
        self.asked.append((order.action, float(order.totalQuantity), float(order.lmtPrice)))
        why = self.refuse.get(order.action, "")
        self.what_if_result = None if why == "没回音" else {"margin": "初始 +100", "warnings": [], "reject": why}


@pytest.fixture()
def ask(engine, monkeypatch):
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    monkeypatch.setattr(engine, "_resolve_one_stock", lambda s: ({"con_id": 1, "primary_exchange": "NASDAQ"}, ""))
    monkeypatch.setattr("ibkr_engine.trading.submit.paper_account_guard_error", lambda *a, **k: "")
    monkeypatch.setattr("ibkr_engine.trading.submit._await_what_if", lambda b, c, oid: c.what_if_result)

    def run(refuse, body=BODY):
        engine.order_client = _Account(refuse)
        return check_sides(engine, body), engine.order_client

    return run


def test_both_sides_are_asked_and_nothing_is_sent(ask):
    out, gate = ask({})
    assert out == {"ok": True, "notes": [], "unknown": False}
    assert gate.asked == [("BUY", 30, 100), ("SELL", 30, 104)] and gate.placed == []


@pytest.mark.parametrize(
    ("why", "word"),
    [
        ("201 Order rejected - reason:No trading permissions.", "权限"),
        ("201 Order rejected - reason:Short sale not allowed in this account", "卖空"),
        ("201 Order rejected - reason:Something new", "Something new"),  # 不认识的原话也照写
    ],
)
def test_a_refused_side_says_why(ask, why, word):
    out, _ = ask({"SELL": why})
    assert len(out["notes"]) == 1 and out["notes"][0].startswith("盈透不让卖：") and word in out["notes"][0]


def test_silence_is_not_called_fine_and_price_trouble_is_not_the_account(ask):
    assert ask({"BUY": "没回音"})[0] == {"ok": True, "notes": [], "unknown": True}
    assert ask({"BUY": "110 The price does not conform to the minimum price variation"})[0]["notes"] == []
    assert ask({}, {**BODY, "low": 0})[0]["ok"] is False


@pytest.mark.parametrize(
    ("reply", "shown", "cls"),
    [
        ({"ok": True, "notes": ["盈透不让买：没权限", "盈透不让卖：不能卖空"], "unknown": False}, "盈透不让买：没权限 盈透不让卖：不能卖空", "dui-warn-text"),
        ({"ok": True, "notes": [], "unknown": False}, "", "dui-muted"),
        ({"ok": True, "notes": [], "unknown": True}, "没问到盈透能不能买卖", "dui-muted"),
        ({"ok": False, "error": "网络异常"}, "没问到盈透能不能买卖", "dui-muted"),
    ],
)
def test_the_confirm_box_shows_it_and_still_lets_you_go_on(reply, shown, cls):
    out = stage("""
      await open({}, {});
      routes["/api/picks/quotes"] = () => ({ ok: true, rows: [{ symbol: "ABCD", last: 102, price_source: "session" }] });
      routes["/api/auto-trade/check"] = (u, o) => { out.sent = o.json; return %s; };
      el("at-high").value = "104"; el("at-low").value = "100"; el("at-shares").value = "30"; el("at-strategy").value = "1";
      w.AutoTradeForm.openPlan(ctx, null, { symbol: "ABCD", low: 100, high: 104, shares: 30, live: true, now: true, ai: true });
      await wait(); await wait();
      out.box = dialog.bodyHtml.includes('id="at-check"'); out.text = text("at-check"); out.cls = el("at-check").className;
      dialog.onOk(); await wait(); out.saved = calls.filter((u) => u === "/api/auto-trade/plans").length""" % json.dumps(reply, ensure_ascii=False).replace("%", "%%"))
    assert out["sent"] == {"symbol": "ABCD", "shares": 30, "low": 100, "high": 104}
    assert out["box"] and out["text"] == shown and out["cls"] == cls
    assert out["saved"] >= 2  # 取过列表，点了确认又存了一次
