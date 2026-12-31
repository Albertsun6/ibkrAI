"""合天自动升级与人工检测升级全链路专项测试（后端状态机、安全护栏、回滚与 Node 前端交互）。"""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

from fastapi.testclient import TestClient

from ibkr_engine.auto_updater import (
    BOOT_ID,
    AutoUpdater,
    is_upgrade_draining,
    set_upgrade_draining,
)
from ibkr_engine.order_action_preview import OrderActionPreviewStore
from ibkr_engine.order_preview import OrderPreviewStore, panel_csrf_token
from ibkr_engine.trading.order_checks import (
    has_inflight_draft_actions,
    release_draft_action,
    try_acquire_draft_action,
)
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "src" / "ibkr_engine" / "web" / "static"


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def _init_sandbox_git(tmp_path: Path, *, ver: str = "1.0.0") -> tuple[Path, Path, Path]:
    """构建本地 bare origin + live_repo（分支 main）+ 推送辅助仓 pusher_repo。"""
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(origin)], check=True, capture_output=True, text=True)

    pusher = tmp_path / "pusher"
    subprocess.run(["git", "clone", str(origin), str(pusher)], check=True, capture_output=True, text=True)
    _git(pusher, "config", "user.email", "ci@example.com")
    _git(pusher, "config", "user.name", "CI")

    pkg = pusher / "restart" / "engine" / "src" / "ibkr_engine"
    (pkg / "web").mkdir(parents=True, exist_ok=True)
    (pusher / ".gitignore").write_text("*.db\n.env\n", encoding="utf-8")
    (pusher / "VERSION").write_text(f"{ver}\n", encoding="utf-8")
    (pusher / "CHANGELOG.md").write_text(f"# Changelog\n\n## [{ver}] - 2026-12-09\n\n- 初始版本\n", encoding="utf-8")
    (pusher / "restart" / "engine" / "pyproject.toml").write_text(
        f'[project]\nname = "ibkr-engine"\nversion = "{ver}"\ndependencies = [\n  "fastapi>=0.115.0",\n]\n',
        encoding="utf-8",
    )
    (pkg / "__init__.py").write_text(f'__version__ = "{ver}"\n', encoding="utf-8")
    (pkg / "version_info.py").write_text("MARKER = 'ok'\n", encoding="utf-8")
    (pkg / "auto_updater.py").write_text("UPD_OK = True\n", encoding="utf-8")
    (pkg / "__main__.py").write_text("MAIN_OK = True\n", encoding="utf-8")
    (pkg / "web" / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "web" / "app.py").write_text("APP_OK = True\n", encoding="utf-8")

    _git(pusher, "add", ".")
    _git(pusher, "commit", "-m", f"init v{ver}")
    _git(pusher, "push", "-u", "origin", "main")

    live = tmp_path / "live_repo"
    subprocess.run(["git", "clone", "-b", "main", str(origin), str(live)], check=True, capture_output=True, text=True)
    _git(live, "config", "user.email", "ci@example.com")
    _git(live, "config", "user.name", "CI")
    return origin, pusher, live


def _push_release(
    pusher: Path,
    *,
    ver: str,
    note: str = "常规版本更新",
    extra_dep: str = "",
    broken_syntax: bool = False,
) -> str:
    pkg = pusher / "restart" / "engine" / "src" / "ibkr_engine"
    (pusher / "VERSION").write_text(f"{ver}\n", encoding="utf-8")
    deps = ['"fastapi>=0.115.0"']
    if extra_dep:
        deps.append(f'"{extra_dep}"')
    deps_block = ",\n  ".join(deps)
    (pusher / "restart" / "engine" / "pyproject.toml").write_text(
        f'[project]\nname = "ibkr-engine"\nversion = "{ver}"\ndependencies = [\n  {deps_block},\n]\n',
        encoding="utf-8",
    )
    (pkg / "__init__.py").write_text(f'__version__ = "{ver}"\n', encoding="utf-8")
    if broken_syntax:
        (pkg / "web" / "app.py").write_text("def broken(:\n", encoding="utf-8")
    else:
        (pkg / "web" / "app.py").write_text(f'APP_OK = True\nVER = "{ver}"\n', encoding="utf-8")
    _git(pusher, "add", ".")
    _git(pusher, "commit", "-m", f"release {ver}: {note}")
    _git(pusher, "push", "origin", "main")
    return _git(pusher, "rev-parse", "HEAD")


def _fake_engine(
    *,
    open_orders: list | None = None,
    preview_store: OrderPreviewStore | None = None,
    action_store: OrderActionPreviewStore | None = None,
) -> SimpleNamespace:
    audits: list[tuple] = []
    return SimpleNamespace(
        _order_previews=preview_store or OrderPreviewStore(),
        _order_action_previews=action_store,
        broker=SimpleNamespace(open_orders=lambda: list(open_orders or [])),
        store=SimpleNamespace(audit=lambda *a, **kw: audits.append((a, kw))),
        _audits=audits,
    )


