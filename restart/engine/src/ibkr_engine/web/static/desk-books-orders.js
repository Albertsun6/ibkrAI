/* 订单状态多选筛选、改单追溯时间线抽屉、历史归档与成交明细视图（window.DeskOrdersHelper）。 */
(function () {
  "use strict";

  var STORAGE_KEY = "desk.ordersStatusFilter";
  var STATUS_PILLS = [
    ["all", "全部", ""],
    ["Submitted", "已报", "Submitted"],
    ["PreSubmitted", "预提交", "PreSubmitted"],
    ["PendingSubmit", "待提交", "PendingSubmit / ApiPending"],
    ["PendingCancel", "待撤", "PendingCancel"],
    ["Inactive", "未生效", "Inactive"],
    ["Partial", "部分成交", "Partial"]
  ];
  var ARCHIVE_PILLS = [
    ["", "全部归档", ""],
    ["Filled", "已成交", "Filled"],
    ["Cancelled", "已撤单", "Cancelled"],
    ["Inactive", "未生效", "Inactive / Rejected"]
  ];
  var ARCHIVE_SOURCE_PILLS = [
    ["", "全部来源"],
    ["ai", "AI"],
    ["panel", "面板"],
    ["external_tws", "外部"]
  ];
  var STATUS_FALLBACK = {
    PendingSubmit: "待提交", ApiPending: "待提交", PreSubmitted: "预提交",
    Submitted: "已报", PendingCancel: "待撤", Filled: "已成交",
    Cancelled: "已撤单", ApiCancelled: "已撤单", Inactive: "未生效", Rejected: "已拒单"
  };

  function gl() {
    return typeof window !== "undefined" ? (window.DeskGlossary || (window.DeskCore && window.DeskCore.glossary) || null) : null;
  }

  function gT(key, fb) {
    var g = gl();
    return g && g.t ? g.t(key, fb) : fb;
  }

  function gStatus(code, fb) {
    var raw = String(code == null ? "" : code).trim();
    if (!raw) return fb || "--";
    var g = gl();
    if (g && g.orderStatus) {
      var mapped = g.orderStatus(raw);
      if (mapped && mapped !== raw) return mapped;
    }
    return STATUS_FALLBACK[raw] || fb || raw;
  }

  function gSrc(code, fb) {
    var raw = String(code == null ? "" : code).trim();
    if (!raw) return fb || "";
    var g = gl();
    if (g && g.orderSource) return g.orderSource(raw);
    return fb || raw;
  }

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function loadStatusFilter() {
    try {
      var raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return [];
      var arr = JSON.parse(raw);
      return Array.isArray(arr) ? arr.filter(function (s) { return typeof s === "string" && s; }) : [];
    } catch (_e) {
      return [];
    }
  }

  function saveStatusFilter(list) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(Array.isArray(list) ? list : []));
    } catch (_e) {}
  }

  function matchesStatus(row, key) {
    if (!row) return false;
    var st = String(row.status || "");
    if (key === "Partial") {
      return Number(row.filled || 0) > 0 && Number(row.remaining || 0) > 0;
    }
    if (key === "PendingSubmit") {
      return st === "PendingSubmit" || st === "ApiPending";
    }
    return st === key;
  }

  function filterOrderRows(rows, activeList) {
    var list = Array.isArray(rows) ? rows : [];
    var sel = Array.isArray(activeList) ? activeList.filter(Boolean) : [];
    if (!sel.length) return list;
    return list.filter(function (row) {
      return sel.some(function (key) { return matchesStatus(row, key); });
    });
  }

  function countsByStatus(rows) {
    var list = Array.isArray(rows) ? rows : [];
    var out = { all: list.length };
    STATUS_PILLS.forEach(function (pair) {
      var k = pair[0];
      if (k === "all") return;
      out[k] = list.filter(function (r) { return matchesStatus(r, k); }).length;
    });
    return out;
  }

  function ordersModeBarHtml(rows, mode, fillsCount) {
    var curMode = mode === "archive" ? "archive" : (mode === "fills" ? "fills" : "active");
    if (!window.DeskUI) return "";
    return window.DeskUI.segmented({ mode: "tabs", attr: "data-ord-mode", label: "挂单视图", value: curMode, items: [
      { id: "active", label: gT("order_lifecycle.tab_active", "活动委托"), count: rows.length },
      { id: "archive", label: gT("order_lifecycle.tab_archive", "历史归档") },
      { id: "fills", label: gT("order_lifecycle.tab_fills", "成交明细"), count: fillsCount }
    ].map(function (item) {
      item.tabId = "orders-tab-" + item.id;
      item.panelId = "books-wrap";
      return item;
    }) });
  }

  function syncOrdersTopRow(isOrders, rows, mode, fillsCount) {
    if (typeof document === "undefined" || !document.getElementById) return false;
    var topSlot = document.getElementById("books-top-slot");
    if (!topSlot || !topSlot.querySelector || !window.DeskUI) return false;
    var bar = document.getElementById("orders-mode-bar");
    var cancelBtn = document.getElementById("books-global-cancel");
    var curMode = mode === "archive" ? "archive" : (mode === "fills" ? "fills" : "active");
    if (!isOrders) {
      if (bar) bar.hidden = true;
      var wrap = document.getElementById("books-wrap");
      if (wrap && wrap.removeAttribute) {
        wrap.removeAttribute("role");
        wrap.removeAttribute("aria-labelledby");
      }
      if (cancelBtn) cancelBtn.hidden = true;
      return false;
    }
    if (!bar) {
      bar = document.createElement("div");
      bar.id = "orders-mode-bar";
      bar.className = "ord-mode-bar";
      if (topSlot.insertBefore) topSlot.insertBefore(bar, topSlot.querySelector(".tools"));
      else topSlot.appendChild(bar);
      window.DeskUI.bindTabs(bar);
    }
    bar.hidden = false;
    var panel = document.getElementById("books-wrap");
    if (panel) {
      panel.setAttribute("role", "tabpanel");
      panel.setAttribute("aria-labelledby", "orders-tab-" + curMode);
    }
    if (!bar.querySelector("[data-ord-mode]")) {
      bar.innerHTML = ordersModeBarHtml(rows, curMode, fillsCount);
    } else {
      // 不替换页签节点，行情推送期间保留按下状态和键盘焦点。
      bar.querySelectorAll("[data-ord-mode]").forEach(function (btn) {
        var id = btn.getAttribute("data-ord-mode"), selected = id === curMode;
        if (btn.getAttribute("aria-selected") !== String(selected)) {
          btn.setAttribute("aria-selected", String(selected));
          btn.classList.toggle("is-on", selected);
          btn.tabIndex = selected ? 0 : -1;
        }
        var badge = btn.querySelector(".dui-seg-count"), count = String(id === "active" ? rows.length : fillsCount);
        if (badge && badge.textContent !== count) badge.textContent = count;
      });
    }
    var tools = topSlot.querySelector(".tools");
    if (tools) {
      if (!cancelBtn) {
        var cancelTip = "撤销当前 IBKR 账户全部活动委托（跨筛选条件与标的全部撤销，含 TWS 手工挂单）";
        cancelBtn = document.createElement("button");
        cancelBtn.type = "button";
        cancelBtn.id = "books-global-cancel";
        cancelBtn.className = "pill pill-danger";
        cancelBtn.setAttribute("data-global-cancel", "1");
        cancelBtn.setAttribute("data-ai-exempt", "order-boundary");
        cancelBtn.title = cancelTip;
        cancelBtn.setAttribute("data-tip", cancelTip);
        cancelBtn.textContent = gT("order_lifecycle.global_cancel_all", "全账户撤单");
        if (tools.insertBefore && tools.firstChild) tools.insertBefore(cancelBtn, tools.firstChild);
        else tools.appendChild(cancelBtn);
      }
      cancelBtn.hidden = curMode !== "active";
    }
    return true;
  }

  function amendCellHtml(row) {
    var n = Number((row && row.amend_count) || 0);
    if (n <= 0) return "0";
    return '<button type="button" class="ord-amends ord-amends-btn num" data-order-history="1"'
      + ' data-perm-id="' + esc(row.perm_id || 0) + '"'
      + ' data-ib-order-id="' + esc(row.ib_order_id || 0) + '"'
      + ' data-draft-id="' + esc(row.draft_id || "") + '"'
      + ' data-symbol="' + esc(row.symbol || "") + '"'
      + ' title="查看改单与变更历史">改 ' + esc(n) + "</button>";
  }

  function ordersTabsHtml(rows, activeList, mode, archiveStatus, fillsCount, archiveSource, opts) {
    var curMode = mode === "archive" ? "archive" : (mode === "fills" ? "fills" : "active");
    var sel = Array.isArray(activeList) ? activeList : [];
    var split = !!(opts && opts.splitTopRow);
    var modeSwitch = split ? "" : ordersModeBarHtml(rows, curMode, fillsCount);
    if (curMode === "fills") {
      return modeSwitch
        + '<a class="pill" href="#returns?tab=fills">' + esc(gT("ledger_report.perf_report", "绩效报告")) + " →</a>";
    }

    if (curMode === "archive") {
      var arcSt = String(archiveStatus || "");
      var arcSrc = String(archiveSource || "");
      var arcPills = ARCHIVE_PILLS.map(function (pair) {
        var lbl = pair[0] ? gStatus(pair[0], pair[1]) : gT("order_lifecycle.all_archive", pair[1]);
        var ttl = pair[2] ? ' title="' + esc(pair[2]) + '"' : "";
        return '<button type="button" class="pill' + (arcSt === pair[0] ? " on" : "") + '" data-ord-arch-st="' + esc(pair[0]) + '"' + ttl + ">" + esc(lbl) + "</button>";
      }).join("");
      var srcHtml = split
        ? ('<select class="ord-src-sel" data-ord-arch-src-select="1" aria-label="来源筛选">'
            + ARCHIVE_SOURCE_PILLS.map(function (pair) {
                var lbl = pair[0] ? gSrc(pair[0], pair[1]) : gT("order_lifecycle.all_sources", pair[1]);
                return '<option value="' + esc(pair[0]) + '"' + (arcSrc === pair[0] ? " selected" : "") + ">" + esc(lbl) + "</option>";
              }).join("")
            + "</select>")
        : ARCHIVE_SOURCE_PILLS.map(function (pair) {
            var lbl = pair[0] ? gSrc(pair[0], pair[1]) : gT("order_lifecycle.all_sources", pair[1]);
            return '<button type="button" class="pill' + (arcSrc === pair[0] ? " on" : "") + '" data-ord-arch-src="' + esc(pair[0]) + '">' + esc(lbl) + "</button>";
          }).join("");
      var csvBtn = window.DeskUI ? window.DeskUI.button({
        label: "导出≤500条", attr: 'data-ord-arch-csv="1"', disabled: opts && opts.disableRange,
        tip: "按状态和来源导出最近最多500条，可能截断。请先清空关键词"
      }) : '<button type="button" class="pill" data-ord-arch-csv="1">导出≤500条</button>';
      return modeSwitch + arcPills + '<span class="pill-sep"></span>' + srcHtml + '<span class="pill-sep"></span>' + csvBtn;
    }

    var counts = countsByStatus(rows);
    var pills = STATUS_PILLS.filter(function (pair) {
      var k = pair[0];
      if (!split || k === "all") return true;
      return (counts[k] || 0) > 0 || sel.indexOf(k) >= 0;
    }).map(function (pair) {
      var k = pair[0];
      var on = k === "all" ? sel.length === 0 : sel.indexOf(k) >= 0;
      var cnt = counts[k] || 0;
      var lbl = k === "all" ? gT("order_lifecycle.all", pair[1]) : (k === "Partial" ? gT("order_lifecycle.partial", pair[1]) : gStatus(k, pair[1]));
      var ttl = pair[2] ? ' title="' + esc(pair[2]) + '"' : "";
      return '<button type="button" class="pill' + (on ? " on" : "") + '" data-ord-status="' + esc(k) + '" aria-pressed="' + on + '"' + ttl + ">"
        + esc(lbl) + ' <span class="pill-cnt num">' + esc(cnt) + "</span></button>";
    }).join("");

    var cancelTip = "撤销当前 IBKR 账户全部活动委托（跨筛选条件与标的全部撤销，含 TWS 手工挂单）";
    var globalBtn = split ? "" : (
      '<span class="pill-sep"></span>'
      + '<button type="button" class="pill pill-danger" id="books-global-cancel" data-global-cancel="1" data-ai-exempt="order-boundary" title="' + esc(cancelTip) + '" data-tip="' + esc(cancelTip) + '">' + esc(gT("order_lifecycle.global_cancel_all", "全账户撤单")) + "</button>"
    );
    return modeSwitch + pills + globalBtn;
  }

  function fillTimeHkt(e) {
    if (e.time_hkt) return e.time_hkt;
    var raw = String(e.time || e.exec_time || "").trim();
    if (!raw) return "";
    // 与 fills.hkt_text 一致，无时区的快照按 UTC 解释。
    var ms = Date.parse(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(raw) ? raw : raw + "Z");
    return isFinite(ms) ? new Date(ms + 8 * 3600000).toISOString().slice(0, 19).replace("T", " ") : "";
  }

  function fmtTimeShort(raw) {
    var s = String(raw || "").trim();
    if (!s) return "--";
    var idx = s.indexOf("T");
    if (idx >= 0) {
      return s.slice(5, idx) + " " + s.slice(idx + 1, idx + 9);
    }
    var m = s.match(/^(\d{4})(\d{2})(\d{2})\s+(\d{2}:\d{2}:\d{2})/);
    if (m) {
      return m[2] + "-" + m[3] + " " + m[4];
    }
    return s.slice(0, 19);
  }

  function loadFailedHtml(retryAttr) {
    if (window.DeskUI && window.DeskUI.errorBlock) return window.DeskUI.errorBlock({ message: "加载失败", retryAttr: retryAttr });
    return '<div class="ord-h-empty">加载失败 <button type="button" class="otqbtn" ' + retryAttr + ">重试</button></div>";
  }

  function renderTimelineBody(host, meta, body, failed) {
    if (!host) return;
    var rows = body && Array.isArray(body.timeline) ? body.timeline : [];
    var relLegs = body && Array.isArray(body.related_legs) ? body.related_legs : [];
    var header = '<div class="ord-h-head">'
      + '<div class="ord-h-ttl"><strong>' + esc(meta.symbol || body.symbol || "委托") + ' 变更追溯</strong>'
      + '<span class="num ord-h-ids">单号 ' + esc(meta.ib_order_id || body.ib_order_id || "--")
      + (meta.perm_id || body.perm_id ? " · permId " + esc(meta.perm_id || body.perm_id) : "") + "</span></div>"
      + '<div class="ord-h-acts">'
      + '<button type="button" class="otqbtn" data-ord-h-refresh="1">刷新</button>'
      + '<button type="button" class="otx" data-ord-h-close="1" aria-label="关闭">×</button>'
      + "</div></div>" + (failed ? loadFailedHtml('data-ord-h-refresh="1"') : "");

    var legsHtml = "";
    if (relLegs.length > 1) {
      legsHtml = '<div class="ord-h-legs">' + relLegs.map(function (lg) {
        var lbl = (lg.role_zh || lg.role || "子腿")
          + (lg.ib_order_id ? " #" + lg.ib_order_id : "")
          + (lg.limit_price != null ? " @" + lg.limit_price : "");
        return '<button type="button" class="pill' + (lg.is_current ? " on" : "") + '"'
          + ' data-ord-h-leg-oid="' + esc(lg.ib_order_id || 0) + '"'
          + ' data-ord-h-leg-pid="' + esc(lg.perm_id || 0) + '"'
          + ' data-ord-h-leg-did="' + esc(meta.draft_id || body.draft_id || "") + '">'
          + esc(lbl) + "</button>";
      }).join("") + "</div>";
    }

    if (!rows.length) {
      host.innerHTML = header + legsHtml + (failed ? "" : '<div class="ord-h-empty">暂无改单或状态流转记录</div>');
      return;
    }

    var items = rows.slice().reverse().map(function (ev) {
      var clsTag = (ev.event_type === "amended" || String(ev.source || "").indexOf("ai_") === 0) ? " is-amend"
        : (ev.source === "external_tws" ? " is-ext" : (ev.source === "execution" ? " is-fill" : ""));
      var valHtml = ev.new_value && !ev.event_type
        ? '<div class="ord-h-det">' + esc(ev.new_value) + "</div>"
        : "";
      return '<div class="ord-h-item' + clsTag + '">'
        + '<div class="ord-h-meta">'
        + '<span class="ord-h-time num">' + esc(fmtTimeShort(ev.at)) + "</span>"
        + '<span class="ord-h-src">' + esc(ev.source_zh || ev.source || "") + "</span>"
        + '<span class="ord-h-cat">' + esc(ev.category || "") + "</span>"
        + "</div>"
        + '<div class="ord-h-ev">' + esc(ev.event || "") + "</div>"
        + valHtml
        + (ev.detail ? '<div class="ord-h-det">' + esc(ev.detail) + "</div>" : "")
        + "</div>";
    }).join("");

    host.innerHTML = header + legsHtml + '<div class="ord-h-list">' + items + "</div>";
  }

  function ensureHistorySlot(side) {
    if (!side || !document.getElementById) return null;
    var slot = document.getElementById("books-history-slot");
    if (!slot) {
      slot = document.createElement("div");
      slot.id = "books-history-slot";
      slot.className = "books-hslot";
      slot.hidden = true;
      side.appendChild(slot);
    }
    return slot;
  }

  var historyReqSeq = 0;
  var historyOpen = false;
  var activeHistoryCtx = null;

  function openOrderHistoryDrawer(row, handlers) {
    if (!row) return;
    var side = document.getElementById("books-side");
    var dslot = document.getElementById("books-detail-slot");
    var split = document.getElementById("books-split");
    if (!side) return;
    var hslot = ensureHistorySlot(side);
    if (!hslot) return;
    if (handlers && handlers.closeOther) handlers.closeOther();
    historyOpen = true;
    if (dslot) dslot.hidden = true;
    hslot.hidden = false;
    side.hidden = false;
    side.classList.add("on");
    if (split) split.hidden = false;

    var meta = {
      perm_id: Number(row.perm_id || 0),
      ib_order_id: Number(row.ib_order_id || 0),
      draft_id: String(row.draft_id || ""),
      symbol: String(row.symbol || "").toUpperCase()
    };

    var shown = null;  // 这一单已经读到的记录：再读失败时留着
    function fetchTimeline(silent) {
      var reqId = ++historyReqSeq;
      if (!silent && !shown) {
        hslot.innerHTML = '<div class="ord-h-head"><div class="ord-h-ttl"><strong>' + esc(meta.symbol || "委托") + ' 变更追溯</strong></div><button type="button" class="otx" data-ord-h-close="1" aria-label="关闭">×</button></div><div class="ord-h-empty">加载历史记录中...</div>';
      }
      var q = "/api/orders/history?perm_id=" + encodeURIComponent(meta.perm_id)
        + "&ib_order_id=" + encodeURIComponent(meta.ib_order_id)
        + "&draft_id=" + encodeURIComponent(meta.draft_id)
        + "&symbol=" + encodeURIComponent(meta.symbol);
      fetch(q, { credentials: "same-origin" })
        .then(function (r) { return r && r.ok ? r.json() : null; })
        .then(function (body) {
          if (reqId !== historyReqSeq || !historyOpen || hslot.hidden) return;
          if (!body || !Array.isArray(body.timeline)) throw new Error("history");
          shown = body;
          renderTimelineBody(hslot, meta, body);
        })
        .catch(function () {
          if (reqId !== historyReqSeq || !historyOpen || hslot.hidden) return;
          renderTimelineBody(hslot, meta, shown || { timeline: [] }, true);
        });
    }

    activeHistoryCtx = { meta: meta, reloadSilent: function () { fetchTimeline(true); } };

    hslot.onclick = function (event) {
      if (event.target && event.target.closest && event.target.closest("[data-ord-h-close]")) {
        closeHistoryDrawer();
        return;
      }
      if (event.target && event.target.closest && event.target.closest("[data-ord-h-refresh]")) {
        fetchTimeline();
        return;
      }
      var legBtn = event.target && event.target.closest && event.target.closest("[data-ord-h-leg-oid]");
      if (legBtn) {
        meta.ib_order_id = Number(legBtn.getAttribute("data-ord-h-leg-oid") || 0);
        meta.perm_id = Number(legBtn.getAttribute("data-ord-h-leg-pid") || 0);
        var did = legBtn.getAttribute("data-ord-h-leg-did");
        if (did) meta.draft_id = did;
        shown = null;
        fetchTimeline();
      }
    };
    fetchTimeline();
  }

  function refreshHistoryIfOpen(ev) {
    if (!historyOpen || !activeHistoryCtx) return false;
    var hslot = typeof document !== "undefined" && document.getElementById ? document.getElementById("books-history-slot") : null;
    if (!hslot || hslot.hidden) return false;
    var evSym = ev && ev.symbol ? String(ev.symbol).trim().toUpperCase().replace(/ /g, ".") : "";
    var curSym = activeHistoryCtx.meta && activeHistoryCtx.meta.symbol ? String(activeHistoryCtx.meta.symbol).trim().toUpperCase().replace(/ /g, ".") : "";
    if (evSym && curSym && evSym !== curSym) return false;
    activeHistoryCtx.reloadSilent();
    return true;
  }

  function closeHistoryDrawer() {
    historyOpen = false;
    activeHistoryCtx = null;
    historyReqSeq += 1;
    var hslot = document.getElementById("books-history-slot");
    var side = document.getElementById("books-side");
    var dslot = document.getElementById("books-detail-slot");
    var split = document.getElementById("books-split");
    if (hslot) {
      hslot.hidden = true;
      hslot.innerHTML = "";
    }
    var otherVisible = dslot && !dslot.hidden;
    if (!otherVisible && side) {
      side.classList.remove("on");
      side.hidden = true;
      if (split) split.hidden = true;
    }
  }

  var modeSort = { archive: { key: "", dir: 0 }, fills: { key: "", dir: 0 } };
  var NUM_SORT_KEYS = { id: 1, qty: 1, limit: 1, amend: 1, updated: 1, time: 1, price: 1, proceeds: 1, commission: 1, rpnl: 1, order_id: 1 };

  function toggleModeSort(mode, key) {
    var st = modeSort[mode];
    if (!st || !key || key === "act") return;
    var first = NUM_SORT_KEYS[key] ? -1 : 1;
    if (st.key !== key) { st.key = key; st.dir = first; }
    else if (st.dir === first) { st.dir = -first; }
    else { st.key = ""; st.dir = 0; }
  }

  function sortArrow(mode, key) {
    var st = modeSort[mode] || {};
    if (st.key !== key || !st.dir) return "";
    return st.dir > 0 ? " ▲" : " ▼";
  }

  function sortAria(mode, key) {
    var st = modeSort[mode] || {};
    if (st.key !== key || !st.dir) return "none";
    return st.dir > 0 ? "ascending" : "descending";
  }

  function sortByMode(list, mode, st) {
    var getters = {};
    MODE_COLS[mode].forEach(function (c) { if (c.sort) getters[c.k] = c.sort; });
    var fn = st.key && st.dir && getters[st.key];
    if (!fn) return list;
    var dir = st.dir;
    return list.slice().sort(function (a, b) {
      var x = fn(a);
      var y = fn(b);
      var ex = x == null || x === "" || (typeof x === "number" && !isFinite(x));
      var ey = y == null || y === "" || (typeof y === "number" && !isFinite(y));
      if (ex && ey) return 0;
      if (ex) return 1;
      if (ey) return -1;
      if (typeof x === "string" || typeof y === "string") return String(x).localeCompare(String(y), "zh") * dir;
      return (x === y ? 0 : (x > y ? 1 : -1)) * dir;
    });
  }

  function formatOrderTifSession(row) {
    var raw = String((row && row.tif) || "").trim().toUpperCase();
    var fallbackMap = { DAY: "当日", GTC: "撤前有效", IOC: "即成即撤", GTD: "指定日期", OPG: "开盘竞价", ERL: "早盘", EPD: "早盘+当日" };
    var base = raw ? (gl() && typeof gl().tif === "function" ? gl().tif(raw) : (fallbackMap[raw] || raw)) : "";
    if (row && (row.include_early || row.includeEarly)) return base ? (base + " · 24/7") : "24/7";
    if (row && (row.outside_rth || row.outsideRth)) return base ? (base + " · 盘外") : "盘外";
    return base || "--";
  }

  function historyBtn(r, cls, label) {
    return '<button type="button" class="' + cls + '" data-order-history="1"'
      + ' data-perm-id="' + esc(r.perm_id || 0) + '" data-ib-order-id="' + esc(r.ib_order_id || 0) + '"'
      + ' data-draft-id="' + esc(r.draft_id || "") + '" data-symbol="' + esc(String(r.symbol || "").trim().toUpperCase()) + '">' + label + "</button>";
  }

  function num(v) { return v != null && v !== "" ? Number(v) : null; }
  function noSort(r) { return window.DeskTable ? window.DeskTable.rowNum(r.no) : null; }
  function rpnlCell(r) { return fmtTotalHtml(r.realized_pnl, true, true); }

  /* 历史归档和成交明细的列。sort 给排序用，html 给格子，tip 是格子的悬停提示 */
  var NO_COL = { k: "no", t: "编号", l: 1, w: 76, pin: 1, stk: 1, sort: noSort, html: function (r) { return esc(r.no || ""); } };
  var MODE_COLS = {
    archive: [
      NO_COL,
      { k: "id", t: "单号", w: 82, sort: function (r) { return Number(r.ib_order_id || r.perm_id || 0); }, html: function (r) { return esc(r.ib_order_id || r.perm_id || "--"); } },
      { k: "symbol", t: "代码", l: 1, w: 82, sort: function (r) { return String(r.symbol || "").toUpperCase(); }, html: function (r) { return esc(r.symbol || "--"); } },
      { k: "contract", t: "合约", l: 1, w: 150, sort: function (r) { return String(r.contract_label || ""); }, html: function (r) { return esc(r.contract_label || "--"); } },
      { k: "side", t: "方向", l: 1, w: 62, sort: function (r) { return String(r.side || ""); }, html: function (r) { return esc(r.side === "BUY" ? "买" : (r.side === "SELL" ? "卖" : (r.side || "--"))); } },
      { k: "qty", t: "数量", w: 76, sort: function (r) { return num(r.qty); }, html: function (r) { return esc(r.qty != null ? r.qty : "--"); } },
      { k: "limit", t: "价格", w: 84, sort: function (r) { return num(r.limit_price); }, html: function (r) { return esc(r.order_type === "MKT" ? "市价" : (r.limit_price != null ? Number(r.limit_price).toFixed(2) : "--")); } },
      { k: "tif", t: "有效期", l: 1, w: 136, sort: formatOrderTifSession, html: function (r) { return esc(formatOrderTifSession(r)); }, tip: function (r) { return r.tif; } },
      { k: "status", t: "终态", l: 1, w: 116, sort: function (r) { return String(r.status || ""); }, tip: function (r) { return String(r.status || "").trim(); }, html: function (r) {
        var raw = String(r.status || "").trim(), zh = raw ? gStatus(raw, raw) : "--";
        return esc(r.vanished ? (zh + " · " + gT("order_lifecycle.vanished", "已离开")) : zh);
      } },
      { k: "source", t: "来源", l: 1, w: 100, sort: function (r) { return String(r.source_zh || ""); }, html: function (r) { return esc(r.source_zh || "--"); }, tip: function (r) { return r.ai_note || r.source_zh; } },
      { k: "amend", t: "改单", w: 72, sort: function (r) { return Number(r.amend_count || 0); }, html: amendCellHtml },
      { k: "updated", t: "更新时间", w: 124, sort: function (r) { return String(r.updated_at || ""); }, html: function (r) { return esc(fmtTimeShort(r.updated_at)); } },
      { k: "act", t: "追溯", l: 1, w: 74, html: function (r) { return historyBtn(r, "b-btn", "追溯"); } }
    ],
    fills: [
      NO_COL,
      { k: "time", t: "时间(HKT)", w: 172, sort: fillTimeHkt, html: function (e) { return esc(fillTimeHkt(e) || "--"); }, csv: fillTimeHkt },
      { k: "symbol", t: "代码", l: 1, w: 82, sort: function (e) { return String(e.symbol || "").toUpperCase(); }, html: function (e) { return esc(String(e.symbol || "").toUpperCase() || "--"); }, csv: function (e) { return e.symbol || ""; } },
      { k: "side", t: "方向", l: 1, w: 62, sort: function (e) { return String(e.side_zh || e.side || ""); }, html: function (e) { return esc(e.side_zh || e.side || "--"); }, csv: function (e) { return e.side_zh || e.side || ""; } },
      { k: "qty", t: "数量", w: 76, sort: function (e) { return num(e.qty); }, html: function (e) { return esc(e.qty != null ? e.qty : "--"); }, csv: function (e) { return e.qty == null ? "" : String(e.qty); } },
      { k: "price", t: "成交均价", w: 92, sort: function (e) { return num(e.price); }, html: function (e) { return esc(fmtMoneyCell(e.price)); }, csv: function (e) { return e.price == null ? "" : String(e.price); } },
      { k: "proceeds", t: "成交额", w: 104, sort: function (e) { return num(e.proceeds); }, html: function (e) { return fmtTotalHtml(e.proceeds, false, false); } },
      { k: "commission", t: gT("ledger_report.commission", "佣金"), w: 76, sort: function (e) { return num(e.commission); }, html: function (e) { return esc(fmtMoneyCell(e.commission)); }, csv: function (e) { return e.commission == null ? "" : String(e.commission); } },
      { k: "rpnl", t: "已实现盈亏", w: 108, sort: function (e) { return num(e.realized_pnl); }, html: rpnlCell },
      { k: "exch", t: "交易所", l: 1, w: 88, sort: function (e) { return String(e.exchange || ""); }, html: function (e) { return esc(e.exchange || "--"); } },
      { k: "order_id", t: "单号", l: 1, w: 88, sort: function (e) { return Number(e.ib_order_id || e.perm_id || 0); }, csv: function (e) { return e.ib_order_id || e.perm_id || ""; }, html: function (e) {
        var txt = esc(e.order_id_zh || e.ib_order_id || "--");
        return e.ib_order_id || e.perm_id ? historyBtn(e, "link-btn num", txt) : txt;
      } },
      { k: "source", t: "来源", l: 1, w: 100, sort: function (e) { return String(e.source_zh || ""); }, html: function (e) { return esc(e.source_zh || "--"); } }
    ]
  };
  var MODE_SCHEMAS = {};
  ["archive", "fills"].forEach(function (mode) {
    MODE_SCHEMAS["order_" + mode] = {
      columns: MODE_COLS[mode].map(function (c) { return { k: c.k, t: c.t, l: c.l, stk: c.stk, pin: c.pin, w: c.w, group: "订单信息" }; }),
      presets: [{ id: "standard", label: "全部", columns: MODE_COLS[mode].map(function (c) { return c.k; }) }]
    };
  });

  function modeTable(mode) {
    var DT = window.DeskTable, id = "order_" + mode, st = DT ? DT.getState(id, MODE_SCHEMAS[id]) : null;
    return { DT: DT, st: st, cols: DT ? DT.visibleColumns(MODE_COLS[mode], st) : MODE_COLS[mode] };
  }

  function modeHeadHtml(mode, tableEl) {
    var t = modeTable(mode);
    if (t.DT) return t.DT.renderHeaderHtml(t.cols, t.st, modeSort[mode], { tableEl: tableEl });
    return "<tr>" + t.cols.map(function (c) {
      return '<th data-k="' + c.k + '" aria-sort="' + sortAria(mode, c.k) + '">' + esc(c.t) + sortArrow(mode, c.k) + "</th>";
    }).join("") + "</tr>";
  }

  function modeBodyHtml(mode, list, emptyText, isSelected, attrsOf) {
    var t = modeTable(mode);
    if (!list.length) return '<tr class="empty-row"><td colspan="' + t.cols.length + '" class="l muted">' + emptyText + "</td></tr>";
    return list.map(function (r, idx) {
      var left = 0;
      return "<tr " + (isSelected && isSelected(r) ? 'class="sel" ' : "") + attrsOf(r, idx) + ">" + t.cols.map(function (c) {
        var w = t.DT ? t.DT.colWidth(c, t.st) : c.w, tip = c.tip && c.tip(r);
        var style = "width:" + w + "px;min-width:" + w + "px" + (c.stk ? ";left:" + left + "px" : "");
        if (c.stk) left += w;
        return '<td data-k="' + c.k + '" class="' + (c.l ? "l" : "num") + (c.stk ? " stk s1" : "") + '" style="' + style + '"' + (tip ? ' title="' + esc(tip) + '"' : "") + ">" + c.html(r) + "</td>";
      }).join("") + "</tr>";
    }).join("");
  }

  function archiveHeadHtml(tableEl) { return modeHeadHtml("archive", tableEl); }

  function queryArchive(rows, q) {
    var query = String(q || "").trim().toUpperCase();
    var list = (Array.isArray(rows) ? rows : []).filter(function (r) {
      if (!query) return true;
      return ([r.no, r.symbol, r.contract_label, r.ib_order_id, r.status, r.source_zh, r.ai_note, r.tif].join(" ").toUpperCase().indexOf(query) >= 0);
    });
    return sortByMode(list, "archive", modeSort.archive);
  }

  function archiveBodyHtml(rows, q, failed, loading, onCount, isSelected) {
    var list = queryArchive(rows, q);
    if (onCount) onCount(list.length);
    if (loading) return '<tr><td colspan="' + modeTable("archive").cols.length + '">' + window.DeskUI.stateBlock({ kind: "loading" }) + "</td></tr>";
    var failRow = failed ? '<tr class="empty-row"><td colspan="' + modeTable("archive").cols.length + '">' + loadFailedHtml('data-ord-arch-retry="1"') + "</td></tr>" : "";
    if (failed && !list.length) return failRow;
    return failRow + modeBodyHtml("archive", list, "暂无符合条件的历史委托归档", isSelected, function (r, idx) {
      var sym = String(r.symbol || "").trim().toUpperCase();
      return 'data-symbol="' + esc(sym) + '" data-row-key="' + esc("ARC|" + (r.perm_id || "") + "|" + (r.ib_order_id || "") + "|" + (r.draft_id || "") + "|" + sym + "|" + idx) + '"';
    });
  }

  function fmtMoneyCell(v) {
    if (v == null || v === "" || !isFinite(Number(v))) return "--";
    return Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function fmtTotalHtml(v, signed, autoTone) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.fmtTruncMoneyHtml) {
      return window.DeskCore.fmtTruncMoneyHtml(v, { trunc: true, signed: !!signed, autoTone: !!autoTone, tipPrefix: "精确值 " });
    }
    return esc(fmtMoneyCell(v));
  }

  function fillsHeadHtml(tableEl) { return modeHeadHtml("fills", tableEl); }

  function queryFills(rows, q, sort) {
    var query = String(q || "").trim().toUpperCase();
    var list = (Array.isArray(rows) ? rows : []).filter(function (e) {
      if (!e) return false;
      if (!query) return true;
      return ([e.no, e.symbol, e.side_zh, e.side, e.ib_order_id, e.order_id_zh, e.exchange, e.source_zh].join(" ").toUpperCase().indexOf(query) >= 0);
    });
    return sortByMode(list, "fills", sort);
  }

  function fillsBodyHtml(rows, q, onCount, isSelected) {
    var list = queryFills(rows, q, modeSort.fills);
    if (onCount) onCount(list.length);
    return modeBodyHtml("fills", list, "暂无当日实时成交明细", isSelected, function (e, idx) {
      var sym = String(e.symbol || "").toUpperCase();
      return 'data-symbol="' + esc(sym) + '" data-exec="' + esc(e.exec_id || "") + '" data-row-key="' + esc("FILL|" + (e.exec_id || idx) + "|" + sym) + '"';
    });
  }

  function exportModeCsv(mode, opts) {
    var o = opts || {};
    var stamp = o.stamp || new Date().toISOString().slice(0, 10);
    if (mode === "fills") {
      var engine = o.engine;
      if (!engine || !engine.exportCsv) return;
      var fillRows = queryFills(o.executions, o.query, modeSort.fills);
      var fillCols = MODE_COLS.fills.filter(function (c) { return c.k === "no" || c.csv; }).map(function (c) {
        return { k: c.k, t: c.t, csv: c.csv || function (r) { return r.no || ""; } };
      });
      engine.exportCsv("hetian-fills-" + stamp + ".csv", fillCols, fillRows, null);
      return;
    }
    if (mode === "archive" && o.engine) {
      var cols = [
        ["no", "编号"], ["updated_at", "结束时间"], ["created_at", "创建/首次捕获时间"], ["symbol", "代码"],
        ["contract_label", "合约"], ["side", "方向"], ["order_type", "类型"], ["qty", "数量"], ["filled", "已成交"],
        ["limit_price", "限价"], ["stop_price", "触发价"], ["avg_fill_price", "均价"], ["status", "终态"],
        ["source_zh", "来源"], ["amend_count", "改单次数"], ["ib_order_id", "OrderId"], ["perm_id", "PermId"],
        ["draft_id", "草稿编号"], ["ai_note", "AI/操作说明"]
      ].map(function (pair) { return { k: pair[0], t: pair[1] }; });
      o.engine.exportCsv("orders-current-" + stamp + ".csv", cols, queryArchive(o.executions, o.query), null);
    }
  }

  function archiveUrl(status, source, csv) {
    return "/api/orders/archive" + (csv ? ".csv" : "") + "?status=" + encodeURIComponent(status || "")
      + "&source=" + encodeURIComponent(source || "") + (csv ? "&limit=500" : "");
  }

  function loadArchive(state, status, source, refresh) {
    var seq = ++state.seq, url = archiveUrl(status, source, false);
    state.loading = true;
    state.failed = false;
    if (state.url !== url) state.rows = [];
    refresh();
    fetch(url, { credentials: "same-origin" })
      .then(function (r) { return r && r.ok ? r.json() : null; })
      .then(function (body) {
        if (seq !== state.seq) return;
        if (!body || !Array.isArray(body.rows)) throw new Error("archive");
        state.loading = false;
        state.url = url;
        state.rows = body.rows;
        refresh();
      })
      .catch(function () {
        if (seq !== state.seq) return;
        state.loading = false;
        state.failed = true;
        refresh();
      });
  }

  function downloadArchive(status, source) {
    var link = document.createElement("a");
    link.href = archiveUrl(status, source, true);
    link.download = "orders-archive.csv";
    document.body.appendChild(link);
    link.click();
    link.remove();
  }

  function renderOverview(ctx) {
    return typeof window !== "undefined" && window.DeskBooksOverview ? window.DeskBooksOverview.renderOverview(ctx) : undefined;
  }

  function bindOrdersTopEvents(handlers) {
    if (typeof document === "undefined" || !document.getElementById || !handlers) return;
    var topSlot = document.getElementById("books-top-slot");
    topSlot = (topSlot && topSlot.closest && topSlot.closest(".titlebar")) || topSlot;
    if (topSlot && !topSlot._ordTopBound) {
      topSlot._ordTopBound = true;
      topSlot.addEventListener("click", function (ev) {
        if (!ev.target || !ev.target.closest) return;
        if (ev.target.closest("[data-global-cancel]")) { handlers.onGlobalCancel(); return; }
        var om = ev.target.closest("[data-ord-mode]");
        if (om) handlers.onMode(om.getAttribute("data-ord-mode"));
      });
    }
    var tabs = document.getElementById("books-tabs");
    if (tabs && !tabs._ordSrcSelBound) {
      tabs._ordSrcSelBound = true;
      tabs.addEventListener("change", function (ev) {
        var sel = ev.target && ev.target.closest ? ev.target.closest("[data-ord-arch-src-select]") : null;
        if (sel) handlers.onArchiveSource(sel.value || "");
      });
    }
  }

  function applyOptimisticMutationToOrders(rows, ev) {
    if (!Array.isArray(rows) || !ev || typeof ev !== "object") return { list: rows || [], changed: false };
    var op = String(ev.op || "");
    if (op === "global_cancel") return { list: [], changed: rows.length > 0 };
    var pDraft = String(ev.draftId || ev.draft_id || "");
    var pOid = Number(ev.orderId || ev.order_id || ev.ib_order_id || 0);
    var pPerm = Number(ev.permId || ev.perm_id || 0);
    var hasCid = ev.clientId != null && ev.clientId !== "";
    var matchEv = function (o) {
      if (!o) return false;
      if (pPerm > 0 && Number(o.perm_id || 0) > 0 && Number(o.perm_id || 0) === pPerm) return true;
      if (pDraft && String(o.draft_id || "") === pDraft && (!pOid || Number(o.ib_order_id || 0) === pOid)) return true;
      if (!pDraft && pOid !== 0 && Number(o.ib_order_id || 0) === pOid) {
        if (hasCid && o.client_id != null) return Number(o.client_id) === Number(ev.clientId);
        return Boolean(o.manual) === Boolean(ev.manual);
      }
      return false;
    };
    var matchAffected = function (o, aff) {
      if (!o) return false;
      var oid = Number(o.ib_order_id || 0);
      var sameOwner = pDraft ? (String(o.draft_id || "") === pDraft && !o.manual) : (hasCid && o.client_id != null ? Number(o.client_id) === Number(ev.clientId) : !o.manual);
      if (oid > 0 && aff[oid] && sameOwner) return true;
      return !!(pOid > 0 && Number(o.parent_id || 0) === pOid && sameOwner);
    };
    if (op === "amend") {
      var changed = false;
      var nextA = rows.map(function (o) {
        if (!matchEv(o)) return o;
        var next = Object.assign({}, o), delta = false;
        if (ev.limitPrice != null && isFinite(Number(ev.limitPrice)) && Number(ev.limitPrice) > 0) { if (Math.abs(Number(o.limit_price || 0) - Number(ev.limitPrice)) > 1e-6) delta = true; next.limit_price = Number(ev.limitPrice); }
        if (ev.stopPrice != null && isFinite(Number(ev.stopPrice)) && Number(ev.stopPrice) > 0) { if (Math.abs(Number(o.stop_price || 0) - Number(ev.stopPrice)) > 1e-6) delta = true; next.stop_price = Number(ev.stopPrice); }
        if (ev.qty != null && isFinite(Number(ev.qty)) && Number(ev.qty) > 0) { if (Math.abs(Number(o.qty || 0) - Number(ev.qty)) > 1e-6) delta = true; var f = Math.max(0, Number(o.filled || 0)); next.qty = Number(ev.qty); next.remaining = Math.max(0, Number(ev.qty) - f); }
        if (delta && ev.bumpAmendCount !== false) next.amend_count = Number(o.amend_count || 0) + 1;
        changed = true;
        return next;
      });
      return { list: nextA, changed: changed };
    }
    if (op === "cancel_pending") {
      var affP = {}, changedP = false;
      (Array.isArray(ev.affectedOrderIds) ? ev.affectedOrderIds : []).forEach(function (id) { var n = Number(id || 0); if (n > 0) affP[n] = true; });
      var nextP = rows.map(function (o) {
        if (!o || (!matchEv(o) && !matchAffected(o, affP))) return o;
        changedP = true;
        return Object.assign({}, o, { status: "PendingCancel" });
      });
      return { list: nextP, changed: changedP };
    }
    if (op === "cancel") {
      var aff = {};
      (Array.isArray(ev.affectedOrderIds) ? ev.affectedOrderIds : []).forEach(function (id) { var n = Number(id || 0); if (n > 0) aff[n] = true; });
      var nextC = rows.filter(function (o) {
        if (!o || matchEv(o) || matchAffected(o, aff)) return false;
        return true;
      });
      return { list: nextC, changed: nextC.length !== rows.length };
    }
    return { list: rows, changed: false };
  }

  window.DeskOrdersHelper = {
    loadStatusFilter: loadStatusFilter,
    saveStatusFilter: saveStatusFilter,
    filterOrderRows: filterOrderRows,
    countsByStatus: countsByStatus,
    ordersModeBarHtml: ordersModeBarHtml,
    syncOrdersTopRow: syncOrdersTopRow,
    amendCellHtml: amendCellHtml,
    bindOrdersTopEvents: bindOrdersTopEvents,
    ordersTabsHtml: ordersTabsHtml,
    fmtTimeShort: fmtTimeShort,
    openOrderHistoryDrawer: openOrderHistoryDrawer,
    closeHistoryDrawer: closeHistoryDrawer,
    refreshHistoryIfOpen: refreshHistoryIfOpen,
    applyOptimisticMutationToOrders: applyOptimisticMutationToOrders,
    toggleModeSort: toggleModeSort,
    setModeSort: function (mode, key, dir) { var st = modeSort[mode]; if (st && key !== "act") { st.key = dir ? String(key || "") : ""; st.dir = dir ? Number(dir) : 0; } },
    getModeSort: function (mode) { return modeSort[mode] ? Object.assign({}, modeSort[mode]) : { key: "", dir: 0 }; },
    exportModeCsv: exportModeCsv,
    loadArchive: loadArchive,
    downloadArchive: downloadArchive,
    MODE_SCHEMAS: MODE_SCHEMAS,
    archiveHeadHtml: archiveHeadHtml,
    archiveBodyHtml: archiveBodyHtml,
    formatOrderTifSession: formatOrderTifSession,
    fillsHeadHtml: fillsHeadHtml,
    fillsBodyHtml: fillsBodyHtml,
    renderOverview: renderOverview
  };
})();
