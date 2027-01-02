/* 持仓与全生命周期订单工作台。与选股共用 window.DeskTable 统一表格引擎。
   下单通过 window.OrderHub 统一滑出/内联抽屉与 window.OrderModal 确认，切走时释放行情线与定时器。 */
(function () {
  "use strict";

  var SCOPES = { positions: "desk-positions", orders: "desk-orders" };
  var TITLES = { positions: "持仓", orders: "挂单" };
  var MISSING = "--";
  var LOCKED_SYMBOLS = { IBKR: 1 };

  var openId = "";
  var keepLines = false;
  var postedKey = null;
  var postedAt = 0;
  var activeCtrl = null;
  var activeScope = null;
  var posGrid = null;
  var query = "";
  var live = {};
  var lastSnap = null;
  var ovCollapsed = true;
  try { ovCollapsed = localStorage.getItem("desk.posOvCollapsed") !== "0"; } catch (err) {}

  function getInspHidden() {
    if (window.DeskInspector && DeskInspector.isSideHidden) return DeskInspector.isSideHidden();
    try { return localStorage.getItem("desk.sideHidden") === "true"; } catch (_e) { return false; }
  }
  function setInspHidden(v) {
    if (window.DeskInspector && DeskInspector.setSideHidden) { DeskInspector.setSideHidden(!!v); return; }
    try { localStorage.setItem("desk.sideHidden", v ? "true" : "false"); } catch (_e) {}
  }
  function getInspW() {
    if (window.DeskInspector && DeskInspector.getWidth) return DeskInspector.getWidth();
    try {
      var sw = Number(localStorage.getItem("desk.detailW") || localStorage.getItem("desk.booksDetailW"));
      if (isFinite(sw) && sw >= 380 && sw <= 720) return Math.round(sw);
    } catch (_e) {}
    return 460;
  }
  function setInspW(w, persist) {
    booksSideW = Math.max(380, Math.min(720, Math.round(Number(w) || 460)));
    if (window.DeskInspector && DeskInspector.setWidth) { booksSideW = DeskInspector.setWidth(booksSideW, persist); return booksSideW; }
    if (persist !== false) { try { localStorage.setItem("desk.detailW", String(booksSideW)); } catch (_e) {} }
    return booksSideW;
  }
  function isNarrowAiBlocking() {
    if (!(window.DeskDetail && DeskDetail.isNarrowSplit && DeskDetail.isNarrowSplit())) return false;
    var aiMask = $("ai-mask");
    return !!(aiMask && !aiMask.hidden && !(aiMask.getAttribute && aiMask.getAttribute("data-ai-layout") === "floating"));
  }
  var booksSideW = getInspW();
  var posDetailOpen = false;
  var posDetailSym = "";
  var rowClickTimer = null;
  var pendingRowSymbol = "";
  var wsSnapSeq = 0, lastAppliedSnapSeq = 0, lastAppliedEpoch = "";
  var lastRowKeys = [];
  var hoverSortDeferred = false;
  var collapsedGroups = {};
  var openOrders = {};
  var posRowOrder = [];
  function canonicalRowKey(k) {
    if (window.DeskCore && DeskCore.canonicalPosKey) return DeskCore.canonicalPosKey(k);
    var s = String(k || "");
    if (s.indexOf("OPT|") !== 0) return s;
    var p = s.split("|");
    if (p.length >= 5) { p[2] = p[2].replace(/-/g, ""); if (p[3] !== "" && isFinite(Number(p[3]))) p[3] = String(Number(p[3])); }
    return p.join("|");
  }
  try {
    var savedPosOrd = JSON.parse(localStorage.getItem("desk.posRowOrder") || "[]");
    if (Array.isArray(savedPosOrd)) posRowOrder = savedPosOrd.filter(function (x) { return typeof x === "string" && x; }).map(canonicalRowKey);
  } catch (err) { posRowOrder = []; }
  var sortState = {
    positions: posRowOrder.length ? { key: "", dir: 0, mode: "val" } : { key: "mv", dir: -1, mode: "val" },
    orders: { key: "id", dir: -1, mode: "val" }
  };

  function $(id) { return document.getElementById(id); }
  function lifecycle() { return window.PageLifecycle; }
  function dt() { return window.DeskTable || null; }
  function wb() { return typeof window !== "undefined" ? (window.DeskWorkbench || null) : null; }
  function gl() { return typeof window !== "undefined" ? (window.DeskGlossary || (window.DeskCore && window.DeskCore.glossary) || null) : null; }
  function gT(key, fb, isShort) { var g = gl(); return g ? (isShort ? g.s(key, fb) : g.t(key, fb)) : fb; }

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function readJson(id) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.readScriptJson) {
      var out = window.DeskCore.readScriptJson(id, []);
      return Array.isArray(out) ? out : [];
    }
    var el = $(id);
    if (!el) return [];
    try { var data = JSON.parse(el.textContent || "[]"); return Array.isArray(data) ? data : []; } catch (err) { return []; }
  }

  function ordHelper() { return typeof window !== "undefined" ? (window.DeskOrdersHelper || null) : null; }

  var ordMode = "active";
  var ordArchiveStatus = "";
  var ordArchiveSource = "";
  var archiveState = { rows: [], seq: 0, loading: false, failed: false };
  var ordStatuses = ordHelper() ? ordHelper().loadStatusFilter() : [];

  function setOrdersView(o) {
    var p = o || {}, box = $("books-q");
    if (p.clear) {
      cancelRowClick();
      ordMode = "active";
      ordStatuses = [];
      ordArchiveStatus = ordArchiveSource = query = "";
      if (box) box.value = "";
      if (ordHelper()) ordHelper().saveStatusFilter([]);
      render();
      return { ok: true, mode: ordMode };
    }
    if (p.order_source !== undefined && (p.order_mode === "active" || p.order_mode === "fills")) {
      return { ok: false, code: "invalid_param", error: "来源筛选仅适用于历史归档视图" };
    }
    var next = p.order_source !== undefined ? "archive" : p.order_mode;
    if (next && next !== ordMode && ["active", "archive", "fills"].indexOf(next) >= 0) {
      cancelRowClick();
      ordMode = next;
      var wrap = $("books-wrap");
      if (wrap) wrap.scrollLeft = 0;
    }
    if (p.order_status !== undefined) {
      if (ordMode === "archive") ordArchiveStatus = p.order_status === "all" ? "" : String(p.order_status);
      else {
        ordStatuses = p.order_status === "all" ? [] : [String(p.order_status)];
        if (ordHelper()) ordHelper().saveStatusFilter(ordStatuses);
      }
    }
    if (p.order_source !== undefined) ordArchiveSource = p.order_source === "all" ? "" : String(p.order_source);
    if (p.query !== undefined) {
      query = String(p.query || "");
      if (box) box.value = query;
    }
    if (p.sortCol !== undefined) {
      if (ordMode === "active") sortState.orders = { key: p.sortDir ? String(p.sortCol) : "", dir: p.sortDir ? Number(p.sortDir) : 0, mode: "val" };
      else if (ordHelper()) ordHelper().setModeSort(ordMode, p.sortCol, p.sortDir);
    }
    if (ordMode === "archive" && (p.order_mode || p.order_status !== undefined || p.order_source !== undefined)) fetchArchiveRows();
    else render();
    return { ok: true, mode: ordMode, statuses: ordStatuses.slice(), archiveStatus: ordArchiveStatus, archiveSource: ordArchiveSource };
  }

  function fetchArchiveRows() {
    ordHelper().loadArchive(archiveState, ordArchiveStatus, ordArchiveSource, function () {
      if (openId === "orders" && ordMode === "archive") render();
    });
  }

  function cleanSymbol(raw) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.cleanSymbol) return window.DeskCore.cleanSymbol(raw);
    var text = String(raw || "").trim().toUpperCase().replace(/ /g, ".");
    return /^[A-Z][A-Z0-9.]{0,14}$/.test(text) ? text : "";
  }

  function isOption(row) {
    return String((row && row.sec_type) || "").toUpperCase() === "OPT";
  }

  function isLockedStock(row) {
    if (!row || row.is_total || isOption(row)) return false;
    return !!LOCKED_SYMBOLS[cleanSymbol(row.symbol)];
  }

  function contractText(row) {
    if (!isOption(row)) return MISSING;
    var exp = String(row.expiry || "");
    var y = 0;
    var m = 0;
    var d = 0;
    if (/^\d{4}-\d{2}-\d{2}/.test(exp)) {
      y = Number(exp.slice(0, 4));
      m = Number(exp.slice(5, 7));
      d = Number(exp.slice(8, 10));
    } else if (/^\d{8}/.test(exp)) {
      y = Number(exp.slice(0, 4));
      m = Number(exp.slice(4, 6));
      d = Number(exp.slice(6, 8));
    }
    var dateText = "";
    if (y && m && d) {
      var year = y === new Date().getFullYear() ? "" : ("0" + (y % 100)).slice(-2) + "-";
      dateText = year + String(m) + "-" + String(d);
    }
    var strike = Number(row.strike);
    var strikeText = !isNaN(strike) && strike !== 0 ? String(strike) : "";
    var right = String(row.right || "").toUpperCase();
    var letter = right === "C" || right === "CALL" ? "C" : right === "P" || right === "PUT" ? "P" : "";
    return [dateText, strikeText + letter].filter(Boolean).join(" ") || MISSING;
  }

  function optionName(row) {
    if (!isOption(row)) return row.display_name || row.name_zh || row.symbol || "";
    var c = contractText(row);
    return [row.symbol, c === MISSING ? "" : c].filter(Boolean).join(" ");
  }

  function money(value) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.fmtMoney) return window.DeskCore.fmtMoney(value, false, false);
    var n = Number(value);
    return (value == null || value === "" || isNaN(n)) ? MISSING : n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  function signed(value) {
    var n = Number(value);
    if (value == null || value === "" || isNaN(n)) return MISSING;
    var body = Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    return n > 0 ? "+" + body : (n < 0 ? "-" + body : body);
  }
  function pct(value) { var n = Number(value); return (value == null || value === "" || isNaN(n)) ? MISSING : signed(n * 100) + "%"; }
  function qtyText(value) {
    var n = Number(value);
    if (value == null || value === "" || isNaN(n)) return MISSING;
    return Math.abs(n - Math.round(n)) < 1e-9 ? String(Math.round(n)) : String(Math.round(n * 10000) / 10000);
  }
  function priceText(value) { return (value == null || value === "" || isNaN(Number(value))) ? MISSING : Number(value).toFixed(2); }
  function chgText(value) {
    if (value == null || value === "" || isNaN(Number(value))) return MISSING;
    var n = Number(value), body = Math.abs(n).toFixed(2);
    return n > 0 ? "+" + body : (n < 0 ? "-" + body : body);
  }
  function pctPointsText(value) {
    if (value == null || value === "" || isNaN(Number(value))) return MISSING;
    var n = Math.round(Number(value) * 100) / 100;
    return n === 0 ? "0.00%" : (n > 0 ? "+" : "-") + Math.abs(n).toFixed(2) + "%";
  }
  function moveClass(quote) {
    if (!quote) return "";
    var p = quote.pct, n = Number(p), c = (p == null || p === "" || isNaN(n)) ? "" : (n > 0 ? "up" : (n < 0 ? "down" : ""));
    return (quote.delayed ? "dly " : "") + c;
  }
  function tone(value) { var n = Number(value); return (isNaN(n) || n === 0) ? "" : (n > 0 ? "up" : "down"); }
  function sideText(side) { return side === "BUY" ? "买" : (side === "SELL" ? "卖" : (side || MISSING)); }

  var TYPE_FALLBACK = { MKT: "市价", "STP LMT": "止损限价", STP: "止损市价", LIT: "触及限价", MIT: "触及市价", "TRAIL LIMIT": "追踪止损限价", TRAIL: "追踪止损", MOC: "收盘市价", LOC: "收盘限价", OCA: "止盈止损", LMT: "限价" };
  function typeText(orderType) {
    var g = gl();
    if (g && g.orderType) return g.orderType(orderType) || "限价";
    return TYPE_FALLBACK[orderType] || orderType || "限价";
  }
  var STATUS_FALLBACK = { PendingSubmit: "待提交", ApiPending: "待提交", PreSubmitted: "预提交", Submitted: "已报", PendingCancel: "待撤", Filled: "已成交", Cancelled: "已撤单", ApiCancelled: "已撤单", Inactive: "未生效", Rejected: "已拒单" };
  function statusCellHtml(row) {
    var raw = String((row && row.status) || "").trim();
    if (!raw) return MISSING;
    var g = gl();
    var txt = (g && g.orderStatus) ? g.orderStatus(raw) : (STATUS_FALLBACK[raw] || raw);
    return '<span title="' + esc(raw) + '">' + esc(txt) + "</span>";
  }

  function greekText(value) {
    var n = Number(value);
    if (value == null || value === "" || !isFinite(n)) return MISSING;
    return (Math.round(n * 10000) / 10000).toFixed(4).replace(/\.?0+$/, "") || "0";
  }

  function portDeltaOf(row) {
    if (!row || row.is_total) return row && row._portDelta != null ? row._portDelta : null;
    if (row._isGroup) return row._portDelta;
    var q = Number(row.qty);
    if (!isFinite(q)) return null;
    if (!isOption(row)) return q;
    var d = Number(row.delta);
    var m = Number(row.multiplier) || 100;
    if (!isFinite(d)) return null;
    return d * q * m;
  }

  function costOf(row) {
    if (!row) return null;
    if (row.cost_amount != null && row.cost_amount !== "" && isFinite(Number(row.cost_amount))) {
      return Number(row.cost_amount);
    }
    var q = Number(row.qty);
    var a = Number(row.avg_cost);
    if (isFinite(q) && isFinite(a)) return q * a;
    return null;
  }

  function avgValue(row) {
    if (!row) return null;
    var n = Number(row.avg_cost);
    if (row.avg_cost == null || row.avg_cost === "" || isNaN(n)) return null;
    if (isOption(row)) {
      var mult = Number(row.multiplier);
      if (mult > 0) return n / mult;
    }
    return n;
  }

  function segment() {
    try {
      var value = localStorage.getItem("ibkr-list-seg:positions");
      if (value === "stock" || value === "option") return value;
    } catch (err) {}
    return "all";
  }

  function fillsSource(countOnly) {
    var rows = lastSnap ? lastSnap.executions_today : readJson("books-executions");
    var groups = lastSnap ? lastSnap.fills : readJson("fills-data");
    if (Array.isArray(rows) && (countOnly || !rows.length || !Array.isArray(groups))) return rows;
    var fullRows = (Array.isArray(groups) ? groups : []).flatMap(function (g) {
      return g && Array.isArray(g.fills) ? g.fills : [g];
    }).filter(Boolean);
    if (!Array.isArray(rows)) return fullRows;
    var details = new Map();
    fullRows.forEach(function (e) { if (e.exec_id) details.set(e.exec_id, e); });
    // 当日简表决定逐笔范围和顺序。完整视图仅按成交 ID 补齐同一笔的字段。
    return rows.map(function (e) {
      var full = e && details.get(e.exec_id);
      return full ? Object.assign({}, full, e) : e;
    });
  }

  function snapPositions() {
    if (lastSnap && Array.isArray(lastSnap.positions)) return lastSnap.positions;
    if (window.PanelRender && PanelRender.lastSnap && Array.isArray(PanelRender.lastSnap.positions)) return PanelRender.lastSnap.positions;
    return null;
  }

  function patchBarHtml(el, html) {
    if (!el) return;
    if (window.DeskCore && DeskCore.patchHtmlIfChanged) {
      if (DeskCore.bindTableInteraction) DeskCore.bindTableInteraction(el);
      DeskCore.patchHtmlIfChanged(el, html, { deferWhilePressed: true });
    } else if (el.innerHTML !== html) el.innerHTML = html;
  }

  function source() {
    if (openId === "orders" && ordMode === "archive") return archiveState.rows;
    if (openId === "orders" && ordMode === "fills") return fillsSource();
    if (openId === "positions") return withWorking(snapPositions() || readJson("list-rows-positions"));
    if (openId === "orders") return (lastSnap && Array.isArray(lastSnap.open_orders)) ? lastSnap.open_orders : readJson("books-orders");
    return [];
  }

  /* 自动交易正挂着单的股票：没持仓也占一行，排在最前 */
  function workingSymbols() {
    var out = {};
    ((lastSnap && lastSnap.open_orders) || []).forEach(function (o) {
      if (/^HTAT/.test(o.order_ref || "") && !isOption(o)) out[cleanSymbol(o.symbol)] = o;
    });
    return out;
  }
  function withWorking(rows) {
    var work = workingSymbols(), list = rows || [];
    list.forEach(function (r) { if (r && !r.is_total && !isOption(r)) delete work[cleanSymbol(r.symbol)]; });
    return Object.keys(work).map(function (sym) {
      return { no: work[sym].order_ref.replace(/^HT(AT\d+).*/, "$1"), symbol: sym, con_id: work[sym].con_id, sec_type: work[sym].sec_type, qty: 0 };
    }).concat(list);
  }
  function workingFirst(rows) {
    var work = workingSymbols(), first = function (r) { return !isOption(r) && !!work[cleanSymbol(r.symbol)]; };
    return rows.filter(first).concat(rows.filter(function (r) { return !first(r); }));
  }

  function filtered(rows) {
    var base = rows || [];
    if (openId === "orders" && ordMode === "active" && ordHelper()) {
      base = ordHelper().filterOrderRows(base, ordStatuses);
    }
    var q = String(query || "").trim().toUpperCase();
    var seg = openId === "positions" ? segment() : "all";
    var hideLocked = openId === "positions" && posTableState().hide_locked !== false;
    return base.filter(function (row) {
      if (!row || row.is_total) return false;
      if (hideLocked && isLockedStock(row)) return false;
      var opt = isOption(row);
      if (seg === "stock" && opt) return false;
      if (seg === "option" && !opt) return false;
      if (!q) return true;
      var blob = [row.symbol, row.display_name, row.name_zh, row.local_symbol, optionName(row), row.ib_order_id, row.short_id].join(" ").toUpperCase();
      return blob.indexOf(q) >= 0;
    });
  }

  function pageSymbols() {
    var out = [];
    if (posDetailOpen && posDetailSym) out.push(posDetailSym);
    if (openId === "positions" && posGrid && posGrid.isGridOn()) {
      posGrid.currentSymbols().forEach(function (sym) {
        if (sym && out.indexOf(sym) < 0) out.push(sym);
      });
    }
    filtered(source()).forEach(function (row) {
      if (isOption(row)) return;
      var sym = cleanSymbol(row.symbol);
      if (sym && out.indexOf(sym) < 0) out.push(sym);
    });
    return out.slice(0, 40);
  }

  function wsLive() {
    return !!(window.__PANEL_LIVE && window.__PANEL_LIVE.isWsReady && window.__PANEL_LIVE.isWsReady());
  }

  function deskTabId() {
    return window.__DESK_TAB_ID || (window.__DESK_TAB_ID = "t_" + Math.random().toString(36).slice(2, 10) + "_" + Date.now().toString(36));
  }

  function postPresence(payload) {
    var bodyPayload = Object.assign({ tab_id: deskTabId() }, payload || {});
    var tok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
    var json = JSON.stringify(bodyPayload);
    if (!window.fetch) return Promise.resolve(null);
    return window.fetch("/api/picks/presence", {
      method: "POST",
      credentials: "same-origin",
      headers: tok ? { "Content-Type": "application/json", "X-CSRF-Token": tok } : { "Content-Type": "application/json" },
      body: json,
      keepalive: true
    }).then(function (res) {
      return res && res.ok ? res.json() : null;
    }).then(function (body) {
      if (body && body.book && posDetailOpen && window.DeskPanel && DeskPanel.updateSharedDetailBook) {
        DeskPanel.updateSharedDetailBook(body.book);
      }
      return body;
    }).catch(function () { return null; });
  }

  function releaseQuotes() {
    postedKey = null;
    postedAt = 0;
    var grace = (window.DeskPanel && DeskPanel.graceSymbols) ? DeskPanel.graceSymbols() : [];
    var keepSyms = (Array.isArray(grace) && grace.length) ? grace : [];
    var keepActive = keepSyms.length > 0;
    if (wsLive()) {
      window.__PANEL_LIVE.syncView({ desk: { active: keepActive, symbols: keepSyms, indices: false, book: "" } });
      return;
    }
    var payload = { active: keepActive, symbols: keepSyms, indices: false, book: "", tab_id: deskTabId() };
    var json = JSON.stringify(payload);
    if (navigator.sendBeacon) {
      try {
        var bTok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
        var bJson = bTok ? JSON.stringify(Object.assign({ csrf_token: bTok }, payload)) : json;
        var blob = new Blob([bJson], { type: "application/json" });
        if (navigator.sendBeacon("/api/picks/presence", blob)) return;
      } catch (err) {}
    }
    postPresence(payload);
  }

  function syncLines() {
    if (!openId) return Promise.resolve(null);
    var symbols = pageSymbols().slice();
    var grace = (window.DeskPanel && DeskPanel.graceSymbols) ? DeskPanel.graceSymbols() : [];
    if (Array.isArray(grace) && grace.length) {
      grace.forEach(function (s) { if (s && symbols.indexOf(s) < 0) symbols.push(s); });
    }
    var closed = typeof document !== "undefined" && document.documentElement && document.documentElement.getAttribute && document.documentElement.getAttribute("data-market-closed") === "1";
    var bookSym = (!closed && posDetailOpen && posDetailSym) ? posDetailSym : "";
    var key = symbols.join(",") + "|book:" + bookSym;
    var nowMs = Date.now();
    if (key === postedKey && nowMs - postedAt < 25000) return Promise.resolve(null);
    postedKey = key;
    postedAt = nowMs;
    if (window.__PANEL_LIVE && window.__PANEL_LIVE.syncView && window.__PANEL_LIVE.syncView({ desk: { active: symbols.length > 0 || !!bookSym, symbols: symbols, indices: false, book: bookSym } })) {
      return Promise.resolve({ ok: true });
    }
    return postPresence({ active: symbols.length > 0 || !!bookSym, symbols: symbols, indices: false, book: bookSym }).then(function (body) {
      if (openId && pageSymbols().length) pullQuotes(activeCtrl);
      return body;
    });
  }

  var posMetricsLoaded = false;
  var posMetricsLoading = false;
  var POS_METRIC_COLS = (wb() && wb().METRIC_BACKED_KEYS) || { turn: 1, vr: 1, cap: 1, pe: 1, iv: 1, iv_rank: 1, adr20: 1 };

  function ensurePosMetrics(cols) {
    if (openId !== "positions" || posMetricsLoaded || posMetricsLoading || !window.fetch) return;
    var needed = (cols || []).some(function (c) { return !!POS_METRIC_COLS[c.k]; });
    if (!needed) return;
    var engine = dt();
    if (engine && engine.getMetrics) {
      var existing = engine.getMetrics() || {};
      var stkSyms = positions().filter(function (r) { return r && !r.is_total && !isOption(r); }).map(function (r) { return cleanSymbol(r.symbol); }).filter(Boolean);
      if (stkSyms.length > 0 && stkSyms.every(function (s) { return !!(existing[s] && existing[s].tech_regime !== undefined); })) {
        posMetricsLoaded = true;
        return;
      }
    }
    posMetricsLoading = true;
    var opts = { credentials: "same-origin" };
    if (activeCtrl && activeCtrl.signal) opts.signal = activeCtrl.signal;
    window.fetch("/api/picks/metrics", opts).then(function (res) {
      return res && res.ok ? res.json() : null;
    }).then(function (body) {
      posMetricsLoading = false;
      if (!body || !Array.isArray(body.rows)) return;
      posMetricsLoaded = true;
      if (typeof window !== "undefined" && window.DeskTech && window.DeskTech.ingestRows) window.DeskTech.ingestRows(body.rows);
      if (engine && engine.ingestMetrics) engine.ingestMetrics(body.rows);
      if (openId === "positions") renderBody({ force: true });
    }).catch(function () { posMetricsLoading = false; });
  }

  function flashBooksCell(symbol, dir) {
    var engine = dt();
    if (engine && engine.flashPriceCell) {
      engine.flashPriceCell("#books-tb", symbol, dir);
      return;
    }
    if (typeof document === "undefined" || !document.querySelectorAll) return;
    var sym = cleanSymbol(symbol);
    if (!sym) return;
    var nodes = document.querySelectorAll('#books-tb tr[data-symbol="' + sym + '"]:not(.tot):not(.grp-parent):not([data-opt="1"]) td[data-k="last"]');
    for (var i = 0; i < nodes.length; i += 1) {
      var td = nodes[i];
      if (!td || !td.classList) continue;
      td.classList.remove("td-flash-up", "td-flash-down");
      void td.offsetWidth;
      td.classList.add(dir > 0 ? "td-flash-up" : "td-flash-down");
    }
  }

  function applyQuotes(body, precomputed) {
    if (!body) return;
    var engine = dt();
    var res = null;
    var flashes = [];
    if (engine && engine.ingestQuotes) {
      res = engine.ingestQuotes(body, live, precomputed);
      if (res && res.staleBatch) return;
      flashes = res.flashes || [];
    } else {
      (body.rows || []).forEach(function (row) {
        if (!row || !row.symbol) return;
        var sym = cleanSymbol(row.symbol);
        if (!sym) return;
        var prev = live[sym];
        if (prev && prev.last != null && row.last != null && Number(prev.last) !== Number(row.last)) {
          flashes.push({ symbol: sym, dir: Number(row.last) > Number(prev.last) ? 1 : -1 });
        }
        var merged = prev ? Object.assign({}, prev) : {};
        Object.keys(row).forEach(function (k) { if (row[k] != null && row[k] !== "") merged[k] = row[k]; });
        merged.symbol = sym;
        live[sym] = merged;
      });
    }
    if (!openId) return;
    var handled = !!(precomputed && precomputed._handledByDeskPanel);
    if (posDetailOpen && !handled) {
      if (body.book && window.DeskPanel && DeskPanel.updateSharedDetailBook) {
        DeskPanel.updateSharedDetailBook(body.book);
      }
      var detChanged = !res || res.bboChanged || !res.changedSymbols || (posDetailSym && res.changedSymbols[posDetailSym]);
      var detailQ = posDetailSym ? ((engine && engine.getQuote ? engine.getQuote(posDetailSym) : null) || live[posDetailSym]) : null;
      if (posDetailSym && detailQ && detChanged && window.DeskPanel && DeskPanel.updateSharedDetailQuote) {
        DeskPanel.updateSharedDetailQuote(posDetailSym, detailQ);
      }
    }
    if (openId === "positions" && (!res || res.anyChanged || flashes.length)) {
      renderBody();
      flashes.forEach(function (item) { flashBooksCell(item.symbol, item.dir); });
      if (posGrid && posGrid.isGridOn()) posGrid.onQuotes(body.session);
    }
  }

  function pullQuotes(ctrl) {
    if (wsLive()) return;
    if (!window.fetch) return;
    var opts = { credentials: "same-origin" };
    if (ctrl) opts.signal = ctrl.signal;
    var syms = pageSymbols();
    var url = "/api/picks/quotes" + (syms.length ? "?symbols=" + encodeURIComponent(syms.join(",")) : "");
    window.fetch(url, opts).then(function (res) {
      return res.ok ? res.json() : null;
    }).then(applyQuotes).catch(function () {});
  }

  function positions() {
    var livePos = snapPositions();
    if (livePos) return livePos;
    var el = $("list-rows-positions");
    if (!el) return null;
    return readJson("list-rows-positions");
  }

  // 合计用：外币行的金额换成美元；没有汇率返回 null，合计显示「--」
  function usdAmount(row, value) {
    if (!row || !("fx_to_usd" in row)) return value;
    return row.fx_to_usd ? value * row.fx_to_usd : null;
  }

  function sumOf(rows, key) {
    var total = 0;
    var any = false, noRate = false;
    var money = key === "_cost" || key === "market_value" || key === "unrealized_pnl" || key === "daily_pnl";
    rows.forEach(function (row) {
      var v = key === "_cost" ? costOf(row) : (key === "_portDelta" ? portDeltaOf(row) : row[key]);
      if (v == null || v === "" || !isFinite(Number(v))) return;
      var n = money ? usdAmount(row, Number(v)) : Number(v);
      if (n == null) { noRate = true; return; }
      total += n; any = true;
    });
    return any && !noRate ? total : null;
  }

  function positionTotal(rows) {
    var cost = sumOf(rows, "_cost"), pnl = sumOf(rows, "unrealized_pnl");
    var pnlPct = cost != null && Math.abs(cost) > 1e-9 && pnl != null ? pnl / Math.abs(cost) : null;
    return { symbol: "合计", display_name: "", qty: sumOf(rows, "qty"), cost_amount: cost, market_value: sumOf(rows, "market_value"), unrealized_pnl: pnl, unrealized_pnl_pct: pnlPct, daily_pnl: sumOf(rows, "daily_pnl"), weight_pct: sumOf(rows, "weight_pct"), _portDelta: sumOf(rows, "_portDelta"), avg_cost: null, market_price: null, sec_type: "STK", is_total: true };
  }

  function orderActions(row) {
    var histBtn = '<button type="button" class="b-btn" data-order-history="1"'
      + ' data-perm-id="' + esc(row.perm_id || 0) + '"'
      + ' data-ib-order-id="' + esc(row.ib_order_id || 0) + '"'
      + ' data-draft-id="' + esc(row.draft_id || "") + '"'
      + ' data-symbol="' + esc(row.symbol || "") + '">追溯</button>';
    var allowed = row.allowed_actions || null;
    var otype = String(row.order_type || "").toUpperCase();
    var stopPx = row.stop_price != null ? row.stop_price : (row.aux_price != null ? row.aux_price : "");
    var common = ' data-confirm-for="' + esc(row.draft_id || "") + '"'
      + ' data-symbol="' + esc(row.symbol) + '"'
      + ' data-sec-type="' + esc(row.sec_type || "STK") + '"'
      + ' data-expiry="' + esc(row.expiry || "") + '"'
      + ' data-strike="' + esc(row.strike != null ? row.strike : "") + '"'
      + ' data-right="' + esc(row.right || "") + '"'
      + ' data-con-id="' + esc(row.con_id || "") + '"'
      + ' data-side="' + esc(row.side) + '"'
      + ' data-qty="' + esc(row.qty) + '"'
      + ' data-type="' + esc(otype || "LMT") + '"'
      + ' data-price="' + esc(row.limit_price) + '"'
      + ' data-stop-price="' + esc(stopPx) + '"'
      + ' data-tif="' + esc(row.tif || "") + '"' + (row.outside_rth ? ' data-outside-rth="1"' : "")
      + ' data-notional="' + esc(row.notional_usd) + '"'
      + ' data-order-id="' + esc(row.ib_order_id || "") + '"'
      + ' data-perm-id="' + esc(row.perm_id || row.ib_order_id || "") + '"'
      + ' data-children="' + esc((row.child_order_ids || []).join("、")) + '"';
    var fallbackAct = !!(row.can_act && !row.manual && row.draft_id);
    var nonAmendable = otype === "MKT" || otype === "MOC" || otype === "MIT" || otype === "TRAIL" || otype === "TRAIL LIMIT";
    var isChildLeg = Number(row.parent_id || 0) > 0 || !!row.oca_group;
    var directCancelable = !row.draft_id && (
      (row.manual && row.client_id != null && row.client_id !== "" && Number(row.client_id) === 0 && Number(row.perm_id || 0) > 0)
      || (!row.manual && (Number(row.perm_id || 0) > 0 || Number(row.ib_order_id || 0) > 0))
    );
    var directAmendable = !row.draft_id && row.manual && row.client_id != null && row.client_id !== "" && Number(row.client_id) === 0 && Number(row.perm_id || 0) > 0 && ["LMT", "STP LMT", "STP", "LIT", "MIT", "LOC"].indexOf(otype) >= 0;
    var canCancel = (allowed ? !!allowed.can_cancel : fallbackAct) || directCancelable;
    var canAmend = (allowed ? !!allowed.can_amend : (fallbackAct && !nonAmendable && (row.draft_state !== "FILLED" || (isChildLeg && Number(row.ib_order_id || 0) > 0)))) || directAmendable;
    var cancelBtn = canCancel
      ? '<button type="button" class="b-btn danger"' + common + (directCancelable ? ' data-manual="1"' : "") + ' data-action="cancel">' + esc(gT("order_lifecycle.action_cancel", "撤单")) + "</button>"
      : (allowed && allowed.cancel_reason ? '<button type="button" class="b-btn" disabled title="' + esc(allowed.cancel_reason) + '">撤单</button>' : "");
    var amendBtn = canAmend
      ? '<button type="button" class="b-btn"' + common + (directAmendable ? ' data-manual="1"' : "") + ' data-action="amend">' + esc(gT("order_lifecycle.action_amend", "改价")) + "</button>"
      : (allowed && allowed.amend_reason && Number(row.ib_order_id || 0) > 0 ? '<button type="button" class="b-btn" disabled title="' + esc(allowed.amend_reason) + '">改价</button>' : "");
    return '<div class="draft-row-actions">' + histBtn + cancelBtn + amendBtn + "</div>";
  }

  function posTableState() {
    var engine = dt();
    if (!engine) return { order: [], hidden: [], widths: {}, preset: "standard", trunc_int: true, group_by: "flat", hide_locked: true };
    return engine.getState("positions", POS_SCHEMA);
  }

  function ordTableState() {
    var engine = dt();
    if (!engine) return { order: [], hidden: [], widths: {}, preset: "standard", trunc_int: false, group_by: "flat" };
    return engine.getState("orders", ORD_SCHEMA);
  }

  function fmtQtyCell(val, truncInt) {
    var engine = dt();
    if (engine) return engine.fmtQty(val, truncInt).html;
    return esc(qtyText(val));
  }

  function fmtMoneyCell(val, truncInt, isSigned, opts) {
    var engine = dt();
    if (engine) return engine.fmtMoney(val, truncInt, isSigned, opts).html;
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.fmtTruncMoneyHtml) {
      return window.DeskCore.fmtTruncMoneyHtml(val, Object.assign({ trunc: !!truncInt, signed: !!isSigned }, opts || {}));
    }
    return esc(isSigned ? signed(val) : money(val));
  }

  function isSymbolFollowed(sym) {
    var dp = typeof window !== "undefined" ? window.DeskPanel : null;
    if (!sym || !dp) return false;
    return dp.isFollowed ? !!dp.isFollowed(sym) : (dp.isWatched ? !!dp.isWatched(sym) : false);
  }

  function starHtml(sym) {
    if (!sym) return "";
    var on = isSymbolFollowed(sym);
    return '<button type="button" class="row-star' + (on ? " on" : "") + '" data-bstar="' + esc(sym) + '" title="' + (on ? "取消关注" : "加入关注") + '" aria-label="' + (on ? "取消关注" : "加入关注") + '">' + (on ? "★" : "☆") + "</button>";
  }

  function logoOf(row) {
    if (!row || row.is_total) return "";
    if (window.DeskPanel && DeskPanel.logoHtml) return DeskPanel.logoHtml(row);
    return "";
  }

  function positionCatalog(quoteFor, truncInt) {
    function quoteOf(row) {
      if (!row || row.is_total || row._isGroup || isOption(row)) return null;
      if (quoteFor) return quoteFor(row) || null;
      var sym = cleanSymbol(row.symbol);
      if (!sym) return null;
      var engine = dt();
      return (engine && engine.getQuote ? engine.getQuote(sym) : null) || live[sym] || null;
    }
    function lastShown(row) {
      if (!row || row.is_total || row._isGroup) return null;
      var quote = quoteOf(row);
      if (!isOption(row)) {
        return quote && quote.last != null && quote.last !== "" ? quote.last : null;
      }
      return row.market_price;
    }
    function lastCellText(row) {
      if (!row || row.is_total || row._isGroup) return MISSING;
      if (isOption(row)) return priceText(row.market_price);
      var q = quoteOf(row);
      var engine = dt();
      if (engine && engine.cells && engine.cells.fmtPriceWithSession) {
        return engine.cells.fmtPriceWithSession(q, null);
      }
      if (q && q.last != null && q.last !== "" && !isNaN(Number(q.last))) {
        var tag = !q.stale && q.label && q.label !== "盘中" ? " " + q.label : "";
        return priceText(q.last) + tag;
      }
      return MISSING;
    }
    function lastTone(row) {
      return moveClass(quoteOf(row));
    }
    function sharedCell(row, key) {
      if (!row || row.is_total || row._isGroup || isOption(row)) return { text: MISSING, cls: "", sortVal: null };
      var sym = cleanSymbol(row.symbol);
      var engine = dt();
      if (engine && engine.cells && engine.cells.sharedMarketCell) {
        return engine.cells.sharedMarketCell(sym, key, engine.getMetric ? engine.getMetric(sym) : null, quoteOf(row));
      }
      return { text: MISSING, cls: "", sortVal: null };
    }
    function makeSharedCol(k, t, w, opts) {
      opts = opts || {};
      return {
        k: k, t: t, group: "共享行情与波动", w: w, defaultHidden: true, absSort: opts.absSort ? 1 : 0,
        sort: function (row) { return sharedCell(row, k).sortVal; },
        csv: function (row) { var c = sharedCell(row, k); return c.text === MISSING ? "" : c.text; },
        html: function (row) { var c = sharedCell(row, k); return c.cls ? '<span class="num ' + c.cls + '">' + esc(c.text) + "</span>" : esc(c.text); }
      };
    }
    function moveShown(row, key) { var quote = quoteOf(row); return (!quote || quote[key] == null || quote[key] === "") ? null : quote[key]; }
    function toneSpan(value, innerHtml) { var cls = tone(value); return '<span class="num' + (cls ? " " + cls : "") + '">' + innerHtml + "</span>"; }
    function rangeText(row) {
      if (!row || row.is_total || row._isGroup) return MISSING;
      var q = quoteOf(row), lo = q && q.low != null && q.low !== "" ? q.low : row.day_range_low, hi = q && q.high != null && q.high !== "" ? q.high : row.day_range_high;
      return (lo == null || hi == null || !isFinite(Number(lo)) || !isFinite(Number(hi))) ? MISSING : (Number(lo).toFixed(2) + " – " + Number(hi).toFixed(2));
    }
    var PROT_LABELS = { over_covered: "超额挂单", full: "全保护", sl_only: "仅止损", tp_only: "仅止盈", partial: "部分保护", none: "未保护", unknown: "未知" };
    function protectHtml(row) {
      var pr = (!row || row.is_total || row._isGroup) ? null : row.protection;
      if (!pr || !pr.status) return MISSING;
      var st = String(pr.status), txt = PROT_LABELS[st] || st;
      var tip = st === "unknown" ? "IB 离线，保护状态未知" : (st === "over_covered" ? "在途平仓挂单超额 " + qtyText(pr.over_covered_qty) + "，请前往订单页清理" : "止盈覆盖 " + qtyText(pr.tp_covered_qty) + " / 止损覆盖 " + qtyText(pr.sl_covered_qty) + " / 剩余可平 " + qtyText(pr.available_close_qty));
      if (st === "unknown") return '<span class="prot-badge prot-unk" title="' + esc(tip) + '">' + esc(txt) + "</span>";
      if (st === "over_covered") return '<a class="prot-badge prot-over" href="#orders" title="' + esc(tip) + '">' + esc(txt) + "</a>";
      var clsMap = { full: "prot-full", sl_only: "prot-warn", tp_only: "prot-warn", partial: "prot-warn", none: "prot-none" };
      return '<button type="button" class="prot-badge ' + (clsMap[st] || "prot-none") + '" data-book-act="oca" title="' + esc(tip) + '">' + esc(txt) + "</button>";
    }
    function protectRank(row) {
      if (!row || row.is_total || row._isGroup || !row.protection) return 99;
      var map = { over_covered: 0, none: 1, partial: 2, tp_only: 3, sl_only: 4, full: 5, unknown: 6 };
      return map[row.protection.status] != null ? map[row.protection.status] : 9;
    }
    function protectCsv(row) { return (!row || row.is_total || row._isGroup || !row.protection) ? "" : (PROT_LABELS[row.protection.status] || String(row.protection.status || "")); }
    function greekCol(k, t) {
      return { k: k, t: t, group: "期权与衍生品", w: 82, defaultHidden: true, sort: function (r) { return isOption(r) && r[k] != null ? Number(r[k]) : null; }, html: function (r) { return isOption(r) ? esc(greekText(r[k])) : MISSING; } };
    }
    return [
      { k: "no", t: "编号", group: "核心持仓", l: 1, pin: 1, stk: 1, w: 76, sort: function (r) { return dt().rowNum(r.no); }, csv: function (r) { return r.no || ""; }, html: function (r) { return esc(r.no || ""); } },
      { k: "symbol", t: "代码", group: "核心持仓", l: 1, w: 112, sort: function (r) { return r.symbol || ""; }, csv: function (r) { return r.symbol || ""; },
        html: function (row) {
          if (row.is_total) return "合计";
          if (row._isGroup) return '<button type="button" class="grp-tgl" data-grp-tgl="' + esc(row.symbol) + '">' + (collapsedGroups[row.symbol] ? "▸" : "▾") + '</button><span class="sym-tx">' + esc(row.symbol) + '</span><span class="grp-cnt">' + row._count + "</span>";
          var sym = cleanSymbol(row.symbol);
          return '<span class="sym-cell"><a class="stock-link" href="#stock/' + esc(sym || row.symbol || "") + '">' + esc(row.symbol || MISSING) + "</a>" + (isOption(row) ? '<span class="opt-tag">OPT</span>' : "") + "</span>";
        }
      },
      { k: "name", t: "名称", group: "核心持仓", l: 1, w: 128, sort: function (r) { return r.is_total ? "" : optionName(r); }, csv: function (r) { return r.is_total ? "" : optionName(r); },
        html: function (row) {
          if (row.is_total) return "";
          var shortFn = window.DeskCore && DeskCore.shortName ? DeskCore.shortName : function (s) { return s; };
          if (row._isGroup) { var gFull = row.display_name || row.symbol || ""; return '<span class="nmc" title="' + esc(gFull) + '">' + logoOf(row) + '<span class="t">' + esc(shortFn(gFull, row.symbol) || row.symbol) + "</span></span>"; }
          var fullNm = optionName(row) || MISSING, shownNm = isOption(row) ? fullNm : (shortFn(fullNm, row.symbol) || fullNm);
          return '<span class="nmc" title="' + esc(fullNm) + '">' + (isOption(row) ? "" : logoOf(row)) + '<span class="t">' + esc(shownNm) + "</span></span>";
        }
      },
      { k: "secType", t: "类型", group: "核心持仓", l: 1, w: 72, defaultHidden: true, sort: function (r) { return r.is_total || r._isGroup ? "" : (isOption(r) ? "期权" : "正股"); }, html: function (r) { return r.is_total ? "" : (r._isGroup ? "组合" : (isOption(r) ? "期权" : "正股")); } },
      { k: "qty", t: "持仓", group: "核心持仓", w: 88, absSort: 1, sort: function (r) { return Number(r.qty); }, csv: function (r) { return r.qty == null ? "" : qtyText(r.qty); }, html: function (r) { return r._isGroup ? MISSING : (r.is_total ? fmtQtyCell(r.qty, false) : toneSpan(r.qty, fmtQtyCell(r.qty, false))); } },
      { k: "avg", t: "均价", group: "核心持仓", w: 94, sort: avgValue, csv: function (r) { var v = avgValue(r); return v == null ? "" : v.toFixed(2); }, html: function (r) { return r.is_total || r._isGroup ? MISSING : esc(money(avgValue(r))); } },
      { k: "cost", t: "总成本", group: "核心持仓", w: 108, defaultHidden: true, sort: costOf, csv: function (r) { var v = costOf(r); return v == null ? "" : v.toFixed(2); }, html: function (r) { return fmtMoneyCell(costOf(r), truncInt, false); } },
      { k: "last", t: "最新价", group: "核心持仓", w: 124, sort: function (r) { var v = lastShown(r); return v == null ? null : Number(v); }, csv: function (r) { var v = lastShown(r); return v == null ? "" : priceText(v); },
        html: function (row) {
          var q = quoteOf(row), tip = (!isOption(row) && dt() && dt().cells && dt().cells.quotePriceTip) ? dt().cells.quotePriceTip(q) : "";
          return '<span class="num ' + lastTone(row) + '"' + (tip ? ' data-tip="' + esc(tip) + '"' : "") + ">" + esc(lastCellText(row)) + "</span>";
        }
      },
      { k: "chg", t: "涨跌额", group: "盈亏表现", w: 90, absSort: 1, sort: function (r) { var v = moveShown(r, "chg"); return v == null ? null : Number(v); }, csv: function (r) { var v = moveShown(r, "chg"); return v == null ? "" : chgText(v); }, html: function (r) { return '<span class="num ' + moveClass(quoteOf(r)) + '">' + esc(chgText(moveShown(r, "chg"))) + "</span>"; } },
      { k: "pct", t: "涨跌幅", group: "盈亏表现", w: 92, absSort: 1, sort: function (r) { var v = moveShown(r, "pct"); return v == null ? null : Number(v); }, csv: function (r) { var v = moveShown(r, "pct"); return v == null ? "" : pctPointsText(v); }, html: function (r) { return '<span class="num ' + moveClass(quoteOf(r)) + '">' + esc(pctPointsText(moveShown(r, "pct"))) + "</span>"; } },
      { k: "mv", t: "市值", group: "核心持仓", w: 112, absSort: 1, sort: function (r) { return r.market_value == null ? null : Number(r.market_value); }, csv: function (r) { return r.market_value == null ? "" : Number(r.market_value).toFixed(2); }, html: function (r) { return fmtMoneyCell(r.market_value, truncInt, false); } },
      { k: "pnl", t: "未实现盈亏", group: "盈亏表现", w: 118, absSort: 1, sort: function (r) { return r.unrealized_pnl == null ? null : Number(r.unrealized_pnl); }, csv: function (r) { return r.unrealized_pnl == null ? "" : Number(r.unrealized_pnl).toFixed(2); }, html: function (r) { return fmtMoneyCell(r.unrealized_pnl, truncInt, true, { cls: "num", autoTone: true }); } },
      { k: "pnlPct", t: "盈亏%", group: "盈亏表现", w: 94, absSort: 1, sort: function (r) { return r.unrealized_pnl_pct == null ? null : Number(r.unrealized_pnl_pct); }, csv: function (r) { return r.unrealized_pnl_pct == null ? "" : pct(r.unrealized_pnl_pct); }, html: function (r) { return toneSpan(r.unrealized_pnl_pct, esc(pct(r.unrealized_pnl_pct))); } },
      { k: "day", t: "当日盈亏", group: "盈亏表现", w: 112, absSort: 1, sort: function (r) { return r.daily_pnl == null ? null : Number(r.daily_pnl); }, csv: function (r) { return r.daily_pnl == null ? "" : Number(r.daily_pnl).toFixed(2); },
        html: function (row) {
          var extra = row && row.is_total ? " · 当前在仓标的当日盈亏合计（账户顶部当日盈亏另含已平仓盈亏）" : ((row && row.daily_pnl_stale && row.stale_hint) ? " · " + String(row.stale_hint) : "");
          return fmtMoneyCell(row.daily_pnl, truncInt, true, { cls: "num", autoTone: true, tipSuffix: extra, alwaysTip: !!((row && row.is_total) || (row && row.daily_pnl_stale && row.stale_hint)) });
        }
      },
      { k: "weight", t: "占净值", group: "核心持仓", w: 118, sort: function (r) { return r.weight_pct == null ? null : Number(r.weight_pct); }, csv: function (r) { return r.weight_pct == null ? "" : pct(r.weight_pct); }, html: function (r) { var engine = dt(); return (engine && !r.is_total) ? engine.fmtWeightBar(r.weight_pct) : esc(pct(r.weight_pct)); } },
      (window.DeskMargin && DeskMargin.colDef ? DeskMargin.colDef({ isOption: isOption, cleanSymbol: cleanSymbol }) : { k: "marginPct", t: "保证金", group: "风控与波动", w: 108, sort: function () { return null; }, csv: function () { return ""; }, html: function () { return MISSING; } }),
      { k: "protect", t: "保护", group: "风控与波动", l: 1, w: 108, sort: protectRank, csv: protectCsv, html: protectHtml },
      { k: "dayRange", t: "今日范围", group: "风控与波动", w: 136, defaultHidden: true, sort: function (r) { var q = quoteOf(r); return q && q.high != null ? Number(q.high) : (r.day_range_high != null ? Number(r.day_range_high) : null); }, csv: rangeText, html: function (r) { return '<span class="num">' + esc(rangeText(r)) + "</span>"; } },
      { k: "portDelta", t: "组合 Delta", group: "风控与波动", w: 102, defaultHidden: true, absSort: 1, sort: portDeltaOf, csv: function (r) { var v = portDeltaOf(r); return v == null ? "" : v.toFixed(2); }, html: function (r) { var v = portDeltaOf(r); return v == null ? MISSING : esc(v.toLocaleString("en-US", { maximumFractionDigits: 2 })); } },
      { k: "currency", t: "币种", group: "风控与波动", l: 1, w: 68, defaultHidden: true, sort: function (r) { return r.is_total ? "" : (r.currency || "USD"); }, html: function (r) { return r.is_total ? "" : esc(r.currency || "USD"); } },
      { k: "dte", t: gT("position.dte", "DTE"), group: "期权与衍生品", w: 96, defaultHidden: true, sort: function (r) { return isOption(r) && r.days_to_expiry != null ? Number(r.days_to_expiry) : null; }, csv: function (r) { return isOption(r) && r.days_to_expiry != null ? String(r.days_to_expiry) : ""; },
        html: function (row) { if (!isOption(row) || row.days_to_expiry == null) return MISSING; var n = Number(row.days_to_expiry); return '<span class="num' + (isFinite(n) && n <= 7 ? " down" : "") + '">' + esc(String(n)) + "d</span>"; }
      },
      { k: "contract", t: "合约", group: "期权与衍生品", l: 1, w: 126, defaultHidden: true, sort: contractText, html: function (r) { return esc(contractText(r)); } },
      greekCol("delta", "Delta"), greekCol("gamma", "Gamma"), greekCol("theta", "Theta"), greekCol("vega", "Vega"),
      { k: "mult", t: "乘数", group: "期权与衍生品", w: 70, defaultHidden: true, sort: function (r) { return isOption(r) && r.multiplier != null ? Number(r.multiplier) : null; }, html: function (r) { return isOption(r) && r.multiplier != null ? esc(String(r.multiplier)) : MISSING; } }
    ].concat(wb() && wb().buildPositionSharedCols ? wb().buildPositionSharedCols({ quoteOf: quoteOf, isOption: isOption }) : [
      makeSharedCol("vol", "成交量", 100, { absSort: 1 }), makeSharedCol("turn", "换手率", 96), makeSharedCol("vr", "量比", 84),
      makeSharedCol("open", "今开", 96), makeSharedCol("prev", "昨收", 96), makeSharedCol("pre", "盘前价", 96),
      makeSharedCol("prePct", "盘前涨跌幅", 112, { absSort: 1 }), makeSharedCol("post", "盘后价", 96), makeSharedCol("postPct", "盘后涨跌幅", 112, { absSort: 1 }),
      makeSharedCol("night", "夜盘价", 96), makeSharedCol("nightPct", "夜盘涨跌幅", 112, { absSort: 1 }), makeSharedCol("cap", "总市值", 112, { absSort: 1 }),
      makeSharedCol("pe", "市盈率 TTM", 110), makeSharedCol("iv", "期权IV", 88), makeSharedCol("iv_rank", "IV Rank", 88), makeSharedCol("adr20", "20日ADR%", 96)
    ]);
  }

  function rowKeyOf(row) {
    if (!row || row.is_total) return "";
    var sym = cleanSymbol(row.symbol);
    if (row._isGroup) return "GRP|" + (sym || row.symbol || "");
    if (row.exec_id) return "EXEC|" + String(row.exec_id);
    if (row.ib_order_id != null || row.perm_id != null || row.draft_id) {
      return "ORD|" + (row.perm_id || "") + "|" + (row.ib_order_id || "") + "|" + (row.draft_id || "") + "|" + sym;
    }
    if (!sym) return "";
    if (isOption(row)) {
      var exp = String(row.expiry || "").replace(/-/g, "");
      var st = (window.DeskCore && DeskCore.canonicalOptStrike)
        ? DeskCore.canonicalOptStrike(row.strike)
        : (row.strike != null && row.strike !== "" && isFinite(Number(row.strike)) ? String(Number(row.strike)) : "");
      var rt = String(row.right || "").toUpperCase().slice(0, 1);
      return "OPT|" + sym + "|" + exp + "|" + st + "|" + rt;
    }
    return "STK|" + sym;
  }

  var POS_STANDARD_COLS = ["no", "symbol", "name", "qty", "avg", "last", "chg", "pct", "mv", "pnl", "pnlPct", "day", "weight", "protect"];
  var POS_SCHEMA = {
    columns: positionCatalog(null, false).map(function (c) {
      return { k: c.k, t: c.t, group: c.group, l: c.l, stk: c.stk, pin: c.pin, w: c.w, defaultHidden: c.defaultHidden, absSort: c.absSort };
    }),
    presets: [
      { id: "standard", label: "标准看盘", columns: POS_STANDARD_COLS },
      { id: "technical", label: "技术分析", columns: ["no", "symbol", "name", "qty", "last", "day", "tech_rating", "tech_regime", "rsi14", "boll_pb", "boll_bw_rank", "pnl", "protect"] },
      { id: "risk", label: "风控全景", columns: ["no", "symbol", "name", "secType", "qty", "avg", "cost", "last", "mv", "pnl", "pnlPct", "day", "weight", "protect", "dayRange", "portDelta", "dte", "currency"] },
      { id: "options", label: "期权 Greeks", columns: ["no", "symbol", "name", "contract", "dte", "qty", "avg", "last", "mv", "pnl", "day", "delta", "gamma", "theta", "vega", "mult"] }
    ],
    switches: [
      { key: "trunc_int", attr: "data-dt-trunc", label: gT("position.trunc_int", "总额取整"), checked: function (st) { return !!st.trunc_int; }, patch: function (on) { return { trunc_int: on, trunc_v: 2 }; } },
      { key: "group_by", attr: "data-dt-group", label: gT("position.group_by", "合并同一标的"), checked: function (st) { return st.group_by === "underlying"; }, patch: function (on) { return { group_by: on ? "underlying" : "flat" }; } },
      { key: "hide_locked", attr: "data-dt-locked", label: gT("position.hide_locked", "隐藏未解禁"), checked: function (st) { return st.hide_locked !== false; }, patch: function (on) { return { hide_locked: on }; } }
    ]
  };

  function orderCatalog() {
    return [
      { k: "no", t: "编号", group: "订单信息", l: 1, pin: 1, stk: 1, w: 98, sort: function (r) { return dt().rowNum(r.no); }, csv: function (r) { return r.no || ""; }, html: function (r) {
        return (r._isMain ? '<button type="button" class="grp-tgl" data-ord-tgl="' + esc(r._key) + '" aria-label="附加单">' + (openOrders[r._key] ? "▾" : "▸") + "</button>" : "") + esc(r.no || "");
      } },
      { k: "id", t: "单号", group: "订单信息", pin: 1, w: 84, sort: function (row) { return Number(row.ib_order_id) || 0; }, html: function (row) { return esc(row.ib_order_id); } },
      { k: "symbol", t: "代码", group: "订单信息", l: 1, pin: 1, stk: 2, w: 112, sort: function (row) { return row.symbol || ""; }, html: function (row) { return esc(row.symbol || MISSING); } },
      { k: "contract", t: "合约", group: "订单信息", l: 1, w: 150, sort: function (row) { return row.contract_label || row.local_symbol || row.symbol || ""; }, html: function (row) { return esc(row.contract_label || row.local_symbol || (isOption(row) ? contractText(row) : row.symbol) || MISSING); } },
      { k: "side", t: "方向", group: "订单信息", l: 1, w: 68, sort: function (row) { return row.side || ""; }, html: function (row) { return esc(sideText(row.side)); } },
      { k: "otype", t: "类型", group: "执行与价格", l: 1, w: 108, sort: function (row) { return row.order_type || ""; }, html: function (row) { return esc(orderRole(row) || (row.order_type ? typeText(row.order_type) : MISSING)); } },
      { k: "qty", t: "数量", group: "执行与价格", w: 84, sort: function (row) { return Number(row.qty) || 0; }, html: function (row) { return esc(qtyText(row.qty)); } },
      { k: "filled", t: "已成", group: "执行与价格", w: 84, sort: function (row) { return Number(row.filled) || 0; }, html: function (row) { return esc(qtyText(row.filled)); } },
      { k: "avg_px", t: "成交均价", group: "执行与价格", w: 94, sort: function (row) { return Number(row.avg_fill_price) || 0; }, html: function (row) { return Number(row.avg_fill_price) > 0 ? esc(money(row.avg_fill_price)) : MISSING; } },
      { k: "limit", t: "委托价", group: "执行与价格", w: 118, sort: function (row) { return Number(row.limit_price) || 0; }, html: function (row) {
        if (row.order_type === "MKT" || row.order_type === "MOC") return esc(typeText(row.order_type));
        var stp = row.stop_price != null && Number(row.stop_price) > 0 ? "触发 " + money(row.stop_price) + " / " : "";
        return esc(stp + money(row.limit_price));
      } },
      { k: "attached", t: "止盈止损", group: "执行与价格", l: 1, w: 216, html: function (row) {
        return (row._kids || []).map(function (kid) {
          var role = orderRole(kid);
          return role === "止盈" || role === "止损" ? role + " " + esc(money(Number(kid.stop_price) > 0 ? kid.stop_price : kid.limit_price)) : "";
        }).filter(Boolean).join(" · ");
      } },
      { k: "tif", t: "有效期", group: "执行与价格", l: 1, w: 112, sort: function (row) { return (row.tif || "") + (row.outside_rth ? "_1" : "_0"); }, html: function (row) { return esc(ordHelper() && ordHelper().formatOrderTifSession ? ordHelper().formatOrderTifSession(row) : ((row.tif || MISSING) + (row.outside_rth ? " · 盘外" : ""))); } },
      { k: "cond", t: "条件/附属", group: "执行与价格", l: 1, w: 140, sort: function (row) { return row.conditions_summary || ""; }, html: function (row) {
        var bits = [];
        if (row.conditions_summary) bits.push(row.conditions_summary);
        if (row.oca_group) bits.push("OCA " + row.oca_group);
        if (Number(row.parent_id || 0) > 0) bits.push("子腿 #" + row.parent_id);
        var txt = bits.join(" · ");
        return txt ? '<span class="ord-cond" title="' + esc(txt) + '">' + esc(txt) + "</span>" : MISSING;
      } },
      { k: "status", t: "状态", group: "状态与操作", l: 1, w: 116, sort: function (row) { return row.status || ""; }, html: statusCellHtml },
      { k: "note", t: "挂起/说明", group: "状态与操作", l: 1, w: 148, sort: function (row) { return row.reject_reason || row.why_held || ""; }, html: function (row) {
        var txt = row.reject_reason || row.why_held || "";
        return txt ? '<span class="ord-note" title="' + esc(txt) + '">' + esc(txt) + "</span>" : MISSING;
      } },
      { k: "amend", t: "改单", group: "状态与操作", w: 68, sort: function (row) { return Number(row.amend_count) || 0; }, html: function (row) { return ordHelper() && ordHelper().amendCellHtml ? ordHelper().amendCellHtml(row) : (Number(row.amend_count || 0) > 0 ? '<span class="ord-amends num">改 ' + esc(row.amend_count) + "</span>" : "0"); } },
      { k: "updated", t: "更新时间", group: "状态与操作", w: 118, sort: function (row) { return row.updated_at || ""; }, html: function (row) {
        if (ordHelper() && ordHelper().fmtTimeShort) {
          return esc(ordHelper().fmtTimeShort(row.updated_at));
        }
        var s = String(row.updated_at || "").trim();
        var m = s.match(/^(\d{4})(\d{2})(\d{2})\s+(\d{2}:\d{2}:\d{2})/);
        if (m) return esc(m[2] + "-" + m[3] + " " + m[4]);
        var t = s.indexOf("T") >= 0 ? s.slice(5, s.indexOf("T")) + " " + s.slice(s.indexOf("T") + 1, s.indexOf("T") + 9) : s.slice(0, 19);
        return esc(t || MISSING);
      } },
      { k: "source", t: "来源", group: "状态与操作", l: 1, w: 100, sort: function (row) { return row.source_zh || ""; }, html: function (row) { return esc(row.source_zh || MISSING); } },
      { k: "act", t: "操作", group: "状态与操作", l: 1, w: 232, sort: function () { return ""; }, html: orderActions }
    ];
  }

  var ORD_SCHEMA = {
    columns: orderCatalog().map(function (c) {
      return { k: c.k, t: c.t, group: c.group, l: c.l, stk: c.stk, pin: c.pin, w: c.w };
    }),
    presets: [
      { id: "standard", label: "精简默认", columns: ["no", "id", "symbol", "contract", "side", "otype", "qty", "limit", "attached", "tif", "status", "amend", "act"] },
      { id: "detail", label: "执行全貌", columns: ["no", "id", "symbol", "contract", "side", "otype", "qty", "filled", "avg_px", "limit", "attached", "tif", "cond", "status", "note", "updated", "act"] },
      { id: "compact", label: "极简视图", columns: ["no", "id", "symbol", "side", "qty", "limit", "attached", "tif", "status", "act"] }
    ]
  };

  function schemaFor(id) {
    if (id === "positions") return POS_SCHEMA;
    if (id === "orders") return ORD_SCHEMA;
    return (ordHelper() && ordHelper().MODE_SCHEMAS && ordHelper().MODE_SCHEMAS[id]) || null;
  }

  /* 当前这张表的配置名：挂单、历史归档、成交明细各存各的列 */
  function tableId() {
    return openId === "orders" && ordMode !== "active" ? "order_" + ordMode : openId;
  }

  function tableStateFor(id) {
    if (id === "positions") return posTableState();
    if (id === "orders") return ordTableState();
    return null;
  }

  if (dt()) {
    dt().register("positions", POS_SCHEMA);
    dt().register("orders", ORD_SCHEMA);
    dt().subscribe("positions", function () { if (openId === "positions") { renderOverview(); renderTabs(); renderHead(); renderBody({ forceReorder: true }); syncLines(); } });
    ["orders", "order_archive", "order_fills"].forEach(function (id) {
      dt().subscribe(id, function () { if (tableId() === id) { renderHead(); renderBody({ forceReorder: true }); } });
    });
  }

  function allCatalogColumns() {
    if (openId === "orders") return orderCatalog();
    return positionCatalog(null, !!(posTableState().trunc_int));
  }

  function columns() {
    var engine = dt();
    var allCols = allCatalogColumns();
    if (openId === "orders") return engine ? engine.visibleColumns(allCols, ordTableState()) : allCols;
    if (engine) return engine.visibleColumns(allCols, posTableState());
    return allCols.filter(function (c) { return POS_STANDARD_COLS.indexOf(c.k) >= 0; });
  }

  function holdingsHtml(rows, quoteFor) {
    var list = (rows || []).filter(function (row) { return row && !row.is_total; });
    if (!list.length) return "";
    var allPos = positionCatalog(quoteFor || null, true);
    var cols = allPos.filter(function (c) { return POS_STANDARD_COLS.indexOf(c.k) >= 0; });
    var body = list.map(function (row) {
      var rk = rowKeyOf(row);
      var sym = cleanSymbol(row.symbol);
      return '<tr data-symbol="' + esc(sym) + '" data-row-key="' + esc(rk) + '">' + cols.map(function (col) {
        return "<td" + (col.l ? ' class="l"' : "") + ">" + col.html(row) + "</td>";
      }).join("") + "</tr>";
    }).join("");
    var total = positionTotal(list);
    body += '<tr class="tot">' + cols.map(function (col) {
      return "<td" + (col.l ? ' class="l"' : "") + ">" + col.html(total) + "</td>";
    }).join("") + "</tr>";
    return '<table class="qt"><thead><tr>' + cols.map(function (col) {
      return "<th" + (col.l ? ' class="l"' : "") + ">" + esc(col.t) + "</th>";
    }).join("") + "</tr></thead><tbody>" + body + "</tbody></table>";
  }

  function cmpPosTie(a, b) {
    var ka = rowKeyOf(a);
    var kb = rowKeyOf(b);
    return ka < kb ? -1 : (ka > kb ? 1 : 0);
  }

  function applyPosManualOrder(rows) {
    if (!posRowOrder.length) return rows.slice();
    var rank = {};
    posRowOrder.forEach(function (k, idx) { rank[canonicalRowKey(k)] = idx; });
    return rows.slice().sort(function (a, b) {
      var ka = rowKeyOf(a), kb = rowKeyOf(b);
      var ha = Object.prototype.hasOwnProperty.call(rank, ka), hb = Object.prototype.hasOwnProperty.call(rank, kb);
      if (ha && hb) return rank[ka] - rank[kb];
      if (ha !== hb) return ha ? -1 : 1;
      var ma = a.market_value == null ? -1e18 : Number(a.market_value), mb = b.market_value == null ? -1e18 : Number(b.market_value);
      return ma !== mb ? mb - ma : cmpPosTie(a, b);
    });
  }

  function moveKeyForPosRow(row) {
    if (!row || row.is_total) return "";
    return row._isGroup ? (cleanSymbol(row.symbol) ? "GRP|" + cleanSymbol(row.symbol) : "") : rowKeyOf(row);
  }

  function movePositionRow(mvKey, delta) {
    if (!mvKey || (delta !== -1 && delta !== 1)) return;
    var curRows = sorted(filtered(source()));
    if (curRows.length < 2) return;
    var nextKeys = [];
    if (mvKey.indexOf("GRP|") === 0) {
      var targetSym = mvKey.slice(4);
      var symOrder = [];
      var bySymKeys = {};
      curRows.forEach(function (r) {
        var s = cleanSymbol(r.symbol) || String(r.symbol || "");
        if (!bySymKeys[s]) { bySymKeys[s] = []; symOrder.push(s); }
        bySymKeys[s].push(rowKeyOf(r));
      });
      var gIdx = symOrder.indexOf(targetSym);
      var gNext = gIdx + delta;
      if (gIdx < 0 || gNext < 0 || gNext >= symOrder.length) return;
      symOrder.splice(gIdx, 1);
      symOrder.splice(gNext, 0, targetSym);
      symOrder.forEach(function (s) {
        (bySymKeys[s] || []).forEach(function (k) { if (k && nextKeys.indexOf(k) < 0) nextKeys.push(k); });
      });
    } else {
      var keys = curRows.map(function (r) { return rowKeyOf(r); }).filter(Boolean);
      var idx = keys.indexOf(mvKey);
      var nextIdx = idx + delta;
      if (idx < 0 || nextIdx < 0 || nextIdx >= keys.length) return;
      keys.splice(idx, 1);
      keys.splice(nextIdx, 0, mvKey);
      nextKeys = keys;
    }
    positions().forEach(function (r) {
      var k = rowKeyOf(r);
      if (k && nextKeys.indexOf(k) < 0) nextKeys.push(k);
    });
    posRowOrder = nextKeys;
    sortState.positions = { key: "", dir: 0, mode: "val" };
    try { localStorage.setItem("desk.posRowOrder", JSON.stringify(posRowOrder)); } catch (err) {}
    renderHead();
    renderBody();
  }

  function sorted(rows, opts) {
    var st = sortState[openId] || { key: "", dir: 0, mode: "val" }, col = null;
    allCatalogColumns().forEach(function (item) { if (item.k === st.key) col = item; });
    var hovering = !(opts && opts.forceReorder) && openId === "positions" && lastRowKeys.length
      && window.DeskCore && DeskCore.isTableHovering && DeskCore.isTableHovering($("books-tb"));
    if (hovering && col && st.dir) {
      hoverSortDeferred = true;
      var rank = {};
      lastRowKeys.forEach(function (k, idx) { rank[k] = idx; });
      return rows.slice().sort(function (a, b) {
        var ra = Object.prototype.hasOwnProperty.call(rank, rowKeyOf(a)) ? rank[rowKeyOf(a)] : 1e9;
        var rb = Object.prototype.hasOwnProperty.call(rank, rowKeyOf(b)) ? rank[rowKeyOf(b)] : 1e9;
        return ra !== rb ? ra - rb : cmpPosTie(a, b);
      });
    }
    hoverSortDeferred = false;
    if (!col || !st.dir) return openId === "positions" ? applyPosManualOrder(rows) : rows.slice();
    var engine = dt();
    if (engine) return engine.sortRows(rows, col, st, rowKeyOf);
    var dir = st.dir;
    return rows.slice().sort(function (a, b) {
      var av = col.sort(a), bv = col.sort(b);
      var cmp = (typeof av === "number" && typeof bv === "number") ? (av - bv) * dir : String(av).localeCompare(String(bv)) * dir;
      return cmp !== 0 ? cmp : cmpPosTie(a, b);
    });
  }

  /* 附加单收在主单下面，和盈透一样；主单成交后剩下的附加单仍挨在一起 */
  function orderKey(row, id) { return (row.client_id != null ? row.client_id : "") + "|" + id; }
  function orderRole(row) {
    if (!(Number(row.parent_id) > 0)) return "";
    var type = String(row.order_type || "").toUpperCase(), ref = String(row.order_ref || "");
    if (/-clock$/.test(ref)) return "到点平仓";
    if (row.leg_role === "take_profit") return "止盈";
    if (row.leg_role === "stop_loss" || /^(STP|TRAIL)/.test(type)) return "止损";
    return type === "LMT" ? "止盈" : "";
  }
  function groupedOrders(rows) {
    var groups = {}, order = [], out = [];
    rows.forEach(function (row) {
      var parent = Number(row.parent_id) || 0, id = Number(row.ib_order_id) || 0;
      var key = parent > 0 ? orderKey(row, parent) : id > 0 ? orderKey(row, id) : "row" + order.length;
      if (!groups[key]) { groups[key] = { kids: [] }; order.push(key); }
      if (parent > 0) groups[key].kids.push(row); else groups[key].main = row;
    });
    order.forEach(function (key) {
      var g = groups[key];
      g.kids.sort(function (a, b) { return Number(a.ib_order_id) - Number(b.ib_order_id); });
      if (g.main) out.push(g.kids.length ? Object.assign({ _isMain: true, _key: key, _kids: g.kids }, g.main) : g.main);
      if (!g.main || openOrders[key]) g.kids.forEach(function (kid) { out.push(g.main ? Object.assign({ _isChild: true }, kid) : kid); });
    });
    return out;
  }

  function groupedRows(rows) {
    var bySym = {}, order = [], out = [];
    rows.forEach(function (row) {
      var sym = cleanSymbol(row.symbol) || String(row.symbol || "");
      if (!bySym[sym]) { bySym[sym] = []; order.push(sym); }
      bySym[sym].push(row);
    });
    order.forEach(function (sym) {
      var list = bySym[sym];
      if (list.length === 1) { out.push(list[0]); return; }
      var cost = sumOf(list, "_cost"), pnl = sumOf(list, "unrealized_pnl");
      var pnlPct = cost != null && Math.abs(cost) > 1e-9 && pnl != null ? pnl / Math.abs(cost) : null;
      var stk = list.filter(function (r) { return !isOption(r); })[0] || list[0];
      out.push({ symbol: sym, display_name: stk.display_name || stk.name_zh || sym, cost_amount: cost, market_value: sumOf(list, "market_value"), unrealized_pnl: pnl, unrealized_pnl_pct: pnlPct, daily_pnl: sumOf(list, "daily_pnl"), weight_pct: sumOf(list, "weight_pct"), _portDelta: sumOf(list, "_portDelta"), sec_type: "STK", _isGroup: true, _count: list.length });
      if (!collapsedGroups[sym]) list.forEach(function (child) { out.push(Object.assign({ _isChild: true }, child)); });
    });
    return out;
  }

  function colWidthPx(col, st) {
    if (st && st.widths && st.widths[col.k]) return st.widths[col.k];
    return col.w || 100;
  }

  function syncToolbar() {
    var colsBtn = $("books-cols");
    var csvBtn = $("books-csv");
    var gridBtn = $("books-grid-btn");
    var sideBtn = $("books-side-btn");
    var configurableCols = openId === "positions" || openId === "orders";
    var archive = openId === "orders" && ordMode === "archive";
    var hasDrawer = openId === "positions" || openId === "orders";
    if (colsBtn) colsBtn.hidden = !configurableCols;
    if (csvBtn) {
      csvBtn.hidden = !configurableCols;
      csvBtn.disabled = archive && (archiveState.loading || archiveState.failed);
      if (csvBtn.setAttribute) {
        csvBtn.setAttribute("data-tip", archive ? "导出当前筛选结果（已载入部分）" : "导出当前 CSV");
        csvBtn.setAttribute("aria-label", "导出当前 CSV");
      }
    }
    var search = $("books-q");
    if (search) {
      search.placeholder = openId === "orders" ? "代码/单号" : "代码/名称";
      search.ariaLabel = "搜索" + (openId === "orders" && ordMode === "fills" ? "成交" : TITLES[openId]);
    }
    if (gridBtn) {
      var gridEnabled = openId === "positions" && (!(wb() && wb().PAGE_CONFIGS && wb().PAGE_CONFIGS.positions) || wb().PAGE_CONFIGS.positions.features.multiChart !== false);
      gridBtn.hidden = !gridEnabled;
    }
    if (sideBtn) {
      sideBtn.hidden = !hasDrawer;
      if (sideBtn.classList && sideBtn.classList.add && sideBtn.classList.remove) {
        if (posDetailOpen) sideBtn.classList.add("on");
        else sideBtn.classList.remove("on");
      }
      if (sideBtn.setAttribute) {
        sideBtn.setAttribute("data-tip", posDetailOpen ? "隐藏详情" : "展开详情");
        sideBtn.setAttribute("aria-label", posDetailOpen ? "隐藏详情" : "展开详情");
      }
    }
  }

  function renderTabs() {
    var host = $("books-tabs");
    if (!host) return;
    if (openId === "orders") {
      var ordRows = (lastSnap && lastSnap.open_orders) || readJson("books-orders");
      if (ordHelper()) {
        var fillCount = fillsSource(true).length;
        var splitTop = ordHelper().syncOrdersTopRow ? ordHelper().syncOrdersTopRow(true, ordRows, ordMode, fillCount) : false;
        patchBarHtml(host, ordHelper().ordersTabsHtml(ordRows, ordStatuses, ordMode, ordArchiveStatus, fillCount, ordArchiveSource, { splitTopRow: splitTop, disableRange: archiveState.loading || archiveState.failed || !!query.trim() }));
      } else {
        patchBarHtml(host, '<button type="button" class="pill pill-danger" id="books-global-cancel" data-global-cancel="1">一键全撤</button>');
      }
      return;
    }
    if (ordHelper() && ordHelper().syncOrdersTopRow) ordHelper().syncOrdersTopRow(false);
    if (openId !== "positions") { patchBarHtml(host, ""); return; }
    if (window.DeskBooksOverview && window.DeskUI) {
      patchBarHtml(host, DeskBooksOverview.filtersHtml(segment(), posTableState(), lastSnap && lastSnap.greeks));
    }
  }

  var POS_ACT_WIDTH = 88;

  function posRowActionsHtml(row) {
    if (!row || row.is_total) return "";
    var sym = cleanSymbol(row.symbol);
    if (!sym) return "";
    var mvKey = moveKeyForPosRow(row);
    var followed = isSymbolFollowed(sym);
    var engine = dt();
    if (engine && engine.cells && engine.cells.tradeActionsHtml) {
      return engine.cells.tradeActionsHtml("positions", {
        row: row,
        symbol: sym,
        followed: followed,
        moveKey: mvKey,
        showMove: !!mvKey
      });
    }
    var mvBtns = mvKey
      ? '<span class="picks-mv">' +
        '<button type="button" class="row-mv" data-pos-move="-1" data-pos-mv="' + esc(mvKey) + '" title="上移">↑</button>' +
        '<button type="button" class="row-mv" data-pos-move="1" data-pos-mv="' + esc(mvKey) + '" title="下移">↓</button>' +
        "</span>"
      : "";
    return '<span class="pos-acts">' + starHtml(sym) + mvBtns + "</span>";
  }

  function renderHead() {
    var head = $("books-th");
    if (!head) return;
    if (openId === "orders" && ordMode === "archive" && ordHelper()) {
      head.innerHTML = ordHelper().archiveHeadHtml($("books-tbl"));
      return;
    }
    if (openId === "orders" && ordMode === "fills" && ordHelper()) {
      head.innerHTML = ordHelper().fillsHeadHtml($("books-tbl"));
      return;
    }
    var cols = columns();
    var st = sortState[openId] || {};
    var tblState = tableStateFor(openId);
    var engine = dt();
    var rightCol = openId === "positions" ? { k: "act", t: "关注/排序", w: POS_ACT_WIDTH, cls: "l picks-act" } : null;
    if (engine && engine.renderHeaderHtml) {
      head.innerHTML = engine.renderHeaderHtml(cols, tblState, st, {
        colWidth: function (col, state) { return colWidthPx(col, state); },
        tableEl: $("books-tbl"),
        resizable: openId === "positions" || openId === "orders",
        rightCol: rightCol
      });
      return;
    }
    var leftOff = 0;
    var actTh = rightCol
      ? '<th data-k="act" class="l picks-act" style="width:' + rightCol.w + "px;min-width:" + rightCol.w + 'px">' + esc(rightCol.t) + "</th>"
      : "";
    head.innerHTML = "<tr>" + cols.map(function (col) {
      var mark = st.key === col.k ? (st.dir > 0 ? " ▲" : (st.dir < 0 ? " ▼" : "")) : "";
      var aria = st.key === col.k ? (st.dir > 0 ? "ascending" : (st.dir < 0 ? "descending" : "none")) : "none";
      var cls = [];
      if (col.l) cls.push("l");
      if (col.stk) cls.push("stk", "s" + col.stk);
      var w = colWidthPx(col, tblState);
      var styleParts = ["width:" + w + "px", "min-width:" + w + "px"];
      if (col.stk) {
        styleParts.push("left:" + leftOff + "px");
        leftOff += w;
      }
      var rz = openId === "positions" || openId === "orders" ? '<span class="rz"></span>' : "";
      return '<th data-k="' + col.k + '"' + (cls.length ? ' class="' + cls.join(" ") + '"' : "") + ' aria-sort="' + aria + '" style="' + styleParts.join(";") + '">' + esc(col.t + mark) + rz + "</th>";
    }).join("") + actTh + "</tr>";
  }

  function rowHtml(row, cols, tblState, extraCls) {
    var leftOff = 0, trCls = [];
    if (extraCls) trCls.push(extraCls);
    if (bookRowSelected(row)) trCls.push("sel");
    var rk = rowKeyOf(row);
    var actTd = openId === "positions" ? '<td data-k="act" class="l picks-act" style="width:' + POS_ACT_WIDTH + "px;min-width:" + POS_ACT_WIDTH + 'px">' + posRowActionsHtml(row) + "</td>" : "";
    return '<tr data-symbol="' + esc(row.symbol || "") + '"' + (rk ? ' data-row-key="' + esc(rk) + '"' : "") + (isOption(row) ? ' data-opt="1"' : "") + (trCls.length ? ' class="' + trCls.join(" ") + '"' : "") + ">" + cols.map(function (col) {
      var cls = [col.l ? "l" : "num"];
      if (col.stk) cls.push("stk", "s" + col.stk);
      var w = colWidthPx(col, tblState), styleParts = ["width:" + w + "px", "min-width:" + w + "px"];
      if (col.stk) { styleParts.push("left:" + leftOff + "px"); leftOff += w; }
      return '<td data-k="' + esc(col.k) + '" class="' + cls.join(" ") + '" style="' + styleParts.join(";") + '">' + col.html(row) + "</td>";
    }).join("") + actTd + "</tr>";
  }

  function writeBooksBody(body, html, opts) {
    if (window.DeskCore && DeskCore.patchTableBody) return DeskCore.patchTableBody(body, html, opts);
    if ((opts && opts.force) || body._lastHtml !== html) { body._lastHtml = html; body.innerHTML = html; }
  }

  function renderBody(opts) {
    var body = $("books-tb");
    if (!body || !openId) return;
    var total = $("books-count"), all = source();
    if (openId === "orders" && ordMode === "fills" && ordHelper()) {
      writeBooksBody(body, ordHelper().fillsBodyHtml(all, query, function (n) {
        if (total) total.textContent = window.DeskUI ? DeskUI.resultCount(n, all.length) : String(n);
      }, bookRowSelected), opts);
      return;
    }
    if (openId === "orders" && ordMode === "archive" && ordHelper()) {
      writeBooksBody(body, ordHelper().archiveBodyHtml(all, query, archiveState.failed, archiveState.loading, function (n) {
        if (total) total.textContent = window.DeskUI.resultCount(n, all.length) + (all.length >= 200 ? " · 已达200条上限" : "");
      }, bookRowSelected), opts);
      return;
    }
    var cols = columns();
    if (openId === "positions") ensurePosMetrics(cols);
    var tblState = tableStateFor(openId);
    var baseRows = sorted(filtered(all), opts);
    if (total) {
      var skipLocked = openId === "positions" && posTableState().hide_locked !== false;
      var loaded = all.filter(function (r) { return r && !r.is_total && !(skipLocked && isLockedStock(r)); }).length;
      total.textContent = window.DeskUI ? DeskUI.resultCount(baseRows.length, loaded) : String(loaded);
    }
    if (openId === "positions") baseRows = workingFirst(baseRows);
    var displayRows = openId === "orders" ? groupedOrders(baseRows) : tblState && tblState.group_by === "underlying" ? groupedRows(baseRows) : baseRows;
    lastRowKeys = displayRows.map(function (r) { return rowKeyOf(r); }).filter(Boolean);
    var allDisplay = displayRows.slice();
    if (openId === "positions" && baseRows.length) allDisplay.push(positionTotal(baseRows));
    var engine = dt();
    var bodyHtml = (engine && engine.renderBodyHtml)
      ? engine.renderBodyHtml(allDisplay, cols, tblState, {
          colWidth: function (col, state) { return colWidthPx(col, state); },
          rowAttrs: function (row) {
            var cls = [];
            if (row.is_total) cls.push("tot");
            else if (row._isGroup || row._isMain) cls.push("grp-parent");
            else if (row._isChild) cls.push("grp-child");
            if (bookRowSelected(row)) cls.push("sel");
            return { symbol: row.symbol || "", rowKey: rowKeyOf(row), isOption: isOption(row), className: cls.join(" ") };
          },
          renderCell: function (row, col) { return { html: col.html(row) }; },
          rightCol: openId === "positions" ? { k: "act", w: POS_ACT_WIDTH, cls: "l picks-act", html: posRowActionsHtml } : null
        })
      : allDisplay.map(function (row) {
          var cls = row.is_total ? "tot" : (row._isGroup || row._isMain ? "grp-parent" : (row._isChild ? "grp-child" : ""));
          return rowHtml(row, cols, tblState, cls);
        }).join("");
    writeBooksBody(body, bodyHtml, opts);
  }

  function bookRowSelected(row) {
    var sym = rowClickTimer ? pendingRowSymbol : (posDetailOpen && posDetailSym);
    return !!sym && !row.is_total && cleanSymbol(row.symbol) === sym;
  }

  function paintBooksSelection(sym) {
    var tb = $("books-tb");
    if (tb && tb.querySelectorAll) tb.querySelectorAll("tr[data-symbol]").forEach(function (tr) {
      if (tr.classList) tr.classList.toggle("sel", !!sym && !tr.classList.contains("tot") && cleanSymbol(tr.getAttribute("data-symbol")) === sym);
    });
    if (posGrid) posGrid.paintSelection(sym);
  }

  function buildPositionSeed(clean) {
    if (live[clean]) return live[clean];
    var stk = (positions() || []).filter(function (r) { return r && !r.is_total && !isOption(r) && cleanSymbol(r.symbol) === clean && Number(r.market_price) > 0; })[0];
    if (!stk) return null;
    var qn = Number(stk.qty || 0);
    return {
      _seedOnly: true, last: Number(stk.market_price), delayed: !!stk.delayed,
      pct: stk.daily_pnl_pct != null && isFinite(Number(stk.daily_pnl_pct)) ? Number(stk.daily_pnl_pct) * 100 : null,
      chg: stk.daily_position_pnl != null && isFinite(Number(stk.daily_position_pnl)) && Math.abs(qn) > 1e-9 ? Number(stk.daily_position_pnl) / qn : null
    };
  }

  function openBooksDetail(sym, rowInfo, opts) {
    if (openId !== "positions" && openId !== "orders") return;
    var clean = cleanSymbol(sym);
    if (!clean) return;
    var side = $("books-side");
    var dslot = $("books-detail-slot");
    var split = $("books-split");
    if (!side || !dslot || !window.DeskPanel || !DeskPanel.mountSharedDetail) return;
    var isTransient = !!(opts && opts.transient);
    if (!isTransient && isNarrowAiBlocking() && DeskPanel.toggleAI) {
      DeskPanel.toggleAI(false);
    }
    posDetailSym = clean;
    posDetailOpen = true;
    if (ordHelper()) ordHelper().closeHistoryDrawer();
    dslot.hidden = false;
    side.hidden = false;
    booksSideW = getInspW();
    if (side.style) side.style.width = booksSideW + "px";
    side.classList.add("on");
    if (split) split.hidden = false;
    DeskPanel.mountSharedDetail(clean, dslot, rowInfo || { symbol: clean }, buildPositionSeed(clean));
    if (window.DeskCore && DeskCore.pushEsc) DeskCore.pushEsc("books-side", dismissBooksDetail);
    syncToolbar();
    syncLines();
    paintBooksSelection(clean);
  }

  function openFirstBooksDetail() {
    var list = sorted(filtered(source()));
    var first = list.filter(function (r) { return r && !r.is_total && cleanSymbol(r.symbol); })[0];
    if (first) openBooksDetail(first.symbol, { symbol: cleanSymbol(first.symbol), name: first.display_name || first.name_zh || first.symbol });
  }
  function dismissBooksDetail() {
    if (posGrid && posGrid.isGridOn()) posGrid.setGridSideOpen(false);
    else if (openId === "positions") setInspHidden(true);
    closeBooksDetail();
  }
  function autoOpenBooksDetailIfNeeded() {
    if (openId !== "positions" || posDetailOpen || isNarrowAiBlocking()) return;
    if (posGrid && posGrid.isGridOn()) { if (posGrid.isGridSideOpen()) openFirstBooksDetail(); return; }
    if (!getInspHidden()) openFirstBooksDetail();
  }

  function cancelRowClick() {
    if (rowClickTimer) clearTimeout(rowClickTimer);
    rowClickTimer = null;
    pendingRowSymbol = "";
  }

  function closeBooksDetail() {
    cancelRowClick();
    if (window.DeskCore && DeskCore.popEsc) DeskCore.popEsc("books-side");
    posDetailOpen = false;
    posDetailSym = "";
    var side = $("books-side");
    var dslot = $("books-detail-slot");
    var split = $("books-split");
    if (window.DeskPanel && DeskPanel.restoreSharedDetail) DeskPanel.restoreSharedDetail();
    if (dslot) dslot.hidden = true;
    if (side) {
      side.classList.remove("on");
      side.hidden = true;
      if (side.style) side.style.width = "";
    }
    if (split) split.hidden = true;
    syncToolbar();
    paintBooksSelection("");
    if (posGrid && posGrid.isGridOn()) posGrid.scheduleResize();
  }

  function toggleBooksDetail() {
    if (posDetailOpen) { dismissBooksDetail(); return; }
    if (posGrid && posGrid.isGridOn()) posGrid.setGridSideOpen(true);
    else if (openId === "positions") setInspHidden(false);
    openFirstBooksDetail();
    if (posGrid && posGrid.isGridOn()) posGrid.scheduleResize();
  }

  function setDrawer(on) {
    if (!on) {
      closeBooksDetail();
      if (window.OrderHub && OrderHub.closeGlobalDrawer) OrderHub.closeGlobalDrawer();
      return;
    }
    if (window.OrderHub && OrderHub.openGlobalDrawer) OrderHub.openGlobalDrawer({});
  }

  function openPlaceDraft(data) {
    if (window.OrderHub && OrderHub.openGlobalDrawer) {
      OrderHub.openGlobalDrawer(Object.assign({}, data || {}, { draft: data || null }));
    }
  }

  function readPnl() {
    if (lastSnap && lastSnap.pnl && typeof lastSnap.pnl === "object") return lastSnap.pnl;
    var el = $("books-pnl-json");
    if (!el) return {};
    try {
      var parsed = JSON.parse(el.textContent || "{}");
      return parsed && typeof parsed === "object" ? parsed : {};
    } catch (err) {
      return {};
    }
  }

  /* 当天的成交，带已实现盈亏；「当天」按快照里的 executions_today */
  function dayFills() {
    var snap = lastSnap || {}, today = {};
    (snap.executions_today || []).forEach(function (x) { today[x.exec_id] = 1; });
    return (snap.fills || []).filter(function (x) { return today[x.exec_id]; });
  }

  function accountCard(id) {
    var c = ((lastSnap || {}).account_cards || []).find(function (x) { return x.id === id; });
    return c ? c.primary : null;
  }

  function renderOverview() {
    var helper = ordHelper();
    if (!helper || !helper.renderOverview) return;
    helper.renderOverview({
      box: $("pos-overview"),
      openId: openId,
      ovCollapsed: ovCollapsed,
      pnl: readPnl(),
      rawPos: snapPositions() || readJson("list-rows-positions"),
      hideLocked: posTableState().hide_locked !== false,
      isLockedStock: isLockedStock,
      usdAmount: usdAmount,
      dayFills: dayFills(),
      buyingPower: accountCard("buying_power"),
      cash: accountCard("total_cash"),
      session: (lastSnap || {}).session,
      cleanSymbol: cleanSymbol,
      cushionWarn: Number(((lastSnap || {}).cushion_thresholds || {}).yellow),
      onNav: renderOverview,
      gT: gT
    });
  }

  function exportCurrentCsv() {
    var engine = dt();
    var stamp = new Date().toISOString().slice(0, 10);
    if (openId === "orders" && ordMode !== "active" && ordHelper() && ordHelper().exportModeCsv) {
      var body = $("books-tb");
      if (body && body._dcPendingPatch) return;
      if (ordMode === "archive" && (archiveState.loading || archiveState.failed)) return;
      ordHelper().exportModeCsv(ordMode, { engine: engine, stamp: stamp, query: query, executions: source() });
      return;
    }
    if (!engine || !schemaFor(openId)) return;
    var cols = columns().filter(function (c) { return c.k !== "act"; });
    var rows = sorted(filtered(source()));
    var tot = openId === "positions" && rows.length ? positionTotal(rows) : null;
    engine.exportCsv("hetian-" + openId + "-" + stamp + ".csv", cols, rows, tot);
  }

  function openColsModal() {
    var engine = dt();
    var schema = schemaFor(tableId());
    if (!engine || !schema) return;
    engine.openConfigModal({
      pageId: tableId(),
      schema: schema,
      anchor: $("books-cols"),
      onExportCsv: exportCurrentCsv
    });
  }

  function render() {
    if (!openId) return;
    var vb = $("vBooks");
    if (vb && vb.setAttribute) vb.setAttribute("data-book", openId);
    var topSlot = $("books-top-slot");
    if (topSlot) topSlot.hidden = false;
    var title = $("books-title");
    if (title) title.textContent = TITLES[openId] || "";
    var hslot = $("books-history-slot");
    var histOpen = !!(hslot && !hslot.hidden);
    if (!posDetailOpen && !histOpen) {
      var side = $("books-side");
      var split = $("books-split");
      if (side) {
        side.classList.remove("on");
        side.hidden = true;
        if (side.style) side.style.width = "";
      }
      if (split) split.hidden = true;
    }
    syncToolbar();
    renderOverview();
    renderTabs();
    renderHead();
    renderBody();
    if (posGrid) posGrid.render();
    syncLines();
  }

  function syncSnapSeq(ep, seq, isMut) {
    var sEp = String(ep || ""), n = Number(seq || 0), sw = !!(sEp && lastAppliedEpoch && sEp !== lastAppliedEpoch);
    if (sw) { lastAppliedEpoch = sEp; lastAppliedSnapSeq = 0; } else if (sEp && !lastAppliedEpoch) lastAppliedEpoch = sEp;
    if (!isMut && !sw && n > 0 && lastAppliedSnapSeq > 0 && n < lastAppliedSnapSeq) return false;
    if (n > lastAppliedSnapSeq) lastAppliedSnapSeq = n; return true;
  }
  function refreshSnapshot() {
    if (typeof fetch !== "function") return Promise.resolve(null);
    var startSeq = wsSnapSeq;
    return fetch("/api/snapshot", { credentials: "same-origin" }).then(function (r) { return r && r.ok ? r.json() : null; }).then(function (snap) {
      if (!snap || typeof snap !== "object" || (!Array.isArray(snap.open_orders) && !Array.isArray(snap.positions))) return null;
      if (Number(snap.snapshot_seq || 0) > 0 ? !syncSnapSeq(snap.snapshot_epoch, snap.snapshot_seq, false) : (wsSnapSeq !== startSeq)) return null;
      if (window.__PANEL_LIVE && typeof window.__PANEL_LIVE.ingestSnapshot === "function") window.__PANEL_LIVE.ingestSnapshot(snap);
      else { if (window.PanelRender && PanelRender.apply) PanelRender.apply(snap); apply(snap, { fromHttp: true }); if (window.DeskPanel && DeskPanel.onSnapshot) DeskPanel.onSnapshot(snap); }
      return snap;
    }).catch(function () { return null; });
  }
  function applyOptimisticOrderMutation(ev) {
    if (!ev || typeof ev !== "object") return false;
    syncSnapSeq(ev.snapshotEpoch || ev.snapshot_epoch, ev.snapshotSeq || ev.snapshot_seq, true);
    if (openId === "orders" && ordMode === "archive") fetchArchiveRows();
    var res = (lastSnap && Array.isArray(lastSnap.open_orders) && ordHelper() && ordHelper().applyOptimisticMutationToOrders) ? ordHelper().applyOptimisticMutationToOrders(lastSnap.open_orders, ev) : null;
    if (!res || !res.changed) return false;
    lastSnap = Object.assign({}, lastSnap, { open_orders: res.list }); if (openId === "orders" && ordMode === "active") { renderTabs(); renderBody(); } return true;
  }

  function triggerGlobalCancel() {
    if (window.OrderHub && typeof window.OrderHub.globalCancel === "function") {
      window.OrderHub.globalCancel({ onDone: refreshSnapshot });
    }
  }

  function buildRowSpec(row, action) {
    if (wb() && wb().buildPositionTicketSpec) return wb().buildPositionTicketSpec(row, action);
    var sym = cleanSymbol(row.symbol), opt = isOption(row), mult = opt ? Number(row.multiplier || 100) : 1;
    var rawAvg = Number(row.avg_cost || 0), avg = opt && mult > 0 ? rawAvg / mult : rawAvg;
    var exp = String(row.expiry || "").replace(/-/g, ""), st = Number(row.strike || 0), rt = String(row.right || "").toUpperCase().slice(0, 1);
    return { symbol: sym, secType: opt ? "OPT" : "STK", conId: Number(row.con_id || 0), marketPrice: Number(row.mark_price || row.last || 0), expiry: opt ? exp : "", strike: opt ? st : 0, right: opt ? rt : "", action: action || "", position: { qty: Number(row.qty || 0), avg: avg, pnl: Number(row.unrealized_pnl || 0), sec_type: opt ? "OPT" : "STK", multiplier: mult, expiry: opt ? exp : "", strike: opt ? st : 0, right: opt ? rt : "" } };
  }

  function openRowTicket(row, action) {
    if (!row) return;
    var sym = cleanSymbol(row.symbol);
    if (!sym) return;
    var spec = action === "opt" ? { symbol: sym, secType: "OPT", action: "buy" } : buildRowSpec(row, action || "buy");
    if (spec && window.OrderHub && OrderHub.openGlobalDrawer) OrderHub.openGlobalDrawer(spec);
  }

  function openTicketPreset(preset) {
    var p = preset || {}, sym = cleanSymbol(p.symbol);
    if (!sym) return;
    var wantOpt = String(p.secType || "").toUpperCase() === "OPT";
    var found = (wb() && wb().findPositionForPreset) ? wb().findPositionForPreset(p, positions()) : (positions() || []).filter(function (r) {
      if (!r || cleanSymbol(r.symbol) !== sym) return false;
      if (wantOpt) return isOption(r) && String(r.expiry || "").replace(/-/g, "") === String(p.expiry || "").replace(/-/g, "") && Math.abs(Number(r.strike || 0) - Number(p.strike || 0)) < 1e-4 && String(r.right || "").toUpperCase().slice(0, 1) === String(p.right || "").toUpperCase().slice(0, 1);
      return !isOption(r);
    })[0];
    if (found) { openRowTicket(found, p.mode || p.action || p.side || "buy"); return; }
    if (window.OrderHub && OrderHub.openGlobalDrawer) OrderHub.openGlobalDrawer(p);
  }

  function open(id) {
    if (!SCOPES[id] || openId === id) return;
    close({ keepLines: true });
    openId = id;
    query = "";
    posDetailOpen = false;
    posDetailSym = "";
    var box = $("books-q");
    if (box) box.value = "";
    var wrap = $("books-wrap");
    if (wrap) wrap.scrollLeft = 0;
    var ctrl = null;
    var lc = lifecycle();
    if (lc) {
      var sc = lc.openView(SCOPES[id]);
      activeScope = sc;
      ctrl = window.AbortController ? new AbortController() : null;
      activeCtrl = ctrl;
      sc.track(function () {
        if (activeScope === sc) activeScope = null;
        if (ctrl) ctrl.abort();
        if (activeCtrl === ctrl) activeCtrl = null;
        if (!keepLines) releaseQuotes();
      });
      sc.interval(function () {
        if (!wsLive()) {
          syncLines();
          if (pageSymbols().length) pullQuotes(ctrl);
        }
        if (window.DeskPanel && DeskPanel.renderStatus) DeskPanel.renderStatus();
      }, 2000);
    }
    render();
    if (id === "positions") autoOpenBooksDetailIfNeeded();
    if (id === "orders") refreshSnapshot();
    if (id === "positions" && pageSymbols().length) pullQuotes(ctrl);
    if (id === "positions" && window.DeskMargin && DeskMargin.onOpen) DeskMargin.onOpen(positions, function () { if (openId === "positions") renderBody(); });
    if (window.DeskAIUIRegistry && DeskAIUIRegistry.notifyReady) DeskAIUIRegistry.notifyReady(id, { book: id });
  }

  function close(opts) {
    if (!openId) return;
    keepLines = !!(opts && opts.keepLines);
    var id = openId;
    openId = "";
    activeCtrl = null;
    activeScope = null;
    if (posGrid) { posGrid.clearTimer(); posGrid.setGridSideOpen(false); posGrid.render(); }
    var vb = $("vBooks");
    if (vb && vb.removeAttribute) vb.removeAttribute("data-book");
    var topSlot = $("books-top-slot");
    if (topSlot) topSlot.hidden = true;
    ordMode = "active";
    archiveState.seq++;
    lastOverviewFp = "";
    postedKey = null;
    if (dt()) dt().closeConfigModal();
    if (ordHelper()) ordHelper().closeHistoryDrawer();
    closeBooksDetail();
    if (id === "positions" && window.DeskMargin && DeskMargin.onClose) DeskMargin.onClose();
    var lc = lifecycle();
    if (lc) lc.closeView(SCOPES[id]);
    if (!keepLines) {
      Object.keys(live).forEach(function (k) { delete live[k]; });
    }
    keepLines = false;
  }

  var lastOverviewFp = "";

  function apply(snap, opts) {
    if (!snap || typeof snap !== "object" || !syncSnapSeq(snap.snapshot_epoch, snap.snapshot_seq, false)) return;
    if (!opts || !opts.fromHttp) wsSnapSeq += 1;
    lastSnap = snap;
    if (typeof window !== "undefined" && window.DeskInspector && DeskInspector.onSnapshot) DeskInspector.onSnapshot(snap);
    if (!openId) return;
    var pnl = snap.pnl || {};
    var posState = posTableState();
    var ovFp = openId + "|" + (ovCollapsed ? "1" : "0") + "|" + (posState.hide_locked !== false ? "1" : "0") + "|" +
      [pnl.net_liquidation, pnl.daily, pnl.daily_pct, pnl.unrealized, pnl.realized, pnl.excess_liquidity, pnl.cushion, sumOf(snap.positions || [], "market_value"), (snap.positions || []).length].join(",");
    if (openId === "positions" && ovFp !== lastOverviewFp) {
      lastOverviewFp = ovFp;
      renderOverview();
    }
    renderTabs();
    if (!(openId === "orders" && ordMode === "archive")) {
      renderBody();
    }
    if (openId === "positions" && posGrid && posGrid.isGridOn()) posGrid.render({ ifChanged: true });
    if (openId === "positions") autoOpenBooksDetailIfNeeded();
    if (openId === "positions" && window.DeskMargin && DeskMargin.onPositions) DeskMargin.onPositions(snap.positions || [], function () { if (openId === "positions") renderBody(); });
    syncLines();
  }

  function bindSplitResize() {
    var split = $("books-split");
    var side = $("books-side");
    if (!split || !side) return;
    split.addEventListener("pointerdown", function (event) {
      if (event.button !== 0) return;
      event.preventDefault();
      var startX = event.clientX;
      var startW = side.getBoundingClientRect ? side.getBoundingClientRect().width : booksSideW;
      function onMove(ev) {
        var next = setInspW(startW + (startX - ev.clientX), false);
        if (side.style) side.style.width = next + "px";
        if (posGrid && posGrid.isGridOn()) posGrid.scheduleResize();
      }
      function onUp() {
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
        window.removeEventListener("pointercancel", onUp);
        setInspW(booksSideW, true);
        if (posGrid && posGrid.isGridOn()) posGrid.scheduleResize();
      }
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
      window.addEventListener("pointercancel", onUp);
    });
    split.addEventListener("dblclick", function () {
      var next = setInspW(460, true);
      if (side.style) side.style.width = next + "px";
      if (posGrid && posGrid.isGridOn()) posGrid.scheduleResize();
    });
  }

  function bind() {
    var ovBox = $("pos-overview");
    if (ovBox) ovBox.addEventListener("click", function (event) {
      if (!event.target || !event.target.closest) return;
      if (event.target.closest("[data-ov-day]")) return window.DeskBooksOverview.openDayDetail();
      if (event.target.closest("[data-ov-margin]")) return window.DeskBooksOverview.openMargin();
      if (event.target.closest("[data-ov-nav]")) return window.DeskBooksOverview.openNavBig();
      if (event.target.closest("[data-ov-report]")) return window.DeskBooksOverview.openReport();
      var rangeBtn = event.target.closest("[data-ov-range]");
      if (rangeBtn) { window.DeskBooksOverview.setRange(rangeBtn.getAttribute("data-ov-range")); renderOverview(); return; }
      if (!event.target.closest("[data-pos-ov-toggle]")) return;
      ovCollapsed = !ovCollapsed;
      lastOverviewFp = "";
      try { localStorage.setItem("desk.posOvCollapsed", ovCollapsed ? "1" : "0"); } catch (err) {}
      renderOverview();
      var toggle = ovBox.querySelector("[data-pos-ov-toggle]");
      if (toggle && toggle.focus) toggle.focus();
    });

    var colsBtn = $("books-cols");
    if (colsBtn) colsBtn.addEventListener("click", openColsModal);

    var csvBtn = $("books-csv");
    if (csvBtn) csvBtn.addEventListener("click", exportCurrentCsv);

    var sideBtn = $("books-side-btn");
    if (sideBtn) sideBtn.addEventListener("click", toggleBooksDetail);

    var head = $("books-th");
    if (head) {
      var engine = dt();
      if (engine) {
        engine.bindHeaderInteractions(head, {
          getPageId: function () { return schemaFor(tableId()) ? tableId() : ""; },
          getSchema: function () { return schemaFor(tableId()); },
          onSort: function (key) {
            if (!openId || key === "act") return;
            if (openId === "orders" && ordMode !== "active" && ordHelper() && ordHelper().toggleModeSort) {
              ordHelper().toggleModeSort(ordMode, key);
              renderHead(); renderBody(); return;
            }
            var col = columns().filter(function (c) { return c.k === key; })[0];
            sortState[openId] = engine.nextSortState(sortState[openId], key, { allowAbs: !!(col && col.absSort), allowReset: openId === "positions" });
            renderHead();
            renderBody();
          }
        });
      } else {
        head.addEventListener("click", function (event) {
          var cell = event.target && event.target.closest ? event.target.closest("th[data-k]") : null;
          if (!cell || !openId) return;
          var key = cell.getAttribute("data-k");
          if (key === "act") return;
          if (openId === "orders" && ordMode !== "active" && ordHelper() && ordHelper().toggleModeSort) {
            ordHelper().toggleModeSort(ordMode, key);
            renderHead(); renderBody(); return;
          }
          var st = sortState[openId];
          if (st.key !== key) sortState[openId] = { key: key, dir: 1, mode: "val" };
          else st.dir = st.dir === 1 ? -1 : 1;
          renderHead();
          renderBody();
        });
      }
    }

    if (ordHelper() && ordHelper().bindOrdersTopEvents) ordHelper().bindOrdersTopEvents({
      onGlobalCancel: triggerGlobalCancel,
      onMode: function (m) { if (openId === "orders") setOrdersView({ order_mode: m }); },
      onArchiveSource: function (src) { if (openId === "orders") setOrdersView({ order_source: src || "all" }); }
    });
    var tabs = $("books-tabs");
    if (tabs) tabs.addEventListener("click", function (event) {
      if (!event.target || !event.target.closest) return;
      if (event.target.closest("[data-global-cancel]")) {
        triggerGlobalCancel();
        return;
      }
      var omBtn = event.target.closest("[data-ord-mode]");
      if (omBtn && openId === "orders") {
        setOrdersView({ order_mode: omBtn.getAttribute("data-ord-mode") });
        return;
      }
      var oaBtn = event.target.closest("[data-ord-arch-st]");
      if (oaBtn && openId === "orders") {
        setOrdersView({ order_status: oaBtn.getAttribute("data-ord-arch-st") || "all" });
        return;
      }
      var osSrcBtn = event.target.closest("[data-ord-arch-src]");
      if (osSrcBtn && openId === "orders") {
        setOrdersView({ order_source: osSrcBtn.getAttribute("data-ord-arch-src") || "all" });
        return;
      }
      if (event.target.closest("[data-ord-arch-csv]") && openId === "orders") {
        if (ordMode === "archive" && !archiveState.loading && !archiveState.failed && !query.trim()) {
          ordHelper().downloadArchive(ordArchiveStatus, ordArchiveSource);
        }
        return;
      }
      var osBtn = event.target.closest("[data-ord-status]");
      if (osBtn && openId === "orders") {
        var sk = osBtn.getAttribute("data-ord-status");
        ordStatuses = window.DeskUI.toggleFilter(ordStatuses, sk);
        if (ordHelper()) ordHelper().saveStatusFilter(ordStatuses);
        render();
        return;
      }
      var grpBtn = event.target.closest("[data-grp]");
      if (grpBtn && dt()) {
        var gm = grpBtn.getAttribute("data-grp") === "underlying" ? "underlying" : "flat";
        dt().setState("positions", { group_by: gm }, POS_SCHEMA);
        return;
      }
      var btn = event.target.closest("[data-seg]");
      if (!btn) return;
      var mode = btn.getAttribute("data-seg");
      var nextSeg = mode === "stock" || mode === "option" ? mode : "all";
      try { localStorage.setItem("ibkr-list-seg:positions", nextSeg); } catch (err) {}
      if (posGrid) posGrid.onSegmentChanged(nextSeg);
      render();
    });

    var box = $("books-q");
    if (box) box.addEventListener("input", function () {
      query = box.value || "";
      if (openId === "orders" && ordMode === "archive") renderTabs();
      renderBody();
      if (openId === "positions" && posGrid && posGrid.isGridOn()) posGrid.render({ ifChanged: true });
      syncLines();
    });

    var tb = $("books-tb");
    if (tb) {
      if (window.DeskCore && DeskCore.bindTableInteraction) {
        DeskCore.bindTableInteraction(tb, {
          onHoverLeave: function () {
            if (hoverSortDeferred && openId === "positions") {
              hoverSortDeferred = false;
              renderBody({ forceReorder: true });
            }
          }
        });
      }
      tb.addEventListener("click", function (event) {
        if (!event.target || !event.target.closest) return;
        if (event.target.closest("[data-ord-arch-retry]")) { fetchArchiveRows(); return; }
        var posMv = event.target.closest("[data-pos-move]");
        if (posMv) {
          if (event.preventDefault) event.preventDefault();
          if (event.stopPropagation) event.stopPropagation();
          movePositionRow(posMv.getAttribute("data-pos-mv"), Number(posMv.getAttribute("data-pos-move")));
          return;
        }
        var star = event.target.closest("[data-bstar]");
        if (star) {
          event.stopPropagation();
          var symStar = star.getAttribute("data-bstar");
          if (symStar && window.DeskPanel) {
            if (DeskPanel.toggleFollow) DeskPanel.toggleFollow(symStar);
            else if (DeskPanel.toggleWatch) DeskPanel.toggleWatch(symStar);
            renderBody();
          }
          return;
        }
        var fold = event.target.closest("[data-ord-tgl]");
        if (fold) {
          event.stopPropagation();
          var foldKey = fold.getAttribute("data-ord-tgl");
          openOrders[foldKey] = !openOrders[foldKey];
          renderBody();
          return;
        }
        var tgl = event.target.closest("[data-grp-tgl]");
        if (tgl) {
          event.stopPropagation();
          var gsym = tgl.getAttribute("data-grp-tgl");
          if (gsym) {
            collapsedGroups[gsym] = !collapsedGroups[gsym];
            renderBody();
          }
          return;
        }
        var histBtn = event.target.closest("[data-order-history]");
        if (histBtn && ordHelper()) {
          if (event.stopPropagation) event.stopPropagation();
          ordHelper().openOrderHistoryDrawer({
            perm_id: Number(histBtn.getAttribute("data-perm-id") || 0),
            ib_order_id: Number(histBtn.getAttribute("data-ib-order-id") || 0),
            draft_id: histBtn.getAttribute("data-draft-id") || "",
            symbol: histBtn.getAttribute("data-symbol") || ""
          }, {
            closeOther: function () {
              cancelRowClick();
              posDetailOpen = false;
              posDetailSym = "";
              if (window.DeskPanel && DeskPanel.restoreSharedDetail) DeskPanel.restoreSharedDetail();
              var dsl = $("books-detail-slot");
              if (dsl) dsl.hidden = true;
            }
          });
          return;
        }
        var actBtn = event.target.closest("[data-book-act]");
        if (actBtn) {
          if (event.stopPropagation) event.stopPropagation();
          var act = actBtn.getAttribute("data-book-act");
          var rowEl = event.target.closest("tr[data-row-key]");
          var rk = rowEl ? rowEl.getAttribute("data-row-key") : "";
          var matched = rk
            ? source().filter(function (r) { return rowKeyOf(r) === rk; })[0]
            : null;
          if (matched) openRowTicket(matched, act);
          return;
        }
        if (event.target.closest("button, a, input, select, form")) return;
        if (openId !== "positions" && openId !== "orders") return;
        var tr = event.target.closest("tr[data-symbol]");
        if (!tr || tr.classList.contains("tot")) return;
        var sym = cleanSymbol(tr.getAttribute("data-symbol"));
        if (!sym) return;
        var found = source().filter(function (r) { return r && cleanSymbol(r.symbol) === sym; })[0];
        var rowInfo = { symbol: sym, name: (found && (found.display_name || found.name_zh)) || sym };
        cancelRowClick();
        pendingRowSymbol = sym;
        paintBooksSelection(sym);
        if (posDetailOpen && posDetailSym !== sym && window.DeskPanel && DeskPanel.previewSharedDetail) {
          posDetailSym = sym;
          DeskPanel.previewSharedDetail(sym, rowInfo, buildPositionSeed(sym));
        }
        rowClickTimer = setTimeout(function () {
          if (pendingRowSymbol !== sym) return;
          cancelRowClick();
          openBooksDetail(sym, rowInfo);
        }, 450);
      });

      tb.addEventListener("dblclick", function (event) {
        cancelRowClick();
        if (event.target && event.target.closest && event.target.closest("button, a, input, select")) return;
        var tr = event.target && event.target.closest ? event.target.closest("tr[data-symbol]") : null;
        if (!tr || tr.classList.contains("tot")) return;
        var sym = cleanSymbol(tr.getAttribute("data-symbol"));
        if (!sym) return;
        location.hash = "stock/" + encodeURIComponent(sym);
      });
    }

    var bPanel = $("b-panel");
    if (bPanel) {
      bPanel.addEventListener("click", function (event) {
        var actBtn = event.target && event.target.closest ? event.target.closest("[data-book-act]") : null;
        if (!actBtn) return;
        var rowEl = event.target.closest("tr[data-row-key]");
        var rk = rowEl ? rowEl.getAttribute("data-row-key") : "";
        var matched = rk ? positions().filter(function (r) { return rowKeyOf(r) === rk; })[0] : null;
        if (matched) openRowTicket(matched, actBtn.getAttribute("data-book-act"));
      });
    }

    if (wb() && wb().createPositionsGridController) {
      posGrid = wb().createPositionsGridController({
        getOpenId: function () { return openId; },
        getSegment: segment,
        setSegment: function (mode) { try { localStorage.setItem("ibkr-list-seg:positions", mode === "stock" || mode === "option" ? mode : "all"); } catch (err) {} },
        getSortedRowsForSegment: function (segMode) {
          var hideLocked = posTableState().hide_locked !== false;
          var q = query.trim().toUpperCase();
          var list = (positions() || []).filter(function (row) {
            if (!row || row.is_total) return false;
            if (hideLocked && isLockedStock(row)) return false;
            if (segMode === "stock" && isOption(row)) return false;
            if (segMode === "option" && !isOption(row)) return false;
            if (!q) return true;
            return [row.symbol, row.display_name, row.name_zh, row.local_symbol, optionName(row)].join(" ").toUpperCase().indexOf(q) >= 0;
          });
          return sorted(list);
        },
        getLiveQuotes: function () { return live; },
        getSelectedSymbol: function () { return posDetailSym || ""; },
        getActiveScope: function () { return activeScope; },
        openDetail: openBooksDetail,
        previewDetailIfOpen: function (sym, info) {
          if (posDetailOpen && posDetailSym !== sym && window.DeskPanel && DeskPanel.previewSharedDetail) {
            posDetailSym = sym;
            DeskPanel.previewSharedDetail(sym, info, buildPositionSeed(sym));
          }
        },
        closeDetailSilently: function () { if (posDetailOpen) closeBooksDetail(); },
        restoreDetailIfAllowed: function () { if (!getInspHidden() && !posDetailOpen && !isNarrowAiBlocking()) openFirstBooksDetail(); },
        syncToolbar: syncToolbar,
        renderTabs: renderTabs,
        renderBody: renderBody,
        syncLines: syncLines
      });
      posGrid.bindEvents();
    }

    bindSplitResize();
  }

  window.DeskBooks = {
    open: open,
    close: close,
    apply: apply,
    onQuotes: applyQuotes,
    refreshSnapshot: refreshSnapshot,
    applyOptimisticOrderMutation: applyOptimisticOrderMutation,
    openDrawer: openTicketPreset,
    positions: positions,
    holdingsHtml: holdingsHtml,
    avgValue: avgValue,
    priceText: priceText,
    chgText: chgText,
    pctPointsText: pctPointsText,
    openColsModal: openColsModal,
    exportCsv: exportCurrentCsv,
    toggleDetail: toggleBooksDetail,
    openBooksDetail: openBooksDetail,
    setDrawer: setDrawer,
    openPlaceDraft: openPlaceDraft,
    openRowActionByKey: function (rk, act) { var m = rk ? source().filter(function (r) { return rowKeyOf(r) === rk; })[0] : null; if (m) openRowTicket(m, act); },
    selectedSymbol: function () { return posDetailSym || ""; },
    stepSelection: function (delta) {
      var tb = $("books-tb");
      if (!tb || !tb.querySelectorAll || (openId !== "positions" && openId !== "orders")) return false;
      var syms = [], seen = {};
      tb.querySelectorAll("tr[data-symbol]").forEach(function (tr) { var s = (!tr.classList || !tr.classList.contains("tot")) ? cleanSymbol(tr.getAttribute("data-symbol")) : ""; if (s && !seen[s]) { seen[s] = 1; syms.push(s); } });
      if (!syms.length) return false;
      var cur = syms.indexOf(posDetailSym), idx = cur < 0 ? (delta >= 0 ? 0 : syms.length - 1) : Math.max(0, Math.min(syms.length - 1, cur + (delta >= 0 ? 1 : -1)));
      var sym = syms[idx], found = source().filter(function (r) { return r && cleanSymbol(r.symbol) === sym; })[0];
      openBooksDetail(sym, { symbol: sym, name: (found && (found.display_name || found.name_zh)) || sym });
      return true;
    },
    syncFollowStars: function () {
      if (openId !== "positions") return;
      if (window.DeskCore && DeskCore.syncStarButtons) DeskCore.syncStarButtons($("books-tb"), "data-bstar", isSymbolFollowed);
    },
    collapseSideForNarrow: function () { if (posDetailOpen) closeBooksDetail(); },
    syncLines: syncLines,
    isGridOn: function () { return !!(posGrid && posGrid.isGridOn()); },
    toggleGridMode: function () { if (posGrid) posGrid.toggleMode(); },
    resizeGridCharts: function () { if (posGrid) posGrid.resizeCharts(); },
    syncProfile: function () { if (openId === "positions") { if (posGrid) posGrid.resetFp(); render(); } },
    setListControl: function (o) { var p = o || {}, bq = $("books-q"), ns; if (p.sortCol !== undefined) { sortState.positions = { key: p.sortDir ? String(p.sortCol) : "", dir: p.sortDir ? Number(p.sortDir) : 0, mode: "val" }; renderHead(); renderBody({ forceReorder: true }); if (posGrid && posGrid.isGridOn()) posGrid.render({ ifChanged: false }); } if (p.clearFilter) { query = ""; if (bq) bq.value = ""; try { localStorage.setItem("ibkr-list-seg:positions", "all"); } catch (_e) {} if (posGrid) posGrid.onSegmentChanged("all"); render(); } if (p.query !== undefined) { query = String(p.query || ""); if (bq) bq.value = query; renderBody(); if (posGrid && posGrid.isGridOn()) posGrid.render({ ifChanged: false }); } if (p.segment) { ns = p.segment === "stock" || p.segment === "option" ? p.segment : "all"; try { localStorage.setItem("ibkr-list-seg:positions", ns); } catch (_e) {} if (posGrid) posGrid.onSegmentChanged(ns); render(); } if (p.group_by && dt()) dt().setState("positions", { group_by: p.group_by === "underlying" ? "underlying" : "flat" }, POS_SCHEMA); if (posGrid) { if (p.view_mode === "grid" || p.view_mode === "table") posGrid.setMode(p.view_mode === "grid"); if (p.grid_layout) posGrid.setLayout(p.grid_layout); if (p.grid_step === "prev" || p.grid_step === "next") posGrid.stepPage(p.grid_step === "prev" ? -1 : 1); else if (p.grid_step === "cycle_layout") posGrid.setLayout("cycle"); if (p.grid_source) posGrid.setSource(p.grid_source); } if (p.detailMode === "open") { if (!posDetailOpen) openFirstBooksDetail(); } else if (p.detailMode === "close") { if (posDetailOpen) closeBooksDetail(); } else if (p.detailMode === "toggle") toggleBooksDetail(); return { ok: true, sort: Object.assign({}, sortState.positions), openId: openId }; },
    setOrdersView: setOrdersView,
    getSortState: function (id) { return Object.assign({}, sortState[id || openId || "positions"] || {}); },
    pageConfig: (wb() && wb().PAGE_CONFIGS) ? wb().PAGE_CONFIGS.positions : null,
    posSchema: POS_SCHEMA,
    ordSchema: ORD_SCHEMA
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bind);
  else bind();
})();
