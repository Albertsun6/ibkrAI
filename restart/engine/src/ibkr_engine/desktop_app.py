"""Mac 桌面入口。引擎与设置共用一个仅绑定本机的端口。"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import errno
import fcntl
import hashlib
import json
import logging
import os
import re
import secrets
import socket
import sqlite3
import subprocess
import shutil
import time
import webbrowser
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from starlette.background import BackgroundTask
from starlette.datastructures import Headers
from starlette.requests import HTTPConnection

from ibkr_engine.atomic_json import atomic_write_json
from ibkr_engine.config import ENGINE_ROOT, load_config
from ibkr_engine.desktop_cloud import CloudClient
from ibkr_engine.desktop_state import DesktopState
from ibkr_engine.desktop_tws import DesktopAccountBroker, OfflinePaperBroker, discover_account
from ibkr_engine.gemini_live import set_desktop_gemini_authorization
from ibkr_engine.runtime import Engine
from ibkr_engine.web.app import TEMPLATES, create_app
from ibkr_engine.web.push import SNAPSHOT_PATH, STREAM_PATH
from ibkr_engine.web.ws_panel import WS_PANEL_PATH

PORT = 8788
COOKIE = "hetian_desktop"
LOG = logging.getLogger(__name__)


def desktop_environment() -> None:
    # GUI 与旧命令行部署可能在同一台 Mac 上运行，各自使用明确的配置来源。
    for name in tuple(os.environ):
        if name.startswith(("IBKR_ENGINE_", "IBKR_AI_RUN_", "IBKR_LOCAL_")) or name in {"GEMINI_API_KEY", "GOOGLE_API_KEY"}:
            os.environ.pop(name)
    os.environ.update(IBKR_ENGINE_DESKTOP="1", IBKR_ENGINE_ACCOUNT_MODE="paper",
                      IBKR_ENGINE_IB_TERMINAL="tws", IBKR_ENGINE_PANEL_AUTH="token",
                      IBKR_ENGINE_LOAD_DOTENV="0", IBKR_ENGINE_TRADING_ENABLED="0")


def ticket_path(root: Path, token: str) -> Path:
    return root / "tickets" / hashlib.sha256(token.encode()).hexdigest()


def issue_ticket(root: Path) -> str:
    token = secrets.token_urlsafe(32)
    path = ticket_path(root, token)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    for old in path.parent.glob("[0-9a-f]" * 64):
        with contextlib.suppress(FileNotFoundError):
            if old.stat().st_mtime < time.time() - 120:
                old.unlink()
    path.touch(mode=0o600, exist_ok=False)
    return token


def use_ticket(root: Path, token: str) -> bool:
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        return False
    path = ticket_path(root, token)
    try:
        fresh = time.time() - path.stat().st_mtime < 120
        path.unlink()
        return fresh
    except FileNotFoundError:
        return False


def _mcp_read(path: str) -> bool:
    return path in {"/api/snapshot", "/api/ledger", "/api/options/chain", "/api/news", "/api/order-ticket/context"} or bool(
        re.fullmatch(r"/api/stock/[A-Za-z0-9.%_-]+", path)
    )


class LocalSession:
    def __init__(self, app, *, authority, secret, broker, state, view):
        self.app, self.authority, self.secret, self.broker = app, authority, secret, broker
        self.state, self.view = state, view

    async def __call__(self, scope, receive, send):
        if scope["type"] not in {"http", "websocket"}:
            return await self.app(scope, receive, send)
        conn = HTTPConnection(scope)
        headers = Headers(scope=scope)
        method, path = scope.get("method", "GET"), scope["path"]
        origin = "http://" + self.authority
        peer = (scope.get("client") or ("", 0))[0]
        local = peer in {"127.0.0.1", "::1", "testclient"} and headers.get("host") == self.authority
        source = headers.get("origin")
        ws = scope["type"] == "websocket"
        valid_source = source == origin if ws else source in {None, origin}
        if headers.get("sec-fetch-site") == "cross-site":
            valid_source = False
        session = secrets.compare_digest(conn.cookies.get(COOKIE, "").encode(), self.secret.encode())
        onboarding = path in {"/desktop/open", "/desktop/enter"} and not ws
        managed_write = path.startswith("/desktop/") and method not in {"HEAD", "GET"}
        if managed_write:
            valid_source = valid_source and source == origin and headers.get("x-hetian-settings") == "1"
        # 本机辅助进程使用原有短期轮次令牌，公开的 helper 能力保持最小。
        helper = (not ws and source is None and ((path == "/api/ai/act" and method == "POST") or
                  (method == "GET" and _mcp_read(path))) and
                  self.broker.verify_run(headers.get("x-ai-run-id", ""), headers.get("x-ai-run-token", "")))
        if local and valid_source and (session or onboarding or helper):
            def refusal(text, status):
                return JSONResponse({"detail": text, "error": text}, status_code=status)

            requested_view = conn.query_params.get("hetian_view")
            if ws and path == WS_PANEL_PATH and requested_view != self.view:
                return await send({"type": "websocket.close", "code": 4403})
            if (method == "GET" and path in {STREAM_PATH, SNAPSHOT_PATH}
                    and requested_view is not None and requested_view != self.view):
                return await refusal("资料已切换，请刷新页面后再查看。", 409)(scope, receive, send)
            ephemeral = path in {"/api/picks/presence", "/api/watchlist/presence", "/api/options/chain/release"}
            if not ws and method not in {"GET", "HEAD", "OPTIONS"} and not (onboarding or helper or ephemeral):
                view = headers.get("x-hetian-view") or conn.query_params.get("hetian_view")
                if view != self.view:
                    return await refusal("资料已切换，请刷新页面后再操作。", 409)(scope, receive, send)
                if (not self.state.profile_id or self.state.recovery_problem) and not path.startswith("/desktop/"):
                    return await refusal("请先在本机设置绑定券商账户，或恢复已有资料。", 409)(scope, receive, send)
            if (self.state.restart or getattr(self.state, "quit", False)) and not path.startswith("/desktop/"):
                if ws:
                    return await send({"type": "websocket.close", "code": 1012})
                return await JSONResponse({"error": "当前资料正在切换，请稍后刷新面板。"}, status_code=503)(scope, receive, send)

            async def protect_page(event):
                if event["type"] == "http.response.start":
                    event = dict(event)
                    event["headers"] = list(event["headers"]) + [(b"x-frame-options", b"DENY"),
                                                                (b"referrer-policy", b"no-referrer")]
                await send(event)
            return await self.app(scope, receive, protect_page)
        if ws:
            return await send({"type": "websocket.close", "code": 4403})
        response = HTMLResponse("请从本机双击打开合天，以建立受保护的面板会话。", status_code=403,
                                headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
        return await response(scope, receive, send)


def _runtime(state: DesktopState):
    directory = state.runtime_directory()
    mode, terminal = state.mode, state.terminal
    if mode not in {"paper", "live"} or terminal not in {"tws", "ibgateway"}:
        raise ValueError("未知的账户模式或终端")
    os.environ.update(IBKR_ENGINE_ACCOUNT_MODE=mode, IBKR_ENGINE_IB_TERMINAL=terminal,
                      IBKR_ENGINE_IB_CLIENT_ID=str(state.profile.get("client_id", 71)),
                      IBKR_ENGINE_MASTER_CLIENT_ID=str(state.profile.get("client_id", 71)),
                      IBKR_ENGINE_IB_PORT=str(state.settings.get("port", 7497)),
                      IBKR_ENGINE_WATCHLIST_PANEL=str(directory / "watchlist_panel.json"),
                      IBKR_ENGINE_ASSISTANT_TOKEN=state.assistant,
                      IBKR_ENGINE_TRADING_ENABLED="0")
    try:
        gemini = state.get_key("gemini") if state.settings.get("cloud_ai") else ""
    except ValueError:
        gemini = ""
        state.error = "Gemini 凭据暂不可读。请解锁登录钥匙串后重开，本地面板仍可使用。"
    set_desktop_gemini_authorization(gemini)
    cfg = load_config(ENGINE_ROOT / "config" / f"desktop-{mode}.yaml", data_dir=directory, load_dotenv=False)
    cfg.require_tokens()
    online = bool(state.settings.get("online") and state.profile_id and not state.recovery_problem)
    broker = DesktopAccountBroker(cfg, state.profile_id) if online else OfflinePaperBroker(cfg)
    engine = Engine.from_config(cfg, broker=broker)
    state.initialize_ledger()
    state.trade_this_session = False
    if online:
        def on_trading_change(allowed: bool):
            state.trade_this_session = allowed
            os.environ["IBKR_ENGINE_TRADING_ENABLED"] = "1" if allowed else "0"
            engine.cfg = replace(engine.cfg, trading_enabled=allowed)
        broker.on_trading_change = on_trading_change
    if state.profile.get("first_open") and not state.recovery_problem:
        state.profile["first_open"] = False
        state.save()
    panel = create_app(engine)
    return engine, broker, panel


def _open_page() -> str:
    return """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="referrer" content="no-referrer">
