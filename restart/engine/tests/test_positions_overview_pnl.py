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
