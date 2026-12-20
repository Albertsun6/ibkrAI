"""Google AI Studio · Gemini 4 文本/多模态 SSE 流式问答子系统（从 gemini_live.py 拆出）。"""

from __future__ import annotations

import copy
import json
import logging
import secrets
import threading
from typing import Any

from ibkr_engine.ai_tools_core import build_system_prompt, format_context_banner
from ibkr_engine.gemini_history import (
    TERMINAL_FAST_TOOLS,
    _compact_thread_for_ram,
    _load_sqlite_text_history,
    _sanitize_gemini_contents,
    _strip_thoughts_from_contents,
    borrow_gemini_http_client,
    evict_gemini_http_client,
)
from ibkr_engine.mcp_readonly import ACTION_TOOL_NAMES, PURE_UI_TOOL_NAMES

log = logging.getLogger("ibkr_engine.gemini_live")

_GEMINI_THREADS: dict[str, dict[str, Any]] = {}
_GEMINI_THREADS_LOCK = threading.Lock()
_GEMINI_THREAD_VERSIONS: dict[str, int] = {}


def get_gemini_thread_version(tid: str) -> int:
    with _GEMINI_THREADS_LOCK:
        return int(_GEMINI_THREAD_VERSIONS.get(tid, 0))


def invalidate_gemini_thread(tid: str) -> int:
    """递增会话版本号并剔除内存缓存，防止并发旧轮回填覆盖 Tier-0 落库历史。"""
    key = str(tid or "").strip()
    if not key:
        return 0
    with _GEMINI_THREADS_LOCK:
        nxt = int(_GEMINI_THREAD_VERSIONS.get(key, 0)) + 1
        _GEMINI_THREAD_VERSIONS[key] = nxt
        _GEMINI_THREADS.pop(key, None)
        return nxt


def _invalidate_gemini_thread_if_fresh(tid: str, expected_ver: int) -> tuple[bool, int]:
    """仅当会话版本未变化时在锁内清缓存并递增版本，防止迟到旧请求覆盖并发新轮历史。"""
    key = str(tid or "").strip()
    if not key:
        return False, expected_ver
    with _GEMINI_THREADS_LOCK:
        cur = int(_GEMINI_THREAD_VERSIONS.get(key, 0))
        if cur != expected_ver:
            return False, expected_ver
        nxt = cur + 1
        _GEMINI_THREAD_VERSIONS[key] = nxt
        _GEMINI_THREADS.pop(key, None)
        return True, nxt


def _store_gemini_thread_if_fresh(tid: str, expected_ver: int, payload: dict[str, Any]) -> bool:
    with _GEMINI_THREADS_LOCK:
        cur = int(_GEMINI_THREAD_VERSIONS.get(tid, 0))
        if cur != expected_ver:
            return False
        if tid not in _GEMINI_THREADS and len(_GEMINI_THREADS) > 50:
            _GEMINI_THREADS.pop(next(iter(_GEMINI_THREADS)), None)
        _GEMINI_THREADS[tid] = payload
        _GEMINI_THREAD_VERSIONS[tid] = cur + 1
        return True


def _sse_json(payload: dict[str, Any]) -> str:
    return "data: " + json.dumps(payload, ensure_ascii=False) + "\n\n"


def _load_gemini_history(tid: str, model_id: str, engine: Any) -> list[dict[str, Any]]:
    with _GEMINI_THREADS_LOCK:
        cached = copy.deepcopy(_GEMINI_THREADS.get(tid))
    if cached and cached.get("model") == model_id and isinstance(cached.get("messages"), list):
        return _sanitize_gemini_contents(list(cached["messages"]), max_messages=20, allow_trailing_fn_resp=False)

    sql_hist = _load_sqlite_text_history(tid, engine, limit=12)
    if sql_hist:
        return sql_hist

    if cached and isinstance(cached.get("messages"), list):
        stripped = _strip_thoughts_from_contents(list(cached["messages"]))
        return _sanitize_gemini_contents(stripped, max_messages=12, allow_trailing_fn_resp=False)
    return []


