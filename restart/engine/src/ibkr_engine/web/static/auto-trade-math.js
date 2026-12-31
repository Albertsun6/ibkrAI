/* 自动交易的算术：挂单价位、止损、赚约亏约。只算数，不碰页面，样稿和合天用同一套公式。 */
(function (root) {
  "use strict";

  /* 网格一格多宽。比 narrow 还窄就不够付手续费，下单程序不开网格；和 autotrade 的 spec.py 同一个数 */
  function step(p) { return (p.high - p.low - 2 * p.dev) / 6; }
  function narrow(p) { return step(p) < (p.symbol === "MNQ" ? 4 : p.symbol === "SPCX" ? 0.05 : Math.max(0.02, 0.05 * p.low / 150)); }
  /* 两头各三档，网格类两头用七成，剩下三成分给中间四格 */
  function lots(p) {
    var grid = p.strategy !== "1";
    return { edge: Math.floor(p.shares * (grid ? 0.7 : 1) / 3 + 1e-9), cell: grid && !narrow(p) ? Math.floor(p.shares * 0.3 / 4 + 1e-9) : 0 };
  }
  /* 发单时按最小跳动取整，正好在两格中间的取偶数那格，和下单程序一样 */
  function snap(symbol, v) {
    var t = symbol === "MNQ" ? 0.25 : 0.01, x = v / t, n = Math.round(x);
    if (Math.abs(x % 1) === 0.5 && n % 2) n--;
    return Number((n * t).toFixed(2));
  }

  /* 排在前面的先写字：止损、最外档、最里档、网格、中间档。网格 side 是开仓的方向：下两条线买、上两条线卖，中间那条只用来平 */
  function levels(p) {
    var n = lots(p), out = [{ p: p.stop_high, kind: "stop", tag: "卖空止损" }, { p: p.stop_low, kind: "stop", tag: "买多止损" }];
    [0, p.dev, p.dev / 2].forEach(function (d) {
      out.push({ p: p.high - d, kind: "sell", qty: n.edge }, { p: p.low + d, kind: "buy", qty: n.edge });
    });
    for (var i = 1; n.cell && i < 6; i++) out.push({ p: p.low + p.dev + i * step(p), kind: "grid", qty: n.cell, side: i < 3 ? 1 : i > 3 ? -1 : 0 });
    out.forEach(function (l) { if (l.kind !== "stop") l.p = snap(p.symbol, l.p); });
    return out;
  }

  /* 一张进场单和哪个价配成一对（止盈单反过来查进场价，同一条式子）。网格配旁边那条线，两头配对称的那档 */
  function mate(p, price, side) {
    var lines = levels(p).filter(function (l) { return l.kind === "grid"; }).map(function (l) { return l.p; }), i = lines.indexOf(price);
    return i < 0 ? snap(p.symbol, p.low + p.high - price) : lines[i + (side > 0 ? 1 : -1)];
  }

  /* 实际截止，和后端 auto_trade.py 的 cut 一样：碰上停盘就提前几秒。data 是页面数据，里面有往后每次停盘的时刻和设置；was 是这条原来的截止，没动过就不变。
     碰上了才有 stop */
  function cut(data, symbol, start, end, was) {
    var stop = ((data.stops || {})[symbol === "MNQ" ? "MNQ" : ""] || []).filter(function (t) { return t > start; })[0];
    if (!stop) return { end: end };
    var lead = data.settings.lead;
    if (end !== was || end >= stop) end = Math.min(end, stop - lead);
    return { end: end, stop: end >= stop - lead ? stop : 0 };
  }

  /* 止损超出区间几分之几，由盈亏比反推：赚 =(1-容差)，亏 =(容差/2+超出) */
  function beyond(tol, ratio) { return (1 - tol / 100) / ratio - tol / 200; }

  function round(symbol, v) { var t = symbol === "MNQ" ? 0.25 : 0.01; return Number((Math.round(v / t) * t).toFixed(2)); }

  /* 最近三个交易日的 5 分钟高低点：前后各半小时里最高（最低）的那根。pad 是挪到高低点外面多远，按最近两小时一根线的平均幅度取三成 */
  function swings(bars) {
    var day = function (b) { return b.session_date || String(b.ts || b.date).slice(0, 10); }, days = [], highs = [], lows = [];
    (bars || []).forEach(function (b) { if (days.indexOf(day(b)) < 0) days.push(day(b)); });
    var from = days.slice(-3)[0], rows = (bars || []).filter(function (b) { return day(b) >= from; }), tail = rows.slice(-24);
    for (var i = 6; i < rows.length - 6; i++) {
      var near = rows.slice(i - 6, i + 7), high = Number(rows[i].high), low = Number(rows[i].low);
      if (near.every(function (b) { return Number(b.high) <= high; })) highs.push(high);
      if (near.every(function (b) { return Number(b.low) >= low; })) lows.push(low);
    }
    return { highs: highs, lows: lows, pad: tail.reduce(function (a, b) { return a + Number(b.high) - Number(b.low); }, 0) / (tail.length || 1) * 0.3 };
  }

  /* 从基准往外挪多少：gaps 是各高低点在基准外多远。挪到最近一个外面，紧挨着的一起越过去；超过 most 就不挪 */
  var LOOSE = 0.75;  // 微调最多把盈亏比放宽到四分之三，2 : 1 就是 1.5 : 1
  function nudge(gaps, pad, most) {
    var out = 0, moved = false;
    gaps.filter(function (g) { return g > -pad; }).sort(function (a, b) { return a - b; }).every(function (g) {
      if (g + pad > most || (moved && g >= out + pad)) return false;
      out = Math.max(out, g + pad);
      return (moved = true);
    });
    return out;
  }
  /* 止损先按盈亏比算基准；选了微调，再躲开基准外面不远的高低点（marks 来自 swings）。base 是没微调的 */
  function stops(p, set, marks) {
    var R = p.high - p.low, far = R * beyond(set.tol, set.ratio), lo = p.low - far, hi = p.high + far, base = [round(p.symbol, lo), round(p.symbol, hi)];
    if (set.stop !== "levels" || !marks) return base;
    var most = R * beyond(set.tol, set.ratio * LOOSE) - far;
    lo -= nudge(marks.lows.map(function (v) { return lo - v; }), marks.pad, most);
    hi += nudge(marks.highs.map(function (v) { return v - hi; }), marks.pad, most);
    return [round(p.symbol, lo), round(p.symbol, hi)];
  }

  /* 做成一轮赚多少；下方、上方止损各亏多少，网格的下两格先买、上两格先卖，也算进去。不含手续费 */
  function outcome(p) {
    var n = lots(p), k = p.symbol === "MNQ" ? 2 : 1, R = p.high - p.low, g = step(p);
    return {
      win: k * (3 * n.edge * (R - p.dev) + 4 * n.cell * g),
      down: k * (3 * n.edge * (p.low + p.dev / 2 - p.stop_low) + n.cell * (2 * (p.low + p.dev - p.stop_low) + 3 * g)),
      up: k * (3 * n.edge * (p.stop_high - p.high + p.dev / 2) + n.cell * (2 * (p.stop_high - p.high + p.dev) + 3 * g))
    };
  }

  function ratioText(win, loss) {
    var g = function (v) { return v.toFixed(1).replace(/\.0$/, ""); };
    return !(win > 0 && loss > 0) ? "--" : win >= loss ? g(win / loss) + " : 1" : "1 : " + g(loss / win);
  }

  /* 这段时长里常见的波动，由日均波幅按时长折算，取一半 */
  function halfRange(bars, hours) {
    var rows = (bars || []).slice(-14).map(function (b) { return Number(b.high) - Number(b.low); }).filter(function (v) { return v > 0; });
    if (!rows.length) return 0;
    return rows.reduce(function (a, v) { return a + v; }, 0) / rows.length * Math.sqrt(hours / 6.5) / 2;
  }

  /* 同一钟点、同样时长，前 14 天走了多宽，取中间那天的一半（个别大波动的日子不把它拉宽）。bars 是 30 分钟 K 线（美东时间），平日只比平日，周末只比周末；
     凑不齐 5 天返回 0，由上面那个折算的顶上 */
  var HALF_HOUR = 1800000, DAY = 86400000;
  function clockHalf(bars, start, len, last) {
    var at = {}, n = Math.max(1, Math.round(len / 1800)), wide = [];
    (bars || []).slice(0, -1).forEach(function (b) { at[Date.parse(b.ts.replace(" ", "T") + ":00Z")] = b; });  // 最后一根还没走完
    var first = Math.round(Date.parse(new Date(start * 1000).toLocaleString("sv-SE", { timeZone: "America/New_York" }).replace(" ", "T") + "Z") / HALF_HOUR) * HALF_HOUR;
    var rest = function (t) { return new Date(t).getUTCDay() % 6 === 0; };
    for (var back = 1; back <= 40 && wide.length < 14; back++) {
      var t = first - back * DAY, high = 0, low = Infinity, i = 0;
      if (rest(t) !== rest(first)) continue;
      for (; i < n && at[t + i * HALF_HOUR]; i++) { high = Math.max(high, at[t + i * HALF_HOUR].high); low = Math.min(low, at[t + i * HALF_HOUR].low); }
      if (i === n && low > 0) wide.push((high - low) / at[t].open);
    }
    if (wide.length < 5) return 0;
    return (wide.sort(function (a, b) { return a - b; }), (wide[(wide.length - 1) >> 1] + wide[wide.length >> 1]) / 2) * Math.sqrt(len / (n * 1800)) / 2 * last;
  }

  /* 最多能买、能卖几股：按买入 25%、卖空 30% 的常见保证金粗算，几倍杠杆的基金就乘几 */
  function most(funds, price, times) {
    var n = times || 1;
    return funds > 0 && price > 0 ? { buy: Math.floor(funds / (price * 0.25 * n)), sell: Math.floor(funds / (price * 0.3 * n)) } : null;
  }

  root.AutoTradeMath = { levels: levels, mate: mate, swings: swings, stops: stops, loose: LOOSE, cut: cut, outcome: outcome, ratioText: ratioText, halfRange: halfRange, clockHalf: clockHalf, most: most, round: round, lots: lots, narrow: narrow };
})(typeof window !== "undefined" ? window : globalThis);
