"""把行情、阈值和去重状态收成一份报告。不做网络，也不做 git。"""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from routines.spcx_open_monitor.alerts import Alert, bar_is_stale, collect_alerts, split_new
from routines.spcx_open_monitor.bars import Bar, plus_minutes, session_open
from routines.spcx_open_monitor.config import Config
from routines.spcx_open_monitor.indicators import Facts, build_facts
from routines.spcx_open_monitor.last_run import TASK, dump_json, merge_last_run
from routines.spcx_open_monitor.report import ReportView, render

SEEN_PATH = "state/spcx_open_monitor_seen.json"
LAST_RUN_PATH = "state/last_run.json"


def report_path(session_date: str) -> str:
    return f"reports/{session_date}/spcx-open-monitor.md"


def _as_alerts(rows: list) -> list[Alert]:
    alerts: list[Alert] = []
    for row in rows:
        if not isinstance(row, dict) or "key" not in row:
            continue
        alerts.append(
            Alert(
                key=str(row.get("key") or ""),
                kind=str(row.get("kind") or ""),
                summary=str(row.get("summary") or ""),
                bar_time_et=str(row.get("bar_time_et") or ""),
            )
        )
    return alerts


def load_seen(document: dict, session_date: str) -> list[Alert]:
    if not isinstance(document, dict) or document.get("session_date") != session_date:
        return []
    events = document.get("events")
    if not isinstance(events, list):
        return []
    return _as_alerts(events)


def dump_seen(session_date: str, alerts: list[Alert]) -> dict:
    return {
        "session_date": session_date,
        "events": [
            {
                "key": alert.key,
                "kind": alert.kind,
                "summary": alert.summary,
                "bar_time_et": alert.bar_time_et,
            }
            for alert in alerts
        ],
    }


def diagnose(cfg: Config, facts: Facts, now: datetime, tool_errors: list[str]) -> tuple[str, list[str], list[str], list[str]]:
    tz = ZoneInfo(cfg.timezone)
    local = now.astimezone(tz)
    missing: list[str] = []
    anomalies: list[str] = []
    failed = list(tool_errors)
    if not facts.today:
        missing.append("当日分钟 K 线缺失")
    if facts.previous_close is None:
        missing.append("昨收缺失（日 K 里没有会话日之前的收盘）")
    if facts.atr is None:
        missing.append(f"ATR({cfg.atr_period}) 缺失（完整日 K 不足 {cfg.atr_period} 根）")
    if not facts.premarket:
        missing.append("盘前分钟 K 线缺失")
    open_at = session_open(local.date(), tz, cfg.rth_open)
    for orb in facts.orbs:
        if local >= plus_minutes(open_at, orb.minutes) and orb.high is None:
            missing.append(f"{orb.minutes} 分钟 ORB 窗口内没有 K 线")
    if facts.latest is not None and bar_is_stale(facts, now, cfg.stale_fail_minutes):
        missing.append(f"最新分钟 K 线早于运行时间超过 {cfg.stale_fail_minutes} 分钟")
    elif facts.latest is not None and bar_is_stale(facts, now, cfg.stale_bar_minutes):
        anomalies.append(f"最新分钟 K 线早于运行时间超过 {cfg.stale_bar_minutes} 分钟，报价可能延时")
    pre_volume = sum(bar.volume for bar in facts.premarket)
    rth_volume = sum(bar.volume for bar in facts.rth)
    if facts.premarket and pre_volume == 0:
        anomalies.append(
            "Yahoo 盘前 1 分钟 K 线成交量为 0。这个源的盘前成交量会整段是 0，盘前放量不算；盘前高低和最新价仍用这些 K 线。"
        )
    if facts.rth and rth_volume == 0:
        anomalies.append("正式开盘后的 1 分钟成交量合计为 0，放量和 VWAP 本段不算")
    status = "failed" if failed or missing else "ok"
    top_status = "DELAYED" if facts.today else "缺失"
    return status, missing, anomalies, [top_status]


def build_outputs(
    cfg: Config,
    now: datetime,
    minute_bars: list[Bar],
    daily_bars: list[Bar],
    tool_errors: list[str],
    urls: list[str],
    seen_document: dict,
    last_run_document: dict,
) -> dict[str, str]:
    """返回要写入 claude/reports 的相对路径和正文。last_run 只合并本任务的平铺键。"""
    tz = ZoneInfo(cfg.timezone)
    session_date = now.astimezone(tz).date().isoformat()
    facts = build_facts(cfg, now, minute_bars, daily_bars)
    status, missing, anomalies, top = diagnose(cfg, facts, now, tool_errors)
    detected = collect_alerts(cfg, facts, now) if status == "ok" else []
    previous = load_seen(seen_document, session_date)
    fresh = split_new(detected, {alert.key for alert in previous})
    recorded = list(previous) + fresh
    last_success = last_run_document.get(TASK)
    if not isinstance(last_success, str):
        last_success = None
    view = ReportView(
        symbol=cfg.symbol,
        session_date=session_date,
        run_at=now,
        top_status=top[0],
        urls=urls,
        last_success=last_success,
        failed_tools=tool_errors,
        missing=missing,
        anomalies=anomalies,
        facts=facts,
        new_alerts=fresh,
        recorded=recorded,
        status=status,
    )
    stamp = now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    merged = merge_last_run(
        last_run_document,
        status=status,
        at=stamp,
        missing=missing + tool_errors,
        extra={
            "spcx_open_monitor_source": "YahooFinance_chart_v8",
            "spcx_open_monitor_top_status": top[0],
            "spcx_open_monitor_new_events": len(fresh),
        },
    )
    clock = now.astimezone(tz).strftime("%Y-%m-%d %H:%M ET")
    return {
        "files": {
            report_path(session_date): render(view, cfg),
            SEEN_PATH: dump_json(dump_seen(session_date, recorded if status == "ok" else previous)),
            LAST_RUN_PATH: dump_json(merged),
        },
        "status": status,
        "session_date": session_date,
        "new_count": len(fresh),
        "commit_message": f"report: spcx-open-monitor {clock}",
        "stamp": stamp,
        "missing": missing + tool_errors,
    }
