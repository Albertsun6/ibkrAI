"""本地语音/AI 多轮缺参追问与补槽状态机（纯内存 TTL 草稿池 + 增量槽位解析 + 单轮原话溯源）。

安全红线（fail-closed）：
1. 物理禁止导入 ibkr_engine.trading.*，绝不触碰任何报单写入口。
2. 每轮新增槽位（标的与数值）必须在该轮用户原话中可溯源匹配，严禁跨轮幻觉填数或代猜默认股数。
3. 草稿绑定 actor、受单调时钟 TTL（90s）与最大轮次（6 轮）约束，终态消费即焚。
"""

from __future__ import annotations

import math
import re
import secrets
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from ibkr_engine.company_names import CompanyName
from ibkr_engine.voice_order.normalize import extract_expiry, normalize_spoken_text
from ibkr_engine.voice_order.parser import (
    _COMMON_ZH,
    _NUM_BOTH_PAIR,
    _OPT_RIGHT_C,
    _OPT_RIGHT_P,
    _OPT_STRIKE,
    _QTY_OPT,
    _QTY_STK,
    _RANGE_HIGH,
    _RANGE_LOW,
    _RANGE_PAIR,
    _SKIP_TICKERS,
    _STOP_LIMIT,
    _STOP_TRIG,
    _TAKE_PROFIT,
    _TICKER,
    _TRAIL_AMT,
    _TRAIL_PCT,
    _TRIGGER,
    _extract_colloquial_limit_px,
    _extract_limit_match,
    _find_symbol,
    _is_option_utterance,
)

PROBE_TTL_SEC = 90.0
PROBE_MAX_DRAFTS = 64
PROBE_MAX_TURNS = 6

_CANCEL_EXACT_RE = re.compile(
    r"^(?:算了|取消|不要了|不要|不买了|不卖了|别买了|别卖了|别下了|放弃|停止|退下|没事了|不用了|先不|先别|取消下单|停止下单|结束)[吧啊呀嘛呢哈咯\s,，。.!！?？~～]*$"
)
_CANCEL_NEG_RE = re.compile(r"(?:不要买|不要卖|别买|别卖|别下|先别|不买了|不卖了|算了|取消下单|放弃下单|停止下单)")
_NAKED_MKT_RE = re.compile(
    r"(?:收盘市价|收盘限价|(?<![A-Za-z])(?:MOC|LOC|MKT)(?![A-Za-z])|(?<![A-Za-z])TRAIL(?![A-Za-z]|\s*LIMIT))",
    re.IGNORECASE,
)
_HAS_MKT_WORD_RE = re.compile(r"(?:^|[^限])市价")
_HAS_PROTECT_LIMIT_RE = re.compile(
    r"(?:限价|(?<![A-Za-z])(?:LMT|STP\s*LMT|TRAIL\s*LIMIT|LIT)(?![A-Za-z])|止损限价|触及限价)",
    re.IGNORECASE,
)
_HAS_REALTIME_NOW_PX_RE = re.compile(r"(?<![A-Za-z])(?:现价|最新价|当前价)(?![0-9.])")
_CLOSE_ALL_RE = re.compile(r"(?:全平|全部(?:平仓|清仓)?|清仓|所有)")
_DEICTIC_RE = re.compile(r"(?:这只|这支|当前(?:这只|这支|标的|股票)?|该股|此股|手头这只)")
_PRICE_UNIT_CUE_RE = re.compile(r"(?:限价|块钱|块|元|美元|美金|刀|\$|价格|价位|挂在|改到|改为|改成|调到|调成)")
_QTY_UNIT_CUE_RE = re.compile(r"(?:股|张|手|份)")
_ORDER_ID_RE = re.compile(r"(?:第|号|委托|挂单|订单)\s*([0-9]{1,9})|([0-9]{1,9})\s*(?:号(?:单|挂单|委托|订单)?)")
_AMEND_CUE_RE = re.compile(r"(?:改价|改单|修改|改成|改为|调到|调成|调高|调低|上调|下调)")
_CANCEL_ORDER_CUE_RE = re.compile(r"(?:撤单|撤销|撤掉|全撤|取消(?:挂单|委托|订单|第)?)")
_AMEND_NEW_PX_RE = re.compile(r"(?:改到|改为|改成|调到|调成|限价)\s*([0-9]+(?:\.[0-9]+)?)")
_RANGE_CUE_RE = re.compile(r"(?:期权区间|区间测算|高低点|日内区间|日内高低)")
_OPEN_TICKET_ONLY_RE = re.compile(r"^(?:帮我|请)?(?:打开|弹出|唤起|呼出)\s*(?:的)?(?:下单|交易)?(?:票据|窗口|表单|抽屉)[吧啊呢\s,，。.!！]*$")
_WATCHLIST_ADD_ONLY_RE = re.compile(r"^(?:帮我|请)?(?:加入|添加到|加进|放进)(?:我的)?(?:自选|关注)(?:列表|池)?[吧啊呢\s,，。.!！]*$")
_WATCHLIST_REM_ONLY_RE = re.compile(r"^(?:帮我|请)?(?:移出自选|移出关注|取消关注|从(?:自选|关注)(?:列表|池)?(?:里|中)?(?:移除|删掉|删除))[吧啊呢\s,，。.!！]*$")
_STRIKE_WORD_RE = re.compile(r"行权价?\s*([0-9]+(?:\.[0-9]+)?)")

_FALLBACK_STORES: dict[int, "VoiceProbeStore"] = {}


@dataclass
class ProbeDraft:
    probe_id: str
    actor: str
    intent_kind: str
    slots: dict[str, Any] = field(default_factory=dict)
    symbol_was_implicit: bool = False
    frozen_symbol: str = ""
    missing_slots: list[str] = field(default_factory=list)
    utterance_history: list[str] = field(default_factory=list)
    turn_count: int = 1
    version: int = 1
    created_mono: float = field(default_factory=time.monotonic)
    updated_mono: float = field(default_factory=time.monotonic)


