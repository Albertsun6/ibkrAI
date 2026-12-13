(function () {
  const PAGES = [
    "overview",
    "positions",
    "orders",
    "fills",
    "risk",
    "pacing",
    "returns",
    "reports",
    "news",
    "picks",
    "follow",
    "status",
    "help",
  ];
  // 只走 hash 路由、不在顶部导航里的页：个股详情 #stock/代码（#52）、峰哥关注 #watch（#62）。
  const ROUTE_ONLY = ["stock", "watch"];
  const STORE = "ibkr-panel-page";
  // #145：次要页收进「更多」。hash 仍是这些 id。
  const MORE_LABEL = {
    reports: "日报",
    returns: "收益曲线",
    risk: "保证金提醒",
    pacing: "出站节奏",
    status: "状态",
    help: "说明",
  };

  function known(id) {
    return PAGES.indexOf(id) >= 0 || ROUTE_ONLY.indexOf(id) >= 0;
  }

  function rawPage() {
    return (location.hash || "").replace(/^#/, "").split(/[?&/]/)[0];
  }

  function pageFromHash() {
    // #stock/AAPL?s=options 也算 stock 页（#52）。#names 旧链接打开说明页的名称对照。
    // #options 旧链接打开持仓页的「期权」分段（#111）。
    const raw = rawPage();
    if (raw === "names") return "help";
    if (raw === "options") return "positions";
    if (raw === "settings") {
      window.__deskFocusBox = "owner-settings-box";
      return "status";
    }
    if (raw === "trades") return "returns";
    if (raw === "drafts" || raw === "ai-drafts" || raw === "place") return "orders";
    return known(raw) ? raw : "";
  }

  function openLegacyOptions() {
    try {
      localStorage.setItem("ibkr-list-seg:positions", "option");
    } catch (err) {
      /* 分段只在这次跳转里生效 */
    }
    if (window.ListTable && ListTable.setSegment) ListTable.setSegment("option");
  }

  function currentId() {
    return document.body.getAttribute("data-page") || "overview";
  }

  function remember(id) {
    // 详情页要带代码，不记住，免得下次无代码打开。关注页同样不记住。
    if (id === "stock" || id === "watch") return;
    try {
      sessionStorage.setItem(STORE, id);
    } catch (err) {
      /* 隐私模式没有 sessionStorage 时只靠 hash */
    }
  }

  function recalled() {
    try {
      return sessionStorage.getItem(STORE) || "";
    } catch (err) {
      return "";
    }
  }

  function show(id, writeHash) {
    if (rawPage() === "names") {
      location.replace("#help?s=names");
      return;
    }
    if (rawPage() === "trades") {
      var rawHash = (location.hash || "");
      var qPart = rawHash.indexOf("?") >= 0 ? rawHash.slice(rawHash.indexOf("?") + 1) : "";
      var cleanQ = qPart.split("&").filter(function (kv) { return kv && kv.indexOf("tab=") !== 0; }).join("&");
      var nextHash = "#returns?tab=fills" + (cleanQ ? "&" + cleanQ : "");
      if (typeof history !== "undefined" && history.replaceState) {
        history.replaceState(null, "", nextHash);
      } else {
        location.replace(nextHash);
        return;
      }
      id = "returns";
    }
    if (rawPage() === "settings") {
      window.__deskFocusBox = "owner-settings-box";
      if (typeof history !== "undefined" && history.replaceState) history.replaceState(null, "", "#status");
      else if (location.replace) { location.replace("#status"); return; }
      id = "status";
    }
    if (rawPage() === "options") {
      openLegacyOptions();
      id = "positions";
      if (location.replace) location.replace("#positions");
    }
    const rpage = rawPage();
    if (rpage === "drafts" || rpage === "ai-drafts" || rpage === "place") {
      var openDrawer = rpage === "place";
      id = "orders";
      if (location.replace) location.replace("#orders");
      if (openDrawer && window.OrderHub && window.OrderHub.openGlobalDrawer) {
        window.OrderHub.openGlobalDrawer({ symbol: "" });
      }
    }
    if (!known(id)) id = "overview";
    var prev = document.body.getAttribute("data-page") || "";
    document.body.setAttribute("data-page", id);
    if (window.PageLifecycle && prev && prev !== id) window.PageLifecycle.release(prev);
    document.documentElement.setAttribute("data-page", id);
    remember(id);
    var pages = document.querySelectorAll(".page");
    for (var i = 0; i < pages.length; i++) {
      pages[i].classList.toggle("is-active", pages[i].getAttribute("data-page") === id);
    }
    var tabs = document.querySelectorAll(".page-nav a[data-page], #nav-more-panel a[data-page]");
    for (var t = 0; t < tabs.length; t++) {
      var on = tabs[t].getAttribute("data-page") === id;
      tabs[t].classList.toggle("is-active", on);
      if (on) tabs[t].setAttribute("aria-current", "page");
      else tabs[t].removeAttribute("aria-current");
    }
    syncMore(id);
    setMoreOpen(false);
    if (writeHash !== false && pageFromHash() !== id && !(document.body.getAttribute("data-initial-page") === id && !location.hash)) {
      location.hash = id;
    }
    if (window.WatchlistPage && WatchlistPage.onPage) WatchlistPage.onPage(id);
    if (window.NewsPage && NewsPage.onPage) NewsPage.onPage(id);
    if (id === "status") {
      if (window.PanelRender && PanelRender.refreshStatusDiagnostics) PanelRender.refreshStatusDiagnostics(true);
      if (window.StatusAudit && StatusAudit.onPage) StatusAudit.onPage(id);
      if (window.OwnerSettings && OwnerSettings.onPage) OwnerSettings.onPage(id);
      if (window.__deskFocusBox) {
        var fbox = document.getElementById(window.__deskFocusBox);
        window.__deskFocusBox = "";
        if (fbox && fbox.scrollIntoView) {
          setTimeout(function () { fbox.scrollIntoView({ behavior: "smooth", block: "start" }); }, 60);
        }
      }
    }
    if (id === "help") {
      // #help?s=picks 直接跳到说明页对应小节。
      var sect = (location.hash || "").match(/[?&]s=([a-z_]+)/);
      var target = sect ? document.getElementById("help-" + sect[1]) : null;
      if (target && target.scrollIntoView) target.scrollIntoView({ block: "start" });
    }
    var baseTitle = document.body.getAttribute("data-default-title") || "";
    if (id === "stock") {
      if (window.StockDetail && window.StockDetail.title) document.title = window.StockDetail.title();
    } else if (id === "picks") {
      document.title = "选股";
    } else if (id === "watch") {
      document.title = "峰哥关注";
    } else if (id === "follow") {
      document.title = "关注";
    } else if (id === "news") {
      document.title = "新闻";
    } else if (id === "positions") {
      document.title = "持仓";
    } else if (id === "orders") {
      document.title = "订单";
    } else {
      document.title = baseTitle || document.title;
    }
    if (
      window.DeskAIUIRegistry &&
      typeof window.DeskAIUIRegistry.notifyReady === "function" &&
      ["overview", "risk", "pacing", "reports", "fills", "help", "watch", "status"].indexOf(id) >= 0
    ) {
      window.DeskAIUIRegistry.notifyReady(id);
    }
  }

  function initPage() {
    var fromHash = pageFromHash();
    var forced = document.body.getAttribute("data-initial-page") || "";
    /* 新面板默认是选股列表。空 hash 和 #picks 不落到旧的账户概览。 */
    if (document.body.classList.contains("desk-body") && (!fromHash || fromHash === "picks") && (!forced || forced === "picks")) {
      document.body.classList.remove("desk-legacy");
      document.documentElement.setAttribute("data-page", "desk");
      return;
    }
    var id = fromHash || (known(forced) ? forced : "") || recalled();
    if (!known(id)) id = "overview";
    show(id, !fromHash && !forced);
  }

  function rowIsEmpty(tr) {
    return tr.classList.contains("empty-row") || tr.getAttribute("data-empty") === "1";
  }

  function setupTable(table) {
    var size = parseInt(table.getAttribute("data-page-size") || "8", 10);
    if (!(size > 0)) size = 8;
    var body = table.tBodies[0];
    if (!body) return;
    var rows = [];
    for (var i = 0; i < body.rows.length; i++) {
      if (!rowIsEmpty(body.rows[i])) rows.push(body.rows[i]);
    }
    if (table.nextElementSibling && table.nextElementSibling.classList.contains("table-pager")) {
      table.nextElementSibling.remove();
    }
    for (var u = 0; u < body.rows.length; u++) body.rows[u].hidden = false;
    if (rows.length <= size) return;
    var nav = document.createElement("nav");
    nav.className = "table-pager";
    nav.setAttribute("aria-label", "表格翻页");
    nav.innerHTML =
      '<button type="button" class="btn table-prev">上页</button>' +
      '<span class="table-indicator"></span>' +
      '<button type="button" class="btn table-next">下页</button>';
    table.insertAdjacentElement("afterend", nav);
    var page = 0;
    var prev = nav.querySelector(".table-prev");
    var next = nav.querySelector(".table-next");
    var label = nav.querySelector(".table-indicator");
    function render() {
      var pages = Math.ceil(rows.length / size);
      if (page < 0) page = 0;
      if (page > pages - 1) page = pages - 1;
      for (var r = 0; r < rows.length; r++) {
        var on = r >= page * size && r < (page + 1) * size;
        rows[r].hidden = !on;
      }
      label.textContent = page + 1 + " / " + pages + " · " + rows.length + " 行";
      prev.disabled = page <= 0;
      next.disabled = page >= pages - 1;
    }
    prev.addEventListener("click", function () {
      page -= 1;
      render();
    });
    next.addEventListener("click", function () {
      page += 1;
      render();
    });
    render();
  }

  function initTables() {
    var tables = document.querySelectorAll("table.paged-table");
    for (var i = 0; i < tables.length; i++) setupTable(tables[i]);
  }

  function syncMore(id) {
    var btn = document.getElementById("nav-more-btn");
    var label = document.getElementById("nav-more-label");
    if (!btn || !label) return;
    var name = MORE_LABEL[id] || "";
    btn.classList.toggle("is-active", !!name);
    label.textContent = name ? "更多 · " + name : "更多";
  }

  function placeMorePanel() {
    var btn = document.getElementById("nav-more-btn");
    var panel = document.getElementById("nav-more-panel");
    if (!btn || !panel) return;
    var rect = btn.getBoundingClientRect();
    var right = Math.round(window.innerWidth - rect.right);
    if (right < 8) right = 8;
    panel.style.top = Math.round(rect.bottom + 4) + "px";
    panel.style.right = right + "px";
    panel.style.left = "auto";
    var box = panel.getBoundingClientRect();
    if (box.left < 8) {
      panel.style.right = "auto";
      panel.style.left = "8px";
    }
  }

  function setMoreOpen(open) {
    var btn = document.getElementById("nav-more-btn");
    var panel = document.getElementById("nav-more-panel");
    var home = document.getElementById("nav-more");
    if (!btn || !panel || !home) return;
    if (open) {
      if (panel.parentNode !== document.body) document.body.appendChild(panel);
      panel.hidden = false;
      placeMorePanel();
      btn.setAttribute("aria-expanded", "true");
      return;
    }
    panel.hidden = true;
    btn.setAttribute("aria-expanded", "false");
    if (panel.parentNode !== home) home.appendChild(panel);
  }

  document.addEventListener("click", function (e) {
    var target = e.target;
    if (!target || !target.closest) return;
    if (target.closest("#nav-more-btn")) {
      e.preventDefault();
      var btn = document.getElementById("nav-more-btn");
      setMoreOpen(!(btn && btn.getAttribute("aria-expanded") === "true"));
      return;
    }
    var tab = target.closest(".page-nav a[data-page], #nav-more-panel a[data-page]");
    if (tab && tab.getAttribute("data-page")) {
      e.preventDefault();
      show(tab.getAttribute("data-page"));
      return;
    }
    var openBtn = document.getElementById("nav-more-btn");
    if (openBtn && openBtn.getAttribute("aria-expanded") === "true" && !target.closest("#nav-more-panel")) {
      setMoreOpen(false);
    }
  });

  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    var btn = document.getElementById("nav-more-btn");
    if (btn && btn.getAttribute("aria-expanded") === "true") setMoreOpen(false);
  });

  window.addEventListener("resize", function () {
    var btn = document.getElementById("nav-more-btn");
    if (btn && btn.getAttribute("aria-expanded") === "true") placeMorePanel();
  });

  document.addEventListener(
    "scroll",
    function () {
      var btn = document.getElementById("nav-more-btn");
      if (btn && btn.getAttribute("aria-expanded") === "true") placeMorePanel();
    },
    true
  );

  // 整页「上一页 / 页码 / 下一页」和左右方向键翻页已去掉（峰哥 2026-10-04 20:11）。
  // 切页只走顶部导航和 hash 路由；方向键留给表格横向滚动。

  window.addEventListener("hashchange", function () {
    show(pageFromHash() || "overview", false);
  });

  document.addEventListener("submit", function (e) {
    remember(currentId());
    if (e && e.target) syncCsrfInput(e.target);
  });

  function readCsrfToken() {
    if (window.DeskCore && window.DeskCore.csrfToken) return window.DeskCore.csrfToken();
    var meta = document.querySelector ? document.querySelector('meta[name="ibkr-csrf"]') : null;
    return meta && meta.getAttribute ? String(meta.getAttribute("content") || "").trim() : "";
  }
  function syncCsrfInput(form) {
    if (!form || !form.querySelector) return;
    var act = String(form.getAttribute && form.getAttribute("action") || "");
    if (act.indexOf("/actions/") < 0 && !form.classList.contains("js-confirm-token")) return;
    var tok = readCsrfToken();
    var inp = form.querySelector("[name=csrf_token]");
    if (!inp && document.createElement) {
      inp = document.createElement("input");
      inp.type = "hidden";
      inp.name = "csrf_token";
      form.appendChild(inp);
    }
    if (inp) inp.value = tok;
  }

  document.addEventListener("click", function (e) {
    var open = e.target && e.target.closest ? e.target.closest("[data-confirm-for]") : null;
    if (!open) return;
    var action = open.getAttribute("data-action") || "submit";
    var expiredSubmit = open.getAttribute("data-expired") === "1" && action === "submit";
    if (open.disabled || expiredSubmit) return;
    var draftId = open.getAttribute("data-confirm-for") || "";
    var isManual = open.getAttribute("data-manual") === "1";
    var permId = Number(open.getAttribute("data-perm-id") || open.getAttribute("data-order-id") || 0);
    if ((!draftId && !((action === "cancel" || action === "amend") && isManual && permId > 0)) || !window.OrderModal) return;
    var rawPx = open.getAttribute("data-price");
    var rawStop = open.getAttribute("data-stop-price");
    var baseInfo = {
      draftId: draftId,
      manual: isManual,
      permId: permId,
      shortId: open.getAttribute("data-short-id") || "",
      orderId: open.getAttribute("data-order-id") || "",
      symbol: open.getAttribute("data-symbol") || "",
      side: open.getAttribute("data-side") || "",
      qty: open.getAttribute("data-qty") || "",
      orderType: open.getAttribute("data-type") || "LMT",
      secType: open.getAttribute("data-sec-type") || "STK",
      expiry: open.getAttribute("data-expiry") || "",
      strike: open.getAttribute("data-strike") || "",
      right: open.getAttribute("data-right") || "",
      conId: open.getAttribute("data-con-id") || "",
      limitPrice: rawPx !== null && rawPx !== "" && !isNaN(Number(rawPx)) ? Number(rawPx) : "",
      stopPrice: rawStop !== null && rawStop !== "" && !isNaN(Number(rawStop)) ? Number(rawStop) : "",
      tif: open.getAttribute("data-tif") || "",
      outsideRth: open.getAttribute("data-outside-rth") === "1",
      notional: open.getAttribute("data-notional") || "",
      margin: open.getAttribute("data-margin") || "",
      children: (open.getAttribute("data-children") || "").split(/[、,]/).map(function (s) { return s.trim(); }).filter(Boolean),
    };
    if (action === "cancel") {
      window.OrderModal.openCancel(baseInfo);
    } else if (action === "amend") {
      if (window.OrderHub && window.OrderHub.amendOrder) window.OrderHub.amendOrder(baseInfo);
      else window.OrderModal.openAmend(baseInfo);
    } else {
      window.OrderModal.openRuleDraftConfirm(Object.assign(baseInfo, {
        overLimit: open.getAttribute("data-over-limit") === "1",
        limitReasons: (open.getAttribute("data-limit-reasons") || "").split("；").filter(Boolean),
        limitNote: open.getAttribute("data-limit-note") || "",
        previewZh: open.getAttribute("data-preview") || "",
      }));
    }
  });

  document.addEventListener("submit", function (e) {
    var form = e.target;
    if (!form || !form.classList || !form.classList.contains("js-confirm-token")) return;
    e.preventDefault();
    var id = (form.action || "").split("/").pop();
    if (!id || !window.OrderModal) return;
    window.OrderModal.openRuleDraftConfirm({
      draftId: id,
      overLimit: form.getAttribute("data-over-limit") === "1",
      warnings: ["whatIf 风险警告"],
    });
  });

  document.addEventListener("click", function (e) {
    var button = e.target && e.target.closest ? e.target.closest("#orders-refresh") : null;
    if (!button) return;
    var note = document.getElementById("orders-refresh-note");
    button.disabled = true;
    var hdrs = { Accept: "application/json", "Content-Type": "application/json" };
    var csrf = readCsrfToken();
    if (csrf) hdrs["X-CSRF-Token"] = csrf;
    fetch("/api/orders/refresh", { method: "POST", headers: hdrs, credentials: "same-origin", body: "{}" })
      .then(function (res) {
        return res.json().then(function (data) {
          return { status: res.status, data: data || {} };
        });
      })
      .then(function (pack) {
        var text = pack.data.message || pack.data.error || "";
        if (note) note.textContent = text;
        if (pack.data && pack.data.ok && window.OrderHub && window.OrderHub.refreshSnapshot) {
          window.OrderHub.refreshSnapshot();
        }
      })
      .catch(function () {
        if (note) note.textContent = "刷新请求失败";
      })
      .then(function () {
        window.setTimeout(function () {
          button.disabled = false;
        }, 800);
      });
  });

  var watchRange = document.getElementById("watch-range-toggle");
  if (watchRange) {
    function paintWatchRange() {
      var nodes = document.querySelectorAll("#watch-table .watch-range");
      for (var i = 0; i < nodes.length; i++) nodes[i].hidden = !watchRange.checked;
    }
    try {
      watchRange.checked = window.localStorage.getItem("ibkr-watch-day-range") === "1";
    } catch (err) {
      watchRange.checked = false;
    }
    watchRange.addEventListener("change", function () {
      try {
        window.localStorage.setItem("ibkr-watch-day-range", watchRange.checked ? "1" : "0");
      } catch (err) {}
      paintWatchRange();
    });
    paintWatchRange();
  }

  initPage();
  initTables();

  window.PanelPages = {
    pages: PAGES,
    show: show,
    refreshTables: initTables,
  };
})();
