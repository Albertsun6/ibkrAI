/* 侧栏导航与飞出层定位（fixed 防裁剪）、顶部导航按钮、快捷键与选股外围事件绑定（window.DeskNav）。 */
(function () {
  "use strict";

  var flyAnchor = null;
  var openFlyId = "";
  var _lastChromeCtx = null;
  var _lastBridgeCtx = null;

  function $(id) {
    return typeof document !== "undefined" ? document.getElementById(id) : null;
  }

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function placeFlyout(fly, btn) {
    if (!fly || !btn || !btn.getBoundingClientRect) return;
    var rect = btn.getBoundingClientRect();
    var vw = (typeof window !== "undefined" && window.innerWidth) || 1280;
    var vh = (typeof window !== "undefined" && window.innerHeight) || 800;
    var fw = (fly.offsetWidth || 156);
    var fh = (fly.offsetHeight || 180);
    var left = Math.min(Math.max(8, Math.round((rect.right || 52) + 6)), Math.max(8, vw - fw - 8));
    var top;
    if (rect.top > vh * 0.55) {
      top = Math.round(rect.bottom - fh);
    } else {
      top = Math.round(rect.top);
    }
    top = Math.max(8, Math.min(top, Math.max(8, vh - fh - 8)));
    if (fly.style) {
      fly.style.left = left + "px";
      fly.style.top = top + "px";
      fly.style.bottom = "auto";
    }
  }

  function closeFlyouts(restoreFocus) {
    ["fly-reports"].forEach(function (fid) {
      var fly = $(fid);
      if (fly) fly.hidden = true;
    });
    if (restoreFocus && flyAnchor && typeof flyAnchor.focus === "function") {
      try { flyAnchor.focus(); } catch (_err) {}
    }
    openFlyId = "";
    if (restoreFocus) flyAnchor = null;
    if (window.DeskCore && window.DeskCore.popEsc) window.DeskCore.popEsc("nav-flyout");
  }

  function toggleFlyout(btn, flyId) {
    var fly = $(flyId);
    if (!fly) return;
    var nextOpen = !!fly.hidden;
    if (!nextOpen) {
      fly.hidden = true;
      openFlyId = "";
      if (window.DeskCore && window.DeskCore.popEsc) window.DeskCore.popEsc("nav-flyout");
      return;
    }
    flyAnchor = btn || null;
    openFlyId = flyId;
    fly.hidden = false;
    placeFlyout(fly, btn);
    if (window.DeskCore && window.DeskCore.pushEsc) {
      window.DeskCore.pushEsc("nav-flyout", function () { closeFlyouts(true); });
    }
  }

  function repositionOpenFlyout() {
    if (!openFlyId || !flyAnchor) return;
    var fly = $(openFlyId);
    if (!fly || fly.hidden) return;
    if (document.documentElement && document.documentElement.classList && document.documentElement.classList.contains("nav-collapsed")) {
      closeFlyouts(false);
      return;
    }
    placeFlyout(fly, flyAnchor);
  }

  function applyNav(ctx) {
    var root = document.documentElement;
    var navCollapsed = !!ctx.getNavCollapsed();
    if (root && root.classList) {
      if (navCollapsed) root.classList.add("nav-collapsed");
      else root.classList.remove("nav-collapsed");
    }
    if (navCollapsed) closeFlyouts(false);
    var btn = $("btn-side");
    if (!btn) return;
    var label = navCollapsed ? "展开" : "收起";
    btn.setAttribute("data-tip", label);
    btn.setAttribute("aria-label", label);
    btn.setAttribute("aria-expanded", navCollapsed ? "false" : "true");
    if (navCollapsed) btn.classList.add("on");
    else btn.classList.remove("on");
    var bar = btn.querySelector(".nav-bar");
    if (bar) bar.setAttribute("d", navCollapsed ? "M12.5 4v12" : "M7.5 4v12");
    var tip = $("tipx");
    if (tip && tip.classList.contains("on") && tip._for === btn) ctx.showTip(btn);
  }

  function handleFlyoutEsc(event) {
    if (event && event.key === "Escape" && openFlyId) {
      event.preventDefault();
      closeFlyouts(true);
      return true;
    }
    return false;
  }

  function renderFilter(filters) {
    var box = $("desk-filter");
    if (!box) return;
    var f = filters || {};
    var fields = [["pctMin", "涨跌幅≥"], ["pctMax", "涨跌幅≤"], ["priceMin", "最新价≥"], ["priceMax", "最新价≤"], ["volMin", "成交量≥"]];
    box.innerHTML = fields.map(function (pair) {
      return "<label>" + pair[1] + '<input data-f="' + pair[0] + '" value="' + esc(f[pair[0]] == null ? "" : f[pair[0]]) + '" inputmode="decimal"></label>';
    }).join("") + '<button type="button" id="filter-clear">清除</button>';
  }

  function exportPicksCsv(ctx) {
    if (!window.DeskTable || !window.DeskTable.exportCsv) return;
    var cols = ctx.visCols().map(function (col) {
      return {
        k: col.k,
        t: col.t,
        csv: function (row) { return ctx.cellText(row, col); }
      };
    });
    var list = ctx.visibleRows();
    var stamp = new Date().toISOString().slice(0, 10);
    window.DeskTable.exportCsv("hetian-picks-" + stamp + ".csv", cols, list, null);
  }

  function openCols(ctx) {
    if (window.DeskTable && window.DeskTable.openConfigModal) {
      window.DeskTable.openConfigModal({
        pageId: "picks",
        schema: ctx.picksSchema,
        anchor: $("btn-cols"),
        onExportCsv: function () { exportPicksCsv(ctx); }
      });
    }
  }

  function bindSplit(ctx) {
    if (!window.DeskDetail || !window.DeskDetail.bindDetailGrip) {
      [$("splitD"), $("s-split-d")].forEach(function (grip, idx) {
        if (!grip || grip._detailGripBound) return;
        grip._detailGripBound = true;
        var targetId = idx === 0 ? "detail" : "s-detail";
        var minL = idx === 0 ? 320 : 300;
        var defW = idx === 0 ? 496 : 440;
        grip.addEventListener("mousedown", function (event) {
          if (event && event.preventDefault) event.preventDefault();
          var panel = $(targetId);
          var rect = panel && panel.getBoundingClientRect ? panel.getBoundingClientRect() : null;
          var rightEdge = rect && (rect.left + rect.width) > 0 ? (rect.left + rect.width) : (window.innerWidth || 1280);
          function move(ev) {
            var el = $(targetId);
            var next = ctx.clampDetailPaneW(rightEdge - ev.clientX, el, minL);
            if (el && el.style) el.style.width = next + "px";
            if (idx === 0) ctx.setDetailW(next); else ctx.setStockDetailW(next);
            ctx.scheduleChartResize();
          }
          function up() {
            document.removeEventListener("mousemove", move);
            document.removeEventListener("mouseup", up);
            ctx.saveWidth(idx === 0);
            ctx.scheduleChartResize();
          }
          document.addEventListener("mousemove", move);
          document.addEventListener("mouseup", up);
        });
        grip.addEventListener("dblclick", function () {
          var el = $(targetId);
          var next = ctx.clampDetailPaneW(defW, el, minL);
          if (el && el.style) el.style.width = next + "px";
          if (idx === 0) ctx.setDetailW(next); else ctx.setStockDetailW(next);
          ctx.saveWidth(idx === 0);
          ctx.scheduleChartResize();
        });
      });
      return;
    }
    window.DeskDetail.bindDetailGrip(
      $("splitD"),
      "detail",
      320,
      496,
      function (w) { ctx.setDetailW(w); ctx.scheduleChartResize(); },
      function () { ctx.saveWidth(true); ctx.scheduleChartResize(); }
    );
    window.DeskDetail.bindDetailGrip(
      $("s-split-d"),
      "s-detail",
      300,
      440,
      function (w) {
        ctx.setStockDetailW(w);
        if (window.requestAnimationFrame) window.requestAnimationFrame(ctx.resizeStockChart);
        else ctx.resizeStockChart();
      },
      function () {
        ctx.saveWidth(false);
        if (window.requestAnimationFrame) window.requestAnimationFrame(ctx.resizeStockChart);
        else ctx.resizeStockChart();
      }
    );
  }

  function bindChromeEvents(ctx) {
    _lastChromeCtx = ctx || _lastChromeCtx;
    var colsBtn = $("btn-cols");
    if (colsBtn) colsBtn.addEventListener("click", function () { openCols(ctx); });
    var picksCsvBtn = $("btn-picks-csv");
    if (picksCsvBtn) picksCsvBtn.addEventListener("click", function () { exportPicksCsv(ctx); });
    var filterBtn = $("btn-filter");
    if (filterBtn) filterBtn.addEventListener("click", function () { location.hash = "screener"; });
    var gridBtn = $("btn-grid");
    if (gridBtn) gridBtn.addEventListener("click", ctx.toggleGridMode);
    var gLay = $("g-lay");
    if (gLay) gLay.addEventListener("click", ctx.cycleGridLayout);
    var gPrev = $("g-prev");
    var gNext = $("g-next");
    if (gPrev) gPrev.addEventListener("click", function () { ctx.stepGridPage(-1); });
    if (gNext) gNext.addEventListener("click", function () { ctx.stepGridPage(1); });
    var periods = $("s-periods");
    if (periods) periods.addEventListener("click", function (event) {
      var pBtn = event.target.closest("[data-pan]");
      if (pBtn && window.DeskChart && window.DeskChart.panChart) {
        var chartElPan = $("big-chart");
        var span = chartElPan && chartElPan._win ? Math.max(1, chartElPan._win.end - chartElPan._win.start) : 30;
        window.DeskChart.panChart(chartElPan, (pBtn.getAttribute("data-pan") === "left" ? -1 : 1) * Math.max(1, span * 0.25));
        return;
      }
      var mBtn = event.target.closest("[data-more-min]");
      if (mBtn && window.DeskChart && window.DeskChart.toggleMoreMin) {
        window.DeskChart.toggleMoreMin(mBtn, ctx.getSPeriod(), function (nextP) {
          ctx.setSPeriod(nextP);
          ctx.renderStock(ctx.stockSymbol());
        });
        return;
      }
      var zBtn = event.target.closest("[data-zoom]");
      if (zBtn) {
        var act = zBtn.getAttribute("data-zoom");
        var chartElZoom = $("big-chart");
        if (act === "in") ctx.zoomChart(chartElZoom, 0.85, 0.5);
        else if (act === "out") ctx.zoomChart(chartElZoom, 1.18, 0.5);
        else if (act === "reset") ctx.resetChartZoom(chartElZoom);
        return;
      }
      var btn = event.target.closest("[data-p]");
      if (!btn) return;
      ctx.setSPeriod(btn.getAttribute("data-p"));
      ctx.renderStock(ctx.stockSymbol());
    });
    var sHead = $("s-head");
    if (sHead) sHead.addEventListener("click", function (event) {
      if (event.target.closest("#s-back")) { location.hash = (ctx.getOriginHash && ctx.getOriginHash()) || "picks"; return; }
      var star = event.target.closest("[data-follow-toggle]");
      if (star) { ctx.toggleFollowSymbol(star.getAttribute("data-follow-toggle")); }
    });
    var dtabs = $("desk-dtabs");
    if (dtabs) dtabs.addEventListener("click", function (event) {
      var btn = event.target.closest("[data-t]");
      if (!btn) return;
      ctx.setDTab(btn.getAttribute("data-t"));
      var row = ctx.activeDetailRow();
      if (row) ctx.paintTabs(row);
    });
    var sDetail = $("s-detail");
    if (sDetail) sDetail.addEventListener("click", function (event) {
      var btn = event.target.closest("[data-t]");
      if (!btn) return;
      ctx.setDTab(btn.getAttribute("data-t"));
      var sym = ctx.stockSymbol();
      if (!sym) return;
      var row = ctx.stockDetailRow(sym);
      var tabs = sDetail.querySelector(".dtabs");
      if (tabs && window.DeskLongbridge) tabs.innerHTML = window.DeskLongbridge.tabButtons(ctx.getDTab());
      ctx.paintTabInto(row, $("s-detail-body"));
    });
    var topQuick = $("top-quick");
    if (topQuick) topQuick.addEventListener("click", function (event) {
      if (event.target.closest("[data-add-follow]")) { ctx.openFollowTab(); return; }
      var qp = event.target.closest("[data-qsym]");
      if (!qp) return;
      var nextSym = qp.getAttribute("data-qsym");
      if (nextSym) location.hash = "stock/" + encodeURIComponent(nextSym);
    });
    var th = $("desk-th");
    if (th && window.DeskTable && window.DeskTable.bindHeaderInteractions) {
      window.DeskTable.bindHeaderInteractions(th, {
        pageId: "picks",
        schema: ctx.picksSchema,
        onSort: function (key) {
          ctx.onSortHeader(key, true);
        }
      });
    } else if (th) {
      th.addEventListener("click", function (event) {
        if (event.target && event.target.classList && event.target.classList.contains("rz")) return;
        var cell = event.target && event.target.closest ? event.target.closest("th[data-k]") : null;
        if (!cell || cell.getAttribute("data-k") === "act") return;
        ctx.onSortHeader(cell.getAttribute("data-k"), false);
      });
    }
    var side = $("btn-side");
    if (side) side.addEventListener("click", ctx.toggleNav);
    var refBtn = $("btn-refresh");
    if (refBtn) refBtn.addEventListener("click", ctx.refreshCurrentPage);
    document.addEventListener("mouseover", ctx.onTooltipOver);
    document.addEventListener("mousedown", ctx.onTooltipDown, true);
    window.addEventListener("blur", ctx.hideTip);
    document.querySelectorAll(".sidenav .nv").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var nav = btn.getAttribute("data-nav");
        if (nav === "ai") { handleAiEntryClick(ctx); return; }
        if (nav === "reports") {
          toggleFlyout(btn, "fly-reports");
          return;
        }
        closeFlyouts(false);
        if (nav === "list") {
          if (ctx.hashPage() && ctx.hashPage() !== "picks") location.hash = "picks";
          else ctx.syncChrome();
          return;
        }
        if (nav === "overview") { location.hash = "returns"; return; }
        if (nav) location.hash = nav;
      });
    });
    ["fly-reports"].forEach(function (fid) {
      var fly = $(fid);
      if (!fly) return;
      fly.addEventListener("click", function (event) {
        var link = event.target.closest("a");
        if (link) {
          var fb = link.getAttribute("data-focus-box") || "";
          if (fb) window.__deskFocusBox = fb;
          closeFlyouts(false);
        }
      });
    });
    document.addEventListener("mousedown", function (event) {
      if (event.target && event.target.closest && event.target.closest(".sidenav, .nv-fly")) return;
      closeFlyouts(false);
    });
    var sidenavEl = $("sidenav");
    if (sidenavEl) sidenavEl.addEventListener("scroll", function () { closeFlyouts(false); });
    var mask = $("cmd");
    if (mask) mask.addEventListener("mousedown", function (event) { if (event.target === mask) ctx.closeCmd(); });
    var gPeriods = $("g-periods");
    if (gPeriods) gPeriods.addEventListener("click", function (event) {
      var more = event.target.closest("[data-more-min]");
      if (more && window.DeskChart && DeskChart.toggleMoreMin) {
        DeskChart.toggleMoreMin(more, ctx.getGridPeriod(), function (nextP) { ctx.setGridPeriod(nextP); });
        return;
      }
      var btn = event.target.closest("[data-gp]");
      if (btn) ctx.setGridPeriod(btn.getAttribute("data-gp"));
    });
    var gSrc = $("g-src");
    if (gSrc) gSrc.addEventListener("click", function () { ctx.toggleGridSourceMenu(gSrc); });
    document.addEventListener("click", function (event) { ctx.onDocumentClick(event); });
    var scr = $("scr");
    if (scr && window.DeskGrid && window.DeskGrid.bindScreenerEvents) {
      window.DeskGrid.bindScreenerEvents(scr, ctx.screenerCtx());
    }
    document.addEventListener("mousedown", function (event) {
      var suggBox = $("desk-sugg");
      if (suggBox && !event.target.closest("#desk-q") && !event.target.closest("#desk-sugg")) suggBox.classList.remove("on");
    });
    var cmdq = $("cmdq");
    if (cmdq) cmdq.addEventListener("input", ctx.onCmdInput);
    var ai = $("btn-ai");
    if (ai) ai.addEventListener("click", function () { handleAiEntryClick(ctx); });
    if (window.addEventListener) {
      window.addEventListener("hashchange", ctx.syncChrome);
      window.addEventListener("resize", function () {
        repositionOpenFlyout();
        ctx.onResize();
      });
    }
    if (document.addEventListener) {
      document.addEventListener("visibilitychange", function () {
        if (!document.hidden) ctx.onVisible();
      });
    }
  }

  function enforceNarrowSplit(preferAI, ctx) {
    var mask = $("ai-mask");
    var aiOpen = !!(mask && !mask.hidden);
    if (!ctx.isNarrowViewport() || !aiOpen || ctx.isFloatingAI(mask)) {
      if (ctx.getNarrowDetailMuted()) {
        ctx.setNarrowDetailMuted(false);
        var curSym = ctx.stockSymbol();
        if (curSym) {
          var sRow = ctx.getRows().filter(function (item) { return item.symbol === curSym; })[0] || { symbol: curSym, name: curSym };
          ctx.fillStockSide(sRow);
          ctx.syncSide();
        } else if (ctx.isListHash(ctx.hashPage())) {
          ctx.renderDetail();
        }
      }
      return;
    }
    if (!preferAI) return;
    var sym = ctx.stockSymbol();
    if (sym && !ctx.getStockSideHidden()) {
      ctx.setNarrowDetailMuted(true);
      var row = ctx.getRows().filter(function (item) { return item.symbol === sym; })[0] || { symbol: sym, name: sym };
      ctx.fillStockSide(row);
      ctx.syncSide();
    }
    if (ctx.isListHash(ctx.hashPage()) && !sym && !ctx.effectiveListSideHidden()) {
      if (ctx.getGridOn() && !window.__DESK_TEST) ctx.setGridSideOpen(false);
      else ctx.setNarrowDetailMuted(true);
      ctx.renderDetail();
    }
    if (window.DeskBooks && DeskBooks.collapseSideForNarrow) DeskBooks.collapseSideForNarrow();
  }

  function handleAiEntryClick(ctx) {
    if (window.DeskAIWake && typeof window.DeskAIWake.summonPetStandby === "function") {
      var handled = window.DeskAIWake.summonPetStandby(function () {
        var m = $("ai-mask");
        if (m && !m.hidden) toggleAI(false, ctx);
      });
      if (handled) return;
    }
    ctx.toggleAI();
  }

  function toggleAI(force, ctx) {
    var mask = $("ai-mask");
    if (!mask) return;
    var nextHidden = force == null ? !mask.hidden : !force;
    mask.hidden = nextHidden;
    mask.classList.remove("is-full");
    try { localStorage.setItem("desk.aiOpen", nextHidden ? "0" : "1"); } catch (_e) {}
    var btn = $("btn-ai");
    if (btn) btn.classList.toggle("on", !mask.hidden);
    var navAi = document.querySelector('.sidenav .nv[data-nav="ai"]');
    if (navAi) navAi.classList.toggle("on", !mask.hidden);
    enforceNarrowSplit(!nextHidden, ctx);
    if (typeof requestAnimationFrame === "function") {
      requestAnimationFrame(function () {
        if (typeof window.dispatchEvent === "function" && typeof Event === "function") {
          window.dispatchEvent(new Event("resize"));
        }
      });
    }
    if (!mask.hidden) {
      if (window.DeskCore && window.DeskCore.pushEsc) {
        window.DeskCore.pushEsc("ai-dock", function () { toggleAI(false, ctx); });
      }
      if (window.DeskAI && window.DeskAI.onOpen) window.DeskAI.onOpen();
      var input = $("ai-q");
      if (input) input.focus();
    } else {
      if (window.DeskCore && window.DeskCore.popEsc) window.DeskCore.popEsc("ai-dock");
      if (window.DeskAIWake && window.DeskAIWake.isActive && window.DeskAIWake.isActive()) window.DeskAIWake.enterPetMode();
    }
  }

  function syncChrome(ctx) {
    var rawHash = (location.hash || "").replace(/^#/, "").split(/[?&/]/)[0];
    if (rawHash === "drafts" || rawHash === "ai-drafts" || rawHash === "place") {
      var wantDrawer = rawHash === "place";
      if (typeof history !== "undefined" && history.replaceState) history.replaceState(null, "", "#orders");
      else location.hash = "orders";
      if (wantDrawer && window.OrderHub && OrderHub.openGlobalDrawer) OrderHub.openGlobalDrawer({ symbol: "" });
    }
    var id = ctx.hashPage();
    var sym = ctx.stockSymbol();
    if (!sym && id === "trades") {
      var rawHash = (typeof location !== "undefined" && location.hash) || "";
      var qPart = rawHash.indexOf("?") >= 0 ? rawHash.slice(rawHash.indexOf("?") + 1) : "";
      var cleanQ = qPart.split("&").filter(function (kv) { return kv && kv.indexOf("tab=") !== 0; }).join("&");
      var nextHash = "#returns?tab=fills" + (cleanQ ? "&" + cleanQ : "");
      if (typeof history !== "undefined" && history.replaceState) {
        history.replaceState(null, "", nextHash);
      } else if (typeof location !== "undefined") {
        location.replace(nextHash);
        return;
      }
      if (window.LedgerPage && LedgerPage.openWithFilter) {
        LedgerPage.openWithFilter({ fromQuery: cleanQ, skipHashWrite: true });
      }
      id = "returns";
    } else if (!sym && id === "settings") {
      window.__deskFocusBox = "owner-settings-box";
      if (typeof history !== "undefined" && history.replaceState) {
        history.replaceState(null, "", "#status");
      } else if (typeof location !== "undefined") {
        location.replace("#status");
        return;
      }
      id = "status";
    }
    if (!sym && id && ctx.setOriginHash) ctx.setOriginHash(id);
    var list = ctx.isListHash(id) && !sym;
    var screener = id === "screener";
    var trades = id === "trades";
    var bookkeeping = id === "bookkeeping";
    var books = ctx.isBooksHash(id) && !sym;
    var autoTrade = id === "auto-trade";
    var desk = list || !!sym || screener || books || trades || bookkeeping || autoTrade;
    var nextKey = sym ? "stock:" + sym : (screener ? "screener" : (trades ? "trades" : (bookkeeping || autoTrade ? id : (books ? "books:" + id : (list ? "list" : id || "legacy")))));
    var viewKey = ctx.getViewKey();
    if (list && viewKey && viewKey !== "list" && viewKey !== "screener" && !window.__DESK_TEST && ctx.setGroup) ctx.setGroup("关注");
    if (viewKey === "list" && nextKey !== "list") ctx.rememberListScroll();
    if (viewKey && viewKey !== nextKey) ctx.clearDeskCaches(sym, "nav");
    ctx.setViewKey(nextKey);
    if (window.OrderHub && OrderHub.onPageSwitch) OrderHub.onPageSwitch(sym ? "stock" : id);
    document.body.classList.toggle("desk-legacy", !desk);
    if (!desk && window.PanelRender && PanelRender.flushDeferred) PanelRender.flushDeferred();
    var vList = $("vList");
    var vStock = $("vStock");
    var vScr = $("vScreener");
    var vTrades = $("vTrades");
    var vBookkeeping = $("vBookkeeping");
    var vBooks = $("vBooks");
    if (vList) vList.classList.toggle("on", list);
    if (vStock) vStock.classList.toggle("on", !!sym);
    if (vScr) vScr.classList.toggle("on", screener);
    if (vTrades) vTrades.classList.toggle("on", trades);
    if (vBookkeeping) vBookkeeping.classList.toggle("on", bookkeeping);
    if ($("vAutoTrade")) $("vAutoTrade").classList.toggle("on", autoTrade);
    if (vBooks) vBooks.classList.toggle("on", books);
    var REPORTS = ctx.REPORTS || {};
    document.querySelectorAll(".sidenav .nv").forEach(function (btn) {
      var nav = btn.getAttribute("data-nav");
      var on = false;
      if (nav === "list") on = list || screener || !!sym;
      else if (nav === "screener") on = screener;
      else if (nav === "reports") on = !!REPORTS[id];
      else if (nav === "ai") on = !!($("ai-mask") && !$("ai-mask").hidden);
      else if (nav === "orders") on = id === "orders" || id === "fills";
      else if (nav === "overview") on = id === "returns";
      else on = nav === id;
      btn.classList.toggle("on", on);
    });
    ["fly-reports"].forEach(function (fid) {
      var fly = $(fid);
      if (!fly) return;
      fly.querySelectorAll("a").forEach(function (link) {
        link.classList.toggle("on", link.getAttribute("data-page") === id);
      });
    });
    ctx.paintTopQuick();
    var lc = ctx.lifecycle();
    if (window.DeskBooks) {
      if (books) DeskBooks.open(id);
      else DeskBooks.close({ keepLines: list || !!sym || screener });
    }
    if ((!sym || window._sTab !== "期权链") && window.DeskOptions && DeskOptions.releaseIfOwned) {
      DeskOptions.releaseIfOwned();
    }
    if (list) {
      lc.closeView("desk-legacy");
      lc.closeView("desk-stock");
      ctx.setActiveStockScope(null);
      if (!ctx.getListScope()) {
        var ls = lc.openView("desk-list");
        ctx.setListScope(ls);
        ls.interval(ctx.renderStatus, 30000);
        ls.interval(function () { ctx.pullQuotes(ls); }, 2000);
        ctx.loadMetrics(ls);
        ctx.pullQuotes(ls);
      }
      var enteringList = viewKey !== "list";
      var visRows = ctx.visibleRows ? ctx.visibleRows() : [];
      var curSel = ctx.getSelected();
      var curInVis = !!(curSel && visRows.some(function (r) { return r && r.symbol === curSel; }));
      if ((!curSel || (enteringList && !curInVis)) && visRows.length) {
        ctx.setSelected(visRows[0].symbol);
      }
      ctx.renderList();
      ctx.restoreListScroll();
      if (ctx.getSelected() && !ctx.effectiveListSideHidden() && ctx.getDetailOpenSymbol() !== ctx.getSelected() && !ctx.getRowClickTimer()) ctx.renderDetail();
      ctx.syncPresence();
      if (window.DeskAIUIRegistry && DeskAIUIRegistry.notifyReady) DeskAIUIRegistry.notifyReady(id || "picks");
    } else if (screener) {
      if (ctx.getListScope()) { lc.closeView("desk-list"); ctx.setListScope(null); }
      lc.closeView("desk-stock");
      lc.closeView("desk-legacy");
      ctx.closeDetail();
      ctx.renderScreener();
      ctx.syncPresence().then(function () { ctx.pullQuotes(null); });
      if (window.DeskAIUIRegistry && DeskAIUIRegistry.notifyReady) DeskAIUIRegistry.notifyReady("screener");
    } else if (sym) {
      if (ctx.getListScope()) { lc.closeView("desk-list"); ctx.setListScope(null); }
      lc.closeView("desk-legacy");
      ctx.closeDetail();
      ctx.renderStock(sym);
      ctx.syncPresence();
    } else if (trades) {
      if (ctx.getListScope()) { lc.closeView("desk-list"); ctx.setListScope(null); }
      lc.closeView("desk-stock");
      lc.closeView("desk-legacy");
      ctx.closeDetail();
      if (window.TradesHistory && TradesHistory.open) TradesHistory.open();
    } else if (bookkeeping || autoTrade) {
      if (ctx.getListScope()) { lc.closeView("desk-list"); ctx.setListScope(null); }
      lc.closeView("desk-stock");
      lc.closeView("desk-legacy");
      ctx.closeDetail();
      if (autoTrade) { if (window.AutoTradePage) AutoTradePage.open(); }
      else if (window.BookkeepingPage && BookkeepingPage.open) BookkeepingPage.open();
    } else if (books) {
      if (ctx.getListScope()) { lc.closeView("desk-list"); ctx.setListScope(null); }
      lc.closeView("desk-stock");
      lc.closeView("desk-legacy");
      ctx.closeDetail();
    } else {
      if (ctx.getListScope()) { lc.closeView("desk-list"); ctx.setListScope(null); }
      lc.closeView("desk-stock");
      ctx.closeDetail();
      var legacy = lc.openView("desk-legacy");
      legacy.track(function () {});
      ctx.syncPresence();
    }
    if (typeof window.scrollTo === "function") {
      try { window.scrollTo(0, 0); } catch (err) {}
    }
    ctx.renderStatus();
    ctx.syncSide();
    ctx.applyStockWatch();
    _lastBridgeCtx = ctx || _lastBridgeCtx;
  }

  function handleDocumentClick(event, ctx) {
    var srcBtn = event.target.closest("[data-src]");
    if (srcBtn && event.target.closest("#g-menu")) {
      var value = srcBtn.getAttribute("data-src");
      if (value === "custom") { ctx.toCustomGrid(); ctx.setGridSrc("custom"); }
      else { ctx.setGridSrc(value); ctx.setGridPage(0); ctx.setGroup(value); ctx.renderTabs(); }
      ctx.saveJSON("desk.gSrc", ctx.getGridSrc());
      var menu = $("g-menu");
      if (menu) menu.classList.remove("on");
      ctx.renderList(); return;
    }
    if (!event.target.closest("#g-src, #bg-src, [data-gmenu]") && !event.target.closest("#g-menu")) {
      var open = $("g-menu");
      if (open) open.classList.remove("on");
    }
    var tdBtn = event.target.closest("[data-trade-drawer]");
    if (tdBtn) {
      event.preventDefault();
      var tdSym = tdBtn.getAttribute("data-trade-sym") || ctx.stockSymbol() || ctx.getSelected() || "";
      var tdAct = tdBtn.getAttribute("data-trade-drawer") || "buy";
      if (window.OrderHub && OrderHub.openGlobalDrawer) {
        var posList = ctx.getPositions ? ctx.getPositions() : [];
        var spec = (window.DeskDetail && DeskDetail.buildTradeDrawerSpec)
          ? DeskDetail.buildTradeDrawerSpec(tdSym, tdAct, posList)
          : (tdAct === "opt" ? { symbol: tdSym, secType: "OPT", action: "buy" } : { symbol: tdSym, secType: "STK", action: tdAct });
        if (spec) OrderHub.openGlobalDrawer(spec);
      }
      return;
    }
    var bdBtn = event.target.closest("[data-bottom-dock]");
    if (bdBtn) {
      var wantExp = bdBtn.getAttribute("data-bottom-dock") === "expand";
      if (document.documentElement && document.documentElement.classList) {
        document.documentElement.classList.toggle("bottom-collapsed", !wantExp);
      }
      try { localStorage.setItem("desk.bottomExpanded", wantExp ? "true" : "false"); } catch (_e) {}
      if (window.DeskChart && typeof window.DeskChart.syncChartSize === "function") {
        window.DeskChart.syncChartSize($("big-chart"), true);
      }
      return;
    }
    if (event.target.closest("[data-watch]")) { ctx.toggleStockWatch(); return; }
    if (event.target.closest("[data-confirm-for]")) return;
    if (event.target.closest("[data-side]")) { ctx.toggleSide(); return; }
    var act = event.target.closest("[data-act]");
    if (act && act.getAttribute("data-act") === "bkclose") {
      ctx.setBookOpenPref(false); window._bookForce = false; ctx.saveJSON("desk.bookOpen", false); ctx.paintBook();
    }
    if (act && act.getAttribute("data-act") === "bkopen") {
      ctx.setBookOpenPref(true); window._bookForce = window.matchMedia && window.matchMedia("(max-width: 1099px)").matches;
      ctx.saveJSON("desk.bookOpen", true); ctx.syncPresence(); ctx.paintBook();
    }
    var st = event.target.closest("[data-st]");
    if (st) ctx.switchStockTab(st.getAttribute("data-st"));
    var bt = event.target.closest("[data-b]");
    if (bt) { ctx.toggleBTab(bt.getAttribute("data-b")); ctx.paintBottom(ctx.stockSymbol()); }
    var bact = event.target.closest("[data-bact]");
    if (bact) ctx.handleBottomAction(bact);
    if (event.target.closest("[data-refresh-news]")) ctx.loadTodayNews(ctx.stockSymbol(), true);
    var nf = event.target.closest("[data-news-filter]");
    if (nf) {
      ctx.setTodayNewsFilter(nf.getAttribute("data-news-filter") || "all");
      if (ctx.stockSymbol() && window._sTab === "今日") ctx.fillStockPane(ctx.stockSymbol());
    }
  }

  function bindListAndGridEvents(ctx) {
    var tabs = $("desk-tabs");
    if (tabs) tabs.addEventListener("click", function (event) {
      var btn = event.target.closest("[data-g]");
      if (!btn) return;
      var nextGroup = btn.getAttribute("data-g");
      var curGroup = ctx.getGroup ? ctx.getGroup() : "";
      ctx.getFollowState().ghostOrder = [];
      ctx.setGroup(nextGroup);
      if (nextGroup && nextGroup !== curGroup) {
        if (window.DeskTable && DeskTable.bumpViewGen) DeskTable.bumpViewGen();
        if (ctx.clearDeskCaches) ctx.clearDeskCaches("", true);
      }
      ctx.renderList();
      var syncRes = ctx.syncPresence();
      var pull = function () { if (ctx.pullQuotes) ctx.pullQuotes(ctx.getListScope ? ctx.getListScope() : null, { force: nextGroup && nextGroup !== curGroup }); };
      if (syncRes && syncRes.then) syncRes.then(pull); else pull();
    });
    var tb = $("desk-tb");
    if (tb) {
      if (window.DeskCore && DeskCore.bindTableInteraction) DeskCore.bindTableInteraction(tb);
      tb.addEventListener("click", function (event) {
        var mv = event.target.closest("[data-follow-move]");
        if (mv) {
          event.preventDefault(); event.stopPropagation();
          ctx.moveFollowSymbol(mv.getAttribute("data-mv-sym"), Number(mv.getAttribute("data-follow-move")));
          return;
        }
        var star = event.target.closest("[data-follow-toggle]");
        if (star) {
          event.preventDefault(); event.stopPropagation();
          ctx.toggleFollowSymbol(star.getAttribute("data-follow-toggle"));
          return;
        }
        if (event.target.closest("a")) return;
        var tr = event.target.closest("tr[data-symbol]");
        if (!tr) return;
        if (event.detail > 1) { ctx.clearRowClickTimer(); return; }
        ctx.select(tr.getAttribute("data-symbol"));
      });
      tb.addEventListener("dblclick", function (event) {
        if (event.target.closest("[data-follow-toggle], [data-follow-move]")) return;
        var tr = event.target.closest("tr[data-symbol]");
        if (tr) ctx.openListedStock(tr.getAttribute("data-symbol"));
      });
    }
    var wrap = $("desk-tablewrap");
    if (wrap) wrap.addEventListener("scroll", function () {
      ctx.setListScrollTop(wrap.scrollTop || 0);
      clearTimeout(wrap._t);
      wrap._t = setTimeout(ctx.syncPresence, 200);
    });
    var grid = $("grid");
    if (grid) {
      grid.addEventListener("click", function (event) {
        var pick = event.target.closest("[data-pick]");
        if (pick) { ctx.openCmd({ anchor: pick, pick: function (sym) { ctx.replaceGridCell(Number(pick.getAttribute("data-pick")), sym); } }); return; }
        var cell = event.target.closest(".gc");
        if (!cell) return;
        if (event.detail > 1) { ctx.clearRowClickTimer(); return; }
        ctx.select(cell.getAttribute("data-symbol"));
      });
      grid.addEventListener("dblclick", function (event) {
        var cell = event.target.closest(".gc");
        if (cell) ctx.openListedStock(cell.getAttribute("data-symbol"));
      });
      ctx.bindGridDrag(grid);
    }
    ["btn-back", "btn-fwd", "btn-hist"].forEach(function (id) {
      var btn = $(id);
      if (!btn) return;
      btn.addEventListener("click", function () {
        if (id === "btn-hist") { ctx.openCmd(); return; }
        if (id === "btn-back") history.back();
        if (id === "btn-fwd") history.forward();
      });
    });
  }

  function controlListGrid(opts) {
    var p = opts || {};
    var c = _lastChromeCtx;
    if (!c) return { ok: false, error: "选股网格控制器未就绪" };
    if (p.grid_layout && c.setGridLayout) c.setGridLayout(Number(p.grid_layout));
    else if (p.grid_step === "cycle_layout" && c.cycleGridLayout) c.cycleGridLayout();
    if (p.grid_step === "prev" && c.stepGridPage) c.stepGridPage(-1);
    else if (p.grid_step === "next" && c.stepGridPage) c.stepGridPage(1);
    if (p.grid_source && c.setGridSrc) {
      if (p.grid_source === "custom" && c.toCustomGrid) { c.toCustomGrid(); c.setGridSrc("custom"); }
      else { c.setGridSrc(String(p.grid_source)); if (c.setGridPage) c.setGridPage(0); if (c.setGroup) c.setGroup(String(p.grid_source)); if (c.renderTabs) c.renderTabs(); }
      if (c.saveJSON) c.saveJSON("desk.gSrc", c.getGridSrc ? c.getGridSrc() : String(p.grid_source));
      if (c.renderList) c.renderList();
    }
    return { ok: true };
  }

  function setStockSimpleMode(wantSimple) {
    var c = _lastChromeCtx || _lastBridgeCtx;
    var btn = $("s-watch");
    var isOn = !!(btn && btn.getAttribute && btn.getAttribute("aria-pressed") === "true");
    if (!btn || !c || typeof c.toggleStockWatch !== "function") return { ok: false, error: "简洁看盘切换未就绪" };
    if (Boolean(wantSimple) !== isOn) c.toggleStockWatch();
    return { ok: true, simple_mode: Boolean(wantSimple) };
  }

  function resetBigChartZoom() {
    var c = _lastChromeCtx || _lastBridgeCtx;
    var chartEl = $("big-chart");
    if (c && typeof c.resetChartZoom === "function" && chartEl) {
      c.resetChartZoom(chartEl);
      return { ok: true };
    }
    return { ok: false, error: "图表缩放复位未就绪" };
  }

  window.DeskNav = {
    applyNav: applyNav,
    closeFlyouts: closeFlyouts,
    toggleFlyout: toggleFlyout,
    handleFlyoutEsc: handleFlyoutEsc,
    renderFilter: renderFilter,
    exportPicksCsv: exportPicksCsv,
    openCols: openCols,
    bindSplit: bindSplit,
    bindChromeEvents: bindChromeEvents,
    enforceNarrowSplit: enforceNarrowSplit,
    toggleAI: toggleAI,
    syncChrome: syncChrome,
    handleDocumentClick: handleDocumentClick,
    bindListAndGridEvents: bindListAndGridEvents,
    controlListGrid: controlListGrid,
    setStockSimpleMode: setStockSimpleMode,
    resetBigChartZoom: resetBigChartZoom
  };
})();
