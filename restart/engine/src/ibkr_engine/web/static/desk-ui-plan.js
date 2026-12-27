/* DeskUI 扩展（ADR-0019）：两行页头、左右开关、位置条、价位图、名值卡片、列宽贴合。全局规则，别的列表也用这里的。 */
(function (root) {
  "use strict";
  var U = root.DeskUI;
  if (!U) return;
  var esc = U.esc;

  function tip(text) { return text ? ' data-tip="' + esc(text) + '"' : ""; }

  /* 第一行：页名、条数 … 设置值、按钮；第二行：筛选 … 搜索、列。哪页用不到就空着，位置不变。 */
  function pageHead(opts) {
    var o = opts || {};
    return U.topPanel([
      '<h1 class="dui-page-title">' + esc(o.title) + "</h1>" +
        (o.count == null ? "" : '<span class="dui-muted" data-tip="总条数">' + esc(o.count) + "</span>") +
        '<div class="dui-spacer">' + (o.metaHtml || "") + (o.actionsHtml || "") + "</div>",
      (o.filtersHtml || "") + '<div class="dui-spacer">' + (o.toolsHtml || "") + "</div>"
    ]);
  }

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
    var left = fmt(max).length * 8.4 + 10, right = W - (o.wideTag ? 62 : 52), used = [], svg = "";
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

  /* 双击列边线，列宽贴合内容 */
  var lastPress = { key: "", at: 0 };
  function bindFitColumns(theadId, pageId, schema, onChange) {
    var thead = document.getElementById(theadId), DT = root.DeskTable;
    if (!thead || !DT || !DT.setState) return;
    // 自己数两次按下，不用 dblclick：拖列宽会吞掉鼠标事件，松开时表头也会重画，dblclick 落不到这里
    thead.addEventListener("pointerdown", function (ev) {
      if (!ev.target.classList.contains("rz")) return;
      var pressed = ev.target.closest("th[data-k]").getAttribute("data-k"), twice = lastPress.key === pressed && Date.now() - lastPress.at < 400;
      lastPress = { key: twice ? "" : pressed, at: Date.now() };
      if (!twice) return;
      ev.preventDefault();
      ev.stopPropagation();
      var th = ev.target.closest("th[data-k]"), key = th.getAttribute("data-k"), most = 0;
      thead.closest("table").querySelectorAll('[data-k="' + key + '"]').forEach(function (el) {
        var range = document.createRange();
        range.selectNodeContents(el);
        if (el.lastElementChild && el.lastElementChild.classList.contains("rz")) range.setEndBefore(el.lastElementChild);
        most = Math.max(most, range.getBoundingClientRect().width);
      });
      var widths = Object.assign({}, DT.getState(pageId, schema).widths);
      widths[key] = Math.max(44, Math.min(520, Math.ceil(most) + 22));
      DT.setState(pageId, { widths: widths }, schema);
      onChange();
    }, true);
  }

  Object.assign(U, {
    pageHead: pageHead, switcher: switcher, rangeBar: rangeBar, kvCard: kvCard,
    priceLevels: priceLevels, bindFitColumns: bindFitColumns
  });
})(typeof window !== "undefined" ? window : globalThis);
