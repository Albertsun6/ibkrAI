"""统一订单与交易安全路由模块（从 app.py 与 routes_desk.py 收口合并）。"""

from __future__ import annotations

import asyncio
import math
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ibkr_engine.order_presets import load_order_presets, reset_order_presets, save_order_presets
from ibkr_engine.web.http_helpers import csv_attachment_response, guard_panel_write, read_json_dict


def _ticket_body(payload: dict) -> dict:
    data = dict(payload or {})
    data.pop("confirmed", None)
    return data


def _ticket_confirmed(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def register_orders_routes(
    app: FastAPI,
    engine: Any,
    *,
    deny_panel_api: Callable[[Request], Any],
    actor_of: Callable[[Request], str],
    ip_of: Callable[[Request], str],
) -> None:
    def _sec_json(request: Request, *, require_json: bool = True) -> JSONResponse | None:
        return guard_panel_write(request, engine, strict_csrf=True, require_json=require_json)

    def _sec_strict_csrf(request: Request, *, require_json: bool = True) -> JSONResponse | None:
        return guard_panel_write(request, engine, strict_csrf=True, require_json=require_json)

    def _wake_ws(request: Request) -> None:
        ws_hub = getattr(getattr(request, "app", None).state, "ws_hub", None) if getattr(request, "app", None) is not None else None
        if ws_hub is not None and hasattr(ws_hub, "notify_dirty_threadsafe"):
            ws_hub.notify_dirty_threadsafe()

    @app.get("/api/order-ticket/context")
    async def api_order_ticket_context(
        request: Request,
        symbol: str = "",
        sec_type: str = "STK",
        expiry: str = "",
        strike: float = 0.0,
        right: str = "",
        con_id: int = 0,
        one_shot: bool = False,
    ):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        return await asyncio.to_thread(
            engine.order_ticket_context,
            symbol,
            sec_type=sec_type,
            expiry=expiry,
            strike=strike,
            right=right,
            con_id=con_id,
            one_shot=one_shot,
        )

    @app.get("/api/order-ticket/presets")
    def api_order_ticket_presets_get(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        return {"ok": True, "presets": load_order_presets(engine.cfg.data_dir)}

    @app.put("/api/order-ticket/presets")
    async def api_order_ticket_presets_put(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_json(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "message": "JSON 无效"}, status_code=400)
        try:
            saved = save_order_presets(engine.cfg.data_dir, payload)
        except ValueError as exc:
            return JSONResponse({"ok": False, "message": str(exc)}, status_code=400)
        engine.store.audit(actor_of(request), "order_presets_save", detail="updated", ip=ip_of(request))
        return {"ok": True, "presets": saved}

    @app.post("/api/order-ticket/presets/reset")
    async def api_order_ticket_presets_reset(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_json(request, require_json=True)
        if sec is not None:
            return sec
        saved = reset_order_presets(engine.cfg.data_dir)
        engine.store.audit(actor_of(request), "order_presets_reset", detail="reset", ip=ip_of(request))
        return {"ok": True, "presets": saved}

    @app.get("/api/order-desk/unsure")
    def api_order_desk_unsure(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        return {"ok": True, "rows": engine.order_desk.unsure() if engine.order_desk is not None else []}

    @app.post("/api/order-desk/unsure")
    async def api_order_desk_clear_unsure(request: Request):
        """说不清的单：本人点「撤单」或「已处理」。"""
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_strict_csrf(request)
        if sec is not None:
            return sec
        body = await read_json_dict(request)
        how, idx = body.get("how"), body.get("idx")
        if engine.order_desk is None or how not in ("cancel", "done") or type(idx) is not int:
            return JSONResponse({"ok": False, "message": "现在做不了"}, status_code=400)
        return await asyncio.to_thread(engine.order_desk.clear_unsure, str(body.get("cmd_id") or ""), idx, how, actor_of(request))

    @app.get("/api/order-ticket/preview-record/{preview_id}")
    def api_order_ticket_preview_record(preview_id: str, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        rec = engine.order_preview_public(preview_id)
        if rec is None:
            return JSONResponse({"ok": False, "message": "预览不存在或已过期"}, status_code=404)
        out = dict(rec)
        out["readonly"] = not bool(getattr(getattr(engine, "cfg", None), "trading_enabled", False))
        st_fn = getattr(engine, "order_ticket_status", None)
        if callable(st_fn):
            st = st_fn()
            out["trading_enabled"] = bool(st.get("trading_enabled"))
            out["can_transmit"] = bool(st.get("can_transmit"))
            out["account_mode"] = str(st.get("account_mode") or "")
            out["account_mode_zh"] = str(st.get("account_mode_zh") or "")
            out["paper_account_error"] = str(st.get("paper_account_error") or "")
            out["net_liquidation"] = st.get("net_liquidation")
            out["excess_liquidity"] = st.get("excess_liquidity")
            out["buying_power"] = st.get("buying_power")
            out["prompt_overrides"] = st.get("prompt_overrides") or {}
        return out

    @app.post("/api/order-ticket/preview-record/{preview_id}/dismiss")
    def api_order_ticket_preview_dismiss(preview_id: str, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_strict_csrf(request)
        if sec is not None:
            return sec
        return {"ok": True, "dismissed": bool(engine.dismiss_order_preview(preview_id))}

    @app.get("/api/order-ticket/action-preview/{preview_id}")
    def api_order_ticket_action_preview(preview_id: str, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        rec = engine.order_action_preview_public(preview_id, actor=actor_of(request))
        if rec is None:
            return JSONResponse({"ok": False, "message": "改撤预览不存在或已过期"}, status_code=404)
        out = dict(rec)
        out["readonly"] = not bool(getattr(getattr(engine, "cfg", None), "trading_enabled", False))
        st_fn = getattr(engine, "order_ticket_status", None)
        if callable(st_fn):
            st = st_fn()
            out["trading_enabled"] = bool(st.get("trading_enabled"))
            out["can_transmit"] = bool(st.get("can_transmit"))
            out["account_mode"] = str(st.get("account_mode") or "")
            out["account_mode_zh"] = str(st.get("account_mode_zh") or "")
            out["paper_account_error"] = str(st.get("paper_account_error") or "")
            out["net_liquidation"] = st.get("net_liquidation")
            out["excess_liquidity"] = st.get("excess_liquidity")
            out["buying_power"] = st.get("buying_power")
            out["prompt_overrides"] = st.get("prompt_overrides") or {}
        return out

    @app.post("/api/order-ticket/action-preview/{preview_id}/dismiss")
    def api_order_ticket_action_preview_dismiss(preview_id: str, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_strict_csrf(request)
        if sec is not None:
            return sec
        return {
            "ok": True,
            "dismissed": bool(engine.dismiss_order_action_preview(preview_id, actor=actor_of(request))),
        }

    @app.post("/api/order-ticket/action-preview/{preview_id}/commit")
    async def api_order_ticket_action_preview_commit(preview_id: str, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_strict_csrf(request)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "message": "JSON 无效"}, status_code=400)
        if not isinstance(payload, dict):
            return JSONResponse({"ok": False, "message": "JSON 无效"}, status_code=400)
        confirmed = payload.get("confirmed")
        if type(confirmed) is not bool or confirmed is not True:
            return JSONResponse(
                {"ok": False, "code": "not_confirmed", "message": "必须传入布尔值 confirmed: true 才能提交"},
                status_code=400,
            )
        out = await asyncio.to_thread(
            engine.commit_order_action_preview,
            preview_id,
            actor=actor_of(request),
            confirmed=True,
        )
        if isinstance(out, dict) and out.get("ok"):
            _wake_ws(request)
        status = int(out.pop("status_code", 200) or 200)
        return JSONResponse(out, status_code=status) if status != 200 else out

    @app.post("/api/order-ticket/preview")
    async def api_order_ticket_preview(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_json(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "placed": False, "message": "JSON 无效"}, status_code=400)
        if not isinstance(payload, dict):
            return JSONResponse({"ok": False, "placed": False, "message": "JSON 无效"}, status_code=400)
        return await asyncio.to_thread(engine.order_ticket_preview, _ticket_body(payload))

    @app.post("/api/order-ticket/commit")
    async def api_order_ticket_commit(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_json(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "placed": False, "message": "JSON 无效"}, status_code=400)
        if not isinstance(payload, dict):
            return JSONResponse({"ok": False, "placed": False, "message": "JSON 无效"}, status_code=400)
        pid = str(payload.get("preview_id") or "").strip()
        if pid:
            pub = engine.order_preview_public(pid)
            if isinstance(pub, dict) and pub.get("ai_initiated"):
                cval = payload.get("confirmed")
                if type(cval) is not bool or cval is not True:
                    return JSONResponse(
                        {"ok": False, "placed": False, "message": "AI 预览提交必须显式传入布尔值 confirmed: true"},
                        status_code=400,
                    )
        out = await asyncio.to_thread(
            engine.order_ticket_commit,
            _ticket_body(payload),
            actor=actor_of(request),
            confirmed=_ticket_confirmed(payload.get("confirmed")),
            ack_over_limit=_ticket_confirmed(payload.get("ack_over_limit")),
            ack_warnings=_ticket_confirmed(payload.get("ack_warnings")),
            client_nonce=str(payload.get("client_nonce") or "").strip(),
            preview_id=pid,
            ai_initiated=_ticket_confirmed(payload.get("ai_initiated")),
        )
        if isinstance(out, dict) and (out.get("ok") or out.get("placed")):
            _wake_ws(request)
        status = int(out.pop("status_code", 200) or 200)
        return JSONResponse(out, status_code=status) if status != 200 else out

    @app.post("/api/order-ticket/whatif")
    async def api_order_ticket_whatif(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_json(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "margin": "拿不到", "warnings": [], "message": "JSON 无效"}, status_code=400)
        if not isinstance(payload, dict):
            return JSONResponse({"ok": False, "margin": "拿不到", "warnings": [], "message": "JSON 无效"}, status_code=400)
        return await asyncio.to_thread(engine.order_ticket_whatif, _ticket_body(payload), actor=actor_of(request))

    @app.post("/api/order-ticket/max-qty")
    async def api_order_ticket_max_qty(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_strict_csrf(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "max_qty": 0, "message": "JSON 无效"}, status_code=400)
        if not isinstance(payload, dict):
            return JSONResponse({"ok": False, "max_qty": 0, "message": "JSON 无效"}, status_code=400)
        from ibkr_engine.trading.flatten_max import compute_ticket_max_qty

        return await asyncio.to_thread(compute_ticket_max_qty, engine, _ticket_body(payload), actor=actor_of(request))

    @app.post("/api/order-ticket/manual-order/{perm_id}/cancel-token")
    async def api_manual_order_cancel_token(perm_id: int, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_strict_csrf(request, require_json=True)
        if sec is not None:
            return sec
        from ibkr_engine.trading.flatten_max import issue_manual_cancel_token

        tok, err = await asyncio.to_thread(issue_manual_cancel_token, engine, perm_id, actor=actor_of(request))
        if err:
            return JSONResponse({"ok": False, "error": err}, status_code=400)
        return JSONResponse({"ok": True, "token": tok}, headers={"Cache-Control": "no-store"})

    @app.post("/api/order-ticket/manual-order/{perm_id}/cancel")
    async def api_manual_order_cancel(perm_id: int, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_strict_csrf(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict) or not _ticket_confirmed(payload.get("confirmed")):
            return JSONResponse({"ok": False, "message": "撤单需要二次确认"}, status_code=400)
        from ibkr_engine.trading.flatten_max import confirm_manual_order_cancel

        out = await asyncio.to_thread(
            confirm_manual_order_cancel,
            engine,
            perm_id,
            token=str(payload.get("confirm_token") or "").strip(),
            actor=actor_of(request),
        )
        if isinstance(out, dict) and out.get("ok"):
            _wake_ws(request)
        status = int(out.pop("status_code", 200) or 200)
        return JSONResponse(out, status_code=status) if status != 200 else out

    @app.post("/api/order-ticket/manual-order/{perm_id}/amend-token")
    async def api_manual_order_amend_token(perm_id: int, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_strict_csrf(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        body = payload if isinstance(payload, dict) else {}
        from ibkr_engine.trading.manual_amend import issue_manual_amend_token

        tok, err = await asyncio.to_thread(
            issue_manual_amend_token,
            engine,
            perm_id,
            limit_price=body.get("limit_price"),
            stop_price=body.get("stop_price"),
            qty=body.get("qty"),
            actor=actor_of(request),
        )
        if err:
            return JSONResponse({"ok": False, "error": err}, status_code=400)
        return JSONResponse({"ok": True, "token": tok}, headers={"Cache-Control": "no-store"})

    @app.post("/api/order-ticket/manual-order/{perm_id}/amend")
    async def api_manual_order_amend(perm_id: int, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_strict_csrf(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict) or not _ticket_confirmed(payload.get("confirmed")):
            return JSONResponse({"ok": False, "message": "改价需要二次确认"}, status_code=400)
        from ibkr_engine.trading.manual_amend import confirm_manual_order_amend

        out = await asyncio.to_thread(
            confirm_manual_order_amend,
            engine,
            perm_id,
            token=str(payload.get("confirm_token") or "").strip(),
            limit_price=payload.get("limit_price"),
            stop_price=payload.get("stop_price"),
            qty=payload.get("qty"),
            actor=actor_of(request),
        )
        if isinstance(out, dict) and out.get("ok"):
            _wake_ws(request)
        status = int(out.pop("status_code", 200) or 200)
        return JSONResponse(out, status_code=status) if status != 200 else out

    @app.post("/api/order-ticket/confirm-token/{draft_id}")
    async def api_order_ticket_confirm_token(draft_id: str, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_json(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict):
            return JSONResponse({"ok": False, "error": "JSON 无效"}, status_code=400)
        action = str(payload.get("action") or "submit").strip().lower() or "submit"
        price = None
        if payload.get("limit_price") not in (None, ""):
            try:
                price = float(payload.get("limit_price"))
            except (TypeError, ValueError):
                return JSONResponse({"ok": False, "error": "新限价不是数字"}, status_code=400)
        stop_val = None
        if payload.get("stop_price") not in (None, ""):
            try:
                stop_val = float(payload.get("stop_price"))
            except (TypeError, ValueError):
                return JSONResponse({"ok": False, "error": "止损触发价不是数字"}, status_code=400)
        qty_val = None
        if payload.get("qty") not in (None, ""):
            try:
                q_f = float(payload.get("qty"))
                if not math.isfinite(q_f) or abs(q_f - round(q_f)) > 1e-6 or q_f <= 0:
                    return JSONResponse({"ok": False, "error": "新委托数量必须为大于 0 的整数"}, status_code=400)
                qty_val = int(round(q_f))
            except (TypeError, ValueError, OverflowError):
                return JSONResponse({"ok": False, "error": "新委托数量不是数字"}, status_code=400)
        token, err = engine.issue_confirm_token(
            draft_id,
            action=action,
            limit_price=price,
            stop_price=stop_val,
            amend_qty=qty_val,
            order_id=str(payload.get("order_id") or ""),
        )
        if err:
            return JSONResponse({"ok": False, "error": err}, status_code=400)
        return JSONResponse({"ok": True, "token": token}, headers={"Cache-Control": "no-store"})

    @app.post("/api/order-ticket/draft/{draft_id}/confirm")
    async def api_order_ticket_draft_confirm(draft_id: str, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_json(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict) or not _ticket_confirmed(payload.get("confirmed")):
            return JSONResponse({"ok": False, "message": "需要二次确认"}, status_code=400)
        token = str(payload.get("confirm_token") or "").strip()
        if not token:
            return JSONResponse({"ok": False, "message": "缺少一次性确认令牌"}, status_code=400)
        credential = {
            "draft_id": draft_id,
            "channel": "panel",
            "confirmed_at": engine.clock.now_utc().isoformat(),
            "actor": actor_of(request),
            "utterance": "",
            "confirm_token": token,
            "ack_over_limit": "1" if _ticket_confirmed(payload.get("ack_over_limit")) else "0",
        }
        outcome = await asyncio.to_thread(
            engine.confirm_and_submit,
            draft_id,
            credential,
            ack_warnings=_ticket_confirmed(payload.get("ack_warnings")),
        )
        if not outcome.get("ok"):
            if outcome.get("need_ack") or outcome.get("need_over_limit_ack"):
                if not outcome.get("confirm_token"):
                    new_tok, _ = engine.issue_confirm_token(draft_id, action="submit")
                    outcome["confirm_token"] = new_tok
            else:
                engine._retire_failed_panel_audit(draft_id, outcome)
        else:
            _wake_ws(request)
        return outcome

    @app.post("/api/order-ticket/draft/{draft_id}/veto")
    def api_order_ticket_draft_veto(draft_id: str, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_json(request, require_json=True)
        if sec is not None:
            return sec
        actor = actor_of(request)
        try:
            engine.veto(draft_id, actor, ip_of(request))
            _wake_ws(request)
            return {"ok": True, "message": "已撤销草稿"}
        except Exception as exc:
            engine.store.audit(actor, "veto_fail", detail=f"{draft_id}:{exc}", ip=ip_of(request))
            return JSONResponse({"ok": False, "message": str(exc)}, status_code=400)

    @app.post("/api/order-ticket/order/{draft_id}/cancel")
    async def api_order_ticket_order_cancel(draft_id: str, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_json(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict) or not _ticket_confirmed(payload.get("confirmed")):
            return JSONResponse({"ok": False, "message": "撤单需要二次确认"}, status_code=400)
        token = str(payload.get("confirm_token") or "").strip()
        if not token:
            return JSONResponse({"ok": False, "message": "缺少一次性确认令牌"}, status_code=400)
        credential = {
            "draft_id": draft_id,
            "channel": "panel",
            "confirmed_at": engine.clock.now_utc().isoformat(),
            "actor": actor_of(request),
            "utterance": "",
            "confirm_token": token,
        }
        out = await asyncio.to_thread(engine.confirm_cancel, draft_id, credential)
        if isinstance(out, dict) and out.get("ok"):
            _wake_ws(request)
        return out

    @app.post("/api/order-ticket/order/{draft_id}/amend")
    async def api_order_ticket_order_amend(draft_id: str, request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_json(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict) or not _ticket_confirmed(payload.get("confirmed")):
            return JSONResponse({"ok": False, "message": "改价需要二次确认"}, status_code=400)
        token = str(payload.get("confirm_token") or "").strip()
        if not token:
            return JSONResponse({"ok": False, "message": "缺少一次性确认令牌"}, status_code=400)
        try:
            price = float(payload.get("limit_price") or 0)
        except (TypeError, ValueError):
            price = 0.0
        raw_stop = payload.get("stop_price")
        stop_price = None
        if raw_stop not in (None, ""):
            try:
                stop_price = float(raw_stop)
            except (TypeError, ValueError):
                stop_price = None
        raw_qty = payload.get("qty")
        amend_qty = None
        if raw_qty not in (None, ""):
            try:
                q_f = float(raw_qty)
                if not math.isfinite(q_f) or abs(q_f - round(q_f)) > 1e-6 or q_f <= 0:
                    return JSONResponse({"ok": False, "message": "新委托数量必须为大于 0 的整数"}, status_code=400)
                amend_qty = int(round(q_f))
            except (TypeError, ValueError, OverflowError):
                return JSONResponse({"ok": False, "message": "新委托数量不是数字"}, status_code=400)
        credential = {
            "draft_id": draft_id,
            "order_id": str(payload.get("order_id") or ""),
            "channel": "panel",
            "confirmed_at": engine.clock.now_utc().isoformat(),
            "actor": actor_of(request),
            "utterance": "",
            "confirm_token": token,
        }
        out = await asyncio.to_thread(engine.confirm_amend, draft_id, credential, price, stop_price=stop_price, amend_qty=amend_qty)
        if isinstance(out, dict) and out.get("ok"):
            _wake_ws(request)
        return out

    @app.post("/api/orders/refresh")
    def api_refresh_orders(request: Request):
        """触发一次 reqAllOpenOrders + reqCompletedOrders，5 秒内最多一次。"""
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_json(request, require_json=True)
        if sec is not None:
            return sec
        result = engine.refresh_open_orders()
        if isinstance(result, dict) and result.get("ok"):
            _wake_ws(request)
        status = int(result.pop("status", 200 if result.get("ok") else 400))
        return JSONResponse(result, status_code=status)

    @app.get("/api/orders/history")
    def api_orders_history(
        request: Request,
        perm_id: int = 0,
        ib_order_id: int = 0,
        draft_id: str = "",
        symbol: str = "",
    ):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        return engine.order_history(
            perm_id=perm_id,
            ib_order_id=ib_order_id,
            draft_id=draft_id,
            symbol=symbol,
        )

    @app.get("/api/orders/archive")
    def api_orders_archive(request: Request, symbol: str = "", status: str = "", source: str = "", limit: int = 200):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        return engine.orders_archive(symbol=symbol, status=status, source=source, limit=limit)

    @app.get("/api/orders/archive.csv")
    def api_orders_archive_csv(request: Request, symbol: str = "", status: str = "", source: str = "", limit: int = 500):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        csv_text = engine.orders_archive_csv(symbol=symbol, status=status, source=source, limit=limit)
        return csv_attachment_response(csv_text, "orders-archive.csv")

    @app.get("/api/orders/global-cancel-token")
    def api_global_cancel_token(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        return {"ok": True, "token": engine.issue_global_cancel_token()}

    @app.post("/api/orders/global-cancel")
    async def api_global_cancel(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_json(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        token = str((payload or {}).get("token") or "") if isinstance(payload, dict) else ""
        out = await asyncio.to_thread(engine.confirm_global_cancel, token, actor=actor_of(request), channel="panel")
        if isinstance(out, dict) and out.get("ok"):
            _wake_ws(request)
        return out

    @app.post("/api/voice-order/parse")
    async def api_voice_order_parse(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_json(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "message": "JSON 无效"}, status_code=400)
        if not isinstance(payload, dict):
            return JSONResponse({"ok": False, "message": "JSON 无效"}, status_code=400)
        text = str(payload.get("text") or "").strip()
        sym = str(payload.get("symbol") or "").strip().upper()
        out = await asyncio.to_thread(engine.parse_voice_order_ticket, text, default_symbol=sym)
        if not out.get("ok") and not out.get("kind"):
            from ibkr_engine.voice_local_intent import dispatch_local_fixed_intent, local_intent_status

            if local_intent_status().get("ready"):
                t1 = await dispatch_local_fixed_intent(
                    engine,
                    utterance=text,
                    context={"page": "stock" if sym else "", "symbol": sym},
                    allow_cloud_escalate=False,
                )
                if t1.get("ok") and t1.get("status") == "order_preview" and t1.get("preview_id"):
                    pub = engine.order_preview_public(str(t1["preview_id"])) or {}
                    return {
                        "ok": True,
                        "utterance": text,
                        "preview_id": t1["preview_id"],
                        "payload": dict(pub.get("canonical_payload") or {}),
                        "sheet": t1.get("sheet") or pub.get("sheet") or {},
                        "message": "",
                    }
        return out

    @app.post("/api/voice-order/local-transcribe")
    async def api_voice_order_local_transcribe(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_strict_csrf(request, require_json=False)
        if sec is not None:
            return sec
        from ibkr_engine.local_stt import MAX_LOCAL_AUDIO_BYTES, transcribe_local_audio

        ctype = str(request.headers.get("content-type") or "").lower()
        audio_bytes = b""
        mime = "audio/webm"
        language = ""
        req_prov = str(request.query_params.get("provider") or "").strip().lower()
        is_partial = str(request.query_params.get("partial") or "").strip().lower() in {"1", "true", "yes"}
        if "multipart/form-data" in ctype:
            form = await request.form()
            up = form.get("file")
            if up is not None and hasattr(up, "read"):
                raw = await up.read(MAX_LOCAL_AUDIO_BYTES + 1)
                if len(raw) > MAX_LOCAL_AUDIO_BYTES:
                    return JSONResponse({"ok": False, "text": "", "error": "录音超过 2MB 上限（最长约 15 秒）"}, status_code=413)
                audio_bytes = raw
                mime = str(getattr(up, "content_type", "") or "audio/webm")
            language = str(form.get("language") or "").strip()
            if not req_prov:
                req_prov = str(form.get("provider") or "").strip().lower()
            if not is_partial:
                is_partial = str(form.get("partial") or "").strip().lower() in {"1", "true", "yes"}
        else:
            raw = await request.body()
            if len(raw) > MAX_LOCAL_AUDIO_BYTES:
                return JSONResponse({"ok": False, "text": "", "error": "录音超过 2MB 上限（最长约 15 秒）"}, status_code=413)
            audio_bytes = raw
            mime = str(request.headers.get("content-type") or "audio/webm")
        if is_partial and await request.is_disconnected():
            return JSONResponse({"ok": False, "busy": True, "partial": True, "text": ""}, status_code=200)
        import os
        from ibkr_engine.voice_wake import load_wake_config

        use_cloud_stt = (os.environ.get("IBKR_VOICE_CLOUD_STT") or "1").strip().lower() not in {"0", "false", "no", "off"}
        wake_cfg = load_wake_config(getattr(getattr(engine, "cfg", None), "data_dir", None)) or {}
        is_local_prov = req_prov in {"local-fast", "local-llm"} or req_prov.startswith("local:")
        if not is_partial and use_cloud_stt and wake_cfg.get("cloud_direct_audio", True) is not False and not is_local_prov:
            from ibkr_engine.gemini_live import gemini_live_configured

            if gemini_live_configured():
                from ibkr_engine.voice_lexicon import transcribe_audio_via_gemini

                res = await transcribe_audio_via_gemini(audio_bytes, content_type=mime, engine=engine)
                return JSONResponse(res, status_code=200 if res.get("ok") else 400)
        res = await transcribe_local_audio(
            audio_bytes, content_type=mime, engine=engine, language=language, partial=is_partial
        )
        return JSONResponse(res, status_code=200 if (res.get("ok") or is_partial) else 400)

    @app.post("/api/voice-order/local-dispatch")
    async def api_voice_order_local_dispatch(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = _sec_strict_csrf(request, require_json=True)
        if sec is not None:
            return sec
        try:
            payload = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "status": "rejected", "message": "JSON 无效"}, status_code=400)
        if not isinstance(payload, dict):
            return JSONResponse({"ok": False, "status": "rejected", "message": "JSON 无效"}, status_code=400)
        from ibkr_engine.voice_local_intent import dispatch_local_fixed_intent

        context = payload.get("context") if isinstance(payload.get("context"), dict) else {}
        raw_prov = str(payload.get("provider") or "").strip().lower()
        is_local_prov = raw_prov in {"local-fast", "local-llm"} or raw_prov.startswith("local:")
        allow_esc = (payload.get("allow_cloud_escalate") is True) and bool(raw_prov) and not is_local_prov
        return await dispatch_local_fixed_intent(
            engine,
            utterance=str(payload.get("text") or "").strip(),
            context=context,
            ai_run_id=str(payload.get("ai_run_id") or "").strip(),
            allow_cloud_escalate=allow_esc,
            ai_broker=getattr(request.app.state, "ai_broker", None),
            news_service=getattr(request.app.state, "news", None),
            read_only=payload.get("read_only") is True,
            interactive_probe=payload.get("interactive_probe") is True,
            probe_id=str(payload.get("probe_id") or "").strip(),
            actor=actor_of(request),
            provider=raw_prov or "local-unspecified",
        )
