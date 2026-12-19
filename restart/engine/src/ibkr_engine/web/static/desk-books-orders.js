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
    var activeCnt = Array.isArray(rows) ? rows.length : 0;
    var activeBadge = ' <span class="pill-cnt num">' + esc(activeCnt) + "</span>";
    var fillsBadge = typeof fillsCount === "number" ? ' <span class="pill-cnt num">' + esc(fillsCount) + "</span>" : "";
    return '<button type="button" class="ord-mode-btn' + (curMode === "active" ? " on" : "") + '" data-ord-mode="active">' + esc(gT("order_lifecycle.tab_active", "活动委托")) + activeBadge + "</button>"
      + '<button type="button" class="ord-mode-btn' + (curMode === "archive" ? " on" : "") + '" data-ord-mode="archive">' + esc(gT("order_lifecycle.tab_archive", "历史归档")) + "</button>"
      + '<button type="button" class="ord-mode-btn' + (curMode === "fills" ? " on" : "") + '" data-ord-mode="fills">' + esc(gT("order_lifecycle.tab_fills", "成交明细")) + fillsBadge + "</button>";
  }

  function syncOrdersTopRow(isOrders, rows, mode, fillsCount) {
    if (typeof document === "undefined" || !document.getElementById) return false;
    var topSlot = document.getElementById("books-top-slot");
    if (!topSlot || !topSlot.querySelector) return false;
    var bar = document.getElementById("orders-mode-bar");
    var cancelBtn = document.getElementById("books-global-cancel");
    var curMode = mode === "archive" ? "archive" : (mode === "fills" ? "fills" : "active");
    if (!isOrders) {
      if (bar) bar.hidden = true;
      if (cancelBtn) cancelBtn.hidden = true;
      return false;
    }
    if (!bar) {
      bar = document.createElement("div");
      bar.id = "orders-mode-bar";
      bar.className = "ord-mode-bar";
      bar.setAttribute("role", "tablist");
      var ttl = document.getElementById("books-title");
      if (ttl && ttl.insertAdjacentElement) ttl.insertAdjacentElement("afterend", bar);
      else topSlot.appendChild(bar);
    }
    bar.hidden = false;
    var nextBarHtml = ordersModeBarHtml(rows, curMode, fillsCount);
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.patchHtmlIfChanged) {
      if (window.DeskCore.bindTableInteraction) window.DeskCore.bindTableInteraction(bar);
      window.DeskCore.patchHtmlIfChanged(bar, nextBarHtml, { deferWhilePressed: true });
    } else if (bar.innerHTML !== nextBarHtml) {
      bar.innerHTML = nextBarHtml;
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
    var fillsBadge = typeof fillsCount === "number" ? ' <span class="pill-cnt num">' + esc(fillsCount) + "</span>" : "";
    var modeSwitch = split ? "" : (
      '<button type="button" class="pill' + (curMode === "active" ? " on" : "") + '" data-ord-mode="active">活动委托</button>'
      + '<button type="button" class="pill' + (curMode === "archive" ? " on" : "") + '" data-ord-mode="archive">历史归档</button>'
      + '<button type="button" class="pill' + (curMode === "fills" ? " on" : "") + '" data-ord-mode="fills">成交明细' + fillsBadge + "</button>"
      + '<span class="pill-sep"></span>'
    );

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
      var csvBtn = '<button type="button" class="pill" data-ord-arch-csv="1">导出 CSV</button>';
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
      return '<button type="button" class="pill' + (on ? " on" : "") + '" data-ord-status="' + esc(k) + '"' + ttl + ">"
        + esc(lbl) + ' <span class="pill-cnt num">' + esc(cnt) + "</span></button>";
    }).join("");

    var cancelTip = "撤销当前 IBKR 账户全部活动委托（跨筛选条件与标的全部撤销，含 TWS 手工挂单）";
    var globalBtn = split ? "" : (
      '<span class="pill-sep"></span>'
      + '<button type="button" class="pill pill-danger" id="books-global-cancel" data-global-cancel="1" data-ai-exempt="order-boundary" title="' + esc(cancelTip) + '" data-tip="' + esc(cancelTip) + '">' + esc(gT("order_lifecycle.global_cancel_all", "全账户撤单")) + "</button>"
    );
    return modeSwitch + pills + globalBtn;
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

  function renderTimelineBody(host, meta, body) {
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
      + "</div></div>";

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
      host.innerHTML = header + legsHtml + '<div class="ord-h-empty">暂无改单或状态流转记录</div>';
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

    function fetchTimeline(silent) {
      var reqId = ++historyReqSeq;
      if (!silent) {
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
          renderTimelineBody(hslot, meta, body || { timeline: [] });
        })
        .catch(function () {
          if (reqId !== historyReqSeq || !historyOpen || hslot.hidden) return;
          if (!silent) renderTimelineBody(hslot, meta, { timeline: [] });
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

  function sortByMode(list, mode, getters) {
    var st = modeSort[mode] || {};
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

  function modeTh(mode, key, label) {
    if (key === "act") return '<th data-k="act">' + label + "</th>";
    return '<th data-k="' + key + '" aria-sort="' + sortAria(mode, key) + '">' + label + sortArrow(mode, key) + "</th>";
  }

  function formatOrderTifSession(row) {
    var raw = String((row && row.tif) || "").trim().toUpperCase();
    var fallbackMap = { DAY: "当日", GTC: "撤前有效", IOC: "即成即撤", GTD: "指定日期", OPG: "开盘竞价", ERL: "早盘", EPD: "早盘+当日" };
    var base = raw ? (gl() && typeof gl().tif === "function" ? gl().tif(raw) : (fallbackMap[raw] || raw)) : "";
    if (row && (row.include_early || row.includeEarly)) return base ? (base + " · 24/7") : "24/7";
    if (row && (row.outside_rth || row.outsideRth)) return base ? (base + " · 盘外") : "盘外";
    return base || "--";
  }

  function archiveHeadHtml() {
    var cols = [["id", "单号"], ["symbol", "代码"], ["contract", "合约"], ["side", "方向"], ["qty", "数量"], ["limit", "价格"], ["tif", "有效期"], ["status", "终态"], ["source", "来源"], ["amend", "改单"], ["updated", "更新时间"], ["act", "追溯"]];
    return "<tr>" + cols.map(function (c) { return modeTh("archive", c[0], c[1]); }).join("") + "</tr>";
  }

  function archiveBodyHtml(rows, q) {
    var query = String(q || "").trim().toUpperCase();
    var list = (Array.isArray(rows) ? rows : []).filter(function (r) {
      if (!query) return true;
      return ([r.symbol, r.contract_label, r.ib_order_id, r.status, r.source_zh, r.ai_note, r.tif].join(" ").toUpperCase().indexOf(query) >= 0);
    });
    list = sortByMode(list, "archive", {
      id: function (r) { return Number(r.ib_order_id || r.perm_id || 0); },
      symbol: function (r) { return String(r.symbol || "").toUpperCase(); },
      contract: function (r) { return String(r.contract_label || ""); },
      side: function (r) { return String(r.side || ""); },
      qty: function (r) { return r.qty != null ? Number(r.qty) : null; },
      limit: function (r) { return r.limit_price != null ? Number(r.limit_price) : null; },
      tif: function (r) { return formatOrderTifSession(r); },
      status: function (r) { return String(r.status || ""); },
      source: function (r) { return String(r.source_zh || ""); },
      amend: function (r) { return Number(r.amend_count || 0); },
      updated: function (r) { return String(r.updated_at || ""); }
    });
    if (!list.length) {
      return '<tr class="empty-row"><td colspan="12" class="muted">暂无符合条件的历史委托归档</td></tr>';
    }
    return list.map(function (r, idx) {
      var sym = String(r.symbol || "").trim().toUpperCase();
      var rk = "ARC|" + (r.perm_id || "") + "|" + (r.ib_order_id || "") + "|" + (r.draft_id || "") + "|" + sym + "|" + idx;
      var sideZh = r.side === "BUY" ? "买" : (r.side === "SELL" ? "卖" : (r.side || "--"));
      var rawSt = String(r.status || "").trim();
      var stZh = rawSt ? gStatus(rawSt, rawSt) : "--";
      var stTxt = r.vanished ? (stZh + " · " + gT("order_lifecycle.vanished", "已离开")) : stZh;
      var stCell = '<td' + (rawSt ? ' title="' + esc(rawSt) + '"' : "") + ">" + esc(stTxt) + "</td>";
      var pxTxt = r.order_type === "MKT" ? "市价" : (r.limit_price != null ? Number(r.limit_price).toFixed(2) : "--");
      var tifTxt = formatOrderTifSession(r);
      var tifCell = '<td' + (r.tif ? ' title="' + esc(r.tif) + '"' : "") + ">" + esc(tifTxt) + "</td>";
      var srcCell = '<td title="' + esc(r.ai_note || r.source_zh || "") + '">' + esc(r.source_zh || "--") + "</td>";
      var btn = '<button type="button" class="b-btn" data-order-history="1"'
        + ' data-perm-id="' + esc(r.perm_id || 0) + '"'
        + ' data-ib-order-id="' + esc(r.ib_order_id || 0) + '"'
        + ' data-draft-id="' + esc(r.draft_id || "") + '"'
        + ' data-symbol="' + esc(sym) + '">追溯</button>';
      return '<tr data-symbol="' + esc(sym) + '" data-row-key="' + esc(rk) + '">'
        + '<td class="num">' + esc(r.ib_order_id || r.perm_id || "--") + "</td>"
        + "<td>" + esc(r.symbol || "--") + "</td>"
        + "<td>" + esc(r.contract_label || "--") + "</td>"
        + "<td>" + esc(sideZh) + "</td>"
        + '<td class="num">' + esc(r.qty != null ? r.qty : "--") + "</td>"
        + '<td class="num">' + esc(pxTxt) + "</td>"
        + tifCell
        + stCell
        + srcCell
        + '<td class="num">' + amendCellHtml(r) + "</td>"
        + '<td class="num">' + esc(fmtTimeShort(r.updated_at)) + "</td>"
        + "<td>" + btn + "</td>"
        + "</tr>";
    }).join("");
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

  function fillsHeadHtml() {
    var cols = [["time", "时间(HKT)"], ["symbol", "代码"], ["side", "方向"], ["qty", "数量"], ["price", "成交均价"], ["proceeds", "成交额"], ["commission", esc(gT("ledger_report.commission", "佣金"))], ["rpnl", "已实现盈亏"], ["exch", "交易所"], ["order_id", "单号"], ["source", "来源"]];
    return "<tr>" + cols.map(function (c) { return modeTh("fills", c[0], c[1]); }).join("") + "</tr>";
  }

  function fillsBodyHtml(rows, q) {
    var query = String(q || "").trim().toUpperCase();
    var list = (Array.isArray(rows) ? rows : []).filter(function (e) {
      if (!e) return false;
      if (!query) return true;
      return ([e.symbol, e.side_zh, e.side, e.ib_order_id, e.order_id_zh, e.exchange, e.source_zh].join(" ").toUpperCase().indexOf(query) >= 0);
    });
    list = sortByMode(list, "fills", {
      time: function (e) { return String(e.time_hkt || e.time || ""); },
      symbol: function (e) { return String(e.symbol || "").toUpperCase(); },
      side: function (e) { return String(e.side_zh || e.side || ""); },
      qty: function (e) { return e.qty != null ? Number(e.qty) : null; },
      price: function (e) { return e.price != null ? Number(e.price) : null; },
      proceeds: function (e) { return e.proceeds != null ? Number(e.proceeds) : null; },
      commission: function (e) { return e.commission != null ? Number(e.commission) : null; },
      rpnl: function (e) { return e.realized_pnl != null ? Number(e.realized_pnl) : null; },
      exch: function (e) { return String(e.exchange || ""); },
      order_id: function (e) { return Number(e.ib_order_id || e.perm_id || 0); },
      source: function (e) { return String(e.source_zh || ""); }
    });
    if (!list.length) {
      return '<tr class="empty-row"><td colspan="11" class="muted">暂无当日实时成交明细</td></tr>';
    }
    return list.map(function (e, idx) {
      var rp = e.realized_pnl;
      var rpCls = rp != null && isFinite(Number(rp)) && Number(rp) !== 0 ? (Number(rp) > 0 ? " up" : " down") : "";
      var sym = String(e.symbol || "").toUpperCase();
      var rk = "FILL|" + (e.exec_id || idx) + "|" + sym;
      var histBtn = (e.ib_order_id || e.perm_id)
        ? '<button type="button" class="link-btn num" data-order-history="1" data-perm-id="' + esc(e.perm_id || 0)
          + '" data-ib-order-id="' + esc(e.ib_order_id || 0) + '" data-symbol="' + esc(sym) + '">'
          + esc(e.order_id_zh || e.ib_order_id || "--") + "</button>"
        : esc(e.order_id_zh || e.ib_order_id || "--");
      return '<tr data-symbol="' + esc(sym) + '" data-exec="' + esc(e.exec_id || "") + '" data-row-key="' + esc(rk) + '">'
        + '<td class="num">' + esc(e.time_hkt || fmtTimeShort(e.time) || "--") + "</td>"
        + "<td>" + esc(sym || "--") + "</td>"
        + "<td>" + esc(e.side_zh || e.side || "--") + "</td>"
        + '<td class="num">' + esc(e.qty != null ? e.qty : "--") + "</td>"
        + '<td class="num">' + esc(fmtMoneyCell(e.price)) + "</td>"
        + '<td class="num">' + fmtTotalHtml(e.proceeds, false, false) + "</td>"
        + '<td class="num">' + esc(fmtMoneyCell(e.commission)) + "</td>"
        + '<td class="num">' + fmtTotalHtml(rp, true, true) + "</td>"
        + "<td>" + esc(e.exchange || "--") + "</td>"
        + "<td>" + histBtn + "</td>"
        + "<td>" + esc(e.source_zh || "--") + "</td>"
        + "</tr>";
    }).join("");
  }

  function exportModeCsv(mode, opts) {
    var o = opts || {};
    var stamp = o.stamp || new Date().toISOString().slice(0, 10);
    if (mode === "fills") {
      var engine = o.engine;
      if (!engine || !engine.exportCsv) return;
      var qf = String(o.query || "").trim().toUpperCase();
      var fillRows = (o.executions || []).filter(function (r) {
        return !qf || String(r.symbol || "").toUpperCase().indexOf(qf) >= 0 || String(r.contract_desc || "").toUpperCase().indexOf(qf) >= 0;
      });
      var fillCols = [
        { k: "time", t: "时间", csv: function (r) { return r.time || r.exec_time || ""; } },
        { k: "symbol", t: "代码", csv: function (r) { return r.symbol || ""; } },
        { k: "side", t: "方向", csv: function (r) { return r.side_zh || r.side || ""; } },
        { k: "qty", t: "数量", csv: function (r) { return r.qty == null ? "" : String(r.qty); } },
        { k: "price", t: "成交价", csv: function (r) { return r.price == null ? "" : String(r.price); } },
        { k: "commission", t: "佣金", csv: function (r) { return r.commission == null ? "" : String(r.commission); } },
        { k: "order_id", t: "单号", csv: function (r) { return r.ib_order_id || r.perm_id || ""; } }
      ];
      engine.exportCsv("hetian-fills-" + stamp + ".csv", fillCols, fillRows, null);
      return;
    }
    if (mode === "archive") {
      var dlUrl = "/api/orders/archive.csv?status=" + encodeURIComponent(o.archiveStatus || "")
        + "&source=" + encodeURIComponent(o.archiveSource || "")
        + "&symbol=" + encodeURIComponent(String(o.query || "").trim().toUpperCase())
        + "&limit=500";
      var link = document.createElement("a");
      link.href = dlUrl;
      link.download = "orders-archive.csv";
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
    }
  }

  function renderOverview(ctx) {
    return typeof window !== "undefined" && window.DeskBooksOverview ? window.DeskBooksOverview.renderOverview(ctx) : undefined;
  }

  function bindOrdersTopEvents(handlers) {
    if (typeof document === "undefined" || !document.getElementById || !handlers) return;
    var topSlot = document.getElementById("books-top-slot");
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
    archiveHeadHtml: archiveHeadHtml,
    archiveBodyHtml: archiveBodyHtml,
    formatOrderTifSession: formatOrderTifSession,
    fillsHeadHtml: fillsHeadHtml,
    fillsBodyHtml: fillsBodyHtml,
    renderOverview: renderOverview
  };
})();
