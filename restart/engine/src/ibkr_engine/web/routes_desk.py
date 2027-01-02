"""桌面工作台路由模块：个股详情、选股指标/报价/分组、统一表格列配置、自选关注与受控下单票据。"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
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
from ibkr_engine.universe_scanner import load_largecap_universe, merge_universe_with_radar
from ibkr_engine.table_config import (
    DESK_TABLE_PAGES,
    DESK_WORKBENCH_PROFILES,
    desk_tables_path,
    load_desk_tables,
    reset_desk_table,
    save_desk_table,
)
from ibkr_engine.web.http_helpers import guard_panel_write, read_json_dict, require_json_dict
from ibkr_engine.web.pages.lists import LIST_COLUMNS


def _watch_con_id(value: object) -> int:
    if value in (None, ""):
        return 0
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return -1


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
    is_ws_detail_watching: Callable[[str], bool] = lambda _sym: False,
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
        return await require_json_dict(request, err_key="error", err_msg=err_msg, require_dict=require_dict)

    _json_dict_soft = read_json_dict

    @app.delete("/api/stock/watch")
    def api_stock_unwatch(request: Request, symbol: str = "", watch_id: str = ""):
        """离开详情页时取消推送，并退订这只的行情线。带代码只取消这一只；带 watch_id 时忽略晚到的旧视图释放。只读。"""
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=False, allow_during_upgrade=True)
        if sec is not None:
            return sec
        sym = normalize_symbol(symbol)
        if sym:
            hub.clear_detail_if(sym, watch_id=watch_id)
            if not hub.is_detail_watching(sym) and not is_ws_detail_watching(sym):
                lines = release_page_streams(sym)
            else:
                lines = engine.page_market_lines()
        else:
            hub.clear_detail()
            if not is_ws_detail_watching(""):
                lines = release_page_streams("")
            else:
                lines = engine.page_market_lines()
        return {"ok": True, "watching": "", "lines": lines}

    @app.get("/api/stock/{symbol}")
    def api_stock(symbol: str, chart: str = "day", rth: int = 1, watch_id: str = "", full: int = 0, watch: int = 1, chart_req: int = 0, readonly_cache: int = 0, board_chart: str = ""):
        """个股详情页数据（#52 / #81 / #96）。只读。"""
        if int(readonly_cache) != 0:
            from ibkr_engine.tech_analysis import build_readonly_stock_board

            res = build_readonly_stock_board(engine, symbol, board_chart or chart)
            if not res.get("ok"):
                return JSONResponse(res, status_code=400 if "chart" in str(res.get("error") or "") else 404)
            return res
        use_rth = 1 if int(rth) != 0 else 0
        want_full = bool(int(full))
        want_watch = int(watch) != 0
        want_chart_req = int(chart_req) != 0
        sym_norm = normalize_symbol(symbol) or ""
        req_chart = chart
        req_rth = use_rth
        req_full = want_full
        if not want_watch and not want_chart_req and sym_norm:
            cur_watch = None
            if hub.is_detail_watching(sym_norm):
                info_fn = getattr(hub, "detail_watch_info", None)
                cur_watch = info_fn(sym_norm) if callable(info_fn) else None
            if cur_watch:
                req_chart = str(cur_watch.get("chart") or chart)
                req_rth = int(cur_watch.get("use_rth", use_rth))
                req_full = bool(cur_watch.get("full", want_full))
            elif is_ws_detail_watching(sym_norm):
                broker = getattr(engine, "broker", None)
                state_fn = getattr(broker, "detail_state", None)
                st = (state_fn(sym_norm) if callable(state_fn) else None) or {}
                if st.get("chart_view"):
                    req_chart = str(st["chart_view"])
                    if st.get("chart_use_rth") is not None:
                        req_rth = int(st["chart_use_rth"])
                    req_full = req_chart == "day" and want_full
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
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
        if sec is not None:
            return sec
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
        body = await _json_dict_soft(request)
        active = bool(body.get("active"))
        symbols = list(body.get("symbols") or [])
        indices = bool(body.get("indices"))
        is_pure_release = (not active) and (not symbols) and (not indices)
        sec = guard_panel_write(
            request,
            engine,
            strict_csrf=True,
            require_json=False,
            body_token=str(body.get("csrf_token") or ""),
            allow_body_token=True,
            allow_during_upgrade=is_pure_release,
        )
        if sec is not None:
            return sec
        return engine.set_desk_market_data(
            active=active,
            symbols=symbols,
            indices=indices,
            book=str(body.get("book") or ""),
            tab_id=str(body.get("tab_id") or ""),
            from_http=True,
        )

    @app.get("/api/picks/quotes")
    def api_picks_quotes(symbols: str = "") -> dict[str, Any]:
        """选股行和底栏指数的现价。没有实时成交时用日 K 收盘。支持按需附加查询代码以免疫多标签页覆盖。"""
        extra = [s.strip() for s in str(symbols or "").split(",") if s.strip()][:60] if symbols else None
        return engine.desk_quotes(extra_symbols=extra)

    @app.post("/api/row-numbers")
    async def api_row_numbers(request: Request):
        """给页面自己拼出来的列表（关注、筛选器、新闻、日报）发固定编号。keys 从旧到新。"""
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
        if sec is not None:
            return sec
        body, err = await _json_body_or_400(request, require_dict=True)
        if err is not None:
            return err
        from ibkr_engine.row_numbers import PAGE_KINDS, number_page_rows

        kind, keys = str(body.get("kind") or ""), body.get("keys")
        if kind not in PAGE_KINDS or not isinstance(keys, list) or len(keys) > 5000:
            return JSONResponse({"ok": False, "error": "编号请求无效"}, status_code=400)
        keys = [str(k)[:300] for k in keys if k]
        return {"ok": True, "numbers": await asyncio.to_thread(number_page_rows, engine.store, kind, keys)}

    @app.get("/api/picks/metrics")
    def api_picks_metrics() -> dict[str, Any]:
        """选股多维指标（长桥七列 + 大盘高波与交易摩擦指标）。只读本地缓存与内存行情，不报单。缺值是 null。"""
        from ibkr_engine.list_metrics import quote_lasts

        picks = stock_picks.load_stock_picks(engine.cfg.stock_picks_path)
        now_et = engine.clock.now_et()
        try:
            raw_quotes = list(engine.broker.quotes() or [])
        except Exception:
            raw_quotes = []
        lasts = quote_lasts(raw_quotes)
        qfacts = quote_facts_map(raw_quotes, now_et=now_et)
        return build_metrics(
            picks,
            engine.cfg.data_dir,
            lasts=lasts,
            quote_facts=qfacts,
            moment=now_et,
            refresh=True,
            extra_symbols=engine.list_bar_symbols(),
            config_path=engine.cfg.config_path,
        )

    @app.get("/api/picks/screening-config")
    def api_get_screening_config() -> dict[str, Any]:
        """读取大盘高波阈值设置（engine.yaml 基底 + 数据目录 screening_config.json 覆盖）。"""
        return {"ok": True, "config": load_screening_config(engine.cfg.data_dir, engine.cfg.config_path)}

    @app.put("/api/picks/screening-config")
    async def api_put_screening_config(request: Request):
        """保存用户在筛选器页面修改的大盘市值/高波 ADR%/点差/流动性阈值。"""
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
        if sec is not None:
            return sec
        body, err = await _json_body_or_400(request, require_dict=True)
        if err is not None:
            return err
        saved = save_screening_config(engine.cfg.data_dir, body, engine.cfg.config_path)
        return {"ok": True, "config": saved}

    @app.post("/api/picks/screening-config/reset")
    def api_reset_screening_config(request: Request):
        """恢复大盘高波阈值到 engine.yaml 默认配置。"""
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=False)
        if sec is not None:
            return sec
        cfg = reset_screening_config(engine.cfg.data_dir, engine.cfg.config_path)
        return {"ok": True, "config": cfg}

    @app.post("/api/picks/scan")
    def api_manual_picks_scan(request: Request):
        """人工点击「手动扫描」触发：刷新缓存、排队缺失日线（仅网关在线时）、重算全池指标并记录扫描时间。不做后台自动扫描。"""
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=False)
        if sec is not None:
            return sec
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

    _universe_radar_cache: dict[str, Any] = {"doc": None}

    def _universe_payload(radar_override: dict[str, Any] | None = None) -> dict[str, Any]:
        universe_doc = load_largecap_universe(engine.cfg.universe_largecap_path)
        picks = stock_picks.load_stock_picks(engine.cfg.stock_picks_path)
        picks_syms = {
            str(r.get("symbol") or "").upper()
            for r in (picks.get("rows") or [])
            if isinstance(r, dict) and r.get("symbol")
        }
        watch_syms = {
            str(s or "").upper()
            for s in ((engine.watchlist_public() or {}).get("symbols") or [])
            if s
        }
        radar_doc = radar_override if radar_override is not None else _universe_radar_cache.get("doc")
        merged = merge_universe_with_radar(
            universe_doc,
            radar_doc,
            picks_syms=picks_syms,
            watch_syms=watch_syms,
        )
        merged["screening"] = load_screening_config(engine.cfg.data_dir, engine.cfg.config_path)
        merged["connected"] = bool(engine.broker.is_connected())
        return merged

    @app.get("/api/picks/universe")
    def api_picks_universe() -> dict[str, Any]:
        """只读全市场百亿底池（可选叠加上次盘中雷达内存快照）。不连 IB，不排队历史 K 线。"""
        return _universe_payload()

    @app.post("/api/picks/universe-scan")
    def api_picks_universe_scan(request: Request):
        """人工触发 L1 盘中 IBKR Scanner 4 路瞬时雷达并与 L0 内存 Join。离线自动降级只读 L0，不排 detail_feed。"""
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=False)
        if sec is not None:
            return sec
        screening = load_screening_config(engine.cfg.data_dir, engine.cfg.config_path)
        min_mcap_usd = float(screening.get("min_mcap_yi_usd") or 100.0) * 100_000_000.0
        scan_fn = getattr(engine.broker, "scanner_snapshot", None)
        if callable(scan_fn):
            radar = scan_fn(min_mcap_usd=min_mcap_usd)
        else:
            radar = {"ok": False, "status": "disconnected", "hits": {}, "error": "scanner unsupported", "scanned_at": ""}
        if isinstance(radar, dict) and radar.get("ok"):
            _universe_radar_cache["doc"] = radar
            return _universe_payload(radar)
        fallback = dict(radar) if isinstance(radar, dict) else {"ok": False, "status": "disconnected", "hits": {}}
        if fallback.get("status") == "disconnected":
            fallback["status"] = "offline_l0_only"
        return _universe_payload(fallback)

    @app.put("/api/list-columns/{page_id}")
    async def api_put_list_columns(page_id: str, request: Request):
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
        if sec is not None:
            return sec
        if page_id not in CONFIGURABLE_PAGES:
            return JSONResponse({"ok": False, "error": "这个页面不能配置列"}, status_code=404)
        body, err = await _json_body_or_400(request)
        if err is not None:
            return err
        layout = normalize_layout(LIST_COLUMNS[page_id], body)
        save_layout(layout_path(engine.cfg.data_dir), page_id, layout)
        return _column_payload(page_id, layout)

    @app.post("/api/list-columns/{page_id}/reset")
    def api_reset_list_columns(page_id: str, request: Request):
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=False)
        if sec is not None:
            return sec
        if page_id not in CONFIGURABLE_PAGES:
            return JSONResponse({"ok": False, "error": "这个页面不能配置列"}, status_code=404)
        layout = default_layout(LIST_COLUMNS[page_id])
        save_layout(layout_path(engine.cfg.data_dir), page_id, layout)
        return _column_payload(page_id, layout)

    @app.get("/api/desk-tables")
    def api_desk_tables() -> dict[str, Any]:
        """新版桌面端统一表格配置（持仓、选股、订单、筛选器、账本归因）。只读。"""
        return {
            "ok": True,
            "tables": load_desk_tables(desk_tables_path(engine.cfg.data_dir)),
            "profiles": DESK_WORKBENCH_PROFILES,
        }

    @app.put("/api/desk-tables/{page_id}")
    async def api_put_desk_table(page_id: str, request: Request):
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
        if sec is not None:
            return sec
        if page_id not in DESK_TABLE_PAGES:
            return JSONResponse({"ok": False, "error": "不支持的表格页"}, status_code=404)
        body, err = await _json_body_or_400(request)
        if err is not None:
            return err
        saved = save_desk_table(desk_tables_path(engine.cfg.data_dir), page_id, body)
        return {"ok": True, "page": page_id, "config": saved}

    @app.post("/api/desk-tables/{page_id}/reset")
    def api_reset_desk_table(page_id: str, request: Request):
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=False)
        if sec is not None:
            return sec
        if page_id not in DESK_TABLE_PAGES:
            return JSONResponse({"ok": False, "error": "不支持的表格页"}, status_code=404)
        saved = reset_desk_table(desk_tables_path(engine.cfg.data_dir), page_id)
        return {"ok": True, "page": page_id, "config": saved}

    @app.get("/api/watchlist")
    def api_watchlist() -> dict[str, Any]:
        """关注页名单和行情。与选股 watchlist.yaml 无关。"""
        return {"ok": True, "watchlist": engine.watchlist_public()}

    @app.get("/api/watchlist/search")
    def api_watchlist_search(q: str = ""):
        """代码或公司名。只返回 Gateway 核对过的美股正股和 ETF。"""
        result = engine.watchlist_search(q)
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.post("/api/watchlist")
    async def api_watchlist_add(request: Request):
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
        if sec is not None:
            return sec
        body = await _json_dict_soft(request)
        result = await asyncio.to_thread(  # 要等盈透查合约，不占主循环
            engine.watchlist_add,
            str(body.get("symbol") or ""),
            con_id=_watch_con_id(body.get("con_id")),
            sec_type=str(body.get("sec_type") or body.get("secType") or ""),
            auto_pick=bool(body.get("auto_pick")),
        )
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.post("/api/watchlist/remove")
    async def api_watchlist_remove(request: Request):
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
        if sec is not None:
            return sec
        body = await _json_dict_soft(request)
        result = engine.watchlist_remove(str(body.get("symbol") or ""))
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.post("/api/watchlist/reorder")
    async def api_watchlist_reorder(request: Request):
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
        if sec is not None:
            return sec
        body = await _json_dict_soft(request)
        result = engine.watchlist_reorder(list(body.get("symbols") or []))
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.post("/api/watchlist/toggle")
    async def api_watchlist_toggle(request: Request):
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
        if sec is not None:
            return sec
        body = await _json_dict_soft(request)
        result = engine.watchlist_toggle(str(body.get("symbol") or ""))
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.post("/api/watchlist/presence")
    async def api_watchlist_presence(request: Request):
        """打开关注页才订 SMART。离开页面取消只属于关注页的行情。按 tab_id 合并多标签页租约。不订夜盘。"""
        body = await _json_dict_soft(request)
        active = bool(body.get("active"))
        sec = guard_panel_write(
            request,
            engine,
            strict_csrf=True,
            require_json=False,
            body_token=str(body.get("csrf_token") or ""),
            allow_body_token=True,
            allow_during_upgrade=(not active),
        )
        if sec is not None:
            return sec
        return engine.set_watchlist_page_active(
            active,
            tab_id=str(body.get("tab_id") or ""),
            from_http=True,
        )

    @app.get("/api/positions/margin-pct")
    def api_positions_margin_pct(request: Request, symbols: str = ""):
        """持仓正股买卖双边保证金比例（纯只读内存缓存，绝不写入 orderd 队列）。"""
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        from ibkr_engine.trading.margin_rates import get_positions_margin_snapshot

        req_syms = [s.strip() for s in str(symbols or "").split(",") if s.strip()][:500] if symbols else None
        data = get_positions_margin_snapshot(engine, req_syms)
        return JSONResponse(data, headers={"Cache-Control": "no-store"})

    @app.post("/api/positions/margin-pct/refresh")
    async def api_positions_margin_pct_refresh(request: Request):
        """触发当前持仓正股（交集白名单）的后台限流 whatIf 保证金比例探测。"""
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
        if sec is not None:
            return sec
        body, err = await _json_body_or_400(request, require_dict=True)
        if err is not None:
            return err
        raw_syms = body.get("symbols")
        req_syms = [str(s).strip() for s in raw_syms if s][:500] if isinstance(raw_syms, list) else None
        from ibkr_engine.trading.margin_rates import schedule_positions_margin_refresh

        data = await asyncio.to_thread(schedule_positions_margin_refresh, engine, req_syms)
        return JSONResponse(data, headers={"Cache-Control": "no-store"})


