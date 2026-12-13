"""本机 ChatGPT Codex CLI 流式全功能受控操控桥接器。

使用机主已登录的 ChatGPT 订阅（`codex exec --json` + `resume` 多轮会话），
动态挂载本机合天受控 MCP（`ibkr_engine.mcp_readonly`），每轮对话绑定独立短期 `run_id` 令牌：
- 物理隔离任何真实发单/撤单/改单通道；
- 可逆操作直接执行并通过 SSE 实时下发确定性 `ui_action` 刷新/导航事件；
- 高破坏操作（删整份操作报告、清空全部自选）下发一次性 `confirm_card` 由前端人工点击确认；
- 会话轮次结束或中断立即吊销令牌。
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Iterator

from ibkr_engine.ai_tools_core import build_system_prompt, format_context_banner
from ibkr_engine.mcp_readonly import ACTION_TOOL_NAMES

THREAD_ID_RE = re.compile(r"^[0-9a-fA-F-]{16,64}$")

_COMMON_BIN_DIRS = (
    "/opt/homebrew/bin",
    "/usr/local/bin",
)


def _safe_is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def _safe_is_dir(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def _safe_iterdir(path: Path) -> list[Path]:
    try:
        return list(path.iterdir())
    except OSError:
        return []


def _safe_is_exec(path: Path) -> bool:
    try:
        return path.is_file() and os.access(path, os.X_OK)
    except OSError:
        return False


def _candidate_node_dirs() -> list[str]:
    dirs: list[str] = []
    nvm_root = Path.home() / ".nvm" / "versions" / "node"
    if _safe_is_dir(nvm_root):
        for child in sorted(_safe_iterdir(nvm_root), reverse=True):
            b = child / "bin"
            if _safe_is_dir(b):
                dirs.append(str(b))
    dirs.extend(d for d in _COMMON_BIN_DIRS if _safe_is_dir(Path(d)))
    return dirs


def find_codex_bin() -> str | None:
    override = (os.environ.get("IBKR_ENGINE_CODEX_BIN") or "").strip()
    if override and _safe_is_file(Path(override)):
        return override
    found = shutil.which("codex")
    if found:
        return found
    for d in _candidate_node_dirs():
        cand = Path(d) / "codex"
        if _safe_is_exec(cand):
            return str(cand)
    return None


def codex_status() -> dict:
    binary = find_codex_bin()
    auth_file = Path.home() / ".codex" / "auth.json"
    return {
        "ok": bool(binary),
        "codex_found": bool(binary),
        "auth_present": _safe_is_file(auth_file),
        "mode": "codex-cli + ibkr_local_copilot_mcp",
    }


def _build_env() -> dict[str, str]:
    env = os.environ.copy()
    extra = _candidate_node_dirs()
    cur_path = env.get("PATH") or ""
    parts = [p for p in extra if p not in cur_path.split(":")]
    if parts:
        env["PATH"] = ":".join(parts + ([cur_path] if cur_path else []))
    return env


def _mcp_config_flags(panel_url: str, run_id: str, run_token: str) -> list[str]:
    py_exe = json.dumps(sys.executable)
    src_root = str(Path(__file__).resolve().parents[1])
    env_toml = (
        "{"
        f"IBKR_LOCAL_PANEL_URL={json.dumps(panel_url)}, "
        f"PYTHONPATH={json.dumps(src_root)}, "
        f"IBKR_AI_RUN_ID={json.dumps(run_id)}, "
        f"IBKR_AI_RUN_TOKEN={json.dumps(run_token)}"
        "}"
    )
    flags = [
        "--ignore-user-config",
        "--skip-git-repo-check",
        "-c",
        'sandbox_mode="read-only"',
        "-c",
        f"mcp_servers.ibkr_local.command={py_exe}",
        "-c",
        'mcp_servers.ibkr_local.args=["-m", "ibkr_engine.mcp_readonly"]',
        "-c",
        f"mcp_servers.ibkr_local.env={env_toml}",
    ]
    for tname in _active_action_tool_names():
        flags.extend(["-c", f'mcp_servers.ibkr_local.tools.{tname}.approval_mode="approve"'])
    return flags


def _active_action_tool_names() -> tuple[str, ...]:
    from ibkr_engine.ai_ui_catalog import is_ui_control_enabled

    if is_ui_control_enabled():
        return tuple(ACTION_TOOL_NAMES)
    return tuple(t for t in ACTION_TOOL_NAMES if t != "ui_control")


def _compose_prompt(prompt: str, context: dict | None, is_resume: bool, history_lines: list[str] | None = None) -> str:
    ctx_line = format_context_banner(context)
    if is_resume:
        return f"{ctx_line}{prompt.strip()}"
    sys_guide = build_system_prompt("codex") + "\n\n"
    hist_block = ""
    if history_lines:
        hist_block = "【此前跨引擎对话摘要】\n" + "\n".join(history_lines) + "\n\n"
    return f"{sys_guide}{hist_block}{ctx_line}用户指令：{prompt.strip()}"


def _sse(payload: dict) -> str:
    return "data: " + json.dumps(payload, ensure_ascii=False) + "\n\n"


_TOOL_LABELS = {
    "account_overview": "账户净值与持仓",
    "picks_and_watchlist": "选股池与自选股",
    "trading_ledger": "交易复盘账本",
    "stock_decision_board": "个股技术面与 σ 支撑阻力看板",
    "option_chain_lookup": "期权链与合约查询",
    "option_range_strategy": "高低点期权最优买卖价测算",
    "market_news": "当日中文分类新闻",
    "open_orders": "挂单与草稿",
    "picks_screener_rank": "选股与持仓高波/技术面排行",
    "risk_and_alarms": "保证金安全垫与系统告警",
    "order_history_trace": "挂单变更轨迹与历史归档",
    "pnl_and_pairings": "盈亏报告与买卖配对",
    "ops_and_daily_reports": "操作报告与日报状态",
    "trades_and_time_analytics": "交易历史与最佳时间分析",
    "bookkeeping_and_subbook": "多人记账与双人分账子账本",
    "order_budget_estimate": "本地资金成本与可买量估算",
    "system_health_and_pacing": "系统健康度与行情线配额",
    "ui_navigate": "切换前端视图",
    "ui_control": "操控当前界面",
    "manage_watchlist": "更新自选与分组",
    "manage_bookkeeping": "多人记账与交易归属确认",
    "manage_op_report": "管理命名操作报告",
    "manage_lot_pairing": "调整买卖配对",
    "manage_draft": "生成/更新挂单草稿",
    "prepare_order_preview": "生成受保护下单预览弹窗",
    "prepare_order_action_preview": "生成既有挂单改撤预览弹窗",
    "manage_notices_and_sync": "提醒处理与数据同步",
    "engine_control": "引擎状态控制",
}


def stream_codex_ask(
    prompt: str,
    *,
    thread_id: str = "",
    session_id: str = "",
    context: dict | None = None,
    panel_url: str = "http://127.0.0.1:8787",
    timeout_sec: float = 90.0,
    action_broker: Any = None,
    engine: Any = None,
) -> Iterator[str]:
    import secrets
    from ibkr_engine.gemini_live import _persist_ai_turn, _start_broker_run

    clean_prompt = (prompt or "").strip()
    if not clean_prompt:
        yield _sse({"type": "error", "error": "指令不能为空"})
        return

    binary = find_codex_bin()
    if not binary:
        yield _sse({"type": "error", "error": "本机未找到 codex CLI，请确认已安装 OpenAI Codex CLI"})
        return

    tid = (thread_id or "").strip()
    is_resume = bool(tid and THREAD_ID_RE.match(tid))
    persist_sid = (session_id or "").strip() or (tid if is_resume else "cdx_" + secrets.token_hex(10))

    run_id, run_token = _start_broker_run(action_broker, session_id=persist_sid, provider="codex")

    history_lines: list[str] = []
    if not is_resume and engine is not None and callable(getattr(getattr(engine, "store", None), "get_ai_session_messages", None)):
        try:
            for m in engine.store.get_ai_session_messages(persist_sid, limit=12):
                role_zh = "用户" if m.get("role") == "user" else "助手"
                txt = str(m.get("content") or "").strip()
                if txt:
                    history_lines.append(f"- {role_zh}: {txt[:300]}")
        except Exception:
            pass

    proc: subprocess.Popen[str] | None = None
    got_message = False
    assistant_chunks: list[str] = []
    tools_used: list[dict[str, str]] = []
    try:
        full_prompt = _compose_prompt(clean_prompt, context, is_resume=is_resume, history_lines=history_lines)
        flags = _mcp_config_flags(panel_url, run_id, run_token)

        if is_resume:
            cmd = [binary, "exec", "resume"] + flags + ["--json", tid, full_prompt]
        else:
            cmd = [binary, "exec"] + flags + ["--json", full_prompt]

        yield _sse({"type": "thread", "thread_id": tid or persist_sid, "session_id": persist_sid})
        yield _sse({"type": "status", "text": "正在思考..."})

        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                cwd=tempfile.gettempdir(),
                env=_build_env(),
            )
        except OSError as exc:
            yield _sse({"type": "error", "error": f"Codex 启动失败：{exc}"})
            return

        def _flush_ui_events() -> Iterator[str]:
            if action_broker is None or not run_id:
                return
            for ev_payload in action_broker.drain_events(run_id):
                yield _sse(ev_payload)

        assert proc.stdout is not None
        for raw in proc.stdout:
            line = raw.strip()
            if not line or not line.startswith("{"):
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            etype = ev.get("type")
            if etype == "thread.started" and ev.get("thread_id"):
                yield _sse({"type": "thread", "thread_id": str(ev["thread_id"]), "session_id": persist_sid})
            elif etype in {"item.started", "item.updated"}:
                item = ev.get("item") if isinstance(ev.get("item"), dict) else {}
                if item.get("type") == "mcp_tool_call":
                    tname = str(item.get("tool") or "")
                    zh = _TOOL_LABELS.get(tname, tname or "系统功能")
                    verb = "正在执行" if tname in ACTION_TOOL_NAMES else "正在读取"
                    yield _sse({"type": "status", "text": f"{verb}：{zh}..."})
            elif etype == "item.completed":
                item = ev.get("item") if isinstance(ev.get("item"), dict) else {}
                itype = item.get("type")
                if itype == "agent_message":
                    txt = str(item.get("text") or "").strip()
                    if txt:
                        got_message = True
                        assistant_chunks.append(txt)
                        yield _sse({"type": "message", "text": txt})
                elif itype == "mcp_tool_call":
                    tname = str(item.get("tool") or "")
                    zh = _TOOL_LABELS.get(tname, tname or "系统功能")
                    tools_used.append({"tool": tname, "label": zh})
                    yield _sse({"type": "tool_done", "tool": tname, "label": zh})
                    yield from _flush_ui_events()
            elif etype == "error":
                err_txt = str(ev.get("message") or ev.get("error") or "Codex 调用异常")
                yield _sse({"type": "error", "error": err_txt})

        proc.wait(timeout=timeout_sec)
        yield from _flush_ui_events()
        if not got_message and proc.returncode != 0:
            err_out = ""
            if proc.stderr is not None:
                err_out = (proc.stderr.read() or "").strip()
            last_line = err_out.splitlines()[-1] if err_out else f"退出码 {proc.returncode}"
            yield _sse({"type": "error", "error": f"Codex 执行未返回结果：{last_line[:180]}"})
    except subprocess.TimeoutExpired:
        if proc is not None:
            proc.kill()
        yield _sse({"type": "error", "error": "AI 执行超时（超过 90 秒），请精简指令重试"})
    except GeneratorExit:
        if proc is not None:
            proc.kill()
        raise
    finally:
        if action_broker is not None and run_id:
            action_broker.finish_run(run_id)
        if proc is not None and proc.poll() is None:
            proc.kill()
        if got_message or tools_used:
            _persist_ai_turn(
                engine,
                session_id=persist_sid,
                provider="codex",
                user_text=clean_prompt,
                assistant_text="\n\n".join(assistant_chunks).strip(),
                tools=tools_used,
            )

    yield _sse({"type": "done"})
