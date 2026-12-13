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
    bar.innerHTML = ordersModeBarHtml(rows, curMode, fillsCount);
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

    function fetchTimeline() {
      var reqId = ++historyReqSeq;
      hslot.innerHTML = '<div class="ord-h-head"><div class="ord-h-ttl"><strong>' + esc(meta.symbol || "委托") + ' 变更追溯</strong></div><button type="button" class="otx" data-ord-h-close="1" aria-label="关闭">×</button></div><div class="ord-h-empty">加载历史记录中...</div>';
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
          renderTimelineBody(hslot, meta, { timeline: [] });
        });
    }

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

  function closeHistoryDrawer() {
    historyOpen = false;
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
    if (row && (row.outside_rth || row.outsideRth)) return base ? (base + " · 盘外") : "盘外";
    return base || "--";
  }

  function archiveHeadHtml() {
    return "<tr>"
      + modeTh("archive", "id", "单号")
      + modeTh("archive", "symbol", "代码")
      + modeTh("archive", "contract", "合约")
      + modeTh("archive", "side", "方向")
      + modeTh("archive", "qty", "数量")
      + modeTh("archive", "limit", "价格")
      + modeTh("archive", "tif", "有效期")
      + modeTh("archive", "status", "终态")
      + modeTh("archive", "source", "来源")
      + modeTh("archive", "amend", "改单")
      + modeTh("archive", "updated", "更新时间")
      + modeTh("archive", "act", "追溯")
      + "</tr>";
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
    return "<tr>"
      + modeTh("fills", "time", "时间(HKT)")
      + modeTh("fills", "symbol", "代码")
      + modeTh("fills", "side", "方向")
      + modeTh("fills", "qty", "数量")
      + modeTh("fills", "price", "成交均价")
      + modeTh("fills", "proceeds", "成交额")
      + modeTh("fills", "commission", esc(gT("ledger_report.commission", "佣金")))
      + modeTh("fills", "rpnl", "已实现盈亏")
      + modeTh("fills", "exch", "交易所")
      + modeTh("fills", "order_id", "单号")
      + modeTh("fills", "source", "来源")
      + "</tr>";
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

  var ALLOC_COLORS = ["#2563eb", "#0891b2", "#7c3aed", "#d97706", "#059669", "#64748b", "#94a3b8"];

  function ovMoneyHtml(v, isSigned) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.fmtTruncMoneyHtml) {
      return window.DeskCore.fmtTruncMoneyHtml(v, { trunc: true, signed: !!isSigned, currency: "$", minusChar: "−", tipPrefix: "精确值 " });
    }
    if (v == null || v === "" || !isFinite(Number(v))) return "--";
    var clean = Math.round(Number(v) * 1e8) / 1e8;
    if (Math.abs(clean - Math.round(clean)) < 1e-6) clean = Math.round(clean);
    var absE = Math.abs(clean).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    var exact = clean < 0 ? "−$" + absE : (isSigned && clean > 0 ? "+$" + absE : "$" + absE);
    var t = clean < 0 ? Math.ceil(clean) : Math.floor(clean);
    var shown = t === 0 ? "$0" : (t < 0 ? "−$" : (isSigned && t > 0 ? "+$" : "$")) + Math.abs(t).toLocaleString("en-US");
    return Math.abs(clean - t) >= 1e-6 ? '<span class="trunc-num" data-tip="精确值 ' + esc(exact) + '">' + esc(shown) + "</span>" : esc(shown);
  }

  function ovFmtPct(v) {
    if (v == null || v === "" || !isFinite(Number(v))) return "--";
    var n = Number(v) * 100;
    return (n > 0 ? "+" : (n < 0 ? "−" : "")) + Math.abs(n).toFixed(2) + "%";
  }

  function ovCls(v) {
    if (v == null || v === "" || !isFinite(Number(v))) return "";
    var n = Number(v);
    if (Math.abs(n) < 1e-9) return "";
    return n > 0 ? "up" : "down";
  }

  function renderAllocBar(rows, nlv, cleanSymbolFn) {
    var nav = Number(nlv);
    if (!isFinite(nav) || nav <= 0) return "";
    var bySym = {};
    (rows || []).forEach(function (r) {
      if (!r || r.is_total) return;
      var mv = Math.abs(Number(r.market_value) || 0);
      if (mv <= 0) return;
      var sym = (cleanSymbolFn && cleanSymbolFn(r.symbol)) || r.symbol || "其他";
      bySym[sym] = (bySym[sym] || 0) + mv;
    });
    var items = Object.keys(bySym).map(function (sym) {
      return { label: sym, pct: (bySym[sym] / nav) * 100 };
    }).sort(function (a, b) { return b.pct - a.pct; });
    if (!items.length) return "";

    var top = items.slice(0, 5);
    var restPct = items.slice(5).reduce(function (acc, it) { return acc + it.pct; }, 0);
    if (restPct > 0.05) top.push({ label: "其他持仓", pct: restPct });
    var totalPosPct = top.reduce(function (acc, it) { return acc + it.pct; }, 0);
    if (totalPosPct < 99.5) top.push({ label: "现金/余量", pct: Math.max(0, 100 - totalPosPct), cash: true });
    var norm = top.reduce(function (acc, it) { return acc + it.pct; }, 0) || 100;

    var segs = top.map(function (it, idx) {
      var color = it.cash ? "var(--c-head-line)" : ALLOC_COLORS[idx % (ALLOC_COLORS.length - 1)];
      var w = (it.pct / norm) * 100;
      return '<span class="pos-alloc-seg" style="width:' + w.toFixed(2) + "%;background:" + color + '" data-tip="' + esc(it.label + " " + it.pct.toFixed(1) + "%") + '"></span>';
    }).join("");
    var legend = top.map(function (it, idx) {
      var color = it.cash ? "var(--c-head-line)" : ALLOC_COLORS[idx % (ALLOC_COLORS.length - 1)];
      return '<span class="pos-alloc-lg"><i style="background:' + color + '"></i>' + esc(it.label) + " " + it.pct.toFixed(1) + "%</span>";
    }).join("");
    return '<div class="pos-alloc"><div class="pos-alloc-bar">' + segs + '</div><div class="pos-alloc-leg num">' + legend + "</div></div>";
  }

  function renderOverview(ctx) {
    var box = ctx && ctx.box;
    if (!box) return;
    if (ctx.openId !== "positions") {
      box.hidden = true;
      return;
    }
    box.hidden = false;
    var p = ctx.pnl || {};
    var rawPos = ctx.rawPos || [];
    var hideLocked = ctx.hideLocked !== false;
    var isLocked = ctx.isLockedStock || function () { return false; };
    var cleanSym = ctx.cleanSymbol || function (s) { return String(s || ""); };
    var gT = ctx.gT || function (_k, fb) { return fb; };
    var lockedRows = hideLocked ? rawPos.filter(function (r) { return isLocked(r); }) : [];
    var allPos = rawPos.filter(function (r) { return r && !r.is_total && !(hideLocked && isLocked(r)); });
    var posCount = allPos.length;
    var lockedUnreal = lockedRows.reduce(function (acc, r) { return acc + (Number(r.unrealized_pnl) || 0); }, 0);
    var adjUnreal = (p.unrealized != null && isFinite(Number(p.unrealized))) ? (Number(p.unrealized) - lockedUnreal) : p.unrealized;
    var nav = ovMoneyHtml(p.net_liquidation, false);
    var daily = ovMoneyHtml(p.daily, true);
    var dpct = ovFmtPct(p.daily_pct);
    var dCls = ovCls(p.daily);
    var unreal = ovMoneyHtml(adjUnreal, true);
    var uCls = ovCls(adjUnreal);
    var countTip = lockedRows.length ? ' title="已隐藏未解禁：' + esc(lockedRows.map(function (r) { return cleanSym(r.symbol); }).join("、")) + '"' : "";
    var real = ovMoneyHtml(p.realized, true);
    var rCls = ovCls(p.realized);
    var liq = ovMoneyHtml(p.excess_liquidity, false);
    var initM = ovMoneyHtml(p.init_margin, false);
    var maintM = ovMoneyHtml(p.maint_margin, false);
    var cush = (p.cushion != null && isFinite(Number(p.cushion))) ? (Number(p.cushion) * 100).toFixed(0) + "%" : "--";
    var asof = p.account_asof ? "更新 " + esc(p.account_asof) : "";

    if (ctx.ovCollapsed) {
      box.classList.add("is-collapsed");
      box.innerHTML =
        '<div class="pos-ov-mini num">' +
          '<span class="pos-ov-mitem"><span class="pos-ov-k">净值</span><b>' + nav + "</b></span>" +
          '<span class="pos-ov-sep">·</span>' +
          '<span class="pos-ov-mitem" data-ov-k="daily"><span class="pos-ov-k">当日盈亏</span><b class="' + dCls + '">' + daily + " (" + esc(dpct) + ")</b></span>" +
          '<span class="pos-ov-sep">·</span>' +
          '<span class="pos-ov-mitem"><span class="pos-ov-k">未实现</span><b class="' + uCls + '">' + unreal + "</b></span>" +
          '<span class="pos-ov-sep">·</span>' +
          '<span class="pos-ov-mitem"><span class="pos-ov-k">已实现</span><b class="' + rCls + '">' + real + "</b></span>" +
          '<span class="pos-ov-sep">·</span>' +
          '<span class="pos-ov-mitem"><span class="pos-ov-k">' + esc(gT("account.excess_liquidity", "超额流动", true)) + "</span><b>" + liq + "</b></span>" +
          '<button type="button" class="pos-ov-tgl" data-pos-ov-toggle>展开 ▾</button>' +
        "</div>";
      return;
    }

    box.classList.remove("is-collapsed");
    box.innerHTML =
      '<div class="pos-ov-head">' +
        '<span class="pos-ov-ttl">组合概览</span>' +
        '<span class="pos-ov-hr">' +
          (asof ? '<span class="pos-ov-asof num">' + asof + "</span>" : "") +
          '<button type="button" class="pos-ov-tgl" data-pos-ov-toggle>收起 ▴</button>' +
        "</span>" +
      "</div>" +
      '<div class="pos-ov-grid num">' +
        '<div class="pos-ov-hero">' +
          '<div class="pos-ov-k">净值</div>' +
          '<div class="pos-ov-nav">' + nav + "</div>" +
          '<div class="pos-ov-day">当日盈亏 <b class="' + dCls + '">' + daily + " (" + esc(dpct) + ")</b></div>" +
        "</div>" +
        '<div class="pos-ov-metrics">' +
          '<div class="pos-ov-cell"><span class="pos-ov-k">未实现</span><b class="pos-ov-v ' + uCls + '">' + unreal + "</b></div>" +
          '<div class="pos-ov-cell"><span class="pos-ov-k">已实现</span><b class="pos-ov-v ' + rCls + '">' + real + "</b></div>" +
          '<div class="pos-ov-cell"><span class="pos-ov-k">' + esc(gT("account.excess_liquidity", "超额流动", true)) + '</span><b class="pos-ov-v">' + liq + "</b></div>" +
          '<div class="pos-ov-cell"><span class="pos-ov-k">初始 / 维持</span><b class="pos-ov-v">' + initM + ' <span class="pos-ov-dim">/ ' + maintM + "</span></b></div>" +
          '<div class="pos-ov-cell"><span class="pos-ov-k">' + esc(gT("account.cushion", "缓冲", true)) + '</span><b class="pos-ov-v">' + esc(cush) + "</b></div>" +
          '<div class="pos-ov-cell"><span class="pos-ov-k">持仓数</span><b class="pos-ov-v"' + countTip + ">" + posCount + " 仓</b></div>" +
        "</div>" +
      "</div>" +
      renderAllocBar(allPos, p.net_liquidation, cleanSym);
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
