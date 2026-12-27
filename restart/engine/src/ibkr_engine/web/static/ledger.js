/* 多归属分账报告工作台（#returns，ADR-0024 v11）：已实现 / 未实现 / 个股 / 成交明细 / 时段，统一 DeskTable 与行内归属管理。 */
(function (root) {
  "use strict";

  var subData = null;
  var activeTab = "pnl"; // pnl | daily | positions | symbol | fills | best_time
  var traderFilter = "all";
  var datePreset = "custom"; // today | month | quarter | all | custom
  var startDate = "";
  var endDate = "";
  var sessionFilter = "all";
  var timeFrom = "";
  var timeTo = "";
  var symbolFilter = "";
  var symChartMode = "total"; // total | realized
  var dailyChartMode = "cum"; // cum | daily
  var symTimer = null;
  var symComposing = false;
  var reqSeq = 0;
  var detailView = null; // null | { kind: "realized"|"unrealized", id: string }
  var modalFill = null;
  var selectedByTab = { pnl: {}, positions: {}, fills: {} };
  var sortByTab = {
    pnl: { key: "", dir: 0, mode: "val" },
    daily: { key: "", dir: 0, mode: "val" },
    positions: { key: "", dir: 0, mode: "val" },
    symbol: { key: "", dir: 0, mode: "val" },
    fills: { key: "", dir: 0, mode: "val" }
  };
  var batchOwnerId = "";
  var highlightSym = "";
  var loading = false;
  var syncing = false;
  var flexSyncing = false;
  var loadError = "";
  var bound = false;

  var TAB_TO_PID = {
    pnl: "ledger_pnl",
    daily: "ledger_daily",
    positions: "ledger_pos",
    symbol: "ledger_symbol",
    fills: "ledger_fills"
  };

  function ui() { return root.DeskUI; }
  function LS() { return root.LedgerSchemas; }

  function csrfHdr(extra) {
    var tok = "";
    if (typeof document !== "undefined" && document.querySelector) {
      var m = document.querySelector('meta[name="ibkr-csrf"]');
      if (m) tok = m.getAttribute("content") || "";
    }
    var out = Object.assign({ Accept: "application/json" }, extra || {});
    if (tok) out["X-CSRF-Token"] = tok;
    return out;
  }

  function toast(msg, kind) {
    if (root.DeskCore && typeof root.DeskCore.toast === "function") {
      root.DeskCore.toast(msg, kind || "info");
    }
  }

  function apiJson(url, opts) {
    var o = Object.assign({}, opts || {});
    if (root.DeskCore && typeof root.DeskCore.apiJson === "function") return root.DeskCore.apiJson(url, o);
    var method = String(o.method || "GET").toUpperCase();
    var headers = csrfHdr(o.headers);
    if (o.json !== undefined && !headers["Content-Type"]) headers["Content-Type"] = "application/json";
    return fetch(url, {
      method: method,
      credentials: "same-origin",
      headers: headers,
      body: o.json !== undefined ? JSON.stringify(o.json) : undefined
    }).then(function (r) {
      return r.json().catch(function () { return { ok: false, error: "请求失败" }; });
    });
  }

  function notifyOtherViews() {
    if (root.BookkeepingPage && typeof root.BookkeepingPage.refresh === "function") {
      root.BookkeepingPage.refresh();
    }
  }

  function ownersOn() { var U = ui(); return !U || !U.ownersOn || U.ownersOn(); }
  function curOwner() { return (ownersOn() && traderFilter) || "all"; }

  function buildSubbookQs() {
    var qs = [];
    if (startDate) qs.push("start=" + encodeURIComponent(startDate));
    if (endDate) qs.push("end=" + encodeURIComponent(endDate));
    var symQ = symbolFilter ? symbolFilter.replace(/^=/, "") : "";
    if (symQ) qs.push("symbol=" + encodeURIComponent(symbolFilter));
    qs.push("trader=" + encodeURIComponent(curOwner()));
    return qs.join("&");
  }

  function loadSubbook() {
    var seq = ++reqSeq;
    loading = true;
    loadError = "";
    paint();
    return apiJson("/api/reports/subbook?" + buildSubbookQs()).then(function (res) {
      if (seq !== reqSeq) return;
      loading = false;
      if (!res || res.ok === false) {
        loadError = (res && res.error) || "加载分账报告失败";
        paint();
        if (root.DeskAIUIRegistry && root.DeskAIUIRegistry.notifyReady) root.DeskAIUIRegistry.notifyReady("returns");
        return;
      }
      subData = res;
      var curItem = detailItem();
      if (curItem) detailView.id = detailView.kind === "realized" ? curItem.round_trip_id : curItem.lot_key;
      if (modalFill && root.LedgerDetail && root.LedgerDetail.rebindModalFill) modalFill = root.LedgerDetail.rebindModalFill(modalFill, res, detailView);
      if (!startDate && res.start_date) startDate = res.start_date;
      if (!endDate && res.end_date) endDate = res.end_date;
      if (!batchOwnerId) { var act = (res.people || []).filter(function (p) { return p && p.active !== false; }); batchOwnerId = res.default_owner || (act[0] && act[0].id) || "me"; }
      paint();
      if (root.DeskAIUIRegistry && root.DeskAIUIRegistry.notifyReady) root.DeskAIUIRegistry.notifyReady("returns");
    }).catch(function () {
      if (seq !== reqSeq) return;
      loading = false;
      loadError = "网络异常，无法加载分账报告";
      paint();
      if (root.DeskAIUIRegistry && root.DeskAIUIRegistry.notifyReady) root.DeskAIUIRegistry.notifyReady("returns");
    });
  }

  function etClockHHMM(utcIso) {
    if (!utcIso) return "";
    try {
      var d = new Date(utcIso);
      if (isNaN(d.getTime())) return "";
      if (typeof Intl !== "undefined" && Intl.DateTimeFormat) {
        var parts = new Intl.DateTimeFormat("en-GB", {
          timeZone: "America/New_York",
          hour: "2-digit",
          minute: "2-digit",
          hour12: false
        }).format(d);
        return parts === "24:00" ? "00:00" : parts;
      }
    } catch (_err) {}
    return "";
  }

  function matchSession(fill) {
    if (sessionFilter === "all" || !sessionFilter) return true;
    var hhmm = etClockHHMM(fill.sort_ts);
    if (!hhmm) return true;
    if (sessionFilter === "pre") return hhmm >= "04:00" && hhmm < "09:30";
    if (sessionFilter === "open_1h") return hhmm >= "09:30" && hhmm < "10:30";
    if (sessionFilter === "midday") return hhmm >= "10:30" && hhmm < "15:00";
    if (sessionFilter === "power_hour") return hhmm >= "15:00" && hhmm < "16:00";
    if (sessionFilter === "after") return hhmm >= "16:00" && hhmm < "20:00";
    if (sessionFilter === "overnight") return hhmm >= "20:00" || hhmm < "04:00";
    if (sessionFilter === "custom") {
      if (timeFrom && hhmm < timeFrom) return false;
      if (timeTo && hhmm > timeTo) return false;
      return true;
    }
    return true;
  }

  function visibleFills() {
    return ((subData && subData.fills) || []).filter(matchSession);
  }

  function ownerDropdownOptions(d) {
    var owners = (d && (d.owners || d.people)) || [];
    var opts = [{ id: "all", label: "全部归属" }];
    owners.forEach(function (o) {
      var id = o.id || o.trader_id;
      if (!id || id === "all") return;
      opts.push({ id: id, label: (o.name || id) + (o.active === false ? " (已停用)" : "") });
    });
    if (opts.length === 1 && d && d.cards) {
      ["partner", "me"].forEach(function (k) {
        if (d.cards[k]) opts.push({ id: k, label: d.cards[k].name || k });
      });
    }
    return opts;
  }

  function renderReconcileText(f, U) {
    var label = f.reconcile_zh || (f.source_kind === "verified" ? "已对账" : (f.source_kind === "flex_backfill" ? "补齐" : "待结单"));
    var cls = f.source_kind === "verified" ? "dui-badge is-ok" : (f.reconciled === false ? "dui-badge is-warn" : "dui-badge");
    var tip = f.source_kind === "verified" ? "与 Flex 官方对账单核平" : (f.source_kind === "flex_backfill" ? "由 Flex 对账单自动补齐" : (f.source_kind === "flex_missing" ? "过了 3 个交易日仍不在 Flex 对账单里，请核对" : "美股收盘出对账单后自动核平"));
    return '<span class="' + cls + '" data-tip="' + U.esc(tip) + '">' + U.esc(label) + "</span>";
  }

  function renderStatusAction(f, U) {
    var st = f.position_status || "none";
    var txt = f.position_status_zh || (st === "partial" ? "已平仓 · 持仓中" : (st === "open" ? "持仓中" : (st === "closed" ? "已平仓" : "—")));
    if (st === "none") return '<span class="dui-muted">—</span>';
    if (st === "partial") {
      return '<span style="display:inline-flex;gap:4px">' +
        '<button type="button" class="dui-link" data-lg-jump-status="pnl" data-sym="' + U.esc(f.symbol) + '" data-tip="跳转到已实现明细">已平仓</button>' +
        '<span class="dui-muted">·</span>' +
        '<button type="button" class="dui-link" data-lg-jump-status="positions" data-sym="' + U.esc(f.symbol) + '" data-tip="跳转到未实现持仓">持仓中</button>' +
      "</span>";
    }
    var tgt = st === "open" ? "positions" : "pnl";
    return '<button type="button" class="dui-link" data-lg-jump-status="' + tgt + '" data-sym="' + U.esc(f.symbol) + '" data-tip="跳转到对应记录">' + U.esc(txt) + "</button>";
  }

  function renderTop(d, U) {
    var cutoff = (d && d.cutoff_date) || "";
    var curPid = TAB_TO_PID[activeTab] || "";
    var colsBtnHtml = curPid
      ? U.button({ label: "列设置", attr: 'data-lg-cols-btn="1" data-dt-cols-btn="1"', tip: "自定义显示列、列序与恢复默认" })
      : "";
    var row1 =
      U.dateQuick({
        preset: datePreset,
        presetAttr: "data-sb-preset",
        startId: "lg-start",
        endId: "lg-end",
        start: startDate || (d && d.start_date) || "",
        end: endDate || cutoff || ""
      }) +
      U.sessionPicker({
        selectId: "lg-session",
        dataAttr: 'data-sb-session="1"',
        value: sessionFilter,
        fromId: "lg-tfrom",
        toId: "lg-tto",
        from: timeFrom,
        to: timeTo,
        tip: "按美东交易时段筛选成交明细"
      }) +
      U.input({
        type: "text",
        dataAttr: 'data-sb-sym="1"',
        cls: "dui-inp-sym",
        placeholder: "代码",
        value: symbolFilter.replace(/^=/, ""),
        tip: "按代码或公司中文简称筛选"
      }) +
      U.button({ label: "重置", attr: 'data-sb-reset="1"', tip: "清空筛选条件" }) +
      '<div class="dui-spacer">' +
        colsBtnHtml +
        U.button({ label: syncing ? "对账中…" : "对账", attr: 'data-sb-sync="1"', tip: "同步当前会话实时成交" }) +
        U.button({ label: flexSyncing ? "同步中…" : "同步", attr: 'data-sb-sync-flex="1"', tip: "拉取 IBKR Flex 日结对账单" }) +
        U.button({ label: "导出 CSV", href: csvHref(), tip: "导出当前视图 CSV" }) +
        U.button({ label: "导出 HTML", href: "/api/reports/subbook.html?" + buildSubbookQs(), tip: "按当前筛选导出整份报告，断网可看，可直接发给别人" }) +
      "</div>";

    var curKey = curOwner();
    var card = (d && d.cards && (d.cards[curKey] || d.cards.all)) || {};
    var owners = (ownersOn() && d && d.owners) || [];
    var ownerTip = owners.map(function (o) {
      return o.name + " 已实现 " + U.fmtNum(o.trade_net_pnl_usd, true) + " / 累计分红 " + U.fmtNum(o.dividend_usd || 0, true);
    }).join(" · ");

    var ltView = root.LedgerTimeView;
    var basisHtml = activeTab === "best_time" ? U.segmented({
      attr: "data-lt-basis",
      value: (ltView && ltView.getBasis && ltView.getBasis()) || "entry",
      tip: "按入场或出场美东时刻归桶",
      items: [{ id: "entry", label: "按入场" }, { id: "exit", label: "按出场" }]
    }) : "";

    var statItems = [];
    if (card.order_count != null) {
      var rngTip = (card.first_active_date && card.last_active_date)
        ? ("活跃交易日范围：" + card.first_active_date + " ～ " + card.last_active_date)
        : "区间活跃交易日数";
      statItems.push(
        { label: "天数", value: String(card.active_days || 0), tip: rngTip },
        { label: "笔数", value: String(card.order_count || 0) + "/" + String(card.trade_count || 0), tip: "原始挂单 " + (card.order_count || 0) + "（底层拆单 " + (card.raw_fill_count || 0) + "）· 已实现闭环 " + (card.trade_count || 0) },
        { label: "股数", value: U.fmtQty(card.total_qty || 0), tip: "双边总股数 · 买 " + U.fmtQty(card.buy_qty || 0) + " / 卖 " + U.fmtQty(card.sell_qty || 0) },
        { label: "成交额", value: U.fmtNum(card.total_notional_usd || 0, false), tip: "双边总成交额 · 买 " + U.fmtNum(card.buy_notional_usd || 0, false) + " / 卖 " + U.fmtNum(card.sell_notional_usd || 0, false) + " · 佣金 " + U.fmtNum(card.total_comm_usd || 0, false) }
      );
    }
    statItems.push(
      { label: "已实现", value: U.fmtNum(card.trade_net_pnl_usd != null ? card.trade_net_pnl_usd : card.net_pnl_usd, true), cls: U.pnlCls(card.trade_net_pnl_usd != null ? card.trade_net_pnl_usd : card.net_pnl_usd), tip: ownerTip || "当前区间股票已实现净盈亏" },
      { label: "未实现", value: U.fmtNum(card.unrealized_pnl_usd || 0, true), cls: U.pnlCls(card.unrealized_pnl_usd || 0), tip: "当前实盘未实现持仓盈亏" }
    );

    var row2 =
      U.segmented({
        attr: "data-lg-tab",
        value: activeTab,
        items: [
          { id: "pnl", label: "已实现", tip: "按日按标的合并后的 FIFO 已实现盈亏" },
          { id: "daily", label: "按日", tip: "按美东交易日汇总笔数、股数、成交额与每日/累计盈亏" },
          { id: "positions", label: "未实现", tip: "当前实盘未平仓浮动盈亏" },
          { id: "symbol", label: "个股", tip: "按个股盈亏排行图与多维汇总表" },
          { id: "fills", label: "成交明细", tip: "按挂单折叠的美东交易明细与对账状态" },
          { id: "best_time", label: "时段", tip: "按美东时段统计胜率与净盈亏" }
        ]
      }) +
      (ownersOn() ? U.select({
        dataAttr: 'data-sb-owner="1"',
        value: curKey,
        tip: ownerTip || "按归属筛选",
        options: ownerDropdownOptions(d)
      }) : "") +
      basisHtml +
      '<div class="dui-spacer">' + U.inlineStats(statItems) + "</div>";

    return U.topPanel([row1, row2]);
  }

  function csvHref() {
    var qs = buildSubbookQs();
    if (activeTab === "daily") return "/api/reports/daily.csv?" + qs;
    if (activeTab === "fills") return "/api/reports/fills.csv?" + qs;
    if (activeTab === "positions") return "/api/reports/positions.csv?" + qs;
    if (activeTab === "symbol") return "/api/reports/symbols.csv?" + qs;
    return "/api/reports/subbook.csv?" + qs;
  }

  function renderBatchBar(tabKey, d, U) {
    var selMap = selectedByTab[tabKey] || {};
    var selKeys = Object.keys(selMap).filter(function (k) { return selMap[k]; });
    var activePeople = ((d && d.people) || []).filter(function (p) { return p && p.active !== false; });
    if (!selKeys.length || !activePeople.length) return "";
    var matchAct = (tabKey === "fills" && root.LedgerMatching) ? U.button({ label: "人工匹配", primary: true, attr: 'data-sb-batch-match="1"', tip: "将已选同标的挂单带入人工匹配弹窗" }) : "";
    return '<div class="dui-batch-bar">' +
      "<span>已勾选 " + selKeys.length + " 项" + (ownersOn() ? "，批量改归属为：" : "") + "</span>" +
      (ownersOn() ? U.select({ dataAttr: 'data-sb-batch-sel="1"', value: batchOwnerId, options: activePeople.map(function (p) { return { id: p.id, label: p.name }; }) }) +
      U.button({ label: "应用改归属", primary: true, attr: 'data-sb-batch-apply="1"' }) : "") +
      matchAct +
      U.button({ label: "清空选择", attr: 'data-sb-batch-clear="1"' }) +
    "</div>";
  }

  function getSchemaFor(pid) {
    if (LS() && typeof LS().getSchema === "function") return LS().getSchema(pid);
    var fallback = {
      ledger_pnl: [{ k: "chk", t: "", w: 34, pin: true, chk: true }, { k: "seq", t: "编号", w: 58, l: true }, { k: "trade_date", t: "日期", w: 96, l: true }, { k: "symbol", t: "股票", w: 146, l: true }, { k: "direction_zh", t: "方向", w: 58, l: true }, { k: "qty", t: "数量", w: 72 }, { k: "buy_avg_price", t: "买均价", w: 84 }, { k: "sell_avg_price", t: "卖均价", w: 84 }, { k: "comm_usd", t: "佣金", w: 74, absSort: true }, { k: "net_pnl_usd", t: "净盈亏", w: 100, absSort: true }, { k: "trader_name", t: "归属", w: 112, l: true }],
      ledger_daily: [{ k: "trade_date", t: "日期", w: 102, l: true, pin: true }, { k: "order_count", t: "成交单数", w: 84 }, { k: "closed_count", t: "平仓笔数", w: 84 }, { k: "total_qty", t: "股数", w: 88 }, { k: "total_notional_usd", t: "成交额", w: 112 }, { k: "comm_usd", t: "佣金", w: 80, absSort: true }, { k: "net_pnl_usd", t: "当日盈亏", w: 104, absSort: true }, { k: "cum_net_pnl_usd", t: "累计盈亏", w: 104, absSort: true }, { k: "symbols_summary", t: "交易股票", w: 190, l: true }],
      ledger_pos: [{ k: "chk", t: "", w: 34, pin: true, chk: true }, { k: "symbol", t: "股票", w: 146, l: true }, { k: "direction_zh", t: "方向", w: 58, l: true }, { k: "qty", t: "数量", w: 72 }, { k: "cost_price", t: "成本价", w: 84 }, { k: "market_price", t: "现价", w: 84 }, { k: "market_value_usd", t: "市值", w: 102, absSort: true }, { k: "unrealized_pnl_usd", t: "浮动盈亏", w: 100, absSort: true }, { k: "unrealized_pct", t: "浮盈%", w: 82, absSort: true }, { k: "trader_name", t: "归属", w: 112, l: true }],
      ledger_symbol: [{ k: "symbol", t: "股票", w: 146, l: true, pin: true }, { k: "closed_count", t: "笔数", w: 68 }, { k: "win_rate_pct", t: "胜率", w: 74 }, { k: "gross_win_usd", t: "总盈利", w: 96 }, { k: "gross_loss_usd", t: "总亏损", w: 96, absSort: true }, { k: "borrow_fee_usd", t: "借券费", w: 82, absSort: true }, { k: "net_pnl_usd", t: "已实现", w: 98, absSort: true }, { k: "unrealized_pnl_usd", t: "未实现", w: 96, absSort: true }, { k: "total_pnl_usd", t: "总盈亏", w: 102, absSort: true }, { k: "owners_summary", t: "归属分布", w: 184, l: true }],
      ledger_fills: [{ k: "chk", t: "", w: 34, pin: true, chk: true }, { k: "trade_date", t: "美东交易日", w: 98, l: true }, { k: "time_hkt", t: "时间(香港)", w: 118, l: true }, { k: "symbol", t: "代码", w: 146, l: true }, { k: "side_zh", t: "方向", w: 58, l: true }, { k: "qty", t: "数量", w: 70 }, { k: "avg_price", t: "成交价", w: 82 }, { k: "amount_usd", t: "成交额", w: 102, absSort: true }, { k: "comm_usd", t: "佣金", w: 70, absSort: true }, { k: "reconcile_zh", t: "对账", w: 76, l: true }, { k: "position_status_zh", t: "状态", w: 106, l: true }, { k: "trader_name", t: "归属", w: 112, l: true }]
    };
    return { columns: fallback[pid] || [] };
  }

  function rtTargets(rt) {
    if (!rt) return [];
    return (rt.owner_targets && rt.owner_targets.length) ? rt.owner_targets : (rt.switch_targets || []);
  }

  function renderPnlTable(d, U) {
    var rows = (d && d.round_trips) || [];
    var selMap = selectedByTab.pnl || {};
    var allChk = rows.length > 0 && rows.every(function (rt) { return !!selMap[rt.round_trip_id]; });
    var schema = getSchemaFor("ledger_pnl");
    var tbl = U.renderDeskTableBlock({
      pageId: "ledger_pnl",
      theadId: "lg-pnl-thead",
      schema: schema,
      rows: rows,
      sort: sortByTab.pnl,
      tieKey: function (r) { return r.round_trip_id || ""; },
      chkAllHtml: '<input type="checkbox" class="dui-chk" data-sb-chk-all="pnl"' + (allChk ? " checked" : "") + ' title="全选">',
      emptyText: "当前筛选条件下暂无已实现平仓记录",
      rowAttr: function (rt) {
        var cls = "is-click" + (highlightSym && rt.symbol === highlightSym ? " is-marked" : "");
        return 'class="' + cls + '" data-lg-rt="' + U.esc(rt.round_trip_id) + '" data-tip="点击进入已实现详情页' + (ownersOn() ? "；右侧下拉可修改归属" : "") + '"';
      },
      renderCell: function (rt, col) {
        if (col.k === "chk") {
          var canChk = rtTargets(rt).length > 0;
          return { html: '<input type="checkbox" class="dui-chk" data-dui-stop="1" data-sb-chk-tab="pnl" data-sb-chk-id="' + U.esc(rt.round_trip_id) + '"' + (selMap[rt.round_trip_id] && canChk ? " checked" : "") + (canChk ? "" : " disabled") + ">" };
        }
        if (col.k === "seq") return { html: U.esc(String(rt.seq || "--")) };
        if (col.k === "trade_date") return { html: U.esc(rt.trade_date || "--") };
        if (col.k === "symbol") return { html: '<div class="dui-sym-main">' + U.esc(rt.symbol) + (rt.has_manual_match ? ' <span class="dui-badge is-ok" data-tip="含人工匹配">人工</span>' : "") + "</div>" + (rt.name_zh ? '<div class="dui-sym-sub">' + U.esc(rt.name_zh) + "</div>" : "") };
        if (col.k === "direction_zh") return { html: U.esc(rt.direction_zh || "--") };
        if (col.k === "qty") return { html: U.fmtQty(rt.qty) };
        if (col.k === "buy_avg_price") return { html: rt.buy_avg_price != null ? Number(rt.buy_avg_price).toFixed(2) : "--" };
        if (col.k === "sell_avg_price") return { html: rt.sell_avg_price != null ? Number(rt.sell_avg_price).toFixed(2) : "--" };
        if (col.k === "comm_usd") return { html: U.fmtNum(-Math.abs(rt.comm_usd || 0), true), cls: "dui-muted" };
        if (col.k === "net_pnl_usd") return { html: U.fmtNum(rt.net_pnl_usd, true), cls: U.pnlCls(rt.net_pnl_usd) };
        if (col.k === "trader_name") {
          var canEdit = rtTargets(rt).length > 0;
          return canEdit ? {
            html: U.ownerInlineSelect({
              people: d.people || [], value: rt.trader_id || "", fallbackName: rt.trader_name || rt.trader_id || "--",
              conflict: !!rt.owner_conflict, conflictTip: rt.conflict_reason,
              dataAttr: 'data-lg-owner-rt="' + U.esc(rt.round_trip_id) + '"', tip: rt.switch_targets && rt.switch_targets.length ? "修改此笔已实现归属" : "与其他行或持仓共用开仓单，修改前会列出一起变动的部分"
            })
          } : { html: U.esc(rt.trader_name || rt.trader_id || "--"), tip: "没有可改归属的开仓单" };
        }
        return { html: "" };
      }
    });
    return renderBatchBar("pnl", d, U) + tbl;
  }

  function renderPositionsTable(d, U) {
    var rows = (d && d.open_lots) || [];
    var selMap = selectedByTab.positions || {};
    var allChk = rows.length > 0 && rows.every(function (lot) { return !!selMap[lot.lot_key]; });
    var schema = getSchemaFor("ledger_pos");
    var tbl = U.renderDeskTableBlock({
      pageId: "ledger_pos",
      theadId: "lg-pos-thead",
      schema: schema,
      rows: rows,
      sort: sortByTab.positions,
      tieKey: function (r) { return r.lot_key || ""; },
      chkAllHtml: '<input type="checkbox" class="dui-chk" data-sb-chk-all="positions"' + (allChk ? " checked" : "") + ' title="全选">',
      emptyText: "当前无未实现持仓",
      rowAttr: function (lot) {
        var cls = "is-click" + (highlightSym && lot.symbol === highlightSym ? " is-marked" : "");
        return 'class="' + cls + '" data-lg-lot="' + U.esc(lot.lot_key) + '" data-tip="点击进入未实现持仓详情页' + (ownersOn() ? "；右侧下拉可直接修改归属" : "") + '"';
      },
      renderCell: function (lot, col) {
        if (col.k === "chk") {
          return { html: '<input type="checkbox" class="dui-chk" data-dui-stop="1" data-sb-chk-tab="positions" data-sb-chk-id="' + U.esc(lot.lot_key) + '"' + (selMap[lot.lot_key] ? " checked" : "") + ">" };
        }
        if (col.k === "symbol") return { html: '<div class="dui-sym-main">' + U.esc(lot.symbol) + "</div>" + (lot.name_zh ? '<div class="dui-sym-sub">' + U.esc(lot.name_zh) + "</div>" : "") };
        if (col.k === "direction_zh") return { html: U.esc(lot.direction_zh || "多") };
        if (col.k === "qty") return { html: U.fmtQty(lot.qty) };
        if (col.k === "cost_price") return { html: lot.cost_price != null ? Number(lot.cost_price).toFixed(2) : "--" };
        if (col.k === "market_price") return { html: lot.market_price != null ? Number(lot.market_price).toFixed(2) : "--" };
        if (col.k === "market_value_usd") return { html: U.fmtNum(lot.market_value_usd, false) };
        if (col.k === "unrealized_pnl_usd") return { html: U.fmtNum(lot.unrealized_pnl_usd, true), cls: U.pnlCls(lot.unrealized_pnl_usd) };
        if (col.k === "unrealized_pct") return { html: lot.unrealized_pct != null ? Number(lot.unrealized_pct).toFixed(2) + "%" : "--", cls: U.pnlCls(lot.unrealized_pct) };
        if (col.k === "trader_name") {
          return {
            html: U.ownerInlineSelect({
              people: d.people || [], value: lot.trader_id || "", fallbackName: lot.trader_name || lot.trader_id || "--",
              conflict: !!lot.owner_conflict, conflictTip: lot.conflict_reason,
              dataAttr: 'data-lg-owner-lot="' + U.esc(lot.lot_key) + '"', tip: "行内切换此持仓归属并同步明细账"
            })
          };
        }
        return { html: "" };
      }
    });
    return renderBatchBar("positions", d, U) + tbl;
  }

  function renderSymbolTab(d, U) {
    var rows = (d && d.by_symbol) || [];
    var schema = getSchemaFor("ledger_symbol");
    var chartHtml = U.symbolPnlChart({ rows: rows, mode: symChartMode, modeAttr: "data-lg-sym-mode" });
    var tbl = U.renderDeskTableBlock({
      pageId: "ledger_symbol",
      theadId: "lg-sym-thead",
      schema: schema,
      rows: rows,
      sort: sortByTab.symbol,
      tieKey: function (r) { return r.symbol || ""; },
      emptyText: "当前筛选条件下暂无个股盈亏数据",
      rowAttr: function (s) {
        return 'class="is-click" data-lg-sym-drill="' + U.esc(s.symbol || "") + '" data-tip="点击筛选该股已实现明细"';
      },
      renderCell: function (s, col) {
        var tot = s.total_pnl_usd != null ? s.total_pnl_usd : (Number(s.net_pnl_usd || 0) + Number(s.unrealized_pnl_usd || 0));
        if (col.k === "symbol") return { html: '<div class="dui-sym-main">' + U.esc(s.symbol) + "</div>" + (s.name_zh ? '<div class="dui-sym-sub">' + U.esc(s.name_zh) + "</div>" : "") };
        if (col.k === "closed_count") return { html: String(s.closed_count != null ? s.closed_count : (s.trade_count || 0)) };
        if (col.k === "win_rate_pct") return { html: s.win_rate_pct == null ? "--" : (Number(s.win_rate_pct).toFixed(1) + "%") };
        if (col.k === "gross_win_usd") return { html: Number(s.gross_win_usd || 0) > 0 ? U.fmtNum(s.gross_win_usd, true) : "--", cls: Number(s.gross_win_usd || 0) > 0 ? "dui-up" : "dui-muted" };
        if (col.k === "gross_loss_usd") return { html: Number(s.gross_loss_usd || 0) < 0 ? U.fmtNum(s.gross_loss_usd, true) : "--", cls: Number(s.gross_loss_usd || 0) < 0 ? "dui-down" : "dui-muted" };
        if (col.k === "borrow_fee_usd") return { html: Math.abs(Number(s.borrow_fee_usd || 0)) > 0.004 ? U.fmtNum(s.borrow_fee_usd, true) : "--", cls: Math.abs(Number(s.borrow_fee_usd || 0)) > 0.004 ? "dui-down" : "dui-muted" };
        if (col.k === "net_pnl_usd") return { html: U.fmtNum(s.net_pnl_usd || 0, true), cls: U.pnlCls(s.net_pnl_usd || 0) };
        if (col.k === "unrealized_pnl_usd") return { html: Math.abs(Number(s.unrealized_pnl_usd || 0)) > 0.004 ? U.fmtNum(s.unrealized_pnl_usd, true) : "--", cls: Math.abs(Number(s.unrealized_pnl_usd || 0)) > 0.004 ? U.pnlCls(s.unrealized_pnl_usd) : "dui-muted" };
        if (col.k === "total_pnl_usd") return { html: U.fmtNum(tot, true), cls: U.pnlCls(tot) };
        if (col.k === "owners_summary") return { html: '<span class="dui-muted">' + U.esc(s.owners_summary || "--") + "</span>" };
        return { html: "" };
      }
    });
    return chartHtml + tbl;
  }

  function renderFillsTable(d, U) {
    var fills = visibleFills();
    var selMap = selectedByTab.fills || {};
    var allChecked = fills.length > 0 && fills.every(function (f) { return !!selMap[f.order_key]; });
    var schema = getSchemaFor("ledger_fills");
    var tbl = U.renderDeskTableBlock({
      pageId: "ledger_fills",
      theadId: "lg-fills-thead",
      schema: schema,
      rows: fills,
      sort: sortByTab.fills,
      tieKey: function (r) { return r.order_key || ""; },
      chkAllHtml: '<input type="checkbox" class="dui-chk" data-sb-chk-all="fills"' + (allChecked ? " checked" : "") + ' title="全选">',
      emptyText: "当前筛选条件下暂无成交记录",
      rowAttr: function (f) {
        return 'class="is-click" data-lg-fill="' + U.esc(f.order_key) + '" data-tip="点击弹窗查看挂单拆单明细' + (ownersOn() ? "；右侧下拉可直接修改归属" : "") + '"';
      },
      renderCell: function (f, col) {
        if (col.k === "chk") {
          return { html: '<input type="checkbox" class="dui-chk" data-dui-stop="1" data-sb-chk-tab="fills" data-sb-chk-id="' + U.esc(f.order_key) + '"' + (selMap[f.order_key] ? " checked" : "") + ">" };
        }
        if (col.k === "trade_date") return { html: U.esc(f.trade_date || "--") };
        if (col.k === "time_hkt") return { html: U.esc(f.time_hkt || "--") };
        if (col.k === "symbol") return { html: '<div class="dui-sym-main">' + U.esc(f.symbol) + "</div>" + (f.name_zh ? '<div class="dui-sym-sub">' + U.esc(f.name_zh) + "</div>" : "") };
        if (col.k === "side_zh") return { html: '<span class="' + (f.side === "BOT" ? "dui-buy" : "dui-sell") + '">' + U.esc(f.side_zh || f.side) + "</span>" };
        if (col.k === "qty") return { html: U.fmtQty(f.qty) };
        if (col.k === "avg_price") return { html: f.avg_price != null ? Number(f.avg_price).toFixed(2) : "--" };
        if (col.k === "amount_usd") return { html: U.fmtNum(f.amount_usd, false) };
        if (col.k === "comm_usd") return { html: U.fmtNum(-Math.abs(f.comm_usd || 0), true), cls: "dui-muted" };
        if (col.k === "reconcile_zh") return { html: renderReconcileText(f, U) };
        if (col.k === "position_status_zh") return { html: renderStatusAction(f, U) };
        if (col.k === "trader_name") {
          var eids = f.exec_ids || [];
          return eids.length ? {
            html: U.ownerInlineSelect({
              people: d.people || [], value: f.trader_id || "", fallbackName: f.trader_name || f.trader_id || "--",
              conflict: !!f.owner_conflict, conflictTip: f.conflict_reason,
              dataAttr: 'data-lg-owner-fill="' + U.esc(f.order_key) + '"', tip: "行内修改本笔成交归属并同步报告与记账"
            })
          } : { html: U.esc(f.trader_name || f.trader_id || "--") };
        }
        return { html: "" };
      }
    });
    return renderBatchBar("fills", d, U) + tbl;
  }

  function renderDailyTab(d, U) {
    if (LS() && typeof LS().renderDailyTab === "function") {
      return LS().renderDailyTab(d, U, { chartMode: dailyChartMode, sort: sortByTab.daily });
    }
    var rows = (d && d.by_day) || [];
    return (U.dailyPnlChart ? U.dailyPnlChart({ rows: rows, mode: dailyChartMode, modeAttr: "data-lg-daily-mode" }) : "") +
      U.renderDeskTableBlock({ pageId: "ledger_daily", theadId: "lg-daily-thead", schema: getSchemaFor("ledger_daily"), rows: rows, sort: sortByTab.daily, emptyText: "当前筛选条件下暂无按日统计数据" });
  }

  function bindCurrentTable() {
    var pid = TAB_TO_PID[activeTab];
    var theadMap = { pnl: "lg-pnl-thead", daily: "lg-daily-thead", positions: "lg-pos-thead", symbol: "lg-sym-thead", fills: "lg-fills-thead" };
    if (!pid || !theadMap[activeTab]) return;
    if (LS()) {
      LS().bindTable(theadMap[activeTab], pid, sortByTab[activeTab], function (nextSort) {
        sortByTab[activeTab] = nextSort;
        paint();
      }, paint);
      return;
    }
    var thead = typeof document !== "undefined" && document.getElementById(theadMap[activeTab]);
    if (thead && root.DeskTable && root.DeskTable.bindHeaderInteractions) {
      root.DeskTable.bindHeaderInteractions(thead, { pageId: pid, schema: getSchemaFor(pid) });
    }
  }

  // 重画会换掉代码框：先记下焦点和光标，画完还回去，否则下一个字母会被全局搜索接走
  function keepSymFocus(host, draw) {
    var act = document.activeElement;
    var had = !!(act && act.hasAttribute && act.hasAttribute("data-sb-sym") && host.contains(act));
    var from = had ? act.selectionStart : 0, to = had ? act.selectionEnd : 0;
    draw();
    var next = had ? host.querySelector("[data-sb-sym]") : null;
    if (next) { next.focus({ preventScroll: true }); next.setSelectionRange(from, to); }
  }

  function paint() {
    if (symComposing) return; // 输入法拼写中不重画，拼完会重新加载
    var histEl = typeof document !== "undefined" && document.getElementById("history-panel");
    if (histEl) histEl.hidden = (activeTab !== "nav");
    var host = typeof document !== "undefined" && document.getElementById("ledger-root");
    var U = ui();
    if (!host || !U) return;

    if (detailView && subData && root.LedgerDetail) {
      var item = detailItem();
      if (item) {
        var lmHtml = (root.LedgerMatching && root.LedgerMatching.renderModalHtml) ? root.LedgerMatching.renderModalHtml(U, subData.people || []) : "";
        var modalHtml = lmHtml || (modalFill ? root.LedgerDetail.renderFillsModal(modalFill, U, subData.people || []) : "");
        host.innerHTML = root.LedgerDetail.renderDetailView({ kind: detailView.kind, item: item, people: subData.people || [] }) + modalHtml;
        return;
      }
      if (!loading) detailView = null;
    }

    var d = subData || {};
    var topHtml = renderTop(d, U);
    var bodyHtml = "";
    if (loadError) {
      bodyHtml = U.errorBlock({ message: loadError, retryAttr: 'data-sb-retry="1"' });
    } else if (loading && !subData) {
      bodyHtml = '<div class="dui-empty">加载中…</div>';
    } else if (activeTab === "best_time" && root.LedgerTimeView && root.LedgerTimeView.renderHtml) {
      bodyHtml = root.LedgerTimeView.renderHtml(paint, {
        embedded: true,
        trader: curOwner(),
        start: startDate,
        end: endDate,
        symbol: symbolFilter
      });
    } else if (activeTab === "daily") {
      bodyHtml = renderDailyTab(d, U);
    } else if (activeTab === "positions") {
      bodyHtml = renderPositionsTable(d, U);
    } else if (activeTab === "symbol") {
      bodyHtml = renderSymbolTab(d, U);
    } else if (activeTab === "fills") {
      bodyHtml = renderFillsTable(d, U);
    } else {
      bodyHtml = renderPnlTable(d, U);
    }

    var lmHtml2 = (root.LedgerMatching && root.LedgerMatching.renderModalHtml) ? root.LedgerMatching.renderModalHtml(U, d.people || []) : "";
    var modalHtml2 = lmHtml2 || ((modalFill && root.LedgerDetail) ? root.LedgerDetail.renderFillsModal(modalFill, U, d.people || []) : "");
    keepSymFocus(host, function () { host.innerHTML = topHtml + bodyHtml + modalHtml2; });
    bindCurrentTable();
    if (activeTab === "best_time" && root.LedgerTimeView && root.LedgerTimeView.afterMount) {
      root.LedgerTimeView.afterMount(host, paint);
    }
  }

  function submitOwnerTargets(targets, ownerId, keys, onDone) {
    function reload() { loadSubbook(); notifyOtherViews(); }
    root.OwnerChange.submit({
      apiJson: apiJson, toast: toast, onCancel: paint, onUndone: reload,
      onSaved: function (r) {
        if (typeof onDone === "function") onDone(r);
        // 详情页开着时，改后的行若被当前归属筛选挡住就放开筛选，避免跳回列表
        if (detailView && traderFilter !== "all" && traderFilter !== ownerId) traderFilter = "all";
        reload();
      }
    }, targets, ownerId, { keys: keys || [] });
  }

  function detailItem() {
    if (!detailView || !subData) return null;
    var realized = detailView.kind === "realized";
    var list = (realized ? subData.round_trips : subData.open_lots) || [];
    var prop = realized ? "round_trip_id" : "lot_key";
    var stable = realized ? root.OwnerChange.rowKey : root.OwnerChange.lotKey;
    return list.find(function (x) { return x[prop] === detailView.id; }) ||
      list.find(function (x) { return stable(x[prop]) === stable(detailView.id); }) || null;
  }

  function applyBatchOwner() {
    var reqTab = activeTab;
    var selMap = selectedByTab[reqTab] || {};
    var submittedKeys = [];
    var targets = [];
    if (reqTab === "pnl") {
      ((subData && subData.round_trips) || []).forEach(function (rt) {
        if (!selMap[rt.round_trip_id]) return;
        submittedKeys.push(rt.round_trip_id);
        rtTargets(rt).forEach(function (tg) { targets.push(tg); });
      });
    } else if (reqTab === "positions") {
      ((subData && subData.open_lots) || []).forEach(function (lot) {
        if (!selMap[lot.lot_key]) return;
        submittedKeys.push(lot.lot_key);
        if (lot.switch_targets && lot.switch_targets.length) lot.switch_targets.forEach(function (tg) { targets.push(tg); });
        else if (lot.contract_key || lot.symbol) targets.push({ kind: "pos", id: lot.contract_key || lot.symbol });
      });
    } else if (reqTab === "fills") {
      visibleFills().forEach(function (f) {
        if (!selMap[f.order_key]) return;
        submittedKeys.push(f.order_key);
        var ft = (f.switch_targets && f.switch_targets.length) ? f.switch_targets : (f.exec_ids || []).map(function (eid) { return { kind: "exec", id: eid }; });
        ft.forEach(function (tg) { targets.push(tg); });
      });
    }
    var scopeKeys = reqTab === "pnl" ? submittedKeys.map(root.OwnerChange.rowKey) : (reqTab === "positions" ? submittedKeys.map(root.OwnerChange.lotKey) : []);
    submitOwnerTargets(targets, batchOwnerId, scopeKeys, function () {
      var map = selectedByTab[reqTab];
      if (map) {
        submittedKeys.forEach(function (k) { delete map[k]; });
      }
    });
  }

  function detailScopeKeys() {
    if (!detailView) return [];
    return [detailView.kind === "realized" ? root.OwnerChange.rowKey(detailView.id) : root.OwnerChange.lotKey(detailView.id)];
  }

  function applyDetailOwnerChange(nextOwner) {
    var item = detailItem();
    if (!item || !nextOwner) return;
    var targets = detailView.kind === "realized" ? rtTargets(item) : ((item.switch_targets && item.switch_targets.length)
      ? item.switch_targets
      : ((item.contract_key || item.symbol) ? [{ kind: "pos", id: item.contract_key || item.symbol }] : []));
    submitOwnerTargets(targets, nextOwner, detailScopeKeys());
  }

  var detailEscReg = false, modalEscReg = false;
  function setDetailView(next) {
    detailView = next || null;
    if (detailView) {
      if (!detailEscReg && root.DeskCore && root.DeskCore.pushEsc) {
        detailEscReg = true;
        root.DeskCore.pushEsc("ledger-detail", function () { detailEscReg = false; detailView = null; paint(); });
      }
    } else if (detailEscReg) {
      detailEscReg = false;
      if (root.DeskCore && root.DeskCore.popEsc) root.DeskCore.popEsc("ledger-detail");
    }
  }
  function setModalFill(next) {
    modalFill = next || null;
    if (modalFill) {
      if (!modalEscReg && root.DeskCore && root.DeskCore.pushEsc) {
        modalEscReg = true;
        root.DeskCore.pushEsc("ledger-fills-modal", function () { modalEscReg = false; modalFill = null; paint(); });
      }
    } else if (modalEscReg) {
      modalEscReg = false;
      if (root.DeskCore && root.DeskCore.popEsc) root.DeskCore.popEsc("ledger-fills-modal");
    }
  }

  function bindHost(host) {
    if (bound) return;
    bound = true;
    host.addEventListener("click", function (ev) {
      var t = ev.target;
      if (!t || !t.closest) return;
      if (root.LedgerMatching && root.LedgerMatching.handleClick(t, { apiJson: apiJson, toast: toast, paint: paint, onSaved: function () { selectedByTab.fills = {}; loadSubbook(); notifyOtherViews(); } })) return;
      if (t.closest("[data-dui-stop]")) return;
      if (t.hasAttribute && t.hasAttribute("data-dui-mask")) { setModalFill(null); paint(); return; }
      if (t.closest("[data-dui-close]")) { setModalFill(null); paint(); return; }
      var openMatchBtn = t.closest("[data-ld-open-match]");
      if (openMatchBtn && root.LedgerMatching) {
        var curRt = detailView && subData && (subData.round_trips || []).find(function (x) { return x.round_trip_id === detailView.id; });
        root.LedgerMatching.open({ symbol: openMatchBtn.getAttribute("data-ld-open-match"), tradeDate: (curRt && curRt.trade_date) || "", defaultOwner: (curRt && curRt.trader_id) || "", people: (subData && subData.people) || [], ctx: { apiJson: apiJson, toast: toast, paint: paint, onSaved: function () { loadSubbook(); notifyOtherViews(); } } });
        return;
      }
      if (t.closest("[data-sb-batch-match]") && root.LedgerMatching) {
        var selF = visibleFills().filter(function (f) { return (selectedByTab.fills || {})[f.order_key]; });
        var syms = {}; selF.forEach(function (f) { syms[f.symbol] = true; });
        if (Object.keys(syms).length !== 1) { toast("请勾选同一标的的成交再发起人工匹配", "error"); return; }
        root.LedgerMatching.open({ symbol: selF[0].symbol, tradeDate: selF[0].trade_date || "", defaultOwner: selF[0].trader_id || "", preselectKeys: selF.map(function (f) { return f.order_key; }), people: (subData && subData.people) || [], ctx: { apiJson: apiJson, toast: toast, paint: paint, onSaved: function () { selectedByTab.fills = {}; loadSubbook(); notifyOtherViews(); } } });
        return;
      }
      if (t.closest("[data-sb-retry]")) { loadSubbook(); return; }
      if (t.closest("[data-ld-back]")) { setModalFill(null); setDetailView(null); paint(); return; }

      var colsBtn = t.closest("[data-lg-cols-btn]");
      if (colsBtn && LS()) {
        var pid = TAB_TO_PID[activeTab];
        if (pid) LS().openColsModal(pid, colsBtn, paint);
        return;
      }

      var symModeBtn = t.closest("[data-lg-sym-mode]");
      if (symModeBtn) { symChartMode = symModeBtn.getAttribute("data-lg-sym-mode") || "total"; paint(); return; }

      var dailyModeBtn = t.closest("[data-lg-daily-mode]");
      if (dailyModeBtn) { dailyChartMode = dailyModeBtn.getAttribute("data-lg-daily-mode") || "cum"; paint(); return; }

      var dayDrill = t.closest("[data-lg-day-drill]");
      if (dayDrill) {
        var dStr = (dayDrill.getAttribute("data-lg-day-drill") || "").trim();
        var clsCnt = Number(dayDrill.getAttribute("data-closed") || 0);
        if (dStr) { datePreset = "custom"; startDate = dStr; endDate = dStr; activeTab = clsCnt > 0 ? "pnl" : "fills"; subData = null; selectedByTab = { pnl: {}, positions: {}, fills: {} }; setModalFill(null); setDetailView(null); loadSubbook(); }
        return;
      }

      var symDrill = t.closest("[data-lg-sym-drill]");
      if (symDrill) {
        var exactSym = (symDrill.getAttribute("data-lg-sym-drill") || "").trim().toUpperCase();
        symbolFilter = exactSym ? ("=" + exactSym) : "";
        activeTab = "pnl";
        setModalFill(null);
        setDetailView(null);
        loadSubbook();
        return;
      }

      var jpRt = t.closest("[data-ld-jump-rt]");
      if (jpRt) { setModalFill(null); setDetailView(null); highlightSym = jpRt.getAttribute("data-ld-jump-rt") || ""; activeTab = "pnl"; paint(); return; }
      var jpPos = t.closest("[data-ld-jump-pos]");
      if (jpPos) { setModalFill(null); setDetailView(null); highlightSym = jpPos.getAttribute("data-ld-jump-pos") || ""; activeTab = "positions"; paint(); return; }

      var jumpSt = t.closest("[data-lg-jump-status]");
      if (jumpSt) {
        ev.stopPropagation();
        highlightSym = jumpSt.getAttribute("data-sym") || "";
        activeTab = jumpSt.getAttribute("data-lg-jump-status") || "pnl";
        setModalFill(null);
        setDetailView(null);
        paint();
        return;
      }

      var tabBtn = t.closest("[data-lg-tab]");
      if (tabBtn) {
        setModalFill(null);
        setDetailView(null);
        highlightSym = "";
        activeTab = tabBtn.getAttribute("data-lg-tab") || "pnl";
        paint();
        return;
      }

      var basisBtn = t.closest("[data-lt-basis]");
      if (basisBtn && root.LedgerTimeView && root.LedgerTimeView.setBasis) {
        root.LedgerTimeView.setBasis(basisBtn.getAttribute("data-lt-basis"), paint);
        return;
      }

      var preBtn = t.closest("[data-sb-preset]");
      if (preBtn) {
        var nextPre = preBtn.getAttribute("data-sb-preset") || "month";
        datePreset = nextPre;
        if (nextPre === "custom") { paint(); return; }
        var U = ui();
        if (nextPre === "all") {
          startDate = (subData && subData.earliest_date) || "2020-01-01";
          endDate = (subData && subData.cutoff_date) || "";
        } else if (U) {
          var rng = U.computeDatePreset(nextPre, (subData && subData.cutoff_date) || "");
          startDate = rng.start;
          endDate = rng.end;
        }
        loadSubbook();
        return;
      }

      if (t.closest("[data-sb-reset]")) {
        datePreset = "month"; startDate = ""; endDate = ""; sessionFilter = "all";
        timeFrom = ""; timeTo = ""; symbolFilter = ""; traderFilter = "all"; highlightSym = "";
        selectedByTab = { pnl: {}, positions: {}, fills: {} };
        loadSubbook();
        return;
      }

      if (t.closest("[data-sb-sync]")) {
        if (syncing) return;
        syncing = true; paint();
        apiJson("/api/ledger/sync-fills", { method: "POST" }).finally(function () {
          syncing = false; toast("已同步当前会话成交"); loadSubbook(); notifyOtherViews();
        });
        return;
      }

      if (t.closest("[data-sb-sync-flex]")) {
        if (flexSyncing) return;
        flexSyncing = true; paint();
        apiJson("/api/ledger/sync-flex", { method: "POST" }).then(function (r) {
          toast((r && r.ok) ? "Flex 对账单已同步" : ((r && r.error) || "Flex 同步失败"), (r && r.ok) ? "info" : "error");
        }).finally(function () { flexSyncing = false; loadSubbook(); notifyOtherViews(); });
        return;
      }

      if (t.closest("[data-sb-batch-clear]")) { selectedByTab[activeTab] = {}; paint(); return; }
      if (t.closest("[data-sb-batch-apply]")) { applyBatchOwner(); return; }

      var loRow = t.closest("[data-ld-open-order]");
      if (loRow && detailView && subData) {
        var okey = loRow.getAttribute("data-ld-open-order");
        var list = detailView.kind === "realized" ? (subData.round_trips || []) : (subData.open_lots || []);
        var keyProp = detailView.kind === "realized" ? "round_trip_id" : "lot_key";
        var curItem = list.find(function (x) { return x[keyProp] === detailView.id; });
        var foundLo = curItem && (curItem.linked_orders || []).find(function (x) { return x.order_key === okey; });
        if (foundLo) { setModalFill(foundLo); paint(); }
        return;
      }

      var rtRow = t.closest("[data-lg-rt]");
      if (rtRow) { setDetailView({ kind: "realized", id: rtRow.getAttribute("data-lg-rt") || "" }); paint(); return; }
      var lotRow = t.closest("[data-lg-lot]");
      if (lotRow) { setDetailView({ kind: "unrealized", id: lotRow.getAttribute("data-lg-lot") || "" }); paint(); return; }

      var fillRow = t.closest("[data-lg-fill]");
      if (fillRow) {
        var fk = fillRow.getAttribute("data-lg-fill");
        var foundFill = visibleFills().find(function (x) { return x.order_key === fk; });
        if (foundFill) { setModalFill(foundFill); paint(); }
      }
    });

    host.addEventListener("change", function (ev) {
      var t = ev.target;
      if (!t || !t.getAttribute) return;
      if (root.LedgerMatching && root.LedgerMatching.handleChange(t, { paint: paint })) return;
      if (t.hasAttribute("data-sb-chk-all")) {
        var tab = t.getAttribute("data-sb-chk-all");
        if (tab === "1") tab = "fills";
        var on = !!t.checked;
        var map = selectedByTab[tab] || (selectedByTab[tab] = {});
        if (tab === "pnl") {
          ((subData && subData.round_trips) || []).forEach(function (r) { if (on) map[r.round_trip_id] = true; else delete map[r.round_trip_id]; });
        } else if (tab === "positions") {
          ((subData && subData.open_lots) || []).forEach(function (l) { if (on) map[l.lot_key] = true; else delete map[l.lot_key]; });
        } else {
          visibleFills().forEach(function (f) { if (on) map[f.order_key] = true; else delete map[f.order_key]; });
        }
        paint();
        return;
      }
      if (t.hasAttribute("data-sb-chk-id") || t.hasAttribute("data-sb-chk")) {
        var chkTab = t.getAttribute("data-sb-chk-tab") || "fills";
        var cid = t.getAttribute("data-sb-chk-id") || t.getAttribute("data-sb-chk");
        var m = selectedByTab[chkTab] || (selectedByTab[chkTab] = {});
        if (t.checked) m[cid] = true; else delete m[cid];
        paint();
        return;
      }
      if (t.hasAttribute("data-sb-owner")) {
        traderFilter = t.value || "all";
        selectedByTab = { pnl: {}, positions: {}, fills: {} };
        loadSubbook();
        return;
      }
      if (t.hasAttribute("data-sb-batch-sel")) { batchOwnerId = t.value || ""; return; }
      if (t.hasAttribute("data-sb-session")) { sessionFilter = t.value || "all"; paint(); return; }
      if (t.id === "lg-start") { datePreset = "custom"; startDate = t.value || ""; loadSubbook(); return; }
      if (t.id === "lg-end") { datePreset = "custom"; endDate = t.value || ""; loadSubbook(); return; }
      if (t.id === "lg-tfrom") { timeFrom = t.value || ""; paint(); return; }
      if (t.id === "lg-tto") { timeTo = t.value || ""; paint(); return; }
      if (t.hasAttribute("data-ld-owner")) { applyDetailOwnerChange(t.value || ""); return; }
      if (t.hasAttribute("data-lg-owner-rt")) {
        var rtid = t.getAttribute("data-lg-owner-rt");
        var rt = ((subData && subData.round_trips) || []).find(function (x) { return x.round_trip_id === rtid; });
        submitOwnerTargets(rtTargets(rt), t.value || "", [root.OwnerChange.rowKey(rtid)]);
        return;
      }
      if (t.hasAttribute("data-lg-owner-lot")) {
        var lid = t.getAttribute("data-lg-owner-lot");
        var lot = ((subData && subData.open_lots) || []).find(function (x) { return x.lot_key === lid; });
        var lotTargets = lot ? ((lot.switch_targets && lot.switch_targets.length) ? lot.switch_targets : ((lot.contract_key || lot.symbol) ? [{ kind: "pos", id: lot.contract_key || lot.symbol }] : [])) : [];
        submitOwnerTargets(lotTargets, t.value || "", [root.OwnerChange.lotKey(lid)]);
        return;
      }
      if (t.hasAttribute("data-lg-owner-fill")) {
        var ok = t.getAttribute("data-lg-owner-fill");
        var fl = visibleFills().find(function (x) { return x.order_key === ok; });
        var fTargets = fl ? ((fl.switch_targets && fl.switch_targets.length) ? fl.switch_targets : (fl.exec_ids || []).map(function (eid) { return { kind: "exec", id: eid }; })) : [];
        submitOwnerTargets(fTargets, t.value || "");
        return;
      }
      if (t.hasAttribute("data-ld-linked-owner")) {
        var legKind = t.getAttribute("data-ld-leg-kind") || "exec", eids = String(t.getAttribute("data-ld-linked-owner") || "").split(",").filter(Boolean), nv = t.value || "";
        submitOwnerTargets(eids.map(function (eid) { return { kind: legKind, id: eid }; }), nv, detailScopeKeys());
        return;
      }
      if (t.hasAttribute("data-ld-exec-owner")) {
        var ids1 = String(t.getAttribute("data-ld-exec-owner") || "").split(",").filter(Boolean), ekind = t.getAttribute("data-ld-exec-kind") || "exec", nextV = t.value || "";
        if (ids1.length) submitOwnerTargets(ids1.map(function (x) { return { kind: ekind, id: x }; }), nextV, detailScopeKeys(), function () {
          if (modalFill && root.LedgerDetail && root.LedgerDetail.applyModalOwnerLocal) root.LedgerDetail.applyModalOwnerLocal(modalFill, ekind, ids1, nextV, (subData && subData.people) || []);
        });
      }
    });

    function onSymInput(ev) {
      var t = ev.target;
      if (!t || !t.hasAttribute || !t.hasAttribute("data-sb-sym")) return;
      symComposing = ev.type === "compositionstart" || (ev.type === "input" && !!ev.isComposing);
      clearTimeout(symTimer);
      if (!symComposing) {
        symbolFilter = (t.value || "").trim().toUpperCase();
        symTimer = setTimeout(loadSubbook, 220);
      }
    }
    ["input", "compositionstart", "compositionend"].forEach(function (type) { host.addEventListener(type, onSymInput); });
  }

  function applyHashTab() {
    var h = (root.location && root.location.hash) || "";
    if (h.indexOf("tab=fills") >= 0) activeTab = "fills";
    else if (h.indexOf("tab=daily") >= 0) activeTab = "daily";
    else if (h.indexOf("tab=symbol") >= 0) activeTab = "symbol";
    else if (h.indexOf("tab=best_time") >= 0) activeTab = "best_time";
    else if (h.indexOf("tab=positions") >= 0 || h.indexOf("tab=lots") >= 0) activeTab = "positions";
    else if (h === "#returns" || h.indexOf("tab=pnl") >= 0) activeTab = "pnl";
  }

  function openWithFilter(opts) {
    var o = opts || {};
    if (o.fromQuery && typeof URLSearchParams === "function") {
      var sp = new URLSearchParams(o.fromQuery);
      o = {
        preset: sp.get("preset") || "",
        start: sp.get("start") || "",
        end: sp.get("end") || "",
        session: sp.get("session") || "all",
        timeFrom: sp.get("time_from") || "",
        timeTo: sp.get("time_to") || "",
        trader: sp.get("trader") || "all",
        symbol: sp.get("symbol") || "",
        skipHashWrite: o.skipHashWrite
      };
    }
    setModalFill(null);
    setDetailView(null);
    activeTab = "fills";
    if (o.preset) datePreset = o.preset;
    if (o.start !== undefined && o.start !== "") startDate = o.start;
    if (o.end !== undefined && o.end !== "") endDate = o.end;
    if (o.session) sessionFilter = o.session;
    if (o.timeFrom !== undefined) timeFrom = o.timeFrom || "";
    if (o.timeTo !== undefined) timeTo = o.timeTo || "";
    if (o.trader) traderFilter = o.trader;
    if (o.symbol !== undefined) symbolFilter = o.symbol || "";
    if (!o.skipHashWrite && root.location) root.location.hash = "#returns?tab=fills";
    return loadSubbook();
  }

  function boot() {
    var host = typeof document !== "undefined" && document.getElementById("ledger-root");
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
      setModalFill(null);
      setDetailView(null);
      if (h.indexOf("#returns") === 0) {
        applyHashTab();
        loadSubbook();
      } else if (h.indexOf("#trades") !== 0) {
        paint();
      }
    });
  }

  function setViewFilter(p) {
    var o = p || {};
    if (o.tab && ["pnl", "daily", "positions", "symbol", "fills", "best_time"].indexOf(o.tab) >= 0) activeTab = o.tab;
    if (o.preset && ["today", "month", "quarter", "all", "custom"].indexOf(o.preset) >= 0) {
      datePreset = o.preset;
      var U = ui();
      if (o.preset === "all") {
        startDate = (subData && subData.earliest_date) || "2020-01-01";
        endDate = (subData && subData.cutoff_date) || "";
      } else if (o.preset !== "custom" && U && typeof U.computeDatePreset === "function") {
        var rng = U.computeDatePreset(o.preset, (subData && subData.cutoff_date) || "");
        startDate = rng.start;
        endDate = rng.end;
      }
    }
    if (o.start !== undefined) startDate = String(o.start || "");
    if (o.end !== undefined) endDate = String(o.end || "");
    if (o.session && ["all", "pre", "open_1h", "midday", "power_hour", "after", "overnight"].indexOf(o.session) >= 0) {
      sessionFilter = o.session;
    }
    if (o.trader !== undefined) traderFilter = String(o.trader || "all");
    if (o.symbol !== undefined) symbolFilter = String(o.symbol || "");
    if (o.chart_mode === "total" || o.chart_mode === "realized") symChartMode = o.chart_mode;
    if (o.chart_mode === "cum" || o.chart_mode === "daily") dailyChartMode = o.chart_mode;
    return loadSubbook();
  }

  function inspectDeep(p) {
    var o = p || {};
    if (o.clear) {
      datePreset = "month"; startDate = ""; endDate = ""; sessionFilter = "all";
      timeFrom = ""; timeTo = ""; symbolFilter = ""; traderFilter = "all"; highlightSym = "";
      setModalFill(null); setDetailView(null);
      selectedByTab = { pnl: {}, positions: {}, fills: {} };
      loadSubbook();
      return { ok: true, cleared: true };
    }
    if (o.back) {
      setModalFill(null);
      setDetailView(null);
      paint();
      return { ok: true, back: true };
    }
    if (o.drill_symbol) {
      var exactSym = String(o.drill_symbol).trim().toUpperCase();
      symbolFilter = exactSym ? ("=" + exactSym) : "";
      activeTab = "pnl";
      setModalFill(null);
      setDetailView(null);
      loadSubbook();
      return { ok: true, drill_symbol: exactSym };
    }
    if (o.time_basis === "entry" || o.time_basis === "exit") {
      activeTab = "best_time";
      if (root.LedgerTimeView && typeof root.LedgerTimeView.setBasis === "function") {
        root.LedgerTimeView.setBasis(o.time_basis, paint);
      } else {
        paint();
      }
      return { ok: true, time_basis: o.time_basis };
    }
    if (o.column) {
      var dir = o.direction || "desc";
      var dirVal = dir === "asc" ? 1 : (dir === "desc" ? -1 : 0);
      sortByTab[activeTab] = { key: dirVal ? String(o.column) : "", dir: dirVal, mode: "val" };
      paint();
      return { ok: true, tab: activeTab, column: dirVal ? String(o.column) : "", direction: dir };
    }
    if (o.open_modal && LS() && typeof LS().openColsModal === "function") {
      var pid = TAB_TO_PID[activeTab];
      if (pid) {
        var anchor = typeof document !== "undefined" && document.querySelector ? document.querySelector("[data-lg-cols-btn]") : null;
        LS().openColsModal(pid, anchor, paint);
        return { ok: true, open_modal: true, pageId: pid };
      }
    }
    paint();
    return { ok: true };
  }

  root.LedgerPage = { refresh: loadSubbook, boot: boot, openWithFilter: openWithFilter, setViewFilter: setViewFilter, inspectDeep: inspectDeep };
  root.LedgerBoard = { load: loadSubbook, refresh: loadSubbook };
  if (typeof document !== "undefined") {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
    else boot();
  }
})(typeof window !== "undefined" ? window : globalThis);
