"""新安装跟随 Gateway 登录的账户，实盘和模拟盘分开记账（ADR-0038）。账号、金额全部虚构，不连网。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from helpers import write_user_settings
from ibkr_engine import secrets
from ibkr_engine.account_ledger import classify_accounts, ledger_dir, ledger_kind, remember_account
from ibkr_engine.config import load_config
from ibkr_engine.ib.fake import FakeBroker
from ibkr_engine.mcp_readonly import TOOLS
from ibkr_engine.models import AccountPnL, ObservedExecution
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.personal import prepare_personal_dir, user_dir
from ibkr_engine.runtime import Engine
from ibkr_engine.trading import submit
from ibkr_engine.web.app import create_app
from test_confirmed_submit import MockGateway, _arm_quote, _engine, _pending, _voice

PAPER, LIVE = "DU000", "U000"


@pytest.fixture
def root(tmp_path, env_tokens, monkeypatch) -> Path:
    monkeypatch.delenv("IBKR_ENGINE_ACCOUNT_MODE")
    monkeypatch.delenv("IBKR_ENGINE_TRADING_ENABLED", raising=False)
    monkeypatch.setenv(secrets.KEYCHAIN_LOADED_ENV, "")
    data = tmp_path / "data"
    assert prepare_personal_dir(data) == "fresh"
    return data


def _load(data: Path):
    return load_config(data_dir=data, load_dotenv=False)


def _boot(root: Path, account: str | list[str], clock, *, nlv: float = 1000.0):
    """和 __main__ 一样选账本、开引擎，跑一次 tick。"""
    cfg = _load(root)
    if (ledger := ledger_dir(root, cfg)) != root:
        cfg = _load(ledger)
    ids = [account] if isinstance(account, str) else account
    fill = ObservedExecution(
        exec_id=f"E-{'-'.join(ids) or 'none'}", ib_order_id=1, perm_id=1, symbol="AAPL",
        con_id=265598, side="BUY", qty=1.0, price=nlv / 10, time=clock.now_utc(),
    )
    broker = FakeBroker(executions=[fill], pnl=AccountPnL(1.0, 0.0, 0.0, nlv), accounts=["U000"])
    broker._accounts = ids
    engine = Engine.from_config(cfg, broker=broker, clock=clock)
    calls: list[int] = []

    class Updater:
        _restart_cb = staticmethod(lambda: None)

        def _schedule_restart(self):
            calls.append(1)

    engine.auto_updater = Updater()
    engine.start()
    engine.tick()
    return engine, calls


def _ledger(data: Path) -> tuple[int, int]:
    conn = sqlite3.connect(data / "engine.db")
    try:
        return tuple(conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("observed_executions", "daily_nav"))
    finally:
        conn.close()


# ---------- 认账户 ----------


@pytest.mark.parametrize(
    "ids,kind",
    [
        (["DU000"], "paper"), (["DF000", "DU001"], "paper"), (["U000"], "live"), (["F000", "U001"], "live"),
        ([], ""), ([""], ""), (["DU000", "U000"], ""), (["DX000"], ""), (["???"], ""), (["U"], ""),
    ],
)
def test_classify_never_guesses(ids, kind):
    assert classify_accounts(ids) == kind


# ---------- 谁用新规则 ----------


def test_fresh_install_can_trade_by_default_and_env_still_wins(root, monkeypatch):
    cfg = _load(root)
    assert (cfg.follow_account, cfg.trading_enabled) == (True, True)
    for off in ("false", "0", "off", "随便写的"):
        monkeypatch.setenv("IBKR_ENGINE_TRADING_ENABLED", off)
        assert _load(root).trading_enabled is False, off
    monkeypatch.delenv("IBKR_ENGINE_TRADING_ENABLED")
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "paper")
    cfg = _load(root)
    assert (cfg.follow_account, cfg.account_mode, cfg.trading_enabled) == (False, "paper", False)


def test_mode_written_in_personal_settings_is_not_followed(root):
    write_user_settings(root)
    cfg = _load(root)
    assert (cfg.follow_account, cfg.account_mode, cfg.trading_enabled) == (False, "paper", False)


@pytest.mark.parametrize("layout", [None, '{"version": 1, "origin": "fresh"}', '{"version": 1, "origin": "migrated"}'])
@pytest.mark.parametrize("env", [{}, {"IBKR_ENGINE_ACCOUNT_MODE": "live"}, {"IBKR_ENGINE_ACCOUNT_MODE": "live", "IBKR_ENGINE_TRADING_ENABLED": "true"}])
def test_old_installs_never_follow(tmp_path, env_tokens, monkeypatch, layout, env):
    monkeypatch.delenv("IBKR_ENGINE_ACCOUNT_MODE")
    write_user_settings(tmp_path)
    if layout:
        (user_dir(tmp_path) / ".layout.json").write_text(layout, encoding="utf-8")
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    cfg = _load(tmp_path)
    live = "IBKR_ENGINE_ACCOUNT_MODE" in env
    assert (cfg.follow_account, cfg.account_mode, cfg.ib_port, cfg.trading_enabled) == (
        False, "live" if live else "paper", 4001 if live else 4002, "IBKR_ENGINE_TRADING_ENABLED" in env)
    assert ledger_dir(tmp_path, cfg) == tmp_path


def test_port_is_never_guessed_from_the_account(root, clock):
    _boot(root, LIVE, clock)
    cfg = _load(root)
    assert (cfg.account_mode, cfg.ib_port) == ("live", 4002), "没人填过 4001，就不能自己去连"
    write_user_settings(root, "account:\n  port: 4001\n")
    assert _load(root).ib_port == 4001


# ---------- 账本分开 ----------


def test_paper_then_live_then_paper_keeps_two_ledgers(root, clock):
    engine, calls = _boot(root, PAPER, clock, nlv=1000.0)
    assert engine.account.public()["label"] == "模拟盘" and calls == []
    assert _ledger(root) == (1, 1) and ledger_kind(root) == "paper"

    # 换成实盘登录：旧账本一个字都不多，马上断开，只重启一次。
    engine, calls = _boot(root, LIVE, clock, nlv=9000.0)
    engine.tick()
    engine.tick()
    assert calls == [1] and not engine.broker.is_connected()
    assert engine.account.public()["state"] == "switching"
    assert _ledger(root) == (1, 1)

    # 重启后用实盘账本。
    engine, calls = _boot(root, LIVE, clock, nlv=9000.0)
    live = root / "accounts" / "live"
    assert (engine.cfg.data_dir, engine.cfg.account_mode, calls) == (live, "live", [])
    assert _ledger(live) == (1, 1) and _ledger(root) == (1, 1)
    assert [tuple(r)[1] for r in engine.store.list_daily_nav()] == [9000.0]
    assert user_dir(live) == user_dir(root), "个人设置两边共用"

    # 换回模拟盘，回到原来那本。
    _, calls = _boot(root, PAPER, clock)
    assert calls == [1]
    engine, calls = _boot(root, PAPER, clock)
    assert engine.cfg.data_dir == root and calls == []
    assert _ledger(live) == (1, 1) and _ledger(root) == (1, 1)


def test_first_login_live_uses_the_same_folder(root, clock):
    engine, calls = _boot(root, LIVE, clock)
    assert calls == [1] and _ledger(root) == (0, 0)
    engine, calls = _boot(root, LIVE, clock)
    assert (engine.cfg.data_dir, engine.cfg.account_mode, calls) == (root, "live", []) and _ledger(root) == (1, 1)


@pytest.mark.parametrize("ids", [[], ["DU000", "U000"], ["DX000"]])
def test_unknown_account_writes_nothing_and_does_not_restart(root, clock, ids):
    engine, calls = _boot(root, ids, clock)
    engine.snapshot()
    assert engine.account.public()["state"] == "unknown" and calls == []
    assert _ledger(root) == (0, 0) and ledger_kind(root) == ""


def test_order_events_from_the_other_account_are_dropped(root, clock, monkeypatch):
    seen = []
    monkeypatch.setattr("ibkr_engine.order_history_store.handle_broker_order_event", lambda *a, **k: seen.append(1))
    engine, _ = _boot(root, PAPER, clock)
    engine._on_broker_order_event("open", object())
    assert seen == [1]
    engine.broker._accounts = [LIVE]
    engine._on_broker_order_event("open", object())
    assert seen == [1]


def test_env_mode_on_a_new_install_does_not_write_into_the_other_ledger(root, clock, monkeypatch):
    _boot(root, LIVE, clock)
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "paper")
    assert ledger_dir(root, _load(root)) == root / "accounts" / "paper"


def test_live_flex_token_does_not_follow_into_paper(root, monkeypatch):
    remember_account(root, "live")
    monkeypatch.setenv("IBKR_ENGINE_FLEX_TOKEN", "FAKE-SECRET-0123456789")
    monkeypatch.setenv(secrets.KEYCHAIN_LOADED_ENV, "IBKR_ENGINE_FLEX_TOKEN")
    assert _load(root).flex_token
    remember_account(root, "paper")
    assert not _load(root).flex_token


def test_flex_waits_until_the_account_is_known(root, clock):
    remember_account(root, "live")
    engine = Engine.from_config(_load(root), broker=FakeBroker(accounts=[LIVE]), clock=clock)
    assert engine.cfg.account_mode == "live" and engine._flex_blocked_in_paper()
    engine.start()
    engine.tick()
    assert not engine._flex_blocked_in_paper()


# ---------- 下单前核对 ----------


class SpyGateway(MockGateway):
    """带账户的假 Gateway。只数发出去几张单。"""

    def __init__(self, accounts):
        super().__init__()
        self.accounts = accounts

    def is_connected(self):
        return True

    def managed_accounts(self):
        return self.accounts


def _entries(engine, store, clock, gateway, draft, fake):
    cred = _voice(draft, clock)
    owner = {"channel": "panel", "confirmed": True, "actor": "panel", "confirmed_at": clock.now_utc().isoformat()}
    cfg = engine.cfg
    return {
        "submit": lambda: submit.submit_confirmed_draft(store, cfg, gateway, draft.id, cred).message,
        "cancel": lambda: submit.cancel_confirmed_order(store, cfg, gateway, draft.id, _voice(draft, clock, "撤单"), book=fake).message,
        "amend": lambda: submit.amend_confirmed_order(store, cfg, gateway, draft.id, _voice(draft, clock, "改价", limit_price=99.0, notional=99.0 * draft.qty), limit_price=99.0, book=fake).message,
        "whatif": lambda: submit.preview_what_if_only(store, cfg, gateway, draft).message,
        "global": lambda: submit.global_cancel_confirmed(store, cfg, gateway, owner).message,
        "bind_cancel": lambda: submit.execute_panel_bind_cancel(
            store, cfg, gateway, draft_id=draft.id, actor="panel", target_con_id=1, engine_targets=[(5, draft.id)], manual_perm_ids=[7])["message"],
        "bind_amend": lambda: submit.execute_panel_bind_amend(
            store, cfg, gateway, draft_id=draft.id, actor="panel", target_con_id=1, perm_id=7, order_type="LMT", limit_price=9.0, stop_price=None)["message"],
    }


@pytest.mark.parametrize("entry", ["submit", "cancel", "amend", "whatif", "global", "bind_cancel", "bind_amend"])
@pytest.mark.parametrize("ids,why", [([], "认不出"), ([PAPER, LIVE], "认不出"), ([LIVE], "登录的是实盘"), (None, "还没连上")])
def test_every_order_entry_refuses_a_wrong_or_unknown_account(root, clock, fake, entry, ids, why):
    engine, _ = _boot(root, PAPER, clock)
    gateway = SpyGateway(ids or [])
    if ids is None:
        gateway.is_connected = lambda: False
    engine = _engine(engine.cfg, engine.store, clock, gateway, fake)
    draft = _pending(engine.store, clock)
    assert why in _entries(engine, engine.store, clock, gateway, draft, fake)[entry]()
    assert gateway.calls == []


def test_matching_account_still_needs_a_confirmation(root, clock, fake):
    """对照组：账户对得上，本人确认了才发；没确认、伪造确认都发不出去。"""
    engine, _ = _boot(root, PAPER, clock)
    gateway = SpyGateway([PAPER])
    engine = _engine(engine.cfg, engine.store, clock, gateway, fake)
    _arm_quote(fake, clock)
    draft = _pending(engine.store, clock)
    for bad in ({}, {"draft_id": draft.id}, _voice(draft, clock, qty=draft.qty + 1),
                {**_voice(draft, clock), "channel": "ai"}, {**_voice(draft, clock), "channel": "panel"}):
        assert engine.confirm_and_submit(draft.id, bad)["ok"] is False
    assert gateway.calls == []
    assert engine.confirm_and_submit(draft.id, _voice(draft, clock))["status"] == "submitted"
    assert gateway.calls


def test_no_ai_tool_can_send_an_order_while_trading_is_on(root, clock, fake, monkeypatch):
    """下单默认打开后，把每个 AI 工具都调一遍，参数里带齐确认字样，也发不出单。"""
    engine, _ = _boot(root, PAPER, clock)
    gateway = SpyGateway([PAPER])
    engine = _engine(engine.cfg, engine.store, clock, gateway, fake)
    _arm_quote(fake, clock)
    draft = _pending(engine.store, clock)
    assert engine.cfg.follow_account and engine.cfg.trading_enabled
    entered = []
    for name in ("confirm_and_submit", "confirm_cancel", "confirm_amend", "confirm_global_cancel"):
        monkeypatch.setattr(engine, name, lambda *a, _n=name, **k: entered.append(_n) or {"ok": True})
    ai = create_app(engine).state.ai_broker
    base = {**_voice(draft, clock), "symbol": draft.symbol, "side": "BUY", "qty": 1, "order_type": "LMT", "limit_price": 100.0,
            "confirmed": True, "confirm": True, "channel": "panel", "utterance": "确认下单"}
    previewed = 0
    for tool in TOOLS:
        ops = tool["inputSchema"].get("properties", {}).get("op", {}).get("enum") or [None]
        for op in ops:
            for strict in (True, False):
                rid, _token = ai.start_run(provider="test", require_confirm_for_writes=strict)
                try:
                    res = ai.dispatch(engine, rid, tool["name"], {**base, **({"op": op} if op else {})})
                except Exception:  # 工具自己报错也算没发出；下面只看有没有单出去
                    res = {}
                previewed += bool(tool["name"] == "prepare_order_preview" and res.get("preview_id"))
    assert previewed, "填单这一步要真的走通，否则这个测试没有意义"
    assert entered == [] and gateway.calls == []


def test_env_off_still_refuses_a_matching_account(root, clock, fake, monkeypatch):
    monkeypatch.setenv("IBKR_ENGINE_TRADING_ENABLED", "false")
    engine, _ = _boot(root, PAPER, clock)
    gateway = SpyGateway([PAPER])
    engine = _engine(engine.cfg, engine.store, clock, gateway, fake, enabled=engine.cfg.trading_enabled)
    draft = _pending(engine.store, clock)
    assert engine.confirm_and_submit(draft.id, _voice(draft, clock))["status"] == "disabled" and gateway.calls == []


def test_outside_assistant_cannot_confirm_orders_on_a_new_install(root, clock, monkeypatch):
    """外部助手接口能凭一句「可以」确认，所以新安装默认能下单之后，这个口必须默认关着。"""
    monkeypatch.delenv("IBKR_ENGINE_ASSISTANT_ENABLED")
    engine, _ = _boot(root, PAPER, clock)
    called = []
    monkeypatch.setattr(engine, "confirm_and_submit", lambda *a, **k: called.append(1) or {"ok": True})
    client = TestClient(create_app(engine), headers={"Authorization": "Bearer asst-test-token"})
    paths = [r.path for r in client.app.routes if getattr(r, "path", "").startswith("/assistant/")]
    assert paths
    for path in paths:
        assert client.post(path.replace("{draft_id}", "x"), json={"draft_id": "x", "utterance": "可以"}).status_code in {403, 404, 405}
    assert engine.cfg.trading_enabled and called == []


# ---------- 页面 ----------


@pytest.mark.parametrize("ids,label", [([PAPER], "模拟盘"), ([LIVE], "实盘"), ([], "认不出账户")])
def test_panel_says_what_it_is_connected_to(root, clock, ids, label):
    _boot(root, ids, clock)
    engine, _ = _boot(root, ids, clock)
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    page = client.get("/").text
    assert f">{label}</span>" in page.split('id="account-badge"')[1][:300]
    assert client.get("/api/setup").json()["account"]["label"] == label
    assert engine.snapshot()["status"]["account_follow"]["label"] == label
    assert bool(engine.snapshot()["status"]["account_mode_zh"]) is (label != "认不出账户")
    assert "封死" not in page and "封死" not in engine.snapshot()["status"]["readonly_warning"]
    assert "U000" not in client.get("/api/setup").text
