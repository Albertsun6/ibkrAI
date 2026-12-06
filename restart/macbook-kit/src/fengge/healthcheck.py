"""定期自检（launchd 每 15 分钟跑一次 scripts/run_selfcheck.py）。

检查：
1. IB Gateway 端口 127.0.0.1:4002 能否连上（只做 TCP 连接，不占用 API clientId，不登录）
2. 定时任务是否按时跑：最近 24 小时的排班有没有漏发 / 失败 / 卡在 running
3. 本机网页进程（负责复核倒计时后发单）是否活着：GET http://127.0.0.1:48721/healthz
4. 磁盘剩余空间（默认少于 5 GB 报警）
5. Claude Code 可执行文件是否在 /Users/operator/.local/bin/claude
6. 真实持仓快照是否超过 36 小时没更新（只看文件时间，不读内容）
7. Telegram 机器人进程（配置了 token 时）最近 10 分钟内是否轮询过

异常时走推送（Telegram，不可用就网页 + macOS 通知）。同一组问题只在状态变化时推送一次，恢复正常时再推一次。
外部心跳（例如在别的机器上检查「超过 N 分钟没收到信号就报警」的服务）默认关闭；
开启后每次自检都正常时 GET 一次 heartbeat_url。这类服务是否收费要看具体服务，未选定。
注意：电脑睡着或关机时本机自检也不会跑，只有外部心跳能发现这种情况。
"""

from __future__ import annotations

import json
import os
import shutil
import socket
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from fengge.catchup import SCHEDULED_JOBS, VALIDITY_MINUTES, recent_fires
from fengge.config import AppConfig
from fengge.db import kv_get, kv_set, session
from fengge.notify import Notifier
from fengge.paper_only import PAPER_HOST, PAPER_PORT
from fengge.telegram import CredentialError, load_credentials
from fengge.timeutil import to_hkt

STATE_KEY = "selfcheck_last_problems"


@dataclass
class CheckResult:
    problems: list[str] = field(default_factory=list)
    ok_items: list[str] = field(default_factory=list)

    @property
    def healthy(self) -> bool:
        return not self.problems


