from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.base import BaseHTTPMiddleware

from fengge.config import ConfigStore
from fengge.db import init_db, session
from fengge.ibkr_client import make_ibkr
from fengge.notify import build_notifier
from fengge.orders import (
    cancel_pending,
    engage_kill_switch,
    execute_due,
    modify_pending,
    release_kill_switch,
    today_spent,
)
from fengge.paths import STATIC_DIR, TEMPLATES_DIR
from fengge.pipeline import dispatch
from fengge.timeutil import hkt_offset_hours, to_et, to_hkt
from fengge.usage import snapshot

store = ConfigStore()


def _templates() -> Jinja2Templates:
    return Jinja2Templates(directory=str(TEMPLATES_DIR))


class PasswordMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        cfg = store.current()
        if not cfg.local_password:
            return await call_next(request)
        if request.url.path in {"/login", "/static"} or request.url.path.startswith("/static"):
            return await call_next(request)
        if request.cookies.get("fengge") == cfg.local_password:
            return await call_next(request)
        return RedirectResponse("/login", status_code=302)


def create_app() -> FastAPI:
    cfg = store.current()
    init_db(cfg.sqlite_path)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        async def loop() -> None:
            while True:
                try:
                    current = store.current()
                    execute_due(store, make_ibkr(current), build_notifier(current))
                except Exception:
                    pass
                await asyncio.sleep(2)

        task = asyncio.create_task(loop())
        yield
        task.cancel()

    app = FastAPI(title=cfg.title, docs_url=None, redoc_url=None, lifespan=lifespan)
    app.add_middleware(PasswordMiddleware)
    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    templates = _templates()

    def ctx(request: Request, **extra: Any) -> dict[str, Any]:
        cfg = store.current()
        now = datetime.now(timezone.utc)
        snap = snapshot(cfg)
        with session(cfg.sqlite_path) as conn:
            unread = conn.execute("SELECT COUNT(*) AS n FROM alerts WHERE read = 0").fetchone()["n"]
            pending_n = conn.execute(
                "SELECT COUNT(*) AS n FROM pending_orders WHERE status IN ('pending_review','modified')"
            ).fetchone()["n"]
        return {
            "request": request,
            "cfg": cfg,
            "usage": snap,
            "unread": unread,
            "pending_n": pending_n,
            "spent": today_spent(store),
            "now_hkt": to_hkt(now).strftime("%Y-%m-%d %H:%M"),
            "now_et": to_et(now).strftime("%Y-%m-%d %H:%M"),
            "dst_offset": hkt_offset_hours(now),
            "paper": cfg.is_paper(),
            **extra,
        }

    @app.get("/login", response_class=HTMLResponse)
    def login_page(request: Request):
        return templates.TemplateResponse(request, "login.html", {"error": ""})

    @app.post("/login")
    def login_submit(password: str = Form(...)):
        cfg = store.current()
        if password != cfg.local_password:
            return RedirectResponse("/login", status_code=302)
        resp = RedirectResponse("/", status_code=302)
        resp.set_cookie("fengge", password, httponly=True, samesite="lax")
        return resp

    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request):
        cfg = store.current()
        with session(cfg.sqlite_path) as conn:
            briefings = conn.execute("SELECT * FROM briefings ORDER BY id DESC LIMIT 6").fetchall()
            alerts = conn.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT 8").fetchall()
            pending = conn.execute(
                "SELECT * FROM pending_orders WHERE status IN ('pending_review','modified') ORDER BY id DESC"
            ).fetchall()
            holdings = conn.execute("SELECT * FROM holdings ORDER BY symbol").fetchall()
        return templates.TemplateResponse(
            request,
            "dashboard.html",
            ctx(request, briefings=briefings, alerts=alerts, pending=pending, holdings=holdings),
        )

    @app.get("/briefings", response_class=HTMLResponse)
    def briefings(request: Request):
        cfg = store.current()
        with session(cfg.sqlite_path) as conn:
            rows = conn.execute("SELECT * FROM briefings ORDER BY id DESC LIMIT 80").fetchall()
        return templates.TemplateResponse(request, "briefings.html", ctx(request, rows=rows))

    @app.get("/briefings/{bid}", response_class=HTMLResponse)
    def briefing_detail(request: Request, bid: int):
        cfg = store.current()
        with session(cfg.sqlite_path) as conn:
            row = conn.execute("SELECT * FROM briefings WHERE id = ?", (bid,)).fetchone()
        if row is None:
            return RedirectResponse("/briefings", status_code=302)
        return templates.TemplateResponse(request, "briefing_detail.html", ctx(request, row=row))

    @app.post("/briefings/{bid}/rate")
    def rate_briefing(bid: int, rating: int = Form(...)):
        cfg = store.current()
        rating = max(1, min(5, int(rating)))
        with session(cfg.sqlite_path) as conn:
            conn.execute("UPDATE briefings SET rating = ? WHERE id = ?", (rating, bid))
        return RedirectResponse(f"/briefings/{bid}", status_code=303)

    @app.get("/alerts", response_class=HTMLResponse)
    def alerts(request: Request):
        cfg = store.current()
        with session(cfg.sqlite_path) as conn:
            rows = conn.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT 120").fetchall()
            conn.execute("UPDATE alerts SET read = 1")
        return templates.TemplateResponse(request, "alerts.html", ctx(request, rows=rows))

    @app.get("/orders", response_class=HTMLResponse)
    def orders_page(request: Request):
        cfg = store.current()
        with session(cfg.sqlite_path) as conn:
            rows = conn.execute("SELECT * FROM pending_orders ORDER BY id DESC LIMIT 80").fetchall()
        return templates.TemplateResponse(request, "orders.html", ctx(request, rows=rows))

    @app.post("/orders/{oid}/cancel")
    def order_cancel(oid: int):
        cfg = store.current()
        cancel_pending(store, oid, build_notifier(cfg))
        return RedirectResponse("/orders", status_code=303)

    @app.post("/orders/{oid}/modify")
    def order_modify(oid: int, qty: float = Form(...), limit_price: float = Form(...)):
        cfg = store.current()
        modify_pending(store, oid, qty=qty, limit_price=limit_price, notifier=build_notifier(cfg))
        return RedirectResponse("/orders", status_code=303)

    @app.post("/kill")
    def kill():
        cfg = store.current()
        engage_kill_switch(store, make_ibkr(cfg), build_notifier(cfg))
        return RedirectResponse("/orders", status_code=303)

    @app.post("/unkill")
    def unkill():
        cfg = store.current()
        release_kill_switch(store, build_notifier(cfg))
        return RedirectResponse("/settings", status_code=303)

    @app.get("/trades", response_class=HTMLResponse)
    def trades(request: Request):
        cfg = store.current()
        with session(cfg.sqlite_path) as conn:
            rows = conn.execute("SELECT * FROM trade_log ORDER BY id DESC LIMIT 200").fetchall()
        return templates.TemplateResponse(request, "trades.html", ctx(request, rows=rows))

    @app.get("/settings", response_class=HTMLResponse)
    def settings_page(request: Request, saved: str = ""):
        cfg = store.current()
        tags = cfg.position_tags
        with session(cfg.sqlite_path) as conn:
            holdings = conn.execute("SELECT symbol FROM holdings ORDER BY symbol").fetchall()
        symbols = sorted({*(r["symbol"] for r in holdings), *cfg.watchlist, *cfg.whitelist, *tags.keys()})
        return templates.TemplateResponse(
            request,
            "settings.html",
            ctx(request, symbols=symbols, saved=saved == "1"),
        )

    @app.post("/settings")
    async def settings_save(request: Request):
        form = await request.form()
        whitelist = [s.strip().upper() for s in str(form.get("whitelist") or "").replace(",", "\n").split() if s.strip()]
        watchlist = [s.strip().upper() for s in str(form.get("watchlist") or "").replace(",", "\n").split() if s.strip()]
        tags: dict[str, str] = {}
        for key, value in form.multi_items():
            if key.startswith("tag_") and value in {"长期", "波段"}:
                tags[key[4:].upper()] = str(value)
        mode = str(form.get("trading_mode") or "paper")
        live_confirmed = bool(form.get("live_confirmed")) and mode == "live"
        if mode != "live":
            live_confirmed = False
        store.update(
            {
                "trading_mode": mode,
                "live_confirmed": live_confirmed,
                "single_order_cap_usd": float(form.get("single_order_cap_usd") or 30000),
                "daily_cap_usd": float(form.get("daily_cap_usd") or 60000),
                "review_seconds_stock": int(form.get("review_seconds_stock") or 180),
                "review_seconds_same_day_option": int(form.get("review_seconds_same_day_option") or 60),
                "alert_stock_pct": float(form.get("alert_stock_pct") or 3),
                "alert_etf_pct": float(form.get("alert_etf_pct") or 1.5),
                "whitelist": whitelist,
                "watchlist": watchlist,
                "position_tags": tags,
                "warn_invocations_5h": int(form.get("warn_invocations_5h") or 40),
                "hard_invocations_5h": int(form.get("hard_invocations_5h") or 80),
                "warn_invocations_week": int(form.get("warn_invocations_week") or 200),
                "hard_invocations_week": int(form.get("hard_invocations_week") or 400),
                "notify_channel": str(form.get("notify_channel") or "web"),
                "webhook_url": str(form.get("webhook_url") or ""),
                "email_to": str(form.get("email_to") or ""),
            }
        )
        return RedirectResponse("/settings?saved=1", status_code=303)

    @app.post("/run/{job}")
    def run_job(job: str, force: int = Form(1)):
        dispatch(store, job, force=bool(force), automated=False)
        return RedirectResponse("/briefings", status_code=303)

    return app


app = create_app()


def main() -> None:
    import uvicorn

    cfg = store.current()
    uvicorn.run("fengge.webapp:app", host=cfg.host, port=cfg.port, reload=False)


if __name__ == "__main__":
    main()
