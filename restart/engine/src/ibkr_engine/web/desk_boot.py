"""新面板列表的启动数据。只带代码、名称、分组，不带说明文字。

脚本名单和手动加入合并。手动那份不在 stock_picks.json 里。
"""

from __future__ import annotations

from typing import Any

from ibkr_engine.company_names import short_company_name


def desk_boot(
    picks: dict[str, Any] | None,
    manual: list[dict[str, Any]] | None = None,
    catalog: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    picks = picks or {}
    rows: list[dict[str, Any]] = []
    groups: list[str] = []
    watch: list[str] = []
    ok = bool(picks.get("ok"))
    if ok:
        rows, groups, watch = _from_picks(picks)
    manual_watch: list[str] = []
    if manual:
        rows, groups, watch, manual_watch = _apply_manual(rows, groups, watch, manual)
        if rows or watch:
            ok = True
    payload: dict[str, Any] = {"ok": ok, "rows": rows, "groups": groups, "watch": watch}
    if manual_watch:
        payload["manual_watch"] = manual_watch
    if catalog:
        payload["catalog"] = list(catalog)
    return payload


def _from_picks(picks: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    rows = []
    for row in picks.get("rows") or []:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("symbol") or "").strip()
        if not symbol:
            continue
        raw_full = str(row.get("display_name") or row.get("name") or symbol).strip()
        name = short_company_name(
            symbol=symbol,
            zh=str(row.get("name_zh") or "").strip(),
            en=str(row.get("name_en") or "").strip(),
            raw=raw_full,
        )
        rows.append(
            {
                "symbol": symbol,
                "name": name or symbol,
                "group": str(row.get("group") or "").strip(),
            }
        )
    groups = []
    seen = set()
    for group in picks.get("groups") or []:
        if not isinstance(group, dict):
            continue
        name = str(group.get("bucket") or "").strip()
        if name and name not in seen:
            seen.add(name)
            groups.append(name)
    watch = []
    for row in picks.get("watchlist") or []:
        if isinstance(row, dict):
            symbol = str(row.get("symbol") or "").strip()
            if symbol:
                watch.append(symbol)
    return rows, groups, watch


def _apply_manual(
    rows: list[dict[str, Any]],
    groups: list[str],
    watch: list[str],
    members: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str], list[str], list[str]]:
    by: dict[str, dict[str, Any]] = {}
    ordered: list[dict[str, Any]] = []
    for row in rows:
        symbol = str(row.get("symbol") or "")
        if not symbol or symbol in by:
            continue
        by[symbol] = row
        ordered.append(row)
    group_names = list(groups)
    seen_groups = set(group_names)
    watch_out = list(watch)
    watch_seen = set(watch_out)
    manual_watch: list[str] = []
    manual_seen: set[str] = set()
    for item in members:
        if not isinstance(item, dict):
            continue
        symbol = str(item.get("symbol") or "").strip()
        group = str(item.get("group") or "").strip()
        name = str(item.get("name") or "").strip() or symbol
        if not symbol or not group:
            continue
        if group == "关注":
            if symbol not in watch_seen:
                watch_out.append(symbol)
                watch_seen.add(symbol)
            if symbol not in manual_seen:
                manual_watch.append(symbol)
                manual_seen.add(symbol)
            _ensure_row(ordered, by, symbol, name, "")
            continue
        if group == "全部":
            _ensure_row(ordered, by, symbol, name, "")
            continue
        if symbol not in by:
            _ensure_row(ordered, by, symbol, name, group)
        else:
            row = by[symbol]
            if row.get("group") != group:
                extra = list(row.get("extra") or [])
                if group not in extra:
                    extra.append(group)
                    row["extra"] = extra
        if group not in seen_groups:
            seen_groups.add(group)
            group_names.append(group)
    return ordered, group_names, watch_out, manual_watch


def _ensure_row(
    ordered: list[dict[str, Any]],
    by: dict[str, dict[str, Any]],
    symbol: str,
    name: str,
    group: str,
) -> None:
    if symbol in by:
        return
    row = {"symbol": symbol, "name": name or symbol, "group": group}
    by[symbol] = row
    ordered.append(row)
