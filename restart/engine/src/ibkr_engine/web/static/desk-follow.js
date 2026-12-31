/* 桌面端关注快捷栏、星标切换、顺序调整与全局刷新协作模块。只读与关注列表写盘，绝不触发报单。 */
(function () {
  "use strict";

  function $(id) { return document.getElementById(id); }

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function displayList(state) {
    if (!state.ghostOrder.length) return state.symbols.slice();
    var out = [];
    var seen = {};
    state.ghostOrder.forEach(function (s) {
      if (s && !seen[s]) { seen[s] = true; out.push(s); }
    });
    state.symbols.forEach(function (s) {
      if (s && !seen[s]) { seen[s] = true; out.push(s); }
    });
    return out;
  }

  /* 放得下的排在外面，放不下的收进「⋯」下拉；正在看的那只始终在外面。 */
  function fitTopQuick(box) {
    var more = box.querySelector && box.querySelector("[data-quick-more]");
    if (!more || !box.clientWidth) return;
    var pills = Array.prototype.slice.call(box.querySelectorAll("[data-qsym]"));
    pills.forEach(function (p) { p.hidden = false; });
    more.hidden = true;
    var out = [];
    if (box.scrollWidth > box.clientWidth) {
      more.hidden = false;
      for (var i = pills.length - 1; i >= 0 && box.scrollWidth > box.clientWidth; i -= 1) {
        if (pills[i].classList.contains("on")) continue;
        pills[i].hidden = true;
        out.unshift(pills[i]);
      }
    }
    var menu = $("quick-menu");
    if (!menu) return;
    var html = out.map(function (p) {
      return '<button type="button" class="sq-pill" data-qsym="' + esc(p.getAttribute("data-qsym")) + '">' + p.innerHTML + "</button>";
    }).join("");
    if (menu._lastHtml !== html) { menu._lastHtml = html; menu.innerHTML = html; }
    openQuickMenu(out.length > 0 && menu.classList.contains("on"));
  }

  function openQuickMenu(on) {
    var menu = $("quick-menu");
    var more = document.querySelector("[data-quick-more]");
    if (!menu || !more) return;
    menu.classList.toggle("on", on);
    more.setAttribute("aria-expanded", on ? "true" : "false");
    if (!on) return;
    var r = more.getBoundingClientRect();
    menu.style.right = "auto";
    menu.style.top = (r.bottom + 4) + "px";
    menu.style.left = Math.max(8, Math.min(r.left, window.innerWidth - menu.offsetWidth - 8)) + "px";
  }

  function bindTopQuick(box) {
    if (box._fitBound || typeof ResizeObserver !== "function") return;
    box._fitBound = true;
    var menu = document.createElement("div");
    menu.id = "quick-menu"; menu.className = "pop";
    document.body.appendChild(menu);
    menu.addEventListener("click", function (event) {
      var pill = event.target.closest("[data-qsym]");
      if (!pill) return;
      openQuickMenu(false);
      location.hash = "stock/" + encodeURIComponent(pill.getAttribute("data-qsym"));
    });
    document.addEventListener("click", function (event) {
      if (event.target.closest("[data-quick-more]")) openQuickMenu(!menu.classList.contains("on"));
      else if (!event.target.closest("#quick-menu")) openQuickMenu(false);
    });
    document.addEventListener("keydown", function (event) { if (event.key === "Escape") openQuickMenu(false); });
    var ro = new ResizeObserver(function () { fitTopQuick(box); });
    Array.prototype.forEach.call(box.parentNode.children, function (el) { if (el !== box) ro.observe(el); });
    ro.observe(box.parentNode);
  }

  function paintTopQuick(state, ctx) {
    var box = $("top-quick");
    if (!box) return;
    var cur = ctx.stockSymbol();
    var quotes = ctx.getQuotes();
    var html = state.symbols.map(function (s) {
      var sq = quotes[s] || {};
      var active = s === cur ? " on" : "";
      var dotCls = sq.pct > 0 ? "up" : (sq.pct < 0 ? "down" : "");
      return '<button type="button" class="sq-pill' + active + '" data-qsym="' + esc(s) + '" title="直达 ' + esc(s) + ' 个股页">' +
        '<span class="sq-dot ' + dotCls + '"></span>' + esc(s) + "</button>";
    }).join("");
    var addLabel = state.symbols.length ? "+" : "+ 添加关注股票";
    html += '<button type="button" class="sq-pill" data-quick-more aria-haspopup="true" aria-expanded="false" aria-label="更多关注" title="更多" hidden>⋯</button>';
    html += '<button type="button" class="sq-pill sq-add" data-add-follow title="在「关注」页配置快捷股票">' + esc(addLabel) + "</button>";
    if (box._lastHtml !== html) {
      box._lastHtml = html;
      box.innerHTML = html;
      bindTopQuick(box);
      fitTopQuick(box);
    }
  }

  function applyFollowList(state, list, wlRows, ctx) {
    var rowsChanged = false;
    if (Array.isArray(wlRows)) {
      var nextMap = {};
      var fpParts = [];
      wlRows.forEach(function (r) {
        if (r && r.symbol) {
          var su = String(r.symbol).trim().toUpperCase();
          nextMap[su] = r;
          fpParts.push(su + ":" + (r.last != null ? r.last : "") + ":" + (r.chg != null ? r.chg : "") + ":" + (r.pct != null ? r.pct : "") + ":" + (r.display_name || r.name_zh || ""));
        }
      });
      var rowsFp = fpParts.join("|");
      rowsChanged = rowsFp !== (state.lastRowsFp || "");
      state.lastRowsFp = rowsFp;
      state.rowsMap = nextMap;
    }
    if (!Array.isArray(list)) return;
    var next = [];
    var seen = {};
    list.forEach(function (s) {
      var u = String(s || "").trim().toUpperCase();
      if (u && !seen[u]) { seen[u] = true; next.push(u); }
    });
    var changed = next.join(",") !== state.symbols.join(",");
    state.symbols = next;
    state.loaded = true;
    if (ctx && typeof ctx.syncWatch === "function") ctx.syncWatch(next);
    paintTopQuick(state, ctx);
    var sym = ctx.stockSymbol();
    if (sym && changed) {
      var star = document.querySelector("#s-head [data-follow-toggle]");
      if (star) {
        var on = state.symbols.indexOf(sym) >= 0;
        star.classList.toggle("on", on);
        star.textContent = on ? "★ 已关注" : "☆ 关注";
      }
    }
    var onList = !!(ctx.isListHash && ctx.hashPage && ctx.isListHash(ctx.hashPage()) && !ctx.stockSymbol());
    var gridOn = !!(ctx.getGridOn && ctx.getGridOn());
    var gridSrcFollow = !!(gridOn && ctx.getGridSourceName && ctx.getGridSourceName() === "关注");
    var followActive = ctx.getGroup() === "关注" || gridSrcFollow;
    if (followActive && (changed || rowsChanged)) {
      if (ctx.getGroup() === "关注") {
        ctx.renderTabs();
        ctx.renderBody();
      }
      if (onList && gridOn && ctx.renderGrid) {
        var gridHost = $("grid");
        var gridEmpty = !!(gridHost && typeof gridHost.querySelector === "function" && !gridHost.querySelector(".gc") && state.symbols.length > 0);
        if (changed || gridEmpty) ctx.renderGrid();
      }
      if (onList && changed && ctx.ensureInitialSelection) ctx.ensureInitialSelection();
      if (onList) ctx.syncPresence();
    } else if (changed) {
      if (onList && ctx.renderTabs) ctx.renderTabs();
      var fmeta = $("follow-add-meta");
      if (fmeta) fmeta.textContent = "已关注 " + state.symbols.length + " 只 · 顺序即顶部快捷栏顺序（点 ↑↓ 调序）";
      var tb = $("desk-tb");
      if (tb && tb.querySelectorAll) {
        tb.querySelectorAll("[data-follow-toggle]").forEach(function (btn) {
          var key = String(btn.getAttribute("data-follow-toggle") || "").toUpperCase();
          var on2 = state.symbols.indexOf(key) >= 0;
          btn.classList.toggle("on", on2);
          btn.textContent = on2 ? "★" : "☆";
          btn.title = on2 ? "取消关注" : "加入关注";
        });
      }
    }
    if (changed && window.DeskBooks && DeskBooks.syncFollowStars) DeskBooks.syncFollowStars();
  }

  function moveFollowSymbol(state, sym, delta, ctx) {
    var u = String(sym || "").trim().toUpperCase();
    var idx = state.symbols.indexOf(u);
    if (idx < 0) return;
    var nextIdx = idx + delta;
    if (nextIdx < 0 || nextIdx >= state.symbols.length) return;
    state.ghostOrder = [];
    var order = state.symbols.slice();
    order.splice(idx, 1);
    order.splice(nextIdx, 0, u);
    applyFollowList(state, order, null, ctx);
    state.pendingMut = (state.pendingMut || 0) + 1;
    var rTok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
    fetch("/api/watchlist/reorder", {
      method: "POST",
      credentials: "same-origin",
      headers: rTok ? { "Content-Type": "application/json", "X-CSRF-Token": rTok } : { "Content-Type": "application/json" },
      body: JSON.stringify({ symbols: order })
    }).then(function (r) { return r && r.ok ? r.json() : null; }).then(function (data) {
      if (data && data.ok && data.watchlist) {
        applyFollowList(state, data.watchlist.symbols, data.watchlist.rows, ctx);
      }
    }).catch(function () {}).then(function () {
      state.pendingMut = Math.max(0, (state.pendingMut || 1) - 1);
    });
  }

  function showFollowError(msg) {
    if (!msg) return;
    if (typeof window !== "undefined" && window.DeskCore && typeof window.DeskCore.toast === "function") {
      window.DeskCore.toast(msg, "error");
      return;
    }
    var box = document.getElementById("follow-toast");
    if (!box) {
      box = document.createElement("div");
      box.id = "follow-toast";
      box.className = "follow-toast";
      document.body.appendChild(box);
    }
    box.textContent = msg;
    box.hidden = false;
    clearTimeout(box._t);
    box._t = setTimeout(function () { box.hidden = true; }, 3200);
  }

  function loadFollowSymbols(state, ctx) {
    if (window.__DESK_TEST) return;
    fetch("/api/watchlist", { credentials: "same-origin" })
      .then(function (r) { return r && r.ok ? r.json() : null; })
      .then(function (data) {
        var wl = data && data.watchlist;
        if (wl && Array.isArray(wl.symbols)) applyFollowList(state, wl.symbols, wl.rows, ctx);
      })
      .catch(function () {});
  }

  function toggleFollowSymbol(state, sym, ctx) {
    var u = String(sym || "").trim().toUpperCase();
    if (!u) return;
    var wasFollowed = state.symbols.indexOf(u) >= 0;
    var onFollowList = ctx.isListHash(ctx.hashPage()) && !ctx.stockSymbol() && ctx.getGroup() === "关注";
    if (wasFollowed && onFollowList) {
      state.ghostOrder = displayList(state);
    }
    state.pendingMut = (state.pendingMut || 0) + 1;
    var tTok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
    fetch("/api/watchlist/toggle", {
      method: "POST",
      credentials: "same-origin",
      headers: tTok ? { "Content-Type": "application/json", "X-CSRF-Token": tTok } : { "Content-Type": "application/json" },
      body: JSON.stringify({ symbol: u })
    }).then(function (r) {
      return r.json().catch(function () { return { ok: false, error: "关注请求失败" }; });
    }).then(function (data) {
      if (!data || !data.ok) {
        showFollowError((data && data.error) || ("无法更新关注：" + u));
        return;
      }
      if (data.watchlist && Array.isArray(data.watchlist.symbols)) {
        applyFollowList(state, data.watchlist.symbols, data.watchlist.rows, ctx);
        if (window.WatchlistPage && WatchlistPage.apply) {
          WatchlistPage.apply({ watchlist: data.watchlist });
        }
      } else {
        loadFollowSymbols(state, ctx);
      }
    }).catch(function () {
      showFollowError("网络异常，未能更新关注：" + u);
    }).then(function () {
      state.pendingMut = Math.max(0, (state.pendingMut || 1) - 1);
    });
  }

  function refreshCurrentPage(state, ctx) {
    var btn = $("btn-refresh");
    if (btn && btn.classList) {
      btn.classList.remove("is-spinning");
      void btn.offsetWidth;
      btn.classList.add("is-spinning");
      clearTimeout(btn._spT);
      btn._spT = setTimeout(function () { btn.classList.remove("is-spinning"); }, 600);
    }
    state.ghostOrder = [];
    loadFollowSymbols(state, ctx);
    var sym = ctx.stockSymbol();
    if (sym) {
      ctx.loadStockAnalysis(sym);
      if (window._sTab === "今日") ctx.loadTodayNews(sym, true);
      ctx.paintBottom(sym);
      ctx.pullQuotes(ctx.getListScope());
      return;
    }
    var page = ctx.hashPage();
    if (page === "returns") {
      if (window.LedgerPage && LedgerPage.refresh) { LedgerPage.refresh(); return; }
      if (window.LedgerBoard && LedgerBoard.load) { LedgerBoard.load(true); return; }
    }
    if (page === "trades") {
      if (window.TradesHistory && TradesHistory.refresh) { TradesHistory.refresh(); return; }
    }
    if (page === "bookkeeping") {
      if (window.BookkeepingPage && BookkeepingPage.refresh) { BookkeepingPage.refresh(); return; }
    }
    if (page === "auto-trade") {
      if (window.AutoTradePage) { AutoTradePage.refresh(); return; }
    }
    if (page === "news") {
      var nr = $("news-refresh");
      if (nr) nr.click();
      return;
    }
    if (ctx.isListHash(page)) {
      ctx.renderList();
      ctx.pullQuotes(ctx.getListScope());
      ctx.loadMetrics(ctx.getListScope());
      ctx.syncPresence();
      return;
    }
    fetch("/api/snapshot", { credentials: "same-origin" })
      .then(function (r) { return r && r.ok ? r.json() : null; })
      .then(function (snap) {
        if (!snap) return;
        if (window.PanelRender && PanelRender.apply) PanelRender.apply(snap);
        if (window.DeskBooks && DeskBooks.apply) DeskBooks.apply(snap);
        ctx.onSnapshot(snap);
      }).catch(function () {});
  }

  window.DeskFollow = {
    displayList: displayList,
    paintTopQuick: paintTopQuick,
    applyFollowList: applyFollowList,
    moveFollowSymbol: moveFollowSymbol,
    showFollowError: showFollowError,
    loadFollowSymbols: loadFollowSymbols,
    toggleFollowSymbol: toggleFollowSymbol,
    isMutating: function (state) { return !!(state && state.pendingMut > 0); },
    refreshCurrentPage: refreshCurrentPage
  };
})();
