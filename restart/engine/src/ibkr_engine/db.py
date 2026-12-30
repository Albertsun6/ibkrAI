"""SQLite WAL 数据库连接管理、Schema 建表与渐进式表结构迁移。"""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from ibkr_engine.owner_defaults import is_new_db, mark_new_db

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;
PRAGMA temp_store=MEMORY;
PRAGMA cache_size=-16000;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS drafts (
    id TEXT PRIMARY KEY,
    idempotency_key TEXT NOT NULL UNIQUE,
    strategy_id TEXT NOT NULL,
    rule_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    con_id INTEGER NOT NULL,
    side TEXT NOT NULL,
    qty REAL NOT NULL,
    order_type TEXT NOT NULL,
    limit_price REAL NOT NULL,
    reason TEXT NOT NULL,
    state TEXT NOT NULL,
    target_qty REAL NOT NULL,
    current_qty REAL NOT NULL,
    notional_usd REAL NOT NULL,
    filled_qty REAL NOT NULL DEFAULT 0,
    avg_fill_price REAL NOT NULL DEFAULT 0,
    ib_order_id INTEGER,
    parent_order_id INTEGER,
    parent_perm_id INTEGER,
    take_profit_order_id INTEGER,
    take_profit_perm_id INTEGER,
    stop_loss_order_id INTEGER,
    stop_loss_perm_id INTEGER,
    example INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    extra_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS draft_transitions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id TEXT NOT NULL,
    from_state TEXT NOT NULL,
    to_state TEXT NOT NULL,
    at TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (draft_id) REFERENCES drafts(id)
);

CREATE TABLE IF NOT EXISTS outbound_events (
    event_key TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    delivered_at TEXT
);

