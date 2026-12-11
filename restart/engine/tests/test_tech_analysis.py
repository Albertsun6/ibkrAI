"""状态自适应技术分析与涨跌评估引擎回归测试。"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from ibkr_engine.chart_math import bollinger, rsi
from ibkr_engine.tech_analysis import (
    build_stock_technical_bundle,
    evaluate_bars_ta,
    is_clean_rth_live_quote,
    prepare_daily_bars_for_ta,
)

ET = ZoneInfo("America/New_York")


def _make_daily_bars(closes: list[float], *, start: date = date(2026, 6, 1), spread: float = 0.015) -> list[dict]:
    out = []
    cur = start
    for c in closes:
        while cur.weekday() >= 5:
            cur += timedelta(days=1)
        out.append(
            {
                "date": cur.isoformat(),
                "open": round(c * (1.0 - spread * 0.3), 4),
                "high": round(c * (1.0 + spread), 4),
                "low": round(c * (1.0 - spread), 4),
                "close": round(c, 4),
                "volume": 1_000_000,
            }
        )
        cur += timedelta(days=1)
    return out


def test_chart_math_parity_and_flat_price_edge():
    closes = [100.0 + i * 0.5 + (1.2 if i % 3 == 0 else -0.6) for i in range(80)]
    bars = _make_daily_bars(closes)
    res = evaluate_bars_ta(bars, rvol=1.1)
    mid, up, dn = bollinger(closes, 20, 2.0)
    rsi14 = rsi(closes, 14)
    assert res["ok"] is True
    assert res["boll_mid"] == pytest.approx(mid[-1], abs=1e-4)
    assert res["boll_up"] == pytest.approx(up[-1], abs=1e-4)
    assert res["boll_dn"] == pytest.approx(dn[-1], abs=1e-4)
    assert res["rsi14"] == pytest.approx(rsi14[-1], abs=1e-4)

    # 恒价边界：std==0 时 boll_pb 为 None，rsi14 为 50.0，绝不除零
    flat_bars = _make_daily_bars([50.0] * 40, spread=0.0)
    flat_res = evaluate_bars_ta(flat_bars)
    assert flat_res["ok"] is True
    assert flat_res["boll_pb"] is None
    assert flat_res["boll_bw"] == 0.0
    assert flat_res["rsi14"] == 50.0
    assert flat_res["rating_code"] == "neutral"


def test_insufficient_bars_and_short_warmup_normalization():
    short = _make_daily_bars([100.0 + i for i in range(15)])
    res_short = evaluate_bars_ta(short)
    assert res_short["ok"] is False
    assert res_short["status"] == "insufficient_bars"
    assert res_short["score"] is None
    assert res_short["rating"] is None

    # 35 根（缺 MA50 与 bw_rank）：仍可正常动态归一化评分，且不把缺失项按 0 计分
    med = _make_daily_bars([100.0 + i * 0.8 for i in range(35)])
    res_med = evaluate_bars_ta(med, rvol=None)
    assert res_med["ok"] is True
    assert res_med["boll_bw_rank"] is None
    assert res_med["score"] is not None and res_med["score"] >= 65


def test_regime_adaptive_uptrend_squeeze_and_falling_knife():
    # 1) 主升浪沿上轨爬升：RSI 处于高位(70-85)，不机械判看空
    up_closes = [100.0 * (1.006 ** i) for i in range(90)]
    up_res = evaluate_bars_ta(_make_daily_bars(up_closes), rvol=1.35)
    assert up_res["regime"] == "trend_up"
    assert up_res["rsi14"] > 70
    assert up_res["score"] >= 70
    assert up_res["rating_code"] in {"strong_bull", "bull"}

    # 2) 低波收口未突破：带宽百分位低且现价在轨内 -> squeeze，方向中性不偏置
    sq_closes = [100.0 + (6.0 if i % 2 == 0 else -6.0) for i in range(70)] + [
        100.0 + (0.2 if i % 2 == 0 else -0.2) for i in range(25)
    ]
    sq_res = evaluate_bars_ta(_make_daily_bars(sq_closes, spread=0.002), rvol=0.95)
    assert sq_res["regime"] == "squeeze"
    assert sq_res["boll_bw_rank"] is not None and sq_res["boll_bw_rank"] <= 15.0
    assert 40 <= sq_res["score"] <= 60

    # 3) 低波收口后放量上破：强看多
    brk_closes = sq_closes + [103.5]
    brk_res = evaluate_bars_ta(_make_daily_bars(brk_closes, spread=0.002), rvol=1.8)
    assert brk_res["regime"] == "squeeze_breakout_up"
    assert brk_res["score"] >= 75
    assert brk_res["rating_code"] == "strong_bull"

    # 4) 空头扩口暴跌未拐头：RSI < 28 但严禁按超卖评看涨（防接飞刀）
    dn_closes = [200.0 - i * 0.4 for i in range(60)] + [176.0 * (0.978 ** i) for i in range(25)]
    dn_res = evaluate_bars_ta(_make_daily_bars(dn_closes), rvol=1.6)
    assert dn_res["regime"] == "trend_down"
    assert dn_res["rsi14"] < 28
    assert dn_res["score"] <= 35
    assert dn_res["rating_code"] in {"strong_bear", "bear"}


def test_confirmed_divergence_ignores_live_tail_flicker():
    # 构造两个已确认局部低点：第二低点价格更低，但 RSI 更高（底背离）
    closes = [120.0] * 25
    # 第一波急跌到 96 再反弹到 106
    closes += [118, 114, 110, 105, 100, 96, 99, 103, 106, 105]
    # 第二波缓跌创新低 94（跌幅慢 -> RSI 高于前低），再确认反弹 2 根
    closes += [103, 101, 99, 97, 95, 94, 96, 98]
    bars = _make_daily_bars(closes, spread=0.005)
    res_completed = evaluate_bars_ta(bars, completed_count=len(bars))
    assert res_completed["divergence"] == "bullish"

    # 若把最后一根当作盘中合成末根（不计入 completed_count），背离判定仅看已完成部分不闪烁
    bars_with_live = bars + [
        {"date": "2026-12-11", "open": 98.0, "high": 99.0, "low": 90.0, "close": 90.5, "volume": 0}
    ]
    res_live = evaluate_bars_ta(bars_with_live, completed_count=len(bars), inputs_basis="rth_live")
    assert res_live["divergence"] == res_completed["divergence"]


def test_daily_bar_sanitization_and_rth_live_guard():
    # 周五 2026-12-11 盘中 11:00 ET
    now_rth = datetime(2026, 12, 11, 11, 0, tzinfo=ET)
    raw = _make_daily_bars([100.0 + i for i in range(25)], start=date(2026, 11, 1))
    # 故意混入当日未收盘 bar 且 bars_at=0（旧缓存）
    raw_with_today = raw + [{"date": "2026-12-11", "open": 125, "high": 127, "low": 124, "close": 126, "volume": 100}]

    # 非 RTH 新鲜价时：必须剥离当日未收盘 bar，绝不双算，basis=completed_daily
    bars_off, c_cnt, basis, _ = prepare_daily_bars_for_ta(
        raw_with_today, bars_at=0.0, now_et=now_rth, live_price=130.0, price_is_rth_live=False
    )
    assert all(b["date"] != "2026-12-11" for b in bars_off)
    assert c_cnt == len(bars_off)
    assert basis == "completed_daily"

    # RTH 新鲜实时价时：在副本上追加/替换当日 1 根，不改原列表
    snap_len = len(raw_with_today)
    bars_live, c_cnt2, basis2, _ = prepare_daily_bars_for_ta(
        raw_with_today, bars_at=0.0, now_et=now_rth, live_price=131.5, price_is_rth_live=True
    )
    assert len(raw_with_today) == snap_len
    assert basis2 == "rth_live"
    assert bars_live[-1]["date"] == "2026-12-11"
    assert bars_live[-1]["close"] == 131.5
    assert c_cnt2 == len(bars_live) - 1

    # 脏价识别：delayed / stale / position / 盘前均返回 False
    assert is_clean_rth_live_quote(
        now_et=now_rth,
        quote_block={"last": 131.5, "delayed": True, "stale": False, "price_source": "session"},
    ) is False
    assert is_clean_rth_live_quote(
        now_et=now_rth,
        quote_block={"last": 131.5, "delayed": False, "stale": False, "price_source": "position"},
    ) is False
    assert is_clean_rth_live_quote(
        now_et=datetime(2026, 12, 11, 7, 30, tzinfo=ET),
        quote_block={"last": 131.5, "delayed": False, "stale": False, "price_source": "session"},
    ) is False
    # 无 last_ts 仅带日期不能证明新鲜度 -> 必须拒绝
    assert is_clean_rth_live_quote(
        now_et=now_rth,
        quote_block={"last": 131.5, "delayed": False, "stale": False, "frozen": False, "price_source": "session", "price_date": "2026-12-11"},
    ) is False
    assert is_clean_rth_live_quote(
        now_et=now_rth,
        quote_block={
            "last": 131.5,
            "status": "live",
            "md_type": 1,
            "price_source": "session",
            "last_ts": int(now_rth.timestamp()) - 30,
        },
    ) is True
    # IB 行情类型 2(冻结)/3(延时)/4(延时冻结) 与 status="frozen"/"delayed" 均拒绝
    from ibkr_engine.models import Quote as _Quote
    for mdt in (2, 3, 4):
        assert is_clean_rth_live_quote(
            now_et=now_rth,
            quote_obj=_Quote(symbol="NVDA", con_id=1, last=131.5, market_data_type=mdt, last_ts=int(now_rth.timestamp()) - 10),
        ) is False
    for st_bad in ("frozen", "delayed"):
        assert is_clean_rth_live_quote(
            now_et=now_rth,
            quote_block={"last": 131.5, "status": st_bad, "price_source": "session", "last_ts": int(now_rth.timestamp()) - 10},
        ) is False
    # 数小时前陈旧成交与未来成交时间戳均拒绝
    assert is_clean_rth_live_quote(
        now_et=datetime(2026, 12, 11, 15, 50, tzinfo=ET),
        quote_obj=_Quote(symbol="NVDA", con_id=1, last=131.5, last_ts=int(datetime(2026, 12, 11, 10, 0, tzinfo=ET).timestamp())),
    ) is False
    assert is_clean_rth_live_quote(
        now_et=datetime(2026, 12, 11, 15, 50, tzinfo=ET),
        quote_obj=_Quote(symbol="NVDA", con_id=1, last=131.5, last_ts=int(datetime(2026, 12, 11, 15, 55, tzinfo=ET).timestamp())),
    ) is False
    # 无盘中成交时间戳(last_ts=0)的 Quote 对象在 RTH 时段不得误判为实时成交价
    assert is_clean_rth_live_quote(now_et=now_rth, quote_obj=_Quote(symbol="NVDA", con_id=1, last=131.5, last_ts=0)) is False
    assert is_clean_rth_live_quote(
        now_et=now_rth,
        quote_obj=_Quote(symbol="NVDA", con_id=1, last=131.5, last_ts=int(now_rth.timestamp()) - 15),
    ) is True


def test_multitimeframe_resonance_filters_extended_hours_noise():
    daily_bars = _make_daily_bars([100.0 * (1.006 ** i) for i in range(60)])
    # 构造 15min bar：25 根 RTH 上涨 + 15 根夜盘暴跌插针噪音
    rth_15m = [
        {"date": "2026-12-11", "time": f"{9 + (30 + i * 15) // 60:02d}:{(30 + i * 15) % 60:02d}", "session": "rth", "open": 130 + i * 0.4, "high": 130.5 + i * 0.4, "low": 129.8 + i * 0.4, "close": 130.3 + i * 0.4, "volume": 50000}
        for i in range(25)
    ]
    ext_noise = [
        {"date": "2026-12-11", "time": f"20:{i:02d}", "session": "overnight", "open": 110 - i, "high": 110 - i, "low": 100 - i, "close": 101 - i, "volume": 10}
        for i in range(15)
    ]
    bundle = build_stock_technical_bundle(
        symbol="NVDA",
        daily_bars=daily_bars,
        bars_at=0.0,
        now_et=datetime(2026, 12, 11, 16, 30, tzinfo=ET),
        live_price=None,
        price_is_rth_live=False,
        rvol=1.3,
        chart_view="15min",
        chart_bars=rth_15m + ext_noise,
    )
    assert bundle["daily"]["score"] >= 65
    assert bundle["active_timeframe"] is not None
    assert bundle["active_timeframe"]["bar_count"] == 25
    assert bundle["active_timeframe"]["score"] >= 65
    assert bundle["resonance"]["code"] == "aligned_bull"

    # 若仅有夜盘 bar（RTH < 20），则 active_timeframe 与 resonance 必须置空
    bundle_ext_only = build_stock_technical_bundle(
        symbol="NVDA",
        daily_bars=daily_bars,
        bars_at=0.0,
        now_et=datetime(2026, 12, 11, 21, 0, tzinfo=ET),
        live_price=None,
        price_is_rth_live=False,
        rvol=1.3,
        chart_view="15min",
        chart_bars=ext_noise,
    )
    assert bundle_ext_only["active_timeframe"] is None
    assert bundle_ext_only["resonance"] is None


def test_build_metrics_stock_detail_and_ai_tools_readonly_integration(engine, tmp_path):
    import json
    from ibkr_engine.ai_tools_core import exec_ai_tool
    from ibkr_engine.ib.detail_feed import cache_dir_for, market_cache_file
    from ibkr_engine.list_metrics import build_metrics, clear_metrics_mem_cache
    from ibkr_engine.models import Position
    from ibkr_engine.stock_detail import build_stock_detail

    clear_metrics_mem_cache()
    engine.start()
    cdir = cache_dir_for(engine.cfg.data_dir)
    cdir.mkdir(parents=True, exist_ok=True)
    # 写入 NVDA（主升浪）与 OUTP（池外持仓，收口突破）的日 K 缓存
    nvda_bars = _make_daily_bars([100.0 * (1.006 ** i) for i in range(90)], start=date(2026, 6, 1))
    sq = [50.0 + (4.0 if i % 2 == 0 else -4.0) for i in range(70)] + [50.0 + (0.15 if i % 2 == 0 else -0.15) for i in range(25)] + [53.0]
    outp_bars = _make_daily_bars(sq, start=date(2026, 6, 1), spread=0.002)
    for sym, bars in (("NVDA", nvda_bars), ("OUTP", outp_bars)):
        p = market_cache_file(cdir, sym)
        p.write_text(json.dumps({"symbol": sym, "bars_at": 1_800_000_000.0, "bars": bars}), encoding="utf-8")

    # 模拟持有池外标的 OUTP
    engine.broker._positions = [
        Position(con_id=99001, symbol="OUTP", qty=100, avg_cost=50.0, market_price=53.0, market_value=5300.0, unrealized_pnl=300.0)
    ]

    # 1) list_metrics.build_metrics 返回完整技术字段
    picks_doc = {"ok": True, "rows": [{"symbol": "NVDA", "name": "英伟达", "bucket": "AI"}], "watchlist": []}
    m_res = build_metrics(picks_doc, engine.cfg.data_dir, extra_symbols=["OUTP"])
    by_sym = {r["symbol"]: r for r in m_res["rows"]}
    assert by_sym["NVDA"]["tech_score"] >= 70
    assert by_sym["NVDA"]["tech_rating"] in {"强势偏多", "温和偏多"}
    assert by_sym["NVDA"]["rsi14"] is not None
    assert by_sym["NVDA"]["boll_pb"] is not None

    # 2) stock_detail.build_stock_detail 返回 analysis.technical
    detail = build_stock_detail(engine, "NVDA", chart="day")
    ta = detail["analysis"]["technical"]["daily"]
    assert ta["ok"] is True
    assert ta["score"] == by_sym["NVDA"]["tech_score"]
    assert ta["defense_level"] is not None

    # 3) AI stock_decision_board：白名单校验 + 只读缓存不切换 detail_want + 零报单
    bad = exec_ai_tool(engine, None, None, "run-1", "stock_decision_board", {"symbol": "NVDA", "chart": "99min"})
    assert bad["ok"] is False
    ok_board = exec_ai_tool(engine, None, None, "run-2", "stock_decision_board", {"symbol": "NVDA", "chart": "15min"})
    assert ok_board["analysis"]["technical"]["daily"]["ok"] is True
    assert ok_board["analysis"]["technical"]["requested_chart_cached"] is False

    # 4) AI picks_screener_rank：positions_only 覆盖池外持仓 OUTP；universe 对技术面参数 fail-closed
    uni_err = exec_ai_tool(
        engine, None, None, "run-3", "picks_screener_rank", {"scope": "universe", "sort_by": "tech_score"}
    )
    assert uni_err["ok"] is False
    pos_rank = exec_ai_tool(
        engine,
        None,
        None,
        "run-4",
        "picks_screener_rank",
        {"scope": "picks", "preset": "positions_only", "sort_by": "tech_score", "limit": 10},
    )
    assert pos_rank["ok"] is True
    assert [r["symbol"] for r in pos_rank["rows"]] == ["OUTP"]
    assert pos_rank["rows"][0]["tech_score"] >= 70
    # 确认假券商零报单/零撤单调用
    assert getattr(engine.broker, "placed_orders", []) == []


def test_frontend_desk_tech_and_today_conflict_in_node():
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    assert node
    static_dir = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static"
    script = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

const win = {
  _sTab: "今日",
  document: { getElementById() { return null; }, addEventListener() {} },
  localStorage: { getItem() { return null; }, setItem() {} }
};
win.window = win;
vm.createContext(win);
const dir = process.argv[1];
["desk-core.js", "desk-tech.js", "desk-workbench.js", "desk-picks-data.js", "desk-analysis.js"].forEach((f) => {
  vm.runInContext(fs.readFileSync(path.join(dir, f), "utf8"), win, { filename: f });
});

// 1) DeskTech 渲染技术评估卡与右侧 380px 窄检视栏条
const sampleAn = {
  technical: {
    daily: {
      ok: true, score: 78, rating: "强势偏多", rating_code: "strong_bull",
      regime: "trend_up", regime_zh: "多头趋势",
      rsi14: 72.4, rsi6: 76.0, rsi_state_zh: "多头强势区", divergence_zh: "无",
      boll_pb: 0.88, boll_bw: 13.5, boll_bw_rank: 48, boll_up: 148.9, boll_mid: 138.4, boll_dn: 127.9,
      ma_summary_zh: "MA5 > MA20 > MA50 多头排列", macd_summary_zh: "红柱放大", rvol: 1.4,
      factors: [{ k: "均线趋势(35%)", v: 28 }],
      defense_level: { label: "多头防守位", desc: "MA20 / 布林中轨", price: 138.4, dist_pct: -5.7, kind: "support" },
      upper_level: { label: "短线压制位", desc: "布林上轨", price: 148.9, dist_pct: 1.4, kind: "resistance" },
      inputs_basis: "rth_live", as_of: "2026-12-11 10:42 ET"
    },
    active_timeframe: {
      ok: true, score: 63, rating: "温和偏多", regime: "range", regime_zh: "区间震荡",
      timeframe: "5min", timeframe_zh: "5 分",
      rsi14: 55.8, rsi6: 64.2, boll_pb: 0.72, boll_bw_rank: 35,
      ma_summary_zh: "站上 MA20 中轨",
      defense_level: { price: 140.15 },
      as_of: "2026-12-11 13:25"
    },
    resonance: { code: "aligned_bull", label_zh: "共振偏多", summary_zh: "日 K 与 5 分 多头共振" }
  }
};
const cardHtml = win.DeskTech.renderTodayTechCard(sampleAn);
assert(cardHtml.includes("技术面涨跌评估") && cardHtml.includes("强势偏多") && cardHtml.includes("共振偏多") && cardHtml.includes("138.40") && cardHtml.includes("RSI6/14 64.2/55.8") && cardHtml.includes("防守 140.15"));
const inspHtml = win.DeskTech.renderInspectorTechStrip({ stockDetail: { analysis: sampleAn }, metrics: {} });
assert(inspHtml.includes("RSI(14)/6") && inspHtml.includes("72.4") && inspHtml.includes("/76.0") && inspHtml.includes("布林%B") && inspHtml.includes("138.40"), inspHtml);
const tfInspHtml = win.DeskTech.renderInspectorTechStrip({ stockDetail: { analysis: sampleAn }, metrics: {}, followActiveTf: true });
assert(tfInspHtml.includes("5 分") && tfInspHtml.includes("RSI(6)/14") && tfInspHtml.includes("64.2") && tfInspHtml.includes("/55.8") && tfInspHtml.includes("140.15") && tfInspHtml.includes("日K 78分 · 共振偏多"), tfInspHtml);
const listInspHtml = win.DeskTech.renderInspectorTechStrip({ stockDetail: { analysis: sampleAn }, metrics: {}, followActiveTf: false });
assert(listInspHtml.includes("138.40") && !listInspHtml.includes("5 分"), listInspHtml);

// 1b) 切换到尚未拉取完成的分钟周期时立即展示目标周期与加载中（绝不误回退日K），切回 day 时 0ms 切回日K
win.DeskChartConfig = { getPeriod() { return "15min"; } };
const loadingTfHtml = win.DeskTech.renderInspectorTechStrip({ stockDetail: { analysis: sampleAn }, metrics: {}, followActiveTf: true });
assert(loadingTfHtml.includes("15 分") && loadingTfHtml.includes("加载中") && loadingTfHtml.includes("日K 78分") && !loadingTfHtml.includes("140.15"), loadingTfHtml);
win.DeskChartConfig = { getPeriod() { return "day"; } };
const backDayHtml = win.DeskTech.renderInspectorTechStrip({ stockDetail: { analysis: sampleAn }, metrics: {}, followActiveTf: true });
assert(backDayHtml.includes("日K") && backDayHtml.includes("138.40") && !backDayHtml.includes("140.15"), backDayHtml);
delete win.DeskChartConfig;

// 2) DeskLongbridge 按容器及多图宫格态区分检视栏周期绑定，DeskDetail 防过期 day 覆盖当前分钟周期
["desk-longbridge.js", "desk-detail.js"].forEach((f) => {
  vm.runInContext(fs.readFileSync(path.join(dir, f), "utf8"), win, { filename: f });
});
function makeHost(id) {
  const slots = { tech: { innerHTML: "" }, flow: { innerHTML: "" } };
  return {
    id,
    _attrs: {},
    setAttribute(k, v) { this._attrs[k] = v; },
    getAttribute(k) { return this._attrs[k] || null; },
    querySelector(sel) {
      const m = sel.match(/\[data-lb-slot="(\w+)"\]/);
      return m ? slots[m[1]] || null : null;
    },
    set innerHTML(v) { this._raw = v; },
    get innerHTML() { return this._raw || ""; },
    _slots: slots
  };
}
const sBody = makeHost("s-detail-body");
win.DeskLongbridge.patchQuoteStream(sBody, { symbol: "SPCX", stockDetail: { analysis: sampleAn }, metrics: {}, quote: {} });
assert(sBody.innerHTML.includes("5 分") && sBody.innerHTML.includes("140.15"));
const dBody = makeHost("desk-detail-body");
win.DeskLongbridge.patchQuoteStream(dBody, { symbol: "SPCX", stockDetail: { analysis: sampleAn }, metrics: {}, quote: {} });
assert(dBody.innerHTML.includes("138.40") && !dBody.innerHTML.includes("5 分"));

// 2b) 选股多图 (#gridview.on) 与持仓多图 (#books-gridview.on) 下 #desk-detail-body 自动跟随分钟周期
const mockGridOn = { classList: { contains(c) { return c === "on"; } } };
const mockBooksSlot = { contains(el) { return el === dBodyBooks; } };
const dBodyPicks = makeHost("desk-detail-body");
const dBodyBooks = makeHost("desk-detail-body");
const origGetEl = win.document.getElementById;
win.document.getElementById = function (id) {
  if (id === "gridview") return mockGridOn;
  if (id === "books-gridview") return mockGridOn;
  if (id === "books-detail-slot") return mockBooksSlot;
  return null;
};
win.DeskLongbridge.patchQuoteStream(dBodyPicks, { symbol: "SPCX", stockDetail: { analysis: sampleAn }, metrics: {}, quote: {} });
assert(dBodyPicks.innerHTML.includes("5 分") && dBodyPicks.innerHTML.includes("140.15"), dBodyPicks.innerHTML);
win.DeskLongbridge.patchQuoteStream(dBodyBooks, { symbol: "SPCX", stockDetail: { analysis: sampleAn }, metrics: {}, quote: {} });
assert(dBodyBooks.innerHTML.includes("5 分") && dBodyBooks.innerHTML.includes("140.15"), dBodyBooks.innerHTML);
win.document.getElementById = origGetEl;

win.DeskChartConfig = { getPeriod() { return "5min"; } };
const store = {
  SPCX: { analysis: JSON.parse(JSON.stringify(sampleAn)) }
};
const mCtx = {
  getStockDetails() { return store; },
  getQuotes() { return {}; },
  getMetrics() { return {}; },
  onStockMerged() {}
};
win.DeskDetail.mergeStockDetailPayload("SPCX", {
  chart: { view: "day" },
  analysis: { technical: { daily: Object.assign({}, sampleAn.technical.daily, { score: 80 }), active_timeframe: null, resonance: null } }
}, mCtx);
assert.strictEqual(store.SPCX.analysis.technical.daily.score, 80);
assert.strictEqual(store.SPCX.analysis.technical.active_timeframe.timeframe, "5min");
win.DeskChartConfig = { getPeriod() { return "day"; } };
win.DeskDetail.mergeStockDetailPayload("SPCX", {
  chart: { view: "day" },
  analysis: { technical: { daily: Object.assign({}, sampleAn.technical.daily, { score: 81 }), active_timeframe: null, resonance: null } }
}, mCtx);
assert.strictEqual(store.SPCX.analysis.technical.active_timeframe, null);

// 2c) DeskDetail.syncInspectorWsDetail 为持仓/选股右栏绑定 WS detail 订阅并去重，关闭时释放
const syncCalls = [];
win.__PANEL_LIVE = { syncView(patch) { syncCalls.push(patch); return true; } };
win.DeskChartConfig = { getPeriod() { return "1min"; } };
win.location = { hash: "#books" };
const inspBody = makeHost("desk-detail-body");
inspBody.isConnected = true;
win.document.getElementById = function (id) {
  if (id === "books-gridview") return mockGridOn;
  if (id === "books-detail-slot") return { contains(el) { return el === inspBody; } };
  return null;
};
win.DeskDetail.syncInspectorWsDetail("SNDK", inspBody);
win.DeskDetail.syncInspectorWsDetail("SNDK", inspBody); // 同参去重不重复发
assert.strictEqual(syncCalls.length, 1);
assert.strictEqual(JSON.stringify(syncCalls[0]), JSON.stringify({ detail: { symbol: "SNDK", chart: "1min", use_rth: 0, full: false } }));
// 切到 #stock/ANT 后触发右栏清理（不发 detail:null 清主图），但本地去重键必须清空，回到 #books 时能重新订阅 SNDK
win.location = { hash: "#stock/ANT" };
win.DeskDetail.syncInspectorWsDetail("", null);
assert.strictEqual(syncCalls.length, 1);
win.location = { hash: "#books" };
win.DeskDetail.syncInspectorWsDetail("SNDK", inspBody);
assert.strictEqual(syncCalls.length, 2);
win.DeskDetail.syncInspectorWsDetail("", null);
assert.strictEqual(syncCalls.length, 3);
assert.strictEqual(JSON.stringify(syncCalls[2]), JSON.stringify({ detail: null }));
delete win.__PANEL_LIVE;
win.document.getElementById = origGetEl;

// 2) DeskWorkbench 与 DeskPicksData 共享 5 个技术列
const wbCell = win.DeskWorkbench.evalSharedMarketField("NVDA", "tech_rating", { tech_score: 78, tech_rating: "强势偏多" }, {});
assert.strictEqual(wbCell.text, "强势偏多 78");
assert.strictEqual(wbCell.cls, "up");
assert.strictEqual(win.DeskPicksData.cellText({ symbol: "NVDA" }, { k: "boll_pb" }, { NVDA: { boll_pb: 1.05 } }, {}), "1.05");
assert(win.DeskPicksData.PICKS_SCHEMA.presets.some((p) => p.id === "technical"));
"""
    proc = subprocess.run([node, "-e", script, str(static_dir)], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr or proc.stdout


def test_inspector_quote_order_css_places_tech_and_sr_before_core_facts():
    import re
    from dataclasses import dataclass, field

    static_dir = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static"
    combined_css = (
        (static_dir / "desk.css").read_text(encoding="utf-8")
        + "\n"
        + (static_dir / "desk-ui.css").read_text(encoding="utf-8")
    )

    @dataclass
    class _Node:
        tag: str
        el_id: str = ""
        classes: tuple[str, ...] = ()
        attrs: dict[str, str] = field(default_factory=dict)
        empty: bool = False
        parent: "_Node | None" = None

    def _split_top(raw: str, seps: str = ",") -> list[str]:
        out, cur, depth, quote = [], [], 0, ""
        for ch in raw:
            if quote:
                cur.append(ch)
                if ch == quote:
                    quote = ""
                continue
            if ch in ("'", '"'):
                quote = ch
                cur.append(ch)
            elif ch in "([":
                depth += 1
                cur.append(ch)
            elif ch in ")]":
                depth = max(0, depth - 1)
                cur.append(ch)
            elif depth == 0 and ch in seps:
                if item := "".join(cur).strip():
                    out.append(item)
                cur = []
            else:
                cur.append(ch)
        if tail := "".join(cur).strip():
            out.append(tail)
        return out

    def _iter_rules(css_text: str):
        cleaned = re.sub(r"/\*.*?\*/", "", css_text, flags=re.S)
        i, n = 0, len(cleaned)
        while i < n:
            while i < n and cleaned[i].isspace():
                i += 1
            if i >= n:
                break
            start = i
            quote = ""
            while i < n:
                ch = cleaned[i]
                if quote:
                    if ch == quote:
                        quote = ""
                    i += 1
                    continue
                if ch in ("'", '"'):
                    quote = ch
                elif ch in "{;":
                    break
                i += 1
            if i >= n or cleaned[i] == ";":
                i += 1
                continue
            header = cleaned[start:i].strip()
            i += 1  # skip '{'
            depth, bstart, quote = 1, i, ""
            while i < n and depth > 0:
                ch = cleaned[i]
                if quote:
                    if ch == quote:
                        quote = ""
                elif ch in ("'", '"'):
                    quote = ch
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                i += 1
            body = cleaned[bstart : i - 1].strip()
            if header.startswith("@"):
                if not header.lower().startswith(("@keyframes", "@-webkit-keyframes")):
                    yield from _iter_rules(body)
            else:
                yield header, body

    def _tokenize_complex(sel: str) -> list[tuple[str | None, str]] | None:
        tokens: list[tuple[str | None, str]] = []
        cur, depth, quote = [], 0, ""
        pending_comb: str | None = None
        i, n = 0, len(sel)
        while i < n:
            ch = sel[i]
            if quote:
                cur.append(ch)
                if ch == quote:
                    quote = ""
                i += 1
                continue
            if ch in ("'", '"'):
                quote = ch
                cur.append(ch)
                i += 1
            elif ch in "([":
                depth += 1
                cur.append(ch)
                i += 1
            elif ch in ")]":
                depth = max(0, depth - 1)
                cur.append(ch)
                i += 1
            elif depth == 0 and ch in ">+~":
                if cur:
                    tokens.append((pending_comb, "".join(cur)))
                    cur = []
                elif pending_comb in (">", "+", "~"):
                    return None
                pending_comb = ch
                i += 1
            elif depth == 0 and ch.isspace():
                if cur:
                    tokens.append((pending_comb, "".join(cur)))
                    cur = []
                    pending_comb = " "
                i += 1
            else:
                cur.append(ch)
                i += 1
        if cur:
            tokens.append((pending_comb, "".join(cur)))
        return tokens if tokens and tokens[0][0] is None else None

    def _spec_add(a: tuple[int, int, int], b: tuple[int, int, int]) -> tuple[int, int, int]:
        return (a[0] + b[0], a[1] + b[1], a[2] + b[2])

    def _match_compound(comp: str, node: _Node | None) -> tuple[bool, tuple[int, int, int]]:
        spec = (0, 0, 0)
        matched = node is not None
        i, n = 0, len(comp)
        if i < n and (comp[i] == "*" or comp[i].isalpha()):
            if comp[i] == "*":
                i += 1
            else:
                j = i
                while j < n and (comp[j].isalnum() or comp[j] in "-_"):
                    j += 1
                tag = comp[i:j].lower()
                if not node or node.tag != tag:
                    matched = False
                spec = _spec_add(spec, (0, 0, 1))
                i = j
        while i < n:
            ch = comp[i]
            if ch == "#":
                j = i + 1
                while j < n and (comp[j].isalnum() or comp[j] in "-_"):
                    j += 1
                el_id = comp[i + 1 : j]
                if not node or node.el_id != el_id:
                    matched = False
                spec = _spec_add(spec, (1, 0, 0))
                i = j
            elif ch == ".":
                j = i + 1
                while j < n and (comp[j].isalnum() or comp[j] in "-_"):
                    j += 1
                cls = comp[i + 1 : j]
                if not node or cls not in node.classes:
                    matched = False
                spec = _spec_add(spec, (0, 1, 0))
                i = j
            elif ch == "[":
                end = comp.find("]", i + 1)
                if end < 0:
                    return False, spec
                inner = comp[i + 1 : end].strip()
                m = re.match(r'^([A-Za-z0-9_-]+)(?:\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s]+)))?$', inner)
                if not m:
                    matched = False
                elif node:
                    val = m.group(2) if m.group(2) is not None else (m.group(3) if m.group(3) is not None else m.group(4))
                    attr = m.group(1)
                    if attr not in node.attrs or (val is not None and node.attrs[attr] != val):
                        matched = False
                spec = _spec_add(spec, (0, 1, 0))
                i = end + 1
            elif ch == ":":
                if comp[i : i + 2] == "::":
                    return False, spec
                j = i + 1
                while j < n and (comp[j].isalnum() or comp[j] in "-_"):
                    j += 1
                pseudo = comp[i + 1 : j].lower()
                if j < n and comp[j] == "(":
                    depth, k, quote = 1, j + 1, ""
                    while k < n and depth > 0:
                        if quote:
                            if comp[k] == quote:
                                quote = ""
                        elif comp[k] in ("'", '"'):
                            quote = comp[k]
                        elif comp[k] == "(":
                            depth += 1
                        elif comp[k] == ")":
                            depth -= 1
                        k += 1
                    arg_raw = comp[j + 1 : k - 1]
                    args = _split_top(arg_raw)
                    sub_specs = [(0, 0, 0)]
                    any_hit = False
                    for arg in args:
                        hit, sub_spec = _match_complex(arg, node)
                        sub_specs.append(sub_spec)
                        if hit:
                            any_hit = True
                    if pseudo == "where":
                        if not any_hit:
                            matched = False
                    elif pseudo == "is":
                        if not any_hit:
                            matched = False
                        spec = _spec_add(spec, max(sub_specs))
                    elif pseudo == "not":
                        if any_hit:
                            matched = False
                        spec = _spec_add(spec, max(sub_specs))
                    else:
                        matched = False
                        spec = _spec_add(spec, (0, 1, 0))
                    i = k
                else:
                    if pseudo == "empty":
                        if not node or not node.empty:
                            matched = False
                    else:
                        matched = False
                    spec = _spec_add(spec, (0, 1, 0))
                    i = j
            else:
                return False, spec
        return matched, spec

    def _match_complex(sel: str, node: _Node | None) -> tuple[bool, tuple[int, int, int]]:
        parts = _tokenize_complex(sel)
        if not parts:
            return False, (0, 0, 0)
        total_spec = (0, 0, 0)
        part_specs: list[tuple[str | None, str, tuple[int, int, int]]] = []
        for comb, comp in parts:
            _, s = _match_compound(comp, None)
            total_spec = _spec_add(total_spec, s)
            part_specs.append((comb, comp, s))

        def _rec(idx: int, cur: _Node | None) -> bool:
            if cur is None:
                return False
            comb, comp, _ = part_specs[idx]
            hit, _ = _match_compound(comp, cur)
            if not hit:
                return False
            if idx == 0:
                return True
            if comb == ">":
                return _rec(idx - 1, cur.parent)
            if comb == " ":
                anc = cur.parent
                while anc is not None:
                    if _rec(idx - 1, anc):
                        return True
                    anc = anc.parent
                return False
            return False

        return (_rec(len(part_specs) - 1, node) if node is not None else False), total_spec

    def _build_dom(ticket_mode: bool = False) -> dict[str, dict[str, _Node]]:
        cls = ("detail", "is-ticket-mode") if ticket_mode else ("detail",)
        desk_detail = _Node("aside", "detail", cls)
        desk_scroll = _Node("div", classes=("dscroll",), parent=desk_detail)
        desk_facts = _Node("div", "desk-detail-facts", parent=desk_scroll)
        desk_body = _Node("div", "desk-detail-body", parent=desk_scroll)

        stock_detail = _Node("aside", "s-detail", cls)
        stock_scroll = _Node("div", classes=("dscroll",), parent=stock_detail)
        stock_facts = _Node("div", "s-detail-facts", parent=stock_scroll)
        stock_body = _Node("div", "s-detail-body", parent=stock_scroll)

        return {
            "desk": {
                "scroll": desk_scroll,
                "body": desk_body,
                "tech": _Node("div", attrs={"data-lb-slot": "tech"}, parent=desk_body),
                "sr": _Node("div", attrs={"data-lb-slot": "sr"}, parent=desk_body),
                "facts": desk_facts,
                "greeks": _Node("div", attrs={"data-lb-slot": "greeks"}, parent=desk_body),
                "plain": _Node("div", classes=("section",), parent=desk_body),
            },
            "stock": {
                "scroll": stock_scroll,
                "body": stock_body,
                "tech": _Node("div", attrs={"data-lb-slot": "tech"}, parent=stock_body),
                "sr": _Node("div", attrs={"data-lb-slot": "sr"}, parent=stock_body),
                "facts": stock_facts,
                "greeks": _Node("div", attrs={"data-lb-slot": "greeks"}, parent=stock_body),
                "plain": _Node("div", classes=("section",), parent=stock_body),
            },
        }

    def _computed_prop(
        css_text: str, dom: dict[str, dict[str, _Node]], prop: str, default: str
    ) -> dict[str, dict[str, str]]:
        rules: list[tuple[str, str, int, int]] = []
        idx = 0
        pat = re.compile(rf"(?:^|[;\s]){re.escape(prop)}\s*:\s*([^;!]+?)(?:\s*(!important))?\s*(?:;|$)")
        for header, body in _iter_rules(css_text):
            m = pat.search(body)
            if not m:
                continue
            val = m.group(1).strip()
            imp = 1 if m.group(2) else 0
            for sel in _split_top(header):
                idx += 1
                rules.append((sel, val, imp, idx))
        result: dict[str, dict[str, str]] = {}
        for view, nodes in dom.items():
            result[view] = {}
            for key, node in nodes.items():
                winner = ((0, 0, 0, 0, 0), default)
                for sel, val, imp, order_idx in rules:
                    hit, spec = _match_complex(sel, node)
                    if hit:
                        cand_key = (imp, *spec, order_idx)
                        if cand_key >= winner[0]:
                            winner = (cand_key, val)
                result[view][key] = winner[1]
        return result

    def _computed_orders(css_text: str, dom: dict[str, dict[str, _Node]]) -> dict[str, dict[str, int]]:
        raw = _computed_prop(css_text, dom, "order", "0")
        slot_keys = ("tech", "sr", "facts", "greeks", "plain")
        return {view: {k: int(vals[k]) for k in slot_keys} for view, vals in raw.items()}

    quote_dom = _build_dom(ticket_mode=False)
    quote_display = _computed_prop(combined_css, quote_dom, "display", "block")
    quote_dir = _computed_prop(combined_css, quote_dom, "flex-direction", "row")
    for view in ("desk", "stock"):
        assert quote_display[view]["scroll"] == "flex", f"{view} .dscroll display mismatch: {quote_display[view]}"
        assert quote_dir[view]["scroll"] == "column", f"{view} .dscroll flex-direction mismatch: {quote_dir[view]}"
        assert quote_display[view]["body"] == "contents", f"{view} body display mismatch: {quote_display[view]}"

    orders = _computed_orders(combined_css, quote_dom)
    expected = {"tech": 3, "sr": 4, "facts": 5, "greeks": 6, "plain": 20}
    assert orders["desk"] == expected, f"#detail quote order mismatch: {orders['desk']}"
    assert orders["stock"] == expected, f"#s-detail quote order mismatch: {orders['stock']}"

    ticket_orders = _computed_orders(combined_css, _build_dom(ticket_mode=True))
    for view in ("desk", "stock"):
        assert ticket_orders[view] == {k: 0 for k in expected}, (
            f"ticket mode must stay isolated in {view}: {ticket_orders[view]}"
        )

    # 负向自证：一旦任意未包 :where(...) 的裸 ID 子通配规则回归，对应容器的 tech 必被压制为 20
    desk_regressed = _computed_orders(combined_css + "\n#desk-detail-body > * { order: 20; }\n", quote_dom)
    assert desk_regressed["desk"]["tech"] == 20
    stock_regressed = _computed_orders(combined_css + "\n#s-detail-body > * { order: 20; }\n", quote_dom)
    assert stock_regressed["stock"]["tech"] == 20


def test_p1_regressions_early_close_rsi_parity_volume_cache_and_readonly_board(engine, tmp_path):
    import threading
    from fastapi.testclient import TestClient
    from ibkr_engine.ai_tools_core import exec_ai_tool
    from ibkr_engine.chart_math import spec_for
    from ibkr_engine.ib.detail_feed import DetailFeed, _Extra, cache_dir_for, market_cache_file
    from ibkr_engine.models import Position, Quote
    from ibkr_engine.tech_analysis import (
        cached_completed_daily_ta,
        clear_tech_analysis_cache,
        resolve_bars_at,
    )
    from ibkr_engine.web.app import create_app

    # 1) B-F13: 先上涨再 20 根横盘，RSI 必须保持 chart_math.rsi 原值 (100.0)，不篡改为 50
    up_then_flat = [100.0 + i * 2.0 for i in range(20)] + [138.0] * 25
    res_uf = evaluate_bars_ta(_make_daily_bars(up_then_flat, spread=0.0))
    assert res_uf["boll_pb"] is None
    assert res_uf["rsi14"] == pytest.approx(rsi(up_then_flat, 14)[-1], abs=1e-4)
    assert res_uf["rsi14"] == 100.0

    # 2) B-F14: 收口突破缺量 (rvol=None) 不得虚标「放量」；缩量 (<1.2) 归入区间震荡
    sq_closes = [100.0 + (6.0 if i % 2 == 0 else -6.0) for i in range(70)] + [
        100.0 + (0.2 if i % 2 == 0 else -0.2) for i in range(25)
    ] + [103.5]
    brk_no_vol = evaluate_bars_ta(_make_daily_bars(sq_closes, spread=0.002), rvol=None)
    assert "放量" not in brk_no_vol["regime_zh"]
    assert brk_no_vol["regime_zh"] == "收口上破"
    brk_low_vol = evaluate_bars_ta(_make_daily_bars(sq_closes, spread=0.002), rvol=0.7)
    assert brk_low_vol["regime"] == "range"

    # 3) B-F15: 早收盘日 2026-11-27 (13:00 ET 收盘) 的 14:00 分钟 bar 无论是否标 session='rth' 都必须剔除
    early_day = "2026-11-27"
    rth_ok = [
        {"date": early_day, "time": f"{9 + (30 + i * 10) // 60:02d}:{(30 + i * 10) % 60:02d}", "session": "rth", "open": 100 + i * 0.2, "high": 100.3 + i * 0.2, "low": 99.9 + i * 0.2, "close": 100.2 + i * 0.2, "volume": 1000}
        for i in range(20)
    ]
    post_bad = [
        {"date": early_day, "time": "14:00", "session": "rth", "open": 50.0, "high": 50.0, "low": 40.0, "close": 41.0, "volume": 10},
        {"date": early_day, "time": "14:15", "session": "", "open": 41.0, "high": 41.0, "low": 35.0, "close": 36.0, "volume": 10},
    ]
    bundle_ec = build_stock_technical_bundle(
        symbol="NVDA",
        daily_bars=_make_daily_bars([100.0 + i * 0.5 for i in range(40)]),
        now_et=datetime(2026, 11, 27, 15, 0, tzinfo=ET),
        chart_view="10min",
        chart_bars=rth_ok + post_bad,
    )
    assert bundle_ec["active_timeframe"] is not None
    assert bundle_ec["active_timeframe"]["bar_count"] == 20
    assert bundle_ec["active_timeframe"]["score"] >= 58

    # 4) B-F7/C-F3: 15:50 ET 抓到的未收盘日 K（仅带 ISO bars_fetched_at）在 16:05 ET 盘后必须被剥离
    pre_close_iso = datetime(2026, 12, 11, 15, 50, tzinfo=ET).astimezone(timezone.utc).isoformat()
    bat = resolve_bars_at({"bars_fetched_at": pre_close_iso})
    assert bat > 1_500_000_000.0
    raw_bars = _make_daily_bars([100.0 + i for i in range(25)], start=date(2026, 11, 1))
    raw_bars.append({"date": "2026-12-11", "open": 130, "high": 131, "low": 129, "close": 130, "volume": 100})
    post_bars, _, _, _ = prepare_daily_bars_for_ta(
        raw_bars, bars_at=bat, now_et=datetime(2026, 12, 11, 16, 5, tzinfo=ET), price_is_rth_live=False
    )
    assert all(b["date"] != "2026-12-11" for b in post_bars)

    # 5) B-F9/B-F10: 历史前序更正（末根不变）必须使缓存失效；并发 clear 与读写零 KeyError
    clear_tech_analysis_cache()
    base_b = _make_daily_bars([100.0 + i * 0.5 for i in range(40)])
    ta1 = cached_completed_daily_ta("HIST", base_b)
    mutated_b = [dict(x) for x in base_b]
    for i in range(len(mutated_b) - 1):
        mutated_b[i]["close"] = 180.0 - i * 1.5
        mutated_b[i]["high"] = mutated_b[i]["close"] + 1.0
        mutated_b[i]["low"] = mutated_b[i]["close"] - 1.0
    ta2 = cached_completed_daily_ta("HIST", mutated_b)
    assert ta1["score"] != ta2["score"]

    errs: list[Exception] = []
    def _worker():
        try:
            for _ in range(50):
                cached_completed_daily_ta("CONC", base_b)
                clear_tech_analysis_cache()
        except Exception as exc:
            errs.append(exc)
    threads = [threading.Thread(target=_worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errs == []

    # 6) B-F1/B-F3/B-F4/C-F2/C-F4: DetailFeed 真实缓存多周期读取 + 零 detail_want + MCP 同源路由
    engine.start()
    feed = DetailFeed(tmp_path / "df_cache")
    wk_bars = _make_daily_bars([100.0 + i * 1.2 for i in range(30)], start=date(2025, 1, 1))
    day_bars = _make_daily_bars([100.0 + i * 0.6 for i in range(60)], start=date(2026, 6, 1))
    with feed._lock:
        st = feed._get("NVDA")
        st.bars = list(day_bars)
        st.bars_at = 1_800_000_000.0
        st.active_view = "5min"
        st.active_rth = 1
        wk_spec = spec_for("week")
        wk_key = wk_spec.key(1)
        ex = _Extra(wk_key, wk_spec.bar_size, wk_spec.duration, 1, wk_spec.label)
        ex.bars = list(wk_bars)
        ex.bars_at = 1_800_000_000.0
        st.extras[wk_key] = ex

    want_calls: list[tuple] = []
    orig_want = getattr(engine.broker, "detail_want", None)
    orig_state = getattr(engine.broker, "detail_state", None)
    engine.broker.detail_want = lambda *a, **kw: want_calls.append((a, kw))
    engine.broker.detail_state = lambda sym: feed.state(sym)
    try:
        # 非法周期与合法周期均不调用 detail_want，且活动视图保持 5min，week 缓存命中
        bad_b = exec_ai_tool(engine, None, None, "r1", "stock_decision_board", {"symbol": "NVDA", "chart": "99min"})
        assert bad_b["ok"] is False
        assert want_calls == []
        wk_b = exec_ai_tool(engine, None, None, "r2", "stock_decision_board", {"symbol": "NVDA", "chart": "week"})
        assert wk_b["analysis"]["technical"]["requested_chart_cached"] is True
        assert wk_b["analysis"]["technical"]["active_timeframe"]["timeframe"] == "week"
        assert feed.state("NVDA")["chart_view"] == "5min"
        assert want_calls == []

        # MCP 走 /api/stock/{sym}?readonly_cache=1&watch=0&board_chart=week 同样不劫持活动周期且命中周线
        client = TestClient(create_app(engine))
        resp = client.get("/api/stock/NVDA?readonly_cache=1&watch=0&board_chart=week")
        assert resp.status_code == 200
        j = resp.json()
        assert j["analysis"]["technical"]["requested_chart_cached"] is True
        assert j["analysis"]["technical"]["active_timeframe"]["timeframe"] == "week"
        assert want_calls == []
    finally:
        if orig_want is not None:
            engine.broker.detail_want = orig_want
        if orig_state is not None:
            engine.broker.detail_state = orig_state

    # 7) B-F16: /api/picks/metrics 单次原子读取 broker.quotes()
    quote_reads = [0]
    orig_quotes = engine.broker.quotes
    def _counting_quotes():
        quote_reads[0] += 1
        return [Quote(symbol="NVDA", con_id=1, last=140.0, market_data_type=1, last_ts=0)]
    engine.broker.quotes = _counting_quotes
    try:
        client = TestClient(create_app(engine))
        r_m = client.get("/api/picks/metrics")
        assert r_m.status_code == 200
        assert quote_reads[0] == 1
    finally:
        engine.broker.quotes = orig_quotes

    # 8) B-F11/B-F12: picks_screener_rank 不调用 engine.snapshot() 且 preset='all' 包含池外持仓
    import json
    cdir = cache_dir_for(engine.cfg.data_dir)
    cdir.mkdir(parents=True, exist_ok=True)
    market_cache_file(cdir, "OUTX").write_text(
        json.dumps({"symbol": "OUTX", "bars_at": 1_800_000_000.0, "bars": day_bars}),
        encoding="utf-8",
    )
    engine.broker._positions = [Position(symbol="OUTX", con_id=777, qty=50, avg_cost=100.0, market_price=135.0)]
    snap_calls = [0]
    orig_snap = engine.snapshot
    def _no_snap(*a, **kw):
        snap_calls[0] += 1
        return orig_snap(*a, **kw)
    engine.snapshot = _no_snap
    try:
        r_all = exec_ai_tool(engine, None, None, "r3", "picks_screener_rank", {"scope": "picks", "preset": "all", "sort_by": "tech_score", "limit": 20})
        assert r_all["ok"] is True
        assert snap_calls[0] == 0
        assert any(row["symbol"] == "OUTX" for row in r_all["rows"])
    finally:
        engine.snapshot = orig_snap


def test_short_minute_and_intraday_timeframe_ta(engine, tmp_path):
    """1/2/3 分与分时纳入纯 RTH 多周期评估，支持尾部截断并让初始 HTTP 明细合成当前分钟末根。"""
    from ibkr_engine.chart_math import spec_for
    from ibkr_engine.ib.detail_feed import DetailFeed, _Extra
    from ibkr_engine.models import Quote
    from ibkr_engine.stock_detail import build_stock_detail
    from ibkr_engine.tech_analysis import BOARD_CHART_WHITELIST, RESONANCE_VIEWS

    for v in ("intraday", "d5", "1min", "2min", "3min"):
        assert v in RESONANCE_VIEWS
        assert v in BOARD_CHART_WHITELIST

    daily_bars = _make_daily_bars([100.0 + i * 0.4 for i in range(60)], start=date(2026, 6, 1))
    day_str = "2026-12-11"
    min_bars = []
    # 生成 >300 根 1 分钟 RTH 数据，并在首尾混入盘前/盘后插针
    min_bars.append({"date": day_str, "time": "08:15", "session": "pre", "open": 40.0, "high": 40.0, "low": 40.0, "close": 40.0, "volume": 10})
    for i in range(320):
        hh = 9 + (30 + i) // 60
        mm = (30 + i) % 60
        px = 135.0 + (i * 0.02 if i < 240 else 4.8 + (i - 240) * 0.08) + ((i % 4) - 1.5) * 0.04
        min_bars.append(
            {"date": day_str, "time": f"{hh:02d}:{mm:02d}", "session": "rth", "open": px - 0.01, "high": px + 0.05, "low": px - 0.05, "close": px, "volume": 500}
        )
    min_bars.append({"date": day_str, "time": "17:05", "session": "post", "open": 50.0, "high": 50.0, "low": 50.0, "close": 50.0, "volume": 10})

    for view_id, exp_zh in (("1min", "1 分"), ("intraday", "分时")):
        bundle = build_stock_technical_bundle(
            symbol="SPCX",
            daily_bars=daily_bars,
            bars_at=1_800_000_000.0,
            now_et=datetime(2026, 12, 11, 14, 50, tzinfo=ET),
            chart_view=view_id,
            chart_bars=min_bars,
        )
        assert bundle["chart_view"] == view_id
        assert bundle["chart_view_zh"] == exp_zh
        tf = bundle["active_timeframe"]
        assert tf is not None and tf["ok"] is True
        assert tf["timeframe"] == view_id
        assert tf["timeframe_zh"] == exp_zh
        assert tf["bar_count"] == 260
        assert tf["as_of"] == f"{day_str} 14:49"
        assert tf["score"] >= 58
        assert bundle["resonance"] is not None

    # build_stock_detail 切换到 5min 时应融合新鲜 RTH 实时价生成最新末根并反映在 active_timeframe
    engine.start()
    feed = DetailFeed(tmp_path / "df_min_live")
    m5_bars = []
    for i in range(35):
        hh = 9 + (30 + i * 5) // 60
        mm = (30 + i * 5) % 60
        px = 138.0 + i * 0.05
        m5_bars.append(
            {"date": day_str, "time": f"{hh:02d}:{mm:02d}", "session": "rth", "open": px - 0.05, "high": px + 0.1, "low": px - 0.1, "close": px, "volume": 1000}
        )
    with feed._lock:
        st = feed._get("SPCX")
        st.bars = list(daily_bars)
        st.bars_at = 1_797_010_000.0
        st.active_view = "5min"
        st.active_rth = 1
        sp5 = spec_for("5min")
        st.active_key = sp5.key(1)
        ex5 = _Extra(sp5.key(1), sp5.bar_size, sp5.duration, 1, sp5.label)
        ex5.bars = list(m5_bars)
        ex5.bars_at = 1_797_013_400.0
        st.extras[sp5.key(1)] = ex5

    from datetime import timezone
    fake_now_et = datetime(2026, 12, 11, 13, 32, tzinfo=ET)
    engine.clock = type("FakeClock", (), {
        "now_et": staticmethod(lambda: fake_now_et),
        "today_et": staticmethod(lambda: fake_now_et.date()),
        "now_utc": staticmethod(lambda: fake_now_et.astimezone(timezone.utc)),
    })()
    engine.broker.detail_state = lambda sym: feed.state(sym)
    live_ts = int(datetime(2026, 12, 11, 13, 32, tzinfo=ET).timestamp())
    engine.broker.quotes = lambda: [Quote(symbol="SPCX", con_id=1, last=144.8, close=139.2, market_data_type=1, last_ts=live_ts)]
    detail = build_stock_detail(engine, "SPCX", chart="5min", use_rth=1)
    assert detail["ok"] is True
    tf_live = detail["analysis"]["technical"]["active_timeframe"]
    assert tf_live is not None and tf_live["timeframe"] == "5min"
    assert tf_live["as_of"] == f"{day_str} 13:30"

    # WebSocket 活跃盯盘 5min(rth=0) 时，无 chart_req=1 的后台 ?chart=day&watch=0 不得把 DetailFeed 重置为 day
    from fastapi.testclient import TestClient
    from ibkr_engine.web.app import create_app

    with feed._lock:
        st = feed._get("SPCX")
        st.active_view = "5min"
        st.active_rth = 0
        sp5_0 = spec_for("5min")
        st.active_key = sp5_0.key(0)
        ex5_0 = _Extra(sp5_0.key(0), sp5_0.bar_size, sp5_0.duration, 0, sp5_0.label)
        ex5_0.bars = list(m5_bars)
        ex5_0.bars_at = 1_797_013_400.0
        st.extras[sp5_0.key(0)] = ex5_0

    engine.broker.detail_want = lambda sym, con_id=0, chart="day", use_rth=1: feed.want(sym, con_id=con_id, chart=chart, use_rth=use_rth)
    app = create_app(engine)
    app.state.ws_hub.watched_detail_symbols = lambda: {"SPCX"}
    client = TestClient(app)
    r_enrich = client.get("/api/stock/SPCX?chart=day&rth=1&watch=0")
    assert r_enrich.status_code == 200
    body = r_enrich.json()
    assert feed.state("SPCX")["chart_view"] == "5min"
    assert feed.state("SPCX")["chart_use_rth"] == 0
    assert body["analysis"]["technical"]["active_timeframe"]["timeframe"] == "5min"


def test_ws_stock_frame_includes_technical_and_zero_daily_bars(engine, tmp_path):
    """WS 实时推送保留 technical、指标变化更新指纹，且无日 K 次新股仍可推送 1min 技术评估。"""
    import asyncio
    from datetime import timezone
    from ibkr_engine.chart_math import spec_for
    from ibkr_engine.ib.detail_feed import DetailFeed, _Extra
    from ibkr_engine.models import Quote
    from ibkr_engine.stock_detail import build_stock_push
    from ibkr_engine.web.push import stock_push_fingerprint
    from ibkr_engine.web.ws_panel import _WsConn

    engine.start()
    feed = DetailFeed(tmp_path / "df_ant_ws")
    day_str = "2026-12-11"
    m1_bars = []
    for i in range(65):
        hh = 13 + (5 + i) // 60
        mm = (5 + i) % 60
        px = 118.0 + i * 0.03 + ((i % 3) - 1) * 0.04
        m1_bars.append(
            {"date": day_str, "time": f"{hh:02d}:{mm:02d}", "session": "rth", "session_date": day_str, "open": px - 0.02, "high": px + 0.05, "low": px - 0.05, "close": px, "volume": 500}
        )
    with feed._lock:
        st = feed._get("ANT")
        st.bars = []  # 模拟 IPO 首日零日 K 线
        st.active_view = "1min"
        st.active_rth = 0
        sp1 = spec_for("1min")
        st.active_key = sp1.key(0)
        ex1 = _Extra(sp1.key(0), sp1.bar_size, sp1.duration, 0, sp1.label)
        ex1.bars = list(m1_bars)
        ex1.bars_at = 1_797_016_100.0
        st.extras[sp1.key(0)] = ex1

    fake_now_et = datetime(2026, 12, 11, 14, 10, tzinfo=ET)
    engine.clock = type("FakeClock", (), {
        "now_et": staticmethod(lambda: fake_now_et),
        "today_et": staticmethod(lambda: fake_now_et.date()),
        "now_utc": staticmethod(lambda: fake_now_et.astimezone(timezone.utc)),
    })()
    engine.broker.detail_state = lambda sym: feed.state(sym)
    live_ts = int(fake_now_et.timestamp())
    engine.broker.quotes = lambda: [Quote(symbol="ANT", con_id=2, last=119.8, close=118.5, market_data_type=1, last_ts=live_ts)]

    p1 = build_stock_push(engine, "ANT", chart="1min", use_rth=0)
    assert p1 is not None and p1["technical"] is not None
    atf1 = p1["technical"]["active_timeframe"]
    assert atf1 is not None and atf1["timeframe"] == "1min"
    assert atf1["rsi14"] is not None and atf1["defense_level"] is not None

    from ibkr_engine.web.app import create_app
    hub = create_app(engine).state.ws_hub
    conn = _WsConn(conn_id="c1", tab_id="t1", conn_gen=1, websocket=None, last_pong_at=0.0)
    mtype, frame, _, _, _ = hub.prepare_outbound_frame(
        conn,
        {"type": "stock", "data": p1, "bars_rev": p1["bars_rev"], "chart_status": p1["chart_status"]},
    )
    assert mtype == "stock"
    assert frame["data"]["technical"] == p1["technical"]

    # 仅 active_timeframe 指标（含 rsi6）变化也必须引起 stock_push_fingerprint 变化
    p2 = dict(p1)
    p2["technical"] = dict(p1["technical"])
    p2["technical"]["active_timeframe"] = dict(atf1, rsi14=round(float(atf1["rsi14"]) + 2.5, 4))
    assert stock_push_fingerprint(p1) != stock_push_fingerprint(p2)
    p3 = dict(p1)
    p3["technical"] = dict(p1["technical"])
    p3["technical"]["active_timeframe"] = dict(atf1, rsi6=round(float(atf1["rsi6"]) + 3.0, 4))
    assert stock_push_fingerprint(p1) != stock_push_fingerprint(p3)


def test_dual_rsi_intraday_vs_daily_weighting():
    """盘中/分钟周期启用 RSI(6) 主导 + RSI(14) 压舱双轨，日 K 保持 RSI(14) 主导。"""
    day_bars = _make_daily_bars([100.0 + i * 0.25 for i in range(60)], start=date(2026, 6, 1))
    d_res = evaluate_bars_ta(day_bars, timeframe="day")
    assert d_res["rsi_mode"] == "dual_daily"

    # 连续阴跌后最后 4 根快速拉起：RSI(6) 转入短线强势 (>62)，RSI(14) 仍在中低区 -> 双轨在分钟线应给出明显更高的 RSI 分
    closes = [120.0 - i * 0.35 for i in range(45)] + [104.2, 105.0, 105.9, 107.0, 108.2]
    m_bars = [
        {"date": "2026-12-11", "time": f"{9 + (30 + i) // 60:02d}:{(30 + i) % 60:02d}", "session": "rth", "open": c - 0.05, "high": c + 0.1, "low": c - 0.1, "close": c, "volume": 1000}
        for i, c in enumerate(closes)
    ]
    r_min = evaluate_bars_ta(m_bars, timeframe="1min")
    r_day_cmp = evaluate_bars_ta(m_bars, timeframe="day")
    assert r_min["rsi_mode"] == "dual_intraday"
    assert r_min["rsi6"] is not None and r_min["rsi14"] is not None
    assert "RSI6" in r_min["rsi_state_zh"] or "双轨" in r_min["rsi_state_zh"]
    rsi_factor_min = next(f["score"] for f in r_min["factors"] if f["k"].startswith("RSI"))
    rsi_factor_day = next(f["score"] for f in r_day_cmp["factors"] if f["k"].startswith("RSI"))
    assert rsi_factor_min != rsi_factor_day


def test_intraday_pullback_rsi_rollover_daily_isolation_and_push_parity(engine, tmp_path):
    """覆盖分钟急跌脱离多头趋势、RSI6回落单调性、跳空/隔夜边界、日K零漂移及推送准入一致性。"""
    from ibkr_engine.chart_math import spec_for
    from ibkr_engine.ib.detail_feed import DetailFeed, _Extra
    from ibkr_engine.models import Quote
    from ibkr_engine.stock_detail import build_stock_detail, build_stock_push

    def _mk_min(seq, *, day="2026-12-11", spread=0.05):
        out = []
        for i, item in enumerate(seq):
            hh = 9 + (30 + i) // 60
            mm = (30 + i) % 60
            if isinstance(item, dict):
                row = {"date": day, "time": f"{hh:02d}:{mm:02d}", "session": "rth", "session_date": day}
                row.update(item)
                out.append(row)
            else:
                out.append(
                    {
                        "date": day,
                        "time": f"{hh:02d}:{mm:02d}",
                        "session": "rth",
                        "session_date": day,
                        "open": round(item - spread * 0.2, 4),
                        "high": round(item + spread, 4),
                        "low": round(item - spread, 4),
                        "close": round(item, 4),
                        "volume": 1000,
                    }
                )
        return out

    # 1) 稳步上行后冲高回落：峰值处强势偏多，连跌两根后立即脱离「多头趋势/收口上破」，不虚高
    rally = [100.0 + i * 0.25 + (0.6 if i % 2 == 0 else -0.3) for i in range(75)]
    pk_seq = rally + [rally[-1] + 1.2, rally[-1] + 2.4]
    spike_bars = _mk_min(pk_seq, spread=0.05)
    peak_res = evaluate_bars_ta(spike_bars, timeframe="1min")
    assert peak_res["rsi6"] is not None and peak_res["rsi6"] > 75.0
    assert peak_res["regime"] in {"trend_up", "squeeze_breakout_up"}

    pullback_bars = _mk_min(pk_seq + [pk_seq[-1] - 1.1, pk_seq[-1] - 2.0], spread=0.05)
    pb_res = evaluate_bars_ta(pullback_bars, timeframe="1min")
    assert pb_res["regime"] == "range"
    assert pb_res["regime_zh"] in {"高位回落", "多头回踩"}
    assert pb_res["score"] < peak_res["score"] and pb_res["score"] < 58

    # 2) 防抖滞回：同日未触及 RSI6(>=75降>=12)/RSI14(>=68降>=5) 回落时，稳步上涨末柱微破 MA5 (<0.08*带宽) 保持 trend_up
    steady = [100.0 + i * 0.05 for i in range(45)] + [102.25 + i * 0.28 + (0.65 if i % 2 == 0 else -0.42) for i in range(46)]
    dip_px = sum(steady[-4:]) / 4.0 - 0.10
    steady_tiny_dip = _mk_min(steady + [dip_px], spread=0.04)
    hyst_res = evaluate_bars_ta(steady_tiny_dip, timeframe="1min")
    assert hyst_res["regime"] == "trend_up"

    # 3) 日/周/月 K 严禁漂移：同一序列在 1min 触发高位回落，但 day / week / month 保持双日口径与原趋势判断
    for slow_tf in ("day", "week", "month"):
        slow_r = evaluate_bars_ta(pullback_bars, timeframe=slow_tf)
        assert slow_r["rsi_mode"] == "dual_daily"
        assert slow_r["regime_zh"] not in {"高位回落", "多头回踩"}
        assert slow_r["regime"] == "trend_up"

    # 4) trend_down 续跌且 < MA5 + 回吐：MA 因子严禁被 *0.45 缩小而反抬高总分
    dn_seq = [180.0 - i * 0.5 for i in range(60)] + [150.0, 152.5, 149.0, 146.5]
    dn_r = evaluate_bars_ta(_mk_min(dn_seq, spread=0.2), timeframe="1min")
    assert dn_r["regime"] == "trend_down"
    ma_fac = next(f for f in dn_r["factors"] if f["k"].startswith("均线"))
    assert ma_fac["v"] < 0 and ma_fac["score"] < 35 and dn_r["score"] <= 35

    # 5) 收口下破微反弹：prior_squeeze 且 boll_pb<0，末柱微涨 -> 严禁触发下轨 +0.55 反弹加分 (布林<=50)
    sq_dn = [100.0 + (6.0 if i % 2 == 0 else -6.0) for i in range(70)] + [
        100.0 + (0.15 if i % 2 == 0 else -0.15) for i in range(25)
    ] + [97.0, 97.15]
    pausing_dn = evaluate_bars_ta(_mk_min(sq_dn, spread=0.02), timeframe="1min", rvol=1.4)
    assert pausing_dn["boll_pb"] is not None and pausing_dn["boll_pb"] < 0
    boll_fac = next(f for f in pausing_dn["factors"] if f["k"].startswith("布林"))
    assert boll_fac["v"] <= 0 and boll_fac["score"] <= 50

    # 6) RSI6 见顶回落单调性：从 >=75 依次落至 ~61 / 56 / 49 / 43 -> RSI 因子始终受压，绝不在跌破 58 后出现断崖反弹
    base_up = [100.0 + i * 0.1 for i in range(55)] + [105.9, 106.5, 107.3]
    roll_drops = [106.25, 106.0, 105.6, 105.1]
    prev_fac_score = 100
    for drop_px in roll_drops:
        rr = evaluate_bars_ta(_mk_min(base_up + [drop_px], spread=0.04), timeframe="1min")
        assert rr["rsi6"] is not None and rr["rsi6"] <= 63.0
        rsi_fac = next(f for f in rr["factors"] if f["k"].startswith("RSI"))
        assert rsi_fac["v"] <= -10 and rsi_fac["score"] <= 35 and rsi_fac["score"] <= prev_fac_score
        prev_fac_score = rsi_fac["score"]

    # 6b) 5-prior-bar 峰值窗口：末柱前第 5 根(len-6)达 75.4 >=75，中间 4 根均 <75，末柱下跌 -> 仍须捕获高位回落
    base_5 = [100.0 + i * 0.12 + (0.35 if i % 2 == 0 else -0.1) for i in range(55)]
    seq_5p = base_5 + [base_5[-1] + 0.75, base_5[-1] + 0.50, base_5[-1] + 0.55, base_5[-1] + 0.48, base_5[-1] + 0.45, base_5[-1] - 0.10]
    r_5p = evaluate_bars_ta(_mk_min(seq_5p, spread=0.05), timeframe="1min")
    assert r_5p["regime"] == "range" and r_5p["regime_zh"] == "高位回落"

    # 6c) 单柱真收阴 (open > close)、回吐 <0.18 倍带宽但 RSI6 从 >=75 回落 >=12 点 -> 严禁被带宽门槛拦下，必判「高位回落」且 RSI 因子为负
    wide_w = [110.0 - i * 0.2 for i in range(40)] + [102.0 - 5.0 * (i in (2, 3, 4)) for i in range(10)] + [102.0 + i * 0.55 for i in range(10)]
    shallow_bar = {
        "open": round(wide_w[-1], 4),
        "high": round(wide_w[-1] + 0.02, 4),
        "low": round(wide_w[-1] - 0.92, 4),
        "close": round(wide_w[-1] - 0.9, 4),
        "volume": 1000,
    }
    assert shallow_bar["open"] > shallow_bar["close"]
    r_sr = evaluate_bars_ta(_mk_min(wide_w + [shallow_bar], spread=0.02), timeframe="1min")
    sr_rsi_fac = next(f for f in r_sr["factors"] if f["k"].startswith("RSI"))
    assert r_sr["regime"] == "range" and r_sr["regime_zh"] == "高位回落"
    assert sr_rsi_fac["v"] < 0 and sr_rsi_fac["score"] < 50

    # 7) 跳空高开收阴柱反例：prev_close=100, open=105, high=106, close=104 -> 1min 禁标「收口上破」
    sq_base = [100.0 + (5.0 if i % 2 == 0 else -5.0) for i in range(70)] + [
        100.0 + (0.1 if i % 2 == 0 else -0.1) for i in range(25)
    ]
    gap_red = _mk_min(sq_base) + [
        {"date": "2026-12-11", "time": "11:40", "session": "rth", "open": 105.0, "high": 106.0, "low": 103.5, "close": 104.0, "volume": 5000}
    ]
    gap_res = evaluate_bars_ta(gap_red, timeframe="1min", rvol=1.6)
    assert "上破" not in gap_res["regime_zh"] and gap_res["regime"] == "range"

    # 8) 隔夜跳空截断：昨日尾盘高点 115 / RSI 过热，今日 09:30 低开 105 收阳至 108 -> 不得误判「高位回落」
    yday = _mk_min([100.0 + i * 0.25 for i in range(58)] + [114.8, 115.2], day="2026-12-10", spread=0.05)
    tday = [
        {"date": "2026-12-11", "time": "09:30", "session": "rth", "open": 105.0, "high": 108.5, "low": 104.8, "close": 108.2, "volume": 5000}
    ]
    ovn_res = evaluate_bars_ta(yday + tday, timeframe="1min")
    assert ovn_res["regime_zh"] != "高位回落"

    # 9) 仅含 close 字段及波动突变为全平零带宽安全边界
    close_only = [{"close": 100.0 + i * 0.3} for i in range(45)]
    co_res = evaluate_bars_ta(close_only, timeframe="1min")
    assert co_res["ok"] is True and co_res["score"] is not None
    to_flat = _mk_min([100.0 + (2.0 if i % 2 == 0 else -2.0) for i in range(30)] + [100.0] * 25, spread=0.0)
    tf_flat = evaluate_bars_ta(to_flat, timeframe="1min")
    assert tf_flat["ok"] is True and tf_flat["boll_pb"] is None and tf_flat["regime"] == "range"

    # 10) build_stock_push vs build_stock_detail 准入一致性 + 昨日末柱遇今日开盘报价不跨日补柱
    engine.start()
    feed = DetailFeed(tmp_path / "df_parity")
    yday_1m = _mk_min([135.0 + i * 0.05 for i in range(40)], day="2026-12-10", spread=0.05)
    daily_b = _make_daily_bars([130.0 + i * 0.2 for i in range(60)], start=date(2026, 6, 1))
    with feed._lock:
        st = feed._get("NVDA")
        st.bars = list(daily_b)
        st.bars_at = 1_797_000_000.0
        st.active_view = "1min"
        st.active_rth = 0
        sp1 = spec_for("1min")
        st.active_key = sp1.key(0)
        ex1 = _Extra(sp1.key(0), sp1.bar_size, sp1.duration, 0, sp1.label)
        ex1.bars = list(yday_1m)
        ex1.bars_at = 1_797_000_000.0
        st.extras[sp1.key(0)] = ex1

    open_now = datetime(2026, 12, 11, 9, 31, tzinfo=ET)
    engine.clock = type("ClkOpen", (), {
        "now_et": staticmethod(lambda: open_now),
        "today_et": staticmethod(lambda: open_now.date()),
        "now_utc": staticmethod(lambda: open_now.astimezone(timezone.utc)),
    })()
    engine.broker.detail_state = lambda sym: feed.state(sym)
    live_open_ts = int(open_now.timestamp())
    engine.broker.quotes = lambda: [Quote(symbol="NVDA", con_id=1, last=140.0, close=136.95, market_data_type=1, last_ts=live_open_ts)]
    # 10a) 昨日历史末柱遇到今日开盘首笔成交：不跨日补柱，as_of 停在昨日 10:09
    p_yday = build_stock_push(engine, "NVDA", chart="1min", use_rth=0)
    assert p_yday["technical"]["active_timeframe"]["as_of"].startswith("2026-12-10")

    # 10b) 今日首根 1min 历史柱到达后，build_stock_push 与 build_stock_detail 严格同步；且延时报价不污染分钟 TA
    tday_1m = yday_1m + [
        {"date": "2026-12-11", "time": "09:30", "session": "rth", "session_date": "2026-12-11", "open": 139.5, "high": 140.1, "low": 139.4, "close": 139.8, "volume": 2000}
    ]
    with feed._lock:
        feed._get("NVDA").extras[sp1.key(0)].bars = list(tday_1m)

    # 先验证延时报价 (market_data_type=3)：build_stock_push 与 build_stock_detail 均不得把 148.0 写入分钟 TA
    engine.broker.quotes = lambda: [Quote(symbol="NVDA", con_id=1, last=148.0, close=136.95, delayed=True, market_data_type=3, last_ts=live_open_ts)]
    p_del = build_stock_push(engine, "NVDA", chart="1min", use_rth=0)
    d_del = build_stock_detail(engine, "NVDA", chart="1min", use_rth=0)
    assert p_del["technical"]["active_timeframe"]["score"] == d_del["analysis"]["technical"]["active_timeframe"]["score"]
    assert p_del["technical"]["active_timeframe"]["as_of"] == "2026-12-11 09:30"

    # 再验证新鲜实时报价 (last=137.0 跳水)：两端均合入 09:31 并同步降分
    engine.broker.quotes = lambda: [Quote(symbol="NVDA", con_id=1, last=137.0, close=136.95, delayed=False, market_data_type=1, last_ts=live_open_ts)]
    p_live = build_stock_push(engine, "NVDA", chart="1min", use_rth=0)
    d_live = build_stock_detail(engine, "NVDA", chart="1min", use_rth=0)
    assert p_live["technical"]["active_timeframe"]["as_of"] == "2026-12-11 09:31"
    assert d_live["analysis"]["technical"]["active_timeframe"]["as_of"] == "2026-12-11 09:31"
    assert p_live["technical"]["active_timeframe"]["score"] == d_live["analysis"]["technical"]["active_timeframe"]["score"]
