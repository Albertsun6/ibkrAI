"""高低点预测页（网格第 1 步的后续）。只读写 grid_forecasts 和 grid_window_forecasts 表，不碰订单与草稿。"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse

from ibkr_engine.grid import window_forecasts
from ibkr_engine.grid.forecasts import ForecastError, page_data, save
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.http_helpers import guard_panel_write, require_json_dict


def register_grid_routes(
    app: FastAPI,
    engine: Any,
    *,
    templates: Any,
    deny_panel_api: Callable[[Request], Any],
    actor_of: Callable[[Request], str],
) -> None:
    @app.get("/grid-forecast", response_class=HTMLResponse)
    def grid_forecast_page(request: Request):
        now = engine.clock.now_utc()
        data = page_data(engine.store.conn, engine.cfg.data_dir, now)
        windows = window_forecasts.page_data(engine.store.conn, now)
        return templates.TemplateResponse(
            request,
            "grid_forecast.html",
            {**data, "windows": windows, "csrf": panel_csrf_token(engine)},
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/api/grid/forecasts")
    async def api_grid_forecasts(request: Request):
        denied = guard_panel_write(request, engine, deny_panel_api, csrf_err_key="error")
        if denied is not None:
            return denied
        body, bad = await require_json_dict(request)
        if bad is not None:
            return bad
        items = body.get("items")
        if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
            return JSONResponse({"ok": False, "error": "格式不对"}, status_code=400)
        try:
            saved = await asyncio.to_thread(
                save,
                engine.store.conn,
                engine.cfg.data_dir,
                engine.clock.now_utc(),
                str(body.get("day") or ""),
                items,
                actor_of(request),
            )
        except ForecastError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        return {"ok": True, "saved": saved}

    @app.post("/api/grid/window-forecasts")
    async def api_grid_window_forecasts(request: Request):
        denied = guard_panel_write(request, engine, deny_panel_api, csrf_err_key="error")
        if denied is not None:
            return denied
        body, bad = await require_json_dict(request)
        if bad is not None:
            return bad
        try:
            await asyncio.to_thread(
                window_forecasts.save,
                engine.store.conn,
                engine.cfg.data_dir,
                engine.clock.now_utc(),
                body,
                actor_of(request),
            )
        except ForecastError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        return {"ok": True}
