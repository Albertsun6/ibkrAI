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
        var badge = it.badge != null && it.badge !== "" ? ('<span class="dui-stat-badge">' + esc(it.badge) + "</span>") : "";
        return '<span class="dui-stat"' + tipAttr(it.tip) + ">" +
          '<span class="dui-stat-lbl">' + esc(it.label) + "</span>" +
          '<span class="dui-stat-val ' + esc(it.cls || "") + '">' + esc(it.value == null || it.value === "" ? "--" : it.value) + "</span>" +
          badge +
        "</span>";
      }).join("") +
    "</div>";
  }

  /* 收起 / 展开。up：内容在按钮上方展开（页面最底下那条） */
  function foldButton(open, attr, up, controls) {
    var link = controls ? ' aria-controls="' + esc(controls) + '"' : "";
    return '<button type="button" class="dui-fold" ' + (attr || "") + link + ' aria-expanded="' + !!open + '" data-ai-exempt="pure-visual">' + (open ? "收起 " : "展开 ") + (open === !up ? "▴" : "▾") + "</button>";
  }

  // 单选兼容原来的 value。多选传 values，空集合代表全部。页签由页面维护激活内容。
  function segmented(opts) {
    var o = opts || {}, items = o.items || [], tabs = o.mode === "tabs", multi = o.mode === "multi";
    var selected = items.findIndex(function (it) { return !it.disabled && String(o.value) === String(it.id); });
    if (tabs && selected < 0) selected = items.findIndex(function (it) { return !it.disabled; });
    var values = multi && Array.isArray(o.values) ? o.values.map(String) : [];
    var group = tabs ? ' role="tablist"' : (o.label ? ' role="group"' : "");
    return '<div class="dui-seg"' + group + labelAttr(o.label) + tipAttr(o.tip) + ">" +
      items.map(function (it, index) {
        var all = String(it.id) === (o.allId == null ? "all" : String(o.allId));
        var on = multi ? (all ? !values.length : values.indexOf(String(it.id)) >= 0) : index === selected;
        var attr = ' aria-pressed="' + on + '"';
        if (tabs) {
          attr = ' role="tab" aria-selected="' + on + '" tabindex="' + (on ? 0 : -1) + '"';
          if (it.tabId) attr += ' id="' + esc(it.tabId) + '"';
          if (it.panelId) attr += ' aria-controls="' + esc(it.panelId) + '"';
        }
        var count = it.count == null ? "" : '<span class="dui-seg-count">' + esc(it.count) + "</span>";
        return '<button type="button" ' + (o.attr || "data-dui-choice") + '="' + esc(it.id) + '" class="' +
          (on ? "is-on" : "") + '"' + tipAttr(it.tip) + attr + (it.disabled ? " disabled" : "") +
          ">" + esc(it.label) + count + "</button>";
      }).join("") + "</div>";
  }

  function toggleFilter(values, id, allId) {
    var key = String(id), all = allId == null ? "all" : String(allId);
    if (key === all) return [];
    var set = new Set((values || []).map(String));
    set.delete(all);
    if (set.has(key)) set.delete(key);
    else set.add(key);
    return Array.from(set);
  }

  // 委托到稳定容器，重画页签时无需重复绑定。左右键只移焦，回车/空格沿用原生按钮。
  var tabBindings = new WeakMap();
  function bindTabs(host) {
    if (tabBindings.has(host)) return tabBindings.get(host);
    function move(ev) {
      if (ev.defaultPrevented || ev.isComposing || ev.altKey || ev.ctrlKey || ev.metaKey || ev.shiftKey) return;
      if (["ArrowLeft", "ArrowRight", "Home", "End"].indexOf(ev.key) < 0) return;
      var btn = ev.target.closest && ev.target.closest('button[role="tab"]');
      var group = btn && btn.parentElement;
      if (!group || !group.matches('.dui-seg[role="tablist"]')) return;
      var list = Array.prototype.filter.call(group.children, function (el) {
        return el.matches('button[role="tab"]') && !el.disabled && !el.hidden && el.getAttribute("aria-disabled") !== "true";
      });
      var index = list.indexOf(btn);
      if (index < 0) return;
      var next = ev.key === "Home" ? 0 : ev.key === "End" ? list.length - 1 :
        (index + (ev.key === "ArrowRight" ? 1 : -1) + list.length) % list.length;
      ev.preventDefault();
      list.forEach(function (el, i) { el.tabIndex = next === i ? 0 : -1; });
      list[next].focus();
    }
    function reset(ev) {
      var group = ev.target.closest && ev.target.closest('.dui-seg[role="tablist"]');
      if (!group || group.contains(ev.relatedTarget)) return;
      Array.prototype.forEach.call(group.children, function (el) {
        if (el.matches('button[role="tab"]')) el.tabIndex = el.getAttribute("aria-selected") === "true" ? 0 : -1;
      });
    }
    function dispose() {
      if (tabBindings.get(host) !== dispose) return;
      host.removeEventListener("keydown", move);
      host.removeEventListener("focusout", reset);
      tabBindings.delete(host);
    }
    tabBindings.set(host, dispose);
    host.addEventListener("keydown", move);
    host.addEventListener("focusout", reset);
    return dispose;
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

  function labelAttr(label) {
    return label ? ' aria-label="' + esc(label) + '"' : "";
  }

  // 计数只表达已载入的范围。总数未知时不编造分母。
  function resultCount(matched, loaded) {
    if (!Number.isSafeInteger(matched) || matched < 0) return "--";
    if (loaded == null || loaded === matched) return String(matched);
    if (!Number.isSafeInteger(loaded) || loaded < matched) return "--";
    return matched + " / " + loaded;
  }

  function searchBox(opts) {
    var o = opts || {};
    return input({
      id: o.id, type: "search", value: o.value, dataAttr: o.dataAttr, disabled: o.disabled,
      ariaLabel: o.ariaLabel || "搜索", tip: o.tip, placeholder: o.placeholder || "搜索",
      cls: "dui-inp-find" + (o.cls ? " " + o.cls : "")
    });
  }

  function select(opts) {
    var o = opts || {};
    var attrs = o.id ? (' id="' + esc(o.id) + '"') : "";
    if (o.dataAttr) attrs += " " + o.dataAttr;
    attrs += labelAttr(o.ariaLabel) + (o.disabled ? " disabled" : "");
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
    attrs += labelAttr(o.ariaLabel) + (o.disabled ? " disabled" : "");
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
    attrs += labelAttr(o.ariaLabel) + (o.disabled ? " disabled" : "");
    if (o.href && !o.disabled) {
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

  // 使用单一的加载、空数据、筛选为空、读取失败、延迟或断线状态。由页面绑定重试与清空。
  function stateBlock(opts) {
    var o = opts || {}, kind = o.kind;
    var labels = { loading: "加载中", empty: "暂无数据", noMatch: "无匹配", stale: "数据延迟", offline: "已断开" };
    if (kind === "error") return errorBlock(o);
    if (!Object.prototype.hasOwnProperty.call(labels, kind)) kind = "empty";
    var stale = kind === "stale" || kind === "offline";
    var suffix = stale && o.asOf ? " · " + esc(o.asOf) : "";
    var action = kind === "noMatch" && o.clearAttr ? button({ label: "清空筛选", attr: o.clearAttr }) : "";
    return '<div class="dui-state is-' + (stale ? "stale" : kind) + '" role="status">' +
      "<span>" + esc(o.message || labels[kind]) + suffix + "</span>" + action + "</div>";
  }

  function ownersOn() { return !root.featureOn || root.featureOn("owners"); }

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

  /* 第一行：页名、条数 … 设置值、按钮；第二行：筛选 … 搜索、列。哪页用不到就空着，位置不变。 */
  // 浏览器可能只滚到日期输入框里当前那一段，键盘切入时让整个控件可见。
  if (root.document && root.document.addEventListener) {
    root.document.addEventListener("focusin", function (ev) {
      var el = ev.target, bar = el.closest && el.closest(".dui-list-filters");
      if (!bar || bar.scrollWidth <= bar.clientWidth) return;
      var rect = el.getBoundingClientRect(), bounds = bar.getBoundingClientRect();
      if (rect.left < bounds.left) bar.scrollLeft -= Math.ceil(bounds.left - rect.left);
      else if (rect.right > bounds.right) bar.scrollLeft += Math.ceil(rect.right - bounds.right);
    });
  }

  function pageHead(opts) {
    var o = opts || {};
    var filters = o.filtersHtml || "";
    if (o.list && filters) filters = '<div class="dui-list-filters">' + filters + '</div>';
    return topPanel([
      '<h1 class="dui-page-title">' + esc(o.title) + "</h1>" +
        (o.count == null ? "" : '<span class="dui-muted" data-tip="' + esc(o.countTip || "总条数") + '"' + (o.countAttr ? " " + o.countAttr : "") + ">" + esc(o.count) + "</span>") +
        '<div class="dui-spacer">' + (o.metaHtml || "") + (o.actionsHtml || "") + "</div>",
      filters + '<div class="dui-spacer">' + (o.toolsHtml || "") + "</div>"
    ]);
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
      var left = 0;
      var rAttr = typeof o.rowAttr === "function" ? (o.rowAttr(row, idx) || "") : "";
      var cellsHtml = cols.map(function (col) {
        var w = (DT && typeof DT.colWidth === "function") ? DT.colWidth(col, st) : (col.w || 100);
        var style = "width:" + w + "px;min-width:" + w + "px";
        if (col.stk) { style += ";left:" + left + "px"; left += w; }
        var cell = col.k === "no" ? { html: esc(row.no || "") } : (typeof o.renderCell === "function" ? o.renderCell(row, col) : null);
        var cls = [col.chk ? "chk" : (col.l ? "l" : "num"), col.stk ? "stk" : "", cell && cell.cls ? cell.cls : ""].filter(Boolean).join(" ");
        var inner = cell && typeof cell === "object" ? (cell.html != null ? cell.html : "") : (cell != null ? String(cell) : "");
        var ctip = cell && cell.tip ? tipAttr(cell.tip) : "";
        return '<td data-k="' + esc(col.k) + '" class="' + esc(cls) + '" style="' + style + '"' + ctip + ">" + inner + "</td>";
      }).join("");
      return "<tr " + rAttr + ">" + cellsHtml + "</tr>";
    }).join("") : '<tr><td colspan="' + Math.max(1, cols.length) + '" class="dui-empty">' + esc(o.emptyText || "暂无数据") + "</td></tr>";

    var footHtml = "";
    if (typeof o.renderFootCell === "function" && sorted.length) {
      var footLeft = 0;
      footHtml = "<tfoot><tr>" + cols.map(function (col) {
        var w = (DT && typeof DT.colWidth === "function") ? DT.colWidth(col, st) : (col.w || 100);
        var style = "width:" + w + "px;min-width:" + w + "px";
        if (col.stk) { style += ";left:" + footLeft + "px"; footLeft += w; }
        var cell = o.renderFootCell(col);
        var cls = [col.chk ? "chk" : (col.l ? "l" : "num"), col.stk ? "stk" : "", cell && cell.cls ? cell.cls : ""].filter(Boolean).join(" ");
        var inner = cell && typeof cell === "object" ? (cell.html != null ? cell.html : "") : (cell != null ? String(cell) : "");
        return '<td data-k="' + esc(col.k) + '" class="' + esc(cls) + '" style="' + style + '">' + inner + "</td>";
      }).join("") + "</tr></tfoot>";
    }

    var wAttr = tableElStyle.width ? (' style="' + (tableElStyle.minWidth === "0" ? "width:" + esc(tableElStyle.width) + ";" : "") + "min-width:" + esc(tableElStyle.width) + '"') : "";
    return '<div class="dui-tablewrap"><table class="qt dui-dt' + (o.cls ? " " + esc(o.cls) : "") + '"' + (o.tableId ? (' id="' + esc(o.tableId) + '"') : "") + wAttr + ">" +
      '<thead' + (o.theadId ? (' id="' + esc(o.theadId) + '"') : "") + ">" + headHtml + "</thead>" +
      "<tbody>" + bodyHtml + "</tbody>" + footHtml + "</table></div>";
  }

  function dailyPnlChart(opts) {
    var o = opts || {};
    var rows = (o.rows || []).slice().sort(function (a, b) {
      return String(a.trade_date || "").localeCompare(String(b.trade_date || ""));
    });
    var small = !!o.small;  // 概览里的小图：和饼图一样高，只画柱子
    var mode = o.mode === "daily" || o.mode === "net" ? o.mode : "cum";
    var title = mode === "net" ? "每日总盈亏" : mode === "daily" ? "单日已实现盈亏分布" : "累计已实现盈亏走势";
    var rangeTxt = rows.length
      ? (esc(rows[0].trade_date || "") + " ～ " + esc(rows[rows.length - 1].trade_date || "") + " · " + rows.length + " 日")
      : "暂无活跃日";
    var toggleHtml = segmented({
      attr: o.modeAttr || "data-lg-daily-mode",
      value: mode,
      tip: "切换走势图口径",
      items: [
        { id: "cum", label: "累计盈亏" },
        { id: "daily", label: "单日盈亏" },
        { id: "net", label: "总盈亏", tip: "含未实现，按每天净值变化算，已扣掉出入金" }
      ]
    });

    var chartBody = "";
    if (!rows.length) {
      chartBody = '<div class="dui-empty">暂无按日统计数据</div>';
    } else {
      var few = small && rows.length <= 7;
      var W = small ? 480 : 1220, H = small ? 108 : 136, PL = small ? 0 : 62, PR = small ? 0 : 18, PT = small ? 16 : 14, PB = small ? 36 : 24;
      var vals = rows.map(function (r) { return Number(mode === "cum" ? (r.cum_net_pnl_usd || 0) : (r.net_pnl_usd || 0)); });
      var minV = Math.min.apply(null, [0].concat(vals));
      var maxV = Math.max.apply(null, [0].concat(vals));
      var span = maxV - minV;
      if (span < 1e-6) { maxV = 1; minV = -1; span = 2; }
      var yOf = function (v) { return PT + ((maxV - v) / span) * (H - PT - PB); };
      var y0 = yOf(0);
      var stepX = (W - PL - PR) / Math.max(1, rows.length);
      var parts = ['<svg viewBox="0 0 ' + W + " " + H + '" class="' + (small ? "dui-daily-small num" : "dui-daily-svg") + '" data-daily-mode="' + esc(mode) + '">'];
      parts.push('<line x1="' + PL + '" y1="' + y0.toFixed(1) + '" x2="' + (W - PR) + '" y2="' + y0.toFixed(1) + '" stroke="var(--c-line)" stroke-dasharray="3,3" />');
      var yTicks = [];
      if (maxV > 0.004) yTicks.push({ v: maxV, lbl: fmtNum(maxV, true) });
      yTicks.push({ v: 0, lbl: "0" });
      if (minV < -0.004) yTicks.push({ v: minV, lbl: fmtNum(minV, true) });
      if (small) yTicks = [];
      yTicks.forEach(function (tk) {
        var ty = Math.max(PT + 8, Math.min(H - PB, yOf(tk.v) + 4));
        parts.push('<text x="' + (PL - 6) + '" y="' + ty.toFixed(1) + '" text-anchor="end" fill="var(--c-text-2)" font-size="11">' + esc(tk.lbl) + "</text>");
      });

      if (mode === "cum") {
        var pts = rows.map(function (r, i) {
          return (PL + (i + 0.5) * stepX).toFixed(1) + "," + yOf(Number(r.cum_net_pnl_usd || 0)).toFixed(1);
        }).join(" ");
        var area = (PL + 0.5 * stepX).toFixed(1) + "," + y0.toFixed(1) + " " + pts + " " + (PL + (rows.length - 0.5) * stepX).toFixed(1) + "," + y0.toFixed(1);
        parts.push('<polygon points="' + area + '" fill="var(--c-up)" fill-opacity="0.12" />');
        parts.push('<polyline points="' + pts + '" fill="none" stroke="var(--c-up)" stroke-width="2" />');
        rows.forEach(function (r, i) {
          var cx = PL + (i + 0.5) * stepX;
          var cy = yOf(Number(r.cum_net_pnl_usd || 0));
          var col = Number(r.cum_net_pnl_usd || 0) >= 0 ? "var(--c-up)" : "var(--c-down)";
          var tip = (r.trade_date || "") + " · 当日 " + fmtNum(r.net_pnl_usd || 0, true) + " · 累计 " + fmtNum(r.cum_net_pnl_usd || 0, true) + " · 点击下钻";
          parts.push('<circle cx="' + cx.toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="3.5" fill="' + col + '" style="cursor:pointer" data-lg-day-drill="' + esc(r.trade_date || "") + '" data-closed="' + String(Number(r.closed_count || 0)) + '" data-tip="' + esc(tip) + '" />');
        });
      } else {
        var bw = small ? Math.min(38, stepX * 0.66) : Math.min(28, Math.max(rows.length > 100 ? 1 : 8, stepX * 0.58));
        rows.forEach(function (r, i) {
          var cx = PL + (i + 0.5) * stepX;
          var val = Number(r.net_pnl_usd || 0);
          var yv = yOf(val);
          var top = Math.min(y0, yv);
          var bh = Math.max(2, Math.abs(yv - y0));
          var col = val > 0.004 ? "var(--c-up)" : (val < -0.004 ? "var(--c-down)" : "var(--c-text-2)");
          var tip = (r.trade_date || "") + " · 当日 " + fmtNum(val, true) + (mode === "net" ? "" : " · 累计 " + fmtNum(r.cum_net_pnl_usd || 0, true)) + (small ? "" : " · 点击下钻");
          if (few) parts.push('<text x="' + cx.toFixed(1) + '" y="' + (val >= 0 ? top - 3 : top + bh + 15).toFixed(1) + '" text-anchor="middle" fill="' + col + '" font-size="13">' + esc((val > 0 ? "+" : val < 0 ? "−" : "") + Math.abs(Math.round(val)).toLocaleString("en-US")) + "</text>");
          parts.push('<rect x="' + (cx - bw / 2).toFixed(1) + '" y="' + top.toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + bh.toFixed(1) + '" rx="2" fill="' + col + '" style="cursor:pointer" data-lg-day-drill="' + esc(r.trade_date || "") + '" data-closed="' + String(Number(r.closed_count || 0)) + '" data-tip="' + esc(tip) + '" />');
        });
      }

      var stepLbl = small ? (few ? 1 : rows.length) : Math.max(1, Math.ceil(rows.length / 8));
      rows.forEach(function (r, i) {
        if (i === 0 || i === rows.length - 1 || i % stepLbl === 0) {
          var edge = small && !few, cx = edge ? (i ? W : 0) : PL + (i + 0.5) * stepX;
          parts.push('<text x="' + cx.toFixed(1) + '" y="' + (H - (small ? 2 : 6)) + '" text-anchor="' + (edge ? (i ? "end" : "start") : "middle") + '" fill="var(--c-text-2)" font-size="' + (small ? 13 : 11) + '">' + esc(String(r.trade_date || "").slice(5)) + "</text>");
        }
      });
      parts.push("</svg>");
      chartBody = parts.join("");
    }

    if (small) return chartBody;
    return '<div class="dui-sym-chart" data-daily-chart="' + esc(mode) + '">' +
      '<div class="dui-sym-chart-head">' +
        '<div class="dui-daily-meta">' +
          '<span class="dui-sym-chart-title">' + esc(title) + "</span>" +
          '<span class="dui-muted">' + rangeTxt + "</span>" +
        "</div>" +
        toggleHtml +
      "</div>" +
      chartBody +
    "</div>";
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
        (r.owners_summary && ownersOn() ? (" · " + r.owners_summary) : "");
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
      '<div class="dui-modal-card' + (o.wide ? " is-wide" : "") + (o.cls ? " " + esc(o.cls) : "") + '" role="dialog" aria-modal="true"' + labelAttr(o.ariaLabel || o.title) + '>' +
        '<div class="dui-modal-head">' +
          '<strong class="dui-modal-title">' + esc(o.title || "") + "</strong>" +
          (o.headHtml || "") + '<button type="button" class="dui-modal-x" ' + closeAttr + ' aria-label="关闭">×</button>' +
        "</div>" +
        '<div class="dui-modal-body">' + (o.bodyHtml || "") + "</div>" +
        footHtml +
      "</div>" +
    "</div>";
  }

  // 仅供普通查看和填写弹窗显式调用。关闭后调用返回函数。Esc 仍走 DeskCore 的弹层栈。
  var modalBindings = new WeakMap();
  function bindModalFocus(card, trigger) {
    if (modalBindings.has(card)) return modalBindings.get(card);
    var doc = card.ownerDocument, before = trigger || doc.activeElement;
    function targets() {
      var nodes = card.querySelectorAll("button, a[href], input, select, textarea, [tabindex]");
      return Array.prototype.filter.call(nodes, function (el) {
        return el.tabIndex >= 0 && !el.matches(":disabled") && !el.closest('[hidden], [inert], [aria-hidden="true"]') &&
          el.getClientRects().length && doc.defaultView.getComputedStyle(el).visibility === "visible";
      });
    }
    function cycle(ev) {
      if (ev.key !== "Tab" || ev.defaultPrevented || ev.isComposing || ev.altKey || ev.ctrlKey || ev.metaKey) return;
      var list = targets(), idx = list.indexOf(doc.activeElement);
      if (idx >= 0 && (ev.shiftKey ? idx > 0 : idx < list.length - 1)) return;
      ev.preventDefault();
      if (list.length) list[ev.shiftKey ? list.length - 1 : 0].focus();
    }
    function dispose() {
      if (modalBindings.get(card) !== dispose) return;
      card.removeEventListener("keydown", cycle);
      modalBindings.delete(card);
      if (before && before.isConnected && !before.disabled && typeof before.focus === "function") before.focus();
    }
    modalBindings.set(card, dispose);
    card.addEventListener("keydown", cycle);
    var first = targets()[0];
    if (first) first.focus();
    return dispose;
  }

  root.DeskUI = {
    resultCount: resultCount,
    searchBox: searchBox,
    toggleFilter: toggleFilter,
    bindTabs: bindTabs,
    stateBlock: stateBlock,
    bindModalFocus: bindModalFocus,
    esc: esc,
    fmtNum: fmtNum,
    fmtQty: fmtQty,
    pnlCls: pnlCls,
    computeDatePreset: computeDatePreset,
    SESSION_TIPS: SESSION_TIPS,
    topPanel: topPanel,
    pageHead: pageHead,
    inlineStats: inlineStats,
    foldButton: foldButton,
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
    ownersOn: ownersOn,
    renderDeskTableBlock: renderDeskTableBlock,
    symbolPnlChart: symbolPnlChart,
    dailyPnlChart: dailyPnlChart
  };
})(typeof window !== "undefined" ? window : globalThis);
