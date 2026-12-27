"""首次配置向导的后端（ADR-0038）：读现状、校验后写个人设置、存密钥。

- 只写 ``user/engine.yaml`` 里白名单内的几项，密钥只进系统钥匙串。
- 不写环境变量、不碰下单开关。环境变量固定住的项，网页只显示、不改。
- 写之前用 load_config 按同一套规则试读一遍。试读不过就不写，否则下次会启动不了，也没有页面可改。
"""

from __future__ import annotations

import os
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Any

import yaml

from ibkr_engine.config import ConfigError, EngineConfig, _default_port, load_config
from ibkr_engine.constants import LOCAL_HOSTS, PORT_GATEWAY_LIVE, PORT_GATEWAY_PAPER, PORT_TWS_LIVE, PORT_TWS_PAPER
from ibkr_engine.personal import (
    DEFAULT_ENGINE_YAML,
    LAYOUT_FILE,
    live_view_confirmed,
    read_user_settings,
    save_setup_state,
    set_live_view_confirmed,
    setup_state,
    system_timezone_name,
    user_dir,
    write_user_settings,
)
from ibkr_engine.secrets import (
    KEYCHAIN_MAP,
    has_keychain,
    keychain_problem,
    loaded_from_keychain,
    save_secret,
)

STEPS = ("welcome", "mode", "gateway", "timezone", "people", "flex", "ai", "finish")
_CONFIG_ENV = {
    "mode": "IBKR_ENGINE_ACCOUNT_MODE",
    "terminal": "IBKR_ENGINE_IB_TERMINAL",
    "host": "IBKR_ENGINE_IB_HOST",
    "port": "IBKR_ENGINE_IB_PORT",
    "client_id": "IBKR_ENGINE_IB_CLIENT_ID",
    "timezone": "IBKR_ENGINE_DISPLAY_TIMEZONE",
}
# 网页能存的密钥。环境变量里还有哪些别名也算「已配置」。
_SECRETS = {"flex-token": (), "gemini-api-key": ("GEMINI_API_KEY", "GOOGLE_API_KEY")}
_STANDARD_PORTS = {PORT_GATEWAY_LIVE, PORT_GATEWAY_PAPER, PORT_TWS_LIVE, PORT_TWS_PAPER}
_MAX_CLIENT_ID = 999_999
LIVE_CONFIRM_TEXT = "只看实盘"
_write_lock = threading.Lock()


class SetupError(ValueError):
    """给人看的错误，直接显示在向导里。"""


def _env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def _uses_custom_file(cfg: EngineConfig) -> bool:
    return Path(cfg.config_path).resolve() != DEFAULT_ENGINE_YAML.resolve()


def _locked(cfg: EngineConfig) -> dict[str, bool]:
    whole = _uses_custom_file(cfg)
    return {key: whole or bool(_env(env)) for key, env in _CONFIG_ENV.items()}


def _saved_config(cfg: EngineConfig) -> EngineConfig:
    """按现在存着的设置，下次启动会是什么样。"""
    return load_config(cfg.config_path, data_dir=cfg.data_dir, load_dotenv=False)


def _try_config(cfg: EngineConfig, settings: dict[str, Any], live_view: bool) -> EngineConfig:
    with tempfile.TemporaryDirectory(prefix="hetian-setup-") as tmp:
        home = user_dir(tmp)
        home.mkdir()
        (home / "engine.yaml").write_text(yaml.safe_dump(settings, allow_unicode=True), encoding="utf-8")
        layout = user_dir(cfg.data_dir) / LAYOUT_FILE
        if layout.is_file():
            shutil.copy2(layout, home / LAYOUT_FILE)
        set_live_view_confirmed(tmp, live_view)
        return load_config(cfg.config_path, data_dir=Path(tmp), load_dotenv=False)


def _restart_needed(running: EngineConfig, saved: EngineConfig) -> bool:
    keys = (
        "account_mode", "ib_host", "ib_port", "ib_terminal", "ib_client_id", "master_client_id",
        "display_timezone", "flex_token",
    )
    return any(getattr(running, k) != getattr(saved, k) for k in keys)


