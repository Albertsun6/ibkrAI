/* 多图宫格（1/2/4/6/9 联动与拖拽换位）及选股筛选器（#vScreener + DeskTable）（window.DeskGrid）。 */
(function () {
  "use strict";

  // 多图与个股共用 window.DeskChartConfig 统一周期目录与图表配置。
  function chartCfg() { return (typeof window !== "undefined" && window.DeskChartConfig) || null; }

  var SCR_SCHEMA = {
    columns: [
      { k: "no", t: "编号", group: "核心行情", l: 1, stk: 1, pin: 1, w: 76 },
      { k: "sel", t: "选择", group: "核心行情", l: 1, stk: 2, pin: 1, w: 36 },
      { k: "name", t: "名称", group: "核心行情", l: 1, stk: 3, pin: 1, w: 196 },
      { k: "last", t: "最新价", group: "核心行情", w: 96 },
      { k: "pct", t: "涨跌幅", group: "核心行情", w: 96, absSort: 1 },
      { k: "cap", t: "总市值", group: "估值与股息", w: 112, absSort: 1 },
      { k: "pe", t: "市盈率", group: "估值与股息", w: 92 },
      { k: "pb", t: "市净率", group: "估值与股息", w: 88, defaultHidden: true },
      { k: "dy", t: "股息率", group: "估值与股息", w: 92 },
      { k: "r5", t: "5日涨幅", group: "阶段涨幅", w: 92, absSort: 1, defaultHidden: true },
      { k: "ytd", t: "年初至今", group: "阶段涨幅", w: 96, absSort: 1, defaultHidden: true },
      { k: "adr20", t: "20日ADR%", group: "波动率与动能", w: 92, defaultHidden: true },
      { k: "atr20", t: "20日ATR%", group: "波动率与动能", w: 92, defaultHidden: true },
      { k: "iv_rank", t: "IV Rank", group: "波动率与动能", w: 88, defaultHidden: true },
      { k: "rs", t: "RS强度", group: "波动率与动能", w: 84, defaultHidden: true },
      { k: "rvol", t: "相对放量", group: "波动率与动能", w: 88, defaultHidden: true },
      { k: "spread_pct", t: "买卖点差", group: "流动性与摩擦", w: 92, defaultHidden: true },
      { k: "adv_usd", t: "日均成交额", group: "流动性与摩擦", w: 108, absSort: 1, defaultHidden: true },
      { k: "liq_score", t: "流动性分", group: "流动性与摩擦", w: 84, defaultHidden: true }
    ],
    presets: [
      { id: "standard", label: "估值筛选", columns: ["no", "sel", "name", "last", "pct", "cap", "pe", "dy"] },
      { id: "high_vol", label: "大盘高波", columns: ["no", "sel", "name", "last", "pct", "cap", "adr20", "atr20", "iv_rank", "rs", "rvol", "spread_pct", "adv_usd", "liq_score"] },
      { id: "full", label: "全量指标", columns: ["no", "sel", "name", "last", "pct", "cap", "adr20", "atr20", "iv_rank", "rs", "rvol", "spread_pct", "adv_usd", "liq_score", "pe", "pb", "dy", "r5", "ytd"] }
    ]
  };

  function $(id) { return document.getElementById(id); }

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function logoHtml(row) {
    if (typeof window !== "undefined" && window.DeskLogos) return window.DeskLogos.logoHtml(row);
    var sym = String((row && row.symbol) || "");
    return '<span class="lg">' + esc(sym ? sym.slice(0, 1) : "?") + "</span>";
  }

  var DEFAULT_DOM = {
    gridId: "grid",
    gridViewId: "gridview",
    tableWrapId: "desk-tablewrap",
    gridBtnId: "btn-grid",
    gridLayId: "g-lay",
    gridSrcId: "g-src",
    gridPeriodsId: "g-periods",
    gridCtoolsId: "g-ctools",
    gridPageId: "g-page",
    gridPrevId: "g-prev",
    gridNextId: "g-next",
    chartCellPrefix: "gch-"
  };
  var DEFAULT_STORAGE = {
    viewMode: "desk.view",
    gridLay: "desk.gLay",
    gridCells: "desk.gCells",
    gridSrc: "desk.gSrc"
  };

  function domOf(ctx) { return (ctx && ctx.dom) || DEFAULT_DOM; }
  function storageOf(ctx) { return (ctx && ctx.storage) || DEFAULT_STORAGE; }

  function stopGridCharts(host) {
    if (!host || !host.querySelectorAll || !window.DeskChart || !DeskChart.stopChartRequest) return;
    host.querySelectorAll(".gch").forEach(function (node) { DeskChart.stopChartRequest(node); });
  }

  /* 切换按钮写的是「点了去哪」：在列表时是多图，在多图时是列表 */
  function markGridBtn(btn, gridOn) {
    if (!btn) return;
    btn.classList.toggle("in-grid", gridOn);
    btn.setAttribute("data-tip", gridOn ? "列表" : "多图");
    btn.setAttribute("aria-label", gridOn ? "列表" : "多图");
  }

  function renderGrid(ctx) {
    var d = domOf(ctx);
    var stKeys = storageOf(ctx);
    var host = $(d.gridId);
    var view = $(d.gridViewId);
    var table = $(d.tableWrapId);
    if (!host || !view) return;
    var forceOff = !!(ctx && ctx.forceOff);
    var gridOn = !forceOff && !!ctx.getGridOn();
    view.classList.toggle("on", gridOn);
    var gridBtn = $(d.gridBtnId);
    markGridBtn(gridBtn, gridOn);
    if (table) table.classList.toggle("off", gridOn);
    if (!gridOn) {
      stopGridCharts(host);
      host.innerHTML = "";
      if (!forceOff && ctx.saveJSON) ctx.saveJSON(stKeys.viewMode, "list");
      var listBody = $("desk-detail-body");
      var listSym = listBody && listBody.getAttribute ? listBody.getAttribute("data-lb-sym") : "";
      if (listSym && typeof window !== "undefined" && window.DeskDetail && window.DeskDetail.syncInspectorWsDetail) {
        window.DeskDetail.syncInspectorWsDetail(listSym, listBody);
      }
      return;
    }
    var gridLay = ctx.getGridLay();
    var n = [1, 2, 4, 6, 9].indexOf(gridLay) >= 0 ? gridLay : 9;
    var layBtn = $(d.gridLayId);
    if (layBtn) layBtn.textContent = String(n);
    var dims = { 1: [1, 1], 2: [1, 2], 4: [2, 2], 6: [2, 3], 9: [3, 3] }[n];
    host.style.setProperty("--grows", dims[0]);
    host.style.setProperty("--gcols", dims[1]);
    var pageInfo = ctx.gridPageList();
    var list = pageInfo.list;
    var srcBtn = $(d.gridSrcId);
    var srcName = ctx.gridSourceName();
    if (srcBtn) srcBtn.textContent = ctx.gridSourceLabel ? ctx.gridSourceLabel(srcName) : (srcName === "custom" ? "自定义" : srcName);
    var periods = $(d.gridPeriodsId);
    var gridPeriod = ctx.getGridPeriod();
    var cfg = chartCfg();
    if (periods) {
      if (cfg && cfg.renderPeriodsBarHtml) {
        periods.innerHTML = cfg.renderPeriodsBarHtml(gridPeriod, "data-gp", false);
      } else {
        var fallbackP = [["intraday", "分时"], ["d5", "5 日"], ["day", "日 K"], ["week", "周 K"], ["month", "月 K"], ["1min", "1 分"], ["5min", "5 分"], ["15min", "15 分"], ["60min", "1 小时"]];
        periods.innerHTML = fallbackP.map(function (pair) {
          return '<button type="button" class="pd' + (pair[0] === gridPeriod ? " on" : "") + '" data-gp="' + pair[0] + '">' + pair[1] + "</button>";
        }).join("");
      }
    }
    if (window.DeskChart && DeskChart.mountGridChartChrome) {
      DeskChart.mountGridChartChrome({
        gridEl: host,
        periodsEl: periods,
        ctoolsEl: $(d.gridCtoolsId),
        period: gridPeriod,
        scope: ctx.getListScope(),
        onReloadGrid: function () { renderGrid(ctx); }
      });
    }
    var page = $(d.gridPageId);
    var custom = srcName === "custom";
    if (page) page.textContent = (ctx.getGridPage() + 1) + "/" + pageInfo.pages;
    [d.gridPrevId, d.gridNextId, d.gridPageId].forEach(function (id) { var node = $(id); if (node) node.hidden = custom; });
    var quotes = ctx.quotes || {};
    var selected = ctx.getSelected();
    var pfx = d.chartCellPrefix || "gch-";
    stopGridCharts(host);
    host.innerHTML = list.map(function (row, index) {
      var q = quotes[row.symbol] || {};
      var tone = ctx.priceTone(q);
      return '<div class="gc' + (row.symbol === selected ? " sel" : "") + '" data-symbol="' + esc(row.symbol) + '" data-i="' + index +
        '"><div class="gh">' + logoHtml(row) + '<b data-pick="' + index + '">' + esc(row.name || row.symbol) + '</b><span class="num ' + tone + '" data-gp>' +
        esc(q.last == null ? "--" : ctx.fmtNum(q.last, 2) + " (" + ctx.fmtPct(q.pct) + ")") + '</span></div><div class="gch" id="' + pfx + esc(row.symbol) + '"></div></div>';
    }).join("");
    var listScope = ctx.getListScope();
    if (listScope) list.forEach(function (row) { ctx.loadChart(row.symbol, gridPeriod, $(pfx + row.symbol), listScope); });
    if (selected) {
      var dBody = $("desk-detail-body");
      var onSel = !!(dBody && dBody.getAttribute && dBody.getAttribute("data-lb-sym") === selected);
      if (onSel && typeof window !== "undefined" && window.DeskDetail && window.DeskDetail.syncInspectorWsDetail) {
        window.DeskDetail.syncInspectorWsDetail(selected, dBody);
      }
      if (onSel && typeof window !== "undefined" && window.DeskTech && window.DeskTech.renderInspectorTechStrip) {
        var slot = dBody.querySelector ? dBody.querySelector('[data-lb-slot="tech"]') : null;
        if (slot) {
          var selDet = null;
          if (window.DeskPanel && window.DeskPanel.onStock) {
            var inPage = list.some(function (row) { return row && row.symbol === selected; });
            if (!inPage && typeof window.fetch === "function") {
              var isDailyG = gridPeriod === "day" || gridPeriod === "week" || gridPeriod === "month" || gridPeriod === "quarter" || gridPeriod === "year";
              var gPrefs = (window.DeskChart && typeof window.DeskChart.getPrefs === "function") ? window.DeskChart.getPrefs() : null;
              var gRth = isDailyG ? 1 : ((gPrefs && gPrefs.rthOnly) ? 1 : 0);
              window.fetch("/api/stock/" + encodeURIComponent(selected) + "?chart=" + encodeURIComponent(gridPeriod) + "&rth=" + gRth + "&watch=0&chart_req=1", { credentials: "same-origin" })
                .then(function (res) { return res && res.ok ? res.json() : null; })
                .then(function (data) { if (data && data.ok && window.DeskPanel && window.DeskPanel.onStock) window.DeskPanel.onStock(data); })
                .catch(function () {});
            }
          }
          if (ctx.getStockDetail && typeof ctx.getStockDetail === "function") selDet = ctx.getStockDetail(selected);
          var fastHtml = window.DeskTech.renderInspectorTechStrip({
            symbol: selected,
            stockDetail: selDet,
            metrics: (ctx.metrics && ctx.metrics[selected]) || {},
            followActiveTf: true,
            chartPeriod: gridPeriod
          });
          if (fastHtml && slot.innerHTML !== fastHtml) slot.innerHTML = fastHtml;
        }
      }
    }
    if (ctx.saveJSON) ctx.saveJSON(stKeys.viewMode, "grid");
  }

  function renderScreener(ctx, opts) {
    var host = $("scr");
    if (!host) return;
    var scrState = ctx.getScrState();
    var isUni = scrState.source === "universe";
    var uDoc = isUni && ctx.getUniverseDoc ? ctx.getUniverseDoc() : null;
    var uFailed = isUni && !uDoc && !!(ctx.isUniverseFailed && ctx.isUniverseFailed());  // 失败了等人点「重试」，不自己接着要
    if (isUni && !uDoc && !uFailed && ctx.fetchUniverse && (!ctx.isUniverseBusy || !ctx.isUniverseBusy())) {
      ctx.fetchUniverse();
    }
    var rows = isUni ? ((uDoc && uDoc.rows) || []) : (ctx.rows || []);
    var metrics = ctx.metrics || {};
    var quotes = ctx.quotes || {};
    function mOf(row) { return isUni ? row : (metrics[row.symbol] || {}); }
    function qOf(row) {
      var q = quotes[row.symbol];
      if (isUni) return (q && q.last != null) ? q : row;
      return q || {};
    }
    function capOf(row) {
      if (isUni) return row.mcap == null || isNaN(Number(row.mcap)) ? null : Number(row.mcap);
      return ctx.derived(row, "cap");
    }
    var sectors = [];
    rows.forEach(function (row) {
      var m = mOf(row);
      var s = m.sector || m.industry || "";
      if (s && sectors.indexOf(s) < 0) sectors.push(s);
    });
    function blank(value) { return value == null || value === "" || isNaN(Number(value)); }
    function hasBound(range) {
      return !!(range && ((range[0] !== "" && range[0] != null) || (range[1] !== "" && range[1] != null)));
    }
    function inRange(value, range) {
      if (!hasBound(range)) return true;
      if (blank(value)) return false;
      if (range[0] !== "" && range[0] != null && Number(value) < Number(range[0])) return false;
      if (range[1] !== "" && range[1] != null && Number(value) > Number(range[1])) return false;
      return true;
    }
    function match(row, preset) {
      var m = mOf(row);
      var q = qOf(row);
      var f = preset || scrState;
      if (isUni && f.onlyRadar && !(row.in_play_tags && row.in_play_tags.length)) return false;
      if (isUni && f.onlyNew && (row.in_pool || row.in_watch)) return false;
      if (isUni && f.preset === 0 && (blank(row.adr5) || Number(row.adr5) < 1.5)) return false;
      if (f.up && (blank(q.pct) || Number(q.pct) < 1)) return false;
      var sector = m.sector || m.industry || "";
      var wanted = f.sectors || [];
      if (wanted.length && (!sector || wanted.indexOf(sector) < 0)) return false;
      var cap = capOf(row);
      if (!inRange(cap == null ? null : cap / 1e8, f.cap)) return false;
      if (!inRange(m.pe, f.pe)) return false;
      if (!inRange(m.dy, f.dy)) return false;
      if (!inRange(m.adr20, f.adr20)) return false;
      if (!inRange(m.iv_rank, f.ivr)) return false;
      if (!inRange(m.spread_pct, f.spread)) return false;
      if (!inRange(m.rs, f.rs)) return false;
      if (!inRange(m.liq_score, f.liq)) return false;
      return true;
    }
    function fmtSpread(v) {
      if (blank(v)) return "--";
      var n = Number(v);
      return (n < 0.1 ? ctx.fmtNum(n, 3) : ctx.fmtNum(n, 2)) + "%";
    }
    function nameCellHtml(row) {
      var sym = esc(row.symbol || "");
      var label = esc((row.name_zh || row.name || row.symbol) + " " + (row.symbol || ""));
      var extra = "";
      if (isUni) {
        if (row.in_pool) extra += ' <span class="badge" style="margin-left:4px;">主池</span>';
        else if (row.in_watch) extra += ' <span class="badge" style="margin-left:4px;">关注</span>';
        else extra += ' <button type="button" class="btn" data-u-watch="' + sym + '" style="height:22px;line-height:20px;padding:0 6px;margin-left:6px;">+ 关注</button>';
        (row.in_play_tags || []).forEach(function (tag) {
          extra += ' <span class="badge on" style="margin-left:4px;border-color:var(--c-brand);color:var(--c-brand);">' + esc(tag) + "</span>";
        });
      }
      return '<span data-open="' + sym + '">' + label + "</span>" + extra;
    }
    function scrNo(row) { return window.DeskUI && DeskUI.rowNo ? DeskUI.rowNo("SC", row.symbol) : ""; }
    if (window.DeskUI && DeskUI.loadRowNos) DeskUI.loadRowNos("SC", rows.map(function (r) { return r.symbol; }), function () { renderScreener(ctx, { liveOnly: true }); });
    var scrCols = [
      { k: "no", t: "编号", l: 1, stk: 1, pin: 1, sort: function (row) { return DeskTable.rowNum(scrNo(row)); }, csv: scrNo, html: function (row) { return esc(scrNo(row)); } },
      { k: "sel", t: "", l: 1, stk: 2, pin: 1, sort: function () { return ""; }, csv: function () { return ""; }, html: function (row) { return '<input type="checkbox" data-c="' + esc(row.symbol) + '"' + (host._checked && host._checked[row.symbol] ? " checked" : "") + ">"; } },
      { k: "name", t: "名称", l: 1, stk: 3, pin: 1, sort: function (row) { return row.symbol || ""; }, csv: function (row) { return (row.name || row.symbol) + " " + row.symbol; }, html: nameCellHtml },
      { k: "last", t: "最新价", sort: function (row) { var q = qOf(row); return q.last == null ? null : Number(q.last); }, csv: function (row) { var q = qOf(row); return q.last == null ? "" : ctx.fmtNum(q.last, 2); }, html: function (row) { var q = qOf(row); return '<span class="num ' + ctx.priceTone(q) + '">' + esc(q.last == null ? "--" : ctx.fmtNum(q.last, 2)) + "</span>"; } },
      { k: "pct", t: "涨跌幅", absSort: 1, sort: function (row) { var q = qOf(row); return q.pct == null ? null : Number(q.pct); }, csv: function (row) { var q = qOf(row); return q.pct == null ? "" : ctx.fmtPct(q.pct); }, html: function (row) { var q = qOf(row); return '<span class="num ' + ctx.priceTone(q) + '">' + esc(ctx.fmtPct(q.pct)) + "</span>"; } },
      { k: "cap", t: "总市值", absSort: 1, sort: function (row) { return capOf(row); }, csv: function (row) { var v = capOf(row); return v == null ? "" : ctx.fVol(v); }, html: function (row) { var v = capOf(row); return esc(v == null ? "--" : ctx.fVol(v)); } },
      { k: "pe", t: "市盈率", sort: function (row) { var m = mOf(row); return m.pe == null ? null : Number(m.pe); }, csv: function (row) { var m = mOf(row); return m.pe == null ? "" : ctx.fmtNum(m.pe, 2); }, html: function (row) { var m = mOf(row); return esc(m.pe == null ? "--" : ctx.fmtNum(m.pe, 2)); } },
      { k: "pb", t: "市净率", sort: function (row) { var m = mOf(row); return m.pb == null ? null : Number(m.pb); }, csv: function (row) { var m = mOf(row); return m.pb == null ? "" : ctx.fmtNum(m.pb, 2); }, html: function (row) { var m = mOf(row); return esc(m.pb == null ? "--" : ctx.fmtNum(m.pb, 2)); } },
      { k: "dy", t: "股息率", sort: function (row) { var m = mOf(row); return m.dy == null ? null : Number(m.dy); }, csv: function (row) { var m = mOf(row); return m.dy == null ? "" : ctx.fmtNum(m.dy, 2) + "%"; }, html: function (row) { var m = mOf(row); return esc(m.dy == null ? "--" : ctx.fmtNum(m.dy, 2) + "%"); } },
      { k: "r5", t: "5日涨幅", absSort: 1, sort: function (row) { var m = mOf(row); return m.r5 == null ? null : Number(m.r5); }, csv: function (row) { var m = mOf(row); return m.r5 == null ? "" : ctx.fmtPct(m.r5); }, html: function (row) { var m = mOf(row); return esc(ctx.fmtPct(m.r5)); } },
      { k: "ytd", t: "年初至今", absSort: 1, sort: function (row) { var m = mOf(row); return m.ytd == null ? null : Number(m.ytd); }, csv: function (row) { var m = mOf(row); return m.ytd == null ? "" : ctx.fmtPct(m.ytd); }, html: function (row) { var m = mOf(row); return esc(ctx.fmtPct(m.ytd)); } },
      { k: "adr20", t: "20日ADR%", sort: function (row) { var m = mOf(row); return m.adr20 == null ? null : Number(m.adr20); }, csv: function (row) { var m = mOf(row); return m.adr20 == null ? "" : ctx.fmtNum(m.adr20, 2) + "%"; }, html: function (row) { var m = mOf(row); return esc(m.adr20 == null ? "--" : ctx.fmtNum(m.adr20, 2) + "%"); } },
      { k: "atr20", t: "20日ATR%", sort: function (row) { var m = mOf(row); return m.atr20 == null ? null : Number(m.atr20); }, csv: function (row) { var m = mOf(row); return m.atr20 == null ? "" : ctx.fmtNum(m.atr20, 2) + "%"; }, html: function (row) { var m = mOf(row); return esc(m.atr20 == null ? "--" : ctx.fmtNum(m.atr20, 2) + "%"); } },
      { k: "iv_rank", t: "IV Rank", sort: function (row) { var m = mOf(row); return m.iv_rank == null ? null : Number(m.iv_rank); }, csv: function (row) { var m = mOf(row); return m.iv_rank == null ? "" : ctx.fmtNum(m.iv_rank, 1); }, html: function (row) { var m = mOf(row); return esc(m.iv_rank == null ? "--" : ctx.fmtNum(m.iv_rank, 1)); } },
      { k: "rs", t: "RS强度", sort: function (row) { var m = mOf(row); return m.rs == null ? null : Number(m.rs); }, csv: function (row) { var m = mOf(row); return m.rs == null ? "" : ctx.fmtNum(m.rs, 1); }, html: function (row) { var m = mOf(row); return esc(m.rs == null ? "--" : ctx.fmtNum(m.rs, 1)); } },
      { k: "rvol", t: "相对放量", sort: function (row) { var m = mOf(row); return m.rvol == null ? null : Number(m.rvol); }, csv: function (row) { var m = mOf(row); return m.rvol == null ? "" : ctx.fmtNum(m.rvol, 2) + "x"; }, html: function (row) { var m = mOf(row); return esc(m.rvol == null ? "--" : ctx.fmtNum(m.rvol, 2) + "x"); } },
      { k: "spread_pct", t: "买卖点差", sort: function (row) { var m = mOf(row); return m.spread_pct == null ? null : Number(m.spread_pct); }, csv: function (row) { var m = mOf(row); return m.spread_pct == null ? "" : fmtSpread(m.spread_pct); }, html: function (row) { var m = mOf(row); return esc(fmtSpread(m.spread_pct)); } },
      { k: "adv_usd", t: "日均成交额", absSort: 1, sort: function (row) { var m = mOf(row); return m.adv_usd == null ? null : Number(m.adv_usd); }, csv: function (row) { var m = mOf(row); return m.adv_usd == null ? "" : ctx.fVol(m.adv_usd); }, html: function (row) { var m = mOf(row); return esc(m.adv_usd == null ? "--" : ctx.fVol(m.adv_usd)); } },
      { k: "liq_score", t: "流动性分", sort: function (row) { var m = mOf(row); return m.liq_score == null ? null : Number(m.liq_score); }, csv: function (row) { var m = mOf(row); return m.liq_score == null ? "" : String(Math.round(Number(m.liq_score))); }, html: function (row) { var m = mOf(row); return esc(m.liq_score == null ? "--" : String(Math.round(Number(m.liq_score)))); } }
    ];
    var scrVis = window.DeskTable ? DeskTable.visibleColumns(scrCols, DeskTable.getState("screener", SCR_SCHEMA)) : scrCols.filter(function (c) { return ["sel", "name", "pct", "cap", "pe", "dy"].indexOf(c.k) >= 0; });
    var scrSort = scrState.sort && scrState.sort.key ? scrState.sort : { key: (scrState.sort && scrState.sort.k) || "pct", dir: (scrState.sort && scrState.sort.dir) || -1, mode: "val" };
    var sortCol = scrVis.filter(function (c) { return c.k === scrSort.key; })[0];
    var all = rows.filter(function (row) { return match(row); });
    if (window.DeskTable && sortCol && scrSort.dir) all = DeskTable.sortRows(all, sortCol, scrSort);
    var pageSize = 20;
    var pages = Math.max(1, Math.ceil(all.length / pageSize));
    scrState.page = Math.min(scrState.page || 0, pages - 1);
    var slice = all.slice(scrState.page * pageSize, scrState.page * pageSize + pageSize);
    var scfg = (ctx.getScreeningCfg && ctx.getScreeningCfg()) || { min_mcap_yi_usd: 100, mega_mcap_yi_usd: 2000, min_adr20_pct: 3, max_spread_pct: 2.5, min_liquidity_score: 6, last_scan_at: "" };
    var busy = !!(ctx.isScanBusy && ctx.isScanBusy());
    var uBusy = !!(ctx.isUniverseBusy && ctx.isUniverseBusy());
    var rBusy = !!(ctx.isUniverseRadarBusy && ctx.isUniverseRadarBusy());
    var watchMsg = (ctx.getUniverseWatchMsg && ctx.getUniverseWatchMsg()) || "";
    var presets = [
      { n: "大盘高波 + 窄价差", tablePreset: "high_vol", f: { up: false, sectors: [], cap: [String(scfg.min_mcap_yi_usd), ""], adr20: [String(scfg.min_adr20_pct), ""], spread: ["", String(scfg.max_spread_pct)], liq: [String(scfg.min_liquidity_score), ""], ivr: ["", ""], rs: ["", ""], pe: ["", ""], dy: ["", ""] } },
      { n: "大市值", f: { up: false, sectors: [], cap: [String(scfg.min_mcap_yi_usd), ""], pe: ["", ""], dy: ["", ""], adr20: ["", ""], ivr: ["", ""], spread: ["", ""], rs: ["", ""], liq: ["", ""] } },
      { n: "超大市值", f: { up: false, sectors: [], cap: [String(scfg.mega_mcap_yi_usd), ""], pe: ["", ""], dy: ["", ""], adr20: ["", ""], ivr: ["", ""], spread: ["", ""], rs: ["", ""], liq: ["", ""] } },
      { n: "今日大涨", f: { up: true, sectors: [], cap: ["", ""], pe: ["", ""], dy: ["", ""], adr20: ["", ""], ivr: ["", ""], spread: ["", ""], rs: ["", ""], liq: ["", ""] } },
      { n: "低估值", f: { up: false, pe: ["0", "20"], sectors: [], cap: ["", ""], dy: ["", ""], adr20: ["", ""], ivr: ["", ""], spread: ["", ""], rs: ["", ""], liq: ["", ""] } },
      { n: "高股息", f: { up: false, dy: ["2.5", ""], sectors: [], cap: ["", ""], pe: ["", ""], adr20: ["", ""], ivr: ["", ""], spread: ["", ""], rs: ["", ""], liq: ["", ""] } }
    ];
    var cfgHtml = host._cfgOpen
      ? '<div class="dui-cfg-row" id="scr-cfg">' +
        '<span>大盘 <input class="dui-inp dui-inp-amt" data-scfg="min_mcap_yi_usd" value="' + esc(scfg.min_mcap_yi_usd) + '"> 亿</span>' +
        '<span>超大盘 <input class="dui-inp dui-inp-amt" data-scfg="mega_mcap_yi_usd" value="' + esc(scfg.mega_mcap_yi_usd) + '"> 亿</span>' +
        '<span>ADR% <input class="dui-inp dui-inp-sym" data-scfg="min_adr20_pct" value="' + esc(scfg.min_adr20_pct) + '"></span>' +
        '<span>点差% <input class="dui-inp dui-inp-sym" data-scfg="max_spread_pct" value="' + esc(scfg.max_spread_pct) + '"></span>' +
        '<span>流动性 <input class="dui-inp dui-inp-sym" data-scfg="min_liquidity_score" value="' + esc(scfg.min_liquidity_score) + '"></span>' +
        '<div class="dui-spacer"><button type="button" class="dui-btn is-primary" data-s="cfg-save">保存设置</button>' +
        '<button type="button" class="dui-btn" data-s="cfg-reset">恢复默认</button></div></div>'
      : "";
    var radarBadge = "";
    if (isUni && uDoc) {
      var rStatus = String(uDoc.radar_status || "");
      var rawErr = String(uDoc.radar_error || "").trim();
      var shortErr = rawErr.length > 60 ? rawErr.slice(0, 60) + "…" : rawErr;
      var cachedTag = uDoc.radar_cached ? "（缓存）" : "";
      if (rStatus === "error") {
        radarBadge = ' <span class="dn" title="' + esc(rawErr || "扫描失败") + '">· 雷达失败：' + esc(shortErr || "未知错误") + "</span>";
      } else if (rStatus === "partial") {
        var okCh = uDoc.radar_ok_channels != null ? uDoc.radar_ok_channels : "?";
        var totCh = uDoc.radar_total_channels != null ? uDoc.radar_total_channels : "?";
        radarBadge = " · 雷达部分完成(" + esc(String(okCh)) + "/" + esc(String(totCh)) + ")，命中 " + (uDoc.radar_hit_count || 0) + " 只" + cachedTag;
        if (rawErr) radarBadge += ' <span class="dn" title="' + esc(rawErr) + '">（' + esc(shortErr) + "）</span>";
      } else if (rStatus === "offline_l0_only") {
        radarBadge = " · 网关离线仅L0";
      } else if (rStatus === "ok") {
        radarBadge = (uDoc.radar_hit_count ? (" · 雷达命中 " + uDoc.radar_hit_count + " 只") : " · 雷达 0 命中") + cachedTag;
      }
    }
    var scanTag = uFailed ? "" : isUni
      ? ((uBusy ? " · 底池加载中…" : (uDoc && uDoc.data_as_of ? (" · L0 截至 " + esc(uDoc.data_as_of)) : "")) +
         radarBadge +
         (watchMsg ? (" · " + esc(watchMsg)) : ""))
      : (scfg.last_scan_at ? (' · 上次扫描 ' + esc(scfg.last_scan_at)) : "");
    var pagerHtml = pages > 1
      ? '<span class="scr-pg"><button type="button" data-scr-pg="-1"' + (scrState.page <= 0 ? " disabled" : "") + '>‹</button><span>' + (scrState.page + 1) + "/" + pages + '</span><button type="button" data-scr-pg="1"' + (scrState.page >= pages - 1 ? " disabled" : "") + ">›</button></span>"
      : "";
    var scrTblState = window.DeskTable ? DeskTable.getState("screener", SCR_SCHEMA) : { order: [], hidden: [], widths: {} };
    var scrHeadHtml = (window.DeskTable && DeskTable.renderHeaderHtml)
      ? DeskTable.renderHeaderHtml(scrVis, scrTblState, scrSort, {
          colWidth: function (c, st) { return DeskTable.colWidth(c, st, c.k === "sel" ? 36 : (c.k === "name" ? 168 : (c.k === "no" ? 76 : 96))); },
          resizable: true,
          sortable: function (c) { return c.k !== "sel"; },
          sortAttr: "data-scr-sort"
        })
      : "<tr>" + scrVis.map(function (c) {
          var ind = window.DeskTable ? DeskTable.sortIndicator(scrSort, c.k) : "";
          return '<th data-k="' + c.k + '"' + (c.k !== "sel" ? ' data-scr-sort="' + c.k + '"' : "") + (c.l ? ' class="l"' : "") + ">" + esc(c.t + ind) + "</th>";
        }).join("") + "</tr>";
    var scrBodyHtml = (window.DeskTable && DeskTable.renderBodyHtml)
      ? DeskTable.renderBodyHtml(slice, scrVis, scrTblState, {
          colWidth: function (c, st) { return DeskTable.colWidth(c, st, c.k === "sel" ? 36 : (c.k === "name" ? 168 : (c.k === "no" ? 76 : 96))); },
          rowAttrs: function (row) { return { symbol: row.symbol || "" }; },
          renderCell: function (row, c) { return { html: c.html(row) }; }
        })
      : slice.map(function (row) {
          return '<tr data-symbol="' + esc(row.symbol) + '">' + scrVis.map(function (c) {
            return "<td" + (c.l ? ' class="l"' : "") + ">" + c.html(row) + "</td>";
          }).join("") + "</tr>";
        }).join("");
    if (uFailed) scrBodyHtml = '<tr><td colspan="' + scrVis.length + '">' + DeskUI.errorBlock({ message: "百亿底池没拿到", retryAttr: 'data-s="u-retry" data-ai-exempt="pure-visual"' }) + "</td></tr>";
    if (opts && opts.liveOnly) {
      var scrTb = document.getElementById("scr-tb");
      if (scrTb) {
        if (window.DeskCore && DeskCore.patchTableBody) DeskCore.patchTableBody(scrTb, scrBodyHtml);
        else scrTb.innerHTML = scrBodyHtml;
        var cntEl = host.querySelector ? host.querySelector("[data-scr-cnt]") : null;
        if (cntEl) cntEl.textContent = String(all.length);
        var rhead = host.querySelector ? host.querySelector(".rhead") : null;
        var pgEl = rhead && rhead.querySelector ? rhead.querySelector(".scr-pg") : null;
        if (pgEl) {
          if (pages > 1) pgEl.outerHTML = pagerHtml;
          else if (pgEl.remove) pgEl.remove();
        } else if (rhead && pages > 1 && rhead.insertAdjacentHTML) {
          rhead.insertAdjacentHTML("beforeend", pagerHtml);
        }
        host._presets = presets;
        host._checked = host._checked || {};
        host._allRows = all;
        host._visCols = scrVis;
        return;
      }
    }
    var srcTabsHtml = '<div class="dui-seg">' +
      '<button type="button" class="' + (!isUni ? "is-on" : "") + '" data-s="src-picks">当前主池</button>' +
      '<button type="button" class="' + (isUni ? "is-on" : "") + '" data-s="src-universe">全市场百亿</button></div>';
    var uniFiltersHtml = isUni
      ? '<button type="button" class="dui-btn' + (scrState.onlyRadar ? " is-primary" : "") + '" data-s="u-only-radar">仅异动</button>' +
        '<button type="button" class="dui-btn' + (scrState.onlyNew ? " is-primary" : "") + '" data-s="u-only-new">仅新机会</button>'
      : "";
    var scanBtnHtml = isUni
      ? '<button type="button" class="dui-btn is-primary" data-s="u-scan"' + (rBusy ? " disabled" : "") + '>' + (rBusy ? "雷达扫描中…" : "全市场雷达") + '</button>'
      : '<button type="button" class="dui-btn is-primary" data-s="scan"' + (busy ? " disabled" : "") + '>' + (busy ? "扫描中…" : "手动扫描") + '</button>';
    var viewSegHtml = '<div class="dui-seg scr-vseg" role="tablist" aria-label="选股视图">' +
      '<button type="button" data-s="back">列表</button>' +
      '<button type="button" class="is-on" aria-selected="true">筛选器</button></div>';

    var rangeDefs = [
      { k: "cap", l: "市值", u: "亿" },
      { k: "adr20", l: "20日ADR%", u: "%" },
      { k: "ivr", l: "IV Rank", u: "" },
      { k: "spread", l: "买卖点差", u: "%" },
      { k: "rs", l: "RS强度", u: "" },
      { k: "liq", l: "流动性分", u: "" },
      { k: "pe", l: "市盈率", u: "" },
      { k: "dy", l: "股息率", u: "%" }
    ];
    var activeChips = [];
    rangeDefs.forEach(function (rd) {
      var pair = scrState[rd.k] || ["", ""];
      var lo = String(pair[0] || "").trim();
      var hi = String(pair[1] || "").trim();
      if (lo || hi) {
        var desc = rd.l + " " + (lo && hi ? (lo + "~" + hi + rd.u) : (lo ? ("≥" + lo + rd.u) : ("≤" + hi + rd.u)));
        activeChips.push('<span class="dui-chip">' + esc(desc) + '<button type="button" class="dui-chip-x" data-s-clear-r="' + rd.k + '" title="清除">×</button></span>');
      }
    });
    var selSectors = scrState.sectors || [];
    var secOpts = '<option value="">板块: 全部</option>' +
      (selSectors.length > 1 ? '<option value="__multi__" selected>已选 ' + selSectors.length + " 板块</option>" : "") +
      sectors.map(function (name) {
        var chosen = selSectors.length === 1 && selSectors[0] === name;
        return '<option value="' + esc(name) + '"' + (chosen ? " selected" : "") + ">板块: " + esc(name) + "</option>";
      }).join("");

    var scrHead = (window.DeskUI && DeskUI.pageHead ? DeskUI.pageHead : function (o) { return '<div class="dui-top"><div>' + (o.metaHtml || "") + (o.actionsHtml || "") + "</div><div>" + o.filtersHtml + o.toolsHtml + "</div></div>"; })({
      title: "筛选器", count: all.length, countTip: "命中条数", countAttr: 'data-scr-cnt="1"',
      metaHtml: '<span class="dui-muted">共 ' + rows.length + scanTag + "</span>",
      actionsHtml: '<button type="button" class="dui-btn' + (host._cfgOpen ? " is-primary" : "") + '" data-s="cfg">阈值设置</button>' +
        (window.DeskTable ? '<button type="button" class="dui-btn" data-scr-csv>导出 CSV</button>' : "") +
        '<button type="button" class="dui-btn" data-s="add">+ 加入关注</button>' + scanBtnHtml,
      filtersHtml: viewSegHtml + srcTabsHtml +
      '<div class="dui-seg">' +
        '<button type="button" class="' + (scrState.preset == null ? "is-on" : "") + '" data-s="reset">全部</button>' +
        presets.map(function (item, i) {
          return '<button type="button" class="' + (scrState.preset === i ? "is-on" : "") + '" data-p="' + i + '">' + esc(item.n) + "</button>";
        }).join("") +
      "</div>" +
      uniFiltersHtml +
      ((scrState.mine || []).map(function (item, i) { return '<button type="button" class="dui-btn" data-m="' + i + '">' + esc(item.n) + "</button>"; }).join("")) +
      '<select class="dui-sel" data-scr-sec-sel title="按板块筛选">' + secOpts + "</select>" +
      activeChips.join(""),
      toolsHtml:
        '<button type="button" class="dui-btn' + (host._advOpen ? " is-primary" : "") + '" data-s="adv">高级区间' + (activeChips.length ? " (" + activeChips.length + ")" : "") + (host._advOpen ? " ▴" : " ▾") + "</button>" +
        '<button type="button" class="dui-btn" data-s="save">保存</button>' +
        '<button type="button" class="dui-btn" data-s="reset">重置</button>' +
        '<span class="rhead">' + (window.DeskTable ? '<button type="button" class="dui-btn" data-scr-cols data-dt-cols-btn data-tip="列设置">列</button>' : "") + pagerHtml + "</span>"
    });

    var advHtml = host._advOpen
      ? '<div class="dui-adv-grid">' + rangeDefs.map(function (rd) {
          var pair = scrState[rd.k] || ["", ""];
          return '<div class="dui-adv-cell"><span class="dui-adv-lbl">' + esc(rd.l) + '</span>' +
            '<input class="dui-inp" data-r="' + rd.k + '" data-i="0" placeholder="最小" value="' + esc(pair[0]) + '">' +
            '<span class="dui-muted">~</span>' +
            '<input class="dui-inp" data-r="' + rd.k + '" data-i="1" placeholder="最大" value="' + esc(pair[1]) + '"></div>';
        }).join("") + "</div>" +
        '<div class="dui-adv-sectors seg">' + sectors.map(function (name) {
          var on = selSectors.indexOf(name) >= 0;
          return '<button type="button" class="dui-btn' + (on ? " is-primary" : "") + '" data-sec="' + esc(name) + '">' + esc(name) + "</button>";
        }).join("") + "</div>"
      : "";

    var topPanelHtml = scrHead.replace(/<\/div>$/, "") + advHtml + cfgHtml + "</div>";
    host.innerHTML = topPanelHtml +
      '<div class="dui-tablewrap tablewrap"><table class="rt qt" id="scr-tbl"><thead id="scr-th">' +
      scrHeadHtml + '</thead><tbody id="scr-tb">' + scrBodyHtml + "</tbody></table></div>";
    var scrTbMounted = document.getElementById("scr-tb");
    if (scrTbMounted && window.DeskCore && DeskCore.bindTableInteraction) DeskCore.bindTableInteraction(scrTbMounted);
    if (window.DeskTable && DeskTable.bindHeaderInteractions) {
      var scrTh = document.getElementById("scr-th");
      if (scrTh) {
        DeskTable.bindHeaderInteractions(scrTh, {
          pageId: "screener",
          schema: SCR_SCHEMA,
          onSort: function (k) {
            if (k === "sel") return;
            var scol = scrCols.filter(function (c) { return c.k === k; })[0];
            scrState.sort = DeskTable.nextSortState(scrSort, k, !!(scol && scol.absSort));
            renderScreener(ctx);
          },
          onChanged: function () { renderScreener(ctx); }
        });
      }
    }
    host._presets = presets;
    host._checked = host._checked || {};
    host._allRows = all;
    host._visCols = scrVis;
  }

  function bindGridDrag(grid, ctx) {
    var drag = null;
    grid.addEventListener("pointerdown", function (event) {
      var cell = event.target.closest(".gc");
      if (!cell || event.button !== 0) return;
      drag = { i: Number(cell.getAttribute("data-i")), x: event.clientX, y: event.clientY, on: false, cell: cell };
    });
    window.addEventListener("pointermove", function (event) {
      if (!drag) return;
      if (!drag.on && Math.hypot(event.clientX - drag.x, event.clientY - drag.y) < 5) return;
      drag.on = true;
      drag.cell.classList.add("gdrag");
      if (!drag.ghost) {
        drag.ghost = document.createElement("div");
        drag.ghost.className = "gghost";
        var sym = drag.cell.getAttribute("data-symbol") || "";
        var grow = (ctx.rows || []).filter(function (item) { return item.symbol === sym; })[0] || { symbol: sym, name: drag.cell.querySelector("b") ? drag.cell.querySelector("b").textContent : sym };
        drag.ghost.innerHTML = logoHtml(grow) + "<b>" + esc(grow.name || grow.symbol) + "</b>";
        document.body.appendChild(drag.ghost);
      }
      drag.ghost.style.transform = "translate(" + (event.clientX + 10) + "px," + (event.clientY + 8) + "px)";
      var el = document.elementFromPoint(event.clientX, event.clientY);
      var cand = el && el.closest ? el.closest(".gc") : null;
      var target = cand && (!grid.contains || grid.contains(cand)) ? cand : null;
      grid.querySelectorAll(".gdrop").forEach(function (node) { node.classList.remove("gdrop"); });
      if (target && target !== drag.cell) target.classList.add("gdrop");
      drag.to = target ? Number(target.getAttribute("data-i")) : -1;
    });
    window.addEventListener("pointerup", function () {
      if (drag && drag.ghost) drag.ghost.remove();
      grid.querySelectorAll(".gdrag, .gdrop").forEach(function (node) { node.classList.remove("gdrag"); node.classList.remove("gdrop"); });
      if (!drag || !drag.on || drag.to < 0 || drag.to === drag.i) { drag = null; return; }
      ctx.swapGridCells(drag.i, drag.to);
      drag = null;
    });
  }

  function bindScreenerEvents(scr, hooks) {
    if (!scr || !hooks) return;
    scr.addEventListener("click", function (event) {
      var t = event.target;
      var s = t.closest("[data-s]");
      var scrState = hooks.getScrState();
      if (s) {
        var action = s.getAttribute("data-s");
        if (action === "back") location.hash = "picks";
        if (action === "src-picks" || action === "src-universe") {
          var nextSource = action === "src-universe" ? "universe" : "picks";
          scrState.source = nextSource;
          scrState.sectors = [];
          scrState.page = 0;
          if (nextSource === "universe" && scrState.preset == null) {
            scrState.preset = 0;
            scrState._autoUniPreset = true;
            var scfg = (hooks.getScreeningCfg && hooks.getScreeningCfg()) || { min_mcap_yi_usd: 100, min_adr20_pct: 3, max_spread_pct: 2.5, min_liquidity_score: 6 };
            scrState.cap = [String(scfg.min_mcap_yi_usd), ""];
            scrState.adr20 = [String(scfg.min_adr20_pct), ""];
            scrState.spread = ["", String(scfg.max_spread_pct)];
            scrState.liq = [String(scfg.min_liquidity_score), ""];
            if (window.DeskTable && typeof DeskTable.applyPreset === "function") {
              DeskTable.applyPreset("screener", SCR_SCHEMA, "high_vol");
            }
          } else if (nextSource === "picks" && scrState._autoUniPreset) {
            scrState.preset = null;
            scrState._autoUniPreset = false;
            scrState.cap = ["", ""];
            scrState.adr20 = ["", ""];
            scrState.spread = ["", ""];
            scrState.liq = ["", ""];
            scrState.onlyRadar = false;
            scrState.onlyNew = false;
          } else if (nextSource === "picks") {
            scrState.onlyRadar = false;
            scrState.onlyNew = false;
          }
          hooks.saveScrState();
          if (scrState.source === "universe" && typeof hooks.fetchUniverse === "function") hooks.fetchUniverse(true);
          else hooks.renderScreener();
          return;
        }
        if (action === "u-only-radar") {
          scrState.onlyRadar = !scrState.onlyRadar;
          scrState.page = 0;
          hooks.saveScrState();
          hooks.renderScreener();
          return;
        }
        if (action === "u-only-new") {
          scrState.onlyNew = !scrState.onlyNew;
          scrState.page = 0;
          hooks.saveScrState();
          hooks.renderScreener();
          return;
        }
        if (action === "u-retry") { hooks.fetchUniverse(true); return; }
        if (action === "u-scan") {
          if (typeof hooks.runUniverseRadarScan === "function") hooks.runUniverseRadarScan();
          return;
        }
        if (action === "scan") {
          if (typeof hooks.runManualScan === "function") hooks.runManualScan();
          return;
        }
        if (action === "adv") {
          scr._advOpen = !scr._advOpen;
          hooks.renderScreener();
          return;
        }
        if (action === "cfg") {
          scr._cfgOpen = !scr._cfgOpen;
          hooks.renderScreener();
          return;
        }
        if (action === "cfg-save") {
          var nextCfg = {};
          scr.querySelectorAll("[data-scfg]").forEach(function (inp) {
            nextCfg[inp.getAttribute("data-scfg")] = inp.value.trim();
          });
          scr._cfgOpen = false;
          if (typeof hooks.saveScreeningCfg === "function") hooks.saveScreeningCfg(nextCfg);
          else hooks.renderScreener();
          return;
        }
        if (action === "cfg-reset") {
          scr._cfgOpen = false;
          if (typeof hooks.resetScreeningCfg === "function") hooks.resetScreeningCfg();
          else hooks.renderScreener();
          return;
        }
        if (action === "reset") {
          scrState = { source: scrState.source || "picks", onlyRadar: false, onlyNew: false, _autoUniPreset: false, preset: null, sectors: [], cap: ["", ""], pe: ["", ""], dy: ["", ""], adr20: ["", ""], ivr: ["", ""], spread: ["", ""], rs: ["", ""], liq: ["", ""], mine: scrState.mine || [], page: 0 };
          hooks.setScrState(scrState);
        }
        if (action === "save") {
          scrState.mine = scrState.mine || [];
          scrState.mine.push({
            n: "我的策略 " + (scrState.mine.length + 1),
            sectors: (scrState.sectors || []).slice(),
            cap: (scrState.cap || ["", ""]).slice(),
            pe: (scrState.pe || ["", ""]).slice(),
            dy: (scrState.dy || ["", ""]).slice(),
            adr20: (scrState.adr20 || ["", ""]).slice(),
            ivr: (scrState.ivr || ["", ""]).slice(),
            spread: (scrState.spread || ["", ""]).slice(),
            rs: (scrState.rs || ["", ""]).slice(),
            liq: (scrState.liq || ["", ""]).slice(),
            up: !!scrState.up
          });
        }
        if (action === "add") {
          hooks.addCheckedToWatch(scr._checked || {});
          scr._checked = {};
        }
        hooks.saveScrState();
        hooks.renderScreener();
        return;
      }
      var clearChip = t.closest("[data-s-clear-r]");
      if (clearChip) {
        var rk = clearChip.getAttribute("data-s-clear-r");
        if (rk) {
          scrState[rk] = ["", ""];
          scrState.preset = null;
          scrState.page = 0;
          hooks.saveScrState();
          hooks.renderScreener();
        }
        return;
      }
      var preset = t.closest("[data-p]");
      if (preset && scr._presets) {
        var item = scr._presets[Number(preset.getAttribute("data-p"))];
        scrState._autoUniPreset = false;
        scrState.preset = Number(preset.getAttribute("data-p"));
        scrState.sectors = (item.f.sectors || []).slice();
        scrState.cap = (item.f.cap || ["", ""]).slice();
        scrState.pe = (item.f.pe || ["", ""]).slice();
        scrState.dy = (item.f.dy || ["", ""]).slice();
        scrState.adr20 = (item.f.adr20 || ["", ""]).slice();
        scrState.ivr = (item.f.ivr || ["", ""]).slice();
        scrState.spread = (item.f.spread || ["", ""]).slice();
        scrState.rs = (item.f.rs || ["", ""]).slice();
        scrState.liq = (item.f.liq || ["", ""]).slice();
        scrState.up = !!item.f.up;
        scrState.page = 0;
        if (item.tablePreset && window.DeskTable && typeof DeskTable.applyPreset === "function") {
          DeskTable.applyPreset("screener", SCR_SCHEMA, item.tablePreset);
        }
        hooks.saveScrState();
        hooks.renderScreener();
        return;
      }
      var sec = t.closest("[data-sec]");
      if (sec) {
        var name = sec.getAttribute("data-sec");
        scrState.sectors = scrState.sectors || [];
        var at = scrState.sectors.indexOf(name);
        if (at >= 0) scrState.sectors.splice(at, 1); else scrState.sectors.push(name);
        scrState.preset = null;
        hooks.saveScrState();
        hooks.renderScreener();
        return;
      }
      var uWatch = t.closest("[data-u-watch]");
      if (uWatch) {
        var sym = uWatch.getAttribute("data-u-watch");
        var pack = {};
        if (sym) pack[sym] = true;
        hooks.addCheckedToWatch(pack);
        return;
      }
      var open = t.closest("[data-open]");
      if (open) { location.hash = "stock/" + open.getAttribute("data-open"); return; }
      var scrColsBtn = t.closest("[data-scr-cols]");
      if (scrColsBtn && window.DeskTable) {
        DeskTable.openConfigModal({
          pageId: "screener",
          schema: SCR_SCHEMA,
          anchor: scrColsBtn,
          onExportCsv: function () {
            var cols = (scr._visCols || []).filter(function (c) { return c.k !== "sel"; });
            DeskTable.exportCsv("hetian-screener-" + new Date().toISOString().slice(0, 10) + ".csv", cols, scr._allRows || [], null);
          }
        });
        return;
      }
      var scrCsvBtn = t.closest("[data-scr-csv]");
      if (scrCsvBtn && window.DeskTable) {
        var exportCols = (scr._visCols || []).filter(function (c) { return c.k !== "sel"; });
        DeskTable.exportCsv("hetian-screener-" + new Date().toISOString().slice(0, 10) + ".csv", exportCols, scr._allRows || [], null);
        return;
      }
      var scrSortTh = t.closest("[data-scr-sort]");
      if (scrSortTh && window.DeskTable) {
        var sk = scrSortTh.getAttribute("data-scr-sort");
        var scol = SCR_SCHEMA.columns.filter(function (c) { return c.k === sk; })[0];
        var cur = scrState.sort && scrState.sort.key ? scrState.sort : { key: (scrState.sort && scrState.sort.k) || "", dir: 0, mode: "val" };
        scrState.sort = DeskTable.nextSortState(cur, sk, !!(scol && scol.absSort));
        scrState.page = 0;
        hooks.saveScrState();
        hooks.renderScreener();
        return;
      }
      var scrPg = t.closest("[data-scr-pg]");
      if (scrPg) {
        scrState.page = Math.max(0, (scrState.page || 0) + Number(scrPg.getAttribute("data-scr-pg")));
        hooks.saveScrState();
        hooks.renderScreener();
        return;
      }
      var mine = t.closest("[data-m]");
      if (mine && scrState.mine) {
        var saved = scrState.mine[Number(mine.getAttribute("data-m"))];
        if (saved) {
          scrState.sectors = (saved.sectors || []).slice();
          scrState.cap = (saved.cap || ["", ""]).slice();
          scrState.pe = (saved.pe || ["", ""]).slice();
          scrState.dy = (saved.dy || ["", ""]).slice();
          scrState.adr20 = (saved.adr20 || ["", ""]).slice();
          scrState.ivr = (saved.ivr || ["", ""]).slice();
          scrState.spread = (saved.spread || ["", ""]).slice();
          scrState.rs = (saved.rs || ["", ""]).slice();
          scrState.liq = (saved.liq || ["", ""]).slice();
          scrState.up = !!saved.up;
          scrState.preset = null;
          hooks.saveScrState();
          hooks.renderScreener();
        }
      }
    });
    scr.addEventListener("dblclick", function (event) {
      if (event.target && event.target.closest && event.target.closest("button, a, input, select")) return;
      var tr = event.target && event.target.closest ? event.target.closest("tr[data-symbol]") : null;
      if (tr) hooks.openListedStock(tr.getAttribute("data-symbol"));
    });
    scr.addEventListener("change", function (event) {
      var t = event.target;
      if (t.getAttribute("data-c")) { scr._checked = scr._checked || {}; scr._checked[t.getAttribute("data-c")] = t.checked; return; }
      if (t.hasAttribute && t.hasAttribute("data-scr-sec-sel")) {
        var sv = String(t.value || "");
        if (sv === "__multi__") return;
        var sState = hooks.getScrState();
        sState.sectors = sv ? [sv] : [];
        sState.preset = null;
        sState.page = 0;
        hooks.saveScrState();
        hooks.renderScreener();
        return;
      }
      if (!t.getAttribute("data-r")) return;
      var scrState = hooks.getScrState();
      var key = t.getAttribute("data-r");
      scrState[key] = scrState[key] || ["", ""];
      scrState[key][Number(t.getAttribute("data-i"))] = t.value.trim();
      scrState.preset = null;
      hooks.saveScrState();
      hooks.renderScreener();
    });
  }

  function gridSourceItems(st) {
    if (st && typeof st.getGridSources === "function") return st.getGridSources() || [];
    var groups = (st && st.getBoot && st.getBoot().groups) || [];
    var lists = window.featureOn && !window.featureOn("picks") ? ["关注"] : ["全部"].concat(groups).concat(["关注"]);
    return ["custom"].concat(lists).map(function (name) {
      return { id: name, label: name === "custom" ? "自定义" : name };
    });
  }

  function gridSourceName(st) {
    var src = st.getGridSrc();
    if (src === "custom") return "custom";
    var items = gridSourceItems(st);
    if (src && items.some(function (it) { return it.id === src; })) return src;
    return st.getGroup();
  }

  function gridUniverse(st) {
    var src = gridSourceName(st);
    var rows = st.getRows() || [];
    if (src === "custom") {
      var cells = (st.getGridCells() || []).filter(function (sym) {
        return !!sym && (st.allowExternalCustom || rows.some(function (row) { return row.symbol === sym; }));
      });
      var seen = {};
      cells.forEach(function (sym) { seen[sym] = 1; });
      st.visibleRows().concat(rows).forEach(function (row) {
        if (cells.length >= 9) return;
        if (row && row.symbol && !seen[row.symbol]) { cells.push(row.symbol); seen[row.symbol] = 1; }
      });
      return cells.slice(0, st.getGridLay()).map(function (sym) {
        return rows.filter(function (row) { return row.symbol === sym; })[0] || (st.lookupRow && st.lookupRow(sym)) || { symbol: sym, name: sym };
      }).filter(Boolean);
    }
    if (typeof st.rowsForSource === "function") return st.rowsForSource(src) || [];
    var saved = st.getGroup();
    if (src !== saved) st.setGroup(src);
    var list = st.visibleRows();
    st.setGroup(saved);
    return list;
  }

  function gridPageList(st) {
    var src = gridUniverse(st);
    var lay = st.getGridLay();
    var n = [1, 2, 4, 6, 9].indexOf(lay) >= 0 ? lay : 9;
    var custom = gridSourceName(st) === "custom";
    var pages = custom ? 1 : Math.max(1, Math.ceil(src.length / n));
    var page = custom ? 0 : Math.max(0, Math.min(st.getGridPage(), pages - 1));
    st.setGridPage(page);
    return { list: custom ? src.slice(0, n) : src.slice(page * n, page * n + n), pages: pages, n: n };
  }

  function toCustomGrid(st) {
    if (gridSourceName(st) === "custom") return;
    var stKeys = storageOf(st);
    var page = gridPageList(st);
    var cur = page.list.map(function (row) { return row.symbol; });
    var rest = (st.getGridCells() || []).filter(function (sym) { return cur.indexOf(sym) < 0; });
    var nextCells = cur.concat(rest).slice(0, 9);
    st.setGridCells(nextCells);
    st.setGridSrc("custom");
    st.saveJSON(stKeys.gridCells, nextCells);
    st.saveJSON(stKeys.gridSrc, "custom");
  }

  function replaceGridCell(index, sym, st) {
    var stKeys = storageOf(st);
    toCustomGrid(st);
    var curVis = gridPageList(st).list.map(function (row) { return row && row.symbol; }).filter(Boolean);
    var cells = (st.getGridCells() || []).slice();
    curVis.forEach(function (s, i) { if (!cells[i]) cells[i] = s; });
    var found = cells.indexOf(sym);
    if (found >= 0 && found !== index) cells[found] = cells[index];
    cells[index] = sym;
    cells = cells.filter(Boolean);
    st.setGridCells(cells);
    st.saveJSON(stKeys.gridCells, cells);
    st.renderGrid();
  }

  function toggleGridSourceMenu(gSrc, st) {
    var menu = $("g-menu");
    if (!menu) {
      menu = document.createElement("div"); menu.id = "g-menu"; menu.className = "pop gmenu"; document.body.appendChild(menu);
    }
    var src = gridSourceName(st);
    var items = gridSourceItems(st);
    menu._onPickSrc = (st && typeof st.onSelectGridSource === "function") ? st.onSelectGridSource : null;
    if (!menu._deskGridBound) {
      menu._deskGridBound = true;
      menu.addEventListener("click", function (event) {
        var btn = event.target && event.target.closest ? event.target.closest("[data-src]") : null;
        if (!btn || typeof menu._onPickSrc !== "function") return;
        event.stopPropagation();
        var val = btn.getAttribute("data-src");
        menu.classList.remove("on");
        menu._onPickSrc(val);
      });
    }
    menu.innerHTML = items.map(function (item) {
      var on = (item.id === "custom" && src === "custom") || item.id === src;
      return '<button type="button" data-src="' + esc(item.id) + '"' + (on ? ' class="on"' : "") + ">" + esc(item.label) + "</button>";
    }).join("");
    menu.classList.add("on");
    var rect = gSrc.getBoundingClientRect();
    menu.style.left = rect.left + "px"; menu.style.top = (rect.bottom + 4) + "px";
  }

  function createScreenerCtx(st) {
    function syncActivePresetFromCfg() {
      var scrState = st.getScrState();
      var cfg = st.getScreeningCfg();
      if (scrState.preset === 0) {
        scrState.cap = [String(cfg.min_mcap_yi_usd), ""];
        scrState.adr20 = [String(cfg.min_adr20_pct), ""];
        scrState.spread = ["", String(cfg.max_spread_pct)];
        scrState.liq = [String(cfg.min_liquidity_score), ""];
      } else if (scrState.preset === 1) {
        scrState.cap = [String(cfg.min_mcap_yi_usd), ""];
      } else if (scrState.preset === 2) {
        scrState.cap = [String(cfg.mega_mcap_yi_usd), ""];
      }
      st.saveJSON("desk.scr", scrState);
    }
    return {
      getScrState: st.getScrState,
      setScrState: st.setScrState,
      saveScrState: function () { st.saveJSON("desk.scr", st.getScrState()); },
      getScreeningCfg: st.getScreeningCfg,
      getUniverseDoc: st.getUniverseDoc,
      isUniverseBusy: st.isUniverseBusy,
      isUniverseRadarBusy: st.isUniverseRadarBusy,
      getUniverseWatchMsg: st.getUniverseWatchMsg,
      fetchUniverse: st.fetchUniverse,
      runUniverseRadarScan: st.runUniverseRadarScan,
      saveScreeningCfg: function (nextCfg) {
        if (!window.fetch) return;
        var sTok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
        fetch("/api/picks/screening-config", {
          method: "PUT",
          credentials: "same-origin",
          headers: sTok ? { "Content-Type": "application/json", Accept: "application/json", "X-CSRF-Token": sTok } : { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify(nextCfg || {})
        }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
          if (!d || !d.config) return;
          st.setScreeningCfg(Object.assign({}, st.getScreeningCfg(), d.config));
          syncActivePresetFromCfg();
          st.renderScreener();
        }).catch(function () {});
      },
      resetScreeningCfg: function () {
        if (!window.fetch) return;
        var rTok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
        fetch("/api/picks/screening-config/reset", {
          method: "POST",
          credentials: "same-origin",
          headers: rTok ? { Accept: "application/json", "X-CSRF-Token": rTok } : { Accept: "application/json" }
        }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
          if (!d || !d.config) return;
          st.setScreeningCfg(Object.assign({}, st.getScreeningCfg(), d.config));
          syncActivePresetFromCfg();
          st.renderScreener();
        }).catch(function () {});
      },
      runManualScan: function () {
        if (!window.fetch || st.isScanBusy()) return;
        st.setScanBusy(true);
        st.renderScreener();
        var scTok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
        fetch("/api/picks/scan", {
          method: "POST",
          credentials: "same-origin",
          headers: scTok ? { Accept: "application/json", "X-CSRF-Token": scTok } : { Accept: "application/json" }
        }).then(function (r) { return r.ok ? r.json() : null; }).then(function (body) {
          st.setScanBusy(false);
          if (body && body.screening) st.setScreeningCfg(Object.assign({}, st.getScreeningCfg(), body.screening));
          if (body && Array.isArray(body.rows)) {
            var nextM = {};
            var keys = st.METRIC_KEYS || [];
            body.rows.forEach(function (row) {
              if (!row || !row.symbol) return;
              var item = {};
              keys.forEach(function (key) { item[key] = row[key] == null ? null : row[key]; });
              nextM[row.symbol] = item;
            });
            st.setMetrics(nextM);
          }
          var scrState = st.getScrState();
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
          st.renderBody();
          st.renderScreener();
        }).catch(function () {
          st.setScanBusy(false);
          st.renderScreener();
        });
      },
      addCheckedToWatch: function (checked) {
        var syms = Object.keys(checked || {}).filter(function (sym) { return !!checked[sym]; });
        if (typeof st.syncWatchSymbols === "function") {
          st.syncWatchSymbols(syms);
          return;
        }
        var watch = st.getWatch();
        syms.forEach(function (sym) { if (watch.indexOf(sym) < 0) watch.push(sym); });
        st.saveJSON("desk.watch", watch);
      },
      renderScreener: st.renderScreener,
      openListedStock: st.openListedStock
    };
  }

  window.DeskGrid = {
    GRID_PERIODS: (chartCfg() && chartCfg().ALL_PERIODS) || [],
    SCR_SCHEMA: SCR_SCHEMA,
    renderGrid: renderGrid,
    renderScreener: renderScreener,
    bindGridDrag: bindGridDrag,
    bindScreenerEvents: bindScreenerEvents,
    gridSourceName: gridSourceName,
    gridUniverse: gridUniverse,
    gridPageList: gridPageList,
    toCustomGrid: toCustomGrid,
    replaceGridCell: replaceGridCell,
    toggleGridSourceMenu: toggleGridSourceMenu,
    createScreenerCtx: createScreenerCtx
  };
})();
