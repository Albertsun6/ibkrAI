/* 合天右侧统一无遮挡检视与内嵌交易坞（window.DeskInspector）及人工改价 Diff/穿盘口提示。
   保证在持仓/选股/个股页点击交易时在右栏原位切换至「交易票据」页签（顶部常驻现价与实时 BBO，左侧零黑幕遮罩）。 */
(function (root) {
  "use strict";

  var ESC_ID = "inspector-ticket";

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

  function bboStripHtml(q) {
    var obj = q || {};
    var bid = fmtPx(obj.bid);
    var ask = fmtPx(obj.ask);
    var bsz = fmtSz(obj.bid_size);
    var asz = fmtSz(obj.ask_size);
    return '<div class="dh-bbo num" data-bbo-strip="1">' +
      '<span class="dh-bbo-i"><span class="k">买一</span><b class="up">' + esc(bid) + "</b>" + (bsz ? '<span class="sz">×' + esc(bsz) + "</span>" : "") + "</span>" +
      '<span class="dh-bbo-i"><span class="k">卖一</span><b class="down">' + esc(ask) + "</b>" + (asz ? '<span class="sz">×' + esc(asz) + "</span>" : "") + "</span>" +
      "</div>";
  }

  function modeBarHtml(activeMode) {
    var m = activeMode === "ticket" ? "ticket" : "quote";
    return '<div class="insp-mode-bar" role="tablist" aria-label="右栏视图">' +
      '<button type="button" class="insp-mbtn' + (m === "quote" ? " on" : "") + '" data-insp-mode="quote" aria-selected="' + (m === "quote" ? "true" : "false") + '">行情·盘口</button>' +
      '<button type="button" class="insp-mbtn' + (m === "ticket" ? " on" : "") + '" data-insp-mode="ticket" aria-selected="' + (m === "ticket" ? "true" : "false") + '">交易票据</button>' +
      "</div>";
  }

  function headerFooterHtml(q, activeMode) {
    return bboStripHtml(q) + modeBarHtml(activeMode);
  }

  function patchBbo(containerEl, q) {
    if (!containerEl || !containerEl.querySelector) return;
    var strip = containerEl.querySelector('[data-bbo-strip="1"]');
    if (!strip) return;
    var tmp = document.createElement("div");
    tmp.innerHTML = bboStripHtml(q);
    if (tmp.firstChild && strip.innerHTML !== tmp.firstChild.innerHTML) {
      strip.innerHTML = tmp.firstChild.innerHTML;
    }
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

  function closeDockedTicket() {
    if (root.DeskCore && root.DeskCore.popEsc) root.DeskCore.popEsc(ESC_ID);
    if (typeof document === "undefined") return;
    ["detail", "s-detail"].forEach(function (id) {
      var el = $(id);
      if (!el) return;
      el.classList.remove("is-ticket-mode");
      syncModeButtons(el, "quote");
      var host = el.querySelector ? el.querySelector('[data-insp-ticket="1"]') : null;
      if (host) {
        if (root.IbkrOrderTicket && root.IbkrOrderTicket.destroy) {
          host.querySelectorAll("[data-order-ticket]").forEach(function (n) {
            root.IbkrOrderTicket.destroy(n);
          });
          if (host.hasAttribute && host.hasAttribute("data-order-ticket")) root.IbkrOrderTicket.destroy(host);
        }
        host.innerHTML = "";
        host.hidden = true;
      }
    });
  }

  function openDockedTicket(spec, mountFn) {
    var dock = activeDockContainer();
    if (!dock || typeof mountFn !== "function") return null;
    var sym = cleanSym((spec && spec.symbol) || (root.DeskPanel && root.DeskPanel.activeSymbol && root.DeskPanel.activeSymbol()) || "AAPL") || "AAPL";
    if (dock.kind === "books" && root.DeskBooks && root.DeskBooks.openBooksDetail) {
      if (!dock.panelEl.classList.contains("on") || dock.detailEl.getAttribute("data-sym") !== sym) {
        root.DeskBooks.openBooksDetail(sym);
      }
    } else if (dock.kind === "list" && !dock.detailEl.classList.contains("on")) {
      dock.detailEl.classList.add("on");
      var sp = $("splitD");
      if (sp) sp.hidden = false;
    } else if (dock.kind === "stock" && !dock.detailEl.classList.contains("on")) {
      if (document.documentElement && document.documentElement.classList && document.documentElement.classList.contains("stock-simple") && root.DeskPanel && root.DeskPanel.toggleStockWatch) {
        root.DeskPanel.toggleStockWatch();
      }
      if (!dock.detailEl.classList.contains("on") && root.DeskPanel && root.DeskPanel.toggleSide) {
        root.DeskPanel.toggleSide();
      }
    }
    var host = ensureTicketHost(dock.detailEl);
    if (!host) return null;
    host.hidden = false;
    host.innerHTML = '<div data-order-ticket data-symbol="' + esc(sym) + '" data-editable-symbol="1" data-docked="1"></div>';
    var ticketNode = host.querySelector("[data-order-ticket]");
    if (ticketNode) {
      ticketNode.addEventListener("ot:drawerclose", function () { closeDockedTicket(); });
    }
    dock.detailEl.classList.add("is-ticket-mode");
    syncModeButtons(dock.detailEl, "ticket");
    if (root.DeskCore && root.DeskCore.pushEsc) {
      root.DeskCore.pushEsc(ESC_ID, closeDockedTicket);
    }
    return mountFn(ticketNode, Object.assign({}, spec || {}, { symbol: sym }));
  }

  function syncActiveSymbol(sym) {
    if (!isTicketMode()) return;
    var clean = cleanSym(sym);
    if (!clean || !root.IbkrOrderTicket || !root.IbkrOrderTicket.get) return;
    var dock = activeDockContainer();
    if (!dock || !dock.detailEl || !dock.detailEl.classList.contains("is-ticket-mode")) return;
    var ticketNode = dock.detailEl.querySelector('[data-insp-ticket="1"] [data-order-ticket]');
    if (!ticketNode) return;
    var ctrl = root.IbkrOrderTicket.get(ticketNode);
    if (ctrl && ctrl.selectContract && cleanSym(ticketNode.getAttribute("data-symbol")) !== clean) {
      ticketNode.setAttribute("data-symbol", clean);
      ctrl.selectContract({ symbol: clean, secType: "STK", action: "buy" });
    }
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
    var sideUp = String(options.side || "").toUpperCase();
    var l1 = { bid: 0, ask: 0 };

    function paintDiff() {
      var lmtIn = modalEl.querySelector("#omAmendLmt");
      var nextLmt = lmtIn ? parseFloat(lmtIn.value) : NaN;
      var parts = [];
      if (isFinite(origLmt) && origLmt > 0 && isFinite(nextLmt) && nextLmt > 0) {
        var delta = nextLmt - origLmt;
        var pct = (delta / origLmt) * 100;
        var sign = delta > 0 ? "+" : "";
        parts.push("限价变动：" + origLmt.toFixed(2) + " → " + nextLmt.toFixed(2) + " (" + sign + delta.toFixed(2) + " / " + sign + pct.toFixed(2) + "%)");
      }
      var crossWarn = "";
      if (isFinite(nextLmt) && nextLmt > 0) {
        if (sideUp === "BUY" && l1.ask > 0 && nextLmt >= l1.ask) {
          crossWarn = "⚠ 新限价已触及/穿过卖一 (" + l1.ask.toFixed(2) + ")，提交后可能立即成交";
        } else if (sideUp === "SELL" && l1.bid > 0 && nextLmt <= l1.bid) {
          crossWarn = "⚠ 新限价已触及/穿过买一 (" + l1.bid.toFixed(2) + ")，提交后可能立即成交";
        } else if (l1.bid > 0 || l1.ask > 0) {
          parts.push("L1 盘口：" + fmtPx(l1.bid) + " / " + fmtPx(l1.ask));
        }
      }
      diffEl.innerHTML = (parts.length ? "<div>" + esc(parts.join(" · ")) + "</div>" : "") +
        (crossWarn ? '<div class="ot-amend-cross">' + esc(crossWarn) + "</div>" : "");
    }

    var lmtInput = modalEl.querySelector("#omAmendLmt");
    if (lmtInput) lmtInput.addEventListener("input", paintDiff);
    var stopInput = modalEl.querySelector("#omAmendStop");
    if (stopInput) stopInput.addEventListener("input", paintDiff);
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
          var src = isOpt ? (ctx.opt_quote || {}) : (ctx.quote || ctx);
          l1.bid = Number(src.bid || 0);
          l1.ask = Number(src.ask || 0);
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
      var btn = ev && ev.target && ev.target.closest ? ev.target.closest("[data-insp-mode]") : null;
      if (!btn) return;
      ev.preventDefault();
      var mode = btn.getAttribute("data-insp-mode");
      if (mode === "quote") {
        closeDockedTicket();
        return;
      }
      if (mode === "ticket" && root.OrderHub && root.OrderHub.openGlobalDrawer) {
        var sym = (root.DeskPanel && root.DeskPanel.activeSymbol && root.DeskPanel.activeSymbol()) || "";
        root.OrderHub.openGlobalDrawer({ symbol: sym });
      }
    });
  }
  if (typeof root !== "undefined" && root.addEventListener) {
    root.addEventListener("hashchange", closeContextMenu);
  }

  root.DeskInspector = {
    bboStripHtml: bboStripHtml,
    modeBarHtml: modeBarHtml,
    headerFooterHtml: headerFooterHtml,
    patchBbo: patchBbo,
    canDockCurrentView: canDockCurrentView,
    isTicketMode: isTicketMode,
    openDockedTicket: openDockedTicket,
    closeDockedTicket: closeDockedTicket,
    syncActiveSymbol: syncActiveSymbol,
    bindAmendDiffAndSpread: bindAmendDiffAndSpread,
    openContextMenu: openContextMenu,
    closeContextMenu: closeContextMenu
  };
})(typeof window !== "undefined" ? window : globalThis);
