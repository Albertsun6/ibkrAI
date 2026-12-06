"""日内高低点期权定量选优与受控预览子路由。"""

from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse

from ibkr_engine.order_preview import csrf_headers_error, panel_csrf_token


def register_options_routes(
    app: FastAPI,
    engine: Any,
    *,
    deny_panel_api: Callable[[Request], Any],
    actor_of: Callable[[Request], str],
) -> None:
    router = APIRouter()

    @router.post("/api/options/range-pricer")
    async def api_options_range_pricer(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "error": "JSON 无效"}, status_code=400)
        if not isinstance(body, dict):
            return JSONResponse({"ok": False, "error": "JSON 无效"}, status_code=400)
        result = engine.analyze_intraday_option_range(body)
        status = 200 if result.get("ok") else 400
        return JSONResponse(result, status_code=status)

    @router.post("/api/options/range-preview")
    async def api_options_range_preview(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = csrf_headers_error(request, expected_token=panel_csrf_token(engine), require_json=True)
        if sec is not None:
            return sec
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "message": "JSON 无效"}, status_code=400)
        if not isinstance(body, dict):
            return JSONResponse({"ok": False, "message": "JSON 无效"}, status_code=400)
        ai_flag = bool(body.get("ai_initiated"))
        res = engine.preview_range_order(body, ai_initiated=ai_flag)
        if not res.get("ok"):
            return JSONResponse(res, status_code=int(res.get("status_code") or 400))
        actor = actor_of(request) or "panel"
        engine.store.audit(actor, "range_order_preview", detail=f"{res.get('preview_id', '')}")
        return res

    app.include_router(router)
