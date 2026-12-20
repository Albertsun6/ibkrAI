"""IBKR 常见拒单与警告报错中文化 + 确认弹窗全家族零冗余清理专项测试。"""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.ib.ibapi_whatif_contracts import IbapiWhatIfContractsMixin
from ibkr_engine.models import Position
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.order_ticket import TicketMarket, prepare_ticket
from ibkr_engine.trading.ib_error_zh import (
    format_ibkr_error_zh,
    format_ibkr_warnings_zh,
    translate_ibkr_error,
)
from ibkr_engine.trading.order_ack import finalize_amend_ack, finalize_cancel_ack, finalize_place_ack
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "ibkr_engine" / "web" / "static"


@pytest.mark.parametrize(
    ("raw", "expected_kind", "must_contain", "must_not_contain"),
    [
        # 实盘截图原串：初始保证金不足
        (
            "201 Order rejected - reason:YOUR ORDER IS NOT ACCEPTED. IN ORDER TO OBTAIN THE DESIRED POSITION "
            "YOUR EQUITY WITH LOAN VALUE [73114.99 USD] MUST EXCEED THE INITIAL MARGIN [74674.14 USD]",
            "margin_insufficient",
            ["保证金不足", "$73,114.99", "$74,674.14", "差 $1,559.15", "[#201]"],
            ["YOUR ORDER IS NOT ACCEPTED", "EQUITY WITH LOAN VALUE"],
        ),
        # 负数含贷权益 + 千分位 + <br> 换行
        (
            "201 Order rejected - reason:YOUR EQUITY WITH LOAN VALUE [-1,234.56 USD]<br>"
            "MUST EXCEED THE MAINTENANCE MARGIN [5,000.00 USD]",
            "margin_insufficient",
            ["保证金不足", "-$1,234.56", "维持保证金", "$5,000.00", "差 $6,234.56", "[#201]"],
            ["<br>", "MUST EXCEED"],
        ),
        # 非美元币种 HKD
        (
            "201 Order rejected - reason:YOUR EQUITY WITH LOAN VALUE [50000.00 HKD] MUST EXCEED THE INITIAL MARGIN [62000.50 HKD]",
            "margin_insufficient",
            ["50,000.00 HKD", "62,000.50 HKD", "差 12,000.50 HKD", "[#201]"],
            ["$"],
        ),
        # 两侧币种不同：不强行算差额
        (
            "201 Order rejected - reason:YOUR EQUITY WITH LOAN VALUE [10000.00 USD] MUST EXCEED THE INITIAL MARGIN [90000.00 HKD]",
            "margin_insufficient",
            ["$10,000.00", "90,000.00 HKD", "[#201]"],
            ["差 "],
        ),
        # 现金账户资金不足
        (
            "201 Order rejected - reason:CASH AVAILABLE: 1200.50 USD; CASH NEEDED FOR THIS ORDER AND OTHER PENDING ORDERS: 3500.00 USD",
            "cash_insufficient",
            ["现金不足", "$1,200.50", "$3,500.00", "差 $2,299.50", "[#201]"],
            ["CASH AVAILABLE"],
        ),
        # 卖空券源受限（无错误码的 rejectReason，不应伪造 [#201]）
        (
            "Order rejected - reason:Shares not available for short sale",
            "short_restricted",
            ["无可用融券额度", "卖空"],
            ["[#201]", "not available for short sale"],
        ),
        # 盘外碎股拒单
        (
            "201 Order rejected - reason:Odd lots are not allowed outside regular trading hours",
            "odd_lot",
            ["盘外/夜盘不支持碎股", "[#201]"],
            ["Odd lots"],
        ),
        # 110 最小报价单位
        (
            "110 The price does not conform to the minimum price variation for this contract.",
            "tick_size",
            ["最小报价单位", "[#110]"],
            ["minimum price variation"],
        ),
        # NBBO / 价格带限制
        (
            "201 Order rejected - reason:Limit price too far outside of NBBO",
            "price_band",
            ["超出交易所允许偏离范围", "[#201]"],
            ["outside of NBBO"],
        ),
        # 200 / 203 / 321
        ("200 No security definition has been found for the request", "contract", ["未找到匹配", "[#200]"], ["No security"]),
        ("203 The security AAPL is not available or allowed for this account", "permission", ["无该品种交易权限", "[#203]"], ["not available"]),
        ("321 Error validating request: Read-Only API is enabled", "readonly", ["只读模式", "[#321]"], ["Error validating"]),
        # 103 / 104 / 105 / 135 / 161 / 10147 / 10148
        ("103 Duplicate order id", "duplicate_id", ["单号重复", "[#103]"], ["Duplicate"]),
        ("104 Can't modify a filled order", "already_filled", ["已成交，不可修改", "[#104]"], ["filled order"]),
        ("105 Order being modified does not match original order", "amend_mismatch", ["原挂单不一致", "[#105]"], ["does not match"]),
        ("10147 OrderId 9001 that needs to be cancelled is not found", "cancel_not_found", ["未找到活动挂单", "[#10147]"], ["is not found"]),
        ("10148 OrderId 9002 that needs to be cancelled cannot be cancelled, state: Filled", "cancel_state", ["不可撤销", "[#10148]"], ["cannot be cancelled"]),
        # 警告类 404 / 2109 / 10349 / 399
        ("404 Order held while securities are located.", "short_restricted", ["后台寻券确认", "[#404]"], ["Order held"]),
        ("2109 Order Event Warning: Outside Regular Trading Hours attribute is ignored based on the order type", "warning", ["含盘外", "忽略", "[#2109]"], ["Outside Regular"]),
        ("10349 Order TIF was set to DAY based on order preset", "warning", ["调整为 DAY", "[#10349]"], ["order preset"]),
        ("399 Order message: Warning: your order will not be placed at the exchange until 2026-12-10 09:30:00 US/Eastern", "warning", ["暂存至开盘报出", "[#399]"], ["will not be placed"]),
        # 已有中文警告必须原样直通
        ("价格偏离市价，需要确认 o163", "other", ["价格偏离市价，需要确认 o163"], ["[#"]),
        ("399 Order message: 价格偏离，原文保留", "other", ["价格偏离，原文保留", "[#399]"], ["Order message"]),
        # 裸 error 201 兜底
        ("error 201", "other", ["委托被券商拒绝", "[#201]"], ["error 201"]),
    ],
)
def test_ib_error_zh_table(raw, expected_kind, must_contain, must_not_contain):
    kind, zh = translate_ibkr_error(raw)
    assert kind == expected_kind, (raw, kind, zh)
    for token in must_contain:
        assert token in zh, (raw, token, zh)
    for token in must_not_contain:
        assert token not in zh, (raw, token, zh)


