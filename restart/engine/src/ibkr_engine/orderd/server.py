"""下单程序主体。一个线程做所有决定：领指令、发出、听回话、记账。

盈透的回话由 ibapi 自己的线程收进队列，这里一条条处理，所以没有两件事同时改账。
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

from ibapi.const import UNSET_DECIMAL, UNSET_DOUBLE
from ibapi.execution import ExecutionFilter
from ibapi.wrapper import EWrapper

from ibkr_engine.account_ledger import classify_accounts
from ibkr_engine.atomic_json import atomic_write_json
from ibkr_engine.ib.readonly import parse_ib_error
from ibkr_engine.orderd import ledger as L
from ibkr_engine.orderd import manual_wire, wire
from ibkr_engine.orderd.ask import account_tag
from ibkr_engine.orderd.bell import Bell
from ibkr_engine.orderd.codec import unpack
from ibkr_engine.orderd.ids import MAX_JUMP, NoLock, OrderIds
from ibkr_engine.trading.order_ack import ERR_KIND_CANCEL_FAIL, ERR_KIND_CANCEL_OK, classify_order_error

log = logging.getLogger("ibkr_engine.orderd")

ANSWER_SEC = 10.0      # 发出去后等盈透回话，过了算说不清
SYNC_SEC = 20.0        # 连上后把挂单、已完成、成交对一遍，过了就重连
RETRY_SEC = 5.0
EXEC_REQ = 2_000_000_001  # 不和单号撞
_LIVE = {"Submitted", "PreSubmitted"}
_GONE = {"Cancelled", "ApiCancelled"}
_WAITING_ANSWER = (L.SENDING, L.SENT)


def flag_error(trial: bool, order: Any) -> str:
    """说是试算的，试算标记必须是真；说是真单的，必须是假。含糊的一律不发。"""
    if order.whatIf is trial:
        return ""
    return "说是试算却没带试算标记，不发" if trial else "真单带着试算标记，不发"


class ManualRules(wire.Rules):
    """手动单的规则。只有主程序刚记过账的那个单号能发。全撤只有手动能用。"""

    allowed = wire.Rules.allowed | {wire.GLOBAL_CANCEL}

    def __init__(self, label: str, port: int, client_id: int, kind: str) -> None:
        self.label, self.ports, self.client_id, self.kind = label, frozenset({port}), client_id, kind
        self.now = 0
        self.trial = False  # 正在发的这张说好是试算

    def account_error(self, accounts: list[str]) -> str:
        return "" if classify_accounts(accounts) == self.kind else f"登录的不是{self.label}账户"

    def place_error(self, order_id: int, contract: Any, order: Any) -> str:
        return flag_error(self.trial, order) or ("" if order_id == self.now else "没记过账的单，不发")

    def cancel_error(self, order_id: int) -> str:
        return "" if order_id == self.now else "没记过账的撤单，不发"


class Ears(EWrapper):
    """盈透说的每句话，原样排进队列。"""

    def __init__(self, box: queue.Queue) -> None:
        super().__init__()
        self.box = box

    def nextValidId(self, orderId: int) -> None:  # noqa: N802, N803
        self.box.put(("next_id", orderId))

    def managedAccounts(self, accountsList: str) -> None:  # noqa: N802, N803
        self.box.put(("accounts", accountsList))

    def openOrder(self, orderId, contract, order, orderState) -> None:  # noqa: N802, N803
        self.box.put(("open", orderId, order, orderState))

    def openOrderEnd(self) -> None:  # noqa: N802
        self.box.put(("open_end",))

    def orderStatus(self, orderId, status, filled, remaining, avgFillPrice, permId, parentId, lastFillPrice, clientId, whyHeld, mktCapPrice) -> None:  # noqa: N802, N803
        self.box.put(("status", int(clientId), int(orderId), int(permId or 0), str(status), float(filled)))

    def completedOrder(self, contract, order, orderState) -> None:  # noqa: N802, N803
        self.box.put(("completed", order, orderState))

    def completedOrdersEnd(self) -> None:  # noqa: N802
        self.box.put(("completed_end",))

    def execDetails(self, reqId, contract, execution) -> None:  # noqa: N802, N803
        self.box.put(("exec", execution))

    def execDetailsEnd(self, reqId) -> None:  # noqa: N802, N803
        self.box.put(("exec_end",))

    def commissionAndFeesReport(self, report) -> None:  # noqa: N802, N803
        self.box.put(("fee", str(report.execId)))

    def error(self, *args: Any, **kwargs: Any) -> None:
        self.box.put(("error", *parse_ib_error(*args, **kwargs)))

    def connectionClosed(self) -> None:  # noqa: N802
        self.box.put(("closed",))


class Server:
    def __init__(self, ledger: L.Ledger, ids: OrderIds, rules: ManualRules, port: int, status_path: Path, current: Callable[[], bool] = lambda: True, code: str = "") -> None:
        self.ledger, self.ids, self.rules, self.port, self.status_path, self.current = ledger, ids, rules, port, Path(status_path), current
        self.cid, self.code = rules.client_id, code
        self.box: queue.Queue = queue.Queue()
        self.bell = Bell(ledger.path, "orderd", "engine")
        self.client: manual_wire.ManualWire | None = None
        self.zero = ""  # 正在用 0 号办的那条指令，一次一件
        self.next_id = self.seen = 0
        self.up = self.ready = self.leaving = False
        self.why = "还没连上盈透"
        self.sync_by = self.retry_at = self.told_at = self.looked_at = 0.0
        self.waiting: dict[str, float] = {}       # 发出去还在等回话的指令 → 等到几时
        self.want: dict[tuple[str, int], tuple] = {}  # 改单要改成什么
        self.trials: dict[int, str] = {}          # 这次连接上问出去的试算：单号 → 指令。断线就清空，断线前的回话不再认
        self.cleaning: set[int] = set()           # 没放行的主单，正在清掉
        self.last: dict[tuple, tuple] = {}        # 每张单上次说的，一样的不重复转告
        self.execs: set[str] = set()
        self.said: tuple = ()

    # ---------- 主循环 ----------
    def run(self) -> None:
        self.ledger.recover()
        self.ledger.prune()
        threading.Thread(target=self._listen, daemon=True, name="orderd-bell").start()
        try:
            while not (self.leaving and not self.waiting and not self.zero):
                self.step(0.5)
        finally:
            self._drop()
            self.why = "已退出"
            self._status(True)
            self.bell.close()

    def step(self, wait: float) -> None:
        now = time.monotonic()
        if self.client is None and now >= self.retry_at and not self.leaving:
            self._connect()
        try:
            item = self.box.get(timeout=wait)
        except queue.Empty:
            item = ("wake",)
        while True:
            getattr(self, f"_on_{item[0]}", lambda *a: None)(*item[1:])
            try:
                item = self.box.get_nowait()
            except queue.Empty:
                break
        self._late()
        if not self.leaving:
            self._work()
        if not self.leaving and time.monotonic() - self.looked_at >= 5:
            self.looked_at = time.monotonic()
            if not self.current():  # 换了代码：办完手上的就退，由合天拉起新的；退回旧版时就此放号
                log.info("换了版本或换了账户，办完手上的就退出")
                self.leaving = True
        self._status()

    def stop(self) -> None:
        self.leaving = True
        self.box.put(("wake",))

    def _listen(self) -> None:
        while True:
            try:
                if self.bell.wait(1.0):
                    self.box.put(("wake",))
            except OSError:
                return

    # ---------- 连接 ----------
    def _connect(self) -> None:
        self.client = client = manual_wire.ManualWire(Ears(self.box), self.rules)
        self.up = self.ready = False
        self.next_id = 0
        self.sync_by = time.monotonic() + SYNC_SEC

        def go() -> None:  # 网关没登录完时会连得上、不吭声，放旁边等，主循环不能跟着停
            try:
                client.connect(wire.HOST, self.port, self.cid)
                if client.isConnected():
                    client.run()
                    return
            except Exception as exc:  # noqa: BLE001  连不上的样子很多，都当没连上
                log.warning("连不上盈透：%s", exc)
            client.wrapper.box.put(("closed",))

        threading.Thread(target=go, daemon=True, name="orderd-ib").start()

    def _drop(self, why: str = "") -> None:
        client, self.client = self.client, None
        self.up = self.ready = False
        self.why = why or self.why
        self.retry_at = time.monotonic() + RETRY_SEC
        if client is not None:
            client.wrapper.box = queue.Queue()  # 旧连接晚到的话不再听
            client.disconnect()
        self.trials.clear()
        for cmd_id in list(self.waiting):
            self._give_up(cmd_id, "连接断了")

    def _on_closed(self) -> None:
        self._drop("和 IB Gateway 的连接断了" if self.up else "" if "占着" in self.why else "没连上 IB Gateway")

    def _on_next_id(self, oid: int) -> None:
        self.next_id = max(self.next_id, int(oid))
        self._hello()

    def _on_accounts(self, text: str) -> None:
        if self.client is None:
            return
        self.client.accounts = [a.strip() for a in text.split(",") if a.strip()]
        if error := self.client.identity_error():
            self._drop(error)
            return
        self._hello()

    def _hello(self) -> None:
        if self.client is None or self.up or not self.next_id or not self.client.accounts:
            return
        self.up = True
        self.client.reqAllOpenOrders()

    def _on_open_end(self) -> None:
        if self.client is not None and self.up and not self.ready:
            self.client.reqExecutions(EXEC_REQ, ExecutionFilter())

    def _on_exec_end(self) -> None:  # 先有成交再看已完成：成交一部分又撤掉的，记「已撤」时数量已经在账上
        if self.client is not None and self.up and not self.ready:
            self.client.reqCompletedOrders(False)

    def _on_completed_end(self) -> None:
        if self.client is None or not self.up or self.ready:
            return
        self.ready, self.why = True, ""
        self._sweep()
        self._tell("ready", {})

    # ---------- 办指令 ----------
    def _work(self) -> None:
        if self.client is not None and not self.ready:
            return  # 刚连上，正在认账户、对账，很快就好；等不及的会自己过期
        while (cmd := self.ledger.claim()) is not None:
            if not self.ready:
                self._refuse(cmd["cmd_id"], self.why or "没连上盈透")
                continue
            try:
                body = json.loads(cmd["body"])
                run = {"place": self._place, "whatif": self._place, "amend": self._amend, "cancel": self._cancel,
                       "wipe": self._wipe, "zero_cancel": self._zero, "zero_amend": self._zero}[cmd["kind"]]
            except (KeyError, ValueError):
                self._refuse(cmd["cmd_id"], "看不懂这条指令")
                continue
            run(cmd, body)
            if cmd["cmd_id"] == self.zero or not self.ledger.legs(cmd["cmd_id"]):
                continue
            self.waiting[cmd["cmd_id"]] = time.monotonic() + ANSWER_SEC
            self._tell("sent", {}, cmd["cmd_id"])
            self._settle(cmd["cmd_id"])

    def _refuse(self, cmd_id: str, why: str) -> None:
        self.ledger.finish(cmd_id, why)
        self._tell("done", {"note": why, "not_sent": True}, cmd_id)

    def _own_next(self) -> int:
        """盈透给的无条件跟；别人用过的，高出太多当坏数。"""
        own = max(self.next_id, self.ledger.max_order_id(self.cid) + 1)
        return self.seen + 1 if own <= self.seen < own + MAX_JUMP else own

    def _place(self, cmd: Any, body: dict[str, Any]) -> None:
        cmd_id = cmd["cmd_id"]
        try:
            legs = [(unpack(x["contract"]), unpack(x["order"]), x.get("parent")) for x in body["legs"]]
        except (KeyError, TypeError, AttributeError) as exc:
            self._refuse(cmd_id, f"看不懂这张单：{exc}")
            return
        trial = cmd["kind"] == "whatif"
        if error := next((e for _, o, _ in legs if (e := flag_error(trial, o))), ""):
            self._refuse(cmd_id, error)
            return
        if body.get("who") and body["who"] != account_tag(self.client.accounts):
            self._refuse(cmd_id, "登录的不是同一个账户")
            return
        try:
            with self.ids.group(self._own_next()) as taker:
                nums = [taker.take() for _ in legs]
                for i, (contract, order, parent) in enumerate(legs):
                    if self.ledger.expired(cmd):
                        if i == 0:
                            self._refuse(cmd_id, "等太久，没发出去，请再点一次")
                        break
                    order.orderId, order.clientId = nums[i], self.cid
                    if parent is not None:
                        order.parentId = nums[parent]
                    if not self._send(cmd_id, i, nums[i], lambda c=contract, o=order: self.client.place(o.orderId, c, o), "" if trial else order.orderRef, trial):
                        break
            self.next_id = max(self.next_id, taker.next)
        except NoLock as exc:
            self._refuse(cmd_id, str(exc))
            return
        self._half(cmd_id, body)

    def _amend(self, cmd: Any, body: dict[str, Any]) -> None:
        contract, order, oid = unpack(body["contract"]), unpack(body["order"]), int(body["order_id"])
        if self.ledger.expired(cmd):
            self._refuse(cmd["cmd_id"], "等太久，没发出去，请再点一次")
            return
        order.orderId, order.clientId = oid, self.cid
        self.want[cmd["cmd_id"], oid] = _terms(order)
        self._send(cmd["cmd_id"], 0, oid, lambda: self.client.place(oid, contract, order), order.orderRef)

    def _cancel(self, cmd: Any, body: dict[str, Any]) -> None:
        for i, oid in enumerate(body["order_ids"]):
            if self.ledger.expired(cmd):
                if i == 0:
                    self._refuse(cmd["cmd_id"], "等太久，没发出去，请再点一次")
                break
            self._send(cmd["cmd_id"], i, int(oid), lambda n=int(oid): self.client.cancel(n))  # 一张没撤成，别的照撤

    def _wipe(self, cmd: Any, _body: dict[str, Any]) -> None:
        """一键全撤。盈透不会逐条回这一句，发出去就算办完，各张撤没撤看它们自己的状态。"""
        if self.ledger.expired(cmd):
            self._refuse(cmd["cmd_id"], "等太久，没发出去，请再点一次")
        elif self._send(cmd["cmd_id"], 0, 0, self.client.wipe):
            self.ledger.leg(cmd["cmd_id"], 0, L.ACKED)

    def _zero(self, cmd: Any, _body: dict[str, Any]) -> None:
        """0 号要连、要等，放旁边办，不耽误别的单。"""
        cmd_id = cmd["cmd_id"]
        if self.zero:
            self._refuse(cmd_id, "上一张手动单还在处理，过几秒再试")
            return
        self.zero, box = cmd_id, self.box
        job = manual_wire.ZeroJob(self.ledger.path, cmd, manual_wire.ZeroRules(self.rules.label, self.port, self.rules.kind), self.port)
        threading.Thread(target=lambda: box.put(("zero_done", cmd_id, job.run())), daemon=True, name="orderd-zero-job").start()

    def _on_zero_done(self, cmd_id: str, note: str) -> None:
        self.zero = ""
        legs = self.ledger.legs(cmd_id)
        if not legs:
            self._refuse(cmd_id, note)
        elif self.ledger.finish(cmd_id, note):
            self._tell("done", {"legs": [x["state"] for x in legs], "note": note}, cmd_id)

    def _send(self, cmd_id: str, idx: int, oid: int, go: Callable[[], None], ref: str = "", trial: bool = False) -> bool:
        """先记「正在发」，再发，发完按实际结果记。"""
        if self.client is None:
            return False
        self.ledger.sending(cmd_id, idx, self.cid, oid, ref)
        self.rules.now, self.rules.trial = oid, trial
        if trial:
            self.trials[oid] = cmd_id
        try:
            go()
        except wire.NotSent as exc:
            self.ledger.leg(cmd_id, idx, L.NOT_SENT, str(exc))
            return False
        except wire.Unsure as exc:
            self.ledger.leg(cmd_id, idx, L.UNSURE, str(exc))
            return False
        finally:
            self.rules.now, self.rules.trial = 0, False
        self.ledger.leg(cmd_id, idx, L.SENT)
        return True

    def _half(self, cmd_id: str, body: dict[str, Any]) -> None:
        """只发了一部分。最后一张才放行的，前面的都没生效，清掉；其余的留着，标出来。"""
        legs = self.ledger.legs(cmd_id)
        sent = [x for x in legs if x["state"] not in (L.NOT_SENT, L.CANCELLED, L.REJECTED)]
        if not sent or len(sent) == len(body["legs"]):
            return
        held = not any(x["filled"] for x in legs) and all(not unpack(body["legs"][x["idx"]]["order"]).transmit for x in sent)
        self._tell("half", {"held": held, "sent": len(sent), "of": len(body["legs"])}, cmd_id)
        if not held or self.client is None:
            return
        for x in sent:
            self.cleaning.add(x["order_id"])
            self.rules.now = x["order_id"]
            try:
                self.client.cancel(x["order_id"])
            except (wire.NotSent, wire.Unsure) as exc:
                log.warning("没放行的单 %s 没清掉：%s", x["order_id"], exc)
            finally:
                self.rules.now = 0

    def _sweep(self) -> None:
        """重新连上、三份都对完：没发全的组，能证明整组没放行的就清掉。"""
        for cmd_id in self.ledger.halves():
            self._half(cmd_id, json.loads(self.ledger.command(cmd_id)["body"]))
        for row in self.ledger.db.execute("SELECT cmd_id FROM commands WHERE state=?", (L.TAKEN,)).fetchall():
            if row["cmd_id"] not in self.waiting and row["cmd_id"] != self.zero:
                self._settle(row["cmd_id"])

    # ---------- 回话 ----------
    def _on_open(self, oid: int, order: Any, state: Any) -> None:
        cid, perm = int(order.clientId or 0), int(order.permId or 0)
        if getattr(order, "whatIf", False):
            if cid != self.cid or int(oid) not in self.trials:  # 别的程序问的、断线前问的，都不是这次的回话
                return
            said, legs = {k: v for k, v in vars(state).items() if isinstance(v, str | int | float)}, self.ledger.open_legs(self.cid, int(oid))
            for leg in legs:
                if leg["kind"] == "whatif":
                    self._tell("whatif", said, leg["cmd_id"], self.cid, int(oid), perm)
                    self._mark(leg, L.ACKED)
            if not legs:
                self._tell("whatif_late", said, self.trials[int(oid)], self.cid, int(oid), perm)  # 先说不让做、后给数字：手动单照旧算被拒，只有 ask.py 要看这些数
            return
        self._saw(cid, int(oid))
        lmt, aux, qty = _terms(order)
        self._status_of(cid, int(oid), perm, str(state.status or ""), qty if state.status == "Filled" else 0.0, {"limit": lmt, "aux": aux, "qty": qty})
        if cid == self.cid:
            for leg in self.ledger.open_legs(cid, int(oid)):
                if leg["kind"] == "amend" and self._wanted(leg) == (lmt, aux, qty):
                    self._mark(leg, L.ACKED, perm_id=perm)

    def _on_status(self, cid: int, oid: int, perm: int, status: str, filled: float) -> None:
        self._saw(cid, oid)
        self._status_of(cid, oid, perm, status, filled, {})

    def _status_of(self, cid: int, oid: int, perm: int, status: str, filled: float, extra: dict[str, float]) -> None:
        news = (status, filled, *extra.values())
        fresh = self.last.get((cid, oid, perm, bool(extra))) != news
        self.last[cid, oid, perm, bool(extra)] = news
        if cid != self.cid:
            if fresh:
                self._tell("look", {}, "", cid, oid, perm)  # 别人的单变了，只提醒去拉一份
            return
        legs = self.ledger.open_legs(cid, oid)
        old = {"old": True} if status in _LIVE and any(self._old_news(leg, tuple(extra.values())) for leg in legs) else {}
        for leg in legs:
            self._apply(leg, status, perm, filled)
        if fresh:
            self._tell("status", {"status": status, "filled": filled, **extra, **old}, "", cid, oid, perm)

    def _old_news(self, leg: Any, terms: tuple) -> bool:
        """改单还在等回话，盈透说的却是改之前的样子，或者没带价格：不能当成改好了。真改好了会带着新价来。"""
        if leg["kind"] != "amend" or leg["state"] not in _WAITING_ANSWER:
            return False
        bodies = [(json.loads(x["body"]), x["idx"]) for x in self.ledger.before(self.cid, leg["order_id"], leg["n"])]
        return not terms or any(_terms(unpack(b["order"] if "order" in b else b["legs"][i]["order"])) == terms for b, i in bodies)

    def _apply(self, leg: Any, status: str, perm: int, filled: float) -> None:
        if status in _GONE:
            self._mark(leg, L.CANCELLED, "没放行，已清掉" if leg["order_id"] in self.cleaning else "", perm, filled)
        elif status == "Filled":
            self._mark(leg, L.FILLED, "", perm, filled)
        elif status in _LIVE and leg["kind"] == "place":
            self._mark(leg, L.ACKED, "", perm, filled)
        elif perm or filled:
            self.ledger.leg(leg["cmd_id"], leg["idx"], leg["state"], perm_id=perm, filled=filled)

    def _on_completed(self, order: Any, state: Any) -> None:
        perm = int(order.permId or 0)
        for leg in self.ledger.open_legs(self.cid, 0, perm, str(order.orderRef or "")):
            self._apply(leg, str(state.status or ""), perm, _count(order.filledQuantity))

    def _on_exec(self, e: Any) -> None:
        self._saw(int(e.clientId), int(e.orderId))
        if int(e.clientId) == self.cid:
            for leg in self.ledger.open_legs(self.cid, int(e.orderId)):
                if leg["kind"] == "place":
                    self._mark(leg, L.ACKED, "", int(e.permId or 0), float(e.cumQty))
        if e.execId not in self.execs:
            self.execs.add(e.execId)
            self._tell("look", {}, "", int(e.clientId), int(e.orderId), int(e.permId or 0))

    def _on_fee(self, _exec_id: str) -> None:
        self._tell("look", {})

    def _on_error(self, rid: int, code: int, text: str) -> None:
        rid, code = int(rid or 0), int(code or 0)
        if rid <= 0 or rid == EXEC_REQ:
            if code == 326:
                self._drop(f"编号 {self.cid} 还被另一个程序占着")
            elif code == 1100:  # 盈透那头断了：断线前后的数字不能拼在一起，正在问的都不算
                self.trials.clear()
            elif code in (502, 504):
                self.why = "没连上 IB Gateway"
            return
        legs = self.ledger.open_legs(self.cid, rid)
        if not legs:
            return
        self._tell("error", {"code": code, "text": text}, legs[0]["cmd_id"], self.cid, rid)
        if rid in self.cleaning and code in (135, 202, 10147):
            for leg in legs:
                self._mark(leg, L.CANCELLED, "没放行，已清掉")
            return
        if code == 202:  # 盈透说这张撤掉了，和这张有关的都到头了
            for leg in legs:
                self._mark(leg, L.CANCELLED, text)
            return
        leg = legs[0]  # 其余报错只说最近那次动作
        if leg["state"] not in (*_WAITING_ANSWER, L.UNSURE) and leg["kind"] != "place":
            return
        kind = classify_order_error(code, text, action="place" if leg["kind"] == "place" else leg["kind"])
        if kind in ("reject", ERR_KIND_CANCEL_FAIL):
            self._mark(leg, L.REJECTED, f"{code} {text}")
        elif kind == ERR_KIND_CANCEL_OK:
            self._mark(leg, L.CANCELLED, text)

    # ---------- 收尾 ----------
    def _mark(self, leg: Any, state: str, note: str = "", perm_id: int = 0, filled: float = 0.0) -> None:
        if self.ledger.leg(leg["cmd_id"], leg["idx"], state, note, perm_id, filled):
            self._tell("leg", {"idx": leg["idx"], "state": state, "note": note}, leg["cmd_id"], self.cid, leg["order_id"], perm_id)
            self._settle(leg["cmd_id"])

    def _settle(self, cmd_id: str) -> None:
        legs = self.ledger.legs(cmd_id)
        if any(x["state"] in _WAITING_ANSWER for x in legs):
            return
        self.waiting.pop(cmd_id, None)
        if self.ledger.finish(cmd_id):
            self._tell("done", {"legs": [x["state"] for x in legs]}, cmd_id)

    def _late(self) -> None:
        now = time.monotonic()
        for cmd_id, until in list(self.waiting.items()):
            if now >= until:
                self._give_up(cmd_id, "盈透一直没回话")
        if self.client is not None and not self.ready and now >= self.sync_by:
            self._drop("和 IB Gateway 对账没对完，重连")

    def _give_up(self, cmd_id: str, why: str) -> None:
        for x in self.ledger.legs(cmd_id):
            if x["state"] in _WAITING_ANSWER:
                self.ledger.leg(cmd_id, x["idx"], L.UNSURE, why)
        self._settle(cmd_id)

    def _saw(self, cid: int, oid: int) -> None:
        if 0 < oid and (cid != self.cid or oid >= self.next_id):
            self.seen = max(self.seen, oid) if oid < self._own_next() + MAX_JUMP else self.seen

    def _wanted(self, leg: Any) -> tuple:
        key = leg["cmd_id"], leg["order_id"]
        if key not in self.want:
            cmd = self.ledger.command(leg["cmd_id"])
            self.want[key] = _terms(unpack(json.loads(cmd["body"])["order"]))
        return self.want[key]

    def _tell(self, kind: str, body: dict[str, Any], cmd_id: str = "", cid: int = -1, oid: int = 0, perm: int = 0) -> None:
        self.ledger.tell(kind, body, cmd_id=cmd_id, client_id=cid, order_id=oid, perm_id=perm)
        self.bell.ring()

    def _status(self, force: bool = False) -> None:
        if not force and (self.ready, self.why) == self.said and time.monotonic() - self.told_at < 2:
            return
        self.told_at, self.said = time.monotonic(), (self.ready, self.why)
        version = self.client.serverVersion() if self.client is not None and self.ready else 0
        atomic_write_json(self.status_path, {
            "at": time.time(), "ready": self.ready, "why": self.why, "kind": self.rules.kind if self.ready else "",
            "client_id": self.cid, "port": self.port, "server_version": version or 0, "code": self.code, "stopped": self.why == "已退出",
        })  # fmt: skip


def _count(v: Any) -> float:
    return 0.0 if v in (None, UNSET_DECIMAL) else float(v)


def _terms(order: Any) -> tuple[float, float, float]:
    """价格、触发价、数量。没填的都当 0，两边好比。"""
    lmt, aux = (0.0 if v in (None, UNSET_DOUBLE) else round(float(v), 6) for v in (order.lmtPrice, order.auxPrice))
    return lmt, aux, float(order.totalQuantity)
