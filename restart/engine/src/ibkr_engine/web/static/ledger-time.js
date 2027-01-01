/* 报告页「最佳时间 & 盈亏分析」子模块（window.LedgerTimeView，ADR-0019）。100% 经由 window.DeskUI 装配。 */
(function (root) {
  "use strict";

  var state = {
    preset: "month",
    start: "",
    end: "",
    trader: "all",
    symbol: "",
    basis: "entry",
    view: "best_time",
    data: null,
    loading: false,
    error: "",
    reqSeq: 0,
    boundHost: null,
    embedded: false,
    extSig: ""
  };

  function ui() { return root.DeskUI; }

  function apiJson(url) {
    if (root.DeskCore && typeof root.DeskCore.apiJson === "function") {
      return root.DeskCore.apiJson(url, {});
    }
    return fetch(url, { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) { return r.json().catch(function () { return { ok: false }; }); });
  }

  function buildQuery() {
    var qs = ["time_basis=" + encodeURIComponent(state.basis)];
    if (state.preset) qs.push("preset=" + encodeURIComponent(state.preset));
    if (state.preset === "custom") {
      if (state.start) qs.push("start=" + encodeURIComponent(state.start));
      if (state.end) qs.push("end=" + encodeURIComponent(state.end));
    }
    if (state.trader && state.trader !== "all") qs.push("trader=" + encodeURIComponent(state.trader));
    if (state.symbol) qs.push("symbol=" + encodeURIComponent(state.symbol));
    return qs.join("&");
  }

  function buildHtml() {
    var U = ui();
    if (!U) return "";
    var d = state.data || {};
    var sum = d.summary || { gross_win_usd: 0, gross_loss_usd: 0, fee_usd: 0, net_pnl_usd: 0, win_rate_pct: null, closed_count: 0 };
    var ta = d.time_analytics || {};
    var meta = ta.meta || {};
    var people = d.people || [];
    var ownersOn = !U.ownersOn || U.ownersOn();

    var exclParts = [];
    if (meta.excluded_no_time_count) exclParts.push("无精确时刻 " + meta.excluded_no_time_count + " 笔");
    if (meta.excluded_non_us_count) exclParts.push("非美股 " + meta.excluded_non_us_count + " 笔");
    var exclTip = exclParts.length
      ? ("时段排名已排除：" + exclParts.join("、"))
      : "基于美东交易时段与钟点聚合";

    var winRateStr = sum.win_rate_pct == null ? "--" : (sum.win_rate_pct.toFixed(1) + "%");
    var row1 =
      U.inlineStats([
        { label: "总盈利", value: U.fmtNum(sum.gross_win_usd || 0, true), cls: "dui-up", tip: "盈利平仓合计" },
        { label: "总亏损", value: U.fmtNum(sum.gross_loss_usd || 0, true), cls: "dui-down", tip: "亏损平仓合计" },
        { label: "费用", value: U.fmtNum(sum.fee_usd || 0, false), tip: "平仓及分摊开仓佣金合计" },
        { label: "净盈亏", value: U.fmtNum(sum.net_pnl_usd || 0, true), cls: U.pnlCls(sum.net_pnl_usd), tip: "总盈利 + 总亏损（已扣佣金）" },
        { label: "胜率", value: winRateStr, badge: String(sum.closed_count || 0), tip: exclTip }
      ]) +
      '<div class="dui-spacer">' +
        U.segmented({
          attr: "data-lt-view",
          value: state.view,
          items: [
            { id: "best_time", label: "最佳时间", tip: exclTip },
            { id: "pnl_rows", label: "平仓明细", tip: "逐笔平仓盈利与亏损分开列示" },
            { id: "by_symbol", label: "按股票", tip: "按标的汇总盈利、亏损与胜率" }
          ]
        }) +
        U.segmented({
          attr: "data-lt-basis",
          value: state.basis,
          tip: "按入场或出场美东时间归桶",
          items: [
            { id: "entry", label: "入场", tip: "按开仓美东时刻归桶" },
            { id: "exit", label: "出场", tip: "按平仓美东时刻归桶" }
          ]
        }) +
      "</div>";

    var traderOpts = [{ id: "all", label: "全部交易人" }].concat(
      people.map(function (p) { return { id: p.id, label: p.active === false ? (p.name + " (停用)") : p.name }; })
    );

    var row2 =
      U.dateQuick({
        preset: state.preset,
        presetAttr: "data-lt-preset",
        startId: "lt-start",
        endId: "lt-end",
        start: state.start || d.start_date || "",
        end: state.end || d.end_date || ""
      }) +
      (ownersOn ? U.select({
        id: "lt-trader",
        value: state.trader,
        tip: "按交易人筛选",
        options: traderOpts
      }) : "") +
      U.input({
        id: "lt-sym",
        cls: "dui-inp-sym",
        placeholder: "代码",
        value: state.symbol,
        tip: "按股票代码筛选"
      }) +
      U.button({
        id: "lt-reset",
        label: "重置",
        tip: "恢复本月全部"
      });

    var bodyHtml = "";
    if (state.loading && !state.data) {
      bodyHtml = '<div class="dui-empty">加载中...</div>';
    } else if (state.error) {
      bodyHtml = U.errorBlock({ message: state.error, retryAttr: 'data-lt-retry="1"' });
    } else if (state.view === "best_time") {
      var sessItems = (ta.by_session || []).map(function (s) {
        var wr = s.win_rate_pct == null ? "--" : (s.win_rate_pct.toFixed(0) + "%");
        var mHtml =
          '<span class="' + U.pnlCls(s.net_pnl_usd) + '">' + U.fmtNum(s.net_pnl_usd, true) + "</span>" +
          ' <span class="dui-muted">· ' + U.esc(wr) + " · " + String(s.closed_count || 0) + "</span>";
        return {
          label: s.label,
          value: s.net_pnl_usd,
          count: s.closed_count,
          tip: "美东 " + s.range_et + " · 盈 " + U.fmtNum(s.gross_win_usd, true) + " / 亏 " + U.fmtNum(s.gross_loss_usd, true),
          leftAttr: 'data-lt-jump-sess="' + U.esc(s.id) + '"',
          metricsHtml: mHtml,
          rightHtml: '<button type="button" class="dui-link" data-lt-jump-sess="' + U.esc(s.id) + '">明细</button>'
        };
      });

      var hourItems = (ta.by_hour || []).map(function (h) {
        var wr = h.win_rate_pct == null ? "--" : (h.win_rate_pct.toFixed(0) + "%");
        var hh = (h.hour_et < 10 ? "0" : "") + h.hour_et;
        var mHtml =
          '<span class="' + U.pnlCls(h.net_pnl_usd) + '">' + U.fmtNum(h.net_pnl_usd, true) + "</span>" +
          ' <span class="dui-muted">· ' + U.esc(wr) + " · " + String(h.closed_count || 0) + "</span>";
        return {
          label: h.label,
          value: h.net_pnl_usd,
          count: h.closed_count,
          tip: "美东 " + h.label + " · 盈 " + U.fmtNum(h.gross_win_usd, true) + " / 亏 " + U.fmtNum(h.gross_loss_usd, true),
          leftAttr: 'data-lt-jump-hour="' + U.esc(hh) + '"',
          metricsHtml: mHtml,
          rightHtml: '<button type="button" class="dui-link" data-lt-jump-hour="' + U.esc(hh) + '">明细</button>'
        };
      });

      bodyHtml = U.barList({ items: sessItems }) +
        (hourItems.length ? U.barList({ items: hourItems }) : "");
    } else if (state.view === "pnl_rows") {
      var pRows = (d.pnl_rows || []).map(function (r) {
        return {
          cells: [
            { html: '<span class="dui-sym-main">' + U.esc(r.symbol) + "</span>", tip: r.name_zh || "" },
            { html: U.esc(r.direction_zh || "") },
            { html: U.fmtQty(r.qty) },
            { html: U.esc(r.datetime_et || ""), tip: "美东平仓时间" },
            { html: r.win_usd > 0 ? ('<span class="dui-up">' + U.fmtNum(r.win_usd, true) + "</span>") : '<span class="dui-muted">--</span>' },
            { html: r.loss_usd < 0 ? ('<span class="dui-down">' + U.fmtNum(r.loss_usd, true) + "</span>") : '<span class="dui-muted">--</span>' },
            { html: U.fmtNum(r.comm_usd, false) },
            { html: '<span class="' + U.pnlCls(r.net_pnl_usd) + '">' + U.fmtNum(r.net_pnl_usd, true) + "</span>" },
            { html: U.esc(r.trader_name || "") }
          ].slice(0, ownersOn ? 9 : 8)
        };
      });
      bodyHtml = U.expandableTable({
        columns: [
          { label: "标的" },
          { label: "方向" },
          { label: "数量", align: "right" },
          { label: "平仓时间", tip: "美东时间（ET）" },
          { label: "盈利", align: "right" },
          { label: "亏损", align: "right" },
          { label: "费用", align: "right" },
          { label: "净盈亏", align: "right" },
          { label: "交易人" }
        ].slice(0, ownersOn ? 9 : 8),
        rows: pRows,
        emptyText: "暂无已平仓记录"
      });
    } else {
      var sRows = (d.by_symbol || []).map(function (s) {
        var wr = s.win_rate_pct == null ? "--" : (s.win_rate_pct.toFixed(1) + "%");
        return {
          cells: [
            { html: '<span class="dui-sym-main">' + U.esc(s.symbol) + "</span>", tip: s.name_zh || "" },
            { html: String(s.closed_count || 0) },
            { html: U.esc(wr) },
            { html: s.win_usd > 0 ? ('<span class="dui-up">' + U.fmtNum(s.win_usd, true) + "</span>") : '<span class="dui-muted">--</span>' },
            { html: s.loss_usd < 0 ? ('<span class="dui-down">' + U.fmtNum(s.loss_usd, true) + "</span>") : '<span class="dui-muted">--</span>' },
            { html: U.fmtNum(s.fee_usd, false) },
            { html: '<span class="' + U.pnlCls(s.net_pnl_usd) + '">' + U.fmtNum(s.net_pnl_usd, true) + "</span>" }
          ]
        };
      });
      bodyHtml = U.expandableTable({
        columns: [
          { label: "标的" },
          { label: "笔数", align: "right" },
          { label: "胜率", align: "right" },
          { label: "盈利", align: "right" },
          { label: "亏损", align: "right" },
          { label: "费用", align: "right" },
          { label: "净盈亏", align: "right" }
        ],
        rows: sRows,
        emptyText: "暂无股票盈亏汇总"
      });
    }

    if (state.embedded) {
      return '<div id="lt-root" class="dui-body">' + bodyHtml + "</div>";
    }
    return '<div id="lt-root" class="dui-body">' + U.topPanel([row1, row2]) + bodyHtml + "</div>";
  }

  function repaint(onPaint) {
    var box = typeof document !== "undefined" ? document.getElementById("lt-root") : null;
    if (box && box.parentNode) {
      var wrap = document.createElement("div");
      wrap.innerHTML = buildHtml();
      var next = wrap.firstChild;
      if (next) {
        box.parentNode.replaceChild(next, box);
        bind(next);
        return;
      }
    }
    if (typeof onPaint === "function") onPaint();
  }

  function load(onPaint) {
    var seq = ++state.reqSeq;
    state.loading = true;
    state.error = "";
    return apiJson("/api/reports/pnl-time?" + buildQuery()).then(function (res) {
      if (seq !== state.reqSeq) return;
      state.loading = false;
      if (res && res.ok) {
        state.data = res;
        if (!state.start && res.start_date) state.start = res.start_date;
        if (!state.end && res.end_date) state.end = res.end_date;
      } else {
        state.error = (res && (res.error || res.message)) || "最佳时间分析加载失败";
        if (root.DeskCore && root.DeskCore.toast) root.DeskCore.toast(state.error, "error");
      }
      repaint(onPaint);
    }).catch(function () {
      if (seq !== state.reqSeq) return;
      state.loading = false;
      state.error = "网络异常，最佳时间分析未刷新";
      if (root.DeskCore && root.DeskCore.toast) root.DeskCore.toast(state.error, "error");
      repaint(onPaint);
    });
  }

  var symTimer = null;

  function bind(el, onPaint) {
    var target = el || (typeof document !== "undefined" ? document.getElementById("lt-root") : null);
    if (!target || target._ltBound) return;
    target._ltBound = true;

    target.addEventListener("click", function (ev) {
      var t = ev.target;
      if (!t || !t.closest) return;

      if (t.closest("[data-lt-retry]")) { load(onPaint); return; }

      var vBtn = t.closest("[data-lt-view]");
      if (vBtn) {
        state.view = vBtn.getAttribute("data-lt-view") || "best_time";
        repaint(onPaint);
        return;
      }

      var bBtn = t.closest("[data-lt-basis]");
      if (bBtn) {
        state.basis = bBtn.getAttribute("data-lt-basis") || "entry";
        load(onPaint);
        return;
      }

      var pBtn = t.closest("[data-lt-preset]");
      if (pBtn) {
        var nextP = pBtn.getAttribute("data-lt-preset") || "month";
        state.preset = nextP;
        if (nextP === "custom" && state.data) {
          state.start = state.start || state.data.start_date || "";
          state.end = state.end || state.data.end_date || "";
          repaint(onPaint);
          return;
        }
        load(onPaint);
        return;
      }

      if (t.closest("#lt-reset")) {
        state.preset = "month";
        state.start = "";
        state.end = "";
        state.trader = "all";
        state.symbol = "";
        load(onPaint);
        return;
      }

      var jsBtn = t.closest("[data-lt-jump-sess]");
      if (jsBtn) {
        var sOpts = {
          preset: state.preset,
          start: state.start,
          end: state.end,
          session: jsBtn.getAttribute("data-lt-jump-sess") || "all",
          trader: state.trader,
          symbol: state.symbol
        };
        if (root.LedgerPage && root.LedgerPage.openWithFilter) root.LedgerPage.openWithFilter(sOpts);
        else if (root.TradesHistory && root.TradesHistory.openWithFilter) root.TradesHistory.openWithFilter(sOpts);
        return;
      }

      var jhBtn = t.closest("[data-lt-jump-hour]");
      if (jhBtn) {
        var hh = jhBtn.getAttribute("data-lt-jump-hour") || "09";
        var hOpts = {
          preset: state.preset,
          start: state.start,
          end: state.end,
          session: "custom",
          timeFrom: hh + ":00",
          timeTo: hh + ":59",
          trader: state.trader,
          symbol: state.symbol
        };
        if (root.LedgerPage && root.LedgerPage.openWithFilter) root.LedgerPage.openWithFilter(hOpts);
        else if (root.TradesHistory && root.TradesHistory.openWithFilter) root.TradesHistory.openWithFilter(hOpts);
      }
    });

    target.addEventListener("change", function (ev) {
      var t = ev.target;
      if (!t) return;
      if (t.id === "lt-start") { state.start = t.value; state.preset = "custom"; load(onPaint); return; }
      if (t.id === "lt-end") { state.end = t.value; state.preset = "custom"; load(onPaint); return; }
      if (t.id === "lt-trader") { state.trader = t.value || "all"; load(onPaint); }
    });

    target.addEventListener("input", function (ev) {
      var t = ev.target;
      if (!t || t.id !== "lt-sym") return;
      state.symbol = (t.value || "").trim().toUpperCase();
      clearTimeout(symTimer);
      symTimer = setTimeout(function () { load(onPaint); }, 220);
    });
  }

  function renderHtml(onPaint, opts) {
    var o = opts || {};
    state.embedded = !!o.embedded;
    if (state.embedded) {
      var nextTrader = o.trader || "all";
      var nextStart = o.start || "";
      var nextEnd = o.end || "";
      var nextSym = String(o.symbol || "").trim().toUpperCase();
      var sig = nextTrader + "|" + nextStart + "|" + nextEnd + "|" + nextSym;
      if (sig !== state.extSig) {
        state.extSig = sig;
        state.trader = nextTrader;
        state.start = nextStart;
        state.end = nextEnd;
        state.preset = (nextStart || nextEnd) ? "custom" : "month";
        state.symbol = nextSym;
        load(onPaint);
      } else if (!state.data && !state.loading) {
        load(onPaint);
      }
      return buildHtml();
    }
    if (!state.data && !state.loading) {
      load(onPaint);
    }
    return buildHtml();
  }

  function setView(v, onPaint) {
    state.view = v || "best_time";
    repaint(onPaint);
  }

  function setBasis(b, onPaint) {
    var next = b === "exit" ? "exit" : "entry";
    var focused = document.activeElement && document.activeElement.hasAttribute("data-lt-basis");
    if (state.basis !== next) state.data = null;
    state.basis = next;
    load(onPaint);
    // 异步返回只替换 lt-root，嵌入模式的口径按钮在外层页头。
    if (typeof onPaint === "function") onPaint();
    if (focused) {
      var button = document.querySelector('#ledger-root [data-lt-basis="' + next + '"]');
      if (button) button.focus();
    }
  }

  function afterMount(host, onPaint) {
    var rootEl = host && host.querySelector ? host.querySelector("#lt-root") : null;
    if (rootEl) bind(rootEl, onPaint);
  }

  root.LedgerTimeView = {
    renderHtml: renderHtml,
    afterMount: afterMount,
    refresh: load,
    setView: setView,
    setBasis: setBasis,
    getView: function () { return state.view; },
    getBasis: function () { return state.basis; },
    _state: state
  };
})(typeof window !== "undefined" ? window : globalThis);