class VoiceProbeStore:
    """带单调时钟 TTL 与 actor 隔离的多轮语音补槽草稿池。"""

    def __init__(self, *, ttl_sec: float = PROBE_TTL_SEC, max_drafts: int = PROBE_MAX_DRAFTS) -> None:
        self._ttl_sec = float(ttl_sec)
        self._max_drafts = int(max_drafts)
        self._drafts: OrderedDict[str, ProbeDraft] = OrderedDict()

    def _prune(self, now: float | None = None) -> None:
        cur = time.monotonic() if now is None else now
        expired = [pid for pid, d in self._drafts.items() if (cur - d.updated_mono) > self._ttl_sec]
        for pid in expired:
            self._drafts.pop(pid, None)
        while len(self._drafts) > self._max_drafts:
            self._drafts.popitem(last=False)

    def create(
        self,
        *,
        actor: str,
        intent_kind: str,
        slots: dict[str, Any],
        missing_slots: list[str],
        utterance: str,
        frozen_symbol: str = "",
        symbol_was_implicit: bool = False,
    ) -> ProbeDraft:
        now = time.monotonic()
        self._prune(now)
        pid = f"vp_{secrets.token_urlsafe(12)}"
        draft = ProbeDraft(
            probe_id=pid,
            actor=str(actor or "panel").strip() or "panel",
            intent_kind=str(intent_kind or "order_create"),
            slots=dict(slots or {}),
            symbol_was_implicit=bool(symbol_was_implicit),
            frozen_symbol=str(frozen_symbol or "").strip().upper(),
            missing_slots=list(missing_slots or []),
            utterance_history=[str(utterance or "").strip()[:120]] if str(utterance or "").strip() else [],
            turn_count=1,
            created_mono=now,
            updated_mono=now,
        )
        self._drafts[pid] = draft
        self._prune(now)
        return draft

    def get(self, probe_id: str, *, actor: str) -> ProbeDraft | None:
        pid = str(probe_id or "").strip()
        if not pid:
            return None
        now = time.monotonic()
        self._prune(now)
        draft = self._drafts.get(pid)
        if draft is None:
            return None
        eff_actor = str(actor or "panel").strip() or "panel"
        if draft.actor != eff_actor:
            return None
        return draft

    def touch(self, draft: ProbeDraft) -> None:
        draft.updated_mono = time.monotonic()
        if draft.probe_id in self._drafts:
            self._drafts.move_to_end(draft.probe_id)

    def delete(self, probe_id: str) -> None:
        self._drafts.pop(str(probe_id or "").strip(), None)

    def consume_if_match(self, probe_id: str, *, actor: str, expected_version: int) -> ProbeDraft | None:
        draft = self.get(probe_id, actor=actor)
        if draft is None or draft.version != expected_version:
            return None
        return self._drafts.pop(draft.probe_id, None)

    def restore(self, draft: ProbeDraft) -> None:
        draft.version += 1
        draft.updated_mono = time.monotonic()
        self._drafts[draft.probe_id] = draft
        self._prune(draft.updated_mono)

    def clear(self) -> None:
        self._drafts.clear()


def get_probe_store(engine: Any) -> VoiceProbeStore:
    store = getattr(engine, "_voice_probe_store", None)
    if isinstance(store, VoiceProbeStore):
        return store
    store = VoiceProbeStore()
    try:
        setattr(engine, "_voice_probe_store", store)
        return store
    except Exception:
        key = id(engine)
        existing = _FALLBACK_STORES.get(key)
        if existing is None:
            _FALLBACK_STORES[key] = store
            return store
        return existing


def is_probe_cancel_utterance(text: str) -> bool:
    raw = str(text or "").strip()
    if not raw:
        return False
    return bool(_CANCEL_EXACT_RE.match(raw) or _CANCEL_NEG_RE.search(raw))


def _is_positive_int(val: Any) -> bool:
    if val in (None, "") or isinstance(val, bool):
        return False
    try:
        fv = float(val)
    except (TypeError, ValueError, OverflowError):
        return False
    return math.isfinite(fv) and 0 < fv <= 1e12 and abs(fv - round(fv)) <= 1e-6


def _is_positive_num(val: Any) -> bool:
    if val in (None, "") or isinstance(val, bool):
        return False
    try:
        fv = float(val)
    except (TypeError, ValueError, OverflowError):
        return False
    return math.isfinite(fv) and 0 < fv <= 1e12


