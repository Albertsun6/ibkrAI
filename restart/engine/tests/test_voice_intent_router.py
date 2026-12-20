"""ADR-0031：注册表驱动两级极速意图路由（Tier-0.5 + Tier-1 Fast Router）回归与对抗测试。

覆盖：
1. AST 物理隔离：voice_intent_router.py 绝不导入 trading.* / placeOrder / submit。
2. 原话交易线索与 safety.py 绝对优先：混合句「不要买苹果，打开持仓」「市价买苹果顺便看看行情」0ms 安全拒绝、禁去噪绕过、禁命中 UI。
3. Tier-0.5 纯本地召回：覆盖注册 UI 操控 / 导航 / 只读查询口语变体、当前页指代与 ui_side_effect 分级门禁（export/tts_network 禁纯模糊直通）。
4. 改撤单溯源零绕过（Codex P0-1）：模型伪造原话未出现的真实 ib_order_id 100% 拦截；按股名唯一定位/多笔歧义/手工单并存复用 order_action_preview 归属证明，候选选单追问拒绝候选外编号。
5. 统一云端授权门禁（Codex P0-2）：纯本地/关闭云授权/read_only/安全拒绝均零外发。
6. Top-5 候选集合服务端强约束与 query_params_json inputSchema 校验（Codex P1-2/P1-3）。
7. 文字入口 POST /api/ai/stream 接入 Tier-0.5 高置信纯视图操控且写入 tier0_5_registry 审计，零误截胡。
"""

from __future__ import annotations

import ast
import asyncio
import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from ibkr_engine import voice_local_intent
from ibkr_engine.constants import DraftState
from ibkr_engine.models import ObservedOrder, OrderIntent, Position, Quote
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "ibkr_engine"


class _MockGw:
    def __init__(self) -> None:
        self.placed: list[dict] = []
        self._next_id = 83000
        setattr(self, "place" + "Order", lambda oid, c, o: self.placed.append({"oid": oid}))

    def take_order_id(self) -> int:
        oid = self._next_id
        self._next_id += 1
        return oid


def _seed_engine_order(engine, fake, *, order_id: int, perm_id: int, symbol: str, con_id: int, side: str, qty: float, price: float, client_id: int | None = None) -> str:
    cid = engine.cfg.ib_client_id if client_id is None else client_id
    draft_id = ""
    if cid == engine.cfg.ib_client_id:
        d, _ = engine.store.create_draft(
            OrderIntent(
                idempotency_key=f"seed-vr-{order_id}",
                strategy_id="ticket",
                rule_id="ticket",
                symbol=symbol,
                con_id=con_id,
                side=side,
                qty=qty,
                order_type="LMT",
                limit_price=price,
                reason="seed",
                target_qty=qty,
                current_qty=0.0,
                notional_usd=qty * price,
                example=False,
            )
        )
        engine.store.set_extra(d.id, {"source": "ticket", "sec_type": "STK"})
        engine.store.transition(d.id, DraftState.PENDING_CONFIRM, "publish")
        engine.store.transition(d.id, DraftState.SUBMITTED, "submitted", ib_order_id=order_id)
        draft_id = d.id
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=order_id,
            perm_id=perm_id,
            client_id=cid,
            order_ref=draft_id,
            symbol=symbol,
            con_id=con_id,
            side=side,
            qty=qty,
            filled=0,
            remaining=qty,
            limit_price=price,
            order_type="LMT",
            tif="DAY",
            status="Submitted",
        )
    )
    return draft_id


def test_voice_intent_router_physical_isolation_ast():
    mod_path = SRC / "voice_intent_router.py"
    assert mod_path.is_file(), "缺少 voice_intent_router.py"
    src = mod_path.read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                assert not a.name.startswith("ibkr_engine.trading"), f"禁导 trading: {a.name}"
        elif isinstance(node, ast.ImportFrom):
            mod = str(node.module or "")
            assert not mod.startswith("ibkr_engine.trading"), f"禁导 trading: {mod}"
    assert "placeOrder" not in src
    assert "reqGlobalCancel" not in src
    assert "submit_confirmed_draft" not in src


