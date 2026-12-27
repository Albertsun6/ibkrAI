"""新安装：模拟盘还是实盘跟着 Gateway 登录的账户走，两种账户各记各的账本（ADR-0038）。

规则
- 只管新安装（个人目录里有 ``setup`` 标记）。老安装、环境变量或个人设置写了账户模式的，都不走这里。
- 一个进程只服务一种账户。账本第一次认出账户时记下种类（库里的 ``account.kind``），以后不变。
- 连上的账户和账本不是一种：不写任何数据、不许下单，断开，重启后换到对应的账本。
- 认不出账户（没返回、两种混着、格式没见过）：不猜。不写数据，不许下单。

账本位置：第一种账户用数据目录本身，另一种用 ``<数据目录>/accounts/<paper|live>/``。
每种账户都是一个完整的数据目录，所以备份、对账单和缓存照旧各归各的；个人设置两边共用。
"""

from __future__ import annotations

import logging
import re
import shutil
import sqlite3
from pathlib import Path
from typing import Any, Iterable

from ibkr_engine.constants import READONLY_FOLLOW_NOTE
from ibkr_engine.personal import SHARED_USER_MARK, save_setup_state, setup_state

log = logging.getLogger("ibkr_engine")

KIND_ZH = {"paper": "模拟盘", "live": "实盘"}
KIND_META_KEY = "account.kind"
ACCOUNTS_DIR = "accounts"
_ACCOUNT_ID = re.compile(r"[A-Z]{1,3}\d+")
# 第二个账本第一次建立时带过去的界面偏好。成交、净值、草稿一律不带。
_SEED_FILES = (
    "desk_tables.json", "list_columns.json", "order_presets.json", "picks_manual.json", "screening_config.json",
    "wake_config.json", "news_push.json", "prompts_override.json", "panel_csrf_token.txt",
)


def classify_accounts(accounts: Iterable[Any]) -> str:
    """paper / live / 空字符串（认不出）。IBKR 模拟账号以 DU、DF 开头；其他 D 开头的不猜。"""
    ids = [str(a or "").strip().upper() for a in accounts]
    ids = [a for a in ids if a]
    if not ids or not all(_ACCOUNT_ID.fullmatch(a) for a in ids):
        return ""
    if all(a.startswith(("DU", "DF")) for a in ids):
        return "paper"
    return "" if any(a.startswith("D") for a in ids) else "live"


def _db_kind(db: Path) -> str:
    if not db.is_file() or not db.stat().st_size:
        return ""
    conn = sqlite3.connect(db, timeout=5)
    try:
        row = conn.execute("SELECT value FROM engine_meta WHERE key = ?", (KIND_META_KEY,)).fetchone()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc):
            return ""
        raise
    finally:
        conn.close()
    return str(row[0]) if row and row[0] in KIND_ZH else ""


def _last_seen(data_dir: Path | str) -> str:
    kind = (setup_state(data_dir) or {}).get("account")
    return kind if kind in KIND_ZH else ""


def ledger_kind(data_dir: Path | str) -> str:
    """这个账本记的是哪种账户。还没认出过账户时返回空。"""
    data = Path(data_dir)
    return data.name if (data / SHARED_USER_MARK).is_file() else _db_kind(data / "engine.db")


def provisional_mode(data_dir: Path | str) -> str:
    """还没连上时先按哪种账户启动。没认出过就按模拟盘；连上后对不上会自动换。"""
    return ledger_kind(data_dir) or _last_seen(data_dir) or "paper"


def ledger_dir(root: Path, cfg: Any) -> Path:
    """启动时该用哪个账本：上次连的那种账户的；写死了模式就用那种模式的。老安装永远是数据目录本身。"""
    root = Path(root)
    if setup_state(root) is None:
        return root
    kind = _last_seen(root) if cfg.follow_account else cfg.account_mode
    base = ledger_kind(root) if kind else ""
    if not base or base == kind:
        return root
    target = root / ACCOUNTS_DIR / kind
    if not (target / SHARED_USER_MARK).is_file():
        target.mkdir(parents=True, exist_ok=True)
        for name in _SEED_FILES:
            if (root / name).is_file() and not (target / name).exists():
                shutil.copy2(root / name, target / name)
        (target / SHARED_USER_MARK).write_text("个人设置和上两级目录共用。不要删这个文件。\n", encoding="utf-8")
    return target


def remember_account(data_dir: Path | str, kind: str) -> None:
    if kind in KIND_ZH and _last_seen(data_dir) != kind:
        save_setup_state(data_dir, account=kind)


def connected_kind(broker: Any) -> str:
    try:
        return classify_accounts(broker.managed_accounts() or [])
    except Exception:
        return ""


