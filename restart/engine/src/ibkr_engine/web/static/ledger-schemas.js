/* 报告与记账统一 DeskTable 列定义与跨页渲染辅助（window.LedgerSchemas）。 */
(function (root) {
  "use strict";

  function byNo(r) { return root.DeskTable.rowNum(r.no); }

  var SCHEMAS = {
    ledger_pnl: {
      columns: [
        { k: "no", t: "编号", w: 76, l: true, pin: true, stk: 1, group: "基础", sort: byNo },
        { k: "chk", t: "", w: 34, pin: true, chk: true, group: "选择" },
        { k: "trade_date", t: "日期", w: 112, l: true, group: "基础", sort: function (r) { return r.trade_date || ""; } },
        { k: "symbol", t: "股票", w: 146, l: true, group: "基础", sort: function (r) { return r.symbol || ""; } },
        { k: "direction_zh", t: "方向", w: 58, l: true, group: "基础", sort: function (r) { return r.direction_zh || ""; } },
        { k: "qty", t: "数量", w: 72, group: "成交", sort: function (r) { return Number(r.qty || 0); } },
        { k: "buy_avg_price", t: "买均价", w: 84, group: "成交", sort: function (r) { return Number(r.buy_avg_price || 0); } },
        { k: "sell_avg_price", t: "卖均价", w: 84, group: "成交", sort: function (r) { return Number(r.sell_avg_price || 0); } },
        { k: "comm_usd", t: "佣金", w: 74, absSort: true, group: "盈亏", sort: function (r) { return -Math.abs(Number(r.comm_usd || 0)); } },
        { k: "net_pnl_usd", t: "净盈亏", w: 100, absSort: true, group: "盈亏", sort: function (r) { return Number(r.net_pnl_usd || 0); } },
        { k: "trader_name", t: "归属", w: 112, l: true, group: "归属", sort: function (r) { return r.trader_name || r.trader_id || ""; } }
      ]
    },
    ledger_daily: {
      columns: [
        { k: "no", t: "编号", w: 76, l: true, pin: true, stk: 1, group: "基础", sort: byNo },
        { k: "trade_date", t: "日期", w: 112, l: true, pin: true, group: "基础", sort: function (r) { return r.trade_date || ""; } },
        { k: "order_count", t: "成交单数", w: 84, group: "统计", sort: function (r) { return Number(r.order_count || 0); } },
        { k: "closed_count", t: "平仓笔数", w: 84, group: "统计", sort: function (r) { return Number(r.closed_count || 0); } },
        { k: "total_qty", t: "股数", w: 88, group: "成交", sort: function (r) { return Number(r.total_qty || 0); } },
        { k: "total_notional_usd", t: "成交额", w: 112, group: "成交", sort: function (r) { return Number(r.total_notional_usd || 0); } },
        { k: "comm_usd", t: "佣金", w: 80, absSort: true, group: "盈亏", sort: function (r) { return -Math.abs(Number(r.comm_usd || 0)); } },
        { k: "net_pnl_usd", t: "当日盈亏", w: 104, absSort: true, group: "盈亏", sort: function (r) { return Number(r.net_pnl_usd || 0); } },
        { k: "cum_net_pnl_usd", t: "累计盈亏", w: 104, absSort: true, group: "盈亏", sort: function (r) { return Number(r.cum_net_pnl_usd || 0); } },
        { k: "symbols_summary", t: "交易股票", w: 190, l: true, group: "标的", sort: function (r) { return r.symbols_summary || ""; } }
      ]
    },
    ledger_pos: {
      columns: [
        { k: "no", t: "编号", w: 76, l: true, pin: true, stk: 1, group: "基础", sort: byNo },
        { k: "chk", t: "", w: 34, pin: true, chk: true, group: "选择" },
        { k: "symbol", t: "股票", w: 146, l: true, group: "基础", sort: function (r) { return r.symbol || ""; } },
        { k: "direction_zh", t: "方向", w: 58, l: true, group: "基础", sort: function (r) { return r.direction_zh || ""; } },
        { k: "qty", t: "数量", w: 72, group: "持仓", sort: function (r) { return Number(r.qty || 0); } },
        { k: "cost_price", t: "成本价", w: 84, group: "持仓", sort: function (r) { return Number(r.cost_price || 0); } },
        { k: "market_price", t: "现价", w: 84, group: "持仓", sort: function (r) { return Number(r.market_price || 0); } },
        { k: "market_value_usd", t: "市值", w: 102, absSort: true, group: "持仓", sort: function (r) { return Number(r.market_value_usd || 0); } },
        { k: "unrealized_pnl_usd", t: "浮动盈亏", w: 100, absSort: true, group: "盈亏", sort: function (r) { return Number(r.unrealized_pnl_usd || 0); } },
        { k: "unrealized_pct", t: "浮盈%", w: 82, absSort: true, group: "盈亏", sort: function (r) { return Number(r.unrealized_pct || 0); } },
        { k: "trader_name", t: "归属", w: 112, l: true, group: "归属", sort: function (r) { return r.trader_name || r.trader_id || ""; } }
      ]
    },
    ledger_symbol: {
      columns: [
        { k: "no", t: "编号", w: 76, l: true, pin: true, stk: 1, group: "基础", sort: byNo },
        { k: "symbol", t: "股票", w: 146, l: true, pin: true, group: "基础", sort: function (r) { return r.symbol || ""; } },
        { k: "closed_count", t: "笔数", w: 68, group: "统计", sort: function (r) { return Number(r.closed_count != null ? r.closed_count : (r.trade_count || 0)); } },
        { k: "win_rate_pct", t: "胜率", w: 74, group: "统计", sort: function (r) { return r.win_rate_pct == null ? -1 : Number(r.win_rate_pct); } },
        { k: "gross_win_usd", t: "总盈利", w: 96, group: "盈亏", sort: function (r) { return Number(r.gross_win_usd || 0); } },
        { k: "gross_loss_usd", t: "总亏损", w: 96, absSort: true, group: "盈亏", sort: function (r) { return Number(r.gross_loss_usd || 0); } },
        { k: "borrow_fee_usd", t: "借券费", w: 82, absSort: true, group: "盈亏", sort: function (r) { return Number(r.borrow_fee_usd || 0); } },
        { k: "net_pnl_usd", t: "已实现", w: 98, absSort: true, group: "盈亏", sort: function (r) { return Number(r.net_pnl_usd || 0); } },
        { k: "unrealized_pnl_usd", t: "未实现", w: 96, absSort: true, group: "盈亏", sort: function (r) { return Number(r.unrealized_pnl_usd || 0); } },
        { k: "total_pnl_usd", t: "总盈亏", w: 102, absSort: true, group: "盈亏", sort: function (r) { return Number(r.total_pnl_usd != null ? r.total_pnl_usd : (Number(r.net_pnl_usd || 0) + Number(r.unrealized_pnl_usd || 0))); } },
        { k: "owners_summary", t: "归属分布", w: 184, l: true, group: "归属", sort: function (r) { return r.owners_summary || ""; } }
      ]
    },
    ledger_fills: {
      columns: [
        { k: "no", t: "编号", w: 76, l: true, pin: true, stk: 1, group: "基础", sort: byNo },
        { k: "chk", t: "", w: 34, pin: true, chk: true, group: "选择" },
        { k: "trade_date", t: "美东交易日", w: 112, l: true, group: "时间", sort: function (r) { return r.trade_date || ""; } },
        { k: "time_hkt", t: "时间(香港)", w: 118, l: true, group: "时间", sort: function (r) { return r.sort_ts || r.time_hkt || ""; } },
        { k: "symbol", t: "代码", w: 146, l: true, group: "基础", sort: function (r) { return r.symbol || ""; } },
        { k: "side_zh", t: "方向", w: 58, l: true, group: "基础", sort: function (r) { return r.side_zh || ""; } },
        { k: "qty", t: "数量", w: 70, group: "成交", sort: function (r) { return Number(r.qty || 0); } },
        { k: "avg_price", t: "成交价", w: 82, group: "成交", sort: function (r) { return Number(r.avg_price || 0); } },
        { k: "amount_usd", t: "成交额", w: 102, absSort: true, group: "成交", sort: function (r) { return Number(r.amount_usd || 0); } },
        { k: "comm_usd", t: "佣金", w: 70, absSort: true, group: "成交", sort: function (r) { return -Math.abs(Number(r.comm_usd || 0)); } },
        { k: "reconcile_zh", t: "对账", w: 76, l: true, group: "状态", sort: function (r) { return r.reconcile_zh || ""; } },
        { k: "position_status_zh", t: "状态", w: 106, l: true, group: "状态", sort: function (r) { return r.position_status_zh || ""; } },
        { k: "trader_name", t: "归属", w: 112, l: true, group: "归属", sort: function (r) { return r.trader_name || r.trader_id || ""; } }
      ]
    },
    bk_journal: {
      columns: [
        { k: "no", t: "编号", w: 76, l: true, pin: true, stk: 1, group: "基础", sort: byNo },
        { k: "chk", t: "", w: 34, pin: true, chk: true, group: "选择" },
        { k: "entry_date", t: "日期", w: 112, l: true, group: "基础", sort: function (r) { return r.entry_date || ""; } },
        { k: "kind_zh", t: "科目/类型", w: 162, l: true, group: "基础", sort: function (r) { return (r.kind_zh || "") + (r.category || ""); } },
        { k: "symbol", t: "代码", w: 76, l: true, group: "基础", sort: function (r) { return r.symbol || ""; } },
        { k: "raw_amount", t: "原币", w: 110, absSort: true, group: "金额", sort: function (r) { return Number(r.raw_amount || 0); } },
        { k: "amount_usd", t: "折算", w: 102, absSort: true, group: "金额", sort: function (r) { return Number(r.amount_usd || 0); } },
        { k: "note", t: "备注", w: 220, l: true, group: "备注", sort: function (r) { return r.note || ""; } },
        { k: "person_name", t: "归属", w: 112, l: true, group: "归属", sort: function (r) { return r.person_name || r.person_id || ""; } },
        { k: "act", t: "操作", w: 62, group: "操作" }
      ]
    },
    auto_trade: {
      since: "num",
      columns: [
        { k: "num", t: "编号", w: 70, l: true, pin: true, stk: 1, group: "基础", sort: function (r) { return r.num; } },
        { k: "symbol", t: "标的", w: 80, l: true, group: "基础", sort: function (r) { return r.symbol; } },
        { k: "strategy", t: "策略", w: 78, l: true, group: "基础", sort: function (r) { return r.strategy; } },
        { k: "state", t: "状态", w: 78, l: true, group: "基础", sort: function (r) { return r.state; } },
        { k: "net", t: "盈亏", w: 92, group: "结果" },
        { k: "times", t: "次数", w: 60, group: "结果" },
        { k: "left", t: "剩余", w: 80, group: "时间", sort: function (r) { return r.state === "进行中" ? r.end_ts : 0; } },
        { k: "day", t: "日期", w: 72, group: "时间", sort: function (r) { return r.start_ts; } },
        { k: "start", t: "开始", w: 70, group: "时间", sort: function (r) { return r.start_ts; } },
        { k: "end", t: "截止", w: 112, group: "时间", sort: function (r) { return r.end_ts; } },
        { k: "low", t: "最低", w: 84, group: "价格", sort: function (r) { return r.low; } },
        { k: "high", t: "最高", w: 84, group: "价格", sort: function (r) { return r.high; } },
        { k: "last", t: "现价", w: 84, group: "价格" },
        { k: "pos", t: "位置", w: 118, l: true, group: "价格" },
        { k: "live", t: "类型", w: 70, l: true, group: "基础", sort: function (r) { return r.live; } }
      ]
    }
  };

  /* 分账关着时，表里不出现归属列；只为批量改归属而设的勾选列也一起去掉（成交明细的勾选还要用于人工匹配）。 */
  var OWNER_COLS = { trader_name: 1, person_name: 1, owners_summary: 1 };
  if (root.featureOn && !root.featureOn("owners")) {
    Object.keys(SCHEMAS).forEach(function (pid) {
      SCHEMAS[pid].columns = SCHEMAS[pid].columns.filter(function (c) {
        return !OWNER_COLS[c.k] && !(c.chk && pid !== "ledger_fills");
      });
    });
  }

  function registerAll() {
    var DT = root.DeskTable;
    if (!DT || typeof DT.register !== "function") return;
    Object.keys(SCHEMAS).forEach(function (pid) { DT.register(pid, SCHEMAS[pid]); });
  }

  function getSchema(pageId) { return SCHEMAS[pageId] || { columns: [] }; }

  function bindTable(theadId, pageId, sortState, onSort, onChange) {
    var DT = root.DeskTable;
    var thead = typeof document !== "undefined" && document.getElementById(theadId);
    if (!DT || !thead || typeof DT.bindHeaderInteractions !== "function") return;
    var schema = getSchema(pageId);
    DT.bindHeaderInteractions(thead, {
      pageId: pageId,
      schema: schema,
      onChange: function () { if (typeof onChange === "function") onChange(); },
      onSort: function (colKey) {
        var col = (schema.columns || []).find(function (c) { return c.k === colKey; });
        if (!col || col.chk || col.k === "act") return;
        var next = DT.nextSortState(sortState, colKey, {
          allowAbs: !!col.absSort,
          allowReset: true,
          firstDir: col.l ? 1 : -1
        });
        if (typeof onSort === "function") onSort(next);
      }
    });
  }

  function openColsModal(pageId, anchorEl, onChange, onExportCsv) {
    var DT = root.DeskTable;
    if (!DT || typeof DT.openConfigModal !== "function") return;
    DT.openConfigModal({
      pageId: pageId,
      schema: getSchema(pageId),
      anchor: anchorEl || null,
      onChange: function () { if (typeof onChange === "function") onChange(); },
      onExportCsv: onExportCsv || null
    });
  }

  function renderDailyTab(d, U, opts) {
    var o = opts || {};
    var rows = (d && d.by_day) || [];
    var dt = (d && d.daily_totals) || null;
    var schema = getSchema("ledger_daily");
    var chartHtml = U.dailyPnlChart({ rows: o.chartMode === "net" && root.DeskBooksOverview ? root.DeskBooksOverview.netRows(o.start, o.end, o.repaint) : rows, mode: o.chartMode || "cum", modeAttr: "data-lg-daily-mode" });
    var totOrders = 0, totClosed = 0, totQty = 0, totNot = 0, totComm = 0, totPnl = 0, totCum = 0, uniqSyms = 0, daysCnt = rows.length;
    if (dt && dt.active_days != null) {
      daysCnt = Number(dt.active_days || rows.length);
      totOrders = Number(dt.order_count || 0);
      totClosed = Number(dt.closed_count || 0);
      totQty = Number(dt.total_qty || 0);
      totNot = Number(dt.total_notional_usd || 0);
      totComm = Math.abs(Number(dt.comm_usd || 0));
      totPnl = Number(dt.net_pnl_usd || 0);
      totCum = Number(dt.cum_net_pnl_usd != null ? dt.cum_net_pnl_usd : totPnl);
      uniqSyms = Number(dt.symbol_count || 0);
    } else {
      var symSet = {};
      rows.forEach(function (r) {
        totOrders += Number(r.order_count || 0);
        totClosed += Number(r.closed_count || 0);
        totQty += Number(r.total_qty || 0);
        totNot += Number(r.total_notional_usd || 0);
        totComm += Math.abs(Number(r.comm_usd || 0));
        totPnl += Number(r.net_pnl_usd || 0);
        (r.symbols || []).forEach(function (s) { if (s) symSet[s] = true; });
      });
      totCum = totPnl;
      uniqSyms = Object.keys(symSet).length;
    }
    var tbl = U.renderDeskTableBlock({
      pageId: "ledger_daily",
      theadId: "lg-daily-thead",
      schema: schema,
      rows: rows,
      sort: o.sort || { key: "", dir: 0, mode: "val" },
      tieKey: function (r) { return r.trade_date || ""; },
      emptyText: "当前筛选条件下暂无按日统计数据",
      rowAttr: function (r) {
        return 'class="is-click" data-lg-day-drill="' + U.esc(r.trade_date || "") +
          '" data-closed="' + String(Number(r.closed_count || 0)) +
          '" data-tip="点击查看 ' + U.esc(r.trade_date || "") + ' 当日交易明细"';
      },
      renderCell: function (r, col) {
        if (col.k === "trade_date") return { html: U.esc(r.trade_date || "--"), cls: "dui-sym-main" };
        if (col.k === "order_count") return { html: String(r.order_count || 0), tip: "底层拆单成交 " + String(r.raw_fill_count || r.order_count || 0) + " 笔" };
        if (col.k === "closed_count") return { html: String(r.closed_count || 0), cls: Number(r.closed_count || 0) ? "" : "dui-muted" };
        if (col.k === "total_qty") return { html: U.fmtQty(r.total_qty || 0), tip: "买 " + U.fmtQty(r.buy_qty || 0) + " / 卖 " + U.fmtQty(r.sell_qty || 0) };
        if (col.k === "total_notional_usd") return { html: U.fmtNum(r.total_notional_usd || 0, false), tip: "买 " + U.fmtNum(r.buy_notional_usd || 0, false) + " / 卖 " + U.fmtNum(r.sell_notional_usd || 0, false) };
        if (col.k === "comm_usd") {
          var c = Math.abs(Number(r.comm_usd || 0));
          return { html: U.fmtNum(-c, true), cls: c > 0.004 ? "dui-down" : "dui-muted" };
        }
        if (col.k === "net_pnl_usd" && !Number(r.closed_count || 0) && Math.abs(Number(r.net_pnl_usd || 0)) < 0.005) return { html: "0.00", cls: "dui-muted" };
        if (col.k === "net_pnl_usd") return { html: U.fmtNum(r.net_pnl_usd || 0, true), cls: U.pnlCls(r.net_pnl_usd || 0) };
        if (col.k === "cum_net_pnl_usd") return { html: U.fmtNum(r.cum_net_pnl_usd || 0, true), cls: U.pnlCls(r.cum_net_pnl_usd || 0) };
        if (col.k === "symbols_summary") return { html: '<span class="dui-muted">' + U.esc(r.symbols_summary || "--") + "</span>" };
        return { html: "" };
      },
      renderFootCell: function (col) {
        if (col.k === "trade_date") return { html: "合计（" + daysCnt + " 日）" };
        if (col.k === "order_count") return { html: String(totOrders) };
        if (col.k === "closed_count") return { html: String(totClosed) };
        if (col.k === "total_qty") return { html: U.fmtQty(totQty) };
        if (col.k === "total_notional_usd") return { html: U.fmtNum(totNot, false) };
        if (col.k === "comm_usd") return { html: U.fmtNum(-totComm, true), cls: totComm > 0.004 ? "dui-down" : "dui-muted" };
        if (col.k === "net_pnl_usd") return { html: U.fmtNum(totPnl, true), cls: U.pnlCls(totPnl) };
        if (col.k === "cum_net_pnl_usd") return { html: U.fmtNum(totCum, true), cls: U.pnlCls(totCum) };
        if (col.k === "symbols_summary") return { html: '<span class="dui-muted">' + uniqSyms + " 个标的</span>" };
        return { html: "" };
      }
    });
    return chartHtml + tbl;
  }

  registerAll();
  root.LedgerSchemas = {
    SCHEMAS: SCHEMAS,
    getSchema: getSchema,
    registerAll: registerAll,
    bindTable: bindTable,
    openColsModal: openColsModal,
    renderDailyTab: renderDailyTab
  };
})(typeof window !== "undefined" ? window : globalThis);
