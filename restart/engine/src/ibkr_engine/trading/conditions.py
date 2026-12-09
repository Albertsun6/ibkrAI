"""IBKR 服务器端 OrderCondition 校验、编译与中文摘要。

支持 5 类原生条件（全部在 IB 服务器端触发，本地断网照常工作）：
- px     : PriceCondition（可指定正股 conId 触发期权单）
- pct    : PercentChangeCondition
- vol    : VolumeCondition
- time   : TimeCondition（统一规范化为 US/Eastern）
- margin : MarginCondition

遵循 IB 错误 148 规则：
- 条件提交仅支持 LMT / MKT（STP LMT 等模拟止损单不允许再叠加条件）
- 条件撤单（conditionsCancelOrder=True）仅支持 LMT
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Callable

try:
    from ibapi.order_condition import (
        MarginCondition,
        PercentChangeCondition,
        PriceCondition,
        TimeCondition,
        VolumeCondition,
    )
except Exception:  # pragma: no cover - fallback when ibapi not installed
    PriceCondition = None  # type: ignore[assignment]
    TimeCondition = None  # type: ignore[assignment]
    PercentChangeCondition = None  # type: ignore[assignment]
    VolumeCondition = None  # type: ignore[assignment]
    MarginCondition = None  # type: ignore[assignment]

VALID_KINDS = frozenset({"px", "pct", "vol", "time", "margin"})
VALID_OPS = frozenset({"ge", "le"})
DEFAULT_UNDERLYING_TRIGGER_METHOD = 3
TRIGGER_METHODS = {
    0: "默认",
    1: "双买/双卖",
    2: "最新价",
    3: "双最新价",
    4: "买/卖价",
    7: "最新或买卖价",
    8: "中间价",
}
_ISO_LOCAL_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?$")
_IB_TIME_RE = re.compile(r"^(\d{8})\s+(\d{2}:\d{2}:\d{2})(?:\s+([A-Za-z/_+-]+))?$")

ConIdResolver = Callable[[str], tuple[int, str]]


def _norm_kind(raw: Any) -> str:
    text = str(raw or "").strip().lower()
    aliases = {
        "px": "px",
        "price": "px",
        "价格": "px",
        "pct": "pct",
        "percent": "pct",
        "percent_change": "pct",
        "涨跌幅": "pct",
        "vol": "vol",
        "volume": "vol",
        "成交量": "vol",
        "time": "time",
        "时间": "time",
        "margin": "margin",
        "margin_cushion": "margin",
        "保证金": "margin",
    }
    return aliases.get(text, "")


def _norm_op(raw: Any) -> str:
    text = str(raw or "ge").strip().lower()
    if text in {"ge", ">=", "≥", "more", "above", "gt", ">", "after"}:
        return "ge"
    if text in {"le", "<=", "≤", "less", "below", "lt", "<", "before"}:
        return "le"
    return ""


def _norm_conj(raw: Any) -> str:
    text = str(raw or "and").strip().lower()
    if text in {"or", "或", "o"}:
        return "or"
    return "and"


def normalize_ib_time(raw: Any) -> str:
    """把 YYYY-MM-DDTHH:MM 或 YYYYMMDD HH:MM:SS 收成 IB 要求的美东时间格式。"""
    text = str(raw or "").strip()
    if not text:
        return ""
    m = _IB_TIME_RE.match(text)
    if m:
        tz = m.group(3) or "US/Eastern"
        return f"{m.group(1)} {m.group(2)} {tz}"
    m2 = _ISO_LOCAL_RE.match(text)
    if m2:
        sec = m2.group(6) or "00"
        return f"{m2.group(1)}{m2.group(2)}{m2.group(3)} {m2.group(4)}:{m2.group(5)}:{sec} US/Eastern"
    try:
        from zoneinfo import ZoneInfo

        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone(ZoneInfo("America/New_York"))
        return dt.strftime("%Y%m%d %H:%M:%S US/Eastern")
    except ValueError:
        return ""


def validate_conditions_for_order_type(
    order_type: str,
    conditions: list[dict[str, Any]],
    *,
    cancel_on_met: bool = False,
) -> str:
    """IB 错误 148 前置校验：不兼容时返回清晰中文原因，否则空字符串。"""
    if not conditions:
        return ""
    otype = str(order_type or "").strip().upper()
    if cancel_on_met:
        if otype != "LMT":
            return "条件撤单在 IBKR 仅支持限价单 LMT（错误 148）"
        return ""
    if otype not in {"LMT", "MKT"}:
        return "挂触发条件时请用限价单 LMT（价格条件本身已负责触发，IB 不支持止损限价单再叠加条件，错误 148）"
    return ""


def normalize_conditions(
    raw_conditions: list[dict[str, Any]] | None,
    *,
    default_symbol: str = "",
    default_con_id: int = 0,
    default_exchange: str = "SMART",
    resolve_stock_con_id: ConIdResolver | None = None,
    forbid_con_id: int = 0,
) -> tuple[list[dict[str, Any]], str]:
    """校验并规范化前端/语音传入的条件列表，返回 (normalized_list, error_zh)。"""
    if not raw_conditions:
        return [], ""
    if not isinstance(raw_conditions, list):
        return [], "条件必须是列表"
    if len(raw_conditions) > 8:
        return [], "单笔订单最多支持 8 条组合条件"

    out: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_conditions, start=1):
        if not isinstance(item, dict):
            return [], f"第 {idx} 条条件格式无效"
        kind = _norm_kind(item.get("k") or item.get("kind") or item.get("type"))
        if kind not in VALID_KINDS:
            return [], f"第 {idx} 条条件类型不支持"
        op = _norm_op(item.get("op") or ("ge" if kind == "time" else ""))
        if op not in VALID_OPS:
            return [], f"第 {idx} 条条件比较符号无效"
        conj = _norm_conj(item.get("conj") or item.get("logic"))
        raw_val = item.get("v") if "v" in item else item.get("value")

        if kind == "time":
            ib_time = normalize_ib_time(raw_val)
            if not ib_time:
                return [], f"第 {idx} 条时间条件格式无效，请填 YYYY-MM-DD HH:MM"
            out.append({"k": "time", "op": op, "v": ib_time, "conj": conj})
            continue

        try:
            num = float(raw_val)
        except (TypeError, ValueError):
            return [], f"第 {idx} 条条件数值无效"

        if kind == "margin":
            if num <= 0 or num > 100:
                return [], f"第 {idx} 条保证金缓冲比例需在 0–100 之间"
            out.append({"k": "margin", "op": op, "v": round(num, 2), "conj": conj})
            continue

        # 合约相关条件（px / pct / vol）：正股触发条件严禁静默回退期权自身 default_con_id
        is_und = bool(item.get("is_underlying"))
        target_sym = str(item.get("symbol") or default_symbol or "").strip().upper()
        target_exch = str(item.get("exchange") or default_exchange or "SMART").strip().upper() or "SMART"
        target_con = int(item.get("con_id") or 0)
        if is_und:
            if target_con <= 0:
                if target_sym and resolve_stock_con_id is not None:
                    resolved, err = resolve_stock_con_id(target_sym)
                    if err or not resolved:
                        return [], err or f"查不到正股触发标的 {target_sym} 的合约号"
                    target_con = int(resolved)
                else:
                    return [], f"第 {idx} 条正股触发条件缺少正股合约号 conId，拒绝生成"
            if forbid_con_id > 0 and target_con == int(forbid_con_id):
                return [], f"第 {idx} 条正股触发条件的合约号不能与期权自身合约号相同"
        elif not target_con:
            if target_sym and target_sym != (default_symbol or "").upper() and resolve_stock_con_id is not None:
                resolved, err = resolve_stock_con_id(target_sym)
                if err or not resolved:
                    return [], err or f"查不到条件标的 {target_sym} 的合约号"
                target_con = int(resolved)
            elif default_con_id > 0:
                target_con = int(default_con_id)
            elif target_sym and resolve_stock_con_id is not None:
                resolved, err = resolve_stock_con_id(target_sym)
                if err or not resolved:
                    return [], err or f"查不到条件标的 {target_sym} 的合约号"
                target_con = int(resolved)

        if kind == "px":
            if num <= 0:
                return [], f"第 {idx} 条价格条件必须大于 0"
            raw_tm = item.get("trigger_method")
            if raw_tm in (None, ""):
                tm = DEFAULT_UNDERLYING_TRIGGER_METHOD if is_und else 0
            else:
                try:
                    tm = int(raw_tm)
                except (TypeError, ValueError):
                    tm = DEFAULT_UNDERLYING_TRIGGER_METHOD if is_und else 0
            if tm not in TRIGGER_METHODS:
                tm = DEFAULT_UNDERLYING_TRIGGER_METHOD if is_und else 0
            out.append(
                {
                    "k": "px",
                    "op": op,
                    "v": round(num, 4),
                    "symbol": target_sym,
                    "con_id": target_con,
                    "exchange": target_exch,
                    "trigger_method": tm,
                    "conj": conj,
                    "is_underlying": is_und,
                }
            )
        elif kind == "pct":
            if num < -100 or num > 1000:
                return [], f"第 {idx} 条涨跌幅条件超出合理范围"
            out.append(
                {
                    "k": "pct",
                    "op": op,
                    "v": round(num, 2),
                    "symbol": target_sym,
                    "con_id": target_con,
                    "exchange": target_exch,
                    "conj": conj,
                }
            )
        elif kind == "vol":
            vol_int = int(round(num))
            if vol_int <= 0:
                return [], f"第 {idx} 条成交量条件必须大于 0"
            out.append(
                {
                    "k": "vol",
                    "op": op,
                    "v": vol_int,
                    "symbol": target_sym,
                    "con_id": target_con,
                    "exchange": target_exch,
                    "conj": conj,
                }
            )
    return out, ""


def compile_ib_conditions(normalized: list[dict[str, Any]]) -> list[Any]:
    """把已校验的条件字典编译为 ibapi OrderCondition 对象列表。"""
    if not normalized:
        return []
    if PriceCondition is None:
        raise RuntimeError("当前环境未安装 ibapi.order_condition，无法编码条件单")
    compiled: list[Any] = []
    for item in normalized:
        kind = item["k"]
        is_more = item.get("op", "ge") == "ge"
        is_and = item.get("conj", "and") != "or"
        if kind == "px":
            con_id = int(item.get("con_id") or 0)
            if con_id <= 0:
                raise ValueError("价格条件缺少合约号 con_id")
            cond = PriceCondition(
                triggerMethod=int(item.get("trigger_method") or 0),
                conId=con_id,
                exch=str(item.get("exchange") or "SMART"),
                isMore=is_more,
                price=float(item["v"]),
            )
        elif kind == "pct":
            con_id = int(item.get("con_id") or 0)
            if con_id <= 0:
                raise ValueError("涨跌幅条件缺少合约号 con_id")
            cond = PercentChangeCondition(
                conId=con_id,
                exch=str(item.get("exchange") or "SMART"),
                isMore=is_more,
                changePercent=float(item["v"]),
            )
        elif kind == "vol":
            con_id = int(item.get("con_id") or 0)
            if con_id <= 0:
                raise ValueError("成交量条件缺少合约号 con_id")
            cond = VolumeCondition(
                conId=con_id,
                exch=str(item.get("exchange") or "SMART"),
                isMore=is_more,
                volume=int(item["v"]),
            )
        elif kind == "time":
            cond = TimeCondition(isMore=is_more, time=str(item["v"]))
        elif kind == "margin":
            cond = MarginCondition(isMore=is_more, percent=int(round(float(item["v"]))))
        else:
            raise ValueError(f"不支持的条件类型：{kind}")
        cond.isConjunctionConnection = is_and
        compiled.append(cond)
    return compiled


def validate_and_compile_conditions(
    raw_conditions: list[dict[str, Any]] | None,
    *,
    order_type: str = "LMT",
    default_symbol: str = "",
    default_con_id: int = 0,
    default_exchange: str = "SMART",
    cancel_on_met: bool = False,
    resolve_stock_con_id: ConIdResolver | None = None,
) -> tuple[list[Any], list[dict[str, Any]], str]:
    normalized, err = normalize_conditions(
        raw_conditions,
        default_symbol=default_symbol,
        default_con_id=default_con_id,
        default_exchange=default_exchange,
        resolve_stock_con_id=resolve_stock_con_id,
    )
    if err:
        return [], [], err
    compat_err = validate_conditions_for_order_type(order_type, normalized, cancel_on_met=cancel_on_met)
    if compat_err:
        return [], [], compat_err
    if not normalized:
        return [], [], ""
    try:
        compiled = compile_ib_conditions(normalized)
    except Exception as exc:
        return [], [], str(exc)
    return compiled, normalized, ""


def describe_conditions_zh(
    normalized: list[dict[str, Any]],
    *,
    cancel_on_met: bool = False,
    ignore_rth: bool = False,
) -> str:
    if not normalized:
        return ""
    parts: list[str] = []
    for idx, item in enumerate(normalized):
        kind = item.get("k")
        sym = str(item.get("symbol") or "").upper()
        op_zh = "≥" if item.get("op", "ge") == "ge" else "≤"
        if kind == "px":
            tm = int(item.get("trigger_method") or 0)
            tm_zh = TRIGGER_METHODS.get(tm, "默认")
            cid_val = int(item.get("con_id") or 0)
            if item.get("is_underlying"):
                cid_txt = f" · conId={cid_val}" if cid_val > 0 else ""
                tag = f"{sym or '正股'} 正股价格"
                seg = f"{tag} {op_zh} {float(item['v']):.2f} [{tm_zh}{cid_txt}]"
            else:
                tag = f"{sym} 价格" if sym else "价格"
                seg = f"{tag} {op_zh} {float(item['v']):.2f}"
        elif kind == "pct":
            seg = f"{sym + ' ' if sym else ''}涨跌幅 {op_zh} {float(item['v']):g}%"
        elif kind == "vol":
            seg = f"{sym + ' ' if sym else ''}成交量 {op_zh} {int(item['v']):,}"
        elif kind == "time":
            dir_zh = "晚于" if item.get("op", "ge") == "ge" else "早于"
            seg = f"时间 {dir_zh} {item['v']}"
        elif kind == "margin":
            seg = f"保证金缓冲 {op_zh} {float(item['v']):g}%"
        else:
            seg = str(item)
        if idx > 0:
            prev_conj = "且" if normalized[idx - 1].get("conj", "and") != "or" else "或"
            parts.append(prev_conj)
        parts.append(seg)
    action_zh = "触发撤单" if cancel_on_met else "触发报单"
    rth_zh = "（含盘前盘后）" if ignore_rth else "（仅盘中）"
    return f"当 {' '.join(parts)} 时{action_zh}{rth_zh}"


def summarize_ib_conditions(order: Any) -> str:
    """将 IB 原生 Order.conditions 反译为简洁中文触发条件摘要。"""
    raw = list(getattr(order, "conditions", None) or [])
    if not raw:
        return ""
    segs: list[str] = []
    for idx, cond in enumerate(raw):
        op = "≥" if bool(getattr(cond, "isMore", True)) else "≤"
        if hasattr(cond, "price"):
            seg = f"价格 {op} {float(getattr(cond, 'price', 0) or 0):g}"
        elif hasattr(cond, "changePercent"):
            seg = f"涨跌幅 {op} {float(getattr(cond, 'changePercent', 0) or 0):g}%"
        elif hasattr(cond, "volume"):
            seg = f"成交量 {op} {int(getattr(cond, 'volume', 0) or 0):,}"
        elif hasattr(cond, "time"):
            dir_zh = "晚于" if bool(getattr(cond, "isMore", True)) else "早于"
            seg = f"时间 {dir_zh} {getattr(cond, 'time', '')}"
        elif hasattr(cond, "percent"):
            seg = f"保证金缓冲 {op} {int(getattr(cond, 'percent', 0) or 0)}%"
        else:
            seg = str(cond)
        if idx > 0:
            prev_and = bool(getattr(raw[idx - 1], "isConjunctionConnection", True))
            segs.append("且" if prev_and else "或")
        segs.append(seg)
    act = "触发撤单" if bool(getattr(order, "conditionsCancelOrder", False)) else "触发报单"
    return f"{' '.join(segs)}（{act}）"


def extract_ib_conditions(order: Any) -> list[dict[str, Any]]:
    """从 IB 原生 Order 提取结构化条件明细（供改单核对与断线恢复校验）。"""
    raw = list(getattr(order, "conditions", None) or [])
    if not raw:
        return []
    cancel_order = bool(getattr(order, "conditionsCancelOrder", False))
    ignore_rth = bool(getattr(order, "conditionsIgnoreRth", False))
    out: list[dict[str, Any]] = []
    for cond in raw:
        op = "ge" if bool(getattr(cond, "isMore", True)) else "le"
        conj = "and" if bool(getattr(cond, "isConjunctionConnection", True)) else "or"
        if hasattr(cond, "price"):
            out.append(
                {
                    "k": "px",
                    "op": op,
                    "v": round(float(getattr(cond, "price", 0) or 0), 4),
                    "con_id": int(getattr(cond, "conId", 0) or 0),
                    "exchange": str(getattr(cond, "exchange", "SMART") or "SMART").upper(),
                    "trigger_method": int(getattr(cond, "triggerMethod", 0) or 0),
                    "conj": conj,
                    "cancel_order": cancel_order,
                    "ignore_rth": ignore_rth,
                }
            )
        elif hasattr(cond, "changePercent"):
            out.append(
                {
                    "k": "pct",
                    "op": op,
                    "v": round(float(getattr(cond, "changePercent", 0) or 0), 2),
                    "con_id": int(getattr(cond, "conId", 0) or 0),
                    "exchange": str(getattr(cond, "exchange", "SMART") or "SMART").upper(),
                    "conj": conj,
                    "cancel_order": cancel_order,
                    "ignore_rth": ignore_rth,
                }
            )
        elif hasattr(cond, "volume"):
            out.append(
                {
                    "k": "vol",
                    "op": op,
                    "v": int(getattr(cond, "volume", 0) or 0),
                    "con_id": int(getattr(cond, "conId", 0) or 0),
                    "exchange": str(getattr(cond, "exchange", "SMART") or "SMART").upper(),
                    "conj": conj,
                    "cancel_order": cancel_order,
                    "ignore_rth": ignore_rth,
                }
            )
        elif hasattr(cond, "time"):
            out.append(
                {
                    "k": "time",
                    "op": op,
                    "v": normalize_ib_time(getattr(cond, "time", "")) or str(getattr(cond, "time", "") or ""),
                    "conj": conj,
                    "cancel_order": cancel_order,
                    "ignore_rth": ignore_rth,
                }
            )
        elif hasattr(cond, "percent"):
            out.append(
                {
                    "k": "margin",
                    "op": op,
                    "v": round(float(getattr(cond, "percent", 0) or 0), 2),
                    "conj": conj,
                    "cancel_order": cancel_order,
                    "ignore_rth": ignore_rth,
                }
            )
    return out


def canonical_conditions_key(
    conds: list[dict[str, Any]] | None,
    *,
    cancel_on_met: bool | None = None,
    ignore_rth: bool | None = None,
) -> str:
    """生成条件列表的确定性指纹串，忽略展示用标签差异，严格保留核心执行语义。"""
    items = list(conds or [])
    if not items:
        return ""
    parts: list[str] = []
    eff_cancel = bool(cancel_on_met) if cancel_on_met is not None else any(bool(x.get("cancel_order")) for x in items if isinstance(x, dict))
    eff_rth = bool(ignore_rth) if ignore_rth is not None else any(bool(x.get("ignore_rth")) for x in items if isinstance(x, dict))
    for item in items:
        if not isinstance(item, dict):
            continue
        k = _norm_kind(item.get("k") or item.get("kind") or item.get("type"))
        op = _norm_op(item.get("op") or ("ge" if k == "time" else "")) or "ge"
        conj = _norm_conj(item.get("conj") or item.get("logic"))
        raw_v = item.get("v") if "v" in item else item.get("value")
        if k == "time":
            v_str = normalize_ib_time(raw_v) or str(raw_v or "").strip()
            parts.append(f"{k}:{op}:{v_str}:{conj}")
        elif k == "margin":
            try:
                v_str = f"{float(raw_v):.2f}"
            except (TypeError, ValueError):
                v_str = str(raw_v or "")
            parts.append(f"{k}:{op}:{v_str}:{conj}")
        else:
            cid = int(item.get("con_id") or 0)
            tm = int(item.get("trigger_method") or 0) if k == "px" else 0
            try:
                v_str = f"{float(raw_v):.4f}"
            except (TypeError, ValueError):
                v_str = str(raw_v or "")
            parts.append(f"{k}:{cid}:{op}:{v_str}:{tm}:{conj}")
    return "|".join(parts) + f"|cancel={1 if eff_cancel else 0}|rth={1 if eff_rth else 0}"
