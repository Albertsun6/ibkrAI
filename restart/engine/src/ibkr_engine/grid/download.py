"""从本机 IB Gateway 只读下载 1 分钟 K 线（TRADES，常规时段）。

用法：python -m ibkr_engine.grid.download --symbols TSLA --days 5

- 单独的客户端编号，不碰合天在用的 71 / 72，也不用会绑定手工单的 0。
- 只调用只读允许名单里的方法；报单守卫照常装上。
- 与合天共用同一个 Gateway 的历史数据额度，所以默认每 11 秒才发一次。
- 可以随时中断：每一段取回就落库，重跑只补缺的交易日。
"""

from __future__ import annotations

import argparse
import sys
import threading
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path

from ibkr_engine.clock import ET, UTC
from ibkr_engine.grid.bars_store import (
    DEFAULT_DB,
    Bar,
    BarStore,
    et_day,
    expected_bars,
    session_close,
    sessions_between,
)

SAMPLES = ("TSLA", "NVDA", "AMD", "PLTR", "COIN")
RESERVED_CLIENT_IDS = frozenset({0, 71, 72, 81, 82})
# us_session 的休市表从 2025 年开始；再往前的 2024-12-25 不在表里。
CALENDAR_FLOOR = date(2024, 12, 26)
# 这些是连接状态通知，不对应某个请求的失败。
_INFO_CODES = frozenset({2104, 2106, 2107, 2108, 2119, 2158})


class HistoryError(RuntimeError):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(f"{code} {message}")
        self.code = code


class HistoryClient:
    """一次只发一个请求的只读历史数据客户端。"""

    def __init__(self, host: str, port: int, client_id: int) -> None:
        if client_id in RESERVED_CLIENT_IDS:
            raise ValueError(f"客户端编号 {client_id} 已被合天占用或有特殊含义")
        from ibapi.client import EClient
        from ibapi.wrapper import EWrapper

        from ibkr_engine.ib.allowlist import AllowlistedClient
        from ibkr_engine.ib.readonly import apply_readonly_capability, parse_ib_error
        from ibkr_engine.ib.safe_client import install_ibapi_guard

        install_ibapi_guard()
        outer = self

        class _App(EWrapper, EClient):
            def __init__(self) -> None:
                EClient.__init__(self, self)

            def nextValidId(self, orderId: int) -> None:  # noqa: N802
                outer._ready.set()

            def historicalData(self, reqId, bar) -> None:  # noqa: N802
                if reqId == outer._req:
                    outer._buf.append(
                        Bar(
                            int(bar.date),
                            float(bar.open),
                            float(bar.high),
                            float(bar.low),
                            float(bar.close),
                            float(bar.volume),
                            float(bar.wap),
                            int(bar.barCount),
                        )
                    )

            def historicalDataEnd(self, reqId, start, end) -> None:  # noqa: N802
                if reqId == outer._req:
                    outer._done.set()

            def error(self, *args, **kwargs) -> None:
                req_id, code, message = parse_ib_error(*args, **kwargs)
                if code in _INFO_CODES or code == 0:
                    return
                if req_id == outer._req or req_id == -1:
                    outer._error = (code, message)
                if req_id == outer._req or code in (326, 502, 504, 1100):
                    outer._done.set()

        self._ready = threading.Event()
        self._done = threading.Event()
        self._buf: list[Bar] = []
        self._error: tuple[int, str] | None = None
        self._req = 0
        self._addr = (host, port, client_id)
        app = _App()
        apply_readonly_capability(app)
        self._raw = app
        self.client = AllowlistedClient(app)

    def connect(self, timeout: float = 15.0) -> None:
        self.client.connect(*self._addr)
        threading.Thread(target=self._raw.run, name="grid-history", daemon=True).start()
        if not self._ready.wait(timeout):
            code, message = self._error or (504, "连接 Gateway 超时")
            self.disconnect()
            raise HistoryError(code, message)

    def disconnect(self) -> None:
        self.client.disconnect()

    def fetch(self, symbol: str, end: datetime, trading_days: int) -> list[Bar]:
        from ibapi.contract import Contract

        contract = Contract()
        contract.symbol = symbol
        contract.secType = "STK"
        contract.exchange = "SMART"
        contract.primaryExchange = "NASDAQ"
        contract.currency = "USD"
        return self.history(contract, end, f"{trading_days} D", "1 min", rth=True)

    def history(self, contract, end: datetime, duration: str, bar_size: str, *, rth: bool, timeout: float = 120.0) -> list[Bar]:
        self._req += 1
        self._buf = []
        self._error = None
        self._done.clear()
        self.client.reqHistoricalData(
            self._req,
            contract,
            end.astimezone(UTC).strftime("%Y%m%d-%H:%M:%S"),
            duration,
            bar_size,
            "TRADES",
            int(rth),
            2,
            False,
            [],
        )
        if not self._done.wait(timeout):
            self.client.cancelHistoricalData(self._req)
            raise HistoryError(-1, "等待历史数据超时")
        if self._error and not self._buf:
            raise HistoryError(*self._error)
        return self._buf


def missing_days(store: BarStore, symbol: str, start: date, end: date) -> list[date]:
    have = store.day_counts(symbol)
    return [d for d in sessions_between(start, end) if d not in have]


def last_closed_session(now: datetime) -> date:
    """最近一个已经收盘满 30 分钟的交易日。当天没收盘就不取，避免存进半天数据。"""
    day = now.astimezone(ET).date()
    for back in range(15):
        d = day - timedelta(days=back)
        if sessions_between(d, d) and now >= session_close(d) + timedelta(minutes=30):
            return d
    raise RuntimeError("找不到最近的交易日")