def test_check_cache_manual_force_and_regular_upgrade_lifecycle(tmp_path: Path):
    _, pusher, live = _init_sandbox_git(tmp_path, ver="1.0.0")
    data_dir = tmp_path / "data"
    restarts: list[str] = []
    now_t = [1000.0]

    updater = AutoUpdater(
        data_dir=data_dir,
        repo_root=live,
        allowed_remote_pattern=r".*",
        mono_fn=lambda: now_t[0],
        require_db_backup=False,
    )
    updater.bind_restart_callback(lambda: restarts.append("restart"))

    # 1) 初始最新态
    r0 = updater.check_for_updates(force=False)
    assert r0["ok"] is True
    assert r0["state"] == "up_to_date"
    assert r0["update_available"] is False

    # 2) 远端推入新版本（只改版本号与代码，不改 dependencies -> 免 pip）
    new_sha = _push_release(pusher, ver="1.1.0", note="新增功能 A")
    # 45 秒内非强制检测命中缓存
    now_t[0] += 10.0
    r_cached = updater.check_for_updates(force=False)
    assert r_cached["state"] == "up_to_date"
    assert r_cached["cached"] is True

    # 人工强制检测立刻拉取远端新版本
    r_force = updater.check_for_updates(force=True)
    assert r_force["ok"] is True
    assert r_force["state"] == "update_available"
    assert r_force["update_available"] is True
    assert r_force["remote_version"] == "1.1.0"
    assert r_force["remote_sha_full"] == new_sha
    assert r_force["deps_changed"] is False
    assert r_force["commits_behind"] == 1
    assert any("新增功能 A" in c["subject"] for c in r_force["commits"])

    # 未跟踪运行数据文件不影响干净判定且升级后完好保留
    (live / "engine.db").write_text("sqlite-data", encoding="utf-8")
    (live / ".env").write_text("SECRET=1\n", encoding="utf-8")

    # 3) 自动升级快进 + 写入 pending_upgrade + 触发平滑重启
    eng = _fake_engine()
    res = updater.apply_upgrade(eng, trigger="auto", restart_delay_sec=0.0)
    try:
        assert res["ok"] is True
        assert res["upgraded"] is True
        assert res["restarting"] is True
        assert res["target_version"] == "1.1.0"
        assert res["old_boot_id"] == BOOT_ID
        assert _git(live, "rev-parse", "HEAD") == new_sha
        assert (live / "engine.db").read_text(encoding="utf-8") == "sqlite-data"
        assert (live / ".env").read_text(encoding="utf-8") == "SECRET=1\n"
        assert restarts == ["restart"]
        assert is_upgrade_draining() is True
    finally:
        set_upgrade_draining(False)

    # 4) 模拟新进程启动自证健康：reconcile(attempts 1->2) -> confirm 清除 pending 生成升级回执
    updater2 = AutoUpdater(data_dir=data_dir, repo_root=live, allowed_remote_pattern=r".*")
    assert updater2.reconcile_startup_upgrade_before_serve() is False
    receipt = updater2.confirm_startup_upgrade_healthy()
    assert receipt is not None
    assert receipt["rolled_back"] is False
    assert receipt["to_version"] == "1.1.0"
    assert updater2.status()["pending_upgrade"] is None
    assert updater2.status()["last_receipt"]["to_version"] == "1.1.0"


def test_deps_changed_defers_auto_upgrade(tmp_path: Path):
    _, pusher, live = _init_sandbox_git(tmp_path, ver="1.0.0")
    updater = AutoUpdater(data_dir=tmp_path / "data", repo_root=live, allowed_remote_pattern=r".*")
    _push_release(pusher, ver="1.2.0", note="新增依赖", extra_dep="httpx>=0.27")

    chk = updater.check_for_updates(force=True)
    assert chk["state"] == "update_available"
    assert chk["deps_changed"] is True

    eng = _fake_engine()
    res = updater.apply_upgrade(eng, trigger="auto", restart_delay_sec=0.0)
    assert res["ok"] is True
    assert res["upgraded"] is False
    assert res["deferred"] is True
    assert res["code"] == "deps_changed"


def test_locked_versions_count_as_deps(tmp_path: Path):
    _, pusher, live = _init_sandbox_git(tmp_path, ver="1.0.0")
    updater = AutoUpdater(data_dir=tmp_path / "data", repo_root=live, allowed_remote_pattern=r".*")
    engine_dir = pusher / "restart" / "engine"
    vendor = engine_dir / "vendor" / "ibapi-1"

    def push(note: str) -> bool:
        _git(pusher, "add", "restart/engine")
        _git(pusher, "commit", "-m", note)
        _git(pusher, "push", "origin", "main")
        changed = updater.check_for_updates(force=True)["deps_changed"]
        _git(live, "pull", "--ff-only")
        return changed

    (engine_dir / "requirements.lock").write_text("httpx==1\n", encoding="utf-8")
    assert push("加锁定版本") is True
    (engine_dir / "requirements.lock").write_text("# 说明\nhttpx==1\n", encoding="utf-8")
    assert push("只改注释") is False
    vendor.mkdir(parents=True)
    (vendor / "client.py").write_text("A = 1\n", encoding="utf-8")
    assert push("换自带的 ibapi") is True


