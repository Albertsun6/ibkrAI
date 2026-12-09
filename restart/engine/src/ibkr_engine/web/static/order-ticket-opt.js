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
    var isCloseMode = state.intent === "close" || state.type === "OCA" || _closingDir(state);
    if (isCloseMode && state.position && state.position.qty) {
      var avail = availCloseQty(state);
      var totalAbs = Math.abs(Number(state.position.qty) || 0);
      var occupied = Math.max(0, totalAbs - avail);
      var q25 = Math.max(1, Math.floor(avail * 0.25));
      var q50 = Math.max(1, Math.floor(avail * 0.5));
      var curQ = Math.round(Number(state.qty) || 0);
      var occNote = occupied > 0 ? "（在途占 " + occupied + "）" : "";
      return '<div class="otqrow num">' +
        '<span class="otqinfo">可平 ' + avail + (state.secType === "OPT" ? " 张" : " 股") + occNote + "</span>" +
        (avail > 0
          ? '<button type="button" class="otqbtn' + (curQ === q25 ? " on" : "") + '" data-o="qset" data-q="' + q25 + '">25%</button>' +
            '<button type="button" class="otqbtn' + (curQ === q50 ? " on" : "") + '" data-o="qset" data-q="' + q50 + '">50%</button>' +
            '<button type="button" class="otqbtn' + (curQ === avail ? " on" : "") + '" data-o="qset" data-q="' + avail + '">全部</button>'
          : "") +
        "</div>";
    }
    var presets = state.secType === "OPT" ? [1, 2, 5] : [50, 100, 500];
    return '<div class="otqrow num">' + presets.map(function (q) {
      return '<button type="button" class="otqbtn' + (Number(state.qty) === q ? " on" : "") + '" data-o="qset" data-q="' + q + '">' + q + (state.secType === "OPT" ? "张" : "股") + "</button>";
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
    var rthAllowed = state.secType === "STK" && (isOca || state.type === "LMT" || state.type === "STP LMT");
    var rthEffective = rthAllowed && !!state.rth && state.tif !== "IOC";
    var hasConds = !!(state.conds && state.conds.length);
    var trigBlocked = ["STP", "STP LMT", "LIT", "MIT", "TRAIL", "TRAIL LIMIT", "MOC", "LOC"].indexOf(state.type) >= 0;
    var iocAllowed = !isOca && !isBracket && !hasConds && !trigBlocked;
    var cur = String(state.tif || "DAY") + "_" + (rthEffective ? "EXT" : "RTH");
    var disReason = state.secType === "OPT" ? "（期权仅盘中）" : "（当前类型仅盘中）";
    var opt = function (val, lbl, dis) {
      return '<option value="' + val + '"' + (cur === val ? " selected" : "") + (dis ? " disabled" : "") + ">" + lbl + "</option>";
    };
    var sel = '<select data-f="tifSession">' +
      '<optgroup label="全时段（夜盘 / 盘前盘后 / 盘中）">' +
        opt("DAY_EXT", "全时段 · 当日有效 (DAY)" + (rthAllowed ? "" : disReason), !rthAllowed) +
        opt("GTC_EXT", "全时段 · 撤前有效 (GTC)" + (rthAllowed ? "" : disReason), !rthAllowed) +
        opt("GTD_EXT", "全时段 · 指定日期 (GTD)" + (rthAllowed ? "" : disReason), !rthAllowed) +
      "</optgroup>" +
      '<optgroup label="仅盘中（09:30–16:00 常规时段）">' +
        opt("DAY_RTH", "仅盘中 · 当日有效 (DAY)", false) +
        opt("GTC_RTH", "仅盘中 · 撤前有效 (GTC)", false) +
        opt("GTD_RTH", "仅盘中 · 指定日期 (GTD)", false) +
        opt("IOC_RTH", "即成即撤 (IOC)" + (iocAllowed ? "" : "（当前不可用）"), !iocAllowed) +
      "</optgroup></select>";
    var html = rowFn("有效期", sel);
    var sess = detectSessionKind();
    if (state.secType === "STK" && sess.kind === "pause") {
      html += '<div class="otwarn" style="margin:2px 0 4px">当前为 20:00–21:00 ET 交易所日切休市，全时段限价单将于 21:00 夜盘开市后参与撮合。</div>';
    }
    return html;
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
    if (state.secType !== "STK" || state.type === "MKT" || state.type === "MOC" || state.type === "OCA") return "";
    var bid = Number(state.bid || 0);
    var ask = Number(state.ask || 0);
    var last = Number(state.last || 0);
    var hasMid = bid > 0 && ask > 0 && ask >= bid;
    var mid = hasMid ? Math.round(((bid + ask) / 2) * 100) / 100 : 0;
    return '<div class="otoptq otstkq num">' +
      '<button type="button" class="otqbtn" data-o="stkbid"' + (bid > 0 ? "" : " disabled") + '>买一 <b data-qpatch="bid">' + (bid > 0 ? f2(bid) : "--") + "</b></button>" +
      '<button type="button" class="otqbtn" data-o="stkmid"' + (hasMid ? "" : " disabled") + '>Mid <b data-qpatch="mid">' + (hasMid ? f2(mid) : "--") + "</b></button>" +
      '<button type="button" class="otqbtn" data-o="stkask"' + (ask > 0 ? "" : " disabled") + '>卖一 <b data-qpatch="ask">' + (ask > 0 ? f2(ask) : "--") + "</b></button>" +
      '<span style="display:none"><b data-qpatch="last">' + (last > 0 ? f2(last) : "--") + "</b></span>" +
      "</div>";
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
    if (state.type === "OCA") {
      var pos = state.position || {};
      var base = Number(pos.avg || 0) > 0 ? Number(pos.avg) : refPrice();
      var mult = state.secType === "OPT" ? Number(pos.multiplier || 100) : 1;
      var q = Math.max(1, Number(state.qty || 1));
      var dirMult = Number(pos.qty || 0) < 0 ? -1 : (Number(pos.qty || 0) > 0 ? 1 : (state.side === "sell" ? 1 : -1));
      var bits = [];
      if (state.ocaTp && base > 0 && Number(state.tpPx) > 0) {
        var tpPnl = (Number(state.tpPx) - base) * q * mult * dirMult;
        bits.push('<span class="' + (tpPnl >= 0 ? "up" : "down") + '">止盈 ' + (typeof fTotalHtml === "function" ? fTotalHtml(tpPnl, true, "") : fMoney(tpPnl)) + "</span>");
      }
      if (state.ocaSl && base > 0) {
        var slUse = Number(state.slLmt || state.slPx || 0);
        if (slUse > 0) {
          var slPnl = (slUse - base) * q * mult * dirMult;
          bits.push('<span class="' + (slPnl >= 0 ? "up" : "down") + '">止损 ' + (typeof fTotalHtml === "function" ? fTotalHtml(slPnl, true, "") : fMoney(slPnl)) + "</span>");
        }
      }
      return '<div class="otfoot num"><span class="otfoot-l" title="按止盈/止损保护限价估算，未含佣金">预计盈亏</span><span class="otfoot-r">' + (bits.length ? bits.join(" · ") : "--") + "</span></div>";
    }
    var m = state.secType === "OPT" ? 100 : 1;
    var estAmt = Math.abs(refPrice() * state.qty * m);
    var estHtml = typeof fTotalHtml === "function" ? fTotalHtml(estAmt, false, " USD") : (fMoney(estAmt) + " USD");
    var bpHtml = buyingPowerRowHtml(state, fMoney, fTotalHtml);
    return '<div class="otfoot num"><span class="otfoot-l">' + (state.secType === "OPT" ? "预估权利金" : "预估金额") + ' <b data-d="tot">' + estHtml + "</b></span>" + (bpHtml ? '<span class="otfoot-r">' + bpHtml + "</span>" : "") + "</div>";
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
        totEl.innerHTML = fTotalHtml(amt, false, " USD");
      } else {
        totEl.textContent = fMoney(amt) + " USD";
      }
    }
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
    childOutsideRthHtml: childOutsideRthHtml
  };
})();
