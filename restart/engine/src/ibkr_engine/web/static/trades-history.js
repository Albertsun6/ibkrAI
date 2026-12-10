/* 挂单级可折叠交易历史页面（#trades，window.TradesHistory，ADR-0019）。100% 经由 window.DeskUI 装配。 */
(function (root) {
  "use strict";

  var state = {
    preset: "month",
    start: "",
    end: "",
    session: "all",
    timeFrom: "",
    timeTo: "",
    side: "all",
    trader: "all",
    symbol: "",
    data: null,
    loading: false,
    error: "",
    expanded: {},
    reqSeq: 0,
    bound: false
  };

  function ui() { return root.DeskUI; }

  function csrfToken() {
    var m = typeof document !== "undefined" && document.querySelector && document.querySelector('meta[name="ibkr-csrf"]');
    return m ? (m.getAttribute("content") || "") : "";
  }

  function apiJson(url, opts) {
    var o = Object.assign({}, opts || {});
    if (o.json === undefined && o.body && typeof o.body === "object") {
      o.json = o.body;
      delete o.body;
    }
    if (root.DeskCore && typeof root.DeskCore.apiJson === "function") {
      return root.DeskCore.apiJson(url, o);
    }
    var headers = Object.assign({ Accept: "application/json" }, o.headers || {});
    var method = String(o.method || "GET").toUpperCase();
    var payload = o.json !== undefined ? o.json : o.body;
    if (method !== "GET" && method !== "HEAD") {
      var tok = csrfToken();
      if (tok) headers["X-CSRF-Token"] = tok;
      if (payload !== undefined && !headers["Content-Type"]) {
        headers["Content-Type"] = "application/json";
      }
    }
    return fetch(url, {
      method: method,
      credentials: "same-origin",
      headers: headers,
      body: payload !== undefined ? (typeof payload === "string" ? payload : JSON.stringify(payload)) : undefined
    }).then(function (r) {
      return r.json().catch(function () { return { ok: false, error: "请求失败" }; });
    });
  }

  function toast(msg, kind) {
    if (root.DeskCore && typeof root.DeskCore.toast === "function") {
      root.DeskCore.toast(msg, kind || "info");
    }
  }

  function buildQuery() {
    var qs = [];
    if (state.preset) qs.push("preset=" + encodeURIComponent(state.preset));
    if (state.preset === "custom") {
      if (state.start) qs.push("start=" + encodeURIComponent(state.start));
      if (state.end) qs.push("end=" + encodeURIComponent(state.end));
    }
    if (state.session && state.session !== "all") qs.push("session=" + encodeURIComponent(state.session));
    if (state.session === "custom") {
      if (state.timeFrom) qs.push("time_from=" + encodeURIComponent(state.timeFrom));
      if (state.timeTo) qs.push("time_to=" + encodeURIComponent(state.timeTo));
    }
    if (state.side && state.side !== "all") qs.push("side=" + encodeURIComponent(state.side));
    if (state.trader && state.trader !== "all") qs.push("trader=" + encodeURIComponent(state.trader));
    if (state.symbol) qs.push("symbol=" + encodeURIComponent(state.symbol));
    return qs.join("&");
  }

  function activePeople() {
    var list = (state.data && state.data.people) || [];
    return list.filter(function (p) { return p && p.active !== false; });
  }

  function allPeople() {
    return (state.data && state.data.people) || [];
  }

  function allExpandableKeys() {
    var orders = (state.data && state.data.orders) || [];
    return orders.filter(function (o) { return (o.fill_count || 1) > 1; }).map(function (o) { return o.order_key; });
  }

  function isAllExpanded() {
    var keys = allExpandableKeys();
    if (!keys.length) return false;
    return keys.every(function (k) { return !!state.expanded[k]; });
  }

  function render() {
    var host = typeof document !== "undefined" ? document.getElementById("trades-root") : null;
    var U = ui();
    if (!host || !U) return;

    var d = state.data || {};
    var st = d.stats || { order_count: 0, fill_count: 0, total_qty: 0, total_amount_usd: 0, total_fee_usd: 0 };
    var orders = d.orders || [];
    var actPeople = activePeople();
    var allP = allPeople();
    var defTid = d.default_trader || (actPeople[0] && actPeople[0].id) || "me";
    var q = buildQuery();
    var csvUrl = "/api/trades/history.csv" + (q ? "?" + q : "");

    var row1 =
      U.inlineStats([
        { label: "笔数", value: String(st.order_count || 0), tip: "按挂单汇总，分批成交计 1 笔" },
        { label: "数量", value: U.fmtQty(st.total_qty || 0), tip: "当前筛选总成交股数" },
        { label: "成交额", value: U.fmtNum(st.total_amount_usd || 0, false), tip: "当前筛选成交总金额（折算美金）" },
        { label: "费用", value: U.fmtNum(st.total_fee_usd || 0, false), tip: "佣金与规费合计" }
      ]) +
      '<div class="dui-spacer">' +
        U.select({
          id: "th-default-trader",
          value: defTid,
          tip: "未单独标记挂单的默认归属交易人",
          options: actPeople.map(function (p) { return { id: p.id, label: "默认: " + p.name }; })
        }) +
        U.button({
          id: "th-toggle-all",
          label: isAllExpanded() ? "全部收起" : "全部展开",
          tip: "展开或收起所有分批成交挂单"
        }) +
        U.button({
          label: "导出",
          href: csvUrl,
          tip: "导出当前筛选交易历史 CSV"
        }) +
      "</div>";

    var traderOpts = [{ id: "all", label: "全部交易人" }].concat(
      allP.map(function (p) {
        return { id: p.id, label: p.active === false ? (p.name + " (停用)") : p.name };
      })
    );

    var row2 =
      U.dateQuick({
        preset: state.preset,
        presetAttr: "data-th-preset",
        startId: "th-start",
        endId: "th-end",
        start: state.start || d.start_date || "",
        end: state.end || d.end_date || ""
      }) +
      U.sessionPicker({
        selectId: "th-session",
        value: state.session,
        fromId: "th-tfrom",
        toId: "th-tto",
        from: state.timeFrom,
        to: state.timeTo
      }) +
      U.segmented({
        attr: "data-th-side",
        value: state.side,
        tip: "买卖方向筛选",
        items: [
          { id: "all", label: "全部" },
          { id: "BOT", label: "买入" },
          { id: "SLD", label: "卖出" }
        ]
      }) +
      U.select({
        id: "th-trader",
        value: state.trader,
        tip: "按交易人筛选",
        options: traderOpts
      }) +
      U.input({
        id: "th-sym",
        cls: "dui-inp-sym",
        placeholder: "代码",
        value: state.symbol,
        tip: "按代码或名称筛选"
      }) +
      U.button({
        id: "th-reset",
        label: "重置",
        tip: "恢复本月全部筛选"
      });

    var columns = [
      { label: "标的", tip: "点击含分批标记的挂单行可展开子成交" },
      { label: "方向" },
      { label: "数量", align: "right" },
      { label: "时间", tip: "美东时间（ET）" },
      { label: "成交价", align: "right" },
      { label: "成交额", align: "right" },
      { label: "费用", align: "right", tip: "佣金与规费独立列示" },
      { label: "交易人", tip: "点击下拉标记该笔挂单交易人" }
    ];

    var rows = orders.map(function (o) {
      var multi = (o.fill_count || 1) > 1;
      var open = multi && !!state.expanded[o.order_key];
      var subParts = [];
      if (multi) subParts.push((open ? "▾ " : "▸ ") + o.fill_count);
      if (o.exchange) subParts.push(o.exchange);
      var symHtml = '<div class="dui-sym-main">' + U.esc(o.symbol) + "</div>" +
        (subParts.length ? '<div class="dui-sym-sub">' + U.esc(subParts.join(" · ")) + "</div>" : "");

      var sideCls = o.side === "BOT" ? "dui-buy" : "dui-sell";
      var rowTraderOpts = actPeople.map(function (p) { return { id: p.id, label: p.name }; });
      if (o.trader_id && !rowTraderOpts.some(function (x) { return x.id === o.trader_id; })) {
        rowTraderOpts.push({ id: o.trader_id, label: o.trader_name || o.trader_id });
      }
      var selCls = o.manual_trader_id ? "is-marked" : "is-muted";
      var traderHtml = U.select({
        dataAttr: 'data-th-assign="' + U.esc(o.order_key) + '"',
        cls: selCls,
        value: o.trader_id || defTid,
        tip: o.manual_trader_id ? "已手动标记" : "跟随默认交易人",
        options: rowTraderOpts
      });

      var children = open ? (o.fills || []).map(function (f) {
        return {
          cells: [
            { html: '<span class="dui-muted">' + U.esc(f.exchange || o.exchange || "--") + "</span>" },
            { html: '<span class="' + sideCls + '">' + U.esc(o.side_zh) + "</span>" },
            { html: U.fmtQty(f.qty) },
            { html: U.esc(f.time_et || f.datetime_et || "") },
            { html: U.fmtNum(f.price, false) },
            { html: U.fmtNum(f.amount_usd, false) },
            { html: U.fmtNum(f.fee_usd, false) },
            { html: "" }
          ]
        };
      }) : [];

      return {
        rowCls: multi ? "is-expandable" : "",
        rowAttr: multi ? ('data-th-expand="' + U.esc(o.order_key) + '"') : "",
        cells: [
          { html: symHtml, tip: o.name_zh || "" },
          { html: '<span class="' + sideCls + '">' + U.esc(o.side_zh) + "</span>" },
          { html: U.fmtQty(o.qty) },
          { html: U.esc(o.datetime_et || ""), tip: U.SESSION_TIPS[o.session] || "" },
          { html: U.fmtNum(o.avg_price, false) },
          { html: U.fmtNum(o.amount_usd, false) },
          { html: U.fmtNum(o.fee_usd, false) },
          { html: traderHtml }
        ],
        children: children
      };
    });

    var keepSymFocus = typeof document !== "undefined" && document.activeElement && document.activeElement.id === "th-sym";
    var selStart = keepSymFocus ? document.activeElement.selectionStart : null;
    var selEnd = keepSymFocus ? document.activeElement.selectionEnd : null;

    host.innerHTML = U.topPanel([row1, row2]) +
      (state.loading && !state.data
        ? '<div class="dui-empty">加载中...</div>'
        : state.error
          ? U.errorBlock({ message: state.error, retryAttr: 'data-th-retry="1"' })
          : U.expandableTable({ columns: columns, rows: rows, emptyText: "暂无成交记录" }));

    if (keepSymFocus) {
      var symEl = document.getElementById("th-sym");
      if (symEl && symEl.focus) {
        symEl.focus();
        try { if (selStart !== null) symEl.setSelectionRange(selStart, selEnd); } catch (_e) {}
      }
    }
  }

  function load() {
    var seq = ++state.reqSeq;
    state.loading = true;
    state.error = "";
    if (!state.data) render();
    var q = buildQuery();
    return apiJson("/api/trades/history" + (q ? "?" + q : "")).then(function (res) {
      if (seq !== state.reqSeq) return;
      state.loading = false;
      if (res && res.ok) {
        state.data = res;
        if (!state.start && res.start_date) state.start = res.start_date;
        if (!state.end && res.end_date) state.end = res.end_date;
      } else {
        state.error = (res && (res.error || res.message)) || "交易历史加载失败";
        if (root.DeskCore && root.DeskCore.toast) root.DeskCore.toast(state.error, "error");
      }
      render();
    }).catch(function () {
      if (seq !== state.reqSeq) return;
      state.loading = false;
      state.error = "网络异常，交易历史未刷新";
      if (root.DeskCore && root.DeskCore.toast) root.DeskCore.toast(state.error, "error");
      render();
    });
  }

  var symTimer = null;

  function bindHost() {
    var host = typeof document !== "undefined" ? document.getElementById("trades-root") : null;
    if (!host || state.bound) return;
    state.bound = true;

    host.addEventListener("click", function (ev) {
      var t = ev.target;
      if (!t || !t.closest) return;
      if (t.closest("select, input, a")) return;

      if (t.closest("[data-th-retry]")) { load(); return; }

      var pBtn = t.closest("[data-th-preset]");
      if (pBtn) {
        var nextP = pBtn.getAttribute("data-th-preset") || "month";
        state.preset = nextP;
        if (nextP === "custom" && state.data) {
          state.start = state.start || state.data.start_date || "";
          state.end = state.end || state.data.end_date || "";
          render();
          return;
        }
        load();
        return;
      }

      var sideBtn = t.closest("[data-th-side]");
      if (sideBtn) {
        state.side = sideBtn.getAttribute("data-th-side") || "all";
        load();
        return;
      }

      if (t.closest("#th-toggle-all")) {
        var keys = allExpandableKeys();
        var nextOpen = !isAllExpanded();
        state.expanded = {};
        if (nextOpen) keys.forEach(function (k) { state.expanded[k] = true; });
        render();
        return;
      }

      if (t.closest("#th-reset")) {
        state.preset = "month";
        state.start = "";
        state.end = "";
        state.session = "all";
        state.timeFrom = "";
        state.timeTo = "";
        state.side = "all";
        state.trader = "all";
        state.symbol = "";
        state.expanded = {};
        load();
        return;
      }

      var expRow = t.closest("[data-th-expand]");
      if (expRow) {
        var key = expRow.getAttribute("data-th-expand");
        if (key) {
          state.expanded[key] = !state.expanded[key];
          render();
        }
      }
    });

    host.addEventListener("change", function (ev) {
      var t = ev.target;
      if (!t) return;
      if (t.id === "th-start") { state.start = t.value; state.preset = "custom"; load(); return; }
      if (t.id === "th-end") { state.end = t.value; state.preset = "custom"; load(); return; }
      if (t.id === "th-session") {
        state.session = t.value || "all";
        if (state.session === "custom") {
          state.timeFrom = state.timeFrom || "09:30";
          state.timeTo = state.timeTo || "16:00";
        }
        load();
        return;
      }
      if (t.id === "th-tfrom") { state.timeFrom = t.value; state.session = "custom"; load(); return; }
      if (t.id === "th-tto") { state.timeTo = t.value; state.session = "custom"; load(); return; }
      if (t.id === "th-trader") { state.trader = t.value || "all"; load(); return; }

      if (t.id === "th-default-trader") {
        var defId = t.value;
        apiJson("/api/trades/assign-trader", {
          method: "POST",
          json: { default_person_id: defId }
        }).then(function (res) {
          if (res && res.ok) { toast("已更新默认交易人"); load(); }
          else toast((res && res.error) || "更新失败", "error");
        });
        return;
      }

      if (t.hasAttribute && t.hasAttribute("data-th-assign")) {
        var okey = t.getAttribute("data-th-assign");
        var orders = (state.data && state.data.orders) || [];
        var found = orders.filter(function (o) { return o.order_key === okey; })[0];
        if (!found) return;
        apiJson("/api/trades/assign-trader", {
          method: "POST",
          json: { exec_ids: found.exec_ids || [], person_id: t.value }
        }).then(function (res) {
          if (res && res.ok) { load(); }
          else toast((res && res.error) || "标记失败", "error");
        });
      }
    });

    host.addEventListener("input", function (ev) {
      var t = ev.target;
      if (!t || t.id !== "th-sym") return;
      state.symbol = (t.value || "").trim().toUpperCase();
      clearTimeout(symTimer);
      symTimer = setTimeout(load, 220);
    });
  }

  function open() {
    bindHost();
    return load();
  }

  function openWithFilter(flt) {
    var f = flt || {};
    if (f.preset !== undefined) state.preset = f.preset || "month";
    if (f.start !== undefined) state.start = f.start || "";
    if (f.end !== undefined) state.end = f.end || "";
    if (f.session !== undefined) state.session = f.session || "all";
    if (f.timeFrom !== undefined) state.timeFrom = f.timeFrom || "";
    if (f.timeTo !== undefined) state.timeTo = f.timeTo || "";
    if (f.side !== undefined) state.side = f.side || "all";
    if (f.trader !== undefined) state.trader = f.trader || "all";
    if (f.symbol !== undefined) state.symbol = f.symbol || "";
    if (typeof location !== "undefined" && location.hash !== "#trades") {
      location.hash = "trades";
    } else {
      open();
    }
  }

  root.TradesHistory = {
    open: open,
    refresh: load,
    openWithFilter: openWithFilter,
    render: render,
    _state: state
  };
})(typeof window !== "undefined" ? window : globalThis);
