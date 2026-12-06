"""峰哥挂单规则（YAML）。没有 owner_confirmed_at 或未启用的规则不生效。

本模块只产出草稿意向，不调用任何下单接口。
默认文件里没有启用的真实规则，引擎可以空跑。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import yaml

from ibkr_engine.clock import ET
from ibkr_engine.ib.protocol import ContractSpec
from ibkr_engine.models import OrderIntent, Position, Quote
from ibkr_engine.order_policy import (
    HOW_TO_PLACE_ZH,
    MARGIN_UNAVAILABLE_ZH,
    apply_order_policy,
    forbidden_keys,
)

# 规则里如果把这项写成 false，整条作废。生效规则一律视为 true。
OWNER_ACTION_KEY = "requires_owner_action"


def _utc(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def quote_is_fresh(quote: Quote | None, now: datetime, max_age_sec: float) -> bool:
    """没有时间戳，或年龄超过上限，都算出新草稿的行情过期。"""
    if quote is None or quote.ts is None:
        return False
    ts = _utc(quote.ts)
    age = (_utc(now) - ts).total_seconds()
    return 0 <= age <= max_age_sec


def price_crossed(prev: float | None, curr: float, op: str, level: float) -> bool:
    """价格穿越。没有上一次价格时不触发，避免启动或睡醒补发。"""
    if prev is None:
        return False
    if op in {">=", ">"}:
        return prev < level <= curr
    if op in {"<=", "<"}:
        return prev > level >= curr
    return False


def _as_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "y", "on"}:
        return True
    if text in {"0", "false", "no", "n", "off", ""}:
        return False
    return default


class OrderRulesStrategy:
    """读取 order_rules_v1。example=False，出草稿前要求行情新鲜。"""

    example = False
    requires_fresh_quotes = True

    def __init__(self, path: Path | None = None, raw: dict[str, Any] | None = None) -> None:
        if raw is None:
            if path is None or not Path(path).is_file():
                raw = {}
            else:
                loaded = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
                raw = loaded if isinstance(loaded, dict) else {}
        meta = raw.get("meta") or {}
        self.id = str(meta.get("id") or "owner_rules")
        self.title = str(meta.get("title") or "峰哥挂单规则")
        self.custodian = str(meta.get("custodian") or "IB Hong Kong")
        self.path = Path(path) if path else None
        self._raw_rules = list(raw.get("rules") or [])
        self._parsed = [self._parse_rule(item) for item in self._raw_rules if isinstance(item, dict)]

    def universe(self) -> list[ContractSpec]:
        out: list[ContractSpec] = []
        for rule in self._parsed:
            if not rule["effective"]:
                continue
            out.append(
                ContractSpec(
                    symbol=rule["symbol"],
                    con_id=int(rule["con_id"]),
                    sec_type=rule["sec_type"],
                    exchange=rule["exchange"],
                    currency=rule["currency"],
                )
            )
        return out

    def rules_public(self) -> list[dict[str, Any]]:
        rows = []
        for rule in self._parsed:
            rows.append(
                {
                    "rule_id": rule["rule_id"],
                    "title": rule["title"],
                    "enabled": rule["enabled"],
                    "effective": rule["effective"],
                    "inactive_reason": rule["inactive_reason"],
                    "symbol": rule["symbol"],
                    "sec_type": rule["sec_type"],
                    "mode": rule["mode"],
                    "con_id": rule["con_id"],
                }
            )
        return rows

    def build_intents(
        self,
        quotes: list[Quote] | dict[str, Quote],
        positions: list[Position] | dict[str, Position],
        *,
        clock,
        daily_pnl: float = 0.0,
        cfg,
        store,
    ) -> list[OrderIntent]:
        del daily_pnl  # 风控在 runtime 里做，这里不重复拦
        now = clock.now_utc()
        pos_list = list(positions.values()) if isinstance(positions, dict) else list(positions)
        quote_list = list(quotes.values()) if isinstance(quotes, dict) else list(quotes)
        by_con = {q.con_id: q for q in quote_list if q.con_id}
        by_symbol = {q.symbol.upper(): q for q in quote_list}
        intents: list[OrderIntent] = []
        max_age = float(getattr(cfg, "quote_max_age_sec", 120.0))
        for rule in self._parsed:
            if not rule["effective"]:
                continue
            quote = by_con.get(int(rule["con_id"])) or by_symbol.get(rule["symbol"])
            if quote and quote.con_id and int(quote.con_id) != int(rule["con_id"]):
                continue
            if not quote_is_fresh(quote, now, max_age):
                continue
            fired, note = self._fired(rule, quote, pos_list, now, store)
            if not fired:
                continue
            intent = self._intent(rule, quote, pos_list, now, note, cfg)
            if intent is not None:
                intents.append(intent)
        return intents

    def _fired(self, rule: dict[str, Any], quote: Quote, positions: list[Position], now: datetime, store) -> tuple[bool, str]:
        mode = rule["mode"]
        trigger = rule["trigger"]
        kind = str(trigger.get("type") or trigger.get("kind") or "").strip().lower()
        if mode == "pre_place" and not kind:
            return True, "预挂：规则已确认，提前给出挂单草稿。"
        if kind in {"price_cross", "price"}:
            return self._price_cross(rule, quote, trigger, store)
        if kind in {"option_expiry", "expiry"}:
            return self._option_expiry(rule, positions, now, trigger)
        if mode == "pre_place":
            return True, "预挂：规则已确认，提前给出挂单草稿。"
        return False, ""

    def _price_cross(self, rule, quote: Quote, trigger: dict, store) -> tuple[bool, str]:
        field_name = str(trigger.get("field") or trigger.get("price_field") or "LAST").upper()
        if field_name == "MID":
            if quote.bid > 0 and quote.ask > 0:
                px = (quote.bid + quote.ask) / 2.0
            else:
                px = quote.last
        else:
            px = quote.last
        if px <= 0:
            return False, ""
        op = str(trigger.get("op") or trigger.get("comparison") or ">=").strip()
        level = float(trigger.get("level") if trigger.get("level") is not None else trigger.get("price") or 0)
        key = f"px:{rule['rule_id']}"
        prev_raw = store.get_meta(key, "")
        prev = float(prev_raw) if prev_raw else None
        store.set_meta(key, f"{px:.6f}")
        if not price_crossed(prev, px, op, level):
            return False, ""
        return True, f"价格穿越：{field_name} {px:.4f} {op} {level:g}（上一笔 {prev:.4f}）。"

    def _option_expiry(self, rule, positions: list[Position], now: datetime, trigger: dict) -> tuple[bool, str]:
        within = int(trigger.get("within_days") or trigger.get("days") or 0)
        if within < 0:
            return False, ""
        today = _utc(now).astimezone(ET).date()
        for pos in positions:
            if int(pos.con_id or 0) != int(rule["con_id"]):
                continue
            if (pos.sec_type or "").upper() != "OPT":
                continue
            if not pos.expiry:
                continue
            try:
                exp = datetime.fromisoformat(pos.expiry[:10]).date()
            except ValueError:
                continue
            left = (exp - today).days
            if 0 <= left <= within:
                return True, f"期权到期前 {within} 天：距离到期 {left} 天（{pos.expiry}）。"
        return False, ""

    def _intent(self, rule, quote: Quote, positions: list[Position], now: datetime, note: str, cfg) -> OrderIntent | None:
        order = dict(rule["order"])
        qty, target, current, side = self._qty(rule, positions)
        if qty <= 0 or not side:
            return None
        raw_limit = self._raw_limit(order, quote, rule)
        spec = {
            "symbol": rule["symbol"],
            "sec_type": rule["sec_type"],
            "exchange": rule["exchange"],
            "currency": rule["currency"],
            "multiplier": rule["multiplier"],
            "penny_pilot": rule["penny_pilot"],
            "protective_stop": order.get("protective_stop"),
            "overnight": order.get("overnight"),
            "outside_rth": order.get("outside_rth"),
            "order_type": order.get("order_type") or "LMT",
            "tif": order.get("tif") or "DAY",
            "stop_price": order.get("stop_price"),
            "requires_owner_action": True,
        }
        # 把订单模板上的全部键交给策略校验，这样屏蔽类字段也能被扫到。
        spec.update({k: v for k, v in order.items() if k not in spec})
        result = apply_order_policy(spec, now=now, qty=qty, raw_limit=raw_limit)
        if not result.ok:
            return None
        from ibkr_engine.constants import CONFIRM_TTL_MIN

        raw_ttl = int(rule["ttl_min"] or 0)
        if raw_ttl <= 0:
            raw_ttl = int(getattr(cfg, "draft_ttl_min", CONFIRM_TTL_MIN) or CONFIRM_TTL_MIN)
        ttl_min = min(raw_ttl, CONFIRM_TTL_MIN)
        expires = (_utc(now) + timedelta(minutes=ttl_min)).isoformat()
        day = _utc(now).astimezone(ET).date().isoformat()
        key = f"{rule['rule_id']}:{day}:{side}:{qty:g}:{result.limit_price:.4f}:{rule['mode']}"
        contract_zh = ""
        if rule["sec_type"] == "OPT":
            contract_zh = f" 期权 {rule['expiry']} {rule['strike']:g} {rule['right']} 乘数 {result.multiplier:g}。"
        reason = (
            f"【{self.id} / {rule['rule_id']}】{rule['symbol']} {side} {qty:g} "
            f"{result.order_type} {result.limit_price:.2f} {result.tif}。"
            f"{note}{contract_zh} {result.preview_zh}。"
            f"{result.how_to_zh}"
        )
        if result.gtc_reminder_zh:
            reason += " " + result.gtc_reminder_zh
        if result.gap_warning_zh:
            reason += " " + result.gap_warning_zh
        extra = {
            "tif": result.tif,
            "outside_rth": result.outside_rth,
            "sec_type": rule["sec_type"],
            "expiry": rule["expiry"],
            "strike": rule["strike"],
            "right": rule["right"],
            "multiplier": result.multiplier,
            "expires_at": expires,
            "margin_impact_zh": MARGIN_UNAVAILABLE_ZH,
            "how_to_zh": HOW_TO_PLACE_ZH,
            "preview_zh": result.preview_zh,
            "gtc_reminder_zh": result.gtc_reminder_zh,
            "gap_warning_zh": result.gap_warning_zh,
            "stop_price": result.stop_price,
            "mode": rule["mode"],
            "cooldown_sec": int(rule["cooldown_sec"] or getattr(cfg, "draft_cooldown_sec", 1800)),
            "penny_pilot": rule["penny_pilot"],
            "quote": {
                "bid": quote.bid,
                "ask": quote.ask,
                "last": quote.last,
                "ts": _utc(quote.ts).isoformat() if quote.ts else "",
                "delayed": bool(quote.delayed),
            },
            "requires_owner_action": True,
            "copy_line": (
                f"{side} {qty:g} {rule['symbol']} {result.order_type} {result.limit_price:.2f} {result.tif}"
                + (f" 止损触发 {result.stop_price:g}" if result.stop_price else "")
            ),
        }
        return OrderIntent(
            idempotency_key=key,
            strategy_id=self.id,
            rule_id=rule["rule_id"],
            symbol=rule["symbol"],
            con_id=int(rule["con_id"]),
            side=side,
            qty=qty,
            order_type=result.order_type,
            limit_price=result.limit_price,
            reason=reason.strip(),
            target_qty=target,
            current_qty=current,
            notional_usd=result.notional,
            example=False,
            tif=result.tif,
            outside_rth=result.outside_rth,
            sec_type=rule["sec_type"],
            expires_at=expires,
            multiplier=result.multiplier,
            expiry=rule["expiry"],
            strike=float(rule["strike"] or 0),
            right=rule["right"],
            extra=extra,
        )

    def _qty(self, rule: dict[str, Any], positions: list[Position]) -> tuple[float, float, float, str]:
        order = rule["order"]
        current = 0.0
        for pos in positions:
            if int(pos.con_id or 0) == int(rule["con_id"]):
                current = float(pos.qty)
                break
        mode = str(order.get("qty_mode") or "fixed").strip().lower()
        side = str(order.get("side") or "").upper()
        if mode in {"target_minus_position", "target"}:
            target = float(order.get("target_qty") or 0)
            delta = target - current
            if abs(delta) < 1e-9:
                return 0.0, target, current, ""
            return abs(delta), target, current, "BUY" if delta > 0 else "SELL"
        qty = abs(float(order.get("qty") or 0))
        target = current + qty if side == "BUY" else current - qty
        return qty, target, current, side

    def _raw_limit(self, order: dict[str, Any], quote: Quote, rule: dict[str, Any]) -> float:
        mode = str(order.get("limit_mode") or "fixed").strip().lower()
        offset = float(order.get("limit_offset") or 0)
        if mode == "mid_offset":
            if quote.bid > 0 and quote.ask > 0:
                return (quote.bid + quote.ask) / 2.0 + offset
            return quote.last + offset
        if mode in {"trigger_offset", "trigger"}:
            level = float((rule["trigger"] or {}).get("level") or (rule["trigger"] or {}).get("price") or quote.last)
            return level + offset
        fixed = order.get("limit_price")
        if fixed not in (None, ""):
            return float(fixed)
        return quote.last

    def _parse_rule(self, item: dict[str, Any]) -> dict[str, Any]:
        rule_id = str(item.get("rule_id") or item.get("id") or "").strip()
        enabled = _as_bool(item.get("enabled"), False)
        confirmed = str(item.get("owner_confirmed_at") or "").strip()
        try:
            con_id = int(item.get("con_id") or 0)
        except (TypeError, ValueError):
            con_id = 0
        sec_type = str(item.get("sec_type") or "STK").upper()
        reasons: list[str] = []
        if not rule_id:
            reasons.append("缺少 rule_id")
        if not enabled:
            reasons.append("enabled 不是 true")
        if not confirmed:
            reasons.append("没有 owner_confirmed_at")
        if con_id <= 0:
            reasons.append("con_id 必填")
        if OWNER_ACTION_KEY in item and not _as_bool(item.get(OWNER_ACTION_KEY), True):
            reasons.append("requires_owner_action 被写成 false，规则作废")
        if forbidden_keys(item):
            reasons.append("含绕过或屏蔽预防性提示的字段")
        order = item.get("order") or {}
        if not isinstance(order, dict):
            order = {}
            reasons.append("订单模板不是映射")
        if sec_type == "OPT":
            if not item.get("expiry") or item.get("strike") in (None, "") or not item.get("right"):
                reasons.append("期权必须写 expiry、strike、right")
        mode = str(item.get("mode") or "trigger").strip().lower()
        if mode not in {"pre_place", "trigger"}:
            reasons.append("mode 只能是 pre_place 或 trigger")
        trigger = item.get("trigger") or {}
        if not isinstance(trigger, dict):
            trigger = {}
        effective = not reasons
        return {
            "rule_id": rule_id or "(未命名)",
            "title": str(item.get("title") or rule_id or "未命名规则"),
            "enabled": enabled,
            "effective": effective,
            "inactive_reason": "；".join(reasons),
            "symbol": str(item.get("symbol") or "").upper(),
            "con_id": con_id,
            "sec_type": sec_type,
            "exchange": str(item.get("exchange") or ("SMART" if sec_type != "STK" else "SMART")),
            "currency": str(item.get("currency") or "USD"),
            "expiry": str(item.get("expiry") or ""),
            "strike": float(item.get("strike") or 0),
            "right": str(item.get("right") or "").upper(),
            "multiplier": float(item.get("multiplier") or (100 if sec_type == "OPT" else 1)),
            "penny_pilot": _as_bool(item.get("penny_pilot"), False),
            "mode": mode if mode in {"pre_place", "trigger"} else "trigger",
            "trigger": trigger,
            "order": order,
            "ttl_min": int(item.get("ttl_min") or item.get("draft_ttl_min") or 0),
            "cooldown_sec": int(item.get("cooldown_sec") or 0),
        }


def load_strategy(path: Path):
    """按文件格式选择示例策略或挂单规则。缺文件时用空规则，不出草稿。"""
    from ibkr_engine.signal.example_yaml import ExampleYamlStrategy

    if not path.is_file():
        return OrderRulesStrategy(path)
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        return OrderRulesStrategy(path)
    meta = raw.get("meta") or {}
    if str(meta.get("format") or "") == "order_rules_v1":
        return OrderRulesStrategy(path, raw=raw)
    rules = raw.get("rules") or []
    if rules and isinstance(rules[0], dict) and "reference_price" in rules[0]:
        return ExampleYamlStrategy(path)
    if rules and isinstance(rules[0], dict) and ("order" in rules[0] or "rule_id" in rules[0]):
        return OrderRulesStrategy(path, raw=raw)
    if "reference_price" in str(raw):
        return ExampleYamlStrategy(path)
    return OrderRulesStrategy(path, raw=raw)
