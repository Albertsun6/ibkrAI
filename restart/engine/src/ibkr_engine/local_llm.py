"""本机 OpenAI 兼容大模型客户端（对接 llama-server --jinja 等本地服务），输出与 Codex / Gemini 统一的 SSE 事件流。"""

from __future__ import annotations

import json
import logging
import os
import secrets
import shutil
import threading
from typing import Any, Collection, Iterator
from urllib.parse import urlsplit

import httpx

from ibkr_engine.ai_tools_core import build_system_prompt, format_context_banner
from ibkr_engine.gemini_live import _exec_tool_inproc, _sse_json
from ibkr_engine.mcp_readonly import ACTION_TOOL_NAMES, PURE_UI_TOOL_NAMES, TOOLS, active_tools

DEFAULT_LOCAL_LLM_URL = "http://127.0.0.1:18080/v1"
DEFAULT_LOCAL_LLM_MODEL = "local-model"
_LOCAL_THREADS: dict[str, list[dict[str, Any]]] = {}
_LOCAL_THREADS_LOCK = threading.Lock()
_LOCAL_THREADS_MAX = 50
log = logging.getLogger("ibkr_engine")


def _save_local_thread(tid: str, messages: list[dict[str, Any]]) -> None:
    with _LOCAL_THREADS_LOCK:
        _LOCAL_THREADS[tid] = messages[-18:]
        while len(_LOCAL_THREADS) > _LOCAL_THREADS_MAX:
            oldest = next(iter(_LOCAL_THREADS))
            _LOCAL_THREADS.pop(oldest, None)


def local_llm_config() -> dict[str, str]:
    base_url = (os.environ.get("IBKR_ENGINE_LOCAL_LLM_URL") or DEFAULT_LOCAL_LLM_URL).strip().rstrip("/")
    model = (os.environ.get("IBKR_ENGINE_LOCAL_LLM_MODEL") or DEFAULT_LOCAL_LLM_MODEL).strip()
    api_key = (os.environ.get("IBKR_ENGINE_LOCAL_LLM_KEY") or "sk-local").strip()
    return {"base_url": base_url, "model": model, "api_key": api_key}


_LLAMA_SERVER_FALLBACK_PATHS: tuple[str, ...] = (
    "/opt/homebrew/bin/llama-server",
    "/usr/local/bin/llama-server",
)


def _find_llama_server() -> str:
    """探测 llama-server 可执行文件，兼容 launchd 精简 PATH 环境。"""
    found = shutil.which("llama-server")
    if found:
        return found
    for candidate in _LLAMA_SERVER_FALLBACK_PATHS:
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return ""


def _is_loopback_url(url: str) -> bool:
    host = (urlsplit(url).hostname or "").strip().lower()
    return host in {"127.0.0.1", "localhost", "::1"}


def local_llm_status(*, probe_timeout: float = 0.25) -> dict[str, Any]:
    cfg = local_llm_config()
    base = cfg["base_url"]
    llama_bin = _find_llama_server()
    if not _is_loopback_url(base):
        return {
            "ok": False,
            "ready": False,
            "url": base,
            "llama_server_found": bool(llama_bin),
            "models": [],
            "error": "本地模型地址仅允许本机回环 (127.0.0.1 / localhost)",
        }
    try:
        with httpx.Client(timeout=probe_timeout, trust_env=False) as client:
            resp = client.get(f"{base}/models")
            if resp.status_code == 200:
                data = resp.json() if resp.content else {}
                items = [str(m.get("id") or "") for m in (data.get("data") or []) if isinstance(m, dict) and m.get("id")]
                return {
                    "ok": True,
                    "ready": True,
                    "url": base,
                    "llama_server_found": bool(llama_bin),
                    "models": items,
                }
    except Exception:
        pass
    return {
        "ok": True,
        "ready": False,
        "url": base,
        "llama_server_found": bool(llama_bin),
        "models": [],
    }