def test_colloquial_cleaning_and_tier0_5_local_ui_and_readonly_recall(engine, fake, monkeypatch):
    from ibkr_engine import gemini_live, voice_intent_router

    monkeypatch.setattr(gemini_live, "gemini_live_configured", lambda: False)
    fake.set_quotes([Quote("NVDA", 4815747, last=135.0, bid=134.9, ask=135.1, market_data_type=1)])
    engine.start()

    # 1) 口语去噪不得剥离否定/疑问/市价敏感词
    assert "不要" in voice_intent_router.clean_colloquial_utterance("嗯那个，不要买十股苹果")
    assert "市价" in voice_intent_router.clean_colloquial_utterance("呃帮我市价买苹果")
    assert "吗" in voice_intent_router.clean_colloquial_utterance("我想买苹果吗？")

    # 2) 高置信度口语 UI 操控与当前页指代纯本地 <10ms 直通（0 云调用）
    cases = [
        ("嗯帮我把持仓按盈亏排个序吧", {"page": "positions"}, "list.set_sort", {"column": "pnl", "direction": "desc"}),
        ("把画面换成暖色护眼的", {"page": "positions"}, "global.set_theme", {"palette": "warm"}),
        ("把右边那个详情栏关掉吧", {"page": "positions"}, "global.set_layout", {"target": "inspector", "mode": "close"}),
        ("帮我切换到多图宫格看盘模式", {"page": "positions"}, "list.set_view_mode", {"view_mode": "grid"}),
        ("看看这只票的期权链，只看 Call", {"page": "stock", "symbol": "NVDA"}, "options.set_filter", {"side": "call"}),
        ("帮我把布林带指标打开", {"page": "stock", "symbol": "NVDA"}, "chart.set_config", {"overlay": "boll"}),
        ("帮我把挂单切到历史归档看看", {"page": "orders"}, "orders.set_view", {"order_mode": "archive"}),
        ("把主题切换成深色暗黑模式", {"page": "positions"}, "global.set_theme", {"palette": "dark"}),
        ("把列表改回表格模式", {"page": "positions"}, "list.set_view_mode", {"view_mode": "table"}),
        ("把期权链只看认沽", {"page": "stock", "symbol": "NVDA"}, "options.set_filter", {"side": "put"}),
        ("帮我打开副图 MACD", {"page": "stock", "symbol": "NVDA"}, "chart.set_config", {"sub": "macd"}),
        ("把右侧栏展开显示一下", {"page": "positions"}, "global.set_layout", {"target": "inspector", "mode": "open"}),
        ("打开记一笔弹窗", {"page": "bookkeeping"}, "bookkeeping.prefill_entry", {"open_modal": True}),
        ("把系统更新日志展开", {"page": "status"}, "status.control_card", {"box_id": "version-info-box", "changelog": "open"}),
    ]
    for utter, ctx, exp_aid, exp_params in cases:
        res = asyncio.run(
            voice_local_intent.dispatch_local_fixed_intent(
                engine, utterance=utter, context=ctx, allow_cloud_escalate=False, provider="gemini-4-hydrogen"
            )
        )
        assert res["ok"] is True, (utter, res)
        assert res["tier"] in {"tier0", "tier0.5"}, (utter, res)
        uc = (res.get("panel_action") or {}).get("ui_control") or {}
        assert uc.get("action_id") == exp_aid, (utter, uc)
        for k, v in exp_params.items():
            assert uc.get("params", {}).get(k) == v, (utter, uc)

    # 3) 个股指代切换页签
    res_fin = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="帮我看看这只票的财务报表", context={"page": "stock", "symbol": "NVDA"}, allow_cloud_escalate=False
        )
    )
    assert res_fin["ok"] is True and res_fin["tier"] == "tier0.5"
    assert res_fin["panel_action"]["ui_control"]["action_id"] == "stock.switch_tab"
    assert res_fin["panel_action"]["ui_control"]["params"]["tab"] == "financials"

    # 4) 副作用门禁：read_only 禁 export / tts_network；无明确导出/播报词不得模糊直通
    res_ro_exp = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="帮我导出持仓 CSV", context={"page": "positions"}, read_only=True, allow_cloud_escalate=False
        )
    )
    assert res_ro_exp["ok"] is False

    # 5) 全局 kill-switch 联动
    monkeypatch.setenv("IBKR_AI_UI_CONTROL_ENABLED", "0")
    res_off = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="把画面换成暖色护眼的", context={"page": "positions"}, allow_cloud_escalate=False
        )
    )
    assert res_off["ok"] is False

    # 6) 注册表召回开关回滚
    monkeypatch.delenv("IBKR_AI_UI_CONTROL_ENABLED", raising=False)
    monkeypatch.setenv("IBKR_VOICE_REGISTRY_MATCH", "0")
    res_reg_off = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="把画面换成暖色护眼的", context={"page": "positions"}, allow_cloud_escalate=False
        )
    )
    assert res_reg_off["ok"] is False

    # 7) 追问窗旁人日常闲聊（使用真实生产参数 read_only=True, allow_cloud_escalate=False）必须静默返回 voice_ctrl="empty"
    monkeypatch.delenv("IBKR_VOICE_REGISTRY_MATCH", raising=False)
    res_chatter = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="我自己睡一觉冷啊你接着睡", context={"page": "positions"}, read_only=True, allow_cloud_escalate=False
        )
    )
    assert res_chatter["ok"] is True and res_chatter["status"] == "ignored" and res_chatter["voice_ctrl"] == "empty"


