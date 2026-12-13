/* 报告与记账统一 DeskTable 列定义与跨页渲染辅助（window.LedgerSchemas）。 */
(function (root) {
  "use strict";

  var SCHEMAS = {
    ledger_pnl: {
      columns: [
        { k: "chk", t: "", w: 34, pin: true, chk: true, group: "选择" },
        { k: "trade_date", t: "日期", w: 96, l: true, group: "基础", sort: function (r) { return r.trade_date || ""; } },
        { k: "symbol", t: "股票", w: 146, l: true, group: "基础", sort: function (r) { return r.symbol || ""; } },
        { k: "direction_zh", t: "方向", w: 58, l: true, group: "基础", sort: function (r) { return r.direction_zh || ""; } },
        { k: "qty", t: "数量", w: 72, group: "成交", sort: function (r) { return Number(r.qty || 0); } },
        { k: "open_avg_price", t: "买均价", w: 84, group: "成交", sort: function (r) { return Number(r.open_avg_price || 0); } },
        { k: "close_avg_price", t: "卖均价", w: 84, group: "成交", sort: function (r) { return Number(r.close_avg_price || 0); } },
        { k: "comm_usd", t: "佣金", w: 74, absSort: true, group: "盈亏", sort: function (r) { return -Math.abs(Number(r.comm_usd || 0)); } },
        { k: "net_pnl_usd", t: "净盈亏", w: 100, absSort: true, group: "盈亏", sort: function (r) { return Number(r.net_pnl_usd || 0); } },
        { k: "trader_name", t: "归属", w: 112, l: true, group: "归属", sort: function (r) { return r.trader_name || r.trader_id || ""; } }
      ]
    },
    ledger_pos: {
      columns: [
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
        { k: "chk", t: "", w: 34, pin: true, chk: true, group: "选择" },
        { k: "trade_date", t: "美东交易日", w: 98, l: true, group: "时间", sort: function (r) { return r.trade_date || ""; } },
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
        { k: "chk", t: "", w: 34, pin: true, chk: true, group: "选择" },
        { k: "entry_date", t: "日期", w: 96, l: true, group: "基础", sort: function (r) { return r.entry_date || ""; } },
        { k: "kind_zh", t: "科目/类型", w: 162, l: true, group: "基础", sort: function (r) { return (r.kind_zh || "") + (r.category || ""); } },
        { k: "symbol", t: "代码", w: 76, l: true, group: "基础", sort: function (r) { return r.symbol || ""; } },
        { k: "raw_amount", t: "原币", w: 110, absSort: true, group: "金额", sort: function (r) { return Number(r.raw_amount || 0); } },
        { k: "amount_usd", t: "折算", w: 102, absSort: true, group: "金额", sort: function (r) { return Number(r.amount_usd || 0); } },
        { k: "note", t: "备注", w: 220, l: true, group: "备注", sort: function (r) { return r.note || ""; } },
        { k: "person_name", t: "归属", w: 112, l: true, group: "归属", sort: function (r) { return r.person_name || r.person_id || ""; } },
        { k: "act", t: "操作", w: 62, group: "操作" }
      ]
    }
  };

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

  registerAll();
  root.LedgerSchemas = {
    SCHEMAS: SCHEMAS,
    getSchema: getSchema,
    registerAll: registerAll,
    bindTable: bindTable,
    openColsModal: openColsModal
  };
})(typeof window !== "undefined" ? window : globalThis);
