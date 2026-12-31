"""Web 路由层公共请求守卫、JSON 解析与 CSV 下载辅助模块。

职责：收敛 routes_*.py 中重复的面板鉴权 + CSRF/同源校验、安全 JSON 读取与 CSV 响应头构造。
写边界：仅做 HTTP 层校验与编解码，绝不触碰报单提交或业务状态机。
"""

from __future__ import annotations

import csv
import io
import json
import secrets
from typing import Any, Callable

from fastapi import Request
from fastapi.responses import JSONResponse, Response

from ibkr_engine import features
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
    strict_csrf: bool = True,
    require_json: bool = True,
    form_token: str = "",
    body_token: str = "",
    allow_form_token: bool = False,
    allow_body_token: bool = False,
    csrf_err_key: str = "message",
    allow_during_upgrade: bool = False,
) -> JSONResponse | None:
    """统一执行面板连接门禁 + 同源/无条件 CSRF 校验 + 升级排空 503 拦截。

    默认 strict_csrf=True：标准 API 写路由仅接受 X-CSRF-Token 请求头；
    仅原生 HTML 表单 (/actions/*) 可显式开启 allow_form_token=True，
    仅 navigator.sendBeacon 离页卸载路由可显式开启 allow_body_token=True。
    """
    if deny_panel_api is not None:
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
    expected = str(panel_csrf_token(engine) or "").strip()
    eff_form = form_token if allow_form_token else ""
    eff_body = body_token if allow_body_token else ""
    sec = csrf_headers_error(
        request,
        expected_token=expected,
        require_json=require_json,
        form_token=eff_form,
        body_token=eff_body,
        allow_form_token=allow_form_token,
        allow_body_token=allow_body_token,
        strict_csrf=strict_csrf,
        err_key=csrf_err_key,
    )
    if sec is not None:
        return sec
    if strict_csrf and not allow_form_token and not allow_body_token:
        provided = str(request.headers.get("x-csrf-token") or "").strip()
        if not expected or not provided or not secrets.compare_digest(provided.encode("utf-8"), expected.encode("utf-8")):
            payload: dict[str, Any] = {"ok": False, "placed": False, "message": "缺少或无效的 X-CSRF-Token", "error": "缺少或无效的 X-CSRF-Token"}
            if csrf_err_key and csrf_err_key != "message":
                payload[csrf_err_key] = "缺少或无效的 X-CSRF-Token"
            return JSONResponse(payload, status_code=403)
    if not allow_during_upgrade:
        from ibkr_engine.auto_updater import is_upgrade_draining

        if is_upgrade_draining():
            msg = "系统正在平滑升级重启（约 2 秒），请稍候重试"
            return JSONResponse(
                {"ok": False, "upgrading": True, "message": msg, "error": msg},
                status_code=503,
            )
    return None


def strip_owner_columns(csv_text: str) -> str:
    """分账关着时去掉归属列；开着原样返回。"""
    if features.on("owners"):
        return csv_text
    bom = "\ufeff" if csv_text.startswith("\ufeff") else ""
    rows = list(csv.reader(io.StringIO(csv_text.removeprefix(bom))))
    keep = [i for i, name in enumerate(rows[0]) if name not in {"归属", "归属分布", "归属范围"}] if rows else []
    out = io.StringIO()
    out.write(bom)
    csv.writer(out).writerows([[row[i] for i in keep if i < len(row)] for row in rows])
    return out.getvalue()


def csv_attachment_response(csv_text: str, filename: str) -> Response:
    """构造标准 UTF-8 CSV 下载响应。分账关着时不带归属列。"""
    csv_text = strip_owner_columns(csv_text)
    return Response(
        content=csv_text.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