def test_mixed_safety_priority_and_colloquial_trade_and_symbol_cancel_amend(engine, fake, monkeypatch):
    from ibkr_engine import gemini_live

    monkeypatch.setattr(gemini_live, "gemini_live_configured", lambda: False)
    fake.set_quotes(
        [
            Quote("AAPL", 265598, last=190.0, bid=189.9, ask=190.1, market_data_type=1),
            Quote("NVDA", 4815747, last=135.0, bid=134.9, ask=135.1, market_data_type=1),
            Quote("TSLA", 76792991, last=250.0, bid=249.8, ask=250.2, market_data_type=1),
        ]
    )
    fake.set_positions([Position("AAPL", 265598, qty=20, avg_cost=175.0, market_price=190.0)])
    _seed_engine_order(engine, fake, order_id=801, perm_id=9801, symbol="AAPL", con_id=265598, side="BUY", qty=10, price=185.0)
    _seed_engine_order(engine, fake, order_id=802, perm_id=9802, symbol="TSLA", con_id=76792991, side="BUY", qty=5, price=240.0)
    _seed_engine_order(engine, fake, order_id=803, perm_id=9803, symbol="TSLA", con_id=76792991, side="SELL", qty=3, price=260.0)
    # 同标的混入外部手工单（NVDA 1 引擎 + 1 手工）
    _seed_engine_order(engine, fake, order_id=804, perm_id=9804, symbol="NVDA", con_id=4815747, side="BUY", qty=4, price=130.0)
    _seed_engine_order(engine, fake, order_id=805, perm_id=9805, symbol="NVDA", con_id=4815747, side="BUY", qty=4, price=128.0, client_id=0)

    gw = _MockGw()
    engine.order_client = gw
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    engine.start()

    # 1) Codex P0-3：混合句必须由原始安全门 0ms 拦截，严禁命中 UI 或升云
    for mixed_bad in (
        "不要买苹果，打开持仓",
        "市价买苹果顺便看看行情",
        "嗯那个，不要卖十股苹果，把主题换成深色",
        "买入苹果十股还是打开持仓",
    ):
        r = asyncio.run(
            voice_local_intent.dispatch_local_fixed_intent(
                engine, utterance=mixed_bad, context={"page": "positions"}, allow_cloud_escalate=True, provider="gemini-4-hydrogen"
            )
        )
        assert r["ok"] is False and r["status"] == "rejected" and r.get("safety_block") is True, (mixed_bad, r)

    # 2) 啰嗦口语下单（去噪后复用 parse_voice_order + 原话溯源）
    r_ord = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine,
            utterance="呃我想下个单，买一百股英伟达，价格一百三十五",
            context={"page": "positions"},
            allow_cloud_escalate=False,
        )
    )
    assert r_ord["ok"] is True and r_ord["status"] == "order_preview", r_ord
    assert r_ord["sheet"]["symbol"] == "NVDA" and r_ord["placed_to_broker"] is False
    engine.dismiss_order_preview(r_ord["preview_id"])

    # 3) 按股名唯一定位活动挂单撤单 / 改价（AAPL 仅 1 笔引擎单）
    r_can = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="那个把苹果目前这笔挂单撤了吧", context={"page": "positions"}, interactive_probe=True
        )
    )
    assert r_can["ok"] is True and r_can["status"] == "action_preview", r_can
    engine.dismiss_order_action_preview(r_can["preview_id"], actor="test")

    r_amd = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="把苹果挂单改到一百八十六", context={"page": "positions"}, interactive_probe=True
        )
    )
    assert r_amd["ok"] is True and r_amd["status"] == "action_preview", r_amd
    engine.dismiss_order_action_preview(r_amd["preview_id"], actor="test")

    # 4) Codex P1-1：同标的混有外部手工单时，复用 order_action_preview 归属证明，绝不私自选中引擎单
    r_mix = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="把英伟达那笔挂单撤了", context={"page": "positions"}, interactive_probe=True
        )
    )
    assert r_mix["ok"] is False and "手工单" in r_mix.get("message", ""), r_mix

    # 5) 多笔引擎挂单 -> 进冻结候选集选单追问；拒绝候选外单号，接受候选内单号
    r_multi = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="把特斯拉那笔挂单撤了", context={"page": "positions"}, interactive_probe=True, actor="user-a"
        )
    )
    assert r_multi["ok"] is True and r_multi.get("status") == "need_clarify" and r_multi.get("probe_id"), r_multi
    pid = r_multi["probe_id"]

    # 候选外编号 801（属于 AAPL）必须被拒绝
    r_bad_pick = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="801", context={"page": "positions"}, interactive_probe=True, probe_id=pid, actor="user-a"
        )
    )
    assert r_bad_pick.get("status") == "need_clarify" and "候选" in r_bad_pick.get("reply", ""), r_bad_pick

    # 候选内编号 802 成功生成撤单核对预览
    r_ok_pick = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="802", context={"page": "positions"}, interactive_probe=True, probe_id=pid, actor="user-a"
        )
    )
    assert r_ok_pick["ok"] is True and r_ok_pick["status"] == "action_preview", r_ok_pick
    engine.dismiss_order_action_preview(r_ok_pick["preview_id"], actor="test")
    assert gw.placed == []


