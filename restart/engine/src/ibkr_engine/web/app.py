"""合天 FastAPI Web 应用工厂、纯 ASGI 鉴权与选择性 GZip 中间件及核心根路由。"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.gzip import GZipMiddleware
from starlette.requests import Request as StarletteRequest

from ibkr_engine import stock_picks
from ibkr_engine.constants import PANEL_AUTH_TAILSCALE
from ibkr_engine.draft_card import render_open_card, render_pending_card
from ibkr_engine.list_layout import layout_path, load_layouts
from ibkr_engine.list_metrics import build_metrics, quote_lasts
from ibkr_engine.news.service import NewsService
from ibkr_engine.order_page import render_compact_table
from ibkr_engine.picks_manual import load_members, manual_path, search_catalog
from ibkr_engine.runtime import Engine
from ibkr_engine.stock_detail import normalize_symbol
from ibkr_engine.web.auth import (
    RateLimiter,
    check_panel_connection_gate,
    panel_actor,
    socket_peer_host,
    tailscale_login_from,
)
from ibkr_engine.web.desk_boot import desk_boot
from ibkr_engine.web.pages.lists import build_lists
from ibkr_engine.stock_detail import build_stock_push, normalize_symbol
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
from ibkr_engine.web.routes_diagnostics import register_diagnostics_routes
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


TEMPLATES.env.globals["render_pending_card"] = render_pending_card
TEMPLATES.env.globals["render_open_card"] = render_open_card
TEMPLATES.env.globals["render_compact_table"] = render_compact_table
TEMPLATES.env.globals["asset_v"] = _asset_ver

ASSISTANT_PREFIX = "/assistant/v1"
_SSE_NO_GZIP_PATHS = frozenset({STREAM_PATH, "/api/ai/stream"})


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


def _client_host(request: Request) -> str:
    return socket_peer_host(request)


def _tailscale_login(request: Request) -> str:
    return tailscale_login_from(None, raw_get=request.headers.get)


def panel_gate_response(engine: Engine, request: Request):
    """token 模式直接放行。tailscale 模式缺身份头时拒绝。

    不经过 BaseHTTPMiddleware，避免 SSE 被攒包。面板没有登录页，也不看 cookie。
    """
    path = request.url.path
    if path == "/healthz" or path.startswith("/static") or path.startswith(ASSISTANT_PREFIX):
        return None
    if path == "/api/ai/act" and _client_host(request) in {"127.0.0.1", "::1", "localhost", "testclient"}:
        return None
    if engine.cfg.panel_auth != PANEL_AUTH_TAILSCALE:
        return None
    ok, detail = check_panel_connection_gate(engine.cfg, request)
    if not ok:
        if path.startswith("/api/"):
            return JSONResponse({"ok": False, "error": detail}, status_code=403)
        return HTMLResponse(detail, status_code=403)
    request.state.panel_login = detail
    return None


class SelectiveGZipMiddleware:
    """对 HTML / JSON / 静态资源启用 GZip，但严格绕过 SSE 流路径，绝不缓冲实时事件。"""

    def __init__(self, app, *, minimum_size: int = 1000, compresslevel: int = 5) -> None:
        self.app = app
        self._gzip = GZipMiddleware(app, minimum_size=minimum_size, compresslevel=compresslevel)

    async def __call__(self, scope: dict[str, object], receive: object, send: object) -> None:
        if scope["type"] != "http" or scope.get("path") in _SSE_NO_GZIP_PATHS:
            await self.app(scope, receive, send)
            return
        await self._gzip(scope, receive, send)


class AuthMiddleware:
    """纯 ASGI 中间件。BaseHTTPMiddleware 会读完整响应体，SSE 会卡死。"""

    def __init__(self, app, engine: Engine) -> None:
        self.app = app
        self.engine = engine

    async def __call__(self, scope: dict[str, object], receive: object, send: object) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = StarletteRequest(scope, receive)
        denied = panel_gate_response(self.engine, request)
        if denied is not None:
            await denied(scope, receive, send)
            return
        path = request.url.path
        if path.startswith("/static/"):
            # 允许浏览器保存 ETag 缓存但每次必须重验：未变更文件 0.5ms 返回 304，修改后立即拿到新版。
            async def send_static_revalidate(message: dict[str, object]) -> None:
                if message["type"] == "http.response.start":
                    hdrs = [
                        (k, v)
                        for k, v in message.get("headers", [])
                        if k.lower() not in (b"cache-control", b"pragma", b"expires")
                    ]
                    hdrs.append((b"cache-control", b"no-cache"))
                    message = dict(message, headers=hdrs)
                await send(message)

            await self.app(scope, receive, send_static_revalidate)
            return
        if path == "/" or path == "/picks" or path.startswith("/reports"):
            async def send_no_store(message: dict[str, object]) -> None:
                if message["type"] == "http.response.start":
                    hdrs = [
                        (k, v)
                        for k, v in message.get("headers", [])
                        if k.lower() not in (b"cache-control", b"pragma", b"expires")
                    ]
                    hdrs.append((b"cache-control", b"no-store, no-cache, must-revalidate, max-age=0"))
                    message = dict(message, headers=hdrs)
                await send(message)

            await self.app(scope, receive, send_no_store)
            return
        await self.app(scope, receive, send)


def create_app(engine: Engine) -> FastAPI:
    cfg = engine.cfg
    api_limiter = RateLimiter(cfg.assistant_rate_per_minute)

    app = FastAPI(title="合天", docs_url=None, redoc_url=None)
    app.add_middleware(SelectiveGZipMiddleware, minimum_size=1000, compresslevel=5)
    app.add_middleware(AuthMiddleware, engine=engine)
    from ibkr_engine.ai_actions import AIActionBroker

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
        from ibkr_engine.order_preview import csrf_headers_error, panel_csrf_token

        return csrf_headers_error(
            request,
            expected_token=panel_csrf_token(engine),
            require_json=False,
            form_token=form_token,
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
                load_members(manual_path(engine.cfg.data_dir)),
                search_catalog(engine.cfg.company_names_path),
            ),
            "csrf_token": panel_csrf_token(engine),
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
            "client_id": engine.cfg.ib_client_id,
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

    @app.post("/logout")
    def logout() -> dict[str, object]:
        """退掉这一页的行情线和新闻缓存。没有登录会话。不下单、不改账户。"""
        hub.clear_detail()
        lines = _release_page_streams("")
        return {"ok": True, "lines": lines}

    @app.get("/api/market-lines")
    def api_market_lines() -> dict[str, object]:
        """页面行情线数量。只读，给内存验收用。"""
        return {"ok": True, **engine.page_market_lines()}

    @app.get("/api/snapshot")
    def api_snapshot() -> dict[str, object]:
        return engine.snapshot()

    @app.get("/api/news")
    def api_news(refresh: int = 0):
        """只读新闻列表。合并公开源，按持仓和关注匹配后给出分析字段。"""
        return news.feed(engine, force=bool(int(refresh)))

    @app.get("/api/news/push")
    def api_news_push(refresh: int = 0):
        """重要新闻的短文。只返回 JSON，并写入数据目录。不调用 webhook。"""
        return news.push(engine, force=bool(int(refresh)))

    def _notice_key(body: object) -> str | None:
        if not isinstance(body, dict):
            return None
        key = str(body.get("id") or "").strip()
        return key or None

    async def _notice_body(request: Request) -> dict:
        raw = await request.body()
        if not raw:
            return {}
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        return data if isinstance(data, dict) else {}

    @app.get("/api/fill-notices")
    def api_fill_notices() -> dict[str, object]:
        return engine.fill_notice_payload()

    @app.post("/api/fill-notices/read")
    async def api_fill_notices_read(request: Request):
        engine.mark_message_read(_notice_key(await _notice_body(request)))
        return engine.fill_notice_payload()

    @app.post("/api/fill-notices/clear")
    async def api_fill_notices_clear(request: Request):
        engine.clear_message(_notice_key(await _notice_body(request)))
        return engine.fill_notice_payload()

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

    @app.post("/actions/pause")
    def action_pause(request: Request, csrf_token: str = Form("")):
        sec = _sec_action(request, csrf_token)
        if sec is not None:
            return sec
        engine.pause(actor_of(request), ip_of(request))
        return RedirectResponse("/", status_code=303)

    @app.post("/actions/resume")
    def action_resume(request: Request, csrf_token: str = Form("")):
        sec = _sec_action(request, csrf_token)
        if sec is not None:
            return sec
        engine.resume(actor_of(request), ip_of(request))
        return RedirectResponse("/", status_code=303)

    register_orders_routes(
        app,
        engine,
        templates=TEMPLATES,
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