def test_install_uses_locked_versions_without_pip(tmp_path: Path, monkeypatch):
    """用 uv 建的环境里没有 pip，后台启动时 PATH 里也没有 uv。"""
    ran = []

    def run(cmd, **_):
        ran.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    (tmp_path / "vendor" / "ibapi-1").mkdir(parents=True)
    (tmp_path / "requirements.lock").write_text("httpx==1\n", encoding="utf-8")
    monkeypatch.setattr("ibkr_engine.auto_updater.importlib.util.find_spec", lambda name: None)
    monkeypatch.setattr("ibkr_engine.auto_updater.shutil.which", lambda name: None)
    monkeypatch.setattr("ibkr_engine.auto_updater.subprocess.run", run)
    assert AutoUpdater._install_deps(tmp_path) == ""
    assert all(c[0].endswith("/.local/bin/uv") and sys.executable in c for c in ran)
    assert ran[0][-3:] == ["-r", str(tmp_path / "requirements.lock"), str(tmp_path / "vendor" / "ibapi-1")]
    assert ran[1][-3:] == ["--no-deps", "-e", str(tmp_path)]


def test_trading_busy_guards_and_drain_gate_503(tmp_path: Path, engine):
    _, pusher, live = _init_sandbox_git(tmp_path, ver="1.0.0")
    _push_release(pusher, ver="1.1.0", note="小修复")
    updater = AutoUpdater(data_dir=tmp_path / "data", repo_root=live, allowed_remote_pattern=r".*")

    # 1) 客户端 OrderModal 打开
    eng = _fake_engine()
    r1 = updater.apply_upgrade(eng, trigger="auto", client_busy=True, restart_delay_sec=0.0)
    assert r1["deferred"] is True and r1["code"] == "trading_busy"

    # 2) _DRAFT_ACTION_INFLIGHT 非空
    assert try_acquire_draft_action("draft-busy-1") is True
    try:
        assert has_inflight_draft_actions() is True
        r2 = updater.apply_upgrade(eng, trigger="auto", restart_delay_sec=0.0)
        assert r2["deferred"] is True and r2["code"] == "trading_busy"
    finally:
        release_draft_action("draft-busy-1")
    assert has_inflight_draft_actions() is False

    # 3) OrderPreviewStore 存在未过期活跃预览
    pstore = OrderPreviewStore(ttl_sec=60.0)
    pstore.issue({"symbol": "AAPL"}, SimpleNamespace(to_dict=lambda: {"symbol": "AAPL"}))
    assert pstore.has_active() is True
    r3 = updater.apply_upgrade(_fake_engine(preview_store=pstore), trigger="auto", restart_delay_sec=0.0)
    assert r3["deferred"] is True and r3["code"] == "trading_busy"

    # 4) OrderActionPreviewStore 存在挂起动作
    astore = OrderActionPreviewStore()
    astore.mark_pending_action(
        identity_keys=["perm:999"],
        draft_id="d1",
        op="cancel",
        order_snapshots={999: {"identity_key": "perm:999", "status": "Submitted"}},
    )
    assert astore.has_active_or_pending() is True
    r4 = updater.apply_upgrade(_fake_engine(action_store=astore), trigger="auto", restart_delay_sec=0.0)
    assert r4["deferred"] is True and r4["code"] == "trading_busy"

    # 5) 券商存在 PendingSubmit 中间态委托
    r5 = updater.apply_upgrade(
        _fake_engine(open_orders=[SimpleNamespace(status="PendingSubmit")]),
        trigger="auto",
        restart_delay_sec=0.0,
    )
    assert r5["deferred"] is True and r5["code"] == "trading_busy"

    # 6) 排空闸门激活期间，交易写路由返回 503
    engine.start()
    client = TestClient(create_app(engine))
    tok = panel_csrf_token(engine)
    hdrs = {
        "Origin": "http://testserver",
        "Sec-Fetch-Site": "same-origin",
        "Content-Type": "application/json",
        "X-CSRF-Token": tok,
    }
    set_upgrade_draining(True)
    try:
        resp = client.post("/api/order-ticket/preview", json={"symbol": "AAPL"}, headers=hdrs)
        assert resp.status_code == 503
        assert resp.json().get("upgrading") is True
    finally:
        set_upgrade_draining(False)