def test_ib_error_zh_bare_and_warning_modes_no_double_shell():
    # bare=True 用于已有 "IBKR 拒单：" 前缀的调用方，不套 "委托被券商拒绝" 外壳
    bare_unknown = format_ibkr_error_zh("201 Order rejected - reason:Custom exchange rule X", bare=True)
    assert bare_unknown == "Custom exchange rule X [#201]"
    assert "委托被券商拒绝" not in bare_unknown

    # is_warning=True 未知警告使用 "券商提示" 而非拒单文案
    warn_unknown = format_ibkr_error_zh("399 Order message: Custom advisory note", is_warning=True)
    assert warn_unknown.startswith("券商提示：") and "[#399]" in warn_unknown
    assert "拒绝" not in warn_unknown

    # format_ibkr_warnings_zh 去重保序
    ws = format_ibkr_warnings_zh(["2109 Outside Regular Trading Hours attribute is ignored", "2109 Outside Regular Trading Hours attribute is ignored", "价格偏离市价，需要确认 o163"])
    assert len(ws) == 2
    assert "含盘外" in ws[0]
    assert ws[1] == "价格偏离市价，需要确认 o163"


def test_ibapi_whatif_contracts_accepts_10147_and_10148_cancel_failures():
    """验证 10147/10148 撤单失败码不再被 >=2000 过滤掉。"""
    b = IbapiWhatIfContractsMixin()
    b._lock = threading.RLock()
    b._order_ack_waiters = {}
    for code in (161, 10147, 10148):
        b.expect_order_ack(code, "cancel")
        handled = b._note_order_ack_error(code, code, f"OrderId {code} cannot be cancelled")
        assert handled is True, f"code={code} should not be dropped"
        ack = b.wait_order_ack(code, timeout=0.2)
        assert ack is not None
        assert str(code) in ack["ack_cancel_fail"]


def test_order_ack_translates_user_message_but_keeps_raw_audit(store, clock):
    """验证 order_ack 面向用户返回精炼中文且无双重前缀，底层 audit 与 reject_reason 保留原始英文。"""
    from ibkr_engine.constants import DraftState
    from test_confirmed_submit import _intent

    draft, _ = store.create_draft(_intent(clock, symbol="SNDK", idempotency_key="ack-zh-test-1"))
    store.transition(draft.id, DraftState.PENDING_CONFIRM, "p")
    store.transition(draft.id, DraftState.SUBMITTED, "s", ib_order_id=7001)

    raw_201 = (
        "201 Order rejected - reason:YOUR ORDER IS NOT ACCEPTED. IN ORDER TO OBTAIN THE DESIRED POSITION "
        "YOUR EQUITY WITH LOAN VALUE [73114.99 USD] MUST EXCEED THE INITIAL MARGIN [74674.14 USD]"
    )

    class _FakeAckBroker:
        def __init__(self, ack_obj):
            self._ack = ack_obj

        def wait_order_ack(self, order_id, timeout=3.0):
            return dict(self._ack)

    # 1) place reject
    res_place = finalize_place_ack(
        _FakeAckBroker({"accepted": False, "hard_reject": raw_201, "warnings": ["2109 Outside Regular Trading Hours attribute is ignored"]}),
        store,
        draft_id=draft.id,
        order_id=7001,
        actor="panel",
        channel="panel",
        outcome_dict={"ok": True, "status": "submitted"},
    )
    assert res_place["ok"] is False
    assert "IBKR 拒单：保证金不足" in res_place["message"]
    assert "$73,114.99" in res_place["message"] and "差 $1,559.15" in res_place["message"]
    assert "委托被券商拒绝" not in res_place["message"]
    assert "含盘外" in res_place["warnings"][0]
    # 底层 reject_reason 保留英文原文
    assert res_place["reject_reason"] == raw_201
    assert store.get_draft(draft.id).extra["reject_reason"] == raw_201

    # 2) cancel fail 10147
    res_cancel = finalize_cancel_ack(
        _FakeAckBroker({"ack_cancel_ok": False, "ack_cancel_fail": "10147 OrderId 7001 that needs to be cancelled is not found", "warnings": []}),
        store,
        draft_id=draft.id,
        order_id=7001,
        actor="panel",
        channel="panel",
        outcome_dict={"ok": True, "status": "cancelled"},
    )
    assert res_cancel["ok"] is False
    assert "撤单被 IBKR 拒绝：未找到活动挂单" in res_cancel["message"]
    assert "[#10147]" in res_cancel["message"]

    # 3) amend reject 104
    res_amend = finalize_amend_ack(
        _FakeAckBroker({"accepted": False, "hard_reject": "104 Can't modify a filled order", "errors": [], "warnings": []}),
        store,
        draft_id=draft.id,
        order_id=7001,
        actor="panel",
        outcome_dict={"ok": True, "status": "amended"},
    )
    assert res_amend["ok"] is False
    assert "改单被 IBKR 拒绝：委托已成交，不可修改" in res_amend["message"]


