#!/usr/bin/env python3
"""美股常规交易时段（RTH）无损刷新现有 stock_picks.json 真实买卖点差。

与 run_picks.py（仅输出 30 只规则名单）不同，本脚本原地保留 stock_picks.json 中全部
既有标的、分组（含银行、黄金 11 只、AI 电力基建 19 只等手工组）与顺序，仅在美股常规
时段（美东周一至周五 09:30–16:00）采样真实 Bid/Ask 买卖点差并更新 spread_pct 与
spread_source / spread_status，绝不在非开盘时段写入伪造点差。
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
DEFAULT_PICKS = HERE.parents[1] / "engine" / "config" / "stock_picks.json"


def apply_live_spreads(
    picks_doc: dict[str, Any],
    quotes_doc: dict[str, Any],
    *,
    now_hkt: dt.datetime | None = None,
) -> tuple[dict[str, Any], int, int]:
    """将盘中采样 quotes_doc 无损合并到现有 stock_picks.json 结构中，返回 (新文档, 更新数, 总数)。"""
    updated_doc = json.loads(json.dumps(picks_doc, ensure_ascii=False))
    quotes = quotes_doc.get("quotes") if isinstance(quotes_doc, dict) else {}
    if not isinstance(quotes, dict):
        quotes = {}
    session_date = str(quotes_doc.get("session_date") or "").strip()
    samples = int(quotes_doc.get("samples") or 3)
    src_label = f"盘中报价（{session_date} 美东，{samples} 次取中间值）" if session_date else "盘中真实报价"

    updated_cnt = 0
    total_cnt = 0
    for section in ("stocks", "watchlist"):
        rows = updated_doc.get(section)
        if not isinstance(rows, list):
            continue
        for item in rows:
            if not isinstance(item, dict):
                continue
            sym = str(item.get("symbol") or "").strip().upper()
            if not sym:
                continue
            total_cnt += 1
            q = quotes.get(sym) or quotes.get(sym.replace(".", "-"))
            if not isinstance(q, dict):
                continue
            sp = q.get("spread_pct")
            try:
                sp_f = float(sp)
            except (TypeError, ValueError):
                continue
            if sp_f < 0 or sp_f > 5.0:
                continue
            item["spread_pct"] = round(sp_f, 4)
            item["spread_source"] = src_label
            updated_cnt += 1

    if updated_cnt > 0:
        hkt = dt.timezone(dt.timedelta(hours=8))
        stamp = (now_hkt or dt.datetime.now(hkt)).astimezone(hkt).replace(microsecond=0).isoformat()
        updated_doc["generated_at"] = stamp
        if session_date:
            updated_doc["data_as_of"] = session_date
        updated_doc["spread_status"] = (
            f"点差为盘中真实报价（{session_date}，覆盖 {updated_cnt}/{total_cnt} 只）"
            if session_date
            else f"点差为盘中真实报价（覆盖 {updated_cnt}/{total_cnt} 只）"
        )
    return updated_doc, updated_cnt, total_cnt


def refresh_file(
    picks_path: Path = DEFAULT_PICKS,
    *,
    samples: int = 3,
    interval_s: int = 600,
    market_open_fn: Callable[[], bool] | None = None,
    sampler_fn: Callable[..., dict[str, Any]] | None = None,
) -> int:
    """在美股常规交易时段采集真实买卖点差并无损写回 picks_path。"""
    sys.path.insert(0, str(HERE))
    import run_picks  # noqa: PLC0415

    is_open = market_open_fn or run_picks.us_market_open
    if not is_open():
        print("现在不是美股常规交易时段（美东周一至周五 09:30–16:00），跳过点差刷新。")
        return 2

    doc = json.loads(picks_path.read_text(encoding="utf-8"))
    syms: list[str] = []
    for section in ("stocks", "watchlist"):
        for item in doc.get(section) or []:
            if isinstance(item, dict) and item.get("symbol"):
                s = run_picks.yf_sym(str(item["symbol"]).strip().upper())
                if s not in syms:
                    syms.append(s)

    sampler = sampler_fn or run_picks.sample_quotes
    qdoc = sampler(syms, samples=samples, interval_s=interval_s)
    states = qdoc.get("market_states") or []
    if states and "REGULAR" not in states:
        print("当前报价状态非 REGULAR，放弃写回：", states)
        return 2

    merged, updated_cnt, total_cnt = apply_live_spreads(doc, qdoc)
    if updated_cnt == 0:
        print("未采集到有效盘中买卖点差，保留原文件不变。")
        return 1

    tmp_path = picks_path.with_suffix(".json.refresh.tmp")
    tmp_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(picks_path)
    print(f"已无损刷新盘中真实点差：{updated_cnt}/{total_cnt} 只 -> {picks_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(refresh_file())
