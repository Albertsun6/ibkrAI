"""桌面版核对本机 TWS 或 IB Gateway 的单一账户，并隔离每次连接的交易授权。"""

from __future__ import annotations

import hashlib
import logging
import re
import secrets
import threading
from typing import Any

from ibkr_engine.constants import (
    FORBIDDEN_SUBMIT_METHODS, PORT_GATEWAY_LIVE, PORT_GATEWAY_PAPER, PORT_TWS_LIVE, PORT_TWS_PAPER,
)
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.ib.safe_client import OrderSubmitForbidden
from ibkr_engine.ib.readonly import apply_readonly_capability, parse_ib_error
from ibkr_engine.models import mask_account


_PORTS = {
    ("paper", "tws"): PORT_TWS_PAPER,
    ("paper", "ibgateway"): PORT_GATEWAY_PAPER,
    ("live", "tws"): PORT_TWS_LIVE,
    ("live", "ibgateway"): PORT_GATEWAY_LIVE,
}


def account_profile(accounts: str, mode: str) -> tuple[str, str]:
    # IBKR 的独立账户使用 U 系列，Paper 使用 DU 系列。省略模式、未知类别或多账户均不绑定。
    patterns = {"paper": r"DU[A-Z]*[0-9]+", "live": r"U[A-Z]?[0-9]+"}
    if not isinstance(mode, str) or mode not in patterns:
        raise ValueError("请选择模拟盘或实盘。")
    identifiers = [v.strip() for v in accounts.split(",") if v.strip()] if isinstance(accounts, str) else []
    if len(identifiers) != 1 or not re.fullmatch(patterns[mode], identifiers[0]):
        raise ValueError("需要一个与所选模式一致的独立账户。请核对终端登录模式和账户列表。")
    account = identifiers[0]
    identity = hashlib.sha256(f"ibkr:{mode}:{account}".encode("ascii")).hexdigest()
    return account, identity


def paper_profile(accounts: str) -> tuple[str, str]:
    return account_profile(accounts, "paper")


def validate_connection(port: int, mode: str, terminal: str) -> None:
    default = _PORTS.get((mode, terminal)) if isinstance(mode, str) and isinstance(terminal, str) else None
    if default is None:
        raise ValueError("请选择有效的账户模式和终端。")
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError(f"无效的套接字端口。当前组合默认使用 {default}。")
    if port in _PORTS.values() and port != default:
        raise ValueError(f"所选端口对应其他模式或终端。当前组合默认使用 {default}。")


class _Discovery:
    """只保存确认所需的计数和账户标识，连接结束时释放。"""

    def __init__(self, mode: str = "paper") -> None:
        self.mode = mode
        self.done = threading.Event()
        self.account = ""
        self.identity = ""
        self.handshake = False
        self.requested = False
        self.positions: set[int] = set()
        self.failure = ""
        self.client: Any = None

    def _fail(self, reason: str) -> None:
        self.failure = reason
        self.done.set()

    def nextValidId(self, orderId: int) -> None:
        self.handshake = True
        self._request_positions()

    def managedAccounts(self, accountsList: str) -> None:
        try:
            account, identity = account_profile(accountsList, self.mode)
        except ValueError as exc:
            self._fail(str(exc))
            return
        if self.account and self.account != account:
            self._fail("连接过程中账户发生变化。")
            return
        self.account, self.identity = account, identity
        self._request_positions()

    def _request_positions(self) -> None:
        if self.handshake and self.account and not self.requested and not self.done.is_set():
            self.requested = True
            self.client.reqPositions()

    def position(self, account, contract, pos, avgCost) -> None:
        if not self.requested or self.done.is_set():
            return
        if account != self.account:
            self._fail("收到其他账户的持仓，已终止连接。")
        elif pos:
            self.positions.add(contract.conId)
        else:
            self.positions.discard(contract.conId)

    def positionEnd(self) -> None:
        if self.requested:
            self.done.set()

    def error(self, *args, **kwargs) -> None:
        _, code, _ = parse_ib_error(*args, **kwargs)
        if code in {326, 502, 503, 504, 1100, 1300}:
            self._fail(f"IBKR 连接失败（{code}）。请检查终端和 API 设置。")

    def connectionClosed(self) -> None:
        if not self.done.is_set():
            self._fail("终端在持仓同步完成前关闭了连接。")

    def __getattr__(self, name):
        # SDK 同时分发 protobuf 原文和解码后的回调。舍弃其余回调，避免默认日志记录账户资料。
        if name.startswith("_"):
            raise AttributeError(name)
        return _ignore


