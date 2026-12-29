"""模拟盘自检：由人在终端里亲手启动一次，自己走完「建计划 → 成交 → 不开仓 → 恢复开仓 → 平仓」。

会真的往盈透模拟账户发单，所以要在终端里输入「开始」才跑，没有跳过确认的参数（ADR-0041：AI 不能替人启动）。
跑通后记下是哪一版（selftest_ok.json），实盘只认同一版（ADR-0042）。
发单仍由下单程序做，这里只建计划、传指令、看结果；每一步另外用只读连接向盈透核对持仓和挂单。
用法：restart/engine/.venv/bin/python restart/papertrader/selftest.py
"""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / d / "src") for d in ("engine", "papertrader", "autotrade")]
DATA = Path.home() / ".ibkr-engine-paper"
QTY, LEAD, LONG = 15, 90, 1800
GAP = 3       # 隔几秒看一次
STOP = 150.0  # 止损离区间多远：放远，免得没测完就被打掉


def make_plan(price: float, now: float) -> dict[str, Any]:
    """三档紧挨着现价，容易成交；止损放远。"""
    mid = round(price * 4) / 4
    return {
        "symbol": "MNQ", "live": True, "strategy": "1", "shares": QTY, "start": int(now) + LEAD, "end": int(now) + LEAD + LONG,
        "low": mid - 10, "high": mid + 10, "dev": 5.0, "stop_low": mid - 10 - STOP, "stop_high": mid + 10 + STOP,
    }  # fmt: skip


class Failed(RuntimeError):
    pass