def _secret_status(entry: str) -> dict[str, Any]:
    env_name = KEYCHAIN_MAP[entry]
    from_env = (_env(env_name) and not loaded_from_keychain(env_name)) or any(_env(a) for a in _SECRETS[entry])
    if from_env:
        return {"configured": True, "source": "env"}
    if has_keychain(entry):
        return {"configured": True, "source": "keychain"}
    return {"configured": False, "source": ""}


def _switch_problem(engine: Any) -> str:
    """净值按天存、报告不分账户：模拟盘和实盘记进同一个账本会算错盈亏，且拆不开。"""
    store = engine.store
    if not store.list_observed_executions() and not store.list_daily_nav():
        return ""
    have, other = ("模拟盘", "实盘") if engine.cfg.is_paper else ("实盘", "模拟盘")
    return f"这份账本里已经有{have}的净值或成交，和{other}混在一起会算错盈亏，所以这里不能换成{other}。"


def setup_status(engine: Any) -> dict[str, Any]:
    cfg = engine.cfg
    saved = _saved_config(cfg)
    state = setup_state(cfg.data_dir) or {}
    updater = getattr(engine, "auto_updater", None)
    store = engine.store
    return {
        "ok": True,
        "pending": state.get("status") == "pending",
        "step": state.get("step") if state.get("step") in STEPS else STEPS[0],
        "settings": {
            "mode": saved.account_mode,
            "live_view_only": saved.live_view_only,
            "terminal": saved.ib_terminal,
            "host": saved.ib_host,
            "port": saved.ib_port,
            "client_id": saved.ib_client_id,
            "timezone": saved.display_timezone,
        },
        "locked": _locked(cfg),
        "running_mode": cfg.account_mode,
        "switch_problem": _switch_problem(engine),
        "trading_enabled": bool(cfg.trading_enabled),
        "connected": bool(engine.broker.is_connected()),
        "system_timezone": system_timezone_name(),
        "secret_problem": keychain_problem(),
        "secrets": {entry: _secret_status(entry) for entry in _SECRETS},
        "flex": {
            "query_id": store.get_meta("flex.query_id") or "",
            "trade_confirm_query_id": store.get_meta("flex.trade_confirm_query_id") or "",
        },
        "restart_needed": _restart_needed(cfg, saved),
        "restart_supported": getattr(updater, "_restart_cb", None) is not None,
    }


def _whole_number(value: Any, label: str, low: int, high: int) -> int:
    text = str(value if value is not None else "").strip()
    if not text.isdigit() or not low <= int(text) <= high:
        raise SetupError(f"{label}要填 {low} 到 {high} 之间的整数。")
    return int(text)


def check_endpoint(cfg: EngineConfig, body: dict[str, Any]) -> tuple[str, int, int]:
    host = str(body.get("host") or "").strip()
    if host not in LOCAL_HOSTS:
        raise SetupError("只能连接本机上的 IB Gateway / TWS，地址请填 127.0.0.1。")
    port = _whole_number(body.get("port"), "端口", 1024, 65535)
    if port == cfg.panel_port:
        raise SetupError(f"{port} 是本面板自己的端口，请填 IB Gateway / TWS 的端口。")
    return host, port, _whole_number(body.get("client_id"), "client id ", 1, _MAX_CLIENT_ID)


