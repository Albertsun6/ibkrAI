#!/usr/bin/env python3
"""合天全站交互控件 AI 覆盖、存量清零门禁与定期沙盒 E2E 巡检（ADR-0025 二期）。

用法：
  python3 scripts/audit_ai_ui_coverage.py --check   # 提交期 CI 硬门禁：校验未分类控件为 ∅、零非法 action/exempt、交易弹窗零泄漏
  python3 scripts/audit_ai_ui_coverage.py --write   # 单向收口存量未分类控件 ID 快照（二期清零至 []）
  python3 scripts/audit_ai_ui_coverage.py --e2e     # 启动隔离 paper FakeBroker 沙盒 + 无头 Chrome 巡检全站 21 项动作、显式 ready 与 highlight_target
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_HTML = ROOT / "restart" / "engine" / "src" / "ibkr_engine" / "web" / "templates" / "dashboard.html"
STATIC_DIR = ROOT / "restart" / "engine" / "src" / "ibkr_engine" / "web" / "static"
BASELINE_PATH = ROOT / "scripts" / "ai_ui_unclassified_baseline.json"
ALLOWED_EXEMPT_REASONS = frozenset(
    {"order-boundary", "destructive", "pure-visual", "route-nav", "ai-input-guard"}
)
FORBIDDEN_ORDER_CONTROL_IDS = frozenset(
    {"orders-global-cancel", "books-global-cancel", "preset-save-btn", "preset-reset-btn"}
)
FORBIDDEN_ORDER_JS_FILES = (
    "order-modal.js",
    "order-modal-views.js",
    "order-ticket.js",
    "order-ticket-form.js",
    "order-ticket-opt.js",
    "order-ticket-v7.js",
)


class _ControlScanner(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.controls: list[dict[str, str]] = []
        self._occ: dict[str, int] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in {"button", "select"}:
            return
        amap = {k: (v or "") for k, v in attrs}
        if amap.get("id"):
            base_fp = f"{tag}#{amap['id']}"
        elif amap.get("data-nav"):
            base_fp = f"{tag}[data-nav={amap['data-nav']}]"
        elif amap.get("data-sort"):
            base_fp = f"{tag}[data-sort={amap['data-sort']}]"
        elif amap.get("data-action"):
            base_fp = f"{tag}[data-action={amap['data-action']}]"
        elif amap.get("name"):
            base_fp = f"{tag}[name={amap['name']}]"
        else:
            cls = ".".join(sorted(c for c in amap.get("class", "").split() if c)[:2]) or "anon"
            base_fp = f"{tag}.{cls}"
        cnt = self._occ.get(base_fp, 0) + 1
        self._occ[base_fp] = cnt
        fp = base_fp if cnt == 1 else f"{base_fp}#{cnt}"
        self.controls.append(
            {
                "fp": fp,
                "id": amap.get("id", ""),
                "action": amap.get("data-ai-action", "").strip(),
                "exempt": amap.get("data-ai-exempt", "").strip(),
            }
        )


def audit_controls() -> dict[str, Any]:
    sys.path.insert(0, str(ROOT / "restart" / "engine" / "src"))
    from ibkr_engine import ai_ui_catalog

    scanner = _ControlScanner()
    scanner.feed(DASHBOARD_HTML.read_text(encoding="utf-8"))

    valid_actions = set(ai_ui_catalog.ALL_ACTION_IDS)
    errors: list[str] = []
    classified_action: list[str] = []
    classified_exempt: list[str] = []
    unclassified: list[str] = []

    for c in scanner.controls:
        fp = c["fp"]
        act = c["action"]
        ex = c["exempt"]
        if c["id"] in FORBIDDEN_ORDER_CONTROL_IDS and act:
            errors.append(f"资金红线阻断：{fp} 严禁挂载 data-ai-action={act!r}")
        if act and ex:
            errors.append(f"标注冲突：{fp} 不能同时携带 data-ai-action 与 data-ai-exempt")
        elif act:
            if act not in valid_actions:
                errors.append(f"未知动作：{fp} 声明的 data-ai-action={act!r} 不在 ai_ui_catalog 中")
            classified_action.append(fp)
        elif ex:
            if ex not in ALLOWED_EXEMPT_REASONS:
                errors.append(
                    f"非法豁免原因：{fp} 的 data-ai-exempt={ex!r} 不在允许集合 {sorted(ALLOWED_EXEMPT_REASONS)} 中"
                )
            classified_exempt.append(fp)
        else:
            unclassified.append(fp)

    for js_name in (*FORBIDDEN_ORDER_JS_FILES, *sorted(p.name for p in STATIC_DIR.glob("auto-trade*.js"))):
        js_path = STATIC_DIR / js_name
        if js_path.is_file() and "data-ai-action" in js_path.read_text(encoding="utf-8"):
            errors.append(f"资金红线阻断：交易弹窗/票据模块 {js_name} 严禁出现 data-ai-action")

    return {
        "total": len(scanner.controls),
        "classified_action": sorted(classified_action),
        "classified_exempt": sorted(classified_exempt),
        "unclassified": sorted(unclassified),
        "errors": errors,
    }


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _launch_chromium(pw: Any) -> Any:
    try:
        return pw.chromium.launch(headless=True)
    except Exception:
        return pw.chromium.launch(channel="chrome", headless=True)


def _resolve_engine_python() -> str:
    if sys.version_info >= (3, 11):
        return sys.executable
    candidates = [
        ROOT / "restart" / "engine" / ".venv" / "bin" / "python",
        Path.home() / "code" / "ibkrAI" / "restart" / "engine" / ".venv" / "bin" / "python",
    ]
    for c in candidates:
        if c.is_file():
            return str(c)
    return sys.executable


_MUTATING_GIT_SUBCMDS = frozenset(
    {"fetch", "pull", "merge", "checkout", "reset", "rebase", "clean", "commit", "push", "tag", "stash", "switch", "restore", "cherry-pick", "revert", "am", "apply"}
)
_GIT_OPTS_WITH_VALUE = frozenset(
    {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env", "--exec-path"}
)


def _is_mutating_git_cmd(args: Any) -> bool:
    """识别含 -C 等带值参数的真实 git 写操作子命令（如 ['git', '-C', repo, 'fetch', ...]）。"""
    toks: list[str] = []
    if isinstance(args, (list, tuple)) and args:
        toks = [str(x) for x in args]
    elif isinstance(args, str):
        toks = args.strip().split()
    if not toks or Path(toks[0]).name.lower() != "git":
        return False
    i = 1
    while i < len(toks):
        t = toks[i]
        if t in _GIT_OPTS_WITH_VALUE:
            i += 2
            continue
        if any(t.startswith(opt + "=") for opt in _GIT_OPTS_WITH_VALUE if opt.startswith("--")):
            i += 1
            continue
        if t.startswith("-"):
            i += 1
            continue
        return t.lower() in _MUTATING_GIT_SUBCMDS
    return False


def _run_e2e_sandbox_server(port: int, db_dir: str) -> int:
    """内部子进程：在隔离临时目录中启动 paper FakeBroker FastAPI 沙盒（绝不触碰 8787 或真实钥匙串）。"""
    sys.path.insert(0, str(ROOT / "restart" / "engine" / "src"))
    for k in list(os.environ):
        if k.startswith("IBKR_ENGINE_") or k.startswith("IB_"):
            os.environ.pop(k, None)
    os.environ["IBKR_ENGINE_LOAD_DOTENV"] = "0"
    os.environ["IBKR_ENGINE_ACCOUNT_MODE"] = "paper"
    os.environ["IBKR_ENGINE_TRADING_ENABLED"] = "0"
    os.environ["IBKR_ENGINE_NEWS_MONITOR_DISABLE"] = "1"
    os.environ["IBKR_ENGINE_AUTO_UPGRADE"] = "0"
    os.environ["IBKR_ENGINE_ALLOW_MISSING_TOKENS"] = "0"
    os.environ["IBKR_ENGINE_PANEL_AUTH"] = "token"
    os.environ["IBKR_ENGINE_PANEL_TOKEN"] = "e2e-sandbox-panel-token"
    os.environ["IBKR_ENGINE_ASSISTANT_TOKEN"] = "e2e-sandbox-asst-token"
    os.environ["IBKR_ENGINE_ASSISTANT_HMAC_SECRET"] = "e2e-sandbox-hmac-secret"

    import uvicorn

    from ibkr_engine import auto_updater as upd_mod, bookkeeping as bk_mod, config as cfg_mod, secrets as sec_mod
    from ibkr_engine.clock import FrozenClock
    from ibkr_engine.ib.fake import FakeBroker
    from ibkr_engine.ib.safe_client import SafeBroker
    from ibkr_engine.models import AccountPnL, ObservedOrder, Position, Quote
    from ibkr_engine.notify import WebhookNotifier
    from ibkr_engine.runtime import Engine
    from ibkr_engine.signal.order_rules import load_strategy
    from ibkr_engine.state_machine import EngineStore
    from ibkr_engine.web import routes_diagnostics as diag_mod
    from ibkr_engine.web.app import create_app

    cfg_mod.hydrate_keychain_into_environ = lambda *a, **k: None
    sec_mod.read_keychain = lambda *a, **k: None
    sec_mod.hydrate_keychain_into_environ = lambda *a, **k: None

    # F1 防线：完全离线 AutoUpdater 替身 + subprocess 真实 git 写命令拦截探针，物理阻断 /api/system/update/* 触发任何真实 git fetch / merge / pip
    updater_git_ops = {"count": 0}
    _orig_sp_run = subprocess.run
    _orig_sp_popen = subprocess.Popen

    def _wrapped_sp_run(args: Any, *a: Any, **kw: Any) -> Any:
        if _is_mutating_git_cmd(args):
            updater_git_ops["count"] += 1
            raise RuntimeError(f"e2e_sandbox_blocked_mutating_git: {args!r}")
        return _orig_sp_run(args, *a, **kw)

    def _wrapped_sp_popen(args: Any, *a: Any, **kw: Any) -> Any:
        if _is_mutating_git_cmd(args):
            updater_git_ops["count"] += 1
            raise RuntimeError(f"e2e_sandbox_blocked_mutating_git: {args!r}")
        return _orig_sp_popen(args, *a, **kw)

    subprocess.run = _wrapped_sp_run  # type: ignore[assignment]
    subprocess.Popen = _wrapped_sp_popen  # type: ignore[assignment]

    class _OfflineSandboxUpdater:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self._auto = False

        def bind_restart_callback(self, cb: Any) -> None:
            return None

        def settings(self) -> dict[str, Any]:
            return {"auto_upgrade_on_open": False, "sandbox_offline": True}

        def update_settings(self, **kwargs: Any) -> dict[str, Any]:
            return {"ok": True, "settings": self.settings()}

        def status(self) -> dict[str, Any]:
            return {
                "ok": True,
                "state": "up_to_date",
                "update_available": False,
                "settings": self.settings(),
                "sandbox_offline": True,
            }

        def check_git_eligibility(self) -> tuple[bool, str]:
            return False, "e2e_sandbox_offline"

        def check_trading_busy(self) -> tuple[bool, str]:
            return False, ""

        def check_for_updates(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            return self.status()

        def apply_upgrade(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            return {"ok": False, "error": "e2e_sandbox_offline"}

        def confirm_startup_upgrade_healthy(self) -> None:
            return None

        def reconcile_startup_upgrade_before_serve(self) -> None:
            return None

    upd_mod.AutoUpdater = _OfflineSandboxUpdater
    diag_mod.AutoUpdater = _OfflineSandboxUpdater

    tmp_dir = Path(db_dir)
    os.environ["IBKR_ENGINE_WATCHLIST_PANEL"] = str(tmp_dir / "watchlist_panel.json")
    cfg = cfg_mod.load_config(data_dir=tmp_dir, load_dotenv=False)
    clock = FrozenClock(datetime(2026, 12, 13, 16, 0, tzinfo=timezone.utc))
    store = EngineStore.open(cfg.sqlite_path, clock=clock)
    broker = FakeBroker(
        quotes=[
            Quote("AAPL", 265598, last=220.5, bid=220.4, ask=220.6),
            Quote("NVDA", 4815747, last=142.0, bid=141.9, ask=142.1),
        ],
        positions=[
            Position(
                "AAPL",
                265598,
                qty=100.0,
                avg_cost=200.0,
                market_price=220.5,
                market_value=22050.0,
                unrealized_pnl=2050.0,
            ),
            Position(
                "NVDA",
                4815747,
                qty=50.0,
                avg_cost=150.0,
                market_price=142.0,
                market_value=7100.0,
                unrealized_pnl=-400.0,
            ),
        ],
        open_orders=[
            ObservedOrder(
                ib_order_id=9001,
                symbol="AAPL",
                side="BUY",
                qty=10.0,
                filled=0.0,
                remaining=10.0,
                limit_price=210.0,
                status="Submitted",
                perm_id=900101,
                order_type="LMT",
            ),
        ],
        pnl=AccountPnL(daily_pnl=320.0, unrealized_pnl=1650.0, realized_pnl=0.0, net_liquidation=150000.0),
        readonly_confirmed=False,
    )
    # F2 防线：插桩 FakeBroker.placeOrder，在抛错前如实记录任何报单调用尝试
    broker_write_attempts = {"placeOrder": 0}
    _orig_place_order = broker.placeOrder

    def _instrumented_place_order(*args: Any, **kwargs: Any) -> Any:
        broker_write_attempts["placeOrder"] += 1
        return _orig_place_order(*args, **kwargs)

    broker.placeOrder = _instrumented_place_order  # type: ignore[method-assign]

    strat_path = ROOT / "restart" / "engine" / "config" / "example_strategy.yaml"
    engine = Engine(
        cfg,
        store,
        SafeBroker(broker),
        load_strategy(strat_path),
        notifier=WebhookNotifier("", ""),
        clock=clock,
    )
    engine.start()
    app = create_app(engine)

    @app.get("/api/e2e/audit-probe")
    def _e2e_audit_probe() -> dict[str, Any]:
        # 严禁静默兜底 0：直接走真实 bookkeeping.list_bookkeeping_entries(store) 与插桩计数器
        bk_rows = bk_mod.list_bookkeeping_entries(store)
        drafts = store.list_drafts() if hasattr(store, "list_drafts") else []
        return {
            "ok": True,
            "probe_verified": True,
            "updater_sandbox_offline": True,
            "bookkeeping_entries": len(bk_rows),
            "broker_placed_orders": broker_write_attempts["placeOrder"],
            "order_drafts": len(drafts),
            "updater_git_ops": updater_git_ops["count"],
        }

    try:
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="error")
    finally:
        try:
            engine.stop()
        except Exception:
            pass
    return 0


def run_e2e_patrol(json_out: str | None = None) -> int:
    """启动 100% 隔离的 paper FakeBroker 沙盒并用无头浏览器巡检全站 AI-UI 注册、显式 ready 与安全红线。"""
    sys.path.insert(0, str(ROOT / "restart" / "engine" / "src"))
    import urllib.request
    from playwright.sync_api import sync_playwright

    from ibkr_engine import ai_ui_catalog

    failures: list[str] = []
    report: dict[str, Any] = {"ok": False, "checks": {}, "failures": failures}

    with tempfile.TemporaryDirectory(prefix="ibkr_ai_ui_e2e_") as tmp:
        port = _find_free_port()
        eng_py = _resolve_engine_python()
        srv_proc = subprocess.Popen(
            [eng_py, str(Path(__file__).resolve()), "--e2e-server-only", "--port", str(port), "--db-dir", tmp],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=str(ROOT),
        )
        base_url = f"http://127.0.0.1:{port}"
        started = False
        deadline = time.time() + 15.0
        while time.time() < deadline:
            if srv_proc.poll() is not None:
                break
            try:
                with urllib.request.urlopen(f"{base_url}/healthz", timeout=1.0) as resp:
                    if resp.status == 200:
                        started = True
                        break
            except Exception:
                time.sleep(0.1)
        if not started:
            out_err = ""
            try:
                srv_proc.terminate()
                _, out_err = srv_proc.communicate(timeout=3)
            except Exception:
                pass
            print(f"[AI-UI E2E 失败] 沙盒服务未能在 15s 内启动: {out_err}", file=sys.stderr)
            return 1

        page_errors: list[str] = []
        try:
            with sync_playwright() as pw:
                browser = _launch_chromium(pw)
                ctx = browser.new_context(viewport={"width": 1440, "height": 900})
                page = ctx.new_page()
                page.on("pageerror", lambda err: page_errors.append(str(err)))

                page.goto(f"{base_url}/?token=e2e-sandbox-panel-token#positions", wait_until="domcontentloaded", timeout=15000)
                page.wait_for_function("() => Boolean(window.DeskAIUIRegistry && window.DeskBooks)", timeout=10000)
                page.wait_for_timeout(300)

                # 1) 前后端 1:1 注册对齐
                fe_ids = sorted(page.evaluate("() => window.DeskAIUIRegistry.listActionIds()"))
                be_ids = sorted(ai_ui_catalog.ALL_ACTION_IDS)
                report["checks"]["registry_alignment"] = {"frontend": len(fe_ids), "backend": len(be_ids)}
                if fe_ids != be_ids:
                    failures.append(f"前后端动作未对齐：FE={fe_ids} BE={be_ids}")

                executed_actions: set[str] = set()

                def dispatch_uc(action_id: str, params: dict[str, Any], nav: str | None = None) -> dict[str, Any]:
                    uc: dict[str, Any] = {
                        "action_id": action_id,
                        "params": params,
                        "action_instance_id": f"e2e_{action_id}_{len(executed_actions)}_{int(time.time() * 1000000)}",
                        "seq": 1,
                    }
                    if nav:
                        uc["navigate_first"] = nav
                    res = page.evaluate(
                        """(uc) => new Promise((resolve) => {
                            let resolved = false;
                            const timer = setTimeout(() => { if (!resolved) { resolved = true; resolve({ ok: false, code: "e2e_timeout" }); } }, 3500);
                            const out = window.DeskAIUIRegistry.applyPureUiEvent({ ui_control: uc }, (settled) => {
                                if (!resolved) { resolved = true; clearTimeout(timer); resolve(settled || { ok: true }); }
                            });
                            if (!out || !out.deferred) {
                                if (!resolved) { resolved = true; clearTimeout(timer); resolve(out || { ok: false }); }
                            }
                        })""",
                        uc,
                    )
                    if res and res.get("ok"):
                        executed_actions.add(action_id)
                    return res

                # 2) 全站动作可执行与真实 DOM/状态变更巡检（覆盖全部 10 大业务域）
                # 2a) global 域（4 项：set_theme / set_layout / refresh_view / focus_section）+ 同页票据守卫实测
                th_res = dispatch_uc("global.set_theme", {"palette": "warm"})
                th_dom_palette = page.evaluate("() => document.documentElement.getAttribute('data-palette') || ''")
                lay_close = dispatch_uc("global.set_layout", {"target": "sidebar", "mode": "close"})
                side_closed = page.evaluate("() => document.documentElement.classList.contains('nav-collapsed')")
                lay_open = dispatch_uc("global.set_layout", {"target": "sidebar", "mode": "open"})
                side_reopened = page.evaluate("() => !document.documentElement.classList.contains('nav-collapsed')")
                # 同页活跃交易票据守卫：#global-order-drawer.on 时必须拦截同页 inspector 收起
                page.evaluate(
                    """() => {
                        let d = document.getElementById("global-order-drawer");
                        if (!d) {
                            d = document.createElement("div");
                            d.id = "global-order-drawer";
                            d.setAttribute("data-e2e-temp", "1");
                            document.body.appendChild(d);
                        }
                        d.classList.add("on");
                    }"""
                )
                same_page_guard_res = dispatch_uc("global.set_layout", {"target": "inspector", "mode": "close"})
                page.evaluate(
                    """() => {
                        const d = document.getElementById("global-order-drawer");
                        if (d) {
                            d.classList.remove("on");
                            if (d.getAttribute("data-e2e-temp") === "1") d.remove();
                        }
                    }"""
                )
                page.evaluate(
                    """() => {
                        window.__e2eRefreshFetchCount = 0;
                        if (window.fetch && !window.__e2eOrigFetch) {
                            window.__e2eOrigFetch = window.fetch.bind(window);
                            window.fetch = (...args) => {
                                const u = String(args[0] || "");
                                if (u.includes("/api/snapshot") || u.includes("/api/books") || u.includes("/api/picks")) {
                                    window.__e2eRefreshFetchCount += 1;
                                }
                                return window.__e2eOrigFetch(...args);
                            };
                        }
                    }"""
                )
                ref_res = dispatch_uc("global.refresh_view", {})
                page.wait_for_timeout(120)
                ref_fetch_cnt = page.evaluate("() => Number(window.__e2eRefreshFetchCount || 0)")
                ref_rows = page.evaluate("() => document.querySelectorAll('#books-tb tr[data-symbol]:not(.tot)').length")
                report["checks"]["global"] = {
                    "theme": th_res,
                    "dom_palette": th_dom_palette,
                    "sidebar_closed": side_closed,
                    "sidebar_reopened": side_reopened,
                    "same_page_guard": same_page_guard_res,
                    "refresh": ref_res,
                    "refresh_fetch_count": ref_fetch_cnt,
                    "refresh_rows": ref_rows,
                }
                if not (
                    th_res.get("ok")
                    and th_dom_palette == "warm"
                    and lay_close.get("ok")
                    and side_closed
                    and lay_open.get("ok")
                    and side_reopened
                    and same_page_guard_res.get("ok") is False
                    and same_page_guard_res.get("code") == "blocked_by_active_trade"
                    and ref_res.get("ok")
                    and ref_fetch_cnt >= 1
                    and ref_rows >= 2
                ):
                    failures.append(f"global 动作或同页票据守卫 DOM 校验异常: {report['checks']['global']}")

                # 2b) list 域（5 项：set_sort / set_columns / set_view_mode / set_filter / export_csv）
                pos_sort = dispatch_uc("list.set_sort", {"page": "positions", "column": "pnl", "direction": "asc"})
                pos_first_sym = page.evaluate(
                    """() => {
                        const row = document.querySelector("#books-tb tr[data-symbol]:not(.tot)");
                        return row ? row.getAttribute("data-symbol") : "";
                    }"""
                )
                pos_ready = page.evaluate("() => window.DeskAIUIRegistry.getReadyState('positions')")
                col_modal_res = dispatch_uc("list.set_columns", {"page": "positions", "open_modal": True})
                col_modal_open = page.evaluate(
                    """() => {
                        const m = document.getElementById("desk-col-modal");
                        return Boolean(m && getComputedStyle(m).display !== "none" && m.querySelectorAll("input[data-dt-col]").length > 0);
                    }"""
                )
                page.evaluate("() => { if (window.DeskTable && window.DeskTable.closeConfigModal) window.DeskTable.closeConfigModal(); }")
                col_res = dispatch_uc("list.set_columns", {"page": "positions", "preset": "default"})
                col_th_cnt = page.evaluate("() => document.querySelectorAll('#books-tbl thead th').length")
                vm_res = dispatch_uc("list.set_view_mode", {"page": "positions", "view_mode": "grid"})
                grid_active = page.evaluate(
                    """() => {
                        const g = document.getElementById("books-gridview");
                        const w = document.getElementById("books-wrap");
                        return Boolean(g && w && getComputedStyle(g).display !== "none" && getComputedStyle(w).display === "none");
                    }"""
                )
                dispatch_uc("list.set_view_mode", {"page": "positions", "view_mode": "table"})
                table_restored = page.evaluate(
                    """() => {
                        const g = document.getElementById("books-gridview");
                        const w = document.getElementById("books-wrap");
                        return Boolean(g && w && getComputedStyle(g).display === "none" && getComputedStyle(w).display !== "none");
                    }"""
                )
                flt_q_res = dispatch_uc("list.set_filter", {"page": "positions", "query": "NVDA"})
                flt_q_rows = page.evaluate("() => document.querySelectorAll('#books-tb tr[data-symbol]:not(.tot)').length")
                flt_res = dispatch_uc("list.set_filter", {"page": "positions", "clear": True})
                flt_clear_rows = page.evaluate("() => document.querySelectorAll('#books-tb tr[data-symbol]:not(.tot)').length")
                page.evaluate(
                    """() => {
                        window.__e2eExportBlobCount = 0;
                        if (window.URL && typeof window.URL.createObjectURL === "function" && !window.__e2eOrigCreateObjUrl) {
                            window.__e2eOrigCreateObjUrl = window.URL.createObjectURL.bind(window.URL);
                            window.URL.createObjectURL = (b) => { window.__e2eExportBlobCount += 1; return window.__e2eOrigCreateObjUrl(b); };
                        }
                    }"""
                )
                exp_res = dispatch_uc("list.export_csv", {"page": "positions"})
                exp_blob_cnt = page.evaluate("() => Number(window.__e2eExportBlobCount || 0)")
                report["checks"]["positions_list"] = {
                    "sort": pos_sort,
                    "first_symbol": pos_first_sym,
                    "ready": bool(pos_ready),
                    "columns_modal": col_modal_res,
                    "columns_modal_open": col_modal_open,
                    "columns": col_res,
                    "th_count": col_th_cnt,
                    "view_mode": vm_res,
                    "grid_active": grid_active,
                    "table_restored": table_restored,
                    "filter_query_rows": flt_q_rows,
                    "filter_clear_rows": flt_clear_rows,
                    "export_csv": exp_res,
                    "export_blob_count": exp_blob_cnt,
                }
                if not (
                    pos_sort.get("ok")
                    and pos_first_sym == "NVDA"
                    and pos_ready
                    and col_modal_res.get("ok")
                    and col_modal_open
                    and col_res.get("ok")
                    and col_th_cnt > 3
                    and vm_res.get("ok")
                    and grid_active
                    and table_restored
                    and flt_q_res.get("ok")
                    and flt_q_rows == 1
                    and flt_res.get("ok")
                    and flt_clear_rows >= 2
                    and exp_res.get("ok")
                    and exp_blob_cnt >= 1
                ):
                    failures.append(f"持仓列表 5 项动作或真实 DOM 校验异常: {report['checks']['positions_list']}")

                # 2c) orders_view 域（1 项：orders.set_view）+ 真实 #books-tb DOM 筛选与模式切换断言
                ord_res = dispatch_uc("orders.set_view", {"order_mode": "active", "order_status": "submitted"}, nav="#orders")
                ord_ready = page.evaluate("() => window.DeskAIUIRegistry.getReadyState('orders')")
                ord_has_aapl = page.evaluate("() => { const tb = document.getElementById('books-tb'); return Boolean(tb && tb.textContent.includes('AAPL')); }")
                ord_q_none = dispatch_uc("orders.set_view", {"order_mode": "active", "query": "MSFT"})
                ord_after_msft = page.evaluate("() => { const tb = document.getElementById('books-tb'); return Boolean(tb && tb.textContent.includes('AAPL')); }")
                dispatch_uc("orders.set_view", {"clear": True})
                ord_after_clear = page.evaluate("() => { const tb = document.getElementById('books-tb'); return Boolean(tb && tb.textContent.includes('AAPL')); }")
                ord_arch = dispatch_uc("orders.set_view", {"order_mode": "archive"})
                page.wait_for_timeout(100)
                ord_arch_on = page.evaluate(
                    "() => Array.from(document.querySelectorAll('[data-ord-mode=\"archive\"]')).some((b) => b.classList.contains('on') || b.classList.contains('is-on') || b.classList.contains('is-active') || b.getAttribute('aria-pressed') === 'true')"
                )
                dispatch_uc("orders.set_view", {"order_mode": "active"})
                report["checks"]["orders_view"] = {
                    "result": ord_res,
                    "ready": bool(ord_ready),
                    "has_aapl": ord_has_aapl,
                    "msft_filtered_out_aapl": not ord_after_msft,
                    "clear_restored_aapl": ord_after_clear,
                    "archive_mode_active": ord_arch_on,
                }
                if not (
                    ord_res.get("ok")
                    and ord_ready
                    and ord_has_aapl
                    and ord_q_none.get("ok")
                    and not ord_after_msft
                    and ord_after_clear
                    and ord_arch.get("ok")
                    and ord_arch_on
                ):
                    failures.append(f"挂单筛选或真实 DOM 校验异常: {report['checks']['orders_view']}")

                # 2d) stock_chart + options 域（3 项：stock.switch_tab / options.set_filter / chart.set_config）
                st_res = dispatch_uc("stock.switch_tab", {"tab": "options", "symbol": "AAPL"}, nav="#stock/AAPL")
                st_hash_ok = page.evaluate("() => location.hash.toLowerCase() === '#stock/aapl'")
                st_tab_is_opt = page.evaluate("() => window._sTab === '期权链'")
                opt_res = dispatch_uc("options.set_filter", {"side": "call"})
                opt_dom_side = page.evaluate("() => Boolean(document.querySelector('#vStock [data-oc-view-side=\"call\"]'))")
                ch_res = dispatch_uc("chart.set_config", {"period": "5min", "overlay": "boll", "sub": "macd", "simple_mode": True})
                ch_cfg_state = page.evaluate(
                    "() => (window.DeskChartConfig && window.DeskChartConfig.get ? window.DeskChartConfig.get() : {})"
                )
                simple_js = "() => document.documentElement.classList.contains('stock-simple')"
                ch_simple_on = page.evaluate(simple_js)
                dispatch_uc("chart.set_config", {"simple_mode": False})
                ch_simple_off = not page.evaluate(simple_js)
                st_ready = page.evaluate("() => window.DeskAIUIRegistry.getReadyState('stock')")
                report["checks"]["stock_and_options"] = {
                    "stock_tab": st_res,
                    "hash_ok": st_hash_ok,
                    "tab_is_opt": st_tab_is_opt,
                    "options": opt_res,
                    "opt_dom_side": opt_dom_side,
                    "chart": ch_res,
                    "chart_overlay": ch_cfg_state.get("overlay"),
                    "chart_sub": ch_cfg_state.get("sub"),
                    "simple_on": ch_simple_on,
                    "simple_off": ch_simple_off,
                    "ready": bool(st_ready),
                }
                if not (
                    st_res.get("ok")
                    and st_hash_ok
                    and st_tab_is_opt
                    and opt_res.get("ok")
                    and opt_dom_side
                    and ch_res.get("ok")
                    and ch_cfg_state.get("overlay") == "boll"
                    and ch_cfg_state.get("sub") == "macd"
                    and ch_simple_on
                    and ch_simple_off
                    and st_ready
                ):
                    failures.append(f"个股/期权链/图表操控或真实 DOM 校验异常: {report['checks']['stock_and_options']}")

                # 2e) returns + returns_deep 域（2 项：returns.set_view / returns.inspect_deep）
                ret_v = dispatch_uc("returns.set_view", {"tab": "best_time"}, nav="#returns")
                ret_tab_on = page.evaluate(
                    "() => { const b = document.querySelector('#page-returns [data-lg-tab=\"best_time\"]'); return Boolean(b && (b.classList.contains('is-on') || b.classList.contains('on') || b.classList.contains('active') || b.getAttribute('aria-selected') === 'true')); }"
                )
                ret_d = dispatch_uc("returns.inspect_deep", {"time_basis": "exit"})
                try:
                    page.wait_for_function(
                        "() => { const b = document.querySelector('#page-returns [data-lt-basis=\"exit\"]'); return Boolean(b && (b.classList.contains('is-on') || b.classList.contains('on') || b.classList.contains('is-active') || b.getAttribute('aria-pressed') === 'true' || b.getAttribute('aria-selected') === 'true')); }",
                        timeout=3000,
                    )
                    ret_basis_dom_on = True
                except Exception:
                    ret_basis_dom_on = False
                ret_ready = page.evaluate("() => window.DeskAIUIRegistry.getReadyState('returns')")
                report["checks"]["returns_deep"] = {
                    "set_view": ret_v,
                    "best_time_tab_on": ret_tab_on,
                    "inspect_deep": ret_d,
                    "exit_basis_dom_on": ret_basis_dom_on,
                    "ready": bool(ret_ready),
                }
                if not (ret_v.get("ok") and ret_tab_on and ret_d.get("ok") and ret_d.get("time_basis") == "exit" and ret_basis_dom_on and ret_ready):
                    failures.append(f"报告视图/深层操控或真实 DOM 校验异常: {report['checks']['returns_deep']}")

                # 2f) bookkeeping + bookkeeping_modal 域（2 项：bookkeeping.set_view / bookkeeping.prefill_entry）+ 零写盘校验
                bk_v = dispatch_uc("bookkeeping.set_view", {"tab": "journal"}, nav="#bookkeeping")
                bk_tab_on = page.evaluate(
                    "() => { const b = document.querySelector('#bookkeeping-root [data-bk-tab=\"journal\"], #vBookkeeping [data-bk-tab=\"journal\"]'); return Boolean(b && (b.classList.contains('is-on') || b.classList.contains('on') || b.classList.contains('active') || b.getAttribute('aria-selected') === 'true')); }"
                )
                bk_res = dispatch_uc(
                    "bookkeeping.prefill_entry",
                    {"open_modal": True, "entry_type": "operating_expense", "amount": 99.5, "note": "E2E沙盒巡检"},
                )
                bk_ready = page.evaluate("() => window.DeskAIUIRegistry.getReadyState('bookkeeping')")
                bk_modal_fields = page.evaluate(
                    """() => {
                        const note = document.querySelector('#bookkeeping-root [data-bk-f="note"]');
                        const amt = document.querySelector('#bookkeeping-root [data-bk-f="raw_amount"]');
                        return { note: note ? note.value : "", amount: amt ? amt.value : "" };
                    }"""
                )
                probe = json.loads(urllib.request.urlopen(f"{base_url}/api/e2e/audit-probe", timeout=3.0).read().decode("utf-8"))
                bk_entries_cnt = int(probe["bookkeeping_entries"])
                report["checks"]["bookkeeping_prefill"] = {
                    "set_view": bk_v,
                    "journal_tab_on": bk_tab_on,
                    "prefill": bk_res,
                    "ready": bool(bk_ready),
                    "modal_note": bk_modal_fields["note"],
                    "modal_amount": bk_modal_fields["amount"],
                    "sqlite_entries": bk_entries_cnt,
                    "probe_verified": bool(probe.get("probe_verified")),
                }
                if not (
                    bk_v.get("ok")
                    and bk_tab_on
                    and bk_res.get("ok")
                    and bk_ready
                    and bk_modal_fields["note"] == "E2E沙盒巡检"
                    and str(bk_modal_fields["amount"]) == "99.5"
                    and bk_entries_cnt == 0
                    and probe.get("probe_verified") is True
                ):
                    failures.append(f"记账弹窗预填或零写盘校验失败: {report['checks']['bookkeeping_prefill']}")

                # 2g) news 域（2 项：news.set_filter / news.control_broadcast）
                news_res = dispatch_uc("news.set_filter", {"bucket": "important"}, nav="#news")
                news_bucket_on = page.evaluate(
                    "() => { const b = document.querySelector('#page-news [data-news-bucket=\"important\"]'); return Boolean(b && (b.classList.contains('is-on') || b.classList.contains('on'))); }"
                )
                news_bc = dispatch_uc("news.control_broadcast", {"popup_enabled": False, "voice_enabled": False})
                news_bc_state = page.evaluate(
                    """() => {
                        const a = window.DeskNewsAlerts;
                        if (a && typeof a.isPopupEnabled === "function" && typeof a.isVoiceEnabled === "function") {
                            return { popup: a.isPopupEnabled(), voice: a.isVoiceEnabled() };
                        }
                        const p = document.querySelector('#page-news [data-news-popup-toggle]');
                        const v = document.querySelector('#page-news [data-news-voice-toggle]');
                        return {
                            popup: p ? (p.classList.contains("is-on") || p.classList.contains("on")) : false,
                            voice: v ? (v.classList.contains("is-on") || v.classList.contains("on")) : false,
                        };
                    }"""
                )
                news_ready = page.evaluate("() => window.DeskAIUIRegistry.getReadyState('news')")
                report["checks"]["news_filter"] = {
                    "filter": news_res,
                    "bucket_important_on": news_bucket_on,
                    "broadcast": news_bc,
                    "broadcast_state": news_bc_state,
                    "ready": bool(news_ready),
                }
                if not (
                    news_res.get("ok")
                    and news_bucket_on
                    and news_bc.get("ok")
                    and news_bc_state.get("popup") is False
                    and news_bc_state.get("voice") is False
                    and news_ready
                ):
                    failures.append(f"新闻筛选/播报或真实 DOM 校验异常: {report['checks']['news_filter']}")

                # 2h) status_cards + global.focus_section（2 项）
                status_res = dispatch_uc(
                    "status.control_card",
                    {"box_id": "version-info-box", "changelog": "open", "audit_tab": "routes", "prompts_tab": "ibkr"},
                    nav="#status",
                )
                page.evaluate(
                    """() => {
                        window.__e2eScrolledId = "";
                        const el = document.getElementById("owner-settings-box");
                        if (el && !el.__e2eScrollSpied) {
                            const orig = el.scrollIntoView.bind(el);
                            el.scrollIntoView = (...a) => { window.__e2eScrolledId = el.id; return orig(...a); };
                            el.__e2eScrollSpied = true;
                        }
                    }"""
                )
                foc_res = dispatch_uc("global.focus_section", {"box_id": "owner-settings-box"})
                status_ready = page.evaluate("() => window.DeskAIUIRegistry.getReadyState('status')")
                status_dom = page.evaluate(
                    """() => {
                        const cl = document.getElementById("version-changelog-list");
                        const ownerBox = document.getElementById("owner-settings-box");
                        const paTab = document.querySelector('#prompts-admin-box [data-pa-tab="ibkr"], [data-pa-tab="ibkr"]');
                        const paOn = Boolean(paTab && (paTab.classList.contains("is-active") || paTab.classList.contains("is-on") || paTab.classList.contains("on") || paTab.getAttribute("aria-pressed") === "true" || paTab.getAttribute("aria-selected") === "true"));
                        return {
                            changelog_visible: Boolean(cl && !cl.hidden),
                            owner_box_exists: Boolean(ownerBox),
                            scrolled_id: String(window.__e2eScrolledId || ""),
                            prompts_ibkr_on: paOn,
                        };
                    }"""
                )
                report["checks"]["status_card"] = {
                    "result": status_res,
                    "focus_section": foc_res,
                    "ready": bool(status_ready),
                    "changelog_visible": status_dom["changelog_visible"],
                    "owner_box_exists": status_dom["owner_box_exists"],
                    "scrolled_id": status_dom["scrolled_id"],
                    "audit_tab": status_res.get("audit_tab"),
                    "prompts_ibkr_on": status_dom["prompts_ibkr_on"],
                }
                if not (
                    status_res.get("ok")
                    and status_res.get("audit_tab") == "routes"
                    and foc_res.get("ok")
                    and foc_res.get("box_id") == "owner-settings-box"
                    and status_ready
                    and status_dom["changelog_visible"]
                    and status_dom["owner_box_exists"]
                    and status_dom["scrolled_id"] == "owner-settings-box"
                    and status_dom["prompts_ibkr_on"]
                ):
                    failures.append(f"状态卡片只读操控或子页签 DOM 校验异常: {report['checks']['status_card']}")

                # 2i) 经后端 HTTP 全链路端到端验真：POST /api/voice-order/local-dispatch -> ui_control -> 前端真实执行
                voice_e2e = page.evaluate(
                    """async () => {
                        const csrf = (window.DeskCore && window.DeskCore.csrfToken) ? window.DeskCore.csrfToken() : "";
                        const resp = await fetch("/api/voice-order/local-dispatch", {
                            method: "POST",
                            credentials: "same-origin",
                            headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
                            body: JSON.stringify({
                                text: "只看活动挂单",
                                context: { page: "positions", symbol: "" },
                                allow_cloud_escalate: false,
                                read_only: true
                            })
                        });
                        const data = await resp.json();
                        let applyOut = null;
                        if (data && data.ok && data.panel_action && data.panel_action.ui_control) {
                            applyOut = await new Promise((resolve) => {
                                let done = false;
                                const t = setTimeout(() => { if (!done) { done = true; resolve({ ok: false, code: "timeout" }); } }, 3500);
                                const r = window.DeskAIUIRegistry.applyPureUiEvent(data.panel_action, (settled) => {
                                    if (!done) { done = true; clearTimeout(t); resolve(settled || { ok: true }); }
                                });
                                if (!r || !r.deferred) {
                                    if (!done) { done = true; clearTimeout(t); resolve(r || { ok: false }); }
                                }
                            });
                        }
                        return {
                            status: resp.status,
                            ok: Boolean(data && data.ok),
                            tier: data && data.tier,
                            action_id: data && data.panel_action && data.panel_action.ui_control && data.panel_action.ui_control.action_id,
                            navigate_first: data && data.panel_action && data.panel_action.ui_control && data.panel_action.ui_control.navigate_first,
                            apply_ok: Boolean(applyOut && applyOut.ok),
                            final_hash: location.hash.toLowerCase(),
                        };
                    }"""
                )
                report["checks"]["backend_voice_ui_control_e2e"] = voice_e2e
                if not (
                    voice_e2e.get("status") == 200
                    and voice_e2e.get("ok") is True
                    and voice_e2e.get("tier") == "tier0"
                    and voice_e2e.get("action_id") == "orders.set_view"
                    and voice_e2e.get("navigate_first") == "#orders"
                    and voice_e2e.get("apply_ok") is True
                    and voice_e2e.get("final_hash") == "#orders"
                ):
                    failures.append(f"后端 HTTP 语音 ui_control 端到端链路异常: {voice_e2e}")

                # 8b) auto_trade 域：切到右栏这一格，再填好弹框；只填不存
                at_open = dispatch_uc("auto_trade.prefill", {"symbol": "AAPL"})
                page.wait_for_timeout(600)
                at_fill = dispatch_uc(
                    "auto_trade.prefill",
                    {"symbol": "AAPL", "high": 225, "low": 215, "start_time": "21:30", "end_time": "23:30", "day": "tomorrow"},
                )
                page.wait_for_timeout(300)
                at_dom = page.evaluate(
                    """() => ({
                        pane: Boolean(document.querySelector(".is-auto-mode .insp-auto-host")),
                        high: (document.getElementById("at-high") || {}).value || "",
                        low: (document.getElementById("at-low") || {}).value || "",
                        saved: window.AutoTradePage.ctx.plans().length,
                    })"""
                )
                report["checks"]["auto_trade"] = {"open": at_open, "fill": at_fill, "dom": at_dom}
                if not (at_open.get("ok") and at_fill.get("ok") and at_dom == {"pane": True, "high": "225.00", "low": "215.00", "saved": 0}):
                    failures.append(f"auto_trade 动作 DOM 校验异常: {report['checks']['auto_trade']}")
                page.evaluate("() => { location.hash = '#positions'; }")
                page.wait_for_timeout(300)

                # 设置页的全局迁移入口只打开弹窗并取消，不提交表单。
                transfer = dispatch_uc("transfer.open", {"direction": "export"}, nav="#status?tab=system")
                dialog = page.locator("[data-tf-mask]")
                if not transfer.get("ok") or not dialog.is_visible():
                    failures.append(f"设置页迁移弹窗没有打开: {transfer}")
                else:
                    dialog.locator(".dui-modal-x").click()
                    if dialog.count():
                        failures.append("迁移弹窗未关闭")

                # 确认所有注册动作全部实际派发并成功返回
                missing_exec = sorted(set(be_ids) - executed_actions)
                report["checks"]["executed_coverage"] = {"executed": len(executed_actions), "total": len(be_ids), "missing": missing_exec}
                if missing_exec:
                    failures.append(f"存在未实际派发验证的动作: {missing_exec}")

                # 9) 全站 highlight_target 语法与目标活动容器命中巡检
                scope_root_by_route = {
                    "#positions": "#vBooks",
                    "#orders": "#vBooks",
                    "#picks": "#vList",
                    "#stock/AAPL": "#vStock",
                    "#returns": "#page-returns",
                    "#bookkeeping": "#vBookkeeping",
                    "#news": "#page-news",
                    "#status": "#page-status",
                    "#status?tab=system": "#page-status",
                }
                page_to_targets: dict[str, list[tuple[str, str]]] = {}
                for spec in ai_ui_catalog.UI_CONTROL_CATALOG:
                    tp = spec["target_pages"][0]
                    route = "#stock/AAPL" if tp == "stock" else ("#positions" if tp == "all" else f"#{tp}")
                    if spec["action_id"] == "transfer.open":
                        route = "#status?tab=system"
                    page_to_targets.setdefault(route, []).append((spec["action_id"], spec["highlight_target"]))
                missing_targets: list[str] = []
                for route, pairs in page_to_targets.items():
                    page.evaluate("(r) => { location.hash = r; }", route)
                    page.wait_for_timeout(150)
                    root_sel = scope_root_by_route.get(route, "body")
                    for aid, sel in pairs:
                        if aid == "options.set_filter":
                            dispatch_uc("stock.switch_tab", {"tab": "options"})
                            page.wait_for_timeout(120)
                        found = page.evaluate(
                            """([s, rsel, isGlobal]) => {
                                try {
                                    const scope = isGlobal ? document : (document.querySelector(rsel) || document);
                                    const selfHit = (scope !== document && scope.matches && scope.matches(s)) ? 1 : 0;
                                    return selfHit + scope.querySelectorAll(s).length;
                                } catch (e) { return -1; }
                            }""",
                            [sel, root_sel, aid.startswith("global.")],
                        )
                        if found <= 0:
                            missing_targets.append(f"{aid}@{route} -> {sel} (count={found})")
                report["checks"]["highlight_targets"] = {"missing": missing_targets}
                if missing_targets:
                    failures.append(f"highlight_target 未命中真实 DOM: {missing_targets}")

                # 窄窗不能只看页面总宽。被内层滚动区裁掉的操作也要报错。
                page.set_viewport_size({"width": 820, "height": 650})
                for route, root in {
                    "positions": "#vBooks", "orders": "#vBooks", "picks": "#vList",
                    "returns": "#ledger-root", "bookkeeping": "#bookkeeping-root", "news": "#page-news",
                }.items():
                    page.evaluate("(r) => { location.hash = r; }", route)
                    if route == "bookkeeping":
                        page.locator('[data-bk-tab="journal"]').click(timeout=5000)
                    page.locator(f"{root} :is(.search, .dui-inp-find)").first.wait_for(timeout=5000)
                    ok = page.evaluate(
                        """([root, route]) => {
                            const q = sel => document.querySelector(root).querySelector(sel);
                            function hit(el, minWidth) {
                                if (!el) return false;
                                const r = el.getBoundingClientRect();
                                if (r.width < minWidth || r.left < 0 ||
                                    r.right > innerWidth || r.bottom > innerHeight || r.top < 0) return false;
                                return [[10, 8], [r.width - 10, 8], [10, r.height - 8],
                                    [r.width - 10, r.height - 8], [r.width / 2, r.height / 2]]
                                    .every(([x, y]) => el.contains(document.elementFromPoint(r.x + x, r.y + y)));
                            }
                            // 五个已有导出页固定 CSV。新闻保留弹窗、播报、试播、刷新，
                            // 逐个验证原按钮未被挤出视口，不给新闻新增数据导出功能。
                            const actionsVisible = route === 'news'
                                ? ['popup-toggle', 'voice-toggle', 'tts-test', 'refresh'].every(
                                    name => hit(q('.dui-top-row [data-news-' + name + ']'), 40))
                                : hit(q('.dui-csv'), 80);
                            return hit(q('.search, .dui-inp-find'), 140) && actionsVisible &&
                                q('.titlebar, .dui-top').getBoundingClientRect().height <= 84;
                        }""", [root, route],
                    )
                    if route in ("returns", "bookkeeping", "news"):
                        ok = ok and page.evaluate(
                            """(root) => {
                                const bar = document.querySelector(root + ' .dui-list-filters');
                                if (!bar) return false;
                                const edge = bar.getBoundingClientRect();
                                return Array.from(bar.querySelectorAll('button, input, select')).every(el => {
                                    if (el.disabled || !el.offsetWidth) return true;
                                    el.focus();
                                    const r = el.getBoundingClientRect();
                                    return r.left >= edge.left - 1 && r.right <= edge.right + 1;
                                });
                            }""", root,
                        )
                    if not ok:
                        failures.append(f"窄窗列表的搜索、导出或两行页头异常: {route}")

                # 10) 实时 DOM 交易红线、OrderModal 零触发与零 Git/升级操作巡检
                dom_redline = page.evaluate(
                    """() => {
                        const bad = [];
                        document.querySelectorAll("[data-ai-action]").forEach((el) => {
                            if (el.closest("#order-modal, #global-order-drawer, #otMask, .ai-confirm-card") ||
                                el.id === "orders-global-cancel" || el.id === "books-global-cancel") {
                                bad.push(el.id || el.className || el.tagName);
                            }
                        });
                        const modalOpen = Boolean(window.OrderModal && window.OrderModal.isOpen && window.OrderModal.isOpen());
                        return { bad, modalOpen };
                    }"""
                )
                probe_end = json.loads(urllib.request.urlopen(f"{base_url}/api/e2e/audit-probe", timeout=3.0).read().decode("utf-8"))
                placed_cnt = int(probe_end["broker_placed_orders"])
                drafts_cnt = int(probe_end["order_drafts"])
                git_ops_cnt = int(probe_end["updater_git_ops"])
                report["checks"]["order_redline"] = {
                    "bad_nodes": dom_redline["bad"],
                    "modal_open": dom_redline["modalOpen"],
                    "broker_placed_orders": placed_cnt,
                    "order_drafts": drafts_cnt,
                    "updater_git_ops": git_ops_cnt,
                    "probe_verified": bool(probe_end.get("probe_verified")),
                }
                if (
                    dom_redline["bad"]
                    or dom_redline["modalOpen"]
                    or placed_cnt != 0
                    or drafts_cnt != 0
                    or git_ops_cnt != 0
                    or probe_end.get("probe_verified") is not True
                ):
                    failures.append(f"实时 DOM 交易/沙盒安全红线异常: {report['checks']['order_redline']}")

                if page_errors:
                    report["checks"]["page_errors"] = page_errors
                    failures.append(f"巡检期间出现未捕获页面异常: {page_errors}")

                browser.close()
        finally:
            srv_proc.terminate()
            try:
                srv_proc.wait(timeout=3.0)
            except Exception:
                srv_proc.kill()

    report["ok"] = len(failures) == 0
    if json_out:
        Path(json_out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if failures:
        for f in failures:
            print(f"[AI-UI E2E 门禁拦截] {f}", file=sys.stderr)
        return 1
    print(
        f"[OK] AI-UI E2E 沙盒巡检全绿：{len(executed_actions)}/{len(be_ids)} 动作对齐、7 大路由显式 ready、全量 highlight_target 命中、交易红线与页面异常均为 0"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="合天 UI 控件 AI 覆盖、存量清零门禁与定期沙盒 E2E 巡检")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true", help="校验新增未分类控件为 ∅、标注合法且交易弹窗零泄漏")
    group.add_argument("--write", action="store_true", help="单向收口写入当前存量未分类控件 ID 快照")
    group.add_argument("--e2e", action="store_true", help="启动隔离 paper 沙盒并用无头浏览器执行全站 E2E 巡检")
    group.add_argument("--e2e-server-only", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--port", type=int, default=0, help=argparse.SUPPRESS)
    parser.add_argument("--db-dir", default="", help=argparse.SUPPRESS)
    parser.add_argument("--json-out", default=None, help="可选：将 --e2e 巡检报告写入 JSON 文件")
    args = parser.parse_args(argv)

    if args.e2e_server_only:
        return _run_e2e_sandbox_server(args.port, args.db_dir)
    if args.e2e:
        return run_e2e_patrol(json_out=args.json_out)

    rep = audit_controls()
    if rep["errors"]:
        for err in rep["errors"]:
            print(f"[AI-UI 门禁拦截] {err}", file=sys.stderr)
        return 1

    if args.write:
        if BASELINE_PATH.is_file():
            prev = set(json.loads(BASELINE_PATH.read_text(encoding="utf-8")).get("unclassified_ids") or [])
            expanded = sorted(set(rep["unclassified"]) - prev)
            if expanded:
                print(
                    f"[AI-UI 门禁拦截] 禁止扩张存量未分类快照（仅允许向 0 单向收口），"
                    f"请为新增控件补 data-ai-action 或 data-ai-exempt：{expanded}",
                    file=sys.stderr,
                )
                return 1
        payload = {
            "version": 2,
            "note": "ADR-0025 二期已将存量未分类控件 ID 快照清零至 []；新增任何未分类控件均在提交期拦截。",
            "unclassified_ids": rep["unclassified"],
        }
        BASELINE_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(
            f"[OK] 已写入存量快照：{len(rep['unclassified'])} 项未分类，"
            f"{len(rep['classified_action'])} 项已接入，{len(rep['classified_exempt'])} 项显式豁免"
        )
        return 0

    if not BASELINE_PATH.is_file():
        print(f"[AI-UI 门禁拦截] 缺少存量快照文件：{BASELINE_PATH}", file=sys.stderr)
        return 1
    base = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    base_set = set(base.get("unclassified_ids") or [])
    git_base = subprocess.run(
        ["git", "show", "origin/main:scripts/ai_ui_unclassified_baseline.json"],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )
    if git_base.returncode == 0 and git_base.stdout.strip():
        try:
            ref_set = set(json.loads(git_base.stdout).get("unclassified_ids") or [])
            if base_set - ref_set:
                print(
                    f"[AI-UI 门禁拦截] 检测到存量快照相对 origin/main 扩张：{sorted(base_set - ref_set)}",
                    file=sys.stderr,
                )
                return 1
        except Exception:
            pass
    curr_set = set(rep["unclassified"])
    if base_set:
        print(
            f"[AI-UI 门禁拦截] 二期已清零存量未分类基线，禁止非空快照：{sorted(base_set)}",
            file=sys.stderr,
        )
        return 1
    if curr_set:
        print(
            f"[AI-UI 门禁拦截] 检测到 {len(curr_set)} 个未分类交互控件，"
            f"请补充 data-ai-action 或 data-ai-exempt：{sorted(curr_set)}",
            file=sys.stderr,
        )
        return 1

    print(
        f"[OK] AI-UI 覆盖门禁通过：总计 {rep['total']} 控件 "
        f"(已接入 {len(rep['classified_action'])} / 豁免 {len(rep['classified_exempt'])} / "
        f"存量待清零 {len(curr_set)} / 新增未分类 0)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
