/* 多图宫格（1/2/4/6/9 联动与拖拽换位）及选股筛选器（#vScreener + DeskTable）（window.DeskGrid）。 */
(function () {
  "use strict";

  // 多图周期条照演示：日 K 起，季 K、年 K 在月 K 后、分钟 K 前。分时和 5 日留在个股页。
  var GRID_PERIODS = [["day", "日 K"], ["week", "周 K"], ["month", "月 K"], ["quarter", "季 K"], ["year", "年 K"], ["1min", "1 分"], ["5min", "5 分"], ["15min", "15 分"], ["30min", "30 分"], ["60min", "1 小时"]];

  var SCR_SCHEMA = {
    columns: [
      { k: "sel", t: "选择", group: "核心行情", l: 1, stk: 1, pin: 1, w: 36 },
      { k: "name", t: "名称", group: "核心行情", l: 1, stk: 2, pin: 1, w: 196 },
      { k: "last", t: "最新价", group: "核心行情", w: 96 },
      { k: "pct", t: "涨跌幅", group: "核心行情", w: 96, absSort: 1 },
      { k: "cap", t: "总市值", group: "估值与股息", w: 112, absSort: 1 },
      { k: "pe", t: "市盈率", group: "估值与股息", w: 92 },
      { k: "pb", t: "市净率", group: "估值与股息", w: 88, defaultHidden: true },
      { k: "dy", t: "股息率", group: "估值与股息", w: 92 },
      { k: "r5", t: "5日涨幅", group: "阶段涨幅", w: 92, absSort: 1, defaultHidden: true },
      { k: "ytd", t: "年初至今", group: "阶段涨幅", w: 96, absSort: 1, defaultHidden: true }
    ],
    presets: [
      { id: "standard", label: "估值筛选", columns: ["sel", "name", "last", "pct", "cap", "pe", "dy"] },
      { id: "full", label: "全量指标", columns: ["sel", "name", "last", "pct", "cap", "pe", "pb", "dy", "r5", "ytd"] }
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

  function renderGrid(ctx) {
    var host = $("grid");
    var view = $("gridview");
    var table = $("desk-tablewrap");
    if (!host || !view) return;
    var gridOn = ctx.getGridOn();
    view.classList.toggle("on", gridOn);
    var gridBtn = $("btn-grid");
    if (gridBtn) gridBtn.classList.toggle("on", gridOn);
    if (table) table.classList.toggle("off", gridOn);
    if (!gridOn) { host.innerHTML = ""; return; }
    var gridLay = ctx.getGridLay();
    var n = [1, 2, 4, 6, 9].indexOf(gridLay) >= 0 ? gridLay : 9;
    var layBtn = $("g-lay");
    if (layBtn) layBtn.textContent = String(n);
    var dims = { 1: [1, 1], 2: [1, 2], 4: [2, 2], 6: [2, 3], 9: [3, 3] }[n];
    host.style.setProperty("--grows", dims[0]);
    host.style.setProperty("--gcols", dims[1]);
    var pageInfo = ctx.gridPageList();
    var list = pageInfo.list;
    var srcBtn = $("g-src");
    var srcName = ctx.gridSourceName();
    if (srcBtn) srcBtn.textContent = srcName === "custom" ? "自定义" : srcName;
    var periods = $("g-periods");
    var gridPeriod = ctx.getGridPeriod();
    if (periods) {
      periods.innerHTML = GRID_PERIODS.map(function (pair) {
        return '<button type="button" class="pd' + (pair[0] === gridPeriod ? " on" : "") + '" data-gp="' + pair[0] + '">' + pair[1] + "</button>";
      }).join("");
    }
    var page = $("g-page");
    var custom = srcName === "custom";
    if (page) page.textContent = (ctx.getGridPage() + 1) + "/" + pageInfo.pages;
    ["g-prev", "g-next", "g-page"].forEach(function (id) { var node = $(id); if (node) node.hidden = custom; });
    var quotes = ctx.quotes || {};
    var selected = ctx.getSelected();
    host.innerHTML = list.map(function (row, index) {
      var q = quotes[row.symbol] || {};
      var tone = ctx.priceTone(q);
      return '<div class="gc' + (row.symbol === selected ? " sel" : "") + '" data-symbol="' + esc(row.symbol) + '" data-i="' + index +
        '"><div class="gh">' + logoHtml(row) + '<b data-pick="' + index + '">' + esc(row.name || row.symbol) + '</b><span class="num ' + tone + '" data-gp>' +
        esc(q.last == null ? "--" : ctx.fmtNum(q.last, 2) + " (" + ctx.fmtPct(q.pct) + ")") + '</span></div><div class="gch" id="gch-' + esc(row.symbol) + '"></div></div>';
    }).join("");
    var listScope = ctx.getListScope();
    if (listScope) list.forEach(function (row) { ctx.loadChart(row.symbol, gridPeriod, $("gch-" + row.symbol), listScope); });
    ctx.saveJSON("desk.view", gridOn ? "grid" : "list");
  }

  function renderScreener(ctx) {
    var host = $("scr");
    if (!host) return;
    var rows = ctx.rows || [];
    var metrics = ctx.metrics || {};
    var quotes = ctx.quotes || {};
    var scrState = ctx.getScrState();
    var sectors = [];
    rows.forEach(function (row) {
      var m = metrics[row.symbol] || {};
      var s = m.sector || m.industry || "";
      if (s && sectors.indexOf(s) < 0) sectors.push(s);
    });
    function blank(value) { return value == null || value === "" || isNaN(Number(value)); }
    function inRange(value, range) {
      if (!range || (range[0] === "" && range[1] === "")) return true;
      if (blank(value)) return true;
      if (range[0] !== "" && range[0] != null && Number(value) < Number(range[0])) return false;
      if (range[1] !== "" && range[1] != null && Number(value) > Number(range[1])) return false;
      return true;
    }
    function match(row, preset) {
      var m = metrics[row.symbol] || {};
      var q = quotes[row.symbol] || {};
      var f = preset || scrState;
      if (f.up && !blank(q.pct) && Number(q.pct) < 1) return false;
      var sector = m.sector || m.industry || "";
      var wanted = f.sectors || [];
      if (wanted.length && sector && wanted.indexOf(sector) < 0) return false;
      var cap = ctx.derived(row, "cap");
      if (!inRange(cap == null ? null : cap / 1e8, f.cap)) return false;
      if (!inRange(m.pe, f.pe)) return false;
      if (!inRange(m.dy, f.dy)) return false;
      return true;
    }
    var scrCols = [
      { k: "sel", t: "", l: 1, stk: 1, pin: 1, sort: function () { return ""; }, csv: function () { return ""; }, html: function (row) { return '<input type="checkbox" data-c="' + esc(row.symbol) + '"' + (host._checked && host._checked[row.symbol] ? " checked" : "") + ">"; } },
      { k: "name", t: "名称", l: 1, stk: 2, pin: 1, sort: function (row) { return row.symbol || ""; }, csv: function (row) { return (row.name || row.symbol) + " " + row.symbol; }, html: function (row) { return '<span data-open="' + esc(row.symbol) + '">' + esc(row.name || row.symbol) + " " + esc(row.symbol) + "</span>"; } },
      { k: "last", t: "最新价", sort: function (row) { var q = quotes[row.symbol] || {}; return q.last == null ? null : Number(q.last); }, csv: function (row) { var q = quotes[row.symbol] || {}; return q.last == null ? "" : ctx.fmtNum(q.last, 2); }, html: function (row) { var q = quotes[row.symbol] || {}; return '<span class="num ' + ctx.priceTone(q) + '">' + esc(q.last == null ? "--" : ctx.fmtNum(q.last, 2)) + "</span>"; } },
      { k: "pct", t: "涨跌幅", absSort: 1, sort: function (row) { var q = quotes[row.symbol] || {}; return q.pct == null ? null : Number(q.pct); }, csv: function (row) { var q = quotes[row.symbol] || {}; return q.pct == null ? "" : ctx.fmtPct(q.pct); }, html: function (row) { var q = quotes[row.symbol] || {}; return '<span class="num ' + ctx.priceTone(q) + '">' + esc(ctx.fmtPct(q.pct)) + "</span>"; } },
      { k: "cap", t: "总市值", absSort: 1, sort: function (row) { return ctx.derived(row, "cap"); }, csv: function (row) { var v = ctx.derived(row, "cap"); return v == null ? "" : ctx.fVol(v); }, html: function (row) { var v = ctx.derived(row, "cap"); return esc(v == null ? "--" : ctx.fVol(v)); } },
      { k: "pe", t: "市盈率", sort: function (row) { var m = metrics[row.symbol] || {}; return m.pe == null ? null : Number(m.pe); }, csv: function (row) { var m = metrics[row.symbol] || {}; return m.pe == null ? "" : ctx.fmtNum(m.pe, 2); }, html: function (row) { var m = metrics[row.symbol] || {}; return esc(m.pe == null ? "--" : ctx.fmtNum(m.pe, 2)); } },
      { k: "pb", t: "市净率", sort: function (row) { var m = metrics[row.symbol] || {}; return m.pb == null ? null : Number(m.pb); }, csv: function (row) { var m = metrics[row.symbol] || {}; return m.pb == null ? "" : ctx.fmtNum(m.pb, 2); }, html: function (row) { var m = metrics[row.symbol] || {}; return esc(m.pb == null ? "--" : ctx.fmtNum(m.pb, 2)); } },
      { k: "dy", t: "股息率", sort: function (row) { var m = metrics[row.symbol] || {}; return m.dy == null ? null : Number(m.dy); }, csv: function (row) { var m = metrics[row.symbol] || {}; return m.dy == null ? "" : ctx.fmtNum(m.dy, 2) + "%"; }, html: function (row) { var m = metrics[row.symbol] || {}; return esc(m.dy == null ? "--" : ctx.fmtNum(m.dy, 2) + "%"); } },
      { k: "r5", t: "5日涨幅", absSort: 1, sort: function (row) { var m = metrics[row.symbol] || {}; return m.r5 == null ? null : Number(m.r5); }, csv: function (row) { var m = metrics[row.symbol] || {}; return m.r5 == null ? "" : ctx.fmtPct(m.r5); }, html: function (row) { var m = metrics[row.symbol] || {}; return esc(ctx.fmtPct(m.r5)); } },
      { k: "ytd", t: "年初至今", absSort: 1, sort: function (row) { var m = metrics[row.symbol] || {}; return m.ytd == null ? null : Number(m.ytd); }, csv: function (row) { var m = metrics[row.symbol] || {}; return m.ytd == null ? "" : ctx.fmtPct(m.ytd); }, html: function (row) { var m = metrics[row.symbol] || {}; return esc(ctx.fmtPct(m.ytd)); } }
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
    var presets = [
      { n: "今日大涨", f: { up: true, sectors: [], cap: ["", ""], pe: ["", ""], dy: ["", ""] } },
      { n: "低估值", f: { pe: ["0", "20"], sectors: [], cap: ["", ""], dy: ["", ""] } },
      { n: "高股息", f: { dy: ["2.5", ""], sectors: [], cap: ["", ""], pe: ["", ""] } },
      { n: "大市值", f: { cap: ["5000", ""], sectors: [], pe: ["", ""], dy: ["", ""] } }
    ];
    var pagerHtml = pages > 1
      ? '<span class="scr-pg"><button type="button" data-scr-pg="-1"' + (scrState.page <= 0 ? " disabled" : "") + '>‹</button><span>' + (scrState.page + 1) + "/" + pages + '</span><button type="button" data-scr-pg="1"' + (scrState.page >= pages - 1 ? " disabled" : "") + ">›</button></span>"
      : "";
    var dtTools = window.DeskTable
      ? '<button type="button" class="btn" data-scr-cols data-dt-cols-btn>列设置</button><button type="button" class="btn" data-scr-csv>导出 CSV</button>'
      : "";
    host.innerHTML = '<div class="scard"><div class="scr-h"><button type="button" class="bk" data-s="back">返回</button><h1>筛选器</h1><button type="button" class="btn" data-s="reset">重置</button><button type="button" class="btn" data-s="save">保存</button></div>' +
      '<div class="presets">' + presets.map(function (item, i) {
        return '<button type="button" class="pc' + (scrState.preset === i ? " on" : "") + '" data-p="' + i + '">' + esc(item.n) + "</button>";
      }).join("") + "</div>" +
      ((scrState.mine || []).map(function (item, i) { return '<button type="button" data-m="' + i + '">' + esc(item.n) + "</button>"; }).join("")) +
      '<div class="seg">' + sectors.map(function (name) {
        var on = (scrState.sectors || []).indexOf(name) >= 0;
        return '<button type="button" data-sec="' + esc(name) + '"' + (on ? ' class="on"' : "") + ">" + esc(name) + "</button>";
      }).join("") + "</div>" +
      '<div class="rng">市值 <input data-r="cap" data-i="0" value="' + esc((scrState.cap || ["", ""])[0]) + '"> ~ <input data-r="cap" data-i="1" value="' + esc((scrState.cap || ["", ""])[1]) + '"> 亿</div>' +
      '<div class="rng">市盈率 <input data-r="pe" data-i="0" value="' + esc((scrState.pe || ["", ""])[0]) + '"> ~ <input data-r="pe" data-i="1" value="' + esc((scrState.pe || ["", ""])[1]) + '"></div>' +
      '<div class="rng">股息率 <input data-r="dy" data-i="0" value="' + esc((scrState.dy || ["", ""])[0]) + '"> ~ <input data-r="dy" data-i="1" value="' + esc((scrState.dy || ["", ""])[1]) + '"> %</div></div>' +
      '<div class="scard"><div class="rhead">符合条件的证券 <b>' + all.length + '</b> <button type="button" class="btn" data-s="add">添加到关注</button>' + dtTools + pagerHtml + '</div><div class="tablewrap"><table class="rt qt" id="scr-tbl"><thead id="scr-th"><tr>' +
      scrVis.map(function (c) {
        var ind = window.DeskTable ? DeskTable.sortIndicator(scrSort, c.k) : "";
        return '<th data-k="' + c.k + '"' + (c.k !== "sel" ? ' data-scr-sort="' + c.k + '"' : "") + (c.l ? ' class="l"' : "") + ">" + esc(c.t + ind) + "</th>";
      }).join("") +
      '</tr></thead><tbody id="scr-tb">' +
      slice.map(function (row) {
        return '<tr data-symbol="' + esc(row.symbol) + '">' + scrVis.map(function (c) {
          return "<td" + (c.l ? ' class="l"' : "") + ">" + c.html(row) + "</td>";
        }).join("") + "</tr>";
      }).join("") + "</tbody></table></div></div>";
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
      var target = el && el.closest ? el.closest("#grid .gc") : null;
      document.querySelectorAll("#grid .gdrop").forEach(function (node) { node.classList.remove("gdrop"); });
      if (target && target !== drag.cell) target.classList.add("gdrop");
      drag.to = target ? Number(target.getAttribute("data-i")) : -1;
    });
    window.addEventListener("pointerup", function () {
      if (drag && drag.ghost) drag.ghost.remove();
      document.querySelectorAll("#grid .gdrag, #grid .gdrop").forEach(function (node) { node.classList.remove("gdrag"); node.classList.remove("gdrop"); });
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
        if (action === "reset") {
          scrState = { preset: null, sectors: [], cap: ["", ""], pe: ["", ""], dy: ["", ""], mine: scrState.mine || [], page: 0 };
          hooks.setScrState(scrState);
        }
        if (action === "save") {
          scrState.mine = scrState.mine || [];
          scrState.mine.push({ n: "我的策略 " + (scrState.mine.length + 1), sectors: (scrState.sectors || []).slice(), cap: (scrState.cap || ["", ""]).slice(), pe: (scrState.pe || ["", ""]).slice(), dy: (scrState.dy || ["", ""]).slice(), up: !!scrState.up });
        }
        if (action === "add") {
          hooks.addCheckedToWatch(scr._checked || {});
          scr._checked = {};
        }
        hooks.saveScrState();
        hooks.renderScreener();
        return;
      }
      var preset = t.closest("[data-p]");
      if (preset && scr._presets) {
        var item = scr._presets[Number(preset.getAttribute("data-p"))];
        scrState.preset = Number(preset.getAttribute("data-p"));
        scrState.sectors = (item.f.sectors || []).slice();
        scrState.cap = (item.f.cap || ["", ""]).slice();
        scrState.pe = (item.f.pe || ["", ""]).slice();
        scrState.dy = (item.f.dy || ["", ""]).slice();
        scrState.up = !!item.f.up;
        scrState.page = 0;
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

  window.DeskGrid = {
    GRID_PERIODS: GRID_PERIODS,
    SCR_SCHEMA: SCR_SCHEMA,
    renderGrid: renderGrid,
    renderScreener: renderScreener,
    bindGridDrag: bindGridDrag,
    bindScreenerEvents: bindScreenerEvents
  };
})();
