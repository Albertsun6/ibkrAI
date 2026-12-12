/* v7 股票交易票据精简视图、分离式有效期/盘外、内嵌挂单与高醒目弹窗辅助模块（window.IbkrTicketV7）。 */
(function (root) {
  "use strict";

  function esc(v) {
    if (root.DeskCore && root.DeskCore.esc) return root.DeskCore.esc(v);
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  var AMENDABLE_ORDER_TYPES = ["LMT", "STP LMT", "STP", "LIT", "MIT", "LOC"];
  var PMA_ORDER_TYPES = ["LMT", "STP LMT", "LIT", "LOC", "TRAIL LIMIT"];

  function rthAllowedFor(state, isOca) {
    if (!state || state.secType !== "STK") return false;
    if (state.algoStrategy === "Adaptive") return false;
    if (state.tif === "IOC" || state.tif === "OPG") return false;
    return isOca || state.type === "LMT" || state.type === "STP LMT";
  }

  function adaptiveAllowedFor(state, isOca, isBracket) {
    if (!state || isOca || isBracket || state.intent === "flatten") return false;
    if (state.tif === "IOC" || state.tif === "OPG") return false;
    if (state.conds && state.conds.length) return false;
    return state.secType === "STK" || state.secType === "OPT";
  }

  function canAttachBracket(state) {
    if (!state || state.intent !== "open" || state.type !== "LMT") return false;
    if (state.algoStrategy === "Adaptive" || state.tif === "IOC" || state.tif === "OPG") return false;
    if (state.side !== "buy" && state.side !== "sell") return false;
    if (state.side === "sell" && state.position && Number(state.position.qty || 0) > 0) return false;
    return state.secType === "STK" || state.secType === "OPT";
  }

  function pmaAllowedFor(state, isOca) {
    if (!state || state.algoStrategy === "Adaptive") return false;
    return isOca || PMA_ORDER_TYPES.indexOf(String(state.type || "").toUpperCase()) >= 0;
  }

  function typeOptionsHtml(state, optAllowed, isFlat, isOca, isBracket) {
    var adapOk = adaptiveAllowedFor(state, isOca, isBracket);
    var isAdap = state.algoStrategy === "Adaptive" && state.type === "LMT";
    var out = [];
    (state.types || []).forEach(function (t) {
      var ok = t.enabled && (state.secType !== "OPT" || !!optAllowed[t.code]) && !(isFlat && t.code === "OCA");
      var sel = t.code === state.type && !isAdap;
      out.push('<option value="' + esc(t.code) + '"' + (sel ? " selected" : "") + (ok ? "" : " disabled") + ">" + esc(t.label) + "</option>");
      if (t.code === "LMT") {
        out.push('<option value="ADAPTIVE_LMT"' + (isAdap ? " selected" : "") + (adapOk ? "" : " disabled") + ">自适应限价</option>");
      }
    });
    return out.join("");
  }

  function adaptivePriorityRowHtml(state, rowFn) {
    if (!state || state.algoStrategy !== "Adaptive") return "";
    var cur = String(state.adaptivePriority || "Normal");
    var btns = [["Patient", "耐心"], ["Normal", "正常"], ["Urgent", "紧急"]].map(function (p) {
      return '<button type="button" data-o="aprio" data-v="' + p[0] + '" class="' + (cur === p[0] ? "on" : "") + '">' + p[1] + "</button>";
    }).join("");
    return rowFn("紧迫度", '<div class="oseg ot-prio-seg">' + btns + "</div>");
  }

  function pmaRowHtml(state, rowFn, isOca) {
    var ok = pmaAllowedFor(state, isOca);
    var isAdap = !!(state && state.algoStrategy === "Adaptive");
    if (!ok && !isAdap) return "";
    var on = ok && state.pma !== false;
    var tip = isAdap ? "自适应算法由 IBKR 智能路由控价，与价格管理算法互斥" : "IBKR 价格管理算法：防乌龙指及盘外/远端限价拒单";
    return rowFn("", '<label class="ock pma-chk' + (on ? " on" : "") + (ok ? "" : " dis") + '" title="' + esc(tip) + '"><input type="checkbox" data-f="pma"' + (on ? " checked" : "") + (ok ? "" : " disabled") + ">价格管理算法</label>");
  }

  function tifRthRowHtml(state, rowFn, isOca, isBracket) {
    var hasConds = !!(state.conds && state.conds.length);
    var trigBlocked = ["STP", "STP LMT", "LIT", "MIT", "TRAIL", "TRAIL LIMIT", "MOC", "LOC"].indexOf(state.type) >= 0;
    var iocAllowed = !isOca && !isBracket && !hasConds && !trigBlocked && state.intent !== "flatten" && state.algoStrategy !== "Adaptive";
    var opgAllowed = state.secType === "STK" && (state.type === "LMT" || state.type === "MKT") && !isOca && !isBracket && !hasConds && state.intent !== "flatten" && state.algoStrategy !== "Adaptive";
    var isCloseOnly = state.type === "MOC" || state.type === "LOC";
    var cur = String(state.tif || "DAY").toUpperCase();
    var opt = function (v, lbl, dis) {
      return '<option value="' + v + '"' + (cur === v ? " selected" : "") + (dis ? " disabled" : "") + ">" + lbl + "</option>";
    };
    var sel = '<select data-f="tif">' +
      opt("DAY", "当日", false) +
      opt("GTC", "撤前有效", isCloseOnly) +
      opt("GTD", "指定日期", isCloseOnly) +
      opt("IOC", "即成剩撤", !iocAllowed || isCloseOnly) +
      opt("OPG", "开盘竞价", !opgAllowed || isCloseOnly) +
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

  var _foldedGroups = {};
  function toggleOrderGroupFold(groupKey) {
    if (!groupKey) return false;
    _foldedGroups[groupKey] = !_foldedGroups[groupKey];
    return !!_foldedGroups[groupKey];
  }

  function ordKeyOf(o, idx) {
    if (!o) return "i_" + idx;
    if (Number(o.perm_id || 0) > 0) return "p_" + Number(o.perm_id);
    if (Number(o.ib_order_id || 0) > 0) return "o_" + (o.client_id != null ? String(o.client_id) : "") + "_" + Number(o.ib_order_id);
    if (o.draft_id) return "d_" + o.draft_id + "_" + (o.leg_role || idx);
    return "i_" + idx;
  }

  function _optTagShort(o) {
    var exp = String(o.expiry || "").replace(/-/g, "");
    var md = exp.length === 8 ? (exp.slice(4, 6) + "/" + exp.slice(6, 8)) : exp;
    var st = o.strike != null && Number(o.strike) > 0 ? String(Number(o.strike)) : "";
    var rt = String(o.right || "").toUpperCase().slice(0, 1);
    var txt = [md, st + rt].filter(Boolean).join(" ");
    return txt ? (txt + " · ") : "";
  }

  function _roleBadgeHtml(role, isOca) {
    if (role === "parent") return '<span class="ot-ord-role role-parent">主单</span>';
    if (role === "take_profit") return '<span class="ot-ord-role role-tp">' + (isOca ? "OCA·止盈" : "止盈") + "</span>";
    if (role === "stop_loss") return '<span class="ot-ord-role role-sl">' + (isOca ? "OCA·止损" : "止损") + "</span>";
    if (role === "child") return '<span class="ot-ord-role">' + (isOca ? "OCA" : "子单") + "</span>";
    return "";
  }

  function openOrdersSectionHtml(state, f2) {
    var list = Array.isArray(state && state.openOrders) ? state.openOrders : [];
    if (!list.length) return "";
    function renderRow(o, idx, opts) {
      opts = opts || {};
      var isBuy = String(o.side || "").toUpperCase() === "BUY";
      var qty = Number(o.remaining || o.qty || 0);
      var hasLmt = o.limit_price != null && Number(o.limit_price) > 0;
      var hasStp = o.stop_price != null && Number(o.stop_price) > 0;
      var px = hasLmt && hasStp ? ("触发 " + f2(o.stop_price) + " / " + f2(o.limit_price)) : (hasLmt ? f2(o.limit_price) : (hasStp ? f2(o.stop_price) : "市价"));
      var isManual = !!o.manual;
      var allow = o.allowed_actions || {};
      var hasDraft = !!o.draft_id && !isManual;
      var otypeUp = String(o.order_type || "LMT").toUpperCase();
      var priceAmendable = AMENDABLE_ORDER_TYPES.indexOf(otypeUp) >= 0;
      var isTwsZero = isManual && o.client_id != null && o.client_id !== "" && Number(o.client_id) === 0 && Number(o.perm_id || 0) > 0;
      var canCancel = isManual ? isTwsZero : (allow.can_cancel !== false && (hasDraft || Number(o.perm_id || 0) > 0 || Number(o.ib_order_id || 0) > 0));
      var canAmend = isManual ? (isTwsZero && priceAmendable) : (allow.can_amend !== false && priceAmendable && hasDraft);
      var useManualRoute = !hasDraft || isManual;
      var key = ordKeyOf(o, idx);
      var twsTag = isManual ? '<span class="ot-ord-tws" title="外部 TWS/App 手动单（支持 clientId=0 受控改价与代撤）">TWS</span>' : "";
      var foldBtn = opts.foldKey
        ? '<button type="button" class="ot-ord-fold" data-o="ordfold" data-fold-key="' + esc(opts.foldKey) + '" title="' + (opts.folded ? "展开关联子单" : "收起关联子单") + '">' + (opts.folded ? "▸" : "▾") + " " + opts.childCount + "子单</button>"
        : "";
      var amendBtn = canAmend
        ? '<button type="button" class="ot-ord-btn" data-o="ordamend" data-ord-key="' + esc(key) + '" data-idx="' + idx + '" data-manual="' + (useManualRoute ? "1" : "0") + '">改</button>'
        : "";
      var cancelBtn = canCancel
        ? '<button type="button" class="ot-ord-btn del" data-o="ordcancel" data-ord-key="' + esc(key) + '" data-idx="' + idx + '" data-manual="' + (useManualRoute ? "1" : "0") + '">撤</button>'
        : "";
      var rawTif = String(o.tif || "DAY").trim().toUpperCase();
      var tifDisp = (root.DeskGlossary && typeof root.DeskGlossary.tif === "function") ? root.DeskGlossary.tif(rawTif) : rawTif;
      var metaBits = [tifDisp];
      if (o.outside_rth) metaBits.push("盘外");
      metaBits.push(_statusZhShort(o.status));
      var contractPrefix = (state && state.showContractTag && String(o.sec_type || "STK").toUpperCase() === "OPT") ? _optTagShort(o) : "";
      var roleTag = _roleBadgeHtml(opts.role, opts.isOca);
      var sideLead = opts.isChild ? ('<span class="ot-ord-cside ' + (isBuy ? "buy" : "sell") + '">' + (isBuy ? "买" : "卖") + "</span> ") : "";
      var sidePill = opts.isChild ? "" : ('<span class="ot-ord-side ' + (isBuy ? "buy" : "sell") + '">' + (isBuy ? "买" : "卖") + "</span>");
      return '<div class="ot-ord-row' + (opts.rowCls ? " " + opts.rowCls : "") + '" data-ord-key="' + esc(key) + '">' +
        '<div class="ot-ord-l">' + sidePill + roleTag +
          '<div class="ot-ord-main num">' +
            '<div class="ot-ord-info">' + sideLead + esc(contractPrefix) + "<b>" + esc(String(qty)) + "</b> @ <b>" + esc(px) + "</b> · " + esc(_typeZhShort(o.order_type)) + "</div>" +
            '<div class="ot-ord-meta">' + esc(metaBits.join(" · ")) + "</div>" +
          "</div>" + twsTag +
        "</div>" +
        '<div class="ot-ord-acts">' + foldBtn + amendBtn + cancelBtn + "</div>" +
      "</div>";
    }
    var groups = (root.IbkrOptionTicket && typeof root.IbkrOptionTicket.groupOpenOrders === "function")
      ? root.IbkrOptionTicket.groupOpenOrders(list)
      : list.map(function (o, i) { return { kind: "single", entry: { order: o, idx: i } }; });
    var html = groups.map(function (g) {
      if (g.kind === "bracket") {
        var folded = !!_foldedGroups[g.groupKey];
        var pHtml = renderRow(g.parent.order, g.parent.idx, { rowCls: "is-parent", role: "parent", foldKey: g.groupKey, folded: folded, childCount: g.children.length });
        var cHtml = g.children.map(function (c) { return renderRow(c.order, c.idx, { rowCls: "is-child", role: c.role, isChild: true }); }).join("");
        return '<div class="ot-ord-grp is-bracket" data-ord-grp="' + esc(g.groupKey) + '">' + pHtml + '<div class="ot-ord-children"' + (folded ? " hidden" : "") + ">" + cHtml + "</div></div>";
      }
      if (g.kind === "oca") {
        var ocaRows = g.legs.map(function (c) { return renderRow(c.order, c.idx, { rowCls: "is-oca-leg", role: c.role, isOca: true, isChild: true }); }).join("");
        return '<div class="ot-ord-grp is-oca" data-ord-grp="' + esc(g.groupKey) + '">' + ocaRows + "</div>";
      }
      return renderRow(g.entry.order, g.entry.idx, {});
    }).join("");
    return '<div class="ot-ord-sec"><div class="ot-ord-list">' + html + "</div></div>";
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

  function _closeBtnHtml(attrName, val) {
    return '<button type="button" class="dlg-close" ' + attrName + '="' + (val || "no") + '" aria-label="关闭" title="关闭">×</button>';
  }

  function buildModalWhatIfHtml(w, trialOnly) {
    var st = w && w.margin_states;
    var warns = (w && Array.isArray(w.warnings) ? w.warnings : []).filter(Boolean);
    var warnHtml = warns.length ? '<div class="otack" style="display:block;margin-top:6px">' + esc(warns.join("；")) + "</div>" : "";
    if (!w || (!w.ok && !st)) {
      var errTxt = (w && w.warnings && w.warnings.length) ? w.warnings.join("；") : ((w && (w.message || w.margin)) || "试算未获通过");
      return '<div class="ot-wi-compact-hd"><span id="otWhatIfShort">试算未通过</span><button type="button" class="ot-ghost-btn" data-m="whatif" title="重新试算">↻</button></div><div class="otack otack-err" style="display:block;margin-top:6px">' + esc(errTxt) + "</div>";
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
    var summary = "保证金变化 <b class=\"num\">" + esc(imChg) + "</b>" + (commStr ? (" · 佣金 <b class=\"num\">" + esc(commStr) + "</b>") : "");
    var detHtml = tblHtml ? ('<details class="ot-wi-det"><summary>明细</summary>' + tblHtml + "</details>") : "";
    return '<div class="ot-wi-compact-hd"><span id="otWhatIfShort">' + summary + '</span><span class="ot-wi-acts"><button type="button" class="ot-ghost-btn" data-m="whatif" title="重新试算">↻</button></span></div>' + detHtml + warnHtml;
  }

  function buildModalHeroHtml(sheet, isBuy, trialOnly, envBadge) {
    if (trialOnly) {
      return {
        headerHtml: '<div class="otdh"><span>保证金与佣金试算（不发单）</span><div class="dlg-hd-r"><button type="button" class="dlg-link" data-m="whatif">重算</button>' + envBadge + _closeBtnHtml("data-m", "no") + "</div></div>",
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
      '</div><div class="dlg-hd-r">' + envBadge + _closeBtnHtml("data-m", "no") + "</div></div>";

    var qtyStr = sheet.qty != null ? String(sheet.qty) : "--";
    var pxStr = String(sheet.price_zh || "--");
    var tifUp = String(sheet.tif || "DAY").toUpperCase();
    var tifLabel = String(sheet.tif_zh || tifUp).replace(/\s*·\s*含盘外\s*$/, "");
    var subParts = [sheet.order_type_zh || _typeZhShort(sheet.order_type) || "限价", tifLabel];
    if (String(sheet.sec_type || "STK").toUpperCase() !== "OPT" && tifUp !== "IOC") {
      subParts.push(sheet.outside_rth ? "含盘外" : "仅盘中");
    } else if (sheet.outside_rth) {
      subParts.push("含盘外");
    }
    var hasPmaOn = Array.isArray(sheet.rows) && sheet.rows.some(function (r) { return r && r[0] === "价格管理" && r[1] === "开启"; });
    if (hasPmaOn) subParts.push("价格管理");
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

  function dispatchOpenOrderAction(state, kind, idxOrKey, reloadFn) {
    var list = Array.isArray(state && state.openOrders) ? state.openOrders : [];
    var o = null;
    if (idxOrKey != null && idxOrKey !== "") {
      var wantKey = String(idxOrKey);
      for (var i = 0; i < list.length; i++) {
        if (ordKeyOf(list[i], i) === wantKey) { o = list[i]; break; }
      }
      if (!o && !isNaN(Number(idxOrKey))) o = list[Number(idxOrKey)] || null;
    }
    if (!o || !root.OrderHub) return;
    var hasDraft = !!o.draft_id && !o.manual;
    if (kind === "ordamend" && root.OrderHub.amendOrder) {
      root.OrderHub.amendOrder({
        draftId: hasDraft ? o.draft_id : "",
        manual: !hasDraft,
        permId: Number(o.perm_id || o.ib_order_id || 0),
        symbol: o.symbol, side: o.side,
        qty: o.qty || o.remaining, totalQty: Number(o.qty || o.remaining || 0),
        filled: Number(o.filled || 0), remaining: Number(o.remaining || o.qty || 0),
        tif: o.tif || "", outsideRth: !!o.outside_rth, canAmendQty: o.can_amend_qty !== false,
        amendQtyBlockReason: o.amend_qty_block_reason || "",
        ocaGroup: o.oca_group || "", parentId: Number(o.parent_id || 0),
        legRole: o.leg_role || "", childOrderIds: o.child_order_ids || [],
        orderType: o.order_type || "LMT", limitPrice: o.limit_price, stopPrice: o.stop_price,
        orderId: o.ib_order_id || "", secType: o.sec_type || "STK",
        expiry: o.expiry, strike: o.strike, right: o.right, conId: o.con_id, onDone: reloadFn,
      });
    } else if (kind === "ordcancel" && root.OrderHub.cancelOrder) {
      root.OrderHub.cancelOrder({
        draftId: hasDraft ? o.draft_id : "",
        manual: !hasDraft,
        permId: Number(o.perm_id || o.ib_order_id || 0),
        symbol: o.symbol, side: o.side, qty: o.remaining || o.qty,
        orderType: o.order_type || "LMT", limitPrice: o.limit_price,
        orderId: o.ib_order_id || o.perm_id || "",
        children: (Number(o.parent_id || 0) === 0 && Array.isArray(o.child_order_ids) && o.child_order_ids.length) ? o.child_order_ids : [],
        onDone: reloadFn,
      });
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

  function buildAmendModalHtml(options, helpers) {
    var o = options || {};
    var isBuy = String(o.side || "").toUpperCase() === "BUY";
    var isManual = !!(o.manual || !o.draftId);
    var otype = String(o.orderType || "LMT").toUpperCase();
    var needLmt = otype !== "STP" && otype !== "MIT";
    var showStop = (o.stopPrice != null && o.stopPrice !== "") || otype === "STP LMT" || otype === "LIT" || otype === "STP" || otype === "MIT";
    var isOpt = String(o.secType || "STK").toUpperCase() === "OPT", isBlocked = o.canAmend === false;
    var filled = Math.max(0, Number(o.filled || 0)), totalQty = Number(o.totalQty || o.qty || 0);
    var isLinked = o.canAmendQty === false || !!(o.ocaGroup || Number(o.parentId || 0) > 0 || (o.legRole && o.legRole !== "parent") || (Array.isArray(o.childOrderIds) && o.childOrderIds.length));
    var qtyDis = (isBlocked || isLinked) ? " disabled" : "";
    var srcTag = isManual ? ('<span class="ot-ord-src">TWS #' + esc(String(o.permId || "")) + "</span>") : (Number(o.orderId || 0) > 0 ? ('<span class="ot-ord-src">#' + esc(String(o.orderId)) + "</span>") : "");
    var symText = String(o.symbol || "--") + (isOpt ? " " + [o.expiry, o.strike, o.right].filter(Boolean).join(" ") : "");
    var rawAmendTif = o.tif ? String(o.tif).trim().toUpperCase() : "";
    var amendTifZh = rawAmendTif ? ((root.DeskGlossary && typeof root.DeskGlossary.tif === "function") ? root.DeskGlossary.tif(rawAmendTif) : rawAmendTif) : "";
    var legRoleZh = o.legRole ? ({ parent: "主单", take_profit: "止盈", stop_loss: "止损", child: "子单" }[String(o.legRole)] || String(o.legRole)) : "";
    var metaLine = helpers.typeZh(otype) + (amendTifZh ? " · " + esc(amendTifZh) : "") + ((o.outsideRth || o.outside_rth) ? " · 盘外" : "") + (legRoleZh ? " · " + esc(legRoleZh) : "");
    var origPx = o.limitPrice != null && o.limitPrice !== "" && isFinite(Number(o.limitPrice)) ? Number(o.limitPrice).toFixed(2) : "--";
    var initLmt = o.nextLimitPrice != null && o.nextLimitPrice !== "" ? o.nextLimitPrice : o.limitPrice;
    var initStop = o.nextStopPrice != null && o.nextStopPrice !== "" ? o.nextStopPrice : o.stopPrice;
    var qtyBadge = isLinked
      ? '<span class="ot-lock-pill" data-tip="' + esc(o.amendQtyBlockReason || "括号/OCA 关联单仅支持改价，防保护敞口错配") + '">关联单锁定</span>'
      : (filled > 0 ? '<span class="ot-lock-pill" data-tip="新总数量须严格大于已成交数量">已成 ' + esc(String(filled)) + "</span>" : "");
    var qStep = isOpt ? 1 : 10;
    return '<div class="otdlg ' + (isBuy ? "dir-buy" : "dir-sell") + '" role="dialog" aria-modal="true">' +
      '<div class="otdh"><div class="dlg-hd-l"><span class="dlg-badge ' + (isBuy ? "buy" : "sell") + '">' + esc(helpers.sideZh(o.side)) + '</span><span class="dlg-sym">' + esc(symText) + '</span><span class="dlg-name">修改委托</span>' + srcTag + '</div><div class="dlg-hd-r">' + _closeBtnHtml("data-ma", "no") + "</div></div>" +
      '<div class="otdb">' +
        '<div class="ot-amend-hero">' +
          '<div class="ot-amend-hero-l"><span class="ot-amend-meta">' + metaLine + "</span></div>" +
          '<div class="ot-amend-hero-r num"><span class="k">原</span><b>' + esc(String(totalQty || "--")) + " @ " + esc(origPx) + "</b></div>" +
        "</div>" +
        '<div class="ot-amend-box">' +
          '<div class="ot-amend-row"><div class="ot-amend-lbl"><label for="omAmendQty">委托数量</label>' + qtyBadge + '</div>' +
            '<div class="ostep ot-amend-step"><button type="button" data-amend-step="qty" data-delta="-' + qStep + '"' + qtyDis + '>−</button><input id="omAmendQty" class="num" type="number" step="1" min="' + (filled + 1) + '" value="' + esc(totalQty > 0 ? String(Math.round(totalQty)) : "") + '"' + qtyDis + '><button type="button" data-amend-step="qty" data-delta="' + qStep + '"' + qtyDis + ">+</button></div></div>" +
          (needLmt
            ? '<div class="ot-amend-row"><div class="ot-amend-lbl"><label for="omAmendLmt">委托限价</label></div>' +
                '<div class="ostep ot-amend-step"><button type="button" data-amend-step="lmt" data-delta="-0.05">−</button><input id="omAmendLmt" class="num" type="number" step="0.01" min="0.01" value="' + esc(initLmt != null ? initLmt : "") + '"><button type="button" data-amend-step="lmt" data-delta="0.05">+</button></div></div>'
            : "") +
          (showStop
            ? '<div class="ot-amend-row"><div class="ot-amend-lbl"><label for="omAmendStop">触发价</label></div>' +
                '<div class="ostep ot-amend-step"><button type="button" data-amend-step="stop" data-delta="-0.05">−</button><input id="omAmendStop" class="num" type="number" step="0.01" min="0.01" value="' + esc(initStop != null ? initStop : "") + '"><button type="button" data-amend-step="stop" data-delta="0.05">+</button></div></div>'
            : "") +
          '<div id="omAmendOptQ" class="ot-opt-q" hidden></div>' +
        "</div>" +
        (isBlocked ? '<div class="otack otack-err" style="display:block">' + esc(o.blockReason || "当前订单不可改单") + "</div>" : "") +
        '<div id="omAmendErr" class="otack otack-err" style="display:none"></div>' +
      "</div>" +
      '<div class="otdf">' +
        '<button type="button" class="otcancel" data-ma="no">取消</button>' +
        '<button type="button" class="otok ' + (isBuy ? "tbuy" : "tsell") + '" data-ma="ok"' + (isBlocked ? " disabled" : "") + ">确认修改</button>" +
      "</div>" +
    "</div>";
  }

  root.IbkrTicketV7 = {
    rthAllowedFor: rthAllowedFor,
    adaptiveAllowedFor: adaptiveAllowedFor,
    canAttachBracket: canAttachBracket,
    pmaAllowedFor: pmaAllowedFor,
    typeOptionsHtml: typeOptionsHtml,
    adaptivePriorityRowHtml: adaptivePriorityRowHtml,
    pmaRowHtml: pmaRowHtml,
    ordKeyOf: ordKeyOf,
    toggleOrderGroupFold: toggleOrderGroupFold,
    tifRthRowHtml: tifRthRowHtml,
    qtyPresetsHtml: qtyPresetsHtml,
    stockPricingQuickBarHtml: stockPricingQuickBarHtml,
    footerSummaryHtml: footerSummaryHtml,
    openOrdersSectionHtml: openOrdersSectionHtml,
    patchOpenOrdersDom: patchOpenOrdersDom,
    recalcMaxFromPrice: recalcMaxFromPrice,
    buildModalHeroHtml: buildModalHeroHtml,
    buildModalWhatIfHtml: buildModalWhatIfHtml,
    buildAmendModalHtml: buildAmendModalHtml,
    condHtml: condHtml,
    dispatchOpenOrderAction: dispatchOpenOrderAction,
    runMaxQtyRequest: runMaxQtyRequest,
  };
})(typeof window !== "undefined" ? window : globalThis);
