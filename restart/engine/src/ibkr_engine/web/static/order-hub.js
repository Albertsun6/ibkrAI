/* 合天全站统一交易调度总线与右侧滑出式下单抽屉（window.OrderHub）。
   保证同一时刻最多只存在一个可编辑下单实例（单实例 + async epoch 防串包），统一派发预览、撤单、改价与全撤。 */
(function (root) {
  "use strict";

  var DRAWER_ID = "global-order-drawer";
  var DRAWER_MASK_ID = "global-order-drawer-mask";
  var ESC_ID = "order-hub-drawer";
  var hubEpoch = 0;
  var autoMirroredTicket = false;

  function esc(v) {
    if (root.DeskCore && root.DeskCore.esc) return root.DeskCore.esc(v);
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function cleanSym(s) {
    if (root.DeskCore && root.DeskCore.cleanSymbol) return root.DeskCore.cleanSymbol(s);
    return String(s == null ? "" : s).trim().toUpperCase().replace(/ /g, ".");
  }

  function toast(msg, kind) {
    if (root.DeskCore && root.DeskCore.toast) root.DeskCore.toast(msg, kind);
  }

  function refreshSnapshot() {
    if (root.DeskBooks && root.DeskBooks.refreshSnapshot) {
      return root.DeskBooks.refreshSnapshot();
    }
    if (root.DeskPanel && root.DeskPanel.syncSnapshot) {
      return root.DeskPanel.syncSnapshot();
    }
    return Promise.resolve();
  }

  function notifyOrderMutation(ev) {
    if (!ev || typeof ev !== "object") return false;
    var op = String(ev.op || "");
    var mSeq = Number(ev.snapshotSeq || ev.snapshot_seq || 0);
    var mEp = String(ev.snapshotEpoch || ev.snapshot_epoch || "");
    if (mSeq > 0 && root.__PANEL_LIVE && typeof root.__PANEL_LIVE.noteMutationSeq === "function") {
      root.__PANEL_LIVE.noteMutationSeq(mSeq, mEp);
    }
    if (root.DeskInspector) {
      if (op === "amend" && root.DeskInspector.applyOptimisticAmend) {
        root.DeskInspector.applyOptimisticAmend(ev);
      } else if (op === "cancel" && root.DeskInspector.applyOptimisticCancel) {
        root.DeskInspector.applyOptimisticCancel(ev);
      } else if (op === "cancel_pending" && root.DeskInspector.applyOptimisticCancelPending) {
        root.DeskInspector.applyOptimisticCancelPending(ev);
      } else if (op === "global_cancel" && root.DeskInspector.applyOptimisticGlobalCancel) {
        root.DeskInspector.applyOptimisticGlobalCancel(ev);
      }
    }
    if (root.DeskBooks && root.DeskBooks.applyOptimisticOrderMutation) {
      root.DeskBooks.applyOptimisticOrderMutation(ev);
    }
    if (root.IbkrOrderTicket && root.IbkrOrderTicket.notifyOrderMutation) {
      root.IbkrOrderTicket.notifyOrderMutation(ev);
    }
    if (root.DeskOrdersHelper && root.DeskOrdersHelper.refreshHistoryIfOpen) {
      root.DeskOrdersHelper.refreshHistoryIfOpen(ev);
    }
    if (root.DeskChart && root.DeskChart.applyOptimisticOrderMutation) {
      root.DeskChart.applyOptimisticOrderMutation(ev);
    }
    if (root.DeskPanel && root.DeskPanel.applyOptimisticOrderMutation) {
      root.DeskPanel.applyOptimisticOrderMutation(ev);
    } else if (ev.symbol && root.DeskPanel && root.DeskPanel.onTicketCommitted) {
      root.DeskPanel.onTicketCommitted(cleanSym(ev.symbol));
    }
    return true;
  }

  function destroyTicketIn(containerEl) {
    if (!containerEl || !root.IbkrOrderTicket) return;
    var nodes = [];
    if (containerEl.hasAttribute && containerEl.hasAttribute("data-order-ticket")) {
      nodes.push(containerEl);
    } else if (containerEl.querySelectorAll) {
      containerEl.querySelectorAll("[data-order-ticket]").forEach(function (n) { nodes.push(n); });
    }
    nodes.forEach(function (n) {
      if (root.IbkrOrderTicket.destroy) root.IbkrOrderTicket.destroy(n);
    });
  }

  function destroyOtherTickets(keepNode) {
    if (typeof document === "undefined" || !document.querySelectorAll || !root.IbkrOrderTicket) return;
    document.querySelectorAll("[data-order-ticket]").forEach(function (n) {
      if (keepNode && (n === keepNode || (keepNode.contains && keepNode.contains(n)))) return;
      if (root.IbkrOrderTicket.destroy) root.IbkrOrderTicket.destroy(n);
      var host = n.closest ? n.closest('[data-insp-ticket="1"]') : null;
      var det = n.closest ? n.closest(".detail") : null;
      if (det && keepNode && det.contains && det.contains(keepNode)) return;
      if (host) {
        host.hidden = true;
        host.innerHTML = "";
      }
      if (det) {
        if (det.classList && det.classList.remove) det.classList.remove("is-ticket-mode", "is-auto-mode", "is-own-mode");
        if (det.querySelectorAll) {
          det.querySelectorAll("[data-insp-mode]").forEach(function (btn) {
            var isQ = btn.getAttribute("data-insp-mode") === "quote";
            if (btn.classList && btn.classList.toggle) btn.classList.toggle("on", isQ);
            if (btn.setAttribute) btn.setAttribute("aria-selected", isQ ? "true" : "false");
          });
        }
      }
    });
  }

  function ensureDrawerDom() {
    if (typeof document === "undefined" || !document.body) return null;
    var mask = document.getElementById(DRAWER_MASK_ID);
    if (!mask) {
      mask = document.createElement("div");
      mask.id = DRAWER_MASK_ID;
      mask.className = "ot-drawer-mask";
      mask.onclick = function () { closeGlobalDrawer(); };
      document.body.appendChild(mask);
    }
    var drawer = document.getElementById(DRAWER_ID);
    if (!drawer) {
      drawer = document.createElement("aside");
      drawer.id = DRAWER_ID;
      drawer.className = "ot-global-drawer";
      drawer.setAttribute("aria-label", "统一下单抽屉");
      document.body.appendChild(drawer);
    }
    return { mask: mask, drawer: drawer };
  }

  function closeGlobalDrawer() {
    hubEpoch += 1;
    autoMirroredTicket = false;
    if (root.DeskCore && root.DeskCore.popEsc) root.DeskCore.popEsc(ESC_ID);
    if (root.DeskInspector && root.DeskInspector.closeDockedTicket) root.DeskInspector.closeDockedTicket();
    if (typeof document === "undefined") return;
    var mask = document.getElementById(DRAWER_MASK_ID);
    var drawer = document.getElementById(DRAWER_ID);
    if (drawer) {
      destroyTicketIn(drawer);
      drawer.classList.remove("on");
      drawer.innerHTML = "";
    }
    if (mask) {
      mask.classList.remove("on");
      mask.classList.remove("is-light");
    }
  }

  function currentDetailSymbol() {
    if (typeof location === "undefined") return "";
    var m = (location.hash || "").match(/^#stock\/([^?&/]+)/);
    return m ? cleanSym(decodeURIComponent(m[1])) : "";
  }

  function mountTicketInto(host, spec) {
    if (!host || !root.IbkrOrderTicket) return null;
    var sym = cleanSym((spec && spec.symbol) || host.getAttribute("data-symbol") || "AAPL") || "AAPL";
    host.setAttribute("data-order-ticket", "");
    host.setAttribute("data-symbol", sym);
    destroyOtherTickets(host);
    var existing = root.IbkrOrderTicket.get && root.IbkrOrderTicket.get(host);
    if (existing && spec && spec.resumeOnly) return existing;
    var ctrl = existing ||
      (root.IbkrOrderTicket.mount && root.IbkrOrderTicket.mount(host, { deferSeed: !!(spec && (spec.previewPayload || spec.draft)) }));
    if (ctrl && spec && spec.previewPayload && ctrl.applyCanonicalPayload) {
      ctrl.applyCanonicalPayload(spec.previewPayload, spec.previewOpts || {});
    } else if (ctrl && spec && spec.draft && ctrl.applyDraft) {
      ctrl.applyDraft(spec.draft);
    } else if (ctrl && spec && (spec.symbol || spec.secType || spec.action || spec.limitPrice)) {
      if (ctrl.selectContract) {
        ctrl.selectContract(Object.assign({}, spec, { symbol: sym }));
      }
    } else if (ctrl && ctrl.refresh) {
      ctrl.refresh();
    }
    return ctrl;
  }

  function activeContextSymbol() {
    var detailSym = currentDetailSymbol();
    if (detailSym) return detailSym;
    if (root.DeskPanel && typeof root.DeskPanel.activeSymbol === "function") {
      var act = cleanSym(root.DeskPanel.activeSymbol());
      if (act) return act;
    }
    if (root.DeskBooks && typeof root.DeskBooks.positions === "function") {
      var list = root.DeskBooks.positions() || [];
      for (var i = 0; i < list.length; i++) {
        if (list[i] && !list[i].is_locked_grant && cleanSym(list[i].symbol)) {
          return cleanSym(list[i].symbol);
        }
      }
    }
    return "";
  }

  function openGlobalDrawer(spec) {
    var s = spec || {};
    if (!s.forceFloating && root.DeskInspector && root.DeskInspector.canDockCurrentView && root.DeskInspector.canDockCurrentView()) {
      var oldMask = typeof document !== "undefined" ? document.getElementById(DRAWER_MASK_ID) : null;
      var oldDrawer = typeof document !== "undefined" ? document.getElementById(DRAWER_ID) : null;
      if (oldDrawer) { destroyTicketIn(oldDrawer); oldDrawer.classList.remove("on"); oldDrawer.innerHTML = ""; }
      if (oldMask) { oldMask.classList.remove("on"); oldMask.classList.remove("is-light"); }
      if (root.DeskCore && root.DeskCore.popEsc) root.DeskCore.popEsc(ESC_ID);
      hubEpoch += 1;
      var dockSym = cleanSym(s.symbol || activeContextSymbol() || "AAPL") || "AAPL";
      return root.DeskInspector.openDockedTicket(Object.assign({}, s, { symbol: dockSym }), mountTicketInto);
    }
    var dom = ensureDrawerDom();
    if (!dom) return null;
    hubEpoch += 1;
    var sym = cleanSym(s.symbol || activeContextSymbol() || "AAPL") || "AAPL";
    destroyTicketIn(dom.drawer);
    dom.drawer.innerHTML =
      '<div class="ot-drawer-body"><div data-order-ticket data-symbol="' + esc(sym) +
      '" data-editable-symbol="1" data-drawer="1"></div></div>';
    var host = dom.drawer.querySelector("[data-order-ticket]");
    if (host) {
      host.addEventListener("ot:drawerclose", function () { closeGlobalDrawer(); });
    }
    dom.mask.classList.add("on");
    dom.mask.classList.add("is-light");
    dom.drawer.classList.add("on");
    if (!s.skipEsc && root.DeskCore && root.DeskCore.pushEsc) {
      root.DeskCore.pushEsc(ESC_ID, closeGlobalDrawer);
    }
    return mountTicketInto(host, Object.assign({}, s, { symbol: sym }));
  }

  function openTicket(spec) {
    autoMirroredTicket = false;
    return openGlobalDrawer(Object.assign({}, spec || {}));
  }

  function openTicketFromPreview(payload, opts) {
    var p = Object.assign({}, payload || {});
    var o = opts || {};
    autoMirroredTicket = !!o._autoMirrored;
    delete p.preview_id;
    var sym = cleanSym(p.symbol || currentDetailSymbol() || "AAPL") || "AAPL";
    return openGlobalDrawer({
      symbol: sym,
      skipEsc: !!o.skipEsc,
      previewPayload: p,
      previewOpts: Object.assign({ aiInitiated: !!p.ai_initiated }, o),
    });
  }

  function closeAutoMirroredTicket() {
    if (!autoMirroredTicket) return false;
    closeGlobalDrawer();
    return true;
  }

  function toggleQuickDrawer() {
    if (root.DeskInspector && root.DeskInspector.isTicketMode && root.DeskInspector.isTicketMode()) {
      root.DeskInspector.closeDockedTicket();
      return;
    }
    var drawer = typeof document !== "undefined" ? document.getElementById(DRAWER_ID) : null;
    if (drawer && drawer.classList.contains("on")) {
      closeGlobalDrawer();
      return;
    }
    openGlobalDrawer({ symbol: activeContextSymbol() || "" });
  }

  function openPreview(opts) {
    var o = Object.assign({}, opts || {});
    if (root.OrderModal && root.OrderModal.openPreview) {
      return root.OrderModal.openPreview(o) !== false;
    }
    return false;
  }

  function openPreviewFromServer(rec, opts) {
    if (!rec || !rec.sheet) return false;
    var o = opts || {};
    var isAi = !!rec.ai_initiated;
    var replaceOpen = !!o.replaceOpen;
    var supersedesPreviewId = String(o.supersedesPreviewId || "");
    var modalIsOpen = !!(root.OrderModal && root.OrderModal.isOpen && root.OrderModal.isOpen());
    var modalIsBusy = !!(root.OrderModal && root.OrderModal.isBusy && root.OrderModal.isBusy());
    var mSt = root.OrderModal && typeof root.OrderModal.activeState === "function" ? root.OrderModal.activeState() : null;
    var curAiPid = mSt ? (mSt.aiPreviewId || mSt.aiActionPreviewId || "") : "";
    var canReplace = !!(replaceOpen && !modalIsBusy && curAiPid && (!supersedesPreviewId || curAiPid === supersedesPreviewId));
    var modalBusy = !!(isAi && modalIsOpen && !canReplace);
    if (!modalBusy && rec.canonical_payload && typeof rec.canonical_payload === "object" && root.IbkrOrderTicket) {
      openTicketFromPreview(rec.canonical_payload, {
        aiInitiated: isAi,
        skipEsc: true,
        _autoMirrored: true,
        utterance: (rec.sheet && rec.sheet.utterance) || rec.canonical_payload.utterance || "",
      });
    }
    return openPreview({
      sheet: rec.sheet,
      previewId: rec.preview_id || "",
      aiInitiated: isAi,
      replaceOpen: replaceOpen,
      supersedesPreviewId: supersedesPreviewId,
      readonly: !!(rec.readonly || rec.can_transmit === false),
      accountMode: rec.account_mode || "",
      accountModeZh: rec.account_mode_zh || "",
      paperAccountError: rec.paper_account_error || "",
      utterance: (rec.sheet && rec.sheet.utterance) || (rec.canonical_payload && rec.canonical_payload.utterance) || "",
      payload: Object.assign(
        {},
        rec.canonical_payload || {},
        rec.preview_id ? { preview_id: rec.preview_id } : {},
        isAi ? { ai_initiated: true } : {}
      ),
    });
  }

  function openActionPreview(opts) {
    if (root.OrderModal && root.OrderModal.openActionPreview) {
      return root.OrderModal.openActionPreview(opts);
    }
    return false;
  }

  function cancelOrder(row) {
    if (root.OrderModal && root.OrderModal.openCancel) {
      root.OrderModal.openCancel(row);
    }
  }

  function _findLiveOrderForAmend(row) {
    if (!row || typeof row !== "object") return null;
    var list = [];
    if (row.symbol && root.DeskInspector && typeof root.DeskInspector.ordersForSymbol === "function") {
      list = root.DeskInspector.ordersForSymbol(row.symbol) || [];
    }
    if (!list.length && root.DeskPanel && typeof root.DeskPanel.latestSnapshot === "function") {
      var snap = root.DeskPanel.latestSnapshot();
      if (snap && Array.isArray(snap.open_orders)) list = snap.open_orders;
    }
    var pid = Number(row.permId || row.perm_id || 0);
    var oid = Number(row.orderId || row.ib_order_id || 0);
    var did = String(row.draftId || row.draft_id || "");
    var isMan = !!row.manual;
    for (var i = 0; i < list.length; i++) {
      var item = list[i];
      if (!item) continue;
      if (did && String(item.draft_id || "") === did && (!oid || Number(item.ib_order_id || 0) === oid)) return item;
      if (pid > 0 && Number(item.perm_id || 0) > 0 && Number(item.perm_id || 0) === pid) return item;
      if (!isMan && oid > 0 && !item.manual && Number(item.ib_order_id || 0) === oid) return item;
    }
    return null;
  }

  function _enrichAmendRow(row) {
    var base = Object.assign({}, row || {});
    var live = _findLiveOrderForAmend(base);
    if (!live) return base;
    if (live.can_amend_qty === false) base.canAmendQty = false;
    else if (base.canAmendQty === undefined && live.can_amend_qty !== undefined) base.canAmendQty = live.can_amend_qty !== false;
    if (!base.amendQtyBlockReason && live.amend_qty_block_reason) base.amendQtyBlockReason = live.amend_qty_block_reason;
    if (!base.ocaGroup && live.oca_group) base.ocaGroup = live.oca_group;
    if (!Number(base.parentId || 0) && Number(live.parent_id || 0) > 0) base.parentId = Number(live.parent_id);
    if (!base.legRole && live.leg_role) base.legRole = live.leg_role;
    if ((!Array.isArray(base.childOrderIds) || !base.childOrderIds.length) && Array.isArray(live.child_order_ids) && live.child_order_ids.length) {
      base.childOrderIds = live.child_order_ids;
    }
    if (!base.tif && live.tif) base.tif = live.tif;
    if (base.outsideRth === undefined && live.outside_rth !== undefined) base.outsideRth = !!live.outside_rth;
    if (base.filled === undefined && live.filled != null) base.filled = Number(live.filled || 0);
    if (!Number(base.totalQty || 0) && Number(live.qty || 0) > 0) base.totalQty = Number(live.qty);
    return base;
  }

  function amendOrder(row) {
    if (root.OrderModal && root.OrderModal.openAmend) {
      root.OrderModal.openAmend(_enrichAmendRow(row));
    }
  }

  function globalCancel(opts) {
    if (root.OrderModal && root.OrderModal.openGlobalCancel) {
      root.OrderModal.openGlobalCancel(opts);
    }
  }

  function confirmRuleDraft(draft) {
    if (root.OrderModal && root.OrderModal.openRuleDraftConfirm) {
      root.OrderModal.openRuleDraftConfirm(draft);
    }
  }

  function vetoDraft(draftId, opts) {
    if (!draftId || !root.DeskCore || !root.DeskCore.apiJson) return Promise.resolve(null);
    return root.DeskCore.apiJson("/api/order-ticket/draft/" + encodeURIComponent(draftId) + "/veto", {
      method: "POST",
      json: {},
    }).then(function (out) {
      toast((out && out.message) || "已否决草稿", out && out.ok ? "info" : "error");
      refreshSnapshot();
      if (opts && typeof opts.onDone === "function") opts.onDone(out);
      return out;
    });
  }

  function onPageSwitch(pageId) {
    if (typeof document === "undefined") return;
    if (pageId !== "stock" && pageId !== "picks" && pageId !== "desk" && pageId !== "positions" && pageId !== "orders") {
      if (root.DeskInspector && root.DeskInspector.closeDockedTicket) root.DeskInspector.closeDockedTicket();
    }
    if (pageId !== "stock") {
      destroyTicketIn(document.getElementById("s-ticket"));
      destroyTicketIn(document.getElementById("sd-ticket-box"));
    }
    if (pageId !== "picks" && pageId !== "desk" && pageId !== "positions" && pageId !== "orders") {
      destroyTicketIn(document.getElementById("desk-ticket-slot"));
    }
  }

  if (typeof document !== "undefined" && document.addEventListener) {
    document.addEventListener("click", function (e) {
      var btn = e && e.target && e.target.closest ? e.target.closest("#orders-global-cancel") : null;
      if (!btn || btn.disabled) return;
      globalCancel();
    });
    document.addEventListener("keydown", function (e) {
      if (!e || e.isComposing || e.keyCode === 229) return;
      if (!e.shiftKey || e.metaKey || e.ctrlKey || e.altKey) return;
      if (String(e.key || "").toUpperCase() !== "T") return;
      var t = e.target;
      if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable)) {
        return;
      }
      e.preventDefault();
      toggleQuickDrawer();
    });
  }

  function _inferLegRole(o, parentOrd, siblings) {
    var r = String((o && o.leg_role) || "").trim().toLowerCase();
    if (r === "parent") return "parent";
    if (/-clock$/.test(String((o && o.order_ref) || ""))) return "close";  // 自动交易到点平仓的那张，和挂单页一样认
    if (r === "take_profit" || r === "tp") return "take_profit";
    if (r === "stop_loss" || r === "stop" || r === "sl") return "stop_loss";
    var ot = String((o && o.order_type) || "").toUpperCase();
    if (ot === "STP" || ot === "STP LMT" || ot === "TRAIL" || ot === "TRAIL LIMIT") return "stop_loss";
    if (parentOrd) {
      var pPx = Number(parentOrd.limit_price || parentOrd.stop_price || 0);
      var cPx = Number(o.limit_price || o.stop_price || 0);
      if (pPx > 0 && cPx > 0 && Math.abs(cPx - pPx) > 1e-6) {
        var pBuy = String(parentOrd.side || "").toUpperCase() === "BUY";
        return (pBuy ? cPx > pPx : cPx < pPx) ? "take_profit" : "stop_loss";
      }
      return "take_profit";
    }
    if (Array.isArray(siblings) && siblings.length > 1 && (ot === "LMT" || ot === "MIT" || ot === "LIT")) {
      var hasStp = siblings.some(function (s) {
        var sot = String((s && s.order_type) || "").toUpperCase();
        var sr = String((s && s.leg_role) || "").toLowerCase();
        return sr === "stop_loss" || sr === "stop" || sot === "STP" || sot === "STP LMT" || sot === "TRAIL" || sot === "TRAIL LIMIT";
      });
      if (hasStp) return "take_profit";
    }
    return "child";
  }

  function _roleRank(role) {
    return role === "take_profit" ? 0 : (role === "stop_loss" ? 1 : 2);
  }

  function groupOpenOrders(list) {
    var arr = Array.isArray(list) ? list : [];
    var entries = arr.map(function (o, i) { return { order: o, idx: i, children: [], attachedTo: null, role: "" }; });
    var byOid = {};
    var parentByDraft = {};
    entries.forEach(function (e) {
      var o = e.order || {};
      var oid = Number(o.ib_order_id || 0);
      if (oid > 0) byOid[oid] = e;
      var did = String(o.draft_id || "");
      var lr = String(o.leg_role || "").toLowerCase();
      if (did && (lr === "parent" || (!lr && !o.oca_group && Number(o.parent_id || 0) === 0 && Array.isArray(o.child_order_ids) && o.child_order_ids.length > 0))) {
        parentByDraft[did] = e;
      }
    });
    entries.forEach(function (e) {
      var o = e.order || {};
      var pid = Number(o.parent_id || 0);
      var p = (pid > 0 && byOid[pid] && byOid[pid] !== e) ? byOid[pid] : null;
      if (!p && o.draft_id && parentByDraft[o.draft_id] && parentByDraft[o.draft_id] !== e) p = parentByDraft[o.draft_id];
      if (p) { e.attachedTo = p; p.children.push(e); }
    });
    var ocaMap = {};
    entries.forEach(function (e) {
      if (e.attachedTo || e.children.length) return;
      var oca = String((e.order && e.order.oca_group) || "").trim();
      if (!oca) return;
      if (!ocaMap[oca]) ocaMap[oca] = [];
      ocaMap[oca].push(e);
    });
    var emitted = {};
    var groups = [];
    entries.forEach(function (e) {
      var rootEntry = e.attachedTo || e;
      if (emitted[rootEntry.idx]) return;
      if (rootEntry.children.length) {
        emitted[rootEntry.idx] = true;
        rootEntry.role = "parent";
        var kids = rootEntry.children.map(function (ce) {
          emitted[ce.idx] = true;
          ce.role = _inferLegRole(ce.order, rootEntry.order, null);
          return ce;
        }).sort(function (a, b) { return (_roleRank(a.role) - _roleRank(b.role)) || (a.idx - b.idx); });
        var po = rootEntry.order || {};
        groups.push({ kind: "bracket", groupKey: "brk_" + (Number(po.ib_order_id || 0) || Number(po.perm_id || 0) || po.draft_id || rootEntry.idx), parent: rootEntry, children: kids });
        return;
      }
      var oca = String((e.order && e.order.oca_group) || "").trim();
      if (oca && ocaMap[oca] && ocaMap[oca].length >= 2) {
        var rawSibs = ocaMap[oca].map(function (se) { return se.order; });
        var legs = ocaMap[oca].map(function (se) {
          emitted[se.idx] = true;
          se.role = _inferLegRole(se.order, null, rawSibs);
          return se;
        }).sort(function (a, b) { return (_roleRank(a.role) - _roleRank(b.role)) || (a.idx - b.idx); });
        groups.push({ kind: "oca", groupKey: "oca_" + oca, legs: legs });
        return;
      }
      emitted[e.idx] = true;
      groups.push({ kind: "single", entry: e });
    });
    return groups;
  }

  root.OrderHub = {
    openTicket: openTicket,
    openTicketFromPreview: openTicketFromPreview,
    openGlobalDrawer: openGlobalDrawer,
    closeGlobalDrawer: closeGlobalDrawer,
    closeAutoMirroredTicket: closeAutoMirroredTicket,
    onModalDismissed: closeAutoMirroredTicket,
    toggleQuickDrawer: toggleQuickDrawer,
    openPreview: openPreview,
    openPreviewFromServer: openPreviewFromServer,
    openActionPreview: openActionPreview,
    cancelOrder: cancelOrder,
    amendOrder: amendOrder,
    globalCancel: globalCancel,
    confirmRuleDraft: confirmRuleDraft,
    vetoDraft: vetoDraft,
    refreshSnapshot: refreshSnapshot,
    notifyOrderMutation: notifyOrderMutation,
    onPageSwitch: onPageSwitch,
    destroyOtherTickets: destroyOtherTickets,
    groupOpenOrders: groupOpenOrders,
  };
})(typeof window !== "undefined" ? window : globalThis);