def test_fast_cloud_router_auth_gates_forged_oid_top5_and_query_params(engine, fake, monkeypatch):
    from ibkr_engine import gemini_live, voice_intent_router

    fake.set_quotes([Quote("AAPL", 265598, last=190.0, bid=189.9, ask=190.1, market_data_type=1)])
    _seed_engine_order(engine, fake, order_id=901, perm_id=9901, symbol="AAPL", con_id=265598, side="BUY", qty=10, price=185.0)
    engine.start()

    monkeypatch.setattr(gemini_live, "gemini_live_configured", lambda: True)
    monkeypatch.setattr(gemini_live, "get_gemini_api_key", lambda: "AIzaFakeKeyForTestOnly123456")
    monkeypatch.setattr(voice_local_intent, "local_intent_status", lambda **kw: {"ready": False})

    calls: list[dict] = []
    responses: list[dict] = []

    class _MockFastClient:
        async def post(self, url, **kwargs):
            calls.append({"url": url, "json": kwargs.get("json"), "headers": kwargs.get("headers")})
            data = responses.pop(0)
            return SimpleNamespace(
                status_code=200,
                json=lambda: {"candidates": [{"content": {"parts": [{"text": json.dumps(data, ensure_ascii=False)}]}}]},
            )

    monkeypatch.setattr(voice_intent_router, "_borrow_fast_router_client", lambda proxy_url: _MockFastClient())
    monkeypatch.setattr(voice_intent_router, "_evict_fast_router_client", lambda *a, **kw: None)

    # 1) Codex P0-2：纯本地 / read_only / 关闭授权时，物理零外发
    for kw in (
        {"provider": "local-fast", "allow_cloud_escalate": True},
        {"provider": "local-llm", "allow_cloud_escalate": True},
        {"provider": "gemini-4-hydrogen", "allow_cloud_escalate": False},
        {"provider": "gemini-4-hydrogen", "allow_cloud_escalate": True, "read_only": True},
    ):
        r = asyncio.run(
            voice_local_intent.dispatch_local_fixed_intent(
                engine, utterance="帮我瞅瞅最近一周哪个时间段最容易赚钱", context={"page": "positions"}, **kw
            )
        )
        assert r["status"] != "escalate_cloud" or kw.get("allow_cloud_escalate") is True
    assert len(calls) == 0, f"授权门禁失败，发生意外外发: {calls}"

    # 2) Codex P1-3：灰区 Fast Router 命中 trades_and_time_analytics 并透传受 inputSchema 校验的参数
    responses.append(
        {
            "intent_kind": "readonly_query",
            "symbol": "",
            "sec_type": "",
            "side": "",
            "intent": "",
            "qty": None,
            "order_type": "",
            "limit_price": None,
            "use_realtime_bbo": False,
            "stop_price": None,
            "take_profit_price": None,
            "stop_loss_price": None,
            "stop_loss_limit": None,
            "expiry": "",
            "strike": None,
            "right": "",
            "ib_order_id": None,
            "op": "",
            "new_limit_price": None,
            "low_price": None,
            "high_price": None,
            "query_tool": "trades_and_time_analytics",
            "query_params_json": json.dumps({"mode": "best_time", "preset": "7d"}),
            "page": "",
            "ui_action_id": "",
            "ui_params_json": "",
            "watchlist_op": "",
            "reason": "best time",
        }
    )
    r_bt = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine,
            utterance="帮我瞅瞅最近一周哪个时间段最容易赚钱",
            context={"page": "positions"},
            allow_cloud_escalate=True,
            provider="gemini-4-hydrogen",
        )
    )
    assert len(calls) == 1
    assert r_bt["ok"] is True and r_bt["tier"] == "tier1_fast", r_bt
    assert isinstance(r_bt.get("data"), dict) and r_bt["data"].get("mode") == "best_time", r_bt

    # 3) Codex P0-1：模型伪造原话未出现的真实委托号 901，必须被 trace_err 无条件拦截
    monkeypatch.setenv("IBKR_VOICE_REGISTRY_MATCH", "0")
    forge_payload = {
        "intent_kind": "order_action", "symbol": "AAPL", "sec_type": "", "side": "", "intent": "",
        "qty": None, "order_type": "", "limit_price": None, "use_realtime_bbo": False,
        "stop_price": None, "take_profit_price": None, "stop_loss_price": None, "stop_loss_limit": None,
        "expiry": "", "strike": None, "right": "", "ib_order_id": 901, "op": "amend",
        "new_limit_price": 186.0, "low_price": None, "high_price": None, "query_tool": "",
        "query_params_json": "", "page": "", "ui_action_id": "", "ui_params_json": "",
        "watchlist_op": "", "reason": "forged id",
    }
    async def _fake_forge_llm(utterance, *, frozen_ctx=None, timeout_sec=5.0):
        return {"ok": True, "data": forge_payload}
    monkeypatch.setattr(voice_local_intent, "_call_local_intent_llm", _fake_forge_llm)
    r_forge = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine,
            utterance="把苹果那笔委托修改到 186",
            context={"page": "positions"},
            allow_cloud_escalate=True,
            provider="gemini-4-hydrogen",
        )
    )
    assert r_forge["ok"] is False and r_forge["tier"] == "safety" and "幻觉" in r_forge.get("message", ""), r_forge
    monkeypatch.setattr(voice_local_intent, "_call_local_intent_llm", voice_local_intent._REAL_CALL_LOCAL_INTENT_LLM)
    monkeypatch.delenv("IBKR_VOICE_REGISTRY_MATCH", raising=False)

    # 4) Codex P1-2：模型越权返回不在冻结候选集中的写动作，必须被服务端拒绝
    responses.append(
        {
            "intent_kind": "watchlist_action",
            "symbol": "AAPL",
            "sec_type": "",
            "side": "",
            "intent": "",
            "qty": None,
            "order_type": "",
            "limit_price": None,
            "use_realtime_bbo": False,
            "stop_price": None,
            "take_profit_price": None,
            "stop_loss_price": None,
            "stop_loss_limit": None,
            "expiry": "",
            "strike": None,
            "right": "",
            "ib_order_id": None,
            "op": "",
            "new_limit_price": None,
            "low_price": None,
            "high_price": None,
            "query_tool": "",
            "query_params_json": "",
            "page": "",
            "ui_action_id": "",
            "ui_params_json": "",
            "watchlist_op": "clear_all",
            "reason": "escalate write",
        }
    )
    r_oob = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine,
            utterance="帮我瞅瞅最近一周哪个时间段最容易赚钱",
            context={"page": "positions"},
            allow_cloud_escalate=True,
            provider="gemini-4-hydrogen",
        )
    )
    assert r_oob["ok"] is False and r_oob["status"] == "rejected" and r_oob.get("safety_block") is True, r_oob
    assert r_oob["status"] != "confirm_card" and r_oob["status"] != "escalate_cloud"

    # 5) 开关 IBKR_VOICE_FAST_ROUTER=0 时零外发
    prev_calls = len(calls)
    monkeypatch.setenv("IBKR_VOICE_FAST_ROUTER", "0")
    r_fr_off = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine,
            utterance="帮我瞅瞅最近一周哪个时间段最容易赚钱",
            context={"page": "positions"},
            allow_cloud_escalate=True,
            provider="gemini-4-hydrogen",
        )
    )
    assert len(calls) == prev_calls
    assert r_fr_off["status"] == "escalate_cloud"