def test_git_eligibility_guards_and_expected_sha_conflict(tmp_path: Path):
    _, pusher, live = _init_sandbox_git(tmp_path, ver="1.0.0")
    new_sha = _push_release(pusher, ver="1.1.0", note="新版本")

    # 1) 远端白名单不匹配（含伪造前缀域名防绕过校验）
    strict_updater = AutoUpdater(data_dir=tmp_path / "d1", repo_root=live)
    elig_ok, reason, _ = strict_updater.check_git_eligibility()
    assert elig_ok is False and "白名单" in reason
    assert not strict_updater._remote_re.search("https://evil-github.com/Albertsun6/ibkrAI.git")
    assert strict_updater._remote_re.search("https://github.com/Albertsun6/ibkrAI.git")
    assert strict_updater._remote_re.search("git@github.com:Albertsun6/ibkrAI.git")

    # 1b) 开发 git worktree（.git 为文件）默认拦截
    wt_dir = tmp_path / "dev_wt"
    _git(live, "worktree", "add", "-b", "wt-test", str(wt_dir), "HEAD")
    wt_updater = AutoUpdater(data_dir=tmp_path / "d_wt", repo_root=wt_dir, allowed_remote_pattern=r".*")
    wt_ok, wt_reason, _ = wt_updater.check_git_eligibility()
    assert wt_ok is False and "worktree" in wt_reason
    _git(live, "worktree", "remove", "--force", str(wt_dir))

    # 2) 受跟踪文件脏改拦截
    updater = AutoUpdater(data_dir=tmp_path / "d2", repo_root=live, allowed_remote_pattern=r".*")
    (live / "CHANGELOG.md").write_text("dirty local change\n", encoding="utf-8")
    ok_dirty, reason_dirty, _ = updater.check_git_eligibility()
    assert ok_dirty is False and "未提交" in reason_dirty
    _git(live, "checkout", "--", "CHANGELOG.md")

    # 3) 非 main 分支拦截
    _git(live, "checkout", "-b", "feat/dev")
    ok_br, reason_br, _ = updater.check_git_eligibility()
    assert ok_br is False and "main" in reason_br
    _git(live, "checkout", "main")

    # 4) 人工 apply 绑定 expected_sha 漂移返回 target_moved (409)
    res_moved = updater.apply_upgrade(
        _fake_engine(),
        trigger="manual",
        expected_sha="0000000",
        restart_delay_sec=0.0,
    )
    assert res_moved["ok"] is False
    assert res_moved["code"] == "target_moved"
    assert res_moved["status_code"] == 409
    assert res_moved["remote_sha_full"] == new_sha


def test_detached_preflight_quarantine_and_startup_crash_rollback(tmp_path: Path):
    _, pusher, live = _init_sandbox_git(tmp_path, ver="1.0.0")
    old_sha = _git(live, "rev-parse", "HEAD")
    bad_sha = _push_release(pusher, ver="1.0.1", note="语法损坏提交", broken_syntax=True)

    updater = AutoUpdater(data_dir=tmp_path / "data", repo_root=live, allowed_remote_pattern=r".*")
    res_bad = updater.apply_upgrade(_fake_engine(), trigger="auto", restart_delay_sec=0.0)
    assert res_bad["ok"] is False
    assert res_bad["code"] == "preflight_failed"
    # 主工作区 HEAD 纹丝不动，且 bad_sha 被封禁
    assert _git(live, "rev-parse", "HEAD") == old_sha
    assert bad_sha in updater.status()["quarantined_shas"]
    chk_q = updater.check_for_updates(force=True)
    assert chk_q["state"] == "quarantined"

    # 模拟冷启动连续 2 次失败：先手动快进到一个可导入提交，构造 attempts=2 的 pending_upgrade
    good_sha = _push_release(pusher, ver="1.0.2", note="运行期崩溃模拟", broken_syntax=False)
    _git(live, "fetch", "origin", "main")
    _git(live, "merge", "--ff-only", good_sha)
    assert _git(live, "rev-parse", "HEAD") == good_sha

    updater._write_state_patch(
        {
            "pending_upgrade": {
                "old_sha": old_sha,
                "old_version": "1.0.0",
                "target_sha": good_sha,
                "target_version": "1.0.2",
                "attempts": 2,
                "started_at": "2026-12-10T00:00:00Z",
            }
        }
    )
    rolled = updater.reconcile_startup_upgrade_before_serve()
    assert rolled is True
    assert _git(live, "rev-parse", "HEAD") == old_sha
    st = updater.status()
    assert st["pending_upgrade"] is None
    assert good_sha in st["quarantined_shas"]
    assert st["last_receipt"]["rolled_back"] is True


def test_http_update_routes_healthz_boot_id_and_csrf(engine, tmp_path: Path):
    _, pusher, live = _init_sandbox_git(tmp_path, ver="1.0.0")
    _push_release(pusher, ver="1.1.0", note="远端测试")
    engine.start()
    engine.auto_updater = AutoUpdater(
        data_dir=engine.cfg.data_dir,
        repo_root=live,
        allowed_remote_pattern=r".*",
    )
    client = TestClient(create_app(engine))

    hz = client.get("/healthz").json()
    assert hz["ok"] is True
    assert hz["boot_id"] == BOOT_ID

    st = client.get("/api/system/update/status").json()
    assert st["ok"] is True
    assert st["boot_id"] == BOOT_ID
    assert st["settings"]["auto_upgrade_on_open"] is True

    # 未带 X-CSRF-Token 必须 403
    for method, path in (
        ("PUT", "/api/system/update/settings"),
        ("POST", "/api/system/update/check"),
        ("POST", "/api/system/update/auto-boot"),
        ("POST", "/api/system/update/apply"),
    ):
        r403 = client.request(method, path, json={}, headers={"Content-Type": "application/json"})
        assert r403.status_code == 403, f"{method} {path} should reject missing CSRF"

    tok = panel_csrf_token(engine)
    hdrs = {
        "Origin": "http://testserver",
        "Sec-Fetch-Site": "same-origin",
        "Content-Type": "application/json",
        "X-CSRF-Token": tok,
    }
    r_set = client.put(
        "/api/system/update/settings",
        json={"auto_upgrade_on_open": False},
        headers=hdrs,
    )
    assert r_set.status_code == 200
    assert r_set.json()["settings"]["auto_upgrade_on_open"] is False

    r_chk = client.post("/api/system/update/check", json={}, headers=hdrs)
    assert r_chk.status_code == 200
    chk_body = r_chk.json()
    assert chk_body["ok"] is True
    assert chk_body["state"] == "update_available"
    assert chk_body["remote_version"] == "1.1.0"

    # 自动开关关闭时，auto-boot 仅返回状态不重启
    r_boot = client.post("/api/system/update/auto-boot", json={"client_busy": False}, headers=hdrs)
    assert r_boot.status_code == 200
    assert r_boot.json()["upgraded"] is False
    assert r_boot.json()["restarting"] is False


