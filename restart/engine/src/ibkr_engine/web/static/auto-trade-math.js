/* 自动交易的算术：挂单价位、止损、赚约亏约。只算数，不碰页面，样稿和合天用同一套公式。 */
(function (root) {
  "use strict";

  /* 两头各三档，网格类两头用七成，剩下三成分给中间四格 */
  function lots(p) {
    var grid = p.strategy !== "1";
    return { edge: Math.floor(p.shares * (grid ? 0.7 : 1) / 3 + 1e-9), cell: grid ? Math.floor(p.shares * 0.3 / 4 + 1e-9) : 0 };
  }

  /* 排在前面的先写字：止损、最外档、最里档、网格、中间档 */
  function levels(p) {
    var n = lots(p), out = [{ p: p.stop_high, kind: "stop", tag: "卖空止损" }, { p: p.stop_low, kind: "stop", tag: "买多止损" }];
    [0, p.dev, p.dev / 2].forEach(function (d) {
      out.push({ p: p.high - d, kind: "sell", qty: n.edge }, { p: p.low + d, kind: "buy", qty: n.edge });
    });
    for (var i = 1; n.cell && i < 6; i++) out.push({ p: p.low + p.dev + (p.high - p.low - 2 * p.dev) * i / 6, kind: "grid", qty: n.cell });
    return out;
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
    var n = lots(p), k = p.symbol === "MNQ" ? 2 : 1, R = p.high - p.low, step = (R - 2 * p.dev) / 6;
    return {
      win: k * (3 * n.edge * (R - p.dev) + 4 * n.cell * step),
      down: k * (3 * n.edge * (p.low + p.dev / 2 - p.stop_low) + n.cell * (2 * (p.low + p.dev - p.stop_low) + 3 * step)),
      up: k * (3 * n.edge * (p.stop_high - p.high + p.dev / 2) + n.cell * (2 * (p.stop_high - p.high + p.dev) + 3 * step))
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

  /* 最多能买、能卖几股：按买入 25%、卖空 30% 的常见保证金粗算 */
  function most(funds, price) {
    return funds > 0 && price > 0 ? { buy: Math.floor(funds / (price * 0.25)), sell: Math.floor(funds / (price * 0.3)) } : null;
  }

  /* 全部成交、且都按最高价算，最多占用多少钱。期货是合约价值，不是保证金 */
  function worth(p) { return p.shares * p.high * (p.symbol === "MNQ" ? 2 : 1); }

  root.AutoTradeMath = { worth: worth, levels: levels, stops: stops, outcome: outcome, ratioText: ratioText, halfRange: halfRange, most: most, round: round, lots: lots };
})(typeof window !== "undefined" ? window : globalThis);