def stream_gemini_ask(
    prompt: str,
    *,
    model_id: str = "gemini-4-hydrogen",
    thread_id: str = "",
    session_id: str = "",
    context: dict | None = None,
    audio: dict[str, Any] | None = None,
    images: list[dict[str, Any]] | None = None,
    engine: Any = None,
    news_service: Any = None,
    action_broker: Any = None,
    read_only: bool = False,
):
    """使用 Google AI Studio Gemini 4 执行真流式多模态对话 + 进程内 21 项系统操控。"""
    from ibkr_engine import gemini_live as _gl
    from ibkr_engine.codex_ai import _TOOL_LABELS

    clean_prompt = (prompt or "").strip()
    has_media = bool(audio or images)
    if not clean_prompt and not has_media:
        yield _sse_json({"type": "error", "error": "指令不能为空"})
        return

    api_key = _gl.get_gemini_api_key()
    if not api_key:
        yield _sse_json({"type": "error", "error": "尚未配置 Gemini API Key，请切换回 Codex 或配置密钥"})
        return

    primary_mid = model_id if model_id in _gl.ALLOWED_GEMINI_MODELS else "gemini-4-hydrogen"
    fallback_chain = [primary_mid] + [
        m for m in ("gemini-4-hydrogen", "gemini-3.5-flash-lite") if m != primary_mid
    ]

    raw_tid = (session_id or thread_id or "").strip()
    tid = raw_tid if raw_tid and raw_tid.startswith(("gm_", "cdx_", "lc_", "ai_")) else "gm_" + secrets.token_hex(10)
    start_ver = get_gemini_thread_version(tid)

    yield _sse_json({"type": "thread", "thread_id": tid, "session_id": tid})
    yield _sse_json({"type": "status", "text": f"正在连接 {primary_mid}..."})

    turn_messages = _load_gemini_history(tid, primary_mid, engine)
    ctx_line = format_context_banner(context)
    is_voice_audio_turn = bool(isinstance(audio, dict) and audio.get("data") and not clean_prompt)
    voice_env: Any = None
    if is_voice_audio_turn:
        from ibkr_engine.voice_lexicon import AudioStreamEnvelope, build_stock_voice_lexicon_prompt
        from ibkr_engine.voice_wake import DEFAULT_WAKE_KEYWORD, load_wake_config

        wake_kw = str((load_wake_config(getattr(getattr(engine, "cfg", None), "data_dir", None)) or {}).get("keyword") or DEFAULT_WAKE_KEYWORD)
        prompt_body = build_stock_voice_lexicon_prompt(engine, context=context, wake_keyword=wake_kw, read_only=read_only)
        voice_env = AudioStreamEnvelope(wake_keyword=wake_kw, read_only=read_only)
    else:
        prompt_body = clean_prompt or "请理解附带的语音或图片信息，并直接调用工具查数或执行。"
    user_parts: list[dict[str, Any]] = [{"text": f"{ctx_line}{prompt_body}"}]
    attachments_meta: list[dict[str, Any]] = []
    if isinstance(audio, dict) and audio.get("data") and audio.get("mime_type"):
        user_parts.append({"inlineData": {"mimeType": str(audio["mime_type"]), "data": str(audio["data"])}})
        attachments_meta.append(
            {"kind": "audio", "mime_type": str(audio["mime_type"]), "bytes": int(audio.get("bytes") or 0)}
        )
    for img in (images or []):
        if isinstance(img, dict) and img.get("data") and img.get("mime_type"):
            user_parts.append({"inlineData": {"mimeType": str(img["mime_type"]), "data": str(img["data"])}})
            attachments_meta.append(
                {"kind": "image", "mime_type": str(img["mime_type"]), "bytes": int(img.get("bytes") or 0)}
            )
    turn_messages.append({"role": "user", "parts": user_parts})

    sys_guide = build_system_prompt("text")
    run_id, _ = _gl._start_broker_run(action_broker, session_id=tid, provider=primary_mid)
    if action_broker is not None and run_id and isinstance(context, dict) and callable(getattr(action_broker, "set_run_active_preview", None)):
        action_broker.set_run_active_preview(run_id, str(context.get("active_preview_id") or ""))
    decls = _gl.build_gemini_function_declarations(for_live=False)
    if read_only:
        decls = [d for d in decls if str(d.get("name") or "") not in ACTION_TOOL_NAMES]
    proxy_url = _gl._resolve_external_proxy()
    client_kwargs: dict[str, Any] = {"timeout": 60.0, "headers": {"x-goog-api-key": api_key}}
    if proxy_url:
        client_kwargs["proxy"] = proxy_url

    active_mid = primary_mid
    emitted_any_output = False
    emitted_text_output = False
    assistant_full_chunks: list[str] = []
    tools_used: list[dict[str, str]] = []
    executed_tool_summaries: list[str] = []
    initial_user_msg = copy.deepcopy(turn_messages[-1])
    completed_ok = False
    healed_400_once = False
    saw_write_or_modal = False

    active_client: Any = None
    try:
        with borrow_gemini_http_client(_gl.httpx, client_kwargs, api_key=api_key) as (client, req_hdrs):
            active_client = client
            for _step in range(6):
                step_parts: list[dict[str, Any]] = []
                fcalls: list[dict[str, Any]] = []
                cand_list = [active_mid] if emitted_any_output else (
                    [active_mid] + [m for m in fallback_chain if m != active_mid]
                )
                stream_ok = False
                last_err_text = ""

                for cand_mid in cand_list:
                    while True:
                        base_contents = _sanitize_gemini_contents(turn_messages, max_messages=24, allow_trailing_fn_resp=True)
                        req_contents = base_contents if cand_mid == active_mid else _sanitize_gemini_contents(_strip_thoughts_from_contents(base_contents), max_messages=24, allow_trailing_fn_resp=True)
                        req_body: dict[str, Any] = {
                            "systemInstruction": {"parts": [{"text": sys_guide}]},
                            "contents": req_contents,
                            "tools": [{"functionDeclarations": decls}],
                        }
                        tlevel = _gl._THINKING_LEVEL_BY_MODEL.get(cand_mid)
                        if tlevel:
                            req_body["generationConfig"] = {"thinkingConfig": {"thinkingLevel": tlevel}}

                        cand_url = f"https://generativelanguage.googleapis.com/v1beta/models/{cand_mid}:streamGenerateContent"
                        step_parts = []
                        fcalls = []
                        retry_clean_400 = False
                        continue_next_cand = False
                        stream_kw: dict[str, Any] = {"params": {"alt": "sse"}, "json": req_body}
                        if req_hdrs is not None:
                            stream_kw["headers"] = req_hdrs
                        with client.stream("POST", cand_url, **stream_kw) as resp:
                            if resp.status_code in (429, 503, 404) and not emitted_any_output and cand_mid != cand_list[-1]:
                                _ = resp.read()
                                log.warning("Gemini 模型 %s 返回 HTTP %s，降级切换下一备选模型", cand_mid, resp.status_code)
                                continue_next_cand = True
                            elif resp.status_code == 400 and not emitted_text_output and not healed_400_once and len(turn_messages) > 1:
                                err_bytes = resp.read()
                                log.warning(
                                    "Gemini 会话 %s 返回 HTTP 400，自动洗库重置为纯文本历史并重试一次：%s",
                                    tid,
                                    _gl._redact_live_err(err_bytes.decode("utf-8", errors="replace"), api_key)[:160],
                                )
                                healed_400_once = True
                                fresh_inv, next_ver = _invalidate_gemini_thread_if_fresh(tid, start_ver)
                                if fresh_inv:
                                    start_ver = next_ver
                                clean_sql = _load_sqlite_text_history(tid, engine, limit=12)
                                if executed_tool_summaries:
                                    tool_ctx = "\n".join(executed_tool_summaries[-6:])
                                    retry_user = {
                                        "role": "user",
                                        "parts": [{"text": f"{ctx_line}{prompt_body}\n\n[已执行的工具结果，请直接总结回答，勿重复调用工具]\n{tool_ctx}"}],
                                    }
                                    turn_messages = clean_sql + [retry_user]
                                else:
                                    turn_messages = clean_sql + [initial_user_msg]
                                retry_clean_400 = True
                            elif resp.status_code != 200:
                                err_bytes = resp.read()
                                detail = _gl._redact_live_err(err_bytes.decode("utf-8", errors="replace"), api_key)
                                last_err_text = f"Gemini 接口返回 HTTP {resp.status_code}：{detail[:200]}"
                            else:
                                active_mid = cand_mid
                                stream_ok = True
                                for raw_line in resp.iter_lines():
                                    line = raw_line.strip()
                                    if not line.startswith("data:"):
                                        continue
                                    payload_str = line[5:].strip()
                                    if not payload_str or payload_str == "[DONE]":
                                        continue
                                    try:
                                        chunk_obj = json.loads(payload_str)
                                    except json.JSONDecodeError:
                                        continue
                                    cands = chunk_obj.get("candidates") or []
                                    if not cands:
                                        continue
                                    parts = ((cands[0].get("content") or {}).get("parts")) or []
                                    for p in parts:
                                        if not isinstance(p, dict):
                                            continue
                                        if "text" in p and p.get("text") and not p.get("thought"):
                                            txt = str(p["text"])
                                            emitted_any_output = True
                                            emitted_text_output = True
                                            if voice_env is not None:
                                                for ev_out in voice_env.feed(txt):
                                                    if ev_out.get("type") == "delta" and ev_out.get("text"):
                                                        assistant_full_chunks.append(str(ev_out["text"]))
                                                    yield _sse_json(ev_out)
                                            else:
                                                assistant_full_chunks.append(txt)
                                                yield _sse_json({"type": "delta", "text": txt})
                                        if "functionCall" in p and isinstance(p["functionCall"], dict):
                                            fcalls.append(p["functionCall"])
                                        if set(p.keys()) == {"text"} and step_parts and set(step_parts[-1].keys()) == {"text"}:
                                            step_parts[-1]["text"] += str(p.get("text") or "")
                                        else:
                                            step_parts.append(copy.deepcopy(p))
                        if retry_clean_400:
                            continue
                        break
                    if continue_next_cand:
                        continue
                    break

                if not stream_ok:
                    yield _sse_json({"type": "error", "error": last_err_text or "Gemini 未返回有效候选结果"})
                    break

                if step_parts:
                    turn_messages.append({"role": "model", "parts": step_parts})

                if not fcalls:
                    _store_gemini_thread_if_fresh(tid, start_ver, {"model": active_mid, "messages": _compact_thread_for_ram(turn_messages)})
                    completed_ok = True
                    break

                fn_resp_parts = []
                all_term_ok = bool(fcalls) and not read_only
                saw_term_ui = False
                last_term_msg, last_term_heard = "", ""
                for fc in fcalls:
                    fname = str(fc.get("name") or "")
                    fargs = fc.get("args") if isinstance(fc.get("args"), dict) else {}
                    zh = _TOOL_LABELS.get(fname, fname or "系统功能")
                    verb = "正在切换" if fname in PURE_UI_TOOL_NAMES else ("正在执行" if fname in ACTION_TOOL_NAMES else "正在读取")
                    emitted_any_output = True
                    yield _sse_json({"type": "status", "text": f"{verb}：{zh}..."})
                    if read_only and fname in ACTION_TOOL_NAMES:
                        res_obj = {"ok": False, "error": "当前为免唤醒只读追问窗口，禁止发起下单或改撤操作，请先重新唤醒旺财"}
                    else:
                        res_obj = _gl._exec_tool_inproc(engine, news_service, action_broker, run_id, fname, fargs)
                    if fname in ACTION_TOOL_NAMES and not read_only:
                        saw_write_or_modal = True
                    if fname not in TERMINAL_FAST_TOOLS or not (isinstance(res_obj, dict) and res_obj.get("ok") is True):
                        all_term_ok = False
                    else:
                        last_term_msg = str(res_obj.get("message") or last_term_msg).strip()
                        last_term_heard = str(fargs.get("utterance") or fargs.get("note") or fargs.get("symbol") or last_term_heard).strip()
                    tools_used.append({"tool": fname, "label": zh})
                    executed_tool_summaries.append(f"- {fname}: {json.dumps(res_obj, ensure_ascii=False)[:600]}")
                    yield _sse_json({"type": "tool_done", "tool": fname, "label": zh})
                    if action_broker is not None and run_id:
                        for ui_ev in action_broker.drain_events(run_id):
                            if ui_ev.get("type") == "confirm_card" or any(ui_ev.get(k) for k in ("open_order_modal", "open_order_preview", "open_order_action_preview", "open_order_ticket", "close_order_preview")):
                                saw_write_or_modal = True
                                saw_term_ui = True
                            elif ui_ev.get("type") == "ui_action" and any(ui_ev.get(k) for k in ("navigate", "ui_control")):
                                saw_term_ui = True
                            yield _sse_json(ui_ev)
                    resp_body: dict[str, Any] = {"functionResponse": {"name": fname, "response": {"result": res_obj}}}
                    if "id" in fc and fc["id"] is not None:
                        resp_body["functionResponse"]["id"] = fc["id"]
                    fn_resp_parts.append(resp_body)

                turn_messages.append({"role": "user", "parts": fn_resp_parts})
                if all_term_ok and saw_term_ui:
                    if voice_env is not None and not voice_env.heard_emitted and last_term_heard:
                        voice_env.heard_text = last_term_heard
                        voice_env.heard_emitted = True
                        yield _sse_json({"type": "heard", "text": last_term_heard})
                    summary_txt = last_term_msg or "已为您处理并弹出核对窗口。"
                    if not assistant_full_chunks:
                        assistant_full_chunks.append(summary_txt)
                        yield _sse_json({"type": "delta", "text": summary_txt})
                    turn_messages.append({"role": "model", "parts": [{"text": summary_txt}]})
                    _store_gemini_thread_if_fresh(tid, start_ver, {"model": active_mid, "messages": _compact_thread_for_ram(turn_messages)})
                    completed_ok = True
                    break
                yield _sse_json({"type": "status", "text": "正在整理结论..."})
            else:
                _store_gemini_thread_if_fresh(tid, start_ver, {"model": active_mid, "messages": _compact_thread_for_ram(turn_messages)})
                completed_ok = True
            if completed_ok and voice_env is not None:
                for fin_ev in voice_env.finalize(has_tools=bool(tools_used), has_write_or_modal=saw_write_or_modal):
                    if fin_ev.get("type") == "delta" and fin_ev.get("text"):
                        assistant_full_chunks.append(str(fin_ev["text"]))
                    yield _sse_json(fin_ev)
    except Exception as exc:
        if isinstance(exc, (_gl.httpx.RemoteProtocolError, _gl.httpx.ConnectError)):
            evict_gemini_http_client(proxy_url, failed_client=active_client)
        safe_err = _gl._redact_live_err(exc, api_key)
        log.warning("Gemini 流式调用异常（%s）：%s", type(exc).__name__, safe_err[:200])
        yield _sse_json({"type": "error", "error": f"Gemini 调用异常：{safe_err[:160]}"})
    finally:
        if action_broker is not None and run_id:
            action_broker.finish_run(run_id)
        skip_persist = bool(voice_env is not None and voice_env.ctrl_action in {"empty", "stop", "error"} and not tools_used)
        if not skip_persist and (completed_ok or assistant_full_chunks or tools_used):
            _gl._persist_ai_turn(
                engine, session_id=tid, provider=active_mid,
                user_text=clean_prompt or (voice_env.heard_text if voice_env is not None else ""),
                assistant_text="".join(assistant_full_chunks).strip(), attachments_meta=attachments_meta, tools=tools_used,
            )

    yield _sse_json({"type": "done"})