def test_frontend_auto_update_and_cmd_in_node():
    node = shutil.which("node")
    assert node

    script = r"""
const fs = require("fs");
const vm = require("vm");

function mkEl(id) {
  return {
    id,
    textContent: "",
    innerHTML: "",
    hidden: false,
    checked: true,
    disabled: false,
    value: "",
    attrs: {},
    listeners: {},
    style: {},
    classList: {
      _set: new Set(),
      contains(c) { return this._set.has(c); },
      toggle(c, on) { if (on) this._set.add(c); else this._set.delete(c); },
      add(c) { this._set.add(c); },
      remove(c) { this._set.delete(c); },
    },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    addEventListener(n, fn) { (this.listeners[n] = this.listeners[n] || []).push(fn); },
    querySelectorAll() { return []; },
  };
}

const ids = [
  "desk-status", "version-info-box", "version-tag-badge", "update-state-pill",
  "auto-open-toggle", "version-check-btn", "version-upgrade-btn", "version-meta",
  "upd-guard-notice", "upd-guard-title", "upd-guard-desc", "upd-incoming-box",
  "upd-incoming-ver", "upd-incoming-deps", "upd-incoming-commits",
  "upd-boot-banner", "upd-boot-title", "cmd", "cmdl", "cmdq"
];
const els = {};
ids.forEach((id) => { els[id] = mkEl(id); });
let reloaded = 0;
let healthzCalls = 0;
const ss = {};

const window = {
  location: { hash: "#picks", reload() { reloaded += 1; } },
  sessionStorage: {
    getItem(k) { return Object.prototype.hasOwnProperty.call(ss, k) ? ss[k] : null; },
    setItem(k, v) { ss[k] = String(v); },
  },
  document: {
    readyState: "complete",
    body: { appendChild() {} },
    getElementById(id) { return els[id] || null; },
    querySelector(sel) {
      if (sel === 'meta[name="ibkr-csrf"]') return { getAttribute() { return "tok123"; } };
      return null;
    },
    querySelectorAll() { return []; },
    addEventListener() {},
  },
  setTimeout(fn) { return 1; },
  clearTimeout() {},
  setInterval(fn) { window._intervalFn = fn; return 2; },
  clearInterval() {},
  fetch(url) {
    if (String(url).indexOf("/healthz") >= 0) {
      healthzCalls += 1;
      return Promise.resolve({
        ok: true,
        json() {
          return Promise.resolve({ ok: true, boot_id: "newboot999", git_sha: "3f9c2a1", version: "1.8.0" });
        }
      });
    }
    return Promise.resolve({ ok: true, json() { return Promise.resolve({ ok: true }); } });
  },
};
window.window = window;
window.location = window.location;
vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[3], "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[4], "utf8"), window);

// 1) 无版本属性时底栏仍不输出 ver-badge 或升级按钮
els["desk-status"].setAttribute("data-connected", "1");
window.DeskPicksData.renderStatus();
if (els["desk-status"].innerHTML.includes("ver-badge") || els["desk-status"].innerHTML.includes("ver-upd-check")) {
  throw new Error("unexpected footer badge when version empty: " + els["desk-status"].innerHTML);
}

// 2) 渲染待升级状态并验证 XSS 单引号转义与底栏升级胶囊
window.DeskUpdater.render({
  ok: true,
  boot_id: "oldboot111",
  state: "update_available",
  update_available: true,
  remote_version: "1.8.0",
  remote_sha: "3f9c2a1",
  remote_sha_full: "3f9c2a1000",
  commits_behind: 1,
  deps_changed: false,
  commits: [{ sha: "3f9c2a1", date: "2026-12-10", subject: "<img onerror='x'>" }],
  settings: { auto_upgrade_on_open: true }
});
if (els["upd-incoming-commits"].innerHTML.includes("<img") || !els["upd-incoming-commits"].innerHTML.includes("&#39;x&#39;")) {
  throw new Error("XSS escape failed: " + els["upd-incoming-commits"].innerHTML);
}
els["desk-status"].setAttribute("data-version-display", "v1.7.0 · a8dcce6");
window.DeskPicksData.renderStatus();
if (!els["desk-status"].innerHTML.includes("ver-upd-check") || !els["desk-status"].innerHTML.includes("ver-upd-pill")) {
  throw new Error("missing footer update controls: " + els["desk-status"].innerHTML);
}

// 3) Cmd+K 包含 >更新 动作
const actions = window.DeskCmd.cmdItems(">更新", {});
if (!actions.some((a) => a.symbol === "act:update")) {
  throw new Error("missing act:update in Cmd+K");
}

// 4) boot_id 变化触发 reload
window.DeskUpdater.waitForRestart("oldboot111", "v1.8.0 · 3f9c2a1", "3f9c2a1");
if (typeof window._intervalFn !== "function") throw new Error("missing poll interval");
window._intervalFn();

Promise.resolve().then(() => Promise.resolve()).then(() => Promise.resolve()).then(() => {
  if (healthzCalls < 1 || reloaded !== 1) {
    throw new Error("expected reload on new boot_id, got calls=" + healthzCalls + " reloaded=" + reloaded);
  }
  console.log("ok");
});
"""
    proc = subprocess.run(
        [
            node,
            "-e",
            script,
            str(STATIC_DIR / "desk-core.js"),
            str(STATIC_DIR / "desk-picks-data.js"),
            str(STATIC_DIR / "auto-update.js"),
            str(STATIC_DIR / "desk-cmd.js"),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout


def test_apply_upgrade_creates_pre_upgrade_backup_and_aborts_on_failure(tmp_path: Path, monkeypatch):
    import json
    from ibkr_engine.backup import verify_restore_backup
    from ibkr_engine.state_machine import EngineStore

    _, pusher, live = _init_sandbox_git(tmp_path, ver="1.0.0")
    data_dir = tmp_path / "data"
    store = EngineStore.open(data_dir / "engine.db")
    store.set_meta("pre.upgrade.key", "before")
    store.conn.close()

    old_sha = _git(live, "rev-parse", "HEAD")
    target_sha = _push_release(pusher, ver="1.1.0", note="带库快照升级")

    updater = AutoUpdater(
        data_dir=data_dir,
        repo_root=live,
        allowed_remote_pattern=r".*",
    )
    eng = _fake_engine()

    # 1) 快照抛错 -> Fail-Closed 中止升级，排空闸门复位且 HEAD 不动
    def _boom(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr("ibkr_engine.backup.create_backup", _boom)
    try:
        fail_res = updater.apply_upgrade(eng, trigger="manual", expected_sha=target_sha, run_pip=False, restart_delay_sec=10.0)
        assert fail_res["ok"] is False
        assert fail_res["code"] == "backup_failed"
        assert is_upgrade_draining() is False
        assert _git(live, "rev-parse", "HEAD") == old_sha
    finally:
        set_upgrade_draining(False)

    # 2) 恢复正常快照 -> 升级成功且 pending_upgrade / audit 均记录合法 pre-upgrade 快照路径
    monkeypatch.undo()
    try:
        ok_res = updater.apply_upgrade(eng, trigger="manual", expected_sha=target_sha, run_pip=False, restart_delay_sec=10.0)
        assert ok_res["ok"] is True, ok_res
        assert ok_res["upgraded"] is True
        state = json.loads((data_dir / "auto_update.json").read_text(encoding="utf-8"))
        bkp_path = Path(state["pending_upgrade"]["pre_upgrade_backup"])
        assert bkp_path.is_dir()
        assert "pre-upgrade-" in bkp_path.name
        assert verify_restore_backup(bkp_path)["ok"] is True
        audit_detail = json.loads(eng._audits[-1][1]["detail"])
        assert audit_detail["pre_upgrade_backup"] == str(bkp_path)
    finally:
        set_upgrade_draining(False)

    # 3) F4 Fail-Closed：默认 require_db_backup=True 时缺失 engine.db 或路径非普通文件必须拒绝升级且不动 HEAD
    empty_data = tmp_path / "missing_db_data"
    empty_data.mkdir(parents=True)
    target_sha_2 = _push_release(pusher, ver="1.2.0", note="缺库阻断测试")
    upd_missing = AutoUpdater(data_dir=empty_data, repo_root=live, allowed_remote_pattern=r".*")
    head_before = _git(live, "rev-parse", "HEAD")
    try:
        res_miss = upd_missing.apply_upgrade(_fake_engine(), trigger="manual", expected_sha=target_sha_2, run_pip=False, restart_delay_sec=10.0)
        assert res_miss["ok"] is False
        assert res_miss["code"] == "backup_failed"
        assert is_upgrade_draining() is False
        assert _git(live, "rev-parse", "HEAD") == head_before
    finally:
        set_upgrade_draining(False)

    # 目录冒充 engine.db 同样拦截
    dir_db_data = tmp_path / "dir_db_data"
    (dir_db_data / "engine.db").mkdir(parents=True)
    upd_dir = AutoUpdater(data_dir=dir_db_data, repo_root=live, allowed_remote_pattern=r".*")
    try:
        res_dir = upd_dir.apply_upgrade(_fake_engine(), trigger="manual", expected_sha=target_sha_2, run_pip=False, restart_delay_sec=10.0)
        assert res_dir["ok"] is False
        assert res_dir["code"] == "backup_failed"
        assert is_upgrade_draining() is False
        assert _git(live, "rev-parse", "HEAD") == head_before
    finally:
        set_upgrade_draining(False)


def test_rollback_after_forward_schema_migration_and_backup_restore(tmp_path: Path):
    from datetime import datetime, timezone
    import json
    import sqlite3
    import sys
    from ibkr_engine.backup import restore_backup, verify_restore_backup
    from ibkr_engine.models import ObservedExecution, OrderIntent
    from ibkr_engine.state_machine import EngineStore

    _, pusher, live = _init_sandbox_git(tmp_path, ver="1.0.0")
    # F12：在沙箱仓中拷入真实 ibkr_engine 源码，确保隔离子进程真实冷启动加载回退版本代码
    src_real = ROOT / "src" / "ibkr_engine"
    dst_pkg = pusher / "restart" / "engine" / "src" / "ibkr_engine"
    shutil.rmtree(dst_pkg)
    shutil.copytree(src_real, dst_pkg, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (dst_pkg / "__init__.py").write_text('__version__ = "1.0.0"\n', encoding="utf-8")
    _git(pusher, "add", ".")
    _git(pusher, "commit", "-m", "seed real engine source v1.0.0")
    _git(pusher, "push", "origin", "main")
    _git(live, "pull", "--ff-only", "origin", "main")

    data_dir = tmp_path / "data"
    db_path = data_dir / "engine.db"
    store = EngineStore.open(db_path)
    store.create_draft(
        OrderIntent(
            idempotency_key="idem-rb-1",
            strategy_id="s",
            rule_id="r",
            symbol="MSFT",
            con_id=272093,
            side="BUY",
            qty=5,
            order_type="LMT",
            limit_price=410.0,
            reason="回退兼容测试",
            target_qty=5,
            current_qty=0,
            notional_usd=2050.0,
        )
    )
    store.observe_execution(
        ObservedExecution(
            exec_id="rb.exec.001",
            ib_order_id=1,
            symbol="MSFT",
            side="BOT",
            qty=5.0,
            price=410.0,
            time=datetime(2026, 12, 18, 15, 0, tzinfo=timezone.utc),
            con_id=272093,
            client_id=71,
            account="DU00000000",
            commission=1.0,
            currency="USD",
            sec_type="STK",
        ),
        engine_client_id=71,
    )
    store.set_meta("schema.phase", "v1_old")
    store.conn.close()

    old_sha = _git(live, "rev-parse", "HEAD")
    # 推送新版（仅改版本号与无害模块，保留真实 ibkr_engine 源码供回退后真实冷启动导入）
    (pusher / "VERSION").write_text("2.0.0\n", encoding="utf-8")
    (pusher / "CHANGELOG.md").write_text("# Changelog\n\n## [2.0.0] - 2026-12-19\n\n- v2\n", encoding="utf-8")
    (pusher / "restart" / "engine" / "pyproject.toml").write_text(
        '[project]\nname = "ibkr-engine"\nversion = "2.0.0"\ndependencies = [\n  "fastapi>=0.115.0",\n]\n',
        encoding="utf-8",
    )
    (dst_pkg / "__init__.py").write_text('__version__ = "2.0.0"\n', encoding="utf-8")
    _git(pusher, "add", ".")
    _git(pusher, "commit", "-m", "release 2.0.0 forward migration")
    _git(pusher, "push", "origin", "main")
    target_sha = _git(pusher, "rev-parse", "HEAD")

    updater = AutoUpdater(data_dir=data_dir, repo_root=live, allowed_remote_pattern=r".*")
    try:
        up = updater.apply_upgrade(
            _fake_engine(),
            trigger="manual",
            expected_sha=target_sha,
            run_pip=False,
            restart_delay_sec=10.0,
        )
        assert up["ok"] is True
        assert _git(live, "rev-parse", "HEAD") == target_sha
    finally:
        set_upgrade_draining(False)

    # 模拟新版冷启动执行了向前 Schema 迁移（新增列与新表并写入新版状态）
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("ALTER TABLE engine_meta ADD COLUMN v2_note TEXT NOT NULL DEFAULT ''")
        conn.execute("CREATE TABLE v2_extra (id INTEGER PRIMARY KEY, val TEXT NOT NULL)")
        conn.execute("INSERT INTO v2_extra(id, val) VALUES (1, 'new-only')")
        conn.execute("UPDATE engine_meta SET value = 'v2_migrated', v2_note = 'added' WHERE key = 'schema.phase'")
        conn.commit()
    finally:
        conn.close()

    # 连续 2 次冷启动未达健康态 -> 自动 git reset --keep 回退旧代码并保留 pre_upgrade_backup 指针
    assert updater.reconcile_startup_upgrade_before_serve() is False
    assert updater.reconcile_startup_upgrade_before_serve() is True
    assert _git(live, "rev-parse", "HEAD") == old_sha

    state = json.loads((data_dir / "auto_update.json").read_text(encoding="utf-8"))
    bkp_dir = Path(state["last_receipt"]["pre_upgrade_backup"])
    assert state["last_receipt"]["rolled_back"] is True
    assert target_sha in state["quarantined_shas"]
    assert bkp_dir.is_dir()

    # 1) F12：在隔离子进程中从回退后的 live/restart/engine/src 真实冷启动加载 EngineStore 并核验版本与可读性
    live_src = str(live / "restart" / "engine" / "src")
    probe = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import json, pathlib, ibkr_engine, ibkr_engine.state_machine as sm; "
                "s = sm.EngineStore.open(pathlib.Path(r'" + str(db_path) + "')); "
                "out = {'ver': ibkr_engine.__version__, 'file': sm.__file__, "
                "'drafts': len(s.list_drafts()), 'execs': len(s.list_observed_executions()), "
                "'phase': s.get_meta('schema.phase')}; s.conn.close(); print(json.dumps(out))"
            ),
        ],
        capture_output=True,
        text=True,
        env={"PYTHONPATH": live_src},
    )
    assert probe.returncode == 0, probe.stderr or probe.stdout
    info = json.loads(probe.stdout)
    assert info["ver"] == "1.0.0"
    assert Path(info["file"]).resolve().is_relative_to(Path(live_src).resolve())
    assert info["drafts"] == 1 and info["execs"] == 1 and info["phase"] == "v2_migrated"

    # 2) F12：模拟不兼容向前迁移（重命名 drafts 表）-> 旧版子进程冷启动显式报错，再从 pre_upgrade_backup 完整恢复
    conn_bad = sqlite3.connect(str(db_path))
    try:
        conn_bad.execute("ALTER TABLE drafts RENAME TO drafts_v2_incompatible")
        conn_bad.commit()
    finally:
        conn_bad.close()
    probe_bad = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import pathlib, ibkr_engine.state_machine as sm; "
                "s = sm.EngineStore.open(pathlib.Path(r'" + str(db_path) + "')); "
                "assert len(s.list_drafts()) == 1; s.conn.close()"
            ),
        ],
        capture_output=True,
        text=True,
        env={"PYTHONPATH": live_src},
    )
    assert probe_bad.returncode != 0

    # 3) F5：使用 pre_upgrade_backup 精确还原至升级前数据库，且失败 SHA 隔离状态与回执不得被快照覆盖清除
    assert verify_restore_backup(bkp_dir)["ok"] is True
    rest = restore_backup(bkp_dir, data_dir, force=True)
    assert rest["ok"] is True
    state_after = json.loads((data_dir / "auto_update.json").read_text(encoding="utf-8"))
    assert target_sha in state_after["quarantined_shas"]
    assert state_after["last_receipt"]["rolled_back"] is True

    restored_store = EngineStore.open(db_path)
    try:
        assert restored_store.get_meta("schema.phase") == "v1_old"
        tables = {
            r[0] for r in restored_store.conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert "v2_extra" not in tables
        assert "drafts" in tables
        assert len(restored_store.list_drafts()) == 1
        assert len(restored_store.list_observed_executions()) == 1
    finally:
        restored_store.conn.close()


def test_upgrade_waits_for_the_other_instance(tmp_path: Path):
    """实盘和模拟盘共用一份代码：一个在跑自动交易，另一个也不能升级。"""
    _, pusher, live = _init_sandbox_git(tmp_path, ver="1.0.0")
    new_sha = _push_release(pusher, ver="1.0.1")
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        paper = AutoUpdater(data_dir=tmp_path / "paper", repo_root=live, allowed_remote_pattern=r".*", require_db_backup=False)
        real = AutoUpdater(data_dir=tmp_path / "real", repo_root=live, allowed_remote_pattern=r".*", require_db_backup=False)
        assert paper.lock_path == real.lock_path

        real.check_trading_busy = lambda engine: (True, "自动交易 AT1 在跑")
        real.report_busy(_fake_engine())
        folder = real._shared_dir() / "hetian-running"
        mine = next(folder.glob("*.json"))
        mine.rename(folder / f"{other.pid}.json")

        for trigger in ("startup", "manual"):
            res = paper.apply_upgrade(_fake_engine(), trigger=trigger, run_pip=False, restart_delay_sec=0.0)
            assert not res["upgraded"] and "另一个合天在忙：自动交易 AT1 在跑" in res["message"], res
        assert _git(live, "rev-parse", "HEAD") != new_sha
    finally:
        other.kill()
        other.wait()
    # 那个合天已经退出：不再挡着。
    assert paper._others_busy() == ""
    res = paper.apply_upgrade(_fake_engine(), trigger="startup", run_pip=False, restart_delay_sec=0.0)
    assert res["upgraded"], res
    set_upgrade_draining(False)


def test_startup_rollback_puts_dependencies_back(tmp_path: Path, monkeypatch):
    _, pusher, live = _init_sandbox_git(tmp_path, ver="1.0.0")
    old_sha = _git(live, "rev-parse", "HEAD")
    (pusher / "restart" / "engine" / "requirements.lock").write_text("httpx==2\n", encoding="utf-8")
    _git(pusher, "add", "restart/engine")
    new_sha = _push_release(pusher, ver="1.0.1")
    _git(live, "pull", "--ff-only")
    installed = []
    monkeypatch.setattr(AutoUpdater, "_install_deps", staticmethod(lambda d: installed.append(_git(live, "rev-parse", "HEAD")) or ""))
    updater = AutoUpdater(data_dir=tmp_path / "data", repo_root=live, allowed_remote_pattern=r".*")
    updater._write_state_patch({"pending_upgrade": {"old_sha": old_sha, "target_sha": new_sha, "attempts": 2}})
    assert updater.reconcile_startup_upgrade_before_serve() is True
    assert installed == [old_sha]