def build_openai_tools(
    allowed_tools: Collection[str] | None = None,
    *,
    context: dict | None = None,
    prompt: str = "",
) -> list[dict[str, Any]]:
    from ibkr_engine.ai_ui_catalog import build_ui_control_tool_schema, is_ui_control_enabled

    allowed_set = set(allowed_tools) if allowed_tools is not None else None
    ui_on = is_ui_control_enabled()
    cur_page = str((context or {}).get("page") or "")
    out: list[dict[str, Any]] = []
    for t in active_tools():
        tname = t["name"]
        if tname == "ui_control" and not ui_on:
            continue
        if allowed_set is not None and tname not in allowed_set:
            continue
        spec = build_ui_control_tool_schema(page=cur_page, prompt=prompt, scoped=True) if tname == "ui_control" else t
        out.append(
            {
                "type": "function",
                "function": {
                    "name": spec["name"],
                    "description": spec["description"],
                    "parameters": spec.get("inputSchema") or {"type": "object", "properties": {}},
                },
            }
        )
    return out


_openai_tools = build_openai_tools


def stream_local_llm_ask(
    prompt: str,
    *,
    model_id: str = "",
    thread_id: str = "",
    context: dict | None = None,
    engine: Any = None,
    news_service: Any = None,
    action_broker: Any = None,
    allowed_tools: Collection[str] | None = None,
    timeout_sec: float = 60.0,
) -> Iterator[str]:
    from ibkr_engine.codex_ai import _TOOL_LABELS

    clean_prompt = (prompt or "").strip()
    if not clean_prompt:
        yield _sse_json({"type": "error", "error": "指令不能为空"})
        return

    cfg = local_llm_config()
    base = cfg["base_url"]
    if not _is_loopback_url(base):
        yield _sse_json({"type": "error", "error": f"安全拦截：本地模型仅允许连接本机回环地址，当前为 {base}"})
        return

    chosen_model = (model_id or "").strip()
    if not chosen_model or chosen_model == "local-llm":
        chosen_model = cfg["model"]

    tid = (thread_id or "").strip()
    if not tid or not tid.startswith("lc_") or tid not in _LOCAL_THREADS:
        tid = "lc_" + secrets.token_hex(10)
        if len(_LOCAL_THREADS) > 50:
            _LOCAL_THREADS.pop(next(iter(_LOCAL_THREADS)), None)
        _LOCAL_THREADS[tid] = []

    yield _sse_json({"type": "thread", "thread_id": tid})
    yield _sse_json({"type": "status", "text": "正在调用本地模型思考..."})

    ctx_line = format_context_banner(context)

    all_tool_names = {t["name"] for t in TOOLS}
    restricted_mode = allowed_tools is not None
    effective_allowed = (
        frozenset(name for name in allowed_tools if name in all_tool_names)
        if restricted_mode
        else frozenset(all_tool_names)
    )

    sys_guide = build_system_prompt("local", restricted_local=restricted_mode)

    history = _LOCAL_THREADS[tid]
    messages: list[dict[str, Any]] = [{"role": "system", "content": sys_guide}] + list(history[-16:])
    messages.append({"role": "user", "content": f"{ctx_line}{clean_prompt}"})

    run_id = ""
    if action_broker is not None:
        try:
            run_id, _ = action_broker.start_run(provider="local", require_confirm_for_writes=True)
        except TypeError:
            run_id, _ = action_broker.start_run()
        if run_id and isinstance(context, dict) and callable(getattr(action_broker, "set_run_active_preview", None)):
            action_broker.set_run_active_preview(run_id, str(context.get("active_preview_id") or ""))

    tools_payload = build_openai_tools(
        allowed_tools=effective_allowed if restricted_mode else None,
        context=context,
        prompt=clean_prompt,
    )
    headers = {"Authorization": f"Bearer {cfg['api_key']}"}

    try:
        with httpx.Client(timeout=timeout_sec, trust_env=False) as client:
            for _step in range(6):
                req_body = {
                    "model": chosen_model,
                    "messages": messages,
                    "tools": tools_payload,
                    "tool_choice": "auto",
                    "temperature": 0.2,
                }
                resp = client.post(f"{base}/chat/completions", headers=headers, json=req_body)
                if resp.status_code != 200:
                    yield _sse_json(
                        {"type": "error", "error": f"本地模型返回 HTTP {resp.status_code}：{resp.text[:160]}"}
                    )
                    break
                data = resp.json()
                choice = (data.get("choices") or [{}])[0]
                msg = choice.get("message") or {}
                messages.append(msg)

                tool_calls = msg.get("tool_calls") or []
                content = str(msg.get("content") or "").strip()
                if content and not tool_calls:
                    yield _sse_json({"type": "message", "text": content})
                    _save_local_thread(tid, messages)
                    break

                if content:
                    yield _sse_json({"type": "message", "text": content})

                if not tool_calls:
                    _save_local_thread(tid, messages)
                    break

                for tc in tool_calls:
                    fn_obj = tc.get("function") or {}
                    fname = str(fn_obj.get("name") or "").strip()
                    raw_args = fn_obj.get("arguments")
                    tc_id = str(tc.get("id") or f"call_{secrets.token_hex(4)}")
                    if fname not in effective_allowed:
                        err_msg = (
                            f"Auto 模式下本地模型无权调用 {fname}，请切换云端处理"
                            if restricted_mode
                            else f"工具未授权或不存在: {fname}"
                        )
                        res_obj = {"ok": False, "error": err_msg}
                    else:
                        if isinstance(raw_args, dict):
                            fargs = raw_args
                        elif isinstance(raw_args, str) and raw_args.strip():
                            try:
                                parsed_args = json.loads(raw_args)
                                fargs = parsed_args if isinstance(parsed_args, dict) else {}
                            except json.JSONDecodeError as exc:
                                fargs = None
                                res_obj = {"ok": False, "error": f"工具参数 JSON 解析失败: {exc}"}
                        else:
                            fargs = {}
                        if fargs is not None:
                            zh = _TOOL_LABELS.get(fname, fname or "系统功能")
                            verb = "正在切换" if fname in PURE_UI_TOOL_NAMES else ("正在执行" if fname in ACTION_TOOL_NAMES else "正在读取")
                            yield _sse_json({"type": "tool_start", "tool": fname, "label": zh})
                            yield _sse_json({"type": "status", "text": f"{verb}：{zh}..."})
                            call_broker = action_broker if (fname in effective_allowed) else None
                            if fname == "ui_control" and isinstance(context, dict):
                                fargs = dict(fargs)
                                fargs["_context"] = context
                            res_obj = _exec_tool_inproc(engine, news_service, call_broker, run_id, fname, fargs)
                            yield _sse_json({"type": "tool_done", "tool": fname, "label": zh})
                            if call_broker is not None and run_id:
                                for ui_ev in call_broker.drain_events(run_id):
                                    yield _sse_json(ui_ev)
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc_id,
                            "content": json.dumps(res_obj, ensure_ascii=False),
                        }
                    )
                yield _sse_json({"type": "status", "text": "本地模型正在整理结果..."})
            else:
                _save_local_thread(tid, messages)
    except (httpx.ConnectError, httpx.TimeoutException):
        yield _sse_json(
            {
                "type": "error",
                "error": (
                    f"未检测到本地大模型服务（{base}）。"
                    "请先准备 .gguf 模型并运行 restart/engine/scripts/local_llm.sh 启动 llama-server，"
                    "或点击模型选择器切换为 Gemini / Codex。"
                ),
            }
        )
    except Exception as exc:
        log.exception("本地模型调用异常")
        yield _sse_json({"type": "error", "error": f"本地模型调用异常：{str(exc)[:160]}"})
    finally:
        if action_broker is not None and run_id:
            action_broker.finish_run(run_id)

    yield _sse_json({"type": "done"})