def test_flatten_max_chinese_messages_for_margin_and_short(engine, fake):
    """验证「最多」测算在无持仓保证金不足、有持仓平仓后新开保证金不足、卖空无券三场景的中文提示。"""
    from test_order_ticket_v7_unification import _V7MockGateway, _csrf_headers

    class _RejectMarginGateway(_V7MockGateway):
        def __init__(self, reject_text: str):
            super().__init__()
            self._reject_text = reject_text

        def _place(self, order_id, contract, order):
            self.calls.append((int(order_id), contract, order))
            if getattr(order, "whatIf", False):
                qty = float(getattr(order, "totalQuantity", 0) or 0)
                if self.pos_qty > 0 and str(getattr(order, "action", "")).upper() == "SELL" and qty <= self.pos_qty:
                    super()._place(order_id, contract, order)
                    return
                self.what_if_result = {"margin": "拿不到", "warnings": [], "reject": self._reject_text}
                self._whatif_states[int(order_id)] = {}

    raw_margin = (
        "201 Order rejected - reason:YOUR ORDER IS NOT ACCEPTED. IN ORDER TO OBTAIN THE DESIRED POSITION "
        "YOUR EQUITY WITH LOAN VALUE [73114.99 USD] MUST EXCEED THE INITIAL MARGIN [74674.14 USD]"
    )
    gw = _RejectMarginGateway(raw_margin)
    engine.order_client = gw
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    fake.set_readonly(confirmed=False)
    engine.start()
    fake.set_account_extra({"AvailableFunds": -1555.26, "BuyingPower": 0.0})
    app = create_app(engine)
    client = TestClient(app)
    hdrs = _csrf_headers(engine)

    # 1) 无持仓买入保证金不足
    r1 = client.post("/api/order-ticket/max-qty", json={"symbol": "AAPL", "sec_type": "STK", "side": "BUY", "order_type": "LMT", "limit_price": 80.0}, headers=hdrs).json()
    assert r1["ok"] is False and r1["max_qty"] == 0
    assert r1["message"].startswith("最多可开 0 股：保证金不足")
    assert "$73,114.99" in r1["message"] and "差 $1,559.15" in r1["message"]
    assert "YOUR ORDER IS NOT ACCEPTED" not in r1["message"]

    # 2) 有 200 股多头，卖出反手时因保证金不足受限（非卖空无券）
    fake.set_positions([Position("AAPL", 265598, qty=200.0, avg_cost=180.0, market_price=190.0)])
    gw.pos_qty = 200.0
    r2 = client.post("/api/order-ticket/max-qty", json={"symbol": "AAPL", "sec_type": "STK", "side": "SELL", "order_type": "LMT", "limit_price": 190.0}, headers=hdrs).json()
    assert r2["ok"] is True and r2["max_qty"] == 200 and r2["short_restricted"] is False
    assert r2["message"].startswith("最多可平 200 股（新开受限：保证金不足")

    # 3) 有 200 股多头，卖出反手时因无融券额度受限
    gw._reject_text = "201 Order rejected - reason:Shares not available for short sale"
    r3 = client.post("/api/order-ticket/max-qty", json={"symbol": "AAPL", "sec_type": "STK", "side": "SELL", "order_type": "LMT", "limit_price": 191.0}, headers=hdrs).json()
    assert r3["ok"] is True and r3["max_qty"] == 200 and r3["short_restricted"] is True
    assert "最多可卖现有 200 股" in r3["message"] and "无可用融券额度" in r3["message"]


