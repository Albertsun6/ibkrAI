/* 持仓页顶部「组合概览 + 仓位分布条」（从 desk-books-orders.js 抽离，挂于 window.DeskBooksOverview）。 */
(function () {
  "use strict";

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.esc) {
      return window.DeskCore.esc(value);
    }
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  var ALLOC_COLORS = ["#2563eb", "#0891b2", "#7c3aed", "#d97706", "#059669", "#64748b", "#94a3b8"];

  function ovMoneyHtml(v, isSigned) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.fmtTruncMoneyHtml) {
      return window.DeskCore.fmtTruncMoneyHtml(v, { trunc: true, signed: !!isSigned, currency: "$", minusChar: "−", tipPrefix: "精确值 " });
    }
    if (v == null || v === "" || !isFinite(Number(v))) return "--";
    var clean = Math.round(Number(v) * 1e8) / 1e8;
    if (Math.abs(clean - Math.round(clean)) < 1e-6) clean = Math.round(clean);
    var absE = Math.abs(clean).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    var exact = clean < 0 ? "−$" + absE : (isSigned && clean > 0 ? "+$" + absE : "$" + absE);
    var t = clean < 0 ? Math.ceil(clean) : Math.floor(clean);
    var shown = t === 0 ? "$0" : (t < 0 ? "−$" : (isSigned && t > 0 ? "+$" : "$")) + Math.abs(t).toLocaleString("en-US");
    return Math.abs(clean - t) >= 1e-6 ? '<span class="trunc-num" data-tip="精确值 ' + esc(exact) + '">' + esc(shown) + "</span>" : esc(shown);
  }

  function ovFmtPct(v) {
    if (v == null || v === "" || !isFinite(Number(v))) return "--";
    var n = Number(v) * 100;
    return (n > 0 ? "+" : (n < 0 ? "−" : "")) + Math.abs(n).toFixed(2) + "%";
  }

  function ovCls(v) {
    if (v == null || v === "" || !isFinite(Number(v))) return "";
    var n = Number(v);
    if (Math.abs(n) < 1e-9) return "";
    return n > 0 ? "up" : "down";
  }

  /* 占比都除以净值。现金是负数（借了钱）时饼里只画持仓，图例单列「借款」 */
  function allocItems(rows, nav, cash, usd, clean) {
    var bySym = {};
    (rows || []).forEach(function (r) {
      var mv = r && !r.is_total ? usd(r, Number(r.market_value) || 0) : 0;
      if (!mv) return;
      var sym = clean(r.symbol) || r.symbol || "其他";
      bySym[sym] = (bySym[sym] || 0) + mv;
    });
    var items = Object.keys(bySym).map(function (sym) { return { label: sym, pct: bySym[sym] / nav * 100 }; });
    items.sort(function (a, b) { return Math.abs(b.pct) - Math.abs(a.pct); });
    var top = items.slice(0, 5), rest = items.slice(5).reduce(function (acc, it) { return acc + it.pct; }, 0);
    if (Math.abs(rest) > 0.05) top.push({ label: "其他持仓", pct: rest });
    if (top.length && Math.abs(cash / nav) > 0.0005) top.push({ label: cash < 0 ? "借款" : "现金", pct: cash / nav * 100, cash: true, loan: cash < 0 });
    return top;
  }

  function renderAllocPie(rows, nlv, cashValue, usd, cleanSymbolFn) {
    var nav = Number(nlv);
    if (!(nav > 0) || !window.DeskUI || !window.DeskUI.pie) return "";
    var top = allocItems(rows, nav, Number(cashValue) || 0, usd, cleanSymbolFn || String);
    if (!top.length) return "";
    var sum = top.reduce(function (acc, it) { return acc + (it.loan ? 0 : Math.abs(it.pct)); }, 0) || 1;
    return '<div class="pos-ov-pie">' + window.DeskUI.pie(top.map(function (it, idx) {
      return { label: it.label, pct: it.loan ? 0 : Math.abs(it.pct) / sum * 100, text: (it.pct < 0 ? "−" : "") + Math.abs(it.pct).toFixed(1) + "%", cls: it.loan ? "is-loan" : "", color: it.loan ? "transparent" : it.cash ? "var(--c-head-line)" : ALLOC_COLORS[idx % (ALLOC_COLORS.length - 1)] };
    })) + "</div>";
  }

  /* 盈透隔几秒到几分钟才报一次净值、当日盈亏。两次之间按持仓盈亏的变化补上，它一报新数就从新数重新算 */
  var bases = {};
  function follow(key, value, gain) {
    if (value == null || !isFinite(Number(value)) || gain == null) return value;
    var b = bases[key];
    if (!b || b.value !== value) b = bases[key] = { value: value, gain: gain };
    return Number(value) + gain - b.gain;
  }

  /* 每日净值，半小时取一次，取到再重画 */
  var navAll = [], flowAll = [], navAt = 0;
  var navWaits = [];
  function loadNav(onReady) {
    if (typeof fetch !== "function" || Date.now() - navAt < 1800000) {
      if (onReady && !navAll.length && navWaits.indexOf(onReady) < 0) navWaits.push(onReady);
      return;
    }
    navAt = Date.now();
    function again() { navAt = Date.now() - 1785000; }  // 没取到，15 秒后再试
    fetch("/api/nav-history?days=3700", { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (d) {
      var off = (d && d.holidays) || [];
      navAll = ((d && d.days) || []).filter(function (x) { return off.indexOf(x[0]) < 0; });
      flowAll = (d && d.flows) || [];
      if (!navAll.length && !(d && d.ok)) return again();
      if (navAll.length) navWaits.concat(onReady || []).forEach(function (fn) { fn(); });
      navWaits = [];
    }).catch(again);
  }

  /* 每天盈亏 = 净值变化 − 当天出入金。周末和假日并到下一个交易日；今天那根用实时的当日盈亏 */
  function dayGains(days, flows, today, todayGain) {
    var out = [], prev = null;
    (days || []).forEach(function (d) {
      var wd = new Date(d[0] + "T12:00:00Z").getUTCDay();
      if (wd === 0 || wd === 6 || (today && d[0] >= today)) return;
      if (prev) {
        var moved = (flows || []).reduce(function (acc, f) { return f[0] > prev[0] && f[0] <= d[0] ? acc + Number(f[1]) : acc; }, 0);
        out.push({ day: d[0], value: Number(d[1]) - Number(prev[1]) - moved });
      }
      prev = d;
    });
    if (today && todayGain != null && isFinite(Number(todayGain))) out.push({ day: today, value: Number(todayGain) });
    return out;
  }

  /* 周末、假日下一个交易日还没开始，图画到上一个交易日为止。盈透这时已经清零，那天的盈亏用净值变化算，含盘后。
     周末 24/7 开着、盈透又报了新的盈亏，就照常显示它；图上那天用记下的收盘净值，不把周末的算进去。
     断线时没有净值，也用记下的。那天之后的出入金不算在那天头上 */
  function dayView(session, days, flows, nav, daily) {
    var s = session || {}, live = { end: s.trade_date, nav: nav, gain: daily, past: false };
    if (["holiday", "weekend", "weekend_24_7"].indexOf(s.kind) < 0 || !s.prev_session) return live;
    var before = null, kept = null;
    (days || []).forEach(function (d) {
      var wd = new Date(d[0] + "T12:00:00Z").getUTCDay();
      if (wd === 0 || wd === 6) return;
      if (d[0] < s.prev_session) before = d;
      if (d[0] === s.prev_session) kept = Number(d[1]);
    });
    function moved(from, to) { return (flows || []).reduce(function (acc, f) { return f[0] > from && (!to || f[0] <= to) ? acc + Number(f[1]) : acc; }, 0); }
    var on = nav > 0, moving = on && s.kind === "weekend_24_7" && Math.abs(Number(daily) || 0) >= 1;
    var end = on && !(moving && kept) ? Number(nav) - moved(s.prev_session) : kept;
    return { end: s.prev_session, nav: end, gain: before && end ? end - Number(before[1]) - moved(before[0], s.prev_session) : null, past: !moving };
  }

  /* 报告「按日」的总盈亏和概览的小图都从这里取 */
  var todayNow = [];
  function netRows(from, to, onReady) {
    loadNav(onReady);
    return dayGains(navAll, flowAll, todayNow[0], todayNow[1]).filter(function (x) { return (!from || x.day >= from) && (!to || x.day <= to); })
      .map(function (x) { return { trade_date: x.day, net_pnl_usd: x.value }; });
  }

  /* 前四个往回数，周初、月初、年初也有东西看；「今年」从 1 月 1 日算 */
  var RANGES = [{ id: "7d", label: "7天" }, { id: "1m", label: "1月", months: 1 }, { id: "3m", label: "3月", months: 3 }, { id: "1y", label: "1年", months: 12 }, { id: "year", label: "今年" }];
  var OLD_RANGES = { week: "7d", month: "1m", quarter: "3m" };
  function rangeOf(id) { return RANGES.find(function (x) { return x.id === (OLD_RANGES[id] || id); }) || RANGES[0]; }
  var range = "7d";
  try { range = rangeOf(localStorage.getItem("desk.posDayRange")).id; } catch (err) {}
  function rangeStart(id, today) {
    var r = rangeOf(id), d = new Date(today + "T12:00:00Z"), day = d.getUTCDate();
    if (r.id === "year") return today.slice(0, 5) + "01-01";
    if (!r.months) d.setUTCDate(day - 6);
    else {
      d.setUTCDate(1);
      d.setUTCMonth(d.getUTCMonth() - r.months);
      var last = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0)).getUTCDate();
      d.setUTCDate(Math.min(day, last) + 1);
    }
    return d.toISOString().slice(0, 10);
  }

  function dayBarsHtml(today, todayGain) {
    var U = window.DeskUI;
    if (!today || !U || !U.dailyPnlChart || !navAll.length) return "";
    todayNow = [today, todayGain];
    var rows = netRows(rangeStart(range, today), today), sum = rows.reduce(function (acc, x) { return acc + x.net_pnl_usd; }, 0);
    return '<div class="pos-ov-days"><div class="pos-ov-dayshd"><span class="pos-ov-k">历史盈亏</span><b class="' + ovCls(sum) + '">' + ovMoneyHtml(sum, true) + "</b></div>" +
      '<button type="button" class="pos-ov-daysgo" data-ov-report data-ai-exempt="pure-visual" aria-label="到报告里看">' + U.dailyPnlChart({ rows: rows, mode: "net", small: true }) + "</button></div>";
  }

  function setRange(id) {
    range = id;
    try { localStorage.setItem("desk.posDayRange", id); } catch (err) {}
  }

  function openReport() {
    window.location.hash = "#returns?tab=daily";
    if (window.LedgerPage) window.LedgerPage.setViewFilter({ tab: "daily", preset: "custom", start: rangeStart(range, todayNow[0]), end: todayNow[0], chart_mode: "net" });
  }

  /* 净值折线：从这段时间前一天的收盘画到现在。周末和假日没有收盘，不画 */
  function navPoints(days, from, today, nowNav) {
    var out = [], before = null;
    (days || []).forEach(function (d) {
      var wd = new Date(d[0] + "T12:00:00Z").getUTCDay(), p = { day: d[0], value: Number(d[1]) };
      if (wd === 0 || wd === 6 || d[0] >= today) return;
      if (d[0] < from) before = p; else out.push(p);
    });
    return (before ? [before] : []).concat(out, nowNav > 0 ? [{ day: today, value: Number(nowNav) }] : []);
  }

  /* 给每个点配上本金：这段时间开头的净值，加上之后的出入金 */
  function withBase(pts, flows) {
    var base = pts.length ? pts[0].value : 0;
    return pts.map(function (p, i) {
      var moved = !i ? [] : (flows || []).filter(function (f) { return f[0] > pts[i - 1].day && f[0] <= p.day; }).map(function (f) { return Number(f[1]); });
      base += moved.reduce(function (acc, v) { return acc + v; }, 0);
      return { day: p.day, value: p.value, base: base, note: moved.map(function (v) { return (v > 0 ? "入金 $" : "出金 $") + Math.round(Math.abs(v)).toLocaleString("en-US"); }).join("　") };
    });
  }

  var navSeen = [];
  function navNow() { return navSeen[0] && navAll.length ? withBase(navPoints(navAll, rangeStart(range, navSeen[0]), navSeen[0], navSeen[1]), flowAll) : []; }
  function rangeHtml() { return window.DeskUI.segmented({ attr: 'data-ai-exempt="pure-visual" data-ov-range', value: range, items: RANGES }); }

  function navLineHtml(today, nowNav) {
    var U = window.DeskUI;
    navSeen = [today, nowNav];
    if (!today || !U || !U.valueLine || !navAll.length) return "";
    return '<div class="pos-ov-days"><div class="pos-ov-dayshd"><span class="pos-ov-k">净值走势</span>' + rangeHtml() + "</div>" +
      '<button type="button" class="pos-ov-daysgo" data-ov-nav data-ai-exempt="pure-visual" aria-label="看大图">' + U.valueLine(navNow()) + "</button></div>";
  }

  /* 点开的大图 */
  var NAV_ID = "pos-nav-big";
  function refreshNavBig() {
    var el = document.getElementById(NAV_ID), pts = el && navNow();
    if (!el || pts.length < 2) return;
    var end = pts[pts.length - 1], won = end.value - end.base, start = pts[0].value;
    var sum = function (sign) { return flowAll.reduce(function (acc, f) { var v = Number(f[1]); return f[0] > pts[0].day && f[0] <= end.day && v * sign > 0 ? acc + v : acc; }, 0); }, put = sum(1), took = sum(-1);
    var cell = function (cls, label, v) { return '<span class="' + cls + '"><i aria-hidden="true"></i>' + label + " <b>" + v + "</b></span>"; };
    var html = '<div class="pos-nav-top num"><span>净值 <b>' + ovMoneyHtml(end.value) + "</b></span>" + cell("is-base", "本金", ovMoneyHtml(end.base)) +
      cell(won < 0 ? "is-down" : "is-up", "盈亏", '<em class="' + ovCls(won) + '">' + ovMoneyHtml(won, true) + "</em>") +
      "<span>开始 <b>" + ovMoneyHtml(start) + "</b></span>" + (put ? "<span>入金 <b>" + ovMoneyHtml(put) + "</b></span>" : "") + (took ? "<span>出金 <b>" + ovMoneyHtml(-took) + "</b></span>" : "") + rangeHtml() + "</div>" + window.DeskUI.valueLine(pts, true);
    if (el._html === html) return;
    el._html = html;
    el.querySelector(".dui-modal-body").innerHTML = html;
  }
  function openNavBig() {
    if (document.getElementById(NAV_ID)) return;
    var el = document.createElement("div"), core = window.DeskCore;
    function close() { el.remove(); core.popEsc(NAV_ID); release(); }
    el.id = NAV_ID;
    el.innerHTML = window.DeskUI.modal({ title: "净值走势", wide: true, maskAttr: 'data-day-mask="1"', closeAttr: 'data-day-close="1" data-ai-exempt="pure-visual"' });
    el.addEventListener("click", function (ev) {
      if (ev.target.hasAttribute("data-day-mask") || ev.target.closest("[data-day-close]")) return close();
      var b = ev.target.closest("[data-ov-range]");
      if (b) { setRange(b.getAttribute("data-ov-range")); refreshNavBig(); }
    });
    document.body.appendChild(el);
    refreshNavBig();
    core.pushEsc(NAV_ID, close);
    var release = window.DeskUI.bindModalFocus(el.querySelector(".dui-modal-card"));
  }

  /* ---------- 当日盈亏明细 ---------- */
  var DAY_ID = "pos-day-detail";
  var dayOpen = {}, dayCtx = null;

  /* 每只一行：已实现取当天成交，合计取盈透给的当日盈亏，未实现是两者之差。
     加起来和账户当日盈亏差 1 美元以上，单列一行「其他」 */
  function dailyRows(positions, fills, total, usd, past) {
    var by = {}, order = [];
    function row(id, label) {
      if (!by[id]) { by[id] = { id: id, label: label, real: 0, day: null, orders: [], held: false }; order.push(by[id]); }
      return by[id];
    }
    function idOf(x) { return (x.sec_type || "STK") === "STK" ? "STK " + x.symbol : String(x.con_id || x.contract_label || x.symbol); }
    (positions || []).forEach(function (p) {
      if (!Number(p.qty)) return;
      var r = row(idOf(p), p.contract_label || p.symbol);
      r.held = true;
      r.rate = usd(p, 1);
      var day = past ? p.daily_pnl_prev : p.daily_pnl_stale ? null : p.daily_pnl;
      r.day = day == null || r.rate == null ? null : usd(p, Number(day));
    });
    (fills || []).forEach(function (f) {
      var r = row(idOf(f), f.contract_label || f.local_symbol || f.symbol);
      var rate = !f.currency || f.currency === "USD" ? 1 : r.rate;
      var gain = f.realized_pnl == null || rate == null ? null : Number(f.realized_pnl) * rate;
      r.real = r.real == null || gain == null ? null : r.real + gain;
      var key = String(f.perm_id || f.exec_id) + f.side, o = r.orders.find(function (x) { return x.key === key; });
      if (!o) { o = { key: key, side: f.side, qty: 0, cash: 0, gain: 0, at: "", time: "" }; r.orders.push(o); }
      o.qty += Number(f.qty) || 0;
      o.cash += (Number(f.qty) || 0) * (Number(f.price) || 0);
      o.gain = o.gain == null || gain == null ? null : o.gain + gain;
      if (String(f.time_sort || "") >= o.at) { o.at = String(f.time_sort || ""); o.time = f.hms_et || ""; }
    });
    order.forEach(function (r) {
      if (!r.held) r.day = r.real;
      r.open = !r.held || r.day == null || r.real == null ? null : r.day - r.real;
      r.orders.sort(function (a, b) { return a.at < b.at ? -1 : 1; });
    });
    order.sort(function (a, b) { return Math.abs(b.day || 0) - Math.abs(a.day || 0); });
    var known = order.reduce(function (acc, r) { return acc + (r.day || 0); }, 0);
    var rest = total == null || !isFinite(Number(total)) ? 0 : Number(total) - known;
    return { rows: order, rest: Math.abs(rest) >= 1 ? rest : 0 };
  }

  function dayCell(v) {
    return { html: v == null ? "--" : esc(window.DeskUI.fmtNum(v, true)), cls: ovCls(v) };
  }

  function dayBody(ctx) {
    var usd = ctx.usdAmount || function (_r, v) { return v; };
    var isLocked = ctx.isLockedStock || function () { return false; };
    var total = ctx.dayTotal;
    var d = dailyRows((ctx.rawPos || []).filter(function (r) { return r && !r.is_total && !(ctx.hideLocked !== false && isLocked(r)); }), ctx.dayFills, total, usd, ctx.dayPast);
    var none = { html: "" };
    var rows = d.rows.map(function (r, i) {
      var open = !!dayOpen[r.id] && r.orders.length;
      var name = r.orders.length
        ? '<button type="button" class="pos-day-sym" data-day-row="' + esc(r.id) + '" data-ai-exempt="pure-visual" aria-expanded="' + !!open + '">' + esc(r.label) + '<i aria-hidden="true">' + (open ? "▾" : "▸") + "</i></button>"
        : esc(r.label);
      return {
        cells: [{ html: i + 1 }, { html: name }, r.orders.length ? dayCell(r.real) : { html: "--" }, dayCell(r.open), dayCell(r.day)],
        children: !open ? [] : r.orders.map(function (o) {
          var buy = o.side === "BOT" || o.side === "BUY";
          return { cells: [none, { html: '<span class="num">' + esc(o.time) + '</span> <span class="ot-ord-side ' + (buy ? "buy" : "sell") + '">' + (buy ? "买" : "卖") + "</span> " +
            '<span class="num">' + esc(window.DeskUI.fmtQty(o.qty)) + " @ " + esc(window.DeskUI.fmtNum(o.cash / o.qty)) + "</span>" }, dayCell(buy && !o.gain ? null : o.gain), none, none] };
        })
      };
    });
    if (d.rest) rows.push({ tip: "利息、费用，和以前的浮盈在今天卖掉后转成的差额", cells: [none, { html: "其他" }, { html: "--" }, { html: "--" }, dayCell(d.rest)] });
    if (rows.length) rows.push({ rowCls: "pos-day-sum", cells: [none, { html: "合计" }, dayCell(ctx.dayPast ? d.rows.reduce(function (acc, r) { return acc == null || r.real == null ? null : acc + r.real; }, 0) : (ctx.pnl || {}).realized), { html: "" }, dayCell(total)] });
    return window.DeskUI.expandableTable({
      columns: [{ label: "编号" }, { label: "代码" }, { label: "已实现", align: "right" }, { label: "未实现", align: "right", tip: "今天的变化，不是买入以来的浮盈" }, { label: "合计", align: "right" }],
      rows: rows, emptyText: ctx.dayPast ? "那天没有持仓和成交" : "今天没有持仓和成交"
    });
  }

  function refreshDayDetail(ctx) {
    if (!window.DeskUI) return;
    dayCtx = ctx;
    var el = document.getElementById(DAY_ID), html = el && dayBody(ctx);
    if (!el || el._html === html) return;
    el._html = html;
    el.querySelector(".dui-modal-body").innerHTML = html;
  }

  function openDayDetail() {
    if (!dayCtx || document.getElementById(DAY_ID)) return;
    var el = document.createElement("div"), core = window.DeskCore, attr = 'data-day-close="1" data-ai-exempt="pure-visual"';
    function close() { el.remove(); core.popEsc(DAY_ID); release(); }
    el.id = DAY_ID;
    el.innerHTML = window.DeskUI.modal({ title: "当日盈亏", maskAttr: 'data-day-mask="1"', closeAttr: attr });
    el.addEventListener("click", function (ev) {
      if (ev.target.hasAttribute("data-day-mask") || ev.target.closest("[data-day-close]")) return close();
      var b = ev.target.closest("[data-day-row]");
      if (!b) return;
      var id = b.getAttribute("data-day-row");
      dayOpen[id] = !dayOpen[id];
      refreshDayDetail(dayCtx);
      var again = Array.prototype.find.call(el.querySelectorAll("[data-day-row]"), function (x) { return x.getAttribute("data-day-row") === id; });
      if (again) again.focus();
    });
    document.body.appendChild(el);
    refreshDayDetail(dayCtx);
    core.pushEsc(DAY_ID, close);
    var release = window.DeskUI.bindModalFocus(el.querySelector(".dui-modal-card"));
  }

  /* 保证金提醒：把 #page-risk 里现成的内容搬进弹框，关掉再放回去 */
  var MARGIN_ID = "margin-detail";
  function openMargin() {
    var home = document.getElementById("page-risk"), core = window.DeskCore, PR = window.PanelRender;
    if (!home || document.getElementById(MARGIN_ID)) return;
    var el = document.createElement("div");
    el.id = MARGIN_ID;
    el.innerHTML = window.DeskUI.modal({ title: "保证金提醒", wide: true, maskAttr: 'data-margin-mask="1"', closeAttr: 'data-margin-close="1" data-ai-exempt="pure-visual"' });
    var body = el.querySelector(".dui-modal-body");
    function move(from, to) { while (from.firstChild) to.appendChild(from.firstChild); }
    function close() { move(body, home); el.remove(); core.popEsc(MARGIN_ID); release(); }
    el.addEventListener("click", function (ev) { if (ev.target.hasAttribute("data-margin-mask") || ev.target.closest("[data-margin-close]")) close(); });
    move(home, body);
    document.body.appendChild(el);
    if (PR.lastSnap) PR.renderRisk(PR.lastSnap);
    core.pushEsc(MARGIN_ID, close);
    var release = window.DeskUI.bindModalFocus(el.querySelector(".dui-modal-card"));
  }

  function renderOverview(ctx) {
    var box = ctx && ctx.box;
    if (!box) return;
    if (ctx.openId !== "positions") {
      box.hidden = true;
      return;
    }
    box.hidden = false;
    var p = ctx.pnl || {}, off = dayView(ctx.session, navAll, flowAll, p.net_liquidation, p.daily);
    if (!ctx.ovCollapsed || off.past) loadNav(ctx.onNav);
    var rawPos = ctx.rawPos || [];
    var hideLocked = ctx.hideLocked !== false;
    var isLocked = ctx.isLockedStock || function () { return false; };
    var cleanSym = ctx.cleanSymbol || function (s) { return String(s || ""); };
    var gT = ctx.gT || function (_k, fb) { return fb; };
    var lockedRows = hideLocked ? rawPos.filter(function (r) { return isLocked(r); }) : [];
    var allPos = rawPos.filter(function (r) { return r && !r.is_total && !(hideLocked && isLocked(r)); });
    var posCount = allPos.length;
    var usd = ctx.usdAmount || function (_r, v) { return v; };
    var priced = allPos.filter(function (r) { return r.market_value != null && isFinite(Number(r.market_value)) && usd(r, 1) != null; });
    // 卖空记负数，和表里「合计」的市值一致；有一笔没价格就不给总数
    var posVal = priced.length === posCount ? ovMoneyHtml(priced.reduce(function (acc, r) { return acc + usd(r, Number(r.market_value)); }, 0), false) : "--";
    // 未实现按各行相加，和表里「合计」一致；净值、当日盈亏跟着它一起动
    var adjUnreal = allPos.reduce(function (acc, r) {
      var v = r.unrealized_pnl == null || !isFinite(Number(r.unrealized_pnl)) ? null : usd(r, Number(r.unrealized_pnl));
      return acc == null || v == null ? null : acc + v;
    }, 0);
    var gain = adjUnreal == null ? null : adjUnreal + (Number(p.realized) || 0);
    var navNow = follow("nav", p.net_liquidation, gain), dayNow = follow("day", p.daily, gain);
    var view = dayView(ctx.session, navAll, flowAll, navNow, dayNow);
    if (view.past) dayNow = view.gain;
    var nav = ovMoneyHtml(navNow, false);
    var daily = ovMoneyHtml(dayNow, true);
    var dpct = ovFmtPct(dayNow == null ? null : view.past ? dayNow / (view.nav - dayNow) : dayNow === p.daily || !(navNow - dayNow > 0) ? p.daily_pct : dayNow / (navNow - dayNow));
    var dCls = view.past ? "is-past" : ovCls(dayNow);
    var dTip = view.past ? ' data-tip="上个交易日（周' + esc((ctx.session || {}).prev_weekday) + '）的盈亏"' : "";
    ctx.dayTotal = dayNow;
    ctx.dayPast = view.past;
    var unreal = ovMoneyHtml(adjUnreal, true);
    var uCls = ovCls(adjUnreal);
    var countTip = lockedRows.length ? ' title="已隐藏未解禁：' + esc(lockedRows.map(function (r) { return cleanSym(r.symbol); }).join("、")) + '"' : "";
    var real = ovMoneyHtml(p.realized, true);
    var rCls = ovCls(p.realized);
    var liq = ovMoneyHtml(p.excess_liquidity, false);
    var initM = ovMoneyHtml(p.init_margin, false);
    var maintM = ovMoneyHtml(p.maint_margin, false);
    var cush = (p.cushion != null && isFinite(Number(p.cushion))) ? (Number(p.cushion) * 100).toFixed(0) + "%" : "--";
    var warn = ctx.cushionWarn > 0 ? ctx.cushionWarn * 100 : 5;
    var cushBar = cush !== "--" && window.DeskUI && window.DeskUI.levelBar ? window.DeskUI.levelBar(Number(p.cushion) * 100, warn, "低于 " + warn + "% 会提醒，到 0 被强制平仓") : "";
    var asof = p.account_asof ? "更新 " + esc(p.account_asof) : "";

    if (typeof document !== "undefined" && document.getElementById) { refreshDayDetail(ctx); refreshNavBig(); }

    var nextHtml;
    if (ctx.ovCollapsed) {
      box.classList.add("is-collapsed");
      nextHtml =
        '<div class="pos-ov-mini num">' +
          '<span class="pos-ov-mitem"><span class="pos-ov-k">净值</span><b>' + nav + "</b></span>" +
          '<button type="button" class="pos-ov-mitem pos-ov-daybtn" data-ov-day data-ai-exempt="pure-visual"' + dTip + '><span class="pos-ov-k">当日盈亏</span><b class="' + dCls + '">' + daily + " (" + esc(dpct) + ')</b><i aria-hidden="true">›</i></button>' +
          '<span class="pos-ov-mitem"><span class="pos-ov-k">未实现</span><b class="' + uCls + '">' + unreal + "</b></span>" +
          '<button type="button" class="pos-ov-mitem pos-ov-daybtn" data-ov-margin data-ai-exempt="pure-visual"><span class="pos-ov-k" data-tip="距强平占净值的比例">缓冲</span><b>' + esc(cush) + '</b><i aria-hidden="true">›</i></button>' +
          '<span class="pos-ov-mitem pos-ov-secondary"><span class="pos-ov-k">已实现</span><b class="' + rCls + '">' + real + "</b></span>" +
          '<span class="pos-ov-mitem pos-ov-secondary"><span class="pos-ov-k">距强平</span><b>' + liq + "</b></span>" +
          window.DeskUI.foldButton(false, "data-pos-ov-toggle", false, "pos-overview") +
        "</div>";
    } else {
      box.classList.remove("is-collapsed");
      nextHtml =
        '<div class="pos-ov-head">' +
          '<span class="pos-ov-ttl">组合概览</span>' +
          '<span class="pos-ov-hr">' +
            (asof ? '<span class="pos-ov-asof num">' + asof + "</span>" : "") +
            window.DeskUI.foldButton(true, "data-pos-ov-toggle", false, "pos-overview") +
          "</span>" +
        "</div>" +
        '<div class="pos-ov-grid num">' +
          '<div class="pos-ov-hero">' +
            '<div class="pos-ov-top">' +
              '<div><div class="pos-ov-k">净值</div><div class="pos-ov-nav">' + nav + "</div></div>" +
              '<button type="button" class="pos-ov-daybtn" data-ov-day data-ai-exempt="pure-visual"' + dTip + '><span class="pos-ov-k">当日盈亏</span>' +
                '<span class="pos-ov-dayrow ' + dCls + '"><b class="pos-ov-nav">' + daily + "</b><span>" + esc(dpct) + '</span><i aria-hidden="true">›</i></span></button>' +
            "</div>" +
          "</div>" +
          '<div class="pos-ov-metrics">' +
            '<div class="pos-ov-pair">' +
              '<div class="pos-ov-cell"><span class="pos-ov-k" data-tip="全部持仓的市值相加，卖空记负数">持仓市值</span><b class="pos-ov-v"' + countTip + ">" + posVal + "</b></div>" +
              '<div class="pos-ov-cell"><span class="pos-ov-k">初始 / 维持</span><b class="pos-ov-v">' + initM + ' <span class="pos-ov-dim">/ ' + maintM + "</span></b></div>" +
            "</div>" +
            '<div class="pos-ov-pair">' +
              '<div class="pos-ov-cell"><span class="pos-ov-k">未实现</span><b class="pos-ov-v ' + uCls + '">' + unreal + "</b></div>" +
              '<div class="pos-ov-cell"><span class="pos-ov-k">已实现</span><b class="pos-ov-v ' + rCls + '">' + real + "</b></div>" +
            "</div>" +
            '<div class="pos-ov-pair">' +
              '<div class="pos-ov-cell"><span class="pos-ov-k" data-tip="账户里比维持保证金多出来的钱，盈透叫超额流动性；到 0 会被强制平仓">' + esc(gT("account.excess_liquidity", "距强平", true)) + '</span><b class="pos-ov-v">' + liq + "</b></div>" +
              '<div class="pos-ov-cell"><span class="pos-ov-k" data-tip="距强平占净值的比例">' + esc(gT("account.cushion", "缓冲", true)) + '</span><span class="pos-ov-v"><button type="button" class="pos-ov-daybtn" data-ov-margin data-ai-exempt="pure-visual" aria-label="保证金提醒"><b>' + esc(cush) + '</b> <i aria-hidden="true">›</i></button>' + cushBar + "</span></div>" +
            "</div>" +
            '<div class="pos-ov-pair">' +
              '<div class="pos-ov-cell"><span class="pos-ov-k" data-tip="盈透给的数，最多能买多少钱的股票。各只股票保证金不同，实际可能少一些">购买力</span><b class="pos-ov-v">' + ovMoneyHtml(ctx.buyingPower, false) + "</b></div>" +
              '<div class="pos-ov-cell"><span class="pos-ov-k">现金</span><b class="pos-ov-v">' + ovMoneyHtml(ctx.cash, false) + "</b></div>" +
            "</div>" +
          "</div>" +
          renderAllocPie(allPos, navNow, ctx.cash, usd, cleanSym) +
          '<div class="pos-ov-charts">' + dayBarsHtml(view.end, view.gain) + navLineHtml(view.end, view.nav) + "</div>" +
        "</div>";
    }
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.patchHtmlIfChanged) {
      if (window.DeskCore.bindTableInteraction) window.DeskCore.bindTableInteraction(box);
      window.DeskCore.patchHtmlIfChanged(box, nextHtml, { deferWhilePressed: true });
    } else if (box.innerHTML !== nextHtml) {
      box.innerHTML = nextHtml;
    }
  }

  function filtersHtml(seg, st, gk) {
    var grpMode = st.group_by === "underlying" ? "underlying" : "flat";
    var html = DeskUI.segmented({ attr: "data-seg", label: "持仓品种", value: seg, items: [
      { id: "all", label: "全部" }, { id: "stock", label: "正股" }, { id: "option", label: "期权" }
    ] }) + DeskUI.segmented({ attr: "data-grp", label: "持仓分组", value: grpMode, items: [
      { id: "flat", label: "逐笔", tip: "每笔持仓一行" },
      { id: "underlying", label: "合并", tip: "同一只股票的正股和期权合成一组" }
    ] });
    if (gk && gk.ok && seg !== "stock") {
      html += ["delta", "gamma", "theta", "vega"].map(function (key) {
        var label = key.charAt(0).toUpperCase() + key.slice(1);
        var n = Number(gk[key]);
        var text = gk[key] == null || isNaN(n) ? "--" : String(Math.round(n * 10000) / 10000);
        return '<span class="pill">' + label + " " + esc(text) + "</span>";
      }).join("");
    }
    return html;
  }

  window.DeskBooksOverview = {
    filtersHtml: filtersHtml,
    renderOverview: renderOverview,
    allocItems: allocItems,
    follow: follow,
    dayGains: dayGains,
    dayView: dayView,
    navPoints: navPoints,
    withBase: withBase,
    openNavBig: openNavBig,
    setRange: setRange,
    netRows: netRows,
    rangeStart: rangeStart,
    openReport: openReport,
    dailyRows: dailyRows,
    openDayDetail: openDayDetail,
    openMargin: openMargin
  };
})();
