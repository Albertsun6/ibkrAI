/* 选股列表列定义、派生指标计算与表头排序工具（window.DeskPicksData）。 */
(function () {
  "use strict";

  var RETURN_KEYS = { r5: 1, r10: 1, r6m: 1, ytd: 1 };
  var COLS = [
    { k: "no", t: "编号", group: "核心行情", w: 76, l: 1, stk: 1, pin: 1 },
    { k: "code", t: "代码", group: "核心行情", w: 80, l: 1 },
    { k: "name", t: "名称", group: "核心行情", w: 128, l: 1 },
    { k: "last", t: "最新价", group: "核心行情", w: 132 },
    { k: "pct", t: "涨跌幅", group: "核心行情", w: 100, ret: 1, absSort: 1 },
    { k: "chg", t: "涨跌额", group: "核心行情", w: 100, ret: 1, absSort: 1 },
    { k: "vol", t: "成交量", group: "核心行情", w: 100, absSort: 1 },
    { k: "amt", t: "成交额", group: "核心行情", w: 110, absSort: 1, defaultHidden: 1 },
    { k: "turn", t: "换手率", group: "核心行情", w: 100, defaultHidden: 1 },
    { k: "vr", t: "量比", group: "核心行情", w: 100, defaultHidden: 1 },
    { k: "high", t: "最高价", group: "核心行情", w: 100, defaultHidden: 1 },
    { k: "low", t: "最低价", group: "核心行情", w: 100, defaultHidden: 1 },
    { k: "open", t: "今开", group: "核心行情", w: 100, defaultHidden: 1 },
    { k: "prev", t: "昨收", group: "核心行情", w: 100, defaultHidden: 1 },
    { k: "pre", t: "盘前价", group: "盘前盘后与夜盘", w: 100, defaultHidden: 1 },
    { k: "prePct", t: "盘前涨跌幅", group: "盘前盘后与夜盘", w: 120, ret: 1, absSort: 1, defaultHidden: 1 },
    { k: "preChg", t: "盘前涨跌额", group: "盘前盘后与夜盘", w: 120, ret: 1, absSort: 1, defaultHidden: 1 },
    { k: "post", t: "盘后价", group: "盘前盘后与夜盘", w: 100, defaultHidden: 1 },
    { k: "postPct", t: "盘后涨跌幅", group: "盘前盘后与夜盘", w: 120, ret: 1, absSort: 1, defaultHidden: 1 },
    { k: "postChg", t: "盘后涨跌额", group: "盘前盘后与夜盘", w: 120, ret: 1, absSort: 1, defaultHidden: 1 },
    { k: "night", t: "夜盘价", group: "盘前盘后与夜盘", w: 100, defaultHidden: 1 },
    { k: "nightPct", t: "夜盘涨跌幅", group: "盘前盘后与夜盘", w: 120, ret: 1, absSort: 1, defaultHidden: 1 },
    { k: "nightChg", t: "夜盘涨跌额", group: "盘前盘后与夜盘", w: 120, ret: 1, absSort: 1, defaultHidden: 1 },
    { k: "cap", t: "总市值", group: "估值与涨幅", w: 120, absSort: 1 },
    { k: "pe", t: "市盈率 TTM", group: "估值与涨幅", w: 120, defaultHidden: 1 },
    { k: "pb", t: "市净率", group: "估值与涨幅", w: 100, defaultHidden: 1 },
    { k: "dy", t: "股息率", group: "估值与涨幅", w: 180, defaultHidden: 1 },
    { k: "r5", t: "5 日涨幅", group: "估值与涨幅", w: 100, ret: 1, absSort: 1, defaultHidden: 1 },
    { k: "r10", t: "10 日涨幅", group: "估值与涨幅", w: 100, ret: 1, absSort: 1, defaultHidden: 1 },
    { k: "r6m", t: "近半年", group: "估值与涨幅", w: 100, ret: 1, absSort: 1, defaultHidden: 1 },
    { k: "ytd", t: "年初至今涨幅", group: "估值与涨幅", w: 120, ret: 1, absSort: 1, defaultHidden: 1 },
    { k: "liq_score", t: "流动性分", group: "流动性与摩擦", w: 88, defaultHidden: 1 },
    { k: "adv_usd", t: "日均成交额", group: "流动性与摩擦", w: 112, absSort: 1, defaultHidden: 1 },
    { k: "spread_pct", t: "买卖点差", group: "流动性与摩擦", w: 96, defaultHidden: 1 },
    { k: "adr20", t: "20日ADR%", group: "波动率与动能", w: 96, defaultHidden: 1 },
    { k: "atr20", t: "20日ATR%", group: "波动率与动能", w: 96, defaultHidden: 1 },
    { k: "iv", t: "期权IV", group: "波动率与动能", w: 92, defaultHidden: 1 },
    { k: "iv_rank", t: "IV Rank", group: "波动率与动能", w: 92, defaultHidden: 1 },
    { k: "rs", t: "RS强度", group: "波动率与动能", w: 88, defaultHidden: 1 },
    { k: "rvol", t: "相对放量", group: "波动率与动能", w: 92, defaultHidden: 1 },
    { k: "tech_rating", t: "技术评级", group: "技术分析", w: 116, l: 1, defaultHidden: 1 },
    { k: "tech_regime", t: "技术状态", group: "技术分析", w: 110, l: 1, defaultHidden: 1 },
    { k: "rsi14", t: "RSI(14)", group: "技术分析", w: 84, defaultHidden: 1 },
    { k: "boll_pb", t: "布林%B", group: "技术分析", w: 84, defaultHidden: 1 },
    { k: "boll_bw_rank", t: "带宽分位", group: "技术分析", w: 88, defaultHidden: 1 },
    { k: "industry", t: "所属行业", group: "公司概况", w: 140, l: 1, defaultHidden: 1 },
    { k: "grp", t: "板块", group: "公司概况", w: 100, l: 1, defaultHidden: 1 },
    { k: "hq", t: "总部", group: "公司概况", w: 180, l: 1, defaultHidden: 1 },
    { k: "ceo", t: "CEO", group: "公司概况", w: 120, l: 1, defaultHidden: 1 }
  ].concat((typeof window !== "undefined" && window.DeskWorkbench && window.DeskWorkbench.HOLDING_FIELDS_FOR_PICKS) || []);
  var HOLDING_KEYS = { pos_qty: 1, pos_mv: 1, pos_pnl: 1, pos_pnl_pct: 1 };
  var TECH_KEYS = { tech_rating: 1, tech_regime: 1, rsi14: 1, boll_pb: 1, boll_bw_rank: 1 };
  function techCell(row, key, metrics) {
    var sym = row && row.symbol;
    var baseM = (metrics && sym && metrics[sym]) || {};
    var m = (typeof window !== "undefined" && window.DeskTech && window.DeskTech.mergedMetric)
      ? window.DeskTech.mergedMetric(sym, baseM)
      : baseM;
    if (m.tech_score === undefined && m.tech_regime === undefined && typeof window !== "undefined" && window.DeskTech && window.DeskTech.ensureTechLoaded) {
      window.DeskTech.ensureTechLoaded();
    }
    if (typeof window !== "undefined" && window.DeskTech && window.DeskTech.evalSharedTechCell) {
      return window.DeskTech.evalSharedTechCell(sym, key, m);
    }
    if (typeof window !== "undefined" && window.DeskWorkbench && window.DeskWorkbench.evalSharedMarketField) {
      return window.DeskWorkbench.evalSharedMarketField(sym, key, m, {}, row);
    }
    return { text: "--", cls: "", sortVal: null };
  }
  function livePositions() {
    if (typeof window === "undefined") return [];
    if (window.DeskPanel && typeof window.DeskPanel.getPositions === "function") return window.DeskPanel.getPositions() || [];
    if (window.DeskBooks && typeof window.DeskBooks.positions === "function") return window.DeskBooks.positions() || [];
    return [];
  }
  function holdingCell(row, key) {
    if (!row || !row.symbol || typeof window === "undefined" || !window.DeskWorkbench || !window.DeskWorkbench.evalHoldingForPick) {
      return { text: "--", cls: "", sortVal: null };
    }
    return window.DeskWorkbench.evalHoldingForPick(row.symbol, key, livePositions());
  }
  var PICKS_SCHEMA = {
    columns: COLS,
    presets: [
      { id: "standard", label: "精简默认", columns: ["no", "code", "name", "last", "pct", "chg", "vol", "cap"] },
      { id: "high_vol", label: "大盘高波", columns: ["no", "code", "name", "last", "pct", "cap", "adr20", "atr20", "rvol", "rs", "iv_rank", "spread_pct", "adv_usd", "liq_score", "grp"] },
      { id: "technical", label: "技术分析", columns: ["no", "code", "name", "last", "pct", "tech_rating", "tech_regime", "rsi14", "boll_pb", "boll_bw_rank", "rvol", "adr20", "grp"] },
      { id: "options_watch", label: "期权看盘", columns: ["no", "code", "name", "last", "pct", "iv", "iv_rank", "adr20", "atr20", "spread_pct", "adv_usd", "liq_score", "r5", "grp"] },
      { id: "compact", label: "精简看盘", columns: ["no", "code", "name", "last", "pct", "chg", "vol", "amt", "cap", "pe", "ytd", "grp"] },
      { id: "valuation", label: "估值基本面", columns: ["no", "code", "name", "last", "pct", "cap", "pe", "pb", "dy", "r5", "r6m", "ytd", "industry", "grp"] },
      { id: "all", label: "全部行情", columns: COLS.map(function (c) { return c.k; }) }
    ]
  };

  function dash(v) {
    return v == null || v === "" ? "--" : v;
  }

  function fmtPct(value) {
    if (value == null || value === "" || isNaN(Number(value))) return "--";
    var n = Math.round(Number(value) * 100) / 100;
    if (n === 0) return "0.00%";
    return (n > 0 ? "+" : "-") + Math.abs(n).toFixed(2) + "%";
  }

  function fmtNum(value, digits) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.fmtFixed) {
      return window.DeskCore.fmtFixed(value, digits);
    }
    if (value == null || value === "" || isNaN(Number(value))) return "--";
    return Number(value).toFixed(digits);
  }

  function fmtChg(value) {
    if (value == null || value === "" || isNaN(Number(value))) return "--";
    var n = Number(value);
    var body = Math.abs(n).toFixed(2);
    if (n > 0) return "+" + body;
    if (n < 0) return "-" + body;
    return body;
  }

  function fVol(value) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.fmtVol) {
      return window.DeskCore.fmtVol(value);
    }
    if (value == null || value === "" || isNaN(Number(value))) return "--";
    var n = Number(value);
    if (n >= 1e8) return (n / 1e8).toFixed(2) + " 亿";
    if (n >= 1e4) return (n / 1e4).toFixed(2) + " 万";
    return String(Math.round(n));
  }

  function clsOf(value) {
    if (value == null || value === "" || isNaN(Number(value))) return "";
    var n = Number(value);
    if (n > 0) return "up";
    if (n < 0) return "down";
    return "";
  }

  function priceTone(q) {
    q = q || {};
    if (q.stale || q.prior_close || q.price_source === "stale_cache" || q.price_source === "stale_quote" || q.frozen) return "dly";
    var tone = clsOf(q.pct);
    if (q.delayed) tone = (tone + " dly").trim();
    return tone;
  }

  function sessionMove(q, key) {
    var map = { prePct: "pre_pct", preChg: "pre_chg", postPct: "post_pct", postChg: "post_chg", nightPct: "night_pct", nightChg: "night_chg" };
    return (q || {})[map[key]];
  }

  function derived(row, key, metrics, quotes) {
    var m = (metrics && metrics[row.symbol]) || {};
    var q = (quotes && quotes[row.symbol]) || {};
    if (key === "turn") {
      if (q.vol == null || !m.shares) return null;
      return Number(q.vol) / Number(m.shares) * 100;
    }
    if (key === "vr") {
      if (q.vol == null || !m.avg_vol) return null;
      return Number(q.vol) / Number(m.avg_vol);
    }
    if (key === "cap") {
      if (m.mcap) return Number(m.mcap);
      if (q.last != null && m.shares) return Number(q.last) * Number(m.shares);
      return null;
    }
    if (key === "iv") {
      if (q.iv != null && q.iv !== "" && !isNaN(Number(q.iv))) return Number(q.iv);
      if (m.iv != null && m.iv !== "" && !isNaN(Number(m.iv))) return Number(m.iv);
      return null;
    }
    return null;
  }

  function shortNameOf(row) {
    var raw = (row && (row.name || row.symbol)) || "";
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.shortName) {
      return window.DeskCore.shortName(raw, row && row.symbol);
    }
    return raw;
  }

  function rowNo(sym) { return (typeof window !== "undefined" && window.DeskUI && window.DeskUI.rowNo) ? window.DeskUI.rowNo("WL", sym) : ""; }

  function cellText(row, col, metrics, quotes) {
    var m = (metrics && metrics[row.symbol]) || {};
    var q = (quotes && quotes[row.symbol]) || {};
    if (col.k === "no") return rowNo(row.symbol);
    if (col.k === "code") return row.symbol;
    if (col.k === "name") return shortNameOf(row) || row.symbol;
    if (col.k === "industry") return dash(m.industry);
    if (col.k === "pb") return m.pb == null || Number(m.pb) <= 0 ? "--" : fmtNum(m.pb, 2);
    if (col.k === "dy") return m.dy == null || Number(m.dy) < 0 ? "--" : fmtNum(m.dy, 2) + "%";
    if (RETURN_KEYS[col.k]) return fmtPct(m[col.k]);
    if (col.k === "last") {
      if (q.last == null) return "--";
      var showTag = (!q.stale || q.price_source === "stale_cache" || q.price_source === "stale_quote" || q.price_source === "bar_close" || q.price_source === "ib_close" || q.prior_close) && q.label && q.label !== "盘中";
      var tag = showTag ? " " + q.label : "";
      return fmtNum(q.last, 2) + tag;
    }
    if (col.k === "pct") return fmtPct(q.pct);
    if (col.k === "chg") return fmtChg(q.chg);
    if (col.k === "vol") return fVol(q.vol);
    if (col.k === "amt") return fVol(q.amt);
    if (col.k === "high" || col.k === "low" || col.k === "open" || col.k === "prev") return q[col.k] == null ? "--" : fmtNum(q[col.k], 2);
    if (col.k === "pre" || col.k === "post" || col.k === "night") return q[col.k] == null ? "--" : fmtNum(q[col.k], 2);
    if (col.k === "prePct" || col.k === "postPct" || col.k === "nightPct") return fmtPct(sessionMove(q, col.k));
    if (col.k === "preChg" || col.k === "postChg" || col.k === "nightChg") return fmtChg(sessionMove(q, col.k));
    if (col.k === "turn") {
      var turn = derived(row, "turn", metrics, quotes);
      return turn == null ? "--" : fmtNum(turn, 2) + "%";
    }
    if (col.k === "vr") {
      var vr = derived(row, "vr", metrics, quotes);
      return vr == null ? "--" : fmtNum(vr, 2);
    }
    if (col.k === "cap") {
      var cap = derived(row, "cap", metrics, quotes);
      return cap == null ? "--" : fVol(cap);
    }
    if (col.k === "pe") return m.pe == null ? "--" : fmtNum(m.pe, 2);
    if (col.k === "liq_score") return m.liq_score == null ? "--" : String(Math.round(Number(m.liq_score)));
    if (col.k === "adv_usd") return fVol(m.adv_usd);
    if (col.k === "spread_pct") {
      if (m.spread_pct == null || m.spread_pct === "" || isNaN(Number(m.spread_pct))) return "--";
      var sp = Number(m.spread_pct);
      return (sp < 0.1 ? fmtNum(sp, 3) : fmtNum(sp, 2)) + "%";
    }
    if (col.k === "adr20") return m.adr20 == null ? "--" : fmtNum(m.adr20, 2) + "%";
    if (col.k === "atr20") return m.atr20 == null ? "--" : fmtNum(m.atr20, 2) + "%";
    if (col.k === "iv") {
      var ivVal = derived(row, "iv", metrics, quotes);
      return ivVal == null ? "--" : fmtNum(ivVal, 1) + "%";
    }
    if (col.k === "iv_rank") return m.iv_rank == null ? "--" : fmtNum(m.iv_rank, 1);
    if (col.k === "rs") return m.rs == null ? "--" : fmtNum(m.rs, 1);
    if (col.k === "rvol") return m.rvol == null ? "--" : fmtNum(m.rvol, 2) + "x";
    if (col.k === "grp") return dash(m.grp || row.group);
    if (col.k === "hq") return dash(m.hq);
    if (HOLDING_KEYS[col.k]) return holdingCell(row, col.k).text;
    if (TECH_KEYS[col.k]) return techCell(row, col.k, metrics).text;
    if (col.k === "ceo") return dash(m.ceo);
    return "--";
  }

  function cellClass(row, col, metrics, quotes) {
    var m = (metrics && metrics[row.symbol]) || {};
    var q = (quotes && quotes[row.symbol]) || {};
    if (HOLDING_KEYS[col.k]) return holdingCell(row, col.k).cls;
    if (TECH_KEYS[col.k]) return techCell(row, col.k, metrics).cls;
    if (RETURN_KEYS[col.k]) return clsOf(m[col.k]);
    if (col.k === "prePct" || col.k === "preChg") return clsOf(q.pre_pct);
    if (col.k === "postPct" || col.k === "postChg") return clsOf(q.post_pct);
    if (col.k === "nightPct" || col.k === "nightChg") return clsOf(q.night_pct);
    if (col.k === "last" || col.k === "pct" || col.k === "chg") return priceTone(q);
    return "";
  }

  function sortValue(row, key, metrics, quotes) {
    if (key === "no") return window.DeskTable ? window.DeskTable.rowNum(rowNo(row.symbol)) : null;
    if (HOLDING_KEYS[key]) return holdingCell(row, key).sortVal;
    if (TECH_KEYS[key]) return techCell(row, key, metrics).sortVal;
    if (key === "code") return row.symbol || "";
    if (key === "name") return row.name || "";
    var m = (metrics && metrics[row.symbol]) || {};
    var q = (quotes && quotes[row.symbol]) || {};
    if (key === "industry") return m.industry || "";
    if (key === "grp") return m.grp || row.group || "";
    if (key === "hq") return m.hq || "";
    if (key === "ceo") return m.ceo || "";
    if (key === "turn" || key === "vr" || key === "cap" || key === "iv") {
      var derivedN = derived(row, key, metrics, quotes);
      return derivedN == null ? null : derivedN;
    }
    if (key === "prePct" || key === "preChg" || key === "postPct" || key === "postChg" || key === "nightPct" || key === "nightChg") {
      var move = sessionMove(q, key);
      if (move == null || move === "" || isNaN(Number(move))) return null;
      return Number(move);
    }
    var quoteN = q[key];
    if (quoteN != null && quoteN !== "" && !isNaN(Number(quoteN))) return Number(quoteN);
    var n = m[key];
    if (n == null || n === "" || isNaN(Number(n))) return null;
    return Number(n);
  }

  function rowInGroup(row, name) {
    if (!row) return false;
    if (row.group === name) return true;
    var extra = row.extra || [];
    return extra.indexOf(name) >= 0;
  }

  function passFilter(row, quotes, filters) {
    var q = (quotes && quotes[row.symbol]) || {};
    var f = filters || {};
    function miss(value) { return value == null || value === "" || isNaN(Number(value)); }
    function low(key, value) {
      var lim = f[key];
      if (lim == null || lim === "" || isNaN(Number(lim)) || miss(value)) return true;
      return Number(value) >= Number(lim);
    }
    function high(key, value) {
      var lim = f[key];
      if (lim == null || lim === "" || isNaN(Number(lim)) || miss(value)) return true;
      return Number(value) <= Number(lim);
    }
    return low("pctMin", q.pct) && high("pctMax", q.pct) && low("priceMin", q.last) && high("priceMax", q.last) && low("volMin", q.vol);
  }

  function picksState() {
    if (typeof window !== "undefined" && window.DeskTable) return window.DeskTable.getState("picks", PICKS_SCHEMA);
    return { order: COLS.map(function (c) { return c.k; }), hidden: [], widths: {} };
  }

  function visCols() {
    if (typeof window !== "undefined" && window.DeskTable) return window.DeskTable.visibleColumns(COLS, picksState());
    return COLS;
  }

  function colWidth(col, st) {
    var cur = st || picksState();
    var customW = cur && cur.widths && cur.widths[col.k];
    var w = customW != null ? Number(customW) : col.w;
    if (col.k === "last") return Math.max(w, 128);
    return w;
  }

  function colStyle(col, left, wArg, st) {
    var w = wArg != null ? wArg : colWidth(col, st);
    var size = "width:" + w + "px;min-width:" + w + "px";
    if (col.k === "name") size += ";max-width:" + Math.max(w, 148) + "px";
    if (col.k === "last") size += ";min-width:128px";
    return size + (col.stk ? ";left:" + left + "px" : "");
  }

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.esc) {
      return window.DeskCore.esc(value);
    }
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function visibleRows(ctx) {
    var list;
    var group = ctx.getGroup();
    var rows = ctx.getRows();
    var query = ctx.getQuery();
    var sort = ctx.getSort();
    var followState = ctx.getFollowState();
    if (group === "关注") {
      var bySym = {};
      rows.forEach(function (r) { if (r && r.symbol) bySym[String(r.symbol).toUpperCase()] = r; });
      list = [];
      ctx.followDisplayList().forEach(function (sym) {
        var r = bySym[sym];
        if (!r) {
          var fr = followState.rowsMap[sym] || {};
          r = { symbol: sym, name: fr.name || fr.long_name || sym, group: "关注", extra: [], held: false };
        }
        if (query) {
          var q = query.toUpperCase();
          if (r.symbol.toUpperCase().indexOf(q) < 0 && String(r.name || "").toUpperCase().indexOf(q) < 0) return;
        }
        if (!ctx.passFilter(r)) return;
        list.push(r);
      });
    } else {
      list = rows.filter(function (row) {
        if (group !== "全部" && !ctx.rowInGroup(row, group)) return false;
        if (!query) return ctx.passFilter(row);
        var q = query.toUpperCase();
        if (row.symbol.toUpperCase().indexOf(q) < 0 && String(row.name || "").toUpperCase().indexOf(q) < 0) return false;
        return ctx.passFilter(row);
      });
    }
    if (sort.key && sort.dir) {
      var key = sort.key;
      var dir = sort.dir;
      var useAbs = sort.mode === "abs";
      list = list.slice().sort(function (a, b) {
        var x = ctx.sortValue(a, key);
        var y = ctx.sortValue(b, key);
        var cmp = 0;
        if (x == null && y == null) cmp = 0;
        else if (x == null) return 1;
        else if (y == null) return -1;
        else if (typeof x === "string") cmp = x.localeCompare(y, "zh") * dir;
        else cmp = ((useAbs ? Math.abs(x) : x) - (useAbs ? Math.abs(y) : y)) * dir;
        if (cmp !== 0) return cmp;
        var sa = String(a && a.symbol || ""), sb = String(b && b.symbol || "");
        return sa < sb ? -1 : (sa > sb ? 1 : 0);
      });
    }
    return list;
  }

  function renderTabs(ctx) {
    var host = document.getElementById("desk-tabs");
    if (!host) return;
    var group = ctx.getGroup();
    var rows = (ctx.getRows && ctx.getRows()) || [];
    var names = window.featureOn && !window.featureOn("picks") ? ["关注"] : ["关注"].concat((ctx.getBoot().groups || [])).concat(["全部"]);
    var total = document.getElementById("desk-count");
    if (total) {
      var seen = {};
      rows.forEach(function (r) { seen[r.symbol] = 1; });
      (ctx.followDisplayList ? ctx.followDisplayList() : []).forEach(function (sym) { seen[sym] = 1; });
      total.textContent = String(Object.keys(seen).length);
    }
    if (!window.DeskUI) return;
    var items = names.map(function (name) {
      var cnt = 0;
      if (name === "关注") cnt = ctx.followDisplayList ? ctx.followDisplayList().length : 0;
      else if (name === "全部") cnt = rows.length;
      else cnt = rows.filter(function (r) { return ctx.rowInGroup ? ctx.rowInGroup(r, name) : (r && r.group === name); }).length;
      return { id: name, label: name, count: cnt };
    });
    var html = window.DeskUI.segmented({ attr: "data-g", label: "选股分组", value: group, items: items });
    if (window.DeskCore && DeskCore.patchHtmlIfChanged) {
      DeskCore.bindTableInteraction(host);
      DeskCore.patchHtmlIfChanged(host, html, { deferWhilePressed: true });
    } else host.innerHTML = html;
  }

  function renderHead(ctx) {
    var host = document.getElementById("desk-th");
    if (!host) return;
    var st = ctx.picksState();
    var cols = ctx.visCols();
    var sort = ctx.getSort();
    var group = ctx.getGroup ? ctx.getGroup() : "";
    var actW = group === "关注" ? 88 : 56;
    var actTitle = group === "关注" ? "关注/排序" : "关注";
    var table = document.getElementById("desk-tbl");
    if (window.DeskTable && DeskTable.renderHeaderHtml) {
      host.innerHTML = DeskTable.renderHeaderHtml(cols, st, sort, {
        colWidth: ctx.colWidth,
        colStyle: ctx.colStyle,
        tableEl: table,
        resizable: true,
        rightCol: { k: "act", t: actTitle, w: actW, cls: "l picks-act" }
      });
      return;
    }
    var actTh = '<th data-k="act" class="l picks-act" style="width:' + actW + "px;min-width:" + actW + 'px">' + actTitle + "</th>";
    var left = 0;
    var sum = 0;
    host.innerHTML = "<tr>" + cols.map(function (col) {
      var w = ctx.colWidth(col, st);
      sum += w;
      var sty = ctx.colStyle(col, left, w);
      if (col.stk) left += w;
      var arrow = sort.key === col.k ? (sort.dir > 0 ? " ▲" : sort.dir < 0 ? " ▼" : "") : "";
      var aria = sort.key === col.k ? (sort.dir > 0 ? "ascending" : sort.dir < 0 ? "descending" : "none") : "none";
      return '<th data-k="' + col.k + '" class="' + (col.l ? "l " : "") + (col.stk ? "stk s" + col.stk : "") + '" aria-sort="' + aria + '" style="' + sty + '">' +
        col.t + arrow + '<span class="rz"></span></th>';
    }).join("") + actTh + "</tr>";
    if (table) table.style.width = (sum + actW) + "px";
  }

  function renderBody(ctx) {
    var host = document.getElementById("desk-tb");
    if (!host) return;
    var st = ctx.picksState();
    var list = visibleRows(ctx);
    var cols = ctx.visCols();
    var group = ctx.getGroup();
    var selected = ctx.getSelected();
    var followSymbols = ctx.getFollowState().symbols;
    if (ctx.getFollowState().loaded && window.DeskUI && window.DeskUI.loadRowNos) {
      window.DeskUI.loadRowNos("WL", followSymbols.concat(((ctx.getRows && ctx.getRows()) || []).map(function (r) { return r.symbol; })), function () { renderBody(ctx); });
    }
    var actW = group === "关注" ? 88 : 56;
    function renderPickCell(row, col) {
      var text = ctx.cellText(row, col);
      var extra = ctx.cellClass(row, col);
      if (col.k === "code") {
        text = '<a class="stock-link" href="#stock/' + esc(row.symbol) + '">' + esc(row.symbol) + "</a>";
      } else if (col.k === "name") {
        var fullName = row.name || row.symbol;
        var shortNm = shortNameOf(row) || row.symbol;
        text = '<span class="nmc" title="' + esc(fullName) + '">' + ctx.logoHtml(row) + '<span class="t">' + esc(shortNm) + "</span></span>";
      } else if (col.k === "last") {
        var qMap = ctx.getQuotes ? ctx.getQuotes() : null;
        var qRow = qMap && qMap[row.symbol];
        var tip = (window.DeskTable && DeskTable.cells && DeskTable.cells.quotePriceTip) ? DeskTable.cells.quotePriceTip(qRow) : "";
        text = tip ? '<span data-tip="' + esc(tip) + '">' + esc(text) + "</span>" : esc(text);
      } else {
        text = esc(text);
      }
      return { html: text, extraCls: extra };
    }
    function writePicksBody(bodyHtml) {
      if (window.DeskCore && DeskCore.patchTableBody) return DeskCore.patchTableBody(host, bodyHtml);
      if (host._lastHtml !== bodyHtml) { host._lastHtml = bodyHtml; host.innerHTML = bodyHtml; }
    }
    if (window.DeskTable && DeskTable.renderBodyHtml && DeskTable.cells && DeskTable.cells.tradeActionsHtml) {
      writePicksBody(DeskTable.renderBodyHtml(list, cols, st, {
        colWidth: ctx.colWidth,
        colStyle: ctx.colStyle,
        rowAttrs: function (row) {
          var uRowSym = String(row.symbol || "").toUpperCase();
          var unfollowed = group === "关注" && followSymbols.indexOf(uRowSym) < 0;
          var trCls = (row.symbol === selected ? "sel" : "") + (unfollowed ? " is-unfollowed" : "");
          return { symbol: row.symbol, className: trCls.trim() };
        },
        renderCell: renderPickCell,
        rightCol: {
          k: "act",
          w: actW,
          cls: "l picks-act",
          html: function (row) {
            var uRowSym = String(row.symbol || "").toUpperCase();
            return DeskTable.cells.tradeActionsHtml("picks", {
              symbol: row.symbol,
              followed: followSymbols.indexOf(uRowSym) >= 0,
              showMove: group === "关注"
            });
          }
        }
      }));
      return;
    }
    writePicksBody(list.map(function (row) {
      var left = 0;
      var uRowSym = String(row.symbol || "").toUpperCase();
      var cells = cols.map(function (col) {
        var w = ctx.colWidth(col, st);
        var sty = ctx.colStyle(col, left, w);
        if (col.stk) left += w;
        var cell = renderPickCell(row, col);
        return '<td data-k="' + col.k + '" class="' + (col.l ? "l " : "") + (col.stk ? "stk s" + col.stk + " " : "") + "num " + cell.extraCls + '" style="' + sty + '">' + cell.html + "</td>";
      }).join("");
      var isStar = followSymbols.indexOf(uRowSym) >= 0;
      var starBtn = '<button type="button" class="row-star' + (isStar ? " on" : "") + '" data-follow-toggle="' + esc(row.symbol) +
        '" title="' + (isStar ? "取消关注" : "加入关注") + '" aria-label="' + (isStar ? "取消关注" : "加入关注") + '">' + (isStar ? "★" : "☆") + "</button>";
      var mvBtns = group === "关注"
        ? '<span class="picks-mv">' +
          '<button type="button" class="row-mv" data-follow-move="-1" data-mv-sym="' + esc(uRowSym) + '" title="上移">↑</button>' +
          '<button type="button" class="row-mv" data-follow-move="1" data-mv-sym="' + esc(uRowSym) + '" title="下移">↓</button>' +
          "</span>"
        : "";
      var actTd = '<td data-k="act" class="l picks-act" style="width:' + actW + "px;min-width:" + actW + 'px">' +
        '<span class="pos-acts">' + starBtn + mvBtns + "</span></td>";
      var unfollowed = group === "关注" && followSymbols.indexOf(uRowSym) < 0;
      var trCls = (row.symbol === selected ? "sel" : "") + (unfollowed ? " is-unfollowed" : "");
      return '<tr data-symbol="' + esc(row.symbol) + '" class="' + trCls.trim() + '">' + cells + actTd + "</tr>";
    }).join(""));
  }

  var _clockTimer = 0;

  function resolveUsSession(now, scopeEl) {
    var d = now instanceof Date ? now : new Date();
    var srvKind = (scopeEl && scopeEl.getAttribute) ? String(scopeEl.getAttribute("data-sess-kind") || "").trim().toLowerCase() : "";
    var srvLabel = (scopeEl && scopeEl.getAttribute) ? String(scopeEl.getAttribute("data-sess-label") || "").trim() : "";
    var srvClosed = (scopeEl && scopeEl.getAttribute) ? String(scopeEl.getAttribute("data-sess-closed") || "").trim() === "1" : false;
    if (srvKind === "holiday") {
      return { kind: "closed", cls: "is-closed", text: "停盘", tip: "美股停盘 · 节假日休市" };
    }
    if (srvKind === "early_close" || (srvClosed && srvLabel.indexOf("早收盘") >= 0)) {
      return { kind: "closed", cls: "is-closed", text: "停盘", tip: "美股停盘 · 早收盘休市" };
    }
    var wd = "";
    var hh = 0;
    var mm = 0;
    try {
      var parts = new Intl.DateTimeFormat("en-US", {
        timeZone: "America/New_York",
        weekday: "short",
        hour: "2-digit",
        minute: "2-digit",
        hour12: false
      }).formatToParts(d);
      parts.forEach(function (p) {
        if (p.type === "weekday") wd = p.value;
        else if (p.type === "hour") hh = Number(p.value) % 24;
        else if (p.type === "minute") mm = Number(p.value) || 0;
      });
    } catch (_e) {
      if (srvKind === "rth") return { kind: "rth", cls: "is-rth", text: "盘中", tip: "美股盘中 09:30–16:00 ET" };
      if (srvKind === "pre") return { kind: "pre", cls: "is-pre", text: "盘前", tip: "美股盘前 04:00–09:30 ET" };
      if (srvKind === "post") return { kind: "post", cls: "is-post", text: "盘后", tip: "美股盘后 16:00–20:00 ET" };
      if (srvKind === "overnight") return { kind: "overnight", cls: "is-night", text: "夜盘", tip: "美股夜盘 21:00–04:00 ET" };
      if (srvKind === "weekend_24_7") return { kind: "weekend_24_7", cls: "is-night", text: "24/7·周末", tip: "美股 24/7 周末交易（SMART → Bruce ATS，仅正股限价单）" };
      if (srvKind === "early") return { kind: "early", cls: "is-night", text: "24/7·夜盘", tip: "美股 24/7 夜盘早段 20:00–21:00 ET（SMART → Bruce ATS）" };
      return { kind: "closed", cls: "is-closed", text: "停盘", tip: "美股停盘" };
    }
    var mins = hh * 60 + mm;
    if (wd === "Sat" || (wd === "Fri" && mins >= 1200) || (wd === "Sun" && mins < 1260)) {
      if (srvKind === "holiday") return { kind: "closed", cls: "is-closed", text: "停盘", tip: "美股停盘 · 法定节假日" };
      return { kind: "weekend_24_7", cls: "is-night", text: "24/7·周末", tip: "美股 24/7 周末交易（SMART → Bruce ATS，仅正股限价单）" };
    }
    if (mins >= 1200 && mins < 1260) {
      if (srvKind === "holiday") return { kind: "closed", cls: "is-closed", text: "停盘", tip: "美股停盘 · 法定节假日" };
      return { kind: "early", cls: "is-night", text: "24/7·夜盘", tip: "美股 24/7 夜盘早段 20:00–21:00 ET（SMART → Bruce ATS）" };
    }
    if (wd === "Sun" || mins >= 1260 || mins < 240) {
      return { kind: "overnight", cls: "is-night", text: "夜盘", tip: "美股夜盘 21:00–04:00 ET" };
    }
    if (mins < 570) {
      return { kind: "pre", cls: "is-pre", text: "盘前", tip: "美股盘前 04:00–09:30 ET" };
    }
    var rthEnd = srvLabel.indexOf("早收盘") >= 0 ? 780 : 960;
    if (mins < rthEnd) {
      return { kind: "rth", cls: "is-rth", text: "盘中", tip: rthEnd === 780 ? "美股盘中 · 早收盘 09:30–13:00 ET" : "美股盘中 09:30–16:00 ET" };
    }
    return { kind: "post", cls: "is-post", text: "盘后", tip: "美股盘后 16:00–20:00 ET" };
  }

  function _syncMarketClosedAttr(isClosed) {
    if (typeof document !== "undefined" && document.documentElement && document.documentElement.setAttribute) {
      document.documentElement.setAttribute("data-market-closed", isClosed ? "1" : "0");
    }
  }

  function _patchSessionPill(now, scope) {
    if (!scope || typeof scope.querySelector !== "function") return;
    var pill = scope.querySelector("#desk-session-pill");
    if (!pill) return;
    var s = resolveUsSession(now, scope);
    _syncMarketClosedAttr(s.kind === "closed");
    var nextCls = "tc-pill is-sess " + s.cls;
    if (pill.className !== nextCls) pill.className = nextCls;
    if (pill.getAttribute && pill.getAttribute("data-session-kind") !== s.kind) pill.setAttribute("data-session-kind", s.kind);
    if (pill.getAttribute && pill.getAttribute("data-tip") !== s.tip) pill.setAttribute("data-tip", s.tip);
    var txt = pill.querySelector("[data-sess-txt]");
    if (txt && txt.textContent !== s.text) txt.textContent = s.text;
  }

  function syncSessionPill(sessionObj) {
    var topClocks = document.getElementById("top-clocks");
    if (!topClocks) {
      if (sessionObj && typeof sessionObj === "object") _syncMarketClosedAttr(!!sessionObj.closed);
      return;
    }
    if (sessionObj && typeof sessionObj === "object" && topClocks.setAttribute) {
      topClocks.setAttribute("data-sess-kind", String(sessionObj.kind || ""));
      topClocks.setAttribute("data-sess-label", String(sessionObj.label || ""));
      topClocks.setAttribute("data-sess-closed", sessionObj.closed ? "1" : "0");
    }
    _patchSessionPill(new Date(), topClocks);
  }

  /* 顶栏第二个时钟：跟随所选时区。没给时按香港显示；选了美东就不再重复一个。 */
  function localClock(now) {
    var el = document.getElementById("top-clocks");
    var get = function (k) { return (el && el.getAttribute && el.getAttribute(k)) || ""; };
    var tz = get("data-local-tz") || "Asia/Hong_Kong";
    var text = "";
    try { text = now.toLocaleTimeString("en-GB", { timeZone: tz, hour12: false }); } catch (err) {}
    return { text: text, label: get("data-local-label") || "香港", tip: get("data-local-tip") || "香港时间 (HKT)", hidden: tz === "America/New_York" || !text };
  }

  function tickClocks() {
    if (document.hidden) return;
    var scope = document.getElementById("top-clocks") || document.getElementById("desk-status");
    if (!scope || typeof scope.querySelector !== "function") return;
    var etNode = scope.querySelector("[data-clock-et]");
    var hkNode = scope.querySelector("[data-clock-hk]");
    if (!etNode) return;
    var now = new Date();
    etNode.textContent = now.toLocaleTimeString("en-GB", { timeZone: "America/New_York", hour12: false });
    if (hkNode) hkNode.textContent = localClock(now).text;
    _patchSessionPill(now, scope);
  }

  function renderStatus() {
    var bar = document.getElementById("desk-status");
    if (!bar) return;
    var now = new Date();
    var et = now.toLocaleTimeString("en-GB", { timeZone: "America/New_York", hour12: false });
    var local = localClock(now);
    var hk = local.text;
    if (!window.__DESK_TEST && !_clockTimer && typeof setInterval === "function") {
      _clockTimer = setInterval(tickClocks, 1000);
    }
    var topClocks = document.getElementById("top-clocks");
    if (topClocks) {
      var topEt = typeof topClocks.querySelector === "function" ? topClocks.querySelector("[data-clock-et]") : null;
      var topHk = typeof topClocks.querySelector === "function" ? topClocks.querySelector("[data-clock-hk]") : null;
      if (topEt) {
        topEt.textContent = et;
        if (topHk) topHk.textContent = hk;
        _patchSessionPill(now, topClocks);
      } else {
        var sess = resolveUsSession(now, topClocks);
        _syncMarketClosedAttr(sess.kind === "closed");
        topClocks.innerHTML =
          '<span class="tc-pill is-sess ' + sess.cls + '" id="desk-session-pill" data-session-kind="' + sess.kind + '" data-tip="' + esc(sess.tip) + '"><i class="tc-dot" aria-hidden="true"></i><span class="tc-v" data-sess-txt>' + esc(sess.text) + "</span></span>" +
          '<span class="tc-pill is-us" data-tip="美国东部时间 (ET)"><i class="tc-dot" aria-hidden="true"></i><span class="tc-k">美东</span><span class="tc-v" data-clock-et>' + et + "</span></span>" +
          (local.hidden ? "" : '<span class="tc-pill is-hk" data-tip="' + esc(local.tip) + '"><i class="tc-dot" aria-hidden="true"></i><span class="tc-k">' + esc(local.label) + '</span><span class="tc-v" data-clock-hk>' + hk + "</span></span>");
      }
    }
    var on = bar.getAttribute("data-connected") === "1";
    var verDisp = bar.getAttribute("data-version-display") || "";
    if (!verDisp) {
      var ver = bar.getAttribute("data-version") || "";
      var sha = bar.getAttribute("data-git-sha") || "";
      if (ver) verDisp = "v" + ver + (sha ? " · " + sha : "");
    }
    var verHtml = verDisp
      ? '<a class="ver-badge mono" href="#status?tab=system" title="查看版本与更新日志">' + esc(verDisp) + "</a>"
      : "";
    var updHtml = (verDisp && window.DeskUpdater && typeof window.DeskUpdater.footerHtml === "function")
      ? window.DeskUpdater.footerHtml()
      : "";
    var acct = document.getElementById("card-account");
    var acctHead = document.getElementById("acct-head");
    if (acct && acctHead && acct.textContent) acctHead.textContent = acct.textContent.replace(/^账户\s*/, "");
    var barSig = verDisp + "|" + updHtml + "|" + (on ? "1" : "0") + "|" + (topClocks ? "top" : "bot");
    if (typeof bar.querySelector === "function" && bar._verSig === barSig) {
      if (!topClocks) {
        var etNode = bar.querySelector("[data-clock-et]");
        var hkNode = bar.querySelector("[data-clock-hk]");
        if (etNode && hkNode) {
          etNode.textContent = et;
          hkNode.textContent = hk;
        }
      }
      return;
    }
    bar._verSig = barSig;
    bar.innerHTML =
      verHtml +
      updHtml +
      '<span class="sp"></span>' +
      (topClocks
        ? ""
        : '<span class="ix"><span class="k">美东</span><span data-clock-et>' + et + "</span></span>" +
          '<span class="ix"><span class="k">香港</span><span data-clock-hk>' + hk + "</span></span>") +
      '<button type="button" class="sb-collapse-btn" data-bottom-dock="collapse" data-ai-exempt="pure-visual" data-tip="收起缩略导航条与底部状态栏" aria-label="收起底栏">▾ 收起</button>' +
      '<span class="dot' + (on ? "" : " off") + '"></span>';
  }

  function flashCell(symbol, dir) {
    if (window.DeskTable && DeskTable.flashPriceCell) {
      DeskTable.flashPriceCell("#desk-tb", symbol, dir);
      return;
    }
    var td = document.querySelector('#desk-tb tr[data-symbol="' + symbol + '"] td[data-k="last"]');
    if (!td) return;
    td.classList.remove("td-flash-up", "td-flash-down");
    void td.offsetWidth;
    td.classList.add(dir > 0 ? "td-flash-up" : "td-flash-down");
  }

  window.DeskPicksData = {
    RETURN_KEYS: RETURN_KEYS,
    COLS: COLS,
    PICKS_SCHEMA: PICKS_SCHEMA,
    dash: dash,
    fmtPct: fmtPct,
    fmtNum: fmtNum,
    fmtChg: fmtChg,
    fVol: fVol,
    clsOf: clsOf,
    priceTone: priceTone,
    sessionMove: sessionMove,
    derived: derived,
    cellText: cellText,
    cellClass: cellClass,
    sortValue: sortValue,
    rowInGroup: rowInGroup,
    passFilter: passFilter,
    picksState: picksState,
    visCols: visCols,
    colWidth: colWidth,
    colStyle: colStyle,
    visibleRows: visibleRows,
    renderTabs: renderTabs,
    renderHead: renderHead,
    renderBody: renderBody,
    renderStatus: renderStatus,
    resolveUsSession: resolveUsSession,
    syncSessionPill: syncSessionPill,
    flashCell: flashCell
  };
})();
