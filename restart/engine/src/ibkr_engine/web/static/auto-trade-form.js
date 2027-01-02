/* 自动交易的表单：弹框里新建、修改、设置，也能嵌进个股右栏（openDock）只管新建。字段、默认值、算法、保存只有这一套。
   最快的填法：标的、最高、最低，其余用默认。页面上同时只有一张表单。 */
(function (root) {
  "use strict";

  var ESC_ID = "auto-trade-modal", FORMS = "#at-modal, .insp-auto-host";
  var ctx = null, form = null, asking = null;
  /* form：null | { kind: "settings" } | { kind: "plan", live, dock（嵌在哪个容器，弹框没有）, onSaved, plan, symbol, start, len, ownLow, ownHigh, ownTime, ownShares, setLow, setHigh, wasOwn }；own* 表示不要再用默认值覆盖，set* 表示这次亲手填过 */

  function $(id) { return document.getElementById(id); }
  function esc(v) { return root.DeskCore.esc(v); }
  function api(url, body) { return root.DeskCore.apiJson(url, body ? { method: "POST", json: body } : undefined); }
  function say(text) { if ($("at-err")) $("at-err").textContent = text || ""; }
  function isPlan() { return !!form && form.kind === "plan"; }

  function close(replacing) {
    if (!form) return;
    var dock = form.dock, kept = form.kept;
    closeAsk();
    form = null;
    (dock || $("at-modal")).innerHTML = "";
    if (dock) return;
    root.DeskCore.popEsc(ESC_ID);
    if (!replacing) root.AutoTradePane.resume(kept);  // 弹框占用了右栏那张表单，关掉后还回去
  }
  /* 填到一半的内容；什么都没动过就是 null */
  function draft() {
    if (!(form.ownLow || form.ownHigh || form.ownTime || form.ownShares)) return null;
    return { symbol: form.symbol, high: Number($("at-high").value) || 0, low: Number($("at-low").value) || 0, shares: Number($("at-shares").value) || 0,
      start_ts: form.start, end_ts: form.start + form.len, strategy: $("at-strategy").value, live: form.live, own: form.wasOwn || (form.setLow && form.setHigh) };
  }
  /* 右栏的表单切走后还留着，看不见时不算开着 */
  function isOpen() { return !!form && (!form.dock || !!form.dock.offsetParent); }
  function show(kind, title, cls, headHtml, bodyHtml, footHtml) {
    var U = root.DeskUI, attr = 'data-at-close="1" data-ai-exempt="pure-visual"';
    var kept = !form ? null : form.dock ? draft() : form.kept;
    close(true);
    $("at-modal").innerHTML = U.modal({
      title: title, cls: "dui-lg " + cls, headHtml: headHtml, maskAttr: 'data-at-mask="1"', closeAttr: attr, bodyHtml: bodyHtml,
      footerHtml: (footHtml || '<div class="dui-spacer"></div>') + U.button({ label: "取消", attr: attr }) +
        saveButton(kind)
    });
    form = { kind: kind, kept: kept };
    ctx.onOpen();
    root.DeskCore.pushEsc(ESC_ID, function () { close(); });
  }

  /* ---------- 时间：填到分钟。截止不晚于开始就算第二天 ---------- */
  function ymd(ts) { var d = new Date(ts * 1000); return d.getFullYear() + "-" + ctx.two(d.getMonth() + 1) + "-" + ctx.two(d.getDate()); }
  function hm(ts) { return root.DeskUI.hm(ts); }
  function clock(id) { return root.DeskUI.timeBox({ id: id, attr: 'maxlength="5"', range: function () { return [form.start, form.start + 86400, form.start + form.len]; }, onPick: pickTime }); }
  function at(date, value) { return new Date(date + "T" + value).getTime() / 1000; }
  function paintTime() {
    var end = form.start + form.len;
    $("at-end").value = hm(end);
    $("at-next").textContent = ymd(end) === ymd(form.start) ? "" : "+1";
    $("at-lasts").textContent = (form.now ? "" : ctx.day(form.start) + " " + hm(form.start) + " 开始，") + "共 " + lasts(form.len);
  }
  function minute() { return Math.floor(ctx.now() / 60) * 60; }
  /* 从现在开始。没填过截止：做两小时左右，落在整点或半点。填过的不动，除非现在已经过了它 */
  function startNow() {
    var end = form.start + form.len;
    form.start = minute();
    form.len = end - form.start;
    if (!form.ownEnd || form.len <= 0 || form.len > 86400) form.len = Math.round((form.start + 7200) / 1800) * 1800 - form.start;
  }
  function setEnd(value) {
    var end = at(ymd(form.start), value);
    form.ownEnd = true;
    form.len = end > form.start ? end - form.start : end + 86400 - form.start;
  }
  /* 开始跟着钟走，截止不动 */
  function followClock() {
    if (!form.now || form.start === minute()) return;
    startNow();
    if (document.activeElement !== $("at-end")) paintTime();
  }
  function lasts(sec) { var m = Math.round(sec / 60), h = Math.floor(m / 60); return [h ? h + " 小时" : "", m % 60 ? m % 60 + " 分钟" : ""].filter(Boolean).join(" "); }
  function pickTime(ts) {
    retime(function () {
      form.ownEnd = true;
      form.len = ts - form.start;
    });
  }

  /* ---------- 新建、修改 ---------- */
  function box(id, cls, attrs, value) {
    return root.DeskUI.input({ id: id, cls: cls, dataAttr: 'autocomplete="off" ' + (attrs || ""), value: value });
  }
  function saveButton(kind) { return root.DeskUI.button({ label: kind === "settings" ? "保存" : "提交", primary: true, id: "at-save", attr: 'data-at-save="1" data-ai-exempt="destructive"' }); }
  /* 左边是真发单的那一档：连着盈透模拟账户时叫「模拟盘」、可以选；连着实盘且已开放时叫「实盘」；否则是还不能选的「实盘」 */
  function paper() { var p = ctx.data().paper; return !!(p && p.ready); }
  /* 新建默认真下单那一档；改、复制和没填完的沿用原来的 */
  function wantsLive(from) { return paper() && (from.live == null || !!from.live); }
  function kindSwitch(live) {
    var on = paper();
    return root.DeskUI.switcher({ left: on && !ctx.real() ? "模拟盘" : "实盘", right: "推演", on: !live, disabled: !on, attr: 'data-at-kind="1" data-ai-exempt="pure-visual"',
      tip: on && ctx.real() ? "实盘：真钱，提交后马上开始自动买卖；推演：截止后用真实行情算一遍" : on ? "模拟盘：提交后马上开始，自动往盈透模拟账户发单；推演：截止后用真实行情算一遍" : "实盘还没开放，先用推演" });
  }
  function strategySelect(value) {
    return root.DeskUI.select({ id: "at-strategy", cls: "is-quiet", value: value, tip: "策略", options: ctx.data().strategies.map(function (s) { return { id: s[0], label: s[1] }; }) });
  }
  function setLive(live) {
    form.live = live;
    document.querySelector("[data-at-kind]").setAttribute("aria-checked", String(!live));
    (form.dock ? form.dock.firstElementChild : document.querySelector("#at-modal .dui-modal-card")).classList.toggle("is-sim", !live);
  }
  /* 两种摆法共用：开好以后把没给的填上默认 */
  function begin(from, plan, live) {
    var ready = !!from.low;
    Object.assign(form, {
      plan: plan, symbol: from.symbol || "", start: from.start_ts || 0, len: from.start_ts ? from.end_ts - from.start_ts : 7200,
      ownLow: ready, ownHigh: ready, ownTime: ready, ownShares: !!from.shares, setLow: false, setHigh: false, wasOwn: !!from.own, ai: !!from.ai,
      most: null, mostOf: "", mostKey: "", mostTurn: 0, mostPromise: null
    });
    setLive(live);
    form.ownEnd = !!from.start_ts && from.end_ts > ctx.now();
    form.now = !plan;  // 新建的都从现在开始；以前建好、还没开始的，开始时间不变
    if (form.now) startNow();
    paintTime();
    if (form.symbol) choose(form.symbol); else { calc(); pullBands(); focusOn("at-symbol"); }
  }
  /* 最近一次提交的那条 */
  function lastSymbol() { var p = ctx.plans().slice().sort(function (a, b) { return b.num - a.num; })[0]; return p ? p.symbol : ""; }
  function openPlan(context, plan, like) {
    ctx = context;
    var U = root.DeskUI, from = plan || like || { symbol: lastSymbol() }, ready = !!from.low, live = wantsLive(from);
    show("plan", plan ? "修改" : "新建", "is-fit is-sim",
      kindSwitch(live),
      '<div class="dui-plan"><form id="at-form" class="dui-rows" autocomplete="off">' +
        '<label for="at-symbol">标的</label><span class="dui-suggest">' + box("at-symbol", "is-code", 'placeholder="代码" autocapitalize="characters" spellcheck="false"', from.symbol) + '<span id="at-found"></span></span><div class="dui-side" id="at-quote"></div>' +
        '<label for="at-high" data-tip="预测最高价">最高</label>' + box("at-high", "", 'inputmode="decimal"', ready ? from.high.toFixed(2) : "") +
        '<div class="dui-side"><label for="at-low" data-tip="预测最低价">最低</label>' + box("at-low", "", 'inputmode="decimal"', ready ? from.low.toFixed(2) : "") + "</div>" +
        '<label for="at-end">截止</label>' + clock("at-end") + '<div class="dui-side"><span class="dui-next-day" id="at-next"></span><span class="dui-muted" id="at-lasts" data-tip="从开始到截止"></span></div>' +
        '<label for="at-shares" id="at-unit">股数</label>' + box("at-shares", "", 'inputmode="numeric"', from.shares || "") + '<div class="dui-side" id="at-most"></div>' +
        '<div class="is-full" id="at-sum"></div><div class="is-full dui-error-text" id="at-err" aria-live="polite"></div><div class="is-full" id="at-bands"></div>' +
        (plan ? '<div class="is-full">' + ctx.editsHtml(plan) + "</div>" : "") +
      '</form><div class="dui-plan-chart" id="at-pic"></div></div>',
      strategySelect(from.strategy || "1") +
        '<div class="dui-spacer"><span class="dui-muted" id="at-now" data-tip="当前时间"></span></div>');
    begin(from, plan, live);
  }
  /* 嵌进个股右栏：标的就是这只股票，头部已有代码和现价，这里不再写。存好后交给 onSaved(plan) */
  function openDock(context, host, from, onSaved) {
    close(true);
    ctx = context;
    var U = root.DeskUI, ready = !!from.low, live = wantsLive(from);
    host.innerHTML = '<div class="dui-lg dui-dock is-sim"><div class="dui-dock-top">' + strategySelect(from.strategy || "1") + kindSwitch(live) + "</div>" +
      '<form id="at-form" class="dui-rows is-four" autocomplete="off">' +
        '<label for="at-high" data-tip="预测最高价">最高</label>' + box("at-high", "", 'inputmode="decimal"', ready ? from.high.toFixed(2) : "") +
        '<label for="at-low" data-tip="预测最低价">最低</label>' + box("at-low", "", 'inputmode="decimal"', ready ? from.low.toFixed(2) : "") +
        '<label for="at-end">截止</label><span class="dui-end">' + clock("at-end") + '<span class="dui-next-day" id="at-next"></span></span>' +
        '<span class="dui-muted is-half" id="at-lasts" data-tip="从开始到截止"></span>' +
        '<label for="at-shares" id="at-unit">股数</label>' + box("at-shares", "", 'inputmode="numeric"', from.shares || "") +
        '<div class="is-full dui-side" id="at-most"></div><div class="is-full" id="at-sum"></div><div class="is-full dui-error-text" id="at-err" aria-live="polite"></div><div class="is-full" id="at-bands"></div></form>' +
      saveButton() + '<div class="dui-plan-chart" id="at-pic"></div></div>';
    form = { kind: "plan", dock: host, onSaved: onSaved };
    begin(from, null, live);
  }
  function focusOn(id) { $(id).focus(); if ($(id).select) $(id).select(); }

  function choose(symbol, stay) {
    var sameForm = form;
    form.symbol = symbol;
    if (!form.dock) {
      $("at-symbol").value = symbol;
      $("at-found").innerHTML = "";
    }
    calc();
    pullBands();
    if (Number($("at-low").value) > 0 && Number($("at-high").value) > 0) pullMost();
    if (!form.dock && !stay) focusOn("at-high");  // 右栏里不抢焦点，手机上会弹出键盘
    Promise.all([ctx.chartOf(symbol), ctx.pull(symbol)].map(function (got) { return got.then(function () { if (form === sameForm) fill(); }); })).then(function () {
      if (form !== sameForm || !form.ai) return;
      if (!form.ownShares && form.symbol && form.symbol !== "MNQ") {
        var waitMost = pullMost();
        if (waitMost) {
          var timer = new Promise(function (resolve) { root.setTimeout(resolve, 1500); });
          return Promise.race([waitMost, timer]).then(function () { if (form === sameForm && form.ai) savePlan(); });
        }
      }
      savePlan();  // AI 填完直接弹确认框；这会儿用户已经动手改了就不弹
    });
  }
  function suggestShares(cap, isMnq) {
    if (isMnq) return 3;
    if (cap == null) return 300;
    if (cap < 3) return 0;  // 不足策略最小 3 股时留空，不强行抬高超过真实上限
    var n = Math.floor(cap * 0.9);
    if (n < 3) return 3;
    return n >= 60 ? Math.floor(n / 30) * 30 : Math.floor(n / 3) * 3;
  }
  function mergedMost(fallback) {
    var lm = form.most && form.mostOf === form.symbol ? form.most : null;
    var buyLive = !!(lm && (lm.buy_source === "ibkr" || (!lm.buy_source && lm.source === "ibkr")) && lm.buy != null);
    var sellLive = !!(lm && (lm.sell_source === "ibkr" || (!lm.sell_source && lm.source === "ibkr")) && lm.sell != null);
    return {
      buy: buyLive ? lm.buy : fallback ? fallback.buy : null,
      sell: sellLive ? lm.sell : fallback ? fallback.sell : null,
      buyLive: buyLive,
      sellLive: sellLive,
      lm: lm
    };
  }
  /* 开框选好标的时向盈透双端做适中股数 whatIf 试算，算出真实可买/可卖股数 */
  function pullMost() {
    var symbol = form.symbol, sameForm = form;
    if (!symbol || symbol === "MNQ") return null;
    var last = ctx.lastOf(symbol) || 0, low = Number($("at-low").value) || last, high = Number($("at-high").value) || last;
    if (!(low > 0 && high > 0)) return null;
    var key = symbol + "|" + low.toFixed(2) + "|" + high.toFixed(2);
    if (form.mostKey === key && form.mostPromise) return form.mostPromise;
    var turn = form.mostTurn = (form.mostTurn || 0) + 1;
    form.mostOf = symbol;
    form.mostKey = key;
    var req = api("/api/auto-trade/most", { symbol: symbol, low: low, high: high, last: last }).catch(function () { return {}; }).then(function (res) {
      if (form !== sameForm || turn !== form.mostTurn || form.symbol !== symbol || form.mostKey !== key || !res || !res.ok || res.source !== "ibkr") return;
      form.most = res;
      if (!form.ownShares && (form.ai || !(form.live && ctx.real()))) {
        var M = root.AutoTradeMath, m = mergedMost(M.most(ctx.data().funds, ctx.lastOf(symbol), timesOf(symbol)));
        var cap = m.buy != null && m.sell != null ? Math.min(m.buy, m.sell) : null;
        var n = suggestShares(cap, false);
        $("at-shares").value = n > 0 ? Math.min(n, 999990) : "";
      }
      calc();
    });
    form.mostPromise = req;
    return req;
  }
  /* 布林带，填最高最低时参考。用的是个股图上同一套数（20 根、2 倍标准差）；取不到或是旧数据就写「--」 */
  var BANDS = [["5min", "5 分钟"], ["60min", "1 小时"], ["day", "日线"]];
  function pullBands() {
    var symbol = form.symbol, sameForm = form, turn = form.bandsTurn = (form.bandsTurn || 0) + 1, waiting = false;
    if (form.bandsOf !== symbol) { form.bands = {}; form.halves = null; form.bandsOf = symbol; }
    form.bandsNext = Infinity;
    paintBands();
    if (!symbol || symbol === "MNQ") return;
    ctx.chartOf(symbol).then(function (info) {  // 日线开框时已经取过
      if (form !== sameForm || turn !== form.bandsTurn) return;
      var bar = ((info && info.bars) || []).slice(-1)[0];
      form.bands.day = bar && bar.boll_up != null ? bar : null;
      paintBands();
    });
    Promise.all([BANDS[0], BANDS[1], ["30min"]].map(function (b) {
      return api("/api/stock/" + encodeURIComponent(symbol) + "?chart=" + b[0] + "&rth=0&watch=0&chart_req=1").then(function (res) {
        if (form !== sameForm || turn !== form.bandsTurn) return;
        var c = (res.ok && res.chart) || {}, bar = (c.bars || []).slice(-1)[0];
        if (c.status === "loading") waiting = true;
        if (b[0] === "30min") {  // 不画布林带，用来定默认的最高、最低
          if (c.view !== "30min" || c.error || c.stale_until || !bar) { waiting = waiting || !!c.stale_until; return; }
          var had = form.halves;
          form.halves = c.bars;
          if (!had && (!form.ownHigh || !form.ownLow)) fill();
          return;
        }
        form.bands[b[0]] = c.view === b[0] && !c.error && !c.stale_until && bar && bar.boll_up != null ? bar : null;
        paintBands();
      });
    })).catch(function () {}).then(function () { if (form === sameForm && turn === form.bandsTurn) form.bandsNext = Date.now() + (waiting ? 8000 : 120000); });
  }
  function paintBands() {
    if (form.symbol === "MNQ") { $("at-bands").innerHTML = ""; return; }
    $("at-bands").innerHTML = '<div class="dui-bands num"><span data-tip="20 根 K 线、2 倍标准差，和个股图上的一样">布林带</span><span>下轨</span><span>中轨</span><span>上轨</span>' + BANDS.map(function (b) {
      var bar = (form.bands || {})[b[0]];
      return "<span>" + b[1] + "</span>" + ["boll_dn", "boll_mid", "boll_up"].map(function (k) { return "<b>" + (bar ? ctx.money(bar[k]) : "--") + "</b>"; }).join("");
    }).join("") + "</div>";
  }
  /* 没动过的最高、最低、股数先填一个默认的 */
  function fill() {
    var M = root.AutoTradeMath, last = ctx.lastOf(form.symbol), info = ctx.chart(form.symbol), active = document.activeElement;
    form.onOld = !ctx.fresh(form.symbol);
    var half = last && info ? M.clockHalf(form.halves, form.start, form.len, last) || M.halfRange(info.bars, form.len / 3600) : 0;
    [["at-high", "ownHigh", 1], ["at-low", "ownLow", -1]].forEach(function (row) {
      if (form[row[1]]) return;
      $(row[0]).value = half ? (last + row[2] * half).toFixed(2) : "";
      if (active === $(row[0])) active.select();
    });
    if (!form.ownShares) {
      var m = mergedMost(M.most(ctx.data().funds, last, timesOf(form.symbol)));
      var hasBoth = m.buy != null && m.sell != null;
      var cap = hasBoth ? Math.min(m.buy, m.sell) : null;
      var n = suggestShares(cap, form.symbol === "MNQ");
      $("at-shares").value = form.live && ctx.real() && !(form.ai && hasBoth) ? "" : n > 0 ? Math.min(n, 999990) : "";  // 真钱的股数不替用户填；语音没说股数时用户要求按推荐的填，查不到资金就空着
    }
    if (form.symbol && form.symbol !== "MNQ") pullMost();
    calc();
  }

  function values() {
    var M = root.AutoTradeMath, set = ctx.data().settings, old = form.plan, info = ctx.chart(form.symbol);
    var p = { symbol: form.symbol, low: Number($("at-low").value), high: Number($("at-high").value), shares: Number($("at-shares").value), strategy: $("at-strategy").value };
    if (!(p.low > 0 && p.high > p.low)) return null;
    // 高低点没改就沿用原来的容差和止损；改设置只影响之后新建的
    var keep = old && old.shares && old.symbol === p.symbol && old.low === p.low && old.high === p.high;
    p.dev = keep ? old.dev : Number(((p.high - p.low) * set.tol / 100).toFixed(2));
    var stops = keep ? [old.stop_low, old.stop_high] : M.stops(p, set, info && info.marks);
    p.stop_low = stops[0];
    p.stop_high = stops[1];
    return p;
  }
  /* 现价在最高最低之外（等于不算），或没拿到现价，就不让挂；能挂返回空。改还没开始的不看 */
  function blocked(p) {
    if (!form.now) return "";
    var hit = root.AutoTradeMath.cut(ctx.data(), p.symbol, ctx.now(), form.start + form.len);
    if (hit.stop && hit.end <= ctx.now()) return "停盘 " + ctx.clock(hit.stop) + "，现在不能开始";
    var last = ctx.priceNow(p.symbol);
    if (last == null) return p.symbol === "MNQ" ? "MNQ 在这里没有现价，暂时不能建" : "没拿到现价，不能挂";
    last = Math.round(last * 100) / 100;
    return last > p.high ? "现价 " + ctx.money(last) + " 高过最高价 " + ctx.money(p.high) + "，不能挂" : last < p.low ? "现价 " + ctx.money(last) + " 低过最低价 " + ctx.money(p.low) + "，不能挂" : "";
  }
  function guard(p) {
    var why = p ? blocked(p) : "";
    if (why) say(why); else if (form.why) say("");
    form.why = why;
    $("at-save").disabled = !!why || !!form.sending;
  }
  function timesOf(symbol) { return root.DeskCore.leverageOf(ctx.allNames()[symbol]); }
  function calc() {
    if (!isPlan()) return;
    var M = root.AutoTradeMath, U = root.DeskUI, p = form.symbol ? values() : null, most = M.most(ctx.data().funds, ctx.lastOf(form.symbol), timesOf(form.symbol)), n = timesOf(form.symbol);
    $("at-unit").textContent = form.symbol === "MNQ" ? "数量" : "股数";
    var m = mergedMost(most);
    var buyTip = m.buyLive && m.lm.buy_margin_pct ? "盈透试算做多保证金约 " + m.lm.buy_margin_pct + "%" : "按买入 " + 25 * n + "% 保证金粗算，个股可能更高";
    var sellTip = m.sellLive && m.lm.sell_margin_pct ? "盈透试算做空保证金约 " + m.lm.sell_margin_pct + "%" : "按卖空 " + 30 * n + "% 保证金粗算，没查能不能借到券";
    if (m.lm && m.lm.short_by > 0) {
      if (m.buyLive) buyTip += " · 当前差 " + ctx.money(m.lm.short_by);
      if (m.sellLive) sellTip += " · 当前差 " + ctx.money(m.lm.short_by);
    }
    $("at-most").innerHTML = form.symbol && form.symbol !== "MNQ" ? '<span data-tip="' + esc(buyTip) + '">可买 <b>' + (m.buy != null ? m.buy.toLocaleString("en-US") : "--") +
      '</b></span><span data-tip="' + esc(sellTip) + '">可卖 <b>' + (m.sell != null ? m.sell.toLocaleString("en-US") : "--") + "</b></span>" : "";
    if (p && p.shares > 0) {
      var o = M.outcome(p), same = Math.round(o.down) === Math.round(o.up);
      $("at-sum").innerHTML = o.win > 0 ? '<div class="dui-sum" data-tip="做成一轮约赚；打到止损约亏，不含手续费"><span>赚约 <b class="dui-up">' + ctx.signed(o.win) + "</b></span><span>亏约 <b class=\"dui-down\">" +
        ctx.signed(-o.down) + (same ? "" : " / " + ctx.signed(-o.up)) + "</b></span><span>盈亏比 <b>" + M.ratioText(o.win, Math.max(o.down, o.up)) + "</b></span></div>" : "";
    } else $("at-sum").innerHTML = "";
    var tall = form.dock ? 270 : 392;  // 没图也留着位置，弹框不跳
    $("at-pic").innerHTML = p ? U.priceLevels({ id: "at-form", width: 420, height: tall, levels: M.levels(p), points: ctx.pointsOf(p.symbol), times: ctx.timesOf(p), last: ctx.lastOf(p.symbol), label: "价位图" }) : '<svg class="dui-levels" viewBox="0 0 420 ' + tall + '" aria-hidden="true"></svg>';
    if (!form.dock) paintQuote();
    guard(p);
  }
  function paintQuote() {
    var q = ctx.quote(form.symbol), name = ctx.nameOf(form.symbol), last = ctx.lastOf(form.symbol);
    if (!form.symbol) { $("at-quote").innerHTML = ""; return; }
    var pct = q && q.pct != null ? Number(q.pct) : null;
    $("at-quote").innerHTML = "<span><b>" + esc(name) + '</b> <b class="dui-quote"' + (q && q.prior_close ? ' data-tip="上一个收盘价"' : "") + ">" + (last == null ? "--" : ctx.money(last)) + "</b> " +
      (pct == null ? "--" : '<span class="' + root.DeskUI.pnlCls(pct) + '">' + (pct > 0 ? "+" : "") + pct.toFixed(2) + "%</span>") + "</span>" +
      '<span class="dui-stack" data-tip="今日最高、最低"><span>' + (q && q.high ? ctx.money(q.high) : "--") + "</span><span>" + (q && q.low ? ctx.money(q.low) : "--") + "</span></span>";
  }
  /* 刚打开时可能只有昨收；实时价一到，没动过的按它重填 */
  function onQuote() {
    if (!isPlan() || !form.symbol) return;
    var refill = (!form.ownHigh || !form.ownLow || !form.ownShares) && (!$("at-high").value || (!$("at-shares").value && !(form.live && ctx.real())) || (form.onOld && ctx.fresh(form.symbol)));
    if (refill) fill(); else calc();
    if (form.ai && form.waiting) savePlan();  // AI 填完时还没有现价，等到了再弹确认框
  }

  /* ---------- 标的：边输边选。先查本机名单，再问盈透 ---------- */
  var asked = 0;
  function suggest() {
    var text = $("at-symbol").value.trim().toUpperCase(), names = ctx.allNames(), rows = [], turn = ++asked;
    if (!text || text === form.symbol) { $("at-found").innerHTML = ""; return; }
    Object.keys(names).forEach(function (s) { if (s.indexOf(text) === 0 || names[s].toUpperCase().indexOf(text) >= 0) rows.push([s, names[s]]); });
    rows.sort(function (a, b) { return (b[0] === text) - (a[0] === text) || (b[0].indexOf(text) === 0) - (a[0].indexOf(text) === 0) || a[0].length - b[0].length || (a[0] < b[0] ? -1 : 1); });
    paintFound(rows, text);
    if (rows.length >= 6) return;
    root.setTimeout(function () {
      if (turn !== asked || !isPlan()) return;
      api("/api/watchlist/search?q=" + encodeURIComponent(text)).then(function (res) {
        if (turn !== asked || !isPlan() || !res.ok) return;
        (res.rows || []).forEach(function (r) {
          if (rows.some(function (x) { return x[0] === r.symbol; })) return;
          var name = r.name_zh || r.name || r.long_name || "";
          if (name && !names[r.symbol]) names[r.symbol] = name;
          rows.push([r.symbol, name]);
        });
        paintFound(rows, text);
      });
    }, 300);
  }
  function paintFound(rows, text) {
    var typed = root.DeskCore.cleanSymbol(text), list = rows.slice(0, 7);
    if (typed && !list.some(function (r) { return r[0] === typed; })) list.push([typed, "就用这个代码"]);
    $("at-found").innerHTML = root.DeskUI.suggestList(list.map(function (r, i) { return { attr: 'data-at-pick="' + esc(r[0]) + '"', name: r[0], note: r[1], on: !i }; }));
  }
  function pick(symbol, stay) {
    asked++;
    if (symbol !== form.symbol) {
      form.ownLow = form.ownHigh = form.ownShares = form.setLow = form.setHigh = form.wasOwn = false;
      form.most = null; form.mostOf = ""; form.mostKey = ""; form.mostPromise = null; form.mostTurn = (form.mostTurn || 0) + 1;
      if ($("at-high")) $("at-high").value = "";
      if ($("at-low")) $("at-low").value = "";
      if ($("at-shares")) $("at-shares").value = "";
    }
    say("");
    choose(symbol, stay);
  }

  function savePlan() {
    if (!form.symbol) { say("先选一个标的"); return focusOn("at-symbol"); }
    followClock();
    var p = values();
    if (!p) { say(crossed() ? CROSSED : "最高、最低都要填"); return focusOn("at-high"); }
    var why = blocked(p);
    form.waiting = !!why && ctx.priceNow(p.symbol) == null;
    if (why) return say(why);
    if (!(p.shares > 0) || p.shares % 3) { say("数量要是 3 的倍数，因为分三档挂单"); return focusOn("at-shares"); }
    var hit = root.AutoTradeMath.cut(ctx.data(), p.symbol, form.now ? ctx.now() : form.start, form.start + form.len, form.plan && form.plan.symbol === p.symbol && form.plan.end_ts);
    Object.assign(p, { plan_id: form.plan ? form.plan.plan_id : "", start: form.start, end: hit.end, own: form.wasOwn || (form.setLow && form.setHigh) });
    if (form.live) { p.live = true; p.book = ctx.real() ? "live" : "paper"; }  // 页面上写的是哪个盘，和现在连的对不上就不收
    if (form.now) p.now = true;
    ask(p, form.ai, hit.stop);
    form.ai = false;
  }
  /* 卡片上是预测的最低最高，这里是按容差真正挂的价 */
  function orderRows(p, stop) {
    var all = root.AutoTradeMath.levels(p);
    var row = function (name, kind, side) {
      var rows = all.filter(function (l) { return l.kind === kind && (!side || l.side === side); }).sort(function (a, b) { return a.p - b.p; });
      return "<span>" + name + "</span><b>" + rows.map(function (l) { return ctx.money(l.p); }).join(" / ") + "</b>";
    };
    return '<div class="dui-rows is-pair num">' + row("挂买", "buy") + row("挂卖", "sell") +
      (p.strategy === "1" ? "" : root.AutoTradeMath.narrow(p) ? "<span>网格</span><b>格子太窄，不开</b>" : row("网格买", "grid", 1) + row("网格卖", "grid", -1)) +
      (stop ? "<span>停盘</span><b>" + ctx.clock(stop) + "，" + ctx.clock(p.end_ts, p.end_ts % 60 !== 0) + " 开始平仓</b>" : "") + "</div>";
  }
  /* 点「提交」或 AI 填完都先弹确认框，点确认才存 */
  function ask(p, ai, stop) {
    var o = root.AutoTradeMath.outcome(p), full = Object.assign({}, p, { start_ts: p.start, end_ts: p.end });
    closeAsk();
    asking = root.DeskUI.confirm({
      real: !!(p.live && ctx.real()),
      title: form.plan ? "修改 AT" + form.plan.num : "自动交易", tag: [ctx.kindName(p), p.live], okLabel: form.plan ? "确认修改" : "确认提交", ai: ai,
      bodyHtml: ctx.planCard(full, '<span>赚约 <b class="dui-up">' + ctx.signed(o.win) + '</b></span><span>亏约 <b class="dui-down">' + ctx.signed(-Math.max(o.down, o.up)) + "</b></span>") + orderRows(full, stop) + (p.live ? '<div id="at-check" aria-live="polite"></div>' : ""),
      check: function () { return form ? blocked(p) : ""; },
      onOk: function () { send("/api/auto-trade/plans", p); }
    });
    if (p.live) checkSides($("at-check"), p, asking);
  }
  /* 问盈透整条计划的保证金够不够：仅做提示与权限提醒，不锁确认按钮；真不够交由盈透拒单。 */
  function checkSides(box, p, dialog) {
    box.className = "dui-muted";
    box.innerHTML = "正在算保证金…";
    api("/api/auto-trade/check", { symbol: p.symbol, shares: p.shares, low: p.low, high: p.high }).catch(function () { return {}; }).then(function (res) {
      var state = res.ok ? res.state : "unknown", lines = (state === "ok" ? [] : [res.ok && res.text || "没问到盈透"]).concat(res.ok && res.notes || []);
      box.className = lines.length ? "dui-warn-text" : "dui-muted";
      box.innerHTML = (lines.map(esc).join("<br>") || "&nbsp;") + (state === "ok" || state === "short" ? "" : " " + root.DeskUI.button({ label: "重试", attr: 'data-at-again="1" data-ai-exempt="pure-visual"' }));  // 留着这一行，按钮不会在手底下移位
      box.onclick = function (ev) { if (ev.target.closest("[data-at-again]")) checkSides(box, p, dialog); };
    });
  }
  function closeAsk() { if (asking) asking(); asking = null; }
  function send(url, body) {
    var current = form;
    if (current) current.sending = true;
    $("at-save").disabled = true;
    api(url, body).then(function (res) {
      var why = res.error || res.message || "提交失败";
      if (form !== current) return res.ok ? ctx.reload() : ctx.toast(why, "error");  // 弹框已经关了，也要说没办成
      if (!res.ok) { form.sending = false; $("at-save").disabled = false; return say(why); }
      var done = form.onSaved, isSettings = !isPlan();
      close(!!done);
      if (!done) ctx.toast(isSettings ? "已保存" : "已提交");
      ctx.reload().then(function () { if (done) done(ctx.plans().find(function (p) { return p.plan_id === res.plan_id; })); });
    });
  }

  /* ---------- 设置：只影响之后新建的 ---------- */
  function openSettings(context) {
    ctx = context;
    var U = root.DeskUI, set = ctx.data().settings;
    show("settings", "设置", "is-fit", "", '<form id="at-form" class="dui-rows is-pair" autocomplete="off">' +
      '<label for="at-tol" data-tip="离最高、最低还差多少就动手，占区间的百分比">容差</label><span>' + box("at-tol", "is-short", 'inputmode="decimal"', set.tol) + " %</span>" +
      '<label for="at-stop">止损</label>' + U.select({ id: "at-stop", value: set.stop, tip: "固定：按盈亏比算；微调：再躲开旁边的高低点", options: [{ id: "fixed", label: "固定" }, { id: "levels", label: "微调" }] }) +
      '<label for="at-ratio" data-tip="打到一次止损亏 1，做成一轮赚几">盈亏比</label><span>' + box("at-ratio", "is-short", 'inputmode="decimal"') + " : 1</span>" +
      '<label for="at-lead" data-tip="停盘前多久撤单、平仓，截止碰上停盘才用">提前平仓</label><span>' + box("at-lead", "is-short", 'inputmode="numeric"', set.lead) + " 秒</span>" +
      '<div class="is-full dui-muted" id="at-example"></div><div class="is-full dui-error-text" id="at-err" aria-live="polite"></div></form>');
    $("at-ratio").value = set.ratio;
    form.floor = set.floor;  // 旧设置，留着原样存回去
    paintSettings();
    focusOn("at-tol");
  }
  function paintSettings() {
    var tol = Number($("at-tol").value), ratio = Number($("at-ratio").value), s = tol > 0 && ratio > 0 ? root.AutoTradeMath.stops({ low: 154, high: 158 }, { tol: tol, stop: "fixed", ratio: ratio }) : null;
    $("at-example").textContent = s && s[0] < 154 ? "例 154 ~ 158：" + ($("at-stop").value === "fixed" ? "止损 " : "基准 ") + s[0].toFixed(2) + " / " + s[1].toFixed(2) : "";
  }

  /* ---------- 事件 ---------- */
  function onClick(ev, hit) {
    if (!form) return false;
    var id;
    if (hit("close") || ev.target.hasAttribute("data-at-mask")) close();
    else if ((id = hit("pick"))) pick(id);
    else if (hit("kind")) { if (paper()) { setLive(!form.live); if (form.symbol && !form.ownShares) fill(); } else say("实盘还没开放，先用推演"); }
    else if (hit("save")) {
      if (isPlan()) savePlan();
      else send("/api/auto-trade/settings", { tol: $("at-tol").value, stop: $("at-stop").value, ratio: $("at-ratio").value, floor: form.floor, lead: $("at-lead").value });
    } else return false;
    return true;
  }
  var CROSSED = "最高价要高于最低价";
  function crossed() { var high = Number($("at-high").value), low = Number($("at-low").value); return high > 0 && low > 0 && high <= low; }
  function retime(change) {
    form.ownTime = true;
    change();
    paintTime();
    if (!form.ownHigh || !form.ownLow) fill(); else calc();
  }
  document.addEventListener("change", function (ev) {
    var t = ev.target;
    if (!form) return;
    if (t.id === "at-high" || t.id === "at-low") {
      say(crossed() ? CROSSED : "");
      if (!crossed() && Number($("at-high").value) > 0 && Number($("at-low").value) > 0) pullMost();
      return;
    }
    if (t.id !== "at-end") return;
    var typed = root.DeskUI.parseTime(t.value);  // 没填对就恢复原来的
    retime(function () { if (typed) setEnd(typed); });
  });
  document.addEventListener("input", function (ev) {
    var t = ev.target;
    if (!form || !t.closest || !t.closest(FORMS)) return;
    say("");
    form.ai = false;
    if (form.kind === "settings") return paintSettings();
    if (t.id === "at-symbol") {
      if (t.value.trim().toUpperCase() !== form.symbol) { form.symbol = ""; form.most = null; form.mostOf = ""; form.mostKey = ""; form.mostPromise = null; form.mostTurn = (form.mostTurn || 0) + 1; calc(); pullBands(); }
      return suggest();
    }
    if (t.id === "at-high") form.ownHigh = form.setHigh = true;
    if (t.id === "at-low") form.ownLow = form.setLow = true;
    if (t.id === "at-shares") form.ownShares = true;
    if (t.id === "at-end") return;  // 打完离开再认，见下面的 change
    calc();
  });
  /* 回车：标的 → 最高 → 最低 → 提交按钮，再回车出确认框 */
  document.addEventListener("keydown", function (ev) {
    if (ev.key !== "Enter" || ev.isComposing || !form || !ev.target.closest(FORMS) || ev.target.tagName !== "INPUT") return;
    ev.preventDefault();
    var first = document.querySelector("[data-at-pick]");
    if (ev.target.id === "at-symbol") return first ? pick(first.getAttribute("data-at-pick")) : form.symbol && focusOn("at-high");
    if (ev.target.id === "at-high") return focusOn("at-low");
    $("at-save").focus();
  });
  /* 焦点离开就收起下拉；标的打完没选、直接去填别的，就用打的这个代码 */
  document.addEventListener("focusout", function (ev) {
    var id = ev.target.id;
    if (!isPlan()) return;
    if (id !== "at-symbol" || !$("at-found")) return;
    asked++;
    $("at-found").innerHTML = "";
    var typed = form.symbol ? "" : root.DeskCore.cleanSymbol(ev.target.value.trim().toUpperCase());
    if (typed) pick(typed, true);
  });
  document.addEventListener("submit", function (ev) { if (ev.target.id === "at-form") ev.preventDefault(); });
  root.setInterval(function () {
    if (!isPlan()) return;
    if (!form.dock) $("at-now").textContent = ctx.clock(ctx.now(), true);
    followClock();
    if (Date.now() >= form.bandsNext && isOpen() && !document.hidden) pullBands();
  }, 500);

  root.AutoTradeForm = {
    openPlan: openPlan, openDock: openDock, openSettings: openSettings, close: close, onClick: onClick, onQuote: onQuote,
    isOpen: isOpen, symbol: function () { return isPlan() && isOpen() ? form.symbol : ""; }, dockedIn: function (host) { return !!form && form.dock === host; }
  };
})(window);
