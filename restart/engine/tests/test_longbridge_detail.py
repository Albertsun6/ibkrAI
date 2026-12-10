"""个股右边详情按长桥版式（#179）。

有行情、财务缓存、新闻就画真数。季度财务、逐笔、成交统计、股东没有来源，格子留着，数字是 --。
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"
JS = (WEB / "static" / "desk-longbridge.js").read_text(encoding="utf-8")
DESK = "\n".join(
    (WEB / "static" / name).read_text(encoding="utf-8")
    for name in ("desk.js", "desk-detail.js", "desk-stock-view.js", "desk-nav.js")
)
CSS = (WEB / "static" / "desk.css").read_text(encoding="utf-8")
HTML = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")

LABELS = [
    "今开", "最高", "最低", "昨收", "成交量", "成交额", "换手率", "振幅",
    "量比", "委比", "总市值", "总股本", "52 周高", "52 周低", "市盈率(TTM)", "市净率",
]

_PROGRAM = r"""
const lb = require(process.argv[1]);
const LABELS = __LABELS__;
function must(name, html, parts) {
  parts.forEach(function (part) {
    if (html.indexOf(part) < 0) throw new Error(name + " missing " + part);
  });
}
function cell(html, label) {
  const key = '<span class="k">' + label + '</span><span class="v';
  const at = html.indexOf(key);
  if (at < 0) throw new Error("no cell " + label);
  const rest = html.slice(at + key.length);
  const gt = rest.indexOf(">");
  const end = rest.indexOf("</span>");
  return rest.slice(gt + 1, end);
}
const empty = lb.factsHtml({ symbol: "INTC", quote: {}, metrics: {} });
LABELS.forEach(function (label) { if (empty.indexOf(label) < 0) throw new Error("empty missing " + label); });
if (cell(empty, "今开") !== "--") throw new Error("open should be dash");
if (empty.indexOf("data-qg-cfg-toggle") < 0) throw new Error("missing field config toggle");
if (empty.indexOf("大笔") >= 0 || empty.indexOf("业绩披露") >= 0) throw new Error("dead rows should be removed");
["110.210", "2,000", "2000 股", "Nasdaq"].forEach(function (bad) {
  if (empty.indexOf(bad) >= 0) throw new Error("sample " + bad);
});
const full = lb.factsHtml({
  symbol: "INTC",
  quote: {
    open: 110.09, high: 111.6, low: 108.55, prev: 113.12,
    vol: 28042100, amt: 3087000000, last: 110.21,
    bid: 110.2, ask: 110.22, bid_size: 100, ask_size: 285
  },
  metrics: {
    high52: 142.35, low52: 32.89, shares: 4994000000, eps: -2.26,
    bps: 17.53, pb: 6.29, pe: null, dy: 1.5, avg_vol: 23770000, mcap: 550389000000
  }
});
must("full", full, ["110.09", "111.60", "108.55", "113.12", "142.35", "32.89", "2804.21 万", "30.87 亿", "5503.89 亿", "49.94 亿", "1.18", "0.56%", "2.70%", "-48.05%", "6.29", "亏损"]);
if (full.indexOf("大笔") >= 0 || full.indexOf("业绩披露") >= 0) throw new Error("dead placeholder rows still present");
if (full.indexOf("110.076") >= 0) throw new Error("fake average");
const market = lb.marketHtml({
  symbol: "INTC",
  quote: { last: 110.21, bid: 110.2, ask: 110.22, bid_size: 100, ask_size: 285 },
  book: {
    symbol: "INTC",
    available: true,
    bids: [{ price: 110.2, size: 4 }],
    asks: [{ price: 110.22, size: 9 }],
    ticks: [
      { day: "2026-10-08", t: "09:15:02", px: 110.22, q: 200, ex: "ISLAND", dir: "B", regular: true },
      { day: "2026-10-08", t: "09:15:01", px: 110.20, q: 100, ex: "ISLAND", dir: "S", regular: true }
    ]
  }
});
must("market", market, ["买盘 25.97%", "卖盘 74.03%", "BBO", "110.20", "110.22", "逐笔成交", "成交统计", "09:15:02", "200", "流入", "流出", "中性", "净流入", "近 2 笔"]);
["深度摆盘", "买1", "卖1"].forEach(function (gone) {
  if (market.indexOf(gone) >= 0) throw new Error("depth section " + gone);
});
const blank = lb.marketHtml({ symbol: "INTC", quote: {}, book: { symbol: "INTC", available: false, bids: [], asks: [], ticks: [] } });
must("blank", blank, ["买盘 --", "卖盘 --", "逐笔成交", "净流出"]);
if (blank.indexOf("深度摆盘") >= 0) throw new Error("depth section");
if (blank.indexOf("卖1") >= 0 || blank.indexOf("买1") >= 0) throw new Error("invented levels");
const other = lb.marketHtml({
  symbol: "INTC",
  quote: {},
  book: { symbol: "AAPL", available: true, bids: [{ price: 1.5, size: 8 }], asks: [{ price: 1.6, size: 8 }], ticks: [{ t: "09:15:01", px: 77.77, q: 1234, ex: "ISLAND", dir: "B" }] }
});
if (other.indexOf("1.50") >= 0 || other.indexOf("买1") >= 0 || other.indexOf("77.77") >= 0) throw new Error("other symbol book");
const fin = lb.financeHtml();
["主要指标", "报告期", "营业收入", "净利润", "毛利率", "净利率", "净资产收益率"].forEach(function (label) {
  if (fin.indexOf(label) < 0) throw new Error("fin " + label);
});
if ((fin.match(/\d/) || []).length) throw new Error("finance has a digit");
const profile = lb.profileHtml([{ k: "公司名称", v: "英特尔" }, { k: "行业", v: "" }]);
must("profile", profile, ["公司名称", "英特尔", "行业", "股东", "股东名称", "持股数", "持股比例"]);
if (profile.indexOf("贝莱德") >= 0) throw new Error("fake holder");
const news = lb.newsHtml([{ title_zh: "英特尔财报", source: "路透", published_at: "2026-10-08T14:00:00Z", url: "https://example.com/intc" }]);
must("news", news, ["英特尔财报", "路透", "https://example.com/intc"]);
if (lb.newsHtml([]).indexOf("--") < 0) throw new Error("empty news");
const tabs = lb.tabsHtml("简况");
["行情", "资讯", "简况"].forEach(function (name) {
  if (tabs.indexOf('data-t="' + name + '"') < 0) throw new Error("tab " + name);
});
if (tabs.indexOf('data-t="财务"') >= 0) throw new Error("duplicate finance tab kept in right sidebar");
if (tabs.indexOf('class="dtab on" data-t="简况"') < 0) throw new Error("active tab");
const sess = lb.sessionHtml({ label: "盘中" }, { et: "10:39" });
must("sess", sess, ["盘中", "10:39 美东"]);
if (lb.sessionHtml({}, {}).indexOf("--") < 0) throw new Error("session dash");
const stream = lb.quoteStreamHtml({
  symbol: "NVDA",
  quote: { last: 141.2, bid: 141.18, ask: 141.21, bid_size: 400, ask_size: 200 },
  book: {
    symbol: "NVDA",
    available: true,
    ticks: [{ day: "2026-12-10", t: "10:05:00", px: 141.21, q: 100, dir: "B", regular: true }],
    flow: { day: "2026-12-10", buy_amt: 800000, sell_amt: 200000, neu_amt: 50000, count: 120, since: "09:30:01", has_gap: false }
  },
  stockDetail: {
    analysis: {
      today_levels: {
        anchor_price: 138.0, last_price: 141.2, sigma: 4.0, sigma_pct: 2.9, z_score: 0.8,
        sigma_source_zh: "IBKR 期权隐含波动率 (IV)",
        ladder: [
          { tag: "+1σ", label: "+1σ 常规上沿", kind: "resistance", price: 142.0, dist_pct: 0.57 },
          { tag: "现价", label: "当前实时", kind: "current", price: 141.2, dist_pct: 0 },
          { tag: "-1σ", label: "-1σ 常规下沿", kind: "support", price: 134.0, dist_pct: -5.1 }
        ]
      }
    }
  },
  positions: [{ symbol: "NVDA", sec_type: "OPT", qty: 2, multiplier: 100, delta: 0.5, gamma: 0.02, theta: -0.15, vega: 0.12 }]
}, {
  newsItems: [
    { title_zh: "重要利好：英伟达上调业绩指引", analysis: { important: true, stance: "bullish" }, published_at: "2026-12-10T14:22:00Z" },
    { title_zh: "例行中性消息", analysis: { important: false, stance: "neutral" }, published_at: "2026-12-10T10:00:00Z" }
  ],
  profileFields: [{ k: "公司名称", v: "英伟达" }, { k: "行业", v: "半导体" }]
});
must("stream", stream, ["支撑阻力 · σ 波动带", "期权 Greeks", "-30.00/日", "lb-tape-box", "今日累计 120 笔", "重要资讯", "简况", "个股详情 →"]);
if (stream.indexOf("例行中性消息") >= 0) throw new Error("neutral news leaked into important section");
console.log(JSON.stringify({ ok: true }));
""".replace("__LABELS__", json.dumps(LABELS, ensure_ascii=False))


def test_longbridge_blocks_use_real_numbers_or_dash():
    assert "ctx.book.ticks" in JS
    node = shutil.which("node")
    assert node
    payload = json.loads(subprocess.check_output([node, "-e", _PROGRAM, str(WEB / "static" / "desk-longbridge.js")], text=True))
    assert payload["ok"] is True


def test_detail_panel_wires_layout_and_releases_watch():
    assert 'src="/static/desk-longbridge.js' in HTML
    assert HTML.index("desk-longbridge.js") < HTML.index('src="/static/desk.js')
    assert 'id="desk-detail-facts"' in HTML
    assert "DeskLongbridge.factsHtml" in DESK
    assert "DeskLongbridge.marketHtml" in DESK
    assert "DeskLongbridge.tabButtons" in DESK
    assert "abortDetailFetch" in DESK
    assert "releaseDetailWatch" in DESK
    assert 'method: "DELETE"' in DESK
    assert 'id="desk-mini"' not in HTML
    assert "function paintListChart" not in DESK
    assert "DeskDetail.holdingBadgeHtml" in DESK
    assert "font-size: 11px" not in CSS
    assert CSS.count("font-size: 10px") == 1
    assert ".lb-bbo .tg" in CSS
    assert ".qg-lb" in CSS
    assert "minmax(0, auto) minmax(0, 1fr) minmax(0, auto) minmax(0, 1fr)" in CSS
    assert "column-gap: 6px" in CSS
    node = shutil.which("node")
    assert node
    subprocess.run([node, "--check", str(WEB / "static" / "desk-longbridge.js")], check=True)
    subprocess.run([node, "--check", str(WEB / "static" / "desk.js")], check=True)
