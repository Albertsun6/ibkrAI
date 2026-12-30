"""持仓概览：当日盈亏明细、每天总盈亏、占比图和两次报数之间的补差。全部虚构数据。"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static"


def _run(expr: str):
    code = (
        "global.window={DeskUI:{}};global.localStorage={getItem(){return null}};"
        f"require({json.dumps(str(STATIC / 'desk-books-overview.js'))});"
        "const O=window.DeskBooksOverview,usd=(r,v)=>v;"
        f"console.log(JSON.stringify({expr}));"
    )
    res = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout)


def test_day_gains_merge_weekend_and_exclude_deposits():
    days = [["2026-12-10", 100], ["2026-12-11", 110], ["2026-12-12", 110], ["2026-12-13", 112], ["2026-12-14", 130], ["2026-12-15", 999]]
    got = _run(f'O.dayGains({json.dumps(days)}, [["2026-12-13", 10]], "2026-12-15", 7)')
    assert got == [{"day": "2026-12-11", "value": 10}, {"day": "2026-12-14", "value": 10}, {"day": "2026-12-15", "value": 7}]


def test_range_starts():
    assert _run('["week","month","quarter","year"].map(k=>O.rangeStart(k,"2026-12-30"))') == ["2026-12-28", "2026-12-01", "2026-10-01", "2026-01-01"]
    assert _run('O.rangeStart("week","2026-12-27")') == "2026-12-21"


def test_nav_points_start_from_previous_close_and_skip_weekend():
    days = [["2026-12-10", 100], ["2026-12-11", 110], ["2026-12-12", 111], ["2026-12-14", 130], ["2026-12-15", 999]]
    got = _run(f'O.navPoints({json.dumps(days)}, "2026-12-14", "2026-12-15", 140)')
    assert got == [{"day": "2026-12-11", "value": 110}, {"day": "2026-12-14", "value": 130}, {"day": "2026-12-15", "value": 140}]


def test_nav_base_steps_only_on_deposits():
    pts = [{"day": "2026-12-11", "value": 100}, {"day": "2026-12-14", "value": 130}, {"day": "2026-12-15", "value": 125}]
    flows = [["2026-12-11", 50], ["2026-12-13", 40], ["2026-12-15", -10]]
    got = _run(f"O.withBase({json.dumps(pts)}, {json.dumps(flows)})")
    assert [p["base"] for p in got] == [100, 140, 130]
    assert [p["note"] for p in got] == ["", "入金 $40", "出金 $10"]


def test_nav_line_splits_gain_and_loss_where_it_crosses():
    pts = [{"day": "2026-12-14", "value": 90, "base": 100}, {"day": "2026-12-15", "value": 110, "base": 100}]
    code = (
        "global.window=global;global.DeskUI={esc:String};global.DeskCore={esc:String};global.document={addEventListener(){}};"
        f"require({json.dumps(str(STATIC / 'desk-ui-plan.js'))});console.log(DeskUI.valueLine({json.dumps(pts)}, true));"
    )
    res = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr
    line = {k: res.stdout.split(f'<path class="{k}" d="')[1].split('"')[0] for k in ("up", "down")}
    assert line["down"].startswith("M0.0,") and "L390.0," in line["down"]
    assert line["up"].startswith("M390.0,") and "L780.0," in line["up"]


def test_nav_line_shows_start_end_and_each_new_base():
    pts = [{"day": f"2026-12-{d:02d}", "value": v, "base": 100} for d, v in ((7, 100), (8, 105), (9, 90), (10, 95), (11, 120), (14, 110))]
    pts += [{"day": f"2026-12-{d}", "value": 130, "base": 150} for d in (15, 16, 17)]
    code = (
        "global.window=global;global.DeskUI={esc:String};global.DeskCore={esc:String};global.document={addEventListener(){}};"
        f"require({json.dumps(str(STATIC / 'desk-ui-plan.js'))});console.log(DeskUI.valueLine({json.dumps(pts)}, true));"
    )
    res = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr
    assert all(f">{v}</text>" in res.stdout for v in ("$100", "$90", "$130"))
    assert 'class="is-base"' in res.stdout and ">$150</text>" in res.stdout


def test_alloc_shows_loan_when_cash_negative():
    got = _run('O.allocItems([{symbol:"A",market_value:120},{symbol:"B",market_value:30}],100,-50,usd,String)')
    assert [(x["label"], x["pct"]) for x in got] == [("A", 120), ("B", 30), ("借款", -50)]


def test_follow_moves_with_positions_until_broker_reports():
    assert _run('[O.follow("k",100,5),O.follow("k",100,8),O.follow("k",104,8),O.follow("k",104,7)]') == [100, 103, 104, 103]


def test_daily_rows_join_fill_and_position_without_con_id():
    got = _run(
        'O.dailyRows([{symbol:"AAA",sec_type:"STK",con_id:9,qty:10,daily_pnl:30}],'
        '[{symbol:"AAA",sec_type:"STK",con_id:0,side:"SLD",qty:5,price:12,realized_pnl:20,exec_id:"1",time:"t"}],30,usd)'
    )
    assert len(got["rows"]) == 1
    assert (got["rows"][0]["real"], got["rows"][0]["day"]) == (20, 30)


def test_flex_close_replaces_half_day_nav(tmp_path):
    from ibkr_engine.db import init_db
    from ibkr_engine.state_machine import EngineStore

    store = EngineStore(init_db(tmp_path / "t.db"))
    store.upsert_daily_nav("2026-12-10", 1000.0, 5.0)
    assert store.merge_flex_nav([("2026-12-10", 1080.0), ("2026-12-11", 1100.0)]) == 1
    assert [(d, n) for d, n, _ in store.list_daily_nav()] == [("2026-12-10", 1080.0), ("2026-12-11", 1100.0)]


def test_leverage_read_from_fund_name():
    names = ["三倍做多半导体", "Direxion Daily TSLA Bull 2X Shares", "ProShares UltraPro QQQ", "ProShares Ultra QQQ", "英伟达", "Ulta Beauty", ""]
    code = (
        "global.window=global;global.document={addEventListener(){},querySelector(){return null},getElementById(){return null}};"
        f"require({json.dumps(str(STATIC / 'desk-core.js'))});"
        f"console.log(JSON.stringify({json.dumps(names)}.map(DeskCore.leverageOf)))"
    )
    res = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr
    assert json.loads(res.stdout) == [3, 2, 3, 2, 1, 1, 3]