def _ignore(*args, **kwargs) -> None:
    pass


def discover_account(port: int, mode: str = "paper", terminal: str = "tws") -> dict:
    """短时只读握手。返回脱敏账户与持仓数量，关闭套接字，不改变当前业务连接。"""
    validate_connection(port, mode, terminal)
    from ibapi.client import EClient

    discovery = _Discovery(mode)
    client = EClient(discovery)
    discovery.client = client
    apply_readonly_capability(client)

    def run() -> None:
        try:
            client.connect("127.0.0.1", port, 100000 + secrets.randbelow(1000000))
            if not discovery.done.is_set() and client.isConnected():
                client.run()
        except Exception:
            discovery._fail("无法完成 IBKR 终端握手。")
        finally:
            discovery.connectionClosed()
            client.disconnect()

    worker = threading.Thread(target=run, name="desktop-tws-discovery", daemon=True)
    worker.start()
    try:
        if not discovery.done.wait(12):
            raise TimeoutError("握手或持仓同步超时。请检查终端授权弹窗与端口。")
        if discovery.failure:
            raise ConnectionError(discovery.failure)
        return {
            "mode": mode,
            "terminal": terminal,
            "profile_id": discovery.identity,
            "masked_account": mask_account(discovery.account),
            "position_count": len(discovery.positions),
        }
    finally:
        discovery.done.set()
        client.disconnect()
        worker.join(timeout=2)


def discover_paper(port: int) -> dict:
    result = discover_account(port, "paper", "tws")
    return {key: result[key] for key in ("profile_id", "masked_account", "position_count")}


