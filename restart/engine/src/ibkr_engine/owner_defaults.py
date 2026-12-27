"""归属的默认值。新库只有「我」一个人；拆分前建的库继续用当年的两人默认（ADR-0037）。

老库往往没有把起始日、默认归属写进库里，一直靠程序里的默认值补齐。
所以改中性时不能直接换默认值，否则老库的历史归属会跟着变。
做法：新库在建表时写一个标记；没有标记的就是老库。老库里一个字都不用改，也能随时退回旧版本。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

PROFILE_META_KEY = "owner.defaults"
SOLO = "solo_v1"


@dataclass(frozen=True)
class OwnerDefaults:
    # (id, 名称, 角色, 排序)。id 是六张表里的键，不能改。
    people: tuple[tuple[str, str, str, int], ...]
    default_trader: str
    default_view_trader: str
    pre_start_trader: str
    # 分账起始日。空 = 不分段，全部历史走同一套默认归属。
    start_date: str
    # 不论默认归属是谁，都固定归「我」的代码。
    self_symbols: tuple[str, ...]

    @property
    def names(self) -> dict[str, str]:
        return {pid: name for pid, name, _role, _order in self.people}

    @property
    def catalog(self) -> list[dict[str, str]]:
        return [{"id": pid, "name": name} for pid, name in self.names.items()]


SOLO_DEFAULTS = OwnerDefaults(
    people=(("me", "我", "本人", 10),),
    default_trader="me",
    default_view_trader="all",
    pre_start_trader="me",
    start_date="",
    self_symbols=(),
)

# 只给没有标记的老库用。不要改这里的值：改了会改变老库的历史归属。
LEGACY_DEFAULTS = OwnerDefaults(
    people=(("partner", "合作", "合作方", 20), ("me", "我", "本人", 10)),
    default_trader="partner",
    default_view_trader="partner",
    pre_start_trader="me",
    start_date="2026-11-27",
    self_symbols=("IBKR",),
)

# 新库用哪套。只有测试会改它。
NEW_DB_PROFILE = SOLO


def is_new_db(conn: Any) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'engine_meta'").fetchone() is None


def mark_new_db(conn: Any) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO engine_meta(key, value) VALUES (?, ?)", (PROFILE_META_KEY, NEW_DB_PROFILE)
    )


def owner_defaults(store: Any) -> OwnerDefaults:
    return SOLO_DEFAULTS if store.get_meta(PROFILE_META_KEY, "") == SOLO else LEGACY_DEFAULTS
