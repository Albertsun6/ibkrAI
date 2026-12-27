/* 个股右边详情的长桥版式。只拼已经拿到的行情和财务缓存。
   没有来源的格子是 --，不填样例数字。 */
(function (root, factory) {
  var api = factory();
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (root) root.DeskLongbridge = api;
})(typeof window !== "undefined" ? window : globalThis, function () {
  "use strict";

  function newsOn() { return typeof window === "undefined" || !window.featureOn || window.featureOn("news"); }
  var TABS = newsOn() ? ["行情", "资讯", "简况"] : ["行情", "简况"];
  var QUOTE_CFG_KEY = "desk.quoteFields.v1";
  var QUOTE_ORDER_KEY = "desk.quoteFieldsOrder.v1";
  var QUOTE_FIELD_CATALOG = [
    { k: "今开", def: true },
    { k: "最高", def: true },
    { k: "最低", def: true },
    { k: "昨收", def: true },
    { k: "成交量", def: true },
    { k: "成交额", def: true },
    { k: "换手率", def: true },
    { k: "振幅", def: true },
    { k: "量比", def: true },
    { k: "委比", def: true },
    { k: "总市值", def: true },
    { k: "总股本", def: true },
    { k: "52 周高", def: true },
    { k: "52 周低", def: true },
    { k: "市盈率(TTM)", def: true },
    { k: "市净率", def: true },
    { k: "每股收益(TTM)", def: false },
    { k: "每股净资产", def: false },
    { k: "股息率(TTM)", def: false }
  ];
  var DEFAULT_QUOTE_FIELDS = QUOTE_FIELD_CATALOG.filter(function (f) { return f.def; }).map(function (f) { return f.k; });
  var QUOTE_ROWS = [
    ["今开", "最高"],
    ["最低", "昨收"],
    ["成交量", "成交额"],
    ["换手率", "振幅"],
    ["量比", "委比"],
    ["总市值", "总股本"],
    ["52 周高", "52 周低"],
    ["市盈率(TTM)", "市净率"]
  ];
  var FIN_ROWS = ["营业收入", "营业收入同比", "净利润", "净利润同比", "每股收益", "每股净资产", "毛利率", "净利率", "净资产收益率"];
  var PROFILE_KEYS = ["公司名称", "英文名", "行业", "总部", "CEO", "主交易所", "公司介绍"];
  var _lastFactsCtx = null;
  var _cfgOpen = false;
  var _dragFieldKey = "";

  function _validFieldSet() {
    var set = {};
    QUOTE_FIELD_CATALOG.forEach(function (f) { set[f.k] = 1; });
    return set;
  }

  function _dedupValid(keys) {
    var valid = _validFieldSet();
    var seen = {};
    var out = [];
    (Array.isArray(keys) ? keys : []).forEach(function (k) {
      if (valid[k] && !seen[k]) {
        seen[k] = 1;
        out.push(k);
      }
    });
    return out;
  }

  function _completeOrder(orderKeys) {
    var out = _dedupValid(orderKeys);
    var seen = {};
    out.forEach(function (k) { seen[k] = 1; });
    QUOTE_FIELD_CATALOG.forEach(function (f) {
      if (!seen[f.k]) {
        seen[f.k] = 1;
        out.push(f.k);
      }
    });
    return out;
  }

  function getQuoteFieldConfig() {
    try {
      if (typeof localStorage !== "undefined") {
        var raw = localStorage.getItem(QUOTE_CFG_KEY);
        if (raw) {
          var arr = JSON.parse(raw);
          var filtered = _dedupValid(arr);
          if (filtered.length) return filtered;
        }
      }
    } catch (_e) {}
    return DEFAULT_QUOTE_FIELDS.slice();
  }

  function getQuoteFieldOrder() {
    try {
      if (typeof localStorage !== "undefined") {
        var raw = localStorage.getItem(QUOTE_ORDER_KEY);
        if (raw) {
          var arr = JSON.parse(raw);
          var filtered = _dedupValid(arr);
          if (filtered.length) return _completeOrder(filtered);
        }
      }
    } catch (_e) {}
    return _completeOrder(getQuoteFieldConfig());
  }

  function setQuoteFieldConfig(keys) {
    var next = _dedupValid(keys);
    if (!next.length) next = DEFAULT_QUOTE_FIELDS.slice();
    try {
      if (typeof localStorage !== "undefined") localStorage.setItem(QUOTE_CFG_KEY, JSON.stringify(next));
    } catch (_e) {}
    return next;
  }

  function setQuoteFieldOrder(orderKeys) {
    var nextOrder = _completeOrder(orderKeys);
    try {
      if (typeof localStorage !== "undefined") localStorage.setItem(QUOTE_ORDER_KEY, JSON.stringify(nextOrder));
    } catch (_e) {}
    var activeSet = {};
    getQuoteFieldConfig().forEach(function (k) { activeSet[k] = 1; });
    var nextActive = nextOrder.filter(function (k) { return !!activeSet[k]; });
    setQuoteFieldConfig(nextActive);
    return nextOrder;
  }

  function moveQuoteField(key, delta) {
    var order = getQuoteFieldOrder();
    var idx = order.indexOf(key);
    var dir = Number(delta) || 0;
    var target = idx + dir;
    if (idx < 0 || !dir || target < 0 || target >= order.length) return order;
    var item = order.splice(idx, 1)[0];
    order.splice(target, 0, item);
    return setQuoteFieldOrder(order);
  }

  function reorderQuoteField(fromKey, toKey) {
    var order = getQuoteFieldOrder();
    var fromIdx = order.indexOf(fromKey);
    var toIdx = order.indexOf(toKey);
    if (fromIdx < 0 || toIdx < 0 || fromIdx === toIdx) return order;
    var item = order.splice(fromIdx, 1)[0];
    var nextToIdx = order.indexOf(toKey);
    order.splice(nextToIdx, 0, item);
    return setQuoteFieldOrder(order);
  }

  function resetQuoteFieldConfig() {
    try {
      if (typeof localStorage !== "undefined") {
        localStorage.removeItem(QUOTE_CFG_KEY);
        localStorage.removeItem(QUOTE_ORDER_KEY);
      }
    } catch (_e) {}
    return DEFAULT_QUOTE_FIELDS.slice();
  }

  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function num(value) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.num) {
      return window.DeskCore.num(value);
    }
    if (value == null || value === "" || isNaN(Number(value))) return null;
    var n = Number(value);
    if (!isFinite(n)) return null;
    return n;
  }

  function fmtNum(value, digits) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.fmtFixed) {
      return window.DeskCore.fmtFixed(value, digits);
    }
    var n = num(value);
    if (n == null) return "--";
    return n.toFixed(digits);
  }

  function fVol(value, suffix) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.fmtVol) {
      return window.DeskCore.fmtVol(value, suffix);
    }
    var n = num(value);
    if (n == null) return "--";
    var body;
    var abs = Math.abs(n);
    if (abs >= 1e8) body = (n / 1e8).toFixed(2) + " 亿";
    else if (abs >= 1e4) body = (n / 1e4).toFixed(2) + " 万";
    else body = String(Math.round(n));
    return suffix ? body + suffix : body;
  }

  function tone(value) {
    var n = num(value);
    if (n == null || n === 0) return "";
    return n > 0 ? "up" : "down";
  }

  function fmtEps(value) {
    var n = num(value);
    if (n == null) return "--";
    return n.toFixed(Math.abs(n) >= 1 ? 2 : 4);
  }

  function signedPct(value) {
    var n = num(value);
    if (n == null) return "--";
    var rounded = Math.round(n * 100) / 100;
    if (rounded === 0) return "0.00%";
    return (rounded > 0 ? "+" : "-") + Math.abs(rounded).toFixed(2) + "%";
  }

  function cell(label, value, cls) {
    if (!label) return '<span class="k"></span><span class="v"></span>';
    return '<span class="k">' + esc(label) + '</span><span class="v' + (cls ? " " + cls : "") + '">' + esc(value) + "</span>";
  }

  function quoteValues(quote, metrics) {
    quote = quote || {};
    metrics = metrics || {};
    var prev = num(quote.prev);
    var open = num(quote.open);
    var high = num(quote.high);
    var low = num(quote.low);
    var vol = num(quote.vol);
    var shares = num(metrics.shares);
    var avg = num(metrics.avg_vol);
    var last = num(quote.last);
    var mcap = num(metrics.mcap);
    var bidSz = num(quote.bid_size);
    var askSz = num(quote.ask_size);
    var eps = num(metrics.eps);
    var pe = num(metrics.pe);
    var out = {};

    function vsPrev(n) {
      if (n == null || prev == null) return "";
      return tone(n - prev);
    }

    out["今开"] = { text: fmtNum(open, 2), cls: vsPrev(open) };
    out["最高"] = { text: fmtNum(high, 2), cls: vsPrev(high) };
    out["最低"] = { text: fmtNum(low, 2), cls: vsPrev(low) };
    out["昨收"] = { text: fmtNum(prev, 2), cls: "" };
    out["52 周高"] = { text: fmtNum(metrics.high52, 2), cls: num(metrics.high52) == null ? "" : "up" };
    out["52 周低"] = { text: fmtNum(metrics.low52, 2), cls: num(metrics.low52) == null ? "" : "down" };
    out["每手"] = { text: "--", cls: "" };
    out["货币"] = { text: "USD", cls: "" };
    out["成交量"] = { text: vol == null ? "--" : fVol(vol, ""), cls: "" };
    out["成交额"] = { text: num(quote.amt) == null ? "--" : fVol(quote.amt, ""), cls: "" };
    var cap = mcap;
    if ((cap == null || cap <= 0) && last != null && last > 0 && shares != null && shares > 0) cap = last * shares;
    out["总市值"] = { text: cap == null || cap <= 0 ? "--" : fVol(cap, ""), cls: "" };
    out["总股本"] = { text: shares == null || shares <= 0 ? "--" : fVol(shares, ""), cls: "" };
    /* 成交额按现价乘成交量估算，除回去还是现价，不是成交均价。 */
    out["平均价"] = { text: "--", cls: "" };
    var vr = vol != null && avg != null && avg > 0 ? vol / avg : null;
    out["量比"] = { text: vr == null ? "--" : vr.toFixed(2), cls: "" };
    var wei = bidSz != null && askSz != null && bidSz > 0 && askSz > 0 ? (bidSz - askSz) / (bidSz + askSz) * 100 : null;
    out["委比"] = { text: signedPct(wei), cls: tone(wei) };
    out["股息(TTM)"] = { text: "--", cls: "" };
    out["每股收益(TTM)"] = { text: fmtEps(eps), cls: tone(eps) };
    out["每股收益(动)"] = { text: "--", cls: "" };
    out["每股收益(静)"] = { text: "--", cls: "" };
    out["每股净资产"] = { text: fmtNum(metrics.bps, 2), cls: "" };
    var turn = vol != null && shares != null && shares > 0 ? vol / shares * 100 : null;
    out["换手率"] = { text: turn == null ? "--" : turn.toFixed(2) + "%", cls: "" };
    var amp = high != null && low != null && prev != null && prev > 0 ? (high - low) / prev * 100 : null;
    out["振幅"] = { text: amp == null ? "--" : amp.toFixed(2) + "%", cls: "" };
    var dy = num(metrics.dy);
    out["股息率(TTM)"] = { text: dy == null || dy < 0 ? "--" : dy.toFixed(2) + "%", cls: "" };
    var peText = "--";
    var peCls = "";
    if (pe != null && pe > 0) peText = pe.toFixed(2);
    else if (eps != null && eps < 0) {
      peText = "亏损";
      peCls = "down";
    }
    out["市盈率(TTM)"] = { text: peText, cls: peCls };
    out["市盈率(动)"] = { text: "--", cls: "" };
    out["市盈率(静)"] = { text: "--", cls: "" };
    var pb = num(metrics.pb);
    out["市净率"] = { text: pb == null || pb <= 0 ? "--" : pb.toFixed(2), cls: "" };
    return out;
  }

  function infoLine(label, value, trail) {
    return '<div class="lb-line"><span class="k">' + esc(label) + '</span><span class="v">' + esc(value) + '</span><span class="t">' + esc(trail) + "</span></div>";
  }

  function factsHtml(ctx) {
    ctx = ctx || {};
    _lastFactsCtx = ctx;
    var map = quoteValues(ctx.quote, ctx.metrics);
    var active = getQuoteFieldConfig();
    var activeSet = {};
    active.forEach(function (k) { activeSet[k] = 1; });
    var ordered = active.slice();
    if (ordered.length % 2 === 1) ordered.push("");
    var cells = ordered.map(function (label) {
      if (!label) return cell("", "", "");
      var item = map[label] || { text: "--", cls: "" };
      return cell(label, item.text, item.cls);
    }).join("");
    var allOrder = getQuoteFieldOrder();
    var cfgItems = allOrder.map(function (key, idx) {
      var chk = activeSet[key] ? " checked" : "";
      var upDis = idx === 0 ? " disabled" : "";
      var dnDis = idx === allOrder.length - 1 ? " disabled" : "";
      return '<div class="qg-cfg-row" draggable="true" data-qg-row="' + esc(key) + '">' +
        '<span class="qg-cfg-grip" title="拖动调整顺序" aria-hidden="true">⋮⋮</span>' +
        '<label class="qg-cfg-item"><input type="checkbox" data-qg-field="' + esc(key) + '"' + chk + '><span>' + esc(key) + "</span></label>" +
        '<span class="qg-cfg-acts">' +
          '<button type="button" class="qg-cfg-mv" data-qg-move="up" data-qg-key="' + esc(key) + '" title="上移"' + upDis + ">↑</button>" +
          '<button type="button" class="qg-cfg-mv" data-qg-move="down" data-qg-key="' + esc(key) + '" title="下移"' + dnDis + ">↓</button>" +
        "</span>" +
      "</div>";
    }).join("");
    return '<div class="qg-hd">' +
      '<span class="qg-ttl">核心指标</span>' +
      '<button type="button" class="qg-cfg-btn' + (_cfgOpen ? " on" : "") + '" data-qg-cfg-toggle="1" aria-expanded="' + (_cfgOpen ? "true" : "false") + '">⚙ 字段 (' + active.length + ")</button>" +
      "</div>" +
      '<div class="qg-cfg-pop"' + (_cfgOpen ? "" : " hidden") + '>' +
        '<div class="qg-cfg-top"><span title="勾选显示，拖拽或点 ↑↓ 调整顺序">展示与排序</span><button type="button" class="qg-cfg-rst" data-qg-reset="1">恢复默认</button></div>' +
        '<div class="qg-cfg-grid">' + cfgItems + "</div>" +
      "</div>" +
      '<div class="qg-lb num">' + cells + "</div>";
  }

  function _repaintMountedFacts() {
    if (typeof document === "undefined" || !_lastFactsCtx) return;
    var html = factsHtml(_lastFactsCtx);
    ["desk-detail-facts", "s-detail-facts"].forEach(function (id) {
      var el = document.getElementById(id);
      if (el && el.innerHTML) {
        var prevGrid = el.querySelector ? el.querySelector(".qg-cfg-grid") : null;
        var prevScroll = prevGrid ? prevGrid.scrollTop : 0;
        el.innerHTML = html;
        if (prevScroll > 0 && el.querySelector) {
          var nextGrid = el.querySelector(".qg-cfg-grid");
          if (nextGrid) nextGrid.scrollTop = prevScroll;
        }
      }
    });
  }

  function _clearDragClasses() {
    _dragFieldKey = "";
    if (typeof document === "undefined" || !document.querySelectorAll) return;
    document.querySelectorAll(".qg-cfg-row.is-dragging, .qg-cfg-row.is-drop-over").forEach(function (n) {
      n.classList.remove("is-dragging", "is-drop-over");
    });
  }

  if (typeof document !== "undefined" && document.addEventListener && !document._qgCfgBound) {
    document._qgCfgBound = true;
    document.addEventListener("click", function (ev) {
      var tgl = ev.target && ev.target.closest ? ev.target.closest("[data-qg-cfg-toggle]") : null;
      if (tgl) {
        ev.preventDefault();
        _cfgOpen = !_cfgOpen;
        _repaintMountedFacts();
        return;
      }
      var mv = ev.target && ev.target.closest ? ev.target.closest("[data-qg-move]") : null;
      if (mv) {
        ev.preventDefault();
        var mKey = mv.getAttribute("data-qg-key");
        var dir = mv.getAttribute("data-qg-move") === "up" ? -1 : 1;
        if (mKey) {
          moveQuoteField(mKey, dir);
          _repaintMountedFacts();
        }
        return;
      }
      var rst = ev.target && ev.target.closest ? ev.target.closest("[data-qg-reset]") : null;
      if (rst) {
        ev.preventDefault();
        resetQuoteFieldConfig();
        _repaintMountedFacts();
      }
    });
    document.addEventListener("change", function (ev) {
      var cb = ev.target && ev.target.closest ? ev.target.closest("[data-qg-field]") : null;
      if (!cb) return;
      var key = cb.getAttribute("data-qg-field");
      if (!key) return;
      var cur = getQuoteFieldConfig();
      var activeSet = {};
      cur.forEach(function (k) { activeSet[k] = 1; });
      if (cb.checked) activeSet[key] = 1;
      else delete activeSet[key];
      var next = getQuoteFieldOrder().filter(function (k) { return !!activeSet[k]; });
      if (!next.length) {
        cb.checked = true;
        return;
      }
      setQuoteFieldConfig(next);
      _repaintMountedFacts();
    });
    document.addEventListener("dragstart", function (ev) {
      var row = ev.target && ev.target.closest ? ev.target.closest("[data-qg-row]") : null;
      if (!row) return;
      _dragFieldKey = row.getAttribute("data-qg-row") || "";
      if (!_dragFieldKey) return;
      if (row.classList) row.classList.add("is-dragging");
      try {
        if (ev.dataTransfer) {
          ev.dataTransfer.effectAllowed = "move";
          ev.dataTransfer.setData("text/plain", _dragFieldKey);
        }
      } catch (_e) {}
    });
    document.addEventListener("dragover", function (ev) {
      if (!_dragFieldKey) return;
      var row = ev.target && ev.target.closest ? ev.target.closest("[data-qg-row]") : null;
      if (!row) return;
      ev.preventDefault();
      if (ev.dataTransfer) {
        try { ev.dataTransfer.dropEffect = "move"; } catch (_e) {}
      }
      if (document.querySelectorAll) {
        document.querySelectorAll(".qg-cfg-row.is-drop-over").forEach(function (n) {
          if (n !== row) n.classList.remove("is-drop-over");
        });
      }
      var targetKey = row.getAttribute("data-qg-row") || "";
      var orderNow = getQuoteFieldOrder();
      var srcIdx = orderNow.indexOf(_dragFieldKey);
      var dstIdx = orderNow.indexOf(targetKey);
      if (row.classList && targetKey && targetKey !== _dragFieldKey && !(srcIdx >= 0 && dstIdx === srcIdx + 1)) {
        row.classList.add("is-drop-over");
      }
    });
    document.addEventListener("dragleave", function (ev) {
      var row = ev.target && ev.target.closest ? ev.target.closest("[data-qg-row]") : null;
      if (row && row.classList && (!ev.relatedTarget || !row.contains(ev.relatedTarget))) {
        row.classList.remove("is-drop-over");
      }
    });
    document.addEventListener("drop", function (ev) {
      if (!_dragFieldKey) return;
      var row = ev.target && ev.target.closest ? ev.target.closest("[data-qg-row]") : null;
      var srcKey = _dragFieldKey;
      var targetKey = row ? (row.getAttribute("data-qg-row") || "") : "";
      _clearDragClasses();
      if (!row || !targetKey || targetKey === srcKey) return;
      ev.preventDefault();
      reorderQuoteField(srcKey, targetKey);
      _repaintMountedFacts();
    });
    document.addEventListener("dragend", _clearDragClasses);
  }

  function sessionHtml(quote, session) {
    quote = quote || {};
    session = session || {};
    var clock = session.et ? String(session.et) + " 美东" : "--";
    if (quote.stale || session.stale) {
      return '<div class="dsess"><span class="num">' + esc(clock) + "</span></div>";
    }
    var label = session.closed
      ? (session.label || "已休市") + (quote.label && quote.label !== session.label && quote.label === "收盘" ? " · 收盘" : "")
      : (quote.label || session.label || "--");
    return '<div class="dsess"><span class="ss">' + esc(label) + '</span><span class="num">' + esc(clock) + "</span></div>";
  }

  function buySell(quote) {
    var bid = num(quote && quote.bid_size);
    var ask = num(quote && quote.ask_size);
    if (bid != null && ask != null && bid > 0 && ask > 0) {
      var bp = bid / (bid + ask) * 100;
      return '<div class="bs" style="--b:' + bp.toFixed(2) + '%"><span class="b">买盘 ' + bp.toFixed(2) +
        '%</span><span class="s">卖盘 ' + (100 - bp).toFixed(2) + "%</span></div>";
    }
    return '<div class="bs lb-bs-empty"><span class="b">买盘 --</span><span class="s">卖盘 --</span></div>';
  }

  function bbo(quote) {
    quote = quote || {};
    var bidSz = num(quote.bid_size) == null ? "--" : String(quote.bid_size);
    var askSz = num(quote.ask_size) == null ? "--" : String(quote.ask_size);
    return '<div class="lb-bbo num"><span class="tg tg-bid">BBO</span><span class="up">' + esc(fmtNum(quote.bid, 2)) +
      '</span><span class="q">' + esc(bidSz) + '</span><span class="mid">' + esc(fmtNum(quote.last, 2)) +
      '</span><span class="tg tg-ask">BBO</span><span class="down">' + esc(fmtNum(quote.ask, 2)) + '</span><span class="q">' + esc(askSz) + "</span></div>";
  }

  function fmtAmt(value) {
    var n = num(value);
    if (n == null) return "--";
    var sign = n < 0 ? "-" : "";
    var abs = Math.abs(n);
    if (abs >= 1e8) return sign + (abs / 1e8).toFixed(2) + " 亿";
    if (abs >= 1e4) return sign + (abs / 1e4).toFixed(2) + " 万";
    return sign + abs.toFixed(2);
  }

  function validBookTicks(ctx) {
    if (!ctx || !ctx.book || !ctx.book.available) return [];
    var sym = String(ctx.symbol || "").trim().toUpperCase();
    var bookSym = String(ctx.book.symbol || "").trim().toUpperCase();
    if (!sym || bookSym !== sym) return [];
    return (ctx.book.ticks || []).filter(function (row) {
      return row && num(row.px) > 0 && num(row.q) > 0;
    });
  }

  function tapeHtml(ctx) {
    var list = validBookTicks(ctx);
    var sym = String((ctx && ctx.symbol) || "").trim().toUpperCase();
    var headNote = (ctx && ctx.book && ctx.book.ticks && list.length)
      ? '<span class="lb-sub">' + esc(sym) + " 正股</span>"
      : "";
    var head = '<div class="lb-sec" title="B：主动买盘（≥卖一） · S：主动卖盘（≤买一） · N：价差中点中性 · 非：非常规/碎股">逐笔成交' + headNote + "</div>";
    if (!list.length) {
      var hasBook = !!(ctx && ctx.book);
      var matchedBook = hasBook && String(ctx.book.symbol || "").trim().toUpperCase() === sym;
      var isClosed = !!(ctx && ctx.session && ctx.session.closed) ||
        (typeof document !== "undefined" && document.documentElement && document.documentElement.getAttribute && document.documentElement.getAttribute("data-market-closed") === "1");
      var reason = "";
      if (isClosed) {
        reason = (matchedBook && ctx.book.reason) ? ctx.book.reason : "已休市，暂无实时逐笔";
      } else if (matchedBook) {
        reason = ctx.book.reason || ((ctx.book.pending || matchedBook) ? "实时逐笔已就绪，等待新成交..." : "");
      }
      var hint = reason ? '<div class="lb-tape-hint">' + esc(reason) + "</div>" : "";
      return head + '<div class="lb-tape-box" data-lb-tape-box="1"><div class="lb-tape lb-tape-empty"><div class="lb-tape-col"><span>--</span></div></div>' + hint + "</div>";
    }
    var dirTips = {
      B: "B：主动买盘（成交价 ≥ 卖一，计入流入）",
      S: "S：主动卖盘（成交价 ≤ 买一，计入流出）",
      N: "N：价差中点或中性成交（不偏多空）"
    };
    var rows = list.slice(0, 16).map(function (item) {
      var dir = String(item.dir || "N").toUpperCase();
      var cls = dir === "B" ? "up" : (dir === "S" ? "down" : "");
      var tag = dir === "B" ? "B" : (dir === "S" ? "S" : (item.ex || "N"));
      var tip = dirTips[dir] || dirTips.N;
      if (item.regular === false) { tag = "非"; tip = "非：非常规/碎股打印（不计入常规资金流）"; }
      var qNum = Number(item.q);
      var qTxt = Math.abs(qNum - Math.round(qNum)) < 1e-4 ? String(Math.round(qNum)) : qNum.toFixed(2);
      return '<div class="lb-tape-col num" title="' + esc(tip) + '">' +
        '<span class="t">' + esc(item.t || "--") + "</span>" +
        '<span class="' + cls + '">' + esc(fmtNum(item.px, 2)) + "</span>" +
        "<span>" + esc(qTxt) + "</span>" +
        '<span class="' + cls + '">' + esc(tag) + "</span></div>";
    }).join("");
    return head + '<div class="lb-tape-box" data-lb-tape-box="1"><div class="lb-tape lb-tape-rows">' + rows + "</div></div>";
  }

  function flowHtml(ctx) {
    var sym = String((ctx && ctx.symbol) || "").trim().toUpperCase();
    var bookObj = ctx && ctx.book ? ctx.book : null;
    var bookSym = String((bookObj && bookObj.symbol) || "").trim().toUpperCase();
    var bkFlow = bookObj && bookObj.flow && (!bookSym || bookSym === sym) && Number(bookObj.flow.count || 0) > 0
      ? bookObj.flow
      : null;
    var buyAmt = 0, sellAmt = 0, neuAmt = 0, sampleBadge = "";
    if (bkFlow) {
      buyAmt = Number(bkFlow.buy_amt || 0);
      sellAmt = Number(bkFlow.sell_amt || 0);
      neuAmt = Number(bkFlow.neu_amt || 0);
      var sinceTxt = bkFlow.since ? " · " + esc(bkFlow.since) + " 起" : "";
      var gapTxt = bkFlow.has_gap ? "（含切股断档）" : "";
      sampleBadge = '<span class="lb-sub" title="后端按美东交易日持续累计，切股保留；新鲜双边盘口价差中点归中性">今日累计 ' + esc(bkFlow.count) + " 笔" + sinceTxt + gapTxt + "</span>";
    } else {
      var list = validBookTicks(ctx);
      if (!list.length) {
        return '<div class="lb-sec">成交统计</div><div class="lb-flow"><div class="lb-ring"><span>--</span></div>' +
          '<div class="lb-flow-k"><span>流入</span><b>--</b></div><div class="lb-flow-k"><span>流出</span><b>--</b></div>' +
          '<div class="lb-flow-k"><span>中性</span><b>--</b></div><div class="lb-flow-k"><span>净流出</span><b>--</b></div></div>';
      }
      var latestDay = "";
      for (var i = 0; i < list.length; i++) {
        if (list[i].day) { latestDay = String(list[i].day); break; }
      }
      var regularRows = list.filter(function (item) {
        if (item.regular === false) return false;
        if (latestDay && item.day && String(item.day) !== latestDay) return false;
        return true;
      });
      if (!regularRows.length) {
        return '<div class="lb-sec">成交统计</div><div class="lb-flow"><div class="lb-ring"><span>--</span></div>' +
          '<div class="lb-flow-k"><span>流入</span><b>--</b></div><div class="lb-flow-k"><span>流出</span><b>--</b></div>' +
          '<div class="lb-flow-k"><span>中性</span><b>--</b></div><div class="lb-flow-k"><span>净流出</span><b>--</b></div></div>';
      }
      var startClock = regularRows[regularRows.length - 1].t || "";
      regularRows.forEach(function (item) {
        var turn = Number(item.px) * Number(item.q);
        var dir = String(item.dir || "N").toUpperCase();
        if (dir === "B") buyAmt += turn;
        else if (dir === "S") sellAmt += turn;
        else neuAmt += turn;
      });
      sampleBadge = '<span class="lb-sub">近 ' + regularRows.length + " 笔" + (startClock ? " · " + esc(startClock) + " 起" : "") + "</span>";
    }
    var bsTot = buyAmt + sellAmt;
    var ringPct = bsTot > 0 ? Math.round((buyAmt / bsTot) * 100) : null;
    var netAmt = buyAmt - sellAmt;
    var netLabel = netAmt > 0 ? "净流入" : "净流出";
    var netShown = netAmt > 0 ? netAmt : Math.abs(netAmt);
    var netCls = netAmt > 0 ? "up" : (netAmt < 0 ? "down" : "");
    var ringStyle = ringPct != null ? ' style="--ring-b:' + ringPct + '%"' : "";
    return '<div class="lb-sec">成交统计' + sampleBadge + '</div><div class="lb-flow">' +
      '<div class="lb-ring' + (ringPct != null ? " has" : "") + '"' + ringStyle + "><span>" + (ringPct != null ? ringPct + "%" : "--") + "</span></div>" +
      '<div class="lb-flow-k"><span>流入</span><b class="num up">' + esc(fmtAmt(buyAmt)) + "</b></div>" +
      '<div class="lb-flow-k"><span>流出</span><b class="num down">' + esc(fmtAmt(sellAmt)) + "</b></div>" +
      '<div class="lb-flow-k"><span>中性</span><b class="num">' + esc(fmtAmt(neuAmt)) + "</b></div>" +
      '<div class="lb-flow-k"><span>' + netLabel + '</span><b class="num ' + netCls + '">' + esc(fmtAmt(netShown)) + "</b></div></div>";
  }

  function srSigmaHtml(ctx) {
    ctx = ctx || {};
    var detail = ctx.stockDetail || null;
    var tl = detail && detail.analysis && detail.analysis.today_levels ? detail.analysis.today_levels : null;
    var q = ctx.quote || {};
    var livePx = num(q.last);
    var anchor = tl ? num(tl.anchor_price) : null;
    var sigma = tl ? num(tl.sigma) : null;
    var zVal = (livePx != null && anchor != null && sigma != null && sigma > 0)
      ? ((livePx - anchor) / sigma)
      : (tl ? num(tl.z_score) : null);
    var subText = sigma != null
      ? "日σ " + fmtNum(sigma, 2) + (tl.sigma_pct != null ? " (±" + fmtNum(tl.sigma_pct, 1) + "%)" : "") + (zVal != null ? " · " + (zVal >= 0 ? "+" : "") + zVal.toFixed(2) + "σ" : "")
      : "--";
    var tip = (tl && tl.sigma_source_zh) ? tl.sigma_source_zh : "按昨收与期权 IV / 历史波动率计算今日 σ 波动带与支撑阻力位";
    var head = '<div class="lb-sec lb-sec-row"><span>支撑阻力 · σ 波动带</span><span class="lb-sub num" title="' + esc(tip) + '">' + esc(subText) + "</span></div>";
    var ladder = (tl && Array.isArray(tl.ladder)) ? tl.ladder : [];
    if (!ladder.length) {
      return head + '<div class="lb-sr-wrap"><div class="lb-sub">--</div></div>';
    }
    var curPx = livePx != null && livePx > 0 ? livePx : (num(tl.last_price) || anchor);
    var keepTags = { "+2σ": 1, "+1σ": 1, "-1σ": 1, "-2σ": 1, "R2": 1, "R1": 1, "P": 1, "S1": 1, "S2": 1, "昨高": 1, "昨低": 1, "现价": 1 };
    var prioMap = { "+1σ": 90, "-1σ": 90, "+2σ": 85, "-2σ": 85, "昨高": 80, "昨低": 80, "P": 75, "R1": 70, "S1": 70, "R2": 60, "S2": 60 };
    var filtered = ladder.filter(function (lv) { return lv && (keepTags[lv.tag] || lv.kind === "current"); });
    if (!filtered.length) filtered = ladder.slice(0, 7);
    var curItem = null;
    var above = [];
    var below = [];
    filtered.forEach(function (lv) {
      var isCur = lv.kind === "current" || lv.tag === "现价";
      var px = isCur && curPx != null ? curPx : num(lv.price);
      if (px == null || !isFinite(px)) return;
      if (isCur) {
        if (!curItem) curItem = { tag: "现价", label: lv.label || "当前实时/参考价", kind: "current", px: px, dist: 0, prio: 100 };
        return;
      }
      var dist = (curPx != null && curPx > 0) ? ((px / curPx - 1) * 100) : num(lv.dist_pct);
      var dynKind = (curPx != null && curPx > 0)
        ? (px > curPx + 1e-6 ? "resistance" : (px < curPx - 1e-6 ? "support" : "pivot"))
        : (lv.kind || "pivot");
      var entry = { tag: lv.tag, label: lv.label || "", kind: dynKind, px: px, dist: dist, prio: prioMap[lv.tag] || 50 };
      if (curPx != null && curPx > 0) {
        if (px > curPx + 1e-6) above.push(entry);
        else below.push(entry);
      } else if (dynKind === "resistance") {
        above.push(entry);
      } else {
        below.push(entry);
      }
    });
    if (!curItem && curPx != null && curPx > 0) {
      curItem = { tag: "现价", label: "当前实时/参考价", kind: "current", px: curPx, dist: 0, prio: 100 };
    }
    above.sort(function (a, b) { return a.px - b.px; });
    below.sort(function (a, b) { return b.px - a.px; });
    function dedupeNear(list) {
      var out = [];
      list.forEach(function (it) {
        var prev = out.length ? out[out.length - 1] : null;
        if (prev && curPx != null && curPx > 0 && Math.abs(it.px - prev.px) / curPx < 0.0015) {
          var keep = it.prio > prev.prio ? it : prev;
          var drop = keep === it ? prev : it;
          var nextLbl = keep.label || "";
          if (drop.tag && nextLbl.indexOf(drop.tag) < 0) nextLbl = nextLbl ? (nextLbl + " · " + drop.tag) : drop.tag;
          out[out.length - 1] = Object.assign({}, keep, { label: nextLbl });
          return;
        }
        out.push(it);
      });
      return out;
    }
    var mAbove = dedupeNear(above);
    var mBelow = dedupeNear(below);
    var maxSide = curItem ? 3 : 4;
    var maxTotal = curItem ? 6 : 7;
    var takeA = mAbove.slice(0, maxSide);
    var takeB = mBelow.slice(0, maxSide);
    if (takeA.length < maxSide && mBelow.length > takeB.length) {
      takeB = mBelow.slice(0, Math.min(mBelow.length, maxTotal - takeA.length));
    } else if (takeB.length < maxSide && mAbove.length > takeA.length) {
      takeA = mAbove.slice(0, Math.min(mAbove.length, maxTotal - takeB.length));
    }
    var items = takeA.concat(curItem ? [curItem] : [], takeB).sort(function (a, b) {
      if (Math.abs(b.px - a.px) > 1e-6) return b.px - a.px;
      var ra = a.kind === "resistance" ? 2 : (a.kind === "current" ? 1 : 0);
      var rb = b.kind === "resistance" ? 2 : (b.kind === "current" ? 1 : 0);
      return rb - ra;
    });
    var rowsHtml = items.map(function (lv) {
      var isCur = lv.kind === "current";
      var pCls = lv.kind === "resistance" ? "down" : (lv.kind === "support" ? "up" : "");
      var dTxt = isCur ? "当前" : signedPct(lv.dist);
      return '<tr class="' + (isCur ? "is-cur" : "") + '"><td><span class="lb-sr-badge">' + esc(lv.tag) + "</span></td><td>" +
        esc(lv.label || "") + '</td><td class="r ' + pCls + '"><b>' + esc(fmtNum(lv.px, 2)) + '</b></td><td class="r muted">' + esc(dTxt) + "</td></tr>";
    }).join("");
    return head + '<div class="lb-sr-wrap"><table class="lb-sr-tbl num"><tbody>' + rowsHtml + "</tbody></table></div>";
  }

  function greeksHtml(ctx) {
    ctx = ctx || {};
    var sym = String(ctx.symbol || "").trim().toUpperCase().replace(/ /g, ".");
    var list = Array.isArray(ctx.positions) ? ctx.positions : [];
    var optRows = list.filter(function (p) {
      if (!p || p.is_total) return false;
      var st = String(p.sec_type || "").toUpperCase();
      var isOpt = st === "OPT" || st === "FOP" || !!(p.right || p.expiry || Number(p.strike || 0) > 0);
      if (!isOpt) return false;
      var ps = String(p.symbol || "").trim().toUpperCase().replace(/ /g, ".");
      return ps === sym;
    });
    var sums = { delta: 0, gamma: 0, theta: 0, vega: 0 };
    var has = { delta: false, gamma: false, theta: false, vega: false };
    optRows.forEach(function (p) {
      var qty = Number(p.qty || 0);
      var mult = Number(p.multiplier || 100) || 100;
      ["delta", "gamma", "theta", "vega"].forEach(function (k) {
        var v = num(p[k]);
        if (v != null) {
          sums[k] += v * qty * mult;
          has[k] = true;
        }
      });
    });
    function fmtG(k, suffix) {
      if (!has[k]) return "--";
      var v = sums[k];
      var s = v > 0 ? "+" : "";
      return s + (Math.abs(v) >= 1 ? v.toFixed(2) : v.toFixed(4).replace(/0+$/, "").replace(/\.$/, "")) + (suffix || "");
    }
    var sub = optRows.length ? (optRows.length + " 腿期权") : "无期权持仓";
    return '<div class="lb-sec lb-sec-row"><span>期权 Greeks</span><span class="lb-sub" title="组合希腊值 = 单张 Greek × 持仓张数 × 合约乘数">' + esc(sub) + "</span></div>" +
      '<div class="lb-gk-strip num">' +
        '<div class="lb-gk-cell"><span class="lb-gk-k">Delta</span><span class="lb-gk-v">' + esc(fmtG("delta")) + "</span></div>" +
        '<div class="lb-gk-cell"><span class="lb-gk-k">Gamma</span><span class="lb-gk-v">' + esc(fmtG("gamma")) + "</span></div>" +
        '<div class="lb-gk-cell is-theta" title="组合每日时间衰减"><span class="lb-gk-k">Theta</span><span class="lb-gk-v">' + esc(fmtG("theta", "/日")) + "</span></div>" +
        '<div class="lb-gk-cell"><span class="lb-gk-k">Vega</span><span class="lb-gk-v">' + esc(fmtG("vega")) + "</span></div>" +
      "</div>";
  }

  function importantNewsHtml(items) {
    if (!newsOn()) return "";
    var list = Array.isArray(items) ? items : [];
    var ranked = [];
    list.forEach(function (it) {
      if (!it) return;
      var st = (typeof window !== "undefined" && window.DeskAnalysis && window.DeskAnalysis.classifyNewsSentiment)
        ? window.DeskAnalysis.classifyNewsSentiment(it)
        : { code: "neutral", label: "中性", icon: "●", cls: "neut" };
      if (st.code === "neutral") return;
      var imp = !!(it.analysis && it.analysis.important);
      ranked.push({ it: it, st: st, imp: imp });
    });
    ranked.sort(function (a, b) { return (b.imp ? 1 : 0) - (a.imp ? 1 : 0); });
    var top = ranked.slice(0, 2);
    var head = '<div class="lb-sec lb-sec-row"><span>重要资讯</span><span class="lb-sub">利好/利空</span></div>';
    if (!top.length) {
      return head + '<div class="lb-imp-list"><div class="lb-sub">暂无重要利好/利空资讯</div></div>';
    }
    var body = top.map(function (entry) {
      var it = entry.it, st = entry.st;
      var title = it.title_zh || it.title || "--";
      var when = it.published_at ? String(it.published_at).replace("T", " ").slice(11, 16) : "";
      var href = it.url && /^https?:\/\//.test(String(it.url)) ? String(it.url) : "";
      var ttlHtml = href
        ? '<a class="lb-imp-ttl" href="' + esc(href) + '" target="_blank" rel="noopener noreferrer" title="' + esc(title) + '">' + esc(title) + "</a>"
        : '<span class="lb-imp-ttl" title="' + esc(title) + '">' + esc(title) + "</span>";
      return '<div class="lb-imp-row"><span class="lb-imp-tag ' + esc(st.cls) + '">' + esc(st.icon + " " + st.label) + "</span>" +
        ttlHtml + (when ? '<span class="lb-imp-tm num">' + esc(when) + "</span>" : "") + "</div>";
    }).join("");
    return head + '<div class="lb-imp-list">' + body + "</div>";
  }

  function compactProfileHtml(symbol, fields) {
    var sym = String(symbol || "").trim().toUpperCase();
    var by = {};
    (fields || []).forEach(function (row) {
      if (row && row.k && filled(row.v)) by[row.k] = row.v;
    });
    var keys = ["公司名称", "行业", "总部", "CEO", "主交易所"];
    var kv = keys.map(function (k) {
      return '<span class="k">' + esc(k) + '</span><span class="v">' + esc(filled(by[k]) ? by[k] : "--") + "</span>";
    }).join("");
    var desc = filled(by["公司介绍"]) ? '<div class="lb-sub" style="margin-top:6px;line-height:1.45">' + esc(String(by["公司介绍"]).slice(0, 160)) + "</div>" : "";
    return '<div class="lb-sec lb-sec-row"><span>简况</span><a class="lb-prof-link" href="#stock/' + esc(encodeURIComponent(sym)) + '">个股详情 →</a></div>' +
      '<div class="lb-prof-wrap"><div class="qg-lb num">' + kv + "</div>" + desc + "</div>";
  }

  function marketHtml(ctx) {
    ctx = ctx || {};
    return buySell(ctx.quote) + bbo(ctx.quote) + tapeHtml(ctx) + flowHtml(ctx);
  }

  function techStripHtml(ctx) {
    if (typeof window !== "undefined" && window.DeskTech && window.DeskTech.renderInspectorTechStrip) {
      return window.DeskTech.renderInspectorTechStrip(ctx);
    }
    return "";
  }

  function isBodyInMultiChartMode(bodyEl) {
    if (typeof document === "undefined" || !document.getElementById) return false;
    var booksSlot = document.getElementById("books-detail-slot");
    var inBooks = !!(booksSlot && bodyEl && booksSlot.contains && booksSlot.contains(bodyEl));
    var gv = document.getElementById(inBooks ? "books-gridview" : "gridview");
    return !!(gv && gv.classList && gv.classList.contains("on"));
  }

  function techCtx(ctx, bodyEl) {
    var bid = bodyEl && bodyEl.id ? String(bodyEl.id) : "";
    if (bid === "s-detail-body") return Object.assign({}, ctx, { followActiveTf: true });
    if (bid === "desk-detail-body") return Object.assign({}, ctx, { followActiveTf: isBodyInMultiChartMode(bodyEl) });
    return ctx;
  }

  function quoteStreamHtml(ctx, extra) {
    ctx = ctx || {};
    extra = extra || {};
    return '<div data-lb-slot="tech">' + techStripHtml(ctx) + "</div>" +
      '<div data-lb-slot="sr">' + srSigmaHtml(ctx) + "</div>" +
      '<div data-lb-slot="greeks">' + greeksHtml(ctx) + "</div>" +
      '<div data-lb-slot="bbo">' + buySell(ctx.quote) + bbo(ctx.quote) + "</div>" +
      '<div data-lb-slot="tape">' + tapeHtml(ctx) + "</div>" +
      '<div data-lb-slot="flow">' + flowHtml(ctx) + "</div>" +
      '<div data-lb-slot="news">' + importantNewsHtml(extra.newsItems) + "</div>" +
      '<div data-lb-slot="profile">' + compactProfileHtml(ctx.symbol, extra.profileFields) + "</div>";
  }

  function patchQuoteStream(bodyEl, ctx, opts) {
    if (!bodyEl || !ctx) return;
    opts = opts || {};
    var sym = String(ctx.symbol || "").trim().toUpperCase();
    var hasSlots = !!(bodyEl.querySelector && bodyEl.querySelector('[data-lb-slot="flow"]'));
    var sameSym = bodyEl.getAttribute && bodyEl.getAttribute("data-lb-sym") === sym;
    var tCtx = techCtx(ctx, bodyEl);
    if (!hasSlots || !sameSym) {
      if (bodyEl.setAttribute) bodyEl.setAttribute("data-lb-sym", sym);
      bodyEl.innerHTML = quoteStreamHtml(tCtx, opts);
      return;
    }
    var slots = opts.slots || ["tech", "sr", "greeks", "bbo", "tape", "flow"];
    function setSlot(name, html) {
      var node = bodyEl.querySelector('[data-lb-slot="' + name + '"]');
      if (!node || node.innerHTML === html) return;
      if (name === "tape") {
        var box = node.querySelector('[data-lb-tape-box="1"]');
        var prevTop = box ? (box.scrollTop || 0) : 0;
        node.innerHTML = html;
        if (prevTop > 4) {
          var nextBox = node.querySelector('[data-lb-tape-box="1"]');
          if (nextBox) nextBox.scrollTop = prevTop;
        }
        return;
      }
      node.innerHTML = html;
    }
    slots.forEach(function (name) {
      if (name === "tech") setSlot("tech", techStripHtml(tCtx));
      else if (name === "sr") setSlot("sr", srSigmaHtml(ctx));
      else if (name === "greeks") setSlot("greeks", greeksHtml(ctx));
      else if (name === "bbo") setSlot("bbo", buySell(ctx.quote) + bbo(ctx.quote));
      else if (name === "tape") setSlot("tape", tapeHtml(ctx));
      else if (name === "flow") setSlot("flow", flowHtml(ctx));
      else if (name === "news" && opts.newsItems !== undefined) setSlot("news", importantNewsHtml(opts.newsItems));
      else if (name === "profile" && opts.profileFields !== undefined) setSlot("profile", compactProfileHtml(sym, opts.profileFields));
    });
  }

  function financeHtml() {
    var head = '<div class="lb-fin-row lb-fin-h"><span>报告期</span><span>--</span><span>--</span><span>--</span></div>';
    var rows = FIN_ROWS.map(function (label) {
      return '<div class="lb-fin-row"><span class="k">' + esc(label) + "</span><span>--</span><span>--</span><span>--</span></div>";
    }).join("");
    return '<div class="lb-sec">主要指标</div><div class="lb-fin">' + head + rows + "</div>";
  }

  function filled(value) {
    return !(value == null || value === "" || value === "—" || value === "--");
  }

  function profileHtml(fields) {
    var by = {};
    (fields || []).forEach(function (row) {
      if (!row || !row.k || !filled(row.v)) return;
      by[row.k] = row.v;
    });
    var rows = PROFILE_KEYS.map(function (key) {
      var value = filled(by[key]) ? by[key] : "--";
      var cls = key === "公司介绍" ? "v long" : "v";
      return '<span class="k">' + esc(key) + '</span><span class="' + cls + '">' + esc(value) + "</span>";
    }).join("");
    return '<div class="qg-lb qg-prof num">' + rows + '</div><div class="lb-sec">股东</div><div class="lb-fin lb-hold">' +
      '<div class="lb-fin-row lb-fin-h"><span>股东名称</span><span>持股数</span><span>持股比例</span></div>' +
      '<div class="lb-fin-row"><span>--</span><span>--</span><span>--</span></div></div>';
  }

  function newsHtml(items) {
    var list = items || [];
    if (!list.length) return '<div class="ni"><div class="nt">--</div></div>';
    return list.map(function (item) {
      item = item || {};
      var title = item.title_zh || item.title || "--";
      var when = item.published_at ? String(item.published_at).replace("T", " ").slice(0, 16) : "";
      var meta = [item.source || "", when].filter(Boolean).join(" · ");
      var href = item.url && /^https?:\/\//.test(String(item.url)) ? String(item.url) : "";
      var titleHtml = href ? '<a href="' + esc(href) + '" rel="noopener noreferrer">' + esc(title) + "</a>" : esc(title);
      return '<div class="ni"><div class="nt">' + titleHtml + "</div>" + (meta ? '<div class="nm">' + esc(meta) + "</div>" : "") + "</div>";
    }).join("");
  }

  function tabButtons(active) {
    if (TABS.indexOf(active) < 0) active = TABS[0];
    return TABS.map(function (name) {
      return '<button type="button" class="dtab' + (name === active ? " on" : "") + '" data-t="' + name + '">' + name + "</button>";
    }).join("");
  }

  function tabsHtml(active) {
    return '<div class="dtabs">' + tabButtons(active) + "</div>";
  }

  function tabHtml(name, ctx, extra) {
    extra = extra || {};
    if (name === "行情") return marketHtml(ctx);
    if (name === "财务") return financeHtml();
    if (name === "简况") return profileHtml(extra.fields);
    if (name === "资讯") return newsHtml(extra.items);
    return "";
  }

  return {
    TABS: TABS,
    QUOTE_ROWS: QUOTE_ROWS,
    QUOTE_FIELD_CATALOG: QUOTE_FIELD_CATALOG,
    DEFAULT_QUOTE_FIELDS: DEFAULT_QUOTE_FIELDS,
    FIN_ROWS: FIN_ROWS,
    PROFILE_KEYS: PROFILE_KEYS,
    getQuoteFieldConfig: getQuoteFieldConfig,
    setQuoteFieldConfig: setQuoteFieldConfig,
    getQuoteFieldOrder: getQuoteFieldOrder,
    setQuoteFieldOrder: setQuoteFieldOrder,
    moveQuoteField: moveQuoteField,
    reorderQuoteField: reorderQuoteField,
    resetQuoteFieldConfig: resetQuoteFieldConfig,
    factsHtml: factsHtml,
    sessionHtml: sessionHtml,
    marketHtml: marketHtml,
    srSigmaHtml: srSigmaHtml,
    greeksHtml: greeksHtml,
    importantNewsHtml: importantNewsHtml,
    compactProfileHtml: compactProfileHtml,
    quoteStreamHtml: quoteStreamHtml,
    patchQuoteStream: patchQuoteStream,
    financeHtml: financeHtml,
    profileHtml: profileHtml,
    newsHtml: newsHtml,
    tabButtons: tabButtons,
    tabsHtml: tabsHtml,
    tabHtml: tabHtml
  };
});
