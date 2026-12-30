/* 个股右栏的「自动交易」：和「挂单」一样，这一格永远是新建表单，标的就是当前这只。
   建好的放在「总览」分页，进行中的另外一直挂在股价下面，列表里那一行也跟着闪；全部的在自动交易页。语音也走这里：填好表单再弹出确认框，存不存由用户点「确认提交」。 */
(function (root) {
  "use strict";

  var host = null, sym = "", shown = false, turn = 0, asked = 0;

  function esc(v) { return root.DeskCore.esc(v); }
  function C() { return root.AutoTradePage.ctx; }
  function owns() { return !!host && root.AutoTradeForm.dockedIn(host); }

  /* ---------- 上方：这只股票的自动交易，进行中整行一直闪，结束后变灰再留一小时 ---------- */
  var KEEP = 3600;
  function stateOf(p, now) { return now < p.start_ts ? "wait" : (now < p.end_ts || unclosed(p)) && p.state !== "已结束" ? "run" : "end"; }
  function unclosed(p) { return !!p.live && !!p.run && p.run.state === "运行"; }  // 过了截止还没平完
  function topHtml(symbol, runOnly) {
    var c = C(), now = c.now(), rank = { run: 0, wait: 1, end: 2 };
    if (!c.data()) return "";
    var rows = c.plans().filter(function (p) { return p.symbol === symbol && (p.end_ts + KEEP > now || unclosed(p)) && (!runOnly || stateOf(p, now) === "run"); }).sort(function (a, b) {
      return rank[stateOf(a, now)] - rank[stateOf(b, now)] || a.start_ts - b.start_ts || a.num - b.num;
    });
    return !rows.length ? "" : '<div class="ot-ord-sec"><div class="ot-ord-list">' + rows.map(function (p) {
      var st = stateOf(p, now), id = esc(p.plan_id), when = c.day(p.start_ts) + " " + c.clock(p.start_ts) + " ~ " + c.clock(p.end_ts);
      return '<div class="ot-ord-row is-auto is-' + st + '" tabindex="0" data-at-top="' + id + '" data-tip="' + esc("AT" + p.num + " · " + c.kindName(p) + " · " + c.strategyName(p.strategy) + " · " + when) + '"><div class="ot-ord-l"><span class="ot-ord-role">' + { wait: "待开", run: "进行中", end: "已结束" }[st] + '</span><div class="ot-ord-main num">' +
        '<div class="ot-ord-info"><b>' + c.money(p.low) + " ~ " + c.money(p.high) + "</b></div>" +
        '<div class="ot-ord-meta">' + (p.shares || 0).toLocaleString("en-US") + (p.symbol === "MNQ" ? "手" : "股") + (st === "wait" ? " · " + when : "") + "</div></div></div>" +
        '<div class="ot-ord-acts">' + (st === "run" ? '<span class="ot-ord-net num" data-at-top-net="' + id + '"></span><b class="ot-ord-left num" data-at-until="' + p.end_ts + '"></b>' : st === "end" ? '<span class="ot-ord-net num">' + c.netHtml(p) + "</span>" :
          '<button type="button" class="ot-ord-btn" data-at-top-edit="' + id + '" data-ai-exempt="destructive">改</button>' +
          '<button type="button" class="ot-ord-btn del" data-at-top-del="' + id + '" data-ai-exempt="destructive">撤</button>') + "</div></div>";
    }).join("") + "</div></div>";
  }
  /* run 是股价下面那条，只放进行中的；auto 是「总览」分页里的全部 */
  function paintTop() {
    var c = C(), now = c.now(), running = {};
    if (root.featureOn && !root.featureOn("grid")) return;
    document.querySelectorAll('[data-dh-slot="run"], [data-dh-slot="auto"]').forEach(function (slot) {
      var box = slot.closest(".detail"), html = topHtml((box && box.getAttribute("data-sym")) || "", slot.getAttribute("data-dh-slot") === "run");
      if (slot._html !== html) {
        slot.innerHTML = slot._html = html;
        root.DeskInspector.syncOwn(box);
      }
      slot.querySelectorAll("[data-at-until]").forEach(function (el) { el.textContent = c.span(el.getAttribute("data-at-until") - now); });  // 只改字，免得闪动从头来
    });
    live(c);
    c.plans().forEach(function (p) { if (stateOf(p, now) === "run") running[p.symbol] = true; });
    document.querySelectorAll("#vBooks tr[data-symbol], #vList tr[data-symbol], tr.is-auto-run").forEach(function (tr) {
      tr.classList.toggle("is-auto-run", !!running[tr.getAttribute("data-symbol")]);
    });
    // 还没读过，或在等刚结束那条的盈亏
    var waiting = !c.data() || c.plans().some(function (p) { return !p.result && now > p.end_ts && now < p.end_ts + KEEP; });
    if (waiting && !document.hidden && Date.now() - asked > 30000) { asked = Date.now(); c.reload(); }
  }
  /* 进行中那条的赚亏：看得见才取，两秒问一次下单程序，价格用这一页的实时价，一秒一跳 */
  var polled = 0;
  function live(c) {
    var R = root.AutoTradeRun, seen = false;
    document.querySelectorAll("[data-at-top-net]").forEach(function (el) {
      var p = c.plans().find(function (x) { return x.plan_id === el.getAttribute("data-at-top-net"); });
      if (!p || !p.live) return;
      seen = true;
      var q = root.DeskTable && root.DeskTable.getQuote && root.DeskTable.getQuote(p.symbol), pct = R.back(p);
      R.reprice(p, q && q.last > 0 && !q.stale && !q.delayed ? q : null);
      var html = c.netHtml(p) + (pct == null ? "" : '<span class="' + (R.stopped(p) ? "dui-muted" : root.DeskUI.pnlCls(pct)) + '">' + root.DeskUI.pct(pct) + "</span>");
      if (el._html !== html) el.innerHTML = el._html = html;
    });
    if (seen && !document.hidden && Date.now() - polled > 2000) { polled = Date.now(); R.poll(); }
  }
  function onTop(ev) {
    var t = ev.target, row = t.closest && t.closest("[data-at-top]"), id = row && row.getAttribute("data-at-top");
    if (t.closest && t.closest('[data-dh-more="auto"]')) return C().showOnly(t.closest(".detail").getAttribute("data-sym"));
    if (!row) return;
    if (t.closest("[data-at-top-edit]")) return C().edit(id);
    if (t.closest("[data-at-top-del]")) return C().remove(id);
    C().openFrom(id);
  }
  if (root.document) {
    root.setInterval(function () { if (!document.hidden) paintTop(); }, 1000);
    document.addEventListener("click", onTop);
    document.addEventListener("keydown", function (ev) { if (ev.key === "Enter" && ev.target.hasAttribute && ev.target.hasAttribute("data-at-top")) onTop(ev); });
  }

  /* ---------- 表单 ---------- */
  /* from 是语音说的，或填到一半的；没有就全用默认 */
  function openForm(from) {
    var mine = ++turn, at = host;
    if (!C().data()) at.innerHTML = '<div class="dui-empty">加载中…</div>';
    C().reload().then(function () {
      if (mine !== turn || at !== host || (root.AutoTradeForm.isOpen() && !owns())) return;  // 弹框开着就等它关
      if (C().data()) root.AutoTradeForm.openDock(C(), at, Object.assign({}, from, { symbol: sym }), saved);
      else at.innerHTML = root.DeskUI.errorBlock({ message: C().error(), retryAttr: 'data-at-retry="1" data-ai-exempt="pure-visual"' });
    });
  }
  function saved(p) {
    root.DeskCore.toast(p ? "AT" + p.num + " 已建" : "已提交");
    if (host) openForm();
  }
  function resume(from) { if (host && shown) openForm(from && from.symbol === sym ? from : null); }
  function show(el, symbolNow) {
    var same = el === host && symbolNow === sym;
    if (same && shown) return;
    if (!same && owns()) root.AutoTradeForm.close();
    host = el;
    sym = symbolNow;
    shown = true;
    if (!el._bound) {
      el._bound = true;
      el.addEventListener("click", function (ev) {
        var hit = function (name) { var b = ev.target.closest("[data-at-" + name + "]"); return b ? b.getAttribute("data-at-" + name) : null; };
        if (hit("retry")) openForm(); else root.AutoTradeForm.onClick(ev, hit);
      });
    }
    if (!same || !owns()) openForm();  // 填到一半切去看行情，回来还在
  }
  function hide() { if (host && shown) { shown = false; C().rest(); } }

  /* ---------- 语音 ---------- */
  /* 几点几分按本机时间。没说开始就是现在，没说截止就到零点；没说哪天就取下一个还没到的；截止不晚于开始就是第二天 */
  function times(p, now) {
    var at = function (base, hm) { var d = new Date(base), t = hm.split(":"); d.setHours(Number(t[0]), Number(t[1]), 0, 0); return d.getTime() / 1000; };
    var base = new Date(now * 1000), add = { today: 0, tomorrow: 1, day_after: 2 }[p.day];
    if (add) base.setDate(base.getDate() + add);
    var start = p.start_time ? at(base, p.start_time) : now;
    if (p.start_time && start <= now) {
      if (p.day) return null;
      base.setDate(base.getDate() + 1);
      start = at(base, p.start_time);
    }
    if (p.hours) return [start, Math.round((start + p.hours * 3600) / 60) * 60];
    var end = at(base, p.end_time || "0:00");
    if (end <= start) { base.setDate(base.getDate() + 1); end = at(base, p.end_time || "0:00"); }
    return [start, end];
  }
  function prefill(p) {
    if (!p.high) {
      var c = C(), going = c.data() && c.plans().find(function (x) { return x.symbol === p.symbol && stateOf(x, c.now()) === "run"; });
      if (going) { c.openFrom(going.plan_id); return { ok: true, symbol: p.symbol }; }  // 正在跑的直接看它，不然右栏本来就开着时像没反应
      if (p.symbol !== "MNQ") return root.DeskInspector.openAuto(p.symbol);
      root.location.hash = "auto-trade";  // 期货没有个股页
      return { ok: true, symbol: p.symbol };
    }
    var t = times(p, C().now());
    if (!t) {
      root.DeskCore.toast("开始时间已过", "error");
      return { ok: false, error: "开始时间已过" };
    }
    var from = { symbol: p.symbol, high: p.high, low: p.low, start_ts: t[0], end_ts: t[1], shares: p.shares, now: !p.start_time, own: 1, ai: 1 };
    // 右栏正开着这只，或就在它的个股页：填在右栏；否则弹框
    var here = function () { return shown && !!host.offsetParent && sym === p.symbol; };
    if (!here() && root.location.hash === "#stock/" + p.symbol) root.DeskInspector.openAuto(p.symbol);
    if (here()) openForm(from); else C().create(from);
    return { ok: true, symbol: p.symbol };
  }

  root.AutoTradePane = { show: show, hide: hide, owns: owns, resume: resume, topHtml: topHtml, paintTop: paintTop, prefill: prefill, times: times };
})(typeof window !== "undefined" ? window : globalThis);