def port_open(host: str, port: int, timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def http_ok(url: str, timeout: float = 3.0) -> bool:
    try:
        import httpx

        return httpx.get(url, timeout=timeout).status_code == 200
    except Exception:
        return False


def schedule_problems(cfg: AppConfig, now: datetime) -> list[str]:
    out: list[str] = []
    since = now - timedelta(hours=24)
    with session(cfg.sqlite_path) as conn:
        rows = conn.execute(
            "SELECT job, fire_at, status, created_at FROM schedule_runs WHERE fire_at >= ? ORDER BY fire_at",
            (since.isoformat(),),
        ).fetchall()
    seen = {(r["job"], r["fire_at"]): r for r in rows}
    for r in rows:
        hk = to_hkt(datetime.fromisoformat(r["fire_at"])).strftime("%m-%d %H:%M")
        if r["status"] == "missed":
            out.append(f"漏发：{r['job']}（原定 {hk} 香港时间）")
        elif r["status"] == "failed":
            out.append(f"运行失败：{r['job']}（原定 {hk}）")
        elif r["status"] == "running":
            started = datetime.fromisoformat(r["created_at"])
            if (now - started).total_seconds() > 30 * 60:
                out.append(f"卡住超过 30 分钟：{r['job']}（原定 {hk}）")
    # 到点 + 20 分钟还没有任何记录的（launchd 没触发、进程没跑）
    for job in SCHEDULED_JOBS:
        for fire in recent_fires(job, now, cfg, days=1):
            age_min = (now - fire).total_seconds() / 60
            if 20 < age_min < VALIDITY_MINUTES[job] and (job, fire.isoformat()) not in seen:
                out.append(f"到点 20 分钟还没跑：{job}（原定 {to_hkt(fire).strftime('%H:%M')} 香港时间）")
    return out


def _telegram_configured(cfg: AppConfig) -> bool:
    try:
        return load_credentials(cfg.telegram_secrets_file) is not None
    except CredentialError:
        return False


def run_checks(
    cfg: AppConfig,
    *,
    now: datetime | None = None,
    port_check: Callable[[str, int], bool] = port_open,
    http_check: Callable[[str], bool] = http_ok,
    disk_free_bytes: Callable[[Path], int] | None = None,
    claude_exists: Callable[[str], bool] | None = None,
    telegram_configured: Callable[[], bool] | None = None,
) -> CheckResult:
    now = now or datetime.now(timezone.utc)
    res = CheckResult()
    if port_check(PAPER_HOST, PAPER_PORT):
        res.ok_items.append("IB Gateway 模拟端口 4002 可连")
    else:
        res.problems.append("IB Gateway 连不上（127.0.0.1:4002）：没开、没登录 Paper Trading，或被每日重启 / 周日重新验证踢下线")
    res.problems += schedule_problems(cfg, now)
    if http_check(f"http://127.0.0.1:{cfg.port}/healthz"):
        res.ok_items.append("本机网页进程在运行")
    else:
        res.problems.append("本机网页进程没响应：复核倒计时结束后无法下单，设置页也打不开")
    free = (disk_free_bytes or (lambda p: shutil.disk_usage(p).free))(Path(cfg.data_dir))
    free_gb = free / 1024**3
    if free_gb < cfg.selfcheck_min_free_gb:
        res.problems.append(f"磁盘剩余 {free_gb:.1f} GB，低于 {cfg.selfcheck_min_free_gb:g} GB")
    else:
        res.ok_items.append(f"磁盘剩余 {free_gb:.0f} GB")
    exists = claude_exists or (lambda p: os.path.isfile(p) and os.access(p, os.X_OK))
    if not cfg.mock_claude and not exists(cfg.claude_bin):
        res.problems.append(f"找不到 Claude Code：{cfg.claude_bin}")
    tg_ok = telegram_configured or (lambda: _telegram_configured(cfg))
    if tg_ok():
        last = kv_get(cfg.sqlite_path, "telegram_last_poll")
        try:
            age = (now - datetime.fromisoformat(last)).total_seconds() / 60 if last else None
        except ValueError:
            age = None
        if age is None or age > 10:
            res.problems.append("Telegram 机器人进程超过 10 分钟没有轮询：确认 / 拒绝 / 一键停止指令可能收不到")
        else:
            res.ok_items.append("Telegram 机器人在运行")
    else:
        res.ok_items.append("注意：Telegram 还没配置（token / chat_id），推送改走网页 + macOS 通知")
    snap = Path(cfg.data_dir) / "holdings" / "snapshot.json"
    if snap.exists():
        age_h = (now.timestamp() - snap.stat().st_mtime) / 3600
        if age_h > 36:
            res.problems.append(f"真实持仓快照 {age_h:.0f} 小时没更新")
    return res


def report(cfg: AppConfig, res: CheckResult, notifier: Notifier, *, heartbeat_get: Callable[[str], bool] | None = None) -> str:
    """只在问题集合变化时推送。返回 'alert' / 'recovered' / 'unchanged'。"""
    key = json.dumps(sorted(res.problems), ensure_ascii=False)
    prev = kv_get(cfg.sqlite_path, STATE_KEY, "[]")
    kv_set(cfg.sqlite_path, STATE_KEY, key)
    if cfg.heartbeat_enabled and cfg.heartbeat_url and res.healthy:
        (heartbeat_get or http_ok)(cfg.heartbeat_url)
    if key == prev:
        return "unchanged"
    if res.problems:
        notifier.send("⚠ 自检发现问题", "\n".join(f"- {p}" for p in res.problems), level="error")
        return "alert"
    notifier.send("✅ 自检恢复正常", "\n".join(f"- {p}" for p in res.ok_items), level="info")
    return "recovered"
