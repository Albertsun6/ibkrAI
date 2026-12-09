/* 个股右边详情的长桥版式。只拼已经拿到的行情和财务缓存。
   没有来源的格子是 --，不填样例数字。 */
(function (root, factory) {
  var api = factory();
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (root) root.DeskLongbridge = api;
})(typeof window !== "undefined" ? window : globalThis, function () {
  "use strict";

  var TABS = ["行情", "资讯", "简况"];
  var QUOTE_CFG_KEY = "desk.quoteFields.v1";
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

  function _validFieldSet() {
    var set = {};
    QUOTE_FIELD_CATALOG.forEach(function (f) { set[f.k] = 1; });
    return set;
  }

  function getQuoteFieldConfig() {
    try {
      if (typeof localStorage !== "undefined") {
        var raw = localStorage.getItem(QUOTE_CFG_KEY);
        if (raw) {
          var arr = JSON.parse(raw);
          if (Array.isArray(arr) && arr.length) {
            var valid = _validFieldSet();
            var filtered = arr.filter(function (k) { return valid[k]; });
            if (filtered.length) return filtered;
          }
        }
      }
    } catch (_e) {}
    return DEFAULT_QUOTE_FIELDS.slice();
  }

  function setQuoteFieldConfig(keys) {
    var valid = _validFieldSet();
    var next = (Array.isArray(keys) ? keys : []).filter(function (k) { return valid[k]; });
    if (!next.length) next = DEFAULT_QUOTE_FIELDS.slice();
    try {
      if (typeof localStorage !== "undefined") localStorage.setItem(QUOTE_CFG_KEY, JSON.stringify(next));
    } catch (_e) {}
    return next;
  }

  function resetQuoteFieldConfig() {
    try {
      if (typeof localStorage !== "undefined") localStorage.removeItem(QUOTE_CFG_KEY);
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
    var ordered = QUOTE_FIELD_CATALOG.filter(function (f) { return activeSet[f.k]; }).map(function (f) { return f.k; });
    if (ordered.length % 2 === 1) ordered.push("");
    var cells = ordered.map(function (label) {
      if (!label) return cell("", "", "");
      var item = map[label] || { text: "--", cls: "" };
      return cell(label, item.text, item.cls);
    }).join("");
    var cfgItems = QUOTE_FIELD_CATALOG.map(function (f) {
      var chk = activeSet[f.k] ? " checked" : "";
      return '<label class="qg-cfg-item"><input type="checkbox" data-qg-field="' + esc(f.k) + '"' + chk + '><span>' + esc(f.k) + "</span></label>";
    }).join("");
    return '<div class="qg-hd">' +
      '<span class="qg-ttl">核心指标</span>' +
      '<button type="button" class="qg-cfg-btn' + (_cfgOpen ? " on" : "") + '" data-qg-cfg-toggle="1" aria-expanded="' + (_cfgOpen ? "true" : "false") + '">⚙ 字段 (' + active.length + ")</button>" +
      "</div>" +
      '<div class="qg-cfg-pop"' + (_cfgOpen ? "" : " hidden") + '>' +
        '<div class="qg-cfg-top"><span>展示字段</span><button type="button" class="qg-cfg-rst" data-qg-reset="1">恢复默认</button></div>' +
        '<div class="qg-cfg-grid">' + cfgItems + "</div>" +
      "</div>" +
      '<div class="qg-lb num">' + cells + "</div>";
  }

  function _repaintMountedFacts() {
    if (typeof document === "undefined" || !_lastFactsCtx) return;
    var html = factsHtml(_lastFactsCtx);
    ["desk-detail-facts", "s-detail-facts"].forEach(function (id) {
      var el = document.getElementById(id);
      if (el && el.innerHTML) el.innerHTML = html;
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
      if (cb.checked) {
        if (cur.indexOf(key) < 0) cur.push(key);
      } else {
        cur = cur.filter(function (k) { return k !== key; });
      }
      if (!cur.length) {
        cb.checked = true;
        return;
      }
      setQuoteFieldConfig(cur);
      _repaintMountedFacts();
    });
  }

  function sessionHtml(quote, session) {
    quote = quote || {};
    session = session || {};
    var clock = session.et ? String(session.et) + " 美东" : "--";
    if (quote.stale || session.stale) {
      return '<div class="dsess"><span class="num">' + esc(clock) + "</span></div>";
    }
    var label = quote.label || session.label || "--";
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
    if (!list.length) {
      var hasBook = !!(ctx && ctx.book);
      var matchedBook = hasBook && String(ctx.book.symbol || "").trim().toUpperCase() === sym;
      var reason = matchedBook
        ? (ctx.book.reason || ((ctx.book.pending || matchedBook) ? "实时逐笔已就绪，等待新成交..." : ""))
        : "";
      var hint = reason ? '<div class="lb-tape-hint">' + esc(reason) + "</div>" : "";
      return '<div class="lb-sec">逐笔成交' + headNote + '</div><div class="lb-tape lb-tape-empty"><div class="lb-tape-col"><span>--</span></div></div>' + hint;
    }
    var rows = list.slice(0, 16).map(function (item) {
      var dir = String(item.dir || "N").toUpperCase();
      var cls = dir === "B" ? "up" : (dir === "S" ? "down" : "");
      var tag = dir === "B" ? "B" : (dir === "S" ? "S" : (item.ex || "-"));
      if (item.regular === false) tag = "非";
      var qNum = Number(item.q);
      var qTxt = Math.abs(qNum - Math.round(qNum)) < 1e-4 ? String(Math.round(qNum)) : qNum.toFixed(2);
      return '<div class="lb-tape-col num">' +
        '<span class="t">' + esc(item.t || "--") + "</span>" +
        '<span class="' + cls + '">' + esc(fmtNum(item.px, 2)) + "</span>" +
        '<span>' + esc(qTxt) + "</span>" +
        '<span class="' + cls + '">' + esc(tag) + "</span></div>";
    }).join("");
    return '<div class="lb-sec">逐笔成交' + headNote + '</div><div class="lb-tape lb-tape-rows">' + rows + "</div>";
  }

  function flowHtml(ctx) {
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
    var buyAmt = 0;
    var sellAmt = 0;
    var neuAmt = 0;
    var startClock = regularRows[regularRows.length - 1].t || "";
    regularRows.forEach(function (item) {
      var turn = Number(item.px) * Number(item.q);
      var dir = String(item.dir || "N").toUpperCase();
      if (dir === "B") buyAmt += turn;
      else if (dir === "S") sellAmt += turn;
      else neuAmt += turn;
    });
    var bsTot = buyAmt + sellAmt;
    var ringPct = bsTot > 0 ? Math.round((buyAmt / bsTot) * 100) : null;
    var netAmt = buyAmt - sellAmt;
    var netLabel = netAmt > 0 ? "净流入" : "净流出";
    var netShown = netAmt > 0 ? netAmt : Math.abs(netAmt);
    var netCls = netAmt > 0 ? "up" : (netAmt < 0 ? "down" : "");
    var sampleBadge = '<span class="lb-sub">近 ' + regularRows.length + " 笔" + (startClock ? " · " + esc(startClock) + " 起" : "") + "</span>";
    var ringStyle = ringPct != null ? ' style="--ring-b:' + ringPct + '%"' : "";
    return '<div class="lb-sec">成交统计' + sampleBadge + '</div><div class="lb-flow">' +
      '<div class="lb-ring' + (ringPct != null ? " has" : "") + '"' + ringStyle + "><span>" + (ringPct != null ? ringPct + "%" : "--") + "</span></div>" +
      '<div class="lb-flow-k"><span>流入</span><b class="num up">' + esc(fmtAmt(buyAmt)) + "</b></div>" +
      '<div class="lb-flow-k"><span>流出</span><b class="num down">' + esc(fmtAmt(sellAmt)) + "</b></div>" +
      '<div class="lb-flow-k"><span>中性</span><b class="num">' + esc(fmtAmt(neuAmt)) + "</b></div>" +
      '<div class="lb-flow-k"><span>' + netLabel + '</span><b class="num ' + netCls + '">' + esc(fmtAmt(netShown)) + "</b></div></div>";
  }

  function marketHtml(ctx) {
    ctx = ctx || {};
    return buySell(ctx.quote) + bbo(ctx.quote) + tapeHtml(ctx) + flowHtml(ctx);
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
    resetQuoteFieldConfig: resetQuoteFieldConfig,
    factsHtml: factsHtml,
    sessionHtml: sessionHtml,
    marketHtml: marketHtml,
    financeHtml: financeHtml,
    profileHtml: profileHtml,
    newsHtml: newsHtml,
    tabButtons: tabButtons,
    tabsHtml: tabsHtml,
    tabHtml: tabHtml
  };
});
