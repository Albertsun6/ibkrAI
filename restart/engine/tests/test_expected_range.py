"""#88 今日预期范围：σ 公式、缺 IV、靠边/出界、期权用标的、选股列默认隐藏。"""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from ibkr_engine.constants import TICK_OPTION_IMPLIED_VOL, UNDERLYING_IV_GENERIC_TICKS
from ibkr_engine.expected_range import (
    HINT,
    MISSING,
    SQRT_TRADING_DAYS,
    classify_zone,
    daily_sigma,
    normalize_iv,
    position_range_fields,
    range_view,
)
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.ib.protocol import ContractSpec
from ibkr_engine.list_layout import default_layout, normalize_layout, visible_columns
from ibkr_engine.models import Quote
from ibkr_engine.stock_detail import _quote_block
from ibkr_engine.web.pages.lists import LIST_COLUMNS, _picks_table, _watch_table

TSM = 477.42
TSM_IV = 0.316


class _Rec:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []

    def __getattr__(self, name: str):
        def _record(*args, **kwargs):
            self.calls.append((name, args))

        return _record

    def count(self, name: str) -> int:
        return sum(1 for n, _ in self.calls if n == name)

    def args_for(self, name: str) -> list[tuple]:
        return [args for n, args in self.calls if n == name]


def _broker(cfg, session=None) -> IbapiBroker:
    broker = IbapiBroker(cfg, session=session or _Rec())
    broker._connected = True
    broker._accounts = ["DU00000000"]
    return broker


def test_tsm_daily_sigma_rounds_to_the_reference_band():
    sigma = daily_sigma(TSM, TSM_IV)
    assert sigma == pytest.approx(TSM * TSM_IV / math.sqrt(252))
    assert SQRT_TRADING_DAYS == pytest.approx(math.sqrt(252))
    view = range_view(TSM, TSM_IV, TSM)
    assert view["ok"] is True
    assert view["anchor"] == "prev_close"
    assert view["text1"] == "468–487"
    assert view["text2"] == "458–496"
    assert view["text"] == "468–487"
    # 百分数写法 31.6 和小数 0.316 是同一个 IV。
    assert normalize_iv(31.6) == pytest.approx(TSM_IV)
    assert range_view(TSM, 31.6)["text1"] == "468–487"
    assert range_view(TSM, 31.6)["text2"] == "458–496"


def test_missing_or_invalid_iv_is_dash():
    for iv in (None, 0, 0.0, -0.2, "", "nope", float("nan"), float("inf")):
        view = range_view(TSM, iv, TSM)
        assert view["text"] == MISSING
        assert view["text1"] == MISSING
        assert view["text2"] == MISSING
        assert view["ok"] is False
        assert view["zone"] == ""
    assert range_view(None, TSM_IV, TSM)["text"] == MISSING
    assert range_view(0, TSM_IV, TSM)["text"] == MISSING
    assert "不是预测" in HINT


def test_near_edge_and_outside_use_unrounded_one_sigma():
    # 日 σ 正好是 10：IV = 10 × √252 / 100。
    iv = 10 * math.sqrt(252) / 100
    assert daily_sigma(100, iv) == pytest.approx(10)
    assert classify_zone(100, 100, 10) == "inside"
    assert range_view(100, iv, 100)["zone"] == "inside"
    # 边界内 0.2σ（2 美元）算靠近；再往外是出界。
    assert range_view(100, iv, 109.0)["zone"] == "near_high"
    assert range_view(100, iv, 107.0)["zone"] == "inside"
    assert range_view(100, iv, 110.01)["zone"] == "out_high"
    assert range_view(100, iv, 91.0)["zone"] == "near_low"
    assert range_view(100, iv, 93.0)["zone"] == "inside"
    assert range_view(100, iv, 89.9)["zone"] == "out_low"
    # 没有现价时区间还在，只是不着色。昨收 ≥ 100 时边界取整。
    quiet = range_view(100, iv, None)
    assert quiet["text"] == "90–110"
    assert quiet["zone"] == ""


def test_option_row_uses_underlying_not_premium():
    quote = Quote("TSM", 1, last=477.42, close=TSM, implied_vol=TSM_IV)
    stock = position_range_fields("STK", 477.42, quote, None)
    option = position_range_fields("OPT", 3.5, quote, 477.42)
    assert stock["day_range"] == "468–487"
    assert option["day_range"] == stock["day_range"]
    assert option["day_range_zone"] == "inside"
    # 若误用权利金 3.5 去对 468–487，会落在区间下面。
    assert range_view(TSM, TSM_IV, 3.5)["zone"] == "out_low"
    # 期权没有自己的行情时，用正股持仓的现价判断靠哪一边。
    near = Quote("TSM", 1, last=0.0, close=TSM, implied_vol=TSM_IV)
    high = 477.42 + daily_sigma(TSM, TSM_IV)
    option_near = position_range_fields("OPT", 1.2, near, high - 0.2)
    assert option_near["day_range"] == "468–487"
    assert option_near["day_range_zone"] == "near_high"


