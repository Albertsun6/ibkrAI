/* 自动交易（#auto-trade）：列表页，点一行进详情页 #auto-trade/编号；新建、修改、回测清单用弹框。界面全用 DeskUI 组件。只记录，不下单。 */
(function (root) {
  "use strict";

  var state = { data: null, error: "", filter: "all", sort: { key: "", dir: 0, mode: "val" }, seq: 0, bound: false, armed: "" };
  var modal = null;  // null | { kind: "plan", planId, touched, wanted } | { kind: "tested" }
  // touched：止损被动过；wanted：用户定的收益比
  var ESC_ID = "auto-trade-modal";

  function $(id) { return document.getElementById(id); }
  function api(url, opts) { return root.DeskCore.apiJson(url, opts); }
  function toast(msg, kind) { root.DeskCore.toast(msg, kind || "info"); }
  function esc(v) { return root.DeskCore.esc(v); }
  function onPage() { return /^#auto-trade([/?]|$)/.test(root.location.hash || ""); }
  function plans() { return (state.data && state.data.plans) || []; }
  function planOf(id) { return plans().find(function (p) { return p.plan_id === id; }); }
  function detailId() {
    var m = /^#auto-trade\/([^?]+)/.exec(root.location.hash || "");
    return m ? decodeURIComponent(m[1]) : "";
  }
  function strategyName(key, full) {
    var s = ((state.data && state.data.strategies) || []).find(function (row) { return row[0] === key; });
    return s ? s[1] + (full ? "：" + s[2] : "") : "只记预测";
  }
  function when(ts) {
    return new Date(ts * 1000).toLocaleString("zh-CN", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });
  }
  function px(v) { return Number(v).toFixed(2); }
  function signed(v) { return (v < 0 ? "-" : "+") + Math.abs(Math.round(v)).toLocaleString("en-US"); }
  function chosenNet(p) {
    var r = p.strategy && p.result && p.result.strategies && p.result.strategies[p.strategy];
    return r && !r.skipped ? r.net : null;
  }

  /* ---------- 列表 ---------- */
  function cell(p, col) {
    if (col.k === "symbol") return { html: esc(p.symbol) + (p.contract ? ' <span class="dui-muted">' + esc(p.contract) + "</span>" : "") };
    if (col.k === "start_ts") return { html: esc(when(p.start_ts)) };
    if (col.k === "end_ts") return { html: esc(when(p.end_ts)) };
    if (col.k === "low" || col.k === "high") return { html: px(p[col.k]) };
    if (col.k === "strategy") return { html: esc(strategyName(p.strategy)) };
    if (col.k === "state") return { html: '<span class="dui-badge">' + esc(p.state) + "</span>" };
    if (col.k === "net") {
      var net = chosenNet(p);
      return net == null ? { html: "--" } : { html: signed(net), cls: root.DeskUI.pnlCls(net) };
    }
    if (col.k === "act" && p.state === "未开始") {
      return { html: '<button type="button" class="dui-link" data-at-edit="' + esc(p.plan_id) + '" data-ai-exempt="destructive">修改</button>' + deleteButton(p, "dui-link is-danger") };
    }
    return { html: "" };
  }
  function deleteButton(p, cls) {
    return '<button type="button" class="' + cls + '" data-at-del="' + esc(p.plan_id) + '" data-ai-exempt="destructive">' +
      (state.armed === p.plan_id ? "确认删除" : "删除") + "</button>";
  }
  function listHtml(U) {
    var rows = plans().filter(function (p) { return state.filter === "all" || p.state === state.filter; });
    var top = U.segmented({
      attr: 'data-ai-exempt="pure-visual" data-at-filter', value: state.filter,
      items: ["all", "未开始", "进行中", "已结束"].map(function (id) { return { id: id, label: id === "all" ? "全部" : id }; })
    }) + '<span class="dui-badge" data-tip="现在只记录预测，不模拟、不下单">只记录</span><div class="dui-spacer">' +
      U.button({ label: "回测清单", attr: 'data-at-tested="1" data-ai-exempt="pure-visual"', tip: "哪些标的可以选策略" }) +
      U.button({ label: "+ 新建", primary: true, attr: 'data-at-new="1" data-ai-exempt="pure-visual"', tip: "记一段时间的最高最低价预测" }) + "</div>";
    return U.topPanel([top]) + U.renderDeskTableBlock({
      pageId: "auto_trade", theadId: "auto-trade-thead", schema: root.LedgerSchemas.getSchema("auto_trade"),
      rows: rows, sort: state.sort, tieKey: function (p) { return p.plan_id; },
      emptyText: plans().length ? "这个状态下没有记录" : "暂无预测",
      rowAttr: function (p) { return 'class="is-click" tabindex="0" data-at-row="' + esc(p.plan_id) + '"'; },
      renderCell: cell
    });
  }

  /* ---------- 详情页 ---------- */
  function detailHtml(U, id) {
    var p = planOf(id);
    var back = U.button({ label: "返回列表", attr: 'data-at-back="1" data-ai-exempt="route-nav"', tip: "返回自动交易列表" });
    if (!p) return U.topPanel([back]) + '<div class="dui-empty">这条预测不存在或已删除</div>';
    var mnq = p.symbol === "MNQ", r = p.result || {}, stats = [
      { label: "开始", value: when(p.start_ts) }, { label: "截止", value: when(p.end_ts) },
      { label: "预测最低", value: px(p.low) }, { label: "预测最高", value: px(p.high) }
    ];
    if (r.low != null) {
      stats.push({ label: "实际最低", value: px(r.low), badge: "差 " + px(Math.abs(p.low - r.low)) }, { label: "实际最高", value: px(r.high), badge: "差 " + px(Math.abs(p.high - r.high)) });
    }
    var acts = p.state === "未开始"
      ? U.button({ label: "修改", attr: 'data-at-edit="' + esc(p.plan_id) + '" data-ai-exempt="destructive"', tip: "开始前可以改" }) + deleteButton(p, "dui-btn")
      : '<span class="dui-badge" data-tip="时间段开始后不能改也不能删">已锁定</span>';
    var html = U.topPanel([back + "<strong>" + esc(p.symbol + (p.contract ? " " + p.contract : "")) + '</strong><span class="dui-badge">' + esc(p.state) + "</span>" +
      '<div class="dui-spacer">' + acts + "</div>"]) +
      '<div class="dui-detail-box">' + U.inlineStats(stats) + "</div>";
    var plan = [{ label: "策略", value: strategyName(p.strategy, true) }];
    if (p.strategy) {
      plan.push(
        mnq ? { label: "主力手数", value: Number(p.capital) } : { label: "资金", value: Number(p.capital).toLocaleString("en-US") + " 美元", tip: "按 4 倍杠杆" },
        { label: "可能猜偏", value: p.dev }, { label: "下方止损", value: px(p.stop_low) }, { label: "上方止损", value: px(p.stop_high) });
    }
    html += '<div class="dui-detail-box">' + U.inlineStats(plan) + (p.strategy ? calcHtml(math(p)) : "") + "</div>";
    var rows = !r.strategies ? [] : state.data.strategies.filter(function (s) { return r.strategies[s[0]]; }).map(function (s) {
      var x = r.strategies[s[0]];
      return { cells: [
        { html: esc(s[1] + "：" + s[2]) + (s[0] === p.strategy ? ' <span class="dui-badge is-ok">你选的</span>' : "") },
        x.skipped ? { html: "没做" } : { html: signed(x.net) + " 美元", cls: U.pnlCls(x.net) }
      ] };
    });
    return html + U.expandableTable({
      columns: [{ label: "策略" }, { label: "模拟盈亏", align: "right" }], rows: rows,
      emptyText: r.note || (p.state === "已结束" ? "还没有模拟结果" : "时间段结束后显示模拟结果")
    });
  }

  function paint() {
    var host = $("auto-trade-root"), U = root.DeskUI;
    if (!host || !U) return;
    if (!host.firstElementChild) host.innerHTML = '<div class="dui-body" id="at-main"></div><div id="at-modal"></div>';
    var id = detailId();
    $("at-main").innerHTML = state.error
      ? U.errorBlock({ message: state.error, retryAttr: 'data-at-retry="1"' })
      : !state.data ? '<div class="dui-empty">加载中…</div>' : id ? detailHtml(U, id) : listHtml(U);
    if (state.data && !id && !state.error) {
      root.LedgerSchemas.bindTable("auto-trade-thead", "auto_trade", state.sort, function (next) { state.sort = next; paint(); }, paint);
    }
    bindOnce(host);
  }

  function load() {
    var seq = ++state.seq;
    if (!state.data) paint();
    return api("/api/auto-trade/plans").then(function (res) {
      if (seq !== state.seq) return;
      state.error = res.ok ? "" : (res.error || "读不到自动交易的记录");
      if (res.ok) state.data = res;
      paint();
      if (root.DeskAIUIRegistry && root.DeskAIUIRegistry.notifyReady) root.DeskAIUIRegistry.notifyReady("auto-trade");
    });
  }

  function open() {
    state.armed = "";
    var m = /[?&]symbol=([^&]+)/.exec(root.location.hash || "");
    if (!m) return load();
    root.history.replaceState(null, "", "#auto-trade");
    return load().then(function () { if (state.data) openPlan(null, decodeURIComponent(m[1])); });
  }

  /* ---------- 收益比 ---------- */
  /* 三档进场均价在最低价上方半个偏差，三档止盈均价在最高价下方半个偏差；另一头对称。 */
  function math(p) {
    var L = Number(p.low), H = Number(p.high), e = Number(p.dev), mnq = p.symbol === "MNQ";
    var buy = L + e / 2, sell = H - e / 2, reward = H - L - e;
    var out = { buy: buy, sell: sell, reward: reward, stats: [], note: "", ratio: "" };
    if (!(L > 0 && H > L && e > 0)) { return out; }
    if (H - L < 4 * e) {
      out.note = "高低点只差 " + (H - L).toFixed(2) + "，不到偏差的 4 倍（" + (4 * e).toFixed(2) + "），策略不会做。";
      return out;
    }
    if (!(p.stop_low > 0 && p.stop_low < L && p.stop_high > H)) { out.note = "下方止损价要低于最低价，上方止损价要高于最高价。"; return out; }
    var risks = [buy - p.stop_low, p.stop_high - sell];
    var n = mnq ? p.capital * 2 : Math.floor(p.capital * 4 * (p.strategy === "1" ? 1 : 0.7) / ((L + H) / 2) / 3) * 3;
    out.stats = ["低位买入", "高位做空"].map(function (name, i) {
      return {
        label: name, value: "亏 1 赚 " + (reward / risks[i]).toFixed(1) + (n > 0 ? "，止损约亏 " + Math.round(n * risks[i]).toLocaleString("en-US") + " 美元" : ""),
        badge: "赢 " + Math.round(100 * risks[i] / (risks[i] + reward)) + "% 才不亏",
        tip: "按三档都成交、三档都止盈来算，没算手续费和滑点" + (p.strategy === "1" ? "" : "，也没算网格")
      };
    });
    if (n > 0) out.stats.push({ label: "两头都止损", value: "约亏 " + Math.round(n * (risks[0] + risks[1])).toLocaleString("en-US") + " 美元" });
    if (Math.abs(risks[0] - risks[1]) < 0.02) out.ratio = (reward / risks[0]).toFixed(1);
    return out;
  }

  function calcHtml(m) {
    return m.note ? '<div class="dui-error">' + esc(m.note) + "</div>" : m.stats.length ? root.DeskUI.inlineStats(m.stats) : "";
  }

  /* ---------- 弹框 ---------- */
  function closeModal() {
    modal = null;
    $("at-modal").innerHTML = "";
    root.DeskCore.popEsc(ESC_ID);
  }
  function showModal(kind, title, body) {
    var U = root.DeskUI, close = 'data-at-close="1" data-ai-exempt="pure-visual"';
    modal = { kind: kind };
    $("at-modal").innerHTML = U.modal({
      title: title, bodyHtml: '<form id="at-form">' + body + "</form>" + '<div id="at-msg"></div>',
      maskAttr: 'data-at-mask="1"', closeAttr: close,
      footerHtml: U.button({ label: "取消", attr: close }) + U.button({ label: "保存", primary: true, id: "at-submit", attr: 'data-at-save="1" data-ai-exempt="destructive"' })
    });
    root.DeskCore.pushEsc(ESC_ID, closeModal);
    return $("at-form").elements;
  }
  function text(name, attrs, value) {
    return root.DeskUI.input({ dataAttr: 'name="' + name + '" autocomplete="off" ' + (attrs || ""), value: value });
  }
  function number(name, attrs, value) {
    return root.DeskUI.input({ type: "number", step: "any", dataAttr: 'name="' + name + '" inputmode="decimal" min="0" autocomplete="off" ' + (attrs || ""), value: value });
  }

  function openPlan(p, symbol) {
    var U = root.DeskUI, F = U.formField, tested = Object.keys(state.data.tested);
    var time = function (name) { return U.input({ type: "datetime-local", dataAttr: 'name="' + name + '" required' }); };
    var f = showModal("plan", p ? "修改预测" : "新建预测",
      '<div class="dui-form-grid">' +
        F({ label: "标的", tip: "美股代码，或 MNQ（按 " + state.data.mnq_contract + " 合约算）", full: true, control: text("symbol", 'list="at-symbols" required autocapitalize="characters" spellcheck="false"') }) +
        '<datalist id="at-symbols">' + tested.map(function (s) { return '<option value="' + esc(s) + '">'; }).join("") + "</datalist>" +
        F({ label: "开始", tip: "你设备的当地时间；一开始就锁定，不能再改", control: time("start") }) + F({ label: "截止", tip: "你设备的当地时间", control: time("end") }) +
        F({ label: "预测最低", control: number("low", "required") }) + F({ label: "预测最高", control: number("high", "required") }) +
        F({ label: "策略", tip: "回测清单里的标的才能选策略", full: true, control: U.select({ dataAttr: 'name="strategy"', options: [{ id: "", label: "只记预测" }].concat(
          state.data.strategies.map(function (s) { return { id: s[0], label: s[1] + "：" + s[2] }; })) }) }) + "</div>" +
      '<div class="dui-form-grid" id="at-sim" hidden>' +
        F({ label: "资金", labelId: "at-unit", control: number("capital") }) + F({ label: "可能猜偏", tip: "预测的最高最低价可能差多少", control: number("dev") }) +
        F({ label: "下方止损价", control: number("stop_low") }) + F({ label: "上方止损价", control: number("stop_high") }) +
        F({ label: "收益比（亏 1 赚多少）", tip: "改它会重算两个止损价", full: true, control: number("ratio") }) + "</div>" +
      '<div id="at-calc"></div>');
    modal.planId = p ? p.plan_id : "";
    modal.touched = !!(p && p.strategy);
    modal.wanted = 0;
    if (p) {
      ["symbol", "low", "high", "strategy"].forEach(function (k) { f[k].value = p[k]; });
      ["capital", "dev", "stop_low", "stop_high"].forEach(function (k) { f[k].value = p[k] || ""; });
      f.start.value = local(p.start_ts);
      f.end.value = local(p.end_ts);
    } else {
      f.symbol.value = symbol || tested[0];
      defaultTime(f);
    }
    refresh();
    (p || symbol ? f.low : f.symbol).focus();
  }
  function local(ts) {
    var d = new Date(ts * 1000);
    return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  }
  function epoch(value) { return Math.floor(new Date(value).getTime() / 1000); }
  function sym(f) { return f.symbol.value.trim().toUpperCase().replace(/ /g, "."); }
  function defaultTime(f) {
    var ts = sym(f) === "MNQ" ? state.data.starts.MNQ : state.data.starts[""];
    f.start.value = local(ts);
    f.end.value = local(ts + 7200);
  }
  function values(f) {
    var out = { symbol: sym(f), strategy: f.strategy.value };
    ["low", "high", "capital", "dev", "stop_low", "stop_high"].forEach(function (k) { out[k] = Number(f[k].value); });
    return out;
  }
  function refresh(typedRatio) {
    var f = $("at-form").elements, name = sym(f), mnq = name === "MNQ";
    var listed = Object.prototype.hasOwnProperty.call(state.data.tested, name);
    if (!listed) f.strategy.value = "";
    f.strategy.disabled = !listed;
    f.strategy.options[0].textContent = listed || !name ? "只记预测" : "只记预测（不在回测清单）";
    var sim = !!f.strategy.value;
    $("at-sim").hidden = !sim;
    ["capital", "dev", "stop_low", "stop_high"].forEach(function (k) { f[k].required = sim; });
    $("at-unit").textContent = mnq ? "主力手数（3 的倍数）" : "资金（美元，按 4 倍杠杆）";
    if (!sim) { $("at-calc").innerHTML = ""; return; }
    if (f.dev.value === "") f.dev.value = state.data.tested[name];
    var v = values(f), tick = mnq ? 0.25 : 0.01;
    var price = function (x) { return (Math.round(x / tick) * tick).toFixed(2); };
    if (modal.wanted) {
      var m = math(v), risk = m.reward / modal.wanted;
      if (risk > 0) { f.stop_low.value = price(m.buy - risk); f.stop_high.value = price(m.sell + risk); modal.touched = true; }
    } else if (!modal.touched) {
      f.stop_low.value = v.low > 0 && v.dev > 0 ? price(v.low - v.dev) : "";
      f.stop_high.value = v.high > 0 && v.dev > 0 ? price(v.high + v.dev) : "";
    }
    var now = math(values(f));
    $("at-calc").innerHTML = calcHtml(now);
    if (!typedRatio && !modal.wanted) f.ratio.value = now.ratio;
  }
  function onInput(ev) {
    if (!modal || modal.kind !== "plan") return;
    var name = ev.target.name, f = $("at-form").elements;
    if (name === "ratio") modal.wanted = Number(f.ratio.value) > 0 ? Number(f.ratio.value) : 0;
    if (name === "stop_low" || name === "stop_high") { modal.touched = true; modal.wanted = 0; }
    refresh(name === "ratio");
  }
  function onSymbolChange() {
    var f = $("at-form").elements;
    f.symbol.value = sym(f);
    if (!modal.planId) defaultTime(f);
    f.dev.value = f.capital.value = "";
    modal.touched = false;
    modal.wanted = 0;
    refresh();
  }

  function testedRows() {
    return Array.prototype.map.call(document.querySelectorAll("#at-form tbody tr"), function (tr) {
      return { symbol: tr.querySelector("[name=symbol]").value, dev: tr.querySelector("[name=dev]").value };
    });
  }
  function openTested(rows) {
    var U = root.DeskUI;
    showModal("tested", "回测清单", U.expandableTable({
      columns: [{ label: "标的", tip: "放进来的才能选策略，以后也只模拟这些；没放进来的也能记预测" }, { label: "默认偏差", tip: "回测过的只有 SPCX 和 MNQ" }, { label: "" }],
      rows: rows.map(function (r, i) {
        return { cells: [
          { html: text("symbol", 'required aria-label="标的" autocapitalize="characters"', r.symbol) },
          { html: number("dev", 'required aria-label="默认偏差"', r.dev) },
          { html: '<button type="button" class="dui-link is-danger" data-at-drop="' + i + '" data-ai-exempt="destructive">删除</button>' }
        ] };
      })
    }) + U.button({ label: "+ 添加", attr: 'data-at-add="1" data-ai-exempt="pure-visual"' }));
  }

  function submit() {
    var url = "/api/auto-trade/plans", f = $("at-form").elements, body;
    if (modal.kind === "tested") {
      url = "/api/auto-trade/symbols";
      body = { symbols: testedRows() };
    } else {
      body = { plan_id: modal.planId, symbol: sym(f), start: epoch(f.start.value), end: epoch(f.end.value), strategy: f.strategy.value };
      ["low", "high", "capital", "dev", "stop_low", "stop_high"].forEach(function (k) { body[k] = f[k].value; });
    }
    var button = $("at-submit"), current = modal;
    button.disabled = true;
    api(url, { method: "POST", json: body }).then(function (res) {
      if (modal === current) {
        button.disabled = false;
        if (!res.ok) { $("at-msg").innerHTML = root.DeskUI.errorBlock({ message: res.error || res.message || "没有保存" }); return; }
        closeModal();
      }
      toast(res.ok ? "已保存" : "没有保存", res.ok ? "info" : "error");
      load();
    });
  }
  function remove(id) {
    if (state.armed !== id) { state.armed = id; paint(); return; }
    state.armed = "";
    api("/api/auto-trade/plans/cancel", { method: "POST", json: { plan_id: id } }).then(function (res) {
      toast(res.ok ? "已删除" : (res.error || res.message || "删除失败"), res.ok ? "info" : "error");
      if (res.ok && detailId() === id) root.location.hash = "auto-trade";
      else load();
    });
  }

  function bindOnce(host) {
    if (state.bound) return;
    state.bound = true;
    host.addEventListener("click", function (ev) {
      var t = ev.target;
      var hit = function (name) { var el = t.closest("[data-at-" + name + "]"); return el ? el.getAttribute("data-at-" + name) : null; };
      var id;
      if (hit("close") || t.hasAttribute("data-at-mask")) return closeModal();
      if (hit("save")) return $("at-form").requestSubmit();
      if (hit("add")) return openTested(testedRows().concat({ symbol: "", dev: "" }));
      if ((id = hit("drop"))) { var kept = testedRows(); kept.splice(Number(id), 1); return openTested(kept); }
      if (hit("retry")) return load();
      if (hit("new")) return openPlan(null, "");
      if (hit("tested")) return openTested(Object.keys(state.data.tested).map(function (s) { return { symbol: s, dev: state.data.tested[s] }; }));
      if (hit("back")) { root.location.hash = "auto-trade"; return; }
      if ((id = hit("filter"))) { state.filter = id; return paint(); }
      if ((id = hit("edit"))) return openPlan(planOf(id));
      if ((id = hit("del"))) return remove(id);
      if ((id = hit("row"))) root.location.hash = "auto-trade/" + encodeURIComponent(id);
    });
    host.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter" && ev.target.hasAttribute("data-at-row")) root.location.hash = "auto-trade/" + encodeURIComponent(ev.target.getAttribute("data-at-row"));
    });
    host.addEventListener("input", onInput);
    host.addEventListener("change", function (ev) {
      if (modal && modal.kind === "plan" && ev.target.name === "symbol") onSymbolChange();
    });
    host.addEventListener("submit", function (ev) { ev.preventDefault(); submit(); });
    root.addEventListener("hashchange", function () { if (modal && !onPage()) closeModal(); });
    // 状态会随时间变（未开始 → 进行中 → 已结束），开着页面时跟着刷新
    root.setInterval(function () { if (onPage() && !modal && !state.armed && !document.hidden) load(); }, 30000);
  }

  root.AutoTradePage = { open: open, refresh: load };
})(window);
