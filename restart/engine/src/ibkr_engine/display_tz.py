"""顶栏本地时间的时区与显示名。只管显示，不影响成交时间换算（那是 ib.gateway_timezone）。"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from ibkr_engine.personal import setup_state, system_timezone_name

# 加这项设置之前，顶栏固定显示香港时间。老安装没选过时区时保持原样。
LEGACY_DISPLAY_TIMEZONE = "Asia/Hong_Kong"

_LABELS = {
    "Asia/Hong_Kong": "香港",
    "Asia/Shanghai": "北京",
    "Asia/Taipei": "台北",
    "Asia/Macau": "澳门",
    "Asia/Singapore": "新加坡",
    "Asia/Tokyo": "东京",
    "Asia/Seoul": "首尔",
    "Asia/Dubai": "迪拜",
    "Europe/London": "伦敦",
    "Europe/Paris": "巴黎",
    "Europe/Berlin": "柏林",
    "Europe/Zurich": "苏黎世",
    "America/New_York": "美东",
    "America/Chicago": "芝加哥",
    "America/Denver": "丹佛",
    "America/Los_Angeles": "洛杉矶",
    "America/Toronto": "多伦多",
    "America/Vancouver": "温哥华",
    "Australia/Sydney": "悉尼",
    "UTC": "UTC",
}


def resolve_display_timezone(yaml_value: Any, data_dir: Path | str) -> str:
    name = str(os.environ.get("IBKR_ENGINE_DISPLAY_TIMEZONE") or yaml_value or "").strip()
    if not name:
        name = system_timezone_name() if setup_state(data_dir) is not None else LEGACY_DISPLAY_TIMEZONE
    try:
        ZoneInfo(name)
    except Exception as exc:
        raise ValueError(f"无法识别的时区：{name}") from exc
    return name


def timezone_label(name: str) -> str:
    if name in _LABELS:
        return _LABELS[name]
    if name.startswith("Etc/GMT") and name != "Etc/GMT":
        # Etc/GMT 的正负号和习惯写法相反。
        off = name[len("Etc/GMT"):]
        return "UTC" + ("-" if off.startswith("+") else "+") + off.lstrip("+-")
    return name.rsplit("/", 1)[-1].replace("_", " ")


def timezone_tip(name: str) -> str:
    if name == LEGACY_DISPLAY_TIMEZONE:
        return "香港时间 (HKT)"
    return f"{timezone_label(name)}时间 ({name})"
