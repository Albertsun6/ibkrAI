/* 合天右侧统一无遮挡检视与内嵌交易坞（window.DeskInspector）及人工改价 Diff/穿盘口提示。
   保证在持仓/选股/个股页点击交易时在右栏原位切换至「交易票据」页签（顶部常驻现价与实时 BBO，左侧零黑幕遮罩）。 */
(function (root) {
  "use strict";

  var ESC_ID = "inspector-ticket";
  var SIDE_HIDDEN_KEY = "desk.sideHidden";
  var WIDTH_KEY = "desk.detailW";
  var DEFAULT_WIDTH = 460;
  var MIN_WIDTH = 380;
  var MAX_WIDTH = 720;
  var liveOpenOrders = null;
  var liveExecutions = null;
  var funds = 0;
  var fillsExpandedBySym = {};
  var liveSnapSeq = 0;
  var lastSnapSeq = 0;
  var lastSnapEpoch = "";
  var orderSeq = 0;
  var ctxOrdersBySym = {};
  var pendingOptimisticOps = [];
  var OPTIMISTIC_TTL_MS = 2500;
  var liveSubscribed = false;
  var lastDefaultTicketSym = "";
  var preferredMode = "own";

  function clampWidth(val) {
    var n = Number(val);
    if (!isFinite(n)) return DEFAULT_WIDTH;
    return Math.max(MIN_WIDTH, Math.min(MAX_WIDTH, Math.round(n)));
  }

  function readStorage(key) {
    try { return typeof localStorage !== "undefined" ? localStorage.getItem(key) : null; } catch (_e) { return null; }
  }

  function writeStorage(key, val) {
    try { if (typeof localStorage !== "undefined") localStorage.setItem(key, String(val)); } catch (_e) {}
  }

  function isSideHidden() {
    var raw = readStorage(SIDE_HIDDEN_KEY);
    if (raw === "true" || raw === "1") return true;
    if (raw === "false" || raw === "0") return false;
    return false;
  }

  function setSideHidden(hidden) {
    var v = !!hidden;
    writeStorage(SIDE_HIDDEN_KEY, v ? "true" : "false");
    return v;
  }

  function getWidth() {
    var keys = [WIDTH_KEY, "desk.booksDetailW", "desk.stockDetailW"];
    for (var i = 0; i < keys.length; i++) {
      var raw = readStorage(keys[i]);
      if (raw != null && raw !== "") {
        var n = Number(raw);
        if (isFinite(n) && n >= MIN_WIDTH && n <= MAX_WIDTH) return Math.round(n);
      }
    }
    return DEFAULT_WIDTH;
  }

  function setWidth(px, persist) {
    var w = clampWidth(px);
    if (persist !== false) writeStorage(WIDTH_KEY, String(w));
    return w;
  }

  function getPreferredMode() {
    return preferredMode;
  }

  function setPreferredMode(mode) {
    preferredMode = mode === "ticket" || mode === "auto" || mode === "own" ? mode : "quote";
    return preferredMode;
  }

  function $(id) {
    return typeof document !== "undefined" ? document.getElementById(id) : null;
  }

  function esc(v) {
    if (root.DeskCore && root.DeskCore.esc) return root.DeskCore.esc(v);
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function cleanSym(s) {
    if (root.DeskCore && root.DeskCore.cleanSymbol) return root.DeskCore.cleanSymbol(s);
    return String(s == null ? "" : s).trim().toUpperCase().replace(/ /g, ".");
  }

  function fmtPx(v) {
    var n = Number(v);
    return isFinite(n) && n > 0 ? n.toFixed(2) : "--";
  }

  function fmtSz(v) {
    var n = Number(v);
    return isFinite(n) && n > 0 ? String(Math.round(n)) : "";
  }

  function readInitialOpenOrders() {
    if (liveOpenOrders !== null) return liveOpenOrders;
    var snap = root.DeskPanel && typeof root.DeskPanel.latestSnapshot === "function" ? root.DeskPanel.latestSnapshot() : null;
    if (snap && Array.isArray(snap.open_orders)) {
      liveOpenOrders = snap.open_orders;
      return liveOpenOrders;
    }
    var scriptEl = $("books-orders");
    if (scriptEl && scriptEl.textContent) {
      try {
        var parsed = JSON.parse(scriptEl.textContent);
        if (Array.isArray(parsed)) { liveOpenOrders = parsed; return liveOpenOrders; }
      } catch (_e) {}
    }
    return [];
  }

  function isActiveOpenOrder(o) {
    if (!o) return false;
    var st = String(o.status || "").trim().toLowerCase();
    return st !== "filled" && st !== "cancelled" && st !== "canceled" && st !== "apicancelled";
  }

  function ordersForSymbol(sym) {
    var clean = cleanSym(sym);
    if (!clean) return [];
    var ctxRec = ctxOrdersBySym[clean];
    if (ctxRec && ctxRec.seq > liveSnapSeq && Array.isArray(ctxRec.list)) {
      return ctxRec.list.filter(isActiveOpenOrder);
    }
    var base = readInitialOpenOrders();
    var matched = base.filter(function (o) { return o && cleanSym(o.symbol) === clean && isActiveOpenOrder(o); });
    if (matched.length) return matched;
    return (ctxRec && Array.isArray(ctxRec.list)) ? ctxRec.list.filter(isActiveOpenOrder) : [];
  }

  function topOrdersHtml(sym, explicitList) {
    var clean = cleanSym(sym);
    if (!clean) return "";
    var list = Array.isArray(explicitList) ? explicitList : ordersForSymbol(clean);
    if (!list.length) return "";
    if (root.IbkrTicketV7 && typeof root.IbkrTicketV7.openOrdersSectionHtml === "function") {
      return root.IbkrTicketV7.openOrdersSectionHtml({ symbol: clean, openOrders: list, showContractTag: true }, fmtPx);
    }
    return "";
  }

  function readInitialExecutions() {
    if (liveExecutions !== null) return liveExecutions;
    var snap = root.DeskPanel && typeof root.DeskPanel.latestSnapshot === "function" ? root.DeskPanel.latestSnapshot() : null;
    if (snap && Array.isArray(snap.executions_today)) {
      liveExecutions = snap.executions_today;
      return liveExecutions;
    }
    var scriptEl = $("books-executions");
    if (scriptEl && scriptEl.textContent) {
      try {
        var parsed = JSON.parse(scriptEl.textContent);
        if (Array.isArray(parsed)) { liveExecutions = parsed; return liveExecutions; }
      } catch (_e) {}
    }
    return [];
  }

  function fillsForSymbol(sym) {
    var clean = cleanSym(sym);
    if (!clean) return [];
    return readInitialExecutions()
      .filter(function (ex) {
        if (!ex || cleanSym(ex.symbol) !== clean) return false;
        var st = String(ex.sec_type || "").trim().toUpperCase();
        return !st || st === "STK";
      })
      .slice()
      .sort(function (a, b) { return String((b && b.time) || "").localeCompare(String((a && a.time) || "")); });
  }

  function fmtFillTime(raw) {
    var s = String(raw == null ? "" : raw).trim();
    var m = s.match(/(\d{2}:\d{2}:\d{2})/);
    return m ? m[1] : (s || "--");
  }

  function isFillBuy(side) {
    var u = String(side || "").trim().toUpperCase();
    return u === "BUY" || u === "BOT";
  }

  function topFillsHtml(sym) {
    var clean = cleanSym(sym);
    if (!clean) return "";
    var list = fillsForSymbol(clean);
    if (!list.length) return "";
    var exp = !!fillsExpandedBySym[clean];
    var latest = list[0];
    var lBuy = isFillBuy(latest.side);
    var lQty = fmtSz(latest.qty) || String(latest.qty || "--");
    var lPx = fmtPx(latest.price);
    var lTm = fmtFillTime(latest.time);
    var sumTxt = (lBuy ? "买" : "卖") + " " + lQty + " @ " + lPx + " · " + lTm;
    var rows = list.map(function (ex) {
      var b = isFillBuy(ex.side);
      var q = fmtSz(ex.qty) || String(ex.qty || "--");
      return '<div class="dh-fill-row">' +
        '<span class="dh-fill-row-l"><span class="ot-ord-side ' + (b ? "buy" : "sell") + '">' + (b ? "买" : "卖") + "</span>" +
          "<span><b>" + esc(q) + "</b> @ <b>" + esc(fmtPx(ex.price)) + "</b></span></span>" +
        '<span class="dh-fill-tm">' + esc(fmtFillTime(ex.time)) + "</span>" +
      "</div>";
    }).join("");
    return '<button type="button" class="dh-fill-bar num" data-dh-fill-toggle="1" title="' + (exp ? "收起当日成交明细" : "展开当日成交明细") + '">' +
      '<span class="dh-fill-bar-l"><span class="dh-fill-ttl">当日成交</span><span class="dh-fill-cnt">' + list.length + '</span><span class="dh-fill-sum">' + esc(sumTxt) + "</span></span>" +
      '<span class="dh-fill-chev">' + (exp ? "▾" : "▸") + "</span></button>" +
      '<div class="dh-fill-list num"' + (exp ? "" : " hidden") + ">" + rows + "</div>";
  }

  function patchPinnedOrdersFor(detailEl, explicitSym) {
    if (!detailEl || !detailEl.querySelector) return;
    var sym = cleanSym(explicitSym || (detailEl.getAttribute && detailEl.getAttribute("data-sym")) || "");
    var slot = detailEl.querySelector('[data-dh-slot="orders"]');
    if (slot) {
      var next = topOrdersHtml(sym);
      if (slot.innerHTML !== next) slot.innerHTML = next;
    }
    var fillSlot = detailEl.querySelector('[data-dh-slot="fills"]');
    if (fillSlot) {
      var nextF = topFillsHtml(sym);
      if (fillSlot.innerHTML !== nextF) fillSlot.innerHTML = nextF;
    }
    syncOwn(detailEl);
  }

  function patchAllPinnedOrders() {
    if (typeof document === "undefined") return;
    ["detail", "s-detail"].forEach(function (id) {
      var el = $(id);
      if (el) patchPinnedOrdersFor(el);
    });
  }

  function _syncEpoch(incomingEpoch) {
    var ep = String(incomingEpoch || "");
    if (ep && lastSnapEpoch && ep !== lastSnapEpoch) {
      lastSnapEpoch = ep;
      lastSnapSeq = 0;
      pendingOptimisticOps = [];
      return true;
    }
    if (ep && !lastSnapEpoch) lastSnapEpoch = ep;
    return false;
  }

  function _pruneOptimisticOps(incomingSnapSeq) {
    var now = Date.now();
    if (!(incomingSnapSeq > 0)) {
      pendingOptimisticOps = [];
      return;
    }
    pendingOptimisticOps = pendingOptimisticOps.filter(function (op) {
      if (!op || now > op.exp) return false;
      if (op.minSnapSeq > 0 && incomingSnapSeq > op.minSnapSeq) return false;
      return true;
    });
  }

  function _overlayOptimisticOpsOn(list) {
    if (!Array.isArray(list) || !pendingOptimisticOps.length) return list;
    var arr = list.slice();
    for (var i = 0; i < pendingOptimisticOps.length; i++) {
      var op = pendingOptimisticOps[i];
      if (!op) continue;
      if (op.kind === "amend") _patchOrderArr(arr, op.patch);
      else if (op.kind === "cancel_pending") _markCancelPendingArr(arr, op.patch);
      else if (op.kind === "cancel") arr = _filterOutCancelled(arr, op.patch);
      else if (op.kind === "global_cancel") arr = [];
    }
    return arr;
  }

  function onSnapshot(snap) {
    if (!snap) return;
    var changed = false;
    var epSwitched = _syncEpoch(snap.snapshot_epoch);
    var incSeq = Number(snap.snapshot_seq || 0);
    if (!epSwitched && incSeq > 0 && lastSnapSeq > 0 && incSeq < lastSnapSeq) return;
    if (incSeq > lastSnapSeq) lastSnapSeq = incSeq;
    if (Array.isArray(snap.open_orders)) {
      _pruneOptimisticOps(incSeq);
      liveOpenOrders = _overlayOptimisticOpsOn(snap.open_orders.slice());
      liveSnapSeq = ++orderSeq;
      ctxOrdersBySym = {};
      changed = true;
    }
    var af = (snap.account_cards || []).find(function (c) { return c.id === "available_funds"; });
    if (af) funds = Number(af.primary) || 0;
    if (Array.isArray(snap.executions_today)) {
      liveExecutions = snap.executions_today;
      changed = true;
    }
    if (changed) patchAllPinnedOrders();
  }

  function ingestSymbolOpenOrders(sym, list, opts) {
    var clean = cleanSym(sym);
    if (!clean || !Array.isArray(list)) return;
    var optEp = opts && (opts.snapshotEpoch || opts.snapshot_epoch);
    var epSwitched = _syncEpoch(optEp);
    var optSeq = Number((opts && (opts.snapshotSeq || opts.snapshot_seq)) || 0);
    if (!epSwitched && optSeq > 0 && lastSnapSeq > 0 && optSeq < lastSnapSeq) return;
    var merged = list.slice();
    var secFilter = opts && opts.secType ? String(opts.secType).trim().toUpperCase() : "";
    if (secFilter === "STK") {
      var prev = ordersForSymbol(clean);
      var keepOpt = prev.filter(function (o) { return o && String(o.sec_type || "STK").trim().toUpperCase() !== "STK"; });
      merged = merged.concat(keepOpt);
    } else if (secFilter === "OPT") {
      var wantExp = String((opts && opts.expiry) || "").replace(/-/g, "").trim();
      var wantStrike = Number((opts && opts.strike) || 0);
      var wantRight = String((opts && opts.right) || "").trim().toUpperCase().slice(0, 1);
      var prevAll = ordersForSymbol(clean);
      var keepOther = prevAll.filter(function (o) {
        if (!o) return false;
        var oSec = String(o.sec_type || "STK").trim().toUpperCase();
        if (oSec !== "OPT") return true;
        if (!wantExp || !(wantStrike > 0) || !wantRight) return false;
        return !(
          String(o.expiry || "").replace(/-/g, "").trim() === wantExp &&
          Math.abs(Number(o.strike || 0) - wantStrike) < 1e-4 &&
          String(o.right || "").trim().toUpperCase().slice(0, 1) === wantRight
        );
      });
      merged = keepOther.concat(merged);
    } else {
      pendingOptimisticOps = pendingOptimisticOps.filter(function (op) {
        return op && cleanSym((op.patch && op.patch.symbol) || "") !== clean;
      });
    }
    ctxOrdersBySym[clean] = { seq: ++orderSeq, list: _overlayOptimisticOpsOn(merged) };
    patchAllPinnedOrders();
  }

  function _matchAmendRow(o, patch) {
    if (!o || !patch) return false;
    var pPerm = Number(patch.permId || patch.perm_id || 0);
    if (pPerm > 0 && Number(o.perm_id || 0) > 0 && Number(o.perm_id || 0) === pPerm) return true;
    var pDraft = String(patch.draftId || patch.draft_id || "");
    var pOid = Number(patch.orderId || patch.order_id || patch.ib_order_id || 0);
    if (pDraft && String(o.draft_id || "") === pDraft) {
      if (!pOid || Number(o.ib_order_id || 0) === pOid) return true;
    }
    if (!pDraft && pOid !== 0 && Number(o.ib_order_id || 0) === pOid) {
      var hasCid = patch.clientId != null && patch.clientId !== "";
      if (hasCid && o.client_id != null) return Number(o.client_id) === Number(patch.clientId);
      return Boolean(o.manual) === Boolean(patch.manual);
    }
    return false;
  }

  function _matchesAffected(o, patch, affectedSet) {
    if (!o || !patch) return false;
    var pDraft = String(patch.draftId || patch.draft_id || "");
    var pOid = Number(patch.orderId || patch.order_id || patch.ib_order_id || 0);
    var hasCid = patch.clientId != null && patch.clientId !== "";
    var sameOwner = pDraft
      ? (String(o.draft_id || "") === pDraft && !o.manual)
      : (hasCid && o.client_id != null ? Number(o.client_id) === Number(patch.clientId) : !o.manual);
    var oid = Number(o.ib_order_id || 0);
    if (oid > 0 && affectedSet[oid] && sameOwner) return true;
    return !!(pOid > 0 && Number(o.parent_id || 0) === pOid && sameOwner);
  }

  function _filterOutCancelled(arr, patch) {
    if (!Array.isArray(arr) || !patch) return arr || [];
    var affectedSet = {};
    (Array.isArray(patch.affectedOrderIds) ? patch.affectedOrderIds : []).forEach(function (id) {
      var n = Number(id || 0);
      if (n > 0) affectedSet[n] = true;
    });
    return arr.filter(function (o) {
      if (!o) return false;
      if (_matchAmendRow(o, patch) || _matchesAffected(o, patch, affectedSet)) return false;
      return true;
    });
  }

  function _markCancelPendingArr(arr, patch) {
    if (!Array.isArray(arr) || !patch) return false;
    var affectedSet = {};
    (Array.isArray(patch.affectedOrderIds) ? patch.affectedOrderIds : []).forEach(function (id) {
      var n = Number(id || 0);
      if (n > 0) affectedSet[n] = true;
    });
    var hit = false;
    for (var i = 0; i < arr.length; i++) {
      var o = arr[i];
      if (!o || (!_matchAmendRow(o, patch) && !_matchesAffected(o, patch, affectedSet))) continue;
      arr[i] = Object.assign({}, o, { status: "PendingCancel" });
      hit = true;
    }
    return hit;
  }

  function _patchOrderArr(arr, patch) {
    if (!Array.isArray(arr)) return false;
    var hit = false;
    for (var i = 0; i < arr.length; i++) {
      var o = arr[i];
      if (!_matchAmendRow(o, patch)) continue;
      var next = Object.assign({}, o);
      var changedVal = false;
      if (patch.limitPrice != null && isFinite(Number(patch.limitPrice)) && Number(patch.limitPrice) > 0) {
        if (Math.abs(Number(o.limit_price || 0) - Number(patch.limitPrice)) > 1e-6) changedVal = true;
        next.limit_price = Number(patch.limitPrice);
      }
      if (patch.stopPrice != null && isFinite(Number(patch.stopPrice)) && Number(patch.stopPrice) > 0) {
        if (Math.abs(Number(o.stop_price || 0) - Number(patch.stopPrice)) > 1e-6) changedVal = true;
        next.stop_price = Number(patch.stopPrice);
      }
      if (patch.qty != null && isFinite(Number(patch.qty)) && Number(patch.qty) > 0) {
        if (Math.abs(Number(o.qty || 0) - Number(patch.qty)) > 1e-6) changedVal = true;
        var filled = Math.max(0, Number(o.filled || 0));
        next.qty = Number(patch.qty);
        next.remaining = Math.max(0, Number(patch.qty) - filled);
      }
      if (changedVal && patch.bumpAmendCount !== false) {
        next.amend_count = Number(o.amend_count || 0) + 1;
      }
      arr[i] = next;
      hit = true;
    }
    return hit;
  }

  function _recordOptimisticOp(kind, patch) {
    _syncEpoch(patch && (patch.snapshotEpoch || patch.snapshot_epoch));
    var minSeq = Number((patch && (patch.snapshotSeq || patch.snapshot_seq)) || 0);
    if (!(minSeq > 0)) return;
    pendingOptimisticOps = pendingOptimisticOps.filter(function (op) {
      if (!op || Date.now() > op.exp) return false;
      if (kind === "global_cancel") return false;
      return !(_matchAmendRow(op.patch, patch) || _matchAmendRow(patch, op.patch));
    });
    pendingOptimisticOps.push({ kind: kind, patch: Object.assign({}, patch || {}), minSnapSeq: minSeq, exp: Date.now() + OPTIMISTIC_TTL_MS });
  }

  function applyOptimisticAmend(patch) {
    if (!patch) return false;
    _recordOptimisticOp("amend", patch);
    var hit = false;
    if (liveOpenOrders === null) {
      var initList = readInitialOpenOrders();
      if (Array.isArray(initList) && initList.length) liveOpenOrders = initList.slice();
    }
    if (Array.isArray(liveOpenOrders)) {
      if (_patchOrderArr(liveOpenOrders, patch)) hit = true;
    }
    var sym = cleanSym(patch.symbol || "");
    if (sym && ctxOrdersBySym[sym] && Array.isArray(ctxOrdersBySym[sym].list)) {
      if (_patchOrderArr(ctxOrdersBySym[sym].list, patch)) {
        ctxOrdersBySym[sym].seq = ++orderSeq;
        hit = true;
      }
    }
    if (hit) patchAllPinnedOrders();
    return hit;
  }

  function applyOptimisticCancel(patch) {
    if (!patch) return false;
    _recordOptimisticOp("cancel", patch);
    var hit = false;
    if (liveOpenOrders === null) {
      var initList = readInitialOpenOrders();
      if (Array.isArray(initList) && initList.length) liveOpenOrders = initList.slice();
    }
    if (Array.isArray(liveOpenOrders)) {
      var nextLive = _filterOutCancelled(liveOpenOrders, patch);
      if (nextLive.length !== liveOpenOrders.length) {
        liveOpenOrders = nextLive;
        hit = true;
      }
    }
    var sym = cleanSym(patch.symbol || "");
    if (sym && ctxOrdersBySym[sym] && Array.isArray(ctxOrdersBySym[sym].list)) {
      var nextCtx = _filterOutCancelled(ctxOrdersBySym[sym].list, patch);
      if (nextCtx.length !== ctxOrdersBySym[sym].list.length) {
        ctxOrdersBySym[sym].list = nextCtx;
        ctxOrdersBySym[sym].seq = ++orderSeq;
        hit = true;
      }
    }
    if (hit) patchAllPinnedOrders();
    return hit;
  }

  function applyOptimisticCancelPending(patch) {
    if (!patch) return false;
    _recordOptimisticOp("cancel_pending", patch);
    var hit = false;
    if (liveOpenOrders === null) {
      var initList = readInitialOpenOrders();
      if (Array.isArray(initList) && initList.length) liveOpenOrders = initList.slice();
    }
    if (Array.isArray(liveOpenOrders) && _markCancelPendingArr(liveOpenOrders, patch)) hit = true;
    var sym = cleanSym(patch.symbol || "");
    if (sym && ctxOrdersBySym[sym] && Array.isArray(ctxOrdersBySym[sym].list)) {
      if (_markCancelPendingArr(ctxOrdersBySym[sym].list, patch)) {
        ctxOrdersBySym[sym].seq = ++orderSeq;
        hit = true;
      }
    }
    if (hit) patchAllPinnedOrders();
    return hit;
  }

  function applyOptimisticGlobalCancel(patch) {
    _recordOptimisticOp("global_cancel", patch || {});
    liveOpenOrders = [];
    ctxOrdersBySym = {};
    liveSnapSeq = ++orderSeq;
    patchAllPinnedOrders();
    return true;
  }

  function ensureLiveSubscription() {
    if (liveSubscribed) return;
    var bus = root.__PANEL_LIVE;
    if (bus && typeof bus.subscribeSnapshot === "function") {
      liveSubscribed = true;
      bus.subscribeSnapshot(onSnapshot);
    }
  }

  /* 还能买多少股：可用资金 ÷（卖价 × 25% × 杠杆倍数），和自动交易新建框同一个算法 */
  function canBuyHtml(ask, name) {
    if (!(funds > 0 && ask > 0)) return "";
    var rate = 0.25 * root.DeskCore.leverageOf(name);
    return '<div class="dh-bbo-r is-most" data-tip="按 ' + rate * 100 + '% 保证金粗算，个股可能更高，下单时以盈透为准"><span class="k">可买</span><b class="px-v">' + Math.floor(funds / (ask * rate)).toLocaleString("en-US") + '</b><span class="sz">股</span></div>';
  }

  function bboStripHtml(q, name) {
    var obj = q || {};
    var bidNum = Number(obj.bid);
    var askNum = Number(obj.ask);
    var hasBid = isFinite(bidNum) && bidNum > 0;
    var hasAsk = isFinite(askNum) && askNum > 0;
    var bid = hasBid ? bidNum.toFixed(2) : "--";
    var ask = hasAsk ? askNum.toFixed(2) : "--";
    var bsz = fmtSz(obj.bid_size);
    var asz = fmtSz(obj.ask_size);
    return '<div class="dh-bbo num" data-bbo-strip="1">' +
      '<button type="button" class="dh-bbo-r"' + (hasAsk ? ' data-bbo-pick="ask" data-bbo-px="' + esc(ask) + '" title="点击带入卖价 ' + esc(ask) + '"' : " disabled") + '>' +
        '<span class="k">卖价</span><b class="ask px-v">' + esc(ask) + '</b><span class="ask sz">' + (asz ? "× " + esc(asz) : "") + "</span></button>" +
      '<button type="button" class="dh-bbo-r"' + (hasBid ? ' data-bbo-pick="bid" data-bbo-px="' + esc(bid) + '" title="点击带入买价 ' + esc(bid) + '"' : " disabled") + '>' +
        '<span class="k">买价</span><b class="bid px-v">' + esc(bid) + '</b><span class="bid sz">' + (bsz ? "× " + esc(bsz) : "") + "</span></button>" +
      canBuyHtml(askNum, name) +
      "</div>";
  }

  function hasAuto() { return !root.featureOn || root.featureOn("grid"); }

  /* 右栏现在是哪一格，只看容器上的类 */
  function modeOf(detailEl) {
    var has = function (c) { return !!(detailEl && detailEl.classList && detailEl.classList.contains(c)); };
    return has("is-ticket-mode") ? "ticket" : has("is-auto-mode") ? "auto" : has("is-own-mode") ? "own" : "quote";
  }

  /* 四个大分页。「总览」里是这只股票现有的：自动交易、持仓、挂单，角标是一共几条 */
  var MODES = [["own", "总览"], ["ticket", "挂单"], ["auto", "自动交易"], ["quote", "行情"]];
  function modeBarHtml(activeMode) {
    var on = MODES.some(function (m) { return m[0] === activeMode; }) ? activeMode : "own";
    return '<div class="insp-mode-bar" role="tablist" aria-label="右栏视图" data-dh-slot="modebar">' + MODES.map(function (m) {
      if (m[0] === "auto" && !hasAuto()) return "";
      return '<button type="button" class="insp-mbtn' + (m[0] === on ? " on" : "") + '" data-insp-mode="' + m[0] + '"' + (m[0] === "auto" ? ' data-ai-action="auto_trade.prefill"' : "") +
        ' aria-selected="' + (m[0] === on) + '">' + m[1] + "</button>";
    }).join("") + "</div>";
  }

  /* 「总览」分页的三个框，每框最多露三张卡，更多的去对应页面看 */
  function ownHtml() {
    var box = function (key, name, cls, page) {
      return '<section class="dh-box is-' + key + '"><div class="dh-box-h"><b>' + name + '</b><a href="#' + page + '" data-dh-more="' + key + '" hidden></a></div>' +
        '<div class="' + cls + '" data-dh-slot="' + key + '"></div></section>';
    };
    return '<div class="dh-own">' + (hasAuto() ? box("auto", "自动交易", "dh-ord-slot", "auto-trade") : "") + box("pos", "持仓", "dh-pos-slot", "positions") +
      box("orders", "挂单", "dh-ord-slot", "orders") + '<div class="dh-fill-slot" data-dh-slot="fills"></div></div>';
  }
  function syncOwn(detailEl) {
    if (!detailEl || !detailEl.querySelectorAll) return;
    var total = 0;
    detailEl.querySelectorAll("[data-dh-more]").forEach(function (more) {
      var key = more.getAttribute("data-dh-more"), slot = detailEl.querySelector('[data-dh-slot="' + key + '"]');
      var cards = slot ? slot.querySelectorAll(key === "pos" ? "[data-pos-leg]" : ".ot-ord-list > *").length : 0;
      total += cards;
      var text = cards > 3 ? "更多 " + (cards - 3) : "";
      if (more.textContent !== text) more.textContent = text;
      more.hidden = !text;
    });
    var tab = detailEl.querySelector('[data-insp-mode="own"]');
    if (tab && tab.getAttribute("data-n") !== String(total || "")) tab.setAttribute("data-n", total || "");
  }

  function headerFooterHtml(q, activeMode) {
    return bboStripHtml(q) + modeBarHtml(activeMode);
  }

  /* 右栏标题里的公司名；没有名字时那里写的是代码，当没有 */
  function shownName(box) {
    var n = box.querySelector(".dh-top .n"), c = box.querySelector(".dh-top .c");
    return n && c && n.textContent !== c.textContent ? n.textContent : "";
  }

  function patchBbo(containerEl, q) {
    if (!containerEl || !containerEl.querySelector) return;
    var slot = containerEl.querySelector('[data-dh-slot="bbo"]');
    var next = bboStripHtml(q, shownName(containerEl));
    if (slot) {
      if (slot.innerHTML !== next) slot.innerHTML = next;
      return;
    }
    var strip = containerEl.querySelector('[data-bbo-strip="1"]');
    if (!strip) return;
    var tmp = document.createElement("div");
    tmp.innerHTML = next;
    if (tmp.firstChild && strip.innerHTML !== tmp.firstChild.innerHTML) {
      strip.innerHTML = tmp.firstChild.innerHTML;
    }
  }

  function syncHeader(headEl, spec) {
    if (!headEl || !spec) return;
    ensureLiveSubscription();
    var sym = cleanSym(spec.symbol || "");
    var detailEl = headEl.closest ? headEl.closest(".detail, #detail, #s-detail") : null;
    if (detailEl && sym && detailEl.setAttribute) detailEl.setAttribute("data-sym", sym);
    var mode = spec.activeMode === "ticket" ? "ticket" : modeOf(detailEl);
    if (!headEl.querySelector || !headEl.querySelector('[data-dh-slot="px"]') || !headEl.querySelector('[data-dh-slot="modebar"]')) {
      headEl.innerHTML =
        '<div class="dh-top" data-dh-slot="top"></div>' +
        '<div class="dp" data-dh-slot="dp">' +
          '<div class="dp-l"><span class="px num" data-dh-slot="px"></span><span class="dp-ch" data-dh-slot="ch"></span></div>' +
          '<div class="dh-bbo-slot" data-dh-slot="bbo"></div>' +
        "</div>" +
        '<div class="dh-ord-slot" data-dh-slot="run"></div>' + modeBarHtml(mode) + ownHtml();
    }
    var topEl = headEl.querySelector('[data-dh-slot="top"]');
    if (topEl && spec.topHtml !== undefined && topEl.innerHTML !== spec.topHtml) topEl.innerHTML = spec.topHtml;
    var pxEl = headEl.querySelector('[data-dh-slot="px"]');
    if (pxEl && spec.pxText !== undefined) {
      var pxCls = "px num" + (spec.tone ? " " + spec.tone : "");
      if (pxEl.textContent !== spec.pxText) pxEl.textContent = spec.pxText;
      if (pxEl.className !== pxCls) pxEl.className = pxCls;
    }
    var chEl = headEl.querySelector('[data-dh-slot="ch"]');
    if (chEl && spec.chHtml !== undefined && chEl.innerHTML !== spec.chHtml) chEl.innerHTML = spec.chHtml;
    var bboEl = headEl.querySelector('[data-dh-slot="bbo"]');
    if (bboEl && spec.quote !== undefined) {
      var nextBbo = bboStripHtml(spec.quote, shownName(headEl));
      if (bboEl.innerHTML !== nextBbo) bboEl.innerHTML = nextBbo;
    }
    var posEl = headEl.querySelector('[data-dh-slot="pos"]');
    if (posEl && spec.holdingHtml !== undefined && posEl.innerHTML !== spec.holdingHtml) posEl.innerHTML = spec.holdingHtml;
    var ordEl = headEl.querySelector('[data-dh-slot="orders"]');
    if (ordEl && sym) {
      var nextOrd = topOrdersHtml(sym);
      if (ordEl.innerHTML !== nextOrd) ordEl.innerHTML = nextOrd;
    }
    if (root.AutoTradePane && hasAuto()) root.AutoTradePane.paintTop();
    var fillEl = headEl.querySelector('[data-dh-slot="fills"]');
    if (fillEl && sym) {
      var nextFill = topFillsHtml(sym);
      if (fillEl.innerHTML !== nextFill) fillEl.innerHTML = nextFill;
    }
    syncModeButtons(headEl, mode);
    syncOwn(headEl);
  }

  function activeDockContainer() {
    if (typeof document === "undefined") return null;
    var vStock = $("vStock");
    if (vStock && vStock.classList && vStock.classList.contains("on")) {
      var sDet = $("s-detail");
      return sDet ? { kind: "stock", panelEl: sDet, detailEl: sDet } : null;
    }
    var vBooks = $("vBooks");
    if (vBooks && vBooks.classList && vBooks.classList.contains("on")) {
      var bSide = $("books-side");
      var det = $("detail");
      return (bSide && det) ? { kind: "books", panelEl: bSide, detailEl: det } : null;
    }
    var vList = $("vList");
    if (vList && vList.classList && vList.classList.contains("on")) {
      var lDet = $("detail");
      return lDet ? { kind: "list", panelEl: lDet, detailEl: lDet } : null;
    }
    return null;
  }

  function canDockCurrentView() {
    return !!activeDockContainer();
  }

  function syncModeButtons(detailEl, mode) {
    if (!detailEl || !detailEl.querySelectorAll) return;
    detailEl.querySelectorAll("[data-insp-mode]").forEach(function (btn) {
      var on = btn.getAttribute("data-insp-mode") === mode;
      btn.classList.toggle("on", on);
      btn.setAttribute("aria-selected", on ? "true" : "false");
    });
  }

  function ensureTicketHost(detailEl) {
    if (!detailEl || !detailEl.querySelector) return null;
    var host = detailEl.querySelector('[data-insp-ticket="1"]');
    if (!host) {
      host = document.createElement("div");
      host.className = "insp-ticket-host";
      host.setAttribute("data-insp-ticket", "1");
      var head = detailEl.querySelector(".dh");
      if (head && typeof head.insertAdjacentElement === "function") {
        head.insertAdjacentElement("afterend", host);
      } else {
        detailEl.appendChild(host);
      }
    }
    return host;
  }

  function isTicketMode() {
    if (typeof document === "undefined" || !document.querySelector) return false;
    return !!document.querySelector("#detail.is-ticket-mode, #s-detail.is-ticket-mode");
  }

  function buildSeedForSymbol(sym) {
    var clean = cleanSym(sym);
    var out = {};
    if (!clean) return out;
    var q = (root.DeskTable && typeof root.DeskTable.getQuote === "function" && root.DeskTable.getQuote(clean)) || null;
    if (q && (Number(q.last) > 0 || Number(q.bid) > 0 || Number(q.ask) > 0)) out.seedQuote = q;
    if (root.DeskDetail && typeof root.DeskDetail.computeHolding === "function") {
      var h = root.DeskDetail.computeHolding(clean);
      if (h && Math.abs(h.stkQty) > 1e-9) {
        out.position = { qty: h.stkQty, avg: h.stkAvg || 0, pnl: h.stkPnl || 0, sec_type: "STK", multiplier: 1 };
      }
    }
    return out;
  }

  function closeDockedTicket(opts) {
    var doDestroy = !!(opts && opts.destroy);
    var keepPref = !!(opts && opts.keepPreference);
    if (!keepPref && preferredMode === "ticket") preferredMode = "quote";
    if (root.DeskCore && root.DeskCore.popEsc) root.DeskCore.popEsc(ESC_ID);
    if (typeof document === "undefined") return;
    ["detail", "s-detail"].forEach(function (id) {
      var el = $(id);
      if (!el) return;
      el.classList.remove("is-ticket-mode");
      syncModeButtons(el, modeOf(el));
      var host = el.querySelector ? el.querySelector('[data-insp-ticket="1"]') : null;
      if (!host) return;
      var ticketNode = host.querySelector ? host.querySelector("[data-order-ticket]") : null;
      var ctrl = ticketNode && root.IbkrOrderTicket && root.IbkrOrderTicket.get ? root.IbkrOrderTicket.get(ticketNode) : null;
      if (doDestroy) {
        if (root.IbkrOrderTicket && root.IbkrOrderTicket.destroy) {
          host.querySelectorAll("[data-order-ticket]").forEach(function (n) { root.IbkrOrderTicket.destroy(n); });
          if (host.hasAttribute && host.hasAttribute("data-order-ticket")) root.IbkrOrderTicket.destroy(host);
        }
        host.innerHTML = "";
      } else if (ctrl && typeof ctrl.setPaused === "function") {
        ctrl.setPaused(true);
      }
      host.hidden = true;
    });
  }

  /* 右栏第三格：这只股票的自动交易。内容由 auto-trade-pane.js 画；下单票据只是收起，填到一半的还在 */
  function enterAuto(sym) {
    var dock = activeDockContainer(), clean = cleanSym(sym);
    if (!dock || !clean || !hasAuto() || !root.AutoTradePane) return false;
    if (modeOf(dock.detailEl) !== "auto") closeDockedTicket({ keepPreference: true });
    preferredMode = "auto";
    var el = dock.detailEl, host = el.querySelector("[data-insp-auto]"), head = el.querySelector(".dh");
    if (!host) {
      host = document.createElement("div");
      host.className = "insp-auto-host";
      host.setAttribute("data-insp-auto", "1");
      if (head) head.insertAdjacentElement("afterend", host); else el.appendChild(host);
    }
    el.classList.remove("is-own-mode");
    el.classList.add("is-auto-mode");
    syncModeButtons(el, "auto");
    root.AutoTradePane.show(host, clean);
    return true;
  }

  /* 总览：内容就在头部里，只是换个显示 */
  function enterOwn() {
    var dock = activeDockContainer();
    if (!dock) return;
    closeDockedTicket({ keepPreference: true });
    leaveAuto();
    preferredMode = "own";
    dock.detailEl.classList.add("is-own-mode");
    syncModeButtons(dock.detailEl, "own");
  }

  /* 离开「自动交易」或「总览」 */
  function leaveAuto() {
    if (typeof document === "undefined") return;
    ["detail", "s-detail"].forEach(function (id) {
      var el = $(id);
      if (!el || !el.classList || !(el.classList.contains("is-auto-mode") || el.classList.contains("is-own-mode"))) return;
      el.classList.remove("is-auto-mode", "is-own-mode");
      syncModeButtons(el, modeOf(el));
    });
    if (root.AutoTradePane) root.AutoTradePane.hide();
  }

  /* 语音用：右栏正是这只就切过去，不是就先打开它的个股页 */
  function openAuto(sym) {
    var dock = activeDockContainer(), clean = cleanSym(sym);
    var here = !!dock && (dock.kind === "stock" ? root.DeskPanel && root.DeskPanel.activeSymbol() === clean : cleanSym(dock.detailEl.getAttribute("data-sym")) === clean);
    if (!here && isTicketMode()) return { ok: false, error: "正在填交易单，先收起再说一次" };
    preferredMode = "auto";
    setSideHidden(false);
    if ((!here || dock.kind === "stock") && root.DeskPanel && root.DeskPanel.exitStockSimple) root.DeskPanel.exitStockSimple();  // 简洁看盘没有右栏
    if (!here) { root.location.hash = "stock/" + clean; return { ok: true, symbol: clean }; }
    if (dock.kind !== "books" && root.DeskPanel && root.DeskPanel.showSideForDock) root.DeskPanel.showSideForDock(dock.kind);
    return { ok: enterAuto(clean), symbol: clean };
  }

  function openDockedTicket(spec, mountFn) {
    var dock = activeDockContainer();
    if (!dock || typeof mountFn !== "function") return null;
    var s = spec || {};
    var sym = cleanSym(s.symbol || (dock.detailEl.getAttribute && dock.detailEl.getAttribute("data-sym")) || (root.DeskPanel && root.DeskPanel.activeSymbol && root.DeskPanel.activeSymbol()) || "AAPL") || "AAPL";
    leaveAuto();
    preferredMode = "ticket";
    if (dock.kind === "books" && root.DeskBooks && root.DeskBooks.openBooksDetail) {
      if (!dock.panelEl.classList.contains("on") || dock.detailEl.getAttribute("data-sym") !== sym) {
        root.DeskBooks.openBooksDetail(sym, null, { transient: true });
      }
    } else if ((dock.kind === "list" || dock.kind === "stock") && !dock.detailEl.classList.contains("on")) {
      if (dock.kind === "stock" && document.documentElement && document.documentElement.classList && document.documentElement.classList.contains("stock-simple") && root.DeskPanel && root.DeskPanel.toggleStockWatch) {
        root.DeskPanel.toggleStockWatch();
      }
      if (root.DeskPanel && typeof root.DeskPanel.showSideForDock === "function") {
        root.DeskPanel.showSideForDock(dock.kind);
      } else {
        dock.detailEl.classList.add("on");
        var sp = $(dock.kind === "stock" ? "s-split-d" : "splitD");
        if (sp) sp.hidden = false;
      }
    }
    var host = ensureTicketHost(dock.detailEl);
    if (!host) return null;
    var ticketNode = host.querySelector ? host.querySelector("[data-order-ticket]") : null;
    var existingCtrl = ticketNode && root.IbkrOrderTicket && root.IbkrOrderTicket.get ? root.IbkrOrderTicket.get(ticketNode) : null;
    var staleSym = ticketNode && ticketNode.getAttribute ? cleanSym(ticketNode.getAttribute("data-stale-sym") || "") : "";
    var mountedSym = ticketNode && ticketNode.getAttribute ? cleanSym(ticketNode.getAttribute("data-symbol") || "") : "";
    var isPlainResume = !!(s.resumeOnly || (!s.action && !s.secType && !s.limitPrice && !s.qty && !s.previewPayload && !s.draft));
    host.hidden = false;
    dock.detailEl.classList.add("is-ticket-mode");
    syncModeButtons(dock.detailEl, "ticket");
    if (root.DeskCore && root.DeskCore.pushEsc) root.DeskCore.pushEsc(ESC_ID, closeDockedTicket);
    if (existingCtrl && mountedSym === sym && (!staleSym || staleSym === sym) && isPlainResume) {
      if (ticketNode.removeAttribute) ticketNode.removeAttribute("data-stale-sym");
      else if (ticketNode.setAttribute) ticketNode.setAttribute("data-stale-sym", "");
      if (typeof existingCtrl.setPaused === "function") existingCtrl.setPaused(false);
      return existingCtrl;
    }
    if (!ticketNode || !existingCtrl) {
      host.innerHTML = '<div data-order-ticket data-symbol="' + esc(sym) + '" data-editable-symbol="1" data-docked="1"></div>';
      ticketNode = host.querySelector("[data-order-ticket]");
      if (ticketNode) {
        ticketNode.addEventListener("ot:drawerclose", function () { closeDockedTicket(); });
      }
    } else {
      if (ticketNode.removeAttribute) ticketNode.removeAttribute("data-stale-sym");
      else if (ticketNode.setAttribute) ticketNode.setAttribute("data-stale-sym", "");
      if (ticketNode.setAttribute) ticketNode.setAttribute("data-symbol", sym);
      if (typeof existingCtrl.setPaused === "function") existingCtrl.setPaused(false);
    }
    var enriched = Object.assign(buildSeedForSymbol(sym), s, { symbol: sym, resumeOnly: false });
    return mountFn(ticketNode, enriched);
  }

  function syncActiveSymbol(sym) {
    var clean = cleanSym(sym);
    if (!clean) return;
    var dock = activeDockContainer();
    if (!dock || !dock.detailEl) return;
    patchPinnedOrdersFor(dock.detailEl, clean);
    var ticketNode = dock.detailEl.querySelector ? dock.detailEl.querySelector('[data-insp-ticket="1"] [data-order-ticket]') : null;
    if (!ticketNode || !root.IbkrOrderTicket || !root.IbkrOrderTicket.get) return;
    var ctrl = root.IbkrOrderTicket.get(ticketNode);
    if (!ctrl) return;
    if (!dock.detailEl.classList.contains("is-ticket-mode")) {
      if (cleanSym(ticketNode.getAttribute("data-symbol")) !== clean) {
        if (ticketNode.setAttribute) ticketNode.setAttribute("data-stale-sym", clean);
        if (typeof ctrl.setPaused === "function") ctrl.setPaused(true);
      } else {
        if (ticketNode.removeAttribute) ticketNode.removeAttribute("data-stale-sym");
        else if (ticketNode.setAttribute) ticketNode.setAttribute("data-stale-sym", "");
      }
      return;
    }
    if (ctrl.selectContract && cleanSym(ticketNode.getAttribute("data-symbol")) !== clean) {
      ticketNode.setAttribute("data-symbol", clean);
      if (ticketNode.removeAttribute) ticketNode.removeAttribute("data-stale-sym");
      ctrl.selectContract(Object.assign(buildSeedForSymbol(clean), { symbol: clean, secType: "STK", action: "buy" }));
    }
  }

  function enterTicketForSymbol(sym, opts) {
    var clean = cleanSym(sym);
    if (!clean) return null;
    if (root.__DESK_TEST) return null;
    if (!root.OrderHub || typeof root.OrderHub.openGlobalDrawer !== "function" || !root.IbkrOrderTicket) return null;
    var dock = activeDockContainer();
    if (!dock || !dock.detailEl) return null;
    var force = !!(opts && opts.force);
    var symChanged = clean !== lastDefaultTicketSym;
    lastDefaultTicketSym = clean;
    var host = dock.detailEl.querySelector ? dock.detailEl.querySelector('[data-insp-ticket="1"]') : null;
    var ticketNode = host && host.querySelector ? host.querySelector("[data-order-ticket]") : null;
    var liveCtrl = ticketNode && root.IbkrOrderTicket && typeof root.IbkrOrderTicket.get === "function"
      ? root.IbkrOrderTicket.get(ticketNode)
      : null;
    var mountedSym = ticketNode && ticketNode.getAttribute ? cleanSym(ticketNode.getAttribute("data-symbol") || "") : "";
    var hasLiveMountedTicket = !!(
      dock.detailEl.classList && dock.detailEl.classList.contains("is-ticket-mode") &&
      host && !host.hidden &&
      liveCtrl &&
      mountedSym === clean
    );
    if (!force && !symChanged && hasLiveMountedTicket) {
      return null;
    }
    return root.OrderHub.openGlobalDrawer({ symbol: clean });
  }

  function syncInspectorForSymbol(sym, opts) {
    var clean = cleanSym(sym);
    if (!clean) return null;
    if (preferredMode === "auto" && enterAuto(clean)) return null;
    leaveAuto();
    if (preferredMode === "ticket") {
      return enterTicketForSymbol(clean, opts);
    }
    var dock = activeDockContainer();
    if (dock && dock.detailEl && dock.detailEl.classList && dock.detailEl.classList.contains("is-ticket-mode")) {
      closeDockedTicket({ keepPreference: true });
    }
    if (preferredMode === "own") enterOwn();
    syncActiveSymbol(clean);
    return null;
  }

  // 止损限价单改触发价，限价跟着走，两个价的差距不变；限价自己改过就不再动它。
  function bindStopFollow(stopEl, lmtEl, o) {
    var s0 = Number(o.stopPrice), l0 = Number(o.limitPrice);
    if (!stopEl || !lmtEl || String(o.orderType || "").toUpperCase() !== "STP LMT" || !(s0 > 0) || !(l0 > 0)) return;
    if (o.nextLimitPrice != null && o.nextLimitPrice !== "") return;
    var auto = lmtEl.value, edited = false, gap = l0 - s0;
    function follow() {
      var stop = parseFloat(stopEl.value);
      if (!(stop > 0) || edited) return;
      var next = Math.max(0.01, Math.round((stop + gap) * 10000) / 10000);
      // 期权 3 块以上最少跳 5 分：往远离触发价的一边取整，缓冲只多不少
      if (String(o.secType || "").toUpperCase() === "OPT" && next >= 3 && gap) next = Math.round((gap < 0 ? Math.floor(next / 0.05 + 1e-6) : Math.ceil(next / 0.05 - 1e-6)) * 5) / 100;
      lmtEl.value = auto = String(next);
    }
    lmtEl.addEventListener("input", function () { if (lmtEl.value !== auto) edited = true; });
    stopEl.addEventListener("input", follow);
    follow();  // 图上拖过来的，一打开触发价就是新的
  }

  function bindAmendDiffAndSpread(modalEl, options) {
    if (!modalEl || !options) return;
    var box = modalEl.querySelector(".ot-amend-box");
    if (!box) return;
    var diffEl = modalEl.querySelector("#omAmendLiveDiff");
    if (!diffEl) {
      diffEl = document.createElement("div");
      diffEl.id = "omAmendLiveDiff";
      diffEl.className = "ot-amend-diff num";
      box.appendChild(diffEl);
    }
    var origLmt = Number(options.limitPrice);
    var origQty = Number(options.totalQty || options.qty || 0);
    var filledQty = Math.max(0, Number(options.filled || 0));
    var sideUp = String(options.side || "").toUpperCase();
    var isLinked = !!(options.ocaGroup || Number(options.parentId || 0) > 0 || (options.legRole && options.legRole !== "single") || (Array.isArray(options.childOrderIds) && options.childOrderIds.length));
    var isLinkedExit = !!(options.legRole === "take_profit" || options.legRole === "stop_loss" || options.legRole === "child" || Number(options.parentId || 0) > 0 || options.ocaGroup);
    var isLinkedParent = !isLinkedExit && (options.legRole === "parent" || (Array.isArray(options.childOrderIds) && options.childOrderIds.length > 0));
    var l1 = { bid: 0, ask: 0, delayed: false };
    var posSigned = (options.positionQty != null && isFinite(Number(options.positionQty))) ? Number(options.positionQty) : null;

    function _sameClientAndCon(row) {
      if (options.clientId != null && row.client_id != null && Number(row.client_id) !== Number(options.clientId)) return false;
      if (Number(options.conId || 0) > 0 && Number(row.con_id || 0) > 0 && Number(row.con_id) !== Number(options.conId)) return false;
      return true;
    }

    function calcLinkedCover() {
      var parentRem = 0;
      var pid = Number(options.parentId || 0);
      var wantParentSide = sideUp === "SELL" ? "BUY" : (sideUp === "BUY" ? "SELL" : "");
      if (pid > 0 && options.symbol) {
        var symOrds = ordersForSymbol(options.symbol);
        var hits = [];
        for (var i = 0; i < symOrds.length; i++) {
          var row = symOrds[i];
          if (!row || Number(row.ib_order_id || 0) !== pid || !_sameClientAndCon(row)) continue;
          if (wantParentSide && String(row.side || "").toUpperCase() !== wantParentSide) continue;
          hits.push(row);
        }
        if (hits.length > 1) return { ambiguous: true };
        if (hits.length === 1) {
          var rRem = Number(hits[0].remaining != null ? hits[0].remaining : hits[0].qty || 0);
          if (isFinite(rRem) && rRem > 0) parentRem = rRem;
        }
      }
      var posCover = 0;
      if (posSigned != null) {
        if (sideUp === "SELL" && posSigned > 0) posCover = posSigned;
        else if (sideUp === "BUY" && posSigned < 0) posCover = Math.abs(posSigned);
      }
      if (posSigned == null && parentRem <= 0) return null;
      return { cover: posCover + parentRem, ambiguous: false };
    }

    function calcMaxChildRem() {
      var myOid = Number(options.orderId || 0);
      if (!myOid || !options.symbol) return 0;
      var wantChildSide = sideUp === "BUY" ? "SELL" : (sideUp === "SELL" ? "BUY" : "");
      var symOrds = ordersForSymbol(options.symbol);
      var mx = 0;
      for (var i = 0; i < symOrds.length; i++) {
        var row = symOrds[i];
        if (!row || Number(row.parent_id || 0) !== myOid || !_sameClientAndCon(row)) continue;
        if (wantChildSide && String(row.side || "").toUpperCase() !== wantChildSide) continue;
        var rRem = Number(row.remaining != null ? row.remaining : row.qty || 0);
        if (isFinite(rRem) && rRem > mx) mx = rRem;
      }
      return mx;
    }

    function paintDiff() {
      var lmtIn = modalEl.querySelector("#omAmendLmt");
      var qtyIn = modalEl.querySelector("#omAmendQty");
      var nextLmt = lmtIn ? parseFloat(lmtIn.value) : NaN;
      var nextQty = qtyIn && !qtyIn.disabled ? Math.round(parseFloat(qtyIn.value)) : NaN;
      var parts = [];
      var errMsg = "";
      var overWarn = "";
      if (qtyIn && !qtyIn.disabled && isFinite(nextQty)) {
        if (nextQty <= 0 || (filledQty > 0 && nextQty <= filledQty)) {
          errMsg = filledQty > 0 ? ("新总数量必须严格大于已成交 " + filledQty) : "新委托数量必须大于 0";
        } else {
          if (origQty > 0) {
            var dq = nextQty - origQty;
            if (dq !== 0) {
              var qNote = filledQty > 0 ? ("（剩余 " + (nextQty - filledQty) + "）") : "";
              parts.push("数量 " + origQty + " → " + nextQty + " (" + (dq > 0 ? "+" : "") + dq + ")" + qNote);
              if (isLinked) parts.push("IBKR 单笔改量，关联他腿保持原数量");
            }
          }
          var nextRem = Math.max(0, nextQty - filledQty);
          if (isLinkedExit) {
            var covInfo = calcLinkedCover();
            if (covInfo && covInfo.ambiguous) {
              overWarn = "关联主单匹配不唯一，覆盖敞口未知，请核对当前持仓与主单余量，避免超出部分反向开仓";
            } else if (covInfo && covInfo.cover != null && nextRem > covInfo.cover + 1e-6) {
              overWarn = "平仓关联单剩余数量 (" + nextRem + ") 超出当前持仓+主单敞口 (" + covInfo.cover + ")，超出部分成交将反向开仓";
            }
          } else if (isLinkedParent) {
            var maxChild = calcMaxChildRem();
            var posSame = posSigned != null ? ((sideUp === "BUY" && posSigned > 0) ? posSigned : ((sideUp === "SELL" && posSigned < 0) ? Math.abs(posSigned) : 0)) : 0;
            if (maxChild > 0 && maxChild > posSame + nextRem + 1e-6) {
              overWarn = "主单缩量后敞口 (" + (posSame + nextRem) + ") 小于关联子单剩余数量 (" + maxChild + ")，主单成交后子单超出部分将反向开仓";
            }
          }
        }
      }
      if (isFinite(origLmt) && origLmt > 0 && isFinite(nextLmt) && nextLmt > 0) {
        var delta = nextLmt - origLmt;
        if (Math.abs(delta) >= 1e-6) {
          var pct = (delta / origLmt) * 100;
          var sign = delta > 0 ? "+" : "";
          parts.push("限价 " + origLmt.toFixed(2) + " → " + nextLmt.toFixed(2) + " (" + sign + pct.toFixed(2) + "%)");
        }
      }
      var crossWarn = "";
      if (isFinite(nextLmt) && nextLmt > 0) {
        if (sideUp === "BUY" && l1.ask > 0 && nextLmt >= l1.ask) {
          crossWarn = "新限价已触及/穿过卖一 (" + l1.ask.toFixed(2) + ")，提交后可能立即成交";
        } else if (sideUp === "SELL" && l1.bid > 0 && nextLmt <= l1.bid) {
          crossWarn = "新限价已触及/穿过买一 (" + l1.bid.toFixed(2) + ")，提交后可能立即成交";
        } else if (parts.length && (l1.bid > 0 || l1.ask > 0)) {
          parts.push("盘口 " + fmtPx(l1.bid) + " / " + fmtPx(l1.ask) + (l1.delayed ? "（延时）" : ""));
        }
      }
      if (!errMsg && !parts.length && !crossWarn && !overWarn) {
        diffEl.innerHTML = "";
        diffEl.hidden = true;
      } else {
        diffEl.hidden = false;
        diffEl.innerHTML =
          (errMsg ? '<div class="ot-amend-err">' + esc(errMsg) + "</div>" : "") +
          (parts.length ? "<div>" + esc(parts.join(" · ")) + "</div>" : "") +
          (overWarn ? '<div class="ot-amend-cross">' + esc(overWarn) + "</div>" : "") +
          (crossWarn ? '<div class="ot-amend-cross">' + esc(crossWarn) + "</div>" : "");
      }
      var okBtn = modalEl.querySelector('[data-ma="ok"]');
      if (okBtn && options.canAmend !== false && !modalEl._busy) {
        okBtn.disabled = !!errMsg;
      }
    }

    var lmtInput = modalEl.querySelector("#omAmendLmt");
    if (lmtInput) lmtInput.addEventListener("input", paintDiff);
    var stopInput = modalEl.querySelector("#omAmendStop");
    bindStopFollow(stopInput, lmtInput, options);
    if (stopInput) stopInput.addEventListener("input", paintDiff);
    var qtyInput = modalEl.querySelector("#omAmendQty");
    if (qtyInput) qtyInput.addEventListener("input", paintDiff);
    paintDiff();

    if (options.symbol && typeof root.fetch === "function") {
      var isOpt = String(options.secType || "STK").toUpperCase() === "OPT";
      var qUrl = "/api/order-ticket/context?symbol=" + encodeURIComponent(options.symbol) + "&sec_type=" + (isOpt ? "OPT" : "STK");
      if (isOpt && options.expiry && options.strike && options.right) {
        qUrl += "&expiry=" + encodeURIComponent(options.expiry) + "&strike=" + encodeURIComponent(String(options.strike)) + "&right=" + encodeURIComponent(options.right);
      }
      root.fetch(qUrl, { credentials: "same-origin" })
        .then(function (r) { return r && r.ok ? r.json() : null; })
        .then(function (ctx) {
          if (!ctx) return;
          if (ctx.position && ctx.position.qty != null && isFinite(Number(ctx.position.qty))) {
            posSigned = Number(ctx.position.qty);
          } else if (ctx.position === null) {
            posSigned = 0;
          }
          var src = isOpt ? (ctx.opt_quote || {}) : (ctx.quote || ctx);
          l1.bid = Number(src.bid || 0);
          l1.ask = Number(src.ask || 0);
          var mdt = Number(src.market_data_type || ctx.market_data_type || 1);
          l1.delayed = !!(src.delayed || mdt >= 3);
          var qBox = modalEl.querySelector("#omAmendOptQ");
          if (qBox && (l1.bid > 0 || l1.ask > 0)) {
            var mid = (l1.bid > 0 && l1.ask > 0) ? ((l1.bid + l1.ask) / 2) : (Number(src.mid || 0));
            var disAttr = l1.delayed ? ' disabled title="延时行情禁用快捷填价"' : "";
            var btns = [];
            if (l1.bid > 0) btns.push('<button type="button" class="otqbtn" data-fill-lmt="' + l1.bid.toFixed(2) + '"' + disAttr + ">买一 " + l1.bid.toFixed(2) + "</button>");
            if (mid > 0) btns.push('<button type="button" class="otqbtn" data-fill-lmt="' + mid.toFixed(2) + '"' + disAttr + ">Mid " + mid.toFixed(2) + "</button>");
            if (l1.ask > 0) btns.push('<button type="button" class="otqbtn" data-fill-lmt="' + l1.ask.toFixed(2) + '"' + disAttr + ">卖一 " + l1.ask.toFixed(2) + "</button>");
            if (btns.length) {
              qBox.innerHTML = "<span>" + (l1.delayed ? "盘口（延时）：" : "快捷填价：") + "</span>" + btns.join("");
              qBox.hidden = false;
            }
          }
          paintDiff();
        })
        .catch(function () {});
    }
  }

  var CTX_ESC_ID = "desk-ctx-menu";
  var ctxState = null;

  function closeContextMenu() {
    ctxState = null;
    if (root.DeskCore && root.DeskCore.popEsc) root.DeskCore.popEsc(CTX_ESC_ID);
    var m = $("desk-ctx-menu");
    if (m) {
      m.hidden = true;
      m.classList.remove("on");
      m.innerHTML = "";
    }
  }

  function isSymbolFollowed(sym) {
    if (!sym || !root.DeskPanel) return false;
    if (typeof root.DeskPanel.isFollowed === "function") return !!root.DeskPanel.isFollowed(sym);
    if (typeof root.DeskPanel.isWatched === "function") return !!root.DeskPanel.isWatched(sym);
    return false;
  }

  function openContextMenu(spec) {
    if (typeof document === "undefined" || !spec || !spec.symbol) return;
    var sym = cleanSym(spec.symbol);
    if (!sym) return;
    var m = $("desk-ctx-menu");
    if (!m) {
      m = document.createElement("div");
      m.id = "desk-ctx-menu";
      m.className = "desk-ctx-menu";
      m.setAttribute("role", "menu");
      if (document.body && document.body.appendChild) document.body.appendChild(m);
    }
    var followed = isSymbolFollowed(sym);
    ctxState = { symbol: sym, rowKey: spec.rowKey || "", inBooks: !!spec.inBooks };
    m.innerHTML =
      '<div class="desk-ctx-hd num">' + esc(sym) + "</div>" +
      '<button type="button" class="desk-ctx-item up" role="menuitem" data-ctx-act="buy">买入</button>' +
      '<button type="button" class="desk-ctx-item down" role="menuitem" data-ctx-act="sell">卖出</button>' +
      '<button type="button" class="desk-ctx-item" role="menuitem" data-ctx-act="opt">期权链</button>' +
      '<div class="desk-ctx-sep"></div>' +
      '<button type="button" class="desk-ctx-item" role="menuitem" data-ctx-act="follow">' + (followed ? "取消关注" : "加入关注") + "</button>" +
      '<button type="button" class="desk-ctx-item" role="menuitem" data-ctx-act="detail">个股详情</button>';
    var vw = Number(root.innerWidth) || 1280;
    var vh = Number(root.innerHeight) || 800;
    var x = Math.max(8, Math.min(vw - 172, Number(spec.x) || 8));
    var y = Math.max(8, Math.min(vh - 210, Number(spec.y) || 8));
    if (m.style) {
      m.style.left = x + "px";
      m.style.top = y + "px";
    }
    m.hidden = false;
    if (m.classList) m.classList.add("on");
    if (root.DeskCore && root.DeskCore.pushEsc) root.DeskCore.pushEsc(CTX_ESC_ID, closeContextMenu);
  }

  function runContextAction(act) {
    var st = ctxState;
    closeContextMenu();
    if (!st || !st.symbol) return;
    var sym = st.symbol;
    if (act === "buy" || act === "sell") {
      if (st.inBooks && st.rowKey && root.DeskBooks && typeof root.DeskBooks.openRowActionByKey === "function") {
        root.DeskBooks.openRowActionByKey(st.rowKey, act);
        return;
      }
      if (root.OrderHub && typeof root.OrderHub.openGlobalDrawer === "function") {
        root.OrderHub.openGlobalDrawer({ symbol: sym, action: act });
      }
      return;
    }
    if (act === "opt") {
      root._sTab = "期权链";
      if (root.location) root.location.hash = "stock/" + encodeURIComponent(sym);
      return;
    }
    if (act === "follow") {
      if (root.DeskPanel && typeof root.DeskPanel.toggleFollow === "function") root.DeskPanel.toggleFollow(sym);
      else if (root.DeskPanel && typeof root.DeskPanel.toggleWatch === "function") root.DeskPanel.toggleWatch(sym);
      return;
    }
    if (act === "detail") {
      if (root.location) root.location.hash = "stock/" + encodeURIComponent(sym);
    }
  }

  function triggerHeaderCols(th) {
    if (!th || !th.closest) return false;
    var btn = null;
    if (th.closest("#books-th")) btn = $("books-cols");
    else if (th.closest("#desk-th")) btn = $("btn-cols");
    else if (th.closest("#scr-th")) btn = $("scr-cols") || (document.querySelector && document.querySelector("[data-scr-cols]"));
    if (btn && !btn.hidden && typeof btn.click === "function") {
      btn.click();
      return true;
    }
    return false;
  }

  if (typeof document !== "undefined" && document.addEventListener) {
    document.addEventListener("contextmenu", function (ev) {
      if (!ev || !ev.target || !ev.target.closest) return;
      var th = ev.target.closest("#books-th th, #desk-th th, #scr-th th");
      if (th) {
        if (triggerHeaderCols(th)) {
          if (ev.preventDefault) ev.preventDefault();
          closeContextMenu();
        }
        return;
      }
      var tr = ev.target.closest("#books-tb tr[data-symbol], #desk-tb tr[data-symbol], #scr-tb tr[data-symbol]");
      if (!tr || (tr.classList && (tr.classList.contains("tot") || tr.classList.contains("empty-row")))) return;
      var sym = cleanSym(tr.getAttribute("data-symbol"));
      if (!sym) return;
      if (ev.preventDefault) ev.preventDefault();
      openContextMenu({
        symbol: sym,
        rowKey: tr.getAttribute("data-row-key") || "",
        inBooks: !!(tr.closest && tr.closest("#books-tb")),
        x: ev.clientX,
        y: ev.clientY
      });
    });

    document.addEventListener("click", function (ev) {
      var ctxBtn = ev && ev.target && ev.target.closest ? ev.target.closest("#desk-ctx-menu [data-ctx-act]") : null;
      if (ctxBtn) {
        if (ev.preventDefault) ev.preventDefault();
        runContextAction(ctxBtn.getAttribute("data-ctx-act"));
        return;
      }
      if (ctxState && !(ev && ev.target && ev.target.closest && ev.target.closest("#desk-ctx-menu"))) {
        closeContextMenu();
      }
      var foldBtn = ev && ev.target && ev.target.closest ? ev.target.closest('.dh-ord-slot [data-o="ordfold"]') : null;
      if (foldBtn && root.IbkrTicketV7 && root.IbkrTicketV7.toggleOrderGroupFold) {
        ev.preventDefault();
        root.IbkrTicketV7.toggleOrderGroupFold(foldBtn.getAttribute("data-fold-key") || "");
        patchAllPinnedOrders();
        return;
      }
      var fillBtn = ev && ev.target && ev.target.closest ? ev.target.closest("[data-dh-fill-toggle]") : null;
      if (fillBtn) {
        ev.preventDefault();
        var detF = fillBtn.closest ? fillBtn.closest(".detail") : null;
        var symF = cleanSym((detF && detF.getAttribute && detF.getAttribute("data-sym")) || (root.DeskPanel && root.DeskPanel.activeSymbol && root.DeskPanel.activeSymbol()) || "");
        if (symF) {
          fillsExpandedBySym[symF] = !fillsExpandedBySym[symF];
          patchAllPinnedOrders();
        }
        return;
      }
      var ordBtn = ev && ev.target && ev.target.closest ? ev.target.closest('.dh-ord-slot [data-o="ordamend"], .dh-ord-slot [data-o="ordcancel"]') : null;
      if (ordBtn && root.IbkrTicketV7 && root.IbkrTicketV7.dispatchOpenOrderAction) {
        ev.preventDefault();
        var detOrd = ordBtn.closest ? ordBtn.closest(".detail") : null;
        var symOrd = cleanSym((detOrd && detOrd.getAttribute && detOrd.getAttribute("data-sym")) || (root.DeskPanel && root.DeskPanel.activeSymbol && root.DeskPanel.activeSymbol()) || "");
        var actOrd = ordBtn.getAttribute("data-o");
        var keyOrd = ordBtn.getAttribute("data-ord-key") || ordBtn.getAttribute("data-idx");
        root.IbkrTicketV7.dispatchOpenOrderAction(
          { symbol: symOrd, openOrders: ordersForSymbol(symOrd) },
          actOrd,
          keyOrd,
          function () { if (root.OrderHub && root.OrderHub.refreshSnapshot) root.OrderHub.refreshSnapshot(); }
        );
        return;
      }
      var bboBtn = ev && ev.target && ev.target.closest ? ev.target.closest("[data-bbo-pick]") : null;
      if (bboBtn && !bboBtn.disabled) {
        ev.preventDefault();
        var pxVal = parseFloat(bboBtn.getAttribute("data-bbo-px") || "");
        var pick = bboBtn.getAttribute("data-bbo-pick");
        if (!isFinite(pxVal) || pxVal <= 0) return;
        var detBbo = bboBtn.closest ? bboBtn.closest(".detail") : null;
        var symBbo = cleanSym((detBbo && detBbo.getAttribute && detBbo.getAttribute("data-sym")) || (root.DeskPanel && root.DeskPanel.activeSymbol && root.DeskPanel.activeSymbol()) || "");
        if (isTicketMode() && detBbo && detBbo.querySelector) {
          var tNode = detBbo.querySelector('[data-insp-ticket="1"] [data-order-ticket]');
          var tCtrl = tNode && root.IbkrOrderTicket && root.IbkrOrderTicket.get ? root.IbkrOrderTicket.get(tNode) : null;
          if (tCtrl && typeof tCtrl.setLimitPrice === "function") {
            tCtrl.setLimitPrice(pxVal);
            return;
          }
        }
        if (root.OrderHub && root.OrderHub.openGlobalDrawer) {
          root.OrderHub.openGlobalDrawer({ symbol: symBbo, secType: "STK", action: pick === "ask" ? "buy" : "sell", limitPrice: pxVal });
        }
        return;
      }
      var btn = ev && ev.target && ev.target.closest ? ev.target.closest("[data-insp-mode]") : null;
      if (!btn) return;
      ev.preventDefault();
      var mode = btn.getAttribute("data-insp-mode");
      if (mode === "quote") {
        closeDockedTicket();
        leaveAuto();
        preferredMode = "quote";
        return;
      }
      if (mode === "own") return enterOwn();
      if (mode === "auto") {
        var detAuto = btn.closest(".detail");
        enterAuto((detAuto && detAuto.getAttribute("data-sym")) || (root.DeskPanel && root.DeskPanel.activeSymbol && root.DeskPanel.activeSymbol()) || "");
        return;
      }
      if (mode === "ticket" && root.OrderHub && root.OrderHub.openGlobalDrawer) {
        var detMode = btn.closest ? btn.closest(".detail") : null;
        var sym = cleanSym((detMode && detMode.getAttribute && detMode.getAttribute("data-sym")) || (root.DeskPanel && root.DeskPanel.activeSymbol && root.DeskPanel.activeSymbol()) || "");
        root.OrderHub.openGlobalDrawer({ symbol: sym, resumeOnly: true });
      }
    });
  }
  if (typeof root !== "undefined" && root.addEventListener) {
    root.addEventListener("hashchange", closeContextMenu);
  }

  root.DeskInspector = {
    DEFAULT_WIDTH: DEFAULT_WIDTH,
    MIN_WIDTH: MIN_WIDTH,
    MAX_WIDTH: MAX_WIDTH,
    isSideHidden: isSideHidden,
    setSideHidden: setSideHidden,
    getWidth: getWidth,
    setWidth: setWidth,
    getPreferredMode: getPreferredMode,
    setPreferredMode: setPreferredMode,
    bboStripHtml: bboStripHtml,
    modeBarHtml: modeBarHtml,
    headerFooterHtml: headerFooterHtml,
    syncHeader: syncHeader,
    syncOwn: syncOwn,
    topOrdersHtml: topOrdersHtml,
    ordersForSymbol: ordersForSymbol,
    onSnapshot: onSnapshot,
    ingestSymbolOpenOrders: ingestSymbolOpenOrders,
    applyOptimisticAmend: applyOptimisticAmend,
    applyOptimisticCancel: applyOptimisticCancel,
    applyOptimisticCancelPending: applyOptimisticCancelPending,
    applyOptimisticGlobalCancel: applyOptimisticGlobalCancel,
    patchBbo: patchBbo,
    canDockCurrentView: canDockCurrentView,
    isTicketMode: isTicketMode,
    openDockedTicket: openDockedTicket,
    closeDockedTicket: closeDockedTicket,
    enterTicketForSymbol: enterTicketForSymbol,
    openAuto: openAuto,
    syncInspectorForSymbol: syncInspectorForSymbol,
    syncActiveSymbol: syncActiveSymbol,
    bindAmendDiffAndSpread: bindAmendDiffAndSpread,
    openContextMenu: openContextMenu,
    closeContextMenu: closeContextMenu
  };
})(typeof window !== "undefined" ? window : globalThis);
