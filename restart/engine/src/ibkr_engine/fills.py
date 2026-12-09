"""成交页用的字段。

列对齐 IBKR TWS Trades / Client Portal Trades：时间、代码、方向、数量、
成交价、金额、佣金、已实现盈亏、交易所、订单号、permId、账户。
金额沿用 IB 的正负：买入为负（付钱），卖出为正（收钱）。
时间显示香港时间，另外给出这笔成交落在哪个美股交易日。
"""

from __future__ import annotations

from datetime import date, datetime, timezone
import hashlib
import json
from typing import Any

from ibkr_engine.clock import ET
from ibkr_engine.listfmt import HKT, parse_ts
from ibkr_engine.models import ObservedExecution, fill_source_zh, mask_account
from ibkr_engine.us_session import equity_trade_date, last_us_equity_session, session_status


def moment_of(exec_time: str | None, recorded_at: str | None) -> datetime | None:
    """优先用 IB 成交时间。旧行没有这一列，就用写入时刻。"""
    return parse_ts(exec_time) or parse_ts(recorded_at)


def trading_day(moment: datetime) -> date:
    """23×5 统一美股归属交易日（ADR-0010）：美东 >= 20:00 归下一有效交易日并自动跳过节假日。"""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return equity_trade_date(moment)


def hkt_text(moment: datetime) -> str:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(HKT).strftime("%Y-%m-%d %H:%M:%S")


def side_zh(side: str | None) -> str:
    key = (side or "").upper()
    if key in {"BOT", "BUY"}:
        return "买入"
    if key in {"SLD", "SELL"}:
        return "卖出"
    return side or ""


def proceeds(side: str | None, qty: float, price: float, multiplier: float) -> float:
    mult = float(multiplier or 1) or 1.0
    gross = abs(float(qty or 0)) * float(price or 0) * mult
    if (side or "").upper() in {"SLD", "SELL"}:
        return gross
    return -gross


def on_exact_session(moment: datetime | None, session: date) -> bool:
    """23×5 归属交易日匹配：成交按 equity_trade_date 归入对应交易日。没时间的也算。"""
    if moment is None:
        return True
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return equity_trade_date(moment) == session


def _masked(account: str | None) -> str:
    text = (account or "").strip()
    if not text:
        return ""
    if "***" in text:
        return text
    return mask_account(text)


def fill_view(
    *,
    exec_id: str,
    ib_order_id: int | None,
    perm_id: int | None,
    client_id: int | None,
    client_known: bool,
    symbol: str | None,
    side: str | None,
    qty: float | None,
    price: float | None,
    moment: datetime | None,
    exchange: str | None,
    account: str | None,
    commission: float | None,
    realized_pnl: float | None,
    currency: str | None,
    multiplier: float | None,
    sec_type: str | None,
    order_ref: str | None,
    con_id: int | None,
    engine_client_id: int,
    now: datetime,
) -> dict[str, Any]:
    if moment is None:
        day = last_us_equity_session(now)
        time_hkt = ""
        time_sort = ""
        date_et = ""
        hm_et = ""
        hms_et = ""
    else:
        day = trading_day(moment)
        time_hkt = hkt_text(moment)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        time_sort = moment.astimezone(timezone.utc).isoformat()
        m_et = moment.astimezone(ET)
        date_et = m_et.strftime("%Y-%m-%d")
        hm_et = m_et.strftime("%H:%M")
        hms_et = m_et.strftime("%H:%M:%S")
    mult = float(multiplier or 1) or 1.0
    perm = int(perm_id or 0)
    order_id = None if ib_order_id is None else int(ib_order_id)
    return {
        "exec_id": exec_id,
        "ib_order_id": 0 if order_id is None else order_id,
        "perm_id": perm,
        "client_id": int(client_id or 0),
        "symbol": symbol or "",
        "side": side or "",
        "side_zh": side_zh(side),
        "qty": float(qty or 0),
        "price": float(price or 0),
        "proceeds": proceeds(side, float(qty or 0), float(price or 0), mult),
        "commission": commission,
        "realized_pnl": realized_pnl,
        "exchange": exchange or "",
        "account": _masked(account),
        "order_id_zh": "" if order_id is None else str(order_id),
        "perm_id_zh": "" if perm <= 0 else str(perm),
        "source_zh": fill_source_zh(int(client_id or 0), client_known, engine_client_id),
        "time": time_sort,
        "time_hkt": time_hkt,
        "time_sort": time_sort,
        "date_et": date_et,
        "hm_et": hm_et,
        "hms_et": hms_et,
        "us_session": day.isoformat(),
        "con_id": int(con_id or 0),
        "currency": currency or "",
        "multiplier": mult,
        "sec_type": sec_type or "",
        "order_ref": order_ref or "",
    }


