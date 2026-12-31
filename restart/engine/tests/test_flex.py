from __future__ import annotations

from dataclasses import replace
from datetime import date
from pathlib import Path

import httpx
import pytest

from ibkr_engine.analytics import historical_periods, period_change
from ibkr_engine.flex import (
    FlexClient,
    FlexError,
    FlexNotConfigured,
    classify_flex_error,
    parse_flex_statement,
    redact_account_ids,
)
from ibkr_engine.web.app import create_app

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "flex_statement.xml"

SEND_OK = """<?xml version="1.0" encoding="UTF-8"?>
<FlexStatementResponse timestamp="04-OCT-2026 21:40:00">
  <Status>Success</Status>
  <ReferenceCode>REFTEST1</ReferenceCode>
  <Url>https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService/GetStatement</Url>
</FlexStatementResponse>
"""

SEND_TOKEN = """<?xml version="1.0" encoding="UTF-8"?>
<FlexStatementResponse>
  <Status>Fail</Status>
  <ErrorCode>1018</ErrorCode>
  <ErrorMessage>Token has expired.</ErrorMessage>
</FlexStatementResponse>
"""

SEND_RATE = """<?xml version="1.0" encoding="UTF-8"?>
<FlexStatementResponse>
  <Status>Fail</Status>
  <ErrorCode>1015</ErrorCode>
  <ErrorMessage>Too many requests. Please try again later.</ErrorMessage>
</FlexStatementResponse>
"""

GET_WAIT = """<?xml version="1.0" encoding="UTF-8"?>
<FlexStatementResponse>
  <Status>Fail</Status>
  <ErrorCode>1019</ErrorCode>
  <ErrorMessage>Statement generation in progress. Please try again shortly.</ErrorMessage>
</FlexStatementResponse>
"""


def _statement() -> str:
    return FIXTURE.read_text(encoding="utf-8")


def _client(handler, **kwargs) -> FlexClient:
    transport = httpx.MockTransport(handler)
    http = httpx.Client(transport=transport)
    return FlexClient(
        token="test-flex-token",
        query_id="9990001",
        timeout=2,
        poll_sec=0,
        poll_attempts=kwargs.pop("poll_attempts", 4),
        http=http,
        sleep=lambda _s: None,
        **kwargs,
    )


def test_parse_statement_nav_and_external_cash_only():
    parsed = parse_flex_statement(_statement())
    days = {d: n for d, n in parsed.nav}
    assert days[date(2026, 1, 2)] == 100000
    assert days[date(2026, 1, 9)] == 111000
    assert parsed.from_date == date(2026, 1, 2)
    assert parsed.to_date == date(2026, 1, 9)
    assert parsed.flows == [(date(2026, 1, 6), 5000.0)]
    assert parsed.raw_redacted.count("U00000000") >= 1
    assert redact_account_ids(parsed.raw_redacted) == parsed.raw_redacted


def test_redact_and_classify():
    sample = "acct " + "DU" + "9" * 7 + " and " + "U" + "8" * 8
    assert redact_account_ids(sample) == "acct U00000000 and U00000000"
    assert classify_flex_error(1019, "") == "retry"
    assert classify_flex_error(1001, "Statement is not available") == "retry"
    assert classify_flex_error(1018, "Token has expired.") == "token"
    assert classify_flex_error(1015, "Too many requests") == "rate_limit"
    assert classify_flex_error(1005, "Server error") == "error"


def test_period_change_subtracts_deposits_and_uses_twr():
    series = [
        (date(2026, 1, 2), 100000.0),
        (date(2026, 1, 5), 102000.0),
        (date(2026, 1, 6), 108000.0),
        (date(2026, 1, 9), 111000.0),
    ]
    flows = [(date(2026, 1, 6), 5000.0)]
    raw = period_change(series, start=date(2026, 1, 2))
    adj = period_change(series, start=date(2026, 1, 2), flows=flows)
    assert raw["amount"] == pytest.approx(11000)
    assert adj["amount"] == pytest.approx(6000)
    assert adj["net_flow"] == pytest.approx(5000)
    # 和报告页一样，入金当天先加进本金再算涨跌
    growth = (102000 / 100000) * (108000 / (102000 + 5000)) * (111000 / 108000)
    assert adj["pct"] == pytest.approx(growth - 1)


def test_not_configured():
    client = FlexClient()
    assert client.status()["enabled"] is False
    with pytest.raises(FlexNotConfigured):
        client.fetch()


def test_fetch_success_send_then_get():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        path = str(request.url)
        assert "test-flex-token" in path
        if "SendRequest" in path:
            return httpx.Response(200, text=SEND_OK)
        if "GetStatement" in path:
            assert "REFTEST1" in path
            return httpx.Response(200, text=_statement())
        return httpx.Response(404, text="missing")

    parsed = _client(handler).fetch()
    assert len(parsed.nav) == 6
    assert calls["n"] == 2