class _BoundCallbacks:
    """一个套接字的一次握手。验证前仅接收握手消息，旧连接永远不能复活。"""

    def __init__(self, broker, raw):
        self.broker = broker
        self.session_id = secrets.token_urlsafe(24)
        self.raw = raw
        self.account = ""
        self.order_id: int | None = None
        self.positions_complete = False
        self.orders_complete = False
        self.trading_authorized = False
        self.ready = False
        self.closed = False
        self.finished = threading.Event()
        self.lock = threading.RLock()

    def retire(self, reason: str = "") -> None:
        with self.lock:
            if self.closed:
                return
            self.closed = True
            self._set_trading_locked(False)
            self.ready = False
            if self.broker._gate is self:
                self.broker.binding_error = reason
                self.broker._on_socket_dead()
            self.finished.set()

    def _reject(self) -> None:
        self.retire("终端返回的账户与当前档案不符，已断开连接。请重新核对账户。")
        self.raw.disconnect()

    def _activate(self) -> None:
        if self.closed or self.ready or not self.account or self.order_id is None:
            return
        self.ready = True
        self.raw.managedAccounts(self.account)
        self.raw.nextValidId(self.order_id)
        if self.broker._wanted_contracts:
            self.broker.subscribe(self.broker._wanted_contracts)
        self.finished.set()

    def managedAccounts(self, accountsList) -> None:
        with self.lock:
            if self.closed:
                return
            try:
                account, identity = account_profile(accountsList, self.broker.cfg.account_mode)
            except ValueError:
                self._reject()
                return
            if identity != self.broker.profile_id:
                self._reject()
                return
            self.account = account
            self._activate()

    def nextValidId(self, orderId) -> None:
        with self.lock:
            if self.closed:
                return
            self.order_id = int(orderId)
            if self.ready:
                self.broker.note_next_valid_id(self.order_id)
            else:
                self._activate()

    def error(self, *args, **kwargs) -> None:
        _, code, _ = parse_ib_error(*args, **kwargs)
        with self.lock:
            if self.closed:
                return
            if code in {326, 502, 503, 504, 1100, 1101, 1102, 1300, 2110}:
                self.retire()
                self.raw.disconnect()
            elif self.ready:
                self.raw.error(*args, **kwargs)

    def connectionClosed(self) -> None:
        self.retire()

    @property
    def reconciled(self) -> bool:
        with self.lock:
            return self.ready and not self.closed and self.positions_complete and self.orders_complete

    def positionEnd(self) -> None:
        with self.lock:
            if self.ready and not self.closed:
                self.raw.positionEnd()
                self.positions_complete = True

    def openOrderEnd(self) -> None:
        with self.lock:
            if self.ready and not self.closed:
                self.raw.openOrderEnd()
                self.orders_complete = True

    def _set_trading_locked(self, allowed: bool) -> None:
        if self.trading_authorized == allowed:
            return
        self.trading_authorized = allowed
        callback = self.broker.on_trading_change
        if callback is not None and self.broker._gate is self:
            try:
                callback(allowed)
            except Exception as exc:
                # 无论 UI 标志同步是否成功，物理连接都回落为只读。
                logging.getLogger(__name__).error("桌面交易状态同步失败（%s）", type(exc).__name__)
                if allowed:
                    self._set_trading_locked(False)
                    raise ValueError("交易状态同步失败，本次连接保持只读。") from None

    def protect_order_method(self, method, name=""):
        def checked(*args, **kwargs):
            with self.lock:
                if not self.reconciled:
                    raise OrderSubmitForbidden("desktop-reconcile")
                if not self.trading_authorized:
                    raise OrderSubmitForbidden("desktop-session")
                if name in {"placeOrder", "place_order"}:
                    order = args[2] if len(args) > 2 else kwargs.get("order")
                    if order is None or getattr(order, "account", "") not in ("", self.account):
                        raise OrderSubmitForbidden("desktop-order-account")
                    order.account = self.account
                return method(*args, **kwargs)

        return checked

    def __getattr__(self, name):
        # 仅转发适配层实际实现的业务回调，忽略 SDK 的原始 protobuf 日志回调。
        if name.startswith("_"):
            raise AttributeError(name)
        if name not in vars(type(self.raw)):
            return _ignore
        method = getattr(self.raw, name)

        def dispatch(*args, **kwargs):
            with self.lock:
                if not self.ready or self.closed:
                    return
                # 账户字段来自 TWS 的不同回调。分账段后缀由原引擎处理。
                account = _callback_account(name, args)
                if account is not None and account not in (self.account, self.account + "-C", self.account + "-F"):
                    self._reject()
                    return
                return method(*args, **kwargs)

        setattr(self, name, dispatch)
        return dispatch


def _callback_account(name, args):
    if name == "position":
        return args[0] or ""
    if name == "accountSummary":
        return args[1] or ""
    if name in {"updateAccountValue", "updatePortfolio"}:
        return args[-1] or ""
    if name in {"completedOrder", "openOrder"}:
        return getattr(args[-2], "account", "") or ""
    if name == "execDetails":
        return getattr(args[-1], "acctNumber", "") or ""
    return None


class OfflinePaperBroker(IbapiBroker):
    """供本地页面读取缓存；没有套接字，也没有成交或模拟持仓生成器。"""

    reconciled = False
    session_trading_enabled = False
    trading_session_id = ""

    def connect(self):
        return self.readonly_status()


