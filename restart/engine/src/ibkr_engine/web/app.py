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
    check_tailscale_panel,
    panel_actor,
    socket_peer_host,
    tailscale_login_from,
)
from ibkr_engine.web.desk_boot import desk_boot
from ibkr_engine.web.pages.lists import build_lists
from ibkr_engine.web.push import (
    FALLBACK_POLL_SEC,
    SNAPSHOT_PATH,
    STREAM_PATH,
    SnapshotHub,
    sse_event_iter,
)
from ibkr_engine.web.routes_ai import register_ai_routes
from ibkr_engine.web.routes_assistant import _confirm_command, _pending_public, register_assistant_routes
from ibkr_engine.web.routes_desk import register_desk_routes
from ibkr_engine.web.routes_ledger import register_ledger_routes
from ibkr_engine.web.routes_options import register_options_routes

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
    cfg = engine.cfg
    if cfg.panel_auth != PANEL_AUTH_TAILSCALE:
        return None
    ok, detail = check_tailscale_panel(
        cfg,
        client_host=_client_host(request),
        login=_tailscale_login(request),
    )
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

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path") in _SSE_NO_GZIP_PATHS:
            await self.app(scope, receive, send)
            return
        await self._gzip(scope, receive, send)


class AuthMiddleware:
    """纯 ASGI 中间件。BaseHTTPMiddleware 会读完整响应体，SSE 会卡死。"""

    def __init__(self, app, engine: Engine) -> None:
        self.app = app
        self.engine = engine

    async def __call__(self, scope, receive, send):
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
            async def send_static_revalidate(message):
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
            async def send_no_store(message):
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
    def healthz():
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
    def logout():
        """退掉这一页的行情线和新闻缓存。没有登录会话。不下单、不改账户。"""
        hub.clear_detail()
        lines = _release_page_streams("")
        return {"ok": True, "lines": lines}

    @app.get("/api/market-lines")
    def api_market_lines():
        """页面行情线数量。只读，给内存验收用。"""
        return {"ok": True, **engine.page_market_lines()}

    @app.post("/api/orders/refresh")
    def api_refresh_orders():
        """已登录的面板触发一次 reqAllOpenOrders。5 秒内最多一次。"""
        result = engine.refresh_open_orders()
        status = int(result.pop("status", 200 if result.get("ok") else 400))
        return JSONResponse(result, status_code=status)

    @app.get("/api/snapshot")
    def api_snapshot():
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
    def api_fill_notices():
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

        async def events():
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
    def action_pause(request: Request):
        engine.pause(actor_of(request), ip_of(request))
        return RedirectResponse("/", status_code=303)

    @app.post("/actions/resume")
    def action_resume(request: Request):
        engine.resume(actor_of(request), ip_of(request))
        return RedirectResponse("/", status_code=303)

    @app.post("/actions/chat")
    def action_chat(request: Request, text: str = Form("")):
        """一句话生成草稿。不报单。"""
        engine.accept_chat_sentence(text, actor=actor_of(request))
        return RedirectResponse("/#drafts", status_code=303)

    @app.post("/actions/veto/{draft_id}")
    def action_veto(draft_id: str, request: Request, return_page: str = Form("")):
        actor = actor_of(request)
        try:
            engine.veto(draft_id, actor, ip_of(request))
        except Exception as exc:
            engine.store.audit(actor, "veto_fail", detail=f"{draft_id}:{exc}", ip=ip_of(request))
        dest = "/#ai-drafts" if return_page == "ai-drafts" else "/#drafts"
        return RedirectResponse(dest, status_code=303)

    @app.get("/api/order-form")
    def api_order_form(request: Request, draft_id: str = ""):
        """打开 AI 草稿时，下单页用这份字段填充。不报单。"""
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        view = engine.order_form_public(draft_id)
        if view is None:
            return JSONResponse({"ok": False, "error": "没有这张草稿"}, status_code=404)
        return view

    @app.post("/actions/place-order")
    def action_place_order(
        request: Request,
        symbol: str = Form(""),
        side: str = Form(""),
        qty: str = Form(""),
        order_type: str = Form("LMT"),
        price: str = Form(""),
        draft_id: str = Form(""),
        ack_over_limit: str = Form(""),
        ack_warnings: str = Form(""),
    ):
        """下单页确认。手填不进待确认队列。草稿打开后也走这里，不再要口头「可以」。"""
        outcome = engine.submit_order_form(
            {
                "symbol": symbol,
                "side": side,
                "qty": qty,
                "order_type": order_type,
                "price": price,
                "draft_id": draft_id,
                "ack_over_limit": ack_over_limit,
                "ack_warnings": ack_warnings,
            },
            actor=actor_of(request),
        )
        engine.store.set_meta("confirm_notice", str(outcome.get("message") or ""))
        kept = str(outcome.get("draft_id") or "")
        if outcome.get("ok"):
            return RedirectResponse("/#place", status_code=303)
        if kept and not outcome.get("ok"):
            message = str(outcome.get("message") or "")
            if outcome.get("need_ack") or "超过硬限制" in message or draft_id:
                return RedirectResponse(f"/#place?draft={kept}", status_code=303)
        return RedirectResponse("/#place", status_code=303)

    @app.post("/actions/snooze/{draft_id}")
    def action_snooze(draft_id: str, request: Request, minutes: int = Form(30)):
        actor = actor_of(request)
        try:
            engine.snooze(draft_id, int(minutes), actor, ip_of(request))
        except Exception as exc:
            engine.store.audit(actor, "snooze_fail", detail=f"{draft_id}:{exc}", ip=ip_of(request))
        return RedirectResponse("/#drafts", status_code=303)

    @app.get("/actions/confirm-token/{draft_id}")
    def action_confirm_token(
        draft_id: str,
        request: Request,
        action: str = "submit",
        limit_price: str = "",
    ):
        """打开确认窗时发一张一次性令牌。口头确认不用它。"""
        price = None
        if limit_price != "":
            try:
                price = float(limit_price)
            except ValueError:
                return JSONResponse({"ok": False, "error": "新限价不是数字"}, status_code=400)
        token, err = engine.issue_confirm_token(draft_id, action=action, limit_price=price)
        if err:
            return JSONResponse({"ok": False, "error": err}, status_code=400)
        return {"ok": True, "token": token}

    @app.post("/actions/draft-fields/{draft_id}")
    async def action_draft_fields(draft_id: str, request: Request):
        """改待确认卡片上的数量或价格。改过的格子标成峰哥改过。不报单。"""
        form = await request.form()
        updates = {str(key): str(value) for key, value in form.items()}
        message = engine.revise_draft_fields(draft_id, updates, actor_of(request), ip_of(request))
        engine.store.set_meta("confirm_notice", message)
        return RedirectResponse("/#drafts", status_code=303)

    @app.post("/actions/confirm/{draft_id}")
    def action_confirm(
        draft_id: str,
        request: Request,
        ack_warnings: str = Form(""),
        confirm_token: str = Form(""),
        ack_over_limit: str = Form(""),
        dont_ask_again: str = Form(""),
        csrf_token: str = Form(""),
    ):
        """面板确认。登录会话是第一道，令牌是第二道。超过硬限制还要再确认一次，没有不再询问。"""
        sec = _sec_action(request, csrf_token)
        if sec is not None:
            return sec
        actor = actor_of(request)
        credential = {
            "draft_id": draft_id,
            "channel": "panel",
            "confirmed_at": engine.clock.now_utc().isoformat(),
            "actor": actor,
            "utterance": "",
            "confirm_token": confirm_token,
            "ack_over_limit": ack_over_limit,
            "dont_ask_again": dont_ask_again,
        }
        outcome = engine.confirm_and_submit(draft_id, credential, ack_warnings=ack_warnings == "1")
        engine.store.set_meta("confirm_notice", str(outcome.get("message") or ""))
        return RedirectResponse("/#drafts", status_code=303)

    @app.post("/actions/confirm-cancel/{draft_id}")
    def action_confirm_cancel(
        draft_id: str,
        request: Request,
        confirm_token: str = Form(""),
        csrf_token: str = Form(""),
    ):
        sec = _sec_action(request, csrf_token)
        if sec is not None:
            return sec
        actor = actor_of(request)
        credential = {
            "draft_id": draft_id,
            "channel": "panel",
            "confirmed_at": engine.clock.now_utc().isoformat(),
            "actor": actor,
            "utterance": "",
            "confirm_token": confirm_token,
        }
        outcome = engine.confirm_cancel(draft_id, credential)
        engine.store.set_meta("confirm_notice", str(outcome.get("message") or ""))
        return RedirectResponse("/#drafts", status_code=303)

    @app.post("/actions/confirm-amend/{draft_id}")
    def action_confirm_amend(
        draft_id: str,
        request: Request,
        limit_price: str = Form(""),
        confirm_token: str = Form(""),
        order_id: str = Form(""),
        csrf_token: str = Form(""),
    ):
        sec = _sec_action(request, csrf_token)
        if sec is not None:
            return sec
        actor = actor_of(request)
        credential = {
            "draft_id": draft_id,
            "order_id": order_id,
            "channel": "panel",
            "confirmed_at": engine.clock.now_utc().isoformat(),
            "actor": actor,
            "utterance": "",
            "confirm_token": confirm_token,
        }
        try:
            price = float(limit_price)
        except ValueError:
            price = 0.0
        outcome = engine.confirm_amend(draft_id, credential, price)
        engine.store.set_meta("confirm_notice", str(outcome.get("message") or ""))
        return RedirectResponse("/#drafts", status_code=303)

    @app.post("/actions/mark-placed/{draft_id}")
    def action_mark_placed(draft_id: str, request: Request):
        """只改本地「我已下单」标记，不向 IBKR 报单。"""
        actor = actor_of(request)
        try:
            engine.mark_owner_placed(draft_id, actor, ip_of(request))
        except Exception as exc:
            engine.store.audit(actor, "mark_placed_fail", detail=f"{draft_id}:{exc}", ip=ip_of(request))
        return RedirectResponse("/#drafts", status_code=303)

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
