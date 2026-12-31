from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

from ibkr_engine import features, prompts
from ibkr_engine.clock import FrozenClock
from ibkr_engine.config import load_config
from ibkr_engine.ib.fake import FakeBroker
from ibkr_engine.ib.safe_client import SafeBroker
from ibkr_engine.models import AccountPnL, Position, Quote
from ibkr_engine.notify import WebhookNotifier
from ibkr_engine.runtime import Engine
from ibkr_engine.state_machine import EngineStore
from helpers import enabled_example_strategy
from old_gateway_desk import wrap


ROOT = Path(__file__).resolve().parents[1]
STRATEGY = ROOT / "config" / "example_strategy.yaml"


@pytest.fixture(autouse=True)
def isolate_from_deployment_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """测试不得读部署机上的真 .env / 钥匙串 / 进程环境。

    Mac mini 上引擎目录里会有 ACCOUNT_MODE=live、IB_PORT=4001 的 .env。
    若不隔离，设 paper 的用例会和 4001 冲突。
    """
    for key in list(os.environ):
        if key.startswith("IBKR_ENGINE_") or key.startswith("IB_") or key in {"GEMINI_API_KEY", "GOOGLE_API_KEY"}:
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("IBKR_ENGINE_LOAD_DOTENV", "0")
    monkeypatch.setenv("IBKR_ENGINE_NEWS_MONITOR_DISABLE", "1")
    monkeypatch.setattr("ibkr_engine.config.hydrate_keychain_into_environ", lambda *a, **k: None)
    monkeypatch.setattr("ibkr_engine.secrets.read_keychain", lambda *a, **k: None)
    monkeypatch.setattr("ibkr_engine.secrets._keychain_available", lambda: False)
    monkeypatch.setattr("ibkr_engine.secrets.hydrate_keychain_into_environ", lambda *a, **k: None)


@pytest.fixture(autouse=True)
def old_gateways_as_desk():
    """老测试直接塞假网关，这里替它们包成下单程序的接头。自己一份，不会被测试里的 undo 撤掉。"""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("ibkr_engine.trading.submit.resolve_order_client", wrap)
        yield


@pytest.fixture(autouse=True)
def _reset_prompts_runtime():
    prompts.reset_runtime_state()
    features.reset_runtime_state()
    yield
    prompts.reset_runtime_state()
    features.reset_runtime_state()


@pytest.fixture
def two_person_ledger(monkeypatch: pytest.MonkeyPatch) -> None:
    """拆分前的老库：「我」+「合作」两人，起始日 2026-11-27。新库默认只有一个人。"""
    monkeypatch.setattr("ibkr_engine.owner_defaults.NEW_DB_PROFILE", "two_person")


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(datetime(2026, 10, 3, 16, 0, tzinfo=timezone.utc))


@pytest.fixture
def env_tokens(isolate_from_deployment_env, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IBKR_ENGINE_LOAD_DOTENV", "0")
    monkeypatch.setenv("IBKR_ENGINE_NEWS_MONITOR_DISABLE", "1")
    monkeypatch.setenv("IBKR_ENGINE_PANEL_AUTH", "token")
    monkeypatch.setenv("IBKR_ENGINE_PANEL_TOKEN", "panel-test-token")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_ENABLED", "1")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_TOKEN", "asst-test-token")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_HMAC_SECRET", "hmac-test-secret")
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "paper")
    monkeypatch.delenv("IBKR_ENGINE_IB_PORT", raising=False)
    monkeypatch.setenv("IBKR_ENGINE_ALLOW_MISSING_TOKENS", "0")


@pytest.fixture
def cfg(tmp_path: Path, env_tokens: None, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("IBKR_ENGINE_WATCHLIST_PANEL", str(tmp_path / "watchlist_panel.json"))
    return load_config(data_dir=tmp_path, load_dotenv=False)


@pytest.fixture
def fake() -> FakeBroker:
    broker = FakeBroker(
        quotes=[
            Quote("AAPL", 265598, last=190.0, bid=189.9, ask=190.1),
        ],
        positions=[Position("AAPL", 265598, qty=0.0, market_price=190.0)],
        pnl=AccountPnL(daily_pnl=0.0, unrealized_pnl=0.0, realized_pnl=0.0, net_liquidation=100000),
        readonly_confirmed=False,
    )
    return broker


@pytest.fixture
def store(cfg, clock) -> EngineStore:
    return EngineStore.open(cfg.sqlite_path, clock=clock)


@pytest.fixture
def engine(cfg, store, fake, clock) -> Engine:
    return Engine(
        cfg,
        store,
        SafeBroker(fake),
        enabled_example_strategy(cfg.data_dir / "example_enabled.yaml"),
        notifier=WebhookNotifier("", ""),
        clock=clock,
    )
