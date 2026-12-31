"""首次配置向导接口。写接口一律走 guard_panel_write（面板门禁 + 同源 + CSRF）。

返回里只有密钥「配没配」，没有密钥内容；审计只记改了哪一项，不记值。
"""

from __future__ import annotations

import asyncio
import threading
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ibkr_engine import order_desk, setup_assist
from ibkr_engine import setup_wizard as wizard
from ibkr_engine.account_ledger import connected_kind, remember_account
from ibkr_engine.auto_updater import BOOT_ID
from ibkr_engine.ib.gateway_config import read_only_checked
from ibkr_engine.ib.gateway_probe import probe_gateway
from ibkr_engine.runtime import Engine
from ibkr_engine.secrets import SecretError
from ibkr_engine.web.auth import RateLimiter
from ibkr_engine.web.http_helpers import guard_panel_write, read_json_dict


def register_setup_routes(
    app: FastAPI,
    engine: Engine,
    *,
    deny_panel_api: Callable[[Request], Any],
    actor_of: Callable[[Request], str],
    ip_of: Callable[[Request], str],
) -> None:
    limiter = RateLimiter(12)
    talking = RateLimiter(30)
    probing = threading.Lock()

    async def _write(request: Request, work: Callable[[dict[str, Any]], Any]) -> Any:
        denied = guard_panel_write(request, engine, deny_panel_api, csrf_err_key="error")
        if denied is not None:
            return denied
        body = await read_json_dict(request)
        try:
            return await asyncio.to_thread(work, body)
        except (wizard.SetupError, SecretError) as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    def _audit(request: Request, action: str, detail: str = "") -> None:
        engine.store.audit(actor_of(request), action, detail, ip=ip_of(request))

    @app.get("/api/setup")
    def api_setup_status(request: Request) -> Any:
        denied = deny_panel_api(request)
        return denied if denied is not None else wizard.setup_status(engine)

    @app.put("/api/setup/settings")
    async def api_setup_settings(request: Request) -> Any:
        def work(body: dict[str, Any]) -> Any:
            changed = wizard.save_settings(engine, body)
            _audit(request, "setup.settings", ",".join(changed))
            return wizard.setup_status(engine)

        return await _write(request, work)

    @app.put("/api/setup/features")
    async def api_setup_features(request: Request) -> Any:
        def work(body: dict[str, Any]) -> Any:
            changed = wizard.save_features(engine, body)
            if changed:
                _audit(request, "setup.features", ",".join(f"{name}={'on' if body[name] else 'off'}" for name in changed))
            return wizard.setup_status(engine)

        return await _write(request, work)

    @app.post("/api/setup/test-connection")
    async def api_setup_test_connection(request: Request) -> Any:
        def work(body: dict[str, Any]) -> Any:
            host, port, client_id = wizard.check_endpoint(engine.cfg, body)
            cfg = engine.cfg
            # 写死了模式的才要核对账户对不对得上；跟随账户的，登录什么就是什么。
            want = "" if cfg.follow_account else cfg.account_mode
            mine = (port, client_id) == (cfg.ib_port, cfg.ib_client_id)
            if engine.broker.is_connected() and mine:
                # 合天和下单程序正占着这两个编号，再连一次只会被拒。看得到行情不等于能下单，分开说。
                desk = engine.order_desk
                why = desk.client.guard_error(cfg.account_mode) if desk is not None else "下单程序没接上，重启合天再试" if order_desk.wanted(cfg, engine.broker) else ""
                title = "看得到行情，但现在不能下单" if why else "面板现在就连着它，一切正常"
                return {"ok": True, "passed": True, "code": "in_use_by_panel", "title": title, "hint": why, "account": connected_kind(engine.broker)}
            if mine:  # 这个编号归下单程序，它可能正占着，换只看不发的那个去试
                client_id = cfg.ib_view_client_id
            if not limiter.allow(ip_of(request)) or not probing.acquire(blocking=False):
                raise wizard.SetupError("测得太频繁了，等一会儿再试。")
            try:
                result = probe_gateway(host, port, client_id, mode=want)
            finally:
                probing.release()
            if cfg.follow_account and result.get("passed"):
                # 下次启动先按这种账户打开账本，少重启一次。真正记账前还会再核对。
                remember_account(cfg.data_dir, result["account"])
            return result

        return await _write(request, work)

    @app.post("/api/setup/read-only")
    async def api_setup_read_only(request: Request) -> Any:
        """Gateway 现在勾没勾 Read-Only API。面板没连着就不问。"""
        def work(_body: dict[str, Any]) -> Any:
            cfg = engine.cfg
            if not engine.broker.is_connected() or not probing.acquire(blocking=False):
                return {"ok": True, "read_only": None}
            try:
                return {"ok": True, "read_only": read_only_checked(cfg.ib_host, cfg.ib_port)}
            finally:
                probing.release()

        return await _write(request, work)

    @app.post("/api/setup/assist")
    async def api_setup_assist(request: Request) -> Any:
        """旺财把一句话变成要填的框。只返回，不保存；原话不进审计和日志。"""
        denied = guard_panel_write(request, engine, deny_panel_api, csrf_err_key="error")
        if denied is not None:
            return denied
        if not talking.allow(ip_of(request)):
            return JSONResponse({"ok": False, "error": "说得太快了，等一会儿再试。"}, status_code=429)
        try:
            return await setup_assist.ask(engine, await read_json_dict(request))
        except wizard.SetupError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.put("/api/setup/secret")
    async def api_setup_secret(request: Request) -> Any:
        def work(body: dict[str, Any]) -> Any:
            values = body["secrets"] if "secrets" in body else {str(body.get("name") or ""): body.get("value")}
            _audit(request, "setup.secret", ",".join(wizard.save_wizard_secrets(values)))
            return wizard.setup_status(engine)

        return await _write(request, work)

    @app.put("/api/setup/flex-queries")
    async def api_setup_flex_queries(request: Request) -> Any:
        def work(body: dict[str, Any]) -> Any:
            wizard.save_flex_queries(engine, body)
            _audit(request, "setup.flex_queries")
            return wizard.setup_status(engine)

        return await _write(request, work)

    @app.put("/api/setup/progress")
    async def api_setup_progress(request: Request) -> Any:
        def work(body: dict[str, Any]) -> Any:
            wizard.save_progress(engine, step=str(body.get("step") or ""), done=body.get("done") is True)
            return {"ok": True}

        return await _write(request, work)

    @app.post("/api/setup/restart")
    async def api_setup_restart(request: Request) -> Any:
        def work(_body: dict[str, Any]) -> Any:
            wizard.request_restart(engine)
            _audit(request, "setup.restart")
            return {"ok": True, "old_boot_id": BOOT_ID}

        return await _write(request, work)