def test_order_ticket_sheet_zero_redundancy(clock):
    """验证 order_ticket._sheet 无中英叠词、无 USD 后缀、并携带 tif_zh。"""
    market = TicketMarket(name="SANDISK CORP", con_id=12345, last=85.5, bid=85.4, ask=85.6)
    prepared, err = prepare_ticket(
        {"symbol": "SNDK", "sec_type": "STK", "side": "BUY", "qty": 100, "order_type": "LMT", "limit_price": 85.98, "tif": "DAY", "outside_rth": True},
        market,
        now=clock.now_utc(),
    )
    assert err == "" and prepared is not None
    sheet = prepared.sheet
    assert sheet["order_type_zh"] == "限价"
    assert sheet["tif_zh"] == "DAY"
    assert sheet["notional_zh"] == "$8,598.00"
    assert sheet["commission_zh"] == "$1.00"
    row_map = {k: v for k, v in sheet["rows"]}
    assert row_map["类型"] == "限价"
    assert row_map["预估金额"] == "$8,598.00"
    assert row_map["预估佣金"] == "$1.00"
    assert all("USD" not in str(v) for _, v in sheet["rows"])


def test_frontend_modal_family_zero_redundancy_and_single_error(tmp_path):
    """Node VM 验证确认弹窗去重（无重复有效期/无只读第3红框/无3遍重复报错）及全弹窗家族中文化。"""
    node = shutil.which("node")
    assert node
    from test_order_ticket_v6_redesign import _VM_DOM

    bundle = "\n".join(
        (STATIC / name).read_text(encoding="utf-8")
        for name in ("desk-core.js", "order-modal-views.js", "order-ticket-v7.js", "order-modal.js")
    )
    js = _VM_DOM + r"""
let whatifCalls = 0;
let whatifResp = { ok: false, message: "可用保证金不足（含贷权益 $73,114.99 低于所需初始保证金 $74,674.14，差额 $1,559.15）[#201]", warnings: [] };
global.fetch = (url) => {
  if (String(url).includes("/api/order-ticket/whatif")) {
    whatifCalls += 1;
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(whatifResp) });
  }
  return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
};
""" + bundle + r"""
const tick = () => new Promise((r) => setTimeout(r, 0));
(async () => {
  const mask = () => document.getElementById("otMask");

  // 1) 只读预览弹窗：无 LMT 叠词、无 USD、无重复有效期行、无第3重红框、不发 whatif
  window.OrderModal.openPreview({
    readonly: true,
    accountMode: "live",
    sheet: {
      symbol: "SNDK", name: "SANDISK CORP", side: "BUY", intent: "open", direction_zh: "买入",
      qty: 100, order_type: "LMT", order_type_zh: "限价", price_zh: "85.98",
      tif: "DAY", tif_zh: "DAY", outside_rth: true, notional: 8598, notional_zh: "$8,598.00",
      rows: [["标的", "SANDISK CORP SNDK"], ["有效期", "DAY · 含盘外"], ["预估佣金", "$1.00"]],
    },
    payload: { symbol: "SNDK", side: "BUY", qty: 100, order_type: "LMT", limit_price: 85.98 },
  });
  await tick();
  const roHtml = mask().innerHTML;
  const roShort = document.getElementById("otWhatIfShort").textContent;
  const roVal = document.getElementById("otWhatIfVal").textContent;
  const roWhatifCount = whatifCalls;

  // 2) 开启交易但 What-If 失败：报错文本在整个弹窗中只出现 1 次，标题右侧为 "试算未通过"
  window.OrderModal.openPreview({
    readonly: false,
    accountMode: "live",
    sheet: {
      symbol: "SNDK", name: "SANDISK CORP", side: "BUY", intent: "open", direction_zh: "买入",
      qty: 1, order_type: "LMT", order_type_zh: "限价", price_zh: "80.00",
      tif: "GTD", tif_zh: "GTD（2026-12-10 16:00 ET）", outside_rth: true, notional: 80, notional_zh: "$80.00",
      rows: [["标的", "SANDISK CORP SNDK"], ["有效期", "GTD（2026-12-10 16:00 ET） · 含盘外"], ["预估佣金", "$1.00"]],
    },
    payload: { symbol: "SNDK", side: "BUY", qty: 1, order_type: "LMT", limit_price: 80.0 },
  });
  await tick(); await tick();
  const failHtml = mask().innerHTML;
  const failShort = document.getElementById("otWhatIfShort").textContent;
  const failValHtml = document.getElementById("otWhatIfVal").innerHTML;
  const failAckHtml = document.getElementById("otAckWarn").innerHTML;
  const errNeedle = "差额 $1,559.15";
  const failErrCount = (failShort + "\n" + failValHtml + "\n" + failAckHtml).split(errNeedle).length - 1;

  // 3) What-If 成功带警告与佣金：警告只出现 1 次，佣金带 $ 前缀
  whatifResp = {
    ok: true,
    margin_states: {
      init_margin: { before: "20000.00", change: "2000.00", after: "22000.00" },
      commission: "1.00",
    },
    warnings: ["当前单型不支持盘外成交，「含盘外」属性已被网关忽略 [#2109]"],
  };
  window.OrderModal.openPreview({
    readonly: false,
    accountMode: "paper",
    sheet: {
      symbol: "AAPL", name: "Apple", side: "BUY", intent: "open", direction_zh: "买入",
      qty: 100, order_type: "LMT", order_type_zh: "限价", price_zh: "190.00",
      tif: "DAY", tif_zh: "DAY", outside_rth: false, notional: 19000, notional_zh: "$19,000.00",
      rows: [["有效期", "DAY"], ["预估佣金", "$1.00"]],
    },
    payload: { symbol: "AAPL", side: "BUY", qty: 100, order_type: "LMT", limit_price: 190.0 },
  });
  await tick(); await tick();
  const okShort = document.getElementById("otWhatIfShort").textContent;
  const okValHtml = document.getElementById("otWhatIfVal").innerHTML;
  const okWarnCount = (okShort + "\n" + okValHtml).split("[#2109]").length - 1;
  const okCommHasDollar = okValHtml.includes("$1.00");

  // 4) 撤单 / 改价 / 策略待办 / AI 改撤弹窗均无裸 BUY/SELL/LMT 与 Cancel/Replace 教学小字
  window.OrderModal.openCancel({ draftId: "d1", symbol: "SNDK", side: "SELL", qty: 600, orderType: "LMT", limitPrice: 98.9, orderId: 9001 });
  const cancelHtml = mask().innerHTML;
  window.OrderModal.openAmend({ draftId: "d1", symbol: "SNDK", side: "BUY", qty: 100, orderType: "STP LMT", limitPrice: 85.0, stopPrice: 84.0 });
  const amendHtml = mask().innerHTML;
  window.OrderModal.openRuleDraftConfirm({ draftId: "d2", symbol: "NVDA", side: "BUY", qty: 10, orderType: "LMT", limitPrice: 135, tif: "DAY" });
  const ruleHtml = mask().innerHTML;
  window.OrderModal.openActionPreview({
    previewId: "ap1",
    sheet: { op: "cancel", target_order_id: 9001, symbol: "SNDK", side: "SELL", qty: 600, order_type: "LMT", tif: "GTC", legs: [{ ib_order_id: 9001, leg_role_zh: "主单", order_type: "LMT", limit_price: 98.9, status: "Submitted" }] },
  });
  const actHtml = mask().innerHTML;

  process.stdout.write(JSON.stringify({
    roNoLmtDup: !roHtml.includes("限价 LMT"),
    roNoUsd: !roHtml.includes("USD"),
    roNoTifRow: !roHtml.includes("<span>有效期</span>"),
    roNoThirdRedBox: !roHtml.includes("交易开关未开启"),
    roShort,
    roValCompactSkip: roVal.trim() === "只读跳过" && !roHtml.includes("otack-err"),
    roWhatifCount,
    failShort,
    failErrCount,
    gtdInHero: failHtml.includes("GTD（2026-12-10 16:00 ET）"),
    okWarnCount,
    okCommHasDollar,
    cancelZh: cancelHtml.includes("卖出 600") && cancelHtml.includes("限价") && !cancelHtml.includes("SELL 600"),
    amendZhAndNoNote: amendHtml.includes("修改委托") && amendHtml.includes("委托数量") && !amendHtml.includes("Cancel/Replace"),
    ruleZh: ruleHtml.includes("买入 10") && ruleHtml.includes("限价 135") && !ruleHtml.includes("BUY 10"),
    actZh: actHtml.includes("卖出 600") && actHtml.includes("限价 · GTC") && !actHtml.includes("SELL 600"),
  }));
})().catch((e) => { console.error(e); process.exit(1); });
"""
    script = tmp_path / "modal_clean_test.js"
    script.write_text(js, encoding="utf-8")
    proc = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=20, check=False)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    out = json.loads(proc.stdout)
    assert out == {
        "roNoLmtDup": True,
        "roNoUsd": True,
        "roNoTifRow": True,
        "roNoThirdRedBox": True,
        "roShort": "只读跳过",
        "roValCompactSkip": True,
        "roWhatifCount": 0,
        "failShort": "试算未通过",
        "failErrCount": 1,
        "gtdInHero": True,
        "okWarnCount": 1,
        "okCommHasDollar": True,
        "cancelZh": True,
        "amendZhAndNoNote": True,
        "ruleZh": True,
        "actZh": True,
    }


