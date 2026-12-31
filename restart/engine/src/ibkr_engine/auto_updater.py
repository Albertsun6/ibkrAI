"""合天双时机自动快进升级、原子交易排空闸门与冷启动回滚引擎（ADR-0018）。

安全红线：
- 本模块仅执行受控 Git 快进检查/合并、离体导入预检与本地进程平滑自重启，绝不触碰任何报单接口。
- 合并前强制完成离体 detached worktree 子进程 import 预检与服务端交易空闲校验（含自动交易没在跑、也没有快开始的）。
- 异常一律使用 git reset --keep 回退，绝不清理未跟踪运行数据（data/*.db、.env）。
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import importlib.util
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
import tomllib
from typing import Any, Callable
import uuid

from ibkr_engine.atomic_json import atomic_update_json, read_json_safe
from ibkr_engine.trading.order_checks import TRANSITIONAL_ORDER_STATUS, has_inflight_draft_actions
from ibkr_engine.version_info import SEMVER_RE, find_repo_root, get_build_info

logger = logging.getLogger("ibkr_engine.auto_updater")

BOOT_ID: str = uuid.uuid4().hex[:12]
STATE_FILE_NAME = "auto_update.json"
LOCK_FILE_NAME = "upgrade.lock"
RUNNING_DIR_NAME = "hetian-running"
STAGE_DIR_NAME = "upgrade_stage"
FETCH_CACHE_SEC = 45.0
MAX_QUARANTINED = 20
DEFAULT_REMOTE_RE = r"^(?:https://|ssh://git@|git@)github\.com[:/]Albertsun6/ibkrAI(?:\.git)?/?$"

_GATE_LOCK = threading.Lock()
_UPGRADE_DRAINING = False


def is_upgrade_draining() -> bool:
    """只读探测引擎是否已进入升级切换排空窗口（期间交易写路由返回 503）。"""
    with _GATE_LOCK:
        return _UPGRADE_DRAINING


def set_upgrade_draining(active: bool) -> None:
    """显式设置或复位升级排空状态。"""
    global _UPGRADE_DRAINING
    with _GATE_LOCK:
        _UPGRADE_DRAINING = bool(active)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    val = raw.strip().lower()
    if val in {"0", "false", "no", "off"}:
        return False
    if val in {"1", "true", "yes", "on"}:
        return True
    return default


def _parse_pyproject_deps(raw_toml: str) -> list[str] | None:
    if not raw_toml.strip():
        return None
    try:
        parsed = tomllib.loads(raw_toml)
    except Exception:
        return None
    proj = parsed.get("project")
    if not isinstance(proj, dict):
        return None
    deps = proj.get("dependencies")
    if not isinstance(deps, list):
        return []
    return sorted(str(item).strip() for item in deps if str(item).strip())


class AutoUpdater:
    """合天自动快进升级与人工检测状态机。"""

    def __init__(
        self,
        *,
        data_dir: Path,
        repo_root: Path | None = None,
        remote: str = "origin",
        branch: str = "main",
        allowed_remote_pattern: str | None = None,
        allow_worktree: bool | None = None,
        fetch_cache_sec: float = FETCH_CACHE_SEC,
        mono_fn: Callable[[], float] | None = None,
        require_db_backup: bool = True,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.repo_root = Path(repo_root).resolve() if repo_root is not None else find_repo_root()
        self.remote = remote
        self.branch = branch
        pattern = (
            allowed_remote_pattern
            if allowed_remote_pattern is not None
            else (os.environ.get("IBKR_ENGINE_UPGRADE_REPO_PATTERN") or DEFAULT_REMOTE_RE)
        )
        self._remote_re = re.compile(pattern)
        self._allow_worktree = (
            bool(allow_worktree)
            if allow_worktree is not None
            else _env_bool("IBKR_ENGINE_UPGRADE_ALLOW_WORKTREE", False)
        )
        self._fetch_cache_sec = max(0.0, float(fetch_cache_sec))
        self._mono_fn = mono_fn or time.monotonic
        self.require_db_backup = bool(require_db_backup)
        self._fetch_lock = threading.Lock()
        self._last_check_mono: float | None = None
        self._last_check_result: dict[str, Any] | None = None
        self._restart_cb: Callable[[], None] | None = None
        self._shared: Path | None = None

    @property
    def state_path(self) -> Path:
        return self.data_dir / STATE_FILE_NAME

    @property
    def lock_path(self) -> Path:
        return (self._shared_dir() or self.data_dir) / LOCK_FILE_NAME

    def _shared_dir(self) -> Path | None:
        """同一份代码下几个合天（实盘、模拟盘）共用的地方：这份代码自己的 git 目录。"""
        if self._shared is None:
            p = self._run_git(["rev-parse", "--absolute-git-dir"], timeout=4.0)
            if p.returncode == 0 and p.stdout.strip():
                self._shared = Path(p.stdout.strip())
        return self._shared

    def report_busy(self, engine: Any) -> None:
        """每一轮把自己忙不忙写给同一份代码下的其他合天看：升级换的是大家共用的代码。"""
        shared = self._shared_dir()
        if shared is None:
            return
        busy, reason = self.check_trading_busy(engine)
        folder = shared / RUNNING_DIR_NAME
        folder.mkdir(exist_ok=True)
        tmp = folder / f"{os.getpid()}.tmp"
        tmp.write_text(json.dumps({"at": time.time(), "busy": reason if busy else ""}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(folder / f"{os.getpid()}.json")

    def _others_busy(self) -> str:
        shared = self._shared_dir()
        for path in sorted((shared / RUNNING_DIR_NAME).glob("*.json")) if shared else []:
            try:
                pid = int(path.stem)
                if pid == os.getpid():
                    continue
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    path.unlink(missing_ok=True)
                    continue
                row = json.loads(path.read_text(encoding="utf-8"))
                # 超过 10 分钟没更新，多半是重启后别的程序用了同一个编号。
                if row.get("busy") and time.time() - float(row.get("at") or 0) < 600:
                    return str(row["busy"])
            except (OSError, ValueError):
                return "无法确认另一个合天忙不忙"
        return ""

    def bind_restart_callback(self, cb: Callable[[], None] | None) -> None:
        self._restart_cb = cb

    def _git_env(self) -> dict[str, str]:
        env = dict(os.environ)
        env["GIT_TERMINAL_PROMPT"] = "0"
        env.setdefault("GIT_SSH_COMMAND", "ssh -oBatchMode=yes")
        return env

    def _run_git(
        self,
        args: list[str],
        *,
        timeout: float = 10.0,
    ) -> subprocess.CompletedProcess[str]:
        if self.repo_root is None:
            return subprocess.CompletedProcess(args, 1, "", "未找到仓库根目录")
        try:
            return subprocess.run(
                ["git", "-C", str(self.repo_root), *args],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                env=self._git_env(),
            )
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(args, 124, "", f"git 命令超时 ({timeout:.0f}s)")
        except Exception as exc:
            return subprocess.CompletedProcess(args, 1, "", str(exc))

    def _read_state(self) -> dict[str, Any]:
        raw = read_json_safe(self.state_path, {})
        return dict(raw) if isinstance(raw, dict) else {}

    def _write_state_patch(self, patch: dict[str, Any]) -> dict[str, Any]:
        self.data_dir.mkdir(parents=True, exist_ok=True)

        def _upd(cur: Any) -> dict[str, Any]:
            bag = dict(cur) if isinstance(cur, dict) else {}
            bag.update(patch)
            return bag

        return atomic_update_json(self.state_path, _upd, default={})

    def _quarantine_sha(self, sha: str) -> list[str]:
        full = str(sha or "").strip()
        if not full:
            return list(self._read_state().get("quarantined_shas") or [])

        def _upd(cur: Any) -> dict[str, Any]:
            bag = dict(cur) if isinstance(cur, dict) else {}
            items = [str(x).strip() for x in (bag.get("quarantined_shas") or []) if str(x).strip()]
            if full not in items:
                items.append(full)
            bag["quarantined_shas"] = items[-MAX_QUARANTINED:]
            return bag

        out = atomic_update_json(self.state_path, _upd, default={})
        return list(out.get("quarantined_shas") or [])

    def settings(self) -> dict[str, Any]:
        st = self._read_state()
        env_enabled = _env_bool("IBKR_ENGINE_AUTO_UPGRADE", True)
        raw_open = st.get("auto_upgrade_on_open", True)
        raw_startup = st.get("auto_upgrade_on_startup", True)
        return {
            "auto_upgrade_on_open": bool(raw_open) and env_enabled,
            "auto_upgrade_on_startup": bool(raw_startup) and env_enabled,
            "env_disabled": not env_enabled,
        }

    def update_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        patch: dict[str, Any] = {}
        if "auto_upgrade_on_open" in payload:
            patch["auto_upgrade_on_open"] = bool(payload["auto_upgrade_on_open"])
        if "auto_upgrade_on_startup" in payload:
            patch["auto_upgrade_on_startup"] = bool(payload["auto_upgrade_on_startup"])
        if patch:
            self._write_state_patch(patch)
        return self.settings()

    @contextmanager
    def _file_lock(self) -> Iterator[bool]:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        fh = open(self.lock_path, "a+", encoding="utf-8")
        acquired = False
        try:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
            except BlockingIOError:
                acquired = False
            yield acquired
        finally:
            if acquired:
                try:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                except OSError:
                    pass
            fh.close()

    def check_git_eligibility(self) -> tuple[bool, str, dict[str, Any]]:
        info: dict[str, Any] = {
            "repo_root": str(self.repo_root) if self.repo_root else "",
            "branch": "",
            "remote_url": "",
            "dirty": False,
            "is_worktree": False,
        }
        if self.repo_root is None:
            return False, "未找到 Git 仓库根目录", info
        dot_git = self.repo_root / ".git"
        if not dot_git.exists():
            return False, "当前运行目录缺少 .git 元数据", info
        if dot_git.is_file():
            info["is_worktree"] = True
            if not self._allow_worktree:
                return False, "当前为隔离开发 worktree，已保护本地分支免受自动覆盖", info

        rem = self._run_git(["remote", "get-url", self.remote], timeout=4.0)
        if rem.returncode != 0 or not rem.stdout.strip():
            return False, f"未配置远端仓库 {self.remote}", info
        remote_url = rem.stdout.strip()
        info["remote_url"] = remote_url
        if not self._remote_re.search(remote_url):
            return False, f"远端地址未命中受信任白名单：{remote_url}", info

        br = self._run_git(["rev-parse", "--abbrev-ref", "HEAD"], timeout=4.0)
        branch = br.stdout.strip() if br.returncode == 0 else ""
        info["branch"] = branch
        if branch != self.branch:
            return False, f"当前分支为 {branch or 'detached'}（非 {self.branch}），已跳过自动覆盖主干", info

        st = self._run_git(["status", "--porcelain", "--untracked-files=no"], timeout=4.0)
        dirty = bool(st.stdout.strip()) if st.returncode == 0 else True
        info["dirty"] = dirty
        if dirty:
            return False, "检测到受跟踪文件存在未提交改动，已拦截覆盖以保护本地代码", info

        return True, "", info

    def check_trading_busy(self, engine: Any) -> tuple[bool, str]:
        if has_inflight_draft_actions():
            return True, "当前存在提交或撤单执行中的草稿互斥锁"
        desk = getattr(engine, "order_desk", None)
        if desk is not None and desk.client.ledger.busy():
            return True, "下单程序手上还有没办完的单"
        pstore = getattr(engine, "_order_previews", None)
        if pstore is not None and callable(getattr(pstore, "has_active", None)):
            try:
                if pstore.has_active():
                    return True, "当前存在未关闭的活跃下单核对预览"
            except Exception:
                return True, "无法确认下单预览空闲状态"
        astore = getattr(engine, "_order_action_previews", None)
        if astore is not None and callable(getattr(astore, "has_active_or_pending", None)):
            try:
                if astore.has_active_or_pending():
                    return True, "当前存在活跃改撤预览或等待券商回报的挂起指令"
            except Exception:
                return True, "无法确认改撤预览空闲状态"
        broker = getattr(engine, "broker", None)
        open_fn = getattr(broker, "open_orders", None)
        if callable(open_fn):
            try:
                for order in open_fn() or []:
                    st = str(getattr(order, "status", "") or "").strip().lower()
                    if st in TRANSITIONAL_ORDER_STATUS:
                        return True, f"存在处于中间态（{getattr(order, 'status', st)}）的在途委托"
            except Exception:
                return True, "无法确认活动委托中间态"
        if getattr(engine, "auto_trade_live", None) is not None:
            from ibkr_engine.grid.auto_trade import latest

            try:
                program = engine.auto_trade_paper if engine.cfg.is_paper else engine.auto_trade_live
                if why := program.holding(latest(engine.store.conn), engine.clock.now_utc().timestamp()):
                    return True, why
            except Exception:
                return True, "无法确认自动交易有没有在跑"
        return False, ""

    def _compute_deps_changed(self, local_ref: str, remote_ref: str) -> bool:
        p_local = self._run_git(["show", f"{local_ref}:restart/engine/pyproject.toml"], timeout=4.0)
        p_remote = self._run_git(["show", f"{remote_ref}:restart/engine/pyproject.toml"], timeout=4.0)
        if p_local.returncode != 0 or p_remote.returncode != 0:
            return False
        if self._pinned(local_ref) != self._pinned(remote_ref):
            return True
        d_local = _parse_pyproject_deps(p_local.stdout)
        d_remote = _parse_pyproject_deps(p_remote.stdout)
        if d_local is None or d_remote is None:
            return False
        return d_local != d_remote

    def _pinned(self, ref: str) -> tuple[list[str], list[str]]:
        """锁定的版本和自带的 ibapi。只改注释或说明不算。"""
        lock = self._run_git(["show", f"{ref}:restart/engine/requirements.lock"], timeout=4.0).stdout
        tree = self._run_git(["ls-tree", "-r", f"{ref}:restart/engine/vendor"], timeout=4.0).stdout
        return (
            sorted(x.strip() for x in lock.splitlines() if x.strip() and not x.startswith("#")),
            [x for x in tree.splitlines() if not x.endswith(".md")],
        )

    @staticmethod
    def _install_deps(eng_dir: Path) -> str:
        """按锁定的版本装。装好回空串，装不上回原因。用 uv 建的环境里没有 pip，就用 uv。"""
        if importlib.util.find_spec("pip"):
            tool = [sys.executable, "-m", "pip", "install", "--quiet"]
        else:
            uv = shutil.which("uv") or str(Path.home() / ".local" / "bin" / "uv")
            tool = [uv, "pip", "install", "--quiet", "--python", sys.executable]
        lock = eng_dir / "requirements.lock"
        pinned = (["-r", str(lock)] if lock.is_file() else []) + [str(p) for p in sorted((eng_dir / "vendor").glob("ibapi-*"))]
        try:
            for what in ([pinned] if pinned else []) + [["--no-deps", "-e", str(eng_dir)]]:
                p = subprocess.run([*tool, *what], capture_output=True, text=True, timeout=180.0, check=False)
                if p.returncode != 0:
                    return (p.stderr or p.stdout or "安装失败").strip()
        except Exception as exc:
            return str(exc) or type(exc).__name__
        return ""

    def _read_remote_version(self, remote_ref: str, fallback: str) -> str:
        p = self._run_git(["show", f"{remote_ref}:VERSION"], timeout=4.0)
        if p.returncode == 0:
            raw = p.stdout.strip()
            if raw and SEMVER_RE.match(raw):
                return raw
        return fallback

    def _read_commits_between(self, local_ref: str, remote_ref: str) -> tuple[int, list[dict[str, str]]]:
        cnt_p = self._run_git(["rev-list", "--count", f"{local_ref}..{remote_ref}"], timeout=4.0)
        try:
            count = int(cnt_p.stdout.strip()) if cnt_p.returncode == 0 else 0
        except ValueError:
            count = 0
        log_p = self._run_git(
            ["log", "--format=%h%x1f%cs%x1f%s", "-n", "8", f"{local_ref}..{remote_ref}"],
            timeout=4.0,
        )
        commits: list[dict[str, str]] = []
        if log_p.returncode == 0:
            for line in log_p.stdout.splitlines():
                parts = line.split("\x1f", 2)
                if len(parts) == 3:
                    commits.append({"sha": parts[0], "date": parts[1], "subject": parts[2]})
        return count, commits

    def check_for_updates(self, *, force: bool = False) -> dict[str, Any]:
        with self._fetch_lock:
            now_m = self._mono_fn()
            if (
                not force
                and self._last_check_result is not None
                and self._last_check_mono is not None
                and (now_m - self._last_check_mono) < self._fetch_cache_sec
            ):
                cached = dict(self._last_check_result)
                cached["cached"] = True
                return cached

            build = get_build_info(repo_root=self.repo_root)
            st_disk = self._read_state()
            quarantined = [str(x) for x in (st_disk.get("quarantined_shas") or [])]
            checked_at = _utc_now_iso()

            elig_ok, elig_reason, elig_info = self.check_git_eligibility()
            base: dict[str, Any] = {
                "ok": True,
                "cached": False,
                "checked_at": checked_at,
                "boot_id": BOOT_ID,
                "local_version": build["version"],
                "local_sha": build["git_sha"],
                "local_display": build["display"],
                "eligible": elig_ok,
                "eligibility_reason": elig_reason,
                "branch": elig_info["branch"],
                "remote_version": build["version"],
                "remote_sha": build["git_sha"],
                "remote_sha_full": "",
                "update_available": False,
                "commits_behind": 0,
                "commits": [],
                "deps_changed": False,
                "state": "ineligible" if not elig_ok else "up_to_date",
                "message": elig_reason if not elig_ok else "已是最新版本",
                "settings": self.settings(),
                "last_receipt": st_disk.get("last_receipt"),
            }
            if not elig_ok:
                self._last_check_mono = now_m
                self._last_check_result = dict(base)
                self._write_state_patch({"last_check": base})
                return base

            fetch_p = self._run_git(
                ["fetch", "--quiet", "--tags", self.remote, self.branch],
                timeout=12.0,
            )
            if fetch_p.returncode != 0:
                err_msg = (fetch_p.stderr or fetch_p.stdout or "无法连接远端仓库").strip()
                base.update(
                    {
                        "ok": False,
                        "state": "fetch_failed",
                        "message": f"检测更新失败：{err_msg[:180]}",
                    }
                )
                return base

            local_full = self._run_git(["rev-parse", "HEAD"], timeout=4.0).stdout.strip()
            remote_ref = f"{self.remote}/{self.branch}"
            remote_full = self._run_git(["rev-parse", remote_ref], timeout=4.0).stdout.strip()
            base["local_sha_full"] = local_full
            base["remote_sha_full"] = remote_full
            base["remote_sha"] = remote_full[:7]

            if not remote_full or local_full == remote_full:
                self._last_check_mono = now_m
                self._last_check_result = dict(base)
                self._write_state_patch({"last_check": base})
                return base

            anc = self._run_git(["merge-base", "--is-ancestor", local_full, remote_full], timeout=4.0)
            if anc.returncode != 0:
                base.update(
                    {
                        "state": "ahead_or_diverged",
                        "message": "本地提交领先于远端或存在分叉，已跳过自动快进",
                    }
                )
                self._last_check_mono = now_m
                self._last_check_result = dict(base)
                self._write_state_patch({"last_check": base})
                return base

            remote_ver = self._read_remote_version(remote_ref, build["version"])
            behind_cnt, commits = self._read_commits_between(local_full, remote_ref)
            deps_changed = self._compute_deps_changed(local_full, remote_ref)
            is_q = remote_full in quarantined
            state_str = "quarantined" if is_q else "update_available"
            msg_str = (
                f"远端版本 v{remote_ver} ({remote_full[:7]}) 曾启动失败已被安全封禁"
                if is_q
                else f"发现新版本 v{remote_ver} · {remote_full[:7]}（落后 {behind_cnt} 个提交）"
            )
            base.update(
                {
                    "remote_version": remote_ver,
                    "remote_display": f"v{remote_ver} · {remote_full[:7]}",
                    "update_available": not is_q,
                    "commits_behind": behind_cnt,
                    "commits": commits,
                    "deps_changed": deps_changed,
                    "state": state_str,
                    "message": msg_str,
                }
            )
            self._last_check_mono = now_m
            self._last_check_result = dict(base)
            self._write_state_patch({"last_check": base})
            return base

    def _preflight_import_in_dir(self, repo_dir: Path) -> tuple[bool, str]:
        src_dir = repo_dir / "restart" / "engine" / "src"
        if not src_dir.is_dir():
            return False, "候选版本缺少 restart/engine/src 目录"
        env = dict(os.environ)
        prev_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = f"{src_dir}{os.pathsep}{prev_pp}" if prev_pp else str(src_dir)
        try:
            proc = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "import ibkr_engine, ibkr_engine.version_info, ibkr_engine.auto_updater, ibkr_engine.__main__, ibkr_engine.web.app",
                ],
                capture_output=True,
                text=True,
                timeout=10.0,
                check=False,
                env=env,
            )
            if proc.returncode == 0:
                return True, ""
            detail = (proc.stderr or proc.stdout or "import 失败").strip()
            return False, detail[-300:]
        except subprocess.TimeoutExpired:
            return False, "离体导入预检超时 (10s)"
        except Exception as exc:
            return False, str(exc)

    def _run_detached_stage_preflight(self, target_sha: str) -> tuple[bool, str]:
        stage_dir = self.data_dir / STAGE_DIR_NAME
        if stage_dir.exists():
            self._run_git(["worktree", "remove", "--force", str(stage_dir)], timeout=8.0)
            shutil.rmtree(stage_dir, ignore_errors=True)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        add_p = self._run_git(["worktree", "add", "--detach", str(stage_dir), target_sha], timeout=15.0)
        if add_p.returncode != 0:
            err = (add_p.stderr or add_p.stdout or "创建离体预检 worktree 失败").strip()
            return False, err[:240]
        try:
            return self._preflight_import_in_dir(stage_dir)
        finally:
            self._run_git(["worktree", "remove", "--force", str(stage_dir)], timeout=8.0)
            shutil.rmtree(stage_dir, ignore_errors=True)
            self._run_git(["worktree", "prune"], timeout=5.0)

    def apply_upgrade(
        self,
        engine: Any,
        *,
        trigger: str = "manual",
        expected_sha: str = "",
        client_busy: bool = False,
        actor: str = "panel",
        ip: str = "",
        run_pip: bool = True,
        restart_delay_sec: float = 0.35,
    ) -> dict[str, Any]:
        is_auto = trigger in {"auto", "startup"}
        cfg_set = self.settings()
        setting_key = "auto_upgrade_on_startup" if trigger == "startup" else "auto_upgrade_on_open"
        if is_auto and not cfg_set.get(setting_key, False):
            chk = self.check_for_updates(force=False)
            return {
                **chk,
                "upgraded": False,
                "restarting": False,
                "deferred": False,
                "code": "auto_disabled",
            }

        with self._file_lock() as acquired:
            if not acquired:
                return {
                    "ok": True,
                    "upgraded": False,
                    "restarting": False,
                    "already_running": True,
                    "code": "already_running",
                    "message": "升级任务正在执行中，请稍候",
                }
            if is_upgrade_draining():
                return {
                    "ok": True,
                    "upgraded": False,
                    "restarting": True,
                    "already_running": True,
                    "code": "already_running",
                    "message": "系统正在平滑升级重启中，请稍候",
                }

            chk = self.check_for_updates(force=not is_auto)
            if not chk.get("ok"):
                return {**chk, "upgraded": False, "restarting": False, "code": "fetch_failed"}
            if not chk.get("eligible"):
                return {
                    **chk,
                    "upgraded": False,
                    "restarting": False,
                    "deferred": False,
                    "code": "ineligible",
                }
            if chk.get("state") == "quarantined":
                return {
                    **chk,
                    "ok": False,
                    "upgraded": False,
                    "restarting": False,
                    "code": "quarantined",
                    "status_code": 409,
                }
            if not chk.get("update_available"):
                return {**chk, "upgraded": False, "restarting": False, "code": "up_to_date"}

            target_sha = str(chk.get("remote_sha_full") or "")
            old_sha = str(chk.get("local_sha_full") or "")
            old_ver = str(chk.get("local_version") or "")
            target_ver = str(chk.get("remote_version") or old_ver)
            deps_changed = bool(chk.get("deps_changed"))

            exp = str(expected_sha or "").strip()
            if not is_auto and exp and target_sha != exp and not target_sha.startswith(exp):
                return {
                    **chk,
                    "ok": False,
                    "upgraded": False,
                    "restarting": False,
                    "code": "target_moved",
                    "status_code": 409,
                    "error": "远端版本已发生变动，请核对最新提交后再点升级",
                    "message": "远端版本已发生变动，请核对最新提交后再点升级",
                }

            if is_auto and deps_changed:
                return {
                    **chk,
                    "ok": True,
                    "upgraded": False,
                    "restarting": False,
                    "deferred": True,
                    "code": "deps_changed",
                    "message": "检测到第三方 PyPI 依赖变更，已转为人工确认升级",
                }

            if is_auto and client_busy:
                return {
                    **chk,
                    "ok": True,
                    "upgraded": False,
                    "restarting": False,
                    "deferred": True,
                    "code": "trading_busy",
                    "message": "当前打开了订单核对弹窗，已暂缓自动重启",
                }

            # 1) 离体 detached worktree 子进程导入预检（零触碰运行中主工作区）
            pre_ok, pre_err = self._run_detached_stage_preflight(target_sha)
            if not pre_ok:
                self._quarantine_sha(target_sha)
                self._last_check_mono = None
                return {
                    "ok": False,
                    "upgraded": False,
                    "restarting": False,
                    "code": "preflight_failed",
                    "status_code": 422,
                    "error": f"新版本离体预检失败，已封禁该提交并保持引擎运行：{pre_err}",
                    "message": f"新版本离体预检失败，已封禁该提交并保持引擎运行：{pre_err}",
                }

            # 2) 原子进入排空闸门（同锁复核服务端交易空闲真值）
            global _UPGRADE_DRAINING
            with _GATE_LOCK:
                busy, busy_reason = self.check_trading_busy(engine)
                if not busy and (other := self._others_busy()):
                    busy, busy_reason = True, f"另一个合天在忙：{other}"
                if busy or (is_auto and client_busy):
                    reason = busy_reason or "当前打开了订单核对弹窗"
                    if is_auto:
                        return {
                            **chk,
                            "ok": True,
                            "upgraded": False,
                            "restarting": False,
                            "deferred": True,
                            "code": "trading_busy",
                            "message": f"{reason}，已暂缓自动重启",
                        }
                    advice = "等它结束再升级" if reason.startswith(("自动交易", "另一个合天")) else "请完成或关闭交易弹窗后再升级"
                    return {
                        **chk,
                        "ok": False,
                        "upgraded": False,
                        "restarting": False,
                        "code": "trading_busy",
                        "status_code": 409,
                        "error": f"{reason}，{advice}",
                        "message": f"{reason}，{advice}",
                    }
                _UPGRADE_DRAINING = True

            # 3) 写入 pending_upgrade 并执行升级前库快照（Fail-Closed）+ 快进合并
            pre_upgrade_backup = ""
            # 新安装的实盘和模拟盘各有账本，要备份的是正在用的那个。
            ledger = Path(getattr(getattr(engine, "cfg", None), "data_dir", None) or self.data_dir)
            db_path = ledger / "engine.db"
            has_live_store = getattr(getattr(engine, "store", None), "conn", None) is not None
            must_backup = self.require_db_backup or has_live_store or db_path.exists() or db_path.is_symlink()
            if must_backup:
                try:
                    if db_path.is_symlink() or not db_path.is_file():
                        raise FileNotFoundError(f"未找到合法数据库普通文件: {db_path}")
                    from ibkr_engine.backup import create_backup

                    snap = create_backup(
                        ledger,
                        config_dir=(self.repo_root / "restart" / "engine" / "config") if self.repo_root is not None else None,
                        tag=f"pre-upgrade-{old_sha[:7]}",
                        repo_root=self.repo_root,
                    )
                    pre_upgrade_backup = str(snap["snapshot_dir"])
                except Exception as exc:
                    set_upgrade_draining(False)
                    return {
                        "ok": False,
                        "upgraded": False,
                        "restarting": False,
                        "code": "backup_failed",
                        "status_code": 500,
                        "error": f"升级前数据库快照失败，已中止升级：{str(exc)[:180]}",
                        "message": f"升级前数据库快照失败，已中止升级：{str(exc)[:180]}",
                    }

            try:
                self._write_state_patch(
                    {
                        "pending_upgrade": {
                            "old_sha": old_sha,
                            "old_version": old_ver,
                            "target_sha": target_sha,
                            "target_version": target_ver,
                            "attempts": 1,
                            "trigger": trigger,
                            "started_at": _utc_now_iso(),
                            "pre_upgrade_backup": pre_upgrade_backup,
                        }
                    }
                )
                merge_p = self._run_git(["merge", "--ff-only", target_sha], timeout=12.0)
                if merge_p.returncode != 0:
                    self._rollback_to_sha(old_sha, target_sha, "快进合并失败")
                    set_upgrade_draining(False)
                    err = (merge_p.stderr or merge_p.stdout or "git merge --ff-only 失败").strip()
                    return {
                        "ok": False,
                        "upgraded": False,
                        "restarting": False,
                        "code": "merge_failed",
                        "status_code": 500,
                        "error": f"快进合并失败，已回滚原版本：{err[:200]}",
                    }

                if deps_changed and run_pip and self.repo_root is not None:
                    eng_dir = self.repo_root / "restart" / "engine"
                    if err := self._install_deps(eng_dir):
                        self._rollback_to_sha(old_sha, target_sha, "依赖安装失败")
                        self._install_deps(eng_dir)  # 装到一半的也换回旧版本
                        set_upgrade_draining(False)
                        return {
                            "ok": False,
                            "upgraded": False,
                            "restarting": False,
                            "code": "pip_failed",
                            "status_code": 500,
                            "error": f"依赖安装失败，已自动回滚：{err[:200]}",
                        }
                    live_ok, live_err = self._preflight_import_in_dir(self.repo_root)
                    if not live_ok:
                        self._rollback_to_sha(old_sha, target_sha, "依赖安装后导入校验失败")
                        self._install_deps(eng_dir)
                        set_upgrade_draining(False)
                        return {
                            "ok": False,
                            "upgraded": False,
                            "restarting": False,
                            "code": "post_pip_preflight_failed",
                            "status_code": 500,
                            "error": f"依赖同步后预检失败，已回滚：{live_err}",
                        }

                get_build_info(force_refresh=True, repo_root=self.repo_root)
                self._last_check_mono = None
                store = getattr(engine, "store", None)
                if store is not None and callable(getattr(store, "audit", None)):
                    try:
                        store.audit(
                            actor,
                            "system_upgrade",
                            detail=json.dumps(
                                {
                                    "trigger": trigger,
                                    "from_version": old_ver,
                                    "from_sha": old_sha[:7],
                                    "to_version": target_ver,
                                    "to_sha": target_sha[:7],
                                    "deps_changed": deps_changed,
                                    "pre_upgrade_backup": pre_upgrade_backup,
                                },
                                ensure_ascii=False,
                                sort_keys=True,
                            ),
                            ip=ip,
                        )
                    except Exception:
                        logger.warning("记录 system_upgrade 面板审计失败", exc_info=True)

                self._schedule_restart(delay_sec=restart_delay_sec)
            except Exception as exc:
                self._rollback_to_sha(old_sha, target_sha, f"升级切换异常：{exc}")
                set_upgrade_draining(False)
                return {
                    "ok": False,
                    "upgraded": False,
                    "restarting": False,
                    "code": "upgrade_exception",
                    "status_code": 500,
                    "error": f"升级切换发生异常，已回滚并恢复服务：{str(exc)[:180]}",
                }
            return {
                "ok": True,
                "upgraded": True,
                "restarting": True,
                "old_boot_id": BOOT_ID,
                "from_version": old_ver,
                "from_sha": old_sha[:7],
                "target_version": target_ver,
                "target_sha": target_sha[:7],
                "target_sha_full": target_sha,
                "target_display": f"v{target_ver} · {target_sha[:7]}",
                "message": f"正在平滑重启切换至 v{target_ver} · {target_sha[:7]}",
            }

    def _rollback_to_sha(self, old_sha: str, bad_sha: str, reason: str) -> None:
        st = self._read_state()
        pending = st.get("pending_upgrade") if isinstance(st.get("pending_upgrade"), dict) else {}
        pre_upgrade_backup = str(pending.get("pre_upgrade_backup") or "")
        if old_sha:
            self._run_git(["reset", "--keep", old_sha], timeout=10.0)
        self._quarantine_sha(bad_sha)
        self._write_state_patch(
            {
                "pending_upgrade": None,
                "last_receipt": {
                    "from_sha": bad_sha[:7],
                    "to_sha": old_sha[:7],
                    "upgraded_at": _utc_now_iso(),
                    "rolled_back": True,
                    "reason": reason,
                    "pre_upgrade_backup": pre_upgrade_backup,
                },
            }
        )

    def _schedule_restart(self, *, delay_sec: float = 0.35) -> None:
        cb = self._restart_cb
        if cb is None:
            return
        if delay_sec <= 0:
            cb()
            return
        t = threading.Timer(delay_sec, cb)
        t.daemon = True
        t.start()

    def reconcile_startup_upgrade_before_serve(self) -> bool:
        """冷启动崩溃循环守卫：连续 2 次未达健康态则自动 git reset --keep 回滚并封禁坏 SHA。

        返回 True 表示已执行回滚，调用方应立即 os.execv 重启回旧版本。
        """
        st = self._read_state()
        pending = st.get("pending_upgrade")
        if not isinstance(pending, dict):
            return False
        attempts = int(pending.get("attempts") or 0)
        old_sha = str(pending.get("old_sha") or "").strip()
        target_sha = str(pending.get("target_sha") or "").strip()
        if attempts >= 2 and old_sha:
            logger.error("检测到新版本 %s 连续启动异常，自动回滚至 %s", target_sha[:7], old_sha[:7])
            deps_changed = self._compute_deps_changed(old_sha, target_sha)
            self._rollback_to_sha(
                old_sha,
                target_sha,
                "新版本冷启动连续未达健康标准，已自动回滚并封禁该提交",
            )
            if deps_changed and self.repo_root is not None:
                if err := self._install_deps(self.repo_root / "restart" / "engine"):
                    logger.error("退回旧版后依赖没装回去：%s", err)
            return True
        pending["attempts"] = attempts + 1
        self._write_state_patch({"pending_upgrade": pending})
        return False

    def confirm_startup_upgrade_healthy(self) -> dict[str, Any] | None:
        """首轮 tick 健康完成后确认升级成功，清除 pending_upgrade 并落盘升级回执。"""
        st = self._read_state()
        pending = st.get("pending_upgrade")
        if not isinstance(pending, dict):
            return None
        receipt = {
            "from_version": str(pending.get("old_version") or ""),
            "from_sha": str(pending.get("old_sha") or "")[:7],
            "to_version": str(pending.get("target_version") or ""),
            "to_sha": str(pending.get("target_sha") or "")[:7],
            "upgraded_at": _utc_now_iso(),
            "trigger": str(pending.get("trigger") or "auto"),
            "rolled_back": False,
            "reason": "",
        }
        self._write_state_patch({"pending_upgrade": None, "last_receipt": receipt})
        return receipt

    def status(self) -> dict[str, Any]:
        build = get_build_info(repo_root=self.repo_root)
        st = self._read_state()
        last_chk = st.get("last_check") if isinstance(st.get("last_check"), dict) else {}
        elig_ok, elig_reason, elig_info = self.check_git_eligibility()
        return {
            "ok": True,
            "boot_id": BOOT_ID,
            "draining": is_upgrade_draining(),
            "local_version": build["version"],
            "local_sha": build["git_sha"],
            "local_display": build["display"],
            "eligible": elig_ok,
            "eligibility_reason": elig_reason,
            "branch": elig_info["branch"],
            "settings": self.settings(),
            "quarantined_shas": list(st.get("quarantined_shas") or []),
            "pending_upgrade": st.get("pending_upgrade"),
            "last_receipt": st.get("last_receipt"),
            "state": last_chk.get("state", "up_to_date" if elig_ok else "ineligible"),
            "update_available": bool(last_chk.get("update_available", False))
            and str(last_chk.get("remote_sha") or "") != build["git_sha"],
            "remote_version": last_chk.get("remote_version", build["version"]),
            "remote_sha": last_chk.get("remote_sha", build["git_sha"]),
            "remote_sha_full": last_chk.get("remote_sha_full", ""),
            "commits_behind": int(last_chk.get("commits_behind") or 0),
            "commits": list(last_chk.get("commits") or []),
            "deps_changed": bool(last_chk.get("deps_changed", False)),
            "checked_at": last_chk.get("checked_at", ""),
            "message": last_chk.get("message", elig_reason or "已是最新版本"),
        }
