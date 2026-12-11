"""按资产类别（正股 STK / 期权 OPT）存储与校验默认下单预设参数。"""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from ibkr_engine.atomic_json import atomic_update_json, read_json_safe
from ibkr_engine.order_policy import forbidden_keys

FILE_NAME = "order_presets.json"

VALID_ASSETS = ("STK", "OPT")
VALID_TIFS = frozenset({"DAY", "GTC", "GTD"})
VALID_STK_ORDER_TYPES = frozenset({"LMT", "STP LMT", "TRAIL", "TRAIL LIMIT", "LOC", "STP"})
VALID_OPT_ORDER_TYPES = frozenset({"LMT"})
VALID_OPT_PRICE_MODES = frozenset({"", "mid", "bid", "ask", "natural"})

DEFAULT_ORDER_PRESETS: dict[str, dict[str, Any]] = {
    "STK": {
        "default_qty": 100,
        "order_type": "LMT",
        "tif": "GTC",
        "outside_rth": True,
        "use_price_mgmt_algo": True,
    },
    "OPT": {
        "default_qty": 1,
        "order_type": "LMT",
        "tif": "GTC",
        "outside_rth": False,
        "price_mode": "mid",
        "use_price_mgmt_algo": True,
    },
}


def presets_path(data_dir: Path) -> Path:
    return Path(data_dir) / FILE_NAME


def _coerce_bool(value: Any, *, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value in (None, ""):
        return default
    raw = str(value).strip().lower()
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    return default


def validate_asset_preset(asset: str, raw: Any) -> dict[str, Any]:
    """严格校验单个资产预设：禁止市价 MKT/MOC 默认、禁止期权 OPT 开启盘外与违禁键。"""
    sec = str(asset or "").strip().upper()
    if sec not in VALID_ASSETS:
        raise ValueError(f"不支持的预设资产类型：{asset}")
    if not isinstance(raw, dict):
        raise ValueError(f"{sec} 预设必须是 JSON 对象")
    bad = forbidden_keys(raw)
    if bad:
        raise ValueError(f"预设包含禁止字段：{', '.join(bad)}")

    base = deepcopy(DEFAULT_ORDER_PRESETS[sec])
    try:
        qty_raw = raw.get("default_qty", base["default_qty"])
        qty = int(qty_raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{sec} 默认数量必须是整数") from exc
    if qty <= 0 or qty > 100000:
        raise ValueError(f"{sec} 默认数量必须在 1 到 100000 之间")

    otype = str(raw.get("order_type", base["order_type"]) or "LMT").strip().upper()
    if otype in {"MKT", "MOC"}:
        raise ValueError(f"{sec} 默认预设禁止设为无价格保护的 {otype}")
    allowed_types = VALID_OPT_ORDER_TYPES if sec == "OPT" else VALID_STK_ORDER_TYPES
    if otype not in allowed_types:
        raise ValueError(f"{sec} 不支持将 {otype} 设为默认订单类型")

    has_tif = "tif" in raw and raw.get("tif") not in (None, "")
    tif = str(raw.get("tif", base["tif"]) or base["tif"]).strip().upper()
    if otype == "LOC":
        if not has_tif:
            tif = "DAY"
        elif tif != "DAY":
            raise ValueError("STK 收盘限价（LOC）默认有效期仅支持 DAY")
    if tif not in VALID_TIFS:
        raise ValueError(f"{sec} 默认有效期仅支持 DAY / GTC / GTD")

    if sec == "OPT":
        outside_rth = _coerce_bool(raw.get("outside_rth", False), default=False)
        if outside_rth:
            raise ValueError("OPT 默认下单预设禁止开启盘前盘后（outside_rth）")
    else:
        raw_rth = _coerce_bool(raw.get("outside_rth", base["outside_rth"]), default=True)
        outside_rth = raw_rth if otype in {"LMT", "STP LMT"} else False

    use_pma = _coerce_bool(raw.get("use_price_mgmt_algo", base.get("use_price_mgmt_algo", True)), default=True)
    cleaned: dict[str, Any] = {
        "default_qty": qty,
        "order_type": otype,
        "tif": tif,
        "outside_rth": outside_rth,
        "use_price_mgmt_algo": use_pma,
    }
    if sec == "OPT":
        pm = str(raw.get("price_mode", base["price_mode"]) or "").strip().lower()
        if pm not in VALID_OPT_PRICE_MODES:
            raise ValueError(f"OPT 默认报价方式无效：{pm}")
        cleaned["price_mode"] = pm or "mid"
    return cleaned


def normalize_order_presets(raw: Any) -> dict[str, dict[str, Any]]:
    base = deepcopy(DEFAULT_ORDER_PRESETS)
    if not isinstance(raw, dict):
        return base
    bad = forbidden_keys(raw)
    if bad:
        raise ValueError(f"预设包含禁止字段：{', '.join(bad)}")
    out: dict[str, dict[str, Any]] = {}
    for sec in VALID_ASSETS:
        if sec in raw and raw[sec] is not None:
            out[sec] = validate_asset_preset(sec, raw[sec])
        else:
            out[sec] = deepcopy(base[sec])
    return out


def load_order_presets(data_dir: Path) -> dict[str, dict[str, Any]]:
    raw = read_json_safe(presets_path(data_dir), None)
    if not isinstance(raw, dict):
        return deepcopy(DEFAULT_ORDER_PRESETS)
    try:
        return normalize_order_presets(raw)
    except ValueError:
        return deepcopy(DEFAULT_ORDER_PRESETS)


def save_order_presets(data_dir: Path, payload: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(payload, dict):
        raise ValueError("预设更新必须为 JSON 对象")
    bad = forbidden_keys(payload)
    if bad:
        raise ValueError(f"预设包含禁止字段：{', '.join(bad)}")
    unknown = [k for k in payload.keys() if str(k).strip().upper() not in VALID_ASSETS]
    if unknown:
        raise ValueError(f"预设仅支持 STK / OPT，未知键：{', '.join(str(x) for x in unknown)}")

    def _updater(cur: Any) -> dict[str, dict[str, Any]]:
        merged = deepcopy(DEFAULT_ORDER_PRESETS)
        if isinstance(cur, dict):
            for sec in VALID_ASSETS:
                if isinstance(cur.get(sec), dict):
                    try:
                        merged[sec] = validate_asset_preset(sec, cur[sec])
                    except ValueError:
                        merged[sec] = deepcopy(DEFAULT_ORDER_PRESETS[sec])
        for raw_key, val in payload.items():
            sec = str(raw_key).strip().upper()
            base_sec = dict(merged[sec])
            if not isinstance(val, dict):
                raise ValueError(f"{sec} 预设必须是 JSON 对象")
            base_sec.update(val)
            merged[sec] = validate_asset_preset(sec, base_sec)
        return merged

    return atomic_update_json(presets_path(data_dir), _updater, default={})


def reset_order_presets(data_dir: Path) -> dict[str, dict[str, Any]]:
    return atomic_update_json(
        presets_path(data_dir),
        lambda _cur: deepcopy(DEFAULT_ORDER_PRESETS),
        default={},
    )
