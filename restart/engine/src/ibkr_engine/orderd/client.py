"""合天这边的接头：把确认过的整组单交给下单程序，等它回话。合天自己不发单。

等回执、等试算的规则沿用合天原有那套（ib/ibapi_whatif_contracts.py），这里只把下单程序写下的事件喂给它。
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from ibkr_engine.ib.ibapi_whatif_contracts import IbapiWhatIfContractsMixin
from ibkr_engine.orderd import ledger as L
from ibkr_engine.orderd.bell import Bell
from ibkr_engine.orderd.codec import pack

log = logging.getLogger("ibkr_engine.orderd.client")

TTL_SEC = 10.0
ZERO_SEC = 8.0  # 0 号要现连现断，多等一会儿
FRESH_SEC = 6.0  # 状态文件每 2 秒写一次，超过这么久没动就当它没在跑


@dataclass
class Handed:
    """交出去以后的结果。sure_unsent 为真才能放开草稿重来，其余一律按可能发了处理。"""

    cmd_id: str
    sure_unsent: bool
    order_ids: list[int] = field(default_factory=list)
    states: list[str] = field(default_factory=list)
    note: str = ""


def new_command_id() -> str:
    return uuid.uuid4().hex


def read_status(path: Path) -> dict[str, Any]:
    try:
        got = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        got = {}
    if got.get("stopped", not got) or not -5 < time.time() - float(got.get("at") or 0) < FRESH_SEC:
        return {"running": False, "ready": False, "why": "下单程序没在运行", "kind": "", "server_version": 0, "code": ""}
    return {**got, "running": True}


class _Acks(IbapiWhatIfContractsMixin):
    def __init__(self, client_id: int) -> None:
        self._lock = threading.RLock()
        self.cfg = SimpleNamespace(ib_client_id=client_id)
        self._whatif_events: dict[int, threading.Event] = {}
        self._whatif_done: dict[int, dict[str, Any]] = {}
        self._whatif_warnings: dict[int, list[str]] = {}
        self._order_messages: dict[int, list[str]] = {}
        self._last_whatif_states: dict[int, dict[str, Any]] = {}


class OrderClient:
    hands_to_orderd = True  # submit.py 只认这个，合天自己的连接交不出去

    def __init__(self, ledger_path: Path, status_path: Path, client_id: int, on_events: Callable[[list[Any]], None] = lambda rows: None, after: int = 0) -> None:
        """on_events 收到一批事件，由它处理并记下看到第几条；抛错就下次从原处重来。after 是上次看到的。"""
        self.path, self.status_path, self.client_id, self.on_events, self.seen = Path(ledger_path), Path(status_path), client_id, on_events, after
        self.ledger = L.Ledger(self.path)      # 每个线程各用一条连接
        self.bell = Bell(self.path, "engine", "orderd")
        self.acks = _Acks(client_id)
        self.cond = threading.Condition()
        self.fed = after                       # 已经喂给等回执那套的
        self.closing = False
        self.pump = threading.Thread(target=self._pump, daemon=True, name="orderd-events")
        self.pump.start()

    def close(self) -> None:
        self.closing = True
        self.bell.close()
        self.pump.join(3)
        self.ledger.close()

    # ---------- 它在不在 ----------
    def status(self) -> dict[str, Any]:
        return read_status(self.status_path)

    def guard_error(self, kind: str) -> str:
        """下单前核对：在跑、连着，而且登录的就是当前账本这种账户。"""
        got = self.status()
        if not got["ready"]:
            return f"{got['why'] or '下单程序还没准备好'}，没发出去"
        return "" if got["kind"] == kind else "下单程序登录的不是当前账本的账户，没发出去"

    def cancelled(self, order_id: int) -> bool:
        """盈透已经报了「已撤」。被同组另一张连带撤掉的也算。"""
        return self.ledger.last_status(self.client_id, int(order_id)) in ("Cancelled", "ApiCancelled")

    def lost(self, order_id: int) -> bool:
        """最近一次动这张单，账上记的是说不清。"""
        return any(x["state"] == L.UNSURE for x in self.ledger.legs(self.ledger.latest(self.client_id, int(order_id))[0]) if x["order_id"] == int(order_id))

    # ---------- 交出去 ----------
    def place(self, cmd_id: str, draft_id: str, legs: list[tuple[Any, Any, int | None]], *, whatif: bool = False) -> Handed:
        """legs：合约、订单、它的主单是第几张。单号由下单程序领。"""
        body = {"legs": [{"contract": pack(c), "order": pack(o), "parent": parent} for c, o, parent in legs]}
        return self._hand(cmd_id, draft_id, "whatif", body) if whatif else self._heard(self._hand(cmd_id, draft_id, "place", body), "place")

    def amend(self, cmd_id: str, draft_id: str, order_id: int, contract: Any, order: Any) -> Handed:
        return self._heard(self._hand(cmd_id, draft_id, "amend", {"order_id": int(order_id), "contract": pack(contract), "order": pack(order)}), "amend")

    def cancel(self, cmd_id: str, draft_id: str, order_ids: list[int]) -> Handed:
        return self._heard(self._hand(cmd_id, draft_id, "cancel", {"order_ids": [int(x) for x in order_ids]}), "cancel")

    def wipe(self, cmd_id: str) -> Handed:
        """一键全撤。"""
        return self._hand(cmd_id, "global", "wipe", {})

    def zero_cancel(self, cmd_id: str, draft_id: str, con_id: int, perm_ids: list[int]) -> Handed:
        """撤盈透软件里手动挂的单。states 逐张对应，note 不空就是没全撤成。"""
        return self._hand(cmd_id, draft_id, "zero_cancel", {"con_id": int(con_id), "perm_ids": [int(p) for p in perm_ids]}, ZERO_SEC)

    def zero_amend(self, cmd_id: str, draft_id: str, con_id: int, perm_id: int, *, limit: float | None, stop: float | None, qty: int | None, expected: dict[str, Any]) -> Handed:
        body = {"con_id": int(con_id), "perm_id": int(perm_id), "limit": limit, "stop": stop, "qty": qty, "expected": expected}
        return self._hand(cmd_id, draft_id, "zero_amend", body, ZERO_SEC)

    def _heard(self, got: Handed, action: str) -> Handed:
        for oid, state in zip(got.order_ids, got.states, strict=True):
            if state != L.NOT_SENT:
                self.expect_order_ack(oid, action)
        return got

    def _hand(self, cmd_id: str, draft_id: str, kind: str, body: dict[str, Any], extra: float = 2.0) -> Handed:
        try:
            self.ledger.put(cmd_id, draft_id, kind, body, TTL_SEC)
            return self._wait(cmd_id, extra)
        except sqlite3.Error as exc:
            log.exception("指令表读写失败")
            try:
                if self.ledger.command(cmd_id) is None:
                    return Handed(cmd_id, True, note=f"指令表写不进去，没发出去：{exc}")
            except sqlite3.Error:
                pass
            return Handed(cmd_id, False, note=f"指令表读写失败，发没发出去说不清：{exc}")

    def _wait(self, cmd_id: str, extra: float) -> Handed:
        self.bell.ring()
        end = time.monotonic() + TTL_SEC + extra
        while time.monotonic() < end:
            if (got := self.look(cmd_id)) is not None:
                return got
            with self.cond:
                self.cond.wait(0.2)
        if self.ledger.void(cmd_id, "下单程序没接"):
            return Handed(cmd_id, True, note="下单程序没有接，没发出去")
        return self.look(cmd_id) or self._read(cmd_id, "下单程序没回话，发没发出去说不清")

    def look(self, cmd_id: str) -> Handed | None:
        """办到能下结论了没有：整组发完，或者已经收尾。"""
        cmd = self.ledger.command(cmd_id)
        if cmd is None or cmd["state"] == L.WAITING:
            return None
        if cmd["state"] != L.TAKEN or self.ledger.told(cmd_id, "sent"):
            return self._read(cmd_id, cmd["note"])
        return None

    def _read(self, cmd_id: str, note: str) -> Handed:
        legs = self.ledger.legs(cmd_id)
        note = note or next((x["note"] for x in legs if x["note"]), "")
        cmd = self.ledger.command(cmd_id)
        if cmd is not None and cmd["state"] == L.EXPIRED:
            note = "等太久，没发出去，请再点一次"
        # 一组里别的张还在处理时，指令还算「领走了」，只要每张都写明没发也算
        unsent = self.ledger.surely_not_sent(cmd_id) or bool(legs) and all(x["state"] == L.NOT_SENT for x in legs)
        return Handed(cmd_id, unsent, [x["order_id"] for x in legs], [x["state"] for x in legs], note)

    # ---------- 等回话 ----------
    def expect_order_ack(self, order_id: int, action: str = "place") -> None:
        """交出去之后再叫也行：已经到了的回话会补喂一遍。"""
        with self.cond:
            self.acks.expect_order_ack(order_id, action)
            self._replay(order_id, {"place": "place", "amend": "amend", "cancel": "cancel"}[action])

    def wait_order_ack(self, order_id: int, timeout: float = 3.0, grace_sec: float = 0.35) -> dict[str, Any] | None:
        return self.acks.wait_order_ack(order_id, timeout, grace_sec)

    def clear_order_ack(self, order_id: int) -> None:
        self.acks.clear_order_ack(order_id)

    def wait_what_if(self, order_id: int, timeout: float = 8.0) -> dict[str, Any] | None:
        with self.cond:
            self.acks.expect_what_if(order_id)
            self._replay(order_id, "whatif")
        return self.acks.wait_what_if(order_id, timeout)

    def what_if_states(self, order_id: int) -> dict[str, Any]:
        return self.acks.what_if_states(order_id)

    def _replay(self, order_id: int, kind: str) -> None:
        for row in self.ledger.events_of(self.client_id, int(order_id), kind):
            if row["seq"] <= self.fed:
                self._feed(row)

    # ---------- 听事件 ----------
    def _pump(self) -> None:
        led = L.Ledger(self.path)
        try:
            while not self.closing:
                try:
                    self.bell.wait(1.0)
                except OSError:
                    break
                try:
                    self._drain(led)
                except Exception:
                    log.exception("处理下单程序的消息失败，下次从原处再来")
        finally:
            led.close()

    def _drain(self, led: L.Ledger) -> None:
        while rows := led.events_after(self.fed):
            with self.cond:
                for row in rows:
                    self._feed(row)
                self.fed = rows[-1]["seq"]
                self.cond.notify_all()
        while rows := led.events_after(self.seen):
            self.on_events(rows)
            self.seen = rows[-1]["seq"]

    def _feed(self, row: Any) -> None:
        oid, body = int(row["order_id"]), json.loads(row["body"])
        if oid <= 0 or row["client_id"] != self.client_id:
            return
        cmd_id, since = self.ledger.latest(self.client_id, oid)
        if row["seq"] <= since:
            return  # 最近这次动作之前的事，听得慢才现在到
        if row["kind"] == "status" and body.get("old"):
            return  # 改之前的样子，不算这次改好了
        if row["kind"] == "status":
            self.acks._note_order_ack_status(oid, client_id=self.client_id, status=body["status"], limit_price=body.get("limit"), aux_price=body.get("aux"), qty=body.get("qty"))
        elif row["kind"] == "leg" and body["state"] == L.ACKED and row["cmd_id"] == cmd_id:  # 改成一模一样的价，盈透不会再报一次状态
            self.acks._note_order_ack_status(oid, client_id=self.client_id, status="Submitted")
        elif row["kind"] == "error":
            if not self.acks._handle_whatif_error(oid, body["code"], body["text"]):
                self.acks._note_order_ack_error(oid, body["code"], body["text"])
        elif row["kind"] == "whatif":
            self.acks._store_what_if(oid, SimpleNamespace(**body))