def compute_missing_slots(intent_kind: str, slots: dict[str, Any]) -> list[str]:
    """按固定业务顺序计算当前意图尚缺的必填槽位键列表。"""
    kind = str(intent_kind or "").strip()
    s = slots or {}
    missing: list[str] = []

    if kind == "open_ticket":
        if not str(s.get("symbol") or "").strip():
            missing.append("symbol")
        return missing

    if kind == "watchlist_action":
        if str(s.get("watchlist_op") or "").strip().lower() not in {"add", "remove", "clear_all"}:
            missing.append("watchlist_op")
        if str(s.get("watchlist_op") or "").strip().lower() != "clear_all" and not str(s.get("symbol") or "").strip():
            missing.append("symbol")
        return missing

    if kind == "range_query":
        if not str(s.get("symbol") or "").strip():
            missing.append("symbol")
        if not (_is_positive_num(s.get("low_price")) and _is_positive_num(s.get("high_price"))):
            missing.append("range_bounds")
        return missing

    if kind == "order_action":
        op = str(s.get("op") or "").strip().lower()
        if op not in {"cancel", "amend"}:
            missing.append("op")
        has_id = _is_positive_int(s.get("ib_order_id"))
        has_sym = bool(str(s.get("symbol") or "").strip())
        if not has_id and not has_sym:
            missing.append("action_target")
        if op == "amend" and not _is_positive_num(s.get("new_limit_price")):
            missing.append("new_limit_price")
        return missing

    # order_create
    sym = str(s.get("symbol") or "").strip().upper()
    if not sym:
        missing.append("symbol")

    intent = str(s.get("intent") or "open").strip().lower() or "open"
    sec_type = str(s.get("sec_type") or "STK").strip().upper() or "STK"
    order_type = str(s.get("order_type") or ("OCA" if intent == "oca_tp_sl" else "LMT")).strip().upper() or "LMT"
    side = str(s.get("side") or "").strip().upper()

    if intent == "open" and side not in {"BUY", "SELL"}:
        missing.append("side")

    if sec_type == "OPT":
        if not str(s.get("expiry") or "").strip():
            missing.append("expiry")
        if not _is_positive_num(s.get("strike")):
            missing.append("strike")
        if str(s.get("right") or "").strip().upper() not in {"C", "P"}:
            missing.append("right")

    if intent == "oca_tp_sl":
        if not _is_positive_num(s.get("take_profit_price")):
            missing.append("take_profit_price")
        if not _is_positive_num(s.get("stop_loss_price")):
            missing.append("stop_loss_price")
        return missing

    if intent == "open":
        if not _is_positive_int(s.get("qty")):
            missing.append("qty")
    elif intent == "close":
        if not _is_positive_int(s.get("qty")) and not bool(s.get("close_all")):
            missing.append("close_qty")

    has_px_mode = bool(s.get("use_realtime_bbo")) or bool(str(s.get("price_mode") or "").strip())
    has_lmt = _is_positive_num(s.get("limit_price"))
    if order_type == "LMT":
        if not has_lmt and not has_px_mode:
            missing.append("limit_price")
    elif order_type in {"STP LMT", "LIT"}:
        if not _is_positive_num(s.get("stop_price")):
            missing.append("stop_price")
        if not has_lmt and not has_px_mode:
            missing.append("limit_price")
    elif order_type == "TRAIL LIMIT":
        if not _is_positive_num(s.get("trailing_percent")) and not _is_positive_num(s.get("trail_amount")):
            missing.append("trail_value")

    if s.get("want_tp") and not _is_positive_num(s.get("take_profit_price")):
        missing.append("take_profit_price")
    if s.get("want_sl") and not _is_positive_num(s.get("stop_loss_price")):
        missing.append("stop_loss_price")

    return missing


def _fmt_num_short(val: Any) -> str:
    try:
        fv = float(val)
    except (TypeError, ValueError, OverflowError):
        return str(val or "")
    if not math.isfinite(fv):
        return ""
    if abs(fv - round(fv)) <= 1e-6:
        return str(int(round(fv)))
    return f"{fv:.2f}".rstrip("0").rstrip(".")


def _slot_label(slot: str, slots: dict[str, Any]) -> str:
    sec_type = str(slots.get("sec_type") or "STK").strip().upper()
    unit = "张" if sec_type == "OPT" else "股"
    mapping = {
        "symbol": "哪只股票",
        "side": "买入还是卖出",
        "expiry": "到期日",
        "strike": "行权价",
        "right": "看涨还是看跌",
        "qty": f"多少{unit}",
        "close_qty": f"平仓多少{unit}（或说全平）",
        "limit_price": "限价多少（或说按现价）",
        "stop_price": "触发价多少",
        "trail_value": "追踪回撤比例或金额",
        "take_profit_price": "止盈价多少",
        "stop_loss_price": "止损触发价多少",
        "op": "撤单还是改价",
        "action_target": "几号挂单或哪只股票的挂单",
        "new_limit_price": "新限价改成多少",
        "range_bounds": "预计日内最低价和最高价分别是多少",
        "watchlist_op": "加入还是移出自选",
    }
    return mapping.get(slot, slot)


def format_clarify_prompt(
    intent_kind: str,
    slots: dict[str, Any],
    missing: list[str],
    *,
    acknowledged: str = "",
) -> str:
    """生成自然口语化中文追问句，绝不暴露内部字段名。"""
    s = slots or {}
    sym = str(s.get("symbol") or "").strip().upper()
    sec_type = str(s.get("sec_type") or "STK").strip().upper()
    unit = "张" if sec_type == "OPT" else "股"
    side = str(s.get("side") or "").strip().upper()
    intent = str(s.get("intent") or "open").strip().lower()
    side_zh = "平仓" if intent == "close" else ("买入" if side == "BUY" else ("卖出" if side == "SELL" else ""))

    if intent_kind == "open_ticket":
        return f"{acknowledged}请问要打开哪只股票的下单票据？"
    if intent_kind == "watchlist_action":
        wop = str(s.get("watchlist_op") or "").strip().lower()
        act_zh = "移出自选" if wop == "remove" else "加入自选"
        return f"{acknowledged}请问要把哪只股票{act_zh}？"
    if intent_kind == "range_query":
        if "symbol" in missing:
            return f"{acknowledged}请问要测算哪只股票的日内期权区间？"
        return f"{acknowledged}请问预计 {sym} 日内最低价和最高价分别是多少？"
    if intent_kind == "order_action":
        op = str(s.get("op") or "").strip().lower()
        op_zh = "撤销" if op == "cancel" else ("改价" if op == "amend" else "处理")
        if missing == ["new_limit_price"]:
            tgt = f" {int(s['ib_order_id'])} 号挂单" if _is_positive_int(s.get("ib_order_id")) else (f" {sym} 挂单" if sym else "挂单")
            return f"{acknowledged}请问要把{tgt}限价改成多少？"
        if missing == ["action_target"]:
            return f"{acknowledged}请问要{op_zh}几号挂单，或哪只股票的挂单？"
        parts = [_slot_label(m, s) for m in missing[:3]]
        return f"{acknowledged}请问要{op_zh}{'、'.join(parts)}？"

    # order_create
    if not acknowledged:
        known_parts: list[str] = []
        if s.get("use_realtime_bbo") or str(s.get("price_mode") or "") == "natural":
            known_parts.append("按现价")
        elif _is_positive_num(s.get("limit_price")):
            known_parts.append(f"限价 {_fmt_num_short(s['limit_price'])}")
        if side_zh:
            known_parts.append(side_zh)
        if _is_positive_int(s.get("qty")):
            known_parts.append(f"{int(round(float(s['qty'])))} {unit}")
        elif s.get("close_all"):
            known_parts.append("全平")
        if sym:
            known_parts.append(sym)
        if sec_type == "OPT":
            known_parts.append("期权")
        prefix = f"已识别{''.join(known_parts)}，" if known_parts else ""
    else:
        prefix = acknowledged

    if missing == ["qty"]:
        return f"{prefix}请问{side_zh or '交易'}多少{unit}？"
    if missing == ["close_qty"]:
        return f"{prefix}请问平仓多少{unit}，还是全部平仓？"
    if missing == ["limit_price"]:
        return f"{prefix}请问限价多少，还是按现价？"
    if missing == ["symbol"]:
        return f"{prefix}请问是哪只股票？"
    if missing == ["side"]:
        return f"{prefix}请问是买入还是卖出？"

    asks = [_slot_label(m, s) for m in missing[:3]]
    if len(missing) > 3:
        asks.append("其余合约要素")
    return f"{prefix}请问{'、'.join(asks)}？"


