"""改动 1：只连模拟账户（端口 4002、DU 账户、拒绝 U00000000、下单前再核对、网页和配置没有实盘选项）。"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from fakes import FakeIB
from fengge import paper_only
from fengge.config import AppConfig, config_from_mapping
from fengge.db import session
from fengge.ibkr_client import LiveIBKRClient, make_ibkr
from fengge.models import ProposedOrder
from fengge.notify import WebNotifier
from fengge.orders import execute_due, propose_and_guard
from fengge.paper_only import PaperOnlyViolation, check_accounts, check_host, check_order_account, check_port


def stock(qty=10, px=100.0):
    return ProposedOrder("AAPL", "BUY", qty, px, "test")


# ---------- 纯函数 ----------
@pytest.mark.parametrize("port", [4001, 7496, 7497, 4003, "abc", None, 0])
def test_check_port_rejects_everything_but_4002(port):
    with pytest.raises(PaperOnlyViolation):
        check_port(port)


def test_check_port_accepts_4002():
    assert check_port(4002) == 4002
    assert check_port("4002") == 4002


def test_check_host_only_local():
    assert check_host("127.0.0.1") == "127.0.0.1"
    for bad in ("10.0.0.5", "gateway.example.com", ""):
        with pytest.raises(PaperOnlyViolation):
            check_host(bad)


@pytest.mark.parametrize(
    "accounts",
    [
        [],
        None,
        ["U00000000"],
        ["u00000000"],
        ["U1234567"],
        ["DU1234567", "U00000000"],
        ["DU1234567", "DU7654321"],  # 多个模拟账户也拒绝（下单去向不确定）
        ["F1234567"],
    ],
)
def test_check_accounts_rejects(accounts):
    with pytest.raises(PaperOnlyViolation):
        check_accounts(accounts)


def test_check_accounts_accepts_single_du():
    assert check_accounts(["DU1234567"]) == "DU1234567"
    assert check_accounts([" du1234567 "]) == "DU1234567"


def test_forbidden_account_even_if_prefixed_list():
    assert "U00000000" in paper_only.FORBIDDEN_ACCOUNTS
    assert paper_only.is_paper_account("U00000000") is False


def test_order_account_must_match():
    assert check_order_account("DU1", "DU1") == "DU1"
    with pytest.raises(PaperOnlyViolation):
        check_order_account("DU2", "DU1")
    with pytest.raises(PaperOnlyViolation):
        check_order_account("U00000000", None)


def test_violation_message_masks_account():
    with pytest.raises(PaperOnlyViolation) as ei:
        check_accounts(["U00000000"])
    assert "U00000000" not in str(ei.value)


# ---------- 配置不能覆盖 ----------
def test_appconfig_has_no_port_or_mode_fields():
    with pytest.raises(TypeError):
        AppConfig(ibkr_port=4001)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        AppConfig(trading_mode="live")  # type: ignore[call-arg]
    cfg = AppConfig()
    with pytest.raises(AttributeError):
        cfg.ibkr_port = 4001  # type: ignore[misc]


def test_yaml_live_settings_ignored(tmp_path):
    raw = {"trading": {"mode": "live", "live_confirmed": True, "ibkr_port": 4001, "ibkr_host": "10.0.0.2"}}
    cfg = config_from_mapping(raw, root=tmp_path)
    assert cfg.ibkr_port == 4002 and cfg.ibkr_host == "127.0.0.1"
    assert cfg.is_paper() and cfg.trading_mode == "paper"
    assert len(cfg.ignored_settings) == 3


def test_settings_json_live_keys_dropped(store):
    cfg = store.update({"trading_mode": "live", "live_confirmed": True, "ibkr_port": 7496, "claude_bin": "/tmp/evil"})
    assert cfg.ibkr_port == 4002 and cfg.is_paper()
    assert cfg.claude_bin == "/Users/operator/.local/bin/claude"
    saved = json.loads(cfg.settings_file.read_text())
    for key in ("trading_mode", "live_confirmed", "ibkr_port", "claude_bin"):
        assert key not in saved
    # 手工写进 settings.json 也被忽略
    saved["ibkr_port"] = 4001
    saved["trading_mode"] = "live"
    cfg.settings_file.write_text(json.dumps(saved))
    cfg = store.current()
    assert cfg.ibkr_port == 4002 and cfg.is_paper()
    assert any("ibkr_port" in s for s in cfg.ignored_settings)


def test_default_yaml_has_no_live_options():
    from fengge.config import DEFAULT_YAML

    import yaml

    raw = yaml.safe_load(DEFAULT_YAML.read_text(encoding="utf-8"))

    def keys(d):
        for k, v in d.items():
            yield k
            if isinstance(v, dict):
                yield from keys(v)

    all_keys = set(keys(raw))
    for key in ("mode", "live_confirmed", "ibkr_port", "ibkr_host", "webhook_url", "email_to", "smtp_host"):
        assert key not in all_keys, key
    assert raw["claude"]["bin"] == "/Users/operator/.local/bin/claude"
    assert raw["notify"]["channel"] == "telegram"


# ---------- 连接 ----------
def live_client(store, fake):
    return LiveIBKRClient(store.current(), ib_factory=lambda: fake)


def test_connect_always_uses_4002(store):
    fake = FakeIB(["DU1234567"])
    c = live_client(store, fake)
    c.connect()
    assert fake.connected_to[:2] == ("127.0.0.1", 4002)
    assert c.account == "DU1234567"


@pytest.mark.parametrize("accounts", [["U00000000"], ["U9999999"], [], ["DU1", "DU2"]])
def test_connect_disconnects_on_non_paper(store, accounts):
    fake = FakeIB(accounts)
    c = live_client(store, fake)
    with pytest.raises(PaperOnlyViolation):
        c.connect()
    assert fake.disconnected is True
    assert c.account is None


def test_place_limit_rechecks_account(store):
    fake = FakeIB(["DU1234567"])
    c = live_client(store, fake)
    c.connect()
    fake.accounts = ["U00000000"]  # 模拟 Gateway 被换成实盘登录
    with pytest.raises(PaperOnlyViolation):
        c.place_limit(stock())
    assert fake.placed == []
    assert fake.disconnected is True


def test_place_limit_rejects_changed_paper_account(store):
    fake = FakeIB(["DU1234567"])
    c = live_client(store, fake)
    c.connect()
    fake.accounts = ["DU7654321"]
    with pytest.raises(PaperOnlyViolation):
        c.place_limit(stock())
    assert fake.placed == []


def test_place_limit_without_connect_refused(store):
    c = live_client(store, FakeIB())
    with pytest.raises(PaperOnlyViolation):
        c.place_limit(stock())


def test_place_limit_sets_paper_account_on_order(store):
    fake = FakeIB(["DU1234567"], fill_price=100.5)
    c = live_client(store, fake)
    c.connect()
    oid, fill = c.place_limit(stock())
    assert fill == 100.5 and oid
    _contract, order = fake.placed[0]
    assert order.account == "DU1234567"
    assert order.orderType == "LMT"


def test_cancel_all_checks_account_first(store):
    fake = FakeIB(["DU1234567"])
    c = live_client(store, fake)
    c.connect()
    assert c.cancel_all() == 1
    assert fake.global_cancel == 1
    c2 = live_client(store, FakeIB(["DU1234567"]))
    c2.connect()
    c2._ib.accounts = ["U00000000"]
    with pytest.raises(PaperOnlyViolation):
        c2.cancel_all()


def test_make_ibkr_client_ids_by_role(store):
    cfg = store.update({"mock_ibkr": False})
    ids = {role: make_ibkr(cfg, role).cfg.ibkr_client_id for role in ("executor", "feed", "bot", "selfcheck")}
    assert len(set(ids.values())) == 4
    assert all(make_ibkr(cfg, r).cfg.ibkr_port == 4002 for r in ids)


# ---------- 下单流程里的拒绝路径 ----------
def _due_order(store):
    notifier = WebNotifier(store.current().sqlite_path)
    rec = propose_and_guard(store, stock(), notifier)
    assert rec["status"] == "pending_review"
    return rec, notifier


def _status(store, pid):
    with session(store.current().sqlite_path) as conn:
        return conn.execute("SELECT status, block_reason FROM pending_orders WHERE id = ?", (pid,)).fetchone()


def _alerts(store):
    with session(store.current().sqlite_path) as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM alerts ORDER BY id").fetchall()]


def test_execute_due_blocks_and_kills_on_real_account(store):
    rec, notifier = _due_order(store)
    fake = FakeIB(["U00000000"])
    later = datetime.now(timezone.utc) + timedelta(minutes=4)
    out = execute_due(store, live_client(store, fake), notifier, now=later)
    assert out == []
    assert fake.placed == []
    assert _status(store, rec["id"])["status"] == "blocked"
    assert store.current().kill_switch is True
    assert any("不是模拟账户" in a["title"] for a in _alerts(store))


def test_execute_due_blocks_when_account_changes_before_order(store):
    rec, notifier = _due_order(store)
    fake = FakeIB(["DU1234567"])

    class Switching(LiveIBKRClient):
        def connect(self):
            super().connect()
            fake.accounts = ["U00000000"]

    later = datetime.now(timezone.utc) + timedelta(minutes=4)
    out = execute_due(store, Switching(store.current(), ib_factory=lambda: fake), notifier, now=later)
    assert out == [] and fake.placed == []
    assert _status(store, rec["id"])["status"] == "blocked"
    assert store.current().kill_switch is True


def test_execute_due_paper_ok(store):
    rec, notifier = _due_order(store)
    fake = FakeIB(["DU1234567"])
    later = datetime.now(timezone.utc) + timedelta(minutes=4)
    out = execute_due(store, live_client(store, fake), notifier, now=later)
    assert out == [rec["id"]]
    assert _status(store, rec["id"])["status"] == "filled"
    assert fake.placed[0][1].account == "DU1234567"
    assert fake.disconnected is True


def test_execute_due_gateway_down_rejects(store):
    rec, notifier = _due_order(store)

    class Down(FakeIB):
        def connect(self, *a, **k):
            raise ConnectionRefusedError("4002 closed")

    later = datetime.now(timezone.utc) + timedelta(minutes=4)
    out = execute_due(store, live_client(store, Down()), notifier, now=later)
    assert out == []
    assert _status(store, rec["id"])["status"] == "rejected"
    assert store.current().kill_switch is False


# ---------- 网页 ----------
@pytest.fixture
def web(store, monkeypatch):
    import fengge.webapp as webapp

    monkeypatch.setattr(webapp, "store", store)
    return TestClient(webapp.app)


def test_settings_page_has_no_live_option(web):
    html = web.get("/settings").text
    assert 'value="live"' not in html
    assert "live_confirmed" not in html
    assert "只连模拟账户" in html


def test_settings_post_live_is_ignored(web, store):
    resp = web.post(
        "/settings",
        data={"trading_mode": "live", "live_confirmed": "1", "ibkr_port": "4001", "notify_channel": "webhook"},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    cfg = store.current()
    assert cfg.is_paper() and cfg.ibkr_port == 4002
    assert cfg.notify_channel == "telegram"
    saved = json.loads(cfg.settings_file.read_text())
    assert "trading_mode" not in saved and "ibkr_port" not in saved


def test_healthz(web):
    r = web.get("/healthz")
    assert r.status_code == 200
