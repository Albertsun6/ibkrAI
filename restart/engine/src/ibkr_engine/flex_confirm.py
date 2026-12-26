"""成交的 Flex 确认状态：待结单 → 已对账 / 补齐；超期仍无对账单记录 → 待核。报告与面板告警共用同一判据。"""

from __future__ import annotations

from datetime import date
from typing import Any

from ibkr_engine.bar_freshness import previous_equity_session

FLEX_OVERDUE_SESSIONS = 3
FLEX_ALARM_PREFIX = "flex-"


def flex_overdue_cutoff(coverage_to: str) -> str:
    """对账单覆盖日往前数 3 个美股交易日；这天及更早仍未确认的成交算超期。无覆盖日返回空串。"""
    try:
        day = date.fromisoformat(str(coverage_to or "")[:10])
    except ValueError:
        return ""
    for _ in range(FLEX_OVERDUE_SESSIONS):
        day = previous_equity_session(day)
    return day.isoformat()


def flex_status_fields(raw: dict[str, Any], trade_date: str, overdue_cutoff: str) -> dict[str, Any]:
    # Gateway 记过的成交带 perm_id；无标签的手动单被 Flex 确认后 order_ref 也会写成 flex，不能算补齐。
    if str(raw.get("order_ref") or "").strip().lower() == "flex" and not int(raw.get("perm_id") or 0):
        vals = (True, "flex_backfill", "Flex补齐", "补齐")
    elif str(raw.get("trade_date") or "").strip():
        vals = (True, "verified", "已对账", "已对账")
    elif overdue_cutoff and trade_date and trade_date <= overdue_cutoff:
        vals = (False, "flex_missing", "超期·待核", "待核")
    else:
        vals = (False, "live_pending", "实时·待核", "待结单")
    return dict(zip(("reconciled", "source_kind", "source_zh", "reconcile_zh"), vals, strict=True))


def flex_alarm_items(store: Any) -> list[dict[str, Any]]:
    """令牌失效、成交超期未确认的面板告警。"""
    from ibkr_engine.trader_reports import infer_us_trade_date

    items: list[dict[str, Any]] = []
    if store.get_meta("flex.last_result") == "token":
        items.append(
            {
                "key": f"{FLEX_ALARM_PREFIX}token",
                "message": "Flex 令牌失效，已停止自动核对历史成交。请在 IBKR 后台重新生成令牌并更新。",
                "code": 0,
                "kind": "alarm",
            }
        )
    cutoff = flex_overdue_cutoff(store.get_meta("flex.coverage_to") or "")
    if cutoff:
        days = [infer_us_trade_date(dict(r)) for r in store.list_unconfirmed_executions()]
        late = sorted(d for d in days if d and d <= cutoff)
        if late:
            items.append(
                {
                    # 钥匙带最近超期日：关掉旧提醒后，又有新的超期成交会再提醒一次。
                    "key": f"{FLEX_ALARM_PREFIX}overdue:{late[-1]}",
                    "message": f"有 {len(late)} 笔成交过了 {FLEX_OVERDUE_SESSIONS} 个交易日仍不在 Flex 对账单里，"
                    f"最近一笔 {late[-1]}。请到「报告 → 成交明细」核对。",
                    "code": 0,
                    "kind": "alarm",
                }
            )
    return items