<title>打开合天</title><p id="status">正在打开合天…</p><script>
const t=location.hash.slice(1);history.replaceState(null,'','/desktop/open');
fetch('/desktop/enter',{method:'POST',headers:{'Content-Type':'application/json','X-Hetian-Settings':'1'},
body:JSON.stringify({ticket:t})}).then(r=>{if(!r.ok)throw Error();location.replace('/desktop/settings')})
.catch(()=>document.querySelector('#status').textContent='打开凭证已过期，请再次双击合天。');
</script></html>"""


def build_app(state: DesktopState, secret: str, port: int = PORT):
    engine, broker, panel = _runtime(state)
    panel.state.desktop = True
    view = secrets.token_urlsafe(24)
    panel.state.desktop_view = view
    online = isinstance(broker, DesktopAccountBroker)

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        # Starlette 只启动根应用的生命周期。换账本时要在关闭旧 SQLite 之前结束推送任务。
        async with panel.router.lifespan_context(panel):
            try:
                yield
            finally:
                await panel.state.ws_hub.stop()

    inner = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    inner.state.ws_hub = panel.state.ws_hub
    inner.add_middleware(LocalSession, authority=f"127.0.0.1:{port}", secret=secret, broker=panel.state.ai_broker, state=state, view=view)

    @inner.get("/desktop/open", response_class=HTMLResponse)
    def open_window():
        return HTMLResponse(_open_page(), headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

    @inner.post("/desktop/enter")
    def enter(body: dict):
        if not use_ticket(state.root, str(body.get("ticket", ""))):
            raise HTTPException(403, "请再次双击合天")
        response = JSONResponse({"ok": True}, headers={"Cache-Control": "no-store"})
        response.set_cookie(COOKIE, secret, httponly=True, samesite="strict", path="/")
        return response

    @inner.get("/desktop/settings")
    def settings(request: Request):
        return TEMPLATES.TemplateResponse(request, "desktop_settings.html", {"desktop_view": view},
                    headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

    def status() -> dict:
        email = ""
        try:
            raw = state.get_key(state.session_key) if state.cloud else ""
            email = json.loads(raw)["user"].get("email", "") if raw else ""
        except (ValueError, KeyError):
            pass
        profile = state.profile
        return {"view": view, "restarting": state.restart, "bound": bool(state.profile_id), "masked": profile.get("masked_account", ""),
                "accounts": state.accounts(), "profile_id": state.profile_id, "mode": state.mode, "terminal": state.terminal,
                "binding": {key: value for key, value in state.binding_status().items() if key in {"matches", "bound", "legacy"}}, "cloud_url": getattr(state.cloud, "url", ""),
                "session_id": broker.trading_session_id if online else "",
                "online": online, "connected": online and broker.is_connected(),
                "reconciled": online and broker.reconciled,
                "trading": online and broker.session_trading_enabled and engine.cfg.trading_enabled,
                "port": state.settings.get("port", 7497), "client_id": state.profile.get("client_id", 71), "data_dir": str(state.data_dir),
                "code_saved": bool(profile.get("code_saved")), "daily": bool(profile.get("daily")),
                "suggest_daily": bool(email and profile.get("code_saved") and not profile.get("options_saved")),
                "include_ai": bool(profile.get("include_ai")), "include_reports": bool(profile.get("include_reports")),
                "cloud_ready": bool(state.cloud), "email": email, "last_backup": profile.get("last_backup", ""),
                "last_backup_size": profile.get("last_backup_size", 0), "backup_error": profile.get("backup_error", ""),
                "ai_verified": bool(state.settings.get("gemini_verified")), "cloud_ai": bool(os.getenv("IBKR_ENGINE_GEMINI_API_KEY")),
                "rollback": bool(profile.get("previous_generation")), "probe": state.probe,
                "recovery_problem": state.recovery_problem,
                "error": state.recovery_problem or getattr(broker, "binding_error", "") or state.error}

    @inner.get("/desktop/status")
    def get_status():
        return JSONResponse(status(), headers={"Cache-Control": "no-store"})

    @inner.post("/desktop/action/{action}")
    def action_route(action: str, body: dict):
        # 撤权只涉及当前物理连接，不能排在云端上传或长时间资料操作后面。
        if online and action in {"disable-trading", "disconnect", "quit"}:
            broker.disable_session_trading()
        if action == "disable-trading":
            return JSONResponse({"ok": True, "result": {}, "restarting": state.restart},
                                headers={"Cache-Control": "no-store"})
        with state.lock:
            if state.restart or getattr(state, "quit", False):
                raise HTTPException(409, "正在切换资料，请稍后重试")
            try:
                result = _action(action, body)
                return JSONResponse({"ok": True, "result": result, "restarting": state.restart},
                                    headers={"Cache-Control": "no-store"})
            except (ValueError, OSError, sqlite3.DatabaseError) as exc:
                raise HTTPException(400, str(exc)) from exc

    def _action(action: str, body: dict):
        if action == "probe":
            port_number = int(body.get("port", 7497))
            mode, terminal = body.get("mode", "paper"), body.get("terminal", "tws")
            state.probe.clear()
            state.set_probe(port_number, discover_account(port_number, mode, terminal), mode=mode, terminal=terminal,
                            client_id=body.get("client_id", 71))
            return state.probe
        if action == "connect":
            if online:
                broker.disable_session_trading()
            state.connect_probed(str(body.get("profile_id", "")))
        elif action == "disconnect":
            if online:
                broker.disable_session_trading()
            state.disconnect()
        elif action == "select-profile":
            if online:
                broker.disable_session_trading()
            state.select_profile(str(body.get("profile_id", "")))
        elif action in {"enable-trading", "paper-trading"}:
            state.require_profile()
            if (not online or not broker.reconciled or body.get("confirmed") is not True or
                    body.get("profile_id") != state.profile_id or body.get("mode") != state.mode or
                    (state.mode == "live" and (action == "paper-trading" or body.get("live_confirmation") != "启用实盘"))):
                raise ValueError("请核对当前环境、账户与对账结果，再确认本次交易授权")
            broker.enable_session_trading(str(body.get("session_id", "")))
        elif action == "configure-cloud":
            public = {"url": str(body.get("url", "")).strip(), "publishable_key": str(body.get("publishable_key", "")).strip()}
            candidate = CloudClient(**public, device_id=state.settings["device_id"])
            if state.cloud and state.cloud.url != candidate.url:
                state.cloud_logout()
            atomic_write_json(state.root / "cloud.json", public, fsync=True)
            state.cloud = candidate
            state.next_attempt = 0
        elif action == "bind-cloud":
            return state.bind_cloud(str(body.get("profile_id", "")), str(body.get("email", "")),
                                    recovery_code=body.get("code") or None)
        elif action == "ai":
            state.configure_ai(str(body.get("key", "")).strip(), allow_account_data=body.get("allow") is True)
        elif action == "remove-ai":
            state.remove_ai()
        elif action == "send-code":
            if not state.cloud:
                raise ValueError("此安装尚未配置托管云服务")
            state.cloud.request_code(str(body.get("email", "")).strip())
        elif action == "login":
            state.cloud_login(str(body.get("email", "")).strip(), str(body.get("code", "")).strip())
        elif action == "logout":
            state.cloud_logout()
        elif action == "recovery-code":
            return {"code": state.recovery()}
        elif action == "confirm-code":
            state.confirm_recovery(str(body.get("code", "")))
        elif action == "backup-options":
            state.backup_options(daily=body.get("daily") is True, include_ai=body.get("ai") is True,
                                 include_reports=body.get("reports") is True)
        elif action == "backup":
            return state.backup()
        elif action == "list":
            return state.list_backups()
        elif action == "restore":
            state.restore_cloud(str(body.get("id", "")), str(body.get("code", "")),
                                expected_profile_id=body.get("profile_id") or None)
        elif action == "migrate":
            if body.get("confirmed") is not True:
                raise ValueError("请确认来源数据属于当前账户及环境")
            state.migrate(str(body.get("source", "")))
        elif action == "rollback":
            state.rollback()
        elif action == "quit":
            if online:
                broker.disable_session_trading()
            state.quit = True
        else:
            raise HTTPException(404, "未知设置操作")
        return {}

    @inner.post("/desktop/export")
    def export_file():
        tmp = TemporaryDirectory(prefix="hetian-download-")
        path = Path(tmp.name) / "合天账户备份.hetian"
        try:
            with state.lock:
                if state.restart:
                    raise ValueError("正在切换资料")
                state.export(path)
            return FileResponse(path, filename=path.name, background=BackgroundTask(tmp.cleanup),
                                headers={"Cache-Control": "no-store"})
        except Exception as exc:
            tmp.cleanup()
            if isinstance(exc, (OSError, ValueError, sqlite3.DatabaseError)):
                raise HTTPException(400, str(exc)) from exc
            raise

    @inner.post("/desktop/import")
    def import_file(archive: UploadFile = File(...), code: str = Form(...)):
        with state.lock, TemporaryDirectory(prefix="hetian-import-") as tmp:
            path = Path(tmp) / "archive.hetian"
            try:
                with path.open("wb") as dest:
                    available = shutil.disk_usage(tmp).free
                    count = 0
                    while chunk := archive.file.read(1024 * 1024):
                        count += len(chunk)
                        if count > available:
                            raise ValueError("临时磁盘空间不足")
                        dest.write(chunk)
                state.restore(path, code)
            except (ValueError, OSError, sqlite3.DatabaseError) as exc:
                raise HTTPException(400, str(exc)) from exc
        return {"ok": True, "restarting": True}

    from ibkr_engine.desktop_prefs import register_desktop_prefs

    panel.state.desktop_prefs_boot = register_desktop_prefs(inner, state, watchlist_add=engine.watchlist_add)
    inner.mount("/", panel)
    return inner, engine, broker, panel.state.hub


async def serve(state: DesktopState, sock: socket.socket, *, on_ready=None) -> None:
    secret = secrets.token_urlsafe(32)
    port = sock.getsockname()[1]
    state.quit = False
    while not state.quit:
        state.restart = False
        app, engine, broker, hub = build_app(state, secret, port)
        config = uvicorn.Config(app, host="127.0.0.1", port=port, proxy_headers=False, access_log=False,
                                log_config=None, timeout_graceful_shutdown=2, ws_max_size=262144, ws_max_queue=64)
        server = uvicorn.Server(config)

        started = False

        def tick() -> None:
            nonlocal started
            if isinstance(broker, DesktopAccountBroker):
                if not broker.is_connected():
                    if broker.binding_error:
                        return
                    broker.connect()
                    state.error = ""
                if not broker.is_connected():
                    return
                if not started:
                    engine.start()
                    started = True
                engine.tick()
                hub.publish_if_changed()
                hub.publish_detail_if_changed()
                app.state.ws_hub.notify_dirty_threadsafe()

        async def engine_ticks():
            while not state.restart and not state.quit and not server.should_exit:
                try:
                    await asyncio.to_thread(tick)
                except Exception as exc:
                    state.error = "券商终端尚未完成连接，请核对登录环境、API 端口和客户端编号。"
                    LOG.warning("券商连接或刷新失败（%s）", type(exc).__name__)
                    await asyncio.sleep(3)
                await asyncio.sleep(engine.cfg.tick_sec)

        async def backups():
            while not state.restart and not state.quit and not server.should_exit:
                try:
                    await asyncio.to_thread(state.daily_backup)
                except Exception as exc:
                    # 磁盘已满时连状态文件也可能写失败，下一次调度仍然需要运行。
                    state.error = "自动备份暂未完成，请检查本机磁盘与云服务。"
                    LOG.warning("自动备份失败（%s）", type(exc).__name__)
                await asyncio.sleep(60)

        listener = asyncio.create_task(server.serve(sockets=[sock.dup()]))
        while not server.started and not listener.done():
            await asyncio.sleep(0.05)
        if on_ready and server.started:
            on_ready()
            on_ready = None
        tick_task = asyncio.create_task(engine_ticks())
        backup_task = asyncio.create_task(backups())
        try:
            while not listener.done() and not state.restart and not state.quit:
                await asyncio.sleep(0.15)
            if not state.restart:
                state.quit = True
        finally:
            if isinstance(broker, DesktopAccountBroker):
                broker.disable_session_trading()
                broker.on_trading_change = None
            server.should_exit = True
            await listener
            # 等待正在执行的 tick 或备份收工后再换目录，避免旧线程使用下一代资料。
            await asyncio.to_thread(_finish_workers, state)
            if not tick_task.done():
                await tick_task
            backup_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await backup_task
            engine.stop()
            engine.store.conn.close()


def _finish_workers(state: DesktopState) -> None:
    with state.lock:
        pass


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="合天桌面版")
    parser.add_argument("--support-dir", type=Path, default=Path.home() / "Library" / "Application Support" / "合天")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--panel-port", type=int, default=PORT)
    args = parser.parse_args(argv)
    root = args.support_dir.expanduser().resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        _launch(root, args.panel_port, args.no_browser)
    except (OSError, ValueError) as exc:
        if args.no_browser:
            raise
        detail = ("面板端口已被使用。请关闭占用该端口的程序后再打开合天。"
                  if isinstance(exc, OSError) and exc.errno == errno.EADDRINUSE
                  else "启动失败，请检查资料目录、可用磁盘空间和登录钥匙串。")
        subprocess.run(["/usr/bin/osascript", "-e", 'on run argv', "-e",
                        'display alert "合天未能打开" message (item 1 of argv) as warning',
                        "-e", "end run", detail], check=False)


def _launch(root: Path, port: int, no_browser: bool) -> None:
    def show(target_port: int) -> None:
        if not no_browser:
            webbrowser.open(f"http://127.0.0.1:{target_port}/desktop/open#" + issue_ticket(root))

    with (root / "instance.lock").open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock.seek(0)
            active = lock.read().strip()
            if active.isdecimal():
                show(int(active))
            return
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", port))
            except OSError as exc:
                if port != PORT or exc.errno != errno.EADDRINUSE:
                    raise
                # 同一台 Mac 的另一个系统用户可能已占用默认端口。
                sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            sock.listen()
            lock.seek(0)
            lock.truncate()
            lock.write(str(sock.getsockname()[1]))
            lock.flush()
            desktop_environment()
            os.environ["IBKR_ENGINE_PANEL_PORT"] = str(port)
            state = DesktopState(root)
            asyncio.run(serve(state, sock, on_ready=lambda: show(port)))


if __name__ == "__main__":
    main()
