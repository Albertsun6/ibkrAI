"""合天和下单程序之间的事：看着它在跑，听它说单子怎么样了，听到变化就重新拉一份挂单和成交。

合天自己连盈透用的是只看不发的编号，盈透不会把手动单的变化推给它。变化由下单程序记成事件，
这里照着更新草稿；页面上的挂单只认合天自己拉回来的那份，两边不混。
"""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any

from ibkr_engine.db import transaction
from ibkr_engine.models import ObservedOrder
from ibkr_engine.orderd import ledger as L
from ibkr_engine.orderd.client import OrderClient, new_command_id
from ibkr_engine.orderd.codec import unpack
from ibkr_engine.orderd.keeper import Keeper
from ibkr_engine.orderd.place import PORTS
from ibkr_engine.trading import handover

log = logging.getLogger("ibkr_engine.order_desk")

PULL_GAP_SEC = 1.0  # 消息连着来时，隔这么久才再拉一次
PULL_WAIT_SEC = 5.0
QUIET_SEC = 20.0  # 刚启动、换版本时会断一会儿，超过这么久才提醒
FLATTEN_META = "order_desk.flatten"
ALARM_PREFIX = "order-desk:"


class DeskClient(OrderClient):
    """下单程序的接头。收尾那几步要看挂单时，用合天自己拉的。"""

    desk: OrderDesk

    def request_open_orders(self, force: bool = False) -> bool:
        self.desk.want.set()
        return True

    def orders_snapshot_seq(self) -> int:
        return int(self.desk.broker.orders_snapshot_seq())


def wanted(cfg: Any, broker: Any) -> bool:
    from ibkr_engine.trading.order_ack import is_real_ibapi_broker

    return bool(cfg.trading_enabled) and is_real_ibapi_broker(getattr(broker, "_inner", broker)) and cfg.ib_port in PORTS[cfg.account_mode]


