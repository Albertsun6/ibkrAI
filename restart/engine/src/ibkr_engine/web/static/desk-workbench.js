/* 持仓与选股统一工作台配置（列表 + 多图宫格 + 右侧共享详情）及跨页共享字段目录（window.DeskWorkbench）。 */
(function () {
  "use strict";

  var MISSING = "--";
  var RETURN_KEYS = { r5: 1, r10: 1, r6m: 1, ytd: 1 };
  var COMPANY_KEYS = { industry: 1, grp: 1, hq: 1, ceo: 1 };

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.esc) {
      return window.DeskCore.esc(value);
    }
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function cleanSym(raw) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.cleanSymbol) {
      return window.DeskCore.cleanSymbol(raw);
    }
    var s = String(raw || "").trim().toUpperCase().replace(/ /g, ".");
    return /^[A-Z][A-Z0-9.]{0,14}$/.test(s) ? s : "";
  }

  function fmtPctPoints(value) {
    if (value == null || value === "" || isNaN(Number(value))) return MISSING;
    var n = Math.round(Number(value) * 100) / 100;
    if (n === 0) return "0.00%";
    return (n > 0 ? "+" : "-") + Math.abs(n).toFixed(2) + "%";
  }

  function toneOf(value) {
    if (value == null || value === "" || isNaN(Number(value))) return "";
    var n = Number(value);
    return n > 0 ? "up" : (n < 0 ? "down" : "");
  }

  function fmtQty(val) {
    var n = Number(val);
    if (val == null || val === "" || !isFinite(n)) return MISSING;
    if (Math.abs(n - Math.round(n)) < 1e-9) return String(Math.round(n));
    return String(Math.round(n * 10000) / 10000);
  }

  function fmtMoney(val, signed) {
    var n = Number(val);
    if (val == null || val === "" || !isFinite(n)) return MISSING;
    var body = Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    if (signed) return n > 0 ? "+" + body : (n < 0 ? "-" + body : body);
    return n < 0 ? "-" + body : body;
  }

  var PAGE_CONFIGS = {
    positions: {
      pageId: "positions",
      title: "持仓",
      tableSchemaKey: "positions",
      codeColKey: "symbol",
      csvPrefix: "hetian-positions-",
      features: {
        overview: true,
        totalRow: true,
        groupByUnderlying: true,
        screenerEntry: false,
        inlineQuickFilter: false,
        multiChart: true,
        rightDetail: true,
        trailingActMode: "positions"
      },
      dom: {
        viewId: "vBooks",
        titleId: "books-title",
        searchId: "books-q",
        tabsId: "books-tabs",
        colsBtnId: "books-cols",
        csvBtnId: "books-csv",
        filterBtnId: "",
        gridBtnId: "books-grid-btn",
        sideBtnId: "books-side-btn",
        overviewId: "pos-overview",
        tableWrapId: "books-wrap",
        tableId: "books-tbl",
        theadId: "books-th",
        tbodyId: "books-tb",
        gridViewId: "books-gridview",
        gridId: "books-grid",
        gridPeriodsId: "bg-periods",
        gridCtoolsId: "bg-ctools",
        gridSrcId: "bg-src",
        gridLayId: "bg-lay",
        gridPrevId: "bg-prev",
        gridPageId: "bg-page",
        gridNextId: "bg-next",
        chartCellPrefix: "bgch-",
        splitId: "books-split",
        detailAsideId: "books-side",
        detailSlotId: "books-detail-slot"
      },
      storage: {
        viewMode: "desk.pos.view",
        gridLay: "desk.pos.gLay",
        gridCells: "desk.pos.gCells",
        gridSrc: "desk.pos.gSrc",
        detailW: "desk.detailW"
      },
      gridSources: [
        { id: "custom", label: "自定义" },
        { id: "all", label: "全部" },
        { id: "stock", label: "正股" },
        { id: "option", label: "期权" }
      ]
    },
    picks: {
      pageId: "picks",
      title: "选股",
      tableSchemaKey: "picks",
      codeColKey: "code",
      csvPrefix: "hetian-picks-",
      features: {
        overview: false,
        totalRow: false,
        groupByUnderlying: false,
        screenerEntry: true,
        inlineQuickFilter: true,
        multiChart: true,
        rightDetail: true,
        trailingActMode: "picks"
      },
      dom: {
        viewId: "vList",
        titleId: "",
        searchId: "desk-q",
        tabsId: "desk-tabs",
        colsBtnId: "btn-cols",
        csvBtnId: "btn-picks-csv",
        filterBtnId: "btn-filter",
        gridBtnId: "btn-grid",
        sideBtnId: "",
        overviewId: "",
        tableWrapId: "desk-tablewrap",
        tableId: "desk-tbl",
        theadId: "desk-th",
        tbodyId: "desk-tb",
        gridViewId: "gridview",
        gridId: "grid",
        gridPeriodsId: "g-periods",
        gridCtoolsId: "g-ctools",
        gridSrcId: "g-src",
        gridLayId: "g-lay",
        gridPrevId: "g-prev",
        gridPageId: "g-page",
        gridNextId: "g-next",
        chartCellPrefix: "gch-",
        splitId: "splitD",
        detailAsideId: "detail",
        detailSlotId: ""
      },
      storage: {
        viewMode: "desk.view",
        gridLay: "desk.gLay",
        gridCells: "desk.gCells",
        gridSrc: "desk.gSrc",
        detailW: "desk.detailW"
      }
    }
  };

  var SHARED_MARKET_FIELDS = [
    { k: "vol", t: "成交量", group: "共享行情与波动", w: 100, absSort: 1 },
    { k: "amt", t: "成交额", group: "共享行情与波动", w: 110, absSort: 1 },
    { k: "turn", t: "换手率", group: "共享行情与波动", w: 96 },
    { k: "vr", t: "量比", group: "共享行情与波动", w: 84 },
    { k: "high", t: "最高价", group: "共享行情与波动", w: 96 },
    { k: "low", t: "最低价", group: "共享行情与波动", w: 96 },
    { k: "open", t: "今开", group: "共享行情与波动", w: 96 },
    { k: "prev", t: "昨收", group: "共享行情与波动", w: 96 },
    { k: "pre", t: "盘前价", group: "共享行情与波动", w: 96 },
    { k: "prePct", t: "盘前涨跌幅", group: "共享行情与波动", w: 112, absSort: 1 },
    { k: "preChg", t: "盘前涨跌额", group: "共享行情与波动", w: 112, absSort: 1 },
    { k: "post", t: "盘后价", group: "共享行情与波动", w: 96 },
    { k: "postPct", t: "盘后涨跌幅", group: "共享行情与波动", w: 112, absSort: 1 },
    { k: "postChg", t: "盘后涨跌额", group: "共享行情与波动", w: 112, absSort: 1 },
    { k: "night", t: "夜盘价", group: "共享行情与波动", w: 96 },
    { k: "nightPct", t: "夜盘涨跌幅", group: "共享行情与波动", w: 112, absSort: 1 },
    { k: "nightChg", t: "夜盘涨跌额", group: "共享行情与波动", w: 112, absSort: 1 },
    { k: "cap", t: "总市值", group: "共享行情与波动", w: 112, absSort: 1 },
    { k: "pe", t: "市盈率 TTM", group: "共享行情与波动", w: 110 },
    { k: "pb", t: "市净率", group: "共享行情与波动", w: 92 },
    { k: "dy", t: "股息率", group: "共享行情与波动", w: 96 },
    { k: "r5", t: "5 日涨幅", group: "共享行情与波动", w: 96, absSort: 1 },
    { k: "r10", t: "10 日涨幅", group: "共享行情与波动", w: 96, absSort: 1 },
    { k: "r6m", t: "近半年", group: "共享行情与波动", w: 96, absSort: 1 },
    { k: "ytd", t: "年初至今涨幅", group: "共享行情与波动", w: 112, absSort: 1 },
    { k: "liq_score", t: "流动性分", group: "共享行情与波动", w: 88 },
    { k: "adv_usd", t: "日均成交额", group: "共享行情与波动", w: 112, absSort: 1 },
    { k: "spread_pct", t: "买卖点差", group: "共享行情与波动", w: 96 },
    { k: "adr20", t: "20日ADR%", group: "共享行情与波动", w: 96 },
    { k: "atr20", t: "20日ATR%", group: "共享行情与波动", w: 96 },
    { k: "iv", t: "期权IV", group: "共享行情与波动", w: 88 },
    { k: "iv_rank", t: "IV Rank", group: "共享行情与波动", w: 88 },
    { k: "rs", t: "RS强度", group: "共享行情与波动", w: 84 },
    { k: "rvol", t: "相对放量", group: "共享行情与波动", w: 88 },
    { k: "tech_rating", t: "技术评级", group: "技术分析", w: 116, l: 1 },
    { k: "tech_regime", t: "技术状态", group: "技术分析", w: 110, l: 1 },
    { k: "rsi14", t: "RSI(14)", group: "技术分析", w: 84 },
    { k: "boll_pb", t: "布林%B", group: "技术分析", w: 84 },
    { k: "boll_bw_rank", t: "带宽分位", group: "技术分析", w: 88 },
    { k: "industry", t: "所属行业", group: "公司概况", w: 136, l: 1 },
    { k: "grp", t: "板块", group: "公司概况", w: 96, l: 1 },
    { k: "hq", t: "总部", group: "公司概况", w: 160, l: 1 },
    { k: "ceo", t: "CEO", group: "公司概况", w: 116, l: 1 }
  ];

  var METRIC_BACKED_KEYS = {
    turn: 1, vr: 1, cap: 1, pe: 1, pb: 1, dy: 1,
    r5: 1, r10: 1, r6m: 1, ytd: 1,
    liq_score: 1, adv_usd: 1, spread_pct: 1,
    adr20: 1, atr20: 1, iv: 1, iv_rank: 1, rs: 1, rvol: 1,
    tech_rating: 1, tech_regime: 1, rsi14: 1, boll_pb: 1, boll_bw_rank: 1,
    industry: 1, grp: 1, hq: 1, ceo: 1
  };

  var HOLDING_FIELDS_FOR_PICKS = [
    { k: "pos_qty", t: "持仓", group: "持仓与盈亏", w: 88, defaultHidden: 1 },
    { k: "pos_mv", t: "持仓市值", group: "持仓与盈亏", w: 110, absSort: 1, defaultHidden: 1 },
    { k: "pos_pnl", t: "持仓盈亏", group: "持仓与盈亏", w: 108, ret: 1, absSort: 1, defaultHidden: 1 },
    { k: "pos_pnl_pct", t: "持仓盈亏%", group: "持仓与盈亏", w: 98, ret: 1, absSort: 1, defaultHidden: 1 }
  ];

  var TECH_KEYS = { tech_rating: 1, tech_regime: 1, rsi14: 1, boll_pb: 1, boll_bw_rank: 1 };

  function evalTechFallback(key, m) {
    if (key === "tech_rating") {
      var sc = m.tech_score != null && m.tech_score !== "" && isFinite(Number(m.tech_score)) ? Number(m.tech_score) : null;
      var lbl = m.tech_rating || "";
      if (sc == null && !lbl) return { text: MISSING, cls: "", sortVal: null };
      return { text: ((lbl ? lbl + " " : "") + (sc != null ? String(Math.round(sc)) : "")).trim() || MISSING, cls: sc != null ? (sc >= 58 ? "up" : (sc <= 42 ? "down" : "")) : "", sortVal: sc };
    }
    if (key === "tech_regime") {
      var rz = m.tech_regime_zh || "";
      return { text: rz || MISSING, cls: (m.tech_regime === "trend_up" || m.tech_regime === "squeeze_breakout_up") ? "up" : ((m.tech_regime === "trend_down" || m.tech_regime === "squeeze_breakout_down") ? "down" : ""), sortVal: rz };
    }
    if (key === "rsi14") {
      var r = m.rsi14 != null && m.rsi14 !== "" && isFinite(Number(m.rsi14)) ? Number(m.rsi14) : null;
      return { text: r == null ? MISSING : r.toFixed(1), cls: "", sortVal: r };
    }
    if (key === "boll_pb") {
      var p = m.boll_pb != null && m.boll_pb !== "" && isFinite(Number(m.boll_pb)) ? Number(m.boll_pb) : null;
      return { text: p == null ? MISSING : p.toFixed(2), cls: p != null ? (p > 1 ? "up" : (p < 0 ? "down" : "")) : "", sortVal: p };
    }
    if (key === "boll_bw_rank") {
      var b = m.boll_bw_rank != null && m.boll_bw_rank !== "" && isFinite(Number(m.boll_bw_rank)) ? Number(m.boll_bw_rank) : null;
      return { text: b == null ? MISSING : Math.round(b) + "%", cls: "", sortVal: b };
    }
    return { text: MISSING, cls: "", sortVal: null };
  }

  function evalSharedMarketField(sym, key, m, q, row) {
    var dt = typeof window !== "undefined" ? window.DeskTable : null;
    m = m || (dt && dt.getMetric ? dt.getMetric(sym) : null) || {};
    q = q || (dt && dt.getQuote ? dt.getQuote(sym) : null) || {};
    if (TECH_KEYS[key]) {
      if (typeof window !== "undefined" && window.DeskTech && window.DeskTech.evalSharedTechCell) {
        return window.DeskTech.evalSharedTechCell(sym, key, m);
      }
      return evalTechFallback(key, m);
    }
    if (RETURN_KEYS[key]) {
      var rv = m[key];
      return { text: fmtPctPoints(rv), cls: toneOf(rv), sortVal: rv == null || rv === "" || isNaN(Number(rv)) ? null : Number(rv) };
    }
    if (COMPANY_KEYS[key]) {
      var raw = key === "grp" ? (m.grp || (row && row.group) || "") : (m[key] || "");
      var txt = raw ? String(raw) : MISSING;
      return { text: txt, cls: "", sortVal: raw ? String(raw) : "" };
    }
    if (dt && dt.cells && dt.cells.sharedMarketCell) {
      return dt.cells.sharedMarketCell(sym, key, m, q);
    }
    return { text: MISSING, cls: "", sortVal: null };
  }

  function buildPositionSharedCols(opts) {
    opts = opts || {};
    var quoteOf = opts.quoteOf;
    var isOption = opts.isOption || function (r) { return String((r && r.sec_type) || "").toUpperCase() === "OPT"; };
    var getMetric = opts.getMetric || function (sym) {
      return (typeof window !== "undefined" && window.DeskTable && window.DeskTable.getMetric) ? window.DeskTable.getMetric(sym) : null;
    };
    function evalCell(row, key) {
      if (!row || row.is_total || row._isGroup || isOption(row)) return { text: MISSING, cls: "", sortVal: null };
      var sym = cleanSym(row.symbol);
      if (!sym) return { text: MISSING, cls: "", sortVal: null };
      return evalSharedMarketField(sym, key, getMetric(sym), quoteOf ? quoteOf(row) : null, row);
    }
    return SHARED_MARKET_FIELDS.map(function (def) {
      return {
        k: def.k,
        t: def.t,
        group: def.group,
        l: def.l ? 1 : 0,
        w: def.w,
        defaultHidden: true,
        absSort: def.absSort ? 1 : 0,
        sort: function (row) { return evalCell(row, def.k).sortVal; },
        csv: function (row) { var c = evalCell(row, def.k); return c.text === MISSING ? "" : c.text; },
        html: function (row) {
          var c = evalCell(row, def.k);
          return c.cls ? '<span class="num ' + c.cls + '">' + esc(c.text) + "</span>" : esc(c.text);
        }
      };
    });
  }

  function aggregateHolding(sym, positions) {
    var clean = cleanSym(sym);
    if (!clean || !Array.isArray(positions) || !positions.length) return null;
    var stkQty = 0, hasStk = false, optQty = 0, mv = 0, pnl = 0, cost = 0, found = false;
    for (var i = 0; i < positions.length; i += 1) {
      var r = positions[i];
      if (!r || r.is_total || cleanSym(r.symbol) !== clean) continue;
      found = true;
      var q = Number(r.qty || 0);
      var isOpt = String(r.sec_type || "").toUpperCase() === "OPT";
      if (isOpt) optQty += q;
      else { stkQty += q; hasStk = true; }
      if (r.market_value != null && isFinite(Number(r.market_value))) mv += Number(r.market_value);
      if (r.unrealized_pnl != null && isFinite(Number(r.unrealized_pnl))) pnl += Number(r.unrealized_pnl);
      var c = r.cost_amount != null && isFinite(Number(r.cost_amount))
        ? Number(r.cost_amount)
        : (isFinite(Number(r.avg_cost)) ? Number(r.avg_cost) * q : 0);
      cost += Math.abs(c);
    }
    if (!found) return null;
    var qty = hasStk ? stkQty : optQty;
    var pnlPct = cost > 1e-9 ? (pnl / cost) * 100 : null;
    return { qty: qty, mv: mv, pnl: pnl, pnlPct: pnlPct };
  }

  function evalHoldingForPick(sym, key, positions) {
    var agg = aggregateHolding(sym, positions);
    if (!agg) return { text: MISSING, cls: "", sortVal: null };
    if (key === "pos_qty") return { text: fmtQty(agg.qty), cls: toneOf(agg.qty), sortVal: agg.qty };
    if (key === "pos_mv") return { text: fmtMoney(agg.mv, false), cls: "", sortVal: agg.mv };
    if (key === "pos_pnl") return { text: fmtMoney(agg.pnl, true), cls: toneOf(agg.pnl), sortVal: agg.pnl };
    if (key === "pos_pnl_pct") return { text: fmtPctPoints(agg.pnlPct), cls: toneOf(agg.pnlPct), sortVal: agg.pnlPct };
    return { text: MISSING, cls: "", sortVal: null };
  }

  function buildPositionTicketSpec(row, action) {
    if (!row) return null;
    var sym = cleanSym(row.symbol);
    if (!sym) return null;
    if (action === "opt") return { symbol: sym, secType: "OPT", action: "buy" };
    var opt = String(row.sec_type || "").toUpperCase() === "OPT";
    var mult = opt ? Number(row.multiplier || 100) : 1;
    var rawAvg = Number(row.avg_cost || 0);
    var avg = opt && mult > 0 ? rawAvg / mult : rawAvg;
    var exp = String(row.expiry || "").replace(/-/g, "");
    var st = Number(row.strike || 0);
    var rt = String(row.right || "").toUpperCase().slice(0, 1);
    return {
      symbol: sym,
      secType: opt ? "OPT" : "STK",
      conId: Number(row.con_id || 0),
      marketPrice: Number(row.mark_price || row.last || 0),
      expiry: opt ? exp : "",
      strike: opt ? st : 0,
      right: opt ? rt : "",
      action: action || "buy",
      position: {
        qty: Number(row.qty || 0),
        avg: avg,
        pnl: Number(row.unrealized_pnl || 0),
        sec_type: opt ? "OPT" : "STK",
        multiplier: mult,
        expiry: opt ? exp : "",
        strike: opt ? st : 0,
        right: opt ? rt : ""
      }
    };
  }

  function findPositionForPreset(preset, positions) {
    var p = preset || {};
    var sym = cleanSym(p.symbol);
    if (!sym || !Array.isArray(positions)) return null;
    var wantOpt = String(p.secType || "").toUpperCase() === "OPT";
    for (var i = 0; i < positions.length; i += 1) {
      var r = positions[i];
      if (!r || cleanSym(r.symbol) !== sym) continue;
      var isOpt = String(r.sec_type || "").toUpperCase() === "OPT";
      if (wantOpt) {
        if (
          isOpt &&
          String(r.expiry || "").replace(/-/g, "") === String(p.expiry || "").replace(/-/g, "") &&
          Math.abs(Number(r.strike || 0) - Number(p.strike || 0)) < 1e-4 &&
          String(r.right || "").toUpperCase().slice(0, 1) === String(p.right || "").toUpperCase().slice(0, 1)
        ) return r;
      } else if (!isOpt) {
        return r;
      }
    }
    return null;
  }

  function loadJson(key, fallback) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.loadJson) {
      return window.DeskCore.loadJson(key, fallback);
    }
    try {
      var raw = localStorage.getItem(key);
      return raw == null ? fallback : JSON.parse(raw);
    } catch (err) {
      return fallback;
    }
  }

  function saveJson(key, value) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.saveJson) {
      window.DeskCore.saveJson(key, value);
      return;
    }
    try { localStorage.setItem(key, JSON.stringify(value)); } catch (err) {}
  }

  function createPositionsGridController(hooks) {
    var cfg = PAGE_CONFIGS.positions;
    var dom = cfg.dom;
    var stKeys = cfg.storage;
    var gridOn = loadJson(stKeys.viewMode, "list") === "grid";
    var savedLay = Number(loadJson(stKeys.gridLay, 9));
    var gridLay = [1, 2, 4, 6, 9].indexOf(savedLay) >= 0 ? savedLay : 9;
    var gridPage = 0;
    var gridCells = loadJson(stKeys.gridCells, null);
    var gridSrc = loadJson(stKeys.gridSrc, null);
    var gridSideOpen = false;
    var lastGridFp = "";
    var clickTimer = null;
    var GRID_SCOPE = "desk-positions-grid";
    var gridScope = null;

    function closeGridScope() {
      gridScope = null;
      if (typeof window !== "undefined" && window.PageLifecycle && window.PageLifecycle.closeView) {
        window.PageLifecycle.closeView(GRID_SCOPE);
      }
    }
    function openFreshGridScope() {
      closeGridScope();
      if (typeof window !== "undefined" && window.PageLifecycle && window.PageLifecycle.openView) {
        gridScope = window.PageLifecycle.openView(GRID_SCOPE);
      } else {
        gridScope = hooks.getActiveScope ? hooks.getActiveScope() : null;
      }
      return gridScope;
    }

    function $(id) { return typeof document !== "undefined" ? document.getElementById(id) : null; }
    function getPeriod() {
      if (typeof window !== "undefined" && window.DeskChartConfig && window.DeskChartConfig.getPeriod) {
        return window.DeskChartConfig.getPeriod();
      }
      return loadJson("desk.gPeriod", "1min");
    }
    function setPeriod(p) {
      if (!p) return;
      if (typeof window !== "undefined" && window.DeskChartConfig && window.DeskChartConfig.setPeriod) {
        window.DeskChartConfig.setPeriod(p);
      } else {
        saveJson("desk.gPeriod", p);
      }
    }
    function quoteMap() {
      var out = {};
      var liveMap = (hooks.getLiveQuotes && hooks.getLiveQuotes()) || {};
      Object.keys(liveMap).forEach(function (k) { out[k] = liveMap[k]; });
      if (typeof window !== "undefined" && window.DeskTable && window.DeskTable.getQuotes) {
        var shared = window.DeskTable.getQuotes() || {};
        Object.keys(shared).forEach(function (k) { out[k] = shared[k]; });
      }
      return out;
    }
    function priceTone(q) {
      q = q || {};
      if (q.stale || q.prior_close || q.price_source === "stale_cache" || q.price_source === "stale_quote" || q.frozen) return "dly";
      var t = toneOf(q.pct);
      return q.delayed ? (t + " dly").trim() : t;
    }
    function fmtNum(v, d) {
      if (v == null || v === "" || isNaN(Number(v))) return MISSING;
      return Number(v).toFixed(d);
    }
    function dedupUnderlying(rows) {
      var seen = {};
      var stkNames = {};
      (rows || []).forEach(function (r) {
        if (!r || r.is_total) return;
        var sym = cleanSym(r.symbol);
        if (!sym) return;
        var isOpt = String(r.sec_type || "").toUpperCase() === "OPT";
        if (!isOpt && (r.display_name || r.name_zh)) stkNames[sym] = r.display_name || r.name_zh;
      });
      var out = [];
      (rows || []).forEach(function (r) {
        if (!r || r.is_total) return;
        var sym = cleanSym(r.symbol);
        if (!sym || seen[sym]) return;
        seen[sym] = 1;
        var isOpt = String(r.sec_type || "").toUpperCase() === "OPT";
        var nm = stkNames[sym] || (!isOpt ? (r.display_name || r.name_zh) : "") || lookupBootName(sym) || sym;
        out.push({ symbol: sym, name: nm });
      });
      return out;
    }
    function lookupBootName(sym) {
      var boot = (typeof window !== "undefined" && window.DeskCore && window.DeskCore.readScriptJson)
        ? window.DeskCore.readScriptJson("desk-boot", {}) : {};
      var pools = (boot.rows || []).concat(boot.catalog || []);
      for (var i = 0; i < pools.length; i += 1) {
        if (pools[i] && cleanSym(pools[i].symbol) === sym) return pools[i].name || sym;
      }
      return "";
    }
    function rowsForSource(src) {
      var seg = src === "stock" || src === "option" ? src : "all";
      return dedupUnderlying(hooks.getSortedRowsForSegment(seg));
    }
    function lookupRow(sym) {
      var clean = cleanSym(sym);
      if (!clean) return null;
      var all = dedupUnderlying(hooks.getSortedRowsForSegment("all"));
      for (var i = 0; i < all.length; i += 1) {
        if (all[i].symbol === clean) return all[i];
      }
      return { symbol: clean, name: lookupBootName(clean) || clean };
    }
    function sourceLabel(src) {
      var items = cfg.gridSources || [];
      for (var i = 0; i < items.length; i += 1) {
        if (items[i].id === src) return items[i].label;
      }
      return src === "custom" ? "自定义" : src;
    }
    function gridState() {
      return {
        dom: dom,
        storage: stKeys,
        allowExternalCustom: true,
        getGridSources: function () { return cfg.gridSources; },
        getGridSrc: function () { return gridSrc; },
        setGridSrc: function (v) { gridSrc = v; },
        getGroup: function () { return hooks.getSegment(); },
        setGroup: function (v) { hooks.setSegment(v); },
        getRows: function () { return rowsForSource("all"); },
        visibleRows: function () { return rowsForSource(hooks.getSegment()); },
        rowsForSource: rowsForSource,
        lookupRow: lookupRow,
        getGridCells: function () { return gridCells; },
        setGridCells: function (v) { gridCells = v; },
        getGridLay: function () { return gridLay; },
        getGridPage: function () { return gridPage; },
        setGridPage: function (v) { gridPage = v; },
        saveJSON: saveJson,
        renderGrid: function () { lastGridFp = ""; render(); hooks.syncLines(); },
        onSelectGridSource: function (val) {
          if (val === "custom") {
            if (window.DeskGrid && DeskGrid.toCustomGrid) DeskGrid.toCustomGrid(gridState());
            gridSrc = "custom";
          } else {
            gridSrc = val;
            gridPage = 0;
            hooks.setSegment(val);
            if (hooks.renderTabs) hooks.renderTabs();
            if (hooks.renderBody) hooks.renderBody();
          }
          saveJson(stKeys.gridSrc, gridSrc);
          lastGridFp = "";
          render();
          hooks.syncLines();
        }
      };
    }
    function gridSourceName() {
      if (typeof window !== "undefined" && window.DeskGrid && DeskGrid.gridSourceName) {
        return DeskGrid.gridSourceName(gridState());
      }
      return gridSrc || hooks.getSegment() || "all";
    }
    function gridPageList() {
      if (typeof window !== "undefined" && window.DeskGrid && DeskGrid.gridPageList) {
        return DeskGrid.gridPageList(gridState());
      }
      var list = rowsForSource(hooks.getSegment());
      return { list: list.slice(0, gridLay), pages: 1, n: gridLay };
    }
    function loadChartFn(symbol, view, el, sc) {
      if (typeof window !== "undefined" && window.DeskPanel && DeskPanel.loadChart) {
        DeskPanel.loadChart(symbol, view, el, sc);
      } else if (typeof window !== "undefined" && window.DeskChart && DeskChart.loadChart) {
        DeskChart.loadChart(symbol, view, el, sc);
      }
    }
    function buildGridCtx(forceOff, scopeObj) {
      var enabled = cfg.features.multiChart !== false;
      return {
        dom: dom,
        storage: stKeys,
        forceOff: !!forceOff || !enabled,
        rows: rowsForSource("all"),
        quotes: quoteMap(),
        getGridOn: function () { return enabled && gridOn; },
        getGridLay: function () { return gridLay; },
        getGridPeriod: getPeriod,
        getGridPage: function () { return gridPage; },
        getSelected: function () { return hooks.getSelectedSymbol() || ""; },
        getListScope: function () { return scopeObj || gridScope || (hooks.getActiveScope ? hooks.getActiveScope() : null); },
        gridPageList: gridPageList,
        gridSourceName: gridSourceName,
        gridSourceLabel: sourceLabel,
        priceTone: priceTone,
        fmtNum: fmtNum,
        fmtPct: fmtPctPoints,
        loadChart: loadChartFn,
        saveJSON: saveJson,
        swapGridCells: function (fromIdx, toIdx) {
          if (window.DeskGrid && DeskGrid.toCustomGrid) DeskGrid.toCustomGrid(gridState());
          var curVis = gridPageList().list.map(function (r) { return r && r.symbol; }).filter(Boolean);
          var list = (gridCells || []).slice();
          curVis.forEach(function (s, i) { if (!list[i]) list[i] = s; });
          var tmp = list[fromIdx];
          list[fromIdx] = list[toIdx];
          list[toIdx] = tmp;
          gridCells = list.filter(Boolean);
          saveJson(stKeys.gridCells, gridCells);
          lastGridFp = "";
          render();
          hooks.syncLines();
        }
      };
    }
    function render(opts) {
      if (typeof window === "undefined" || !window.DeskGrid || !DeskGrid.renderGrid) return;
      if (hooks.getOpenId() !== "positions" || cfg.features.multiChart === false) {
        lastGridFp = "";
        closeGridScope();
        DeskGrid.renderGrid(buildGridCtx(true, null));
        return;
      }
      if (!gridOn) {
        lastGridFp = "";
        closeGridScope();
        DeskGrid.renderGrid(buildGridCtx(false, null));
        return;
      }
      var pageInfo = gridPageList();
      var fp = [1, gridLay, getPeriod(), gridSourceName(), gridPage, pageInfo.list.map(function (r) { return r.symbol; }).join(",")].join("|");
      if (opts && opts.ifChanged && fp === lastGridFp) {
        var pageEl = $(dom.gridPageId);
        if (pageEl) pageEl.textContent = (gridPage + 1) + "/" + pageInfo.pages;
        return;
      }
      lastGridFp = fp;
      var sc = openFreshGridScope();
      DeskGrid.renderGrid(buildGridCtx(false, sc));
    }
    function scheduleResize() {
      function run() { resizeCharts(); }
      if (typeof window !== "undefined" && window.requestAnimationFrame) window.requestAnimationFrame(run);
      else run();
    }
    function resizeCharts() {
      if (hooks.getOpenId() !== "positions" || !gridOn) return;
      if (typeof window === "undefined" || !window.DeskChart || !DeskChart.redrawGridChart) return;
      var host = $(dom.gridId);
      if (!host || !host.querySelectorAll) return;
      host.querySelectorAll(".gc").forEach(function (cell) {
        var sym = cell.getAttribute("data-symbol");
        if (sym) DeskChart.redrawGridChart(sym);
      });
    }
    function onQuotes(session) {
      if (hooks.getOpenId() !== "positions" || !gridOn) return;
      var host = $(dom.gridId);
      if (!host || !host.querySelectorAll) return;
      var qm = quoteMap();
      host.querySelectorAll(".gc").forEach(function (cell) {
        var sym = cell.getAttribute("data-symbol");
        var q = qm[sym] || {};
        var span = cell.querySelector ? cell.querySelector("[data-gp]") : null;
        if (span) {
          span.textContent = q.last == null ? MISSING : fmtNum(q.last, 2) + " (" + fmtPctPoints(q.pct) + ")";
          span.className = "num " + priceTone(q);
        }
        if (window.DeskChart && DeskChart.redrawGridChart) DeskChart.redrawGridChart(sym, false, q, session);
      });
    }
    function paintSelection(sym) {
      var host = $(dom.gridId);
      if (!host || !host.querySelectorAll) return;
      host.querySelectorAll(".gc").forEach(function (cell) {
        if (cell.classList) cell.classList.toggle("sel", !!sym && cleanSym(cell.getAttribute("data-symbol")) === sym);
      });
    }
    function toggleMode() {
      if (hooks.getOpenId() !== "positions") return;
      gridOn = !gridOn;
      saveJson(stKeys.viewMode, gridOn ? "grid" : "list");
      lastGridFp = "";
      if (gridOn) {
        gridSideOpen = false;
        if (hooks.closeDetailSilently) hooks.closeDetailSilently();
      } else {
        if (hooks.renderBody) hooks.renderBody();
        if (hooks.restoreDetailIfAllowed) hooks.restoreDetailIfAllowed();
      }
      render();
      if (hooks.syncToolbar) hooks.syncToolbar();
      hooks.syncLines();
      scheduleResize();
    }
    function bindEvents() {
      var btn = $(dom.gridBtnId);
      if (btn) btn.addEventListener("click", toggleMode);
      var layBtn = $(dom.gridLayId);
      if (layBtn) layBtn.addEventListener("click", function () {
        var seq = [1, 2, 4, 6, 9];
        gridLay = seq[(seq.indexOf(gridLay) + 1) % seq.length];
        layBtn.textContent = String(gridLay);
        saveJson(stKeys.gridLay, gridLay);
        lastGridFp = "";
        render();
        hooks.syncLines();
      });
      var prevBtn = $(dom.gridPrevId);
      var nextBtn = $(dom.gridNextId);
      if (prevBtn) prevBtn.addEventListener("click", function () { gridPage = Math.max(0, gridPage - 1); lastGridFp = ""; render(); hooks.syncLines(); });
      if (nextBtn) nextBtn.addEventListener("click", function () { gridPage = Math.max(0, gridPage + 1); lastGridFp = ""; render(); hooks.syncLines(); });
      var srcBtn = $(dom.gridSrcId);
      if (srcBtn) srcBtn.addEventListener("click", function () {
        if (window.DeskGrid && DeskGrid.toggleGridSourceMenu) DeskGrid.toggleGridSourceMenu(srcBtn, gridState());
      });
      var periodsEl = $(dom.gridPeriodsId);
      if (periodsEl) periodsEl.addEventListener("click", function (event) {
        var more = event.target && event.target.closest ? event.target.closest("[data-more-min]") : null;
        if (more && window.DeskChart && DeskChart.toggleMoreMin) {
          DeskChart.toggleMoreMin(more, getPeriod(), function (nextP) { setPeriod(nextP); lastGridFp = ""; render(); });
          return;
        }
        var pBtn = event.target && event.target.closest ? event.target.closest("[data-gp]") : null;
        if (pBtn) { setPeriod(pBtn.getAttribute("data-gp")); lastGridFp = ""; render(); }
      });
      var host = $(dom.gridId);
      if (host) {
        host.addEventListener("click", function (event) {
          var pick = event.target && event.target.closest ? event.target.closest("[data-pick]") : null;
          if (pick && window.DeskPanel && DeskPanel.openCmd) {
            DeskPanel.openCmd({
              anchor: pick,
              pick: function (sym) {
                var clean = cleanSym(sym);
                if (clean && window.DeskGrid && DeskGrid.replaceGridCell) {
                  DeskGrid.replaceGridCell(Number(pick.getAttribute("data-pick")), clean, gridState());
                }
              }
            });
            return;
          }
          var cell = event.target && event.target.closest ? event.target.closest(".gc") : null;
          if (!cell) return;
          if (event.detail > 1) { if (clickTimer) { clearTimeout(clickTimer); clickTimer = null; } return; }
          var sym = cleanSym(cell.getAttribute("data-symbol"));
          if (!sym) return;
          var info = lookupRow(sym) || { symbol: sym, name: sym };
          gridSideOpen = true;
          paintSelection(sym);
          if (hooks.previewDetailIfOpen) hooks.previewDetailIfOpen(sym, info);
          if (clickTimer) clearTimeout(clickTimer);
          clickTimer = setTimeout(function () {
            clickTimer = null;
            hooks.openDetail(sym, info);
            scheduleResize();
          }, 260);
        });
        host.addEventListener("dblclick", function (event) {
          if (clickTimer) { clearTimeout(clickTimer); clickTimer = null; }
          var cell = event.target && event.target.closest ? event.target.closest(".gc") : null;
          if (!cell) return;
          var sym = cleanSym(cell.getAttribute("data-symbol"));
          if (sym) location.hash = "stock/" + encodeURIComponent(sym);
        });
        if (window.DeskGrid && DeskGrid.bindGridDrag) DeskGrid.bindGridDrag(host, buildGridCtx(false));
      }
    }
    return {
      config: cfg,
      isGridOn: function () { return gridOn; },
      isGridSideOpen: function () { return gridSideOpen; },
      setGridSideOpen: function (v) { gridSideOpen = !!v; },
      currentSymbols: function () {
        if (!gridOn || hooks.getOpenId() !== "positions") return [];
        return gridPageList().list.map(function (r) { return r.symbol; }).filter(Boolean);
      },
      onSegmentChanged: function (mode) {
        if (gridSrc && gridSrc !== "custom") {
          gridSrc = mode;
          saveJson(stKeys.gridSrc, gridSrc);
        }
        gridPage = 0;
        lastGridFp = "";
      },
      resetFp: function () { lastGridFp = ""; },
      clearTimer: function () { if (clickTimer) { clearTimeout(clickTimer); clickTimer = null; } },
      render: render,
      onQuotes: onQuotes,
      resizeCharts: resizeCharts,
      scheduleResize: scheduleResize,
      paintSelection: paintSelection,
      toggleMode: toggleMode,
      setMode: function (wantGrid) { if (Boolean(wantGrid) !== gridOn) toggleMode(); },
      setLayout: function (nOrCycle) {
        var seq = [1, 2, 4, 6, 9];
        var next = (nOrCycle === "cycle" || nOrCycle === "cycle_layout") ? seq[(seq.indexOf(gridLay) + 1) % seq.length] : Number(nOrCycle);
        if (seq.indexOf(next) < 0) return;
        gridLay = next;
        var layBtn = $(dom.gridLayId);
        if (layBtn) layBtn.textContent = String(gridLay);
        saveJson(stKeys.gridLay, gridLay);
        lastGridFp = "";
        render();
        hooks.syncLines();
      },
      stepPage: function (delta) {
        gridPage = Math.max(0, gridPage + (Number(delta) || 0));
        lastGridFp = "";
        render();
        hooks.syncLines();
      },
      setSource: function (src) {
        var s = String(src || "").trim();
        if (!s) return;
        gridSrc = s;
        gridPage = 0;
        saveJson(stKeys.gridSrc, gridSrc);
        lastGridFp = "";
        render();
        hooks.syncLines();
      },
      bindEvents: bindEvents
    };
  }

  function applyRemoteProfiles(profiles, schemas, hooks) {
    if (!profiles || typeof profiles !== "object") return;
    Object.keys(profiles).forEach(function (pid) {
      var p = profiles[pid];
      var cfg = PAGE_CONFIGS[pid];
      if (!p || !cfg) return;
      if (typeof p.title === "string" && p.title) cfg.title = p.title;
      if (typeof p.multi_chart === "boolean") cfg.features.multiChart = p.multi_chart;
      if (typeof p.right_detail === "boolean") cfg.features.rightDetail = p.right_detail;
      if (typeof p.overview === "boolean") cfg.features.overview = p.overview;
      if (typeof p.total_row === "boolean") cfg.features.totalRow = p.total_row;
      if (typeof p.group_by_underlying === "boolean") cfg.features.groupByUnderlying = p.group_by_underlying;
      if (typeof p.screener_entry === "boolean") cfg.features.screenerEntry = p.screener_entry;
      if (Array.isArray(p.default_columns) && p.default_columns.length) {
        cfg.defaultColumns = p.default_columns.slice();
        var schema = schemas && schemas[pid];
        if (schema && Array.isArray(schema.presets) && schema.presets[0]) {
          schema.presets[0].columns = p.default_columns.slice();
        }
        if (hooks && typeof hooks.rebuildDefault === "function") hooks.rebuildDefault(pid);
      }
      if (pid === "positions" && typeof window !== "undefined" && window.DeskBooks && window.DeskBooks.syncProfile) {
        window.DeskBooks.syncProfile();
      }
      if (pid === "picks" && typeof window !== "undefined" && window.DeskPanel && window.DeskPanel.syncProfile) {
        window.DeskPanel.syncProfile();
      }
    });
  }

  window.DeskWorkbench = {
    PAGE_CONFIGS: PAGE_CONFIGS,
    SHARED_MARKET_FIELDS: SHARED_MARKET_FIELDS,
    METRIC_BACKED_KEYS: METRIC_BACKED_KEYS,
    HOLDING_FIELDS_FOR_PICKS: HOLDING_FIELDS_FOR_PICKS,
    getPageConfig: function (pageId) { return PAGE_CONFIGS[pageId] || null; },
    applyRemoteProfiles: applyRemoteProfiles,
    evalSharedMarketField: evalSharedMarketField,
    buildPositionSharedCols: buildPositionSharedCols,
    evalHoldingForPick: evalHoldingForPick,
    buildPositionTicketSpec: buildPositionTicketSpec,
    findPositionForPreset: findPositionForPreset,
    createPositionsGridController: createPositionsGridController
  };
})();
