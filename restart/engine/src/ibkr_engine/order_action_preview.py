"""AI 引擎既有挂单改撤预览状态机与防 TOCTOU 三道提交门禁（严格无发单权）。

按 ADR-0007（方案 A）仅服务于经正向归属证明的合天引擎自建挂单：
- 严禁直接导入 `trading.submit` 或调用任何 `placeOrder` / `cancelOrder`；
- 预览阶段绝不签发 `confirm_token`；
- 对 LLM 返参仅暴露脱敏短码 `preview_ref`，完整 `preview_id` 仅通过服务端 `ui_action` 推送前端核对窗；
- 提交阶段按六步顺序先做无消耗预检、再抢草稿互斥锁与原子认领、再 fail-closed 重查挂单与盘口并委托 `runtime` 唯一确认通道执行。
"""

from __future__ import annotations

import copy
import hashlib
import json
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from ibkr_engine.chat.checks import stop_side_error
from ibkr_engine.company_names import contract_label
from ibkr_engine.constants import DraftState
from ibkr_engine.models import effective_quote_price, is_manual_order
from ibkr_engine.order_policy import vwra_block_reason
from ibkr_engine.order_ticket import clean_symbol, owner_confirmation_error
from ibkr_engine.signal.order_rules import quote_is_fresh
from ibkr_engine.trading.bracket import extra_leg, read_record, record_from_draft
from ibkr_engine.trading.confirm_id import confirm_identifier, is_fuzzy_confirm_id, resolve_confirm_draft
from ibkr_engine.trading.order_checks import (
    AI_AMENDABLE_TYPES,
    DONE_ORDER_STATUS,
    TRANSITIONAL_ORDER_STATUS,
    book_orders_strict,
    bracket_cancel_plan,
    gap_lost, order_identity_key,
    parent_already_filled,
    preview_price_deviation_reason,
    prove_engine_order_draft,
    quantize_live_price,
    quantize_order_price,
    release_draft_action,
    try_acquire_draft_action,
    verify_amend_outbound_parity,
)

ACTION_PREVIEW_TTL_SEC = 60.0
MIN_COMMIT_DWELL_SEC = 1.0
MAX_ACTION_PREVIEWS = 256
PENDING_ACTION_MAX_SEC = 120.0

MANUAL_ORDER_FORBIDDEN_ZH = (
    "这是外部手工单（TWS / IBKR App / 网页），按 ADR-0007 方案 A 物理隔离，AI 无法单笔改价或撤单；"
    "请到 IBKR 原端处理，或由您在合天面板手动触发「一键全撤」。"
)

_FUZZY_WORDS = frozenset(
    {
        "latest",
        "last",
        "recent",
        "prev",
        "previous",
        "newest",
        "first",
        "all",
        "最新",
        "最近",
        "刚才",
        "上一单",
        "那一单",
        "那单",
        "这单",
        "第一笔",
        "全部",
    }
)

_LEG_ALIASES = {
    "parent": "parent",
    "main": "parent",
    "entry": "parent",
    "主单": "parent",
    "take_profit": "take_profit",
    "tp": "take_profit",
    "止盈": "take_profit",
    "stop_loss": "stop_loss",
    "sl": "stop_loss",
    "stop": "stop_loss",
    "止损": "stop_loss",
}

_LEG_ZH = {
    "parent": "主单",
    "take_profit": "止盈腿",
    "stop_loss": "止损腿",
}

_CROSS_STORE_LOCK = threading.Lock()


def mask_preview_id(preview_id: str) -> str:
    pid = str(preview_id or "").strip()
    if len(pid) <= 12:
        return pid
    return f"{pid[:7]}…{pid[-4:]}"


def _norm_symbol(sym: str) -> str:
    return clean_symbol(str(sym or "").replace(" ", "."))


def _state_digest(payload: dict[str, Any]) -> str:
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _parse_pos_int(val: Any) -> tuple[int | None, str]:
    if val is None or val == "":
        return None, ""
    if isinstance(val, bool):
        return None, "编号参数格式无效"
    try:
        n = int(val)
    except (TypeError, ValueError):
        return None, f"编号参数不是有效整数：{val}"
    return n, ""


def _normalize_leg(raw_leg: Any) -> tuple[str, str]:
    text = str(raw_leg or "").strip()
    if not text:
        return "", ""
    mapped = _LEG_ALIASES.get(text.lower()) or _LEG_ALIASES.get(text)
    if not mapped:
        return "", f"不支持的腿标识：{text}（可选 parent / take_profit / stop_loss）"
    return mapped, ""


def _is_fuzzy_input(val: Any) -> bool:
    if val is None or isinstance(val, (bool, int, float)):
        return False
    text = str(val or "").strip()
    if not text:
        return False
    low = text.lower()
    if low in _FUZZY_WORDS or text in _FUZZY_WORDS:
        return True
    if any(w in text for w in ("最新", "最近", "刚才", "上一单", "那一单", "全部")):
        return True
    return is_fuzzy_confirm_id(text)


def _err(code: str, message: str, **extra: Any) -> dict[str, Any]:
    out = {"ok": False, "code": code, "message": message}
    out.update(extra)
    return out


