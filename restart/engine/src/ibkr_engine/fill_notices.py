"""成交消息。一条消息对应一笔成交（按 execId 家族去重）。

IB 改单成交会换一个 execId，只改最后一段：``....01`` 更正成 ``....02``。
部分成交的前一段不同，各自一条消息。
佣金、币种、已实现盈亏仍写在 observed_executions 上，这里只做提醒。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ibkr_engine.fills import hkt_text, moment_of, side_zh
from ibkr_engine.models import fill_source_zh

# reqExecutions 大约 30 秒一次。两分钟内补到的成交仍算新的；更早的是重启/兜底带回的旧成交。
FRESH_SECONDS = 120


def split_exec_id(exec_id: str) -> tuple[str, int]:
    """返回 (家族, 更正序号)。没有 ``.01`` 这种后缀时，序号是 0，家族就是原 id。"""
    text = str(exec_id or "")
    head, sep, tail = text.rpartition(".")
    if sep and head and tail.isdigit() and len(tail) == 2:
        return head, int(tail)
    return text, 0


def exec_family(exec_id: str) -> str:
    return split_exec_id(exec_id)[0]


def correction_seq(exec_id: str) -> int:
    return split_exec_id(exec_id)[1]


def notice_is_fresh(when: datetime | None, now: datetime, *, from_request: bool) -> bool:
    """要不要弹一条新提醒。

    没有成交时间的实时 execDetails 算新的。reqExecutions 没带时间，不当成新成交。
    成交时间离现在超过两分钟，是兜底补回来的旧成交，不弹。
    """
    if when is None:
        return not from_request
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    age = (now.astimezone(timezone.utc) - when.astimezone(timezone.utc)).total_seconds()
    return -FRESH_SECONDS <= age <= FRESH_SECONDS


def exec_time_iso(when: datetime | None) -> str:
    if not isinstance(when, datetime):
        return ""
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.astimezone(timezone.utc).isoformat()


def trim_number(value: float | None) -> str:
    if value is None:
        return ""
    text = f"{float(value):.4f}".rstrip("0").rstrip(".")
    if text in {"", "-0"}:
        return "0"
    return text


def notice_view(row: Any, engine_client_id: int) -> dict[str, Any]:
    moment = moment_of(str(row["exec_time"] or ""), str(row["created_at"] or ""))
    commission = row["commission"]
    realized = row["realized_pnl"]
    return {
        "id": str(row["notice_key"]),
        "exec_id": str(row["exec_id"]),
        "symbol": str(row["symbol"] or ""),
        "side": str(row["side"] or ""),
        "side_zh": side_zh(row["side"]),
        "qty": float(row["qty"] or 0),
        "qty_text": trim_number(row["qty"]),
        "price": float(row["price"] or 0),
        "price_text": trim_number(row["price"]),
        "time_hkt": "" if moment is None else hkt_text(moment),
        "source_zh": fill_source_zh(int(row["client_id"] or 0), bool(row["client_known"]), engine_client_id),
        "commission": None if commission is None else float(commission),
        "commission_text": trim_number(None if commission is None else float(commission)),
        "currency": str(row["currency"] or ""),
        "realized_pnl": None if realized is None else float(realized),
        "read": bool(row["read_at"]),
        "created_at": str(row["created_at"] or ""),
        "kind": "fill",
        "text": "",
        "pinned": False,
        "hint": False,
        "severe": False,
    }
