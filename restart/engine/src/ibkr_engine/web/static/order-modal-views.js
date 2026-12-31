/* 订单核对弹窗视图拼装与非预览类确认弹窗（window.OrderModalViews，从 order-ticket-v7.js 与 order-modal.js 拆出）。
   严禁绕过人工确认自动提交。 */
(function (root) {
  "use strict";

  function esc(v) {
    if (root.DeskCore && root.DeskCore.esc) return root.DeskCore.esc(v);
    return String(v == null ? "" : v)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function _typeZhShort(code) {
    var m = { LMT: "限价", MKT: "市价", STP: "止损", "STP LMT": "止损限价", LIT: "触及限价", MIT: "触及市价", TRAIL: "追踪止损", "TRAIL LIMIT": "追踪限价", MOC: "收盘市价", LOC: "收盘限价", OCA: "止盈止损" };
    return m[String(code || "").toUpperCase()] || String(code || "限价");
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

  // 弹框里写是哪张合约。期权要写全到期日、行权价和看涨看跌，光写代码分不清。
  function _contractText(symbol, secType, expiry, strike, right) {
    var sym = String(symbol || "--").toUpperCase();
    if (String(secType || "").toUpperCase() !== "OPT") return sym;
    var exp = String(expiry || "").replace(/^(\d{4})(\d{2})(\d{2})$/, "$1-$2-$3");
    var r = String(right || "").toUpperCase().charAt(0);
    return [sym, exp, Number(strike) > 0 ? String(Number(strike)) : "", r === "C" ? "Call" : (r === "P" ? "Put" : "")].filter(Boolean).join(" ");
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
    var isOpt = String(sheet.sec_type || "").toUpperCase() === "OPT";
    var dispName = !isOpt && sheet.name && sheet.name !== sym ? sheet.name : "";
    var headerHtml = '<div class="otdh"><div class="dlg-hd-l">' +
      '<span class="dlg-badge ' + (isBuy ? "buy" : "sell") + '">' + esc(badgeText) + "</span>" +
      '<span class="dlg-sym">' + esc(_contractText(sym, sheet.sec_type, sheet.expiry, sheet.strike, sheet.right)) + "</span>" +
      (dispName ? '<span class="dlg-name">' + esc(dispName) + "</span>" : "") +
      '</div><div class="dlg-hd-r">' + envBadge + _closeBtnHtml("data-m", "no") + "</div></div>";

    var qtyStr = sheet.qty != null ? String(sheet.qty) : "--";
    var pxStr = String(sheet.price_zh || "--");
    var tifUp = String(sheet.tif || "DAY").toUpperCase();
    var tifLabel = String(sheet.tif_zh || tifUp).replace(/\s*·\s*(?:含盘外|24\/7\s*含周末)\s*$/, "");
    var subParts = [sheet.order_type_zh || _typeZhShort(sheet.order_type) || "限价", tifLabel];
    if (String(sheet.sec_type || "STK").toUpperCase() !== "OPT" && tifUp !== "IOC") {
      subParts.push(sheet.outside_rth ? (sheet.include_early ? "24/7 含周末" : "含盘外") : "仅盘中");
    } else if (sheet.outside_rth) {
      subParts.push(sheet.include_early ? "24/7 含周末" : "含盘外");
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

  function buildAmendModalHtml(options, helpers) {
    var o = options || {};
    var isBuy = String(o.side || "").toUpperCase() === "BUY";
    var isManual = !!(o.manual || !o.draftId);
    var otype = String(o.orderType || "LMT").toUpperCase();
    var needLmt = otype !== "STP" && otype !== "MIT";
    var showStop = (o.stopPrice != null && o.stopPrice !== "") || otype === "STP LMT" || otype === "LIT" || otype === "STP" || otype === "MIT";
    var isOpt = String(o.secType || "STK").toUpperCase() === "OPT", isBlocked = o.canAmend === false;
    var filled = Math.max(0, Number(o.filled || 0)), totalQty = Number(o.totalQty || o.qty || 0);
    var qtyLocked = o.canAmendQty === false;
    var qtyDis = (isBlocked || qtyLocked) ? " disabled" : "";
    var srcTag = isManual ? ('<span class="ot-ord-src">TWS #' + esc(String(o.permId || "")) + "</span>") : (Number(o.orderId || 0) > 0 ? ('<span class="ot-ord-src">#' + esc(String(o.orderId)) + "</span>") : "");
    var symText = _contractText(o.symbol, o.secType, o.expiry, o.strike, o.right);
    var rawAmendTif = o.tif ? String(o.tif).trim().toUpperCase() : "";
    var amendTifZh = rawAmendTif ? ((root.DeskGlossary && typeof root.DeskGlossary.tif === "function") ? root.DeskGlossary.tif(rawAmendTif) : rawAmendTif) : "";
    var legRoleZh = o.legRole ? ({ parent: "主单", take_profit: "止盈", stop_loss: "止损", child: "子单" }[String(o.legRole)] || String(o.legRole)) : "";
    var metaLine = helpers.typeZh(otype) + (amendTifZh ? " · " + esc(amendTifZh) : "") + ((o.includeEarly || o.include_early) ? " · 24/7" : ((o.outsideRth || o.outside_rth) ? " · 盘外" : "")) + (legRoleZh ? " · " + esc(legRoleZh) : "");
    var origPx = o.limitPrice != null && o.limitPrice !== "" && isFinite(Number(o.limitPrice)) ? Number(o.limitPrice).toFixed(2) : "--";
    var initLmt = o.nextLimitPrice != null && o.nextLimitPrice !== "" ? o.nextLimitPrice : o.limitPrice;
    var initStop = o.nextStopPrice != null && o.nextStopPrice !== "" ? o.nextStopPrice : o.stopPrice;
    var qtyBadge = qtyLocked
      ? '<span class="ot-lock-pill" data-tip="' + esc(o.amendQtyBlockReason || "当前委托不可改数量") + '">不可改量</span>'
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

  function openCancel(opts, env) {
    var options = opts || {};
    var m = env.ensureMask();
    var isManual = !!(options.manual && Number(options.permId || 0) > 0 && !options.draftId);
    if (!m || (!options.draftId && !isManual)) return;
    var myEpoch = env.nextEpoch();
    env.clearTimers();

    var isBlocked = options.canCancel === false;
    var isBuyC = String(options.side || "").toUpperCase() === "BUY";
    var idTag = options.orderId ? ("#" + String(options.orderId)) : (options.shortId || "");
    var sideQtyStr = env.sideZh(options.side) + " " + String(options.qty || "--");
    var pxStr = options.limitPrice != null && options.limitPrice !== "" ? String(options.limitPrice) : "市价";
    var childHtml = (options.children && options.children.length)
      ? '<div class="ot-wi-compact"><div class="ot-wi-compact-hd"><span>连带撤销关联子单 <b class="num">' + esc(options.children.join("、")) + "</b></span></div></div>"
      : "";
    var warnHtml = isBlocked
      ? '<div class="otack otack-err" style="display:block">' + esc(options.blockReason || "当前状态不可撤单") + "</div>"
      : "";

    var cardRight = '<div class="dlg-hero-r"><div class="dlg-hero-amt">' + esc(pxStr) + '</div><div class="dlg-hero-sub">委托价</div></div>';
    m.innerHTML =
      '<div class="otdlg dir-sell" role="dialog" aria-modal="true">' +
        '<div class="otdh"><div class="dlg-hd-l"><span>撤销委托</span>' + (idTag ? '<span class="dlg-name num">' + esc(idTag) + "</span>" : "") + '</div><div class="dlg-hd-r">' + env.closeBtn("data-mc", "no") + "</div></div>" +
        '<div class="otdb">' + env.ticketCardHtml(isBuyC, sideQtyStr, _contractText(options.symbol, options.secType, options.expiry, options.strike, options.right), env.typeZh(options.orderType || "LMT"), cardRight, childHtml) +
          warnHtml + '<div id="omCancelErr" class="otack otack-err" style="display:none"></div></div>' +
        '<div class="otdf"><button type="button" class="otcancel" data-mc="no">取消</button><button type="button" class="otok tsell" data-mc="ok"' + (isBlocked ? " disabled" : "") + ">确认撤单</button></div>" +
      "</div>";
    m._busy = false;
    m.classList.add("on");
    env.pushEsc(function () { env.close(); });

    m.onclick = function (e) {
      var b = e.target && e.target.closest ? e.target.closest("[data-mc]") : null;
      if (e.target === m || (b && b.getAttribute("data-mc") === "no")) {
        env.close();
        return;
      }
      if (!b || b.getAttribute("data-mc") !== "ok" || b.disabled || m._busy) return;
      m._busy = true;
      b.disabled = true;
      var tokUrl = isManual
        ? ("/api/order-ticket/manual-order/" + encodeURIComponent(String(options.permId)) + "/cancel-token")
        : ("/api/order-ticket/confirm-token/" + encodeURIComponent(options.draftId));
      var cancelUrl = isManual
        ? ("/api/order-ticket/manual-order/" + encodeURIComponent(String(options.permId)) + "/cancel")
        : ("/api/order-ticket/order/" + encodeURIComponent(options.draftId) + "/cancel");
      env.reqJson(tokUrl, {
        method: "POST",
        json: isManual ? {} : { action: "cancel", order_id: options.orderId || "" },
      }).then(function (tok) {
        if (myEpoch !== env.getEpoch()) return null;
        if (!tok || !tok.ok || !tok.token) {
          throw new Error((tok && (tok.error || tok.message)) || "无法签发撤单确认令牌");
        }
        return env.reqJson(cancelUrl, {
          method: "POST",
          json: { confirmed: true, confirm_token: tok.token, order_id: options.orderId || "" },
        });
      }).then(function (out) {
        if (!out || myEpoch !== env.getEpoch()) return;
        m._busy = false;
        if (!out.ok) {
          var errBox = document.getElementById("omCancelErr");
          if (errBox) { errBox.style.display = "block"; errBox.textContent = out.message || "撤单未成功"; }
          b.disabled = false;
          b.textContent = "重试撤单";
          env.toast(out.message || "撤单未成功", "error");
          env.afterDone(options, out);
          return;
        }
        env.close();
        var cancelConfirmed = out.ack_state !== "pending_ack" && out.status !== "cancel_sent";
        var cancelPatch = {
          op: cancelConfirmed ? "cancel" : "cancel_pending",
          symbol: options.symbol,
          permId: options.permId,
          draftId: options.draftId,
          orderId: options.orderId,
          clientId: options.clientId,
          manual: isManual,
          snapshotSeq: out.snapshot_seq,
          snapshotEpoch: out.snapshot_epoch,
        };
        if (root.OrderHub && root.OrderHub.notifyOrderMutation) {
          root.OrderHub.notifyOrderMutation(cancelPatch);
        } else if (root.DeskInspector) {
          if (cancelConfirmed && root.DeskInspector.applyOptimisticCancel) root.DeskInspector.applyOptimisticCancel(cancelPatch);
          else if (!cancelConfirmed && root.DeskInspector.applyOptimisticCancelPending) root.DeskInspector.applyOptimisticCancelPending(cancelPatch);
        }
        env.toast(out.message || "已提交撤单", "info");
        env.afterDone(options, out);
      }).catch(function (err) {
        if (myEpoch !== env.getEpoch()) return;
        m._busy = false;
        b.disabled = false;
        env.toast((err && err.message) || "撤单请求失败", "error");
      });
    };
  }

  function openAmend(opts, env) {
    var options = opts || {};
    var m = env.ensureMask();
    var isManual = !!(options.manual || !options.draftId);
    if (!m || (!options.draftId && !(isManual && Number(options.permId) > 0))) return;
    var myEpoch = env.nextEpoch();
    env.clearTimers();

    var otype = String(options.orderType || "LMT").toUpperCase();
    var needLmt = otype !== "STP" && otype !== "MIT";
    var origQty = Number(options.totalQty || options.qty || 0);
    var filledQty = Math.max(0, Number(options.filled || 0));
    if (root.IbkrTicketV7 && root.IbkrTicketV7.buildAmendModalHtml) {
      m.innerHTML = root.IbkrTicketV7.buildAmendModalHtml(options, { sideZh: env.sideZh, typeZh: env.typeZh });
    } else {
      m.innerHTML = buildAmendModalHtml(options, { sideZh: env.sideZh, typeZh: env.typeZh });
    }
    m._busy = false;
    m.classList.add("on");
    env.pushEsc(function () { env.close(); });
    if (root.DeskInspector && root.DeskInspector.bindAmendDiffAndSpread) root.DeskInspector.bindAmendDiffAndSpread(m, options);
    if ((options.nextLimitPrice != null && options.nextLimitPrice !== "") || (options.nextStopPrice != null && options.nextStopPrice !== "")) {
      var trigInp = document.getElementById("omAmendLmt") || document.getElementById("omAmendStop");
      if (trigInp && typeof trigInp.dispatchEvent === "function" && typeof Event === "function") {
        try { trigInp.dispatchEvent(new Event("input", { bubbles: true })); } catch (_e) {}
      }
    }

    m.onclick = function (e) {
      var stepBtn = e.target && e.target.closest ? e.target.closest("[data-amend-step]") : null;
      if (stepBtn && !stepBtn.disabled) {
        var kind = stepBtn.getAttribute("data-amend-step");
        var delta = parseFloat(stepBtn.getAttribute("data-delta") || "0");
        var targetId = kind === "qty" ? "omAmendQty" : (kind === "stop" ? "omAmendStop" : "omAmendLmt");
        var inpStep = document.getElementById(targetId);
        if (inpStep && !inpStep.disabled && isFinite(delta)) {
          var cur = parseFloat(inpStep.value);
          var base = isFinite(cur) ? cur : (kind === "qty" ? origQty : 0);
          var nextV = base + delta;
          if (kind === "qty") inpStep.value = String(Math.max(filledQty + 1, Math.round(nextV)));
          else inpStep.value = Math.max(0.01, nextV).toFixed(2);
          try { inpStep.dispatchEvent(new Event("input", { bubbles: true })); } catch (_e) {}
        }
        return;
      }
      var fillBtn = e.target && e.target.closest ? e.target.closest("[data-fill-lmt]") : null;
      if (fillBtn && !fillBtn.disabled) {
        var inp = document.getElementById("omAmendLmt");
        if (inp) {
          inp.value = fillBtn.getAttribute("data-fill-lmt") || "";
          try { inp.dispatchEvent(new Event("input", { bubbles: true })); } catch (_e) {}
        }
        return;
      }
      var b = e.target && e.target.closest ? e.target.closest("[data-ma]") : null;
      if (e.target === m || (b && b.getAttribute("data-ma") === "no")) {
        env.close();
        return;
      }
      if (!b || b.getAttribute("data-ma") !== "ok" || b.disabled || m._busy) return;
      var qtyIn = document.getElementById("omAmendQty");
      var newQty = null;
      if (qtyIn && !qtyIn.disabled && qtyIn.value !== "") {
        var parsedQ = parseFloat(qtyIn.value);
        if (!isFinite(parsedQ) || parsedQ <= 0 || Math.abs(parsedQ - Math.round(parsedQ)) > 1e-6) {
          env.toast("新委托数量必须为大于 0 的整数", "error");
          return;
        }
        var intQ = Math.round(parsedQ);
        if (filledQty > 0 && intQ <= filledQty) {
          env.toast("新总数量必须严格大于已成交数量 (" + filledQty + ")", "error");
          return;
        }
        if (!(origQty > 0 && Math.abs(intQ - origQty) < 1e-6)) newQty = intQ;
      }
      var lmtIn = document.getElementById("omAmendLmt");
      var newLmt = null;
      if (needLmt) {
        newLmt = lmtIn ? parseFloat(lmtIn.value) : NaN;
        if (!isFinite(newLmt) || newLmt <= 0) {
          env.toast("请输入大于 0 的新限价", "error");
          return;
        }
      }
      var stopIn = document.getElementById("omAmendStop");
      var newStop = null;
      if (stopIn && (stopIn.value !== "" || !needLmt)) {
        newStop = parseFloat(stopIn.value);
        if (!isFinite(newStop) || newStop <= 0) {
          env.toast("止损触发价必须大于 0", "error");
          return;
        }
      }
      m._busy = true;
      b.disabled = true;
      var tokUrl = isManual
        ? ("/api/order-ticket/manual-order/" + encodeURIComponent(String(options.permId)) + "/amend-token")
        : ("/api/order-ticket/confirm-token/" + encodeURIComponent(options.draftId));
      var amendUrl = isManual
        ? ("/api/order-ticket/manual-order/" + encodeURIComponent(String(options.permId)) + "/amend")
        : ("/api/order-ticket/order/" + encodeURIComponent(options.draftId) + "/amend");
      env.reqJson(tokUrl, {
        method: "POST",
        json: isManual
          ? { limit_price: newLmt, stop_price: newStop, qty: newQty }
          : { action: "amend", order_id: options.orderId || "", limit_price: newLmt, stop_price: newStop, qty: newQty },
      }).then(function (tok) {
        if (myEpoch !== env.getEpoch()) return null;
        if (!tok || !tok.ok || !tok.token) {
          throw new Error((tok && (tok.error || tok.message)) || "无法签发改单确认令牌");
        }
        return env.reqJson(amendUrl, {
          method: "POST",
          json: {
            confirmed: true,
            confirm_token: tok.token,
            order_id: options.orderId || "",
            limit_price: newLmt,
            stop_price: newStop,
            qty: newQty,
          },
        });
      }).then(function (out) {
        if (!out || myEpoch !== env.getEpoch()) return;
        m._busy = false;
        if (!out.ok) {
          var errBox = document.getElementById("omAmendErr");
          if (errBox) { errBox.style.display = "block"; errBox.textContent = out.message || "改单未成功"; }
          b.disabled = false;
          b.textContent = "重试修改";
          env.toast(out.message || "改单未成功", "error");
          env.afterDone(options, out);
          return;
        }
        env.close();
        var amendPatch = {
          op: "amend",
          symbol: options.symbol,
          permId: options.permId,
          draftId: options.draftId,
          orderId: options.orderId,
          clientId: options.clientId,
          manual: isManual,
          limitPrice: out.limit_price != null ? out.limit_price : newLmt,
          stopPrice: out.stop_price != null ? out.stop_price : newStop,
          qty: out.qty != null ? out.qty : newQty,
          snapshotSeq: out.snapshot_seq,
          snapshotEpoch: out.snapshot_epoch,
        };
        if (root.OrderHub && root.OrderHub.notifyOrderMutation) {
          root.OrderHub.notifyOrderMutation(amendPatch);
        } else if (root.DeskInspector && root.DeskInspector.applyOptimisticAmend) {
          root.DeskInspector.applyOptimisticAmend(amendPatch);
        }
        env.toast(out.message || "已提交修改委托", "info");
        env.afterDone(options, out);
      }).catch(function (err) {
        if (myEpoch !== env.getEpoch()) return;
        m._busy = false;
        b.disabled = false;
        var msg = (err && err.message) || "改单请求失败";
        var errBox = document.getElementById("omAmendErr");
        if (errBox) { errBox.style.display = "block"; errBox.textContent = msg; }
        b.textContent = "重试修改";
        env.toast(msg, "error");
      });
    };
  }

  function openGlobalCancel(opts, env) {
    var options = opts || {};
    var m = env.ensureMask();
    if (!m) return;
    var myEpoch = env.nextEpoch();
    env.clearTimers();

    m.innerHTML =
      '<div class="otdlg dir-warn" role="dialog" aria-modal="true">' +
        '<div class="otdh"><span>一键全撤</span>' + env.closeBtn("data-mg", "no") + "</div>" +
        '<div class="otdb">' +
          '<div class="otack" style="display:block">将撤销账户内全部活动委托（含 TWS 与移动端手工挂单），此操作不可恢复。</div>' +
        "</div>" +
        '<div class="otdf">' +
          '<button type="button" class="otcancel" data-mg="no">取消</button>' +
          '<button type="button" class="otok tsell" data-mg="ok" disabled>加载安全令牌...</button>' +
        "</div>" +
      "</div>";
    m._busy = false;
    m.classList.add("on");
    env.pushEsc(function () { env.close(); });

    var tokenVal = "";
    env.reqJson("/api/orders/global-cancel-token").then(function (tok) {
      if (myEpoch !== env.getEpoch() || !m.classList.contains("on")) return;
      var okBtn = m.querySelector("[data-mg='ok']");
      if (!tok || !tok.ok || !tok.token) {
        if (okBtn) okBtn.textContent = "令牌失效";
        return;
      }
      tokenVal = tok.token;
      if (okBtn) {
        okBtn.disabled = false;
        okBtn.textContent = "确认一键全撤";
      }
    }).catch(function () {});

    m.onclick = function (e) {
      var b = e.target && e.target.closest ? e.target.closest("[data-mg]") : null;
      if (e.target === m || (b && b.getAttribute("data-mg") === "no")) {
        env.close();
        return;
      }
      if (!b || b.getAttribute("data-mg") !== "ok" || b.disabled || m._busy || !tokenVal) return;
      m._busy = true;
      b.disabled = true;
      env.reqJson("/api/orders/global-cancel", {
        method: "POST",
        json: { token: tokenVal },
      }).then(function (out) {
        if (myEpoch !== env.getEpoch()) return;
        m._busy = false;
        env.close();
        if (out && out.ok) {
          if (root.OrderHub && root.OrderHub.notifyOrderMutation) {
            root.OrderHub.notifyOrderMutation({ op: "global_cancel", snapshotSeq: out.snapshot_seq, snapshotEpoch: out.snapshot_epoch });
          } else if (root.DeskInspector && root.DeskInspector.applyOptimisticGlobalCancel) {
            root.DeskInspector.applyOptimisticGlobalCancel({ snapshotSeq: out.snapshot_seq, snapshotEpoch: out.snapshot_epoch });
          }
        }
        env.toast((out && out.message) || "已执行一键全撤", out && out.ok ? "info" : "error");
        env.afterDone(options, out);
      }).catch(function () {
        if (myEpoch !== env.getEpoch()) return;
        m._busy = false;
        b.disabled = false;
        env.toast("一键全撤失败", "error");
      });
    };
  }

  function openRuleDraftConfirm(opts, env) {
    var options = opts || {};
    var m = env.ensureMask();
    if (!m || !options.draftId) return;
    var myEpoch = env.nextEpoch();
    env.clearTimers();
    var isBuy = String(options.side || "").toUpperCase() === "BUY";
    var sideQtyStr = env.sideZh(options.side) + " " + String(options.qty || "--");
    var typePxStr = env.typeZh(options.orderType || "LMT") + " " + String(options.limitPrice || "--");
    var extraRows = [];
    if (options.margin) extraRows.push(["保证金影响", String(options.margin)]);
    var needOver = !!options.overLimit;
    var overHtml = needOver
      ? '<div class="otack" style="display:block">' + esc((options.limitReasons || []).join("；") || "超过账户硬限制") + "</div>"
      : "";
    var ruleWarns = (Array.isArray(options.warnings) ? options.warnings : []).filter(function (w) {
      var s = String(w || "").trim();
      return s && s.indexOf("GTC 自动撤销提醒") < 0 && s.indexOf("跳空时止损限价单") < 0;
    });
    var warnHtml = ruleWarns.length
      ? '<div class="otack" style="display:block">' + esc(ruleWarns.join("；")) + "</div>"
      : "";

    var ruleRight = options.notional != null && options.notional !== ""
      ? '<div class="dlg-hero-r"><div class="dlg-hero-amt">' + esc(String(options.notional)) + '</div><div class="dlg-hero-sub">预估金额</div></div>'
      : "";
    var ruleFoot = extraRows.length ? '<div class="ot-card-rows">' + env.renderKvRows(extraRows, isBuy) + "</div>" : "";
    m.innerHTML =
      '<div class="otdlg ' + (isBuy ? "dir-buy" : "dir-sell") + '" role="dialog" aria-modal="true">' +
        '<div class="otdh"><div class="dlg-hd-l"><span>' + esc(needOver ? "超过硬限制，需二次确认" : "确认策略待办下单") + '</span></div><div class="dlg-hd-r">' + env.closeBtn("data-mr", "no") + "</div></div>" +
        '<div class="otdb">' + env.ticketCardHtml(isBuy, sideQtyStr, _contractText(options.symbol, options.secType, options.expiry, options.strike, options.right), typePxStr + " · " + String(options.tif || "DAY"), ruleRight, ruleFoot) +
          overHtml + warnHtml + '<div id="otRuleAck" class="otack" style="display:none"></div></div>' +
        '<div class="otdf"><button type="button" class="otcancel" data-mr="no">取消</button><button type="button" class="otok ' + (isBuy ? "tbuy" : "tsell") + '" data-mr="ok">' + (needOver ? "确认已知超限风险" : "确认提交") + "</button></div>" +
      "</div>";
    m._busy = false;
    m.classList.add("on");
    env.pushEsc(function () { env.close(); });

    var overAcked = false;
    m.onclick = function (e) {
      var b = e.target && e.target.closest ? e.target.closest("[data-mr]") : null;
      if (e.target === m || (b && b.getAttribute("data-mr") === "no")) {
        env.close();
        return;
      }
      if (!b || b.getAttribute("data-mr") !== "ok" || b.disabled || m._busy) return;
      if (needOver && !overAcked) {
        overAcked = true;
        b.textContent = "最终确认提交";
        var ruleAck = document.getElementById("otRuleAck");
        if (ruleAck) {
          ruleAck.style.display = "block";
          ruleAck.textContent = "已确认超限条件。再点击一次正式向 Gateway 发单。";
        }
        return;
      }
      m._busy = true;
      b.disabled = true;
      env.reqJson("/api/order-ticket/confirm-token/" + encodeURIComponent(options.draftId), {
        method: "POST",
        json: { action: "submit" },
      }).then(function (tok) {
        if (myEpoch !== env.getEpoch()) return null;
        if (!tok || !tok.ok || !tok.token) throw new Error((tok && (tok.error || tok.message)) || "获取令牌失败");
        return env.reqJson("/api/order-ticket/draft/" + encodeURIComponent(options.draftId) + "/confirm", {
          method: "POST",
          json: {
            confirmed: true,
            confirm_token: tok.token,
            ack_over_limit: overAcked,
            ack_warnings: !!(options.warnings && options.warnings.length),
          },
        });
      }).then(function (out) {
        if (!out || myEpoch !== env.getEpoch()) return;
        m._busy = false;
        env.close();
        if (out && out.ok && root.OrderHub && root.OrderHub.notifyOrderMutation) {
          root.OrderHub.notifyOrderMutation({ op: "submit", symbol: options.symbol, draftId: options.draftId, snapshotSeq: out.snapshot_seq, snapshotEpoch: out.snapshot_epoch });
        }
        env.toast(out.message || (out.ok ? "已提交" : "提交失败"), out.ok ? "info" : "error");
        env.afterDone(options, out);
      }).catch(function (err) {
        if (myEpoch !== env.getEpoch()) return;
        m._busy = false;
        b.disabled = false;
        env.toast((err && err.message) || "提交失败", "error");
      });
    };
  }

  root.OrderModalViews = {
    buildModalWhatIfHtml: buildModalWhatIfHtml,
    buildModalHeroHtml: buildModalHeroHtml,
    buildAmendModalHtml: buildAmendModalHtml,
    openCancel: openCancel,
    openAmend: openAmend,
    openGlobalCancel: openGlobalCancel,
    openRuleDraftConfirm: openRuleDraftConfirm,
  };
})(typeof window !== "undefined" ? window : globalThis);