def covered_days(bars: list[Bar], asked: list[date]) -> list[date]:
    """这次请求能确认取完的交易日。

    最早那天可能从半截开始：根数不够又不是唯一一天时不算取完，留给下一段重取。
    """
    counts: dict[date, int] = {}
    for b in bars:
        d = et_day(b.ts)
        counts[d] = counts.get(d, 0) + 1
    if not counts:
        return []
    first = min(counts)
    if counts[first] < expected_bars(first) and first != asked[-1]:
        first += timedelta(days=1)
    return [d for d in asked if d >= first]


def download(
    store: BarStore,
    fetch: Callable[[str, datetime, int], list[Bar]],
    symbol: str,
    start: date,
    end: date,
    *,
    chunk: int = 20,
    interval: float = 11.0,
    max_retries: int = 5,
    sleep: Callable[[float], None] = time.sleep,
    log: Callable[[str], None] = print,
) -> int:
    """从最近往前补缺的交易日。返回写入的 K 线根数。"""
    total = 0
    failures = 0
    while todo := missing_days(store, symbol, start, end):
        last = todo[-1]
        window = sessions_between(start, last)[-chunk:]
        asked = [d for d in window if d in set(todo)]
        # 只要求从最早缺的那天开始，避免重取已经有的。
        span = len([d for d in window if d >= asked[0]])
        began = time.monotonic()
        try:
            bars = fetch(symbol, session_close(last), span)
        except HistoryError as exc:
            failures += 1
            if failures > max_retries or exc.code in (200, 326, 502, 504):
                raise
            wait = min(300.0, 30.0 * 2 ** (failures - 1))
            log(f"{symbol} {last} 失败（{exc}），{wait:.0f} 秒后重试 {failures}/{max_retries}")
            sleep(wait)
            continue
        failures = 0
        covered = covered_days(bars, asked)
        if not covered:
            raise HistoryError(-2, f"{symbol} {last} 没有返回请求范围内的数据")
        total += store.save(symbol, bars, covered)
        log(f"{symbol} {covered[0]}..{covered[-1]} {len(bars)} 根，用时 {time.monotonic() - began:.1f}s，还缺 {len(todo) - len(covered)} 天")
        sleep(max(0.0, interval - (time.monotonic() - began)))
    return total


def quality(store: BarStore, symbol: str, start: date, end: date) -> dict:
    """完整性与异常检查。跳空超过 25% 单列，用来发现没复权的拆股。"""
    days = store.load(symbol, start, end)
    sessions = sessions_between(start, end)
    short = [(d, len(days[d])) for d in sessions if d in days and len(days[d]) < expected_bars(d)]
    extra = [(d, len(b)) for d, b in days.items() if len(b) > expected_bars(d)]
    bad = sum(
        1
        for bars in days.values()
        for b in bars
        if not (0 < b.low <= min(b.open, b.close) and max(b.open, b.close) <= b.high)
    )
    gaps = []
    prev = None
    for d, bars in days.items():
        if prev and abs(bars[0].open / prev - 1) > 0.25:
            gaps.append((d, round(bars[0].open / prev - 1, 3)))
        prev = bars[-1].close
    return {
        "symbol": symbol,
        "bars": sum(len(b) for b in days.values()),
        "first": min(days, default=None),
        "last": max(days, default=None),
        "sessions": len(sessions),
        "missing": [d for d in sessions if d not in days],
        "short": short,
        "extra": extra,
        "bad_ohlc": bad,
        "gaps": gaps,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="只读下载 1 分钟 K 线")
    ap.add_argument("--symbols", nargs="+", default=list(SAMPLES))
    span = ap.add_mutually_exclusive_group()
    span.add_argument("--days", type=int, help="最近多少个交易日")
    span.add_argument("--years", type=float, default=2.0)
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=4001)
    ap.add_argument("--client-id", type=int, default=74)
    ap.add_argument("--chunk", type=int, default=20, help="每次请求多少个交易日")
    ap.add_argument("--interval", type=float, default=11.0, help="两次请求的最短间隔秒数")
    ap.add_argument("--check-only", action="store_true", help="只检查本地数据，不连 Gateway")
    args = ap.parse_args(argv)

    end = last_closed_session(datetime.now(UTC))
    if args.days:
        start = sessions_between(end - timedelta(days=args.days * 2 + 10), end)[-args.days]
    else:
        start = end - timedelta(days=round(365.25 * args.years))
    start = max(start, CALENDAR_FLOOR)

    store = BarStore(args.db)
    symbols = [s.upper() for s in args.symbols]
    try:
        if not args.check_only:
            client = HistoryClient(args.host, args.port, args.client_id)
            client.connect()
            try:
                for symbol in symbols:
                    download(store, client.fetch, symbol, start, end, chunk=args.chunk, interval=args.interval)
            finally:
                client.disconnect()
        ok = True
        for symbol in symbols:
            q = quality(store, symbol, start, end)
            ok = ok and not q["missing"] and not q["bad_ohlc"] and not q["extra"]
            print(
                f"{symbol}: {q['bars']} 根，{q['first']}..{q['last']}，交易日 {q['sessions']}，"
                f"缺 {len(q['missing'])} 天，根数偏少 {len(q['short'])} 天，根数偏多 {len(q['extra'])} 天，"
                f"价格错乱 {q['bad_ohlc']} 根，隔夜跳空超 25%：{[(str(d), g) for d, g in q['gaps']]}"
            )
            for label in ("missing", "short", "extra"):
                if q[label]:
                    print(f"  {label}: {[str(x) if isinstance(x, date) else (str(x[0]), x[1]) for x in q[label][:12]]}")
        return 0 if ok else 1
    finally:
        store.close()


if __name__ == "__main__":
    sys.exit(main())
