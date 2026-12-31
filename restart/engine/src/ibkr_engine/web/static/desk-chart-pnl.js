/* 加在股票图上的两样（window.DeskChartPnl）：时间竖线、图下面的盈亏曲线。
   纯画图，不取数。横坐标都从主图刚画好的那张 svg 上读，所以缩放、拖动后仍对得齐；挂在主图的 _onDraw 上。 */
(function (root) {
  "use strict";

  var TALL = 104;

  /* 这一刻落在第几根：最后一根开始时间不晚于它的。都晚于它就是第一根 */
  function indexAt(bars, ts) {
    var i = bars.length - 1;
    while (i > 0 && bars[i].t > ts) i--;
    return i;
  }

  /* 每根 K 线收盘时的盈亏：已平的净盈亏，加没平的按这根收盘价估算。
     从开始那根到截止那根；截止后才平完的，延到平完那根。最后一点就是 total，和页头同一个数。
     trades: [{ side, qty, open, open_ts, close_ts, net }]，没有 close_ts 的是还拿着；step 是一根几秒 */
  function series(trades, bars, step, start, end, total) {
    if (!bars.length || !trades.length || total == null) return [];
    var stop = Math.max.apply(null, trades.map(function (t) { return t.close_ts || 0; }).concat(end));
    var from = indexAt(bars, start), to = indexAt(bars, stop), out = [];
    for (var i = from; i <= to; i++) {
      var till = bars[i].t + step, price = Number(bars[i].close);
      out.push({ i: i, v: i === to ? total : trades.reduce(function (sum, t) {
        return sum + (t.close_ts && t.close_ts < till ? t.net : t.open_ts < till ? t.side * t.qty * (price - t.open) : 0);
      }, 0) });
    }
    return out;
  }

  function first(el) { return el._win ? el._win.start : 0; }
  function xOf(el, m, i) { return m.plotL + m.plotW / m.slots * (i - first(el) + 0.5); }
  function widthOf(text) { return text.length * 8 + (text.match(/[^\x00-\xff]/g) || []).length * 6; }

  /* 竖线加小标签，marks: [{ ts, label }]。还没画到的、移出图外的不画 */
  function timeMarks(el, m, marks, step) {
    var svg = el.querySelector("svg.sd-chart"), bars = el._fullBars || [], html = "";
    if (!svg || !bars.length) return;
    var bottom = Number(svg.getAttribute("data-sub-top")) + Number(svg.getAttribute("data-sh"));
    marks.forEach(function (mark) {
      var x = xOf(el, m, indexAt(bars, mark.ts)), w = widthOf(mark.label) + 12;
      if (mark.ts >= bars[bars.length - 1].t + step || x < m.plotL || x > m.plotL + m.plotW) return;
      var left = Math.max(m.plotL, Math.min(m.plotL + m.plotW - w, x - w / 2));
      html += '<g class="sd-when"><line x1="' + x.toFixed(1) + '" x2="' + x.toFixed(1) + '" y1="' + m.topInset + '" y2="' + bottom + '"/>' +
        '<rect x="' + left.toFixed(1) + '" y="' + (bottom - 20) + '" width="' + w + '" height="18" rx="4"/>' +
        '<text text-anchor="middle" dominant-baseline="middle" x="' + (left + w / 2).toFixed(1) + '" y="' + (bottom - 10.5) + '">' + mark.label + "</text></g>";
    });
    svg.insertAdjacentHTML("beforeend", html);
  }

  /* 盈亏曲线画进 host。上下按整段定，缩放时不跳；标最高点和最后的值 */
  function draw(host, el, m, points, fmt) {
    if (!points.length) { host.innerHTML = ""; return; }
    var vs = points.map(function (p) { return p.v; }), top = Math.max.apply(null, vs.concat(0)), low = Math.min.apply(null, vs.concat(0));
    var y = function (v) { return 26 + (top - v) / (top - low || 1) * (TALL - 38); }, right = m.plotL + m.plotW;
    var best = points[vs.indexOf(Math.max.apply(null, vs))], last = points[points.length - 1], tags = "";
    var tag = function (p, text, above) {  // 最高点的字放在线上方，最后的值放在线右边
      var x = xOf(el, m, p.i), w = widthOf(text), tone = p.v > 0 ? "dui-up" : p.v < 0 ? "dui-down" : "";
      if (x < m.plotL || x > right) return;
      var flip = !above && x + w + 8 > m.svgW, at = above ? Math.max(m.plotL + w / 2, Math.min(right - w / 2, x)) : x + (flip ? -8 : 8);
      tags += '<g class="' + tone + '"><circle cx="' + x.toFixed(1) + '" cy="' + y(p.v).toFixed(1) + '" r="3.5"/>' +
        '<text text-anchor="' + (above ? "middle" : flip ? "end" : "start") + '" dominant-baseline="middle" x="' + at.toFixed(1) + '" y="' + (y(p.v) - (above ? 14 : 0)).toFixed(1) + '">' + text + "</text></g>";
    };
    if (best !== last) tag(best, "最高 " + fmt(best.v), true);
    tag(last, fmt(last.v));
    host.innerHTML = '<svg viewBox="0 0 ' + m.svgW + " " + TALL + '" preserveAspectRatio="none" role="img" aria-label="盈亏曲线">' +
      '<clipPath id="sd-pnl-clip"><rect x="' + m.plotL + '" y="0" width="' + m.plotW + '" height="' + TALL + '"/></clipPath>' +
      '<line class="sd-pnl-zero" x1="' + m.plotL + '" x2="' + right + '" y1="' + y(0).toFixed(1) + '" y2="' + y(0).toFixed(1) + '"/>' +
      '<text class="sd-pnl-name" dominant-baseline="middle" x="4" y="' + y(0).toFixed(1) + '">盈亏</text>' +
      '<polyline clip-path="url(#sd-pnl-clip)" points="' + points.map(function (p) { return xOf(el, m, p.i).toFixed(1) + "," + y(p.v).toFixed(1); }).join(" ") + '"/>' + tags + "</svg>";
  }

  root.DeskChartPnl = { series: series, timeMarks: timeMarks, draw: draw };
})(typeof window !== "undefined" ? window : globalThis);
