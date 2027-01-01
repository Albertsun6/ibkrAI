"""下单程序自己的库 auto_trade/paper.db（实盘是 live.db）：账（整份存）、用户的指令、出过的事。计划只读合天的库。"""

from __future__ import annotations

import hashlib
import json
import os
import pickle
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from autotrade import rules, signals, spec
from ibkr_engine.grid.auto_trade import latest
from ibkr_engine.grid.paper import TAKEN
from papertrader.runner import Job

SCHEMA = """
CREATE TABLE IF NOT EXISTS book (id INTEGER PRIMARY KEY CHECK (id = 1), at REAL NOT NULL, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS commands (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, plan_id TEXT NOT NULL, action TEXT NOT NULL,
    price REAL NOT NULL DEFAULT 0, token TEXT NOT NULL DEFAULT '', actor TEXT NOT NULL DEFAULT '', reply TEXT
);
CREATE TABLE IF NOT EXISTS confirmed (plan_id TEXT PRIMARY KEY, mark TEXT NOT NULL, at REAL NOT NULL, actor TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS told (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, num INTEGER NOT NULL, bad INTEGER NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sent (at REAL NOT NULL, oid INTEGER NOT NULL, what TEXT NOT NULL, body TEXT NOT NULL);
"""
SOURCES = [*sorted(Path(__file__).parent.glob("*.py")), *(Path(m.__file__) for m in (rules, signals, spec))]  # 和模拟共用的规则也算
CODE = hashlib.sha256(b"".join(p.read_bytes() for p in SOURCES)).hexdigest()


def replaced() -> bool:
    """硬盘上的代码已经不是正在跑的这一份。"""
    try:
        return hashlib.sha256(b"".join(p.read_bytes() for p in SOURCES)).hexdigest() != CODE
    except OSError:  # 正换到一半
        return True


COMMAND_TTL = 60  # 程序没开时点的，过一分钟就不算了


class Store:
    def __init__(self, data_dir: Path, name: str = "paper") -> None:
        self.name = name
        self.dir = Path(data_dir)
        self.folder = self.dir / "auto_trade"
        self.folder.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.folder / f"{name}.db", timeout=5, isolation_level=None)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=FULL")
        self.conn.executescript(SCHEMA)

    def save(self, t: Any) -> None:
        data = pickle.dumps((CODE, t.runners, t.orders, t.seen, t.next_id))
        self.conn.execute("INSERT INTO book VALUES (1, ?, ?) ON CONFLICT(id) DO UPDATE SET at=excluded.at, data=excluded.data", (time.time(), data))

    def load(self, t: Any) -> None:
        row = self.conn.execute("SELECT data FROM book").fetchone()
        if row:
            code, t.runners, t.orders, t.seen, t.next_id = pickle.loads(row[0])  # noqa: S301  自己写的本机文件
            for r in t.runners.values():
                if r.away and r.running:
                    r.away["back"] = 0.0  # 查到一半重开的，并进这一次
            if code != CODE:
                for o in t.orders.values():  # 旧版没记是不是名单漏报才当没了：平仓时名单里又有就认回来
                    o.unlisted = o.unlisted or o.state == "dead" and o.filled < o.qty
                for r in t.runners.values():
                    if r.job:  # 旧版的平仓做到一半：从核对重新开始
                        r.job = Job(r.job.what, r.job.price, tried=r.job.tried)
                    if r.running and not r.kept:
                        r.trouble("程序更新过，核对后再恢复")

    def log(self, oid: int, what: str, body: dict[str, Any]) -> None:
        self.conn.execute("INSERT INTO sent VALUES (?,?,?,?)", (time.time(), oid, what, json.dumps(body, ensure_ascii=False)))

    def tell(self, at: float, num: int, bad: bool, body: str) -> None:
        """一条给用户的提醒，合天来取（grid/paper.py 的 told）。"""
        self.conn.execute("INSERT INTO told (at, num, bad, body) VALUES (?,?,?,?)", (at, num, int(bad), body))

    def plans(self) -> list[dict[str, Any]]:
        conn = sqlite3.connect(f"file:{self.dir / 'engine.db'}?mode=ro", uri=True, timeout=5)
        try:
            return [p for p in latest(conn) if p["live"]]
        finally:
            conn.close()

    def confirmed(self) -> dict[str, str]:
        """实盘：用户在确认框里点过的计划和它的指纹，由合天写进来。"""
        return dict(self.conn.execute("SELECT plan_id, mark FROM confirmed").fetchall())

    def commands(self) -> list[tuple]:
        return self.conn.execute("SELECT id, at, plan_id, action, price, token FROM commands WHERE reply IS NULL ORDER BY id").fetchall()

    @contextmanager
    def together(self) -> Iterator[None]:
        """里面写的几样要么都落盘，要么都没有。"""
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        self.conn.execute("COMMIT")

    def claim(self, cid: int) -> bool:
        """接下这条指令。页面等不及已经作废的就接不到，两边不会一个说没改、一个改了。"""
        return self.conn.execute("UPDATE commands SET reply = ? WHERE id = ? AND reply IS NULL", (TAKEN, cid)).rowcount == 1

    def reply(self, cid: int, text: str) -> None:
        self.conn.execute("UPDATE commands SET reply = ? WHERE id = ?", (text, cid))

    def publish(self, view: dict[str, Any]) -> None:
        path = self.folder / f"{self.name}_status.json"
        part = path.with_suffix(".part")
        part.write_text(json.dumps({**view, "pid": os.getpid(), "code": CODE}, ensure_ascii=False), encoding="utf-8")
        part.replace(path)
