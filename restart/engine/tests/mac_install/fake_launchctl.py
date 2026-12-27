"""假的 launchctl，只给安装实测用：不碰真正的 launchd，不注册真实的开机启动。

照着 launchd 的规矩来：任务不继承安装窗口的环境变量，只有 plist 里写的；退出后自动拉起，
跑不满 ThrottleInterval 就等够再拉；bootout 先 SIGTERM，超时再 SIGKILL。
额外塞进去的只有保证安全的几项（假券商、不读钥匙串、不连新闻源）和绊线目录。
"""

from __future__ import annotations

import os
from pathlib import Path
import plistlib
import signal
import subprocess
import sys
import time

SAFE = {
    "IBKR_ENGINE_BROKER": "fake", "IBKR_ENGINE_DISABLE_KEYCHAIN": "1",
    "IBKR_ENGINE_NEWS_FIXTURE": "1", "IBKR_ENGINE_NEWS_MONITOR_DISABLE": "1",
}


def state(label: str) -> Path:
    return Path(os.environ["HOME"]) / f".fake-launchd-{label}.pid"


def alive(label: str) -> int:
    try:
        pid = int(state(label).read_text())
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError):
        return 0


def daemon(plist: Path) -> None:
    job = plistlib.loads(plist.read_bytes())
    env = {"HOME": os.environ["HOME"], "USER": os.environ.get("USER", ""), "TMPDIR": os.environ.get("TMPDIR", "/tmp"), **job["EnvironmentVariables"], **SAFE}
    env["PATH"] = f"{os.environ['TRIPWIRE_DIR']}:{env['PATH']}"
    env["TRIPWIRE_LOG"] = os.environ["TRIPWIRE_LOG"]
    child: subprocess.Popen | None = None

    def stop(_sig: int, _frame: object) -> None:
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(20)
            except subprocess.TimeoutExpired:
                pass
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        state(job["Label"]).unlink(missing_ok=True)
        os._exit(0)

    signal.signal(signal.SIGTERM, stop)
    while True:
        began = time.monotonic()
        with open(job["StandardOutPath"], "ab") as out:
            child = subprocess.Popen(job["ProgramArguments"], cwd=job["WorkingDirectory"], env=env, stdout=out, stderr=out, start_new_session=True)
        child.wait()
        time.sleep(max(0.0, job["ThrottleInterval"] - (time.monotonic() - began)))


def main() -> int:
    verb, *rest = sys.argv[1:]
    if verb == "daemon":
        daemon(Path(rest[0]))
    if verb == "bootstrap":
        label = plistlib.loads(Path(rest[1]).read_bytes())["Label"]
        if alive(label):
            return 5
        proc = subprocess.Popen([sys.executable, __file__, "daemon", rest[1]], start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        state(label).write_text(str(proc.pid))
        return 0
    label = rest[0].rsplit("/", 1)[1]
    pid = alive(label)
    if verb == "print":
        return 0 if pid else 113
    if verb == "bootout":
        if not pid:
            return 3
        os.kill(pid, signal.SIGTERM)
        return 0
    return 64


if __name__ == "__main__":
    raise SystemExit(main())
