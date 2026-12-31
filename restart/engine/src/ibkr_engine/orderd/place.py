"""下单程序用到的文件放哪、现在该用哪份代码。合天和下单程序都从这里取，两边不会各说各的。"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from ibkr_engine.account_ledger import SHARED_USER_MARK
from ibkr_engine.atomic_json import atomic_write_json

HERE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Place:
    folder: Path
    port: int
    client_id: int

    @classmethod
    def of(cls, data_dir: Path | str, port: int, client_id: int) -> Place:
        return cls(Path(data_dir) / "orderd", int(port), int(client_id))

    @property
    def _tag(self) -> str:
        return f"{self.port}_{self.client_id}"

    @property
    def ledger(self) -> Path:
        return self.folder / f"orders_{self._tag}.db"

    @property
    def status(self) -> Path:
        return self.folder / f"status_{self._tag}.json"

    @property
    def lock(self) -> Path:
        return self.folder / f"run_{self._tag}.lock"

    @property
    def log(self) -> Path:
        return self.folder / f"orderd_{self._tag}.log"

    @property
    def ids(self) -> Path:
        """手动和自动共用，只按端口分。"""
        return self.folder / f"next_id_{self.port}"

    # 端口不分实盘模拟盘，同一个端口两种账户都可能登录过。合天写下现在要哪种，另一种的下单程序看到就让位。
    @property
    def kind_file(self) -> Path:
        """两种账户的账本共用一份：换到另一个账本后，原来那个下单程序也看得到。"""
        data = self.folder.parent
        return (data.parent.parent if (data / SHARED_USER_MARK).is_file() else data) / "orderd" / f"kind_{self._tag}"

    def ask_for(self, kind: str) -> None:
        self.kind_file.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(self.kind_file, kind)

    def asked_for(self, kind: str) -> bool:
        try:
            return self.kind_file.read_text(encoding="utf-8").strip() == f'"{kind}"'
        except FileNotFoundError:
            return True


# 下单程序还直接用到的别处代码，改了它们也要换新
ALSO = ("account_ledger.py", "atomic_json.py", "ib/readonly.py", "trading/order_ack.py", "trading/order_checks.py")


def fingerprint() -> str:
    """磁盘上这份下单程序的指纹。被换掉、被删掉都会变。"""
    h = hashlib.sha256()
    for path in [*sorted(HERE.glob("*.py")), *(HERE.parent / x for x in ALSO)]:
        h.update(path.name.encode() + b"\0" + path.read_bytes())
    return h.hexdigest()[:16]


def installed_here() -> bool:
    """安装版：现在该用的是不是我所在的版本。试运行新版本时，看的是要换上的那个。"""
    from ibkr_engine import packaged

    if not packaged.active():
        return True
    layout, mine = packaged.Layout.from_env(), packaged.package_info()["id"]
    pending = layout.pending() or {}
    return mine == (pending.get("to") if pending.get("state") == "trying" else layout.current())
