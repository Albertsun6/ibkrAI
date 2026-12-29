/* 自动交易真下单的部分（模拟盘，或实盘）：启动和停止下单程序，监控页上的真实挂单、成交、持仓，以及「不开仓」「平仓」。
   发单由单独的程序做（ADR-0041；实盘 ADR-0042，逐条确认，用蓝色），这里只传话、只显示它报来的数。AI 和语音不能点这里的按钮。 */
(function (root) {
  "use strict";

  var ESC_ID = "auto-trade-run", HOLD = 30, ATTR = ' data-ai-exempt="destructive"';
  var ctx = null, busy = false, box = null;  // box：开着的弹框 { kind, id, token, until, timer }

  function $(id) { return document.getElementById(id); }
  function esc(v) { return root.DeskCore.esc(v); }
  function paper() { return (ctx && ctx.data() && ctx.data().paper) || {}; }
  function real() { return !!paper().real; }
  /* 下单程序在跑，而且管着这条。实盘只管确认过的 */
  function minding(p) { return paper().running && (!real() || (paper().minds || []).indexOf(p.plan_id) >= 0); }
  function planOf(id) { return ctx.plans().find(function (p) { return p.plan_id === id; }); }
  function count(n) { return Math.abs(n).toLocaleString("en-US"); }
  function active(p) { return !!p.run && p.run.state === "运行" && paper().running; }
  function post(url, body) { return root.DeskCore.apiJson("/api/auto-trade/paper/" + url, { method: "POST", json: body || {} }); }

  function net(p) { return p.run && p.run.state !== "没跑" && p.run.state !== "待开" ? p.run.realized + p.run.floating : null; }

  /* ---------- 状态和按钮 ---------- */
  /* 一句话说清现在什么情况。warn 的要让人看见 */
  function status(p) {
    var r = p.run, on = minding(p), left = p.left || {};
    if (p.state === "待开" && !active(p) && (left.pos || left.orders)) {
      return { warn: true, html: "待清零：" + (left.pos ? '<a href="#positions" data-ai-exempt="route-nav">持仓 ' + left.pos.toLocaleString("en-US") + "</a> " : "") +
        (left.orders ? '<a href="#orders" data-ai-exempt="route-nav">挂单 ' + left.orders + "</a>" : "") + "，不清零到点不会做" };
    }
    if (r && r.state === "没跑") return { warn: true, html: "没做：" + esc(r.note) };
    if (r && r.state === "已结束") return { html: "已收工" + (r.note ? "：" + esc(r.note) : "") };
    if (r && r.state === "运行") {
      if (!on) return { warn: true, html: esc(paper().error || "程序停了。止损还在盈透，点「启动」接着管") };
      return { warn: !!(r.why || r.doing || r.note), html: esc([r.doing || "进行中", r.why, r.note].filter(Boolean).join("：")) };
    }
    if (p.state === "已结束" || (real() && !on && p.state === "进行中")) return { warn: true, html: "没做：到点时没启动" };
    if (!on) return { warn: true, html: "没启动，到点不会挂单" + (paper().error ? "。" + esc(paper().error) : "") };
    if (!paper().connected) return { warn: true, html: "没连上盈透，程序在重试" };
    if (p.state === "待开") return { html: "已启动，到点自动挂单" + (r && r.why ? "。" + esc(r.why) : "") };
    return ctx.now() < p.start_ts + 75 ? { html: "正在开始" } : { warn: true, html: "没做：开始时没启动" };
  }
  function buttons(p) {
    var U = root.DeskUI, id = esc(p.plan_id);
    if (active(p)) {
      var closing = /^(平仓中|撤单中)/.test(p.run.doing);
      return (closing ? "" : U.button({ label: p.run.held ? "恢复开仓" : "不开仓", attr: 'data-atr-hold="' + id + '"' + ATTR, tip: p.run.held ? "" : "撤掉没成交的进场单，手里的照常等止盈止损" })) +
        U.button({ label: "平仓", primary: true, attr: 'data-atr-flat="' + id + '"' + ATTR });
    }
    var can = p.state !== "已结束" && paper().ready && !minding(p);
    if (can && real() && p.state !== "待开" && !(p.run && p.run.state === "运行")) can = false;  // 实盘过了开始时间就不能再启动，除非是接着管
    return can ? U.button({ label: real() ? "启动实盘" : "启动", primary: true, attr: 'data-atr-start="' + id + '"' + ATTR }) : "";
  }
  /* 列表页头上的开关 */
  function headButton() {
    if (!paper().ready) return "";
    var on = paper().running, name = real() ? "实盘" : "模拟盘";
    if (real() && !on) return "";  // 实盘在每条的监控页里单独启动
    return root.DeskUI.button({ label: on ? "停止" : "启动", attr: (on ? "data-atr-stop" : "data-atr-start") + '="1"' + ATTR,
      tip: on ? name + "下单程序正在跑" + (paper().connected ? "" : "，没连上盈透") : "启动模拟盘下单程序，到点自动挂单" });
  }
  function figures(p) {
    var r = p.run, s = status(p);
    var dl = !r || !r.count && !r.pos ? "" : "<dl><dt>持仓</dt><dd>" + (r.pos ? (r.pos > 0 ? "多 " : "空 ") + count(r.pos) : "0") + "</dd>" + (r.pos ? "<dt>均价</dt><dd>" + ctx.money(r.avg) + "</dd>" : "") + "</dl>" +
      '<dl><dt data-tip="已经平掉的赚亏，减去到现在付的手续费">已平</dt><dd class="' + root.DeskUI.pnlCls(r.realized) + '">' + ctx.signed(r.realized) + "</dd>" +
      (r.pos ? '<dt>浮动</dt><dd class="' + root.DeskUI.pnlCls(r.floating) + '">' + ctx.signed(r.floating) + '</dd></dl><dl><dt data-tip="现在这些打到止损再赚亏多少">止损时</dt><dd class="' + root.DeskUI.pnlCls(r.at_stop) + '">' + ctx.signed(r.at_stop) + "</dd>" : "") + "</dl>";
    return (dl ? '<div class="dui-figures">' + dl + "</div>" : "") + '<div class="' + (s.warn ? "dui-warn-text" : "dui-muted") + '" aria-live="polite">' + s.html + "</div>";
  }
  /* 价位图：开始后画盈透那边真的挂单；程序停了就画它最后一次报来的 */
  function levels(p) {
    var TAG = { stop: "止损", take: "止盈", close: "平仓" };
    if (!p.run || p.run.state !== "运行") return null;
    if (!p.run.orders.length) return root.AutoTradeMath.levels(p).map(function (l) { return { p: l.p, kind: l.kind, qty: 0, tag: "没挂" }; });
    return p.run.orders.map(function (o) {
      return { p: o.price, kind: o.kind === "stop" ? "stop" : o.side > 0 ? "buy" : "sell", qty: o.qty, tag: (TAG[o.kind] || (o.side > 0 ? "买" : "卖")) + " " + count(o.qty) };
    }).sort(function (a, b) { return (b.kind === "stop") - (a.kind === "stop"); });
  }
  /* 待开和在跑的计划用程序自己收到的行情，MNQ 也有 */
  function quote(p) { return p.live && p.run && paper().running && p.state !== "已结束" && p.run.last ? p.run : null; }
  var WHY = { entry: "", take: "止盈", stop: "止损", close: "平仓" };
  /* 右边三块：现在挂着什么、手里拿着什么、做完的每一笔 */
  function trades(p) {
    var U = root.DeskUI, r = p.run || {}, unit = p.symbol === "MNQ" ? "手" : "股";
    var part = function (name, n, body, none) { return "<div><b>" + name + (n ? ' <span class="dui-muted">' + n + "</span>" : "") + "</b>" + (n ? body() : '<div class="dui-muted">' + none + "</div>") + "</div>"; };
    var orders = (r.orders || []).slice().sort(function (a, b) { return b.price - a.price; }), lots = (r.lots || []).slice().reverse(), done = r.trades || [];
    var rows = function () {
      return U.orderRows(orders.map(function (o, i) {
        return { no: o.no ? "#" + o.no : p.state === "待开" ? i + 1 : "", buy: o.side > 0, what: { entry: "开仓", take: "止盈", stop: "止损", close: "平仓" }[o.kind], price: ctx.money(o.price), qty: o.qty, unit: unit, note: o.stop ? "止损 " + ctx.money(o.stop) : "" };
      }));
    };
    if (p.state === "待开") {  // 还没发，先列出到点要挂的
      orders = root.AutoTradeMath.levels(p).filter(function (l) { return l.kind === "buy" || l.kind === "sell"; }).map(function (l) {
        return { side: l.kind === "buy" ? 1 : -1, kind: "entry", price: l.p, qty: l.qty, stop: l.kind === "buy" ? p.stop_low : p.stop_high };
      }).sort(function (a, b) { return b.price - a.price; });
      return part("预挂", orders.length, rows, "没有");
    }
    return part("挂单", orders.length, rows, "没有") + part("持仓", lots.length, function () {
      return U.tradePairs(lots.map(function (l) {
        return { held: true, side: l.side, qty: l.qty, unit: unit, net: l.net, note: l.grid ? "网格" : "", open: ctx.money(l.open), openAt: ctx.clock(l.open_ts, true), close: r.last ? ctx.money(r.last) : "--", closeAt: "" };
      }));
    }, "没有") + part("已平", done.length, function () {
      return U.tradePairs(done.map(function (t, i) {
        return { no: "RT" + (i + 1), side: t.side, qty: t.qty, unit: unit, net: t.net, note: WHY[t.why] || (t.grid ? "网格" : ""), open: ctx.money(t.open), openAt: ctx.clock(t.open_ts, true), close: ctx.money(t.close), closeAt: ctx.clock(t.close_ts, true) };
      }).reverse());
    }, "没有");
  }

  function put(id, html) { var el = $(id); if (el && el._html !== html) el.innerHTML = el._html = html; }
  function tick(p) {
    if (!p || !p.live) return;
    put("at-run", figures(p));
    put("at-run-btns", buttons(p));
    put("at-trades", trades(p));
  }

  /* 程序提前收工的，截止时间没到也算结束 */
  function settle(p) {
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
      ctx.plans().forEach(function (p) { if (p.live) p.run = res.runs[p.plan_id] || null; settle(p); });
      if (!box && ctx.plans().some(function (p) { return p.state === "待开" && active(p); })) ctx.reload();  // 刚开始：把「修改」「删除」收起来
      ctx.redraw(was !== shape());
    });
  }

  /* ---------- 弹框 ---------- */
  function close(keep) {
    if (!box) return;
    var old = box;
    box = null;
    root.clearInterval(old.timer);
    $("at-run-modal").innerHTML = "";
    root.DeskCore.popEsc(ESC_ID);
    if (old.kind === "flat" && !keep) post("act", { plan_id: old.id, action: "unpause", token: old.token });
  }
  function show(kind, title, body, foot) {
    var U = root.DeskUI;
    close();
    if (!$("at-run-modal")) {
      var el = document.createElement("div");
      el.id = "at-run-modal";
      document.body.appendChild(el);
      el.addEventListener("click", function (ev) { onClick(ev); });
      el.addEventListener("input", function () { say(""); rest(); });
    }
    $("at-run-modal").innerHTML = U.modal({ title: title, cls: "dui-lg is-fit " + (real() ? "is-live" : "is-sim"), maskAttr: 'data-atr-close="1"', closeAttr: 'data-atr-close="1" data-ai-exempt="pure-visual"', bodyHtml: body + '<div class="dui-error-text" id="atr-err" aria-live="polite"></div>',
      footerHtml: '<span class="dui-muted" id="atr-left"></span><div class="dui-spacer"></div>' + U.button({ label: "取消", attr: 'data-atr-close="1" data-ai-exempt="pure-visual"' }) + foot });
    box = { kind: kind };
    root.DeskCore.pushEsc(ESC_ID, function () { close(); });
  }
  function say(text) { if ($("atr-err")) $("atr-err").textContent = text || ""; }
  function askStart() {
    show("start", "启动", '<div>到点会往盈透<b>模拟账户</b>自动发单，不再逐单确认。</div><div class="dui-muted">关掉网页也接着跑。电脑重启后要重新启动。</div>',
      root.DeskUI.button({ label: "启动", primary: true, attr: 'data-atr-go="start"' + ATTR }));
  }
  /* 实盘：把这条完整摆出来，写明是真钱。点了确认才启动，之后不逐单问。账号只存在这台电脑里，不显示 */
  function askReal(id) {
    var U = root.DeskUI, M = root.AutoTradeMath, p = planOf(id), o = M.outcome(p), unit = ctx.unit(p), all = M.levels(p);
    var side = function (kind) {
      return all.filter(function (l) { return l.kind === kind; }).sort(function (a, b) { return b.p - a.p; }).map(function (l) { return ctx.money(l.p) + " × " + count(l.qty); }).join("<br>");
    };
    var row = function (name, html, tip) { return "<span" + (tip ? ' data-tip="' + tip + '"' : "") + ">" + name + "</span><b>" + html + "</b>"; };
    show("real", "启动实盘", '<div class="dui-real">真钱</div>' + ctx.planCard(p) + '<div class="dui-rows is-pair num">' +
        row("买入", side("buy")) + row("卖出", side("sell"), "手里没有时就是卖空") + (side("grid") ? row("中间", side("grid")) : "") +
        row("最多占用", "$" + count(Math.round(M.worth(p))), p.symbol === "MNQ" ? "合约价值，不是保证金" : "全部成交、按最高价算") +
        row("跌破 " + ctx.money(p.stop_low), '亏约 <span class="dui-down">' + ctx.signed(-o.down) + "</span>") + row("涨破 " + ctx.money(p.stop_high), '亏约 <span class="dui-down">' + ctx.signed(-o.up) + "</span>") +
        row("两头都止损", '亏约 <span class="dui-down">' + ctx.signed(-o.down - o.up) + "</span>", "先打到一头，再打到另一头") +
        '<label for="atr-account" data-tip="只存在这台电脑里。登录的不是这个账户就不发单">实盘账号</label>' +
        U.input({ id: "atr-account", dataAttr: 'autocomplete="off" spellcheck="false" placeholder="' + (paper().account ? "已设，不改就留空" : "U 开头") + '"' }) + "</div>" +
      "<div>到点往你的盈透<b>实盘账户</b>自动买卖 " + count(p.shares) + " " + unit + "，之后不再逐单确认。价格跳空时会亏得更多。</div>",
      U.button({ label: "确认，用真钱启动", primary: true, attr: 'data-atr-go="real"' + ATTR }));
    Object.assign(box, { id: id, mark: p.mark });
  }
  function askHold(id) {
    var p = planOf(id), r = p.run, name = r.held ? "恢复开仓" : "不开仓";
    show("hold", name + " " + p.symbol, "<div>" + (r.held ? "重新挂进场单。" : r.pos ? "撤掉没成交的进场单，手里的 " + count(r.pos) + " 照常等止盈止损，平完就结束。" : "手里没有持仓，这条会直接结束，不能恢复。") + "</div>",
      root.DeskUI.button({ label: name, primary: true, attr: 'data-atr-go="' + (r.held ? "resume" : "hold") + '"' + ATTR }));
    box.id = id;
  }
  /* 平仓框：打开就先停开新仓，30 秒没动自动关掉并恢复 */
  function askFlat(id) {
    var U = root.DeskUI, p = planOf(id), r = p.run, pos = r.pos;
    show("flat", "平仓 " + p.symbol, (pos ? '<div class="dui-rows is-pair"><span>' + (pos > 0 ? "多 " : "空 ") + count(pos) + '</span><b id="atr-net"></b><label for="atr-price">限价</label>' +
        U.input({ id: "atr-price", cls: "is-short", dataAttr: 'inputmode="decimal" autocomplete="off"', value: ((pos > 0 ? r.ask : r.bid) || r.last || 0).toFixed(2) }) + "</div>" : "<div>没有持仓，会撤掉全部挂单，这条就结束。</div>"),
      pos ? U.button({ label: "限价平", attr: 'data-atr-go="limit"' + ATTR, tip: "没成交前止损还在" }) + U.button({ label: "市价平", primary: true, attr: 'data-atr-go="market"' + ATTR }) :
        U.button({ label: "撤单结束", primary: true, attr: 'data-atr-go="market"' + ATTR }));
    Object.assign(box, { id: id, token: "w" + Math.random().toString(36).slice(2, 10), paused: /^(平仓中|撤单中)/.test(r.doing) });
    rest();
    box.timer = root.setInterval(function () {
      var left = Math.ceil((box.until - Date.now()) / 1000), now = planOf(id);
      if (left <= 0) return close();
      $("atr-left").textContent = left <= 10 ? left + " 秒后关掉" + (box.paused ? "" : "，恢复开仓") : box.paused ? "" : "已暂停开仓";
      if ($("atr-net") && now && now.run) $("atr-net").innerHTML = '<span class="' + U.pnlCls(now.run.floating) + '">' + ctx.signed(now.run.floating) + "</span>";
    }, 250);
  }
  function rest() {
    if (!box || box.kind !== "flat") return;
    box.until = Date.now() + HOLD * 1000;
    if (box.paused || Date.now() - (box.asked || 0) < 3000) return;
    box.asked = Date.now();
    post("act", { plan_id: box.id, action: "pause", token: box.token }).then(function (res) { if (!res.ok) say(res.error || "没暂停成"); });
  }
  function go(kind) {
    var mine = box, price = kind === "limit" ? Number($("atr-price").value) : 0;
    if (kind === "limit" && !(price > 0)) return say("限价要填一个大于 0 的数");
    var hold = kind === "hold" || kind === "resume", call = kind === "start" ? post("start") : kind === "real" ? post("start", { plan_id: box.id, mark: box.mark, account: $("atr-account").value.trim() }) : hold ? post("act", { plan_id: box.id, action: kind }) : post("act", { plan_id: box.id, action: "flat", price: price, token: box.token });
    document.querySelectorAll("#at-run-modal [data-atr-go]").forEach(function (b) { b.disabled = true; });
    call.then(function (res) {
      if (box === mine) {
        if (res.ok) close(true);
        else {
          say(res.error || res.message || "没办成");
          document.querySelectorAll("#at-run-modal [data-atr-go]").forEach(function (b) { b.disabled = false; });
        }
      } else if (!res.ok) ctx.toast(res.error || "没办成", "error");
      if (res.ok) ctx.toast({ start: "已启动", real: "实盘已启动", hold: "不再开新仓", resume: "已恢复开仓" }[kind] || "正在平仓");
      poll();
    });
  }
  function send(url, body, done) {
    post(url, body).then(function (res) {
      ctx.toast(res.ok ? done : (res.error || res.message || "没办成"), res.ok ? "info" : "error");
      poll();
    });
  }

  function onClick(ev) {
    var hit = function (name) { var el = ev.target.closest("[data-atr-" + name + "]"); return el ? el.getAttribute("data-atr-" + name) : null; }, id;
    if (ev.target.hasAttribute("data-atr-close")) close();
    else if ((id = hit("go"))) {
      if (id === "real" && !ev.detail) ctx.toast("防误触：请用鼠标或触控点击确认", "warn"); else go(id);
    }
    else if ((id = hit("start"))) { if (real()) askReal(id); else askStart(); }
    else if (hit("stop")) send("stop", {}, "已停止");
    else if ((id = hit("flat"))) askFlat(id);
    else if ((id = hit("hold"))) askHold(id);
    else return false;
    return true;
  }

  root.AutoTradeRun = {
    init: function (context) { ctx = context; }, net: net, tick: tick, levels: levels, quote: quote, headButton: headButton, onClick: onClick, poll: poll, close: close, settle: settle,
    wanted: function () { return !!ctx && (paper().running || !!box); }
  };
})(typeof window !== "undefined" ? window : globalThis);
