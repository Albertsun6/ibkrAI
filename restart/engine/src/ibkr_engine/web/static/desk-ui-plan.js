/* DeskUI 扩展（ADR-0019）：两行页头、左右开关、位置条、价位图、名值卡片、列宽贴合。全局规则，别的列表也用这里的。 */
(function (root) {
  "use strict";
  var U = root.DeskUI;
  if (!U) return;
  var esc = U.esc;

  function tip(text) { return text ? ' data-tip="' + esc(text) + '"' : ""; }

  /* 左右两个选项的开关，on 表示在右边 */
  function switcher(opts) {
    var o = opts || {};
    return '<button type="button" role="switch" class="dui-switch" aria-checked="' + !!o.on + '" ' + (o.attr || "") + tip(o.tip) +
      (o.disabled ? ' aria-disabled="true"' : "") + "><span>" + esc(o.left) + "</span><i></i><span>" + esc(o.right) + "</span></button>";
  }

  /* 现价在最低和最高之间的位置，左最低右最高 */
  function rangeBar(value, low, high) {
    if (value == null || !(high > low)) return "--";
    var pct = Math.max(0, Math.min(100, (value - low) / (high - low) * 100));
    return '<span class="dui-range-bar"' + tip("距低 " + (value - low).toFixed(2) + "，距高 " + (high - value).toFixed(2)) +
      '><i style="left:' + pct.toFixed(1) + '%"></i></span>';
  }

  function kvCard(title, rows) {
    return '<div class="dui-kv"><b>' + esc(title) + "</b><dl>" + rows.map(function (r) {
      return "<dt" + tip(r[3]) + ">" + esc(r[0]) + '</dt><dd class="' + esc(r[2] || "") + '">' + r[1] + "</dd>";
    }).join("") + "</dl></div>";
  }

  /* 价位图：每个挂单价一条平直同粗的线，左边价格、右边数量，中间走势，末端黑标签是现价。
     levels: [{ p, kind: "stop"|"sell"|"buy"|"grid", qty, tag }]，排在前面的先写字，写不下的只画线。
     fit: 还要装进图里的价。move: 能像看盘软件那样滚轮缩放、拖动、双击复原（在左边价格上滚只缩放价格）。 */
  var views = {}, drawn = {}, drag = null;
  /* 底下的时间，和股票图表一个样：隔一段标一个，配一条淡竖线，隔天带日期。at(i) 是第 i 个点的横坐标 */
  function timeAxis(times, at, left, right, H) {
    var two = function (n) { return String(n).padStart(2, "0"); }, n = times.length, svg = "", edge = -Infinity;
    var day = function (d) { return two(d.getMonth() + 1) + "-" + two(d.getDate()); }, multi = day(new Date(times[0] * 1000)) !== day(new Date(times[n - 1] * 1000));
    var each = (times[n - 1] - times[0]) / 60 / Math.max(1, at(n - 1) - at(0)) * 72;  // 72 像素里过了几分钟
    var hm = function (t) { return Math.floor(t / 60); };
    var step = [1, 5, 10, 15, 30, 60, 120, 240, 720].find(function (m) { return m >= each; }) || 1440, was = "";
    var put = function (i, force) {
      var d = new Date(times[i] * 1000), x = at(i), date = day(d), min = d.getHours() * 60 + d.getMinutes();
      if (x < left || x > right || (!force && hm(times[i]) === hm(times[n - 1])) || (!force && i && min % step && date === was)) return;
      var text = (multi && date !== was ? date + " " : "") + two(d.getHours()) + ":" + two(d.getMinutes()), half = text.length * 4 + 4;
      var X = Math.max(left + half, Math.min(right - half, x));
      if (X - half < edge || (!force && X + half > stop)) return;
      edge = X + half;
      was = date;
      svg += '<g class="is-time"><line x1="' + x.toFixed(1) + '" x2="' + x.toFixed(1) + '" y1="0" y2="' + H + '"/><text x="' + X.toFixed(1) + '" y="' + (H + 16) + '">' + text + "</text></g>";
    };
    var end = at(n - 1), stop = end < left || end > right ? right : Math.min(end, right - 24) - 24;  // 给最后一个时间留位置
    for (var i = 0; i < n - 1; i++) put(i);
    put(n - 1, true);
    return svg;
  }
  function priceLevels(opts) {
    var o = opts, W = o.width, last = o.last, H = o.height - (o.times && last != null ? 20 : 0),  // 没现价就没有时间轴，不留空
      fmt = function (v) { return v.toFixed(2); };
    var ps = o.levels.map(function (l) { return l.p; }).concat(o.fit || []), V = (o.move && views[o.id]) || { kx: 1, ky: 1, dx: 0, dy: 0 };
    var min = Math.min.apply(null, ps), max = Math.max.apply(null, ps), far = (max - min) * 1.5;
    // 走势和现价都装进来；离得太远就不装，免得挂单挤成一条，标签停在图边上
    var near = last == null ? [] : (o.points || []).concat(last).map(function (v) { return Math.max(min - far, Math.min(max + far, v)); });
    var top = Math.max.apply(null, near.concat(max)), bottom = Math.min.apply(null, near.concat(min));
    var y = function (v) { return (12 + (top - v) / (top - bottom || 1) * (H - 24)) * V.ky + V.dy; };
    var word = function (l) { return l.tag || (l.qty ? ({ buy: "买 ", sell: "卖 " }[l.kind] || "") + l.qty.toLocaleString("en-US") : ""); };
    var tagLen = Math.max.apply(null, o.levels.map(function (l) { return word(l).length; }));
    var left = fmt(max).length * 8.4 + 10, right = W - Math.max(52, tagLen * 14 + 12), svg = "";
    // 线挨得太近时字往两边让开，每条都写得下；让开的用短线连回去
    var shown = o.levels.map(function (l) { return { l: l, Y: y(l.p), at: y(l.p) }; }).filter(function (r) { return r.Y >= 0 && r.Y <= H; }).sort(function (a, b) { return a.Y - b.Y; });
    var gap = Math.min(16, H / Math.max(1, shown.length));
    for (var turn = 0; turn < 60; turn++) shown.forEach(function (r, i) {
      var up = shown[i - 1], lack = up ? gap - (r.at - up.at) : 0;
      if (lack > 0.05) { up.at -= lack / 2; r.at += lack / 2; }
      r.at = Math.max(5, Math.min(H - 5, r.at));
    });
    shown.forEach(function (r) {
      var line = function (x1, y1, x2, y2) { return '<line x1="' + x1 + '" x2="' + x2 + '" y1="' + y1.toFixed(1) + '" y2="' + y2.toFixed(1) + '"/>'; }, off = Math.abs(r.at - r.Y) > 1.5;
      svg += '<g class="is-' + r.l.kind + '">' + line(left + 4, r.Y, right - 4, r.Y) + (off ? line(left - 6, r.at, left + 4, r.Y) + line(right - 4, r.Y, right + 4, r.at) : "") +
        '<text x="0" y="' + (r.at + 5).toFixed(1) + '">' + fmt(r.l.p) + "</text>" + '<text class="is-end" x="' + W + '" y="' + (r.at + 5).toFixed(1) + '">' + esc(word(r.l)) + "</text></g>";
    });
    if (last != null) {
      var tw = fmt(last).length * 8.5 + 10, cx = right - tw - 14, Yp = Math.max(12, Math.min(H - 12, y(last)));
      var pts = (o.points || []).concat(last), step = (cx - left - 8) / Math.max(1, pts.length - 1), id = o.id + "-clip";
      var at = function (i) { return (left + 8 + step * i) * V.kx + V.dx; };
      if (o.times && o.times.length === pts.length) svg = timeAxis(o.times, at, left, right - 4, H) + svg;
      svg += '<clipPath id="' + id + '"><rect x="' + left + '" y="0" width="' + (cx + 5 - left) + '" height="' + H + '"/></clipPath><g clip-path="url(#' + id + ')">' +
        '<polyline points="' + pts.map(function (v, i) {
          return at(i).toFixed(1) + "," + y(v).toFixed(1);
        }).join(" ") + '"/><circle cx="' + (cx * V.kx + V.dx).toFixed(1) + '" cy="' + y(last).toFixed(1) + '" r="4"/></g>' +
        '<rect class="dui-levels-tag" x="' + (cx + 7) + '" y="' + (Yp - 11).toFixed(1) + '" width="' + tw + '" height="22" rx="4"/>' +
        '<text class="dui-levels-last" x="' + (cx + 7 + tw / 2) + '" y="' + (Yp + 5).toFixed(1) + '">' + fmt(last) + "</text>";
    }
    if (o.move) drawn[o.id] = { o: o, left: left };
    return '<svg class="dui-levels' + (o.move ? '" data-lv="' + esc(o.id) : "") + '" viewBox="0 0 ' + W + " " + o.height + '" role="img" aria-label="' + esc(o.label || "价位图") + '">' + svg + "</svg>";
  }

  /* 价位图的缩放和拖动。图随时会重画，所以听在 document 上，位置记在 views 里 */
  function lvOf(ev) { return ev.target.closest && ev.target.closest(".dui-levels[data-lv]"); }
  function lvAt(svg, ev) {
    var box = svg.getBoundingClientRect(), k = drawn[svg.dataset.lv].o.width / box.width;
    return { x: (ev.clientX - box.left) * k, y: (ev.clientY - box.top) * k, k: k };
  }
  function lvSet(id, v) {
    views[id] = v;
    var svg = document.querySelector('.dui-levels[data-lv="' + id + '"]');
    if (svg) svg.outerHTML = priceLevels(drawn[id].o);
  }
  if (root.document && root.document.addEventListener) {
    document.addEventListener("wheel", function (ev) {
      var svg = lvOf(ev);
      if (!svg) return;
      ev.preventDefault();
      var id = svg.dataset.lv, v = views[id] || { kx: 1, ky: 1, dx: 0, dy: 0 }, at = lvAt(svg, ev), f = Math.exp(-ev.deltaY * 0.0015);
      var kx = at.x < drawn[id].left ? v.kx : Math.max(0.5, Math.min(20, v.kx * f)), ky = Math.max(0.3, Math.min(20, v.ky * f));
      lvSet(id, { kx: kx, ky: ky, dx: at.x - (at.x - v.dx) * kx / v.kx, dy: at.y - (at.y - v.dy) * ky / v.ky });
    }, { passive: false });
    document.addEventListener("pointerdown", function (ev) {
      var svg = lvOf(ev);
      if (!svg || ev.button) return;
      ev.preventDefault();
      drag = { id: svg.dataset.lv, x: ev.clientX, y: ev.clientY, k: lvAt(svg, ev).k, v: views[svg.dataset.lv] || { kx: 1, ky: 1, dx: 0, dy: 0 } };
    });
    document.addEventListener("pointermove", function (ev) {
      if (!drag) return;
      if (!ev.buttons) { drag = null; return; }
      lvSet(drag.id, { kx: drag.v.kx, ky: drag.v.ky, dx: drag.v.dx + (ev.clientX - drag.x) * drag.k, dy: drag.v.dy + (ev.clientY - drag.y) * drag.k });
    });
    document.addEventListener("pointerup", function () { drag = null; });
    document.addEventListener("dblclick", function (ev) { var svg = lvOf(ev); if (svg) lvSet(svg.dataset.lv, null); });
  }

  /* 双击列边线，列宽贴合内容。自己数两次按下，不用 dblclick：拖列宽会吞掉鼠标事件，松开时表头也会重画，dblclick 落不到这里 */
  var lastPress = { key: "", at: 0 };
  function fitColumn(thead, th, pageId, schema, onChange) {
    var DT = root.DeskTable, key = th.getAttribute("data-k"), press = pageId + "|" + key, most = 0;
    var twice = lastPress.key === press && Date.now() - lastPress.at < 400;
    lastPress = { key: twice ? "" : press, at: Date.now() };
    if (!twice) return false;
    thead.closest("table").querySelectorAll('[data-k="' + key + '"]').forEach(function (el) {
      var range = document.createRange(), box = el.querySelector(".th-t") || el, kid = box.children.length === 1 ? box.firstElementChild : null, own = kid && kid.style.width;
      if (kid) kid.style.width = "max-content";  // 有的内容块永远撑满格子，先放开再量
      range.selectNodeContents(box);
      var css = root.getComputedStyle(el);
      most = Math.max(most, range.getBoundingClientRect().width + parseFloat(css.paddingLeft) + parseFloat(css.paddingRight));
      if (kid) kid.style.width = own;
    });
    var widths = Object.assign({}, DT.getState(pageId, schema).widths);
    widths[key] = Math.max(44, Math.min(520, Math.ceil(most) + 3));
    var next = DT.setState(pageId, { widths: widths }, schema);
    if (onChange) onChange(next);
    return true;
  }

  function pct(v) { return (v < 0 ? "−" : v > 0 ? "+" : "") + Math.abs(v).toFixed(2) + "%"; }

  /* 一开一平放一个框。头一行：编号、做多做空、数量、原因、赚亏；下面两行写明买入还是卖出、开仓还是平仓。
     items: [{no, side（1 做多 / -1 做空）, qty, unit, net, pct（可不给）, note, open, openAt, close, closeAt, held（还拿着，第二行是现价）, attr（整框要带的属性）}] */
  function tradePairs(items) {
    var line = function (buy, what, price, at) {
      return '<div><span class="' + (what === "现价" ? "dui-muted" : buy ? "is-buy" : "is-sell") + '">' + (what === "现价" ? what : (buy ? "买入" : "卖出") + what) + "</span><b>" + esc(price) + '</b><span class="dui-muted">' + esc(at) + "</span></div>";
    };
    return '<div class="dui-trades num">' + items.map(function (t) {
      var net = Math.round(t.net);
      return '<div class="dui-trade"' + (t.attr ? " " + t.attr : "") + '><div class="dui-trade-top">' + (t.no ? "<small>" + esc(t.no) + "</small>" : "") + "<b>" + (t.side > 0 ? "做多" : "做空") + " " + t.qty.toLocaleString("en-US") + esc(t.unit || "") + "</b><small>" + esc(t.note || "") + "</small>" +
        '<b class="' + U.pnlCls(net) + '">' + (net > 0 ? "+" : net < 0 ? "−" : "") + Math.abs(net).toLocaleString("en-US") + (t.pct == null ? "" : " " + pct(t.pct)) + "</b></div>" +
        line(t.side > 0, "开仓", t.open, t.openAt) + line(t.side < 0, t.held ? "现价" : "平仓", t.close, t.closeAt) + "</div>";
    }).join("") + "</div>";
  }

  /* 挂单，一行一张。items: [{no, buy, what, price, qty, unit, note}] */
  function orderRows(items) {
    return '<div class="dui-orders num">' + items.map(function (o) {
      return "<div><small>" + esc(o.no || "") + '</small><span class="' + (o.buy ? "is-buy" : "is-sell") + '">' + (o.buy ? "买入" : "卖出") + esc(o.what) + "</span><b>" + esc(o.price) + "</b><span>" + o.qty.toLocaleString("en-US") + esc(o.unit || "") + '</span><span class="dui-muted">' + esc(o.note || "") + "</span></div>";
    }).join("") + "</div>";
  }

  /* 同方向的挂单合成一块，共用的止损和到点平仓只写一次。sets: [{buy, qty, rows: [{no, price, qty, take}], foot}] */
  function orderSets(sets) {
    return '<div class="dui-order-sets num">' + sets.map(function (g) {
      return '<div><div class="is-head"><span class="' + (g.buy ? "is-buy" : "is-sell") + '">' + (g.buy ? "买入" : "卖出") + "</span><b>" + esc(g.qty) + "</b></div>" + g.rows.map(function (r) {
        return "<small>" + esc(r.no) + "</small><b>" + esc(r.price) + "</b><span>" + esc(r.qty) + '</span><span class="dui-muted">' + (r.take ? "止盈 " + esc(r.take) : "") + "</span>";
      }).join("") + '<div class="is-foot dui-muted">' + esc(g.foot) + "</div></div>";
    }).join("") + "</div>";
  }

  /* 一买一卖配成一对，一对一行，先做的写前面。买绿卖红，挂着的那半边加粗。
     items: [{no, buy（先买）, from, to, qty, done（前一半已经成交）, both（两边都挂着，谁先到都行）}] */
  function orderPairs(items) {
    var leg = function (buy, price, on) { return '<span class="' + (buy ? "is-buy" : "is-sell") + (on ? " is-on" : "") + '">' + (buy ? "买 " : "卖 ") + "<b>" + esc(price) + "</b></span>"; };
    return '<div class="dui-orders is-pairs num">' + items.map(function (o) {
      return "<div" + (o.done ? ' class="is-done"' : "") + "><small>" + esc(o.no || "") + "</small>" + leg(o.buy, o.from, !o.done) + '<span class="dui-muted">' + (o.both ? "⇄" : "→") + "</span>" + leg(!o.buy, o.to, o.done || o.both) +
        "<span>" + esc(o.qty) + '</span><span class="' + (o.done ? "is-state" : "dui-muted") + '">' + (o.both ? "都等" : (o.done ? "已" : "等") + (o.buy ? "买" : "卖")) + "</span></div>";
    }).join("") + "</div>";
  }

  /* 手里的仓位：同方向合成一块，头一行是总数、均价、总赚亏，下面一笔一行。sets: [{long, qty, avg, net, pct, rows: [{price, qty, net, pct, at}]}] */
  function lotSets(sets) {
    var gain = function (v, p) { if (v == null) return "<b>—</b>"; v = Math.round(v); return '<b class="' + U.pnlCls(v) + '">' + (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toLocaleString("en-US") + "</b><small>" + (p == null ? "" : pct(p)) + "</small>"; };
    return '<div class="dui-lot-sets num">' + sets.map(function (g) {
      return '<div><div class="is-head"><b>' + (g.long ? "" : "−") + esc(g.qty) + '</b><span class="dui-muted">均价 ' + esc(g.avg) + "</span><span>" + gain(g.net, g.pct) + "</span></div>" + g.rows.map(function (r) {
        return "<span>" + esc(r.qty) + "</span><b>" + esc(r.price) + "</b><span>" + gain(r.net, r.pct) + "</span><small>" + esc(r.at) + "</small>";
      }).join("") + "</div>";
    }).join("") + "</div>";
  }

  /* 改前改后，一行一项。items: [{no, name, buy（买卖才给，true / false）, from, to, note}] */
  function changeRows(items) {
    return '<div class="dui-changes num">' + items.map(function (r) {
      return "<small>" + esc(r.no || "") + '</small><span class="' + (r.buy == null ? "" : r.buy ? "is-buy" : "is-sell") + '">' + esc(r.name) + '</span><span class="dui-muted">' + esc(r.from) + '</span><span class="dui-muted">→</span><b>' + esc(r.to) + '</b><span class="dui-warn-text">' + esc(r.note || "") + "</span>";
    }).join("") + "</div>";
  }

  /* 占比饼图加图例。items: [{label, pct（合计 100）, text, color}] */
  function pie(items) {
    var from = 0;
    var arcs = items.map(function (it) {
      var arc = '<circle r="25" cx="50" cy="50" fill="none" stroke="' + it.color + '" stroke-width="50" pathLength="100" stroke-dasharray="' + it.pct.toFixed(2) + ' 100" stroke-dashoffset="' + (-from).toFixed(2) + '" data-tip="' + U.esc(it.label + " " + it.text) + '"></circle>';
      from += it.pct;
      return arc;
    }).join("");
    var legend = items.map(function (it) { return "<span" + (it.cls ? ' class="' + it.cls + '"' : "") + '><i style="background:' + it.color + '"></i>' + U.esc(it.label) + "<b>" + U.esc(it.text) + "</b></span>"; }).join("");
    return '<div class="dui-pie num"><svg viewBox="0 0 100 100" role="img" aria-label="占比">' + arcs + '</svg><div class="dui-pie-leg">' + legend + "</div></div>";
  }

  /* 一段时间的净值。points：{day, value, base, note}，从旧到新，base 是投进去的钱。
     蓝线以下是本金；净值高出本金的部分是赚的，涂绿，低于本金的是亏的，涂红。big 画大图 */
  function valueLine(points, big) {
    var n = points.length, W = big ? 780 : 480, H = big ? 320 : 108, top = big ? 18 : 16, foot = big ? 30 : 36, low = H - foot;
    if (n < 2) return "";
    var vals = points.map(function (p) { return p.value; }), all = vals.concat(points.map(function (p) { return p.base; }));
    var min = Math.min.apply(null, all), max = Math.max.apply(null, all), span = max - min || 1;
    var x = function (i) { return i / (n - 1) * W; }, y = function (v) { return top + (max - v) / span * (low - top - (big ? 14 : 0)); };
    var at = function (px, py) { return px.toFixed(1) + "," + py.toFixed(1); };
    var money = function (v) { return "$" + Math.trunc(v).toLocaleString("en-US"); };
    var text = function (px, h, anchor, s) { return '<text x="' + px.toFixed(1) + '" y="' + h.toFixed(1) + '" text-anchor="' + anchor + '">' + U.esc(s) + "</text>"; };
    var edge = function (i) { return i < n / 4 ? "start" : i >= n * 3 / 4 ? "end" : "middle"; };
    var gain = ["", ""], line = ["", ""];
    function piece(x0, v0, b0, x1, v1, b1) {
      var k = v0 + v1 >= b0 + b1 ? 0 : 1;
      gain[k] += "M" + at(x0, y(v0)) + "L" + at(x1, y(v1)) + "L" + at(x1, y(b1)) + "L" + at(x0, y(b0)) + "Z";
      line[k] += "M" + at(x0, y(v0)) + "L" + at(x1, y(v1));
    }
    for (var s = 1; s < n; s++) {
      var a = points[s - 1], b = points[s], da = a.value - a.base, db = b.value - b.base;
      if (da * db >= 0) { piece(x(s - 1), a.value, a.base, x(s), b.value, b.base); continue; }
      var t = da / (da - db), cx = x(s - 1) + t / (n - 1) * W, cv = a.value + (b.value - a.value) * t;  // 中途穿过本金，从交点分两段
      piece(x(s - 1), a.value, a.base, cx, cv, cv);
      piece(cx, cv, cv, x(s), b.value, b.base);
    }
    var base = points.map(function (p, i) { return at(x(i), y(p.base)); }).join(" ");
    var iHi = vals.lastIndexOf(Math.max.apply(null, vals)), iLo = vals.lastIndexOf(Math.min.apply(null, vals));
    // 写在图上的金额，先写的优先，会压住别的就不写：开头、结尾、最高、最低；大图再写每次出入金后的本金
    var used = [], size = big ? 12 : 13;
    function mark(i, v, below, cls) {
      var s = money(v), w = s.length * size * 0.62, a = cls && x(i) + w < W ? "start" : edge(i), left = x(i) - (a === "end" ? w : a === "middle" ? w / 2 : 0), h = y(v) + (below ? size + (big ? 2 : 3) : -3);
      if (used.some(function (u) { return left < u[0] + u[2] && u[0] < left + w && Math.abs(h - u[1]) < size + 1; })) return "";
      used.push([left, h, w]);
      return text(x(i), h, a, s).replace("<text", "<text" + (cls || ""));
    }
    var marks = mark(0, vals[0], iLo === 0) + mark(n - 1, vals[n - 1], iLo === n - 1) + mark(iHi, vals[iHi]) + mark(iLo, vals[iLo], true);
    if (big) points.forEach(function (p, i) {
      if (!i || p.base === points[i - 1].base) return;
      for (var k = i; k < n - 1 && points[k + 1].base === p.base; k++);
      if (x(k) - x(i) > 40 || k === n - 1) marks += mark(i, p.base, points.slice(i, i + 12).some(function (q) { return q.value > q.base; }), ' class="is-base"');
    });
    return '<svg class="dui-vline num' + (big ? " is-big" : "") + '" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="净值走势">' +
      '<polygon points="' + at(0, low) + " " + base + " " + at(W, low) + '"></polygon>' +
      '<path class="fill up" d="' + gain[0] + '"></path><path class="fill down" d="' + gain[1] + '"></path><polyline points="' + base + '"></polyline>' +
      '<path class="up" d="' + line[0] + '"></path><path class="down" d="' + line[1] + '"></path>' +
      marks +
      text(0, H - 2, "start", points[0].day.slice(5)) + text(W, H - 2, "end", points[n - 1].day.slice(5)) +
      points.map(function (p, i) {
        var w = W / (n - 1), from = Math.max(0, x(i) - w / 2), won = Math.trunc(p.value - p.base);
        // 指到哪天，下面那行固定的字就换成哪天
        var say = (big ? p.day + "　净值 " : p.day.slice(5) + "　") + money(p.value) + (big ? "　本金 " + money(p.base) + "　盈亏 " : "　");
        return '<g><rect x="' + from.toFixed(1) + '" y="0" width="' + (Math.min(W, x(i) + w / 2) - from).toFixed(1) + '" height="' + H + '"></rect><circle cx="' + x(i).toFixed(1) + '" cy="' + y(p.value).toFixed(1) + '" r="' + (big ? 3 : 2.5) + '"></circle>' +
          '<text class="say" x="' + W / 2 + '" y="' + (H - 2) + '" text-anchor="middle">' + U.esc(say) + '<tspan class="' + (won < 0 ? "down" : "up") + '">' + (won < 0 ? "−" : "+") + money(Math.abs(won)) + "</tspan>" + (big && p.note ? U.esc("　" + p.note) : "") + "</text></g>";
      }).join("") + "</svg>";
  }

  /* 余量条，越满越安全。pct、warn 都是 0 到 100；warn 以下是红色警戒区 */
  function levelBar(pct, warn, tipText) {
    var w = Math.max(0, Math.min(100, pct));
    return '<span class="dui-level' + (pct <= warn ? " is-low" : "") + '"' + tip(tipText) + '><i style="width:' + w.toFixed(1) + '%"></i><u style="width:' + warn + '%"></u></span>';
  }

  /* 列固定、只调宽度的表头，给自己画表体的页面用 */
  function fixedHead(table, pageId, columns) {
    var DT = root.DeskTable, head = table && table.tHead, schema = { columns: columns };
    if (!DT || !DT.renderHeaderHtml || !head) return;
    var paint = function () { head.innerHTML = DT.renderHeaderHtml(columns, DT.getState(pageId, schema), null, { tableEl: table }); };
    paint();
    DT.bindHeaderInteractions(head, { pageId: pageId, schema: schema, fixedOrder: true, onChange: paint });
  }

  /* 列表编号：没领过号的行去后端领，领到再重画。keys 从旧到新 */
  var nos = {}, asked = {};
  function rowNo(kind, key) { return (nos[kind] && nos[kind][key]) || ""; }
  function loadRowNos(kind, keys, onReady) {
    var want = keys.filter(function (k) {
      var id = kind + "|" + k, fresh = k && !asked[id];
      asked[id] = 1;
      return fresh;
    }).slice(0, 5000);
    if (!want.length || !root.fetch) return;
    root.fetch("/api/row-numbers", {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": (root.DeskCore && root.DeskCore.csrfToken && root.DeskCore.csrfToken()) || "" },
      body: JSON.stringify({ kind: kind, keys: want })
    }).then(function (r) { return r.json(); }).then(function (d) {
      if (!d.ok) throw new Error(d.error);
      nos[kind] = Object.assign(nos[kind] || {}, d.numbers);
      onReady();
    }).catch(function () {
      root.setTimeout(function () { want.forEach(function (k) { delete asked[kind + "|" + k]; }); }, 30000);  // 过半分钟再试
    });
  }

  /* 确认类弹窗，规矩和下单核对窗一样：键盘不算，只有点确认才执行；ai 为真时标明并先锁一秒。
     opts：title、tag（标题旁的小标签，[字, 是不是真账户]）、bodyHtml、okLabel、warn（删除、恢复这类）、real（true 实盘蓝色、false 模拟灰色、不给就是普通的）、ai、check（返回不能确认的原因，框就不关）、hold（true 时确认按钮先点不了）、onOk。返回关闭函数，它的 hold(true / false) 随时锁上、放开确认按钮 */
  function confirm(opts) {
    var el = document.createElement("div"), held = !!opts.hold, reading = !!opts.ai, escId = "dui-confirm", core = root.DeskCore, no = 'data-dui-no="1" data-ai-exempt="pure-visual"';
    var old = document.getElementById(escId);
    if (old) old._close();
    function close() { el.remove(); core.popEsc(escId); }
    el.id = escId;
    el._close = close;
    el.innerHTML = U.modal({
      title: opts.title, headHtml: (opts.ai ? '<span class="otenv paper">AI 发起</span>' : "") + (opts.tag ? '<span class="otenv ' + (opts.tag[1] ? "paper" : "is-plain") + '">' + esc(opts.tag[0]) + "</span>" : ""), cls: (opts.cls || "is-confirm") + (opts.warn ? " is-warn" : "") + (opts.real == null ? "" : opts.real ? " is-live" : " is-sim"), maskAttr: 'data-dui-no="1"', closeAttr: no,
      bodyHtml: opts.bodyHtml,
      footerHtml: U.button({ label: "取消", attr: no }) + U.button({ label: opts.ai ? "请核对 (1s)" : opts.okLabel, primary: true, attr: 'data-dui-yes="1" data-ai-exempt="destructive"' + (held || reading ? " disabled" : "") })
    });
    el.addEventListener("click", function (ev) {
      var yes = ev.target.closest("[data-dui-yes]");
      if (!yes && !ev.target.closest("button[data-dui-no]") && !ev.target.hasAttribute("data-dui-no")) return;
      if (yes && !ev.detail) return core.toast("防误触：请用鼠标或触控点击确认", "warn");
      var wrong = yes && opts.check && opts.check();
      if (wrong) return core.toast(wrong, "warn");
      close();
      if (yes) opts.onOk();
    });
    document.body.appendChild(el);
    core.pushEsc(escId, close);
    var ok = el.querySelector("[data-dui-yes]");
    function lock() { ok.disabled = held || reading; }
    close.hold = function (on) { held = !!on; lock(); };
    (opts.ai || opts.warn || opts.real || held ? el.querySelector("button.dui-btn[data-dui-no]") : ok).focus();
    if (opts.ai) root.setTimeout(function () { reading = false; lock(); ok.textContent = opts.okLabel; }, 1000);
    return close;
  }

  /* ---------- 边输边选的下拉、时间框 ----------
     时间框：点开是整点半点，也能手填到分钟。opts: { id, value, attr, range() 返回 [从哪一刻往后排, 排到哪一刻为止, 现在选中的], onPick(ts) }；手填的自己听 input / change */
  function suggestList(rows) {
    return !rows.length ? "" : '<span class="dui-suggest-list">' + rows.map(function (r) {
      return '<button type="button" tabindex="-1" class="' + (r.on ? "is-on" : "") + '" ' + r.attr + ' data-ai-exempt="pure-visual"><b>' + esc(r.name) + '</b><span class="dui-muted">' + esc(r.note) + "</span></button>";
    }).join("") + "</span>";
  }
  var timeBoxes = {};
  function hm(ts) { var d = new Date(ts * 1000); return ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2); }
  function timeBox(opts) {
    timeBoxes[opts.id] = opts;
    return '<span class="dui-suggest is-time">' + U.input({ id: opts.id, value: opts.value, dataAttr: 'autocomplete="off" placeholder="21:30" ' + (opts.attr || "") }) + '<span id="' + opts.id + '-list"></span></span>';
  }
  /* 21:30、2130、9:05 都认；不对就返回空 */
  function parseTime(text) {
    var m = /^(\d{1,2})[:：]?(\d{2})$/.exec(text.trim());
    return m && m[1] < 24 && m[2] < 60 ? ("0" + m[1]).slice(-2) + ":" + m[2] : "";
  }
  function timeList(id, open) {
    var list = document.getElementById(id + "-list"), rows = [], range = open && timeBoxes[id].range();
    if (!list) return;
    if (open) for (var ts = Math.floor(range[0] / 1800) * 1800 + 1800; ts <= range[1]; ts += 1800) rows.push({ attr: 'data-dui-time="' + ts + '"', name: hm(ts), note: "", on: ts === range[2] });
    list.innerHTML = suggestList(rows);
    var on = open && list.querySelector(".is-on");
    if (on) on.parentElement.scrollTop = on.offsetTop - 80;
  }
  if (root.document && root.document.addEventListener) {
    document.addEventListener("click", function (ev) {
      var id = ev.target.id, row = ev.target.closest && ev.target.closest("[data-dui-time]");
      if (timeBoxes[id]) { ev.target.select(); timeList(id, true); }
      if (!row) return;
      id = row.closest(".is-time").querySelector("input").id;
      timeList(id, false);
      timeBoxes[id].onPick(Number(row.getAttribute("data-dui-time")));
    });
    ["change", "focusout"].forEach(function (name) { document.addEventListener(name, function (ev) { if (timeBoxes[ev.target.id]) timeList(ev.target.id, false); }); });
    document.addEventListener("mousedown", function (ev) { if (ev.target.closest && ev.target.closest(".dui-suggest-list")) ev.preventDefault(); });  // 焦点留在框里，点候选不会先收
  }

  /* 确认框里的主角：左边数量和代码、右边价格是大字，时间和策略是小字，footHtml 放最下面一行 */
  function heroCard(o) {
    return '<div class="ot-ticket-card"><div class="dlg-hero num"><div class="dlg-hero-l"><div class="dlg-hd-l"><span class="dlg-badge is-plain">' + esc(o.badge) + '</span><span class="dlg-sym">' + esc(o.symbol) + "</span></div>" +
      '<div class="dlg-hero-sub">' + o.subHtml + '</div></div><div class="dlg-hero-r"><div class="dlg-hero-amt">' + esc(o.amount) + '</div><div class="dlg-hero-sub">' + esc(o.note) + "</div></div></div>" +
      (o.footHtml ? '<div class="dui-hero-foot num">' + o.footHtml + "</div>" : "") + "</div>";
  }

  Object.assign(U, {
    confirm: confirm, suggestList: suggestList, timeBox: timeBox, parseTime: parseTime, hm: hm, heroCard: heroCard, switcher: switcher, rangeBar: rangeBar, kvCard: kvCard,
    priceLevels: priceLevels, fitColumn: fitColumn, fixedHead: fixedHead, tradePairs: tradePairs, pct: pct, orderRows: orderRows, orderPairs: orderPairs, orderSets: orderSets, lotSets: lotSets, changeRows: changeRows, pie: pie, valueLine: valueLine, levelBar: levelBar, rowNo: rowNo, loadRowNos: loadRowNos
  });
})(typeof window !== "undefined" ? window : globalThis);
