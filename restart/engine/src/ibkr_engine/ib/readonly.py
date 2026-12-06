"""网关 Read-Only API 的说明。未确认只出灰色说明，不解除软件锁，也不探测。"""

from __future__ import annotations

import re
from typing import Any

from ibkr_engine.constants import (
    IB_ERR_READONLY_REJECT,
    READONLY_CONFIRMED_NOTE,
    READONLY_UNCONFIRMED_WARNING,
)
from ibkr_engine.models import ReadOnlyStatus

# 中英文 Gateway 对 321 的只读说明。不要用整句精确匹配（中间可能夹校验字段名）。
_READONLY_321_EN = re.compile(
    r"read[\s_-]*only\s+mode",
    re.IGNORECASE,
)
_READONLY_321_ZH = ("只读模式", "处于只读", "现处于只读", "只读 API", "只读API")


def apply_readonly_capability(client: Any) -> bool:
    """尽量把客户端的可选能力设成 readonly。返回是否成功写出。

    9.81 的字段名是 optionalCapabilities。10.50 改成 optCapab，
    并用 setOptionalCapabilities 写入。startApi 仍把这个字符串送给 Gateway。
    """
    if client is None:
        return False
    setter = getattr(client, "setOptionalCapabilities", None)
    if callable(setter):
        try:
            setter("readonly")
            return True
        except Exception:
            return False
    if hasattr(client, "optCapab"):
        try:
            client.optCapab = "readonly"
            return True
        except Exception:
            return False
    if hasattr(client, "optionalCapabilities"):
        try:
            client.optionalCapabilities = "readonly"
            return True
        except Exception:
            return False
    return False


def parse_ib_error(*args: Any, **kwargs: Any) -> tuple[int, int, str]:
    """兼容 ibapi 9.x 与 10.x 的 error() 参数顺序。

    9.81：error(reqId, errorCode, errorString)
    中间版：error(reqId, errorCode, errorString, advancedOrderRejectJson="")
    10.50：error(reqId, errorTime, errorCode, errorString, advancedOrderRejectJson="")
    10.50 的解码器始终传 5 个位置参数。服务器还没给 errorTime 时，第二位是 0，不能把它当成错误码。
    也接受关键字参数。返回 (req_id, error_code, error_string)。advancedOrderRejectJson 不并进说明文字。
    """
    if kwargs:
        req_id = kwargs.get("reqId", kwargs.get("req_id", args[0] if args else -1))
        if "errorCode" in kwargs or "error_code" in kwargs:
            code = kwargs.get("errorCode", kwargs.get("error_code"))
            msg = kwargs.get("errorString", kwargs.get("error_string", ""))
            return int(req_id), int(code), str(msg or "")
    if len(args) == 1 and not isinstance(args[0], int):
        return -1, 0, str(args[0])
    # 10.50 固定 5 参：reqId, errorTime, errorCode, errorString, advancedOrderRejectJson。
    if len(args) >= 5 and _looks_like_error_code(args[2]):
        return int(args[0]), int(args[2]), str(args[3] or "")
    # 4 参且第二位是毫秒时间：errorTime 插在错误码前面，JSON 被省略。
    if len(args) >= 4 and _looks_like_error_time(args[1]) and _looks_like_error_code(args[2]):
        return int(args[0]), int(args[2]), str(args[3] or "")
    if len(args) >= 3:
        return int(args[0]), int(args[1]), str(args[2] or "")
    if len(args) == 2:
        return int(args[0]), int(args[1]), ""
    return -1, 0, ""


def _looks_like_error_time(value: Any) -> bool:
    try:
        return int(value) > 100_000
    except (TypeError, ValueError):
        return False


def _looks_like_error_code(value: Any) -> bool:
    try:
        code = int(value)
    except (TypeError, ValueError):
        return False
    return 1 <= code <= 100_000


def is_readonly_confirmation(error_code: int, error_string: str) -> bool:
    """321 + 中英文只读说明 = 网关 Read-Only API 已打开。其它 321 不当确认。"""
    try:
        code = int(error_code)
    except (TypeError, ValueError):
        return False
    if code != IB_ERR_READONLY_REJECT:
        return False
    text = error_string or ""
    if any(marker in text for marker in _READONLY_321_ZH):
        return True
    return bool(_READONLY_321_EN.search(text))


def evaluate_readonly(
    *,
    capability_requested: bool,
    confirmed: bool,
) -> ReadOnlyStatus:
    if confirmed:
        return ReadOnlyStatus(
            software_guard=True,
            capability_requested=capability_requested,
            confirmed=True,
            warning=READONLY_CONFIRMED_NOTE,
        )
    return ReadOnlyStatus(
        software_guard=True,
        capability_requested=capability_requested,
        confirmed=False,
        warning=READONLY_UNCONFIRMED_WARNING,
    )


def loud_warning_lines(status: ReadOnlyStatus) -> str:
    """兼容旧名：不再打感叹号框，只返回说明。"""
    return status.warning