def test_topbar_five_session_pill_clean_buttons_and_enlarged_quote(tmp_path):
    """顶栏 5 态美股时段胶囊、停盘价格自动变灰、左栏大字号与右栏主价还原。"""
    node = shutil.which("node")
    if not node:
        pytest.skip("node not found")
    web = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"
    dash_html = (web / "templates" / "dashboard.html").read_text(encoding="utf-8")
    fill_html = (web / "templates" / "fill_notices.html").read_text(encoding="utf-8")
    desk_css = (web / "static" / "desk.css").read_text(encoding="utf-8")
    ui_css = (web / "static" / "desk-ui.css").read_text(encoding="utf-8")
    picks_js = str(web / "static" / "desk-picks-data.js")

    assert 'id="btn-refresh"' in dash_html and 'aria-label="刷新" hidden>' in dash_html
    assert 'data-market-closed="' in dash_html
    assert 'id="logout-btn"{% if not status or status.panel_access_zh in' in fill_html
    assert "font-size: var(--fs-price);" in desk_css
    assert ".desk-app .shead .sym {\n  font-size: 24px;" in desk_css
    assert ".desk-app .shead [data-head-px] { font-size: 24px;" in desk_css
    assert ".dh-top .c { order: 1; font-size: var(--fs-lg);" in desk_css
    assert ".dh-top .n { order: 2; font-size: 18px;" in desk_css
    assert 'html[data-market-closed="1"] .desk-app .shead [data-head-px]' in ui_css
    assert 'html[data-market-closed="1"] .dh-bbo-r .ask' in ui_css
    assert 'html[data-market-closed="1"] .lb-tape-col .up' in ui_css
    assert 'html[data-market-closed="1"] .lb-tape-col .down' in ui_css
    assert 'html[data-market-closed="1"] .qt tbody td[data-k="last"]' in ui_css

    js = f"""
const fs = require("fs");
const vm = require("vm");
const docAttrs = {{}};
const RealDate = Date;
let fakeNowMs = RealDate.parse("2026-06-13T16:00:00Z");
class MockDate extends RealDate {{
  constructor(...args) {{
    if (args.length === 0) super(fakeNowMs);
    else super(...args);
  }}
  static now() {{ return fakeNowMs; }}
}}
const topEl = {{
  attrs: {{}},
  setAttribute(k, v) {{ this.attrs[k] = String(v); }},
  getAttribute(k) {{ return this.attrs[k] || ""; }},
  querySelector() {{ return {{ className: "", attrs: {{}}, setAttribute() {{}}, getAttribute() {{ return ""; }}, querySelector() {{ return {{ textContent: "" }}; }} }}; }},
}};
const ctx = {{
  window: {{}},
  document: {{
    documentElement: {{ setAttribute(k, v) {{ docAttrs[k] = String(v); }} }},
    getElementById(id) {{ return id === "top-clocks" ? topEl : null; }},
  }},
  Intl, Date: MockDate, Number, String, Array, Object, Math,
}};
ctx.window = ctx;
vm.runInNewContext(fs.readFileSync({json.dumps(picks_js)}, "utf8"), ctx);
const fn = ctx.DeskPicksData.resolveUsSession;
const mkScope = (k, l, c) => ({{ getAttribute: (a) => a === "data-sess-kind" ? k : (a === "data-sess-label" ? l : (a === "data-sess-closed" ? (c ? "1" : "0") : "")) }});
ctx.DeskPicksData.syncSessionPill({{ kind: "holiday", label: "休市·假日", closed: true }});
const closedAttr = docAttrs["data-market-closed"];
fakeNowMs = RealDate.parse("2026-06-10T14:30:00Z");
ctx.DeskPicksData.syncSessionPill({{ kind: "rth", label: "盘中", closed: false }});
const openAttr = docAttrs["data-market-closed"];
const out = {{
  rth: fn(new ctx.Date("2026-06-10T14:30:00Z"), mkScope("", "", false)).text,
  pre: fn(new ctx.Date("2026-06-10T11:15:00Z"), mkScope("", "", false)).text,
  post: fn(new ctx.Date("2026-06-10T21:30:00Z"), mkScope("", "", false)).text,
  night: fn(new ctx.Date("2026-06-11T02:30:00Z"), mkScope("", "", false)).text,
  pause: fn(new ctx.Date("2026-06-11T00:30:00Z"), mkScope("", "", false)).text,
  weekend: fn(new ctx.Date("2026-06-13T16:00:00Z"), mkScope("", "", false)).text,
  holiday: fn(new ctx.Date("2026-06-10T14:30:00Z"), mkScope("holiday", "休市·假日", true)).text,
  earlyRth: fn(new ctx.Date("2026-06-10T16:59:00Z"), mkScope("rth", "盘中", false)).text,
  earlyClosed: fn(new ctx.Date("2026-06-10T17:00:00Z"), mkScope("early_close", "早收盘", true)).text,
  closedAttr,
  openAttr,
}};
process.stdout.write(JSON.stringify(out));
"""
    script = tmp_path / "session_pill_test.js"
    script.write_text(js, encoding="utf-8")
    proc = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=15, check=False)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    got = json.loads(proc.stdout)
    assert got["closedAttr"] == "1"
    assert got["openAttr"] == "0"
    assert {k: v for k, v in got.items() if k not in {"closedAttr", "openAttr"}} == {
        "rth": "盘中",
        "pre": "盘前",
        "post": "盘后",
        "night": "夜盘",
        "pause": "24/7·夜盘",
        "weekend": "24/7·周末",
        "holiday": "停盘",
        "earlyRth": "盘中",
        "earlyClosed": "停盘",
    }


