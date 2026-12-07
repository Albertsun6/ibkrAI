/* 统一超级表格引擎：持仓（positions）、选股（picks）、挂单（orders）共用。
   提供 IBKR 风格分组列配置弹窗、预设视图模板、表头拖拽换序、列宽拖拽、三态排序、
   IBKR 原生精度/整数截断一键切换、占净值进度条与 CSV 导出，双写 localStorage + /api/desk-tables。 */
(function () {
  "use strict";

  var MISSING = "--";
  var STORAGE_PREFIX = "desk.tbl:";
  var stateCache = {};
  var listeners = {};
  var saveTimers = {};
  var dirtyPages = {};
  var remoteLoaded = false;
  var remoteLoading = false;
  var activeModal = null;

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function loadLS(key, fallback) {
    try {
      var raw = localStorage.getItem(key);
      if (raw == null) return fallback;
      return JSON.parse(raw);
    } catch (err) {
      return fallback;
    }
  }

  function saveLS(key, value) {
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch (err) {}
  }

  function cloneState(st) {
    return {
      order: Array.isArray(st.order) ? st.order.slice() : [],
      hidden: Array.isArray(st.hidden) ? st.hidden.slice() : [],
      widths: st.widths && typeof st.widths === "object" ? Object.assign({}, st.widths) : {},
      preset: String(st.preset || "standard"),
      trunc_int: !!st.trunc_int,
      group_by: st.group_by === "underlying" ? "underlying" : "flat",
      hide_locked: !!st.hide_locked,
    };
  }

  function defaultHiddenFor(cols, presetCols) {
    if (Array.isArray(presetCols) && presetCols.length) {
      var keep = {};
      presetCols.forEach(function (k) { keep[k] = 1; });
      return cols.filter(function (c) { return !c.pin && !keep[c.k]; }).map(function (c) { return c.k; });
    }
    return cols.filter(function (c) { return !c.pin && !!c.defaultHidden; }).map(function (c) { return c.k; });
  }

  function migrateLegacyPicks() {
    var hidden = loadLS("desk.hidden", null);
    var order = loadLS("desk.colOrder", null);
    var widths = loadLS("desk.colW", null);
    if (!Array.isArray(hidden) && !Array.isArray(order) && !(widths && typeof widths === "object")) {
      return null;
    }
    return {
      order: Array.isArray(order) ? order : [],
      hidden: Array.isArray(hidden) ? hidden : [],
      widths: widths && typeof widths === "object" ? widths : {},
      preset: (Array.isArray(hidden) && hidden.length) || (Array.isArray(order) && order.length) ? "custom" : "standard",
      trunc_int: false,
      group_by: "flat",
    };
  }

  function buildDefaultState(pageId, schema) {
    var cols = (schema && schema.columns) || [];
    var presets = (schema && schema.presets) || [];
    var std = presets[0] || null;
    return {
      order: cols.map(function (c) { return c.k; }),
      hidden: defaultHiddenFor(cols, std && std.columns),
      widths: {},
      preset: std ? std.id : "standard",
      trunc_int: false,
      group_by: "flat",
      hide_locked: pageId === "positions",
    };
  }

  function normalizeState(pageId, raw, schema) {
    var def = buildDefaultState(pageId, schema);
    if (!raw || typeof raw !== "object") return def;
    var cols = (schema && schema.columns) || [];
    var known = {};
    var pinned = {};
    cols.forEach(function (c) {
      known[c.k] = 1;
      if (c.pin || c.stk) pinned[c.k] = 1;
    });
    var order = [];
    (Array.isArray(raw.order) ? raw.order : []).forEach(function (k) {
      if (known[k] && order.indexOf(k) < 0) order.push(k);
    });
    cols.forEach(function (c) {
      if (order.indexOf(c.k) < 0) order.push(c.k);
    });
    var hidden = [];
    var isEmptyUntouchedStd = (
      (!raw.preset || raw.preset === "standard") &&
      Array.isArray(raw.hidden) && raw.hidden.length === 0 &&
      (!Array.isArray(raw.order) || raw.order.length === 0) &&
      (!raw.widths || !Object.keys(raw.widths).length)
    );
    var rawHidden = (!isEmptyUntouchedStd && Array.isArray(raw.hidden)) ? raw.hidden : def.hidden;
    rawHidden.forEach(function (k) {
      if (known[k] && !pinned[k] && hidden.indexOf(k) < 0) hidden.push(k);
    });
    var widths = {};
    if (raw.widths && typeof raw.widths === "object") {
      Object.keys(raw.widths).forEach(function (k) {
        var n = Number(raw.widths[k]);
        if (known[k] && isFinite(n)) widths[k] = Math.max(44, Math.min(520, Math.round(n)));
      });
    }
    return {
      order: order,
      hidden: hidden,
      widths: widths,
      preset: String(raw.preset || def.preset || "standard"),
      trunc_int: !!raw.trunc_int,
      group_by: pageId === "positions" && raw.group_by === "underlying" ? "underlying" : "flat",
      hide_locked: pageId === "positions" ? (raw.hide_locked === undefined ? true : !!raw.hide_locked) : false,
    };
  }

  function isCustomized(raw, pageId) {
    if (!raw || typeof raw !== "object") return false;
    return (
      (Array.isArray(raw.order) && raw.order.length > 0) ||
      (Array.isArray(raw.hidden) && raw.hidden.length > 0) ||
      (raw.widths && typeof raw.widths === "object" && Object.keys(raw.widths).length > 0) ||
      (raw.preset && raw.preset !== "standard") ||
      !!raw.trunc_int ||
      (pageId === "positions" && (raw.group_by === "underlying" || raw.hide_locked === false))
    );
  }

  function hydrateRemote(schemas) {
    if (remoteLoaded || remoteLoading || typeof window === "undefined" || !window.fetch) return;
    remoteLoading = true;
    window.fetch("/api/desk-tables", { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (res) { return res && res.ok ? res.json() : null; })
      .then(function (body) {
        remoteLoading = false;
        if (!body || !body.ok || !body.tables) return;
        remoteLoaded = true;
        Object.keys(body.tables).forEach(function (pid) {
          if (dirtyPages[pid]) return;
          var remote = body.tables[pid];
          if (!isCustomized(remote, pid)) return;
          var schema = schemas && schemas[pid];
          if (!schema) {
            stateCache[pid] = cloneState(remote);
            saveLS(STORAGE_PREFIX + pid, stateCache[pid]);
            return;
          }
          stateCache[pid] = normalizeState(pid, remote, schema);
          saveLS(STORAGE_PREFIX + pid, stateCache[pid]);
          emit(pid);
        });
      })
      .catch(function () { remoteLoading = false; });
  }

  var registeredSchemas = {};

  function register(pageId, schema) {
    registeredSchemas[pageId] = schema;
    if (!stateCache[pageId]) {
      var stored = loadLS(STORAGE_PREFIX + pageId, null);
      if (!stored && pageId === "picks") stored = migrateLegacyPicks();
      var migratedV3 = loadLS(STORAGE_PREFIX + "v3:" + pageId, false);
      var def = buildDefaultState(pageId, schema);
      if (
        !migratedV3 &&
        stored &&
        typeof stored === "object" &&
        (!stored.preset || stored.preset === "standard") &&
        Array.isArray(stored.hidden) &&
        stored.hidden.length === 0 &&
        def.hidden.length > 0
      ) {
        stored = Object.assign({}, stored, { hidden: def.hidden, preset: def.preset });
        saveLS(STORAGE_PREFIX + pageId, stored);
      }
      saveLS(STORAGE_PREFIX + "v3:" + pageId, true);
      stateCache[pageId] = normalizeState(pageId, stored, schema);
    } else {
      stateCache[pageId] = normalizeState(pageId, stateCache[pageId], schema);
    }
    hydrateRemote(registeredSchemas);
    return cloneState(stateCache[pageId]);
  }

  function getState(pageId, schema) {
    var sc = schema || registeredSchemas[pageId];
    if (!stateCache[pageId]) return register(pageId, sc || { columns: [] });
    return cloneState(stateCache[pageId]);
  }

  function pushRemote(pageId, st) {
    if (typeof window === "undefined" || !window.fetch) return;
    if (saveTimers[pageId]) clearTimeout(saveTimers[pageId]);
    saveTimers[pageId] = setTimeout(function () {
      window.fetch("/api/desk-tables/" + encodeURIComponent(pageId), {
        method: "PUT",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify(st),
      }).catch(function () {});
    }, 180);
  }

  function mirrorLegacyPicks(st) {
    saveLS("desk.hidden", st.hidden);
    saveLS("desk.colOrder", st.order);
    saveLS("desk.colW", st.widths);
  }

  function setState(pageId, patch, schema) {
    var sc = schema || registeredSchemas[pageId] || { columns: [] };
    var cur = getState(pageId, sc);
    var merged = Object.assign({}, cur, patch || {});
    var next = normalizeState(pageId, merged, sc);
    dirtyPages[pageId] = true;
    stateCache[pageId] = next;
    saveLS(STORAGE_PREFIX + pageId, next);
    if (pageId === "picks") mirrorLegacyPicks(next);
    pushRemote(pageId, next);
    emit(pageId);
    return cloneState(next);
  }

  function resetState(pageId, schema) {
    var sc = schema || registeredSchemas[pageId] || { columns: [] };
    if (saveTimers[pageId]) {
      clearTimeout(saveTimers[pageId]);
      delete saveTimers[pageId];
    }
    var next = buildDefaultState(pageId, sc);
    dirtyPages[pageId] = true;
    stateCache[pageId] = next;
    saveLS(STORAGE_PREFIX + pageId, next);
    if (pageId === "picks") mirrorLegacyPicks(next);
    if (typeof window !== "undefined" && window.fetch) {
      window.fetch("/api/desk-tables/" + encodeURIComponent(pageId) + "/reset", {
        method: "POST",
        credentials: "same-origin",
        headers: { Accept: "application/json" },
      }).catch(function () {});
    }
    emit(pageId);
    return cloneState(next);
  }

  function applyPreset(pageId, presetId, schema) {
    var sc = schema || registeredSchemas[pageId] || { columns: [], presets: [] };
    var presets = sc.presets || [];
    var hit = null;
    for (var i = 0; i < presets.length; i += 1) {
      if (presets[i].id === presetId) { hit = presets[i]; break; }
    }
    if (!hit) return getState(pageId, sc);
    var hidden = defaultHiddenFor(sc.columns || [], hit.columns);
    var order = (hit.columns || []).slice();
    (sc.columns || []).forEach(function (c) {
      if (order.indexOf(c.k) < 0) order.push(c.k);
    });
    return setState(pageId, { order: order, hidden: hidden, preset: hit.id }, sc);
  }

  function subscribe(pageId, fn) {
    if (!listeners[pageId]) listeners[pageId] = [];
    if (listeners[pageId].indexOf(fn) < 0) listeners[pageId].push(fn);
  }

  function emit(pageId) {
    var list = listeners[pageId] || [];
    var st = getState(pageId);
    list.forEach(function (fn) {
      try { fn(st); } catch (err) {}
    });
  }

  function orderedColumns(cols, state) {
    var st = state || {};
    var byKey = {};
    (cols || []).forEach(function (c) { byKey[c.k] = c; });
    var pinned = (cols || []).filter(function (c) { return !!c.stk; });
    var restKeys = [];
    (st.order || []).forEach(function (k) {
      if (byKey[k] && !byKey[k].stk && restKeys.indexOf(k) < 0) restKeys.push(k);
    });
    (cols || []).forEach(function (c) {
      if (!c.stk && restKeys.indexOf(c.k) < 0) restKeys.push(c.k);
    });
    return pinned.concat(restKeys.map(function (k) { return byKey[k]; }));
  }

  function visibleColumns(cols, state) {
    var hidden = {};
    ((state && state.hidden) || []).forEach(function (k) { hidden[k] = 1; });
    var out = orderedColumns(cols, state).filter(function (c) {
      return c.pin || c.stk || !hidden[c.k];
    });
    return out.length ? out : (cols || []).slice(0, 1);
  }

  function nextSortState(cur, key, optsOrAllowAbs) {
    var opts = typeof optsOrAllowAbs === "object" && optsOrAllowAbs
      ? optsOrAllowAbs
      : { allowAbs: !!optsOrAllowAbs, allowReset: false, firstDir: -1 };
    var firstDir = opts.firstDir === 1 ? 1 : -1;
    var allowAbs = !!opts.allowAbs;
    var allowReset = !!opts.allowReset;
    var st = cur || { key: "", dir: 0, mode: "val" };
    if (st.key !== key || !st.dir) return { key: key, dir: firstDir, mode: "val" };
    if (st.mode === "val" && st.dir === firstDir) return { key: key, dir: -firstDir, mode: "val" };
    if (st.mode === "val" && st.dir === -firstDir && allowAbs) return { key: key, dir: -1, mode: "abs" };
    if (allowReset) return { key: "", dir: 0, mode: "val" };
    return { key: key, dir: firstDir, mode: "val" };
  }

  function sortIndicator(st, key) {
    if (!st || st.key !== key || !st.dir) return "";
    if (st.mode === "abs") return " |x|▼";
    return st.dir > 0 ? " ▲" : " ▼";
  }

  function ariaSort(st, key) {
    if (!st || st.key !== key || !st.dir) return "none";
    return st.dir > 0 ? "ascending" : "descending";
  }

  function colWidth(col, state, widthFn) {
    if (typeof widthFn === "function") return widthFn(col, state);
    var w = state && state.widths && state.widths[col.k];
    if (w != null && isFinite(Number(w)) && Number(w) > 0) return Math.round(Number(w));
    return col.w || 100;
  }

  function renderHeaderHtml(cols, state, sortState, opts) {
    opts = opts || {};
    var widthFn = typeof opts.colWidth === "function" ? opts.colWidth : null;
    var styleFn = typeof opts.colStyle === "function" ? opts.colStyle : null;
    var leftOff = 0;
    var sum = 0;
    var html = "<tr>" + (cols || []).map(function (col) {
      var w = colWidth(col, state, widthFn);
      sum += w;
      var cls = [];
      if (col.l) cls.push("l");
      if (col.stk) cls.push("stk", "s" + col.stk);
      var style = styleFn
        ? styleFn(col, leftOff, w)
        : "width:" + w + "px;min-width:" + w + "px" + (col.stk ? ";left:" + leftOff + "px" : "");
      if (col.stk) leftOff += w;
      var mark = sortIndicator(sortState, col.k);
      var aria = ariaSort(sortState, col.k);
      var rz = opts.resizable === false ? "" : '<span class="rz"></span>';
      var dragAttr = col.stk ? "" : ' data-dt-drag-th="1"';
      return '<th data-k="' + esc(col.k) + '"' + dragAttr
        + (cls.length ? ' class="' + cls.join(" ") + '"' : "")
        + ' aria-sort="' + aria + '" style="' + style + '">'
        + esc(col.t + mark) + rz + "</th>";
    }).join("") + "</tr>";
    if (opts.tableEl && opts.tableEl.style) {
      opts.tableEl.style.width = sum + "px";
    }
    return html;
  }

  function sortRows(rows, col, st) {
    if (!col || !st || !st.dir) return (rows || []).slice();
    var dir = st.dir;
    var isAbs = st.mode === "abs";
    return (rows || []).slice().sort(function (a, b) {
      var av = col.sort ? col.sort(a) : a[col.k];
      var bv = col.sort ? col.sort(b) : b[col.k];
      var an = av == null || av === "" || (typeof av === "number" && !isFinite(av));
      var bn = bv == null || bv === "" || (typeof bv === "number" && !isFinite(bv));
      if (an && bn) return 0;
      if (an) return 1;
      if (bn) return -1;
      if (typeof av === "number" && typeof bv === "number") {
        var na = isAbs ? Math.abs(av) : av;
        var nb = isAbs ? Math.abs(bv) : bv;
        return (na - nb) * dir;
      }
      return String(av).localeCompare(String(bv)) * dir;
    });
  }

  function truncZero(n) {
    return n < 0 ? Math.ceil(n) : Math.floor(n);
  }

  function fmtQty(value, truncInt) {
    var n = Number(value);
    if (value == null || value === "" || !isFinite(n)) return { html: MISSING, raw: "" };
    var exact = Math.abs(n - Math.round(n)) < 1e-9
      ? Math.round(n).toLocaleString("en-US")
      : (Math.round(n * 10000) / 10000).toLocaleString("en-US", { maximumFractionDigits: 4 });
    if (!truncInt) return { html: esc(exact), raw: exact };
    var t = truncZero(n);
    var intText = t.toLocaleString("en-US");
    if (Math.abs(n - t) < 1e-9) return { html: esc(intText), raw: exact };
    return {
      html: '<span class="trunc-num" data-tip="精确值 ' + esc(exact) + '">' + esc(intText) + "</span>",
      raw: exact,
    };
  }

  function fmtMoney(value, truncInt, signed) {
    var n = Number(value);
    if (value == null || value === "" || !isFinite(n)) return { html: MISSING, raw: "" };
    var absExact = Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    var exact = signed ? (n > 0 ? "+" + absExact : (n < 0 ? "-" + absExact : absExact)) : (n < 0 ? "-" + absExact : absExact);
    if (!truncInt) return { html: esc(exact), raw: exact };
    var t = truncZero(n);
    var absInt = Math.abs(t).toLocaleString("en-US");
    var intText = signed ? (t > 0 ? "+" + absInt : (t < 0 ? "-" + absInt : absInt)) : (t < 0 ? "-" + absInt : absInt);
    if (Math.abs(n - t) < 1e-9) return { html: esc(intText), raw: exact };
    return {
      html: '<span class="trunc-num" data-tip="精确值 ' + esc(exact) + '">' + esc(intText) + "</span>",
      raw: exact,
    };
  }

  function fmtWeightBar(weightRatio) {
    var n = Number(weightRatio);
    if (weightRatio == null || weightRatio === "" || !isFinite(n)) return MISSING;
    var pctVal = n * 100;
    var barW = Math.max(0, Math.min(100, Math.abs(pctVal)));
    var text = (pctVal > 0 ? "+" : (pctVal < 0 ? "-" : "")) + Math.abs(pctVal).toFixed(2) + "%";
    return '<div class="wt-cell"><span class="wt-bar" style="width:' + barW.toFixed(1) + '%"></span><span class="wt-tx num">' + esc(text) + "</span></div>";
  }

  function modalSwitchesFor(pageId, schema) {
    if (Array.isArray(schema && schema.switches)) return schema.switches;
    if (pageId === "positions") {
      return [
        { key: "trunc_int", attr: "data-dt-trunc", label: "隐藏分位取整", checked: function (st) { return !!st.trunc_int; }, patch: function (on) { return { trunc_int: on }; } },
        { key: "group_by", attr: "data-dt-group", label: "按标的聚合", checked: function (st) { return st.group_by === "underlying"; }, patch: function (on) { return { group_by: on ? "underlying" : "flat" }; } },
        { key: "hide_locked", attr: "data-dt-locked", label: "隐藏未解禁股", checked: function (st) { return st.hide_locked !== false; }, patch: function (on) { return { hide_locked: on }; } },
      ];
    }
    return [];
  }

  function positionModal(modal, anchor) {
    if (!modal || typeof window === "undefined") return;
    var vw = window.innerWidth || 1280;
    var vh = window.innerHeight || 800;
    var aiMask = typeof document !== "undefined" ? document.getElementById("ai-mask") : null;
    var aiFloating = !!(aiMask && aiMask.getAttribute && aiMask.getAttribute("data-ai-layout") === "floating");
    var aiRect = !aiFloating && aiMask && !aiMask.hidden && aiMask.getBoundingClientRect ? aiMask.getBoundingClientRect() : null;
    var safeRight = aiRect && aiRect.width > 0 && aiRect.left > 240 ? Math.min(vw, aiRect.left) : vw;
    var mw = modal.offsetWidth || Math.min(396, Math.max(260, safeRight - 24));
    var mh = modal.offsetHeight || Math.min(580, Math.round(vh * 0.78));
    var rect = anchor && anchor.getBoundingClientRect ? anchor.getBoundingClientRect() : null;
    var left = rect ? rect.right - mw : Math.round((safeRight - mw) / 2);
    if (rect && left + mw > safeRight - 12) left = safeRight - mw - 12;
    left = Math.max(12, Math.min(Math.max(12, safeRight - mw - 12), left));
    var top = rect ? rect.bottom + 6 : 48;
    if (top + mh > vh - 12) top = Math.max(34, vh - mh - 12);
    if (top < 34) top = 34;
    modal.style.left = left + "px";
    modal.style.top = top + "px";
    modal.style.right = "auto";
  }

  function closeConfigModal() {
    var el = typeof document !== "undefined" ? document.getElementById("desk-col-modal") : null;
    if (el) el.classList.remove("on");
    if (typeof window !== "undefined" && activeModal && activeModal.onResize && window.removeEventListener) {
      window.removeEventListener("resize", activeModal.onResize);
    }
    activeModal = null;
    if (typeof window !== "undefined" && window.DeskCore) window.DeskCore.popEsc("desk-col-modal");
  }

  function openConfigModal(opts) {
    if (typeof document === "undefined" || !opts || !opts.pageId || !opts.schema) return;
    var pageId = opts.pageId;
    var schema = opts.schema;
    var anchor = opts.anchor || null;
    var onChange = typeof opts.onChange === "function" ? opts.onChange : function () {};
    var onExportCsv = typeof opts.onExportCsv === "function" ? opts.onExportCsv : null;

    var modal = document.getElementById("desk-col-modal");
    if (modal && modal.classList.contains("on") && activeModal && activeModal.pageId === pageId) {
      closeConfigModal();
      return;
    }
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "desk-col-modal";
      modal.className = "dt-modal";
      document.body.appendChild(modal);
      document.addEventListener("mousedown", function (ev) {
        if (!modal.classList.contains("on")) return;
        if (ev.target && ev.target.closest && (ev.target.closest("#desk-col-modal") || ev.target.closest("[data-dt-cols-btn]"))) return;
        closeConfigModal();
      });
      if (!(typeof window !== "undefined" && window.DeskCore)) {
        document.addEventListener("keydown", function (ev) {
          if (ev.key === "Escape" && modal.classList.contains("on")) {
            ev.preventDefault();
            closeConfigModal();
          }
        });
      }
    }

    if (activeModal && activeModal.onResize && typeof window !== "undefined" && window.removeEventListener) {
      window.removeEventListener("resize", activeModal.onResize);
    }
    var stateObj = {
      pageId: pageId,
      schema: schema,
      anchor: anchor,
      query: "",
      onChange: onChange,
      onExportCsv: onExportCsv,
      onResize: function () { positionModal(modal, anchor); },
    };
    activeModal = stateObj;

    function buildShell() {
      var presets = schema.presets || [];
      var switches = modalSwitchesFor(pageId, schema);
      var html = '<div class="dt-mh">'
        + '<span class="dt-mt">列设置</span>'
        + '<span class="dt-cnt" data-dt-count></span>'
        + '<button type="button" class="dt-mx" data-dt-close aria-label="关闭">×</button>'
        + "</div>";
      if (presets.length) {
        html += '<div class="dt-presets" data-dt-presets>' + presets.map(function (p) {
          return '<button type="button" class="dt-pre" data-dt-preset="' + esc(p.id) + '">' + esc(p.label) + "</button>";
        }).join("") + '<span class="dt-custom-tag" data-dt-custom hidden>自定义</span></div>';
      }
      if (switches.length) {
        html += '<div class="dt-switches" data-dt-switches>' + switches.map(function (sw) {
          return '<label class="dt-sw"><input type="checkbox" ' + sw.attr + '><span>' + esc(sw.label) + "</span></label>";
        }).join("") + "</div>";
      }
      html += '<div class="dt-search-wrap">'
        + '<input type="search" class="dt-search" data-dt-search placeholder="搜索列名或分组（支持中英文）" autocomplete="off" spellcheck="false">'
        + "</div>";
      html += '<div class="dt-body" data-dt-body></div>';
      html += '<div class="dt-foot">'
        + (onExportCsv ? '<button type="button" class="dt-btn" data-dt-csv>导出 CSV</button>' : "")
        + '<button type="button" class="dt-btn" data-dt-reset>恢复默认</button>'
        + '<button type="button" class="dt-btn dt-pri" data-dt-close>完成</button>'
        + "</div>";
      modal.innerHTML = html;
    }

    function rowMarkup(c, opt) {
      var locked = !!(c.pin || c.stk);
      var checked = opt.checked;
      var grip = !locked && opt.draggable ? '<span class="dt-grip" data-dt-grip="' + esc(c.k) + '" title="拖拽调整列顺序">⋮⋮</span>' : "";
      var groupTag = opt.showGroup && c.group ? '<span class="dt-gtag">' + esc(c.group) + "</span>" : "";
      var ctrl = locked
        ? '<span class="dt-pin">固定</span>'
        : (opt.movable
            ? '<span class="dt-mv"><button type="button" data-dt-up="' + esc(c.k) + '"' + (opt.upDis ? " disabled" : "") + ' title="上移">↑</button><button type="button" data-dt-dn="' + esc(c.k) + '"' + (opt.dnDis ? " disabled" : "") + ' title="下移">↓</button></span>'
            : "");
      return '<div class="dt-row' + (locked ? " is-lock" : "") + '" data-dt-row="' + esc(c.k) + '">'
        + grip
        + '<label class="dt-chk"><input type="checkbox" data-dt-col="' + esc(c.k) + '"' + (checked ? " checked" : "") + (locked ? " disabled" : "") + "><span>" + esc(c.t) + "</span>" + groupTag + "</label>"
        + ctrl
        + "</div>";
    }

    function renderModalBody() {
      var st = getState(pageId, schema);
      var allOrdered = orderedColumns(schema.columns || [], st);
      var hiddenMap = {};
      st.hidden.forEach(function (k) { hiddenMap[k] = 1; });
      var visList = allOrdered.filter(function (c) { return c.pin || c.stk || !hiddenMap[c.k]; });
      var hidList = allOrdered.filter(function (c) { return !c.pin && !c.stk && hiddenMap[c.k]; });

      var cntEl = modal.querySelector ? modal.querySelector("[data-dt-count]") : null;
      if (cntEl) cntEl.textContent = "已显示 " + visList.length + " / " + allOrdered.length + " 列";

      if (modal.querySelectorAll) {
        modal.querySelectorAll("[data-dt-preset]").forEach(function (btn) {
          btn.classList.toggle("on", btn.getAttribute("data-dt-preset") === st.preset);
        });
      }
      var customEl = modal.querySelector ? modal.querySelector("[data-dt-custom]") : null;
      if (customEl) customEl.hidden = st.preset !== "custom";

      var switches = modalSwitchesFor(pageId, schema);
      if (modal.querySelector) {
        switches.forEach(function (sw) {
          var box = modal.querySelector("[" + sw.attr + "]");
          if (box) box.checked = !!sw.checked(st);
        });
      }

      var q = String(stateObj.query || "").trim().toLowerCase();
      var html = "";
      if (q) {
        var filtered = allOrdered.filter(function (c) {
          return String(c.t || "").toLowerCase().indexOf(q) >= 0
            || String(c.k || "").toLowerCase().indexOf(q) >= 0
            || String(c.group || "").toLowerCase().indexOf(q) >= 0;
        });
        if (!filtered.length) {
          html = '<div class="dt-empty">未找到匹配「' + esc(stateObj.query) + "」的列</div>";
        } else {
          var fGroups = [];
          var fByGrp = {};
          filtered.forEach(function (c) {
            var g = c.group || "常规";
            if (!fByGrp[g]) { fByGrp[g] = []; fGroups.push(g); }
            fByGrp[g].push(c);
          });
          fGroups.forEach(function (g) {
            html += '<div class="dt-grp"><div class="dt-gt">' + esc(g) + "</div>"
              + fByGrp[g].map(function (c) {
                var locked = !!(c.pin || c.stk);
                return rowMarkup(c, { checked: locked || !hiddenMap[c.k], movable: false, draggable: false, showGroup: false });
              }).join("")
              + "</div>";
          });
        }
      } else {
        var movableVis = visList.filter(function (c) { return !(c.pin || c.stk); });
        html += '<div class="dt-sec">'
          + '<div class="dt-sec-h"><span>已显示列（' + visList.length + '）</span><span class="dt-sec-sub">可跨组拖拽或 ↑↓ 调序</span></div>'
          + visList.map(function (c) {
            var locked = !!(c.pin || c.stk);
            var mIdx = locked ? -1 : movableVis.indexOf(c);
            return rowMarkup(c, {
              checked: true,
              movable: !locked,
              draggable: !locked,
              showGroup: true,
              upDis: mIdx <= 0,
              dnDis: mIdx < 0 || mIdx >= movableVis.length - 1,
            });
          }).join("")
          + "</div>";

        if (hidList.length) {
          var hGroups = [];
          var hByGrp = {};
          hidList.forEach(function (c) {
            var g = c.group || "常规";
            if (!hByGrp[g]) { hByGrp[g] = []; hGroups.push(g); }
            hByGrp[g].push(c);
          });
          html += '<div class="dt-sec"><div class="dt-sec-h"><span>可添加列（' + hidList.length + '）</span><span class="dt-sec-sub">勾选加入表格</span></div>';
          hGroups.forEach(function (g) {
            html += '<div class="dt-grp"><div class="dt-gt"><span>' + esc(g) + '</span><button type="button" class="dt-grp-btn" data-dt-grp-show="' + esc(g) + '">全显</button></div>'
              + hByGrp[g].map(function (c) {
                return rowMarkup(c, { checked: false, movable: false, draggable: false, showGroup: false });
              }).join("")
              + "</div>";
          });
          html += "</div>";
        }
      }

      var bodyEl = modal.querySelector ? modal.querySelector("[data-dt-body]") : null;
      if (bodyEl) bodyEl.innerHTML = html;
      else modal.innerHTML = html;
    }

    buildShell();
    renderModalBody();
    modal.classList.add("on");
    if (typeof window !== "undefined" && window.DeskCore) window.DeskCore.pushEsc("desk-col-modal", closeConfigModal);
    positionModal(modal, anchor);
    if (typeof window !== "undefined" && window.addEventListener) {
      window.addEventListener("resize", stateObj.onResize);
    }

    function applyColMove(fromKey, toKey) {
      if (!fromKey || !toKey || fromKey === toKey) return;
      var st = getState(pageId, schema);
      var ordered = orderedColumns(schema.columns || [], st);
      var ord = ordered.map(function (c) { return c.k; });
      var fromCol = ordered.filter(function (c) { return c.k === fromKey; })[0];
      var toCol = ordered.filter(function (c) { return c.k === toKey; })[0];
      if (!fromCol || !toCol || fromCol.pin || fromCol.stk || toCol.pin || toCol.stk) return;
      var fromIdx = ord.indexOf(fromKey);
      var toIdx = ord.indexOf(toKey);
      if (fromIdx < 0 || toIdx < 0 || fromIdx === toIdx) return;
      ord.splice(toIdx, 0, ord.splice(fromIdx, 1)[0]);
      var updated = setState(pageId, { order: ord, preset: "custom" }, schema);
      renderModalBody();
      onChange(updated);
    }

    modal.onpointerdown = function (ev) {
      if (!ev || ev.button !== 0 || !ev.target || !ev.target.closest) return;
      var grip = ev.target.closest("[data-dt-grip]");
      if (!grip) return;
      ev.preventDefault();
      var fromKey = grip.getAttribute("data-dt-grip");
      var srcRow = grip.closest("[data-dt-row]");
      if (srcRow && srcRow.classList) srcRow.classList.add("is-dragging");
      var overRow = null;
      function clearOver() {
        if (overRow && overRow.classList) overRow.classList.remove("is-over");
        overRow = null;
      }
      function rmove(moveEv) {
        var hit = document.elementFromPoint ? document.elementFromPoint(moveEv.clientX, moveEv.clientY) : null;
        var cand = hit && hit.closest ? hit.closest("#desk-col-modal [data-dt-row]") : null;
        if (!cand || cand === srcRow || cand.classList.contains("is-lock")) { clearOver(); return; }
        if (cand !== overRow) {
          clearOver();
          overRow = cand;
          if (overRow.classList) overRow.classList.add("is-over");
        }
      }
      function rup() {
        window.removeEventListener("pointermove", rmove);
        window.removeEventListener("pointerup", rup);
        window.removeEventListener("pointercancel", rup);
        if (srcRow && srcRow.classList) srcRow.classList.remove("is-dragging");
        var toKey = overRow ? overRow.getAttribute("data-dt-row") : "";
        clearOver();
        if (toKey && toKey !== fromKey) applyColMove(fromKey, toKey);
      }
      window.addEventListener("pointermove", rmove);
      window.addEventListener("pointerup", rup);
      window.addEventListener("pointercancel", rup);
    };

    modal.oninput = function (ev) {
      var target = ev && ev.target;
      if (!target || !target.hasAttribute || !target.hasAttribute("data-dt-search")) return;
      stateObj.query = target.value || "";
      renderModalBody();
    };

    modal.onclick = function (ev) {
      var target = ev.target;
      if (!target || !target.closest) return;
      if (target.closest("[data-dt-close]")) { closeConfigModal(); return; }
      var pre = target.closest("[data-dt-preset]");
      if (pre) {
        var next = applyPreset(pageId, pre.getAttribute("data-dt-preset"), schema);
        renderModalBody();
        onChange(next);
        return;
      }
      if (target.closest("[data-dt-reset]")) {
        var rst = resetState(pageId, schema);
        renderModalBody();
        onChange(rst);
        return;
      }
      if (target.closest("[data-dt-csv]") && onExportCsv) {
        onExportCsv();
        closeConfigModal();
        return;
      }
      var grpShowBtn = target.closest("[data-dt-grp-show]");
      if (grpShowBtn) {
        var grpName = grpShowBtn.getAttribute("data-dt-grp-show");
        var curSt = getState(pageId, schema);
        var toShow = {};
        (schema.columns || []).forEach(function (c) {
          if ((c.group || "常规") === grpName) toShow[c.k] = 1;
        });
        var nextHid = curSt.hidden.filter(function (k) { return !toShow[k]; });
        var stGrp = setState(pageId, { hidden: nextHid, preset: "custom" }, schema);
        renderModalBody();
        onChange(stGrp);
        return;
      }
      var upBtn = target.closest("[data-dt-up]");
      var dnBtn = target.closest("[data-dt-dn]");
      if (upBtn || dnBtn) {
        var btnEl = upBtn || dnBtn;
        if (btnEl.disabled) return;
        var key = btnEl.getAttribute(upBtn ? "data-dt-up" : "data-dt-dn");
        var st = getState(pageId, schema);
        var ordered = orderedColumns(schema.columns || [], st);
        var hidSet = {};
        st.hidden.forEach(function (k) { hidSet[k] = 1; });
        var visKeys = ordered.filter(function (c) { return !(c.pin || c.stk) && !hidSet[c.k]; }).map(function (c) { return c.k; });
        var vIdx = visKeys.indexOf(key);
        var vSwap = upBtn ? vIdx - 1 : vIdx + 1;
        if (vIdx < 0 || vSwap < 0 || vSwap >= visKeys.length) return;
        applyColMove(key, visKeys[vSwap]);
      }
    };

    modal.onchange = function (ev) {
      var target = ev.target;
      if (!target) return;
      var switches = modalSwitchesFor(pageId, schema);
      for (var i = 0; i < switches.length; i += 1) {
        if (target.hasAttribute(switches[i].attr)) {
          var swNext = setState(pageId, switches[i].patch(!!target.checked), schema);
          onChange(swNext);
          return;
        }
      }
      var colKey = target.getAttribute("data-dt-col");
      if (colKey) {
        var st = getState(pageId, schema);
        var hid = st.hidden.slice();
        if (target.checked) hid = hid.filter(function (k) { return k !== colKey; });
        else if (hid.indexOf(colKey) < 0) hid.push(colKey);
        var stNext = setState(pageId, { hidden: hid, preset: "custom" }, schema);
        renderModalBody();
        onChange(stNext);
      }
    };
  }

  function syncBodyColumnWidth(theadEl, colKey, widthPx) {
    var table = theadEl && theadEl.closest ? theadEl.closest("table") : null;
    if (!table || !table.querySelectorAll) return;
    if (colKey) {
      table.querySelectorAll('tbody td[data-k="' + colKey + '"]').forEach(function (td) {
        td.style.width = widthPx + "px";
        td.style.minWidth = widthPx + "px";
      });
    }
    var ths = theadEl.querySelectorAll("th[data-k]");
    var total = 0;
    var stickyLefts = {};
    ths.forEach(function (item) {
      var k = item.getAttribute("data-k");
      var w = item.getBoundingClientRect ? item.getBoundingClientRect().width : (parseFloat(item.style.width) || 100);
      total += w;
      if (item.classList.contains("stk")) {
        stickyLefts[k] = Math.round(Object.keys(stickyLefts).reduce(function (s, sk) {
          var sth = theadEl.querySelector('th[data-k="' + sk + '"]');
          return s + (sth && sth.getBoundingClientRect ? sth.getBoundingClientRect().width : (parseFloat(sth && sth.style.width) || 100));
        }, 0));
      }
    });
    if (total > 0 && table.style) table.style.width = Math.round(total) + "px";
    var acc = 0;
    theadEl.querySelectorAll("th.stk").forEach(function (sth) {
      var sk = sth.getAttribute("data-k");
      sth.style.left = Math.round(acc) + "px";
      table.querySelectorAll('tbody td[data-k="' + sk + '"].stk').forEach(function (std) {
        std.style.left = Math.round(acc) + "px";
      });
      acc += sth.getBoundingClientRect ? sth.getBoundingClientRect().width : (parseFloat(sth.style.width) || 100);
    });
  }

  function bindHeaderInteractions(theadEl, opts) {
    if (!theadEl || theadEl._dtBound) return;
    theadEl._dtBound = true;
    var suppressClick = false;

    theadEl.addEventListener("pointerdown", function (event) {
      if (event.button !== 0) return;
      var pageId = typeof opts.getPageId === "function" ? opts.getPageId() : opts.pageId;
      var schema = typeof opts.getSchema === "function" ? opts.getSchema() : opts.schema;
      if (!pageId || !schema) return;

      // 1) 列宽拖拽
      if (event.target && event.target.classList && event.target.classList.contains("rz")) {
        var rth = event.target.closest("th[data-k]");
        if (!rth) return;
        event.preventDefault();
        event.stopPropagation();
        var rkey = rth.getAttribute("data-k");
        var startX = event.clientX;
        var startW = rth.getBoundingClientRect ? rth.getBoundingClientRect().width : (parseFloat(rth.style.width) || 100);
        function rmove(ev) {
          var w = Math.max(44, Math.min(520, Math.round(startW + (ev.clientX - startX))));
          rth.style.width = w + "px";
          rth.style.minWidth = w + "px";
          syncBodyColumnWidth(theadEl, rkey, w);
        }
        function rup(ev) {
          window.removeEventListener("pointermove", rmove);
          window.removeEventListener("pointerup", rup);
          window.removeEventListener("pointercancel", rup);
          var w = Math.max(44, Math.min(520, Math.round(startW + (ev.clientX - startX))));
          var st = getState(pageId, schema);
          var widths = Object.assign({}, st.widths);
          widths[rkey] = w;
          suppressClick = true;
          setTimeout(function () { suppressClick = false; }, 60);
          var next = setState(pageId, { widths: widths }, schema);
          if (opts.onChange) opts.onChange(next);
        }
        window.addEventListener("pointermove", rmove);
        window.addEventListener("pointerup", rup);
        window.addEventListener("pointercancel", rup);
        return;
      }

      // 2) 表头拖拽换序
      var th = event.target && event.target.closest ? event.target.closest("th[data-k]") : null;
      if (!th || th.classList.contains("stk")) return;
      var drag = { k: th.getAttribute("data-k"), x: event.clientX, on: false, over: null, side: "l" };
      function clearDrop() {
        if (drag.over && drag.over.classList) drag.over.classList.remove("dt-th-drop-l", "dt-th-drop-r");
        drag.over = null;
      }
      function dmove(ev) {
        if (!drag.on && Math.abs(ev.clientX - drag.x) > 6) {
          drag.on = true;
          if (th.classList) th.classList.add("dt-th-drag");
        }
        if (!drag.on || !document.elementFromPoint) return;
        var hit = document.elementFromPoint(ev.clientX, ev.clientY);
        var cand = hit && hit.closest ? hit.closest("th[data-k]") : null;
        if (!cand || cand === th || cand.classList.contains("stk")) { clearDrop(); return; }
        var rect = cand.getBoundingClientRect ? cand.getBoundingClientRect() : null;
        var side = rect && ev.clientX > rect.left + rect.width / 2 ? "r" : "l";
        if (cand !== drag.over || side !== drag.side) {
          clearDrop();
          drag.over = cand;
          drag.side = side;
          if (cand.classList) cand.classList.add(side === "r" ? "dt-th-drop-r" : "dt-th-drop-l");
        }
      }
      function dup(ev) {
        window.removeEventListener("pointermove", dmove);
        window.removeEventListener("pointerup", dup);
        window.removeEventListener("pointercancel", dup);
        if (th.classList) th.classList.remove("dt-th-drag");
        clearDrop();
        if (!drag.on) return;
        var hit = document.elementFromPoint ? document.elementFromPoint(ev.clientX, ev.clientY) : null;
        var targetTh = hit && hit.closest ? hit.closest("th[data-k]") : null;
        if (!targetTh || targetTh.classList.contains("stk")) return;
        var toKey = targetTh.getAttribute("data-k");
        if (!toKey || toKey === drag.k) return;
        var st = getState(pageId, schema);
        var ord = orderedColumns(schema.columns || [], st).map(function (c) { return c.k; });
        var from = ord.indexOf(drag.k);
        var to = ord.indexOf(toKey);
        if (from < 0 || to < 0 || from === to) return;
        ord.splice(to, 0, ord.splice(from, 1)[0]);
        suppressClick = true;
        setTimeout(function () { suppressClick = false; }, 60);
        var next = setState(pageId, { order: ord, preset: "custom" }, schema);
        if (opts.onChange) opts.onChange(next);
      }
      window.addEventListener("pointermove", dmove);
      window.addEventListener("pointerup", dup);
      window.addEventListener("pointercancel", dup);
    });

    theadEl.addEventListener("click", function (event) {
      if (suppressClick) return;
      if (event.target && event.target.classList && event.target.classList.contains("rz")) return;
      var th = event.target && event.target.closest ? event.target.closest("th[data-k]") : null;
      if (!th) return;
      if (opts.onSort) opts.onSort(th.getAttribute("data-k"));
    });
  }

  function csvCell(val) {
    var s = String(val == null ? "" : val);
    if (typeof val === "string") {
      var trimmed = s.replace(/^[ \t\r\n]+/, "");
      if (
        /^[=@\t\r]/.test(s) ||
        /^[=@]/.test(trimmed) ||
        (/^[+-]/.test(s) && !/^[+-]?\d+(,\d{3})*(\.\d+)?%?$/.test(s)) ||
        (/^[+-]/.test(trimmed) && !/^[+-]?\d+(,\d{3})*(\.\d+)?%?$/.test(trimmed))
      ) {
        s = "'" + s;
      }
    }
    if (/[",\r\n]/.test(s)) return '"' + s.replace(/"/g, '""') + '"';
    return s;
  }

  function exportCsv(filename, cols, rows, totalRow) {
    var list = (rows || []).slice();
    if (totalRow) list.push(totalRow);
    var lines = [cols.map(function (c) { return csvCell(c.t); }).join(",")];
    list.forEach(function (row) {
      lines.push(cols.map(function (c) {
        if (typeof c.csv === "function") return csvCell(c.csv(row));
        if (typeof c.sort === "function") return csvCell(c.sort(row));
        return csvCell(row[c.k]);
      }).join(","));
    });
    var csvText = "\uFEFF" + lines.join("\r\n");
    if (typeof document === "undefined" || typeof Blob === "undefined" || !window.URL || !URL.createObjectURL) {
      return csvText;
    }
    var blob = new Blob([csvText], { type: "text/csv;charset=utf-8;" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = filename || "hetian-table.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    return csvText;
  }

  window.DeskTable = {
    register: register,
    getState: getState,
    setState: setState,
    resetState: resetState,
    applyPreset: applyPreset,
    subscribe: subscribe,
    orderedColumns: orderedColumns,
    visibleColumns: visibleColumns,
    nextSortState: nextSortState,
    sortIndicator: sortIndicator,
    ariaSort: ariaSort,
    colWidth: colWidth,
    renderHeaderHtml: renderHeaderHtml,
    sortRows: sortRows,
    fmtQty: fmtQty,
    fmtMoney: fmtMoney,
    fmtWeightBar: fmtWeightBar,
    openConfigModal: openConfigModal,
    closeConfigModal: closeConfigModal,
    bindHeaderInteractions: bindHeaderInteractions,
    exportCsv: exportCsv,
  };
})();
