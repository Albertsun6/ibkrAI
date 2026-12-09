"""全局提示词与 IBKR 拒单自定义翻译受控配置路由。

安全红线：
- 仅管理运行时提示词文案与英文拒单翻译映射，绝不触碰任何报单、改单或撤单接口。
- 全部 GET 接口受 deny_panel_api 面板门禁保护；全部写接口强制校验 CSRF Token + 同源 + JSON 并写入审计日志。
"""

from __future__ import annotations

import hashlib
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ibkr_engine import prompts, prompts_store
from ibkr_engine.runtime import Engine
from ibkr_engine.trading.ib_error_zh import translate_ibkr_error
from ibkr_engine.web.http_helpers import guard_panel_write, read_json_dict

_DOMAIN_LABELS = {
    "guard": "护栏",
    "ticket": "表单",
    "max_qty": "最多",
    "ibkr": "券商拒单",
    "submit": "提交",
    "modal": "弹窗",
}

_KIND_OPTIONS = [
    {"id": "other", "label": "通用拒单"},
    {"id": "margin_insufficient", "label": "保证金不足"},
    {"id": "cash_insufficient", "label": "现金不足"},
    {"id": "short_restricted", "label": "卖空受限"},
    {"id": "price_band", "label": "价格偏离"},
    {"id": "readonly", "label": "网关只读"},
    {"id": "warning", "label": "券商警告"},
]


def _build_config_payload(engine: Engine) -> dict[str, Any]:
    data_dir = engine.cfg.data_dir
    base = prompts.load_prompts()
    entries = base.get("prompts") or {}
    overrides, custom_rules = prompts_store.load_runtime_overrides(data_dir, entries)
    items: list[dict[str, Any]] = []
    for key, entry in entries.items():
        if not isinstance(entry, dict):
            continue
        default_text = str(entry.get("text") or "")
        ov_text = overrides.get(key)
        eff_text = ov_text if ov_text else default_text
        items.append(
            {
                "key": key,
                "domain": str(entry.get("domain") or ""),
                "domain_zh": _DOMAIN_LABELS.get(str(entry.get("domain") or ""), str(entry.get("domain") or "")),
                "level": str(entry.get("level") or "error"),
                "frontend": bool(entry.get("frontend", False)),
                "max_len": int(entry.get("max_len") or 32),
                "default_text": default_text,
                "effective_text": eff_text,
                "overridden": bool(ov_text and ov_text != default_text),
                "placeholders": sorted(prompts_store._extract_placeholders(default_text)),
            }
        )
    return {
        "ok": True,
        "domains": [{"id": d, "label": _DOMAIN_LABELS.get(d, d)} for d in (base.get("domains") or [])],
        "kind_options": _KIND_OPTIONS,
        "items": items,
        "total": len(items),
        "override_count": sum(1 for it in items if it["overridden"]),
        "custom_rules": [dict(r) for r in custom_rules],
        "untranslated_inbox": prompts_store.list_untranslated(data_dir),
        "frontend_overrides": prompts.get_frontend_prompt_overrides(data_dir),
    }


def _short_hash(text: str) -> str:
    return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()[:10]


def register_prompts_routes(
    app: FastAPI,
    engine: Engine,
    *,
    deny_panel_api: Callable[[Request], JSONResponse | None],
    actor_of: Callable[[Request], str],
    ip_of: Callable[[Request], str],
) -> None:
    @app.get("/api/prompts/config")
    def api_prompts_config(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        return JSONResponse(_build_config_payload(engine))

    @app.put("/api/prompts/override")
    async def api_prompts_override(request: Request):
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
        updates = body.get("overrides")
        if not isinstance(updates, dict) or not updates:
            return JSONResponse({"ok": False, "error": "overrides 必须为非空对象"}, status_code=400)
        if len(updates) > 60:
            return JSONResponse({"ok": False, "error": "单次最多更新 60 条提示词"}, status_code=400)
        try:
            prompts_store.save_prompt_overrides(
                engine.cfg.data_dir,
                updates,
                prompts.load_prompts().get("prompts") or {},
            )
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        summary = ",".join(f"{k}:{len(str(v or ''))}:{_short_hash(str(v or ''))}" for k, v in list(updates.items())[:8])
        engine.store.audit(actor_of(request), "prompts_override_save", detail=summary, ip=ip_of(request))
        return JSONResponse(_build_config_payload(engine))

    @app.post("/api/prompts/reset")
    async def api_prompts_reset(request: Request):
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
        key = str(body.get("key") or "").strip()
        prompts_store.reset_prompt_overrides(engine.cfg.data_dir, key=key)
        engine.store.audit(actor_of(request), "prompts_override_reset", detail=key or "all", ip=ip_of(request))
        return JSONResponse(_build_config_payload(engine))

    @app.post("/api/prompts/ibkr-rules")
    async def api_prompts_ibkr_rules(request: Request):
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
        op = str(body.get("op") or "upsert").strip().lower()
        if op == "test":
            sample = str(body.get("sample") or "").strip()[:400]
            if not sample:
                return JSONResponse({"ok": False, "error": "请输入待试译的 IBKR 原文"}, status_code=400)
            with prompts.use_data_dir(engine.cfg.data_dir):
                kind, zh = translate_ibkr_error(sample, record_inbox=False)
            return JSONResponse({"ok": True, "kind": kind, "zh": zh})
        if op == "delete":
            rid = str(body.get("id") or "").strip()
            try:
                prompts_store.delete_custom_ibkr_rule(engine.cfg.data_dir, rid)
            except ValueError as exc:
                return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
            engine.store.audit(actor_of(request), "prompts_ibkr_rule_delete", detail=rid, ip=ip_of(request))
            return JSONResponse(_build_config_payload(engine))
        if op == "upsert":
            rule_in = body.get("rule") if isinstance(body.get("rule"), dict) else body
            try:
                prompts_store.upsert_custom_ibkr_rule(engine.cfg.data_dir, rule_in)
            except ValueError as exc:
                return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
            engine.store.audit(
                actor_of(request),
                "prompts_ibkr_rule_upsert",
                detail=f"len={len(str(rule_in.get('zh') or ''))}:{_short_hash(str(rule_in.get('match') or ''))}",
                ip=ip_of(request),
            )
            return JSONResponse(_build_config_payload(engine))
        return JSONResponse({"ok": False, "error": f"不支持的操作：{op}"}, status_code=400)

    @app.post("/api/prompts/untranslated/clear")
    async def api_prompts_untranslated_clear(request: Request):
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
        sample = str(body.get("sample") or "").strip()
        prompts_store.clear_untranslated(engine.cfg.data_dir, sample=sample)
        engine.store.audit(actor_of(request), "prompts_inbox_clear", detail="one" if sample else "all", ip=ip_of(request))
        return JSONResponse(_build_config_payload(engine))
