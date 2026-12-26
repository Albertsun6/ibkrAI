/* 合天公共 UI 组件库（window.DeskUI，ADR-0019）：统一高密度紧凑顶栏（≤2行）、零常驻帮助、data-tip 悬停提示。 */
(function (root) {
  "use strict";

  function esc(v) {
    if (root && root.DeskCore && typeof root.DeskCore.esc === "function") {
      return root.DeskCore.esc(v);
    }
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function tipAttr(tip) {
    return tip ? ' data-tip="' + esc(tip) + '"' : "";
  }

  function fmtNum(v, signed) {
    var n = Number(v);
    if (v == null || v === "" || !isFinite(n)) return "--";
    if (Math.abs(n) < 0.005) return "0.00";
    var abs = Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    if (n < 0) return "-" + abs;
    return signed ? "+" + abs : abs;
  }

  function fmtQty(v) {
    var n = Number(v);
    if (v == null || v === "" || !isFinite(n)) return "--";
    return Number.isInteger(n) ? n.toLocaleString("en-US") : n.toFixed(4).replace(/\.?0+$/, "");
  }

  function pnlCls(v) {
    var n = Number(v);
    if (v == null || v === "" || !isFinite(n) || Math.abs(n) < 0.005) return "dui-muted";
    return n > 0 ? "dui-up" : "dui-down";
  }

  function computeDatePreset(preset, cutoffIso) {
    var cut = String(cutoffIso || "").slice(0, 10);
    if (!cut || cut.length !== 10) return { start: "", end: "" };
    if (preset === "today") return { start: cut, end: cut };
    if (preset === "month") return { start: cut.slice(0, 8) + "01", end: cut };
    if (preset === "quarter") {
      var y = cut.slice(0, 4);
      var m = Number(cut.slice(5, 7)) || 1;
      var qm = Math.floor((m - 1) / 3) * 3 + 1;
      return { start: y + "-" + (qm < 10 ? "0" : "") + qm + "-01", end: cut };
    }
    return { start: "", end: "" };
  }

  var SESSION_TIPS = {
    all: "美东全天 23×5",
    pre: "美东 04:00–09:30",
    open_1h: "美东 09:30–10:30",
    midday: "美东 10:30–15:00",
    power_hour: "美东 15:00–16:00",
    after: "美东 16:00–20:00",
    overnight: "美东 20:00–04:00",
    custom: "美东自选钟点范围"
  };

  function topPanel(rows) {
    var list = (Array.isArray(rows) ? rows : []).filter(Boolean).slice(0, 2);
    return '<div class="dui-top">' +
      list.map(function (r) { return '<div class="dui-top-row">' + r + "</div>"; }).join("") +
    "</div>";
  }

  function inlineStats(items) {
    return '<div class="dui-stats">' +
      (items || []).map(function (it) {
        var badge = it.badge ? ('<span class="dui-stat-badge">' + esc(it.badge) + "</span>") : "";
        return '<span class="dui-stat"' + tipAttr(it.tip) + ">" +
          '<span class="dui-stat-lbl">' + esc(it.label) + "</span>" +
          '<span class="dui-stat-val ' + esc(it.cls || "") + '">' + esc(it.value) + "</span>" +
          badge +
        "</span>";
      }).join("") +
    "</div>";
  }

  function segmented(opts) {
    var o = opts || {};
    return '<div class="dui-seg"' + tipAttr(o.tip) + ">" +
      (o.items || []).map(function (it) {
        var on = String(o.value) === String(it.id);
        return '<button type="button" ' + o.attr + '="' + esc(it.id) + '" class="' + (on ? "is-on" : "") + '"' + tipAttr(it.tip) + ">" + esc(it.label) + "</button>";
      }).join("") +
    "</div>";
  }

  function dateQuick(opts) {
    var o = opts || {};
    var items = [
      { id: "today", label: "当天", tip: "美东当前交易日" },
      { id: "month", label: "本月", tip: "美东本月 1 日至今" },
      { id: "quarter", label: "本季度", tip: "美东本季首日至今" },
      { id: "all", label: "全部", tip: "全部历史" },
      { id: "custom", label: "自定义", tip: "自选美东起止日期" }
    ];
    var html = segmented({ attr: o.presetAttr, value: o.preset, items: items });
    if (o.preset !== "custom") return html;
    return html +
      '<span class="dui-range-inline">' +
        '<input type="date" id="' + esc(o.startId) + '" class="dui-inp dui-inp-date" value="' + esc(o.start || "") + '">' +
        '<span class="dui-muted">-</span>' +
        '<input type="date" id="' + esc(o.endId) + '" class="dui-inp dui-inp-date" value="' + esc(o.end || "") + '">' +
      "</span>";
  }

  function select(opts) {
    var o = opts || {};
    var attrs = o.id ? (' id="' + esc(o.id) + '"') : "";
    if (o.dataAttr) attrs += " " + o.dataAttr;
    return '<select' + attrs + ' class="dui-sel ' + esc(o.cls || "") + '"' + tipAttr(o.tip) + ">" +
      (o.options || []).map(function (opt) {
        var sel = String(o.value) === String(opt.id) ? " selected" : "";
        return '<option value="' + esc(opt.id) + '"' + sel + ">" + esc(opt.label) + "</option>";
      }).join("") +
    "</select>";
  }

  function sessionPicker(opts) {
    var o = opts || {};
    var cur = o.value || "all";
    var html = select({
      id: o.selectId,
      dataAttr: o.dataAttr,
      value: cur,
      tip: o.tip || SESSION_TIPS[cur] || "美东时段",
      options: [
        { id: "all", label: "全部时段" },
        { id: "pre", label: "盘前" },
        { id: "open_1h", label: "开盘" },
        { id: "midday", label: "盘中" },
        { id: "power_hour", label: "尾盘" },
        { id: "after", label: "盘后" },
        { id: "overnight", label: "夜盘" },
        { id: "custom", label: "自定义钟点" }
      ]
    });
    if (cur !== "custom") return html;
    return html +
      '<span class="dui-range-inline"' + tipAttr("美东钟点范围") + ">" +
        '<input type="time" id="' + esc(o.fromId) + '" class="dui-inp dui-inp-time" value="' + esc(o.from || "") + '">' +
        '<span class="dui-muted">-</span>' +
        '<input type="time" id="' + esc(o.toId) + '" class="dui-inp dui-inp-time" value="' + esc(o.to || "") + '">' +
      "</span>";
  }

  function input(opts) {
    var o = opts || {};
    var attrs = o.id ? (' id="' + esc(o.id) + '"') : "";
    if (o.dataAttr) attrs += " " + o.dataAttr;
    if (o.step) attrs += ' step="' + esc(o.step) + '"';
    return '<input type="' + esc(o.type || "text") + '"' + attrs +
      ' class="dui-inp ' + esc(o.cls || "") + '"' +
      ' placeholder="' + esc(o.placeholder || "") + '"' +
      ' value="' + esc(o.value == null ? "" : o.value) + '"' +
      tipAttr(o.tip) + ">";
  }

  function button(opts) {
    var o = opts || {};
    var cls = "dui-btn" + (o.primary ? " is-primary" : "") + (o.cls ? " " + o.cls : "");
    var attrs = o.id ? (' id="' + esc(o.id) + '"') : "";
    if (o.attr) attrs += " " + o.attr;
    if (o.href) {
      return '<a href="' + esc(o.href) + '" download class="' + esc(cls) + '"' + attrs + tipAttr(o.tip) + ">" + esc(o.label) + "</a>";
    }
    return '<button type="button" class="' + esc(cls) + '"' + attrs + tipAttr(o.tip) + ">" + esc(o.label) + "</button>";
  }

  function expandableTable(opts) {
    var o = opts || {};
    var cols = o.columns || [];
    var rows = o.rows || [];
    var head = "<thead><tr>" +
      cols.map(function (c) {
        return '<th class="' + (c.align === "right" ? "num" : "") + '"' + tipAttr(c.tip) + ">" + esc(c.label) + "</th>";
      }).join("") +
    "</tr></thead>";

    var body = rows.length ? rows.map(function (r) {
      var rCls = r.rowCls ? (' class="' + esc(r.rowCls) + '"') : "";
      var rAttr = r.rowAttr ? (" " + r.rowAttr) : "";
      var parentHtml = "<tr" + rCls + rAttr + tipAttr(r.tip) + ">" +
        (r.cells || []).map(function (cell, idx) {
          var cCls = [(cols[idx] && cols[idx].align === "right") ? "num" : "", cell.cls || ""].filter(Boolean).join(" ");
          return "<td" + (cCls ? ' class="' + esc(cCls) + '"' : "") + tipAttr(cell.tip) + ">" + cell.html + "</td>";
        }).join("") +
      "</tr>";
      var children = (r.children && r.children.length) ? r.children.map(function (ch) {
        return '<tr class="dui-subrow">' +
          (ch.cells || []).map(function (cell, idx) {
            var cCls = [(cols[idx] && cols[idx].align === "right") ? "num" : "", cell.cls || ""].filter(Boolean).join(" ");
            return "<td" + (cCls ? ' class="' + esc(cCls) + '"' : "") + tipAttr(cell.tip) + ">" + cell.html + "</td>";
          }).join("") +
        "</tr>";
      }).join("") : "";
      return parentHtml + children;
    }).join("") : '<tr><td colspan="' + Math.max(1, cols.length) + '" class="dui-empty">' + esc(o.emptyText || "暂无数据") + "</td></tr>";

    return '<div class="dui-tablewrap"><table class="dui-tbl">' + head + "<tbody>" + body + "</tbody></table></div>";
  }

  function barList(opts) {
    var items = (opts && opts.items) || [];
    var maxAbs = Math.max.apply(null, [1].concat(items.map(function (x) { return Math.abs(Number(x.value || 0)); })));
    return '<div class="dui-bars">' +
      items.map(function (it) {
        var val = Number(it.value || 0);
        var wPct = Math.max(4, Math.round(Math.abs(val) / maxAbs * 100));
        var barHtml = (it.count || 0) > 0
          ? '<div class="dui-bar-fill ' + (val >= 0 ? "is-up" : "is-down") + '" style="width:' + wPct + '%"></div>'
          : '<span class="dui-muted">--</span>';
        return '<div class="dui-bar-row"' + tipAttr(it.tip) + ">" +
          '<button type="button" class="dui-bar-lbl" ' + (it.leftAttr || "") + ">" + esc(it.label) + "</button>" +
          '<div class="dui-bar-track">' + barHtml + "</div>" +
          '<div class="dui-bar-metrics">' + (it.metricsHtml || "") + "</div>" +
          '<div class="dui-bar-act">' + (it.rightHtml || "") + "</div>" +
        "</div>";
      }).join("") +
    "</div>";
  }

  function errorBlock(opts) {
    var o = opts || {};
    var btn = o.retryAttr ? button({ label: o.retryLabel || "重试", attr: o.retryAttr }) : "";
    return '<div class="dui-error" role="alert"><span>' + esc(o.message || "加载失败") + "</span>" + btn + "</div>";
  }

  function ownerInlineSelect(opts) {
    var o = opts || {};
    var people = o.people || [];
    var isConflict = !!o.conflict;
    var curId = isConflict ? "" : String(o.value || "");
    var active = people.filter(function (p) { return p && (p.active !== false || p.id === curId); });
    if (curId && !active.some(function (p) { return p.id === curId; })) {
      active.push({ id: curId, name: o.fallbackName || curId, active: false });
    }
    var options = (isConflict ? [{ id: "", label: "待确认" }] : []).concat(
      active.map(function (p) {
        return { id: p.id, label: (p.name || p.id) + (p.active === false ? " (停用)" : "") };
      })
    );
    var badge = isConflict ? ('<span class="dui-badge is-warn"' + tipAttr(o.conflictTip || "同单历史拆单存在冲突归属，请手动确认整单归属") + '>待确认</span> ') : "";
    return badge + select({
      dataAttr: (o.dataAttr || "") + ' data-dui-stop="1"',
      cls: "dui-inline-sel" + (o.cls ? (" " + o.cls) : ""),
      value: curId,
      tip: isConflict ? (o.conflictTip || "同单历史拆单存在冲突归属，请手动确认整单归属") : (o.tip || "直接切换归属"),
      options: options
    });
  }

  function renderDeskTableBlock(opts) {
    var o = opts || {};
    var DT = root.DeskTable;
    var schema = o.schema || { columns: [] };
    var rows = o.rows || [];
    var st = (DT && typeof DT.getState === "function")
      ? DT.getState(o.pageId, schema)
      : { order: (schema.columns || []).map(function (c) { return c.k; }), hidden: [], widths: {} };
    var cols = (DT && typeof DT.visibleColumns === "function")
      ? DT.visibleColumns(schema.columns || [], st)
      : (schema.columns || []);
    var sorted = (DT && typeof DT.sortRows === "function" && o.sort && o.sort.key && o.sort.dir)
      ? DT.sortRows(rows, (schema.columns || []).find(function (c) { return c.k === o.sort.key; }), o.sort, o.tieKey)
      : rows;
    var tableElStyle = { width: "" };
    var headHtml = (DT && typeof DT.renderHeaderHtml === "function")
      ? DT.renderHeaderHtml(cols, st, o.sort || { key: "", dir: 0, mode: "val" }, { tableEl: tableElStyle, rightCol: null })
      : ("<tr>" + cols.map(function (col) {
          var cls = col.chk ? "chk" : (col.l ? "l" : "");
          return '<th data-k="' + esc(col.k) + '"' + (cls ? ' class="' + cls + '"' : "") + ">" + esc(col.t || "") + '<span class="rz"></span></th>';
        }).join("") + "</tr>");
    if (o.chkAllHtml) {
      headHtml = headHtml.replace(/(<th data-k="chk"[^>]*>)([\s\S]*?)(<\/th>)/, "$1" + o.chkAllHtml + "$3");
    }
    var bodyHtml = sorted.length ? sorted.map(function (row, idx) {
      var rAttr = typeof o.rowAttr === "function" ? (o.rowAttr(row, idx) || "") : "";
      var cellsHtml = cols.map(function (col) {
        var w = (DT && typeof DT.colWidth === "function") ? DT.colWidth(col, st) : (col.w || 100);
        var style = "width:" + w + "px;min-width:" + w + "px";
        var cell = typeof o.renderCell === "function" ? o.renderCell(row, col) : null;
        var cls = [col.chk ? "chk" : (col.l ? "l" : "num"), cell && cell.cls ? cell.cls : ""].filter(Boolean).join(" ");
        var inner = cell && typeof cell === "object" ? (cell.html != null ? cell.html : "") : (cell != null ? String(cell) : "");
        var ctip = cell && cell.tip ? tipAttr(cell.tip) : "";
        return '<td data-k="' + esc(col.k) + '" class="' + esc(cls) + '" style="' + style + '"' + ctip + ">" + inner + "</td>";
      }).join("");
      return "<tr " + rAttr + ">" + cellsHtml + "</tr>";
    }).join("") : '<tr><td colspan="' + Math.max(1, cols.length) + '" class="dui-empty">' + esc(o.emptyText || "暂无数据") + "</td></tr>";

    var wAttr = tableElStyle.width ? (' style="min-width:' + esc(tableElStyle.width) + '"') : "";
    return '<div class="dui-tablewrap"><table class="qt dui-dt"' + (o.tableId ? (' id="' + esc(o.tableId) + '"') : "") + wAttr + ">" +
      '<thead' + (o.theadId ? (' id="' + esc(o.theadId) + '"') : "") + ">" + headHtml + "</thead>" +
      "<tbody>" + bodyHtml + "</tbody></table></div>";
  }

  function symbolPnlChart(opts) {
    var o = opts || {};
    var rows = o.rows || [];
    var mode = o.mode === "realized" ? "realized" : "total";
    var key = mode === "realized" ? "net_pnl_usd" : "total_pnl_usd";
    var valOf = function (r) {
      if (mode === "realized") return Number(r.net_pnl_usd || 0);
      return Number(r.total_pnl_usd != null ? r.total_pnl_usd : (Number(r.net_pnl_usd || 0) + Number(r.unrealized_pnl_usd || 0)));
    };
    var winners = rows.filter(function (r) { return valOf(r) > 0.004; }).sort(function (a, b) { return valOf(b) - valOf(a); }).slice(0, 8);
    var losers = rows.filter(function (r) { return valOf(r) < -0.004; }).sort(function (a, b) { return valOf(a) - valOf(b); }).slice(0, 8);
    var maxAbs = Math.max.apply(null, [1].concat(winners.concat(losers).map(function (r) { return Math.abs(valOf(r)); })));

    function itemHtml(r, isUp) {
      var val = valOf(r);
      var pct = Math.max(5, Math.round(Math.abs(val) / maxAbs * 100));
      var wr = r.win_rate_pct == null ? "--" : (Number(r.win_rate_pct).toFixed(1) + "%");
      var tip = (r.symbol || "") + (r.name_zh ? " " + r.name_zh : "") +
        " · 胜率 " + wr + " · " + (r.closed_count || r.trade_count || 0) + "笔" +
        (r.owners_summary ? (" · " + r.owners_summary) : "");
      return '<button type="button" class="dui-sym-bar-row" data-lg-sym-drill="' + esc(r.symbol || "") + '" data-tip="' + esc(tip) + '">' +
        '<span class="dui-sym-main">' + esc(r.symbol || "") + "</span>" +
        '<span class="dui-sym-track"><span class="' + (isUp ? "dui-sym-fill-up" : "dui-sym-fill-dn") + '" style="width:' + pct + '%"></span></span>' +
        '<span class="dui-sym-amt ' + (isUp ? "dui-up" : "dui-down") + '">' + fmtNum(val, true) + "</span>" +
      "</button>";
    }

    var toggleHtml = segmented({
      attr: o.modeAttr || "data-lg-sym-mode",
      value: mode,
      tip: "切换排行口径",
      items: [
        { id: "total", label: "含未实现总盈亏" },
        { id: "realized", label: "仅已实现" }
      ]
    });

    return '<div class="dui-sym-chart" data-sym-key="' + esc(key) + '">' +
      '<div class="dui-sym-chart-head">' +
        '<span class="dui-sym-chart-title">按个股盈亏排行</span>' +
        toggleHtml +
      "</div>" +
      '<div class="dui-sym-grid">' +
        '<div class="dui-sym-col"><div class="dui-sym-col-hd"><span>盈利排行</span><span class="dui-up">' + winners.length + "</span></div>" +
          (winners.length ? winners.map(function (r) { return itemHtml(r, true); }).join("") : '<div class="dui-muted">暂无盈利标的</div>') +
        "</div>" +
        '<div class="dui-sym-col"><div class="dui-sym-col-hd"><span>亏损排行</span><span class="dui-down">' + losers.length + "</span></div>" +
          (losers.length ? losers.map(function (r) { return itemHtml(r, false); }).join("") : '<div class="dui-muted">暂无亏损标的</div>') +
        "</div>" +
      "</div>" +
    "</div>";
  }

  function modal(opts) {
    var o = opts || {};
    var maskAttr = o.maskAttr || 'data-dui-mask="1"';
    var closeAttr = o.closeAttr || 'data-dui-close="1"';
    var footHtml = o.footerHtml ? ('<div class="dui-modal-foot">' + o.footerHtml + "</div>") : "";
    return '<div class="dui-modal-mask" ' + maskAttr + ">" +
      '<div class="dui-modal-card' + (o.wide ? " is-wide" : "") + '" role="dialog" aria-modal="true">' +
        '<div class="dui-modal-head">' +
          '<strong class="dui-modal-title">' + esc(o.title || "") + "</strong>" +
          '<button type="button" class="dui-chip-x" ' + closeAttr + ' aria-label="关闭">×</button>' +
        "</div>" +
        '<div class="dui-modal-body">' + (o.bodyHtml || "") + "</div>" +
        footHtml +
      "</div>" +
    "</div>";
  }

  root.DeskUI = {
    esc: esc,
    fmtNum: fmtNum,
    fmtQty: fmtQty,
    pnlCls: pnlCls,
    computeDatePreset: computeDatePreset,
    SESSION_TIPS: SESSION_TIPS,
    topPanel: topPanel,
    inlineStats: inlineStats,
    segmented: segmented,
    dateQuick: dateQuick,
    sessionPicker: sessionPicker,
    select: select,
    input: input,
    button: button,
    expandableTable: expandableTable,
    barList: barList,
    errorBlock: errorBlock,
    modal: modal,
    ownerInlineSelect: ownerInlineSelect,
    renderDeskTableBlock: renderDeskTableBlock,
    symbolPnlChart: symbolPnlChart
  };
})(typeof window !== "undefined" ? window : globalThis);
