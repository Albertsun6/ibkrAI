"""把已经取到的数字写成报告。不访问网络，不写买卖指令。"""

from __future__ import annotations

import copy
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from routines.spcx_open_monitor.bars import Bar
from scripts.update_last_run import apply_update

from routines.holdings_daily.stats import range_stats

ET = ZoneInfo("America/New_York")
HKT = ZoneInfo("Asia/Hong_Kong")
RANGE_TASK = "intraday_range"
NEWS_TASK = "intraday_news"
LAST_RUN_PATH = "state/last_run.json"


def session_date(now: datetime):
    """最近一个已经收盘的美股工作日。16:05 ET 之后才算当天收盘。"""
    local = now.astimezone(ET)
    day = local.date()
    close = local.replace(hour=16, minute=5, second=0, microsecond=0)
    if local < close:
        day = day - timedelta(days=1)
    while day.weekday() >= 5:
        day = day - timedelta(days=1)
    return day


def report_folder_date(now: datetime):
    """香港时间中午以前用香港日期做目录。

    05:00 HKT 这一档跨过了美东日期，旧例程把稿放在香港那天的目录里。
    用美东日期会盖住前一天已经写在同一个美东日期目录下的稿。
    """
    hkt = now.astimezone(HKT)
    if hkt.hour < 12:
        return hkt.date()
    return session_date(now)


