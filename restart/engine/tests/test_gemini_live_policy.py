"""Gemini Live 话术与命中策略：名单、名词表、静默调度、没做却说做了的核对，以及口语说法落点。"""

from __future__ import annotations

import asyncio
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ibkr_engine import gemini_live
from ibkr_engine import gemini_live_policy as policy
from ibkr_engine.ai_actions import resolve_and_validate_ui_navigation
from ibkr_engine.ai_tools_core import build_system_prompt
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app
from test_ai_live_audio_pipeline import _FakeGws

ORIGIN = {"Origin": "http://testserver"}


@pytest.fixture()
def live(engine, monkeypatch):
    """接上假的 Gemini 上游，返回（建连函数, 每次连接的假上游列表）。"""
    monkeypatch.setattr(gemini_live, "get_gemini_api_key", lambda: "AIzaFakeKeyForTests000")
    monkeypatch.setattr(gemini_live, "resolve_live_model", lambda _k: asyncio.sleep(0, result="models/gemini-4-live"))
    box: list[_FakeGws] = []
    plans: list[dict] = []

    async def _connect(_url: str, **_kw):
        gws = _FakeGws(**(plans.pop(0) if plans else {}))
        box.append(gws)
        return gws

    monkeypatch.setattr(gemini_live.websockets, "connect", _connect)
    client = TestClient(create_app(engine))

    def _open():
        hdr = {**ORIGIN, "X-CSRF-Token": panel_csrf_token(engine)}
        ticket = client.post("/api/ai/live-ticket", json={}, headers=hdr).json()["ticket"]
        return client.websocket_connect(f"/api/ai/live-ws?ticket={ticket}&audio=bin", headers=ORIGIN)

    return _open, box, plans


def _until(ws, kind: str) -> list[dict]:
    seen = []
    while not seen or seen[-1]["type"] != kind:
        seen.append(ws.receive_json())
        assert len(seen) < 20, seen
    return seen


def _call(name: str, args: dict, cid: str = "c1") -> dict:
    return {"toolCall": {"functionCalls": [{"id": cid, "name": name, "args": args}]}}


def _tool_reply(gws: _FakeGws) -> dict:
    return next(m for m in gws.sent if "toolResponse" in m)["toolResponse"]["functionResponses"][0]


def test_setup_carries_stock_directory_and_vocabulary(live):
    open_ws, box, _ = live
    with open_ws() as ws:
        assert ws.receive_json()["type"] == "ready"
    setup = box[0].sent[0]["setup"]
    text = setup["systemInstruction"]["parts"][0]["text"]
    assert "SPCX(" in text and "SpaceX".lower() in text.lower() and "闪迪" in text
    vocab = setup["inputAudioTranscription"]["customVocabulary"]
    assert "SPCX" in vocab and len(vocab) <= 96


def test_setup_drops_vocabulary_when_upstream_rejects_it(live):
    open_ws, box, plans = live
    plans.append({"setup_responses": [{"error": {"message": "Unknown name customVocabulary"}}]})
    with open_ws() as ws:
        assert ws.receive_json()["type"] == "ready"
    assert len(box) == 2
    assert box[1].sent[0]["setup"]["inputAudioTranscription"] == {}
    assert "proactivity" in box[1].sent[0]["setup"], "只去掉名词表，其余配置不能跟着降级"


def test_open_spacex_by_name_navigates_silently(live):
    open_ws, box, _ = live
    with open_ws() as ws:
        ws.receive_json()
        box[0].push_upstream(_call("ui_navigate", {"page": "stock", "symbol": "SpaceX"}))
        events = _until(ws, "ui_done")
    assert any(e.get("navigate") == "#stock/SPCX" for e in events)
    assert _tool_reply(box[0])["scheduling"] == "SILENT"


def test_failed_navigation_is_spoken_not_silent(live):
    open_ws, box, _ = live
    with open_ws() as ws:
        ws.receive_json()
        box[0].push_upstream(_call("ui_navigate", {"page": "no_such_page"}))
        box[0].push_upstream({"serverContent": {"turnComplete": True}})
        assert "ui_done" not in {e["type"] for e in _until(ws, "turn_complete")}
        for _ in range(50):
            if any("toolResponse" in m for m in box[0].sent):
                break
            time.sleep(0.02)
    reply = _tool_reply(box[0])
    assert reply["response"]["result"]["ok"] is False and "scheduling" not in reply


def test_order_preview_result_is_never_silenced():
    assert not policy.is_quiet_success("prepare_order_preview", {"ok": True})
    assert not policy.is_quiet_success("ui_navigate", {"ok": False})
    assert policy.supports_silent_result("models/gemini-3.8-live")
    assert not policy.supports_silent_result("models/gemini-3.8-live-extended-thinking")


def test_claim_without_action_is_flagged_to_the_screen(live):
    open_ws, box, _ = live
    with open_ws() as ws:
        ws.receive_json()
        box[0].push_upstream({"serverContent": {"inputTranscription": {"text": "把弹窗关掉"}}})
        box[0].push_upstream({"serverContent": {"outputTranscription": {"text": "好的，已为您关闭预览弹窗。"}, "turnComplete": True}})
        assert "unbacked_claim" in {e["type"] for e in _until(ws, "turn_complete")}


