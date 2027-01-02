/* 持仓正股买卖双边保证金比例列（window.DeskMargin）。
   GET 纯读缓存，POST /refresh 经 CSRF 触发后台限流探测；切离页面立即中止请求与定时器。 */
(function (global) {
  "use strict";

  var MISSING = "--";
  var items = {};
  var active = false;
  var seq = 0;
  var ctrl = null;
  var pollTimer = null;
  var refreshTimer = null;
  var lastKey = "";
  var rerenderFn = null;
  var getPosFn = null;
  var visBound = false;

  function esc(value) {
    if (global.DeskCore && global.DeskCore.esc) return global.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function cleanSym(raw) {
    if (global.DeskCore && global.DeskCore.cleanSymbol) return global.DeskCore.cleanSymbol(raw);
    var s = String(raw || "").trim().toUpperCase().replace(/ /g, ".");
    return /^[A-Z][A-Z0-9.]{0,14}$/.test(s) ? s : "";
  }

  function csrfToken() {
    var doc = global.document;
    var meta = doc && doc.querySelector ? doc.querySelector('meta[name="ibkr-csrf"]') : null;
    return (meta && meta.getAttribute && meta.getAttribute("content")) || "";
  }

  function clearTimers() {
    if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
    if (refreshTimer) { clearTimeout(refreshTimer); refreshTimer = null; }
  }

  function abortInFlight() {
    if (ctrl) {
      try { ctrl.abort(); } catch (_e) {}
      ctrl = null;
    }
  }

  function isVisible() {
    var doc = global.document;
    return !doc || !doc.visibilityState || doc.visibilityState === "visible";
  }

  function extractStkKey(positions) {
    if (!Array.isArray(positions)) return { syms: [], fp: "" };
    var map = {};
    for (var i = 0; i < positions.length; i += 1) {
      var r = positions[i];
      if (!r || r.is_total || r._isGroup) continue;
      if (String(r.sec_type || "STK").toUpperCase() !== "STK") continue;
      var q = Number(r.qty || 0);
      if (!isFinite(q) || Math.abs(q) <= 1e-9) continue;
      var s = cleanSym(r.symbol);
      if (!s) continue;
      map[s] = (map[s] || 0) + q;
    }
    var syms = Object.keys(map).sort();
    var fp = syms.map(function (s) { return s + ":" + (map[s] > 0 ? "1" : "-1"); }).join(",");
    return { syms: syms, fp: fp };
  }

  function mergeItems(nextItems) {
    if (!nextItems || typeof nextItems !== "object") return false;
    var changed = false;
    Object.keys(nextItems).forEach(function (sym) {
      var next = nextItems[sym];
      var prev = items[sym];
      var nextSig = JSON.stringify(next || null);
      var prevSig = JSON.stringify(prev || null);
      if (nextSig !== prevSig) {
        items[sym] = next;
        changed = true;
      }
    });
    return changed;
  }

  function scheduleNext(sec, syms, allowPost) {
    clearTimers();
    if (!active || !isVisible() || !syms.length) return;
    var delayMs = Math.max(1500, Math.min(310000, Number(sec || 300) * 1000));
    refreshTimer = setTimeout(function () {
      refreshTimer = null;
      if (active && isVisible()) pull(syms, allowPost);
    }, delayMs);
  }

  function triggerPostRefresh(syms, mySeq, signal) {
    if (typeof fetch !== "function" || !syms.length) return Promise.resolve(null);
    var headers = { "Content-Type": "application/json", Accept: "application/json" };
    var tok = csrfToken();
    if (tok) headers["X-CSRF-Token"] = tok;
    return fetch("/api/positions/margin-pct/refresh", {
      method: "POST",
      credentials: "same-origin",
      headers: headers,
      body: JSON.stringify(syms.length > 60 ? {} : { symbols: syms }),
      signal: signal,
    })
      .then(function (r) { return r && r.ok ? r.json() : null; })
      .then(function (data) {
        if (!active || mySeq !== seq || !data || !data.ok) return null;
        if (mergeItems(data.items) && rerenderFn) rerenderFn();
        return data;
      })
      .catch(function () { return null; });
  }

  function pull(syms, allowPost, retryCount) {
    if (!active || !syms || !syms.length || typeof fetch !== "function") return;
    var tries = Number(retryCount || 0);
    var mySeq = ++seq;
    abortInFlight();
    clearTimers();
    ctrl = global.AbortController ? new global.AbortController() : null;
    var signal = ctrl ? ctrl.signal : undefined;
    var url = syms.length > 60 ? "/api/positions/margin-pct" : ("/api/positions/margin-pct?symbols=" + encodeURIComponent(syms.join(",")));
    fetch(url, { credentials: "same-origin", headers: { Accept: "application/json" }, signal: signal })
      .then(function (r) { return r && r.ok ? r.json() : null; })
      .then(function (data) {
        if (!active || mySeq !== seq || !data || !data.ok) return;
        if (mergeItems(data.items) && rerenderFn) rerenderFn();
        var pending = Array.isArray(data.pending) ? data.pending : [];
        if (pending.length && data.ready) {
          var after = allowPost ? triggerPostRefresh(pending, mySeq, signal) : Promise.resolve(null);
          after.then(function () {
            if (!active || mySeq !== seq || !isVisible()) return;
            if (tries < 6) {
              pollTimer = setTimeout(function () {
                pollTimer = null;
                if (active && isVisible()) pull(syms, false, tries + 1);
              }, 2000);
            } else {
              scheduleNext(data.next_refresh_sec || 30, syms, true);
            }
          });
        } else {
          scheduleNext(data.next_refresh_sec || 300, syms, true);
        }
      })
      .catch(function () {});
  }

  function onVisibility() {
    if (!active) return;
    if (!isVisible()) {
      clearTimers();
      abortInFlight();
      return;
    }
    var cur = extractStkKey(getPosFn ? getPosFn() : []);
    if (cur.syms.length) pull(cur.syms, true, 0);
  }

  function onOpen(getPositions, rerenderBody) {
    active = true;
    getPosFn = typeof getPositions === "function" ? getPositions : null;
    rerenderFn = typeof rerenderBody === "function" ? rerenderBody : null;
    lastKey = "";
    if (!visBound && global.document && global.document.addEventListener) {
      visBound = true;
      global.document.addEventListener("visibilitychange", onVisibility);
    }
    var cur = extractStkKey(getPosFn ? getPosFn() : []);
    lastKey = cur.fp;
    if (cur.syms.length && isVisible()) pull(cur.syms, true, 0);
  }

  function onPositions(positions, rerenderBody) {
    if (!active) return;
    if (typeof rerenderBody === "function") rerenderFn = rerenderBody;
    var cur = extractStkKey(positions);
    if (cur.fp === lastKey) return;
    lastKey = cur.fp;
    if (cur.syms.length && isVisible()) pull(cur.syms, true, 0);
    else clearTimers();
  }

  function onClose() {
    active = false;
    seq += 1;
    lastKey = "";
    clearTimers();
    abortInFlight();
  }

  function sideText(pctVal, deltaKind, restricted) {
    if (restricted) return "禁空";
    if (pctVal != null && pctVal !== "" && isFinite(Number(pctVal))) return Math.round(Number(pctVal)) + "%";
    if (deltaKind === "reduce") return "减仓";
    return MISSING;
  }

  function formatCell(row, opts) {
    var isOption = (opts && opts.isOption) || function (r) { return String((r && r.sec_type) || "").toUpperCase() === "OPT"; };
    var clean = (opts && opts.cleanSymbol) || cleanSym;
    if (!row || row.is_total || row._isGroup || isOption(row)) {
      return { text: MISSING, html: MISSING, sortVal: null, csv: "" };
    }
    var sym = clean(row.symbol);
    var rec = sym ? items[sym] : null;
    if (!rec) return { text: MISSING, html: MISSING, sortVal: null, csv: "" };
    var bTxt = sideText(rec.buy_margin_pct, rec.buy_delta_kind, false);
    var sTxt = sideText(rec.sell_margin_pct, rec.sell_delta_kind, !!rec.short_restricted);
    if (bTxt === MISSING && sTxt === MISSING) {
      return { text: MISSING, html: MISSING, sortVal: null, csv: "" };
    }
    var text = bTxt + " / " + sTxt;
    var tipParts = ["当前持仓下增量试算：买 " + bTxt + " · 卖 " + sTxt];
    if (bTxt === "减仓" || sTxt === "减仓") tipParts.push("反向优先减仓，无需新增保证金");
    if (rec.updated_at) tipParts.push("更新 " + rec.updated_at + " UTC");
    var sortVal = rec.buy_margin_pct != null && isFinite(Number(rec.buy_margin_pct)) ? Number(rec.buy_margin_pct) : null;
    return {
      text: text,
      html: '<span class="num" title="' + esc(tipParts.join(" · ")) + '">' + esc(text) + "</span>",
      sortVal: sortVal,
      csv: text,
    };
  }

  function colDef(opts) {
    return {
      k: "marginPct",
      t: "保证金",
      group: "风控与波动",
      w: 108,
      sort: function (r) { return formatCell(r, opts).sortVal; },
      csv: function (r) { return formatCell(r, opts).csv; },
      html: function (r) { return formatCell(r, opts).html; },
    };
  }

  global.DeskMargin = {
    colDef: colDef,
    formatCell: formatCell,
    onOpen: onOpen,
    onPositions: onPositions,
    onClose: onClose,
    _setItemsForTest: function (map) { items = Object.assign({}, map || {}); },
    _getItems: function () { return items; },
  };
})(typeof window !== "undefined" ? window : globalThis);
