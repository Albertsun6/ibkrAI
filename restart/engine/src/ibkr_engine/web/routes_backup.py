"""安装版的备份与恢复接口（ADR-0040）。只有安装包装出来的才注册；写接口一律走 guard_panel_write。"""

from __future__ import annotations

import asyncio
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from ibkr_engine.packaged import Layout, PackagedError, archive, boot
from ibkr_engine.runtime import Engine
from ibkr_engine.web.http_helpers import guard_panel_write, read_json_dict


def register_backup_routes(
    app: FastAPI,
    engine: Engine,
    *,
    deny_panel_api: Callable[[Request], Any],
    actor_of: Callable[[Request], str],
    ip_of: Callable[[Request], str],
) -> None:
    layout = Layout.from_env()

    def _state() -> dict[str, Any]:
        return {"ok": True, "folder": str(layout.backups), "keep_auto": archive.KEEP["auto"], "backups": archive.listing(layout.backups)}

    async def _write(request: Request, work: Callable[[], Any], *, json_body: bool = True) -> Any:
        denied = guard_panel_write(request, engine, deny_panel_api, require_json=json_body, csrf_err_key="error")
        if denied is not None:
            return denied
        try:
            return await asyncio.to_thread(work)
        except PackagedError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        except OSError:
            return JSONResponse({"ok": False, "error": "写入文件失败，请检查磁盘空间。"}, status_code=500)

    def _audit(request: Request, action: str, detail: str) -> None:
        engine.store.audit(actor_of(request), action, detail, ip=ip_of(request))

    @app.get("/api/backups")
    def api_backups(request: Request) -> Any:
        denied = deny_panel_api(request)
        return denied if denied is not None else _state()

    @app.post("/api/backups")
    async def api_backup_create(request: Request) -> Any:
        def work() -> Any:
            name = archive.create(layout.data, layout.backups, "manual").name
            _audit(request, "backup.create", name)
            return {**_state(), "created": name}

        return await _write(request, work)

    @app.get("/api/backups/file/{name}")
    def api_backup_file(request: Request, name: str) -> Any:
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        try:
            path = archive.find(layout.backups, name)
        except PackagedError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=404)
        return FileResponse(path, media_type="application/zip", filename=name)

    @app.post("/api/backups/import")
    async def api_backup_import(request: Request) -> Any:
        # 先过门禁再收文件，免得没权限的请求也能往磁盘上写。
        denied = guard_panel_write(request, engine, deny_panel_api, require_json=False, csrf_err_key="error")
        if denied is not None:
            return denied
        async with request.form(max_files=1, max_fields=1) as form:
            upload = form.get("file")
            if not hasattr(upload, "file"):
                return JSONResponse({"ok": False, "error": "没有收到文件，请重新选择。"}, status_code=400)

            def work() -> Any:
                name = archive.import_file(upload.file, layout.backups).name
                _audit(request, "backup.import", name)
                return {**_state(), "created": name}

            return await _write(request, work, json_body=False)

    @app.post("/api/backups/restore")
    async def api_backup_restore(request: Request) -> Any:
        body = await read_json_dict(request)

        def work() -> Any:
            name = str(body.get("name") or "")
            archive.verify(archive.find(layout.backups, name))
            _audit(request, "backup.restore", name)
            engine.auto_updater.switch(engine, lambda: boot.request_restore(layout, name))
            return {"ok": True, "old_boot_id": engine.auto_updater.status()["boot_id"]}

        return await _write(request, work)
