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

from ibkr_engine.company_names import cached_company_names, display_company_name, resolve_company_alias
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
        "positions",
        "picks",
        "screener",
        "orders",
        "trades",
        "bookkeeping",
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
    if p not in ALLOWED_PAGES:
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
    ) -> tuple[str, str]:
        now = time.monotonic()
        rid = secrets.token_hex(12)
        tok = secrets.token_urlsafe(24)
        with self._lock:
            self._gc_locked(now)
            self._runs[rid] = {
                "token": tok,
                "created_at": now,
                "revoked": False,
                "persistent": bool(persistent),
                "events": queue.Queue(),
                "session_id": str(session_id or ""),
                "provider": str(provider or ""),
            }
        return rid, tok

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

    def confirm_proposal(self, engine: Any, proposal_id: str) -> dict[str, Any]:
        pid = str(proposal_id or "").strip()
        now = time.monotonic()
        with self._lock:
            prop = self._proposals.get(pid)
            if prop is None or prop["used"] or now > prop["expires_at"]:
                return {"ok": False, "error": "该确认卡片已过期或已执行，请重新发起指令"}
            prop["used"] = True
            act = prop["action"]
            params = prop["params"]

        if act == "delete_op_report":
            rid = int(params["report_id"])
            ok = engine.store.delete_op_report(rid)
            return {
                "ok": ok,
                "message": f"已删除操作报告「{params.get('report_name', rid)}」" if ok else "操作报告已不存在",
                "ui_action": {"refresh": ["reports"]},
            }
        if act == "clear_watchlist":
            syms = list((engine.watchlist_public().get("symbols")) or [])
            for s in syms:
                engine.watchlist_remove(s)
            return {
                "ok": True,
                "message": f"已清空全部 {len(syms)} 只自选关注",
                "ui_action": {"refresh": ["watchlist", "picks"]},
            }
        return {"ok": False, "error": "未知确认动作"}

    def dispatch(self, engine: Any, run_id: str, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        a = args if isinstance(args, dict) else {}

        # ---------------- 扩展只读查询 ----------------
        if tool == "picks_and_watchlist":
            q = str(a.get("search") or "").strip()
            wl = engine.watchlist_public()
            picks = load_stock_picks(engine.cfg.stock_picks_path)
            manual = load_members(manual_path(engine.cfg.data_dir))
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
                coverage_from=engine.store.get_meta("flex.coverage_from") or "",
                coverage_to=engine.store.get_meta("flex.coverage_to") or "",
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
            raw_page = str(a.get("page") or "").strip().lower().lstrip("#")
            raw_sym = str(a.get("symbol") or "").strip()
            if raw_page == "stock" and raw_sym:
                cpath = getattr(getattr(engine, "cfg", None), "company_names_path", None)
                alias_sym = resolve_company_alias(raw_sym, cached_company_names(cpath) or {})
                if alias_sym:
                    raw_sym = alias_sym
            target, err = validate_ui_route(
                raw_page,
                symbol=raw_sym,
                tab=str(a.get("tab") or ""),
                report_id=int(a["report_id"]) if a.get("report_id") not in (None, "") else None,
            )
            if err or not target:
                return {"ok": False, "error": err or "目标路由无效"}
            if raw_page == "stock":
                from ibkr_engine.ai_tier0 import is_locally_known_symbol

                norm_sym = normalize_symbol(raw_sym) or ""
                if not is_locally_known_symbol(engine, norm_sym):
                    broker = getattr(engine, "broker", None)
                    if broker is not None and callable(getattr(broker, "detail_state", None)):
                        try:
                            st = broker.detail_state(norm_sym) or {}
                            if "No security definition" in str(st.get("contract_error") or ""):
                                return {"ok": False, "error": f"不存在美股代码 {norm_sym}（IBKR 无此证券定义），未打开该页面"}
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
                                return {"ok": False, "error": f"IBKR 未找到股票代码 {norm_sym}，已阻止打开无效页面{hint}"}
            self.push_event(run_id, {"type": "ui_action", "navigate": target})
            return {"ok": True, "navigated_to": target}

        if tool == "manage_watchlist":
            op = str(a.get("op") or "").strip().lower()
            if op == "add":
                sym = str(a.get("symbol") or "").strip().upper()
                if engine.watchlist.contains(sym):
                    res = {"ok": True, "already_in_watchlist": True, "watchlist": engine.watchlist_public()}
                else:
                    res = engine.watchlist_add(sym, auto_pick=True)
                if res.get("ok"):
                    self.push_event(run_id, {"type": "ui_action", "refresh": ["watchlist", "picks"]})
                return res
            if op == "remove":
                sym = str(a.get("symbol") or "").strip().upper()
                res = engine.watchlist_remove(sym)
                if res.get("ok"):
                    self.push_event(run_id, {"type": "ui_action", "refresh": ["watchlist", "picks"]})
                return res
            if op == "reorder":
                syms = [str(x).strip().upper() for x in (a.get("symbols") or []) if str(x).strip()]
                res = engine.watchlist_reorder(syms)
                if res.get("ok"):
                    self.push_event(run_id, {"type": "ui_action", "refresh": ["watchlist", "picks"]})
                return res
            if op == "add_to_group":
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
                card = self.create_proposal(
                    action="clear_watchlist",
                    params={},
                    title="确认清空全部自选股？",
                    detail=f"将移除当前全部 {len(syms)} 只关注股票（{'、'.join(syms[:8])}）。",
                )
                self.push_event(run_id, {"type": "confirm_card", **card})
                return {"ok": True, "requires_user_click": True, "message": "已在聊天框弹出确认卡片，请点击「确认执行」完成清空。"}
            return {"ok": False, "error": f"未知 manage_watchlist 操作：{op}"}

        if tool == "manage_op_report":
            op = str(a.get("op") or "").strip().lower()
            try:
                if op in {"create", "add_fills"}:
                    rid_raw = a.get("report_id")
                    rname = str(a.get("report_name") or "").strip()
                    if rid_raw not in (None, ""):
                        rid = int(rid_raw)
                        rep = engine.store.get_op_report(rid)
                        if rep is None:
                            return {"ok": False, "error": "指定的操作报告不存在"}
                    else:
                        created = engine.store.create_or_get_op_report(rname)
                        rid = created["id"]
                    eids = [str(x).strip() for x in (a.get("exec_ids") or []) if str(x).strip()]
                    if eids:
                        added_res = engine.store.add_fills_to_op_report(rid, eids)
                    else:
                        rep = engine.store.get_op_report(rid) or {"name": rname, "exec_ids": []}
                        added_res = {
                            "report_id": rid,
                            "report_name": rep["name"],
                            "added_count": 0,
                            "total_count": len(rep["exec_ids"]),
                        }
                    self.push_event(run_id, {"type": "ui_action", "refresh": ["reports"], "select_op_id": rid})
                    return {"ok": True, **added_res}
                if op == "rename":
                    rid = int(a["report_id"])
                    res = engine.store.rename_op_report(rid, str(a.get("new_name") or ""))
                    self.push_event(run_id, {"type": "ui_action", "refresh": ["reports"], "select_op_id": rid})
                    return {"ok": True, **res}
                if op == "remove_fill":
                    rid = int(a["report_id"])
                    eid = str(a.get("exec_id") or "").strip()
                    res = engine.store.remove_fill_from_op_report(rid, eid)
                    self.push_event(run_id, {"type": "ui_action", "refresh": ["reports"]})
                    return {"ok": True, **res}
                if op == "delete_report":
                    rid = int(a["report_id"])
                    rep = engine.store.get_op_report(rid)
                    if rep is None:
                        return {"ok": False, "error": "该操作报告不存在"}
                    card = self.create_proposal(
                        action="delete_op_report",
                        params={"report_id": rid, "report_name": rep["name"]},
                        title=f"确认删除操作报告「{rep['name']}」？",
                        detail=f"该报告共包含 {len(rep.get('exec_ids') or [])} 笔关联成交（删除报告不会影响底层券商成交记录与其他报告）。",
                    )
                    self.push_event(run_id, {"type": "confirm_card", **card})
                    return {"ok": True, "requires_user_click": True, "message": "已在聊天框生成删除确认卡片，请点击「确认执行」完成删除。"}
            except (KeyError, TypeError, ValueError) as exc:
                return {"ok": False, "error": str(exc)}
            return {"ok": False, "error": f"未知 manage_op_report 操作：{op}"}

        if tool == "manage_lot_pairing":
            op = str(a.get("op") or "").strip().lower()
            cid = str(a.get("close_exec_id") or "").strip()
            if not cid:
                return {"ok": False, "error": "缺少平仓成交标识 close_exec_id"}
            raw_execs = [dict(r) for r in engine.store.list_observed_executions()]
            if op == "reset":
                removed = engine.store.reset_manual_pairings_for_close(cid)
                updated = get_fill_pairing_detail(
                    raw_executions=raw_execs,
                    manual_pairings=engine.store.list_manual_pairings(),
                    exec_id=cid,
                )
                self.push_event(run_id, {"type": "ui_action", "refresh": ["reports"]})
                return {"ok": True, "removed_manual_rows": removed, "pairing": updated}
            allocs = list(a.get("allocations") or [])
            pv = preview_fill_manual_pairing(
                raw_executions=raw_execs,
                manual_pairings=engine.store.list_manual_pairings(),
                close_exec_id=cid,
                allocations=allocs,
            )
            if op == "preview" or not pv.get("ok"):
                return pv
            if op == "save":
                engine.store.replace_manual_pairings_for_close(
                    account_key=pv["account_key"],
                    contract_key=pv["contract_key"],
                    close_exec_id=cid,
                    allocations=pv["allocations"],
                )
                self.push_event(run_id, {"type": "ui_action", "refresh": ["reports"]})
                return {"ok": True, "saved": True, "preview": pv}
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
            out, action_ev = build_ai_order_preview(engine, a, run_id=run_id)
            if action_ev is not None:
                self.push_event(run_id, action_ev)
            return out

        if tool == "manage_draft":
            op = str(a.get("op") or "").strip().lower()
            if op == "create":
                sym, sym_err = parse_watch_symbol(str(a.get("symbol") or ""))
                if sym_err or not sym:
                    return {"ok": False, "error": sym_err or "不是合法的美股/ETF 代码"}
                side_in = str(a.get("side") or "").strip().upper()
                if side_in in {"买入", "BOT", "B"}:
                    side_in = "BUY"
                elif side_in in {"卖出", "SLD", "S"}:
                    side_in = "SELL"
                raw_ticket: dict[str, Any] = {
                    "symbol": sym,
                    "sec_type": "STK",
                    "side": side_in,
                    "intent": "open",
                    "qty": a.get("qty"),
                    "order_type": "LMT",
                    "limit_price": a.get("limit_price"),
                    "tif": "DAY",
                    "outside_rth": False,
                    "source": "ai_preview",
                    "utterance": str(a.get("note") or "").strip()[:120],
                }
                if a.get("take_profit") not in (None, "", 0, "0"):
                    raw_ticket["take_profit"] = True
                    raw_ticket["take_profit_price"] = a.get("take_profit")
                if a.get("stop_loss") not in (None, "", 0, "0"):
                    raw_ticket["stop_loss"] = True
                    raw_ticket["stop_loss_price"] = a.get("stop_loss")
                preview = engine.order_ticket_preview(raw_ticket, ai_initiated=True, ai_run_id=run_id)
                if not preview.get("ok"):
                    return {"ok": False, "error": str(preview.get("message") or "无法生成下单预览")}
                self.push_event(
                    run_id,
                    {
                        "type": "ui_action",
                        "open_order_preview": {
                            "preview_id": preview["preview_id"],
                            "ai_initiated": True,
                            "symbol": sym,
                            "sec_type": "STK",
                        },
                    },
                )
                return {
                    "ok": True,
                    "placed_to_broker": False,
                    "requires_user_confirmation": True,
                    "preview_id": preview["preview_id"],
                    "expires_in_sec": preview.get("expires_in_sec"),
                    "sheet": preview["sheet"],
                    "message": "已收口为服务端下单预览（不落库草稿），请您核对要素后在弹窗中点击「确认提交」。",
                }
            if op == "revise":
                did = str(a.get("draft_id") or "").strip()
                if not did:
                    return {"ok": False, "error": "当前已统一为无草稿预览模式，如需调整参数请重新调用 create 生成新预览"}
                draft = engine.store.get_draft(did)
                if draft is None or draft.state.value not in {"PENDING_CONFIRM", "PENDING", "DRAFT"}:
                    return {"ok": False, "error": "未找到可修改的待确认草稿，请改用预览下单弹窗调整参数"}
                updates: dict[str, str] = {}
                if a.get("qty") not in (None, ""):
                    updates["parent.qty"] = str(a["qty"])
                if a.get("limit_price") not in (None, ""):
                    updates["parent.limit_price"] = str(a["limit_price"])
                if a.get("take_profit") not in (None, ""):
                    updates["take_profit.limit_price"] = str(a["take_profit"])
                if a.get("stop_loss") not in (None, ""):
                    updates["stop.stop_price"] = str(a["stop_loss"])
                msg = engine.revise_draft_fields(did, updates, "ai-assistant", "127.0.0.1")
                self.push_event(run_id, {"type": "ui_action", "refresh": ["orders"]})
                return {"ok": True, "draft_id": did, "message": msg}
            if op == "veto":
                did = str(a.get("draft_id") or "").strip()
                if not did:
                    return {"ok": False, "error": "缺少 draft_id"}
                draft = engine.store.get_draft(did)
                if draft is None:
                    return {"ok": False, "error": "未找到该草稿（无草稿预览模式下关闭弹窗即可作废）"}
                if draft.state.value not in {"PENDING_CONFIRM", "PENDING"}:
                    return {"ok": False, "error": f"仅允许作废待确认草稿（当前状态：{draft.state.value}），真实委托请由人工处理"}
                engine.veto(did, "ai-assistant", "127.0.0.1")
                self.push_event(run_id, {"type": "ui_action", "refresh": ["orders"]})
                return {"ok": True, "draft_id": did, "state": draft.state.value, "message": "已作废该待确认草稿"}
            return {"ok": False, "error": f"未知 manage_draft 操作：{op}"}

        if tool == "manage_notices_and_sync":
            op = str(a.get("op") or "").strip().lower()
            nid = str(a.get("notice_id") or "").strip() or None
            if op == "mark_read":
                engine.store.mark_fill_notices_read(nid)
                self.push_event(run_id, {"type": "ui_action", "refresh": ["notices"]})
                return {"ok": True, "message": "已标记成交提醒为已读"}
            if op == "clear_notices":
                engine.store.clear_fill_notices(nid)
                self.push_event(run_id, {"type": "ui_action", "refresh": ["notices"]})
                return {"ok": True, "message": "已归档清空提醒列表（底层成交记录完好保留）"}
            if op == "sync_data":
                fn = getattr(engine.broker, "reconcile", None)
                if callable(fn):
                    try:
                        fn(force=True, full_replay=True)
                    except Exception:
                        logging.getLogger("ibkr_engine").warning("AI sync_data 触发 reconcile 失败", exc_info=True)
                flex_res = engine.sync_flex_now()
                self.push_event(run_id, {"type": "ui_action", "refresh": ["reports", "positions", "orders"]})
                return {"ok": True, "flex_sync": flex_res}
            return {"ok": False, "error": f"未知 manage_notices_and_sync 操作：{op}"}

        if tool == "engine_control":
            op = str(a.get("op") or "").strip().lower()
            if op == "pause":
                engine.pause("ai-assistant", "127.0.0.1")
                self.push_event(run_id, {"type": "ui_action", "refresh": ["status"]})
                return {"ok": True, "paused": True, "message": "已暂停自动策略草稿生成"}
            if op == "resume":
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
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """公共 AI/语音下单预览构建器：先做严格字段校验与实时盘口检查，绝不触发实际报单。"""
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
        action_ev = {
            "type": "ui_action",
            "open_order_preview": {
                "preview_id": pid,
                "ai_initiated": True,
                "symbol": canon.get("symbol") or a.get("symbol") or "",
                "sec_type": canon.get("sec_type") or "OPT",
            },
        }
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

    sym, err = parse_watch_symbol(str(a.get("symbol") or ""))
    if err or not sym:
        return {"ok": False, "error": err or "不是合法的美股/ETF 代码"}, None
    sec_type = str(a.get("sec_type") or "STK").strip().upper() or "STK"
    if sec_type not in {"STK", "OPT"}:
        return {"ok": False, "error": "仅支持 STK 正股或 OPT 单腿期权"}, None
    intent_val = str(a.get("intent") or "open").strip().lower() or "open"
    order_type = str(a.get("order_type") or ("OCA" if intent_val == "oca_tp_sl" else "LMT")).strip().upper() or "LMT"
    if order_type in {"MKT", "MOC", "LOC", "STP", "TRAIL"}:
        return {"ok": False, "error": f"AI/语音预览禁止使用 {order_type} 无保护市价/停损类型，请使用限价 (LMT) 或带保护限价的止损单"}, None
    exp = str(a.get("expiry") or "").replace("-", "").strip()
    right = str(a.get("right") or "").strip().upper()[:1]
    want_con = int(a.get("con_id") or 0)
    try:
        strike = float(a.get("strike") or 0)
    except (TypeError, ValueError):
        strike = 0.0
    if sec_type == "OPT":
        if not exp or right not in {"C", "P"} or strike <= 0:
            return {"ok": False, "error": "期权下单预览必须指定 expiry、strike 和 right (C/P)"}, None
        resolver = getattr(engine.broker, "resolve_option_contract", None)
        if callable(resolver):
            try:
                looked = resolver(sym, exp, strike, right, con_id=want_con)
            except TypeError:
                looked = resolver(sym, exp, strike, right)
            if not looked.get("ok"):
                if looked.get("ambiguous"):
                    return {
                        "ok": False,
                        "ambiguous": True,
                        "choices": list(looked.get("choices") or []),
                        "error": str(looked.get("error") or "期权存在多个合约，请指定 con_id"),
                    }, None
                return {"ok": False, "error": str(looked.get("error") or "期权合约解析失败")}, None

    raw_qty = a.get("qty")
    if raw_qty in (None, ""):
        if intent_val not in {"close", "oca_tp_sl"}:
            return {"ok": False, "error": "开仓必须明确指定数量 qty（正整数），绝不代猜默认股数或张数"}, None
        qty_val: int | None = None
    else:
        if isinstance(raw_qty, bool):
            return {"ok": False, "error": "数量 qty 必须是大于 0 的整数"}, None
        try:
            qty_f = float(raw_qty)
        except (TypeError, ValueError):
            return {"ok": False, "error": "数量 qty 必须是大于 0 的整数"}, None
        if qty_f <= 0 or abs(qty_f - round(qty_f)) > 1e-6:
            return {"ok": False, "error": "数量 qty 必须是大于 0 的整数"}, None
        qty_val = int(round(qty_f))

    raw_ticket: dict[str, Any] = {
        "symbol": sym,
        "sec_type": sec_type,
        "side": str(a.get("side") or "").strip().upper(),
        "intent": intent_val,
        "qty": qty_val,
        "order_type": order_type,
        "limit_price": a.get("limit_price"),
        "price_mode": str(a.get("price_mode") or "").strip().lower(),
        "stop_price": a.get("stop_price"),
        "trailing_percent": a.get("trailing_percent"),
        "trail_amount": a.get("trail_amount"),
        "lmt_price_offset": a.get("lmt_price_offset"),
        "trail_stop_price": a.get("trail_stop_price"),
        "conditions": list(a.get("conditions") or []),
        "tif": str(a.get("tif") or "DAY").strip().upper() or "DAY",
        "good_till_date": str(a.get("good_till_date") or "").strip(),
        "outside_rth": bool(a.get("outside_rth")) and sec_type == "STK",
        "source": "ai_preview",
        "ai_note": str(a.get("note") or "")[:160].strip(),
        "utterance": str(a.get("utterance") or a.get("note") or "").strip()[:120],
    }
    if sec_type == "OPT":
        raw_ticket["expiry"] = exp
        raw_ticket["strike"] = strike
        raw_ticket["right"] = right
        if want_con > 0:
            raw_ticket["con_id"] = want_con
        if raw_ticket["price_mode"] and raw_ticket["limit_price"] in (None, "", 0) and require_realtime_bbo:
            from ibkr_engine.engine_order_ticket import _fetch_opt_single_quote

            opt_q = _fetch_opt_single_quote(engine, sym, exp, strike, right, con_id=want_con)
            opt_md = int(opt_q.get("md_type") or 0)
            if opt_md != 1 or bool(opt_q.get("delayed")):
                return {"ok": False, "error": "当前期权行情非实时 L1，禁止按现价/盘口代填限价，请明确报出具体限价"}, None
            o_bid = float(opt_q.get("bid") or 0)
            o_ask = float(opt_q.get("ask") or 0)
            pm = raw_ticket["price_mode"]
            if (pm == "bid" and o_bid <= 0) or (pm == "ask" and o_ask <= 0) or (pm == "mid" and (o_bid <= 0 or o_ask <= 0)):
                return {"ok": False, "error": "当前缺少期权实时买一/卖一报价，禁止按「现价」代填，请明确报出限价"}, None
            if pm == "natural":
                side_eff = raw_ticket["side"]
                if not side_eff and intent_val == "close":
                    from ibkr_engine.engine_order_ticket import ticket_position

                    pos = ticket_position(engine, sym, sec_type="OPT", expiry=exp, strike=strike, right=right, con_id=want_con)
                    if pos is not None and abs(float(getattr(pos, "qty", 0) or 0)) > 1e-9:
                        side_eff = "SELL" if float(pos.qty) > 0 else "BUY"
                if side_eff == "BUY" and o_ask > 0:
                    raw_ticket["limit_price"] = o_ask
                elif side_eff == "SELL" and o_bid > 0:
                    raw_ticket["limit_price"] = o_bid
                else:
                    return {"ok": False, "error": "当前缺少期权实时买一/卖一报价，禁止按「现价」代填，请明确报出限价"}, None
    elif raw_ticket["price_mode"] and raw_ticket["limit_price"] in (None, "", 0):
        q = engine._book_quote(sym)
        if q is not None:
            q_md = int(getattr(q, "market_data_type", 0) or 0)
            q_delayed = bool(getattr(q, "delayed", False))
            if require_realtime_bbo and (q_md != 1 or q_delayed):
                return {"ok": False, "error": "当前行情非实时 L1（延迟或冻结），禁止按「现价」代填买一/卖一，请明确报出具体限价"}, None
            q_bid = float(getattr(q, "bid", 0) or 0)
            q_ask = float(getattr(q, "ask", 0) or 0)
            q_last = float(getattr(q, "last", 0) or 0)
            from ibkr_engine.us_session import session_status

            in_ext_sess = bool(session_status(engine.clock.now_et()).get("extended"))
            if raw_ticket["outside_rth"] or in_ext_sess:
                if q_bid <= 0 or q_ask <= q_bid:
                    return {
                        "ok": False,
                        "error": "盘外/全时段缺少有效买一/卖一盘口报价，禁止自动按「现价」代填，请明确报出具体限价",
                    }, None
                ext_mid = (q_bid + q_ask) / 2.0
                if ext_mid > 0 and (q_ask - q_bid) / ext_mid > 0.01:
                    return {
                        "ok": False,
                        "error": f"盘外/全时段盘口价差达 {(q_ask - q_bid) / ext_mid * 100:.2f}%（超过 1.0%），禁止自动按「现价」代填，请明确报出具体限价",
                    }, None
            pm = raw_ticket["price_mode"]
            side_eff = raw_ticket["side"]
            if not side_eff and intent_val == "close":
                try:
                    from ibkr_engine.engine_order_ticket import ticket_position

                    pos = ticket_position(engine, sym, sec_type="STK")
                except Exception:
                    pos = None
                if pos is not None and abs(float(getattr(pos, "qty", 0) or 0)) > 1e-9:
                    side_eff = "SELL" if float(pos.qty) > 0 else "BUY"
            if pm == "bid" and q_bid > 0:
                raw_ticket["limit_price"] = q_bid
            elif pm == "ask" and q_ask > 0:
                raw_ticket["limit_price"] = q_ask
            elif pm == "natural":
                if side_eff == "BUY" and q_ask > 0:
                    raw_ticket["limit_price"] = q_ask
                elif side_eff == "SELL" and q_bid > 0:
                    raw_ticket["limit_price"] = q_bid
                elif require_realtime_bbo:
                    return {"ok": False, "error": "当前缺少实时买一/卖一盘口报价，禁止按「现价」代填限价，请明确报出限价"}, None
                elif q_last > 0:
                    raw_ticket["limit_price"] = q_last
            elif pm == "mid" and q_bid > 0 and q_ask > 0:
                raw_ticket["limit_price"] = round((q_bid + q_ask) / 2.0, 2)
            elif require_realtime_bbo:
                return {"ok": False, "error": "当前缺少实时买一/卖一盘口报价，禁止按「现价」代填限价，请明确报出限价"}, None
            elif q_last > 0:
                raw_ticket["limit_price"] = q_last
        elif require_realtime_bbo:
            return {"ok": False, "error": f"暂无 {sym} 实时行情，无法按「现价」填充限价，请明确报出具体限价"}, None

    if a.get("take_profit_price") not in (None, ""):
        raw_ticket["take_profit"] = True
        raw_ticket["take_profit_price"] = a.get("take_profit_price")
    if a.get("take_profit_underlying_price") not in (None, "", 0) and sec_type == "OPT":
        raw_ticket["take_profit_underlying_trigger"] = {
            "op": "ge" if right == "C" else "le",
            "price": a.get("take_profit_underlying_price"),
            "trigger_method": 3,
        }
    if a.get("stop_loss_underlying_price") not in (None, "", 0) and sec_type == "OPT":
        if a.get("stop_loss_price") not in (None, "", 0):
            return {"ok": False, "error": "正股触发止损（LMT）与期权止损触发价（STP LMT）不可同时传入"}, None
        if a.get("stop_loss_limit") in (None, "", 0):
            return {"ok": False, "error": "正股触发止损 LMT 必须明确指定保护限价 stop_loss_limit"}, None
        raw_ticket["stop_loss"] = True
        raw_ticket["stop_loss_order_type"] = "LMT"
        raw_ticket["stop_loss_limit"] = a.get("stop_loss_limit")
        raw_ticket["stop_loss_underlying_trigger"] = {
            "op": "le" if right == "C" else "ge",
            "price": a.get("stop_loss_underlying_price"),
            "trigger_method": 3,
        }
    elif a.get("stop_loss_price") not in (None, ""):
        raw_ticket["stop_loss"] = True
        raw_ticket["stop_loss_price"] = a.get("stop_loss_price")
        if a.get("stop_loss_limit") not in (None, ""):
            raw_ticket["stop_loss_limit"] = a.get("stop_loss_limit")
    if isinstance(a.get("underlying_trigger"), dict) and a["underlying_trigger"].get("price") not in (None, ""):
        raw_ticket["underlying_trigger"] = dict(a["underlying_trigger"])
    if a.get("planned_take_profit_price") not in (None, ""):
        raw_ticket["planned_take_profit_price"] = a.get("planned_take_profit_price")

    preview = engine.order_ticket_preview(raw_ticket, ai_initiated=True, ai_run_id=run_id)
    if not preview.get("ok"):
        return {"ok": False, "error": str(preview.get("message") or "无法生成下单预览")}, None

    pid = str(preview["preview_id"])
    pref = f"{pid[:8]}...{pid[-4:]}" if len(pid) > 14 else pid
    sheet = dict(preview.get("sheet") or {})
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
    action_ev = {
        "type": "ui_action",
        "open_order_preview": {
            "preview_id": pid,
            "ai_initiated": True,
            "symbol": sym,
            "sec_type": sec_type,
        },
    }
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
