"""网格第 1 步的回测实验：前段选参数，后段只验证一次。

用法：python -m ibkr_engine.grid.experiment --out 报告.md

切分日期、参数范围、选参办法和通过标准都在看到结果之前写死在这里。
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from datetime import date
from pathlib import Path

from ibkr_engine.grid.backtest import (
    Config,
    Costs,
    daily_edge,
    noisy_truth,
    past_range,
    run,
    summary,
    t_stat,
    to_daily,
)
from ibkr_engine.grid.bars_store import DEFAULT_DB, BarStore
from ibkr_engine.grid.strategy import GridParams

SYMBOLS = ("TSLA", "NVDA", "AMD", "PLTR", "COIN")
TUNE = (date(2024, 12, 26), date(2026, 2, 27))
VALIDATE = (date(2026, 3, 2), date(2026, 12, 21))
CAPITAL = 50_000.0

LEVELS = (5, 10, 20)
WIDTHS = (0.75, 1.0, 1.5)
MODES = ("immediate", "below_only", "lower_half")
CLOSES = (True, False)
DEFAULT = (10, 1.0, "lower_half", True)
ERRORS = (0.0, 0.1, 0.25, 0.5)

# 通过标准（验证段，五只合计）：扣成本后总收益为正；相对同等仓位的超额为正且 t > 2；
# 至少三只股票各自的超额为正。三条都满足才值得往下做自动下单。
MIN_T = 2.0
MIN_SYMBOLS = 3

Combo = tuple[int, float, str, bool]


def config(combo: Combo, capital: float = CAPITAL, costs: Costs | None = None) -> Config:
    levels, _width, mode, flat = combo
    return Config(GridParams(levels=levels, start_mode=mode), capital, flat, costs or Costs())


def _job(args: tuple) -> dict:
    db, symbol, combo, span, source, capital, costs = args
    store = BarStore(db)
    days = store.load(symbol, None, span[1])
    store.close()
    cfg = config(combo, capital, costs)
    if source is None:
        bounds = past_range(mult=combo[1])
    else:
        bounds = noisy_truth(to_daily(days), source)
    res = run(days, bounds, cfg, trade_from=span[0])
    out = summary(res, days, cfg)
    out["edge_daily"] = daily_edge(res, days, cfg)[0]
    return out


def pooled(rows: list[dict]) -> dict:
    """五只各占一份本金，合并成一个组合。"""
    n = len(rows)
    keys = ("return", "buy_hold", "same_exposure", "edge", "fees", "avg_exposure")
    out = {k: sum(r[k] for r in rows) / n for k in keys}
    daily = [sum(xs) / n for xs in zip(*(r["edge_daily"] for r in rows), strict=True)]
    out["edge_t"] = t_stat(daily)
    out["round_trips"] = sum(r["round_trips"] for r in rows)
    out["worst_drawdown"] = max(r["max_drawdown"] for r in rows)
    out["positive"] = sum(r["edge"] > 0 for r in rows)
    return out


def verdict(p: dict) -> bool:
    return p["return"] > 0 and p["edge"] > 0 and p["edge_t"] > MIN_T and p["positive"] >= MIN_SYMBOLS


def label(c: Combo) -> str:
    mode = {"immediate": "立即建底仓", "below_only": "只挂下方", "lower_half": "下半区才启动"}[c[2]]
    return f"{c[0]} 格 / 宽度 {c[1]} 倍 / {mode} / {'收盘清仓' if c[3] else '留过夜'}"


def pct(x: float) -> str:
    return f"{x * 100:+.1f}%"


def table(rows: list[tuple[str, dict]], head: str) -> str:
    out = [
        f"| {head} | 总收益 | 一直满仓持有 | 同等仓位对照 | 网格超额 | t 值 | 费用 | 平均仓位 | 最大回撤 | 来回次数 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, r in rows:
        dd = r.get("worst_drawdown", r.get("max_drawdown", 0.0))
        out.append(
            f"| {name} | {pct(r['return'])} | {pct(r['buy_hold'])} | {pct(r['same_exposure'])} | {pct(r['edge'])} "
            f"| {r['edge_t']:.2f} | {r['fees'] * 100:.1f}% | {r['avg_exposure'] * 100:.0f}% | {dd * 100:.1f}% | {r['round_trips']} |"
        )
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="网格回测实验")
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)

    combos: list[Combo] = list(itertools.product(LEVELS, WIDTHS, MODES, CLOSES))
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool:

        def evaluate(cs, span, source=None, capital=CAPITAL, costs=None) -> list[list[dict]]:
            jobs = [(args.db, s, c, span, source, capital, costs) for c in cs for s in SYMBOLS]
            flat = list(pool.map(_job, jobs, chunksize=2))
            n = len(SYMBOLS)
            return [flat[i : i + n] for i in range(0, len(flat), n)]

        tune = dict(zip(combos, map(pooled, evaluate(combos, TUNE))))
        ranked = sorted(combos, key=lambda c: tune[c]["edge"], reverse=True)
        best = ranked[0]

        names = [best] + ([DEFAULT] if DEFAULT != best else [])
        val_rows = dict(zip(names, evaluate(names, VALIDATE)))
        val = {c: pooled(rows) for c, rows in val_rows.items()}

        ideal = [(e, pooled(evaluate([best], VALIDATE, source=e)[0])) for e in ERRORS]
        free = replace(Costs(), market_slippage_bps=0.0, sell_fee_bps=0.0)
        no_slip = pooled(evaluate([best], VALIDATE, costs=free)[0])
        big = pooled(evaluate([best], VALIDATE, capital=CAPITAL * 5)[0])

    passed = verdict(val[best])
    md = [
        "# 网格第 1 步回测结果",
        "",
        f"股票：{', '.join(SYMBOLS)}；每只本金 {CAPITAL:,.0f} 美元，不融资，不复利。",
        f"调参段 {TUNE[0]} 至 {TUNE[1]}，验证段 {VALIDATE[0]} 至 {VALIDATE[1]}。",
        "收益已扣佣金（每股 0.005 美元，最低 1 美元）、卖出监管费近似值，市价动作另计 0.02% 滑点。",
        "",
        f"**结论：{'通过' if passed else '没有通过'}事先定下的标准**"
        f"（验证段总收益为正、超额为正且 t > {MIN_T:g}、至少 {MIN_SYMBOLS} 只股票超额为正）。",
        "",
        "「同等仓位对照」指全程保持和网格一样的平均仓位；「网格超额」是减掉它之后剩下的部分。",
        "",
        "## 验证段（没有参与选参数）",
        "",
        table([(label(c) + ("（选中）" if c == best else "（默认）"), val[c]) for c in names], "五只合计"),
        "",
        "### 选中参数，逐只股票",
        "",
        table(list(zip(SYMBOLS, val_rows[best])), "股票"),
        "",
        "## 调参段：最好的 5 组和最差的 3 组",
        "",
        f"共 {len(combos)} 组，其中 {sum(tune[c]['edge'] > 0 for c in combos)} 组超额为正。",
        "",
        table([(label(c), tune[c]) for c in ranked[:5] + ranked[-3:]], "参数"),
        "",
        "## 如果能猜准当天高低点（用到了当天真实数据，不是可实现的收益）",
        "",
        table([(f"误差 ±{int(e * 100)}% 日波幅", r) for e, r in ideal], "预测误差（验证段）"),
        "",
        "## 成本敏感度（验证段，选中参数）",
        "",
        table([("基准", val[best]), ("去掉滑点和监管费", no_slip), ("本金 5 倍（摊薄最低佣金）", big)], "情形"),
        "",
    ]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(md), encoding="utf-8")
    raw = {"best": best, "passed": passed, "tune": [[c, tune[c]] for c in ranked], "validate": [[c, val[c]] for c in names]}
    args.out.with_suffix(".json").write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(md[:14]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
