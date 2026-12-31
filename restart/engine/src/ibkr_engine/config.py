"""引擎配置加载器：合并程序默认、个人目录 engine.yaml、环境变量与 macOS Keychain 密钥，强制隔离实盘/模拟盘开关。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from ibkr_engine.constants import (
    ACCOUNT_MODE_ZH_LIVE,
    ACCOUNT_MODE_ZH_PAPER,
    DEFAULT_CLIENT_ID,
    DEFAULT_CUSHION_ORANGE,
    DEFAULT_CUSHION_RED,
    DEFAULT_CUSHION_YELLOW,
    DEFAULT_FARM_DOWN_ALARM_SEC,
    DEFAULT_FLEX_FAIL_BACKOFF_SEC,
    DEFAULT_FLEX_FETCH_AFTER_ET,
    DEFAULT_FLEX_POLL_ATTEMPTS,
    DEFAULT_FLEX_POLL_SEC,
    DEFAULT_FLEX_TIMEOUT_SEC,
    DEFAULT_DRAFT_COOLDOWN_SEC,
    DEFAULT_DRAFT_TTL_MIN,
    DEFAULT_GREEKS_MAX_SUBS,
    DEFAULT_MAX_DRAFTS_PER_DAY,
    DEFAULT_QUOTE_MAX_AGE_SEC,
    DEFAULT_OPTION_EXPIRY_ALERT_DAYS,
    DEFAULT_PRICE_DEVIATION_PCT,
    DEFAULT_PACING_PER_MIN,
    DEFAULT_PACING_PER_SEC,
    DEFAULT_EXECUTIONS_LOOKBACK_HOURS,
    DEFAULT_RECONCILE_SEC,
    EXECUTIONS_LOOKBACK_HOURS_MAX,
    EXECUTIONS_LOOKBACK_HOURS_MIN,
    RECONCILE_SEC_MAX,
    RECONCILE_SEC_MIN,
    LOCAL_HOSTS,
    PANEL_AUTH_TAILSCALE,
    PANEL_AUTH_TOKEN,
    PANEL_AUTH_VALUES,
    PORT_GATEWAY_LIVE,
    PORT_GATEWAY_PAPER,
    PORT_TWS_LIVE,
    PORT_TWS_PAPER,
)
from ibkr_engine.display_tz import LEGACY_DISPLAY_TIMEZONE, resolve_display_timezone
from ibkr_engine.account_ledger import provisional_mode
from ibkr_engine.models import AUTO_TRADE_CLIENT_IDS
from ibkr_engine.personal import (
    DEFAULT_ENGINE_YAML,
    PersonalDirError,
    content_path,
    read_engine_settings,
    read_user_settings,
    setup_state,
    system_timezone_name,
    user_dir,
)
from ibkr_engine.secrets import KEYCHAIN_MAP, drop_keychain_env, hydrate_keychain_into_environ, resolve_secret

ENGINE_ROOT = Path(__file__).resolve().parents[2]


class ConfigError(RuntimeError):
    pass


def _default_port(mode: str, terminal: str) -> int:
    term = (terminal or "ibgateway").strip().lower()
    if mode == "live":
        return PORT_TWS_LIVE if term == "tws" else PORT_GATEWAY_LIVE
    return PORT_TWS_PAPER if term == "tws" else PORT_GATEWAY_PAPER


def _as_int(value: Any, default: int) -> int:
    if value is None or value == "":
        return default
    return int(value)


def _as_float(value: Any, default: float) -> float:
    if value is None or value == "":
        return default
    return float(value)


def _as_bool(value: Any, default: bool) -> bool:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip("'").strip('"')
        if key and key not in os.environ:
            os.environ[key] = val


def _nested(raw: dict[str, Any], *keys: str, default: Any = None) -> Any:
    cur: Any = raw
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    return cur


@dataclass(frozen=True)
class EngineConfig:
    account_mode: str
    ib_host: str
    ib_port: int
    ib_terminal: str
    ib_client_id: int
    master_client_id: int
    cushion_yellow: float
    cushion_orange: float
    cushion_red: float
    option_expiry_alert_days: int
    greeks_max_subs: int
    daily_report_after_et: str
    flex_query_id: str
    flex_token: str
    flex_fetch_after_et: str
    flex_poll_sec: float
    flex_poll_attempts: int
    flex_timeout_sec: float
    flex_fail_backoff_sec: float
    panel_host: str
    panel_port: int
    panel_auth: str
    tailscale_allowed_logins: tuple[str, ...]
    login_rate_per_minute: int
    assistant_replay_window_sec: int
    assistant_rate_per_minute: int
    log_retain_days: int
    heartbeat_sec: float
    reconnect_initial_sec: float
    reconnect_max_sec: float
    pacing_per_sec: float
    pacing_per_min: float
    tick_sec: float
    reconcile_sec: float
    executions_refresh_sec: float
    open_orders_refresh_sec: float
    executions_full_replay: bool
    executions_lookback_hours: float
    gateway_timezone: str
    farm_down_alarm_sec: float
    gateway_restart_window: str
    strategy_yaml: Path
    stock_picks_path: Path
    universe_largecap_path: Path
    company_names_path: Path
    watchlist_panel_path: Path
    data_dir: Path
    log_dir: Path
    sqlite_path: Path
    panel_token: str
    assistant_token: str
    assistant_hmac_secret: str
    webhook_url: str
    webhook_secret: str
    grokbot_webhook_url: str
    grokbot_webhook_key: str
    grokbot_header_name: str
    grokbot_header_template: str
    panel_public_url: str
    max_drafts_per_day: int
    draft_ttl_min: int
    draft_cooldown_sec: int
    quote_max_age_sec: float
    trading_enabled: bool
    price_deviation_pct: float
    allow_missing_tokens: bool
    read_only_required: bool
    config_path: Path
    paper_allow_non_live_quote: bool = False
    assistant_enabled: bool = False
    display_timezone: str = LEGACY_DISPLAY_TIMEZONE
    # 新安装：模拟盘或实盘跟着 Gateway 登录的账户走，account_mode 是当前账本的种类（见 account_ledger）。
    follow_account: bool = False
    # 合天自己连盈透用的编号，只看不发。手动单归 ib_client_id，由下单程序占着。
    ib_view_client_id: int = 0

    @property
    def is_paper(self) -> bool:
        return self.account_mode != "live"

    @property
    def account_mode_zh(self) -> str:
        """给人看的模式。live 一律「真实」。不再显示「真实·可下单」。"""
        if self.is_paper:
            return ACCOUNT_MODE_ZH_PAPER
        return ACCOUNT_MODE_ZH_LIVE

    @property
    def account_mode_banner(self) -> str:
        """状态页上的模式样式。paper 蓝，live 灰。不再用琥珀色「可下单」。"""
        if self.is_paper:
            return "paper"
        return "live"

    @property
    def panel_access_zh(self) -> str:
        if self.panel_auth == PANEL_AUTH_TAILSCALE:
            return "Tailscale 内网免登录"
        return "内网直接打开"

    def require_tokens(self) -> None:
        if self.allow_missing_tokens:
            return
        missing: list[str] = []
        if self.assistant_enabled and not self.assistant_token and not self.assistant_hmac_secret:
            missing.append("IBKR_ENGINE_ASSISTANT_TOKEN 或 IBKR_ENGINE_ASSISTANT_HMAC_SECRET")
        if missing:
            raise ConfigError("缺少密钥，拒绝启动：" + "；".join(missing))


def resolve_panel_auth(yaml_val: str | None, env_val: str | None) -> str:
    """环境变量优先；都没写则 token（代码默认，打开面板不校验登录）。"""
    e = (env_val or "").strip().lower()
    if e:
        if e not in PANEL_AUTH_VALUES:
            raise ConfigError(f"IBKR_ENGINE_PANEL_AUTH 只能是 token 或 tailscale，收到 {e!r}")
        return e
    y = (yaml_val or PANEL_AUTH_TOKEN).strip().lower()
    if y not in PANEL_AUTH_VALUES:
        raise ConfigError(f"web.panel_auth 只能是 token 或 tailscale，收到 {y!r}")
    return y


def _parse_logins(raw: Any) -> tuple[str, ...]:
    if raw is None or raw == "":
        return ()
    if isinstance(raw, str):
        parts = [p.strip() for p in raw.replace(";", ",").split(",")]
        return tuple(p for p in parts if p)
    if isinstance(raw, (list, tuple)):
        return tuple(str(x).strip() for x in raw if str(x).strip())
    return ()


def resolve_account_mode(yaml_mode: str | None, env_mode: str | None) -> str:
    """只有 yaml 和 env 都明确写 live 才是 live；其余一律 paper。"""
    y = (yaml_mode or "paper").strip().lower()
    e = (env_mode or "").strip().lower()
    if y == "live" and e == "live":
        return "live"
    return "paper"


def resolve_data_dir(data_dir: Path | str | None = None) -> Path:
    """数据目录：命令行 > 环境变量（含 .env）> 程序目录下的 data。"""
    if _should_load_dotenv(None):
        _load_dotenv(ENGINE_ROOT / ".env")
    return Path(data_dir or os.environ.get("IBKR_ENGINE_DATA_DIR") or (ENGINE_ROOT / "data"))


def _follows_account(path: Path, data: Path, env_mode: str | None) -> bool:
    """只有新安装，而且谁都没写过账户模式，才跟着 Gateway 登录的账户走。"""
    if (env_mode or "").strip() or path.resolve() != DEFAULT_ENGINE_YAML.resolve() or setup_state(data) is None:
        return False
    return not _nested(read_user_settings(data), "account", "mode")


def _should_load_dotenv(explicit: bool | None) -> bool:
    if explicit is not None:
        return bool(explicit)
    # 测试夹具设 IBKR_ENGINE_LOAD_DOTENV=0，避免读到部署机上的真 .env。
    return (os.environ.get("IBKR_ENGINE_LOAD_DOTENV") or "1").strip() != "0"


def load_config(
    config_path: Path | None = None,
    *,
    data_dir: Path | None = None,
    allow_missing_tokens: bool | None = None,
    load_dotenv: bool | None = None,
    dotenv_path: Path | None = None,
) -> EngineConfig:
    root = ENGINE_ROOT
    path = Path(config_path) if config_path else DEFAULT_ENGINE_YAML
    should_dotenv = _should_load_dotenv(load_dotenv)
    if should_dotenv:
        _load_dotenv(dotenv_path if dotenv_path is not None else root / ".env")

    data = Path(data_dir or os.environ.get("IBKR_ENGINE_DATA_DIR") or (root / "data"))
    try:
        raw = read_engine_settings(path, data)
    except PersonalDirError as exc:
        raise ConfigError(str(exc)) from exc

    yaml_mode = str(_nested(raw, "account", "mode", default="paper") or "paper")
    env_mode = os.environ.get("IBKR_ENGINE_ACCOUNT_MODE")
    follow = _follows_account(path, data, env_mode)
    mode = provisional_mode(data) if follow else resolve_account_mode(yaml_mode, env_mode)
    if follow and mode == "paper":
        drop_keychain_env(KEYCHAIN_MAP["flex-token"])
    if should_dotenv:
        if mode == "live":
            hydrate_keychain_into_environ()
        else:
            # paper 模式硬跳过 flex-token，防止将实盘钥匙串凭据注入模拟盘环境。
            hydrate_keychain_into_environ(
                [(entry, env) for entry, env in KEYCHAIN_MAP.items() if entry != "flex-token"]
            )

    terminal = (
        os.environ.get("IBKR_ENGINE_IB_TERMINAL")
        or str(_nested(raw, "account", "terminal", default="ibgateway") or "ibgateway")
    ).strip().lower()
    if terminal not in {"ibgateway", "tws"}:
        raise ConfigError(f"不支持的终端类型：{terminal}")

    host = (
        os.environ.get("IBKR_ENGINE_IB_HOST")
        or str(_nested(raw, "account", "host", default="127.0.0.1") or "127.0.0.1")
    ).strip()
    if host not in LOCAL_HOSTS:
        raise ConfigError(f"只允许连接本机 IB Gateway/TWS，拒绝 {host!r}")

    port_env = os.environ.get("IBKR_ENGINE_IB_PORT")
    port_yaml = _nested(raw, "account", "port", default=None)
    if port_env:
        port = int(port_env)
    elif port_yaml:
        port = int(port_yaml)
    else:
        # 跟随账户时端口不能跟着模式变：否则认出实盘后重启，会自己去连没人填过的实盘端口。
        port = _default_port("paper" if follow else mode, terminal)

    if follow:
        pass
    elif mode == "paper" and port in {PORT_GATEWAY_LIVE, PORT_TWS_LIVE}:
        raise ConfigError(f"paper 模式不能使用实盘端口 {port}")
    elif mode == "live" and port in {PORT_GATEWAY_PAPER, PORT_TWS_PAPER}:
        raise ConfigError(f"live 模式不能使用模拟端口 {port}")

    log_dir = Path(os.environ.get("IBKR_ENGINE_LOG_DIR") or (data / "logs"))
    sqlite_path = data / "engine.db"

    def _file(env_name: str, yaml_key: str, default: Path) -> Path:
        chosen = os.environ.get(env_name) or _nested(raw, "engine", yaml_key)
        return (root / chosen) if chosen else default

    strategy = _file("IBKR_ENGINE_STRATEGY_YAML", "strategy_yaml", content_path(data, "order_rules.yaml"))
    picks_raw = _file("IBKR_ENGINE_STOCK_PICKS_JSON", "stock_picks_json", content_path(data, "stock_picks.json"))
    universe_raw = _file(
        "IBKR_ENGINE_UNIVERSE_LARGECAP_JSON", "universe_largecap_json", root / "config" / "universe_largecap_hv.json"
    )
    names_raw = _file("IBKR_ENGINE_COMPANY_NAMES_ZH", "company_names_zh", root / "config" / "company_names_zh.yaml")
    # 关注名单会被面板写回，只能落在个人目录，不落在程序目录。
    watch_raw = _file("IBKR_ENGINE_WATCHLIST_PANEL", "watchlist_panel", user_dir(data) / "watchlist_panel.json")

    panel_host = (
        os.environ.get("IBKR_ENGINE_PANEL_HOST")
        or str(_nested(raw, "panel", "host", default="127.0.0.1") or "127.0.0.1")
    ).strip()
    if panel_host not in LOCAL_HOSTS:
        raise ConfigError(f"面板只允许绑定回环地址，拒绝 {panel_host!r}")

    panel_auth = resolve_panel_auth(
        _nested(raw, "web", "panel_auth", default=None),
        os.environ.get("IBKR_ENGINE_PANEL_AUTH"),
    )
    # .env / 环境变量非空时覆盖 yaml。测试夹具会清掉 IBKR_ENGINE_*，不会读到部署机名单。
    allowed_env = os.environ.get("IBKR_ENGINE_TAILSCALE_ALLOWED_LOGINS")
    if allowed_env is not None and allowed_env.strip() != "":
        allowed_logins = _parse_logins(allowed_env)
    else:
        allowed_logins = _parse_logins(_nested(raw, "web", "tailscale_allowed_logins", default=()))

    insecure = os.environ.get("IBKR_ENGINE_ALLOW_MISSING_TOKENS", "") == "1"
    if allow_missing_tokens is None:
        allow_missing_tokens = insecure

    client_id = _as_int(
        os.environ.get("IBKR_ENGINE_IB_CLIENT_ID") or _nested(raw, "account", "client_id"),
        DEFAULT_CLIENT_ID,
    )
    master = _as_int(
        os.environ.get("IBKR_ENGINE_MASTER_CLIENT_ID") or _nested(raw, "account", "master_client_id"),
        client_id,
    )
    if client_id == 0 or master == 0:
        raise ConfigError("account.client_id / master_client_id 不能是 0（会绑定 TWS 手工单）")
    taken = {0, 71, 72, *AUTO_TRADE_CLIENT_IDS, client_id}
    free = next(n for n in range(client_id + 10, client_id + 20) if n not in taken)
    view = _as_int(os.environ.get("IBKR_ENGINE_IB_VIEW_CLIENT_ID") or _nested(raw, "account", "view_client_id"), free)
    if view in taken:
        raise ConfigError(f"account.view_client_id 不能是 {view}：这个编号要留给下单用")
    reconcile = _as_float(
        os.environ.get("IBKR_ENGINE_RECONCILE_SEC") or _nested(raw, "ib", "reconcile_sec"),
        DEFAULT_RECONCILE_SEC,
    )
    # 允许 30–60 秒。配得更短或更长都收到边界，避免打太勤或又退回 5 分钟。
    if reconcile < RECONCILE_SEC_MIN:
        reconcile = RECONCILE_SEC_MIN
    elif reconcile > RECONCILE_SEC_MAX:
        reconcile = RECONCILE_SEC_MAX
    full_env = os.environ.get("IBKR_ENGINE_EXECUTIONS_FULL_REPLAY")
    if full_env is not None and full_env.strip() != "":
        full_replay = _as_bool(full_env, False)
    else:
        full_replay = _as_bool(_nested(raw, "ib", "executions_full_replay"), False)
    lookback = _as_float(
        os.environ.get("IBKR_ENGINE_EXECUTIONS_LOOKBACK_HOURS")
        or _nested(raw, "ib", "executions_lookback_hours"),
        DEFAULT_EXECUTIONS_LOOKBACK_HOURS,
    )
    if lookback < EXECUTIONS_LOOKBACK_HOURS_MIN:
        lookback = EXECUTIONS_LOOKBACK_HOURS_MIN
    elif lookback > EXECUTIONS_LOOKBACK_HOURS_MAX:
        lookback = EXECUTIONS_LOOKBACK_HOURS_MAX
    gateway_timezone = str(
        os.environ.get("IBKR_ENGINE_GATEWAY_TIMEZONE")
        or _nested(raw, "ib", "gateway_timezone", default="")
        or system_timezone_name()
    ).strip()
    try:
        ZoneInfo(gateway_timezone)
    except Exception as exc:
        raise ConfigError(f"ib.gateway_timezone 无法识别：{gateway_timezone}") from exc

    try:
        display_timezone = resolve_display_timezone(_nested(raw, "web", "display_timezone", default=""), data)
    except ValueError as exc:
        raise ConfigError(str(exc)) from exc

    cfg = EngineConfig(
        account_mode=mode,
        ib_host=host,
        ib_port=port,
        ib_terminal=terminal,
        ib_client_id=client_id,
        master_client_id=master,
        ib_view_client_id=view,
        cushion_yellow=_as_float(_nested(raw, "risk", "cushion_yellow"), DEFAULT_CUSHION_YELLOW),
        cushion_orange=_as_float(_nested(raw, "risk", "cushion_orange"), DEFAULT_CUSHION_ORANGE),
        cushion_red=_as_float(_nested(raw, "risk", "cushion_red"), DEFAULT_CUSHION_RED),
        option_expiry_alert_days=_as_int(
            _nested(raw, "risk", "option_expiry_alert_days"), DEFAULT_OPTION_EXPIRY_ALERT_DAYS
        ),
        greeks_max_subs=_as_int(_nested(raw, "ib", "greeks_max_subs"), DEFAULT_GREEKS_MAX_SUBS),
        daily_report_after_et=str(_nested(raw, "engine", "daily_report_after_et", default="16:00") or "16:00"),
        flex_query_id=(
            str(
                os.environ.get("IBKR_ENGINE_FLEX_QUERY_ID")
                or _nested(raw, "flex", "query_id", default="")
                or ""
            ).strip()
            if mode == "live"
            else ""
        ),
        flex_token=(
            resolve_secret("IBKR_ENGINE_FLEX_TOKEN", "flex-token")
            if mode == "live"
            else ""
        ),
        flex_fetch_after_et=str(
            os.environ.get("IBKR_ENGINE_FLEX_FETCH_AFTER_ET")
            or _nested(raw, "flex", "fetch_after_et", default=DEFAULT_FLEX_FETCH_AFTER_ET)
            or DEFAULT_FLEX_FETCH_AFTER_ET
        ),
        flex_poll_sec=_as_float(_nested(raw, "flex", "poll_sec"), DEFAULT_FLEX_POLL_SEC),
        flex_poll_attempts=_as_int(_nested(raw, "flex", "poll_attempts"), DEFAULT_FLEX_POLL_ATTEMPTS),
        flex_timeout_sec=_as_float(_nested(raw, "flex", "timeout_sec"), DEFAULT_FLEX_TIMEOUT_SEC),
        flex_fail_backoff_sec=_as_float(
            _nested(raw, "flex", "fail_backoff_sec"), DEFAULT_FLEX_FAIL_BACKOFF_SEC
        ),
        panel_host=panel_host,
        panel_port=_as_int(
            os.environ.get("IBKR_ENGINE_PANEL_PORT") or _nested(raw, "panel", "port"),
            8787,
        ),
        panel_auth=panel_auth,
        tailscale_allowed_logins=allowed_logins,
        login_rate_per_minute=_as_int(_nested(raw, "panel", "login_rate_per_minute"), 20),
        assistant_replay_window_sec=_as_int(_nested(raw, "assistant", "replay_window_sec"), 300),
        assistant_rate_per_minute=_as_int(_nested(raw, "assistant", "rate_per_minute"), 60),
        assistant_enabled=(
            _as_bool(os.environ.get("IBKR_ENGINE_ASSISTANT_ENABLED"), False)
            if (os.environ.get("IBKR_ENGINE_ASSISTANT_ENABLED") or "").strip() != ""
            else _as_bool(_nested(raw, "assistant", "enabled"), False)
        ),
        log_retain_days=_as_int(_nested(raw, "logging", "retain_days"), 30),
        heartbeat_sec=_as_float(_nested(raw, "ib", "heartbeat_sec"), 30),
        reconnect_initial_sec=_as_float(_nested(raw, "ib", "reconnect_initial_sec"), 1),
        reconnect_max_sec=_as_float(_nested(raw, "ib", "reconnect_max_sec"), 30),
        pacing_per_sec=_as_float(_nested(raw, "ib", "pacing_per_sec"), DEFAULT_PACING_PER_SEC),
        pacing_per_min=_as_float(_nested(raw, "ib", "pacing_per_min"), DEFAULT_PACING_PER_MIN),
        tick_sec=_as_float(_nested(raw, "engine", "tick_sec"), 2),
        reconcile_sec=reconcile,
        executions_refresh_sec=reconcile,
        open_orders_refresh_sec=reconcile,
        executions_full_replay=full_replay,
        executions_lookback_hours=lookback,
        gateway_timezone=gateway_timezone,
        farm_down_alarm_sec=_as_float(_nested(raw, "ib", "farm_down_alarm_sec"), DEFAULT_FARM_DOWN_ALARM_SEC),
        gateway_restart_window=str(_nested(raw, "ib", "gateway_restart", default="") or ""),
        strategy_yaml=strategy,
        stock_picks_path=picks_raw,
        universe_largecap_path=universe_raw,
        company_names_path=names_raw,
        watchlist_panel_path=watch_raw,
        data_dir=data,
        log_dir=log_dir,
        sqlite_path=sqlite_path,
        panel_token=resolve_secret("IBKR_ENGINE_PANEL_TOKEN", "panel-token"),
        assistant_token=resolve_secret("IBKR_ENGINE_ASSISTANT_TOKEN", "assistant-token"),
        assistant_hmac_secret=resolve_secret("IBKR_ENGINE_ASSISTANT_HMAC_SECRET", "assistant-hmac"),
        webhook_url=resolve_secret("IBKR_ENGINE_WEBHOOK_URL", "webhook-url"),
        webhook_secret=resolve_secret("IBKR_ENGINE_WEBHOOK_SECRET", "webhook-secret"),
        grokbot_webhook_url=resolve_secret("IBKR_ENGINE_GROKBOT_WEBHOOK_URL", "grokbot-webhook-url"),
        grokbot_webhook_key=resolve_secret("IBKR_ENGINE_GROKBOT_WEBHOOK_KEY", "grokbot-webhook-key"),
        grokbot_header_name=str(
            os.environ.get("IBKR_ENGINE_GROKBOT_HEADER_NAME")
            or _nested(raw, "grokbot", "header_name", default="Authorization")
            or "Authorization"
        ).strip(),
        grokbot_header_template=str(
            os.environ.get("IBKR_ENGINE_GROKBOT_HEADER_TEMPLATE")
            or _nested(raw, "grokbot", "header_template", default="Bearer {key}")
            or "Bearer {key}"
        ),
        panel_public_url=(os.environ.get("IBKR_ENGINE_PANEL_PUBLIC_URL") or "").strip(),
        max_drafts_per_day=_as_int(
            os.environ.get("IBKR_ENGINE_MAX_DRAFTS_PER_DAY") or _nested(raw, "drafts", "max_per_day"),
            DEFAULT_MAX_DRAFTS_PER_DAY,
        ),
        draft_ttl_min=_as_int(
            os.environ.get("IBKR_ENGINE_DRAFT_TTL_MIN") or _nested(raw, "drafts", "default_ttl_min"),
            DEFAULT_DRAFT_TTL_MIN,
        ),
        draft_cooldown_sec=_as_int(
            os.environ.get("IBKR_ENGINE_DRAFT_COOLDOWN_SEC") or _nested(raw, "drafts", "cooldown_sec"),
            DEFAULT_DRAFT_COOLDOWN_SEC,
        ),
        quote_max_age_sec=_as_float(
            os.environ.get("IBKR_ENGINE_QUOTE_MAX_AGE_SEC") or _nested(raw, "drafts", "quote_max_age_sec"),
            DEFAULT_QUOTE_MAX_AGE_SEC,
        ),
        # 仓库里的 yaml 不能把开关打开。环境变量没写时：跟随账户的新安装默认开，其余默认关。
        trading_enabled=_as_bool((os.environ.get("IBKR_ENGINE_TRADING_ENABLED") or "").strip(), follow),
        price_deviation_pct=_as_float(
            os.environ.get("IBKR_ENGINE_PRICE_DEVIATION_PCT")
            or _nested(raw, "trading", "price_deviation_pct"),
            DEFAULT_PRICE_DEVIATION_PCT,
        ),
        allow_missing_tokens=bool(allow_missing_tokens),
        read_only_required=bool(_nested(raw, "ib_read_only", "required", default=True)),
        config_path=path,
        display_timezone=display_timezone,
        follow_account=follow,
        paper_allow_non_live_quote=(
            mode == "paper"
            and _as_bool(os.environ.get("IBKR_ENGINE_PAPER_ALLOW_NON_LIVE_QUOTE"), False)
        ),
    )
    return cfg