class OrderActionPreviewStore:
    """既有一级委托改价/撤单的 60s 一次性只读预览缓存与挂起态追踪。"""

    def __init__(self, *, clock=None, mono_fn=None) -> None:
        self._clock = clock
        self._mono_fn = mono_fn or time.monotonic
        self._lock = threading.Lock()
        self._records: dict[str, dict[str, Any]] = {}
        self._ai_runs: dict[str, str] = {}
        self._pending_actions: dict[str, dict[str, Any]] = {}

    def _now_mono(self) -> float:
        return float(self._mono_fn())

    def _now_utc(self) -> datetime:
        if self._clock is not None:
            now = self._clock.now_utc()
            return now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc)

    def _evict_if_full_locked(self, now_mono: float) -> None:
        if len(self._records) < MAX_ACTION_PREVIEWS:
            return
        # 第一轮优先淘汰非 committing 的终态 / 过期记录
        for pid, rec in list(self._records.items()):
            if rec.get("status") == "committing":
                continue
            if rec.get("status") != "pending" or now_mono > float(rec["expires_mono"]):
                self._records.pop(pid, None)
                rk = rec.get("ai_run_id") or ""
                if rk and self._ai_runs.get(rk) == pid:
                    self._ai_runs.pop(rk, None)
        if len(self._records) < MAX_ACTION_PREVIEWS:
            return
        # 仍超容量时仅淘汰最早的 pending 记录，严禁淘汰 committing
        pending_oldest = sorted(
            (
                (float(rec["created_mono"]), pid, rec)
                for pid, rec in self._records.items()
                if rec.get("status") == "pending"
            ),
            key=lambda x: x[0],
        )
        for _ts, pid, rec in pending_oldest:
            if len(self._records) < MAX_ACTION_PREVIEWS:
                break
            self._records.pop(pid, None)
            rk = rec.get("ai_run_id") or ""
            if rk and self._ai_runs.get(rk) == pid:
                self._ai_runs.pop(rk, None)

    def has_active_ai_run(self, ai_run_id: str) -> bool:
        rk = str(ai_run_id or "").strip()
        if not rk:
            return False
        now_mono = self._now_mono()
        with self._lock:
            pid = self._ai_runs.get(rk)
            if not pid:
                return False
            rec = self._records.get(pid)
            return bool(
                rec is not None
                and rec.get("status") in {"pending", "committing"}
                and now_mono <= float(rec["expires_mono"])
            )

    def has_committing_ai_preview(self, *, ai_run_id: str = "", preview_id: str = "") -> bool:
        rk, wp, now = str(ai_run_id or "").strip(), str(preview_id or "").strip(), self._now_mono()
        with self._lock:
            return any(r.get("status") == "committing" and now <= float(r["expires_mono"]) and r.get("ai_initiated") and (not wp or p == wp) and (not rk or str(r.get("ai_run_id") or "") == rk) for p, r in self._records.items())

    def has_active_ai_preview(self) -> bool:
        now = self._now_mono()
        with self._lock:
            return any(r.get("status") in {"pending", "committing"} and r.get("ai_initiated") and now <= float(r["expires_mono"]) for r in self._records.values())

    def dismiss_active_ai_previews(self, *, ai_run_id: str = "", preview_id: str = "") -> list[str]:
        rk, wp, now = str(ai_run_id or "").strip(), str(preview_id or "").strip(), self._now_mono()
        if wp and not wp.startswith("apv_"): return []
        with self._lock:
            tgs = [(p, r) for p, r in self._records.items() if r.get("status") == "pending" and now <= float(r["expires_mono"]) and r.get("ai_initiated") and ((p == wp) if wp else ((str(r.get("ai_run_id") or "") == rk) if rk else True))]
            if not wp and not rk and len(tgs) > 1: return []
            out = []
            for p, r in tgs:
                r["status"] = "dismissed"
                if (rrk := r.get("ai_run_id") or "") and self._ai_runs.get(rrk) == p: self._ai_runs.pop(rrk, None)
                out.append(p)
        return out

    def create(
        self,
        *,
        op: str,
        draft_id: str,
        leg_role: str,
        target_order_id: int,
        affected_order_ids: list[int],
        identity_key: str,
        frozen: dict[str, Any],
        sheet: dict[str, Any],
        ai_initiated: bool = False,
        ai_run_id: str = "",
        actor_scope: str = "",
    ) -> dict[str, Any]:
        rk = str(ai_run_id or "").strip()
        if ai_initiated and not rk:
            raise ValueError("ai_initiated=True 时必须提供非空 ai_run_id")
        now_mono = self._now_mono()
        now_utc = self._now_utc()
        exp_utc = now_utc + timedelta(seconds=ACTION_PREVIEW_TTL_SEC)
        pid = f"apv_{secrets.token_urlsafe(16)}"
        sheet_copy = copy.deepcopy(sheet)
        sheet_copy["preview_id"] = pid
        sheet_copy["preview_ref"] = mask_preview_id(pid)
        rec = {
            "preview_id": pid,
            "preview_ref": mask_preview_id(pid),
            "status": "pending",
            "created_mono": now_mono,
            "expires_mono": now_mono + ACTION_PREVIEW_TTL_SEC,
            "expires_at": exp_utc.isoformat(),
            "ai_initiated": bool(ai_initiated),
            "ai_run_id": rk,
            "source": "ai_action_preview" if ai_initiated else "panel_action_preview",
            "actor_scope": str(actor_scope or "").strip(),
            "op": op,
            "draft_id": draft_id,
            "leg_role": leg_role,
            "target_order_id": int(target_order_id),
            "affected_order_ids": [int(x) for x in affected_order_ids],
            "identity_key": identity_key,
            "frozen": copy.deepcopy(frozen),
            "sheet": sheet_copy,
            "result": None,
            "commit_actor": "",
        }
        with self._lock:
            self._evict_if_full_locked(now_mono)
            self._records[pid] = rec
            if rk:
                self._ai_runs[rk] = pid
        return {
            "preview_id": pid,
            "preview_ref": rec["preview_ref"],
            "expires_at": rec["expires_at"],
            "expires_in_sec": int(ACTION_PREVIEW_TTL_SEC),
            "sheet": copy.deepcopy(sheet_copy),
        }

    def get_public(self, preview_id: str, *, actor: str = "") -> dict[str, Any] | None:
        pid = str(preview_id or "").strip()
        if not pid:
            return None
        now_mono = self._now_mono()
        with self._lock:
            rec = self._records.get(pid)
            if rec is None:
                return None
            if rec.get("actor_scope") and actor and rec["actor_scope"] != actor:
                return None
            if rec.get("status") != "pending" or now_mono > float(rec["expires_mono"]):
                return None
            return {
                "ok": True,
                "preview_id": pid,
                "preview_ref": rec["preview_ref"],
                "expires_at": rec["expires_at"],
                "expires_in_sec": max(1, int(round(float(rec["expires_mono"]) - now_mono))),
                "source": rec["source"],
                "ai_initiated": bool(rec["ai_initiated"]),
                "op": rec["op"],
                "draft_id": rec["draft_id"],
                "leg_role": rec["leg_role"],
                "target_order_id": rec["target_order_id"],
                "affected_order_ids": list(rec["affected_order_ids"]),
                "sheet": copy.deepcopy(rec["sheet"]),
            }

    def dismiss(self, preview_id: str, *, actor: str = "") -> bool:
        pid = str(preview_id or "").strip()
        if not pid:
            return False
        with self._lock:
            rec = self._records.get(pid)
            if rec is None:
                return False
            if rec.get("actor_scope") and actor and rec["actor_scope"] != actor:
                return False
            if rec.get("status") != "pending":
                return False
            rec["status"] = "dismissed"
            rk = rec.get("ai_run_id") or ""
            if rk and self._ai_runs.get(rk) == pid:
                self._ai_runs.pop(rk, None)
            return True

    def peek_precheck(self, preview_id: str, *, actor: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        """无副作用只读预检（不消费预览，幂等重放直接返回历史终态结果）。"""
        pid = str(preview_id or "").strip()
        if not pid:
            return None, {**_err("missing_preview", "缺少改撤预览凭证 preview_id，请先生成预览"), "status_code": 400}
        now_mono = self._now_mono()
        with self._lock:
            rec = self._records.get(pid)
            if rec is None:
                return None, {**_err("preview_not_found", "改撤预览不存在或已失效，请重新发起预览"), "status_code": 404}
            if rec.get("actor_scope") and actor and rec["actor_scope"] != actor:
                return None, {**_err("actor_forbidden", "当前操作人与预览发起人不匹配，拒绝提交"), "status_code": 403}
            st = str(rec.get("status") or "")
            if st in {"succeeded", "rejected", "failed"} and isinstance(rec.get("result"), dict):
                if rec.get("commit_actor") and actor and rec["commit_actor"] != actor:
                    return None, {**_err("actor_forbidden", "幂等重放操作人与原提交人不匹配"), "status_code": 403}
                cached = copy.deepcopy(rec["result"])
                cached["idempotent_replay"] = True
                return None, cached
            if st == "committing":
                return None, {**_err("committing_conflict", "该改撤请求正在处理中，请勿重复点击"), "status_code": 409}
            if st == "dismissed":
                return None, {**_err("preview_dismissed", "该改撤预览已取消，请重新发起预览"), "status_code": 400}
            if st == "expired" or now_mono > float(rec["expires_mono"]):
                rec["status"] = "expired"
                rk = rec.get("ai_run_id") or ""
                if rk and self._ai_runs.get(rk) == pid:
                    self._ai_runs.pop(rk, None)
                return None, {**_err("preview_expired", "该改撤预览已超过 60 秒有效期，请重新预览"), "status_code": 400}
            dwell = now_mono - float(rec["created_mono"])
            if dwell + 1e-9 < MIN_COMMIT_DWELL_SEC:
                return None, {
                    **_err("dwell_too_short", "请先核对差异条款（需等待至少 1 秒冷静期后再点确认）"),
                    "status_code": 409,
                }
            return copy.deepcopy(rec), None

    def claim_for_commit(self, preview_id: str, *, actor: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        """持锁原子认领 pending -> committing；若并发已被他人处理则走幂等/冲突返回。"""
        pid = str(preview_id or "").strip()
        now_mono = self._now_mono()
        with self._lock:
            rec = self._records.get(pid)
            if rec is None:
                return None, {**_err("preview_not_found", "改撤预览不存在或已失效"), "status_code": 404}
            if rec.get("actor_scope") and actor and rec["actor_scope"] != actor:
                return None, {**_err("actor_forbidden", "当前操作人与预览发起人不匹配"), "status_code": 403}
            st = str(rec.get("status") or "")
            if st in {"succeeded", "rejected", "failed"} and isinstance(rec.get("result"), dict):
                cached = copy.deepcopy(rec["result"])
                cached["idempotent_replay"] = True
                return None, cached
            if st == "committing":
                return None, {**_err("committing_conflict", "该改撤请求正在处理中，请勿重复点击"), "status_code": 409}
            if st != "pending":
                return None, {**_err("preview_unavailable", "该改撤预览已结束，请重新发起预览"), "status_code": 400}
            if now_mono > float(rec["expires_mono"]):
                rec["status"] = "expired"
                rk = rec.get("ai_run_id") or ""
                if rk and self._ai_runs.get(rk) == pid:
                    self._ai_runs.pop(rk, None)
                return None, {**_err("preview_expired", "该改撤预览已过期，请重新预览"), "status_code": 400}
            rec["status"] = "committing"
            rec["commit_actor"] = actor
            return copy.deepcopy(rec), None

    def finalize_commit(self, preview_id: str, *, final_status: str, payload: dict[str, Any]) -> None:
        pid = str(preview_id or "").strip()
        with self._lock:
            rec = self._records.get(pid)
            if rec is None:
                return
            rec["status"] = final_status
            rec["result"] = copy.deepcopy(payload)
            rk = rec.get("ai_run_id") or ""
            if rk and self._ai_runs.get(rk) == pid:
                self._ai_runs.pop(rk, None)

    def mark_pending_action(
        self,
        *,
        identity_keys: list[str],
        draft_id: str,
        op: str,
        order_snapshots: dict[int, dict[str, Any]],
    ) -> None:
        now_mono = self._now_mono()
        status_label = "PendingCancel" if op == "cancel" else "PendingReplace"
        with self._lock:
            for oid, snap in order_snapshots.items():
                ikey = str(snap.get("identity_key") or "")
                if not ikey:
                    continue
                self._pending_actions[ikey] = {
                    "identity_key": ikey,
                    "draft_id": draft_id,
                    "order_id": int(oid),
                    "op": op,
                    "status": status_label,
                    "prev_status": str(snap.get("status") or ""),
                    "prev_limit_price": snap.get("limit_price"),
                    "prev_aux_price": snap.get("aux_price"),
                    "prev_filled": float(snap.get("filled") or 0.0),
                    "expires_mono": now_mono + PENDING_ACTION_MAX_SEC,
                }
            for ikey in identity_keys:
                if ikey not in self._pending_actions:
                    self._pending_actions[ikey] = {
                        "identity_key": ikey,
                        "draft_id": draft_id,
                        "order_id": 0,
                        "op": op,
                        "status": status_label,
                        "prev_status": "",
                        "prev_limit_price": None,
                        "prev_aux_price": None,
                        "prev_filled": 0.0,
                        "expires_mono": now_mono + PENDING_ACTION_MAX_SEC,
                    }

    def reconcile_pending_actions(self, live_orders: list[Any], engine_cid: int) -> None:
        now_mono = self._now_mono()
        by_ikey: dict[str, Any] = {}
        by_oid: dict[int, Any] = {}
        for o in live_orders or []:
            by_ikey[order_identity_key(o)] = o
            oid = int(getattr(o, "ib_order_id", 0) or 0)
            if oid > 0 and not is_manual_order(o, engine_cid):
                by_oid[oid] = o
        with self._lock:
            for ikey, rec in list(self._pending_actions.items()):
                if now_mono > float(rec["expires_mono"]):
                    self._pending_actions.pop(ikey, None)
                    continue
                live = by_ikey.get(ikey)
                if live is None and int(rec.get("order_id") or 0) > 0:
                    cand = by_oid.get(int(rec["order_id"]))
                    if cand is not None and str(getattr(cand, "order_ref", "") or "") in {"", str(rec.get("draft_id") or "")}:
                        live = cand
                if live is None:
                    # 订单已从活动挂单消失 -> 清除挂起态
                    self._pending_actions.pop(ikey, None)
                    continue
                st = str(getattr(live, "status", "") or "").lower()
                if st in DONE_ORDER_STATUS or st != str(rec.get("prev_status") or "").lower():
                    self._pending_actions.pop(ikey, None)
                    continue
                live_lmt = getattr(live, "limit_price", None)
                live_aux = getattr(live, "aux_price", None)
                live_filled = float(getattr(live, "filled", 0) or 0)
                if _px_diff(live_lmt, rec.get("prev_limit_price")) or _px_diff(live_aux, rec.get("prev_aux_price")):
                    self._pending_actions.pop(ikey, None)
                    continue
                if abs(live_filled - float(rec.get("prev_filled") or 0)) > 1e-6:
                    self._pending_actions.pop(ikey, None)

    def has_active_or_pending(self) -> bool:
        """只读探测是否存在未过期的活跃改撤预览或等待券商回报的挂起动作。"""
        now_mono = self._now_mono()
        with self._lock:
            if any(
                rec.get("status") in {"pending", "committing"}
                and now_mono <= float(rec.get("expires_mono", 0.0))
                for rec in self._records.values()
            ):
                return True
            return any(
                now_mono <= float(rec.get("expires_mono", 0.0))
                for rec in self._pending_actions.values()
            )

    def has_pending_action(self, identity_key: str, draft_id: str) -> dict[str, Any] | None:
        with self._lock:
            rec = self._pending_actions.get(identity_key)
            if rec is not None:
                return dict(rec)
            if draft_id:
                for item in self._pending_actions.values():
                    if item.get("draft_id") == draft_id:
                        return dict(item)
            return None


def _px_diff(a: Any, b: Any) -> bool:
    fa = None if a in (None, "") else float(a)
    fb = None if b in (None, "") else float(b)
    if fa is None and fb is None:
        return False
    if fa is None or fb is None:
        return True
    return abs(fa - fb) > 1e-6


def _action_store(rt: Any) -> OrderActionPreviewStore:
    store = getattr(rt, "_order_action_previews", None)
    if store is None:
        store = OrderActionPreviewStore(clock=getattr(rt, "clock", None))
        setattr(rt, "_order_action_previews", store)
    return store


def _ticket_preview_store_if_exists(rt: Any):
    return getattr(rt, "_order_previews", None)


def _readonly_confirmed(rt: Any) -> bool:
    ro_fn = getattr(rt.broker, "readonly_status", None)
    if not callable(ro_fn):
        return False
    try:
        return bool(ro_fn().confirmed)
    except Exception:
        return False


def _order_candidate_view(o: Any, *, engine_cid: int, draft: Any = None, leg_role: str = "") -> dict[str, Any]:
    oid = int(getattr(o, "ib_order_id", 0) or 0)
    cid = int(getattr(o, "client_id", 0) or 0)
    return {
        "ib_order_id": oid,
        "perm_id": int(getattr(o, "perm_id", 0) or 0),
        "client_id": cid,
        "manual": is_manual_order(o, engine_cid) or oid <= 0,
        "draft_id": draft.id if draft is not None else "",
        "leg_role": leg_role,
        "leg_role_zh": _LEG_ZH.get(leg_role, leg_role),
        "symbol": str(getattr(o, "symbol", "") or ""),
        "side": str(getattr(o, "side", "") or ""),
        "qty": float(getattr(o, "qty", 0) or 0),
        "filled": float(getattr(o, "filled", 0) or 0),
        "order_type": str(getattr(o, "order_type", "") or ""),
        "limit_price": getattr(o, "limit_price", None),
        "stop_price": getattr(o, "aux_price", None),
        "status": str(getattr(o, "status", "") or ""),
    }


def _select_target_order(
    rt: Any,
    live_orders: list[Any],
    *,
    op: str,
    symbol: str,
    draft_id_in: str,
    want_oid: int | None,
    want_pid: int | None,
    want_leg: str,
) -> tuple[Any | None, Any | None, str, dict[str, Any] | None]:
    """按零模糊规则定位唯一可操作的合天引擎委托与已证明草稿，遇到手工单或歧义直接阻断。"""
    engine_cid = int(getattr(rt.cfg, "ib_client_id", 0) or 0)
    manuals: list[Any] = []
    engines: list[Any] = []
    done_matches: list[Any] = []
    for o in live_orders:
        oid = int(getattr(o, "ib_order_id", 0) or 0)
        st = str(getattr(o, "status", "") or "").lower()
        if is_manual_order(o, engine_cid) or oid <= 0:
            manuals.append(o)
        elif st in DONE_ORDER_STATUS:
            done_matches.append(o)
        else:
            engines.append(o)

    # 1. 显式点名外部手工单或 orderId=0 必须优先硬拦截
    if want_oid == 0:
        return None, None, "", _err("manual_order_forbidden", MANUAL_ORDER_FORBIDDEN_ZH, manual_order=True)
    if want_pid is not None and want_pid > 0:
        if any(int(getattr(o, "perm_id", 0) or 0) == want_pid for o in manuals):
            return None, None, "", _err("manual_order_forbidden", MANUAL_ORDER_FORBIDDEN_ZH, manual_order=True)
    if want_oid is not None and want_oid > 0:
        manual_hit = [o for o in manuals if int(getattr(o, "ib_order_id", 0) or 0) == want_oid]
        engine_hit = [o for o in engines if int(getattr(o, "ib_order_id", 0) or 0) == want_oid]
        if manual_hit and not engine_hit:
            return None, None, "", _err("manual_order_forbidden", MANUAL_ORDER_FORBIDDEN_ZH, manual_order=True)

    # 2. 若传了 draft_id，先做精确解析（无模糊匹配）
    resolved_draft = None
    if draft_id_in:
        ident = confirm_identifier({"draft_id": draft_id_in}, draft_id_in)
        resolved_draft, rerr = resolve_confirm_draft(rt.store, ident)
        if resolved_draft is None:
            if any(str(getattr(o, "order_ref", "") or "").strip() == draft_id_in for o in manuals):
                return None, None, "", _err("manual_order_forbidden", MANUAL_ORDER_FORBIDDEN_ZH, manual_order=True)
            return None, None, "", _err("order_not_found", rerr or f"未找到与草稿 {draft_id_in} 匹配的委托")

    # 3. 对引擎活动单按用户显式给定键交叉过滤
    matched: list[Any] = list(engines)
    if want_pid is not None and want_pid > 0:
        matched = [o for o in matched if int(getattr(o, "perm_id", 0) or 0) == want_pid]
    if want_oid is not None and want_oid > 0:
        matched = [o for o in matched if int(getattr(o, "ib_order_id", 0) or 0) == want_oid]
    if symbol:
        sym_norm = _norm_symbol(symbol)
        matched = [o for o in matched if _norm_symbol(getattr(o, "symbol", "")) == sym_norm]
    if resolved_draft is not None:
        rec = read_record(rt.store.conn, resolved_draft) or record_from_draft(resolved_draft)
        draft_oids = set()
        if resolved_draft.ib_order_id:
            draft_oids.add(int(resolved_draft.ib_order_id))
        for role_k in ("parent", "take_profit", "stop_loss"):
            l_oid = int(((rec or {}).get(role_k) or {}).get("order_id") or 0)
            if l_oid > 0:
                draft_oids.add(l_oid)
        matched = [
            o
            for o in matched
            if int(getattr(o, "ib_order_id", 0) or 0) in draft_oids
            or str(getattr(o, "order_ref", "") or "") in {resolved_draft.id, resolved_draft.idempotency_key}
        ]

    if not matched:
        if symbol:
            sym_norm = _norm_symbol(symbol)
            if any(_norm_symbol(getattr(o, "symbol", "")) == sym_norm for o in manuals):
                return None, None, "", _err("manual_order_forbidden", MANUAL_ORDER_FORBIDDEN_ZH, manual_order=True)
        if want_oid and any(int(getattr(o, "ib_order_id", 0) or 0) == want_oid for o in done_matches):
            return None, None, "", _err("order_already_done", f"委托 #{want_oid} 已成交或已撤销，无需再次操作")
        return None, None, "", _err("order_not_found", "未在活动挂单中找到匹配的合天引擎委托（可能已成交、已撤或不在挂单列表）")

    # 若仅按 symbol 定位且同标的另存在外部手工单，且未指定任何明确编号 -> 拒猜并列明情况
    if symbol and not want_oid and not want_pid and not draft_id_in:
        sym_norm = _norm_symbol(symbol)
        manual_same_sym = [o for o in manuals if _norm_symbol(getattr(o, "symbol", "")) == sym_norm]
        if manual_same_sym:
            cands = [_order_candidate_view(o, engine_cid=engine_cid) for o in matched]
            return (
                None,
                None,
                "",
                _err(
                    "ambiguous",
                    f"{sym_norm} 当前同时存在 {len(matched)} 笔合天引擎挂单与 {len(manual_same_sym)} 笔外部手工单（不可由 AI 改撤），请直接指定要操作的引擎单号 ib_order_id",
                    ambiguous=True,
                    candidates=cands,
                ),
            )

    # 4. 逐条执行正向归属证明（禁止模糊匹配）
    proven: list[tuple[Any, Any, str]] = []
    prove_errors: list[str] = []
    for o in matched:
        draft, role, perr = prove_engine_order_draft(
            rt.store,
            o,
            engine_client_id=engine_cid,
            allow_partial_cancel=(op == "cancel"),
        )
        if draft is None or perr:
            prove_errors.append(f"#{getattr(o, 'ib_order_id', '?')}：{perr}")
            continue
        if resolved_draft is not None and draft.id != resolved_draft.id:
            prove_errors.append(f"#{getattr(o, 'ib_order_id', '?')} 不属于指定草稿 {resolved_draft.id}")
            continue
        proven.append((o, draft, role))

    if not proven:
        return None, None, "", _err("ownership_failed", "；".join(prove_errors) or "无法正向证明该委托归属合天引擎")

    # 5. 多腿 / 多单消歧（严禁自动猜选）
    if len(proven) == 1:
        o, d, r = proven[0]
        if want_leg and r != want_leg:
            return None, None, "", _err("leg_mismatch", f"目标单 #{o.ib_order_id} 实际为 {_LEG_ZH.get(r, r)}，与指定腿 {want_leg} 不符")
        if op == "cancel" and want_leg:
            rec = read_record(rt.store.conn, d) or record_from_draft(d)
            is_multi = bool(
                (d.extra or {}).get("oca_pair")
                or sum(1 for rk in ("parent", "take_profit", "stop_loss") if int(((rec or {}).get(rk) or {}).get("order_id") or 0) > 0) > 1
            )
            if is_multi and not parent_already_filled(d, rec, rt.broker, int(((rec or {}).get("parent") or {}).get("order_id") or 0), engine_cid=engine_cid):
                return None, None, "", _err("cancel_group_only", "括号单/OCA 撤单按整组提交（主单仍在挂时不能单撤单腿），请不传 leg 后整组预览撤销")
        return o, d, r, None

    distinct_drafts = {d.id for _o, d, _r in proven}
    cands = [_order_candidate_view(o, engine_cid=engine_cid, draft=d, leg_role=r) for o, d, r in proven]
    if len(distinct_drafts) > 1:
        return (
            None,
            None,
            "",
            _err(
                "ambiguous",
                f"命中 {len(proven)} 笔不同引擎委托，请明确指定 ib_order_id 或 draft_id后再操作",
                ambiguous=True,
                candidates=cands,
            ),
        )

    # 同一张多腿（bracket / oca_pair）草稿的多个工作腿
    single_draft = proven[0][1]
    if want_leg:
        leg_hits = [(o, d, r) for o, d, r in proven if r == want_leg]
        if len(leg_hits) == 1:
            if op == "cancel":
                return (
                    None,
                    None,
                    "",
                    _err("cancel_group_only", "括号单/OCA 撤单按整组或全部保护子腿一起提交，请不传 leg 后整组预览撤销"),
                )
            return leg_hits[0][0], leg_hits[0][1], leg_hits[0][2], None
        return None, None, "", _err("ambiguous", f"未找到或不止一条匹配 {want_leg} 腿的挂单，请明确指定 ib_order_id", ambiguous=True, candidates=cands)

    if op == "amend":
        return (
            None,
            None,
            "",
            _err(
                "ambiguous",
                f"组合单 {single_draft.symbol} 当前有 {len(proven)} 条活动子腿，请明确指定要改价的 leg（parent / take_profit / stop_loss）或 ib_order_id",
                ambiguous=True,
                candidates=cands,
            ),
        )

    # op == "cancel" 且仅属同一张草稿：由 bracket_cancel_plan 整组取消，优先锚定主单或第一活动腿
    parent_hits = [item for item in proven if item[2] == "parent"]
    chosen = parent_hits[0] if parent_hits else proven[0]
    return chosen[0], chosen[1], chosen[2], None


def _evaluate_spread_crossing(
    *,
    side: str,
    order_type: str,
    limit_price: float,
    stop_price: float | None,
    quote: Any,
    cfg: Any,
    now: datetime,
) -> tuple[str, bool | None, list[str]]:
    """同时校验新限价与新止损触发价是否穿盘口；非实时/无盘口明确返回无法判断。"""
    notes: list[str] = []
    if quote is None:
        return "unknown_non_realtime", None, notes
    md = int(getattr(quote, "market_data_type", 1) or 0)
    delayed = bool(getattr(quote, "delayed", False)) or md in {2, 3, 4}
    fresh = quote_is_fresh(quote, now, float(getattr(cfg, "quote_max_age_sec", 60) or 60))
    if delayed or md not in {0, 1} or not fresh:
        return "unknown_non_realtime", None, notes

    bid = float(getattr(quote, "bid", 0) or 0)
    ask = float(getattr(quote, "ask", 0) or 0)
    last = float(getattr(quote, "last", 0) or 0)
    eff_ask = ask if ask > 0 else last
    eff_bid = bid if bid > 0 else last
    if eff_ask <= 0 and eff_bid <= 0:
        notes.append("当前实时买一/卖一/现价均为空，无法判断是否穿盘口立即成交")
        return "unknown_non_realtime", None, notes

    crossing = False
    s_up = str(side or "").strip().upper()
    if s_up == "BUY" and eff_ask > 0 and limit_price >= eff_ask - 1e-9:
        crossing = True
        notes.append(f"买入新限价 {limit_price:g} 已达到或高于当前卖一/现价 {eff_ask:g}（穿盘口），报出后可能立即成交")
    elif s_up == "SELL" and eff_bid > 0 and limit_price <= eff_bid + 1e-9:
        crossing = True
        notes.append(f"卖出新限价 {limit_price:g} 已达到或低于当前买一/现价 {eff_bid:g}（穿盘口），报出后可能立即成交")

    if order_type == "STP LMT" and stop_price is not None and stop_price > 0:
        if s_up == "BUY" and eff_ask > 0 and stop_price <= eff_ask + 1e-9:
            crossing = True
            notes.append(f"买入止损触发价 {stop_price:g} 处于或低于当前卖一/现价 {eff_ask:g}，报出后可能立即触发")
        elif s_up == "SELL" and eff_bid > 0 and stop_price >= eff_bid - 1e-9:
            crossing = True
            notes.append(f"卖出止损触发价 {stop_price:g} 处于或高于当前买一/现价 {eff_bid:g}，报出后可能立即触发")

    return ("checked_crossing" if crossing else "checked_ok"), crossing, notes


def _build_contract_label(draft: Any, live_order: Any) -> str:
    extra = dict(getattr(draft, "extra", None) or {})
    sec_type = str(getattr(live_order, "sec_type", "") or extra.get("sec_type") or "STK").upper()
    local_sym = str(getattr(live_order, "local_symbol", "") or extra.get("local_symbol") or "")
    expiry = str(getattr(live_order, "expiry", "") or extra.get("expiry") or "")
    strike = float(getattr(live_order, "strike", 0) or extra.get("strike") or 0.0)
    right = str(getattr(live_order, "right", "") or extra.get("right") or "").upper()[:1]
    return contract_label(str(draft.symbol or ""), sec_type, local_sym, expiry, strike, right)


def create_order_action_preview(
    rt: Any,
    raw: dict[str, Any] | None,
    *,
    ai_initiated: bool = False,
    ai_run_id: str = "",
    actor_scope: str = "",
) -> dict[str, Any]:
    """为既有的合天引擎活动挂单签发 60s 一次性改价或撤单只读预览，绝不签发 confirm_token。"""
    params = dict(raw or {})
    op = str(params.get("op") or params.get("action") or "").strip().lower()
    if op not in {"cancel", "amend"}:
        return _err("invalid_op", "op 只能为 amend（改价）或 cancel（撤单）")
    rk = str(ai_run_id or params.get("ai_run_id") or "").strip()
    if ai_initiated and not rk:
        return _err("missing_ai_run_id", "ai_initiated=True 时必须提供非空 ai_run_id")

    for k in ("symbol", "draft_id", "ib_order_id", "order_id", "perm_id", "order_ref"):
        if _is_fuzzy_input(params.get(k)):
            return _err("fuzzy_target_forbidden", "禁止使用模糊表述（如最新/刚才/那单/all），请明确提供委托单号或标的代码")

    symbol = _norm_symbol(str(params.get("symbol") or ""))
    draft_id_in = str(params.get("draft_id") or "").strip()
    raw_oid = params.get("ib_order_id") if params.get("ib_order_id") not in (None, "") else params.get("order_id")
    want_oid, oid_err = _parse_pos_int(raw_oid)
    if oid_err:
        return _err("invalid_order_id", oid_err)
    want_pid, pid_err = _parse_pos_int(params.get("perm_id"))
    if pid_err:
        return _err("invalid_perm_id", pid_err)
    want_leg, leg_err = _normalize_leg(params.get("leg"))
    if leg_err:
        return _err("invalid_leg", leg_err)
    if not symbol and not draft_id_in and want_oid is None and want_pid is None:
        return _err("missing_target", "请至少指定目标委托的 ib_order_id、draft_id、perm_id 或 symbol")

    live_orders, book_err = book_orders_strict(rt.broker)
    if live_orders is None:
        return _err("broker_unavailable", book_err)

    store = _action_store(rt)
    store.reconcile_pending_actions(live_orders, int(rt.cfg.ib_client_id))

    selected_order, draft, leg_role, sel_err = _select_target_order(
        rt,
        live_orders,
        op=op,
        symbol=symbol,
        draft_id_in=draft_id_in,
        want_oid=want_oid,
        want_pid=want_pid,
        want_leg=want_leg,
    )
    if sel_err is not None or selected_order is None or draft is None:
        return sel_err or _err("order_not_found", "未找到可操作委托")

    live_status = str(getattr(selected_order, "status", "") or "").lower()
    if live_status in TRANSITIONAL_ORDER_STATUS:
        return _err("transitional_status", f"该委托正处于 {selected_order.status} 流转状态，请稍候刷新订单工作台后再试")

    ikey = order_identity_key(selected_order)
    pending_act = store.has_pending_action(ikey, draft.id)
    if pending_act is not None:
        return _err(
            "pending_action",
            f"该委托已有正在处理中的指令（{pending_act['status']}），等待 Gateway 回报更新后才可再次操作",
        )

    now_utc = rt.clock.now_utc()
    extra = dict(getattr(draft, "extra", None) or {})
    record = read_record(rt.store.conn, draft) or record_from_draft(draft)
    is_multi = bool(
        extra.get("oca_pair")
        or (
            record is not None
            and sum(1 for rk_leg in ("parent", "take_profit", "stop_loss") if int(((record.get(rk_leg) or {}).get("order_id") or 0)) > 0) > 1
        )
    )
    sec_type = str(extra.get("sec_type") or getattr(selected_order, "sec_type", "") or "STK").upper()
    penny_cfg = extra.get("penny_pilot") if "penny_pilot" in extra else None
    min_tick = float(extra.get("min_tick") or 0.0)
    tick_inc = extra.get("tick_increments")
    clabel = _build_contract_label(draft, selected_order)
    ai_note = str(params.get("note") or "")[:160].strip()
    trading_on = bool(getattr(rt.cfg, "trading_enabled", False))
    ro_on = _readonly_confirmed(rt)

    warnings: list[str] = []
    if not trading_on:
        warnings.append("当前交易开关未开启（只读预览，确认提交将被拦截）")
    if ro_on:
        warnings.append("IB Gateway 处于只读模式（Read-Only），提交将被拦截")

    if op == "cancel":
        targets, p_filled, p_id, plan_err = bracket_cancel_plan(
            draft,
            record if is_multi else None,
            rt.broker,
            engine_cid=int(rt.cfg.ib_client_id),
            orders=live_orders,
            fail_closed=True,
        )
        if plan_err or not targets:
            return _err("cancel_plan_failed", plan_err or "未能计算有效的可撤订单集")

        by_oid = {int(getattr(o, "ib_order_id", 0) or 0): o for o in live_orders if not is_manual_order(o, int(rt.cfg.ib_client_id))}
        legs_view: list[dict[str, Any]] = []
        leg_snapshots: dict[str, dict[str, Any]] = {}
        for tid in targets:
            live_leg = by_oid.get(int(tid))
            role_for_tid = leg_role
            if record and is_multi:
                for rk_leg in ("parent", "take_profit", "stop_loss"):
                    if int(((record.get(rk_leg) or {}).get("order_id") or 0)) == int(tid):
                        role_for_tid = rk_leg
                        break
            lmt_val = getattr(live_leg, "limit_price", None) if live_leg is not None else None
            aux_val = getattr(live_leg, "aux_price", None) if live_leg is not None else None
            st_val = str(getattr(live_leg, "status", "") or "Working") if live_leg is not None else "Pending"
            otype_val = str(getattr(live_leg, "order_type", "") or draft.order_type or "") if live_leg is not None else str(draft.order_type or "")
            filled_val = float(getattr(live_leg, "filled", 0) or 0) if live_leg is not None else 0.0
            qty_val = float(getattr(live_leg, "qty", 0) or draft.qty or 0) if live_leg is not None else float(draft.qty or 0)
            if filled_val > 0 and role_for_tid == "parent":
                warnings.append(f"主单 #{tid} 已部分成交 {filled_val:g}/{qty_val:g}，撤单将仅撤回剩余未成交部分")
            legs_view.append(
                {
                    "ib_order_id": int(tid),
                    "leg_role": role_for_tid,
                    "leg_role_zh": _LEG_ZH.get(role_for_tid, role_for_tid),
                    "order_type": otype_val,
                    "limit_price": lmt_val,
                    "stop_price": aux_val,
                    "qty": qty_val,
                    "filled": filled_val,
                    "status": st_val,
                }
            )
            leg_snapshots[str(int(tid))] = {
                "identity_key": order_identity_key(live_leg) if live_leg is not None else f"cid:{rt.cfg.ib_client_id}:oid:{int(tid)}",
                "had_live": live_leg is not None,
                "status": st_val.lower(),
                "limit_price": lmt_val,
                "aux_price": aux_val,
                "filled": filled_val,
            }

        if is_multi and p_filled:
            btn_label = f"确认撤销止盈/止损 ({'、'.join('#' + str(x) for x in targets)})"
            title = f"撤单核对：{clabel}（主单已成交，仅撤保护子腿）"
        elif is_multi:
            btn_label = f"确认整组撤单 ({len(targets)} 笔)"
            title = f"整组撤单核对：{clabel}"
        else:
            btn_label = f"确认撤单 #{targets[0]}"
            title = f"撤单核对：{clabel}"

        anchor_oid = int(selected_order.ib_order_id) if int(selected_order.ib_order_id) in targets else int(targets[0])
        frozen = {
            "op": "cancel",
            "draft_id": draft.id,
            "leg_role": leg_role,
            "target_order_id": anchor_oid,
            "affected_order_ids": [int(x) for x in targets],
            "identity_key": ikey,
            "symbol": draft.symbol,
            "sec_type": sec_type,
            "con_id": int(getattr(draft, "con_id", 0) or 0),
            "side": str(draft.side),
            "qty": float(draft.qty),
            "order_type": str(draft.order_type),
            "tif": str(extra.get("tif") or "DAY"),
            "bracket": is_multi,
            "parent_filled": bool(p_filled),
            "parent_order_id": int(p_id or 0),
            "leg_snapshots": leg_snapshots,
        }
        frozen["state_digest"] = _state_digest(frozen)
        sheet = {
            "title": title,
            "op": "cancel",
            "op_zh": "撤销委托",
            "symbol": str(draft.symbol),
            "contract_label": clabel,
            "side": str(getattr(selected_order, "side", "") or draft.side),
            "qty": float(getattr(selected_order, "qty", 0) or draft.qty),
            "order_type": str(getattr(selected_order, "order_type", "") or draft.order_type),
            "tif": str(getattr(selected_order, "tif", "") or extra.get("tif") or "DAY"),
            "draft_id": draft.id,
            "leg_role": leg_role,
            "leg_role_zh": _LEG_ZH.get(leg_role, leg_role),
            "target_order_id": anchor_oid,
            "affected_order_ids": [int(x) for x in targets],
            "bracket": is_multi,
            "parent_filled": bool(p_filled),
            "legs": legs_view,
            "before": {
                "limit_price": getattr(selected_order, "limit_price", None),
                "stop_price": getattr(selected_order, "aux_price", None),
                "status": str(getattr(selected_order, "status", "") or ""),
                "filled": float(getattr(selected_order, "filled", 0) or 0),
            },
            "after": {"status": "Cancelled"},
            "warnings": warnings,
            "spread_check_status": "not_applicable",
            "crosses_spread": None,
            "ai_note": ai_note,
            "ai_initiated": bool(ai_initiated),
            "button_label": btn_label,
            "trading_enabled": trading_on,
            "readonly": ro_on,
            "min_dwell_sec": MIN_COMMIT_DWELL_SEC,
            "state_digest": frozen["state_digest"],
        }
        affect_ids = [int(x) for x in targets]
        target_oid_top = anchor_oid
    else:
        # op == "amend"
        leg = extra_leg(draft, leg_role) if leg_role != "parent" else None
        if leg_role != "parent" and leg is None:
            return _err("missing_leg_def", "缺少目标子腿定义，禁止回退主单参数改价")
        target_otype = str((leg or {}).get("order_type") or (draft.order_type if leg_role == "parent" else "") or getattr(selected_order, "order_type", "") or "").upper()
        if target_otype not in AI_AMENDABLE_TYPES:
            return _err("non_amendable_type", f"{target_otype or '当前'} 类型挂单不支持 AI 直接改价（当前仅开放 LMT 与 STP LMT），如需改价请预览撤单后重下")
        if target_otype == "LMT" and params.get("stop_price") not in (None, ""):
            return _err("stop_price_forbidden_for_lmt", "LMT 限价单不支持设置触发价 stop_price")

        parity_err = verify_amend_outbound_parity(draft, leg, leg_role, selected_order)
        if parity_err:
            return _err("outbound_parity_mismatch", parity_err)

        target_side = str((leg or {}).get("side") or getattr(selected_order, "side", "") or draft.side).upper()
        target_qty = float((leg or {}).get("qty") or getattr(selected_order, "qty", 0) or draft.qty or 0)
        target_tif = str(getattr(selected_order, "tif", "") or extra.get("tif") or "DAY").upper()

        vwra_err = vwra_block_reason(
            symbol=draft.symbol,
            exchange=str(extra.get("exchange") or "SMART"),
            currency=str(extra.get("currency") or "USD"),
            order_type=target_otype,
            tif=target_tif,
            now=now_utc,
        )
        if vwra_err:
            return _err("vwra_blocked", vwra_err)

        old_limit_raw = getattr(selected_order, "limit_price", None)
        if old_limit_raw is None:
            old_limit_raw = (leg or {}).get("limit_price") if leg is not None else draft.limit_price
        old_limit_q = quantize_live_price(
            old_limit_raw,
            sec_type=sec_type,
            min_tick=min_tick,
            penny_pilot=penny_cfg,
            tick_increments=tick_inc,
        )
        old_stop_raw = getattr(selected_order, "aux_price", None)
        if old_stop_raw in (None, 0):
            old_stop_raw = (leg or {}).get("stop_price") if leg is not None else extra.get("stop_price")
        old_stop_q = quantize_live_price(
            old_stop_raw,
            sec_type=sec_type,
            min_tick=min_tick,
            penny_pilot=penny_cfg,
            tick_increments=tick_inc,
        )

        raw_new_limit = params.get("new_limit_price") if params.get("new_limit_price") not in (None, "") else params.get("limit_price")
        if raw_new_limit in (None, "") and target_otype == "STP LMT" and params.get("stop_price") not in (None, "") and old_limit_q:
            raw_new_limit = old_limit_q
            asked, _ = quantize_order_price(params["stop_price"], sec_type=sec_type, min_tick=min_tick, penny_pilot=penny_cfg, tick_increments=tick_inc)
            if asked and old_stop_q:  # 只说了触发价：限价跟着走，两个价的差距不变
                raw_new_limit = max(0.01, round(old_limit_q + asked - old_stop_q, 4))
        new_limit_q, lmt_err = quantize_order_price(
            raw_new_limit,
            sec_type=sec_type,
            min_tick=min_tick,
            penny_pilot=penny_cfg,
            tick_increments=tick_inc,
        )
        if lmt_err or new_limit_q is None:
            return _err("invalid_limit_price", lmt_err or "新限价无效")

        new_stop_q: float | None = None
        if target_otype == "STP LMT":
            raw_new_stop = params.get("stop_price") if params.get("stop_price") not in (None, "") else params.get("new_stop_price")
            if raw_new_stop in (None, ""):
                new_stop_q = old_stop_q
            else:
                new_stop_q, stop_err = quantize_order_price(
                    raw_new_stop,
                    sec_type=sec_type,
                    min_tick=min_tick,
                    penny_pilot=penny_cfg,
                    tick_increments=tick_inc,
                )
                if stop_err or new_stop_q is None:
                    return _err("invalid_stop_price", stop_err or "止损触发价无效")
            if new_stop_q is None or new_stop_q <= 0:
                return _err("missing_stop_price", "STP LMT 改价必须保留或指定大于 0 的触发价")
            if lost := gap_lost(raw_new_limit, raw_new_stop if raw_new_stop not in (None, "") else old_stop_q, new_limit_q, new_stop_q):
                return _err("gap_lost", lost)

        same_limit = old_limit_q is not None and abs(new_limit_q - old_limit_q) < 1e-9
        same_stop = target_otype != "STP LMT" or (old_stop_q is not None and new_stop_q is not None and abs(new_stop_q - old_stop_q) < 1e-9)
        if same_limit and same_stop:
            return _err("noop_amend", f"新限价（{new_limit_q:g}）与当前挂单完全一致，无需改单")

        quote = rt._quote_for_draft(draft)
        preview_quote_last = (
            float(getattr(quote, "last", 0) or 0.0)
            if (quote is not None and quote_is_fresh(quote, now_utc, float(rt.cfg.quote_max_age_sec)))
            else 0.0
        )

        if target_otype == "STP LMT" and new_stop_q is not None:
            ref_px = float(effective_quote_price(quote)[0] or 0.0) if quote is not None else 0.0
            if ref_px <= 0:
                ref_px = float(((extra.get("quote") or {}).get("last")) or 0.0)
            if ref_px > 0:
                side_err = stop_side_error(target_side, new_stop_q, new_limit_q, ref_px)
                if side_err:
                    return _err("invalid_stop_side", side_err)
            elif target_side == "BUY" and new_limit_q < new_stop_q:
                return _err("invalid_stop_side", f"买入止损限价（{new_limit_q:g}）必须大于或等于触发价（{new_stop_q:g}）")
            elif target_side == "SELL" and new_limit_q > new_stop_q:
                return _err("invalid_stop_side", f"卖出止损限价（{new_limit_q:g}）必须低于或等于触发价（{new_stop_q:g}）")

        spread_status, crosses_spread, spread_notes = _evaluate_spread_crossing(
            side=target_side,
            order_type=target_otype,
            limit_price=new_limit_q,
            stop_price=new_stop_q,
            quote=quote,
            cfg=rt.cfg,
            now=now_utc,
        )
        warnings.extend(spread_notes)

        if old_limit_q and old_limit_q > 0:
            pct = abs(new_limit_q - old_limit_q) / old_limit_q * 100.0
            if pct >= 5.0:
                warnings.append(f"本次改价幅度达 {pct:.1f}%（>= 5%），请仔细核对价格方向与数量级")

        live_filled = float(getattr(selected_order, "filled", 0) or 0)
        if live_filled > 0 or draft.state == DraftState.PARTIAL_FILL:
            warnings.append(f"该委托已部分成交 {live_filled:g}/{target_qty:g}，改价仅作用剩余部分（中途成交可能触发残留配比提示）")

        leg_conds = list((leg or {}).get("conditions") or []) if leg_role != "parent" else list((leg or {}).get("conditions") or extra.get("conditions") or [])
        leg_cond_zh = str(
            (leg or {}).get("conditions_zh")
            or (extra.get("conditions_zh") if leg_role == "parent" else "")
            or getattr(selected_order, "conditions_summary", "")
            or ""
        ).strip()

        target_oid_top = int(selected_order.ib_order_id)
        affect_ids = [target_oid_top]
        frozen = {
            "op": "amend",
            "draft_id": draft.id,
            "leg_role": leg_role,
            "target_order_id": target_oid_top,
            "affected_order_ids": affect_ids,
            "identity_key": ikey,
            "symbol": str(draft.symbol),
            "sec_type": sec_type,
            "con_id": int(getattr(draft, "con_id", 0) or 0),
            "side": target_side,
            "qty": target_qty,
            "order_type": target_otype,
            "tif": target_tif,
            "old_limit_price": old_limit_q,
            "new_limit_price": new_limit_q,
            "old_stop_price": old_stop_q,
            "new_stop_price": new_stop_q,
            "old_status": live_status,
            "old_filled": live_filled,
            "preview_quote_last": preview_quote_last,
            "spread_check_status": spread_status,
            "crosses_spread": crosses_spread,
            "conditions": leg_conds,
            "conditions_zh": leg_cond_zh,
        }
        frozen["state_digest"] = _state_digest(frozen)
        role_zh = _LEG_ZH.get(leg_role, leg_role)
        sheet = {
            "title": f"改价核对：{clabel} · {role_zh} #{target_oid_top}",
            "op": "amend",
            "op_zh": "修改限价",
            "symbol": str(draft.symbol),
            "contract_label": clabel,
            "side": target_side,
            "qty": target_qty,
            "order_type": target_otype,
            "tif": target_tif,
            "draft_id": draft.id,
            "leg_role": leg_role,
            "leg_role_zh": role_zh,
            "target_order_id": target_oid_top,
            "affected_order_ids": affect_ids,
            "bracket": is_multi,
            "legs": [],
            "conditions_zh": leg_cond_zh,
            "before": {
                "limit_price": old_limit_q,
                "stop_price": old_stop_q,
                "status": str(getattr(selected_order, "status", "") or ""),
                "filled": live_filled,
            },
            "after": {
                "limit_price": new_limit_q,
                "stop_price": new_stop_q,
            },
            "warnings": warnings,
            "spread_check_status": spread_status,
            "crosses_spread": crosses_spread,
            "ai_note": ai_note,
            "ai_initiated": bool(ai_initiated),
            "button_label": f"确认改价到 {new_limit_q:g}",
            "trading_enabled": trading_on,
            "readonly": ro_on,
            "min_dwell_sec": MIN_COMMIT_DWELL_SEC,
            "state_digest": frozen["state_digest"],
        }

    # 跨 Store 独占占位：同一 ai_run_id 至多允许一张待确认预览（下单或改撤）；显式 Live 跨轮替换时仅在校验通过后原子作废旧 pending 预览
    replace_ai_run, superseded_pid = bool(raw.get("_replace_ai_run")), ""
    with _CROSS_STORE_LOCK:
        if ai_initiated and rk:
            ticket_store = _ticket_preview_store_if_exists(rt)
            if replace_ai_run and not store.has_committing_ai_preview(ai_run_id=rk):
                d_t = ticket_store.dismiss_active_ai_previews(ai_run_id=rk) if ticket_store is not None else []
                d_a = store.dismiss_active_ai_previews(ai_run_id=rk)
                superseded_pid = (d_a[-1] if d_a else (d_t[-1] if d_t else ""))
            if (ticket_store is not None and ticket_store.has_active_ai_run(rk)) or store.has_active_ai_run(rk):
                return _err(
                    "active_preview_exists",
                    "本轮对话已有一张未消费的下单或改撤核对弹窗，请先处理当前核对窗后再发起下一条预览",
                )
        try:
            issued = store.create(
                op=op,
                draft_id=draft.id,
                leg_role=leg_role,
                target_order_id=target_oid_top,
                affected_order_ids=affect_ids,
                identity_key=ikey,
                frozen=frozen,
                sheet=sheet,
                ai_initiated=ai_initiated,
                ai_run_id=rk,
                actor_scope=actor_scope,
            )
        except ValueError as exc:
            return _err("invalid_request", str(exc))

    rt.store.audit(
        actor_scope or ("ai" if ai_initiated else "panel"),
        "action_preview_created",
        detail=f"{op}:{draft.id}:oid={target_oid_top}:ref={issued['preview_ref']}",
    )
    return {
        "ok": True,
        "preview_id": issued["preview_id"],
        "superseded_preview_id": superseded_pid,
        "preview_ref": issued["preview_ref"],
        "expires_at": issued["expires_at"],
        "expires_in_sec": issued["expires_in_sec"],
        "op": op,
        "draft_id": draft.id,
        "leg_role": leg_role,
        "ib_order_id": target_oid_top,
        "affected_order_ids": affect_ids,
        "ai_initiated": bool(ai_initiated),
        "sheet": issued["sheet"],
        "message": "",
    }


def order_action_preview_public(rt: Any, preview_id: str, *, actor: str = "") -> dict[str, Any] | None:
    return _action_store(rt).get_public(preview_id, actor=actor)


def dismiss_order_action_preview(rt: Any, preview_id: str, *, actor: str = "") -> bool:
    ok = _action_store(rt).dismiss(preview_id, actor=actor)
    if ok:
        rt.store.audit(actor or "panel", "action_preview_dismissed", detail=f"ref={mask_preview_id(preview_id)}")
    return ok


def _find_live_order_exact(
    live_orders: list[Any],
    *,
    identity_key: str,
    target_order_id: int,
    engine_cid: int,
    draft: Any,
) -> tuple[Any | None, str]:
    for o in live_orders:
        if order_identity_key(o) == identity_key:
            return o, ""
    # 允许仅当原本无 permId（cid:X:oid:Y）而在等待期间被 Gateway 分配 permId 时同 (cid, oid, order_ref) 升级识别
    if identity_key.startswith("cid:"):
        for o in live_orders:
            if (
                int(getattr(o, "client_id", 0) or 0) == engine_cid
                and int(getattr(o, "ib_order_id", 0) or 0) == int(target_order_id)
            ):
                ref = str(getattr(o, "order_ref", "") or "").strip()
                if not ref or ref in {draft.id, getattr(draft, "idempotency_key", "")}:
                    return o, ""
                return None, "活动委托 orderRef 发生变化，疑似单号撞号，拒绝提交"
    return None, "目标活动委托已不在挂单列表或唯一标识发生变更，请重新预览核对"


def _live_toctou_check(rt: Any, rec: dict[str, Any]) -> tuple[Any | None, dict[int, dict[str, Any]], dict[str, Any] | None]:
    """提交前最终只读重查：挂单仍在、身份与价格条款无漂移、新盘口未由安全升级为穿盘口。"""
    frozen = rec["frozen"]
    op = str(frozen["op"])
    engine_cid = int(getattr(rt.cfg, "ib_client_id", 0) or 0)
    live_orders, book_err = book_orders_strict(rt.broker)
    if live_orders is None:
        return None, {}, {**_err("broker_unavailable", book_err), "status_code": 409}

    draft = rt.store.get_draft(str(frozen["draft_id"]))
    if draft is None:
        return None, {}, {**_err("draft_missing", "关联本地草稿已不存在，拒绝执行"), "status_code": 409}

    live_order, find_err = _find_live_order_exact(
        live_orders,
        identity_key=str(frozen["identity_key"]),
        target_order_id=int(frozen["target_order_id"]),
        engine_cid=engine_cid,
        draft=draft,
    )
    if live_order is None:
        return None, {}, {**_err("toctou_stale", find_err), "status_code": 409}

    live_status = str(getattr(live_order, "status", "") or "").lower()
    if live_status in DONE_ORDER_STATUS or live_status in TRANSITIONAL_ORDER_STATUS:
        return None, {}, {**_err("toctou_stale", f"委托当前状态已变为 {live_order.status}，不可执行"), "status_code": 409}

    proven_draft, proven_role, prove_err = prove_engine_order_draft(
        rt.store,
        live_order,
        engine_client_id=engine_cid,
        allow_partial_cancel=(op == "cancel"),
    )
    if proven_draft is None or proven_draft.id != draft.id or proven_role != str(frozen["leg_role"]):
        return None, {}, {**_err("toctou_stale", prove_err or "委托归属关系自预览后发生变化，请重新预览"), "status_code": 409}

    record = read_record(rt.store.conn, draft) or record_from_draft(draft)
    is_multi = bool(frozen.get("bracket"))
    by_oid = {int(getattr(o, "ib_order_id", 0) or 0): o for o in live_orders if not is_manual_order(o, engine_cid)}
    snapshots: dict[int, dict[str, Any]] = {}

    if op == "cancel":
        targets, p_filled, _pid, plan_err = bracket_cancel_plan(
            draft,
            record if is_multi else None,
            rt.broker,
            engine_cid=engine_cid,
            orders=live_orders,
            fail_closed=True,
        )
        if plan_err or not targets:
            return None, {}, {**_err("toctou_stale", plan_err or "可撤目标委托集为空"), "status_code": 409}
        if sorted(targets) != sorted(int(x) for x in frozen["affected_order_ids"]):
            return None, {}, {**_err("toctou_stale", "待撤目标订单集合自预览后已发生变化，请重新预览核对"), "status_code": 409}
        if bool(p_filled) != bool(frozen.get("parent_filled")):
            return None, {}, {**_err("toctou_stale", "主单成交状态自预览后已变化，请重新预览核对"), "status_code": 409}
        old_snaps = frozen.get("leg_snapshots") or {}
        for tid in targets:
            lo = by_oid.get(int(tid))
            if lo is None:
                continue
            lst = str(getattr(lo, "status", "") or "").lower()
            lmt = getattr(lo, "limit_price", None)
            aux = getattr(lo, "aux_price", None)
            lfill = float(getattr(lo, "filled", 0) or 0)
            prev = old_snaps.get(str(int(tid))) or {}
            if prev and (
                (prev.get("had_live") and order_identity_key(lo) != prev.get("identity_key"))
                or lst in DONE_ORDER_STATUS
                or lst in TRANSITIONAL_ORDER_STATUS
                or _px_diff(lmt, prev.get("limit_price"))
                or _px_diff(aux, prev.get("aux_price"))
                or abs(lfill - float(prev.get("filled") or 0)) > 1e-6
            ):
                return None, {}, {**_err("toctou_stale", f"委托 #{tid} 价格或成交状态自预览后已发生变化，请重新预览"), "status_code": 409}
            snapshots[int(tid)] = {
                "identity_key": order_identity_key(lo),
                "status": lst,
                "limit_price": lmt,
                "aux_price": aux,
                "filled": lfill,
            }
        return live_order, snapshots, None

    # op == "amend" TOCTOU
    leg_role = str(frozen["leg_role"])
    leg = extra_leg(draft, leg_role) if leg_role != "parent" else None
    parity_err = verify_amend_outbound_parity(draft, leg, leg_role, live_order)
    if parity_err:
        return None, {}, {**_err("toctou_stale", parity_err), "status_code": 409}

    extra = dict(getattr(draft, "extra", None) or {})
    sec_type = str(frozen.get("sec_type") or "STK")
    penny_cfg = extra.get("penny_pilot") if "penny_pilot" in extra else None
    min_tick = float(extra.get("min_tick") or 0.0)
    tick_inc = extra.get("tick_increments")
    live_lmt_q = quantize_live_price(
        getattr(live_order, "limit_price", None),
        sec_type=sec_type,
        min_tick=min_tick,
        penny_pilot=penny_cfg,
        tick_increments=tick_inc,
    )
    if live_lmt_q is not None and frozen.get("old_limit_price") is not None and _px_diff(live_lmt_q, frozen.get("old_limit_price")):
        return None, {}, {**_err("toctou_stale", "当前挂单限价自预览后已变化，请重新预览核对"), "status_code": 409}
    live_aux_q = quantize_live_price(
        getattr(live_order, "aux_price", None),
        sec_type=sec_type,
        min_tick=min_tick,
        penny_pilot=penny_cfg,
        tick_increments=tick_inc,
    )
    if frozen.get("old_stop_price") is not None and live_aux_q is not None and _px_diff(live_aux_q, frozen.get("old_stop_price")):
        return None, {}, {**_err("toctou_stale", "当前挂单触发价自预览后已变化，请重新预览核对"), "status_code": 409}
    live_fill = float(getattr(live_order, "filled", 0) or 0)
    if abs(live_fill - float(frozen.get("old_filled") or 0)) > 1e-6:
        return None, {}, {**_err("toctou_stale", "挂单已成交数量自预览后发生变化，请重新预览核对"), "status_code": 409}

    now_utc = rt.clock.now_utc()
    quote = rt._quote_for_draft(draft)
    dev_err = preview_price_deviation_reason(
        float(frozen.get("preview_quote_last") or 0.0), quote, rt.cfg, now_utc
    )
    if dev_err:
        return None, {}, {**_err("price_deviation_exceeded", dev_err), "status_code": 409}

    spread_status, crosses_now, _notes = _evaluate_spread_crossing(
        side=str(frozen["side"]),
        order_type=str(frozen["order_type"]),
        limit_price=float(frozen["new_limit_price"]),
        stop_price=frozen.get("new_stop_price"),
        quote=quote,
        cfg=rt.cfg,
        now=now_utc,
    )
    if frozen.get("spread_check_status") == "checked_ok" and spread_status == "checked_crossing" and crosses_now is True:
        return (
            None,
            {},
            {
                **_err("crossing_upgraded", "实时盘口已移动，新价格现已穿越盘口可能立即成交，请重新预览确认"),
                "status_code": 409,
            },
        )

    snapshots[int(frozen["target_order_id"])] = {
        "identity_key": order_identity_key(live_order),
        "status": live_status,
        "limit_price": getattr(live_order, "limit_price", None),
        "aux_price": getattr(live_order, "aux_price", None),
        "filled": live_fill,
    }
    return live_order, snapshots, None


def commit_order_action_preview(
    rt: Any,
    preview_id: str,
    *,
    actor: str,
    confirmed: Any,
) -> dict[str, Any]:
    """严格按 6 步安全顺序执行既有挂单改价或撤单确认，并通过 runtime 唯一通道入站 submit.py。"""
    # Step 1: 严格校验布尔确认与操作人凭证
    if type(confirmed) is not bool or confirmed is not True:
        return {**_err("not_confirmed", "必须显式传入 confirmed=True 才能执行"), "status_code": 400}

    cred_check = {
        "channel": "panel",
        "actor": str(actor or "").strip(),
        "utterance": "",
        "confirmed_at": rt.clock.now_utc().isoformat(),
    }
    owner_err = owner_confirmation_error(cred_check)
    if owner_err:
        rt.store.audit(str(actor or "panel"), "action_commit_rejected", detail=owner_err)
        return {**_err("owner_forbidden", owner_err), "status_code": 403}

    store = _action_store(rt)
    # Step 2: 无消费预检（TTL / 1s 停留 / 开关 / 只读 / 连接 / pending_action）
    peeked, early_err = store.peek_precheck(preview_id, actor=cred_check["actor"])
    if early_err is not None or peeked is None:
        return early_err or {**_err("preview_invalid", "改撤预览无效"), "status_code": 400}

    if not bool(getattr(rt.cfg, "trading_enabled", False)):
        return {**_err("disabled", "交易开关未打开，禁止执行改单或撤单"), "status_code": 403}
    if _readonly_confirmed(rt):
        return {**_err("readonly", "IB Gateway 处于只读模式，禁止执行改单或撤单"), "status_code": 403}

    is_conn = getattr(rt.broker, "is_connected", None)
    if callable(is_conn) and not is_conn():
        return {**_err("broker_disconnected", "未连接 IB Gateway，拒绝执行"), "status_code": 409}

    pending_act = store.has_pending_action(str(peeked["identity_key"]), str(peeked["draft_id"]))
    if pending_act is not None:
        return {
            **_err("pending_action", f"该委托尚有处理中指令（{pending_act['status']}），禁止重复提交"),
            "status_code": 409,
        }

    # Step 3: 抢草稿级非阻塞并发互斥锁（抢锁失败 409，绝不消费预览）
    draft_id = str(peeked["draft_id"])
    if not try_acquire_draft_action(draft_id):
        return {
            **_err("concurrent_action_conflict", "该委托正在执行另一项改单或撤单操作，请稍候核对"),
            "status_code": 409,
        }

    try:
        # Step 4: 持互斥锁原子认领 pending -> committing
        claimed, claim_err = store.claim_for_commit(preview_id, actor=cred_check["actor"])
        if claim_err is not None or claimed is None:
            return claim_err or {**_err("claim_failed", "认领改撤预览失败"), "status_code": 409}

        frozen = claimed["frozen"]
        op = str(frozen["op"])
        # Step 5: Fail-closed 实时挂单与盘口 TOCTOU 复核
        live_order, order_snaps, toctou_err = _live_toctou_check(rt, claimed)
        if toctou_err is not None or live_order is None:
            store.finalize_commit(preview_id, final_status="rejected", payload=toctou_err)
            rt.store.audit(
                cred_check["actor"],
                "action_commit_rejected",
                detail=f"{op}:{draft_id}:ref={claimed['preview_ref']}:{toctou_err.get('code')}",
            )
            return copy.deepcopy(toctou_err)

        # Step 6: 内部签发一次 confirm_token 并经 runtime -> trading/submit.py 执行
        if op == "cancel":
            token, terr = rt.issue_confirm_token(
                draft_id,
                action="cancel",
                order_id=str(frozen["target_order_id"]),
                target_ids=list(frozen["affected_order_ids"]),
            )
        else:
            token, terr = rt.issue_confirm_token(
                draft_id,
                action="amend",
                limit_price=float(frozen["new_limit_price"]),
                stop_price=frozen.get("new_stop_price"),
                order_id=str(frozen["target_order_id"]),
            )
        if terr or not token:
            res = {**_err("confirm_token_failed", terr or "签发确认令牌失败"), "status_code": 409}
            store.finalize_commit(preview_id, final_status="rejected", payload=res)
            return copy.deepcopy(res)

        cred = {
            "channel": "panel",
            "actor": cred_check["actor"],
            "confirmed_at": rt.clock.now_utc().isoformat(),
            "confirm_token": token,
            "draft_id": draft_id,
            "order_id": str(frozen["target_order_id"]),
        }
        if frozen["leg_role"] != "parent" and op == "amend":
            cred["leg"] = str(frozen["leg_role"])

        audit_meta = {
            "source": claimed["source"],
            "preview_ref": claimed["preview_ref"],
            "ai_initiated": bool(claimed["ai_initiated"]),
            "op": op,
            "leg_role": frozen["leg_role"],
            "state_digest": frozen["state_digest"],
        }
        if claimed["ai_run_id"]:
            audit_meta["ai_run_id"] = claimed["ai_run_id"]
        ai_note_meta = str((claimed.get("sheet") or {}).get("ai_note") or frozen.get("ai_note") or "")[:160].strip()
        if ai_note_meta:
            audit_meta["ai_note"] = ai_note_meta

        if op == "cancel":
            outcome = rt.confirm_cancel(
                draft_id,
                cred,
                expected_targets=list(frozen["affected_order_ids"]),
                fail_closed_book=True,
                audit_meta=audit_meta,
                already_locked=True,
            )
        else:
            outcome = rt.confirm_amend(
                draft_id,
                cred,
                float(frozen["new_limit_price"]),
                stop_price=frozen.get("new_stop_price"),
                expected_order_id=int(frozen["target_order_id"]),
                expected_leg_role=str(frozen["leg_role"]),
                expected_live_order=live_order,
                fail_closed_book=True,
                audit_meta=audit_meta,
                already_locked=True,
            )

        out_status = str(outcome.get("status") or ("submitted" if outcome.get("ok") else "rejected"))
        final_state = "succeeded" if outcome.get("ok") else ("failed" if out_status == "partial_rejected" else "rejected")
        http_code = 200 if outcome.get("ok") else (403 if out_status == "disabled" else 409)
        result_payload = {
            "ok": bool(outcome.get("ok")),
            "status": out_status,
            "status_code": http_code,
            "op": op,
            "draft_id": draft_id,
            "ib_order_id": outcome.get("order_id") or frozen["target_order_id"],
            "affected_order_ids": list(frozen["affected_order_ids"]),
            "preview_ref": claimed["preview_ref"],
            "message": str(outcome.get("message") or ""),
            "warnings": list(outcome.get("warnings") or []),
            "idempotent_replay": False,
        }
        if outcome.get("ok"):
            store.mark_pending_action(
                identity_keys=[str(frozen["identity_key"])],
                draft_id=draft_id,
                op=op,
                order_snapshots=order_snaps,
            )
            from ibkr_engine.engine_snapshot import next_snapshot_seq, snapshot_epoch

            result_payload["snapshot_seq"] = next_snapshot_seq()
            result_payload["snapshot_epoch"] = snapshot_epoch()
        store.finalize_commit(preview_id, final_status=final_state, payload=result_payload)
        rt.store.audit(
            cred_check["actor"],
            f"action_commit_{final_state}",
            detail=f"{op}:{draft_id}:oid={frozen['target_order_id']}:ref={claimed['preview_ref']}:{out_status}",
        )
        return copy.deepcopy(result_payload)
    finally:
        release_draft_action(draft_id)
