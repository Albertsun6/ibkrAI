"""把事实收成可去重的事件。键里只有时间和方向，没有价格，所以同一根 K 线不会因为报价刷新再响一次。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from routines.spcx_open_monitor.bars import Bar, age_minutes
from routines.spcx_open_monitor.config import Config
from routines.spcx_open_monitor.indicators import Facts, change_pct, volume_multiple


@dataclass(frozen=True)
class Alert:
    key: str
    kind: str
    summary: str
    bar_time_et: str


def _fmt_px(value: float) -> str:
    return f"{value:.2f}"


def _bar_clock(bar: Bar, tz: ZoneInfo) -> str:
    return bar.at(tz).strftime("%Y-%m-%d %H:%M %Z")


def _bucket_key(bar: Bar, tz: ZoneInfo, window: int, direction: str) -> str:
    local = bar.at(tz)
    minute_of_day = local.hour * 60 + local.minute
    bucket = minute_of_day - (minute_of_day % window)
    return f"move:{direction}:{local.date().isoformat()}:{bucket // 60:02d}{bucket % 60:02d}"


def _prior_bar(bars: tuple[Bar, ...] | list[Bar], bar: Bar, window: int) -> Bar | None:
    cutoff = bar.ts - timedelta(minutes=window)
    found: Bar | None = None
    for cand in bars:
        if cand.ts < bar.ts and cand.ts <= cutoff:
            found = cand
    return found


def _lookback_prior(bars: tuple[Bar, ...] | list[Bar], bar: Bar, lookback: int) -> list[Bar]:
    earlier = [item for item in bars if item.ts < bar.ts]
    if len(earlier) < lookback:
        return []
    return earlier[-lookback:]


def collect_alerts(cfg: Config, facts: Facts, now: datetime) -> list[Alert]:
    tz = ZoneInfo(cfg.timezone)
    alerts: list[Alert] = []
    seen: set[str] = set()

    def add(alert: Alert) -> None:
        if alert.key in seen:
            return
        seen.add(alert.key)
        alerts.append(alert)

    for bar in facts.today:
        prior = _prior_bar(facts.today, bar, cfg.move_window_minutes)
        if prior is None:
            continue
        pct = change_pct(bar.close, prior.close)
        if pct is None or abs(pct) < cfg.move_pct:
            continue
        direction = "up" if pct > 0 else "down"
        word = "上涨" if pct > 0 else "下跌"
        add(
            Alert(
                key=_bucket_key(bar, tz, cfg.move_window_minutes, direction),
                kind="move",
                summary=(
                    f"{cfg.move_window_minutes} 分钟{word} {abs(pct):.2f}%"
                    f"（{_fmt_px(prior.close)} → {_fmt_px(bar.close)}）"
                ),
                bar_time_et=_bar_clock(bar, tz),
            )
        )

    for bar in facts.today:
        prior = _lookback_prior(facts.today, bar, cfg.volume_spike_lookback)
        ratio = volume_multiple(bar, prior)
        if ratio is None or ratio < cfg.volume_spike_multiple:
            continue
        avg = sum(item.volume for item in prior) / len(prior)
        add(
            Alert(
                key=f"volume:{bar.ts.astimezone(tz).strftime('%Y-%m-%dT%H:%M')}",
                kind="volume",
                summary=(
                    f"{_bar_clock(bar, tz)} 这根 1 分钟成交量 {int(round(bar.volume)):,}，"
                    f"是前 {cfg.volume_spike_lookback} 根均量 {int(round(avg)):,} 的 {ratio:.2f} 倍"
                ),
                bar_time_et=_bar_clock(bar, tz),
            )
        )

    if cfg.orb_break:
        for orb in facts.orbs:
            if not orb.complete or orb.high is None or orb.low is None:
                continue
            if orb.break_up is not None:
                add(
                    Alert(
                        key=f"orb:{orb.minutes}:up",
                        kind="orb",
                        summary=(
                            f"收盘价 {_fmt_px(orb.break_up.close)} 高于 {orb.minutes} 分钟 ORB 高点 {_fmt_px(orb.high)}"
                        ),
                        bar_time_et=_bar_clock(orb.break_up, tz),
                    )
                )
            if orb.break_down is not None:
                add(
                    Alert(
                        key=f"orb:{orb.minutes}:down",
                        kind="orb",
                        summary=(
                            f"收盘价 {_fmt_px(orb.break_down.close)} 低于 {orb.minutes} 分钟 ORB 低点 {_fmt_px(orb.low)}"
                        ),
                        bar_time_et=_bar_clock(orb.break_down, tz),
                    )
                )
            for bar in orb.volume_breaks:
                ratio = volume_multiple(bar, _lookback_prior(facts.today, bar, cfg.volume_breakout_lookback))
                ratio_text = f"{ratio:.2f}" if ratio is not None else "—"
                add(
                    Alert(
                        key=f"orb_volume:{orb.minutes}:{bar.ts.astimezone(tz).strftime('%Y-%m-%dT%H:%M')}",
                        kind="orb_volume",
                        summary=(
                            f"{_bar_clock(bar, tz)} 收盘 {_fmt_px(bar.close)} 站上 {orb.minutes} 分钟 ORB 高点 {_fmt_px(orb.high)}，"
                            f"成交量 {int(round(bar.volume)):,} 是前 {cfg.volume_breakout_lookback} 根均量的 {ratio_text} 倍"
                        ),
                        bar_time_et=_bar_clock(bar, tz),
                    )
                )

    if cfg.vwap_retest:
        series = {bar.ts: value for bar, value in zip(facts.rth, facts.vwap_series)}
        rth_list = list(facts.rth)
        for bar in facts.vwap_retests:
            index = next(i for i, item in enumerate(rth_list) if item.ts == bar.ts)
            current = series.get(bar.ts)
            previous = facts.vwap_series[index - 1] if index else None
            ref = previous if previous is not None else current
            add(
                Alert(
                    key=f"vwap_retest:{bar.ts.astimezone(tz).strftime('%Y-%m-%dT%H:%M')}",
                    kind="vwap_retest",
                    summary=(
                        f"{_bar_clock(bar, tz)} 最低 {_fmt_px(bar.low)} 触及或跌破 VWAP "
                        f"{_fmt_px(ref or 0)} 后收回，收盘 {_fmt_px(bar.close)}，当时 VWAP {_fmt_px(current or 0)}"
                    ),
                    bar_time_et=_bar_clock(bar, tz),
                )
            )

    if facts.today and facts.atr and facts.atr > 0:
        day_high = max(bar.high for bar in facts.today)
        day_low = min(bar.low for bar in facts.today)
        ratio = (day_high - day_low) / facts.atr
        if ratio >= cfg.range_atr_ratio:
            day = now.astimezone(tz).date().isoformat()
            add(
                Alert(
                    key=f"range_atr:{day}",
                    kind="range_atr",
                    summary=(
                        f"当天振幅 {_fmt_px(day_high - day_low)}，ATR({cfg.atr_period}) {_fmt_px(facts.atr)}，"
                        f"比值 {ratio:.2f}，达到阈值 {cfg.range_atr_ratio:.2f}"
                    ),
                    bar_time_et=facts.latest.at(tz).strftime("%Y-%m-%d %H:%M %Z") if facts.latest else day,
                )
            )
    return alerts


def split_new(alerts: list[Alert], seen_keys: set[str]) -> list[Alert]:
    fresh: list[Alert] = []
    for alert in alerts:
        if alert.key in seen_keys:
            continue
        fresh.append(alert)
    return fresh


def bar_is_stale(facts: Facts, now: datetime, minutes: int) -> bool:
    if facts.latest is None:
        return False
    return age_minutes(facts.latest, now) > minutes
