"""API 协议契约漂移诊断与安全自愈路由（ADR-0010）。

安全红线：
- 本模块仅执行只读查询与状态/会话级安全自愈（失效旧缓存、重置非纸盘延时态、触发对账重订），
  绝不触碰任何报单、改单或撤单接口。
- 变更端点强制校验 CSRF Token + 同源 + JSON Content-Type，并施加 15 秒冷却防抖与审计日志。
"""

from __future__ import annotations

import secrets
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ibkr_engine.order_preview import csrf_headers_error, panel_csrf_token
from ibkr_engine.runtime import Engine


def register_diagnostics_routes(
    app: FastAPI,
    engine: Engine,
    *,
    deny_panel_api: Callable[[Request], JSONResponse | None],
    actor_of: Callable[[Request], str],
    ip_of: Callable[[Request], str],
) -> None:
    @app.get("/api/diagnostics/api-health")
    def api_diagnostics_health(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        return JSONResponse(engine.api_health.snapshot())

    @app.post("/api/diagnostics/api-health/heal")
    async def api_diagnostics_heal(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        expected = str(panel_csrf_token(engine) or "").strip()
        csrf_err = csrf_headers_error(request, expected_token=expected, require_json=True)
        if csrf_err is not None:
            return csrf_err
        provided = str(request.headers.get("x-csrf-token") or "").strip()
        if not expected or not provided or not secrets.compare_digest(provided, expected):
            return JSONResponse({"ok": False, "error": "缺少或无效的 X-CSRF-Token"}, status_code=403)
        try:
            body: dict[str, Any] = await request.json()
            if not isinstance(body, dict):
                body = {}
        except Exception:
            body = {}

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
                detail={"actions": actions, "force_md": force_md, "ip": ip},
            )
        except Exception:
            pass
        return JSONResponse(
            {
                "ok": True,
                "healed": True,
                "heal": entry,
                "actions": actions,
                "snapshot": engine.api_health.snapshot(),
            }
        )
