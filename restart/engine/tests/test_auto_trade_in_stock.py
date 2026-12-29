"""个股里的自动交易：语音只填表、弹确认框，不提交、缺什么就问、个股页认当前这只。"""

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


@pytest.mark.parametrize("left_out,word", [("high", "最高价"), ("low", "最低价")])
def test_missing_part_is_asked_for(left_out, word):
    res, event = call({k: v for k, v in FULL.items() if k != left_out})
    assert not res["ok"] and event is None and word in res["error"]


@pytest.mark.parametrize("change", [{"high": 242}, {"high": 240}, {"end_time": "21:30"}, {"start_time": "21:75"}, {"start_time": "25:00"}, {"hours": 2}, {"shares": 100}, {"start_time": "9:00", "end_time": "09:00"}, {"day": "friday"}])
def test_bad_values_are_refused(change):
    res, event = call({**FULL, **change})
    assert not res["ok"] and event is None


def test_start_and_length_can_be_said_loosely():
    said = {"symbol": "AAPL", "high": 249, "low": 242}
    for more in ({}, {"end_time": "23:10"}, {"hours": 1.5}, {"start_time": "21:07", "hours": 2, "shares": 30}):
        res, event = call({**said, **more})
        assert res["ok"] and event["ui_control"]["params"] == {**said, **more}, res
    assert not call({**said, "hours": 25})[0]["ok"]
    res, _ = call({**said, "hours": 2, "day": "tomorrow"})
    assert not res["ok"] and "开始时间" in res["error"]
    assert not call({"symbol": "AAPL", "shares": 30})[0]["ok"]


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
  same(run({ end_time: "23:10" }), [now, at(28, 23, 10)]),
  same(run({ end_time: "1:00" }), [now, at(29, 1, 0)]),
  same(run({}), [now, at(29, 0, 0)]),
  same(run({ hours: 1.5 }), [now, at(28, 23, 30)]),
  same(run({ start_time: "22:30", hours: 2 }), [at(28, 22, 30), at(29, 0, 30)]),
]));
"""
    out = subprocess.run(["node", "-e", script, str(STATIC / "auto-trade-pane.js")], capture_output=True, text=True, timeout=20)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [True] * 11


def test_filling_never_saves():
    """填表这条路上没有保存：存只发生在确认框里点「确认提交」。"""
    src = (STATIC / "auto-trade-pane.js").read_text(encoding="utf-8")
    assert "fetch(" not in src and "/api/" not in src and ".click(" not in src


def test_simple_view_is_left_before_showing_the_pane():
    """简洁看盘没有右栏，语音切过来要先退出，不然什么也看不见。"""
    inspector = (STATIC / "desk-inspector.js").read_text(encoding="utf-8")
    body = inspector.split("function openAuto(sym)")[1].split("\n  }\n")[0]
    assert "exitStockSimple()" in body
    assert "exitStockSimple: function" in (STATIC / "desk.js").read_text(encoding="utf-8")


def test_cards_follow_start_and_end():
    """待开能改能撤；进行中不能改、有倒计时；结束留一小时；股价下面只放进行中的。"""
    script = """
const fs = require("fs"); global.window = global;
eval(fs.readFileSync(process.argv[1], "utf8"));
let now = 0;
const plan = { plan_id: "p1", num: 7, symbol: "AAPL", low: 100, high: 110, shares: 300, start_ts: 1000, end_ts: 2000 };
window.DeskCore = { esc: String };
window.AutoTradePage = { ctx: { now: () => now, data: () => ({}), plans: () => [plan], money: String, strategyName: () => "区间", kindName: () => "推演", day: String, clock: String, netHtml: () => "+5" } };
const see = (t, sym, only) => { now = t; return window.AutoTradePane.topHtml(sym || "AAPL", only); };
console.log(JSON.stringify([
  see(999).includes("is-wait") && see(999).includes("data-at-top-edit") && see(999).includes("data-at-top-del"),
  see(1000).includes("is-run") && see(1000).includes('data-at-until="2000"') && !see(1000).includes("data-at-top-del"),
  see(2000).includes("is-end") && see(2000).includes("+5") && !see(2000).includes("is-run"),
  see(5599) !== "" && see(5600) === "",
  see(999, "AAPL", true) === "" && see(1000, "AAPL", true) !== "" && see(2000, "AAPL", true) === "",
  see(1000, "MSFT") === "",
]));
"""
    out = subprocess.run(["node", "-e", script, str(STATIC / "auto-trade-pane.js")], capture_output=True, text=True, timeout=20)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [True] * 6


def test_saying_auto_trade_opens_the_running_plan():
    """只说「自动交易」：这只有计划在跑就打开它的监控页，没有就切右栏。"""
    script = """
