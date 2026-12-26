"""已实现按平仓挂单逐单成行：同单多笔成交合一、不同挂单不合并、买卖均价按真实方向、佣金含开平两腿。"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from ibkr_engine.models import ObservedExecution
from ibkr_engine.web.app import create_app

T0 = datetime(2026, 10, 6, 14, 0, tzinfo=timezone.utc)


def _seed(engine, symbol: str, rows: list[tuple]) -> None:
    """rows: (exec_id, perm_id, side, qty, price, commission, realized_pnl)"""
    for i, (eid, pid, side, qty, px, comm, rpnl) in enumerate(rows):
        engine.store.observe_execution(
            ObservedExecution(
                eid, pid, symbol, side, qty, px, T0 + timedelta(minutes=i),
                perm_id=pid, commission=comm, realized_pnl=rpnl, currency="USD", sec_type="STK", trade_date="2026-10-06",
            )
        )


def _report(client: TestClient) -> dict:
    return client.get("/api/reports/subbook?start=2026-10-06&end=2026-10-06&trader=all").json()


def test_short_day_splits_per_close_order_with_true_buy_sell_and_full_commission(engine) -> None:
    """虚构算例：空 1,000 股，4 张平仓单 4 行；其中 400 股平仓单拆成两笔成交仍为 1 行。"""
    _seed(engine, "SHRT", [
        ("o1", 1, "SLD", 300, 50.0, 3.0, 0.0),
        ("o2", 2, "SLD", 500, 51.0, 5.0, 0.0),
        ("o3", 3, "SLD", 200, 53.0, 2.0, 0.0),
        ("c1", 11, "BOT", 200, 54.0, 0.2, None),
        ("c2", 12, "BOT", 200, 55.0, 0.2, None),
        ("c3", 13, "BOT", 200, 54.5, 0.2, None),
        ("c4a", 14, "BOT", 300, 54.2, 0.3, None),
        ("c4b", 14, "BOT", 100, 54.2, 0.1, None),
    ])
    client = TestClient(create_app(engine))
    rep = _report(client)
    rts = sorted(rep["round_trips"], key=lambda r: r["sort_ts"])

    assert [r["qty"] for r in rts] == [200, 200, 200, 400]
    assert len({r["round_trip_id"] for r in rts}) == 4
    assert [round(r["sell_avg_price"], 2) for r in rts] == [50.0, 50.5, 51.0, 52.0]
    assert [round(r["buy_avg_price"], 2) for r in rts] == [54.0, 55.0, 54.5, 54.2]
    # 每行只关联自己配到的开仓单
    assert [sum(lo["leg_role"] == "open" for lo in r["linked_orders"]) for r in rts] == [1, 2, 1, 2]
    # 每行净盈亏 = 价差 - 展示佣金；佣金合计 = 开仓 10 + 平仓 1
    for r in rts:
        gross = (r["sell_avg_price"] - r["buy_avg_price"]) * r["qty"]
        assert abs(gross - r["comm_usd"] - r["net_pnl_usd"]) < 1e-6
    assert round(sum(r["comm_usd"] for r in rts), 2) == 11.0
    assert round(sum(r["net_pnl_usd"] for r in rts), 2) == -3291.0
    assert round(rep["cards"]["all"]["trade_net_pnl_usd"], 2) == -3291.0

    text = client.get("/api/reports/subbook.csv?start=2026-10-06&end=2026-10-06&trader=all").text.lstrip("\ufeff")
    first = next(r for r in csv.DictReader(io.StringIO(text)) if r["买均价"] == "54.00")
    assert first["卖均价"] == "50.00"


def test_oversell_closes_held_qty_and_opens_remainder_with_prorated_commission(engine) -> None:
    """买 200 卖 300：平多 200 计已实现，超出 100 为新开空；卖单佣金按 200/300 与 100/300 分摊。"""
    _seed(engine, "OVSL", [
        ("b200", 21, "BOT", 200, 10.0, 1.0, 0.0),
        ("s300", 22, "SLD", 300, 11.0, 3.0, 197.0),
        ("b100", 23, "BOT", 100, 10.5, 0.5, 48.5),
    ])
    rts = sorted(_report(TestClient(create_app(engine)))["round_trips"], key=lambda r: r["sort_ts"])
    assert [(r["direction"], r["qty"]) for r in rts] == [("long", 200), ("short", 100)]
    assert [round(r["comm_usd"], 2) for r in rts] == [3.0, 1.5]
    assert [round(r["net_pnl_usd"], 2) for r in rts] == [197.0, 48.5]
    assert (rts[1]["buy_avg_price"], rts[1]["sell_avg_price"]) == (10.5, 11.0)
