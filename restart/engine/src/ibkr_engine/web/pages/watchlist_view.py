"""关注页表格。服务端首屏和测试都读这段 HTML。实时刷新在 watchlist.js。"""

from __future__ import annotations

from html import escape
from typing import Any

from ibkr_engine.watchlist_panel import MAX_SYMBOLS


def esc(value: Any) -> str:
    return escape("" if value is None else str(value), quote=True)


def watch_star_html(symbol: Any, *, on: bool) -> str:
    sym = str(symbol or "").strip().upper()
    if not sym:
        return ""
    mark = "★" if on else "☆"
    cls = "watch-star is-on" if on else "watch-star"
    label = "取消关注" if on else "加入关注"
    pressed = "true" if on else "false"
    return (
        f'<button type="button" class="{cls}" data-watch-star="{esc(sym)}" '
        f'aria-pressed="{pressed}" aria-label="{esc(label)} {esc(sym)}" title="{esc(label)}">{mark}</button>'
    )


def render_watchlist_table(block: dict | None) -> str:
    block = block or {}
    rows = list(block.get("rows") or [])
    head = (
        "<th>代码</th><th>名称</th><th class=\"num\">最新价</th>"
        "<th class=\"num\">涨跌额</th><th class=\"num\">涨跌幅</th>"
        "<th>来源/时段</th><th>操作</th>"
    )
    if not rows:
        body = '<tr class="empty-row"><td colspan="7" class="muted">还没有关注</td></tr>'
    else:
        body = "".join(_row(row) for row in rows)
    count = int(block.get("count") or len(rows))
    return (
        f'<table class="list-table watchlist-table" id="watchlist-table" data-count="{count}" data-limit="{MAX_SYMBOLS}">'
        f"<thead><tr>{head}</tr></thead><tbody id=\"watchlist-body\">{body}</tbody></table>"
    )


def _row(row: dict) -> str:
    symbol = str(row.get("symbol") or "")
    name = str(row.get("name") or "") or "—"
    stale = " stale" if row.get("stale") else ""
    last = (
        f'<td class="num mono quote-last{stale}" data-k="last">'
        f'{esc(row.get("last_text") or "—")}</td>'
    )
    change = (
        f'<td class="num mono {esc(row.get("change_css") or "")}{stale}" data-k="change">'
        f'{esc(row.get("change_text") or "—")}</td>'
    )
    pct = (
        f'<td class="num mono {esc(row.get("change_pct_css") or "")}{stale}" data-k="change_pct">'
        f'{esc(row.get("change_pct_text") or "—")}</td>'
    )
    actions = (
        f'{watch_star_html(symbol, on=True)}'
        f'<button type="button" class="btn watchlist-more" data-watch-menu="{esc(symbol)}" '
        f'aria-label="菜单 {esc(symbol)}">⋯</button>'
    )
    return (
        f'<tr class="watchlist-row" data-symbol="{esc(symbol)}" draggable="true">'
        f'<td class="mono">{esc(symbol)}</td>'
        f'<td title="{esc(name)}">{esc(name)}</td>'
        f"{last}{change}{pct}"
        f'<td class="quote-source" data-k="source">{esc(row.get("quote_label") or "—")}</td>'
        f'<td class="watchlist-actions">{actions}</td>'
        "</tr>"
    )