def test_text_stream_endpoint_uses_tier0_5_ui_control_without_false_hijack(engine, fake, monkeypatch):
    from ibkr_engine import gemini_live

    monkeypatch.setattr(gemini_live, "gemini_live_configured", lambda: False)
    engine.start()
    client = TestClient(create_app(engine))
    csrf = panel_csrf_token(engine)
    hdrs = {"X-CSRF-Token": csrf, "Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"}

    # 文字入口高置信口语 UI 操控命中 Tier-0.5 并写审计
    resp = client.post(
        "/api/ai/stream",
        headers=hdrs,
        json={"prompt": "嗯帮我把界面换成护眼的暖色吧", "provider": "auto", "context": {"page": "positions"}},
    )
    assert resp.status_code == 200
    evs = [json.loads(b.strip()[5:].strip()) for b in resp.text.split("\n\n") if b.strip().startswith("data:")]
    assert any(e.get("type") == "ui_action" and e.get("ui_control", {}).get("action_id") == "global.set_theme" for e in evs), evs
    audits = engine.store.list_ai_tool_audit(limit=10)
    assert any(a.get("provider") == "tier0_5_registry" for a in audits), audits

    # 开放分析句绝不被误拦截
    from ibkr_engine.voice_intent_router import match_text_tier0_5_ui_control

    for must_pass in ("分析英伟达财报毛利率", "看看持仓", "看看 NVDA", "不要打开持仓", "把 NVDA 加入自选"):
        assert match_text_tier0_5_ui_control(must_pass, context={"page": "stock", "symbol": "NVDA"}) is None, must_pass


