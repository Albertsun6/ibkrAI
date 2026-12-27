"""归属修改流程：影响预览不写真账本、整单连带、平仓单不影响盈亏、撤销与拒绝覆盖后来的修改（虚构数据）。"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.models import ObservedExecution
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.owner_change import snapshot_owner_state
from ibkr_engine.web.app import create_app

# 这组用例测的是两人分账，用拆分前老库的默认值。
pytestmark = pytest.mark.usefixtures("two_person_ledger")

URL = "/api/bookkeeping/entries/batch-owner"


def _ex(eid, order, side, qty, px, day, hour, pnl=0.0, sym="ABC"):
    return ObservedExecution(
        eid, order, sym, side, qty, px, datetime(2026, 12, day, hour, 0, tzinfo=timezone.utc),
        commission=1.0, realized_pnl=pnl, currency="USD", sec_type="STK", trade_date=f"2026-12-{day:02d}",
    )


@pytest.fixture
def client(engine):
    for ex in [
        _ex("o1", 1, "BOT", 100, 10.0, 1, 15),
        _ex("c1", 2, "SLD", 40, 11.0, 2, 15, 38.6),
        _ex("c2", 3, "SLD", 60, 12.0, 2, 16, 118.4),
        # 独占开仓单
        _ex("x_o", 4, "BOT", 10, 20.0, 3, 15, sym="XYZ"),
        _ex("x_c", 5, "SLD", 10, 22.0, 3, 16, 18.0, sym="XYZ"),
        # 反手：卖 30 = 平 10 + 开空 20
        _ex("r_o", 6, "BOT", 10, 5.0, 4, 15, sym="REV"),
        _ex("r_x", 7, "SLD", 30, 6.0, 4, 16, 8.0, sym="REV"),
    ]:
        engine.store.observe_execution(ex)
    c = TestClient(create_app(engine))
    c.headers.update({"Origin": "http://testserver", "X-CSRF-Token": panel_csrf_token(engine)})
    assert c.get("/api/bookkeeping/people").status_code == 200
    return c


def _report(c):
    return c.get("/api/reports/subbook?start=2026-12-01&end=2026-12-10&trader=all").json()


def _rts(c, sym):
    return [r for r in _report(c)["round_trips"] if r["symbol"] == sym]


def _close(rt):
    return next(lo for lo in rt["linked_orders"] if lo["leg_role"] == "close")


def _post(c, path, targets, owner="me"):
    return c.post(URL + path, json={"targets": targets, "owner_id": owner})


def test_preview_lists_every_shared_row_and_matches_the_real_save(client, engine) -> None:
    rows = _rts(client, "ABC")
    assert len(rows) == 2 and all(r["switch_targets"] == [] for r in rows)
    assert all(r["owner_targets"] == [{"kind": "exec", "id": "o1"}] for r in rows)

    before, dump = _report(client), list(engine.store.conn._conn.iterdump())
    pv = _post(client, "/preview", rows[0]["owner_targets"]).json()
    assert pv["ok"], pv
    assert sorted(r["qty"] for r in pv["rows"]) == [40, 60] and not any(r["partial"] for r in pv["rows"])
    assert list(engine.store.conn._conn.iterdump()) == dump, "预览写了真账本"
    assert _report(client)["cards"] == before["cards"]

    assert _post(client, "", rows[0]["owner_targets"]).status_code == 200
    after = _report(client)
    for o in pv["owners"]:
        assert after["cards"][o["id"]]["trade_net_pnl_usd"] == pytest.approx(o["after_usd"])
        assert before["cards"][o["id"]]["trade_net_pnl_usd"] == pytest.approx(o["before_usd"])
    assert {r["trader_id"] for r in _rts(client, "ABC")} == {"me"}


def test_plain_close_order_has_no_effect_but_reversal_order_does(client) -> None:
    rt = _rts(client, "XYZ")[0]
    assert _close(rt)["owner_effect"] == "none"
    pv = _post(client, "/preview", [{"kind": "exec", "id": "x_c"}]).json()
    assert pv["rows"] == [] and pv["owners"] == []
    rev = _rts(client, "REV")[0]
    assert _close(rev)["owner_effect"] == "reversal"
    assert _post(client, "/preview", [{"kind": "exec", "id": "r_x"}]).json()["rows"] == []


def test_undo_restores_exact_state_and_refuses_to_overwrite_later_edits(client, engine) -> None:
    start = snapshot_owner_state(engine.store)
    tg = _rts(client, "ABC")[0]["owner_targets"]
    first = _post(client, "", tg).json()["change_id"]
    assert snapshot_owner_state(engine.store) != start
    assert client.post(URL + "/undo", json={"change_id": first}).status_code == 200
    assert snapshot_owner_state(engine.store) == start
    assert {r["trader_id"] for r in _rts(client, "ABC")} == {"partner"}
    assert client.post(URL + "/undo", json={"change_id": first}).status_code == 400

    a = _post(client, "", tg, "me").json()["change_id"]
    b = _post(client, "", tg, "partner").json()["change_id"]
    kept = snapshot_owner_state(engine.store)
    r = client.post(URL + "/undo", json={"change_id": a})
    assert r.status_code == 400 and "之后又改过" in r.json()["error"]
    assert snapshot_owner_state(engine.store) == kept
    assert client.post(URL + "/undo", json={"change_id": b}).status_code == 200
    assert client.post(URL + "/undo", json={"change_id": a}).status_code == 200
    assert snapshot_owner_state(engine.store) == start


def test_undo_restores_position_override_and_manual_entry(client, engine) -> None:
    from ibkr_engine.bookkeeping import add_bookkeeping_entry

    e = add_bookkeeping_entry(engine.store, entry_date="2026-12-05", kind="expense", category="x", person_id="partner", raw_amount=5)
    start = snapshot_owner_state(engine.store)
    res = _post(client, "", [{"kind": "bk", "id": str(e["id"])}, {"kind": "pos", "id": "STK:ABC:USD"}]).json()
    assert res["ok"], res
    assert snapshot_owner_state(engine.store) != start
    assert client.post(URL + "/undo", json={"change_id": res["change_id"]}).status_code == 200
    assert snapshot_owner_state(engine.store) == start


def test_invalid_change_fails_in_preview_and_saves_nothing(client, engine) -> None:
    start = snapshot_owner_state(engine.store)
    assert _post(client, "/preview", [{"kind": "bk", "id": "99999"}]).status_code == 400
    assert _post(client, "", [{"kind": "exec", "id": "x_o"}, {"kind": "bk", "id": "99999"}]).status_code == 400
    assert snapshot_owner_state(engine.store) == start
    assert engine.store.conn.execute("SELECT COUNT(*) AS n FROM owner_change_log").fetchone()["n"] == 0


def test_confirm_rules_and_dialog_text_in_node() -> None:
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if not node:
        pytest.skip("node 不可用")
    static = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static"
    js = r"""
