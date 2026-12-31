/* 个股与多图交互式 K 线/分时 SVG 图表引擎（window.DeskChart）。
   负责图表渲染、滚轮/触控板阻尼缩放与平移、底部缩略导航滑块、时间段选择、
   长桥+IBKR 指标与画线工具、持仓/挂单参考线、十字光标、OHLC 抬头、实时推送与作用域级重试。 */
(function () {
  "use strict";

  var CHART_RETRY_MS = 3000;
  var PREFS_KEY = "desk.chartPrefs";
  var DRAW_PREFIX = "desk.chartDrawings.";
  var MAX_RIGHT_PAD = 16;
  var MAX_DRAWINGS = 30;
  var CFG = (typeof window !== "undefined" && window.DeskChartConfig) || (function () {
    var d = { ver: 4, period: "1min", overlay: "ma", sub: "vol", chartStyle: "auto", logScale: false, rthOnly: false, showHoldings: true, showBands: false };
    var extra = [["quarter", "季 K"], ["year", "年 K"], ["2min", "2 分"], ["3min", "3 分"], ["10min", "10 分"], ["30min", "30 分"]];
    var styles = [["auto", "默认图型"], ["candle", "实心蜡烛"], ["hollow", "空心蜡烛"], ["ohlc", "美国线"], ["line", "折线"], ["area", "面积图"]];
    var ranges = [["5d", "5日"], ["1m", "1月"], ["3m", "3月"], ["6m", "6月"], ["ytd", "YTD"], ["1y", "1年"], ["2y", "2年"], ["5y", "5年"], ["all", "全部"], ["custom", "自定义 ▾"]];
    try { if (typeof localStorage !== "undefined") { var r = JSON.parse(localStorage.getItem(PREFS_KEY) || "null"); if (r && typeof r === "object") Object.assign(d, r); if (!(r && r.period)) { var gp = JSON.parse(localStorage.getItem("desk.gPeriod") || "null"); if (gp) d.period = gp; } } } catch (e) {}
    var sv = function () { try { if (typeof localStorage !== "undefined") localStorage.setItem(PREFS_KEY, JSON.stringify(d)); } catch (e) {} };
    var sh = {
      DAILY_VIEWS: { day: 1, week: 1, month: 1, quarter: 1, year: 1 }, MIN_VIEWS: { "1min": 1, "2min": 1, "3min": 1, "5min": 1, "10min": 1, "15min": 1, "30min": 1, "60min": 1 },
      EXTRA_PERIODS: extra, STYLE_ITEMS: styles, RANGE_ITEMS: ranges,
      get: function () { return Object.assign({}, d); }, getRef: function () { return d; }, getPeriod: function () { return d.period; },
      setPeriod: function (p) { if (p) { d.period = p; sv(); } }, update: function (p) { if (p) { Object.assign(d, p); sv(); } return { prefs: Object.assign({}, d) }; }, save: sv,
      resolvedStyle: function (v) { return d.chartStyle !== "auto" ? d.chartStyle : ((v === "intraday" || v === "d5") ? "area" : "candle"); },
      renderCtoolsHtml: function (ad) { return '<button type="button" class="ct-btn" data-ct="rth">全时段</button><button type="button" class="ct-btn" data-ct="ind-menu">指标 ▾</button>' + (ad ? '<button type="button" class="ct-btn ct-act" data-ct="draw-menu">画线 ▾</button>' : ""); },
      renderIndMenuHtml: function () { return ""; }, renderDrawMenuHtml: function () { return ""; },
      renderRangebarHtml: function () { return '<span class="cr-lbl">区间</span>' + ranges.map(function (p) { return '<button type="button" class="cr-btn" data-range="' + p[0] + '">' + p[1] + "</button>"; }).join("") + '<span class="cr-meta num" id="cr-meta">--</span>'; },
      syncCtoolsBar: function () {}, positionPopover: function () {}, decoratePeriodsBar: function () {}
    };
    if (typeof window !== "undefined") window.DeskChartConfig = sh;
    return sh;
  })();
  var DAILY_VIEWS = CFG.DAILY_VIEWS, MIN_VIEWS = CFG.MIN_VIEWS, EXTRA_MIN_PERIODS = CFG.EXTRA_PERIODS, STYLE_ITEMS = CFG.STYLE_ITEMS;
  var watchSeq = 0;

  var prefs = CFG.getRef();
  var chromeCtx = null;
  var gridChromeCtx = null;
  var pendingRange = null;
  var toolMode = "pan";
  var trendAnchor = null;
  var drawPreview = null;
  var activeMeasure = null;
  var openPop = null;
  var chartHovered = false;
  var lastSessionExt = false;
  var cachedSnapHoldings = {};
  var cachedSnapOrders = {};
  var cachedSnapFills = {};

  function trading() {
    return typeof window !== "undefined" ? window.DeskChartTrading : null;
  }

  function maxRightPadFor(visSlots) {
    var trd = trading();
    return trd && trd.maxRightPadFor ? trd.maxRightPadFor(visSlots) : Math.max(MAX_RIGHT_PAD, 24, Math.round((visSlots || 0) * 0.65));
  }

  function applyHoldingsPayload(sym, source, el, replaceFills) {
    var s = normSym(sym);
    if (!s || !source) return false;
    var trd = trading();
    var nextRefs = extractStockRefLines(s, source);
    var prevRefs = cachedSnapHoldings[s];
    cachedSnapHoldings[s] = nextRefs;
    var prevOrds = cachedSnapOrders[s];
    var nextOrds = trd && trd.extractStockOrders ? trd.extractStockOrders(s, source) : [];
    cachedSnapOrders[s] = nextOrds;
    var prevFills = cachedSnapFills[s];
    var nextFills = trd && trd.extractStockFills
      ? trd.extractStockFills(s, source, prevFills, !!replaceFills)
      : (prevFills || []);
    cachedSnapFills[s] = nextFills;
    if (el && el._symbol === s) {
      var len = (el._fullBars || []).length, wasHome = el._pinnedRight && el._rightPad === defaultRightPad(el._view, len, el);
      el._refLines = nextRefs;
      el._stockOrders = nextOrds;
      el._stockFills = nextFills;
      if (wasHome) el._rightPad = defaultRightPad(el._view, len, el);
    }
    return JSON.stringify(prevRefs || []) !== JSON.stringify(nextRefs) ||
      JSON.stringify(prevOrds || []) !== JSON.stringify(nextOrds) ||
      JSON.stringify(prevFills || []) !== JSON.stringify(nextFills);
  }

  function $(id) { return document.getElementById(id); }

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function fmtNum(value, digits) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.fmtFixed) {
      return window.DeskCore.fmtFixed(value, digits);
    }
    if (value == null || value === "" || isNaN(Number(value))) return "--";
    return Number(value).toFixed(digits == null ? 2 : digits);
  }

  function fVol(value) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.fmtVol) {
      return window.DeskCore.fmtVol(value);
    }
    if (value == null || value === "" || isNaN(Number(value))) return "--";
    var n = Number(value);
    if (Math.abs(n) >= 1e8) return (n / 1e8).toFixed(2) + " 亿";
    if (Math.abs(n) >= 1e4) return (n / 1e4).toFixed(2) + " 万";
    return String(Math.round(n));
  }

  function signedPctText(value) {
    if (value == null || value === "" || isNaN(Number(value))) return "--";
    var n = Number(value);
    if (!isFinite(n)) return "--";
    return (n > 0 ? "+" : "") + n.toFixed(2) + "%";
  }

  function normSym(symbol) { return String(symbol || "").trim().toUpperCase().replace(/ /g, "."); }
  function savePrefs() { CFG.save(); }
  function resolvedStyle(view) { return CFG.resolvedStyle(view); }

  function getSymbolAlerts(symbol) { var t = trading(); return t && t.getSymbolAlerts ? t.getSymbolAlerts(symbol) : []; }
  function addSymbolAlert(symbol, price, refLast) { var t = trading(); return t && t.addSymbolAlert ? t.addSymbolAlert(symbol, price, refLast) : []; }
  function removeSymbolAlert(symbol, alertId) { var t = trading(); return t && t.removeSymbolAlert ? t.removeSymbolAlert(symbol, alertId) : []; }
  function checkPriceAlerts(quotesMap) { var t = trading(); return t && t.checkPriceAlerts ? t.checkPriceAlerts(quotesMap) : 0; }

  function drawScopeKey(symbol, view) {
    var grp = DAILY_VIEWS[view] ? "k" : "min";
    return DRAW_PREFIX + normSym(symbol) + "." + grp;
  }

  function loadDrawings(symbol, view) {
    if (!symbol) return [];
    try {
      if (typeof localStorage === "undefined") return [];
      var raw = JSON.parse(localStorage.getItem(drawScopeKey(symbol, view)) || "[]");
      if (!Array.isArray(raw)) return [];
      return raw.filter(function (item) {
        if (!item || typeof item !== "object") return false;
        if (item.type === "hline") return isFinite(Number(item.price)) && Number(item.price) > 0;
        if (item.type === "trend") {
          return item.t0 && item.t1 && isFinite(Number(item.p0)) && isFinite(Number(item.p1));
        }
        return false;
      }).slice(-MAX_DRAWINGS);
    } catch (err) {
      return [];
    }
  }

  function saveDrawings(symbol, view, list) {
    if (!symbol) return;
    try {
      if (typeof localStorage === "undefined") return;
      var trimmed = (list || []).slice(-MAX_DRAWINGS);
      localStorage.setItem(drawScopeKey(symbol, view), JSON.stringify(trimmed));
    } catch (err) {}
  }

  function isBig(el) { return !!(el && el.id === "big-chart"); }
  function canZoom(el) { return isBig(el) || !!(el && el._levels); }  // 自动交易的图也能缩放拖动，但不带画线和图上改单
  function barKey(bar) {
    if (!bar) return "";
    var d = String(bar.date || ""), t = String(bar.time || "");
    return t ? (d + " " + t) : d;
  }

  function homeSpanFor(view, fullLen, el) {
    if (!fullLen || el && el._past) return fullLen;  // 已截止的计划：整段都看得到
    if (!view || view === "day") return Math.min(fullLen, 126);
    if (MIN_VIEWS[view]) return Math.min(fullLen, view === "1min" ? 200 : 120);
    return fullLen;
  }

  function defaultRightPad(view, fullLen, el) {
    var home = homeSpanFor(view, fullLen, el), few = view === "intraday" || view === "d5" || !!MIN_VIEWS[view];  // 右边空出一块，标签不压在线上：挂单多的多留
    if (el && el._levels) { var pad = el._past ? Math.min(0.55, 200 / Math.max(1, el.clientWidth - 150)) : 2 / 7; return Math.round(home * pad / (1 - pad)); }  // 已截止的整段都在图里，按像素留出并排两个标签
    if (isBig(el) && fullLen >= 10 && (few || (el._stockOrders || []).length)) {
      var need = Math.min(0.35, 130 / Math.max(1, el.clientWidth - 150));  // 窄图要多留，才放得下一个标签
      return Math.round(home * ((el._stockOrders || []).length ? Math.max(0.25, el.clientWidth ? need / (1 - need) : 0) : 0.08));
    }
    if (fullLen >= 10 && view !== "intraday" && view !== "d5") return view === "1min" ? 2 : 3;
    return 0;
  }

  function findBarIndexByKey(bars, key) {
    if (!bars || !bars.length || !key) return -1;
    var best = -1;
    for (var i = 0; i < bars.length; i++) {
      var k = barKey(bars[i]);
      if (k === key) return i;
      if (k && k < key) best = i;
    }
    return best;
  }

  function findStartIndexByDate(bars, startDate) {
    if (!bars || !bars.length || !startDate) return 0;
    for (var i = 0; i < bars.length; i++) {
      var d = String(bars[i].date || "");
      if (d && d >= startDate) return i;
    }
    return Math.max(0, bars.length - 1);
  }

  function findEndIndexByDate(bars, endDate) {
    if (!bars || !bars.length || !endDate) return bars ? bars.length : 0;
    var last = -1;
    for (var i = 0; i < bars.length; i++) {
      var d = String(bars[i].date || "");
      if (d && d <= endDate) last = i;
    }
    return last >= 0 ? Math.min(bars.length, last + 1) : bars.length;
  }

  function shiftDateStr(dateStr, days) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(dateStr || ""));
    if (!m) return "";
    var dt = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])));
    dt.setUTCDate(dt.getUTCDate() - days);
    return dt.toISOString().slice(0, 10);
  }

  function deriveWin(winF, fullLen) {
    if (!fullLen) return { start: 0, end: 0 };
    var f = winF || { start: 0, end: fullLen };
    var end = Math.max(1, Math.min(fullLen, Math.round(f.end)));
    var span = Math.max(1, Math.min(end, Math.round(f.end - f.start)));
    var start = Math.max(0, end - span);
    return { start: start, end: end };
  }

  function clearChartRetry(el) {
    if (!el || !el._retry) return;
    try { el._retry.clear(); } catch (err) {}
    el._retry = null;
  }

  function clearChartObserver(el) {
    if (!el) return;
    if (el._resizeRaf && typeof cancelAnimationFrame === "function") {
      try { cancelAnimationFrame(el._resizeRaf); } catch (err) {}
    }
    el._resizeRaf = 0;
    el._resizeScheduled = false;
    if (el._drawRaf && typeof cancelAnimationFrame === "function") {
      try { cancelAnimationFrame(el._drawRaf); } catch (err) {}
    }
    el._drawRaf = 0;
    el._drawScheduled = false;
    if (el._resizeObs && typeof el._resizeObs.disconnect === "function") {
      try { el._resizeObs.disconnect(); } catch (err) {}
    }
    el._resizeObs = null;
  }

  function stopChartRequest(el) {
    if (!el) return;
    clearChartObserver(el);
    if (el._liveRaf) {
      if (typeof cancelAnimationFrame === "function") cancelAnimationFrame(el._liveRaf);
      else clearTimeout(el._liveRaf);
      el._liveRaf = 0;
    }
    if (el._abort) {
      try { el._abort(); } catch (err) {}
      el._abort = null;
    }
    clearChartRetry(el);
  }

  function showChartMiss(el) {
    if (!el) return;
    el._bars = null;
    el._chartMeta = null;
    el.innerHTML = '<div class="chart-miss">--</div>';
    if (isBig(el)) {
      paintOhlc(null);
      syncChromePostDraw(el);
    }
  }

  function chartBox(el, fallback) {
    var w = fallback && fallback.w > 40 ? fallback.w : 640;
    var h = fallback && fallback.h > 40 ? fallback.h : 280;
    if (el && el.clientWidth > 40) w = el.clientWidth;
    if (el && el.clientHeight > 40) h = el.clientHeight;
    return { w: Math.round(w), h: Math.round(h) };
  }

  function sameBox(a, b) {
    return !!(a && b && Math.abs((a.w || 0) - (b.w || 0)) < 2 && Math.abs((a.h || 0) - (b.h || 0)) < 2);
  }

  function barField(bar, keys) {
    bar = bar || {};
    for (var i = 0; i < keys.length; i++) {
      var value = bar[keys[i]];
      if (value != null && value !== "") return value;
    }
    return null;
  }

  function findPrevClose(bar, el) {
    if (!bar) return null;
    if (bar.ref != null && isFinite(Number(bar.ref)) && Number(bar.ref) > 0) return Number(bar.ref);
    var full = el && el._fullBars;
    if (!full || !full.length) return null;
    var key = barKey(bar);
    var idx = findBarIndexByKey(full, key);
    if (idx > 0 && full[idx - 1] && isFinite(Number(full[idx - 1].close))) {
      return Number(full[idx - 1].close);
    }
    return null;
  }

  function paintOhlc(bar, el) {
    var info = $("s-info");
    if (!info || (window._sTab && window._sTab !== "图表")) return;
    var when = barField(bar, ["time", "date", "t"]);
    var date = barField(bar, ["date"]);
    var stamp = (date && when && date !== when) ? (date + " " + when) : when;
    if (stamp && bar) stamp += (window.DeskCore && DeskCore.localText ? DeskCore.localText(bar) : "") + (bar.session_zh ? " · " + String(bar.session_zh) : "");
    var open = barField(bar, ["open", "o"]);
    var high = barField(bar, ["high", "h"]);
    var low = barField(bar, ["low", "l"]);
    var close = barField(bar, ["close", "c"]);
    var vol = barField(bar, ["volume", "vol", "v"]);
    var prevC = findPrevClose(bar, el || $("big-chart"));
    var chg = bar && bar.chg != null && isFinite(Number(bar.chg)) ? Number(bar.chg) : (close != null && prevC != null ? Number(close) - prevC : null);
    var chgPct = bar && bar.chg_pct != null && isFinite(Number(bar.chg_pct)) ? Number(bar.chg_pct) * 100 : (chg != null && prevC ? (chg / prevC) * 100 : null);
    var ampBase = prevC || (open != null ? Number(open) : null);
    var amp = (high != null && low != null && ampBase && ampBase > 0) ? ((Number(high) - Number(low)) / ampBase) * 100 : null;
    var chgCls = chg == null || chg === 0 ? "" : (chg > 0 ? " up" : " down");
    var chgStr = chg == null ? "--" : ((chg > 0 ? "+" : "") + fmtNum(chg, 2) + (chgPct == null ? "" : " (" + signedPctText(chgPct) + ")"));

    var indParts = [];
    if (bar) {
      var view = el && el._view ? el._view : (chromeCtx && chromeCtx.period);
      var isMinLine = view === "intraday" || view === "d5";
      if (isMinLine && bar.avg != null) {
        indParts.push('<span><span class="k">均价</span><span class="v">' + esc(fmtNum(bar.avg, 2)) + "</span></span>");
      } else if (!isMinLine) {
        if (prefs.overlay === "ma") {
          [["MA5", "ma5"], ["MA10", "ma10"], ["MA20", "ma20"], ["MA60", "ma60"]].forEach(function (pair) {
            if (bar[pair[1]] != null) indParts.push('<span><span class="k">' + pair[0] + '</span><span class="v">' + esc(fmtNum(bar[pair[1]], 2)) + "</span></span>");
          });
        } else if (prefs.overlay === "ema") {
          [["EMA12", "ema12"], ["EMA26", "ema26"]].forEach(function (pair) {
            if (bar[pair[1]] != null) indParts.push('<span><span class="k">' + pair[0] + '</span><span class="v">' + esc(fmtNum(bar[pair[1]], 2)) + "</span></span>");
          });
        } else if (prefs.overlay === "boll" && bar.boll_mid != null) {
          indParts.push('<span><span class="k">BOLL</span><span class="v">' + esc(fmtNum(bar.boll_up, 2) + " / " + fmtNum(bar.boll_mid, 2) + " / " + fmtNum(bar.boll_dn, 2)) + "</span></span>");
        }
      }
      if (prefs.sub === "macd" && bar.macd != null) {
        indParts.push('<span><span class="k">MACD</span><span class="v">' + esc(fmtNum(bar.macd, 2) + " / " + fmtNum(bar.macd_signal, 2) + " / " + fmtNum(bar.macd_hist, 2)) + "</span></span>");
      } else if (prefs.sub === "kdj" && bar.k != null) {
        indParts.push('<span><span class="k">KDJ</span><span class="v">' + esc(fmtNum(bar.k, 1) + " / " + fmtNum(bar.d, 1) + " / " + fmtNum(bar.j, 1)) + "</span></span>");
      } else if (prefs.sub === "rsi" && bar.rsi != null) {
        indParts.push('<span><span class="k">RSI(14)</span><span class="v">' + esc(fmtNum(bar.rsi, 2)) + "</span></span>");
      }
    }

    var vma5 = barField(bar, ["vma5"]);
    var vma20 = barField(bar, ["vma20"]);
    if (prefs.sub === "vol") {
      if (vma5 != null) indParts.push('<span class="ind-i"><span class="k">VOL MA5</span><span class="v">' + esc(fVol(vma5)) + "</span></span>");
      if (vma20 != null) indParts.push('<span class="ind-i"><span class="k">MA20</span><span class="v">' + esc(fVol(vma20)) + "</span></span>");
    }

    var fillBadge = "";
    var chartHost = el || $("big-chart");
    var trd = trading();
    if (bar && chartHost && chartHost._bars && trd && trd.barFillSummaryHtml) {
      var bIdx = chartHost._bars.indexOf(bar);
      if (bIdx >= 0) fillBadge = trd.barFillSummaryHtml(chartHost, bIdx);
    }

    info.innerHTML = '<div class="ohlc ohlc-main num">' +
      (stamp ? '<span><span class="k">时间</span><span class="v">' + esc(String(stamp)) + "</span></span>" : "") +
      '<span><span class="k">开</span><span class="v">' + esc(fmtNum(open, 2)) + "</span></span>" +
      '<span><span class="k">高</span><span class="v">' + esc(fmtNum(high, 2)) + "</span></span>" +
      '<span><span class="k">低</span><span class="v">' + esc(fmtNum(low, 2)) + "</span></span>" +
      '<span><span class="k">收</span><span class="v">' + esc(fmtNum(close, 2)) + "</span></span>" +
      '<span><span class="k">涨跌</span><span class="v' + chgCls + '">' + esc(chgStr) + "</span></span>" +
      '<span><span class="k">振幅</span><span class="v">' + esc(amp == null ? "--" : amp.toFixed(2) + "%") + "</span></span>" +
      '<span><span class="k">成交量</span><span class="v">' + esc(vol == null || vol === "" ? "--" : fVol(vol)) + "</span></span>" +
      fillBadge +
      "</div>" + (indParts.length ? '<div class="ind-strip num">' + indParts.join("") + "</div>" : "");
  }

  function resolveDrawingsForWindow(el, slice, i0) {
    if (!isBig(el)) return [];
    var full = el._fullBars || [];
    var raw = loadDrawings(el._symbol, el._view);
    if (drawPreview) raw = raw.concat([drawPreview]);
    if (!raw.length || !slice || !slice.length) return [];
    var out = [];
    raw.forEach(function (dr) {
      if (!dr) return;
      if (dr.type === "hline") {
        out.push({ type: "hline", price: Number(dr.price), preview: !!dr.preview });
      } else if (dr.type === "trend") {
        var idx0 = findBarIndexByKey(full, dr.t0);
        var idx1 = findBarIndexByKey(full, dr.t1);
        if (idx0 < 0 || idx1 < 0) return;
        out.push({
          type: "trend",
          s0: idx0 - i0,
          p0: Number(dr.p0),
          s1: idx1 - i0,
          p1: Number(dr.p1),
          preview: !!dr.preview
        });
      }
    });
    return out;
  }

  function resolveMeasureForWindow(el, i0, len) {
    if (!isBig(el) || !activeMeasure) return null;
    var full = el._fullBars || [];
    var idx0 = findBarIndexByKey(full, activeMeasure.t0);
    var idx1 = findBarIndexByKey(full, activeMeasure.t1);
    if (idx0 < 0 || idx1 < 0) return null;
    return {
      i0: Math.max(0, Math.min(len - 1, idx0 - i0)),
      i1: Math.max(0, Math.min(len - 1, idx1 - i0)),
      p0: activeMeasure.p0,
      p1: activeMeasure.p1
    };
  }

  function extractStockRefLines(symbol, source) {
    var target = normSym(symbol);
    if (!target || !source) return [];
    var lines = [];
    var positions = source.stocks || source.positions || [];
    (positions || []).forEach(function (p) {
      if (!p || normSym(p.symbol) !== target) return;
      var sec = String(p.sec_type || "STK").toUpperCase();
      if (sec !== "STK" || p.expiry || Number(p.strike) > 0 || p.right) return;
      var qty = Number(p.qty || 0);
      var cost = Number(p.avg_cost || 0);
      if (!qty || !isFinite(cost) || cost <= 0 || cost >= 1e9) return;
      lines.push({ price: cost, kind: "cost", label: "持仓 " + fmtNum(cost, 2) });
    });
    return lines;
  }

  function redrawZoomedChart(el) {
    if (!el || !el._fullBars || !el._fullBars.length) return false;
    var full = el._fullBars;
    el._win = deriveWin(el._winF || el._win, full.length);
    var slice = full.slice(el._win.start, el._win.end);
    return drawChart(el, slice, el._chartMeta || {}, el._fixedBox || chartBox(el, el._box), true);
  }

  function scheduleRedraw(el) {
    if (!el || !el._fullBars || !el._fullBars.length) return;
    if (typeof requestAnimationFrame !== "function") {
      redrawZoomedChart(el);
      return;
    }
    if (el._drawScheduled) return;
    el._drawScheduled = true;
    el._drawRaf = requestAnimationFrame(function () {
      el._drawScheduled = false;
      el._drawRaf = 0;
      if (el.isConnected === false || !el._fullBars || !el._fullBars.length) return;
      redrawZoomedChart(el);
    });
  }

  function applyWindowSlots(el, vStart, vEnd) {
    var full = el && el._fullBars;
    if (!full || !full.length) return;
    var fullLen = full.length;
    var visSlots = Math.max(1, vEnd - vStart);
    var maxPad = canZoom(el) ? maxRightPadFor(visSlots) : 0;
    var maxTotal = fullLen + maxPad;
    if (visSlots > maxTotal) visSlots = maxTotal;
    if (vStart < 0) {
      vStart = 0;
      vEnd = Math.min(maxTotal, visSlots);
    }
    if (vEnd > maxTotal) {
      vEnd = maxTotal;
      vStart = Math.max(0, vEnd - visSlots);
    }
    if (vEnd > fullLen) {
      el._rightPad = canZoom(el) ? Math.min(maxPad, vEnd - fullLen) : 0;
      el._winF = { start: Math.max(0, Math.min(fullLen - 1, vStart)), end: fullLen };
      el._pinnedRight = true;
    } else {
      el._rightPad = 0;
      el._winF = { start: Math.max(0, vStart), end: Math.min(fullLen, vEnd) };
      el._pinnedRight = vEnd >= fullLen - 0.5;
    }
    var w = deriveWin(el._winF, fullLen);
    el._anchorRightKey = barKey(full[Math.max(0, w.end - 1)]);
  }

  function panChart(el, deltaBars) {
    if (!el || !el._fullBars || !el._fullBars.length || !isFinite(deltaBars)) return;
    var fullLen = el._fullBars.length;
    var f = el._winF || { start: 0, end: fullLen };
    var rp = el._rightPad || 0;
    var visSlots = Math.max(1, (f.end - f.start) + rp);
    var vEnd = f.end + rp + deltaBars;
    var minEnd = Math.min(fullLen, visSlots);
    var maxEnd = fullLen + (canZoom(el) ? maxRightPadFor(visSlots) : 0);
    vEnd = Math.max(minEnd, Math.min(maxEnd, vEnd));
    el._rangeId = "";
    applyWindowSlots(el, vEnd - visSlots, vEnd);
    scheduleRedraw(el);
  }

  function zoomChart(el, factor, ratio) {
    if (!el || !el._fullBars || el._fullBars.length < 4 || !isFinite(factor)) return;
    var fullLen = el._fullBars.length;
    var f = el._winF || { start: 0, end: fullLen };
    var rp = el._rightPad || 0;
    var curSlots = Math.max(1, (f.end - f.start) + rp);
    var minSlots = Math.min(5, fullLen);
    var maxSlots = fullLen + (canZoom(el) ? rp : 0);
    var nextSlots = Math.max(minSlots, Math.min(maxSlots, curSlots * factor));
    if (Math.abs(nextSlots - curSlots) < 0.01) return;
    var anchorRatio = typeof ratio === "number" && isFinite(ratio) ? Math.max(0, Math.min(1, ratio)) : 0.5;
    var anchorSlot = f.start + curSlots * anchorRatio;
    var nextStart = anchorSlot - nextSlots * anchorRatio;
    var nextEnd = nextStart + nextSlots;
    var maxEnd = fullLen + (canZoom(el) ? rp : 0);
    if (nextEnd > maxEnd) {
      nextEnd = maxEnd;
      nextStart = Math.max(0, nextEnd - nextSlots);
    }
    el._rangeId = "";
    applyWindowSlots(el, nextStart, nextEnd);
    redrawZoomedChart(el);
  }

  function jumpToEdge(el, side) {
    if (!el || !el._fullBars || !el._fullBars.length) return;
    var fullLen = el._fullBars.length;
    var f = el._winF || { start: 0, end: fullLen };
    var span = Math.max(1, Math.min(fullLen, f.end - f.start));
    if (side === "left") {
      el._winF = { start: 0, end: span };
      el._rightPad = 0;
      el._pinnedRight = span >= fullLen - 0.5;
      el._anchorRightKey = barKey(el._fullBars[Math.max(0, Math.round(span) - 1)]);
    } else {
      el._winF = { start: Math.max(0, fullLen - span), end: fullLen };
      el._rightPad = canZoom(el) ? defaultRightPad(el._view, fullLen, el) : 0;
      el._pinnedRight = true;
      el._anchorRightKey = barKey(el._fullBars[fullLen - 1]);
    }
    el._rangeId = "";
    redrawZoomedChart(el);
  }

  function resetChartZoom(el) {
    if (!el || !el._fullBars || !el._fullBars.length) return;
    var fullLen = el._fullBars.length;
    var homeSpan = canZoom(el) ? homeSpanFor(el._view, fullLen, el) : fullLen;
    el._winF = { start: Math.max(0, fullLen - homeSpan), end: fullLen };
    el._rightPad = canZoom(el) ? defaultRightPad(el._view, fullLen, el) : 0;
    el._pinnedRight = true;
    el._anchorRightKey = barKey(el._fullBars[fullLen - 1]);
    el._yScale = 1;
    el._yRange = null;
    el._lockedPadR = 0;
    el._rangeId = "";
    activeMeasure = null;
    updateMeasureTip(null);
    redrawZoomedChart(el);
  }

  function resetChartY(el) {
    if (!el || !el._fullBars || !el._fullBars.length) return;
    el._yScale = 1;
    el._yRange = null;
    el._lockedPadR = 0;
    redrawZoomedChart(el);
  }

  function computeShiftedYRange(lo0, hi0, dyPx, m) {
    var trd = trading();
    if (trd && trd.computeShiftedYRange) return trd.computeShiftedYRange(lo0, hi0, dyPx, m);
    var spanYPx = Math.max(1, (m.ph - m.topInset - m.botInset) * Math.max(0.001, m.scaleY));
    var dPrice = (dyPx / spanYPx) * (hi0 - lo0);
    return { lo: Math.max(0.0001, lo0 + dPrice), hi: Math.max(0.0002, hi0 + dPrice) };
  }

  function panChartY(el, dyPx) {
    if (!el || !el._fullBars || !el._fullBars.length || !isFinite(dyPx)) return;
    var m = readChartMetrics(el);
    if (!isFinite(m.lo) || !isFinite(m.hi) || m.hi <= m.lo) return;
    if (!el._lockedPadR) el._lockedPadR = Math.max(48, m.svgW - (m.plotL + m.plotW));
    el._yRange = computeShiftedYRange(m.lo, m.hi, dyPx, m);
    scheduleRedraw(el);
  }

  function centerYOnPrice(el, targetPx) {
    if (!el || !el._fullBars || !el._fullBars.length || !isFinite(targetPx) || !(targetPx > 0)) return;
    var m = readChartMetrics(el);
    var trd = trading();
    var next = trd && trd.centerYRange ? trd.centerYRange(m, targetPx) : null;
    if (!next) return;
    if (!el._lockedPadR) el._lockedPadR = Math.max(48, m.svgW - (m.plotL + m.plotW));
    el._yRange = next;
    redrawZoomedChart(el);
  }

  function scaleChartY(el, factor) {
    if (!el || !el._fullBars || !el._fullBars.length || !isFinite(factor) || !(factor > 0)) return;
    var trd = trading();
    if (el._yRange && trd && trd.scaleYRange) {
      var scaled = trd.scaleYRange(el._yRange.lo, el._yRange.hi, factor, readChartMetrics(el).log);
      if (scaled) { el._yRange = scaled; redrawZoomedChart(el); return; }
    }
    if (el._levels && !el._yRange && trd && trd.scaleYRange) { var now = readChartMetrics(el); el._yRange = trd.scaleYRange(now.lo, now.hi, factor, now.log); redrawZoomedChart(el); return; }
    var cur = typeof el._yScale === "number" && isFinite(el._yScale) && el._yScale > 0 ? el._yScale : 1;
    var next = Math.max(0.35, Math.min(4.0, cur * factor));
    if (Math.abs(next - cur) < 0.002) return;
    el._yScale = next;
    redrawZoomedChart(el);
  }

  function applyPendingRange(el) {
    if (!el || !el._pendingRange || !el._fullBars || !el._fullBars.length) return false;
    var pr = el._pendingRange;
    if (pr.gen !== el._gen || pr.view !== el._view) return false;
    el._pendingRange = null;
    var full = el._fullBars;
    var fullLen = full.length;
    var sIdx = 0;
    var eIdx = fullLen;
    if (pr.rangeId === "all") {
      sIdx = 0;
      eIdx = fullLen;
    } else if (pr.rangeId === "custom") {
      if (pr.startDate) sIdx = findStartIndexByDate(full, pr.startDate);
      if (pr.endDate) eIdx = findEndIndexByDate(full, pr.endDate);
      if (eIdx <= sIdx) eIdx = Math.min(fullLen, sIdx + 1);
    } else if (pr.startDate) {
      sIdx = findStartIndexByDate(full, pr.startDate);
      eIdx = fullLen;
    }
    el._winF = { start: sIdx, end: eIdx };
    el._pinnedRight = eIdx >= fullLen;
    el._rightPad = el._pinnedRight ? defaultRightPad(el._view, fullLen, el) : 0;
    el._anchorRightKey = barKey(full[Math.max(0, eIdx - 1)]);
    el._rangeId = pr.rangeId || "";
    el._yScale = 1;
    el._yRange = null;
    el._lockedPadR = 0;
    el._hasWin = true;
    el._winSym = el._symbol;
    el._winView = el._view;
    return true;
  }

  function resolveLiveQuoteFor(el, chart) {
    if (el && el._past) return { price: null, base: null, suppress: true, label: "", session: "" };  // 已截止的计划：不看现在的价
    var sym = el && el._symbol ? normSym(el._symbol) : "";
    var dtQ = (sym && typeof window !== "undefined" && window.DeskTable && DeskTable.getQuote) ? DeskTable.getQuote(sym) : null;
    var locQ = el && el._liveQuote && (!el._liveQuote.symbol || el._liveQuote.symbol === sym) ? el._liveQuote : null;
    var q = (dtQ && locQ) ? (Number(locQ.quote_ts || 0) > Number(dtQ.quote_ts || 0) ? locQ : dtQ) : (dtQ || locQ);
    var hasEmptyMeta = !!(chart && Object.prototype.hasOwnProperty.call(chart, "live_price") && chart.live_price == null);
    var qIsBlocked = isStaleOrNoneQuote(q);
    var cTs = Number((chart && chart.quote_ts) || 0), qTs = Number((q && q.quote_ts) || 0);
    var metaBlocksQ = !!(hasEmptyMeta && (!qTs || !cTs || cTs >= qTs));
    var px = (!qIsBlocked && !metaBlocksQ && q && q.last != null && isFinite(Number(q.last)) && Number(q.last) > 0) ? Number(q.last) : null;
    var base = q && q.prev != null && isFinite(Number(q.prev)) && Number(q.prev) > 0 ? Number(q.prev) : null;
    if (px === null && !qIsBlocked && !hasEmptyMeta && chart && chart.live_price != null && isFinite(Number(chart.live_price)) && Number(chart.live_price) > 0) px = Number(chart.live_price);
    var suppress = (px === null) && (qIsBlocked || hasEmptyMeta);
    var lbl = (!qIsBlocked && !metaBlocksQ && q && (q.label || q.display_label)) ? String(q.label || q.display_label) : ((chart && chart.live_price_label) ? String(chart.live_price_label) : "");
    var sessCode = (!qIsBlocked && !metaBlocksQ && q && q.session_kind) ? String(q.session_kind) : ((chart && chart.live_price_session) ? String(chart.live_price_session) : "");
    if (px === null && !suppress && el && el._fullBars && el._fullBars.length) {
      for (var fi = el._fullBars.length - 1; fi >= 0; fi--) { var fc = Number(el._fullBars[fi] && el._fullBars[fi].close); if (isFinite(fc) && fc > 0) { px = fc; break; } }
    }
    return { price: px, base: base, suppress: suppress, label: lbl, session: sessCode };
  }

  function drawChart(el, bars, chart, box, isSubView) {
    if (!el || !bars || !bars.length || !window.StockDetail || !StockDetail.chartSvg) return false;
    var size = box || el._box || { w: el.clientWidth || 640, h: el.clientHeight || 280 };
    var i0 = 0;
    if (!isSubView) {
      var fullLen = bars.length;
      el._fullBars = bars.slice();
      if (!canZoom(el)) {
        var gSpan = homeSpanFor(el._view, fullLen);
        el._winF = { start: Math.max(0, fullLen - gSpan), end: fullLen };
        el._win = deriveWin(el._winF, fullLen);
        el._rightPad = 0;
        el._pinnedRight = true;
        bars = el._fullBars.slice(el._win.start, el._win.end);
        i0 = el._win.start;
      } else if (applyPendingRange(el)) {
        el._win = deriveWin(el._winF, fullLen);
        bars = el._fullBars.slice(el._win.start, el._win.end);
        i0 = el._win.start;
      } else if (el._hasWin && el._winSym === el._symbol && el._winView === el._view && el._winF) {
        var span = Math.max(1, Math.min(fullLen, el._winF.end - el._winF.start));
        if (el._pinnedRight) {
          var keepFull = el._winF.start <= 0 && (el._view === "intraday" || el._view === "d5");
          el._winF = { start: keepFull ? 0 : Math.max(0, fullLen - span), end: fullLen };
        } else if (el._anchorRightKey) {
          var idx = findBarIndexByKey(el._fullBars, el._anchorRightKey);
          var nextEnd = idx >= 0 ? Math.max(span, Math.min(fullLen, idx + 1)) : fullLen;
          el._winF = { start: Math.max(0, nextEnd - span), end: nextEnd };
        } else {
          var ce = Math.min(fullLen, Math.max(span, el._winF.end));
          el._winF = { start: Math.max(0, ce - span), end: ce };
        }
        el._win = deriveWin(el._winF, fullLen);
        bars = el._fullBars.slice(el._win.start, el._win.end);
        i0 = el._win.start;
      } else {
        var homeSpan = homeSpanFor(el._view, fullLen, el);
        el._winF = { start: Math.max(0, fullLen - homeSpan), end: fullLen };
        el._pinnedRight = true;
        el._rightPad = defaultRightPad(el._view, fullLen, el);
        el._anchorRightKey = barKey(el._fullBars[fullLen - 1]);
        el._rangeId = "";
        el._hasWin = true;
        el._winSym = el._symbol;
        el._winView = el._view;
        el._win = deriveWin(el._winF, fullLen);
        bars = el._fullBars.slice(el._win.start, el._win.end);
        i0 = el._win.start;
      }
    } else if (el._win) {
      i0 = el._win.start || 0;
    }
    var yScale = typeof el._yScale === "number" && isFinite(el._yScale) && el._yScale > 0 ? el._yScale : 1;
    var fullTotal = el._fullBars && el._fullBars.length ? el._fullBars.length : bars.length;
    var liveInfo = resolveLiveQuoteFor(el, chart || {});
    var renderBox = { w: size.w, h: size.h, yScale: yScale, tailInView: !isSubView || (el._win ? el._win.end : fullTotal) >= fullTotal };
    if (liveInfo.price !== null) renderBox.livePrice = liveInfo.price;
    if (liveInfo.suppress) renderBox.suppressLivePrice = true;
    if (liveInfo.base !== null) renderBox.liveBase = liveInfo.base;
    if (liveInfo.label) renderBox.liveLabel = liveInfo.label;
    if (liveInfo.session) renderBox.liveSession = liveInfo.session;
    el._drawnLivePx = liveInfo.price;
    var trd = trading();
    // 主图与多图宫格统一套用 DeskChartConfig 渲染偏好（指标/图型/对数/波动带/持仓参考线）
    renderBox.overlay = prefs.overlay;
    renderBox.sub = prefs.sub;
    renderBox.chartStyle = resolvedStyle(el._view);
    renderBox.logScale = !(el._view === "intraday" || el._view === "d5") && !!prefs.logScale;
    renderBox.showBands = !!prefs.showBands;
    var baseRefs = prefs.showHoldings ? ((el._refLines || (el._symbol && cachedSnapHoldings[el._symbol]) || []).slice()) : [];
    var ords = prefs.showHoldings && !el._levels && el._symbol && trd && trd.orderRefs ? el._stockOrders || cachedSnapOrders[el._symbol] || [] : [];
    if (ords.length) baseRefs = baseRefs.concat(trd.orderRefs(ords, el._ordSel, isBig(el) ? el._ordDragState : null));
    if (el._symbol) {
      getSymbolAlerts(el._symbol).forEach(function (a) {
        baseRefs.push({ kind: "alert", price: a.price, label: (a.armed ? "预警 " : "已触发 ") + fmtNum(a.price, 2) });
      });
    }
    if (el._levels) {  // 自动交易详情页：只画这条计划的线，每条都要看得见
      baseRefs = el._levels;
      var ys = baseRefs.map(function (r) { return r.price; });
      bars.forEach(function (b) { ys.push(Number(b.high), Number(b.low)); });
      if (liveInfo.price !== null) ys.push(liveInfo.price);
      var yLo = Math.min.apply(null, ys), yHi = Math.max.apply(null, ys), yPad = (yHi - yLo) * 0.06;
      renderBox.yRange = { lo: yLo - yPad, hi: yHi + yPad };
    }
    if (baseRefs.length) renderBox.refLines = baseRefs;
    if (canZoom(el)) {
      renderBox.rightPad = el._rightPad || 0;
      renderBox.pctBase = liveInfo.base !== null ? liveInfo.base : (chart || {}).prev_close;
      if (el._yRange && isFinite(el._yRange.lo) && isFinite(el._yRange.hi) && el._yRange.hi > el._yRange.lo) renderBox.yRange = el._yRange;
      if (el._lockedPadR > 0) renderBox.lockedPadR = el._lockedPadR;
    }
    if (trd && trd.matchFillsToBars && (el._levels || isBig(el) && prefs.showHoldings)) {
      var matchedFills = trd.matchFillsToBars(bars, el._stockFills || [], el._view, !!el._rth);
      renderBox.barFills = matchedFills; renderBox.pickLink = el._pickLink;
      var fMap = {};
      matchedFills.forEach(function (entry) { fMap[entry.idx] = entry; });
      el._barFillMap = fMap;
    } else { el._barFillMap = null; }
    if (isBig(el)) {
      if (ords.length) renderBox.nearOrderPrices = trd.mergeSamePrice(ords).map(function (o) { return o.price; });
      renderBox.drawings = resolveDrawingsForWindow(el, bars, i0);
      renderBox.measure = resolveMeasureForWindow(el, i0, bars.length);
    }
    var svg = StockDetail.chartSvg(bars, chart || {}, i0, renderBox);
    if (!svg) return false;
    el._box = size;
    el._bars = bars;
    el._chartMeta = chart || {};
    el.innerHTML = svg; if (el._onDraw) el._onDraw(readChartMetrics(el));
    el._chart = {
      destroy: function () {
        el.innerHTML = "";
        el._bars = el._fullBars = el._win = el._winF = el._yRange = el._barFillMap = el._ordDragState = el._chartMeta = null;
        el._hasWin = false; el._rightPad = 0; el._yScale = 1; el._lockedPadR = 0; el._lastHoverClient = null;
        var t = trading(); if (isBig(el) && t && t.clearOverlays) t.clearOverlays();
      }
    };
    if (isBig(el)) {
      bindCrosshair(el, bars);
      if (trd && trd.renderOverlays) {
        trd.renderOverlays(el, readChartMetrics(el), { showHoldings: !!prefs.showHoldings });
      }
      if (el._lastHoverClient && el._paintHoverAt) el._paintHoverAt(el._lastHoverClient.x, el._lastHoverClient.y);
      else paintOhlc(bars[bars.length - 1]);
      var zoomed = el._fullBars && el._win && (el._win.start > 0 || el._win.end < el._fullBars.length);
      if (el.classList && el.classList.toggle) el.classList.toggle("is-zoomed", !!zoomed);
      syncChromePostDraw(el);
    } else if (canZoom(el)) {
      bindCrosshair(el); if (el._lastHoverClient) el._paintHoverAt(el._lastHoverClient.x, el._lastHoverClient.y);
    }
    return true;
  }

  function armChartRetry(el, sc, gen, fn) {
    clearChartRetry(el);
    if (!el || el._gen !== gen || !sc || !sc.timeout) return;
    var run = function () {
      el._retry = null;
      if (el._gen !== gen || el.isConnected === false) return;
      fn();
    };
    // 只交给页面作用域。离开页面会清掉这个定时器。不要用没人取消的 setTimeout，否则脚本跑完进程退不出去。
    el._retry = sc.timeout(run, CHART_RETRY_MS);
  }

  function armChartWatch(sc, symbol) {
    if (!sc || !sc.track || !symbol) return "";
    sc._watched = sc._watched || {};
    if (sc._watched[symbol]) return sc._watched[symbol];
    var wid = "w" + (++watchSeq);
    sc._watched[symbol] = wid;
    sc.track(function () {
      var live = typeof window !== "undefined" ? window.__PANEL_LIVE : null;
      if (live && typeof live.syncView === "function") {
        live.syncView({ detail: null });
      }
      var needHttpRelease = (sc._httpWatched && sc._httpWatched[symbol]) || !(live && typeof live.isWsReady === "function" && live.isWsReady());
      if (needHttpRelease) {
        var cTok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
        fetch("/api/stock/watch?symbol=" + encodeURIComponent(symbol) + "&watch_id=" + encodeURIComponent(wid), { method: "DELETE", credentials: "same-origin", headers: cTok ? { "X-CSRF-Token": cTok } : undefined, keepalive: true }).catch(function () {});
      }
    });
    return wid;
  }

  function syncChartSize(el, force) {
    if (!el || el.isConnected === false || !el._bars || !el._bars.length) return false;
    if (el._fixedBox) return false;
    if (el.clientWidth <= 40 || el.clientHeight <= 40) return false;
    var next = { w: Math.round(el.clientWidth), h: Math.round(el.clientHeight) };
    if (!force && sameBox(el._box, next)) return false;
    el._box = next;
    if (el._fullBars && el._fullBars.length && el._win && (el._win.start > 0 || el._win.end < el._fullBars.length || (el._rightPad || 0) > 0)) {
      return redrawZoomedChart(el);
    }
    return drawChart(el, el._fullBars || el._bars, el._chartMeta || {}, next);
  }

  function observeChartResize(el, sc, gen) {
    clearChartObserver(el);
    if (!el || typeof window === "undefined" || typeof window.ResizeObserver !== "function") return;
    var obs = new window.ResizeObserver(function () {
      if (el._gen !== gen || el.isConnected === false || !el._bars || !el._bars.length) return;
      var run = function () {
        el._resizeRaf = 0;
        if (el._gen !== gen || el.isConnected === false) return;
        syncChartSize(el, false);
      };
      if (typeof window.requestAnimationFrame === "function") {
        if (el._resizeRaf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(el._resizeRaf);
        el._resizeRaf = window.requestAnimationFrame(run);
      } else {
        run();
      }
    });
    el._resizeObs = obs;
    try { obs.observe(el); } catch (err) { clearChartObserver(el); }
  }

  function loadChart(symbol, view, el, sc, box, onDetailData) {
    if (!el || !symbol) return;
    var gen = (el._gen || 0) + 1;
    el._gen = gen;
    stopChartRequest(el);
    if (el._chart && el._chart.destroy) {
      try { el._chart.destroy(); } catch (err) {}
      el._chart = null;
    }
    el.innerHTML = "";
    el._bars = el._fullBars = el._win = el._winF = el._yRange = el._ordDragState = el._chartMeta = el._liveQuote = null;
    el._hasWin = false; el._rightPad = 0; el._yScale = 1; el._lockedPadR = 0; el._drawnLivePx = null; el._lastHoverClient = null;
    el._symbol = normSym(symbol); el._view = view; el._fixedBox = box || null; el._box = box || null;
    if (isBig(el)) {
      var tClr = trading(); if (tClr && tClr.clearOverlays) tClr.clearOverlays();
      trendAnchor = null;
      drawPreview = null;
      activeMeasure = null;
      updateMeasureTip(null);
      if (pendingRange && pendingRange.symbol === el._symbol && pendingRange.view === view) {
        el._pendingRange = {
          gen: gen,
          view: view,
          rangeId: pendingRange.rangeId,
          startDate: pendingRange.startDate,
          endDate: pendingRange.endDate
        };
      } else {
        el._pendingRange = null;
      }
      pendingRange = null;
      var cached = cachedSnapHoldings[el._symbol];
      if (cached) el._refLines = cached;
      el._stockOrders = cachedSnapOrders[el._symbol] || [];
      el._stockFills = cachedSnapFills[el._symbol] || [];
    }
    showChartMiss(el);
    var ctrl = window.AbortController ? new AbortController() : null;
    el._abort = function () { if (ctrl) ctrl.abort(); };
    if (sc && sc.chart) {
      sc.chart({
        destroy: function () {
          if (el._gen !== gen) return;
          stopChartRequest(el);
          el.innerHTML = "";
          el._bars = null;
          el._fullBars = null;
          el._win = null;
          el._winF = null;
          el._hasWin = false;
          el._chartMeta = null;
          el._chart = null;
        }
      });
    }
    if (!box) observeChartResize(el, sc, gen);
    var isMain = isBig(el);
    var wid = isMain ? armChartWatch(sc, symbol) : "";
    var isDaily = view === "day" || view === "week" || view === "month" || view === "quarter" || view === "year";
    var rth = isDaily ? 1 : (prefs.rthOnly ? 1 : 0);
    el._rth = rth;
    var wantFull = isMain && view === "day" ? "&full=1" : "";
    var live = typeof window !== "undefined" ? window.__PANEL_LIVE : null;
    var wsSent = false;
    if (isMain && live && typeof live.syncView === "function") {
      wsSent = !!live.syncView({ detail: { symbol: symbol, chart: view, use_rth: rth, full: view === "day" } });
    }
    if (isMain && !wsSent && sc && wid) {
      sc._httpWatched = sc._httpWatched || {};
      sc._httpWatched[symbol] = wid;
    }
    function pull() {
      if (el._gen !== gen || el.isConnected === false) return;
      var opts = { credentials: "same-origin" };
      if (ctrl) opts.signal = ctrl.signal;
      var wq = (!isMain || wsSent) ? "&watch=0&chart_req=1" : (wid ? "&watch_id=" + encodeURIComponent(wid) : "");
      fetch("/api/stock/" + encodeURIComponent(symbol) + "?chart=" + encodeURIComponent(view) + "&rth=" + rth + wantFull + wq, opts).then(function (res) {
        if (res && res.status === 404) return { missing: true };
        return res && res.ok ? res.json() : null;
      }).then(function (data) {
        if (el._gen !== gen || el.isConnected === false) return;
        if (!data || data.missing) {
          if (!(el._bars && el._bars.length && el._view === view)) showChartMiss(el);
          if (!(data && data.missing)) armChartRetry(el, sc, gen, pull);
          return;
        }
        if ((data.analysis || data.quote) && typeof onDetailData === "function") onDetailData(symbol, data);
        if (isBig(el) && data.holdings) {
          applyHoldingsPayload(symbol, data.holdings, el, !!data.holdings.fills_complete);
        }
        var chart = data.chart || {};
        if (chart.view && chart.view !== view) return;
        var bars = chart.bars || [];
        if (drawChart(el, bars, chart, box || chartBox(el))) {
          clearChartRetry(el);
          return;
        }
        if (el._bars && el._bars.length && el._view === view) return;
        showChartMiss(el);
        if (chart.status === "loading") armChartRetry(el, sc, gen, pull);
      }).catch(function (err) {
        if (el._gen !== gen || el.isConnected === false) return;
        if (err && err.name === "AbortError") return;
        showChartMiss(el);
        armChartRetry(el, sc, gen, pull);
      });
    }
    pull();
  }

  function redrawAllGridCharts() {
    if (typeof document === "undefined" || !document.querySelectorAll) return;
    var nodes = (gridChromeCtx && gridChromeCtx.gridEl && gridChromeCtx.gridEl.querySelectorAll) ? gridChromeCtx.gridEl.querySelectorAll(".gch") : null;
    (nodes && nodes.length ? nodes : document.querySelectorAll("#grid .gch")).forEach(function (gEl) { if (gEl && gEl._fullBars && gEl._fullBars.length) redrawZoomedChart(gEl); });
  }

  function etTradeDateFromSec(sec) {
    var n = Number(sec || 0); if (!isFinite(n) || n <= 0) return "";
    try {
      var p = {}, d = new Date(n * 1000);
      new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", hour12: false, weekday: "short" }).formatToParts(d).forEach(function (it) { p[it.type] = it.value; });
      var base = p.year + "-" + p.month + "-" + p.day, hr = Number(p.hour || 0) % 24, wd = String(p.weekday || "").slice(0, 3);
      var shift = (wd === "Sat") ? 2 : (wd === "Sun" ? 1 : (hr >= 20 ? (wd === "Fri" ? 3 : 1) : 0));
      if (!shift) return base;
      var dt = new Date(base + "T12:00:00Z"); dt.setUTCDate(dt.getUTCDate() + shift); return dt.toISOString().slice(0, 10);
    } catch (_e) { return ""; }
  }
  function nextCalDay(s) { if (!s || s.length < 10) return ""; var dt = new Date(s.slice(0, 10) + "T12:00:00Z"); if (isNaN(dt.getTime())) return ""; dt.setUTCDate(dt.getUTCDate() + 1); return dt.toISOString().slice(0, 10); }
  function barSessOf(k) { return (k === "weekend_24_7" || k === "early") ? "overnight" : k; }
  function etBucketFromSec(sec, view) {
    var n = Number(sec || 0), step = { intraday: 1, d5: 5, "1min": 1, "2min": 2, "3min": 3, "5min": 5, "10min": 10, "15min": 15, "30min": 30, "60min": 60 }[view] || 0;
    if (!step || !isFinite(n) || n <= 0) return null;
    try {
      var p = {}; new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false }).formatToParts(new Date(n * 1000)).forEach(function (it) { p[it.type] = it.value; });
      var bm = Math.floor((((Number(p.hour || 0) % 24) * 60) + Number(p.minute || 0)) / step) * step;
      return { date: p.year + "-" + p.month + "-" + p.day, hm: String(Math.floor(bm / 60)).padStart(2, "0") + ":" + String(bm % 60).padStart(2, "0") };
    } catch (_e) { return null; }
  }
  function applyLiveBucket(bars, last, view, px, q, sess, kind) {
    var tDate = String((sess && sess.trade_date) || "").slice(0, 10), bSdate = String(last.session_date || last.date || "").slice(0, 10), bSess = String(last.session || ""), barKind = barSessOf(kind), sessZh = String((sess && sess.label) || "");
    if ((tDate && bSdate && bSdate !== tDate) || (bSess && barKind && bSess !== barKind)) return null;
    var patch = function (b) { if (Number(b.close) === px) return null; b.close = px; if (b.high == null || px > Number(b.high)) b.high = px; if (b.low == null || px < Number(b.low)) b.low = px; return b; };
    if (view === "day") return kind === "rth" ? patch(last) : null;
    var cur = etBucketFromSec(q.last_ts, view); if (!cur) return (barKind !== "overnight" && (!last.session_zh || !sessZh || last.session_zh === sessZh)) ? patch(last) : null;
    var lk = String(last.date || "").slice(0, 10) + " " + String(last.time || "").slice(0, 5), ck = cur.date + " " + cur.hm;
    if (lk === ck && (!last.session_zh || !sessZh || last.session_zh === sessZh)) return patch(last);
    if (lk < ck && tDate && bSdate === tDate) { var nb = { date: cur.date, time: cur.hm, ts: ck, open: px, high: px, low: px, close: px, volume: 0, avg: last.avg, ref: last.ref, session: barKind, session_zh: sessZh, session_date: tDate }; bars.push(nb); return nb; }
    return null;
  }
  function isStaleOrNoneQuote(q) { return !!(q && (q.stale || q.price_source === "none" || q.price_source === "stale_cache" || q.price_source === "stale_quote")); }
  function isLiveCandleQuote(q, sess, kind) {
    if (!q || isStaleOrNoneQuote(q) || q.price_note) return false;
    var src = String(q.price_source || ""); if (src === "bar_close" || src === "ib_close") return false;
    var tDate = String((sess && sess.trade_date) || "").slice(0, 10), qTd = Number(q.last_ts || 0) > 0 ? etTradeDateFromSec(q.last_ts) : "";
    if (qTd && tDate && qTd !== tDate) return false;
    if (!qTd && q.price_date && tDate) { var pd = String(q.price_date).slice(0, 10); if (kind === "overnight" ? (pd !== tDate && nextCalDay(pd) !== tDate) : (pd !== tDate)) return false; }
    if (!((kind === "post" && q.post != null) || (kind === "pre" && q.pre != null) || (barSessOf(kind) === "overnight" && q.night != null))) {
      var dl = String(q.display_label || q.label || "");
      if (dl && (/收盘$/.test(dl) || (kind === "rth" && dl !== "盘中") || (kind === "post" && dl !== "盘后") || (kind === "pre" && dl !== "盘前") || (kind === "overnight" && dl !== "夜盘") || (kind === "weekend_24_7" && dl !== "24/7·周末") || (kind === "early" && dl !== "24/7·夜盘"))) return false;
    }
    return true;
  }
  function redrawGridChart(sym, force, q, sess) {
    var el = ((gridChromeCtx && gridChromeCtx.gridEl && gridChromeCtx.gridEl.querySelector) ? gridChromeCtx.gridEl.querySelector('.gc[data-symbol="' + sym + '"] .gch') : null) || (typeof document !== "undefined" && document.querySelector && document.querySelector('.desk-view.on .gridview.on .gc[data-symbol="' + sym + '"] .gch')) || document.getElementById("gch-" + sym);
    if (!el || !el._bars || !window.StockDetail || !StockDetail.chartSvg) return false;
    var mutated = false;
    if (q && el._fullBars && el._fullBars.length) {
      var kind = String((sess && sess.kind) || ""), view = el._view;
      var qNoOverlay = isStaleOrNoneQuote(q);
      var rawPx = Number(kind === "post" ? (q.post != null ? q.post : q.last) : kind === "pre" ? (q.pre != null ? q.pre : q.last) : barSessOf(kind) === "overnight" ? (q.night != null ? q.night : q.last) : q.last);
      var px = qNoOverlay ? null : (isFinite(rawPx) && rawPx > 0 ? rawPx : null);
      if (qNoOverlay || px !== null) {
        el._liveQuote = { symbol: normSym(sym), last: px, prev: q.prev != null && isFinite(Number(q.prev)) && Number(q.prev) > 0 ? Number(q.prev) : null, stale: !!q.stale, price_source: String(q.price_source || ""), label: String(q.label || q.display_label || (sess && sess.label) || ""), session_kind: String(q.session_kind || (sess && sess.kind) || ""), quote_ts: Number(q.quote_ts || 0) };
        if (px !== null && isLiveCandleQuote(q, sess, kind) && sess && !sess.closed && !(el._rth === 1 && kind && kind !== "rth") && !(DAILY_VIEWS[view] && view !== "day") && !(view === "day" && kind !== "rth")) {
          var last = el._fullBars[el._fullBars.length - 1];
          if (last && applyLiveBucket(el._fullBars, last, view, px, q, sess, kind)) mutated = true;
        }
      } else if (q.price_source === "none") {
        el._liveQuote = { symbol: normSym(sym), last: null, price_source: "none", quote_ts: Number(q.quote_ts || 0) };
        if (el._chartMeta) el._chartMeta.live_price = null;
      }
    }
    var liveInfo = resolveLiveQuoteFor(el, el._chartMeta || {});
    var pxChanged = mutated || (liveInfo.price !== el._drawnLivePx);
    return syncChartSize(el, !!force || pxChanged);
  }

  function syncAxisOcclude(el, my, scaleY) {
    if (!el || !el.querySelectorAll) return;
    el.querySelectorAll(".sd-axis[data-y]").forEach(function (n) { if (n && n.classList && n.classList.toggle) n.classList.toggle("sd-axis-occluded", my != null && Math.abs(Number(n.getAttribute("data-y")) * (scaleY || 1) - my) < 18); });
  }
  function clearCrosshair(el) {
    if (!el) return;
    syncAxisOcclude(el, null, 1);
    [".xhair", ".xhair-y", ".xhair-px", ".xhair-pct", ".xhair-tm", ".xhair-dot", ".xhair-at"].forEach(function (sel) { var node = el.querySelector(sel); if (node) node.remove(); });
  }

  function ensureOverlay(el, cls) {
    var node = el.querySelector("." + cls);
    if (!node) { node = document.createElement("div"); node.className = cls; el.appendChild(node); }
    return node;
  }

  function updateMeasureTip(info) {
    var tip = $("c-measure-tip");
    if (!tip) return;
    if (!info) { tip.hidden = true; tip.innerHTML = ""; return; }
    var cls = info.chg > 0 ? "up" : info.chg < 0 ? "down" : "";
    tip.innerHTML = '<span><b>' + esc(info.t0) + ' → ' + esc(info.t1) + '</b></span><span>' + esc(info.count) + ' 根</span>' +
      '<span class="' + cls + '">' + esc((info.chg >= 0 ? "+" : "") + fmtNum(info.chg, 2) + " (" + signedPctText(info.pct) + ")") + '</span>' +
      '<span>区间 ' + esc(fmtNum(info.low, 2) + " ~ " + fmtNum(info.high, 2)) + '</span><span>振幅 ' + esc(info.amp.toFixed(2) + "%") + '</span><span>量 ' + esc(fVol(info.vol)) + "</span>";
    tip.hidden = false;
  }

  function buildMeasureStats(el, i0, i1, p0, p1) {
    var full = (el && el._fullBars) || [];
    if (!full.length) return null;
    var a = Math.max(0, Math.min(full.length - 1, Math.min(i0, i1))), b = Math.max(0, Math.min(full.length - 1, Math.max(i0, i1)));
    var hi = -Infinity, lo = Infinity, vol = 0;
    for (var i = a; i <= b; i++) {
      var bar = full[i] || {}, bh = bar.high != null ? Number(bar.high) : Number(bar.close), bl = bar.low != null ? Number(bar.low) : Number(bar.close);
      if (isFinite(bh) && bh > hi) hi = bh;
      if (isFinite(bl) && bl < lo) lo = bl;
      if (bar.volume != null && isFinite(Number(bar.volume))) vol += Number(bar.volume);
    }
    var startBar = full[i0] || full[a], endBar = full[i1] || full[b];
    var baseP = p0 > 0 ? p0 : Number(startBar.close || 0), endP = p1 > 0 ? p1 : Number(endBar.close || 0);
    var chg = endP - baseP, pct = baseP > 0 ? (chg / baseP) * 100 : 0, amp = lo > 0 && isFinite(hi) ? ((hi - lo) / lo) * 100 : 0;
    return { t0: barKey(startBar), t1: barKey(endBar), count: b - a + 1, chg: chg, pct: pct, high: isFinite(hi) ? hi : endP, low: isFinite(lo) ? lo : endP, amp: amp, vol: vol };
  }

  function readChartMetrics(el) {
    var svg = el.querySelector("svg.sd-chart");
    var rect = el.getBoundingClientRect ? el.getBoundingClientRect() : { left: 0, top: 0, width: el.clientWidth || 640, height: el.clientHeight || 280 };
    var attr = function (k, fb) { return svg ? Number(svg.getAttribute(k) || fb) : fb; };
    var svgW = attr("data-w", rect.width || 640), svgH = attr("data-h", rect.height || 280);
    var n = svg ? Number(svg.getAttribute("data-n") || svg.getAttribute("data-count") || (el._bars ? el._bars.length : 1)) : (el._bars ? el._bars.length : 1);
    var baseRaw = svg ? svg.getAttribute("data-base") : "";
    return {
      rect: rect, scaleX: rect.width / Math.max(1, svgW), scaleY: rect.height / Math.max(1, svgH),
      svgW: svgW, svgH: svgH, plotL: attr("data-plotl", 0), plotW: attr("data-plotw", svgW), ph: attr("data-ph", svgH),
      topInset: attr("data-top-inset", 10), botInset: attr("data-bot-inset", 10),
      lo: svg ? Number(svg.getAttribute("data-lo")) : NaN, hi: svg ? Number(svg.getAttribute("data-hi")) : NaN,
      log: svg ? svg.getAttribute("data-log") === "1" : false,
      n: Math.max(1, n), slots: Math.max(1, attr("data-slots", n)), pct: attr("data-pct", 0),
      base: baseRaw !== null && baseRaw !== "" ? Number(baseRaw) : NaN
    };
  }

  function svgToPrice(sy, m) {
    if (window.StockDetail && StockDetail.yToPrice) return StockDetail.yToPrice(sy, m);
    var spanY = Math.max(1, m.ph - m.topInset - m.botInset);
    var clamped = Math.max(m.topInset, Math.min(m.ph - m.botInset, sy));
    return m.hi - ((clamped - m.topInset) / spanY) * (m.hi - m.lo);
  }

  function svgToSlot(sx, m) {
    if (window.StockDetail && StockDetail.xToSlot) return StockDetail.xToSlot(sx, m);
    var step = m.plotW / Math.max(1, m.slots);
    var clamped = Math.max(m.plotL, Math.min(m.plotL + m.plotW - 1e-4, sx));
    return Math.max(0, Math.min(m.slots - 1, Math.floor((clamped - m.plotL) / Math.max(1e-6, step))));
  }

  function slotCenterX(slot, m) {
    if (window.StockDetail && StockDetail.slotToX) return StockDetail.slotToX(slot, m);
    var step = m.plotW / Math.max(1, m.slots);
    return m.plotL + (slot + 0.5) * step;
  }

  function bindCrosshair(el) {
    if (!el || el._cross) return;
    el._cross = true;
    var drag = null;
    var yDrag = null;
    var measDrag = null;
    var wheelZoomAccum = 0;
    var wheelZoomRatio = 0.5;
    var wheelPanAccum = 0;
    var wheelYAccum = 0;
    var wheelScheduled = false;

    function isOnYAxis(clientX, m) { var sx = (clientX - m.rect.left) / Math.max(0.001, m.scaleX); return sx < m.plotL || sx > m.plotL + m.plotW; }
    function flushWheel() {
      wheelScheduled = false;
      if (!el._fullBars || !el._fullBars.length) { wheelZoomAccum = wheelPanAccum = wheelYAccum = 0; return; }
      if (Math.abs(wheelPanAccum) > 0.02) { var dp = wheelPanAccum; wheelPanAccum = 0; panChart(el, dp); }
      if (Math.abs(wheelZoomAccum) > 0.5) { var f = Math.exp(wheelZoomAccum * (el._lastWheelPinch ? 0.0028 : 0.0012)); wheelZoomAccum = 0; zoomChart(el, f, wheelZoomRatio); }
      if (Math.abs(wheelYAccum) > 0.5) { var yf = Math.exp(-wheelYAccum * 0.0012); wheelYAccum = 0; scaleChartY(el, yf); }
    }

    if (isBig(el)) {
      var trdBind = trading();
      if (trdBind && trdBind.bindOverlayEvents) {
        trdBind.bindOverlayEvents(el, {
          readMetrics: function () { return readChartMetrics(el); },
          svgToPrice: svgToPrice,
          redraw: function () { redrawZoomedChart(el); },
          scheduleRedraw: function () { scheduleRedraw(el); },
          resetY: function () { resetChartY(el); },
          centerOnPrice: function (px) { centerYOnPrice(el, px); }
        });
      }
    }

    el.addEventListener("mouseenter", function () { chartHovered = true; });
    el.addEventListener("mouseleave", function (event) {
      var rel = event && event.relatedTarget;
      var trdLeave = trading();
      if (trdLeave && trdLeave.hideFillTip) trdLeave.hideFillTip(el);
      if (rel && rel.id === "c-xhair-plus") return;
      chartHovered = false;
      el._lastHoverClient = null;
      clearCrosshair(el);
      if (trdLeave && trdLeave.hideXhairPlus) trdLeave.hideXhairPlus();
      if (isBig(el)) paintOhlc(el._bars && el._bars.length ? el._bars[el._bars.length - 1] : null, el);
    });

    el.addEventListener("mousedown", function (event) {
      if (event.button !== 0 || !el._fullBars || !el._fullBars.length) return;
      closePopups();
      var m = readChartMetrics(el);
      var sx = (event.clientX - m.rect.left) / Math.max(0.001, m.scaleX);
      var sy = (event.clientY - m.rect.top) / Math.max(0.001, m.scaleY);

      if (isOnYAxis(event.clientX, m)) {
        if (!el._lockedPadR) el._lockedPadR = Math.max(48, m.svgW - (m.plotL + m.plotW));
        el._lastHoverClient = null;
        yDrag = {
          y0: event.clientY,
          lo0: m.lo,
          hi0: m.hi,
          log: m.log,
          scale0: typeof el._yScale === "number" && isFinite(el._yScale) && el._yScale > 0 ? el._yScale : 1
        };
        if (el.classList && el.classList.add) el.classList.add("is-dragging");
        event.preventDefault();
        return;
      }

      var i0 = el._win ? el._win.start : 0;
      var slot = svgToSlot(sx, m);
      var barIdx = Math.max(0, Math.min((el._bars ? el._bars.length : 1) - 1, slot));
      var fullIdx = Math.max(0, Math.min(el._fullBars.length - 1, i0 + barIdx));
      var px = svgToPrice(sy, m);

      var tool = isBig(el) ? toolMode : "pan";
      if (tool === "hline" && isFinite(px) && px > 0) {
        var list = loadDrawings(el._symbol, el._view);
        list.push({ type: "hline", price: Number(px.toFixed(4)) });
        saveDrawings(el._symbol, el._view, list);
        toolMode = "pan";
        syncChromeActive(el);
        redrawZoomedChart(el);
        event.preventDefault();
        return;
      }

      if (tool === "trend" && isFinite(px) && px > 0) {
        var key = barKey(el._fullBars[fullIdx]);
        if (!trendAnchor) {
          trendAnchor = { t0: key, p0: Number(px.toFixed(4)) };
          drawPreview = { type: "trend", t0: key, p0: trendAnchor.p0, t1: key, p1: trendAnchor.p0, preview: true };
          redrawZoomedChart(el);
        } else {
          var tList = loadDrawings(el._symbol, el._view);
          tList.push({ type: "trend", t0: trendAnchor.t0, p0: trendAnchor.p0, t1: key, p1: Number(px.toFixed(4)) });
          saveDrawings(el._symbol, el._view, tList);
          trendAnchor = null;
          drawPreview = null;
          toolMode = "pan";
          syncChromeActive(el);
          redrawZoomedChart(el);
        }
        event.preventDefault();
        return;
      }

      if (tool === "measure" || isBig(el) && event.shiftKey) {
        var mKey = barKey(el._fullBars[fullIdx]);
        var mPrice = isFinite(px) ? Number(px.toFixed(4)) : Number(el._fullBars[fullIdx].close || 0);
        measDrag = { i0: fullIdx, t0: mKey, p0: mPrice };
        activeMeasure = { t0: mKey, t1: mKey, p0: mPrice, p1: mPrice };
        updateMeasureTip(buildMeasureStats(el, fullIdx, fullIdx, mPrice, mPrice));
        redrawZoomedChart(el);
        event.preventDefault();
        return;
      }

      if (activeMeasure) {
        activeMeasure = null;
        updateMeasureTip(null);
        redrawZoomedChart(el);
      }

      var f = el._winF || { start: 0, end: el._fullBars.length };
      drag = {
        x0: event.clientX,
        y0: event.clientY,
        start0: f.start,
        end0: f.end,
        rp0: el._rightPad || 0,
        yLocked: !!el._yRange,
        yAnchorClientY: event.clientY,
        lo0: m.lo,
        hi0: m.hi,
        moved: false
      };
      event.preventDefault();
    });

    if (typeof window !== "undefined" && window.addEventListener) {
      window.addEventListener("mousemove", function (event) {
        if (yDrag && el._fullBars) {
          var trdY = trading();
          var scaledY = trdY && trdY.scaleYRange ? trdY.scaleYRange(yDrag.lo0, yDrag.hi0, Math.pow(1.003, yDrag.y0 - event.clientY), yDrag.log) : null;
          if (scaledY) { el._yRange = scaledY; scheduleRedraw(el); }
          return;
        }
        if (measDrag && el._fullBars) {
          var mm = readChartMetrics(el);
          var msx = (event.clientX - mm.rect.left) / Math.max(0.001, mm.scaleX);
          var msy = (event.clientY - mm.rect.top) / Math.max(0.001, mm.scaleY);
          var mi0 = el._win ? el._win.start : 0;
          var mSlot = svgToSlot(msx, mm);
          var mBar = Math.max(0, Math.min((el._bars ? el._bars.length : 1) - 1, mSlot));
          var mFull = Math.max(0, Math.min(el._fullBars.length - 1, mi0 + mBar));
          var mp1 = svgToPrice(msy, mm);
          if (!isFinite(mp1)) mp1 = Number(el._fullBars[mFull].close || 0);
          activeMeasure = { t0: measDrag.t0, t1: barKey(el._fullBars[mFull]), p0: measDrag.p0, p1: Number(mp1.toFixed(4)) };
          updateMeasureTip(buildMeasureStats(el, measDrag.i0, mFull, measDrag.p0, mp1));
          scheduleRedraw(el);
          return;
        }
        if (!drag || !el._fullBars) return;
        var dxPx = event.clientX - drag.x0;
        var dyPx = event.clientY - drag.y0;
        if (!drag.moved) {
          if (Math.hypot(dxPx, dyPx) <= 3) return;
          drag.moved = true;
          if (el.classList && el.classList.add) el.classList.add("is-dragging");
        }
        var m = readChartMetrics(el);
        var visSlots = Math.max(1, (drag.end0 - drag.start0) + drag.rp0);
        var plotPx = Math.max(1, m.plotW * m.scaleX);
        var dxBars = (dxPx / plotPx) * visSlots * 0.92;
        var fullLen = el._fullBars.length;
        var maxEnd = fullLen + maxRightPadFor(visSlots);
        var minEnd = Math.min(fullLen, visSlots);
        var vEnd = Math.max(minEnd, Math.min(maxEnd, (drag.end0 + drag.rp0) - dxBars));
        el._rangeId = "";
        applyWindowSlots(el, vEnd - visSlots, vEnd);

        // 垂直位移超过 4px 时扣除 4px 死区锚定纵轴，兼顾慢拖零跳变与快拖单帧跟手
        if (!drag.yLocked && Math.abs(dyPx) > 4 && isFinite(m.lo) && isFinite(m.hi) && m.hi > m.lo) {
          drag.yLocked = true;
          drag.yAnchorClientY = drag.y0 + (dyPx > 0 ? 4 : -4);
          drag.lo0 = m.lo;
          drag.hi0 = m.hi;
          if (!el._lockedPadR) el._lockedPadR = Math.max(48, m.svgW - (m.plotL + m.plotW));
        }
        if (drag.yLocked && isFinite(drag.lo0) && isFinite(drag.hi0) && drag.hi0 > drag.lo0) {
          el._yRange = computeShiftedYRange(drag.lo0, drag.hi0, event.clientY - drag.yAnchorClientY, m);
        }
        scheduleRedraw(el);
      });

      window.addEventListener("mouseup", function () {
        if (measDrag) {
          measDrag = null;
          if (toolMode === "measure") {
            toolMode = "pan";
            syncChromeActive(el);
          }
          return;
        }
        if (!drag && !yDrag) return;
        drag = null;
        yDrag = null;
        if (el.classList && el.classList.remove) el.classList.remove("is-dragging");
      });
    }

    el.addEventListener("wheel", function (event) {
      if (!el._fullBars || el._fullBars.length < 4) return;
      var mul = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? 120 : 1;
      var dx = (event.deltaX || 0) * mul;
      var dy = (event.deltaY || 0) * mul;
      var m = readChartMetrics(el);

      if (!event.ctrlKey && Math.abs(dx) > 0.5 && Math.abs(dx) > Math.abs(dy) * 1.15) {
        event.preventDefault();
        var visSlots = Math.max(1, ((el._winF ? (el._winF.end - el._winF.start) : el._fullBars.length) + (el._rightPad || 0)));
        var barPx = Math.max(4, (m.plotW * m.scaleX) / visSlots);
        wheelPanAccum += (dx * 0.52) / barPx;
        if (typeof requestAnimationFrame === "function") {
          if (!wheelScheduled) {
            wheelScheduled = true;
            requestAnimationFrame(flushWheel);
          }
        } else {
          flushWheel();
        }
        return;
      }

      if (Math.abs(dy) <= 0.2) return;
      event.preventDefault();
      var clampedDy = Math.max(-90, Math.min(90, dy));
      if (isOnYAxis(event.clientX, m)) {
        wheelYAccum += clampedDy;
      } else {
        var sx = (event.clientX - m.rect.left) / Math.max(0.001, m.scaleX);
        wheelZoomRatio = Math.max(0, Math.min(1, (sx - m.plotL) / Math.max(1, m.plotW)));
        el._lastWheelPinch = !!event.ctrlKey;
        wheelZoomAccum += clampedDy;
      }
      if (typeof requestAnimationFrame === "function") {
        if (!wheelScheduled) {
          wheelScheduled = true;
          requestAnimationFrame(flushWheel);
        }
      } else {
        flushWheel();
      }
    }, { passive: false });

    el.addEventListener("dblclick", function (event) {
      var m = readChartMetrics(el);
      if (event && isOnYAxis(event.clientX, m)) {
        resetChartY(el);
        return;
      }
      resetChartZoom(el);
    });

    function paintHoverAt(clientX, clientY, targetEl) {
      if (drag || yDrag || measDrag || !el._bars || !el._bars.length) return;
      var m = readChartMetrics(el);
      var onY = isOnYAxis(clientX, m);
      if (el.classList && el.classList.toggle) el.classList.toggle("on-yaxis", onY);
      var mx = clientX - m.rect.left, my = clientY - m.rect.top;
      var sx = mx / Math.max(0.001, m.scaleX), sy = my / Math.max(0.001, m.scaleY);
      var plotLeftPx = m.plotL * m.scaleX, plotRightPx = (m.plotL + m.plotW) * m.scaleX;
      var slot = svgToSlot(sx, m), n = el._bars.length, inBars = slot >= 0 && slot < n;
      var i = Math.max(0, Math.min(n - 1, slot)), bar = el._bars[i] || {}, trdMove = isBig(el) ? trading() : null;
      var fillMk = targetEl && targetEl.closest ? targetEl.closest(".sd-fill-mk") : null;
      if (fillMk && trdMove && trdMove.showFillTip) trdMove.showFillTip(el, m, Number(fillMk.getAttribute("data-fill-bar")), fillMk.getAttribute("data-fill-side"), clientX, clientY);
      else if (inBars && el._barFillMap && el._barFillMap[i] && trdMove && trdMove.showFillTip) trdMove.showFillTip(el, m, i, null, clientX, clientY);
      else if (trdMove && trdMove.hideFillTip) trdMove.hideFillTip(el);
      if (isBig(el)) paintOhlc(bar, el);
      var snapX = slotCenterX(slot, m) * m.scaleX;
      var vLine = ensureOverlay(el, "xhair");
      vLine.style.left = snapX.toFixed(1) + "px";
      var minY = m.topInset * m.scaleY, maxY = Math.max(minY + 1, (m.ph - m.botInset) * m.scaleY);
      if (my >= minY && my <= maxY && isFinite(m.lo) && isFinite(m.hi) && m.hi > m.lo) {
        var cursorPx = svgToPrice(sy, m);
        var hLine = ensureOverlay(el, "xhair-y");
        hLine.style.top = my.toFixed(1) + "px"; hLine.style.left = plotLeftPx.toFixed(1) + "px"; hLine.style.width = Math.max(0, plotRightPx - plotLeftPx).toFixed(1) + "px";
        var pxTag = ensureOverlay(el, "xhair-px");
        pxTag.textContent = fmtNum(cursorPx, 2); pxTag.style.top = my.toFixed(1) + "px"; pxTag.style.left = (plotRightPx + 3).toFixed(1) + "px"; pxTag.style.minWidth = Math.max(44, Math.floor(m.rect.width - plotRightPx - 5)) + "px";
        syncAxisOcclude(el, my, m.scaleY);
        if (trdMove && trdMove.positionXhairPlus) trdMove.positionXhairPlus(el, m, my, cursorPx);
        if (m.pct > 0) {
          var pctTag = ensureOverlay(el, "xhair-pct");
          pctTag.textContent = signedPctText((cursorPx / m.pct - 1) * 100); pctTag.style.top = my.toFixed(1) + "px"; pctTag.style.width = Math.max(44, Math.floor(plotLeftPx - 5)) + "px";
        }
      } else {
        syncAxisOcclude(el, null, 1);
        if (trdMove && trdMove.hideXhairPlus) trdMove.hideXhairPlus();
        [".xhair-y", ".xhair-px", ".xhair-pct"].forEach(function (sel) { var node = el.querySelector(sel); if (node) node.remove(); });
      }
      var at = inBars ? Number(bar.close) : NaN, atY = at > 0 && at >= m.lo && at <= m.hi ? StockDetail.priceToY(at, m) * m.scaleY : NaN;
      if (isFinite(atY)) {  // 竖线碰到曲线的地方点一下，写那一刻的价
        var dot = ensureOverlay(el, "xhair-dot"), atTag = ensureOverlay(el, "xhair-at");
        dot.style.left = atTag.style.left = snapX.toFixed(1) + "px"; dot.style.top = atTag.style.top = atY.toFixed(1) + "px";
        atTag.textContent = fmtNum(at, 2); atTag.classList.toggle("is-left", snapX > plotRightPx - 80);
      } else [".xhair-dot", ".xhair-at"].forEach(function (sel) { var node = el.querySelector(sel); if (node) node.remove(); });
      var tmText = slot < n ? barField(bar, ["time", "date", "t"]) : "";
      if (tmText) {
        var tmTag = ensureOverlay(el, "xhair-tm"); tmTag.textContent = String(tmText) + (window.DeskCore && DeskCore.localText ? DeskCore.localText(bar) : "");
        tmTag.style.left = Math.max(36, Math.min(m.rect.width - 36, snapX)).toFixed(1) + "px";
      } else { var oldTm = el.querySelector(".xhair-tm"); if (oldTm) oldTm.remove(); }
    }
    el._paintHoverAt = paintHoverAt;

    el.addEventListener("mousemove", function (event) {
      if (drag || yDrag || measDrag || !el._bars || !el._bars.length) return;
      el._lastHoverClient = { x: event.clientX, y: event.clientY };
      if (isBig(el) && toolMode === "trend" && trendAnchor && el._fullBars) {
        var m = readChartMetrics(el);
        var sx = (event.clientX - m.rect.left) / Math.max(0.001, m.scaleX);
        var sy = (event.clientY - m.rect.top) / Math.max(0.001, m.scaleY);
        var pBarIdx = Math.max(0, Math.min(el._bars.length - 1, svgToSlot(sx, m)));
        var pFullIdx = Math.max(0, Math.min(el._fullBars.length - 1, (el._win ? el._win.start : 0) + pBarIdx));
        var pp = svgToPrice(sy, m);
        if (isFinite(pp) && pp > 0) {
          drawPreview = { type: "trend", t0: trendAnchor.t0, p0: trendAnchor.p0, t1: barKey(el._fullBars[pFullIdx]), p1: Number(pp.toFixed(4)), preview: true };
          scheduleRedraw(el);
        }
      }
      paintHoverAt(event.clientX, event.clientY, event.target);
    });
  }

  function mergeTailBars(existing, incoming) {
    if (!existing || !existing.length || !incoming || !incoming.length) return null;
    var firstKey = barKey(incoming[0]); if (!firstKey) return null;
    for (var i = 0, cut = -1; i < existing.length; i++) if (barKey(existing[i]) === firstKey) { cut = i; break; }
    return cut < 0 ? null : existing.slice(0, cut).concat(incoming);
  }

  function paintPushedChart(msg, view) {
    var el = $("big-chart");
    if (!el || el.isConnected === false || !msg) return;
    if (typeof document !== "undefined" && document.hidden) return;
    if (msg.symbol && el._symbol && normSym(msg.symbol) !== el._symbol) return;
    if (msg.quote && typeof msg.quote.session_extended === "boolean") { lastSessionExt = !!msg.quote.session_extended; syncRthTip(el); }
    if (msg.use_rth != null && el._rth != null && Number(msg.use_rth) !== Number(el._rth)) return;
    var holdingsChanged = false;
    if (msg.holdings && el._symbol) {
      var hEp = String(msg.holdings.snapshot_epoch || ""), hSeq = Number(msg.holdings.snapshot_seq || 0);
      if (_acceptHoldingsVersion(el._symbol, hSeq, hEp, false)) {
        holdingsChanged = applyHoldingsPayload(el._symbol, msg.holdings, el, !!msg.holdings.fills_complete);
      }
    }
    var chart = msg.chart;
    if (chart && (!chart.view || chart.view === view)) {
      var incoming = chart.bars || [];
      var nextBars = incoming;
      var nextChart = chart;
      if (el._fullBars && el._fullBars.length > incoming.length && el._view === view) {
        var merged = mergeTailBars(el._fullBars, incoming);
        if (merged) {
          nextBars = merged;
          nextChart = Object.assign({}, chart, { bars: merged });
        }
      }
      if (drawChart(el, nextBars, nextChart, el._fixedBox || chartBox(el, el._box))) {
        clearChartRetry(el);
        return;
      }
    }
    if (!msg.live_bar || msg.chart_view !== view || !el._chartMeta || !window.StockDetail || !StockDetail.applyLiveBar) {
      if (holdingsChanged && el._fullBars && el._fullBars.length) redrawZoomedChart(el);
      return;
    }
    if (el._fullBars && el._fullBars.length) el._chartMeta.bars = el._fullBars.slice();
    if (!StockDetail.applyLiveBar(el._chartMeta, msg.live_bar)) {
      if (holdingsChanged && el._fullBars && el._fullBars.length) redrawZoomedChart(el);
      return;
    }
    drawChart(el, el._chartMeta.bars || el._bars || [], el._chartMeta, el._fixedBox || chartBox(el, el._box));
  }

  function scheduleLiveRedraw(el, sym, view, rth) {
    if (el._liveRaf) return;
    var raf = typeof window !== "undefined" && window.requestAnimationFrame ? window.requestAnimationFrame : function (fn) { return setTimeout(fn, 16); };
    el._liveRaf = raf(function () {
      el._liveRaf = 0;
      if (el.isConnected !== false && !(typeof document !== "undefined" && document.hidden) && el._symbol === sym && el._view === view && el._rth === rth) redrawZoomedChart(el);
    });
  }

  function ingestLiveQuote(symbol, q, sess, host) {  // host：不是个股页那张大图时，给出是哪张
    var el = host || $("big-chart");
    if (!el || el._past || el.isConnected === false || !symbol || !q || (typeof document !== "undefined" && document.hidden) || (!host && window._sTab && window._sTab !== "图表")) return false;
    var sym = normSym(symbol);
    if (!el._symbol || el._symbol !== sym) return false;
    lastSessionExt = !!(sess && sess.extended && !sess.closed) || !!(q.post || q.pre || q.night);
    syncRthTip(el);
    if (!el._fullBars || !el._fullBars.length || (el._ordDragState && el._ordDragState.active)) return false;
    var kind = String((sess && sess.kind) || ""), view = el._view, rth = el._rth;
    var px = Number(kind === "post" ? (q.post != null ? q.post : q.last) : kind === "pre" ? (q.pre != null ? q.pre : q.last) : barSessOf(kind) === "overnight" ? (q.night != null ? q.night : q.last) : q.last);
    var prevLive = el._liveQuote, qTs = Number(q.quote_ts || 0), prevTs = (prevLive && Number(prevLive.quote_ts || 0)) || 0, nextLbl = String(q.label || q.display_label || (sess && sess.label) || ""), nextSk = String(q.session_kind || kind || "");
    if (!(qTs > 0 && prevTs > 0 && qTs < prevTs)) {
      if (isStaleOrNoneQuote(q) || q.last == null || !(isFinite(px) && px > 0)) {
        var nextNullPrev = q.prev != null && isFinite(Number(q.prev)) && Number(q.prev) > 0 ? Number(q.prev) : (prevLive ? prevLive.prev : null);
        el._liveQuote = { symbol: sym, last: null, stale: !!q.stale, price_source: String(q.price_source || "none"), label: nextLbl, session_kind: nextSk, prev: nextNullPrev, quote_ts: qTs || prevTs };
        if (el._chartMeta) el._chartMeta.live_price = null;
        if (el._drawnLivePx !== null) scheduleLiveRedraw(el, sym, view, rth);
      } else {
        var nextPrev = q.prev != null && isFinite(Number(q.prev)) && Number(q.prev) > 0 ? Number(q.prev) : (prevLive ? prevLive.prev : null), nextSrc = String(q.price_source || "");
        var overlayChanged = !prevLive || prevLive.last !== px || prevLive.prev !== nextPrev || Boolean(prevLive.stale) || String(prevLive.price_source || "") !== nextSrc || String(prevLive.label || "") !== nextLbl || String(prevLive.session_kind || "") !== nextSk || el._drawnLivePx !== px;
        el._liveQuote = { symbol: sym, last: px, prev: nextPrev, stale: false, price_source: nextSrc, label: nextLbl, session_kind: nextSk, quote_ts: qTs || prevTs };
        if (overlayChanged) scheduleLiveRedraw(el, sym, view, rth);
      }
    }
    if (!sess || sess.closed || (el._rth === 1 && kind && kind !== "rth") || (DAILY_VIEWS[view] && view !== "day") || (view === "day" && kind !== "rth") || !isFinite(px) || px <= 0 || !isLiveCandleQuote(q, sess, kind)) return false;
    var last = el._fullBars[el._fullBars.length - 1];
    if (!last) return false;
    var oldLen = el._fullBars.length, target = applyLiveBucket(el._fullBars, last, view, px, q, sess, kind);
    if (!target) return false;
    var ref = Number(target.ref || (el._chartMeta && el._chartMeta.prev_close) || 0);
    if (ref > 0) { target.chg = Number((px - ref).toFixed(4)); target.chg_pct = (px - ref) / ref; }
    if (el._fullBars.length > oldLen && el._pinnedRight && el._winF) { el._winF.end = el._fullBars.length; el._win = deriveWin(el._winF, el._fullBars.length); el._bars = el._fullBars.slice(el._win.start, el._win.end); }
    el._lastLiveFp = sym + "|" + view + "|" + rth + "|" + barKey(target) + "|" + px.toFixed(4);
    scheduleLiveRedraw(el, sym, view, rth);
    return true;
  }

  var lastHoldingsEpoch = "";
  var lastHoldingsSeqBySym = {};
  var minMutationSeqBySym = {};

  function _acceptHoldingsVersion(sym, seq, epoch, isMutation) {
    var s = normSym(sym || "");
    var ep = String(epoch || "");
    if (ep && lastHoldingsEpoch && ep !== lastHoldingsEpoch) {
      lastHoldingsEpoch = ep;
      lastHoldingsSeqBySym = {};
      minMutationSeqBySym = {};
    } else if (ep && !lastHoldingsEpoch) {
      lastHoldingsEpoch = ep;
    }
    var n = Number(seq || 0);
    if (isMutation) {
      if (s && n > Number(minMutationSeqBySym[s] || 0)) minMutationSeqBySym[s] = n;
      if (s && n > Number(lastHoldingsSeqBySym[s] || 0)) lastHoldingsSeqBySym[s] = n;
      return true;
    }
    if (n > 0 && s) {
      var minMut = Number(minMutationSeqBySym[s] || 0);
      if (minMut > 0 && n <= minMut) return false;
      var prevSeq = Number(lastHoldingsSeqBySym[s] || 0);
      if (prevSeq > 0 && n < prevSeq) return false;
      if (n > prevSeq) lastHoldingsSeqBySym[s] = n;
    }
    return true;
  }

  function syncHoldingsFromSnapshot(snap, symbol) {
    if (!snap || !symbol) return;
    var sym = normSym(symbol);
    if (!_acceptHoldingsVersion(sym, snap.snapshot_seq, snap.snapshot_epoch, false)) return;
    var el = $("big-chart");
    var changed = applyHoldingsPayload(sym, snap, el, Array.isArray(snap.fills));
    if (!el || el._symbol !== sym || !changed) return;
    if (el._fullBars && el._fullBars.length && (!window._sTab || window._sTab === "图表")) {
      el._dirtyRefs = false;
      redrawZoomedChart(el);
    } else {
      el._dirtyRefs = true;
    }
  }

  function applyOptimisticOrderMutation(ev) {
    if (!ev || typeof ev !== "object") return false;
    var sym = normSym(ev.symbol || "");
    var op = String(ev.op || "");
    var el = $("big-chart");
    var targets = [];
    if (sym) targets.push(sym);
    else if (op === "global_cancel") targets = Object.keys(cachedSnapOrders);
    else if (el && el._symbol) targets.push(el._symbol);
    targets.forEach(function (s) { _acceptHoldingsVersion(s, ev.snapshotSeq || ev.snapshot_seq, ev.snapshotEpoch || ev.snapshot_epoch, true); });
    var anyChanged = false;
    targets.forEach(function (s) {
      var list = Array.isArray(cachedSnapOrders[s]) ? cachedSnapOrders[s].slice() : (el && el._symbol === s && Array.isArray(el._stockOrders) ? el._stockOrders.slice() : []);
      if (!list.length) return;
      var pDraft = String(ev.draftId || ev.draft_id || "");
      var pOid = Number(ev.orderId || ev.order_id || ev.ib_order_id || 0);
      var pPerm = Number(ev.permId || ev.perm_id || 0);
      var hasCid = ev.clientId != null && ev.clientId !== "";
      var match = function (o) {
        if (!o) return false;
        if (pPerm > 0 && Number(o.permId || 0) > 0 && Number(o.permId || 0) === pPerm) return true;
        if (pDraft && String(o.draftId || "") === pDraft && (!pOid || Number(o.ibOrderId || 0) === pOid)) return true;
        if (!pDraft && pOid !== 0 && Number(o.ibOrderId || 0) === pOid) {
          var oCid = o.raw && o.raw.client_id;
          if (hasCid && oCid != null) return Number(oCid) === Number(ev.clientId);
          return Boolean(o.isManual) === Boolean(ev.manual);
        }
        return false;
      };
      var aff = {};
      (Array.isArray(ev.affectedOrderIds) ? ev.affectedOrderIds : []).forEach(function (id) { var n = Number(id || 0); if (n > 0) aff[n] = true; });
      var matchAffected = function (o) {
        if (!o) return false;
        var oCid = o.raw && o.raw.client_id;
        var sameOwner = pDraft ? (String(o.draftId || "") === pDraft && !o.isManual) : (hasCid && oCid != null ? Number(oCid) === Number(ev.clientId) : !o.isManual);
        var oid = Number(o.ibOrderId || 0);
        return !!((oid > 0 && aff[oid] && sameOwner) || (pOid > 0 && Number(o.parentId || 0) === pOid && sameOwner));
      };
      var changed = false;
      if (op === "amend") {
        list = list.map(function (o) {
          if (!match(o)) return o;
          var nxt = Object.assign({}, o);
          if (ev.limitPrice != null && isFinite(Number(ev.limitPrice)) && Number(ev.limitPrice) > 0) {
            nxt.limitPrice = Number(ev.limitPrice);
            if (nxt.priceField === "limit") nxt.price = Number(ev.limitPrice);
          }
          if (ev.stopPrice != null && isFinite(Number(ev.stopPrice)) && Number(ev.stopPrice) > 0) {
            nxt.stopPrice = Number(ev.stopPrice);
            if (nxt.priceField === "stop" || !nxt.limitPrice) nxt.price = Number(ev.stopPrice);
          }
          if (ev.qty != null && isFinite(Number(ev.qty)) && Number(ev.qty) > 0) {
            var filled = Math.max(0, Number(o.filled || 0));
            nxt.qty = Number(ev.qty);
            nxt.remaining = Math.max(0, Number(ev.qty) - filled);
          }
          var prefix = String(nxt.orderType || "").indexOf("STP") >= 0 ? "止损 " : (nxt.side === "SELL" ? "卖单 " : "买单 ");
          nxt.label = prefix + (isFinite(Number(nxt.price)) ? Number(nxt.price).toFixed(2) : "--");
          changed = true;
          return nxt;
        });
      } else if (op === "cancel_pending") {
        list = list.map(function (o) {
          if (!match(o) && !matchAffected(o)) return o;
          changed = true;
          return Object.assign({}, o, { raw: Object.assign({}, o.raw || {}, { status: "PendingCancel" }) });
        });
      } else if (op === "cancel") {
        var nextL = list.filter(function (o) { return !match(o) && !matchAffected(o); });
        if (nextL.length !== list.length) { list = nextL; changed = true; }
      } else if (op === "global_cancel") {
        list = [];
        changed = true;
      }
      if (!changed) return;
      anyChanged = true;
      cachedSnapOrders[s] = list;
      if (el && el._symbol === s) {
        el._stockOrders = list;
        if (el._fullBars && el._fullBars.length && (!window._sTab || window._sTab === "图表")) {
          el._dirtyRefs = false;
          redrawZoomedChart(el);
        } else {
          el._dirtyRefs = true;
        }
      }
    });
    return anyChanged;
  }

  function closePopups() {
    if (openPop && openPop.parentNode) openPop.parentNode.removeChild(openPop);
    openPop = null;
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.popEsc) {
      window.DeskCore.popEsc("chart-pop");
    }
  }

  function positionPopover(pop, anchor, preferUp) {
    if (CFG.positionPopover) CFG.positionPopover(pop, anchor, preferUp);
  }

  function showMenuPopover(anchor, tag, items, current, onPick, preferUp) {
    if (!anchor || typeof document === "undefined" || !CFG.createMenuPopover) return;
    if (openPop && openPop._tag === tag) { closePopups(); return; }
    closePopups();
    openPop = CFG.createMenuPopover(anchor, tag, items, current, onPick, preferUp, closePopups);
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.pushEsc) window.DeskCore.pushEsc("chart-pop", closePopups);
  }

  function showCustomDatePopover(anchor, el) {
    if (!anchor || typeof document === "undefined" || !CFG.createCustomDatePopover) return;
    if (openPop && openPop._tag === "custom-dates") { closePopups(); return; }
    closePopups();
    openPop = CFG.createCustomDatePopover(anchor, el, closePopups, function () { resetChartZoom(el); }, applyCustomDateRange);
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.pushEsc) window.DeskCore.pushEsc("chart-pop", closePopups);
  }

  function applyCustomDateRange(startDate, endDate) {
    var el = $("big-chart");
    var sym = (el && el._symbol) || (chromeCtx && normSym(chromeCtx.symbol)) || "";
    var curView = (el && el._view) || (chromeCtx && chromeCtx.period) || "day";
    var full = (el && el._fullBars) || [];
    var latest = full.length ? String(full[full.length - 1].date || "") : new Date().toISOString().slice(0, 10);
    var targetView = "day";
    if (startDate) {
      var y1 = shiftDateStr(latest, 366);
      var y2 = shiftDateStr(latest, 730);
      var y5 = shiftDateStr(latest, 1826);
      if (y5 && startDate < y5) targetView = "quarter";
      else if (y2 && startDate < y2) targetView = "month";
      else if (y1 && startDate < y1) targetView = "week";
    }
    if (targetView === curView && full.length) {
      el._pendingRange = { gen: el._gen, view: curView, rangeId: "custom", startDate: startDate, endDate: endDate };
      applyPendingRange(el);
      redrawZoomedChart(el);
      return;
    }
    pendingRange = { symbol: sym, view: targetView, rangeId: "custom", startDate: startDate, endDate: endDate };
    if (chromeCtx && chromeCtx.onSelectPeriod) chromeCtx.onSelectPeriod(targetView);
  }

  function applyRangePreset(rangeId) {
    var el = $("big-chart");
    var sym = (el && el._symbol) || (chromeCtx && normSym(chromeCtx.symbol)) || "";
    var curView = (el && el._view) || (chromeCtx && chromeCtx.period) || "day";
    var full = (el && el._fullBars) || [];
    if (rangeId === "5d") {
      pendingRange = null;
      if (curView === "d5" && full.length) {
        resetChartZoom(el);
        el._rangeId = "5d";
        syncChromePostDraw(el);
      } else if (chromeCtx && chromeCtx.onSelectPeriod) {
        chromeCtx.onSelectPeriod("d5");
      }
      return;
    }
    if (rangeId === "all") {
      var allView = (curView === "week" || curView === "month" || curView === "quarter" || curView === "year") ? curView : "quarter";
      if (allView === curView && full.length) {
        el._winF = { start: 0, end: full.length };
        el._pinnedRight = true;
        el._rightPad = defaultRightPad(curView, full.length, el);
        el._rangeId = "all";
        redrawZoomedChart(el);
      } else {
        pendingRange = { symbol: sym, view: allView, rangeId: "all", startDate: "", endDate: "" };
        if (chromeCtx && chromeCtx.onSelectPeriod) chromeCtx.onSelectPeriod(allView);
      }
      return;
    }
    var targetView = "day";
    var daysBack = 180;
    if (rangeId === "1m") daysBack = 31;
    else if (rangeId === "3m") daysBack = 92;
    else if (rangeId === "6m") daysBack = 183;
    else if (rangeId === "1y") daysBack = 366;
    else if (rangeId === "2y") { targetView = "week"; daysBack = 731; }
    else if (rangeId === "5y") { targetView = "month"; daysBack = 1826; }
    var latest = full.length ? String(full[full.length - 1].date || "") : new Date().toISOString().slice(0, 10);
    var startDate = rangeId === "ytd" ? (latest.slice(0, 4) + "-01-01") : shiftDateStr(latest, daysBack);
    if (targetView === curView && full.length) {
      el._pendingRange = { gen: el._gen, view: curView, rangeId: rangeId, startDate: startDate, endDate: "" };
      applyPendingRange(el);
      redrawZoomedChart(el);
      return;
    }
    pendingRange = { symbol: sym, view: targetView, rangeId: rangeId, startDate: startDate, endDate: "" };
    if (chromeCtx && chromeCtx.onSelectPeriod) chromeCtx.onSelectPeriod(targetView);
  }

  function renderNavSlider(el) {
    var host = $("s-nav");
    if (!host) return;
    var full = el && el._fullBars;
    var n = full ? full.length : 0;
    var win = (el && el._win) || { start: 0, end: n };
    var isZoomed = n > 0 && (win.start > 0 || win.end < n);
    if (!full || n < 2 || (!isZoomed && !DAILY_VIEWS[el._view])) {
      host.hidden = true;
      host.innerHTML = "";
      host._built = false;
      host._sparkKey = "";
      return;
    }
    host.hidden = false;
    var leftPct = Math.max(0, Math.min(99, (win.start / n) * 100));
    var widthPct = Math.max(2, Math.min(100 - leftPct, ((win.end - win.start) / n) * 100));
    var rightPct = Math.max(0, 100 - leftPct - widthPct);

    var sparkKey = (el._symbol || "") + "|" + (el._view || "") + "|" + n + "|" + barKey(full[n - 1]) + "|" + String(full[n - 1].close || "");
    if (!host._built || host._sparkKey !== sparkKey) {
      var lo = Infinity;
      var hi = -Infinity;
      for (var i = 0; i < n; i++) {
        var c = Number(full[i].close);
        if (isFinite(c)) {
          if (c < lo) lo = c;
          if (c > hi) hi = c;
        }
      }
      var d = "";
      if (isFinite(lo) && isFinite(hi)) {
        var span = hi - lo || 1;
        var stride = Math.max(1, Math.floor(n / 120));
        for (var k = 0; k < n; k += stride) {
          var v = Number(full[k].close);
          if (!isFinite(v)) continue;
          var x = (k / Math.max(1, n - 1)) * 100;
          var y = 2 + (1 - (v - lo) / span) * 20;
          d += (d ? "L" : "M") + x.toFixed(1) + " " + y.toFixed(1) + " ";
        }
      }
      host._built = true;
      host._sparkKey = sparkKey;
      host.innerHTML =
        '<div class="cnav-track" id="cnav-track">' +
        '<svg class="cnav-svg" viewBox="0 0 100 24" preserveAspectRatio="none">' + (d ? '<path d="' + d + '"/>' : "") + "</svg>" +
        '<div class="cnav-shade" data-nav="shade-l"></div>' +
        '<div class="cnav-win" data-nav="win"><span class="cnav-h l" data-nav="h-l"></span><span class="cnav-h r" data-nav="h-r"></span></div>' +
        '<div class="cnav-shade" data-nav="shade-r"></div>' +
        "</div>";
      bindNavDrag(host);
    }

    var sl = host.querySelector('[data-nav="shade-l"]');
    var sr = host.querySelector('[data-nav="shade-r"]');
    var wEl = host.querySelector('[data-nav="win"]');
    if (sl) { sl.style.left = "0%"; sl.style.width = leftPct.toFixed(2) + "%"; }
    if (wEl) { wEl.style.left = leftPct.toFixed(2) + "%"; wEl.style.width = widthPct.toFixed(2) + "%"; }
    if (sr) { sr.style.right = "0%"; sr.style.width = rightPct.toFixed(2) + "%"; }
  }

  function bindNavDrag(host) {
    if (!host || host._dragBound) return;
    host._dragBound = true;
    var mode = "";
    var x0 = 0;
    var start0 = 0;
    var end0 = 0;
    var trackW = 1;

    host.addEventListener("mousedown", function (event) {
      var el = $("big-chart");
      if (event.button !== 0 || !el || !el._fullBars || el._fullBars.length < 2) return;
      var track = host.querySelector(".cnav-track");
      var rect = track && track.getBoundingClientRect ? track.getBoundingClientRect() : null;
      if (!rect || rect.width <= 0) return;
      trackW = rect.width;
      var fullLen = el._fullBars.length;
      var f = el._winF || { start: 0, end: fullLen };
      start0 = f.start;
      end0 = f.end;
      x0 = event.clientX;
      var hit = event.target && event.target.getAttribute ? event.target.getAttribute("data-nav") : "";
      if (hit === "h-l" || hit === "h-r" || hit === "win") {
        mode = hit;
      } else {
        var clickRatio = Math.max(0, Math.min(1, (event.clientX - rect.left) / trackW));
        var span = Math.max(1, end0 - start0);
        var center = clickRatio * fullLen;
        var ns = Math.max(0, Math.min(fullLen - span, center - span / 2));
        el._rangeId = "";
        applyWindowSlots(el, ns, ns + span);
        redrawZoomedChart(el);
        mode = "win";
        start0 = el._winF.start;
        end0 = el._winF.end;
      }
      event.preventDefault();
    });

    if (typeof window !== "undefined" && window.addEventListener) {
      window.addEventListener("mousemove", function (event) {
        if (!mode) return;
        var el = $("big-chart");
        if (!el || !el._fullBars || !el._fullBars.length) { mode = ""; return; }
        var fullLen = el._fullBars.length;
        var dBars = ((event.clientX - x0) / Math.max(1, trackW)) * fullLen;
        var minSpan = Math.min(5, fullLen);
        el._rangeId = "";
        if (mode === "win") {
          var span = Math.max(1, end0 - start0);
          var ns = Math.max(0, Math.min(fullLen - span, start0 + dBars));
          applyWindowSlots(el, ns, ns + span);
        } else if (mode === "h-l") {
          var ls = Math.max(0, Math.min(end0 - minSpan, start0 + dBars));
          applyWindowSlots(el, ls, end0);
        } else if (mode === "h-r") {
          var re = Math.min(fullLen, Math.max(start0 + minSpan, end0 + dBars));
          applyWindowSlots(el, start0, re);
        }
        scheduleRedraw(el);
      });
      window.addEventListener("mouseup", function () { mode = ""; });
    }
  }

  function syncRthTip(el) {
    var tip = $("s-rth-tip");
    var pane = $("s-pane");
    if (!tip) return;
    var view = (el && el._view) || (chromeCtx && chromeCtx.period) || "1min";
    var show = !DAILY_VIEWS[view] && !!prefs.rthOnly && !!lastSessionExt;
    tip.hidden = !show;
    if (pane && pane.classList) pane.classList.toggle("has-rth-tip", show);
    if (show && !tip.innerHTML) {
      tip.innerHTML = '<span>当前为盘外交易时段，「仅盘中」仅展示常规收盘走势</span><button type="button" class="ct-btn on" data-rth-all="1">切换全时段</button>';
    }
  }

  function syncCtoolsBar(ctools, view, isMain) {
    CFG.syncCtoolsBar(ctools, view, isMain, toolMode);
  }

  function syncChromeActive(el) {
    var view = (el && el._view) || (chromeCtx && chromeCtx.period) || CFG.getPeriod() || "day";
    var isDaily = !!DAILY_VIEWS[view];
    syncCtoolsBar($("s-ctools"), view, true);
    syncCtoolsBar((gridChromeCtx && gridChromeCtx.ctoolsEl) || $("g-ctools"), (gridChromeCtx && gridChromeCtx.period) || CFG.getPeriod() || view, false);
    var periods = $("s-periods");
    var resetBtn = periods && periods.querySelector ? periods.querySelector('[data-zoom="reset"]') : null;
    if (resetBtn) {
      var zoomed = !!(el && ((el._fullBars && el._win && (el._win.start > 0 || el._win.end < el._fullBars.length)) || el._yRange || (el._yScale && Math.abs(el._yScale - 1) > 0.01)));
      resetBtn.hidden = !zoomed;
    }
    syncRthTip(el);
    var rangebar = $("s-rangebar");
    if (rangebar) {
      rangebar.hidden = !isDaily;
      var activeRange = (el && el._rangeId) || "";
      rangebar.querySelectorAll("[data-range]").forEach(function (b) { b.classList.toggle("on", b.getAttribute("data-range") === activeRange); });
      var meta = rangebar.querySelector("#cr-meta");
      if (meta) {
        var bars = el && el._bars;
        meta.textContent = (bars && bars.length) ? (barKey(bars[0]) + " ~ " + barKey(bars[bars.length - 1]) + " · " + bars.length + "根") : "--";
      }
    }
  }

  function syncChromePostDraw(el) {
    if (!isBig(el)) return;
    var jump = $("c-jump-live");
    if (jump) {
      var full = el._fullBars;
      var win = el._win;
      jump.hidden = !(full && win && !el._pinnedRight && win.end < full.length);
    }
    renderNavSlider(el);
    syncChromeActive(el);
  }

  function renderCtoolsHtml(allowDraw) { return CFG.renderCtoolsHtml(allowDraw !== false); }
  function renderRangebarHtml() { return CFG.renderRangebarHtml(); }

  function decoratePeriodsBar(periodsEl, activePeriod) {
    if (CFG.decoratePeriodsBar) CFG.decoratePeriodsBar(periodsEl, activePeriod);
  }

  function showCustomPopover(anchor, tag, html, onClick) {
    if (!anchor || typeof document === "undefined") return;
    if (openPop && openPop._tag === tag) { closePopups(); return; }
    closePopups();
    var pop = document.createElement("div");
    pop.className = "c-pop c-pop-panel";
    pop._tag = tag;
    pop.innerHTML = html;
    pop.addEventListener("click", onClick);
    document.body.appendChild(pop);
    positionPopover(pop, anchor, false);
    openPop = pop;
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.pushEsc) window.DeskCore.pushEsc("chart-pop", closePopups);
  }

  function applyRenderPrefChange(chartEl, resetY) {
    savePrefs();
    if (resetY && chartEl) { chartEl._yRange = null; chartEl._lockedPadR = 0; }
    syncChromeActive(chartEl);
    if (chartEl && chartEl._fullBars && chartEl._fullBars.length) redrawZoomedChart(chartEl);
    redrawAllGridCharts();
    closePopups();
  }

  function handleCtoolClick(ev, anchorFallback) {
    var chartEl = $("big-chart");
    var t = ev && ev.target;
    var ovBtn = t && t.closest ? t.closest("[data-ov]") : null;
    if (ovBtn) { prefs.overlay = ovBtn.getAttribute("data-ov"); applyRenderPrefChange(chartEl, false); return; }
    var subBtn = t && t.closest ? t.closest("[data-sub]") : null;
    if (subBtn) { prefs.sub = subBtn.getAttribute("data-sub"); applyRenderPrefChange(chartEl, false); return; }
    var stOpt = t && t.closest ? t.closest("[data-style]") : null;
    if (stOpt) { prefs.chartStyle = stOpt.getAttribute("data-style"); applyRenderPrefChange(chartEl, false); return; }
    var ctBtn = t && t.closest ? t.closest("[data-ct]") : null;
    if (!ctBtn || ctBtn.disabled) return;
    var act = ctBtn.getAttribute("data-ct");
    var fromGrid = !!(ctBtn.closest && ctBtn.closest(".gbar .ctools, #g-ctools, #bg-ctools"));
    var view = fromGrid ? ((gridChromeCtx && gridChromeCtx.period) || CFG.getPeriod() || "1min") : ((chartEl && chartEl._view) || (chromeCtx && chromeCtx.period) || CFG.getPeriod() || "1min");
    var isLine = view === "intraday" || view === "d5";
    if (act === "ind-menu") {
      showCustomPopover(ctBtn, "ind-menu", CFG.renderIndMenuHtml(isLine, view), function (e2) { handleCtoolClick(e2, ctBtn); });
    } else if (act === "draw-menu") {
      showCustomPopover(ctBtn, "draw-menu", CFG.renderDrawMenuHtml(toolMode), function (e2) { handleCtoolClick(e2, ctBtn); });
    } else if (act === "style") {
      showMenuPopover(ctBtn, "style", STYLE_ITEMS, prefs.chartStyle, function (val) { prefs.chartStyle = val; applyRenderPrefChange(chartEl, false); });
    } else if (act === "rth") {
      prefs.rthOnly = !prefs.rthOnly; savePrefs(); syncChromeActive(chartEl);
      if (fromGrid && gridChromeCtx && gridChromeCtx.onReloadGrid) gridChromeCtx.onReloadGrid();
      else if (chromeCtx && chromeCtx.onSelectPeriod) chromeCtx.onSelectPeriod(view);
    } else if (act === "log") {
      prefs.logScale = !prefs.logScale; applyRenderPrefChange(chartEl, true);
    } else if (act === "holdings") {
      prefs.showHoldings = !prefs.showHoldings; applyRenderPrefChange(chartEl, false);
    } else if (act === "bands") {
      prefs.showBands = !prefs.showBands; applyRenderPrefChange(chartEl, true);
    } else if (act === "alert") {
      var aSym = normSym((chartEl && chartEl._symbol) || (chromeCtx && chromeCtx.symbol) || "");
      var trdAl = trading();
      closePopups();
      if (aSym && trdAl && trdAl.openAlertPopover) openPop = trdAl.openAlertPopover(anchorFallback || ctBtn, chartEl, aSym, function () { redrawZoomedChart(chartEl); });
    } else if (act === "measure" || act === "hline" || act === "trend") {
      toolMode = toolMode === act ? "pan" : act; trendAnchor = null; drawPreview = null; closePopups(); syncChromeActive(chartEl); if (chartEl) redrawZoomedChart(chartEl);
    } else if (act === "clear-draw") {
      if (chartEl && chartEl._symbol) saveDrawings(chartEl._symbol, chartEl._view, []);
      trendAnchor = null; drawPreview = null; activeMeasure = null; updateMeasureTip(null); toolMode = "pan"; closePopups(); syncChromeActive(chartEl); redrawZoomedChart(chartEl);
    }
  }

  function onChartDocMouseDown(ev) {
    if (!openPop || (openPop.contains && openPop.contains(ev.target))) return;
    if (ev.target && ev.target.closest && ev.target.closest('[data-ct="style"], [data-ct="ind-menu"], [data-ct="draw-menu"], [data-range="custom"], [data-more-min]')) return;
    closePopups();
  }

  function mountGridChartChrome(ctx) {
    gridChromeCtx = ctx || null;
    var ctools = (ctx && ctx.ctoolsEl) || $("g-ctools");
    if (ctools) {
      ctools.innerHTML = renderCtoolsHtml(false);
      if (!ctools._bound) { ctools._bound = true; ctools.addEventListener("click", handleCtoolClick); }
    }
    if (ctx && ctx.scope && ctx.scope.track && typeof document !== "undefined" && document.addEventListener && !document._gridPopBound) {
      document._gridPopBound = true;
      document.addEventListener("mousedown", onChartDocMouseDown);
      ctx.scope.track(function () { document._gridPopBound = false; closePopups(); document.removeEventListener("mousedown", onChartDocMouseDown); });
    }
    syncCtoolsBar(ctools, (ctx && ctx.period) || CFG.getPeriod(), false);
  }

  function mountStockChartChrome(ctx) {
    chromeCtx = ctx || null;
    closePopups();
    toolMode = "pan"; trendAnchor = null; drawPreview = null;
    var el = $("big-chart");
    decoratePeriodsBar(ctx && ctx.periodsEl, ctx && ctx.period);
    var ctools = $("s-ctools");
    if (ctools) {
      ctools.innerHTML = renderCtoolsHtml();
      if (!ctools._bound) { ctools._bound = true; ctools.addEventListener("click", handleCtoolClick); }
    }
    var rthTip = $("s-rth-tip");
    if (rthTip && !rthTip._bound) {
      rthTip._bound = true;
      rthTip.addEventListener("click", function (ev) {
        if (!ev.target || !ev.target.closest || !ev.target.closest("[data-rth-all]")) return;
        prefs.rthOnly = false; savePrefs();
        if (chromeCtx && chromeCtx.onSelectPeriod) chromeCtx.onSelectPeriod(($("big-chart") && $("big-chart")._view) || chromeCtx.period);
      });
    }
    var rangebar = $("s-rangebar");
    if (rangebar) {
      rangebar.innerHTML = renderRangebarHtml();
      if (!rangebar._bound) {
        rangebar._bound = true;
        rangebar.addEventListener("click", function (ev) {
          var btn = ev.target && ev.target.closest ? ev.target.closest("[data-range]") : null;
          if (!btn) return;
          var rid = btn.getAttribute("data-range");
          if (rid === "custom") { showCustomDatePopover(btn, $("big-chart")); return; }
          closePopups(); applyRangePreset(rid);
        });
      }
    }
    var jump = $("c-jump-live");
    if (jump && !jump._bound) {
      jump._bound = true;
      jump.addEventListener("click", function () { var c = $("big-chart"); if (c) jumpToEdge(c, "right"); });
    }
    if (ctx && ctx.scope && ctx.scope.track && typeof document !== "undefined" && document.addEventListener) {
      var onKey = function (event) {
        if (event.isComposing || event.keyCode === 229) return;
        var vStock = $("vStock");
        if (!vStock || !vStock.classList || !vStock.classList.contains("on") || (window._sTab && window._sTab !== "图表")) return;
        var t = event.target;
        if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable)) return;
        var chartEl = $("big-chart");
        if (!chartEl || !chartEl._fullBars || !chartEl._fullBars.length) return;
        if (event.key === "Escape") {
          if (chartEl._cancelOrderDrag && chartEl._cancelOrderDrag()) { event.preventDefault(); if (event.stopImmediatePropagation) event.stopImmediatePropagation(); return; }
          if (openPop || toolMode !== "pan" || activeMeasure) {
            closePopups(); toolMode = "pan"; trendAnchor = null; drawPreview = null; activeMeasure = null; updateMeasureTip(null);
            syncChromeActive(chartEl); redrawZoomedChart(chartEl);
            event.preventDefault(); if (event.stopImmediatePropagation) event.stopImmediatePropagation();
          }
          return;
        }
        var activeEl = document.activeElement;
        if (activeEl !== chartEl && !(chartEl.contains && chartEl.contains(activeEl)) && !chartHovered) return;
        var visCount = Math.max(1, chartEl._win ? (chartEl._win.end - chartEl._win.start) : chartEl._fullBars.length);
        var k = event.key;
        if (k === "ArrowLeft") { event.preventDefault(); panChart(chartEl, -Math.max(1, visCount * 0.12)); }
        else if (k === "ArrowRight") { event.preventDefault(); panChart(chartEl, Math.max(1, visCount * 0.12)); }
        else if (k === "ArrowUp") { event.preventDefault(); panChartY(chartEl, 28); }
        else if (k === "ArrowDown") { event.preventDefault(); panChartY(chartEl, -28); }
        else if (k === "=" || k === "+") { event.preventDefault(); zoomChart(chartEl, 0.85, 0.5); }
        else if (k === "-") { event.preventDefault(); zoomChart(chartEl, 1.18, 0.5); }
        else if (k === "Home") { event.preventDefault(); jumpToEdge(chartEl, "left"); }
        else if (k === "End") { event.preventDefault(); jumpToEdge(chartEl, "right"); }
        else if (k === "0") { event.preventDefault(); resetChartZoom(chartEl); }
      };
      document.addEventListener("mousedown", onChartDocMouseDown);
      document.addEventListener("keydown", onKey, true);
      ctx.scope.track(function () { closePopups(); document.removeEventListener("mousedown", onChartDocMouseDown); document.removeEventListener("keydown", onKey, true); });
    }
    syncChromeActive(el);
  }

  function toggleMoreMin(anchor, currentPeriod, onSelect) {
    showMenuPopover(anchor, "more-min", EXTRA_MIN_PERIODS, currentPeriod, function (val) { if (typeof onSelect === "function") onSelect(val); }, false);
  }

  window.DeskChart = {
    clearChartRetry: clearChartRetry, stopChartRequest: stopChartRequest, showChartMiss: showChartMiss, chartBox: chartBox,
    paintOhlc: paintOhlc, redrawZoomedChart: redrawZoomedChart, zoomChart: zoomChart, panChart: panChart, panChartY: panChartY,
    centerYOnPrice: centerYOnPrice, resetChartY: resetChartY, jumpToEdge: jumpToEdge, resetChartZoom: resetChartZoom,
    scaleChartY: scaleChartY, drawChart: drawChart, loadChart: loadChart, redrawGridChart: redrawGridChart,
    syncChartSize: syncChartSize, clearCrosshair: clearCrosshair, paintPushedChart: paintPushedChart,
    ingestLiveQuote: ingestLiveQuote, mountStockChartChrome: mountStockChartChrome, mountGridChartChrome: mountGridChartChrome, toggleMoreMin: toggleMoreMin,
    closePopups: closePopups, syncHoldingsFromSnapshot: syncHoldingsFromSnapshot, applyOptimisticOrderMutation: applyOptimisticOrderMutation, extractStockRefLines: extractStockRefLines, redrawAllGridCharts: redrawAllGridCharts,
    getSymbolAlerts: getSymbolAlerts, addSymbolAlert: addSymbolAlert, removeSymbolAlert: removeSymbolAlert, checkPriceAlerts: checkPriceAlerts,
    getPrefs: function () { return CFG.get(); },
    setPrefs: function (next) {
      if (!next || typeof next !== "object") return;
      CFG.update(next);
      prefs = CFG.getRef();
      var el = $("big-chart");
      syncChromeActive(el);
      if (el && el._fullBars && el._fullBars.length) redrawZoomedChart(el);
      redrawAllGridCharts();
    }
  };
})();
