"""只给手动用的两样：一键全撤，和用 0 号改撤盈透软件里手动挂的单。自动交易不引用这个文件。

0 号每次用时才连，一次一件，用完就断。发之前先记账，记在 0 号名下，不和 71 的同号单混。
"""

from __future__ import annotations

import json
import logging
import queue
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ibapi.client import EClient
from ibapi.order_cancel import OrderCancel
from ibapi.wrapper import EWrapper

from ibkr_engine.account_ledger import classify_accounts
from ibkr_engine.ib.readonly import parse_ib_error
from ibkr_engine.orderd import ledger as L
from ibkr_engine.orderd import wire
from ibkr_engine.trading.order_ack import ERR_KIND_CANCELLED, classify_order_error
from ibkr_engine.trading.order_checks import negotiate_early_fields, ready_to_resend, verify_bound_manual_order_terms

log = logging.getLogger("ibkr_engine.orderd.manual")

STEP_SEC = 3.5  # 连上、拿到挂单、每张等回话，各等这么久
ZERO_KINDS = frozenset({"zero_cancel", "zero_amend"})
_GONE = {"Cancelled", "ApiCancelled"}


class ManualWire(wire.WireClient):
    def wipe(self) -> None:
        """撤掉这个账户的全部挂单，不管是谁下的。"""
        self.through(wire.GLOBAL_CANCEL, lambda: EClient.reqGlobalCancel._original(self, OrderCancel()))

    def bind(self) -> None:
        """只有 0 号能用：把盈透软件里手动挂的单认过来。"""
        self.through(wire.BIND, lambda: EClient.reqOpenOrders._original(self))


class ZeroRules(wire.Rules):
    """0 号的规则。只能动刚认过来、又刚记过账的那一张。"""

    client_id = 0
    allowed = frozenset({wire.PLACE, wire.CANCEL, wire.BIND})

    def __init__(self, label: str, port: int, kind: str) -> None:
        self.label, self.ports, self.kind = label, frozenset({port}), kind
        self.now: int | None = None  # 手动单的单号可能是 0 或负数，不能拿 0 当「没有」

    def account_error(self, accounts: list[str]) -> str:
        return "" if classify_accounts(accounts) == self.kind else f"登录的不是{self.label}账户"

    def place_error(self, order_id: int, contract: Any, order: Any) -> str:
        if order_id != self.now:
            return "没记过账的单，不发"
        return "" if order.whatIf is False else "真单带着试算标记，不发"

    def cancel_error(self, order_id: int) -> str:
        return "" if order_id == self.now else "没记过账的撤单，不发"


class _Ears(EWrapper):
    def __init__(self) -> None:
        super().__init__()
        self.box: queue.Queue = queue.Queue()

    def nextValidId(self, orderId: int) -> None:  # noqa: N802, N803
        self.box.put(("hello", ""))

    def managedAccounts(self, accountsList: str) -> None:  # noqa: N802, N803
        self.box.put(("accounts", accountsList))

    def openOrder(self, orderId, contract, order, orderState) -> None:  # noqa: N802, N803
        self.box.put(("open", int(orderId), contract, order))

    def openOrderEnd(self) -> None:  # noqa: N802
        self.box.put(("open_end",))

    def orderStatus(self, orderId, status, *args: Any) -> None:  # noqa: N802, N803
        self.box.put(("status", int(orderId), str(status)))

    def error(self, *args: Any, **kwargs: Any) -> None:
        self.box.put(("error", *parse_ib_error(*args, **kwargs)))

    def connectionClosed(self) -> None:  # noqa: N802
        self.box.put(("closed",))


class _Stop(Exception):
    """办不下去了。文字给人看。"""