def view_from_execution(ex: ObservedExecution, engine_client_id: int, now: datetime) -> dict[str, Any]:
    return fill_view(
        exec_id=ex.exec_id,
        ib_order_id=ex.ib_order_id,
        perm_id=getattr(ex, "perm_id", 0),
        client_id=getattr(ex, "client_id", 0),
        client_known=bool(getattr(ex, "client_known", True)),
        symbol=ex.symbol,
        side=ex.side,
        qty=ex.qty,
        price=ex.price,
        moment=ex.time,
        exchange=getattr(ex, "exchange", "") or "",
        account=getattr(ex, "account", "") or "",
        commission=getattr(ex, "commission", None),
        realized_pnl=getattr(ex, "realized_pnl", None),
        currency=getattr(ex, "currency", "") or "",
        multiplier=getattr(ex, "multiplier", 1) or 1,
        sec_type=getattr(ex, "sec_type", "") or "",
        order_ref=getattr(ex, "order_ref", "") or "",
        con_id=ex.con_id,
        engine_client_id=engine_client_id,
        now=now,
    )


def view_from_row(row: Any, engine_client_id: int, now: datetime) -> dict[str, Any]:
    moment = moment_of(str(row["exec_time"] or ""), str(row["at"] or ""))
    order_id = row["ib_order_id"]
    return fill_view(
        exec_id=str(row["exec_id"]),
        ib_order_id=None if order_id is None else int(order_id),
        perm_id=int(row["perm_id"] or 0),
        client_id=int(row["client_id"] or 0),
        client_known=bool(row["client_known"]),
        symbol=row["symbol"],
        side=row["side"],
        qty=row["qty"],
        price=row["price"],
        moment=moment,
        exchange=row["exchange"],
        account=row["account_masked"],
        commission=row["commission"],
        realized_pnl=row["realized_pnl"],
        currency=row["currency"],
        multiplier=row["multiplier"],
        sec_type=row["sec_type"],
        order_ref=row["order_ref"],
        con_id=0,
        engine_client_id=engine_client_id,
        now=now,
    )


def merge_views(stored: dict[str, Any], live: dict[str, Any]) -> dict[str, Any]:
    """同一 execId：库里的历史字段留下，实时回报里新到的佣金、permId、时间盖上去。"""
    out = dict(stored)
    for key in (
        "symbol",
        "side",
        "side_zh",
        "qty",
        "price",
        "proceeds",
        "exchange",
        "account",
        "time",
        "time_hkt",
        "time_sort",
        "date_et",
        "hm_et",
        "hms_et",
        "us_session",
        "currency",
        "sec_type",
        "order_ref",
        "multiplier",
        "con_id",
    ):
        value = live.get(key)
        if value not in (None, ""):
            out[key] = value
    if live.get("perm_id"):
        out["perm_id"] = live["perm_id"]
        out["perm_id_zh"] = live.get("perm_id_zh") or ""
    if live.get("source_zh"):
        out["source_zh"] = live["source_zh"]
        out["client_id"] = live.get("client_id", out.get("client_id"))
    if live.get("commission") is not None:
        out["commission"] = live["commission"]
    if live.get("realized_pnl") is not None:
        out["realized_pnl"] = live["realized_pnl"]
    if live.get("ib_order_id"):
        out["ib_order_id"] = live["ib_order_id"]
        out["order_id_zh"] = live.get("order_id_zh") or out.get("order_id_zh") or ""
    return out


class CachedFillsList(list):
    """兼容原生 list（JSON 序列化、切片、迭代完全一致），附带预计算的指纹与内联脚本串。"""

    def __init__(self, items: list[dict[str, Any]]) -> None:
        super().__init__(items)
        canonical = json.dumps(items, sort_keys=True, default=str, separators=(",", ":"), ensure_ascii=False)
        self.digest: str = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        self.script_json: str = canonical.replace("<", "\\u003c")


def default_fill_day(views: list[dict[str, Any]], now: datetime) -> str:
    days = sorted({str(row.get("us_session") or "") for row in views if row.get("us_session")})
    if days:
        return days[-1]
    if not session_status(now).get("closed"):
        return equity_trade_date(now).isoformat()
    return last_us_equity_session(now).isoformat()


def execution_from_row(row: Any) -> ObservedExecution:
    moment = moment_of(str(row["exec_time"] or ""), str(row["at"] or ""))
    return ObservedExecution(
        exec_id=str(row["exec_id"]),
        ib_order_id=int(row["ib_order_id"] or 0),
        symbol=str(row["symbol"] or ""),
        side=str(row["side"] or ""),
        qty=float(row["qty"] or 0),
        price=float(row["price"] or 0),
        time=moment,
        con_id=0,
        perm_id=int(row["perm_id"] or 0),
        client_id=int(row["client_id"] or 0),
        exchange=str(row["exchange"] or ""),
        account=str(row["account_masked"] or ""),
        commission=row["commission"],
        realized_pnl=row["realized_pnl"],
        currency=str(row["currency"] or ""),
        multiplier=float(row["multiplier"] or 1),
        sec_type=str(row["sec_type"] or ""),
        order_ref=str(row["order_ref"] or ""),
        client_known=bool(row["client_known"]),
    )