def _spoken_numbers(norm: str) -> list[float]:
    nums: list[float] = []
    for tok in re.findall(r"[0-9]+(?:\.[0-9]+)?", norm):
        try:
            fv = float(tok)
        except (ValueError, OverflowError):
            continue
        if math.isfinite(fv) and fv <= 1e12:
            nums.append(fv)
    return nums


def _num_in_list(val: Any, nums: list[float]) -> bool:
    if val in (None, "", 0):
        return True
    try:
        fv = float(val)
    except (TypeError, ValueError, OverflowError):
        return False
    if not math.isfinite(fv):
        return False
    return any(abs(fv - x) <= 1e-4 for x in nums)


def all_spoken_numbers_accounted(utterance: str, slots: dict[str, Any]) -> bool:
    """检查原话中出现的数字是否已被当前已知槽位全部覆盖（避免遗漏口语数字）。"""
    norm = normalize_spoken_text(utterance)
    # 剥离日期串中的数字（如 20261218 / 12月19日）
    scrubbed = re.sub(r"(?<!\d)20\d{6}(?!\d)|\d{1,2}\s*月\s*\d{1,2}\s*[日号]?", " ", norm)
    spoken = _spoken_numbers(scrubbed)
    if not spoken:
        return True
    slot_vals: list[float] = []
    for k in (
        "qty",
        "limit_price",
        "stop_price",
        "strike",
        "take_profit_price",
        "stop_loss_price",
        "stop_loss_limit",
        "trailing_percent",
        "trail_amount",
        "ib_order_id",
        "new_limit_price",
        "low_price",
        "high_price",
    ):
        v = slots.get(k)
        if _is_positive_num(v):
            slot_vals.append(float(v))
    for cond in (slots.get("conditions") or []):
        if isinstance(cond, dict) and cond.get("v") not in (None, ""):
            try:
                cv = abs(float(cond["v"]))
                if math.isfinite(cv) and cv > 0:
                    slot_vals.append(cv)
            except (TypeError, ValueError, OverflowError):
                pass
    ut = slots.get("underlying_trigger")
    if isinstance(ut, dict) and _is_positive_num(ut.get("price")):
        slot_vals.append(float(ut["price"]))
    for num in spoken:
        if not any(abs(num - sv) <= 1e-4 for sv in slot_vals):
            return False
    return True


def _extract_symbol_only(utterance: str, names: dict[str, CompanyName]) -> str:
    norm = normalize_spoken_text(utterance)
    sym = _find_symbol(norm, names or {}, "", allow_default_symbol=False)
    if sym:
        return sym
    for zh, s in _COMMON_ZH.items():
        if zh in utterance and s:
            return str(s).upper()
    for key, entry in (names or {}).items():
        zh = str(getattr(entry, "zh", "") or "").strip()
        if zh and zh in utterance:
            return str(key or "").upper()
    for m in _TICKER.finditer(utterance.upper()):
        tok = m.group(1).upper()
        if tok and tok not in _SKIP_TICKERS:
            return tok
    return ""


def _extract_price_mode(norm: str) -> tuple[str, bool]:
    upper_norm = norm.upper()
    if re.search(r"买[一1](?:价)?(?![0-9股张手份])", norm) or re.search(r"\bBID\b", upper_norm):
        return "bid", True
    if re.search(r"卖[一1](?:价)?(?![0-9股张手份])", norm) or re.search(r"\bASK\b", upper_norm):
        return "ask", True
    if "对手价" in norm or re.search(r"\bNATURAL\b", upper_norm):
        return "natural", True
    if "中间价" in norm or "中位价" in norm or re.search(r"\bMID\b", upper_norm):
        return "mid", True
    if _HAS_REALTIME_NOW_PX_RE.search(norm):
        return "natural", True
    return "", False


