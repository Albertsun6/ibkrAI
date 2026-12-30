/* 桌面端右侧详情抽屉、分栏拖拽与个股深度资料异步加载模块。纯只读，绝不触发报单。 */
(function () {
  "use strict";

  function $(id) { return document.getElementById(id); }

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function clampDetailPaneW(desired, el, minLeft) {
    var minW = 380;
    var base = Math.max(minW, Number(desired) || 440);
    if (!el) return base;
    var parent = el.parentElement || el.parentNode;
    var parentW = parent && parent.clientWidth ? parent.clientWidth : 0;
    if (parentW <= 0) return base;
    var maxW = Math.max(minW, parentW - (minLeft || 300));
    return Math.max(minW, Math.min(maxW, base));
  }

  function bindDetailGrip(grip, targetId, minLeft, defaultW, onChange, onCommit) {
    if (!grip || grip._detailGripBound) return;
    grip._detailGripBound = true;
    grip.addEventListener("mousedown", function (event) {
      if (event && event.preventDefault) event.preventDefault();
      grip.classList.add("on");
      var bodyStyle = document.body && document.body.style ? document.body.style : null;
      var prevSelect = bodyStyle ? (bodyStyle.userSelect || "") : "";
      var prevCursor = bodyStyle ? (bodyStyle.cursor || "") : "";
      if (bodyStyle) {
        bodyStyle.userSelect = "none";
        bodyStyle.cursor = "col-resize";
      }
      var panel = $(targetId);
      var rect = panel && panel.getBoundingClientRect ? panel.getBoundingClientRect() : null;
      var rightEdge = rect && (rect.left + rect.width) > 0 ? (rect.left + rect.width) : (window.innerWidth || 1280);
      function move(ev) {
        var el = $(targetId);
        var next = clampDetailPaneW(rightEdge - ev.clientX, el, minLeft);
        if (el && el.style) el.style.width = next + "px";
        onChange(next);
      }
      function up() {
        grip.classList.remove("on");
        if (bodyStyle) {
          bodyStyle.userSelect = prevSelect;
          bodyStyle.cursor = prevCursor;
        }
        document.removeEventListener("mousemove", move);
        document.removeEventListener("mouseup", up);
        onCommit();
      }
      document.addEventListener("mousemove", move);
      document.addEventListener("mouseup", up);
    });
    grip.addEventListener("dblclick", function () {
      var el = $(targetId);
      var next = clampDetailPaneW(defaultW, el, minLeft);
      if (el && el.style) el.style.width = next + "px";
      onChange(next);
      onCommit();
    });
  }

  function profileFields(row, metricsMap) {
    var m = (metricsMap && metricsMap[row.symbol]) || {};
    return [
      { k: "公司名称", v: row.name || "" },
      { k: "行业", v: m.industry || "" },
      { k: "总部", v: m.hq || "" },
      { k: "CEO", v: m.ceo || "" }
    ];
  }

  function mergeProfile(base, apiRows) {
    var by = {};
    (base || []).forEach(function (row) { if (row && row.k) by[row.k] = row.v; });
    function take(key, value, overwrite) {
      if (value == null || value === "" || value === "—" || value === "--") return;
      if (!overwrite && by[key]) return;
      by[key] = value;
    }
    var zh = { "中文名": "公司名称", "总部（中文）": "总部", "CEO（中文）": "CEO", "板块 / 行业": "行业" };
    var en = { "英文名": "英文名", "总部（英文）": "总部", "CEO（英文）": "CEO", "主交易所": "主交易所", "公司介绍": "公司介绍" };
    (apiRows || []).forEach(function (row) {
      if (!row || !zh[row.label]) return;
      take(zh[row.label], row.value, false);
    });
    (apiRows || []).forEach(function (row) {
      if (!row || !en[row.label]) return;
      take(en[row.label], row.value, row.label === "公司介绍" || row.label === "主交易所" || row.label === "英文名");
    });
    return Object.keys(by).map(function (key) { return { k: key, v: by[key] }; });
  }

  var _stockFetchCtrl = null;
  var _newsFetchCtrl = null;
  var _stockFetchAt = {};
  var _newsCache = { at: 0, items: null };

  function _isChartFollowBody(bodyEl) {
    if (!bodyEl) return false;
    if (bodyEl.id === "s-detail-body") return true;
    if (typeof document === "undefined" || !document.getElementById) return false;
    var booksSlot = document.getElementById("books-detail-slot");
    var inBooks = !!(booksSlot && booksSlot.contains && booksSlot.contains(bodyEl));
    var gv = document.getElementById(inBooks ? "books-gridview" : "gridview");
    return !!(gv && gv.classList && gv.classList.contains("on"));
  }

  var _lastInspDetailKey = "";

  function _chartRthForPeriod(period) {
    var p = String(period || "day").toLowerCase();
    if (p === "day" || p === "week" || p === "month" || p === "quarter" || p === "year") return 1;
    var prefs = (typeof window !== "undefined" && window.DeskChart && typeof window.DeskChart.getPrefs === "function") ? window.DeskChart.getPrefs() : null;
    return (prefs && prefs.rthOnly) ? 1 : 0;
  }

  function syncInspectorWsDetail(sym, bodyEl) {
    if (typeof window === "undefined" || window.__DESK_TEST) return;
    var live = window.__PANEL_LIVE;
    if (!live || typeof live.syncView !== "function") return;
    var clean = String(sym || "").trim().toUpperCase();
    if (!clean) {
      var onStock = !!(window.location && /^#stock\//i.test(String(window.location.hash || "")));
      var hadKey = !!_lastInspDetailKey;
      // 离开或失活右栏时始终清空本地去重键，避免主图接管 WS detail 槽后回到原右栏跳过重新订阅
      _lastInspDetailKey = "";
      if (!onStock && hadKey) {
        try { live.syncView({ detail: null }); } catch (_e) {}
      }
      return;
    }
    if (!bodyEl || bodyEl.id !== "desk-detail-body" || bodyEl.isConnected === false) return;
    var followTf = _isChartFollowBody(bodyEl);
    var reqChart = followTf && window.DeskChartConfig && typeof window.DeskChartConfig.getPeriod === "function"
      ? String(window.DeskChartConfig.getPeriod() || "day").toLowerCase()
      : "day";
    var reqRth = _chartRthForPeriod(reqChart);
    var key = clean + "|" + reqChart + "|" + reqRth;
    if (key === _lastInspDetailKey) return;
    _lastInspDetailKey = key;
    try {
      live.syncView({ detail: { symbol: clean, chart: reqChart, use_rth: reqRth, full: false } });
    } catch (_e2) {}
  }

  function loadStockEnrich(symbol, row, body, ctx) {
    if (!symbol || !body) return;
    var sym = String(symbol).trim().toUpperCase();
    if (body.id === "desk-detail-body") syncInspectorWsDetail(sym, body);
    var base = profileFields(row, ctx.getMetrics());
    var cached = ctx.getStockDetails && ctx.getStockDetails()[sym];
    var now = Date.now();
    var followTf = _isChartFollowBody(body);
    var reqChart = followTf && typeof window !== "undefined" && window.DeskChartConfig && typeof window.DeskChartConfig.getPeriod === "function"
      ? String(window.DeskChartConfig.getPeriod() || "day").toLowerCase()
      : "day";
    var reqRth = _chartRthForPeriod(reqChart);
    var hasSr = !!(cached && cached.analysis && cached.analysis.today_levels && Array.isArray(cached.analysis.today_levels.ladder) && cached.analysis.today_levels.ladder.length);
    var cachedTf = cached && cached.analysis && cached.analysis.technical && cached.analysis.technical.active_timeframe;
    var tfMatches = !followTf || reqChart === "day" || !!(cachedTf && String(cachedTf.timeframe || "").toLowerCase() === reqChart);
    if (hasSr && tfMatches && _stockFetchAt[sym] && (now - _stockFetchAt[sym]) < 90000) {
      var cLines = ((cached.company || {}).rows || []).filter(function (r) { return r && r.label; });
      if (window.DeskLongbridge && DeskLongbridge.patchQuoteStream) {
        DeskLongbridge.patchQuoteStream(body, ctx.detailCtx(row), { slots: ["tech", "sr", "profile"], profileFields: mergeProfile(base, cLines) });
      }
      return;
    }
    if (_stockFetchCtrl) { try { _stockFetchCtrl.abort(); } catch (_e) {} }
    _stockFetchCtrl = typeof AbortController !== "undefined" ? new AbortController() : null;
    var opts = { credentials: "same-origin" };
    if (_stockFetchCtrl) opts.signal = _stockFetchCtrl.signal;
    var qChartReq = followTf ? "&chart_req=1" : "";
    fetch("/api/stock/" + encodeURIComponent(sym) + "?chart=" + encodeURIComponent(reqChart) + "&rth=" + reqRth + "&watch=0" + qChartReq, opts).then(function (res) {
      return res && res.ok ? res.json() : null;
    }).then(function (data) {
      if (!data) return;
      _stockFetchAt[sym] = Date.now();
      var details = ctx.getStockDetails ? ctx.getStockDetails() : null;
      if (details) {
        if (window.DeskDetail && window.DeskDetail.mergeStockDetailPayload) {
          mergeStockDetailPayload(sym, data, ctx);
        } else {
          details[sym] = data;
        }
      }
      if ((ctx.detailStill && !ctx.detailStill(sym)) || !body.isConnected) return;
      if (body.getAttribute && body.getAttribute("data-lb-sym") && body.getAttribute("data-lb-sym") !== sym) return;
      var lines = ((data.company || {}).rows || []).filter(function (r) { return r && r.label; });
      if (window.DeskLongbridge && DeskLongbridge.patchQuoteStream) {
        DeskLongbridge.patchQuoteStream(body, ctx.detailCtx(row), { slots: ["tech", "sr", "profile"], profileFields: mergeProfile(base, lines) });
      }
    }).catch(function () {});
  }

  function _filterNewsForSym(allItems, symbol, ctx) {
    var rows = (ctx.getRows && ctx.getRows()) || [];
    var stockDetails = (ctx.getStockDetails && ctx.getStockDetails()) || {};
    var rowObj = rows.filter(function (r) { return r && r.symbol === symbol; })[0] || {};
    var det = stockDetails[symbol] || {};
    var symName = String(rowObj.name || (det.header && det.header.name_en) || "").replace(/（.*?）/g, "").trim();
    var symZh = (det.header && det.header.name_zh) || "";
    if (!symZh) {
      var zhM = String(rowObj.name || "").match(/（([^）]+)）/);
      if (zhM) symZh = zhM[1];
    }
    return (allItems || []).filter(function (item) {
      if (window.DeskAnalysis && DeskAnalysis.newsMatchesSymbol) {
        return DeskAnalysis.newsMatchesSymbol(item, symbol, symName, symZh);
      }
      var syms = item.symbols || [];
      if (syms.indexOf(symbol) >= 0) return true;
      return new RegExp("(?<![A-Za-z])" + symbol.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "(?![A-Za-z])").test(String(item.title || "") + " " + String(item.title_zh || ""));
    });
  }

  function loadNewsEnrich(symbol, row, body, ctx) {
    if (!symbol || !body || (window.featureOn && !window.featureOn("news"))) return;
    var sym = String(symbol).trim().toUpperCase();
    var now = Date.now();
    if (_newsCache.items && (now - _newsCache.at) < 60000) {
      if (window.DeskLongbridge && DeskLongbridge.patchQuoteStream) {
        DeskLongbridge.patchQuoteStream(body, ctx.detailCtx(row), { slots: ["news"], newsItems: _filterNewsForSym(_newsCache.items, sym, ctx) });
      }
      return;
    }
    if (_newsFetchCtrl) { try { _newsFetchCtrl.abort(); } catch (_e) {} }
    _newsFetchCtrl = typeof AbortController !== "undefined" ? new AbortController() : null;
    var opts = { credentials: "same-origin" };
    if (_newsFetchCtrl) opts.signal = _newsFetchCtrl.signal;
    fetch("/api/news", opts).then(function (res) {
      return res && res.ok ? res.json() : null;
    }).then(function (data) {
      if (!data) return;
      _newsCache = { at: Date.now(), items: data.items || [] };
      if ((ctx.detailStill && !ctx.detailStill(sym)) || !body.isConnected) return;
      if (body.getAttribute && body.getAttribute("data-lb-sym") && body.getAttribute("data-lb-sym") !== sym) return;
      if (window.DeskLongbridge && DeskLongbridge.patchQuoteStream) {
        DeskLongbridge.patchQuoteStream(body, ctx.detailCtx(row), { slots: ["news"], newsItems: _filterNewsForSym(_newsCache.items, sym, ctx) });
      }
    }).catch(function () {});
  }

  function loadProfile(symbol, body, base, ctx) {
    loadStockEnrich(symbol, { symbol: symbol, name: symbol }, body, ctx);
  }

  function loadNews(symbol, body, ctx) {
    loadNewsEnrich(symbol, { symbol: symbol, name: symbol }, body, ctx);
  }

  function _preserveActiveTechIfStaleDay(prevDet, incomingTech, dataChartView) {
    var prevTech = prevDet && prevDet.analysis && prevDet.analysis.technical;
    if (!prevTech || !prevTech.active_timeframe || !incomingTech || incomingTech.active_timeframe) return incomingTech;
    var curP = (typeof window !== "undefined" && window.DeskChartConfig && typeof window.DeskChartConfig.getPeriod === "function")
      ? String(window.DeskChartConfig.getPeriod() || "day").toLowerCase()
      : "day";
    var incomingView = String(dataChartView || incomingTech.chart_view || "day").toLowerCase();
    var prevTf = String(prevTech.active_timeframe.timeframe || "").toLowerCase();
    if (curP !== "day" && incomingView === "day" && prevTf === curP) {
      return Object.assign({}, incomingTech, {
        chart_view: prevTech.chart_view || prevTf,
        chart_view_zh: prevTech.chart_view_zh || prevTech.active_timeframe.timeframe_zh || "",
        active_timeframe: prevTech.active_timeframe,
        resonance: prevTech.resonance || null
      });
    }
    return incomingTech;
  }

  function mergeStockDetailPayload(sym, data, ctx) {
    if (!sym || !data) return;
    var stockDetails = ctx.getStockDetails();
    var quotes = ctx.getQuotes();
    var metrics = ctx.getMetrics();
    var dataChartView = (data.chart && data.chart.view) || data.chart_view || "";
    if (data.analysis || data.company || data.picks) {
      var prevDet = stockDetails[sym];
      var nextDet = Object.assign({}, prevDet || {}, data);
      var nextAn = Object.assign({}, (prevDet && prevDet.analysis) || {}, data.analysis || {});
      var prevTl = prevDet && prevDet.analysis && prevDet.analysis.today_levels;
      var nextTl = data.analysis && data.analysis.today_levels;
      var hasPrevLadder = !!(prevTl && Array.isArray(prevTl.ladder) && prevTl.ladder.length);
      var hasNextLadder = !!(nextTl && Array.isArray(nextTl.ladder) && nextTl.ladder.length);
      var prevDay = (prevTl && prevTl.ref_trade_date) ? String(prevTl.ref_trade_date) : "";
      var nextDay = (nextTl && nextTl.ref_trade_date) ? String(nextTl.ref_trade_date) : "";
      var sameTradeDay = !prevDay || !nextDay || prevDay === nextDay;
      if (hasPrevLadder && !hasNextLadder && sameTradeDay) {
        nextAn.today_levels = prevTl;
      }
      if (nextAn.technical) {
        nextAn.technical = _preserveActiveTechIfStaleDay(prevDet, nextAn.technical, dataChartView);
      }
      if (data.analysis || nextAn.today_levels || nextAn.technical) nextDet.analysis = nextAn;
      stockDetails[sym] = nextDet;
      if (nextAn.technical && nextAn.technical.daily && typeof window !== "undefined" && window.DeskTech && window.DeskTech.ingestSingle) {
        window.DeskTech.ingestSingle(sym, nextAn.technical.daily);
      }
    } else if (data.technical && typeof data.technical === "object") {
      var prevD2 = stockDetails[sym] || {};
      var prevAn = prevD2.analysis && typeof prevD2.analysis === "object" ? prevD2.analysis : {};
      var nextTech = _preserveActiveTechIfStaleDay(prevD2, data.technical, dataChartView);
      stockDetails[sym] = Object.assign({}, prevD2, { analysis: Object.assign({}, prevAn, { technical: nextTech }) });
      if (nextTech.daily && typeof window !== "undefined" && window.DeskTech && window.DeskTech.ingestSingle) {
        window.DeskTech.ingestSingle(sym, nextTech.daily);
      }
    }
    var dq = data.quote;
    if (dq && typeof dq === "object") {
      var prevQ = quotes[sym] || {};
      var dqTs = Number(dq.quote_ts || 0);
      var prevTs = Number(prevQ.quote_ts || 0);
      var staleDetail = dqTs > 0 && prevTs > 0 && dqTs < prevTs;
      if (!staleDetail) {
        var merged = Object.assign({}, prevQ);
        var hasLiveQuote = prevQ.last != null && !prevQ.stale && !prevQ.prior_close && prevQ.price_source !== "bar_close" && prevQ.price_source !== "ib_close" && prevQ.label && !/收盘$/.test(String(prevQ.label));
        var hasDqLast = dq.last != null && dq.last !== "" && isFinite(Number(dq.last));
        var isPosNote = !!(dq.price_note && String(dq.price_note).indexOf("持仓") >= 0);
        var isOfflineNote = !!(dq.price_note && (String(dq.price_note).indexOf("未连接") >= 0 || String(dq.price_note).indexOf("离线") >= 0 || dq.status === "offline"));
        var blockedByNote = !!(dq.price_note && (hasLiveQuote || (!isPosNote && !isOfflineNote)));
        var clearToNone = (dq.price_source === "none") || (hasLiveQuote && blockedByNote && dqTs > 0 && dqTs >= prevTs);
        var allowLast = hasDqLast && !blockedByNote && !clearToNone && (!hasLiveQuote || (dqTs > 0 && dqTs >= prevTs));
        if (clearToNone) {
          merged.last = null; merged.chg = null; merged.pct = null; merged.label = "";
          merged.price_source = "none"; merged.stale = !!dq.stale; merged.prior_close = false;
          delete merged.price_date; delete merged.last_ts;
          if (dqTs > 0) merged.quote_ts = dqTs;
        } else {
          if (!hasLiveQuote && blockedByNote && !merged.price_source) merged.price_source = "none";
        }
        if (allowLast && !clearToNone) {
          merged.last = Number(dq.last);
          var nonLiveSrc = dq.price_source === "bar_close" || dq.price_source === "ib_close" || dq.price_source === "stale_cache" || dq.price_source === "stale_quote";
          if (dq.change != null && !isNaN(Number(dq.change))) merged.chg = Number(dq.change);
          else if (dq.change === null && (nonLiveSrc || dq.prior_close)) merged.chg = null;
          if (dq.change_pct != null && !isNaN(Number(dq.change_pct))) merged.pct = Number(dq.change_pct) * 100;
          else if (dq.change_pct === null && (nonLiveSrc || dq.prior_close)) merged.pct = null;
          if (dq.display_label) merged.label = dq.display_label;
          else if (isPosNote || (dq.price_source !== "bar_close" && dq.price_source !== "ib_close")) merged.label = "";
          if (dq.last_ts != null && !isNaN(Number(dq.last_ts))) merged.last_ts = Number(dq.last_ts); else delete merged.last_ts;
          if (dq.price_source != null) merged.price_source = dq.price_source; else merged.price_source = isPosNote ? "position" : (isOfflineNote ? "stale_cache" : (dq.last_ts ? "session" : ""));
          if (dq.price_date != null) merged.price_date = dq.price_date; else delete merged.price_date;
          if (dq.prior_close != null) merged.prior_close = !!dq.prior_close; else if (dq.status === "live") merged.prior_close = false;
          if (dq.stale != null) merged.stale = !!dq.stale; else if (isOfflineNote) merged.stale = true; else if (dq.status && dq.status !== "none") merged.stale = false;
          if (dq.delayed != null) merged.delayed = !!dq.delayed; else if (dq.status === "delayed") merged.delayed = true; else if (dq.status === "live" || dq.status === "frozen") merged.delayed = false;
          if (dq.frozen != null) merged.frozen = !!dq.frozen; else if (dq.status === "frozen") merged.frozen = true; else if (dq.status === "live" || dq.status === "delayed") merged.frozen = false;
          if (dqTs > 0) merged.quote_ts = dqTs;
        }
        if (dq.open != null && !isNaN(Number(dq.open))) merged.open = Number(dq.open);
        if (dq.high != null && !isNaN(Number(dq.high))) merged.high = Number(dq.high);
        if (dq.low != null && !isNaN(Number(dq.low))) merged.low = Number(dq.low);
        if (dq.prev_close != null && !isNaN(Number(dq.prev_close))) merged.prev = Number(dq.prev_close);
        if (dq.volume != null && !isNaN(Number(dq.volume))) merged.vol = Number(dq.volume);
        if (dq.bid != null && !isNaN(Number(dq.bid))) merged.bid = Number(dq.bid);
        if (dq.ask != null && !isNaN(Number(dq.ask))) merged.ask = Number(dq.ask);
        if (dq.bid_size != null && !isNaN(Number(dq.bid_size))) merged.bid_size = Number(dq.bid_size);
        if (dq.ask_size != null && !isNaN(Number(dq.ask_size))) merged.ask_size = Number(dq.ask_size);
        if ((merged.amt == null || dq.volume != null) && merged.last != null && merged.vol != null && merged.last > 0 && merged.vol > 0) {
          merged.amt = merged.last * merged.vol;
        }
        quotes[sym] = merged;
      }
    }
    var dv = data.analysis && data.analysis.valuation;
    if (dv && typeof dv === "object") {
      var prevM = metrics[sym] || {};
      var mergedM = Object.assign({}, prevM);
      if (dv.mcap != null) mergedM.mcap = dv.mcap;
      if (dv.shares != null) mergedM.shares = dv.shares;
      if (dv.pe_ttm != null) mergedM.pe = dv.pe_ttm;
      if (dv.eps_ttm != null) mergedM.eps = dv.eps_ttm;
      if (dv.pb != null) mergedM.pb = dv.pb;
      if (dv.bps != null) mergedM.bps = dv.bps;
      if (dv.dy_ttm != null) mergedM.dy = dv.dy_ttm;
      metrics[sym] = mergedM;
    }
    ctx.onStockMerged(sym, esc);
  }

  var NARROW_SPLIT_W = 1280;

  function isNarrowSplit() {
    return typeof window !== "undefined" && Number(window.innerWidth) > 0 && Number(window.innerWidth) < NARROW_SPLIT_W;
  }

  function paintDetailFacts(row, ctx) {
    if (!row || !window.DeskLongbridge) return;
    var html = DeskLongbridge.factsHtml(ctx.detailCtx(row));
    var listFacts = document.getElementById("desk-detail-facts");
    var isListActive = row.symbol === ctx.getSelected() && ctx.isListHash(ctx.hashPage());
    var isSharedActive = !!(ctx.getSharedDetailSym && row.symbol === ctx.getSharedDetailSym() && ctx.isBooksHash(ctx.hashPage()));
    if (listFacts && (isListActive || isSharedActive) && !ctx.stockSymbol()) listFacts.innerHTML = html;
    var stockFacts = document.getElementById("s-detail-facts");
    if (stockFacts && row.symbol === ctx.stockSymbol()) stockFacts.innerHTML = html;
  }

  function paintTabInto(row, body, ctx) {
    if (!body || !row || !window.DeskLongbridge) return;
    if (body.id === "desk-detail-body") syncInspectorWsDetail(row.symbol, body);
    var baseProf = profileFields(row, ctx.getMetrics());
    var det = ctx.getStockDetails && ctx.getStockDetails()[row.symbol];
    var profMerged = det && det.company && det.company.rows ? mergeProfile(baseProf, det.company.rows) : baseProf;
    var newsItems = _newsCache.items ? _filterNewsForSym(_newsCache.items, row.symbol, ctx) : [];
    if (DeskLongbridge.patchQuoteStream) {
      DeskLongbridge.patchQuoteStream(body, ctx.detailCtx(row), { slots: ["tech", "sr", "greeks", "bbo", "tape", "flow", "news", "profile"], profileFields: profMerged, newsItems: newsItems });
    } else {
      body.innerHTML = DeskLongbridge.marketHtml(ctx.detailCtx(row));
    }
    loadNewsEnrich(row.symbol, row, body, ctx);
  }

  function paintTabLocalOnly(row, body, ctx) {
    if (!body || !row || !window.DeskLongbridge) return;
    if (body.id === "desk-detail-body") syncInspectorWsDetail(row.symbol, body);
    var host = document.getElementById("desk-dtabs");
    if (host) { host.hidden = true; host.innerHTML = ""; }
    var baseProf = profileFields(row, ctx.getMetrics());
    if (DeskLongbridge.patchQuoteStream) {
      DeskLongbridge.patchQuoteStream(body, ctx.detailCtx(row), { profileFields: baseProf, newsItems: _newsCache.items ? _filterNewsForSym(_newsCache.items, row.symbol, ctx) : [] });
    } else {
      body.innerHTML = DeskLongbridge.marketHtml(ctx.detailCtx(row));
    }
  }

  function paintPreview(symbol, ctx) {
    if (!symbol || !ctx) return;
    var row = ctx.rowForSymbol ? ctx.rowForSymbol(symbol) : { symbol: symbol, name: symbol };
    if (!row) return;
    var el = document.getElementById("detail");
    if (!el) return;
    if (el.setAttribute) el.setAttribute("data-sym", row.symbol);
    var q = (ctx.getQuotes ? ctx.getQuotes()[row.symbol] : null) || {};
    var tone = ctx.priceTone ? ctx.priceTone(q) : "";
    var posHtml = holdingBadgeHtml(row.symbol, ctx.getPositions ? ctx.getPositions() : []);
    var head = document.getElementById("desk-detail-head");
    if (head) {
      var topHtml = (ctx.logoHtml ? ctx.logoHtml(row) : "") + '<span class="n">' + esc(row.name || row.symbol) + '</span><span class="c">' + esc(row.symbol) + "</span>";
      var pxText = q.last == null ? "--" : ctx.fmtNum(q.last, 2);
      var chText = ctx.chHtml ? ctx.chHtml(q, tone) : "";
      if (typeof window !== "undefined" && window.DeskInspector && window.DeskInspector.syncHeader) {
        window.DeskInspector.syncHeader(head, {
          symbol: row.symbol, topHtml: topHtml, pxText: pxText, tone: tone, chHtml: chText,
          quote: q, holdingHtml: posHtml,
          activeMode: el.classList && el.classList.contains("is-ticket-mode") ? "ticket" : "quote"
        });
      } else {
        head.innerHTML = '<div class="dh-top">' + topHtml + '</div><div class="dp"><span class="px num ' + tone + '">' + esc(pxText) + "</span>" + chText + posHtml + "</div>";
      }
    }
    var slot = document.getElementById("desk-ticket-slot");
    if (slot) slot.innerHTML = "";
    paintDetailFacts(row, ctx);
    paintTabLocalOnly(row, document.getElementById("desk-detail-body"), ctx);
    if (typeof window !== "undefined" && window.DeskInspector) {
      if (window.DeskInspector.syncInspectorForSymbol) window.DeskInspector.syncInspectorForSymbol(row.symbol);
      else if (window.DeskInspector.syncActiveSymbol) window.DeskInspector.syncActiveSymbol(row.symbol);
    }
  }

  function paintTabs(row, ctx) {
    var host = document.getElementById("desk-dtabs");
    var body = document.getElementById("desk-detail-body");
    if (!window.DeskLongbridge) return;
    if (host) { host.hidden = true; host.innerHTML = ""; }
    paintTabInto(row, body, ctx);
  }

  function paintSelection(selected) {
    var tb = document.getElementById("desk-tb");
    if (tb) tb.querySelectorAll("tr[data-symbol]").forEach(function (tr) {
      tr.classList.toggle("sel", tr.getAttribute("data-symbol") === selected);
    });
    var grid = document.getElementById("grid");
    if (grid) grid.querySelectorAll(".gc").forEach(function (cell) {
      cell.classList.toggle("sel", cell.getAttribute("data-symbol") === selected);
    });
  }

  function scrollSelectedIntoView(ctx) {
    var selected = ctx.getSelected();
    if (ctx.getGridOn()) {
      var src = ctx.gridUniverse();
      var idx = -1;
      var lay = ctx.getGridLay();
      var n = [1, 2, 4, 6, 9].indexOf(lay) >= 0 ? lay : 9;
      for (var i = 0; i < src.length; i++) {
        if (src[i] && src[i].symbol === selected) idx = i;
      }
      if (idx >= 0) {
        var page = Math.floor(idx / n);
        if (page !== ctx.getGridPage()) {
          ctx.setGridPage(page);
          ctx.renderGrid();
          return;
        }
      }
    }
    var wrap = document.getElementById("desk-tablewrap");
    if (!wrap || !selected) return;
    var tr = wrap.querySelector('tr[data-symbol="' + selected + '"]');
    if (!tr) return;
    var top = tr.offsetTop || 0;
    var bottom = top + (tr.offsetHeight || 0);
    var viewTop = wrap.scrollTop || 0;
    var viewBot = viewTop + (wrap.clientHeight || 0);
    if (viewBot > 0 && bottom > viewBot) wrap.scrollTop = bottom - wrap.clientHeight;
    else if (top < viewTop) wrap.scrollTop = top;
    ctx.setListScrollTop(wrap.scrollTop || 0);
  }

  function openDetail(symbol, ctx, opts) {
    if (ctx.getDetailOpenSymbol() === symbol) {
      if (!ctx.getSharedDetailSym() && !ctx.isBooksHash(ctx.hashPage())) ctx.syncPresence();
      return;
    }
    var lc = ctx.lifecycle();
    lc.closeView("desk-detail");
    ctx.setDetailOpenSymbol(symbol);
    var sc = lc.openView("desk-detail");
    var hold = [ctx.getMetrics()[symbol] || null, ctx.getQuotes()[symbol] || null];
    ctx.setDetailHold(hold);
    if (sc.hold) sc.hold("detail", hold);
    sc.track(function () {
      hold.length = 0;
      if (ctx.getDetailOpenSymbol() === symbol) ctx.setDetailOpenSymbol("");
      ctx.abortDetailFetch();
      ctx.releaseDetailWatch();
      syncInspectorWsDetail("", null);
    });
    if (!window.__DESK_TEST) {
      var mMap = ctx.getMetrics ? ctx.getMetrics() : null;
      if (mMap && !Object.keys(mMap).length && ctx.loadMetrics) {
        var nowM = Date.now();
        if (!openDetail._metricsAt || nowM - openDetail._metricsAt > 10000) {
          openDetail._metricsAt = nowM;
          ctx.loadMetrics(null);
        }
      }
      var detMap = ctx.getStockDetails ? ctx.getStockDetails() : {};
      var qCur = (ctx.getQuotes ? ctx.getQuotes()[symbol] : null) || {};
      openDetail._fetchedAt = openDetail._fetchedAt || {};
      var nowA = Date.now();
      var lastA = openDetail._fetchedAt[symbol] || 0;
      var staleOpen = qCur.open == null && (!lastA || nowA - lastA > 30000);
      if (ctx.loadStockAnalysis && (!detMap[symbol] || staleOpen)) {
        openDetail._fetchedAt[symbol] = nowA;
        ctx.loadStockAnalysis(symbol);
      }
    }
    if (!ctx.getSharedDetailSym() && !ctx.isBooksHash(ctx.hashPage())) {
      clearTimeout(openDetail._tapeTimer);
      if (window.__DESK_TEST) ctx.syncPresence();
      else if (opts && opts.fromKey) openDetail._tapeTimer = setTimeout(function () { ctx.syncPresence(); }, 600);
      else ctx.syncPresence();
    }
  }

  function cleanSym(raw) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.cleanSymbol) {
      return window.DeskCore.cleanSymbol(raw);
    }
    return String(raw == null ? "" : raw).trim().toUpperCase().replace(/ /g, ".");
  }

  function resolvePositions(positions) {
    if (Array.isArray(positions) && positions.length) return positions;
    if (typeof window !== "undefined" && window.DeskBooks && typeof window.DeskBooks.positions === "function") {
      return window.DeskBooks.positions() || [];
    }
    return [];
  }

  function computeHolding(symbol, positions) {
    var sym = cleanSym(symbol);
    var out = {
      symbol: sym,
      hasAny: false,
      stkQty: 0,
      stkAvg: null,
      stkPnl: 0,
      optCount: 0,
      optAvg: null,
      totalPnl: 0,
      hasPnl: false,
      primaryOpt: null
    };
    if (!sym) return out;
    var list = resolvePositions(positions);
    var stkCostSum = 0;
    var stkQtyAbs = 0;
    var optCostSum = 0;
    var optQtyAbs = 0;
    list.forEach(function (p) {
      if (!p || p.is_locked_grant) return;
      if (cleanSym(p.symbol) !== sym) return;
      var q = Number(p.qty || 0);
      if (!isFinite(q) || Math.abs(q) < 1e-9) return;
      var isOpt = String(p.sec_type || "").toUpperCase() === "OPT";
      var mult = isOpt ? (Number(p.multiplier) || 100) : 1;
      var avgRaw = Number(p.avg_cost);
      var avgUnit = isFinite(avgRaw) && avgRaw > 0 ? (isOpt ? avgRaw / mult : avgRaw) : null;
      var pnl = Number(p.unrealized_pnl);
      if (isFinite(pnl)) {
        out.totalPnl += pnl;
        out.hasPnl = true;
      }
      if (isOpt) {
        out.optCount += q;
        if (!out.primaryOpt) out.primaryOpt = p;
        if (avgUnit != null) {
          optCostSum += avgUnit * Math.abs(q);
          optQtyAbs += Math.abs(q);
        }
      } else {
        out.stkQty += q;
        if (isFinite(pnl)) out.stkPnl += pnl;
        if (avgUnit != null) {
          stkCostSum += avgUnit * Math.abs(q);
          stkQtyAbs += Math.abs(q);
        }
      }
      out.hasAny = true;
    });
    if (stkQtyAbs > 0) out.stkAvg = stkCostSum / stkQtyAbs;
    if (optQtyAbs > 0) out.optAvg = optCostSum / optQtyAbs;
    return out;
  }

  function fmtPosQty(v) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.fmtQty) {
      return window.DeskCore.fmtQty(v);
    }
    var n = Number(v);
    if (!isFinite(n)) return "--";
    return Math.abs(n - Math.round(n)) < 1e-9 ? String(Math.round(n)) : String(Math.round(n * 10000) / 10000);
  }

  function fmtPosMoney(v, signed) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.fmtMoney) {
      return window.DeskCore.fmtMoney(v, signed, true);
    }
    var n = Number(v);
    if (!isFinite(n)) return "--";
    var abs = Math.abs(n).toFixed(2);
    if (n < 0) return "-$" + abs;
    if (signed && n > 0) return "+$" + abs;
    return "$" + abs;
  }

  function holdingBadgeHtml(symbol, positions) {
    var h = computeHolding(symbol, positions);
    if (!h.hasAny) return "";
    var qtyText = "";
    if (Math.abs(h.stkQty) > 1e-9) {
      qtyText = fmtPosQty(h.stkQty) + "股" + (Math.abs(h.optCount) > 1e-9 ? " +" + fmtPosQty(h.optCount) + "期" : "");
    } else {
      qtyText = "期权 " + fmtPosQty(h.optCount) + "张";
    }
    var avgVal = Math.abs(h.stkQty) > 1e-9 ? h.stkAvg : h.optAvg;
    var avgText = avgVal != null ? fmtPosMoney(avgVal, false) : "--";
    var pnlHtml = "--";
    if (h.hasPnl) {
      if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.fmtTruncMoneyHtml) {
        pnlHtml = window.DeskCore.fmtTruncMoneyHtml(h.totalPnl, { trunc: true, signed: true, currency: "$", cls: "v", autoTone: true, tipPrefix: "精确值 " });
      } else {
        var pnlTone = h.totalPnl > 0 ? "up" : (h.totalPnl < 0 ? "down" : "");
        pnlHtml = '<span class="v ' + pnlTone + '">' + esc(fmtPosMoney(h.totalPnl, true)) + "</span>";
      }
    } else {
      pnlHtml = '<span class="v">--</span>';
    }
    return '<div class="dp-pos num" data-holding-sym="' + esc(h.symbol) + '">'
      + '<span class="dp-pos-i"><span class="k">持仓</span><span class="v">' + esc(qtyText) + "</span></span>"
      + '<span class="dp-pos-i"><span class="k">成本</span><span class="v">' + esc(avgText) + "</span></span>"
      + '<span class="dp-pos-i"><span class="k">浮盈</span>' + pnlHtml + "</span>"
      + "</div>" + holdingLegsHtml(symbol, positions);
  }

  /* 股票和期权都有时，一笔一张卡 */
  function holdingLegsHtml(symbol, positions) {
    var sym = cleanSym(symbol);
    return resolvePositions(positions).filter(function (p) { return p && !p.is_locked_grant && cleanSym(p.symbol) === sym && Math.abs(Number(p.qty) || 0) > 1e-9; }).map(function (p) {
      var opt = String(p.sec_type || "").toUpperCase() === "OPT", exp = String(p.expiry || "").replace(/-/g, ""), pnl = Number(p.unrealized_pnl);
      var name = opt ? [exp.slice(4, 6) + "/" + exp.slice(6, 8), Number(p.strike) + String(p.right || "").slice(0, 1).toUpperCase()].join(" ") : "股票";
      var avg = Number(p.avg_cost) / (opt ? Number(p.multiplier) || 100 : 1);
      return '<div class="dp-leg num" data-pos-leg="1"><b>' + esc(name) + "</b><span>" + esc(fmtPosQty(p.qty)) + (opt ? "张" : "股") + " @ " + esc(avg > 0 ? fmtPosMoney(avg, false) : "--") + "</span>" +
        '<b class="' + (pnl > 0 ? "up" : pnl < 0 ? "down" : "") + '">' + esc(p.unrealized_pnl == null ? "--" : fmtPosMoney(pnl, true)) + "</b></div>";
    }).join("");
  }

  function tradeBarHtml(symbol, holdingOrPositions) {
    var sym = cleanSym(symbol);
    if (!sym) return "";
    var h = (holdingOrPositions && typeof holdingOrPositions === "object" && !Array.isArray(holdingOrPositions) && "hasAny" in holdingOrPositions)
      ? holdingOrPositions
      : computeHolding(sym, holdingOrPositions);
    var extra = h && h.hasAny
      ? '<button type="button" class="tbtn sub close" data-trade-drawer="close" data-trade-sym="' + esc(sym) + '">平仓</button>'
        + '<button type="button" class="tbtn sub" data-trade-drawer="oca" data-trade-sym="' + esc(sym) + '">止盈止损</button>'
      : "";
    return '<div class="trade-bar" data-trade-bar="' + esc(sym) + '">'
      + '<button type="button" class="tbtn buy" data-trade-drawer="buy" data-trade-sym="' + esc(sym) + '">买入</button>'
      + '<button type="button" class="tbtn sell" data-trade-drawer="sell" data-trade-sym="' + esc(sym) + '">卖出</button>'
      + '<button type="button" class="tbtn opt" data-trade-drawer="opt" data-trade-sym="' + esc(sym) + '">期权交易</button>'
      + extra
      + "</div>";
  }

  function buildTradeDrawerSpec(symbol, action, positions) {
    var sym = cleanSym(symbol);
    var act = String(action || "buy").toLowerCase();
    if (!sym) return null;
    if (act === "opt") return { symbol: sym, secType: "OPT", action: "buy" };
    if (act === "close" || act === "oca") {
      var h = computeHolding(sym, positions);
      if (Math.abs(h.stkQty) <= 1e-9 && h.primaryOpt) {
        var p = h.primaryOpt;
        var mult = Number(p.multiplier || 100);
        var rawAvg = Number(p.avg_cost || 0);
        var avg = mult > 0 ? rawAvg / mult : rawAvg;
        var exp = String(p.expiry || "").replace(/-/g, "");
        var st = Number(p.strike || 0);
        var rt = String(p.right || "").toUpperCase().slice(0, 1);
        return {
          symbol: sym,
          secType: "OPT",
          expiry: exp,
          strike: st,
          right: rt,
          conId: Number(p.con_id || 0),
          action: act,
          position: {
            qty: Number(p.qty || 0),
            avg: avg,
            pnl: Number(p.unrealized_pnl || 0),
            sec_type: "OPT",
            multiplier: mult,
            expiry: exp,
            strike: st,
            right: rt
          }
        };
      }
      if (Math.abs(h.stkQty) > 1e-9) {
        return {
          symbol: sym,
          secType: "STK",
          action: act,
          position: {
            qty: h.stkQty,
            avg: h.stkAvg || 0,
            pnl: h.stkPnl,
            sec_type: "STK",
            multiplier: 1
          }
        };
      }
    }
    var hBuy = computeHolding(sym, positions);
    if (Math.abs(hBuy.stkQty) > 1e-9) {
      return {
        symbol: sym,
        secType: "STK",
        action: act,
        position: { qty: hBuy.stkQty, avg: hBuy.stkAvg || 0, pnl: hBuy.stkPnl, sec_type: "STK", multiplier: 1 }
      };
    }
    return { symbol: sym, secType: "STK", action: act };
  }

  window.DeskDetail = {
    NARROW_SPLIT_W: NARROW_SPLIT_W,
    isNarrowSplit: isNarrowSplit,
    clampDetailPaneW: clampDetailPaneW,
    bindDetailGrip: bindDetailGrip,
    profileFields: profileFields,
    mergeProfile: mergeProfile,
    loadProfile: loadProfile,
    loadNews: loadNews,
    syncInspectorWsDetail: syncInspectorWsDetail,
    mergeStockDetailPayload: mergeStockDetailPayload,
    paintDetailFacts: paintDetailFacts,
    paintTabInto: paintTabInto,
    paintTabLocalOnly: paintTabLocalOnly,
    paintPreview: paintPreview,
    paintTabs: paintTabs,
    paintSelection: paintSelection,
    scrollSelectedIntoView: scrollSelectedIntoView,
    openDetail: openDetail,
    computeHolding: computeHolding,
    holdingBadgeHtml: holdingBadgeHtml,
    tradeBarHtml: tradeBarHtml,
    buildTradeDrawerSpec: buildTradeDrawerSpec
  };
})();
