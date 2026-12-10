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

  function priceToY(v, m) {
    var val = num(v);
    if (val === null || !m || !isFinite(m.lo) || !isFinite(m.hi) || m.hi <= m.lo) return NaN;
    var top = isFinite(m.topInset) ? m.topInset : 10;
    var bot = isFinite(m.botInset) ? m.botInset : 10;
    var spanY = Math.max(1, (m.ph || 100) - top - bot);
    var ratio;
    if (m.log && m.lo > 0 && val > 0) {
      var lHi = Math.log(m.hi);
      var lLo = Math.log(m.lo);
      ratio = (Math.log(val) - lLo) / Math.max(1e-9, lHi - lLo);
    } else {
      ratio = (val - m.lo) / (m.hi - m.lo);
    }
    return top + spanY * (1 - ratio);
  }

  function yToPrice(sy, m) {
    if (!m || !isFinite(sy) || !isFinite(m.lo) || !isFinite(m.hi) || m.hi <= m.lo) return NaN;
    var top = isFinite(m.topInset) ? m.topInset : 10;
    var bot = isFinite(m.botInset) ? m.botInset : 10;
    var spanY = Math.max(1, (m.ph || 100) - top - bot);
    var clamped = Math.max(top, Math.min((m.ph || 100) - bot, sy));
    var frac = (clamped - top) / spanY;
    if (m.log && m.lo > 0) {
      var lHi = Math.log(m.hi);
      var lLo = Math.log(m.lo);
      return Math.exp(lHi - frac * (lHi - lLo));
    }
    return m.hi - frac * (m.hi - m.lo);
  }

  function slotToX(slot, m) {
    var plotL = m && isFinite(m.plotL) ? m.plotL : 0;
    var plotW = m && isFinite(m.plotW) ? m.plotW : 100;
    var slots = m && m.slots > 0 ? m.slots : Math.max(1, (m && m.n) || 1);
    var step = plotW / slots;
    return plotL + step * slot + step / 2;
  }

  function xToSlot(sx, m) {
    var plotL = m && isFinite(m.plotL) ? m.plotL : 0;
    var plotW = m && isFinite(m.plotW) ? m.plotW : 100;
    var slots = m && m.slots > 0 ? m.slots : Math.max(1, (m && m.n) || 1);
    var step = plotW / slots;
    var clamped = Math.max(plotL, Math.min(plotL + plotW - 1e-4, sx));
    return Math.max(0, Math.min(slots - 1, Math.floor((clamped - plotL) / Math.max(1e-6, step))));
  }

  function clipSegment(x0, y0, x1, y1, minX, minY, maxX, maxY) {
    var dx = x1 - x0;
    var dy = y1 - y0;
    var t0 = 0;
    var t1 = 1;
    var checks = [
      [-dx, x0 - minX],
      [dx, maxX - x0],
      [-dy, y0 - minY],
      [dy, maxY - y0]
    ];
    for (var i = 0; i < 4; i++) {
      var p = checks[i][0];
      var q = checks[i][1];
      if (Math.abs(p) < 1e-9) {
        if (q < 0) return null;
      } else {
        var r = q / p;
        if (p < 0) {
          if (r > t1) return null;
          if (r > t0) t0 = r;
        } else {
          if (r < t0) return null;
          if (r < t1) t1 = r;
        }
      }
    }
    return [x0 + t0 * dx, y0 + t0 * dy, x0 + t1 * dx, y0 + t1 * dy];
  }

  /* 分时折线或 K 线 + 副图。纯 SVG，不引第三方库。涨绿跌红，跟面板盈亏同一套。 */
  function chartSvg(bars, chart, i0, box) {
    var baseStyle = (chart && chart.style) || "candle";
    var style = (box && box.chartStyle) || baseStyle;
    var overlay = box && box.overlay != null ? box.overlay : (state.overlay || "ma");
    var sub = box && box.sub != null ? box.sub : (state.sub || "vol");
    var rawW = box && box.w ? Math.round(box.w) : 0;
    var rawH = box && box.h ? Math.round(box.h) : 0;
    var compact = rawH > 0 && rawH < 140;
    var medium = !compact && rawH > 0 && rawH < 280;
    var noSub = !compact && sub === "none";
    var W = Math.max(compact ? 180 : medium ? 200 : 280, rawW || 1000);
    var H = compact ? Math.max(64, rawH) : medium ? Math.max(140, rawH) : Math.max(280, rawH || 520);
    var axisH = compact ? 16 : medium ? 20 : 22;
    var isLineView = baseStyle === "line" || style === "line" || style === "area";
    var GAP = (compact || noSub) ? 0 : (medium || isLineView) ? 8 : 18;
    var SH = (compact || noSub) ? 0 : medium ? Math.round(Math.max(30, Math.min(56, H * 0.22))) : (isLineView ? Math.round(Math.max(44, Math.min(72, H * 0.15))) : Math.round(Math.max(72, Math.min(150, H * 0.22))));
    var PH = H - GAP - SH - axisH;
    if (!compact && !medium && !noSub && PH < 120) {
      SH = Math.max(44, H - GAP - axisH - 120);
      PH = H - GAP - SH - axisH;
    }
    var n = bars.length;
    var isLineLike = style === "line" || style === "area";
    var priceKeys = (baseStyle === "line" || isLineLike) ? ["close", "open", "high", "low"] : ["high", "low", "close", "open"];
    if (baseStyle === "line" || isLineLike) priceKeys.push("avg");
    if (baseStyle !== "line") {
      if (overlay === "ma") priceKeys.push("ma5", "ma10", "ma20", "ma60");
      else if (overlay === "ema") priceKeys.push("ema12", "ema26");
      else if (overlay === "boll") priceKeys.push("boll_mid", "boll_up", "boll_dn");
    }
    var hi = -Infinity;
    var lo = Infinity;
    bars.forEach(function (b) {
      priceKeys.forEach(function (k) {
        var x = num(b[k]);
        if (x === null) return;
        if (x > hi) hi = x;
        if (x < lo) lo = x;
      });
    });
    if (baseStyle === "line" && num(chart.prev_close) !== null) {
      var pc0 = num(chart.prev_close);
      if (pc0 > hi) hi = pc0;
      if (pc0 < lo) lo = pc0;
    }
    var dayBands = (chart && chart.view === "intraday" && box && box.showBands) ? chart.bands : null;
    if (dayBands) {
      [dayBands.low1, dayBands.high1].forEach(function (v) {
        var bv = num(v);
        if (bv === null) return;
        if (bv > hi) hi = bv;
        if (bv < lo) lo = bv;
      });
    }
    if (!isFinite(hi) || !isFinite(lo)) return "";
    var isIntradayLike = chart && (chart.view === "intraday" || chart.view === "d5");
    var useLog = !isIntradayLike && !!(box && box.logScale) && lo > 0 && hi > lo;
    var manualY = box && box.yRange && isFinite(Number(box.yRange.lo)) && isFinite(Number(box.yRange.hi)) && Number(box.yRange.hi) > Number(box.yRange.lo)
      ? { lo: Number(box.yRange.lo), hi: Number(box.yRange.hi) }
      : null;
    if (manualY && (!useLog || manualY.lo > 0)) {
      // 纵轴手动锁定时直接使用渲染最终上下限，跳过 6% 留白与 yScale 避免拖拽帧漂移
      lo = manualY.lo;
      hi = manualY.hi;
    } else {
      // Auto-Y 模式：距当前可见 K 线极值 ±3% 内的近端挂单温和纳入首屏视野，远端单交给边缘浮标
      if (!compact && box && Array.isArray(box.nearOrderPrices) && box.nearOrderPrices.length) {
        var barHi = hi;
        var barLo = lo;
        box.nearOrderPrices.forEach(function (op) {
          var v = num(op);
          if (v === null || v <= 0) return;
          if (v > barHi && (v - barHi) / Math.max(1, barHi) <= 0.03) hi = Math.max(hi, v);
          if (v < barLo && (barLo - v) / Math.max(1, barLo) <= 0.03) lo = Math.min(lo, v);
        });
      }
      var yScale = box && typeof box.yScale === "number" && isFinite(box.yScale) && box.yScale > 0 ? box.yScale : 1;
      if (useLog) {
        var lHi = Math.log(hi);
        var lLo = Math.log(lo);
        var lSpan = lHi - lLo || 0.04;
        lHi += lSpan * 0.06;
        lLo -= lSpan * 0.06;
        if (Math.abs(yScale - 1) > 0.001) {
          var lMid = (lHi + lLo) / 2;
          var lHalf = (lHi - lLo) / 2 / yScale;
          lHi = lMid + lHalf;
          lLo = lMid - lHalf;
        }
        hi = Math.exp(lHi);
        lo = Math.exp(lLo);
      } else {
        var span = hi - lo || Math.abs(hi) * 0.02 || 1;
        hi += span * 0.06;
        lo -= span * 0.06;
        if (Math.abs(yScale - 1) > 0.001) {
          var mid = (hi + lo) / 2;
          var half = (hi - lo) / 2 / yScale;
          hi = mid + half;
          lo = mid - half;
        }
      }
    }
    var barLastPx = null;
    var barLastIdx = -1;
    for (var li = n - 1; li >= 0; li--) {
      var lc = num(bars[li].close);
      if (lc !== null) {
        barLastPx = lc;
        barLastIdx = li;
        break;
      }
    }
    var boxLivePx = box && num(box.livePrice) !== null && num(box.livePrice) > 0 ? num(box.livePrice) : null;
    var metaLivePx = chart && num(chart.live_price) !== null && num(chart.live_price) > 0 ? num(chart.live_price) : null;
    var lastPx = boxLivePx !== null ? boxLivePx : (metaLivePx !== null ? metaLivePx : barLastPx);
    var outTop = lastPx !== null && lastPx > hi;
    var outBot = lastPx !== null && lastPx < lo;
    var tailInView = !(box && box.tailInView === false);
    var dotIdx = (tailInView && !outTop && !outBot && barLastIdx >= 0 && lastPx !== null && barLastPx !== null && Math.abs(lastPx - barLastPx) <= 1e-4) ? barLastIdx : -1;
    var base = num(chart.prev_close);
    var liveBase = (base !== null && base !== 0 && box && num(box.liveBase) !== null && num(box.liveBase) > 0) ? num(box.liveBase) : base;
    var showPct = base !== null && base !== 0 && lastPx !== null;
    function axisBox(text) {
      return Math.ceil(String(text).length * 7.4) + 18;
    }
    var leftPillTxt = (outTop ? "↑ " : (outBot ? "↓ " : "")) + money(lastPx !== null ? lastPx : hi);
    var padL = (box && typeof box.lockedPadL === "number" && isFinite(box.lockedPadL) && box.lockedPadL >= 48)
      ? Math.round(box.lockedPadL)
      : Math.max(72, axisBox(leftPillTxt));
    var padR = 8;
    if (showPct && liveBase) padR = Math.max(64, axisBox(signedPct((lastPx - liveBase) / liveBase)));
    padL = Math.min(padL, 112);
    padR = Math.min(padR, 100);
    if (W - padL - padR < 140) {
      var room = Math.max(80, W - 140);
      var ratio = room / (padL + padR);
      padL = Math.max(48, Math.floor(padL * ratio));
      padR = Math.max(showPct ? 48 : 6, Math.floor(padR * ratio));
    }
    var plotL = padL;
    var plotW = Math.max(40, W - padL - padR);
    var plotR = plotL + plotW;
    var rightPad = (!compact && box && typeof box.rightPad === "number" && isFinite(box.rightPad) && box.rightPad > 0)
      ? Math.max(0, box.rightPad)
      : 0;
    var slots = Math.max(n, 1) + rightPad;
    var step = plotW / slots;
    var bodyW = Math.max(1, Math.min(9, step * 0.62));
    var hasSession = bars.some(function (b) { return b.session; });
    var topInset = compact ? (hasSession ? 16 : 6) : (isLineLike ? 36 : (hasSession ? 22 : 10));
    var botInset = compact ? 6 : 10;
    var yMetric = { ph: PH, topInset: topInset, botInset: botInset, lo: lo, hi: hi, log: useLog };
    function yPrice(v) {
      return priceToY(v, yMetric);
    }
    function xAt(i) {
      return plotL + step * i + step / 2;
    }
    var subTop = PH + GAP;
    var subKeys = sub === "macd" ? ["macd", "macd_signal", "macd_hist"] : sub === "kdj" ? ["k", "d", "j"] : sub === "rsi" ? ["rsi"] : ["volume", "vma5", "vma20"];
    var volMa5 = null;
    var volMa20 = null;
    if (sub === "vol") {
      var needVma = bars.some(function (b) { return num(b.vma5) !== null || num(b.vma20) !== null; });
      if (!needVma) {
        var calcVma = function (n) {
          var out = [];
          var sum = 0;
          var cnt = 0;
          for (var vi = 0; vi < bars.length; vi++) {
            var vv = num(bars[vi] && bars[vi].volume);
            if (vv !== null) { sum += vv; cnt += 1; }
            if (vi >= n) {
              var old = num(bars[vi - n] && bars[vi - n].volume);
              if (old !== null) { sum -= old; cnt -= 1; }
            }
            out.push(vi >= n - 1 && cnt === n ? sum / n : null);
          }
          return out;
        };
        volMa5 = calcVma(5);
        volMa20 = calcVma(20);
      }
    }
    var shi = -Infinity;
    var slo = Infinity;
    if (sub === "vol") slo = 0;
    if (sub === "macd") {
      shi = 0;
      slo = 0;
    }
    if (sub === "kdj" || sub === "rsi") {
      shi = 100;
      slo = 0;
    }
    bars.forEach(function (b) {
      subKeys.forEach(function (k) {
        var x = num(b[k]);
        if (x === null) return;
        if (x > shi) shi = x;
        if (x < slo) slo = x;
      });
    });
    if (!isFinite(shi) || !isFinite(slo) || shi === slo) {
      shi = (isFinite(shi) ? shi : 1) + 1;
      slo = isFinite(slo) ? slo : 0;
      if (shi === slo) shi = slo + 1;
    }
    var sSpan = shi - slo || 1;
    shi += sSpan * 0.08;
    slo -= sub === "vol" ? 0 : sSpan * 0.08;
    function ySub(v) {
      return subTop + 4 + (SH - 8) * (1 - (v - slo) / (shi - slo));
    }
    function pathOf(key, yFn) {
      var d = "";
      var pen = false;
      bars.forEach(function (b, i) {
        var v = num(b[key]);
        if (v === null) {
          pen = false;
          return;
        }
        d += (pen ? "L" : "M") + xAt(i).toFixed(1) + " " + yFn(v).toFixed(1) + " ";
        pen = true;
      });
      return d ? '<path class="' + keyClass(key) + '" d="' + d + '"/>' : "";
    }
    function keyClass(key) {
      var map = {
        avg: "sd-avg",
        ma5: "sd-ma sd-ma5",
        ma10: "sd-ma sd-ma10",
        ma20: "sd-ma sd-ma20",
        ma60: "sd-ma sd-ma60",
        ema12: "sd-ma sd-ema12",
        ema26: "sd-ma sd-ema26",
        boll_mid: "sd-ma sd-boll-mid",
        boll_up: "sd-ma sd-boll",
        boll_dn: "sd-ma sd-boll",
        macd: "sd-ma sd-ema12",
        macd_signal: "sd-ma sd-ema26",
        k: "sd-ma sd-ma5",
        d: "sd-ma sd-ma10",
        j: "sd-ma sd-ma60",
        rsi: "sd-ma sd-ema12",
        vma5: "sd-vma5",
        vma20: "sd-vma20",
      };
      return map[key] || "sd-ma";
    }
    var parts = [];
    if (hasSession) pushSessionBands(parts, bars, xAt, step, plotL, plotR, subTop + SH);
    var yLast = lastPx === null ? null : yPrice(lastPx);
    var yLastShown = yLast === null ? null : (outTop ? Math.max(1, topInset) : (outBot ? Math.max(1, PH - botInset) : Math.max(1, Math.min(PH - 1, yLast))));
    var yTicks = compact ? 2 : (PH < 110 ? 2 : 4);
    var logLo = useLog ? Math.log(lo) : 0;
    var logHi = useLog ? Math.log(hi) : 0;
    for (var t = 0; t <= yTicks; t++) {
      var pv = useLog ? Math.exp(logLo + ((logHi - logLo) * t) / yTicks) : (lo + ((hi - lo) * t) / yTicks);
      var yy = yPrice(pv);
      var hideTick = yLastShown !== null && Math.abs(yy - yLastShown) < 18;
      parts.push(
        '<line class="sd-grid" x1="' + plotL + '" x2="' + plotR + '" y1="' + yy.toFixed(1) + '" y2="' + yy.toFixed(1) + '"/>'
      );
      if (hideTick) continue;
      parts.push(
        '<text class="sd-axis" text-anchor="end" x="' + (plotL - 6).toFixed(1) + '" y="' + (yy + 4).toFixed(1) + '">' + esc(money(pv)) + "</text>"
      );
      if (showPct) {
        parts.push(
          '<text class="sd-axis" x="' + (plotR + 6).toFixed(1) + '" y="' + (yy + 4).toFixed(1) + '">' +
          esc(signedPct((pv - base) / base)) + "</text>"
        );
      }
    }
    var labelPx = 64;
    var labelEvery = Math.max(1, Math.ceil((n * labelPx) / Math.max(plotW, 1)));
    var lastDate = "";
    var lastLabelRight = -Infinity;
    var lastBarW = 0;
    if (n > 0) {
      var lastB = bars[n - 1];
      var lastLbl = lastB.time ? lastB.time : String(lastB.date || "").slice(5);
      lastBarW = Math.ceil(String(lastLbl).length * 7.6) + 12;
    }
    bars.forEach(function (b, i) {
      var date = String(b.date || "");
      var show = i === 0 || i === n - 1 || i % labelEvery === 0;
      if (date && date !== lastDate && !isLineLike && step >= labelPx) show = true;
      var label = b.time ? b.time : date.slice(5);
      if (!isLineLike && b.time && date !== lastDate) label = date.slice(5) + " " + b.time;
      var estW = Math.ceil(String(label).length * 7.6) + 10;
      var cx = xAt(i);
      if (i !== 0 && i !== n - 1) {
        if (cx < lastLabelRight + 8 || cx + estW > plotR - Math.max(48, lastBarW + 10)) show = false;
      }
      if (i === n - 1 && n > 1 && cx - estW < lastLabelRight + 6) {
        show = false;
      }
      if (!show) {
        if (date) lastDate = date;
        return;
      }
      lastDate = date;
      var anchor = i === n - 1 ? "end" : "start";
      var tx = i === n - 1 ? Math.min(plotR - 2, cx) : cx;
      lastLabelRight = i === n - 1 ? plotR : (tx + estW);
      parts.push(
        (SH > 0 ? '<line class="sd-grid" x1="' + cx.toFixed(1) + '" x2="' + cx.toFixed(1) + '" y1="' + PH + '" y2="' + (subTop + SH) + '"/>' : "") +
          '<text class="sd-axis" text-anchor="' + anchor + '" x="' + tx.toFixed(1) + '" y="' + (H - 4) + '">' + esc(label) + "</text>"
      );
    });
    var prevLabelY = null;
    if (baseStyle === "line" && num(chart.prev_close) !== null) {
      var py = yPrice(num(chart.prev_close));
      prevLabelY = Math.max(topInset + 10, py - 4);
      if (yLast !== null && Math.abs(py - yLast) < 16) prevLabelY = Math.min(PH - 4, py + 14);
      parts.push(
        '<line class="sd-prev" x1="' + plotL + '" x2="' + plotR + '" y1="' + py.toFixed(1) + '" y2="' + py.toFixed(1) + '"/>' +
          '<text class="sd-axis" text-anchor="end" x="' + (plotR - 6).toFixed(1) + '" y="' + prevLabelY.toFixed(1) + '">昨收</text>'
      );
    }
    if (dayBands) {
      [dayBands.low1, dayBands.high1].forEach(function (v) {
        var bv = num(v);
        if (bv === null) return;
        var by = yPrice(bv);
        parts.push(
          '<line class="sd-band1" x1="' + plotL + '" x2="' + plotR + '" y1="' + by.toFixed(1) + '" y2="' + by.toFixed(1) + '"/>'
        );
      });
    }
    if (SH > 0) {
      bars.forEach(function (b, i) {
        var vol = num(b.volume);
        if (vol === null || sub !== "vol") return;
        var top = ySub(vol);
        var bot = ySub(0);
        var up = barUp(b, i, bars, isLineLike ? "line" : "candle");
        parts.push(
          '<rect class="' + (up ? "sd-vol-up" : "sd-vol-down") + '" x="' + (xAt(i) - bodyW / 2).toFixed(1) + '" y="' + Math.min(top, bot).toFixed(1) +
            '" width="' + bodyW.toFixed(1) + '" height="' + Math.max(0.5, Math.abs(bot - top)).toFixed(1) + '"/>'
        );
      });
      if (sub === "vol" && !compact) {
        if (volMa5 && volMa20) {
          var buildVmaPath = function (arr, clsName) {
            var vd = "";
            var vpen = false;
            arr.forEach(function (val, idx) {
              if (val === null) { vpen = false; return; }
              vd += (vpen ? "L" : "M") + xAt(idx).toFixed(1) + " " + ySub(val).toFixed(1) + " ";
              vpen = true;
            });
            return vd ? '<path class="' + clsName + '" d="' + vd + '"/>' : "";
          };
          parts.push(buildVmaPath(volMa5, "sd-vma5"));
          parts.push(buildVmaPath(volMa20, "sd-vma20"));
        } else {
          parts.push(pathOf("vma5", ySub));
          parts.push(pathOf("vma20", ySub));
        }
      }
    }
    if (SH > 0 && sub === "macd") {
      var zero = ySub(0);
      parts.push('<line class="sd-zero" x1="' + plotL + '" x2="' + plotR + '" y1="' + zero.toFixed(1) + '" y2="' + zero.toFixed(1) + '"/>');
      bars.forEach(function (b, i) {
        var h = num(b.macd_hist);
        if (h === null) return;
        var y1 = ySub(h);
        var y0 = ySub(0);
        parts.push(
          '<rect class="' + (h >= 0 ? "sd-vol-up" : "sd-vol-down") + '" x="' + (xAt(i) - bodyW / 2).toFixed(1) + '" y="' + Math.min(y0, y1).toFixed(1) +
            '" width="' + Math.max(1, bodyW).toFixed(1) + '" height="' + Math.max(0.8, Math.abs(y1 - y0)).toFixed(1) + '"/>'
        );
      });
      parts.push(pathOf("macd", ySub));
      parts.push(pathOf("macd_signal", ySub));
    } else if (SH > 0 && sub === "kdj") {
      [20, 80].forEach(function (g) {
        var gy = ySub(g);
        parts.push('<line class="sd-guide" x1="' + plotL + '" x2="' + plotR + '" y1="' + gy.toFixed(1) + '" y2="' + gy.toFixed(1) + '"/>');
      });
      parts.push(pathOf("k", ySub));
      parts.push(pathOf("d", ySub));
      parts.push(pathOf("j", ySub));
    } else if (SH > 0 && sub === "rsi") {
      [30, 70].forEach(function (g) {
        var gy = ySub(g);
        parts.push('<line class="sd-guide" x1="' + plotL + '" x2="' + plotR + '" y1="' + gy.toFixed(1) + '" y2="' + gy.toFixed(1) + '"/>');
      });
      parts.push(pathOf("rsi", ySub));
    }
    if (isLineLike) {
      var last = bars[bars.length - 1];
      var refCmp = num(chart.prev_close) !== null ? num(chart.prev_close) : num(bars[0] && bars[0].close);
      var upLine = refCmp === null || num(last && last.close) >= refCmp;
      var d = "";
      var areaD = "";
      var segStartX = null;
      var segLastX = null;
      var areaBot = (PH - botInset).toFixed(1);
      var pen = false;
      bars.forEach(function (b, i) {
        var v = num(b.close);
        if (v === null) {
          if (pen && segStartX !== null && segLastX !== null && style === "area") {
            areaD += "L" + segLastX + " " + areaBot + " L" + segStartX + " " + areaBot + " Z ";
          }
          pen = false;
          segStartX = null;
          return;
        }
        var px = xAt(i).toFixed(1);
        var pyy = yPrice(v).toFixed(1);
        d += (pen ? "L" : "M") + px + " " + pyy + " ";
        if (style === "area") {
          if (!pen) {
            segStartX = px;
            areaD += "M" + px + " " + pyy + " ";
          } else {
            areaD += "L" + px + " " + pyy + " ";
          }
          segLastX = px;
        }
        pen = true;
      });
      if (pen && segStartX !== null && segLastX !== null && style === "area") {
        areaD += "L" + segLastX + " " + areaBot + " L" + segStartX + " " + areaBot + " Z ";
      }
      if (style === "area" && areaD) {
        parts.push('<path class="sd-area ' + (upLine ? "sd-area-up" : "sd-area-down") + '" d="' + areaD + '"/>');
      }
      if (d) parts.push('<path class="sd-price ' + (upLine ? "sd-price-up" : "sd-price-down") + '" d="' + d + '"/>');
      parts.push(pathOf("avg", yPrice));
      if (baseStyle !== "line") {
        if (overlay === "ma") ["ma5", "ma10", "ma20", "ma60"].forEach(function (k) { parts.push(pathOf(k, yPrice)); });
        else if (overlay === "ema") ["ema12", "ema26"].forEach(function (k) { parts.push(pathOf(k, yPrice)); });
        else if (overlay === "boll") ["boll_up", "boll_mid", "boll_dn"].forEach(function (k) { parts.push(pathOf(k, yPrice)); });
      }
    } else {
      bars.forEach(function (b, i) {
        var o = num(b.open);
        var c = num(b.close);
        var h = num(b.high);
        var l = num(b.low);
        if (c === null) return;
        if (o === null) o = c;
        if (h === null) h = Math.max(o, c);
        if (l === null) l = Math.min(o, c);
        var up = c >= o;
        var cls = up ? "sd-up" : "sd-down";
        var cx = xAt(i);
        if (style === "ohlc") {
          var tickW = Math.max(2, bodyW * 0.65);
          parts.push(
            '<line class="' + cls + ' sd-ohlc" x1="' + cx.toFixed(1) + '" x2="' + cx.toFixed(1) + '" y1="' + yPrice(h).toFixed(1) + '" y2="' + yPrice(l).toFixed(1) + '"/>' +
            '<line class="' + cls + ' sd-ohlc" x1="' + (cx - tickW).toFixed(1) + '" x2="' + cx.toFixed(1) + '" y1="' + yPrice(o).toFixed(1) + '" y2="' + yPrice(o).toFixed(1) + '"/>' +
            '<line class="' + cls + ' sd-ohlc" x1="' + cx.toFixed(1) + '" x2="' + (cx + tickW).toFixed(1) + '" y1="' + yPrice(c).toFixed(1) + '" y2="' + yPrice(c).toFixed(1) + '"/>'
          );
          return;
        }
        var top = yPrice(Math.max(o, c));
        var bot = yPrice(Math.min(o, c));
        var hollowCls = style === "hollow" && up ? " sd-hollow" : "";
        parts.push(
          '<line class="' + cls + '" x1="' + cx.toFixed(1) + '" x2="' + cx.toFixed(1) + '" y1="' + yPrice(h).toFixed(1) + '" y2="' + yPrice(l).toFixed(1) + '"/>' +
            '<rect class="' + cls + hollowCls + '" x="' + (cx - bodyW / 2).toFixed(1) + '" y="' + top.toFixed(1) + '" width="' + bodyW.toFixed(1) +
            '" height="' + Math.max(style === "hollow" && up ? 1.5 : 1, bot - top).toFixed(1) + '"/>'
        );
      });
      if (overlay === "ma") ["ma5", "ma10", "ma20", "ma60"].forEach(function (k) { parts.push(pathOf(k, yPrice)); });
      else if (overlay === "ema") ["ema12", "ema26"].forEach(function (k) { parts.push(pathOf(k, yPrice)); });
      else if (overlay === "boll") ["boll_up", "boll_mid", "boll_dn"].forEach(function (k) { parts.push(pathOf(k, yPrice)); });
    }
    if (!compact && box && Array.isArray(box.refLines) && box.refLines.length) {
      var trdSvg = typeof window !== "undefined" ? window.DeskChartTrading : null;
      var ordSvgCtx = { lo: lo, hi: hi, plotL: plotL, plotR: plotR, topInset: topInset, botInset: botInset, PH: PH, yPrice: yPrice, dragOrd: box.draggingOrder || null };
      box.refLines.forEach(function (ref) {
        if (!ref) return;
        if (ref.isOrder && box.hasOrderOverlay && trdSvg && trdSvg.renderOrderLineSvg) {
          trdSvg.renderOrderLineSvg(parts, ref, ordSvgCtx);
          return;
        }
        var rp = num(ref.price);
        if (rp === null || rp < lo || rp > hi) return;
        var ry = yPrice(rp);
        if (!isFinite(ry) || ry < topInset || ry > PH - botInset) return;
        var kind = ref.kind === "buy" ? "buy" : ref.kind === "sell" ? "sell" : ref.kind === "alert" ? "alert" : "cost";
        var lbl = String(ref.label || money(rp));
        var lw = Math.ceil(lbl.length * 6.8) + 12;
        var pillX = Math.max(plotL + 2, plotR - lw - 4);
        var pillY = Math.max(topInset + 1, Math.min(PH - botInset - 17, ry - 8));
        parts.push(
          '<line class="sd-ref sd-ref-' + kind + '" data-ref-label="' + esc(lbl) + '" x1="' + plotL.toFixed(1) + '" x2="' + plotR.toFixed(1) + '" y1="' + ry.toFixed(1) + '" y2="' + ry.toFixed(1) + '"/>' +
          '<rect class="sd-ref-pill sd-ref-pill-' + kind + '" x="' + pillX.toFixed(1) + '" y="' + pillY.toFixed(1) + '" width="' + lw + '" height="16" rx="4"/>' +
          '<text class="sd-ref-t" text-anchor="middle" dominant-baseline="middle" x="' + (pillX + lw / 2).toFixed(1) + '" y="' + (pillY + 8).toFixed(1) + '">' + esc(lbl) + "</text>"
        );
      });
    }
    if (!compact && box && Array.isArray(box.drawings) && box.drawings.length) {
      box.drawings.forEach(function (dr) {
        if (!dr) return;
        var prevCls = dr.preview ? " sd-draw-preview" : "";
        if (dr.type === "hline") {
          var hp = num(dr.price);
          if (hp === null || hp < lo || hp > hi) return;
          var hy = yPrice(hp);
          if (!isFinite(hy) || hy < topInset || hy > PH - botInset) return;
          var hLbl = money(hp);
          var hw = Math.ceil(hLbl.length * 6.8) + 10;
          var hyPill = Math.max(topInset + 1, Math.min(PH - botInset - 16, hy - 8));
          parts.push(
            '<line class="sd-draw-line' + prevCls + '" x1="' + plotL.toFixed(1) + '" x2="' + plotR.toFixed(1) + '" y1="' + hy.toFixed(1) + '" y2="' + hy.toFixed(1) + '"/>' +
            '<rect class="sd-draw-pill" x="' + (plotL + 4).toFixed(1) + '" y="' + hyPill.toFixed(1) + '" width="' + hw + '" height="16" rx="4"/>' +
            '<text class="sd-draw-t" text-anchor="middle" dominant-baseline="middle" x="' + (plotL + 4 + hw / 2).toFixed(1) + '" y="' + (hyPill + 8).toFixed(1) + '">' + esc(hLbl) + "</text>"
          );
        } else if (dr.type === "trend") {
          var p0 = num(dr.p0);
          var p1 = num(dr.p1);
          var s0 = num(dr.s0);
          var s1 = num(dr.s1);
          if (p0 === null || p1 === null || s0 === null || s1 === null) return;
          var tx0 = xAt(s0);
          var ty0 = yPrice(p0);
          var tx1 = xAt(s1);
          var ty1 = yPrice(p1);
          if (!isFinite(tx0) || !isFinite(ty0) || !isFinite(tx1) || !isFinite(ty1)) return;
          var seg = clipSegment(tx0, ty0, tx1, ty1, plotL, topInset, plotR, PH - botInset);
          if (seg) {
            parts.push(
              '<line class="sd-draw-line' + prevCls + '" x1="' + seg[0].toFixed(1) + '" y1="' + seg[1].toFixed(1) + '" x2="' + seg[2].toFixed(1) + '" y2="' + seg[3].toFixed(1) + '"/>'
            );
          }
          if (tx0 >= plotL && tx0 <= plotR && ty0 >= topInset && ty0 <= PH - botInset) {
            parts.push('<circle class="sd-draw-pt" cx="' + tx0.toFixed(1) + '" cy="' + ty0.toFixed(1) + '" r="3.2"/>');
          }
          if (tx1 >= plotL && tx1 <= plotR && ty1 >= topInset && ty1 <= PH - botInset) {
            parts.push('<circle class="sd-draw-pt" cx="' + tx1.toFixed(1) + '" cy="' + ty1.toFixed(1) + '" r="3.2"/>');
          }
        }
      });
    }
    if (!compact && box && box.measure) {
      var ms = box.measure;
      var mi0 = Math.max(0, Math.min(n - 1, Number(ms.i0) || 0));
      var mi1 = Math.max(0, Math.min(n - 1, Number(ms.i1) || 0));
      var mx0 = xAt(mi0);
      var mx1 = xAt(mi1);
      var mLeft = Math.min(mx0, mx1);
      var mW = Math.max(2, Math.abs(mx1 - mx0));
      parts.push(
        '<rect class="sd-meas-box" x="' + mLeft.toFixed(1) + '" y="' + topInset + '" width="' + mW.toFixed(1) + '" height="' + Math.max(1, PH - topInset - botInset) + '"/>'
      );
      var mp0 = num(ms.p0);
      var mp1 = num(ms.p1);
      if (mp0 !== null && mp1 !== null) {
        var my0 = Math.max(topInset, Math.min(PH - botInset, yPrice(mp0)));
        var my1 = Math.max(topInset, Math.min(PH - botInset, yPrice(mp1)));
        if (isFinite(my0) && isFinite(my1)) {
          parts.push(
            '<line class="sd-meas-line" x1="' + mx0.toFixed(1) + '" y1="' + my0.toFixed(1) + '" x2="' + mx1.toFixed(1) + '" y2="' + my1.toFixed(1) + '"/>' +
            '<circle class="sd-meas-pt" cx="' + mx0.toFixed(1) + '" cy="' + my0.toFixed(1) + '" r="3.5"/>' +
            '<circle class="sd-meas-pt" cx="' + mx1.toFixed(1) + '" cy="' + my1.toFixed(1) + '" r="3.5"/>'
          );
        }
      }
    }
    if (!compact) {
      markExtreme(parts, bars, xAt, yPrice, "high", true, plotL, plotR, PH, topInset, prevLabelY);
      markExtreme(parts, bars, xAt, yPrice, "low", false, plotL, plotR, PH, topInset, prevLabelY);
    }
    pushLastPrice(parts, lastPx, dotIdx, yLast, outTop, outBot, topInset, botInset, showPct, liveBase, plotL, plotR, xAt, PH, W);
    parts.push('<line class="sd-cross" id="sd-cross" x1="' + plotL + '" x2="' + plotL + '" y1="0" y2="' + (subTop + SH) + '" visibility="hidden"/>');
    parts.push('<line class="sd-cross sd-cross-y" id="sd-cross-y" x1="' + plotL + '" x2="' + plotR + '" y1="0" y2="0" visibility="hidden"/>');
    parts.push('<rect class="sd-hit" id="sd-hit" x="' + plotL + '" y="0" width="' + plotW + '" height="' + (subTop + SH) + '"/>');
    if (!compact && box && Array.isArray(box.barFills) && box.barFills.length && typeof window !== "undefined" && window.DeskChartTrading && window.DeskChartTrading.renderBarFillsSvg) {
      window.DeskChartTrading.renderBarFillsSvg(parts, box.barFills, bars, { plotL: plotL, plotR: plotR, topInset: topInset, botInset: botInset, PH: PH, xAt: xAt, yPrice: yPrice });
    }
    var aria = isLineLike ? "分时走势图" : "K 线走势图";
    return (
      '<svg class="sd-chart" id="sd-chart" viewBox="0 0 ' + W + " " + H + '" preserveAspectRatio="none" role="img" aria-label="' +
      esc(state.symbol) + " " + aria + '" data-w="' + W + '" data-h="' + H + '" data-step="' + step + '" data-plotl="' + plotL + '" data-plotw="' + plotW + '" data-padl="' + padL + '" data-plotr="' + plotR + '" data-i0="' + i0 + '" data-count="' + n + '" data-n="' + n + '" data-slots="' + slots +
      '" data-ph="' + PH + '" data-top-inset="' + topInset + '" data-bot-inset="' + botInset + '" data-sub-top="' + subTop + '" data-sh="' + SH + '" data-sub="' + esc(sub) + '" data-lo="' + lo + '" data-hi="' + hi + '" data-log="' + (useLog ? "1" : "0") + '" data-base="' + (base !== null ? base : "") + '">' + parts.join("") + "</svg>"
    );
  }

  /* 横虚线始终指示实时现价，左侧药丸显示该价格（超出当前视口纵轴时贴顶/贴底吸附带箭头，不压扁历史 K 线）。整段共用昨收时，右侧同高放涨跌幅。 */
  function pushLastPrice(parts, lastPx, dotIdx, yLast, outTop, outBot, topInset, botInset, showPct, base, plotL, plotR, xAt, priceH, svgW) {
    if (lastPx === null || yLast === null || !isFinite(yLast)) return;
    var minLineY = Math.max(1, topInset || 1);
    var maxLineY = Math.max(minLineY, priceH - Math.max(1, botInset || 1));
    var yLine = outTop ? minLineY : (outBot ? maxLineY : Math.max(1, Math.min(priceH - 1, yLast)));
    var pillH = 20;
    var yPill = Math.max(pillH / 2 + 1, Math.min(priceH - pillH / 2 - 1, yLine));
    var lineCls = "sd-last-line" + ((outTop || outBot) ? " sd-last-clamped" : "");
    parts.push(
      '<line class="' + lineCls + '" x1="' + plotL.toFixed(1) + '" x2="' + plotR.toFixed(1) +
      '" y1="' + yLine.toFixed(1) + '" y2="' + yLine.toFixed(1) + '"/>'
    );
    if (!outTop && !outBot && dotIdx >= 0) {
      var cx = xAt(dotIdx);
      parts.push(
        '<circle class="sd-last-glow" cx="' + cx.toFixed(1) + '" cy="' + yLast.toFixed(1) + '" r="7"/>' +
        '<circle class="sd-last-dot" cx="' + cx.toFixed(1) + '" cy="' + yLast.toFixed(1) + '" r="3.2"/>'
      );
    }
    var prefix = outTop ? "↑ " : (outBot ? "↓ " : "");
    parts.push(lastPill(plotL - 4, yPill, prefix + money(lastPx), "left", svgW));
    if (showPct && base) parts.push(lastPill(plotR + 4, yPill, signedPct((lastPx - base) / base), "right", svgW));
  }

  function lastPill(edge, y, label, side, svgW) {
    var tw = Math.ceil(String(label).length * 7.4);
    var w = tw + 14;
    var h = 20;
    var x = side === "left" ? edge - w : edge;
    if (x < 1) x = 1;
    if (x + w > svgW - 1) x = Math.max(1, svgW - 1 - w);
    var y0 = y - h / 2;
    return (
      '<rect class="sd-last-pill" x="' + x.toFixed(1) + '" y="' + y0.toFixed(1) +
      '" width="' + w.toFixed(1) + '" height="' + h.toFixed(1) + '" rx="10" ry="10"/>' +
      '<text class="sd-last-pill-t" text-anchor="middle" dominant-baseline="middle" x="' +
      (x + w / 2).toFixed(1) + '" y="' + y.toFixed(1) + '">' + esc(label) + "</text>"
    );
  }

  function pushSessionBands(parts, bars, xAt, step, plotL, plotR, bandH) {
    var runs = [];
    bars.forEach(function (b, i) {
      var s = b.session || "";
      if (!s) return;
      var last = runs[runs.length - 1];
      if (!last || last.session !== s) runs.push({ session: s, zh: b.session_zh || "", i0: i, i1: i });
      else last.i1 = i;
    });
    runs.forEach(function (run, idx) {
      var x0 = Math.max(plotL, xAt(run.i0) - step / 2);
      var x1 = Math.min(plotR, xAt(run.i1) + step / 2);
      var cls = run.session === "overnight" ? "sd-band-ovn" : run.session === "rth" ? "sd-band-rth" : "sd-band-ext";
      parts.push(
        '<rect class="' + cls + '" x="' + x0.toFixed(1) + '" y="0" width="' + Math.max(0, x1 - x0).toFixed(1) +
        '" height="' + bandH + '"/>'
      );
      if (idx > 0) {
        parts.push(
          '<line class="sd-band-line" x1="' + x0.toFixed(1) + '" x2="' + x0.toFixed(1) + '" y1="0" y2="' + bandH + '"/>'
        );
      }
      if (x1 - x0 >= 28 && run.zh) {
        parts.push(
          '<text class="sd-axis sd-band-label" text-anchor="middle" x="' + ((x0 + x1) / 2).toFixed(1) + '" y="14">' +
          esc(run.zh) + "</text>"
        );
      }
    });
  }

  function barUp(b, i, bars, style) {
    var c = num(b.close);
    if (style === "line") {
      var prev = i > 0 ? num(bars[i - 1].close) : num(b.ref);
      if (prev === null) prev = num(b.open);
      return c !== null && prev !== null ? c >= prev : true;
    }
    var o = num(b.open);
    if (o === null) return true;
    return c !== null && c >= o;
  }

  function markExtreme(parts, bars, xAt, yPrice, key, isHigh, plotL, plotR, priceH, topInset, avoidRightY) {
    var best = null;
    var idx = -1;
    bars.forEach(function (b, i) {
      var v = num(b[key]);
      if (v === null) return;
      if (best === null || (isHigh ? v > best : v < best)) {
        best = v;
        idx = i;
      }
    });
    if (idx < 0) return;
    var yy = yPrice(best);
    var yLimit = priceH || 246;
    var xLimit = Math.min(plotR - 54, plotL + Math.max(0, plotR - plotL) * 0.82);
    var yText = isHigh ? Math.max((topInset || 14) + 2, yy - 3) : Math.min(yy + 14, yLimit - 4);
    var anchor = xAt(idx) > xLimit ? "end" : "start";
    if (anchor === "end" && avoidRightY != null && Math.abs(yText - avoidRightY) < 14) {
      yText = isHigh ? Math.max((topInset || 14) + 2, avoidRightY - 14) : Math.min(yLimit - 4, avoidRightY + 14);
    }
    var x = anchor === "end" ? xAt(idx) - 3 : xAt(idx) + 3;
    parts.push('<text class="sd-mark" text-anchor="' + anchor + '" x="' + x.toFixed(1) + '" y="' + yText.toFixed(1) + '">' + esc(money(best)) + "</text>");
  }

  function chgHtml(b) {
    if (!b || num(b.chg) === null) return "涨跌 —";
    var sign = b.chg > 0 ? "+" : "";
    return '<span class="' + pnlClass(b.chg) + '">' + sign + esc(money(b.chg)) + "（" + sign + esc(pct(b.chg_pct)) + "）</span>";
  }

  function overlayText(b) {
    var ov = state.overlay || "ma";
    if (!b || ov === "none") return "";
    if (ov === "ema") return ' · <span class="sd-ma5-t">EMA12 ' + esc(money(b.ema12)) + '</span> · <span class="sd-ma10-t">EMA26 ' + esc(money(b.ema26)) + "</span>";
    if (ov === "boll") return ' · <span class="sd-boll-t">BOLL ' + esc(money(b.boll_up)) + " / " + esc(money(b.boll_mid)) + " / " + esc(money(b.boll_dn)) + "</span>";
    return (
      ' · <span class="sd-ma5-t">MA5 ' + esc(money(b.ma5)) + '</span> · <span class="sd-ma10-t">MA10 ' + esc(money(b.ma10)) +
      '</span> · <span class="sd-ma20-t">MA20 ' + esc(money(b.ma20)) + '</span> · <span class="sd-ma60-t">MA60 ' + esc(money(b.ma60)) + "</span>"
    );
  }

  function subText(b) {
    var sub = state.sub || "vol";
    if (!b || sub === "vol") return "";
    if (sub === "macd") return " · MACD " + esc(money(b.macd)) + " / " + esc(money(b.macd_signal)) + " / " + esc(money(b.macd_hist));
    if (sub === "kdj") return " · KDJ " + esc(money(b.k)) + " / " + esc(money(b.d)) + " / " + esc(money(b.j));
    if (sub === "rsi") return " · RSI " + (num(b.rsi) === null ? "—" : esc(Number(b.rsi).toFixed(2)));
    return "";
  }

  function readout(b, chart) {
    var style = chart && chart.style;
    if (!b) return style === "line" ? "移动鼠标看分时价格、均价和相对昨收的涨跌" : "移动鼠标看这根 K 线的开高低收";
    var when = esc(b.date || "") + (b.time ? " " + esc(b.time) : "") + (b.session_zh ? " " + esc(b.session_zh) : "");
    if (style === "line") {
      return when + " · 价 " + esc(money(b.close)) + " · 均价 " + esc(money(b.avg)) + " · " + chgHtml(b) + " · 量 " + esc(bigCount(b.volume)) + subText(b);
    }
    return (
      when + " · 开 " + esc(money(b.open)) + " · 高 " + esc(money(b.high)) + " · 低 " + esc(money(b.low)) +
      " · 收 " + esc(money(b.close)) + " · " + chgHtml(b) + " · 量 " + esc(bigCount(b.volume)) + overlayText(b) + subText(b)
    );
  }

  function legendHtml(chart) {
    if ((chart.style || "") === "line") {
      var bandLegend = chart.view === "intraday" && chart.bands ? ' <i class="sd-l-band"></i>±1σ' : "";
      var prevLegend = chart.group === "min" && num(chart.prev_close) === null ? "" : ' <i class="sd-l-prev"></i>昨收';
      return '<span class="sd-legend"><i class="sd-l-price"></i>价格 <i class="sd-l-avg"></i>均价' + prevLegend + bandLegend + "</span>";
    }
    var ov = state.overlay || "ma";
    var bits = '<i class="sd-k-up"></i>涨 <i class="sd-k-down"></i>跌';
    if (ov === "ma") bits += ' <i class="sd-l-ma5"></i>MA5 <i class="sd-l-ma10"></i>MA10 <i class="sd-l-ma20"></i>MA20 <i class="sd-l-ma60"></i>MA60';
    else if (ov === "ema") bits += ' <i class="sd-l-ma5"></i>EMA12 <i class="sd-l-ma10"></i>EMA26';
    else if (ov === "boll") bits += ' <i class="sd-l-boll"></i>BOLL';
    return '<span class="sd-legend">' + bits + "</span>";
  }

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
      headers: { Accept: "application/json" },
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
