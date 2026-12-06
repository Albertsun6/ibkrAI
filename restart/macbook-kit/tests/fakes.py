"""测试用假对象：假 IB Gateway 连接、假 Telegram、假 osascript。"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any


class FakeIB:
    """模拟 ib_async.IB 的最小接口。accounts 可以在测试中途改（模拟下单前账户变了）。"""

    def __init__(self, accounts: list[str] | None = None, fill_price: float | None = 101.0) -> None:
        self.accounts = list(accounts if accounts is not None else ["DU1234567"])
        self.connected_to: tuple[str, int, int] | None = None
        self.disconnected = False
        self.placed: list[tuple[Any, Any]] = []
        self.cancelled: list[Any] = []
        self.global_cancel = 0
        self.fill_price = fill_price
        self._open = [SimpleNamespace(order=SimpleNamespace(orderId=41))]

    def connect(self, host, port, clientId=0, timeout=0, readonly=False):  # noqa: N803
        self.connected_to = (host, port, clientId)

    def managedAccounts(self):  # noqa: N802
        return list(self.accounts)

    def disconnect(self):
        self.disconnected = True

    def qualifyContracts(self, *contracts):  # noqa: N802
        return list(contracts)

    def placeOrder(self, contract, order):  # noqa: N802
        self.placed.append((contract, order))
        order.orderId = 100 + len(self.placed)
        fills = []
        if self.fill_price is not None:
            fills = [SimpleNamespace(execution=SimpleNamespace(price=self.fill_price))]
        return SimpleNamespace(order=order, fills=fills)

    def sleep(self, _s):
        return None

    def openTrades(self):  # noqa: N802
        return list(self._open)

    def cancelOrder(self, order):  # noqa: N802
        self.cancelled.append(order)

    def reqGlobalCancel(self):  # noqa: N802
        self.global_cancel += 1

    def positions(self, account=""):
        return []


class FakeTelegram:
    """假的 Telegram HTTP 传输层：记录每次调用，按需返回或抛错。"""

    def __init__(self, fail: bool = False, updates: list[dict] | None = None) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.fail = fail
        self.updates = updates or []
        self.next_id = 500

    def __call__(self, url: str, payload: dict, timeout: float) -> dict:
        method = url.rsplit("/", 1)[-1]
        self.calls.append((method, dict(payload)))
        if self.fail:
            raise OSError("network down (fake)")
        if method == "sendMessage":
            self.next_id += 1
            return {"ok": True, "result": {"message_id": self.next_id, "chat": {"id": payload.get("chat_id")}, "text": payload.get("text")}}
        if method == "getUpdates":
            ups, self.updates = self.updates, []
            return {"ok": True, "result": ups}
        return {"ok": True, "result": True}

    def sent(self, method: str = "sendMessage") -> list[dict]:
        return [p for m, p in self.calls if m == method]


class FakeRunner:
    def __init__(self, rc: int = 0) -> None:
        self.calls: list[list[str]] = []
        self.rc = rc

    def __call__(self, args: list[str]) -> int:
        self.calls.append(list(args))
        return self.rc
