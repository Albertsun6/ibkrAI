/* 侧栏导航与飞出层定位（fixed 防裁剪）、顶部导航按钮、快捷键与选股外围事件绑定（window.DeskNav）。 */
(function () {
  "use strict";

  var flyAnchor = null;
  var openFlyId = "";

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
    ["fly-reports", "fly-drafts"].forEach(function (fid) {
      var fly = $(fid);
      if (fly) fly.hidden = true;
    });
    if (restoreFocus && flyAnchor && typeof flyAnchor.focus === "function") {
      try { flyAnchor.focus(); } catch (_err) {}
    }
    openFlyId = "";
    if (restoreFocus) flyAnchor = null;
  }

  function toggleFlyout(btn, flyId) {
    var fly = $(flyId);
    var other = $(flyId === "fly-reports" ? "fly-drafts" : "fly-reports");
    if (other) other.hidden = true;
    if (!fly) return;
    var nextOpen = !!fly.hidden;
    if (!nextOpen) {
      fly.hidden = true;
      openFlyId = "";
      return;
    }
    flyAnchor = btn || null;
    openFlyId = flyId;
    fly.hidden = false;
    placeFlyout(fly, btn);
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
        if (!grip) return;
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
      if (event.target.closest("#s-back")) { location.hash = "picks"; return; }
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
        if (!cell) return;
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
        if (nav === "ai") { ctx.toggleAI(); return; }
        if (nav === "reports" || nav === "drafts") {
          toggleFlyout(btn, nav === "reports" ? "fly-reports" : "fly-drafts");
          return;
        }
        closeFlyouts(false);
        if (nav === "list") {
          if (ctx.hashPage() && ctx.hashPage() !== "picks") location.hash = "picks";
          else ctx.syncChrome();
          return;
        }
        if (nav === "overview") { location.hash = "returns"; return; }
        if (nav === "fills") { location.hash = "returns?tab=fills"; return; }
        if (nav) location.hash = nav;
      });
    });
    ["fly-reports", "fly-drafts"].forEach(function (fid) {
      var fly = $(fid);
      if (!fly) return;
      fly.addEventListener("click", function (event) {
        if (event.target.closest("a")) closeFlyouts(false);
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
    window.addEventListener("beforeinput", function (event) {
      if (event.target === $("cmdq")) return;
      if (!/^[\/、]$/.test(event.data || "")) return;
      if (ctx.typing(event.target)) { event.preventDefault(); ctx.openCmd(); }
    }, true);
    var cmdq = $("cmdq");
    if (cmdq) cmdq.addEventListener("input", ctx.onCmdInput);
    var ai = $("btn-ai");
    if (ai) ai.addEventListener("click", function () { ctx.toggleAI(); });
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

  window.DeskNav = {
    applyNav: applyNav,
    closeFlyouts: closeFlyouts,
    toggleFlyout: toggleFlyout,
    handleFlyoutEsc: handleFlyoutEsc,
    renderFilter: renderFilter,
    exportPicksCsv: exportPicksCsv,
    openCols: openCols,
    bindSplit: bindSplit,
    bindChromeEvents: bindChromeEvents
  };
})();
