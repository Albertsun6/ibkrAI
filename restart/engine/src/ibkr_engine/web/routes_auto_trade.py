"""自动交易页：记预测、选策略、改设置，给下单程序传话。这里不发单，也不碰订单与草稿。

提交一条真下单的计划就等于同意它自己下单（ADR-0043），所以这个接口只给用户点的确认框用，AI 和语音不能调。
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse

from ibkr_engine.grid import auto_trade, plan_bars, simulate
from ibkr_engine.grid.paper import ACTIONS, leftovers
from ibkr_engine.trading.side_check import check_sides, probe_most_sides
from ibkr_engine.web.http_helpers import guard_panel_write, require_json_dict


def register_auto_trade_routes(
    app: FastAPI,
    engine: Any,
    *,
    deny_panel_api: Callable[[Request], Any],
    actor_of: Callable[[Request], str],
) -> None:
    @app.get("/auto-trade")
    @app.get("/grid-forecast")
    def old_page(symbol: str = ""):
        """独立网页时期的老地址，转到面板里的页。"""
        return RedirectResponse("/#auto-trade" + (f"?symbol={quote(symbol)}" if symbol else ""), status_code=307)

    def available_funds() -> float | None:
        """账户可用资金，只用来粗算最多能买卖几股；没连上就空着。"""
        try:
            return float(engine.broker.account_extra()["AvailableFunds"])
        except (KeyError, TypeError, ValueError):
            return None

    def program() -> Any:
        """现在连着哪边，就管哪边的下单程序。"""
        return engine.auto_trade_paper if engine.cfg.is_paper else engine.auto_trade_live

    def check_outdated() -> None:
        """在跑的下单程序还是老版时，不收新计划和盘中修改，避免新规则错位。"""
        if program().outdated():
            raise auto_trade.PlanError("自动交易刚更新，等在跑的做完、过几分钟再提交")

    def paper_view() -> tuple[dict[str, Any], dict[str, Any]]:
        paper, real = program(), not engine.cfg.is_paper
        status = paper.status()
        runs = status.pop("plans")
        status.pop("code")
        more = {"real": True} if real else {}
        return {"ready": paper.ready(engine.cfg), **status, **more}, runs

    @app.get("/api/auto-trade/paper")
    def api_auto_trade_paper(request: Request):
        """下单程序现在的样子，开着监控页时两秒取一次。"""
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        view, runs = paper_view()
        return JSONResponse({"ok": True, "paper": view, "runs": runs}, headers={"Cache-Control": "no-store"})

    @app.get("/api/auto-trade/plans")
    def api_auto_trade_plans(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        data = auto_trade.page_data(engine.store.conn, engine.cfg.data_dir, engine.clock.now_utc())
        data["settings"] = auto_trade.settings(engine.store)
        data["funds"] = available_funds()
        sim = engine.auto_trade_sim
        data["sim"] = {"ready": simulate.installed(), "running": sim.running(), "error": sim.error}
        data["paper"], runs = paper_view()
        for p in data["plans"]:
            if p["live"]:
                p["run"], p["sure"] = runs.get(p["plan_id"]), program().wants(p)
                if p["state"] == "待开":
                    p["left"] = leftovers(engine.broker, p["symbol"])
        return JSONResponse({"ok": True, **data}, headers={"Cache-Control": "no-store"})

    @app.get("/api/auto-trade/bars")
    def api_auto_trade_bars(request: Request, plan_id: str = "", view: str = "1min"):
        """已截止计划那一段的 K 线：存过就用存的，还没存就用看盘那边现有的，都没有 chart 是空的。"""
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        plan = next((p for p in auto_trade.latest(engine.store.conn) if p["plan_id"] == plan_id), None)
        if plan is None or plan["symbol"] == "MNQ" or view not in plan_bars.STEPS:
            return JSONResponse({"ok": False, "error": "没有这条计划的 K 线"}, status_code=404)
        kept = plan_bars.saved(engine.cfg.data_dir, plan_id)
        got = kept or plan_bars.recent(engine.cfg.data_dir, engine.broker.detail_state(plan["symbol"]), plan)
        chart = plan_bars.chart(got, plan, view) if got else None
        return JSONResponse({"ok": True, "saved": bool(kept), "chart": chart}, headers={"Cache-Control": "no-store"})

    async def write(request: Request, action: Callable[[dict[str, Any]], Any]):
        denied = guard_panel_write(request, engine, deny_panel_api, csrf_err_key="error")
        if denied is not None:
            return denied
        body, bad = await require_json_dict(request)
        if bad is not None:
            return bad
        try:
            result = await asyncio.to_thread(action, body)
        except auto_trade.PlanError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        return {"ok": True, "plan_id": result} if isinstance(result, str) else {"ok": True}

    @app.post("/api/auto-trade/plans")
    async def api_auto_trade_save(request: Request):
        conn, data_dir, now = engine.store.conn, engine.cfg.data_dir, engine.clock.now_utc()
        ok, paper = program().ready(engine.cfg), engine.cfg.is_paper

        def save(body: dict[str, Any]) -> str:
            if body.get("live") and body.get("book", "paper") != ("paper" if paper else "live"):  # 没带的是旧页面，不当实盘
                raise auto_trade.PlanError("合天现在连的是" + ("模拟盘" if paper else "实盘") + "，和页面上的不一样。刷新页面再提交")
            symbol = str(body.get("symbol") or "").strip().upper()
            rows = engine.desk_quotes(extra_symbols=[symbol])["rows"] if symbol and body.get("now") else []
            auto_trade.check_new(body, next((r for r in rows if r["symbol"] == symbol), None), auto_trade.latest(conn))
            real = bool(body.get("live")) and ok and not paper
            if real:
                engine.auto_trade_live.set_account(engine.cfg, engine.broker.managed_accounts())
            plan = auto_trade.prepare(conn, data_dir, now, body, ok and paper, ok and not paper, auto_trade.settings(engine.store)["lead"], True)
            if plan["live"]:  # 保证金改为仅提醒不拦，但仍不交给更新前的旧下单程序
                check_outdated()
            pid = auto_trade.store(conn, engine.clock.now_utc(), plan, actor_of(request))
            plans = auto_trade.latest(conn)
            if real:
                engine.auto_trade_live.approve(next(p for p in plans if p["plan_id"] == pid), actor_of(request))
            program().wake(engine.cfg, plans, now.timestamp())
            return pid

        return await write(request, save)

    @app.post("/api/auto-trade/check")
    async def api_auto_trade_check(request: Request):
        """确认框开着时问盈透：整条计划的保证金够不够。用试算，不发单。"""
        denied = guard_panel_write(request, engine, deny_panel_api, csrf_err_key="error")
        if denied is not None:
            return denied
        body, bad = await require_json_dict(request)
        if bad is not None:
            return bad
        return await asyncio.to_thread(check_sides, engine, body)

    @app.post("/api/auto-trade/most")
    async def api_auto_trade_most(request: Request):
        """开框选好标的时向盈透双端做适中股数 whatIf 试算，算出真实可买、可卖股数。"""
        denied = guard_panel_write(request, engine, deny_panel_api, csrf_err_key="error")
        if denied is not None:
            return denied
        body, bad = await require_json_dict(request)
        if bad is not None:
            return bad
        return await asyncio.to_thread(probe_most_sides, engine, body)

    @app.post("/api/auto-trade/plans/cancel")
    async def api_auto_trade_cancel(request: Request):
        conn, now = engine.store.conn, engine.clock.now_utc()
        return await write(
            request, lambda body: auto_trade.cancel(conn, now, str(body.get("plan_id") or ""), actor_of(request))
        )

    @app.post("/api/auto-trade/paper/act")
    async def api_auto_trade_act(request: Request):
        def act(body: dict[str, Any]) -> None:
            action, price = body.get("action"), body.get("price") or 0
            if action == "edit":
                conn, now, actor = engine.store.conn, engine.clock.now_utc(), actor_of(request)
                old, new = auto_trade.edited(conn, now, body, not engine.cfg.is_paper, auto_trade.settings(engine.store)["lead"], True)
                check_outdated()
                return program().edit(old, new, lambda: auto_trade.record(conn, now, new, actor), actor)
            if action not in ACTIONS or type(price) not in (int, float) or not 0 <= price < 1e7:
                raise auto_trade.PlanError("指令不对")
            if action == "hold":
                pid, actor = str(body.get("plan_id") or ""), actor_of(request)
                return program().stop(pid, lambda: auto_trade.drop(engine.store.conn, engine.clock.now_utc(), pid, actor), actor)
            program().ask(action, str(body.get("plan_id") or ""), float(price), str(body.get("token") or "")[:40], actor_of(request))

        return await write(request, act)

    @app.post("/api/auto-trade/settings")
    async def api_auto_trade_settings(request: Request):
        return await write(request, lambda body: auto_trade.save_settings(engine.store, body))
