"""开机自启动。别处只用 start / stop / forget 三个动作，以后加 Windows、Linux 时在这里各加一个类。"""

from __future__ import annotations

import os
from pathlib import Path
import plistlib
import subprocess
import sys
import time

from ibkr_engine.packaged import Layout, PackagedError

LABEL = "com.hetian.engine"


class LaunchdService:
    """macOS 当前用户的 LaunchAgent：登录后自动运行，退出后自动拉起。不需要管理员密码。"""

    def __init__(self, layout: Layout) -> None:
        self.layout = layout
        self.plist = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
        self.domain = f"gui/{os.getuid()}"

    def definition(self) -> dict[str, object]:
        out = str(self.layout.logs / "service.log")
        return {
            "Label": LABEL,
            "ProgramArguments": ["/bin/sh", str(self.layout.program / "run.sh")],
            "WorkingDirectory": str(self.layout.program),
            "EnvironmentVariables": {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "en_US.UTF-8"},
            "StandardOutPath": out,
            "StandardErrorPath": out,
            "RunAtLoad": True,
            "KeepAlive": True,
            "ThrottleInterval": 10,
        }

    def _launchctl(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["launchctl", *args], capture_output=True, text=True, timeout=60, check=False)

    def _loaded(self) -> bool:
        return self._launchctl("print", f"{self.domain}/{LABEL}").returncode == 0

    def stop(self) -> None:
        if not self._loaded():
            return
        self._launchctl("bootout", f"{self.domain}/{LABEL}")
        for _ in range(60):
            if not self._loaded():
                return
            time.sleep(0.5)
        raise PackagedError("旧的合天停不下来。请重启电脑后再试。")

    def start(self) -> None:
        self.layout.logs.mkdir(parents=True, exist_ok=True)
        self.plist.parent.mkdir(parents=True, exist_ok=True)
        self.plist.write_bytes(plistlib.dumps(self.definition()))
        for _ in range(3):
            if self._launchctl("bootstrap", self.domain, str(self.plist)).returncode == 0:
                return
            time.sleep(1)
        raise PackagedError(
            "没能设置开机自动运行。请打开「系统设置 → 通用 → 登录项与扩展」，允许合天（可能显示为 sh）在后台运行，再装一次。"
        )


def service_for(layout: Layout) -> LaunchdService:
    if sys.platform == "darwin":
        return LaunchdService(layout)
    raise PackagedError("目前只有 Mac 版。")
