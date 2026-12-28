"""自动交易页：记预测、选策略、改设置。只读写 grid_window_forecasts 表和自己的设置，不碰订单与草稿。"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse

from ibkr_engine.grid import auto_trade, simulate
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
        return await write(request, lambda body: auto_trade.save(conn, data_dir, now, body, actor_of(request)))

    @app.post("/api/auto-trade/plans/cancel")
    async def api_auto_trade_cancel(request: Request):
        conn, now = engine.store.conn, engine.clock.now_utc()
        return await write(
            request, lambda body: auto_trade.cancel(conn, now, str(body.get("plan_id") or ""), actor_of(request))
        )

    @app.post("/api/auto-trade/settings")
    async def api_auto_trade_settings(request: Request):
        return await write(request, lambda body: auto_trade.save_settings(engine.store, body))
