/* 自动交易（#auto-trade）：列表页，点一行进监控页 #auto-trade/编号；新建、修改、设置的弹框在 auto-trade-form.js。
   个股右栏那一格在 auto-trade-pane.js，只管新建，和这页共用数据、行情和同一张表单。
   界面全用 DeskUI 组件。不下单；推演在截止后才算，没有的数写「--」，不放假数。模拟盘、实盘（live）的真实挂单和按钮在 auto-trade-run.js。 */
(function (root) {
  "use strict";

  var state = { data: null, error: "", filter: "all", find: "", sort: { key: "", dir: 0, mode: "val" }, seq: 0, bound: false, skew: 0, from: "", formAt: "" };  // from 进监控页之前在哪；formAt 弹框是在哪页打开的
  var quotes = {}, charts = {}, asking = {};  // 代码 → 行情行 / { bars, marks, points } / 正在取

  function $(id) { return document.getElementById(id); }
  function esc(v) { return root.DeskCore.esc(v); }
  function toast(msg, kind) { root.DeskCore.toast(msg, kind || "info"); }
  function onPage() { return /^#auto-trade([/?]|$)/.test(root.location.hash || ""); }
  function plans() { return (state.data && state.data.plans) || []; }
  /* 换到别的页就算离开；自动交易页里面来回切不算 */
  function where() { return onPage() ? "#auto-trade" : root.location.hash; }
  function planOf(id) { return plans().find(function (p) { return p.plan_id === id; }); }
  function detailId() {
    var m = /^#auto-trade\/([^?]+)/.exec(root.location.hash || "");
    return m ? decodeURIComponent(m[1]) : "";
  }
  function now() { return Date.now() / 1000 + state.skew; }

  /* ---------- 写法 ---------- */
  function two(n) { return ("0" + n).slice(-2); }
  function clock(ts, seconds) { var d = new Date(ts * 1000); return two(d.getHours()) + ":" + two(d.getMinutes()) + (seconds ? ":" + two(d.getSeconds()) : ""); }
  function until(ts) { return clock(ts, ts % 60 !== 0); }  // 截止：提前平仓的带上秒
  function day(ts) { var d = new Date(ts * 1000); return two(d.getMonth() + 1) + "/" + two(d.getDate()); }
  function money(v) { return Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function centsHtml(v) {
    v = Math.round(v * 100) / 100;
    var t = Math.abs(v).toLocaleString("en-US", { minimumFractionDigits: 2 }).split(".");
    return (v < 0 ? "−" : v > 0 ? "+" : "") + t[0] + "<i>." + t[1] + "</i>";
  }
  function signed(v) { v = Math.round(v); return (v < 0 ? "−" : v > 0 ? "+" : "") + Math.abs(v).toLocaleString("en-US"); }
  function nextDay(p) { return '<span class="dui-next-day">' + (day(p.end_ts) !== day(p.start_ts) ? "+1" : "") + "</span>"; }
  function span(sec) {
    sec = Math.max(0, Math.floor(sec));
    var d = Math.floor(sec / 86400), h = sec % 86400;
    return (d ? d + " 天 " : "") + Math.floor(h / 3600) + ":" + two(Math.floor(h % 3600 / 60)) + ":" + two(h % 60);
  }
  function unit(p) { return p.symbol === "MNQ" ? "手" : "股"; }
  function real() { return !!(state.data && state.data.paper && state.data.paper.real); }
  function kindName(p) { return p.live ? real() ? "实盘" : "模拟盘" : "推演"; }
  function look(p) { return p.live && real() ? "is-live" : "is-sim"; }  // 实盘蓝色，其余灰
  function strategyName(key) {
    var s = ((state.data && state.data.strategies) || []).find(function (row) { return row[0] === key; });
    return s ? s[1] : "--";
  }
  function netOf(p) {
    if (p.live) return root.AutoTradeRun.net(p);
    var r = p.result && p.result.strategies && p.result.strategies[p.strategy];
    return r && !r.skipped ? r.net : null;
  }
  function netHtml(p, cents) {  // cents：带两位小数，监控页的大数字用
    var v = netOf(p), text = (cents ? centsHtml : signed)(v || 0);
    if (v != null && root.AutoTradeRun.stopped(p)) return '<b class="dui-muted" data-tip="程序停了，这是它最后报的">' + text + "</b>";
    return v == null ? "--" : '<b class="' + root.DeskUI.pnlCls(v) + '">' + text + "</b>";
  }
  var names = null;
  function nameOf(symbol) {
    if (!names) {
      names = { MNQ: "微型纳指期货" };
      var boot = root.DeskCore.readScriptJson ? root.DeskCore.readScriptJson("desk-boot", {}) : {};
      (boot.catalog || []).concat(boot.rows || []).forEach(function (r) { if (r.name && r.name !== r.symbol) names[r.symbol] = r.name; });
    }
    return names[symbol] || "";
  }
  function allNames() { nameOf(""); return names; }

  /* ---------- 行情 ---------- */
  function priceOf(p) { var own = root.AutoTradeRun.quote(p); return p.state === "已结束" ? null : own ? own.last : lastOf(p.symbol); }
  function lastOf(symbol) { var q = quotes[symbol]; return q && q.last > 0 ? Number(q.last) : null; }
  /* 行情接口只读已经订了的线；没关注的股票要自己租，75 秒不续自动退，离开页面马上退 */
  var lease = { id: "at_" + Math.random().toString(36).slice(2, 10), key: "", at: 0 }, pulling = false;
  function rent(symbols) {
    var key = symbols.join(","), t = Date.now();
    if (key === lease.key && (!key || t - lease.at < 30000)) return;
    lease.key = key;
    lease.at = t;
    root.DeskCore.apiJson("/api/picks/presence", { method: "POST", keepalive: true, json: { tab_id: lease.id, active: !!key, symbols: symbols, indices: false, book: "" } });
  }
  /* 不是实时价：没连上，或只有收盘价 */
  function isOld(symbol) {
    var q = quotes[symbol];
    return !!q && (!!q.stale || /^(bar_close|ib_close|stale_cache|stale_quote|none)?$/.test(q.price_source || ""));
  }
  /* 能拿来算赚亏的实时行情；旧价、延迟的不用 */
  function fresh(symbol) { var q = quotes[symbol]; return q && q.last > 0 && !q.delayed && !isOld(symbol) ? q : null; }
  /* 能不能挂看这个价：旧价不算，延迟的算 */
  function priceNow(symbol) { return isOld(symbol) ? null : lastOf(symbol); }
  var session = null;
  /* 这一页要盯的股票。监控页只盯那一条 */
  function wanted(extra) {
    var id = detailId(), want = extra ? [extra] : [];
    if (root.AutoTradeForm.symbol()) want.push(root.AutoTradeForm.symbol());
    if (onPage()) plans().forEach(function (p) { if (id ? p.plan_id === id : p.state !== "已结束") want.push(p.symbol); });
    return want.filter(function (s, i) { return s !== "MNQ" && want.indexOf(s) === i; }).slice(0, 40);
  }
  /* 行情走面板那条长连接：报上要哪些股票，盈透来新价就推过来。连接断了、别的页面上开着新建框，才自己去问 */
  var told = "";
  function pull(extra, force) {
    var want = wanted(extra), live = root.__PANEL_LIVE;
    rent(want);
    if (onPage() && told !== want.join(",") && root.DeskPanel && root.DeskPanel.syncPresence) { told = want.join(","); root.DeskPanel.syncPresence(); }
    if (!force && !extra && onPage() && live && live.isWsReady() && want.every(function (s) { return quotes[s]; })) return Promise.resolve();
    if (!want.length || (pulling && !extra)) return Promise.resolve();
    pulling = true;
    return root.DeskCore.apiJson("/api/picks/quotes?symbols=" + encodeURIComponent(want.join(","))).then(function (res) { pulling = false; take(res, want); });
  }
  function take(res, want) {
    session = res.session || session;
    (res.rows || []).forEach(function (r) { if (want.indexOf(r.symbol) >= 0) quotes[r.symbol] = r; });
    plans().forEach(function (p) { if (p.live) root.AutoTradeRun.reprice(p, fresh(p.symbol)); });
    tick();
    root.AutoTradeForm.onQuote();
  }
  /* 走势一秒记一个点，留 160 个 */
  function sample() {
    wanted().forEach(function (s) {
      var c = charts[s], last = lastOf(s);
      if (!c || !last || isOld(s)) return;
      c.points.push(last); c.times.push(now());
      if (c.points.length > 160) { c.points.shift(); c.times.shift(); }
    });
  }
  /* 近两周日线（定默认高低点）、最近的 5 分钟走势和它的高低点（微调止损用）。旧数据不画，免得和现价对不上。
     日线和高低点会变，五分钟后再有人要就重取；没取到的不记，下次接着取 */
  var KEEP = 300000;
  function chartOf(symbol) {
    var got = charts[symbol];
    if (symbol === "MNQ" || (got && Date.now() - got.at < KEEP)) return Promise.resolve(got);
    if (asking[symbol]) return asking[symbol];
    got = got || { bars: [], marks: null, points: [], times: [], at: 0, drawn: false };
    var get = function (view) { return root.DeskCore.apiJson("/api/stock/" + encodeURIComponent(symbol) + "?chart=" + view + "&rth=0&watch=0&chart_req=1"); };
    asking[symbol] = get("day").then(function (res) {
      var bars = (res.ok && res.chart && res.chart.bars) || [];
      delete asking[symbol];
      charts[symbol] = got;
      if (!bars.length) return got;
      got.bars = bars;
      got.at = Date.now();
      if (res.header && (res.header.name_zh || res.header.name_en)) allNames()[symbol] = res.header.name_zh || res.header.name_en;
      return got;
    });
    get("5min").then(function (res) {
      var c = res.ok && res.chart, bars = (c && c.bars) || [];
      var good = bars.length && c.view === "5min" && !c.error && !c.stale_until;
      if (good) got.marks = root.AutoTradeMath.swings(bars);
      if (!got.drawn && good) {
        got.drawn = true;
        bars = bars.slice(-110);
        got.points = bars.map(function (b) { return Number(b.close); }).concat(got.points).slice(-160);
        got.times = bars.map(function (b) { return fromEt(b.ts); }).concat(got.times).slice(-160);
      }
      tick();
      root.AutoTradeGuide.refresh();
      root.AutoTradeForm.onQuote();
    });
    return asking[symbol];
  }
  /* 美东的 "2026-12-28 13:15" 换成时间戳 */
  function fromEt(text) {
    var utc = Date.parse(text.replace(" ", "T") + ":00Z"), ny = Date.parse(new Date(utc).toLocaleString("sv-SE", { timeZone: "America/New_York" }).replace(" ", "T") + "Z");
    return (2 * utc - ny) / 1000;
  }
  /* 走势每个点的时间，末尾多一个给现价。做完的计划只存了价格，按开始到截止平均排 */
  function timesOf(p, own) {
    if (p.result && p.result.points) return p.result.points.map(function (v, i, all) { return p.start_ts + (p.end_ts - p.start_ts) * i / Math.max(1, all.length - 1); });
    if (own && !own.times) return own.points.map(function (v, i, all) { return Math.floor(now() / 60) * 60 - (all.length - 1 - i) * 60; }).concat(now());  // 旧版下单程序不报时间，一分钟一个点往回数
    return ((own || charts[p.symbol] || {}).times || []).concat(now());
  }
  function pointsOf(symbol) { return (charts[symbol] && charts[symbol].points) || []; }

  /* ---------- 列表 ---------- */
  function cell(p, col) {
    var U = root.DeskUI, last = priceOf(p);
    switch (col.k) {
      case "num": return { html: "AT" + p.num };
      case "symbol": return { html: "<b>" + esc(p.symbol) + "</b>", tip: nameOf(p.symbol) + (p.contract ? " " + p.contract : "") };
      case "strategy": return { html: esc(strategyName(p.strategy)) };
      case "state": return { html: esc(p.state) };
      case "left": return { html: p.state === "进行中" ? span(p.end_ts - now()) : "--" };
      case "day": return { html: day(p.start_ts) };
      case "start": return { html: clock(p.start_ts) };
      case "end": return { html: until(p.end_ts) + nextDay(p) };
      case "low": case "high": return { html: money(p[col.k]) };
      case "last": return { html: last == null ? "--" : isOld(p.symbol) ? '<span class="dui-muted" data-tip="不是实时价">' + money(last) + "</span>" : money(last) };
      case "pos": return { html: p.state === "进行中" ? U.rangeBar(last, p.low, p.high) : "--" };
      case "net": return { html: netHtml(p) };
      case "times": return { html: p.times == null ? "--" : String(p.times), tip: "一进一出平掉算一次" };
      default: return { html: kindName(p) };
    }
  }
  function shown() {
    plans().forEach(function (p) { p.net = netOf(p); p.last = priceOf(p); p.times = root.AutoTradeRun.times(p); });  // 给表头排序用
    var find = state.find.trim().toUpperCase();
    return plans().filter(function (p) {
      var kept = state.filter === "all" || (state.filter === "end" ? p.state === "已结束" : (state.filter === "live") === !!p.live);
      return kept && (!find || ("AT" + p.num + " " + p.symbol + " " + nameOf(p.symbol)).toUpperCase().indexOf(find) >= 0);
    }).sort(function (a, b) {  // 没结束的在上，每段里刚建的在最前
      return (a.state === "已结束") - (b.state === "已结束") || b.num - a.num;
    });
  }
  function headHtml(U) {
    var set = state.data.settings, fixed = set.stop === "fixed", attr = 'data-at-settings="1" data-ai-exempt="pure-visual"';
    return U.pageHead({
      title: "自动交易", count: plans().length,
      metaHtml: '<button type="button" class="dui-meta" ' + attr + ' data-tip="离最高、最低还差多少就动手，占区间的百分比">容差 <b>' + set.tol + "%</b></button>" +
        '<button type="button" class="dui-meta" ' + attr + ' data-tip="' + (fixed ? "赚 : 亏" : "先按盈亏比算止损，再躲开旁边的高低点") + '">盈亏比 <b>' + set.ratio + " : 1</b>" + (fixed ? "" : " 微调") + "</button>",
      actionsHtml: U.button({ label: "策略", attr: 'data-at-guide="1" data-ai-exempt="pure-visual"' }) + U.button({ label: "设置", attr: attr }) + U.button({ label: "+ 新建", primary: true, attr: 'data-at-new="1" data-ai-exempt="pure-visual"' }),
      filtersHtml: U.segmented({ attr: 'data-ai-exempt="pure-visual" data-at-filter', value: state.filter, items: [
        { id: "all", label: "全部" }, { id: "live", label: real() ? "实盘" : "模拟盘", tip: real() ? "真的往盈透实盘账户发单，是真钱" : "真的往盈透模拟账户发单；实盘还没开放" }, { id: "sim", label: "推演", tip: "不下单，截止后用真实行情算一遍" }, { id: "end", label: "已结束" }] }),
      toolsHtml: U.input({ id: "at-find", cls: "dui-inp-find", placeholder: "搜索", value: state.find, tip: "编号、代码或名称" }) +
        U.button({ label: "列", attr: 'data-at-cols="1" data-ai-exempt="pure-visual"', tip: "列设置" })
    });
  }
  function tableHtml(U) {
    return U.renderDeskTableBlock({
      pageId: "auto_trade", theadId: "auto-trade-thead", cls: "is-ruled", schema: root.LedgerSchemas.getSchema("auto_trade"),
      rows: shown(), sort: state.sort, tieKey: function (p) { return p.plan_id; },
      emptyText: plans().length ? "没有" : "还没有，点「+ 新建」",
      rowAttr: function (p) { return 'class="is-click ' + look(p) + '" tabindex="0" data-at-row="' + esc(p.plan_id) + '"'; },
      renderCell: cell
    });
  }
  function paintTable() {
    var U = root.DeskUI;
    if (!$("at-table")) return;
    $("at-table").innerHTML = tableHtml(U);
    root.LedgerSchemas.bindTable("auto-trade-thead", "auto_trade", state.sort, function (next) { state.sort = next; paintTable(); }, paintTable);
  }

  /* ---------- 监控页 ---------- */
  function editsHtml(p) {
    var names = { symbol: "标的", high: "最高", low: "最低", stop_high: "上止损", stop_low: "下止损", start_ts: "开始", end_ts: "截止", shares: "股数", strategy: "策略" };
    var show = function (k, v) { return /_ts$/.test(k) ? day(v) + " " + (k === "end_ts" ? until(v) : clock(v)) : k === "strategy" ? strategyName(v) : k === "symbol" ? v : Number(v).toLocaleString("en-US"); };
    if (!p.edits || p.edits.length < 2) return "";
    return '<details class="dui-log"><summary>改过 ' + (p.edits.length - 1) + " 次</summary>" + p.edits.slice().reverse().map(function (e) {
      var at = Date.parse(e.at) / 1000;
      return '<div><span class="dui-muted">' + day(at) + " " + clock(at, true) + "</span><span>" + (e.changes.length ? e.changes.map(function (c) {
        return esc(names[c[0]] + " " + show(c[0], c[1]) + " → " + show(c[0], c[2]));
      }).join("，") : "新建") + "</span></div>";
    }).join("") + "</details>";
  }
  /* 没有成交时写明为什么 */
  function whyEmpty(p, r) {
    var sim = state.data.sim || {};
    if (p.state === "待开") return "还没开始";
    if (r.note) return r.note;
    if (r.strategies) return "一笔都没成交";
    if (!sim.ready) return "还不能推演：这台电脑没装推演程序";
    if (p.state === "进行中") return "截止后几分钟出结果";
    if (sim.running) return "正在算，几分钟后出结果";
    return sim.error ? "还没算出来，10 分钟内再试：" + sim.error : "还没算，连着盈透时会自动算";
  }
  var WHY = { S: "止损", X: "到点平", GF: "网格收", T: "", GX: "" };
  function tradesHtml(U, p) {
    var r = p.result || {}, list = (r.trades || []).slice().sort(function (a, b) { return a.close_ts - b.close_ts || a.open_ts - b.open_ts; });
    return '<div class="dui-detail-box"><b>成交' + (list.length ? ' <span class="dui-muted">已平 ' + list.length + "</span>" : "") + "</b>" +
      (list.length ? U.tradePairs(list.map(function (t, i) {
        return { no: "RT" + (i + 1), side: t.side, qty: t.qty, unit: p.symbol === "MNQ" ? "手" : "股", net: t.net, note: WHY[t.why] || (t.grid ? "网格" : ""),
          open: money(t.open), openAt: clock(t.open_ts, true), close: money(t.close), closeAt: clock(t.close_ts, true), attr: root.AutoTradeRun.pickAttr(r.trades.indexOf(t)) };
      }).reverse()) : '<div class="dui-muted">' + esc(whyEmpty(p, r)) + "</div>") + "</div>";
  }
  function deleteButton(p) {
    return root.DeskUI.button({ label: "删除", attr: 'data-at-del="' + esc(p.plan_id) + '" data-ai-exempt="destructive"' });
  }
  function detailHtml(U, id) {
    var p = planOf(id), back = U.button({ label: "返回", attr: 'data-at-back="1" data-ai-exempt="route-nav"' });
    if (!p) return U.topPanel([back]) + '<div class="dui-empty">这条不存在或已删除</div>';
    var r = p.result || {}, ended = p.state === "已结束";
    var twins = plans().filter(function (x) { return x.symbol === p.symbol && x.start_ts === p.start_ts && x.end_ts === p.end_ts; })
      .sort(function (a, b) { return a.num - b.num; });
    var open = foldOpen(), plan = [
      ["时间", day(p.start_ts) + " " + clock(p.start_ts) + " ~ " + until(p.end_ts) + (day(p.end_ts) !== day(p.start_ts) ? "<sup>+1</sup>" : "")],
      [p.symbol === "MNQ" ? "数量" : "股数", p.shares ? p.shares.toLocaleString("en-US") : "--"], ["容差", p.dev ? money(p.dev) : "--"]
    ];
    var o = p.shares ? root.AutoTradeMath.outcome(p) : null, same = o && Math.round(o.down) === Math.round(o.up);
    var guess = !o ? [] : [
      ["赚约", signed(o.win), "dui-up", "做成一轮，不含手续费"],
      ["亏约", signed(-o.down) + (same ? "" : " / " + signed(-o.up)), "dui-down", "打到止损，不含手续费" + (same ? "" : "；前面是下方，后面是上方")],
      ["盈亏比", root.AutoTradeMath.ratioText(o.win, Math.max(o.down, o.up)), "", "赚 : 亏。两边亏得不一样时，按亏得多的算"]
    ];
    var real = r.low == null ? "" : U.kvCard("实际", [
      ["最低", money(r.low) + ' <span class="dui-muted">差 ' + money(Math.abs(p.low - r.low)) + "</span>"],
      ["最高", money(r.high) + ' <span class="dui-muted">差 ' + money(Math.abs(p.high - r.high)) + "</span>"]]);
    return '<div class="dui-pin">' + U.topPanel([back + '<div class="dui-col"><small>' + esc(nameOf(p.symbol) + (p.contract ? " " + p.contract : "")) + '</small><strong class="dui-code">' + esc(p.symbol) + "</strong></div>" +
        '<div class="dui-col is-main"><small>盈亏 <span id="at-back" data-tip="盈亏 ÷ 投入"></span></small><span class="dui-hero" id="at-net" data-tip="手续费已经减掉">' + netHtml(p, true) + "</span></div>" +
        (ended ? "" : (p.live ? '<div class="dui-col"><small>持仓</small><span class="dui-figure" id="at-pos" data-tip="负数是卖空"></span></div>' : "") +
          '<div class="dui-col"><small>现价 <span id="at-pct" data-tip="和昨天收盘比"></span></small><span class="dui-figure is-last" id="at-last">--</span></div>' +
          (p.live ? '<div class="dui-col"><small>均价</small><span class="dui-figure is-avg" id="at-avg"></span></div>' : "")) +
        '<div class="dui-spacer">' +
        (p.state === "待开" ? U.button({ label: "修改", attr: 'data-at-edit="' + esc(p.plan_id) + '" data-ai-exempt="destructive"' }) + deleteButton(p) : "") +
        '<span class="dui-acts" id="at-run-btns"></span><span class="dui-countdown" id="at-left"></span></div>',
        '<span class="dui-kind ' + look(p) + '">' + kindName(p) + "</span><span>" + esc(strategyName(p.strategy)) + '</span><span class="dui-muted">AT' + p.num + '</span><dl class="dui-facts" data-tip="预测的最低 ~ 最高"><dd>' + money(p.low) + " ~ " + money(p.high) + '</dd></dl><dl class="dui-facts" id="at-gap"></dl>' + (p.live ? '<div class="dui-facts" id="at-run"></div>' : "")]) + "</div>" +
      '<div class="dui-split is-fill"><div class="dui-detail-box"><div id="at-chart"></div></div><div class="dsplit" id="at-split" title="左右拖动调宽，双击复位"><i></i></div>' +
        (p.live ? '<div class="dui-detail-box" id="at-trades"></div>' : tradesHtml(U, p)) + "</div>" +
      '<div class="dui-detail-box is-line">' + U.foldButton(open, 'data-at-fold="1"', true) +
        '<button type="button" class="dui-meta" data-at-copy="' + esc(p.plan_id) + '" data-ai-exempt="pure-visual" data-tip="照这条再建一条，可以改了再提交">复制</button>' +
        (open ? "" : '<dl class="dui-facts">' + plan.concat(guess).map(function (r) { return "<dt>" + r[0] + '</dt><dd class="' + (r[2] || "") + '">' + r[1] + "</dd>"; }).join("") + "</dl>") + "</div>" +
      (!open ? "" : '<div class="dui-kv-row">' + U.kvCard("计划", plan) + (guess.length ? U.kvCard("预计", guess) : "") + real + "</div>" +
      (twins.length > 1 ? '<div class="dui-detail-box is-line"><span class="dui-muted" data-tip="同一标的、同一时间段，不同的几条各赚多少；点一下切过去">对比</span>' + twins.map(function (x) {
        return '<button type="button" class="dui-btn' + (x === p ? " is-on" : "") + '" data-at-row="' + esc(x.plan_id) + '" data-ai-exempt="route-nav">AT' + x.num + " " + esc(strategyName(x.strategy)) + "&nbsp; " + netHtml(x) + "</button>";
      }).join("") + "</div>" : "") +
      (editsHtml(p) ? '<div class="dui-detail-box">' + editsHtml(p) + "</div>" : ""));
  }
  /* 图和挂单之间能左右拖，宽度记在这台电脑上 */
  function sideWidth(w) { document.documentElement.style.setProperty("--at-side", w + "px"); }
  function bindSplit() {
    var grip = $("at-split"), side = grip && grip.nextElementSibling, wide = 0;
    if (!side) return;
    side.id = side.id || "at-side";
    try { wide = Number(localStorage.getItem("desk.atSideW")); } catch (_e) {}
    if (wide) sideWidth(wide);
    root.DeskDetail.bindDetailGrip(grip, side.id, 380, 410, function (w) { wide = w; $(side.id).style.width = ""; sideWidth(w); tick(); }, function () {
      try { if (wide) localStorage.setItem("desk.atSideW", String(wide)); } catch (_e) {}
    });
  }
  function foldOpen() { try { return localStorage.getItem("desk.atPlanOpen") === "1"; } catch (_e) { return false; } }

  /* 数字变了就闪一下，涨绿跌红 */
  var before = {};
  function flash(el, was, value) {
    if (was === value) return;
    el.classList.remove("is-tick-up", "is-tick-down"); void el.offsetWidth;
    el.classList.add(value > was ? "is-tick-up" : "is-tick-down");
  }

  /* 每秒和每次来行情时只改会变的那几处，不重画整页 */
  function tick() {
    var p = planOf(detailId()), U = root.DeskUI;
    if (!onPage()) return;
    if (!p) {
      document.querySelectorAll("#at-table [data-at-row]").forEach(function (tr) {
        var row = planOf(tr.getAttribute("data-at-row"));
        if (!row) return;
        ["left", "last", "pos"].forEach(function (k) {
          var td = tr.querySelector('[data-k="' + k + '"]'), html = cell(row, { k: k }).html;
          if (!td || td._html === html) return;
          var was = td._num, value = k === "last" ? priceOf(row) : null;
          td.innerHTML = td._html = html;
          if (k === "last") {
            td._num = value;
            if (was && value) flash(td, was, value);
          }
        });
      });
      return;
    }
    var left = $("at-left"), own = root.AutoTradeRun.quote(p), last = priceOf(p), sec = p.end_ts - now();
    if (!left) return;
    left.classList.toggle("is-soon", p.state === "进行中" && sec <= 300);
    left.innerHTML = p.state === "已结束" ? "<b>已结束</b>" : p.state === "进行中" ? "<small>距截止 </small><b>" + span(sec) + "</b>" : "<small>距开始 </small><b>" + span(p.start_ts - now()) + "</b>";
    if ($("at-last")) {
      $("at-last").textContent = last == null ? "--" : money(last);
      $("at-last").setAttribute("data-tip", last != null && !own && isOld(p.symbol) ? "旧价" : "现价");
    }
    if ($("at-pct")) {
      var prev = (quotes[p.symbol] || {}).prev, pct = last != null && prev > 0 ? (last / prev - 1) * 100 : null;
      $("at-pct").innerHTML = pct == null ? "" : '<span class="' + root.DeskUI.pnlCls(pct) + '">' + root.DeskUI.pct(pct) + "</span>";
    }
    if ($("at-gap")) {
      $("at-gap").innerHTML = last == null ? "" : "<dt>距低</dt><dd>" + (last < p.low ? "破 " : "") + money(Math.abs(last - p.low)) + "</dd><dt>距高</dt><dd>" + (last > p.high ? "超 " : "") + money(Math.abs(p.high - last)) + "</dd>";
    }
    if (p.live) {
      root.AutoTradeRun.tick(p);
      var value = netOf(p), pay = root.AutoTradeRun.back(p), html = netHtml(p, true);
      if ($("at-net").innerHTML !== html) $("at-net").innerHTML = html;
      $("at-net").classList.toggle("is-long", Math.abs(value) >= 1e5);
      $("at-back").innerHTML = pay == null ? "" : '<span class="' + U.pnlCls(pay) + '">' + U.pct(pay) + "</span>";
      if (before.id === p.plan_id && before.net != null && value != null) flash($("at-net"), before.net, value);
      if ($("at-pos")) {
        var held = (p.run && p.run.pos) || 0;
        $("at-pos").textContent = (held < 0 ? "−" : "") + Math.abs(held).toLocaleString("en-US");
        $("at-avg").textContent = held ? money(p.run.avg) : "--";
      }
      before = { id: p.plan_id, net: value };
    }
    if (!$("at-chart") || !p.shares) return;
    var drawn = p.symbol !== "MNQ" && root.DeskChart && stockChart($("at-chart"), p, last);
    showPick(p, drawn && p.state === "已结束");
    if (drawn) return;
    var wide = Math.max(300, $("at-chart").clientWidth || 700);
    html = U.priceLevels({ id: "at-live-" + p.num, move: true, fit: [p.stop_low, p.stop_high], width: wide, height: Math.max(350, $("at-chart").clientHeight - 4), levels: root.AutoTradeRun.levels(p) || root.AutoTradeMath.levels(p), points: p.result && p.result.points ? p.result.points.slice(0, -1) : own ? own.points : pointsOf(p.symbol), times: timesOf(p, own), last: p.result && p.result.points ? p.result.points[p.result.points.length - 1] : last, label: "价位图" });
    if ($("at-chart")._html !== html) $("at-chart").innerHTML = $("at-chart")._html = html;
  }

  /* 点了「已平」里的哪一笔：图上那一对突出，其余变淡。图没画出来就点不了。每次重画后都重标一遍 */
  var picked = { id: "", i: null };
  function showPick(p, can) {
    document.querySelectorAll("#at-main [data-at-trade]").forEach(function (box) {
      var on = can && picked.id === p.plan_id && picked.i === Number(box.getAttribute("data-at-trade"));
      box.classList.toggle("is-on", !!on);
      if (!can) return ["role", "tabindex", "aria-pressed"].forEach(function (k) { box.removeAttribute(k); });
      box.setAttribute("role", "button"); box.setAttribute("tabindex", "0"); box.setAttribute("aria-pressed", String(!!on));
    });
  }
  function pick(box) {
    var id = detailId(), i = Number(box.getAttribute("data-at-trade"));
    if (box.getAttribute("role") !== "button") return;
    picked = { id: id, i: picked.id === id && picked.i === i ? null : i };
    tick();
  }

  /* 和个股页同一套图，线换成这条计划的挂单和止损。MNQ 没有个股图，用价位图。
     已截止的只画计划那一段，不看现在的价，下面多一条盈亏曲线；那一段的 K 线没有了就返回 false，也用价位图 */
  var stock = null, period = "1min";
  function stockChart(host, p, last) {
    var past = p.state === "已结束", view = past && period === "d5" ? "1min" : period, own = past ? p.plan_id : "";
    if (!stock || stock.symbol !== p.symbol || stock.view !== view || stock.own !== own) {
      stock = { symbol: p.symbol, view: view, own: own, at: 0, key: "", box: document.createElement("div") };  // 换周期、换股票、换计划就从头来，缩放也复位
      stock.box.innerHTML = '<div class="pbar">' + [["intraday", "分时"], ["1min", "1 分"], ["5min", "5 分"], ["15min", "15 分"], ["d5", "5 日"]].map(function (x) {
        return past && x[0] === "d5" ? "" : '<button type="button" class="pd' + (x[0] === view ? " on" : "") + '" data-at-period="' + x[0] + '" data-ai-exempt="pure-visual">' + x[1] + "</button>";
      }).join("") + '</div><div class="dui-chart"><div class="dui-muted">加载中…</div></div>' + (past ? '<div class="dui-chart-pnl" hidden></div>' : "");
    }
    var s = stock, el = s.box.children[1];
    if (past) askPast(p, s, el);
    if (past && s.at && !s.bars) return false;
    if (host.firstElementChild !== s.box) { host.replaceChildren(s.box); host._html = ""; }
    el._symbol = p.symbol; el._view = s.view; el._rth = 0;
    el._levels = (root.AutoTradeRun.levels(p) || root.AutoTradeMath.levels(p)).map(function (l) {
      return { price: l.p, kind: l.kind === "grid" ? "alert" : l.kind, label: (l.tag || ({ buy: "买 ", sell: "卖 " }[l.kind] || "网格 ") + l.qty) + " " + money(l.p) };
    });
    el._stockFills = root.DeskChartTrading.extractStockFills(p.symbol, { fills: root.AutoTradeRun.fills(p) }, [], true);
    if (past) dressPast(p, s, el);
    var draw = function () {
      var box = { w: el.clientWidth, h: el.clientHeight }, key = JSON.stringify([box, el._levels, s.at, el._stockFills.length, el._pickLink, past && netOf(p)]), q = past ? null : fresh(p.symbol);
      if (!s.bars || !box.w) return;
      var live = q ? q.last + "|" + Math.floor(now() / 5) : "", redo = key !== s.key;
      if (redo) root.DeskChart.drawChart(el, s.bars, s.chart, box);
      if (!redo && live === s.live) return;  // 价没变就不重画
      s.key = key; s.live = live;
      if (q) root.DeskChart.ingestLiveQuote(p.symbol, q, session, el);  // 曲线末尾和价格标签一秒一跳，和个股页同一套
    };
    draw();
    if (past) return true;
    if (s.busy || Date.now() - s.at < 20000) return true;
    s.busy = true;
    root.DeskCore.apiJson("/api/stock/" + encodeURIComponent(p.symbol) + "?chart=" + s.view + "&rth=0&watch=0&chart_req=1").then(function (res) {
      s.busy = false;
      s.at = Date.now();
      if (res.ok && res.chart && (res.chart.bars || []).length && res.chart.view === s.view) { s.bars = res.chart.bars; s.chart = res.chart; if (res.chart.stale_until) s.at -= 17000; }  // 先给的旧数据，三秒后再问
      else if (!s.bars) s.at -= 17000;  // 还在取，三秒后再问
      if (el.isConnected) draw();
    });
    return true;
  }
  /* 已截止那一段的 K 线。存过的取一次就够；还没存的隔几秒再问，顺便让看盘那边去取 */
  function askPast(p, s, el) {
    var soon = now() - p.end_ts < 7 * 86400;
    if (s.busy || s.saved || Date.now() - s.at < (s.bars ? 20000 : soon ? 5000 : 60000)) return;
    s.busy = true;
    root.DeskCore.apiJson("/api/auto-trade/bars?plan_id=" + encodeURIComponent(p.plan_id) + "&view=" + s.view).then(function (res) {
      var chart = res.ok && res.chart, all = root.AutoTradeRun.source(p).trades || [];
      s.busy = false;
      s.at = Date.now();
      s.saved = !!res.saved;
      if (chart && !s.saved && all.some(function (t) { return t.close_ts >= chart.bars[chart.bars.length - 1].t + chart.step; })) chart = null;  // 还没取到最后一笔那里
      if (chart) {
        if (el._pinnedRight && el._winF && el._winF.start <= 0) el._hasWin = false;  // 没缩放过：新来的几根也整段铺开
        s.bars = chart.bars;
        s.chart = chart;
      }
      if (!s.saved && soon) root.DeskCore.apiJson("/api/stock/" + encodeURIComponent(p.symbol) + "?chart=1min&rth=0&watch=0&chart_req=1");
      if (stock === s) tick();
    });
  }
  /* 已截止的图多出来的：起止线、盈亏曲线、点中的那一笔 */
  function dressPast(p, s, el) {
    var from = root.AutoTradeRun.source(p), strip = s.box.children[2], curve = s.bars ? root.DeskChartPnl.series((from.trades || []).concat(from.lots || []), s.bars, s.chart.step, p.start_ts, p.end_ts, netOf(p)) : [];
    strip.hidden = !curve.length;
    el._past = true;
    el._pickLink = picked.id === p.plan_id ? picked.i : null;
    el._onDraw = function (m) {
      root.DeskChartPnl.timeMarks(el, m, [{ ts: p.start_ts, label: "开始" }, { ts: p.end_ts, label: "截止" }], s.chart.step);
      root.DeskChartPnl.draw(strip, el, m, curve, signed);
    };
  }

  /* ---------- 画页面、取数 ---------- */
  function paint() {
    var host = $("auto-trade-root"), U = root.DeskUI;
    if (!host || !U) return;
    if (!host.firstElementChild) host.innerHTML = '<div class="dui-body dui-lg" id="at-main"></div>';
    bindOnce(host);
    var id = detailId(), main = $("at-main");
    if (state.error && !state.data) { main.innerHTML = U.errorBlock({ message: state.error, retryAttr: 'data-at-retry="1" data-ai-exempt="pure-visual"' }); return; }
    if (!state.data) { main.innerHTML = '<div class="dui-empty">加载中…</div>'; return; }
    if (id) {
      main.innerHTML = detailHtml(U, id);
      var p = planOf(id);
      if (p && p.state !== "已结束") chartOf(p.symbol);
      bindSplit();
    } else {
      var typing = document.activeElement && document.activeElement.id === "at-find";
      main.innerHTML = headHtml(U) + '<div id="at-table"></div>';
      paintTable();
      if (typing) { $("at-find").focus(); $("at-find").setSelectionRange(state.find.length, state.find.length); }
    }
    if (state.error) main.insertAdjacentHTML("afterbegin", '<div class="dui-warn-text" role="status">没刷新成，下面是 ' + clock(state.at, true) + " 的：" + esc(state.error) + "</div>");
    tick();
  }
  function load() {
    var seq = ++state.seq;
    start();
    if (!state.data && onPage()) paint();
    return root.DeskCore.apiJson("/api/auto-trade/plans").then(function (res) {
      if (seq !== state.seq) return;
      state.error = res.ok ? "" : (res.error || "读不到自动交易的记录");
      if (res.ok) { res.plans.forEach(root.AutoTradeRun.settle); state.data = res; state.at = Date.now() / 1000; state.skew = res.now - Date.now() / 1000; }
      if (onPage()) paint();
      root.AutoTradePane.paintTop();
      if (res.ok) pull(null, true);
      if (onPage() && root.DeskAIUIRegistry && root.DeskAIUIRegistry.notifyReady) root.DeskAIUIRegistry.notifyReady("auto-trade");
    });
  }
  function open() {
    var m = /[?&]symbol=([^&]+)/.exec(root.location.hash || "");
    if (!m) return load();
    root.history.replaceState(null, "", "#auto-trade");
    return create({ symbol: decodeURIComponent(m[1]).toUpperCase() });
  }
  /* 新建弹框，在哪页都能弹：like 里有的先填好，存不存由用户点 */
  function create(like) {
    return load().then(function () {
      if (state.data) root.AutoTradeForm.openPlan(ctx, null, like);
      else toast(state.error, "error");
    });
  }
  function go(id) { root.location.hash = id ? "auto-trade/" + encodeURIComponent(id) : "auto-trade"; }
  /* 从个股右栏进监控页，返回时回到原来那页 */
  function openFrom(id) { state.from = root.location.hash; go(id); }
  function showOnly(sym) { state.find = sym; state.filter = "all"; }
  function back() { if (state.from) root.location.hash = state.from; else go(""); }
  function cancel(id) {
    return root.DeskCore.apiJson("/api/auto-trade/plans/cancel", { method: "POST", json: { plan_id: id } }).then(function (res) {
      toast(res.ok ? "已删除" : (res.error || res.message || "删除失败"), res.ok ? "info" : "error");
      return res.ok;
    });
  }
  function remove(id) {
    var p = planOf(id);
    root.DeskUI.confirm({
      title: "删除 AT" + p.num, tag: [kindName(p), p.live], okLabel: "确认删除", warn: true, bodyHtml: planCard(p),
      onOk: function () {
        cancel(id).then(function (ok) {
          if (ok && detailId() === id) back();
          else load();
        });
      }
    });
  }
  /* 确认框里的那张卡：提交和删除共用 */
  function planCard(p, footHtml) {
    return root.DeskUI.heroCard({
      badge: (p.shares || 0).toLocaleString("en-US") + " " + unit(p), symbol: p.symbol, amount: money(p.low) + " ~ " + money(p.high), note: "预测 · " + strategyName(p.strategy), footHtml: footHtml,
      subHtml: day(p.start_ts) + " " + clock(p.start_ts) + " ~ " + until(p.end_ts) + (day(p.end_ts) !== day(p.start_ts) ? "<sup>+1</sup>" : "")
    });
  }

  function bindOnce(host) {
    if (state.bound) return;
    state.bound = true;
    host.addEventListener("click", function (ev) {
      var t = ev.target;
      var hit = function (name) { var el = t.closest("[data-at-" + name + "]"); return el ? el.getAttribute("data-at-" + name) : null; };
      var id;
      if (root.AutoTradeRun.onClick(ev)) return;
      if (hit("retry")) return load();
      if (hit("fold")) { try { localStorage.setItem("desk.atPlanOpen", foldOpen() ? "0" : "1"); } catch (_e) {} return paint(); }
      if (hit("trade") != null) return pick(t.closest("[data-at-trade]"));
      if ((id = hit("period"))) { period = id; return tick(); }
      if (hit("new")) return root.AutoTradeForm.openPlan(ctx, null, null);
      if (hit("settings")) return root.AutoTradeForm.openSettings(ctx);
      if (hit("guide")) return root.AutoTradeGuide.open(ctx);
      if (hit("cols")) return root.LedgerSchemas.openColsModal("auto_trade", t, paintTable);
      if (hit("back")) return back();
      if ((id = hit("filter"))) { state.filter = id; return paint(); }
      if ((id = hit("edit"))) return root.AutoTradeForm.openPlan(ctx, planOf(id), null);
      if ((id = hit("copy"))) return root.AutoTradeForm.openPlan(ctx, null, planOf(id));
      if ((id = hit("del"))) return remove(id);
      if ((id = hit("row"))) go(id);
    });
    host.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter" && ev.target.tagName === "TR" && ev.target.hasAttribute("data-at-row")) go(ev.target.getAttribute("data-at-row"));
      if ((ev.key === "Enter" || ev.key === " ") && ev.target.hasAttribute("data-at-trade")) { ev.preventDefault(); pick(ev.target); }
    });
    host.addEventListener("input", function (ev) { if (ev.target.id === "at-find") { state.find = ev.target.value; paintTable(); tick(); } });
  }

  /* 弹框和定时取数不归某一页管 */
  var started = false;
  function start() {
    if (started) return;
    started = true;
    var modal = document.createElement("div");
    modal.id = "at-modal";
    document.body.appendChild(modal);
    modal.addEventListener("click", function (ev) {
      root.AutoTradeForm.onClick(ev, function (name) { var el = ev.target.closest("[data-at-" + name + "]"); return el ? el.getAttribute("data-at-" + name) : null; });
    });
    root.addEventListener("hashchange", function () {
      root.AutoTradeRun.close();
      root.AutoTradeGuide.close();
      if (where() !== state.formAt && !root.AutoTradePane.owns()) root.AutoTradeForm.close();
      if (!detailId()) state.from = "";
      if (!onPage() && !root.AutoTradeForm.symbol()) rent([]);
    });
    document.addEventListener("visibilitychange", function () { if (document.hidden) rent([]); });
    root.addEventListener("pagehide", function () { rent([]); });
    root.addEventListener("resize", tick);
    var busy = function () { return document.hidden || !(onPage() || root.AutoTradeForm.isOpen()); };
    root.setInterval(function () { if (!busy()) { sample(); tick(); } }, 1000);
    var beat = 0;
    root.setInterval(function () { if (!busy() && (detailId() || ++beat % 2)) pull(); }, 1000);
    root.setInterval(function () { if (!document.hidden && onPage() && root.AutoTradeRun.wanted()) root.AutoTradeRun.poll(); }, 2000);
    // 状态会随时间变（待开 → 进行中 → 已结束），开着页面时跟着刷新
    root.setInterval(function () { if (!busy() && !root.AutoTradeForm.isOpen()) load(); }, 30000);
  }

  var ctx = {
    data: function () { return state.data; }, now: now, clock: clock, day: day, money: money, signed: signed, unit: unit, two: two, editsHtml: editsHtml,
    nameOf: nameOf, allNames: allNames, quote: function (s) { return quotes[s]; }, lastOf: lastOf, priceNow: priceNow, fresh: fresh, chartOf: chartOf, chart: function (s) { return charts[s]; },
    pointsOf: pointsOf, timesOf: timesOf, pull: pull, reload: load, toast: toast,
    onOpen: function () { state.formAt = where(); }, plans: plans, strategyName: strategyName, kindName: kindName, real: real, span: span, netHtml: netHtml,
    error: function () { return state.error; }, rest: function () { if (!onPage()) rent([]); }, create: create, openFrom: openFrom, showOnly: showOnly, remove: remove, planCard: planCard,
    edit: function (id) { root.AutoTradeForm.openPlan(ctx, planOf(id), null); }
  };
  /* 下单程序的新数来了：开关变了才重画整页，平时只改会变的几处 */
  ctx.redraw = function (all) {
    if (!onPage()) return;
    if (all) return paint();
    if (!detailId()) paintTable();
    tick();
  };
  root.AutoTradeRun.init(ctx);
  root.AutoTradePage = { symbols: function () { return wanted(); }, onQuotes: function (res) { if (res && (onPage() || root.AutoTradeForm.isOpen())) take(res, wanted()); }, open: open, refresh: load, ctx: ctx };
})(window);
