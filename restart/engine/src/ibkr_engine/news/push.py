"""把重要新闻收成可推送的短文，并写到数据目录 ``news_push.json``。

例程以后读这个文件即可。本模块不调用 Grok Bot，不往 ``claude/reports`` 推，也不报单。
短文里只有立场、名单类别、代码、标题、一句结论和原文链接。
"""

from __future__ import annotations

import json
import os
from pathlib import Path

_BUCKET_ZH = (("position", "持仓"), ("watch", "关注"), ("pick", "选股"))


def format_news_push(items: list[dict], *, fetched_at: str = "") -> dict:
    important = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        analysis = item.get("analysis") or {}
        if not isinstance(analysis, dict) or not analysis.get("important"):
            continue
        important.append(item)
    lines: list[str] = []
    if important:
        lines.append(f"新闻 · {len(important)} 条重要")
    for item in important:
        analysis = item.get("analysis") or {}
        buckets = item.get("buckets") or []
        marks = [label for key, label in _BUCKET_ZH if key in buckets]
        symbols = " ".join(str(sym) for sym in (analysis.get("symbols") or []) if sym)
        head = " · ".join(
            part
            for part in (
                str(analysis.get("stance_zh") or ""),
                " ".join(marks),
                symbols,
                str(item.get("title_zh") or item.get("title") or ""),
            )
            if part
        )
        lines.append(head)
        conclusion = str(analysis.get("conclusion") or "").strip()
        if conclusion:
            lines.append(conclusion)
        url = str(item.get("url") or "").strip()
        if url.startswith(("http://", "https://")):
            lines.append(url)
        lines.append("")
    return {
        "ok": True,
        "event": "news_analysis",
        "fetched_at": fetched_at,
        "text": "\n".join(lines).strip(),
        "count": len(important),
        "items": important,
    }


def push_cache_path(data_dir: Path | str) -> Path:
    return Path(data_dir) / "news_push.json"


def read_news_push_cache(data_dir: Path | str) -> dict:
    """读已经写好的 ``news_push.json``。

    不拉取 Finnhub、SEC、RSS，不调用 Grok Bot，也不把短文交出去。
    字段与 ``format_news_push`` 写入的那一份相同。文件不存在时 ``cached`` 为 False，
    ``items`` 为空，``ok`` 仍为 True：命令成功了，只是还没有生成过短文。
    文件坏了时 ``ok`` 为 False。
    """
    path = push_cache_path(data_dir)
    empty = {
        "ok": True,
        "event": "news_analysis",
        "fetched_at": "",
        "text": "",
        "count": 0,
        "items": [],
        "cached": False,
    }
    if not path.is_file():
        return dict(empty)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return {**empty, "ok": False, "error": "news_push.json 读不了", "cached": False}
    if not isinstance(raw, dict):
        return {**empty, "ok": False, "error": "news_push.json 格式不对", "cached": False}
    items_raw = raw.get("items")
    items = [item for item in items_raw if isinstance(item, dict)] if isinstance(items_raw, list) else []
    try:
        count = int(raw.get("count"))
    except (TypeError, ValueError):
        count = len(items)
    out = {
        "ok": bool(raw.get("ok", True)),
        "event": str(raw.get("event") or "news_analysis"),
        "fetched_at": str(raw.get("fetched_at") or ""),
        "text": str(raw.get("text") or ""),
        "count": count,
        "items": items,
        "cached": True,
    }
    error = raw.get("error")
    if error:
        out["error"] = str(error)
    return out


def write_news_push_cache(data_dir: Path | str, payload: dict) -> Path | None:
    """原子写入。目录不可写时返回 None，不抛给页面。"""
    path = push_cache_path(data_dir)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(payload, ensure_ascii=False, indent=2)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(raw + "\n", encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        return None
    return path
