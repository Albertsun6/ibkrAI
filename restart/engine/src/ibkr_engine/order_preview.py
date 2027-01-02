"""服务端下单预览绑定与面板 CSRF 安全守卫（preview_id / digest / 同源 + CSRF token）。"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import Request
from fastapi.responses import JSONResponse

from ibkr_engine.order_algo import coerce_tri_bool

PREVIEW_TTL_SEC = 180.0
MAX_PREVIEW_RECORDS = 256

_SIDE_MAP = {
    "BUY": "BUY",
    "SELL": "SELL",
    "买": "BUY",
    "买入": "BUY",
    "卖": "SELL",
    "卖出": "SELL",
}


def _opt_float(val: Any, digits: int = 6) -> float | None:
    if val in (None, ""):
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if num != num:
        return None
    return round(num, digits)


def _opt_int(val: Any) -> int:
    if val in (None, ""):
        return 0
    try:
        return int(round(float(val)))
    except (TypeError, ValueError):
        return 0


def _opt_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val or "").strip().lower() in {"1", "true", "yes", "on"}


def _norm_side(val: Any) -> str:
    return _SIDE_MAP.get(str(val or "").strip().upper(), "")


def _norm_und_trig(val: Any) -> dict[str, Any] | None:
    if not isinstance(val, dict) or val.get("price") in (None, ""):
        return None
    return {
        "op": str(val.get("op") or "le").strip().lower(),
        "price": _opt_float(val.get("price"), 6),
        "trigger_method": _opt_int(val.get("trigger_method")),
        "con_id": _opt_int(val.get("con_id")),
    }


def _norm_conditions(raw: Any, und_trig: Any = None) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if isinstance(und_trig, dict) and und_trig.get("price") not in (None, ""):
        items.append(
            {
                "k": "px",
                "op": str(und_trig.get("op") or "le").strip().lower(),
                "v": _opt_float(und_trig.get("price"), 6),
                "con_id": _opt_int(und_trig.get("con_id")),
                "trigger_method": _opt_int(und_trig.get("trigger_method")),
                "is_underlying": True,
                "conj": "and",
            }
        )
    for cond in list(raw or []):
        if not isinstance(cond, dict):
            continue
        raw_v = cond.get("v") if cond.get("v") not in (None, "") else (cond.get("value") or "")
        k_val = str(cond.get("k") or cond.get("kind") or "").strip().lower()
        v_norm: Any = str(raw_v).strip()
        if k_val in {"px", "pct", "vol", "margin"}:
            f_val = _opt_float(raw_v, 6)
            if f_val is not None:
                v_norm = f_val
        items.append(
            {
                "k": k_val,
                "op": str(cond.get("op") or "ge").strip().lower(),
                "v": v_norm,
                "symbol": str(cond.get("symbol") or "").strip().upper(),
                "con_id": _opt_int(cond.get("con_id")),
                "trigger_method": _opt_int(cond.get("trigger_method")),
                "is_underlying": bool(cond.get("is_underlying")),
                "conj": str(cond.get("conj") or "and").strip().lower(),
            }
        )
    return items


def canonicalize_ticket_payload(raw: dict[str, Any] | None) -> dict[str, Any]:
    """把来自 UI / AI / PreparedTicket 的字段规范化为可做 SHA-256 摘要的字典。"""
    src = dict(raw or {})
    sec = str(src.get("sec_type") or "STK").strip().upper() or "STK"
    limit_val = src.get("limit_price")
    if limit_val in (None, ""):
        limit_val = src.get("price")
    stop_val = src.get("stop_price")
    if stop_val in (None, ""):
        stop_val = src.get("trigger_price")
    offset_val = src.get("lmt_price_offset")
    if offset_val in (None, ""):
        offset_val = src.get("limit_offset")
    order_type = str(src.get("order_type") or "LMT").strip().upper() or "LMT"
    if order_type in {"MKT", "MOC"}:
        limit_norm = None
    else:
        limit_norm = _opt_float(limit_val, 6)
    und_norm = _norm_und_trig(src.get("underlying_trigger"))
    tp_und_norm = _norm_und_trig(src.get("take_profit_underlying_trigger"))
    sl_und_norm = _norm_und_trig(src.get("stop_loss_underlying_trigger"))
    sl_otype_raw = str(src.get("stop_loss_order_type") or "").strip().upper()
    sl_otype_norm = "" if sl_otype_raw in {"", "STP LMT"} else sl_otype_raw
    return {
        "symbol": str(src.get("symbol") or "").strip().upper(),
        "sec_type": sec,
        "con_id": _opt_int(src.get("con_id")),
        "expiry": str(src.get("expiry") or "").replace("-", "").strip() if sec == "OPT" else "",
        "strike": _opt_float(src.get("strike"), 4) if sec == "OPT" else None,
        "right": str(src.get("right") or "").strip().upper()[:1] if sec == "OPT" else "",
        "side": _norm_side(src.get("side")),
        "intent": str(src.get("intent") or "open").strip().lower() or "open",
        "qty": _opt_int(src.get("qty")),
        "order_type": order_type,
        "limit_price": limit_norm,
        "stop_price": _opt_float(stop_val, 6),
        "trailing_percent": _opt_float(src.get("trailing_percent"), 4),
        "trail_amount": _opt_float(src.get("trail_amount"), 6),
        "lmt_price_offset": _opt_float(offset_val, 6),
        "trail_stop_price": _opt_float(src.get("trail_stop_price"), 6),
        "tif": str(src.get("tif") or "DAY").strip().upper() or "DAY",
        "good_till_date": str(src.get("good_till_date") or "").strip(),
        "outside_rth": (
            True
            if str(src.get("trading_session") or "").strip().lower() in {"extended", "24_7"}
            else (
                False
                if str(src.get("trading_session") or "").strip().lower() == "rth"
                else (_opt_bool(src.get("outside_rth")) or _opt_bool(src.get("include_early")))
            )
        ),
        "include_early": (
            True
            if str(src.get("trading_session") or "").strip().lower() == "24_7"
            else (
                False
                if str(src.get("trading_session") or "").strip().lower() in {"rth", "extended"}
                else _opt_bool(src.get("include_early"))
            )
        ),
        "child_outside_rth": _opt_bool(src.get("child_outside_rth")),
        "take_profit": _opt_bool(src.get("take_profit")),
        "take_profit_price": _opt_float(src.get("take_profit_price"), 6),
        "take_profit_underlying_trigger": tp_und_norm,
        "take_profit_conditions": _norm_conditions(src.get("take_profit_conditions"), None),
        "stop_loss": _opt_bool(src.get("stop_loss")),
        "stop_loss_order_type": sl_otype_norm,
        "stop_loss_price": _opt_float(src.get("stop_loss_price"), 6),
        "stop_loss_limit": _opt_float(src.get("stop_loss_limit"), 6),
        "stop_loss_underlying_trigger": sl_und_norm,
        "stop_loss_conditions": _norm_conditions(src.get("stop_loss_conditions"), None),
        "conditions": _norm_conditions(src.get("conditions"), None),
        "conditions_cancel_order": _opt_bool(src.get("conditions_cancel_order")),
        "conditions_ignore_rth": _opt_bool(src.get("conditions_ignore_rth")),
        "underlying_trigger": und_norm,
        "planned_take_profit_price": _opt_float(src.get("planned_take_profit_price"), 6),
        "use_price_mgmt_algo": coerce_tri_bool(src.get("use_price_mgmt_algo")),
        "algo_strategy": str(src.get("algo_strategy") or "").strip(),
        "adaptive_priority": str(src.get("adaptive_priority") or "").strip(),
        "draft_id": str(src.get("draft_id") or "").strip(),
    }


def ticket_digest(canon: dict[str, Any], *, zero_con_id: bool = False) -> str:
    payload = dict(canon)
    if zero_con_id:
        payload["con_id"] = 0
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def frozen_payload_from_prepared(raw: dict[str, Any] | None, prepared: Any) -> dict[str, Any]:
    """基于校验通过的 PreparedTicket 生成服务端冻结载荷（提交时以此为准，绝不信客户端二次篡改）。"""
    src = dict(raw or {})
    legs = list(getattr(prepared, "legs", None) or [])
    prep_intent = str(getattr(prepared, "intent", "open") or "open").lower()
    tp_leg = next((leg for leg in legs if isinstance(leg, dict) and leg.get("role") == "take_profit"), None)
    sl_leg = next((leg for leg in legs if isinstance(leg, dict) and leg.get("role") in {"stop", "stop_loss"}), None)
    if not legs and prep_intent == "close":
        take_on = False
        stop_on = False
        tp_price = None
        tp_conds = []
        sl_otype = ""
        sl_price = None
        sl_limit = None
        sl_conds = []
    else:
        take_on = (tp_leg is not None) if legs else _opt_bool(src.get("take_profit"))
        stop_on = (sl_leg is not None) if legs else _opt_bool(src.get("stop_loss"))
        tp_price = tp_leg.get("limit_price") if tp_leg else src.get("take_profit_price")
        tp_conds = list(tp_leg.get("conditions") or []) if tp_leg else list(src.get("take_profit_conditions") or [])
        if sl_leg is not None:
            sl_otype = str(sl_leg.get("order_type") or "STP LMT").strip().upper()
            if sl_otype == "LMT":
                sl_price = None
                sl_limit = sl_leg.get("limit_price")
                sl_conds = list(sl_leg.get("conditions") or [])
            else:
                sl_price = sl_leg.get("stop_price")
                sl_limit = sl_leg.get("limit_price")
                sl_conds = list(sl_leg.get("conditions") or [])
        else:
            sl_otype = str(src.get("stop_loss_order_type") or "").strip().upper() if stop_on else ""
            sl_price = src.get("stop_loss_price") if not legs else None
            sl_limit = src.get("stop_loss_limit") if not legs else None
            sl_conds = list(src.get("stop_loss_conditions") or []) if not legs else []
    return {
        "symbol": str(getattr(prepared, "symbol", "") or "").upper(),
        "sec_type": str(getattr(prepared, "sec_type", "STK") or "STK").upper(),
        "con_id": int(getattr(prepared, "con_id", 0) or 0),
        "expiry": str(getattr(prepared, "expiry", "") or ""),
        "strike": getattr(prepared, "strike", 0.0) if str(getattr(prepared, "sec_type", "")) == "OPT" else None,
        "right": str(getattr(prepared, "right", "") or ""),
        "side": str(getattr(prepared, "side", "") or "").upper(),
        "intent": str(getattr(prepared, "intent", "open") or "open").lower(),
        "qty": int(round(float(getattr(prepared, "qty", 0) or 0))),
        "order_type": str(getattr(prepared, "order_type", "LMT") or "LMT").upper(),
        "limit_price": None if str(getattr(prepared, "order_type", "")).upper() in {"MKT", "MOC"} else float(getattr(prepared, "limit_price", 0) or 0),
        "stop_price": getattr(prepared, "stop_price", None),
        "trailing_percent": getattr(prepared, "trailing_percent", None),
        "trail_amount": getattr(prepared, "trail_amount", None),
        "lmt_price_offset": getattr(prepared, "lmt_price_offset", None),
        "trail_stop_price": getattr(prepared, "trail_stop_price", None),
        "tif": str(getattr(prepared, "tif", "DAY") or "DAY").upper(),
        "good_till_date": str(getattr(prepared, "good_till_date", "") or ""),
        "outside_rth": bool(getattr(prepared, "outside_rth", False)),
        "include_early": bool(getattr(prepared, "include_early", False)),
        "child_outside_rth": bool(getattr(prepared, "child_outside_rth", False))
        or any(bool(leg.get("outside_rth")) for leg in legs if isinstance(leg, dict) and leg.get("role") != "parent"),
        "take_profit": take_on,
        "take_profit_price": tp_price,
        "take_profit_conditions": tp_conds,
        "stop_loss": stop_on,
        "stop_loss_order_type": sl_otype,
        "stop_loss_price": sl_price,
        "stop_loss_limit": sl_limit,
        "stop_loss_conditions": sl_conds,
        "conditions": list(getattr(prepared, "conditions", None) or []),
        "conditions_cancel_order": bool(getattr(prepared, "conditions_cancel_order", False)),
        "conditions_ignore_rth": bool(getattr(prepared, "conditions_ignore_rth", False)),
        "planned_take_profit_price": getattr(prepared, "planned_take_profit_price", None),
        "use_price_mgmt_algo": getattr(prepared, "use_price_mgmt_algo", None),
        "algo_strategy": str(getattr(prepared, "algo_strategy", "") or ""),
        "adaptive_priority": str(getattr(prepared, "adaptive_priority", "") or ""),
        "draft_id": str(src.get("draft_id") or "").strip(),
        "source": str(src.get("source") or getattr(prepared, "source", "ticket") or "ticket"),
        "ai_note": str(src.get("ai_note") or src.get("note") or "")[:160].strip(),
        "utterance": str(src.get("utterance") or getattr(prepared, "utterance", "") or ""),
        "expected_cancel_keys": list(getattr(prepared, "expected_cancel_keys", None) or []),
    }


class OrderPreviewStore:
    """单次有效、带 TTL 与参数摘要锁定的下单预览仓库。"""

    def __init__(self, *, ttl_sec: float = PREVIEW_TTL_SEC, clock: Any = None) -> None:
        self._ttl = max(10.0, float(ttl_sec or PREVIEW_TTL_SEC))
        self._clock = clock
        self._lock = threading.Lock()
        self._records: dict[str, dict[str, Any]] = {}
        self._ai_runs: dict[str, str] = {}

    def _now_mono(self) -> float:
        return time.monotonic()

    def _expires_iso(self) -> str:
        if self._clock is not None and hasattr(self._clock, "now_utc"):
            base = self._clock.now_utc()
            from datetime import timedelta

            return (base + timedelta(seconds=self._ttl)).isoformat()
        return datetime.fromtimestamp(time.time() + self._ttl, tz=timezone.utc).isoformat()

    def _prune_locked(self, now_mono: float) -> None:
        dead = [
            pid
            for pid, rec in self._records.items()
            if now_mono > float(rec["expires_mono"]) + 3600.0 or (rec.get("used") and now_mono - float(rec["created_mono"]) > 60.0)
        ]
        for pid in dead:
            rec = self._records.pop(pid, None)
            if rec and rec.get("ai_run_id") and self._ai_runs.get(rec["ai_run_id"]) == pid:
                self._ai_runs.pop(rec["ai_run_id"], None)
        while len(self._records) >= MAX_PREVIEW_RECORDS:
            oldest = next(iter(self._records))
            rec = self._records.pop(oldest, None)
            if rec and rec.get("ai_run_id") and self._ai_runs.get(rec["ai_run_id"]) == oldest:
                self._ai_runs.pop(rec["ai_run_id"], None)

    def issue(
        self,
        raw_input: dict[str, Any] | None,
        prepared: Any,
        *,
        source: str = "ticket",
        ai_initiated: bool = False,
        ai_run_id: str = "",
        draft_id: str = "",
        extra_sheet: dict[str, Any] | None = None,
        replace_ai_run: bool = False,
        replace_preview_id: str = "",
    ) -> dict[str, Any]:
        """生成受摘要约束的单次预览记录。AI 单轮只允许 1 个有效未消费预览；显式替换时原子作废旧预览。"""
        run_key = str(ai_run_id or "").strip()
        rep_pid = str(replace_preview_id or "").strip()
        frozen = frozen_payload_from_prepared(raw_input, prepared)
        if draft_id and not frozen.get("draft_id"):
            frozen["draft_id"] = str(draft_id).strip()
        if ai_initiated:
            frozen["source"] = "ai_preview"

        resolved_canon = canonicalize_ticket_payload(frozen)
        input_canon = canonicalize_ticket_payload(raw_input)
        resolved_con_id = int(resolved_canon.get("con_id") or 0)
        sheet = dict(extra_sheet if extra_sheet is not None else getattr(prepared, "sheet", {}) or {})
        now_mono = self._now_mono()

        superseded_pid = ""
        with self._lock:
            self._prune_locked(now_mono)
            if ai_initiated and run_key:
                prev_pid = self._ai_runs.get(run_key, "")
                prev = self._records.get(prev_pid) if prev_pid else None
                if prev is not None and not prev.get("used") and now_mono <= float(prev["expires_mono"]):
                    if replace_ai_run or (rep_pid and prev_pid == rep_pid):
                        prev["used"] = True
                        self._ai_runs.pop(run_key, None)
                        superseded_pid = prev_pid
                    else:
                        raise ValueError("本轮 AI 对话已有待确认的下单预览，请先在弹窗中确认或取消")
            if rep_pid and rep_pid != superseded_pid:
                rep_rec = self._records.get(rep_pid)
                if rep_rec is not None and rep_rec.get("ai_initiated") and not rep_rec.get("used") and now_mono <= float(rep_rec["expires_mono"]):
                    rep_rec["used"] = True
                    rep_rk = rep_rec.get("ai_run_id") or ""
                    if rep_rk and self._ai_runs.get(rep_rk) == rep_pid:
                        self._ai_runs.pop(rep_rk, None)
                    superseded_pid = rep_pid

            pid = f"prv_{secrets.token_urlsafe(18)}"
            rec = {
                "preview_id": pid,
                "created_mono": now_mono,
                "expires_mono": now_mono + self._ttl,
                "expires_at": self._expires_iso(),
                "expires_in_sec": int(self._ttl),
                "used": False,
                "source": str(source or "ticket"),
                "ai_initiated": bool(ai_initiated),
                "ai_run_id": run_key,
                "draft_id": str(draft_id or frozen.get("draft_id") or ""),
                "resolved_con_id": resolved_con_id,
                "resolved_digest": ticket_digest(resolved_canon, zero_con_id=False),
                "resolved_digest_nocon": ticket_digest(resolved_canon, zero_con_id=True),
                "input_digest": ticket_digest(input_canon, zero_con_id=False),
                "input_digest_nocon": ticket_digest(input_canon, zero_con_id=True),
                "canonical_payload": resolved_canon,
                "frozen_payload": frozen,
                "sheet": sheet,
            }
            self._records[pid] = rec
            if ai_initiated and run_key:
                self._ai_runs[run_key] = pid
        return {
            "preview_id": pid,
            "superseded_preview_id": superseded_pid,
            "expires_at": rec["expires_at"],
            "expires_in_sec": rec["expires_in_sec"],
            "source": rec["source"],
            "ai_initiated": rec["ai_initiated"],
            "draft_id": rec["draft_id"],
            "canonical_payload": dict(resolved_canon),
            "sheet": dict(sheet),
        }

    def get_public(self, preview_id: str) -> dict[str, Any] | None:
        pid = str(preview_id or "").strip()
        if not pid:
            return None
        now_mono = self._now_mono()
        with self._lock:
            self._prune_locked(now_mono)
            rec = self._records.get(pid)
            if rec is None or rec.get("used") or now_mono > float(rec["expires_mono"]):
                return None
            return {
                "ok": True,
                "preview_id": pid,
                "expires_at": rec["expires_at"],
                "expires_in_sec": max(1, int(round(float(rec["expires_mono"]) - now_mono))),
                "source": rec["source"],
                "ai_initiated": bool(rec["ai_initiated"]),
                "draft_id": rec["draft_id"],
                "canonical_payload": dict(rec["canonical_payload"]),
                "sheet": dict(rec["sheet"]),
            }

    def has_active(self) -> bool:
        """只读探测是否存在未消费且未过期的活跃下单预览。"""
        now_mono = self._now_mono()
        with self._lock:
            return any(
                not rec.get("used") and now_mono <= float(rec["expires_mono"])
                for rec in self._records.values()
            )

    def has_active_ai_run(self, ai_run_id: str) -> bool:
        """只读探测该 ai_run_id 是否仍在本预览池中持有未过期且未使用的预览。"""
        run_key = str(ai_run_id or "").strip()
        if not run_key:
            return False
        now_mono = self._now_mono()
        with self._lock:
            pid = self._ai_runs.get(run_key)
            if not pid:
                return False
            rec = self._records.get(pid)
            return bool(rec is not None and not rec.get("used") and now_mono <= float(rec["expires_mono"]))

    def mark_ai_dismissed(self, preview_id: str) -> bool:
        """用户点击 AI 预览弹窗“取消”时立即作废该预览，释放该轮锁。"""
        pid = str(preview_id or "").strip()
        if not pid:
            return False
        with self._lock:
            rec = self._records.get(pid)
            if rec is None:
                return False
            rec["used"] = True
            run_key = rec.get("ai_run_id") or ""
            if run_key and self._ai_runs.get(run_key) == pid:
                self._ai_runs.pop(run_key, None)
            return True

    def get_latest_active_ai_preview(self, preview_id: str = "", *, ai_run_id: str = "") -> dict[str, Any] | None:
        """严格按显式 preview_id 或当前 run_id 唯一匹配活跃 AI 下单预览（显式 ID 未命中/非 AI 绝不回退）。"""
        want_pid = str(preview_id or "").strip()
        want_rk = str(ai_run_id or "").strip()
        now_mono = self._now_mono()
        with self._lock:
            self._prune_locked(now_mono)
            rec = None
            if want_pid:
                if not want_pid.startswith("prv_"):
                    return None
                cand = self._records.get(want_pid)
                if cand is None or not cand.get("ai_initiated") or cand.get("used") or now_mono > float(cand["expires_mono"]):
                    return None
                rec = cand
            elif want_rk:
                rk_pid = self._ai_runs.get(want_rk, "")
                cand = self._records.get(rk_pid) if rk_pid else None
                if cand is not None and cand.get("ai_initiated") and not cand.get("used") and now_mono <= float(cand["expires_mono"]):
                    rec = cand
            if rec is None and not want_pid:
                cands = [
                    r for r in self._records.values()
                    if r.get("ai_initiated") and not r.get("used") and now_mono <= float(r["expires_mono"])
                ]
                if len(cands) == 1:
                    rec = cands[0]
            if rec is None:
                return None
            return {
                "preview_id": rec["preview_id"],
                "ai_run_id": rec.get("ai_run_id") or "",
                "canonical_payload": dict(rec["canonical_payload"]),
                "sheet": dict(rec["sheet"]),
            }

    def dismiss_active_ai_previews(self, *, ai_run_id: str = "", preview_id: str = "") -> list[str]:
        """作废严格匹配 preview_id 或 ai_run_id（或全局唯一活跃项）的 AI 预览并释放 ai_run_id 锁。"""
        rk = str(ai_run_id or "").strip()
        pid_want = str(preview_id or "").strip()
        if pid_want and not pid_want.startswith("prv_"):
            return []
        now_mono = self._now_mono()
        dismissed: list[str] = []
        with self._lock:
            self._prune_locked(now_mono)
            targets = []
            for pid, rec in self._records.items():
                if rec.get("used") or now_mono > float(rec["expires_mono"]) or not rec.get("ai_initiated"):
                    continue
                if pid_want:
                    if pid == pid_want:
                        targets.append((pid, rec))
                elif rk:
                    if str(rec.get("ai_run_id") or "") == rk:
                        targets.append((pid, rec))
                else:
                    targets.append((pid, rec))
            if not pid_want and not rk and len(targets) > 1:
                return []
            for pid, rec in targets:
                rec["used"] = True
                rec_rk = rec.get("ai_run_id") or ""
                if rec_rk and self._ai_runs.get(rec_rk) == pid:
                    self._ai_runs.pop(rec_rk, None)
                dismissed.append(pid)
        return dismissed

    MIN_AI_PREVIEW_DWELL_SEC = 1.0

    def consume(
        self,
        preview_id: str,
        commit_raw: dict[str, Any] | None = None,
        *,
        strict_match: bool = True,
    ) -> tuple[dict[str, Any] | None, str]:
        """校验摘要后原子消费一次 preview_id 并返回冻结载荷。"""
        pid = str(preview_id or "").strip()
        if not pid:
            return None, "缺少下单预览凭证 preview_id，请先点击预览"
        now_mono = self._now_mono()
        with self._lock:
            self._prune_locked(now_mono)
            rec = self._records.get(pid)
            if rec is None:
                return None, "下单预览不存在或已失效，请重新预览"
            if now_mono > float(rec["expires_mono"]):
                return None, "下单预览已过期，请重新预览"
            if rec.get("used"):
                return None, "该下单预览已被使用或已取消，请重新预览"

            if strict_match and isinstance(commit_raw, dict):
                cand = canonicalize_ticket_payload(commit_raw)
                cand_con = int(cand.get("con_id") or 0)
                expected_con = int(rec["resolved_con_id"] or 0)
                if cand_con > 0 and expected_con > 0 and cand_con != expected_con:
                    return None, "提交合约 conId 与预览不一致，请重新预览"
                cand_digest = ticket_digest(cand, zero_con_id=False)
                cand_digest_nocon = ticket_digest(cand, zero_con_id=True)
                matched = cand_digest == rec["resolved_digest"] or (
                    cand_con == 0
                    and (
                        cand_digest_nocon == rec["resolved_digest_nocon"]
                        or cand_digest_nocon == rec["input_digest_nocon"]
                    )
                ) or (cand_con > 0 and cand_digest == rec["input_digest"])
                if not matched:
                    return None, "订单参数自预览后已被修改，请重新预览核对"

            if rec.get("ai_initiated"):
                elapsed = max(0.0, now_mono - float(rec.get("created_mono") or now_mono))
                if elapsed + 1e-9 < self.MIN_AI_PREVIEW_DWELL_SEC:
                    return None, "请先核对订单要素（AI 预览至少等待 1 秒后再点确认提交）"

            rec["used"] = True
            run_key = rec.get("ai_run_id") or ""
            if run_key and self._ai_runs.get(run_key) == pid:
                self._ai_runs.pop(run_key, None)
            return {
                "preview_id": pid,
                "ai_initiated": bool(rec["ai_initiated"]),
                "ai_run_id": run_key,
                "source": rec["source"],
                "frozen_payload": dict(rec["frozen_payload"]),
                "sheet": dict(rec["sheet"]),
            }, ""


_CSRF_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{24,128}$")


def panel_csrf_token(engine: Any) -> str:
    """获取或初始化面板 CSRF 令牌；若配置了 data_dir 则原子落盘复用，避免引擎重启令已开标签页失效。"""
    tok = str(getattr(engine, "_panel_csrf_token", "") or "").strip()
    if tok:
        return tok
    data_dir = getattr(getattr(engine, "cfg", None), "data_dir", None)
    token_file = (Path(data_dir) / "panel_csrf_token.txt") if data_dir else None
    if token_file is not None:
        try:
            saved = token_file.read_text(encoding="utf-8").strip()
            if _CSRF_TOKEN_RE.match(saved):
                setattr(engine, "_panel_csrf_token", saved)
                return saved
        except OSError:
            pass
    tok = secrets.token_urlsafe(24)
    if token_file is not None:
        try:
            token_file.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(prefix=".panel_csrf_token.", suffix=".tmp", dir=str(token_file.parent))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(tok + "\n")
                    fh.flush()
                os.chmod(tmp_name, 0o600)
                os.replace(tmp_name, token_file)
            except Exception:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
        except OSError:
            pass
    setattr(engine, "_panel_csrf_token", tok)
    return tok


def _safe_token_eq(a: str, b: str) -> bool:
    """常量时间令牌比较；使用 UTF-8 字节避免非 ASCII 输入触发 compare_digest TypeError。"""
    if not a or not b:
        return False
    return secrets.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def csrf_headers_error(
    request: Request,
    *,
    expected_token: str,
    require_json: bool = True,
    form_token: str = "",
    body_token: str = "",
    allow_form_token: bool = False,
    allow_body_token: bool = False,
    strict_csrf: bool = True,
    err_key: str = "message",
) -> JSONResponse | None:
    """对写操作路由执行 Content-Type + 同源（Origin/Referer/Sec-Fetch-Site）+ 无条件 CSRF token 校验。"""

    def _err(msg: str, status_code: int) -> JSONResponse:
        payload: dict[str, Any] = {"ok": False, "placed": False, "message": msg, "error": msg}  # 有的页面读 error，有的读 message
        if err_key and err_key != "message":
            payload[err_key] = msg
        return JSONResponse(payload, status_code=status_code)

    if require_json:
        ctype = str(request.headers.get("content-type") or "").lower()
        if "application/json" not in ctype:
            return _err("Content-Type 必须为 application/json", 415)

    origin = str(request.headers.get("origin") or "").strip()
    referer = str(request.headers.get("referer") or "").strip()
    sec_site = str(request.headers.get("sec-fetch-site") or "").strip().lower()
    hdr_csrf = str(request.headers.get("x-csrf-token") or "").strip()
    clean_form = "" if require_json else (str(form_token or "").strip() if (allow_form_token or bool(form_token)) else "")
    clean_body = str(body_token or "").strip() if (allow_body_token or bool(body_token)) else ""
    host = str(request.headers.get("host") or request.url.netloc or "").strip().lower()
    req_scheme = str(getattr(request.url, "scheme", "") or "").strip().lower()
    if str(request.headers.get("x-forwarded-proto") or "").strip().lower() == "https":
        req_scheme = "https"  # tailscale serve 对外是 https，转到这里是 http；别的网站带不了这个头

    if sec_site and sec_site not in {"same-origin", "none"}:
        return _err("禁止跨站请求下单接口", 403)
    if origin:
        parsed = urlsplit(origin)
        origin_host = str(parsed.netloc or "").strip().lower()
        origin_scheme = str(parsed.scheme or "").strip().lower()
        scheme_mismatch = bool(req_scheme and origin_scheme and origin_scheme != req_scheme)
        if not origin_host or scheme_mismatch or (host and origin_host != host):
            return _err("跨站 Origin 禁止下单操作", 403)
    elif referer:
        parsed = urlsplit(referer)
        ref_host = str(parsed.netloc or "").strip().lower()
        ref_scheme = str(parsed.scheme or "").strip().lower()
        scheme_mismatch = bool(req_scheme and ref_scheme and ref_scheme != req_scheme)
        if not ref_host or scheme_mismatch or (host and ref_host != host):
            return _err("跨站 Referer 禁止下单操作", 403)

    if hdr_csrf and clean_form and not _safe_token_eq(hdr_csrf, clean_form):
        return _err("CSRF 校验失败，请刷新页面后重试", 403)
    if hdr_csrf and clean_body and not _safe_token_eq(hdr_csrf, clean_body):
        return _err("CSRF 校验失败，请刷新页面后重试", 403)

    provided = hdr_csrf or clean_form or clean_body
    has_browser_origin = bool(origin or referer or sec_site)
    if strict_csrf or has_browser_origin or provided:
        if not _safe_token_eq(provided, expected_token):
            msg = (
                "缺少或无效的 X-CSRF-Token"
                if (strict_csrf and not allow_form_token and not allow_body_token and not clean_form and not clean_body)
                else "CSRF 校验失败，请刷新页面后重试"
            )
            return _err(msg, 403)
    return None


def apply_ai_stk_session_defaults(engine: Any, clean_req: dict[str, Any]) -> None:
    """为 AI 正股预览按账户下单预设与当前美股时段补齐默认 TIF 与 7x24/盘外开关（不覆盖显式传参）。"""
    if str(clean_req.get("sec_type") or "STK").strip().upper() != "STK":
        return
    from ibkr_engine.order_presets import DEFAULT_ORDER_PRESETS, load_order_presets
    from ibkr_engine.us_session import session_status

    stk_preset: dict[str, Any] = dict(DEFAULT_ORDER_PRESETS["STK"])
    data_dir = getattr(getattr(engine, "cfg", None), "data_dir", None)
    if data_dir:
        try:
            loaded = load_order_presets(data_dir)
            if isinstance(loaded, dict) and isinstance(loaded.get("STK"), dict):
                stk_preset = dict(loaded["STK"])
        except Exception:
            pass

    sess_kind = ""
    in_ext = False
    clock = getattr(engine, "clock", None)
    if clock is not None and callable(getattr(clock, "now_et", None)):
        try:
            st = session_status(clock.now_et(), for_orders=True)
            sess_kind = str(st.get("kind") or "")
            in_ext = bool(st.get("extended"))
        except Exception:
            pass

    gw_sv = 0
    try:
        from ibkr_engine.engine_order_ticket import _gateway_server_version

        gw_sv = int(_gateway_server_version(engine) or 0)
    except Exception:
        gw_sv = 0

    has_explicit_tif = clean_req.get("tif") not in (None, "")
    if not has_explicit_tif:
        preset_tif = str(stk_preset.get("tif") or "GTC").strip().upper()
        clean_req["tif"] = preset_tif if preset_tif in {"DAY", "GTC"} else "GTC"

    has_explicit_sess = any(
        clean_req.get(k) not in (None, "") for k in ("trading_session", "outside_rth", "include_early")
    )
    if has_explicit_sess:
        return

    want_rth = bool(stk_preset.get("outside_rth", True))
    want_early = bool(stk_preset.get("include_early", False))
    if sess_kind in {"weekend_24_7", "early"}:
        want_rth = True
        want_early = True
        if not has_explicit_tif:
            clean_req["tif"] = "DAY"
    elif sess_kind in {"pre", "post", "overnight"}:
        want_rth = True

    sym_u = str(clean_req.get("symbol") or "").strip().upper()
    intent_u = str(clean_req.get("intent") or "open").strip().lower()
    otype_u = str(clean_req.get("order_type") or ("OCA" if intent_u == "oca_tp_sl" else "LMT")).strip().upper()
    tif_u = str(clean_req.get("tif") or "GTC").strip().upper()

    if tif_u in {"IOC", "OPG"} or otype_u not in {"LMT", "STP LMT", "OCA"}:
        want_rth = False
        want_early = False
    if sym_u == "VWRA" or otype_u != "LMT" or intent_u == "oca_tp_sl" or tif_u != "DAY":
        want_early = False

    if want_early and 0 < gw_sv < 189:
        want_early = False

    if want_rth and not in_ext:
        q = None
        quote_fn = getattr(engine, "_book_quote", None)
        if callable(quote_fn) and sym_u:
            try:
                q = quote_fn(sym_u)
            except Exception:
                q = None
        if clean_req.get("price_mode") and clean_req.get("limit_price") in (None, "", 0):
            q_bid = float(getattr(q, "bid", 0) or 0) if q is not None else 0.0
            q_ask = float(getattr(q, "ask", 0) or 0) if q is not None else 0.0
            mid = (q_bid + q_ask) / 2.0 if (q_bid > 0 and q_ask > q_bid) else 0.0
            if mid <= 0 or (q_ask - q_bid) / mid > 0.01:
                want_rth = False
                want_early = False
        elif clean_req.get("limit_price") not in (None, "", 0) and q is not None:
            try:
                lmt_f = float(clean_req["limit_price"])
            except (TypeError, ValueError):
                lmt_f = 0.0
            q_last = float(getattr(q, "last", 0) or 0)
            q_bid = float(getattr(q, "bid", 0) or 0)
            q_ask = float(getattr(q, "ask", 0) or 0)
            ref_px = q_last if q_last > 0 else ((q_bid + q_ask) / 2.0 if (q_bid > 0 and q_ask > 0) else 0.0)
            if lmt_f > 0 and ref_px > 0 and abs(lmt_f - ref_px) / ref_px > 0.20:
                want_rth = False
                want_early = False

    clean_req["outside_rth"] = bool(want_rth or want_early)
    clean_req["include_early"] = bool(want_early)


def dismiss_all_active_ai_previews(engine: Any, *, preview_id: str = "", ai_run_id: str = "") -> tuple[list[str], bool]:
    """按前缀/run_id 精准作废待核对 AI 预览（未知前缀拒绝；存在提交中改撤返回 committing=True）。"""
    pid = str(preview_id or "").strip()
    rk = str(ai_run_id or "").strip()
    pstore = getattr(engine, "_order_previews", None)
    astore = getattr(engine, "_order_action_previews", None)
    committing = False
    if astore is not None and callable(getattr(astore, "has_committing_ai_preview", None)):
        committing = bool(astore.has_committing_ai_preview(ai_run_id=rk, preview_id=pid))
    if pid:
        if pid.startswith("prv_"):
            ids = pstore.dismiss_active_ai_previews(preview_id=pid) if (pstore is not None and callable(getattr(pstore, "dismiss_active_ai_previews", None))) else []
            return ids, False
        if pid.startswith("apv_"):
            ids = astore.dismiss_active_ai_previews(preview_id=pid) if (astore is not None and callable(getattr(astore, "dismiss_active_ai_previews", None))) else []
            return ids, committing
        return [], False
    dismissed: list[str] = []
    if rk:
        if pstore is not None and callable(getattr(pstore, "dismiss_active_ai_previews", None)):
            dismissed.extend(pstore.dismiss_active_ai_previews(ai_run_id=rk))
        if astore is not None and callable(getattr(astore, "dismiss_active_ai_previews", None)):
            dismissed.extend(astore.dismiss_active_ai_previews(ai_run_id=rk))
        if dismissed or committing:
            return dismissed, committing
    # 无显式 ID 且当前 run 未命中时，仅在两仓合计恰好只有 1 张活跃 AI 预览时作废，严禁跨会话批量清空
    p_cands = pstore.dismiss_active_ai_previews() if (pstore is not None and callable(getattr(pstore, "dismiss_active_ai_previews", None)) and not (astore is not None and callable(getattr(astore, "has_active_ai_preview", None)) and astore.has_active_ai_preview())) else []
    if p_cands:
        dismissed.extend(p_cands)
    elif astore is not None and callable(getattr(astore, "dismiss_active_ai_previews", None)):
        if not (pstore is not None and callable(getattr(pstore, "has_active", None)) and pstore.has_active()):
            dismissed.extend(astore.dismiss_active_ai_previews())
    return dismissed, committing


def handle_ai_manage_draft_preview(
    engine: Any,
    op: str,
    a: dict[str, Any],
    *,
    run_id: str = "",
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """统一处理 manage_draft 面向无草稿活动 AI 预览的 dismiss_preview / veto / revise（原子先校验后替换）。"""
    did = str(a.get("draft_id") or "").strip()
    if op in {"dismiss_preview", "veto"}:
        dismissed, is_committing = dismiss_all_active_ai_previews(engine, preview_id=did, ai_run_id=run_id)
        if is_committing and not dismissed:
            return {"ok": False, "error": "当前改撤核对弹窗正在提交中，无法关闭或作废，请等待提交结果"}, None
        if not dismissed:
            return {"ok": False, "dismissed_preview": False, "error": "未找到可作废的待核对预览（若已提交请前往订单页核对）"}, None
        return (
            {"ok": True, "dismissed_preview": True, "dismissed_ids": dismissed, "message": "已关闭并作废当前待核对的交易预览弹窗。"},
            {"type": "ui_action", "close_order_preview": {"dismiss": True, "close_ticket": True, "preview_ids": dismissed}},
        )

    pstore = getattr(engine, "_order_previews", None)
    active_pv = (
        pstore.get_latest_active_ai_preview(did, ai_run_id=run_id)
        if (pstore is not None and callable(getattr(pstore, "get_latest_active_ai_preview", None)))
        else None
    )
    if active_pv is None:
        return {"ok": False, "error": "未找到可修改的待确认预览或草稿，请重新发起下单预览"}, None

    merged_req = dict(active_pv["canonical_payload"])
    for k_src, k_dst in (
        ("symbol", "symbol"), ("side", "side"), ("qty", "qty"), ("limit_price", "limit_price"),
        ("tif", "tif"), ("trading_session", "trading_session"), ("outside_rth", "outside_rth"),
        ("include_early", "include_early"), ("take_profit", "take_profit_price"),
        ("stop_loss", "stop_loss_price"), ("note", "note"),
    ):
        if a.get(k_src) not in (None, ""):
            merged_req[k_dst] = a[k_src]
    if a.get("trading_session") in ("24_7", "extended", "rth"):
        merged_req.pop("outside_rth", None)
        merged_req.pop("include_early", None)
    from ibkr_engine.ai_actions import build_ai_order_preview

    return build_ai_order_preview(
        engine,
        merged_req,
        run_id=run_id,
        replace_preview_id=active_pv["preview_id"],
    )


_OPEN_MODAL_CLOSE_RE = re.compile(
    r"^(?:(?:请|帮我|麻烦|把|将|先|直接|赶紧|给我)?\s*)*(?:(?:这个|当前|那个)?(?:确认|核对|下单|预览|交易)?(?:弹窗|窗口|预览|单子)?\s*(?:给\s*)?(?:关掉|关闭|关了|取消掉|取消|作废|撤掉)|(?:关掉|关闭|关了|取消掉|取消|作废)(?:这个|当前|那个)?(?:确认|核对|下单|预览|交易)?(?:弹窗|窗口|预览|下单)|算了(?:不要了|不买了|不卖了|不用了|取消吧?)?|不要了|不买了|不卖了)[吧啦呀啊了\s,，。.!！]*$",
    re.I,
)
_OPEN_MODAL_NEG_OR_HYP_RE = re.compile(
    r"(?:不要|别|勿|先别|暂不|不用|不是要)\s*(?:改|调|换|关|取消|撤|作废)|(?:如果|假如|要是|万一|会怎样|怎么样|行不行|可不可以|[吗呢]\s*[?？]?$|[?？])"
)
_OPEN_MODAL_REVISE_QTY_RE = re.compile(r"(?:(?:数量|股数|张数)\s*(?:改成|改为|调成|调到|调为|换成|改|到|为)?\s*(\d+(?:\.\d+)?)|(?:改成|改为|调成|调到|换成)\s*(\d+(?:\.\d+)?)\s*(?:股|张))")
_OPEN_MODAL_REVISE_PX_RE = re.compile(r"(?:(?:限价|价格|价位|报价)\s*(?:改成|改为|调成|调到|调为|换成|改|到|为)?\s*(\d+(?:\.\d+)?)|(?:改成|改为|调成|调到|换成)\s*(\d+(?:\.\d+)?)\s*(?:块|美元|刀|元))")
_OPEN_MODAL_ORDER_ID_RE = re.compile(r"(?:#|第|单号|委托号)\s*\d+")
_OPEN_MODAL_NO_WEEKEND_RE = re.compile(r"不含周末|不要周末|不交易周末|关闭周末|非周末|去掉周末|不要全天候|不用全天候|不要\s*7\s*[*xX×]\s*24|不要\s*24\s*/\s*7|仅盘外|仅23|23\s*[*xX×]\s*5", re.I)
_OPEN_MODAL_RTH_ONLY_RE = re.compile(r"仅盘中|只限盘中|不含盘外|不要盘外|只交易盘中")
_OPEN_MODAL_247_RE = re.compile(r"7\s*[*xX×]\s*24|24\s*/\s*7|全天候|含周末", re.I)


def try_dispatch_open_preview_voice_intent(
    engine: Any,
    text: str,
    context: dict[str, Any] | None,
    *,
    run_id: str = "",
) -> dict[str, Any] | None:
    """当屏幕正打开待核对交易弹窗时，经语义安全门后在 Tier-0 承接「关闭弹窗」与「改价/改量/改时段」口令。"""
    clean = str(text or "").strip()
    if not clean or _OPEN_MODAL_ORDER_ID_RE.search(clean):
        return None
    ctx = context if isinstance(context, dict) else {}
    modal_open = bool(ctx.get("order_modal_open"))
    active_pid = str(ctx.get("active_preview_id") or "").strip()
    if not modal_open and not active_pid:
        return None

    from ibkr_engine.voice_order.normalize import CORRECTION_MESSAGE, normalize_spoken_text
    from ibkr_engine.voice_order.safety import validate_utterance_safety

    if validate_utterance_safety(clean) or _OPEN_MODAL_NEG_OR_HYP_RE.search(clean):
        return None

    if _OPEN_MODAL_CLOSE_RE.match(clean):
        dismissed, is_committing = dismiss_all_active_ai_previews(engine, preview_id=active_pid, ai_run_id=run_id)
        if is_committing and not dismissed:
            return {"ok": False, "tier": "safety", "status": "rejected", "utterance": clean, "placed_to_broker": False, "message": "当前改撤正在提交中，无法关闭弹窗"}
        if not dismissed:
            return None
        return {
            "ok": True,
            "tier": "tier0",
            "status": "ok",
            "utterance": clean,
            "placed_to_broker": False,
            "local_only_tts": True,
            "ui_action": {"type": "ui_action", "close_order_preview": {"dismiss": True, "close_ticket": True, "preview_ids": dismissed}},
            "message": "好的，已关闭并作废当前核对弹窗。",
        }

    pstore = getattr(engine, "_order_previews", None)
    if pstore is None or not callable(getattr(pstore, "get_latest_active_ai_preview", None)):
        return None
    active_pv = pstore.get_latest_active_ai_preview(active_pid, ai_run_id=run_id)
    if active_pv is None:
        return None

    norm = normalize_spoken_text(clean)
    qm = _OPEN_MODAL_REVISE_QTY_RE.search(norm)
    pm = _OPEN_MODAL_REVISE_PX_RE.search(norm)
    if any(len({float(a or b) for a, b in pat.findall(norm)}) > 1 for pat in (_OPEN_MODAL_REVISE_QTY_RE, _OPEN_MODAL_REVISE_PX_RE)):
        return {"ok": False, "tier": "safety", "status": "rejected", "utterance": clean, "placed_to_broker": False, "message": CORRECTION_MESSAGE}
    want_rth = bool(_OPEN_MODAL_RTH_ONLY_RE.search(clean))
    want_ext = bool(_OPEN_MODAL_NO_WEEKEND_RE.search(clean))
    want_247 = bool(_OPEN_MODAL_247_RE.search(clean)) and not want_ext and not want_rth
    want_tif = "GTC" if re.search(r"\bGTC\b|撤前有效|撤销前有效", clean, re.I) else ("DAY" if re.search(r"\bDAY\b|当日有效|当日单", clean, re.I) else "")
    if want_rth and want_ext:
        return {"ok": False, "tier": "safety", "status": "rejected", "utterance": clean, "placed_to_broker": False, "message": "交易时段指令存在冲突，请明确仅盘中、仅盘外或 7x24"}
    if not (qm or pm or want_247 or want_rth or want_ext or want_tif):
        return None

    merged = dict(active_pv["canonical_payload"])
    if qm:
        q_raw = qm.group(1) or qm.group(2)
        try:
            q_f = float(q_raw)
        except (TypeError, ValueError):
            return {"ok": False, "tier": "safety", "status": "rejected", "utterance": clean, "placed_to_broker": False, "message": "数量格式无效，请说出正整数股数或张数"}
        if q_f <= 0 or abs(q_f - round(q_f)) > 1e-9:
            return {"ok": False, "tier": "safety", "status": "rejected", "utterance": clean, "placed_to_broker": False, "message": "数量必须为正整数，不支持小数修改"}
        merged["qty"] = int(round(q_f))
    if pm:
        p_raw = pm.group(1) or pm.group(2)
        merged["limit_price"] = float(p_raw)
        merged.pop("price_mode", None)
    if want_rth:
        merged["trading_session"] = "rth"
        merged.pop("outside_rth", None)
        merged.pop("include_early", None)
    elif want_ext:
        merged["trading_session"] = "extended"
        merged.pop("outside_rth", None)
        merged.pop("include_early", None)
    elif want_247:
        merged["trading_session"] = "24_7"
        merged.pop("outside_rth", None)
        merged.pop("include_early", None)
        if not want_tif:
            merged["tif"] = "DAY"
    if want_tif:
        merged["tif"] = want_tif
        if want_tif != "DAY" and not want_247:
            merged["trading_session"] = "rth" if want_rth else "extended"
            merged.pop("outside_rth", None)
            merged.pop("include_early", None)
    merged["utterance"] = clean[:120]

    from ibkr_engine.ai_actions import build_ai_order_preview

    prev_out, action_ev = build_ai_order_preview(
        engine,
        merged,
        run_id=run_id,
        replace_preview_id=active_pv["preview_id"],
    )
    if not prev_out.get("ok"):
        return {
            "ok": False,
            "tier": "tier0",
            "status": "rejected",
            "utterance": clean,
            "placed_to_broker": False,
            "message": str(prev_out.get("error") or "无法更新预览弹窗"),
        }
    return {
        "ok": True,
        "tier": "tier0",
        "status": "preview_ready",
        "utterance": clean,
        "placed_to_broker": False,
        "preview_id": prev_out.get("preview_id") or "",
        "sheet": prev_out.get("sheet") or {},
        "ui_action": action_ev,
        "message": "已按新参数刷新核对弹窗，请核对后手工点击确认提交。",
    }
