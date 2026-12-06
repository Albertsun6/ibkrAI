"""股票代码到中文名、英文全名。只读本地对照表，不向 IB 查合约。

对照表没有的代码，面板公司名显示「—」。
不调用 reqContractDetails：那不在只读白名单里，也会多占出站额度。

文件两种写法都认：
- 旧：`AAPL: 苹果`
- 新：`AAPL: {zh: 苹果, en: Apple Inc.}`
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class CompanyName:
    zh: str = ""
    en: str = ""


# 按路径 + mtime 缓存。持仓快照里每个合约都要查名字，不能每次都读盘。
_cache_key: tuple[str, int | None] | None = None
_cache_table: dict[str, CompanyName] = {}


def clear_company_name_cache() -> None:
    global _cache_key, _cache_table
    _cache_key = None
    _cache_table = {}


def load_company_names(path: Path | None) -> dict[str, CompanyName]:
    """文件缺失或解析失败时返回空表，不抛异常。"""
    if path is None:
        return {}
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except OSError:
        return {}
    return parse_company_names(text)


def cached_company_names(path: Path | None) -> dict[str, CompanyName]:
    """mtime 没变就返回上一份表。路径读不到时返回空表。"""
    global _cache_key, _cache_table
    if path is None:
        return {}
    try:
        mtime = path.stat().st_mtime_ns
    except OSError:
        return {}
    key = (str(path), int(mtime))
    if _cache_key == key:
        return _cache_table
    table = load_company_names(path)
    _cache_key = key
    _cache_table = table
    return table


def parse_company_names(text: str) -> dict[str, CompanyName]:
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError:
        return {}
    if not isinstance(raw, dict):
        return {}
    body = raw.get("names") if isinstance(raw.get("names"), dict) else raw
    if not isinstance(body, dict):
        return {}
    out: dict[str, CompanyName] = {}
    for key, value in body.items():
        symbol = str(key).strip().upper()
        if not symbol or symbol.startswith("#"):
            continue
        entry = _entry(value)
        if entry.zh or entry.en:
            out[symbol] = entry
    return out


def _entry(value: Any) -> CompanyName:
    if isinstance(value, CompanyName):
        return value
    if isinstance(value, dict):
        zh = _text(value.get("zh"))
        en = _text(value.get("en") or value.get("name") or value.get("long_name"))
        return CompanyName(zh=zh, en=en)
    if value is None:
        return CompanyName()
    return CompanyName(zh=_text(value), en="")


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def lookup_company(symbol: str, table: dict[str, CompanyName]) -> CompanyName:
    """按代码查。期权用标的代码。伯克希尔兼容 BRK.B / BRK B。"""
    key = (symbol or "").strip().upper()
    if not key or not table:
        return CompanyName()
    if key in table:
        return table[key]
    spaced = key.replace(".", " ")
    if spaced in table:
        return table[spaced]
    dotted = key.replace(" ", ".")
    return table.get(dotted, CompanyName())


def lookup_name_zh(symbol: str, table: dict[str, CompanyName]) -> str:
    return lookup_company(symbol, table).zh


def display_company_name(entry: CompanyName | None) -> str:
    """有中文名用中文名，否则英文全名，两样都没有返回空串（面板显示「—」）。"""
    if entry is None:
        return ""
    if entry.zh.strip():
        return entry.zh.strip()
    if entry.en.strip():
        return entry.en.strip()
    return ""


def contract_label(symbol: str, sec_type: str, local_symbol: str, expiry: str, strike: float, right: str) -> str:
    """代码列。期权把到期和行权价留在描述里，因为持仓表不再单列这两项。"""
    if (sec_type or "").upper() != "OPT":
        return symbol or local_symbol or ""
    local = (local_symbol or "").strip()
    expiry_s = (expiry or "")[:10]
    strike_s = ""
    try:
        if strike:
            strike_s = f"{float(strike):g}"
    except (TypeError, ValueError):
        strike_s = ""
    if local and (not expiry_s or expiry_s in local or (strike_s and strike_s in local)):
        return local
    bits = [symbol or local, expiry_s, strike_s, (right or "").upper()]
    return " ".join(bit for bit in bits if bit)