def steps(run: Callable[[], dict], act: Callable[..., None], broker: Callable[[], dict], sleep: Callable[[float], None], say: Callable[[str], None]) -> None:
    """run：下单程序报的样子；broker：盈透说的持仓和挂单。对不上就抛 Failed。"""

    def until(what: str, ok: Callable[[dict], bool], sec: int, also: Callable[[dict, dict], bool] | None = None) -> None:
        """ok 只看程序；also 再问一次盈透，两边都对才算过。"""
        r, b = {}, None
        for _ in range(sec // GAP):
            r = run()
            if ok(r) and (also is None or also(r, b := broker())):
                return say(f"通过  {what}")
            sleep(GAP)
        raise Failed(f"{what}：等了 {sec} 秒没做到。程序：{r.get('state')} {r.get('doing')} {r.get('why')} {r.get('note')}；盈透：{b}")

    def flat_and_done(what: str) -> None:
        until(what, lambda r: r["state"] == "已结束", 120, lambda r, b: b["pos"] == 0 and b["orders"] == 0)

    try:
        until("到点开始", lambda r: r.get("state") == "运行", LEAD + 60)
        until("成交，持仓和盈透一致", lambda r: r["pos"] != 0, LONG - 600, lambda r, b: b["pos"] == r["pos"])
        act("hold")
        until("不开仓：进场单撤光，持仓和止损还在", lambda r: r["pos"] != 0 and r["held"], 60,
              lambda r, b: b["pos"] == r["pos"] and b["entries"] == 0 and b["stops"] >= abs(b["pos"]))  # fmt: skip
        act("resume")
        until("恢复开仓：不再停开，持仓还在", lambda r: r["pos"] != 0 and not r["held"] and not r["doing"], 30)
        r = run()
        far = round(r["last"] * (1.0015 if r["pos"] > 0 else 0.9985) * 4) / 4  # 离现价 0.15%（约 40 点），正常不会马上成交
        act("flat", far)
        until(f"限价平 {far:.2f}：挂上了或已成交", lambda r: any(o["kind"] == "close" for o in r["orders"]) or not r["pos"], 60)
        if run()["state"] == "运行":
            act("flat")
        flat_and_done("市价平：盈透持仓 0、挂单 0，计划结束")
    except BaseException:
        if run().get("state") == "运行":
            say("没走完，先平仓")
            act("flat")
            flat_and_done("收尾：盈透持仓 0、挂单 0")
        raise


def read_broker() -> dict[str, int]:
    """只读连接（编号 74）问盈透 MNQ 的持仓和挂单。"""
    import threading

    from ibapi.client import EClient
    from ibapi.wrapper import EWrapper

    from ibkr_engine.ib.safe_client import install_ibapi_guard

    install_ibapi_guard()
    out = {"pos": 0, "entries": 0, "stops": 0, "orders": 0}
    ready, orders, places = threading.Event(), threading.Event(), threading.Event()

    class Reader(EWrapper, EClient):
        def __init__(self) -> None:
            EClient.__init__(self, self)

        def nextValidId(self, _: int) -> None:  # noqa: N802
            ready.set()

        def openOrder(self, _: int, contract: Any, order: Any, state: Any) -> None:  # noqa: N802
            if contract.symbol != "MNQ" or contract.secType != "FUT":
                return
            out["orders"] += 1
            out["entries"] += str(order.orderRef).endswith("-entry")
            if order.orderType == "STP LMT" and state.status != "Inactive":
                out["stops"] += int(order.totalQuantity)

        def openOrderEnd(self) -> None:  # noqa: N802
            orders.set()

        def position(self, _: str, contract: Any, pos: Any, __: float) -> None:
            if contract.symbol == "MNQ" and contract.secType == "FUT":
                out["pos"] += int(pos)

        def positionEnd(self) -> None:  # noqa: N802
            places.set()

        def error(self, *_: Any, **__: Any) -> None:
            pass

    app = Reader()
    app.connect("127.0.0.1", 4002, 74)
    threading.Thread(target=app.run, daemon=True).start()
    try:
        if not ready.wait(10):
            raise Failed("只读连接连不上模拟盘的 Gateway（4002）")
        app.reqAllOpenOrders()
        app.reqPositions()
        if not (orders.wait(8) and places.wait(8)):
            raise Failed("盈透没有回话")
    finally:
        app.disconnect()
    return out


def main() -> int:
    import sqlite3
    from datetime import UTC, datetime

    from ibkr_engine.grid import auto_trade
    from ibkr_engine.grid.paper import Paper
    from papertrader.store import CODE

    paper = Paper(DATA)
    status = paper.status()
    if not status["connected"]:
        print("下单程序没在跑或没连上模拟盘：先在「自动交易」页点「启动」")
        return 2
    if status["code"] != CODE:
        print("在跑的下单程序是旧版：先在「自动交易」页点「停止」，再点「启动」")
        return 2
    if any(p["state"] in ("待开", "运行") for p in status["plans"].values()):
        print("还有计划在等或在跑，先结束它")
        return 2
    lasts = [p["last"] for p in status["plans"].values() if p.get("last", 0) > 10000]
    b = read_broker()
    if b["pos"] or b["orders"]:
        print(f"盈透还有 MNQ 持仓 {b['pos']}、挂单 {b['orders']}，先清掉")
        return 2
    text = input("MNQ 现价" + (f"（回车用 {lasts[-1]:.2f}，延迟的）" if lasts else "（看行情软件填）") + "：").strip().replace(",", "")
    try:
        price = float(text or (lasts[-1] if lasts else 0))
    except ValueError:
        price = 0.0
    if not 10000 < price < 100000:
        print("价格不对，没有开始")
        return 1
    plan = make_plan(price, time.time())
    print(f"\n模拟账户，MNQ {QTY} 手，{plan['low']:.2f} ~ {plan['high']:.2f}，止损 {plan['stop_low']:.2f} / {plan['stop_high']:.2f}。\n"
          f"{LEAD} 秒后开始，成交后依次测：不开仓、恢复开仓、限价平、市价平。最坏大约亏 {int((STOP + 10) * QTY * 2):,} 美元（模拟资金）。")
    if input("输入「开始」才会发单：").strip() != "开始":
        print("没有开始")
        return 1
    conn = sqlite3.connect(DATA / "engine.db", timeout=10)
    plan["start"], plan["end"] = int(time.time()) + LEAD, int(time.time()) + LEAD + LONG
    pid = auto_trade.save(conn, DATA, datetime.now(UTC), plan, "selftest", paper=True)
    conn.close()
    try:
        steps(lambda: paper.status()["plans"].get(pid, {}), lambda action, price=0.0: paper.ask(action, pid, price, actor="selftest"),
              read_broker, time.sleep, lambda s: print(time.strftime("%H:%M:%S"), s, flush=True))  # fmt: skip
    except (Failed, auto_trade.PlanError) as exc:
        print("没通过：", exc)
        return 1
    status = paper.status()
    if status["code"] == CODE:
        (DATA / "auto_trade" / "selftest_ok.json").write_text(json.dumps({"code": CODE, "at": time.time()}), encoding="utf-8")
    r = status["plans"][pid]
    print(f"全部通过。盈亏 {r['realized']:.2f}（模拟资金），成交 {r['count']} 笔")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