const fs = require("fs"); global.window = global;
eval(fs.readFileSync(process.argv[1], "utf8"));
let now = 1500, went = [];
const plan = { plan_id: "p1", num: 7, symbol: "AAPL", start_ts: 1000, end_ts: 2000 };
window.AutoTradePage = { ctx: { now: () => now, data: () => ({}), plans: () => [plan], openFrom: (id) => went.push(id) } };
window.DeskInspector = { openAuto: (s) => { went.push("pane " + s); return { ok: true }; } };
const say = (symbol) => window.AutoTradePane.prefill({ symbol });
say("AAPL"); say("MSFT"); now = 2000; say("AAPL"); now = 999; say("AAPL");
console.log(JSON.stringify(went));
"""
    out = subprocess.run(["node", "-e", script, str(STATIC / "auto-trade-pane.js")], capture_output=True, text=True, timeout=20)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == ["p1", "pane MSFT", "pane AAPL", "pane AAPL"]


def test_defaults_follow_the_live_price_once_it_arrives():
    """先拿到昨收填了默认高低价，实时价一到要按它重填一次；动过的、已经按实时价填过的不再动。"""
    src = (STATIC / "auto-trade-form.js").read_text(encoding="utf-8")
    quote = src[src.index("function onQuote()") :].split("\n")[0]
    script = """
let filled = 0, live = null, form = { symbol: "AAPL", onOld: true, live: false }, box = { "at-high": { value: "1" }, "at-shares": { value: "3" } };
const isPlan = () => true, $ = (id) => box[id], calc = () => 0, ctx = { real: () => false, fresh: () => live };
const fill = () => { filled++; form.onOld = !ctx.fresh(form.symbol); };
%s
const seen = [];
onQuote(); seen.push(filled); live = { last: 2 }; onQuote(); seen.push(filled); onQuote(); seen.push(filled);
form.onOld = true; form.ownHigh = form.ownLow = form.ownShares = 1; onQuote(); seen.push(filled);
console.log(JSON.stringify(seen));
""" % quote
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=20)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [0, 1, 1, 1]
    assert "form.onOld = !ctx.fresh(form.symbol);" in src.split("function fill()")[1].split("\n  }\n")[0]


def test_nothing_is_sent_without_the_confirm_box():
    """和挂单一样：点「提交」或 AI 填完都只弹确认框，鼠标点「确认提交」才发请求。"""
    form = (STATIC / "auto-trade-form.js").read_text(encoding="utf-8")
    assert form.count('"/api/auto-trade/plans"') == 1
    ask = form.split("function ask(")[1].split("\n  }\n")[0]
    assert 'onOk: function () { send("/api/auto-trade/plans", p); }' in ask
    confirm = (STATIC / "desk-ui-plan.js").read_text(encoding="utf-8").split("function confirm(")[1].split("\n  }\n")[0]
    assert confirm.index("if (yes && !ev.detail) return") < confirm.index("if (yes) opts.onOk();")
    assert '(opts.ai ? " disabled" : "")' in confirm


def test_every_dialog_uses_the_shared_shells():
    """弹窗只有两个外壳：下单核对窗 .otdlg 和 DeskUI.modal；不用浏览器自带的确认框。"""
    for path in STATIC.glob("*.js"):
        src = path.read_text(encoding="utf-8")
        assert "root.confirm(" not in src and "window.confirm(" not in src, path.name
        if 'aria-modal="true"' in src:
            assert path.name in {"desk-ui.js", "order-modal.js", "order-modal-views.js", "setup-wizard.js"}, path.name
