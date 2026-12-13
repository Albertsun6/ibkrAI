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
  var sharedQuotes = {};
  var sharedMetrics = {};
  var lastTradeDate = "";
  var quoteViewGen = 1;
  var clearedQuoteTs = {};

  function normSym(sym) {
    return String(sym == null ? "" : sym).trim().toUpperCase().replace(/ /g, ".");
  }

  function keySet(words) {
    var out = {};
    words.split(" ").forEach(function (k) { if (k) out[k] = 1; });
    return out;
  }

  var NULLABLE_QUOTE_KEYS = keySet(
    "last chg pct label prev open high low vol amt iv last_ts price_date price_source frozen " +
    "pre post night rth pre_chg pre_pct post_chg post_pct night_chg night_pct " +
    "pre_label post_label night_label rth_label bid ask bid_size ask_size stale delayed"
  );
  var CHG_KEYS = "last pct chg vol amt open high low prev label pre post night stale delayed iv last_ts price_source price_date frozen".split(" "), BBO_KEYS = "bid ask bid_size ask_size".split(" "), STATIC_SRC = keySet("bar_close ib_close stale_cache stale_quote none");

  function qTs(r) { return [Number((r && r.quote_ts) || 0), Number((r && r.last_ts) || 0)]; }
  function isOlderQuote(cand, cur) {
    if (!cur || !cand) return false;
    var c = qTs(cand), u = qTs(cur);
    return (u[0] > 0 && c[0] > 0 && c[0] < u[0]) || ((c[0] === u[0] || !u[0] || !c[0]) && u[1] > 0 && c[1] > 0 && c[1] < u[1]);
  }
  function isNewerQuote(cand, cur) {
    if (!cur) return true;
    if (!cand) return false;
    var c = qTs(cand), u = qTs(cur);
    return c[0] > u[0] || (c[0] === u[0] && c[1] > u[1]);
  }
  function pickPrev(sym, mirrorMap) {
    var sq = sharedQuotes[sym] || null, m = (mirrorMap && mirrorMap[sym]) || null;
    if (!m) return sq;
    if (!sq || isNewerQuote(m, sq)) return m;
    return isOlderQuote(sq, m) ? m : Object.assign({}, m, sq);
  }
  function mergeRow(cur, incoming, cand) {
    if (cur && cur === incoming) return incoming;
    var base = cur ? Object.assign({}, cur) : {};
    var keepDepth = !!(cur && !isNewerQuote(cand || incoming, cur) && !incoming.stale);
    if (cand && (Object.prototype.hasOwnProperty.call(incoming, "price_source") || Object.prototype.hasOwnProperty.call(incoming, "last")) && !Object.prototype.hasOwnProperty.call(incoming, "stale")) base.stale = false;
    Object.keys(incoming).forEach(function (k) {
      if (keepDepth && (k === "bid_size" || k === "ask_size") && incoming[k] == null && cur[k] != null) return;
      if (!cand || NULLABLE_QUOTE_KEYS[k] || (incoming[k] != null && incoming[k] !== "")) base[k] = incoming[k];
    });
    return base;
  }
  function syncMirror(mirrorMap, changedMap, purgeKeepMap) {
    if (!mirrorMap) return;
    if (purgeKeepMap) Object.keys(mirrorMap).forEach(function (k) { if (!purgeKeepMap[k] && !sharedQuotes[k]) delete mirrorMap[k]; });
    Object.keys(sharedQuotes).forEach(function (k) {
      var cur = mirrorMap[k], sq = sharedQuotes[k];
      if (!cur) { mirrorMap[k] = sq; return; }
      if (!isOlderQuote(sq, cur) && ((changedMap && changedMap[k]) || isNewerQuote(sq, cur)) && cur !== sq) mirrorMap[k] = mergeRow(cur, sq);
    });
  }
  function bumpViewGen() { return ++quoteViewGen; }
  function getViewGen() { return quoteViewGen; }
  function clearQuotes(keepSymbols, mirrorMap) {
    var keep = {};
    (keepSymbols || []).forEach(function (s) { var u = normSym(s); if (u) keep[u] = 1; });
    [sharedQuotes, mirrorMap].forEach(function (map) {
      if (!map) return;
      Object.keys(map).forEach(function (k) {
        if (keep[k]) return;
        var ts = Number((map[k] && map[k].quote_ts) || 0);
        if (ts > 0 && ts > (clearedQuoteTs[k] || 0)) clearedQuoteTs[k] = ts;
        delete map[k];
      });
    });
  }
  function anyFieldDiff(prev, row, keys) {
    if (!prev) return true;
    for (var i = 0; i < keys.length; i += 1) if (prev[keys[i]] !== row[keys[i]]) return true;
    return false;
  }
  function ingestQuotes(bodyOrRows, mirrorMap, precomputed) {
    if (precomputed && precomputed._dtBatch) { syncMirror(mirrorMap, precomputed.changedSymbols, precomputed.purgeKeep); return precomputed; }
    var rowsList = Array.isArray(bodyOrRows) ? bodyOrRows : (bodyOrRows && Array.isArray(bodyOrRows.rows) ? bodyOrRows.rows : []);
    var indicesList = !Array.isArray(bodyOrRows) && bodyOrRows && Array.isArray(bodyOrRows.indices) ? bodyOrRows.indices : [];
    var batchTs = (!Array.isArray(bodyOrRows) && bodyOrRows && Number(bodyOrRows.quote_ts) > 0) ? Number(bodyOrRows.quote_ts) : 0;
    var batchDay = (!Array.isArray(bodyOrRows) && bodyOrRows && bodyOrRows.session && bodyOrRows.session.trade_date) ? String(bodyOrRows.session.trade_date).slice(0, 10) : "";
    if (batchDay && lastTradeDate && batchDay < lastTradeDate) {
      syncMirror(mirrorMap);
      return { flashes: [], anyChanged: false, bboChanged: false, changedSymbols: {}, quotes: sharedQuotes, staleBatch: true, _dtBatch: true };
    }
    var flashes = [], anyChanged = false, bboChanged = false, changedSymbols = {}, purgeKeep = null;
    if (batchDay && lastTradeDate && batchDay > lastTradeDate) {
      purgeKeep = {};
      rowsList.concat(indicesList).forEach(function (r) { var u = r && normSym(r.symbol); if (u) purgeKeep[u] = 1; });
      Object.keys(sharedQuotes).forEach(function (k) { if (!purgeKeep[k]) { delete sharedQuotes[k]; anyChanged = true; changedSymbols[k] = true; } });
    }
    if (batchDay && (!lastTradeDate || batchDay > lastTradeDate)) lastTradeDate = batchDay;
    rowsList.forEach(function (row) {
      if (!row || !row.symbol) return;
      var sym = normSym(row.symbol);
      if (!sym) return;
      var prev = pickPrev(sym, mirrorMap), rowTs = Number(row.quote_ts || batchTs || 0);
      var floorTs = clearedQuoteTs[sym] || 0;
      if (floorTs > 0 && rowTs > 0 && rowTs < floorTs) return;
      var rowCand = { quote_ts: rowTs, last_ts: Number(row.last_ts || 0), stale: row.stale };
      if (prev && isOlderQuote(rowCand, prev)) { if (mirrorMap && !mirrorMap[sym]) mirrorMap[sym] = prev; return; }
      if (floorTs > 0 && rowTs >= floorTs) delete clearedQuoteTs[sym];
      var rowChanged = anyFieldDiff(prev, row, CHG_KEYS), rowBboChanged = anyFieldDiff(prev, row, BBO_KEYS);
      if (rowChanged) anyChanged = true;
      if (rowBboChanged) bboChanged = true;
      if (rowChanged || rowBboChanged) changedSymbols[sym] = true;
      var canFlash = !(!Array.isArray(bodyOrRows) && bodyOrRows && bodyOrRows.session && bodyOrRows.session.closed) && prev && !prev.stale && !row.stale && !prev.prior_close && !row.prior_close && !STATIC_SRC[prev.price_source || ""] && !STATIC_SRC[row.price_source || ""];
      if (canFlash && prev.last != null && row.last != null && Number(prev.last) !== Number(row.last)) flashes.push({ symbol: sym, dir: Number(row.last) > Number(prev.last) ? 1 : -1 });
      var merged = mergeRow(prev, row, rowCand);
      if (rowTs > 0) merged.quote_ts = rowTs;
      merged.symbol = sym;
      sharedQuotes[sym] = merged;
      if (mirrorMap) mirrorMap[sym] = merged;
    });
    indicesList.forEach(function (row) {
      if (!row || !row.symbol) return;
      var sym = normSym(row.symbol);
      if (!sym) return;
      var prevIdx = pickPrev(sym, mirrorMap), idxTs = Number(row.quote_ts || batchTs || 0);
      var floorIdx = clearedQuoteTs[sym] || 0;
      if (floorIdx > 0 && idxTs > 0 && idxTs < floorIdx) return;
      if (prevIdx && isOlderQuote({ quote_ts: idxTs, last_ts: Number(row.last_ts || 0) }, prevIdx)) return;
      if (floorIdx > 0 && idxTs >= floorIdx) delete clearedQuoteTs[sym];
      var idxRow = idxTs > 0 ? Object.assign({}, row, { quote_ts: idxTs }) : row;
      sharedQuotes[sym] = idxRow;
      if (mirrorMap) mirrorMap[sym] = idxRow;
    });
    syncMirror(mirrorMap, changedSymbols, purgeKeep);
    return { flashes: flashes, anyChanged: anyChanged, bboChanged: bboChanged, changedSymbols: changedSymbols, purgeKeep: purgeKeep, quotes: sharedQuotes, _dtBatch: true };
  }

  function getQuote(sym) {
    var key = normSym(sym);
    return key && sharedQuotes[key] ? sharedQuotes[key] : null;
  }

  function getQuotes() {
    return sharedQuotes;
  }

  function ingestMetrics(mapOrRows, mirrorMap) {
    if (Array.isArray(mapOrRows)) {
      mapOrRows.forEach(function (row) {
        if (!row || !row.symbol) return;
        var sym = normSym(row.symbol);
        if (!sym) return;
        sharedMetrics[sym] = row;
        if (mirrorMap) mirrorMap[sym] = row;
      });
    } else if (mapOrRows && typeof mapOrRows === "object") {
      Object.keys(mapOrRows).forEach(function (k) {
        var sym = normSym(k);
        if (!sym || !mapOrRows[k]) return;
        sharedMetrics[sym] = mapOrRows[k];
        if (mirrorMap) mirrorMap[sym] = mapOrRows[k];
      });
    }
    return sharedMetrics;
  }

  function getMetric(sym) {
    var key = normSym(sym);
    return key && sharedMetrics[key] ? sharedMetrics[key] : null;
  }

  function getMetrics() {
    return sharedMetrics;
  }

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

  var CURRENT_TRUNC_V = 2;

  function cloneState(st) {
    return {
      order: Array.isArray(st.order) ? st.order.slice() : [],
      hidden: Array.isArray(st.hidden) ? st.hidden.slice() : [],
      widths: st.widths && typeof st.widths === "object" ? Object.assign({}, st.widths) : {},
      preset: String(st.preset || "standard"),
      trunc_int: !!st.trunc_int,
      trunc_v: CURRENT_TRUNC_V,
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
      trunc_int: pageId === "positions",
      trunc_v: CURRENT_TRUNC_V,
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
    if (!isEmptyUntouchedStd && Array.isArray(raw.order) && raw.order.length && Array.isArray(raw.hidden)) {
      cols.forEach(function (c) { if (c.defaultHidden && !pinned[c.k] && raw.order.indexOf(c.k) < 0 && hidden.indexOf(c.k) < 0) hidden.push(c.k); });
    }
    var widths = {};
    if (raw.widths && typeof raw.widths === "object") {
      Object.keys(raw.widths).forEach(function (k) {
        var n = Number(raw.widths[k]);
        if (known[k] && isFinite(n)) widths[k] = Math.max(44, Math.min(520, Math.round(n)));
      });
    }
    var rawTruncV = Number(raw.trunc_v) || 0;
    var truncVal = (pageId === "positions" && rawTruncV < CURRENT_TRUNC_V)
      ? true
      : (raw.trunc_int === undefined ? def.trunc_int : !!raw.trunc_int);
    return {
      order: order,
      hidden: hidden,
      widths: widths,
      preset: String(raw.preset || def.preset || "standard"),
      trunc_int: truncVal,
      trunc_v: CURRENT_TRUNC_V,
      group_by: pageId === "positions" && raw.group_by === "underlying" ? "underlying" : "flat",
      hide_locked: pageId === "positions" ? (raw.hide_locked === undefined ? true : !!raw.hide_locked) : false,
    };
  }

  function isCustomized(raw, pageId) {
    if (!raw || typeof raw !== "object") return false;
    var defTrunc = pageId === "positions";
    var rawTruncV = Number(raw.trunc_v) || 0;
    var truncCustom = defTrunc
      ? (rawTruncV >= CURRENT_TRUNC_V && raw.trunc_int === false)
      : !!raw.trunc_int;
    return (
      (Array.isArray(raw.order) && raw.order.length > 0) ||
      (Array.isArray(raw.hidden) && raw.hidden.length > 0) ||
      (raw.widths && typeof raw.widths === "object" && Object.keys(raw.widths).length > 0) ||
      (raw.preset && raw.preset !== "standard") ||
      truncCustom ||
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
        if (body.profiles && window.DeskWorkbench && window.DeskWorkbench.applyRemoteProfiles) {
          window.DeskWorkbench.applyRemoteProfiles(body.profiles, schemas, { rebuildDefault: function (pid) { if (!dirtyPages[pid] && (!body.tables[pid] || !isCustomized(body.tables[pid], pid)) && schemas && schemas[pid]) { stateCache[pid] = buildDefaultState(pid, schemas[pid]); emit(pid); } } });
        }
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
          var nextState = normalizeState(pid, remote, schema);
          var same = !!(stateCache[pid] && JSON.stringify(stateCache[pid]) === JSON.stringify(nextState));
          stateCache[pid] = nextState;
          saveLS(STORAGE_PREFIX + pid, stateCache[pid]);
          if (!same) emit(pid);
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
      var dTok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
      window.fetch("/api/desk-tables/" + encodeURIComponent(pageId), {
        method: "PUT",
        credentials: "same-origin",
        headers: dTok ? { "Content-Type": "application/json", Accept: "application/json", "X-CSRF-Token": dTok } : { "Content-Type": "application/json", Accept: "application/json" },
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
      var rTok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
      window.fetch("/api/desk-tables/" + encodeURIComponent(pageId) + "/reset", {
        method: "POST",
        credentials: "same-origin",
        headers: rTok ? { Accept: "application/json", "X-CSRF-Token": rTok } : { Accept: "application/json" },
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
    var rightCol = opts.rightCol || null;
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
    }).join("");
    if (rightCol) {
      var rw = Number(rightCol.w) || 140;
      sum += rw;
      var rCls = rightCol.cls || "l picks-act";
      html += '<th data-k="' + esc(rightCol.k || "act") + '" class="' + esc(rCls) + '" style="width:' + rw + "px;min-width:" + rw + 'px">' + esc(rightCol.t || "交易") + "</th>";
    }
    html += "</tr>";
    if (opts.tableEl && opts.tableEl.style) {
      opts.tableEl.style.width = sum + "px";
    }
    return html;
  }

  function renderBodyHtml(rows, cols, state, opts) {
    opts = opts || {};
    var widthFn = typeof opts.colWidth === "function" ? opts.colWidth : null;
    var styleFn = typeof opts.colStyle === "function" ? opts.colStyle : null;
    var renderCell = typeof opts.renderCell === "function" ? opts.renderCell : null;
    var rowAttrsFn = typeof opts.rowAttrs === "function" ? opts.rowAttrs : null;
    var rightCol = opts.rightCol || null;
    return (rows || []).map(function (row, idx) {
      var leftOff = 0;
      var attrs = rowAttrsFn ? (rowAttrsFn(row, idx) || {}) : {};
      var attrBits = [];
      if (attrs.symbol != null && attrs.symbol !== "") attrBits.push('data-symbol="' + esc(attrs.symbol) + '"');
      if (attrs.rowKey) attrBits.push('data-row-key="' + esc(attrs.rowKey) + '"');
      if (attrs.isOption) attrBits.push('data-opt="1"');
      if (attrs.className) attrBits.push('class="' + esc(attrs.className) + '"');
      var cellsHtml = (cols || []).map(function (col) {
        var w = colWidth(col, state, widthFn);
        var style = styleFn
          ? styleFn(col, leftOff, w)
          : "width:" + w + "px;min-width:" + w + "px" + (col.stk ? ";left:" + leftOff + "px" : "");
        if (col.stk) leftOff += w;
        var cell = renderCell ? renderCell(row, col, w, style) : null;
        var cls = [];
        if (col.l) cls.push("l");
        else cls.push("num");
        if (col.stk) cls.push("stk", "s" + col.stk);
        if (cell && cell.extraCls) cls.push(cell.extraCls);
        var inner = cell && typeof cell === "object" ? (cell.html != null ? cell.html : "") : (cell != null ? String(cell) : "");
        return '<td data-k="' + esc(col.k) + '"' + (cls.length ? ' class="' + cls.join(" ") + '"' : "") + ' style="' + style + '">' + inner + "</td>";
      }).join("");
      var rightHtml = "";
      if (rightCol) {
        var rw = Number(rightCol.w) || 140;
        var rCls = rightCol.cls || "l picks-act";
        var rInner = typeof rightCol.html === "function" ? rightCol.html(row, idx) : "";
        rightHtml = '<td data-k="' + esc(rightCol.k || "act") + '" class="' + esc(rCls) + '" style="width:' + rw + "px;min-width:" + rw + 'px">' + rInner + "</td>";
      }
      return "<tr" + (attrBits.length ? " " + attrBits.join(" ") : "") + ">" + cellsHtml + rightHtml + "</tr>";
    }).join("");
  }

  function flashPriceCell(tbodySelector, symbol, dir) {
    if (typeof document === "undefined" || !symbol) return;
    var sym = normSym(symbol);
    var sel = tbodySelector + ' tr[data-symbol="' + sym + '"]:not(.tot):not(.grp-parent):not([data-opt="1"]) td[data-k="last"]';
    var nodes = document.querySelectorAll ? document.querySelectorAll(sel) : null;
    if ((!nodes || !nodes.length) && document.querySelector) {
      var single = document.querySelector(tbodySelector + ' tr[data-symbol="' + sym + '"] td[data-k="last"]');
      if (single) nodes = [single];
    }
    if (!nodes || !nodes.length) return;
    for (var i = 0; i < nodes.length; i += 1) {
      var td = nodes[i];
      if (!td || !td.classList) continue;
      td.classList.remove("td-flash-up", "td-flash-down");
      void td.offsetWidth;
      td.classList.add(dir > 0 ? "td-flash-up" : "td-flash-down");
    }
  }

  function cellClsOf(value) {
    if (value == null || value === "" || isNaN(Number(value))) return "";
    var n = Number(value);
    if (n > 0) return "up";
    if (n < 0) return "down";
    return "";
  }

  function cellPriceTone(q) {
    q = q || {};
    if (q.stale || q.prior_close || q.price_source === "stale_cache" || q.price_source === "stale_quote" || q.frozen) return "dly";
    var tone = cellClsOf(q.pct);
    if (q.delayed) tone = (tone + " dly").trim();
    return tone;
  }

  function cellFmtNum(value, digits) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.fmtFixed) {
      return window.DeskCore.fmtFixed(value, digits);
    }
    if (value == null || value === "" || isNaN(Number(value))) return MISSING;
    return Number(value).toFixed(digits);
  }

  function cellFmtPct(value) {
    if (value == null || value === "" || isNaN(Number(value))) return MISSING;
    var n = Math.round(Number(value) * 100) / 100;
    if (n === 0) return "0.00%";
    return (n > 0 ? "+" : "-") + Math.abs(n).toFixed(2) + "%";
  }

  function cellFmtChg(value) {
    if (value == null || value === "" || isNaN(Number(value))) return MISSING;
    var n = Number(value);
    var body = Math.abs(n).toFixed(2);
    if (n > 0) return "+" + body;
    if (n < 0) return "-" + body;
    return body;
  }

  function cellFmtVol(value) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.fmtVol) {
      return window.DeskCore.fmtVol(value);
    }
    if (value == null || value === "" || isNaN(Number(value))) return MISSING;
    var n = Number(value);
    if (n >= 1e8) return (n / 1e8).toFixed(2) + " 亿";
    if (n >= 1e4) return (n / 1e4).toFixed(2) + " 万";
    return String(Math.round(n));
  }

  function formatClockTz(tsSec, tz) {
    try {
      return new Intl.DateTimeFormat("en-GB", { timeZone: tz, hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false }).format(new Date(Number(tsSec) * 1000));
    } catch (err) { return ""; }
  }

  function quotePriceTip(q) {
    if (!q || q.last == null || q.last === "" || isNaN(Number(q.last))) return "待获取实时报价";
    var src = String(q.price_source || ""), dt = String(q.price_date || "");
    if (src === "stale_cache") return "离线日 K 缓存" + (dt ? " · " + dt : "") + "（断线）";
    if (src === "stale_quote") return "断线前收盘报价" + (dt ? " · " + dt : "");
    if (src === "bar_close" || src === "ib_close" || /收盘$/.test(String(q.label || ""))) return "官方收盘" + (dt ? " · " + dt : "") + (q.frozen ? "（冻结）" : "");
    var ts = Number(q.last_ts || 0);
    if (ts > 0) {
      var et = formatClockTz(ts, "America/New_York"), hkt = formatClockTz(ts, "Asia/Hong_Kong");
      return [(q.label ? q.label + "成交" : "成交") + (q.delayed ? "（延时）" : ""), dt, (et && hkt ? "美东 " + et + " / 香港 " + hkt : "")].filter(Boolean).join(" · ");
    }
    return (q.label || "报价") + (q.delayed ? "（延时）" : (q.frozen ? "（冻结）" : ""));
  }

  function cellFmtPriceWithSession(q, fallbackPx) {
    if (q && q.last != null && q.last !== "" && !isNaN(Number(q.last))) {
      var showTag = (!q.stale || q.price_source === "stale_cache" || q.price_source === "stale_quote" || q.price_source === "bar_close" || q.price_source === "ib_close" || q.prior_close) && q.label && q.label !== "盘中";
      var tag = showTag ? " " + q.label : "";
      return cellFmtNum(q.last, 2) + tag;
    }
    if (fallbackPx != null && fallbackPx !== "" && isFinite(Number(fallbackPx))) {
      return cellFmtNum(fallbackPx, 2);
    }
    return MISSING;
  }

  function cellDerived(sym, key, m, q) {
    m = m || getMetric(sym) || {};
    q = q || getQuote(sym) || {};
    if (key === "turn") {
      if (q.vol == null || !m.shares) return null;
      return Number(q.vol) / Number(m.shares) * 100;
    }
    if (key === "vr") {
      if (q.vol == null || !m.avg_vol) return null;
      return Number(q.vol) / Number(m.avg_vol);
    }
    if (key === "cap") {
      if (m.mcap) return Number(m.mcap);
      if (q.last != null && m.shares) return Number(q.last) * Number(m.shares);
      return null;
    }
    if (key === "iv") {
      if (q.iv != null && q.iv !== "" && !isNaN(Number(q.iv))) return Number(q.iv);
      if (m.iv != null && m.iv !== "" && !isNaN(Number(m.iv))) return Number(m.iv);
      return null;
    }
    return null;
  }

  function sharedMarketCell(sym, key, m, q) {
    m = m || getMetric(sym) || {};
    q = q || getQuote(sym) || {};
    var sessMap = { prePct: "pre_pct", preChg: "pre_chg", postPct: "post_pct", postChg: "post_chg", nightPct: "night_pct", nightChg: "night_chg" };
    if (key === "last") return { text: cellFmtPriceWithSession(q, null), cls: cellPriceTone(q), sortVal: q.last == null ? null : Number(q.last) };
    if (key === "pct") return { text: cellFmtPct(q.pct), cls: cellPriceTone(q), sortVal: q.pct == null ? null : Number(q.pct) };
    if (key === "chg") return { text: cellFmtChg(q.chg), cls: cellPriceTone(q), sortVal: q.chg == null ? null : Number(q.chg) };
    if (key === "vol") return { text: cellFmtVol(q.vol), cls: "", sortVal: q.vol == null ? null : Number(q.vol) };
    if (key === "amt") return { text: cellFmtVol(q.amt), cls: "", sortVal: q.amt == null ? null : Number(q.amt) };
    if (key === "high" || key === "low" || key === "open" || key === "prev" || key === "pre" || key === "post" || key === "night") {
      return { text: q[key] == null ? MISSING : cellFmtNum(q[key], 2), cls: "", sortVal: q[key] == null ? null : Number(q[key]) };
    }
    if (sessMap[key]) {
      var sv = q[sessMap[key]];
      var isPct = key.slice(-3) === "Pct";
      return { text: isPct ? cellFmtPct(sv) : cellFmtChg(sv), cls: cellClsOf(sv), sortVal: sv == null ? null : Number(sv) };
    }
    if (key === "turn") {
      var tv = cellDerived(sym, "turn", m, q);
      return { text: tv == null ? MISSING : cellFmtNum(tv, 2) + "%", cls: "", sortVal: tv };
    }
    if (key === "vr") {
      var vrv = cellDerived(sym, "vr", m, q);
      return { text: vrv == null ? MISSING : cellFmtNum(vrv, 2), cls: "", sortVal: vrv };
    }
    if (key === "cap") {
      var capv = cellDerived(sym, "cap", m, q);
      return { text: capv == null ? MISSING : cellFmtVol(capv), cls: "", sortVal: capv };
    }
    if (key === "pe") return { text: m.pe == null ? MISSING : cellFmtNum(m.pe, 2), cls: "", sortVal: m.pe == null ? null : Number(m.pe) };
    if (key === "pb") return { text: m.pb == null || Number(m.pb) <= 0 ? MISSING : cellFmtNum(m.pb, 2), cls: "", sortVal: m.pb == null ? null : Number(m.pb) };
    if (key === "dy") return { text: m.dy == null || Number(m.dy) < 0 ? MISSING : cellFmtNum(m.dy, 2) + "%", cls: "", sortVal: m.dy == null ? null : Number(m.dy) };
    if (key === "iv") {
      var ivv = cellDerived(sym, "iv", m, q);
      return { text: ivv == null ? MISSING : cellFmtNum(ivv, 1) + "%", cls: "", sortVal: ivv };
    }
    if (key === "iv_rank") return { text: m.iv_rank == null ? MISSING : cellFmtNum(m.iv_rank, 0) + "%", cls: "", sortVal: m.iv_rank == null ? null : Number(m.iv_rank) };
    if (key === "adr20" || key === "atr20") return { text: m[key] == null ? MISSING : cellFmtNum(m[key], 2) + "%", cls: "", sortVal: m[key] == null ? null : Number(m[key]) };
    if (key === "rvol") return { text: m.rvol == null ? MISSING : cellFmtNum(m.rvol, 2) + "x", cls: "", sortVal: m.rvol == null ? null : Number(m.rvol) };
    if (key === "rs") return { text: m.rs == null ? MISSING : String(Math.round(Number(m.rs))), cls: "", sortVal: m.rs == null ? null : Number(m.rs) };
    if (key === "adv_usd") return { text: cellFmtVol(m.adv_usd), cls: "", sortVal: m.adv_usd == null ? null : Number(m.adv_usd) };
    if (key === "liq_score") return { text: m.liq_score == null ? MISSING : String(Math.round(Number(m.liq_score))), cls: "", sortVal: m.liq_score == null ? null : Number(m.liq_score) };
    if (key === "spread_pct") {
      if (m.spread_pct == null || m.spread_pct === "" || isNaN(Number(m.spread_pct))) return { text: MISSING, cls: "", sortVal: null };
      var sp = Number(m.spread_pct);
      return { text: (sp < 0.1 ? cellFmtNum(sp, 3) : cellFmtNum(sp, 2)) + "%", cls: "", sortVal: sp };
    }
    return { text: MISSING, cls: "", sortVal: null };
  }

  function tradeActionsHtml(mode, opts) {
    opts = opts || {};
    var isPos = mode === "positions";
    if (isPos && (!opts.row || opts.row.is_total)) return "";
    var rawSym = String(isPos ? (opts.symbol || (opts.row && opts.row.symbol)) : (opts.symbol == null ? "" : opts.symbol)).trim();
    var sym = esc(normSym(rawSym));
    if (isPos && !sym) return "";
    var isStar = !!opts.followed, starTitle = isStar ? "取消关注" : "加入关注";
    var starAttr = isPos ? ('data-bstar="' + sym + '"') : ('data-follow-toggle="' + esc(rawSym) + '"');
    var starBtn = '<button type="button" class="row-star' + (isStar ? " on" : "") + '" ' + starAttr +
      ' title="' + starTitle + '" aria-label="' + starTitle + '">' + (isStar ? "★" : "☆") + "</button>";
    var mvKey = isPos ? esc(opts.moveKey || "") : sym;
    var showMove = isPos ? (opts.showMove !== false && !!mvKey) : !!opts.showMove;
    var mvUpAttr = isPos ? ('data-pos-move="-1" data-pos-mv="' + mvKey + '"') : ('data-follow-move="-1" data-mv-sym="' + sym + '"');
    var mvDnAttr = isPos ? ('data-pos-move="1" data-pos-mv="' + mvKey + '"') : ('data-follow-move="1" data-mv-sym="' + sym + '"');
    var mvBtns = showMove ? ('<span class="picks-mv"><button type="button" class="row-mv" ' + mvUpAttr + ' title="上移">↑</button><button type="button" class="row-mv" ' + mvDnAttr + ' title="下移">↓</button></span>') : "";
    return '<span class="pos-acts">' + starBtn + mvBtns + "</span>";
  }

  var CELLS_API = {
    clsOf: cellClsOf,
    priceTone: cellPriceTone,
    fmtNum: cellFmtNum,
    fmtPct: cellFmtPct,
    fmtChg: cellFmtChg,
    fmtVol: cellFmtVol,
    fmtPriceWithSession: cellFmtPriceWithSession,
    quotePriceTip: quotePriceTip,
    derived: cellDerived,
    sharedMarketCell: sharedMarketCell,
    tradeActionsHtml: tradeActionsHtml,
  };

  function defaultTieKey(row) {
    if (!row) return "";
    var sym = normSym(row.symbol || "");
    var st = row.strike != null && row.strike !== "" ? String(Number(row.strike)) : "";
    var id = row.ib_order_id || row.perm_id || row.con_id || row.exec_id || "";
    return sym + "|" + (row.sec_type || "") + "|" + String(row.expiry || "").replace(/-/g, "") + "|" + st + "|" + id;
  }

  function cmpTie(a, b, tieKeyFn) {
    var ka = tieKeyFn ? tieKeyFn(a) : defaultTieKey(a);
    var kb = tieKeyFn ? tieKeyFn(b) : defaultTieKey(b);
    return ka < kb ? -1 : (ka > kb ? 1 : 0);
  }

  function sortRows(rows, col, st, tieKeyFn) {
    if (!col || !st || !st.dir) return (rows || []).slice();
    var dir = st.dir;
    var isAbs = st.mode === "abs";
    return (rows || []).slice().sort(function (a, b) {
      var av = col.sort ? col.sort(a) : a[col.k];
      var bv = col.sort ? col.sort(b) : b[col.k];
      var an = av == null || av === "" || (typeof av === "number" && !isFinite(av));
      var bn = bv == null || bv === "" || (typeof bv === "number" && !isFinite(bv));
      if (an && bn) return cmpTie(a, b, tieKeyFn);
      if (an) return 1;
      if (bn) return -1;
      var cmp = 0;
      if (typeof av === "number" && typeof bv === "number") {
        var na = isAbs ? Math.abs(av) : av;
        var nb = isAbs ? Math.abs(bv) : bv;
        cmp = (na - nb) * dir;
      } else {
        cmp = String(av).localeCompare(String(bv)) * dir;
      }
      return cmp !== 0 ? cmp : cmpTie(a, b, tieKeyFn);
    });
  }

  function truncZero(n) {
    return n < 0 ? Math.ceil(n) : Math.floor(n);
  }

  function fmtQty(value, truncInt) {
    var n = Number(value);
    if (value == null || value === "" || !isFinite(n)) return { html: MISSING, raw: "" };
    var clean = Math.round(n * 1e8) / 1e8;
    if (Math.abs(clean) < 1e-8) clean = 0;
    var exact = Math.abs(clean - Math.round(clean)) < 1e-6
      ? Math.round(clean).toLocaleString("en-US")
      : (Math.round(clean * 10000) / 10000).toLocaleString("en-US", { maximumFractionDigits: 4 });
    if (!truncInt) return { html: esc(exact), raw: exact };
    var t = truncZero(clean);
    if (t === 0) t = 0;
    var intText = t === 0 ? "0" : t.toLocaleString("en-US");
    if (Math.abs(clean - t) < 1e-6) return { html: esc(intText), raw: exact };
    return {
      html: '<span class="trunc-num" data-tip="精确值 ' + esc(exact) + '">' + esc(intText) + "</span>",
      raw: exact,
    };
  }

  function fmtMoney(value, truncInt, signed, opts) {
    var dc = typeof window !== "undefined" ? window.DeskCore : null;
    var o = Object.assign({ trunc: !!truncInt, signed: !!signed }, opts || {});
    if (dc && dc.fmtTruncMoneyParts && dc.fmtTruncMoneyHtml) {
      var p = dc.fmtTruncMoneyParts(value, o);
      return { html: dc.fmtTruncMoneyHtml(value, o), raw: p.exact, hasFrac: p.hasFrac, tone: p.tone };
    }
    var n = Number(value);
    if (value == null || value === "" || !isFinite(n)) return { html: MISSING, raw: "", hasFrac: false, tone: "" };
    var clean = Math.round(n * 1e8) / 1e8;
    if (Math.abs(clean) < 1e-8) clean = 0;
    if (Math.abs(clean - Math.round(clean)) < 1e-6) clean = Math.round(clean);
    var maxDig = Math.abs(clean * 100 - Math.round(clean * 100)) > 1e-4 ? 4 : 2;
    var absExact = Math.abs(clean).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: maxDig });
    var exact = clean < 0 ? "-" + absExact : (signed && clean > 0 ? "+" + absExact : absExact);
    var t = truncZero(clean);
    if (t === 0) t = 0;
    var hasFrac = !!truncInt && Math.abs(clean - t) >= 1e-6;
    var shown = !truncInt ? exact : (t === 0 ? "0" : (t < 0 ? "-" : (signed && t > 0 ? "+" : "")) + Math.abs(t).toLocaleString("en-US"));
    var toneVal = (!!truncInt && t === 0) ? "" : (clean > 0 ? "up" : (clean < 0 ? "down" : ""));
    var clsList = [o.cls || "", (o.autoTone && toneVal) ? toneVal : "", hasFrac ? "trunc-num" : ""].filter(Boolean).join(" ");
    var tip = o.tipText || (hasFrac ? ((o.tipPrefix != null ? o.tipPrefix : "精确值 ") + exact + (o.tipSuffix || "")) : "");
    var html = (!clsList && !tip) ? esc(shown) : "<span" + (clsList ? ' class="' + esc(clsList) + '"' : "") + (tip ? ' data-tip="' + esc(tip) + '"' : "") + ">" + esc(shown) + "</span>";
    return { html: html, raw: exact, hasFrac: hasFrac, tone: toneVal };
  }

  function fmtWeightBar(weightRatio) {
    var n = Number(weightRatio);
    if (weightRatio == null || weightRatio === "" || !isFinite(n)) return MISSING;
    var pctVal = n * 100;
    var barW = Math.max(0, Math.min(100, Math.abs(pctVal)));
    var text = (pctVal > 0 ? "+" : (pctVal < 0 ? "-" : "")) + Math.abs(pctVal).toFixed(2) + "%";
    return '<div class="wt-cell"><span class="wt-bar" style="width:' + barW.toFixed(1) + '%"></span><span class="wt-tx num">' + esc(text) + "</span></div>";
  }

  function listenPointerDrag(onMove, onEnd) {
    function move(ev) { onMove(ev); }
    function end(ev) {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", end);
      window.removeEventListener("pointercancel", end);
      onEnd(ev);
    }
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", end);
    window.addEventListener("pointercancel", end);
  }

  function groupBucketHtml(list, headFn, rowFn) {
    var groups = [], byGrp = {};
    list.forEach(function (c) {
      var g = c.group || "常规";
      if (!byGrp[g]) { byGrp[g] = []; groups.push(g); }
      byGrp[g].push(c);
    });
    return groups.map(function (g) {
      return '<div class="dt-grp">' + headFn(g) + byGrp[g].map(rowFn).join("") + "</div>";
    }).join("");
  }

  function modalSwitchesFor(pageId, schema) {
    if (Array.isArray(schema && schema.switches)) return schema.switches;
    if (pageId === "positions") {
      return [
        { key: "trunc_int", attr: "data-dt-trunc", label: "总额取整", checked: function (st) { return !!st.trunc_int; }, patch: function (on) { return { trunc_int: on, trunc_v: CURRENT_TRUNC_V }; } },
        { key: "group_by", attr: "data-dt-group", label: "按标的聚合", checked: function (st) { return st.group_by === "underlying"; }, patch: function (on) { return { group_by: on ? "underlying" : "flat" }; } },
        { key: "hide_locked", attr: "data-dt-locked", label: "隐藏未解禁", checked: function (st) { return st.hide_locked !== false; }, patch: function (on) { return { hide_locked: on }; } },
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
      if (typeof window !== "undefined" && window.addEventListener) {
        window.addEventListener("hashchange", closeConfigModal);
      }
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
          return String(c.t || "").toLowerCase().indexOf(q) >= 0 || String(c.k || "").toLowerCase().indexOf(q) >= 0 || String(c.group || "").toLowerCase().indexOf(q) >= 0;
        });
        html = !filtered.length ? ('<div class="dt-empty">未找到匹配「' + esc(stateObj.query) + "」的列</div>") : groupBucketHtml(filtered, function (g) {
          return '<div class="dt-gt">' + esc(g) + "</div>";
        }, function (c) {
          var locked = !!(c.pin || c.stk);
          return rowMarkup(c, { checked: locked || !hiddenMap[c.k], movable: false, draggable: false, showGroup: false });
        });
      } else {
        var movableVis = visList.filter(function (c) { return !(c.pin || c.stk); });
        html += '<div class="dt-sec"><div class="dt-sec-h"><span>已显示列（' + visList.length + '）</span><span class="dt-sec-sub">可跨组拖拽或 ↑↓ 调序</span></div>'
          + visList.map(function (c) {
            var locked = !!(c.pin || c.stk), mIdx = locked ? -1 : movableVis.indexOf(c);
            return rowMarkup(c, { checked: true, movable: !locked, draggable: !locked, showGroup: true, upDis: mIdx <= 0, dnDis: mIdx < 0 || mIdx >= movableVis.length - 1 });
          }).join("") + "</div>";
        if (hidList.length) {
          html += '<div class="dt-sec"><div class="dt-sec-h"><span>可添加列（' + hidList.length + '）</span><span class="dt-sec-sub">勾选加入表格</span></div>'
            + groupBucketHtml(hidList, function (g) {
              return '<div class="dt-gt"><span>' + esc(g) + '</span><button type="button" class="dt-grp-btn" data-dt-grp-show="' + esc(g) + '">全显</button></div>';
            }, function (c) {
              return rowMarkup(c, { checked: false, movable: false, draggable: false, showGroup: false });
            }) + "</div>";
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
      listenPointerDrag(function (moveEv) {
        var hit = document.elementFromPoint ? document.elementFromPoint(moveEv.clientX, moveEv.clientY) : null;
        var cand = hit && hit.closest ? hit.closest("#desk-col-modal [data-dt-row]") : null;
        if (!cand || cand === srcRow || cand.classList.contains("is-lock")) { clearOver(); return; }
        if (cand !== overRow) { clearOver(); overRow = cand; if (overRow.classList) overRow.classList.add("is-over"); }
      }, function () {
        if (srcRow && srcRow.classList) srcRow.classList.remove("is-dragging");
        var toKey = overRow ? overRow.getAttribute("data-dt-row") : "";
        clearOver();
        if (toKey && toKey !== fromKey) applyColMove(fromKey, toKey);
      });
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
    var total = 0;
    theadEl.querySelectorAll("th[data-k]").forEach(function (item) {
      total += item.getBoundingClientRect ? item.getBoundingClientRect().width : (parseFloat(item.style.width) || 100);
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
        listenPointerDrag(function (ev) {
          var w = Math.max(44, Math.min(520, Math.round(startW + (ev.clientX - startX))));
          rth.style.width = w + "px"; rth.style.minWidth = w + "px";
          syncBodyColumnWidth(theadEl, rkey, w);
        }, function (ev) {
          var w = Math.max(44, Math.min(520, Math.round(startW + (ev.clientX - startX))));
          var st = getState(pageId, schema), widths = Object.assign({}, st.widths);
          widths[rkey] = w; suppressClick = true; setTimeout(function () { suppressClick = false; }, 60);
          var next = setState(pageId, { widths: widths }, schema);
          if (opts.onChange) opts.onChange(next);
        });
        return;
      }

      // 2) 表头拖拽换序
      var th = event.target && event.target.closest ? event.target.closest("th[data-k]") : null;
      if (!th || th.classList.contains("stk") || th.getAttribute("data-k") === "act") return;
      var drag = { k: th.getAttribute("data-k"), x: event.clientX, on: false, over: null, side: "l" };
      function clearDrop() {
        if (drag.over && drag.over.classList) drag.over.classList.remove("dt-th-drop-l", "dt-th-drop-r");
        drag.over = null;
      }
      listenPointerDrag(function (ev) {
        if (!drag.on && Math.abs(ev.clientX - drag.x) > 6) { drag.on = true; if (th.classList) th.classList.add("dt-th-drag"); }
        if (!drag.on || !document.elementFromPoint) return;
        var hit = document.elementFromPoint(ev.clientX, ev.clientY);
        var cand = hit && hit.closest ? hit.closest("th[data-k]") : null;
        if (!cand || cand === th || cand.classList.contains("stk") || cand.getAttribute("data-k") === "act") { clearDrop(); return; }
        var rect = cand.getBoundingClientRect ? cand.getBoundingClientRect() : null;
        var side = rect && ev.clientX > rect.left + rect.width / 2 ? "r" : "l";
        if (cand !== drag.over || side !== drag.side) {
          clearDrop(); drag.over = cand; drag.side = side;
          if (cand.classList) cand.classList.add(side === "r" ? "dt-th-drop-r" : "dt-th-drop-l");
        }
      }, function (ev) {
        if (th.classList) th.classList.remove("dt-th-drag");
        clearDrop();
        if (!drag.on) return;
        var hit = document.elementFromPoint ? document.elementFromPoint(ev.clientX, ev.clientY) : null;
        var targetTh = hit && hit.closest ? hit.closest("th[data-k]") : null;
        if (!targetTh || targetTh.classList.contains("stk") || targetTh.getAttribute("data-k") === "act") return;
        var toKey = targetTh.getAttribute("data-k");
        if (!toKey || toKey === drag.k) return;
        var st = getState(pageId, schema);
        var ord = orderedColumns(schema.columns || [], st).map(function (c) { return c.k; });
        var from = ord.indexOf(drag.k), to = ord.indexOf(toKey);
        if (from < 0 || to < 0 || from === to) return;
        ord.splice(to, 0, ord.splice(from, 1)[0]);
        suppressClick = true; setTimeout(function () { suppressClick = false; }, 60);
        var next = setState(pageId, { order: ord, preset: "custom" }, schema);
        if (opts.onChange) opts.onChange(next);
      });
    });

    theadEl.addEventListener("click", function (event) {
      if (suppressClick) return;
      if (event.target && event.target.classList && event.target.classList.contains("rz")) return;
      var th = event.target && event.target.closest ? event.target.closest("th[data-k]") : null;
      if (!th || th.getAttribute("data-k") === "act") return;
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
    register: register, getState: getState, setState: setState, resetState: resetState,
    applyPreset: applyPreset, subscribe: subscribe, orderedColumns: orderedColumns,
    visibleColumns: visibleColumns, nextSortState: nextSortState, sortIndicator: sortIndicator,
    ariaSort: ariaSort, colWidth: colWidth, renderHeaderHtml: renderHeaderHtml,
    renderBodyHtml: renderBodyHtml, flashPriceCell: flashPriceCell, ingestQuotes: ingestQuotes,
    clearQuotes: clearQuotes, bumpViewGen: bumpViewGen, getViewGen: getViewGen,
    getQuote: getQuote, getQuotes: getQuotes, ingestMetrics: ingestMetrics,
    getMetric: getMetric, getMetrics: getMetrics, cells: CELLS_API, sortRows: sortRows,
    fmtQty: fmtQty, fmtMoney: fmtMoney, fmtWeightBar: fmtWeightBar,
    openConfigModal: openConfigModal, closeConfigModal: closeConfigModal,
    bindHeaderInteractions: bindHeaderInteractions, exportCsv: exportCsv,
  };
})();
