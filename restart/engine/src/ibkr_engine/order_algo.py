"""IBKR 原生执行与价格管理算法（PMA / Adaptive）纯校验与核对单格式化模块。"""

from __future__ import annotations

from typing import Any

VALID_ALGO_STRATEGIES = frozenset({"", "Adaptive"})
VALID_ADAPTIVE_PRIORITIES = ("Patient", "Normal", "Urgent")
ADAPTIVE_PRIORITY_ZH = {"Patient": "耐心", "Normal": "正常", "Urgent": "紧急"}
PMA_ELIGIBLE_ORDER_TYPES = frozenset({"LMT", "STP LMT", "LIT", "LOC", "TRAIL LIMIT"})


def coerce_tri_bool(val: Any) -> bool | None:
    if isinstance(val, bool):
        return val
    if val in (None, ""):
        return None
    raw = str(val).strip().lower()
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    return None


def normalize_ticket_algo(
    data: dict[str, Any],
    *,
    sec_type: str,
    order_type: str,
    tif: str,
    outside_rth: bool,
    has_child_legs: bool,
    oca_pair: bool,
    intent: str,
    has_conditions: bool = False,
) -> tuple[dict[str, Any] | None, str]:
    raw_algo = str(data.get("algo_strategy") or "").strip()
    algo_low = raw_algo.lower()
    if algo_low == "":
        algo = ""
    elif algo_low == "adaptive":
        algo = "Adaptive"
    else:
        return None, f"不支持的执行算法：{raw_algo}"

    if algo == "Adaptive":
        prio_raw = str(data.get("adaptive_priority") or "Normal").strip().capitalize()
        if prio_raw not in VALID_ADAPTIVE_PRIORITIES:
            return None, "自适应算法紧迫度仅支持 Patient / Normal / Urgent"
        if str(sec_type or "STK").upper() not in {"STK", "OPT"}:
            return None, "自适应算法仅支持正股或单腿期权"
        if oca_pair or str(order_type or "").upper() not in {"LMT", "MKT"}:
            return None, "自适应算法仅支持单腿限价或市价单"
        if outside_rth:
            return None, "自适应算法仅支持常规交易时段（盘中），请先关闭盘外"
        if str(tif or "").upper() in {"IOC", "OPG"}:
            return None, "自适应算法不支持即成剩撤（IOC）或开盘竞价（OPG）"
        if has_child_legs or has_conditions:
            return None, "自适应算法不支持附加止盈止损子单或触发条件"
        return {
            "use_price_mgmt_algo": None,
            "algo_strategy": "Adaptive",
            "adaptive_priority": prio_raw,
        }, ""

    pma = coerce_tri_bool(data.get("use_price_mgmt_algo"))
    if intent == "flatten" and pma is None and "use_price_mgmt_algo" in data:
        pma = False
    return {
        "use_price_mgmt_algo": pma,
        "algo_strategy": "",
        "adaptive_priority": "",
    }, ""


def describe_algo_sheet_rows(
    *,
    order_type_zh: str,
    use_price_mgmt_algo: bool | None,
    algo_strategy: str,
    adaptive_priority: str,
    order_type: str,
    oca_pair: bool = False,
) -> tuple[str, list[list[str]]]:
    if algo_strategy == "Adaptive":
        prio_zh = ADAPTIVE_PRIORITY_ZH.get(adaptive_priority or "Normal", "正常")
        return f"自适应{order_type_zh}（{prio_zh}）", [["执行算法", f"IBAlgo 自适应 · {prio_zh}（仅盘中）"]]
    if use_price_mgmt_algo is not None and (str(order_type or "").upper() in PMA_ELIGIBLE_ORDER_TYPES or oca_pair):
        return order_type_zh, [["价格管理", "开启" if use_price_mgmt_algo else "关闭"]]
    return order_type_zh, []


def apply_algo_to_ib_order(order: Any, extra: dict[str, Any], *, is_child: bool = False) -> None:
    if not is_child and str(extra.get("algo_strategy") or "") == "Adaptive" and getattr(order, "orderType", "") in {"LMT", "MKT"}:
        prio = str(extra.get("adaptive_priority") or "Normal")
        try:
            from ibapi.tag_value import TagValue
            tv: Any = TagValue("adaptivePriority", prio)
        except ImportError:
            tv = type("TagValue", (), {"tag": "adaptivePriority", "value": prio})()
        order.algoStrategy = "Adaptive"
        order.algoParams = [tv]
        order.outsideRth = False
        order.usePriceMgmtAlgo = None
        return
    if extra.get("use_price_mgmt_algo") is not None and getattr(order, "orderType", "") in PMA_ELIGIBLE_ORDER_TYPES:
        order.usePriceMgmtAlgo = bool(extra.get("use_price_mgmt_algo"))
