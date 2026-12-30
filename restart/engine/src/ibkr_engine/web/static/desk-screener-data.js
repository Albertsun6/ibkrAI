/* 选股全市场雷达、指标拉取、自选同步与个股简洁看盘切换（window.DeskScreenerData，从 desk.js 拆出）。 */
(function () {
  "use strict";

  function applyStockWatch(ctx) {
    var simple = ctx.getStockSimple();
    var on = simple === true && !!ctx.stockSymbol();
    ctx.setStockSimpleClass(on);
    var btn = ctx.$("s-watch");
    if (btn) {
      var label = simple ? "完整" : "简洁";
      btn.textContent = label;
      btn.setAttribute("aria-pressed", simple ? "true" : "false");
      btn.setAttribute("aria-label", label);
      btn.classList.toggle("on", simple === true);
    }
    if (window.requestAnimationFrame) window.requestAnimationFrame(ctx.resizeStockChart);
    else ctx.resizeStockChart();
  }

  function toggleStockWatch(ctx) {
    var sym = ctx.stockSymbol();
    var stockSimple = ctx.getStockSimple();
    if (!stockSimple && window._sTab && window._sTab !== "图表") ctx.setStockTabSaved(window._sTab);
    stockSimple = !stockSimple;
    ctx.setStockSimple(stockSimple);
    ctx.saveJSON("desk.stockSimple", stockSimple);
    var saved = ctx.getStockTabSaved();
    if (stockSimple) {
      if (window._sTab !== "图表") {
        window._sTab = "图表";
        if (sym) { ctx.renderStock(sym); return; }
      }
    } else if (saved && ctx.STOCK_PANE_TABS.indexOf(saved) >= 0) {
      var back = saved;
      ctx.setStockTabSaved("");
      if (back !== "图表") {
        window._sTab = back;
        if (sym) { ctx.renderStock(sym); return; }
      }
    } else {
      ctx.setStockTabSaved("");
    }
    applyStockWatch(ctx);
    if (sym) ctx.paintStockHead(sym);
  }

  function loadMetrics(sc, ctx) {
    if (!window.fetch) return;
    var ctrl = window.AbortController ? new AbortController() : null;
    if (ctrl && sc && sc.track) sc.track(function () { ctrl.abort(); });
    var opts = ctrl ? { credentials: "same-origin", signal: ctrl.signal } : { credentials: "same-origin" };
    fetch("/api/picks/metrics", opts).then(function (res) { return res.ok ? res.json() : null; }).then(function (body) {
      if (!body || !body.rows) return;
      if (body.screening && typeof body.screening === "object") {
        ctx.setScreeningCfg(Object.assign({}, ctx.getScreeningCfg(), body.screening));
      }
      var nextM = {};
      body.rows.forEach(function (row) {
        if (!row || !row.symbol) return;
        var item = {};
        ctx.METRIC_KEYS.forEach(function (key) { item[key] = row[key] == null ? null : row[key]; });
        nextM[row.symbol] = item;
      });
      var sig = ""; try { sig = JSON.stringify(nextM); } catch (_e) {}
      var metricsSig = ctx.getMetricsSig();
      var unchanged = !!(sig && metricsSig !== null && sig === metricsSig);
      ctx.setMetrics(nextM, sig);
      var cache = ctx.lifecycle().cache("desk-metrics", 12);
      Object.keys(nextM).forEach(function (sym) { cache.set(sym, nextM[sym]); });
      if (window.DeskTable && DeskTable.ingestMetrics) DeskTable.ingestMetrics(nextM);
      if (unchanged) return;
      ctx.renderBody();
      if (ctx.hashPage() === "screener") ctx.renderScreener({ liveOnly: true });
      if (ctx.getSelected()) ctx.renderDetail();
      else if (ctx.getSharedDetailSym() && ctx.isBooksHash(ctx.hashPage()) && !ctx.stockSymbol()) ctx.paintSharedDetailQuote();
      if (ctx.stockSymbol()) ctx.refreshStockFacts(ctx.stockSymbol());
    }).catch(function () {});
  }

  function fetchUniverse(force, ctx) {
    if (!window.fetch || (ctx.isUniverseBusy() && !force)) return;
    ctx.setUniverseBusy(true);
    ctx.setUniverseFailed(false);
    ctx.renderScreener();
    fetch("/api/picks/universe", { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (body) {
        ctx.setUniverseBusy(false);
        ctx.setUniverseFailed(!body);
        if (body) {
          ctx.setUniverseDoc(body);
          if (body.screening) ctx.setScreeningCfg(Object.assign({}, ctx.getScreeningCfg(), body.screening));
        }
        ctx.renderScreener();
      })
      .catch(function () { ctx.setUniverseBusy(false); ctx.setUniverseFailed(true); ctx.renderScreener(); });
  }

  function runUniverseRadarScan(ctx) {
    if (!window.fetch || ctx.isUniverseRadarBusy()) return;
    ctx.setUniverseRadarBusy(true);
    ctx.renderScreener();
    var uTok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
    fetch("/api/picks/universe-scan", {
      method: "POST",
      credentials: "same-origin",
      headers: uTok ? { Accept: "application/json", "X-CSRF-Token": uTok } : { Accept: "application/json" },
    })
      .then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      })
      .then(function (body) {
        ctx.setUniverseRadarBusy(false);
        if (body) {
          ctx.setUniverseDoc(body);
          if (body.screening) ctx.setScreeningCfg(Object.assign({}, ctx.getScreeningCfg(), body.screening));
        }
        ctx.renderScreener();
      })
      .catch(function (err) {
        ctx.setUniverseRadarBusy(false);
        var curDoc = ctx.getUniverseDoc();
        var base = curDoc ? Object.assign({}, curDoc) : { ok: true, rows: [] };
        base.radar_status = "error";
        base.radar_ok = false;
        base.radar_cached = false;
        base.radar_error = (err && err.message) ? String(err.message) : "网络异常";
        ctx.setUniverseDoc(base);
        ctx.renderScreener();
      });
  }

  function syncWatchSymbols(symbols, ctx) {
    var watch = ctx.getWatch();
    var followState = ctx.followState;
    var added = [];
    (symbols || []).forEach(function (raw) {
      var sym = String(raw || "").trim().toUpperCase();
      if (!sym) return;
      if (watch.indexOf(sym) < 0) watch.push(sym);
      if (followState.symbols.indexOf(sym) < 0) added.push(sym);
    });
    ctx.saveJSON("desk.watch", watch);
    if (!added.length || !window.fetch) { ctx.renderScreener(); return; }
    ctx.setUniverseWatchMsg("");
    Promise.all(added.map(function (sym) {
      var wlTok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
      return fetch("/api/watchlist", {
        method: "POST",
        credentials: "same-origin",
        headers: wlTok ? { "Content-Type": "application/json", "X-CSRF-Token": wlTok } : { "Content-Type": "application/json" },
        body: JSON.stringify({ symbol: sym, auto_pick: true }),
      }).then(function (r) { return r.json().catch(function () { return { ok: false }; }); }).catch(function () { return { ok: false }; });
    })).then(function (results) {
      var anyOffline = false;
      var curDoc = ctx.getUniverseDoc();
      results.forEach(function (res, i) {
        if (res && res.ok && res.watchlist && Array.isArray(res.watchlist.symbols)) {
          ctx.applyFollowList(res.watchlist.symbols, res.watchlist.rows);
          if (window.WatchlistPage && WatchlistPage.apply) WatchlistPage.apply({ watchlist: res.watchlist });
          if (curDoc && Array.isArray(curDoc.rows)) {
            curDoc.rows.forEach(function (r) { if (r && r.symbol === added[i]) r.in_watch = true; });
          }
        } else if (res && !res.ok) { anyOffline = true; }
      });
      if (anyOffline) ctx.setUniverseWatchMsg("已本地加入；服务端同步需连 IB Gateway");
      ctx.renderScreener();
    });
  }

  function toggleWatch(sym, ctx) {
    var clean = String(sym || "").trim().toUpperCase();
    if (!clean) return;
    var watch = ctx.getWatch();
    var i = watch.indexOf(clean);
    if (i >= 0) watch.splice(i, 1);
    else watch.push(clean);
    ctx.saveJSON("desk.watch", watch);
    if (window.DeskFollow && DeskFollow.toggleFollowSymbol) {
      DeskFollow.toggleFollowSymbol(ctx.followState, clean, ctx.followCtx());
      return;
    }
    var tgTok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
    fetch("/api/watchlist/toggle", {
      method: "POST",
      credentials: "same-origin",
      headers: tgTok ? { "Content-Type": "application/json", "X-CSRF-Token": tgTok } : { "Content-Type": "application/json" },
      body: JSON.stringify({ symbol: clean }),
    }).catch(function () {});
    if (ctx.isListHash(ctx.hashPage())) ctx.renderList();
  }

  window.DeskScreenerData = {
    applyStockWatch: applyStockWatch,
    toggleStockWatch: toggleStockWatch,
    loadMetrics: loadMetrics,
    fetchUniverse: fetchUniverse,
    runUniverseRadarScan: runUniverseRadarScan,
    syncWatchSymbols: syncWatchSymbols,
    toggleWatch: toggleWatch,
  };
})();