def test_closed_ui_copy_graying_and_picks_switch_no_false_flash(tmp_path):
    """验证停盘右栏文案/灰显规则、跨页热缓存保留与数据源切换/停盘不触发假闪烁。"""
    node = shutil.which("node")
    if not node:
        pytest.skip("没有 node")
    desk_table_js = (STATIC / "desk-table.js").read_text(encoding="utf-8")
    desk_lb_js = (STATIC / "desk-longbridge.js").read_text(encoding="utf-8")
    desk_nav_js = (STATIC / "desk-nav.js").read_text(encoding="utf-8")
    desk_js = (STATIC / "desk.js").read_text(encoding="utf-8") + "\n" + (STATIC / "desk-screener-data.js").read_text(encoding="utf-8")
    desk_ui_css = (STATIC / "desk-ui.css").read_text(encoding="utf-8")

    # 1) 静态源码守卫：跨页切换保留热缓存；metrics 空响应去重以 null 区分首次加载；停盘灰显覆盖买卖比条与持仓当日盈亏
    assert 'ctx.clearDeskCaches(sym, "nav")' in desk_nav_js
    assert "var metricsSig = null;" in desk_js
    assert "metricsSig !== null && sig === metricsSig" in desk_js
    assert 'html[data-market-closed="1"] .desk-app .bs .b' in desk_ui_css
    assert 'html[data-market-closed="1"] .desk-app .bs::after' in desk_ui_css
    assert 'html[data-market-closed="1"] #books-tbl tbody td[data-k="day"]' in desk_ui_css

    # 2) Node VM 行为验证
    js = f"""
const vm = require("vm");
const ctx = {{
  window: {{}},
  document: {{
    documentElement: {{ getAttribute: (k) => k === "data-market-closed" ? "1" : "" }},
    addEventListener: () => {{}},
  }},
  Date, Math, Number, String, Object, Array, JSON, isNaN, isFinite,
}};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext({json.dumps(desk_table_js)}, ctx);
vm.runInContext({json.dumps(desk_lb_js)}, ctx);

const mirror = {{}};
// 首包 bar_close 收盘占位
const r1 = ctx.DeskTable.ingestQuotes({{
  quote_ts: 1000,
  session: {{ closed: false, trade_date: "2026-12-14" }},
  rows: [{{ symbol: "NVDA", last: 127.53, pct: 1.56, price_source: "bar_close", label: "收盘" }}],
}}, mirror);
// 二包切换到夜盘/实盘 session 快照 -> 数据源升级不触发假闪烁
const r2 = ctx.DeskTable.ingestQuotes({{
  quote_ts: 2000,
  session: {{ closed: false, trade_date: "2026-12-14" }},
  rows: [{{ symbol: "NVDA", last: 128.29, pct: 0.60, price_source: "session", label: "夜盘" }}],
}}, mirror);
// 三包同源实盘真实跳价 -> 正常触发闪烁
const r3 = ctx.DeskTable.ingestQuotes({{
  quote_ts: 3000,
  session: {{ closed: false, trade_date: "2026-12-14" }},
  rows: [{{ symbol: "NVDA", last: 128.50, pct: 0.76, price_source: "session", label: "夜盘" }}],
}}, mirror);
// 四包停盘态价格变化 -> 停盘不触发闪烁
const r4 = ctx.DeskTable.ingestQuotes({{
  quote_ts: 4000,
  session: {{ closed: true, trade_date: "2026-12-14" }},
  rows: [{{ symbol: "NVDA", last: 127.53, pct: 1.56, price_source: "session", label: "收盘" }}],
}}, mirror);

const sessHtml = ctx.DeskLongbridge.sessionHtml(
  {{ label: "盘后", stale: false }},
  {{ closed: true, label: "休市·周末", et: "04:36" }}
);
const tapeHtml = ctx.DeskLongbridge.marketHtml({{
  symbol: "NVDA",
  quote: {{ last: 127.53, bid: 127.52, ask: 127.54 }},
  session: {{ closed: true, label: "休市·周末" }},
  book: {{ symbol: "NVDA", available: false, pending: true, reason: "", ticks: [] }},
}});

process.stdout.write(JSON.stringify({{
  f1: r1.flashes.length,
  f2: r2.flashes.length,
  f3: r3.flashes.length,
  f4: r4.flashes.length,
  sessHtml,
  tapeHtml,
}}));
"""
    script = tmp_path / "closed_ui_flash_test.js"
    script.write_text(js, encoding="utf-8")
    proc = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=15, check=False)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    got = json.loads(proc.stdout)
    assert got["f1"] == 0 and got["f2"] == 0 and got["f3"] == 1 and got["f4"] == 0
    assert "休市·周末" in got["sessHtml"] and "盘后" not in got["sessHtml"]
    assert "已休市，暂无实时逐笔" in got["tapeHtml"] and "等待新成交" not in got["tapeHtml"]


