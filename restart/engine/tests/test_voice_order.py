"""二期测试：语音下单口语规范化、解析器（正股/条件单/持仓OCA/单腿期权/正股触发期权）与安全边界。"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.company_names import CompanyName
from ibkr_engine.models import Position, Quote
from ibkr_engine.voice_order.normalize import extract_expiry, normalize_spoken_text
from ibkr_engine.voice_order.parser import parse_voice_order
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
VOICE_DIR = ROOT / "src" / "ibkr_engine" / "voice_order"
NOW = datetime(2026, 12, 5, 15, 0, tzinfo=timezone.utc)
NAMES = {
    "AAPL": CompanyName(zh="苹果", en="Apple"),
    "NVDA": CompanyName(zh="英伟达", en="NVIDIA"),
    "TSLA": CompanyName(zh="特斯拉", en="Tesla"),
}


def test_voice_package_never_calls_place_order():
    for path in VOICE_DIR.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "placeOrder" not in text
        assert "trading.submit" not in text
        assert "reqGlobalCancel" not in text


def test_spoken_number_and_date_normalization():
    assert "100股" in normalize_spoken_text("买入苹果一百股限价两百块")
    assert "3.5" in normalize_spoken_text("限价三块五")
    assert "3%" in normalize_spoken_text("回落百分之三卖出")
    assert extract_expiry("12月18日 150 看涨", now=NOW) == "20261218"
    assert extract_expiry("1月15日 150 看涨", now=NOW) == "20270115"


def test_voice_parser_covers_stock_advanced_oca_and_options():
    # 1) 移动止损限价（回落卖出）
    trail = parse_voice_order("特斯拉回落百分之三卖出五十股限价偏移零点二", names=NAMES, now=NOW)
    assert trail["ok"] is True, trail
    assert trail["payload"]["symbol"] == "TSLA"
    assert trail["payload"]["order_type"] == "TRAIL LIMIT"
    assert trail["payload"]["trailing_percent"] == 3.0
    assert trail["payload"]["lmt_price_offset"] == 0.2

    # 2) 反弹买入（LIT）
    lit = parse_voice_order("苹果跌到 175 反弹买入 100 股限价 175.5", names=NAMES, now=NOW)
    assert lit["ok"] is True, lit
    assert lit["payload"]["order_type"] == "LIT"
    assert lit["payload"]["stop_price"] == 175.0
    assert lit["payload"]["limit_price"] == 175.5

    # 3) 持仓独立 OCA 止盈止损
    oca = parse_voice_order("持仓苹果一百股止盈 210 止损触发 175 止损限价 174", names=NAMES, now=NOW)
    assert oca["ok"] is True, oca
    assert oca["payload"]["order_type"] == "OCA"
    assert oca["payload"]["take_profit_price"] == 210.0
    assert oca["payload"]["stop_loss_price"] == 175.0

    # 4) 正股价格触发单腿期权条件单
    opt = parse_voice_order("当英伟达正股跌破 135 时，买入两张 12月18日 130 看跌期权限价 4.2", names=NAMES, now=NOW)
    assert opt["ok"] is True, opt
    p = opt["payload"]
    assert p["symbol"] == "NVDA"
    assert p["sec_type"] == "OPT"
    assert p["expiry"] == "20261218"
    assert p["strike"] == 130.0
    assert p["right"] == "P"
    assert p["qty"] == 2.0
    assert p["underlying_trigger"] == {"op": "le", "price": 135.0}

    # 5) 缺字段安全阻断，不盲猜
    incomplete = parse_voice_order("买入英伟达两张看涨期权", names=NAMES, now=NOW)
    assert incomplete["ok"] is False
    assert "到期日" in incomplete["message"]

    # 6) 多腿组合明确拒绝
    spread = parse_voice_order("买入英伟达垂直价差 140/150", names=NAMES, now=NOW)
    assert spread["ok"] is False
    assert "多腿" in spread["message"]


def test_voice_parse_endpoint_builds_sheet_with_mid_price_and_never_auto_places(engine, fake):
    fake.set_quotes([Quote("NVDA", 4815747, last=140.0, bid=139.9, ask=140.1)])
    fake.set_option_chain("NVDA", underlying_con_id=4815747, expirations=["20261218"], strikes=[130.0, 140.0])
    fake.set_option_quotes(
        "NVDA",
        "20261218",
        [{"strike": 130.0, "call": {}, "put": {"bid": 4.10, "ask": 4.30, "last": 4.20, "iv": 0.45, "delta": -0.3}}],
    )
    fake.set_positions([Position("AAPL", 265598, qty=100, avg_cost=170, market_price=190, sec_type="STK", multiplier=1)])
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    engine.start()
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})

    res = client.post(
        "/api/voice-order/parse",
        json={"text": "当英伟达正股跌破 135 时，买入两张 12月18日 130 看跌期权按中间价"},
    ).json()
    assert res["ok"] is True, res
    assert res["payload"]["limit_price"] == 4.20
    assert res["sheet"]["confirmation_waived"] is False
    labels = [r[0] for r in res["sheet"]["rows"]]
    assert "语音指令" in labels
    assert "触发条件" in labels
    assert "NVDA 正股价格 ≤ 135.00" in res["sheet"]["conditions_zh"]


def test_colloquial_limit_price_and_notional_guard():
    # 口语价格（无显式「限价」字样）在明确股数时直接解析为 LMT
    s1 = parse_voice_order("五十块卖一百股CRWV。", names=NAMES, now=NOW)
    assert s1["ok"] is True, s1
    assert s1["payload"]["symbol"] == "CRWV"
    assert s1["payload"]["side"] == "SELL"
    assert s1["payload"]["qty"] == 100.0
    assert s1["payload"]["order_type"] == "LMT"
    assert s1["payload"]["limit_price"] == 50.0

    s2 = parse_voice_order("五十块五买一百股CRWV", names=NAMES, now=NOW)
    assert s2["ok"] is True, s2
    assert s2["payload"]["side"] == "BUY"
    assert s2["payload"]["limit_price"] == 50.5

    s3 = parse_voice_order("卖一百股CRWV 50元", names=NAMES, now=NOW)
    assert s3["ok"] is True, s3
    assert s3["payload"]["limit_price"] == 50.0

    # 无股数按金额买股口令绝不误把 5000 美元当成每股限价 5000
    no_qty = parse_voice_order("买入 5000 美元 AAPL", names=NAMES, now=NOW)
    assert no_qty["ok"] is False
    assert "股数" in no_qty["message"]

