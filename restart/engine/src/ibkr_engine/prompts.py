"""全局提示词单一真源（SSOT Prompts）只读加载与占位符格式化模块。"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

_PROMPTS_PATH = Path(__file__).resolve().with_name("prompts.json")
_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")


@lru_cache(maxsize=1)
def load_prompts() -> dict[str, Any]:
    """只读缓存加载 prompts.json。"""
    raw = _PROMPTS_PATH.read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get("prompts"), dict):
        raise ValueError("prompts.json must contain a 'prompts' object")
    return data


def msg(key: str, default: str | None = None, **kwargs: Any) -> str:
    """按全局键名查询并格式化标准提示词（纯 {name} 占位符，缺参安全保底不抛错）。"""
    entry = (load_prompts().get("prompts") or {}).get(str(key or "").strip())
    template = str(entry.get("text") or "") if isinstance(entry, dict) else ""
    if not template:
        template = default if default is not None else str(key or "")
    if not kwargs:
        return template

    def _sub(match: re.Match[str]) -> str:
        name = match.group(1)
        if name in kwargs:
            val = kwargs[name]
            return "" if val is None else str(val)
        return match.group(0)

    return _PLACEHOLDER_RE.sub(_sub, template)


def export_frontend_prompts() -> dict[str, str]:
    """导出需要同步嵌入前端 desk-core.js 的提示词字典（frontend=True）。"""
    out: dict[str, str] = {}
    for key, entry in (load_prompts().get("prompts") or {}).items():
        if isinstance(entry, dict) and entry.get("frontend"):
            out[key] = str(entry.get("text") or "")
    return out


__all__ = ["export_frontend_prompts", "load_prompts", "msg"]
