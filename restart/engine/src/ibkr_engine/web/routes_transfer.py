"""导出导入接口（ADR-0040）。导出哪种安装都有；导入只有安装版有，因为换数据要由它的启动程序来做。

密码只在请求正文里，不进审计、不进日志。导出的文件只写在这台电脑上，不从接口传出去。
"""

from __future__ import annotations

import asyncio
import contextlib
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ibkr_engine import packaged, transfer
from ibkr_engine.packaged import Layout, PackagedError
from ibkr_engine.runtime import Engine
from ibkr_engine.secrets import SecretError, has_keychain, remove_secret, save_secret
from ibkr_engine.web.http_helpers import guard_panel_write, read_json_dict


def register_transfer_routes(
    app: FastAPI,
    engine: Engine,
    *,
    deny_panel_api: Callable[[Request], Any],
    actor_of: Callable[[Request], str],
    ip_of: Callable[[Request], str],
) -> None:
    def _audit(request: Request, action: str, detail: str) -> None:
        engine.store.audit(actor_of(request), action, detail, ip=ip_of(request))

    async def _run(work: Callable[[], Any]) -> Any:
        try:
            return await asyncio.to_thread(work)
        except (PackagedError, SecretError) as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        except ImportError:
            return JSONResponse({"ok": False, "error": "加密组件没装好，请先更新合天。"}, status_code=500)
        except OSError:
            return JSONResponse({"ok": False, "error": "读写文件失败，请检查磁盘空间。"}, status_code=500)

    @app.post("/api/transfer/export")
    async def api_transfer_export(request: Request) -> Any:
        denied = guard_panel_write(request, engine, deny_panel_api, csrf_err_key="error")
        if denied is not None:
            return denied
        body = await read_json_dict(request)

        def work() -> Any:
            path = transfer.save(transfer.export_bytes(engine.cfg, str(body.get("password") or "")))
            _audit(request, "transfer.export", path.name)
            return {"ok": True, "name": path.name, "folder": "桌面" if path.parent.name == "Desktop" else str(path.parent)}

        return await _run(work)

    if not packaged.active():
        return
    layout = Layout.from_env()

    @app.post("/api/transfer/import")
    async def api_transfer_import(request: Request) -> Any:
        # 先过门禁再收文件，免得没权限的请求也能往磁盘上写。
        denied = guard_panel_write(request, engine, deny_panel_api, require_json=False, csrf_err_key="error")
        if denied is not None:
            return denied
        async with request.form(max_files=1, max_fields=2) as form:
            upload = form.get("file")
            if not hasattr(upload, "file"):
                return JSONResponse({"ok": False, "error": "没有收到文件，请重新选择。"}, status_code=400)

            def work() -> Any:
                from ibkr_engine.packaged import boot

                secrets, name = transfer.take_in(str(form.get("password") or ""), upload.file.read(), layout.backups)

                def switch_over() -> None:
                    done: list[tuple[str, bool, str | None]] = []  # 写成了的：原来有没有、原来的值
                    try:
                        for entry, value in secrets.items():
                            had, old = has_keychain(entry), transfer.read_keychain(entry)
                            save_secret(entry, value)
                            done.append((entry, had, old))
                        boot.request_restore(layout, name)
                    except Exception:  # 写到一半不行：原来有的放回去，原来没有的去掉
                        for entry, had, old in done:
                            with contextlib.suppress(Exception):  # 一条放不回去，别的照样放
                                if old:
                                    save_secret(entry, old)
                                elif not had:  # 有却没读出来的不删
                                    remove_secret(entry)
                        raise

                engine.auto_updater.switch(engine, switch_over)
                _audit(request, "transfer.import", name)
                return {"ok": True, "old_boot_id": engine.auto_updater.status()["boot_id"]}

            return await _run(work)
