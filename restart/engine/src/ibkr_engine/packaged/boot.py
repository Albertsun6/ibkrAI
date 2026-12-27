"""安装版的启动入口：run.sh 总是用「当前版本」的 Python 调它。

平时：直接在本进程里跑引擎。
有 pending.json（升级或恢复）时：由**当前这个已知能用的版本**先停机备份，再把新版本当子进程试运行，
等它网页能开、第一轮任务跑完并稳住，才把 current 改成新版本；否则停掉它，数据恢复成备份，继续用当前版本。

所以新版本坏到连启动都做不到，也不影响退回：负责退回的不是它。
断电也安全：没改 current 之前，下次开机跑的还是旧版本，看到「试运行到一半」就先把数据退回去。
"""

from __future__ import annotations

from datetime import datetime
import json
import logging
import os
import signal
import shutil
import subprocess
import sys
import time
from typing import Any
import urllib.request

from ibkr_engine.atomic_json import atomic_write_json
from ibkr_engine.packaged import BASE_ENV, RESTART_CODE, TRIAL_ENV, Layout, PackagedError, package_info, valid_id, version_key

HEALTHY_WITHIN = 120.0
STEADY_FOR = 5.0
_POLL = 0.5
KEEP_VERSIONS = 2
log = logging.getLogger("ibkr_engine.boot")


def request_upgrade(layout: Layout, release: str) -> None:
    layout.set_pending({"kind": "upgrade", "from": layout.current(), "to": release, "state": "ready"})


def request_restore(layout: Layout, backup: str) -> None:
    layout.set_pending({"kind": "restore", "from": layout.current(), "to": layout.current(), "backup": backup, "state": "ready"})


def _receipt(layout: Layout, pending: dict[str, Any], ok: bool, reason: str = "") -> None:
    if not ok:
        log.error("%s没有成功：%s", "升级" if pending.get("kind") == "upgrade" else "恢复", reason)
    atomic_write_json(layout.receipt_path, {
        "kind": pending.get("kind"), "ok": ok, "from": pending.get("from"), "to": pending.get("to"),
        "backup": pending.get("backup", ""), "reason": reason, "at": datetime.now().astimezone().isoformat(timespec="seconds"),
    })


def _roll_back(layout: Layout, pending: dict[str, Any], reason: str) -> None:
    from ibkr_engine.packaged import archive

    snapshot = str(pending.get("snapshot") or "")
    if snapshot:
        archive.restore(archive.find(layout.backups, snapshot), layout.data)
    layout.set_pending(None)
    _receipt(layout, pending, False, reason)


def _healthy(layout: Layout, release: str, port: int) -> bool:
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{port}/healthz", timeout=3) as res:
            seen = json.load(res)
        ticked = layout.trial_ok.read_text("utf-8").strip()
    except (OSError, ValueError):
        return False
    return ticked == release and release == f"{seen.get('version')}-{seen.get('git_sha')}"


class _Trial:
    """试运行中的子进程。它自己要求重启（比如换到另一种账户的账本）时原样再启动，不算失败。"""

    def __init__(self, layout: Layout, release: str) -> None:
        self.layout, self.release, self.restarts = layout, release, 0
        self._start()

    def _start(self) -> None:
        self.layout.trial_ok.unlink(missing_ok=True)
        self.proc = subprocess.Popen(
            [str(self.layout.python(self.release)), "-I", "-m", "ibkr_engine.packaged.boot"],
            env={**os.environ, TRIAL_ENV: "1"}, cwd=self.layout.program,
        )

    def running(self) -> bool:
        code = self.proc.poll()
        if code == RESTART_CODE and self.restarts < 3:
            self.restarts += 1
            self._start()
            return True
        return code is None


def _wait_steady(layout: Layout, child: _Trial, release: str) -> str:
    """稳住了返回空字符串，否则返回原因。"""
    port, deadline, since, seen = layout.port(), time.monotonic() + HEALTHY_WITHIN, None, 0
    while child.running():
        now = time.monotonic()
        if seen != child.restarts:
            seen, since = child.restarts, None
        if not _healthy(layout, release, port):
            since = None
        elif since is None:
            since = now
        elif now - since >= STEADY_FOR:
            return ""
        if now > deadline:
            return "启动后一直没有准备好"
        time.sleep(_POLL)
    return "启动后自己退出了"


