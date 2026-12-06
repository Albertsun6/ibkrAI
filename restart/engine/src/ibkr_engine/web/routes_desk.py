"""桌面工作台路由模块：个股详情、选股指标/报价/分组、统一表格列配置、自选关注与受控下单票据。"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from ibkr_engine.list_layout import (
    CONFIGURABLE_PAGES,
    default_layout,
    layout_path,
    normalize_layout,
    save_layout,
    visible_columns,
)
from ibkr_engine.list_metrics import build_metrics, clear_metrics_mem_cache, quote_facts_map
from ibkr_engine.picks_manual import add_member, manual_path
from ibkr_engine.picks_volatility import (
    load_screening_config,
    record_manual_scan,
    reset_screening_config,
    save_screening_config,
)
from ibkr_engine.stock_detail import normalize_symbol
from ibkr_engine import stock_picks
from ibkr_engine.table_config import (
    DESK_TABLE_PAGES,
    desk_tables_path,
    load_desk_tables,
    reset_desk_table,
    save_desk_table,
)
from ibkr_engine.web.pages.lists import LIST_COLUMNS


def _watch_con_id(value: object) -> int:
    if value in (None, ""):
        return 0
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return -1


def _ticket_body(payload: dict) -> dict:
    data = dict(payload or {})
    data.pop("confirmed", None)
    return data


def _ticket_confirmed(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def register_desk_routes(
    app: FastAPI,
    engine: Any,
    *,
    hub: Any,
    templates: Jinja2Templates,
    release_page_streams: Callable[[str], dict],
    subscribed_lasts: Callable[[], dict[str, float]],
    column_layouts: Callable[[], dict],
    deny_panel_api: Callable[[Request], Any],
    actor_of: Callable[[Request], str],
    ip_of: Callable[[Request], str],
) -> None:
    def _column_payload(page_id: str, layout: dict) -> dict:
        cols = LIST_COLUMNS[page_id]
        shown = visible_columns(cols, layout)
        return {
            "ok": True,
            "page": page_id,
            "layout": layout,
            "default_layout": default_layout(cols),
            "columns": shown,
        }

    async def _json_body_or_400(request: Request, err_msg: str = "需要 JSON", require_dict: bool = False):
        try:
            body = await request.json()
        except Exception:
            return None, JSONResponse({"ok": False, "error": err_msg}, status_code=400)
        if require_dict and not isinstance(body, dict):
            return None, JSONResponse({"ok": False, "error": err_msg}, status_code=400)
        return (body if isinstance(body, dict) else {}), None

    async def _json_dict_soft(request: Request) -> dict[str, Any]:
        try:
            body = await request.json()
        except Exception:
            return {}
        return body if isinstance(body, dict) else {}

    @app.delete("/api/stock/watch")
    def api_stock_unwatch(symbol: str = "", watch_id: str = ""):
        """离开详情页时取消推送，并退订这只的行情线。带代码只取消这一只；带 watch_id 时忽略晚到的旧视图释放。只读。"""
        sym = normalize_symbol(symbol)
        if sym:
            hub.clear_detail_if(sym, watch_id=watch_id)
            if not hub.is_detail_watching(sym):
                lines = release_page_streams(sym)
            else:
                lines = engine.page_market_lines()
        else:
            hub.clear_detail()
            lines = release_page_streams("")
        return {"ok": True, "watching": "", "lines": lines}

    @app.get("/api/stock/{symbol}")
    def api_stock(symbol: str, chart: str = "day", rth: int = 1, watch_id: str = "", full: int = 0, watch: int = 1):
        """个股详情页数据（#52 / #81 / #96）。只读。"""
        use_rth = 1 if int(rth) != 0 else 0
        want_full = bool(int(full))
        want_watch = int(watch) != 0
        sym_norm = normalize_symbol(symbol) or ""
        req_chart = chart
        req_rth = use_rth
        req_full = want_full
        if not want_watch and sym_norm and hub.is_detail_watching(sym_norm):
            info_fn = getattr(hub, "detail_watch_info", None)
            cur_watch = info_fn(sym_norm) if callable(info_fn) else None
            if cur_watch:
                req_chart = str(cur_watch.get("chart") or chart)
                req_rth = int(cur_watch.get("use_rth", use_rth))
                req_full = bool(cur_watch.get("full", want_full))
        data = engine.stock_detail(symbol, chart=req_chart, use_rth=req_rth, full=req_full)
        if not data.get("ok"):
            return JSONResponse(data, status_code=404)
        if want_watch:
            chart_block = data.get("chart") or {}
            hub.watch_detail(
                data["symbol"],
                chart_block.get("view") or "day",
                chart_block.get("use_rth", use_rth),
                watch_id=watch_id,
                full=want_full,
            )
        return data

    @app.post("/api/picks/groups")
    async def api_picks_group_add(request: Request):
        """搜索点选加进当前分组。写数据目录的 picks_manual.json，不改选股脚本产出，不下单。"""
        body = await _json_dict_soft(request)
        result = add_member(
            manual_path(engine.cfg.data_dir),
            symbol=str(body.get("symbol") or ""),
            name=str(body.get("name") or ""),
            group=str(body.get("group") or ""),
            names_path=engine.cfg.company_names_path,
        )
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.post("/api/picks/presence")
    async def api_picks_presence(request: Request):
        """选股页打开时订可见行的 SMART。离开页面取消只属于选股的线。不下单。"""
        body: dict = {}
        try:
            raw = await request.body()
            if raw:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    body = parsed
        except Exception:
            body = {}
        return engine.set_desk_market_data(
            active=bool(body.get("active")),
            symbols=list(body.get("symbols") or []),
            indices=bool(body.get("indices")),
            book=str(body.get("book") or ""),
        )

    @app.get("/api/picks/quotes")
    def api_picks_quotes():
        """选股行和底栏指数的现价。没有实时成交时用日 K 收盘。"""
        return engine.desk_quotes()

    @app.get("/api/picks/metrics")
    def api_picks_metrics():
        """选股多维指标（长桥七列 + 大盘高波与交易摩擦指标）。只读本地缓存与内存行情，不报单。缺值是 null。"""
        picks = stock_picks.load_stock_picks(engine.cfg.stock_picks_path)
        try:
            qfacts = quote_facts_map(engine.broker.quotes())
        except Exception:
            qfacts = {}
        return build_metrics(
            picks,
            engine.cfg.data_dir,
            lasts=subscribed_lasts(),
            quote_facts=qfacts,
            moment=engine.clock.now_et(),
            refresh=True,
            extra_symbols=engine.list_bar_symbols(),
            config_path=engine.cfg.config_path,
        )

    @app.get("/api/picks/screening-config")
    def api_get_screening_config():
        """读取大盘高波阈值设置（engine.yaml 基底 + 数据目录 screening_config.json 覆盖）。"""
        return {"ok": True, "config": load_screening_config(engine.cfg.data_dir, engine.cfg.config_path)}

    @app.put("/api/picks/screening-config")
    async def api_put_screening_config(request: Request):
        """保存用户在筛选器页面修改的大盘市值/高波 ADR%/点差/流动性阈值。"""
        body, err = await _json_body_or_400(request, require_dict=True)
        if err is not None:
            return err
        saved = save_screening_config(engine.cfg.data_dir, body, engine.cfg.config_path)
        return {"ok": True, "config": saved}

    @app.post("/api/picks/screening-config/reset")
    def api_reset_screening_config():
        """恢复大盘高波阈值到 engine.yaml 默认配置。"""
        cfg = reset_screening_config(engine.cfg.data_dir, engine.cfg.config_path)
        return {"ok": True, "config": cfg}

    @app.post("/api/picks/scan")
    def api_manual_picks_scan():
        """人工点击「手动扫描」触发：刷新缓存、排队缺失日线（仅网关在线时）、重算全池指标并记录扫描时间。不做后台自动扫描。"""
        stock_picks._PICKS_CACHE.clear()
        clear_metrics_mem_cache()
        picks = stock_picks.load_stock_picks(engine.cfg.stock_picks_path)
        extra_syms = engine.list_bar_symbols()
        detail = getattr(engine.broker, "detail", None)
        queue_fn = getattr(detail, "queue_daily_bars", None)
        queue_iv_fn = getattr(detail, "queue_iv_bars", None)
        if picks.get("ok") and (callable(queue_fn) or callable(queue_iv_fn)):
            all_syms = [r["symbol"] for r in (picks.get("rows") or []) if isinstance(r, dict) and r.get("symbol")]
            all_syms += [s for s in extra_syms if s not in all_syms]
            if callable(queue_fn):
                try:
                    queue_fn(all_syms)
                except Exception:
                    pass
            if callable(queue_iv_fn):
                try:
                    queue_iv_fn(all_syms)
                except Exception:
                    pass
        now_et = engine.clock.now_et()
        scanned_at = now_et.strftime("%Y-%m-%d %H:%M ET")
        record_manual_scan(engine.cfg.data_dir, scanned_at, engine.cfg.config_path)
        try:
            qfacts = quote_facts_map(engine.broker.quotes())
        except Exception:
            qfacts = {}
        body = build_metrics(
            picks,
            engine.cfg.data_dir,
            lasts=subscribed_lasts(),
            quote_facts=qfacts,
            moment=now_et,
            refresh=True,
            extra_symbols=extra_syms,
            config_path=engine.cfg.config_path,
        )
        body["scanned_at"] = scanned_at
        return body

    @app.get("/api/list-columns")
    def api_list_columns():
        """三页列配置。打开面板就能改，不看登录。"""
        stored = column_layouts()
        pages = {}
        for page_id in CONFIGURABLE_PAGES:
            layout = normalize_layout(LIST_COLUMNS[page_id], stored.get(page_id))
            pages[page_id] = _column_payload(page_id, layout)
        return {"ok": True, "pages": pages}

    @app.put("/api/list-columns/{page_id}")
    async def api_put_list_columns(page_id: str, request: Request):
        if page_id not in CONFIGURABLE_PAGES:
            return JSONResponse({"ok": False, "error": "这个页面不能配置列"}, status_code=404)
        body, err = await _json_body_or_400(request)
        if err is not None:
            return err
        layout = normalize_layout(LIST_COLUMNS[page_id], body)
        save_layout(layout_path(engine.cfg.data_dir), page_id, layout)
        return _column_payload(page_id, layout)

    @app.post("/api/list-columns/{page_id}/reset")
    def api_reset_list_columns(page_id: str):
        if page_id not in CONFIGURABLE_PAGES:
            return JSONResponse({"ok": False, "error": "这个页面不能配置列"}, status_code=404)
        layout = default_layout(LIST_COLUMNS[page_id])
        save_layout(layout_path(engine.cfg.data_dir), page_id, layout)
        return _column_payload(page_id, layout)

    @app.get("/api/desk-tables")
    def api_desk_tables():
        """新版桌面端统一表格配置（持仓、选股、挂单、下单、筛选器、账本归因）。只读。"""
        return {"ok": True, "tables": load_desk_tables(desk_tables_path(engine.cfg.data_dir))}

    @app.put("/api/desk-tables/{page_id}")
    async def api_put_desk_table(page_id: str, request: Request):
        if page_id not in DESK_TABLE_PAGES:
            return JSONResponse({"ok": False, "error": "不支持的表格页"}, status_code=404)
        body, err = await _json_body_or_400(request)
        if err is not None:
            return err
        saved = save_desk_table(desk_tables_path(engine.cfg.data_dir), page_id, body)
        return {"ok": True, "page": page_id, "config": saved}

    @app.post("/api/desk-tables/{page_id}/reset")
    def api_reset_desk_table(page_id: str):
        if page_id not in DESK_TABLE_PAGES:
            return JSONResponse({"ok": False, "error": "不支持的表格页"}, status_code=404)
        saved = reset_desk_table(desk_tables_path(engine.cfg.data_dir), page_id)
        return {"ok": True, "page": page_id, "config": saved}

    @app.get("/api/watchlist")
    def api_watchlist():
        """关注页名单和行情。与选股 watchlist.yaml 无关。"""
        return {"ok": True, "watchlist": engine.watchlist_public()}

    @app.get("/api/watchlist/search")
    def api_watchlist_search(q: str = ""):
        """代码或公司名。只返回 Gateway 核对过的美股正股和 ETF。"""
        result = engine.watchlist_search(q)
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.post("/api/watchlist")
    async def api_watchlist_add(request: Request):
        body = await _json_dict_soft(request)
        result = engine.watchlist_add(
            str(body.get("symbol") or ""),
            con_id=_watch_con_id(body.get("con_id")),
            sec_type=str(body.get("sec_type") or body.get("secType") or ""),
        )
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.post("/api/watchlist/remove")
    async def api_watchlist_remove(request: Request):
        body = await _json_dict_soft(request)
        result = engine.watchlist_remove(str(body.get("symbol") or ""))
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.delete("/api/watchlist/{symbol}")
    def api_watchlist_delete(symbol: str):
        result = engine.watchlist_remove(symbol)
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.post("/api/watchlist/reorder")
    async def api_watchlist_reorder(request: Request):
        body = await _json_dict_soft(request)
        result = engine.watchlist_reorder(list(body.get("symbols") or []))
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.post("/api/watchlist/toggle")
    async def api_watchlist_toggle(request: Request):
        body = await _json_dict_soft(request)
        result = engine.watchlist_toggle(str(body.get("symbol") or ""))
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.post("/api/watchlist/presence")
    async def api_watchlist_presence(request: Request):
        """打开关注页才订 SMART。离开页面取消只属于关注页的行情。不订夜盘。"""
        body = await _json_dict_soft(request)
        return engine.set_watchlist_page_active(bool(body.get("active")))

    @app.post("/api/watchlist/draft")
    async def api_watchlist_draft(request: Request):
        """只生成待确认草稿。不在这里确认，也不向 IB 报单。"""
        body, err = await _json_body_or_400(request, require_dict=True)
        if err is not None:
            return err
        result = engine.create_watchlist_draft(body)
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.get("/order-ticket", response_class=HTMLResponse)
    def order_ticket_page(request: Request, symbol: str = ""):
        from ibkr_engine.order_ticket import clean_symbol

        return templates.TemplateResponse(
            request,
            "order_ticket.html",
            {"request": request, "symbol": clean_symbol(symbol)},
        )

    @app.get("/api/order-ticket/status")
    def api_order_ticket_status(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        return engine.order_ticket_status()

    @app.get("/api/order-ticket/context")
    def api_order_ticket_context(
        request: Request,
        symbol: str = "",
        sec_type: str = "STK",
        expiry: str = "",
        strike: float = 0.0,
        right: str = "",
        con_id: int = 0,
    ):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        return engine.order_ticket_context(
            symbol,
            sec_type=sec_type,
            expiry=expiry,
            strike=strike,
            right=right,
            con_id=con_id,
        )

    def _require_order_mutation_security(request: Request, *, require_json: bool = True) -> JSONResponse | None:
        from ibkr_engine.order_preview import csrf_headers_error, panel_csrf_token

        return csrf_headers_error(
            request,
            expected_token=panel_csrf_token(engine),
            require_json=require_json,
        )

    @app.get("/api/order-ticket/preview-record/{preview_id}")
    def api_order_ticket_preview_record(preview_id: str, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        rec = engine.order_preview_public(preview_id)
        if rec is None:
            return JSONResponse({"ok": False, "message": "预览不存在或已过期"}, status_code=404)
        return rec

    @app.post("/api/order-ticket/preview-record/{preview_id}/dismiss")
    def api_order_ticket_preview_dismiss(preview_id: str, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _require_order_mutation_security(request, require_json=True)
        if sec is not None:
            return sec
        return {"ok": True, "dismissed": bool(engine.dismiss_order_preview(preview_id))}

    @app.post("/api/order-ticket/preview")
    async def api_order_ticket_preview(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        try:
            payload = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "placed": False, "message": "JSON 无效"}, status_code=400)
        if not isinstance(payload, dict):
            return JSONResponse({"ok": False, "placed": False, "message": "JSON 无效"}, status_code=400)
        return engine.order_ticket_preview(_ticket_body(payload))

    @app.post("/api/order-ticket/commit")
    async def api_order_ticket_commit(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _require_order_mutation_security(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "placed": False, "message": "JSON 无效"}, status_code=400)
        if not isinstance(payload, dict):
            return JSONResponse({"ok": False, "placed": False, "message": "JSON 无效"}, status_code=400)
        out = engine.order_ticket_commit(
            _ticket_body(payload),
            actor=actor_of(request),
            confirmed=_ticket_confirmed(payload.get("confirmed")),
            ack_over_limit=_ticket_confirmed(payload.get("ack_over_limit")),
            ack_warnings=_ticket_confirmed(payload.get("ack_warnings")),
            client_nonce=str(payload.get("client_nonce") or "").strip(),
            preview_id=str(payload.get("preview_id") or "").strip(),
            ai_initiated=_ticket_confirmed(payload.get("ai_initiated")),
        )
        status = int(out.pop("status_code", 200) or 200)
        return JSONResponse(out, status_code=status) if status != 200 else out

    @app.post("/api/order-ticket/whatif")
    async def api_order_ticket_whatif(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        try:
            payload = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "margin": "拿不到", "warnings": [], "message": "JSON 无效"}, status_code=400)
        if not isinstance(payload, dict):
            return JSONResponse({"ok": False, "margin": "拿不到", "warnings": [], "message": "JSON 无效"}, status_code=400)
        return await asyncio.to_thread(engine.order_ticket_whatif, _ticket_body(payload), actor=actor_of(request))

    @app.get("/api/options/chain")
    def api_options_chain(
        request: Request,
        symbol: str = "",
        expiry: str = "",
        center_strike: float = 0.0,
        owner: str = "",
        takeover: bool = True,
        strict_expiry: bool = False,
    ):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        return engine.option_chain_view(
            symbol,
            expiry=expiry,
            center_strike=center_strike,
            owner=owner,
            takeover=takeover,
            strict_expiry=strict_expiry,
        )

    @app.post("/api/options/chain/release")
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
        return engine.release_option_chain(owner=owner_val)

    @app.get("/api/orders/history")
    def api_orders_history(
        request: Request,
        perm_id: int = 0,
        ib_order_id: int = 0,
        draft_id: str = "",
        symbol: str = "",
    ):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        return engine.order_history(
            perm_id=perm_id,
            ib_order_id=ib_order_id,
            draft_id=draft_id,
            symbol=symbol,
        )

    @app.get("/api/orders/archive")
    def api_orders_archive(request: Request, symbol: str = "", status: str = "", limit: int = 80):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        return engine.orders_archive(symbol=symbol, status=status, limit=limit)

    @app.get("/api/orders/global-cancel-token")
    def api_global_cancel_token(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        return {"ok": True, "token": engine.issue_global_cancel_token()}

    @app.post("/api/orders/global-cancel")
    async def api_global_cancel(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _require_order_mutation_security(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        token = str((payload or {}).get("token") or "") if isinstance(payload, dict) else ""
        return engine.confirm_global_cancel(token, actor=actor_of(request), channel="panel")

    @app.post("/api/voice-order/parse")
    async def api_voice_order_parse(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        try:
            payload = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "message": "JSON 无效"}, status_code=400)
        if not isinstance(payload, dict):
            return JSONResponse({"ok": False, "message": "JSON 无效"}, status_code=400)
        text = str(payload.get("text") or "").strip()
        sym = str(payload.get("symbol") or "").strip().upper()
        return engine.parse_voice_order_ticket(text, default_symbol=sym)

    @app.post("/api/voice-order/transcribe")
    async def api_voice_order_transcribe(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        from ibkr_engine.voice_order.transcribe import transcribe_audio

        audio_bytes = await request.body()
        content_type = str(request.headers.get("content-type") or "audio/webm")
        return transcribe_audio(audio_bytes, content_type=content_type)

    @app.post("/api/order-ticket/draft/{draft_id}/confirm")
    async def api_order_ticket_draft_confirm(draft_id: str, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _require_order_mutation_security(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict) or not _ticket_confirmed(payload.get("confirmed")):
            return JSONResponse({"ok": False, "message": "需要二次确认"}, status_code=400)
        token = str(payload.get("confirm_token") or "").strip()
        if not token:
            return JSONResponse({"ok": False, "message": "缺少一次性确认令牌"}, status_code=400)
        credential = {
            "draft_id": draft_id,
            "channel": "panel",
            "confirmed_at": engine.clock.now_utc().isoformat(),
            "actor": actor_of(request),
            "utterance": "",
            "confirm_token": token,
            "ack_over_limit": "1" if _ticket_confirmed(payload.get("ack_over_limit")) else "0",
        }
        return engine.confirm_and_submit(
            draft_id,
            credential,
            ack_warnings=_ticket_confirmed(payload.get("ack_warnings")),
        )

    @app.post("/api/order-ticket/draft/{draft_id}/veto")
    async def api_order_ticket_draft_veto(draft_id: str, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        actor = actor_of(request)
        try:
            engine.veto(draft_id, actor, ip_of(request))
            return {"ok": True, "message": "已撤销草稿"}
        except Exception as exc:
            engine.store.audit(actor, "veto_fail", detail=f"{draft_id}:{exc}", ip=ip_of(request))
            return JSONResponse({"ok": False, "message": str(exc)}, status_code=400)

    @app.post("/api/order-ticket/order/{draft_id}/cancel")
    async def api_order_ticket_order_cancel(draft_id: str, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _require_order_mutation_security(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict) or not _ticket_confirmed(payload.get("confirmed")):
            return JSONResponse({"ok": False, "message": "撤单需要二次确认"}, status_code=400)
        token = str(payload.get("confirm_token") or "").strip()
        if not token:
            return JSONResponse({"ok": False, "message": "缺少一次性确认令牌"}, status_code=400)
        credential = {
            "draft_id": draft_id,
            "channel": "panel",
            "confirmed_at": engine.clock.now_utc().isoformat(),
            "actor": actor_of(request),
            "utterance": "",
            "confirm_token": token,
        }
        return engine.confirm_cancel(draft_id, credential)

    @app.post("/api/order-ticket/order/{draft_id}/amend")
    async def api_order_ticket_order_amend(draft_id: str, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _require_order_mutation_security(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict) or not _ticket_confirmed(payload.get("confirmed")):
            return JSONResponse({"ok": False, "message": "改价需要二次确认"}, status_code=400)
        token = str(payload.get("confirm_token") or "").strip()
        if not token:
            return JSONResponse({"ok": False, "message": "缺少一次性确认令牌"}, status_code=400)
        try:
            price = float(payload.get("limit_price") or 0)
        except (TypeError, ValueError):
            price = 0.0
        raw_stop = payload.get("stop_price")
        stop_price = None
        if raw_stop not in (None, ""):
            try:
                stop_price = float(raw_stop)
            except (TypeError, ValueError):
                stop_price = None
        credential = {
            "draft_id": draft_id,
            "order_id": str(payload.get("order_id") or ""),
            "channel": "panel",
            "confirmed_at": engine.clock.now_utc().isoformat(),
            "actor": actor_of(request),
            "utterance": "",
            "confirm_token": token,
        }
        return engine.confirm_amend(draft_id, credential, price, stop_price=stop_price)
