"""全局统一精简名词库（SSOT Glossary）只读加载器与映射查询接口。"""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

_GLOSSARY_PATH = Path(__file__).resolve().with_name("glossary.json")


@lru_cache(maxsize=1)
def load_glossary() -> dict[str, Any]:
    """只读缓存加载 glossary.json。"""
    raw = _GLOSSARY_PATH.read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("glossary.json must be a JSON object")
    return data


@lru_cache(maxsize=1)
def _lookup_tables() -> dict[str, dict[str, Any]]:
    data = load_glossary()
    maps = data.get("maps") or {}

    status_exact: dict[str, str] = {}
    status_lower: dict[str, str] = {}
    for code, entry in (maps.get("order_status") or {}).items():
        label = str((entry or {}).get("label") or code)
        status_exact[code] = label
        status_lower[code.lower()] = label

    type_exact: dict[str, tuple[str, str]] = {}
    type_upper: dict[str, tuple[str, str]] = {}
    for code, entry in (maps.get("order_type") or {}).items():
        label = str((entry or {}).get("label") or code)
        short = str((entry or {}).get("short") or label)
        pair = (label, short)
        type_exact[code] = pair
        type_upper[code.upper()] = pair
        for alias in (entry or {}).get("aliases") or []:
            a = str(alias).strip()
            if a:
                type_exact[a] = pair
                type_upper[a.upper()] = pair

    source_lower: dict[str, str] = {}
    for code, entry in (maps.get("order_source") or {}).items():
        label = str((entry or {}).get("label") or code)
        source_lower[code.lower()] = label
        for alias in (entry or {}).get("aliases") or []:
            a = str(alias).strip().lower()
            if a:
                source_lower[a] = label

    tif_upper: dict[str, str] = {}
    for code, entry in (maps.get("tif") or {}).items():
        label = str((entry or {}).get("label") or code)
        tif_upper[code.upper()] = label

    return {
        "status_exact": status_exact,
        "status_lower": status_lower,
        "type_exact": type_exact,
        "type_upper": type_upper,
        "source_lower": source_lower,
        "tif_upper": tif_upper,
    }


def t(key: str, short: bool = False, default: str | None = None) -> str:
    """按词条键查询标准中文文案（short=True 返回精简短词）。"""
    terms = load_glossary().get("terms") or {}
    entry = terms.get(str(key or "").strip())
    if not isinstance(entry, dict):
        return default if default is not None else str(key or "")
    if short:
        return str(entry.get("short") or entry.get("label") or (default if default is not None else key))
    return str(entry.get("label") or (default if default is not None else key))


def order_status_zh(code: str) -> str:
    """将 IBKR 委托状态码映射为标准中文。"""
    raw = str(code or "").strip()
    if not raw:
        return ""
    tbl = _lookup_tables()
    return tbl["status_exact"].get(raw) or tbl["status_lower"].get(raw.lower()) or raw


def order_type_zh(code: str, short: bool = False) -> str:
    """将 IBKR 订单类型码（含兼容别名）映射为标准中文。"""
    raw = str(code or "").strip()
    if not raw:
        return ""
    tbl = _lookup_tables()
    pair = tbl["type_exact"].get(raw) or tbl["type_upper"].get(raw.upper())
    if not pair:
        return raw
    return pair[1] if short else pair[0]


def order_source_zh(src: str) -> str:
    """将委托来源键（panel/ai/voice/external_tws）映射为标准中文。"""
    raw = str(src or "").strip()
    if not raw:
        return ""
    return _lookup_tables()["source_lower"].get(raw.lower()) or raw


def tif_zh(code: str) -> str:
    """将有效期限代码（DAY/GTC/IOC/GTD）映射为标准中文。"""
    raw = str(code or "").strip()
    if not raw:
        return ""
    return _lookup_tables()["tif_upper"].get(raw.upper()) or raw


def _canonical_frontend_dict() -> dict[str, Any]:
    data = load_glossary()
    terms_in = data.get("terms") or {}
    maps_in = data.get("maps") or {}

    terms: dict[str, str] = {}
    shorts: dict[str, str] = {}
    for k, entry in terms_in.items():
        if not isinstance(entry, dict):
            continue
        lbl = str(entry.get("label") or "")
        sh = str(entry.get("short") or "")
        terms[k] = lbl
        if sh and sh != lbl:
            shorts[k] = sh

    order_status = {
        k: str((v or {}).get("label") or k)
        for k, v in (maps_in.get("order_status") or {}).items()
    }
    order_type: dict[str, str] = {}
    order_type_short: dict[str, str] = {}
    order_type_aliases: dict[str, str] = {}
    for k, v in (maps_in.get("order_type") or {}).items():
        lbl = str((v or {}).get("label") or k)
        sh = str((v or {}).get("short") or lbl)
        order_type[k] = lbl
        if sh != lbl:
            order_type_short[k] = sh
        for alias in (v or {}).get("aliases") or []:
            a = str(alias).strip()
            if a:
                order_type_aliases[a] = k

    order_source = {
        k: str((v or {}).get("label") or k)
        for k, v in (maps_in.get("order_source") or {}).items()
    }
    tif = {
        k: str((v or {}).get("label") or k)
        for k, v in (maps_in.get("tif") or {}).items()
    }

    from ibkr_engine.prompts import export_frontend_prompts

    return {
        "terms": terms,
        "shorts": shorts,
        "order_status": order_status,
        "order_type": order_type,
        "order_type_short": order_type_short,
        "order_type_aliases": order_type_aliases,
        "order_source": order_source,
        "tif": tif,
        "prompts": export_frontend_prompts(),
    }


@lru_cache(maxsize=1)
def glossary_hash() -> str:
    """计算前端名词字典的确定性 SHA-256 校验哈希。"""
    body = json.dumps(
        _canonical_frontend_dict(),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(body).hexdigest()


def export_frontend_payload() -> dict[str, Any]:
    """生成嵌入 desk-core.js 的精简前端字典与 SHA-256 校验哈希。"""
    payload = _canonical_frontend_dict()
    payload["hash"] = glossary_hash()
    return payload


def validate_account_cards_alignment() -> list[str]:
    """校验 account_cards.py 账户卡片中文口径与 glossary.json 完全一致。"""
    from ibkr_engine.account_cards import CARD_SPECS, CORE_CARDS

    mismatches: list[str] = []
    core_keys = {
        "nlv": "account.nlv",
        "daily": "account.daily_pnl",
        "excess": "account.excess_liquidity",
        "margin": "account.margin",
        "pending": "account.pending_confirm",
        "conn": "account.conn",
    }
    for cid, title in CORE_CARDS:
        gkey = core_keys.get(cid)
        if gkey and t(gkey) != title:
            mismatches.append(f"CORE_CARDS[{cid}]: {title!r} != {t(gkey)!r}")
    for spec in CARD_SPECS:
        gkey = f"account.card.{spec.id}"
        expected = t(gkey, default="")
        if not expected or expected != spec.title:
            mismatches.append(f"CARD_SPECS[{spec.id}]: {spec.title!r} != {expected!r}")
    return mismatches


__all__ = [
    "export_frontend_payload",
    "glossary_hash",
    "load_glossary",
    "order_source_zh",
    "order_status_zh",
    "order_type_zh",
    "t",
    "tif_zh",
    "validate_account_cards_alignment",
]
