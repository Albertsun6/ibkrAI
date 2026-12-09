"""全局提示词与 IBKR 拒单自定义翻译运行时热存储（按 data_dir 隔离 + 原子写入 + 脱敏未译收件箱）。

约束：
- 一个 data_dir 仅由单个引擎进程写入；进程内使用路径级线程锁与 mtime_ns 缓存实现零重启热生效。
- 持久化文件：`<data_dir>/prompts_override.json`（位于运行时数据目录，不入 Git，升级保留）。
"""

from __future__ import annotations

import re
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import MappingProxyType
from typing import Any

from ibkr_engine.atomic_json import atomic_update_json, read_json_safe

OVERRIDE_FILENAME = "prompts_override.json"
MAX_CUSTOM_RULES = 50
MAX_INBOX_ITEMS = 30

KIND_WHITELIST = frozenset(
    {
        "margin_insufficient",
        "cash_insufficient",
        "short_restricted",
        "readonly",
        "contract",
        "permission",
        "price_band",
        "tick_size",
        "cancel_not_found",
        "cancel_state",
        "duplicate_id",
        "already_filled",
        "amend_mismatch",
        "size_limit",
        "odd_lot",
        "cancelled",
        "warning",
        "other",
    }
)

_HTML_TAG_RE = re.compile(r"<\s*[a-zA-Z/!]")
_PLACEHOLDER_TOKEN_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")
_ANY_BRACE_RE = re.compile(r"\{([^}]*)\}")
_ACCT_RE = re.compile(r"\b(?:U|DU|DF|F)\d{4,}\b", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_LONG_NUM_RE = re.compile(r"\b\d{6,}\b")
_WS_RE = re.compile(r"\s+")

_CACHE_LOCK = threading.RLock()
_CACHE_BY_DIR: dict[Path, tuple[int, MappingProxyType[str, str], tuple[dict[str, Any], ...]]] = {}
_INBOX_LOCK = threading.RLock()
_INBOX_BY_DIR: dict[Path, list[dict[str, Any]]] = {}


def override_path(data_dir: Path) -> Path:
    return Path(data_dir).resolve() / OVERRIDE_FILENAME


def _empty_state() -> tuple[MappingProxyType[str, str], tuple[dict[str, Any], ...]]:
    return MappingProxyType({}), ()


def reset_store_caches() -> None:
    """清空进程内覆写缓存与未译收件箱（仅供测试隔离使用）。"""
    with _CACHE_LOCK:
        _CACHE_BY_DIR.clear()
    with _INBOX_LOCK:
        _INBOX_BY_DIR.clear()


def _extract_placeholders(template: str) -> set[str]:
    return set(_PLACEHOLDER_TOKEN_RE.findall(str(template or "")))


def _check_braces_valid(text: str) -> set[str]:
    stripped_valid = _ANY_BRACE_RE.sub("", text)
    if "{" in stripped_valid or "}" in stripped_valid:
        raise ValueError("占位符花括号未闭合")
    names: set[str] = set()
    for m in _ANY_BRACE_RE.finditer(text):
        inner = m.group(1)
        if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", inner):
            raise ValueError(f"非法占位符 {{{inner}}}（仅支持字母数字下划线）")
        names.add(inner)
    return names


def validate_prompt_override(key: str, text: Any, default_entries: dict[str, Any]) -> str:
    """校验单条提示词覆写；返回空串表示恢复默认，非空为合法覆写文本。"""
    k = str(key or "").strip()
    entry = default_entries.get(k)
    if not isinstance(entry, dict):
        raise ValueError(f"未知提示词键：{k}")
    default_text = str(entry.get("text") or "")
    cleaned = str(text if text is not None else "").strip()
    if not cleaned or cleaned == default_text:
        return ""
    if _HTML_TAG_RE.search(cleaned):
        raise ValueError(f"{k} 禁止包含 HTML 标签")
    if cleaned.endswith("。"):
        raise ValueError(f"{k} 禁止以句号结尾")
    used = _check_braces_valid(cleaned)
    allowed = _extract_placeholders(default_text)
    unknown = used - allowed
    if unknown:
        raise ValueError(f"{k} 包含未知占位符：{', '.join(sorted(unknown))}")
    skeleton = _PLACEHOLDER_TOKEN_RE.sub("", cleaned)
    max_len = max(int(entry.get("max_len") or 32) + 24, 64)
    if len(skeleton) > max_len:
        raise ValueError(f"{k} 字数超限（{len(skeleton)} > {max_len}）")
    return cleaned


def _split_match_tokens(match_expr: str) -> list[str]:
    raw = str(match_expr or "").strip()
    if "&&" in raw:
        parts = [p.strip() for p in raw.split("&&")]
    else:
        parts = [raw] if raw else []
    return [p for p in parts if p]


def validate_custom_ibkr_rule(raw_rule: Any) -> dict[str, Any]:
    if not isinstance(raw_rule, dict):
        raise ValueError("翻译规则必须为对象")
    match_expr = str(raw_rule.get("match") or "").strip()
    tokens = _split_match_tokens(match_expr)
    if not tokens:
        raise ValueError("包含关键词不能为空")
    eff_len = sum(len(t.replace(" ", "")) for t in tokens)
    if eff_len < 4 or len(match_expr) > 160:
        raise ValueError("包含关键词有效长度须在 4~160 字符之间")
    zh = str(raw_rule.get("zh") or "").strip()
    if not zh:
        raise ValueError("中文译文不能为空")
    if len(zh) > 80:
        raise ValueError("中文译文不得超过 80 字")
    if _HTML_TAG_RE.search(zh):
        raise ValueError("中文译文禁止包含 HTML 标签")
    if zh.endswith("。"):
        raise ValueError("中文译文禁止以句号结尾")
    raw_code = raw_rule.get("code")
    code: int | None = None
    if raw_code not in (None, "", 0, "0"):
        try:
            c_int = int(raw_code)
        except (TypeError, ValueError) as exc:
            raise ValueError("错误码须为整数") from exc
        if c_int < 100 or c_int > 99999:
            raise ValueError("错误码须在 100~99999 之间")
        code = c_int
    kind = str(raw_rule.get("kind") or "other").strip() or "other"
    if kind not in KIND_WHITELIST:
        raise ValueError(f"不支持的错误分类：{kind}")
    rid = str(raw_rule.get("id") or "").strip() or f"r_{uuid.uuid4().hex[:8]}"
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", rid):
        raise ValueError("规则 ID 格式非法")
    return {
        "id": rid,
        "match": " && ".join(tokens),
        "code": code,
        "kind": kind,
        "zh": zh,
        "priority": bool(raw_rule.get("priority", False)),
        "enabled": bool(raw_rule.get("enabled", True)),
    }


def load_runtime_overrides(
    data_dir: Path | None,
    default_entries: dict[str, Any],
) -> tuple[MappingProxyType[str, str], tuple[dict[str, Any], ...]]:
    """按 data_dir + 文件 mtime_ns 热加载覆写快照（只读不可变，零跨实例污染）。"""
    if data_dir is None:
        return _empty_state()
    d = Path(data_dir).resolve()
    fp = d / OVERRIDE_FILENAME
    try:
        mtime_ns = fp.stat().st_mtime_ns if fp.is_file() else -1
    except OSError:
        mtime_ns = -1

    with _CACHE_LOCK:
        cached = _CACHE_BY_DIR.get(d)
        if cached is not None and cached[0] == mtime_ns:
            return cached[1], cached[2]

    if mtime_ns < 0:
        overrides_map, rules_tup = _empty_state()
    else:
        raw = read_json_safe(fp, {})
        ov_clean: dict[str, str] = {}
        rules_clean: list[dict[str, Any]] = []
        if isinstance(raw, dict):
            raw_ov = raw.get("prompt_overrides")
            if isinstance(raw_ov, dict):
                for k, v in raw_ov.items():
                    try:
                        val = validate_prompt_override(str(k), v, default_entries)
                        if val:
                            ov_clean[str(k)] = val
                    except ValueError:
                        continue
            raw_rules = raw.get("custom_ibkr_rules")
            if isinstance(raw_rules, list):
                for item in raw_rules[:MAX_CUSTOM_RULES]:
                    try:
                        rules_clean.append(validate_custom_ibkr_rule(item))
                    except ValueError:
                        continue
        overrides_map = MappingProxyType(ov_clean)
        rules_tup = tuple(rules_clean)

    with _CACHE_LOCK:
        _CACHE_BY_DIR[d] = (mtime_ns, overrides_map, rules_tup)
    return overrides_map, rules_tup


def _invalidate_cache(data_dir: Path) -> None:
    d = Path(data_dir).resolve()
    with _CACHE_LOCK:
        _CACHE_BY_DIR.pop(d, None)


def save_prompt_overrides(
    data_dir: Path,
    updates: dict[str, Any],
    default_entries: dict[str, Any],
) -> dict[str, Any]:
    if not isinstance(updates, dict) or not updates:
        raise ValueError("overrides 必须为非空对象")
    validated: dict[str, str] = {}
    for k, v in updates.items():
        validated[str(k).strip()] = validate_prompt_override(str(k), v, default_entries)

    def _updater(cur: Any) -> dict[str, Any]:
        doc = dict(cur) if isinstance(cur, dict) else {}
        ov = dict(doc.get("prompt_overrides") or {}) if isinstance(doc.get("prompt_overrides"), dict) else {}
        for k, val in validated.items():
            if val:
                ov[k] = val
            else:
                ov.pop(k, None)
        doc["prompt_overrides"] = ov
        if not isinstance(doc.get("custom_ibkr_rules"), list):
            doc["custom_ibkr_rules"] = []
        return doc

    out = atomic_update_json(override_path(data_dir), _updater, default={})
    _invalidate_cache(data_dir)
    return out


def reset_prompt_overrides(data_dir: Path, key: str = "") -> dict[str, Any]:
    target = str(key or "").strip()

    def _updater(cur: Any) -> dict[str, Any]:
        doc = dict(cur) if isinstance(cur, dict) else {}
        ov = dict(doc.get("prompt_overrides") or {}) if isinstance(doc.get("prompt_overrides"), dict) else {}
        if target:
            ov.pop(target, None)
        else:
            ov = {}
        doc["prompt_overrides"] = ov
        if not isinstance(doc.get("custom_ibkr_rules"), list):
            doc["custom_ibkr_rules"] = []
        return doc

    out = atomic_update_json(override_path(data_dir), _updater, default={})
    _invalidate_cache(data_dir)
    return out


def rule_matches_text(rule: dict[str, Any], code: int | None, text: str) -> bool:
    if not rule.get("enabled", True):
        return False
    want_code = rule.get("code")
    if want_code is not None and int(want_code) > 0:
        if code is None or int(code) != int(want_code):
            return False
    low = str(text or "").lower()
    tokens = _split_match_tokens(str(rule.get("match") or ""))
    if not tokens:
        return False
    return all(tok.lower() in low for tok in tokens)


def upsert_custom_ibkr_rule(data_dir: Path, raw_rule: dict[str, Any]) -> dict[str, Any]:
    rule = validate_custom_ibkr_rule(raw_rule)

    def _updater(cur: Any) -> dict[str, Any]:
        doc = dict(cur) if isinstance(cur, dict) else {}
        if not isinstance(doc.get("prompt_overrides"), dict):
            doc["prompt_overrides"] = {}
        rules = list(doc.get("custom_ibkr_rules") or []) if isinstance(doc.get("custom_ibkr_rules"), list) else []
        replaced = False
        for i, existing in enumerate(rules):
            if isinstance(existing, dict) and str(existing.get("id") or "") == rule["id"]:
                rules[i] = rule
                replaced = True
                break
        if not replaced:
            if len(rules) >= MAX_CUSTOM_RULES:
                raise ValueError(f"自定义规则已达上限（{MAX_CUSTOM_RULES} 条）")
            rules.insert(0, rule)
        doc["custom_ibkr_rules"] = rules
        return doc

    out = atomic_update_json(override_path(data_dir), _updater, default={})
    _invalidate_cache(data_dir)
    # 自动清理收件箱中已被新规则覆盖的样本
    d = Path(data_dir).resolve()
    with _INBOX_LOCK:
        bucket = _INBOX_BY_DIR.get(d)
        if bucket:
            _INBOX_BY_DIR[d] = [
                item for item in bucket if not rule_matches_text(rule, item.get("code"), str(item.get("sample") or ""))
            ]
    return out


def delete_custom_ibkr_rule(data_dir: Path, rule_id: str) -> dict[str, Any]:
    rid = str(rule_id or "").strip()
    if not rid:
        raise ValueError("缺少规则 ID")

    def _updater(cur: Any) -> dict[str, Any]:
        doc = dict(cur) if isinstance(cur, dict) else {}
        if not isinstance(doc.get("prompt_overrides"), dict):
            doc["prompt_overrides"] = {}
        rules = list(doc.get("custom_ibkr_rules") or []) if isinstance(doc.get("custom_ibkr_rules"), list) else []
        doc["custom_ibkr_rules"] = [r for r in rules if not (isinstance(r, dict) and str(r.get("id") or "") == rid)]
        return doc

    out = atomic_update_json(override_path(data_dir), _updater, default={})
    _invalidate_cache(data_dir)
    return out


def sanitize_ibkr_sample(raw: str) -> str:
    txt = _WS_RE.sub(" ", str(raw or "")).strip()
    txt = _ACCT_RE.sub("[ACCT]", txt)
    txt = _EMAIL_RE.sub("[EMAIL]", txt)
    txt = _LONG_NUM_RE.sub("#", txt)
    return txt[:260]


def record_untranslated(data_dir: Path | None, code: int | None, raw_body: str) -> None:
    if data_dir is None:
        return
    sample = sanitize_ibkr_sample(raw_body)
    if not sample or not re.search(r"[A-Za-z]{3,}", sample):
        return
    d = Path(data_dir).resolve()
    now_iso = datetime.fromtimestamp(time.time(), tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    with _INBOX_LOCK:
        bucket = _INBOX_BY_DIR.setdefault(d, [])
        for idx, item in enumerate(bucket):
            if item.get("code") == code and item.get("sample") == sample:
                item["count"] = int(item.get("count") or 1) + 1
                item["last_seen"] = now_iso
                bucket.insert(0, bucket.pop(idx))
                return
        bucket.insert(0, {"code": code, "sample": sample, "count": 1, "last_seen": now_iso})
        if len(bucket) > MAX_INBOX_ITEMS:
            del bucket[MAX_INBOX_ITEMS:]


def list_untranslated(data_dir: Path | None) -> list[dict[str, Any]]:
    if data_dir is None:
        return []
    d = Path(data_dir).resolve()
    with _INBOX_LOCK:
        return [dict(item) for item in _INBOX_BY_DIR.get(d, [])]


def clear_untranslated(data_dir: Path | None, sample: str = "") -> list[dict[str, Any]]:
    if data_dir is None:
        return []
    d = Path(data_dir).resolve()
    target = str(sample or "").strip()
    with _INBOX_LOCK:
        if not target:
            _INBOX_BY_DIR.pop(d, None)
            return []
        bucket = [item for item in _INBOX_BY_DIR.get(d, []) if str(item.get("sample") or "") != target]
        _INBOX_BY_DIR[d] = bucket
        return [dict(item) for item in bucket]
