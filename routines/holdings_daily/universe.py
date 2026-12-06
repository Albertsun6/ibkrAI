"""从仓库里的选股和关注文件收集代码。不访问网络，不读账户。"""

from __future__ import annotations

import json
from pathlib import Path


def yahoo_symbol(symbol: str) -> str:
    """Yahoo 的代码。BRK.B 要写成 BRK-B，伦敦的 VWRA 用 VWRA.L。"""
    text = " ".join(str(symbol or "").strip().upper().split())
    if text in {"BRK.B", "BRK B"}:
        return "BRK-B"
    if text == "VWRA":
        return "VWRA.L"
    return text.replace(" ", ".").replace(".", "-")


def canonical_symbol(symbol: str) -> str:
    text = " ".join(str(symbol or "").strip().upper().split())
    if text == "BRK B":
        return "BRK.B"
    return text.replace(" ", ".")


def _name_of(row: dict) -> str:
    return str(row.get("name_zh") or row.get("name") or "").strip()


def _add(rows: list[dict], seen: set[str], symbol: str, name: str, source: str) -> None:
    key = canonical_symbol(symbol)
    if not key or not key.replace(".", "").isalnum():
        return
    if key in seen:
        for row in rows:
            if row["symbol"] == key and source not in row["sources"]:
                row["sources"].append(source)
                if name and not row["name"]:
                    row["name"] = name
        return
    seen.add(key)
    rows.append({"symbol": key, "name": name, "sources": [source]})


def load_universe(picks_path: Path, watch_path: Path | None = None) -> tuple[list[dict], list[str]]:
    """返回 (行, 错误)。文件坏了仍返回已经读到的行。"""
    rows: list[dict] = []
    seen: set[str] = set()
    errors: list[str] = []
    try:
        raw = json.loads(picks_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        errors.append(f"选股文件不存在：{picks_path.name}")
        raw = {}
    except (OSError, json.JSONDecodeError, UnicodeError):
        errors.append(f"选股文件读不了：{picks_path.name}")
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    for row in raw.get("stocks") or []:
        if isinstance(row, dict):
            _add(rows, seen, str(row.get("symbol") or ""), _name_of(row), "选股")
    for row in raw.get("watchlist") or []:
        if isinstance(row, dict):
            _add(rows, seen, str(row.get("symbol") or ""), _name_of(row), "关注·峰哥")
    if watch_path is not None:
        try:
            panel = json.loads(watch_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            panel = {"symbols": []}
        except (OSError, json.JSONDecodeError, UnicodeError):
            errors.append(f"面板关注读不了：{watch_path.name}")
            panel = {}
        symbols = panel.get("symbols") if isinstance(panel, dict) else None
        if isinstance(symbols, list):
            for item in symbols:
                if isinstance(item, str):
                    _add(rows, seen, item, "", "关注·面板")
                elif isinstance(item, dict):
                    _add(rows, seen, str(item.get("symbol") or ""), _name_of(item), "关注·面板")
    return rows, errors
