/* 自动交易的「策略」说明：左边一条一条，右边配图。数字用最近一条计划和现在的设置现算，和新建框同一套公式，不另写一份。 */
(function (root) {
  "use strict";

  var ESC_ID = "auto-trade-guide", SAMPLE = { symbol: "", low: 100, high: 108, shares: 300, strategy: "2" };
  var ctx = null, box = null, plan = SAMPLE, step = 0;

  function n2(v) { return v.toFixed(2); }
  function close() { if (!box) return; box.remove(); box = null; root.DeskCore.popEsc(ESC_ID); }

  /* 每条：名字、说明、图上画哪些线、走势 */
  function steps(p) {
    var M = root.AutoTradeMath, set = ctx.data().settings, info = p.symbol && ctx.chart(p.symbol), marks = info && info.marks;
    var n = M.lots(p), all = M.levels(p), base = M.stops(p, { tol: set.tol, ratio: set.ratio, stop: "fixed" }), stop = M.stops(p, set, marks), moved = stop[0] !== base[0] || stop[1] !== base[1];
    var kind = function (k) { return all.filter(function (l) { return l.kind === k; }); }, ends = kind("buy").concat(kind("sell")), grid = kind("grid");
    var ask = grid.map(function (l) { return l.side ? { p: l.p, kind: l.side > 0 ? "buy" : "sell", qty: l.qty } : { p: l.p, kind: "grid", tag: "只平仓" }; });
    var range = [{ p: p.high, kind: "sell", tag: "最高" }, { p: p.low, kind: "buy", tag: "最低" }], stops = [{ p: stop[1], kind: "stop", tag: "止损" }, { p: stop[0], kind: "stop", tag: "止损" }];
    var pair = function (price, side, tag) { return [{ p: price, kind: side > 0 ? "buy" : "sell", tag: "进 " + tag }, { p: M.mate(p, price, side), kind: side > 0 ? "sell" : "buy", tag: "平 " + tag }]; };
    var line = function (list) { return list.map(function (k) { return p.low + (p.high - p.low) * k; }); };
    var out = [
      { name: "区间", text: "最高、最低和起止时间由你定，程序不改。", levels: range },
      { name: "进场", text: "两头各挂三档。最里面一档往里收 " + n2(p.dev) + "，差一点没到也能成交。", levels: ends }
    ];
    if (n.cell) out.push({ name: "网格", text: "中间分四格：下面两格先买后卖，上面两格先卖后买。做完一格自动重新挂，来回做。", levels: ask, fit: ends });
    out.push({ name: "股数", text: "总股数是单边的。往下一路买，三档各 " + n.edge + (n.cell ? "，两格各 " + n.cell : "") + "，一共 " + (3 * n.edge + 2 * n.cell) + "；往上一路卖也一样多。", levels: ends.concat(ask) });
    out.push({ name: "止盈", text: "两头的单平在对面同一档" + (n.cell ? "，格子平在旁边那条线" : "") + "。", levels: pair(p.low, 1, "1").concat(n.cell ? pair(grid[1].p, 1, "2") : pair(p.high - p.dev, -1, "2")), fit: ends });
    var near = [];
    if (moved) near = [[marks.highs, stop[1], base[1], "前高"], [marks.lows, stop[0], base[0], "前低"]].reduce(function (list, r) {
      var hit = r[1] === r[2] ? [] : r[0].filter(function (v) { return (v - r[1]) * (v - r[2]) <= 0 || Math.abs(v - r[2]) < marks.pad; }), up = r[3] === "前高";
      return list.concat(hit.length ? { p: Math[up ? "max" : "min"].apply(null, hit), kind: "grid", tag: r[3] } : []);
    }, [{ p: base[1], kind: "grid", tag: "基准" }, { p: base[0], kind: "grid", tag: "基准" }]);
    out.push({ name: "止损", text: "先按盈亏比 " + set.ratio + " : 1 算出基准。" + (set.stop === "fixed" ? "设置里选了「固定」，就停在基准。" :
      "基准外面不远有最近三天的高点、低点，就挪到它外面一点；没有就不动。最多放宽到 " + Number((set.ratio * M.loose).toFixed(2)) + " : 1（按两头三档算）。"), levels: range.concat(near, stops), fit: line([-0.65, 1.65]).map(function (v) { return { p: v }; }) });
    out.push({ name: "打到止损", text: "一边打到止损，那一边全部平掉" + (n.cell ? "，格子不再挂" : "") + "；另一边照挂。", levels: ends.slice(0, 3).concat(stops[1]), fit: ends.concat(stops), points: line([0.55, 0.62, 0.4, 0.3, 0.36, 0.1, -0.05, 0.02]), last: stop[0] });
    if (p.strategy === "3") out.push({ name: "防单边", text: "一路往一个方向走时，减量或停手，不再跟着加。", levels: ends, points: line([0.95, 0.85, 0.88, 0.7, 0.62, 0.45, 0.3]), last: p.low + p.dev });
    out.push({ name: "到点", text: "到截止时间，没成交的撤掉，手里还有的按市价平掉。", levels: ends, points: line([0.5, 0.3, 0.12, 0.35, 0.6, 0.9, 0.7]), last: p.low + (p.high - p.low) * 0.55 });
    p.stop_low = stop[0];
    p.stop_high = stop[1];
    return out;
  }

  function paint() {
    if (!box) return;
    var U = root.DeskUI, M = root.AutoTradeMath, set = ctx.data().settings, p = Object.assign({}, plan), exempt = 'data-ai-exempt="pure-visual"';
    p.dev = Number(((p.high - p.low) * set.tol / 100).toFixed(2));
    var list = steps(p), at = list[step = Math.min(step, list.length - 1)], o = M.outcome(p), loss = Math.max(o.down, o.up);
    var kept = box.querySelector(".dui-guide-list"), top = kept ? kept.scrollTop : 0;
    box.innerHTML = U.modal({
      title: "策略", cls: "dui-lg is-guide", maskAttr: 'data-atg-close="1"', closeAttr: 'data-atg-close="1" ' + exempt,
      headHtml: '<span class="dui-muted">' + (p.symbol ? root.DeskCore.esc(p.symbol) + " " : "例 ") + n2(p.low) + " ~ " + n2(p.high) + " · " + p.shares + "</span>",
      bodyHtml: U.segmented({ attr: exempt + " data-atg-kind", value: p.strategy, items: (ctx.data().strategies || []).map(function (s) { return { id: s[0], label: s[1], tip: s[2] }; }) }) +
        '<div class="dui-guide"><div class="dui-guide-list">' + list.map(function (s, i) {
          return '<button type="button" class="dui-guide-step' + (i === step ? " is-on" : "") + '" data-atg-step="' + i + '" aria-pressed="' + (i === step) + '" ' + exempt + "><b>" + (i + 1) + " " + s.name + "</b><span>" + s.text + "</span></button>";
        }).join("") + '</div><div class="dui-guide-pic">' +
        U.priceLevels({ id: "at-guide", width: 420, height: 400, levels: at.levels, fit: (at.fit || []).map(function (l) { return l.p; }), points: at.points, last: at.last, label: at.name }) +
        '<div class="dui-sum" data-tip="做成一轮约赚；打到止损约亏，不含手续费"><span>赚约 <b class="dui-up">' + ctx.signed(o.win) + '</b></span><span>亏约 <b class="dui-down">' + ctx.signed(-loss) + "</b></span><span>盈亏比 <b>" + M.ratioText(o.win, loss) + "</b></span></div></div></div>"
    });
    box.querySelector(".dui-guide-list").scrollTop = top;
  }

  function open(context) {
    close();
    ctx = context;
    var last = ctx.plans().filter(function (p) { return p.shares && p.symbol !== "MNQ"; }).sort(function (a, b) { return b.num - a.num; })[0];
    plan = last ? { symbol: last.symbol, low: last.low, high: last.high, shares: last.shares, strategy: last.strategy } : SAMPLE;
    step = 0;
    box = document.createElement("div");
    document.body.appendChild(box);
    box.addEventListener("click", function (ev) {
      var hit = function (name) { var el = ev.target.closest("[data-atg-" + name + "]"); return el ? el.getAttribute("data-atg-" + name) : null; }, id;
      if (ev.target.hasAttribute("data-atg-close")) return close();
      if ((id = hit("step"))) { step = Number(id); return paint(); }
      if ((id = hit("kind"))) { plan = Object.assign({}, plan, { strategy: id }); return paint(); }
    });
    root.DeskCore.pushEsc(ESC_ID, close);
    paint();
    if (last) ctx.chartOf(last.symbol);
  }

  root.AutoTradeGuide = { open: open, close: close, refresh: paint };
})(window);
