(function () {
  function ownerId() {
    var tid = (typeof window !== "undefined" && (window.__DESK_TAB_ID || (window.__DESK_TAB_ID = "t_" + Math.random().toString(36).slice(2, 10) + "_" + Date.now().toString(36)))) || "tab";
    return tid + "_chain_tab";
  }
  var esc = window.DeskCore && DeskCore.esc ? DeskCore.esc : function (s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  };
  function gT(key, fb) {
    var g = typeof window !== "undefined" ? (window.DeskGlossary || (window.DeskCore && window.DeskCore.glossary)) : null;
    return g && g.t ? g.t(key, fb) : fb;
  }
  var state = {
    symbol: "",
    expiry: "",
    sideFilter: "all",
    centerStrike: 0,
    windowSize: 10,
    data: null,
    rangeRes: null,
    rangeOpen: false,
    loading: false,
    error: "",
    ownerConflict: false,
    conflictOwner: "",
    debounceTimer: null,
    inflight: false,
    owned: false,
    wsSubscribed: false,
    seq: 0,
    hostEl: null
  };

  function num(v, d) {
    var n = Number(v);
    if (v == null || v === "" || !isFinite(n) || n <= 0) return "--";
    return n.toFixed(d == null ? 2 : d);
  }
  function greek(v, d) {
    var n = Number(v);
    if (v == null || v === "" || !isFinite(n)) return "--";
    return n.toFixed(d == null ? 2 : d);
  }
  function ivText(v) {
    var n = Number(v);
    if (v == null || v === "" || !isFinite(n) || n <= 0) return "--";
    return (n > 3 ? n : n * 100).toFixed(1) + "%";
  }
  function mdBadge(md, marketOpen) {
    if (md === 3 || md === 4) return { cls: "dly", text: "延时行情" };
    if (md === 2) return { cls: "frz", text: "冻结收盘" };
    if (md === 1) return { cls: "live", text: "实时期权" };
    if (marketOpen === false) return { cls: "frz", text: "期权休市" };
    return { cls: "dly", text: "等待回报" };
  }
  function strikeDecimals(rows) {
    var dec = 0;
    for (var i = 0; i < rows.length; i++) {
      var v = Number(rows[i] && rows[i].strike);
      if (!isFinite(v)) continue;
      if (Math.abs(v - Math.round(v)) > 1e-4) {
        if (Math.abs(v * 10 - Math.round(v * 10)) > 1e-3) return 2;
        if (dec < 1) dec = 1;
      }
    }
    return dec;
  }
  function fmtStrike(v, dec) {
    var n = Number(v);
    if (!isFinite(n)) return "--";
    return dec > 0 ? n.toFixed(dec) : String(Math.round(n));
  }
  function legMidCellHtml(leg) {
    var bid = Number((leg && leg.bid) || 0);
    var ask = Number((leg && leg.ask) || 0);
    if (bid > 0 && ask > 0 && ask >= bid && Number(leg.mid || 0) > 0) {
      return esc(num(leg.mid));
    }
    var st = String((leg && leg.quote_status) || "");
    var closePx = Number((leg && leg.close) || 0);
    var modelPx = Number((leg && leg.model_px) || 0);
    if (closePx > 0) {
      return '<small class="oc-ref" title="昨收参考价（无有效买卖盘口，点选时不自动预填限价）">收 ' + esc(closePx.toFixed(2)) + "</small>";
    }
    if (modelPx > 0) {
      return '<small class="oc-ref" title="IB 模型理论参考价（无有效买卖盘口，点选时不自动预填限价）">理 ' + esc(modelPx.toFixed(2)) + "</small>";
    }
    if (st === "throttled") {
      return '<small class="oc-ref" title="行情线或速率保护暂未展开">受限</small>';
    }
    if (st === "error") {
      return '<small class="oc-ref" title="' + esc(String((leg && leg.error) || "无合约或无权限")) + '">无约</small>';
    }
    return "--";
  }

  function syncWsViewport(takeover) {
    var live = typeof window !== "undefined" ? window.__PANEL_LIVE : null;
    if (!live || typeof live.syncView !== "function") return false;
    if (!state.symbol) {
      return live.syncView({ option_chain: null });
    }
    return live.syncView({
      option_chain: {
        symbol: state.symbol,
        expiry: state.expiry || "",
        center_strike: state.centerStrike > 0 ? Number(state.centerStrike) : 0,
        window: state.windowSize || 10,
        takeover: takeover !== false
      }
    });
  }

  function ensureWsSubscription() {
    if (state.wsSubscribed) return;
    var live = typeof window !== "undefined" ? window.__PANEL_LIVE : null;
    if (!live || typeof live.subscribeOptions !== "function") return;
    state.wsSubscribed = true;
    live.subscribeOptions(function (body) {
      if (!body || typeof body !== "object") return;
      if (window._sTab !== "期权链") return;
      if (state.debounceTimer || state.inflight) return;
      var sym = String(body.symbol || "").trim().toUpperCase();
      if (!sym || sym !== state.symbol) return;
      if (state.expiry && body.selected_expiry && String(body.selected_expiry) !== String(state.expiry)) return;
      if (body.owner_conflict) {
        state.ownerConflict = true;
        state.conflictOwner = String(body.owner || "");
        if (!shouldDeferPaint()) paint();
        return;
      }
      if (body.ok) {
        state.ownerConflict = false;
        state.conflictOwner = "";
        state.data = body;
        state.expiry = body.selected_expiry || state.expiry;
        if (!(state.centerStrike > 0) && body.atm_strike > 0) {
          state.centerStrike = Number(body.atm_strike);
        }
        state.loading = false;
        state.error = "";
        if (!shouldDeferPaint()) paint();
      }
    });
  }

  function isStaleReq(seq, reqSym) {
    if (seq !== state.seq || state.symbol !== reqSym) return true;
    if (typeof window !== "undefined" && window._sTab != null && window._sTab !== "期权链") return true;
    if (state.hostEl && state.hostEl.isConnected === false) return true;
    return false;
  }

  function release(force) {
    state.seq += 1;
    state.inflight = false;
    state.loading = false;
    if (state.debounceTimer) {
      clearTimeout(state.debounceTimer);
      state.debounceTimer = null;
    }
    var wsSent = false;
    var live = typeof window !== "undefined" ? window.__PANEL_LIVE : null;
    if (live && typeof live.syncView === "function") {
      try { wsSent = !!live.syncView({ option_chain: null }); } catch (_e0) {}
    }
    if (!state.owned && !force) return;
    state.owned = false;
    state.needsReload = true;
    if (!force && wsSent) return;
    var body = JSON.stringify({ owner: ownerId() });
    var cTok = (typeof window !== "undefined" && window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
    try {
      if (navigator && typeof navigator.sendBeacon === "function") {
        var bBody = cTok ? JSON.stringify(Object.assign({ csrf_token: cTok }, JSON.parse(body))) : body;
        var blob = new Blob([bBody], { type: "application/json" });
        navigator.sendBeacon("/api/options/chain/release", blob);
        return;
      }
    } catch (_e) {}
    if (typeof fetch === "function") {
      try {
        fetch("/api/options/chain/release", {
          method: "POST",
          headers: cTok ? { "Content-Type": "application/json", "X-CSRF-Token": cTok } : { "Content-Type": "application/json" },
          body: body,
          credentials: "same-origin",
          keepalive: true
        }).catch(function () {});
      } catch (_e2) {}
    }
  }

  function releaseIfOwned() {
    if (state.owned) {
      release(false);
      return;
    }
    state.seq += 1;
    state.inflight = false;
    state.loading = false;
    if (state.debounceTimer) {
      clearTimeout(state.debounceTimer);
      state.debounceTimer = null;
    }
    var live = typeof window !== "undefined" ? window.__PANEL_LIVE : null;
    if (live && typeof live.syncView === "function") {
      try { live.syncView({ option_chain: null }); } catch (_e0) {}
    }
  }

  function onPageUnload() {
    if (state.owned) release(true);
    else releaseIfOwned();
  }

  function quoteAgeText(isoStr) {
    if (!isoStr) return { text: "", stale: false };
    var ts = Date.parse(String(isoStr));
    if (!isFinite(ts)) return { text: "", stale: false };
    var ageSec = Math.max(0, Math.round((Date.now() - ts) / 1000));
    var dt = new Date(ts);
    var p = function (n) { return String(n).padStart(2, "0"); };
    var hm = p(dt.getHours()) + ":" + p(dt.getMinutes()) + ":" + p(dt.getSeconds());
    return { text: "快照 " + hm + (ageSec > 15 ? " · 已过" + ageSec + "s" : ""), stale: ageSec > 15 };
  }

  function paint() {
    var host = state.hostEl;
    if (!host) return;
    var d = state.data;
    if (state.loading && !d) {
      host.innerHTML = '<div class="oc-wrap"><div class="oc-empty">正在加载 ' + esc(state.symbol) + " 期权链...</div></div>";
      return;
    }
    if (state.error && (!d || !d.ok)) {
      host.innerHTML = '<div class="oc-wrap"><div class="oc-head"><span class="oc-title">' + esc(state.symbol) + ' 期权链</span><button type="button" class="b-btn" data-oc-act="refresh">重试</button></div><div class="oc-empty">' + esc(state.error) + "</div></div>";
      return;
    }
    if (!d || !d.ok) {
      host.innerHTML = '<div class="oc-wrap"><div class="oc-empty">' + esc((d && d.message) || "暂无期权链数据") + "</div></div>";
      return;
    }
    var exps = d.expirations || [];
    var rows = d.rows || [];
    var md = mdBadge(Number(d.md_type || 0), d.market_open);
    var age = quoteAgeText(d.quote_at || d.fetched_at);
    var undNum = d.underlying_last != null ? Number(d.underlying_last) : 0;
    var undPx = undNum > 0 ? num(undNum, 2) : "--";
    var atm = d.atm_strike != null ? Number(d.atm_strike) : null;
    var stDec = strikeDecimals(rows);
    var spotSplitIdx = -1;
    var spotAboveFirst = false;
    if (undNum > 0 && rows.length) {
      if (undNum < Number(rows[0].strike || 0)) {
        spotAboveFirst = true;
      } else {
        for (var si = 0; si < rows.length - 1; si++) {
          if (Number(rows[si].strike || 0) <= undNum && undNum < Number(rows[si + 1].strike || 0)) {
            spotSplitIdx = si;
            break;
          }
        }
      }
    }

    var pills = exps.map(function (e) {
      var on = e.value === d.selected_expiry ? " on" : "";
      return '<button type="button" class="oc-exp' + on + '" data-oc-exp="' + esc(e.value) + '">' + esc(e.label || e.value) + "</button>";
    }).join("");

    var tbody = rows.map(function (r, idx) {
      var c = r.call || {};
      var p = r.put || {};
      var held = r.held || {};
      var stVal = Number(r.strike || 0);
      var isAtm = atm != null && Math.abs(stVal - atm) < 1e-4;
      var cItm = undNum > 0 && stVal < undNum ? " oc-itm" : "";
      var pItm = undNum > 0 && stVal > undNum ? " oc-itm" : "";
      var trCls = [];
      if (isAtm) trCls.push("oc-atm");
      if (idx === spotSplitIdx) trCls.push("oc-spot-below");
      if (spotAboveFirst && idx === 0) trCls.push("oc-spot-above");
      var dSym = String(d.symbol || state.symbol || "");
      var dExp = String(d.selected_expiry || state.expiry || "");
      var cHeld = held.C ? '<span class="oc-held' + (held.C < 0 ? " short" : "") + '">' + esc(held.C > 0 ? "+" + held.C : String(held.C)) + "</span>" : "";
      var pHeld = held.P ? '<span class="oc-held' + (held.P < 0 ? " short" : "") + '">' + esc(held.P > 0 ? "+" + held.P : String(held.P)) + "</span>" : "";
      var cWide = c.spread_pct != null && Number(c.spread_pct) > 5 ? " wide" : "";
      var pWide = p.spread_pct != null && Number(p.spread_pct) > 5 ? " wide" : "";
      var cHasBbo = Number(c.bid || 0) > 0 && Number(c.ask || 0) > 0 && Number(c.ask || 0) >= Number(c.bid || 0);
      var pHasBbo = Number(p.bid || 0) > 0 && Number(p.ask || 0) > 0 && Number(p.ask || 0) >= Number(p.bid || 0);
      var cMeta = ' data-sym="' + esc(dSym) + '" data-exp="' + esc(dExp) + '" data-cid="' + esc(Number(c.con_id || 0) > 0 ? c.con_id : "") + '"';
      var pMeta = ' data-sym="' + esc(dSym) + '" data-exp="' + esc(dExp) + '" data-cid="' + esc(Number(p.con_id || 0) > 0 ? p.con_id : "") + '"';
      var showC = state.sideFilter !== "put";
      var showP = state.sideFilter !== "call";
      var callCells = showC ? (
        '<td class="c' + cItm + '">' + cHeld + "</td>" +
        '<td class="num oc-muted' + cItm + '">' + esc((c.volume != null ? Math.round(c.volume) : "--") + "/" + (c.oi != null ? Math.round(c.oi) : "--")) + "</td>" +
        '<td class="num' + cItm + '">' + esc(ivText(c.iv)) + "</td>" +
        '<td class="num' + cItm + '">' + esc(greek(c.delta, 2)) + "</td>" +
        '<td class="num oc-pick mid' + cWide + cItm + '" data-oc-pick' + cMeta + ' data-r="C" data-st="' + esc(stVal) + '" data-oc-side="buy" data-px="' + esc(cHasBbo && c.mid ? c.mid : "") + '" title="点击带入 Call 中间价">' + legMidCellHtml(c) + "</td>" +
        '<td class="num oc-pick sell' + cItm + '" data-oc-pick' + cMeta + ' data-r="C" data-st="' + esc(stVal) + '" data-oc-side="sell" data-px="' + esc(Number(c.bid || 0) > 0 ? c.bid : "") + '" title="点击按买价卖出 Call">' + esc(num(c.bid)) + "</td>" +
        '<td class="num oc-pick buy' + cItm + '" data-oc-pick' + cMeta + ' data-r="C" data-st="' + esc(stVal) + '" data-oc-side="buy" data-px="' + esc(Number(c.ask || 0) > 0 ? c.ask : "") + '" title="点击按卖价买入 Call">' + esc(num(c.ask)) + "</td>"
      ) : "";
      var putCells = showP ? (
        '<td class="num oc-pick sell' + pItm + '" data-oc-pick' + pMeta + ' data-r="P" data-st="' + esc(stVal) + '" data-oc-side="sell" data-px="' + esc(Number(p.bid || 0) > 0 ? p.bid : "") + '" title="点击按买价卖出 Put">' + esc(num(p.bid)) + "</td>" +
        '<td class="num oc-pick buy' + pItm + '" data-oc-pick' + pMeta + ' data-r="P" data-st="' + esc(stVal) + '" data-oc-side="buy" data-px="' + esc(Number(p.ask || 0) > 0 ? p.ask : "") + '" title="点击按卖价买入 Put">' + esc(num(p.ask)) + "</td>" +
        '<td class="num oc-pick mid' + pWide + pItm + '" data-oc-pick' + pMeta + ' data-r="P" data-st="' + esc(stVal) + '" data-oc-side="buy" data-px="' + esc(pHasBbo && p.mid ? p.mid : "") + '" title="点击带入 Put 中间价">' + legMidCellHtml(p) + "</td>" +
        '<td class="num' + pItm + '">' + esc(greek(p.delta, 2)) + "</td>" +
        '<td class="num' + pItm + '">' + esc(ivText(p.iv)) + "</td>" +
        '<td class="num oc-muted' + pItm + '">' + esc((p.volume != null ? Math.round(p.volume) : "--") + "/" + (p.oi != null ? Math.round(p.oi) : "--")) + "</td>" +
        '<td class="c' + pItm + '">' + pHeld + "</td>"
      ) : "";
      return '<tr data-row-key="OPT_ROW|' + esc(stVal) + '"' + (trCls.length ? ' class="' + trCls.join(" ") + '"' : "") + ">" +
        callCells +
        '<td class="oc-st num"><span class="oc-st-val">' + esc(fmtStrike(stVal, stDec)) + "</span>" + (isAtm ? '<em class="oc-atm-tag">ATM</em>' : "") + "</td>" +
        putCells +
        "</tr>";
    }).join("");

    var loCenter = d.lower_center != null ? d.lower_center : "";
    var hiCenter = d.upper_center != null ? d.upper_center : "";
    var rangeText = rows.length
      ? (fmtStrike(rows[0].strike, stDec) + " – " + fmtStrike(rows[rows.length - 1].strike, stDec) + " / 共 " + (d.all_strikes_count || rows.length) + " 档")
      : "无行权价";

    var bannerHtml = "";
    if (state.ownerConflict) {
      bannerHtml = '<div class="oc-banner"><span>期权链已在另一标签页活动 · 当前冻结显示最后一帧</span><button type="button" class="b-btn" data-oc-act="takeover">在此接管</button></div>';
    } else if (d.throttled_count > 0 || d.message) {
      bannerHtml = '<div class="oc-banner"><span>' + esc(d.message || "部分远端行权价受限暂未展开") + "</span></div>";
    }

    var ctxKey = [d.symbol || "", d.selected_expiry || "", state.ownerConflict ? "1" : "0", state.rangeOpen ? "1" : "0", String(state.windowSize || 10), state.sideFilter || "all", bannerHtml].join("|");
    var existingTbody = host.querySelector ? host.querySelector(".oc-tbl tbody") : null;
    if (existingTbody && host._ocCtxKey === ctxKey && window.DeskCore && DeskCore.patchTableBody) {
      DeskCore.patchTableBody(existingTbody, tbody);
      var spotEl = host.querySelector(".oc-spot");
      if (spotEl) spotEl.textContent = "正股 $" + undPx;
      var mdMainEl = host.querySelector(".oc-md-main");
      if (mdMainEl) {
        mdMainEl.textContent = md.text;
        mdMainEl.className = "oc-md oc-md-main " + md.cls;
      }
      var mdAgeEl = host.querySelector(".oc-md-age");
      if (mdAgeEl) {
        mdAgeEl.textContent = age.text;
        mdAgeEl.className = "oc-md oc-md-age" + (age.stale ? " dly" : "");
        mdAgeEl.hidden = !age.text;
      }
      var rangeEl = host.querySelector(".oc-range");
      if (rangeEl) rangeEl.textContent = rangeText;
      var loBtn = host.querySelector('[data-oc-act="lower"]');
      if (loBtn) { loBtn.disabled = !d.has_lower; if (loBtn.setAttribute) loBtn.setAttribute("data-center", loCenter); }
      var hiBtn = host.querySelector('[data-oc-act="upper"]');
      if (hiBtn) { hiBtn.disabled = !d.has_upper; if (hiBtn.setAttribute) hiBtn.setAttribute("data-center", hiCenter); }
      var refBtn = host.querySelector('[data-oc-act="refresh"]');
      if (refBtn) refBtn.textContent = state.loading ? "刷新中..." : "刷新";
      return;
    }
    var prevSlot = state.rangeOpen ? host.querySelector("#oc-range-slot") : null;
    var prevCalc = prevSlot ? prevSlot.querySelector("[data-rp-calc]") : null;
    var keepSlot = !!(prevSlot && prevCalc && prevCalc.getAttribute("data-sym") === String(d.symbol || ""));
    var colgroupHtml =
      '<colgroup>' +
      (state.sideFilter !== "put" ? '<col style="width:4.5%"><col style="width:8.5%"><col style="width:6%"><col style="width:5.5%"><col style="width:6.5%"><col style="width:7%"><col style="width:7%">' : "") +
      '<col style="width:10%">' +
      (state.sideFilter !== "call" ? '<col style="width:7%"><col style="width:7%"><col style="width:6.5%"><col style="width:5.5%"><col style="width:6%"><col style="width:8.5%"><col style="width:4.5%">' : "") +
      "</colgroup>";
    var callGrpTh = state.sideFilter !== "put" ? '<th colspan="7" class="oc-grp-c" title="点击买价按买一卖出 Call · 点击卖价按卖一买入 Call">CALL 看涨</th>' : "";
    var putGrpTh = state.sideFilter !== "call" ? '<th colspan="7" class="oc-grp-p" title="点击买价按买一卖出 Put · 点击卖价按卖一买入 Put">PUT 看跌</th>' : "";
    var callSubTh = state.sideFilter !== "put" ? '<th class="c">持仓</th><th>量/OI</th><th>IV</th><th>Δ</th><th>中价</th><th class="oc-th-bid" title="点击按买价卖出 Call">买价</th><th class="oc-th-ask" title="点击按卖价买入 Call">卖价</th>' : "";
    var putSubTh = state.sideFilter !== "call" ? '<th class="oc-th-bid" title="点击按买价卖出 Put">买价</th><th class="oc-th-ask" title="点击按卖价买入 Put">卖价</th><th>中价</th><th>Δ</th><th>IV</th><th>量/OI</th><th class="c">持仓</th>' : "";
    host.innerHTML =
      '<div class="oc-wrap">' +
      '<div class="oc-head">' +
      '<div class="oc-hl"><span class="oc-title">' + esc(d.symbol) + ' T 型期权链</span><span class="oc-spot num">正股 $' + esc(undPx) + '</span><span class="oc-md oc-md-main ' + md.cls + '">' + esc(md.text) + "</span>" +
      (d.market_open === false ? '<span class="oc-md frz">期权休市 · 冻结参考</span>' : "") +
      '<span class="oc-md oc-md-age' + (age.stale ? " dly" : "") + '"' + (age.text ? "" : " hidden") + ">" + esc(age.text) + "</span>" +
      "</div>" +
      '<div class="oc-hr">' +
      '<button type="button" class="b-btn" data-oc-act="lower"' + (d.has_lower ? "" : " disabled") + ' data-center="' + esc(loCenter) + '">' + esc(gT("options_risk.lower_strike", "◀ 更低")) + "</button>" +
      '<span class="oc-range num">' + esc(rangeText) + "</span>" +
      '<button type="button" class="b-btn" data-oc-act="upper"' + (d.has_upper ? "" : " disabled") + ' data-center="' + esc(hiCenter) + '">' + esc(gT("options_risk.upper_strike", "更高 ▶")) + "</button>" +
      '<button type="button" class="b-btn" data-oc-act="atm">' + esc(gT("options_risk.atm", "平值")) + "</button>" +
      '<button type="button" class="b-btn' + (state.windowSize === 16 ? " on" : "") + '" data-oc-act="win" title="切换显示 10 档 / 16 档行权价">' + (state.windowSize === 16 ? "16档" : "10档") + "</button>" +
      '<button type="button" class="b-btn" data-oc-act="range">' + esc(state.rangeOpen ? gT("options_risk.range_pricer_collapse", "收起区间选权") : gT("options_risk.range_pricer", "区间选权")) + "</button>" +
      '<button type="button" class="b-btn" data-oc-act="refresh">' + (state.loading ? "刷新中..." : "刷新") + "</button>" +
      "</div></div>" +
      bannerHtml +
      (keepSlot
        ? '<div id="oc-range-slot-ph"></div>'
        : ('<div id="oc-range-slot"' + (state.rangeOpen ? "" : " hidden") + ">" +
           (state.rangeOpen && window.DeskRangePricer ? DeskRangePricer.inlineCalculatorHtml(d.symbol, d.underlying_last, state.rangeDraft) : "") +
           "</div>")) +
      '<div class="oc-exps">' + pills + "</div>" +
      '<div class="oc-tbl-wrap"><table class="oc-tbl num">' +
      colgroupHtml +
      '<thead><tr class="oc-grp">' + callGrpTh + '<th class="oc-grp-st">行权价</th>' + putGrpTh + '</tr>' +
      '<tr class="oc-sub">' + callSubTh + '<th class="oc-th-st">行权价</th>' + putSubTh + '</tr></thead>' +
      "<tbody>" + tbody + "</tbody></table></div>" +
      "</div>";
    host._ocCtxKey = ctxKey;
    var mountedTb = host.querySelector ? host.querySelector(".oc-tbl tbody") : null;
    if (mountedTb && window.DeskCore && DeskCore.bindTableInteraction) DeskCore.bindTableInteraction(mountedTb);
    if (keepSlot) {
      var ph = host.querySelector("#oc-range-slot-ph");
      if (ph && ph.parentNode) ph.parentNode.replaceChild(prevSlot, ph);
    }
    if (state.rangeOpen && state.rangeRes && window.DeskRangePricer) {
      var rMount = host.querySelector("#oc-range-res");
      if (rMount && rMount._rpRes !== state.rangeRes) DeskRangePricer.renderInto(rMount, state.rangeRes);
    }
  }

  function fetchChain(opts) {
    if (!state.symbol || state.inflight && !(opts && opts.force)) return;
    opts = opts || {};
    ensureWsSubscription();
    var seq = ++state.seq;
    var reqSym = state.symbol;
    state.inflight = true;
    state.loading = !opts.quiet;
    if (!state.data && !opts.quiet) paint();
    var takeover = opts.takeover === false ? "0" : "1";
    syncWsViewport(takeover === "1");
    var url = "/api/options/chain?symbol=" + encodeURIComponent(state.symbol)
      + (state.expiry ? "&expiry=" + encodeURIComponent(state.expiry) : "")
      + (state.centerStrike > 0 ? "&center_strike=" + encodeURIComponent(String(state.centerStrike)) : "")
      + "&window=" + encodeURIComponent(String(state.windowSize || 10)) + "&one_shot=0"
      + "&owner=" + encodeURIComponent(ownerId())
      + "&takeover=" + takeover;
    fetch(url, { credentials: "same-origin" })
      .then(function (res) { return res.json(); })
      .then(function (body) {
        if (isStaleReq(seq, reqSym)) return;
        state.inflight = false;
        state.loading = false;
        if (body && body.ok) {
          state.owned = true;
          state.ownerConflict = !!body.owner_conflict;
          state.data = body;
          state.expiry = body.selected_expiry || state.expiry;
          if (!(state.centerStrike > 0) && body.atm_strike > 0) {
            state.centerStrike = Number(body.atm_strike);
          }
          state.error = "";
          if (!state.ownerConflict) syncWsViewport(false);
        } else {
          state.error = (body && body.message) || "加载期权链失败";
        }
        if (opts.quiet && shouldDeferPaint()) return;
        paint();
      })
      .catch(function () {
        if (isStaleReq(seq, reqSym)) return;
        state.inflight = false;
        state.loading = false;
        if (!state.data) state.error = "网络异常，请重试";
        if (opts.quiet && shouldDeferPaint()) return;
        paint();
      });
  }

  function scheduleChainFetch(opts) {
    if (state.debounceTimer) {
      clearTimeout(state.debounceTimer);
      state.debounceTimer = null;
    }
    state.debounceTimer = setTimeout(function () {
      state.debounceTimer = null;
      fetchChain(opts);
    }, 500);
  }

  function shouldDeferPaint() {
    var curSlot = state.hostEl ? state.hostEl.querySelector("#oc-range-slot") : null;
    return !!(curSlot && document.activeElement && curSlot.contains(document.activeElement));
  }

  function openSideTicketWithLeg(spec) {
    if (window.OrderHub && OrderHub.openGlobalDrawer) {
      OrderHub.openGlobalDrawer(spec);
    }
  }

  function saveRangeDraft(calcBox) {
    if (!calcBox) return;
    var lowIn = calcBox.querySelector("[data-rp-f='low']");
    var highIn = calcBox.querySelector("[data-rp-f='high']");
    var qtyIn = calcBox.querySelector("[data-rp-f='qty']");
    var dteIn = calcBox.querySelector("[data-rp-f='max_dte']");
    var stIn = calcBox.querySelector("[data-rp-f='strike']");
    var incIn = calcBox.querySelector("[data-rp-f='inc0']");
    state.rangeDraft = {
      low: lowIn ? lowIn.value : "",
      high: highIn ? highIn.value : "",
      qty: qtyIn ? qtyIn.value : "1",
      max_dte: dteIn ? dteIn.value : "5",
      strike: stIn ? stIn.value : "",
      inc0: !!(incIn && incIn.checked),
    };
  }

  function bindHost(host) {
    if (!host || host._ocBound) return;
    host._ocBound = true;
    var syncDraft = function (e) {
      var calcBox = e.target && e.target.closest ? e.target.closest("[data-rp-calc]") : null;
      if (calcBox) saveRangeDraft(calcBox);
    };
    host.addEventListener("input", syncDraft);
    host.addEventListener("change", syncDraft);
    host.addEventListener("click", function (e) {
      if (window._sTab !== "期权链") return;
      var expBtn = e.target.closest("[data-oc-exp]");
      if (expBtn) {
        state.expiry = expBtn.getAttribute("data-oc-exp") || "";
        state.centerStrike = 0;
        if (host.querySelectorAll) {
          var expBtns = host.querySelectorAll("[data-oc-exp]");
          for (var ei = 0; ei < expBtns.length; ei++) {
            if (expBtns[ei].classList) expBtns[ei].classList.toggle("on", expBtns[ei].getAttribute("data-oc-exp") === state.expiry);
          }
        }
        scheduleChainFetch({ force: true, takeover: true });
        return;
      }
      var actBtn = e.target.closest("[data-oc-act]");
      if (actBtn) {
        var act = actBtn.getAttribute("data-oc-act");
        if (act === "lower" || act === "upper") {
          var cs = Number(actBtn.getAttribute("data-center") || 0);
          if (cs > 0) state.centerStrike = cs;
          scheduleChainFetch({ force: true, takeover: true });
        } else if (act === "atm") {
          state.centerStrike = 0;
          fetchChain({ force: true, takeover: true });
        } else if (act === "win") {
          state.windowSize = state.windowSize === 16 ? 10 : 16;
          fetchChain({ force: true, takeover: true });
        } else if (act === "range") {
          state.rangeOpen = !state.rangeOpen;
          paint();
        } else if (act === "refresh") {
          fetchChain({ force: true, takeover: true });
        } else if (act === "takeover") {
          state.ownerConflict = false;
          fetchChain({ force: true, takeover: true });
        }
        return;
      }
      var rpRun = e.target.closest("[data-rp-run]");
      if (rpRun && window.DeskRangePricer) {
        var calcBox = rpRun.closest("[data-rp-calc]");
        var rHost = host.querySelector("#oc-range-res");
        var reqParams = DeskRangePricer.readCalculatorParams(calcBox, (state.data && state.data.symbol) || state.symbol);
        rpRun.disabled = true;
        DeskRangePricer.requestRangePricer(reqParams)
          .then(function (out) {
            rpRun.disabled = false;
            state.rangeRes = out;
            if (rHost) DeskRangePricer.renderInto(rHost, out);
          })
          .catch(function () {
            rpRun.disabled = false;
          });
        return;
      }
      var pick = e.target.closest("[data-oc-pick]");
      if (pick && state.data) {
        var pickSym = String(pick.getAttribute("data-sym") || state.data.symbol || state.symbol || "").trim().toUpperCase();
        if (state.symbol && pickSym && pickSym !== state.symbol) return;
        var pickExp = pick.getAttribute("data-exp") || state.data.selected_expiry || state.expiry;
        var pickCid = Number(pick.getAttribute("data-cid") || 0);
        var right = pick.getAttribute("data-r") === "P" ? "P" : "C";
        var strike = Number(pick.getAttribute("data-st") || 0);
        var side = pick.getAttribute("data-oc-side") === "sell" ? "sell" : "buy";
        var px = Number(pick.getAttribute("data-px") || 0);
        var row = (state.data.rows || []).filter(function (x) { return Math.abs(Number(x.strike) - strike) < 1e-4; })[0];
        var leg = row ? (right === "C" ? row.call : row.put) : null;
        var hasValidBbo = !!(leg && Number(leg.bid || 0) > 0 && Number(leg.ask || 0) > 0 && Number(leg.ask || 0) >= Number(leg.bid || 0));
        var chosenPx = px > 0 ? px : (hasValidBbo && Number(leg.mid || 0) > 0 ? Number(leg.mid) : undefined);
        openSideTicketWithLeg({
          symbol: pickSym,
          secType: "OPT",
          expiry: pickExp,
          strike: strike,
          right: right,
          conId: pickCid > 0 ? pickCid : (leg && Number(leg.con_id || 0) > 0 ? Number(leg.con_id) : undefined),
          action: side,
          side: side,
          noMarketRef: !hasValidBbo && !(px > 0),
          limitPrice: chosenPx,
          optQuote: leg || null
        });
      }
    });
  }

  function renderInto(host, sym) {
    if (!host || !sym) return;
    state.hostEl = host;
    bindHost(host);
    var upper = String(sym || "").trim().toUpperCase();
    var symChanged = state.symbol !== upper;
    if (symChanged) {
      state.symbol = upper;
      state.expiry = "";
      state.centerStrike = 0;
      state.data = null;
      state.rangeDraft = null;
      state.rangeRes = null;
      state.error = "";
      state.needsReload = false;
    }
    var needFetch = symChanged || state.needsReload || (!state.data && !state.inflight && !state.error);
    if (!needFetch) {
      if (!host.querySelector || !host.querySelector(".oc-wrap")) paint();
      return;
    }
    state.needsReload = false;
    paint();
    fetchChain({ force: true, takeover: true });
  }

  if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
    window.addEventListener("pagehide", onPageUnload);
    window.addEventListener("beforeunload", onPageUnload);
  }

  function currentStockSym() {
    if (typeof window !== "undefined" && window.DeskPanel && typeof window.DeskPanel.stockSymbol === "function") {
      return String(window.DeskPanel.stockSymbol() || "").trim().toUpperCase();
    }
    if (typeof location !== "undefined" && location.hash) {
      var m = String(location.hash).match(/^#?stock\/([^/?#]+)/i);
      if (m) return decodeURIComponent(m[1]).trim().toUpperCase();
    }
    return state.symbol;
  }

  function seedRangePricer(opts) {
    opts = opts || {};
    var sym = String(opts.symbol || "").trim().toUpperCase();
    var lo = Number(opts.low);
    var hi = Number(opts.high);
    if (!sym || !isFinite(lo) || !isFinite(hi) || lo <= 0 || hi <= lo) return false;
    var activeSym = currentStockSym();
    if (activeSym && activeSym !== sym) return false;
    var srcNote = String(opts.source || "今日 ±1σ 波动带");
    var dlyNote = opts.delayed ? "（行情延时，建议核对实时价后手动微调）" : "（已预填，支持手动微调后点击算最优买卖价）";
    if (state.symbol !== sym) {
      state.symbol = sym;
      state.expiry = "";
      state.centerStrike = 0;
      state.data = null;
      state.error = "";
    }
    state.rangeOpen = true;
    state.rangeRes = null;
    state.rangeDraft = {
      low: lo.toFixed(2),
      high: hi.toFixed(2),
      qty: "1",
      max_dte: "5",
      strike: "",
      inc0: false,
      note: "来源：" + srcNote + dlyNote
    };
    window._sTab = "期权链";
    if (typeof document !== "undefined") {
      var tabBtns = document.querySelectorAll ? document.querySelectorAll("#s-tabs [data-st]") : [];
      for (var i = 0; i < tabBtns.length; i++) {
        var isOpt = tabBtns[i].getAttribute("data-st") === "期权链";
        if (tabBtns[i].classList) tabBtns[i].classList.toggle("on", isOpt);
      }
      var host = state.hostEl || (document.getElementById ? document.getElementById("s-info") : null);
      if (host) {
        state.hostEl = host;
        bindHost(host);
        if (opts.noFetch) {
          if (state.data) paint();
          else if (window.DeskRangePricer) host.innerHTML = '<div class="oc-wrap"><div id="oc-range-slot">' + window.DeskRangePricer.inlineCalculatorHtml(sym, (lo + hi) / 2, state.rangeDraft) + "</div></div>";
        } else {
          renderInto(host, sym);
        }
      }
    }
    return true;
  }

  function setChainFilter(opts) {
    opts = opts || {};
    var needFetch = false;
    if (opts.side && (opts.side === "all" || opts.side === "call" || opts.side === "put")) {
      state.sideFilter = opts.side;
    }
    if (opts.center_atm) {
      state.centerStrike = 0;
      needFetch = true;
    } else if (typeof opts.strike === "number" && opts.strike > 0) {
      state.centerStrike = opts.strike;
      needFetch = true;
    }
    if (typeof opts.window_size === "number" && opts.window_size >= 6 && opts.window_size <= 30) {
      state.windowSize = Math.round(opts.window_size);
      needFetch = true;
    }
    if (opts.expiry) {
      var ex = String(opts.expiry).replace(/-/g, "").toLowerCase();
      var exps = (state.data && Array.isArray(state.data.expirations)) ? state.data.expirations : [];
      if (ex === "nearest" && exps.length) state.expiry = exps[0].value;
      else if (ex === "next" && exps.length > 1) state.expiry = exps[1].value;
      else if (/^20\d{6}$/.test(ex)) state.expiry = ex;
      needFetch = true;
    }
    if (state.hostEl) {
      state.hostEl.setAttribute("data-oc-view-side", state.sideFilter);
      if (needFetch && state.symbol) fetchChain({ force: true, takeover: true });
      else paint();
    }
    return true;
  }

  window.DeskOptions = {
    renderInto: renderInto,
    release: release,
    releaseIfOwned: releaseIfOwned,
    seedRangePricer: seedRangePricer,
    setChainFilter: setChainFilter,
    getRangeDraft: function () { return state.rangeDraft ? Object.assign({}, state.rangeDraft) : null; },
    openStockChain: function (sym, opts) {
      if (!sym) return;
      opts = opts || {};
      if (opts.expiry) state.expiry = String(opts.expiry).replace(/-/g, "");
      if (opts.centerStrike > 0) state.centerStrike = Number(opts.centerStrike);
      window._sTab = "期权链";
      location.hash = "stock/" + encodeURIComponent(String(sym).trim().toUpperCase());
    }
  };
})();
