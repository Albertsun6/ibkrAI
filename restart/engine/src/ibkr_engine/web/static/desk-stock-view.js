/* 个股详情壳层编排与跨页共享右侧迷你详情（window.DeskStockView）。 */
(function () {
  "use strict";

  var STOCK_PANE_TABS = ["图表", "期权链", "今日", "财务", "估值", "档案", "简况"];
  var activeStockSym = "";
  var keepingSameStockOpt = false;

  function $(id) { return document.getElementById(id); }

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.esc) {
      return window.DeskCore.esc(value);
    }
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function holdingHtml(sym, ctx) {
    if (!window.DeskDetail || !DeskDetail.holdingBadgeHtml) return "";
    return DeskDetail.holdingBadgeHtml(sym, ctx.getPositions ? ctx.getPositions() : []);
  }

  function tradeSlotHtml(sym, ctx) {
    if (!window.DeskDetail || !DeskDetail.tradeBarHtml) return "";
    return DeskDetail.tradeBarHtml(sym, ctx.getPositions ? ctx.getPositions() : []);
  }

  function inspFooterHtml(q, detailEl) {
    if (!window.DeskInspector || !DeskInspector.headerFooterHtml) return "";
    var isTk = !!(detailEl && detailEl.classList && detailEl.classList.contains("is-ticket-mode"));
    return DeskInspector.headerFooterHtml(q, isTk ? "ticket" : "quote");
  }

  function paintSharedDetailQuote(ctx) {
    var sym = ctx.getSharedDetailSym();
    var row = ctx.getSharedDetailRow();
    if (!sym || !row) return;
    var q = ctx.getQuotes()[sym] || {};
    var tone = ctx.priceTone(q);
    var head = $("desk-detail-head");
    if (head) {
      var topHtml = ctx.logoHtml(row) + '<span class="n">' + esc(row.name || row.symbol) + '</span><span class="c">' + esc(row.symbol) + "</span>";
      var pxText = q.last == null ? "--" : ctx.fmtNum(q.last, 2);
      var chText = ctx.chHtml(q, tone);
      var posHtml = holdingHtml(row.symbol, ctx);
      var det = $("detail");
      if (window.DeskInspector && DeskInspector.syncHeader) {
        DeskInspector.syncHeader(head, {
          symbol: row.symbol, topHtml: topHtml, pxText: pxText, tone: tone, chHtml: chText,
          quote: q, holdingHtml: posHtml,
          activeMode: det && det.classList && det.classList.contains("is-ticket-mode") ? "ticket" : "quote"
        });
      } else {
        head.innerHTML = '<div class="dh-top">' + topHtml + '</div><div class="dp"><span class="px num ' + tone + '">' + esc(pxText) + "</span>" + chText + posHtml + "</div>" + inspFooterHtml(q, det);
      }
    }
    ctx.paintDetailFacts(row);
    var market = $("desk-detail-body");
    if (market && window.DeskLongbridge) {
      if (DeskLongbridge.patchQuoteStream) DeskLongbridge.patchQuoteStream(market, ctx.detailCtx(row));
      else market.innerHTML = DeskLongbridge.marketHtml(ctx.detailCtx(row));
    }
  }

  function _applySharedDom(sym, containerEl, fallbackRow, seedQuote, ctx) {
    var el = $("detail");
    if (!el || !sym) return null;
    if (containerEl) {
      if (!ctx.getDetailHome()) ctx.setDetailHome({ parent: el.parentNode, next: el.nextSibling });
      if (el.parentNode !== containerEl) containerEl.appendChild(el);
    }
    if (el.setAttribute) el.setAttribute("data-sym", sym);
    ctx.setSharedDetailSym(sym);
    var rows = ctx.getRows();
    var found = rows.filter(function (item) { return item.symbol === sym; })[0] || {
      symbol: sym,
      name: (fallbackRow && (fallbackRow.name || fallbackRow.display_name)) || sym
    };
    ctx.setSharedDetailRow(found);
    if (seedQuote && typeof seedQuote === "object") {
      var quotes = ctx.getQuotes();
      if (seedQuote._seedOnly) {
        if (!quotes[sym] || quotes[sym].last == null) {
          var cleanSeed = Object.assign({}, seedQuote);
          delete cleanSeed._seedOnly;
          quotes[sym] = Object.assign({}, quotes[sym] || {}, cleanSeed);
        }
      } else {
        quotes[sym] = Object.assign({}, quotes[sym] || {}, seedQuote);
      }
    }
    el.classList.add("on");
    if (el.style) el.style.width = "100%";
    paintSharedDetailQuote(ctx);
    var slot = $("desk-ticket-slot");
    if (slot) slot.innerHTML = "";
    return found;
  }

  function previewSharedDetail(sym, fallbackRow, seedQuote, ctx) {
    var containerEl = $("books-detail-slot") || (($("detail") && $("detail").parentNode) || null);
    var found = _applySharedDom(sym, containerEl, fallbackRow, seedQuote, ctx);
    if (!found) return;
    if (ctx.getDTab && ctx.getDTab() !== "行情" && window.DeskDetail && DeskDetail.paintTabLocalOnly) {
      DeskDetail.paintTabLocalOnly(found, $("desk-detail-body"), ctx);
    }
  }

  function mountSharedDetail(sym, containerEl, fallbackRow, seedQuote, ctx, opts) {
    var found = _applySharedDom(sym, containerEl, fallbackRow, seedQuote, ctx);
    if (!found) return;
    ctx.openDetail(found.symbol);
    ctx.paintTabs(found);
    if (window.DeskInspector) {
      if (opts && opts.forceMode === "ticket" && DeskInspector.enterTicketForSymbol) {
        DeskInspector.enterTicketForSymbol(found.symbol, { force: true });
      } else if (DeskInspector.syncInspectorForSymbol) {
        DeskInspector.syncInspectorForSymbol(found.symbol);
      } else if (DeskInspector.syncActiveSymbol) {
        DeskInspector.syncActiveSymbol(found.symbol);
      }
    }
  }

  function updateSharedDetailQuote(sym, q, ctx) {
    if (!sym || !q || typeof q !== "object") return;
    var quotes = ctx.getQuotes();
    quotes[sym] = Object.assign({}, quotes[sym] || {}, q);
    if (ctx.getSharedDetailSym() === sym) {
      paintSharedDetailQuote(ctx);
    }
  }

  function updateSharedDetailBook(nextBook, ctx) {
    if (!nextBook || typeof nextBook !== "object") return;
    ctx.setBook(nextBook);
    var row = ctx.getSharedDetailRow();
    if (ctx.getSharedDetailSym() && row) {
      var market = $("desk-detail-body");
      if (market && window.DeskLongbridge) {
        if (DeskLongbridge.patchQuoteStream) DeskLongbridge.patchQuoteStream(market, ctx.detailCtx(row), { slots: ["bbo", "tape", "flow"] });
        else market.innerHTML = DeskLongbridge.marketHtml(ctx.detailCtx(row));
      }
    }
  }

  function restoreSharedDetail(ctx) {
    var el = $("detail");
    if (!el) return;
    var home = ctx.getDetailHome();
    if (home && home.parent && el.parentNode !== home.parent) {
      home.parent.insertBefore(el, home.next || null);
    }
    if (ctx.getSharedDetailSym()) {
      ctx.setSharedDetailSym("");
      ctx.setSharedDetailRow(null);
      if (el.style) el.style.width = "";
      el.classList.remove("on");
      ctx.closeDetail();
      if (typeof window !== "undefined" && window.DeskDetail && window.DeskDetail.syncInspectorWsDetail) {
        window.DeskDetail.syncInspectorWsDetail("", null);
      }
    }
  }

  function loadTodayNews(sym, force, ctx) {
    if (window.featureOn && !window.featureOn("news")) return;
    if (!sym || (ctx.getTodayNewsFeed() && !force) || (ctx.getTodayNewsLoading() && !force)) return;
    ctx.setTodayNewsLoading(true);
    fetch("/api/news" + (force ? "?refresh=1" : ""), { credentials: "same-origin" }).then(function (res) {
      return res && res.ok ? res.json() : null;
    }).then(function (data) {
      ctx.setTodayNewsLoading(false);
      if (!data) return;
      ctx.setTodayNewsFeed(data);
      if (ctx.stockSymbol() === sym && window._sTab === "今日") ctx.fillStockPane(sym);
    }).catch(function () { ctx.setTodayNewsLoading(false); });
  }

  function abortAnalysisFetch(ctx) {
    var ctrl = ctx.getAnalysisCtrl();
    if (!ctrl) return;
    try { ctrl.abort(); } catch (err) {}
    ctx.setAnalysisCtrl(null);
  }

  function applyStockDetailData(sym, data, ctx) {
    if (!sym || !data) return;
    if (window.DeskDetail) {
      DeskDetail.mergeStockDetailPayload(sym, data, ctx.detailModuleCtx());
      return;
    }
    var stockDetails = ctx.getStockDetails();
    var quotes = ctx.getQuotes();
    if (data.analysis || data.company || data.picks) stockDetails[sym] = data;
    else if (data.technical && typeof data.technical === "object") {
      var prevS = stockDetails[sym] || {};
      stockDetails[sym] = Object.assign({}, prevS, { analysis: Object.assign({}, prevS.analysis || {}, { technical: data.technical }) });
    }
    var dq = data.quote;
    if (dq && typeof dq === "object") {
      var prevQ = quotes[sym] || {};
      var dqTs = Number(dq.quote_ts || 0);
      var prevTs = Number(prevQ.quote_ts || 0);
      if (!(dqTs > 0 && prevTs > 0 && dqTs < prevTs)) {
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
        quotes[sym] = merged;
      }
    }
    ctx.detailModuleCtx().onStockMerged(sym);
  }

  function loadStockAnalysis(sym, ctx) {
    if (!sym) return;
    abortAnalysisFetch(ctx);
    var ctrl = window.AbortController ? new AbortController() : null;
    ctx.setAnalysisCtrl(ctrl);
    var opts = { credentials: "same-origin" };
    if (ctrl) opts.signal = ctrl.signal;
    var curP = (typeof window !== "undefined" && window.DeskChartConfig && typeof window.DeskChartConfig.getPeriod === "function" && window.DeskChartConfig.getPeriod()) || "day";
    var isDailyP = curP === "day" || curP === "week" || curP === "month" || curP === "quarter" || curP === "year";
    var prefs = (typeof window !== "undefined" && window.DeskChart && typeof window.DeskChart.getPrefs === "function") ? window.DeskChart.getPrefs() : null;
    var rthP = isDailyP ? 1 : ((prefs && prefs.rthOnly) ? 1 : 0);
    fetch("/api/stock/" + encodeURIComponent(sym) + "?chart=" + encodeURIComponent(curP) + "&rth=" + rthP + "&watch=0&chart_req=1", opts).then(function (res) {
      return res && res.ok ? res.json() : null;
    }).then(function (data) {
      if (data && data.ok) applyStockDetailData(sym, data, ctx);
    }).catch(function () {});
  }

  function writeStockTabs() {
    var tabs = $("s-tabs");
    if (!window._sTab || STOCK_PANE_TABS.indexOf(window._sTab) < 0) window._sTab = "图表";
    if (tabs) {
      tabs.innerHTML = STOCK_PANE_TABS.map(function (name) {
        return '<button type="button" class="st' + (name === window._sTab ? " on" : "") + '" data-st="' + name + '">' + name + "</button>";
      }).join("");
    }
    return STOCK_PANE_TABS.slice();
  }

  function refreshStockFacts(sym, ctx) {
    var row = ctx.getRows().filter(function (item) { return item.symbol === sym; })[0] || { symbol: sym, name: sym };
    writeStockTabs();
    ctx.paintDetailFacts(row);
    if (window._sTab && window._sTab !== "图表" && window._sTab !== "期权链") ctx.fillStockPane(sym);
  }

  function paintStockCore(q, ctx) {
    var el = $("s-core");
    if (!el) return;
    if (!ctx.getStockSimple()) {
      el.innerHTML = "";
      return;
    }
    q = q || {};
    var vol = q.vol == null || q.vol === "" ? "--" : ctx.fVol(q.vol);
    el.innerHTML = '<div class="ohlc num">' +
      '<span><span class="k">今开</span><span class="v">' + esc(ctx.fmtNum(q.open, 2)) + "</span></span>" +
      '<span><span class="k">最高</span><span class="v">' + esc(ctx.fmtNum(q.high, 2)) + "</span></span>" +
      '<span><span class="k">最低</span><span class="v">' + esc(ctx.fmtNum(q.low, 2)) + "</span></span>" +
      '<span><span class="k">昨收</span><span class="v">' + esc(ctx.fmtNum(q.prev, 2)) + "</span></span>" +
      '<span><span class="k">成交量</span><span class="v">' + esc(vol) + "</span></span>" +
      "</div>";
  }

  function paintStockHead(sym, ctx) {
    ctx.paintTopQuick();
    var q = ctx.getQuotes()[sym] || {};
    var named = ctx.getRows().filter(function (item) { return item.symbol === sym; })[0];
    var row = named || { symbol: sym, name: sym };
    var head = $("s-head");
    var tone = ctx.priceTone(q);
    if (head) {
      var simpleKey = ctx.getStockSimple() ? "1" : "0";
      var sameHead = head.getAttribute && head.getAttribute("data-sym") === sym && head.getAttribute("data-simple") === simpleKey && head.querySelector && head.querySelector("[data-follow-toggle]");
      var isFollowed = ctx.getFollowSymbols().indexOf(sym) >= 0;
      var lastTxt = q.last == null ? "--" : ctx.fmtNum(q.last, 2);
      if (sameHead) {
        var sqEl = head.querySelector(".sq");
        var chgEl = head.querySelector(".schg");
        var pctEl = head.querySelector(".spct");
        var sNmEl = head.querySelector(".snm");
        var simpNumEl = !ctx.getStockSimple() ? head.querySelector("[data-head-px]") : null;
        if (sNmEl) sNmEl.textContent = named && named.name ? named.name : "--";
        if (sqEl) { sqEl.textContent = lastTxt; sqEl.className = "sq num " + tone; }
        if (chgEl) { chgEl.textContent = ctx.fmtChg(q.chg); chgEl.className = "schg num " + tone; }
        if (pctEl) { pctEl.textContent = ctx.fmtPct(q.pct); pctEl.className = "spct num " + tone; }
        if (simpNumEl) {
          simpNumEl.textContent = lastTxt + " (" + ctx.fmtPct(q.pct) + ")";
          simpNumEl.className = "num " + tone;
        }
        var fBtn = head.querySelector("[data-follow-toggle]");
        if (fBtn) {
          fBtn.classList.toggle("on", isFollowed);
          fBtn.textContent = isFollowed ? "★ 已关注" : "☆ 关注";
        }
      } else {
        var back = '<button type="button" class="ib" id="s-back">返回</button><span class="sym">' + esc(sym) + "</span>";
        var starBtn = '<button type="button" class="sq-star' + (isFollowed ? " on" : "") + '" data-follow-toggle="' + esc(sym) + '" title="加入/移出顶部「关注」快捷栏">' +
          (isFollowed ? "★ 已关注" : "☆ 关注") + "</button>" +
          (!window.featureOn || window.featureOn("grid")
            ? '<a class="sq-star" style="display:inline-flex;align-items:center;text-decoration:none" href="#auto-trade?symbol=' + encodeURIComponent(sym) + '" title="记一段时间的最高最低价预测">预测</a>'
            : "");
        if (ctx.getStockSimple()) {
          head.innerHTML = back +
            '<span class="snm">' + esc(named && named.name ? named.name : "--") + "</span>" +
            '<span class="sq num ' + tone + '">' + esc(lastTxt) + "</span>" +
            '<span class="schg num ' + tone + '">' + esc(ctx.fmtChg(q.chg)) + "</span>" +
            '<span class="spct num ' + tone + '">' + esc(ctx.fmtPct(q.pct)) + "</span>" + starBtn;
        } else {
          var sideHid = !!(ctx.getStockSideHidden && ctx.getStockSideHidden());
          head.innerHTML = back +
            (sideHid ? ('<span class="snm">' + esc(named && named.name ? named.name : "--") + "</span>") : "") +
            '<span data-head-px="1" class="num ' + tone + '">' + esc(lastTxt) +
            " (" + esc(ctx.fmtPct(q.pct)) + ")</span>" + starBtn;
        }
        if (head.setAttribute) {
          head.setAttribute("data-sym", sym);
          head.setAttribute("data-simple", simpleKey);
        }
      }
    }
    paintStockCore(q, ctx);
    ctx.paintBook();
    var sDet = $("s-detail");
    var sHead = sDet && sDet.querySelector ? sDet.querySelector(".dh") : null;
    if (sHead && window.DeskInspector && DeskInspector.syncHeader) {
      DeskInspector.syncHeader(sHead, {
        symbol: sym,
        topHtml: ctx.logoHtml(row) + '<span class="n">' + esc(row.name || row.symbol) + '</span><span class="c">' + esc(row.symbol) + "</span>",
        pxText: q.last == null ? "--" : ctx.fmtNum(q.last, 2),
        tone: tone,
        chHtml: ctx.chHtml(q, tone),
        quote: q,
        holdingHtml: holdingHtml(sym, ctx),
        activeMode: sDet.classList && sDet.classList.contains("is-ticket-mode") ? "ticket" : "quote"
      });
    } else {
      var px = document.querySelector("#s-detail .px");
      if (px) { px.textContent = q.last == null ? "--" : ctx.fmtNum(q.last, 2); px.className = "px num " + tone; }
      var ch = document.querySelector("#s-detail .ch");
      if (ch) { ch.className = "ch num " + tone; ch.innerHTML = ctx.chInner(q); }
      if (window.DeskInspector && DeskInspector.patchBbo) DeskInspector.patchBbo(sDet, q);
    }
    var sess = document.querySelector("#s-detail .dsess");
    if (sess) sess.remove();
    ctx.paintDetailFacts(row);
    if (ctx.getDTab() === "行情") {
      var market = $("s-detail-body");
      if (market && window.DeskLongbridge) {
        if (DeskLongbridge.patchQuoteStream) DeskLongbridge.patchQuoteStream(market, ctx.detailCtx(row));
        else market.innerHTML = DeskLongbridge.marketHtml(ctx.detailCtx(row));
      }
    }
  }

  function fillStockSide(row, ctx) {
    var el = $("s-detail");
    var split = $("s-split-d");
    if (!el || !row || !window.DeskLongbridge) return;
    var sideHidden = ctx.getStockSideHidden();
    if (sideHidden) {
      el.classList.remove("on");
      if (split) split.hidden = true;
      ctx.paintBook();
      ctx.syncSide();
      return;
    }
    el.classList.add("on");
    if (split) split.hidden = false;
    if (el.style) el.style.width = ctx.clampDetailPaneW(ctx.getStockDetailW(), el, 300) + "px";
    var q = ctx.getQuotes()[row.symbol] || {};
    var tone = ctx.priceTone(q);
    var dTab = ctx.getDTab();
    if (DeskLongbridge.TABS.indexOf(dTab) < 0) {
      dTab = DeskLongbridge.TABS[0];
      ctx.setDTab(dTab);
    }
    var ticketHtml = "";
    var topHtml = ctx.logoHtml(row) + '<span class="n">' + esc(row.name || row.symbol) + '</span><span class="c">' + esc(row.symbol) + "</span>";
    var pxText = q.last == null ? "--" : ctx.fmtNum(q.last, 2);
    var chText = ctx.chHtml(q, tone);
    var posHtml = holdingHtml(row.symbol, ctx);
    var factsHtml = DeskLongbridge.factsHtml(ctx.detailCtx(row));
    var tabsHtml = DeskLongbridge.tabsHtml(dTab);
    var activeMode = el.classList && el.classList.contains("is-ticket-mode") ? "ticket" : "quote";
    var didMount = false;
    if (!el.querySelector || !el.querySelector(".dh") || !$("s-detail-body")) {
      didMount = true;
      el.innerHTML =
        '<div class="dh"><div class="dh-top">' + topHtml + '</div><div class="dp"><span class="px num ' + tone + '">' + esc(pxText) + "</span>" + chText + posHtml + "</div>" + inspFooterHtml(q, el) + "</div>" +
        '<div id="s-ticket">' + ticketHtml + "</div>" +
        '<div class="dscroll"><div id="s-detail-facts">' + factsHtml + '</div><div id="s-dtabs-host" hidden></div><div id="s-detail-body"></div></div>';
    }
    var sDh = el.querySelector ? el.querySelector(".dh") : null;
    if (sDh && window.DeskInspector && DeskInspector.syncHeader) {
      DeskInspector.syncHeader(sDh, {
        symbol: row.symbol, topHtml: topHtml, pxText: pxText, tone: tone, chHtml: chText,
        quote: q, holdingHtml: posHtml, activeMode: activeMode
      });
    } else if (sDh && !didMount) {
      sDh.innerHTML = '<div class="dh-top">' + topHtml + '</div><div class="dp"><span class="px num ' + tone + '">' + esc(pxText) + "</span>" + chText + posHtml + "</div>" + inspFooterHtml(q, el);
    }
    if (!didMount) {
      var stMount = $("s-ticket");
      if (stMount) {
        if (window.DeskCore && DeskCore.patchHtmlIfChanged) DeskCore.patchHtmlIfChanged(stMount, ticketHtml, { deferWhilePressed: true });
        else { stMount.innerHTML = ticketHtml; stMount._dcLastHtml = ticketHtml; }
      }
      var sf = $("s-detail-facts");
      if (sf) sf.innerHTML = factsHtml;
      var stabs = $("s-dtabs-host");
      if (stabs) { stabs.hidden = true; stabs.innerHTML = ""; }
    }
    ctx.paintTabInto(row, $("s-detail-body"));
    if (window.DeskInspector) {
      if (DeskInspector.syncInspectorForSymbol) DeskInspector.syncInspectorForSymbol(row.symbol);
      else if (DeskInspector.syncActiveSymbol) DeskInspector.syncActiveSymbol(row.symbol);
    }
    ctx.paintBook();
    ctx.syncSide();
  }

  function renderStock(sym, ctx) {
    if (ctx.getStockSimple() && window._sTab !== "图表") window._sTab = "图表";
    ctx.applyStockWatch();
    var lc = ctx.lifecycle();
    keepingSameStockOpt = window._sTab === "期权链" && !!sym && activeStockSym === sym;
    lc.closeView("desk-stock");
    keepingSameStockOpt = false;
    activeStockSym = sym || "";
    var sc = lc.openView("desk-stock");
    sc.track(function () {
      ctx.abortDetailFetch();
      ctx.releaseDetailWatch();
      ctx.abortBottomFetch();
      abortAnalysisFetch(ctx);
      if (!keepingSameStockOpt && window.DeskOptions && DeskOptions.releaseIfOwned) DeskOptions.releaseIfOwned();
      if (!keepingSameStockOpt) activeStockSym = "";
    });
    sc.interval(function () { ctx.pullQuotes(sc); }, 2000);
    paintStockHead(sym, ctx);
    ctx.setActiveStockScope(sc);
    var periods = $("s-periods");
    var sPeriod = ctx.getSPeriod();
    if (periods) {
      var coreIds = { intraday: 1, d5: 1, day: 1, week: 1, month: 1, "1min": 1, "5min": 1, "15min": 1, "60min": 1 };
      periods.innerHTML = ctx.PERIODS.map(function (pair) {
        if (!coreIds[pair[0]]) return "";
        return '<button type="button" class="pd' + (pair[0] === sPeriod ? " on" : "") + '" data-p="' + pair[0] + '">' + pair[1] + "</button>";
      }).join("");
    }
    if (window.DeskChart && DeskChart.mountStockChartChrome) {
      DeskChart.mountStockChartChrome({
        symbol: sym,
        period: sPeriod,
        scope: sc,
        periodsEl: periods,
        onSelectPeriod: function (nextP) {
          ctx.setSPeriod(nextP);
          renderStock(ctx.stockSymbol(), ctx);
        }
      });
    }
    var row = ctx.getRows().filter(function (item) { return item.symbol === sym; })[0] || { symbol: sym, name: sym };
    writeStockTabs();
    var chartOn = window._sTab === "图表";
    var pane = $("s-pane");
    if (pane) pane.classList.toggle("off", !chartOn);
    if (chartOn) {
      ctx.paintOhlc(null);
      ctx.loadChart(sym, sPeriod, $("big-chart"), sc);
    } else {
      ctx.fillStockPane(sym);
      if (!ctx.getStockDetails()[sym]) loadStockAnalysis(sym, ctx);
    }
    fillStockSide(row, ctx);
    ctx.paintBottom(sym);
    ctx.loadMetrics(sc);
    ctx.syncPresence().then(function () { ctx.pullQuotes(sc); });
    if (window.DeskAIUIRegistry && DeskAIUIRegistry.notifyReady) DeskAIUIRegistry.notifyReady("stock", { symbol: sym });
  }

  function switchStockTab(nextTab, ctx) {
    var sym = ctx.stockSymbol();
    if (!sym || !nextTab || window._sTab === nextTab) return;
    if (window._sTab === "期权链" && nextTab !== "期权链" && window.DeskOptions && DeskOptions.releaseIfOwned) {
      DeskOptions.releaseIfOwned();
    }
    window._sTab = nextTab;
    writeStockTabs();
    var chartOn = window._sTab === "图表";
    var pane = $("s-pane");
    if (pane) pane.classList.toggle("off", !chartOn);
    if (chartOn) {
      var chartEl = $("big-chart");
      if (chartEl && chartEl._bars && chartEl._bars.length) {
        ctx.paintOhlc(chartEl._bars[chartEl._bars.length - 1]);
        if (chartEl._dirtyRefs) { chartEl._dirtyRefs = false; ctx.redrawZoomedChart(chartEl); }
        ctx.scheduleChartResize();
      } else {
        ctx.paintOhlc(null);
        ctx.loadChart(sym, ctx.getSPeriod(), chartEl, ctx.getActiveStockScope());
      }
    } else {
      if (window.DeskChart && DeskChart.closePopups) DeskChart.closePopups();
      ctx.fillStockPane(sym);
      if (!ctx.getStockDetails()[sym]) loadStockAnalysis(sym, ctx);
    }
  }

  window.DeskStockView = {
    STOCK_PANE_TABS: STOCK_PANE_TABS,
    paintSharedDetailQuote: paintSharedDetailQuote,
    previewSharedDetail: previewSharedDetail,
    mountSharedDetail: mountSharedDetail,
    updateSharedDetailQuote: updateSharedDetailQuote,
    updateSharedDetailBook: updateSharedDetailBook,
    restoreSharedDetail: restoreSharedDetail,
    loadTodayNews: loadTodayNews,
    abortAnalysisFetch: abortAnalysisFetch,
    applyStockDetailData: applyStockDetailData,
    loadStockAnalysis: loadStockAnalysis,
    writeStockTabs: writeStockTabs,
    refreshStockFacts: refreshStockFacts,
    paintStockCore: paintStockCore,
    paintStockHead: paintStockHead,
    fillStockSide: fillStockSide,
    renderStock: renderStock,
    switchStockTab: switchStockTab
  };
})();