class OrderDesk:
    def __init__(self, engine: Any) -> None:
        cfg = engine.cfg
        self.engine, self.store, self.broker, self.cid = engine, engine.store, engine.broker, int(cfg.ib_client_id)
        self.keeper = Keeper(cfg.data_dir, cfg.ib_port, self.cid, cfg.account_mode)
        place = self.keeper.place
        self.want, self.closing = threading.Event(), False
        self.pull_lock = threading.Lock()
        self.well_at = time.monotonic()
        self.seen_key = f"order_desk.seen.{place.port}.{self.cid}"
        with_ledger = L.Ledger(place.ledger)
        self.born = with_ledger.born()
        with_ledger.close()
        got = json.loads(self.store.get_meta(self.seen_key, "") or "{}")
        after = int(got.get("seq") or 0) if got.get("born") == self.born else 0  # 表是新建的，从头看
        self.client = DeskClient(place.ledger, place.status, self.cid, self._hear, after)
        self.client.desk = self
        threading.Thread(target=self._pull_loop, daemon=True, name="order-desk-pull").start()

    def close(self) -> None:
        """只收自己这头。下单程序接着跑。"""
        self.closing = True
        self.want.set()
        self.client.close()

    # ---------- 每次循环 ----------
    def tick(self) -> None:
        self.keeper.tick()
        if self.client.status()["ready"]:
            self.well_at = time.monotonic()

    def settle(self, *, startup: bool = False) -> None:
        handover.settle(self.store, self.client.ledger, startup=startup)

    # ---------- 听到的事 ----------
    def _hear(self, rows: list[Any]) -> None:
        """处理完和「看到第几条」一起存下，断在哪都不漏不重。"""
        with transaction(self.store.conn):
            for row in rows:
                if row["client_id"] == self.cid and row["order_id"] > 0:
                    self._one(row, json.loads(row["body"]))
            self.store.set_meta(self.seen_key, json.dumps({"born": self.born, "seq": int(rows[-1]["seq"])}))
        self.want.set()

    def _one(self, row: Any, body: dict[str, Any]) -> None:
        oid = int(row["order_id"])
        if row["kind"] == "status":
            self.engine.observe_order(self._order(row, body["status"], float(body.get("filled") or 0)))
        elif row["kind"] == "error":
            self.broker.note_order_message(oid, f"{body['code']} {body['text']}".strip())
        elif row["kind"] == "leg" and body["state"] == L.REJECTED:
            cmd = self.client.ledger.command(row["cmd_id"])
            if cmd is not None and cmd["kind"] == "place":
                self.engine.observe_order(self._order(row, "Inactive", 0.0, body.get("note") or ""))

    def _order(self, row: Any, status: str, filled: float, why: str = "") -> ObservedOrder:
        return ObservedOrder(
            ib_order_id=int(row["order_id"]), symbol="", side="", qty=0.0, filled=filled, remaining=0.0, limit_price=None,
            status=status, perm_id=int(row["perm_id"] or 0), client_id=self.cid, reject_reason=why,
        )  # fmt: skip

    # ---------- 拉挂单和成交 ----------
    def _pull_loop(self) -> None:
        while True:
            self.want.wait()
            if self.closing:
                return
            self.want.clear()  # 拉的时候又来消息，会再拉一次
            try:
                self.fresh()
            except Exception:
                log.exception("拉挂单和成交失败")
            time.sleep(PULL_GAP_SEC)

    def fresh(self, timeout: float = PULL_WAIT_SEC, *, positions: bool = False) -> bool:
        """现在就拉一份，等都给全。没给全返回 False，不能拿来平仓。平仓时连持仓一起要，放最后：成交到了，持仓可能还是旧的。"""
        b, end = self.broker, time.monotonic() + timeout
        with self.pull_lock:
            while b.orders_pulling():
                if time.monotonic() >= end:
                    return False
                time.sleep(0.01)
            if not b.is_connected():
                return False
            orders, execs, again = b.orders_snapshot_seq(), b.executions_seq(), 0.0
            while b.orders_snapshot_seq() <= orders or b.executions_seq() <= execs:
                now = time.monotonic()
                if now >= end:
                    return False
                if now >= again and not b.orders_pulling():  # 一秒里问得太多会被限速挡下，过一会儿补问
                    b.reconcile(force=True, bypass_dedup=True)
                    again = now + 0.6
                time.sleep(0.01)
            if positions and not b.request_positions():
                return False
            while positions and not b.positions_fresh():
                if time.monotonic() >= end:
                    return False
                time.sleep(0.01)
            return True

    # ---------- 说不清的单 ----------
    def unsure(self) -> list[dict[str, Any]]:
        out = []
        for x in self.client.ledger.unsure():
            if x["kind"] != "place":
                continue
            leg = json.loads(self.client.ledger.command(x["cmd_id"])["body"])["legs"][x["idx"]]
            c, o = unpack(leg["contract"]), unpack(leg["order"])
            out.append({
                "cmd_id": x["cmd_id"], "idx": x["idx"], "order_id": x["order_id"], "draft_id": x["order_ref"], "symbol": c.localSymbol or c.symbol, "side": o.action,
                "qty": float(o.totalQuantity), "price": o.auxPrice if o.orderType.startswith("STP") else o.lmtPrice, "note": x["note"],
            })  # fmt: skip
        return out

    def clear_unsure(self, cmd_id: str, idx: int, how: str, actor: str) -> dict[str, Any]:
        """本人点的。cancel 按账上的单号直接撤，不管挂单里看不看得到；done 是他在盈透核对过了。"""
        row = next((x for x in self.unsure() if (x["cmd_id"], x["idx"]) == (cmd_id, idx)), None)
        if row is None:
            return {"ok": True, "message": "这张已经清楚了"}
        if how == "done":
            self.client.ledger.handled(cmd_id, idx)
            self.settle()
            out = {"ok": True, "message": "已标成处理过"}
        else:
            if why := self.client.guard_error(self.engine.cfg.account_mode):
                return {"ok": False, "message": why}
            got = self.client.cancel(new_command_id(), row["draft_id"], [row["order_id"]])
            ack = {} if got.sure_unsent else self.client.wait_order_ack(row["order_id"]) or {}
            ok = bool(ack.get("ack_cancel_ok"))
            out = {"ok": ok, "message": "已撤" if ok else got.note or str(ack.get("ack_cancel_fail") or "") or "盈透没回话，请在盈透里核对"}
        self.store.audit(actor, "order_unsure", detail=f"{how}:#{row['order_id']}:{out['message']}")
        return out

    # ---------- 平仓做到一半 ----------
    def flatten_begin(self, symbol: str, con_id: int) -> None:
        """撤单之前先记下。撤完没平就断了，重开后还看得到。"""
        self.store.set_meta(FLATTEN_META, json.dumps({"symbol": symbol, "con_id": con_id, "at": time.time()}))

    def flatten_end(self) -> None:
        if self.store.get_meta(FLATTEN_META, ""):
            self.store.set_meta(FLATTEN_META, "")

    def _half_flat(self) -> str:
        got = json.loads(self.store.get_meta(FLATTEN_META, "") or "{}")
        if not got or time.time() - got["at"] < QUIET_SEC:  # 正在平的不算
            return ""
        if self.broker.is_connected() and self.broker.positions_ready() and not any(p.con_id == got["con_id"] and p.qty for p in self.broker.positions()):
            self.flatten_end()
            return ""
        return str(got["symbol"])

    # ---------- 提醒 ----------
    def alarms(self) -> list[dict[str, Any]]:
        out = []
        got = self.client.status()
        if not got["ready"] and time.monotonic() - self.well_at > QUIET_SEC and self.broker.is_connected():
            out.append(("down", f"现在不能下单、改单、撤单：{got['why']}"))
        if unsure := self.unsure():
            out.append(("unsure", f"{len(unsure)} 张单发没发出去说不清，请在盈透里核对：{'、'.join(x['symbol'] + ' #' + str(x['order_id']) for x in unsure[:5])}"))
        if symbol := self._half_flat():
            out.append(("flatten", f"{symbol} 平仓停在一半：挂单撤了，仓还没平"))
        return [{"key": ALARM_PREFIX + key, "message": text, "code": 0, "kind": "severe"} for key, text in out]
