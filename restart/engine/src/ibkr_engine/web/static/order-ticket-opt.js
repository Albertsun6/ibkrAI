(function () {
  function r4(v) {
    return Math.round((Number(v) || 0) * 10000) / 10000;
  }

  function stepSizeFor(field, price, state) {
    if (field === "undTrigPx") return 0.01;
    if (field === "trailVal") return state.trailMode === "pct" ? 0.5 : 0.05;
    if (state.secType !== "OPT") return 0.01;
    var px = Math.max(0, Number(price) || 0);
    var contract = state.optContract || {};
    var incList = Array.isArray(contract.tick_increments) ? contract.tick_increments : [];
    if (incList.length) {
      var chosen = Number(contract.min_tick || 0.01) || 0.01;
      for (var i = 0; i < incList.length; i++) {
        var pair = incList[i];
        var low = Number(pair[0] || 0);
        var inc = Number(pair[1] || 0);
        if (inc > 0 && px + 1e-9 >= low) chosen = inc;
      }
      if (chosen > 0) return chosen;
    }
    var penny = contract.penny_pilot !== false;
    if (penny) return px < 3 ? 0.01 : 0.05;
    return px < 3 ? 0.05 : 0.10;
  }

  function roundOptionPrice(val, step) {
    var s = Number(step) || 0.01;
    return r4(Math.max(s, Math.round((Number(val) || 0) / s) * s));
  }

  function mdText(md) {
    if (md === 3 || md === 4) return { cls: "dly", text: "延时" };
    if (md === 2) return { cls: "frz", text: "冻结" };
    if (md === 1) return { cls: "live", text: "实时" };
    return { cls: "", text: "" };
  }

  function dteFromExpiry(expiry) {
    var s = String(expiry || "").replace(/-/g, "");
    if (s.length !== 8) return null;
    var target = Date.UTC(Number(s.slice(0, 4)), Number(s.slice(4, 6)) - 1, Number(s.slice(6, 8)));
    var now = new Date();
    var todayUtc = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
    return Math.max(0, Math.round((target - todayUtc) / 86400000));
  }

  function availCloseQty(state) {
    var pos = state.position;
    if (!pos || !pos.qty) return 0;
    if (pos.available_close_qty != null) return Math.max(0, Math.floor(Number(pos.available_close_qty) || 0));
    return Math.max(0, Math.floor(Math.abs(Number(pos.qty) || 0)));
  }

  function _closingDir(state) {
    var pos = state.position;
    if (!pos || !pos.qty) return false;
    return (Number(pos.qty) > 0 && state.side === "sell") || (Number(pos.qty) < 0 && state.side === "buy");
  }

  function qtyPresetsHtml(state) {
    if (typeof window !== "undefined" && window.IbkrTicketV7 && window.IbkrTicketV7.qtyPresetsHtml) {
      return window.IbkrTicketV7.qtyPresetsHtml(state);
    }
    var presets = state.secType === "OPT" ? [1, 2, 5] : [100, 200, 300, 500];
    return '<div class="otqrow num">' + presets.map(function (q) {
      return '<button type="button" class="otqbtn' + (Number(state.qty) === q ? " on" : "") + '" data-o="qset" data-q="' + q + '">' + q + "</button>";
    }).join("") + "</div>";
  }

  function pricingQuickBarHtml(state, f2) {
    if (state.secType !== "OPT" || !(state.optStrike > 0)) return "";
    var bid = Number(state.optBid || 0);
    var ask = Number(state.optAsk || 0);
    var hasMid = bid > 0 && ask > 0 && ask >= bid;
    var mid = hasMid ? r4((bid + ask) / 2) : 0;
    var sp = hasMid && mid > 0 ? Math.round((ask - bid) / mid * 1000) / 10 : null;
    var md = mdText(Number(state.optMdType || 0));
    var staleTag = "";
    if (state.optQuoteAt) {
      var ts = Date.parse(String(state.optQuoteAt));
      if (isFinite(ts)) {
        var ageSec = Math.max(0, Math.round((Date.now() - ts) / 1000));
        if (ageSec > 15) staleTag = '<span class="oc-md dly">报价已过' + ageSec + "s</span>";
      }
    }
    var refNote = "";
    if (!hasMid) {
      var refParts = [];
      if (Number(state.optClose || 0) > 0) refParts.push("昨收 " + f2(state.optClose));
      if (Number(state.optModelPx || 0) > 0) refParts.push("理论 " + f2(state.optModelPx));
      var refTxt = refParts.length ? ("参考 " + refParts.join(" / ") + " · ") : "";
      refNote = '<span class="oc-md frz">' + refTxt + "无有效盘口·请手填限价</span>";
    }
    return '<div class="otoptq num">' +
      (md.text ? '<span class="oc-md ' + md.cls + '">' + md.text + "</span>" : "") +
      staleTag +
      refNote +
      "<span>买一 " + f2(bid) + "</span>" +
      "<span>中 " + (hasMid ? f2(mid) : "--") + "</span>" +
      "<span>卖一 " + f2(ask) + "</span>" +
      (sp != null ? '<span class="' + (sp > 5 ? "down" : "") + '">价差 ' + sp.toFixed(1) + "%</span>" : "") +
      '<button type="button" class="otqbtn" data-o="optrefresh">刷新</button>' +
      '<button type="button" class="otqbtn" data-o="pxbid"' + (bid > 0 ? "" : " disabled") + ">买一</button>" +
      '<button type="button" class="otqbtn" data-o="pxmidm1"' + (hasMid ? "" : " disabled") + ">Mid-1t</button>" +
      '<button type="button" class="otqbtn" data-o="pxmid"' + (hasMid ? "" : " disabled") + ">Mid</button>" +
      '<button type="button" class="otqbtn" data-o="pxmidp1"' + (hasMid ? "" : " disabled") + ">Mid+1t</button>" +
      '<button type="button" class="otqbtn" data-o="pxask"' + (ask > 0 ? "" : " disabled") + ">卖一</button>" +
      "</div>";
  }

  function riskSnapshotHtml(state, fMoney) {
    if (state.secType !== "OPT" || !(state.optStrike > 0)) return "";
    var k = Number(state.optStrike || 0);
    var px = Number(state.lmt || 0) > 0 ? Number(state.lmt) : ((state.optBid > 0 && state.optAsk > 0) ? (state.optBid + state.optAsk) / 2 : Number(state.optLast || 0));
    var q = Math.max(1, Number(state.qty || 1));
    var mult = Number((state.optContract && state.optContract.multiplier) || 100);
    var buy = state.side === "buy";
    var isCall = state.optRight === "C";
    var be = isCall ? (k + px) : Math.max(0, k - px);
    var maxGain = "--";
    var maxLoss = "--";
    var posQty = Number((state.position && state.position.qty) || 0);
    var closingCall = !buy && isCall && state.intent === "close" && posQty > 0;
    if (px > 0) {
      if (buy && isCall) {
        maxGain = "无限";
        maxLoss = "-$" + fMoney(px * mult * q);
      } else if (buy && !isCall) {
        maxGain = "+$" + fMoney(Math.max(0, k - px) * mult * q);
        maxLoss = "-$" + fMoney(px * mult * q);
      } else if (closingCall) {
        maxGain = "平仓锁定权利金";
        maxLoss = "仅释出持仓";
      } else if (!buy && isCall) {
        maxGain = "+$" + fMoney(px * mult * q);
        maxLoss = "无限（裸卖看涨 · 含跳空风险）";
      } else {
        maxGain = "+$" + fMoney(px * mult * q);
        maxLoss = "-$" + fMoney(Math.max(0, k - px) * mult * q) + "（含跳空风险）";
      }
    }
    var dte = dteFromExpiry(state.optExpiry);
    var deltaStr = state.optDelta != null ? Number(state.optDelta).toFixed(2) : "--";
    var thetaStr = state.optTheta != null ? Number(state.optTheta).toFixed(3) : "--";
    var ivStr = state.optIv != null ? ((Number(state.optIv) > 3 ? Number(state.optIv) : Number(state.optIv) * 100).toFixed(1) + "%") : "--";
    return '<div class="otrisk num">' +
      "<div><span>盈亏平衡</span><b>$" + (px > 0 ? be.toFixed(2) : "--") + "</b></div>" +
      "<div><span>最大收益</span><b class=\"up\">" + maxGain + "</b></div>" +
      "<div><span>最大风险</span><b class=\"down\">" + maxLoss + "</b></div>" +
      "<div><span>DTE / Δ / Θ / IV</span><b>" + (dte != null ? dte + "D" : "--") + " · " + deltaStr + " · " + thetaStr + " · " + ivStr + "</b></div>" +
      "</div>";
  }

  function applyOptContextNonDestructive(state, body) {
    if (!body) return;
    if (body.opt_contract && typeof body.opt_contract === "object") {
      state.optContract = body.opt_contract;
    }
    state.optAmbiguous = !!body.opt_ambiguous;
    state.optChoices = Array.isArray(body.opt_choices) ? body.opt_choices : [];
    var q = body.opt_quote;
    if (q && typeof q === "object") {
      state.optBid = Number(q.bid || 0) > 0 ? Number(q.bid) : 0;
      state.optAsk = Number(q.ask || 0) > 0 ? Number(q.ask) : 0;
      state.optLast = Number(q.last || 0) > 0 ? Number(q.last) : 0;
      state.optClose = Number(q.close || 0) > 0 ? Number(q.close) : 0;
      state.optModelPx = Number(q.model_px || 0) > 0 ? Number(q.model_px) : 0;
      state.optQuoteStatus = String(q.quote_status || "");
      if (q.iv != null) state.optIv = q.iv;
      if (q.delta != null) state.optDelta = q.delta;
      if (q.theta != null) state.optTheta = q.theta;
      if (q.gamma != null) state.optGamma = q.gamma;
      if (q.volume != null) state.optVolume = q.volume;
      if (q.oi != null) state.optOi = q.oi;
      state.optMdType = Number(q.md_type || 0);
      state.optQuoteAt = String(q.quote_at || body.fetched_at || "");
    } else if (body.fetched_at) {
      state.optQuoteAt = String(body.fetched_at);
    }
  }

  function seedTpSl(state) {
    var isOpt = state.secType === "OPT";
    var mid = (state.optBid > 0 && state.optAsk > 0) ? (state.optBid + state.optAsk) / 2 : Number(state.optLast || 0);
    var base = Number(state.lmt || 0) > 0 ? Number(state.lmt) : (isOpt ? mid : Number(state.last || 0));
    if (!(base > 0)) return;
    var step = stepSizeFor("lmt", base, state);
    var isLong = state.side === "buy";
    var tpPct = isOpt ? 0.30 : 0.05;
    var slPct = isOpt ? 0.30 : 0.03;
    var rawTp = isLong ? base * (1 + tpPct) : Math.max(step, base * (1 - tpPct));
    var rawSl = isLong ? Math.max(step, base * (1 - slPct)) : base * (1 + slPct);
    state.tpPx = roundOptionPrice(rawTp, step);
    state.slPx = roundOptionPrice(rawSl, step);
    var lmtOff = isLong ? Math.max(step, state.slPx - step) : (state.slPx + step);
    state.slLmt = roundOptionPrice(lmtOff, step);
  }

  function extractLeg1Filled(snap, draftId, orderId, leg1Qty) {
    if (!snap || typeof snap !== "object") return 0;
    var maxOrd = 0;
    var oidNum = Number(orderId || 0);
    (snap.open_orders || []).forEach(function (o) {
      if (!o) return;
      var sameDraft = draftId && o.draft_id && String(o.draft_id) === String(draftId);
      var sameOid = oidNum > 0 && Number(o.ib_order_id || 0) === oidNum;
      if (sameDraft || sameOid) {
        maxOrd = Math.max(maxOrd, Number(o.filled || 0));
      }
    });
    var fillSum = 0;
    (snap.executions_today || snap.fills || []).forEach(function (ex) {
      if (!ex) return;
      var sameDraft = draftId && ex.draft_id && String(ex.draft_id) === String(draftId);
      var sameOid = oidNum > 0 && Number(ex.ib_order_id || 0) === oidNum;
      if (sameDraft || sameOid) {
        fillSum += Math.abs(Number(ex.qty || ex.shares || 0));
      }
    });
    var raw = Math.max(maxOrd, fillSum);
    var cap = Math.max(0, Number(leg1Qty || 0));
    return cap > 0 ? Math.min(cap, Math.floor(raw + 1e-9)) : Math.floor(raw + 1e-9);
  }

  function rollBannerHtml(state) {
    var roll = state.roll;
    if (!roll || !roll.active) return "";
    var leg1Label = roll.sym + " " + roll.oldExpiry + " " + roll.oldStrike + roll.oldRight;
    if (roll.step === 1) {
      return '<div class="otrisk otroll">' +
        '<div><span>两步展期（1/2 平旧腿）</span><button type="button" class="otqbtn" data-o="rollcancel">取消</button></div>' +
        '<div><span>平仓旧腿</span><b>' + leg1Label + " × " + state.qty + '</b></div>' +
        '<div class="otqinfo">提交第 1 步平旧腿后，将按实际成交张数解锁第 2 步开新腿（严防双倍仓位）。</div>' +
        "</div>";
    }
    var filled = Number(roll.leg1Filled || 0);
    var cap = Number(roll.leg1Qty || 0);
    var unlocked = filled > 0;
    return '<div class="otrisk otroll">' +
      '<div><span>两步展期（2/2 建新腿）</span><button type="button" class="otqbtn" data-o="rollcancel">结束</button></div>' +
      '<div><span>旧腿成交</span><b class="num ' + (unlocked ? "up" : "") + '">' + filled + " / " + cap + ' 张</b></div>' +
      '<div class="otqrow">' +
      '<button type="button" class="otqbtn" data-o="rollcheck">刷新成交</button>' +
      '<button type="button" class="otqbtn" data-o="openwidechain">选新合约 ↗</button>' +
      '<button type="button" class="otqbtn' + (unlocked ? " on" : "") + '" data-o="rollstep2"' + (unlocked ? "" : " disabled") + ">" + (unlocked ? "进入第2步开新腿（上限 " + filled + " 张）" : "等待第1腿成交后解锁") + "</button>" +
      "</div></div>";
  }

  function detectSessionKind() {
    if (typeof document === "undefined") return { kind: "", label: "" };
    var el = document.querySelector("#session-label, .session-pill, .session-badge, .top-session, [data-session-kind]");
    var txt = el ? String(el.textContent || "") : "";
    if (txt.indexOf("日切") >= 0) return { kind: "pause", label: "休市·日切" };
    if (txt.indexOf("夜盘") >= 0) return { kind: "overnight", label: "夜盘" };
    if (txt.indexOf("盘前") >= 0) return { kind: "pre", label: "盘前" };
    if (txt.indexOf("盘后") >= 0) return { kind: "post", label: "盘后" };
    return { kind: "", label: "" };
  }

  function tifSessionHtml(state, rowFn, isOca, isBracket) {
    if (typeof window !== "undefined" && window.IbkrTicketV7 && window.IbkrTicketV7.tifRthRowHtml) {
      return window.IbkrTicketV7.tifRthRowHtml(state, rowFn, isOca, isBracket);
    }
    var rthAllowed = state.secType === "STK" && (isOca || state.type === "LMT" || state.type === "STP LMT") && state.tif !== "IOC";
    var sel = '<select data-f="tif"><option value="DAY"' + (state.tif === "DAY" ? " selected" : "") + '>当日</option><option value="GTC"' + (state.tif === "GTC" ? " selected" : "") + '>撤前有效</option><option value="GTD"' + (state.tif === "GTD" ? " selected" : "") + '>指定日期</option><option value="IOC"' + (state.tif === "IOC" ? " selected" : "") + '>即成剩撤</option></select>';
    var chk = '<label class="ock rth-chk' + (rthAllowed ? "" : " dis") + '"><input type="checkbox" data-f="rth"' + (rthAllowed && state.rth ? " checked" : "") + (rthAllowed ? "" : " disabled") + ">盘外</label>";
    return rowFn("有效期", '<div class="tif-row">' + sel + chk + "</div>");
  }

  function extendedHoursMainHtml(state, rowFn) {
    return tifSessionHtml(state, rowFn, state.type === "OCA", !!(state.tp || state.sl));
  }

  function childOutsideRthHtml(state, rowFn, attach) {
    if (!attach || state.secType !== "STK" || (!state.tp && !state.sl)) return "";
    return rowFn(
      "",
      '<label class="ock"><input type="checkbox" data-f="childRth"' + (state.childRth ? " checked" : "") + ">子单含盘外（止损限价生效）</label>"
    );
  }

  function stockPricingQuickBarHtml(state, f2) {
    if (typeof window !== "undefined" && window.IbkrTicketV7 && window.IbkrTicketV7.stockPricingQuickBarHtml) {
      return window.IbkrTicketV7.stockPricingQuickBarHtml(state, f2);
    }
    if (state.secType !== "STK" || state.type === "MKT" || state.type === "MOC" || state.type === "OCA") return "";
    var bid = Number(state.bid || 0), ask = Number(state.ask || 0), last = Number(state.last || 0);
    var hasMid = bid > 0 && ask > 0 && ask >= bid;
    var mid = hasMid ? Math.round(((bid + ask) / 2) * 100) / 100 : 0;
    return '<div class="otoptq otstkq num">' +
      '<button type="button" class="otqbtn" data-o="stkbid"' + (bid > 0 ? "" : " disabled") + '>买 <b data-qpatch="bid">' + (bid > 0 ? f2(bid) : "--") + "</b></button>" +
      '<button type="button" class="otqbtn" data-o="stkmid"' + (hasMid ? "" : " disabled") + '>中 <b data-qpatch="mid">' + (hasMid ? f2(mid) : "--") + "</b></button>" +
      '<button type="button" class="otqbtn" data-o="stkask"' + (ask > 0 ? "" : " disabled") + '>卖 <b data-qpatch="ask">' + (ask > 0 ? f2(ask) : "--") + "</b></button>" +
      '<span style="display:none"><b data-qpatch="last">' + (last > 0 ? f2(last) : "--") + "</b></span></div>";
  }

  function _moneyHtml(v, signed, fTotalHtml, fMoney) {
    if (typeof fTotalHtml === "function") return fTotalHtml(v, signed, "");
    var n = Number(v || 0);
    return (signed && n > 0 ? "+" : "") + "$" + fMoney(n);
  }

  function buyingPowerRowHtml(state, fMoney, fTotalHtml) {
    var parts = [];
    if (state.availableFunds != null && isFinite(Number(state.availableFunds))) {
      var af = Number(state.availableFunds);
      parts.push("可用 <b>$" + _moneyHtml(af, false, fTotalHtml, fMoney) + "</b>");
    }
    if (state.excessLiquidity != null && isFinite(Number(state.excessLiquidity))) {
      var ex = Number(state.excessLiquidity);
      parts.push('超额流动 <b class="' + (ex < 0 ? "down" : "") + '">$' + _moneyHtml(ex, false, fTotalHtml, fMoney) + "</b>");
    } else if (state.buyingPower != null && isFinite(Number(state.buyingPower)) && Number(state.buyingPower) > 0) {
      parts.push("购买力 <b>$" + _moneyHtml(Number(state.buyingPower), false, fTotalHtml, fMoney) + "</b>");
    }
    if (!parts.length) return "";
    return '<span class="otbpv num" data-d="bp">' + parts.join(" · ") + "</span>";
  }

  function footerSummaryHtml(state, fTotalHtml, fMoney, refPrice) {
    if (typeof window !== "undefined" && window.IbkrTicketV7 && window.IbkrTicketV7.footerSummaryHtml) {
      return window.IbkrTicketV7.footerSummaryHtml(state, fTotalHtml, fMoney, refPrice);
    }
    var m = state.secType === "OPT" ? 100 : 1;
    var estAmt = Math.abs(refPrice() * state.qty * m);
    var estHtml = "$" + (typeof fTotalHtml === "function" ? fTotalHtml(estAmt, false, "") : fMoney(estAmt));
    var afHtml = (state.availableFunds != null && isFinite(Number(state.availableFunds)))
      ? '<span class="otfoot-r"><span class="otbpv num" data-d="bp">可用 <b>$' + _moneyHtml(Number(state.availableFunds), false, fTotalHtml, fMoney) + "</b></span></span>"
      : "";
    return '<div class="otfoot num"><span class="otfoot-l">' + (state.secType === "OPT" ? "权利金" : "金额") + ' <b data-d="tot">' + estHtml + "</b></span>" + afHtml + "</div>";
  }

  function patchLiveQuoteDom(el, state, f2, cls, fMoney, refPrice, fTotalHtml) {
    if (!el) return;
    var headPx = el.querySelector(".othead .otquote");
    if (headPx) {
      var tone = cls(state.chg != null ? state.chg : (state.pct != null ? state.pct : 0));
      var pctTxt = state.pct != null && !isNaN(state.pct) ? "<small>" + (state.pct > 0 ? "+" : "") + Number(state.pct).toFixed(2) + "%</small>" : "";
      headPx.className = "otquote num " + tone;
      headPx.innerHTML = "<b>" + (state.last > 0 ? f2(state.last) : "--") + "</b>" + pctTxt;
    }
    var bEl = el.querySelector("[data-qpatch='bid']");
    if (bEl) bEl.textContent = state.bid > 0 ? f2(state.bid) : "--";
    var aEl = el.querySelector("[data-qpatch='ask']");
    if (aEl) aEl.textContent = state.ask > 0 ? f2(state.ask) : "--";
    var mEl = el.querySelector("[data-qpatch='mid']");
    if (mEl) mEl.textContent = (state.bid > 0 && state.ask > 0 && state.ask >= state.bid) ? f2((state.bid + state.ask) / 2) : "--";
    var lEl = el.querySelector("[data-qpatch='last']");
    if (lEl) lEl.textContent = state.last > 0 ? f2(state.last) : "--";
    var totEl = el.querySelector("[data-d='tot']");
    if (totEl) {
      var mult = state.secType === "OPT" ? 100 : 1;
      var amt = Math.abs(refPrice() * state.qty * mult);
      if (typeof fTotalHtml === "function" && typeof window !== "undefined" && window.DeskCore && window.DeskCore.fmtTruncMoneyHtml) {
        totEl.innerHTML = "$" + fTotalHtml(amt, false, "");
      } else {
        totEl.textContent = "$" + fMoney(amt);
      }
    }
  }

  function _escOpt(v) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.esc) return window.DeskCore.esc(v);
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function slLmtInlineHtml(state, stepFn, f2, slPxVal, slLmtVal, buyCover) {
    var sp = Number(slPxVal || 0), sl = Number(slLmtVal || sp || 0);
    var zero = Math.abs(sl - sp) < 1e-4;
    var pct = sp > 0 ? Math.abs((sl - sp) / sp) * 100 : 0;
    var lbl = zero ? "0%" : ((sl >= sp ? "+" : "-") + pct.toFixed(1) + "%");
    var warn = zero ? '<div class="ot-sllmt-bar" style="color:#b45309">限价同触发价（0 缓冲），跳空易触发后不成交</div>' : "";
    var ed = state.slLmtEdit
      ? '<div class="ot-sllmt-bar">' + stepFn("slLmt", f2(sl)) + '<button type="button" class="otqbtn" data-o="slbuf" data-v="0">0%</button><button type="button" class="otqbtn" data-o="slbuf" data-v="0.5">' + (buyCover ? "+" : "-") + '0.5%</button><button type="button" class="otqbtn" data-o="slbuf" data-v="1">' + (buyCover ? "+" : "-") + "1%</button></div>"
      : "";
    return '<div class="ot-sllmt-bar"><button type="button" class="otqbtn' + (zero ? " ot-sllmt-warn" : "") + '" data-o="togglesllmt" title="点击调整止损保护限价缓冲"><span data-d="sllmt-lbl">保护限价 ' + f2(sl) + " (" + lbl + ") ✎</span></button></div>" + warn + ed;
  }

  function optionBoxHtml(state, stepFn, f2, optMidFn) {
    if (state.secType !== "OPT") return "";
    var expOpts = state.optExpirations.length
      ? state.optExpirations.map(function (e) { return '<option value="' + _escOpt(e.value) + '"' + (e.value === state.optExpiry ? " selected" : "") + ">" + _escOpt(e.label) + "</option>"; }).join("")
      : (state.optExpiry ? '<option value="' + _escOpt(state.optExpiry) + '" selected>' + _escOpt(state.optExpiry) + "</option>" : '<option value="">' + (state.optLoading ? "加载中..." : "未选到期日") + "</option>");
    var picked = state.optStrike > 0 ? (state.symbol + " " + state.optExpiry + " " + state.optStrike + " " + (state.optRight === "C" ? "Call" : "Put")) : "请展开小链或宽屏期权链选合约";
    var pxQuick = pricingQuickBarHtml(state, f2);
    var chainTable = "";
    if (state.optChainOpen && state.optRows.length) {
      var body = state.optRows.map(function (row) {
        var c = row.call || {}, p = row.put || {};
        var cOn = state.optRight === "C" && Math.abs(state.optStrike - row.strike) < 1e-4;
        var pOn = state.optRight === "P" && Math.abs(state.optStrike - row.strike) < 1e-4;
        return '<tr><td class="otcell' + (cOn ? " on" : "") + '" data-o="pickopt" data-r="C" data-st="' + row.strike + '">' + f2(c.bid) + "/" + f2(c.ask) + '</td><td class="otst num">' + row.strike + '</td><td class="otcell' + (pOn ? " on" : "") + '" data-o="pickopt" data-r="P" data-st="' + row.strike + '">' + f2(p.bid) + "/" + f2(p.ask) + "</td></tr>";
      }).join("");
      chainTable = '<div class="otchain"><table class="num"><thead><tr><th>Call 买/卖</th><th>行权</th><th>Put 买/卖</th></tr></thead><tbody>' + body + "</tbody></table></div>";
    }
    var ambHtml = state.optAmbiguous && state.optChoices && state.optChoices.length
      ? '<div class="otamb"><span>多合约冲突：</span>' + state.optChoices.map(function (c) { return '<button type="button" class="otqbtn" data-o="pickcon" data-cid="' + _escOpt(c.con_id) + '">' + _escOpt(c.trading_class || c.local_symbol || c.con_id) + "</button>"; }).join("") + "</div>"
      : "";
    var wideBtn = typeof window !== "undefined" && window.DeskOptions ? '<button type="button" class="otqbtn" data-o="openwidechain">宽屏期权链 ↗</button>' : "";
    var undDis = state.type === "OCA";
    var undRow = '<div class="otr otch"><label class="ock' + (undDis ? " dis" : "") + '"><input type="checkbox" data-f="undTrigOn"' + (state.undTrigOn && !undDis ? " checked" : "") + (undDis ? " disabled" : "") + '>正股触发</label><div class="otc">' + (state.undTrigOn && !undDis ? '<select data-f="undTrigOp"><option value="ge"' + (state.undTrigOp === "ge" ? " selected" : "") + '>≥</option><option value="le"' + (state.undTrigOp === "le" ? " selected" : "") + ">≤</option></select>" + stepFn("undTrigPx", f2(state.undTrigPx)) : "") + "</div></div>";
    var expCtrl = '<select data-f="optExpiry">' + expOpts + '</select><button type="button" class="otqbtn" data-o="optchain">' + (state.optChainOpen ? "收起链" : "展开小链") + "</button>";
    return '<div class="otopt"><div class="otr"><label>合约</label><div class="otc"><span class="otsel num">' + _escOpt(picked) + "</span>" + wideBtn + '</div></div><div class="otr"><label>到期</label><div class="otc">' + expCtrl + "</div></div>" + ambHtml + pxQuick + chainTable + undRow + "</div>";
  }

  function buildOrderPayload(state, canChild) {
    var isOca = state.type === "OCA";
    var out = {
      symbol: state.symbol, sec_type: state.secType, side: state.side, intent: isOca ? "oca_tp_sl" : state.intent,
      qty: state.qty, order_type: state.type, limit_price: state.lmt,
      stop_price: ["STP", "STP LMT", "LIT", "MIT"].indexOf(state.type) >= 0 ? state.stp : null,
      trailing_percent: (state.type === "TRAIL" || state.type === "TRAIL LIMIT") && state.trailMode === "pct" ? state.trailVal : null,
      trail_amount: (state.type === "TRAIL" || state.type === "TRAIL LIMIT") && state.trailMode === "amt" ? state.trailVal : null,
      lmt_price_offset: state.type === "TRAIL LIMIT" ? state.lmtOffset : null,
      tif: state.tif, good_till_date: state.tif === "GTD" ? state.gtd : "",
      outside_rth: state.secType === "STK" && state.algoStrategy !== "Adaptive" && state.rth, child_outside_rth: state.secType === "STK" && !!state.childRth,
      use_price_mgmt_algo: state.algoStrategy === "Adaptive" ? null : !!state.pma,
      algo_strategy: state.algoStrategy || "",
      adaptive_priority: state.algoStrategy === "Adaptive" ? (state.adaptivePriority || "Normal") : "",
      take_profit: isOca ? !!state.ocaTp : (canChild && state.tp), take_profit_price: state.tpPx,
      stop_loss: isOca ? !!state.ocaSl : (canChild && state.sl), stop_loss_price: state.slPx, stop_loss_limit: state.slLmt || state.slPx,
      conditions: isOca ? [] : state.conds.map(function (row) { return { k: row.k, op: row.op || "ge", v: row.v, conj: row.conj || "and" }; }),
      conditions_cancel_order: isOca ? false : state.condCancel, conditions_ignore_rth: isOca ? false : state.condIgnoreRth,
      source: state.voiceSource, utterance: state.utterance
    };
    if (isOca && state.secType === "OPT" && state.position && Number(state.position.qty) > 0 && state.ocaUndOn) {
      var isCall = state.optRight !== "P";
      if (state.ocaTp && state.ocaTpUndPx > 0) out.take_profit_underlying_trigger = { op: isCall ? "ge" : "le", price: state.ocaTpUndPx };
      if (state.ocaSl) {
        out.stop_loss_order_type = state.ocaSlType;
        if (state.ocaSlType === "LMT") {
          out.stop_loss_price = null;
          if (state.ocaSlUndPx > 0) out.stop_loss_underlying_trigger = { op: isCall ? "le" : "ge", price: state.ocaSlUndPx };
        }
      }
    }
    if (state.secType === "OPT") {
      out.expiry = state.optExpiry; out.strike = state.optStrike; out.right = state.optRight;
      if (state.optConId > 0) out.con_id = state.optConId;
      if (!isOca && state.undTrigOn && state.undTrigPx > 0) out.underlying_trigger = { op: state.undTrigOp, price: state.undTrigPx };
    }
    return out;
  }

  function applyParsedPayload(state, p, utterance, opts, h) {
    if (!p || typeof p !== "object") return { symChanged: false, secChanged: false };
    var r2 = h.r2, normExpiry = h.normExpiry, normRight = h.normRight;
    var prevSym = state.symbol, prevSec = state.secType;
    var nextSym = p.symbol ? String(p.symbol).toUpperCase() : state.symbol;
    var symChanged = Boolean(nextSym && nextSym !== prevSym);
    if (symChanged) { state.symbol = nextSym; h.onSymbolChange(state.symbol); }
    state.secType = p.sec_type === "OPT" ? "OPT" : "STK";
    var secChanged = state.secType !== prevSec;
    Object.assign(state, {
      open: true, intent: p.intent || "open", side: String(p.side || "BUY").toLowerCase() === "sell" ? "sell" : "buy",
      qty: p.qty ? Number(p.qty) : state.qty, type: p.order_type ? String(p.order_type).toUpperCase() : state.type,
      rth: !!p.outside_rth, tp: !!p.take_profit, sl: !!p.stop_loss,
      algoStrategy: String(p.algo_strategy || ""), adaptivePriority: String(p.adaptive_priority || "Normal"),
      pma: p.use_price_mgmt_algo !== undefined && p.use_price_mgmt_algo !== null ? !!p.use_price_mgmt_algo : state.pma,
      tpslOpen: !!(p.take_profit || p.stop_loss),
      condCancel: !!p.conditions_cancel_order, condIgnoreRth: !!p.conditions_ignore_rth
    });
    if (p.limit_price != null) state.lmt = r2(p.limit_price);
    if (p.stop_price != null) state.stp = r2(p.stop_price);
    if (p.trailing_percent != null) { state.trailMode = "pct"; state.trailVal = Number(p.trailing_percent); }
    else if (p.trail_amount != null) { state.trailMode = "amt"; state.trailVal = Number(p.trail_amount); }
    if (p.lmt_price_offset != null) state.lmtOffset = Number(p.lmt_price_offset);
    if (p.tif) state.tif = String(p.tif).toUpperCase();
    if (p.good_till_date != null) state.gtd = String(p.good_till_date || "");
    if (p.take_profit_price != null) state.tpPx = r2(p.take_profit_price);
    if (p.stop_loss_price != null) state.slPx = r2(p.stop_loss_price);
    if (p.stop_loss_limit != null) state.slLmt = r2(p.stop_loss_limit);
    var rawUndTrig = p.underlying_trigger || null;
    if (state.type === "OCA" || state.intent === "oca_tp_sl") {
      Object.assign(state, { type: "OCA", intent: "oca_tp_sl", conds: [], condCancel: false, condIgnoreRth: false, undTrigOn: false });
    } else if (Array.isArray(p.conditions)) {
      state.conds = [];
      p.conditions.forEach(function (c) {
        if (c && c.is_underlying && !rawUndTrig) rawUndTrig = { op: c.op || "le", price: c.v };
        else if (c) state.conds.push({ k: c.k || "px", op: c.op || "ge", v: c.v, conj: c.conj || "and" });
      });
    } else state.conds = [];
    state.adv = Array.isArray(state.conds) && state.conds.length > 0 && state.type !== "OCA";
    if (state.secType === "OPT") {
      if (p.expiry) state.optExpiry = normExpiry(p.expiry);
      if (p.strike) state.optStrike = Number(p.strike);
      if (p.right) state.optRight = normRight(p.right);
      if (p.con_id != null) state.optConId = Number(p.con_id || 0);
      if (state.type !== "OCA" && rawUndTrig && rawUndTrig.price) {
        state.undTrigOn = true; state.undTrigOp = rawUndTrig.op || "le"; state.undTrigPx = r2(rawUndTrig.price);
      } else state.undTrigOn = false;
    } else { state.undTrigOn = false; state.optConId = 0; }
    state.voiceSource = (opts && opts.source) || "voice_ticket";
    state.utterance = utterance || "";
    state.previewId = (opts && opts.previewId) || "";
    state.aiInitiated = !!(opts && opts.aiInitiated);
    return { symChanged: symChanged, secChanged: secChanged };
  }

  function condHtml(state, condKinds, condOps, f2) {
    var condDis = state.type === "OCA";
    var rows = condDis ? "" : state.conds.map(function (row, i) {
      var conjSel = i > 0 ? '<select data-f="cconj" data-i="' + i + '"><option value="and"' + (row.conj !== "or" ? " selected" : "") + '>且</option><option value="or"' + (row.conj === "or" ? " selected" : "") + ">或</option></select>" : "";
      var kindSel = '<select data-f="ck" data-i="' + i + '">' + condKinds.map(function (kv) { return '<option value="' + kv[0] + '"' + (row.k === kv[0] ? " selected" : "") + ">" + kv[1] + "</option>"; }).join("") + "</select>";
      var opSel = row.k === "time" ? "" : '<select data-f="cop" data-i="' + i + '">' + condOps.map(function (kv) { return '<option value="' + kv[0] + '"' + (row.op === kv[0] ? " selected" : "") + ">" + kv[1] + "</option>"; }).join("") + "</select>";
      var valHtml = row.k === "time" ? '<input class="otime" data-f="cv" data-i="' + i + '" type="datetime-local" value="' + _escOpt(row.v || "") + '">'
        : '<div class="ostep"><button type="button" data-o="cdec" data-i="' + i + '">−</button><input class="num" data-f="cv" data-i="' + i + '" value="' + _escOpt(row.k === "vol" ? String(Math.max(0, Math.round(Number(row.v) || 0))) : f2(row.v)) + '" inputmode="decimal" autocomplete="off"><button type="button" data-o="cinc" data-i="' + i + '">+</button></div>' + ((row.k === "pct" || row.k === "margin") ? '<span class="otunit">%</span>' : "");
      return '<div class="otcondrow">' + conjSel + kindSel + opSel + valHtml + '<button type="button" class="otcrm" data-o="rmcond" data-i="' + i + '">删除</button></div>';
    }).join("");
    var opts = !condDis && state.conds.length ? '<div class="otcondopts"><label class="ock"><input type="checkbox" data-f="condCancel"' + (state.condCancel ? " checked" : "") + '>满足撤单</label><label class="ock"><input type="checkbox" data-f="condRth"' + (state.condIgnoreRth ? " checked" : "") + ">含盘外</label></div>" : "";
    return '<div class="otconds">' + rows + opts + '<button type="button" class="oadd" data-o="addcond"' + (condDis ? " disabled" : "") + ">＋ 添加</button></div>";
  }

  function headerHtml(root, state, f2, cls) {
    if (root.dataset.docked === "1" || root.dataset.editableSymbol !== "1") return "";
    var titleName = state.name && state.name !== state.symbol ? state.name : "";
    var pctHtml = state.pct != null && !isNaN(state.pct) ? "<small>" + (state.pct > 0 ? "+" : "") + Number(state.pct).toFixed(2) + "%</small>" : "";
    var pxTone = cls(state.chg != null ? state.chg : (state.pct != null ? state.pct : 0));
    var closeBtn = root.dataset.drawer === "1" ? '<button type="button" class="otx" data-o="drawerclose" aria-label="关闭">×</button>' : "";
    return '<div class="othead"><div class="othead-l"><input class="otsymin" data-f="symInput" value="' + _escOpt(state.symbol) + '" placeholder="代码" autocomplete="off"><span class="otname" title="' + _escOpt(titleName || state.symbol) + '">' + _escOpt(titleName) + '</span></div><span class="otquote num ' + pxTone + '"><b>' + (state.last > 0 ? f2(state.last) : "--") + "</b>" + pctHtml + "</span>" + closeBtn + "</div>";
  }

  function seedOcaPrices(state, refPx, r2, optMid, availClose) {
    var base = refPx > 0 ? r2(refPx) : r2(state.secType === "OPT" ? (optMid() || state.lmt) : (state.last || state.lmt));
    if (state.position && state.position.qty) {
      state.side = state.position.qty > 0 ? "sell" : "buy";
      state.qty = Math.max(1, Math.round(availClose() || Math.abs(state.position.qty)));
    }
    if (base > 0) {
      var off = state.secType === "OPT" ? Math.max(0.10, r2(base * 0.15)) : Math.max(1.0, r2(base * 0.03));
      state.tpPx = state.side === "sell" ? r2(base + off) : Math.max(0.05, r2(base - off));
      state.slPx = state.side === "sell" ? Math.max(0.05, r2(base - off)) : r2(base + off);
      state.slLmt = state.slPx; state.slLmtTouched = false;
    }
  }

  function enterOcaMode(state, refPx, fromBtn, r2, optMid, availClose) {
    var nextTif = fromBtn ? "GTC" : ((state.tif === "IOC" || state.tif === "OPG") ? "GTC" : (state.tif || "GTC"));
    Object.assign(state, { open: true, type: "OCA", intent: "oca_tp_sl", algoStrategy: "", adaptivePriority: "Normal", maxActive: false, maxBusy: false, maxHint: "", maxCache: null, tif: nextTif, conds: [], condCancel: false, condIgnoreRth: false, undTrigOn: false, adv: false, tpslOpen: true, tp: false, sl: false, rth: state.secType === "STK", ocaTp: true, ocaSl: true, ocaUndOn: false, ocaSlType: "STP LMT" });
    seedOcaPrices(state, refPx || 0, r2, optMid, availClose);
    if (state.last > 0) {
      var isCall = state.optRight !== "P";
      state.ocaTpUndPx = r2(state.last * (isCall ? 1.02 : 0.98));
      state.ocaSlUndPx = r2(state.last * (isCall ? 0.98 : 1.02));
    }
  }

  function enterCloseMode(state, refPx, asRoll, r2, optMid, availClose) {
    var keepRth = state.secType === "STK";
    var nextTif = (state.tif === "IOC" || state.tif === "OPG") ? "DAY" : (state.tif || "DAY");
    Object.assign(state, { open: true, intent: asRoll ? "close" : "flatten", type: "LMT", algoStrategy: "", adaptivePriority: "Normal", pma: asRoll ? state.pma : false, tif: nextTif, rth: keepRth, maxActive: false, maxBusy: false, maxHint: "", maxCache: null, tp: false, sl: false, tpslOpen: false, slLmtEdit: false, adv: false, conds: [], condCancel: false, condIgnoreRth: false, undTrigOn: false });
    if (state.position && state.position.qty) {
      state.side = state.position.qty > 0 ? "sell" : "buy";
      state.qty = asRoll ? Math.max(1, Math.round(availClose() || Math.abs(state.position.qty))) : Math.max(1, Math.round(Math.abs(state.position.qty)));
    }
    var natStk = !asRoll && state.secType === "STK" ? (state.side === "sell" ? (state.bid || state.last) : (state.ask || state.last)) : 0;
    var base = refPx > 0 ? r2(refPx) : r2(state.secType === "OPT" ? (optMid() || state.lmt) : (natStk || state.last || state.lmt));
    if (base > 0) state.lmt = base;
  }

  function _inferLegRole(o, parentOrd, siblings) {
    var r = String((o && o.leg_role) || "").trim().toLowerCase();
    if (r === "parent") return "parent";
    if (r === "take_profit" || r === "tp") return "take_profit";
    if (r === "stop_loss" || r === "stop" || r === "sl") return "stop_loss";
    var ot = String((o && o.order_type) || "").toUpperCase();
    if (ot === "STP" || ot === "STP LMT" || ot === "TRAIL" || ot === "TRAIL LIMIT") return "stop_loss";
    if (parentOrd) {
      var pPx = Number(parentOrd.limit_price || parentOrd.stop_price || 0);
      var cPx = Number(o.limit_price || o.stop_price || 0);
      if (pPx > 0 && cPx > 0 && Math.abs(cPx - pPx) > 1e-6) {
        var pBuy = String(parentOrd.side || "").toUpperCase() === "BUY";
        return (pBuy ? cPx > pPx : cPx < pPx) ? "take_profit" : "stop_loss";
      }
      return "take_profit";
    }
    if (Array.isArray(siblings) && siblings.length > 1 && (ot === "LMT" || ot === "MIT" || ot === "LIT")) {
      var hasStp = siblings.some(function (s) {
        var sot = String((s && s.order_type) || "").toUpperCase();
        var sr = String((s && s.leg_role) || "").toLowerCase();
        return sr === "stop_loss" || sr === "stop" || sot === "STP" || sot === "STP LMT" || sot === "TRAIL" || sot === "TRAIL LIMIT";
      });
      if (hasStp) return "take_profit";
    }
    return "child";
  }

  function _roleRank(role) {
    return role === "take_profit" ? 0 : (role === "stop_loss" ? 1 : 2);
  }

  function groupOpenOrders(list) {
    var arr = Array.isArray(list) ? list : [];
    var entries = arr.map(function (o, i) { return { order: o, idx: i, children: [], attachedTo: null, role: "" }; });
    var byOid = {};
    var parentByDraft = {};
    entries.forEach(function (e) {
      var o = e.order || {};
      var oid = Number(o.ib_order_id || 0);
      if (oid > 0) byOid[oid] = e;
      var did = String(o.draft_id || "");
      var lr = String(o.leg_role || "").toLowerCase();
      if (did && (lr === "parent" || (!lr && !o.oca_group && Number(o.parent_id || 0) === 0 && Array.isArray(o.child_order_ids) && o.child_order_ids.length > 0))) {
        parentByDraft[did] = e;
      }
    });
    entries.forEach(function (e) {
      var o = e.order || {};
      var pid = Number(o.parent_id || 0);
      var p = (pid > 0 && byOid[pid] && byOid[pid] !== e) ? byOid[pid] : null;
      if (!p && o.draft_id && parentByDraft[o.draft_id] && parentByDraft[o.draft_id] !== e) p = parentByDraft[o.draft_id];
      if (p) { e.attachedTo = p; p.children.push(e); }
    });
    var ocaMap = {};
    entries.forEach(function (e) {
      if (e.attachedTo || e.children.length) return;
      var oca = String((e.order && e.order.oca_group) || "").trim();
      if (!oca) return;
      if (!ocaMap[oca]) ocaMap[oca] = [];
      ocaMap[oca].push(e);
    });
    var emitted = {};
    var groups = [];
    entries.forEach(function (e) {
      var rootEntry = e.attachedTo || e;
      if (emitted[rootEntry.idx]) return;
      if (rootEntry.children.length) {
        emitted[rootEntry.idx] = true;
        rootEntry.role = "parent";
        var kids = rootEntry.children.map(function (ce) {
          emitted[ce.idx] = true;
          ce.role = _inferLegRole(ce.order, rootEntry.order, null);
          return ce;
        }).sort(function (a, b) { return (_roleRank(a.role) - _roleRank(b.role)) || (a.idx - b.idx); });
        var po = rootEntry.order || {};
        groups.push({ kind: "bracket", groupKey: "brk_" + (Number(po.ib_order_id || 0) || Number(po.perm_id || 0) || po.draft_id || rootEntry.idx), parent: rootEntry, children: kids });
        return;
      }
      var oca = String((e.order && e.order.oca_group) || "").trim();
      if (oca && ocaMap[oca] && ocaMap[oca].length >= 2) {
        var rawSibs = ocaMap[oca].map(function (se) { return se.order; });
        var legs = ocaMap[oca].map(function (se) {
          emitted[se.idx] = true;
          se.role = _inferLegRole(se.order, null, rawSibs);
          return se;
        }).sort(function (a, b) { return (_roleRank(a.role) - _roleRank(b.role)) || (a.idx - b.idx); });
        groups.push({ kind: "oca", groupKey: "oca_" + oca, legs: legs });
        return;
      }
      emitted[e.idx] = true;
      groups.push({ kind: "single", entry: e });
    });
    return groups;
  }

  window.IbkrOptionTicket = {
    stepSizeFor: stepSizeFor,
    roundOptionPrice: roundOptionPrice,
    qtyPresetsHtml: qtyPresetsHtml,
    pricingQuickBarHtml: pricingQuickBarHtml,
    stockPricingQuickBarHtml: stockPricingQuickBarHtml,
    buyingPowerRowHtml: buyingPowerRowHtml,
    footerSummaryHtml: footerSummaryHtml,
    tifSessionHtml: tifSessionHtml,
    patchLiveQuoteDom: patchLiveQuoteDom,
    riskSnapshotHtml: riskSnapshotHtml,
    applyOptContextNonDestructive: applyOptContextNonDestructive,
    availCloseQty: availCloseQty,
    seedTpSl: seedTpSl,
    extractLeg1Filled: extractLeg1Filled,
    rollBannerHtml: rollBannerHtml,
    extendedHoursMainHtml: extendedHoursMainHtml,
    childOutsideRthHtml: childOutsideRthHtml,
    slLmtInlineHtml: slLmtInlineHtml,
    optionBoxHtml: optionBoxHtml,
    buildOrderPayload: buildOrderPayload,
    applyParsedPayload: applyParsedPayload,
    condHtml: condHtml,
    headerHtml: headerHtml,
    seedOcaPrices: seedOcaPrices,
    enterOcaMode: enterOcaMode,
    enterCloseMode: enterCloseMode,
    groupOpenOrders: groupOpenOrders
  };
})();
