"""合天 FastAPI Web 应用工厂、纯 ASGI 鉴权与选择性 GZip 中间件及核心根路由。"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from ibkr_engine import features, stock_picks
from ibkr_engine.display_tz import timezone_label, timezone_tip
from ibkr_engine.glossary import t as glossary_t
from ibkr_engine.list_layout import layout_path, load_layouts
from ibkr_engine.list_metrics import build_metrics, quote_lasts
from ibkr_engine.news.service import NewsService
from ibkr_engine.personal import setup_state
from ibkr_engine.packaged import active as packaged_active
from ibkr_engine.picks_manual import load_members, manual_path, search_catalog
from ibkr_engine.runtime import Engine
from ibkr_engine.stock_detail import build_stock_push, normalize_symbol
from ibkr_engine.web.auth import RateLimiter, panel_actor
from ibkr_engine.web.desk_boot import desk_boot
from ibkr_engine.web.middleware import (
    ASSISTANT_PREFIX,
    AuthMiddleware,
    SelectiveGZipMiddleware,
    _SSE_NO_GZIP_PATHS,
    _client_host,
    _tailscale_login,
    panel_gate_response,
)
from ibkr_engine.web.pages.lists import build_lists
from ibkr_engine.web.push import (
    FALLBACK_POLL_SEC,
    SNAPSHOT_PATH,
    STREAM_PATH,
    SnapshotHub,
    sse_event_iter,
)
from ibkr_engine.web.ws_panel import PanelWsDeps, register_ws_panel_routes
from ibkr_engine.web.routes_ai import register_ai_routes
from ibkr_engine.web.routes_assistant import _confirm_command, _pending_public, register_assistant_routes
from ibkr_engine.web.routes_desk import register_desk_routes
from ibkr_engine.web.routes_diagnostics import register_core_aux_routes, register_diagnostics_routes
from ibkr_engine.web.routes_ledger import register_ledger_routes
from ibkr_engine.web.routes_options import register_options_routes
from ibkr_engine.web.routes_orders import register_orders_routes

HERE = Path(__file__).resolve().parent
TEMPLATES = Jinja2Templates(directory=str(HERE / "templates"))
STATIC = HERE / "static"
def _asset_ver() -> str:
    try:
        return str(max((p.stat().st_mtime_ns for p in STATIC.rglob("*") if p.is_file()), default=0))
    except OSError:
        return "1"


TEMPLATES.env.globals["asset_v"] = _asset_ver
TEMPLATES.env.globals["g"] = glossary_t
TEMPLATES.env.globals["feature_on"] = features.on
TEMPLATES.env.globals["packaged"] = packaged_active
TEMPLATES.env.globals["features_off"] = features.off_names
TEMPLATES.env.globals["tz_label"] = timezone_label
TEMPLATES.env.globals["tz_tip"] = timezone_tip

def _last_foreign_order_at(engine: Engine) -> str:
    fn = getattr(engine.broker, "last_foreign_order_at", None)
    if not callable(fn):
        return ""
    try:
        return str(fn() or "")
    except Exception:
        return ""


def _subscribed_lasts(engine: Engine) -> dict[str, float]:
    """已经在内存里的报价。选股页不为这七列新订行情。"""
    try:
        quotes = engine.broker.quotes()
    except Exception:
        return {}
    return quote_lasts(quotes)


def create_app(engine: Engine) -> FastAPI:
    cfg = engine.cfg
    api_limiter = RateLimiter(cfg.assistant_rate_per_minute)

    app = FastAPI(title="合天", docs_url=None, redoc_url=None)
    app.add_middleware(SelectiveGZipMiddleware, minimum_size=1000, compresslevel=5)
    app.add_middleware(AuthMiddleware, engine=engine)
    from ibkr_engine.ai_actions import AIActionBroker
    from ibkr_engine.auto_updater import AutoUpdater, BOOT_ID

    if getattr(engine, "auto_updater", None) is None:
        engine.auto_updater = AutoUpdater(data_dir=engine.cfg.data_dir)

    hub = SnapshotHub(engine)
    app.state.hub = hub
    ws_hub = register_ws_panel_routes(
        app,
        PanelWsDeps(
            cfg=engine.cfg,
            snapshot=engine.snapshot,
            desk_quotes=engine.desk_quotes,
            set_desk_market_data=engine.set_desk_market_data,
            set_watchlist_page_active=engine.set_watchlist_page_active,
            detail_want=lambda s, c=0, chart="day", use_rth=1: getattr(engine.broker, "detail_want", lambda *a, **k: None)(s, c, chart=chart, use_rth=use_rth),
            detail_release=engine.release_detail_market_data,
            build_stock_push=lambda s, chart="day", use_rth=1, full=False: build_stock_push(engine, s, chart=chart, use_rth=use_rth, full=full),
            is_http_detail_watching=hub.is_detail_watching,
            normalize_symbol=normalize_symbol,
            set_option_chain_viewport=engine.sync_option_chain_viewport,
            release_option_chain_viewport=engine.release_option_chain,
            build_option_chain_push=engine.build_option_chain_push,
        ),
    )
    engine.bind_ws_tab_probe(ws_hub.has_active_tab)
    getattr(engine.broker, "set_market_observer", lambda _fn: None)(ws_hub.notify_dirty_threadsafe)
    ai_broker = AIActionBroker()
    app.state.ai_broker = ai_broker
    news = NewsService(engine.cfg.data_dir)
    app.state.news = news
    if STATIC.is_dir():
        app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")

    def ip_of(request: Request) -> str:
        return _client_host(request)

    def actor_of(request: Request) -> str:
        login = getattr(request.state, "panel_login", None) or _tailscale_login(request)
        return panel_actor(engine.cfg, login)

    def deny_panel_api(request: Request):
        return panel_gate_response(engine, request)

    def _column_layouts() -> dict:
        return load_layouts(layout_path(engine.cfg.data_dir))

    def _release_page_streams(symbol: str = "") -> dict:
        """切走页面或退出登录后，这一页的行情线马上减少。不改账户、不下单。"""
        if symbol:
            engine.release_detail_market_data(symbol)
        else:
            engine.release_page_market_data()
            news.clear_memory()
        return engine.page_market_lines()

    def _sec_action(request: Request, form_token: str = ""):
        from ibkr_engine.web.http_helpers import guard_panel_write

        return guard_panel_write(
            request,
            engine,
            deny_panel_api,
            strict_csrf=True,
            require_json=False,
            form_token=form_token,
            allow_form_token=True,
        )

    def ctx(request: Request, **extra):
        from ibkr_engine.order_preview import panel_csrf_token
        snap = engine.snapshot()
        extra.setdefault("initial_page", "")
        extra.setdefault("picks", stock_picks.load_stock_picks(engine.cfg.stock_picks_path))
        picks = extra["picks"]
        if picks.get("ok"):
            build_metrics(
                picks,
                engine.cfg.data_dir,
                lasts=_subscribed_lasts(engine),
                moment=engine.clock.now_et(),
                refresh=True,
                extra_symbols=engine.list_bar_symbols(),
            )
        return {
            "request": request,
            "snap": snap,
            "status": snap["status"],
            "cfg": engine.cfg,
            "lists": build_lists(snap, picks, engine.cfg.company_names_path, _column_layouts()),
            "stream_path": STREAM_PATH,
            "snapshot_path": SNAPSHOT_PATH,
            "fallback_poll_sec": FALLBACK_POLL_SEC,
            "desk_boot": desk_boot(
                picks,
                load_members(manual_path(engine.cfg.data_dir)) if features.on("picks") else [],
                search_catalog(engine.cfg.company_names_path),
            ),
            "csrf_token": panel_csrf_token(engine),
            "setup_pending": (setup_state(engine.cfg.data_dir) or {}).get("status") == "pending",
            **extra,
        }

    @app.get("/healthz")
    def healthz() -> dict[str, object]:
        st = engine.status()
        return {
            "ok": True,
            "mode": st.account_mode,
            "mode_zh": st.account_mode_zh,
            "connected": st.connected,
            "paused": st.paused,
            "readonly_confirmed": st.readonly.confirmed,
            "software_guard": True,
            "panel_auth": engine.cfg.panel_auth,
            "panel_access_zh": engine.cfg.panel_access_zh,
            "connectivity_state": st.connectivity_state,
            "account_ready": st.account_ready,
            "in_maintenance": st.in_maintenance,
            "needs_owner_2fa": st.needs_owner_2fa,
            "quotes_delayed": st.quotes_delayed,
            "request_stats": st.request_stats or {},
            "ib_alarms": st.ib_alarms or [],
            "api_health": st.api_health or {},
            "version": st.version,
            "git_sha": st.git_sha,
            "git_commit_date": st.git_commit_date,
            "version_display": st.version_display,
            "boot_id": BOOT_ID,
            "client_id": engine.cfg.ib_client_id,
            "view_client_id": engine.cfg.ib_view_client_id,
            "master_client_id": engine.cfg.master_client_id,
            "last_foreign_order_at": _last_foreign_order_at(engine),
        }

    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request):
        return TEMPLATES.TemplateResponse(request, "dashboard.html", ctx(request))

    @app.get("/picks", response_class=HTMLResponse)
    def picks_page(request: Request):
        """选股页。只读本地 JSON，不向 IB Gateway 发请求。"""
        return TEMPLATES.TemplateResponse(
            request, "dashboard.html", ctx(request, initial_page="picks")
        )

    @app.get("/stock/{symbol}")
    def stock_page(symbol: str):
        """直接打开 /stock/AAPL 也行，跳到面板里的 #stock/AAPL。"""
        sym = normalize_symbol(symbol)
        if sym is None:
            return HTMLResponse("代码不对", status_code=404)
        return RedirectResponse(f"/#stock/{sym}", status_code=302)

    @app.get("/api/snapshot")
    def api_snapshot() -> dict[str, object]:
        return engine.snapshot()

    @app.get(STREAM_PATH)
    async def api_stream(request: Request):
        denied = deny_panel_api(request)
        if denied:
            return denied

        async def events() -> object:
            async for chunk in sse_event_iter(hub, is_disconnected=request.is_disconnected):
                if await request.is_disconnected():
                    break
                yield chunk

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    from ibkr_engine.web.routes_bookkeeping import register_bookkeeping_routes
    register_bookkeeping_routes(app, engine, deny_panel_api=deny_panel_api, actor_of=actor_of, ip_of=ip_of)

    from ibkr_engine.web.routes_setup import register_setup_routes
    register_setup_routes(app, engine, deny_panel_api=deny_panel_api, actor_of=actor_of, ip_of=ip_of)
    from ibkr_engine.web.routes_transfer import register_transfer_routes
    register_transfer_routes(app, engine, deny_panel_api=deny_panel_api, actor_of=actor_of, ip_of=ip_of)
    if packaged_active():
        from ibkr_engine.web.routes_backup import register_backup_routes

        register_backup_routes(app, engine, deny_panel_api=deny_panel_api, actor_of=actor_of, ip_of=ip_of)

    register_core_aux_routes(
        app,
        engine,
        news=news,
        hub=hub,
        release_page_streams=_release_page_streams,
        sec_action=_sec_action,
        actor_of=actor_of,
        ip_of=ip_of,
    )

    register_orders_routes(
        app,
        engine,
        deny_panel_api=deny_panel_api,
        actor_of=actor_of,
        ip_of=ip_of,
    )
    register_desk_routes(
        app,
        engine,
        hub=hub,
        templates=TEMPLATES,
        release_page_streams=_release_page_streams,
        subscribed_lasts=lambda: _subscribed_lasts(engine),
        column_layouts=_column_layouts,
        deny_panel_api=deny_panel_api,
        actor_of=actor_of,
        ip_of=ip_of,
        is_ws_detail_watching=ws_hub.is_detail_watching,
    )
    register_ledger_routes(app, engine, templates=TEMPLATES, ctx_fn=ctx)
    register_options_routes(app, engine, deny_panel_api=deny_panel_api, actor_of=actor_of)
    register_ai_routes(
        app,
        engine,
        news=news,
        ai_broker=ai_broker,
        client_host_fn=_client_host,
        deny_panel_api=deny_panel_api,
    )
    register_assistant_routes(app, engine, api_limiter=api_limiter, ip_of=ip_of)
    register_diagnostics_routes(app, engine, deny_panel_api=deny_panel_api, actor_of=actor_of, ip_of=ip_of)
    from ibkr_engine.web.routes_prompts import register_prompts_routes
    register_prompts_routes(app, engine, deny_panel_api=deny_panel_api, actor_of=actor_of, ip_of=ip_of)
    from ibkr_engine.web.routes_wake import register_wake_routes
    register_wake_routes(app, engine, deny_panel_api=deny_panel_api)
    from ibkr_engine.web.routes_auto_trade import register_auto_trade_routes
    register_auto_trade_routes(app, engine, deny_panel_api=deny_panel_api, actor_of=actor_of)

    return app


__all__ = [
    "ASSISTANT_PREFIX",
    "AuthMiddleware",
    "SelectiveGZipMiddleware",
    "STATIC",
    "TEMPLATES",
    "_confirm_command",
    "_pending_public",
    "create_app",
    "panel_gate_response",
]
