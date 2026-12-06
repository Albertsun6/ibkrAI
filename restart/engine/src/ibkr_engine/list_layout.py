"""持仓、期权、选股的列显示和顺序。

每页一份，存在数据目录 list_columns.json。换浏览器打开同一份。
目录里没有的页用默认：持仓、期权全显示、原顺序；选股藏起 default_hidden 的英文列。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ibkr_engine.atomic_json import atomic_update_json, read_json_safe

CONFIGURABLE_PAGES = ("positions", "options", "picks")
FILE_NAME = "list_columns.json"


def default_layout(columns: list[dict]) -> dict[str, list[str]]:
    return {
        "order": [col["key"] for col in columns],
        "hidden": [col["key"] for col in columns if col.get("default_hidden") == "1"],
    }


def normalize_layout(columns: list[dict], raw: Any) -> dict[str, list[str]]:
    """丢掉不认识的列名，缺的列按默认顺序补在最后。不能把列全部藏掉。

    没有存过的页（raw 不是带 order/hidden 的对象）用默认：选股藏英文列。

    用户已经存过列配置时，新加的 default_hidden 列如果还不在 order 里，
    按隐藏补上。否则新列会被追加成可见（选股的「今日范围」就会自己冒出来）。
    """
    if not isinstance(raw, dict) or ("order" not in raw and "hidden" not in raw):
        return default_layout(columns)
    keys = [col["key"] for col in columns]
    known = set(keys)
    default_hidden = {col["key"] for col in columns if col.get("default_hidden") == "1"}
    src = raw
    order: list[str] = []
    for key in src.get("order") or []:
        if isinstance(key, str) and key in known and key not in order:
            order.append(key)
    hidden: list[str] = []
    for key in src.get("hidden") or []:
        if isinstance(key, str) and key in known and key not in hidden:
            hidden.append(key)
    for key in keys:
        if key not in order:
            order.append(key)
            if key in default_hidden and key not in hidden:
                hidden.append(key)
    visible = [key for key in order if key not in set(hidden)]
    if not visible and order:
        hidden = [key for key in hidden if key != order[0]]
    return {"order": order, "hidden": hidden}


def visible_columns(columns: list[dict], layout: dict[str, list[str]]) -> list[dict]:
    by_key = {col["key"]: col for col in columns}
    hidden = set(layout.get("hidden") or [])
    out = []
    for key in layout.get("order") or []:
        if key in by_key and key not in hidden:
            out.append(by_key[key])
    if not out:
        return list(columns[:1]) if columns else []
    return out


def layout_path(data_dir: Path) -> Path:
    return Path(data_dir) / FILE_NAME


def load_layouts(path: Path) -> dict[str, Any]:
    """读盘。文件没有或坏了就当空，页面用默认，不抛异常。"""
    raw = read_json_safe(path, {})
    if not isinstance(raw, dict):
        return {}
    out = {}
    for page in CONFIGURABLE_PAGES:
        item = raw.get(page)
        if isinstance(item, dict):
            out[page] = item
    return out


def save_layout(path: Path, page: str, layout: dict[str, list[str]]) -> None:
    """只写 order / hidden。路径级锁 + 唯一临时文件原子替换。"""
    if page not in CONFIGURABLE_PAGES:
        raise ValueError(page)

    def _update(existing: Any) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if isinstance(existing, dict):
            for p in CONFIGURABLE_PAGES:
                if isinstance(existing.get(p), dict):
                    out[p] = existing[p]
        out[page] = {"order": list(layout["order"]), "hidden": list(layout["hidden"])}
        return out

    atomic_update_json(path, _update, default={})
