"""「测试连接」：只做一次握手，读到账户类型就断开。不订阅、不下单、不返回账号。

不复用 IbapiBroker.connect：它要等 15 秒，还带假死留证，会向 Gateway 进程发信号。
只连本机；协议版本压在 176 以内，消息都是纯文本，不需要 ibapi 的 protobuf 解码。
"""

from __future__ import annotations

import socket
import struct
import time
from typing import Any

from ibkr_engine.account_ledger import KIND_ZH, classify_accounts
from ibkr_engine.constants import LOCAL_HOSTS

_VERSIONS = "v100..176"
_MAX_FRAME = 1 << 20
_MSG_START_API = "71"
_MSG_ERROR = "4"
_MSG_MANAGED_ACCOUNTS = "15"


class _NotIb(Exception):
    pass


def _result(ok: bool, code: str, title: str, hint: str = "", account: str = "") -> dict[str, Any]:
    return {"ok": True, "passed": ok, "code": code, "title": title, "hint": hint, "account": account}


def _frame(text: str) -> bytes:
    raw = text.encode("ascii")
    return struct.pack("!I", len(raw)) + raw


def _recv_exact(sock: socket.socket, size: int, deadline: float) -> bytes:
    buf = b""
    while len(buf) < size:
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError
        sock.settimeout(left)
        chunk = sock.recv(size - len(buf))
        if not chunk:
            raise ConnectionResetError
        buf += chunk
    return buf


def _recv_fields(sock: socket.socket, deadline: float) -> list[str]:
    size = struct.unpack("!I", _recv_exact(sock, 4, deadline))[0]
    if not 0 < size <= _MAX_FRAME:
        raise _NotIb
    return _recv_exact(sock, size, deadline).decode("utf-8", "replace").split("\0")


def probe_gateway(host: str, port: int, client_id: int, *, mode: str, timeout: float = 6.0) -> dict[str, Any]:
    if host not in LOCAL_HOSTS:
        raise ValueError("只能测试本机（127.0.0.1）上的 IB Gateway / TWS。")
    deadline = time.monotonic() + timeout
    greeted = False
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            sock.sendall(b"API\0" + _frame(_VERSIONS))
            hello = _recv_fields(sock, deadline)
            if not hello[0].isdigit():
                raise _NotIb
            greeted = True
            sock.sendall(_frame("\0".join([_MSG_START_API, "2", str(client_id), "", ""])))
            while True:
                fields = _recv_fields(sock, deadline)
                if fields[0] == _MSG_ERROR and "326" in fields[2:5]:
                    return _result(
                        False, "client_id_in_use", f"连上了，但 client id {client_id} 已经有人在用",
                        "换一个数字再试，例如 72。每个连到 Gateway 的程序都要用不同的数字。",
                    )
                if fields[0] == _MSG_MANAGED_ACCOUNTS:
                    return _judge_account(fields[2] if len(fields) > 2 else "", mode)
    except ConnectionRefusedError:
        return _result(
            False, "refused", f"端口 {port} 上没有程序在听",
            "先打开并登录 IB Gateway。已经打开的话，到 Configure → Settings → API → Settings 核对 Socket port。"
            "常用端口：Gateway 模拟盘 4002、实盘 4001；TWS 模拟盘 7497、实盘 7496。"
            "用 TWS 还要勾选 Enable ActiveX and Socket Clients。",
        )
    except _NotIb:
        return _result(False, "not_ib", f"端口 {port} 上的程序不是 IB Gateway / TWS", "请核对端口号。")
    except TimeoutError:
        if greeted:
            return _result(
                False, "no_account", "Gateway 有回应，但没给出账户",
                "多半是还没登录完成。看一下 Gateway 窗口，登录好了再测一次。",
            )
        return _result(
            False, "no_reply", f"端口 {port} 能连上，但对方没有回应",
            "看一下 Gateway 窗口：是否还在登录，或者弹出了「是否接受连接」的提问。处理后再测；仍不行就重启 Gateway。",
        )
    except OSError:
        return _result(
            False, "closed", "对方接通后又马上断开了",
            "到 Gateway 的 API 设置里，确认允许本机连接（Trusted IPs 里有 127.0.0.1，或勾选 Allow connections from localhost only）。",
        )


def _judge_account(accounts: str, mode: str) -> dict[str, Any]:
    """mode 为空表示登录什么账户就用什么。"""
    ids = [a for a in accounts.split(",") if a.strip()]
    if not ids:
        return _result(False, "no_account", "Gateway 有回应，但没给出账户", "请先在 Gateway 里登录，再测一次。")
    account = classify_accounts(ids)
    if not account:
        return _result(
            False, "account_unknown", "连上了，但认不出登录的是实盘还是模拟盘",
            "合天不会猜，所以不会记账，也不能下单。请确认 Gateway 里只登录了一种账户。",
        )
    if mode and account != mode:
        have, want = KIND_ZH[account], KIND_ZH[mode]
        return _result(
            False, "account_mismatch", f"连上了，但 Gateway 登录的是{have}账户，启动设置里写的是{want}",
            f"用{want}账户重新登录 Gateway，或修改启动时的账户模式。", account,
        )
    return _result(True, "ok", f"连接成功，Gateway 登录的是{KIND_ZH[account]}账户", "", account)