def test_claim_guard_accepts_backed_claims_and_status_reports():
    g = policy.ClaimGuard()
    g.user_spoke(new_turn=True, now=100.0)
    g.tool_done("ui_navigate", {"ok": True}, 99.0)  # 字幕晚于工具到达
    assert not g.is_unbacked("已为您打开 ANT。")
    g.user_spoke(new_turn=False, now=200.0)
    assert g.is_unbacked("已重新为您生成核对窗。")
    g.tool_done("prepare_order_preview", {"ok": False}, 201.0)
    assert g.is_unbacked("已帮您撤销这笔挂单。")
    g.tool_done("open_orders", {"ok": True}, 202.0)
    assert g.is_unbacked("已为您撤销这笔挂单。"), "只读查询不能证明做过动作"
    for harmless in ("您已成功生成买入委托。", "已为您查询到两笔挂单。", "好的，已切回旺财待命。", "没有找到这只股票。", "好的，已为您关闭实时语音。"):
        assert not g.is_unbacked(harmless)


def test_silent_success_does_not_vouch_for_later_claims_without_turn_end(live, monkeypatch):
    """静默后上游不发 turnComplete，下一句空口声称仍要被抓到，两句用户话也要分开落库。"""
    monkeypatch.setattr(policy, "_CLAIM_TOOL_LOOKBACK_SEC", 0.0)
    saved: list[str] = []
    monkeypatch.setattr(gemini_live, "_persist_ai_turn", lambda *_a, **kw: saved.append(kw["user_text"]))
    open_ws, box, _ = live
    with open_ws() as ws:
        ws.receive_json()
        box[0].push_upstream({"serverContent": {"inputTranscription": {"text": "打开 SpaceX"}}})
        box[0].push_upstream(_call("ui_navigate", {"page": "stock", "symbol": "SpaceX"}))
        _until(ws, "ui_done")
        for _ in range(200):  # 等工具结果真的交回去了再说下一句；只等固定时间，机器忙时会失败
            if any("toolResponse" in m for m in box[0].sent):
                break
            time.sleep(0.02)
        time.sleep(0.1)
        box[0].push_upstream({"serverContent": {"inputTranscription": {"text": "把弹窗关掉"}}})
        box[0].push_upstream({"serverContent": {"outputTranscription": {"text": "已为您关闭弹窗。"}, "turnComplete": True}})
        assert "unbacked_claim" in {e["type"] for e in _until(ws, "turn_complete")}
    assert saved[:2] == ["打开 SpaceX", "把弹窗关掉"]


def test_silent_is_turned_off_after_upstream_rejects_it(live, monkeypatch):
    monkeypatch.setattr(policy.SilentResults, "rejected", False)
    open_ws, box, _ = live
    with open_ws() as ws:
        ws.receive_json()
        box[0].push_upstream(_call("ui_navigate", {"page": "positions"}))
        _until(ws, "ui_done")
        box[0].push_upstream(RuntimeError("received 1007 (invalid frame payload data)"))
        _until(ws, "error")
    assert policy.SilentResults.rejected
    with open_ws() as ws:
        ws.receive_json()
        box[1].push_upstream(_call("ui_navigate", {"page": "positions"}))
        for _ in range(100):
            if any("toolResponse" in m for m in box[1].sent):
                break
            time.sleep(0.02)
    assert "scheduling" not in _tool_reply(box[1])


def test_vocabulary_is_kept_when_upstream_blames_something_else():
    assert policy.is_vocabulary_unsupported("", 1007)
    assert not policy.is_vocabulary_unsupported("contextWindowCompression not supported", 1007)


def test_live_rules_cover_the_agreed_behaviour_without_touching_other_modes():
    live_txt = build_system_prompt("live")
    for must in ("严禁凭记忆说某公司没上市", "没做到不许说做到", "不超过 30 个字", "没有止损，有裸空风险", "只追问缺的那一项"):
        assert must in live_txt
    for mode in ("text", "codex"):
        assert "没做到不许说做到" not in build_system_prompt(mode)


@pytest.mark.parametrize(
    ("spoken", "want"),
    [
        ("SpaceX", "SPCX"), ("Space X", "SPCX"), ("spacex", "SPCX"), ("太空探索", "SPCX"), ("斯佩斯X", "SPCX"),
        ("闪迪", "SNDK"), ("谷歌", "GOOGL"), ("英伟达", "NVDA"), ("NVIDIA", "NVDA"), ("特斯拉", "TSLA"), ("Tesla", "TSLA"),
        ("苹果", "AAPL"), ("Apple", "AAPL"), ("微软", "MSFT"), ("CoreWeave", "CRWV"), ("Palantir", "PLTR"), ("美光", "MU"),
        ("ANT", "ANT"),
    ],
)
def test_company_names_the_model_may_pass_all_land_on_the_right_stock(engine, spoken, want):
    target, err = resolve_and_validate_ui_navigation(engine, "stock", raw_sym=spoken)
    assert err is None and target == f"#stock/{want}"


def test_policy_module_never_imports_trading():
    src = Path(policy.__file__).read_text(encoding="utf-8")
    assert "ibkr_engine.trading" not in src and "submit" not in src
