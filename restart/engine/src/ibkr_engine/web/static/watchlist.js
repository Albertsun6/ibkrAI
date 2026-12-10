/* 导航「关注」页。和选股「峰哥关注」（#watch）不是同一份名单。
   点搜索结果即加入，不把输入框原文存进去。行上只留行情；删除、下单、手工挪动在菜单里。提交只出草稿。 */
(function (global) {
  "use strict";

  var symbols = [];
  var rows = [];
  var limit = 30;
  var sortMode = "manual";
  var ticketSymbol = "";
  var searchTimer = null;
  var searchSeq = 0;
  var searchRows = [];
  var pickedIndex = -1;
  var composing = false;

  function $(id) {
    return global.document.getElementById(id);
  }

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function readInitial() {
    var table = $("watchlist-table");
    symbols = [];
    if (!table) return;
    var found = table.querySelectorAll("tbody tr[data-symbol]");
    for (var i = 0; i < found.length; i++) {
      var sym = found[i].getAttribute("data-symbol");
      if (sym) symbols.push(sym);
    }
    if (table.getAttribute("data-limit")) limit = parseInt(table.getAttribute("data-limit"), 10) || 30;
  }

  function starHtml(symbol, on) {
    var mark = on ? "★" : "☆";
    var cls = on ? "watch-star is-on" : "watch-star";
    var label = (on ? "取消关注 " : "加入关注 ") + symbol;
    return (
      '<button type="button" class="' +
      cls +
      '" data-watch-star="' +
      esc(symbol) +
      '" aria-pressed="' +
      (on ? "true" : "false") +
      '" aria-label="' +
      esc(label) +
      '" title="' +
      (on ? "取消关注" : "加入关注") +
      '">' +
      mark +
      "</button>"
    );
  }

  function paintStars() {
    var set = {};
    for (var i = 0; i < symbols.length; i++) set[String(symbols[i]).toUpperCase()] = true;
    var hosts = global.document.querySelectorAll(
      "#positions-table tr[data-symbol], #picks-table tr.picks-row[data-symbol]"
    );
    for (var h = 0; h < hosts.length; h++) {
      var row = hosts[h];
      if (row.getAttribute("data-total") === "1") continue;
      var sym = row.getAttribute("data-symbol") || "";
      if (!sym || row.querySelector("[data-watch-star]")) continue;
      var cell = row.querySelector("td");
      if (cell) cell.insertAdjacentHTML("beforeend", starHtml(sym, !!set[sym.toUpperCase()]));
    }
    var buttons = global.document.querySelectorAll("[data-watch-star]");
    for (var b = 0; b < buttons.length; b++) {
      var btn = buttons[b];
      var key = String(btn.getAttribute("data-watch-star") || "").toUpperCase();
      var on = !!set[key];
      btn.classList.toggle("is-on", on);
      btn.textContent = on ? "★" : "☆";
      btn.setAttribute("aria-pressed", on ? "true" : "false");
      btn.setAttribute("aria-label", (on ? "取消关注 " : "加入关注 ") + key);
      btn.title = on ? "取消关注" : "加入关注";
    }
  }

  function showError(text) {
    var el = $("watchlist-error");
    if (!el) return;
    if (!text) {
      el.hidden = true;
      el.textContent = "";
      return;
    }
    el.hidden = false;
    el.textContent = text;
  }

  function post(url, body) {
    var hdrs = { "Content-Type": "application/json" };
    var tok = (global.DeskCore && global.DeskCore.csrfToken && global.DeskCore.csrfToken()) || "";
    if (tok) hdrs["X-CSRF-Token"] = tok;
    return fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: hdrs,
      body: JSON.stringify(body || {}),
    }).then(function (res) {
      return res.json().then(function (data) {
        data._status = res.status;
        return data;
      });
    });
  }

  var lastSymbolsStr = "";
  var tableDirty = false;

  function isFollowPageActive() {
    if (followActive) return true;
    var p = $("page-follow");
    if (p && p.getAttribute && p.getAttribute("data-page") === "follow") {
      return !!(p.classList && p.classList.contains("is-active"));
    }
    var h = (global.location && global.location.hash) || "";
    if (/^#?follow(?:[?/&]|$)/i.test(h)) return true;
    var bp = global.document && global.document.body && global.document.body.getAttribute ? global.document.body.getAttribute("data-page") : "";
    if (bp) return bp === "follow";
    return typeof global.DeskCore === "undefined" && typeof global.PageLifecycle === "undefined";
  }

  function applyBlock(block, opts) {
    if (!block) return;
    var nextSyms = (block.symbols || []).slice();
    var symStr = nextSyms.join(",");
    var symsChanged = symStr !== lastSymbolsStr;
    lastSymbolsStr = symStr;
    symbols = nextSyms;
    rows = (block.rows || []).slice();
    if (global.PageLifecycle) global.PageLifecycle.scope("follow").hold("rows", rows);
    limit = block.limit || 30;
    var count = $("watchlist-count");
    if (count) count.textContent = (block.count || symbols.length) + " / " + limit;
    renderTable();
    if (symsChanged || (opts && opts.fromMutation)) {
      paintStars();
      if (global.DeskPanel && global.DeskPanel.syncFollow) global.DeskPanel.syncFollow(symbols);
    }
  }

  function shownRows() {
    var copy = rows.slice();
    if (sortMode === "change") {
      copy.sort(function (a, b) {
        var av = a.change_pct_num;
        var bv = b.change_pct_num;
        if (av == null && bv == null) return 0;
        if (av == null) return 1;
        if (bv == null) return -1;
        return bv - av;
      });
    }
    return copy;
  }

  function paintSort() {
    var root = $("watchlist-sort-toggle");
    if (!root || !root.querySelectorAll) return;
    var buttons = root.querySelectorAll("[data-sort]");
    for (var i = 0; i < buttons.length; i++) {
      var on = buttons[i].getAttribute("data-sort") === sortMode;
      buttons[i].setAttribute("aria-pressed", on ? "true" : "false");
    }
  }

  function renderTable() {
    paintSort();
    var body = $("watchlist-body");
    if (!body) return;
    if (!isFollowPageActive()) {
      tableDirty = true;
      return;
    }
    tableDirty = false;
    if (global.DeskCore && global.DeskCore.bindTableInteraction) global.DeskCore.bindTableInteraction(body);
    var list = shownRows();
    if (!list.length) {
      var emptyHtml = '<tr class="empty-row"><td colspan="7" class="muted">还没有关注</td></tr>';
      if (global.DeskCore && global.DeskCore.patchHtmlIfChanged) global.DeskCore.patchHtmlIfChanged(body, emptyHtml, { deferWhilePressed: true });
      else body.innerHTML = emptyHtml;
      return;
    }
    var html = "";
    for (var i = 0; i < list.length; i++) html += rowHtml(list[i]);
    if (global.DeskCore && global.DeskCore.patchTableBody) global.DeskCore.patchTableBody(body, html);
    else body.innerHTML = html;
  }

  function rowHtml(row) {
    var symbol = row.symbol || "";
    var name = row.name || "—";
    var stale = row.stale ? " stale" : "";
    var drag = sortMode === "manual" ? "true" : "false";
    return (
      '<tr class="watchlist-row" data-symbol="' +
      esc(symbol) +
      '" draggable="' +
      drag +
      '">' +
      '<td class="mono">' +
      starHtml(symbol, true) +
      '<a class="stock-link" href="#stock/' +
      esc(symbol) +
      '">' +
      esc(symbol) +
      "</a></td>" +
      "<td>" +
      esc(name) +
      "</td>" +
      '<td class="num mono quote-last' +
      stale +
      '">' +
      esc(row.last_text || "—") +
      "</td>" +
      '<td class="num mono ' +
      esc(row.change_css || "") +
      stale +
      '">' +
      esc(row.change_text || "—") +
      "</td>" +
      '<td class="num mono ' +
      esc(row.change_pct_css || "") +
      stale +
      '">' +
      esc(row.change_pct_text || "—") +
      "</td>" +
      '<td class="quote-source">' +
      esc(row.quote_label || "—") +
      "</td>" +
      '<td class="watchlist-actions">' +
      '<button type="button" class="btn watchlist-more" data-watch-menu="' +
      esc(symbol) +
      '" aria-label="菜单 ' +
      esc(symbol) +
      '">⋯</button></td></tr>'
    );
  }

  function closeMenu() {
    var menu = $("watchlist-menu");
    if (global.DeskCore && global.DeskCore.popEsc) global.DeskCore.popEsc("watchlist-menu");
    if (!menu) return;
    menu.hidden = true;
    if (menu.removeAttribute) menu.removeAttribute("data-symbol");
  }

  function openMenu(symbol, x, y) {
    var menu = $("watchlist-menu");
    if (!menu || !symbol) return;
    menu.setAttribute("data-symbol", symbol);
    var manual = sortMode === "manual";
    var order = manualOrder();
    var index = order.indexOf(symbol);
    var up = menu.querySelector ? menu.querySelector('[data-menu="up"]') : null;
    var down = menu.querySelector ? menu.querySelector('[data-menu="down"]') : null;
    if (up) {
      up.hidden = !manual;
      up.disabled = index <= 0;
    }
    if (down) {
      down.hidden = !manual;
      down.disabled = index < 0 || index >= order.length - 1;
    }
    menu.hidden = false;
    var width = menu.offsetWidth || 140;
    var height = menu.offsetHeight || 148;
    var viewW = global.innerWidth || 800;
    var viewH = global.innerHeight || 800;
    var left = Math.max(8, Math.min(x, viewW - width - 8));
    var top = Math.max(8, Math.min(y, viewH - height - 8));
    menu.style.left = Math.round(left) + "px";
    menu.style.top = Math.round(top) + "px";
    if (global.DeskCore && global.DeskCore.pushEsc) global.DeskCore.pushEsc("watchlist-menu", closeMenu);
  }

  function manualOrder() {
    return symbols.slice();
  }

  function move(symbol, dir) {
    var order = manualOrder();
    var index = order.indexOf(symbol);
    if (index < 0) return;
    var next = dir === "up" ? index - 1 : index + 1;
    if (next < 0 || next >= order.length) return;
    var tmp = order[index];
    order[index] = order[next];
    order[next] = tmp;
    sortMode = "manual";
    post("/api/watchlist/reorder", { symbols: order }).then(function (data) {
      if (!data.ok) {
        showError(data.error || "排序没有保存");
        return;
      }
      showError("");
      applyBlock(data.watchlist, { fromMutation: true });
    });
  }

  function openTicket(symbol) {
    var cleanSym = String(symbol || "").trim().toUpperCase();
    if (!cleanSym) return;
    if (global.OrderHub && typeof global.OrderHub.openGlobalDrawer === "function") {
      global.OrderHub.openGlobalDrawer({ symbol: cleanSym });
      return;
    }
    if (global.location) global.location.hash = "orders";
  }

  var followActive = false;
  var followLeaseTimer = null;

  function watchTabId() {
    return global.__DESK_TAB_ID || (global.__DESK_TAB_ID = "t_" + Math.random().toString(36).slice(2, 10) + "_" + Date.now().toString(36));
  }

  function clearFollowLeaseTimer() {
    if (followLeaseTimer) {
      clearInterval(followLeaseTimer);
      followLeaseTimer = null;
    }
  }

  function wsLive() {
    return !!(global.__PANEL_LIVE && global.__PANEL_LIVE.isWsReady && global.__PANEL_LIVE.isWsReady());
  }

  function presence(active) {
    if (global.__PANEL_LIVE && global.__PANEL_LIVE.syncView && global.__PANEL_LIVE.syncView({ watchlist: { active: !!active } })) {
      return;
    }
    var body = { active: !!active, tab_id: watchTabId() };
    var payload = JSON.stringify(body);
    if (!active && global.navigator && global.navigator.sendBeacon) {
      try {
        var bTok = (global.DeskCore && global.DeskCore.csrfToken && global.DeskCore.csrfToken()) || "";
        var bPayload = bTok ? JSON.stringify(Object.assign({ csrf_token: bTok }, body)) : payload;
        var blob = new Blob([bPayload], { type: "application/json" });
        if (global.navigator.sendBeacon("/api/watchlist/presence", blob)) return;
      } catch (err) {}
    }
    post("/api/watchlist/presence", body).catch(function () {});
  }

  function dropFollowMemory() {
    rows = [];
    searchRows = [];
    if (searchTimer) {
      clearTimeout(searchTimer);
      searchTimer = null;
    }
  }

  function armFollow() {
    var life = global.PageLifecycle;
    if (!life) return;
    var sc = life.scope("follow");
    if (sc._armed) return;
    sc._armed = true;
    sc.track(function () {
      clearFollowLeaseTimer();
      dropFollowMemory();
      if (followActive) {
        followActive = false;
        presence(false);
      }
    });
    sc.hold("rows", rows);
  }

  function onPage(id) {
    var on = id === "follow";
    if (on) {
      armFollow();
      if (!followActive) {
        followActive = true;
        presence(true);
      }
      if (tableDirty) renderTable();
      if (!followLeaseTimer) {
        followLeaseTimer = setInterval(function () {
          if (!followActive || wsLive()) return;
          if (global.document && global.document.hidden) return;
          presence(true);
        }, 25000);
      }
      return;
    }
    clearFollowLeaseTimer();
    dropFollowMemory();
    if (followActive) {
      followActive = false;
      presence(false);
    }
    if (global.PageLifecycle) global.PageLifecycle.release("follow");
  }

  function apply(snap) {
    if (!snap || !snap.watchlist) return;
    applyBlock(snap.watchlist);
  }

  function hideResults() {
    searchSeq += 1;
    if (searchTimer) {
      clearTimeout(searchTimer);
      searchTimer = null;
    }
    searchRows = [];
    pickedIndex = -1;
    var list = $("watchlist-results");
    if (list) {
      list.hidden = true;
      list.innerHTML = "";
    }
    var input = $("watchlist-symbol");
    if (input) input.setAttribute("aria-expanded", "false");
    if (global.DeskCore && global.DeskCore.popEsc) global.DeskCore.popEsc("watchlist-results");
  }

  function placeResults() {
    var list = $("watchlist-results");
    var input = $("watchlist-symbol");
    if (!list || !input || list.hidden || !input.getBoundingClientRect) return;
    var rect = input.getBoundingClientRect();
    var margin = 8;
    var viewW = global.innerWidth || 800;
    var viewH = global.innerHeight || 800;
    var left = Math.max(margin, rect.left);
    var width = Math.max(180, Math.min(rect.width || 180, viewW - left - margin));
    var top = rect.bottom + 4;
    var maxH = Math.max(96, Math.min(280, viewH - top - margin));
    list.style.left = Math.round(left) + "px";
    list.style.top = Math.round(top) + "px";
    list.style.width = Math.round(width) + "px";
    list.style.maxHeight = Math.round(maxH) + "px";
  }

  function showList(html) {
    var list = $("watchlist-results");
    var input = $("watchlist-symbol");
    if (!list) return;
    list.innerHTML = html;
    list.hidden = false;
    if (input) input.setAttribute("aria-expanded", "true");
    placeResults();
    if (global.DeskCore && global.DeskCore.pushEsc) global.DeskCore.pushEsc("watchlist-results", hideResults);
  }

  function statusHtml(text) {
    return '<li class="watchlist-results-status" role="presentation">' + esc(text) + "</li>";
  }

  function paintResults() {
    if (!searchRows.length) {
      showList(statusHtml("无匹配"));
      return;
    }
    var html = "";
    for (var i = 0; i < searchRows.length; i++) html += resultHtml(searchRows[i], i === pickedIndex);
    showList(html);
  }

  function resultHtml(row, active) {
    return (
      '<li role="option">' +
      '<button type="button" class="watchlist-pick' +
      (active ? " is-active" : "") +
      '" data-watch-pick="1" data-symbol="' +
      esc(row.symbol) +
      '" data-sec-type="' +
      esc(row.sec_type || "STK") +
      '" data-con-id="' +
      esc(row.con_id) +
      '"><span class="mono">' +
      esc(row.symbol) +
      "</span><span>" +
      esc(row.name || "—") +
      "</span><span>" +
      esc(row.market || "—") +
      "</span><span>" +
      esc(row.type || "股票") +
      "</span></button></li>"
    );
  }

  function addContract(row) {
    if (!row || !row.symbol || !row.con_id) {
      showError("请选择一只");
      return;
    }
    post("/api/watchlist", {
      symbol: row.symbol,
      sec_type: row.sec_type || "STK",
      con_id: row.con_id,
    }).then(function (data) {
      if (!data.ok) {
        showError(data.error || "没有加入");
        return;
      }
      showError(data.already ? "已在关注" : "");
      var input = $("watchlist-symbol");
      if (input) input.value = "";
      hideResults();
      applyBlock(data.watchlist, { fromMutation: true });
    });
  }

  function runSearch() {
    var input = $("watchlist-symbol");
    var q = input ? String(input.value || "").trim() : "";
    var seq = ++searchSeq;
    if (!q) {
      hideResults();
      return;
    }
    fetch("/api/watchlist/search?q=" + encodeURIComponent(q))
      .then(function (res) {
        return res.json().then(function (data) {
          data._status = res.status;
          return data;
        });
      })
      .then(function (data) {
        if (seq !== searchSeq) return;
        var current = $("watchlist-symbol");
        if (!current || String(current.value || "").trim() !== q) return;
        if (!data.ok) {
          searchRows = [];
          pickedIndex = -1;
          showList(statusHtml(data.error || "没有查到"));
          showError(data.error || "没有查到");
          return;
        }
        searchRows = (data.rows || []).slice();
        pickedIndex = searchRows.length ? 0 : -1;
        showError("");
        paintResults();
      })
      .catch(function () {
        if (seq !== searchSeq) return;
        searchRows = [];
        pickedIndex = -1;
        showList(statusHtml("没有查到"));
        showError("没有查到");
      });
  }

  function scheduleSearch() {
    if (searchTimer) clearTimeout(searchTimer);
    searchTimer = setTimeout(runSearch, 300);
  }

  if (global.addEventListener) {
    global.addEventListener("resize", placeResults);
    global.addEventListener("scroll", placeResults, true);
  }

  readInitial();

  var addForm = $("watchlist-add");
  var addInput = $("watchlist-symbol");
  if (addInput) {
    addInput.addEventListener("compositionstart", function () {
      composing = true;
    });
    addInput.addEventListener("compositionend", function () {
      composing = false;
      scheduleSearch();
    });
    addInput.addEventListener("input", function () {
      if (!composing) scheduleSearch();
    });
    addInput.addEventListener("keydown", function (event) {
      if (composing || event.isComposing || event.keyCode === 229) return;
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        if (!searchRows.length) return;
        event.preventDefault();
        var step = event.key === "ArrowDown" ? 1 : -1;
        pickedIndex = (pickedIndex + step + searchRows.length) % searchRows.length;
        paintResults();
      } else if (event.key === "Escape") {
        hideResults();
      }
    });
    addInput.addEventListener("blur", function () {
      setTimeout(function () {
        var active = global.document.activeElement;
        if (active && active.closest && active.closest("#watchlist-results")) return;
        hideResults();
      }, 200);
    });
  }
  if (addForm) {
    addForm.addEventListener("submit", function (event) {
      event.preventDefault();
      if (pickedIndex >= 0 && searchRows[pickedIndex]) addContract(searchRows[pickedIndex]);
      else showError("请选择一只");
    });
  }

  global.document.addEventListener("mousedown", function (event) {
    if (event.target.closest && event.target.closest("[data-watch-pick]")) event.preventDefault();
  });

  global.document.addEventListener("click", function (event) {
    if (
      blockRowClick &&
      event.target.closest("#watchlist-table tr.watchlist-row") &&
      !event.target.closest("#watchlist-menu, [data-watch-menu], [data-watch-star]")
    ) {
      event.preventDefault();
      return;
    }
    var pick = event.target.closest("[data-watch-pick]");
    if (pick) {
      event.preventDefault();
      event.stopPropagation();
      addContract({
        symbol: pick.getAttribute("data-symbol"),
        sec_type: pick.getAttribute("data-sec-type") || "STK",
        con_id: parseInt(pick.getAttribute("data-con-id"), 10),
      });
      return;
    }
    var star = event.target.closest("[data-watch-star]");
    if (star) {
      event.preventDefault();
      event.stopPropagation();
      post("/api/watchlist/toggle", { symbol: star.getAttribute("data-watch-star") }).then(function (data) {
        if (!data.ok) {
          showError(data.error || "没有改成");
          return;
        }
        showError("");
        if (data.watchlist) applyBlock(data.watchlist, { fromMutation: true });
      });
      return;
    }
    var item = event.target.closest("#watchlist-menu [data-menu]");
    if (item) {
      event.preventDefault();
      event.stopPropagation();
      var menu = $("watchlist-menu");
      var menuSymbol = menu ? menu.getAttribute("data-symbol") : "";
      var action = item.getAttribute("data-menu");
      closeMenu();
      if (!menuSymbol || item.disabled) return;
      if (action === "order") openTicket(menuSymbol);
      else if (action === "remove") {
        post("/api/watchlist/remove", { symbol: menuSymbol }).then(function (data) {
          if (data.watchlist) applyBlock(data.watchlist, { fromMutation: true });
        });
      } else if (action === "up" || action === "down") move(menuSymbol, action);
      return;
    }
    var more = event.target.closest("[data-watch-menu]");
    if (more) {
      event.preventDefault();
      event.stopPropagation();
      var rect = more.getBoundingClientRect ? more.getBoundingClientRect() : { left: 0, bottom: 0 };
      openMenu(more.getAttribute("data-watch-menu"), rect.left, rect.bottom + 4);
      return;
    }
    var open = $("watchlist-menu");
    if (open && !open.hidden && !(event.target.closest && event.target.closest("#watchlist-menu"))) closeMenu();
  });

  var sortToggle = $("watchlist-sort-toggle");
  if (sortToggle) {
    sortToggle.addEventListener("click", function (event) {
      var btn = event.target.closest("[data-sort]");
      if (!btn) return;
      var mode = btn.getAttribute("data-sort");
      if (mode !== "change" && mode !== "manual") return;
      sortMode = mode;
      closeMenu();
      renderTable();
    });
  }
  paintSort();

  var table = $("watchlist-table");
  if (table) {
    var dragSymbol = "";
    table.addEventListener("dragstart", function (event) {
      if (sortMode !== "manual") {
        event.preventDefault();
        return;
      }
      if (event.target.closest("button, a, input")) {
        event.preventDefault();
        return;
      }
      var row = event.target.closest("tr.watchlist-row");
      if (!row) return;
      dragSymbol = row.getAttribute("data-symbol") || "";
      if (event.dataTransfer) {
        event.dataTransfer.setData("text/plain", dragSymbol);
        event.dataTransfer.effectAllowed = "move";
      }
    });
    table.addEventListener("dragover", function (event) {
      if (sortMode !== "manual") return;
      if (event.target.closest("tr.watchlist-row")) event.preventDefault();
    });
    table.addEventListener("drop", function (event) {
      if (sortMode !== "manual") return;
      var row = event.target.closest("tr.watchlist-row");
      if (!row || !dragSymbol) return;
      event.preventDefault();
      var target = row.getAttribute("data-symbol");
      var order = manualOrder();
      var from = order.indexOf(dragSymbol);
      var to = order.indexOf(target);
      if (from < 0 || to < 0 || from === to) return;
      order.splice(from, 1);
      order.splice(to, 0, dragSymbol);
      post("/api/watchlist/reorder", { symbols: order }).then(function (data) {
        if (data.ok && data.watchlist) applyBlock(data.watchlist, { fromMutation: true });
      });
    });
  }

  var press = null;
  var blockRowClick = false;

  function clearPress() {
    if (press && press.timer) clearTimeout(press.timer);
    press = null;
  }

  function noteRowGesture() {
    blockRowClick = true;
    setTimeout(function () {
      blockRowClick = false;
    }, 700);
  }

  global.document.addEventListener("contextmenu", function (event) {
    if (!event.target || !event.target.closest) return;
    var row = event.target.closest("#watchlist-table tr.watchlist-row");
    if (!row) return;
    event.preventDefault();
    noteRowGesture();
    openMenu(row.getAttribute("data-symbol"), event.clientX, event.clientY);
  });

  global.document.addEventListener("pointerdown", function (event) {
    if (!event.target || !event.target.closest) return;
    if (event.pointerType === "mouse") return;
    if (event.target.closest("button, a, input, #watchlist-menu")) return;
    var row = event.target.closest("#watchlist-table tr.watchlist-row");
    if (!row) return;
    var symbol = row.getAttribute("data-symbol") || "";
    var startX = event.clientX;
    var startY = event.clientY;
    var timer = setTimeout(function () {
      press = null;
      noteRowGesture();
      openMenu(symbol, startX, startY);
    }, 550);
    press = { timer: timer, x: startX, y: startY };
  });

  global.document.addEventListener("pointermove", function (event) {
    if (!press) return;
    var dx = event.clientX - press.x;
    var dy = event.clientY - press.y;
    if (dx * dx + dy * dy > 64) clearPress();
  });

  global.document.addEventListener("pointerup", clearPress);
  global.document.addEventListener("pointercancel", clearPress);

  global.document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") closeMenu();
  });

  var scrollBox = $("watchlist-scroll");
  if (scrollBox) scrollBox.addEventListener("scroll", closeMenu);

  if (global.document.body && global.document.body.getAttribute("data-page") === "follow") onPage("follow");

  global.WatchlistPage = {
    apply: apply,
    onPage: onPage,
    paintStars: paintStars,
    openTicket: openTicket,
    search: function (q) {
      return fetch("/api/watchlist/search?q=" + encodeURIComponent(String(q || "")), {
        credentials: "same-origin",
      }).then(function (r) {
        return r.json().catch(function () { return { ok: false, error: "查询失败" }; });
      });
    },
  };
})(window);
