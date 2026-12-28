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
     levels: [{ p, kind: "stop"|"sell"|"buy"|"grid", qty, tag }]，排在前面的先写字，写不下的只画线。 */
  function priceLevels(opts) {
    var o = opts, W = o.width, H = o.height, last = o.last, fmt = function (v) { return v.toFixed(2); };
    var ps = o.levels.map(function (l) { return l.p; });
    var min = Math.min.apply(null, ps), max = Math.max.apply(null, ps), pad = (max - min) * 0.03;
    // 现价跑出图时，标签停在图边上
    var shown = last == null ? null : Math.max(min - pad, Math.min(max + pad, last));
    var top = shown == null ? max : Math.max(max, shown), bottom = shown == null ? min : Math.min(min, shown);
    var y = function (v) { return 12 + (top - v) / (top - bottom) * (H - 24); };
    var tagLen = Math.max.apply(null, o.levels.map(function (l) { return (l.tag || "").length; }));
    var left = fmt(max).length * 8.4 + 10, right = W - Math.max(52, tagLen * 14 + 12), used = [], svg = "";
    o.levels.forEach(function (l) {
      var Y = y(l.p), room = !used.some(function (u) { return Math.abs(u - Y) < 15; });
      if (room) used.push(Y);
      svg += '<g class="is-' + l.kind + '"><line x1="' + (left + 4) + '" x2="' + (right - 4) + '" y1="' + Y.toFixed(1) + '" y2="' + Y.toFixed(1) + '"/>' +
        (room ? '<text x="0" y="' + (Y + 5).toFixed(1) + '">' + fmt(l.p) + "</text>" +
          '<text class="is-end" x="' + W + '" y="' + (Y + 5).toFixed(1) + '">' + esc(l.qty ? l.qty.toLocaleString("en-US") : l.tag || "") + "</text>" : "") + "</g>";
    });
    if (shown != null) {
      var tw = fmt(last).length * 8.5 + 10, cx = right - tw - 14, Yp = y(shown);
      var pts = (o.points || []).concat(last), step = (cx - left - 8) / Math.max(1, pts.length - 1), id = o.id + "-clip";
      svg += '<clipPath id="' + id + '"><rect x="' + left + '" y="0" width="' + (W - left) + '" height="' + H + '"/></clipPath>' +
        '<polyline clip-path="url(#' + id + ')" points="' + pts.map(function (v, i) {
          return (left + 8 + step * i).toFixed(1) + "," + y(i === pts.length - 1 ? shown : v).toFixed(1);
        }).join(" ") + '"/><circle cx="' + cx + '" cy="' + Yp.toFixed(1) + '" r="4"/>' +
        '<rect class="dui-levels-tag" x="' + (cx + 7) + '" y="' + (Yp - 11).toFixed(1) + '" width="' + tw + '" height="22" rx="4"/>' +
        '<text class="dui-levels-last" x="' + (cx + 7 + tw / 2) + '" y="' + (Yp + 5).toFixed(1) + '">' + fmt(last) + "</text>";
    }
    return '<svg class="dui-levels" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' + esc(o.label || "价位图") + '">' + svg + "</svg>";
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

  /* 一买一卖放一个框：先做的在上、后做的在下，右边股数和赚亏。items: [{no, side（1 先买 / -1 先卖）, qty, net, note, open, openAt, close, closeAt}] */
  function tradePairs(items) {
    var line = function (buy, price, at, right) {
      return '<div><span class="' + (buy ? "is-buy" : "is-sell") + '">' + (buy ? "买" : "卖") + "</span><b>" + esc(price) + '</b><span class="dui-muted">' + esc(at) + "</span><span>" + right + "</span></div>";
    };
    return '<div class="dui-trades num">' + items.map(function (t) {
      var net = Math.round(t.net);
      return '<div class="dui-trade"><small>' + esc(t.no) + (t.note ? "<br>" + esc(t.note) : "") + "</small><div>" +
        line(t.side > 0, t.open, t.openAt, t.qty.toLocaleString("en-US")) +
        line(t.side < 0, t.close, t.closeAt, '<b class="' + U.pnlCls(net) + '">' + (net > 0 ? "+" : net < 0 ? "−" : "") + Math.abs(net).toLocaleString("en-US") + "</b>") + "</div></div>";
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
    var legend = items.map(function (it) { return '<span><i style="background:' + it.color + '"></i>' + U.esc(it.label) + "<b>" + U.esc(it.text) + "</b></span>"; }).join("");
    return '<div class="dui-pie num"><svg viewBox="0 0 100 100" role="img" aria-label="占比">' + arcs + '</svg><div class="dui-pie-leg">' + legend + "</div></div>";
  }

  /* 小走势线。values 从旧到新；marks 是要画竖线的位置（第几个点） */
  function spark(values, tipText, marks) {
    if (values.length < 2) return "";
    var lo = Math.min.apply(null, values), span = Math.max.apply(null, values) - lo || 1, last = values.length - 1;
    var pts = values.map(function (v, i) { return (i / last * 100).toFixed(1) + "," + (22 - (v - lo) / span * 20).toFixed(1); }).join(" ");
    return '<svg class="dui-spark ' + (values[last] >= values[0] ? "up" : "down") + '" viewBox="0 0 100 24" preserveAspectRatio="none" role="img" aria-label="走势"' + tip(tipText) + '>' +
      (marks || []).map(function (i) { var x = (i / last * 100).toFixed(1); return '<line x1="' + x + '" x2="' + x + '" y1="0" y2="24"></line>'; }).join("") +
      '<polyline points="' + pts + '"></polyline></svg>';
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
     opts：title、tag（标题旁的小标签，[字, 是不是真账户]）、bodyHtml、okLabel、warn（删除、恢复这类）、ai、onOk。返回关闭函数 */
  function confirm(opts) {
    var el = document.createElement("div"), escId = "dui-confirm", core = root.DeskCore, no = 'data-dui-no="1" data-ai-exempt="pure-visual"';
    var old = document.getElementById(escId);
    if (old) old._close();
    function close() { el.remove(); core.popEsc(escId); }
    el.id = escId;
    el._close = close;
    el.innerHTML = U.modal({
      title: opts.title, headHtml: (opts.ai ? '<span class="otenv paper">AI 发起</span>' : "") + (opts.tag ? '<span class="otenv ' + (opts.tag[1] ? "paper" : "is-plain") + '">' + esc(opts.tag[0]) + "</span>" : ""), cls: "is-confirm" + (opts.warn ? " is-warn" : ""), maskAttr: 'data-dui-no="1"', closeAttr: no,
      bodyHtml: opts.bodyHtml,
      footerHtml: U.button({ label: "取消", attr: no }) + U.button({ label: opts.ai ? "请核对 (1s)" : opts.okLabel, primary: true, attr: 'data-dui-yes="1" data-ai-exempt="destructive"' + (opts.ai ? " disabled" : "") })
    });
    el.addEventListener("click", function (ev) {
      var yes = ev.target.closest("[data-dui-yes]");
      if (!yes && !ev.target.closest("button[data-dui-no]") && !ev.target.hasAttribute("data-dui-no")) return;
      if (yes && !ev.detail) return core.toast("防误触：请用鼠标或触控点击确认", "warn");
      close();
      if (yes) opts.onOk();
    });
    document.body.appendChild(el);
    core.pushEsc(escId, close);
    var ok = el.querySelector("[data-dui-yes]");
    (opts.ai || opts.warn ? el.querySelector("button.dui-btn[data-dui-no]") : ok).focus();
    if (opts.ai) root.setTimeout(function () { ok.disabled = false; ok.textContent = opts.okLabel; }, 1000);
    return close;
  }

  /* 确认框里的主角：左边数量和代码、右边价格是大字，时间和策略是小字，footHtml 放最下面一行 */
  function heroCard(o) {
    return '<div class="ot-ticket-card"><div class="dlg-hero num"><div class="dlg-hero-l"><div class="dlg-hd-l"><span class="dlg-badge is-plain">' + esc(o.badge) + '</span><span class="dlg-sym">' + esc(o.symbol) + "</span></div>" +
      '<div class="dlg-hero-sub">' + o.subHtml + '</div></div><div class="dlg-hero-r"><div class="dlg-hero-amt">' + esc(o.amount) + '</div><div class="dlg-hero-sub">' + esc(o.note) + "</div></div></div>" +
      (o.footHtml ? '<div class="dui-hero-foot num">' + o.footHtml + "</div>" : "") + "</div>";
  }

  Object.assign(U, {
    confirm: confirm, heroCard: heroCard, switcher: switcher, rangeBar: rangeBar, kvCard: kvCard,
    priceLevels: priceLevels, fitColumn: fitColumn, fixedHead: fixedHead, tradePairs: tradePairs, pie: pie, spark: spark, levelBar: levelBar, rowNo: rowNo, loadRowNos: loadRowNos
  });
})(typeof window !== "undefined" ? window : globalThis);