def test_fetch_retries_while_generating():
    state = {"get": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if "SendRequest" in str(request.url):
            return httpx.Response(200, text=SEND_OK)
        state["get"] += 1
        if state["get"] < 3:
            return httpx.Response(200, text=GET_WAIT)
        return httpx.Response(200, text=_statement())

    parsed = _client(handler, poll_attempts=5).fetch()
    assert parsed.to_date == date(2026, 1, 9)
    assert state["get"] == 3


def test_fetch_retry_exhausted():
    def handler(request: httpx.Request) -> httpx.Response:
        if "SendRequest" in str(request.url):
            return httpx.Response(200, text=SEND_OK)
        return httpx.Response(200, text=GET_WAIT)

    with pytest.raises(FlexError) as exc:
        _client(handler, poll_attempts=3).fetch()
    assert exc.value.kind == "retry"
    assert exc.value.code == 1019


def test_fetch_token_expired():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=SEND_TOKEN)

    with pytest.raises(FlexError) as exc:
        _client(handler).fetch()
    assert exc.value.kind == "token"


def test_fetch_rate_limit():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=SEND_RATE)

    with pytest.raises(FlexError) as exc:
        _client(handler).fetch()
    assert exc.value.kind == "rate_limit"


def test_fetch_http_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="down")

    with pytest.raises(FlexError) as exc:
        _client(handler).fetch()
    assert exc.value.kind == "network"


def test_fetch_invalid_xml():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not-xml")

    with pytest.raises(FlexError) as exc:
        _client(handler).fetch()
    assert exc.value.kind == "error"


def test_engine_merges_flex_history_and_panel_status(engine, fake, clock, monkeypatch):
    monkeypatch.setattr(engine, "cfg", replace(engine.cfg, account_mode="live"))
    transport = httpx.MockTransport(
        lambda req: httpx.Response(200, text=SEND_OK if "SendRequest" in str(req.url) else _statement())
    )
    engine._flex_client = FlexClient(
        token="test-flex-token",
        query_id="9990001",
        poll_sec=0,
        poll_attempts=2,
        http=httpx.Client(transport=transport),
        sleep=lambda _s: None,
    )
    fake.set_pnl(fake.pnl().__class__(daily_pnl=10, unrealized_pnl=0, realized_pnl=0, net_liquidation=111500))
    engine.start()
    engine.tick()
    days = {d: n for d, n, _ in engine.store.list_daily_nav()}
    assert days["2026-01-02"] == 100000
    assert days[clock.today_et().isoformat()] == 111500
    flows = dict(engine.store.list_daily_flows())
    assert flows["2026-01-06"] == 5000
    snap = engine.snapshot()
    assert snap["flex"]["enabled"] is True
    assert snap["flex"]["last_result"] == "ok"
    assert snap["flex"]["coverage_from"] == "2026-01-02"
    assert snap["flex"]["coverage_to"] == "2026-01-09"
    assert snap["history"]["nav_days"] >= 6
    assert snap["history"]["periods"]["inception"]["ok"] is True
    assert "出入金" in snap["history"]["return_note"]
    engine.tick()
    assert engine.store.get_meta("flex.last_ok_day") == clock.today_et().isoformat()

    from fastapi.testclient import TestClient

    client = TestClient(create_app(engine))
    page = client.get("/")
    assert "1 周" in page.text
    assert "年初至今" in page.text
    assert "覆盖" in page.text
    assert "本次不拉取" not in page.text


def test_flex_token_error_does_not_crash_engine(engine, fake, monkeypatch):
    monkeypatch.setattr(engine, "cfg", replace(engine.cfg, account_mode="live"))
    engine._flex_client = FlexClient(
        token="test-flex-token",
        query_id="9990001",
        poll_sec=0,
        http=httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, text=SEND_TOKEN))),
        sleep=lambda _s: None,
    )
    engine.start()
    engine.tick()
    engine.tick()
    assert engine.store.get_meta("flex.last_result") == "token"
    assert "expired" in engine.store.get_meta("flex.last_error").lower() or "Token" in engine.store.get_meta(
        "flex.last_error"
    )
    assert engine.status().connected


def test_historical_periods_include_requested_windows():
    series = [(date(2025, 10, 4), 90.0), (date(2026, 10, 4), 100.0)]
    hist = historical_periods(series, date(2026, 10, 4))
    for key in ("week_1", "month_1", "month_3", "ytd", "year_1", "inception"):
        assert key in hist


def test_cash_flows_are_converted_to_base_currency():
    """港币入金按报表里的汇率换成基础货币；同一天多笔、多币种相加，出金为负。"""
    row = '<CashTransaction reportDate="{}" type="Deposits/Withdrawals" currency="{}" fxRateToBase="{}" amount="{}"/>'
    rows = "".join(
        row.format(*r)
        for r in (
            ("20260106", "HKD", "0.125", "8000"),
            ("20260107", "HKD", "0.125", "-1600"),
            ("20260107", "USD", "1", "-50"),
        )
    )
    parsed = parse_flex_statement(
        f'<FlexQueryResponse><FlexStatements><FlexStatement accountId="U00000000"><CashTransactions>{rows}'
        "</CashTransactions></FlexStatement></FlexStatements></FlexQueryResponse>"
    )
    assert [(d, round(a, 2)) for d, a in parsed.flows] == [(date(2026, 1, 6), 1000.0), (date(2026, 1, 7), -250.0)]