def test_pr4b_modal_views_missing_fallback_and_trail_mapping(tmp_path):
    """PR-4b 评审回归：OrderModalViews 缺失时预览安全回退完整表格、四类操作不静默丢弃、TRAIL 映射保持追踪止损。"""
    node = shutil.which("node")
    assert node
    from test_order_ticket_v6_redesign import _VM_DOM

    # 1) 场景 A：仅加载 desk-core.js + order-ticket-v7.js + order-modal.js（故意缺失 order-modal-views.js）
    bundle_missing = "\n".join(
        (STATIC / name).read_text(encoding="utf-8")
        for name in ("desk-core.js", "order-ticket-v7.js", "order-modal.js")
    )
    js_a = _VM_DOM + r"""
global.fetch = (url) => {
  if (String(url).includes("/api/order-ticket/whatif")) {
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, margin: "$1,234", margin_states: { init_margin: { before: "100", change: "+20", after: "120" } }, warnings: [] }) });
  }
  return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
};
""" + bundle_missing + r"""
(async () => {
  const toasts = [];
  if (window.DeskCore) {
    window.DeskCore.toast = (msg, kind) => toasts.push({ msg: String(msg || ""), kind: String(kind || "") });
  }
  window.OrderModal.openPreview({
    sheet: {
      symbol: "AAPL",
      side: "BUY",
      qty: 10,
      order_type: "LMT",
      rows: [["标的", "AAPL"], ["数量", "10 股"], ["价格", "$220.50"]],
    },
    payload: { symbol: "AAPL" },
  });
  await new Promise((r) => setTimeout(r, 20));
  const mask = document.getElementById("otMask");
  const html = mask ? (mask.textContent || mask.innerHTML || "") : "";
  if (!html.includes("AAPL") || !html.includes("10 股") || !html.includes("$220.50")) {
    throw new Error("missing fallback key rows when OrderModalViews absent: " + html);
  }
  const wi = document.getElementById("otWhatIfVal");
  const wiTxt = wi ? (wi.textContent || wi.innerHTML || "") : "";
  if (!wi || wiTxt === "null" || !wiTxt.includes("初始保证金")) {
    throw new Error("whatif did not fall back to marginStatesHtml: " + wiTxt);
  }
  const r1 = window.OrderModal.openCancel({ draftId: "d1" });
  const r2 = window.OrderModal.openAmend({ draftId: "d1" });
  const r3 = window.OrderModal.openGlobalCancel({});
  const r4 = window.OrderModal.openRuleDraftConfirm({ draftId: "d1" });
  if (r1 !== false || r2 !== false || r3 !== false || r4 !== false) {
    throw new Error("expected false when OrderModalViews absent: " + [r1, r2, r3, r4].join(","));
  }
  if (toasts.length !== 4 || !toasts.every((t) => t.msg.includes("未加载") && t.kind === "error")) {
    throw new Error("expected 4 explicit error toasts when OrderModalViews absent, got: " + JSON.stringify(toasts));
  }
  console.log("FALLBACK_OK");
})();
"""
    script_a = tmp_path / "pr4b_missing_views.js"
    script_a.write_text(js_a, encoding="utf-8")
    proc_a = subprocess.run([node, str(script_a)], capture_output=True, text=True, timeout=15, check=False)
    assert proc_a.returncode == 0, proc_a.stderr or proc_a.stdout
    assert "FALLBACK_OK" in proc_a.stdout

    # 2) 场景 B：加载 order-modal-views.js 后，TRAIL 无 order_type_zh 保持原始映射「追踪止损」
    bundle_views = "\n".join(
        (STATIC / name).read_text(encoding="utf-8")
        for name in ("desk-core.js", "order-modal-views.js", "order-ticket-v7.js")
    )
    js_b = _VM_DOM + bundle_views + r"""
const hero = window.IbkrTicketV7.buildModalHeroHtml(
  { symbol: "NVDA", side: "SELL", qty: 20, order_type: "TRAIL", tif: "DAY", price_zh: "追踪 2%" },
  false,
  false,
  ""
);
if (!hero || !hero.heroHtml || !hero.heroHtml.includes("追踪止损")) {
  throw new Error("TRAIL fallback label drifted: " + JSON.stringify(hero));
}
console.log("TRAIL_OK");
"""
    script_b = tmp_path / "pr4b_trail_mapping.js"
    script_b.write_text(js_b, encoding="utf-8")
    proc_b = subprocess.run([node, str(script_b)], capture_output=True, text=True, timeout=15, check=False)
    assert proc_b.returncode == 0, proc_b.stderr or proc_b.stdout
    assert "TRAIL_OK" in proc_b.stdout


