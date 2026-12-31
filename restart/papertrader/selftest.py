"""模拟盘自检：由人在终端里亲手启动，一次测一组。

1 附带的单：整张成交后盈透那边止盈、止损、到点平仓都在 → 一张成交另外两张撤掉 → 到截止时间自己平掉。
2 按钮：不开仓 → 恢复开仓 → 限价平 → 市价平。

会真的往盈透模拟账户发单，所以要在终端里输入「开始」才跑，没有跳过确认的参数（ADR-0041：AI 不能替人启动）。
实盘之前建议先跑通一次，程序里不强制（ADR-0042）。
发单仍由下单程序做，这里只建计划、传指令、看结果；每一步另外用只读连接向盈透核对持仓和挂单。
用法：restart/engine/.venv/bin/python restart/papertrader/selftest.py
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / d / "src") for d in ("engine", "papertrader", "autotrade")]
DATA = Path.home() / ".ibkr-engine-paper"
QTY, LEAD, LONG, TRIO_LONG = 15, 90, 1800, 1200
LAST = 45     # 离截止不到这么多秒，就只等到点平仓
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
        bail(run, act, flat_and_done, say)
        raise


def bail(run: Callable[[], dict], act: Callable[..., None], flat_and_done: Callable[[str], None], say: Callable[[str], None]) -> None:
    if run().get("state") == "运行":
        say("没走完，先平仓")
        act("flat")
        flat_and_done("收尾：盈透持仓 0、挂单 0")


def whole(b: dict) -> bool:
    """盈透那边每一组都是止盈、止损、到点平仓三张，数量一样，合起来正好对上持仓。组号用盈透报回来的，没编成组就不算。"""
    waiting = {x["oid"] for x in b["rows"] if x["kind"] == "entry"}
    rows = [x for x in b["rows"] if x["kind"] != "entry" and x["parent"] not in waiting]  # 进场单还没成交的，附带的先不看
    groups: dict[str, list[dict]] = {}
    for x in rows:
        groups.setdefault(x["oca"], []).append(x)
    ok = all(oca and sorted("stop" if x["kind"] == "guard" else x["kind"] for x in xs) == ["clock", "stop", "take"]
             and len({(x["side"], x["qty"]) for x in xs}) == 1 for oca, xs in groups.items())  # fmt: skip
    return ok and sum(x["side"] * x["qty"] for x in rows if x["kind"] == "clock") == -b["pos"]


def trio_steps(run: Callable[[], dict], act: Callable[..., None], broker: Callable[[], dict], sleep: Callable[[float], None], say: Callable[[str], None],
               left: Callable[[], float]) -> list[str]:  # fmt: skip
    """left：离截止还有几秒。返回行情没走到、没测成的几项；对不上就抛 Failed。"""
    old, missed = set(broker()["execs"]), []

    def done(b: dict) -> set[str]:
        return {kind for key, kind in b["execs"].items() if key not in old}

    def wait(ok: Callable[[dict, dict], bool], until: float) -> tuple[bool, dict]:
        while True:
            b = broker()
            if ok(run(), b):
                return True, b
            if left() <= until:
                return False, b
            sleep(GAP)

    def flat_and_done(what: str) -> None:
        good, b = wait(lambda r, b: r["state"] == "已结束" and b["pos"] == 0 and not b["orders"], left() - 120)
        if not good:
            raise Failed(f"{what}：等了 120 秒没做到。盈透：{b}")
        say(f"通过  {what}")

    try:
        good, b = wait(lambda r, b: r.get("state") == "运行", TRIO_LONG - 60)
        if not good:
            raise Failed(f"没有开始：{run().get('note') or run().get('why')}")
        say("通过  到点开始")
        good, b = wait(lambda r, b: "entry" in done(b), LAST)
        if good:
            good, b = wait(lambda r, b: b["pos"] == r["pos"] and whole(b), max(LAST, left() - 90))
            if not good:
                raise Failed(f"成交后，止盈、止损、到点平仓没配齐：{b}")
            say("通过  整张成交后，三张都在盈透，编成一组" if b["pos"] else "通过  成交后，盈透的挂单和持仓对得上")
            good, b = wait(lambda r, b: bool(done(b) & {"take", "guard", "stop"}), LAST)
            if good:
                good, b = wait(lambda r, b: b["pos"] == r["pos"] and whole(b), max(LAST / 2, left() - 90))
                if not good:
                    raise Failed(f"一张成交后，同组的另外两张没撤干净：{b}")
                say("通过  一张成交，同组另外两张撤掉")
            else:
                missed.append("一张成交、另外两张撤掉")
        else:
            missed += ["三张都在", "一张成交、另外两张撤掉"]
        _, b = wait(lambda r, b: False, 5)
        held = any(x["kind"] == "clock" for x in b["rows"] if x["parent"] not in {y["oid"] for y in b["rows"] if y["kind"] == "entry"})
        wait(lambda r, b: False, 0)
        flat_and_done("到截止时间：盈透持仓 0、挂单 0，计划结束")
        kinds = done(broker())
        if not held:
            missed.append("到点单自己平掉")
        elif "clock" not in kinds:
            raise Failed("到截止时间，到点单没有成交，是程序补平的" if "close" in kinds else "到截止时间，没看到到点单成交")
        else:
            say("通过  到点单自己平掉" + ("，程序又补平了一部分" if "close" in kinds else ""))
    except BaseException:
        bail(run, act, flat_and_done, say)
        raise
    return missed


def read_broker() -> dict[str, Any]:
    """只读连接（编号 74）问盈透 MNQ 的持仓、挂单和今天的成交。"""
    import threading

    from ibapi.client import EClient
    from ibapi.execution import ExecutionFilter
    from ibapi.wrapper import EWrapper

    from ibkr_engine.ib.safe_client import install_ibapi_guard

    install_ibapi_guard()
    out: dict[str, Any] = {"pos": 0, "entries": 0, "stops": 0, "orders": 0, "rows": [], "execs": {}}
    ready, orders, places, trades = (threading.Event() for _ in range(4))

    class Reader(EWrapper, EClient):
        def __init__(self) -> None:
            EClient.__init__(self, self)

        def nextValidId(self, _: int) -> None:  # noqa: N802
            ready.set()

        def openOrder(self, oid: int, contract: Any, order: Any, state: Any) -> None:  # noqa: N802
            if contract.symbol != "MNQ" or contract.secType != "FUT":
                return
            out["orders"] += 1
            kind = str(order.orderRef).rsplit("-", 1)[-1]
            out["entries"] += kind == "entry"
            out["rows"].append({"oid": oid, "kind": kind, "side": 1 if order.action == "BUY" else -1, "qty": int(order.totalQuantity),
                                "parent": int(order.parentId), "oca": str(order.ocaGroup)})  # fmt: skip
            if order.orderType == "STP LMT" and state.status != "Inactive":
                out["stops"] += int(order.totalQuantity)

        def openOrderEnd(self) -> None:  # noqa: N802
            orders.set()

        def position(self, _: str, contract: Any, pos: Any, __: float) -> None:
            if contract.symbol == "MNQ" and contract.secType == "FUT":
                out["pos"] += int(pos)

        def positionEnd(self) -> None:  # noqa: N802
            places.set()

        def execDetails(self, _: int, contract: Any, execution: Any) -> None:  # noqa: N802
            if contract.symbol == "MNQ" and contract.secType == "FUT":
                out["execs"][execution.execId] = str(execution.orderRef).rsplit("-", 1)[-1]

        def execDetailsEnd(self, _: int) -> None:  # noqa: N802
            trades.set()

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
        app.reqExecutions(1, ExecutionFilter())
        if not (orders.wait(8) and places.wait(8) and trades.wait(8)):
            raise Failed("盈透没有回话")
    finally:
        app.disconnect()
    return out


def ask_broker(read: Callable[[], dict], sleep: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """盈透偶尔有一次不回话，不算没通过：再问两次。"""
    for _ in range(2):
        try:
            return read()
        except Failed:
            sleep(2)
    return read()


def main() -> int:
    import sqlite3
    from datetime import UTC, datetime
    from types import SimpleNamespace

    from ibkr_engine.grid import auto_trade
    from ibkr_engine.grid.paper import Paper
    from papertrader.store import CODE

    paper = Paper(DATA)
    status = paper.status()
    if status["running"] and status["code"] != CODE:
        print("在跑的下单程序是旧版，等它两分钟后自己退出再来")
        return 2
    if any(p["state"] in ("待开", "运行") for p in status["plans"].values()):
        print("还有计划在等或在跑，先结束它")
        return 2
    lasts = [p["last"] for p in status["plans"].values() if p.get("last", 0) > 10000]
    b = ask_broker(read_broker)
    if b["pos"] or b["orders"]:
        print(f"盈透还有 MNQ 持仓 {b['pos']}、挂单 {b['orders']}，先清掉")
        return 2
    buttons = input("测哪一组：1 附带的单，2 按钮（回车是 1）：").strip() == "2"
    long = LONG if buttons else TRIO_LONG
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
          f"{LEAD} 秒后开始，" + ("成交后依次测：不开仓、恢复开仓、限价平、市价平。" if buttons else f"看三张附带的单，{TRIO_LONG // 60} 分钟后到点自己平。")
          + f"最坏大约亏 {int((STOP + 10) * QTY * 2 * 2):,} 美元（两头都打到止损，模拟资金）。")
    if input("输入「开始」才会发单：").strip() != "开始":
        print("没有开始")
        return 1
    if not paper.status()["running"]:
        paper.start(SimpleNamespace(is_paper=True, ib_port=4002))
    for _ in range(30):
        if paper.status()["connected"]:
            break
        time.sleep(1)
    else:
        print("下单程序没连上模拟盘")
        return 2
    conn = sqlite3.connect(DATA / "engine.db", timeout=10)
    plan["start"], plan["end"] = int(time.time()) + LEAD, int(time.time()) + LEAD + long
    pid = auto_trade.save(conn, DATA, datetime.now(UTC), plan, "selftest", paper=True)
    conn.close()
    try:
        tools = (lambda: paper.status()["plans"].get(pid, {}), lambda action, price=0.0: paper.ask(action, pid, price, actor="selftest"),
                 lambda: ask_broker(read_broker), time.sleep, lambda s: print(time.strftime("%H:%M:%S"), s, flush=True))  # fmt: skip
        missed = steps(*tools) if buttons else trio_steps(*tools, lambda: plan["end"] - time.time())
    except (Failed, auto_trade.PlanError) as exc:
        print("没通过：", exc)
        return 1
    r = paper.status()["plans"][pid]
    print(("没走到、没测成：" + "、".join(missed) + "。换个时候再跑一次。" if missed else "全部通过。") + f"盈亏 {r['realized']:.2f}（模拟资金），成交 {r['count']} 笔")
    return 1 if missed else 0


if __name__ == "__main__":
    raise SystemExit(main())