class DesktopAccountBroker(IbapiBroker):
    def __init__(self, cfg, profile_id: str):
        if not re.fullmatch(r"[0-9a-f]{64}", profile_id):
            raise ValueError("缺少已绑定的账户档案。")
        validate_connection(cfg.ib_port, cfg.account_mode, cfg.ib_terminal)
        if cfg.ib_host != "127.0.0.1":
            raise ValueError("桌面版只允许连接本机终端。")
        super().__init__(cfg)
        self.profile_id = profile_id
        self.binding_error = ""
        self.on_trading_change = None
        self._gate: _BoundCallbacks | None = None
        self._lifecycle = threading.RLock()
        self._wanted_contracts = []

    @property
    def reconciled(self) -> bool:
        gate = self._gate
        return gate is not None and gate.reconciled

    @property
    def session_trading_enabled(self) -> bool:
        gate = self._gate
        if gate is None:
            return False
        with gate.lock:
            return gate.reconciled and gate.trading_authorized

    @property
    def trading_session_id(self) -> str:
        gate = self._gate
        if gate is None:
            return ""
        with gate.lock:
            return gate.session_id if gate.reconciled else ""

    def enable_session_trading(self, expected_session_id: str) -> None:
        gate = self._gate
        if gate is not None:
            with gate.lock:
                if self._gate is gate and gate.reconciled and gate.session_id == expected_session_id:
                    gate._set_trading_locked(True)
                    return
        raise ValueError("本次对账尚未完成或连接已经更换。请刷新后重新确认。")

    def disable_session_trading(self) -> None:
        gate = self._gate
        if gate is not None:
            with gate.lock:
                # 弃用此前页面取到的启用凭证，包括仍在等待备份结束的请求。
                gate.session_id = secrets.token_urlsafe(24)
                gate._set_trading_locked(False)

    def connect(self):
        with self._lifecycle:
            if self.binding_error:
                raise ConnectionError(self.binding_error)
            if self.is_connected():
                return self.readonly_status()
            if self.freeze_detector.should_skip_connect():
                raise ConnectionError("IBKR 终端握手超时，正在等待重连。")
            self.disconnect()
            self._prepare_connect()
            self._raw_session = None
            self._session = super()._make_session()
            raw = self._raw_session
            gate = self._gate = _BoundCallbacks(self, raw)
            raw.wrapper = gate
            # 提交入口会解开白名单包装。对这条真实会话的写方法也检查同一代握手。
            for name in FORBIDDEN_SUBMIT_METHODS:
                method = getattr(raw, name, None)
                if callable(method):
                    setattr(raw, name, gate.protect_order_method(method, name))

            def run():
                try:
                    raw.connect(self.cfg.ib_host, self.cfg.ib_port, self.cfg.ib_client_id)
                    if not gate.closed and raw.isConnected():
                        raw.run()
                except Exception as exc:
                    logging.getLogger(__name__).warning("IBKR 桌面连接结束（%s）", type(exc).__name__)
                finally:
                    gate.retire()
                    raw.disconnect()

            self._thread = threading.Thread(target=run, name="desktop-broker", daemon=True)
            self._thread.start()
        completed = gate.finished.wait(15)
        if not completed or not gate.ready:
            gate.retire()
            raw.disconnect()
            if not completed:
                self._note_connect_timeout()
            raise ConnectionError(self.binding_error or "未能完成 IBKR 账户核验。")
        return self.readonly_status()

    def subscribe(self, contracts, now=None) -> None:
        # 上游会按连接清空请求编号。重新核对同一账户后，使用新编号恢复使用者的订阅。
        self._wanted_contracts = list(contracts)
        super().subscribe(self._wanted_contracts, now=now)

    def _send(self, method, *args, **kwargs):
        gate = self._gate
        if gate is None:
            return False
        with gate.lock:
            if not gate.ready or gate.closed:
                return False
            return super()._send(method, *args, **kwargs)

    def disconnect(self) -> None:
        with self._lifecycle:
            gate = self._gate
            if gate is not None:
                gate.retire()
                gate.raw.disconnect()


class DesktopPaperBroker(DesktopAccountBroker):
    """旧模拟盘入口始终仅接受本机 TWS Paper。"""

    def __init__(self, cfg, profile_id: str):
        if cfg.account_mode != "paper" or cfg.ib_terminal != "tws":
            raise ValueError("当前入口仅支持 TWS 模拟盘。")
        super().__init__(cfg, profile_id)
