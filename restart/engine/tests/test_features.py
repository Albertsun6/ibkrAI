"""可选功能的开关（ADR-0039）。数据、密钥全部虚构。"""

from __future__ import annotations

import csv
import io
import json

import pytest
import yaml
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from helpers import write_user_settings
from ibkr_engine import features, secrets
from ibkr_engine.config import load_config
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.personal import prepare_personal_dir, user_dir
from ibkr_engine.runtime import Engine
from ibkr_engine.setup_wizard import SetupError, save_features
from ibkr_engine.web.app import create_app
from ibkr_engine.web.http_helpers import strip_owner_columns

ALL_OFF = "features:\n" + "".join(f"  {name}: false\n" for name in features.NAMES)


@pytest.fixture
def boot(tmp_path, env_tokens, monkeypatch, fake, clock):
    monkeypatch.delenv("IBKR_ENGINE_ACCOUNT_MODE")
    monkeypatch.setenv(secrets.KEYCHAIN_LOADED_ENV, "")

    def start(text: str | None = None, name: str = "data"):
        data = tmp_path / name
        if text is None:
            prepare_personal_dir(data)
        else:
            data.mkdir(exist_ok=True)
            write_user_settings(data, text)
        engine = Engine.from_config(load_config(data_dir=data, load_dotenv=False), broker=fake, clock=clock)
        return engine, TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})

    return start


def _saved(engine):
    return yaml.safe_load((user_dir(engine.cfg.data_dir) / "engine.yaml").read_text(encoding="utf-8"))["features"]


# ---------- 默认值和优先级 ----------


def test_fresh_install_gets_the_conservative_set(boot):
    engine, _ = boot()
    assert _saved(engine) == features.FRESH_DEFAULTS
    assert features.off_names() == ["owners", "ai", "voice", "grid"]


def test_old_install_without_a_features_section_keeps_everything(boot):
    boot("web:\n  display_timezone: Asia/Tokyo\n")
    assert features.off_names() == []


def test_env_beats_saved_beats_default(boot, monkeypatch):
    monkeypatch.setenv("IBKR_ENGINE_FEATURE_NEWS", "1")
    engine, client = boot("features:\n  news: false\n  grid: false\n  ai: 乱写\n")
    assert features.off_names() == ["grid"]
    rows = {f["name"]: f for f in client.get("/api/setup").json()["features"]}
    assert rows["news"]["locked"] == "env" and rows["grid"]["locked"] == ""
    refused = client.put("/api/setup/features", json={"news": False})
    assert refused.status_code == 400 and "环境变量" in refused.json()["error"]
    assert features.on("news")


# ---------- 关掉以后 ----------

CLOSED = [
    ("GET", "/api/news", "news"), ("GET", "/api/news/article?key=x", "news"), ("POST", "/api/news/analyze", "news"),
    ("GET", "/api/picks/universe", "picks"), ("POST", "/api/picks/groups", "picks"), ("POST", "/api/picks/scan", "picks"),
    ("POST", "/api/ai/chat", "ai"), ("GET", "/api/ai/status", "ai"), ("GET", "/api/ai/audit", "ai"),
    ("POST", "/api/ai/live-ticket", "ai"), ("POST", "/api/voice-order/local-dispatch", "ai"),
    ("POST", "/api/ai/tts", "voice"), ("POST", "/api/voice-order/parse", "voice"),
    ("GET", "/auto-trade", "grid"), ("GET", "/api/auto-trade/plans", "grid"),
    ("POST", "/api/bookkeeping/people", "owners"), ("PUT", "/api/bookkeeping/default-owner", "owners"),
]


@pytest.mark.parametrize("method,url,name", CLOSED)
def test_closed_endpoints_say_which_feature_is_off(boot, method, url, name):
    _, client = boot(ALL_OFF)
    r = client.request(method, url, json={} if method != "GET" else None)
    assert r.status_code == 403 and f"「{features.LABELS[name]}」功能已关闭" in r.text
    if url.startswith("/api/"):
        assert r.json()["code"] == "feature_off" and r.json()["feature"] == name


@pytest.mark.parametrize("path", ["/api/ai/live-ws", "/api/ai/wake-ws", "/api/ai/transcribe-ws"])
def test_closed_websockets_are_refused(boot, path):
    _, client = boot(ALL_OFF)
    with pytest.raises(WebSocketDisconnect) as err, client.websocket_connect(path):
        pass
    assert err.value.code == 1008


