"""助手只读：新闻短文、合并关注、缓存日 K。

三条都不改存储，不报单，不发 Grok Bot，也不为了应答去拉 Finnhub / SEC / RSS / Yahoo / 历史 K 线。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ibkr_engine.ib.detail_feed import cache_dir_for, read_cached_daily_bars
from ibkr_engine.news.push import read_news_push_cache
from ibkr_engine.stock_detail import normalize_symbol

# 面板「关注」是 #follow，文件 watchlist_panel.json。
# 选股页「峰哥关注」是 #watch，在 stock_picks.json 顶层 watchlist，不在 stocks 主表里。
SOURCE_FOLLOW = "follow"
SOURCE_WATCH = "watch"

MERGE_RULE = (
    "按 symbol + sec_type 去重（sec_type 即 secType；缺省视为 STK；"
    "代码经同一套规范化，BRK.B 与 BRK B 是同一键）。"
    "同一键只留一行。sources 标来源：follow 是面板关注 watchlist_panel.json（#follow），"
    "watch 是选股页峰哥关注 stock_picks.json 的顶层 watchlist（#watch）。"
    "选股主表 stocks 不并入。"
    "两处都有时 sources 为 [follow, watch]；con_id、long_name、primary_exchange、added_at、order 用面板那条"
    "（写入时经过 Gateway 核对）；name、name_zh、watch_note、in_main_list 用峰哥关注栏，没有再退回面板 long_name。"
    "顺序是面板手工序在前，只出现在峰哥关注的行按文件顺序接在后面。"
    "本命令只读，不删除、不改写这两份文件。"
    "面板文件里非 STK 的行仍由面板名单自己丢弃，这里不把它们加回来。"
)

NEWS_NOTE_HIT = "这是引擎已经写入的新闻短文，不是本次重新拉取。本命令不发 Grok Bot。"
NEWS_NOTE_MISS = (
    "还没有已生成的新闻短文。本命令只读 news_push.json，不拉取 Finnhub、SEC、RSS，也不发 Grok Bot。"
)


def news_command(data_dir: Path | str) -> dict[str, Any]:
    """返回 ``format_news_push`` 已经写入的短文。忽略 refresh，避免例程再打一遍新闻源。"""
    body = read_news_push_cache(data_dir)
    body["cmd"] = "news"
    body["source"] = "news_push.json"
    body["refreshed"] = False
    if body.get("cached"):
        body["note"] = NEWS_NOTE_HIT
    elif body.get("ok"):
        body["note"] = NEWS_NOTE_MISS
    else:
        body["note"] = "news_push.json 无法读取。本命令不拉取新闻源，也不发 Grok Bot。"
    return body


def watchlist_command(engine) -> dict[str, Any]:
    panel_items = list(engine.watchlist.items())
    return combined_watchlist(
        panel_items=panel_items,
        panel_path=engine.cfg.watchlist_panel_path,
        picks_path=engine.cfg.stock_picks_path,
    )


def hist_command(data_dir: Path | str, payload: dict | None) -> dict[str, Any]:
    body = payload or {}
    found = read_cached_daily_bars(
        cache_dir_for(data_dir),
        str(body.get("symbol") or ""),
        start=str(body.get("start") or ""),
        end=str(body.get("end") or ""),
    )
    found["cmd"] = "hist"
    return found


def combined_watchlist(
    *,
    panel_items: list[dict],
    panel_path: Path,
    picks_path: Path,
) -> dict[str, Any]:
    follow_ok, follow_error = _panel_file_ok(panel_path)
    pick_rows, watch_error = _picks_watch_rows(picks_path)
    items = merge_watch_rows(panel_items if follow_ok else [], pick_rows)
    return {
        "ok": True,
        "cmd": "watchlist",
        "merge_rule": MERGE_RULE,
        "items": items,
        "count": len(items),
        "counts": {
            "follow": sum(1 for row in items if SOURCE_FOLLOW in row["sources"]),
            "watch": sum(1 for row in items if SOURCE_WATCH in row["sources"]),
            "merged": len(items),
        },
        "follow_ok": follow_ok,
        "watch_ok": watch_error == "",
        "follow_error": follow_error,
        "watch_error": watch_error,
        "storage": {
            "follow": "watchlist_panel.json",
            "watch": "stock_picks.json",
            "unchanged": True,
        },
    }


def merge_watch_rows(panel_items: list[dict], pick_rows: list[dict]) -> list[dict[str, Any]]:
    """按 (symbol, sec_type) 合并。描述字段先到先得，sources 取并集。"""
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    order: list[tuple[str, str]] = []

    def row_for(symbol: str, sec_type: str) -> dict[str, Any]:
        key = (symbol, sec_type)
        if key not in merged:
            order.append(key)
            merged[key] = {
                "symbol": symbol,
                "sec_type": sec_type,
                "sources": [],
                "con_id": 0,
                "name": "",
                "name_zh": "",
                "long_name": "",
                "primary_exchange": "",
                "watch_note": "",
                "in_main_list": "",
                "added_at": "",
                "order": None,
            }
        return merged[key]

    for item in panel_items or []:
        if not isinstance(item, dict):
            continue
        symbol = normalize_symbol(item.get("symbol"))
        if not symbol:
            continue
        sec_type = _sec_type(item)
        row = row_for(symbol, sec_type)
        _tag(row, SOURCE_FOLLOW)
        _fill_panel(row, item)

    for item in pick_rows or []:
        if not isinstance(item, dict):
            continue
        symbol = normalize_symbol(item.get("symbol"))
        if not symbol:
            continue
        sec_type = _sec_type(item)
        row = row_for(symbol, sec_type)
        _tag(row, SOURCE_WATCH)
        _fill_text(row, "name", item.get("name"))
        _fill_text(row, "name_zh", item.get("name_zh"))
        _fill_text(row, "watch_note", item.get("watch_note"))
        _fill_text(row, "in_main_list", item.get("in_main_list"))
        _fill_con_id(row, item.get("con_id"))

    out = []
    for key in order:
        row = merged[key]
        if not row["name"] and row["long_name"]:
            row["name"] = row["long_name"]
        out.append(row)
    return out


def _sec_type(item: dict) -> str:
    text = str(item.get("sec_type") or item.get("secType") or "STK").strip().upper()
    return text or "STK"


def _tag(row: dict, source: str) -> None:
    if source not in row["sources"]:
        row["sources"].append(source)


def _fill_text(row: dict, key: str, value: Any) -> None:
    if row.get(key):
        return
    text = str(value or "").strip()
    if text:
        row[key] = text


def _fill_con_id(row: dict, value: Any) -> None:
    if int(row.get("con_id") or 0) > 0:
        return
    try:
        con_id = int(value or 0)
    except (TypeError, ValueError):
        return
    if con_id > 0:
        row["con_id"] = con_id


def _fill_panel(row: dict, item: dict) -> None:
    _fill_con_id(row, item.get("con_id"))
    _fill_text(row, "long_name", item.get("long_name"))
    _fill_text(row, "primary_exchange", item.get("primary_exchange"))
    _fill_text(row, "added_at", item.get("added_at"))
    if row.get("order") is None and item.get("order") is not None:
        try:
            row["order"] = int(item.get("order"))
        except (TypeError, ValueError):
            pass


def _panel_file_ok(path: Path) -> tuple[bool, str]:
    file = Path(path)
    if not file.is_file():
        return True, ""
    try:
        raw = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return False, "watchlist_panel.json 读不了，面板关注按空名单"
    if not isinstance(raw, dict):
        return False, "watchlist_panel.json 读不了，面板关注按空名单"
    return True, ""


def _picks_watch_rows(path: Path) -> tuple[list[dict], str]:
    file = Path(path)
    if not file.is_file():
        return [], "选股文件不存在，峰哥关注按空名单"
    try:
        raw = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return [], "选股数据读不了，峰哥关注按空名单"
    if not isinstance(raw, dict):
        return [], "选股数据读不了，峰哥关注按空名单"
    rows = raw.get("watchlist")
    if rows is None:
        return [], ""
    if not isinstance(rows, list):
        return [], "选股数据读不了，峰哥关注按空名单"
    return [item for item in rows if isinstance(item, dict)], ""