const fs=require("fs"),path=require("path"),vm=require("vm"),assert=require("assert");
const w={setTimeout,clearTimeout};w.window=w;w.globalThis=w;vm.createContext(w);
for(const f of ["desk-ui.js","owner-change.js"]) vm.runInContext(fs.readFileSync(path.join(process.argv[1],f),"utf8"),w);
const O=w.OwnerChange, row=(key,partial)=>({key,partial:!!partial,symbol:"<b>",qty:4,total_qty:10,pnl_usd:5,from_names:["合作"],trade_date:"d"});
const k=O.rowKey("d|ABC|STK|long|partner|p:1"); assert.equal(k,"d|ABC|STK|long|p:1"); assert.equal(k,O.rowKey("d|ABC|STK|long|me|p:1"));
const need=(rows,lots,keys)=>O.needsConfirm({rows,lots},{keys});
assert.equal(need([row(k)],[],[k]),false);
assert.equal(need([],[],[k]),false);
assert.equal(need([row(k),row("x")],[],[k]),true);
assert.equal(need([row(k)],[row("l")],[k]),true);
assert.equal(need([row(k,true)],[],[k]),true);
assert.equal(need([row(k)],[],[]),true);
assert.equal(need([row(k),row("x")],[],[k,"x"]),true);
const h=O.renderConfirmHtml({owner_name:"我",rows:[row(k,true)],lots:[],owners:[{name:"我",before_usd:1,after_usd:6}]});
assert(h.includes("合作 → 我")&&h.includes("拆成两行")&&h.includes("data-oc-ok")&&!h.includes("<b>"));
console.log("ok");
"""
    p = subprocess.run([node, "-e", js, str(static)], capture_output=True, text=True)
    assert p.returncode == 0 and "ok" in p.stdout, p.stderr
