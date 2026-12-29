"""合天 FastAPI 纯 ASGI 鉴权、连接门禁与选择性 GZip 中间件（从 web/app.py 抽离）。"""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.datastructures import Headers
from starlette.middleware.gzip import GZipMiddleware
from starlette.requests import Request as StarletteRequest

from ibkr_engine import features
from ibkr_engine.constants import PANEL_AUTH_TAILSCALE
from ibkr_engine.runtime import Engine
from ibkr_engine.web.auth import (
    check_panel_connection_gate,
    socket_peer_host,
    tailscale_login_from,
)
from ibkr_engine.web.host_guard import foreign_host
from ibkr_engine.web.push import STREAM_PATH

ASSISTANT_PREFIX = "/assistant/v1"
_SSE_NO_GZIP_PATHS = frozenset({STREAM_PATH, "/api/ai/stream"})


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
        if scope["type"] == "websocket":
            await self._websocket(scope, receive, send)
            return
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        from ibkr_engine import prompts

        with prompts.use_data_dir(self.engine.cfg.data_dir):
            await self._dispatch(scope, receive, send)

    async def _websocket(self, scope: dict[str, object], receive: object, send: object) -> None:
        """功能关着就不接；接上以后被关掉的，当作对方断开来收尾。"""
        path = str(scope.get("path") or "")
        if foreign_host(self.engine.cfg, Headers(scope=scope).get("host", "")):
            await receive()
            await send({"type": "websocket.close", "code": 4403, "reason": "host"})
            return
        if features.closed_for("GET", path):
            await receive()
            await send({"type": "websocket.close", "code": 1008, "reason": "feature_off"})
            return

        async def receive_while_on() -> dict[str, object]:
            message = await receive()
            if features.closed_for("GET", path):
                return {"type": "websocket.disconnect", "code": 1008}
            return message

        await self.app(scope, receive_while_on, send)

    async def _dispatch(self, scope: dict[str, object], receive: object, send: object) -> None:
        request = StarletteRequest(scope, receive)
        # 外部助手接口走自己的密钥，隧道域名不在这里管
        if not request.url.path.startswith(ASSISTANT_PREFIX) and foreign_host(self.engine.cfg, request.headers.get("host", "")):
            await HTMLResponse("这个地址不能打开合天", status_code=403)(scope, receive, send)
            return
        denied = panel_gate_response(self.engine, request)
        if denied is not None:
            await denied(scope, receive, send)
            return
        path = request.url.path
        closed = features.closed_for(request.method, path)
        if closed:
            body = features.closed_body(closed)
            page = not path.startswith(("/api/", ASSISTANT_PREFIX))
            blocked = HTMLResponse(body["error"], status_code=403) if page else JSONResponse(body, status_code=403)
            await blocked(scope, receive, send)
            return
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