@pytest.mark.parametrize("only", features.NAMES)
def test_turning_one_on_does_not_wake_the_others(boot, only):
    _, client = boot(ALL_OFF.replace(f"{only}: false", f"{only}: true"))
    for method, url, name in CLOSED:
        path = url.split("?")[0]
        got = features.closed_for(method, path)
        needs_two = {"/api/news/analyze": "ai", "/api/ai/live-ticket": ""}
        if path == "/api/ai/live-ticket":
            assert got == ("" if only in ("ai", "voice") else "ai")
        else:
            assert got == (needs_two.get(path, "") if name == only else name)
    html = client.get("/").text
    shown = {
        "news": 'data-nav="news"', "ai": 'data-nav="ai"', "grid": 'data-nav="auto-trade"',
        "voice": "/static/voice-ptt.js", "picks": '<span class="nvl">选股</span>', "owners": ">归属管理与对账配置</h3>",
    }
    assert {name for name, mark in shown.items() if mark in html} == {only}


def test_core_pages_work_with_everything_off(boot):
    _, client = boot(ALL_OFF)
    html = client.get("/").text
    for mark in ('data-nav="positions"', 'data-nav="orders"', 'data-nav="overview"', 'data-nav="bookkeeping"', "/static/order-ticket.js", 'id="feature-settings-box"'):
        assert mark in html
    for url in (
        "/api/snapshot", "/api/orders/archive", "/api/reports/subbook", "/api/bookkeeping/summary",
        "/api/bookkeeping/people", "/api/picks/quotes", "/api/watchlist", "/api/setup",
    ):
        assert client.get(url).status_code == 200, url


def test_no_news_thread_and_no_ai_key_when_off(boot, monkeypatch):
    from ibkr_engine.news.analyze import LlmAnalyzer, llm_api_key, news_gemini_api_key

    monkeypatch.setenv("IBKR_ENGINE_GEMINI_API_KEY", "FAKE-KEY-0123456789")
    monkeypatch.setenv("GEMINI_API_KEY", "FAKE-KEY-0123456789")
    monkeypatch.setenv("IBKR_ENGINE_NEWS_LLM_API_KEY", "FAKE-KEY-0123456789")
    monkeypatch.setenv("IBKR_ENGINE_NEWS_LLM_BASE", "https://llm.invalid/v1")
    monkeypatch.setenv("IBKR_ENGINE_NEWS_LLM_MODEL", "fake-model")
    monkeypatch.delenv("IBKR_ENGINE_NEWS_MONITOR_DISABLE")
    engine, client = boot(ALL_OFF)
    engine._start_news_monitor()
    assert getattr(engine, "news_monitor", None) is None and news_gemini_api_key() == ""
    assert llm_api_key() == "" and not LlmAnalyzer().is_ai_ready()
    try:
        assert client.put("/api/setup/features", json={"news": True, "ai": True}).status_code == 200
        first = engine.news_monitor
        assert first is not None and news_gemini_api_key()
        assert client.put("/api/setup/features", json={"news": False}).status_code == 200
        assert engine.news_monitor is None and first._stop_ev.is_set()
    finally:
        engine.stop()


# ---------- 关了再开，数据还在 ----------


def test_saving_applies_at_once_and_keeps_the_rest(boot):
    engine, client = boot(ALL_OFF + "web:\n  display_timezone: Asia/Tokyo\n")
    r = client.put("/api/setup/features", json={"grid": True})
    assert r.status_code == 200 and {f["name"] for f in r.json()["features"] if f["on"]} == {"grid"}
    assert client.get("/api/auto-trade/plans").status_code != 403
    text = (user_dir(engine.cfg.data_dir) / "engine.yaml").read_text(encoding="utf-8")
    assert yaml.safe_load(text)["web"] == {"display_timezone": "Asia/Tokyo"}
    assert _saved(engine)["grid"] is True and _saved(engine)["news"] is False


@pytest.mark.parametrize("body", [{}, {"trading": False}, {"news": "false"}, {"news": 0}])
def test_bad_switches_are_refused(boot, body):
    engine, client = boot(ALL_OFF)
    assert client.put("/api/setup/features", json=body).status_code == 400
    assert not any(_saved(engine).values())


def test_saving_needs_csrf(boot):
    _, client = boot(ALL_OFF)
    assert client.put("/api/setup/features", json={"ai": True}, headers={"X-CSRF-Token": "wrong"}).status_code == 403
    assert not features.on("ai")