def test_quote_block_puts_expected_range_on_previous_close():
    state = {
        "quote": {"last": 480.0, "close": TSM, "implied_vol": TSM_IV},
        "md_type": 1,
        "quote_at": "",
        "stream_error": "",
    }
    block = _quote_block(state, True, [], None, [])
    assert block["expected_range"]["text1"] == "468–487"
    assert block["expected_range"]["text2"] == "458–496"
    assert block["expected_range"]["anchor"] == "prev_close"
    missing = _quote_block(
        {"quote": {"last": 480.0, "close": TSM}, "md_type": 1, "quote_at": "", "stream_error": ""},
        True,
        [],
        None,
        [],
    )
    assert missing["expected_range"]["text"] == MISSING


def test_picks_day_range_stays_hidden_for_old_saved_layouts():
    cols = LIST_COLUMNS["picks"]
    fresh = default_layout(cols)
    assert "day_range" in fresh["hidden"]
    assert "day_range" not in {col["key"] for col in visible_columns(cols, fresh)}
    # 老配置是在「今日范围」这列出现之前存的：order 里没有它，hidden 也没有它。
    old_order = [col["key"] for col in cols if col["key"] != "day_range"]
    old_hidden = ["name_en", "headquarters", "ceo_en"]
    layout = normalize_layout(cols, {"order": old_order, "hidden": old_hidden})
    assert "day_range" in layout["order"]
    assert "day_range" in layout["hidden"]
    assert all(col["key"] != "day_range" for col in visible_columns(cols, layout))
    # 用户后来打开了这一列：order 里有，hidden 里没有，就保持显示。
    opened = normalize_layout(cols, {"order": [col["key"] for col in cols], "hidden": old_hidden})
    assert "day_range" not in opened["hidden"]
    html = _picks_table({"ok": True, "rows": [{"symbol": "TSM", "bucket": "科技", "score_text": "—"}]})
    assert 'data-label="今日范围"' not in html


def test_watch_column_is_present_and_hidden():
    html = _watch_table(
        {
            "ok": True,
            "watchlist": [{"symbol": "TSM", "display_name": "台积电", "score_text": "8", "watch_note": "看一眼"}],
        },
        {"TSM": {"day_range": "468–487", "day_range_title": HINT, "day_range_zone": "near_high", "day_range_high": 487}},
    )
    assert ">今日范围</th>" in html
    assert "watch-range" in html and "hidden" in html
    assert "468–487" in html
    assert "range-near-high" in html
    # 勾选框默认不带 checked，关着。
    from pathlib import Path

    page = Path(__file__).resolve().parents[1] / "src/ibkr_engine/web/templates/dashboard.html"
    text = page.read_text(encoding="utf-8")
    toggle = text[text.index('id="watch-range-toggle"') - 80 : text.index('id="watch-range-toggle"') + 40]
    assert "checked" not in toggle


def test_tick_24_stores_iv_and_later_prices_keep_it(cfg):
    broker = _broker(cfg)
    broker._req_symbols[7] = "TSM"
    broker._on_tick(7, 4, TSM)
    broker._on_tick(7, 9, TSM)
    broker._on_tick(7, TICK_OPTION_IMPLIED_VOL, TSM_IV)
    quote = broker.quotes()[0]
    assert quote.last == TSM and quote.close == TSM
    assert quote.implied_vol == pytest.approx(TSM_IV)
    broker._on_tick(7, 4, 480.0)
    assert broker.quotes()[0].implied_vol == pytest.approx(TSM_IV)
    assert broker.quotes()[0].last == 480.0
    broker._on_tick(7, TICK_OPTION_IMPLIED_VOL, 0)
    assert broker.quotes()[0].implied_vol is None


def test_position_underlying_subscribes_with_generic_tick_106(cfg):
    sess = _Rec()
    broker = _broker(cfg, sess)
    option = SimpleNamespace(symbol="TSM", conId=999001, secType="OPT", currency="USD")
    broker._on_position("DU00000000", option, -1, 3.5)
    broker.request_refresh(now=10.0)
    markets = sess.args_for("reqMktData")
    assert markets
    contract = markets[0][1]
    assert contract.symbol == "TSM"
    assert contract.secType == "STK"
    assert int(getattr(contract, "conId", 0) or 0) != 999001
    assert markets[0][2] == UNDERLYING_IV_GENERIC_TICKS == "106"
    # 已经订过的不重复发。
    again = sess.count("reqMktData")
    broker.request_refresh(now=12.0)
    assert sess.count("reqMktData") == again
    # 策略宇宙里的代码走 subscribe，同样带 106，且不因为持仓再订一次。
    broker.subscribe([ContractSpec("TSM", 123, "STK", "SMART", "USD")], now=13.0)
    assert sess.count("reqMktData") == again
    sent = [args[2] for args in sess.args_for("reqMktData")]
    assert sent == ["106"]
