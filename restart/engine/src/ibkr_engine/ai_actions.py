"""合天全功能 AI 受控动作网关（严格物理隔离真实发单/撤单/改单，绑定短期 run_id 凭证 + 破坏性操作二次确认）。

安全铁律：
1. 物理隔离任何真实委托接口（绝不调用 confirm_and_submit / confirm_cancel / confirm_amend / placeOrder）。
2. 每轮 SSE 对话生成独立短期 `run_id` 与一次性 `run_token`；对话结束或中断立即吊销，防跨轮/跨标签串线。
3. 可逆操作直接落库并向当前 `run_id` 下发确定性 `ui_action` 事件；高破坏操作（删整份操作报告、清空自选）
   仅生成一次性 `confirm_card` 提案，必须由机主在前端点击「确认执行」才真正生效（免疫外部新闻 Prompt Injection）。
"""

from __future__ import annotations

import hmac
import logging
import queue
import re
import secrets
import threading
import time
from typing import Any

from ibkr_engine import features
from ibkr_engine.company_names import cached_company_names, display_company_name, resolve_company_alias
from ibkr_engine.engine_flex import effective_flex_report_meta
from ibkr_engine.picks_manual import add_member, load_members, manual_path
from ibkr_engine.pnl_reports import (
    build_op_report_detail,
    build_pnl_report,
    get_fill_pairing_detail,
    preview_fill_manual_pairing,
)
from ibkr_engine.stock_detail import normalize_symbol
from ibkr_engine.stock_picks import load_stock_picks
from ibkr_engine.watchlist_panel import parse_watch_symbol

ALLOWED_PAGES = frozenset(
    {
        "overview",
        "positions",
        "picks",
        "screener",
        "orders",
        "trades",
        "bookkeeping",
        "auto-trade",
        "drafts",
        "ai-drafts",
        "place",
        "news",
        "returns",
        "reports",
        "risk",
        "pacing",
        "status",
        "help",
        "stock",
    }
)

SYM_RE = re.compile(r"^[A-Z][A-Z0-9.]{0,14}$")


def validate_ui_route(
    page: str,
    *,
    symbol: str = "",
    tab: str = "",
    report_id: int | None = None,
) -> tuple[str | None, str | None]:
    p = str(page or "").strip().lower().lstrip("#")
    if p in {"watchlist", "follow", "desk"}:
        p = "picks"
    elif p in {"trade-history", "trades-history"}:
        p = "trades"
    elif p in {"accounting"}:
        p = "bookkeeping"
    if p in {"ledger", "pnl", "ops", "attr", "attribution", "best_time", "best-time", "fills"}:
        if p == "pnl" and not tab:
            tab = "pnl"
        elif p in {"ops", "fills"} and not tab:
            tab = "fills"
        elif p in {"best_time", "best-time"} and not tab:
            tab = "best_time"
        elif p in {"attr", "attribution"} and not tab:
            tab = "attr"
        p = "returns"
    if tab == "ops":
        tab = "fills"
    if p not in ALLOWED_PAGES or (p == "auto-trade" and not features.on("grid")):
        return None, f"不支持跳转到未注册页面：{page}"
    if p == "stock":
        sym = normalize_symbol(symbol) or ""
        if not sym or not SYM_RE.match(sym):
            return None, "跳转个股详情页必须提供合法的美股代码（如 NVDA）"
        return f"#stock/{sym}", None
    if p == "returns":
        qs = []
        if tab in {"pnl", "attr", "best_time", "fills", "positions", "nav", "daily"}:
            qs.append(f"tab={tab}")
        sym_f = normalize_symbol(symbol) or ""
        if sym_f and SYM_RE.match(sym_f):
            qs.append(f"symbol={sym_f}")
        if report_id is not None and int(report_id) > 0:
            qs.append(f"id={int(report_id)}")
        return "#returns" + (f"?{'&'.join(qs)}" if qs else ""), None
    return f"#{p}", None


def resolve_and_validate_ui_navigation(
    engine: Any,
    raw_page: str,
    *,
    raw_sym: str = "",
    tab: str = "",
    report_id: int | None = None,
) -> tuple[str | None, str | None]:
    """统一服务端路由与标的合法性校验链（ui_navigate 与 ui_control 跨页 navigate_first 共用）。"""
    page_l = str(raw_page or "").strip().lower().lstrip("#")
    sym_s = str(raw_sym or "").strip()
    if page_l == "stock" and sym_s:
        cpath = getattr(getattr(engine, "cfg", None), "company_names_path", None)
        alias_sym = resolve_company_alias(sym_s, cached_company_names(cpath) or {})
        if alias_sym:
            sym_s = alias_sym
    target, err = validate_ui_route(page_l, symbol=sym_s, tab=tab, report_id=report_id)
    if err or not target:
        return None, err or "目标路由无效"
    if page_l == "stock":
        from ibkr_engine.ai_tier0 import is_locally_known_symbol

        norm_sym = normalize_symbol(sym_s) or ""
        if not is_locally_known_symbol(engine, norm_sym):
            broker = getattr(engine, "broker", None)
            if broker is not None and callable(getattr(broker, "detail_state", None)):
                try:
                    st = broker.detail_state(norm_sym) or {}
                    if "No security definition" in str(st.get("contract_error") or ""):
                        return None, f"不存在美股代码 {norm_sym}（IBKR 无此证券定义），未打开该页面"
                except Exception:
                    pass
            if (
                broker is not None
                and broker.is_connected()
                and callable(getattr(broker, "search_contracts", None))
                and callable(getattr(engine, "watchlist_search", None))
            ):
                sr = engine.watchlist_search(norm_sym) or {}
                if sr.get("ok") and isinstance(sr.get("rows"), list):
                    rows = sr["rows"]
                    exact = any((normalize_symbol(r.get("symbol")) or "") == norm_sym for r in rows if isinstance(r, dict))
                    if not exact:
                        cands = [
                            str(r.get("symbol") or "").strip().upper()
                            for r in rows[:5]
                            if isinstance(r, dict) and str(r.get("symbol") or "").strip()
                        ]
                        hint = f"（相近候选：{', '.join(cands)}）" if cands else ""
                        return None, f"IBKR 未找到股票代码 {norm_sym}，已阻止打开无效页面{hint}"
    return target, None


