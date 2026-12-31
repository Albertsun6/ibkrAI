"""启动下单程序。平时由合天拉起（keeper.py），合天停了它接着跑。"""

from __future__ import annotations

import argparse
import fcntl
import logging
import signal

from ibkr_engine.account_ledger import KIND_ZH
from ibkr_engine.orderd.ids import OrderIds
from ibkr_engine.orderd.ledger import Ledger
from ibkr_engine.orderd.place import PORTS, Place, fingerprint, installed_here
from ibkr_engine.orderd.server import ManualRules, Server

ALREADY = 3  # 已经有一个在跑

log = logging.getLogger("ibkr_engine.orderd")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="ibkr_engine.orderd")
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--client-id", type=int, required=True)
    ap.add_argument("--kind", choices=sorted(PORTS), required=True)
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("ibapi").setLevel(logging.WARNING)  # 它会把每条报文原文写进日志，里面有账号
    if a.port not in PORTS[a.kind]:
        log.error("%s 不是%s的端口，不启动", a.port, KIND_ZH[a.kind])
        return 2
    place = Place.of(a.data_dir, a.port, a.client_id)
    place.folder.mkdir(parents=True, exist_ok=True)
    with open(place.lock, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log.warning("已经有一个在跑")
            return ALREADY
        mine, book = fingerprint(), Ledger(place.ledger)
        inode = place.ledger.stat().st_ino

        def current() -> bool:
            try:  # 从备份恢复会把账本整个换掉，手里还开着旧的那份就不能再用
                return fingerprint() == mine and installed_here() and place.ledger.stat().st_ino == inode
            except (OSError, RuntimeError):  # 正在换文件，或已经被删了
                return False

        srv = Server(book, OrderIds(place.ids), ManualRules(KIND_ZH[a.kind], a.port, a.client_id, a.kind), a.port, place.status, current, mine)
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: srv.stop())
        log.info("启动 端口=%s 编号=%s", a.port, a.client_id)
        srv.run()
    log.info("退出")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