def extract_initial_partial_draft(
    text: str,
    *,
    parsed_vo: dict[str, Any] | None,
    names: dict[str, CompanyName],
    frozen_symbol: str,
    now: datetime | None = None,
) -> tuple[str, dict[str, Any], bool] | None:
    """从首轮残缺口令提取 (intent_kind, slots, symbol_was_implicit)；非可追问缺参句返回 None。"""
    raw = str(text or "").strip()
    if "自动交易" in raw:  # 填计划缺什么由 AI 追问，不当成缺参的订单
        return None
    norm = normalize_spoken_text(raw)
    explicit_sym = _extract_symbol_only(raw, names)
    sym = explicit_sym or (frozen_symbol if frozen_symbol else "")
    sym_implicit = bool(not explicit_sym and sym)

    # 1) 打开票据缺标的 / 自选缺标的
    if _OPEN_TICKET_ONLY_RE.match(raw) and not sym:
        return "open_ticket", {}, False
    if _WATCHLIST_ADD_ONLY_RE.match(raw) and not sym:
        return "watchlist_action", {"watchlist_op": "add"}, False
    if _WATCHLIST_REM_ONLY_RE.match(raw) and not sym:
        return "watchlist_action", {"watchlist_op": "remove"}, False

    # 2) 改单 / 撤单缺目标或新限价
    is_amend = bool(_AMEND_CUE_RE.search(norm))
    is_cancel = bool(_CANCEL_ORDER_CUE_RE.search(norm)) and "买入" not in norm and "卖出" not in norm
    if is_amend or is_cancel:
        op = "amend" if is_amend else "cancel"
        act_slots: dict[str, Any] = {"op": op}
        if sym:
            act_slots["symbol"] = sym
        oid_m = _ORDER_ID_RE.search(norm)
        if oid_m:
            oid_str = oid_m.group(1) or oid_m.group(2)
            if oid_str and int(oid_str) > 0:
                act_slots["ib_order_id"] = int(oid_str)
        if op == "amend":
            px_m = _AMEND_NEW_PX_RE.search(norm) or _extract_limit_match(norm)
            if px_m:
                act_slots["new_limit_price"] = float(px_m.group(1))
        if compute_missing_slots("order_action", act_slots):
            return "order_action", act_slots, sym_implicit

    # 3) 日内区间期权测算缺高低点或标的
    if _RANGE_CUE_RE.search(norm):
        rq_slots: dict[str, Any] = {}
        if sym:
            rq_slots["symbol"] = sym
        pair_m = _RANGE_PAIR.search(norm) or _NUM_BOTH_PAIR.search(norm)
        if pair_m:
            a, b = float(pair_m.group(1)), float(pair_m.group(2))
            if a > 0 and b > 0 and abs(a - b) > 1e-6:
                rq_slots["low_price"] = min(a, b)
                rq_slots["high_price"] = max(a, b)
        else:
            lm = _RANGE_LOW.search(norm)
            hm = _RANGE_HIGH.search(norm)
            if lm:
                rq_slots["low_price"] = float(lm.group(1))
            if hm:
                rq_slots["high_price"] = float(hm.group(1))
        if compute_missing_slots("range_query", rq_slots):
            return "range_query", rq_slots, sym_implicit

    # 4) 买卖/平仓/期权订单残缺要素
    partial = dict((parsed_vo or {}).get("partial") or {}) if isinstance(parsed_vo, dict) else {}
    is_opt = _is_option_utterance(norm) or str(partial.get("sec_type") or "").upper() == "OPT"
    price_mode, use_bbo = _extract_price_mode(norm)
    side_text = re.sub(
        r"买[一1](?:价)?(?![0-9股张手份])|卖[一1](?:价)?(?![0-9股张手份])|\b(?:BID|ASK|NATURAL|MID)\b|对手价|中间价|中位价",
        "",
        norm,
        flags=re.IGNORECASE,
    )
    is_close = any(w in side_text for w in ("平仓", "清仓", "全平"))
    has_buy = any(w in side_text for w in ("买入", "买", "做多", "开多"))
    has_sell = any(w in side_text for w in ("卖出", "卖", "做空", "开空"))

    if not partial and not (is_close or has_buy or has_sell or is_opt):
        return None

    slots: dict[str, Any] = {
        "symbol": str(partial.get("symbol") or sym or "").strip().upper(),
        "sec_type": "OPT" if is_opt else (str(partial.get("sec_type") or "STK").strip().upper() or "STK"),
        "side": str(partial.get("side") or "").strip().upper(),
        "intent": str(partial.get("intent") or ("close" if is_close else "open")).strip().lower() or "open",
        "order_type": str(partial.get("order_type") or "LMT").strip().upper() or "LMT",
        "qty": partial.get("qty"),
        "limit_price": partial.get("limit_price"),
        "stop_price": partial.get("stop_price"),
        "take_profit_price": partial.get("take_profit_price"),
        "stop_loss_price": partial.get("stop_loss_price"),
        "stop_loss_limit": partial.get("stop_loss_limit"),
        "trailing_percent": partial.get("trailing_percent"),
        "trail_amount": partial.get("trail_amount"),
        "lmt_price_offset": partial.get("lmt_price_offset"),
        "trail_stop_price": partial.get("trail_stop_price"),
        "expiry": str(partial.get("expiry") or "").strip(),
        "strike": partial.get("strike"),
        "right": str(partial.get("right") or "").strip().upper(),
        "price_mode": str(partial.get("price_mode") or "").strip().lower(),
        "tif": str(partial.get("tif") or "DAY").strip().upper() or "DAY",
        "outside_rth": bool(partial.get("outside_rth") or (any(k in norm for k in ("盘前", "盘后", "夜盘", "盘外", "全时段")) and not is_opt)),
        "conditions": list(partial.get("conditions") or []) if isinstance(partial.get("conditions"), list) else [],
        "underlying_trigger": dict(partial["underlying_trigger"]) if isinstance(partial.get("underlying_trigger"), dict) else None,
    }
    if not slots["side"]:
        if has_buy and not has_sell:
            slots["side"] = "BUY"
        elif has_sell and not has_buy:
            slots["side"] = "SELL"
    if is_close and _CLOSE_ALL_RE.search(raw):
        slots["close_all"] = True

    if slots["qty"] in (None, "", 0):
        qm = (_QTY_OPT if is_opt else _QTY_STK).search(norm) or _QTY_OPT.search(norm) or _QTY_STK.search(norm)
        if qm:
            slots["qty"] = int(round(float(qm.group(1)))) if _is_positive_int(qm.group(1)) else float(qm.group(1))
    elif _is_positive_int(slots["qty"]):
        slots["qty"] = int(round(float(slots["qty"])))

    if not _is_positive_num(slots["limit_price"]):
        lm = _extract_limit_match(norm)
        if lm:
            slots["limit_price"] = float(lm.group(1))
        elif slots["order_type"] == "LMT" and not price_mode:
            colloq_px = _extract_colloquial_limit_px(norm, symbol=slots["symbol"], is_opt=is_opt)
            if colloq_px is not None:
                slots["limit_price"] = float(colloq_px)

    if not _is_positive_num(slots["limit_price"]) and price_mode:
        slots["price_mode"] = price_mode
        if use_bbo:
            slots["use_realtime_bbo"] = True

    if is_opt:
        if not slots["expiry"]:
            slots["expiry"] = extract_expiry(norm, now=now)
        if not slots["right"]:
            slots["right"] = "C" if _OPT_RIGHT_C.search(norm) else ("P" if _OPT_RIGHT_P.search(norm) else "")
        if not _is_positive_num(slots["strike"]):
            sm = _OPT_STRIKE.search(norm) or _STRIKE_WORD_RE.search(norm)
            if sm:
                slots["strike"] = float(sm.group(1))

    if "止盈" in norm and not _is_positive_num(slots.get("take_profit_price")):
        tp_m = _TAKE_PROFIT.search(norm)
        if tp_m:
            slots["take_profit_price"] = float(tp_m.group(1))
        else:
            slots["want_tp"] = True
    if "止损" in norm and slots["order_type"] == "LMT" and not _is_positive_num(slots.get("stop_loss_price")):
        sl_m = _STOP_TRIG.search(norm)
        if sl_m:
            slots["stop_loss_price"] = float(sl_m.group(1))
            sl_lmt_m = _STOP_LIMIT.search(norm)
            slots["stop_loss_limit"] = float(sl_lmt_m.group(1)) if sl_lmt_m else float(sl_m.group(1))
        else:
            slots["want_sl"] = True

    missing = compute_missing_slots("order_create", slots)
    if not missing:
        return None
    # 至少已明确至少 1 项有效交易意图（标的/方向/数量/价格/期权），避免把纯噪音当追问
    has_anchor = any(
        [
            bool(slots["symbol"]),
            bool(slots["side"]),
            slots["intent"] == "close",
            _is_positive_int(slots.get("qty")),
            _is_positive_num(slots.get("limit_price")),
            bool(slots.get("use_realtime_bbo")),
            is_opt,
        ]
    )
    if not has_anchor:
        return None
    eff_implicit = bool(slots["symbol"] and not explicit_sym and slots["symbol"] == frozen_symbol)
    return "order_create", slots, eff_implicit


