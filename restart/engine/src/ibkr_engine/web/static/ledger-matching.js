/* 报告页挂单级人工匹配工作台弹窗（window.LedgerMatching，ADR-0033）：双入口唤起、自动按差额填量、解绑恢复 FIFO。 */
(function (root) {
  "use strict";

  var EPS = 1e-9;
  var ESC_ID = "ledger-match-modal";
  var escReg = false;
  var st = null; // { symbol, tradeDate, range, ownerId, loading, saving, error, candidates, groups, qtyMap, ctx }

  function ui() { return root.DeskUI; }

  function closeModal() {
    st = null;
    if (escReg) {
      escReg = false;
      if (root.DeskCore && root.DeskCore.popEsc) root.DeskCore.popEsc(ESC_ID);
    }
  }

  function registerEsc(repaint) {
    if (!escReg && root.DeskCore && root.DeskCore.pushEsc) {
      escReg = true;
      root.DeskCore.pushEsc(ESC_ID, function () {
        escReg = false;
        st = null;
        if (typeof repaint === "function") repaint();
      });
    }
  }

  function dateCutoffForRange(tradeDate, range) {
    if (range === "all") return { start: "", end: "" };
    if (range === "day" && tradeDate) return { start: tradeDate, end: tradeDate };
    if (range === "30d" && tradeDate) {
      var d = new Date(tradeDate + "T00:00:00Z");
      if (!isNaN(d.getTime())) {
        d.setUTCDate(d.getUTCDate() - 30);
        return { start: d.toISOString().slice(0, 10), end: tradeDate };
      }
    }
    return { start: "", end: "" };
  }

  function visibleCandidates() {
    if (!st) return [];
    var cands = st.candidates || [];
    if (st.range === "all") return cands;
    var rng = dateCutoffForRange(st.tradeDate, st.range);
    if (!rng.start && !rng.end) return cands;
    return cands.filter(function (c) {
      var td = c.trade_date || "";
      if (rng.start && td && td < rng.start) return false;
      if (rng.end && td && td > rng.end) return false;
      return true;
    });
  }

  function candByKey(k) {
    if (!st) return null;
    var list = st.candidates || [];
    for (var i = 0; i < list.length; i++) {
      if (list[i].order_key === k) return list[i];
    }
    return null;
  }

  function calcStats() {
    if (!st) return { buyQty: 0, sellQty: 0, diff: 0, overErr: false, balanced: false, estNet: null };
    var buyQty = 0, sellQty = 0, buyValUsd = 0, sellValUsd = 0, commSum = 0;
    var overErr = false;
    var ckSet = {};
    var acctSet = {};
    Object.keys(st.qtyMap || {}).forEach(function (k) {
      var need = Number(st.qtyMap[k] || 0);
      if (need <= EPS) return;
      var c = candByKey(k);
      if (!c) return;
      if (need > Number(c.avail_qty || 0) + 1e-6) overErr = true;
      ckSet[c.contract_key || ""] = true;
      acctSet[c.account_key || ""] = true;
      // F8: 按与 buildExecLegs 完全一致的底层 exec 时间序拆配，使用精确成交价、乘数与汇率
      var exs = c.execs || [];
      if (exs.length) {
        var rem = need;
        for (var i = 0; i < exs.length && rem > EPS; i++) {
          var ex = exs[i];
          var av = Number(ex.avail_qty || 0);
          if (av <= EPS) continue;
          var take = Math.min(rem, av);
          var mult = Number(ex.multiplier || 1.0);
          var fx = Number(ex.fx_rate || 1.0);
          var px = Number(ex.price != null ? ex.price : c.avg_price || 0);
          var valUsd = take * px * mult * fx;
          if (c.side === "BOT") { buyQty += take; buyValUsd += valUsd; }
          else { sellQty += take; sellValUsd += valUsd; }
          if (Number(ex.qty || 0) > EPS) commSum += Number(ex.comm_usd || 0) * (take / Number(ex.qty));
          rem -= take;
        }
        if (rem > 1e-6) overErr = true;
      } else {
        if (c.side === "BOT") { buyQty += need; buyValUsd += need * Number(c.avg_price || 0); }
        else { sellQty += need; sellValUsd += need * Number(c.avg_price || 0); }
        if (Number(c.qty || 0) > EPS) commSum += Number(c.comm_usd || 0) * (need / Number(c.qty));
      }
    });
    var crossContract = Object.keys(ckSet).length > 1 || Object.keys(acctSet).length > 1;
    var diff = buyQty - sellQty;
    var balanced = buyQty > EPS && Math.abs(diff) <= 1e-6 && !overErr && !crossContract;
    var estNet = balanced ? (sellValUsd - buyValUsd - commSum) : null;
    return {
      buyQty: buyQty,
      sellQty: sellQty,
      diff: diff,
      overErr: overErr,
      crossContract: crossContract,
      balanced: balanced,
      estNet: estNet
    };
  }

  function buildExecLegs() {
    var legs = [];
    if (!st) return legs;
    Object.keys(st.qtyMap || {}).forEach(function (k) {
      var need = Number(st.qtyMap[k] || 0);
      if (need <= EPS) return;
      var c = candByKey(k);
      if (!c) return;
      var exs = c.execs || [];
      for (var i = 0; i < exs.length && need > EPS; i++) {
        var av = Number(exs[i].avail_qty || 0);
        if (av <= EPS) continue;
        var take = Math.min(need, av);
        legs.push({ exec_id: exs[i].exec_id, qty: take });
        need -= take;
      }
    });
    return legs;
  }

  function ownersOn() { return !root.featureOn || root.featureOn("owners"); }

  /* 分账关着时不问归属：所选成交原本同属一人就跟着他，否则记在默认归属名下。 */
  function quietOwner() {
    var ids = {};
    Object.keys(st.qtyMap || {}).forEach(function (k) {
      var c = Number(st.qtyMap[k] || 0) > EPS && candByKey(k);
      if (c) ids[String(c.trader_id || "")] = true;
    });
    var active = (st.people || []).map(function (p) { return p.id; });
    var sole = Object.keys(ids);
    if (sole.length === 1 && active.indexOf(sole[0]) >= 0) return sole[0];
    var def = (st.people || []).filter(function (p) { return p.is_default; })[0];
    return (def && def.id) || active[0] || "";
  }

  function syncSelectedOwner() {
    if (!st || st.ownerTouched) return;
    if (!ownersOn()) { st.ownerId = quietOwner(); st.ownerAmbiguous = ""; return; }
    var activeSet = {};
    (st.people || []).forEach(function (p) { if (p && p.active !== false && p.id) activeSet[p.id] = true; });
    var chosen = [];
    Object.keys(st.qtyMap || {}).forEach(function (k) {
      if (Number(st.qtyMap[k] || 0) <= EPS) return;
      var c = candByKey(k);
      if (c) chosen.push(c);
    });
    if (!chosen.length) {
      st.ownerId = "";
      st.ownerAmbiguous = "";
      return;
    }
    var allOwners = {};
    chosen.forEach(function (c) { allOwners[String(c.trader_id || "")] = true; });
    var allKeys = Object.keys(allOwners).filter(Boolean);
    if (allKeys.length !== 1) {
      st.ownerId = "";
      st.ownerAmbiguous = "归属冲突，请明确选择";
      return;
    }
    var sole = allKeys[0];
    if (!activeSet[sole]) {
      st.ownerId = "";
      st.ownerAmbiguous = "归属已停用，请明确选择";
      return;
    }
    if (st.initOwner && activeSet[st.initOwner] && st.initOwner !== sole) {
      st.ownerId = "";
      st.ownerAmbiguous = "归属冲突，请明确选择";
      return;
    }
    var allExplicit = chosen.every(function (c) { return !!c.is_manual_trader; });
    if (!allExplicit) {
      st.ownerId = "";
      st.ownerAmbiguous = "归属未确认，请明确选择";
      return;
    }
    st.ownerId = sole;
    st.ownerAmbiguous = "";
  }

  function applyPreselect(preselectKeys) {
    if (!st || !preselectKeys || !preselectKeys.length) return;
    var keySet = {};
    preselectKeys.forEach(function (k) { keySet[k] = true; });
    var matched = (st.candidates || []).filter(function (c) {
      return (keySet[c.order_key] || keySet[c.raw_order_key]) && Number(c.avail_qty || 0) > EPS;
    });
    if (!matched.length) return;
    // F9: 若预选跨越多个交易日，自动展开范围至全部记录，确保全部已选挂单可见可核对
    var dateSet = {};
    matched.forEach(function (c) { if (c.trade_date) dateSet[c.trade_date] = true; });
    if (Object.keys(dateSet).length > 1 || (st.tradeDate && !dateSet[st.tradeDate])) {
      st.range = "all";
    }
    var buys = matched.filter(function (c) { return c.side === "BOT"; });
    var sells = matched.filter(function (c) { return c.side === "SLD"; });
    if (buys.length && sells.length) {
      var sSum = 0;
      sells.forEach(function (c) { st.qtyMap[c.order_key] = Number(c.avail_qty); sSum += Number(c.avail_qty); });
      var rem = sSum;
      buys.forEach(function (c) {
        var q = rem > EPS ? Math.min(Number(c.avail_qty), rem) : Number(c.avail_qty);
        if (q > EPS) { st.qtyMap[c.order_key] = q; rem = Math.max(0, rem - q); }
      });
    } else {
      matched.forEach(function (c) { st.qtyMap[c.order_key] = Number(c.avail_qty); });
    }
    syncSelectedOwner();
  }

  function pruneHiddenSelections() {
    if (!st || !st.qtyMap) return;
    var visSet = {};
    visibleCandidates().forEach(function (c) { visSet[c.order_key] = true; });
    Object.keys(st.qtyMap).forEach(function (k) {
      if (!visSet[k]) delete st.qtyMap[k];
    });
  }

  function fetchWorkbench(preselectKeys) {
    if (!st || !st.ctx || !st.ctx.apiJson) return;
    var reqSym = st.symbol;
    st.loading = true;
    st.error = "";
    st.ctx.paint();
    st.ctx.apiJson("/api/reports/manual-matches?symbol=" + encodeURIComponent(reqSym)).then(function (r) {
      if (!st || st.symbol !== reqSym) return;
      st.loading = false;
      if (r && r.ok) {
        st.candidates = r.candidates || [];
        st.groups = r.groups || [];
        if (preselectKeys && preselectKeys.length) applyPreselect(preselectKeys);
      } else {
        st.error = (r && r.error) || "加载候选成交失败";
      }
      st.ctx.paint();
    }).catch(function () {
      if (!st || st.symbol !== reqSym) return;
      st.loading = false;
      st.error = "网络异常，请重试";
      st.ctx.paint();
    });
  }

  function open(opts) {
    var o = opts || {};
    var sym = String(o.symbol || "").trim().toUpperCase();
    if (!sym) return;
    var people = (o.people || []).filter(function (p) { return p && p.active !== false; });
    st = {
      symbol: sym,
      tradeDate: o.tradeDate || "",
      range: o.tradeDate ? "day" : "all",
      initOwner: String(o.defaultOwner || ""),
      ownerId: "",
      ownerTouched: false,
      ownerAmbiguous: "",
      people: people,
      loading: true,
      saving: false,
      error: "",
      candidates: [],
      groups: [],
      qtyMap: {},
      ctx: o.ctx || {}
    };
    registerEsc(st.ctx.paint);
    fetchWorkbench(o.preselectKeys || []);
  }

  function unbindGroup(matchId, ctx) {
    if (!matchId || !ctx || !ctx.apiJson) return;
    ctx.apiJson("/api/reports/manual-matches/" + encodeURIComponent(matchId), { method: "DELETE" }).then(function (r) {
      if (r && r.ok) {
        if (ctx.toast) ctx.toast("已解除人工匹配并恢复默认 FIFO");
        if (st && st.symbol) {
          st.qtyMap = {};
          fetchWorkbench([]);
        }
        if (ctx.onSaved) ctx.onSaved();
      } else if (ctx.toast) {
        ctx.toast((r && r.error) || "解除匹配失败", "error");
      }
    });
  }

  function resetSymbol(symbol, ctx) {
    if (!symbol || !ctx || !ctx.apiJson) return;
    ctx.apiJson("/api/reports/manual-matches/reset", {
      method: "POST",
      json: { symbol: symbol }
    }).then(function (r) {
      if (r && r.ok) {
        if (ctx.toast) ctx.toast("已恢复该标的默认 FIFO 配对");
        if (st && st.symbol === symbol) {
          st.qtyMap = {};
          fetchWorkbench([]);
        }
        if (ctx.onSaved) ctx.onSaved();
      } else if (ctx.toast) {
        ctx.toast((r && r.error) || "恢复默认失败", "error");
      }
    });
  }

  function notOwner(c) { return ownersOn() || (c.label !== "归属" && !c.owner); }

  function renderSidePanel(items, title, sideCls, U) {
    var rows = items.map(function (c) {
      var avail = Number(c.avail_qty || 0);
      var cur = Number((st.qtyMap && st.qtyMap[c.order_key]) || 0);
      var disabled = avail <= EPS;
      var chk = '<input type="checkbox" class="dui-chk" data-lm-chk="' + U.esc(c.order_key) + '"' + (cur > EPS ? " checked" : "") + (disabled ? " disabled" : "") + ">";
      var inp = '<input type="number" min="0" max="' + avail + '" step="any" class="dui-inp" style="width:58px;text-align:right;padding:0 4px" data-lm-qty="' + U.esc(c.order_key) + '" value="' + (cur > EPS ? U.fmtQty(cur) : "") + '" placeholder="0"' + (disabled ? " disabled" : "") + ">";
      return {
        rowCls: disabled ? "dui-muted" : "",
        cells: [
          { html: chk },
          { html: U.esc(c.time_hkt || c.trade_date || "--") },
          { html: Number(c.avg_price || 0).toFixed(2) },
          { html: U.fmtQty(avail) + '<span class="dui-muted">/' + U.fmtQty(c.qty) + "</span>", tip: "可配余量 / 原挂单数量" },
          { html: '<span class="dui-badge">' + U.esc(c.trader_name || c.trader_id || "--") + "</span>", owner: 1 },
          { html: inp }
        ].filter(notOwner)
      };
    });
    return '<div style="flex:1;min-width:0">' +
      '<div class="small" style="font-weight:600;margin-bottom:4px"><span class="' + sideCls + '">' + U.esc(title) + "</span></div>" +
      '<div style="max-height:250px;overflow:auto">' +
        U.expandableTable({
          columns: [
            { label: "" },
            { label: "时间" },
            { label: "均价", align: "right" },
            { label: "可配", align: "right" },
            { label: "归属" },
            { label: "配数", align: "right" }
          ].filter(notOwner),
          rows: rows,
          emptyText: "当前范围无候选挂单"
        }) +
      "</div>" +
    "</div>";
  }

  function renderModalHtml(U, people) {
    if (!st || !U) return "";
    var activePeople = (people || []).filter(function (p) { return p && p.active !== false; });
    var ownerOpts = [{ id: "", label: "请选择归属" }].concat(
      activePeople.map(function (p) { return { id: p.id, label: p.name }; })
    );
    var cands = visibleCandidates();
    var buys = cands.filter(function (c) { return c.side === "BOT"; });
    var sells = cands.filter(function (c) { return c.side === "SLD"; });
    var pv = calcStats();

    var ownerReady = !!st.ownerId && activePeople.some(function (p) { return p.id === st.ownerId; });
    var diffTxt = pv.crossContract
      ? "跨合约"
      : (pv.overErr ? "超可配余量" : (Math.abs(pv.diff) <= 1e-6 && pv.buyQty > EPS ? (ownerReady ? "已平衡" : (st.ownerAmbiguous || "请选择归属")) : (pv.buyQty <= EPS && pv.sellQty <= EPS ? "未选择" : ("差额 " + U.fmtQty(pv.diff)))));
    var diffCls = (pv.balanced && ownerReady ? "dui-up" : ((pv.overErr || pv.crossContract || Math.abs(pv.diff) > 1e-6 || (pv.balanced && !ownerReady)) ? "dui-down" : "dui-muted"));

    var rangeOpts = [
      { id: "day", label: "当日关联" },
      { id: "30d", label: "近30天" },
      { id: "all", label: "全部记录" }
    ];
    var barHtml =
      '<div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px">' +
        '<div style="display:flex;flex-wrap:wrap;align-items:center;gap:10px">' +
          U.select({ dataAttr: 'data-lm-range="1"', value: st.range, options: rangeOpts, tip: "切换候选成交日期范围" }) +
          '<span class="dui-stat"><span class="dui-stat-lbl">买方</span><strong class="dui-buy">' + U.fmtQty(pv.buyQty) + "</strong></span>" +
          '<span class="dui-stat"><span class="dui-stat-lbl">卖方</span><strong class="dui-sell">' + U.fmtQty(pv.sellQty) + "</strong></span>" +
          '<span class="dui-stat"><strong class="' + diffCls + '">' + U.esc(diffTxt) + "</strong></span>" +
          '<span class="dui-stat"><span class="dui-stat-lbl">预估净盈亏</span><strong class="' + (pv.estNet != null ? U.pnlCls(pv.estNet) : "") + '">' + (pv.estNet != null ? U.fmtNum(pv.estNet, true) : "--") + "</strong></span>" +
        "</div>" +
        '<div style="display:flex;align-items:center;gap:6px">' +
          (ownersOn() ? '<span class="dui-stat-lbl">归属</span>' +
          U.select({ dataAttr: 'data-lm-owner="1"', value: st.ownerId, options: ownerOpts, tip: "指定本组人工匹配的最终归属" }) : "") +
          U.button({ label: "补齐差额", attr: 'data-lm-balance="1"', tip: "自动调整对侧最后勾选单数量至买卖平衡" }) +
          U.button({ label: "清空", attr: 'data-lm-clear="1"', tip: "清空当前已填配对数" }) +
        "</div>" +
      "</div>";

    var errHtml = st.error ? '<div class="dui-down small" style="margin-bottom:6px">' + U.esc(st.error) + "</div>" : "";
    var mainBody = st.loading
      ? '<div class="dui-empty">加载候选成交中…</div>'
      : '<div style="display:flex;flex-wrap:wrap;gap:10px">' +
          renderSidePanel(buys, "买入挂单", "dui-buy", U) +
          renderSidePanel(sells, "卖出挂单", "dui-sell", U) +
        "</div>";

    var groupsHtml = "";
    if ((st.groups || []).length) {
      var gRows = st.groups.map(function (g) {
        var stBadge = g.needs_review
          ? '<span class="dui-badge is-warn" data-tip="' + U.esc(g.review_reason || "关联成交已变更") + '">待核</span> '
          : "";
        return {
          cells: [
            { html: stBadge + '<span class="dui-badge">' + U.esc(g.match_id) + "</span>" },
            { html: U.esc(g.trade_date || "--") },
            { html: U.esc(g.direction_zh || "--") },
            { html: U.fmtQty(g.qty) },
            { html: Number(g.buy_avg_price || 0).toFixed(2) },
            { html: Number(g.sell_avg_price || 0).toFixed(2) },
            { html: U.fmtNum(g.net_pnl_usd, true), cls: U.pnlCls(g.net_pnl_usd) },
            { html: U.esc(g.owner_name || g.owner_id || "--"), owner: 1 },
            { html: U.button({ label: "解除", attr: 'data-lm-unbind="' + U.esc(g.match_id) + '"', tip: "解除本组人工匹配，恢复默认 FIFO" }) }
          ].filter(notOwner)
        };
      });
      groupsHtml =
        '<div style="margin-top:10px">' +
          '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:4px">' +
            '<span class="small" style="font-weight:600">已生效人工匹配（' + st.groups.length + "）</span>" +
            U.button({ label: "全部恢复 FIFO", attr: 'data-lm-reset-all="1"', tip: "清除本标的全部人工匹配组" }) +
          "</div>" +
          U.expandableTable({
            columns: [
              { label: "编号" },
              { label: "平仓日" },
              { label: "方向" },
              { label: "数量", align: "right" },
              { label: "买均价", align: "right" },
              { label: "卖均价", align: "right" },
              { label: "净盈亏", align: "right" },
              { label: "归属" },
              { label: "操作", align: "right" }
            ].filter(notOwner),
            rows: gRows,
            emptyText: ""
          }) +
        "</div>";
    }

    var footerHtml =
      U.button({ label: "取消", attr: 'data-lm-close="1"' }) +
      U.button({
        label: st.saving ? "保存中…" : "确认匹配",
        primary: true,
        attr: 'data-lm-save="1"' + ((!pv.balanced || !ownerReady || st.saving) ? " disabled" : ""),
        tip: "保存人工匹配组并联动重算报告与记账总账"
      });

    return U.modal({
      wide: true,
      title: "人工匹配 · " + st.symbol,
      bodyHtml: barHtml + errHtml + mainBody + groupsHtml,
      footerHtml: footerHtml
    });
  }

  function handleClick(t, ctx) {
    if (!t || !t.closest) return false;
    var unbindDet = t.closest("[data-ld-unbind-match]");
    if (unbindDet) {
      unbindGroup(unbindDet.getAttribute("data-ld-unbind-match"), ctx);
      return true;
    }
    if (!st) return false;
    if (t.hasAttribute && t.hasAttribute("data-dui-mask")) { closeModal(); ctx.paint(); return true; }
    if (t.closest("[data-dui-close]") || t.closest("[data-lm-close]")) { closeModal(); ctx.paint(); return true; }
    if (t.closest("[data-lm-clear]")) { st.qtyMap = {}; st.error = ""; ctx.paint(); return true; }
    if (t.closest("[data-lm-reset-all]")) { resetSymbol(st.symbol, ctx); return true; }
    var ub = t.closest("[data-lm-unbind]");
    if (ub) { unbindGroup(ub.getAttribute("data-lm-unbind"), ctx); return true; }
    if (t.closest("[data-lm-balance]")) {
      var pv = calcStats();
      if (Math.abs(pv.diff) <= 1e-6) return true;
      var targetSide = pv.diff > 0 ? "SLD" : "BOT";
      var need = Math.abs(pv.diff);
      var cands = visibleCandidates().filter(function (c) { return c.side === targetSide && Number(st.qtyMap[c.order_key] || 0) > EPS; });
      if (cands.length) {
        var lastC = cands[cands.length - 1];
        st.qtyMap[lastC.order_key] = Math.min(Number(lastC.avail_qty || 0), Number(st.qtyMap[lastC.order_key] || 0) + need);
      } else {
        var exSide = pv.diff > 0 ? "BOT" : "SLD";
        var exList = visibleCandidates().filter(function (c) { return c.side === exSide && Number(st.qtyMap[c.order_key] || 0) > EPS; });
        if (exList.length) {
          var lastEx = exList[exList.length - 1];
          st.qtyMap[lastEx.order_key] = Math.max(0, Number(st.qtyMap[lastEx.order_key] || 0) - need);
        }
      }
      syncSelectedOwner();
      ctx.paint();
      return true;
    }
    if (t.closest("[data-lm-save]")) {
      var pv2 = calcStats();
      if (!pv2.balanced || !st.ownerId || st.saving) return true;
      var legs = buildExecLegs();
      if (!legs.length) return true;
      var reqSt = st;
      reqSt.saving = true;
      reqSt.error = "";
      ctx.paint();
      ctx.apiJson("/api/reports/manual-matches", {
        method: "POST",
        json: { owner_id: reqSt.ownerId, legs: legs }
      }).then(function (r) {
        reqSt.saving = false;
        if (r && r.ok) {
          if (ctx.toast) ctx.toast("人工匹配已保存并同步报告与总账");
          if (st === reqSt) closeModal();
          if (ctx.onSaved) ctx.onSaved();
        } else if (st === reqSt) {
          reqSt.error = (r && r.error) || "保存人工匹配失败";
          ctx.paint();
        }
      }).catch(function () {
        reqSt.saving = false;
        if (st === reqSt) {
          reqSt.error = "保存请求失败，请重试";
          ctx.paint();
        }
      });
      return true;
    }
    return false;
  }

  function handleChange(t, ctx) {
    if (!st || !t || !t.getAttribute) return false;
    if (t.hasAttribute("data-lm-range")) { st.range = t.value || "all"; pruneHiddenSelections(); syncSelectedOwner(); ctx.paint(); return true; }
    if (t.hasAttribute("data-lm-owner")) {
      st.ownerId = t.value || "";
      st.ownerTouched = !!st.ownerId;
      if (st.ownerId) st.ownerAmbiguous = "";
      else syncSelectedOwner();
      ctx.paint();
      return true;
    }
    if (t.hasAttribute("data-lm-chk")) {
      var k = t.getAttribute("data-lm-chk");
      if (!t.checked) {
        delete st.qtyMap[k];
      } else {
        var c = candByKey(k);
        if (c) {
          var av = Number(c.avail_qty || 0);
          var pv = calcStats();
          var gap = c.side === "BOT" ? Math.max(0, pv.sellQty - pv.buyQty) : Math.max(0, pv.buyQty - pv.sellQty);
          st.qtyMap[k] = gap > EPS ? Math.min(av, gap) : av;
        }
      }
      syncSelectedOwner();
      st.error = "";
      ctx.paint();
      return true;
    }
    if (t.hasAttribute("data-lm-qty")) {
      var qk = t.getAttribute("data-lm-qty");
      var v = Number(t.value || 0);
      if (!isFinite(v) || v <= EPS) delete st.qtyMap[qk];
      else st.qtyMap[qk] = v;
      syncSelectedOwner();
      st.error = "";
      ctx.paint();
      return true;
    }
    return false;
  }

  root.LedgerMatching = {
    open: open,
    close: closeModal,
    isOpen: function () { return !!st; },
    unbindGroup: unbindGroup,
    resetSymbol: resetSymbol,
    renderModalHtml: renderModalHtml,
    handleClick: handleClick,
    handleChange: handleChange
  };
})(typeof window !== "undefined" ? window : globalThis);