CREATE TABLE IF NOT EXISTS replay_nonces (
    nonce TEXT PRIMARY KEY,
    ts INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS panel_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    ip TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS engine_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS observed_executions (
    exec_id TEXT PRIMARY KEY,
    ib_order_id INTEGER,
    draft_id TEXT,
    symbol TEXT,
    side TEXT,
    qty REAL,
    price REAL,
    at TEXT,
    perm_id INTEGER NOT NULL DEFAULT 0,
    client_id INTEGER NOT NULL DEFAULT 0,
    exchange TEXT NOT NULL DEFAULT '',
    account_masked TEXT NOT NULL DEFAULT '',
    commission REAL,
    realized_pnl REAL,
    currency TEXT NOT NULL DEFAULT '',
    multiplier REAL NOT NULL DEFAULT 1,
    sec_type TEXT NOT NULL DEFAULT '',
    order_ref TEXT NOT NULL DEFAULT '',
    exec_time TEXT NOT NULL DEFAULT '',
    client_known INTEGER NOT NULL DEFAULT 0,
    con_id INTEGER NOT NULL DEFAULT 0,
    contract_desc TEXT NOT NULL DEFAULT '',
    fx_rate_to_base REAL NOT NULL DEFAULT 1.0,
    trade_date TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS fill_notices (
    notice_key TEXT PRIMARY KEY,
    exec_id TEXT NOT NULL,
    symbol TEXT NOT NULL DEFAULT '',
    side TEXT NOT NULL DEFAULT '',
    qty REAL NOT NULL DEFAULT 0,
    price REAL NOT NULL DEFAULT 0,
    exec_time TEXT NOT NULL DEFAULT '',
    client_id INTEGER NOT NULL DEFAULT 0,
    client_known INTEGER NOT NULL DEFAULT 0,
    commission REAL,
    realized_pnl REAL,
    currency TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    read_at TEXT,
    cleared_at TEXT
);

CREATE TABLE IF NOT EXISTS alarm_notices (
    alarm_key TEXT PRIMARY KEY,
    kind TEXT NOT NULL DEFAULT 'alarm',
    code INTEGER NOT NULL DEFAULT 0,
    message TEXT NOT NULL DEFAULT '',
    occurrence INTEGER NOT NULL DEFAULT 1,
    active INTEGER NOT NULL DEFAULT 1,
    dismissed_occurrence INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    read_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_drafts_state ON drafts(state);
CREATE INDEX IF NOT EXISTS idx_drafts_symbol ON drafts(symbol);
CREATE INDEX IF NOT EXISTS idx_transitions_draft ON draft_transitions(draft_id);

CREATE TABLE IF NOT EXISTS daily_nav (
    day_et TEXT PRIMARY KEY,
    nav REAL NOT NULL,
    daily_pnl REAL NOT NULL DEFAULT 0,
    recorded_at TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'live',
    deposits REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS daily_cash_flow (
    day_et TEXT PRIMARY KEY,
    amount REAL NOT NULL,
    source TEXT NOT NULL DEFAULT 'flex'
);

CREATE TABLE IF NOT EXISTS daily_reports (
    day_et TEXT PRIMARY KEY,
    markdown TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS submit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id TEXT NOT NULL,
    at TEXT NOT NULL,
    actor TEXT NOT NULL,
    channel TEXT NOT NULL,
    action TEXT NOT NULL,
    params_json TEXT NOT NULL,
    ib_order_id INTEGER,
    status TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS order_change_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    perm_id INTEGER NOT NULL DEFAULT 0,
    client_id INTEGER NOT NULL DEFAULT 0,
    ib_order_id INTEGER NOT NULL DEFAULT 0,
    draft_id TEXT NOT NULL DEFAULT '',
    symbol TEXT NOT NULL DEFAULT '',
    contract_desc TEXT NOT NULL DEFAULT '',
    event_type TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'ib',
    field TEXT NOT NULL DEFAULT '',
    old_value TEXT NOT NULL DEFAULT '',
    new_value TEXT NOT NULL DEFAULT '',
    detail_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS op_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS op_report_fills (
    report_id INTEGER NOT NULL,
    exec_id TEXT NOT NULL,
    added_at TEXT NOT NULL,
    PRIMARY KEY (report_id, exec_id)
);

CREATE TABLE IF NOT EXISTS manual_lot_pairings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_key TEXT NOT NULL,
    contract_key TEXT NOT NULL,
    close_exec_id TEXT NOT NULL,
    open_exec_id TEXT NOT NULL,
    qty REAL NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (close_exec_id, open_exec_id)
);

CREATE TABLE IF NOT EXISTS manual_match_groups (
    match_id TEXT PRIMARY KEY,
    account_key TEXT NOT NULL,
    contract_key TEXT NOT NULL,
    symbol TEXT NOT NULL,
    owner_id TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mmg_contract ON manual_match_groups(account_key, contract_key);
CREATE INDEX IF NOT EXISTS idx_mmg_symbol ON manual_match_groups(symbol);

CREATE TABLE IF NOT EXISTS manual_match_legs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id TEXT NOT NULL,
    exec_id TEXT NOT NULL,
    side TEXT NOT NULL,
    qty REAL NOT NULL,
    UNIQUE (match_id, exec_id),
    FOREIGN KEY (match_id) REFERENCES manual_match_groups(match_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_mml_exec ON manual_match_legs(exec_id);

CREATE TABLE IF NOT EXISTS exec_trader_assignments (
    exec_id TEXT PRIMARY KEY,
    trader_id TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS trader_settlements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trader_id TEXT NOT NULL,
    settle_date TEXT NOT NULL,
    amount_usd REAL NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS flex_borrow_fees (
    fee_key TEXT PRIMARY KEY,
    value_date TEXT NOT NULL,
    symbol TEXT NOT NULL,
    con_id INTEGER NOT NULL DEFAULT 0,
    quantity REAL NOT NULL DEFAULT 0,
    price REAL NOT NULL DEFAULT 0,
    fee_usd REAL NOT NULL DEFAULT 0,
    fee_rate REAL NOT NULL DEFAULT 0,
    currency TEXT NOT NULL DEFAULT 'USD'
);

CREATE TABLE IF NOT EXISTS ai_sessions (
    session_id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL,
    provider TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL,
    attachments_meta TEXT NOT NULL DEFAULT '[]',
    tools_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES ai_sessions(session_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ai_tool_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    session_id TEXT NOT NULL DEFAULT '',
    provider TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    ok INTEGER NOT NULL DEFAULT 1,
    args_summary TEXT NOT NULL DEFAULT '',
    result_summary TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bookkeeping_people (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1,
    is_default INTEGER NOT NULL DEFAULT 0,
    row_version INTEGER NOT NULL DEFAULT 1,
    sort_order INTEGER NOT NULL DEFAULT 100,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bookkeeping_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entry_date TEXT NOT NULL,
    kind TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '',
    person_id TEXT NOT NULL DEFAULT '',
    symbol TEXT NOT NULL DEFAULT '',
    currency TEXT NOT NULL DEFAULT 'USD',
    fx_rate REAL NOT NULL DEFAULT 1.0,
    raw_amount REAL NOT NULL DEFAULT 0,
    amount_usd REAL NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    legacy_settlement_id INTEGER,
    idempotency_key TEXT NOT NULL DEFAULT '',
    superseded_by_key TEXT NOT NULL DEFAULT '',
    needs_review INTEGER NOT NULL DEFAULT 0,
    row_version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 预测（起止时间、最高最低价），带策略、股数、容差和止损。只追加，同一 plan_id 取最后一条。num 是给人看的编号；capital 是旧版按金额填的，已不用；own=1 表示高低点是用户自己填的。
CREATE TABLE IF NOT EXISTS grid_window_forecasts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,
    symbol TEXT NOT NULL,
    contract TEXT NOT NULL DEFAULT '',
    start_ts INTEGER NOT NULL,
    end_ts INTEGER NOT NULL,
    low REAL NOT NULL,
    high REAL NOT NULL,
    created_at TEXT NOT NULL,
    actor TEXT NOT NULL DEFAULT '',
    plan_id TEXT NOT NULL DEFAULT '',
    strategy TEXT NOT NULL DEFAULT '',
    capital REAL NOT NULL DEFAULT 0,
    dev REAL NOT NULL DEFAULT 0,
    stop_low REAL NOT NULL DEFAULT 0,
    stop_high REAL NOT NULL DEFAULT 0,
    cancelled INTEGER NOT NULL DEFAULT 0,
    num INTEGER NOT NULL DEFAULT 0,
    shares INTEGER NOT NULL DEFAULT 0,
    live INTEGER NOT NULL DEFAULT 0,
    own INTEGER NOT NULL DEFAULT 1
);

-- 列表编号（row_numbers.py）：同一条记录可以有几个键指向同一个号；只增不删，sub 是一张单里的第几笔成交。
CREATE TABLE IF NOT EXISTS row_numbers (
    kind TEXT NOT NULL,
    key TEXT NOT NULL,
    num INTEGER NOT NULL,
    sub INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (kind, key)
);

CREATE TABLE IF NOT EXISTS ledger_owner_assignments (
    target_kind TEXT NOT NULL,
    target_id TEXT NOT NULL,
    owner_id TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    row_version INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (target_kind, target_id)
);

CREATE TABLE IF NOT EXISTS owner_default_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    effective_from_ts TEXT NOT NULL,
    rule_kind TEXT NOT NULL,
    rule_key TEXT NOT NULL DEFAULT '',
    owner_id TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS owner_change_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    owner_id TEXT NOT NULL,
    changes_json TEXT NOT NULL,
    undone_at TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS owner_migration_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL,
    migrated_at TEXT NOT NULL,
    table_name TEXT NOT NULL,
    record_key TEXT NOT NULL,
    prev_owner_id TEXT NOT NULL DEFAULT '',
    next_owner_id TEXT NOT NULL DEFAULT '',
    post_row_version INTEGER NOT NULL DEFAULT 1,
    snapshot_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS flex_dividends (
    div_key TEXT PRIMARY KEY,
    action_id TEXT NOT NULL DEFAULT '',
    pay_date TEXT NOT NULL,
    ex_date TEXT NOT NULL DEFAULT '',
    report_date TEXT NOT NULL DEFAULT '',
    symbol TEXT NOT NULL,
    con_id INTEGER NOT NULL DEFAULT 0,
    tx_type TEXT NOT NULL DEFAULT 'dividend',
    category_zh TEXT NOT NULL DEFAULT '股息分红',
    description TEXT NOT NULL DEFAULT '',
    account_masked TEXT NOT NULL DEFAULT '',
    currency TEXT NOT NULL DEFAULT 'USD',
    fx_rate REAL,
    raw_amount REAL NOT NULL,
    amount_usd REAL NOT NULL,
    level_of_detail TEXT NOT NULL DEFAULT 'DETAIL',
    pending_reconcile INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT 'flex',
    updated_at TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS flex_interest_vouchers (
    interest_key TEXT PRIMARY KEY,
    from_date TEXT NOT NULL,
    to_date TEXT NOT NULL,
    post_date TEXT NOT NULL,
    account_masked TEXT NOT NULL DEFAULT '',
    currency TEXT NOT NULL DEFAULT 'USD',
    interest_accrued REAL NOT NULL DEFAULT 0,
    accrual_reversal REAL NOT NULL DEFAULT 0,
    ending_balance REAL NOT NULL DEFAULT 0,
    amount_usd REAL NOT NULL,
    is_period_accrual INTEGER NOT NULL DEFAULT 1,
    pending_reconcile INTEGER NOT NULL DEFAULT 0,
    superseded INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'accrual',
    description TEXT NOT NULL DEFAULT '',
    fx_rate REAL,
    raw_amount REAL NOT NULL DEFAULT 0
);
"""


class _FrozenRow:
    """从 sqlite 行拷出来的普通值。连接交给下一条语句后，读它不再抛 IndexError。"""

    def __init__(self, row: sqlite3.Row) -> None:
        self._keys = list(row.keys())
        self._values = tuple(row[i] for i in range(len(self._keys)))

    def keys(self) -> list[str]:
        return list(self._keys)

    def __getitem__(self, key: int | str | slice):
        if isinstance(key, int):
            return self._values[key]
        if isinstance(key, slice):
            return self._values[key]
        try:
            return self._values[self._keys.index(key)]
        except ValueError:
            raise IndexError("No item with that key") from None

    def __iter__(self) -> object:
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)


def _freeze(row: object) -> object:
    if isinstance(row, sqlite3.Row):
        return _FrozenRow(row)
    return row


class _SerializedCursor:
    """语句执行期间占着连接锁。取完行就放开，返回值已经是拷贝。"""

    def __init__(self, cursor: sqlite3.Cursor, lock: threading.RLock | None) -> None:
        self._cursor = cursor
        self._lock = lock
        self.rowcount = cursor.rowcount
        self.lastrowid = cursor.lastrowid
        self.description = cursor.description

    def fetchone(self) -> object:
        try:
            return _freeze(self._cursor.fetchone())
        finally:
            self.close()

    def fetchall(self) -> list[object]:
        try:
            return [_freeze(row) for row in self._cursor.fetchall()]
        finally:
            self.close()

    def __iter__(self) -> object:
        try:
            rows = [_freeze(row) for row in self._cursor.fetchall()]
        finally:
            self.close()
        return iter(rows)

    def close(self) -> None:
        lock = self._lock
        if lock is None:
            return
        self._lock = None
        try:
            lock.release()
        except RuntimeError:
            pass

    def __del__(self) -> None:
        self.close()


class SerializedConnection:
    """同一条 sqlite 连接给页面请求和引擎线程共用。

    并行读的时候，另一条语句会把还没拷走的 Row 拆掉，表现为
    IndexError 或 InterfaceError，接口就变成 500。这里按语句排队。
    """

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._lock = threading.RLock()

    @property
    def lock(self) -> threading.RLock:
        return self._lock

    def execute(self, *args, **kwargs) -> _SerializedCursor:
        self._lock.acquire()
        try:
            cursor = self._conn.execute(*args, **kwargs)
        except BaseException:
            self._lock.release()
            raise
        return self._wrap(cursor)

    def _wrap(self, cursor: sqlite3.Cursor) -> _SerializedCursor:
        """没有结果行的（写入）当场放锁。

        等变量回收才放的话，出错时它跟着异常到了别的线程，那边放不掉，整个程序就卡死了。
        """
        if cursor.description is None:
            self._lock.release()
            return _SerializedCursor(cursor, None)
        return _SerializedCursor(cursor, self._lock)

    def executemany(self, *args, **kwargs) -> _SerializedCursor:
        self._lock.acquire()
        try:
            cursor = self._conn.executemany(*args, **kwargs)
        except BaseException:
            self._lock.release()
            raise
        return self._wrap(cursor)

    def executescript(self, *args: object, **kwargs: object) -> sqlite3.Cursor:
        with self._lock:
            return self._conn.executescript(*args, **kwargs)

    def commit(self) -> None:
        with self._lock:
            self._conn.commit()

    def rollback(self) -> None:
        with self._lock:
            self._conn.rollback()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> SerializedConnection:
        self._lock.acquire()
        self._conn.__enter__()
        return self

    def __exit__(self, exc_type, exc, tb) -> bool | None:
        try:
            return self._conn.__exit__(exc_type, exc, tb)
        finally:
            self._lock.release()

    def __getattr__(self, name: str):
        return getattr(self._conn, name)


def connect(path: Path) -> SerializedConnection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA temp_store=MEMORY")
    conn.execute("PRAGMA cache_size=-16000")
    conn.execute("PRAGMA foreign_keys=ON")
    return SerializedConnection(conn)


def _migrate(conn: sqlite3.Connection) -> None:
    # 第一版预测表没有编号和策略；已填过的按「标的 + 开始时刻」补上编号。
    plan_cols = {row[1] for row in conn.execute("PRAGMA table_info(grid_window_forecasts)")}
    if plan_cols and "plan_id" not in plan_cols:
        conn.execute("ALTER TABLE grid_window_forecasts ADD COLUMN plan_id TEXT NOT NULL DEFAULT ''")
        conn.execute("ALTER TABLE grid_window_forecasts ADD COLUMN strategy TEXT NOT NULL DEFAULT ''")
        for name in ("capital", "dev", "stop_low", "stop_high"):
            conn.execute(f"ALTER TABLE grid_window_forecasts ADD COLUMN {name} REAL NOT NULL DEFAULT 0")
        conn.execute("ALTER TABLE grid_window_forecasts ADD COLUMN cancelled INTEGER NOT NULL DEFAULT 0")
        conn.execute("UPDATE grid_window_forecasts SET plan_id = symbol || '-' || start_ts")
    if plan_cols and "num" not in plan_cols:
        for name, default in (("num", 0), ("shares", 0), ("live", 0), ("own", 1)):
            conn.execute(f"ALTER TABLE grid_window_forecasts ADD COLUMN {name} INTEGER NOT NULL DEFAULT {default}")
        firsts = conn.execute("SELECT plan_id FROM grid_window_forecasts GROUP BY plan_id ORDER BY MIN(id)").fetchall()
        for num, (plan_id,) in enumerate(firsts, 1):  # 老记录从最早一条补号
            conn.execute("UPDATE grid_window_forecasts SET num = ? WHERE plan_id = ?", (num, plan_id))
    cols = {row[1] for row in conn.execute("PRAGMA table_info(daily_nav)")}
    if "source" not in cols:
        conn.execute("ALTER TABLE daily_nav ADD COLUMN source TEXT NOT NULL DEFAULT 'live'")
    if "deposits" not in cols:
        conn.execute("ALTER TABLE daily_nav ADD COLUMN deposits REAL NOT NULL DEFAULT 0")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS daily_cash_flow ("
        "day_et TEXT PRIMARY KEY, amount REAL NOT NULL, source TEXT NOT NULL DEFAULT 'flex')"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS submit_log ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, draft_id TEXT NOT NULL, at TEXT NOT NULL, "
        "actor TEXT NOT NULL, channel TEXT NOT NULL, action TEXT NOT NULL, params_json TEXT NOT NULL, "
        "ib_order_id INTEGER, status TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '')"
    )
    exec_cols = {row[1] for row in conn.execute("PRAGMA table_info(observed_executions)")}
    additions = (
        ("perm_id", "INTEGER NOT NULL DEFAULT 0"),
        ("client_id", "INTEGER NOT NULL DEFAULT 0"),
        ("exchange", "TEXT NOT NULL DEFAULT ''"),
        ("account_masked", "TEXT NOT NULL DEFAULT ''"),
        ("commission", "REAL"),
        ("realized_pnl", "REAL"),
        ("currency", "TEXT NOT NULL DEFAULT ''"),
        ("multiplier", "REAL NOT NULL DEFAULT 1"),
        ("sec_type", "TEXT NOT NULL DEFAULT ''"),
        ("order_ref", "TEXT NOT NULL DEFAULT ''"),
        ("exec_time", "TEXT NOT NULL DEFAULT ''"),
        ("client_known", "INTEGER NOT NULL DEFAULT 0"),
        ("con_id", "INTEGER NOT NULL DEFAULT 0"),
        ("contract_desc", "TEXT NOT NULL DEFAULT ''"),
    )
    for name, decl in additions:
        if name not in exec_cols:
            conn.execute(f"ALTER TABLE observed_executions ADD COLUMN {name} {decl}")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS op_reports ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, "
        "created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS op_report_fills ("
        "report_id INTEGER NOT NULL, exec_id TEXT NOT NULL, added_at TEXT NOT NULL, "
        "PRIMARY KEY (report_id, exec_id))"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS manual_lot_pairings ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, account_key TEXT NOT NULL, contract_key TEXT NOT NULL, "
        "close_exec_id TEXT NOT NULL, open_exec_id TEXT NOT NULL, qty REAL NOT NULL, updated_at TEXT NOT NULL, "
        "UNIQUE (close_exec_id, open_exec_id))"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS fill_notices ("
        "notice_key TEXT PRIMARY KEY, exec_id TEXT NOT NULL, symbol TEXT NOT NULL DEFAULT '', "
        "side TEXT NOT NULL DEFAULT '', qty REAL NOT NULL DEFAULT 0, price REAL NOT NULL DEFAULT 0, "
        "exec_time TEXT NOT NULL DEFAULT '', client_id INTEGER NOT NULL DEFAULT 0, "
        "client_known INTEGER NOT NULL DEFAULT 0, commission REAL, realized_pnl REAL, "
        "currency TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL, "
        "read_at TEXT, cleared_at TEXT)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS alarm_notices ("
        "alarm_key TEXT PRIMARY KEY, kind TEXT NOT NULL DEFAULT 'alarm', "
        "code INTEGER NOT NULL DEFAULT 0, message TEXT NOT NULL DEFAULT '', "
        "occurrence INTEGER NOT NULL DEFAULT 1, active INTEGER NOT NULL DEFAULT 1, "
        "dismissed_occurrence INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, "
        "updated_at TEXT NOT NULL, read_at TEXT)"
    )
    draft_cols = {row[1] for row in conn.execute("PRAGMA table_info(drafts)")}
    for name in (
        "parent_order_id",
        "parent_perm_id",
        "take_profit_order_id",
        "take_profit_perm_id",
        "stop_loss_order_id",
        "stop_loss_perm_id",
    ):
        if name not in draft_cols:
            conn.execute(f"ALTER TABLE drafts ADD COLUMN {name} INTEGER")
    from ibkr_engine.trading.bracket import backfill_bracket_columns

    backfill_bracket_columns(conn)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_drafts_created ON drafts(created_at DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_obs_exec_time ON observed_executions(exec_time DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_obs_exec_symbol ON observed_executions(symbol)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_fill_notices_active ON fill_notices(cleared_at, created_at DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_alarm_notices_active ON alarm_notices(active, updated_at DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_manual_pairings_close ON manual_lot_pairings(close_exec_id)")
    exec_cols = {row[1] for row in conn.execute("PRAGMA table_info(observed_executions)")}
    if "split_factor" not in exec_cols:
        conn.execute("ALTER TABLE observed_executions ADD COLUMN split_factor REAL NOT NULL DEFAULT 1.0")
    if "fx_rate_to_base" not in exec_cols:
        conn.execute("ALTER TABLE observed_executions ADD COLUMN fx_rate_to_base REAL NOT NULL DEFAULT 1.0")
    if "trade_date" not in exec_cols:
        conn.execute("ALTER TABLE observed_executions ADD COLUMN trade_date TEXT NOT NULL DEFAULT ''")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS exec_trader_assignments ("
        "exec_id TEXT PRIMARY KEY, trader_id TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS trader_settlements ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, trader_id TEXT NOT NULL, settle_date TEXT NOT NULL, "
        "amount_usd REAL NOT NULL, note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS flex_borrow_fees ("
        "fee_key TEXT PRIMARY KEY, value_date TEXT NOT NULL, symbol TEXT NOT NULL, "
        "con_id INTEGER NOT NULL DEFAULT 0, quantity REAL NOT NULL DEFAULT 0, "
        "price REAL NOT NULL DEFAULT 0, fee_usd REAL NOT NULL DEFAULT 0, "
        "fee_rate REAL NOT NULL DEFAULT 0, currency TEXT NOT NULL DEFAULT 'USD')"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_borrow_fees_date ON flex_borrow_fees(value_date, symbol)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS flex_splits ("
        "split_key TEXT PRIMARY KEY, symbol TEXT NOT NULL, effective_at TEXT NOT NULL, ratio REAL NOT NULL)"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_settlements_trader ON trader_settlements(trader_id, settle_date DESC)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS order_change_log ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, perm_id INTEGER NOT NULL DEFAULT 0, "
        "client_id INTEGER NOT NULL DEFAULT 0, ib_order_id INTEGER NOT NULL DEFAULT 0, "
        "draft_id TEXT NOT NULL DEFAULT '', symbol TEXT NOT NULL DEFAULT '', contract_desc TEXT NOT NULL DEFAULT '', "
        "event_type TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'ib', field TEXT NOT NULL DEFAULT '', "
        "old_value TEXT NOT NULL DEFAULT '', new_value TEXT NOT NULL DEFAULT '', detail_json TEXT NOT NULL DEFAULT '{}')"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ocl_perm ON order_change_log(perm_id, at DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ocl_order ON order_change_log(ib_order_id, at DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ocl_draft ON order_change_log(draft_id, at DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ocl_event_id ON order_change_log(event_type, id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_submit_oid_at ON submit_log(ib_order_id, at DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_submit_draft_at ON submit_log(draft_id, at DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_submit_action_oid ON submit_log(action, ib_order_id)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS ai_sessions ("
        "session_id TEXT PRIMARY KEY, provider TEXT NOT NULL, title TEXT NOT NULL DEFAULT '', "
        "summary TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS ai_messages ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, role TEXT NOT NULL, "
        "provider TEXT NOT NULL DEFAULT '', content TEXT NOT NULL, attachments_meta TEXT NOT NULL DEFAULT '[]', "
        "tools_json TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL, "
        "FOREIGN KEY (session_id) REFERENCES ai_sessions(session_id) ON DELETE CASCADE)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS ai_tool_audit ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, session_id TEXT NOT NULL DEFAULT '', "
        "provider TEXT NOT NULL, tool_name TEXT NOT NULL, ok INTEGER NOT NULL DEFAULT 1, "
        "args_summary TEXT NOT NULL DEFAULT '', result_summary TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ai_messages_session ON ai_messages(session_id, id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ai_audit_created ON ai_tool_audit(created_at DESC)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS bookkeeping_people ("
        "id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL DEFAULT '', "
        "active INTEGER NOT NULL DEFAULT 1, is_default INTEGER NOT NULL DEFAULT 0, "
        "row_version INTEGER NOT NULL DEFAULT 1, sort_order INTEGER NOT NULL DEFAULT 100, "
        "created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    people_cols = {row[1] for row in conn.execute("PRAGMA table_info(bookkeeping_people)")}
    if "is_default" not in people_cols:
        conn.execute("ALTER TABLE bookkeeping_people ADD COLUMN is_default INTEGER NOT NULL DEFAULT 0")
    if "row_version" not in people_cols:
        conn.execute("ALTER TABLE bookkeeping_people ADD COLUMN row_version INTEGER NOT NULL DEFAULT 1")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_bk_people_default ON bookkeeping_people(is_default) WHERE is_default = 1")

    conn.execute(
        "CREATE TABLE IF NOT EXISTS bookkeeping_entries ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, entry_date TEXT NOT NULL, kind TEXT NOT NULL, "
        "category TEXT NOT NULL DEFAULT '', person_id TEXT NOT NULL DEFAULT '', "
        "symbol TEXT NOT NULL DEFAULT '', currency TEXT NOT NULL DEFAULT 'USD', "
        "fx_rate REAL NOT NULL DEFAULT 1.0, raw_amount REAL NOT NULL DEFAULT 0, "
        "amount_usd REAL NOT NULL, note TEXT NOT NULL DEFAULT '', "
        "legacy_settlement_id INTEGER, idempotency_key TEXT NOT NULL DEFAULT '', "
        "superseded_by_key TEXT NOT NULL DEFAULT '', needs_review INTEGER NOT NULL DEFAULT 0, "
        "row_version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    entry_cols = {row[1] for row in conn.execute("PRAGMA table_info(bookkeeping_entries)")}
    for name, decl in (
        ("legacy_settlement_id", "INTEGER"),
        ("idempotency_key", "TEXT NOT NULL DEFAULT ''"),
        ("superseded_by_key", "TEXT NOT NULL DEFAULT ''"),
        ("needs_review", "INTEGER NOT NULL DEFAULT 0"),
        ("row_version", "INTEGER NOT NULL DEFAULT 1"),
    ):
        if name not in entry_cols:
            conn.execute(f"ALTER TABLE bookkeeping_entries ADD COLUMN {name} {decl}")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_bk_entries_date ON bookkeeping_entries(entry_date DESC, id DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_bk_entries_person ON bookkeeping_entries(person_id)")
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_bk_legacy_settle ON bookkeeping_entries(legacy_settlement_id) WHERE legacy_settlement_id IS NOT NULL"
    )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_bk_idemp ON bookkeeping_entries(idempotency_key) WHERE idempotency_key != ''"
    )

    bf_cols = {row[1] for row in conn.execute("PRAGMA table_info(flex_borrow_fees)")}
    if "account_masked" not in bf_cols:
        conn.execute("ALTER TABLE flex_borrow_fees ADD COLUMN account_masked TEXT NOT NULL DEFAULT ''")

    conn.execute(
        "CREATE TABLE IF NOT EXISTS ledger_owner_assignments ("
        "target_kind TEXT NOT NULL, target_id TEXT NOT NULL, owner_id TEXT NOT NULL, "
        "updated_at TEXT NOT NULL, row_version INTEGER NOT NULL DEFAULT 1, PRIMARY KEY (target_kind, target_id))"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ledger_assign_owner ON ledger_owner_assignments(owner_id)")
    conn.execute(
        "INSERT OR IGNORE INTO ledger_owner_assignments(target_kind, target_id, owner_id, updated_at, row_version) "
        "SELECT 'exec', exec_id, trader_id, updated_at, 1 FROM exec_trader_assignments"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS owner_default_history ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, effective_from_ts TEXT NOT NULL, rule_kind TEXT NOT NULL, "
        "rule_key TEXT NOT NULL DEFAULT '', owner_id TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_owner_def_hist ON owner_default_history(rule_kind, rule_key, effective_from_ts DESC, id DESC)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS owner_migration_log ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, batch_id TEXT NOT NULL, migrated_at TEXT NOT NULL, "
        "table_name TEXT NOT NULL, record_key TEXT NOT NULL, prev_owner_id TEXT NOT NULL DEFAULT '', "
        "next_owner_id TEXT NOT NULL DEFAULT '', post_row_version INTEGER NOT NULL DEFAULT 1, snapshot_json TEXT NOT NULL DEFAULT '{}')"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS flex_dividends ("
        "div_key TEXT PRIMARY KEY, action_id TEXT NOT NULL DEFAULT '', pay_date TEXT NOT NULL, "
        "ex_date TEXT NOT NULL DEFAULT '', report_date TEXT NOT NULL DEFAULT '', symbol TEXT NOT NULL, "
        "con_id INTEGER NOT NULL DEFAULT 0, tx_type TEXT NOT NULL DEFAULT 'dividend', "
        "category_zh TEXT NOT NULL DEFAULT '股息分红', description TEXT NOT NULL DEFAULT '', "
        "account_masked TEXT NOT NULL DEFAULT '', currency TEXT NOT NULL DEFAULT 'USD', fx_rate REAL, "
        "raw_amount REAL NOT NULL, amount_usd REAL NOT NULL, level_of_detail TEXT NOT NULL DEFAULT 'DETAIL', "
        "pending_reconcile INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT 'flex', updated_at TEXT NOT NULL DEFAULT '')"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_flex_div_date ON flex_dividends(pay_date DESC, symbol)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_flex_div_acct_sym ON flex_dividends(account_masked, symbol, pay_date)")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_bk_superseded ON bookkeeping_entries(superseded_by_key) "
        "WHERE superseded_by_key != ''"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_bk_kind_sym ON bookkeeping_entries(kind, symbol, entry_date)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS flex_interest_vouchers ("
        "interest_key TEXT PRIMARY KEY, from_date TEXT NOT NULL, to_date TEXT NOT NULL, post_date TEXT NOT NULL, "
        "account_masked TEXT NOT NULL DEFAULT '', currency TEXT NOT NULL DEFAULT 'USD', "
        "interest_accrued REAL NOT NULL DEFAULT 0, accrual_reversal REAL NOT NULL DEFAULT 0, "
        "ending_balance REAL NOT NULL DEFAULT 0, amount_usd REAL NOT NULL, "
        "is_period_accrual INTEGER NOT NULL DEFAULT 1, pending_reconcile INTEGER NOT NULL DEFAULT 0, "
        "superseded INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL DEFAULT '')"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_flex_int_lookup ON flex_interest_vouchers("
        "account_masked, currency, superseded, is_period_accrual, from_date, to_date)"
    )
    int_cols = {r[1] for r in conn.execute("PRAGMA table_info(flex_interest_vouchers)")}
    for col, ddl in (  # source: accrual=每日计提（只留底），cash=真实扣款或入账
        ("source", "TEXT NOT NULL DEFAULT 'accrual'"),
        ("description", "TEXT NOT NULL DEFAULT ''"),
        ("fx_rate", "REAL"),
        ("raw_amount", "REAL NOT NULL DEFAULT 0"),
    ):
        if col not in int_cols:
            conn.execute(f"ALTER TABLE flex_interest_vouchers ADD COLUMN {col} {ddl}")


def init_db(path: Path) -> SerializedConnection:
    conn = connect(path)
    created = is_new_db(conn)
    conn.executescript(SCHEMA)
    _migrate(conn)
    if created:
        mark_new_db(conn)
    conn.commit()
    return conn


_TX_LOCAL = threading.local()


@contextmanager
def transaction(conn: sqlite3.Connection | SerializedConnection) -> Iterator[sqlite3.Connection | SerializedConnection]:
    lock = getattr(conn, "lock", None)
    if lock is not None:
        lock.acquire()
    raw_conn = getattr(conn, "_conn", conn)
    depths: dict[int, int] | None = getattr(_TX_LOCAL, "depths", None)
    if depths is None:
        depths = {}
        _TX_LOCAL.depths = depths
    conn_key = id(raw_conn)
    depth = int(depths.get(conn_key, 0))
    sp_name = f"tx_sp_{depth}" if depth > 0 else ""
    depths[conn_key] = depth + 1
    try:
        if depth > 0:
            conn.execute(f"SAVEPOINT {sp_name}")
        else:
            if not getattr(raw_conn, "in_transaction", False):
                conn.execute("BEGIN IMMEDIATE")
        yield conn
        if depth > 0:
            conn.execute(f"RELEASE SAVEPOINT {sp_name}")
        else:
            conn.commit()
    except Exception:
        if depth > 0:
            try:
                conn.execute(f"ROLLBACK TO SAVEPOINT {sp_name}")
                conn.execute(f"RELEASE SAVEPOINT {sp_name}")
            except Exception:
                pass
        else:
            conn.rollback()
        raise
    finally:
        if depth <= 0:
            depths.pop(conn_key, None)
        else:
            depths[conn_key] = depth
        if lock is not None:
            lock.release()


def dumps(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True)


def loads(raw: str | None) -> dict:
    if not raw:
        return {}
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}