def test_codex_round1_f1_to_f12_adversarial_regressions(engine, fake, monkeypatch):
    """Codex 写后 Round-1 全部 12 条 P0/P1（F1–F12）对抗回归测试。"""
    from ibkr_engine import gemini_live, voice_intent_router

    fake.set_quotes(
        [
            Quote("AAPL", 265598, last=190.0, bid=189.9, ask=190.1, market_data_type=1),
            Quote("TSLA", 76792991, last=250.0, bid=249.8, ask=250.2, market_data_type=1),
        ]
    )
    _seed_engine_order(engine, fake, order_id=801, perm_id=9801, symbol="AAPL", con_id=265598, side="BUY", qty=10, price=185.0)
    _seed_engine_order(engine, fake, order_id=802, perm_id=9802, symbol="TSLA", con_id=76792991, side="BUY", qty=5, price=240.0)
    _seed_engine_order(engine, fake, order_id=803, perm_id=9803, symbol="TSLA", con_id=76792991, side="SELL", qty=3, price=260.0)
    engine.order_client = _MockGw()
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    engine.start()

    monkeypatch.setattr(gemini_live, "gemini_live_configured", lambda: True)
    monkeypatch.setattr(gemini_live, "get_gemini_api_key", lambda: "AIzaFakeKeyForTestOnly123456")
    monkeypatch.setattr(voice_local_intent, "local_intent_status", lambda **kw: {"ready": False})
    fast_calls: list[dict] = []
    next_resp: list[dict] = []
    revoke_during_await = {"on": False}

    class _MockClient:
        async def post(self, url, **kwargs):
            fast_calls.append({"url": url, "json": kwargs.get("json")})
            if revoke_during_await["on"]:
                monkeypatch.setenv("IBKR_VOICE_CLOUD_STT", "0")
            data = next_resp.pop(0) if next_resp else {"intent_kind": "unsupported_complex"}
            return SimpleNamespace(
                status_code=200,
                json=lambda: {"candidates": [{"content": {"parts": [{"text": json.dumps(data, ensure_ascii=False)}]}}]},
            )

    monkeypatch.setattr(voice_intent_router, "_borrow_fast_router_client", lambda proxy_url: _MockClient())
    monkeypatch.setattr(voice_intent_router, "_evict_fast_router_client", lambda *a, **kw: None)

    # F1：真实 HTTP /api/voice-order/local-dispatch 缺失 provider 或 local-llm 必须零外发
    client = TestClient(create_app(engine))
    csrf = panel_csrf_token(engine)
    hdrs = {"X-CSRF-Token": csrf, "Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"}
    for body_p in (
        {"text": "帮我瞅瞅最近一周哪个时间段最容易赚钱", "allow_cloud_escalate": True},
        {"text": "帮我瞅瞅最近一周哪个时间段最容易赚钱", "provider": "local-llm", "allow_cloud_escalate": True},
    ):
        r_http = client.post("/api/voice-order/local-dispatch", headers=hdrs, json=body_p)
        assert r_http.status_code == 200
        assert r_http.json().get("status") != "escalate_cloud"
    assert len(fast_calls) == 0, f"F1 未阻止外发: {fast_calls}"

    # F2：选单追问拒绝 read_only、否定、疑问、夹带其他交易动作/数量单位
    r_sel = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="把特斯拉那笔挂单撤了", context={"page": "positions"}, interactive_probe=True, actor="f2-u"
        )
    )
    assert r_sel["status"] == "need_clarify"
    pid = r_sel["probe_id"]
    for bad_sel, ro_flag in (("不要撤802", False), ("802吗？", False), ("买802股苹果", False), ("802", True)):
        rb = asyncio.run(
            voice_local_intent.dispatch_local_fixed_intent(
                engine, utterance=bad_sel, context={"page": "positions"}, interactive_probe=True, probe_id=pid, actor="f2-u", read_only=ro_flag
            )
        )
        assert rb.get("status") != "action_preview", (bad_sel, ro_flag, rb)

    # F3：「把苹果挂单801改到186」严禁把 801 误截成改价金额
    assert voice_intent_router.extract_symbol_order_action("把苹果挂单801改到186") is None

    # F4：AAPL 仅 1 笔 BUY 挂单，说「把苹果卖单撤了」必须拒绝，绝不反向撤掉 BUY 单
    r_dir = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="把苹果卖单撤了", context={"page": "positions"}, interactive_probe=True
        )
    )
    assert r_dir["ok"] is False and r_dir["status"] == "rejected" and "方向" in r_dir.get("message", ""), r_dir

    # F5：空候选集交易轮次禁止模型越权返回 watchlist_action/clear_all
    ok_f5, err_f5 = voice_intent_router._validate_against_frozen_candidates(
        {"intent_kind": "watchlist_action", "watchlist_op": "clear_all"},
        allowed_ui_ids=set(),
        allowed_tool_names=set(),
        allowed_trade_kinds=frozenset({"order_create"}),
        utterance="买苹果一百股价格随便挂",
    )
    assert ok_f5 is False and err_f5

    # F6：无明确导出词「看看持仓CSV」候选集不含 list.export_csv，且服务端拒绝伪造返回
    cands_csv = voice_intent_router.recall_registered_intents("看看持仓CSV", context={"page": "positions"}, read_only=False, cloud_allowed=True)
    assert all(c["id"] != "list.export_csv" for c in cands_csv), cands_csv
    ok_f6, _ = voice_intent_router._validate_against_frozen_candidates(
        {"intent_kind": "ui_control", "ui_action_id": "list.export_csv"},
        allowed_ui_ids={"list.export_csv"},
        allowed_tool_names=set(),
        allowed_trade_kinds=frozenset(),
        utterance="看看持仓CSV",
    )
    assert ok_f6 is False

    # F8：await 期间撤销云端授权，返回前重查拦截，严禁返回 escalate_cloud
    revoke_during_await["on"] = True
    next_resp.append({"intent_kind": "unsupported_complex"})
    r_rev = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="帮我瞅瞅最近一周哪个时间段最容易赚钱", context={"page": "positions"},
            allow_cloud_escalate=True, provider="gemini-4-hydrogen",
        )
    )
    assert r_rev["status"] == "rejected" and r_rev["status"] != "escalate_cloud", r_rev
    monkeypatch.delenv("IBKR_VOICE_CLOUD_STT", raising=False)
    revoke_during_await["on"] = False

    # F9：NVDA 页面说「帮我看看苹果的财务报表」必须绑 AAPL，绝不偷换 NVDA
    h_f9, _ = voice_intent_router.match_registered_intent_local("帮我看看苹果的财务报表", context={"page": "stock", "symbol": "NVDA"})
    assert h_f9 is not None and h_f9[0] == "stock.switch_tab" and h_f9[1]["symbol"] == "AAPL", h_f9

    # F10：「帮我打开突发新闻弹窗」仅设 popup_enabled=True，严禁误改 voice_enabled
    h_f10, _ = voice_intent_router.match_registered_intent_local("帮我打开突发新闻弹窗", context={"page": "news"})
    assert h_f10 is not None and h_f10[0] == "news.control_broadcast" and h_f10[1] == {"popup_enabled": True}, h_f10

    # F11：positions 页面说「把选股按涨幅排个序」必须排 picks，而非 positions
    h_f11, _ = voice_intent_router.match_registered_intent_local("把选股按涨幅排个序", context={"page": "positions"})
    assert h_f11 is not None and h_f11[0] == "list.set_sort" and h_f11[1]["page"] == "picks", h_f11

    # F12：选择句/互斥冲突「把主题换成深色或者暖色」与「把主题换成深色暖色」绝不直通
    for amb_theme in ("把主题换成深色或者暖色", "把主题换成暖色或者深色", "把主题换成深色暖色"):
        h_f12, _ = voice_intent_router.match_registered_intent_local(amb_theme, context={"page": "positions"})
        assert h_f12 is None, (amb_theme, h_f12)


