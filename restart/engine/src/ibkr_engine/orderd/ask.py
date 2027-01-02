"""开始自动交易前，请手动下单程序代问盈透：整条计划的保证金够不够。只问不发单，合天和自动交易程序共用。

买、卖各问一次，两边都要够。只比两个数：开始后要的初始保证金、能用的净值。盈透先给数字、紧接着才说不让做，
所以不看它后一句话；两个数缺一个、不像正常数字，都算没问到，不拿别的数凑。
每次问用一个新指令号，只认这个指令号下面的回话，晚到的、上一次的都不算。
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from ibapi.contract import Contract
from ibapi.order import Order

from ibkr_engine.orderd import ledger as L
from ibkr_engine.orderd.codec import pack
from ibkr_engine.orderd.place import Place
from ibkr_engine.trading.order_ack import classify_order_error

WAIT = 10.0     # 一次最多等多久
WHY_WAIT = 0.5  # 数字到了，再等一下盈透后一句话，好写提醒
LATE_WAIT = 3.0 # 先说了不让做、或数字没给全，再等这么久看补不补齐
ASKED = "没问到盈透"


@dataclass(frozen=True)
class Answer:
    state: str                                   # ok 够 / short 不够 / unknown 没问到
    text: str = ""                               # 不够、没问到时给人看的话
    refused: tuple[tuple[str, str], ...] = ()    # 盈透不让做的那一边和原话：("卖", "201 …")
    order_id: int = 0                            # 用掉的最大单号，自动交易的新单号要比它大


@dataclass
class _Side:
    name: str
    cmd_id: str
    order_id: int = 0
    need: Decimal | None = None
    have: Decimal | None = None
    unit: str = ""
    why: str = ""
    numbers_at: float = 0.0  # 两个数给全的时候
    part_at: float = 0.0     # 有话回来、但数还没给全的时候
    over: bool = False
    before: Decimal | None = None
    change: Decimal | None = None
    have_before: Decimal | None = None

    @property
    def known(self) -> bool:
        return self.need is not None and self.have is not None


def account_tag(accounts: Iterable[str]) -> str:
    """两边登录的是不是同一个账户，只比这个，不把账号写进指令表。"""
    names = sorted(a.strip().upper() for a in accounts if a.strip())
    return hashlib.sha256(",".join(names).encode()).hexdigest()[:16] if names else ""


def stock(symbol: str, con_id: int) -> Contract:
    c = Contract()
    c.symbol, c.conId, c.secType, c.exchange, c.currency = symbol.replace(".", " "), int(con_id), "STK", "SMART", "USD"
    return c


def future(symbol: str, month: str) -> Contract:
    c = Contract()
    c.symbol, c.secType, c.exchange, c.currency, c.lastTradeDateOrContractMonth = symbol, "FUT", "CME", "USD", month
    return c


def _order(action: str, shares: int, price: float) -> Order:
    o = Order()
    o.action, o.orderType, o.totalQuantity, o.lmtPrice, o.tif = action, "LMT", Decimal(int(shares)), price, "DAY"
    o.outsideRth = o.whatIf = True
    return o


def _money(raw: Any) -> Decimal | None:
    """盈透给的数。没填的是空的或一个极大的数，都不算。"""
    try:
        n = Decimal(str(raw).replace(",", "").strip())
    except InvalidOperation:
        return None
    return n if n.is_finite() and abs(n) < Decimal("1e15") else None


def short_text(need: Decimal, have: Decimal, unit: str = "USD") -> str:
    gap, name = need - have, "美元" if unit in ("", "USD") else unit
    show = (lambda x: f"{x:,.2f}") if gap < 1 else (lambda x: f"{x:,.0f}")
    return f"保证金不够，差 {show(gap)} {name}（要 {show(need)}，有 {show(have)}）"


def ask(place: Place, contract: Contract, shares: int, low: float, high: float, *, tick: float = 0.01, accounts: list[str], held: int = 0, wait: float = WAIT) -> Answer:
    """整条计划的股数，买按最低价、卖按最高价各问一次。出什么岔子都算没问到。

    held 是这条手里已有的（空头是负数），盈透的数里已经算了它，所以只问离「最多做到多少」还差的。
    """
    from ibkr_engine.orderd.client import read_status

    status = read_status(place.status)
    if not status["ready"] or status["kind"] != place.kind:
        return Answer("unknown", f"{ASKED}：{status['why'] or '下单程序登录的不是这种账户'}")
    try:
        led = L.Ledger(place.ledger)
    except sqlite3.Error as exc:
        return Answer("unknown", f"{ASKED}：{exc}")
    try:
        return _ask(led, contract, shares, held, low, high, tick, account_tag(accounts), wait)
    except sqlite3.Error as exc:
        return Answer("unknown", f"{ASKED}：{exc}")
    finally:
        led.close()


def _ask(led: L.Ledger, contract: Contract, shares: int, held: int, low: float, high: float, tick: float, who: str, wait: float) -> Answer:
    since = led.db.execute("SELECT coalesce(max(seq), 0) FROM events").fetchone()[0]
    sides = []
    for name, action, price, qty in (("买", "BUY", low, shares - held), ("卖", "SELL", high, shares + held)):
        if qty <= 0:  # 这一边已经做满了，不会再要更多
            continue
        side = _Side(name, uuid.uuid4().hex)
        order = _order(action, qty, round(round(price / tick) * tick, 4))
        led.put(side.cmd_id, "margin", "whatif", {"legs": [{"contract": pack(contract), "order": pack(order), "parent": None}], "who": who}, wait)
        sides.append(side)
    end, note = time.monotonic() + wait, ""
    while not all(s.over for s in sides) and time.monotonic() < end:
        time.sleep(0.05)
        for s in sides:
            if not s.over:
                note = _look(led, s, since) or note
    return _judge(sides, note)


def _look(led: L.Ledger, s: _Side, since: int) -> str:
    """看这一边有没有回话。返回没问成的原因。"""
    now, cmd = time.monotonic(), led.command(s.cmd_id)  # 先看指令再看回话：指令说办完了，回话一定已经写下
    for e in led.db.execute("SELECT * FROM events WHERE cmd_id=? AND seq>? ORDER BY seq", (s.cmd_id, since)):
        body = json.loads(e["body"])
        s.order_id = max(s.order_id, int(e["order_id"]))
        if e["kind"] in ("whatif", "whatif_late") and not s.numbers_at:
            before = _money(body.get("initMarginBefore"))
            change = _money(body.get("initMarginChange"))
            have_before = _money(body.get("equityWithLoanBefore"))
            need, have = _money(body.get("initMarginAfter")), _money(body.get("equityWithLoanAfter"))
            if change is None and need is not None and before is not None:
                change = need - before
            if before is not None:
                s.before = before
            if change is not None:
                s.change = change
            if have_before is not None:
                s.have_before = have_before
            if need is None or need <= 0 or have is None:
                s.part_at = s.part_at or now
            else:
                s.need, s.have, s.unit, s.numbers_at = need, have, str(body.get("marginCurrency") or ""), now
        elif e["kind"] == "error" and not s.why and classify_order_error(int(body["code"]), str(body["text"]), action="whatif") == "reject":
            s.why, s.part_at = f"{body['code']} {body['text']}".strip(), s.part_at or now
    if s.numbers_at and (s.why or now - s.numbers_at >= WHY_WAIT) or s.part_at and not s.numbers_at and now - s.part_at >= LATE_WAIT:
        s.over = True
    elif not s.numbers_at and not s.part_at and cmd is not None and cmd["state"] not in (L.WAITING, L.TAKEN):
        s.over = True
        return str(cmd["note"] or next((x["note"] for x in led.legs(s.cmd_id) if x["note"]), "")) or "没发出去"
    return ""


def _judge(sides: list[_Side], note: str) -> Answer:
    last = max(s.order_id for s in sides)
    lacks = [s for s in sides if s.need is not None and s.have is not None and s.need > s.have]
    if lacks:
        s = max(lacks, key=lambda x: x.need - x.have)  # type: ignore[operator]
        return Answer("short", short_text(s.need, s.have, s.unit), (), last)  # type: ignore[arg-type]
    refused = tuple((s.name, s.why) for s in sides if s.why)
    if all(s.known for s in sides):
        return Answer("ok", "", refused, last)
    return Answer("unknown", ASKED + (f"：{note}" if note else ""), refused, last)


def probe_most(
    place: Place,
    contract: Contract,
    low: float,
    high: float,
    *,
    probe_qty: int = 100,
    buy_qty: int | None = None,
    sell_qty: int | None = None,
    tick: float = 0.01,
    accounts: list[str],
    wait: float = WAIT,
) -> dict[str, Any]:
    """用适中股数对买、卖两端各做一次 whatIf 试算，按剩余可用初始保证金除以单股新增保证金反推最大股数。"""
    from ibkr_engine.orderd.client import read_status

    unavailable: dict[str, Any] = {
        "ok": True,
        "source": "unavailable",
        "buy": None,
        "sell": None,
        "buy_source": "unavailable",
        "sell_source": "unavailable",
        "buy_margin_pct": None,
        "sell_margin_pct": None,
        "buy_delta_kind": "unknown",
        "sell_delta_kind": "unknown",
        "avail": None,
        "short_by": 0.0,
        "refused": (),
        "order_id": 0,
    }
    status = read_status(place.status)
    if not status["ready"] or status["kind"] != place.kind:
        return unavailable
    try:
        led = L.Ledger(place.ledger)
    except sqlite3.Error:
        return unavailable
    try:
        qty = max(1, int(probe_qty))
        b_qty = int(buy_qty) if buy_qty is not None else qty
        s_qty = int(sell_qty) if sell_qty is not None else qty
        since = led.db.execute("SELECT coalesce(max(seq), 0) FROM events").fetchone()[0]
        sides: list[tuple[_Side, float, int]] = []
        who = account_tag(accounts)
        for name, action, price, side_qty in (("买", "BUY", low, b_qty), ("卖", "SELL", high, s_qty)):
            if side_qty <= 0:
                continue
            side = _Side(name, uuid.uuid4().hex)
            order = _order(action, side_qty, round(round(price / tick) * tick, 4))
            led.put(side.cmd_id, "margin", "whatif", {"legs": [{"contract": pack(contract), "order": pack(order), "parent": None}], "who": who}, wait)
            sides.append((side, price, side_qty))
        end = time.monotonic() + wait
        while not all(s.over for s, _, _ in sides) and time.monotonic() < end:
            time.sleep(0.05)
            for s, _, _ in sides:
                if not s.over:
                    _look(led, s, since)
    except sqlite3.Error:
        return unavailable
    finally:
        led.close()

    out: dict[str, Any] = {
        "ok": True,
        "source": "unavailable",
        "buy": None,
        "sell": None,
        "buy_source": "unavailable",
        "sell_source": "unavailable",
        "buy_margin_pct": None,
        "sell_margin_pct": None,
        "buy_delta_kind": "unknown",
        "sell_delta_kind": "unknown",
        "avail": None,
        "short_by": 0.0,
        "refused": tuple((s.name, s.why) for s, _, _ in sides if s.why),
        "order_id": max((s.order_id for s, _, _ in sides), default=0),
    }
    for s, ref_px, side_qty in sides:
        key = "buy" if s.name == "买" else "sell"
        have = s.have_before if s.have_before is not None else s.have
        before = s.before
        change = s.change
        if change is not None:
            out[f"{key}_delta_kind"] = "open" if change > 0 else "reduce"
        if have is None or before is None:
            continue
        avail = have - before
        out["avail"] = round(float(avail), 2)
        if avail < 0:
            out["short_by"] = max(out["short_by"], round(float(-avail), 2))
        if avail <= 0:
            out[key] = 0
            out[f"{key}_source"] = "ibkr"
            if change is not None and change > 0 and ref_px > 0:
                out[f"{key}_margin_pct"] = max(1, int(round(float((change / Decimal(side_qty)) / Decimal(str(ref_px)) * 100))))
        elif change is not None and change > 0:
            per_share = change / Decimal(side_qty)
            out[key] = max(0, int(avail // per_share))
            out[f"{key}_source"] = "ibkr"
            if ref_px > 0:
                out[f"{key}_margin_pct"] = max(1, int(round(float(per_share / Decimal(str(ref_px)) * 100))))
    if out["buy_source"] == "ibkr" or out["sell_source"] == "ibkr":
        out["source"] = "ibkr"
    return out
