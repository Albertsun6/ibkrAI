/* 详情栏与滑出式全局下单抽屉统一交易票据（去草稿化：强制 preview → OrderModal 核对提交）。
 * 挂到 [data-order-ticket]。支持 IBKR Presets 预设、股数/金额参考切换、期权链池 owner 生命周期与 destroy()。 */
(function () {
  "use strict";

  const r2 = (v) => Math.round(Number(v) * 100) / 100;
  const f2 = (v) => (v == null || isNaN(v) ? "--" : Number(v).toFixed(2));
  const fMoney = (v) => (v == null || isNaN(v) ? "--" : Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
  const fTotalHtml = (v, signed, suffix, extraCls, autoTone) => {
    const core = dc();
    if (core && core.fmtTruncMoneyHtml) {
      return core.fmtTruncMoneyHtml(v, { trunc: true, signed: !!signed, suffix: suffix || "", cls: extraCls || "", autoTone: !!autoTone, tipPrefix: "精确值 " });
    }
    if (v == null || isNaN(v)) return "--";
    const s = (signed && Number(v) > 0 ? "+" : "") + fMoney(v) + (suffix || "");
    return extraCls ? `<span class="${esc(extraCls)}">${esc(s)}</span>` : esc(s);
  };
  const cls = (v) => (v > 0 ? "up" : v < 0 ? "down" : "");
  const OPT_ALLOWED = { LMT: true, "STP LMT": true, LIT: true, "TRAIL LIMIT": true, OCA: true };
  const COND_KINDS = [["px", "价格"], ["pct", "涨跌幅"], ["vol", "成交量"], ["time", "时间"], ["margin", "保证金"]];
  const COND_OPS = [["ge", "≥"], ["le", "≤"]];
  let instSeq = 0, cachedPresets = null;

  const optHelper = () => (typeof window !== "undefined" ? window.IbkrOptionTicket || null : null);
  const normExpiry = (raw) => String(raw || "").replace(/-/g, "").trim();
  const normRight = (raw) => (String(raw || "").trim().toUpperCase().startsWith("P") ? "P" : "C");

  function dc() { return (typeof window !== "undefined" && window.DeskCore) || null; }

  function esc(s) {
    return dc() && dc().esc ? dc().esc(s) : String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function toast(text, kind) {
    if (dc() && dc().toast) { dc().toast(text, kind); return; }
    if (typeof document === "undefined" || !document.body) return;
    let node = document.getElementById("otToast");
    if (!node) { node = document.createElement("div"); node.id = "otToast"; node.className = "ottoast"; document.body.appendChild(node); }
    node.textContent = text;
    node.classList.add("on");
    clearTimeout(toast.h);
    toast.h = setTimeout(() => node.classList.remove("on"), 2600);
  }

  function step(f, v) {
    return `<div class="ostep"><button type="button" data-o="dec" data-f="${f}">−</button><input class="num" data-f="${f}" value="${v}" inputmode="decimal" autocomplete="off"><button type="button" data-o="inc" data-f="${f}">+</button></div>`;
  }

  function defaultTime() {
    const d = new Date();
    d.setMinutes(0, 0, 0);
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
  }

  function csrfToken() {
    if (dc() && dc().csrfToken) return dc().csrfToken();
    const meta = typeof document !== "undefined" && document.querySelector ? document.querySelector('meta[name="ibkr-csrf"]') : null;
    return meta && meta.getAttribute ? String(meta.getAttribute("content") || "").trim() : "";
  }

  async function reqJson(url, opts) {
    if (dc() && dc().apiJson) return dc().apiJson(url, opts);
    const cfg = Object.assign({ credentials: "same-origin" }, opts || {});
    const headers = Object.assign({ Accept: "application/json" }, cfg.headers || {});
    const m = String(cfg.method || "GET").toUpperCase();
    if (m !== "GET" && m !== "HEAD" && !headers["X-CSRF-Token"] && csrfToken()) headers["X-CSRF-Token"] = csrfToken();
    if (cfg.json !== undefined) { headers["Content-Type"] = "application/json"; cfg.body = JSON.stringify(cfg.json); delete cfg.json; }
    cfg.headers = headers;
    try { return await (await fetch(url, cfg)).json(); } catch (_e) { return { ok: false, placed: false, message: "请求失败" }; }
  }

  const post = (url, body) => reqJson(url, { method: "POST", json: body || {} });

  function mount(root, mountOpts) {
    if (!root) return null;
    if (root._orderTicket) return root._orderTicket;

    const tabId = (typeof window !== "undefined" && (window.__DESK_TAB_ID || (window.__DESK_TAB_ID = "t_" + Math.random().toString(36).slice(2, 10) + "_" + Date.now().toString(36)))) || "tab";
    const owner = `${tabId}_ot_${++instSeq}`;
    const initialSymbol = (root.dataset.symbol || "").toUpperCase();
    const el = document.createElement("div");
    el.className = "ot";
    root.appendChild(el);

    const defaultOpen = root.dataset.drawer === "1" || root.dataset.defaultOpen === "1" || (typeof document !== "undefined" && document.body && document.body.classList && document.body.classList.contains("ot-page"));
    const state = {
      symbol: initialSymbol, name: initialSymbol, secType: "STK",
      last: 0, bid: 0, ask: 0, chg: null, pct: null, position: null, openOrders: [], types: [], tifs: [],
      open: defaultOpen, side: "buy", intent: "open", qty: 100, maxActive: false, maxBusy: false, maxHint: "", maxCache: null,
      type: "LMT", lmt: 0, stp: 0, trailMode: "pct", trailVal: 2, lmtOffset: 0.05,
      tif: "DAY", gtd: "", rth: true, childRth: false, pma: true, algoStrategy: "", adaptivePriority: "Normal", adv: false, tpslOpen: false, slLmtEdit: false,
      tp: false, tpPx: 0, sl: false, slPx: 0, slLmt: 0, slLmtTouched: false,
      ocaTp: true, ocaSl: true, ocaUndOn: false, ocaTpUndPx: 0, ocaSlUndPx: 0, ocaSlType: "STP LMT",
      conds: [], condCancel: false, condIgnoreRth: false,
      optExpirations: [], optExpiry: "", optRows: [], optChainOpen: false, optLoading: false,
      optStrike: 0, optRight: "C", optBid: 0, optAsk: 0, optLast: 0,
      optIv: null, optDelta: null, optTheta: null, optGamma: null, optVolume: null, optOi: null,
      optMdType: 0, optQuoteAt: "", optContract: null, optConId: 0, optAmbiguous: false, optChoices: [],
      undTrigOn: false, undTrigOp: "le", undTrigPx: 0,
      tradingEnabled: true, readonly: false, canTransmit: true,
      accountMode: "paper", accountModeZh: "模拟", paperAccountError: "",
      netLiquidation: 0, excessLiquidity: 0, buyingPower: 0, availableFunds: null,
      previewId: "", aiInitiated: false,
      voiceOpen: false, voiceText: "", voiceMsg: "", voiceSource: "ticket", utterance: "", voiceRecState: "idle",
      rangeOpen: false, rangeDraft: null, rangeResult: null,
      presets: cachedPresets ? JSON.parse(JSON.stringify(cachedPresets)) : {
        STK: { default_qty: 100, order_type: "LMT", tif: "DAY", outside_rth: false, use_price_mgmt_algo: true },
        OPT: { default_qty: 1, order_type: "LMT", tif: "DAY", outside_rth: false, price_mode: "mid", use_price_mgmt_algo: true },
      },
      roll: null, busy: false,
    };

    const v7 = () => (typeof window !== "undefined" && window.IbkrTicketV7) || null;
    let ctxSeq = 0, chainSeq = 0, presetSeq = 0, formEpoch = 0, ctxDebounceTimer = null, rollUnsub = null, quoteUnsub = null, poolUsed = false, destroyed = false, paused = false, lmtTouched = false;

    const invalidatePreview = () => { state.previewId = ""; state.aiInitiated = false; };
    const optMid = () => (state.optBid > 0 && state.optAsk > 0 && state.optAsk >= state.optBid ? r2((state.optBid + state.optAsk) / 2) : 0);
    const availClose = () => {
      const h = optHelper();
      return state.position ? (h && h.availCloseQty ? h.availCloseQty(state) : Math.max(0, Math.floor(Math.abs(Number(state.position.qty || 0))))) : 0;
    };

    function syncRangeDraftFrom(node) {
      const box = node && node.closest ? node.closest("[data-rp-calc]") : null;
      if (!box) return;
      const g = (f) => box.querySelector(`[data-rp-f='${f}']`), gv = (f, d) => (g(f) ? g(f).value : d);
      state.rangeDraft = { low: gv("low", ""), high: gv("high", ""), qty: gv("qty", "1"), max_dte: gv("max_dte", "5"), strike: gv("strike", ""), inc0: !!(g("inc0") && g("inc0").checked) };
    }

    function activeStepSize(field, val) {
      const h = optHelper();
      if (h && h.stepSizeFor) return h.stepSizeFor(field || "lmt", val != null ? val : state.lmt, state);
      if (field === "undTrigPx" || field === "ocaTpUndPx" || field === "ocaSlUndPx") return 0.01;
      return state.secType === "OPT" && Number(val != null ? val : state.lmt) >= 3 ? 0.05 : 0.01;
    }

    function stopTimers() {
      if (ctxDebounceTimer) { clearTimeout(ctxDebounceTimer); ctxDebounceTimer = null; }
      if (rollUnsub) { rollUnsub(); rollUnsub = null; }
      if (quoteUnsub) { quoteUnsub(); quoteUnsub = null; }
    }

    function releasePool() {
      if (!poolUsed) return;
      poolUsed = false;
      const bodyStr = JSON.stringify({ owner });
      try { if (typeof navigator !== "undefined" && navigator.sendBeacon && typeof Blob === "function") { navigator.sendBeacon("/api/options/chain/release", new Blob([bodyStr], { type: "application/json" })); return; } } catch (_e) {}
      if (typeof fetch === "function") fetch("/api/options/chain/release", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json" }, body: bodyStr }).catch(() => {});
    }

    function onPageHide() { releasePool(); stopTimers(); }
    if (typeof window !== "undefined" && window.addEventListener) window.addEventListener("pagehide", onPageHide);

    function destroy() {
      if (destroyed) return;
      destroyed = true; ctxSeq += 1; chainSeq += 1; presetSeq += 1; stopTimers();
      if (typeof window !== "undefined" && window.removeEventListener) window.removeEventListener("pagehide", onPageHide);
      releasePool();
      if (root._orderTicket === api) delete root._orderTicket;
      if (el.parentNode) el.parentNode.removeChild(el);
    }

    function refPrice() {
      if (state.type === "MKT" || state.type === "MOC") return state.secType === "OPT" ? (optMid() || state.lmt) : state.last;
      if (state.type === "MIT") return state.stp || state.last;
      if (state.type === "TRAIL LIMIT") return state.secType === "OPT" ? (optMid() || state.lmt) : state.last;
      return state.lmt || state.last;
    }

    function applyPresetForSec(sec, force) {
      const p = state.presets && state.presets[sec];
      if (!p || (!force && state.intent !== "open")) return;
      if (p.default_qty > 0) state.qty = Math.max(1, Math.round(Number(p.default_qty)));
      if (p.order_type) state.type = String(p.order_type).toUpperCase();
      if (p.tif) state.tif = String(p.tif).toUpperCase();
      state.algoStrategy = ""; state.adaptivePriority = "Normal"; state.pma = p.use_price_mgmt_algo !== false;
      state.rth = sec === "STK" && state.tif !== "IOC" && state.tif !== "OPG" && ["LMT", "STP LMT", "OCA"].includes(state.type);
    }

    function loadPresets() {
      if (cachedPresets) { state.presets = JSON.parse(JSON.stringify(cachedPresets)); if (!state.open && state.intent === "open") applyPresetForSec(state.secType, true); return; }
      const seq = ++presetSeq;
      reqJson("/api/order-ticket/presets").then((res) => {
        if (destroyed || seq !== presetSeq || !res || !res.ok || !res.presets) return;
        const prevStr = JSON.stringify(state.presets);
        cachedPresets = JSON.parse(JSON.stringify(res.presets)); state.presets = res.presets;
        if (!state.open && state.intent === "open") applyPresetForSec(state.secType, true);
        if (JSON.stringify(state.presets) !== prevStr) render();
      }).catch(() => {});
    }

    function refreshRollFill() {
      if (!state.roll || !state.roll.active || state.roll.step !== 2) return Promise.resolve();
      const h = optHelper();
      if (!h || !h.extractLeg1Filled) return Promise.resolve();
      return fetch("/api/snapshot", { credentials: "same-origin" }).then((r) => r.json()).then((snap) => {
        if (destroyed || !state.roll || !state.roll.active || state.roll.step !== 2) return;
        state.roll.leg1Filled = h.extractLeg1Filled(snap, state.roll.leg1DraftId, state.roll.leg1OrderId, state.roll.leg1Qty);
        render();
      }).catch(() => {});
    }

    function syncPollers() {
      const needRoll = Boolean(!destroyed && state.roll && state.roll.active && state.roll.step === 2);
      const bus = typeof window !== "undefined" ? window.__PANEL_LIVE : null;
      if (needRoll && !rollUnsub && bus && typeof bus.subscribeSnapshot === "function") {
        rollUnsub = bus.subscribeSnapshot((snap) => {
          if (destroyed || !state.roll || !state.roll.active || state.roll.step !== 2) return;
          const h = optHelper();
          if (!h || !h.extractLeg1Filled) return;
          const next = h.extractLeg1Filled(snap, state.roll.leg1DraftId, state.roll.leg1OrderId, state.roll.leg1Qty);
          if (next !== state.roll.leg1Filled) { state.roll.leg1Filled = next; render(); }
        });
      } else if (!needRoll && rollUnsub) {
        rollUnsub(); rollUnsub = null;
      }
      const needLiveQ = Boolean(!destroyed && !paused && state.open && state.symbol);
      if (needLiveQ && !quoteUnsub && bus && typeof bus.subscribeSnapshot === "function") {
        quoteUnsub = bus.subscribeSnapshot((snap) => {
          if (destroyed || !state.open || !state.symbol) return;
          if (snap && Array.isArray(snap.open_orders)) {
            const symOrds = snap.open_orders.filter((o) => {
              if (!o || String(o.symbol || "").toUpperCase() !== state.symbol || String(o.sec_type || "STK").toUpperCase() !== state.secType) return false;
              if (state.secType === "OPT" && state.optExpiry && state.optStrike > 0) {
                return String(o.expiry || "").replace(/-/g, "") === state.optExpiry && Math.abs(Number(o.strike || 0) - state.optStrike) < 1e-4 && String(o.right || "").toUpperCase().slice(0, 1) === state.optRight;
              }
              return true;
            });
            if (JSON.stringify(symOrds.map((x) => [x.ib_order_id, x.perm_id, x.limit_price, x.remaining, x.status])) !== JSON.stringify((state.openOrders || []).map((x) => [x.ib_order_id, x.perm_id, x.limit_price, x.remaining, x.status]))) {
              state.openOrders = symOrds;
              if (v7() && v7().patchOpenOrdersDom) v7().patchOpenOrdersDom(el, state, f2);
            }
          }
          const qRow = (snap && Array.isArray(snap.quotes) && snap.quotes.find((item) => String((item && item.symbol) || "").toUpperCase() === state.symbol))
            || (typeof window !== "undefined" && window.DeskTable && window.DeskTable.getQuote ? window.DeskTable.getQuote(state.symbol) : null);
          if (!qRow) return;
          const nLast = Number(qRow.last || 0), nBid = Number(qRow.bid || 0), nAsk = Number(qRow.ask || 0);
          if (!(nLast > 0 || nBid > 0 || nAsk > 0)) return;
          if (nLast === state.last && nBid === state.bid && nAsk === state.ask) return;
          if (nLast > 0) state.last = nLast;
          if (nBid > 0) state.bid = nBid;
          if (nAsk > 0) state.ask = nAsk;
          if (qRow.pct != null && !isNaN(Number(qRow.pct))) state.pct = Number(qRow.pct);
          if (qRow.chg != null && !isNaN(Number(qRow.chg))) state.chg = Number(qRow.chg);
          if (optHelper() && optHelper().patchLiveQuoteDom) optHelper().patchLiveQuoteDom(el, state, f2, cls, fMoney, refPrice, fTotalHtml);
          live();
        });
      } else if (!needLiveQ && quoteUnsub) {
        quoteUnsub(); quoteUnsub = null;
      }
    }

    function notifySymbolChange(sym) {
      root.dataset.symbol = sym;
      if (root.setAttribute) root.setAttribute("data-symbol", sym);
      if (typeof CustomEvent === "function" && root.dispatchEvent) {
        try { root.dispatchEvent(new CustomEvent("ot:symbolchange", { bubbles: true, detail: { symbol: sym } })); } catch (_e) {}
      }
    }

    function clearSymbolQuotes() {
      Object.assign(state, {
        name: state.symbol, last: 0, bid: 0, ask: 0, chg: null, pct: null, position: null,
        optExpirations: [], optRows: [], optBid: 0, optAsk: 0, optLast: 0, optIv: null, optDelta: null,
      });
    }

    function seedOcaPrices(refPx) {
      const base = refPx > 0 ? r2(refPx) : r2(state.secType === "OPT" ? (optMid() || state.lmt) : (state.last || state.lmt));
      if (state.position && state.position.qty) {
        state.side = state.position.qty > 0 ? "sell" : "buy";
        state.qty = Math.max(1, Math.round(availClose() || Math.abs(state.position.qty)));
      }
      if (base > 0) {
        const off = state.secType === "OPT" ? Math.max(0.10, r2(base * 0.15)) : Math.max(1.0, r2(base * 0.03));
        state.tpPx = state.side === "sell" ? r2(base + off) : Math.max(0.05, r2(base - off));
        state.slPx = state.side === "sell" ? Math.max(0.05, r2(base - off)) : r2(base + off);
        state.slLmt = state.slPx; state.slLmtTouched = false;
      }
    }

    function enterOcaMode(refPx, fromBtn) {
      formEpoch += 1;
      const nextTif = fromBtn ? "GTC" : ((state.tif === "IOC" || state.tif === "OPG") ? "GTC" : (state.tif || "GTC"));
      Object.assign(state, { open: true, type: "OCA", intent: "oca_tp_sl", algoStrategy: "", adaptivePriority: "Normal", maxActive: false, maxBusy: false, maxHint: "", maxCache: null, tif: nextTif, conds: [], condCancel: false, condIgnoreRth: false, undTrigOn: false, adv: false, tpslOpen: true, tp: false, sl: false, rth: state.secType === "STK", ocaTp: true, ocaSl: true, ocaUndOn: false, ocaSlType: "STP LMT" });
      seedOcaPrices(refPx || 0);
      if (state.last > 0) {
        const isCall = state.optRight !== "P";
        state.ocaTpUndPx = r2(state.last * (isCall ? 1.02 : 0.98));
        state.ocaSlUndPx = r2(state.last * (isCall ? 0.98 : 1.02));
      }
    }

    function enterCloseMode(refPx, asRoll) {
      formEpoch += 1;
      const keepRth = state.secType === "STK";
      const nextTif = (state.tif === "IOC" || state.tif === "OPG") ? "DAY" : (state.tif || "DAY");
      Object.assign(state, { open: true, intent: asRoll ? "close" : "flatten", type: "LMT", algoStrategy: "", adaptivePriority: "Normal", pma: asRoll ? state.pma : false, tif: nextTif, rth: keepRth, maxActive: false, maxBusy: false, maxHint: "", maxCache: null, tp: false, sl: false, tpslOpen: false, slLmtEdit: false, adv: false, conds: [], condCancel: false, condIgnoreRth: false, undTrigOn: false });
      if (state.position && state.position.qty) {
        state.side = state.position.qty > 0 ? "sell" : "buy";
        state.qty = asRoll ? Math.max(1, Math.round(availClose() || Math.abs(state.position.qty))) : Math.max(1, Math.round(Math.abs(state.position.qty)));
      }
      const natStk = !asRoll && state.secType === "STK" ? (state.side === "sell" ? (state.bid || state.last) : (state.ask || state.last)) : 0;
      const base = refPx > 0 ? r2(refPx) : r2(state.secType === "OPT" ? (optMid() || state.lmt) : (natStk || state.last || state.lmt));
      if (base > 0) state.lmt = base;
    }

    function enterRollMode(refPx) {
      const openSide = state.position && state.position.qty < 0 ? "sell" : "buy";
      state.roll = { active: true, step: 1, sym: state.symbol, oldExpiry: state.optExpiry, oldStrike: state.optStrike, oldRight: state.optRight, openSide, leg1DraftId: "", leg1OrderId: 0, leg1Qty: 0, leg1Filled: 0 };
      enterCloseMode(refPx, true);
    }

    function payload() {
      const isOca = state.type === "OCA";
      const canChild = v7() && v7().canAttachBracket ? v7().canAttachBracket(state) : ((state.side === "buy" || state.side === "sell") && state.type === "LMT" && state.intent === "open" && state.tif !== "IOC" && state.tif !== "OPG");
      const out = {
        symbol: state.symbol, sec_type: state.secType, side: state.side, intent: isOca ? "oca_tp_sl" : state.intent,
        qty: state.qty, order_type: state.type, limit_price: state.lmt,
        stop_price: ["STP", "STP LMT", "LIT", "MIT"].includes(state.type) ? state.stp : null,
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
        conditions: isOca ? [] : state.conds.map((row) => ({ k: row.k, op: row.op || "ge", v: row.v, conj: row.conj || "and" })),
        conditions_cancel_order: isOca ? false : state.condCancel, conditions_ignore_rth: isOca ? false : state.condIgnoreRth,
        source: state.voiceSource, utterance: state.utterance,
      };
      if (isOca && state.secType === "OPT" && state.position && Number(state.position.qty) > 0 && state.ocaUndOn) {
        const isCall = state.optRight !== "P";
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

    function applyParsedPayload(p, utterance, opts) {
      if (!p || typeof p !== "object") return { symChanged: false, secChanged: false };
      const prevSym = state.symbol, prevSec = state.secType;
      const nextSym = p.symbol ? String(p.symbol).toUpperCase() : state.symbol;
      const symChanged = Boolean(nextSym && nextSym !== prevSym);
      if (symChanged) { state.symbol = nextSym; clearSymbolQuotes(); notifySymbolChange(state.symbol); }
      state.secType = p.sec_type === "OPT" ? "OPT" : "STK";
      const secChanged = state.secType !== prevSec;
      Object.assign(state, {
        open: true, intent: p.intent || "open", side: String(p.side || "BUY").toLowerCase() === "sell" ? "sell" : "buy",
        qty: p.qty ? Number(p.qty) : state.qty, type: p.order_type ? String(p.order_type).toUpperCase() : state.type,
        rth: !!p.outside_rth, tp: !!p.take_profit, sl: !!p.stop_loss,
        algoStrategy: String(p.algo_strategy || ""), adaptivePriority: String(p.adaptive_priority || "Normal"),
        pma: p.use_price_mgmt_algo !== undefined && p.use_price_mgmt_algo !== null ? !!p.use_price_mgmt_algo : state.pma,
        tpslOpen: !!(p.take_profit || p.stop_loss),
        condCancel: !!p.conditions_cancel_order, condIgnoreRth: !!p.conditions_ignore_rth,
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
      let rawUndTrig = p.underlying_trigger || null;
      if (state.type === "OCA" || state.intent === "oca_tp_sl") {
        Object.assign(state, { type: "OCA", intent: "oca_tp_sl", conds: [], condCancel: false, condIgnoreRth: false, undTrigOn: false });
      } else if (Array.isArray(p.conditions)) {
        state.conds = [];
        p.conditions.forEach((c) => {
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
      return { symChanged, secChanged };
    }

    function applyCanonicalPayload(p, opts) {
      if (!p || typeof p !== "object") return false;
      const o = opts || {};
      const diff = applyParsedPayload(p, o.utterance || p.utterance || "", {
        source: o.source || p.source || (o.aiInitiated ? "ai_preview" : "voice_ticket"),
        previewId: "",
        aiInitiated: !!(o.aiInitiated || p.ai_initiated),
      });
      if (p.planned_take_profit_price != null) state.plannedTp = r2(p.planned_take_profit_price);
      const slTrig = p.stop_loss_underlying_trigger || null;
      const tpTrig = p.take_profit_underlying_trigger || null;
      if (slTrig || tpTrig) {
        state.ocaUndOn = true;
        if (tpTrig && tpTrig.price) state.ocaTpUndPx = r2(tpTrig.price);
        if (slTrig && slTrig.price) state.ocaSlUndPx = r2(slTrig.price);
        if (p.stop_loss_order_type === "LMT") state.ocaSlType = "LMT";
      }
      render();
      if (diff.symChanged || diff.secChanged || !mountOpts || mountOpts.deferSeed || state.secType === "STK") loadContext({ seedMode: "none" });
      if (state.secType === "OPT") loadOptionChain(state.optExpiry, { seedMode: "none" });
      return true;
    }

    function seedPrices() {
      const px = r2(state.last || 0);
      if (state.secType === "STK" && px > 0) {
        state.lmt = px;
        state.stp = r2(px * (state.side === "buy" ? 1.02 : 0.98));
        state.tp = false; state.sl = false; state.tpPx = r2(px + 1); state.slPx = Math.max(0.01, r2(px - 1)); state.slLmt = state.slPx; state.slLmtTouched = false;
      }
      if (px > 0) state.undTrigPx = px;
    }

    function syncOptionQuoteFromRows(opts) {
      if (state.secType !== "OPT" || !(state.optStrike > 0) || !state.optRows.length) return;
      const row = state.optRows.find((x) => Math.abs(Number(x.strike) - state.optStrike) < 1e-4);
      if (!row) return;
      const leg = state.optRight === "P" ? (row.put || {}) : (row.call || {});
      state.optBid = Number(leg.bid || 0); state.optAsk = Number(leg.ask || 0); state.optLast = Number(leg.last || 0);
      state.optIv = leg.iv != null ? leg.iv : null; state.optDelta = leg.delta != null ? leg.delta : null;
      const mid = optMid();
      const mode = (opts && opts.seedMode) || "default";
      if (mode === "oca" && mid > 0) seedOcaPrices(mid);
      else if ((mode !== "none" || !(state.lmt > 0)) && mid > 0) state.lmt = mid;
    }

    async function loadOptionChain(expiry, opts) {
      if (destroyed || !state.symbol) return;
      const seq = ++chainSeq;
      state.optLoading = true;
      poolUsed = true;
      render();
      try {
        const exp = normExpiry(expiry);
        const ownerParam = `&owner=${encodeURIComponent(owner)}&takeover=0`;
        const q = `/api/options/chain?symbol=${encodeURIComponent(state.symbol)}${exp ? `&expiry=${encodeURIComponent(exp)}` : ""}&window=10&one_shot=1${ownerParam}`;
        const res = await fetch(q, { credentials: "same-origin" });
        const body = await res.json();
        if (destroyed || seq !== chainSeq) return;
        if (body && body.ok) {
          state.optExpirations = body.expirations || [];
          state.optExpiry = body.selected_expiry || exp || "";
          state.optRows = body.rows || [];
          if (body.underlying_last && !(state.undTrigPx > 0)) state.undTrigPx = r2(body.underlying_last);
          syncOptionQuoteFromRows(opts);
        }
      } catch (_e) {} finally {
        if (!destroyed && seq === chainSeq) { state.optLoading = false; render(); }
      }
    }

    function contextUrl() {
      let url = `/api/order-ticket/context?symbol=${encodeURIComponent(state.symbol)}`;
      if (state.secType === "OPT" && state.optExpiry && state.optStrike > 0 && state.optRight) {
        url += `&sec_type=OPT&expiry=${encodeURIComponent(state.optExpiry)}&strike=${encodeURIComponent(String(state.optStrike))}&right=${encodeURIComponent(state.optRight)}&one_shot=1`;
        if (state.optConId > 0) url += `&con_id=${encodeURIComponent(String(state.optConId))}`;
      }
      return url;
    }

    function scheduleContext(opts, delayMs) {
      if (ctxDebounceTimer) { clearTimeout(ctxDebounceTimer); ctxDebounceTimer = null; }
      ctxDebounceTimer = setTimeout(() => { ctxDebounceTimer = null; loadContext(opts); }, delayMs || 500);
    }

    function loadContext(opts) {
      if (destroyed || !state.symbol) { render(); return Promise.resolve(); }
      const seq = ++ctxSeq;
      const mode = (opts && opts.seedMode) || "default";
      const quiet = !!(opts && opts.quiet);
      return fetch(contextUrl(), { credentials: "same-origin" }).then((r) => r.json()).then((body) => {
        if (destroyed || seq !== ctxSeq || !body) return;
        state.name = body.name || state.symbol;
        state.last = Number(body.last || 0); state.bid = Number(body.bid || 0); state.ask = Number(body.ask || 0);
        state.chg = body.chg != null && !isNaN(Number(body.chg)) ? Number(body.chg) : null;
        state.pct = body.pct != null && !isNaN(Number(body.pct)) ? Number(body.pct) : null;
        state.position = body.position || null;
        if (Array.isArray(body.open_orders)) {
          state.openOrders = body.open_orders;
          if (state.secType === "STK" && typeof window !== "undefined" && window.DeskInspector && window.DeskInspector.ingestSymbolOpenOrders) window.DeskInspector.ingestSymbolOpenOrders(state.symbol, body.open_orders);
        }
        state.types = body.types || state.types; state.tifs = body.tifs || state.tifs;
        if (body.trading_enabled !== undefined) state.tradingEnabled = !!body.trading_enabled;
        if (body.readonly !== undefined) state.readonly = !!body.readonly;
        if (body.can_transmit !== undefined) state.canTransmit = !!body.can_transmit;
        if (body.account_mode) state.accountMode = String(body.account_mode);
        if (body.account_mode_zh) state.accountModeZh = String(body.account_mode_zh);
        state.paperAccountError = String(body.paper_account_error || "");
        if (body.net_liquidation != null) state.netLiquidation = Number(body.net_liquidation || 0);
        if (body.excess_liquidity != null) state.excessLiquidity = Number(body.excess_liquidity || 0);
        if (body.buying_power != null) state.buyingPower = Number(body.buying_power || 0);
        if ("available_funds" in body) state.availableFunds = body.available_funds != null ? Number(body.available_funds) : null;
        if (body.prompt_overrides && window.DeskGlossary && window.DeskGlossary.setPromptOverrides) window.DeskGlossary.setPromptOverrides(body.prompt_overrides);
        const h = optHelper(); if (h && h.applyOptContextNonDestructive) h.applyOptContextNonDestructive(state, body);
        if (quiet) { const qw = el.querySelector(".otoptq"); if (qw && h && h.pricingQuickBarHtml) qw.outerHTML = h.pricingQuickBarHtml(state, f2); return; }
        if (mode === "default") { const pl = state.lmt; seedPrices(); if (lmtTouched && pl > 0) state.lmt = pl; if (state.secType === "OPT" && !(state.lmt > 0)) { const m = optMid(); if (m > 0) state.lmt = m; } }
        else if (mode === "close") enterCloseMode(state.secType === "OPT" ? (optMid() || state.lmt) : 0);
        else if (mode === "oca") enterOcaMode(state.secType === "OPT" ? (optMid() || state.lmt) : state.last, true);
        else if (mode === "roll") enterRollMode(state.secType === "OPT" ? (optMid() || state.lmt) : state.last);
        else if (mode === "none") { if (state.secType === "STK" && !(state.lmt > 0) && state.last > 0) state.lmt = r2(state.last); if (!(state.undTrigPx > 0) && state.last > 0) state.undTrigPx = r2(state.last); }
        render();
      }).catch(() => { if (!destroyed && !quiet && seq === ctxSeq) render(); });
    }

    function condHtml() {
      const condDis = state.type === "OCA";
      const rows = condDis ? "" : state.conds.map((row, i) => {
        const conjSel = i > 0 ? `<select data-f="cconj" data-i="${i}"><option value="and"${row.conj !== "or" ? " selected" : ""}>且</option><option value="or"${row.conj === "or" ? " selected" : ""}>或</option></select>` : "";
        const kindSel = `<select data-f="ck" data-i="${i}">${COND_KINDS.map(([k, l]) => `<option value="${k}"${row.k === k ? " selected" : ""}>${l}</option>`).join("")}</select>`;
        const opSel = row.k === "time" ? "" : `<select data-f="cop" data-i="${i}">${COND_OPS.map(([k, l]) => `<option value="${k}"${row.op === k ? " selected" : ""}>${l}</option>`).join("")}</select>`;
        const valHtml = row.k === "time" ? `<input class="otime" data-f="cv" data-i="${i}" type="datetime-local" value="${esc(row.v || "")}">`
          : `<div class="ostep"><button type="button" data-o="cdec" data-i="${i}">−</button><input class="num" data-f="cv" data-i="${i}" value="${esc(row.k === "vol" ? String(Math.max(0, Math.round(Number(row.v) || 0))) : f2(row.v))}" inputmode="decimal" autocomplete="off"><button type="button" data-o="cinc" data-i="${i}">+</button></div>${(row.k === "pct" || row.k === "margin") ? '<span class="otunit">%</span>' : ""}`;
        return `<div class="otcondrow">${conjSel}${kindSel}${opSel}${valHtml}<button type="button" class="otcrm" data-o="rmcond" data-i="${i}">删除</button></div>`;
      }).join("");
      const opts = !condDis && state.conds.length ? `<div class="otcondopts"><label class="ock"><input type="checkbox" data-f="condCancel"${state.condCancel ? " checked" : ""}>满足撤单</label><label class="ock"><input type="checkbox" data-f="condRth"${state.condIgnoreRth ? " checked" : ""}>含盘外</label></div>` : "";
      return `<div class="otconds">${rows}${opts}<button type="button" class="oadd" data-o="addcond"${condDis ? " disabled" : ""}>＋ 添加</button></div>`;
    }

    function closingDir() {
      const pos = state.position;
      return !!(pos && pos.qty && ((Number(pos.qty) > 0 && state.side === "sell") || (Number(pos.qty) < 0 && state.side === "buy")));
    }

    function seedTpSlField(only) {
      const h = optHelper(), base = refPrice() || (state.secType === "OPT" ? optMid() : state.last);
      const oldTp = state.tpPx, oldSl = state.slPx, oldSlLmt = state.slLmt;
      if (h && h.seedTpSl) h.seedTpSl(state);
      else if (base > 0) {
        if (!only || only === "tp") state.tpPx = Math.max(activeStepSize("tpPx", base), r2(base * (state.side === "buy" ? 1.15 : 0.85)));
        if (!only || only === "sl") state.slPx = Math.max(activeStepSize("slPx", base), r2(base * (state.side === "buy" ? 0.85 : 1.15)));
      }
      if (only === "tp" && oldSl > 0) { state.slPx = oldSl; state.slLmt = oldSlLmt; }
      if (only === "sl" && oldTp > 0) state.tpPx = oldTp;
    }

    function syncNumField(f, val) {
      state[f] = f === "qty" ? Math.max(1, Math.round(val)) : val;
      if (f === "slLmt") state.slLmtTouched = true;
      if (f === "slPx" && !state.slLmtTouched) {
        state.slLmt = state.slPx;
        const lmtIn = el.querySelector("input[data-f='slLmt']");
        if (lmtIn) lmtIn.value = f2(state.slLmt);
      }
    }

    function slLmtInlineHtml(slPxVal, slLmtVal, buyCover) {
      const h = optHelper();
      if (h && h.slLmtInlineHtml) return h.slLmtInlineHtml(state, step, f2, slPxVal, slLmtVal, buyCover);
      return v7() && v7().slLmtInlineHtml ? v7().slLmtInlineHtml(state, step, f2, slPxVal, slLmtVal, buyCover) : "";
    }

    function optionBoxHtml() {
      const h = optHelper();
      if (h && h.optionBoxHtml) return h.optionBoxHtml(state, step, f2, optMid);
      return v7() && v7().optionBoxHtml ? v7().optionBoxHtml(state, step, f2, optMid, h) : "";
    }

    function headerHtml() {
      if (root.dataset.docked === "1" || root.dataset.editableSymbol !== "1") return "";
      const titleName = state.name && state.name !== state.symbol ? state.name : "";
      const pctHtml = state.pct != null && !isNaN(state.pct) ? `<small>${state.pct > 0 ? "+" : ""}${Number(state.pct).toFixed(2)}%</small>` : "";
      const pxTone = cls(state.chg != null ? state.chg : (state.pct != null ? state.pct : 0));
      const closeBtn = root.dataset.drawer === "1" ? `<button type="button" class="otx" data-o="drawerclose" aria-label="关闭">×</button>` : "";
      return `<div class="othead"><div class="othead-l"><input class="otsymin" data-f="symInput" value="${esc(state.symbol)}" placeholder="代码" autocomplete="off"><span class="otname" title="${esc(titleName || state.symbol)}">${esc(titleName)}</span></div><span class="otquote num ${pxTone}"><b>${state.last > 0 ? f2(state.last) : "--"}</b>${pctHtml}</span>${closeBtn}</div>`;
    }

    function html() {
      const buy = state.side === "buy", isFlat = state.intent === "flatten";
      const pos = state.position, h = optHelper(), vh = v7(), avail = availClose();
      const hasPos = !!(pos && Math.abs(Number(pos.qty || 0)) > 0);
      const curPx = state.secType === "OPT" ? (optMid() || state.optLast || 0) : state.last;
      const pnl = pos && curPx > 0 && pos.avg > 0 ? (curPx - pos.avg) * pos.qty * (state.secType === "OPT" ? Number(pos.multiplier || 100) : 1) : (pos ? Number(pos.pnl || 0) : 0);
      const rollBanner = h && h.rollBannerHtml ? h.rollBannerHtml(state) : "";
      const showPos = hasPos && !(root.dataset.docked === "1" && state.secType === "STK");
      const posHtml = showPos
        ? `<div class="otpos"><span>持仓</span><b class="num">${pos.qty}</b><span>· 均价</span><b class="num">${f2(pos.avg)}</b><span>·</span><b class="num otpl ${cls(pnl)}">${fTotalHtml(pnl, true, "", "", true)}</b>${state.secType === "OPT" ? `<span class="otpos-acts"><button type="button" class="otclose" data-o="roll">展期</button></span>` : ""}</div>${rollBanner}`
        : rollBanner;
      const symTag = root.dataset.editableSymbol !== "1" && state.symbol && state.symbol !== initialSymbol ? `<span class="otsymtag">${esc(state.symbol)}</span>` : "";
      const isDesk = typeof document !== "undefined" && document.body && document.body.classList && document.body.classList.contains("desk-body");
      const envTag = !isDesk && state.accountMode !== "live" ? `<span class="otenv paper">模拟盘</span>` : "";
      const rangeBtn = state.secType === "OPT" ? `<button type="button" class="otvbtn${state.rangeOpen ? " on" : ""}" data-o="rangetoggle">区间选权</button>` : "";
      const topBar = headerHtml()
        + `<div class="otbar"><div class="otbar-l">${symTag}<div class="oseg"><button type="button" data-o="sec" data-v="STK" class="${state.secType === "STK" ? "on" : ""}">正股</button><button type="button" data-o="sec" data-v="OPT" class="${state.secType === "OPT" ? "on" : ""}">期权</button></div></div><div class="otbar-r">${envTag}${rangeBtn}<button type="button" class="otvbtn" data-o="openpresets" title="交易默认预设">⚙</button><button type="button" class="otvbtn${state.voiceOpen ? " on" : ""}" data-o="vtoggle" title="语音/口令解析">🎙</button></div></div>`;
      const voiceBar = state.voiceOpen
        ? `<div class="otvoice"><div class="otvrow"><button type="button" class="otvmic${state.voiceRecState === "recording" ? " is-rec" : ""}" data-o="vmic" title="本机 18081 Qwen3-ASR 录音（音频不上云）"${state.voiceRecState === "transcribing" ? " disabled" : ""}>${state.voiceRecState === "recording" ? "■ 完成" : (state.voiceRecState === "transcribing" ? "识别中" : "🎙 说话")}</button><input class="otvin" data-f="voiceText" value="${esc(state.voiceText)}" placeholder="说或输：限价92.5买200股" autocomplete="off"><button type="button" class="otvgo" data-o="vparse">解析</button></div>${state.voiceMsg ? `<div class="otvmsg">${esc(state.voiceMsg)}</div>` : ""}</div>`
        : "";
      const rangeBar = state.rangeOpen && typeof window !== "undefined" && window.DeskRangePricer
        ? `<div class="otrange">${window.DeskRangePricer.inlineCalculatorHtml(state.symbol, state.last, state.rangeDraft || { qty: state.secType === "OPT" ? state.qty : 1 }, { hostId: "ot-range-res", compact: true })}</div>`
        : "";
      const paperErrHtml = state.paperAccountError ? `<div class="otack otack-err">${esc(state.paperAccountError)}</div>` : "";
      const closeBtnHtml = hasPos ? `<button type="button" class="tclose${state.open && isFlat ? " on" : ""}" data-o="close">平仓</button>` : "";
      const btns = `<div class="trade${state.open ? " sel" : ""}"><button type="button" class="tbuy${state.open && !isFlat && buy ? " on" : ""}" data-o="side" data-v="buy">买入</button><button type="button" class="tsell${state.open && !isFlat && !buy ? " on" : ""}" data-o="side" data-v="sell">卖出</button>${closeBtnHtml}</div>`;
      const ordSec = (root.dataset.docked !== "1" && vh && vh.openOrdersSectionHtml) ? vh.openOrdersSectionHtml(state, f2) : "";
      const row = (l, c) => `<div class="otr"><label>${l}</label><div class="otc">${c}</div></div>`;
      if (!state.open) return topBar + paperErrHtml + voiceBar + rangeBar + posHtml + btns + ordSec;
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
        ? `<div class="otqty-lock num"><span>${state.qty}</span><small>已锁全部持仓 · 提交自动全撤挂单</small><input type="hidden" data-f="qty" value="${state.qty}"></div>`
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
      const wiDis = !!(state.readonly || state.tradingEnabled === false || state.paperAccountError);
      const subDis = !!state.paperAccountError;
      f += `<div class="otacts"><button type="button" class="otprev" data-o="preview"${wiDis ? ' disabled title="需开启交易开关且通过账号门禁才可调用券商试算"' : ' title="不真实发单：调用 IBKR What-If 接口预估保证金与佣金变化"'}>试算</button><button type="button" class="otsub ${buy ? "tbuy" : "tsell"}" data-o="submit"${subDis ? " disabled" : ""}>${subDis ? "纸盘隔离阻断" : "提交"}</button></div>`;
      return topBar + paperErrHtml + voiceBar + rangeBar + posHtml + btns + `<div class="otf">${f}</div>` + ordSec;
    }

    function live() {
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

    function render() {
      if (destroyed) return;
      el.innerHTML = html();
      if (state.rangeOpen && state.rangeResult && typeof window !== "undefined" && window.DeskRangePricer) {
        const rHost = el.querySelector("#ot-range-res");
        if (rHost) window.DeskRangePricer.renderInto(rHost, state.rangeResult);
      }
      live();
      syncPollers();
    }

    function dispatchModalPreview(sheet, frozenPayload, opts) {
      const handler = (typeof window !== "undefined" && window.OrderHub && window.OrderHub.openPreview) || (typeof window !== "undefined" && window.OrderModal && window.OrderModal.openPreview) || null;
      if (!handler) { toast("预览弹窗尚未就绪", "error"); return; }
      handler({
        sheet, payload: frozenPayload, previewId: (frozenPayload && frozenPayload.preview_id) || state.previewId || "",
        aiInitiated: !!(opts && opts.aiInitiated), previewMode: !!(opts && opts.previewMode),
        readonly: !!(state.readonly || state.tradingEnabled === false || state.canTransmit === false),
        accountMode: state.accountMode, accountModeZh: state.accountModeZh, paperAccountError: state.paperAccountError,
        onDone: (out) => {
          invalidatePreview();
          if (out && out.placed && state.roll && state.roll.active) {
            if (state.roll.step === 1) { Object.assign(state.roll, { step: 2, leg1DraftId: String(out.draft_id || ""), leg1OrderId: Number(out.order_id || 0), leg1Qty: Number(frozenPayload.qty || state.qty || 1), leg1Filled: 0 }); refreshRollFill(); }
            else if (state.roll.step === 2 && frozenPayload.intent === "open") state.roll = null;
          }
          if (typeof window !== "undefined" && window.DeskPanel && window.DeskPanel.onTicketCommitted) window.DeskPanel.onTicketCommitted(state.symbol);
          loadContext({ seedMode: "none" });
        },
      });
    }

    async function onPreviewOrSubmit(mode) {
      if (state.busy || destroyed) return;
      if (mode !== "preview" && state.roll && state.roll.active && state.roll.step === 2 && state.intent === "open") {
        if (Number(state.roll.leg1Filled || 0) <= 0) { toast("展期第 1 腿尚未成交，暂不允许提交第 2 腿"); return; }
        if (Number(state.qty || 0) > Number(state.roll.leg1Filled || 0)) { state.qty = Number(state.roll.leg1Filled); render(); toast("展期第 2 腿数量不得超过第 1 腿实际成交数量"); return; }
      }
      const myEpoch = formEpoch, mySym = state.symbol;
      state.busy = true;
      try {
        const bodyPayload = payload();
        const out = await post("/api/order-ticket/preview", bodyPayload);
        if (destroyed || myEpoch !== formEpoch || state.symbol !== mySym) return;
        if (!out.ok || !out.sheet) { toast(out.message || "无法生成下单预览", "error"); return; }
        state.previewId = String(out.preview_id || "");
        const frozen = Object.assign({}, out.canonical_payload || bodyPayload, state.previewId ? { preview_id: state.previewId } : {});
        dispatchModalPreview(out.sheet, frozen, { previewMode: mode === "preview", aiInitiated: false });
      } catch (_err) { if (myEpoch === formEpoch && state.symbol === mySym) toast("预览失败", "error"); }
      finally { if (myEpoch === formEpoch) state.busy = false; }
    }

    async function onVoiceParse() {
      const text = (state.voiceText || "").trim();
      if (!text || state.busy || destroyed) return;
      state.busy = true; state.voiceMsg = ""; render();
      try {
        const out = await post("/api/voice-order/parse", { text, symbol: state.symbol });
        if (destroyed) return;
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

    function onMaxQty() {
      if (v7() && v7().runMaxQtyRequest) v7().runMaxQtyRequest({ state, post, refPrice, render, invalidatePreview, toast, isDestroyed: () => destroyed, bumpEpoch: () => ++formEpoch, getEpoch: () => formEpoch });
    }

    function onOpenOrderAction(kind, idxOrKey) {
      if (v7() && v7().dispatchOpenOrderAction) v7().dispatchOpenOrderAction(state, kind, idxOrKey, () => loadContext({ seedMode: "none" }));
    }

    function switchSymbol(rawSym) {
      const nextSym = String(rawSym || "").trim().toUpperCase();
      if (!nextSym || nextSym === state.symbol) return;
      formEpoch += 1; state.busy = false; lmtTouched = false; invalidatePreview();
      state.symbol = nextSym; state.optExpiry = ""; state.optStrike = 0; state.optConId = 0;
      state.openOrders = []; state.maxActive = false; state.maxBusy = false; state.maxHint = ""; state.maxCache = null;
      state.rangeDraft = null; state.rangeResult = null;
      clearSymbolQuotes(); notifySymbolChange(state.symbol);
      loadContext({ seedMode: "default" });
      if (state.secType === "OPT") loadOptionChain("", { seedMode: "default" });
    }

    function selectContract(spec) {
      if (!spec || !spec.symbol || destroyed) return;
      const nextSym = String(spec.symbol).trim().toUpperCase();
      const nextSec = String(spec.secType || "STK").toUpperCase() === "OPT" ? "OPT" : "STK";
      const action = String(spec.action || "row").toLowerCase();
      const symChanged = nextSym !== state.symbol;
      formEpoch += 1; state.busy = false; lmtTouched = Number(spec.limitPrice || 0) > 0; invalidatePreview();
      Object.assign(state, { symbol: nextSym, secType: nextSec, open: true, maxActive: false, maxBusy: false, maxHint: "", maxCache: null, voiceMsg: "", voiceSource: "ticket", utterance: "" });
      if (symChanged) { state.rangeDraft = null; state.rangeResult = null; clearSymbolQuotes(); }
      if (spec.seedQuote && typeof spec.seedQuote === "object") {
        const sq = spec.seedQuote;
        if (Number(sq.last) > 0) state.last = r2(sq.last); if (Number(sq.bid) > 0) state.bid = r2(sq.bid); if (Number(sq.ask) > 0) state.ask = r2(sq.ask);
        if (sq.chg != null && !isNaN(Number(sq.chg))) state.chg = Number(sq.chg); if (sq.pct != null && !isNaN(Number(sq.pct))) state.pct = Number(sq.pct);
      }
      if (spec.undTrigOn && Number(spec.undTrigPx || 0) > 0) Object.assign(state, { undTrigOn: true, undTrigOp: spec.undTrigOp === "le" ? "le" : "ge", undTrigPx: r2(Number(spec.undTrigPx)) });
      if (spec.tp && Number(spec.tpPx || 0) > 0) Object.assign(state, { tp: true, tpPx: r2(Number(spec.tpPx)), tpslOpen: true });
      if (spec.sl && Number(spec.slPx || 0) > 0) Object.assign(state, { sl: true, slPx: r2(Number(spec.slPx)), slLmt: r2(Number(spec.slLmt || spec.slPx)), tpslOpen: true });
      if (spec.name) state.name = String(spec.name);
      state.position = spec.position ? { qty: Number(spec.position.qty || 0), avg: Number(spec.position.avg || 0), pnl: Number(spec.position.pnl || 0), sec_type: nextSec, multiplier: Number(spec.position.multiplier || (nextSec === "OPT" ? 100 : 1)) } : null;
      const mktPx = Number(spec.marketPrice || 0);
      if (nextSec === "OPT") {
        const nextStrike = Number(spec.strike || 0);
        Object.assign(state, { optExpiry: normExpiry(spec.expiry), optStrike: nextStrike, optRight: normRight(spec.right), optConId: Number(spec.conId || spec.con_id || 0), optChainOpen: !(nextStrike > 0), rth: false });
        if (spec.optQuote && typeof spec.optQuote === "object") {
          Object.assign(state, { optBid: Number(spec.optQuote.bid || 0), optAsk: Number(spec.optQuote.ask || 0), optLast: Number(spec.optQuote.last || 0), optClose: Number(spec.optQuote.close || 0), optModelPx: Number(spec.optQuote.model_px || 0), optQuoteStatus: String(spec.optQuote.quote_status || ""), optDelta: spec.optQuote.delta != null ? spec.optQuote.delta : null, optIv: spec.optQuote.iv != null ? spec.optQuote.iv : null });
        }
        const optInitPx = Number(spec.limitPrice || mktPx || 0);
        if (optInitPx > 0) { state.optLast = mktPx > 0 ? r2(mktPx) : state.optLast; state.lmt = r2(optInitPx); }
        else { state.lmt = 0; }
        if (!OPT_ALLOWED[state.type]) state.type = "LMT";
      } else {
        Object.assign(state, { optStrike: 0, optConId: 0, optChainOpen: false, undTrigOn: false, rangeOpen: false });
        const stkInitPx = Number(spec.limitPrice || mktPx || 0);
        if (mktPx > 0) state.last = r2(mktPx);
        if (stkInitPx > 0) state.lmt = r2(stkInitPx);
        else if (state.last > 0) state.lmt = r2(state.last);
      }
      let seedMode = "default";
      const defQty = Number((state.presets[nextSec] && state.presets[nextSec].default_qty) || (nextSec === "OPT" ? 1 : 100));
      if (action === "close") { enterCloseMode(Number(spec.limitPrice || mktPx || 0)); seedMode = "close"; }
      else if (action === "oca") { enterOcaMode(Number(spec.limitPrice || mktPx || 0)); seedMode = "oca"; }
      else if (action === "roll") { enterRollMode(Number(spec.limitPrice || mktPx || 0)); seedMode = "roll"; }
      else {
        state.intent = "open";
        applyPresetForSec(nextSec, true);
        if (state.type === "OCA") state.type = "LMT";
        state.side = action === "sell" ? "sell" : "buy";
        state.qty = Number(spec.qty || 0) > 0 ? Math.max(1, Math.round(Number(spec.qty))) : defQty;
        seedMode = Number(spec.limitPrice || 0) > 0 || (mktPx > 0 && nextSec === "OPT") ? "none" : "default";
      }
      notifySymbolChange(state.symbol);
      render();
      loadContext({ seedMode });
      if (nextSec === "OPT" && (!(state.optStrike > 0) || !optHelper())) loadOptionChain(state.optExpiry, { seedMode: state.optStrike > 0 ? seedMode : "none" });
    }

    el.addEventListener("click", (e) => {
      const rpRun = e.target.closest("[data-rp-run]");
      if (rpRun && typeof window !== "undefined" && window.DeskRangePricer) {
        const calcBox = rpRun.closest("[data-rp-calc]");
        syncRangeDraftFrom(calcBox);
        rpRun.disabled = true;
        window.DeskRangePricer.requestRangePricer(window.DeskRangePricer.readCalculatorParams(calcBox, state.symbol))
          .then((res) => { rpRun.disabled = false; state.rangeResult = res; render(); }).catch(() => { rpRun.disabled = false; });
        return;
      }
      const b = e.target.closest("[data-o]");
      if (!b || b.disabled) return;
      const k = b.dataset.o;
      if (k === "drawerclose") {
        if (typeof CustomEvent === "function" && root.dispatchEvent) try { root.dispatchEvent(new CustomEvent("ot:drawerclose", { bubbles: true })); } catch (_e) {}
        if (typeof window !== "undefined" && window.OrderHub && window.OrderHub.closeGlobalDrawer) window.OrderHub.closeGlobalDrawer();
        return;
      }
      if (k === "qmax") { onMaxQty(); return; }
      if (k === "ordamend" || k === "ordcancel") { onOpenOrderAction(k, b.dataset.ordKey || b.dataset.idx); return; }
      if (k === "aprio") { state.adaptivePriority = b.dataset.v || "Normal"; invalidatePreview(); render(); return; }
      if (k === "sec") {
        formEpoch += 1; invalidatePreview();
        const next = b.dataset.v === "OPT" ? "OPT" : "STK";
        if (state.secType !== next) {
          state.secType = next; state.open = true; state.maxActive = false; state.maxBusy = false; state.maxHint = ""; state.maxCache = null; applyPresetForSec(next, true);
          if (next === "OPT") {
            state.rth = false; if (state.tif === "OPG") state.tif = "DAY";
            if (!OPT_ALLOWED[state.type]) state.type = "LMT";
            loadContext({ seedMode: "default" });
            if (!(state.optStrike > 0)) { state.optChainOpen = true; loadOptionChain(state.optExpiry, { seedMode: "none" }); }
            return;
          } else { stopTimers(); state.undTrigOn = false; state.rangeOpen = false; }
          loadContext({ seedMode: "default" }); return;
        }
      } else if (k === "openwidechain") {
        const sym = state.symbol, exp = state.optExpiry, st = state.optStrike;
        if (root.dataset.drawer === "1" && root.dataset.docked !== "1" && typeof window !== "undefined" && window.OrderHub && window.OrderHub.closeGlobalDrawer) {
          window.OrderHub.closeGlobalDrawer();
        }
        if (typeof window !== "undefined" && window.DeskOptions && window.DeskOptions.openStockChain) {
          window.DeskOptions.openStockChain(sym, { expiry: exp, centerStrike: st });
        }
        return;
      } else if (k === "openpresets") {
        if (root.dataset.drawer === "1" && typeof window !== "undefined" && window.OrderHub && window.OrderHub.closeGlobalDrawer) window.OrderHub.closeGlobalDrawer();
        if (typeof location !== "undefined") location.hash = "status";
        setTimeout(() => { const box = typeof document !== "undefined" && document.getElementById("order-presets-box"); if (box && box.scrollIntoView) box.scrollIntoView({ behavior: "smooth", block: "center" }); }, 60);
        return;
      } else if (k === "pickcon") { state.optConId = Number(b.dataset.cid || 0); state.optAmbiguous = false; scheduleContext({ seedMode: "default" }, 500); return; }
      else if (k === "optrefresh") { if (ctxDebounceTimer) { clearTimeout(ctxDebounceTimer); ctxDebounceTimer = null; } loadContext({ seedMode: "none", quiet: true }); return; }
      else if (k === "rangetoggle") state.rangeOpen = !state.rangeOpen;
      else if (k === "vtoggle") { state.voiceOpen = !state.voiceOpen; }
      else if (k === "vmic") {
        if (typeof window !== "undefined" && window.VoicePTT && window.VoicePTT.toggleTicketRecord) window.VoicePTT.toggleTicketRecord({ symbol: state.symbol, getEpoch: () => formEpoch, onStateChange: (st) => { state.voiceRecState = st; if (st === "recording") state.voiceMsg = "正在本机录音，说完点「■ 完成」..."; render(); }, onTranscribed: (txt) => { state.voiceText = txt; state.voiceMsg = ""; render(); onVoiceParse(); }, onError: (msg) => { state.voiceMsg = msg; render(); } }); else { state.voiceMsg = "本机录音模块未加载"; render(); }
        return;
      }
      else if (k === "vparse") { onVoiceParse(); return; }
      else if (k === "optchain") {
        state.optChainOpen = !state.optChainOpen;
        if (state.optChainOpen && (!state.optRows.length || !state.optExpirations.length)) { loadOptionChain(state.optExpiry, { seedMode: "none" }); return; }
      } else if (k === "pickopt") {
        const st = Number(b.dataset.st || 0), r = b.dataset.r === "P" ? "P" : "C";
        const row = state.optRows.find((x) => Math.abs(x.strike - st) < 1e-4);
        const leg = row ? (r === "C" ? row.call : row.put) : {};
        Object.assign(state, { optStrike: st, optRight: r, optBid: Number((leg && leg.bid) || 0), optAsk: Number((leg && leg.ask) || 0), optLast: Number((leg && leg.last) || 0), optIv: leg && leg.iv != null ? leg.iv : null, optDelta: leg && leg.delta != null ? leg.delta : null });
        const mid = optMid(); if (mid > 0) { if (state.type === "OCA") seedOcaPrices(mid); else state.lmt = mid; }
        scheduleContext({ seedMode: "none" }, 500);
      } else if (k === "pxbid" && state.optBid > 0) state.lmt = r2(state.optBid);
      else if (k === "pxask" && state.optAsk > 0) state.lmt = r2(state.optAsk);
      else if (k === "pxmid" && state.optBid > 0 && state.optAsk > 0) state.lmt = r2((state.optBid + state.optAsk) / 2);
      else if ((k === "pxmidm1" || k === "pxmidp1") && state.optBid > 0 && state.optAsk > 0) {
        const m = r2((state.optBid + state.optAsk) / 2), sz = activeStepSize("lmt", m), delta = k === "pxmidp1" ? sz : -sz;
        state.lmt = optHelper() ? optHelper().roundOptionPrice(m + delta, sz) : Math.max(sz, r2(m + delta));
      } else if (k === "pxnat") { const nat = state.side === "buy" ? state.optAsk : state.optBid; if (nat > 0) state.lmt = r2(nat); }
      else if (k === "stkbid" && state.bid > 0) { state.lmt = r2(state.bid); lmtTouched = true; if (state.maxActive && v7()) v7().recalcMaxFromPrice(state, refPrice()); }
      else if (k === "stkask" && state.ask > 0) { state.lmt = r2(state.ask); lmtTouched = true; if (state.maxActive && v7()) v7().recalcMaxFromPrice(state, refPrice()); }
      else if (k === "stklast" && state.last > 0) { state.lmt = r2(state.last); lmtTouched = true; if (state.maxActive && v7()) v7().recalcMaxFromPrice(state, refPrice()); }
      else if (k === "stkmid" && state.bid > 0 && state.ask > 0) { state.lmt = r2((state.bid + state.ask) / 2); lmtTouched = true; if (state.maxActive && v7()) v7().recalcMaxFromPrice(state, refPrice()); }
      else if (k === "qset") { formEpoch += 1; state.maxActive = false; state.maxBusy = false; state.maxHint = ""; state.qty = Math.max(1, Math.round(Number(b.dataset.q || 1))); }
      else if (k === "side") {
        if (state.open && state.side === b.dataset.v && state.type !== "OCA" && state.intent === "open") return;
        const wasFlat = state.intent === "flatten";
        formEpoch += 1;
        Object.assign(state, { open: true, intent: "open", side: b.dataset.v, maxActive: false, maxBusy: false, maxHint: "", maxCache: null, tp: false, sl: false, tpslOpen: false, slLmtEdit: false });
        if (wasFlat) {
          state.qty = Number((state.presets[state.secType] && state.presets[state.secType].default_qty) || (state.secType === "OPT" ? 1 : 100));
          state.pma = !(state.presets[state.secType] && state.presets[state.secType].use_price_mgmt_algo === false);
        }
        if (state.type === "OCA") state.type = "LMT";
        const sr = state.secType === "OPT" ? (optMid() || state.lmt || 0) : (state.last || state.lmt || 0);
        if (sr > 0) state.stp = Math.max(activeStepSize("stp", sr), r2(sr * (state.side === "buy" ? 1.02 : 0.98)));
      } else if (k === "close" && state.position) enterCloseMode(state.secType === "OPT" ? (optMid() || state.lmt) : 0, false);
      else if (k === "oca" && state.position) enterOcaMode(state.secType === "OPT" ? (optMid() || state.lmt) : state.last);
      else if (k === "roll" && state.secType === "OPT" && state.position) enterRollMode(optMid() || state.lmt);
      else if (k === "rollcancel") state.roll = null;
      else if (k === "rollcheck") { refreshRollFill(); return; }
      else if (k === "rollstep2" && state.roll && state.roll.active && state.roll.leg1Filled > 0) {
        Object.assign(state, { open: true, intent: "open", type: "LMT", side: state.roll.openSide || "buy", qty: Math.max(1, Math.min(Number(state.roll.leg1Filled), Number(state.roll.leg1Qty || state.roll.leg1Filled))), optStrike: 0, optConId: 0, lmt: 0 });
      } else if (k === "tmode") state.trailMode = b.dataset.v === "amt" ? "amt" : "pct";
      else if (k === "dec" || k === "inc") {
        const f = b.dataset.f, d = k === "inc" ? 1 : -1;
        if (f === "qty") {
          formEpoch += 1; state.maxActive = false; state.maxBusy = false; state.maxHint = "";
          if (state.secType === "STK") state.qty = d > 0 ? (state.qty < 50 ? 50 : state.qty + 50) : (state.qty <= 50 ? 1 : state.qty - 50);
          else state.qty = Math.max(1, state.qty + d);
        } else {
          const sz = activeStepSize(f, state[f]);
          state[f] = Math.max(sz, r2((state[f] || 0) + d * sz));
          if (f === "slLmt") state.slLmtTouched = true;
          if (f === "slPx" && !state.slLmtTouched) state.slLmt = state.slPx;
          if (f === "lmt") lmtTouched = true;
          if ((f === "lmt" || f === "stp") && state.maxActive && v7()) v7().recalcMaxFromPrice(state, refPrice());
        }
      } else if (k === "tpslToggle") {
        if (state.type === "OCA") Object.assign(state, { type: "LMT", intent: closingDir() ? "close" : "open", tpslOpen: false, slLmtEdit: false });
        else if (closingDir() && availClose() > 0) enterOcaMode(state.secType === "OPT" ? (optMid() || state.lmt) : state.last, false);
        else {
          const on = !(state.tpslOpen || state.tp || state.sl);
          Object.assign(state, { tpslOpen: on, tp: on, sl: on });
          if (!on) state.slLmtEdit = false;
          else {
            if (state.tif === "IOC" || state.tif === "OPG") state.tif = "DAY";
            seedTpSlField(null);
            const sp = Number(state.slPx || 0);
            if (sp > 0) state.slLmt = Math.max(activeStepSize("slLmt", sp), r2(sp * (state.side !== "buy" ? 1.005 : 0.995)));
            state.slLmtTouched = false;
          }
        }
      } else if (k === "togglesllmt") state.slLmtEdit = !state.slLmtEdit;
      else if (k === "slbuf") {
        const sp = Number(state.slPx || 0), pct = Number(b.dataset.v || 0), buyCov = state.type === "OCA" ? !!(state.position && Number(state.position.qty) < 0) : state.side !== "buy";
        if (sp > 0) { const sz = activeStepSize("slLmt", sp); state.slLmt = pct === 0 ? sp : Math.max(sz, r2(sp * (1 + (buyCov ? 1 : -1) * (pct / 100)))); state.slLmtTouched = true; }
      } else if (k === "adv") {
        if (state.type === "OCA") Object.assign(state, { type: "LMT", intent: closingDir() ? "close" : "open", tpslOpen: false, slLmtEdit: false, adv: true });
        else state.adv = !state.adv;
      } else if (k === "addcond" && state.type !== "OCA") {
        const px = r2(state.last || state.lmt || 0);
        state.conds.push({ k: "px", op: "ge", v: px > 0 ? px : 0, conj: "and" });
        if (state.tif === "IOC" || state.tif === "OPG") state.tif = "DAY";
      }
      else if (k === "rmcond") state.conds.splice(Number(b.dataset.i), 1);
      else if (k === "cinc" || k === "cdec") {
        const row = state.conds[Number(b.dataset.i)];
        if (!row || row.k === "time") return;
        const dir = k === "cinc" ? 1 : -1;
        if (row.k === "vol") row.v = Math.max(0, Math.round(Number(row.v) || 0) + dir * 100);
        else row.v = Math.max(row.k === "pct" ? -100 : 0.01, r2((Number(row.v) || 0) + dir * 0.01));
      } else if (k === "preview" || k === "submit") { onPreviewOrSubmit(k); return; }
      invalidatePreview();
      render();
    });

    el.addEventListener("keydown", (e) => {
      if (e.isComposing || e.keyCode === 229 || e.key !== "Enter") return;
      const t = e.target, f = t && t.dataset ? t.dataset.f : "";
      if (f === "symInput") { e.preventDefault(); switchSymbol(t.value); }
      else if (f === "voiceText") { e.preventDefault(); state.voiceText = t.value; onVoiceParse(); }
    });

    el.addEventListener("input", (e) => {
      syncRangeDraftFrom(e.target);
      const t = e.target, f = t.dataset.f;
      if (!f || t.type === "checkbox" || t.tagName === "SELECT") return;
      if (f === "voiceText") { state.voiceText = t.value; return; }
      if (f === "symInput") return;
      invalidatePreview();
      if (f === "gtd") { state.gtd = t.value; return; }
      if (f === "cv") {
        const row = state.conds[Number(t.dataset.i)]; if (!row) return;
        if (row.k === "time") { row.v = t.value; return; }
        const n = parseFloat(t.value); if (isNaN(n)) return;
        row.v = row.k === "vol" ? Math.max(0, Math.round(n)) : n; return;
      }
      const n = parseFloat(t.value);
      if (isNaN(n)) return;
      if (f === "qty") { formEpoch += 1; state.maxActive = false; state.maxBusy = false; state.maxHint = ""; }
      if (f === "lmt") lmtTouched = true;
      syncNumField(f, n);
      if ((f === "lmt" || f === "stp") && state.maxActive && v7() && v7().recalcMaxFromPrice(state, refPrice())) {
        const qIn = el.querySelector("input[data-f='qty']");
        if (qIn) qIn.value = String(state.qty);
      }
      live();
    });

    el.addEventListener("change", (e) => {
      syncRangeDraftFrom(e.target);
      const t = e.target, f = t.dataset.f;
      if (!f) return;
      if (f === "symInput") { switchSymbol(t.value); return; }
      invalidatePreview();
      if (f === "optExpiry") { state.optExpiry = t.value; state.optChainOpen = true; loadOptionChain(state.optExpiry, { seedMode: "none" }); return; }
      if (f === "undTrigOn") { state.undTrigOn = state.type === "OCA" ? false : t.checked; if (state.undTrigOn && !state.undTrigPx) state.undTrigPx = r2(state.last || 0); render(); return; }
      if (f === "ocaTp" || f === "ocaSl") {
        if (!t.checked && !state[f === "ocaTp" ? "ocaSl" : "ocaTp"]) { render(); return; }
        state[f] = t.checked; render(); return;
      }
      if (f === "ocaUndOn") {
        state.ocaUndOn = t.checked;
        if (t.checked && state.last > 0) {
          const isCall = state.optRight !== "P";
          if (!(state.ocaTpUndPx > 0)) state.ocaTpUndPx = r2(state.last * (isCall ? 1.02 : 0.98));
          if (!(state.ocaSlUndPx > 0)) state.ocaSlUndPx = r2(state.last * (isCall ? 0.98 : 1.02));
        }
        render(); return;
      }
      if (f === "ocaSlType") { state.ocaSlType = t.value === "LMT" ? "LMT" : "STP LMT"; render(); return; }
      if (f === "undTrigOp") { state.undTrigOp = t.value === "ge" ? "ge" : "le"; return; }
      if (f === "condCancel") { state.condCancel = t.checked; return; }
      if (f === "condRth") { state.condIgnoreRth = t.checked; return; }
      if (f === "childRth") { state.childRth = t.checked; return; }
      if (f === "tif") {
        state.tif = String(t.value || "DAY").toUpperCase();
        if (state.tif === "IOC" || state.tif === "OPG") { state.rth = false; state.tp = false; state.sl = false; state.tpslOpen = false; }
        if (state.tif === "GTD" && !state.gtd) state.gtd = defaultTime();
        render(); return;
      }
      if (f === "rth") { state.rth = !!t.checked; if (state.rth && state.algoStrategy === "Adaptive") state.algoStrategy = ""; render(); return; }
      if (f === "pma") { state.pma = !!t.checked; render(); return; }
      if (f === "tifSession") {
        const [nextTif, nextSess] = String(t.value || "DAY_RTH").split("_");
        state.tif = nextTif || "DAY";
        state.rth = state.tif !== "IOC" && nextSess === "EXT" && state.secType === "STK";
        if (state.tif === "GTD" && !state.gtd) state.gtd = defaultTime();
        render(); return;
      }
      if (f === "type") {
        if (t.value === "ADAPTIVE_LMT") {
          Object.assign(state, { type: "LMT", algoStrategy: "Adaptive", adaptivePriority: state.adaptivePriority || "Normal", rth: false, tp: false, sl: false, tpslOpen: false, adv: false, conds: [] });
          if (state.intent === "oca_tp_sl") state.intent = "open";
          if (state.tif === "IOC" || state.tif === "OPG") state.tif = "DAY";
          render(); return;
        }
        const picked = state.types.find((row) => row.code === t.value);
        if (!picked || !picked.enabled) { render(); return; }
        state.algoStrategy = "";
        if (t.value === "OCA") { enterOcaMode(state.secType === "OPT" ? (optMid() || state.lmt) : state.last); render(); return; }
        const wasRthCapable = ["LMT", "STP LMT", "OCA"].includes(state.type);
        state.type = t.value; if (state.intent === "oca_tp_sl") state.intent = "open";
        if (state.type !== "LMT") { state.tp = false; state.sl = false; state.tpslOpen = false; }
        if (["STP", "STP LMT", "LIT", "MIT", "TRAIL", "TRAIL LIMIT", "MOC", "LOC"].includes(state.type) && (state.tif === "IOC" || state.tif === "OPG")) state.tif = "DAY";
        if (state.secType !== "STK" || !["LMT", "STP LMT"].includes(state.type)) state.rth = false;
        else if (!wasRthCapable && state.tif !== "IOC" && state.tif !== "OPG") state.rth = true;
        if (state.type === "STP LMT") {
          if (state.side === "buy" && state.lmt < state.stp) state.lmt = state.stp;
          if (state.side === "sell" && state.lmt > state.stp) state.lmt = state.stp;
        }
        render(); return;
      }
      if (f === "sl") state.slLmtTouched = false;
      if (f === "tp" || f === "sl") {
        state[f] = t.checked;
        if (t.checked && (state.tif === "IOC" || state.tif === "OPG")) state.tif = "DAY";
        if (t.checked) seedTpSlField(f);
        render(); return;
      }
      if (f === "cconj") { const row = state.conds[Number(t.dataset.i)]; if (row) row.conj = t.value === "or" ? "or" : "and"; return; }
      if (f === "ck" || f === "cop") {
        const row = state.conds[Number(t.dataset.i)]; if (!row) return;
        if (f === "cop") { row.op = t.value === "le" ? "le" : "ge"; return; }
        row.k = COND_KINDS.some(([k]) => k === t.value) ? t.value : "px"; row.op = "ge";
        row.v = row.k === "px" ? r2(state.last || state.lmt || 0) : (row.k === "pct" ? 1 : (row.k === "vol" ? 1000 : (row.k === "margin" ? 10 : defaultTime())));
        render(); return;
      }
      if (f === "cv") {
        const row = state.conds[Number(t.dataset.i)]; if (!row) return;
        if (row.k === "time") { row.v = t.value; return; }
        const n = parseFloat(t.value); if (isNaN(n)) return;
        row.v = row.k === "vol" ? Math.max(0, Math.round(n)) : r2(n);
        t.value = row.k === "vol" ? String(row.v) : f2(row.v); return;
      }
      if (t.tagName === "INPUT" && f !== "voiceText" && f !== "gtd" && f !== "qtyUsd") {
        const n = parseFloat(t.value); if (!isNaN(n)) syncNumField(f, f === "qty" ? n : r2(n)); else syncNumField(f, state[f]);
        t.value = f === "qty" ? state[f] : f2(state[f]);
        live();
      }
    });

    const setPaused = (p) => { const next = !!p; if (paused === next) return; paused = next; if (paused) { formEpoch += 1; state.busy = false; invalidatePreview(); syncPollers(); } else { syncPollers(); loadContext({ seedMode: "none" }); } };
    const setLimitPrice = (px) => { const v = r2(px); if (!(v > 0)) return; state.open = true; state.lmt = v; lmtTouched = true; if (state.maxActive && v7()) v7().recalcMaxFromPrice(state, refPrice()); invalidatePreview(); render(); };
    const api = { owner, selectContract, applyCanonicalPayload, refresh: () => loadContext({ seedMode: "none" }), destroy, setPaused, setLimitPrice, getState: () => Object.assign({}, state), _root: root };
    root._orderTicket = api;
    loadPresets();
    if (!mountOpts || !mountOpts.deferSeed) loadContext({ seedMode: "default" });
    render();
    return api;
  }

  function boot() { if (typeof document !== "undefined" && document.querySelectorAll) document.querySelectorAll("[data-order-ticket]").forEach(mount); }
  if (typeof document !== "undefined") { if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot(); }
  if (typeof window !== "undefined") {
    window.IbkrOrderTicket = { mount, get: (node) => (node && node._orderTicket) || null, destroy: (node) => { if (node && node._orderTicket && node._orderTicket.destroy) node._orderTicket.destroy(); }, setPresetsCache: (p) => { cachedPresets = p ? JSON.parse(JSON.stringify(p)) : null; } };
  }
})();
