/* 新面板：左侧图标栏、选股列表、详情栏、命令面板、AI 入口。
   行情订阅、定时器和详情数组走 page-lifecycle.js 的 PageLifecycle。 */
(function () {
  "use strict";

  var METRIC_KEYS = ["pb", "dy", "r5", "r10", "r6m", "ytd", "industry", "pe", "eps", "mcap", "shares", "high52", "low52", "bps", "avg_vol", "sector", "hq", "ceo", "grp", "liq_score", "adv_usd", "spread_pct", "spread_src", "adr20", "atr20", "rvol", "rs", "iv", "iv_rank", "iv_pct"];
  var REPORTS = { reports: 1, returns: 1, risk: 1, pacing: 1, status: 1, help: 1 };
  var PERIODS = (typeof window !== "undefined" && window.DeskChartConfig && window.DeskChartConfig.ALL_PERIODS) || [["intraday", "分时"], ["d5", "5 日"], ["day", "日 K"], ["week", "周 K"], ["month", "月 K"], ["quarter", "季 K"], ["year", "年 K"], ["1min", "1 分"], ["5min", "5 分"], ["15min", "15 分"], ["30min", "30 分"], ["60min", "1 小时"]];
  var PD = typeof window !== "undefined" ? window.DeskPicksData : null;
  var COLS = PD ? PD.COLS : [];
  var PICKS_SCHEMA = PD ? PD.PICKS_SCHEMA : { columns: [], presets: [] };

  var boot = readBoot();
  var rows = boot.rows || [];
  var metrics = {};
  var quotes = {};
  var indices = [];
  var book = null;
  var filters = loadJSON("desk.filters", {});
  var gridOn = loadJSON("desk.view", "list") === "grid";
  var gridLay = loadJSON("desk.gLay", 9);
  var gridPage = 0;
  var gridCells = loadJSON("desk.gCells", null);
  var gridSrc = loadJSON("desk.gSrc", null);
  var _initChartPeriod = (typeof window !== "undefined" && window.DeskChartConfig && window.DeskChartConfig.getPeriod) ? window.DeskChartConfig.getPeriod() : loadJSON("desk.gPeriod", "1min");
  if (!PERIODS.some(function (pair) { return pair[0] === _initChartPeriod; })) _initChartPeriod = "1min";
  var gridPeriod = _initChartPeriod;
  var watch = loadJSON("desk.watch", null);
  if (!watch || !watch.length) watch = (boot.watch || []).slice();
  else (boot.manual_watch || []).forEach(function (sym) {
    if (sym && watch.indexOf(sym) < 0) watch.push(sym);
  });
  var recent = loadJSON("desk.recent", []);
  var navHist = [];
  var navFwd = [];
  var bookOpenPref = loadJSON("desk.bookOpen", false);
  var bookW = loadJSON("desk.bookW", 320);
  var scrState = loadJSON("desk.scr", { source: "picks", onlyRadar: false, onlyNew: false, preset: null, sectors: [], cap: ["", ""], pe: ["", ""], dy: ["", ""], adr20: ["", ""], ivr: ["", ""], spread: ["", ""], rs: ["", ""], liq: ["", ""], mine: [], cg: "概览", sort: { k: "pct", dir: 1 }, page: 0 });
  var screeningCfg = { min_mcap_yi_usd: 100, mega_mcap_yi_usd: 2000, min_adr20_pct: 3, max_spread_pct: 2.5, min_liquidity_score: 6, last_scan_at: "" };
  var scanBusy = false;
  var universeDoc = null;
  var universeBusy = false;
  var universeRadarBusy = false;
  var universeWatchMsg = "";
  var cmdPick = null;
  var viewKey = "";
  var lastOriginHash = "picks";
  var latestSnap = null;
  var suggIdx = 0;
  var suggList = [];
  var bTab = "";
  var dTab = "行情";
  var sPeriod = _initChartPeriod;
  var indicesOn = false;
  var quoteTimer = null;
  var group = window.__DESK_TEST ? "全部" : "关注";
  var query = "";
  var sort = { key: "code", dir: 0, mode: "val" };
  var selected = "";
  var sideHidden = loadJSON("desk.sideHidden", false);
  var gridSideOpen = false;
  var narrowDetailMuted = false, narrowForceSideOpen = false;
  // 简洁看盘：只留报价和走势。完整布局不靠这个开关改结构。
  var stockSimple = loadJSON("desk.stockSimple", false) === true;
  var stockTabSaved = "";
  var navCollapsed = loadJSON("desk.navCollapsed", false) === true;
  var detailW = (window.DeskInspector && DeskInspector.getWidth) ? DeskInspector.getWidth() : loadJSON("desk.detailW", 460);
  function inspHidden() { return (window.DeskInspector && DeskInspector.isSideHidden) ? DeskInspector.isSideHidden() : sideHidden; }
  function setInspHidden(v) { sideHidden = !!v; if (window.DeskInspector && DeskInspector.setSideHidden) DeskInspector.setSideHidden(sideHidden); else saveJSON("desk.sideHidden", sideHidden); }
  function inspWidth() { return (window.DeskInspector && DeskInspector.getWidth) ? DeskInspector.getWidth() : detailW; }
  function setInspWidth(w, persist) { detailW = w; if (window.DeskInspector && DeskInspector.setWidth) detailW = DeskInspector.setWidth(w, persist); else if (persist !== false) saveJSON("desk.detailW", detailW); }
  var cmd = { open: false, idx: 0, list: [] };
  var listScope = null;
  var activeStockScope = null;
  var detailHold = [];
  var quoteSession = null;
  var detailOpenSymbol = "";
  var detailAbort = null;
  var detailWatched = "";
  var rowClickTimer = 0;
  var ROW_CLICK_MS = 450;
  var listScrollTop = 0;

  function $(id) { return document.getElementById(id); }

  function dc() { return (typeof window !== "undefined" && window.DeskCore) || null; }

  function readBoot() {
    var fallback = { rows: [], groups: [], watch: [] };
    if (dc() && dc().readScriptJson) return dc().readScriptJson("desk-boot", fallback);
    var el = $("desk-boot");
    if (!el) return fallback;
    try { return JSON.parse(el.textContent || "{}"); } catch (err) { return fallback; }
  }

  function loadJSON(key, fallback) {
    if (dc() && dc().loadJson) return dc().loadJson(key, fallback);
    try { var raw = localStorage.getItem(key); return raw == null ? fallback : JSON.parse(raw); } catch (err) { return fallback; }
  }

  function saveJSON(key, value) {
    if (dc() && dc().saveJson) { dc().saveJson(key, value); return; }
    try { localStorage.setItem(key, JSON.stringify(value)); } catch (err) {}
  }

  function lifecycle() {
    return window.PageLifecycle;
  }

  function hashPage() {
    var h = (location.hash || "").replace(/^#/, "").split(/[?&/]/)[0];
    if (h === "drafts" || h === "ai-drafts" || h === "place") return "orders";
    if (h) return h;
    var init = document.body ? (document.body.getAttribute("data-initial-page") || "") : "";
    return init || "positions";
  }

  function isListHash(id) {
    return id === "picks" || id === "desk";
  }

  function isBooksHash(id) {
    return id === "positions" || id === "orders";
  }

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function logoHtml(row) {
    if (window.DeskLogos) return DeskLogos.logoHtml(row);
    var sym = String((row && row.symbol) || "");
    return '<span class="lg">' + esc(sym ? sym.slice(0, 1) : "?") + "</span>";
  }

  function dash(value) {
    return value == null || value === "" ? "--" : value;
  }

  function fmtPct(value) {
    if (value == null || value === "" || isNaN(Number(value))) return "--";
    var n = Math.round(Number(value) * 100) / 100;
    if (n === 0) return "0.00%";
    return (n > 0 ? "+" : "-") + Math.abs(n).toFixed(2) + "%";
  }

  function fmtNum(value, digits) {
    if (value == null || value === "" || isNaN(Number(value))) return "--";
    return Number(value).toFixed(digits);
  }

  function fmtChg(value) {
    if (value == null || value === "" || isNaN(Number(value))) return "--";
    var n = Number(value);
    var body = Math.abs(n).toFixed(2);
    if (n > 0) return "+" + body;
    if (n < 0) return "-" + body;
    return body;
  }

  function chHtml(q, tone) {
    return '<span class="ch num ' + tone + '"><span class="ch-amt">' + esc(fmtChg(q.chg)) +
      '</span><span class="ch-pct">' + esc(fmtPct(q.pct)) + "</span></span>";
  }

  function chInner(q) {
    return '<span class="ch-amt">' + esc(fmtChg(q.chg)) + '</span><span class="ch-pct">' + esc(fmtPct(q.pct)) + "</span>";
  }

  function fVol(value) {
    if (value == null || value === "" || isNaN(Number(value))) return "--";
    var n = Number(value);
    if (n >= 1e8) return (n / 1e8).toFixed(2) + " 亿";
    if (n >= 1e4) return (n / 1e4).toFixed(2) + " 万";
    return String(Math.round(n));
  }

  function loadSet(key, fallback) {
    var raw = loadJSON(key, fallback);
    return raw && raw.length ? raw : fallback.slice();
  }

  function clsOf(value) {
    if (value == null || value === "" || isNaN(Number(value))) return "";
    var n = Number(value);
    if (n > 0) return "up";
    if (n < 0) return "down";
    return "";
  }

  function priceTone(q) {
    q = q || {};
    if (q.stale) return "dly";
    var tone = clsOf(q.pct);
    if (q.delayed) tone = (tone + " dly").trim();
    return tone;
  }

  function cellText(row, col) { return PD ? PD.cellText(row, col, metrics, quotes) : "--"; }
  function cellClass(row, col) { return PD ? PD.cellClass(row, col, metrics, quotes) : ""; }
  function derived(row, key) {
    return PD ? PD.derived(row, key, metrics, quotes) : null;
  }
  function picksState() { return PD ? PD.picksState() : { order: [], hidden: [], widths: {} }; }
  function visCols() { return PD ? PD.visCols() : COLS; }
  function sortValue(row, key) { return PD ? PD.sortValue(row, key, metrics, quotes) : null; }
  function rowInGroup(row, name) { return PD ? PD.rowInGroup(row, name) : false; }

  var followState = { symbols: [], rowsMap: {}, ghostOrder: [], loaded: false };
  var latestPositions = [];
  function getPositions() {
    if (latestPositions.length) return latestPositions;
    return (window.DeskBooks && typeof DeskBooks.positions === "function" && DeskBooks.positions()) || [];
  }

  function ensureInitialSelection() {
    if (selected || !isListHash(hashPage()) || stockSymbol()) return;
    var firstPick = visibleRows()[0];
    if (!firstPick) return;
    selected = firstPick.symbol;
    paintSelection();
    if (!effectiveListSideHidden() && detailOpenSymbol !== selected && !rowClickTimer) renderDetail();
  }

  function followCtx() {
    return {
      stockSymbol: stockSymbol, getQuotes: function () { return quotes; }, getGroup: function () { return group; },
      renderTabs: renderTabs, renderBody: renderBody, renderList: renderList, renderGrid: renderGrid,
      getGridOn: function () { return gridOn; }, getGridSourceName: gridSourceName, ensureInitialSelection: ensureInitialSelection,
      syncPresence: syncPresence, isListHash: isListHash, hashPage: hashPage, loadStockAnalysis: loadStockAnalysis,
      loadTodayNews: loadTodayNews, paintBottom: paintBottom, pullQuotes: pullQuotes, loadMetrics: loadMetrics,
      getListScope: function () { return listScope; }, onSnapshot: onSnapshot,
      syncWatch: function (list) { watch = Array.isArray(list) ? list.slice() : []; saveJSON("desk.watch", watch); }
    };
  }

  function followDisplayList() {
    if (window.DeskFollow) return DeskFollow.displayList(followState);
    return followState.symbols.slice();
  }

  function deskBridge() {
    return {
      PERIODS: PERIODS, REPORTS: REPORTS, METRIC_KEYS: METRIC_KEYS,
      getBoot: function () { return boot; }, getRows: function () { return rows; },
      getPositions: getPositions,
      getQuotes: function () { return quotes; }, getMetrics: function () { return metrics; },
      setMetrics: function (v) { metrics = v; }, getStockDetails: function () { return stockDetails; },
      getGroup: function () { return group; }, setGroup: function (v) { group = v; },
      getQuery: function () { return query; }, setQuery: function (v) { query = v || ""; },
      getSort: function () { return sort; }, getSelected: function () { return selected; },
      setSelected: function (v) { selected = v || ""; }, getFollowState: function () { return followState; },
      getFollowSymbols: function () { return followState.symbols; }, getWatch: function () { return watch; },
      getRecent: function () { return recent; }, setRecent: function (v) { recent = v; },
      getCmd: function () { return cmd; }, getCmdPick: function () { return cmdPick; },
      setCmdPick: function (v) { cmdPick = v; }, getDTab: function () { return dTab; },
      setDTab: function (v) { dTab = v; }, setBook: function (v) { book = v; },
      getSharedDetailSym: function () { return sharedDetailSym; }, setSharedDetailSym: function (v) { sharedDetailSym = v || ""; },
      getSharedDetailRow: function () { return sharedDetailRow; }, setSharedDetailRow: function (v) { sharedDetailRow = v || null; },
      getDetailHome: function () { return detailHome; }, setDetailHome: function (v) { detailHome = v; },
      getDetailOpenSymbol: function () { return detailOpenSymbol; }, setDetailOpenSymbol: function (v) { detailOpenSymbol = v; },
      setDetailHold: function (v) { detailHold = v; }, setListScrollTop: function (v) { listScrollTop = v; },
      getTodayNewsFeed: function () { return todayNewsFeed; }, setTodayNewsFeed: function (v) { todayNewsFeed = v; },
      getTodayNewsLoading: function () { return todayNewsLoading; }, setTodayNewsLoading: function (v) { todayNewsLoading = !!v; },
      getAnalysisCtrl: function () { return analysisCtrl; }, setAnalysisCtrl: function (v) { analysisCtrl = v; },
      getStockSimple: function () { return stockSimple; }, getStockSideHidden: function () { return narrowDetailMuted || (!narrowForceSideOpen && inspHidden()); },
      setStockSideHidden: function (v) { narrowDetailMuted = !!v; }, getStockDetailW: function () { return inspWidth(); },
      getSPeriod: function () { return (window.DeskChartConfig && DeskChartConfig.getPeriod) ? DeskChartConfig.getPeriod() : sPeriod; }, setSPeriod: function (v) { sPeriod = gridPeriod = v; if (window.DeskChartConfig) DeskChartConfig.setPeriod(v); else saveJSON("desk.gPeriod", v); },
      getActiveStockScope: function () { return activeStockScope; }, setActiveStockScope: function (v) { activeStockScope = v; },
      getListScope: function () { return listScope; }, setListScope: function (v) { listScope = v; },
      getViewKey: function () { return viewKey; }, setViewKey: function (v) { viewKey = v; },
      getOriginHash: function () { return lastOriginHash || "picks"; },
      setOriginHash: function (v) { if (v && v !== "stock") lastOriginHash = v; },
      getRowClickTimer: function () { return rowClickTimer; },
      getGridOn: function () { return gridOn; }, getGridSrc: function () { return gridSrc; },
      setGridSrc: function (v) { gridSrc = v; }, getGridCells: function () { return gridCells; },
      setGridCells: function (v) { gridCells = v; }, getGridLay: function () { return gridLay; },
      getGridPage: function () { return gridPage; }, setGridPage: function (v) { gridPage = v; },
      getScrState: function () { return scrState; }, setScrState: function (v) { scrState = v; },
      getScreeningCfg: function () { return screeningCfg; }, setScreeningCfg: function (v) { screeningCfg = v; },
      getUniverseDoc: function () { return universeDoc; },
      isUniverseBusy: function () { return universeBusy; },
      isUniverseRadarBusy: function () { return universeRadarBusy; },
      getUniverseWatchMsg: function () { return universeWatchMsg; },
      fetchUniverse: fetchUniverse, runUniverseRadarScan: runUniverseRadarScan,
      isScanBusy: function () { return scanBusy; }, setScanBusy: function (v) { scanBusy = !!v; },
      getNarrowDetailMuted: function () { return narrowDetailMuted; }, setNarrowDetailMuted: function (v) { narrowDetailMuted = !!v; },
      setGridSideOpen: function (v) { gridSideOpen = !!v; },
      isNarrowViewport: isNarrowViewport, isFloatingAI: isFloatingAI, effectiveListSideHidden: effectiveListSideHidden,
      isListHash: isListHash, isBooksHash: isBooksHash, hashPage: hashPage, stockSymbol: stockSymbol,
      followDisplayList: followDisplayList, passFilter: passFilter, rowInGroup: rowInGroup, sortValue: sortValue,
      picksState: picksState, visCols: visCols, colWidth: colWidth, colStyle: colStyle, cellText: cellText, cellClass: cellClass,
      priceTone: priceTone, logoHtml: logoHtml, fmtNum: fmtNum, fmtChg: fmtChg, fmtPct: fmtPct, fVol: fVol,
      chHtml: chHtml, chInner: chInner, sessionLine: sessionLine, saveJSON: saveJSON, lifecycle: lifecycle,
      visibleRows: visibleRows, gridUniverse: gridUniverse, renderList: renderList, renderBody: renderBody,
      renderDetail: renderDetail, renderGrid: renderGrid, renderScreener: renderScreener, renderStatus: renderStatus,
      renderStock: renderStock, paintDetailFacts: paintDetailFacts, openDetail: openDetail, closeDetail: closeDetail,
      paintTabs: paintTabs, paintTabInto: paintTabInto,
      detailCtx: detailCtx, detailModuleCtx: detailModuleCtx, detailStill: detailStill, fillStockPane: fillStockPane, fillStockSide: fillStockSide,
      paintTopQuick: paintTopQuick, paintBook: paintBook, syncSide: syncSide, clampDetailPaneW: clampDetailPaneW,
      applyStockWatch: applyStockWatch, abortDetailFetch: abortDetailFetch, releaseDetailWatch: releaseDetailWatch,
      abortBottomFetch: abortBottomFetch, pullQuotes: pullQuotes, paintOhlc: paintOhlc, loadChart: loadChart,
      redrawZoomedChart: redrawZoomedChart, scheduleChartResize: scheduleChartResize, paintBottom: paintBottom,
      loadMetrics: loadMetrics, loadStockAnalysis: loadStockAnalysis, syncPresence: syncPresence, rememberListScroll: rememberListScroll,
      restoreListScroll: restoreListScroll, clearDeskCaches: clearDeskCaches, select: select,
      openListedStock: openListedStock, toggleAI: toggleAI, toggleWatch: toggleWatch,
      toCustomGrid: toCustomGrid, renderTabs: renderTabs, toggleStockWatch: toggleStockWatch,
      toggleSide: toggleSide, setBookOpenPref: function (v) { bookOpenPref = !!v; },
      switchStockTab: switchStockTab, toggleBTab: function (v) { bTab = bTab === v ? "" : v; },
      handleBottomAction: handleBottomAction, loadTodayNews: loadTodayNews,
      setTodayNewsFilter: function (v) { todayNewsFilter = v; },
      moveFollowSymbol: moveFollowSymbol, toggleFollowSymbol: toggleFollowSymbol,
      clearRowClickTimer: function () { clearTimeout(rowClickTimer); rowClickTimer = 0; },
      openCmd: openCmd, replaceGridCell: replaceGridCell, bindGridDrag: bindGridDrag, rowForSymbol: rowForSymbol
    };
  }

  function visibleRows() { return PD && PD.visibleRows ? PD.visibleRows(deskBridge()) : rows; }
  function renderTabs() { if (PD && PD.renderTabs) PD.renderTabs(deskBridge()); }
  function passFilter(row) { return PD ? PD.passFilter(row, quotes, filters) : true; }
  function colWidth(col, st) { return PD ? PD.colWidth(col, st, group) : (col.w || 100); }
  function colStyle(col, left, wArg) { return PD ? PD.colStyle(col, left, wArg, null, group) : ""; }
  function renderHead() { if (PD && PD.renderHead) PD.renderHead(deskBridge()); }
  function renderBody() { if (PD && PD.renderBody) PD.renderBody(deskBridge()); }
  function renderList() { renderTabs(); renderHead(); renderBody(); renderGrid(); }

  function isNarrowViewport() {
    if (window.DeskDetail && DeskDetail.isNarrowSplit) return DeskDetail.isNarrowSplit();
    return typeof window !== "undefined" && Number(window.innerWidth) > 0 && Number(window.innerWidth) < 1280;
  }

  function effectiveListSideHidden() {
    if (narrowDetailMuted) return true;
    if (narrowForceSideOpen) return false;
    if (gridOn && !window.__DESK_TEST) return !gridSideOpen;
    return inspHidden();
  }

  function sideShown() {
    if (narrowDetailMuted) return false;
    if (narrowForceSideOpen) return stockSymbol() ? true : !!selected;
    if (stockSymbol()) return !inspHidden();
    if (gridOn && !window.__DESK_TEST) return gridSideOpen && !!selected;
    if (inspHidden()) return false;
    return !!selected;
  }

  function syncSide() {
    var label = sideShown() ? "隐藏" : "显示";
    document.querySelectorAll(".sidebtn[data-side]").forEach(function (btn) {
      btn.setAttribute("data-tip", label);
      btn.setAttribute("aria-label", label);
    });
    var tip = $("tipx");
    if (tip && tip.classList.contains("on") && tip._for && tip._for.matches(".sidebtn[data-side]")) showTip(tip._for);
  }

  function applyNav() {
    if (window.DeskNav && DeskNav.applyNav) {
      DeskNav.applyNav({ getNavCollapsed: function () { return navCollapsed; }, showTip: showTip });
      return;
    }
    var root = document.documentElement;
    if (root && root.classList) {
      if (navCollapsed) root.classList.add("nav-collapsed");
      else root.classList.remove("nav-collapsed");
    }
  }

  function toggleNav() {
    navCollapsed = !navCollapsed;
    saveJSON("desk.navCollapsed", navCollapsed);
    applyNav();
    scheduleChartResize();
  }

  function isFloatingAI(mask) { return !!(mask && mask.getAttribute && mask.getAttribute("data-ai-layout") === "floating"); }
  function hideAiIfNarrow() { var m = isNarrowViewport() ? $("ai-mask") : null; if (m && !m.hidden && !isFloatingAI(m)) toggleAI(false); }

  function toggleSide() {
    narrowForceSideOpen = false;
    var sym = stockSymbol();
    if (sym) {
      var showStock = narrowDetailMuted ? true : inspHidden();
      narrowDetailMuted = false;
      setInspHidden(!showStock);
      if (showStock) hideAiIfNarrow();
      fillStockSide(rows.filter(function (item) { return item.symbol === sym; })[0] || { symbol: sym, name: sym });
      syncSide(); scheduleChartResize(); return;
    }
    if (gridOn && !window.__DESK_TEST) {
      gridSideOpen = !sideShown();
      if (gridSideOpen) {
        narrowDetailMuted = false;
        hideAiIfNarrow();
        if (!selected) { var gList = visibleRows(); if (gList.length) { selected = gList[0].symbol; paintSelection(); } }
      }
      renderDetail(); scheduleChartResize(); return;
    }
    var show = narrowDetailMuted ? true : !sideShown();
    narrowDetailMuted = false;
    setInspHidden(!show);
    if (show) {
      hideAiIfNarrow();
      if (!selected) { var list = visibleRows(); if (list.length) { selected = list[0].symbol; renderBody(); } }
    }
    renderDetail(); scheduleChartResize();
  }

  function setStockSimpleClass(on) {
    var root = document.documentElement;
    if (root && root.classList) root.classList.toggle("stock-simple", !!on);
    if (document.body && document.body.classList) document.body.classList.toggle("stock-simple", !!on);
  }

  function resizeStockChart() {
    if (!stockSymbol()) return;
    var el = $("big-chart");
    if (!el || el.isConnected === false || !el._bars || !el._bars.length) return;
    if (window._sTab && window._sTab !== "图表") return;
    el._box = chartBox(el);
    if (el._fullBars && el._fullBars.length) redrawZoomedChart(el);
    else drawChart(el, el._bars, el._chartMeta || {}, el._box);
  }

  function resizeVisibleCharts() {
    resizeStockChart();
    if (gridOn && window.DeskChart && DeskChart.redrawGridChart) {
      document.querySelectorAll("#grid .gc").forEach(function (cell) {
        var sym = cell.getAttribute("data-symbol");
        if (sym) DeskChart.redrawGridChart(sym);
      });
    }
    if (window.DeskBooks && DeskBooks.resizeGridCharts) DeskBooks.resizeGridCharts();
  }

  function scheduleChartResize() {
    if (window.requestAnimationFrame) window.requestAnimationFrame(resizeVisibleCharts);
    else resizeVisibleCharts();
  }

  function applyStockWatch() {
    var on = stockSimple === true && !!stockSymbol();
    setStockSimpleClass(on);
    var btn = $("s-watch");
    if (btn) {
      var label = stockSimple ? "完整" : "简洁";
      btn.textContent = label;
      btn.setAttribute("aria-pressed", stockSimple ? "true" : "false");
      btn.setAttribute("aria-label", label);
      btn.classList.toggle("on", stockSimple === true);
    }
    if (window.requestAnimationFrame) window.requestAnimationFrame(resizeStockChart);
    else resizeStockChart();
  }

  function toggleStockWatch() {
    var sym = stockSymbol();
    if (!stockSimple && window._sTab && window._sTab !== "图表") stockTabSaved = window._sTab;
    stockSimple = !stockSimple;
    saveJSON("desk.stockSimple", stockSimple);
    if (stockSimple) {
      if (window._sTab !== "图表") {
        window._sTab = "图表";
        if (sym) { renderStock(sym); return; }
      }
    } else if (stockTabSaved && STOCK_PANE_TABS.indexOf(stockTabSaved) >= 0) {
      var back = stockTabSaved;
      stockTabSaved = "";
      if (back !== "图表") {
        window._sTab = back;
        if (sym) { renderStock(sym); return; }
      }
    } else stockTabSaved = "";
    applyStockWatch();
    if (sym) paintStockHead(sym);
  }

  var tipFor = null;
  var tipTimer = 0;
  function tipGap() {
    var raw = getComputedStyle(document.documentElement).getPropertyValue("--tip-gap");
    var n = parseFloat(raw);
    return isNaN(n) ? 8 : n;
  }
  function showTip(el) {
    var tip = $("tipx");
    if (!tip || !el) return;
    tipFor = el;
    tip._for = el;
    tip.textContent = el.getAttribute("data-tip") || "";
    tip.classList.add("on");
    var rect = el.getBoundingClientRect();
    var width = tip.offsetWidth;
    var height = tip.offsetHeight || 26;
    var gap = tipGap();
    var topPos = rect.bottom + gap;
    if (topPos + height > window.innerHeight - 4 && rect.top - height - gap >= 4) topPos = rect.top - height - gap;
    tip.style.left = Math.max(4, Math.min(window.innerWidth - width - 4, rect.left + rect.width / 2 - width / 2)) + "px";
    tip.style.top = topPos + "px";
  }
  function hideTip() {
    clearTimeout(tipTimer);
    tipFor = null;
    var tip = $("tipx");
    if (tip) tip.classList.remove("on");
  }

  function clampDetailPaneW(desired, el, minLeft) {
    if (window.DeskDetail) return DeskDetail.clampDetailPaneW(desired, el, minLeft);
    var base = Math.max(260, Number(desired) || 440);
    if (!el) return base;
    var parent = el.parentElement || el.parentNode;
    var parentW = parent && parent.clientWidth ? parent.clientWidth : 0;
    if (parentW <= 0) return base;
    return Math.max(260, Math.min(Math.max(260, parentW - (minLeft || 300)), base));
  }

  function syncDetailWidths() {
    var w = inspWidth();
    var dEl = $("detail");
    if (sharedDetailSym && $("books-side") && $("books-side").classList && $("books-side").classList.contains("on")) {
      var bSide = $("books-side");
      if (bSide.style) bSide.style.width = clampDetailPaneW(w, bSide, 320) + "px";
      if (dEl && dEl.style) dEl.style.width = "100%";
    } else if (dEl && dEl.classList && dEl.classList.contains("on") && dEl.style) {
      dEl.style.width = clampDetailPaneW(w, dEl, 320) + "px";
    }
    var sEl = $("s-detail");
    if (sEl && sEl.classList && sEl.classList.contains("on") && sEl.style) {
      sEl.style.width = clampDetailPaneW(w, sEl, 300) + "px";
    }
  }

  var detailHome = null;
  var sharedDetailSym = "";
  var sharedDetailRow = null;

  function paintSharedDetailQuote() { if (window.DeskStockView) DeskStockView.paintSharedDetailQuote(deskBridge()); }

  var SCR_SCHEMA = (window.DeskGrid && DeskGrid.SCR_SCHEMA) || { columns: [], presets: [] };

  if (window.DeskTable) {
    DeskTable.register("picks", PICKS_SCHEMA);
    DeskTable.subscribe("picks", function () {
      if (typeof renderList === "function") renderList();
    });
    DeskTable.register("screener", SCR_SCHEMA);
    DeskTable.subscribe("screener", function () {
      if (hashPage() === "screener") renderScreener({ liveOnly: true });
    });
  }

  function mountSharedDetail(sym, containerEl, fallbackRow, seedQuote, opts) { if (window.DeskStockView) DeskStockView.mountSharedDetail(sym, containerEl, fallbackRow, seedQuote, deskBridge(), opts); }
  function previewSharedDetail(sym, fallbackRow, seedQuote) { if (window.DeskStockView) DeskStockView.previewSharedDetail(sym, fallbackRow, seedQuote, deskBridge()); }
  function updateSharedDetailQuote(sym, q) { if (window.DeskStockView) DeskStockView.updateSharedDetailQuote(sym, q, deskBridge()); }
  function updateSharedDetailBook(nextBook) { if (window.DeskStockView) DeskStockView.updateSharedDetailBook(nextBook, deskBridge()); }
  function restoreSharedDetail() { if (window.DeskStockView) DeskStockView.restoreSharedDetail(deskBridge()); }

  function rowForSymbol(sym) {
    if (!sym) return null;
    var u = String(sym).trim().toUpperCase();
    var hit = rows.filter(function (item) { return item && item.symbol === u; })[0]
      || visibleRows().filter(function (item) { return item && item.symbol === u; })[0];
    if (hit) return hit;
    var fr = followState && followState.rowsMap ? followState.rowsMap[u] : null;
    return fr ? { symbol: u, name: fr.name || fr.long_name || u, group: "关注", extra: [], held: false } : (isListHash(hashPage()) ? { symbol: u, name: u } : null);
  }
  function rightPaneSymbol() {
    var sym = stockSymbol();
    if (sym) return sym;
    var page = hashPage();
    return isBooksHash(page) ? (sharedDetailSym || "") : (isListHash(page) && !effectiveListSideHidden() && selected ? selected : "");
  }

  function renderDetail() {
    var el = $("detail");
    var split = $("splitD");
    if (!el) return;
    if (sharedDetailSym && detailHome && el.parentNode !== detailHome.parent) return;
    if (!selected || effectiveListSideHidden()) {
      el.classList.remove("on");
      if (split) split.hidden = true;
      closeDetail();
      paintBook();
      syncSide();
      return;
    }
    var row = rowForSymbol(selected);
    if (!row) return;
    if (el.setAttribute) el.setAttribute("data-sym", row.symbol);
    el.classList.add("on");
    if (split) split.hidden = false;
    el.style.width = clampDetailPaneW(inspWidth(), el, 320) + "px";
    var q = quotes[row.symbol] || {}, tone = priceTone(q), head = $("desk-detail-head");
    var posHtml = (window.DeskDetail && DeskDetail.holdingBadgeHtml) ? DeskDetail.holdingBadgeHtml(row.symbol, getPositions()) : "";
    if (head) syncDeskHead(head, row, q, tone, posHtml);
    var slot = $("desk-ticket-slot");
    if (slot) slot.innerHTML = "";
    paintDetailFacts(row);
    openDetail(row.symbol, { fromKey: lastSelectFromKey });
    paintTabs(row);
    if (window.DeskInspector) {
      if (DeskInspector.syncInspectorForSymbol) DeskInspector.syncInspectorForSymbol(row.symbol);
      else if (DeskInspector.syncActiveSymbol) DeskInspector.syncActiveSymbol(row.symbol);
    }
    paintBook();
    syncSide();
  }

  function syncDeskHead(headEl, row, q, tone, posHtml) {
    var topHtml = logoHtml(row) + '<span class="n">' + esc(row.name || row.symbol) + '</span><span class="c">' + esc(row.symbol) + "</span>";
    var pxText = q.last == null ? "--" : fmtNum(q.last, 2);
    if (window.DeskInspector && DeskInspector.syncHeader) {
      DeskInspector.syncHeader(headEl, { symbol: row.symbol, topHtml: topHtml, pxText: pxText, tone: tone, chHtml: chHtml(q, tone), quote: q, holdingHtml: posHtml });
    } else {
      headEl.innerHTML = '<div class="dh-top">' + topHtml + '</div><div class="dp"><span class="px num ' + tone + '">' + esc(pxText) + "</span>" + chHtml(q, tone) + posHtml + "</div>";
    }
  }

  function sessionLine(q) {
    if (!window.DeskLongbridge) return "";
    return DeskLongbridge.sessionHtml(q || {}, quoteSession || {});
  }

  function detailCtx(row) {
    return {
      symbol: row.symbol,
      quote: quotes[row.symbol] || {},
      metrics: metrics[row.symbol] || {},
      session: quoteSession || {},
      book: book,
      stockDetail: stockDetails[row.symbol] || null,
      positions: getPositions()
    };
  }

  function abortDetailFetch() {
    if (!detailAbort) return;
    try { detailAbort.abort(); } catch (err) {}
    detailAbort = null;
  }

  function releaseDetailWatch() {
    var symbol = detailWatched;
    if (!symbol) return;
    detailWatched = "";
    var wTok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
    fetch("/api/stock/watch?symbol=" + encodeURIComponent(symbol), {
      method: "DELETE",
      credentials: "same-origin",
      headers: wTok ? { "X-CSRF-Token": wTok } : undefined,
      keepalive: true
    }).catch(function () {});
  }

  function beginDetailFetch() {
    abortDetailFetch();
    detailAbort = window.AbortController ? new AbortController() : null;
    return detailAbort;
  }

  function paintDetailFacts(row) { if (window.DeskDetail && DeskDetail.paintDetailFacts) DeskDetail.paintDetailFacts(row, deskBridge()); }

  function detailModuleCtx() {
    return {
      watchDetailSymbol: function (symbol) {
        if (detailWatched && detailWatched !== symbol) releaseDetailWatch();
        detailWatched = symbol;
      },
      beginDetailFetch: beginDetailFetch,
      detailStill: detailStill,
      getDTab: function () { return dTab; },
      getRows: function () { return rows; },
      getQuotes: function () { return quotes; },
      getMetrics: function () { return metrics; },
      getStockDetails: function () { return stockDetails; },
      onStockMerged: function (sym) {
        if (window.DeskTable && DeskTable.ingestQuotes && quotes[sym]) DeskTable.ingestQuotes({ quote_ts: Number(quotes[sym].quote_ts || 0), rows: [quotes[sym]] }, quotes);
        if (stockSymbol() === sym) {
          paintStockHead(sym);
          var row = rows.filter(function (item) { return item.symbol === sym; })[0] || { symbol: sym, name: sym };
          paintDetailFacts(row);
          var side = $("s-detail");
          if (side) {
            var sBody = $("s-detail-body");
            if (sBody && dTab === "行情") paintTabInto(row, sBody);
          }
          if (window._sTab && window._sTab !== "图表" && window._sTab !== "期权链") fillStockPane(sym);
        } else if (sym === sharedDetailSym && isBooksHash(hashPage()) && !stockSymbol()) {
          paintSharedDetailQuote();
        } else if (sym === selected && isListHash(hashPage()) && !stockSymbol() && !effectiveListSideHidden()) {
          var lRow = rowForSymbol(sym);
          if (lRow) {
            paintDetailFacts(lRow);
            if (dTab === "行情") paintTabInto(lRow, $("desk-detail-body"));
          }
        }
        if (gridOn) {
          var gSpan = document.querySelector('#grid .gc[data-symbol="' + sym + '"] [data-gp]');
          if (gSpan) {
            var gq = quotes[sym] || {};
            gSpan.textContent = gq.last == null ? "--" : fmtNum(gq.last, 2) + " (" + fmtPct(gq.pct) + ")";
            gSpan.className = "num " + priceTone(gq);
          }
        }
      }
    };
  }

  function detailStill(symbol) {
    if (symbol === stockSymbol()) return true;
    if (symbol === sharedDetailSym && isBooksHash(hashPage()) && !stockSymbol()) return true;
    return !!(symbol === selected && isListHash(hashPage()) && !stockSymbol());
  }

  function paintTabInto(row, body) { if (window.DeskDetail && DeskDetail.paintTabInto) DeskDetail.paintTabInto(row, body, deskBridge()); }
  function paintTabs(row) { if (window.DeskDetail && DeskDetail.paintTabs) DeskDetail.paintTabs(row, deskBridge()); }

  function bookWanted() {
    if ((quoteSession && quoteSession.closed) || (document.documentElement && document.documentElement.getAttribute("data-market-closed") === "1")) return false;
    if (stockSymbol() || sharedDetailSym) return true;
    return !!(isListHash(hashPage()) && selected && !effectiveListSideHidden());
  }

  function bookHasRows() {
    return !!(book && book.available && ((book.asks && book.asks.length) || (book.bids && book.bids.length) || (book.ticks && book.ticks.length)));
  }

  function bookShown() {
    return bookWanted() && bookHasRows();
  }

  function paintBook() {
    [$("desk-book"), $("s-book")].forEach(function (host) {
      if (!host) return;
      host.hidden = true;
      host.classList.remove("on");
      host.innerHTML = "";
    });
    [$("book-rail"), $("s-book-rail"), $("splitB"), $("s-split-b")].forEach(function (node) {
      if (node) node.hidden = true;
    });
  }

  function openDetail(symbol, opts) { if (window.DeskDetail && DeskDetail.openDetail) DeskDetail.openDetail(symbol, deskBridge(), opts); }

  function closeDetail() {
    detailOpenSymbol = "";
    lifecycle().closeView("desk-detail");
    detailHold.length = 0;
    var slot = $("desk-ticket-slot");
    if (slot) slot.innerHTML = "";
  }

  function paintSelection() { if (window.DeskDetail && DeskDetail.paintSelection) DeskDetail.paintSelection(selected); }
  function rememberListScroll() { var wrap = $("desk-tablewrap"); if (wrap) listScrollTop = wrap.scrollTop || 0; }
  function restoreListScroll() { var wrap = $("desk-tablewrap"); if (wrap) wrap.scrollTop = listScrollTop || 0; }
  function scrollSelectedIntoView() { if (window.DeskDetail && DeskDetail.scrollSelectedIntoView) DeskDetail.scrollSelectedIntoView(deskBridge()); }

  function commitSelection(symbol, expandIfHidden) {
    if (!symbol || symbol !== selected || stockSymbol()) return;
    if (!isListHash(hashPage())) return;
    if (expandIfHidden && effectiveListSideHidden()) {
      if (narrowDetailMuted) narrowDetailMuted = false;
      else if (gridOn && !window.__DESK_TEST) gridSideOpen = true;
      else setInspHidden(false);
    }
    if (effectiveListSideHidden()) return;
    renderDetail();
    syncPresence();
    scheduleChartResize();
  }

  function openListedStock(symbol) {
    if (!symbol) return;
    clearTimeout(rowClickTimer);
    rowClickTimer = 0;
    selected = symbol;
    paintSelection();
    rememberListScroll();
    closeDetail();
    location.hash = "stock/" + symbol;
  }

  var lastSelectFromKey = false;
  function select(symbol, opts) {
    opts = opts || {};
    if (!symbol) return;
    var same = symbol === selected;
    lastSelectFromKey = !!opts.fromKey;
    selected = symbol;
    // 单击不能整表 innerHTML。刚点中的那一行会被拆掉，浏览器要求两次点击落在同一个元素上才派发 dblclick，双击就进不了个股页。
    paintSelection();
    if (opts.fromKey) scrollSelectedIntoView();
    if (!same && !opts.now && !effectiveListSideHidden() && !opts.fromInit && window.DeskDetail && DeskDetail.paintPreview) DeskDetail.paintPreview(symbol, deskBridge());
    var needExpand = !opts.fromInit && effectiveListSideHidden();
    if (same && detailOpenSymbol === symbol && !needExpand) return;
    if (opts.now) {
      clearTimeout(rowClickTimer);
      rowClickTimer = 0;
      commitSelection(symbol, needExpand);
      return;
    }
    // 高亮立刻变。详情、展开与订阅等双击判定过去再做，避免双击先多发一轮单击请求或破坏原行 DOM。
    clearTimeout(rowClickTimer);
    rowClickTimer = setTimeout(function () {
      rowClickTimer = 0;
      commitSelection(symbol, needExpand);
    }, ROW_CLICK_MS);
  }

  function renderStatus() { if (PD && PD.renderStatus) PD.renderStatus(); }

  var metricsSig = null;
  function loadMetrics(sc) {
    if (!window.fetch) return;
    var ctrl = window.AbortController ? new AbortController() : null;
    if (ctrl && sc && sc.track) sc.track(function () { ctrl.abort(); });
    var opts = ctrl ? { credentials: "same-origin", signal: ctrl.signal } : { credentials: "same-origin" };
    fetch("/api/picks/metrics", opts).then(function (res) { return res.ok ? res.json() : null; }).then(function (body) {
      if (!body || !body.rows) return;
      if (body.screening && typeof body.screening === "object") screeningCfg = Object.assign({}, screeningCfg, body.screening);
      var nextM = {};
      body.rows.forEach(function (row) {
        if (!row || !row.symbol) return;
        var item = {};
        METRIC_KEYS.forEach(function (key) { item[key] = row[key] == null ? null : row[key]; });
        nextM[row.symbol] = item;
      });
      var sig = ""; try { sig = JSON.stringify(nextM); } catch (_e) {}
      var unchanged = !!(sig && metricsSig !== null && sig === metricsSig);
      metrics = nextM; metricsSig = sig;
      var cache = lifecycle().cache("desk-metrics", 12);
      Object.keys(metrics).forEach(function (sym) { cache.set(sym, metrics[sym]); });
      if (window.DeskTable && DeskTable.ingestMetrics) DeskTable.ingestMetrics(metrics);
      if (unchanged) return;
      renderBody();
      if (hashPage() === "screener") renderScreener({ liveOnly: true });
      if (selected) renderDetail();
      else if (sharedDetailSym && isBooksHash(hashPage()) && !stockSymbol()) paintSharedDetailQuote();
      if (stockSymbol()) refreshStockFacts(stockSymbol());
    }).catch(function () {});
  }

  var stockDetails = {};
  var analysisCtrl = null;
  var todayNewsFeed = null;
  var todayNewsLoading = false;
  var todayNewsFilter = "all";

  function loadTodayNews(sym, force) { if (window.DeskStockView) DeskStockView.loadTodayNews(sym, force, deskBridge()); }
  function abortAnalysisFetch() { if (window.DeskStockView) DeskStockView.abortAnalysisFetch(deskBridge()); }
  function applyStockDetailData(sym, data) { if (window.DeskStockView) DeskStockView.applyStockDetailData(sym, data, deskBridge()); }
  function loadStockAnalysis(sym) { if (window.DeskStockView) DeskStockView.loadStockAnalysis(sym, deskBridge()); }
  var STOCK_PANE_TABS = (window.DeskStockView && DeskStockView.STOCK_PANE_TABS) || ["图表", "期权链", "今日", "财务", "估值", "档案", "简况"];
  function writeStockTabs() { return window.DeskStockView ? DeskStockView.writeStockTabs() : STOCK_PANE_TABS.slice(); }
  function refreshStockFacts(sym) { if (window.DeskStockView) DeskStockView.refreshStockFacts(sym, deskBridge()); }

  function stockSymbol() {
    var raw = (location.hash || "").replace(/^#/, "");
    var parts = raw.split(/[/?]/);
    if (parts[0] !== "stock" || !parts[1]) return "";
    try { return decodeURIComponent(parts[1]).toUpperCase(); } catch (err) { return ""; }
  }

  function clearDeskCaches(keepSymbol, quotesOnly) {
    book = null;
    if (quotesOnly === "nav") { var bc = lifecycle().cache("desk-book", 12); if (bc && bc.clear) bc.clear(); return; }
    var keep = keepSymbol ? [keepSymbol] : [];
    getPositions().forEach(function (p) { if (p && p.symbol) keep.push(p.symbol); });
    if (quotesOnly) visibleRows().forEach(function (r) { if (r && r.symbol) keep.push(r.symbol); });
    if (window.DeskTable && DeskTable.clearQuotes) DeskTable.clearQuotes(keep, quotes);
    else { var kept = keepSymbol && quotes[keepSymbol] ? quotes[keepSymbol] : null; quotes = {}; if (kept) quotes[keepSymbol] = kept; }
    if (!quotesOnly) { metrics = {}; metricsSig = null; }
    (quotesOnly ? ["desk-quotes", "desk-book"] : ["desk-quotes", "desk-metrics", "desk-book"]).forEach(function (n) { var c = lifecycle().cache(n, 12); if (c && c.clear) c.clear(); });
  }

  function syncChrome() { if (window.DeskNav && DeskNav.syncChrome) DeskNav.syncChrome(deskBridge()); }

  function viewportSymbols() {
    var out = [];
    function add(sym) { if (sym && out.indexOf(sym) < 0) out.push(sym); }
    add(selected);
    if (gridOn) {
      gridPageList().list.forEach(function (row) { add(row.symbol); });
      return out;
    }
    var wrap = $("desk-tablewrap");
    if (!wrap) return visibleRows().slice(0, 40).map(function (row) { return row.symbol; });
    var top = wrap.scrollTop;
    var bot = top + wrap.clientHeight;
    wrap.querySelectorAll("tr[data-symbol]").forEach(function (tr) {
      if (tr.offsetTop + tr.offsetHeight < top - 40) return;
      if (tr.offsetTop > bot + 40) return;
      add(tr.getAttribute("data-symbol"));
    });
    if (!out.length) visibleRows().slice(0, 40).forEach(function (row) { add(row.symbol); });
    return out.slice(0, 40);
  }

  function wsLive() { return !!(window.__PANEL_LIVE && window.__PANEL_LIVE.isWsReady && window.__PANEL_LIVE.isWsReady() && !window.__DESK_TEST); }

  function presencePayload(active, symbols, bookSym) {
    var tid = window.__DESK_TAB_ID || (window.__DESK_TAB_ID = "t_" + Math.random().toString(36).slice(2, 10) + "_" + Date.now().toString(36));
    return { active: !!active, symbols: symbols || [], indices: indicesOn, book: bookSym || "", tab_id: tid };
  }

  function postPresence(payload, useBeacon) {
    if (useBeacon) { lastPresenceKey = ""; lastPresenceAt = 0; }
    var pTok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
    var json = JSON.stringify(payload);
    var bJson = pTok ? JSON.stringify(Object.assign({ csrf_token: pTok }, payload)) : json;
    if (useBeacon && navigator.sendBeacon && navigator.sendBeacon("/api/picks/presence", new Blob([bJson], { type: "application/json" }))) return;
    var opts = { method: "POST", credentials: "same-origin", headers: pTok ? { "Content-Type": "application/json", "X-CSRF-Token": pTok } : { "Content-Type": "application/json" }, body: json };
    if (useBeacon) opts.keepalive = true;
    return fetch("/api/picks/presence", opts);
  }

  var PICKS_GRACE_MS = 60000, lastListSymbols = [], picksGraceTimer = null, lastPresenceKey = "", lastPresenceAt = 0;

  function clearPicksGrace() {
    if (picksGraceTimer) {
      clearTimeout(picksGraceTimer);
      picksGraceTimer = null;
    }
  }

  function syncPresence(expireGrace) {
    var sym = stockSymbol();
    if (!sym && isBooksHash(hashPage())) {
      if (expireGrace || window.__DESK_TEST) { clearPicksGrace(); lastListSymbols = []; }
      else if (lastListSymbols.length && !picksGraceTimer) {
        picksGraceTimer = setTimeout(function () { picksGraceTimer = null; lastListSymbols = []; syncPresence(true); }, PICKS_GRACE_MS);
      }
      return (window.DeskBooks && typeof DeskBooks.syncLines === "function" && DeskBooks.syncLines()) || Promise.resolve(null);
    }
    var list = isListHash(hashPage()) && !sym;
    var symbols;
    if (list) {
      clearPicksGrace();
      symbols = viewportSymbols();
      lastListSymbols = symbols.slice();
    } else {
      var base = sym ? [sym] : (hashPage() === "screener" ? rows.slice(0, 40).map(function (row) { return row.symbol; }) : []);
      if (!expireGrace && lastListSymbols.length && !window.__DESK_TEST) {
        // 离开选股页 60 秒内保留原订阅流，避免短时间来回切换触发 120 次/分钟退订重订预算
        var seen = {};
        symbols = [];
        base.concat(lastListSymbols).forEach(function (s) {
          if (s && !seen[s]) { seen[s] = true; symbols.push(s); }
        });
        if (!picksGraceTimer) {
          picksGraceTimer = setTimeout(function () {
            picksGraceTimer = null;
            lastListSymbols = [];
            syncPresence(true);
          }, PICKS_GRACE_MS);
        }
      } else {
        clearPicksGrace();
        lastListSymbols = [];
        symbols = base;
      }
    }
    var focus = sym || sharedDetailSym || (list ? selected : "");
    var bookSym = focus && bookWanted() ? focus : "";
    var pPayload = presencePayload(symbols.length > 0 || !!bookSym, symbols, bookSym);
    var pKey = (pPayload.active ? "1" : "0") + "|" + (pPayload.indices ? "1" : "0") + "|" + pPayload.book + "|" + pPayload.symbols.join(",");
    if (window.__PANEL_LIVE && window.__PANEL_LIVE.syncView && !window.__DESK_TEST) {
      var wsSent = window.__PANEL_LIVE.syncView({ desk: { active: pPayload.active, symbols: pPayload.symbols, indices: pPayload.indices, book: pPayload.book } });
      if (wsSent) {
        if (pKey === lastPresenceKey && Date.now() - lastPresenceAt < 25000) return Promise.resolve({ ok: true, book: book });
        lastPresenceKey = pKey; lastPresenceAt = Date.now();
        return Promise.resolve({ ok: true, book: book });
      }
    }
    if (!window.__DESK_TEST && pKey === lastPresenceKey && Date.now() - lastPresenceAt < 25000) return Promise.resolve({ ok: true, book: book });
    lastPresenceKey = pKey; lastPresenceAt = Date.now();
    var req = postPresence(pPayload, false);
    if (!req || !req.then) return Promise.resolve(null);
    return req.then(function (res) { return res && res.ok ? res.json() : null; }).then(function (body) {
      if (body && body.book) book = body.book;
      else if (body) book = body.book || null;
      paintBook();
      return body;
    }).catch(function () { return null; });
  }

  function pullQuotes(sc, qOpts) {
    if (wsLive() && !(qOpts && qOpts.force)) return;
    if (sc && typeof document !== "undefined" && document.hidden && !window.__DESK_TEST) return;
    var reqGen = (window.DeskTable && DeskTable.getViewGen) ? DeskTable.getViewGen() : 0;
    var ctrl = window.AbortController ? new AbortController() : null;
    if (ctrl && sc && sc.track) sc.track(function () { ctrl.abort(); });
    var opts = { credentials: "same-origin" };
    if (ctrl) opts.signal = ctrl.signal;
    var syms = (isListHash(hashPage()) && !stockSymbol()) ? viewportSymbols() : [];
    var url = "/api/picks/quotes" + (syms.length ? "?symbols=" + encodeURIComponent(syms.join(",")) : "");
    fetch(url, opts).then(function (res) { return res.ok ? res.json() : null; }).then(function (body) {
      if (window.DeskTable && DeskTable.getViewGen && DeskTable.getViewGen() !== reqGen) return;
      applyQuotesPayload(body);
    }).catch(function () {});
  }

  function applyQuotesPayload(body, precomputed) {
    if (!body) return;
    var flashes = [], anyChanged = false, bboChanged = true, chgMap = null;
    if (window.DeskTable && DeskTable.ingestQuotes) {
      var res = DeskTable.ingestQuotes(body, quotes, precomputed);
      if (res && res.staleBatch) return;
      if (window.DeskChart && DeskChart.checkPriceAlerts) DeskChart.checkPriceAlerts(quotes);
      flashes = res.flashes; anyChanged = res.anyChanged; bboChanged = !!res.bboChanged; chgMap = res.changedSymbols || null;
    } else {
      (body.rows || []).forEach(function (row) {
        if (!row || !row.symbol) return;
        var prev = quotes[row.symbol];
        if (!prev || prev.last !== row.last || prev.pct !== row.pct || prev.vol !== row.vol || prev.pre !== row.pre || prev.post !== row.post || prev.night !== row.night || prev.stale !== row.stale || prev.iv !== row.iv) anyChanged = true;
        var pStat = { bar_close: 1, ib_close: 1, stale_cache: 1, stale_quote: 1, none: 1 };
        var canF = !(body.session && body.session.closed) && prev && !prev.stale && !row.stale && !prev.prior_close && !row.prior_close && !pStat[prev.price_source || ""] && !pStat[row.price_source || ""];
        if (canF && prev.last != null && row.last != null && Number(prev.last) !== Number(row.last)) flashes.push({ symbol: row.symbol, dir: Number(row.last) > Number(prev.last) ? 1 : -1 });
        if (!prev) quotes[row.symbol] = row;
        else { var m = Object.assign({}, prev); Object.keys(row).forEach(function (k) { if (row[k] != null && row[k] !== "") m[k] = row[k]; }); quotes[row.symbol] = m; }
      });
      (body.indices || []).forEach(function (row) { if (row && row.symbol) quotes[row.symbol] = row; });
    }
    if (body.session) quoteSession = body.session;
    indices = body.indices || indices;
    if (body.book) book = body.book;
    var statusBar = $("desk-status");
    if (statusBar && (body.connected === false || body.stale === true)) statusBar.setAttribute("data-connected", "0");
    else if (statusBar && body.connected === true && body.stale !== true) statusBar.setAttribute("data-connected", "1");
    if ((isListHash(hashPage()) && !stockSymbol()) || window.__DESK_TEST) {
      if (anyChanged || window.__DESK_TEST) renderBody();
      flashes.forEach(function (item) { flashCell(item.symbol, item.dir); });
    }
    if (hashPage() === "screener" && anyChanged) renderScreener({ liveOnly: true });
    var row = selected ? rowForSymbol(selected) : null;
    if (row && isListHash(hashPage()) && !stockSymbol()) {
      if (bboChanged || !chgMap || chgMap[row.symbol]) {
        var q = quotes[row.symbol] || {}, headEl = $("desk-detail-head");
        var nextPos = (window.DeskDetail && DeskDetail.holdingBadgeHtml) ? DeskDetail.holdingBadgeHtml(row.symbol, getPositions()) : "";
        if (headEl) syncDeskHead(headEl, row, q, priceTone(q), nextPos);
        paintDetailFacts(row);
        if (dTab === "行情") { var market = $("desk-detail-body"); if (market && window.DeskLongbridge) { if (DeskLongbridge.patchQuoteStream) DeskLongbridge.patchQuoteStream(market, detailCtx(row)); else market.innerHTML = DeskLongbridge.marketHtml(detailCtx(row)); } }
      }
    } else if (sharedDetailSym) {
      if (bboChanged || !chgMap || chgMap[sharedDetailSym]) paintSharedDetailQuote();
      if (precomputed) precomputed._handledByDeskPanel = true;
    }
    renderStatus();
    paintTopQuick();
    paintBook();
    if (gridOn) {
      document.querySelectorAll("#grid .gc").forEach(function (cell) {
        var sym = cell.getAttribute("data-symbol"), quote = quotes[sym] || {}, span = cell.querySelector("[data-gp]");
        if (!span) return;
        span.textContent = quote.last == null ? "--" : fmtNum(quote.last, 2) + " (" + fmtPct(quote.pct) + ")";
        span.className = "num " + priceTone(quote);
        redrawGridChart(sym, false, quote, quoteSession);
      });
    }
    var sym = stockSymbol();
    if (sym) { paintStockHead(sym); if (bTab === "持仓") paintHoldings(sym); if (window.DeskChart && DeskChart.ingestLiveQuote) DeskChart.ingestLiveQuote(sym, quotes[sym], quoteSession); }
  }

  function flashCell(symbol, dir) { if (PD && PD.flashCell) PD.flashCell(symbol, dir); }

  function clearChartRetry(el) { if (window.DeskChart) DeskChart.clearChartRetry(el); }
  function stopChartRequest(el) { if (window.DeskChart) DeskChart.stopChartRequest(el); }
  function chartBox(el) { return window.DeskChart ? DeskChart.chartBox(el) : { w: 640, h: 280 }; }
  function paintOhlc(bar) { if (window.DeskChart) DeskChart.paintOhlc(bar); }
  function zoomChart(el, factor, ratio) { if (window.DeskChart) DeskChart.zoomChart(el, factor, ratio); }
  function resetChartZoom(el) { if (window.DeskChart) DeskChart.resetChartZoom(el); }
  function scaleChartY(el, factor) { if (window.DeskChart) DeskChart.scaleChartY(el, factor); }
  function redrawZoomedChart(el) { return window.DeskChart ? DeskChart.redrawZoomedChart(el) : false; }
  function drawChart(el, bars, chart, box, isSubView) { return window.DeskChart ? DeskChart.drawChart(el, bars, chart, box, isSubView) : false; }
  function loadChart(symbol, view, el, sc, box) { if (window.DeskChart) DeskChart.loadChart(symbol, view, el, sc, box, applyStockDetailData); }
  function redrawGridChart(sym, force, q, sess) { if (window.DeskChart) DeskChart.redrawGridChart(sym, force, q, sess); }
  function clearCrosshair(el) { if (window.DeskChart) DeskChart.clearCrosshair(el); }

  function renderStock(sym) { if (window.DeskStockView) DeskStockView.renderStock(sym, deskBridge()); }
  function switchStockTab(nextTab) { if (window.DeskStockView) DeskStockView.switchStockTab(nextTab, deskBridge()); }

  function analysisCtx() {
    return {
      rows: rows,
      quotes: quotes,
      metrics: metrics,
      stockDetails: stockDetails,
      todayNewsFeed: todayNewsFeed,
      todayNewsLoading: todayNewsLoading,
      todayNewsFilter: todayNewsFilter,
      loadTodayNews: loadTodayNews,
      getBTab: function () { return bTab; },
      stockSymbol: stockSymbol
    };
  }

  function fillStockPane(sym) { if (window.DeskAnalysis) DeskAnalysis.fillStockPane(sym, analysisCtx()); }
  function fillStockSide(row) { if (window.DeskStockView) DeskStockView.fillStockSide(row, deskBridge()); }

  function abortBottomFetch() { if (window.DeskAnalysis) DeskAnalysis.abortBottomFetch(); }
  function paintHoldings(sym) { if (window.DeskAnalysis) DeskAnalysis.paintHoldings(sym, analysisCtx()); }
  function handleBottomAction(btn) { if (window.DeskAnalysis) DeskAnalysis.handleBottomAction(btn, analysisCtx()); }

  function onTicketCommitted(sym) {
    var cur = stockSymbol();
    if (!cur || (sym && sym !== cur)) return;
    paintBottom(cur);
  }

  function paintBottom(sym) { if (window.DeskAnalysis) DeskAnalysis.paintBottom(sym, analysisCtx()); }
  function paintStockCore(q) { if (window.DeskStockView) DeskStockView.paintStockCore(q, deskBridge()); }

  function applyFollowList(list, wlRows) { if (window.DeskFollow) DeskFollow.applyFollowList(followState, list, wlRows, followCtx()); }
  function moveFollowSymbol(sym, delta) { if (window.DeskFollow) DeskFollow.moveFollowSymbol(followState, sym, delta, followCtx()); }
  function openFollowTab() {
    followState.ghostOrder = [];
    group = "关注";
    if (!isListHash(hashPage()) || stockSymbol()) location.hash = "picks";
    renderList();
    syncPresence();
  }
  function refreshCurrentPage() { if (window.DeskFollow) DeskFollow.refreshCurrentPage(followState, followCtx()); }
  function loadFollowSymbols() { if (window.DeskFollow) DeskFollow.loadFollowSymbols(followState, followCtx()); }
  function toggleFollowSymbol(sym) { if (window.DeskFollow) DeskFollow.toggleFollowSymbol(followState, sym, followCtx()); }
  function paintTopQuick() { if (window.DeskFollow) DeskFollow.paintTopQuick(followState, followCtx()); }
  function paintStockHead(sym) { if (window.DeskStockView) DeskStockView.paintStockHead(sym, deskBridge()); }

  function gridSourceName() { return window.DeskGrid ? DeskGrid.gridSourceName(deskBridge()) : group; }
  function gridUniverse() { return window.DeskGrid ? DeskGrid.gridUniverse(deskBridge()) : []; }
  function gridPageList() { return window.DeskGrid ? DeskGrid.gridPageList(deskBridge()) : { list: [], pages: 1, n: 9 }; }
  function toCustomGrid() { if (window.DeskGrid) DeskGrid.toCustomGrid(deskBridge()); }
  function replaceGridCell(index, sym) { if (window.DeskGrid) DeskGrid.replaceGridCell(index, sym, deskBridge()); }

  function gridCtx() {
    var picksCfg = (typeof window !== "undefined" && window.DeskWorkbench && window.DeskWorkbench.PAGE_CONFIGS) ? window.DeskWorkbench.PAGE_CONFIGS.picks : null;
    return {
      dom: picksCfg ? picksCfg.dom : undefined,
      storage: picksCfg ? picksCfg.storage : undefined,
      rows: rows,
      quotes: quotes,
      metrics: metrics,
      getGridOn: function () { return gridOn && (!(window.DeskWorkbench && DeskWorkbench.PAGE_CONFIGS && DeskWorkbench.PAGE_CONFIGS.picks) || DeskWorkbench.PAGE_CONFIGS.picks.features.multiChart !== false); },
      getGridLay: function () { return gridLay; },
      getGridPeriod: function () { return (window.DeskChartConfig && DeskChartConfig.getPeriod) ? DeskChartConfig.getPeriod() : gridPeriod; },
      getGridPage: function () { return gridPage; },
      getSelected: function () { return selected; },
      getListScope: function () { return listScope; },
      getScrState: function () { return scrState; },
      getScreeningCfg: function () { return screeningCfg; },
      isScanBusy: function () { return scanBusy; },
      getUniverseDoc: function () { return universeDoc; },
      isUniverseBusy: function () { return universeBusy; },
      isUniverseRadarBusy: function () { return universeRadarBusy; },
      getUniverseWatchMsg: function () { return universeWatchMsg; },
      fetchUniverse: fetchUniverse,
      runUniverseRadarScan: runUniverseRadarScan,
      gridPageList: gridPageList,
      gridSourceName: gridSourceName,
      priceTone: priceTone,
      fmtNum: fmtNum,
      fmtPct: fmtPct,
      fVol: fVol,
      derived: derived,
      loadChart: loadChart,
      saveJSON: saveJSON,
      swapGridCells: function (fromIdx, toIdx) {
        toCustomGrid();
        var list = (gridCells || []).slice();
        var tmp = list[fromIdx];
        list[fromIdx] = list[toIdx];
        list[toIdx] = tmp;
        gridCells = list;
        saveJSON("desk.gCells", gridCells);
        renderGrid();
      }
    };
  }

  function renderGrid() {
    var picksCfg = (window.DeskWorkbench && DeskWorkbench.PAGE_CONFIGS) ? DeskWorkbench.PAGE_CONFIGS.picks : null;
    var btn = $("btn-grid");
    if (btn && picksCfg) btn.hidden = picksCfg.features.multiChart === false;
    if (window.DeskGrid) DeskGrid.renderGrid(gridCtx());
  }

  function onSnapshot(snap) {
    if (!snap) return;
    if (Array.isArray(snap.positions)) {
      latestPositions = snap.positions;
      if (isListHash(hashPage()) && !stockSymbol() && (visCols().some(function (c) { return c.k.indexOf("pos_") === 0; }) || (sort.key && sort.key.indexOf("pos_") === 0))) renderBody();
    }
    if (window.DeskInspector && DeskInspector.onSnapshot) DeskInspector.onSnapshot(snap);
    if (snap.watchlist && Array.isArray(snap.watchlist.symbols) && !(window.DeskFollow && DeskFollow.isMutating && DeskFollow.isMutating(followState))) applyFollowList(snap.watchlist.symbols, snap.watchlist.rows);
    function writeSlot(slotEl, html) {
      if (!slotEl) return;
      if (window.DeskCore && DeskCore.patchHtmlIfChanged) DeskCore.patchHtmlIfChanged(slotEl, html, { deferWhilePressed: true });
      else slotEl.innerHTML = html;
    }
    var sym = stockSymbol();
    if (sym) {
      paintStockHead(sym);
      if (bTab === "持仓") paintHoldings(sym);
      if (window.DeskChart && DeskChart.syncHoldingsFromSnapshot) DeskChart.syncHoldingsFromSnapshot(snap, sym);
    } else if (selected && !effectiveListSideHidden() && isListHash(hashPage())) {
      var lRow = rowForSymbol(selected), headL = $("desk-detail-head");
      if (lRow && headL) {
        var lq = quotes[lRow.symbol] || {}, lPos = (window.DeskDetail && DeskDetail.holdingBadgeHtml) ? DeskDetail.holdingBadgeHtml(lRow.symbol, getPositions()) : "";
        syncDeskHead(headL, lRow, lq, priceTone(lq), lPos);
      }
    } else if (sharedDetailSym) {
      paintSharedDetailQuote();
    }
  }

  function paintPushedChart(msg) { if (window.DeskChart) DeskChart.paintPushedChart(msg, (window.DeskChartConfig && DeskChartConfig.getPeriod) ? DeskChartConfig.getPeriod() : sPeriod); }

  function onStock(msg) {
    if (!msg || !msg.symbol) return;
    var sym = String(msg.symbol).toUpperCase();
    if (msg.quote) applyStockDetailData(sym, msg);
    if (sym === selected || sym === sharedDetailSym || sym === stockSymbol()) { if (!wsLive()) pullQuotes(listScope); }
    if (sym === stockSymbol()) paintPushedChart(msg);
  }

  function openCmd(opt) { if (window.DeskCmd) DeskCmd.openCmd(opt, deskBridge()); }
  function closeCmd() { if (window.DeskCmd) DeskCmd.closeCmd(deskBridge()); }
  function cmdSeedChar(key) { return window.DeskCmd ? DeskCmd.cmdSeedChar(key) : ""; }
  function cmdItems(text) { return window.DeskCmd ? DeskCmd.cmdItems(text, deskBridge()) : []; }
  function renderCmd() { if (window.DeskCmd) DeskCmd.renderCmd(deskBridge()); }
  function renderScreener(opts) { if (window.DeskGrid) DeskGrid.renderScreener(gridCtx(), opts); }
  function chooseCmd(row) { if (window.DeskCmd) DeskCmd.chooseCmd(row, deskBridge()); }

  function fetchUniverse(force) {
    if (!window.fetch || (universeBusy && !force)) return;
    universeBusy = true;
    renderScreener();
    fetch("/api/picks/universe", { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (body) {
        universeBusy = false;
        if (body) {
          universeDoc = body;
          if (body.screening) screeningCfg = Object.assign({}, screeningCfg, body.screening);
        }
        renderScreener();
      })
      .catch(function () { universeBusy = false; renderScreener(); });
  }

  function runUniverseRadarScan() {
    if (!window.fetch || universeRadarBusy) return;
    universeRadarBusy = true;
    renderScreener();
    var uTok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
    fetch("/api/picks/universe-scan", { method: "POST", credentials: "same-origin", headers: uTok ? { Accept: "application/json", "X-CSRF-Token": uTok } : { Accept: "application/json" } })
      .then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      })
      .then(function (body) {
        universeRadarBusy = false;
        if (body) {
          universeDoc = body;
          if (body.screening) screeningCfg = Object.assign({}, screeningCfg, body.screening);
        }
        renderScreener();
      })
      .catch(function (err) {
        universeRadarBusy = false;
        var base = universeDoc ? Object.assign({}, universeDoc) : { ok: true, rows: [] };
        base.radar_status = "error";
        base.radar_ok = false;
        base.radar_cached = false;
        base.radar_error = (err && err.message) ? String(err.message) : "网络异常";
        universeDoc = base;
        renderScreener();
      });
  }

  function syncWatchSymbols(symbols) {
    var added = [];
    (symbols || []).forEach(function (raw) {
      var sym = String(raw || "").trim().toUpperCase();
      if (!sym) return;
      if (watch.indexOf(sym) < 0) watch.push(sym);
      if (followState.symbols.indexOf(sym) < 0) added.push(sym);
    });
    saveJSON("desk.watch", watch);
    if (!added.length || !window.fetch) { renderScreener(); return; }
    universeWatchMsg = "";
    Promise.all(added.map(function (sym) {
      var wlTok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
      return fetch("/api/watchlist", {
        method: "POST",
        credentials: "same-origin",
        headers: wlTok ? { "Content-Type": "application/json", "X-CSRF-Token": wlTok } : { "Content-Type": "application/json" },
        body: JSON.stringify({ symbol: sym, auto_pick: true })
      }).then(function (r) { return r.json().catch(function () { return { ok: false }; }); }).catch(function () { return { ok: false }; });
    })).then(function (results) {
      var anyOffline = false;
      results.forEach(function (res, i) {
        if (res && res.ok && res.watchlist && Array.isArray(res.watchlist.symbols)) {
          applyFollowList(res.watchlist.symbols, res.watchlist.rows);
          if (window.WatchlistPage && WatchlistPage.apply) WatchlistPage.apply({ watchlist: res.watchlist });
          if (universeDoc && Array.isArray(universeDoc.rows)) {
            universeDoc.rows.forEach(function (r) { if (r && r.symbol === added[i]) r.in_watch = true; });
          }
        } else if (res && !res.ok) { anyOffline = true; }
      });
      if (anyOffline) universeWatchMsg = "已本地加入；服务端同步需连 IB Gateway";
      renderScreener();
    });
  }

  function toggleWatch(sym) {
    var clean = String(sym || "").trim().toUpperCase();
    if (!clean) return;
    var i = watch.indexOf(clean);
    if (i >= 0) watch.splice(i, 1);
    else watch.push(clean);
    saveJSON("desk.watch", watch);
    if (window.DeskFollow && DeskFollow.toggleFollowSymbol) {
      DeskFollow.toggleFollowSymbol(followState, clean, followCtx());
      return;
    }
    var tgTok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
    fetch("/api/watchlist/toggle", {
      method: "POST",
      credentials: "same-origin",
      headers: tgTok ? { "Content-Type": "application/json", "X-CSRF-Token": tgTok } : { "Content-Type": "application/json" },
      body: JSON.stringify({ symbol: clean })
    }).catch(function () {});
    if (isListHash(hashPage())) renderList();
  }

  function enforceNarrowSplit(preferAI) { if (window.DeskNav && DeskNav.enforceNarrowSplit) DeskNav.enforceNarrowSplit(preferAI, deskBridge()); }
  function toggleAI(force) { if (window.DeskNav && DeskNav.toggleAI) DeskNav.toggleAI(force, deskBridge()); }

  function typing(target) {
    if (!target) return false;
    var tag = target.tagName;
    return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || target.isContentEditable;
  }

  function navCtx() {
    return {
      picksSchema: PICKS_SCHEMA,
      getNavCollapsed: function () { return navCollapsed; },
      showTip: showTip,
      hideTip: hideTip,
      typing: typing,
      getCmd: function () { return cmd; },
      openCmd: openCmd, closeCmd: closeCmd, renderCmd: renderCmd, chooseCmd: chooseCmd,
      chooseCmdByIndex: function (i) { chooseCmd(cmd.list[i]); },
      clearRecentCmd: function () { recent = []; saveJSON("desk.recent", recent); renderCmd(); },
      onCmdInput: function () { cmd.idx = 0; renderCmd(); }, toggleAI: toggleAI, cmdSeedChar: cmdSeedChar,
      stockSymbol: stockSymbol, visibleRows: visibleRows, getSelected: function () { return selected; },
      setSelected: function (sym) { selected = sym || ""; }, select: select, openListedStock: openListedStock,
      hashPage: hashPage, getOriginHash: function () { return lastOriginHash || "picks"; }, renderBody: renderBody, renderDetail: renderDetail, visCols: visCols, cellText: cellText,
      setDetailW: function (w) { setInspWidth(w, false); }, setStockDetailW: function (w) { setInspWidth(w, false); },
      clampDetailPaneW: clampDetailPaneW,
      saveWidth: function () { setInspWidth(detailW, true); },
      scheduleChartResize: scheduleChartResize, resizeStockChart: resizeStockChart,
      toggleGridMode: function () { gridOn = !gridOn; if (gridOn && !window.__DESK_TEST) gridSideOpen = false; renderList(); renderDetail(); syncPresence(); scheduleChartResize(); },
      cycleGridLayout: function () {
        var seq = [1, 2, 4, 6, 9]; gridLay = seq[(seq.indexOf(gridLay) + 1) % seq.length];
        var gLay = $("g-lay"); if (gLay) gLay.textContent = String(gridLay);
        saveJSON("desk.gLay", gridLay); renderGrid(); syncPresence();
      },
      stepGridPage: function (d) { gridPage = Math.max(0, gridPage + d); renderGrid(); syncPresence(); },
      replaceGridCell: replaceGridCell, clearRowClickTimer: function () { clearTimeout(rowClickTimer); rowClickTimer = 0; },
      bindGridDrag: bindGridDrag, getSPeriod: function () { return (window.DeskChartConfig && DeskChartConfig.getPeriod) ? DeskChartConfig.getPeriod() : sPeriod; }, setSPeriod: function (p) { sPeriod = gridPeriod = p; if (window.DeskChartConfig) DeskChartConfig.setPeriod(p); else saveJSON("desk.gPeriod", p); },
      renderStock: renderStock, zoomChart: zoomChart, resetChartZoom: resetChartZoom, toggleFollowSymbol: toggleFollowSymbol,
      getDTab: function () { return dTab; }, setDTab: function (t) { dTab = t; },
      activeDetailRow: function () {
        var activeSym = sharedDetailSym || selected;
        return rows.filter(function (item) { return item.symbol === activeSym; })[0] || (sharedDetailSym ? sharedDetailRow : null) || (activeSym ? { symbol: activeSym, name: activeSym } : null);
      },
      paintTabs: paintTabs,
      stockDetailRow: function (sym) { return rows.filter(function (item) { return item.symbol === sym; })[0] || { symbol: sym, name: sym }; },
      paintTabInto: paintTabInto, openFollowTab: openFollowTab,
      onSortHeader: function (key, useDeskTable) {
        var col = COLS.filter(function (c) { return c.k === key; })[0];
        var firstDir = (col && col.l) ? 1 : -1;
        if (useDeskTable && window.DeskTable) sort = DeskTable.nextSortState(sort, key, { allowAbs: !!(col && col.absSort), allowReset: true, firstDir: firstDir });
        else { if (sort.key !== key) sort = { key: key, dir: firstDir, mode: "val" }; else sort.dir = sort.dir === firstDir ? -firstDir : (sort.dir === -firstDir ? 0 : firstDir); if (!sort.dir) sort.key = ""; }
        renderHead(); renderBody();
      },
      toggleNav: toggleNav, refreshCurrentPage: refreshCurrentPage,
      onTooltipOver: function (event) {
        var el = event.target.closest("[data-tip]"); if (el === tipFor) return;
        hideTip(); if (!el) return; tipFor = el;
        tipTimer = (el.classList && el.classList.contains("trunc-num"))
          ? setTimeout(function () { showTip(el); }, 60)
          : setTimeout(function () { showTip(el); }, 150);
      },
      onTooltipDown: hideTip, syncChrome: syncChrome, toggleWatch: toggleWatch,
      getGridPeriod: function () { return (window.DeskChartConfig && DeskChartConfig.getPeriod) ? DeskChartConfig.getPeriod() : gridPeriod; }, setGridPeriod: function (gp) { gridPeriod = sPeriod = gp; if (window.DeskChartConfig) DeskChartConfig.setPeriod(gp); else saveJSON("desk.gPeriod", gp); renderGrid(); },
      toggleGridSourceMenu: function (gSrc) { if (window.DeskGrid) DeskGrid.toggleGridSourceMenu(gSrc, deskBridge()); },
      onDocumentClick: function (event) { if (window.DeskNav && DeskNav.handleDocumentClick) DeskNav.handleDocumentClick(event, deskBridge()); },
      screenerCtx: function () {
        var b = deskBridge();
        b.setScrState = function (next) { scrState = next; };
        b.setScreeningCfg = function (next) { screeningCfg = next; };
        b.setScanBusy = function (v) { scanBusy = !!v; };
        b.syncWatchSymbols = syncWatchSymbols;
        b.getWatch = function () { return watch; };
        b.setMetrics = function (next) { metrics = next || {}; };
        b.METRIC_KEYS = METRIC_KEYS;
        return window.DeskGrid ? DeskGrid.createScreenerCtx(b) : {};
      },
      onResize: function () { enforceNarrowSplit(true); syncDetailWidths(); scheduleChartResize(); },
      onVisible: function () { if (listScope || activeStockScope) pullQuotes(listScope || activeStockScope); }
    };
  }

  function onKey(event) { if (window.DeskCmd) DeskCmd.onKey(event, deskBridge()); }

  function bind() {
    if (window.DeskCmd) DeskCmd.bindSearchBox(deskBridge());
    if (window.DeskNav && DeskNav.bindListAndGridEvents) DeskNav.bindListAndGridEvents(deskBridge());
    window.addEventListener("pagehide", function () { clearPicksGrace(); lastListSymbols = []; indicesOn = false; clearDeskCaches(); if (!wsLive()) postPresence(presencePayload(false, [], ""), true); });
    paintTopQuick(); loadFollowSymbols(); bindSplit();
    document.addEventListener("keydown", onKey);
    if (window.DeskNav && DeskNav.bindChromeEvents) DeskNav.bindChromeEvents(navCtx());
  }

  function bindSplit() {
    if (window.DeskDetail && DeskDetail.bindDetailGrip) {
      DeskDetail.bindDetailGrip($("splitD"), "detail", 320, 460, function (w) { setInspWidth(w, false); scheduleChartResize(); }, function () { setInspWidth(detailW, true); scheduleChartResize(); });
      DeskDetail.bindDetailGrip($("s-split-d"), "s-detail", 300, 460, function (w) { setInspWidth(w, false); if (window.requestAnimationFrame) window.requestAnimationFrame(resizeStockChart); else resizeStockChart(); }, function () { setInspWidth(detailW, true); if (window.requestAnimationFrame) window.requestAnimationFrame(resizeStockChart); else resizeStockChart(); });
      return;
    }
    if (window.DeskNav && DeskNav.bindSplit) DeskNav.bindSplit(navCtx());
  }

  function ensureLifecycle(done) {
    if (window.PageLifecycle) { done(); return; }
    var script = document.createElement("script"); script.src = "/static/page-lifecycle.js"; script.onload = function () { done(); }; document.head.appendChild(script);
  }
  function renderFilter() { if (window.DeskNav && DeskNav.renderFilter) DeskNav.renderFilter(filters); }
  function exportPicksCsv() { if (window.DeskNav && DeskNav.exportPicksCsv) DeskNav.exportPicksCsv(navCtx()); }
  function openCols() { if (window.DeskNav && DeskNav.openCols) DeskNav.openCols(navCtx()); }
  function bindGridDrag(grid) { if (window.DeskGrid) DeskGrid.bindGridDrag(grid, gridCtx()); }

  function start() {
    applyNav(); bind();
    var filter = $("desk-filter");
    if (filter) filter.addEventListener("input", function (event) { var key = event.target.getAttribute("data-f"); if (!key) return; filters[key] = event.target.value; saveJSON("desk.filters", filters); renderBody(); syncPresence(); });
    if (filter) filter.addEventListener("click", function (event) { if (event.target.id !== "filter-clear") return; filters = {}; saveJSON("desk.filters", filters); renderFilter(); renderBody(); });
    ensureLifecycle(function () { indicesOn = false; syncChrome(); enforceNarrowSplit(true); if (!listScope) pullQuotes(null); });
  }

  function showSideForDock(kind) {
    narrowDetailMuted = false;
    hideAiIfNarrow();
    if (kind === "list" && gridOn && !window.__DESK_TEST) { gridSideOpen = true; }
    else if (isNarrowViewport()) { narrowForceSideOpen = true; }
    else { narrowForceSideOpen = false; setInspHidden(false); }
    var sym = stockSymbol();
    if (kind === "stock" && sym) { fillStockSide(rows.filter(function (i) { return i.symbol === sym; })[0] || { symbol: sym, name: sym }); }
    else if (kind === "list") { var el = $("detail"); if (el) el.classList.add("on"); var sp = $("splitD"); if (sp) sp.hidden = false; }
    syncSide(); scheduleChartResize();
  }

  window.DeskPanel = {
    sync: syncChrome, activeSymbol: function () { return stockSymbol() || sharedDetailSym || selected || ""; },
    rightPaneSymbol: rightPaneSymbol, metricsKeys: METRIC_KEYS, dash: dash, fmtPct: fmtPct, onStock: onStock,
    onQuotes: applyQuotesPayload, onSnapshot: function (snap) { latestSnap = snap || latestSnap; return onSnapshot(snap); }, latestSnapshot: function () { return latestSnap; }, syncFollow: applyFollowList, renderStatus: renderStatus,
    onTicketCommitted: onTicketCommitted, mountSharedDetail: mountSharedDetail, previewSharedDetail: previewSharedDetail, updateSharedDetailQuote: updateSharedDetailQuote,
    updateSharedDetailBook: updateSharedDetailBook, restoreSharedDetail: restoreSharedDetail, toggleAI: toggleAI, showSideForDock: showSideForDock,
    isFollowed: function (sym) { var u = String(sym || "").trim().toUpperCase(); return !!u && followState.symbols.indexOf(u) >= 0; },
    toggleFollow: toggleFollowSymbol, isWatched: function (sym) { return watch.indexOf(sym) >= 0; }, toggleWatch: toggleWatch, logoHtml: logoHtml,
    getPositions: getPositions, graceSymbols: function () { return lastListSymbols.slice(); }, openCmd: openCmd, loadChart: loadChart, syncProfile: function () { if (isListHash(hashPage())) renderList(); },
    openColsModal: openCols, exportCurrentCsv: exportPicksCsv, refreshCurrentPage: refreshCurrentPage, setSidebarMode: function (m) { var want = m === "close" ? true : (m === "open" ? false : !document.documentElement.classList.contains("nav-collapsed")); document.documentElement.classList.toggle("nav-collapsed", want); saveJSON("desk.navCollapsed", want); syncChrome(); },
    setListViewMode: function (vm) { gridOn = vm === "grid"; saveJSON("desk.gridOn", gridOn); renderList(); }, setListSort: function (k, d) { sort = { key: d ? String(k || "") : "", dir: d ? Number(d) : 0, mode: "val" }; renderBody(); }, setListFilter: function (p) { if (p && p.clear) filters = {}; if (p && p.query != null) filters.q = String(p.query); saveJSON("desk.filters", filters); renderFilter(); renderBody(); }, switchStockTabByName: switchStockTab,
    pageConfig: (typeof window !== "undefined" && window.DeskWorkbench && window.DeskWorkbench.PAGE_CONFIGS) ? window.DeskWorkbench.PAGE_CONFIGS.picks : null
  };
  if (window.__DESK_TEST) {
    Object.assign(window.DeskPanel, {
      cmdItems: cmdItems, onKey: onKey, openCmd: openCmd, closeCmd: closeCmd, chooseCmd: chooseCmd, renderCmd: renderCmd,
      loadChart: loadChart, fillStockSide: fillStockSide, paintBottom: paintBottom, paintBook: paintBook, paintOhlc: paintOhlc,
      setIndices: function (rows) { indices = rows || []; }, priceTone: priceTone, toggleSide: toggleSide, toggleStockWatch: toggleStockWatch,
      paintStockHead: paintStockHead, sideShown: sideShown, writeStockTabs: writeStockTabs, fillStockPane: fillStockPane,
      setBottomTab: function (name) { bTab = name || ""; }, setMetrics: function (map) { metrics = map || {}; },
      setStockDetails: function (map) { stockDetails = map || {}; }, handleBottomAction: handleBottomAction, bindSplit: bindSplit, syncDetailWidths: syncDetailWidths
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
