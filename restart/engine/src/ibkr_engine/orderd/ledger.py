"""手动单的账：合天往里写指令，下单程序领走、逐张记、写回结果。

「没发」只能由这里说。两边各开各的连接，领取和作废都是一条带条件的更新，只会有一个成功。
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS commands (
    n INTEGER PRIMARY KEY AUTOINCREMENT,
    cmd_id TEXT NOT NULL UNIQUE,
    draft_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    body TEXT NOT NULL,
    state TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS commands_state ON commands(state);
CREATE INDEX IF NOT EXISTS commands_draft ON commands(draft_id);
CREATE TABLE IF NOT EXISTS legs (
    cmd_id TEXT NOT NULL REFERENCES commands(cmd_id),
    idx INTEGER NOT NULL,
    client_id INTEGER NOT NULL,
    order_id INTEGER NOT NULL,
    perm_id INTEGER NOT NULL DEFAULT 0,
    order_ref TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    filled REAL NOT NULL DEFAULT 0,
    since INTEGER NOT NULL DEFAULT 0,  -- 发之前最后一条事件的序号，之后的才是这次的回话
    updated_at REAL NOT NULL,
    PRIMARY KEY (cmd_id, idx)
);
CREATE INDEX IF NOT EXISTS legs_order ON legs(client_id, order_id);
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    at REAL NOT NULL,
    kind TEXT NOT NULL,
    cmd_id TEXT NOT NULL DEFAULT '',
    client_id INTEGER NOT NULL DEFAULT -1,
    order_id INTEGER NOT NULL DEFAULT 0,
    perm_id INTEGER NOT NULL DEFAULT 0,
    body TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS events_order ON events(client_id, order_id);
CREATE INDEX IF NOT EXISTS events_cmd ON events(cmd_id);
CREATE TABLE IF NOT EXISTS born (at REAL NOT NULL);  -- 这份表哪天建的。表丢了重建过，就不能拿「表里没有」当「没发」
"""

# 指令：等着 → 领走了 → 办完；等着的还能变成作废、过期。
WAITING, TAKEN, DONE, VOID, EXPIRED = "waiting", "taken", "done", "void", "expired"
# 逐张。没发、说不清以外，越往后越确定。
SENDING, SENT, ACKED = "sending", "sent", "acked"
FILLED, CANCELLED, REJECTED = "filled", "cancelled", "rejected"
NOT_SENT, UNSURE = "not_sent", "unsure"

_NEXT = {
    SENDING: {SENT, ACKED, FILLED, CANCELLED, REJECTED, NOT_SENT, UNSURE},
    SENT: {ACKED, FILLED, CANCELLED, REJECTED, UNSURE},
    UNSURE: {ACKED, FILLED, CANCELLED, REJECTED},
    ACKED: {FILLED, CANCELLED, REJECTED},
    CANCELLED: {FILLED},  # 撤单和成交撞上，以成交为准
}


class SameIdOtherBody(RuntimeError):
    """同一个指令号，内容却不一样。"""


