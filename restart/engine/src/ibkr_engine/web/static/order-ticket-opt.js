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

  function qtyPresetsHtml(state) {
    var isCloseMode = state.intent === "close" || state.type === "OCA";
    if (isCloseMode && state.position && state.position.qty) {
      var avail = availCloseQty(state);
      var totalAbs = Math.abs(Number(state.position.qty) || 0);
      var occupied = Math.max(0, totalAbs - avail);
      var q25 = Math.max(1, Math.floor(avail * 0.25));
      var q50 = Math.max(1, Math.floor(avail * 0.5));
      var occNote = occupied > 0 ? "（在途占 " + occupied + "）" : "";
      return '<div class="otqrow num">' +
        '<span class="otqinfo">可平 ' + avail + (state.secType === "OPT" ? " 张" : " 股") + occNote + "</span>" +
        (avail > 0
          ? '<button type="button" class="otqbtn" data-o="qset" data-q="' + q25 + '">25%</button>' +
            '<button type="button" class="otqbtn" data-o="qset" data-q="' + q50 + '">50%</button>' +
            '<button type="button" class="otqbtn" data-o="qset" data-q="' + avail + '">全平 ' + avail + "</button>"
          : "") +
        "</div>";
    }
    var presets = state.secType === "OPT" ? [1, 2, 5, 10] : [10, 50, 100, 500];
    return '<div class="otqrow num">' + presets.map(function (q) {
      return '<button type="button" class="otqbtn' + (Number(state.qty) === q ? " on" : "") + '" data-o="qset" data-q="' + q + '">' + q + (state.secType === "OPT" ? "张" : "股") + "</button>";
    }).join("") + "</div>";
  }

  function pricingQuickBarHtml(state, f2) {
    if (state.secType !== "OPT" || !(state.optStrike > 0)) return "";
    var bid = Number(state.optBid || 0);
    var ask = Number(state.optAsk || 0);
    var hasMid = bid > 0 && ask > 0;
    var mid = hasMid ? r4((bid + ask) / 2) : (state.optLast > 0 ? Number(state.optLast) : 0);
    var sp = hasMid && mid > 0 ? Math.round((ask - bid) / mid * 1000) / 10 : null;
    var md = mdText(Number(state.optMdType || 0));
    return '<div class="otoptq num">' +
      (md.text ? '<span class="oc-md ' + md.cls + '">' + md.text + "</span>" : "") +
      "<span>买一 " + f2(bid) + "</span>" +
      "<span>中 " + f2(mid) + "</span>" +
      "<span>卖一 " + f2(ask) + "</span>" +
      (sp != null ? '<span class="' + (sp > 5 ? "down" : "") + '">价差 ' + sp.toFixed(1) + "%</span>" : "") +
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
    if (px > 0) {
      if (buy && isCall) {
        maxGain = "无限";
        maxLoss = "-$" + fMoney(px * mult * q);
      } else if (buy && !isCall) {
        maxGain = "+$" + fMoney(Math.max(0, k - px) * mult * q);
        maxLoss = "-$" + fMoney(px * mult * q);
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
      if (q.bid != null) state.optBid = Number(q.bid || 0);
      if (q.ask != null) state.optAsk = Number(q.ask || 0);
      if (q.last != null) state.optLast = Number(q.last || 0);
      if (q.iv != null) state.optIv = q.iv;
      if (q.delta != null) state.optDelta = q.delta;
      if (q.theta != null) state.optTheta = q.theta;
      if (q.gamma != null) state.optGamma = q.gamma;
      if (q.volume != null) state.optVolume = q.volume;
      if (q.oi != null) state.optOi = q.oi;
      state.optMdType = Number(q.md_type || 0);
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

  window.IbkrOptionTicket = {
    stepSizeFor: stepSizeFor,
    roundOptionPrice: roundOptionPrice,
    qtyPresetsHtml: qtyPresetsHtml,
    pricingQuickBarHtml: pricingQuickBarHtml,
    riskSnapshotHtml: riskSnapshotHtml,
    applyOptContextNonDestructive: applyOptContextNonDestructive,
    availCloseQty: availCloseQty,
    seedTpSl: seedTpSl,
    extractLeg1Filled: extractLeg1Filled,
    rollBannerHtml: rollBannerHtml
  };
})();