def extract_probe_turn_delta(
    utterance: str,
    *,
    draft: ProbeDraft,
    names: dict[str, CompanyName],
    frozen_symbol: str = "",
    now: datetime | None = None,
) -> tuple[dict[str, Any], str, str]:
    """从追问答复中提取本轮新增槽位 delta，返回 (delta, acknowledged_prefix, soft_warning)。"""
    raw = str(utterance or "").strip()
    if raw:
        raw = re.sub(r"(?<![A-Za-z0-9.])([A-Za-z](?:[\s.·-]+[A-Za-z]){1,4})(?![A-Za-z0-9])", lambda m: re.sub(r"[\s.·-]+", "", m.group(1)).upper(), raw)
    norm = normalize_spoken_text(raw)
    missing = list(draft.missing_slots or compute_missing_slots(draft.intent_kind, draft.slots))
    primary = missing[0] if missing else ""
    delta: dict[str, Any] = {}
    ack_parts: list[str] = []

    # 追问价格时若用户答裸市价，不销毁草稿，软提示请报限价或现价
    if primary in {"limit_price", "new_limit_price"} and (
        _NAKED_MKT_RE.search(norm) or (_HAS_MKT_WORD_RE.search(norm) and not _HAS_PROTECT_LIMIT_RE.search(norm))
    ):
        return {}, "", "语音委托不支持无保护市价单，请报出具体限价，或说「现价」按实时买卖一挂单。"

    is_opt = str(draft.slots.get("sec_type") or "STK").upper() == "OPT" or _is_option_utterance(norm)
    unit = "张" if is_opt else "股"

    # 0) 冲突标的守门（F8）：即使草稿已有标的，若本轮显式提到另一只股票，拒绝静默合并到旧标的
    cur_sym = str(draft.slots.get("symbol") or "").strip().upper()
    explicit_sym_turn = _extract_symbol_only(raw, names)
    if cur_sym and explicit_sym_turn and explicit_sym_turn != cur_sym:
        return {}, "", f"当前正在补充 {cur_sym}，检测到您提到了另一只股票 {explicit_sym_turn}；如需更换标的请先说「算了」取消后再重新下达指令。"

    # 1) 标的
    if "symbol" in missing or "action_target" in missing:
        sym = explicit_sym_turn
        if not sym and _DEICTIC_RE.search(raw) and frozen_symbol:
            sym = frozen_symbol
        if sym:
            delta["symbol"] = sym
            ack_parts.append(sym)

    # 2) 方向 / 动作
    if "side" in missing:
        if any(w in norm for w in ("买入", "买", "做多", "开多")) and not any(w in norm for w in ("卖出", "卖", "做空")):
            delta["side"] = "BUY"
            ack_parts.append("买入")
        elif any(w in norm for w in ("卖出", "卖", "做空", "开空")) and not any(w in norm for w in ("买入", "买", "做多")):
            delta["side"] = "SELL"
            ack_parts.append("卖出")
        elif any(w in norm for w in ("平仓", "清仓", "全平")):
            delta["intent"] = "close"
            if _CLOSE_ALL_RE.search(raw):
                delta["close_all"] = True
            ack_parts.append("平仓")

    if "op" in missing:
        if _AMEND_CUE_RE.search(norm):
            delta["op"] = "amend"
            ack_parts.append("改价")
        elif _CANCEL_ORDER_CUE_RE.search(norm):
            delta["op"] = "cancel"
            ack_parts.append("撤单")

    if "watchlist_op" in missing:
        if any(w in norm for w in ("加入", "添加", "加进", "关注")):
            delta["watchlist_op"] = "add"
        elif any(w in norm for w in ("移除", "删掉", "删除", "移出", "取消")):
            delta["watchlist_op"] = "remove"

    # 3) 期权要素
    if "expiry" in missing:
        exp = extract_expiry(norm, now=now)
        if exp:
            delta["expiry"] = exp
            ack_parts.append(f"到期 {exp}")
    if "right" in missing:
        if _OPT_RIGHT_C.search(norm):
            delta["right"] = "C"
            ack_parts.append("看涨")
        elif _OPT_RIGHT_P.search(norm):
            delta["right"] = "P"
            ack_parts.append("看跌")
    if "strike" in missing:
        sm = _OPT_STRIKE.search(norm) or _STRIKE_WORD_RE.search(norm)
        if sm and _is_positive_num(sm.group(1)):
            delta["strike"] = float(sm.group(1))
            ack_parts.append(f"行权价 {_fmt_num_short(delta['strike'])}")

    # 4) 明确带单位的数量 / 全平
    if "close_qty" in missing and _CLOSE_ALL_RE.search(raw):
        delta["close_all"] = True
        ack_parts.append("全平")
    if "qty" in missing or "close_qty" in missing:
        qm = (_QTY_OPT if is_opt else _QTY_STK).search(norm) or _QTY_OPT.search(norm) or _QTY_STK.search(norm)
        if qm and _is_positive_int(qm.group(1)):
            delta["qty"] = int(round(float(qm.group(1))))
            ack_parts.append(f"{delta['qty']} {unit}")

    # 5) 明确价格 / 现价 / 止盈止损 / 追踪 / 区间 / 委托号
    if "limit_price" in missing:
        lm = _extract_limit_match(norm)
        if lm and _is_positive_num(lm.group(1)):
            delta["limit_price"] = float(lm.group(1))
            delta["use_realtime_bbo"] = False
            delta["price_mode"] = ""
            ack_parts.append(f"限价 {_fmt_num_short(delta['limit_price'])}")
        else:
            pm, bbo = _extract_price_mode(norm)
            if pm:
                delta["price_mode"] = pm
                delta["use_realtime_bbo"] = bbo
                ack_parts.append("按现价" if pm == "natural" else pm)
            else:
                cpx = _extract_colloquial_limit_px(norm, symbol=str(draft.slots.get("symbol") or ""), is_opt=is_opt)
                if cpx is not None:
                    delta["limit_price"] = float(cpx)
                    ack_parts.append(f"限价 {_fmt_num_short(cpx)}")

    if "new_limit_price" in missing:
        am = _AMEND_NEW_PX_RE.search(norm) or _extract_limit_match(norm)
        if am and _is_positive_num(am.group(1)):
            delta["new_limit_price"] = float(am.group(1))
            ack_parts.append(f"新限价 {_fmt_num_short(delta['new_limit_price'])}")
        else:
            cpx = _extract_colloquial_limit_px(norm, symbol=str(draft.slots.get("symbol") or ""), is_opt=is_opt)
            if cpx is not None:
                delta["new_limit_price"] = float(cpx)
                ack_parts.append(f"新限价 {_fmt_num_short(cpx)}")

    if "stop_price" in missing:
        tm = _STOP_TRIG.search(norm) or _TRIGGER.search(norm)
        if tm and _is_positive_num(tm.group(1)):
            delta["stop_price"] = float(tm.group(1))
            ack_parts.append(f"触发价 {_fmt_num_short(delta['stop_price'])}")

    if "take_profit_price" in missing:
        tp = _TAKE_PROFIT.search(norm)
        if tp and _is_positive_num(tp.group(1)):
            delta["take_profit_price"] = float(tp.group(1))
            ack_parts.append(f"止盈 {_fmt_num_short(delta['take_profit_price'])}")

    if "stop_loss_price" in missing:
        sl = _STOP_TRIG.search(norm)
        if sl and _is_positive_num(sl.group(1)):
            delta["stop_loss_price"] = float(sl.group(1))
            sl_lmt = _STOP_LIMIT.search(norm)
            delta["stop_loss_limit"] = float(sl_lmt.group(1)) if sl_lmt else float(sl.group(1))
            ack_parts.append(f"止损 {_fmt_num_short(delta['stop_loss_price'])}")

    if "trail_value" in missing:
        tpct = _TRAIL_PCT.search(norm)
        tamt = _TRAIL_AMT.search(norm)
        if tpct and _is_positive_num(tpct.group(1)):
            delta["trailing_percent"] = float(tpct.group(1))
            ack_parts.append(f"回撤 {_fmt_num_short(delta['trailing_percent'])}%")
        elif tamt and _is_positive_num(tamt.group(1)):
            delta["trail_amount"] = float(tamt.group(1))
            ack_parts.append(f"回撤 {_fmt_num_short(delta['trail_amount'])}")

    if "action_target" in missing:
        oid_m = _ORDER_ID_RE.search(norm)
        if oid_m:
            oid_str = oid_m.group(1) or oid_m.group(2)
            if oid_str and int(oid_str) > 0:
                delta["ib_order_id"] = int(oid_str)
                ack_parts.append(f"{oid_str} 号挂单")

    if "range_bounds" in missing:
        pair_m = _RANGE_PAIR.search(norm) or _NUM_BOTH_PAIR.search(norm)
        if pair_m:
            a, b = float(pair_m.group(1)), float(pair_m.group(2))
            if a > 0 and b > 0 and abs(a - b) > 1e-6:
                delta["low_price"] = min(a, b)
                delta["high_price"] = max(a, b)
                ack_parts.append(f"区间 {_fmt_num_short(min(a, b))} 到 {_fmt_num_short(max(a, b))}")
        else:
            lm = _RANGE_LOW.search(norm)
            hm = _RANGE_HIGH.search(norm)
            if lm and _is_positive_num(lm.group(1)):
                delta["low_price"] = float(lm.group(1))
            if hm and _is_positive_num(hm.group(1)):
                delta["high_price"] = float(hm.group(1))
            if "low_price" not in delta and "high_price" not in delta:
                nums_r = _spoken_numbers(norm)
                if len(nums_r) == 2 and nums_r[0] > 0 and nums_r[1] > 0 and abs(nums_r[0] - nums_r[1]) > 1e-6:
                    delta["low_price"] = min(nums_r[0], nums_r[1])
                    delta["high_price"] = max(nums_r[0], nums_r[1])

    # 6) 极简裸数字回答（F1+F9）：仅当本轮未识别到盘口报价模式、剥离买一/卖一与日期后无盘口词且仅含 1 个有限正数时才按 primary 消歧
    has_price_mode_delta = bool(delta.get("price_mode") or delta.get("use_realtime_bbo"))
    has_any_bbo_word = bool(_extract_price_mode(norm)[0])
    scrubbed_date = re.sub(
        r"(?<!\d)20\d{6}(?!\d)|\d{1,2}\s*月\s*\d{1,2}\s*[日号]?|买[一1](?:价)?(?![0-9股张手份])|卖[一1](?:价)?(?![0-9股张手份])",
        " ",
        norm,
    )
    raw_num_tokens = re.findall(r"[0-9]+(?:\.[0-9]+)?", scrubbed_date)
    if len(raw_num_tokens) == 1 and not has_price_mode_delta and not has_any_bbo_word:
        try:
            val = float(raw_num_tokens[0])
        except (ValueError, OverflowError):
            val = float("inf")
        if not math.isfinite(val) or val <= 0 or val > 1e12:
            return {}, "", "数值超出合理范围，请重新报出有效数字。"
        if primary in {"qty", "close_qty"} and "qty" not in delta and not _PRICE_UNIT_CUE_RE.search(norm):
            if abs(val - round(val)) <= 1e-6:
                delta["qty"] = int(round(val))
                ack_parts.append(f"{delta['qty']} {unit}")
            else:
                return {}, "", f"数量必须为正整数，请重新报出{unit}数。"
        elif (
            primary in {"limit_price", "new_limit_price", "stop_price", "take_profit_price", "stop_loss_price", "strike"}
            and primary not in delta
            and not _QTY_UNIT_CUE_RE.search(norm)
        ):
            delta[primary] = float(val)
            if primary == "stop_loss_price":
                delta["stop_loss_limit"] = float(val)
            if primary == "limit_price":
                delta["use_realtime_bbo"] = False
                delta["price_mode"] = ""
            ack_parts.append(_fmt_num_short(val))
        elif primary == "action_target" and "ib_order_id" not in delta and "symbol" not in delta and abs(val - round(val)) <= 1e-6:
            delta["ib_order_id"] = int(round(val))
            ack_parts.append(f"{delta['ib_order_id']} 号挂单")

    ack = f"收到{' '.join(ack_parts)}，" if ack_parts else ""
    return delta, ack, ""