def save_settings(engine: Any, body: dict[str, Any]) -> list[str]:
    """body 可带 mode / terminal / host+port+client_id / timezone。返回这次写了哪几项。"""
    cfg = engine.cfg
    if _uses_custom_file(cfg):
        raise SetupError("面板启动时指定了单独的配置文件，网页里不能改这些设置。")
    locked = _locked(cfg)
    asked = [k for k in _CONFIG_ENV if k in body]
    with _write_lock:
        before = _saved_config(cfg)
        settings = read_user_settings(cfg.data_dir)
        account = dict(settings.get("account") or {})
        web = dict(settings.get("web") or {})
        live_view = live_view_confirmed(cfg.data_dir)
        mode = before.account_mode
        if "mode" in asked and body.get("mode") != mode:
            if locked["mode"]:
                raise SetupError("账户模式由启动时的环境变量固定，网页里不能改。")
            mode = str(body.get("mode") or "")
            if mode != cfg.account_mode and (problem := _switch_problem(engine)):
                raise SetupError(problem)
            if mode == "live":
                if str(body.get("confirm") or "").strip() != LIVE_CONFIRM_TEXT:
                    raise SetupError(f"要看实盘，请在确认框里输入「{LIVE_CONFIRM_TEXT}」。")
            elif mode != "paper":
                raise SetupError("账户模式只能选模拟盘或实盘。")
            account["mode"] = mode
            live_view = mode == "live"
        if "port" in asked:
            host, port, client_id = check_endpoint(cfg, body)
            terminal = str(body.get("terminal") or before.ib_terminal)
            if terminal not in {"ibgateway", "tws"}:
                raise SetupError("程序类型只能是 IB Gateway 或 TWS。")
            if not locked["terminal"]:
                _put(account, "terminal", terminal, before.ib_terminal)
            if not locked["host"]:
                _put(account, "host", host, before.ib_host)
            if not locked["port"]:
                # 等于这种组合的默认端口就留空，以后换模式时端口会自动跟着换。
                default = _default_port(mode, before.ib_terminal if locked["terminal"] else terminal)
                if port != default:
                    account["port"] = port
                elif account.get("port"):
                    account["port"] = None
            if not locked["client_id"] and client_id != before.ib_client_id:
                account["client_id"] = client_id
                if before.master_client_id == before.ib_client_id:
                    account["master_client_id"] = client_id
        elif "mode" in asked and mode != before.account_mode and account.get("port") in _STANDARD_PORTS:
            account["port"] = None
        if "timezone" in asked and not locked["timezone"]:
            _put(web, "display_timezone", str(body.get("timezone") or "").strip(), before.display_timezone)
        for key, section in (("account", account), ("web", web)):
            if section:
                settings[key] = section
        try:
            planned = _try_config(cfg, settings, live_view)
        except ConfigError as exc:
            raise SetupError(str(exc)) from exc
        if "mode" in asked and planned.account_mode != body.get("mode"):
            raise SetupError("账户模式没有改成功，请检查启动时的环境变量。")
        if live_view != live_view_confirmed(cfg.data_dir):
            set_live_view_confirmed(cfg.data_dir, live_view)
        write_user_settings(cfg.data_dir, settings)
    return [k for k in asked if not locked[k]]


def _put(section: dict[str, Any], key: str, value: Any, current: Any) -> None:
    """和现在生效的一样就不写，个人设置里只留真正改过的项。"""
    if value != current:
        section[key] = value


def save_wizard_secret(name: str, value: str) -> None:
    if name not in _SECRETS:
        raise SetupError("不认识的密钥名称。")
    text = value.strip()
    if not 8 <= len(text) <= 512 or not text.isascii() or not text.isprintable() or " " in text:
        raise SetupError("这不像一个有效的密钥。请重新复制，注意不要带空格或换行。")
    if _secret_status(name)["source"] == "env":
        raise SetupError("这个密钥由环境变量提供，网页里不能改。")
    save_secret(name, text)


def save_flex_queries(engine: Any, body: dict[str, Any]) -> None:
    if _saved_config(engine.cfg).account_mode != "live":
        raise SetupError("模拟盘不使用 Flex 对账单。改成实盘后再填。")
    ids = {}
    for key, label in (("query_id", "Activity 查询编号"), ("trade_confirm_query_id", "成交确认查询编号")):
        text = str(body.get(key) or "").strip()
        if text and not (text.isascii() and text.isdigit() and 4 <= len(text) <= 12):
            raise SetupError(f"{label}是 4 到 12 位数字。")
        ids[key] = text
    # 留空表示这次不填，不清掉已有的。
    for key, text in ids.items():
        if text:
            engine.store.set_meta(f"flex.{key}", text)
    engine._flex_client = None


def save_progress(engine: Any, *, step: str = "", done: bool = False) -> None:
    if step and step not in STEPS:
        raise SetupError("未知步骤。")
    save_setup_state(engine.cfg.data_dir, step=step or None, status="done" if done else None)


def request_restart(engine: Any) -> None:
    updater = getattr(engine, "auto_updater", None)
    if getattr(updater, "_restart_cb", None) is None:
        raise SetupError("当前启动方式不支持自动重启，请手动关掉面板再打开。")
    busy, reason = updater.check_trading_busy(engine)
    if busy:
        raise SetupError(f"{reason}，等它结束再重启。")
    updater._schedule_restart()

