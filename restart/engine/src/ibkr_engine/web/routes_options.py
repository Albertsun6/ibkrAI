"""日内高低点期权定量选优与受控预览子路由。"""

from __future__ import annotations

import asyncio
import json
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
        # 面板 HTTP 接口强制归因为人工面板单，绝不信任客户端伪造的 ai_initiated
        res = engine.preview_range_order(body, ai_initiated=False)
        if not res.get("ok"):
            return JSONResponse(res, status_code=int(res.get("status_code") or 400))
        actor = actor_of(request) or "panel"
        engine.store.audit(actor, "range_order_preview", detail=f"{res.get('preview_id', '')}")
        return res

    @router.get("/api/options/chain")
    async def api_options_chain(
        request: Request,
        symbol: str = "",
        expiry: str = "",
        center_strike: float = 0.0,
        owner: str = "",
        takeover: bool = True,
        strict_expiry: bool = False,
        window: int = 16,
        one_shot: bool = False,
    ):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        return await asyncio.to_thread(
            engine.option_chain_view,
            symbol,
            expiry=expiry,
            center_strike=center_strike,
            owner=owner,
            takeover=takeover,
            strict_expiry=strict_expiry,
            window=window,
            one_shot=one_shot,
        )

    @router.post("/api/options/chain/release")
    async def api_options_chain_release(request: Request, owner: str = ""):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        owner_val = str(owner or "").strip()
        try:
            raw = await request.body()
            if raw:
                parsed = json.loads(raw.decode("utf-8"))
                if isinstance(parsed, dict) and parsed.get("owner") is not None:
                    owner_val = str(parsed.get("owner") or "").strip()
        except Exception:
            pass
        ws_hub = getattr(request.app.state, "ws_hub", None)
        if ws_hub is not None and owner_val.endswith("_chain_tab"):
            tid = owner_val[: -len("_chain_tab")]
            if tid and any(
                c.tab_id == tid and not c.hysteresis_expired and not c.closed and bool(c.option_chain)
                for c in getattr(ws_hub, "_conns", {}).values()
            ):
                return {"ok": True, "released": 0, "guarded": True}
        return engine.release_option_chain(owner=owner_val)

    app.include_router(router)
