"""对着本机只读 Gateway 跑几分钟，只观察、不报单、不绑定。

不要在引擎进程里当运行时探针用。峰哥在已经打开 Read-Only API 的
MacBook 上跑：bash scripts/verify-readonly.sh --host 127.0.0.1 --port 4001
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from collections import Counter
from typing import Any

from ibkr_engine.constants import (
    ACCOUNT_SUMMARY_TAGS,
    ALLOWED_ECLIENT_METHODS,
    MKT_DATA_FROZEN,
    WRITE_ACCESS_METHODS,
)
from ibkr_engine.ib.allowlist import assert_allowed
from ibkr_engine.ib.readonly import parse_ib_error

BIND_NAMES = frozenset(WRITE_ACCESS_METHODS) | {
    "reqCompletedOrders",
    "req_completed_orders",
}


def build_report(
    *,
    host: str,
    port: int,
    minutes: float,
    client_id: int,
    counts: dict[str, int],
    errors: list[dict[str, Any]],
    saw_open_orders: bool,
    saw_executions: bool,
    all_open_orders_321: bool,
    executions_321: bool,
) -> dict[str, Any]:
    codes = Counter(int(e.get("code") or 0) for e in errors)
    return {
        "host": host,
        "port": port,
        "minutes": minutes,
        "client_id": client_id,
        "per_method_counts": dict(counts),
        "error_counts": {str(k): v for k, v in sorted(codes.items()) if k},
        "saw_322": bool(codes.get(322)),
        "saw_100": bool(codes.get(100)),
        "saw_1100": bool(codes.get(1100)),
        "saw_1101": bool(codes.get(1101)),
        "saw_1102": bool(codes.get(1102)),
        "reqAllOpenOrders": {
            "sent": int(counts.get("reqAllOpenOrders") or 0),
            "got_data": saw_open_orders,
            "error_321": all_open_orders_321,
        },
        "reqExecutions": {
            "sent": int(counts.get("reqExecutions") or 0),
            "got_data": saw_executions,
            "error_321": executions_321,
        },
        "errors": errors[-50:],
    }


def format_report(report: dict[str, Any]) -> str:
    return json.dumps(report, ensure_ascii=False, indent=2)


class VerifySession:
    def __init__(self) -> None:
        from ibapi.client import EClient
        from ibapi.wrapper import EWrapper

        outer = self

        class _Sess(EWrapper, EClient):
            def __init__(self) -> None:
                EClient.__init__(self, self)

            def nextValidId(self, orderId: int) -> None:  # noqa: N802
                outer.connected = True

            def currentTime(self, time_) -> None:  # noqa: N802
                outer.last_time = time_

            def openOrder(self, *args: Any, **kwargs: Any) -> None:  # noqa: N802
                outer.saw_open_orders = True

            def openOrderEnd(self) -> None:  # noqa: N802
                outer.saw_open_orders_end = True

            def execDetails(self, *args: Any, **kwargs: Any) -> None:  # noqa: N802
                outer.saw_executions = True

            def error(self, *args: Any, **kwargs: Any) -> None:
                req_id, code, message = parse_ib_error(*args, **kwargs)
                rec = {"req_id": req_id, "code": code, "message": message}
                outer.errors.append(rec)
                if code == 321:
                    text = message or ""
                    if outer._last_method == "reqAllOpenOrders":
                        outer.all_open_orders_321 = True
                    if outer._last_method == "reqExecutions":
                        outer.executions_321 = True
                    rec["around"] = outer._last_method
                    rec["note"] = text

        self._raw = _Sess()
        self.connected = False
        self.last_time = 0
        self.saw_open_orders = False
        self.saw_open_orders_end = False
        self.saw_executions = False
        self.all_open_orders_321 = False
        self.executions_321 = False
        self.errors: list[dict[str, Any]] = []
        self.counts: Counter[str] = Counter()
        self._last_method = ""

    def send(self, method: str, *args: Any) -> None:
        if method in BIND_NAMES:
            raise RuntimeError(f"verify-readonly 禁止调用 {method}")
        assert_allowed(method)
        self._last_method = method
        self.counts[method] += 1
        getattr(self._raw, method)(*args)

    def connect(self, host: str, port: int, client_id: int) -> None:
        self.send("connect", host, port, client_id)

    def disconnect(self) -> None:
        try:
            self.send("disconnect")
        except Exception:
            try:
                self._raw.disconnect()
            except Exception:
                pass

    def start_loop(self) -> threading.Thread:
        t = threading.Thread(target=self._raw.run, name="verify-readonly-ib", daemon=True)
        t.start()
        return t


def _execution_filter() -> Any:
    from ibapi.execution import ExecutionFilter

    return ExecutionFilter()


def _stock(symbol: str, con_id: int) -> Any:
    from ibapi.contract import Contract

    c = Contract()
    c.symbol = symbol
    c.conId = con_id
    c.secType = "STK"
    c.exchange = "SMART"
    c.currency = "USD"
    return c


def run_probe(
    host: str = "127.0.0.1",
    port: int = 4001,
    minutes: float = 5.0,
    client_id: int = 71,
    sleep_fn=time.sleep,
    now_fn=time.monotonic,
) -> dict[str, Any]:
    if client_id == 0:
        raise SystemExit("client_id 不能是 0")
    for name in BIND_NAMES:
        if name in ALLOWED_ECLIENT_METHODS:
            raise SystemExit(f"允许名单里不该有 {name}")

    sess = VerifySession()
    sess.connect(host, port, client_id)
    sess.start_loop()
    deadline = now_fn() + 15
    while now_fn() < deadline and not sess.connected:
        sleep_fn(0.05)
    if not sess.connected:
        sess.disconnect()
        raise SystemExit(f"连接 {host}:{port} 超时")

    req = 2000
    sess.send("reqMarketDataType", MKT_DATA_FROZEN)
    sess.send("reqPositions")
    sess.send("reqAccountSummary", req, "All", ACCOUNT_SUMMARY_TAGS)
    req += 1
    sess.send("reqMktData", req, _stock("AAPL", 265598), "", False, False, [])
    req += 1
    sess.send("reqMktData", req, _stock("SPY", 756733), "", False, False, [])
    sess.send("reqAllOpenOrders")
    req += 1
    sess.send("reqExecutions", req, _execution_filter())

    stop_at = now_fn() + max(1.0, float(minutes) * 60.0)
    last_hb = 0.0
    last_rec = now_fn()
    while now_fn() < stop_at:
        t = now_fn()
        if t - last_hb >= 30.0:
            sess.send("reqCurrentTime")
            last_hb = t
        if t - last_rec >= 300.0:
            sess.send("reqAllOpenOrders")
            req += 1
            sess.send("reqExecutions", req, _execution_filter())
            last_rec = t
        sleep_fn(1.0)

    try:
        sess.send("cancelPositions")
        sess.send("cancelAccountSummary", 2000)
        sess.send("cancelMktData", 2001)
        sess.send("cancelMktData", 2002)
    except Exception:
        pass
    sess.disconnect()

    return build_report(
        host=host,
        port=port,
        minutes=minutes,
        client_id=client_id,
        counts=dict(sess.counts),
        errors=list(sess.errors),
        saw_open_orders=sess.saw_open_orders or sess.saw_open_orders_end,
        saw_executions=sess.saw_executions,
        all_open_orders_321=sess.all_open_orders_321,
        executions_321=sess.executions_321,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="只读 Gateway 探针：不报单、不绑定")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=4001)
    parser.add_argument("--minutes", type=float, default=5)
    parser.add_argument("--client-id", type=int, default=71)
    args = parser.parse_args(argv)
    report = run_probe(args.host, args.port, args.minutes, args.client_id)
    print(format_report(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
