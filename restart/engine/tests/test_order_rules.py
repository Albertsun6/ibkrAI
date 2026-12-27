"""规则 YAML、VWRA 时段、行情过期、TTL 不补发、每日上限。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from ibkr_engine.constants import DraftState
from ibkr_engine.ib.safe_client import SafeBroker
from ibkr_engine.models import AccountPnL, Position, Quote
from ibkr_engine.notify import WebhookNotifier
from ibkr_engine.runtime import Engine
from ibkr_engine.signal.order_rules import OrderRulesStrategy, price_crossed, quote_is_fresh
from ibkr_engine.state_machine import EngineStore


ROOT = Path(__file__).resolve().parents[1]


def _rule(**kwargs):
    base = {
        "rule_id": "R-LIVE",
        "title": "测试",
        "enabled": True,
        "owner_confirmed_at": "2026-10-04T16:38:00+08:00",
        "symbol": "NVDA",
        "con_id": 4815747,
        "sec_type": "STK",
        "exchange": "SMART",
        "currency": "USD",
        "mode": "pre_place",
        "order": {
            "side": "BUY",
            "qty_mode": "fixed",
            "qty": 1,
            "limit_mode": "fixed",
            "limit_price": 100,
            "order_type": "LMT",
            "tif": "DAY",
            "outside_rth": False,
        },
        "ttl_min": 30,
        "cooldown_sec": 0,
        "requires_owner_action": True,
    }
    base.update(kwargs)
    return base


def _write(path: Path, rules: list) -> Path:
    path.write_text(
        yaml.safe_dump(
            {
                "meta": {"format": "order_rules_v1", "id": "owner_rules", "custodian": "IB Hong Kong"},
                "rules": rules,
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    return path


def _engine(cfg, store, fake, clock, path: Path) -> Engine:
    return Engine(
        cfg,
        store,
        SafeBroker(fake),
        OrderRulesStrategy(path),
        WebhookNotifier("", ""),
        clock,
    )


def test_live_files_have_no_enabled_owner_rules():
    text = (ROOT / "config" / "order_rules.yaml").read_text(encoding="utf-8")
    assert "enabled: true" not in text.lower()
    assert "IB Hong Kong" in text
    assert "待验证" in text
    engine_yaml = (ROOT / "defaults" / "engine.yaml").read_text(encoding="utf-8")
    assert "Hong" not in engine_yaml and "PDT" not in engine_yaml
    assert OrderRulesStrategy(ROOT / "defaults" / "order_rules.yaml").rules_public() == []
    template = (ROOT / "config" / "order_rules.template.yaml").read_text(encoding="utf-8")
    assert "owner_confirmed_at" in template
    assert "requires_owner_action: true" in template
    strategy = OrderRulesStrategy(ROOT / "config" / "order_rules.yaml")
    public_rules = strategy.rules_public()
    assert len(public_rules) == 1
    assert {r["symbol"] for r in public_rules} == {"EXAMPLE"}
    assert all(not r["effective"] for r in public_rules)
    assert strategy.universe() == []


def test_missing_confirmation_or_conid_does_not_fire(tmp_path, clock):
    path = _write(
        tmp_path / "rules.yaml",
        [
            _rule(rule_id="NO-CONFIRM", owner_confirmed_at=""),
            _rule(rule_id="NO-CON", con_id=0),
            _rule(rule_id="OFF", enabled=False),
            _rule(rule_id="NO-OWNER", requires_owner_action=False),
        ],
    )
    strategy = OrderRulesStrategy(path)
    assert all(not row["effective"] for row in strategy.rules_public())
    now = clock.now_utc()
    quote = Quote("NVDA", 4815747, last=100, bid=99.9, ask=100.1, ts=now)
    intents = strategy.build_intents([quote], [], clock=clock, cfg=type("C", (), {"quote_max_age_sec": 120})(), store=_Mem())
    assert intents == []


class _Mem:
    def __init__(self):
        self.meta = {}

    def get_meta(self, key, default=""):
        return self.meta.get(key, default)

    def set_meta(self, key, value):
        self.meta[key] = value


def test_price_cross_needs_previous_sample():
    assert price_crossed(None, 99, "<=", 100) is False
    assert price_crossed(101, 99, "<=", 100) is True
    assert price_crossed(98, 99, "<=", 100) is False
    assert price_crossed(99, 101, ">=", 100) is True


def test_stale_quote_blocks_draft(cfg, fake, clock, tmp_path):
    path = _write(tmp_path / "rules.yaml", [_rule()])
    store = EngineStore.open(cfg.sqlite_path, clock=clock)
    eng = _engine(cfg, store, fake, clock, path)
    old = clock.now_utc() - timedelta(hours=1)
    fake.set_quotes([Quote("NVDA", 4815747, last=100, bid=99.9, ask=100.1, ts=old)])
    fake.set_pnl(AccountPnL(0, 0, 0, net_liquidation=100000))
    eng.start()
    eng.tick()
    assert store.list_drafts() == []


def test_disconnect_does_not_create(cfg, fake, clock, tmp_path):
    path = _write(tmp_path / "rules.yaml", [_rule()])
    store = EngineStore.open(cfg.sqlite_path, clock=clock)
    eng = _engine(cfg, store, fake, clock, path)

    def fail_connect():
        raise ConnectionError("gateway down")

    fake.connect = fail_connect
    fake._connected = False
    eng.tick()
    assert store.list_drafts() == []


def test_vwra_outside_london_no_draft(cfg, fake, clock, tmp_path):
    # clock 夹具是 2026-10-03 16:00 UTC，星期六，伦敦休市。
    path = _write(
        tmp_path / "vwra.yaml",
        [
            _rule(
                rule_id="VWRA-1",
                symbol="VWRA",
                con_id=999001,
                exchange="LSE",
                currency="USD",
            )
        ],
    )
    store = EngineStore.open(cfg.sqlite_path, clock=clock)
    eng = _engine(cfg, store, fake, clock, path)
    fake.set_quotes(
        [Quote("VWRA", 999001, last=140, bid=139.9, ask=140.1, ts=clock.now_utc())]
    )
    fake.set_pnl(AccountPnL(0, 0, 0, net_liquidation=100000))
    eng.start()
    eng.tick()
    assert store.list_drafts() == []


def test_vwra_inside_london_can_draft(cfg, fake, tmp_path):
    from ibkr_engine.clock import FrozenClock

    moment = datetime(2026, 10, 5, 9, 0, tzinfo=timezone.utc)
    clock = FrozenClock(moment)
    path = _write(
        tmp_path / "vwra.yaml",
        [
            _rule(
                rule_id="VWRA-1",
                symbol="VWRA",
                con_id=999001,
                exchange="LSE",
                currency="USD",
            )
        ],
    )
    store = EngineStore.open(cfg.sqlite_path, clock=clock)
    eng = _engine(cfg, store, fake, clock, path)
    fake.set_quotes([Quote("VWRA", 999001, last=140, bid=139.9, ask=140.1, ts=moment)])
    fake.set_pnl(AccountPnL(0, 0, 0, net_liquidation=100000))
    eng.start()
    eng.tick()
    drafts = store.list_drafts()
    assert len(drafts) == 1
    assert drafts[0].symbol == "VWRA"
    assert drafts[0].order_type == "LMT"
    assert drafts[0].extra.get("tif") == "DAY"
    assert "拿不到" in drafts[0].reason or drafts[0].extra.get("margin_impact_zh") == "拿不到"
    assert "经 Gateway 下单" in (drafts[0].extra.get("how_to_zh") or drafts[0].reason)


def test_ttl_expires_and_does_not_resend(cfg, fake, clock, tmp_path):
    path = _write(tmp_path / "rules.yaml", [_rule(ttl_min=30, cooldown_sec=0)])
    store = EngineStore.open(cfg.sqlite_path, clock=clock)
    eng = _engine(cfg, store, fake, clock, path)
    fake.set_quotes(
        [Quote("NVDA", 4815747, last=100, bid=99.9, ask=100.1, ts=clock.now_utc())]
    )
    fake.set_pnl(AccountPnL(0, 0, 0, net_liquidation=100000))
    eng.start()
    eng.tick()
    assert len(store.list_drafts()) == 1
    assert store.list_drafts()[0].state == DraftState.PENDING_CONFIRM
    created = store.list_drafts()[0]
    from ibkr_engine.state_machine import _parse_ts

    born = _parse_ts(created.created_at)
    exp = _parse_ts(str((created.extra or {}).get("expires_at") or ""))
    assert born is not None and exp is not None
    assert exp - born <= timedelta(minutes=15, seconds=1)
    clock.advance(31 * 60)
    fake.set_quotes(
        [Quote("NVDA", 4815747, last=100, bid=99.9, ask=100.1, ts=clock.now_utc())]
    )
    eng.tick()
    drafts = store.list_drafts()
    assert len(drafts) == 1
    assert drafts[0].state == DraftState.EXPIRED
    assert store.pending_drafts() == []


def test_daily_cap_blocks_sixth(cfg, fake, clock, tmp_path):
    rules = []
    for i in range(6):
        rules.append(
            _rule(
                rule_id=f"R{i}",
                symbol="NVDA",
                con_id=4815747,
                order={
                    "side": "BUY",
                    "qty_mode": "fixed",
                    "qty": 1,
                    "limit_mode": "fixed",
                    "limit_price": 100 + i,
                    "order_type": "LMT",
                    "tif": "DAY",
                },
                cooldown_sec=0,
            )
        )
    path = _write(tmp_path / "rules.yaml", rules)
    store = EngineStore.open(cfg.sqlite_path, clock=clock)
    eng = _engine(cfg, store, fake, clock, path)
    fake.set_quotes(
        [Quote("NVDA", 4815747, last=100, bid=99.9, ask=100.1, ts=clock.now_utc())]
    )
    fake.set_pnl(AccountPnL(0, 0, 0, net_liquidation=100000))
    eng.start()
    eng.tick()
    assert len(store.list_drafts()) == 5


def test_quote_fresh_helper():
    now = datetime(2026, 10, 5, 9, 0, tzinfo=timezone.utc)
    fresh = Quote("A", 1, last=1, ts=now)
    stale = Quote("A", 1, last=1, ts=now - timedelta(seconds=121))
    assert quote_is_fresh(fresh, now, 120)
    assert not quote_is_fresh(stale, now, 120)
    assert not quote_is_fresh(Quote("A", 1, last=1, ts=None), now, 120)


def test_option_expiry_trigger(cfg, fake, clock, tmp_path):
    path = _write(
        tmp_path / "opt.yaml",
        [
            _rule(
                rule_id="OPT-1",
                symbol="TSLA",
                con_id=555,
                sec_type="OPT",
                expiry="2026-10-06",
                strike=400,
                right="PUT",
                multiplier=100,
                penny_pilot=True,
                mode="trigger",
                trigger={"type": "option_expiry", "within_days": 3},
                order={
                    "side": "SELL",
                    "qty": 1,
                    "limit_mode": "fixed",
                    "limit_price": 1.23,
                    "order_type": "LMT",
                    "tif": "DAY",
                },
            )
        ],
    )
    store = EngineStore.open(cfg.sqlite_path, clock=clock)
    eng = _engine(cfg, store, fake, clock, path)
    fake.set_positions(
        [
            Position(
                "TSLA",
                555,
                qty=-1,
                sec_type="OPT",
                expiry="2026-10-06",
                strike=400,
                right="PUT",
                multiplier=100,
                market_price=1.2,
            )
        ]
    )
    fake.set_quotes([Quote("TSLA", 555, last=1.23, bid=1.2, ask=1.25, ts=clock.now_utc())])
    fake.set_pnl(AccountPnL(0, 0, 0, net_liquidation=100000))
    eng.start()
    eng.tick()
    drafts = store.list_drafts()
    assert len(drafts) == 1
    assert drafts[0].con_id == 555
    assert drafts[0].extra.get("sec_type") == "OPT"
    assert drafts[0].order_type == "LMT"


def test_issue_drafts_suppresses_idle_log_spam_and_rate_limits_active_stale_logs(cfg, fake, clock, tmp_path, caplog):
    import logging
    from datetime import timedelta

    # 1) 无生效规则（universe 为空）时：连续多轮 _issue_drafts 不刷屏，且照常执行 mark_pending_quotes_stale
    idle_path = _write(tmp_path / "idle.yaml", [_rule(rule_id="IDLE-1", enabled=False)])
    store = EngineStore.open(cfg.sqlite_path, clock=clock)
    eng = _engine(cfg, store, fake, clock, idle_path)
    stale_calls = 0
    orig_mark = store.mark_pending_quotes_stale

    def _spy_mark():
        nonlocal stale_calls
        stale_calls += 1
        return orig_mark()

    store.mark_pending_quotes_stale = _spy_mark
    stale_ts = clock.now_utc() - timedelta(seconds=300)
    fake.set_quotes([Quote("ANT", 943990769, last=132.9, bid=132.8, ask=133.0, ts=stale_ts)])
    fake.set_pnl(AccountPnL(0, 0, 0, net_liquidation=100000))
    eng.start()
    with caplog.at_level(logging.INFO, logger="ibkr_engine"):
        caplog.clear()
        for _ in range(3):
            eng._issue_drafts({}, [], AccountPnL(0, 0, 0, net_liquidation=100000))
    assert stale_calls == 3
    assert not any("行情过期或没有行情，不出新草稿" in rec.message for rec in caplog.records)

    # 2) 有生效规则时：行情过期仅在状态边沿记录 1 次，行情恢复后再过期才记录第 2 次
    active_path = _write(tmp_path / "active.yaml", [_rule(rule_id="ACT-1", symbol="ANT", con_id=943990769)])
    store2 = EngineStore.open(tmp_path / "engine2.db", clock=clock)
    eng2 = _engine(cfg, store2, fake, clock, active_path)
    eng2.start()
    with caplog.at_level(logging.INFO, logger="ibkr_engine"):
        caplog.clear()
        for _ in range(3):
            eng2._issue_drafts({}, [], AccountPnL(0, 0, 0, net_liquidation=100000))
        stale_msgs = [rec.message for rec in caplog.records if "行情过期或没有行情，不出新草稿" in rec.message]
        assert len(stale_msgs) == 1

        # 行情恢复后重置边沿，再次过期应记录第 2 次
        fake.set_quotes([Quote("ANT", 943990769, last=132.9, bid=132.8, ask=133.0, ts=clock.now_utc())])
        eng2._issue_drafts({}, [], AccountPnL(0, 0, 0, net_liquidation=100000))
        fake.set_quotes([Quote("ANT", 943990769, last=132.9, bid=132.8, ask=133.0, ts=stale_ts)])
        eng2._issue_drafts({}, [], AccountPnL(0, 0, 0, net_liquidation=100000))
        stale_msgs2 = [rec.message for rec in caplog.records if "行情过期或没有行情，不出新草稿" in rec.message]
        assert len(stale_msgs2) == 2
