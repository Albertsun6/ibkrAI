"""全局提示词单一真源（SSOT Prompts）只读加载、运行时热覆写与占位符格式化模块。"""

from __future__ import annotations

import contextvars
import json
import re
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterator

from ibkr_engine import prompts_store

_PROMPTS_PATH = Path(__file__).resolve().with_name("prompts.json")
_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")

_ACTIVE_DATA_DIR: contextvars.ContextVar[Path | None] = contextvars.ContextVar("ibkr_prompts_data_dir", default=None)
_DEFAULT_DATA_DIR: Path | None = None


@lru_cache(maxsize=1)
def load_prompts() -> dict[str, Any]:
    """只读缓存加载 prompts.json。"""
    raw = _PROMPTS_PATH.read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get("prompts"), dict):
        raise ValueError("prompts.json must contain a 'prompts' object")
    return data


def bind_data_dir(data_dir: Path | None) -> None:
    """绑定默认引擎运行时数据目录（供无 HTTP 上下文的后台/CLI 调用读取热覆写）。"""
    global _DEFAULT_DATA_DIR
    _DEFAULT_DATA_DIR = Path(data_dir).resolve() if data_dir is not None else None


@contextmanager
def use_data_dir(data_dir: Path | None) -> Iterator[None]:
    """在当前请求/执行上下文中隔离绑定指定 Engine 的 data_dir。"""
    target = Path(data_dir).resolve() if data_dir is not None else None
    token = _ACTIVE_DATA_DIR.set(target)
    try:
        yield
    finally:
        _ACTIVE_DATA_DIR.reset(token)


def active_data_dir() -> Path | None:
    ctx_dir = _ACTIVE_DATA_DIR.get()
    return ctx_dir if ctx_dir is not None else _DEFAULT_DATA_DIR


def reset_runtime_state() -> None:
    """重置运行时绑定与缓存（供测试 fixture 自动隔离）。"""
    global _DEFAULT_DATA_DIR
    _DEFAULT_DATA_DIR = None
    _ACTIVE_DATA_DIR.set(None)
    prompts_store.reset_store_caches()


def _current_overrides(data_dir: Path | None = None):
    d = Path(data_dir).resolve() if data_dir is not None else active_data_dir()
    return prompts_store.load_runtime_overrides(d, load_prompts().get("prompts") or {})


def msg(key: str, default: str | None = None, **kwargs: Any) -> str:
    """按全局键名查询并格式化标准提示词（优先运行时热覆写，纯 {name} 占位符，缺参安全保底不抛错）。"""
    k = str(key or "").strip()
    overrides, _ = _current_overrides()
    template = overrides.get(k) or ""
    if not template:
        entry = (load_prompts().get("prompts") or {}).get(k)
        template = str(entry.get("text") or "") if isinstance(entry, dict) else ""
    if not template:
        template = default if default is not None else k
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
    """导出需要同步嵌入前端 desk-core.js 的默认提示词字典（frontend=True）。"""
    out: dict[str, str] = {}
    for key, entry in (load_prompts().get("prompts") or {}).items():
        if isinstance(entry, dict) and entry.get("frontend"):
            out[key] = str(entry.get("text") or "")
    return out


def get_frontend_prompt_overrides(data_dir: Path | None = None) -> dict[str, str]:
    """返回指定 data_dir 下对 frontend=True 键生效的运行时覆写字典。"""
    overrides, _ = _current_overrides(data_dir)
    if not overrides:
        return {}
    fe_keys = export_frontend_prompts()
    return {k: v for k, v in overrides.items() if k in fe_keys and v != fe_keys[k]}


def match_custom_ibkr_rule(
    code: int | None,
    body: str,
    *,
    priority_only: bool = False,
    data_dir: Path | None = None,
) -> tuple[str, str] | None:
    """尝试匹配用户自定义 IBKR 英文拒单包含词规则。"""
    _, rules = _current_overrides(data_dir)
    for rule in rules:
        if bool(rule.get("priority", False)) != bool(priority_only):
            continue
        if prompts_store.rule_matches_text(rule, code, body):
            return str(rule.get("kind") or "other"), str(rule.get("zh") or "")
    return None


def record_untranslated_ibkr(code: int | None, body: str, *, data_dir: Path | None = None) -> None:
    """记录未命中任何规则的 IBKR 英文拒单脱敏样本到收件箱。"""
    d = Path(data_dir).resolve() if data_dir is not None else active_data_dir()
    prompts_store.record_untranslated(d, code, body)


__all__ = [
    "active_data_dir",
    "bind_data_dir",
    "export_frontend_prompts",
    "get_frontend_prompt_overrides",
    "load_prompts",
    "match_custom_ibkr_rule",
    "msg",
    "record_untranslated_ibkr",
    "reset_runtime_state",
    "use_data_dir",
]
