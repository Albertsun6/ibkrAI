"""自动交易页：记预测、选策略、改设置，启动和停止下单程序。这里不发单，也不碰订单与草稿。"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse

from ibkr_engine.grid import auto_trade, simulate
from ibkr_engine.grid.paper import ACTIONS, leftovers, read_account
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

    def paper_view() -> tuple[dict[str, Any], dict[str, Any]]:
        paper, real = program(), not engine.cfg.is_paper
        status = paper.status()
        runs = status.pop("plans")
        status.pop("code")
        more = {"real": True, "account": bool(read_account(engine.cfg.data_dir))} if real else {}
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
                p["run"], p["mark"] = runs.get(p["plan_id"]), auto_trade.mark(p)
                if p["state"] == "待开":
                    p["left"] = leftovers(engine.broker, p["symbol"])
        return JSONResponse({"ok": True, **data}, headers={"Cache-Control": "no-store"})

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
        return await write(request, lambda body: auto_trade.save(conn, data_dir, now, body, actor_of(request), ok and paper, ok and not paper))

    @app.post("/api/auto-trade/plans/cancel")
    async def api_auto_trade_cancel(request: Request):
        conn, now = engine.store.conn, engine.clock.now_utc()
        return await write(
            request, lambda body: auto_trade.cancel(conn, now, str(body.get("plan_id") or ""), actor_of(request))
        )

    @app.post("/api/auto-trade/paper/start")
    async def api_auto_trade_start(request: Request):
        def start(body: dict[str, Any]) -> None:
            if engine.cfg.is_paper:
                return engine.auto_trade_paper.start(engine.cfg)
            pid = str(body.get("plan_id") or "")
            plan = next((p for p in auto_trade.latest(engine.store.conn) if p["plan_id"] == pid), None)
            engine.auto_trade_live.confirm(engine.cfg, plan, str(body.get("mark") or ""), str(body.get("account") or ""), actor_of(request))

        return await write(request, start)

    @app.post("/api/auto-trade/paper/stop")
    async def api_auto_trade_stop(request: Request):
        return await write(request, lambda _: program().ask("quit", actor=actor_of(request)))

    @app.post("/api/auto-trade/paper/act")
    async def api_auto_trade_act(request: Request):
        def act(body: dict[str, Any]) -> None:
            action, price = body.get("action"), body.get("price") or 0
            if action not in ACTIONS or type(price) not in (int, float) or not 0 <= price < 1e7:
                raise auto_trade.PlanError("指令不对")
            program().ask(action, str(body.get("plan_id") or ""), float(price), str(body.get("token") or "")[:40], actor_of(request))

        return await write(request, act)

    @app.post("/api/auto-trade/settings")
    async def api_auto_trade_settings(request: Request):
        return await write(request, lambda body: auto_trade.save_settings(engine.store, body))