def _fmt(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "—"
    return f"{value:,.{digits}f}"


def _pct(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value * 100:.2f}%"


def _status(hard: bool, missing: list[str]) -> str:
    if hard:
        return "failed"
    if missing:
        return "failed_partial"
    return "ok"


def _heading(status: str, rest: str) -> str:
    if status == "failed":
        return f"# 巡检失败 · {rest}"
    if status.startswith("failed"):
        return f"# 巡检失败（部分） · {rest}"
    return f"# {rest}"


def _stamp(now: datetime) -> str:
    return now.astimezone(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def _last_success(data: dict, task: str) -> str:
    tasks = data.get("tasks") if isinstance(data.get("tasks"), dict) else {}
    entry = tasks.get(task) if isinstance(tasks, dict) else None
    if isinstance(entry, dict) and isinstance(entry.get("last_success"), str):
        return entry["last_success"]
    flat = data.get(task)
    return flat if isinstance(flat, str) else "无"


def _mentions(text: str, symbols: list[str]) -> list[str]:
    upper = text.upper()
    hits = []
    for symbol in symbols:
        if re.search(rf"(?<![A-Z0-9]){re.escape(symbol)}(?![A-Z0-9])", upper):
            hits.append(symbol)
    return hits


def _multiplier_note(row: dict) -> str:
    raw = row.get("multiplier")
    try:
        number = float(raw)
    except (TypeError, ValueError):
        return "乘数未确认"
    if number == 100:
        return "100"
    return "乘数未确认"


def build_reports(
    *,
    now: datetime,
    universe: list[dict],
    universe_errors: list[str],
    holdings: list[dict],
    holdings_error: str,
    bars: dict[str, list[Bar]],
    bar_errors: list[str],
    news: list[dict],
    news_errors: list[str],
    finnhub_configured: bool,
    last_run: dict,
) -> dict:
    day = session_date(now)
    folder = report_folder_date(now)
    stamp = _stamp(now)
    stats = {symbol: range_stats(series) for symbol, series in bars.items()}
    stats = {symbol: row for symbol, row in stats.items() if row}
    held = [row for row in holdings if abs(float(row.get("qty") or 0)) > 0]
    held_stk = {row["symbol"]: row for row in held if row.get("sec_type", "STK") == "STK"}
    held_opt = [row for row in held if row.get("sec_type") == "OPT"]

    range_missing = list(universe_errors) + list(bar_errors)
    if holdings_error:
        range_missing.append(holdings_error)
    computed = [row for row in universe if row["symbol"] in stats]
    range_hard = not computed
    if range_hard and not bar_errors:
        range_missing.append("Yahoo 日 K 没有可用收盘")
    range_status = _status(range_hard, range_missing)

    symbols = [row["symbol"] for row in universe]
    company_news = []
    macro_news = []
    for item in news:
        linked = item.get("symbol") or ""
        hits = [linked] if linked else _mentions(str(item.get("title") or ""), symbols)
        if hits:
            company_news.append({**item, "hits": hits})
        else:
            macro_news.append(item)
    news_missing = list(news_errors)
    if not finnhub_configured:
        news_missing.append("Finnhub：未配置 FINNHUB_API_KEY，不写入仓库")
    # 源通了但没有稿，不算工具失败。源报错而且一条都没有，才是整段失败。
    news_hard = not news and bool(news_errors)
    if not news and not news_errors:
        news_missing.append("公开 RSS 没有条目")
    news_status = _status(news_hard, news_missing)

    range_md = _range_markdown(
        now=now,
        day=day,
        folder=folder,
        status=range_status,
        universe=universe,
        held_stk=held_stk,
        held_opt=held_opt,
        stats=stats,
        missing=range_missing,
        last_success=_last_success(last_run, RANGE_TASK),
    )
    news_md = _news_markdown(
        now=now,
        day=day,
        folder=folder,
        status=news_status,
        company=company_news,
        macro=macro_news,
        missing=news_missing,
        last_success=_last_success(last_run, NEWS_TASK),
        finnhub_configured=finnhub_configured,
    )
    merged = apply_update(
        copy.deepcopy(last_run) if isinstance(last_run, dict) else {},
        RANGE_TASK,
        range_status,
        stamp,
        range_missing,
        {
            "intraday_range_source": "YahooFinance_chart_v8",
            "intraday_range_counts": {
                "universe": len(universe),
                "computed": len(computed),
                "holdings": len(held_stk) + len(held_opt),
            },
            "intraday_range_last_report": f"reports/{folder.isoformat()}/intraday-range.md",
        },
    )
    sources = ["CNBC_RSS", "Fed_press_RSS"]
    if finnhub_configured:
        sources.insert(0, "Finnhub")
    merged = apply_update(
        merged,
        NEWS_TASK,
        news_status,
        stamp,
        news_missing,
        {
            "intraday_news_sources": sources,
            "intraday_news_path": f"reports/{folder.isoformat()}/intraday-news.md",
        },
    )
    return {
        "session_date": day.isoformat(),
        "folder_date": folder.isoformat(),
        "stamp": stamp,
        "range_status": range_status,
        "news_status": news_status,
        "files": {
            f"reports/{folder.isoformat()}/intraday-range.md": range_md,
            f"reports/{folder.isoformat()}/intraday-news.md": news_md,
            LAST_RUN_PATH: _dump(merged),
        },
        "last_run": merged,
        "commit_message": f"report: intraday-range intraday-news {stamp}",
    }


def _dump(data: dict) -> str:
    import json

    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _header_block(now: datetime, last_success: str, missing: list[str]) -> str:
    et = now.astimezone(ET).strftime("%Y-%m-%d %H:%M ET")
    hkt = now.astimezone(HKT).strftime("%Y-%m-%d %H:%M HKT")
    failed = "无" if not missing else "；".join(missing)
    return (
        f"数据时间（美东）：{et}（{hkt}）\n"
        "行情状态（top_status）：DELAYED\n"
        f"上次成功运行时间：{last_success}\n"
        f"本次失败的工具调用清单：{failed}\n"
    )


def _range_markdown(
    *,
    now: datetime,
    day,
    folder,
    status: str,
    universe: list[dict],
    held_stk: dict[str, dict],
    held_opt: list[dict],
    stats: dict[str, dict],
    missing: list[str],
    last_success: str,
) -> str:
    lines = [
        _heading(
            status,
            f"收盘后区间日报（持仓+选股+关注）· 供 {day.isoformat()} 美股交易日 · 目录 {folder.isoformat()}",
        ),
        "",
        _header_block(now, last_success, missing),
        "",
        "方法：Yahoo Finance 日 K 约 3 个月。ATR(14) 为 Wilder 平滑。上沿/下沿 = 最近收盘 ± ATR。",
        "区间位置 = (收盘 − 近20日低) / (近20日高 − 近20日低)。不写应买、应卖、建议平仓。",
        "",
        "## 股票池",
        "",
        "| 标的 | 名称 | 来源 |",
        "|---|---|---|",
    ]
    if not universe:
        lines.append("| — | — | 没有读到代码 |")
    for row in universe:
        lines.append(f"| {row['symbol']} | {row['name'] or '—'} | {'、'.join(row['sources'])} |")
    lines.extend(["", "## 汇总 · 持仓", ""])
    if not held_stk and not held_opt:
        lines.append("本次没有读到持仓股数。")
    else:
        lines.extend(
            [
                "| 标的 | 股数 | 收盘 | 日K日期 | ATR(14) | ATR上沿 | ATR下沿 | 近20日高 | 近20日低 | 收盘−ATR | 仓位风险$ |",
                "|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for symbol, pos in held_stk.items():
            row = stats.get(symbol) or {}
            atr = row.get("atr")
            qty = float(pos.get("qty") or 0)
            risk = None if atr is None else abs(qty) * atr
            lines.append(
                "| {symbol} | {qty} | {close} | {date} | {atr} | {upper} | {lower} | {high} | {low} | {stop} | {risk} |".format(
                    symbol=symbol,
                    qty=_fmt(qty, 4),
                    close=_fmt(row.get("close")),
                    date=row.get("date") or "—",
                    atr=_fmt(atr),
                    upper=_fmt(row.get("upper")),
                    lower=_fmt(row.get("lower")),
                    high=_fmt(row.get("high20")),
                    low=_fmt(row.get("low20")),
                    stop=_fmt(row.get("lower")),
                    risk=_fmt(risk),
                )
            )
        if held_opt:
            lines.extend(["", "期权行（不把股数公式套到合约上）：", ""])
            lines.append("| 标的 | 数量 | 到期 | 行权 | 权利 | 乘数 |")
            lines.append("|---|---:|---|---:|---|---|")
            for row in held_opt:
                lines.append(
                    f"| {row['symbol']} | {_fmt(float(row.get('qty') or 0), 4)} | {row.get('expiry') or '—'} | {_fmt(_float_or_none(row.get('strike')))} | {row.get('right') or '—'} | {_multiplier_note(row)} |"
                )
    lines.extend(
        [
            "",
            "## 汇总 · 选股 + 关注",
            "",
            "| 标的 | 名称 | 来源 | 收盘 | 日K日期 | ATR(14) | ATR% | ATR上沿 | ATR下沿 | 近20日高 | 近20日低 | 区间位置 |",
            "|---|---|---|---:|---|---:|---:|---:|---:|---:|---:|---|",
        ]
    )
    shown = False
    for row in universe:
        if row["symbol"] in held_stk:
            continue
        fact = stats.get(row["symbol"])
        if not fact:
            lines.append(
                f"| {row['symbol']} | {row['name'] or '—'} | {'、'.join(row['sources'])} | — | — | — | — | — | — | — | — | 日K缺失 |"
            )
            shown = True
            continue
        atr_pct = None if not fact.get("atr") or not fact.get("close") else fact["atr"] / fact["close"]
        lines.append(
            "| {symbol} | {name} | {src} | {close} | {date} | {atr} | {pct} | {upper} | {lower} | {high} | {low} | {pos} |".format(
                symbol=row["symbol"],
                name=row["name"] or "—",
                src="、".join(row["sources"]),
                close=_fmt(fact.get("close")),
                date=fact.get("date") or "—",
                atr=_fmt(fact.get("atr")),
                pct=_pct(atr_pct),
                upper=_fmt(fact.get("upper")),
                lower=_fmt(fact.get("lower")),
                high=_fmt(fact.get("high20")),
                low=_fmt(fact.get("low20")),
                pos=_pct(fact.get("position")),
            )
        )
        shown = True
    if not shown:
        lines.append("| — | — | — | — | — | — | — | — | — | — | — | 无 |")
    lines.extend(["", "## 异常", ""])
    if missing:
        for item in missing:
            lines.append(f"- {item}")
    else:
        lines.append("- 无")
    lines.append("")
    return "\n".join(lines)


def _float_or_none(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _news_markdown(
    *,
    now: datetime,
    day,
    folder,
    status: str,
    company: list[dict],
    macro: list[dict],
    missing: list[str],
    last_success: str,
    finnhub_configured: bool,
) -> str:
    lines = [
        _heading(status, f"盘中新闻 · {day.isoformat()}（美东）· 目录 {folder.isoformat()}"),
        "",
        _header_block(now, last_success, missing),
        "",
        "来源：公开 RSS（CNBC Top / Economy / Markets / Tech，Fed press）。"
        + ("另有 Finnhub company-news。" if finnhub_configured else "Finnhub 这一路没有调用。"),
        "只列标题和链接。不写应买、应卖、建议平仓。",
        "",
        "## 宏观与市场",
        "",
    ]
    if not macro:
        lines.append("（这一路没有条目）")
    for item in macro[:20]:
        link = f" · {item['link']}" if item.get("link") else ""
        lines.append(f"- [{item['source']}] {item['title']}{link}")
    lines.extend(["", "## 范围内公司", ""])
    if not company:
        lines.append("（标题里没有点到股票池代码，Finnhub 也没有公司稿）")
    for item in company[:40]:
        hits = "、".join(item.get("hits") or [])
        link = f" · {item['link']}" if item.get("link") else ""
        lines.append(f"- {hits} · [{item['source']}] {item['title']}{link}")
    lines.extend(["", "## 异常", ""])
    if missing:
        for item in missing:
            lines.append(f"- {item}")
    else:
        lines.append("- 无")
    lines.append("")
    return "\n".join(lines)
