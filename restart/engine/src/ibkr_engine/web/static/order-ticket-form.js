/* 交易票据表单模板拼装、实时金额/止盈止损 DOM 刷新与语音解析（window.IbkrTicketForm，从 order-ticket.js 拆出）。
   严禁直接发单。 */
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

  function buildTicketBodyHtml(ctx) {
    const {
      state, rootEl, initialSymbol, OPT_ALLOWED,
      h, vh, avail, optMid, closingDir, refPrice,
      headerHtml, optionBoxHtml, slLmtInlineHtml, condHtml,
      step, defaultTime, f2, fMoney, fTotalHtml, cls,
    } = ctx;
    const buy = state.side === "buy", isFlat = state.intent === "flatten";
    const pos = state.position;
    const hasPos = !!(pos && Math.abs(Number(pos.qty || 0)) > 0);
    const curPx = state.secType === "OPT" ? (optMid() || state.optLast || 0) : state.last;
    const pnl = pos && curPx > 0 && pos.avg > 0 ? (curPx - pos.avg) * pos.qty * (state.secType === "OPT" ? Number(pos.multiplier || 100) : 1) : (pos ? Number(pos.pnl || 0) : 0);
    const rollBanner = h && h.rollBannerHtml ? h.rollBannerHtml(state) : "";
    const showPos = hasPos && !(rootEl.dataset.docked === "1" && state.secType === "STK");
    const posHtml = showPos
      ? `<div class="otpos"><span>持仓</span><b class="num">${pos.qty}</b><span>· 均价</span><b class="num">${f2(pos.avg)}</b><span>·</span><b class="num otpl ${cls(pnl)}">${fTotalHtml(pnl, true, "", "", true)}</b>${state.secType === "OPT" ? `<span class="otpos-acts"><button type="button" class="otclose" data-o="roll">展期</button></span>` : ""}</div>${rollBanner}`
      : rollBanner;
    const symTag = rootEl.dataset.editableSymbol !== "1" && state.symbol && state.symbol !== initialSymbol ? `<span class="otsymtag">${esc(state.symbol)}</span>` : "";
    const isDesk = typeof document !== "undefined" && document.body && document.body.classList && document.body.classList.contains("desk-body");
    const envTag = !isDesk && state.accountMode !== "live" ? `<span class="otenv paper">模拟盘</span>` : "";
    const rangeBtn = state.secType === "OPT" ? `<button type="button" class="otvbtn${state.rangeOpen ? " on" : ""}" data-o="rangetoggle">区间选权</button>` : "";
    const voiceOn = typeof window === "undefined" || !window.featureOn || window.featureOn("voice");
    const topBar = headerHtml()
      + `<div class="otbar"><div class="otbar-l">${symTag}<div class="oseg"><button type="button" data-o="sec" data-v="STK" class="${state.secType === "STK" ? "on" : ""}">正股</button><button type="button" data-o="sec" data-v="OPT" class="${state.secType === "OPT" ? "on" : ""}">期权</button></div></div><div class="otbar-r">${envTag}${rangeBtn}<button type="button" class="otvbtn" data-o="openpresets" title="交易默认预设">⚙</button>${voiceOn ? `<button type="button" class="otvbtn${state.voiceOpen ? " on" : ""}" data-o="vtoggle" title="语音/口令解析">🎙</button>` : ""}</div></div>`;
    const voiceBar = voiceOn && state.voiceOpen
      ? `<div class="otvoice"><div class="otvrow"><button type="button" class="otvmic${state.voiceRecState === "recording" ? " is-rec" : ""}" data-o="vmic" title="本机 18081 Qwen3-ASR 录音（音频不上云）"${state.voiceRecState === "transcribing" ? " disabled" : ""}>${state.voiceRecState === "recording" ? "■ 完成" : (state.voiceRecState === "transcribing" ? "识别中" : "🎙 说话")}</button><input class="otvin" data-f="voiceText" value="${esc(state.voiceText)}" placeholder="说或输：限价92.5买200股" autocomplete="off"><button type="button" class="otvgo" data-o="vparse">解析</button></div>${state.voiceMsg ? `<div class="otvmsg">${esc(state.voiceMsg)}</div>` : ""}</div>`
      : "";
    const rangeBar = state.rangeOpen && typeof window !== "undefined" && window.DeskRangePricer
      ? `<div class="otrange">${window.DeskRangePricer.inlineCalculatorHtml(state.symbol, state.last, state.rangeDraft || { qty: state.secType === "OPT" ? state.qty : 1 }, { hostId: "ot-range-res", compact: true })}</div>`
      : "";
    const paperErrHtml = state.paperAccountError ? `<div class="otack otack-err">${esc(state.paperAccountError)}</div>` : "";
    const closeBtnHtml = hasPos ? `<button type="button" class="tclose${state.open && isFlat ? " on" : ""}" data-o="close">平仓</button>` : "";
    const btns = `<div class="trade${state.open ? " sel" : ""}"><button type="button" class="tbuy${state.open && !isFlat && buy ? " on" : ""}" data-o="side" data-v="buy">买入</button><button type="button" class="tsell${state.open && !isFlat && !buy ? " on" : ""}" data-o="side" data-v="sell">卖出</button>${closeBtnHtml}</div>`;
    const ordSec = (rootEl.dataset.docked !== "1" && vh && vh.openOrdersSectionHtml) ? vh.openOrdersSectionHtml(state, f2) : "";
    const prefix = topBar + paperErrHtml + voiceBar + rangeBar + posHtml + btns;
    if (!state.open) return { open: false, closedHtml: prefix + ordSec };

    const row = (l, c) => `<div class="otr"><label>${l}</label><div class="otc">${c}</div></div>`;
    let f = optionBoxHtml();
    const isOca = state.type === "OCA";
    const isCloseDir = !isFlat && closingDir() && avail > 0;
    const attach = !isFlat && (vh && vh.canAttachBracket ? vh.canAttachBracket(state) : ((state.side === "buy" || state.side === "sell") && state.type === "LMT" && state.intent === "open" && state.algoStrategy !== "Adaptive" && state.tif !== "IOC" && state.tif !== "OPG"));
    const typeList = (vh && vh.typeOptionsHtml)
      ? vh.typeOptionsHtml(state, OPT_ALLOWED, isFlat, isOca, attach && (state.tp || state.sl))
      : state.types.map((t) => `<option value="${t.code}"${t.code === state.type ? " selected" : ""}>${t.label}</option>`).join("");
    f += row("类型", `<select data-f="type">${typeList}</select>`);
    if (vh && vh.adaptivePriorityRowHtml) f += vh.adaptivePriorityRowHtml(state, row);
    if (!isOca) {
      if (state.type === "TRAIL" || state.type === "TRAIL LIMIT") {
        f += row("追踪", `<div class="oseg"><button type="button" data-o="tmode" data-v="pct" class="${state.trailMode === "pct" ? "on" : ""}">%</button><button type="button" data-o="tmode" data-v="amt" class="${state.trailMode === "amt" ? "on" : ""}">$</button></div>${step("trailVal", f2(state.trailVal))}`);
        if (state.type === "TRAIL LIMIT") f += row("限价偏移", step("lmtOffset", f2(state.lmtOffset)));
      } else if (state.type === "MKT" || state.type === "MOC") {
        f += row("价格", `<div class="otmkt">${state.type === "MOC" ? "收盘市价" : "市价撮合"}</div>`);
      } else if (state.type === "STP" || state.type === "MIT") {
        f += row("触发价", step("stp", f2(state.stp)));
      } else {
        if (state.type === "STP LMT" || state.type === "LIT") f += row("触发价", step("stp", f2(state.stp)));
        f += row(state.type === "STP LMT" || state.type === "LIT" ? "限价" : "价格", step("lmt", f2(state.lmt)));
      }
      if (state.secType === "STK") {
        const qb = (vh && vh.stockPricingQuickBarHtml) || (h && h.stockPricingQuickBarHtml);
        if (qb) f += qb(state, f2);
      }
    }
    const qtyCtrl = isFlat
      ? `<div class="otqty-lock num"><span>${Math.abs(Number(state.position && state.position.qty) || 0)}</span><input type="hidden" data-f="qty" value="${state.qty}"></div>`
      : step("qty", state.qty);
    f += row(state.secType === "OPT" ? "张数" : "数量", qtyCtrl);
    if (!isFlat) {
      const qp = (vh && vh.qtyPresetsHtml) || (h && h.qtyPresetsHtml);
      if (qp) f += qp(state);
    }
    f += vh && vh.tifRthRowHtml
      ? vh.tifRthRowHtml(state, row, isOca, attach && (state.tp || state.sl))
      : (h && h.tifSessionHtml ? h.tifSessionHtml(state, row, isOca, attach && (state.tp || state.sl)) : row("有效期", `<select data-f="tif"><option value="${esc(state.tif)}">${esc(state.tif)}</option></select>`));
    if (state.tif === "GTD") f += row("截止", `<input class="otime" data-f="gtd" type="datetime-local" value="${esc(state.gtd || defaultTime())}">`);
    if (vh && vh.pmaRowHtml) f += vh.pmaRowHtml(state, row, isOca);
    const canTpSl = !isFlat && state.algoStrategy !== "Adaptive" && (isOca || isCloseDir || attach);
    const tpslActive = !isFlat && state.algoStrategy !== "Adaptive" && (isOca || (attach && (state.tpslOpen || state.tp || state.sl)));
    const condActive = !isFlat && state.algoStrategy !== "Adaptive" && (state.adv || (state.conds && state.conds.length > 0));
    if (!isFlat) f += `<div class="ot-att-bar"><button type="button" class="ot-att-btn${tpslActive ? " on" : ""}" data-o="tpslToggle"${canTpSl ? "" : " disabled"}><span>${tpslActive ? "☑" : "☐"} 止盈止损</span></button><button type="button" class="ot-att-btn${condActive ? " on" : ""}" data-o="adv"${(isOca && !isCloseDir) || state.algoStrategy === "Adaptive" ? " disabled" : ""}><span>${condActive ? "☑" : "☐"} 条件${state.conds.length ? ` (${state.conds.length})` : ""}</span></button></div>`;
    if (isOca) {
      const isLongOpt = state.secType === "OPT" && pos && Number(pos.qty) > 0;
      const isCall = state.optRight !== "P";
      const buyCover = pos && Number(pos.qty) < 0;
      const undChk = isLongOpt ? `<label class="ock"><input type="checkbox" data-f="ocaUndOn"${state.ocaUndOn ? " checked" : ""}>正股触发</label>` : "";
      let p = row("保护腿", `<label class="ock"><input type="checkbox" data-f="ocaTp"${state.ocaTp ? " checked" : ""}>止盈</label><label class="ock"><input type="checkbox" data-f="ocaSl"${state.ocaSl ? " checked" : ""}>止损</label>${undChk}`);
      if (state.ocaTp) {
        if (isLongOpt && state.ocaUndOn) p += row(`止盈正股${isCall ? "≥" : "≤"}`, step("ocaTpUndPx", f2(state.ocaTpUndPx)));
        p += row("止盈", step("tpPx", f2(state.tpPx)));
      }
      if (state.ocaSl) {
        if (isLongOpt && state.ocaUndOn) {
          p += row("止损方式", `<select data-f="ocaSlType"><option value="STP LMT"${state.ocaSlType !== "LMT" ? " selected" : ""}>期权 STP LMT</option><option value="LMT"${state.ocaSlType === "LMT" ? " selected" : ""}>正股触发 LMT</option></select>`);
          if (state.ocaSlType === "LMT") p += row(`止损正股${isCall ? "≤" : "≥"}`, step("ocaSlUndPx", f2(state.ocaSlUndPx)));
        }
        if (!(isLongOpt && state.ocaUndOn && state.ocaSlType === "LMT")) p += row("止损", step("slPx", f2(state.slPx)));
        p += slLmtInlineHtml(state.slPx, state.slLmt, buyCover);
      }
      f += `<div class="ot-att-panel">${p}</div>`;
    } else if (tpslActive) {
      const child = (k, t) => !state[k]
        ? `<div class="otr otch"><label class="ock"><input type="checkbox" data-f="${k}">${t}</label><div class="otc"></div></div>`
        : `<div class="otr otch"><label class="ock"><input type="checkbox" data-f="${k}" checked>${t}</label><div class="otc">${step(k + "Px", f2(state[k + "Px"]))}<span class="otd num" data-d="${k}"></span></div></div>${k === "sl" ? slLmtInlineHtml(state.slPx, state.slLmt || state.slPx, !buy) : ""}`;
      f += `<div class="ot-att-panel">${child("tp", "止盈")}${child("sl", "止损")}${h && h.childOutsideRthHtml ? h.childOutsideRthHtml(state, row, attach) : ""}</div>`;
    }
    if (!isFlat && state.adv) f += `<div class="ot-att-panel">${condHtml()}</div>`;
    if (h && h.riskSnapshotHtml) f += h.riskSnapshotHtml(state, fMoney);
    const mult = state.secType === "OPT" ? 100 : 1;
    const footFn = (vh && vh.footerSummaryHtml) || (h && h.footerSummaryHtml);
    f += footFn
      ? footFn(state, fTotalHtml, fMoney, refPrice)
      : `<div class="otfoot num"><span class="otfoot-l">${state.secType === "OPT" ? "权利金" : "金额"} <b data-d="tot">$${fTotalHtml(Math.abs(refPrice() * state.qty * mult), false, "")}</b></span></div>`;
    return { open: true, prefix, formRowsHtml: f, ordSec, buy };
  }

  function updateLiveDom(ctx) {
    const { el, state, dc, refPrice, fTotalHtml, fMoney, f2, cls } = ctx;
    const mult = state.secType === "OPT" ? 100 : 1;
    const tot = el.querySelector("[data-d='tot']");
    if (tot) {
      const totHtml = "$" + fTotalHtml(Math.abs(refPrice() * state.qty * mult), false, "");
      if (dc() && dc().fmtTruncMoneyHtml) tot.innerHTML = totHtml;
      else tot.textContent = totHtml;
    }
    ["tp", "sl"].forEach((k) => {
      const d = el.querySelector(`[data-d="${k}"]`);
      if (!d) return;
      const base = refPrice();
      const v = (state[k + "Px"] - base) * (state.side === "buy" ? 1 : -1) * state.qty * mult;
      const pc = base ? ((state[k + "Px"] - base) / base) * 100 * (state.side === "buy" ? 1 : -1) : 0;
      d.className = "otd num " + cls(v);
      d.textContent = `${v > 0 ? "+" : ""}${fMoney(v)} (${pc > 0 ? "+" : ""}${pc.toFixed(2)}%)`;
    });
    const lbl = el.querySelector("[data-d='sllmt-lbl']");
    if (lbl) {
      const sp = Number(state.slPx || 0), sl = Number(state.slLmt || sp || 0);
      const pct = sp > 0 ? Math.abs((sl - sp) / sp) * 100 : 0;
      lbl.textContent = `保护限价 ${f2(sl)} (${Math.abs(sl - sp) < 1e-4 ? "0%" : `${sl >= sp ? "+" : "-"}${pct.toFixed(1)}%`}) ✎`;
    }
    if (el.querySelectorAll) el.querySelectorAll("[data-o='qset']").forEach((btn) => {
      btn.classList.toggle("on", !state.maxActive && !btn.disabled && Math.round(Number(state.qty)) === Math.round(Number(btn.dataset.q)));
    });
    const mh = el.querySelector("[data-d='max-hint']");
    if (mh && state.maxHint) mh.textContent = state.maxHint;
  }

  async function runVoiceParse(ctx) {
    const {
      state, isDestroyed, parseUrl, post, render, switchSymbol,
      applyParsedPayload, loadContext, loadOptionChain, optHelper, dispatchModalPreview,
    } = ctx;
    const text = (state.voiceText || "").trim();
    if (!text || state.busy || isDestroyed()) return;
    state.busy = true; state.voiceMsg = ""; render();
    try {
      const out = await post(parseUrl, { text, symbol: state.symbol });
      if (isDestroyed()) return;
      if (!out.ok && out.kind === "range_strategy" && out.range_query && typeof window !== "undefined" && window.DeskRangePricer) {
        const rq = out.range_query;
        if (rq.symbol && rq.symbol !== state.symbol) switchSymbol(rq.symbol);
        const pr = await window.DeskRangePricer.requestRangePricer({ symbol: rq.symbol || state.symbol, low_price: rq.low_price, high_price: rq.high_price, qty: rq.qty || 1, include_0dte: !!rq.include_0dte });
        state.rangeOpen = true; state.rangeResult = pr;
        if (pr && pr.ok) {
          const bKey = (rq.direction === "put" ? "put_" : "call_") + (rq.execution_plan === "bracket_auto_exit" ? "current_spot" : "range_edge");
          const pickedBucket = (pr.scenarios || {})[bKey] || {};
          if (rq.want_auto_preview && rq.direction !== "both" && rq.qty > 0 && pickedBucket.best_roi) {
            const cand = pickedBucket.best_roi;
            const pvOut = await window.DeskRangePricer.openPreviewForCandidate({ symbol: cand.symbol, plan_id: pr.plan_id, candidate_id: cand.candidate_id, execution_plan: rq.execution_plan || "conditional_bracket", qty: rq.qty, stop_loss_price: rq.stop_loss_price || undefined, utterance: text });
            state.voiceMsg = (pvOut && pvOut.ok) ? "已弹出服务端锁定预览窗，请核对买卖价并点击「确认提交」" : ((pvOut && (pvOut.message || pvOut.error)) || "已生成高低点对比方案");
          } else state.voiceMsg = rq.direction === "both" ? "已计算看涨与看跌最优买卖价方案" : "已计算最优期权买卖价";
        } else state.voiceMsg = (pr && (pr.error || pr.message)) || "高低点测算失败";
        render(); return;
      }
      if (!out.ok || !out.sheet) {
        if (out.partial) {
          const diff = applyParsedPayload(out.partial, text);
          if (diff.symChanged || diff.secChanged) { loadContext({ seedMode: "none" }); if (state.secType === "OPT") loadOptionChain(state.optExpiry, { seedMode: "none" }); }
        }
        state.voiceMsg = out.message || "未能识别完整下单指令"; render(); return;
      }
      let pid = String(out.preview_id || ""), frozen = out.payload || {};
      if (!pid) {
        const pv = await post("/api/order-ticket/preview", frozen);
        if (pv && pv.ok && pv.preview_id) { pid = pv.preview_id; frozen = Object.assign({}, pv.canonical_payload || frozen, { preview_id: pid }); }
      } else frozen = Object.assign({}, frozen, { preview_id: pid });
      applyParsedPayload(frozen, text, { source: "voice_ticket", previewId: pid }); render();
      loadContext({ seedMode: "none" });
      if (state.secType === "OPT" && !optHelper()) loadOptionChain(state.optExpiry, { seedMode: "none" });
      dispatchModalPreview(out.sheet, frozen, { aiInitiated: false });
    } catch (_err) { state.voiceMsg = "语音解析请求失败"; render(); }
    finally { state.busy = false; }
  }

  root.IbkrTicketForm = {
    buildTicketBodyHtml,
    updateLiveDom,
    runVoiceParse,
  };
})(typeof window !== "undefined" ? window : globalThis);
