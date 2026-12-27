"""个人目录（ADR-0037）：程序只带中性默认；老安装自动接管旧设置，不丢、不覆盖。数据全部虚构。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from ibkr_engine import personal
from ibkr_engine.backup import create_backup, restore_backup
from ibkr_engine.bookkeeping import add_person, list_people
from ibkr_engine.config import load_config
from ibkr_engine.personal import PersonalDirError, prepare_personal_dir, user_dir
from ibkr_engine.runtime import Engine
from ibkr_engine.state_machine import EngineStore
from ibkr_engine.trader_reports import resolve_trader_id
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
PERSONAL_WORDS = ("峰哥", "合作", "partner", "2026-11-27", "Hong Kong", "fengge")


@pytest.fixture
def old_config(tmp_path: Path) -> Path:
    """拆分前的 config/：内容虚构。"""
    d = tmp_path / "old_config"
    d.mkdir()
    (d / "engine.yaml").write_text(
        "account:\n  mode: live\n  custodian: Demo Custodian\n  client_id: 88\n"
        "ib:\n  gateway_timezone: Europe/London\n"
        "engine:\n  strategy_yaml: config/order_rules.yaml\n  stock_picks_json: config/stock_picks.json\n",
        encoding="utf-8",
    )
    (d / "order_rules.yaml").write_text("meta: {title: 演示规则}\nrules: []\n", encoding="utf-8")
    (d / "stock_picks.json").write_text('{"stocks": [{"symbol": "DEMO"}]}', encoding="utf-8")
    (d / "watchlist_panel.json").write_text('{"version": 1, "symbols": []}', encoding="utf-8")
    return d


def _old_install(data: Path) -> None:
    data.mkdir(parents=True, exist_ok=True)
    EngineStore.open(data / "engine.db").conn.close()


def test_fresh_install_shows_nothing_personal(tmp_path, env_tokens, monkeypatch, fake, clock):
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "live")  # 只有环境变量写 live 也不算实盘
    data = tmp_path / "data"
    assert prepare_personal_dir(data) == "fresh"
    cfg = load_config(data_dir=data, load_dotenv=False)
    assert (cfg.account_mode, cfg.ib_port, cfg.trading_enabled) == ("paper", 4002, False)
    engine = Engine.from_config(cfg, broker=fake, clock=clock)
    client = TestClient(create_app(engine))
    pages = [client.get("/").text]
    for url in (
        "/api/bookkeeping/people", "/api/reports/traders/config", "/api/reports/subbook", "/api/bookkeeping/summary",
        "/api/snapshot", "/api/watchlist",
    ):
        res = client.get(url)
        assert res.status_code == 200, url
        pages.append(json.dumps(res.json(), ensure_ascii=False))
    for word in PERSONAL_WORDS:
        assert not [i for i, text in enumerate(pages) if word in text], word
    assert [p["id"] for p in list_people(engine.store)] == ["me"]
    assert engine.strategy.rules_public() == []
    # 建库以后再启动，仍是新用户，不会被当成老安装去接管旧名单。
    assert prepare_personal_dir(data) == "ready"
    assert not (user_dir(data) / "stock_picks.json").exists()


def test_old_install_takes_over_settings_without_touching_the_source(tmp_path, old_config, env_tokens, monkeypatch):
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "live")
    data = tmp_path / "data"
    _old_install(data)
    before = {p.name: p.read_bytes() for p in old_config.iterdir()}
    assert prepare_personal_dir(data, legacy_dir=old_config) == "migrated"
    assert {p.name: p.read_bytes() for p in old_config.iterdir()} == before
    for name in ("order_rules.yaml", "stock_picks.json", "watchlist_panel.json"):
        assert (user_dir(data) / name).read_bytes() == before[name]
    cfg = load_config(data_dir=data, load_dotenv=False)
    assert (cfg.account_mode, cfg.ib_port, cfg.ib_client_id) == ("live", 4001, 88)
    assert cfg.gateway_timezone == "Europe/London"
    assert cfg.strategy_yaml == user_dir(data) / "order_rules.yaml"
    assert cfg.stock_picks_path == user_dir(data) / "stock_picks.json"
    # 旧文件没写的项等同没写，不会被程序的新默认值顶上。
    old = load_config(old_config / "engine.yaml", data_dir=data, load_dotenv=False)
    same = [f for f in cfg.__dataclass_fields__ if f not in {"config_path", "strategy_yaml", "stock_picks_path"}]
    assert {f: getattr(cfg, f) for f in same} == {f: getattr(old, f) for f in same}


def test_takeover_never_overwrites_and_runs_once(tmp_path, old_config):
    data = tmp_path / "data"
    _old_install(data)
    mine = user_dir(data) / "stock_picks.json"
    mine.parent.mkdir()
    mine.write_text('{"stocks": []}', encoding="utf-8")
    prepare_personal_dir(data, legacy_dir=old_config)
    assert mine.read_text(encoding="utf-8") == '{"stocks": []}'
    (user_dir(data) / "order_rules.yaml").unlink()
    assert prepare_personal_dir(data, legacy_dir=old_config) == "ready"
    assert not (user_dir(data) / "order_rules.yaml").exists()


def test_old_install_without_old_settings_refuses_to_start(tmp_path):
    data = tmp_path / "data"
    _old_install(data)
    with pytest.raises(PersonalDirError, match="已停止启动"):
        prepare_personal_dir(data, legacy_dir=tmp_path / "missing")
    assert not (user_dir(data) / ".layout.json").exists()


def test_repo_legacy_config_round_trips_exactly():
    """仓库里那份旧 engine.yaml：默认值叠加差异后，除已搬走的路径外与原文件逐项相同。"""
    legacy = personal.LEGACY_CONFIG_DIR / "engine.yaml"
    old = yaml.safe_load(legacy.read_text(encoding="utf-8"))
    base = yaml.safe_load(personal.DEFAULT_ENGINE_YAML.read_text(encoding="utf-8"))
    merged = personal.merge_settings(base, personal.legacy_settings_overlay(legacy))
    for key in personal._LEGACY_PATH_KEYS:
        old["engine"].pop(key, None)
    assert merged == old


def test_env_beats_personal_beats_default(tmp_path, env_tokens, monkeypatch):
    home = user_dir(tmp_path)
    home.mkdir()
    (home / "engine.yaml").write_text("panel:\n  port: 9001\nscreening:\n  min_adr20_pct: 7.5\n", encoding="utf-8")
    cfg = load_config(data_dir=tmp_path, load_dotenv=False)
    assert cfg.panel_port == 9001 and cfg.ib_client_id == 71
    monkeypatch.setenv("IBKR_ENGINE_PANEL_PORT", "9002")
    assert load_config(data_dir=tmp_path, load_dotenv=False).panel_port == 9002
    from ibkr_engine.picks_volatility import load_screening_config

    assert load_screening_config(tmp_path, cfg.config_path)["min_adr20_pct"] == 7.5


def _owner(store: EngineStore, symbol: str, day: str) -> str:
    store.ensure_ledger_v11_migrated()
    return resolve_trader_id(
        exec_id="demo-1", symbol=symbol, trade_date=day, assignments={}, cfg=store.get_trader_config(),
        default_history=store.get_owner_default_history(), default_owner=store.get_default_trade_person(),
    )[0]


def test_unmarked_old_ledger_keeps_two_person_defaults(tmp_path):
    path = tmp_path / "engine.db"
    store = EngineStore.open(path)
    store.conn.execute("DELETE FROM engine_meta WHERE key = 'owner.defaults'")
    store.conn.commit()
    store.conn.close()
    store = EngineStore.open(path)  # 再次打开也不会补上新库标记
    assert store.get_meta("owner.defaults", "") == ""
    assert _owner(store, "DEMO", "2026-11-26") == "me"
    assert _owner(store, "DEMO", "2026-11-28") == "partner"
    assert _owner(store, "IBKR", "2026-11-28") == "me"
    assert {p["id"] for p in list_people(store)} == {"me", "partner"}


def test_new_ledger_is_single_person_and_can_grow(tmp_path):
    store = EngineStore.open(tmp_path / "engine.db")
    assert _owner(store, "DEMO", "2026-11-28") == "me"
    other = add_person(store, "演示成员")["id"]
    store.save_trader_config({"default_trader": other, "coop_start_date": "2026-12-01"})
    cfg = store.get_trader_config()
    assert cfg["coop_start_date"] == "2026-12-01" and cfg["default_trader"] == other
    assert _owner(store, "DEMO", "2026-11-30") == "me"
    assert _owner(store, "IBKR", "2027-12-02") == other
    assert "partner" not in json.dumps(cfg)


def test_backup_carries_personal_dir_and_restores_it(tmp_path, old_config):
    data = tmp_path / "data"
    _old_install(data)
    prepare_personal_dir(data, legacy_dir=old_config)
    snap = Path(create_backup(data)["snapshot_dir"])
    target = tmp_path / "restored"
    restore_backup(snap, target)
    for name in ("engine.yaml", "order_rules.yaml", "stock_picks.json", ".layout.json"):
        assert (user_dir(target) / name).read_bytes() == (user_dir(data) / name).read_bytes()
    assert prepare_personal_dir(target, legacy_dir=tmp_path / "missing") == "ready"


def test_program_defaults_hold_no_personal_content():
    for path in (ROOT / "defaults").iterdir():
        text = path.read_text(encoding="utf-8")
        assert not [w for w in PERSONAL_WORDS if w in text], path.name
    picks = json.loads((ROOT / "defaults" / "stock_picks.json").read_text(encoding="utf-8"))
    assert picks["stocks"] == [] and picks["watchlist"] == []
