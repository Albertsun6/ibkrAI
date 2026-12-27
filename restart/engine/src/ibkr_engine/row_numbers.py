"""列表编号：单据缩写加序号（CL12、OD3），全局一套，存在 row_numbers 表里。

发出去就固定：排序、筛选、改归属都不换号，删了不补号。同一条记录可以有几个键（换归属后、券商补账后键会变），
都指向同一个号。自动交易的 AT 号在它自己的表里。
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from ibkr_engine.db import transaction

CLOSED, FILL, ORDER, POSITION, DAY, SYMBOL, ENTRY = "CL", "EX", "OD", "PS", "DY", "SY", "JE"
# 只有页面自己知道有哪些行的列表：关注、筛选器、新闻、日报
PAGE_KINDS = frozenset({"WL", "SC", "NW"})

Item = tuple[str, list[str]]  # 这一行现在的键，和它以前可能用过的键


class RowNumbers:
    def __init__(self, conn: Any) -> None:
        self.conn = conn
        self.maps: dict[str, dict[str, tuple[int, int]]] = {}
        self.fills_stamp: Any = None

    def known(self, kind: str) -> dict[str, tuple[int, int]]:
        if kind not in self.maps:
            rows = self.conn.execute("SELECT key, num, sub FROM row_numbers WHERE kind = ?", (kind,)).fetchall()
            self.maps[kind] = {r[0]: (int(r[1]), int(r[2])) for r in rows}
        return self.maps[kind]

    def label(self, kind: str, key: str) -> str:
        num, sub = self.known(kind).get(key, (0, 0))
        return (f"{kind}{num}-{sub}" if sub else f"{kind}{num}") if num else ""

    def assign(self, kind: str, items: Iterable[Item]) -> None:
        """给一批行发号，旧的在前。一次里两行不会拿到同一个号：一行拆成两行时，后一行拿新号。"""
        rows = list(dict(items).items())
        try:
            with transaction(self.conn):
                self.maps.pop(kind, None)  # 拿到写锁后重读，别的进程可能刚发过号
                known = self.known(kind)
                taken: set[int] = set()
                nums: dict[str, int] = {}
                for key, _ in rows:
                    num = known.get(key, (0, 0))[0]
                    if num and num not in taken:
                        nums[key] = num
                        taken.add(num)
                last = max((v[0] for v in known.values()), default=0)
                for key, olds in rows:
                    if key not in nums:
                        num = next((known[k][0] for k in olds if k in known and known[k][0] not in taken), 0)
                        if not num:
                            last = num = last + 1
                        nums[key] = num
                        taken.add(num)
                    if known.get(key, (0, 0))[0] != nums[key]:
                        self._put(kind, key, nums[key])
                    for old in olds:
                        if old not in known:
                            self._put(kind, old, nums[key])
        except Exception:
            self.maps.pop(kind, None)
            raise

    def _put(self, kind: str, key: str, num: int, sub: int = 0) -> None:
        self.conn.execute(
            "INSERT INTO row_numbers(kind, key, num, sub) VALUES (?, ?, ?, ?)"
            " ON CONFLICT(kind, key) DO UPDATE SET num = excluded.num, sub = excluded.sub",
            (kind, key, num, sub),
        )
        self.known(kind)[key] = (num, sub)


def numbers(store: Any) -> RowNumbers:
    book = getattr(store, "_row_numbers", None)
    if book is None or book.conn is not store.conn:
        book = store._row_numbers = RowNumbers(store.conn)
    return book


def number_page_rows(store: Any, kind: str, keys: list[str]) -> dict[str, str]:
    book = numbers(store)
    if any(k not in book.known(kind) for k in keys):
        book.assign(kind, [(k, []) for k in keys])
    return {k: book.label(kind, k) for k in keys}


# ---- 挂单 ----


def _order_keys(row: Any) -> tuple[str, str]:
    perm, client, oid = int(row["perm_id"] or 0), int(row["client_id"] or 0), int(row["ib_order_id"] or 0)
    return f"p:{perm}" if perm > 0 else "", f"c:{client}:{oid}" if oid > 0 else ""


def _number_order(book: RowNumbers, row: Any) -> None:
    perm, local = _order_keys(row)
    known = book.known(ORDER)
    if (perm or local) in known or not (perm or local):
        return
    if perm and local in known:  # 刚下的单先只有本地单号，盈透给了永久号以后还是同一张
        num = known[local][0]
        if not any(k.startswith("p:") and v[0] == num for k, v in known.items()):
            with transaction(book.conn):
                book._put(ORDER, perm, num)
            return
    book.assign(ORDER, [(perm or local, [])])
    if perm and local:  # 本地单号会重复用，跟着最新的那张走
        with transaction(book.conn):
            book._put(ORDER, local, book.known(ORDER)[perm][0])


def number_orders(store: Any, rows: list[dict[str, Any]], *, oldest_last: bool = False) -> None:
    book = numbers(store)
    if not book.known(ORDER):
        past = store.conn.execute(
            "SELECT perm_id, client_id, ib_order_id FROM order_change_log GROUP BY perm_id, client_id, ib_order_id ORDER BY MIN(id)"
        ).fetchall()
        for old in past:
            _number_order(book, old)
    for row in reversed(rows) if oldest_last else rows:
        _number_order(book, row)
    for row in rows:
        perm, local = _order_keys(row)
        row["no"] = book.label(ORDER, perm or local)


# ---- 成交、已平仓、持仓、按日、个股 ----


def _number_all_fills(store: Any, book: RowNumbers) -> None:
    """按挂单给全部成交发号，一张单当天的几笔成交是同一个号的 -1、-2。"""
    from ibkr_engine.pnl_reports import _normalize_all_fills

    groups: dict[str, list[dict[str, Any]]] = {}
    for f in sorted(_normalize_all_fills(list(store.list_observed_executions())), key=lambda x: (x["utc_ts"], x["exec_id"])):
        groups.setdefault(f"{f['trade_date']}|{f['order_key']}", []).append(f)
    book.assign(FILL, [(key, [f"e:{f['exec_id']}" for f in fills]) for key, fills in groups.items()])
    known = book.known(FILL)
    used: dict[int, int] = {}
    for num, sub in known.values():
        used[num] = max(used.get(num, 0), sub)
    with transaction(book.conn):
        for fills in groups.values():
            for f in fills:
                num, sub = known[f"e:{f['exec_id']}"]
                if not sub:
                    used[num] = used.get(num, 0) + 1
                    book._put(FILL, f"e:{f['exec_id']}", num, used[num])


def number_executions(store: Any, rows: list[dict[str, Any]]) -> None:
    """逐笔成交。刚收到、还没入库的先空着，入库后补上。"""
    book = numbers(store)
    if any(f"e:{r['exec_id']}" not in book.known(FILL) for r in rows):
        stamp = store.executions_stamp()
        if stamp != book.fills_stamp:
            _number_all_fills(store, book)
            book.fills_stamp = stamp
    for r in rows:
        r["no"] = book.label(FILL, f"e:{r['exec_id']}")


def _position_key(row: dict[str, Any]) -> str:
    from ibkr_engine.lot_pairing import contract_key_for_fill

    return contract_key_for_fill({**row, "contract_desc": row.get("contract_desc") or row.get("local_symbol") or ""})


def number_positions(store: Any, rows: list[dict[str, Any]]) -> None:
    book = numbers(store)
    keys = [_position_key(r) for r in rows]
    if any(k not in book.known(POSITION) for k in keys):
        book.assign(POSITION, [(k, []) for k in keys])
    for key, r in zip(keys, rows, strict=True):
        r["no"] = book.label(POSITION, key)


def _closed_item(rt: dict[str, Any]) -> Item:
    from ibkr_engine.owner_change import round_trip_row_key

    return rt["round_trip_id"], [round_trip_row_key(rt), *(f"e:{e}" for e in rt.get("close_exec_ids") or ())]


def _report_rows(rep: dict[str, Any]) -> list[tuple[str, dict[str, Any], str]]:
    return [
        *((CLOSED, r, r["round_trip_id"]) for r in rep["round_trips"]),
        *((FILL, r, r["order_key"]) for r in rep["fills"]),
        *((POSITION, r, r["lot_key"]) for r in rep["open_lots"]),
        *((DAY, r, r["trade_date"]) for r in rep["by_day"]),
        *((SYMBOL, r, r["symbol"]) for r in rep["by_symbol"]),
    ]


def _number_everything(store: Any, full: dict[str, Any]) -> None:
    """full 是不带任何筛选的整份报告，按时间从最早一条发号。"""
    book = numbers(store)
    _number_all_fills(store, book)
    fills = sorted(full["fills"], key=lambda f: (f["trade_date"], f["sort_ts"], f["symbol"]))
    trips = sorted(full["round_trips"], key=lambda r: (r["trade_date"], r["sort_ts"], r["symbol"]))
    lots = sorted(full["open_lots"], key=lambda r: (r["trade_date"] or "9999", r["symbol"]))
    book.assign(CLOSED, [_closed_item(r) for r in trips])
    book.assign(
        FILL,
        [(f["order_key"], [f"{f['trade_date']}|{f['raw_order_key']}", *(f"e:{e}" for e in f["exec_ids"])]) for f in fills],
    )
    book.assign(POSITION, [(r["lot_key"], [r["contract_key"]]) for r in lots])
    book.assign(DAY, [(d, []) for d in sorted(r["trade_date"] for r in full["by_day"])])
    book.assign(SYMBOL, [(s, []) for s in dict.fromkeys([f["symbol"] for f in fills] + sorted(r["symbol"] for r in full["by_symbol"]))])


def number_report(store: Any, rep: dict[str, Any], full: Callable[[], dict[str, Any]]) -> None:
    """报告各列表的行填上编号。有没见过的行时，才算一遍整份报告来发号。"""
    book = numbers(store)
    rows = _report_rows(rep)
    if any(key not in book.known(kind) for kind, _, key in rows):
        _number_everything(store, full())
    for kind, row, key in rows:
        row["no"] = book.label(kind, key)


def _journal_key(row: dict[str, Any]) -> tuple[str, str]:
    """已实现、未实现就是报告里的那一行，用同一个号；其余是记账自己的。"""
    head, _, rest = row["row_id"].partition(":")
    return {"rt": (CLOSED, rest), "lot": (POSITION, rest)}.get(head, (ENTRY, row["row_id"]))


def _journal_item(row: dict[str, Any]) -> Item:
    row_id = row["row_id"]
    return row_id, [row_id.rsplit(":", 1)[0]] if row_id.startswith(("div:", "bf:")) else []


def number_journal(
    store: Any, rows: list[dict[str, Any]], full: Callable[[], dict[str, Any]], full_journal: Callable[[], list[dict[str, Any]]]
) -> None:
    book = numbers(store)
    missing = {kind for kind, key in map(_journal_key, rows) if key not in book.known(kind)}
    if ENTRY in missing:
        own = [r for r in full_journal() if _journal_key(r)[0] == ENTRY]
        book.assign(ENTRY, [_journal_item(r) for r in sorted(own, key=lambda r: (r["entry_date"], r["row_id"]))])
    if missing - {ENTRY}:
        _number_everything(store, full())
    for r in rows:
        r["no"] = book.label(*_journal_key(r))
