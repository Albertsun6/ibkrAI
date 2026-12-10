"""Web 路由层公共请求守卫、JSON 解析与 CSV 下载辅助模块。

职责：收敛 routes_*.py 中重复的面板鉴权 + CSRF/同源校验、安全 JSON 读取与 CSV 响应头构造。
写边界：仅做 HTTP 层校验与编解码，绝不触碰报单提交或业务状态机。
"""

from __future__ import annotations

import json
import secrets
from typing import Any, Callable

from fastapi import Request
from fastapi.responses import JSONResponse, Response

from ibkr_engine.order_preview import csrf_headers_error, panel_csrf_token


async def read_json_dict(request: Request) -> dict[str, Any]:
    """软读取 UTF-8 JSON 字典；空体、解码/解析失败或非 dict 返回 {}，透传断连异常。"""
    raw = await request.body()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


async def require_json_dict(
    request: Request,
    *,
    err_key: str = "error",
    err_msg: str = "JSON 无效",
    require_dict: bool = True,
) -> tuple[dict[str, Any] | None, JSONResponse | None]:
    """严格解析 UTF-8 JSON；失败时返回 400 JSONResponse，透传断连异常。"""
    raw = await request.body()
    if not raw:
        return None, JSONResponse({"ok": False, err_key: err_msg}, status_code=400)
    try:
        body = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return None, JSONResponse({"ok": False, err_key: err_msg}, status_code=400)
    if require_dict and not isinstance(body, dict):
        return None, JSONResponse({"ok": False, err_key: err_msg}, status_code=400)
    return (body if isinstance(body, dict) else {}), None


def guard_panel_write(
    request: Request,
    engine: Any,
    deny_panel_api: Callable[[Request], Any] | None = None,
    *,
    strict_csrf: bool = False,
    require_json: bool = True,
    form_token: str = "",
    body_token: str = "",
    csrf_err_key: str = "message",
    allow_during_upgrade: bool = False,
) -> JSONResponse | None:
    """统一执行面板连接门禁 + 同源/CSRF 校验 + 升级排空 503 拦截；strict_csrf=True 时无条件强制校验 X-CSRF-Token。"""
    if deny_panel_api is not None:
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
    expected = str(panel_csrf_token(engine) or "").strip()
    sec = csrf_headers_error(
        request,
        expected_token=expected,
        require_json=require_json,
        form_token=form_token,
        body_token=body_token,
    )
    if sec is not None:
        return sec
    if strict_csrf:
        provided = str(request.headers.get("x-csrf-token") or "").strip()
        if not expected or not provided or not secrets.compare_digest(provided, expected):
            return JSONResponse(
                {"ok": False, csrf_err_key: "缺少或无效的 X-CSRF-Token"},
                status_code=403,
            )
    if not allow_during_upgrade:
        from ibkr_engine.auto_updater import is_upgrade_draining

        if is_upgrade_draining():
            msg = "系统正在平滑升级重启（约 2 秒），请稍候重试"
            return JSONResponse(
                {"ok": False, "upgrading": True, "message": msg, "error": msg},
                status_code=503,
            )
    return None


def csv_attachment_response(csv_text: str, filename: str) -> Response:
    """构造标准 UTF-8 CSV 下载响应。"""
    return Response(
        content=csv_text.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