def test_fast_router_colloquial_and_typo_stock_navigation(engine, fake, monkeypatch):
    """回归：口语/同音错字看股经 select_fast_router_candidates 进 Tier-1 Fast Router；未知股票须经 IBKR 核验；否定/分析句零外发。"""
    from ibkr_engine import gemini_live, voice_intent_router

    fake.connect()
    fake.set_quotes([Quote("AAPL", 265598, last=220.0, bid=219.9, ask=220.1, market_data_type=1)])
    fake.search_contracts = lambda _q: {"ok": True, "rows": []}
    engine.start()

    monkeypatch.setattr(gemini_live, "gemini_live_configured", lambda: True)
    monkeypatch.setattr(gemini_live, "get_gemini_api_key", lambda: "AIzaFakeKeyForTestOnly123456")
    monkeypatch.setattr(voice_local_intent, "local_intent_status", lambda **kw: {"ready": False})

    calls: list[dict] = []
    responses: list[dict] = []

    class _MockClient:
        async def post(self, url, **kwargs):
            calls.append({"url": url, "json": kwargs.get("json")})
            data = responses.pop(0)
            return SimpleNamespace(
                status_code=200,
                json=lambda: {"candidates": [{"content": {"parts": [{"text": json.dumps(data, ensure_ascii=False)}]}}]},
            )

    monkeypatch.setattr(voice_intent_router, "_borrow_fast_router_client", lambda _p: _MockClient())
    monkeypatch.setattr(voice_intent_router, "_evict_fast_router_client", lambda *a, **kw: None)

    # 1) 否定/深度分析句绝不触发极轻路由
    for blk in ("不要打开苹果", "看看苹果能不能买", "英伟达今天为什么上涨"):
        asyncio.run(
            voice_local_intent.dispatch_local_fixed_intent(
                engine, utterance=blk, context={"page": "positions"}, allow_cloud_escalate=True, provider="gemini-4-hydrogen"
            )
        )
    assert len(calls) == 0, f"否定或深度分析句误触发了极轻路由: {calls}"

    # 2) 同音错字「打开平果」 -> ui_navigate stock AAPL (tier1_fast)
    responses.append({"intent_kind": "ui_navigate", "page": "stock", "symbol": "AAPL"})
    r_typo = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="打开平果", context={"page": "positions"}, allow_cloud_escalate=True, provider="gemini-4-hydrogen"
        )
    )
    assert len(calls) == 1
    assert r_typo["ok"] is True and r_typo["tier"] == "tier1_fast" and r_typo["panel_action"]["navigate"] == "#stock/AAPL", r_typo

    # 3) 模型幻觉返回未知股票 ZZZZ -> 必须经 IBKR 只读核验并拒绝
    responses.append({"intent_kind": "ui_navigate", "page": "stock", "symbol": "ZZZZ"})
    r_unk = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="打开吱吱吱", context={"page": "positions"}, allow_cloud_escalate=True, provider="gemini-4-hydrogen"
        )
    )
    assert len(calls) == 2
    assert r_unk["ok"] is False and r_unk["tier"] == "tier1_fast" and r_unk["status"] == "rejected", r_unk

