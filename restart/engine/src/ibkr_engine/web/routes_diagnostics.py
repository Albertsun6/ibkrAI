"""API 协议契约漂移诊断与安全自愈路由（ADR-0010）。

安全红线：
- 本模块仅执行只读查询与状态/会话级安全自愈（失效旧缓存、重置非纸盘延时态、触发对账重订），
  绝不触碰任何报单、改单或撤单接口。
- 变更端点强制校验 CSRF Token + 同源 + JSON Content-Type，并施加 15 秒冷却防抖与审计日志。
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Callable

from fastapi import FastAPI, Form, Request
from fastapi.responses import JSONResponse, RedirectResponse

from ibkr_engine.auto_updater import AutoUpdater
from ibkr_engine.runtime import Engine
from ibkr_engine.version_info import version_payload
from ibkr_engine.web.http_helpers import guard_panel_write, read_json_dict


def register_diagnostics_routes(
    app: FastAPI,
    engine: Engine,
    *,
    deny_panel_api: Callable[[Request], JSONResponse | None],
    actor_of: Callable[[Request], str],
    ip_of: Callable[[Request], str],
) -> None:
    @app.get("/api/version")
    def api_version(request: Request, limit: int = 8):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        clamped = max(1, min(int(limit or 8), 20))
        return JSONResponse(version_payload(include_changelog=True, limit=clamped))

    def _get_updater() -> AutoUpdater:
        upd = getattr(engine, "auto_updater", None)
        if upd is None:
            upd = AutoUpdater(data_dir=engine.cfg.data_dir)
            engine.auto_updater = upd
        return upd

    @app.get("/api/system/update/status")
    def api_system_update_status(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        return JSONResponse(_get_updater().status())

    @app.put("/api/system/update/settings")
    async def api_system_update_settings(request: Request):
        err = guard_panel_write(
            request,
            engine,
            deny_panel_api,
            strict_csrf=True,
            require_json=True,
            csrf_err_key="error",
            allow_during_upgrade=True,
        )
        if err is not None:
            return err
        body = await read_json_dict(request)
        upd = _get_updater()
        settings = upd.update_settings(body)
        return JSONResponse({"ok": True, "settings": settings})

    @app.post("/api/system/update/check")
    async def api_system_update_check(request: Request):
        err = guard_panel_write(
            request,
            engine,
            deny_panel_api,
            strict_csrf=True,
            require_json=True,
            csrf_err_key="error",
            allow_during_upgrade=True,
        )
        if err is not None:
            return err
        upd = _get_updater()
        res = await asyncio.to_thread(upd.check_for_updates, force=True)
        return JSONResponse(res)

    @app.post("/api/system/update/auto-boot")
    async def api_system_update_auto_boot(request: Request):
        err = guard_panel_write(
            request,
            engine,
            deny_panel_api,
            strict_csrf=True,
            require_json=True,
            csrf_err_key="error",
            allow_during_upgrade=True,
        )
        if err is not None:
            return err
        body = await read_json_dict(request)
        client_busy = bool(body.get("client_busy"))
        upd = _get_updater()
        res = await asyncio.to_thread(
            upd.apply_upgrade,
            engine,
            trigger="auto",
            client_busy=client_busy,
            actor=actor_of(request),
            ip=ip_of(request),
        )
        status_code = int(res.pop("status_code", 200) or 200)
        return JSONResponse(res, status_code=status_code)

    @app.post("/api/system/update/apply")
    async def api_system_update_apply(request: Request):
        err = guard_panel_write(
            request,
            engine,
            deny_panel_api,
            strict_csrf=True,
            require_json=True,
            csrf_err_key="error",
            allow_during_upgrade=True,
        )
        if err is not None:
            return err
        body = await read_json_dict(request)
        expected_sha = str(body.get("expected_sha") or "").strip()
        client_busy = bool(body.get("client_busy"))
        upd = _get_updater()
        res = await asyncio.to_thread(
            upd.apply_upgrade,
            engine,
            trigger="manual",
            expected_sha=expected_sha,
            client_busy=client_busy,
            actor=actor_of(request),
            ip=ip_of(request),
        )
        status_code = int(res.pop("status_code", 200) or 200)
        return JSONResponse(res, status_code=status_code)

    @app.get("/api/diagnostics/api-health")
    def api_diagnostics_health(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        return JSONResponse(engine.api_health.snapshot())

    @app.post("/api/diagnostics/api-health/heal")
    async def api_diagnostics_heal(request: Request):
        err = guard_panel_write(
            request,
            engine,
            deny_panel_api,
            strict_csrf=True,
            require_json=True,
            csrf_err_key="error",
        )
        if err is not None:
            return err
        body = await read_json_dict(request)

        allowed, retry_after = engine.api_health.can_heal()
        if not allowed:
            return JSONResponse(
                {
                    "ok": False,
                    "error": f"自愈冷却中，请 {retry_after:.1f} 秒后再试",
                    "retry_after_sec": retry_after,
                },
                status_code=429,
            )

        actions: list[str] = []
        force_md = bool(body.get("reset_market_data_type"))
        detail = getattr(engine.broker, "detail", None)
        purge_fn = getattr(detail, "purge_stale_contract_caches", None)
        if callable(purge_fn):
            try:
                purged = int(purge_fn() or 0)
                if purged > 0:
                    actions.append(f"清理 {purged} 个过期合约缓存")
            except Exception:
                pass

        if engine.broker.is_connected():
            reset_md = getattr(engine.broker, "reset_delayed_mode", None)
            if callable(reset_md):
                try:
                    if reset_md(force=force_md):
                        actions.append("重置行情通道为实时/冻结(MKT_DATA_FROZEN)")
                    elif engine.api_health.is_globally_unsubscribed_delayed():
                        actions.append("保留延时冻结通道(检测到纸盘/无实时订阅，需显式强制才切换)")
                except Exception:
                    pass
            reconcile = getattr(engine.broker, "reconcile", None)
            if callable(reconcile):
                try:
                    reconcile(force=True)
                    actions.append("触发强制对账与流状态刷新")
                except Exception:
                    pass
        else:
            actions.append("当前未连接 IB Gateway，仅完成本地缓存与状态检查")

        if not actions:
            actions.append("已完成状态核验，无需额外变更")

        actor = actor_of(request)
        ip = ip_of(request)
        entry = engine.api_health.record_heal(actions, actor=actor)
        try:
            engine.store.audit(
                actor,
                "api_health_heal",
                detail=json.dumps({"actions": actions, "force_md": force_md}, ensure_ascii=False, sort_keys=True),
                ip=ip,
            )
        except Exception:
            logging.getLogger("ibkr_engine").warning("记录 api_health_heal 面板审计失败", exc_info=True)
        return JSONResponse(
            {
                "ok": True,
                "healed": True,
                "heal": entry,
                "actions": actions,
                "snapshot": engine.api_health.snapshot(),
            }
        )


def register_core_aux_routes(
    app: FastAPI,
    engine: Engine,
    *,
    news: Any,
    hub: Any,
    release_page_streams: Callable[[str], dict],
    sec_action: Callable[[Request, str], Any],
    actor_of: Callable[[Request], str],
    ip_of: Callable[[Request], str],
) -> None:
    """注册新闻、消息中心、行情释放与引擎暂停/恢复路由（保持原有 CSRF 守卫不变）。"""

    def _notice_key(body: object) -> str | None:
        if not isinstance(body, dict):
            return None
        key = str(body.get("id") or "").strip()
        return key or None

    @app.post("/logout")
    def logout(request: Request):
        """退掉这一页的行情线和新闻缓存。没有登录会话。不下单、不改账户。"""
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=False, allow_during_upgrade=True)
        if sec is not None:
            return sec
        hub.clear_detail()
        lines = release_page_streams("")
        return {"ok": True, "lines": lines}

    @app.get("/api/market-lines")
    def api_market_lines() -> dict[str, object]:
        """页面行情线数量。只读，给内存验收用。"""
        return {"ok": True, **engine.page_market_lines()}

    @app.get("/api/news")
    def api_news(refresh: int = 0):
        """只读新闻列表。合并公开源，按持仓和关注匹配后给出分析字段。"""
        return news.feed(engine, force=bool(int(refresh)))

    @app.get("/api/news/push")
    def api_news_push(refresh: int = 0):
        """重要新闻的短文。只返回 JSON，并写入数据目录。不调用 webhook。"""
        return news.push(engine, force=bool(int(refresh)))

    _news_analyze_inflight: set[str] = set()
    _news_analyze_ts: list[float] = []

    @app.get("/api/news/article")
    def api_news_article(key: str = ""):
        """严格只读：仅按服务端已收录 key 拉取单篇新闻完整正文与译文（拒绝任意外部 URL）。"""
        from ibkr_engine.news.article import resolve_full_article

        res = resolve_full_article(engine, news, key)
        if res is None:
            return JSONResponse({"ok": False, "error": "未找到该新闻条目"}, status_code=404)
        return res

    @app.post("/api/news/analyze")
    async def api_news_analyze(request: Request):
        """按需单条全文深度 AI 归因（面板同源鉴权 + 并发单飞去重 + 每分钟限流 + 工作线程卸载防阻塞事件循环）。"""
        import asyncio as _asyncio
        import time as _time

        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
        if sec is not None:
            return sec
        body = await read_json_dict(request)
        key = str((body or {}).get("key") or "").strip()
        if not key:
            return JSONResponse({"ok": False, "error": "缺少新闻标识"}, status_code=400)
        now = _time.monotonic()
        _news_analyze_ts[:] = [t for t in _news_analyze_ts if now - t < 60.0]
        if len(_news_analyze_ts) >= 20:
            return JSONResponse({"ok": False, "error": "AI 分析请求过于频繁，请稍后再试"}, status_code=429)
        if key in _news_analyze_inflight:
            return JSONResponse({"ok": False, "error": "该条新闻正在分析中"}, status_code=409)
        _news_analyze_inflight.add(key)
        _news_analyze_ts.append(now)

        def _run_sync() -> tuple[int, dict]:
            from ibkr_engine.news.analyze import LlmAnalyzer
            from ibkr_engine.news.article import resolve_full_article
            from ibkr_engine.news.monitor import _content_hash

            art = resolve_full_article(engine, news, key)
            if art is None:
                return 404, {"ok": False, "error": "未找到该新闻条目"}
            mon = getattr(engine, "news_monitor", None)
            item = mon.find_item(key) if (mon is not None and hasattr(mon, "find_item")) else None
            if item is None and hasattr(news, "find_item"):
                item = news.find_item(key)
            if item is None:
                return 404, {"ok": False, "error": "未找到该新闻条目"}
            pre_hash = _content_hash(item)
            analyzer = getattr(mon, "_analyzer", None) if mon is not None else getattr(news, "analyzer", None)
            if not isinstance(analyzer, LlmAnalyzer):
                analyzer = LlmAnalyzer(data_dir=engine.cfg.data_dir)
            analysis = analyzer.analyze_single_item(item, full_text=str(art.get("content_zh") or art.get("content") or ""))
            ai_note = analysis.pop("ai_note", "")
            if mon is not None and hasattr(mon, "apply_item_analysis"):
                mon.apply_item_analysis(key, analysis, expected_hash=pre_hash)
            return 200, {
                "ok": True,
                "key": key,
                "analysis": analysis,
                "ai_note": ai_note,
                "content_zh": art.get("content_zh") or "",
                "full_available": bool(art.get("full_available")),
            }

        try:
            code, payload = await _asyncio.to_thread(_run_sync)
            return JSONResponse(payload, status_code=code)
        finally:
            _news_analyze_inflight.discard(key)

    @app.get("/api/fill-notices")
    def api_fill_notices() -> dict[str, object]:
        return engine.fill_notice_payload()

    @app.post("/api/fill-notices/read")
    async def api_fill_notices_read(request: Request):
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=False)
        if sec is not None:
            return sec
        engine.mark_message_read(_notice_key(await read_json_dict(request)))
        return engine.fill_notice_payload()

    @app.post("/api/fill-notices/clear")
    async def api_fill_notices_clear(request: Request):
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=False)
        if sec is not None:
            return sec
        engine.clear_message(_notice_key(await read_json_dict(request)))
        return engine.fill_notice_payload()

    @app.post("/actions/pause")
    def action_pause(request: Request, csrf_token: str = Form("")):
        sec = sec_action(request, csrf_token)
        if sec is not None:
            return sec
        engine.pause(actor_of(request), ip_of(request))
        return RedirectResponse("/", status_code=303)

    @app.post("/actions/resume")
    def action_resume(request: Request, csrf_token: str = Form("")):
        sec = sec_action(request, csrf_token)
        if sec is not None:
            return sec
        engine.resume(actor_of(request), ip_of(request))
        return RedirectResponse("/", status_code=303)
