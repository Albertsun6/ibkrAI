/* 多归属分账报告工作台（#returns，ADR-0024 v11）：已实现 / 未实现独立详情页、成交明细拆单弹窗、时段聚合联动。 */
(function (root) {
  "use strict";

  var subData = null;
  var activeTab = "pnl"; // pnl | positions | fills | best_time
  var traderFilter = "all";
  var datePreset = "custom"; // today | month | quarter | all | custom
  var startDate = "";
  var endDate = "";
  var sessionFilter = "all";
  var timeFrom = "";
  var timeTo = "";
  var symbolFilter = "";
  var symTimer = null;
  var detailView = null; // null | { kind: "realized"|"unrealized", id: string }
  var modalFill = null;
  var selectedOrderKeys = {};
  var batchOwnerId = "";
  var highlightSym = "";
  var loading = false;
  var syncing = false;
  var flexSyncing = false;
  var loadError = "";
  var bound = false;

  function ui() { return root.DeskUI; }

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

  function buildSubbookQs() {
    var qs = [];
    if (startDate) qs.push("start=" + encodeURIComponent(startDate));
    if (endDate) qs.push("end=" + encodeURIComponent(endDate));
    if (symbolFilter) qs.push("symbol=" + encodeURIComponent(symbolFilter));
    qs.push("trader=" + encodeURIComponent(traderFilter || "all"));
    return qs.join("&");
  }

  function loadSubbook() {
    loading = true;
    loadError = "";
    paint();
    return apiJson("/api/reports/subbook?" + buildSubbookQs()).then(function (res) {
      loading = false;
      if (!res || res.ok === false) {
        loadError = (res && res.error) || "加载分账报告失败";
        paint();
        return;
      }
      subData = res;
      if (!startDate && res.start_date) startDate = res.start_date;
      if (!endDate && res.end_date) endDate = res.end_date;
      if (!batchOwnerId) {
        var act = (res.people || []).filter(function (p) { return p && p.active !== false; });
        batchOwnerId = res.default_owner || (act[0] && act[0].id) || "partner";
      }
      paint();
    }).catch(function () {
      loading = false;
      loadError = "网络异常，无法加载分账报告";
      paint();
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
    var all = (subData && subData.fills) || [];
    return all.filter(matchSession);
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
    var cls = f.source_kind === "verified" ? "dui-badge is-ok" : (f.source_kind === "live_pending" ? "dui-badge is-warn" : "dui-badge");
    var tip = f.source_kind === "verified" ? "与 Flex 官方对账单核平" : (f.source_kind === "flex_backfill" ? "由 Flex 对账单自动补齐" : "美股收盘出对账单后自动核平");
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
        value: symbolFilter,
        tip: "按代码或公司中文简称筛选"
      }) +
      U.button({ label: "重置", attr: 'data-sb-reset="1"', tip: "清空筛选条件" }) +
      '<div class="dui-spacer">' +
        U.button({ label: syncing ? "对账中…" : "对账", attr: 'data-sb-sync="1"', tip: "同步当前会话实时成交" }) +
        U.button({ label: flexSyncing ? "同步中…" : "同步", attr: 'data-sb-sync-flex="1"', tip: "拉取 IBKR Flex 日结对账单" }) +
        U.button({ label: "导出", href: csvHref(), tip: "导出当前视图 CSV" }) +
      "</div>";

    var curKey = traderFilter || "all";
    var card = (d && d.cards && (d.cards[curKey] || d.cards.all)) || {};
    var owners = (d && d.owners) || [];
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

    var row2 =
      U.segmented({
        attr: "data-lg-tab",
        value: activeTab,
        items: [
          { id: "pnl", label: "已实现", tip: "按日按标的合并后的 FIFO 已实现盈亏" },
          { id: "positions", label: "未实现", tip: "当前实盘未平仓浮动盈亏" },
          { id: "fills", label: "成交明细", tip: "按挂单折叠的美东交易明细与对账状态" },
          { id: "best_time", label: "时段", tip: "按美东时段统计胜率与净盈亏" }
        ]
      }) +
      U.select({
        dataAttr: 'data-sb-owner="1"',
        value: curKey,
        tip: ownerTip || "按归属筛选",
        options: ownerDropdownOptions(d)
      }) +
      basisHtml +
      '<div class="dui-spacer">' +
        U.inlineStats([
          { label: "已实现", value: U.fmtNum(card.trade_net_pnl_usd != null ? card.trade_net_pnl_usd : card.net_pnl_usd, true), cls: U.pnlCls(card.trade_net_pnl_usd != null ? card.trade_net_pnl_usd : card.net_pnl_usd), tip: ownerTip || "当前区间股票已实现净盈亏" },
          { label: "未实现", value: U.fmtNum(card.unrealized_pnl_usd || 0, true), cls: U.pnlCls(card.unrealized_pnl_usd || 0), tip: "当前实盘未实现持仓盈亏" }
        ]) +
      "</div>";

    return U.topPanel([row1, row2]);
  }

  function csvHref() {
    var qs = buildSubbookQs();
    if (activeTab === "fills") return "/api/reports/fills.csv?" + qs;
    if (activeTab === "positions") return "/api/reports/positions.csv?" + qs;
    return "/api/reports/subbook.csv?" + qs;
  }

  function renderPnlTable(d, U) {
    var rows = ((d && d.round_trips) || []).map(function (rt) {
      var cls = "is-click" + (highlightSym && rt.symbol === highlightSym ? " is-marked" : "");
      return {
        rowCls: cls,
        rowAttr: 'data-lg-rt="' + U.esc(rt.round_trip_id) + '"',
        tip: "点击进入已实现独立详情页（含归属设置与完整成交明细）",
        cells: [
          { html: U.esc(rt.trade_date || "--") },
          { html: '<div class="dui-sym-main">' + U.esc(rt.symbol) + "</div>" + (rt.name_zh ? '<div class="dui-sym-sub">' + U.esc(rt.name_zh) + "</div>" : "") },
          { html: U.esc(rt.direction_zh || "--") },
          { html: U.fmtQty(rt.qty) },
          { html: rt.open_avg_price != null ? Number(rt.open_avg_price).toFixed(2) : "--" },
          { html: rt.close_avg_price != null ? Number(rt.close_avg_price).toFixed(2) : "--" },
          { html: U.fmtNum(-Math.abs(rt.comm_usd || 0), true), cls: "dui-muted" },
          { html: U.fmtNum(rt.net_pnl_usd, true), cls: U.pnlCls(rt.net_pnl_usd) },
          { html: U.esc(rt.trader_name || rt.trader_id || "--") }
        ]
      };
    });
    return U.expandableTable({
      columns: [
        { label: "日期" }, { label: "股票" }, { label: "方向" },
        { label: "数量", align: "right" }, { label: "买均价", align: "right" }, { label: "卖均价", align: "right" },
        { label: "佣金", align: "right" }, { label: "净盈亏", align: "right" }, { label: "归属" }
      ],
      rows: rows,
      emptyText: "当前筛选条件下暂无已实现平仓记录"
    });
  }

  function renderPositionsTable(d, U) {
    var rows = ((d && d.open_lots) || []).map(function (lot) {
      var cls = "is-click" + (highlightSym && lot.symbol === highlightSym ? " is-marked" : "");
      return {
        rowCls: cls,
        rowAttr: 'data-lg-lot="' + U.esc(lot.lot_key) + '"',
        tip: "点击进入未实现持仓独立详情页",
        cells: [
          { html: '<div class="dui-sym-main">' + U.esc(lot.symbol) + "</div>" + (lot.name_zh ? '<div class="dui-sym-sub">' + U.esc(lot.name_zh) + "</div>" : "") },
          { html: U.esc(lot.direction_zh || "多") },
          { html: U.fmtQty(lot.qty) },
          { html: lot.cost_price != null ? Number(lot.cost_price).toFixed(2) : "--" },
          { html: lot.market_price != null ? Number(lot.market_price).toFixed(2) : "--" },
          { html: U.fmtNum(lot.market_value_usd, false) },
          { html: U.fmtNum(lot.unrealized_pnl_usd, true), cls: U.pnlCls(lot.unrealized_pnl_usd) },
          { html: lot.unrealized_pct != null ? Number(lot.unrealized_pct).toFixed(2) + "%" : "--", cls: U.pnlCls(lot.unrealized_pct) },
          { html: U.esc(lot.trader_name || lot.trader_id || "--") }
        ]
      };
    });
    return U.expandableTable({
      columns: [
        { label: "股票" }, { label: "方向" }, { label: "数量", align: "right" },
        { label: "成本价", align: "right" }, { label: "现价", align: "right" }, { label: "市值", align: "right" },
        { label: "浮动盈亏", align: "right" }, { label: "浮盈%", align: "right" }, { label: "归属" }
      ],
      rows: rows,
      emptyText: "当前无未实现持仓"
    });
  }

  function renderFillsTable(d, U) {
    var fills = visibleFills();
    var selKeys = Object.keys(selectedOrderKeys).filter(function (k) { return selectedOrderKeys[k]; });
    var activePeople = ((d && d.people) || []).filter(function (p) { return p && p.active !== false; });
    var batchHtml = "";
    if (selKeys.length > 0 && activePeople.length) {
      batchHtml =
        '<div class="dui-batch-bar">' +
          "<span>已勾选 " + selKeys.length + " 笔挂单，批量改归属为：</span>" +
          U.select({
            dataAttr: 'data-sb-batch-sel="1"',
            value: batchOwnerId,
            options: activePeople.map(function (p) { return { id: p.id, label: p.name }; })
          }) +
          U.button({ label: "应用改归属", primary: true, attr: 'data-sb-batch-apply="1"' }) +
          U.button({ label: "清空选择", attr: 'data-sb-batch-clear="1"' }) +
        "</div>";
    }

    var allChecked = fills.length > 0 && fills.every(function (f) { return !!selectedOrderKeys[f.order_key]; });
    var rows = fills.map(function (f) {
      var chk = '<input type="checkbox" class="dui-chk" data-sb-chk="' + U.esc(f.order_key) + '"' + (selectedOrderKeys[f.order_key] ? " checked" : "") + ">";
      return {
        rowCls: "is-click",
        rowAttr: 'data-lg-fill="' + U.esc(f.order_key) + '"',
        tip: "点击弹窗查看挂单拆单执行明细（1..N 笔）",
        cells: [
          { html: chk },
          { html: U.esc(f.trade_date || "--") },
          { html: U.esc(f.time_hkt || "--") },
          { html: '<div class="dui-sym-main">' + U.esc(f.symbol) + "</div>" + (f.name_zh ? '<div class="dui-sym-sub">' + U.esc(f.name_zh) + "</div>" : "") },
          { html: '<span class="' + (f.side === "BOT" ? "dui-buy" : "dui-sell") + '">' + U.esc(f.side_zh || f.side) + "</span>" },
          { html: U.fmtQty(f.qty) },
          { html: f.avg_price != null ? Number(f.avg_price).toFixed(2) : "--" },
          { html: U.fmtNum(f.amount_usd, false) },
          { html: U.fmtNum(-Math.abs(f.comm_usd || 0), true), cls: "dui-muted" },
          { html: renderReconcileText(f, U) },
          { html: renderStatusAction(f, U) },
          { html: U.esc(f.trader_name || f.trader_id || "--") }
        ]
      };
    });

    var chkHead = '<input type="checkbox" class="dui-chk" data-sb-chk-all="1"' + (allChecked ? " checked" : "") + ' title="全选">';
    var headCols = [chkHead, "美东交易日", "时间(香港)", "代码", "方向", "数量", "成交价", "成交额", "佣金", "对账", "状态", "归属"];
    var tblBody = rows.length ? rows.map(function (r) {
      return '<tr class="' + U.esc(r.rowCls) + '" ' + r.rowAttr + ' data-tip="' + U.esc(r.tip) + '">' +
        r.cells.map(function (c, idx) {
          var cls = (idx >= 5 && idx <= 8 ? "num " : "") + (c.cls || "");
          return "<td" + (cls.trim() ? ' class="' + U.esc(cls.trim()) + '"' : "") + ">" + c.html + "</td>";
        }).join("") +
      "</tr>";
    }).join("") : '<tr><td colspan="12" class="dui-empty">当前筛选条件下暂无成交记录</td></tr>';

    return batchHtml + '<div class="dui-tablewrap"><table class="dui-tbl"><thead id="lg-fills-thead"><tr>' +
      headCols.map(function (lbl, idx) {
        var rz = idx > 0 ? '<span class="rz" data-rz="' + idx + '"></span>' : "";
        return "<th" + (idx >= 5 && idx <= 8 ? ' class="num"' : "") + ">" + (idx === 0 ? lbl : U.esc(lbl)) + rz + "</th>";
      }).join("") +
    "</tr></thead><tbody>" + tblBody + "</tbody></table></div>";
  }

  function paint() {
    var histEl = typeof document !== "undefined" && document.getElementById("history-panel");
    if (histEl) histEl.hidden = (activeTab !== "nav");
    var host = typeof document !== "undefined" && document.getElementById("ledger-root");
    var U = ui();
    if (!host || !U) return;

    if (detailView && subData && root.LedgerDetail) {
      var list = detailView.kind === "realized" ? (subData.round_trips || []) : (subData.open_lots || []);
      var keyProp = detailView.kind === "realized" ? "round_trip_id" : "lot_key";
      var item = list.find(function (x) { return x[keyProp] === detailView.id; });
      if (!item && detailView.fallbackId) {
        item = list.find(function (x) { return x[keyProp] === detailView.fallbackId; });
      }
      if (item) {
        if (!loading) detailView.fallbackId = "";
        var modalHtml = modalFill ? root.LedgerDetail.renderFillsModal(modalFill, U) : "";
        host.innerHTML = root.LedgerDetail.renderDetailView({
          kind: detailView.kind,
          item: item,
          people: subData.people || []
        }) + modalHtml;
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
        trader: traderFilter || "all",
        start: startDate,
        end: endDate,
        symbol: symbolFilter
      });
    } else if (activeTab === "positions") {
      bodyHtml = renderPositionsTable(d, U);
    } else if (activeTab === "fills") {
      bodyHtml = renderFillsTable(d, U);
    } else {
      bodyHtml = renderPnlTable(d, U);
    }

    var modalHtml2 = (modalFill && root.LedgerDetail) ? root.LedgerDetail.renderFillsModal(modalFill, U) : "";
    host.innerHTML = topHtml + bodyHtml + modalHtml2;
    var fillsThead = typeof document !== "undefined" && document.getElementById("lg-fills-thead");
    if (fillsThead && root.DeskTable && root.DeskTable.bindHeaderInteractions) {
      root.DeskTable.bindHeaderInteractions(fillsThead, { pageId: "ledger_fills" });
    }
    if (activeTab === "best_time" && root.LedgerTimeView && root.LedgerTimeView.afterMount) {
      root.LedgerTimeView.afterMount(host, paint);
    }
  }

  function applyDetailOwnerChange(nextOwner) {
    if (!detailView || !subData) return;
    var list = detailView.kind === "realized" ? (subData.round_trips || []) : (subData.open_lots || []);
    var keyProp = detailView.kind === "realized" ? "round_trip_id" : "lot_key";
    var item = list.find(function (x) { return x[keyProp] === detailView.id; });
    if (!item || !nextOwner) return;

    var req;
    if (item.switch_targets && item.switch_targets.length) {
      req = apiJson("/api/bookkeeping/entries/batch-owner", {
        method: "POST",
        json: { targets: item.switch_targets, owner_id: nextOwner }
      });
    } else if (detailView.kind === "unrealized" && item.symbol) {
      req = apiJson("/api/reports/traders/assign", {
        method: "POST",
        json: { exec_ids: [], position_symbol: item.symbol, trader_id: nextOwner }
      });
    } else {
      return;
    }
    req.then(function (r) {
      if (r && r.ok) {
        detailView.fallbackId = detailView.id;
        if (detailView.kind === "realized" && item.round_trip_id) {
          var parts = item.round_trip_id.split("|");
          parts[parts.length - 1] = nextOwner;
          detailView.id = parts.join("|");
        } else if (detailView.kind === "unrealized" && item.lot_key) {
          var p2 = item.lot_key.split("|");
          p2[p2.length - 1] = nextOwner;
          detailView.id = p2.join("|");
        }
        toast("归属已更新");
        loadSubbook();
      } else {
        toast((r && r.error) || "改属失败", "error");
        paint();
      }
    });
  }

  function bindHost(host) {
    if (bound) return;
    bound = true;
    host.addEventListener("click", function (ev) {
      var t = ev.target;
      if (!t || !t.closest) return;
      if (t.hasAttribute && t.hasAttribute("data-dui-mask")) {
        modalFill = null;
        paint();
        return;
      }
      if (t.closest("[data-dui-close]")) {
        modalFill = null;
        paint();
        return;
      }
      if (t.closest("[data-sb-retry]")) { loadSubbook(); return; }
      if (t.closest("[data-ld-back]")) { detailView = null; modalFill = null; paint(); return; }

      var jpRt = t.closest("[data-ld-jump-rt]");
      if (jpRt) {
        modalFill = null;
        detailView = null;
        highlightSym = jpRt.getAttribute("data-ld-jump-rt") || "";
        activeTab = "pnl";
        paint();
        return;
      }
      var jpPos = t.closest("[data-ld-jump-pos]");
      if (jpPos) {
        modalFill = null;
        detailView = null;
        highlightSym = jpPos.getAttribute("data-ld-jump-pos") || "";
        activeTab = "positions";
        paint();
        return;
      }

      var jumpSt = t.closest("[data-lg-jump-status]");
      if (jumpSt) {
        ev.stopPropagation();
        highlightSym = jumpSt.getAttribute("data-sym") || "";
        activeTab = jumpSt.getAttribute("data-lg-jump-status") || "pnl";
        detailView = null;
        paint();
        return;
      }

      var tabBtn = t.closest("[data-lg-tab]");
      if (tabBtn) {
        detailView = null;
        modalFill = null;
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
        datePreset = "month";
        startDate = "";
        endDate = "";
        sessionFilter = "all";
        timeFrom = "";
        timeTo = "";
        symbolFilter = "";
        traderFilter = "all";
        highlightSym = "";
        selectedOrderKeys = {};
        loadSubbook();
        return;
      }

      if (t.closest("[data-sb-sync]")) {
        if (syncing) return;
        syncing = true;
        paint();
        apiJson("/api/ledger/sync-fills", { method: "POST" }).finally(function () {
          syncing = false;
          toast("已同步当前会话成交");
          loadSubbook();
        });
        return;
      }

      if (t.closest("[data-sb-sync-flex]")) {
        if (flexSyncing) return;
        flexSyncing = true;
        paint();
        apiJson("/api/ledger/sync-flex", { method: "POST" }).then(function (r) {
          toast((r && r.ok) ? "Flex 对账单已同步" : ((r && r.error) || "Flex 同步失败"), (r && r.ok) ? "info" : "error");
        }).finally(function () {
          flexSyncing = false;
          loadSubbook();
        });
        return;
      }

      if (t.closest("[data-sb-batch-clear]")) {
        selectedOrderKeys = {};
        paint();
        return;
      }

      if (t.closest("[data-sb-batch-apply]")) {
        var targets = [];
        visibleFills().forEach(function (f) {
          if (selectedOrderKeys[f.order_key]) {
            (f.exec_ids || []).forEach(function (eid) { targets.push({ kind: "exec", id: eid }); });
          }
        });
        if (!targets.length || !batchOwnerId) return;
        apiJson("/api/bookkeeping/entries/batch-owner", {
          method: "POST",
          json: { targets: targets, owner_id: batchOwnerId }
        }).then(function (r) {
          if (r && r.ok) {
            selectedOrderKeys = {};
            toast("已批量更新 " + r.updated_count + " 笔归属");
            loadSubbook();
          } else {
            toast((r && r.error) || "批量改属失败", "error");
          }
        });
        return;
      }

      var loRow = t.closest("[data-ld-open-order]");
      if (loRow && detailView && subData) {
        var okey = loRow.getAttribute("data-ld-open-order");
        var list = detailView.kind === "realized" ? (subData.round_trips || []) : (subData.open_lots || []);
        var keyProp = detailView.kind === "realized" ? "round_trip_id" : "lot_key";
        var curItem = list.find(function (x) { return x[keyProp] === detailView.id; });
        var foundLo = curItem && (curItem.linked_orders || []).find(function (x) { return x.order_key === okey; });
        if (foundLo) { modalFill = foundLo; paint(); }
        return;
      }

      var rtRow = t.closest("[data-lg-rt]");
      if (rtRow) {
        detailView = { kind: "realized", id: rtRow.getAttribute("data-lg-rt") || "" };
        paint();
        return;
      }

      var lotRow = t.closest("[data-lg-lot]");
      if (lotRow) {
        detailView = { kind: "unrealized", id: lotRow.getAttribute("data-lg-lot") || "" };
        paint();
        return;
      }

      if (t.type === "checkbox" || t.closest("input[type=checkbox]")) return;
      var fillRow = t.closest("[data-lg-fill]");
      if (fillRow) {
        var fk = fillRow.getAttribute("data-lg-fill");
        var foundFill = visibleFills().find(function (x) { return x.order_key === fk; });
        if (foundFill) { modalFill = foundFill; paint(); }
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
        var k = t.getAttribute("data-sb-chk");
        if (t.checked) selectedOrderKeys[k] = true;
        else delete selectedOrderKeys[k];
        paint();
        return;
      }
      if (t.hasAttribute("data-sb-owner")) {
        traderFilter = t.value || "all";
        selectedOrderKeys = {};
        loadSubbook();
        return;
      }
      if (t.hasAttribute("data-sb-batch-sel")) {
        batchOwnerId = t.value || "";
        return;
      }
      if (t.hasAttribute("data-sb-session")) {
        sessionFilter = t.value || "all";
        paint();
        return;
      }
      if (t.id === "lg-start") { datePreset = "custom"; startDate = t.value || ""; loadSubbook(); return; }
      if (t.id === "lg-end") { datePreset = "custom"; endDate = t.value || ""; loadSubbook(); return; }
      if (t.id === "lg-tfrom") { timeFrom = t.value || ""; paint(); return; }
      if (t.id === "lg-tto") { timeTo = t.value || ""; paint(); return; }
      if (t.hasAttribute("data-ld-owner")) {
        applyDetailOwnerChange(t.value || "");
      }
    });

    host.addEventListener("input", function (ev) {
      var t = ev.target;
      if (!t || !t.getAttribute) return;
      if (t.hasAttribute("data-sb-sym")) {
        symbolFilter = (t.value || "").trim().toUpperCase();
        clearTimeout(symTimer);
        symTimer = setTimeout(loadSubbook, 220);
      }
    });
  }

  function applyHashTab() {
    var h = (root.location && root.location.hash) || "";
    if (h.indexOf("tab=fills") >= 0) activeTab = "fills";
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
    detailView = null;
    modalFill = null;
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
      if (h.indexOf("#returns") === 0) {
        applyHashTab();
        detailView = null;
        loadSubbook();
      }
    });
    root.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape" && modalFill) {
        modalFill = null;
        paint();
      }
    });
  }

  root.LedgerPage = { refresh: loadSubbook, boot: boot, openWithFilter: openWithFilter };
  root.LedgerBoard = { load: loadSubbook, refresh: loadSubbook };
  if (typeof document !== "undefined") {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
    else boot();
  }
})(typeof window !== "undefined" ? window : globalThis);
