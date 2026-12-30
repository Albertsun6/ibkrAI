/* 自动交易的算术：挂单价位、止损、赚约亏约。只算数，不碰页面，样稿和合天用同一套公式。 */
(function (root) {
  "use strict";

  /* 网格一格多宽。比 narrow 还窄就不够付手续费，下单程序不开网格；和 autotrade 的 spec.py 同一个数 */
  function step(p) { return (p.high - p.low - 2 * p.dev) / 6; }
  function narrow(p) { return step(p) < (p.symbol === "MNQ" ? 4 : p.symbol === "SPCX" ? 0.05 : Math.max(0.02, 0.05 * p.low / 150)); }
  /* 两头各三档。网格四格里两格买、两格卖，不会同时拿着，所以三档加两格正好是总股数，往上往下一样 */
  function lots(p) {
    var grid = p.strategy !== "1", edge = Math.floor(grid ? p.shares * 14 / 51 + 1e-9 : p.shares / 3 + 1e-9);
    return { edge: edge, cell: grid && !narrow(p) ? Math.floor((p.shares - 3 * edge) / 2) : 0 };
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

  /* 止损超出区间几分之几，由盈亏比反推：赚 =(1-容差)，亏 =(容差/2+超出) */
  function beyond(tol, ratio) { return (1 - tol / 100) / ratio - tol / 200; }

  function round(symbol, v) { var t = symbol === "MNQ" ? 0.25 : 0.01; return Number((Math.round(v / t) * t).toFixed(2)); }

  /* ladder：[{ price }] 支撑和阻力位。推荐止损放在最近一个再外一点，太远就按最低盈亏比截住，找不到就用固定的 */
  function stops(p, set, ladder) {
    var R = p.high - p.low, fixed = R * beyond(set.tol, set.ratio), lo = p.low - fixed, hi = p.high + fixed;
    if (set.stop === "levels") {
      var most = R * beyond(set.tol, set.floor), pad = R * 0.02, prices = (ladder || []).map(function (l) { return Number(l.price); });
      var below = prices.filter(function (v) { return v > 0 && v < p.low; }), above = prices.filter(function (v) { return v > p.high; });
      if (below.length) lo = Math.max(p.low - most, Math.max.apply(null, below) - pad);
      if (above.length) hi = Math.min(p.high + most, Math.min.apply(null, above) + pad);
    }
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

  root.AutoTradeMath = { levels: levels, mate: mate, stops: stops, outcome: outcome, ratioText: ratioText, halfRange: halfRange, clockHalf: clockHalf, most: most, round: round, lots: lots, narrow: narrow };
})(typeof window !== "undefined" ? window : globalThis);