class AIActionBroker:
    """管理本机 AI 对话轮次的短期授权令牌、前端联动事件队列与破坏性动作二次确认提案。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._runs: dict[str, dict[str, Any]] = {}
        self._proposals: dict[str, dict[str, Any]] = {}
        self._live_tickets: dict[str, dict[str, Any]] = {}
        self._live_sessions: dict[str, str] = {}

    def _gc_locked(self, now: float) -> None:
        dead_runs = [
            rid
            for rid, r in self._runs.items()
            if (r.get("revoked") or not r.get("persistent")) and (now - r["created_at"] > 600)
        ]
        for rid in dead_runs:
            self._runs.pop(rid, None)
        dead_props = [pid for pid, p in self._proposals.items() if now > p["expires_at"]]
        for pid in dead_props:
            self._proposals.pop(pid, None)
        dead_tickets = [tk for tk, t in self._live_tickets.items() if now > t["expires_at"]]
        for tk in dead_tickets:
            self._live_tickets.pop(tk, None)

    def acquire_live_session(
        self,
        session_id: str,
        *,
        actor: str,
        max_per_actor: int = 2,
        max_global: int = 4,
    ) -> tuple[bool, str]:
        sid = str(session_id or "").strip()
        who = str(actor or "panel").strip() or "panel"
        if not sid:
            return False, "缺少 Live 会话编号"
        with self._lock:
            if sid in self._live_sessions:
                return True, ""
            if len(self._live_sessions) >= max_global:
                return False, f"实时语音全局并发连接已达上限（最多 {max_global} 路）"
            actor_cnt = sum(1 for v in self._live_sessions.values() if v == who)
            if actor_cnt >= max_per_actor:
                return False, f"当前用户实时语音连接已达上限（最多 {max_per_actor} 路）"
            self._live_sessions[sid] = who
            return True, ""

    def release_live_session(self, session_id: str) -> None:
        sid = str(session_id or "").strip()
        if not sid:
            return
        with self._lock:
            self._live_sessions.pop(sid, None)

    def issue_live_ticket(self, *, actor: str, origin: str, host: str, ttl_sec: float = 60.0) -> str:
        now = time.monotonic()
        ticket = secrets.token_urlsafe(24)
        with self._lock:
            self._gc_locked(now)
            self._live_tickets[ticket] = {
                "actor": str(actor or ""),
                "origin": str(origin or "").strip().lower(),
                "host": str(host or "").strip().lower(),
                "expires_at": now + max(5.0, float(ttl_sec)),
            }
        return ticket

    def consume_live_ticket(self, ticket: str, *, actor: str, origin: str, host: str) -> bool:
        clean = str(ticket or "").strip()
        if not clean:
            return False
        now = time.monotonic()
        with self._lock:
            self._gc_locked(now)
            rec = self._live_tickets.pop(clean, None)
        if rec is None or now > rec["expires_at"]:
            return False
        if rec["actor"] != str(actor or ""):
            return False
        if rec["host"] and rec["host"] != str(host or "").strip().lower():
            return False
        if rec["origin"] != str(origin or "").strip().lower():
            return False
        return True

    def start_run(
        self,
        *,
        session_id: str = "",
        provider: str = "",
        persistent: bool = False,
        require_confirm_for_writes: bool | None = None,
    ) -> tuple[str, str]:
        now = time.monotonic()
        rid = secrets.token_hex(12)
        tok = secrets.token_urlsafe(24)
        prov_l = str(provider or "").strip().lower()
        req_confirm = (
            bool(require_confirm_for_writes)
            if require_confirm_for_writes is not None
            else (prov_l == "local" or prov_l.startswith("local:") or prov_l in {"local-llm", "local-fast", "voice_local"})
        )
        with self._lock:
            self._gc_locked(now)
            self._runs[rid] = {
                "token": tok,
                "created_at": now,
                "revoked": False,
                "persistent": bool(persistent),
                "require_confirm_for_writes": req_confirm,
                "events": queue.Queue(),
                "session_id": str(session_id or ""),
                "provider": str(provider or ""),
                "active_preview_id": "",
            }
        return rid, tok

    def set_run_active_preview(self, run_id: str, preview_id: str) -> None:
        pid = str(preview_id or "").strip()
        if pid and not re.fullmatch(r"(?:prv|apv)_[A-Za-z0-9_-]{4,64}", pid):
            pid = ""
        with self._lock:
            if (r := self._runs.get(run_id)) is not None:
                r["active_preview_id"] = pid

    def get_run_meta(self, run_id: str) -> dict[str, str]:
        with self._lock:
            r = self._runs.get(run_id)
            if r is None:
                return {"session_id": "", "provider": ""}
            return {
                "session_id": str(r.get("session_id") or ""),
                "provider": str(r.get("provider") or ""),
            }

    def finish_run(self, run_id: str) -> None:
        with self._lock:
            r = self._runs.get(run_id)
            if r is not None:
                r["revoked"] = True

    def verify_run(self, run_id: str, token: str) -> bool:
        if not run_id or not token:
            return False
        now = time.monotonic()
        with self._lock:
            r = self._runs.get(run_id)
            if r is None or r["revoked"] or (now - r["created_at"] > 300):
                return False
            return hmac.compare_digest(str(r["token"]), str(token))

    def push_event(self, run_id: str, payload: dict[str, Any]) -> None:
        with self._lock:
            r = self._runs.get(run_id)
            if r is not None and not r["revoked"]:
                r["events"].put(payload)

    def drain_events(self, run_id: str) -> list[dict[str, Any]]:
        with self._lock:
            r = self._runs.get(run_id)
            if r is None:
                return []
            q = r["events"]
        out: list[dict[str, Any]] = []
        while True:
            try:
                out.append(q.get_nowait())
            except queue.Empty:
                break
        return out

    def create_proposal(self, *, action: str, params: dict[str, Any], title: str, detail: str) -> dict[str, Any]:
        now = time.monotonic()
        pid = secrets.token_urlsafe(16)
        with self._lock:
            self._gc_locked(now)
            self._proposals[pid] = {
                "action": action,
                "params": dict(params),
                "title": title,
                "detail": detail,
                "expires_at": now + 600.0,
                "used": False,
            }
        return {"proposal_id": pid, "title": title, "detail": detail}

    def confirm_proposal(self, engine: Any, proposal_id: str, *, actor: str = "panel", ip: str = "127.0.0.1") -> dict[str, Any]:
        from ibkr_engine.ai_local_tools import execute_confirmed_proposal

        pid = str(proposal_id or "").strip()
        now = time.monotonic()
        with self._lock:
            prop = self._proposals.get(pid)
            if prop is None or prop["used"] or now > prop["expires_at"]:
                return {"ok": False, "error": "该确认卡片已过期或已执行，请重新发起指令"}
            prop["used"] = True
            act = prop["action"]
            params = prop["params"]

        return execute_confirmed_proposal(engine, act, params, actor=actor, ip=ip)

    def _run_requires_confirm(self, run_id: str) -> bool:
        with self._lock:
            r = self._runs.get(run_id)
            return bool(r and r.get("require_confirm_for_writes"))

    def _emit_confirm_card(self, run_id: str, *, action: str, params: dict[str, Any], title: str, detail: str, msg: str) -> dict[str, Any]:
        card = self.create_proposal(action=action, params=params, title=title, detail=detail)
        self.push_event(run_id, {"type": "confirm_card", **card})
        return {"ok": True, "requires_user_click": True, "proposal_id": card["proposal_id"], "confirm_card": card, "message": msg}

    def dispatch(self, engine: Any, run_id: str, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        a = args if isinstance(args, dict) else {}

        # ---------------- 扩展只读查询 ----------------
        if tool == "picks_and_watchlist":
            q = str(a.get("search") or "").strip()
            wl = engine.watchlist_public()
            picks = load_stock_picks(engine.cfg.stock_picks_path)
            manual = load_members(manual_path(engine.cfg.data_dir)) if features.on("picks") else []
            groups = []
            for g in (picks.get("groups") or []):
                groups.append(
                    {
                        "name": g.get("name"),
                        "count": len(g.get("items") or []),
                        "symbols": [it.get("symbol") for it in (g.get("items") or [])[:30]],
                    }
                )
            search_res = engine.watchlist_search(q) if q else None
            return {
                "ok": True,
                "watchlist_symbols": wl.get("symbols") or [],
                "watchlist_items": wl.get("items") or [],
                "picks_groups": groups,
                "custom_group_members": manual,
                "search_result": search_res,
            }

        if tool == "pnl_and_pairings":
            exec_id = str(a.get("exec_id") or "").strip()
            raw_execs = [dict(r) for r in engine.store.list_observed_executions()]
            manual_pairs = engine.store.list_manual_pairings()
            if exec_id:
                det = get_fill_pairing_detail(
                    raw_executions=raw_execs,
                    manual_pairings=manual_pairs,
                    exec_id=exec_id,
                )
                if det is None:
                    return {"ok": False, "error": f"未找到成交标识：{exec_id}"}
                return {"ok": True, "pairing": det}
            from datetime import date as _date

            navs = []
            for r in engine.store.list_daily_nav():
                try:
                    navs.append((_date.fromisoformat(str(r[0])[:10]), float(r[1])))
                except Exception:
                    continue
            flows = []
            for r in engine.store.list_daily_flows():
                try:
                    flows.append((_date.fromisoformat(str(r[0])[:10]), float(r[1])))
                except Exception:
                    continue
            snap = engine.snapshot()
            acct_rpnl = ((snap.get("pnl") or {}).get("realized")) if isinstance(snap, dict) else None
            cpath = getattr(getattr(engine, "cfg", None), "company_names_path", None)
            nmap = (
                {str(k).upper(): display_company_name(v) for k, v in (cached_company_names(cpath) or {}).items() if k}
                if cpath
                else {}
            )
            flex_meta = effective_flex_report_meta(engine)
            return build_pnl_report(
                raw_executions=raw_execs,
                nav_rows=navs,
                flow_rows=flows,
                report_map=engine.store.exec_report_map(),
                manual_pairings=manual_pairs,
                start_str=str(a.get("start_date") or "").strip() or None,
                end_str=str(a.get("end_date") or "").strip() or None,
                symbol_filter=str(a.get("symbol") or "").strip() or None,
                name_lookup=nmap,
                coverage_from=flex_meta["coverage_from"],
                coverage_to=flex_meta["coverage_to"],
                broker_daily_realized_usd=acct_rpnl,
            )

        if tool == "ops_and_daily_reports":
            op_id = a.get("op_report_id")
            day_et = str(a.get("daily_report_date") or "").strip()
            if op_id is not None and str(op_id).strip():
                rep = engine.store.get_op_report(int(op_id))
                if rep is None:
                    return {"ok": False, "error": "该命名操作报告不存在"}
                raw_execs = [dict(r) for r in engine.store.list_observed_executions()]
                cpath = getattr(getattr(engine, "cfg", None), "company_names_path", None)
                nmap = (
                    {str(k).upper(): display_company_name(v) for k, v in (cached_company_names(cpath) or {}).items() if k}
                    if cpath
                    else {}
                )
                return build_op_report_detail(
                    report=rep,
                    raw_executions=raw_execs,
                    report_map=engine.store.exec_report_map(),
                    manual_pairings=engine.store.list_manual_pairings(),
                    name_lookup=nmap,
                )
            if day_et:
                md = engine.store.get_daily_report(day_et)
                return {"ok": bool(md), "day_et": day_et, "markdown": md or "该日期暂无日报"}
            snap = engine.snapshot()
            return {
                "ok": True,
                "op_reports": engine.store.list_op_reports(),
                "daily_reports": engine.store.list_daily_reports()[:15],
                "status": snap.get("status"),
                "paused": engine.is_paused,
                "fill_notice_unread": snap.get("fill_notice_unread", 0),
                "fill_notices": (snap.get("fill_notices") or [])[:20],
            }

        # ---------------- 受控写操作与界面联动 ----------------
        if tool == "ui_navigate":
            target, err = resolve_and_validate_ui_navigation(
                engine,
                str(a.get("page") or ""),
                raw_sym=str(a.get("symbol") or ""),
                tab=str(a.get("tab") or ""),
                report_id=int(a["report_id"]) if a.get("report_id") not in (None, "") else None,
            )
            if err or not target:
                return {"ok": False, "error": err or "目标路由无效"}
            self.push_event(run_id, {"type": "ui_action", "navigate": target})
            return {"ok": True, "navigated_to": target}

        if tool == "ui_control":
            from ibkr_engine.ai_ui_catalog import validate_and_authorize_ui_control

            meta = self.get_run_meta(run_id)
            res, ev = validate_and_authorize_ui_control(
                engine,
                str(a.get("action_id") or ""),
                a.get("params") if isinstance(a.get("params"), dict) else ({} if a.get("params") is None else a.get("params")),
                channel=meta.get("provider") or "broker",
                context=a.get("_context") if isinstance(a.get("_context"), dict) else None,
            )
            if res.get("ok") and ev is not None:
                self.push_event(run_id, ev)
            return res

        if tool == "manage_watchlist":
            op = str(a.get("op") or "").strip().lower()
            force_confirm = self._run_requires_confirm(run_id)
            if op == "add":
                sym = str(a.get("symbol") or "").strip().upper()
                if not sym:
                    return {"ok": False, "error": "缺少股票代码 symbol"}
                if force_confirm:
                    return self._emit_confirm_card(run_id, action="watchlist_add", params={"symbol": sym}, title=f"确认将 {sym} 加入自选关注？", detail="本地模式写操作需人工点击确认后生效。", msg="已在聊天框弹出自选添加确认卡片，请点击「确认执行」。")
                if engine.watchlist.contains(sym):
                    res = {"ok": True, "already_in_watchlist": True, "watchlist": engine.watchlist_public()}
                else:
                    res = engine.watchlist_add(sym, auto_pick=True)
                if res.get("ok"):
                    self.push_event(run_id, {"type": "ui_action", "refresh": ["watchlist", "picks"]})
                return res
            if op == "remove":
                sym = str(a.get("symbol") or "").strip().upper()
                if not sym:
                    return {"ok": False, "error": "缺少股票代码 symbol"}
                if force_confirm:
                    return self._emit_confirm_card(run_id, action="watchlist_remove", params={"symbol": sym}, title=f"确认将 {sym} 移出自选关注？", detail="本地模式写操作需人工点击确认后生效。", msg="已在聊天框弹出自选移除确认卡片，请点击「确认执行」。")
                res = engine.watchlist_remove(sym)
                if res.get("ok"):
                    self.push_event(run_id, {"type": "ui_action", "refresh": ["watchlist", "picks"]})
                return res
            if op == "reorder":
                syms = [str(x).strip().upper() for x in (a.get("symbols") or []) if str(x).strip()]
                if force_confirm:
                    return self._emit_confirm_card(run_id, action="watchlist_reorder", params={"symbols": syms}, title="确认调整自选关注顺序？", detail=f"新顺序前 8 项：{'、'.join(syms[:8])}", msg="已在聊天框弹出自选排序确认卡片，请点击「确认执行」。")
                res = engine.watchlist_reorder(syms)
                if res.get("ok"):
                    self.push_event(run_id, {"type": "ui_action", "refresh": ["watchlist", "picks"]})
                return res
            if op == "add_to_group":
                sym = str(a.get("symbol") or "").strip().upper()
                grp = str(a.get("group") or "").strip()
                if force_confirm:
                    return self._emit_confirm_card(run_id, action="watchlist_add_to_group", params={"symbol": sym, "name": str(a.get("name") or ""), "group": grp}, title=f"确认将 {sym} 加入选股分组「{grp}」？", detail="本地模式写操作需人工点击确认后生效。", msg="已在聊天框弹出分组添加确认卡片，请点击「确认执行」。")
                res = add_member(
                    manual_path(engine.cfg.data_dir),
                    symbol=str(a.get("symbol") or ""),
                    name=str(a.get("name") or ""),
                    group=str(a.get("group") or ""),
                    names_path=engine.cfg.company_names_path,
                )
                if res.get("ok"):
                    self.push_event(run_id, {"type": "ui_action", "refresh": ["picks"]})
                return res
            if op == "clear_all":
                syms = list((engine.watchlist_public().get("symbols")) or [])
                if not syms:
                    return {"ok": True, "message": "当前关注列表已为空"}
                return self._emit_confirm_card(
                    run_id,
                    action="clear_watchlist",
                    params={"frozen_symbols": list(syms)},
                    title="确认清空全部自选股？",
                    detail=f"将仅移除当前冻结名单中的 {len(syms)} 只关注股票（{'、'.join(syms[:8])}）。",
                    msg="已在聊天框弹出确认卡片，请点击「确认执行」完成清空。",
                )
            return {"ok": False, "error": f"未知 manage_watchlist 操作：{op}"}

        if tool == "manage_bookkeeping":
            from ibkr_engine.ai_local_tools import prepare_bookkeeping_proposal

            return prepare_bookkeeping_proposal(self, engine, run_id, a)

        if tool == "manage_op_report":
            op = str(a.get("op") or "").strip().lower()
            force_confirm = self._run_requires_confirm(run_id)
            try:
                if op in {"create", "add_fills"}:
                    rid_raw = a.get("report_id")
                    rname = str(a.get("report_name") or "").strip()
                    eids = [str(x).strip() for x in (a.get("exec_ids") or []) if str(x).strip()]
                    if rid_raw not in (None, ""):
                        rid = int(rid_raw)
                        rep = engine.store.get_op_report(rid)
                        if rep is None:
                            return {"ok": False, "error": "指定的操作报告不存在"}
                    else:
                        if not rname:
                            return {"ok": False, "error": "新建操作报告必须提供 report_name"}
                        rid = None
                    if force_confirm:
                        return self._emit_confirm_card(run_id, action="op_report_create_or_add", params={"report_id": rid, "report_name": rname, "exec_ids": eids}, title=f"确认更新操作报告「{rname or rid}」？", detail=f"关联 {len(eids)} 笔成交（本地模式需人工确认）。", msg="已在聊天框弹出操作报告确认卡片，请点击「确认执行」。")
                    if rid is None:
                        rid = engine.store.create_or_get_op_report(rname)["id"]
                    if eids:
                        added_res = engine.store.add_fills_to_op_report(rid, eids)
                    else:
                        rep = engine.store.get_op_report(rid) or {"name": rname, "exec_ids": []}
                        added_res = {"report_id": rid, "report_name": rep["name"], "added_count": 0, "total_count": len(rep["exec_ids"])}
                    self.push_event(run_id, {"type": "ui_action", "refresh": ["reports"], "select_op_id": rid})
                    return {"ok": True, **added_res}
                if op == "rename":
                    rid = int(a["report_id"])
                    new_n = str(a.get("new_name") or "").strip()
                    if force_confirm:
                        return self._emit_confirm_card(run_id, action="op_report_rename", params={"report_id": rid, "new_name": new_n}, title=f"确认将操作报告 #{rid} 重命名为「{new_n}」？", detail="本地模式需人工确认后生效。", msg="已在聊天框弹出重命名确认卡片，请点击「确认执行」。")
                    res = engine.store.rename_op_report(rid, new_n)
                    self.push_event(run_id, {"type": "ui_action", "refresh": ["reports"], "select_op_id": rid})
                    return {"ok": True, **res}
                if op == "remove_fill":
                    rid = int(a["report_id"])
                    eid = str(a.get("exec_id") or "").strip()
                    if force_confirm:
                        return self._emit_confirm_card(run_id, action="op_report_remove_fill", params={"report_id": rid, "exec_id": eid}, title=f"确认从操作报告 #{rid} 移出成交 {eid}？", detail="移出不影响底层券商成交记录。", msg="已在聊天框弹出移出确认卡片，请点击「确认执行」。")
                    res = engine.store.remove_fill_from_op_report(rid, eid)
                    self.push_event(run_id, {"type": "ui_action", "refresh": ["reports"]})
                    return {"ok": True, **res}
                if op == "delete_report":
                    rid = int(a["report_id"])
                    rep = engine.store.get_op_report(rid)
                    if rep is None:
                        return {"ok": False, "error": "该操作报告不存在"}
                    return self._emit_confirm_card(
                        run_id,
                        action="delete_op_report",
                        params={"report_id": rid, "report_name": rep["name"]},
                        title=f"确认删除操作报告「{rep['name']}」？",
                        detail=f"该报告共包含 {len(rep.get('exec_ids') or [])} 笔关联成交（删除报告不会影响底层券商成交记录与其他报告）。",
                        msg="已在聊天框生成删除确认卡片，请点击「确认执行」完成删除。",
                    )
            except (KeyError, TypeError, ValueError) as exc:
                return {"ok": False, "error": str(exc)}
            return {"ok": False, "error": f"未知 manage_op_report 操作：{op}"}

        if tool == "manage_lot_pairing":
            op = str(a.get("op") or "").strip().lower()
            force_confirm = self._run_requires_confirm(run_id)
            cid = str(a.get("close_exec_id") or "").strip()
            if not cid:
                return {"ok": False, "error": "缺少平仓成交标识 close_exec_id"}
            raw_execs = [dict(r) for r in engine.store.list_observed_executions()]
            if op == "reset":
                if force_confirm:
                    return self._emit_confirm_card(run_id, action="lot_pairing_reset", params={"close_exec_id": cid}, title=f"确认恢复平仓成交 {cid} 的自动 FIFO 配对？", detail="绝不改变券商已实现盈亏。", msg="已在聊天框弹出配对恢复确认卡片，请点击「确认执行」。")
                removed = engine.store.reset_manual_pairings_for_close(cid)
                updated = get_fill_pairing_detail(raw_executions=raw_execs, manual_pairings=engine.store.list_manual_pairings(), exec_id=cid)
                self.push_event(run_id, {"type": "ui_action", "refresh": ["reports"]})
                return {"ok": True, "removed_manual_rows": removed, "pairing": updated}
            allocs = list(a.get("allocations") or [])
            if op == "preview":
                return preview_fill_manual_pairing(raw_executions=raw_execs, manual_pairings=engine.store.list_manual_pairings(), close_exec_id=cid, allocations=allocs)
            if op == "save":
                if force_confirm:
                    pv = preview_fill_manual_pairing(raw_executions=raw_execs, manual_pairings=engine.store.list_manual_pairings(), close_exec_id=cid, allocations=allocs)
                    if not pv.get("ok"):
                        return pv
                    return self._emit_confirm_card(run_id, action="lot_pairing_save", params={"close_exec_id": cid, "allocations": pv["allocations"]}, title=f"确认保存 {cid} 手动买卖配对？", detail=f"分配 {len(pv['allocations'])} 笔开仓（绝不改变券商已实现盈亏）。", msg="已在聊天框弹出手动配对确认卡片，请点击「确认执行」。")
                saved = engine.store.save_validated_manual_pairings(close_exec_id=cid, allocations=allocs)
                if not saved.get("ok"):
                    return saved
                self.push_event(run_id, {"type": "ui_action", "refresh": ["reports"]})
                return {"ok": True, "saved": True, "preview": saved["preview"]}
            return {"ok": False, "error": f"未知 manage_lot_pairing 操作：{op}"}

        if tool == "option_range_strategy":
            res = engine.analyze_intraday_option_range(a)
            if not res.get("ok"):
                return res
            self.push_event(run_id, {"type": "ui_action", "range_strategy": res})
            compact_scenarios: dict[str, Any] = {}
            for key, bucket in (res.get("scenarios") or {}).items():
                best_roi = bucket.get("best_roi")
                best_exp = bucket.get("best_expected")
                compact_scenarios[key] = {
                    "ok": bool(bucket.get("ok")),
                    "ranking_unstable": bool(bucket.get("ranking_unstable")),
                    "message": bucket.get("message") or "",
                    "rejected": bucket.get("rejected") or {},
                    "best_roi": best_roi,
                    "best_expected": (
                        "same_as_best_roi"
                        if best_roi and best_exp and best_exp.get("candidate_id") == best_roi.get("candidate_id")
                        else best_exp
                    ),
                    "candidates": [
                        {
                            "candidate_id": c.get("candidate_id"),
                            "expiry": c.get("expiry"),
                            "dte": c.get("dte"),
                            "strike": c.get("strike"),
                            "right": c.get("right"),
                            "delta": c.get("delta"),
                            "buy_price": c.get("buy_price"),
                            "sell_price": c.get("sell_price"),
                            "sell_price_executable": c.get("sell_price_executable"),
                            "scenario_exec_roi_pct": c.get("scenario_exec_roi_pct"),
                            "expected_roi_pct": c.get("expected_roi_pct"),
                            "suggested_underlying_stop": c.get("suggested_underlying_stop"),
                        }
                        for c in (bucket.get("candidates") or [])[:5]
                    ],
                }
            return {
                "ok": True,
                "plan_id": res.get("plan_id"),
                "symbol": res.get("symbol"),
                "spot": res.get("spot"),
                "low_price": res.get("low_price"),
                "high_price": res.get("high_price"),
                "quote_status": res.get("quote_status"),
                "implied_1sigma_usd": res.get("implied_1sigma_usd"),
                "range_sigma_multiple": res.get("range_sigma_multiple"),
                "atm_iv_pct": res.get("atm_iv_pct"),
                "scanned_expiries": res.get("scanned_expiries"),
                "skipped_expiries": res.get("skipped_expiries"),
                "notes": res.get("notes") or [],
                "scenarios": compact_scenarios,
            }

        if tool == "prepare_order_preview":
            ctx_pid = str((self._runs.get(run_id) or {}).get("active_preview_id") or "")
            out, action_ev = build_ai_order_preview(engine, a, run_id=run_id, replace_ai_run=bool(a.get("_live_replace_run")), replace_preview_id=ctx_pid)
            if action_ev is not None:
                self.push_event(run_id, action_ev)
            return out

        if tool == "manage_draft":
            op = str(a.get("op") or "").strip().lower()
            force_confirm = self._run_requires_confirm(run_id)
            if op == "create":
                req = {
                    "symbol": a.get("symbol"),
                    "sec_type": "STK",
                    "side": a.get("side"),
                    "intent": "open",
                    "qty": a.get("qty"),
                    "order_type": "LMT",
                    "limit_price": a.get("limit_price"),
                    "take_profit_price": a.get("take_profit") if a.get("take_profit") not in (None, "", 0, "0") else None,
                    "stop_loss_price": a.get("stop_loss") if a.get("stop_loss") not in (None, "", 0, "0") else None,
                    "note": a.get("note") or "",
                }
                out, action_ev = build_ai_order_preview(engine, req, run_id=run_id)
                if action_ev is not None:
                    self.push_event(run_id, action_ev)
                if out.get("ok"):
                    out["message"] = "已收口为服务端下单预览（不落库草稿），请您核对要素后在弹窗中点击「确认提交」。"
                return out
            if op == "dismiss_preview":
                from ibkr_engine.order_preview import handle_ai_manage_draft_preview

                out, action_ev = handle_ai_manage_draft_preview(engine, op, a, run_id=run_id)
                if action_ev is not None:
                    self.push_event(run_id, action_ev)
                return out
            if op == "revise":
                did = str(a.get("draft_id") or "").strip()
                draft = engine.store.get_draft(did) if did else None
                if draft is None or draft.state.value not in {"PENDING_CONFIRM", "PENDING", "DRAFT"}:
                    from ibkr_engine.order_preview import handle_ai_manage_draft_preview

                    out, action_ev = handle_ai_manage_draft_preview(engine, op, a, run_id=run_id)
                    if action_ev is not None:
                        self.push_event(run_id, action_ev)
                    return out
                updates: dict[str, str] = {}
                if a.get("qty") not in (None, ""):
                    updates["parent.qty"] = str(a["qty"])
                if a.get("limit_price") not in (None, ""):
                    updates["parent.limit_price"] = str(a["limit_price"])
                if a.get("take_profit") not in (None, ""):
                    updates["take_profit.limit_price"] = str(a["take_profit"])
                if a.get("stop_loss") not in (None, ""):
                    updates["stop.stop_price"] = str(a["stop_loss"])
                if force_confirm:
                    return self._emit_confirm_card(run_id, action="draft_revise", params={"draft_id": did, "updates": updates}, title=f"确认修改草稿 {did} 参数？", detail=f"变更项：{updates}", msg="已在聊天框弹出草稿修改确认卡片，请点击「确认执行」。")
                msg = engine.revise_draft_fields(did, updates, "ai-assistant", "127.0.0.1")
                self.push_event(run_id, {"type": "ui_action", "refresh": ["orders"]})
                return {"ok": True, "draft_id": did, "message": msg}
            if op == "veto":
                did = str(a.get("draft_id") or "").strip()
                draft = engine.store.get_draft(did) if did else None
                if draft is None:
                    from ibkr_engine.order_preview import handle_ai_manage_draft_preview

                    out, action_ev = handle_ai_manage_draft_preview(engine, op, a, run_id=run_id)
                    if action_ev is not None:
                        self.push_event(run_id, action_ev)
                    return out
                if draft.state.value not in {"PENDING_CONFIRM", "PENDING"}:
                    return {"ok": False, "error": f"仅允许作废待确认草稿（当前状态：{draft.state.value}），真实委托请由人工处理"}
                if force_confirm:
                    return self._emit_confirm_card(run_id, action="draft_veto", params={"draft_id": did}, title=f"确认作废待确认草稿 {did}？", detail=f"标的：{draft.symbol} {draft.side} {draft.qty}", msg="已在聊天框弹出作废确认卡片，请点击「确认执行」。")
                engine.veto(did, "ai-assistant", "127.0.0.1")
                self.push_event(run_id, {"type": "ui_action", "refresh": ["orders"]})
                return {"ok": True, "draft_id": did, "state": draft.state.value, "message": "已作废该待确认草稿"}
            return {"ok": False, "error": f"未知 manage_draft 操作：{op}"}

        if tool == "manage_notices_and_sync":
            op = str(a.get("op") or "").strip().lower()
            nid = str(a.get("notice_id") or "").strip() or None
            force_confirm = self._run_requires_confirm(run_id)
            if op == "mark_read":
                if force_confirm:
                    if nid:
                        frozen_keys = [nid]
                    else:
                        frozen_keys = [str(r["notice_key"]) for r in engine.store.list_fill_notices() if not r["read_at"] and r["notice_key"]]
                    if not frozen_keys:
                        return {"ok": True, "message": "当前无未读成交提醒"}
                    return self._emit_confirm_card(
                        run_id,
                        action="notices_mark_read",
                        params={"frozen_notice_keys": frozen_keys},
                        title=f"确认标记冻结的 {len(frozen_keys)} 条成交提醒为已读？",
                        detail=f"仅标记制卡时的 {len(frozen_keys)} 条提醒，后续新到成交不受影响。",
                        msg="已在聊天框弹出确认卡片，请点击「确认执行」。",
                    )
                engine.store.mark_fill_notices_read(nid)
                self.push_event(run_id, {"type": "ui_action", "refresh": ["notices"]})
                return {"ok": True, "message": "已标记成交提醒为已读"}
            if op == "clear_notices":
                if force_confirm:
                    if nid:
                        frozen_keys = [nid]
                    else:
                        frozen_keys = [str(r["notice_key"]) for r in engine.store.list_fill_notices() if r["notice_key"]]
                    if not frozen_keys:
                        return {"ok": True, "message": "当前无待清空的成交提醒"}
                    return self._emit_confirm_card(
                        run_id,
                        action="notices_clear",
                        params={"frozen_notice_keys": frozen_keys},
                        title=f"确认归档清空冻结的 {len(frozen_keys)} 条提醒气泡？",
                        detail="仅归档制卡时的提醒（后续新到成交保留），底层成交记录完好保留。",
                        msg="已在聊天框弹出确认卡片，请点击「确认执行」。",
                    )
                engine.store.clear_fill_notices(nid)
                self.push_event(run_id, {"type": "ui_action", "refresh": ["notices"]})
                return {"ok": True, "message": "已归档清空提醒列表（底层成交记录完好保留）"}
            if op == "sync_data":
                if force_confirm:
                    is_paper = bool(getattr(getattr(engine, "cfg", None), "is_paper", True))
                    if is_paper:
                        return self._emit_confirm_card(
                            run_id,
                            action="notices_sync_data",
                            params={},
                            title="确认触发当前模拟盘会话成交对账？",
                            detail="仅只读回放当前模拟盘网关会话成交，不报单（模拟盘模式已硬禁用 Flex 历史同步）。",
                            msg="已在聊天框弹出对账确认卡片，请点击「确认执行」。",
                        )
                    return self._emit_confirm_card(run_id, action="notices_sync_data", params={}, title="确认触发成交对账与 Flex 历史同步？", detail="只读拉取券商会话成交与历史净值，不报单。", msg="已在聊天框弹出同步确认卡片，请点击「确认执行」。")
                from ibkr_engine.ai_local_tools import run_notices_sync_data

                sync_res = run_notices_sync_data(engine)
                if sync_res.get("ok"):
                    self.push_event(run_id, {"type": "ui_action", "refresh": ["reports", "positions", "orders"]})
                return sync_res
            if op == "scan_picks":
                if force_confirm:
                    return self._emit_confirm_card(run_id, action="notices_scan_picks", params={}, title="确认刷新选股池本地指标缓存？", detail="清理并重算选股缓存，不发起额外交易。", msg="已在聊天框弹出刷新确认卡片，请点击「确认执行」。")
                from ibkr_engine import stock_picks
                from ibkr_engine.list_metrics import clear_metrics_mem_cache

                stock_picks._PICKS_CACHE.clear()
                clear_metrics_mem_cache()
                self.push_event(run_id, {"type": "ui_action", "refresh": ["picks"]})
                return {"ok": True, "message": "已刷新选股池指标缓存"}
            return {"ok": False, "error": f"未知 manage_notices_and_sync 操作：{op}"}

        if tool == "engine_control":
            op = str(a.get("op") or "").strip().lower()
            force_confirm = self._run_requires_confirm(run_id)
            if op == "pause":
                if force_confirm:
                    return self._emit_confirm_card(run_id, action="engine_pause", params={}, title="确认暂停策略引擎自动生成草稿？", detail="暂停后将停止自动生成新草稿，已有挂单不受影响。", msg="已在聊天框弹出引擎暂停确认卡片，请点击「确认执行」。")
                engine.pause("ai-assistant", "127.0.0.1")
                self.push_event(run_id, {"type": "ui_action", "refresh": ["status"]})
                return {"ok": True, "paused": True, "message": "已暂停自动策略草稿生成"}
            if op == "resume":
                if force_confirm:
                    return self._emit_confirm_card(run_id, action="engine_resume", params={}, title="确认恢复策略引擎自动生成草稿？", detail="恢复后允许策略按规则生成待确认草稿。", msg="已在聊天框弹出引擎恢复确认卡片，请点击「确认执行」。")
                engine.resume("ai-assistant", "127.0.0.1")
                self.push_event(run_id, {"type": "ui_action", "refresh": ["status"]})
                return {"ok": True, "paused": False, "message": "已恢复自动策略草稿生成"}
            return {"ok": False, "error": f"未知 engine_control 操作：{op}"}

        if tool == "prepare_order_action_preview":
            raw_act: dict[str, Any] = {
                "op": str(a.get("op") or "").strip().lower(),
                "note": str(a.get("note") or "").strip()[:160],
            }
            for k in ("ib_order_id", "draft_id", "perm_id", "symbol", "leg", "new_limit_price", "stop_price"):
                if a.get(k) not in (None, ""):
                    raw_act[k] = a.get(k)
            if a.get("_live_replace_run"):
                raw_act["_replace_ai_run"] = True
            preview = engine.order_action_preview(raw_act, ai_initiated=True, ai_run_id=run_id)
            if not preview.get("ok"):
                err_out: dict[str, Any] = {
                    "ok": False,
                    "code": str(preview.get("code") or "rejected"),
                    "error": str(preview.get("message") or "无法生成改撤预览"),
                }
                if preview.get("manual_order"):
                    err_out["manual_order"] = True
                if preview.get("ambiguous"):
                    err_out["ambiguous"] = True
                if preview.get("candidates"):
                    err_out["candidates"] = preview["candidates"]
                return err_out

            self.push_event(
                run_id,
                {
                    "type": "ui_action",
                    "open_order_action_preview": {
                        "preview_id": preview["preview_id"],
                        "ai_initiated": True,
                        "replace_open": bool(preview.get("superseded_preview_id")),
                        "supersedes_preview_id": str(preview.get("superseded_preview_id") or ""),
                        "op": preview["op"],
                        "symbol": str((preview.get("sheet") or {}).get("symbol") or ""),
                        "ib_order_id": preview["ib_order_id"],
                        "draft_id": preview["draft_id"],
                    },
                },
            )
            llm_sheet = dict(preview.get("sheet") or {})
            llm_sheet.pop("preview_id", None)
            llm_sheet["preview_ref"] = preview["preview_ref"]
            return {
                "ok": True,
                "placed_to_broker": False,
                "requires_user_confirmation": True,
                "op": preview["op"],
                "ib_order_id": preview["ib_order_id"],
                "affected_order_ids": list(preview.get("affected_order_ids") or []),
                "draft_id": preview["draft_id"],
                "preview_ref": preview["preview_ref"],
                "expires_in_sec": preview.get("expires_in_sec"),
                "sheet": llm_sheet,
                "message": "已在面板弹出由服务端状态摘要锁定的只读改撤核对窗，请您核对差异与风控提示后手工点击确认。",
            }

        return {"ok": False, "error": f"未注册的受控动作：{tool}"}


def build_ai_order_preview(
    engine: Any,
    a: dict[str, Any],
    *,
    run_id: str = "",
    require_realtime_bbo: bool = False,
    replace_ai_run: bool = False,
    replace_preview_id: str = "",
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """公共 AI/语音下单预览构建器：统一委托 engine.order_ticket_preview 单源预检管道，绝不触发实际报单。"""
    if a.get("plan_id") and a.get("candidate_id"):
        if a.get("qty") in (None, "", 0):
            return {"ok": False, "error": "使用区间推荐方案发起预览时必须明确指定张数 qty（例如 1 张）"}, None
        preview = engine.preview_range_order(a, ai_initiated=True, ai_run_id=run_id)
        if not preview.get("ok"):
            return {
                "ok": False,
                "duplicate_order": bool(preview.get("duplicate_order")),
                "error": str(preview.get("message") or "无法生成区间期权预览"),
            }, None
        canon = preview.get("canonical_payload") or {}
        pid = str(preview["preview_id"])
        pref = f"{pid[:8]}...{pid[-4:]}" if len(pid) > 14 else pid
        sup_r = str(preview.get("superseded_preview_id") or "")
        action_ev = {"type": "ui_action", "open_order_preview": {"preview_id": pid, "ai_initiated": True, "replace_open": bool(sup_r), "supersedes_preview_id": sup_r, "symbol": canon.get("symbol") or a.get("symbol") or "", "sec_type": canon.get("sec_type") or "OPT"}}
        return {
            "ok": True,
            "placed_to_broker": False,
            "requires_user_confirmation": True,
            "preview_id": pid,
            "preview_ref": pref,
            "expires_in_sec": preview.get("expires_in_sec"),
            "sheet": preview["sheet"],
            "message": "已在面板弹出由服务端摘要锁定的区间期权下单预览窗，请核对买卖价、触发条件与张数后点击「确认提交」。",
        }, action_ev

    _ALLOWED_AI_ORDER_FIELDS = (
        "symbol", "sec_type", "side", "intent", "qty", "order_type",
        "limit_price", "price_mode", "tif", "good_till_date", "outside_rth", "include_early", "trading_session",
        "expiry", "strike", "right", "con_id",
        "take_profit", "take_profit_price", "take_profit_underlying_price",
        "stop_loss", "stop_loss_price", "stop_loss_limit", "stop_loss_underlying_price",
        "stop_price", "trailing_percent", "trail_amount", "lmt_price_offset", "trail_stop_price",
        "conditions", "underlying_trigger", "planned_take_profit_price", "note", "utterance",
    )
    clean_req = {k: a[k] for k in _ALLOWED_AI_ORDER_FIELDS if k in (a or {})}
    from ibkr_engine.order_preview import apply_ai_stk_session_defaults

    apply_ai_stk_session_defaults(engine, clean_req)
    preview = engine.order_ticket_preview(
        clean_req,
        ai_initiated=True,
        ai_run_id=run_id,
        require_realtime_bbo=require_realtime_bbo,
        replace_ai_run=replace_ai_run,
        replace_preview_id=replace_preview_id,
    )
    if not preview.get("ok"):
        err_out: dict[str, Any] = {"ok": False, "error": str(preview.get("message") or "无法生成下单预览")}
        if preview.get("ambiguous"):
            err_out["ambiguous"] = True
            err_out["choices"] = list(preview.get("choices") or [])
        return err_out, None

    pid = str(preview["preview_id"])
    pref = f"{pid[:8]}...{pid[-4:]}" if len(pid) > 14 else pid
    sheet = dict(preview.get("sheet") or {})
    canon = dict(preview.get("canonical_payload") or {})
    sym = str(canon.get("symbol") or sheet.get("symbol") or a.get("symbol") or "").upper()
    sec_type = str(canon.get("sec_type") or a.get("sec_type") or "STK").upper()
    attached_parts = []
    for leg in sheet.get("legs") or []:
        role = str(leg.get("role") or "")
        c_zh = str(leg.get("conditions_zh") or "").strip()
        c_tail = f"({c_zh})" if c_zh else ""
        if role == "take_profit":
            attached_parts.append(f"止盈限价 {float(leg.get('limit_price') or 0):g}{c_tail}")
        elif role in {"stop", "stop_loss"}:
            if str(leg.get("order_type") or "").upper() == "LMT":
                attached_parts.append(f"条件止损限价 {float(leg.get('limit_price') or 0):g}{c_tail}")
            else:
                attached_parts.append(
                    f"止损触发 {float(leg.get('stop_price') or 0):g}/限价 {float(leg.get('limit_price') or 0):g}"
                )
    sup_pid = str(preview.get("superseded_preview_id") or "")
    action_ev = {"type": "ui_action", "open_order_preview": {"preview_id": pid, "ai_initiated": True, "replace_open": bool(sup_pid), "supersedes_preview_id": sup_pid, "symbol": sym, "sec_type": sec_type}}
    return {
        "ok": True,
        "placed_to_broker": False,
        "requires_user_confirmation": True,
        "preview_id": pid,
        "preview_ref": pref,
        "expires_in_sec": preview.get("expires_in_sec"),
        "attached_legs_zh": "；".join(attached_parts),
        "warnings": list(sheet.get("warnings") or []),
        "sheet": preview["sheet"],
        "message": "已在面板弹出由服务端摘要锁定的下单预览窗，请您核对要素后手工点击「确认提交」。",
    }, action_ev
