"""事实报告。不写买卖指令。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from routines.spcx_open_monitor.alerts import Alert
from routines.spcx_open_monitor.bars import Bar, age_minutes
from routines.spcx_open_monitor.config import Config
from routines.spcx_open_monitor.indicators import Facts, change_pct
from routines.spcx_open_monitor.yahoo import SOURCE_NAME

TASK_LABEL = "SPCX 开盘监控"


@dataclass
class ReportView:
    symbol: str
    session_date: str
    run_at: datetime
    top_status: str
    urls: list[str]
    last_success: str | None
    failed_tools: list[str]
    missing: list[str]
    anomalies: list[str]
    facts: Facts
    new_alerts: list[Alert]
    recorded: list[Alert]
    status: str


def _px(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:.2f}"


def _pct(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:+.2f}%"


def _vol(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{int(round(value)):,}"


def _clock(moment: datetime, tz: ZoneInfo) -> str:
    return moment.astimezone(tz).strftime("%Y-%m-%d %H:%M:%S %Z")


def _bar_clock(bar: Bar | None, tz: ZoneInfo) -> str:
    if bar is None:
        return "—"
    return bar.at(tz).strftime("%Y-%m-%d %H:%M:%S %Z")


def title_for(view: ReportView) -> str:
    base = f"{TASK_LABEL} · {view.session_date}"
    if view.status != "ok":
        return f"巡检失败 · {base}"
    return base


def render(view: ReportView, cfg: Config) -> str:
    tz = ZoneInfo(cfg.timezone)
    facts = view.facts
    pre_high = max((bar.high for bar in facts.premarket), default=None)
    pre_low = min((bar.low for bar in facts.premarket), default=None)
    pre_last = facts.premarket[-1].close if facts.premarket else None
    pre_volume = sum(bar.volume for bar in facts.premarket) if facts.premarket else None
    day_high = max((bar.high for bar in facts.today), default=None)
    day_low = min((bar.low for bar in facts.today), default=None)
    day_range = None if day_high is None or day_low is None else day_high - day_low
    ratio = None if day_range is None or not facts.atr else day_range / facts.atr
    latest = facts.latest.close if facts.latest else None
    lines = [
        f"# {title_for(view)}",
        f"<!-- spcx-open-monitor new_events={len(view.new_alerts)} status={view.status} -->",
        "",
        f"数据时间（美东）：{_clock(view.run_at, tz)}",
        f"行情状态（top_status）：{view.top_status}",
        f"数据来源：{SOURCE_NAME}。1 分钟 K 线 `includePrePost=true`，日 K 用于昨收和 ATR({cfg.atr_period})。可能延时。不是 IBKR 实时行情。",
        f"最新分钟 K 线：{_bar_clock(facts.latest, tz)}",
        f"上次成功运行时间：`state/last_run.json` · `spcx_open_monitor` = {view.last_success or '（无）'}",
        "本次失败的工具调用清单：",
    ]
    if view.failed_tools:
        lines.extend(f"- {item}" for item in view.failed_tools)
    else:
        lines.append("- （无）")
    if view.urls:
        lines.append("本次请求：")
        lines.extend(f"- `{url}`" for url in view.urls)
    lines.extend(
        [
            "",
            f"标的：{view.symbol}",
            f"昨收（日 K，会话日之前最后一根收盘）：{_px(facts.previous_close)}",
            f"最新价（最近一根分钟 K 收盘）：{_px(latest)}　相对昨收：{_pct(change_pct(latest, facts.previous_close))}",
            "",
            "## 盘前",
            "",
            "| 高 | 低 | 最新价 | 成交量 | 相对昨收 |",
            "|---:|---:|---:|---:|---:|",
            f"| {_px(pre_high)} | {_px(pre_low)} | {_px(pre_last)} | {_vol(pre_volume)} | {_pct(change_pct(pre_last, facts.previous_close))} |",
            "",
            f"盘前统计从 {cfg.premarket_start.strftime('%H:%M')} ET 到正式开盘 {cfg.rth_open.strftime('%H:%M')} ET，不含开盘这根。",
            "",
            "## 开盘区间（ORB）",
            "",
            "区间取正式开盘后前 N 分钟的最高价和最低价。窗口结束前不判定突破。突破看窗口结束后的收盘价，收盘价高于高点或低于低点才算。",
            "",
            "| 窗口 | 状态 | 高 | 低 | 收盘站上 | 收盘跌破 | 放量站上 |",
            "|---|---|---:|---:|---|---|---|",
        ]
    )
    for orb in facts.orbs:
        state = "已结束" if orb.complete else "未结束"
        if orb.high is None:
            state = "无 K 线" if view.run_at.astimezone(tz) >= _open_plus(view, cfg, orb.minutes) else "未结束"
        up = _bar_clock(orb.break_up, tz) if orb.break_up else "否"
        down = _bar_clock(orb.break_down, tz) if orb.break_down else "否"
        volume = "是" if orb.volume_breaks else "否"
        if not orb.complete:
            up = down = volume = "—"
        lines.append(
            f"| 头 {orb.minutes} 分钟 | {state} | {_px(orb.high)} | {_px(orb.low)} | {up} | {down} | {volume} |"
        )
    lines.extend(
        [
            "",
            f"放量：站上 ORB 高点的那根 K 线，成交量 ≥ 它前面 {cfg.volume_breakout_lookback} 根均量的 {cfg.volume_breakout_multiple:.1f} 倍。前面不足 {cfg.volume_breakout_lookback} 根时不判定。",
            "",
            "## VWAP",
            "",
            f"当前 VWAP：{_px(facts.vwap)}",
            "算法：正式开盘后累计。(高+低+收)/3 × 成交量，再除以累计成交量。成交量为 0 的 K 线不推进 VWAP。",
            f"回踩：{'有' if facts.vwap_retests else '无'}。先有收盘在 VWAP 之上，之后最低价触及或跌破当时 VWAP，并在当根或之后某根收盘回到 VWAP 之上。",
        ]
    )
    if facts.vwap_retests:
        for bar in facts.vwap_retests:
            lines.append(f"- {_bar_clock(bar, tz)} 最低 {_px(bar.low)} 收盘 {_px(bar.close)}")
    elif facts.vwap is None:
        lines.append("正式开盘前，或开盘后还没有正成交量，VWAP 还没有值。")
    lines.extend(
        [
            "",
            "## 当天振幅 / ATR",
            "",
            f"当天高 / 低：{_px(day_high)} / {_px(day_low)}（从 {cfg.premarket_start.strftime('%H:%M')} ET 到当前，含盘前）",
            f"振幅：{_px(day_range)}",
            f"ATR({cfg.atr_period})：{_px(facts.atr)}（Wilder，只用会话日之前已经走完的日 K）",
            f"振幅 / ATR：{ratio:.2f}" if ratio is not None else "振幅 / ATR：—",
            "",
            "## 本次新触发",
            "",
        ]
    )
    if view.new_alerts:
        lines.extend(f"- `{alert.key}` {alert.summary}" for alert in view.new_alerts)
    else:
        lines.append("- （无）")
    lines.extend(["", "## 已记录事件", ""])
    if view.recorded:
        lines.extend(f"- `{alert.key}` {alert.summary}" for alert in view.recorded)
    else:
        lines.append("- （无）")
    lines.extend(
        [
            "",
            "同一事件键只进入「本次新触发」一次。空的「本次新触发」表示这是行情快照更新。推送报告由 Grok Bot 例程读取后提醒峰哥；只提醒「本次新触发」里的条目。",
            "",
            "## 异常",
            "",
        ]
    )
    if view.anomalies:
        lines.extend(f"- {item}" for item in view.anomalies)
    else:
        lines.append("- （无）")
    if view.missing:
        lines.extend(["", "## 缺失", ""])
        lines.extend(f"- {item}" for item in view.missing)
    if facts.latest is not None:
        lag = age_minutes(facts.latest, view.run_at)
        lines.extend(["", f"最新分钟 K 线距本次运行 {lag:.1f} 分钟。"])
    lines.extend(
        [
            "",
            "本报告只记录数值和时间。仓库里的 Grok Bot webhook 只用于挂单草稿提醒，本例程不调用它，也不调用下单或草稿接口。",
            "",
        ]
    )
    return "\n".join(lines)


def _open_plus(view: ReportView, cfg: Config, minutes: int):
    from datetime import datetime as dt
    from datetime import timedelta

    tz = ZoneInfo(cfg.timezone)
    local = view.run_at.astimezone(tz)
    open_at = dt(
        local.year,
        local.month,
        local.day,
        cfg.rth_open.hour,
        cfg.rth_open.minute,
        tzinfo=tz,
    )
    return open_at + timedelta(minutes=minutes)


def with_publish_failure(markdown: str, stderr: str) -> str:
    lines = markdown.splitlines()
    if not lines:
        lines = ["# 发布失败 · SPCX 开盘监控"]
    elif lines[0].startswith("# 发布失败"):
        pass
    elif lines[0].startswith("# "):
        lines[0] = "# 发布失败 · " + lines[0][2:]
    else:
        lines.insert(0, "# 发布失败 · SPCX 开盘监控")
    text = "\n".join(lines).rstrip() + "\n"
    if "## 发布" not in text:
        text += (
            "\n## 发布\n\n"
            "`git push` 退出码非 0。`state/last_run.json` 的 `spcx_open_monitor` 不记成这次成功。\n\n"
            "```\n"
            f"{stderr.strip()}\n"
            "```\n"
        )
    return text