class Ledger:
    def __init__(self, path: Path, clock: Callable[[], float] = time.time) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.clock = clock
        self._mine = threading.local()
        self._all: list[tuple[threading.Thread, sqlite3.Connection]] = []
        self._guard, self._closed = threading.Lock(), False
        self.db.executescript(SCHEMA)
        self.db.execute("INSERT INTO born SELECT ? WHERE NOT EXISTS (SELECT 1 FROM born)", (clock(),))

    @property
    def db(self) -> sqlite3.Connection:
        """每个线程用自己的连接。几个线程合用一条会读串：刚写进去的指令，回头却查不到。"""
        got = getattr(self._mine, "db", None)
        if got is not None:
            return got
        with self._guard:
            if self._closed:
                raise sqlite3.ProgrammingError("指令表已经关了")
            for item in [x for x in self._all if not x[0].is_alive()]:  # 线程没了，它的连接收掉
                item[1].close()
                self._all.remove(item)
            db = sqlite3.connect(self.path, isolation_level=None, timeout=5.0, check_same_thread=False)
            self._all.append((threading.current_thread(), db))
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        self._mine.db = db
        return db

    def close(self) -> None:
        with self._guard:
            self._closed = True
            for _, db in self._all:
                db.close()
            self._all.clear()

    # ---------- 合天这边 ----------
    def put(self, cmd_id: str, draft_id: str, kind: str, body: dict[str, Any], ttl_sec: float) -> bool:
        """写进去才算交出去。同一个指令号再写一次不算新的，返回 False。"""
        text = json.dumps(body, ensure_ascii=False, sort_keys=True)
        now = self.clock()
        cur = self.db.execute(
            "INSERT INTO commands(cmd_id, draft_id, kind, body, state, created_at, expires_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(cmd_id) DO NOTHING",
            (cmd_id, draft_id, kind, text, WAITING, now, now + ttl_sec, now),
        )
        if cur.rowcount:
            return True
        old = self.command(cmd_id)
        if old is None or (old["draft_id"], old["kind"], old["body"]) != (draft_id, kind, text):
            raise SameIdOtherBody(cmd_id)
        return False

    def void(self, cmd_id: str, note: str = "") -> bool:
        """还没被领走才能作废。返回 True 就是肯定没发。"""
        return self._move(cmd_id, WAITING, VOID, note)

    # ---------- 下单程序这边 ----------
    def claim(self) -> sqlite3.Row | None:
        """领最早的一条。过期的顺手标掉，不会被领走。"""
        now = self.clock()
        self.db.execute("UPDATE commands SET state=?, updated_at=? WHERE state=? AND expires_at<=?", (EXPIRED, now, WAITING, now))
        rows = self.db.execute(
            "UPDATE commands SET state=?, updated_at=? WHERE state=? AND expires_at>?"
            " AND n=(SELECT min(n) FROM commands WHERE state=? AND expires_at>?) RETURNING *",
            (TAKEN, now, WAITING, now, WAITING, now),
        ).fetchall()
        return rows[0] if rows else None

    def expired(self, cmd: sqlite3.Row) -> bool:
        return self.clock() >= cmd["expires_at"]

    def finish(self, cmd_id: str, note: str = "") -> bool:
        return self._move(cmd_id, TAKEN, DONE, note)

    def sending(self, cmd_id: str, idx: int, client_id: int, order_id: int, order_ref: str = "") -> None:
        """发之前先记。这一行存下去了，崩了也知道可能发过。"""
        self.db.execute(
            "INSERT INTO legs(cmd_id, idx, client_id, order_id, order_ref, state, updated_at, since)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, (SELECT coalesce(max(seq), 0) FROM events))",
            (cmd_id, idx, client_id, order_id, order_ref, SENDING, self.clock()),
        )

    def leg(self, cmd_id: str, idx: int, state: str, note: str = "", perm_id: int = 0, filled: float = 0) -> bool:
        """改一张的状态。晚到的旧消息推不回去；成交量只增不减。返回状态有没有变。"""
        froms = [s for s, to in _NEXT.items() if state in to]
        marks = ",".join("?" * len(froms))
        now = self.clock()
        self.db.execute("BEGIN IMMEDIATE")
        try:
            moved = self.db.execute(
                f"UPDATE legs SET state=?, note=?, updated_at=? WHERE cmd_id=? AND idx=? AND state IN ({marks})",
                (state, note, now, cmd_id, idx, *froms),
            ).rowcount
            self.db.execute(
                "UPDATE legs SET filled=max(filled, ?), perm_id=CASE WHEN perm_id=0 THEN ? ELSE perm_id END WHERE cmd_id=? AND idx=?",
                (filled, perm_id, cmd_id, idx),
            )
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        return bool(moved)

    def recover(self) -> list[str]:
        """下单程序刚起来：上次领走没办完的，没有逐张记录的肯定没发，其余说不清。返回要去核对的指令。"""
        now, unsure = self.clock(), []
        for cmd in self.db.execute("SELECT * FROM commands WHERE state=? ORDER BY n", (TAKEN,)).fetchall():
            if not self.legs(cmd["cmd_id"]):
                self.finish(cmd["cmd_id"], "下单程序重启，没发出去")
                continue
            self.db.execute(
                "UPDATE legs SET state=?, updated_at=? WHERE cmd_id=? AND state IN (?, ?)", (UNSURE, now, cmd["cmd_id"], SENDING, SENT)
            )
            unsure.append(cmd["cmd_id"])
        return unsure

    # ---------- 两边都看 ----------
    def command(self, cmd_id: str) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM commands WHERE cmd_id=?", (cmd_id,)).fetchone()

    def legs(self, cmd_id: str) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM legs WHERE cmd_id=? ORDER BY idx", (cmd_id,)).fetchall()

    def open_legs(self, client_id: int, order_id: int, perm_id: int = 0, order_ref: str = "") -> list[sqlite3.Row]:
        """这张盈透单对应的、还没到头的记录，新的在前。先按编号加单号；已完成的单不带单号，才按永久编号、草稿号认。"""
        if order_id > 0:
            where, args = "l.client_id=? AND l.order_id=?", (client_id, order_id)
        elif perm_id > 0 and self.db.execute("SELECT 1 FROM legs WHERE perm_id=? LIMIT 1", (perm_id,)).fetchone():
            where, args = "l.perm_id=?", (perm_id,)
        elif order_ref:  # 一组几张同一个草稿号，分不清是哪张，只有一张时才算
            where, args = "l.order_ref=? AND l.perm_id=0 AND (SELECT count(*) FROM legs x WHERE x.order_ref=l.order_ref AND x.perm_id=0)=1", (order_ref,)
        else:
            return []
        return self.db.execute(
            f"SELECT l.*, c.kind, c.n FROM legs l JOIN commands c USING(cmd_id) WHERE {where} AND l.state NOT IN (?, ?, ?) ORDER BY c.n DESC, l.idx",
            (*args, FILLED, REJECTED, NOT_SENT),
        ).fetchall()

    def max_order_id(self, client_id: int) -> int:
        return int(self.db.execute("SELECT coalesce(max(order_id), 0) FROM legs WHERE client_id=?", (client_id,)).fetchone()[0])

    def unsure(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT l.*, c.kind, c.n FROM legs l JOIN commands c USING(cmd_id) WHERE l.state=? ORDER BY c.n, l.idx", (UNSURE,)).fetchall()

    def before(self, client_id: int, order_id: int, n: int) -> list[sqlite3.Row]:
        """第 n 条指令之前，下单和改单各要的是什么。"""
        return self.db.execute(
            "SELECT c.body, l.idx FROM legs l JOIN commands c USING(cmd_id) WHERE l.client_id=? AND l.order_id=? AND c.n<? AND c.kind IN ('place', 'amend')", (client_id, order_id, n)
        ).fetchall()

    def latest(self, client_id: int, order_id: int) -> tuple[str, int]:
        """最近一次动这张单的指令，和发它之前的最后一条事件。"""
        row = self.db.execute("SELECT c.cmd_id, l.since FROM legs l JOIN commands c USING(cmd_id) WHERE l.client_id=? AND l.order_id=? ORDER BY c.n DESC LIMIT 1", (client_id, order_id)).fetchone()
        return (str(row[0]), int(row[1])) if row else ("", 0)

    def halves(self) -> list[str]:
        """一组没发全、已发的还没到头的指令。盈透先认了主单再断线也算；组里有一张本人后来改过就不算，那时可能已经放行。"""
        rows = self.db.execute(
            "SELECT DISTINCT l.cmd_id FROM legs l JOIN commands c USING(cmd_id) WHERE c.kind='place' AND l.state IN (?, ?)"
            " AND (SELECT count(*) FROM legs x WHERE x.cmd_id=l.cmd_id AND x.state<>?) < json_array_length(c.body, '$.legs')"
            " AND NOT EXISTS (SELECT 1 FROM legs x JOIN commands a USING(cmd_id) WHERE a.kind='amend' AND x.state<>?"
            " AND EXISTS (SELECT 1 FROM legs y WHERE y.cmd_id=l.cmd_id AND y.client_id=x.client_id AND y.order_id=x.order_id)) ORDER BY c.n",
            (UNSURE, ACKED, NOT_SENT, NOT_SENT),
        )
        return [r["cmd_id"] for r in rows]

    def handled(self, cmd_id: str, idx: int) -> bool:
        """本人去盈透核对过，说这张已经处理好了。之后真来了成交，还是以成交为准。"""
        now = self.clock()
        return bool(self.db.execute(
            "UPDATE legs SET state=?, note='本人核对后标成已处理', updated_at=? WHERE cmd_id=? AND idx=? AND state=?", (CANCELLED, now, cmd_id, idx, UNSURE)
        ).rowcount)  # fmt: skip

    def prune(self, days: int = 30) -> None:
        """清掉早就到头的。还挂着的、说不清的、单号最大的那张都留着。"""
        old = self.clock() - days * 86400
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.db.execute("DELETE FROM events WHERE at<?", (old,))
            gone = (
                "SELECT c.cmd_id FROM commands c WHERE c.updated_at<? AND c.state NOT IN (?, ?) AND NOT EXISTS (SELECT 1 FROM legs l WHERE l.cmd_id=c.cmd_id"
                " AND (l.state NOT IN (?, ?, ?, ?) OR l.updated_at>=? OR l.order_id=(SELECT max(order_id) FROM legs x WHERE x.client_id=l.client_id)))"
            )
            args = (old, WAITING, TAKEN, FILLED, CANCELLED, REJECTED, NOT_SENT, old)
            rows = [r[0] for r in self.db.execute(gone, args).fetchall()]
            self.db.executemany("DELETE FROM legs WHERE cmd_id=?", [(x,) for x in rows])
            self.db.executemany("DELETE FROM commands WHERE cmd_id=?", [(x,) for x in rows])
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def surely_not_sent(self, cmd_id: str) -> bool:
        """唯一能说「没发」的地方。还等着的不算，先作废再问。"""
        cmd = self.command(cmd_id)
        if cmd is None or cmd["state"] in (WAITING, TAKEN):
            return False
        return all(leg["state"] == NOT_SENT for leg in self.legs(cmd_id))

    def born(self) -> float:
        return float(self.db.execute("SELECT min(at) FROM born").fetchone()[0])

    def last_status(self, client_id: int, order_id: int) -> str:
        """盈透最近一次说这张单是什么状态。没说过就是空。"""
        row = self.db.execute(
            "SELECT body FROM events WHERE client_id=? AND order_id=? AND kind='status' ORDER BY seq DESC LIMIT 1", (client_id, order_id)
        ).fetchone()
        return str(json.loads(row["body"])["status"]) if row else ""

    def busy(self) -> bool:
        return self.db.execute("SELECT 1 FROM commands WHERE state IN (?, ?) LIMIT 1", (WAITING, TAKEN)).fetchone() is not None

    def tell(self, kind: str, body: dict[str, Any], *, cmd_id: str = "", client_id: int = -1, order_id: int = 0, perm_id: int = 0) -> int:
        cur = self.db.execute(
            "INSERT INTO events(at, kind, cmd_id, client_id, order_id, perm_id, body) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (self.clock(), kind, cmd_id, client_id, order_id, perm_id, json.dumps(body, ensure_ascii=False)),
        )
        return int(cur.lastrowid or 0)

    def events_after(self, seq: int, limit: int = 500) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM events WHERE seq>? ORDER BY seq LIMIT ?", (seq, limit)).fetchall()

    def told(self, cmd_id: str, kind: str) -> bool:
        return self.db.execute("SELECT 1 FROM events WHERE cmd_id=? AND kind=? LIMIT 1", (cmd_id, kind)).fetchone() is not None

    def events_of(self, client_id: int, order_id: int, kind: str) -> list[sqlite3.Row]:
        """这张单最近一次这种动作之后的事件。同一张单改过几次，不拿上一次的回话当这一次的。"""
        row = self.db.execute(
            "SELECT max(l.since) FROM legs l JOIN commands c USING(cmd_id) WHERE l.client_id=? AND l.order_id=? AND c.kind=?", (client_id, order_id, kind)
        ).fetchone()
        return self.db.execute(
            "SELECT * FROM events WHERE client_id=? AND order_id=? AND seq>? ORDER BY seq", (client_id, order_id, int(row[0] or 0))
        ).fetchall()

    def _move(self, cmd_id: str, old: str, new: str, note: str) -> bool:
        cur = self.db.execute(
            "UPDATE commands SET state=?, note=?, updated_at=? WHERE cmd_id=? AND state=?", (new, note, self.clock(), cmd_id, old)
        )
        return bool(cur.rowcount)
