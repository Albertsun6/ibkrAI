/* v7 股票交易票据精简视图、分离式有效期/盘外、内嵌挂单与高醒目弹窗辅助模块（window.IbkrTicketV7）。 */
(function (root) {
  "use strict";

  function esc(v) {
    if (root.DeskCore && root.DeskCore.esc) return root.DeskCore.esc(v);
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function rthAllowedFor(state, isOca) {
    if (!state || state.secType !== "STK") return false;
    if (state.tif === "IOC") return false;
    return isOca || state.type === "LMT" || state.type === "STP LMT";
  }

  function tifRthRowHtml(state, rowFn, isOca, isBracket) {
    var hasConds = !!(state.conds && state.conds.length);
    var trigBlocked = ["STP", "STP LMT", "LIT", "MIT", "TRAIL", "TRAIL LIMIT", "MOC", "LOC"].indexOf(state.type) >= 0;
    var iocAllowed = !isOca && !isBracket && !hasConds && !trigBlocked && state.intent !== "flatten";
    var isCloseOnly = state.type === "MOC" || state.type === "LOC";
    var cur = String(state.tif || "DAY").toUpperCase();
    var opt = function (v, lbl, dis) {
      return '<option value="' + v + '"' + (cur === v ? " selected" : "") + (dis ? " disabled" : "") + ">" + lbl + "</option>";
    };
    var sel = '<select data-f="tif">' +
      opt("DAY", "当日 DAY", false) +
      opt("GTC", "撤前 GTC", isCloseOnly) +
      opt("GTD", "指定 GTD", isCloseOnly) +
      opt("IOC", "即成 IOC", !iocAllowed || isCloseOnly) +
      "</select>";
    var rthOk = rthAllowedFor(state, isOca);
    var rthOn = rthOk && !!state.rth;
    var rthChk = '<label class="ock rth-chk' + (rthOn ? " on" : "") + (rthOk ? "" : " dis") + '" title="IBKR Outside RTH：覆盖盘前/盘后/夜盘 23×5"><input type="checkbox" data-f="rth"' +
      (rthOn ? " checked" : "") + (rthOk ? "" : " disabled") + ">盘外</label>";
    return rowFn("有效期", '<div class="tif-row">' + sel + rthChk + "</div>");
  }

  function qtyPresetsHtml(state) {
    if (!state || state.intent === "flatten") return "";
    if (state.type === "OCA" && state.position && state.position.qty) {
      var avail = state.position.available_close_qty != null
        ? Math.max(0, Math.floor(Number(state.position.available_close_qty) || 0))
        : Math.max(0, Math.floor(Math.abs(Number(state.position.qty) || 0)));
      if (avail <= 0) return "";
      var q25 = Math.max(1, Math.floor(avail * 0.25));
      var q50 = Math.max(1, Math.floor(avail * 0.5));
      var curQ = Math.round(Number(state.qty) || 0);
      return '<div class="otqrow num">' +
        '<button type="button" class="otqbtn' + (curQ === q25 ? " on" : "") + '" data-o="qset" data-q="' + q25 + '">25%</button>' +
        '<button type="button" class="otqbtn' + (curQ === q50 ? " on" : "") + '" data-o="qset" data-q="' + q50 + '">50%</button>' +
        '<button type="button" class="otqbtn' + (curQ === avail ? " on" : "") + '" data-o="qset" data-q="' + avail + '">全部</button>' +
        "</div>";
    }
    if (state.secType === "OPT") {
      return '<div class="otqrow num">' + [1, 2, 5].map(function (q) {
        return '<button type="button" class="otqbtn' + (Number(state.qty) === q ? " on" : "") + '" data-o="qset" data-q="' + q + '">' + q + "</button>";
      }).join("") + "</div>";
    }
    var presets = [100, 200, 300, 500];
    var btns = presets.map(function (q) {
      return '<button type="button" class="otqbtn' + (!state.maxActive && Number(state.qty) === q ? " on" : "") + '" data-o="qset" data-q="' + q + '">' + q + "</button>";
    }).join("");
    var maxLbl = state.maxBusy ? "测算..." : "最多";
    var sellCls = state.side === "sell" ? " sell" : "";
    btns += '<button type="button" class="otqbtn allin' + sellCls + (state.maxActive ? " on" : "") + '" data-o="qmax"' + (state.maxBusy ? " disabled" : "") + ' title="按当前方向含保证金测算最多可下单股数">' + maxLbl + "</button>";
    var hintHtml = state.maxActive && state.maxHint ? '<div class="ot-allin-note num" data-d="max-hint">' + esc(state.maxHint) + "</div>" : "";
    return '<div class="otqrow num">' + btns + "</div>" + hintHtml;
  }

  function stockPricingQuickBarHtml(state, f2) {
    if (!state || state.secType !== "STK" || state.type === "MKT" || state.type === "MOC" || state.type === "OCA") return "";
    var bid = Number(state.bid || 0);
    var ask = Number(state.ask || 0);
    var last = Number(state.last || 0);
    var hasMid = bid > 0 && ask > 0 && ask >= bid;
    var mid = hasMid ? Math.round(((bid + ask) / 2) * 100) / 100 : 0;
    return '<div class="otoptq otstkq num">' +
      '<button type="button" class="otqbtn" data-o="stkbid"' + (bid > 0 ? "" : " disabled") + '>买 <b data-qpatch="bid">' + (bid > 0 ? f2(bid) : "--") + "</b></button>" +
      '<button type="button" class="otqbtn" data-o="stkmid"' + (hasMid ? "" : " disabled") + '>中 <b data-qpatch="mid">' + (hasMid ? f2(mid) : "--") + "</b></button>" +
      '<button type="button" class="otqbtn" data-o="stkask"' + (ask > 0 ? "" : " disabled") + '>卖 <b data-qpatch="ask">' + (ask > 0 ? f2(ask) : "--") + "</b></button>" +
      '<span style="display:none"><b data-qpatch="last">' + (last > 0 ? f2(last) : "--") + "</b></span>" +
      "</div>";
  }

  function _moneySpan(v, fTotalHtml, fMoney) {
    if (typeof fTotalHtml === "function") return fTotalHtml(v, false, "");
    return fMoney(v);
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
      return '<div class="otfoot num"><span class="otfoot-l">预计盈亏</span><span class="otfoot-r">' + (bits.length ? bits.join(" · ") : "--") + "</span></div>";
    }
    var m = state.secType === "OPT" ? 100 : 1;
    var estAmt = Math.abs(refPrice() * state.qty * m);
    var estHtml = "$" + _moneySpan(estAmt, fTotalHtml, fMoney);
    var afHtml = (state.availableFunds != null && isFinite(Number(state.availableFunds)))
      ? '<span class="otfoot-r"><span class="otbpv num" data-d="bp">可用 <b>$' + _moneySpan(Number(state.availableFunds), fTotalHtml, fMoney) + "</b></span></span>"
      : "";
    return '<div class="otfoot num"><span class="otfoot-l">' + (state.secType === "OPT" ? "权利金" : "金额") + ' <b data-d="tot">' + estHtml + "</b></span>" + afHtml + "</div>";
  }

  function _typeZhShort(code) {
    return { LMT: "限价", MKT: "市价", STP: "止损", "STP LMT": "止损限价", LIT: "触及限价", MIT: "触及市价", TRAIL: "追踪止损", "TRAIL LIMIT": "追踪限价", MOC: "收盘市价", LOC: "收盘限价", OCA: "止盈止损" }[String(code || "").toUpperCase()] || String(code || "限价");
  }

  function _statusZhShort(st) {
    return { Submitted: "已报", PreSubmitted: "预提交", PendingSubmit: "待提交", ApiPending: "待提交", PendingCancel: "待撤", Partial: "部分成交", Inactive: "未生效" }[String(st || "")] || String(st || "已报");
  }

  function openOrdersSectionHtml(state, f2) {
    var list = Array.isArray(state && state.openOrders) ? state.openOrders : [];
    if (!list.length) return "";
    var rows = list.map(function (o, idx) {
      var isBuy = String(o.side || "").toUpperCase() === "BUY";
      var qty = Number(o.remaining || o.qty || 0);
      var hasLmt = o.limit_price != null && Number(o.limit_price) > 0;
      var hasStp = o.stop_price != null && Number(o.stop_price) > 0;
      var px = hasLmt && hasStp ? ("触发 " + f2(o.stop_price) + " / " + f2(o.limit_price)) : (hasLmt ? f2(o.limit_price) : (hasStp ? f2(o.stop_price) : "市价"));
      var isManual = !!o.manual;
      var allow = o.allowed_actions || {};
      var hasDraft = !!o.draft_id;
      var canAmend = !isManual && allow.can_amend !== false && hasDraft;
      var canDirectCancel = isManual ? (Number(o.client_id || 0) === 0 && Number(o.perm_id || 0) > 0) : (Number(o.perm_id || 0) > 0 || Number(o.ib_order_id || 0) > 0);
      var canCancel = (hasDraft && !isManual && allow.can_cancel !== false) || canDirectCancel;
      var key = o.perm_id ? ("p_" + o.perm_id) : ("o_" + (o.ib_order_id || idx));
      var twsTag = isManual ? '<span class="ot-ord-tws" title="外部 TWS/App 手动单（支持 clientId=0 绑定代撤）">TWS</span>' : "";
      var amendBtn = canAmend ? '<button type="button" class="ot-ord-btn" data-o="ordamend" data-idx="' + idx + '">改</button>' : "";
      var cancelBtn = canCancel
        ? '<button type="button" class="ot-ord-btn del" data-o="ordcancel" data-idx="' + idx + '" data-manual="' + (!hasDraft ? "1" : "0") + '">撤</button>'
        : "";
      var metaBits = [String(o.tif || "DAY").toUpperCase()];
      if (o.outside_rth) metaBits.push("盘外");
      metaBits.push(_statusZhShort(o.status));
      return '<div class="ot-ord-row" data-ord-key="' + esc(key) + '">' +
        '<div class="ot-ord-l">' +
          '<span class="ot-ord-side ' + (isBuy ? "buy" : "sell") + '">' + (isBuy ? "买" : "卖") + "</span>" +
          '<div class="ot-ord-main num">' +
            '<div class="ot-ord-info"><b>' + esc(String(qty)) + "</b> @ <b>" + esc(px) + "</b> · " + esc(_typeZhShort(o.order_type)) + "</div>" +
            '<div class="ot-ord-meta">' + esc(metaBits.join(" · ")) + "</div>" +
          "</div>" +
          twsTag +
        "</div>" +
        '<div class="ot-ord-acts">' + amendBtn + cancelBtn + "</div>" +
      "</div>";
    }).join("");
    return '<div class="ot-ord-sec"><div class="ot-ord-hd"><span>挂单 (' + list.length + ')</span><span>' + esc(state.symbol || "") + '</span></div><div class="ot-ord-list">' + rows + "</div></div>";
  }

  function patchOpenOrdersDom(el, state, f2) {
    if (!el || !el.querySelector) return;
    var cur = el.querySelector(".ot-ord-sec");
    var nextHtml = openOrdersSectionHtml(state, f2);
    if (!nextHtml) {
      if (cur && cur.parentNode) cur.parentNode.removeChild(cur);
      return;
    }
    if (cur) {
      cur.outerHTML = nextHtml;
    } else if (typeof document !== "undefined") {
      var wrap = document.createElement("div");
      wrap.innerHTML = nextHtml;
      if (wrap.firstChild) el.appendChild(wrap.firstChild);
    }
  }

  function recalcMaxFromPrice(state, newPx) {
    if (!state || !state.maxActive || !state.maxCache) return false;
    var c = state.maxCache;
    var px = Number(newPx || 0);
    if (!(px > 0) || !(c.refPrice > 0) || !(c.perShareMargin > 0)) return false;
    var scaledMargin = c.perShareMargin * (px / c.refPrice);
    var bufPct = Number(c.safetyBufferPct || 0.005);
    var avail = Number(c.availAtFlat || 0);
    var estOpen = avail > 0 ? Math.max(0, Math.floor(avail / (scaledMargin + px * bufPct))) : 0;
    var flatQ = Number(c.flattenQty || 0);
    var nextQty = Math.max(1, flatQ + estOpen);
    state.qty = nextQty;
    var ratePct = c.marginRatePct || Math.max(1, Math.min(100, Math.round((c.perShareMargin / c.refPrice) * 100)));
    var dirTxt = state.side === "sell" ? "做空" : "做多";
    state.maxHint = flatQ > 0 && estOpen > 0
      ? (dirTxt + "保证金 ~" + ratePct + "% · 含" + (state.side === "sell" ? "平多" : "平空") + " " + flatQ + " + 新开 " + estOpen + "，最多 " + nextQty)
      : (dirTxt + "保证金 ~" + ratePct + "% · 按新价折算最多 " + nextQty);
    return true;
  }

  function _fmtUsdClean(raw) {
    var s = String(raw == null ? "" : raw).replace(/\s*USD\s*$/i, "").trim();
    if (!s || s === "--") return "--";
    if (s.charAt(0) === "$" || s.charAt(0) === "-" || s.charAt(0) === "+") return s;
    return "$" + s;
  }

  function buildModalWhatIfHtml(w, trialOnly) {
    var st = w && w.margin_states;
    var warns = (w && Array.isArray(w.warnings) ? w.warnings : []).filter(Boolean);
    var warnHtml = warns.length ? '<div class="otack" style="display:block;margin-top:6px">' + esc(warns.join("；")) + "</div>" : "";
    if (!w || (!w.ok && !st)) {
      var errTxt = (w && w.warnings && w.warnings.length) ? w.warnings.join("；") : ((w && (w.message || w.margin)) || "试算未获通过");
      return '<div class="ot-wi-compact-hd"><span id="otWhatIfShort">试算未通过</span><button type="button" class="dlg-link" data-m="whatif" title="重新试算">↻</button></div><div class="otack otack-err" style="display:block;margin-top:6px">' + esc(errTxt) + "</div>";
    }
    var defs = st && typeof st === "object" ? [["初始保证金", st.init_margin], ["维持保证金", st.maint_margin], ["含贷权益", st.equity_with_loan]] : [];
    var trs = defs.map(function (pair) {
      var slot = pair[1];
      if (!slot || typeof slot !== "object") return "";
      return "<tr><td>" + esc(pair[0]) + '</td><td class="num">' + esc(slot.before || "--") + '</td><td class="num">' + esc(slot.change || "--") + '</td><td class="num">' + esc(slot.after || "--") + "</td></tr>";
    }).join("");
    var commStr = st && st.commission != null ? _fmtUsdClean(st.commission) : "";
    var tblHtml = trs ? ('<table class="ot-wi-tbl"><thead><tr><th>保证金项</th><th>前</th><th>变化</th><th>后</th></tr></thead><tbody>' + trs + "</tbody></table>") : "";
    if (trialOnly) {
      var commRow = commStr ? '<div class="ot-wi-comm">预估佣金 <b class="num">' + esc(commStr) + "</b></div>" : "";
      return (tblHtml || ('<div>' + esc((w && (w.margin || w.message)) || "拿不到") + "</div>")) + commRow + warnHtml;
    }
    var imChg = st && st.init_margin && st.init_margin.change ? String(st.init_margin.change).replace(/\s*USD\s*$/i, "") : ((w && w.margin) || "--");
    var summary = "预计初始保证金变化 <b class=\"num\">" + esc(imChg) + "</b>" + (commStr ? (" · 预估佣金 <b class=\"num\">" + esc(commStr) + "</b>") : "");
    var detHtml = tblHtml ? ("<details><summary>展开保证金明细</summary>" + tblHtml + "</details>") : "";
    return '<div class="ot-wi-compact-hd"><span id="otWhatIfShort">' + summary + '</span><button type="button" class="dlg-link" data-m="whatif" title="重新试算">↻</button></div>' + detHtml + warnHtml;
  }

  function buildModalHeroHtml(sheet, isBuy, trialOnly, envBadge, editBtnHtml) {
    if (trialOnly) {
      return {
        headerHtml: '<div class="otdh"><span>保证金与佣金试算（不发单）</span><div class="dlg-hd-r"><button type="button" class="dlg-link" data-m="whatif">重算</button>' + envBadge + "</div></div>",
        heroHtml: "",
        autoCancelHtml: "",
        okLabel: "",
        dirCls: "",
      };
    }
    var isFlat = sheet && sheet.intent === "flatten";
    var isOca = sheet && sheet.intent === "oca_tp_sl";
    var dirCls = isBuy ? "dir-buy" : "dir-sell";
    var badgeText = sheet.direction_zh || (isOca ? "止盈止损" : (isBuy ? "买入" : "卖出"));
    var sym = String(sheet.symbol || "").toUpperCase();
    var dispName = sheet.name && sheet.name !== sym ? sheet.name : "";
    var headerHtml = '<div class="otdh"><div class="dlg-hd-l">' +
      '<span class="dlg-badge ' + (isBuy ? "buy" : "sell") + '">' + esc(badgeText) + "</span>" +
      '<span class="dlg-sym">' + esc(sym) + "</span>" +
      (dispName ? '<span class="dlg-name">' + esc(dispName) + "</span>" : "") +
      '</div><div class="dlg-hd-r">' + (editBtnHtml || "") + envBadge + "</div></div>";

    var qtyStr = sheet.qty != null ? String(sheet.qty) : "--";
    var pxStr = String(sheet.price_zh || "--");
    var tifUp = String(sheet.tif || "DAY").toUpperCase();
    var tifLabel = String(sheet.tif_zh || tifUp).replace(/\s*·\s*含盘外\s*$/, "");
    var subParts = [sheet.order_type_zh || _typeZhShort(sheet.order_type) || "限价", tifLabel];
    if (String(sheet.sec_type || "STK").toUpperCase() !== "OPT" && tifUp !== "IOC") {
      subParts.push(sheet.outside_rth ? "含盘外" : "仅盘中");
    }
    var amtNum = Number(sheet.notional || 0);
    var cleanNotional = sheet.notional_zh ? _fmtUsdClean(sheet.notional_zh) : "";
    var amtStr = amtNum > 0
      ? ("$" + Math.round(amtNum).toLocaleString("en-US"))
      : ((cleanNotional && cleanNotional !== "--" && cleanNotional !== "$0.00" && cleanNotional !== "$0") ? cleanNotional : "按成交价");
    var heroHtml = '<div class="dlg-hero num">' +
      '<div class="dlg-hero-l">' +
        '<div class="dlg-hero-main">' + esc(qtyStr) + " <span>@</span> " + esc(pxStr) + "</div>" +
        '<div class="dlg-hero-sub">' + esc(subParts.join(" · ")) + "</div>" +
      "</div>" +
      '<div class="dlg-hero-r">' +
        '<div class="dlg-hero-amt">' + esc(amtStr) + "</div>" +
        '<div class="dlg-hero-sub">' + (sheet.sec_type === "OPT" ? "预估权利金" : "预估金额") + "</div>" +
      "</div>" +
    "</div>";

    var acList = Array.isArray(sheet.auto_cancel_orders) ? sheet.auto_cancel_orders : [];
    var autoCancelHtml = "";
    if (isFlat && acList.length) {
      var hasTws = acList.some(function (o) { return !!o.manual; });
      var lines = acList.map(function (o) {
        var oid = o.ib_order_id || o.perm_id || "--";
        var s = String(o.side || "").toUpperCase() === "BUY" ? "买" : "卖";
        var p = o.limit_price != null && Number(o.limit_price) > 0 ? Number(o.limit_price).toFixed(2) : "市价";
        return '<div class="ot-auto-cancel-item num">· #' + esc(String(oid)) + " " + s + " " + esc(_typeZhShort(o.order_type)) +
          " " + esc(String(o.qty || o.remaining || "")) + " @ " + esc(p) + (o.manual ? " [TWS]" : "") + "</div>";
      }).join("");
      autoCancelHtml = '<div class="ot-auto-cancel"><div class="ot-auto-cancel-hd">平仓清场：提交前将自动撤销全部 ' +
        acList.length + " 笔挂单" + (hasTws ? "（含 TWS 手动单）" : "") + "</div>" + lines + "</div>";
    }
    var okLabel = isFlat
      ? (acList.length ? "自动全撤并平仓" : "确认平仓")
      : (isOca ? "确认止盈止损" : (isBuy ? "确认买入" : "确认卖出"));
    return { headerHtml: headerHtml, heroHtml: heroHtml, autoCancelHtml: autoCancelHtml, okLabel: okLabel, dirCls: dirCls };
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

  function optionBoxHtml(state, stepFn, f2, optMidFn, optHelper) {
    if (state.secType !== "OPT") return "";
    var expOpts = state.optExpirations.length
      ? state.optExpirations.map(function (e) { return '<option value="' + esc(e.value) + '"' + (e.value === state.optExpiry ? " selected" : "") + ">" + esc(e.label) + "</option>"; }).join("")
      : (state.optExpiry ? '<option value="' + esc(state.optExpiry) + '" selected>' + esc(state.optExpiry) + "</option>" : '<option value="">' + (state.optLoading ? "加载中..." : "未选到期日") + "</option>");
    var picked = state.optStrike > 0 ? (state.symbol + " " + state.optExpiry + " " + state.optStrike + " " + (state.optRight === "C" ? "Call" : "Put")) : "请展开小链或宽屏期权链选合约";
    var mid = optMidFn();
    var pxQuick = optHelper && optHelper.pricingQuickBarHtml
      ? optHelper.pricingQuickBarHtml(state, f2)
      : (state.optStrike > 0 ? '<div class="otoptq num"><span>买一 ' + f2(state.optBid) + "</span><span>中 " + f2(mid) + "</span><span>卖一 " + f2(state.optAsk) + '</span><button type="button" class="otqbtn" data-o="pxbid">买一</button><button type="button" class="otqbtn" data-o="pxmid">Mid</button><button type="button" class="otqbtn" data-o="pxnat">对手</button></div>' : "");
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
      ? '<div class="otamb"><span>多合约冲突：</span>' + state.optChoices.map(function (c) { return '<button type="button" class="otqbtn" data-o="pickcon" data-cid="' + esc(c.con_id) + '">' + esc(c.trading_class || c.local_symbol || c.con_id) + "</button>"; }).join("") + "</div>"
      : "";
    var wideBtn = root.DeskOptions ? '<button type="button" class="otqbtn" data-o="openwidechain">宽屏期权链 ↗</button>' : "";
    var undDis = state.type === "OCA";
    var undRow = '<div class="otr otch"><label class="ock' + (undDis ? " dis" : "") + '"><input type="checkbox" data-f="undTrigOn"' + (state.undTrigOn && !undDis ? " checked" : "") + (undDis ? " disabled" : "") + '>正股触发</label><div class="otc">' + (state.undTrigOn && !undDis ? '<select data-f="undTrigOp"><option value="ge"' + (state.undTrigOp === "ge" ? " selected" : "") + '>≥</option><option value="le"' + (state.undTrigOp === "le" ? " selected" : "") + ">≤</option></select>" + stepFn("undTrigPx", f2(state.undTrigPx)) : "") + "</div></div>";
    var expCtrl = '<select data-f="optExpiry">' + expOpts + '</select><button type="button" class="otqbtn" data-o="optchain">' + (state.optChainOpen ? "收起链" : "展开小链") + "</button>";
    return '<div class="otopt"><div class="otr"><label>合约</label><div class="otc"><span class="otsel num">' + esc(picked) + "</span>" + wideBtn + '</div></div><div class="otr"><label>到期</label><div class="otc">' + expCtrl + "</div></div>" + ambHtml + pxQuick + chainTable + undRow + "</div>";
  }

  function condHtml(state, COND_KINDS, COND_OPS, f2) {
    var condDis = state.type === "OCA";
    var rows = condDis ? "" : (state.conds || []).map(function (row, i) {
      var conjSel = i > 0 ? '<select data-f="cconj" data-i="' + i + '"><option value="and"' + (row.conj !== "or" ? " selected" : "") + '>且</option><option value="or"' + (row.conj === "or" ? " selected" : "") + ">或</option></select>" : "";
      var kindSel = '<select data-f="ck" data-i="' + i + '">' + COND_KINDS.map(function (p) { return '<option value="' + p[0] + '"' + (row.k === p[0] ? " selected" : "") + ">" + p[1] + "</option>"; }).join("") + "</select>";
      var opSel = row.k === "time" ? "" : '<select data-f="cop" data-i="' + i + '">' + COND_OPS.map(function (p) { return '<option value="' + p[0] + '"' + (row.op === p[0] ? " selected" : "") + ">" + p[1] + "</option>"; }).join("") + "</select>";
      var valHtml;
      if (row.k === "time") valHtml = '<input class="otime" data-f="cv" data-i="' + i + '" type="datetime-local" value="' + esc(row.v || "") + '">';
      else {
        var shown = row.k === "vol" ? String(Math.max(0, Math.round(Number(row.v) || 0))) : f2(row.v);
        var unit = (row.k === "pct" || row.k === "margin") ? '<span class="otunit">%</span>' : "";
        valHtml = '<div class="ostep"><button type="button" data-o="cdec" data-i="' + i + '">−</button><input class="num" data-f="cv" data-i="' + i + '" value="' + esc(shown) + '" inputmode="decimal" autocomplete="off"><button type="button" data-o="cinc" data-i="' + i + '">+</button></div>' + unit;
      }
      return '<div class="otcondrow">' + conjSel + kindSel + opSel + valHtml + '<button type="button" class="otcrm" data-o="rmcond" data-i="' + i + '">删除</button></div>';
    }).join("");
    var opts = !condDis && state.conds && state.conds.length
      ? '<div class="otcondopts"><label class="ock"><input type="checkbox" data-f="condCancel"' + (state.condCancel ? " checked" : "") + '>满足撤单</label><label class="ock"><input type="checkbox" data-f="condRth"' + (state.condIgnoreRth ? " checked" : "") + ">含盘外</label></div>"
      : "";
    return '<div class="otconds">' + rows + opts + '<button type="button" class="oadd" data-o="addcond"' + (condDis ? " disabled" : "") + ">＋ 添加</button></div>";
  }

  function dispatchOpenOrderAction(state, kind, idx, reloadFn) {
    var o = (state.openOrders || [])[Number(idx)];
    if (!o || !root.OrderHub) return;
    if (kind === "ordamend" && o.draft_id && root.OrderHub.amendOrder) {
      root.OrderHub.amendOrder({ draftId: o.draft_id, symbol: o.symbol, side: o.side, qty: o.remaining || o.qty, orderType: o.order_type || "LMT", limitPrice: o.limit_price, stopPrice: o.stop_price, orderId: o.ib_order_id || "", secType: o.sec_type || "STK", expiry: o.expiry, strike: o.strike, right: o.right, conId: o.con_id, onDone: reloadFn });
    } else if (kind === "ordcancel" && root.OrderHub.cancelOrder) {
      var hasDraft = !!o.draft_id && !o.manual;
      root.OrderHub.cancelOrder({ draftId: hasDraft ? o.draft_id : "", manual: !hasDraft, permId: Number(o.perm_id || o.ib_order_id || 0), symbol: o.symbol, side: o.side, qty: o.remaining || o.qty, orderType: o.order_type || "LMT", limitPrice: o.limit_price, orderId: o.ib_order_id || o.perm_id || "", onDone: reloadFn });
    }
  }

  function runMaxQtyRequest(ctx) {
    var state = ctx.state;
    if (ctx.isDestroyed() || state.secType !== "STK" || state.intent === "flatten") return;
    var myEpoch = ctx.bumpEpoch(), sym = state.symbol, side = state.side;
    state.maxBusy = true; ctx.render();
    ctx.post("/api/order-ticket/max-qty", { symbol: sym, sec_type: "STK", side: side.toUpperCase(), order_type: state.type, limit_price: ctx.refPrice(), tif: state.tif, outside_rth: !!state.rth }).then(function (res) {
      if (ctx.isDestroyed() || myEpoch !== ctx.getEpoch() || state.symbol !== sym || state.side !== side || state.secType !== "STK" || state.type === "OCA" || state.intent === "flatten") return;
      state.maxBusy = false;
      if (!res || !res.ok || !(Number(res.max_qty) > 0)) {
        state.maxActive = false; state.maxHint = ""; ctx.render();
        var fb = (root.DeskGlossary && root.DeskGlossary.msg) ? root.DeskGlossary.msg("modal.max_qty_fallback", null, "保证金不足，无法测算最多股数") : "保证金不足，无法测算最多股数";
        ctx.toast((res && res.message) || fb, "error");
        return;
      }
      state.qty = Math.max(1, Math.round(Number(res.max_qty)));
      state.maxActive = true;
      state.maxHint = String(res.hint || res.message || ("最多可" + (side === "sell" ? "卖 " : "买 ") + state.qty));
      state.maxCache = { perShareMargin: Number(res.per_share_margin || 0), marginRatePct: Number(res.margin_rate_pct || 0), availAtFlat: Number(res.avail_at_flat || 0), flattenQty: Number(res.flatten_qty || 0), refPrice: Number(res.ref_price || ctx.refPrice()), safetyBufferPct: Number(res.safety_buffer_pct || 0.005) };
      ctx.invalidatePreview(); ctx.render();
    }).catch(function () {
      if (!ctx.isDestroyed() && myEpoch === ctx.getEpoch()) { state.maxBusy = false; ctx.render(); ctx.toast((root.DeskGlossary && root.DeskGlossary.msg) ? root.DeskGlossary.msg("modal.max_qty_failed", null, "最多股数测算失败") : "最多股数测算失败", "error"); }
    });
  }

  root.IbkrTicketV7 = {
    rthAllowedFor: rthAllowedFor,
    tifRthRowHtml: tifRthRowHtml,
    qtyPresetsHtml: qtyPresetsHtml,
    stockPricingQuickBarHtml: stockPricingQuickBarHtml,
    footerSummaryHtml: footerSummaryHtml,
    openOrdersSectionHtml: openOrdersSectionHtml,
    patchOpenOrdersDom: patchOpenOrdersDom,
    recalcMaxFromPrice: recalcMaxFromPrice,
    buildModalHeroHtml: buildModalHeroHtml,
    buildModalWhatIfHtml: buildModalWhatIfHtml,
    condHtml: condHtml,
    slLmtInlineHtml: slLmtInlineHtml,
    optionBoxHtml: optionBoxHtml,
    dispatchOpenOrderAction: dispatchOpenOrderAction,
    runMaxQtyRequest: runMaxQtyRequest,
  };
})(typeof window !== "undefined" ? window : globalThis);
