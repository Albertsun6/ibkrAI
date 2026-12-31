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

  function earlyAllowedFor(state, isOca) {
    if (!state || state.secType !== "STK") return false;
    if (String(state.symbol || "").toUpperCase() === "VWRA") return false;
    if (state.algoStrategy === "Adaptive" || isOca) return false;
    if (state.type !== "LMT") return false;
    return state.tif !== "IOC" && state.tif !== "OPG";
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
    var rthOk = rthAllowedFor(state, isOca), earlyOk = earlyAllowedFor(state, isOca);
    var sess = !rthOk || !state.rth ? "rth" : earlyOk && state.tif === "DAY" && state.early ? "24_7" : "extended";
    var one = function (v, lbl, ok) {
      return '<option value="' + v + '"' + (sess === v ? " selected" : "") + (ok ? "" : " disabled") + ">" + lbl + "</option>";
    };
    // 和盈透新版下单框一样分两栏：先选时段，再选有效期。盈透接口的 24/7 只收当日单（10052），两栏互相带着改
    return rowFn("时段", '<select data-f="sess"' + (rthOk ? "" : " disabled") + ">" + one("rth", "盘中", true) + one("extended", "盘外 23/5", rthOk) + one("24_7", "24/7", earlyOk) + "</select>") +
      rowFn("有效期", sel);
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
    return { Submitted: "已报", PreSubmitted: "预提交", PendingSubmit: "待提交", ApiPending: "待提交", PendingCancel: "待撤", Partial: "部分成交", Inactive: "未生效", Cancelled: "已撤", Canceled: "已撤", ApiCancelled: "已撤", Filled: "已成" }[String(st || "")] || String(st || "已报");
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
    if (role === "close") return '<span class="ot-ord-role">到点平仓</span>';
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
      var twsTag = isManual ? '<span class="ot-ord-tws" title="外部 TWS/App 手动单（支持 clientId=0 受控改价与代撤）">' + (o.source_zh === "自动交易" ? "自动交易" : "TWS") + "</span>" : "";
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
      if (o.include_early) metaBits.push("24/7");
      else if (o.outside_rth) metaBits.push("盘外");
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
    if (el.closest && el.closest('[data-docked="1"]')) return;  // 停在右栏时挂单在「总览」里，这里不放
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

  function buildModalWhatIfHtml(w, trialOnly) {
    return root.OrderModalViews && root.OrderModalViews.buildModalWhatIfHtml
      ? root.OrderModalViews.buildModalWhatIfHtml(w, trialOnly)
      : null;
  }

  function buildModalHeroHtml(sheet, isBuy, trialOnly, envBadge) {
    return root.OrderModalViews && root.OrderModalViews.buildModalHeroHtml
      ? root.OrderModalViews.buildModalHeroHtml(sheet, isBuy, trialOnly, envBadge)
      : null;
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
        tif: o.tif || "", outsideRth: !!o.outside_rth, includeEarly: !!o.include_early, canAmendQty: o.can_amend_qty !== false,
        amendQtyBlockReason: o.amend_qty_block_reason || "",
        ocaGroup: o.oca_group || "", parentId: Number(o.parent_id || 0),
        legRole: o.leg_role || "", childOrderIds: o.child_order_ids || [],
        orderType: o.order_type || "LMT", limitPrice: o.limit_price, stopPrice: o.stop_price,
        orderId: o.ib_order_id || "", clientId: o.client_id != null ? Number(o.client_id) : null, secType: o.sec_type || "STK",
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
        secType: o.sec_type || "STK", expiry: o.expiry, strike: o.strike, right: o.right,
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
    ctx.post("/api/order-ticket/max-qty", { symbol: sym, sec_type: "STK", side: side.toUpperCase(), order_type: state.type, limit_price: ctx.refPrice(), stop_price: Number(state.stp) || null, tif: state.tif, outside_rth: !!state.rth, include_early: !!(state.rth && state.early) }).then(function (res) {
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
    return root.OrderModalViews && root.OrderModalViews.buildAmendModalHtml
      ? root.OrderModalViews.buildAmendModalHtml(options, helpers)
      : null;
  }

  function applyOrderMutationToList(list, ev) {
    if (root.DeskOrdersHelper && root.DeskOrdersHelper.applyOptimisticMutationToOrders) return root.DeskOrdersHelper.applyOptimisticMutationToOrders(list, ev);
    if (!Array.isArray(list) || !list.length || !ev) return { list: list || [], changed: false };
    var op = String(ev.op || "");
    if (op === "global_cancel") return { list: [], changed: true };
    var pDraft = String(ev.draftId || ev.draft_id || ""), pOid = Number(ev.orderId || ev.order_id || ev.ib_order_id || 0), pPerm = Number(ev.permId || ev.perm_id || 0), hasCid = ev.clientId != null && ev.clientId !== "";
    var matchEv = function (o) {
      if (!o) return false;
      if (pPerm > 0 && Number(o.perm_id || 0) > 0 && Number(o.perm_id || 0) === pPerm) return true;
      if (pDraft && String(o.draft_id || "") === pDraft && (!pOid || Number(o.ib_order_id || 0) === pOid)) return true;
      return !pDraft && pOid !== 0 && Number(o.ib_order_id || 0) === pOid && (hasCid && o.client_id != null ? Number(o.client_id) === Number(ev.clientId) : Boolean(o.manual) === Boolean(ev.manual));
    };
    if (op === "cancel_pending") { var cp = false; return { list: list.map(function (o) { if (!matchEv(o)) return o; cp = true; return Object.assign({}, o, { status: "PendingCancel" }); }), changed: cp }; }
    if (op === "cancel") { var nc = list.filter(function (o) { return o && !matchEv(o); }); return { list: nc, changed: nc.length !== list.length }; }
    if (op !== "amend") return { list: list, changed: false };
    var ch = false;
    return { list: list.map(function (o) {
      if (!matchEv(o)) return o; ch = true; var nxt = Object.assign({}, o);
      if (ev.limitPrice != null && isFinite(Number(ev.limitPrice)) && Number(ev.limitPrice) > 0) nxt.limit_price = Number(ev.limitPrice);
      if (ev.stopPrice != null && isFinite(Number(ev.stopPrice)) && Number(ev.stopPrice) > 0) nxt.stop_price = Number(ev.stopPrice);
      if (ev.qty != null && isFinite(Number(ev.qty)) && Number(ev.qty) > 0) { nxt.qty = Number(ev.qty); nxt.remaining = Math.max(0, Number(ev.qty) - Math.max(0, Number(o.filled || 0))); }
      return nxt;
    }), changed: ch };
  }

  root.IbkrTicketV7 = {
    rthAllowedFor: rthAllowedFor,
    earlyAllowedFor: earlyAllowedFor,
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
    applyOrderMutationToList: applyOrderMutationToList,
    runMaxQtyRequest: runMaxQtyRequest,
  };
})(typeof window !== "undefined" ? window : globalThis);
