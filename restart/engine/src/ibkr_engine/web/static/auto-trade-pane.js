/* 个股右栏的「自动交易」：只列这只股票的计划，点一行进监控页；新建用自动交易页同一个弹框。
   语音也走这里：填好弹框，存不存由用户点「保存」。 */
(function (root) {
  "use strict";

  var COLS = [{ k: "num", t: "编号", w: 88 }, { k: "state", t: "状态", w: 100 }, { k: "pos", t: "位置" }, { k: "net", t: "盈亏", w: 64, num: true }];
  var RANK = { "进行中": 0, "待开": 1, "已结束": 2 };
  var host = null, sym = "";

  function esc(v) { return root.DeskCore.esc(v); }
  function C() { return root.AutoTradePage.ctx; }
  /* 没显示出来就当没有，免得在后台取数 */
  function symbol() { return host && host.isConnected && host.offsetParent ? sym : ""; }

  /* 没结束的在前；待开的近的在前，已结束的新的在前 */
  function rows() {
    return C().plans().filter(function (p) { return p.symbol === sym; }).sort(function (a, b) {
      return RANK[a.state] - RANK[b.state] || b.live - a.live || (a.state === "已结束" ? b.start_ts - a.start_ts : a.start_ts - b.start_ts) || a.num - b.num;
    });
  }
  function cell(p, col) {
    var c = C(), run = p.state === "进行中";
    switch (col.k) {
      case "num": return "<b>AT" + p.num + "</b><small>" + esc(c.strategyName(p.strategy) + " " + c.kindName(p)) + "</small>";
      case "state": return '<span data-tip="' + c.day(p.start_ts) + " " + c.clock(p.start_ts) + " ~ " + (c.day(p.end_ts) !== c.day(p.start_ts) ? c.day(p.end_ts) + " " : "") + c.clock(p.end_ts) + '">' + esc(p.state) +
        "<small>" + (run ? "剩 " + c.span(p.end_ts - c.now()) : c.day(p.start_ts) + " " + c.clock(p.start_ts)) + "</small></span>";
      case "pos": return root.DeskUI.rangeBar(run ? c.lastOf(p.symbol) : null, p.low, p.high, true) + '<small class="is-ends"><span>' + c.money(p.low) + "</span><span>" + c.money(p.high) + "</span></small>";
      default: return c.netHtml(p);
    }
  }
  function paint() {
    if (!host) return;
    var U = root.DeskUI, c = C(), body;
    if (c.error()) body = U.errorBlock({ message: c.error(), retryAttr: 'data-at-retry="1" data-ai-exempt="pure-visual"' });
    else if (!c.data()) body = '<div class="dui-empty">加载中…</div>';
    else body = '<div class="insp-auto-bar">' + U.button({ label: "+ 新建", primary: true, attr: 'data-at-new="1" data-ai-action="auto_trade.prefill"' }) + "</div>" + U.miniTable({
      cols: COLS, rows: rows(), cell: cell, emptyText: "还没有",
      rowAttr: function (p) { return 'class="is-click ' + (p.live ? "is-live" : "is-sim") + '" tabindex="0" data-at-row="' + esc(p.plan_id) + '"'; }
    });
    if (host._html !== body) host.innerHTML = host._html = body;
  }
  /* 每秒只改剩余时间和位置 */
  function tick() {
    var list = rows();
    host.querySelectorAll("[data-at-row]").forEach(function (tr) {
      var p = list.find(function (x) { return x.plan_id === tr.getAttribute("data-at-row"); });
      if (!p || p.state !== "进行中") return;
      ["state", "pos"].forEach(function (k) {
        var td = tr.querySelector('[data-k="' + k + '"]'), html = cell(p, { k: k });
        if (td && td._html !== html) td.innerHTML = td._html = html;
      });
    });
  }
  function show(el, symbolNow) {
    if (el === host && symbolNow === sym) return;
    host = el;
    sym = symbolNow;
    if (!el._bound) {
      el._bound = true;
      el.addEventListener("click", function (ev) {
        var row = ev.target.closest("[data-at-row]");
        if (ev.target.closest("[data-at-new]")) C().create({ symbol: sym });
        else if (ev.target.closest("[data-at-retry]")) C().reload();
        else if (row) C().openFrom(row.getAttribute("data-at-row"));
      });
      el.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" && ev.target.hasAttribute("data-at-row")) C().openFrom(ev.target.getAttribute("data-at-row"));
      });
    }
    paint();
    C().reload();
  }
  function hide() { if (host) { host = null; sym = ""; C().rest(); } }

  /* ---------- 语音 ---------- */
  /* 几点几分按本机时间。没说哪天就取下一个还没到的；截止不晚于开始就是第二天 */
  function times(p, now) {
    var at = function (base, hm) { var d = new Date(base), t = hm.split(":"); d.setHours(Number(t[0]), Number(t[1]), 0, 0); return d.getTime() / 1000; };
    var base = new Date(now * 1000), add = { today: 0, tomorrow: 1, day_after: 2 }[p.day];
    if (add) base.setDate(base.getDate() + add);
    var start = at(base, p.start_time);
    if (start <= now) {
      if (p.day) return null;
      base.setDate(base.getDate() + 1);
      start = at(base, p.start_time);
    }
    var end = at(base, p.end_time);
    if (end <= start) { base.setDate(base.getDate() + 1); end = at(base, p.end_time); }
    return [start, end];
  }
  function prefill(p) {
    if (!p.high) {
      if (p.symbol !== "MNQ") return root.DeskInspector.openAuto(p.symbol);
      root.location.hash = "auto-trade";  // 期货没有个股页
      return { ok: true, symbol: p.symbol };
    }
    var t = times(p, C().now());
    if (!t) {
      root.DeskCore.toast("开始时间已过", "error");
      return { ok: false, error: "开始时间已过" };
    }
    C().create({ symbol: p.symbol, high: p.high, low: p.low, start_ts: t[0], end_ts: t[1], own: 1 });
    return { ok: true, symbol: p.symbol };
  }

  root.AutoTradePane = { show: show, hide: hide, paint: paint, tick: tick, symbol: symbol, prefill: prefill, times: times };
})(typeof window !== "undefined" ? window : globalThis);
