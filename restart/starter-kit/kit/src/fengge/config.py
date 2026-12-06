from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import date, time
from pathlib import Path
from typing import Any

import yaml

from fengge.paths import DEFAULT_YAML, ROOT, ensure_runtime_dirs
from fengge.timeutil import DEFAULT_JOBS, MarketCalendar, parse_dates


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def _deep_merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    out = deepcopy(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = deepcopy(value)
    return out


@dataclass
class AppConfig:
    title: str = "美股监控"
    host: str = "127.0.0.1"
    port: int = 48721
    local_password: str = ""
    data_dir: Path = field(default_factory=lambda: ROOT / "data")
    settings_file: Path = field(default_factory=lambda: ROOT / "data" / "settings.json")
    sqlite_path: Path = field(default_factory=lambda: ROOT / "data" / "fengge.db")
    append_log: Path = field(default_factory=lambda: ROOT / "data" / "logs" / "audit.log")
    last_run_dir: Path = field(default_factory=lambda: ROOT / "data" / "runtime")
    macro_calendar_path: Path = field(default_factory=lambda: ROOT / "config" / "macro_calendar.yaml")
    holidays_path: Path = field(default_factory=lambda: ROOT / "config" / "holidays.yaml")
    trading_mode: str = "paper"
    live_confirmed: bool = False
    kill_switch: bool = False
    single_order_cap_usd: float = 30000
    daily_cap_usd: float = 60000
    review_seconds_stock: int = 180
    review_seconds_same_day_option: int = 60
    alert_stock_pct: float = 3.0
    alert_etf_pct: float = 1.5
    whitelist: list[str] = field(default_factory=list)
    watchlist: list[str] = field(default_factory=list)
    etf_symbols: list[str] = field(default_factory=lambda: ["SPY", "QQQ", "IWM", "DIA"])
    ibkr_host: str = "127.0.0.1"
    ibkr_port: int = 4002
    ibkr_client_id: int = 7
    ibkr_account: str = ""
    ibkr_timeout_sec: int = 8
    claude_bin: str = "claude"
    claude_model: str = "opus"
    claude_extra_args: list[str] = field(default_factory=list)
    warn_invocations_5h: int = 40
    hard_invocations_5h: int = 80
    warn_tokens_5h: int = 200000
    hard_tokens_5h: int = 400000
    warn_invocations_week: int = 200
    hard_invocations_week: int = 400
    warn_tokens_week: int = 1200000
    hard_tokens_week: int = 2400000
    notify_channel: str = "web"
    webhook_url: str = ""
    email_to: str = ""
    email_from: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    user_agent: str = "FenggeMonitor/0.1"
    rss_feeds: list[dict[str, str]] = field(default_factory=list)
    request_timeout_sec: int = 15
    dedupe_window_minutes: int = 60
    jobs: dict[str, time] = field(default_factory=lambda: dict(DEFAULT_JOBS))
    due_window_minutes: int = 8
    increment_regular_minutes: int = 30
    increment_offhours_minutes: int = 60
    saturday_overnight: bool = True
    macro_dates: set[date] = field(default_factory=set)
    calendar: MarketCalendar = field(default_factory=lambda: MarketCalendar(set(), set()))
    mock_ibkr: bool = True
    mock_claude: bool = True
    position_tags: dict[str, str] = field(default_factory=dict)

    def resolve(self) -> "AppConfig":
        ensure_runtime_dirs(self.data_dir)
        self.settings_file.parent.mkdir(parents=True, exist_ok=True)
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self.append_log.parent.mkdir(parents=True, exist_ok=True)
        self.last_run_dir.mkdir(parents=True, exist_ok=True)
        return self

    def is_etf(self, symbol: str) -> bool:
        return symbol.upper() in {s.upper() for s in self.etf_symbols}

    def is_paper(self) -> bool:
        return self.trading_mode != "live" or not self.live_confirmed

    def live_ready(self) -> bool:
        return self.trading_mode == "live" and self.live_confirmed


def _as_path(raw: str | Path, root: Path) -> Path:
    path = Path(raw)
    if not path.is_absolute():
        path = root / path
    return path


def _job_times(raw: dict[str, Any] | None) -> dict[str, time]:
    jobs = dict(DEFAULT_JOBS)
    for name, spec in (raw or {}).items():
        jobs[name] = time(int(spec["et_hour"]), int(spec["et_minute"]))
    return jobs


def config_from_mapping(raw: dict[str, Any], *, root: Path = ROOT) -> AppConfig:
    app = raw.get("app", {})
    paths = raw.get("paths", {})
    trading = raw.get("trading", {})
    claude = raw.get("claude", {})
    notify = raw.get("notify", {})
    feed = raw.get("feed", {})
    scheduler = raw.get("scheduler", {})
    cfg = AppConfig(
        title=app.get("title", "美股监控"),
        host=app.get("host", "127.0.0.1"),
        port=int(app.get("port", 48721)),
        local_password=str(app.get("local_password", "") or ""),
        data_dir=_as_path(paths.get("data_dir", "data"), root),
        settings_file=_as_path(paths.get("settings_file", "data/settings.json"), root),
        sqlite_path=_as_path(paths.get("sqlite_path", "data/fengge.db"), root),
        append_log=_as_path(paths.get("append_log", "data/logs/audit.log"), root),
        last_run_dir=_as_path(paths.get("last_run_dir", "data/runtime"), root),
        macro_calendar_path=_as_path(paths.get("macro_calendar", "config/macro_calendar.yaml"), root),
        holidays_path=_as_path(paths.get("holidays", "config/holidays.yaml"), root),
        trading_mode=str(trading.get("mode", "paper")),
        live_confirmed=bool(trading.get("live_confirmed", False)),
        kill_switch=bool(trading.get("kill_switch", False)),
        single_order_cap_usd=float(trading.get("single_order_cap_usd", 30000)),
        daily_cap_usd=float(trading.get("daily_cap_usd", 60000)),
        review_seconds_stock=int(trading.get("review_seconds_stock", 180)),
        review_seconds_same_day_option=int(trading.get("review_seconds_same_day_option", 60)),
        alert_stock_pct=float(trading.get("alert_stock_pct", 3.0)),
        alert_etf_pct=float(trading.get("alert_etf_pct", 1.5)),
        whitelist=[s.upper() for s in trading.get("whitelist", [])],
        watchlist=[s.upper() for s in trading.get("watchlist", [])],
        etf_symbols=[s.upper() for s in trading.get("etf_symbols", ["SPY", "QQQ", "IWM", "DIA"])],
        ibkr_host=str(trading.get("ibkr_host", "127.0.0.1")),
        ibkr_port=int(trading.get("ibkr_port", 4002)),
        ibkr_client_id=int(trading.get("ibkr_client_id", 7)),
        ibkr_account=str(trading.get("ibkr_account", "") or ""),
        ibkr_timeout_sec=int(trading.get("ibkr_timeout_sec", 8)),
        claude_bin=str(claude.get("bin", "claude")),
        claude_model=str(claude.get("model", "opus")),
        claude_extra_args=list(claude.get("extra_args") or []),
        warn_invocations_5h=int(claude.get("warn_invocations_5h", 40)),
        hard_invocations_5h=int(claude.get("hard_invocations_5h", 80)),
        warn_tokens_5h=int(claude.get("warn_tokens_5h", 200000)),
        hard_tokens_5h=int(claude.get("hard_tokens_5h", 400000)),
        warn_invocations_week=int(claude.get("warn_invocations_week", 200)),
        hard_invocations_week=int(claude.get("hard_invocations_week", 400)),
        warn_tokens_week=int(claude.get("warn_tokens_week", 1200000)),
        hard_tokens_week=int(claude.get("hard_tokens_week", 2400000)),
        notify_channel=str(notify.get("channel", "web")),
        webhook_url=str(notify.get("webhook_url", "") or ""),
        email_to=str(notify.get("email_to", "") or ""),
        email_from=str(notify.get("email_from", "") or ""),
        smtp_host=str(notify.get("smtp_host", "") or ""),
        smtp_port=int(notify.get("smtp_port", 587)),
        user_agent=str(feed.get("user_agent", "FenggeMonitor/0.1")),
        rss_feeds=list(feed.get("rss") or []),
        request_timeout_sec=int(feed.get("request_timeout_sec", 15)),
        dedupe_window_minutes=int(feed.get("dedupe_window_minutes", 60)),
        jobs=_job_times(scheduler.get("jobs")),
        due_window_minutes=int(scheduler.get("due_window_minutes", 8)),
        increment_regular_minutes=int(scheduler.get("increment_regular_minutes", 30)),
        increment_offhours_minutes=int(scheduler.get("increment_offhours_minutes", 60)),
        saturday_overnight=bool(scheduler.get("saturday_overnight", True)),
        mock_ibkr=bool(raw.get("mock_ibkr", True)),
        mock_claude=bool(raw.get("mock_claude", True)),
        position_tags={k.upper(): v for k, v in (raw.get("position_tags") or {}).items()},
    )
    holidays = _read_yaml(cfg.holidays_path)
    cfg.calendar = MarketCalendar(
        full_closes=parse_dates(holidays.get("full_closes")),
        early_closes=parse_dates(holidays.get("early_closes")),
    )
    macro = _read_yaml(cfg.macro_calendar_path)
    dates: set[date] = set()
    for ev in macro.get("events") or []:
        dates.add(date.fromisoformat(str(ev["date"])))
    cfg.macro_dates = dates
    return cfg


def load_base_config(path: Path | None = None, *, root: Path = ROOT) -> AppConfig:
    raw = _read_yaml(path or DEFAULT_YAML)
    return config_from_mapping(raw, root=root)


def load_settings_overlay(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def save_settings_overlay(path: Path, overlay: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(overlay, fh, ensure_ascii=False, indent=2)
    tmp.replace(path)


def merge_overlay(cfg: AppConfig, overlay: dict[str, Any]) -> AppConfig:
    mapping = {
        "trading_mode": "trading_mode",
        "mode": "trading_mode",
        "live_confirmed": "live_confirmed",
        "kill_switch": "kill_switch",
        "single_order_cap_usd": "single_order_cap_usd",
        "daily_cap_usd": "daily_cap_usd",
        "review_seconds_stock": "review_seconds_stock",
        "review_seconds_same_day_option": "review_seconds_same_day_option",
        "alert_stock_pct": "alert_stock_pct",
        "alert_etf_pct": "alert_etf_pct",
        "whitelist": "whitelist",
        "watchlist": "watchlist",
        "etf_symbols": "etf_symbols",
        "ibkr_host": "ibkr_host",
        "ibkr_port": "ibkr_port",
        "ibkr_client_id": "ibkr_client_id",
        "ibkr_account": "ibkr_account",
        "claude_bin": "claude_bin",
        "claude_model": "claude_model",
        "warn_invocations_5h": "warn_invocations_5h",
        "hard_invocations_5h": "hard_invocations_5h",
        "warn_tokens_5h": "warn_tokens_5h",
        "hard_tokens_5h": "hard_tokens_5h",
        "warn_invocations_week": "warn_invocations_week",
        "hard_invocations_week": "hard_invocations_week",
        "warn_tokens_week": "warn_tokens_week",
        "hard_tokens_week": "hard_tokens_week",
        "notify_channel": "notify_channel",
        "webhook_url": "webhook_url",
        "email_to": "email_to",
        "mock_ibkr": "mock_ibkr",
        "mock_claude": "mock_claude",
        "position_tags": "position_tags",
    }
    for src, dest in mapping.items():
        if src not in overlay:
            continue
        value = overlay[src]
        if dest in {"whitelist", "watchlist", "etf_symbols"} and value is not None:
            value = [str(s).upper() for s in value]
        if dest == "position_tags" and isinstance(value, dict):
            value = {str(k).upper(): str(v) for k, v in value.items()}
        setattr(cfg, dest, value)
    return cfg


def clone_config(cfg: AppConfig) -> AppConfig:
    return AppConfig(**{k: deepcopy(getattr(cfg, k)) for k in cfg.__dataclass_fields__})


class ConfigStore:
    """Always re-read settings.json so the guard sees UI changes immediately."""

    def __init__(self, base: AppConfig | None = None, *, root: Path = ROOT) -> None:
        self.root = root
        self.base = base or load_base_config(root=root)
        self.base.resolve()

    def current(self) -> AppConfig:
        cfg = clone_config(self.base)
        overlay = load_settings_overlay(cfg.settings_file)
        merge_overlay(cfg, overlay)
        cfg.resolve()
        return cfg

    def update(self, changes: dict[str, Any]) -> AppConfig:
        overlay = load_settings_overlay(self.base.settings_file)
        overlay.update(changes)
        save_settings_overlay(self.base.settings_file, overlay)
        return self.current()
