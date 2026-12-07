"""第二批功能清单专项回归测试：
1. 统一右侧滑出交易抽屉入口（顶部常驻「交易」、列表/详情/期权链均收口至 OrderHub.openGlobalDrawer）
2. 持仓与选股列表列宽压缩、去 US 前缀、中文简称优先与英文简称清洗、放大彩色 Logo、关注排序右移
3. 选股列表行点击自动展开右侧详情栏
4. 右侧详情栏顶部价格右侧补齐持仓三要素、移除顶部冗余时间与小分时图
5. 期权「高低选权」免填行权价自动测算（含 DTE 自动顺延与可选覆盖）
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace

from ibkr_engine.company_names import load_company_names, short_company_name
from ibkr_engine.engine_options_range import analyze_intraday_option_range
from ibkr_engine.web.desk_boot import desk_boot

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
STATIC = WEB / "static"
HTML = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
ORDER_HUB = (STATIC / "order-hub.js").read_text(encoding="utf-8")
DESK_BOOKS = (STATIC / "desk-books.js").read_text(encoding="utf-8")
DESK_OPTIONS = (STATIC / "desk-options.js").read_text(encoding="utf-8")
DESK_PICKS = (STATIC / "desk-picks-data.js").read_text(encoding="utf-8")
DESK_DETAIL = (STATIC / "desk-detail.js").read_text(encoding="utf-8")
DESK_STOCK_VIEW = (STATIC / "desk-stock-view.js").read_text(encoding="utf-8")
DESK_JS = (STATIC / "desk.js").read_text(encoding="utf-8")
DESK_LOGOS = (STATIC / "desk-logos.js").read_text(encoding="utf-8")
DESK_CSS = (STATIC / "desk.css").read_text(encoding="utf-8")
RANGE_JS = (STATIC / "desk-range-pricer.js").read_text(encoding="utf-8")


def test_unified_trade_drawer_entries():
    assert 'id="btn-quick-order"' in HTML
    assert "<span>交易</span>" in HTML
    assert "return openGlobalDrawer(Object.assign({}, spec || {}));" in ORDER_HUB
    assert 'data-book-act="opt"' in DESK_BOOKS
    assert 'data-picks-trade="opt"' in DESK_PICKS
    assert "#books-detail-slot [data-order-ticket]" not in DESK_BOOKS
    assert "OrderHub.openGlobalDrawer(spec)" in DESK_OPTIONS
    assert "IbkrOrderTicket.mount" not in DESK_JS
    assert "IbkrOrderTicket.mount" not in DESK_STOCK_VIEW


def test_compact_columns_short_names_and_colorful_logos():
    table = load_company_names(ROOT / "config" / "company_names_zh.yaml")
    # 新增常见美股映射存在且未破坏既有条目
    assert table["PLTR"].zh == "帕兰提尔"
    assert table["HOOD"].zh == "罗宾汉"
    assert table["SMCI"].zh == "超微电脑"
    assert table["FUTU"].zh == "富途控股"

    # 中文简称去冗余后缀；无中文时英文去法律后缀
    assert short_company_name("IBKR", zh="盈透证券集团股份有限公司") == "盈透证券"
    assert short_company_name("TSLA", zh="特斯拉公司") == "特斯拉"
    assert short_company_name("GOOGL", zh="谷歌母公司 Alphabet") == "谷歌"
    assert short_company_name("COST", zh="开市客（好市多）") == "开市客"
    assert short_company_name("NVDA", raw="NVIDIA Corporation（英伟达）") == "英伟达"
    assert short_company_name("LITE", en="Lumentum Holdings Inc.") == "Lumentum"
    assert short_company_name("NBIS", en="Nebius Group N.V.") == "Nebius"

    boot = desk_boot(
        {
            "ok": True,
            "rows": [
                {"symbol": "NVDA", "display_name": "NVIDIA Corporation（英伟达）", "name_zh": "英伟达", "group": "AI"},
                {"symbol": "LITE", "display_name": "Lumentum Holdings Inc.", "name_zh": "", "name_en": "Lumentum Holdings Inc.", "group": "AI"},
            ],
            "groups": [{"bucket": "AI"}],
            "watchlist": [],
        }
    )
    by_sym = {r["symbol"]: r for r in boot["rows"]}
    assert by_sym["NVDA"]["name"] == "英伟达"
    assert by_sym["LITE"]["name"] == "Lumentum"

    # 列表去 US 前缀、表头精简为 代码 / 名称、关注排序移至最右侧、彩色放大 Logo
    assert '<span class="mk">US</span>' not in DESK_PICKS
    assert '<span class="mk">US</span>' not in DESK_BOOKS
    assert '{ k: "code", t: "代码"' in DESK_PICKS
    assert '{ k: "name", t: "名称"' in DESK_PICKS
    assert "LOGO_PALETTE" in DESK_LOGOS
    assert "--lg-bg:" in DESK_LOGOS
    assert "width: 22px;" in DESK_CSS and "height: 22px;" in DESK_CSS


def test_detail_holding_badge_and_trade_bar_in_node():
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const ctx = { window: null, document: { addEventListener() {}, getElementById() { return null; } } };
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);
vm.runInContext(fs.readFileSync(process.argv[3], "utf8"), ctx);

// DeskCore.shortName
assert.strictEqual(ctx.DeskCore.shortName("NVIDIA Corporation（英伟达）", "NVDA"), "英伟达");
assert.strictEqual(ctx.DeskCore.shortName("盈透证券集团股份有限公司", "IBKR"), "盈透证券");
assert.strictEqual(ctx.DeskCore.shortName("Lumentum Holdings Inc.", "LITE"), "Lumentum");

// DeskDetail.holdingBadgeHtml & tradeBarHtml
const positions = [
  { symbol: "NVDA", sec_type: "STK", qty: 100, avg_cost: 120.5, unrealized_pnl: 1525.0 },
  { symbol: "NVDA", sec_type: "OPT", qty: 2, avg_cost: 420.0, multiplier: 100, unrealized_pnl: 180.0 },
];
const badge = ctx.DeskDetail.holdingBadgeHtml("NVDA", positions);
assert(badge.includes("100股 +2期"), badge);
assert(badge.includes("$120.50"), badge);
assert(badge.includes("+$1,705.00"), badge);
assert.strictEqual(ctx.DeskDetail.holdingBadgeHtml("AAPL", positions), "");

const barHeld = ctx.DeskDetail.tradeBarHtml("NVDA", positions);
assert(barHeld.includes('data-trade-drawer="buy"'));
assert(barHeld.includes('data-trade-drawer="sell"'));
assert(barHeld.includes('data-trade-drawer="opt"'));
assert(barHeld.includes('data-trade-drawer="close"'));
assert(barHeld.includes('data-trade-drawer="oca"'));

const barFlat = ctx.DeskDetail.tradeBarHtml("AAPL", positions);
assert(!barFlat.includes('data-trade-drawer="close"'));

// DeskRangePricer 免填行权价自动优选界面
const calc = ctx.DeskRangePricer.inlineCalculatorHtml("NVDA", 130.0, {});
assert(calc.includes("免填行权价"));
assert(calc.includes("<details class=\"rp-adv\""));
assert(calc.includes('data-rp-f="strike"'));
assert(calc.includes("自动选权测算"));
console.log("BATCH2_NODE_OK");
"""
    proc = subprocess.run(
        [node, "-e", script, str(STATIC / "desk-core.js"), str(STATIC / "desk-detail.js"), str(STATIC / "desk-range-pricer.js")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "BATCH2_NODE_OK" in proc.stdout


def test_detail_removes_clock_and_mini_chart():
    assert 'id="desk-mini"' not in HTML
    assert "function paintListChart" not in DESK_JS
    assert "sessionLine(q)" not in DESK_JS.split("function renderDetail", 1)[1].split("function sessionLine", 1)[0]
    assert "sessionLine(q)" not in DESK_STOCK_VIEW


def test_range_pricer_auto_strike_and_dte_fallback():
    class FakeBroker:
        def option_chain_params(self, sym):
            # 模拟周四/周五：最近非 0DTE 到期日在 7 天后（大于默认 max_dte=5）
            return {"expirations": ["20261214"], "strikes": [98.0, 100.0, 102.0, 104.0, 106.0]}

        def option_chain_quotes(self, sym, exp, strikes, owner="", takeover=False):
            rows = []
            for st in strikes:
                rows.append(
                    {
                        "strike": st,
                        "call": {
                            "con_id": int(800000 + st * 10),
                            "bid": max(0.5, round(105.0 - st + 1.8, 2)),
                            "ask": max(0.6, round(105.0 - st + 2.0, 2)),
                            "mid": max(0.55, round(105.0 - st + 1.9, 2)),
                            "iv": 0.35,
                            "delta": 0.52,
                            "volume": 500,
                            "oi": 2000,
                        },
                        "put": {
                            "con_id": int(900000 + st * 10),
                            "bid": max(0.5, round(st - 99.0 + 1.6, 2)),
                            "ask": max(0.6, round(st - 99.0 + 1.8, 2)),
                            "mid": max(0.55, round(st - 99.0 + 1.7, 2)),
                            "iv": 0.35,
                            "delta": -0.48,
                            "volume": 500,
                            "oi": 2000,
                        },
                    }
                )
            return {"ok": True, "rows": rows}

    class FakeClock:
        def now_et(self):
            return datetime(2026, 12, 7, 10, 30, tzinfo=timezone.utc)

        def now_utc(self):
            return datetime(2026, 12, 7, 15, 30, tzinfo=timezone.utc)

    rt = SimpleNamespace(
        broker=FakeBroker(),
        clock=FakeClock(),
        cfg=SimpleNamespace(quote_max_age_sec=120.0),
        store=None,
        _book_quote=lambda sym: SimpleNamespace(bid=101.9, ask=102.1, last=102.0, close=101.5, delayed=False, frozen=False, ts=None),
    )

    res = analyze_intraday_option_range(
        rt,
        {"symbol": "AAPL", "low_price": 100.0, "high_price": 105.0, "max_dte": 5, "include_0dte": False},
    )
    assert res["ok"] is True, res
    assert res["auto_strike"] is True
    assert res["recommended_strike"] is not None
    assert any("自动顺延" in note for note in (res.get("notes") or []))
