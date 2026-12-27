/* 报告独立详情页（已实现/未实现）与成交明细弹窗（window.LedgerDetail，ADR-0024 v11）。 */
(function (root) {
  "use strict";

  function ui() { return root.DeskUI; }
  function ownersOn() { var U = ui(); return !U || !U.ownersOn || U.ownersOn(); }
  /* 分账关着时，去掉归属那一列的表头和单元格。 */
  function notOwner(c) { return ownersOn() || (c.label !== "归属" && !c.owner); }

  function renderReconcileTag(kind, U) {
    if (kind === "verified") return '<span class="dui-badge is-ok" data-tip="与 IBKR Flex 日结对账单核平">已对账</span>';
    if (kind === "flex_backfill") return '<span class="dui-badge" data-tip="由 Flex 对账单自动补齐">补齐</span>';
    if (kind === "flex_missing") return '<span class="dui-badge is-warn" data-tip="过了 3 个交易日仍不在 Flex 对账单里，请核对">待核</span>';
    return '<span class="dui-badge is-warn" data-tip="美股收盘生成 Flex 对账单后自动核平">待结单</span>';
  }

  function renderDetailView(opts) {
    var o = opts || {};
    var U = ui();
    if (!U) return "";
    var item = o.item || {};
    var isRealized = o.kind === "realized";
    var owners = (o.people || []).filter(function (p) { return p && (p.active !== false || p.id === item.trader_id); });
    var ownerOpts = owners.map(function (p) {
      return { id: p.id, label: p.name + (p.active === false ? " (已停用)" : "") };
    });

    var stats = isRealized ? [
      { label: "编号", value: String(item.seq || "--"), tip: "与导出报告里的编号一致" },
      { label: "美东交易日", value: item.trade_date || "--", tip: "平仓归属的美东交易日" },
      { label: "代码", value: item.symbol + (item.name_zh ? " " + item.name_zh : ""), tip: "股票与中文名称" },
      { label: "方向", value: item.direction_zh || "--", tip: "做多或做空平仓" },
      { label: "平仓数量", value: U.fmtQty(item.qty), tip: "按 FIFO 配对核算数量" },
      { label: "买均价", value: item.buy_avg_price != null ? Number(item.buy_avg_price).toFixed(2) : "--", tip: "买入腿加权均价（多单为开仓，空单为平仓）" },
      { label: "卖均价", value: item.sell_avg_price != null ? Number(item.sell_avg_price).toFixed(2) : "--", tip: "卖出腿加权均价（多单为平仓，空单为开仓）" },
      { label: "净盈亏", value: U.fmtNum(item.net_pnl_usd, true), cls: U.pnlCls(item.net_pnl_usd), tip: "券商实盘净盈亏" },
      { label: "佣金", value: U.fmtNum(-Math.abs(item.comm_usd || 0), true), cls: "dui-muted", tip: "开仓与平仓佣金合计，按匹配股数分摊" }
    ] : [
      { label: "代码", value: item.symbol + (item.name_zh ? " " + item.name_zh : ""), tip: "股票与中文名称" },
      { label: "方向", value: item.direction_zh || "--", tip: "持仓方向" },
      { label: "持仓数量", value: U.fmtQty(item.qty), tip: "实盘持仓余量" },
      { label: "成本均价", value: item.cost_price != null ? Number(item.cost_price).toFixed(2) : "--", tip: "FIFO 剩余批次或实盘均价" },
      { label: "最新现价", value: item.market_price != null ? Number(item.market_price).toFixed(2) : "--", tip: "实时行情参考价" },
      { label: "持仓市值", value: U.fmtNum(item.market_value_usd, false), tip: "按现价折算市值" },
      { label: "浮动盈亏", value: U.fmtNum(item.unrealized_pnl_usd, true), cls: U.pnlCls(item.unrealized_pnl_usd), tip: "未实现盯市盈亏" }
    ];

    var linked = item.linked_orders || [];
    var cols = (isRealized ? [{ label: "编号" }] : []).concat([
      { label: "美东交易日" },
      { label: "时间(香港)" },
      { label: "角色" },
      { label: "方向" },
      { label: "数量", align: "right" },
      { label: "成交均价", align: "right" },
      { label: "佣金", align: "right" },
      { label: "对账" },
      { label: "归属" },
      { label: "匹配", align: "right" }
    ]).filter(notOwner);
    var rows = linked.map(function (lo, i) {
      var mid = lo.manual_match_id || "";
      var legKind = mid ? "manual_match" : (lo.leg_target_kind || "exec");
      var eids = mid ? [mid] : (lo.exec_ids || []);
      var curTid = lo.leg_trader_id || lo.trader_id || "";
      var curName = lo.leg_trader_name || lo.trader_name || curTid || "--";
      var followsOpen = !mid && lo.owner_effect === "none";
      var ownerHtml = followsOpen ? '<span class="dui-muted" data-tip="盈亏归属只看开仓单，改平仓单不起作用">盈亏跟随开仓单</span>' : eids.length ? U.ownerInlineSelect({
        people: o.people || [],
        value: curTid,
        fallbackName: curName,
        conflict: !mid && !!lo.owner_conflict,
        conflictTip: lo.conflict_reason,
        dataAttr: 'data-ld-linked-owner="' + U.esc(eids.join(",")) + '" data-ld-leg-kind="' + U.esc(legKind) + '"',
        tip: mid ? "修改此组人工匹配归属" : (lo.owner_effect === "reversal" ? "反手单：只影响反手新开的仓位，不影响本行盈亏" : "修改整张挂单归属")
      }) : U.esc(curName);
      var roleHtml = '<span class="dui-badge">' + U.esc(lo.leg_role_zh || "关联") + "</span>" +
        (mid ? ' <span class="dui-badge is-ok" data-tip="人工匹配组 ' + U.esc(mid) + '">人工</span>' : "");
      var isSplitQty = lo.matched_qty != null && Math.abs(Number(lo.matched_qty) - Number(lo.qty || 0)) > 1e-6;
      var qtyHtml = isSplitQty
        ? (U.fmtQty(lo.matched_qty) + '<span class="dui-muted">/' + U.fmtQty(lo.qty) + "</span>")
        : U.fmtQty(lo.matched_qty != null ? lo.matched_qty : lo.qty);
      var matchHtml = mid
        ? U.button({ label: "解除", attr: 'data-dui-stop="1" data-ld-unbind-match="' + U.esc(mid) + '"', tip: "解除本组人工匹配，恢复默认 FIFO" })
        : '<span class="dui-muted">自动</span>';
      return {
        rowCls: "is-click",
        rowAttr: 'data-ld-open-order="' + U.esc(lo.order_key || "") + '"',
        tip: "点击弹出本挂单逐笔成交明细",
        cells: (isRealized ? [{ html: U.esc(item.seq + "-" + (i + 1)) }] : []).concat([
          { html: U.esc(lo.trade_date || "--") },
          { html: U.esc(lo.time_hkt || "--") },
          { html: roleHtml },
          { html: '<span class="' + (lo.side === "BOT" ? "dui-buy" : "dui-sell") + '">' + U.esc(lo.side_zh || lo.side) + "</span>" },
          { html: qtyHtml },
          { html: lo.avg_price != null ? Number(lo.avg_price).toFixed(2) : "--" },
          { html: U.fmtNum(-Math.abs(lo.comm_usd || 0), true), cls: "dui-muted" },
          { html: renderReconcileTag(lo.source_kind, U) },
          { html: ownerHtml, owner: 1 },
          { html: matchHtml }
        ]).filter(notOwner)
      };
    });

    var matchBtnHtml = isRealized
      ? U.button({ label: "人工匹配", primary: true, attr: 'data-ld-open-match="' + U.esc(item.symbol || "") + '"', tip: "手动勾选买卖挂单与数量进行人工匹配或解除" })
      : "";
    var canHeaderOwner = !isRealized || !!((item.owner_targets && item.owner_targets.length) || (item.switch_targets && item.switch_targets.length));
    var ownerPickHtml =
      '<div style="display:flex;align-items:center;gap:8px">' +
        matchBtnHtml +
        (!ownersOn() ? "" : canHeaderOwner
          ? ('<span class="dui-stat" data-tip="修改此笔记录归属">' +
              '<span class="dui-stat-lbl">归属</span>' +
              U.select({ dataAttr: 'data-ld-owner="1"', value: item.trader_id || "", options: ownerOpts }) +
            "</span>")
          : ('<span class="dui-stat" data-tip="没有可改归属的开仓单">' +
              '<span class="dui-stat-lbl">归属</span>' +
              '<span class="dui-badge">' + U.esc(item.trader_name || item.trader_id || "--") + "</span>" +
            "</span>")) +
      "</div>";

    return '<div class="dui-detail-box">' +
      '<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap">' +
        '<div style="display:flex;align-items:center;gap:10px">' +
          U.button({ label: "返回报告", attr: 'data-ld-back="1"', tip: "返回上一层报告列表" }) +
          "<strong>" + U.esc((isRealized ? "已实现明细 · " : "未实现持仓明细 · ") + (item.symbol || "")) + "</strong>" +
        "</div>" +
        ownerPickHtml +
      "</div>" +
      U.inlineStats(stats) +
      '<div class="small" style="color:var(--c-text-2)">关联成交明细（点击行弹出逐笔拆分）：</div>' +
      U.expandableTable({ columns: cols, rows: rows, emptyText: "暂无关联挂单成交记录（可能系早期遗留仓位）" }) +
    "</div>";
  }

  function renderFillsModal(fill, U, people) {
    if (!fill || !U) return "";
    var details = (fill.fills_detail && fill.fills_detail.length) ? fill.fills_detail : [{
      exec_id: (fill.exec_ids && fill.exec_ids[0]) || fill.order_key || "--",
      time_hkt: fill.time_hkt || "--",
      side_zh: fill.side_zh || "--",
      qty: fill.qty,
      price: fill.avg_price,
      comm_usd: fill.comm_usd,
      broker_rpnl_usd: fill.broker_rpnl_usd,
      source_kind: fill.source_kind,
      trader_id: fill.trader_id,
      trader_name: fill.trader_name,
      position_status: fill.position_status,
      position_status_zh: fill.position_status_zh
    }];
    var cols = [
      { label: "执行编号" },
      { label: "时间(香港)" },
      { label: "方向" },
      { label: "数量", align: "right" },
      { label: "成交价", align: "right" },
      { label: "佣金", align: "right" },
      { label: "券商盈亏", align: "right" },
      { label: "对账" },
      { label: "状态" },
      { label: "归属" }
    ].filter(notOwner);
    var isCloseLegCtx = fill.leg_target_kind === "close_leg";
    var wholeKind = isCloseLegCtx ? "close_leg" : "exec";
    var wholeIdsList = [];
    var seenId = {};
    function pushId(v) {
      var s = String(v || "").trim();
      if (!s || s === "--" || s.indexOf("|") >= 0 || seenId[s]) return;
      seenId[s] = true;
      wholeIdsList.push(s);
    }
    var swList = Array.isArray(fill.switch_targets) ? fill.switch_targets : [];
    var allManualSw = !isCloseLegCtx && swList.length > 0 && swList.every(function (t) { return t && t.kind === "manual_match" && t.id; });
    var allManualDet = !isCloseLegCtx && details.length > 0 && details.every(function (d) { return d && d.target_kind === "manual_match" && d.target_id; });
    if (allManualSw) {
      wholeKind = "manual_match";
      swList.forEach(function (t) { String(t.id).split(",").forEach(pushId); });
    } else if (allManualDet) {
      wholeKind = "manual_match";
      details.forEach(function (d) { String(d.target_id).split(",").forEach(pushId); });
    } else {
      (fill.exec_ids || []).forEach(pushId);
      details.forEach(function (d) { pushId(d && d.exec_id); });
    }
    var wholeCurTid = (isCloseLegCtx && fill.leg_trader_id) ? fill.leg_trader_id : (fill.trader_id || (details[0] && details[0].trader_id) || "");
    var wholeCurName = (isCloseLegCtx && fill.leg_trader_name) ? fill.leg_trader_name : (fill.trader_name || (details[0] && details[0].trader_name) || "--");
    var headerOwnerHtml = fill.owner_effect === "none" ? '<span class="dui-muted">盈亏跟随开仓单</span>' : (wholeIdsList.length && people && people.length) ? U.ownerInlineSelect({
      people: people,
      value: wholeCurTid,
      fallbackName: wholeCurName,
      conflict: wholeKind !== "manual_match" && !!fill.owner_conflict,
      conflictTip: fill.conflict_reason,
      dataAttr: 'data-ld-exec-owner="' + U.esc(wholeIdsList.join(",")) + '" data-ld-exec-kind="' + U.esc(wholeKind) + '"',
      tip: "按整单修改本挂单全部拆分成交归属"
    }) : U.esc(wholeCurName);
    var childOwnerTxt = (wholeKind !== "manual_match" && fill.owner_conflict) ? "待确认" : wholeCurName;

    var rows = details.map(function (d) {
      var eidShort = String(d.exec_id || "--");
      if (eidShort.length > 18) eidShort = eidShort.slice(0, 8) + ".." + eidShort.slice(-6);
      return {
        cells: [
          { html: '<span class="mono">' + U.esc(eidShort) + "</span>", tip: String(d.exec_id || "") },
          { html: U.esc(d.time_hkt || "--") },
          { html: '<span class="' + (fill.side === "BOT" ? "dui-buy" : "dui-sell") + '">' + U.esc(d.side_zh || fill.side_zh) + "</span>" },
          { html: U.fmtQty(d.qty) },
          { html: d.price != null ? Number(d.price).toFixed(2) : "--" },
          { html: U.fmtNum(-Math.abs(d.comm_usd || 0), true), cls: "dui-muted" },
          { html: d.broker_rpnl_usd != null ? U.fmtNum(d.broker_rpnl_usd, true) : "--", cls: d.broker_rpnl_usd != null ? U.pnlCls(d.broker_rpnl_usd) : "" },
          { html: renderReconcileTag(d.source_kind || fill.source_kind, U) },
          { html: U.esc(d.position_status_zh || fill.position_status_zh || "—") },
          { html: U.esc(childOwnerTxt), owner: 1 }
        ].filter(notOwner)
      };
    });

    var footActs = [];
    if (fill.position_status === "closed" || fill.position_status === "partial") {
      footActs.push(U.button({ label: "查看盈亏", attr: 'data-ld-jump-rt="' + U.esc(fill.symbol || "") + '"', tip: "跳转到对应已实现记录" }));
    }
    if (fill.position_status === "open" || fill.position_status === "partial") {
      footActs.push(U.button({ label: "查看持仓", attr: 'data-ld-jump-pos="' + U.esc(fill.symbol || "") + '"', tip: "跳转到对应未实现持仓" }));
    }
    footActs.push(U.button({ label: "关闭", primary: true, attr: 'data-dui-close="1"' }));

    return U.modal({
      wide: true,
      title: (fill.symbol || "") + " 成交拆单明细（共 " + details.length + " 笔）",
      bodyHtml:
        '<div class="small" style="display:flex;align-items:center;gap:8px;margin-bottom:6px;color:var(--c-text-2)"><span>美东交易日：' + U.esc(fill.trade_date || "--") + "</span>" + (ownersOn() ? "<span>·</span><span>整单归属：</span>" + headerOwnerHtml : "") + "</div>" +
        U.expandableTable({ columns: cols, rows: rows, emptyText: "暂无逐笔执行记录" }),
      footerHtml: footActs.join("")
    });
  }

  function applyModalOwnerLocal(modalFill, ekind, ids, nextOwnerId, people) {
    if (!modalFill) return;
    var p = (people || []).find(function (x) { return x && x.id === nextOwnerId; });
    var nextName = (p && p.name) || nextOwnerId;
    if (ekind === "close_leg") {
      modalFill.leg_trader_id = nextOwnerId;
      modalFill.leg_trader_name = nextName;
    } else {
      modalFill.trader_id = nextOwnerId;
      modalFill.trader_name = nextName;
      if (modalFill.leg_target_kind === ekind) {
        modalFill.leg_trader_id = nextOwnerId;
        modalFill.leg_trader_name = nextName;
      }
    }
    modalFill.owner_conflict = false;
    modalFill.conflict_reason = "";
    (modalFill.fills_detail || []).forEach(function (fd) {
      fd.trader_id = nextOwnerId;
      fd.trader_name = nextName;
    });
  }

  function rebindModalFill(modalFill, subData, detailView) {
    if (!modalFill || !subData) return modalFill;
    var mEid = (modalFill.exec_ids && modalFill.exec_ids[0]) || "";
    if (detailView) {
      var list = detailView.kind === "realized" ? (subData.round_trips || []) : (subData.open_lots || []);
      var kp = detailView.kind === "realized" ? "round_trip_id" : "lot_key";
      var cur = list.find(function (x) { return x[kp] === detailView.id; });
      var freshLo = cur && (cur.linked_orders || []).find(function (lo) {
        return (mEid && (lo.exec_ids || []).indexOf(mEid) >= 0) || lo.order_key === modalFill.order_key;
      });
      if (freshLo) return freshLo;
    }
    var freshM = (subData.fills || []).find(function (x) {
      return (mEid && (x.exec_ids || []).indexOf(mEid) >= 0) || x.order_key === modalFill.order_key;
    });
    if (!freshM) return modalFill;
    if (modalFill.leg_target_kind === "close_leg") {
      return Object.assign({}, freshM, {
        leg_target_kind: "close_leg",
        leg_trader_id: modalFill.leg_trader_id,
        leg_trader_name: modalFill.leg_trader_name
      });
    }
    return freshM;
  }

  root.LedgerDetail = {
    renderReconcileTag: renderReconcileTag,
    renderDetailView: renderDetailView,
    renderFillsModal: renderFillsModal,
    applyModalOwnerLocal: applyModalOwnerLocal,
    rebindModalFill: rebindModalFill
  };
})(typeof window !== "undefined" ? window : globalThis);