def validate_and_merge_delta(
    draft: ProbeDraft,
    delta: dict[str, Any],
    *,
    utterance: str,
    names: dict[str, CompanyName],
    frozen_symbol: str = "",
) -> tuple[bool, str]:
    """对本轮新增 delta 做单轮原话溯源 + 合并后止盈/止损单调性校验；通过则原地合并进 draft.slots。"""
    if not delta:
        return True, ""
    utterance = re.sub(r"(?<![A-Za-z0-9.])([A-Za-z](?:[\s.·-]+[A-Za-z]){1,4})(?![A-Za-z0-9])", lambda m: re.sub(r"[\s.·-]+", "", m.group(1)).upper(), str(utterance or ""))
    norm = normalize_spoken_text(utterance)
    scrubbed_date = re.sub(r"(?<!\d)20\d{6}(?!\d)|\d{1,2}\s*月\s*\d{1,2}\s*[日号]?", " ", norm)
    spoken_nums = _spoken_numbers(scrubbed_date)

    # 1) 单轮标的溯源
    if "symbol" in delta and delta["symbol"]:
        sym_u = str(delta["symbol"]).strip().upper()
        explicit = _extract_symbol_only(utterance, names)
        if explicit and explicit != sym_u:
            return False, "本轮识别到的股票代码与原话不一致，请重新报出股票代码。"
        if not explicit and not (_DEICTIC_RE.search(utterance) and frozen_symbol and sym_u == frozen_symbol.upper()):
            return False, "未在原话中识别到明确股票代码，请说出美股代码或中文名。"

    # 2) 单轮数字溯源
    for field_name, label in (
        ("qty", "数量"),
        ("limit_price", "限价"),
        ("new_limit_price", "新限价"),
        ("stop_price", "触发价"),
        ("strike", "行权价"),
        ("take_profit_price", "止盈价"),
        ("stop_loss_price", "止损价"),
        ("stop_loss_limit", "止损限价"),
        ("ib_order_id", "委托号"),
        ("low_price", "低点价"),
        ("high_price", "高点价"),
    ):
        val = delta.get(field_name)
        if val not in (None, "", 0) and not _num_in_list(val, spoken_nums):
            return False, f"本轮识别到的{label}（{val}）未出现在原话中，请重新报出。"

    # 3) 合并预演 + 止盈/限价/止损方向单调性校验（若倒挂仅拒收本轮倒挂槽位，不销毁整单草稿）
    merged = dict(draft.slots)
    merged.update(delta)
    side_u = str(merged.get("side") or "").strip().upper()
    lmt = merged.get("limit_price")
    tp_v = merged.get("take_profit_price")
    sl_v = merged.get("stop_loss_price")
    if side_u == "BUY" and _is_positive_num(lmt):
        if _is_positive_num(tp_v) and float(tp_v) <= float(lmt):
            return False, f"买入限价 {_fmt_num_short(lmt)} 时止盈价必须高于限价，请重新报出止盈价。"
        if _is_positive_num(sl_v) and float(sl_v) >= float(lmt):
            return False, f"买入限价 {_fmt_num_short(lmt)} 时止损价必须低于限价，请重新报出止损价。"
    elif side_u == "SELL" and _is_positive_num(lmt) and str(merged.get("sec_type") or "STK").upper() == "STK":
        if _is_positive_num(tp_v) and float(tp_v) >= float(lmt):
            return False, f"卖出限价 {_fmt_num_short(lmt)} 时止盈价必须低于限价，请重新报出止盈价。"
        if _is_positive_num(sl_v) and float(sl_v) <= float(lmt):
            return False, f"卖出限价 {_fmt_num_short(lmt)} 时止损价必须高于限价，请重新报出止损价。"

    draft.slots = merged
    if "symbol" in delta and delta["symbol"]:
        draft.symbol_was_implicit = False
    if str(utterance or "").strip():
        draft.utterance_history.append(str(utterance).strip()[:120])
    draft.turn_count += 1
    draft.version += 1
    draft.missing_slots = compute_missing_slots(draft.intent_kind, draft.slots)
    return True, ""
