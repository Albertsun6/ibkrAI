"""成交列表、计数与固定列 CSV 必须逐笔同序。"""

import subprocess
from pathlib import Path
from types import SimpleNamespace

from ibkr_engine.order_archive_query import query_orders_archive


def test_fills_export_matches_visible_rows():
    subprocess.run(["node", str(Path(__file__).with_name("frontend") / "fills.cjs")], check=True)


def test_history_current_and_extended_limits():
    orders = [
        SimpleNamespace(symbol="DEMO", status="Filled", perm_id=i, ib_order_id=i, client_id=4)
        for i in range(1, 502)
    ]
    current = query_orders_archive(None, broker_completed=orders[:201], limit=200)
    extended = query_orders_archive(None, broker_completed=orders, limit=501)
    assert len(current) == 200
    assert len(extended) == 500
    assert len({row["ib_order_id"] for row in extended}) == 500
