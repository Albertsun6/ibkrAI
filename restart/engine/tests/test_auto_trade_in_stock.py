"""个股里的自动交易：语音只填表不保存、缺什么就问、个股页认当前这只。"""

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from ibkr_engine import ai_ui_catalog as catalog
from ibkr_engine import features
from ibkr_engine.ai_tier0 import match_tier0_command
from ibkr_engine.voice_order.parser import parse_range_voice_query

STATIC = Path(__file__).resolve().parents[1] / "src/ibkr_engine/web/static"
ENGINE = SimpleNamespace(cfg=SimpleNamespace(company_names_path=None), broker=None)
STOCK = {"page": "stock", "symbol": "AAPL"}
FULL = {"symbol": "AAPL", "high": 249, "low": 242, "start_time": "21:30", "end_time": "0:00"}


@pytest.fixture(autouse=True)
def grid_on(monkeypatch):
    monkeypatch.setattr(features, "on", lambda name: True)


def call(params, context=None):
    return catalog.validate_and_authorize_ui_control(ENGINE, "auto_trade.prefill", params, context=context)


def test_full_sentence_fills_the_form_without_leaving_the_page():
    res, event = call(FULL, {"page": "positions"})
    assert res["ok"], res
    body = event["ui_control"]
    assert not body.get("navigate_first")
    assert body["params"] == {**FULL, "high": 249.0, "low": 242.0}


def test_current_stock_counts_only_on_the_stock_page():
    res, event = call({}, STOCK)
    assert res["ok"] and event["ui_control"]["params"] == {"symbol": "AAPL"}
    for context in (None, {"page": "positions", "symbol": "AAPL"}):
        res, event = call({}, context)
        assert not res["ok"] and event is None and "哪只" in res["error"]


@pytest.mark.parametrize("left_out,word", [("high", "最高价"), ("low", "最低价"), ("start_time", "开始时间"), ("end_time", "截止时间")])
def test_missing_part_is_asked_for(left_out, word):
    res, event = call({k: v for k, v in FULL.items() if k != left_out})
    assert not res["ok"] and event is None and word in res["error"]


@pytest.mark.parametrize("change", [{"high": 242}, {"high": 240}, {"end_time": "21:30"}, {"start_time": "21:15"}, {"start_time": "25:00"}, {"start_time": "9:00", "end_time": "09:00"}, {"day": "friday"}])
def test_bad_values_are_refused(change):
    res, event = call({**FULL, **change})
    assert not res["ok"] and event is None


def test_refused_when_turned_off(monkeypatch):
    monkeypatch.setattr(features, "on", lambda name: name != "grid")
    assert not call(FULL)[0]["ok"]
    assert catalog.match_tier0_ui_control("自动交易", context=STOCK) is None


def test_short_command_depends_on_the_page():
    hit = match_tier0_command("打开自动交易", context=STOCK)
    assert hit.ui_action["_ui_control_req"] == {"action_id": "auto_trade.prefill", "params": {"symbol": "AAPL"}}
    assert match_tier0_command("打开自动交易", context={"page": "positions", "symbol": "AAPL"}).target == "#auto-trade"


def test_high_and_low_for_auto_trade_is_not_an_option_question():
    said = "最高249，最低242"
    assert parse_range_voice_query(said, default_symbol="AAPL")
    assert parse_range_voice_query("自动交易，" + said, default_symbol="AAPL") is None


def test_spoken_times_use_the_next_one_to_come():
    script = """
const fs = require("fs"); global.window = global;
eval(fs.readFileSync(process.argv[1], "utf8"));
const at = (d, h, m) => new Date(2026, 11, d, h, m).getTime() / 1000, now = at(28, 22, 0);
const run = (p) => window.AutoTradePane.times(p, now);
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
console.log(JSON.stringify([
  same(run({ start_time: "22:30", end_time: "23:30" }), [at(28, 22, 30), at(28, 23, 30)]),
  same(run({ start_time: "22:30", end_time: "4:00" }), [at(28, 22, 30), at(29, 4, 0)]),
  same(run({ start_time: "21:30", end_time: "23:30" }), [at(29, 21, 30), at(29, 23, 30)]),
  same(run({ start_time: "21:30", end_time: "0:00", day: "tomorrow" }), [at(29, 21, 30), at(30, 0, 0)]),
  same(run({ start_time: "21:30", end_time: "0:00", day: "day_after" }), [at(30, 21, 30), at(31, 0, 0)]),
  run({ start_time: "21:30", end_time: "23:30", day: "today" }) === null,
]));
"""
    out = subprocess.run(["node", "-e", script, str(STATIC / "auto-trade-pane.js")], capture_output=True, text=True, timeout=20)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [True] * 6


def test_filling_never_saves():
    """填表这条路上没有保存：存只发生在弹框里点「保存」。"""
    src = (STATIC / "auto-trade-pane.js").read_text(encoding="utf-8")
    assert "fetch(" not in src and "/api/" not in src and ".click(" not in src


def test_simple_view_is_left_before_showing_the_pane():
    """简洁看盘没有右栏，语音切过来要先退出，不然什么也看不见。"""
    inspector = (STATIC / "desk-inspector.js").read_text(encoding="utf-8")
    body = inspector.split("function openAuto(sym)")[1].split("\n  }\n")[0]
    assert "exitStockSimple()" in body
    assert "exitStockSimple: function" in (STATIC / "desk.js").read_text(encoding="utf-8")