def test_people_and_picks_come_back(boot):
    engine, client = boot("web: {}\n")
    picks = user_dir(engine.cfg.data_dir) / "stock_picks.json"
    picks.write_text(json.dumps({"stocks": [{"symbol": "ZZZA", "name": "虚构一号", "group": "测试"}]}), encoding="utf-8")
    assert client.post("/api/bookkeeping/people", json={"name": "虚构乙", "role": ""}).status_code == 200
    before = client.get("/api/bookkeeping/people").json()["people"]
    raw = picks.read_bytes()

    assert client.put("/api/setup/features", json={"owners": False, "picks": False}).status_code == 200
    assert client.post("/api/bookkeeping/people", json={"name": "虚构丙", "role": ""}).status_code == 403
    assert picks.read_bytes() == raw
    assert client.put("/api/setup/features", json={"owners": True, "picks": True}).status_code == 200
    assert client.get("/api/bookkeeping/people").json()["people"] == before


# ---------- 分账关掉按一个人显示 ----------


def test_csv_drops_only_the_owner_columns(boot):
    text = "\ufeff归属范围,代码,归属,盈亏,归属分布\r\n整个账户,ZZZA,虚构甲,\"1,200\",虚构甲 100\r\n"
    assert strip_owner_columns(text) == text
    boot(ALL_OFF)
    out = strip_owner_columns(text)
    assert out.startswith("\ufeff")
    rows = list(csv.reader(io.StringIO(out[1:])))
    assert rows == [["代码", "盈亏"], ["ZZZA", "1,200"]]


def test_subbook_ignores_the_person_filter_when_owners_is_off(boot):
    _, client = boot(ALL_OFF)
    assert client.get("/api/reports/subbook?trader=me").json()["active_trader"] == "all"
    client.put("/api/setup/features", json={"owners": True})
    assert client.get("/api/reports/subbook?trader=me").json()["active_trader"] == "me"


def test_ai_cannot_change_owners_when_owners_is_off(boot):
    from ibkr_engine.ai_actions import AIActionBroker
    from ibkr_engine.ai_local_tools import execute_confirmed_proposal, prepare_bookkeeping_proposal

    engine, _ = boot("features:\n  owners: false\n")
    broker = AIActionBroker()
    move = {"op": "assign_trader", "exec_ids": ["FAKE-1"], "person_id": "me"}
    assert prepare_bookkeeping_proposal(broker, engine, "r", move)["code"] == "feature_off"
    done = execute_confirmed_proposal(engine, "bookkeeping_assign_trader", {"exec_ids": ["FAKE-1"], "person_id": "me"})
    assert done["code"] == "feature_off"
    # 记账照样能用，不用说是谁的
    entry = {"op": "add_entry", "kind": "expense", "raw_amount": 12, "entry_date": "2026-01-05", "category": "虚构"}
    assert prepare_bookkeeping_proposal(broker, engine, "r", entry)["ok"]


def test_second_ledger_does_not_reset_the_switches(boot, tmp_path):
    """换账户用的第二个账本和原来共用个人目录；没写过开关的安装不能因此变成保守默认。"""
    from ibkr_engine.personal import SHARED_USER_MARK

    engine, _ = boot("web:\n  display_timezone: Asia/Tokyo\n")
    root = engine.cfg.data_dir
    (user_dir(root) / ".layout.json").write_text(json.dumps({"setup": {"status": "done"}}), encoding="utf-8")
    second = root / "accounts" / "paper"
    second.mkdir(parents=True)
    (second / SHARED_USER_MARK).write_text("", encoding="utf-8")
    assert user_dir(second) == user_dir(root) and prepare_personal_dir(second) == "ready"
    assert "features" not in yaml.safe_load((user_dir(root) / "engine.yaml").read_text(encoding="utf-8"))


def test_packaged_install_hides_auto_trade(boot, monkeypatch, tmp_path):
    """安装包没带下单程序：老用户存过「打开」也不露面，网页里也打不开；带上了就照常。"""
    monkeypatch.setenv(features.packaged.BASE_ENV, str(tmp_path))
    monkeypatch.setattr(features.packaged, "package_root", lambda: tmp_path)
    engine, web = boot("features:\n  grid: true\n")
    assert not features.on("grid")
    assert "grid" not in [f["name"] for f in features.public(engine.cfg)]
    assert "/auto-trade" not in web.get("/").text
    r = web.get("/auto-trade", follow_redirects=False)
    assert r.status_code == 403 and "安装包版还没有" in r.text
    with pytest.raises(SetupError, match="安装包版还没有"):
        save_features(engine, {"grid": True})

    (tmp_path / "restart/papertrader/src/papertrader").mkdir(parents=True)
    features.load(engine.cfg)
    assert features.on("grid") and "grid" in [f["name"] for f in features.public(engine.cfg)]