def _stop(child: subprocess.Popen) -> None:
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(15)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


def _prune_versions(layout: Layout, keep: set[str]) -> None:
    others = sorted((p for p in layout.versions.iterdir() if p.name not in keep), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in others[max(0, KEEP_VERSIONS - len(keep)):]:
        shutil.rmtree(path, ignore_errors=True)


def _try_out(layout: Layout, pending: dict[str, Any]) -> int | None:
    """试运行。成功就一直守着子进程到它退出，返回它的退出码；失败退回后返回 None，由调用者照常启动当前版本。"""
    from ibkr_engine.packaged import archive

    release, restoring = str(pending.get("to")), pending.get("kind") == "restore"
    if not valid_id(release) or not layout.python(release).exists():
        _roll_back(layout, pending, "找不到要换上的版本")
        return None
    try:
        pending["snapshot"] = archive.create(layout.data, layout.backups, "before-restore" if restoring else "before-upgrade").name
    except Exception as exc:
        log.exception("动手前的备份失败")
        _roll_back(layout, pending, f"动手前的备份没有做成，所以什么都没改（{exc}）")
        return None
    pending["state"] = "trying"
    layout.set_pending(pending)
    if restoring:
        try:
            archive.restore(archive.find(layout.backups, str(pending.get("backup"))), layout.data)
        except (PackagedError, OSError) as exc:
            _roll_back(layout, pending, str(exc))
            return None
    child = _Trial(layout, release)

    def _leave(signum: int, _frame: Any) -> None:
        _stop(child.proc)
        raise SystemExit(128 + signum)

    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, _leave)
    reason = _wait_steady(layout, child, release)
    if reason:
        _stop(child.proc)
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, signal.SIG_DFL)
        _roll_back(layout, pending, reason)
        return None
    layout.set_current(release)
    _receipt(layout, pending, True)
    layout.set_pending(None)
    layout.trial_ok.unlink(missing_ok=True)
    _prune_versions(layout, {release, str(pending.get("from"))})
    return child.proc.wait()


def settle_interrupted(layout: Layout) -> None:
    """上次试运行到一半断了：没换成的，数据退回去；已经换成的，补上收尾。"""
    pending = layout.pending()
    if pending is None or pending.get("state") != "trying":
        return
    from ibkr_engine.packaged import archive

    archive.recover_interrupted_swap(layout.data)
    if pending.get("kind") == "upgrade" and pending.get("to") == layout.current():
        _receipt(layout, pending, True)
        layout.set_pending(None)
    else:
        _roll_back(layout, pending, "中途被打断（关机或断电）")


def _run_engine() -> None:
    from ibkr_engine.__main__ import main as engine_main

    engine_main([])


def self_check(release: str) -> None:
    """新版本解开后先在自己的 Python 里导入一遍，缺文件、装错芯片都会在这里露出来。"""
    import ibapi  # noqa: F401
    import ibkr_engine.__main__  # noqa: F401
    from ibkr_engine import __version__

    info = package_info()
    if info["id"] != release or info["version"] != __version__ or version_key(release) != version_key(__version__):
        raise PackagedError("安装包里的版本号对不上。")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if len(sys.argv) == 3 and sys.argv[1] == "--check":
        self_check(sys.argv[2])
        return 0
    layout = Layout.from_env()
    os.environ.update(layout.environment())
    if os.environ.get(TRIAL_ENV):
        _run_engine()
        return 0
    with layout.run_lock():
        settle_interrupted(layout)
        pending = layout.pending()
        if pending is not None and (code := _try_out(layout, pending)) is not None:
            return code
        _run_engine()
    return 0


def _relaunch() -> None:
    """原地重来一遍：current 可能已经换了版本，也可能有升级或恢复等着做。"""
    base = os.environ[BASE_ENV]
    os.execv("/bin/sh", ["/bin/sh", os.path.join(base, "program", "run.sh")])


if __name__ == "__main__":
    try:
        try:
            code = main()
        except SystemExit as exc:
            code = exc.code
        if code == RESTART_CODE and not os.environ.get(TRIAL_ENV):
            _relaunch()
        raise SystemExit(code)
    except PackagedError as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(1) from None
