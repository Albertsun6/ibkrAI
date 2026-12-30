"""日内高低点期权定量选优与受控预览子路由。"""

from __future__ import annotations

import asyncio
from typing import Any, Callable

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse

from ibkr_engine.web.http_helpers import guard_panel_write, read_json_dict, require_json_dict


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
        sec = guard_panel_write(
            request,
            engine,
            deny_panel_api,
            strict_csrf=True,
            require_json=True,
            csrf_err_key="error",
            allow_during_upgrade=True,
        )
        if sec is not None:
            return sec
        body, err = await require_json_dict(request, err_key="error", err_msg="JSON 无效")
        if err is not None:
            return err
        result = await asyncio.to_thread(engine.analyze_intraday_option_range, body)
        status = 200 if result.get("ok") else 400
        return JSONResponse(result, status_code=status)

    @router.post("/api/options/range-preview")
    async def api_options_range_preview(request: Request):
        sec = guard_panel_write(request, engine, deny_panel_api, strict_csrf=True, require_json=True)
        if sec is not None:
            return sec
        body, err = await require_json_dict(request, err_key="message", err_msg="JSON 无效")
        if err is not None:
            return err
        # 面板 HTTP 接口强制归因为人工面板单，绝不信任客户端伪造的 ai_initiated
        res = await asyncio.to_thread(engine.preview_range_order, body, ai_initiated=False)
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
        parsed = await read_json_dict(request)
        sec = guard_panel_write(
            request,
            engine,
            deny_panel_api,
            strict_csrf=True,
            require_json=False,
            body_token=str(parsed.get("csrf_token") or ""),
            allow_body_token=True,
            allow_during_upgrade=True,
        )
        if sec is not None:
            return sec
        owner_val = str(owner or "").strip()
        if parsed.get("owner") is not None:
            owner_val = str(parsed.get("owner") or "").strip()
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