def follow_guard_error(cfg: Any, broker: Any) -> str | None:
    """下单、改单、撤单前的核对。只有认出了账户，而且和当前账本是同一种，才放行。"""
    try:
        connected = bool(broker.is_connected())
    except Exception:
        connected = False
    if not connected:
        return "还没连上 IB Gateway，无法确认是实盘还是模拟盘，拒绝下单。"
    kind = connected_kind(broker)
    if not kind:
        return "认不出 Gateway 登录的是实盘还是模拟盘，拒绝下单。请检查 Gateway 是否已登录完成。"
    if kind != cfg.account_mode:
        return f"Gateway 登录的是{KIND_ZH[kind]}，当前打开的是{KIND_ZH[cfg.account_mode]}账本，拒绝下单。换好账本后再试。"
    return None


class AccountFollower:
    """放在 Engine 里。``ready()`` 为真才允许把 Gateway 的数据写进账本。"""

    def __init__(self, engine: Any) -> None:
        self.engine = engine
        self.enabled = getattr(engine.cfg, "follow_account", False) is True
        self.switching_to = ""
        self._restarting = False
        # 新安装写死了模式的，也给账本记上种类，以后去掉环境变量时不会混进另一种账户。
        if not self.enabled and not self._bound() and setup_state(engine.cfg.data_dir) is not None:
            engine.store.set_meta(KIND_META_KEY, engine.cfg.account_mode)

    def _bound(self) -> str:
        return self.engine.store.get_meta(KIND_META_KEY, "") or ""

    def matches(self) -> bool:
        """给回调线程用：只看，不改。"""
        if not self.enabled:
            return True
        return not self.switching_to and connected_kind(self.engine.broker) == self.engine.cfg.account_mode

    def ready(self) -> bool:
        if not self.enabled:
            return True
        if self.switching_to:
            self._restart()
            return False
        kind = connected_kind(self.engine.broker) if self.engine.broker.is_connected() else ""
        if not kind:
            return False
        cfg, store = self.engine.cfg, self.engine.store
        if not self._bound():
            # 数据目录本身：第一次认出什么就是什么。第二个账本的种类由目录名定。
            store.set_meta(KIND_META_KEY, ledger_kind(cfg.data_dir) or kind)
        remember_account(cfg.data_dir, kind)
        if kind == cfg.account_mode:
            return True
        # 重启前不再连：券商客户端里可能还留着另一种账户的成交和净值。
        self.switching_to = kind
        log.warning("Gateway 登录的是%s，当前是%s账本，换账本", KIND_ZH[kind], KIND_ZH[cfg.account_mode])
        try:
            self.engine.broker.disconnect()
        except Exception:
            log.exception("换账本前断开失败")
        self._restart()
        return False

    def _restart(self) -> None:
        from ibkr_engine.trading.order_checks import has_inflight_draft_actions

        if self._restarting or not self._can_restart() or has_inflight_draft_actions():
            return
        self._restarting = True
        self.engine.auto_updater._schedule_restart()

    def _can_restart(self) -> bool:
        return getattr(getattr(self.engine, "auto_updater", None), "_restart_cb", None) is not None

    def flex_blocked(self) -> bool:
        """还没认出账户的新账本不拉对账单，否则实盘对账单可能进了后来的模拟账本。"""
        return self.enabled and not self._bound()

    def readonly_note(self, status: Any) -> str:
        """新安装能下单时，不沿用「已封死」的旧说明。确认只读、环境变量关了下单、老安装照旧。"""
        if self.enabled and self.engine.cfg.trading_enabled and not status.confirmed:
            return READONLY_FOLLOW_NOTE
        return status.warning

    def public(self) -> dict[str, Any]:
        """给页面看：现在连的是什么账户，能不能下单，为什么。"""
        engine = self.engine
        if self.switching_to:
            return {"follow": True, "state": "switching", "kind": self.switching_to,
                    "label": f"正在换到{KIND_ZH[self.switching_to]}账本",
                    "hint": "两种账户分开记账，"
                    + ("面板会自动重启一次。" if self._can_restart() else "请手动关掉面板再打开。")}
        if not engine.broker.is_connected():
            return {"follow": True, "state": "offline", "kind": "", "label": "未连接 Gateway",
                    "hint": "连上之前不知道是实盘还是模拟盘，不能下单。"}
        kind = connected_kind(engine.broker)
        if not kind:
            return {"follow": True, "state": "unknown", "kind": "", "label": "认不出账户",
                    "hint": "已连上 Gateway，但认不出是实盘还是模拟盘，不能下单，也不记账。"}
        return {"follow": True, "state": "ok", "kind": kind, "label": KIND_ZH[kind],
                "hint": "真实账户，确认后的订单会用真钱成交。" if kind == "live" else "模拟账户，不涉及真钱。"}
