/* 个股详情页（#52 / #81）。#stock/代码[?s=options]。只读：没有下单、改单、撤单。
   首次进入拉一次 GET /api/stock/代码?chart=周期。之后行情和分时走面板同一条 SSE（event: stock）。
   K 线还在向 IB 取数时每 3 秒再拉一次；取到之后不再整页刷。推送断开才按兜底间隔再拉。
   走势图可在分时折线和各档 K 线之间切换。周期按钮不是交易按钮。 */
(function (root) {
  "use strict";

  var POLL_LOADING_MS = 3000;
  var STREAM_DOWN_MS = 30000;
  var BACK_KEY = "ibkr-stock-from";
  var PREF_KEY = "ibkr-chart-pref";
  var RTH_ONLY_KEY = "ibkr-detail-rth-only";
  var QUOTE_COLLAPSE_KEY = "ibkr-detail-quote-collapsed";
  var MIN_STYLE_KEY = "ibkr-detail-min-style";
  var state = {
    symbol: "",
    section: "",
    data: null,
    timer: null,
    seq: 0,
    scrolled: false,
    error: "",
    chartView: "day",
    overlay: "ma",
    sub: "vol",
    rthOnly: false,
    zoom: null,
    drag: null,
    quoteCollapsed: false,
    minStyle: "candle",
    chartPx: null,
    chartPack: null,
    chartObs: null,
    chartObsEl: null,
    chartFitting: false,
    streamLive: null,
    left: false,
  };

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.esc) return window.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function LT() {
    return root.ListTable || {};
  }

  function withCommas(text) {
    var neg = text.charAt(0) === "-";
    var body = neg ? text.slice(1) : text;
    var bits = body.split(".");
    bits[0] = bits[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",");
    return (neg ? "-" : "") + bits.join(".");
  }

  function num(value) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.num) {
      return window.DeskCore.num(value);
    }
    if (value === null || value === undefined || value === "") return null;
    var n = Number(value);
    return isFinite(n) ? n : null;
  }

  function money(value) {
    if (LT().formatMoney) return LT().formatMoney(value);
    var n = num(value);
    return n === null ? "—" : withCommas(n.toFixed(2));
  }

  function pct(fraction, digits) {
    if (LT().formatPct) return LT().formatPct(fraction, digits);
    var n = num(fraction);
    return n === null ? "—" : (n * 100).toFixed(digits == null ? 2 : digits) + "%";
  }

  function signedPct(fraction) {
    var n = num(fraction);
    if (n === null) return "—";
    var body = pct(Math.abs(n), 2);
    if (body === "—") return body;
    if (n > 0) return "+" + body;
    if (n < 0) return "-" + body;
    return body;
  }

  function pnlClass(value) {
    var n = num(value);
    if (n === null || n === 0) return "";
    return n > 0 ? "pnl-up" : "pnl-down";
  }

  /* 数量、成本金额、市值、未实现盈亏：只显示整数（截断，不四舍五入），
     虚线下划线，悬停看完整数（和 #46 列表规则一致）。 */
  function trunc(value, digits) {
    var n = num(value);
    if (n === null) return "—";
    var shown = withCommas(String(Math.trunc(n)));
    var full = digits === 0 ? String(n) : withCommas(n.toFixed(digits == null ? 2 : digits));
    if (LT().formatQtyFull && digits === 0) full = LT().formatQtyFull(n);
    if (shown === full) return esc(shown);
    return '<span class="qty-tip" title="' + esc(full) + '">' + esc(shown) + "</span>";
  }

  function bigCount(value) {
    var n = num(value);
    if (n === null) return "—";
    if (n >= 1e8) return (n / 1e8).toFixed(2) + " 亿";
    if (n >= 1e6) return Math.round(n / 1e4) + " 万";
    if (n >= 1e4) return (n / 1e4).toFixed(1) + " 万";
    return withCommas(String(Math.round(n)));
  }

  var SIDE_ZH = { BUY: "买入", BOT: "买入", SELL: "卖出", SLD: "卖出" };
  var STATUS_ZH = {
    Submitted: "已挂出", PreSubmitted: "预挂（未到触发条件）", PendingSubmit: "提交中", ApiPending: "提交中",
    PendingCancel: "撤单中", Cancelled: "已撤", ApiCancelled: "已撤", Filled: "已成交", Inactive: "未生效"
  };
  function sideZh(side) {
    var key = String(side || "").toUpperCase();
    if (!key) return "—";
    return SIDE_ZH[key] ? '<span title="' + esc(key) + '">' + SIDE_ZH[key] + "</span>" : esc(key);
  }
  function statusZh(status) {
    if (!status) return "—";
    var zh = STATUS_ZH[status];
    return zh ? '<span title="' + esc(status) + '">' + esc(zh) + "</span>" : esc(status);
  }

  /* 带时区的成交时间转香港时间；没时区的原样显示。 */
  function execTime(raw) {
    var text = String(raw || "");
    if (!text) return "—";
    if (/([zZ]|[+-]\d\d:?\d\d)$/.test(text)) return hkTime(text, true) || text;
    return text.replace("T", " ").slice(0, 19);
  }

  function hkTime(iso, withDate) {
    if (!iso) return "";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return "";
    try {
      var opts = { timeZone: "Asia/Hong_Kong", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false };
      if (withDate) {
        opts.month = "2-digit";
        opts.day = "2-digit";
      }
      return d.toLocaleString("zh-CN", opts) + "（香港时间）";
    } catch (err) {
      return d.toISOString();
    }
  }

  function parseHash() {
    var raw = (root.location.hash || "").replace(/^#/, "");
    var m = raw.match(/^stock\/([^?&]*)(?:[?&](.*))?$/);
    if (!m) return null;
    var sym = "";
    try {
      sym = decodeURIComponent(m[1] || "");
    } catch (err) {
      sym = m[1] || "";
    }
    sym = sym.trim().toUpperCase().replace(/ /g, ".");
    var sect = "";
    var q = (m[2] || "").match(/(?:^|&)s=([a-z_]+)/);
    if (q) sect = q[1];
    return { symbol: sym, section: sect };
  }

  function container() {
    return root.document.getElementById("stock-detail");
  }

  function isActive() {
    var page = root.document.getElementById("page-stock");
    return !!(page && page.classList.contains("is-active")) && !root.document.hidden;
  }

  function title() {
    var d = state.data;
    if (!state.symbol) return "个股详情";
    var name = d && d.header ? d.header.name_zh || d.header.name_en : "";
    return state.symbol + " 详情" + (name ? " · " + name : "");
  }

  /* ---------- 渲染 ---------- */

  function section(id, heading, body, extraClass) {
    return (
      '<section class="panel sd-block ' +
      (extraClass || "") +
      '" id="' +
      id +
      '"><h2>' +
      esc(heading) +
      "</h2>" +
      body +
      "</section>"
    );
  }

  function noneP(text) {
    return '<p class="sd-none">' + esc(text || "暂无") + "</p>";
  }

  function renderHeader(d) {
    var h = d.header || {};
    var tags = (h.tags || [])
      .map(function (t) {
        return '<span class="pill">' + esc(t) + "</span>";
      })
      .join("");
    var conn = d.connected
      ? '<span class="pill on">已连接</span>'
      : '<span class="pill hot" title="' + esc(d.connection_zh) + '">未连接</span>';
    return (
      '<header class="sd-head" id="stock-sec-header">' +
      '<button type="button" class="btn sd-back" id="stock-back">← 返回</button>' +
      '<div class="sd-title"><h1><span class="sd-sym">' +
      esc(d.symbol) +
      "</span>" +
      (h.name_zh ? ' <span class="sd-name-zh">' + esc(h.name_zh) + "</span>" : "") +
      (h.name_en ? ' <span class="sd-name-en">' + esc(h.name_en) + "</span>" : "") +
      "</h1>" +
      '<div class="sd-tags">' +
      tags +
      conn +
      "</div></div>" +
      '<p class="sd-updated muted">' +
      esc(d.connected ? "" : d.connection_zh) +
      (d.connected ? "" : "<br>") +
      "刷新于 " +
      esc(hkTime(d.generated_at)) +
      "</p></header>"
    );
  }

  function quoteMetric(label, value) {
    return (
      '<span class="sd-qm"><span class="sd-q-label">' +
      esc(label) +
      '</span><span class="sd-q-val mono">' +
      value +
      "</span></span>"
    );
  }

  function changeParts(q) {
    var change = num(q.change);
    if (change === null) return "";
    var cls = pnlClass(change);
    var sign = change > 0 ? "+" : "";
    return (
      '<span class="sd-change sd-change-amt mono ' + cls + '">' + sign + esc(money(change)) + "</span>" +
      '<span class="sd-change sd-change-pct mono ' + cls + '">（' + sign + esc(pct(q.change_pct, 2)) + "）</span>"
    );
  }

  function loadQuoteCollapsed() {
    try {
      return root.localStorage.getItem(QUOTE_COLLAPSE_KEY) === "1";
    } catch (err) {
      return false;
    }
  }

  function saveQuoteCollapsed(collapsed) {
    try {
      root.localStorage.setItem(QUOTE_COLLAPSE_KEY, collapsed ? "1" : "0");
    } catch (err) {
      /* 写不进时只在这次打开里记住，所有股票仍共用这一份 */
    }
  }

  function loadMinStyle() {
    try {
      return root.localStorage.getItem(MIN_STYLE_KEY) === "line" ? "line" : "candle";
    } catch (err) {
      return "candle";
    }
  }

  function saveMinStyle(style) {
    try {
      root.localStorage.setItem(MIN_STYLE_KEY, style === "line" ? "line" : "candle");
    } catch (err) {
      /* 写不进时只在这次打开里记住 */
    }
  }

  function renderQuote(d) {
    var q = d.quote || {};
    var collapsed = !!state.quoteCollapsed;
    var badgeCls = q.status === "live" || q.status === "frozen" ? "on" : q.status === "delayed" ? "warn" : "hot";
    var last = num(q.last);
    var price = '<span class="sd-price mono">' + (last === null ? "暂无" : esc(money(last))) + "</span>";
    var change = changeParts(q);
    var extMetric = quoteMetric(q.ext_session_zh || "夜盘", esc(money(q.ext_last)));
    var main = collapsed
      ? '<span class="sd-sym">' + esc(d.symbol) + "</span>" + price + change + extMetric
      : '<h2 class="sd-quote-title">当前行情</h2>' +
        price +
        change +
        '<span class="pill ' + badgeCls + ' sd-md">行情：' + esc(q.status_zh || "无") + "</span>" +
        expectedRangeHtml(q.expected_range) +
        quoteMetric("买价", esc(money(q.bid))) +
        quoteMetric("卖价", esc(money(q.ask))) +
        quoteMetric("今开", esc(money(q.open))) +
        quoteMetric("最高", esc(money(q.high))) +
        quoteMetric("最低", esc(money(q.low))) +
        quoteMetric("成交量", esc(bigCount(q.volume))) +
        quoteMetric("昨收", esc(money(q.prev_close))) +
        extMetric +
        quoteMetric("90 日均量", esc(bigCount(q.avg_volume_90d))) +
        quoteMetric("52 周最高", esc(money(q.high_52w))) +
        quoteMetric("52 周最低", esc(money(q.low_52w)));
    var note = q.price_note ? '<p class="sd-note">' + esc(q.price_note) + "</p>" : "";
    var foot =
      '<p class="sd-source">' +
      esc(q.source_zh || "") +
      (q.hilo_source ? "；52 周高低：" + esc(q.hilo_source) : "") +
      (q.updated_at ? "；最近一笔 " + esc(hkTime(q.updated_at)) : "") +
      (q.error ? '；<span class="sd-err">' + esc(q.error) + "</span>" : "") +
      "</p>";
    var extra = collapsed ? "" : '<div class="sd-quote-extra">' + note + foot + "</div>";
    var toggle =
      '<button type="button" class="sd-quote-toggle" id="sd-quote-toggle" aria-expanded="' +
      (collapsed ? "false" : "true") + '">' + (collapsed ? "展开" : "收起") + "</button>";
    return (
      '<section class="panel sd-block sd-quote' + (collapsed ? " is-collapsed" : "") +
      '" id="stock-sec-quote"><div class="sd-quote-bar"><div class="sd-quote-main">' +
      main + "</div>" + toggle + "</div>" + extra + "</section>"
    );
  }

  function expectedRangeHtml(r) {
    if (!r) return "";
    var tip = esc(r.title || r.hint || "");
    if (!r.ok) {
      return '<span class="sd-range" title="' + tip + '"><span class="sd-range-k">今日预期</span> <span class="mono">—</span></span>';
    }
    return (
      '<span class="sd-range" title="' + tip + '"><span class="sd-range-k">今日预期</span> ' +
      '<span class="mono">±1σ ' + esc(r.text1) + "</span> <span class=\"sd-range-p\">≈68%</span> " +
      '<span class="mono">±2σ ' + esc(r.text2) + "</span> <span class=\"sd-range-p\">≈95%</span></span>"
    );
  }

  function loadChartPref() {
    try {
      var raw = JSON.parse(root.sessionStorage.getItem(PREF_KEY) || "{}");
      if (raw.view) state.chartView = raw.view;
      if (raw.overlay) state.overlay = raw.overlay;
      if (raw.sub) state.sub = raw.sub;
    } catch (err) {
      /* 读不到偏好就用日 K */
    }
  }

  function saveChartPref() {
    try {
      root.sessionStorage.setItem(
        PREF_KEY,
        JSON.stringify({ view: state.chartView, overlay: state.overlay, sub: state.sub })
      );
    } catch (err) {
      /* 无 sessionStorage 时只在本次页面里记住 */
    }
  }

  function loadRthOnly() {
    state.rthOnly = false;
    try {
      state.rthOnly = root.localStorage.getItem(RTH_ONLY_KEY) === "1";
    } catch (err) {
      state.rthOnly = false;
    }
  }

  function saveRthOnly() {
    try {
      root.localStorage.setItem(RTH_ONLY_KEY, state.rthOnly ? "1" : "0");
    } catch (err) {
      /* 无 localStorage 时只在本次页面里记住 */
    }
  }

  function chartQuery() {
    var q = "?chart=" + encodeURIComponent(state.chartView || "day");
    var view = state.chartView || "day";
    var daily = view === "day" || view === "week" || view === "month";
    if (!daily && !state.rthOnly) q += "&rth=0";
    return q;
  }

  function defaultCount(style, view, n) {
    if (!n) return 0;
    if (style === "line" || view === "day" || view === "week" || view === "month") return n;
    return Math.min(n, 120);
  }

  function windowOf(bars, style) {
    var n = bars.length;
    var view = state.chartView || "day";
    var def = defaultCount(style, view, n);
    var z = state.zoom && state.zoom.view === view ? state.zoom : null;
    var count = z ? z.count : def;
    count = Math.max(Math.min(20, n), Math.min(n, count || n));
    var follow = !z || z.end == null || z.end >= (z.n || n);
    var end = follow ? n : Math.max(count, Math.min(n, z.end));
    return { start: end - count, end: end, count: count, n: n };
  }

  function setZoom(dir, bars, style) {
    var w = windowOf(bars, style);
    if (!w.n) return;
    if (dir === "reset") {
      state.zoom = null;
      return;
    }
    var count = w.count;
    if (dir === "in") count = Math.max(20, Math.round(count * 0.7));
    if (dir === "out") count = Math.min(w.n, Math.max(count + 1, Math.round(count / 0.7)));
    state.zoom = { view: state.chartView, count: count, end: w.end, n: w.n };
  }

  function chartCtx() { return { symbol: state.symbol, overlay: state.overlay || "ma", sub: state.sub || "vol" }; }
  function priceToY(v, m) { return root.StockDetailChart.priceToY(v, m); }
  function yToPrice(sy, m) { return root.StockDetailChart.yToPrice(sy, m); }
  function slotToX(slot, m) { return root.StockDetailChart.slotToX(slot, m); }
  function xToSlot(sx, m) { return root.StockDetailChart.xToSlot(sx, m); }
  function clipSegment(x0, y0, x1, y1, minX, minY, maxX, maxY) { return root.StockDetailChart.clipSegment(x0, y0, x1, y1, minX, minY, maxX, maxY); }
  function chartSvg(bars, chart, i0, box) { return root.StockDetailChart.chartSvg(bars, chart, i0, box, chartCtx()); }
  function readout(b, chart) { return root.StockDetailChart.readout(b, chart, chartCtx()); }
  function legendHtml(chart) { return root.StockDetailChart.legendHtml(chart, chartCtx()); }

  function toolButtons(items, attr, current) {
    return (items || [])
      .map(function (item) {
        var on = item.id === current;
        return (
          '<button type="button" class="sd-chart-btn' + (on ? " is-on" : "") + '" data-' + attr + '="' + esc(item.id) +
          '" aria-pressed="' + (on ? "true" : "false") + '">' + esc(item.label) + "</button>"
        );
      })
      .join("");
  }

  function activeGroup(c, active) {
    var views = (c && c.views) || [];
    for (var i = 0; i < views.length; i++) {
      if (views[i].id === active) return views[i].group;
    }
    return c && c.view === active ? c.group || "" : "";
  }

  function chartViewPack(d) {
    var c = (d && d.chart) || {};
    var active = state.chartView || c.view || "day";
    var matched = !c.view || c.view === active;
    var bars = matched ? c.bars || [] : [];
    var group = activeGroup(c, active);
    var baseStyle = matched ? c.style || "candle" : "candle";
    var style = group === "min" && state.minStyle === "line" ? "line" : baseStyle;
    var draw = c;
    if (style !== (c.style || "")) {
      draw = {};
      for (var k in c) {
        if (Object.prototype.hasOwnProperty.call(c, k)) draw[k] = c[k];
      }
      draw.style = style;
      if (group) draw.group = group;
    }
    var win = windowOf(bars, style);
    return {
      c: c,
      active: active,
      matched: matched,
      group: group,
      style: style,
      draw: draw,
      win: win,
      vis: bars.slice(win.start, win.end),
    };
  }

  function minStyleButtons() {
    var lineOn = state.minStyle === "line";
    return (
      '<button type="button" class="sd-chart-btn' + (lineOn ? " is-on" : "") + '" data-min-style="line" aria-pressed="' +
      (lineOn ? "true" : "false") + '">折线</button>' +
      '<button type="button" class="sd-chart-btn' + (lineOn ? "" : " is-on") + '" data-min-style="candle" aria-pressed="' +
      (lineOn ? "false" : "true") + '">K线</button>' +
      '<span class="sd-chart-gap"></span>'
    );
  }

  function renderChart(d) {
    var pack = chartViewPack(d);
    state.chartPack = pack;
    var c = pack.c;
    var style = pack.style;
    var groups = ["line", "k", "min"];
    var viewBtns = groups
      .map(function (g) {
        return toolButtons(
          (c.views || []).filter(function (v) { return v.group === g; }),
          "view",
          pack.active
        );
      })
      .filter(Boolean)
      .join('<span class="sd-chart-gap"></span>');
    var indBtns = "";
    if (pack.group === "min") indBtns += minStyleButtons();
    if (style !== "line") indBtns += toolButtons(c.overlays || [], "overlay", state.overlay || "ma");
    indBtns += toolButtons(c.subs || [], "sub", state.sub || "vol");
    indBtns +=
      '<button type="button" class="sd-chart-btn" data-zoom="in">放大</button>' +
      '<button type="button" class="sd-chart-btn" data-zoom="out">缩小</button>' +
      '<button type="button" class="sd-chart-btn" data-zoom="reset">复位</button>';
    if (style === "line" || pack.group === "min" || pack.active === "intraday" || pack.active === "d5") {
      indBtns +=
        '<button type="button" class="sd-chart-btn' + (state.rthOnly ? " is-on" : "") + '" data-toggle-rth="1" aria-pressed="' +
        (state.rthOnly ? "true" : "false") + '">只看盘中</button>';
    }
    var head =
      '<div class="sd-chart-tools" role="toolbar" aria-label="走势图周期">' + viewBtns + "</div>" +
      '<div class="sd-chart-tools" role="toolbar" aria-label="走势图指标">' + indBtns + "</div>" +
      '<div class="sd-chart-head"><span>' + esc((pack.matched && c.range_zh) || "走势图") + "</span>" + legendHtml(pack.matched ? pack.draw : { style: style }) + "</div>";
    var note = "";
    if (!pack.matched) note = "正在切换周期…";
    else if (c.message) note = c.message;
    else if (c.note) note = c.note;
    var msg = note ? '<p class="sd-note' + (c.status === "error" ? " sd-err" : "") + '">' + esc(note) + "</p>" : "";
    var body = "";
    if (pack.vis.length) {
      body =
        '<p class="sd-readout mono" id="sd-readout">' + readout(pack.vis[pack.vis.length - 1], pack.draw) + "</p>" +
        '<div class="sd-chart-slot" id="sd-chart-slot"></div>';
    } else {
      body = noneP(!pack.matched || c.status === "loading" ? (c.label || "这个周期") + "加载中…" : "暂无" + (c.label || "走势"));
    }
    var foot =
      '<p class="sd-source">' + esc(c.source_zh || "") + (c.fetched_at ? "；取于 " + esc(hkTime(c.fetched_at, true)) : "") +
      (c.overnight_note ? "<br>" + esc(c.overnight_note) : "") +
      "<br>" + esc(c.volume_note || "") + "</p>";
    return section("stock-sec-chart", "走势图", head + msg + body + foot);
  }
  function table(headers, rows) {
    return (
      '<div class="sd-table-wrap"><table class="list-table sd-table"><thead><tr>' +
      headers
        .map(function (h) {
          return '<th class="' + (h[1] || "") + '">' + esc(h[0]) + "</th>";
        })
        .join("") +
      "</tr></thead><tbody>" +
      rows.join("") +
      "</tbody></table></div>"
    );
  }

  function td(html, cls) {
    return '<td class="' + (cls || "") + '">' + html + "</td>";
  }

  function sub(id, heading, count, body) {
    return (
      '<div class="sd-sub" id="' + id + '"><h3>' + esc(heading) +
      (count ? ' <span class="muted">' + count + "</span>" : "") + "</h3>" + body + "</div>"
    );
  }

  function optionContractLabel(p) {
    var fn = LT().optionLabel;
    if (typeof fn === "function") {
      var label = fn(p);
      if (label) return label;
    }
    return p.contract_label || p.local_symbol || p.symbol || "—";
  }

  function renderHoldings(d) {
    var h = d.holdings || {};
    var stocks = h.stocks || [];
    var opts = h.options || [];
    var orders = h.orders || [];
    var execs = h.executions || [];
    var drafts = h.drafts || [];
    var NUM = "num mono";
    var stockHtml = stocks.length
      ? table(
          [["数量", NUM], ["平均成本", NUM], ["市价", NUM], ["成本金额", NUM], ["市值", NUM], ["未实现盈亏", NUM], ["未实现盈亏%", NUM], ["当日盈亏", NUM], ["占净值", NUM]],
          stocks.map(function (p) {
            return (
              "<tr>" + td(trunc(p.qty, 0), NUM) + td(esc(money(p.avg_cost)), NUM) +
              td(esc(money(p.market_price)) + (p.delayed ? ' <span class="pill warn">延时</span>' : ""), NUM) +
              td(trunc(p.cost_amount), NUM) + td(trunc(p.market_value), NUM) +
              td(trunc(p.unrealized_pnl), NUM + " " + pnlClass(p.unrealized_pnl)) +
              td(esc(pct(p.unrealized_pnl_pct, 1)), NUM + " " + pnlClass(p.unrealized_pnl_pct)) +
              td(p.daily_pnl == null ? "—" : trunc(p.daily_pnl), NUM + " " + pnlClass(p.daily_pnl)) +
              td(esc(pct(p.weight_pct, 1)), NUM) + "</tr>"
            );
          })
        )
      : noneP(d.connected ? "没有持有正股" : "暂无（未连接 IB Gateway）");
    var optHtml = opts.length
      ? table(
          [["合约", ""], ["到期", ""], ["行权价", NUM], ["方向", ""], ["数量", NUM], ["市价", NUM], ["成本金额", NUM], ["市值", NUM], ["未实现盈亏", NUM], ["Delta", NUM], ["操作", ""]],
          opts.map(function (p) {
            var mult = Number(p.multiplier || 100);
            var rawAvg = Number(p.avg_cost || 0);
            var avgPx = mult > 0 ? rawAvg / mult : rawAvg;
            var acts = '<span class="pos-acts">'
              + '<button type="button" class="btn" data-sd-act="close" data-symbol="' + esc(p.symbol || d.symbol) + '" data-expiry="' + esc(p.expiry || "") + '" data-strike="' + esc(p.strike) + '" data-right="' + esc(p.right) + '" data-qty="' + esc(p.qty) + '" data-avg="' + esc(avgPx) + '" data-pnl="' + esc(p.unrealized_pnl || 0) + '" data-mkt="' + esc(p.market_price || 0) + '">平仓</button> '
              + '<button type="button" class="btn" data-sd-act="oca" data-symbol="' + esc(p.symbol || d.symbol) + '" data-expiry="' + esc(p.expiry || "") + '" data-strike="' + esc(p.strike) + '" data-right="' + esc(p.right) + '" data-qty="' + esc(p.qty) + '" data-avg="' + esc(avgPx) + '" data-pnl="' + esc(p.unrealized_pnl || 0) + '" data-mkt="' + esc(p.market_price || 0) + '">OCA</button> '
              + '<button type="button" class="btn" data-sd-act="roll" data-symbol="' + esc(p.symbol || d.symbol) + '" data-expiry="' + esc(p.expiry || "") + '" data-strike="' + esc(p.strike) + '" data-right="' + esc(p.right) + '" data-qty="' + esc(p.qty) + '" data-avg="' + esc(avgPx) + '" data-pnl="' + esc(p.unrealized_pnl || 0) + '" data-mkt="' + esc(p.market_price || 0) + '">展期</button>'
              + "</span>";
            return (
              "<tr>" + td('<span title="' + esc(p.local_symbol || p.contract_label || "") + '">' + esc(optionContractLabel(p)) + "</span>", "mono") + td(esc(p.expiry || "—")) +
              td(esc(money(p.strike)), NUM) + td(esc(p.right === "CALL" ? "看涨" : p.right === "PUT" ? "看跌" : p.right || "—")) +
              td(trunc(p.qty, 0), NUM) + td(esc(money(p.market_price)), NUM) + td(trunc(p.cost_amount), NUM) +
              td(trunc(p.market_value), NUM) + td(trunc(p.unrealized_pnl), NUM + " " + pnlClass(p.unrealized_pnl)) +
              td(p.delta == null ? "—" : esc(Number(p.delta).toFixed(2)), NUM) + td(acts) + "</tr>"
            );
          })
        )
      : noneP(d.connected ? "没有这只股票的期权持仓" : "暂无（未连接 IB Gateway）");
    var orderHtml = orders.length
      ? table(
          [["IB 单号", "mono"], ["方向", ""], ["数量", NUM], ["已成交", NUM], ["限价", NUM], ["状态", ""], ["对应草稿", ""]],
          orders.map(function (o) {
            return (
              "<tr>" + td(esc(o.ib_order_id), "mono") + td(sideZh(o.side)) + td(trunc(o.qty, 0), NUM) + td(trunc(o.filled, 0), NUM) +
              td(esc(money(o.limit_price)), NUM) + td(statusZh(o.status)) + td(esc(o.match_zh || "—")) + "</tr>"
            );
          })
        )
      : noneP(d.connected ? "没有挂单" : "暂无（未连接 IB Gateway）");
    var execHtml = execs.length
      ? table(
          [["时间", ""], ["方向", ""], ["数量", NUM], ["成交价", NUM], ["IB 单号", "mono"]],
          execs.map(function (e) {
            return (
              "<tr>" + td(esc(execTime(e.time))) + td(sideZh(e.side)) +
              td(trunc(e.qty, 0), NUM) + td(esc(money(e.price)), NUM) + td(esc(e.ib_order_id), "mono") + "</tr>"
            );
          })
        )
      : noneP(d.connected ? "今天没有成交" : "暂无（未连接 IB Gateway）");
    var draftHtml = drafts.length
      ? table(
          [["状态", ""], ["方向", ""], ["数量", NUM], ["类型", ""], ["限价", NUM], ["理由", ""], ["创建", ""]],
          drafts.map(function (r) {
            return (
              "<tr>" + td(esc(r.state_zh || r.state)) + td(sideZh(r.side)) + td(trunc(r.qty, 0), NUM) + td(esc(r.order_type || "—")) +
              td(esc(money(r.limit_price)), NUM) + td('<span class="sd-reason" title="' + esc(r.reason) + '">' + esc(r.reason || "—") + "</span>") +
              td(esc(hkTime(r.created_at, true) || "—")) + "</tr>"
            );
          })
        )
      : noneP("没有草稿");
    var body =
      '<p class="sd-note">' + esc(h.note || "") + ' <a href="#drafts">去草稿页</a></p>' +
      sub("stock-sec-stocks", "正股", stocks.length, stockHtml) +
      sub("stock-sec-options", "期权", opts.length, optHtml) +
      sub("stock-sec-orders", "挂单", orders.length, orderHtml) +
      sub("stock-sec-executions", "最近一个美股交易日成交", execs.length, execHtml) +
      sub("stock-sec-drafts", "草稿", drafts.length, draftHtml);
    return section("stock-sec-holdings", "我的持仓", body);
  }

  function rowsDl(rows) {
    return (
      '<dl class="sd-dl">' +
      (rows || [])
        .map(function (r) {
          var val = esc(r.value);
          if (r.href) val = '<a href="' + esc(r.href) + '" target="_blank" rel="noopener noreferrer">' + val + "</a>";
          if (r.kind === "score" && !r.empty) val = '<span class="' + esc(r.score_css || "") + '">' + val + "</span>";
          var tag = r.tag ? ' <span class="sd-tag">' + esc(r.tag) + "</span>" : "";
          var note = r.note ? ' <span class="score-low">' + esc(r.note) + "</span>" : "";
          return (
            '<div class="sd-dl-row' + (r.kind === "long" ? " sd-long" : "") + '"><dt>' + esc(r.label) + "</dt><dd" +
            (r.empty ? ' class="sd-empty"' : "") + ">" + val + tag + note + "</dd></div>"
          );
        })
        .join("") +
      "</dl>"
    );
  }

  function renderCompany(d) {
    var c = d.company || {};
    var src = (c.sources || []).length ? "来源：" + c.sources.map(esc).join("；") : "来源：暂无";
    return section(
      "stock-sec-company",
      "公司概况",
      rowsDl(c.rows) + '<p class="sd-source">' + src + "<br>" + esc(c.translated_note || "") + "</p>"
    );
  }

  function renderPicks(d) {
    var p = d.picks || {};
    if (!p.in_picks) {
      return section("stock-sec-picks", "选股评分与入选理由", noneP(p.message || "不在当前选股名单里。"));
    }
    var rows = (p.rows || []).map(function (r) {
      if (r.kind === "score") r.score_css = p.score_css;
      return r;
    });
    var links = (p.sources || [])
      .map(function (u) {
        return '<li><a href="' + esc(u) + '" target="_blank" rel="noopener noreferrer">' + esc(u) + "</a></li>";
      })
      .join("");
    var body =
      rowsDl(rows) +
      '<div class="sd-dl-row sd-long"><dt>来源链接</dt><dd>' + (links ? '<ul class="sd-links">' + links + "</ul>" : "暂无") + "</dd></div>" +
      '<p class="sd-source">选股名单数据截至 ' + esc(p.data_as_of || "—") + '。<a href="#picks">回选股页</a></p>';
    return section("stock-sec-picks", "选股评分与入选理由", body);
  }

  function render() {
    var box = container();
    if (!box) return;
    var d = state.data;
    if (!state.symbol) {
      box.innerHTML = noneP("没有指定代码。请在持仓、选股等列表里点代码进入。");
      return;
    }
    if (!d) {
      box.innerHTML =
        '<header class="sd-head"><button type="button" class="btn sd-back" id="stock-back">← 返回</button>' +
        '<div class="sd-title"><h1><span class="sd-sym">' + esc(state.symbol) + "</span></h1></div></header>" +
        noneP(state.error || "加载中…");
      return;
    }
    var keep = box.closest(".page") ? box.closest(".page").scrollTop : 0;
    box.innerHTML =
      renderHeader(d) +
      (state.error ? '<p class="warnbar">' + esc(state.error) + "</p>" : "") +
      '<div class="sd-top">' + renderQuote(d) + renderChart(d) + "</div>" +
      renderHoldings(d) +
      '<div class="sd-grid">' + renderCompany(d) + renderPicks(d) + "</div>";
    var page = box.closest(".page");
    if (page) page.scrollTop = keep;
    resizeChart();
    bindChart(d);
    watchChartResize();
    root.document.title = title();
    if (!state.scrolled && state.section) {
      state.scrolled = true;
      var target = root.document.getElementById("stock-sec-" + state.section);
      if (target && target.scrollIntoView) target.scrollIntoView({ block: "start" });
      if (target) target.classList.add("sd-focus");
    }
  }

  /* 容器宽度变了就按像素重画。收起/展开会整页重画，画完再量一次。 */
  function resizeChart(force) {
    var slot = root.document.getElementById("sd-chart-slot");
    var pack = state.chartPack;
    if (!slot || !pack || !pack.vis || !pack.vis.length) return false;
    var w = Math.round(slot.clientWidth);
    var h = Math.round(slot.clientHeight);
    if (w < 40 || h < 40) {
      if (slot.querySelector("#sd-chart")) return false;
      w = (state.chartPx && state.chartPx.w) || 1000;
      h = (state.chartPx && state.chartPx.h) || 520;
    }
    var prev = state.chartPx;
    if (!force && prev && slot.querySelector("#sd-chart") && Math.abs(prev.w - w) < 2 && Math.abs(prev.h - h) < 2) return false;
    state.chartPx = { w: w, h: h };
    slot.innerHTML = chartSvg(pack.vis, pack.draw, pack.win.start, state.chartPx);
    return true;
  }

  function watchChartResize() {
    var slot = root.document.getElementById("sd-chart-slot");
    if (!slot || !root.ResizeObserver) return;
    if (!state.chartObs) {
      state.chartObs = new root.ResizeObserver(function () {
        if (state.chartFitting || !state.data) return;
        state.chartFitting = true;
        try {
          if (resizeChart()) bindChart(state.data);
        } finally {
          state.chartFitting = false;
        }
      });
    }
    if (state.chartObsEl !== slot) {
      if (state.chartObsEl) {
        try {
          state.chartObs.unobserve(state.chartObsEl);
        } catch (err) {
          /* 旧节点已经拆掉 */
        }
      }
      state.chartObs.observe(slot);
      state.chartObsEl = slot;
    }
  }

  function bindChart(d) {
    var svg = root.document.getElementById("sd-chart");
    var hit = root.document.getElementById("sd-hit");
    var out = root.document.getElementById("sd-readout");
    var cross = root.document.getElementById("sd-cross");
    var crossY = root.document.getElementById("sd-cross-y");
    var all = (d.chart && d.chart.bars) || [];
    if (!svg || !hit || !out || !all.length) return;
    var step = Number(svg.getAttribute("data-step")) || 1;
    var plotL = Number(svg.getAttribute("data-plotl")) || 0;
    var plotW = Number(svg.getAttribute("data-plotw")) || 1000;
    var i0 = Number(svg.getAttribute("data-i0")) || 0;
    var count = Number(svg.getAttribute("data-count")) || all.length;
    var bars = all.slice(i0, i0 + count);
    var chart = (state.chartPack && state.chartPack.draw) || d.chart || {};
    function show(i) {
      i = Math.max(0, Math.min(bars.length - 1, i));
      out.innerHTML = readout(bars[i], chart);
      var cx = plotL + step * i + step / 2;
      cx = Math.max(plotL, Math.min(plotL + plotW, cx));
      cross.setAttribute("x1", cx);
      cross.setAttribute("x2", cx);
      cross.setAttribute("visibility", "visible");
      return i;
    }
    hit.addEventListener("mousemove", function (e) {
      if (state.drag) return;
      var rect = svg.getBoundingClientRect();
      var vbW = Number(svg.getAttribute("data-w")) || 1000;
      var vx = ((e.clientX - rect.left) / Math.max(rect.width, 1)) * vbW;
      var i = Math.floor((vx - plotL) / step);
      show(i);
      if (crossY) {
        var vy = ((e.clientY - rect.top) / Math.max(rect.height, 1)) * Number(svg.getAttribute("viewBox").split(" ")[3] || 1);
        crossY.setAttribute("y1", vy);
        crossY.setAttribute("y2", vy);
        crossY.setAttribute("visibility", "visible");
      }
    });
    hit.addEventListener("mouseleave", function () {
      if (state.drag) return;
      out.innerHTML = readout(bars[bars.length - 1], chart);
      cross.setAttribute("visibility", "hidden");
      if (crossY) crossY.setAttribute("visibility", "hidden");
    });
    hit.addEventListener("mousedown", function (e) {
      if (e.button !== 0) return;
      var rect = svg.getBoundingClientRect();
      var w = windowOf(all, chart.style || "candle");
      state.drag = { x: e.clientX, end: w.end, count: w.count, n: w.n, plotW: rect.width || 1, view: state.chartView };
    });
    hit.addEventListener("wheel", function (e) {
      if (!e.deltaY) return;
      e.preventDefault();
      setZoom(e.deltaY > 0 ? "out" : "in", all, chart.style || "candle");
      render();
    }, { passive: false });
  }

  /* ---------- 取数：首次快照，之后走 SSE ---------- */

  function chartLoading() {
    var c = state.data && state.data.chart;
    return !!(c && c.status === "loading");
  }

  function applyLiveBar(chart, bar) {
    if (!chart || !bar || !chart.bars || !chart.bars.length) return false;
    var last = chart.bars[chart.bars.length - 1];
    if (!last) return false;
    if (String(last.date || "") === String(bar.date || "") && String(last.time || "") === String(bar.time || "")) {
      last.close = bar.close;
      if (bar.high != null) last.high = bar.high;
      if (bar.low != null) last.low = bar.low;
      if (bar.chg != null) last.chg = bar.chg;
      if (bar.chg_pct != null) last.chg_pct = bar.chg_pct;
      return true;
    }
    if (!bar.append) return false;
    var next = {};
    for (var k in bar) {
      if (k === "append" || !Object.prototype.hasOwnProperty.call(bar, k)) continue;
      next[k] = bar[k];
    }
    chart.bars.push(next);
    return true;
  }

  function paintHoldings() {
    var old = root.document.getElementById("stock-sec-holdings");
    if (!old || !state.data) return false;
    var wrap = root.document.createElement("div");
    wrap.innerHTML = renderHoldings(state.data);
    var next = wrap.firstElementChild;
    if (!next) return false;
    old.replaceWith(next);
    return true;
  }

  function paintQuote() {
    var old = root.document.getElementById("stock-sec-quote");
    if (!old || !state.data) return false;
    var wrap = root.document.createElement("div");
    wrap.innerHTML = renderQuote(state.data);
    var next = wrap.firstElementChild;
    if (!next) return false;
    old.replaceWith(next);
    return true;
  }

  function redrawChart() {
    if (!state.data) return false;
    state.chartPack = chartViewPack(state.data);
    if (!state.chartPack.vis || !state.chartPack.vis.length) return false;
    var slot = root.document.getElementById("sd-chart-slot");
    if (!slot) return false;
    resizeChart(true);
    bindChart(state.data);
    var out = root.document.getElementById("sd-readout");
    if (out) out.innerHTML = readout(state.chartPack.vis[state.chartPack.vis.length - 1], state.chartPack.draw);
    return true;
  }

  function isDeskHandled() {
    var b = root.document && root.document.body;
    return !!(b && b.classList && b.classList.contains("desk-body") && root.document.getElementById("vStock"));
  }

  function applyPush(msg) {
    if (isDeskHandled()) return;
    if (!msg || !state.data || msg.symbol !== state.symbol) return;
    if (msg.quote) state.data.quote = msg.quote;
    if (msg.holdings) state.data.holdings = msg.holdings;
    var view = state.chartView || "day";
    var chartTouched = false;
    if (msg.chart && msg.chart.view === view) {
      state.data.chart = msg.chart;
      chartTouched = true;
    }
    if (msg.quote && msg.quote.last != null && state.data.chart) {
      var nextLive = num(msg.quote.last);
      if (nextLive !== null && nextLive > 0 && state.data.chart.live_price !== nextLive) {
        state.data.chart.live_price = nextLive;
        chartTouched = true;
      }
    }
    if (msg.live_bar && msg.chart_view === view && state.data.chart) {
      if (applyLiveBar(state.data.chart, msg.live_bar)) chartTouched = true;
    }
    if (!isActive()) {
      schedule();
      return;
    }
    var slot = root.document.getElementById("sd-chart-slot");
    if (chartTouched && !slot) {
      render();
    } else {
      if (!paintQuote()) render();
      else {
        paintHoldings();
        if (chartTouched) redrawChart();
      }
    }
    schedule();
  }

  function setStreamLive(live) {
    if (isDeskHandled()) return;
    state.streamLive = !!live;
    schedule();
  }

  function releaseWatch() {
    var fetchFn = root.fetch;
    var sym = state.symbol;
    if (!fetchFn || !sym) return;
    fetchFn("/api/stock/watch?symbol=" + encodeURIComponent(sym), {
      method: "DELETE",
      credentials: "same-origin",
      headers: (global.DeskCore && global.DeskCore.csrfToken && global.DeskCore.csrfToken()) ? { Accept: "application/json", "X-CSRF-Token": global.DeskCore.csrfToken() } : { Accept: "application/json" },
      keepalive: true,
    }).catch(function () {});
  }

  function life() {
    return root.PageLifecycle || null;
  }

  function stashBars() {
    var api = life();
    var data = state.data;
    if (!api || !data || !state.symbol) return;
    var bars = (data.chart && data.chart.bars) || data.bars || [];
    if (!bars.length) return;
    api.cache("bars").set(state.symbol + "|" + (state.chartView || "day"), bars.slice());
  }

  function destroyChart() {
    if (state.chartObs) {
      try {
        state.chartObs.disconnect();
      } catch (err) {}
      state.chartObs = null;
    }
    state.chartObsEl = null;
    var slot = root.document.getElementById("sd-chart-slot");
    if (slot) {
      while (slot.firstChild) slot.removeChild(slot.firstChild);
    }
    state.chartPack = null;
    state.chartPx = null;
  }

  function dropArrays() {
    var data = state.data;
    if (data) {
      if (data.chart && Array.isArray(data.chart.bars)) data.chart.bars.length = 0;
      if (Array.isArray(data.bars)) data.bars.length = 0;
      state.data = null;
    }
    state.chartPack = null;
  }

  function leaveStock() {
    if (state.left) return;
    state.left = true;
    if (state.timer) root.clearTimeout(state.timer);
    state.timer = null;
    stashBars();
    if (state.symbol) releaseWatch();
    destroyChart();
    dropArrays();
    state.symbol = "";
  }

  function armStockScope() {
    var api = life();
    if (!api) return;
    var sc = api.scope("stock");
    if (sc._armed) return;
    sc._armed = true;
    sc.track(function () {
      leaveStock();
    });
    sc.chart({
      destroy: function () {
        destroyChart();
      },
    });
  }

  function schedule() {
    if (state.timer) root.clearTimeout(state.timer);
    state.timer = null;
    if (!state.symbol || !isActive()) return;
    if (life() && life().hidden()) return;
    if (!state.data || chartLoading()) {
      state.timer = root.setTimeout(load, POLL_LOADING_MS);
      return;
    }
    if (state.streamLive === false) state.timer = root.setTimeout(load, STREAM_DOWN_MS);
  }

  function load() {
    if (!state.symbol) {
      render();
      return;
    }
    var seq = ++state.seq;
    var sym = state.symbol;
    root
      .fetch("/api/stock/" + encodeURIComponent(sym) + chartQuery(), { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (resp) {
        return resp.json().then(function (body) {
          return { status: resp.status, body: body };
        });
      })
      .then(function (res) {
        if (seq !== state.seq || sym !== state.symbol) return;
        if (!res.body || !res.body.ok) {
          state.error = (res.body && res.body.error) || "取不到详情数据";
        } else {
          state.error = "";
          state.data = res.body;
        }
        render();
        schedule();
      })
      .catch(function () {
        if (seq !== state.seq) return;
        state.error = "面板连接中断，稍后自动重试";
        render();
        schedule();
      });
  }

  function onRoute() {
    if (isDeskHandled()) return;
    var parsed = parseHash();
    if (!parsed) {
      leaveStock();
      if (life()) life().release("stock");
      return;
    }
    var changed = parsed.symbol !== state.symbol;
    if (changed && state.symbol) {
      stashBars();
      releaseWatch();
      dropArrays();
    }
    if (changed) {
      state.error = "";
      var page = root.document.getElementById("page-stock");
      if (page) page.scrollTop = 0;
    }
    state.left = false;
    armStockScope();
    state.symbol = parsed.symbol;
    state.section = parsed.section;
    state.scrolled = false;
    root.document.title = title();
    render();
    load();
  }

  function goBack() {
    var from = "";
    try {
      from = root.sessionStorage.getItem(BACK_KEY) || "";
    } catch (err) {
      from = "";
    }
    if (from && root.history.length > 1) root.history.back();
    else root.location.hash = "#positions";
  }

  function boot() {
    if (isDeskHandled()) return;
    root.document.addEventListener("click", function (e) {
      var t = e.target;
      if (!t || !t.closest) return;
      if (t.closest("#stock-back")) {
        e.preventDefault();
        goBack();
        return;
      }
      if (t.closest("#sd-quote-toggle")) {
        e.preventDefault();
        state.quoteCollapsed = !state.quoteCollapsed;
        saveQuoteCollapsed(state.quoteCollapsed);
        render();
        return;
      }
      var chartBtn = t.closest(".sd-chart-btn");
      if (chartBtn && container() && container().contains(chartBtn)) {
        e.preventDefault();
        var view = chartBtn.getAttribute("data-view");
        var overlay = chartBtn.getAttribute("data-overlay");
        var sub = chartBtn.getAttribute("data-sub");
        var zoom = chartBtn.getAttribute("data-zoom");
        if (view && view !== state.chartView) {
          state.chartView = view;
          state.zoom = null;
          saveChartPref();
          load();
          return;
        }
        if (overlay) {
          state.overlay = overlay;
          saveChartPref();
          render();
          return;
        }
        if (sub) {
          state.sub = sub;
          saveChartPref();
          render();
          return;
        }
        var minStyle = chartBtn.getAttribute("data-min-style");
        if (minStyle === "line" || minStyle === "candle") {
          state.minStyle = minStyle;
          saveMinStyle(minStyle);
          render();
          return;
        }
        if (zoom) {
          var bars = (state.data && state.data.chart && state.data.chart.bars) || [];
          var zoomStyle = (state.chartPack && state.chartPack.style) || (state.data && state.data.chart && state.data.chart.style) || "candle";
          setZoom(zoom, bars, zoomStyle);
          render();
          return;
        }
        if (chartBtn.hasAttribute("data-toggle-rth")) {
          state.rthOnly = !state.rthOnly;
          state.zoom = null;
          saveRthOnly();
          load();
          return;
        }
      }
      var link = t.closest('a[href^="#stock/"]');
      if (link) {
        // 从面板里点进来的，返回键用浏览器后退回原页。
        try {
          root.sessionStorage.setItem(BACK_KEY, "1");
        } catch (err) {
          /* 无 sessionStorage 时返回到持仓页 */
        }
      }
    });
    root.document.addEventListener("mousemove", function (e) {
      if (!state.drag) return;
      var drag = state.drag;
      var moved = Math.round((-(e.clientX - drag.x) / Math.max(drag.plotW, 1)) * drag.count);
      if (!moved) return;
      var count = drag.count;
      var end = Math.max(count, Math.min(drag.n, drag.end + moved));
      state.zoom = { view: drag.view, count: count, end: end, n: drag.n };
      render();
    });
    root.document.addEventListener("mouseup", function () {
      state.drag = null;
    });
    root.document.addEventListener("ibkr-theme-change", function () {
      if (!state.data || state.chartFitting) return;
      state.chartFitting = true;
      try {
        if (resizeChart(true)) bindChart(state.data);
      } finally {
        state.chartFitting = false;
      }
    });
    root.addEventListener("hashchange", onRoute);
    root.document.addEventListener("visibilitychange", function () {
      if (root.document.hidden) {
        if (state.timer) root.clearTimeout(state.timer);
        state.timer = null;
        return;
      }
      if (!parseHash()) return;
      if (!state.data || chartLoading() || state.streamLive === false) load();
      else render();
    });
    state.quoteCollapsed = loadQuoteCollapsed();
    state.minStyle = loadMinStyle();
    loadChartPref();
    loadRthOnly();
    root.addEventListener("resize", function () {
      if (root.ResizeObserver || !state.data || state.chartFitting) return;
      state.chartFitting = true;
      try {
        if (resizeChart()) bindChart(state.data);
      } finally {
        state.chartFitting = false;
      }
    });
    root.document.addEventListener("click", function (ev) {
      var btn = ev.target && ev.target.closest ? ev.target.closest("[data-sd-act]") : null;
      if (!btn) return;
      var sym = btn.getAttribute("data-symbol") || state.symbol || "";
      var exp = btn.getAttribute("data-expiry") || "";
      var st = Number(btn.getAttribute("data-strike") || 0);
      var rt = btn.getAttribute("data-right") || "";
      var act = btn.getAttribute("data-sd-act") || "close";
      if (root.DeskBooks && root.DeskBooks.openDrawer) {
        root.DeskBooks.openDrawer({
          symbol: sym,
          secType: "OPT",
          expiry: exp,
          strike: st,
          right: rt,
          action: act,
          mode: act,
          marketPrice: Number(btn.getAttribute("data-mkt") || 0),
          position: {
            qty: Number(btn.getAttribute("data-qty") || 0),
            avg: Number(btn.getAttribute("data-avg") || 0),
            pnl: Number(btn.getAttribute("data-pnl") || 0),
            sec_type: "OPT",
            multiplier: 100,
            expiry: exp,
            strike: st,
            right: rt
          }
        });
      }
    });
    onRoute();
  }

  root.StockDetail = {
    title: title,
    parseHash: parseHash,
    reload: load,
    chartSvg: chartSvg,
    priceToY: priceToY,
    yToPrice: yToPrice,
    slotToX: slotToX,
    xToSlot: xToSlot,
    applyPush: applyPush,
    applyLiveBar: applyLiveBar,
    setStreamLive: setStreamLive,
  };

  if (root.document.readyState !== "loading") boot();
  else root.document.addEventListener("DOMContentLoaded", boot);
})(window);
