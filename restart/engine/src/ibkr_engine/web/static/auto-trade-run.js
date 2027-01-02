/* 自动交易真下单的部分（模拟盘，或实盘）：监控页上的真实挂单、成交、持仓，以及「停止」「留仓」「平仓」。到时间自动开始，不用启动（ADR-0043）。
   发单由单独的程序做（ADR-0041；实盘 ADR-0042，提交时逐条确认，用蓝色），这里只传话、只显示它报来的数。AI 和语音不能点这里的按钮。 */
(function (root) {
  "use strict";

  var ATTR = ' data-ai-exempt="destructive"';
  var ctx = null, busy = false, asking = null;  // asking：开着的确认框 { id, close, card }

  function $(id) { return document.getElementById(id); }
  function esc(v) { return root.DeskCore.esc(v); }
  function paper() { return (ctx && ctx.data() && ctx.data().paper) || {}; }
  function real() { return !!paper().real; }
  /* 下单程序在跑，而且管着这条。实盘只管确认过的 */
  function minding(p) { return paper().running && (!real() || (paper().minds || []).indexOf(p.plan_id) >= 0); }
  function planOf(id) { return ctx.plans().find(function (p) { return p.plan_id === id; }); }
  function count(n) { return Math.abs(n).toLocaleString("en-US"); }
  function active(p) { return !!p.run && p.run.state === "运行" && paper().running; }
  /* 到时间了，程序还没接手：能停，还没有东西可平 */
  function starting(p) { return p.state === "进行中" && (!p.run || p.run.state === "待开"); }
  function post(url, body) { return root.DeskCore.apiJson("/api/auto-trade/paper/" + url, { method: "POST", json: body || {} }); }

  /* 程序停了：手里还有多少说不准，数停在它最后报的那一刻，写成灰的 */
  function stopped(p) { return !!ctx && !!p.live && !!p.run && p.run.state === "运行" && !paper().running; }

  /* 下单程序五秒才报一次价，合天的行情一秒一跳：拿新价把浮动和每笔赚亏重算一遍。q 是新鲜的实时行情，没有就用程序报的 */
  function reprice(p, q) {
    var r = p.run;
    if (!r || r.state !== "运行" || !(r.last > 0)) return;
    if (stopped(p)) q = null;
    var b = r.base || (r.base = { last: r.last, floating: r.floating, nets: (r.lots || []).map(function (l) { return l.net; }) });
    var last = q ? Number(q.last) : b.last, d = last - b.last;
    r.last = last;
    r.floating = b.floating + r.pos * d;
    (r.lots || []).forEach(function (l, i) { l.net = b.nets[i] + l.side * l.qty * d; });
  }
  /* 图上的买卖箭头：这条计划自己成交的，推演的用算出来的。做完的一进一出 link 相同，图上连一条线 */
  function fills(p) {
    var r = source(p), out = [], add = function (id, link, side, qty, price, ts, net) {
      out.push({ exec_id: id, link: link, symbol: p.symbol, side: side > 0 ? "BUY" : "SELL", qty: qty, price: price, net: net, time: new Date(ts * 1000).toISOString() });
    };
    (r.trades || []).forEach(function (t, i) {
      add("t" + i + "a", i, t.side, t.qty, t.open, t.open_ts, t.net);
      add("t" + i + "b", i, -t.side, t.qty, t.close, t.close_ts, t.net);
    });
    (r.lots || []).forEach(function (l, i) { add("l" + i, null, l.side, l.qty, l.open, l.open_ts); });
    return out;
  }
  /* 成交从哪来：真下单的只认真成交，不拿推演的顶 */
  function source(p) { return p.run || (p.live ? {} : p.result) || {}; }
  function net(p) { return p.run && !p.run.unpriced && p.run.state !== "没跑" && p.run.state !== "待开" ? p.run.realized + p.run.floating : null; }

  /* ---------- 状态和按钮 ---------- */
  /* 一句话说清现在什么情况。warn 的要让人看见 */
  function status(p) {
    var r = p.run, on = minding(p), left = p.left || {};
    if (p.state === "待开" && !active(p) && (left.pos || left.orders)) {
      return { warn: true, html: "待清零：" + (left.pos ? '<a href="#positions" data-ai-exempt="route-nav">持仓 ' + left.pos.toLocaleString("en-US") + "</a> " : "") +
        (left.orders ? '<a href="#orders" data-ai-exempt="route-nav">挂单 ' + left.orders + "</a>" : "") + "，不清零到点不会做" };
    }
    if (r && r.state === "没跑") return { warn: true, html: "没做：" + esc(r.note) };
    if (r && r.state === "已结束") return { warn: !!r.kept && /请核对|没留住|反了方向/.test(r.note), html: "已收工" + (r.note ? "：" + esc(r.note) : "") };
    if (r && r.state === "运行") {
      if (!on) return { warn: true, html: "程序停了，正在自动重开，" + esc(r.left || "止损还在盈透") + (paper().error ? "。" + esc(paper().error) : "") };
      return { warn: !!(r.why || r.doing || r.note), html: esc([r.doing || "进行中", r.why, r.note].filter(Boolean).join("：")) };
    }
    if (p.state === "已结束") return { warn: true, html: "没做：到点时程序没在跑" };
    if (!paper().ready) return { warn: true, html: "现在连的账户不能下单，到点不会做" };
    if (!p.sure) return { warn: true, html: "没确认过，到点不会做。" + (p.state === "待开" ? "点「修改」再提交一次" : "") };
    if (!on) {
      if (p.state !== "待开" && ctx.now() >= p.start_ts + 75) return { warn: true, html: "没做：到点时程序没在跑" + (paper().error ? "。" + esc(paper().error) : "") };
      return paper().error ? { warn: true, html: esc(paper().error) + "，在重试" } : { html: p.state === "待开" ? "到点自动开始" : "正在开始" };
    }
    if (!paper().connected) return { warn: true, html: "没连上盈透，程序在重试" };
    if (r && r.state === "待开" && r.doing) return { html: esc(r.doing) + "…" };
    if (p.state === "待开") return { html: "到点自动开始" + (r && r.why ? "。" + esc(r.why) : "") };
    return ctx.now() < p.start_ts + 75 ? { html: "正在开始" } : { warn: true, html: "没做：开始时没接上" };
  }
  function buttons(p) {
    var U = root.DeskUI, id = esc(p.plan_id);
    if (p.state === "已结束") return "";
    var on = active(p) && !p.run.kept, closing = on && /^(平仓中|撤单中|核对中)/.test(p.run.doing), off = on ? "" : " disabled", early = starting(p), late = ctx.now() >= p.end_ts - 30, wait = p.run && p.run.kept ? "正在留仓" : "开始后能用";  // 没开始也摆出来，灰的
    return (closing ? "" : U.button({ label: on && p.run.held ? "恢复" : "停止", cls: on && p.run.held ? "" : "is-danger", attr: 'data-atr-hold="' + id + '"' + (early ? "" : off) + ATTR, tip: early ? "还没下单，这条直接取消" : !on ? wait : p.run.held ? "重新挂进场单" : "不再挂新单，手里的照常等止盈止损" })) +
      (closing ? "" : U.button({ label: "修改", attr: 'data-atr-edit="' + id + '"' + (late ? " disabled" : off) + ATTR, tip: late ? "到截止时间了，不能再改" : on ? "改价位、股数、截止，在盈透原来的单上改" : wait })) +
      U.button({ label: "留仓", attr: 'data-atr-keep="' + id + '"' + (late || closing || !paper().connected ? " disabled" : off) + ATTR, tip: late ? "到截止时间了，来不及留仓" : on ? "撤掉全部挂单，止损也撤，手里的留着" : wait }) +
      U.button({ label: "平仓", primary: true, attr: 'data-atr-flat="' + id + '"' + off + ATTR, tip: on ? "停止，撤掉全部挂单，手里的全部平掉" : wait });
  }
  /* 投入：同时最多占用了多少钱。平掉再买的不重复算；期货只押保证金，不算 */
  function spent(p) {
    var all = ((p.run && p.run.trades) || []).concat((p.run && p.run.lots) || []);
    if (p.symbol === "MNQ" || !all.length) return 0;
    return Math.max.apply(null, all.map(function (x) {
      return all.reduce(function (sum, y) { return y.open_ts <= x.open_ts && !(y.close_ts <= x.open_ts) ? sum + y.qty * y.open : sum; }, 0);
    }));
  }
  /* 赚亏 ÷ 投入，百分比；还没成交过就是 null */
  function back(p) { var paid = spent(p); return paid ? net(p) / paid * 100 : null; }
  /* 做了几次：一进一出平掉算一次，和「已平」那一栏的编号对得上；还没开始就是 null */
  function times(p) { var got = p.result || p.run; return p.state === "待开" || !got ? null : (got.trades || []).length; }
  function figures(p) {
    var r = p.run, s = status(p);
    var dl = !r || !r.count && !r.pos ? "" : '<dl><dt data-tip="一进一出平掉算一次">次数</dt><dd>' + times(p) + '</dd></dl><dl><dt data-tip="已经平掉的赚亏，减去到现在付的手续费">已平</dt><dd class="' + root.DeskUI.pnlCls(r.realized) + '">' + ctx.signed(r.realized) + "</dd>" +
      (r.kept ? (r.pos ? '<dt>浮动</dt><dd class="' + (r.unpriced ? "" : root.DeskUI.pnlCls(r.floating)) + '">' + (r.unpriced ? "待核对" : ctx.signed(r.floating)) + "</dd>" : "") : r.pos ? '<dt>浮动</dt><dd class="' + root.DeskUI.pnlCls(r.floating) + '">' + ctx.signed(r.floating) + '</dd></dl><dl><dt data-tip="现在这些打到止损再赚亏多少">止损时</dt><dd class="' + root.DeskUI.pnlCls(r.at_stop) + '">' + ctx.signed(r.at_stop) + "</dd>" : "") + "</dl>";
    var paid = spent(p);
    if (paid) dl += '<dl><dt data-tip="同时最多占用了多少钱，平掉再买的不重复算">投入</dt><dd>' + count(Math.round(paid)) + '</dd></dl>';
    return dl + '<div class="' + (s.warn ? "dui-warn-text" : "dui-muted") + '" aria-live="polite">' + s.html + "</div>";
  }
  /* 价位图：开始后画盈透那边真的挂单；程序停了就画它最后一次报来的 */
  function levels(p) {
    var TAG = { stop: "止损", take: "止盈", close: "平仓" };
    if (!p.run || p.run.state !== "运行") return null;
    if (p.run.kept && !p.run.orders.length) return [];
    if (!p.run.orders.length) return root.AutoTradeMath.levels(p).map(function (l) { return { p: l.p, kind: l.kind, qty: 0, tag: "没挂" }; });
    var drawn = {}, stops = [];
    p.run.orders.forEach(function (o) { if (o.kind === "stop") drawn[o.price] = true; });
    p.run.orders.forEach(function (o) {  // 没成交的进场单，止损线也先画上
      if (o.stop && !drawn[o.stop]) { drawn[o.stop] = true; stops.push({ p: o.stop, kind: "stop", qty: 0, tag: "止损" }); }
    });
    var rows = [];  // 同价同方向的合成一个标签，写总数
    p.run.orders.forEach(function (o) {
      var kind = o.kind === "stop" ? "stop" : o.side > 0 ? "buy" : "sell", side = o.side > 0 ? "买" : "卖", name = TAG[o.kind] || side;
      var same = rows.filter(function (r) { return r.p === o.price && r.kind === kind; })[0];
      if (!same) rows.push(same = { p: o.price, kind: kind, qty: 0, name: name });
      same.qty += o.qty;
      if (same.name !== name) same.name = side;
      same.tag = same.name + " " + count(same.qty);
    });
    return stops.concat(rows).sort(function (a, b) { return (b.kind === "stop") - (a.kind === "stop"); });
  }
  /* 待开和在跑的计划用程序自己收到的行情，MNQ 也有 */
  function quote(p) { return p.live && p.run && paper().running && p.state !== "已结束" && p.run.last ? p.run : null; }
  var WHY = { entry: "", take: "止盈", stop: "止损", close: "平仓" };
  /* 挂单清单，价高的在上。进场单按买卖合成两块，已经成交的那些止盈止损一行一张。还没发的没有编号，按顺序排 */
  function orderList(p, orders) {
    var U = root.DeskUI, list = orders.slice().sort(function (a, b) { return b.price - a.price; }), size = function (n) { return count(n) + ctx.unit(p); };
    list.forEach(function (o, i) { o.tag = o.no ? "#" + o.no : p.state === "待开" ? String(i + 1) : ""; });
    var paired = function (o) { return o.kind === "entry" && o.stop > 0 && p.strategy === "1"; };
    if (p.strategy !== "1") return gridList(p, list, size);
    var sets = [-1, 1].map(function (side) { return list.filter(function (o) { return paired(o) && o.side === side; }); }).filter(function (g) { return g.length; }).map(function (g) {
      var stops = g.map(function (o) { return ctx.money(o.stop); }).filter(function (v, i, all) { return all.indexOf(v) === i; });
      return {
        buy: g[0].side > 0, qty: size(g.reduce(function (n, o) { return n + o.qty; }, 0)), foot: "止损 " + stops.join(" / ") + " · " + ctx.clock(p.end_ts, p.end_ts % 60 !== 0) + " 平仓",
        rows: g.map(function (o) { return { no: o.tag, price: ctx.money(o.price), qty: size(o.qty), take: ctx.money(p.low + p.high - o.price) }; })
      };
    });
    var rest = list.filter(function (o) { return !paired(o); });
    return (sets.length ? U.orderSets(sets) : "") + (rest.length ? U.orderRows(rest.map(function (o) {
      return { no: o.tag, buy: o.side > 0, what: { entry: "开仓", take: "止盈", stop: "止损", close: "平仓" }[o.kind], price: ctx.money(o.price), qty: o.qty, unit: ctx.unit(p), note: o.stop ? "止损 " + ctx.money(o.stop) : "" };
    })) : "");
  }
  /* 网格：手里已经成交的在最上面，只写挂着的止盈；再是中间几格，两头在下。两头同一对两边都挂着的并成一行 */
  function gridList(p, list, size) {
    var U = root.DeskUI, M = root.AutoTradeMath, lines = M.levels(p).filter(function (l) { return l.kind === "grid"; }).map(function (l) { return l.p; });
    var takes = list.filter(function (o) { return o.kind === "take"; }), stops = list.filter(function (o) { return o.kind === "stop" || o.kind === "close"; }), rows = [];
    list.forEach(function (o) {
      if (stops.indexOf(o) >= 0 || takes.indexOf(o) >= 0) return;
      var other = M.mate(p, o.price, o.side), low = Math.min(o.price, other), high = Math.max(o.price, other);
      var twin = rows.filter(function (r) { return !r.both && r.low === low && r.high === high && r.n === o.qty && r.buy !== o.side > 0; })[0];
      if (twin) return Object.assign(twin, { both: true, buy: true, from: ctx.money(low), to: ctx.money(high), no: twin.no + "/" + String(o.tag).replace("#", "") });
      rows.push({ no: o.tag, buy: o.side > 0, from: ctx.money(o.price), to: ctx.money(other), qty: size(o.qty), n: o.qty, low: low, high: high, group: lines.indexOf(o.price) >= 0 ? 1 : 2 });
    });
    var pairs = function (group) {
      var mine = rows.filter(function (r) { return r.group === group; }).sort(function (a, b) { return b.low - a.low; });
      return mine.length ? U.orderPairs(mine) : "";
    };
    return (takes.length ? U.orderRows(takes.map(function (o) {
      return { no: o.tag, buy: o.side > 0, what: "止盈", short: true, price: ctx.money(o.price), qty: o.qty, unit: ctx.unit(p) };
    })) : "") + pairs(1) + pairs(2) + (stops.length ? U.orderRows(stops.map(function (o) {
      return { no: o.tag, buy: o.side > 0, what: o.kind === "stop" ? "止损" : "平仓", price: ctx.money(o.price), qty: o.qty, unit: ctx.unit(p) };
    })) : "") + '<div class="dui-muted">止损 买 ' + ctx.money(p.stop_low) + " · 卖 " + ctx.money(p.stop_high) + " · " + ctx.clock(p.end_ts, p.end_ts % 60 !== 0) + " 平仓</div>";
  }
  /* 右边三块：现在挂着什么、手里拿着什么、做完的每一笔 */
  /* 手里的：多、空各一块，总数在上，一笔一行。现价左边已经有了，这里不写 */
  function holding(lots, last, unit) {
    return root.DeskUI.lotSets([1, -1].map(function (side) {
      var mine = lots.filter(function (l) { return l.side === side; }), sum = function (f) { return mine.reduce(function (a, l) { return a + f(l); }, 0); };
      var qty = sum(function (l) { return l.qty; }), avg = sum(function (l) { return l.qty * l.open; }) / qty;
      var gain = function (open) { return last ? side * (last / open - 1) * 100 : null; };
      return { long: side > 0, qty: count(qty) + unit, avg: ctx.money(avg), net: last === null ? null : sum(function (l) { return l.net; }), pct: gain(avg), rows: mine.map(function (l) {
        return { price: ctx.money(l.open), qty: count(l.qty) + unit, net: last === null ? null : l.net, pct: gain(l.open), at: ctx.clock(l.open_ts, true) };
      }) };
    }).filter(function (g) { return g.rows.length; }));
  }
  function trades(p) {
    var U = root.DeskUI, r = p.run || {}, unit = p.symbol === "MNQ" ? "手" : "股";
    var part = function (name, n, body, none) { return "<div><b>" + name + (n ? ' <span class="dui-muted">' + n + "</span>" : "") + "</b>" + (n ? body() : '<div class="dui-muted">' + none + "</div>") + "</div>"; };
    var orders = r.orders || [], lots = (r.lots || []).slice().reverse(), done = r.trades || [];
    var rows = function () { return orderList(p, orders); };
    if (p.state === "待开") {  // 还没发，先列出到点要挂的
      orders = root.AutoTradeMath.levels(p).filter(function (l) { return l.kind === "buy" || l.kind === "sell" || l.side; }).map(function (l) {
        var side = l.side || (l.kind === "buy" ? 1 : -1);
        return { side: side, kind: "entry", price: l.p, qty: l.qty, stop: side > 0 ? p.stop_low : p.stop_high };
      });
      return part("预挂", orders.length, rows, "没有");
    }
    return part("挂单", orders.length, rows, "没有") + (lots.length ? "<div><b>持仓</b>" + holding(lots, r.unpriced ? null : r.last, unit) + "</div>" : part("持仓", 0, null, "没有")) + part("已平", done.length, function () {
      return U.tradePairs(done.map(function (t, i) {
        return { no: "RT" + (i + 1), side: t.side, qty: t.qty, unit: unit, net: t.net, note: WHY[t.why] || (t.grid ? "网格" : ""), open: ctx.money(t.open), openAt: ctx.clock(t.open_ts, true), close: ctx.money(t.close), closeAt: ctx.clock(t.close_ts, true), attr: pickAttr(i) };
      }).reverse());
    }, "没有");
  }

  /* 「已平」里的第几笔，和图上连线的 link 同一个数 */
  function pickAttr(i) { return 'data-at-trade="' + i + '" data-ai-exempt="pure-visual"'; }
  function put(id, html) { var el = $(id); if (el && el._html !== html) el.innerHTML = el._html = html; }
  function tick(p) {
    if (!p || !p.live) return;
    put("at-run", figures(p));
    put("at-run-btns", buttons(p));
    put("at-trades", trades(p));
  }

  /* 程序提前收工的，截止时间没到也算结束；过了截止还没平完的，不算结束 */
  function settle(p) {
    if (p.state === "已结束" && p.live && p.run && p.run.state === "运行") p.state = "进行中";
    if (p.state === "进行中" && p.run && (p.run.state === "已结束" || p.run.state === "没跑")) p.state = "已结束";
    return p;
  }
  /* 有真下单的计划在跑时，两秒取一次 */
  function poll() {
    if (busy || !ctx || !ctx.data()) return;
    busy = true;
    root.DeskCore.apiJson("/api/auto-trade/paper").then(function (res) {
      busy = false;
      if (!res.ok || !ctx.data()) return;
      function shape() { return JSON.stringify([paper().running, paper().ready, ctx.plans().map(function (p) { return p.state; })]); }
      var was = shape();
      ctx.data().paper = res.paper;
      ctx.plans().forEach(function (p) { if (p.live) p.run = res.runs[p.plan_id] || null; reprice(p, ctx.fresh(p.symbol)); settle(p); });
      if (!asking && ctx.plans().some(function (p) { return p.state === "待开" && active(p); })) ctx.reload();  // 刚开始：把「修改」「删除」收起来
      ctx.redraw(was !== shape());
      var now = asking && planOf(asking.id);
      if (now && now.run && $("ate-diff")) paintEdit();
      if (now && now.run && $("atr-quote")) $("atr-quote").querySelectorAll("button").forEach(function (b, i) {  // 只换字不换按钮，免得正点着就没了
        var v = i ? now.run.ask : now.run.bid;
        b.textContent = (i ? "卖一 " : "买一 ") + (v > 0 ? ctx.money(v) : "--");
        b.setAttribute("data-atr-fill", v > 0 ? v : "");
        b.disabled = !(v > 0);
      });
      if (now && now.run && $("atr-card")) $("atr-card").innerHTML = card(now, asking.note);  // 开着的时候价格和持仓跟着动
    });
  }

  /* ---------- 弹框 ---------- */
  function close() { if (asking) asking.close(); asking = null; }
  /* 停止、恢复、平仓共用组件库的确认框，和提交、删除一个样子 */
  function ask(id, name, action, note, warn) {
    var p = planOf(id), price = action === "flat" && p.run.pos;
    close();
    asking = { id: id, note: note, action: action };
    asking.close = root.DeskUI.confirm({
      title: name + " AT" + p.num, tag: [ctx.kindName(p), true], okLabel: "确认" + name, warn: warn, bodyHtml: '<div id="atr-card">' + card(p, note) + "</div>" + (price ? priceRow(p.run) : ""),
      check: function () { return price && limit() !== 0 && !(limit() > 0) ? "限价要填一个大于 0 的数" : ""; },
      onOk: function () {
        var body = { plan_id: id, action: action, price: price ? asking.limit : 0 };
        asking = null;
        post("act", body).then(function (res) {
          ctx.toast(res.ok ? { hold: "已停止", resume: "已恢复", keep: "正在留仓" }[action] || "正在平仓" : res.error || res.message || "没办成", res.ok ? "info" : "error");
          if (res.ok && action === "hold") ctx.reload().then(function () { if (!planOf(id) && root.location.hash.indexOf(id) > 0) root.location.hash = "#auto-trade"; });  // 还没接手的那条直接撤掉，回列表
          poll();
        });
      }
    });
    $("dui-confirm").addEventListener("click", onClick);
  }
  /* 平仓按什么价：市价或限价。买一、卖一一直摆着，点哪个就按哪个价填进限价 */
  function priceRow(r) {
    var U = root.DeskUI;
    return '<div class="dui-close-price num"><div class="dui-seg">' +
        ["市价", "限价"].map(function (name, i) { return '<button type="button" data-atr-by="' + i + '" class="' + (i ? "" : "is-on") + '" data-ai-exempt="pure-visual">' + name + "</button>"; }).join("") + "</div>" +
      U.input({ id: "atr-price", cls: "is-short", dataAttr: 'inputmode="decimal" autocomplete="off" aria-label="限价" placeholder="限价" disabled' }) +
      '</div><div class="dui-close-price num" id="atr-quote">' + quotes(r) + "</div>";
  }
  function quotes(r) {
    return [["买一", r.bid, "按这个价卖，正常马上成交"], ["卖一", r.ask, "挂在这个价等人来买，可能不成交"]].map(function (x, i) {
      var tip = r.pos > 0 ? x[2] : ["挂在这个价等人来卖，可能不成交", "按这个价买，正常马上成交"][i];
      return root.DeskUI.button({ label: x[0] + " " + (x[1] > 0 ? ctx.money(x[1]) : "--"), cls: i ? "is-ask" : "is-bid", tip: tip, attr: 'data-atr-fill="' + (x[1] > 0 ? x[1] : "") + '" data-ai-exempt="pure-visual"' + (x[1] > 0 ? "" : " disabled") });
    }).join("");
  }
  function by(isLimit, price) {
    document.querySelectorAll("[data-atr-by]").forEach(function (b) { b.classList.toggle("is-on", (b.getAttribute("data-atr-by") === "1") === isLimit); });
    $("atr-price").disabled = !isLimit;
    $("atr-price").value = isLimit ? price || $("atr-price").value : "";
    if (isLimit) $("atr-price").focus();
  }
  /* 0 是市价；选了限价没填好就是 NaN */
  function limit() {
    var el = $("atr-price");
    asking.limit = !el || el.disabled ? 0 : Number(el.value.trim() || NaN);
    return asking.limit;
  }
  function card(p, note) {
    if (!active(p)) return ctx.planCard(p, "<span>" + note + "</span>");
    var r = p.run, flat = asking.action === "flat", kept = asking.action === "keep", gone = r.orders.filter(function (o) { return flat || kept || o.kind === "entry"; });
    if (flat && r.pos) note = "平掉 <b>" + (r.pos > 0 ? "卖出 " : "买回 ") + count(r.pos) + " " + ctx.unit(p) + "</b>";
    if (kept && r.pos) note = "挂单全撤，止损也撤，<b>" + count(r.pos) + " " + ctx.unit(p) + "留着</b>";
    return root.DeskUI.heroCard({
      badge: r.pos ? (r.pos > 0 ? "多 " : "空 ") + count(r.pos) : "没有持仓", symbol: p.symbol, amount: r.last ? ctx.money(r.last) : "--", note: "现价",
      subHtml: r.pos ? "均价 " + ctx.money(r.avg) : "挂单 " + r.orders.length,
      footHtml: "<span>" + note + "</span>" + (r.pos ? '<span>浮动 <b class="' + root.DeskUI.pnlCls(r.floating) + '">' + ctx.signed(r.floating) + "</b></span>" : "")
    }) + (kept ? '<div class="dui-sub dui-muted">以撤完为准，撤完前到点单、止损先成交，照样平</div>' : "") + (asking.action === "resume" ? "" : '<div class="dui-sub"><b>撤单 <span class="dui-muted">' + gone.length + "</span></b>" + (gone.length ? orderList(p, gone) : "") + "</div>");
  }
  /* ---------- 盘中修改 ----------
     能改价位、止损、截止、股数；标的、策略、开始不能改；带网格的只能改截止。容差和止损默认跟着高低点按原来的比例走，自己填过止损就用填的 */
  function askEdit(id) {
    var p = planOf(id), U = root.DeskUI, M = ctx.money;
    close();
    asking = { id: id, edit: true, own: {} };
    var box = function (name, value) { return U.input({ id: "ate-" + name, value: value, dataAttr: 'inputmode="decimal" autocomplete="off" data-atr-field="' + name + '"' + (p.strategy === "1" ? "" : ' disabled data-tip="带网格的盘中只能改截止"') }); };
    var row = function (a, av, b, bv) { return '<label for="ate-' + a[0] + '">' + a[1] + "</label>" + box(a[0], av) + '<div class="dui-side"><label for="ate-' + b[0] + '">' + b[1] + "</label>" + box(b[0], bv) + "</div>"; };
    var end = U.timeBox({ id: "ate-end", value: until(p.end_ts), attr: 'maxlength="8" data-atr-field="end"',
      range: function () { return [Math.max(ctx.now(), p.start_ts), p.start_ts + 86400, (ending(p) || {}).end]; },
      onPick: function (ts) { $("ate-end").value = U.hm(ts); paintEdit("end"); } });
    asking.close = U.confirm({
      title: "修改 AT" + p.num, tag: [ctx.kindName(p), true], okLabel: "确认修改", cls: "dui-lg is-fit",
      bodyHtml: '<div class="dui-plan"><div class="dui-rows"><label for="ate-symbol">标的</label>' + U.input({ id: "ate-symbol", cls: "is-code", value: p.symbol, dataAttr: "disabled" }) + '<div class="dui-side num" id="ate-top"></div>' +
        row(["high", "最高"], M(p.high), ["low", "最低"], M(p.low)) + row(["stop_high", "上止损"], M(p.stop_high), ["stop_low", "下止损"], M(p.stop_low)) +
        '<label for="ate-end">截止</label>' + end + '<div class="dui-side"><span class="dui-next-day" id="ate-next"></span><span class="dui-muted">原来 ' + until(p.end_ts) + (nextDay(p, p.end_ts) ? '<span class="dui-next-day">+1</span>' : "") + "</span></div>" +
        '<label for="ate-shares">' + (p.symbol === "MNQ" ? "数量" : "股数") + "</label>" + box("shares", p.shares) + '<div class="is-full" id="ate-diff"></div><div class="is-full dui-muted" id="ate-check" aria-live="polite"></div></div><div class="dui-plan-chart" id="ate-pic"></div></div>',
      check: function () { var got = edited(planOf(id)); asking.plan = got.plan; return got.error; },  // 弹框关了就读不到框了，先存下
      onOk: function () {
        var got = asking.plan, body = { plan_id: id, action: "edit", low: got.low, high: got.high, dev: got.dev, stop_low: got.stop_low, stop_high: got.stop_high, end: got.end_ts, shares: got.shares };
        asking = null;
        post("act", body).then(function (res) {
          ctx.toast(res.ok ? "已修改" : res.error || res.message || "没办成", res.ok ? "info" : "error");
          ctx.reload();
          poll();
        });
      }
    });
    $("dui-confirm").addEventListener("input", function (ev) {
      var name = ev.target.getAttribute("data-atr-field");
      if (/^stop/.test(name)) asking.own[name] = !!ev.target.value.trim();
      paintEdit(name);
    });
    $("dui-confirm").addEventListener("change", function (ev) {
      if (ev.target.id === "ate-end") ev.target.value = U.parseTime(ev.target.value) || ev.target.value;  // 0417 写成 04:17；填错的留着，下面说错在哪
      if (["ate-shares", "ate-high", "ate-low"].indexOf(ev.target.id) >= 0) checkEditMargin(planOf(id));
    });
    paintEdit();
    checkEditMargin(p);
  }
  /* 盘中修改仅异步提示保证金与权限，不锁确认按钮 */
  function checkEditMargin(p) {
    if (!p || !asking || !asking.edit) return;
    var box = $("ate-check"), got = edited(p), cur = asking, turn = cur.checkTurn = (cur.checkTurn || 0) + 1;
    if (!box || !got || !got.plan) return;
    root.DeskCore.apiJson("/api/auto-trade/check", { method: "POST", json: { symbol: p.symbol, shares: got.plan.shares, low: got.plan.low, high: got.plan.high } })
      .catch(function () { return {}; })
      .then(function (res) {
        if (asking !== cur || cur.checkTurn !== turn || !$("ate-check") || !res || !res.ok) return;
        var lines = (res.state === "ok" ? [] : [res.text || ""]).concat(res.notes || []).filter(Boolean);
        $("ate-check").className = lines.length ? "is-full dui-warn-text" : "is-full dui-muted";
        $("ate-check").innerHTML = lines.map(esc).join("<br>");
      });
  }
  function until(ts) { return ctx.clock(ts, ts % 60 !== 0); }
  function nextDay(p, ts) { return new Date(ts * 1000).toDateString() !== new Date(p.start_ts * 1000).toDateString(); }
  /* 框里的截止：{ end, stop（碰上停盘才有）}，没填对是 null */
  function ending(p) {
    var text = $("ate-end").value.trim(), t = root.DeskUI.parseTime(text).split(":"), d = new Date(p.start_ts * 1000);
    if (text === until(p.end_ts)) return { end: p.end_ts };
    if (!t[1]) return null;
    d.setHours(+t[0], +t[1], 0, 0);
    var end = d.getTime() / 1000;
    return root.AutoTradeMath.cut(ctx.data(), p.symbol, p.start_ts, end <= p.start_ts ? end + 86400 : end, p.end_ts);
  }
  /* 框里现在填的，和能不能改 */
  function edited(p) {
    var num = function (name) { return Number($("ate-" + name).value.replace(/,/g, "").trim() || NaN); }, r = p.run;
    var free = p.strategy === "1", n = Object.assign({}, p, free ? { high: num("high"), low: num("low"), shares: num("shares") } : {}), scale = (n.high - n.low) / (p.high - p.low), M = root.AutoTradeMath;
    var no = function (error) { return { plan: n, error: error }; };
    if (!(n.low > 0 && n.high > n.low)) return no("最高要大于最低");
    if (n.high !== p.high || n.low !== p.low) {  // 高低点没动，容差和止损就原样，免得取整出假改动
      n.dev = Math.round(p.dev * scale * 100) / 100;
      n.stop_high = M.round(p.symbol, n.high + (p.stop_high - p.high) * scale);
      n.stop_low = M.round(p.symbol, n.low - (p.low - p.stop_low) * scale);
    }
    ["stop_high", "stop_low"].forEach(function (k) { if (asking.own[k]) n[k] = num(k); });
    if (!(n.stop_high > n.high && n.stop_low < n.low)) return no("止损要在最高最低外面");
    if (r.pos > 0 && r.last <= n.stop_low || r.pos < 0 && r.last >= n.stop_high) return no("现价已经过了这个止损");
    var hit = ending(p);
    if (!hit) return no("截止时间没填对");
    n.end_ts = hit.end;
    n.stop = hit.stop;
    if (n.end_ts < ctx.now() + 60) return no("截止要晚于现在");
    if (!(n.shares > 0) || n.shares % 3) return no("股数要是 3 的倍数");
    n.rows = changes(p, n);
    return n.rows.length ? { plan: n, error: "" } : no(n.stop ? "停盘 " + ctx.clock(n.stop) + "，最晚就是 " + ctx.clock(n.end_ts, n.end_ts % 60 !== 0) : "还没改");
  }
  /* 盈透那边会动哪些单，改前改后 */
  function changes(p, n) {
    var M = root.AutoTradeMath, was = M.levels(p), will = M.levels(n), out = [], unit = ctx.unit(p), sides = {}, last = p.run.last;
    var near = function (kind, price) { var best = -1; was.forEach(function (l, i) { if (l.kind === kind && (best < 0 || Math.abs(l.p - price) < Math.abs(was[best].p - price))) best = i; }); return best; };
    var add = function (row) { if (row.from !== row.to) out.push(row); };
    (p.strategy === "1" ? p.run.orders : []).slice().sort(function (a, b) { return b.price - a.price; }).forEach(function (o) {
      var i = near(o.side > 0 ? "buy" : "sell", o.price), buy = o.side > 0;
      if (o.kind === "stop") { sides[buy ? -1 : 1] = true; return; }
      if (o.kind !== "entry" && o.kind !== "take" || i < 0) return;
      var qty = o.kind === "entry" && will[i].qty !== o.qty, text = function (px, q) { return ctx.money(px) + (qty ? " × " + count(q) + unit : ""); };
      if (o.kind === "entry") sides[o.side] = true;
      var past = last && will[i].p !== o.price && (buy ? will[i].p >= last : will[i].p <= last);
      add({ no: "#" + o.no, name: o.kind === "take" ? "止盈" : buy ? "买入" : "卖出", buy: buy, from: text(o.price, o.qty), to: text(will[i].p, will[i].qty), note: !past ? "" : o.kind === "entry" ? "先不挂，等价格回来" : "会马上成交" });
    });
    if (sides[-1]) add({ name: "上止损", from: ctx.money(p.stop_high), to: ctx.money(n.stop_high) });
    if (sides[1]) add({ name: "下止损", from: ctx.money(p.stop_low), to: ctx.money(n.stop_low) });
    add({ name: "到点平仓", from: ctx.clock(p.end_ts, p.end_ts % 60 !== 0), to: ctx.clock(n.end_ts, n.end_ts % 60 !== 0), note: n.stop ? "停盘 " + ctx.clock(n.stop) : "" });
    return out;
  }
  /* 改高低点时，没自己填过的止损跟着变 */
  function paintEdit(name) {
    var p = planOf(asking.id), r = p.run, U = root.DeskUI, got = edited(p), n = got.plan, end = ending(p);
    if (name === "high" || name === "low") ["stop_high", "stop_low"].forEach(function (k) { if (!asking.own[k] && n[k] > 0) $("ate-" + k).value = ctx.money(n[k]); });
    put("ate-top", "<span><b>" + (r.last ? ctx.money(r.last) : "--") + "</b></span><span>持仓 <b>" + (r.pos < 0 ? "−" : "") + count(r.pos) + "</b></span><span>均价 <b>" + (r.pos ? ctx.money(r.avg) : "--") + "</b></span>");
    put("ate-next", end && nextDay(p, end.end) ? "+1" : "");
    var drawn = n.low > 0 && n.high > n.low && n.stop_low > 0 && n.stop_high > 0;
    put("ate-pic", drawn ? U.priceLevels({ id: "ate-form", width: 420, height: 392, levels: root.AutoTradeMath.levels(Object.assign({}, n, { shares: n.shares || 0 })), points: ctx.pointsOf(p.symbol), times: ctx.timesOf({ symbol: p.symbol }), last: r.last || null, label: "价位图" }) :
      '<svg class="dui-levels" viewBox="0 0 420 392" aria-hidden="true"></svg>');  // 没图也留着位置，弹框不跳
    var o = got.error ? null : root.AutoTradeMath.outcome(n);
    put("ate-diff", got.error ? '<div class="dui-muted">' + got.error + "</div>" : '<b>改单 <span class="dui-muted">' + n.rows.length + "</span></b>" + U.changeRows(n.rows) +
      '<div class="dui-sum"><span>赚约 <b class="dui-up">' + ctx.signed(o.win) + '</b></span><span>亏约 <b class="dui-down">' + ctx.signed(-Math.max(o.down, o.up)) + "</b></span></div>");
  }
  function askHold(id) {
    var p = planOf(id), r = p.run;
    if (starting(p)) return ask(id, "停止", "hold", "还没下单，这条直接取消", true);
    if (r.held) ask(id, "恢复", "resume", "重新挂开仓单", false);
    else ask(id, "停止", "hold", r.pos ? "不再开仓，手里的等止盈止损" : "没有持仓，撤完就结束", true);
  }
  function askFlat(id) { ask(id, "平仓", "flat", "没有持仓，撤完就结束", true); }
  function askKeep(id) { ask(id, "留仓", "keep", "没有持仓，撤完就结束", true); }
  function onClick(ev) {
    var hit = function (name) { var el = ev.target.closest("[data-atr-" + name + "]"); return el ? el.getAttribute("data-atr-" + name) : null; }, id;
    if ((id = hit("by"))) by(id === "1");
    else if ((id = hit("fill"))) by(true, id);
    else if ((id = hit("flat"))) askFlat(id);
    else if ((id = hit("keep"))) askKeep(id);
    else if ((id = hit("hold"))) askHold(id);
    else if ((id = hit("edit"))) askEdit(id);
    else return false;
    return true;
  }

  root.AutoTradeRun = { times: times, fills: fills, source: source, pickAttr: pickAttr, reprice: reprice, stopped: stopped, spent: spent, back: back,
    init: function (context) { ctx = context; }, net: net, tick: tick, levels: levels, quote: quote, onClick: onClick, poll: poll, close: close, settle: settle,
    wanted: function () { return !!ctx && !!ctx.data() && (paper().running || !!asking || ctx.plans().some(function (p) { return p.live && p.state !== "已结束" && p.start_ts - ctx.now() < 900; })); }
  };
})(typeof window !== "undefined" ? window : globalThis);