class ZeroJob:
    """一次 0 号改撤，在自己的线程里从头办到尾。返回给人看的一句话，空就是办成了。"""

    def __init__(self, ledger_path: Path, cmd: Any, rules: ZeroRules, port: int) -> None:
        self.ledger_path, self.cmd, self.rules, self.port = ledger_path, cmd, rules, port
        self.body = json.loads(cmd["body"])
        self.ears = _Ears()
        self.client = ManualWire(self.ears, rules)
        self.gone: dict[int, str] = {}  # 单号 → 撤掉了还是成交了

    def run(self) -> str:
        self.ledger = L.Ledger(self.ledger_path)
        try:
            self._open()
            return self._cancel() if self.cmd["kind"] == "zero_cancel" else self._amend()
        except (_Stop, wire.NotSent, wire.Unsure) as exc:
            return str(exc)
        except Exception as exc:  # noqa: BLE001  账上已写明发没发，这里只补一句原因
            log.exception("0 号改撤出错")
            return f"出错：{exc}"
        finally:
            for x in self.ledger.legs(self.cmd["cmd_id"]):
                if x["state"] in (L.SENDING, L.SENT):
                    self.ledger.leg(self.cmd["cmd_id"], x["idx"], L.UNSURE, "没等到回话")
            self.ledger.close()
            self.client.disconnect()

    # ---------- 连上、认单 ----------
    def _open(self) -> None:
        def go() -> None:
            try:
                self.client.connect(wire.HOST, self.port, 0)
                if self.client.isConnected():
                    self.client.run()
            except Exception as exc:  # noqa: BLE001  连不上的样子很多
                log.warning("0 号没连上：%s", exc)
            self.ears.box.put(("closed",))

        threading.Thread(target=go, daemon=True, name="orderd-zero").start()
        hello = False
        for item in self._hear("0 号连不上盈透，没改动"):
            hello = hello or item[0] == "hello"
            if item[0] == "accounts":
                self.client.accounts = [a.strip() for a in item[1].split(",") if a.strip()]
            if hello and self.client.accounts:
                break
        if error := self.client.identity_error():
            raise _Stop(error)
        self.client.bind()
        self.found: dict[int, list[tuple[int, Any, Any]]] = {}  # 永久编号 → 认到的
        for item in self._hear("没等到盈透的手动单列表，没改动"):
            if item[0] == "open" and int(item[2].conId or 0) == int(self.body["con_id"]):
                self.found.setdefault(int(item[3].permId or 0), []).append(item[1:])
            elif item[0] == "open_end":
                return

    def _hear(self, late: str, sec: float = STEP_SEC):
        """一条条听，到时间还没等到就停。"""
        end = time.monotonic() + sec
        while True:
            try:
                item = self.ears.box.get(timeout=max(0.0, end - time.monotonic()))
            except queue.Empty:
                raise _Stop(late) from None
            if item[0] == "closed":
                raise _Stop("和盈透的连接断了")
            if item[0] == "error":
                if item[2] == 326:
                    raise _Stop("0 号正被别的程序占着，没改动")
                if item[2] == 321:
                    raise _Stop("IB Gateway 是只读模式，改不了")
            elif item[0] == "status" and item[2] in (*_GONE, "Filled"):
                self.gone[item[1]] = item[2]
            yield item

    def _target(self, perm: int) -> tuple[int, Any, Any]:
        hits = {oid: (oid, c, o) for oid, c, o in self.found.get(perm, []) if int(o.clientId or 0) == 0}
        if len(hits) != 1:
            raise _Stop("盈透里找不到这张手动单，请刷新挂单再试" if not hits else "同一个永久编号对上好几张单，没改动")
        return next(iter(hits.values()))

    def _send(self, idx: int, oid: int, perm: int, go: Callable[[], None]) -> None:
        cmd_id = self.cmd["cmd_id"]
        if self.ledger.expired(self.cmd):
            raise _Stop("等太久，没发出去，请再点一次" if idx == 0 else "时间不够，剩下的没撤，请刷新挂单再试")
        self.ledger.sending(cmd_id, idx, 0, oid)
        self.ledger.leg(cmd_id, idx, L.SENDING, perm_id=perm)
        self.rules.now = oid
        try:
            go()
        except wire.NotSent as exc:
            self.ledger.leg(cmd_id, idx, L.NOT_SENT, str(exc))
            raise
        except wire.Unsure as exc:
            self.ledger.leg(cmd_id, idx, L.UNSURE, str(exc))
            raise
        finally:
            self.rules.now = None
        self.ledger.leg(cmd_id, idx, L.SENT)

    def _mark(self, idx: int, state: str, note: str = "") -> None:
        self.ledger.leg(self.cmd["cmd_id"], idx, state, note)

    # ---------- 撤 ----------
    def _cancel(self) -> str:
        perms = [int(p) for p in self.body["perm_ids"]]
        targets = [(p, self._target(p)[0]) for p in perms]  # 有一张对不上就一张都不撤
        for idx, (perm, oid) in enumerate(targets):
            self._cancel_one(idx, perm, oid)
        return ""

    def _cancel_one(self, idx: int, perm: int, oid: int) -> None:
        if oid not in self.gone:  # 二选一撤了一张，盈透会把另一张连带撤掉，不用再撤
            self._send(idx, oid, perm, lambda: self.client.cancel(oid))
            refused = ""
            try:
                for item in self._hear("撤单没等到回话，请刷新挂单核对"):
                    if oid in self.gone:
                        break
                    if item[0] != "error" or item[1] != oid:
                        continue
                    if item[2] == 202:
                        self.gone[oid] = "Cancelled"
                        break
                    if item[2] in (10147, 10148):  # 刚被连带撤掉时也回这两个码，等它的状态再下结论
                        refused = f"撤单被拒（{item[2]} {item[3]}）"
                    elif item[2] in (135, 136, 161, 201):
                        refused = f"撤单被拒（{item[2]} {item[3]}）"
                        raise _Stop(refused)
            except _Stop:
                if refused:
                    self._mark(idx, L.REJECTED, refused)
                    raise _Stop(refused) from None
                raise
        else:
            self.ledger.sending(self.cmd["cmd_id"], idx, 0, oid)
            self.ledger.leg(self.cmd["cmd_id"], idx, L.SENDING, perm_id=perm)
        if self.gone[oid] == "Filled":
            self._mark(idx, L.FILLED)
            raise _Stop("这张手动单已经成交，没撤成")
        self._mark(idx, L.CANCELLED)

    # ---------- 改 ----------
    def _amend(self) -> str:
        b, perm = self.body, int(self.body["perm_id"])
        oid, contract, order = self._target(perm)
        if error := verify_bound_manual_order_terms(contract, order, perm_id=perm, target_con_id=int(b["con_id"]), qty=b["qty"], expected_terms=b["expected"]):
            raise _Stop(error)
        if error := ready_to_resend(contract, order):
            raise _Stop(error)
        order.eTradeOnly = order.firmQuoteOnly = False
        for name, key in (("totalQuantity", "qty"), ("lmtPrice", "limit"), ("auxPrice", "stop")):
            if b[key] is not None:
                setattr(order, name, type(getattr(order, name))(str(b[key])))
        order.transmit = True
        negotiate_early_fields(self.client, order)
        self._send(0, oid, perm, lambda: self.client.place(oid, contract, order))
        for item in self._hear("改单没等到回话，请刷新挂单核对"):
            if oid in self.gone:
                note = "这张手动单已经" + ("成交" if self.gone[oid] == "Filled" else "撤掉") + "，没改成"
                self._mark(0, L.REJECTED, note)
                return note
            if item[0] == "open" and item[1] == oid and int(item[3].permId or 0) == perm and _took(item[3], b):
                self._mark(0, L.ACKED)
                return ""
            if item[0] == "error" and item[1] == oid and classify_order_error(item[2], item[3], action="amend") in ("reject", ERR_KIND_CANCELLED):
                note = f"改单被拒（{item[2]} {item[3]}）"
                self._mark(0, L.REJECTED, note)
                return note
        return ""


def _took(order: Any, body: dict[str, Any]) -> bool:
    """盈透回显的是不是要改成的样子。没要改的不比。"""
    return all(
        body[key] is None or abs(float(getattr(order, name)) - float(body[key])) <= 1e-4
        for name, key in (("totalQuantity", "qty"), ("lmtPrice", "limit"), ("auxPrice", "stop"))
    )
