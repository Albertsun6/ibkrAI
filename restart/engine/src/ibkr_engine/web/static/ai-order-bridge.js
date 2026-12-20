/* 合天 AI 交易预览与数据刷新独立桥接层（window.DeskAIOrderBridge，ADR-0025）。
 * 与纯视图总线 ai-ui-registry.js 物理隔离：
 * 1. 专责承接 open_order_preview / open_order_ticket / open_order_action_preview / range_strategy / refresh / select_op_id。
 * 2. 向 DeskAIUIRegistry 注入只读交易状态前置守卫（存在编辑中票据或打开核对弹窗时阻止冲突跨页导航）。
 */
(function (root) {
  "use strict";
  var previewOpSeq = 0;

  function hasActiveTicketInDom() {
    if (root.DeskInspector && typeof root.DeskInspector.isTicketMode === "function" && root.DeskInspector.isTicketMode()) {
      return true;
    }
    if (typeof document === "undefined") return false;
    if (document.getElementById) {
      var drawer = document.getElementById("global-order-drawer");
      if (drawer && drawer.classList && drawer.classList.contains("on")) return true;
    }
    if (document.querySelector) {
      var mounted = document.querySelector(
        '#global-order-drawer.on [data-order-ticket], [data-insp-ticket="1"]:not([hidden]) [data-order-ticket], #s-ticket [data-order-ticket], #sd-ticket-box [data-order-ticket], #desk-ticket-slot [data-order-ticket]'
      );
      if (mounted) return true;
    }
    return false;
  }

  function normalizeRouteHash(h, isCurrent) {
    var raw = String(h || "").trim().replace(/^#/, "").toLowerCase();
    if (raw) return raw;
    if (isCurrent && typeof document !== "undefined" && document.body && document.body.getAttribute) {
      var initP = String(document.body.getAttribute("data-initial-page") || "").trim().toLowerCase();
      if (initP) return initP;
    }
    return "positions";
  }

  function tradeNavigationGuard(targetHash, meta) {
    if (root.OrderModal && typeof root.OrderModal.isOpen === "function" && root.OrderModal.isOpen()) {
      return { blocked: true, reason: "当前正在核对交易确认弹窗，已阻止界面切换以免中断确认" };
    }
    if (hasActiveTicketInDom()) {
      var m = meta || {};
      if (m.samePageAction) {
        var aid = String(m.action_id || "");
        var p = m.params || {};
        if (
          (aid === "global.set_layout" && p.target === "inspector") ||
          aid === "list.set_view_mode" ||
          aid === "stock.switch_tab" ||
          aid === "options.set_filter"
        ) {
          return { blocked: true, reason: "当前正在编辑交易票据，已阻止收起或切换票据所在视图以免丢失内容" };
        }
      }
      if (targetHash) {
        var curHash = normalizeRouteHash(root.location && root.location.hash, true);
        var nextHash = normalizeRouteHash(targetHash, false);
        if (curHash !== nextHash) {
          return { blocked: true, reason: "当前正在编辑交易票据，已阻止自动切页以免丢失内容" };
        }
      }
    }
    return { blocked: false };
  }

  if (root.DeskAIUIRegistry && typeof root.DeskAIUIRegistry.setNavigationGuard === "function") {
    root.DeskAIUIRegistry.setNavigationGuard(tradeNavigationGuard);
  }

  function applyOrderOrDataEvent(act, cardsEl, helpers) {
    if (!act || typeof act !== "object") return false;
    var h = helpers || {};
    var handled = false;
    var ref = Array.isArray(act.refresh) ? act.refresh : [];

    if (ref.indexOf("watchlist") >= 0 || ref.indexOf("picks") >= 0) {
      handled = true;
      fetch("/api/watchlist", { credentials: "same-origin" })
        .then(function (r) { return r && r.ok ? r.json() : null; })
        .then(function (d) {
          if (d && Array.isArray(d.symbols) && root.DeskPanel && root.DeskPanel.syncFollow) {
            root.DeskPanel.syncFollow(d.symbols, d.rows);
          }
        })
        .catch(function () {});
    }

    if (act.select_op_id && root.LedgerBoard && root.LedgerBoard.selectOp) {
      handled = true;
      root.LedgerBoard.selectOp(act.select_op_id);
    } else if (ref.indexOf("reports") >= 0) {
      handled = true;
      if (root.LedgerPage && root.LedgerPage.refresh) root.LedgerPage.refresh();
      else if (root.LedgerBoard && root.LedgerBoard.load) root.LedgerBoard.load(true);
    }

    if (
      ref.indexOf("drafts") >= 0 ||
      ref.indexOf("positions") >= 0 ||
      ref.indexOf("orders") >= 0 ||
      ref.indexOf("notices") >= 0 ||
      ref.indexOf("status") >= 0
    ) {
      handled = true;
      fetch("/api/snapshot", { credentials: "same-origin" })
        .then(function (r) { return r && r.ok ? r.json() : null; })
        .then(function (snap) {
          if (!snap) return;
          if (root.__PANEL_LIVE && typeof root.__PANEL_LIVE.ingestSnapshot === "function") {
            root.__PANEL_LIVE.ingestSnapshot(snap);
            return;
          }
          if (root.DeskBooks && root.DeskBooks.apply) root.DeskBooks.apply(snap, { fromHttp: true });
          if (root.DeskPanel && root.DeskPanel.onSnapshot) root.DeskPanel.onSnapshot(snap);
          if (root.PanelRender && root.PanelRender.apply) root.PanelRender.apply(snap);
        })
        .catch(function () {});
    }

    if (act.range_strategy && root.DeskRangePricer && root.DeskRangePricer.appendToAiTurn) {
      handled = true;
      if (typeof h.showSheet === "function") h.showSheet(true);
      var targetCards = cardsEl;
      if (!targetCards && typeof h.createAssistantTurn === "function") {
        var fallbackTurn = h.createAssistantTurn();
        targetCards = fallbackTurn ? fallbackTurn.querySelector(".ai-cards") : null;
      }
      if (targetCards) root.DeskRangePricer.appendToAiTurn(targetCards, act.range_strategy);
    }

    if (act.close_order_preview) {
      handled = true;
      previewOpSeq += 1;
      if (root.OrderModal && typeof root.OrderModal.isBusy === "function" && root.OrderModal.isBusy()) {
        return handled;
      }
      var cOpts = typeof act.close_order_preview === "object" ? act.close_order_preview : {};
      var mSt = root.OrderModal && typeof root.OrderModal.activeState === "function" ? root.OrderModal.activeState() : null;
      var curAiPid = mSt ? String(mSt.aiPreviewId || mSt.aiActionPreviewId || "") : "";
      var targetIds = Array.isArray(cOpts.preview_ids) ? cOpts.preview_ids.filter(Boolean) : [];
      if (mSt && mSt.open) {
        if (!curAiPid) return handled;
        if (targetIds.length > 0 && targetIds.indexOf(curAiPid) < 0) return handled;
      }
      if (root.OrderModal && typeof root.OrderModal.close === "function") {
        root.OrderModal.close({ dismissPreview: cOpts.dismiss !== false });
      }
      if (cOpts.close_ticket !== false && root.OrderHub && typeof root.OrderHub.closeAutoMirroredTicket === "function") {
        root.OrderHub.closeAutoMirroredTicket();
      }
    }

    if (act.open_order_preview && act.open_order_preview.preview_id) {
      handled = true;
      var mySeq = ++previewOpSeq;
      var previewId = act.open_order_preview.preview_id;
      var replaceOpen = !!act.open_order_preview.replace_open;
      var supersedesPreviewId = String(act.open_order_preview.supersedes_preview_id || "");
      fetch("/api/order-ticket/preview-record/" + encodeURIComponent(previewId), { credentials: "same-origin" })
        .then(function (r) { return r && r.ok ? r.json() : null; })
        .then(function (rec) {
          if (mySeq !== previewOpSeq || !rec || !rec.ok) return;
          if (root.OrderHub && root.OrderHub.openPreviewFromServer) {
            root.OrderHub.openPreviewFromServer(rec, { replaceOpen: replaceOpen, supersedesPreviewId: supersedesPreviewId });
          } else if (root.OrderModal && root.OrderModal.openPreview) {
            root.OrderModal.openPreview({
              sheet: rec.sheet,
              previewId: rec.preview_id,
              aiInitiated: !!rec.ai_initiated,
              replaceOpen: replaceOpen,
              supersedesPreviewId: supersedesPreviewId,
              payload: rec.canonical_payload,
            });
          }
        })
        .catch(function () {});
    }

    if (act.open_order_ticket && root.OrderHub && root.OrderHub.openTicketFromPreview) {
      handled = true;
      root.OrderHub.openTicketFromPreview(act.open_order_ticket);
    }
    if (act.open_order_action_preview && act.open_order_action_preview.preview_id) {
      handled = true;
      previewOpSeq += 1;
      var actionPreviewId = act.open_order_action_preview.preview_id;
      var replaceAction = !!act.open_order_action_preview.replace_open;
      var supersedesActionId = String(act.open_order_action_preview.supersedes_preview_id || "");
      if (root.OrderHub && root.OrderHub.openActionPreview) {
        root.OrderHub.openActionPreview({ previewId: actionPreviewId, aiInitiated: true, replaceOpen: replaceAction, supersedesPreviewId: supersedesActionId });
      } else if (root.OrderModal && root.OrderModal.openActionPreview) {
        root.OrderModal.openActionPreview({ previewId: actionPreviewId, aiInitiated: true, replaceOpen: replaceAction, supersedesPreviewId: supersedesActionId });
      }
    }
    return handled;
  }

  root.DeskAIOrderBridge = {
    applyOrderOrDataEvent: applyOrderOrDataEvent,
    tradeNavigationGuard: tradeNavigationGuard,
  };
})(typeof window !== "undefined" ? window : globalThis);
