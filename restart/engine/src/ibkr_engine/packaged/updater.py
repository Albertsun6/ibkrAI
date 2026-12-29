"""安装版的升级器：接口和 AutoUpdater 一样，所以页面、向导、账本切换都不用改。

和从 git 运行的老安装不同：
- 新版本来自更新地址上的安装包，不碰 git；
- 只有使用者点了才升级，不会自己升；
- 真正的切换、备份和退回在 boot.py。这里只负责下载好、写下 pending.json，然后让引擎重启。
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import threading
import time
from typing import Any

from ibkr_engine import auto_updater
from ibkr_engine.auto_updater import _GATE_LOCK, BOOT_ID, AutoUpdater, _utc_now_iso, is_upgrade_draining, set_upgrade_draining
from ibkr_engine.packaged import TRIAL_ENV, Layout, PackagedError, active, archive, boot, package_info, release, version_key

logger = logging.getLogger("ibkr_engine.packaged")
BACKUP_EVERY = 24 * 3600
NO_SOURCE = "这个安装没有设置更新地址。拿到新的安装包后，双击里面的「安装合天」就能升级，数据和设置都会保留。"


def make_updater(data_dir: Path) -> AutoUpdater:
    return PackagedUpdater(data_dir=data_dir) if active() else AutoUpdater(data_dir=data_dir)


class PackagedUpdater(AutoUpdater):
    def __init__(self, *, data_dir: Path) -> None:
        super().__init__(data_dir=data_dir)
        self.layout = Layout.from_env()
        self.info = package_info()
        self._last: dict[str, Any] = {}
        self._work = threading.Lock()
        if os.environ.get(TRIAL_ENV):
            # 试运行时可能会退回，这几秒不接受下单等写操作，免得退回后账本里少了这一笔。
            set_upgrade_draining(True)
            threading.Thread(target=self._wait_until_kept, name="trial-gate", daemon=True).start()

    def _wait_until_kept(self) -> None:
        while self.layout.pending() is not None:
            time.sleep(0.3)
        set_upgrade_draining(False)

    def _shared_dir(self) -> None:
        return None  # 安装包只有一个合天在用，也不能调 git：没装开发工具的 Mac 会弹安装框

    # ---- 启动时的钩子（__main__ 调用） ----

    def reconcile_startup_upgrade_before_serve(self) -> bool:
        return False  # 退回由 boot.py 负责

    def confirm_startup_upgrade_healthy(self) -> dict[str, Any] | None:
        """引擎第一轮任务跑完。告诉 boot.py，并开始每天的自动备份。"""
        if os.environ.get(TRIAL_ENV):
            self.layout.trial_ok.write_text(self.info["id"], encoding="utf-8")
        threading.Thread(target=self._daily_backup, name="daily-backup", daemon=True).start()
        return None

    def _daily_backup(self) -> None:
        while True:
            try:
                if not is_upgrade_draining() and self._backup_due():
                    archive.create(self.layout.data, self.layout.backups, "auto")
            except Exception:
                logger.exception("自动备份失败，一小时后再试")
                time.sleep(3600)
            time.sleep(60)

    def _backup_due(self) -> bool:
        newest = next((i for i in archive.listing(self.layout.backups) if i["kind"] == "auto"), None)
        return newest is None or time.time() - (self.layout.backups / newest["name"]).stat().st_mtime >= BACKUP_EVERY

    # ---- 页面接口 ----

    def settings(self) -> dict[str, Any]:
        return {"auto_upgrade_on_open": False, "auto_upgrade_on_startup": False, "env_disabled": True}

    def update_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self.settings()

    def _last_receipt(self) -> dict[str, Any] | None:
        try:
            raw = json.loads(self.layout.receipt_path.read_text("utf-8"))
        except (OSError, ValueError):
            return None

        def _short(value: Any) -> tuple[str, str]:
            ver, _, sha = str(value or "").partition("-")
            return ver, sha

        ok = bool(raw.get("ok"))
        to = _short(raw.get("to") if ok else raw.get("from"))
        return {
            "kind": raw.get("kind"), "upgraded_at": raw.get("at"), "rolled_back": not ok, "reason": raw.get("reason"),
            "to_version": to[0], "to_sha": to[1], "tried_version": _short(raw.get("to"))[0],
        }

    def status(self) -> dict[str, Any]:
        base = {
            "ok": True, "package": True, "boot_id": BOOT_ID, "draining": is_upgrade_draining(),
            "local_version": self.info["version"], "local_sha": self.info["git_sha"],
            "local_display": f"v{self.info['version']} · {self.info['git_sha']}",
            "eligible": True, "eligibility_reason": "", "branch": "", "settings": self.settings(), "quarantined_shas": [],
            "pending_upgrade": self.layout.pending(), "state": "up_to_date", "update_available": False,
            "remote_version": self.info["version"], "remote_sha": self.info["git_sha"], "remote_sha_full": "",
            "commits_behind": 0, "commits": [], "notes": [], "deps_changed": False, "checked_at": "", "message": "已是最新版本",
        }
        return {**base, **self._last, "last_receipt": self._last_receipt()}

    def check_for_updates(self, *, force: bool = False) -> dict[str, Any]:
        now = self._mono_fn()
        if not force and self._last_check_mono is not None and now - self._last_check_mono < self._fetch_cache_sec:
            return {**self.status(), "cached": True}
        found: dict[str, Any] = {"checked_at": _utc_now_iso()}
        source = release.source_of(self.layout)
        try:
            if not source:
                found.update(state="no_source", message=NO_SOURCE)
            else:
                new = release.fetch_manifest(source)
                if version_key(new["id"]) > version_key(self.info["id"]):
                    found.update(
                        state="update_available", update_available=True, remote_version=new["version"], remote_sha=new["git_sha"],
                        remote_sha_full=new["id"], notes=new["notes"], message=f"发现新版本 v{new['version']}",
                    )
                    self._found = new
        except PackagedError as exc:
            self._last = {}
            return {**self.status(), **found, "ok": False, "state": "fetch_failed", "message": str(exc)}
        self._last, self._last_check_mono = found, now
        return self.status()

    def apply_upgrade(self, engine: Any, *, trigger: str = "manual", expected_sha: str = "", client_busy: bool = False, **who: Any) -> dict[str, Any]:
        """who 里的 actor / ip 只用于审计。只有手动点击才真的升级。"""
        still = {"upgraded": False, "restarting": False, "deferred": False}
        if trigger != "manual":
            return {**self.check_for_updates(), **still, "code": "auto_disabled"}
        if not self._work.acquire(blocking=False):
            return {"ok": True, **still, "already_running": True, "code": "already_running", "message": "正在升级，请稍候"}
        try:
            chk = self.check_for_updates(force=True)
            if not chk["ok"] or not chk["update_available"]:
                return {**chk, **still, "code": chk["state"]}
            new = self._found
            if expected_sha and expected_sha != new["id"]:
                return self._refuse("刚刚又发布了更新的版本，请看一眼说明再点升级。", "target_moved", 409)
            folder = self.layout.program / "downloads"
            package = release.download(release.source_of(self.layout), new["file"], folder)
            release.unpack(self.layout, package, new["id"])
            package.unlink(missing_ok=True)

            def _write() -> None:
                engine.store.audit(who.get("actor") or "panel", "system_upgrade", f"{self.info['id']} -> {new['id']}", ip=who.get("ip") or "")
                boot.request_upgrade(self.layout, new["id"])

            self.switch(engine, _write)
        except PackagedError as exc:
            return self._refuse(str(exc), "upgrade_failed", 409)
        except OSError:
            logger.exception("升级失败")
            return self._refuse("写入文件失败，没有升级。请检查磁盘空间。", "upgrade_failed", 500)
        finally:
            self._work.release()
        return {
            "ok": True, "upgraded": True, "restarting": True, "old_boot_id": BOOT_ID, "from_version": self.info["version"],
            "target_version": new["version"], "target_sha": new["git_sha"], "target_sha_full": new["id"],
            "target_display": f"v{new['version']}", "message": f"正在切换到 v{new['version']}",
        }

    @staticmethod
    def _refuse(message: str, code: str, status: int) -> dict[str, Any]:
        return {"ok": False, "upgraded": False, "restarting": False, "code": code, "status_code": status, "error": message, "message": message}

    def switch(self, engine: Any, write_request: Any) -> None:
        """确认没有单在途，关上写操作的门，写下要做的事，然后重启。升级和恢复共用。"""
        if self._restart_cb is None:
            raise PackagedError("现在的启动方式不支持自动重启。")
        with _GATE_LOCK:
            busy, reason = self.check_trading_busy(engine)
            if busy:
                raise PackagedError(f"{reason}，等它结束再试。")
            auto_updater._UPGRADE_DRAINING = True
        try:
            write_request()
        except BaseException:
            set_upgrade_draining(False)
            raise
        self._schedule_restart(delay_sec=0.6)