def test_ibkr_10052_gtc_zh_and_modal_close_btn_selector():
    # 1) #10052 中文与英文原文均转译为清晰 EARLY+DAY / 23×5 指引，并遵守 bare 开关
    for raw in ("10052 无效的“有效时间”:GTC", "10052 Invalid time in force: GTC"):
        kind, full_zh = translate_ibkr_error(raw, bare=False)
        assert kind == "other"
        assert full_zh.startswith("委托被券商拒绝（")
        assert "EARLY" in full_zh and "DAY" in full_zh and "GTC" in full_zh and "23×5" in full_zh and "[#10052]" in full_zh

        _, bare_zh = translate_ibkr_error(raw, bare=True)
        assert not bare_zh.startswith("委托被券商拒绝")
        assert "EARLY" in bare_zh and "[#10052]" in bare_zh

    # 2) 高优先级自定义规则（priority=True）必须优先覆盖内置 #10052 英文与中文指引
    import ibkr_engine.trading.ib_error_zh as err_mod
    from unittest.mock import patch

    with patch.object(err_mod, "match_custom_ibkr_rule", return_value=("other", "自定义高优10052")):
        for raw in ("10052 无效的“有效时间”:GTC", "10052 Invalid time in force: GTC"):
            _, custom_zh = translate_ibkr_error(raw, bare=False)
            assert custom_zh == "自定义高优10052 [#10052]"

    # 3) order-modal.js 拒单分支只能改底部 .otcancel[data-m='no']，绝不误改右上角 .dlg-close × 按钮
    modal_js = (STATIC / "order-modal.js").read_text(encoding="utf-8")
    assert 'm.querySelector(".otcancel[data-m=\'no\']")' in modal_js
    assert 'm.querySelector("[data-m=\'no\']")' not in modal_js



