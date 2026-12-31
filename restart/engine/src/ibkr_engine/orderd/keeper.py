"""合天这边：保证下单程序一直在跑。不在就拉起，连着拉不起来就越隔越久。

不管换新版：下单程序自己发现代码换了，会办完手上的再退出，这里照常把新的拉起来。
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from ibkr_engine.config import ENGINE_ROOT
from ibkr_engine.orderd.client import read_status
from ibkr_engine.orderd.place import Place, fingerprint

log = logging.getLogger("ibkr_engine.orderd.keeper")
LOG_MAX = 5_000_000
STEADY_SEC = 60


class Keeper:
    def __init__(self, data_dir: Path | str, port: int, client_id: int, kind: str) -> None:
        self.data_dir, self.kind = Path(data_dir), kind
        self.place = Place.of(data_dir, port, client_id, kind)
        self.proc: subprocess.Popen | None = None
        self.fails = 0
        self.next = self.began = 0.0

    def status(self) -> dict[str, Any]:
        return read_status(self.place.status)

    def healthy(self) -> bool:
        """升级算不算成功要看这个：在跑，而且是现在这份代码。网关没开不算它的错。"""
        got = self.status()
        return got["running"] and got["code"] == fingerprint()

    def tick(self) -> None:
        """每次循环叫一次，不等它。"""
        now = time.monotonic()
        code = self.proc.poll() if self.proc is not None else 0  # 顺便收掉已经退出的
        if self.status()["running"]:
            if now - self.began > STEADY_SEC:
                self.fails = 0
            return
        if self.proc is not None and code is None and now - self.began < 10:
            return  # 刚拉起来，还没写状态
        if now < self.next:
            return
        self.place.ask()  # 每次拉起前都写，被别处改掉也能自己恢复
        self.began, self.next = now, now + min(300, 15 * 2**self.fails)
        self.fails = min(self.fails + 1, 5)
        try:
            self.proc = self._spawn()
        except OSError as exc:
            log.error("下单程序没拉起来：%s", exc)

    def _spawn(self) -> subprocess.Popen:
        self.place.folder.mkdir(parents=True, exist_ok=True)
        path = self.place.log
        if path.exists() and path.stat().st_size > LOG_MAX:
            path.replace(path.with_suffix(".log.1"))  # 只留上一份
        env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "TZ", "TMPDIR", "HETIAN_BASE") if k in os.environ}
        env["PYTHONPATH"] = str(ENGINE_ROOT / "src")
        with open(path, "ab") as out:
            return subprocess.Popen(  # noqa: S603  合天重启时它接着跑
                [sys.executable, "-m", "ibkr_engine.orderd", "--data-dir", str(self.data_dir), "--port", str(self.place.port),
                 "--client-id", str(self.place.client_id), "--kind", self.kind],
                stdin=subprocess.DEVNULL, stdout=out, stderr=out, env=env, start_new_session=True, close_fds=True,
            )  # fmt: skip
