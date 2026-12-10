/* 极简双人分账报告与成交对账工作台（合作 / 我）：实时采集为主、Flex 对账单核验补齐、持仓独立列示、融资利息归我单列。 */
(function (root) {
  "use strict";

  var subData = null;
  var activeTab = "pnl"; // fills | pnl | positions | attr
  var traderFilter = ""; // "" -> follow backend default ("partner")
  var startDate = "";
  var endDate = "";
  var customDateOpen = false;
  var symbolFilter = "";
  var symTimer = null;
  var fillsQuick = "all"; // all | BOT | SLD | pending
  var selectedOrderKeys = {};
  var sortState = {
    pnl: { key: "trade_date", dir: "desc" },
    positions: { key: "unrealized_abs", dir: "desc" },
    attr: { key: "impact", dir: "desc" },
    fills: { key: "sort_ts", dir: "desc" }
  };
  var loading = false;
  var syncing = false;
  var flexSyncing = false;
  var configModal = null;
  var settleModal = null;
  var toastMsg = "";
  var toastTimer = null;

  function esc(v) {
    if (root && root.DeskCore) return root.DeskCore.esc(v);
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function num(v) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.num) {
      return window.DeskCore.num(v);
    }
    if (v == null || v === "") return null;
    var n = Number(v);
    return isFinite(n) ? n : null;
  }

  function fmtInt(v, signed) {
    var n = num(v);
    if (n === null) return "--";
    var clean = Math.round(n * 1e8) / 1e8;
    if (Math.abs(clean - Math.round(clean)) < 1e-6) clean = Math.round(clean);
    var t = clean < 0 ? Math.ceil(clean) : Math.floor(clean);
    if (t === 0) return "0";
    var abs = Math.abs(t).toLocaleString("en-US");
    if (t < 0) return "-" + abs;
    return signed ? "+" + abs : abs;
  }

  function fmtDec(v, signed) {
    var n = num(v);
    if (n === null) return "--";
    if (Math.abs(n) < 0.005) return "0.00";
    var abs = Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    if (n < 0) return "-" + abs;
    return signed ? "+" + abs : abs;
  }

  function fmtPx(v) {
    var n = num(v);
    return n === null ? "--" : n.toFixed(2);
  }

  function fmtPct(v, isRatio) {
    var n = num(v);
    if (n === null) return "--";
    var p = isRatio ? n * 100 : n;
    if (Math.abs(p) < 0.005) return "0.00%";
    return (p > 0 ? "+" : "") + p.toFixed(2) + "%";
  }

  function fmtQty(v) {
    var n = num(v);
    if (n === null) return "--";
    return Number.isInteger(n) ? String(n) : n.toFixed(4).replace(/\.?0+$/, "");
  }

  function pnlCls(v) {
    var n = num(v);
    if (n === null || Math.abs(n) < 0.005) return "";
    return n > 0 ? "lg-up" : "lg-down";
  }

  function intSpan(v, signed, cls, label, customTip) {
    var n = num(v);
    if (n === null) return "--";
    var clean = Math.round(n * 1e8) / 1e8;
    if (Math.abs(clean - Math.round(clean)) < 1e-6) clean = Math.round(clean);
    var t = clean < 0 ? Math.ceil(clean) : Math.floor(clean);
    var toneCls = (t === 0 && (cls === "lg-up" || cls === "lg-down")) ? "" : (cls || "");
    if (root && root.DeskCore && root.DeskCore.fmtTruncMoneyHtml) {
      var opts = {
        trunc: true,
        signed: !!signed,
        currency: "",
        cls: toneCls,
        tipPrefix: (label || "精确值") + " ",
      };
      if (customTip) { opts.tipText = customTip; opts.alwaysTip = true; }
      return root.DeskCore.fmtTruncMoneyHtml(v, opts);
    }
    var hasFrac = Math.abs(clean - t) >= 1e-6;
    var clsList = [toneCls, hasFrac ? "trunc-num" : ""].filter(Boolean).join(" ");
    var tip = customTip || (hasFrac ? ((label || "精确值") + " " + fmtDec(v, signed)) : "");
    var shown = fmtInt(v, signed);
    if (!clsList && !tip) return esc(shown);
    return "<span" + (clsList ? ' class="' + esc(clsList) + '"' : "") + (tip ? ' data-tip="' + esc(tip) + '"' : "") + ">" + esc(shown) + "</span>";
  }

  function traderNames() {
    var out = { partner: "合作", me: "我" };
    var cfg = subData && subData.config;
    if (cfg && Array.isArray(cfg.traders)) {
      cfg.traders.forEach(function (t) {
        if (t && t.id && t.name) out[t.id] = t.name;
      });
    }
    return out;
  }

  function activeTraderId() {
    return traderFilter || (subData && subData.active_trader) || "partner";
  }

  function showToast(text) {
    if (root && root.DeskCore && typeof root.DeskCore.toast === "function") {
      root.DeskCore.toast(text || "");
      return;
    }
    toastMsg = text || "";
    clearTimeout(toastTimer);
    paint();
    if (toastMsg) toastTimer = setTimeout(function () { toastMsg = ""; paint(); }, 2500);
  }

  function pushEsc(id, fn) {
    if (root && root.DeskCore && typeof root.DeskCore.pushEsc === "function") root.DeskCore.pushEsc(id, fn);
  }

  function popEsc(id) {
    if (root && root.DeskCore && typeof root.DeskCore.popEsc === "function") root.DeskCore.popEsc(id);
  }

  function sortRows(rows, tab, getters) {
    var st = sortState[tab] || { key: "", dir: "desc" };
    var fn = getters[st.key];
    if (!fn) return rows.slice();
    var mult = st.dir === "asc" ? 1 : -1;
    return rows.slice().sort(function (a, b) {
      var va = fn(a);
      var vb = fn(b);
      if (va == null && vb == null) return 0;
      if (va == null) return 1;
      if (vb == null) return -1;
      if (typeof va === "string" || typeof vb === "string") {
        return String(va).localeCompare(String(vb)) * mult;
      }
      return (va === vb ? 0 : (va > vb ? 1 : -1)) * mult;
    });
  }

  function sortTh(tab, key, label, isNum) {
    var st = sortState[tab] || {};
    var on = st.key === key;
    var arrow = on ? (st.dir === "asc" ? " ↑" : " ↓") : "";
    var cls = (isNum ? "num " : "") + "sb-th-sort" + (on ? " is-sorted" : "");
    return '<th class="' + cls + '" data-sb-sort="' + tab + ":" + key + '">' + esc(label) + arrow + "</th>";
  }

  function computeWeekStart(isoDate) {
    if (!isoDate || isoDate.length < 10) return "";
    var parts = isoDate.slice(0, 10).split("-");
    var d = new Date(Date.UTC(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2])));
    if (isNaN(d.getTime())) return "";
    var wd = d.getUTCDay();
    var diff = wd === 0 ? 6 : (wd - 1);
    d.setUTCDate(d.getUTCDate() - diff);
    return d.toISOString().slice(0, 10);
  }

  function renderTopPanel() {
    var names = traderNames();
    var cur = activeTraderId();
    var cards = (subData && subData.cards) || {};
    var p = cards.partner || {};
    var m = cards.me || {};
    var a = cards.all || {};
    var acct = (subData && subData.account) || {};
    var miVal = num(subData && subData.margin_interest && subData.margin_interest.net_usd) || 0;
    var rec = (subData && subData.reconcile) || {};
    var fm = (subData && subData.flex_meta) || {};
    var curCard = cur === "me" ? m : (cur === "all" ? a : p);
    var covShort = fm.coverage_to ? fm.coverage_to.slice(5) : "";
    var recHtml = rec.has_gap
      ? '<span class="sb-rec-warn">差额 ' + intSpan(rec.gap_usd, true, "", "当日券商已实现与本地记录差额") + '</span> <button type="button" class="dui-link" data-sb-sync-all>' + ((syncing || flexSyncing) ? "同步中..." : "同步") + "</button>"
      : '<span class="sb-rec-ok" title="实时采集与券商当日盈亏已核平' + (fm.coverage_to ? " · Flex对账单至 " + esc(fm.coverage_to) : "") + '">对账平' + (covShort ? " · 单至" + esc(covShort) : "") + "</span>";
    var allMainTip = "精确合计 " + fmtDec(a.net_pnl_usd, true) + " · 含融资利息净额 " + fmtDec((num(a.net_pnl_usd) || 0) + miVal, true);
    var curTip = cur === "me"
      ? ("精确交易盈亏 " + fmtDec(m.net_pnl_usd, true) + " · 融资利息 " + fmtDec(miVal, true))
      : (cur === "all" ? allMainTip : "精确盈亏 " + fmtDec(p.net_pnl_usd, true));
    var badgeTxt = (curCard.trade_count || 0) + (curCard.win_rate_pct != null ? " · " + curCard.win_rate_pct.toFixed(0) + "%" : "");

    var extraStat = cur === "partner"
      ? '<span class="dui-stat"><span class="dui-stat-lbl">待结</span><b class="dui-stat-val">' + intSpan(p.unsettled_usd, true, pnlCls(p.unsettled_usd), "精确待结") + "</b></span>" +
        '<span class="dui-stat"><span class="dui-stat-lbl">合计</span><b class="dui-stat-val">' + intSpan(a.net_pnl_usd, true, pnlCls(a.net_pnl_usd), "精确合计", allMainTip) + "</b></span>"
      : (cur === "me"
        ? '<span class="dui-stat"><span class="dui-stat-lbl">融资</span><b class="dui-stat-val">' + intSpan(miVal, true, pnlCls(miVal), "精确融资利息") + "</b></span>" +
          '<span class="dui-stat"><span class="dui-stat-lbl">合计</span><b class="dui-stat-val">' + intSpan(a.net_pnl_usd, true, pnlCls(a.net_pnl_usd), "精确合计", allMainTip) + "</b></span>"
        : '<span class="dui-stat"><span class="dui-stat-lbl">净值</span><b class="dui-stat-val">' + intSpan(acct.net_liquidation_usd, false, "", "精确净值") + "</b></span>" +
          '<span class="dui-stat"><span class="dui-stat-lbl">融资</span><b class="dui-stat-val">' + intSpan(miVal, true, pnlCls(miVal), "精确融资利息") + "</b></span>");

    var row1 =
      '<div class="dui-seg">' +
        '<button type="button" class="' + (cur === "partner" ? "is-on" : "") + '" data-sb-trader="partner">' + esc(names.partner) + "</button>" +
        '<button type="button" class="' + (cur === "me" ? "is-on" : "") + '" data-sb-trader="me">' + esc(names.me) + "</button>" +
        '<button type="button" class="' + (cur === "all" ? "is-on" : "") + '" data-sb-trader="all">全部</button></div>' +
      '<div class="dui-stats">' +
        '<span class="dui-stat"><span class="dui-stat-lbl">' + (cur === "all" ? "合计" : "已实现") + '</span><b class="dui-stat-val">' + intSpan(curCard.net_pnl_usd, true, pnlCls(curCard.net_pnl_usd), "精确盈亏", curTip) + '</b><span class="dui-stat-badge">' + esc(badgeTxt) + "</span></span>" +
        '<span class="dui-stat"><span class="dui-stat-lbl">浮盈</span><b class="dui-stat-val">' + intSpan(curCard.unrealized_pnl_usd, true, pnlCls(curCard.unrealized_pnl_usd), "精确浮盈") + "</b></span>" +
        extraStat + '<span class="dui-stat num">' + recHtml + "</span></div>" +
      '<div class="dui-spacer"><button type="button" class="dui-btn" data-sb-settle="partner">记结算</button><button type="button" class="dui-btn" data-sb-settle="me">结算记录</button><button type="button" class="dui-btn" data-sb-config>设置</button></div>';

    var sd = startDate || (subData && subData.start_date) || "";
    var ed = endDate || (subData && subData.end_date) || "";
    var coopStart = (subData && subData.config && subData.config.coop_start_date) || "2026-11-27";
    var cutoff = (subData && subData.cutoff_date) || ed;
    var earliest = (subData && subData.earliest_date) || "";
    var monthStart = cutoff ? cutoff.slice(0, 8) + "01" : "";
    var weekStart = computeWeekStart(cutoff);
    var openCount = (subData && subData.open_summary && subData.open_summary.view_count != null)
      ? subData.open_summary.view_count
      : (((subData && subData.open_lots) || []).length);

    var preset = "";
    if (!customDateOpen) {
      if (sd === coopStart && ed === cutoff) preset = "coop";
      else if (sd === cutoff && ed === cutoff) preset = "latest";
      else if (weekStart && sd === weekStart && ed === cutoff) preset = "week";
      else if (monthStart && sd === monthStart && ed === cutoff) preset = "month";
      else if (earliest && sd === earliest && ed === cutoff) preset = "all";
    }

    var csvPath = activeTab === "fills"
      ? "/api/reports/fills.csv"
      : (activeTab === "positions" ? "/api/reports/positions.csv" : "/api/reports/subbook.csv");
    var csvQs = ["start=" + encodeURIComponent(sd), "end=" + encodeURIComponent(ed), "trader=" + encodeURIComponent(cur)];
    if (symbolFilter) csvQs.push("symbol=" + encodeURIComponent(symbolFilter));
    var csvUrl = csvPath + "?" + csvQs.join("&");

    var showCustom = customDateOpen || (!preset && !!sd);
    var dateControls = activeTab === "positions"
      ? ""
      : '<div class="dui-seg">' +
          '<button type="button" class="' + (preset === "coop" ? "is-on" : "") + '" data-sb-preset="coop">合作以来</button>' +
          '<button type="button" class="' + (preset === "latest" ? "is-on" : "") + '" data-sb-preset="latest">最新日</button>' +
          '<button type="button" class="' + (preset === "week" ? "is-on" : "") + '" data-sb-preset="week">本周</button>' +
          '<button type="button" class="' + (preset === "month" ? "is-on" : "") + '" data-sb-preset="month">本月</button>' +
          '<button type="button" class="' + (preset === "all" ? "is-on" : "") + '" data-sb-preset="all">全部</button>' +
          '<button type="button" class="' + (showCustom ? "is-on" : "") + '" data-sb-preset="custom">自定义</button>' +
        "</div>" +
        (showCustom
          ? '<span class="dui-range-inline"><input type="date" class="dui-inp dui-inp-date" data-sb-date="start" value="' + esc(sd) + '" title="起始美东交易日"><span class="dui-muted">~</span><input type="date" class="dui-inp dui-inp-date" data-sb-date="end" value="' + esc(ed) + '" title="结束美东交易日"></span>'
          : "");

    var subInline = "";
    if (activeTab === "best_time" && root.LedgerTimeView) {
      var btV = root.LedgerTimeView.getView ? root.LedgerTimeView.getView() : "best_time";
      var btB = root.LedgerTimeView.getBasis ? root.LedgerTimeView.getBasis() : "entry";
      subInline =
        '<div class="dui-seg">' +
          '<button type="button" class="' + (btV === "best_time" ? "is-on" : "") + '" data-lt-view="best_time">时段</button>' +
          '<button type="button" class="' + (btV === "pnl_rows" ? "is-on" : "") + '" data-lt-view="pnl_rows">明细</button>' +
          '<button type="button" class="' + (btV === "by_symbol" ? "is-on" : "") + '" data-lt-view="by_symbol">按股</button>' +
        "</div>" +
        '<div class="dui-seg">' +
          '<button type="button" class="' + (btB === "entry" ? "is-on" : "") + '" data-lt-basis="entry">入场</button>' +
          '<button type="button" class="' + (btB === "exit" ? "is-on" : "") + '" data-lt-basis="exit">出场</button>' +
        "</div>";
    } else if (activeTab === "fills") {
      subInline =
        '<div class="dui-seg">' +
          '<button type="button" class="' + (fillsQuick === "all" ? "is-on" : "") + '" data-sb-fquick="all">全部</button>' +
          '<button type="button" class="' + (fillsQuick === "BOT" ? "is-on" : "") + '" data-sb-fquick="BOT">买入</button>' +
          '<button type="button" class="' + (fillsQuick === "SLD" ? "is-on" : "") + '" data-sb-fquick="SLD">卖出</button>' +
          '<button type="button" class="' + (fillsQuick === "pending" ? "is-on" : "") + '" data-sb-fquick="pending">待核</button>' +
        "</div>";
    }

    var symChip = symbolFilter
      ? '<button type="button" class="dui-chip" data-sb-clear-sym title="清除股票筛选">' + esc(symbolFilter.toUpperCase()) + " ×</button>"
      : "";

    var row2 =
      '<div class="dui-seg" role="tablist">' +
        '<button type="button" class="' + (activeTab === "pnl" ? "is-on" : "") + '" data-lg-tab="pnl">盈亏明细</button>' +
        '<button type="button" class="' + (activeTab === "positions" ? "is-on" : "") + '" data-lg-tab="positions">当前持仓' + (openCount > 0 ? " " + openCount : "") + "</button>" +
        '<button type="button" class="' + (activeTab === "attr" ? "is-on" : "") + '" data-lg-tab="attr">按股票汇总</button>' +
        '<button type="button" class="' + (activeTab === "fills" ? "is-on" : "") + '" data-lg-tab="fills">成交记录</button>' +
        '<button type="button" class="' + (activeTab === "best_time" ? "is-on" : "") + '" data-lg-tab="best_time">最佳时间</button>' +
        '<button type="button" class="' + (activeTab === "nav" ? "is-on" : "") + '" data-lg-tab="nav">净值曲线</button>' +
        '<button type="button" class="' + (activeTab === "daily" ? "is-on" : "") + '" data-lg-tab="daily">每日日报</button>' +
      "</div>" +
      dateControls +
      '<input type="search" class="dui-inp dui-inp-sym" data-sb-sym placeholder="代码" value="' + esc(symbolFilter) + '">' +
      symChip +
      subInline +
      '<div class="dui-spacer">' +
        '<button type="button" class="dui-btn" data-sb-sync title="从 IB Gateway 全量回放实时成交">' + (syncing ? "同步中..." : "同步实时") + "</button>" +
        '<button type="button" class="dui-btn" data-sb-sync-flex title="拉取 IBKR Flex 对账单校验并补齐漏单">' + (flexSyncing ? "对账中..." : "同步对账单") + "</button>" +
        '<a class="dui-btn" href="' + csvUrl + '" download>导出 CSV</a>' +
      "</div>";

    if (root.DeskUI && typeof root.DeskUI.topPanel === "function") {
      return root.DeskUI.topPanel([row1, row2]);
    }
    return '<div class="dui-top"><div class="dui-top-row">' + row1 + '</div><div class="dui-top-row">' + row2 + "</div></div>";
  }

  function renderSourceBadge(fl) {
    var sk = fl.source_kind || (fl.reconciled ? "verified" : "live_pending");
    if (sk === "verified") {
      return '<span class="sb-src is-ok" title="实时采集，已与 Flex 对账单核验一致">已对账</span>';
    }
    if (sk === "flex_backfill") {
      return '<span class="sb-src is-flex" title="网关离线期间漏单，已由 Flex 对账单补齐">Flex补齐</span>';
    }
    return '<span class="sb-src is-pend" title="实时采集，待 Flex 对账单核验">' + esc(fl.source_zh || "实时·待核") + "</span>";
  }

  function visibleFills() {
    var all = (subData && subData.fills) || [];
    var filtered = all.filter(function (f) {
      if (fillsQuick === "BOT") return f.side === "BOT";
      if (fillsQuick === "SLD") return f.side === "SLD";
      if (fillsQuick === "pending") return !f.reconciled;
      return true;
    });
    return sortRows(filtered, "fills", {
      sort_ts: function (x) { return (x.trade_date || "") + "|" + (x.sort_ts || ""); },
      trade_date: function (x) { return (x.trade_date || "") + "|" + (x.sort_ts || ""); },
      qty: function (x) { return num(x.qty) || 0; },
      amount_usd: function (x) { return Math.abs(num(x.amount_usd) || 0); },
      broker_rpnl_usd: function (x) { return num(x.broker_rpnl_usd); }
    });
  }

  function renderFillsTab() {
    var rawFills = (subData && subData.fills) || [];
    var fills = visibleFills();
    var names = traderNames();
    var selKeys = fills.filter(function (f) { return !!selectedOrderKeys[f.order_key]; });
    var allChecked = fills.length > 0 && selKeys.length === fills.length;
    var batchHtml = selKeys.length > 0
      ? '<span class="sb-batch-bar">已选 <b>' + selKeys.length + '</b> 单：' +
          '<button type="button" class="dui-btn" data-sb-batch="partner">划归「' + esc(names.partner) + '」</button>' +
          '<button type="button" class="dui-btn" data-sb-batch="me">划归「' + esc(names.me) + '」</button>' +
          '<button type="button" class="dui-link" data-sb-batch-clear>取消</button></span>'
      : "";
    var subBar = selKeys.length > 0 ? '<div class="sb-subbar">' + batchHtml + "</div>" : "";

    var bodyRows = fills.length
      ? fills.map(function (fl) {
          var otherTid = fl.trader_id === "partner" ? "me" : "partner";
          var commVal = -(Math.abs(num(fl.comm_usd) || 0));
          var sideCls = fl.side === "BOT" ? "lg-up" : "lg-down";
          var rpnlHtml = fl.broker_rpnl_usd == null || Math.abs(fl.broker_rpnl_usd) < 0.005 ? '<span class="lg-hdim">--</span>' : intSpan(fl.broker_rpnl_usd, true, pnlCls(fl.broker_rpnl_usd), "精确值");
          var checked = selectedOrderKeys[fl.order_key] ? " checked" : "";
          return '<tr class="sb-rtrow">' +
            '<td class="sb-td-chk"><input type="checkbox" data-sb-chk="' + esc(fl.order_key) + '"' + checked + "></td>" +
            '<td class="num">' + esc(fl.trade_date) + "</td>" +
            '<td class="num lg-hdim">' + esc(fl.time_hkt || "--") + "</td>" +
            '<td><button type="button" class="sb-symlink" data-sb-pick-sym="' + esc(fl.symbol) + '"><b>' + esc(fl.symbol) + "</b></button>" + (fl.name_zh ? ' <span class="lg-hdim">' + esc(fl.name_zh) + "</span>" : "") + "</td>" +
            '<td class="' + sideCls + '"><b>' + esc(fl.side_zh) + "</b></td>" +
            '<td class="num">' + esc(fmtQty(fl.qty)) + (fl.fill_count > 1 ? ' <span class="lg-hdim">(' + fl.fill_count + "笔)</span>" : "") + "</td>" +
            '<td class="num">' + esc(fmtPx(fl.avg_price)) + "</td>" +
            '<td class="num">' + intSpan(fl.amount_usd, true, "", "精确值") + "</td>" +
            '<td class="num lg-hdim">' + esc(fmtDec(commVal, true)) + "</td>" +
            '<td class="num">' + rpnlHtml + "</td>" +
            "<td>" + renderSourceBadge(fl) + "</td>" +
            '<td><button type="button" class="sb-pill ' + (fl.trader_id === "partner" ? "is-partner" : "is-me") + '" data-sb-switch-fill="' + esc(fl.order_key) + '" data-sb-target="' + otherTid + '" title="点击切换给「' + esc(names[otherTid]) + '」">' + esc(fl.trader_name) + " ⇄</button></td>" +
          "</tr>";
        }).join("")
      : '<tr><td colspan="12" class="lg-hdim" style="text-align:center;padding:20px 0;">当前筛选条件下暂无成交记录</td></tr>';

    return subBar +
      '<div class="lg-tablewrap"><table class="lg-tbl">' +
        '<thead><tr>' +
          '<th class="sb-td-chk"><input type="checkbox" data-sb-chk-all' + (allChecked ? " checked" : "") + ' title="全选当前列表"></th>' +
          sortTh("fills", "trade_date", "交易日", false) +
          '<th>时间(香港)</th><th>股票</th><th>方向</th>' +
          sortTh("fills", "qty", "数量", true) +
          '<th class="num">成交价</th>' +
          sortTh("fills", "amount_usd", "成交额", true) +
          '<th class="num">佣金</th>' +
          sortTh("fills", "broker_rpnl_usd", "券商盈亏", true) +
          '<th>对账</th><th>归属</th>' +
        "</tr></thead>" +
        "<tbody>" + bodyRows + "</tbody>" +
      "</table></div>";
  }

  function renderDetailTab() {
    var rawRts = (subData && subData.round_trips) || [];
    var rts = sortRows(rawRts, "pnl", {
      trade_date: function (x) { return (x.trade_date || "") + "|" + (x.sort_ts || ""); },
      qty: function (x) { return num(x.qty) || 0; },
      ret_pct: function (x) { return num(x.ret_pct); },
      net_pnl_usd: function (x) { return num(x.net_pnl_usd) || 0; }
    });
    var names = traderNames();
    var subBar = "";

    var bodyRows = rts.length
      ? rts.map(function (rt) {
          var otherTid = rt.trader_id === "partner" ? "me" : "partner";
          var commVal = -(Math.abs(num(rt.comm_usd) || 0));
          var isShort = rt.direction === "short";
          var dirHtml = '<span class="sb-dir ' + (isShort ? "is-short" : "is-long") + '">' + esc(rt.direction_zh || (isShort ? "空" : "多")) + "</span>";
          var retTxt = rt.ret_pct == null ? "--" : fmtPct(rt.ret_pct, true);
          var retCls = rt.ret_pct == null ? "lg-hdim" : pnlCls(rt.ret_pct);
          return '<tr class="sb-rtrow">' +
            '<td class="num">' + esc(rt.trade_date) + "</td>" +
            '<td><button type="button" class="sb-symlink" data-sb-jump-fills="' + esc(rt.symbol) + '" title="点击查看该股成交记录"><b>' + esc(rt.symbol) + "</b></button>" + (rt.name_zh ? ' <span class="lg-hdim">' + esc(rt.name_zh) + "</span>" : "") + "</td>" +
            "<td>" + dirHtml + "</td>" +
            '<td class="num">' + esc(fmtPx(rt.open_avg_price)) + " → " + esc(fmtPx(rt.close_avg_price)) + "</td>" +
            '<td class="num">' + esc(fmtQty(rt.qty)) + "</td>" +
            '<td class="num lg-hdim">' + esc(fmtDec(commVal, true)) + "</td>" +
            '<td class="num ' + retCls + '">' + esc(retTxt) + "</td>" +
            '<td class="num"><b>' + intSpan(rt.net_pnl_usd, true, pnlCls(rt.net_pnl_usd), "精确值") + "</b></td>" +
            '<td><button type="button" class="sb-pill ' + (rt.trader_id === "partner" ? "is-partner" : "is-me") + '" data-sb-switch-rt="' + esc(rt.round_trip_id) + '" data-sb-target="' + otherTid + '" title="点击切换给「' + esc(names[otherTid]) + '」">' + esc(rt.trader_name) + " ⇄</button></td>" +
          "</tr>";
        }).join("")
      : '<tr><td colspan="9" class="lg-hdim" style="text-align:center;padding:20px 0;">当前筛选区间暂无平仓记录</td></tr>';

    return subBar + '<div class="lg-tablewrap"><table class="lg-tbl">' +
      "<thead><tr>" +
        sortTh("pnl", "trade_date", "日期", false) +
        "<th>股票</th><th>方向</th>" +
        '<th class="num">开仓均价 → 平仓均价</th>' +
        sortTh("pnl", "qty", "数量", true) +
        '<th class="num">佣金</th>' +
        sortTh("pnl", "ret_pct", "收益率", true) +
        sortTh("pnl", "net_pnl_usd", "盈亏", true) +
        "<th>归属</th>" +
      "</tr></thead>" +
      "<tbody>" + bodyRows + "</tbody>" +
    "</table></div>";
  }

  function renderPositionsTab() {
    var rawLots = (subData && subData.open_lots) || [];
    var lots = sortRows(rawLots, "positions", {
      unrealized_abs: function (x) { return Math.abs(num(x.unrealized_pnl_usd) || 0); },
      unrealized_pnl_usd: function (x) { return num(x.unrealized_pnl_usd) || 0; },
      unrealized_pct: function (x) { return num(x.unrealized_pct); },
      market_value_usd: function (x) { return Math.abs(num(x.market_value_usd) || 0); },
      qty: function (x) { return num(x.qty) || 0; }
    });
    var names = traderNames();
    var totMv = 0;
    var totUnreal = 0;
    rawLots.forEach(function (l) {
      totMv += num(l.market_value_usd) || 0;
      totUnreal += num(l.unrealized_pnl_usd) || 0;
    });

    var subBar = '<div class="sb-subbar num">' +
      '<span class="lg-hdim">共 ' + rawLots.length + " 只持仓 · 净市值 " + intSpan(totMv, false, "", "精确值") + "</span>" +
      '<span style="margin-left:auto">浮动盈亏合计 <b>' + intSpan(totUnreal, true, pnlCls(totUnreal), "精确值") + "</b></span>" +
    "</div>";

    var bodyRows = lots.length
      ? lots.map(function (lot, idx) {
          var otherTid = lot.trader_id === "partner" ? "me" : "partner";
          var isShort = lot.direction === "short";
          var dirHtml = '<span class="sb-dir ' + (isShort ? "is-short" : "is-long") + '">' + esc(lot.direction_zh || (isShort ? "空" : "多")) + "</span>";
          var upctTxt = lot.unrealized_pct == null ? "--" : fmtPct(lot.unrealized_pct, false);
          var upctCls = lot.unrealized_pct == null ? "lg-hdim" : pnlCls(lot.unrealized_pct);
          var lotKey = lot.lot_key || (lot.symbol + "|" + idx);
          var openInfo = lot.trade_date ? lot.trade_date : (lot.source_zh || "持仓");
          return '<tr class="sb-rtrow">' +
            '<td><button type="button" class="sb-symlink" data-sb-jump-fills="' + esc(lot.symbol) + '" title="点击查看该股成交记录"><b>' + esc(lot.symbol) + "</b></button>" + (lot.name_zh ? ' <span class="lg-hdim">' + esc(lot.name_zh) + "</span>" : "") + "</td>" +
            "<td>" + dirHtml + "</td>" +
            '<td class="num">' + esc(fmtQty(lot.qty)) + "</td>" +
            '<td class="num">' + esc(fmtPx(lot.cost_price)) + "</td>" +
            '<td class="num">' + esc(fmtPx(lot.market_price)) + "</td>" +
            '<td class="num">' + intSpan(lot.market_value_usd, false, "", "精确值") + "</td>" +
            '<td class="num"><b>' + intSpan(lot.unrealized_pnl_usd, true, pnlCls(lot.unrealized_pnl_usd), "精确值") + "</b></td>" +
            '<td class="num ' + upctCls + '">' + esc(upctTxt) + "</td>" +
            '<td class="num lg-hdim">' + esc(openInfo) + "</td>" +
            '<td><button type="button" class="sb-pill ' + (lot.trader_id === "partner" ? "is-partner" : "is-me") + '" data-sb-switch-lot="' + esc(lotKey) + '" data-sb-target="' + otherTid + '" title="点击切换给「' + esc(names[otherTid]) + '」">' + esc(lot.trader_name) + " ⇄</button></td>" +
          "</tr>";
        }).join("")
      : '<tr><td colspan="10" class="lg-hdim" style="text-align:center;padding:20px 0;">当前筛选下暂无未平仓持仓</td></tr>';

    var footHtml = lots.length > 1
      ? '<tfoot><tr class="sb-tfoot">' +
          '<td colspan="5"><b>合计</b></td>' +
          '<td class="num"><b>' + intSpan(totMv, false, "", "精确值") + "</b></td>" +
          '<td class="num"><b>' + intSpan(totUnreal, true, pnlCls(totUnreal), "精确值") + "</b></td>" +
          '<td colspan="3"></td>' +
        "</tr></tfoot>"
      : "";

    return subBar + '<div class="lg-tablewrap"><table class="lg-tbl">' +
      "<thead><tr>" +
        "<th>股票</th><th>方向</th>" +
        sortTh("positions", "qty", "数量", true) +
        '<th class="num">成本价</th><th class="num">现价</th>' +
        sortTh("positions", "market_value_usd", "市值", true) +
        sortTh("positions", "unrealized_pnl_usd", "浮盈浮亏", true) +
        sortTh("positions", "unrealized_pct", "浮盈%", true) +
        "<th>开仓/来源</th><th>归属</th>" +
      "</tr></thead>" +
      "<tbody>" + bodyRows + "</tbody>" +
      footHtml +
    "</table></div>";
  }

  var LEDGER_ATTR_SCHEMA = {
    columns: [
      { k: "symbol", t: "股票", group: "核心归因", l: 1, pin: 1, w: 140 },
      { k: "partner_pnl_usd", t: "合作方盈亏", group: "核心归因", w: 112 },
      { k: "me_pnl_usd", t: "我的盈亏", group: "核心归因", w: 112 },
      { k: "net_pnl_usd", t: "已实现合计", group: "核心归因", w: 118 },
      { k: "unrealized_pnl_usd", t: "当前浮盈", group: "核心归因", w: 112 },
      { k: "borrow_fee_usd", t: "借券费", group: "持仓与成本", w: 96 },
      { k: "open_qty", t: "当前持仓", group: "持仓与成本", w: 96 },
      { k: "trade_count", t: "笔数", group: "持仓与成本", w: 72 },
      { k: "default_trader", t: "默认归属", group: "持仓与成本", l: 1, w: 110 }
    ],
    presets: [
      { id: "standard", label: "标准全列", columns: ["symbol", "partner_pnl_usd", "me_pnl_usd", "net_pnl_usd", "unrealized_pnl_usd", "borrow_fee_usd", "open_qty", "trade_count", "default_trader"] },
      { id: "compact", label: "窄屏精简", columns: ["symbol", "net_pnl_usd", "unrealized_pnl_usd", "default_trader"] }
    ]
  };
  var ledgerAttrRegistered = false;
  function ensureAttrTableRegistered() {
    if (ledgerAttrRegistered || !root.DeskTable || !root.DeskTable.register) return;
    ledgerAttrRegistered = true;
    root.DeskTable.register("ledger_attr", LEDGER_ATTR_SCHEMA);
    if (root.DeskTable.subscribe) {
      root.DeskTable.subscribe("ledger_attr", function () { if (activeTab === "attr") paint(); });
    }
  }

  function attrColumns(names) {
    return [
      { k: "symbol", t: "股票", l: 1, pin: 1, sortKey: "", csv: function (r) { return r.symbol || ""; },
        html: function (r) { return '<button type="button" class="sb-symlink" data-sb-pick-sym="' + esc(r.symbol) + '" title="点击筛选该股票"><b>' + esc(r.symbol) + "</b></button>" + (r.name_zh ? ' <span class="lg-hdim">' + esc(r.name_zh) + "</span>" : ""); },
        foot: function (s) { return "<b>合计 (" + s.count + "只)</b>"; } },
      { k: "partner_pnl_usd", t: names.partner, sortKey: "partner_pnl_usd", csv: function (r) { return num(r.partner_pnl_usd) || 0; },
        cls: function () { return "num"; },
        html: function (r) { return intSpan(r.partner_pnl_usd, true, pnlCls(r.partner_pnl_usd), "精确值"); },
        footCls: function () { return "num"; }, foot: function (s) { return "<b>" + intSpan(s.sumP, true, pnlCls(s.sumP), "精确值") + "</b>"; } },
      { k: "me_pnl_usd", t: names.me, sortKey: "me_pnl_usd", csv: function (r) { return num(r.me_pnl_usd) || 0; },
        cls: function () { return "num"; },
        html: function (r) { return intSpan(r.me_pnl_usd, true, pnlCls(r.me_pnl_usd), "精确值"); },
        footCls: function () { return "num"; }, foot: function (s) { return "<b>" + intSpan(s.sumM, true, pnlCls(s.sumM), "精确值") + "</b>"; } },
      { k: "net_pnl_usd", t: "已实现合计", sortKey: "net_pnl_usd", csv: function (r) { return num(r.net_pnl_usd) || 0; },
        cls: function () { return "num"; },
        html: function (r) { return "<b>" + intSpan(r.net_pnl_usd, true, pnlCls(r.net_pnl_usd), "精确值") + "</b>"; },
        footCls: function () { return "num"; }, foot: function (s) { return "<b>" + intSpan(s.sumAll, true, pnlCls(s.sumAll), "精确值") + "</b>"; } },
      { k: "unrealized_pnl_usd", t: "当前浮盈", sortKey: "unrealized_pnl_usd", csv: function (r) { return num(r.unrealized_pnl_usd) || 0; },
        cls: function (r) { var uVal = num(r.unrealized_pnl_usd) || 0; return "num " + (Math.abs(uVal) < 0.005 ? "lg-hdim" : ""); },
        html: function (r) { var uVal = num(r.unrealized_pnl_usd) || 0; return Math.abs(uVal) < 0.005 ? "--" : intSpan(uVal, true, pnlCls(uVal), "精确值"); },
        footCls: function () { return "num"; }, foot: function (s) { return "<b>" + intSpan(s.sumUnreal, true, pnlCls(s.sumUnreal), "精确值") + "</b>"; } },
      { k: "borrow_fee_usd", t: "借券费", sortKey: "", csv: function (r) { return num(r.borrow_fee_usd) || 0; },
        cls: function (r) { return "num " + pnlCls(r.borrow_fee_usd); },
        html: function (r) { return esc(fmtDec(r.borrow_fee_usd, true)); },
        footCls: function (s) { return "num " + pnlCls(s.sumBorrow); }, foot: function (s) { return "<b>" + esc(fmtDec(s.sumBorrow, true)) + "</b>"; } },
      { k: "open_qty", t: "当前持仓", sortKey: "", csv: function (r) { return num(r.open_qty) || 0; },
        cls: function () { return "num"; },
        html: function (r) { var oQty = num(r.open_qty) || 0; return Math.abs(oQty) < 0.0001 ? "--" : esc(fmtQty(oQty)); },
        foot: function () { return ""; } },
      { k: "trade_count", t: "笔数", sortKey: "trade_count", csv: function (r) { return r.trade_count || 0; },
        cls: function () { return "num"; },
        html: function (r) { return String(r.trade_count || 0); },
        footCls: function () { return "num"; }, foot: function (s) { return "<b>" + s.sumCnt + "</b>"; } },
      { k: "default_trader", t: "默认归属", l: 1, sortKey: "", csv: function (r) { return r.default_trader || "跟随默认"; },
        html: function (r) {
          var defv = r.default_trader || "";
          return '<select data-sb-sym-def="' + esc(r.symbol) + '">' +
            '<option value=""' + (!defv ? " selected" : "") + ">跟随默认</option>" +
            '<option value="partner"' + (defv === "partner" ? " selected" : "") + ">" + esc(names.partner) + "</option>" +
            '<option value="me"' + (defv === "me" ? " selected" : "") + ">" + esc(names.me) + "</option>" +
          "</select>";
        },
        foot: function () { return ""; } }
    ];
  }

  function renderAttrTab() {
    ensureAttrTableRegistered();
    var rawRows = (subData && subData.by_symbol) || [];
    var names = traderNames();
    if (!rawRows.length) return '<div class="lg-empty">当前区间暂无记录</div>';
    var rows = sortRows(rawRows, "attr", {
      impact: function (x) { return Math.abs(num(x.net_pnl_usd) || 0) + Math.abs(num(x.unrealized_pnl_usd) || 0); },
      partner_pnl_usd: function (x) { return num(x.partner_pnl_usd) || 0; },
      me_pnl_usd: function (x) { return num(x.me_pnl_usd) || 0; },
      net_pnl_usd: function (x) { return num(x.net_pnl_usd) || 0; },
      unrealized_pnl_usd: function (x) { return num(x.unrealized_pnl_usd) || 0; },
      trade_count: function (x) { return num(x.trade_count) || 0; }
    });

    var sums = { count: rawRows.length, sumP: 0, sumM: 0, sumAll: 0, sumUnreal: 0, sumBorrow: 0, sumCnt: 0 };
    rawRows.forEach(function (r) {
      sums.sumP += num(r.partner_pnl_usd) || 0;
      sums.sumM += num(r.me_pnl_usd) || 0;
      sums.sumAll += num(r.net_pnl_usd) || 0;
      sums.sumUnreal += num(r.unrealized_pnl_usd) || 0;
      sums.sumBorrow += num(r.borrow_fee_usd) || 0;
      sums.sumCnt += r.trade_count || 0;
    });

    var allCols = attrColumns(names);
    var attrSt = root.DeskTable ? root.DeskTable.getState("ledger_attr", LEDGER_ATTR_SCHEMA) : { widths: {} };
    var visCols = root.DeskTable
      ? root.DeskTable.visibleColumns(allCols, attrSt)
      : allCols;
    var toolsBar = root.DeskTable
      ? '<div class="lg-attr-bar"><span class="lg-hdim">共 ' + rawRows.length + ' 只标的</span>' +
          '<button type="button" class="btn" data-lg-attr-cols="1" data-dt-cols-btn style="margin-left:auto">列设置</button>' +
          '<button type="button" class="btn" data-lg-attr-csv="1">导出 CSV</button></div>'
      : "";
    var headCells = visCols.map(function (c) {
      var w = attrSt && attrSt.widths && attrSt.widths[c.k];
      var sty = w ? ' style="width:' + w + 'px;min-width:' + w + 'px"' : "";
      var rz = '<span class="rz" data-rz="' + esc(c.k) + '"></span>';
      if (c.sortKey) {
        var st = sortState.attr || {};
        var on = st.key === c.sortKey;
        var arrow = on ? (st.dir === "asc" ? " ↑" : " ↓") : "";
        return '<th data-k="' + esc(c.k) + '" class="num sb-th-sort' + (on ? " is-sorted" : "") + '" data-sb-sort="attr:' + esc(c.sortKey) + '"' + sty + ">" + esc(c.t) + arrow + rz + "</th>";
      }
      return '<th data-k="' + esc(c.k) + '"' + (c.l ? "" : ' class="num"') + sty + ">" + esc(c.t) + rz + "</th>";
    }).join("");
    var bodyRows = rows.map(function (r) {
      return '<tr data-symbol="' + esc(r.symbol || "") + '">' + visCols.map(function (c) {
        var tdCls = typeof c.cls === "function" ? c.cls(r) : "";
        return '<td data-k="' + esc(c.k) + '"' + (tdCls ? ' class="' + tdCls + '"' : "") + ">" + c.html(r) + "</td>";
      }).join("") + "</tr>";
    }).join("");
    var footCells = visCols.map(function (c) {
      var fCls = typeof c.footCls === "function" ? c.footCls(sums) : "";
      return "<td" + (fCls ? ' class="' + fCls + '"' : "") + ">" + (typeof c.foot === "function" ? c.foot(sums) : "") + "</td>";
    }).join("");

    return toolsBar + '<div class="lg-tablewrap"><table class="lg-tbl" id="lg-attr-tbl">' +
      "<thead><tr>" + headCells + "</tr></thead><tbody>" + bodyRows +
      '</tbody><tfoot><tr class="sb-tfoot">' + footCells + "</tr></tfoot></table></div>";
  }

  function renderModals() {
    var html = "";
    if (configModal) {
      var c = configModal;
      html += '<div class="lg-modal-mask" data-sb-modal-bg><div class="lg-modal">' +
        '<div class="lg-mh"><b>分账与对账单设置</b><button type="button" class="lg-wclose" data-sb-close-modal>×</button></div>' +
        '<div class="sb-form-grid">' +
          '<label>合作方名称</label><input type="text" data-cfg-k="partner_name" value="' + esc(c.partner_name) + '">' +
          '<label>我的名称</label><input type="text" data-cfg-k="me_name" value="' + esc(c.me_name) + '">' +
          '<label>合作起始日</label><input type="date" data-cfg-k="coop_start_date" value="' + esc(c.coop_start_date) + '">' +
          '<label>新单默认归属</label><select data-cfg-k="default_trader">' +
            '<option value="partner"' + (c.default_trader === "partner" ? " selected" : "") + ">" + esc(c.partner_name) + "</option>" +
            '<option value="me"' + (c.default_trader === "me" ? " selected" : "") + ">" + esc(c.me_name) + "</option>" +
          "</select>" +
          '<label>打开默认显示</label><select data-cfg-k="default_view_trader">' +
            '<option value="partner"' + (c.default_view_trader === "partner" ? " selected" : "") + ">" + esc(c.partner_name) + "</option>" +
            '<option value="me"' + (c.default_view_trader === "me" ? " selected" : "") + ">" + esc(c.me_name) + "</option>" +
            '<option value="all"' + (c.default_view_trader === "all" ? " selected" : "") + ">全部</option>" +
          "</select>" +
          '<label>日结对账单 ID</label><input type="text" inputmode="numeric" data-cfg-k="flex_query_id" value="' + esc(c.flex_query_id || "") + '" placeholder="Activity Flex Query ID">' +
          '<label>当日确认单 ID</label><input type="text" inputmode="numeric" data-cfg-k="trade_confirm_query_id" value="' + esc(c.trade_confirm_query_id || "") + '" placeholder="Trade Confirm Query ID (T+0补漏)">' +
        "</div>" +
        '<div class="lg-mf"><button type="button" class="lg-linkbtn" data-sb-close-modal>取消</button><button type="button" class="lg-wbtn" data-sb-cfg-save>保存</button></div>' +
      "</div></div>";
    }
    if (settleModal) {
      var names = traderNames();
      var sm = settleModal;
      var cardObj = (subData && subData.cards && subData.cards[sm.trader_id]) || {};
      var unsetVal = num(cardObj.unsettled_usd);
      var rec = (subData && subData.reconcile) || {};
      var list = ((subData && subData.settlements) || []).filter(function (s) { return s.trader_id === sm.trader_id; });
      var gapWarn = rec.has_gap
        ? '<div class="sb-modal-warn num">当前存在未核平差额 ' + esc(fmtDec(rec.gap_usd, true)) + "，建议待对账单补齐后再结算</div>"
        : "";
      html += '<div class="lg-modal-mask" data-sb-modal-bg><div class="lg-modal">' +
        '<div class="lg-mh"><b>' + esc(names[sm.trader_id]) + ' · 结算记录</b><button type="button" class="lg-wclose" data-sb-close-modal>×</button></div>' +
        gapWarn +
        '<div class="sb-form-grid">' +
          '<label>日期</label><input type="date" data-st-k="settle_date" value="' + esc(sm.settle_date) + '">' +
          '<label>金额</label><div style="display:flex;gap:6px"><input type="number" step="0.01" data-st-k="amount_usd" value="' + esc(sm.amount_usd) + '" placeholder="正数=已分出，负数=补亏">' +
            (unsetVal !== null && Math.abs(unsetVal) >= 0.01 ? '<button type="button" class="lg-wbtn" data-sb-fill-unset="' + esc(unsetVal.toFixed(2)) + '" style="white-space:nowrap">填入待结</button>' : "") +
          "</div>" +
          '<label>备注</label><input type="text" data-st-k="note" value="' + esc(sm.note) + '">' +
        "</div>" +
        '<div class="lg-mf"><button type="button" class="lg-wbtn" data-sb-st-add>记录一笔</button></div>' +
        '<div class="sb-settle-list">' +
          (list.length
            ? list.map(function (it) {
                return '<div class="sb-settle-row num"><span>' + esc(it.settle_date) + (it.note ? " · " + esc(it.note) : "") + "</span>" +
                  '<span><b class="' + pnlCls(it.amount_usd) + '">' + esc(fmtDec(it.amount_usd, true)) + '</b> <button type="button" class="lg-linkbtn" data-sb-st-del="' + it.id + '">删</button></span></div>';
              }).join("")
            : '<div class="lg-hdim">暂无结算记录</div>') +
        "</div>" +
      "</div></div>";
    }
    return html;
  }

  function paint() {
    var host = document.getElementById("ledger-root");
    if (!host) return;
    var keepSymFocus = false;
    var selStart = null;
    var selEnd = null;
    if (document.activeElement && document.activeElement.hasAttribute && document.activeElement.hasAttribute("data-sb-sym")) {
      keepSymFocus = true;
      try { selStart = document.activeElement.selectionStart; selEnd = document.activeElement.selectionEnd; } catch (e) {}
    }

    var body = "";
    var hist = document.getElementById("history-panel");
    if (hist) hist.hidden = activeTab !== "nav";
    if (activeTab === "nav") body = "";
    else if (activeTab === "daily") body = (root.DeskSystemHub && root.DeskSystemHub.renderDailyReportsTab) ? root.DeskSystemHub.renderDailyReportsTab(paint) : '<div class="lg-empty">暂无日报</div>';
    else if (activeTab === "fills") body = renderFillsTab();
    else if (activeTab === "best_time") {
      body = (root.LedgerTimeView && root.LedgerTimeView.renderHtml)
        ? root.LedgerTimeView.renderHtml(paint, {
            embedded: true,
            trader: activeTraderId(),
            start: startDate || (subData && subData.start_date) || "",
            end: endDate || (subData && subData.end_date) || "",
            symbol: symbolFilter
          })
        : '<div class="lg-empty">暂无数据</div>';
    }
    else if (activeTab === "positions") body = renderPositionsTab();
    else if (activeTab === "attr") body = renderAttrTab();
    else body = renderDetailTab();

    var toastHtml = toastMsg ? '<div class="pr-toast">' + esc(toastMsg) + "</div>" : "";
    host.innerHTML = renderTopPanel() + (loading && !subData ? '<div class="lg-empty">加载中...</div>' : body) + renderModals() + toastHtml;
    if (activeTab === "attr" && root.DeskTable && root.DeskTable.bindHeaderInteractions && host.querySelector) {
      var attrThead = host.querySelector("#lg-attr-tbl thead");
      if (attrThead) root.DeskTable.bindHeaderInteractions(attrThead, { pageId: "ledger_attr", schema: LEDGER_ATTR_SCHEMA });
    }
    if (activeTab === "best_time" && root.LedgerTimeView && root.LedgerTimeView.afterMount) root.LedgerTimeView.afterMount(host, paint);

    if (keepSymFocus && host.querySelector) {
      var inp = host.querySelector("[data-sb-sym]");
      if (inp && inp.focus) {
        inp.focus();
        try { if (selStart !== null) inp.setSelectionRange(selStart, selEnd); } catch (e2) {}
      }
    }
  }

  var subbookSeq = 0;

  function loadSubbook() {
    var reqId = ++subbookSeq;
    loading = true;
    var qs = [];
    if (startDate) qs.push("start=" + encodeURIComponent(startDate));
    if (endDate) qs.push("end=" + encodeURIComponent(endDate));
    if (traderFilter) qs.push("trader=" + encodeURIComponent(traderFilter));
    if (symbolFilter) qs.push("symbol=" + encodeURIComponent(symbolFilter));
    var url = "/api/reports/subbook" + (qs.length ? "?" + qs.join("&") : "");
    return fetch(url, { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (reqId !== subbookSeq) return;
        loading = false;
        if (data && data.ok) {
          subData = data;
          if (!traderFilter && data.active_trader) traderFilter = data.active_trader;
          if (!startDate && data.start_date) startDate = data.start_date;
          if (!endDate && data.end_date) endDate = data.end_date;
        }
        paint();
      })
      .catch(function () { if (reqId !== subbookSeq) return; loading = false; paint(); });
  }

  function closeAllModals() {
    configModal = null;
    settleModal = null;
    popEsc("ledger-modal");
    paint();
  }

  function _csrfHdr(extra) {
    var h = Object.assign({}, extra || {});
    var tok = (typeof window !== "undefined" && window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
    if (tok) h["X-CSRF-Token"] = tok;
    return h;
  }

  function postAssign(payload, targetTid) {
    fetch("/api/reports/traders/assign", {
      method: "POST",
      credentials: "same-origin",
      headers: _csrfHdr({ "Content-Type": "application/json" }),
      body: JSON.stringify(payload)
    })
      .then(function (r) { return r.json(); })
      .then(function (res) {
        if (res && res.ok) {
          selectedOrderKeys = {};
          showToast("已划归「" + (traderNames()[targetTid] || targetTid) + "」");
          loadSubbook();
        }
      })
      .catch(function () {});
  }

  function assignExecIds(execIds, targetTid, posSymbol) {
    if ((!execIds || !execIds.length) && !posSymbol) return;
    var payload = { exec_ids: execIds || [], trader_id: targetTid };
    if (posSymbol) payload.position_symbol = posSymbol;
    postAssign(payload, targetTid);
  }

  function applyPreset(kind) {
    var cutoff = (subData && subData.cutoff_date) || new Date().toISOString().slice(0, 10);
    var coopStart = (subData && subData.config && subData.config.coop_start_date) || "2026-11-27";
    var earliest = (subData && subData.earliest_date) || "2026-01-01";
    if (kind === "coop") { startDate = coopStart; endDate = cutoff; }
    else if (kind === "latest") { startDate = cutoff; endDate = cutoff; }
    else if (kind === "week") { startDate = computeWeekStart(cutoff) || cutoff; endDate = cutoff; }
    else if (kind === "month") { startDate = cutoff.slice(0, 8) + "01"; endDate = cutoff; }
    else if (kind === "all") { startDate = earliest; endDate = cutoff; }
    loadSubbook();
  }

  function syncBothChannels() {
    if (syncing || flexSyncing) return;
    syncing = true;
    flexSyncing = true;
    paint();
    fetch("/api/ledger/sync-fills", { method: "POST", credentials: "same-origin", headers: _csrfHdr() })
      .catch(function () {})
      .then(function () {
        syncing = false;
        return fetch("/api/ledger/sync-flex", { method: "POST", credentials: "same-origin", headers: _csrfHdr() }).then(function (r) { return r.json(); });
      })
      .then(function (res) {
        showToast(res && res.ok ? "实时与对账单均已同步" : "实时已同步，对账单暂未更新");
      })
      .catch(function () { showToast("实时成交已同步"); })
      .finally(function () { syncing = false; flexSyncing = false; loadSubbook(); });
  }

  function bindHost(host) {
    if (!host || host._lgBound) return;
    host._lgBound = true;

    host.addEventListener("click", function (ev) {
      var t = ev.target;
      if (!t || !t.closest) return;
      if (t.closest("[data-sb-close-modal]") || (t.hasAttribute && t.hasAttribute("data-sb-modal-bg"))) { closeAllModals(); return; }

      var ddBtn = t.closest("[data-daily-day]");
      if (ddBtn && root.DeskSystemHub && root.DeskSystemHub.selectDailyDay) { root.DeskSystemHub.selectDailyDay(ddBtn.getAttribute("data-daily-day"), paint); return; }

      var tabBtn = t.closest("[data-lg-tab]");
      if (tabBtn) {
        activeTab = tabBtn.getAttribute("data-lg-tab") || "pnl";
        if (root.history && root.history.replaceState && root.location && String(root.location.hash || "").indexOf("#returns") === 0) {
          var newHash = activeTab === "pnl" ? "#returns" : ("#returns?tab=" + activeTab);
          try { root.history.replaceState(null, "", newHash); } catch (e) {}
        }
        paint();
        return;
      }

      var sortEl = t.closest("[data-sb-sort]");
      if (sortEl) {
        var parts = (sortEl.getAttribute("data-sb-sort") || "").split(":");
        var sTab = parts[0];
        var sKey = parts[1];
        if (sTab && sKey && sortState[sTab]) {
          if (sortState[sTab].key === sKey) sortState[sTab].dir = sortState[sTab].dir === "desc" ? "asc" : "desc";
          else { sortState[sTab].key = sKey; sortState[sTab].dir = "desc"; }
          paint();
        }
        return;
      }

      var fqBtn = t.closest("[data-sb-fquick]");
      if (fqBtn) {
        fillsQuick = fqBtn.getAttribute("data-sb-fquick") || "all";
        selectedOrderKeys = {};
        paint();
        return;
      }

      var attrColsBtn = t.closest("[data-lg-attr-cols]");
      if (attrColsBtn && root.DeskTable && root.DeskTable.openConfigModal) {
        ensureAttrTableRegistered();
        var namesForCols = traderNames();
        var defs = attrColumns(namesForCols);
        root.DeskTable.openConfigModal({
          pageId: "ledger_attr",
          schema: LEDGER_ATTR_SCHEMA,
          anchor: attrColsBtn,
          onChange: function () { paint(); },
          onExportCsv: function () {
            var vis = root.DeskTable.visibleColumns(defs, root.DeskTable.getState("ledger_attr", LEDGER_ATTR_SCHEMA));
            root.DeskTable.exportCsv("hetian-ledger-attr-" + new Date().toISOString().slice(0, 10) + ".csv", vis, (subData && subData.by_symbol) || [], null);
          }
        });
        return;
      }

      if (t.closest("[data-lg-attr-csv]") && root.DeskTable && root.DeskTable.exportCsv) {
        ensureAttrTableRegistered();
        var defsCsv = attrColumns(traderNames());
        var visCsv = root.DeskTable.visibleColumns(defsCsv, root.DeskTable.getState("ledger_attr", LEDGER_ATTR_SCHEMA));
        root.DeskTable.exportCsv("hetian-ledger-attr-" + new Date().toISOString().slice(0, 10) + ".csv", visCsv, (subData && subData.by_symbol) || [], null);
        return;
      }

      var pickSym = t.closest("[data-sb-pick-sym]");
      if (pickSym) {
        var ps = (pickSym.getAttribute("data-sb-pick-sym") || "").toUpperCase();
        symbolFilter = symbolFilter.toUpperCase() === ps ? "" : ps;
        if (activeTab === "attr" && symbolFilter) activeTab = "pnl";
        loadSubbook();
        return;
      }

      var jumpFills = t.closest("[data-sb-jump-fills]");
      if (jumpFills) {
        symbolFilter = (jumpFills.getAttribute("data-sb-jump-fills") || "").toUpperCase();
        activeTab = "fills";
        loadSubbook();
        return;
      }

      if (t.closest("[data-sb-clear-sym]")) {
        symbolFilter = "";
        loadSubbook();
        return;
      }

      var batchBtn = t.closest("[data-sb-batch]");
      if (batchBtn) {
        var bTarget = batchBtn.getAttribute("data-sb-batch");
        var eids = [];
        ((subData && subData.fills) || []).forEach(function (fl) {
          if (selectedOrderKeys[fl.order_key] && Array.isArray(fl.exec_ids)) {
            fl.exec_ids.forEach(function (id) { eids.push(id); });
          }
        });
        if (eids.length && bTarget) assignExecIds(eids, bTarget);
        return;
      }

      if (t.closest("[data-sb-batch-clear]")) {
        selectedOrderKeys = {};
        paint();
        return;
      }

      var settleBtn = t.closest("[data-sb-settle]");
      if (settleBtn) {
        ev.stopPropagation();
        settleModal = { trader_id: settleBtn.getAttribute("data-sb-settle") || "partner", settle_date: (subData && subData.cutoff_date) || "", amount_usd: "", note: "" };
        pushEsc("ledger-modal", closeAllModals);
        paint();
        return;
      }

      var fillUnset = t.closest("[data-sb-fill-unset]");
      if (fillUnset && settleModal) {
        settleModal.amount_usd = fillUnset.getAttribute("data-sb-fill-unset") || "";
        paint();
        return;
      }

      if (t.closest("[data-sb-config]")) {
        ev.stopPropagation();
        var cfg = (subData && subData.config) || {};
        var fm = (subData && subData.flex_meta) || {};
        var names = traderNames();
        configModal = {
          partner_name: names.partner,
          me_name: names.me,
          coop_start_date: cfg.coop_start_date || "2026-11-27",
          default_trader: cfg.default_trader || "partner",
          default_view_trader: cfg.default_view_trader || "partner",
          flex_query_id: fm.query_id || "",
          trade_confirm_query_id: fm.trade_confirm_query_id || ""
        };
        pushEsc("ledger-modal", closeAllModals);
        paint();
        return;
      }

      if (t.closest("[data-sb-sync-all]")) {
        ev.stopPropagation();
        syncBothChannels();
        return;
      }

      if (t.closest("[data-sb-sync]")) {
        ev.stopPropagation();
        if (syncing) return;
        syncing = true;
        paint();
        fetch("/api/ledger/sync-fills", { method: "POST", credentials: "same-origin", headers: _csrfHdr() })
          .then(function (r) { showToast(r && r.ok ? "已同步实时成交" : "同步实时成交失败"); })
          .catch(function () { showToast("同步实时成交失败"); })
          .finally(function () { syncing = false; loadSubbook(); });
        return;
      }

      if (t.closest("[data-sb-sync-flex]")) {
        ev.stopPropagation();
        if (flexSyncing) return;
        flexSyncing = true;
        paint();
        fetch("/api/ledger/sync-flex", { method: "POST", credentials: "same-origin", headers: _csrfHdr() })
          .then(function (r) { return r.json(); })
          .then(function (res) { showToast(res && res.ok ? "对账单同步完成" : ((res && res.error) || "对账单同步失败")); })
          .catch(function () { showToast("对账单同步失败"); })
          .finally(function () { flexSyncing = false; loadSubbook(); });
        return;
      }

      var swFill = t.closest("[data-sb-switch-fill]");
      if (swFill) {
        ev.stopPropagation();
        var fkey = swFill.getAttribute("data-sb-switch-fill");
        var ftgt = swFill.getAttribute("data-sb-target");
        var fObj = ((subData && subData.fills) || []).filter(function (x) { return x.order_key === fkey; })[0];
        if (fObj && ftgt) assignExecIds(fObj.exec_ids || [], ftgt);
        return;
      }

      var swLot = t.closest("[data-sb-switch-lot]");
      if (swLot) {
        ev.stopPropagation();
        var lkey = swLot.getAttribute("data-sb-switch-lot");
        var ltgt = swLot.getAttribute("data-sb-target");
        var lots = (subData && subData.open_lots) || [];
        var lObj = lots.filter(function (x, i) { return (x.lot_key || (x.symbol + "|" + i)) === lkey; })[0];
        if (lObj && ltgt) {
          var lEids = Array.isArray(lObj.exec_ids) ? lObj.exec_ids : (lObj.exec_id ? [lObj.exec_id] : []);
          assignExecIds(lEids, ltgt, lObj.symbol);
        }
        return;
      }

      var cardBtn = t.closest("[data-trader-card]");
      if (cardBtn) { traderFilter = cardBtn.getAttribute("data-trader-card") || "partner"; loadSubbook(); return; }

      var trBtn = t.closest("[data-sb-trader]");
      if (trBtn) { traderFilter = trBtn.getAttribute("data-sb-trader") || "partner"; loadSubbook(); return; }

      var preBtn = t.closest("[data-sb-preset]");
      if (preBtn) {
        var pk = preBtn.getAttribute("data-sb-preset");
        if (pk === "custom") { customDateOpen = !customDateOpen; paint(); return; }
        customDateOpen = false;
        applyPreset(pk);
        return;
      }
      var ltV = t.closest("[data-lt-view]");
      if (ltV && root.LedgerTimeView && root.LedgerTimeView.setView) { root.LedgerTimeView.setView(ltV.getAttribute("data-lt-view") || "best_time", paint); paint(); return; }
      var ltB = t.closest("[data-lt-basis]");
      if (ltB && root.LedgerTimeView && root.LedgerTimeView.setBasis) { root.LedgerTimeView.setBasis(ltB.getAttribute("data-lt-basis") || "entry", paint); paint(); return; }

      var swRt = t.closest("[data-sb-switch-rt]");
      if (swRt) {
        ev.stopPropagation();
        var rtid = swRt.getAttribute("data-sb-switch-rt");
        var target = swRt.getAttribute("data-sb-target");
        var rtObj = ((subData && subData.round_trips) || []).filter(function (x) { return x.round_trip_id === rtid; })[0];
        if (rtObj && target) assignExecIds(rtObj.switch_exec_ids || rtObj.close_exec_ids || [], target);
        return;
      }

      var swEx = t.closest("[data-sb-switch-exec]");
      if (swEx) {
        ev.stopPropagation();
        assignExecIds([swEx.getAttribute("data-sb-switch-exec")], swEx.getAttribute("data-sb-target"));
        return;
      }

      if (t.closest("[data-sb-cfg-save]") && configModal) {
        fetch("/api/reports/traders/config", { method: "PUT", credentials: "same-origin", headers: _csrfHdr({ "Content-Type": "application/json" }), body: JSON.stringify(configModal) })
          .then(function (r) { return r.json(); })
          .then(function (res) {
            if (res && res.ok) { closeAllModals(); showToast("设置已保存"); loadSubbook(); }
            else if (res && res.error) { showToast(res.error); }
          })
          .catch(function () {});
        return;
      }

      if (t.closest("[data-sb-st-add]") && settleModal) {
        fetch("/api/reports/traders/settlements", { method: "POST", credentials: "same-origin", headers: _csrfHdr({ "Content-Type": "application/json" }), body: JSON.stringify(settleModal) })
          .then(function (r) { return r.json(); })
          .then(function (res) {
            if (res && res.ok) { settleModal.amount_usd = ""; settleModal.note = ""; showToast("已记录结算"); loadSubbook(); }
            else if (res && res.error) { showToast(res.error); }
          })
          .catch(function () {});
        return;
      }

      var stDel = t.closest("[data-sb-st-del]");
      if (stDel) {
        fetch("/api/reports/traders/settlements/" + encodeURIComponent(stDel.getAttribute("data-sb-st-del")), { method: "DELETE", credentials: "same-origin", headers: _csrfHdr() })
          .then(function () { loadSubbook(); }).catch(function () {});
      }
    });

    host.addEventListener("change", function (ev) {
      var t = ev.target;
      if (!t || !t.getAttribute) return;
      if (t.hasAttribute("data-sb-chk-all")) {
        var on = !!t.checked;
        visibleFills().forEach(function (f) {
          if (on) selectedOrderKeys[f.order_key] = true;
          else delete selectedOrderKeys[f.order_key];
        });
        paint();
        return;
      }
      if (t.hasAttribute("data-sb-chk")) {
        var okey = t.getAttribute("data-sb-chk");
        if (t.checked) selectedOrderKeys[okey] = true;
        else delete selectedOrderKeys[okey];
        paint();
        return;
      }
      if (t.hasAttribute("data-sb-date")) {
        var dk = t.getAttribute("data-sb-date");
        if (dk === "start") startDate = t.value || "";
        else if (dk === "end") endDate = t.value || "";
        loadSubbook();
        return;
      }
      if (t.hasAttribute("data-sb-sym-def")) {
        var sym = t.getAttribute("data-sb-sym-def");
        fetch("/api/reports/traders/assign", { method: "POST", credentials: "same-origin", headers: _csrfHdr({ "Content-Type": "application/json" }), body: JSON.stringify({ symbol_default: { symbol: sym, trader_id: t.value || "" } }) })
          .then(function () { showToast(sym + " 默认归属已更新"); loadSubbook(); }).catch(function () {});
        return;
      }
      if (t.hasAttribute("data-cfg-k") && configModal) { configModal[t.getAttribute("data-cfg-k")] = t.value; return; }
      if (t.hasAttribute("data-st-k") && settleModal) { settleModal[t.getAttribute("data-st-k")] = t.value; }
    });

    host.addEventListener("input", function (ev) {
      var t = ev.target;
      if (!t || !t.getAttribute) return;
      if (t.hasAttribute("data-sb-sym")) {
        symbolFilter = (t.value || "").trim();
        clearTimeout(symTimer);
        symTimer = setTimeout(function () { loadSubbook(); }, 220);
        return;
      }
      if (t.hasAttribute("data-cfg-k") && configModal) { configModal[t.getAttribute("data-cfg-k")] = t.value; return; }
      if (t.hasAttribute("data-st-k") && settleModal) { settleModal[t.getAttribute("data-st-k")] = t.value; }
    });
  }

  function applyHashTab() {
    var h = (root.location && root.location.hash) || "";
    if (h.indexOf("tab=fills") >= 0) activeTab = "fills";
    else if (h.indexOf("tab=best_time") >= 0) activeTab = "best_time";
    else if (h.indexOf("tab=positions") >= 0 || h.indexOf("tab=lots") >= 0) activeTab = "positions";
    else if (h.indexOf("tab=attr") >= 0) activeTab = "attr";
    else if (h.indexOf("tab=nav") >= 0) activeTab = "nav";
    else if (h.indexOf("tab=daily") >= 0) activeTab = "daily";
    else if (h === "#returns" || h.indexOf("tab=pnl") >= 0) activeTab = "pnl";
  }

  function boot() {
    var host = document.getElementById("ledger-root");
    if (!host) return;
    var hist = document.getElementById("history-panel");
    if (hist) hist.hidden = true;
    applyHashTab();
    bindHost(host);
    loadSubbook();
  }

  if (root.addEventListener) {
    root.addEventListener("hashchange", function () {
      var h = (root.location && root.location.hash) || "";
      if (h.indexOf("#returns") === 0) {
        applyHashTab();
        loadSubbook();
      }
    });
  }

  root.LedgerPage = { refresh: loadSubbook, boot: boot };
  root.LedgerBoard = { load: function () { return loadSubbook(); }, refresh: loadSubbook };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})(typeof window !== "undefined" ? window : this);
