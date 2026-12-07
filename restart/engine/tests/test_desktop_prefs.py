"""桌面偏好只跟随已绑定的资料，旧页面不能向新的活动资料写入。"""

import json
from threading import RLock
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ibkr_engine.desktop_prefs import register_desktop_prefs, validated_preferences


def registered(state, **kwargs):
    app = FastAPI()
    boot = register_desktop_prefs(app, state, **kwargs)
    return TestClient(app), boot


def test_desktop_preference_generations_and_independent_edits(tmp_path):
    state = SimpleNamespace(data_dir=tmp_path / "first", profile_id="a" * 64, restart=False, lock=RLock())
    old, old_boot = registered(state)
    scope = old_boot()["scope"]
    url = "/desktop/preferences"
    assert old.post(url, json={"scope": scope, "values": {"desk.watch": ["BRK.B", "TEST"]}}).is_success
    assert old.post(url, json={"scope": scope, "values": {"desk.gCells": ["TEST", None]}}).is_success
    first = {"desk.watch": ["BRK.B", "TEST"], "desk.gCells": ["TEST", None]}
    assert old_boot()["values"] == first
    assert json.loads((state.data_dir / "desktop_prefs.json").read_text()) == first
    change = {"scope": scope, "values": {"desk.watch": []}}
    state.restart = True
    assert old.post(url, json=change).status_code == 409
    state.data_dir = tmp_path / "second"
    state.restart = False
    assert old.post(url, json=change).status_code == 409
    fresh, fresh_boot = registered(state)
    assert fresh_boot()["values"] == {}
    assert fresh.post(url, json=change).status_code == 409
    change["scope"] = fresh_boot()["scope"]
    assert fresh.post(url, json=change).is_success
    assert fresh_boot()["values"] == {"desk.watch": []}
    assert json.loads((tmp_path / "first/desktop_prefs.json").read_text()) == first


def test_unbound_and_unknown_data_stay_off_disk(tmp_path):
    state = SimpleNamespace(data_dir=tmp_path, profile_id="", restart=False, lock=RLock())
    client, boot = registered(state)
    assert boot()["scope"] == ""
    assert client.post("/desktop/preferences", json={"scope": "", "values": {"desk.watch": []}}).status_code == 409
    assert not (tmp_path / "desktop_prefs.json").exists()


def test_dashboard_does_not_wait_for_backup_and_old_hearts_cannot_update_new_list(tmp_path):
    class Busy:
        def __enter__(self):
            raise AssertionError("首页读取不应获取上传锁")

    state = SimpleNamespace(data_dir=tmp_path, profile_id="b" * 64, restart=False, lock=Busy())
    calls = []
    client, boot = registered(state, watchlist_add=lambda symbol: calls.append(symbol) or {"ok": True})
    scope = boot()["scope"]
    assert scope
    state.lock = RLock()
    payload = {"scope": scope, "symbol": "TEST"}
    assert client.post("/desktop/preferences/watchlist", json=payload).is_success
    state.restart = True
    assert client.post("/desktop/preferences/watchlist", json=payload).status_code == 409
    assert calls == ["TEST"]


@pytest.mark.parametrize("patch", [
    {"apiKey": "unrelated"}, {"desk.watch": ["<img>"]}, {"desk.gLay": True},
    {"desk.gPeriod": "unsupported"}, {"desk.filters": {"session": "private"}},
    {"desk.scr": {"mine": [{"n": "策略", "extra": {}}]}}, {"desk.scr": {"sort": {"dir": 10}}},
])
def test_unsupported_fields_cannot_be_persisted_or_archived(patch):
    with pytest.raises(ValueError):
        validated_preferences(patch)


def test_screen_and_grid_state_supports_actual_ui_shapes():
    prefs = {"desk.watch": [], "desk.scr": {
        "preset": None, "sectors": ["科技"], "sort": {"key": "mcap", "dir": -1, "mode": "abs"},
        "mine": [{"n": "我的策略 1", "cap": ["10", ""], "sectors": [], "up": True}], "page": 0,
    }, "desk.gSrc": "我的关注", "desk.gCells": [None, "TEST"], "desk.view": "grid", "desk.gLay": 6}
    assert validated_preferences(prefs) == prefs
