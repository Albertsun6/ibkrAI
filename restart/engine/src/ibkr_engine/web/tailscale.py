"""探测 Tailscale Funnel 是否开着。探测不到就当没开，只在文档里警告。"""

from __future__ import annotations

import logging
import shutil
import subprocess
from collections.abc import Callable

from ibkr_engine.constants import FUNNEL_WITH_TAILSCALE_AUTH_WARNING

log = logging.getLogger("ibkr_engine")

Runner = Callable[[list[str]], subprocess.CompletedProcess[str]]


def _default_runner(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, check=False, capture_output=True, text=True, timeout=3)


def funnel_appears_enabled(runner: Runner | None = None) -> bool:
    exe = shutil.which("tailscale")
    if exe is None and runner is None:
        return False
    run = runner or _default_runner
    try:
        proc = run([exe or "tailscale", "funnel", "status"])
    except (OSError, subprocess.TimeoutExpired):
        return False
    text = f"{proc.stdout or ''}\n{proc.stderr or ''}"
    low = text.lower()
    if not text.strip():
        return False
    off_marks = (
        "not enabled",
        "not running",
        "no funnel",
        "funnel is off",
        "funnel off",
        "未启用",
        "没有运行",
    )
    if any(m in low for m in off_marks):
        return False
    on_marks = ("funnel on", "funnel is running", "funnel enabled")
    if any(m in low for m in on_marks):
        return True
    # 状态里出现公网 https + proxy 到本机，多半是 Funnel 开着。
    if "https://" in low and ("funnel" in low or ":8787" in low):
        return True
    return False


def warn_if_funnel_on(*, panel_auth: str, runner: Runner | None = None) -> str:
    if panel_auth != "tailscale":
        return ""
    if not funnel_appears_enabled(runner):
        return ""
    log.warning(FUNNEL_WITH_TAILSCALE_AUTH_WARNING)
    return FUNNEL_WITH_TAILSCALE_AUTH_WARNING
