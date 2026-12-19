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
    ) -> dict[str, Any]:
        """生成受摘要约束的单次预览记录。AI 单轮只允许 1 个有效未消费预览。"""
        run_key = str(ai_run_id or "").strip()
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

        with self._lock:
            self._prune_locked(now_mono)
            if ai_initiated and run_key:
                prev_pid = self._ai_runs.get(run_key, "")
                prev = self._records.get(prev_pid) if prev_pid else None
                if prev is not None and not prev.get("used") and now_mono <= float(prev["expires_mono"]):
                    raise ValueError("本轮 AI 对话已有待确认的下单预览，请先在弹窗中确认或取消")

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
        payload: dict[str, Any] = {"ok": False, "placed": False, "message": msg}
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
