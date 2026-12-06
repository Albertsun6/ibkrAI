/* 新面板：左侧图标栏、选股列表、详情栏、命令面板、AI 入口。
   行情订阅、定时器和详情数组走 page-lifecycle.js 的 PageLifecycle。 */
(function () {
  "use strict";

  var METRIC_KEYS = ["pb", "dy", "r5", "r10", "r6m", "ytd", "industry", "pe", "eps", "mcap", "shares", "high52", "low52", "bps", "avg_vol", "sector", "hq", "ceo", "grp", "liq_score", "adv_usd", "spread_pct", "spread_src", "adr20", "atr20", "rvol", "rs", "iv", "iv_rank", "iv_pct"];
  var REPORTS = { reports: 1, returns: 1, risk: 1, pacing: 1, status: 1, help: 1 };
  var PERIODS = [["intraday", "分时"], ["d5", "5 日"], ["day", "日 K"], ["week", "周 K"], ["month", "月 K"], ["quarter", "季 K"], ["year", "年 K"], ["1min", "1 分"], ["5min", "5 分"], ["15min", "15 分"], ["30min", "30 分"], ["60min", "1 小时"]];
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
  var GRID_PERIODS = [["day", "日 K"], ["week", "周 K"], ["month", "月 K"], ["quarter", "季 K"], ["year", "年 K"], ["1min", "1 分"], ["5min", "5 分"], ["15min", "15 分"], ["30min", "30 分"], ["60min", "1 小时"]];
  var gridPeriod = loadJSON("desk.gPeriod", "day");
  if (!GRID_PERIODS.some(function (pair) { return pair[0] === gridPeriod; })) gridPeriod = "day";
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
  var scrState = loadJSON("desk.scr", { preset: null, sectors: [], cap: ["", ""], pe: ["", ""], dy: ["", ""], adr20: ["", ""], ivr: ["", ""], spread: ["", ""], rs: ["", ""], liq: ["", ""], mine: [], cg: "概览", sort: { k: "pct", dir: 1 }, page: 0 });
  var screeningCfg = { min_mcap_yi_usd: 100, mega_mcap_yi_usd: 2000, min_adr20_pct: 3, max_spread_pct: 2.5, min_liquidity_score: 6, last_scan_at: "" };
  var scanBusy = false;
  var cmdPick = null;
  var viewKey = "";
  var suggIdx = 0;
  var suggList = [];
  var bTab = "";
  var dTab = "行情";
  var sPeriod = "intraday";
  var indicesOn = false;
  var quoteTimer = null;
  var group = window.__DESK_TEST ? "全部" : "关注";
  var query = "";
  var sort = { key: "code", dir: 0, mode: "val" };
  var selected = "";
  var sideHidden = loadJSON("desk.sideHidden", false);
  // 个股页不读列表的 desk.sideHidden。进来默认展开；手动收起只在这一页、这一次停留里生效。
  var stockSideHidden = false;
  var gridSideOpen = false;
  var narrowDetailMuted = false;
  // 简洁看盘：只留报价和走势。完整布局不靠这个开关改结构。
  var stockSimple = loadJSON("desk.stockSimple", false) === true;
  var stockTabSaved = "";
  var navCollapsed = loadJSON("desk.navCollapsed", false) === true;
  var detailW = loadJSON("desk.detailW", 496);
  var stockDetailW = loadJSON("desk.stockDetailW", 440);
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

  function readBoot() {
    var el = $("desk-boot");
    if (!el) return { rows: [], groups: [], watch: [] };
    try { return JSON.parse(el.textContent || "{}"); } catch (err) { return { rows: [], groups: [], watch: [] }; }
  }

  function loadJSON(key, fallback) {
    try {
      var raw = localStorage.getItem(key);
      if (raw == null) return fallback;
      return JSON.parse(raw);
    } catch (err) { return fallback; }
  }

  function saveJSON(key, value) {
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
      stockSymbol: stockSymbol,
      getQuotes: function () { return quotes; },
      getGroup: function () { return group; },
      renderTabs: renderTabs,
      renderBody: renderBody,
      renderList: renderList,
      renderGrid: renderGrid,
      getGridOn: function () { return gridOn; },
      getGridSourceName: gridSourceName,
      ensureInitialSelection: ensureInitialSelection,
      syncPresence: syncPresence,
      isListHash: isListHash,
      hashPage: hashPage,
      loadStockAnalysis: loadStockAnalysis,
      loadTodayNews: loadTodayNews,
      paintBottom: paintBottom,
      pullQuotes: pullQuotes,
      loadMetrics: loadMetrics,
      getListScope: function () { return listScope; },
      onSnapshot: onSnapshot
    };
  }

  function followDisplayList() {
    if (window.DeskFollow) return DeskFollow.displayList(followState);
    return followState.symbols.slice();
  }

  function visibleRows() {
    var list;
    if (group === "关注") {
      var bySym = {};
      rows.forEach(function (r) { if (r && r.symbol) bySym[String(r.symbol).toUpperCase()] = r; });
      list = [];
      followDisplayList().forEach(function (sym) {
        var r = bySym[sym];
        if (!r) {
          var fr = followState.rowsMap[sym] || {};
          r = { symbol: sym, name: fr.name || fr.long_name || sym, group: "关注", extra: [], held: false };
        }
        if (query) {
          var q = query.toUpperCase();
          if (r.symbol.toUpperCase().indexOf(q) < 0 && String(r.name || "").toUpperCase().indexOf(q) < 0) return;
        }
        if (!passFilter(r)) return;
        list.push(r);
      });
    } else {
      list = rows.filter(function (row) {
        if (group !== "全部" && !rowInGroup(row, group)) return false;
        if (!query) return passFilter(row);
        var q = query.toUpperCase();
        if (row.symbol.toUpperCase().indexOf(q) < 0 && String(row.name || "").toUpperCase().indexOf(q) < 0) return false;
        return passFilter(row);
      });
    }
    if (sort.key && sort.dir) {
      var key = sort.key;
      var dir = sort.dir;
      list = list.slice().sort(function (a, b) {
        var x = sortValue(a, key);
        var y = sortValue(b, key);
        if (x == null && y == null) return 0;
        if (x == null) return 1;
        if (y == null) return -1;
        if (typeof x === "string") return x.localeCompare(y, "zh") * dir;
        return (x - y) * dir;
      });
    }
    return list;
  }

  function renderTabs() {
    var host = $("desk-tabs");
    if (!host) return;
    var names = ["关注"].concat(boot.groups || []).concat(["全部"]);
    host.innerHTML = names.map(function (name) {
      return '<button type="button" class="pill' + (name === group ? " on" : "") + '" data-g="' + esc(name) + '">' + esc(name) + "</button>";
    }).join("");
  }

  function passFilter(row) { return PD ? PD.passFilter(row, quotes, filters) : true; }
  function colWidth(col, st) { return PD ? PD.colWidth(col, st, group) : (col.w || 100); }
  function colStyle(col, left, wArg) { return PD ? PD.colStyle(col, left, wArg, null, group) : ""; }

  function renderHead() {
    var host = $("desk-th");
    if (!host) return;
    var st = picksState();
    var cols = visCols();
    var table = $("desk-tbl");
    if (window.DeskTable && DeskTable.renderHeaderHtml) {
      host.innerHTML = DeskTable.renderHeaderHtml(cols, st, sort, {
        colWidth: colWidth,
        colStyle: colStyle,
        tableEl: table,
        resizable: true
      });
      return;
    }
    var left = 0;
    var sum = 0;
    host.innerHTML = "<tr>" + cols.map(function (col) {
      var w = colWidth(col, st);
      sum += w;
      var sty = colStyle(col, left, w);
      if (col.stk) left += w;
      var arrow = sort.key === col.k ? (sort.dir > 0 ? " ▲" : sort.dir < 0 ? " ▼" : "") : "";
      var aria = sort.key === col.k ? (sort.dir > 0 ? "ascending" : sort.dir < 0 ? "descending" : "none") : "none";
      return '<th data-k="' + col.k + '" class="' + (col.l ? "l " : "") + (col.stk ? "stk s" + col.stk : "") + '" aria-sort="' + aria + '" style="' + sty + '">' +
        col.t + arrow + '<span class="rz"></span></th>';
    }).join("") + "</tr>";
    if (table) table.style.width = sum + "px";
  }

  function renderBody() {
    var host = $("desk-tb");
    if (!host) return;
    var st = picksState();
    var list = visibleRows();
    var cols = visCols();
    host.innerHTML = list.map(function (row) {
      var left = 0;
      var cells = cols.map(function (col) {
        var w = colWidth(col, st);
        var sty = colStyle(col, left, w);
        if (col.stk) left += w;
        var text = cellText(row, col);
        var extra = cellClass(row, col);
        if (col.k === "code") {
          var uSym = String(row.symbol || "").toUpperCase();
          var isStar = followState.symbols.indexOf(uSym) >= 0;
          var mvBtns = group === "关注"
            ? '<button type="button" class="row-mv" data-follow-move="-1" data-mv-sym="' + esc(uSym) + '" title="上移">↑</button>' +
              '<button type="button" class="row-mv" data-follow-move="1" data-mv-sym="' + esc(uSym) + '" title="下移">↓</button>'
            : "";
          text = '<button type="button" class="row-star' + (isStar ? " on" : "") + '" data-follow-toggle="' + esc(row.symbol) +
            '" title="' + (isStar ? "取消关注" : "加入关注") + '">' + (isStar ? "★" : "☆") +
            "</button>" + mvBtns + '<span class="mk">US</span><a class="stock-link" href="#stock/' + esc(row.symbol) + '">' + esc(row.symbol) + "</a>";
        } else if (col.k === "name") {
          text = '<span class="nmc">' + logoHtml(row) + '<span class="t">' + esc(row.name || row.symbol) + "</span></span>";
        } else {
          text = esc(text);
        }
        return '<td data-k="' + col.k + '" class="' + (col.l ? "l " : "") + (col.stk ? "stk s" + col.stk + " " : "") + "num " + extra + '" style="' + sty + '">' + text + "</td>";
      }).join("");
      var uRowSym = String(row.symbol || "").toUpperCase();
      var unfollowed = group === "关注" && followState.symbols.indexOf(uRowSym) < 0;
      var trCls = (row.symbol === selected ? "sel" : "") + (unfollowed ? " is-unfollowed" : "");
      return '<tr data-symbol="' + esc(row.symbol) + '" class="' + trCls.trim() + '">' + cells + "</tr>";
    }).join("");
  }

  function renderList() {
    renderTabs();
    renderHead();
    renderBody();
    renderGrid();
  }

  function isNarrowViewport() {
    if (window.DeskDetail && DeskDetail.isNarrowSplit) return DeskDetail.isNarrowSplit();
    return typeof window !== "undefined" && Number(window.innerWidth) > 0 && Number(window.innerWidth) < 1280;
  }

  function effectiveListSideHidden() {
    if (narrowDetailMuted) return true;
    if (gridOn && !window.__DESK_TEST) return !gridSideOpen;
    return sideHidden;
  }

  function sideShown() {
    if (stockSymbol()) return !stockSideHidden;
    if (narrowDetailMuted) return false;
    if (gridOn && !window.__DESK_TEST) return gridSideOpen && !!selected;
    if (sideHidden) return false;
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

  function isFloatingAI(mask) {
    return !!(mask && mask.getAttribute && mask.getAttribute("data-ai-layout") === "floating");
  }

  function toggleSide() {
    var sym = stockSymbol();
    if (sym) {
      stockSideHidden = !stockSideHidden;
      if (!stockSideHidden && isNarrowViewport()) {
        var sMask = $("ai-mask");
        if (sMask && !sMask.hidden && !isFloatingAI(sMask)) toggleAI(false);
      }
      var row = rows.filter(function (item) { return item.symbol === sym; })[0] || { symbol: sym, name: sym };
      fillStockSide(row);
      syncSide();
      scheduleChartResize();
      return;
    }
    if (gridOn && !window.__DESK_TEST) {
      gridSideOpen = !sideShown();
      if (gridSideOpen) {
        narrowDetailMuted = false;
        if (isNarrowViewport()) {
          var gMask = $("ai-mask");
          if (gMask && !gMask.hidden && !isFloatingAI(gMask)) toggleAI(false);
        }
        if (!selected) {
          var gList = visibleRows();
          if (gList.length) {
            selected = gList[0].symbol;
            paintSelection();
          }
        }
      }
      renderDetail();
      scheduleChartResize();
      return;
    }
    var show = narrowDetailMuted ? true : !sideShown();
    narrowDetailMuted = false;
    sideHidden = !show;
    saveJSON("desk.sideHidden", sideHidden);
    if (show && isNarrowViewport()) {
      var lMask = $("ai-mask");
      if (lMask && !lMask.hidden && !isFloatingAI(lMask)) toggleAI(false);
    }
    if (show && !selected) {
      var list = visibleRows();
      if (list.length) {
        selected = list[0].symbol;
        renderBody();
      }
    }
    renderDetail();
    scheduleChartResize();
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
    var mini = $("desk-mini");
    if (mini && mini._bars && mini._bars.length && window.DeskChart && DeskChart.syncChartSize) {
      DeskChart.syncChartSize(mini, false);
    }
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
    tip.style.left = Math.max(4, Math.min(window.innerWidth - width - 4, rect.left + rect.width / 2 - width / 2)) + "px";
    tip.style.top = (rect.bottom + tipGap()) + "px";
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
    var dEl = $("detail");
    if (dEl && dEl.classList && dEl.classList.contains("on") && dEl.style) {
      dEl.style.width = clampDetailPaneW(detailW, dEl, 320) + "px";
    }
    var sEl = $("s-detail");
    if (sEl && sEl.classList && sEl.classList.contains("on") && sEl.style) {
      sEl.style.width = clampDetailPaneW(stockDetailW, sEl, 300) + "px";
    }
  }

  var detailHome = null;
  var sharedDetailSym = "";
  var sharedDetailRow = null;

  function paintSharedDetailQuote() {
    if (!sharedDetailSym || !sharedDetailRow) return;
    var q = quotes[sharedDetailSym] || {};
    var tone = priceTone(q);
    var head = $("desk-detail-head");
    if (head) {
      head.innerHTML =
        '<div class="dh-top">' + logoHtml(sharedDetailRow) + '<span class="n">' + esc(sharedDetailRow.name || sharedDetailRow.symbol) +
        '</span><span class="c">' + esc(sharedDetailRow.symbol) + "</span></div>" +
        '<div class="dp"><span class="px num ' + tone + '">' + esc(q.last == null ? "--" : fmtNum(q.last, 2)) + "</span>" +
        chHtml(q, tone) + "</div>" +
        sessionLine(q);
    }
    paintDetailFacts(sharedDetailRow);
  }

  var SCR_SCHEMA = (window.DeskGrid && DeskGrid.SCR_SCHEMA) || { columns: [], presets: [] };

  if (window.DeskTable) {
    DeskTable.register("picks", PICKS_SCHEMA);
    DeskTable.subscribe("picks", function () {
      if (typeof renderList === "function") renderList();
    });
    DeskTable.register("screener", SCR_SCHEMA);
    DeskTable.subscribe("screener", function () {
      if (hashPage() === "screener") renderScreener();
    });
  }

  function mountSharedDetail(sym, containerEl, fallbackRow, seedQuote) {
    var el = $("detail");
    if (!el || !containerEl || !sym) return;
    if (!detailHome) detailHome = { parent: el.parentNode, next: el.nextSibling };
    if (el.parentNode !== containerEl) containerEl.appendChild(el);
    sharedDetailSym = sym;
    sharedDetailRow = rows.filter(function (item) { return item.symbol === sym; })[0] || {
      symbol: sym,
      name: (fallbackRow && (fallbackRow.name || fallbackRow.display_name)) || sym
    };
    if (seedQuote && typeof seedQuote === "object") {
      quotes[sym] = Object.assign({}, quotes[sym] || {}, seedQuote);
    }
    el.classList.add("on");
    if (el.style) el.style.width = "100%";
    paintSharedDetailQuote();
    openDetail(sharedDetailRow.symbol);
    paintTabs(sharedDetailRow);
    mountTicket(sharedDetailRow.symbol);
  }

  function updateSharedDetailQuote(sym, q) {
    if (!sym || !q || typeof q !== "object") return;
    quotes[sym] = Object.assign({}, quotes[sym] || {}, q);
    if (sharedDetailSym === sym) {
      paintSharedDetailQuote();
      if (sharedDetailRow && dTab === "行情") paintTabs(sharedDetailRow);
    }
  }

  function updateSharedDetailBook(nextBook) {
    if (!nextBook || typeof nextBook !== "object") return;
    book = nextBook;
    if (sharedDetailSym && sharedDetailRow && dTab === "行情") {
      var market = $("desk-detail-body");
      if (market && window.DeskLongbridge) market.innerHTML = DeskLongbridge.marketHtml(detailCtx(sharedDetailRow));
    }
  }

  function restoreSharedDetail() {
    var el = $("detail");
    if (!el) return;
    if (detailHome && detailHome.parent && el.parentNode !== detailHome.parent) {
      detailHome.parent.insertBefore(el, detailHome.next || null);
    }
    if (sharedDetailSym) {
      sharedDetailSym = "";
      sharedDetailRow = null;
      if (el.style) el.style.width = "";
      el.classList.remove("on");
      closeDetail();
    }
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
    var row = rows.filter(function (item) { return item.symbol === selected; })[0];
    if (!row) return;
    el.classList.add("on");
    if (split) split.hidden = false;
    el.style.width = clampDetailPaneW(detailW, el, 320) + "px";
    var q = quotes[row.symbol] || {};
    var tone = priceTone(q);
    var head = $("desk-detail-head");
    if (head) {
      head.innerHTML =
        '<div class="dh-top">' + logoHtml(row) + '<span class="n">' + esc(row.name || row.symbol) +
        '</span><span class="c">' + esc(row.symbol) + "</span></div>" +
        '<div class="dp"><span class="px num ' + tone + '">' + esc(q.last == null ? "--" : fmtNum(q.last, 2)) + "</span>" +
        chHtml(q, tone) + "</div>" +
        sessionLine(q);
    }
    paintDetailFacts(row);
    openDetail(row.symbol);
    paintTabs(row);
    paintBook();
    mountTicket(row.symbol);
    syncSide();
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
      book: book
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
    fetch("/api/stock/watch?symbol=" + encodeURIComponent(symbol), {
      method: "DELETE",
      credentials: "same-origin",
      keepalive: true
    }).catch(function () {});
  }

  function beginDetailFetch() {
    abortDetailFetch();
    detailAbort = window.AbortController ? new AbortController() : null;
    return detailAbort;
  }

  function paintDetailFacts(row) {
    if (!row || !window.DeskLongbridge) return;
    var html = DeskLongbridge.factsHtml(detailCtx(row));
    var listFacts = $("desk-detail-facts");
    if (listFacts && row.symbol === selected && isListHash(hashPage()) && !stockSymbol()) listFacts.innerHTML = html;
    var stockFacts = $("s-detail-facts");
    if (stockFacts && row.symbol === stockSymbol()) stockFacts.innerHTML = html;
  }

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
        if (stockSymbol() === sym) {
          paintStockHead(sym);
          var row = rows.filter(function (item) { return item.symbol === sym; })[0] || { symbol: sym, name: sym };
          paintDetailFacts(row);
          var side = $("s-detail");
          if (side) {
            var dp = side.querySelector(".dh .dp");
            if (dp) {
              var q = quotes[sym] || {};
              var tone = priceTone(q);
              dp.innerHTML = '<span class="px num ' + tone + '">' + esc(q.last == null ? "--" : fmtNum(q.last, 2)) + "</span>" + chHtml(q, tone);
            }
            var sBody = $("s-detail-body");
            if (sBody && dTab === "行情") paintTabInto(row, sBody);
          }
          if (window._sTab && window._sTab !== "图表") fillStockPane(sym);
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
    if (symbol === selected && isListHash(hashPage()) && !stockSymbol()) return true;
    return symbol === stockSymbol();
  }

  function paintTabInto(row, body) {
    if (!body || !row || !window.DeskLongbridge) return;
    var names = DeskLongbridge.TABS;
    if (names.indexOf(dTab) < 0) dTab = names[0];
    if (dTab === "行情") {
      body.innerHTML = DeskLongbridge.marketHtml(detailCtx(row));
      return;
    }
    if (dTab === "财务") {
      body.innerHTML = DeskLongbridge.financeHtml();
      return;
    }
    if (dTab === "简况") {
      var base = window.DeskDetail ? DeskDetail.profileFields(row, metrics) : [{ k: "公司名称", v: row.name || "" }];
      body.innerHTML = DeskLongbridge.profileHtml(base);
      if (window.DeskDetail) DeskDetail.loadProfile(row.symbol, body, base, detailModuleCtx());
      return;
    }
    body.innerHTML = DeskLongbridge.newsHtml([]);
    if (window.DeskDetail) DeskDetail.loadNews(row.symbol, body, detailModuleCtx());
  }

  function paintTabs(row) {
    var host = $("desk-dtabs");
    var body = $("desk-detail-body");
    if (!window.DeskLongbridge) return;
    if (DeskLongbridge.TABS.indexOf(dTab) < 0) dTab = DeskLongbridge.TABS[0];
    if (host) host.innerHTML = DeskLongbridge.tabButtons(dTab);
    paintTabInto(row, body);
  }

  function bookWanted() {
    // 深度摆盘仍关闭；仅在行情详情可见时为当前焦点的正股请求逐笔成交。
    if (stockSymbol()) return true;
    if (sharedDetailSym) return true;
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

  function mountTicket(symbol) {
    var slot = $("desk-ticket-slot");
    if (!slot) return;
    if (window.OrderHub && OrderHub.destroyOtherTickets) OrderHub.destroyOtherTickets(slot);
    var current = slot.querySelector("[data-order-ticket]");
    if (current && current.getAttribute("data-symbol") === symbol) return;
    if (window.IbkrOrderTicket && IbkrOrderTicket.destroy) {
      Array.prototype.forEach.call(slot.querySelectorAll("[data-order-ticket]"), function (el) {
        IbkrOrderTicket.destroy(el);
      });
    }
    slot.innerHTML = "";
    var node = document.createElement("div");
    node.setAttribute("data-order-ticket", "");
    node.setAttribute("data-symbol", symbol);
    node.setAttribute("data-editable-symbol", "1");
    node.addEventListener("ot:symbolchange", function (ev) {
      var next = ev && ev.detail && ev.detail.symbol ? String(ev.detail.symbol).toUpperCase() : "";
      if (!next || next === selected) return;
      if (rows.some(function (item) { return item && item.symbol === next; })) {
        selected = next;
        paintSelection();
        renderDetail();
      }
    });
    slot.appendChild(node);
    if (window.IbkrOrderTicket && IbkrOrderTicket.mount) IbkrOrderTicket.mount(node);
  }

  function paintListChart(symbol, sc) {
    var host = $("desk-mini");
    if (!host || !symbol || stockSymbol()) return;
    if (host.getAttribute("data-symbol") === symbol && host._bars && host._bars.length) return;
    host.setAttribute("data-symbol", symbol);
    loadChart(symbol, "intraday", host, sc);
  }

  function openDetail(symbol) {
    if (detailOpenSymbol === symbol) {
      if (!sharedDetailSym && !isBooksHash(hashPage())) syncPresence();
      return;
    }
    var lc = lifecycle();
    lc.closeView("desk-detail");
    detailOpenSymbol = symbol;
    var sc = lc.openView("desk-detail");
    detailHold = [metrics[symbol] || null, quotes[symbol] || null];
    if (sc.hold) sc.hold("detail", detailHold);
    sc.track(function () {
      detailHold.length = 0;
      if (detailOpenSymbol === symbol) detailOpenSymbol = "";
      abortDetailFetch();
      releaseDetailWatch();
      var mini = $("desk-mini");
      if (mini) {
        mini.innerHTML = "";
        mini._bars = null;
        mini._chartMeta = null;
        if (mini.removeAttribute) mini.removeAttribute("data-symbol");
      }
    });
    paintListChart(symbol, sc);
    if (!sharedDetailSym && !isBooksHash(hashPage())) {
      if (window.__DESK_TEST) syncPresence();
      else {
        clearTimeout(openDetail._tapeTimer);
        openDetail._tapeTimer = setTimeout(function () { syncPresence(); }, 600);
      }
    }
  }

  function closeDetail() {
    detailOpenSymbol = "";
    lifecycle().closeView("desk-detail");
    detailHold.length = 0;
    var slot = $("desk-ticket-slot");
    if (slot) slot.innerHTML = "";
  }

  function paintSelection() {
    var tb = $("desk-tb");
    if (tb) tb.querySelectorAll("tr[data-symbol]").forEach(function (tr) {
      tr.classList.toggle("sel", tr.getAttribute("data-symbol") === selected);
    });
    var grid = $("grid");
    if (grid) grid.querySelectorAll(".gc").forEach(function (cell) {
      cell.classList.toggle("sel", cell.getAttribute("data-symbol") === selected);
    });
  }

  function rememberListScroll() {
    var wrap = $("desk-tablewrap");
    if (!wrap) return;
    listScrollTop = wrap.scrollTop || 0;
  }

  function restoreListScroll() {
    var wrap = $("desk-tablewrap");
    if (!wrap) return;
    wrap.scrollTop = listScrollTop || 0;
  }

  function scrollSelectedIntoView() {
    if (gridOn) {
      var src = gridUniverse();
      var idx = -1;
      var n = [1, 2, 4, 6, 9].indexOf(gridLay) >= 0 ? gridLay : 9;
      for (var i = 0; i < src.length; i++) {
        if (src[i] && src[i].symbol === selected) idx = i;
      }
      if (idx >= 0) {
        var page = Math.floor(idx / n);
        if (page !== gridPage) {
          gridPage = page;
          renderGrid();
          return;
        }
      }
    }
    var wrap = $("desk-tablewrap");
    if (!wrap || !selected) return;
    var tr = wrap.querySelector('tr[data-symbol="' + selected + '"]');
    if (!tr) return;
    var top = tr.offsetTop || 0;
    var bottom = top + (tr.offsetHeight || 0);
    var viewTop = wrap.scrollTop || 0;
    var viewBot = viewTop + (wrap.clientHeight || 0);
    if (viewBot > 0 && bottom > viewBot) wrap.scrollTop = bottom - wrap.clientHeight;
    else if (top < viewTop) wrap.scrollTop = top;
    listScrollTop = wrap.scrollTop || 0;
  }

  function commitSelection(symbol) {
    if (!symbol || symbol !== selected || stockSymbol() || effectiveListSideHidden()) return;
    if (!isListHash(hashPage())) return;
    renderDetail();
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

  function select(symbol, opts) {
    opts = opts || {};
    if (!symbol) return;
    var same = symbol === selected;
    selected = symbol;
    // 单击不能整表 innerHTML。刚点中的那一行会被拆掉，浏览器要求两次点击落在同一个元素上才派发 dblclick，双击就进不了个股页。
    paintSelection();
    if (opts.fromKey) scrollSelectedIntoView();
    // 右栏收起只走按钮。点行不把它重新打开，也不为还没展开的栏订行情。
    if (effectiveListSideHidden()) return;
    if (same && detailOpenSymbol === symbol) return;
    if (opts.now) {
      clearTimeout(rowClickTimer);
      rowClickTimer = 0;
      commitSelection(symbol);
      return;
    }
    // 高亮立刻变。详情、订阅和图等双击判定过去再做，避免双击先多发一轮单击请求。
    clearTimeout(rowClickTimer);
    rowClickTimer = setTimeout(function () {
      rowClickTimer = 0;
      commitSelection(symbol);
    }, ROW_CLICK_MS);
  }

  function renderStatus() {
    var bar = $("desk-status");
    if (!bar) return;
    var now = new Date();
    var et = now.toLocaleTimeString("en-GB", { timeZone: "America/New_York", hour12: false });
    var hk = now.toLocaleTimeString("en-GB", { timeZone: "Asia/Hong_Kong", hour12: false });
    var on = bar.getAttribute("data-connected") === "1";
    var acct = $("card-account");
    var acctHead = $("acct-head");
    if (acct && acctHead && acct.textContent) acctHead.textContent = acct.textContent.replace(/^账户\s*/, "");
    bar.innerHTML =
      '<span class="sp"></span>' +
      '<span class="ix"><span class="k">美东</span><span>' + et + "</span></span>" +
      '<span class="ix"><span class="k">香港</span><span>' + hk + "</span></span>" +
      '<span class="dot' + (on ? "" : " off") + '"></span>';
  }

  function loadMetrics(sc) {
    if (!window.fetch) return;
    var ctrl = window.AbortController ? new AbortController() : null;
    if (ctrl && sc && sc.track) sc.track(function () { ctrl.abort(); });
    var opts = { credentials: "same-origin" };
    if (ctrl) opts.signal = ctrl.signal;
    fetch("/api/picks/metrics", opts).then(function (res) {
      if (!res.ok) return null;
      return res.json();
    }).then(function (body) {
      if (!body || !body.rows) return;
      if (body.screening && typeof body.screening === "object") {
        screeningCfg = Object.assign({}, screeningCfg, body.screening);
      }
      metrics = {};
      body.rows.forEach(function (row) {
        if (!row || !row.symbol) return;
        var item = {};
        METRIC_KEYS.forEach(function (key) { item[key] = row[key] == null ? null : row[key]; });
        metrics[row.symbol] = item;
      });
      var cache = lifecycle().cache("desk-metrics", 12);
      Object.keys(metrics).forEach(function (sym) { cache.set(sym, metrics[sym]); });
      renderBody();
      if (hashPage() === "screener") renderScreener();
      if (selected) renderDetail();
      if (stockSymbol()) refreshStockFacts(stockSymbol());
    }).catch(function () {});
  }

  var stockDetails = {};
  var analysisCtrl = null;
  var todayNewsFeed = null;
  var todayNewsLoading = false;
  var todayNewsFilter = "all";

  function loadTodayNews(sym, force) {
    if (!sym || (todayNewsFeed && !force) || (todayNewsLoading && !force)) return;
    todayNewsLoading = true;
    fetch("/api/news" + (force ? "?refresh=1" : ""), { credentials: "same-origin" }).then(function (res) {
      return res && res.ok ? res.json() : null;
    }).then(function (data) {
      todayNewsLoading = false;
      if (!data) return;
      todayNewsFeed = data;
      if (stockSymbol() === sym && window._sTab === "今日") fillStockPane(sym);
    }).catch(function () { todayNewsLoading = false; });
  }

  function abortAnalysisFetch() {
    if (!analysisCtrl) return;
    try { analysisCtrl.abort(); } catch (err) {}
    analysisCtrl = null;
  }

  function applyStockDetailData(sym, data) {
    if (!sym || !data) return;
    if (window.DeskDetail) {
      DeskDetail.mergeStockDetailPayload(sym, data, detailModuleCtx());
      return;
    }
    if (data.analysis || data.company || data.picks) stockDetails[sym] = data;
    var dq = data.quote;
    if (dq && typeof dq === "object") {
      var prevQ = quotes[sym] || {};
      var merged = Object.assign({}, prevQ);
      if (dq.last != null && !isNaN(Number(dq.last))) merged.last = Number(dq.last);
      if (dq.open != null && !isNaN(Number(dq.open))) merged.open = Number(dq.open);
      if (dq.high != null && !isNaN(Number(dq.high))) merged.high = Number(dq.high);
      if (dq.low != null && !isNaN(Number(dq.low))) merged.low = Number(dq.low);
      if (dq.prev_close != null && !isNaN(Number(dq.prev_close))) merged.prev = Number(dq.prev_close);
      if (dq.change != null && !isNaN(Number(dq.change))) merged.chg = Number(dq.change);
      if (dq.change_pct != null && !isNaN(Number(dq.change_pct))) merged.pct = Number(dq.change_pct);
      if (dq.volume != null && !isNaN(Number(dq.volume))) merged.vol = Number(dq.volume);
      quotes[sym] = merged;
    }
    detailModuleCtx().onStockMerged(sym);
  }

  function loadStockAnalysis(sym) {
    if (!sym) return;
    abortAnalysisFetch();
    analysisCtrl = window.AbortController ? new AbortController() : null;
    var opts = { credentials: "same-origin" };
    if (analysisCtrl) opts.signal = analysisCtrl.signal;
    fetch("/api/stock/" + encodeURIComponent(sym) + "?chart=day&rth=1&watch=0", opts).then(function (res) {
      return res && res.ok ? res.json() : null;
    }).then(function (data) {
      if (data && data.ok) applyStockDetailData(sym, data);
    }).catch(function () {});
  }

  var STOCK_PANE_TABS = ["图表", "期权链", "今日", "财务", "估值", "档案", "简况"];

  function writeStockTabs() {
    var tabs = $("s-tabs");
    if (!window._sTab || STOCK_PANE_TABS.indexOf(window._sTab) < 0) window._sTab = "图表";
    if (tabs) {
      tabs.innerHTML = STOCK_PANE_TABS.map(function (name) {
        return '<button type="button" class="st' + (name === window._sTab ? " on" : "") + '" data-st="' + name + '">' + name + "</button>";
      }).join("");
    }
    return STOCK_PANE_TABS.slice();
  }

  function refreshStockFacts(sym) {
    var row = rows.filter(function (item) { return item.symbol === sym; })[0] || { symbol: sym, name: sym };
    writeStockTabs();
    paintDetailFacts(row);
    if (window._sTab && window._sTab !== "图表") fillStockPane(sym);
  }

  function stockSymbol() {
    var raw = (location.hash || "").replace(/^#/, "");
    var parts = raw.split(/[/?]/);
    if (parts[0] !== "stock" || !parts[1]) return "";
    try { return decodeURIComponent(parts[1]).toUpperCase(); } catch (err) { return ""; }
  }

  function clearDeskCaches(keepSymbol) {
    var kept = keepSymbol && quotes[keepSymbol] ? quotes[keepSymbol] : null;
    quotes = {};
    if (kept) quotes[keepSymbol] = kept;
    metrics = {};
    book = null;
    ["desk-quotes", "desk-metrics", "desk-book"].forEach(function (name) {
      var cache = lifecycle().cache(name, 12);
      if (cache && cache.clear) cache.clear();
    });
  }

  function syncChrome() {
    var rawHash = (location.hash || "").replace(/^#/, "").split(/[?&/]/)[0];
    if (rawHash === "drafts" || rawHash === "ai-drafts" || rawHash === "place") {
      var wantDrawer = rawHash === "place";
      if (typeof history !== "undefined" && history.replaceState) history.replaceState(null, "", "#orders");
      else location.hash = "orders";
      if (wantDrawer && window.OrderHub && OrderHub.openGlobalDrawer) OrderHub.openGlobalDrawer({ symbol: "" });
    }
    var id = hashPage();
    var sym = stockSymbol();
    var list = isListHash(id) && !sym;
    var screener = id === "screener";
    var books = isBooksHash(id) && !sym;
    var desk = list || !!sym || screener || books;
    var nextKey = sym ? "stock:" + sym : (screener ? "screener" : (books ? "books:" + id : (list ? "list" : id || "legacy")));
    if (sym && viewKey !== nextKey) stockSideHidden = false;
    if (viewKey === "list" && nextKey !== "list") rememberListScroll();
    if (viewKey && viewKey !== nextKey) clearDeskCaches(sym);
    viewKey = nextKey;
    if (window.OrderHub && OrderHub.onPageSwitch) OrderHub.onPageSwitch(sym ? "stock" : id);
    document.body.classList.toggle("desk-legacy", !desk);
    if (!desk && window.PanelRender && PanelRender.flushDeferred) PanelRender.flushDeferred();
    var vList = $("vList");
    var vStock = $("vStock");
    var vScr = $("vScreener");
    var vBooks = $("vBooks");
    if (vList) vList.classList.toggle("on", list);
    if (vStock) vStock.classList.toggle("on", !!sym);
    if (vScr) vScr.classList.toggle("on", screener);
    if (vBooks) vBooks.classList.toggle("on", books);
    document.querySelectorAll(".sidenav .nv").forEach(function (btn) {
      var nav = btn.getAttribute("data-nav");
      var on = false;
      if (nav === "list") on = list || !!sym;
      else if (nav === "screener") on = screener;
      else if (nav === "reports") on = !!REPORTS[id];
      else if (nav === "ai") on = !!($("ai-mask") && !$("ai-mask").hidden);
      else if (nav === "orders") on = id === "orders" || id === "fills";
      else if (nav === "overview") on = id === "returns";
      else on = nav === id;
      btn.classList.toggle("on", on);
    });
    ["fly-reports"].forEach(function (fid) {
      var fly = $(fid);
      if (!fly) return;
      fly.querySelectorAll("a").forEach(function (link) {
        link.classList.toggle("on", link.getAttribute("data-page") === id);
      });
    });
    paintTopQuick();
    var lc = lifecycle();
    if (window.DeskBooks) {
      if (books) DeskBooks.open(id);
      else DeskBooks.close({ keepLines: list || !!sym || screener });
    }
    if ((!sym || window._sTab !== "期权链") && window.DeskOptions && DeskOptions.releaseIfOwned) {
      DeskOptions.releaseIfOwned();
    }
    if (list) {
      lc.closeView("desk-legacy");
      lc.closeView("desk-stock");
      activeStockScope = null;
      if (!listScope) {
        listScope = lc.openView("desk-list");
        listScope.interval(renderStatus, 30000);
        listScope.interval(function () { pullQuotes(listScope); }, 2000);
        loadMetrics(listScope);
        pullQuotes(listScope);
      }
      if (!selected) {
        var firstPick = visibleRows()[0];
        if (firstPick) selected = firstPick.symbol;
      }
      renderList();
      restoreListScroll();
      if (selected && !effectiveListSideHidden() && detailOpenSymbol !== selected && !rowClickTimer) renderDetail();
      syncPresence();
    } else if (screener) {
      if (listScope) {
        lc.closeView("desk-list");
        listScope = null;
      }
      lc.closeView("desk-stock");
      lc.closeView("desk-legacy");
      closeDetail();
      renderScreener();
      syncPresence().then(function () { pullQuotes(null); });
    } else if (sym) {
      if (listScope) {
        lc.closeView("desk-list");
        listScope = null;
      }
      lc.closeView("desk-legacy");
      closeDetail();
      renderStock(sym);
      syncPresence();
    } else if (books) {
      if (listScope) {
        lc.closeView("desk-list");
        listScope = null;
      }
      lc.closeView("desk-stock");
      lc.closeView("desk-legacy");
      closeDetail();
    } else {
      if (listScope) {
        lc.closeView("desk-list");
        listScope = null;
      }
      lc.closeView("desk-stock");
      closeDetail();
      var legacy = lc.openView("desk-legacy");
      legacy.track(function () {});
      syncPresence();
    }
    if (typeof window.scrollTo === "function") {
      try { window.scrollTo(0, 0); } catch (err) {}
    }
    renderStatus();
    syncSide();
    applyStockWatch();
  }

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

  function presencePayload(active, symbols, bookSym) {
    return { active: !!active, symbols: symbols || [], indices: indicesOn, book: bookSym || "" };
  }

  function postPresence(payload, useBeacon) {
    var json = JSON.stringify(payload);
    if (useBeacon && navigator.sendBeacon) {
      var blob = new Blob([json], { type: "application/json" });
      if (navigator.sendBeacon("/api/picks/presence", blob)) return;
    }
    var opts = {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: json
    };
    if (useBeacon) opts.keepalive = true;
    return fetch("/api/picks/presence", opts);
  }

  var PICKS_GRACE_MS = 60000;
  var lastListSymbols = [];
  var picksGraceTimer = null;

  function clearPicksGrace() {
    if (picksGraceTimer) {
      clearTimeout(picksGraceTimer);
      picksGraceTimer = null;
    }
  }

  function syncPresence(expireGrace) {
    var sym = stockSymbol();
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
    var req = postPresence(presencePayload(symbols.length > 0 || !!bookSym, symbols, bookSym), false);
    if (!req || !req.then) return Promise.resolve(null);
    return req.then(function (res) { return res && res.ok ? res.json() : null; }).then(function (body) {
      if (body && body.book) book = body.book;
      else if (body) book = body.book || null;
      paintBook();
      return body;
    }).catch(function () { return null; });
  }

  function pullQuotes(sc) {
    if (sc && typeof document !== "undefined" && document.hidden && !window.__DESK_TEST) return;
    var ctrl = window.AbortController ? new AbortController() : null;
    if (ctrl && sc && sc.track) sc.track(function () { ctrl.abort(); });
    var opts = { credentials: "same-origin" };
    if (ctrl) opts.signal = ctrl.signal;
    fetch("/api/picks/quotes", opts).then(function (res) {
      return res.ok ? res.json() : null;
    }).then(function (body) {
      if (!body) return;
      if (body.session) quoteSession = body.session;
      var flashes = [];
      var anyChanged = false;
      (body.rows || []).forEach(function (row) {
        if (!row || !row.symbol) return;
        var prev = quotes[row.symbol];
        if (!prev) anyChanged = true;
        else if (prev.last !== row.last || prev.pct !== row.pct || prev.vol !== row.vol || prev.pre !== row.pre || prev.post !== row.post || prev.night !== row.night || prev.stale !== row.stale || prev.iv !== row.iv) {
          anyChanged = true;
        }
        if (prev && prev.last != null && row.last != null && Number(prev.last) !== Number(row.last)) {
          flashes.push({ symbol: row.symbol, dir: Number(row.last) > Number(prev.last) ? 1 : -1 });
        }
        if (prev) {
          var merged = Object.assign({}, prev);
          Object.keys(row).forEach(function (k) {
            if (row[k] != null && row[k] !== "") merged[k] = row[k];
          });
          quotes[row.symbol] = merged;
        } else {
          quotes[row.symbol] = row;
        }
      });
      (body.indices || []).forEach(function (row) {
        if (row && row.symbol) quotes[row.symbol] = row;
      });
      indices = body.indices || indices;
      if (body.book) book = body.book;
      var statusBar = $("desk-status");
      if (statusBar && (body.connected === false || body.stale === true)) statusBar.setAttribute("data-connected", "0");
      else if (statusBar && body.connected === true && body.stale !== true) statusBar.setAttribute("data-connected", "1");
      if ((isListHash(hashPage()) && !stockSymbol()) || window.__DESK_TEST) {
        if (anyChanged || window.__DESK_TEST) renderBody();
        flashes.forEach(function (item) { flashCell(item.symbol, item.dir); });
      }
      if (hashPage() === "screener" && anyChanged) renderScreener();
      var row = selected ? rows.filter(function (item) { return item.symbol === selected; })[0] : null;
      if (row && isListHash(hashPage()) && !stockSymbol()) {
        var q = quotes[row.symbol] || {};
        var px = document.querySelector("#desk-detail-head .px");
        var ch = document.querySelector("#desk-detail-head .ch");
        if (px) {
          px.textContent = q.last == null ? "--" : fmtNum(q.last, 2);
          px.className = "px num " + priceTone(q);
        }
        if (ch) {
          ch.className = "ch num " + priceTone(q);
          ch.innerHTML = chInner(q);
        }
        var sess = document.querySelector("#desk-detail-head .dsess");
        if (sess) sess.outerHTML = sessionLine(q);
        paintDetailFacts(row);
        if (dTab === "行情") {
          var market = $("desk-detail-body");
          if (market && window.DeskLongbridge) market.innerHTML = DeskLongbridge.marketHtml(detailCtx(row));
        }
      } else if (sharedDetailSym) {
        paintSharedDetailQuote();
      }
      renderStatus();
      paintTopQuick();
      paintBook();
      if (gridOn) {
        document.querySelectorAll("#grid .gc").forEach(function (cell) {
          var sym = cell.getAttribute("data-symbol");
          var quote = quotes[sym] || {};
          var span = cell.querySelector("[data-gp]");
          if (!span) return;
          span.textContent = quote.last == null ? "--" : fmtNum(quote.last, 2) + " (" + fmtPct(quote.pct) + ")";
          span.className = "num " + priceTone(quote);
          redrawGridChart(sym);
        });
      }
      var sym = stockSymbol();
      if (sym) {
        paintStockHead(sym);
        if (bTab === "持仓") paintHoldings(sym);
      }
    }).catch(function () {});
  }

  function flashCell(symbol, dir) {
    var td = document.querySelector('#desk-tb tr[data-symbol="' + symbol + '"] td[data-k="last"]');
    if (!td) return;
    td.classList.remove("td-flash-up", "td-flash-down");
    void td.offsetWidth;
    td.classList.add(dir > 0 ? "td-flash-up" : "td-flash-down");
  }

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
  function redrawGridChart(sym) { if (window.DeskChart) DeskChart.redrawGridChart(sym); }
  function clearCrosshair(el) { if (window.DeskChart) DeskChart.clearCrosshair(el); }

  function renderStock(sym) {
    if (stockSimple && window._sTab !== "图表") window._sTab = "图表";
    applyStockWatch();
    var lc = lifecycle();
    lc.closeView("desk-stock");
    var sc = lc.openView("desk-stock");
    sc.track(function () {
      abortDetailFetch();
      releaseDetailWatch();
      abortBottomFetch();
      abortAnalysisFetch();
      if (window.DeskOptions && DeskOptions.releaseIfOwned) DeskOptions.releaseIfOwned();
    });
    sc.interval(function () { pullQuotes(sc); }, 2000);
    paintStockHead(sym);
    var stockScope = sc;
    activeStockScope = sc;
    var periods = $("s-periods");
    if (periods) {
      periods.innerHTML = PERIODS.map(function (pair) {
        return '<button type="button" class="pd' + (pair[0] === sPeriod ? " on" : "") + '" data-p="' + pair[0] + '">' + pair[1] + "</button>";
      }).join("") +
        '<span class="pbar-zoom"><button type="button" class="pd pz" data-zoom="in" title="放大时间轴 (滚轮向上)">+</button>' +
        '<button type="button" class="pd pz" data-zoom="out" title="缩小时间轴 (滚轮向下)">-</button>' +
        '<button type="button" class="pd pz" data-zoom="reset" title="重置缩放 (双击图表)">重置</button></span>';
    }
    if (window.DeskChart && DeskChart.mountStockChartChrome) {
      DeskChart.mountStockChartChrome({
        symbol: sym,
        period: sPeriod,
        scope: sc,
        periodsEl: periods,
        onSelectPeriod: function (nextP) {
          sPeriod = nextP;
          renderStock(stockSymbol());
        }
      });
    }
    var row = rows.filter(function (item) { return item.symbol === sym; })[0] || { symbol: sym, name: sym };
    writeStockTabs();
    var chartOn = window._sTab === "图表";
    var pane = $("s-pane");
    if (pane) pane.classList.toggle("off", !chartOn);
    if (chartOn) {
      paintOhlc(null);
      loadChart(sym, sPeriod, $("big-chart"), sc);
    } else {
      fillStockPane(sym);
      if (!stockDetails[sym]) loadStockAnalysis(sym);
    }
    fillStockSide(row);
    paintBottom(sym);
    loadMetrics(stockScope);
    syncPresence().then(function () { pullQuotes(stockScope); });
  }

  function switchStockTab(nextTab) {
    var sym = stockSymbol();
    if (!sym || !nextTab || window._sTab === nextTab) return;
    if (window._sTab === "期权链" && nextTab !== "期权链" && window.DeskOptions && DeskOptions.releaseIfOwned) {
      DeskOptions.releaseIfOwned();
    }
    window._sTab = nextTab;
    writeStockTabs();
    var chartOn = window._sTab === "图表";
    var pane = $("s-pane");
    if (pane) pane.classList.toggle("off", !chartOn);
    if (chartOn) {
      var chartEl = $("big-chart");
      if (chartEl && chartEl._bars && chartEl._bars.length) {
        paintOhlc(chartEl._bars[chartEl._bars.length - 1]);
        if (chartEl._dirtyRefs) { chartEl._dirtyRefs = false; redrawZoomedChart(chartEl); }
        scheduleChartResize();
      } else {
        paintOhlc(null);
        loadChart(sym, sPeriod, chartEl, activeStockScope);
      }
    } else {
      if (window.DeskChart && DeskChart.closePopups) DeskChart.closePopups();
      fillStockPane(sym);
      if (!stockDetails[sym]) loadStockAnalysis(sym);
    }
  }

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

  function fillStockPane(sym) {
    if (window.DeskAnalysis) DeskAnalysis.fillStockPane(sym, analysisCtx());
  }

  function fillStockSide(row) {
    var el = $("s-detail");
    var split = $("s-split-d");
    if (!el || !row || !window.DeskLongbridge) return;
    var sideHidden = stockSideHidden;
    if (sideHidden) {
      el.classList.remove("on");
      if (split) split.hidden = true;
      paintBook();
      syncSide();
      return;
    }
    el.classList.add("on");
    if (split) split.hidden = false;
    if (el.style) el.style.width = clampDetailPaneW(stockDetailW, el, 300) + "px";
    var q = quotes[row.symbol] || {};
    var tone = priceTone(q);
    if (DeskLongbridge.TABS.indexOf(dTab) < 0) dTab = DeskLongbridge.TABS[0];
    el.innerHTML = '<div class="dh"><div class="dh-top">' + logoHtml(row) +
      '<span class="n">' + esc(row.name || row.symbol) + '</span><span class="c">' + esc(row.symbol) + "</span></div>" +
      '<div class="dp"><span class="px num ' + tone + '">' + esc(q.last == null ? "--" : fmtNum(q.last, 2)) + "</span>" +
      chHtml(q, tone) + "</div>" +
      sessionLine(q) + '</div><div id="s-ticket"></div><div class="dscroll"><div id="s-detail-facts">' + DeskLongbridge.factsHtml(detailCtx(row)) + "</div>" +
      DeskLongbridge.tabsHtml(dTab) + '<div id="s-detail-body"></div></div>';
    paintTabInto(row, $("s-detail-body"));
    var slot = $("s-ticket");
    if (slot && window.IbkrOrderTicket && IbkrOrderTicket.mount) {
      if (window.OrderHub && OrderHub.destroyOtherTickets) OrderHub.destroyOtherTickets(slot);
      var node = document.createElement("div");
      node.setAttribute("data-order-ticket", "");
      node.setAttribute("data-symbol", row.symbol);
      node.setAttribute("data-editable-symbol", "1");
      slot.appendChild(node);
      IbkrOrderTicket.mount(node);
    }
    paintBook();
    syncSide();
  }

  var bottomCtrl = null;

  function abortBottomFetch() { if (window.DeskAnalysis) DeskAnalysis.abortBottomFetch(); }
  function paintHoldings(sym) { if (window.DeskAnalysis) DeskAnalysis.paintHoldings(sym, analysisCtx()); }
  function handleBottomAction(btn) { if (window.DeskAnalysis) DeskAnalysis.handleBottomAction(btn, analysisCtx()); }

  function onTicketCommitted(sym) {
    var cur = stockSymbol();
    if (!cur || (sym && sym !== cur)) return;
    if (!bTab) bTab = "交易";
    paintBottom(cur);
  }

  function paintBottom(sym) {
    if (window.DeskAnalysis) DeskAnalysis.paintBottom(sym, analysisCtx());
  }

  function paintStockCore(q) {
    var el = $("s-core");
    if (!el) return;
    if (!stockSimple) {
      el.innerHTML = "";
      return;
    }
    q = q || {};
    var vol = q.vol == null || q.vol === "" ? "--" : fVol(q.vol);
    el.innerHTML = '<div class="ohlc num">' +
      '<span><span class="k">今开</span><span class="v">' + esc(fmtNum(q.open, 2)) + "</span></span>" +
      '<span><span class="k">最高</span><span class="v">' + esc(fmtNum(q.high, 2)) + "</span></span>" +
      '<span><span class="k">最低</span><span class="v">' + esc(fmtNum(q.low, 2)) + "</span></span>" +
      '<span><span class="k">昨收</span><span class="v">' + esc(fmtNum(q.prev, 2)) + "</span></span>" +
      '<span><span class="k">成交量</span><span class="v">' + esc(vol) + "</span></span>" +
      "</div>";
  }

  function applyFollowList(list, wlRows) {
    if (window.DeskFollow) DeskFollow.applyFollowList(followState, list, wlRows, followCtx());
  }
  function moveFollowSymbol(sym, delta) {
    if (window.DeskFollow) DeskFollow.moveFollowSymbol(followState, sym, delta, followCtx());
  }
  function openFollowTab() {
    followState.ghostOrder = [];
    group = "关注";
    if (!isListHash(hashPage()) || stockSymbol()) location.hash = "picks";
    renderList();
    syncPresence();
  }
  function refreshCurrentPage() {
    if (window.DeskFollow) DeskFollow.refreshCurrentPage(followState, followCtx());
  }
  function loadFollowSymbols() {
    if (window.DeskFollow) DeskFollow.loadFollowSymbols(followState, followCtx());
  }
  function toggleFollowSymbol(sym) {
    if (window.DeskFollow) DeskFollow.toggleFollowSymbol(followState, sym, followCtx());
  }
  function paintTopQuick() {
    if (window.DeskFollow) DeskFollow.paintTopQuick(followState, followCtx());
  }

  function paintStockHead(sym) {
    paintTopQuick();
    var q = quotes[sym] || {};
    var named = rows.filter(function (item) { return item.symbol === sym; })[0];
    var row = named || { symbol: sym, name: sym };
    var head = $("s-head");
    var tone = priceTone(q);
    if (head) {
      var back = '<button type="button" class="ib" id="s-back">返回</button><span class="sym">' + esc(sym) + "</span>";
      var isFollowed = followState.symbols.indexOf(sym) >= 0;
      var starBtn = '<button type="button" class="sq-star' + (isFollowed ? " on" : "") + '" data-follow-toggle="' + esc(sym) + '" title="加入/移出顶部「关注」快捷栏">' +
        (isFollowed ? "★ 已关注" : "☆ 关注") + "</button>";
      if (stockSimple) {
        head.innerHTML = back +
          '<span class="snm">' + esc(named && named.name ? named.name : "--") + "</span>" +
          '<span class="sq num ' + tone + '">' + esc(q.last == null ? "--" : fmtNum(q.last, 2)) + "</span>" +
          '<span class="schg num ' + tone + '">' + esc(fmtChg(q.chg)) + "</span>" +
          '<span class="spct num ' + tone + '">' + esc(fmtPct(q.pct)) + "</span>" + starBtn;
      } else {
        head.innerHTML = back +
          '<span class="num ' + tone + '">' + esc(q.last == null ? "--" : fmtNum(q.last, 2)) +
          " (" + esc(fmtPct(q.pct)) + ")</span>" + starBtn;
      }
    }
    paintStockCore(q);
    paintBook();
    var px = document.querySelector("#s-detail .px");
    if (px) {
      px.textContent = q.last == null ? "--" : fmtNum(q.last, 2);
      px.className = "px num " + tone;
    }
    var ch = document.querySelector("#s-detail .ch");
    if (ch) {
      ch.className = "ch num " + tone;
      ch.innerHTML = chInner(q);
    }
    var line = sessionLine(q);
    var sess = document.querySelector("#s-detail .dsess");
    if (line) {
      if (sess) sess.outerHTML = line;
      else {
        var dp = document.querySelector("#s-detail .dp");
        if (dp) dp.insertAdjacentHTML("afterend", line);
      }
    } else if (sess) sess.remove();
    paintDetailFacts(row);
    if (dTab === "行情") {
      var market = $("s-detail-body");
      if (market && window.DeskLongbridge) market.innerHTML = DeskLongbridge.marketHtml(detailCtx(row));
    }
  }

  function gridSourceName() {
    if (gridSrc === "custom") return "custom";
    if (gridSrc && (["全部", "关注"].indexOf(gridSrc) >= 0 || (boot.groups || []).indexOf(gridSrc) >= 0)) return gridSrc;
    return group;
  }

  function gridUniverse() {
    var src = gridSourceName();
    if (src === "custom") {
      var cells = (gridCells || []).filter(function (sym) { return rows.some(function (row) { return row.symbol === sym; }); });
      var seen = {};
      cells.forEach(function (sym) { seen[sym] = 1; });
      visibleRows().concat(rows).forEach(function (row) {
        if (cells.length >= 9) return;
        if (!seen[row.symbol]) { cells.push(row.symbol); seen[row.symbol] = 1; }
      });
      return cells.slice(0, gridLay).map(function (sym) {
        return rows.filter(function (row) { return row.symbol === sym; })[0];
      }).filter(Boolean);
    }
    var saved = group;
    if (src !== group) { group = src; }
    var list = visibleRows();
    group = saved;
    return list;
  }

  function gridPageList() {
    var src = gridUniverse();
    var n = [1, 2, 4, 6, 9].indexOf(gridLay) >= 0 ? gridLay : 9;
    var custom = gridSourceName() === "custom";
    var pages = custom ? 1 : Math.max(1, Math.ceil(src.length / n));
    gridPage = custom ? 0 : Math.max(0, Math.min(gridPage, pages - 1));
    return { list: custom ? src.slice(0, n) : src.slice(gridPage * n, gridPage * n + n), pages: pages, n: n };
  }

  function toCustomGrid() {
    if (gridSourceName() === "custom") return;
    var page = gridPageList();
    var cur = page.list.map(function (row) { return row.symbol; });
    var rest = (gridCells || []).filter(function (sym) { return cur.indexOf(sym) < 0; });
    gridCells = cur.concat(rest).slice(0, 9);
    gridSrc = "custom";
    saveJSON("desk.gCells", gridCells);
    saveJSON("desk.gSrc", gridSrc);
  }

  function gridCtx() {
    return {
      rows: rows,
      quotes: quotes,
      metrics: metrics,
      getGridOn: function () { return gridOn; },
      getGridLay: function () { return gridLay; },
      getGridPeriod: function () { return gridPeriod; },
      getGridPage: function () { return gridPage; },
      getSelected: function () { return selected; },
      getListScope: function () { return listScope; },
      getScrState: function () { return scrState; },
      getScreeningCfg: function () { return screeningCfg; },
      isScanBusy: function () { return scanBusy; },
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
    if (window.DeskGrid) DeskGrid.renderGrid(gridCtx());
  }

  function onSnapshot(snap) {
    if (!snap) return;
    if (snap.watchlist && Array.isArray(snap.watchlist.symbols)) applyFollowList(snap.watchlist.symbols, snap.watchlist.rows);
    var sym = stockSymbol();
    if (sym && bTab === "持仓") paintHoldings(sym);
    if (sym && window.DeskChart && DeskChart.syncHoldingsFromSnapshot) DeskChart.syncHoldingsFromSnapshot(snap, sym);
  }

  function paintPushedChart(msg) {
    if (window.DeskChart) DeskChart.paintPushedChart(msg, sPeriod);
  }

  function onStock(msg) {
    if (!msg || !msg.symbol) return;
    var sym = String(msg.symbol).toUpperCase();
    if (sym === selected || sym === sharedDetailSym || sym === stockSymbol()) pullQuotes(listScope);
    if (sym === stockSymbol()) paintPushedChart(msg);
  }

  function openCmd(opt) {
    cmd.open = true;
    cmd.idx = 0;
    cmdPick = opt && opt.pick ? opt.pick : null;
    var mask = $("cmd");
    if (mask) {
      mask.hidden = false;
      mask.classList.toggle("at", !!(opt && opt.anchor));
    }
    var input = $("cmdq");
    var box = mask ? mask.querySelector(".cmdbox") : null;
    if (box && opt && opt.anchor) {
      var rect = opt.anchor.getBoundingClientRect();
      box.style.left = Math.max(8, rect.left) + "px";
      box.style.top = Math.max(8, rect.bottom + 4) + "px";
    } else if (box) {
      box.style.left = "";
      box.style.top = "";
    }
    if (input) {
      input.value = opt && opt.seed ? opt.seed : "";
      input.focus();
      var end = input.value.length;
      if (input.setSelectionRange) input.setSelectionRange(end, end);
    }
    renderCmd();
    if (window.DeskCore) DeskCore.pushEsc("desk-cmd", closeCmd);
  }

  function closeCmd() {
    if (window.DeskCore) DeskCore.popEsc("desk-cmd");
    cmd.open = false;
    cmdPick = null;
    var mask = $("cmd");
    if (mask) { mask.hidden = true; mask.classList.remove("at"); }
    var input = $("cmdq");
    if (input) input.value = "";
  }

  function normalizeCmdQuery(text) {
    var v = String(text || "").replace(/[\uFF10-\uFF19]/g, function (ch) {
      return String.fromCharCode(ch.charCodeAt(0) - 0xFF10 + 48);
    });
    v = v.replace(/[\s\u3000]+/g, "").toUpperCase();
    if (v.slice(-3) === ".US") v = v.slice(0, -3);
    return v;
  }

  function cmdSeedChar(key) {
    if (!key || key.length !== 1) return "";
    var code = key.charCodeAt(0);
    if (code >= 0xFF10 && code <= 0xFF19) return String.fromCharCode(code - 0xFF10 + 48);
    if ((code >= 48 && code <= 57) || (code >= 65 && code <= 90) || (code >= 97 && code <= 122)) return key;
    return "";
  }

  function cmdLookup(sym) {
    var key = String(sym || "").trim().toUpperCase();
    if (!key) return null;
    var i;
    for (i = 0; i < rows.length; i++) {
      if (String(rows[i].symbol || "").trim().toUpperCase() === key) return { symbol: key, name: rows[i].name || key };
    }
    var catalog = boot.catalog || [];
    for (i = 0; i < catalog.length; i++) {
      if (String(catalog[i].symbol || "").trim().toUpperCase() === key) return { symbol: key, name: catalog[i].name || key };
    }
    return { symbol: key, name: key };
  }

  function cmdPool() {
    var seen = {};
    var out = [];
    function push(row) {
      var item = cmdLookup(row && row.symbol);
      if (!item || seen[item.symbol]) return;
      seen[item.symbol] = 1;
      out.push(item);
    }
    rows.forEach(push);
    (boot.catalog || []).forEach(push);
    return out;
  }

  function cmdItems(text) {
    var v = normalizeCmdQuery(text);
    if (!v) {
      var seen = {};
      var out = [];
      recent.concat(watch).forEach(function (sym) {
        var key = String(sym || "").trim().toUpperCase();
        if (!key || seen[key]) return;
        seen[key] = 1;
        out.push(cmdLookup(key));
      });
      return out;
    }
    function rank(row) {
      var sym = row.symbol.toUpperCase();
      var name = String(row.name || "").toUpperCase();
      if (sym === v) return 0;
      if (sym.indexOf(v) === 0) return 1;
      if (name.indexOf(v) === 0) return 2;
      return 3;
    }
    var list = cmdPool().filter(function (row) {
      return row.symbol.toUpperCase().indexOf(v) >= 0 || String(row.name || "").toUpperCase().indexOf(v) >= 0;
    });
    var forced = null;
    if (/^[A-Z]{1,5}(\.[A-Z])?$/.test(v) && !list.some(function (row) { return row.symbol.toUpperCase() === v; })) {
      forced = { symbol: v, name: v };
    }
    var ranked = list.sort(function (a, b) { return rank(a) - rank(b); });
    if (!forced) return ranked.slice(0, 50);
    ranked = ranked.slice(0, 49);
    ranked.push(forced);
    return ranked;
  }

  function renderCmd() {
    var host = $("cmdl");
    var input = $("cmdq");
    if (!host) return;
    cmd.list = cmdItems(input ? input.value : "");
    if (cmd.idx >= cmd.list.length) cmd.idx = Math.max(0, cmd.list.length - 1);
    var heart = '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 16.5s-6.5-3.9-6.5-8.3A3.6 3.6 0 0 1 10 6a3.6 3.6 0 0 1 6.5 2.2c0 4.4-6.5 8.3-6.5 8.3z"/></svg>';
    host.innerHTML = cmd.list.length ? cmd.list.map(function (row, i) {
      var on = watch.indexOf(row.symbol) >= 0;
      return '<div class="cmd-r' + (i === cmd.idx ? " on" : "") + '" data-i="' + i + '">' + logoHtml(row) +
        '<span class="nm">' + esc(row.name || row.symbol) +
        '</span><span class="cd">' + esc(row.symbol) + '</span><span class="mk3">US</span><button type="button" class="ht' +
        (on ? " on" : "") + '" data-ht="' + esc(row.symbol) + '">' + heart + "</button></div>";
    }).join("") : '<div class="cmd-empty"></div>';
  }

  function replaceGridCell(index, sym) {
    toCustomGrid();
    var cells = (gridCells || []).slice();
    var found = cells.indexOf(sym);
    if (found >= 0 && found !== index) cells[found] = cells[index];
    cells[index] = sym;
    gridCells = cells;
    saveJSON("desk.gCells", gridCells);
    renderGrid();
  }

  function renderScreener() {
    if (window.DeskGrid) DeskGrid.renderScreener(gridCtx());
  }

  function remember(sym) {
    recent = recent.filter(function (item) { return item !== sym; });
    recent.unshift(sym);
    recent = recent.slice(0, 30);
    saveJSON("desk.recent", recent);
    lifecycle().cache("desk-recent", 30).set(sym, sym);
  }

  function chooseCmd(row) {
    if (!row) return;
    var pick = cmdPick;
    remember(row.symbol);
    closeCmd();
    if (pick) { pick(row.symbol); return; }
    selected = row.symbol;
    location.hash = "stock/" + row.symbol;
  }

  function toggleWatch(sym) {
    var i = watch.indexOf(sym);
    if (i >= 0) watch.splice(i, 1);
    else watch.push(sym);
    saveJSON("desk.watch", watch);
    fetch("/api/watchlist", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ symbol: sym })
    }).catch(function () {});
    if (isListHash(hashPage())) renderList();
  }

  function enforceNarrowSplit(preferAI) {
    var mask = $("ai-mask");
    var aiOpen = !!(mask && !mask.hidden);
    if (!isNarrowViewport() || !aiOpen || isFloatingAI(mask)) {
      if (narrowDetailMuted) {
        narrowDetailMuted = false;
        if (isListHash(hashPage()) && !stockSymbol()) renderDetail();
      }
      return;
    }
    if (!preferAI) return;
    var sym = stockSymbol();
    if (sym && !stockSideHidden) {
      stockSideHidden = true;
      var row = rows.filter(function (item) { return item.symbol === sym; })[0] || { symbol: sym, name: sym };
      fillStockSide(row);
      syncSide();
    }
    if (isListHash(hashPage()) && !sym && !effectiveListSideHidden()) {
      if (gridOn && !window.__DESK_TEST) gridSideOpen = false;
      else narrowDetailMuted = true;
      renderDetail();
    }
    if (window.DeskBooks && DeskBooks.collapseSideForNarrow) DeskBooks.collapseSideForNarrow();
  }

  function toggleAI(force) {
    var mask = $("ai-mask");
    if (!mask) return;
    var nextHidden = force == null ? !mask.hidden : !force;
    mask.hidden = nextHidden;
    mask.classList.remove("is-full");
    try { localStorage.setItem("desk.aiOpen", nextHidden ? "0" : "1"); } catch (_e) {}
    var btn = $("btn-ai");
    if (btn) btn.classList.toggle("on", !mask.hidden);
    var navAi = document.querySelector('.sidenav .nv[data-nav="ai"]');
    if (navAi) navAi.classList.toggle("on", !mask.hidden);
    enforceNarrowSplit(!nextHidden);
    if (typeof requestAnimationFrame === "function") {
      requestAnimationFrame(function () {
        if (typeof window.dispatchEvent === "function" && typeof Event === "function") {
          window.dispatchEvent(new Event("resize"));
        }
      });
    }
    if (!mask.hidden) {
      if (window.DeskCore && window.DeskCore.pushEsc) {
        window.DeskCore.pushEsc("ai-dock", function () { toggleAI(false); });
      }
      if (window.DeskAI && window.DeskAI.onOpen) window.DeskAI.onOpen();
      var input = $("ai-q");
      if (input) input.focus();
    } else if (window.DeskCore && window.DeskCore.popEsc) {
      window.DeskCore.popEsc("ai-dock");
    }
  }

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
      openCmd: openCmd,
      closeCmd: closeCmd,
      renderCmd: renderCmd,
      chooseCmd: chooseCmd,
      chooseCmdByIndex: function (i) { chooseCmd(cmd.list[i]); },
      clearRecentCmd: function () { recent = []; saveJSON("desk.recent", recent); renderCmd(); },
      onCmdInput: function () { cmd.idx = 0; renderCmd(); },
      toggleAI: toggleAI,
      cmdSeedChar: cmdSeedChar,
      stockSymbol: stockSymbol,
      visibleRows: visibleRows,
      getSelected: function () { return selected; },
      setSelected: function (sym) { selected = sym || ""; },
      select: select,
      openListedStock: openListedStock,
      hashPage: hashPage,
      renderBody: renderBody,
      renderDetail: renderDetail,
      visCols: visCols,
      cellText: cellText,
      setDetailW: function (w) { detailW = w; },
      setStockDetailW: function (w) { stockDetailW = w; },
      clampDetailPaneW: clampDetailPaneW,
      saveWidth: function (isMain) { saveJSON(isMain ? "desk.detailW" : "desk.stockDetailW", isMain ? detailW : stockDetailW); },
      scheduleChartResize: scheduleChartResize,
      resizeStockChart: resizeStockChart,
      toggleGridMode: function () {
        gridOn = !gridOn;
        if (gridOn && !window.__DESK_TEST) gridSideOpen = false;
        renderList(); renderDetail(); syncPresence(); scheduleChartResize();
      },
      cycleGridLayout: function () {
        var seq = [1, 2, 4, 6, 9];
        gridLay = seq[(seq.indexOf(gridLay) + 1) % seq.length];
        var gLay = $("g-lay");
        if (gLay) gLay.textContent = String(gridLay);
        saveJSON("desk.gLay", gridLay);
        renderGrid(); syncPresence();
      },
      stepGridPage: function (d) { gridPage = Math.max(0, gridPage + d); renderGrid(); syncPresence(); },
      replaceGridCell: replaceGridCell,
      clearRowClickTimer: function () { clearTimeout(rowClickTimer); rowClickTimer = 0; },
      bindGridDrag: bindGridDrag,
      getSPeriod: function () { return sPeriod; },
      setSPeriod: function (p) { sPeriod = p; },
      renderStock: renderStock,
      zoomChart: zoomChart,
      resetChartZoom: resetChartZoom,
      toggleFollowSymbol: toggleFollowSymbol,
      getDTab: function () { return dTab; },
      setDTab: function (t) { dTab = t; },
      activeDetailRow: function () {
        var activeSym = sharedDetailSym || selected;
        return rows.filter(function (item) { return item.symbol === activeSym; })[0]
          || (sharedDetailSym ? sharedDetailRow : null)
          || (activeSym ? { symbol: activeSym, name: activeSym } : null);
      },
      paintTabs: paintTabs,
      stockDetailRow: function (sym) { return rows.filter(function (item) { return item.symbol === sym; })[0] || { symbol: sym, name: sym }; },
      paintTabInto: paintTabInto,
      openFollowTab: openFollowTab,
      onSortHeader: function (key, useDeskTable) {
        if (useDeskTable && window.DeskTable) sort = DeskTable.nextSortState(sort, key, { allowAbs: false, allowReset: true, firstDir: 1 });
        else {
          if (sort.key !== key) sort = { key: key, dir: 1, mode: "val" };
          else sort.dir = sort.dir === 1 ? -1 : sort.dir === -1 ? 0 : 1;
          if (!sort.dir) sort.key = "";
        }
        renderHead(); renderBody();
      },
      toggleNav: toggleNav,
      refreshCurrentPage: refreshCurrentPage,
      onTooltipOver: function (event) {
        var el = event.target.closest("[data-tip]");
        if (el === tipFor) return;
        hideTip();
        if (!el) return;
        tipFor = el;
        tipTimer = setTimeout(function () { showTip(el); }, 150);
      },
      onTooltipDown: hideTip,
      syncChrome: syncChrome,
      toggleWatch: toggleWatch,
      setGridPeriod: function (gp) { gridPeriod = gp; saveJSON("desk.gPeriod", gridPeriod); renderGrid(); },
      toggleGridSourceMenu: function (gSrc) {
        var menu = $("g-menu");
        if (!menu) {
          menu = document.createElement("div"); menu.id = "g-menu"; menu.className = "pop gmenu"; document.body.appendChild(menu);
        }
        var src = gridSourceName();
        var names = ["custom"].concat(["全部"].concat(boot.groups || []).concat(["关注"]));
        menu.innerHTML = names.map(function (name) {
          var label = name === "custom" ? "自定义" : name;
          var on = (name === "custom" && src === "custom") || name === src;
          return '<button type="button" data-src="' + esc(name) + '"' + (on ? ' class="on"' : "") + ">" + esc(label) + "</button>";
        }).join("");
        menu.classList.add("on");
        var rect = gSrc.getBoundingClientRect();
        menu.style.left = rect.left + "px"; menu.style.top = (rect.bottom + 4) + "px";
      },
      onDocumentClick: function (event) {
        var srcBtn = event.target.closest("[data-src]");
        if (srcBtn && event.target.closest("#g-menu")) {
          var value = srcBtn.getAttribute("data-src");
          if (value === "custom") { toCustomGrid(); gridSrc = "custom"; }
          else { gridSrc = value; gridPage = 0; group = value; renderTabs(); }
          saveJSON("desk.gSrc", gridSrc);
          var menu = $("g-menu");
          if (menu) menu.classList.remove("on");
          renderList(); return;
        }
        if (!event.target.closest("#g-src") && !event.target.closest("#g-menu")) {
          var open = $("g-menu");
          if (open) open.classList.remove("on");
        }
        if (event.target.closest("[data-watch]")) { toggleStockWatch(); return; }
        if (event.target.closest("[data-confirm-for]")) return;
        if (event.target.closest("[data-side]")) { toggleSide(); return; }
        var act = event.target.closest("[data-act]");
        if (act && act.getAttribute("data-act") === "bkclose") {
          bookOpenPref = false; window._bookForce = false; saveJSON("desk.bookOpen", false); paintBook();
        }
        if (act && act.getAttribute("data-act") === "bkopen") {
          bookOpenPref = true; window._bookForce = window.matchMedia && window.matchMedia("(max-width: 1099px)").matches;
          saveJSON("desk.bookOpen", true); syncPresence(); paintBook();
        }
        var st = event.target.closest("[data-st]");
        if (st) switchStockTab(st.getAttribute("data-st"));
        var bt = event.target.closest("[data-b]");
        if (bt) { bTab = bTab === bt.getAttribute("data-b") ? "" : bt.getAttribute("data-b"); paintBottom(stockSymbol()); }
        var bact = event.target.closest("[data-bact]");
        if (bact) handleBottomAction(bact);
        if (event.target.closest("[data-refresh-news]")) loadTodayNews(stockSymbol(), true);
        var nf = event.target.closest("[data-news-filter]");
        if (nf) {
          todayNewsFilter = nf.getAttribute("data-news-filter") || "all";
          if (stockSymbol() && window._sTab === "今日") fillStockPane(stockSymbol());
        }
      },
      screenerCtx: function () {
        function syncActivePresetFromCfg() {
          if (scrState.preset === 0) {
            scrState.cap = [String(screeningCfg.min_mcap_yi_usd), ""];
            scrState.adr20 = [String(screeningCfg.min_adr20_pct), ""];
            scrState.spread = ["", String(screeningCfg.max_spread_pct)];
            scrState.liq = [String(screeningCfg.min_liquidity_score), ""];
          } else if (scrState.preset === 1) {
            scrState.cap = [String(screeningCfg.min_mcap_yi_usd), ""];
          } else if (scrState.preset === 2) {
            scrState.cap = [String(screeningCfg.mega_mcap_yi_usd), ""];
          }
          saveJSON("desk.scr", scrState);
        }
        return {
          getScrState: function () { return scrState; },
          setScrState: function (next) { scrState = next; },
          saveScrState: function () { saveJSON("desk.scr", scrState); },
          getScreeningCfg: function () { return screeningCfg; },
          saveScreeningCfg: function (nextCfg) {
            if (!window.fetch) return;
            fetch("/api/picks/screening-config", {
              method: "PUT",
              credentials: "same-origin",
              headers: { "Content-Type": "application/json", Accept: "application/json" },
              body: JSON.stringify(nextCfg || {})
            }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
              if (!d || !d.config) return;
              screeningCfg = Object.assign({}, screeningCfg, d.config);
              syncActivePresetFromCfg();
              renderScreener();
            }).catch(function () {});
          },
          resetScreeningCfg: function () {
            if (!window.fetch) return;
            fetch("/api/picks/screening-config/reset", {
              method: "POST",
              credentials: "same-origin",
              headers: { Accept: "application/json" }
            }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
              if (!d || !d.config) return;
              screeningCfg = Object.assign({}, screeningCfg, d.config);
              syncActivePresetFromCfg();
              renderScreener();
            }).catch(function () {});
          },
          runManualScan: function () {
            if (!window.fetch || scanBusy) return;
            scanBusy = true;
            renderScreener();
            fetch("/api/picks/scan", {
              method: "POST",
              credentials: "same-origin",
              headers: { Accept: "application/json" }
            }).then(function (r) { return r.ok ? r.json() : null; }).then(function (body) {
              scanBusy = false;
              if (body && body.screening) screeningCfg = Object.assign({}, screeningCfg, body.screening);
              if (body && Array.isArray(body.rows)) {
                metrics = {};
                body.rows.forEach(function (row) {
                  if (!row || !row.symbol) return;
                  var item = {};
                  METRIC_KEYS.forEach(function (key) { item[key] = row[key] == null ? null : row[key]; });
                  metrics[row.symbol] = item;
                });
              }
              if (scrState.preset == null || scrState.preset === 0) {
                scrState.preset = 0;
                scrState.sectors = [];
                scrState.up = false;
                scrState.pe = ["", ""];
                scrState.dy = ["", ""];
                scrState.ivr = ["", ""];
                scrState.rs = ["", ""];
                scrState.page = 0;
                syncActivePresetFromCfg();
                if (window.DeskTable && typeof DeskTable.applyPreset === "function") {
                  DeskTable.applyPreset("screener", SCR_SCHEMA, "high_vol");
                }
              }
              renderBody();
              renderScreener();
            }).catch(function () {
              scanBusy = false;
              renderScreener();
            });
          },
          addCheckedToWatch: function (checked) {
            Object.keys(checked || {}).forEach(function (sym) { if (checked[sym] && watch.indexOf(sym) < 0) watch.push(sym); });
            saveJSON("desk.watch", watch);
          },
          renderScreener: renderScreener,
          openListedStock: openListedStock
        };
      },
      onResize: function () { enforceNarrowSplit(true); syncDetailWidths(); scheduleChartResize(); },
      onVisible: function () { if (listScope || activeStockScope) pullQuotes(listScope || activeStockScope); }
    };
  }

  function onKey(event) {
    if (window.DeskNav && DeskNav.handleFlyoutEsc && DeskNav.handleFlyoutEsc(event)) return;
    var key = event.key;
    var meta = event.metaKey || event.ctrlKey;
    if (meta && (key === "k" || key === "K")) {
      event.preventDefault();
      openCmd();
      return;
    }
    if (meta && (key === "j" || key === "J")) {
      event.preventDefault();
      var m = $("ai-mask");
      toggleAI(m ? m.hidden : true, false);
      return;
    }
    if (
      (key === "/" || key === "、") &&
      !event.isComposing &&
      event.keyCode !== 229 &&
      event.target !== $("cmdq") &&
      (!typing(event.target) || (event.target && event.target.id === "desk-q" && key === "/")) &&
      !cmd.open
    ) {
      event.preventDefault();
      openCmd();
      return;
    }
    if (!cmd.open) {
      if (typing(event.target)) return;
      if (event.defaultPrevented) return;
      if (event.shiftKey && String(key || "").toUpperCase() === "T") return;
      if (!event.isComposing && event.keyCode !== 229 && !event.altKey && !event.ctrlKey && !event.metaKey) {
        var seed = cmdSeedChar(key);
        if (seed) {
          event.preventDefault();
          openCmd({ seed: seed });
          return;
        }
      }
      var onStockPage = !!stockSymbol();
      if (key === "ArrowDown" || key === "ArrowUp") {
        var list = visibleRows();
        if (!list.length) return;
        var current = onStockPage ? stockSymbol() : selected;
        var idx = list.findIndex(function (row) { return row.symbol === current; });
        idx = key === "ArrowDown" ? Math.min(list.length - 1, idx + 1) : Math.max(0, idx - 1);
        if (idx < 0) idx = 0;
        var next = list[idx].symbol;
        if (onStockPage) {
          selected = next;
          location.hash = "stock/" + selected;
        } else if (next !== selected) {
          select(next, { now: true, fromKey: true });
        }
        event.preventDefault();
      }
      if (key === "Enter" && selected && !onStockPage) openListedStock(selected);
      if (key === "Escape") {
        if (onStockPage) { location.hash = "picks"; return; }
        if (hashPage() === "screener") { location.hash = "picks"; return; }
        selected = "";
        renderBody();
        renderDetail();
      }
      return;
    }
    if (event.isComposing || event.keyCode === 229) return;
    if (key === "Escape") { event.preventDefault(); closeCmd(); return; }
    if (key === "ArrowDown") { cmd.idx = Math.min(cmd.list.length - 1, cmd.idx + 1); renderCmd(); event.preventDefault(); }
    if (key === "ArrowUp") { cmd.idx = Math.max(0, cmd.idx - 1); renderCmd(); event.preventDefault(); }
    if (key === "Enter" && cmd.list[cmd.idx]) { event.preventDefault(); chooseCmd(cmd.list[cmd.idx]); }
  }

  function bind() {
    var tabs = $("desk-tabs");
    if (tabs) tabs.addEventListener("click", function (event) {
      var btn = event.target.closest("[data-g]");
      if (!btn) return;
      followState.ghostOrder = [];
      group = btn.getAttribute("data-g");
      renderList();
      syncPresence();
    });
    var q = $("desk-q");
    function suggHits() {
      var v = (q && q.value || "").trim().toUpperCase();
      if (!v) return [];
      var out = [];
      var seen = {};
      function push(row, force) {
        var sym = String(row.symbol || "").trim().toUpperCase();
        if (!sym || seen[sym]) return;
        var name = String(row.name || "");
        if (!force && sym.indexOf(v) < 0 && name.toUpperCase().indexOf(v) < 0) return;
        seen[sym] = 1;
        out.push({ symbol: sym, name: name || sym });
      }
      rows.forEach(function (row) { push(row, false); });
      (boot.catalog || []).forEach(function (row) { push(row, false); });
      if (/^[A-Z]{1,5}(\.[A-Z])?$/.test(v)) push({ symbol: v, name: v }, true);
      return out.slice(0, 10);
    }
    function ensureRow(symbol, name, target) {
      var row = null;
      for (var i = 0; i < rows.length; i++) {
        if (rows[i].symbol === symbol) { row = rows[i]; break; }
      }
      if (target === "关注") {
        if (watch.indexOf(symbol) < 0) watch.push(symbol);
        saveJSON("desk.watch", watch);
        if (!row) rows.push({ symbol: symbol, name: name || symbol, group: "" });
        return;
      }
      if (!row) {
        var placed = target === "全部" ? "" : target;
        rows.push({ symbol: symbol, name: name || symbol, group: placed });
        if (placed && (boot.groups || []).indexOf(placed) < 0) boot.groups = (boot.groups || []).concat([placed]);
        return;
      }
      if (target === "全部" || row.group === target) return;
      var extra = row.extra ? row.extra.slice() : [];
      if (extra.indexOf(target) < 0) extra.push(target);
      row.extra = extra;
    }
    function addToGroup(symbol, name) {
      var target = group || "全部";
      fetch("/api/picks/groups", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ symbol: symbol, name: name || "", group: target })
      }).then(function (res) {
        return res.json();
      }).then(function (data) {
        if (!data || !data.ok) return;
        ensureRow(data.symbol || symbol, data.name || name || symbol, data.group || target);
        selected = data.symbol || symbol;
        query = "";
        if (q) q.value = "";
        renderList();
        var detail = $("detail");
        if (detail && detail.classList.contains("on")) renderDetail();
        syncPresence();
      }).catch(function () {});
    }
    function takeSugg(row) {
      if (!row || !row.symbol) return;
      query = "";
      if (q) q.value = "";
      var box = $("desk-sugg");
      if (box) box.classList.remove("on");
      suggList = [];
      renderBody();
      addToGroup(row.symbol, row.name || "");
    }
    function paintSugg() {
      var sugg = $("desk-sugg");
      if (!sugg) return;
      suggList = suggHits();
      if (suggIdx >= suggList.length) suggIdx = Math.max(0, suggList.length - 1);
      sugg.classList.toggle("on", suggList.length > 0);
      sugg.innerHTML = suggList.map(function (row, i) {
        var on = watch.indexOf(row.symbol) >= 0;
        return '<div class="sg' + (i === suggIdx ? " on" : "") + '" data-symbol="' + esc(row.symbol) + '">' + logoHtml(row) + '<span class="mk">US</span><span>' + esc(row.symbol) +
          '</span><span class="nm">' + esc(row.name || "") + '</span><button type="button" class="add" data-w="' + esc(row.symbol) + '">' + (on ? "♥" : "+") + "</button></div>";
      }).join("");
    }
    if (q) q.addEventListener("input", function () {
      query = q.value.trim();
      suggIdx = 0;
      renderBody();
      paintSugg();
    });
    if (q) q.addEventListener("keydown", function (event) {
      if (event.isComposing || event.keyCode === 229) return;
      if (event.key === "ArrowDown") { suggIdx = Math.min(suggList.length - 1, suggIdx + 1); paintSugg(); event.preventDefault(); }
      if (event.key === "ArrowUp") { suggIdx = Math.max(0, suggIdx - 1); paintSugg(); event.preventDefault(); }
      if (event.key === "Enter" && suggList[suggIdx]) {
        event.preventDefault();
        takeSugg(suggList[suggIdx]);
      }
      if (event.key === "Escape") {
        q.value = "";
        query = "";
        renderBody();
        var box = $("desk-sugg");
        if (box) box.classList.remove("on");
        q.blur();
      }
    });
    var sugg = $("desk-sugg");
    if (sugg) sugg.addEventListener("mousedown", function (event) {
      var heart = event.target.closest("[data-w]");
      if (heart) { event.preventDefault(); toggleWatch(heart.getAttribute("data-w")); paintSugg(); return; }
      var row = event.target.closest("[data-symbol]");
      if (!row) return;
      event.preventDefault();
      var sym = row.getAttribute("data-symbol");
      var picked = null;
      for (var i = 0; i < suggList.length; i++) {
        if (suggList[i].symbol === sym) picked = suggList[i];
      }
      takeSugg(picked || { symbol: sym, name: sym });
    });
    var tb = $("desk-tb");
    if (tb) {
      tb.addEventListener("click", function (event) {
        var mv = event.target.closest("[data-follow-move]");
        if (mv) {
          event.preventDefault();
          event.stopPropagation();
          moveFollowSymbol(mv.getAttribute("data-mv-sym"), Number(mv.getAttribute("data-follow-move")));
          return;
        }
        var star = event.target.closest("[data-follow-toggle]");
        if (star) {
          event.preventDefault();
          event.stopPropagation();
          toggleFollowSymbol(star.getAttribute("data-follow-toggle"));
          return;
        }
        if (event.target.closest("a")) return;
        var tr = event.target.closest("tr[data-symbol]");
        if (!tr) return;
        if (event.detail > 1) {
          clearTimeout(rowClickTimer);
          rowClickTimer = 0;
          return;
        }
        select(tr.getAttribute("data-symbol"));
      });
      tb.addEventListener("dblclick", function (event) {
        if (event.target.closest("[data-follow-toggle], [data-follow-move]")) return;
        var tr = event.target.closest("tr[data-symbol]");
        if (tr) openListedStock(tr.getAttribute("data-symbol"));
      });
    }
    var wrap = $("desk-tablewrap");
    if (wrap) wrap.addEventListener("scroll", function () {
      listScrollTop = wrap.scrollTop || 0;
      clearTimeout(wrap._t);
      wrap._t = setTimeout(syncPresence, 200);
    });
    window.addEventListener("pagehide", function () {
      clearPicksGrace();
      lastListSymbols = [];
      indicesOn = false;
      clearDeskCaches();
      postPresence(presencePayload(false, [], ""), true);
    });
    paintTopQuick();
    loadFollowSymbols();
    document.addEventListener("keydown", onKey);
    var cmdl = $("cmdl");
    if (cmdl) cmdl.addEventListener("mousedown", function (event) {
      var heart = event.target.closest("[data-ht]");
      if (heart) { event.preventDefault(); event.stopPropagation(); toggleWatch(heart.getAttribute("data-ht")); renderCmd(); return; }
      var row = event.target.closest("[data-i]");
      if (!row) return;
      chooseCmd(cmd.list[Number(row.getAttribute("data-i"))]);
    });
    var cmdClr = $("cmd-clr");
    if (cmdClr) cmdClr.addEventListener("click", function () { recent = []; saveJSON("desk.recent", recent); renderCmd(); });
    var grid = $("grid");
    if (grid) {
      grid.addEventListener("click", function (event) {
        var pick = event.target.closest("[data-pick]");
        if (pick) { openCmd({ anchor: pick, pick: function (sym) { replaceGridCell(Number(pick.getAttribute("data-pick")), sym); } }); return; }
        var cell = event.target.closest(".gc");
        if (!cell) return;
        if (event.detail > 1) { clearTimeout(rowClickTimer); rowClickTimer = 0; return; }
        select(cell.getAttribute("data-symbol"));
      });
      grid.addEventListener("dblclick", function (event) {
        var cell = event.target.closest(".gc");
        if (cell) openListedStock(cell.getAttribute("data-symbol"));
      });
      bindGridDrag(grid);
    }
    ["btn-back", "btn-fwd", "btn-hist"].forEach(function (id) {
      var btn = $(id);
      if (!btn) return;
      btn.addEventListener("click", function () {
        if (id === "btn-hist") { openCmd(); return; }
        if (id === "btn-back") history.back();
        if (id === "btn-fwd") history.forward();
      });
    });
    var quickOrdBtn = $("btn-quick-order");
    if (quickOrdBtn) quickOrdBtn.addEventListener("click", function () {
      if (window.OrderHub && OrderHub.toggleQuickDrawer) OrderHub.toggleQuickDrawer();
    });
    if (window.DeskNav && DeskNav.bindChromeEvents) DeskNav.bindChromeEvents(navCtx());
  }

  function bindSplit() {
    if (window.DeskDetail && DeskDetail.bindDetailGrip) {
      DeskDetail.bindDetailGrip($("splitD"), "detail", 320, 496, function (w) { detailW = w; scheduleChartResize(); }, function () { saveJSON("desk.detailW", detailW); scheduleChartResize(); });
      DeskDetail.bindDetailGrip(
        $("s-split-d"),
        "s-detail",
        300,
        440,
        function (w) { stockDetailW = w; if (window.requestAnimationFrame) window.requestAnimationFrame(resizeStockChart); else resizeStockChart(); },
        function () { saveJSON("desk.stockDetailW", stockDetailW); if (window.requestAnimationFrame) window.requestAnimationFrame(resizeStockChart); else resizeStockChart(); }
      );
      return;
    }
    if (window.DeskNav && DeskNav.bindSplit) DeskNav.bindSplit(navCtx());
  }

  function ensureLifecycle(done) {
    if (window.PageLifecycle) { done(); return; }
    var script = document.createElement("script");
    script.src = "/static/page-lifecycle.js";
    script.onload = function () { done(); };
    document.head.appendChild(script);
  }

  function renderFilter() {
    if (window.DeskNav && DeskNav.renderFilter) DeskNav.renderFilter(filters);
  }

  function exportPicksCsv() {
    if (window.DeskNav && DeskNav.exportPicksCsv) DeskNav.exportPicksCsv(navCtx());
  }

  function openCols() {
    if (window.DeskNav && DeskNav.openCols) DeskNav.openCols(navCtx());
  }

  function bindGridDrag(grid) {
    if (window.DeskGrid) DeskGrid.bindGridDrag(grid, gridCtx());
  }

  function start() {
    applyNav();
    bind();
    var filter = $("desk-filter");
    if (filter) filter.addEventListener("input", function (event) {
      var key = event.target.getAttribute("data-f");
      if (!key) return;
      filters[key] = event.target.value;
      saveJSON("desk.filters", filters);
      renderBody();
      syncPresence();
    });
    if (filter) filter.addEventListener("click", function (event) {
      if (event.target.id !== "filter-clear") return;
      filters = {};
      saveJSON("desk.filters", filters);
      renderFilter();
      renderBody();
    });
    ensureLifecycle(function () {
      indicesOn = false;
      syncChrome();
      enforceNarrowSplit(true);
      if (!listScope) pullQuotes(null);
    });
  }

  window.DeskPanel = {
    sync: syncChrome,
    metricsKeys: METRIC_KEYS,
    dash: dash,
    fmtPct: fmtPct,
    onStock: onStock,
    onSnapshot: onSnapshot,
    syncFollow: applyFollowList,
    renderStatus: renderStatus,
    onTicketCommitted: onTicketCommitted,
    mountSharedDetail: mountSharedDetail,
    updateSharedDetailQuote: updateSharedDetailQuote,
    updateSharedDetailBook: updateSharedDetailBook,
    restoreSharedDetail: restoreSharedDetail,
    toggleAI: toggleAI,
    isFollowed: function (sym) {
      var u = String(sym || "").trim().toUpperCase();
      return !!u && followState.symbols.indexOf(u) >= 0;
    },
    toggleFollow: toggleFollowSymbol,
    isWatched: function (sym) { return watch.indexOf(sym) >= 0; },
    toggleWatch: toggleWatch,
    logoHtml: logoHtml
  };
  if (window.__DESK_TEST) {
    window.DeskPanel.cmdItems = cmdItems;
    window.DeskPanel.onKey = onKey;
    window.DeskPanel.openCmd = openCmd;
    window.DeskPanel.closeCmd = closeCmd;
    window.DeskPanel.chooseCmd = chooseCmd;
    window.DeskPanel.renderCmd = renderCmd;
    window.DeskPanel.loadChart = loadChart;
    window.DeskPanel.fillStockSide = fillStockSide;
    window.DeskPanel.paintBottom = paintBottom;
    window.DeskPanel.paintBook = paintBook;
    window.DeskPanel.paintOhlc = paintOhlc;
    window.DeskPanel.setIndices = function (rows) { indices = rows || []; };
    window.DeskPanel.priceTone = priceTone;
    window.DeskPanel.toggleSide = toggleSide;
    window.DeskPanel.toggleStockWatch = toggleStockWatch;
    window.DeskPanel.paintStockHead = paintStockHead;
    window.DeskPanel.sideShown = sideShown;
    window.DeskPanel.writeStockTabs = writeStockTabs;
    window.DeskPanel.fillStockPane = fillStockPane;
    window.DeskPanel.setBottomTab = function (name) { bTab = name || ""; };
    window.DeskPanel.setMetrics = function (map) { metrics = map || {}; };
    window.DeskPanel.setStockDetails = function (map) { stockDetails = map || {}; };
    window.DeskPanel.handleBottomAction = handleBottomAction;
    window.DeskPanel.bindSplit = bindSplit;
    window.DeskPanel.syncDetailWidths = syncDetailWidths;
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
