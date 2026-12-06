/* 详情栏与右侧上下文抽屉统一交易票据（二期：直连 API · 全系条件单 · 持仓 OCA · 单腿期权与正股触发 · 语音下单）。
 * 挂到 [data-order-ticket]。确认之后才 POST /api/order-ticket/commit。 */
(function () {
  const r2 = (v) => Math.round(Number(v) * 100) / 100;
  const f2 = (v) => (v == null || isNaN(v) ? "--" : Number(v).toFixed(2));
  const fMoney = (v) => (v == null || isNaN(v) ? "--" : Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
  const cls = (v) => (v > 0 ? "up" : v < 0 ? "down" : "");

  function step(f, v) {
    return `<div class="ostep"><button type="button" data-o="dec" data-f="${f}">−</button><input class="num" data-f="${f}" value="${v}" inputmode="decimal" autocomplete="off"><button type="button" data-o="inc" data-f="${f}">+</button></div>`;
  }
  function optHelper() {
    return typeof window !== "undefined" ? window.IbkrOptionTicket || null : null;
  }
  function esc(s) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(s);
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  const COND_KINDS = [
    ["px", "价格"],
    ["pct", "涨跌幅"],
    ["vol", "成交量"],
    ["time", "时间"],
    ["margin", "保证金"],
  ];
  const COND_OPS = [
    ["ge", "≥"],
    ["le", "≤"],
  ];
  function defaultTime() {
    const d = new Date();
    d.setMinutes(0, 0, 0);
    const pad = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  }
  function csrfToken() {
    if (typeof document === "undefined" || !document.querySelector) return "";
    const meta = document.querySelector('meta[name="ibkr-csrf"]');
    return meta && meta.getAttribute ? String(meta.getAttribute("content") || "") : "";
  }

  function normExpiry(raw) {
    return String(raw || "").replace(/-/g, "").trim();
  }
  function normRight(raw) {
    const t = String(raw || "").trim().toUpperCase();
    return t.startsWith("P") ? "P" : "C";
  }

  function syncPanelSnapshot() {
    if (typeof window === "undefined") return;
    if (window.DeskBooks && typeof window.DeskBooks.refreshSnapshot === "function") {
      window.DeskBooks.refreshSnapshot();
      return;
    }
    if (typeof fetch !== "function") return;
    fetch("/api/snapshot", { credentials: "same-origin" })
      .then((res) => (res && res.ok ? res.json() : null))
      .then((snap) => {
        if (!snap || (!Array.isArray(snap.open_orders) && !Array.isArray(snap.positions))) return;
        if (window.PanelRender && window.PanelRender.apply) window.PanelRender.apply(snap);
        if (window.DeskBooks && window.DeskBooks.apply) window.DeskBooks.apply(snap);
        if (window.DeskPanel && window.DeskPanel.onSnapshot) window.DeskPanel.onSnapshot(snap);
      })
      .catch(() => {});
  }

  function mount(root) {
    if (!root) return null;
    if (root._orderTicket) return root._orderTicket;
    const initialSymbol = (root.dataset.symbol || "").toUpperCase();
    const el = document.createElement("div");
    el.className = "ot";
    root.appendChild(el);
    const state = {
      symbol: initialSymbol,
      name: initialSymbol,
      secType: "STK",
      last: 0,
      bid: 0,
      ask: 0,
      chg: null,
      pct: null,
      position: null,
      types: [],
      tifs: [],
      open: false,
      side: "buy",
      intent: "open",
      qty: 100,
      type: "LMT",
      lmt: 0,
      stp: 0,
      trailMode: "pct",
      trailVal: 2,
      lmtOffset: 0.05,
      tif: "DAY",
      gtd: "",
      rth: false,
      adv: false,
      tp: false,
      tpPx: 0,
      sl: false,
      slPx: 0,
      slLmt: 0,
      conds: [],
      condCancel: false,
      condIgnoreRth: false,
      // 期权状态
      optExpirations: [],
      optExpiry: "",
      optRows: [],
      optChainOpen: false,
      optLoading: false,
      optStrike: 0,
      optRight: "C",
      optBid: 0,
      optAsk: 0,
      optLast: 0,
      optIv: null,
      optDelta: null,
      optTheta: null,
      optGamma: null,
      optVolume: null,
      optOi: null,
      optMdType: 0,
      optContract: null,
      optConId: 0,
      optAmbiguous: false,
      optChoices: [],
      undTrigOn: false,
      undTrigOp: "le",
      undTrigPx: 0,
      // 草稿回填与预览/开关状态
      draftId: "",
      draftShortId: "",
      draftBasis: "",
      draftExpired: false,
      draftState: "",
      draftWarning: "",
      tradingEnabled: true,
      readonly: false,
      pendingDrafts: [],
      previewId: "",
      aiInitiated: false,
      // 语音下单状态
      voiceOpen: false,
      voiceListening: false,
      voiceText: "",
      voiceMsg: "",
      voiceSource: "ticket",
      utterance: "",
      rangeOpen: false,
      rangeResult: null,
      roll: null,
      busy: false,
    };

    let recognition = null;
    let ctxSeq = 0;
    let chainSeq = 0;
    let whatifSeq = 0;
    let optPollTimer = null;
    let rollPollTimer = null;
    let aiCooldownTimer = null;

    function invalidatePreview() {
      state.previewId = "";
      state.aiInitiated = false;
    }

    function activeStepSize(field, val) {
      const h = optHelper();
      if (h && h.stepSizeFor) return h.stepSizeFor(field || "lmt", val != null ? val : state.lmt, state);
      if (field === "undTrigPx") return 0.01;
      if (state.secType === "OPT") return Number(val != null ? val : state.lmt) >= 3 ? 0.05 : 0.01;
      return 0.01;
    }

    function stopOptPoller() {
      if (optPollTimer) {
        clearInterval(optPollTimer);
        optPollTimer = null;
      }
      if (rollPollTimer) {
        clearInterval(rollPollTimer);
        rollPollTimer = null;
      }
    }

    function refreshRollFill() {
      if (!state.roll || !state.roll.active || state.roll.step !== 2) return Promise.resolve();
      const h = optHelper();
      if (!h || !h.extractLeg1Filled) return Promise.resolve();
      return fetch("/api/snapshot", { credentials: "same-origin" })
        .then((r) => r.json())
        .then((snap) => {
          if (!state.roll || !state.roll.active || state.roll.step !== 2) return;
          state.roll.leg1Filled = h.extractLeg1Filled(snap, state.roll.leg1DraftId, state.roll.leg1OrderId, state.roll.leg1Qty);
          render();
        })
        .catch(() => {});
    }

    function syncRollPoller() {
      if (state.roll && state.roll.active && state.roll.step === 2) {
        if (!rollPollTimer) {
          rollPollTimer = setInterval(() => {
            if (!state.roll || !state.roll.active || state.roll.step !== 2) {
              if (rollPollTimer) { clearInterval(rollPollTimer); rollPollTimer = null; }
              return;
            }
            if (typeof document !== "undefined" && document.hidden) return;
            refreshRollFill();
          }, 2500);
        }
      } else if (rollPollTimer) {
        clearInterval(rollPollTimer);
        rollPollTimer = null;
      }
    }

    function syncOptPoller() {
      if (!optHelper()) return;
      const shouldPoll = Boolean(state.open && state.secType === "OPT" && state.symbol && state.optExpiry && state.optStrike > 0);
      if (!shouldPoll) {
        stopOptPoller();
        return;
      }
      if (!optPollTimer) {
        optPollTimer = setInterval(() => {
          if (!state.open || state.secType !== "OPT" || !state.symbol || !(state.optStrike > 0)) {
            stopOptPoller();
            return;
          }
          if (typeof document !== "undefined" && document.hidden) return;
          loadContext({ seedMode: "none", quiet: true });
        }, 3000);
      }
    }

    function optMid() {
      if (state.optBid > 0 && state.optAsk > 0) return r2((state.optBid + state.optAsk) / 2);
      return state.optLast > 0 ? r2(state.optLast) : 0;
    }

    function refPrice() {
      if (state.type === "MKT" || state.type === "MOC") return state.secType === "OPT" ? (optMid() || state.lmt) : state.last;
      if (state.type === "MIT") return state.stp || state.last;
      if (state.type === "TRAIL LIMIT") return state.secType === "OPT" ? (optMid() || state.lmt) : state.last;
      return state.lmt;
    }

    function notifySymbolChange(sym) {
      root.dataset.symbol = sym;
      if (root.setAttribute) root.setAttribute("data-symbol", sym);
      if (typeof CustomEvent === "function" && root.dispatchEvent) {
        try {
          root.dispatchEvent(new CustomEvent("ot:symbolchange", { bubbles: true, detail: { symbol: sym } }));
        } catch (_e) {}
      }
    }

    function clearSymbolQuotes() {
      state.name = state.symbol;
      state.last = 0;
      state.bid = 0;
      state.ask = 0;
      state.chg = null;
      state.pct = null;
      state.position = null;
      state.optExpirations = [];
      state.optRows = [];
      state.optBid = 0;
      state.optAsk = 0;
      state.optLast = 0;
      state.optIv = null;
      state.optDelta = null;
    }

    function seedOcaPrices(refPx) {
      const base = refPx > 0 ? r2(refPx) : r2(state.secType === "OPT" ? (optMid() || state.lmt) : (state.last || state.lmt));
      if (state.position && state.position.qty) {
        state.side = state.position.qty > 0 ? "sell" : "buy";
        const av = optHelper() && optHelper().availCloseQty ? optHelper().availCloseQty(state) : Math.abs(state.position.qty);
        state.qty = Math.max(1, Math.round(av || Math.abs(state.position.qty)));
      }
      const isLong = state.side === "sell";
      if (base > 0) {
        const off = state.secType === "OPT" ? Math.max(0.10, r2(base * 0.15)) : Math.max(1.0, r2(base * 0.03));
        if (isLong) {
          state.tpPx = r2(base + off);
          state.slPx = Math.max(0.05, r2(base - off));
          state.slLmt = state.slPx;
        } else {
          state.tpPx = Math.max(0.05, r2(base - off));
          state.slPx = r2(base + off);
          state.slLmt = state.slPx;
        }
      }
    }

    function enterOcaMode(refPx) {
      state.open = true;
      state.type = "OCA";
      state.intent = "oca_tp_sl";
      state.conds = [];
      state.condCancel = false;
      state.condIgnoreRth = false;
      state.undTrigOn = false;
      state.tp = false;
      state.sl = false;
      state.rth = false;
      seedOcaPrices(refPx || 0);
    }

    function enterCloseMode(refPx) {
      state.open = true;
      state.intent = "close";
      state.type = "LMT";
      state.tif = "DAY";
      state.rth = false;
      state.tp = false;
      state.sl = false;
      state.conds = [];
      state.condCancel = false;
      state.condIgnoreRth = false;
      state.undTrigOn = false;
      if (state.position && state.position.qty) {
        state.side = state.position.qty > 0 ? "sell" : "buy";
        const av = optHelper() && optHelper().availCloseQty ? optHelper().availCloseQty(state) : Math.abs(state.position.qty);
        state.qty = Math.max(1, Math.round(av || Math.abs(state.position.qty)));
      }
      const base = refPx > 0 ? r2(refPx) : r2(state.secType === "OPT" ? (optMid() || state.lmt) : (state.last || state.lmt));
      if (base > 0) state.lmt = base;
    }

    function enterRollMode(refPx) {
      const pos = state.position;
      const openSide = pos && pos.qty < 0 ? "sell" : "buy";
      state.roll = {
        active: true,
        step: 1,
        sym: state.symbol,
        oldExpiry: state.optExpiry,
        oldStrike: state.optStrike,
        oldRight: state.optRight,
        openSide: openSide,
        leg1DraftId: "",
        leg1OrderId: 0,
        leg1Qty: 0,
        leg1Filled: 0,
      };
      enterCloseMode(refPx);
    }

    function payload() {
      const isOca = state.type === "OCA";
      const conds = isOca
        ? []
        : state.conds.map((row) => ({
            k: row.k,
            op: row.op || "ge",
            v: row.v,
            conj: row.conj || "and",
          }));
      const out = {
        symbol: state.symbol,
        sec_type: state.secType,
        side: state.side,
        intent: isOca ? "oca_tp_sl" : state.intent,
        qty: state.qty,
        order_type: state.type,
        limit_price: state.lmt,
        stop_price: ["STP", "STP LMT", "LIT", "MIT"].includes(state.type) ? state.stp : null,
        trailing_percent: (state.type === "TRAIL" || state.type === "TRAIL LIMIT") && state.trailMode === "pct" ? state.trailVal : null,
        trail_amount: (state.type === "TRAIL" || state.type === "TRAIL LIMIT") && state.trailMode === "amt" ? state.trailVal : null,
        lmt_price_offset: state.type === "TRAIL LIMIT" ? state.lmtOffset : null,
        tif: state.tif,
        good_till_date: state.tif === "GTD" ? state.gtd : "",
        outside_rth: state.secType === "STK" && state.rth,
        take_profit: isOca ? true : ((state.side === "buy" || (state.secType === "OPT" && state.side === "sell")) && state.type === "LMT" && state.intent === "open" && state.tp),
        take_profit_price: state.tpPx,
        stop_loss: isOca ? true : ((state.side === "buy" || (state.secType === "OPT" && state.side === "sell")) && state.type === "LMT" && state.intent === "open" && state.sl),
        stop_loss_price: state.slPx,
        stop_loss_limit: state.slLmt || state.slPx,
        conditions: conds,
        conditions_cancel_order: isOca ? false : state.condCancel,
        conditions_ignore_rth: isOca ? false : state.condIgnoreRth,
        source: state.voiceSource,
        utterance: state.utterance,
      };
      if (state.draftId) out.draft_id = state.draftId;
      if (state.secType === "OPT") {
        out.expiry = state.optExpiry;
        out.strike = state.optStrike;
        out.right = state.optRight;
        if (state.optConId > 0) out.con_id = state.optConId;
        if (!isOca && state.undTrigOn && state.undTrigPx > 0) {
          out.underlying_trigger = { op: state.undTrigOp, price: state.undTrigPx };
        }
      }
      return out;
    }

    function applyParsedPayload(p, utterance, opts) {
      if (!p || typeof p !== "object") return { symChanged: false, secChanged: false };
      const prevSym = state.symbol;
      const prevSec = state.secType;
      const nextSym = p.symbol ? String(p.symbol).toUpperCase() : state.symbol;
      const symChanged = Boolean(nextSym && nextSym !== prevSym);
      if (symChanged) {
        state.symbol = nextSym;
        clearSymbolQuotes();
        notifySymbolChange(state.symbol);
      }
      state.secType = p.sec_type === "OPT" ? "OPT" : "STK";
      const secChanged = state.secType !== prevSec;
      state.open = true;
      state.draftId = String(p.draft_id || "");
      state.draftShortId = "";
      state.draftBasis = "";
      state.draftExpired = false;
      state.draftState = "";
      state.draftWarning = "";
      state.intent = p.intent || "open";
      state.side = String(p.side || "BUY").toLowerCase() === "sell" ? "sell" : "buy";
      if (p.qty) state.qty = Number(p.qty);
      if (p.order_type) state.type = String(p.order_type).toUpperCase();
      if (p.limit_price != null) state.lmt = r2(p.limit_price);
      if (p.stop_price != null) state.stp = r2(p.stop_price);
      if (p.trailing_percent != null) {
        state.trailMode = "pct";
        state.trailVal = Number(p.trailing_percent);
      } else if (p.trail_amount != null) {
        state.trailMode = "amt";
        state.trailVal = Number(p.trail_amount);
      }
      if (p.lmt_price_offset != null) state.lmtOffset = Number(p.lmt_price_offset);
      if (p.tif) state.tif = String(p.tif).toUpperCase();
      if (p.good_till_date != null) state.gtd = String(p.good_till_date || "");
      state.rth = !!p.outside_rth;
      state.tp = !!p.take_profit;
      state.sl = !!p.stop_loss;
      if (p.take_profit_price != null) state.tpPx = r2(p.take_profit_price);
      if (p.stop_loss_price != null) state.slPx = r2(p.stop_loss_price);
      if (p.stop_loss_limit != null) state.slLmt = r2(p.stop_loss_limit);
      state.condCancel = !!p.conditions_cancel_order;
      state.condIgnoreRth = !!p.conditions_ignore_rth;
      let rawUndTrig = p.underlying_trigger || null;
      if (state.type === "OCA" || state.intent === "oca_tp_sl") {
        state.type = "OCA";
        state.intent = "oca_tp_sl";
        state.conds = [];
        state.condCancel = false;
        state.condIgnoreRth = false;
        state.undTrigOn = false;
      } else if (Array.isArray(p.conditions)) {
        state.conds = [];
        p.conditions.forEach((c) => {
          if (c && c.is_underlying && !rawUndTrig) {
            rawUndTrig = { op: c.op || "le", price: c.v };
            return;
          }
          if (c) state.conds.push({ k: c.k || "px", op: c.op || "ge", v: c.v, conj: c.conj || "and" });
        });
      } else {
        state.conds = [];
      }
      if (state.secType === "OPT") {
        if (p.expiry) state.optExpiry = normExpiry(p.expiry);
        if (p.strike) state.optStrike = Number(p.strike);
        if (p.right) state.optRight = normRight(p.right);
        if (p.con_id != null) state.optConId = Number(p.con_id || 0);
        if (state.type !== "OCA" && rawUndTrig && rawUndTrig.price) {
          state.undTrigOn = true;
          state.undTrigOp = rawUndTrig.op || "le";
          state.undTrigPx = r2(rawUndTrig.price);
        } else {
          state.undTrigOn = false;
        }
      } else {
        state.undTrigOn = false;
        state.optConId = 0;
      }
      state.voiceSource = (opts && opts.source) || "voice_ticket";
      state.utterance = utterance || "";
      state.previewId = (opts && opts.previewId) || "";
      state.aiInitiated = !!(opts && opts.aiInitiated);
      return { symChanged, secChanged };
    }

    function blankCond() {
      const px = r2(state.last || state.lmt || 0);
      return { k: "px", op: "ge", v: px > 0 ? px : 0, conj: "and" };
    }

    function condValueHtml(row, i) {
      if (row.k === "time") {
        return `<input class="otime" data-f="cv" data-i="${i}" type="datetime-local" value="${esc(row.v || "")}">`;
      }
      const shown = row.k === "vol" ? String(Math.max(0, Math.round(Number(row.v) || 0))) : f2(row.v);
      const unit = (row.k === "pct" || row.k === "margin") ? `<span class="otunit">%</span>` : "";
      return `<div class="ostep"><button type="button" data-o="cdec" data-i="${i}">−</button><input class="num" data-f="cv" data-i="${i}" value="${esc(shown)}" inputmode="decimal" autocomplete="off"><button type="button" data-o="cinc" data-i="${i}">+</button></div>${unit}`;
    }

    function condHtml() {
      const condDis = state.type === "OCA";
      const rows = condDis
        ? ""
        : state.conds.map((row, i) => {
            const conjSel = i > 0 ? `<select data-f="cconj" data-i="${i}"><option value="and"${row.conj !== "or" ? " selected" : ""}>且</option><option value="or"${row.conj === "or" ? " selected" : ""}>或</option></select>` : "";
            const kindSel = `<select data-f="ck" data-i="${i}">${COND_KINDS.map(([k, label]) => `<option value="${k}"${row.k === k ? " selected" : ""}>${label}</option>`).join("")}</select>`;
            const opSel = row.k === "time" ? "" : `<select data-f="cop" data-i="${i}">${COND_OPS.map(([k, label]) => `<option value="${k}"${row.op === k ? " selected" : ""}>${label}</option>`).join("")}</select>`;
            return `<div class="otcondrow">${conjSel}${kindSel}${opSel}${condValueHtml(row, i)}<button type="button" class="otcrm" data-o="rmcond" data-i="${i}">删除</button></div>`;
          }).join("");
      const opts = !condDis && state.conds.length
        ? `<div class="otcondopts"><label class="ock"><input type="checkbox" data-f="condCancel"${state.condCancel ? " checked" : ""}>满足撤单</label><label class="ock"><input type="checkbox" data-f="condRth"${state.condIgnoreRth ? " checked" : ""}>含盘外</label></div>`
        : "";
      return `<div class="otr otcond"><label>条件</label><div class="otc otconds">${rows}${opts}<button type="button" class="oadd" data-o="addcond"${condDis ? " disabled" : ""}>＋ 添加</button></div></div>`;
    }

    function voiceBarHtml() {
      if (!state.voiceOpen) return "";
      const errHtml = state.voiceMsg ? `<div class="otvmsg">${esc(state.voiceMsg)}</div>` : "";
      return `<div class="otvoice"><div class="otvrow"><button type="button" class="otmic${state.voiceListening ? " on" : ""}" data-o="vlisten">${state.voiceListening ? "停止" : "说话"}</button><input class="otvin" data-f="voiceText" value="${esc(state.voiceText)}" placeholder="语音或输入口令" autocomplete="off"><button type="button" class="otvgo" data-o="vparse">核对</button></div>${errHtml}</div>`;
    }

    function rangeBarHtml() {
      if (!state.rangeOpen || root.dataset.compact === "1") return "";
      const rp = typeof window !== "undefined" ? window.DeskRangePricer : null;
      if (!rp) return "";
      const loHint = state.last > 0 ? (state.last * 0.98).toFixed(2) : "";
      const hiHint = state.last > 0 ? (state.last * 1.02).toFixed(2) : "";
      return `<div class="otrange" data-rp-calc data-sym="${esc(state.symbol)}"><div class="otrrow"><input type="number" step="0.01" min="0.01" class="rp-in" data-rp-f="low" placeholder="日低" value="${esc(loHint)}"><input type="number" step="0.01" min="0.01" class="rp-in" data-rp-f="high" placeholder="日高" value="${esc(hiHint)}"><input type="number" step="1" min="1" class="rp-in rp-qty" data-rp-f="qty" placeholder="张数" value="${esc(state.secType === "OPT" ? state.qty : 1)}"><label class="rp-chk"><input type="checkbox" data-rp-f="inc0">0DTE</label><button type="button" class="otvgo" data-rp-run>算买卖价</button></div><div class="rp-host" id="ot-range-res"></div></div>`;
    }

    function statusBannerHtml() {
      if (root.dataset.compact === "1") return "";
      const msgs = [];
      if (state.tradingEnabled === false) msgs.push("交易开关未打开，确认后仅保存草稿");
      else if (state.readonly) msgs.push("Gateway 处于只读模式，确认后仅保存草稿");
      if (state.draftWarning) msgs.push(state.draftWarning);
      return msgs.map((m) => `<div class="otwarn">${esc(m)}</div>`).join("");
    }

    function draftBarHtml() {
      if (root.dataset.compact === "1") return "";
      if (state.draftId) {
        const tag = state.draftShortId ? `草稿 #${esc(state.draftShortId)}` : "已载入草稿";
        const basis = state.draftBasis ? `<span>${esc(state.draftBasis)}</span>` : "";
        return `<div class="otdraft"><strong>${tag}</strong>${basis}<a class="otdback" href="#drafts">草稿</a><button type="button" class="otdclr" data-o="clrdraft">清除</button></div>`;
      }
      if (!state.pendingDrafts || !state.pendingDrafts.length) return "";
      const opts = state.pendingDrafts.map((d) => {
        const sideZh = String(d.side || "").toUpperCase() === "SELL" ? "卖" : "买";
        const pxZh = String(d.order_type || "").toUpperCase() === "MKT" ? "市价" : (d.limit_price != null ? f2(d.limit_price) : "--");
        const expTag = d.expired ? " · 已过期" : "";
        return `<option value="${esc(d.id)}">#${esc(d.short_id || d.id.slice(0, 6))} ${esc(d.symbol)} ${sideZh}${esc(d.qty)} @ ${esc(pxZh)}${expTag}</option>`;
      }).join("");
      return `<div class="otdraftpick"><label>草稿</label><select data-f="pickDraft"><option value="">载入待确认草稿 (${state.pendingDrafts.length})</option>${opts}</select></div>`;
    }

    function optionBoxHtml() {
      if (state.secType !== "OPT") return "";
      const h = optHelper();
      const expOpts = state.optExpirations.length
        ? state.optExpirations.map((e) => `<option value="${esc(e.value)}"${e.value === state.optExpiry ? " selected" : ""}>${esc(e.label)}</option>`).join("")
        : (state.optExpiry
            ? `<option value="${esc(state.optExpiry)}" selected>${esc(state.optExpiry)}</option>`
            : `<option value="">${state.optLoading ? "加载中..." : "未选到期日"}</option>`);
      const picked = state.optStrike > 0
        ? `${state.symbol} ${state.optExpiry} ${state.optStrike} ${state.optRight === "C" ? "Call" : "Put"}`
        : "请在宽屏期权链点选合约";
      const mid = optMid();
      const pxQuick = h && h.pricingQuickBarHtml
        ? h.pricingQuickBarHtml(state, f2)
        : (state.optStrike > 0
            ? `<div class="otoptq num"><span>买一 ${f2(state.optBid)}</span><span>中 ${f2(mid)}</span><span>卖一 ${f2(state.optAsk)}</span>${state.optDelta != null ? `<span>Δ ${Number(state.optDelta).toFixed(2)}</span>` : ""}<button type="button" class="otqbtn" data-o="pxbid">买一</button><button type="button" class="otqbtn" data-o="pxmid">Mid</button><button type="button" class="otqbtn" data-o="pxnat">对手</button></div>`
            : "");
      let chainTable = "";
      if (state.optChainOpen && state.optRows.length) {
        const body = state.optRows.map((row) => {
          const c = row.call || {};
          const p = row.put || {};
          const cOn = state.optRight === "C" && Math.abs(state.optStrike - row.strike) < 1e-4;
          const pOn = state.optRight === "P" && Math.abs(state.optStrike - row.strike) < 1e-4;
          return `<tr><td class="otcell${cOn ? " on" : ""}" data-o="pickopt" data-r="C" data-st="${row.strike}">${f2(c.bid)}/${f2(c.ask)}</td><td class="otst num">${row.strike}</td><td class="otcell${pOn ? " on" : ""}" data-o="pickopt" data-r="P" data-st="${row.strike}">${f2(p.bid)}/${f2(p.ask)}</td></tr>`;
        }).join("");
        chainTable = `<div class="otchain"><table class="num"><thead><tr><th>Call 买/卖</th><th>行权</th><th>Put 买/卖</th></tr></thead><tbody>${body}</tbody></table></div>`;
      }
      const ambHtml = state.optAmbiguous && state.optChoices && state.optChoices.length
        ? `<div class="otamb"><span>多合约冲突：</span>${state.optChoices.map((c) => `<button type="button" class="otqbtn" data-o="pickcon" data-cid="${esc(c.con_id)}">${esc(c.trading_class || c.local_symbol || c.con_id)}</button>`).join("")}</div>`
        : "";
      const wideBtn = typeof window !== "undefined" && window.DeskOptions
        ? `<button type="button" class="otqbtn" data-o="openwidechain">宽屏期权链 ↗</button>`
        : "";
      const undDis = state.type === "OCA";
      const undRow = `<div class="otr otch"><label class="ock${undDis ? " dis" : ""}"><input type="checkbox" data-f="undTrigOn"${state.undTrigOn && !undDis ? " checked" : ""}${undDis ? " disabled" : ""}>正股触发</label><div class="otc">${state.undTrigOn && !undDis ? `<select data-f="undTrigOp"><option value="ge"${state.undTrigOp === "ge" ? " selected" : ""}>≥</option><option value="le"${state.undTrigOp === "le" ? " selected" : ""}>≤</option></select>${step("undTrigPx", f2(state.undTrigPx))}` : ""}</div></div>`;
      const expCtrl = h
        ? `${wideBtn}<button type="button" class="otqbtn" data-o="optchain">${state.optChainOpen ? "收起链" : "展开小链"}</button>`
        : `<select data-f="optExpiry">${expOpts}</select><button type="button" class="otqbtn" data-o="optchain">${state.optChainOpen ? "收起链" : "期权链"}</button>`;
      return `<div class="otopt"><div class="otr"><label>合约</label><div class="otc"><span class="otsel num">${esc(picked)}</span>${expCtrl}</div></div>${ambHtml}${pxQuick}${chainTable}${undRow}</div>`;
    }

    function seedPrices() {
      const px = r2(state.last || 0);
      if (state.secType === "STK" && px > 0) {
        state.lmt = px;
        state.stp = r2(px * (state.side === "buy" ? 1.02 : 0.98));
        state.tp = false;
        state.sl = false;
        state.tpPx = r2(px + 1);
        state.slPx = Math.max(0.01, r2(px - 1));
        state.slLmt = state.slPx;
      }
      if (px > 0) state.undTrigPx = px;
    }

    function syncOptionQuoteFromRows(opts) {
      if (state.secType !== "OPT" || !(state.optStrike > 0) || !state.optRows.length) return;
      const row = state.optRows.find((x) => Math.abs(Number(x.strike) - state.optStrike) < 1e-4);
      if (!row) return;
      const leg = state.optRight === "P" ? (row.put || {}) : (row.call || {});
      state.optBid = Number(leg.bid || 0);
      state.optAsk = Number(leg.ask || 0);
      state.optLast = Number(leg.last || 0);
      state.optIv = leg.iv != null ? leg.iv : null;
      state.optDelta = leg.delta != null ? leg.delta : null;
      const mid = optMid();
      const mode = (opts && opts.seedMode) || "default";
      if (mode === "oca" && mid > 0) {
        seedOcaPrices(mid);
      } else if ((mode !== "none" || !(state.lmt > 0)) && mid > 0) {
        state.lmt = mid;
      }
    }

    async function loadOptionChain(expiry, opts) {
      if (!state.symbol) return;
      const seq = ++chainSeq;
      state.optLoading = true;
      render();
      try {
        const exp = normExpiry(expiry);
        const ownerParam = optHelper() ? "&owner=drawer&takeover=0" : "";
        const q = "/api/options/chain?symbol=" + encodeURIComponent(state.symbol) + (exp ? "&expiry=" + encodeURIComponent(exp) : "") + ownerParam;
        const res = await fetch(q, { credentials: "same-origin" });
        const body = await res.json();
        if (seq !== chainSeq) return;
        if (body && body.ok) {
          state.optExpirations = body.expirations || [];
          state.optExpiry = body.selected_expiry || exp || "";
          state.optRows = body.rows || [];
          if (body.underlying_last && !(state.undTrigPx > 0)) state.undTrigPx = r2(body.underlying_last);
          syncOptionQuoteFromRows(opts);
        }
      } catch (_e) {
        // 保持静默
      } finally {
        if (seq === chainSeq) {
          state.optLoading = false;
          render();
        }
      }
    }

    function contextUrl() {
      let url = "/api/order-ticket/context?symbol=" + encodeURIComponent(state.symbol);
      if (state.secType === "OPT" && state.optExpiry && state.optStrike > 0 && state.optRight) {
        url += "&sec_type=OPT&expiry=" + encodeURIComponent(state.optExpiry)
          + "&strike=" + encodeURIComponent(String(state.optStrike))
          + "&right=" + encodeURIComponent(state.optRight)
          + (state.optConId > 0 ? "&con_id=" + encodeURIComponent(String(state.optConId)) : "");
      }
      return url;
    }

    function loadContext(opts) {
      if (!state.symbol) {
        render();
        return Promise.resolve();
      }
      const seq = ++ctxSeq;
      const mode = (opts && opts.seedMode) || "default";
      const quiet = !!(opts && opts.quiet);
      return fetch(contextUrl(), { credentials: "same-origin" })
        .then((res) => res.json())
        .then((body) => {
          if (seq !== ctxSeq || !body) return;
          state.name = body.name || state.symbol;
          state.last = Number(body.last || 0);
          state.bid = Number(body.bid || 0);
          state.ask = Number(body.ask || 0);
          state.chg = body.chg != null && !isNaN(Number(body.chg)) ? Number(body.chg) : null;
          state.pct = body.pct != null && !isNaN(Number(body.pct)) ? Number(body.pct) : null;
          state.position = body.position || null;
          state.types = body.types || state.types;
          state.tifs = body.tifs || state.tifs;
          if (body.trading_enabled !== undefined) state.tradingEnabled = !!body.trading_enabled;
          if (body.readonly !== undefined) state.readonly = !!body.readonly;
          if (Array.isArray(body.pending_drafts)) state.pendingDrafts = body.pending_drafts;
          const h = optHelper();
          if (h && h.applyOptContextNonDestructive) {
            h.applyOptContextNonDestructive(state, body);
          }
          if (quiet) {
            const qwrap = el.querySelector(".otoptq");
            if (qwrap && h && h.pricingQuickBarHtml) {
              qwrap.outerHTML = h.pricingQuickBarHtml(state, f2);
            }
            return;
          }
          if (mode === "default") {
            seedPrices();
            if (state.secType === "OPT" && !(state.lmt > 0)) {
              const m = optMid();
              if (m > 0) state.lmt = m;
            }
          } else if (mode === "close") {
            enterCloseMode(state.secType === "OPT" ? (optMid() || state.lmt) : state.last);
          } else if (mode === "oca") {
            enterOcaMode(state.secType === "OPT" ? (optMid() || state.lmt) : state.last);
          } else if (mode === "roll") {
            enterRollMode(state.secType === "OPT" ? (optMid() || state.lmt) : state.last);
          } else if (mode === "none") {
            if (state.secType === "STK" && !(state.lmt > 0) && state.last > 0) state.lmt = r2(state.last);
            if (!(state.undTrigPx > 0) && state.last > 0) state.undTrigPx = r2(state.last);
          }
          render();
        })
        .catch(() => {
          if (!quiet && seq === ctxSeq) render();
        });
    }

    function headerHtml() {
      if (root.dataset.editableSymbol !== "1") return "";
      const titleName = state.name && state.name !== state.symbol ? state.name : "";
      const pctHtml = state.pct != null && !isNaN(state.pct)
        ? `<small>${state.pct > 0 ? "+" : ""}${Number(state.pct).toFixed(2)}%</small>`
        : "";
      const pxTone = cls(state.chg != null ? state.chg : (state.pct != null ? state.pct : 0));
      const closeBtn = root.dataset.drawer === "1"
        ? `<button type="button" class="otx" data-o="drawerclose" aria-label="关闭">×</button>`
        : "";
      return `<div class="othead"><div class="othead-l"><input class="otsymin" data-f="symInput" value="${esc(state.symbol)}" placeholder="代码" autocomplete="off"><span class="otname" title="${esc(titleName || state.symbol)}">${esc(titleName)}</span></div><span class="otquote num ${pxTone}"><b>${state.last > 0 ? f2(state.last) : "--"}</b>${pctHtml}</span>${closeBtn}</div>`;
    }

    function html() {
      const buy = state.side === "buy";
      const pos = state.position;
      const posMult = state.secType === "OPT" ? Number((pos && pos.multiplier) || 100) : 1;
      const curPx = state.secType === "OPT" ? (optMid() || state.optLast || 0) : state.last;
      const pnl = pos && curPx > 0 && pos.avg > 0
        ? (curPx - pos.avg) * pos.qty * posMult
        : (pos ? Number(pos.pnl || 0) : 0);
      const rollBtn = state.secType === "OPT" ? `<button type="button" class="otclose" data-o="roll">展期</button>` : "";
      const rollBanner = optHelper() && optHelper().rollBannerHtml ? optHelper().rollBannerHtml(state) : "";
      const posHtml = pos
        ? `<div class="otpos"><span>持仓</span><b class="num">${pos.qty}</b><span>均价</span><b class="num">${f2(pos.avg)}</b><span>盈亏</span><b class="num otpl ${cls(pnl)}">${pnl > 0 ? "+" : ""}${fMoney(pnl)}</b><span class="otpos-acts"><button type="button" class="otclose" data-o="close">平仓</button><button type="button" class="otclose otoca" data-o="oca">OCA</button>${rollBtn}</span></div>${rollBanner}`
        : rollBanner;
      const symTag = root.dataset.editableSymbol !== "1" && state.symbol && state.symbol !== initialSymbol
        ? `<span class="otsymtag">${esc(state.symbol)}</span>`
        : "";
      const topBar = headerHtml()
        + `<div class="otbar">${symTag}<div class="oseg"><button type="button" data-o="sec" data-v="STK" class="${state.secType === "STK" ? "on" : ""}">股票</button><button type="button" data-o="sec" data-v="OPT" class="${state.secType === "OPT" ? "on" : ""}">期权</button></div><button type="button" class="otvbtn${state.rangeOpen ? " on" : ""}" data-o="rangetoggle">高低选权</button><button type="button" class="otvbtn${state.voiceOpen ? " on" : ""}" data-o="vtoggle">语音下单</button></div>`;
      const btns = `<div class="trade${state.open ? " sel" : ""}"><button type="button" class="tbuy${state.open && buy ? " on" : ""}" data-o="side" data-v="buy">买入</button><button type="button" class="tsell${state.open && !buy ? " on" : ""}" data-o="side" data-v="sell">卖出</button></div>`;
      const row = (l, c) => `<div class="otr"><label>${l}</label><div class="otc">${c}</div></div>`;
      const compact = root.dataset.compact === "1";
      if (!state.open) return compact ? btns : topBar + draftBarHtml() + voiceBarHtml() + rangeBarHtml() + btns + posHtml;
      if (compact) {
        let f = row("数量", step("qty", state.qty));
        f += row("价格", step("lmt", f2(state.lmt)));
        f += `<button type="button" class="otsub ${buy ? "tbuy" : "tsell"}" data-o="submit">确认</button>`;
        return btns + `<div class="otf">${f}</div>`;
      }
      let f = optionBoxHtml();
      const allowedOpt = { LMT: true, "STP LMT": true, LIT: true, "TRAIL LIMIT": true, OCA: true };
      const typeList = state.types.map((t) => {
        const ok = t.enabled && (state.secType !== "OPT" || !!allowedOpt[t.code]);
        return `<option value="${t.code}"${t.code === state.type ? " selected" : ""}${ok ? "" : " disabled"}>${t.label} ${t.code}</option>`;
      }).join("");
      f += row("订单类型", `<select data-f="type">${typeList}</select>`);
      f += row(state.secType === "OPT" ? "张数" : "数量", step("qty", state.qty));
      if (optHelper() && optHelper().qtyPresetsHtml) {
        f += optHelper().qtyPresetsHtml(state);
      }
      if (state.type === "OCA") {
        f += row("止盈价", step("tpPx", f2(state.tpPx)));
        f += row("止损触发", step("slPx", f2(state.slPx)));
        f += row("止损限价", step("slLmt", f2(state.slLmt)));
      } else if (state.type === "TRAIL" || state.type === "TRAIL LIMIT") {
        f += row("追踪", `<div class="oseg"><button type="button" data-o="tmode" data-v="pct" class="${state.trailMode === "pct" ? "on" : ""}">%</button><button type="button" data-o="tmode" data-v="amt" class="${state.trailMode === "amt" ? "on" : ""}">$</button></div>${step("trailVal", f2(state.trailVal))}`);
        if (state.type === "TRAIL LIMIT") f += row("限价偏移", step("lmtOffset", f2(state.lmtOffset)));
      } else if (state.type === "MKT" || state.type === "MOC") {
        f += row("价格", `<div class="otmkt">${state.type === "MOC" ? "收盘市价" : "市价"}</div>`);
      } else if (state.type === "STP" || state.type === "MIT") {
        f += row("触发价", step("stp", f2(state.stp)));
      } else {
        if (state.type === "STP LMT" || state.type === "LIT") f += row("触发价", step("stp", f2(state.stp)));
        f += row(state.type === "STP LMT" || state.type === "LIT" ? "限价" : "价格", step("lmt", f2(state.lmt)));
      }
      let g = "";
      if (state.secType === "STK") {
        g += `<div class="otba num"><span>卖一 <b class="down">${f2(state.ask)}</b></span><span>买一 <b class="up">${f2(state.bid)}</b></span></div>`;
      }
      const tifs = (state.tifs.length ? state.tifs : [{ id: "DAY", enabled: true }, { id: "GTC", enabled: true }, { id: "IOC", enabled: true }, { id: "GTD", enabled: true }]);
      g += row("有效期", `<div class="oseg">${tifs.map((t) => `<button type="button" data-o="tif" data-v="${t.id}" class="${state.tif === t.id ? "on" : ""}"${t.enabled ? "" : " disabled"}>${t.id}</button>`).join("")}</div>`);
      if (state.tif === "GTD") {
        g += row("截止", `<input class="otime" data-f="gtd" type="datetime-local" value="${esc(state.gtd || defaultTime())}">`);
      }
      const noRth = state.secType === "OPT" || (state.type !== "LMT" && state.type !== "STP LMT");
      g += row("", `<label class="ock${noRth ? " dis" : ""}"><input type="checkbox" data-f="rth"${state.rth && !noRth ? " checked" : ""}${noRth ? " disabled" : ""}>盘前盘后</label>`);
      const attach = (state.side === "buy" || (state.secType === "OPT" && state.side === "sell")) && state.type === "LMT" && state.intent === "open";
      const child = (k, t) => `<div class="otr otch"><label class="ock${attach ? "" : " dis"}"><input type="checkbox" data-f="${k}"${state[k] && attach ? " checked" : ""}${attach ? "" : " disabled"}>${t}</label><div class="otc">${state[k] && attach ? step(k + "Px", f2(state[k + "Px"])) + `<span class="otd num" data-d="${k}"></span>` : ""}</div></div>`;
      g += child("tp", "止盈") + child("sl", "止损");
      g += condHtml();
      const mult = state.secType === "OPT" ? 100 : 1;
      const est = Math.abs(refPrice() * state.qty * mult);
      g += `<div class="otr ottot"><label>${state.secType === "OPT" ? "预估权利金" : "预估金额"}</label><div class="otc"><b class="num" data-d="tot">${fMoney(est)} USD</b></div></div>`;
      if (optHelper() && optHelper().riskSnapshotHtml) {
        f += optHelper().riskSnapshotHtml(state, fMoney);
      }
      f += `<button type="button" class="otadv${state.adv ? " on" : ""}" data-o="adv">高级选项<svg viewBox="0 0 12 12"><path d="M3 4.5l3 3 3-3"/></svg></button>` + (state.adv ? `<div class="otadvb">${g}</div>` : "");
      f += `<div class="otacts"><button type="button" class="otprev" data-o="preview">预览</button><button type="button" class="otsub ${buy ? "tbuy" : "tsell"}" data-o="submit">${state.type === "OCA" ? "提交持仓止盈止损" : `提交${buy ? "买入" : "卖出"}订单`}</button></div>`;
      return topBar + statusBannerHtml() + draftBarHtml() + voiceBarHtml() + rangeBarHtml() + btns + posHtml + `<div class="otf">${f}</div>`;
    }

    function live() {
      ["tp", "sl"].forEach((k) => {
        const d = el.querySelector(`[data-d="${k}"]`);
        if (!d) return;
        const base = refPrice();
        const mult = state.secType === "OPT" ? 100 : 1;
        const v = (state[k + "Px"] - base) * (state.side === "buy" ? 1 : -1) * state.qty * mult;
        const pc = base ? ((state[k + "Px"] - base) / base) * 100 * (state.side === "buy" ? 1 : -1) : 0;
        d.className = "otd num " + cls(v);
        const sign = pc > 0 ? "+" : "";
        d.textContent = `${v > 0 ? "+" : ""}${fMoney(v)} (${sign}${pc.toFixed(2)}%)`;
      });
    }

    function render() {
      el.innerHTML = html();
      if (state.rangeOpen && state.rangeResult && typeof window !== "undefined" && window.DeskRangePricer) {
        const rHost = el.querySelector("#ot-range-res");
        if (rHost) window.DeskRangePricer.renderInto(rHost, state.rangeResult);
      }
      live();
      syncOptPoller();
      syncRollPoller();
    }

    function toast(text) {
      let node = document.getElementById("otToast");
      if (!node) {
        node = document.createElement("div");
        node.id = "otToast";
        node.className = "ottoast";
        document.body.appendChild(node);
      }
      node.textContent = text;
      node.classList.add("on");
      clearTimeout(toast.h);
      toast.h = setTimeout(() => node.classList.remove("on"), 2600);
    }

    function closeModal(dismissAi) {
      if (aiCooldownTimer) {
        clearTimeout(aiCooldownTimer);
        aiCooldownTimer = null;
      }
      const m = document.getElementById("otMask");
      if (dismissAi && m && m.dataset && m.dataset.aiPreviewId) {
        const pid = m.dataset.aiPreviewId;
        delete m.dataset.aiPreviewId;
        post("/api/order-ticket/preview-record/" + encodeURIComponent(pid) + "/dismiss", {}).catch(() => {});
      }
      if (m) m.classList.remove("on");
    }

    async function post(url, body) {
      const headers = { "Content-Type": "application/json" };
      const csrf = csrfToken();
      if (csrf) headers["X-CSRF-Token"] = csrf;
      const res = await fetch(url, {
        method: "POST",
        headers,
        credentials: "same-origin",
        body: JSON.stringify(body || {}),
      });
      try {
        return await res.json();
      } catch (_e) {
        return { ok: false, placed: false, message: "请求失败 (" + res.status + ")" };
      }
    }

    function showSheet(sheet, buy, overridePayload, opts) {
      if (aiCooldownTimer) {
        clearTimeout(aiCooldownTimer);
        aiCooldownTimer = null;
      }
      let m = document.getElementById("otMask");
      if (!m) {
        m = document.createElement("div");
        m.id = "otMask";
        m.className = "otmask";
        document.body.appendChild(m);
      }
      const options = opts || {};
      const aiMode = !!(options.aiInitiated || (overridePayload && overridePayload.ai_initiated));
      const frozenBody = JSON.parse(JSON.stringify(overridePayload || payload()));
      if (aiMode) {
        frozenBody.ai_initiated = true;
        if (!frozenBody.source) frozenBody.source = "ai_preview";
      }
      if (m.dataset) {
        if (aiMode && frozenBody.preview_id) m.dataset.aiPreviewId = String(frozenBody.preview_id);
        else delete m.dataset.aiPreviewId;
      }
      if (!frozenBody.client_nonce) {
        frozenBody.client_nonce = "n_" + Date.now().toString(36) + "_" + Math.random().toString(36).slice(2, 8);
      }
      let pendingAck = null;
      const isBuy = sheet.side ? String(sheet.side).toUpperCase() === "BUY" : !!buy;
      const rows = (sheet.rows || []).map(([k, v]) => {
        const val = k === "方向" ? `<b class="${isBuy ? "cbuy" : "csell"}">${esc(v)}</b>` : esc(v);
        return `<div><span>${esc(k)}</span><span class="num">${val}</span></div>`;
      }).join("");
      const aiBadge = aiMode ? `<div class="ot-ai-badge">由 AI 发起 — 请逐项核对后再确认</div>` : "";
      const title = sheet.intent === "oca_tp_sl"
        ? "持仓止盈止损确认"
        : (options.previewMode ? `${isBuy ? "买入" : "卖出"}下单预览` : `${isBuy ? "买入" : "卖出"}订单确认`);
      m.innerHTML = `<div class="otdlg" role="dialog"><div class="otdh">${esc(title)}</div><div class="otdb">${aiBadge}${rows}<div id="otWhatIfRow" style="display:flex"><span>保证金试算</span><span class="num" id="otWhatIfVal">试算中...</span></div><div id="otAckWarn" class="otack" style="display:none"></div></div><div class="otdf"><button type="button" class="otcancel" data-m="no">取消</button><button type="button" class="otcancel" data-m="whatif">重算</button><button type="button" class="otok ${isBuy ? "tbuy" : "tsell"}" data-m="ok"${aiMode ? " disabled" : ""}>${aiMode ? "请核对 (1s)" : "确认提交"}</button></div></div>`;
      m.classList.add("on");
      const okBtnInit = m.querySelector(".otok");
      const cancelBtnInit = m.querySelector(".otcancel");
      if (aiMode && okBtnInit) {
        aiCooldownTimer = setTimeout(() => {
          aiCooldownTimer = null;
          if (!m.classList.contains("on")) return;
          okBtnInit.disabled = false;
          okBtnInit.textContent = "确认提交";
        }, 1000);
        if (cancelBtnInit && cancelBtnInit.focus) cancelBtnInit.focus();
      } else if (okBtnInit && okBtnInit.focus) {
        okBtnInit.focus();
      }

      async function runWhatIf() {
        const seq = ++whatifSeq;
        const rowEl = document.getElementById("otWhatIfRow");
        const valEl = document.getElementById("otWhatIfVal");
        if (rowEl && rowEl.style && valEl) {
          rowEl.style.display = "flex";
          valEl.textContent = "试算中...";
        } else if (valEl) {
          valEl.textContent = "试算中...";
        }
        try {
          const w = await post("/api/order-ticket/whatif", frozenBody);
          if (seq !== whatifSeq || !m.classList.contains("on")) return;
          if (valEl) {
            const warns = (w.warnings || []).length ? " · " + w.warnings.join("；") : "";
            valEl.textContent = (w.margin || w.message || "拿不到") + warns;
          }
        } catch (_err) {
          if (seq === whatifSeq && valEl) valEl.textContent = "试算失败";
        }
      }
      runWhatIf();

      m.onclick = async (e) => {
        const b = e.target.closest("[data-m]");
        if (e.target === m || (b && b.dataset.m === "no")) {
          closeModal(true);
          return;
        }
        if (!b || b.disabled || state.busy) return;
        if (b.dataset.m === "whatif") {
          runWhatIf();
          return;
        }
        if (b.dataset.m !== "ok" && b.dataset.m !== "ackok") return;
        state.busy = true;
        b.disabled = true;
        try {
          let out;
          if (b.dataset.m === "ackok" && pendingAck) {
            out = await post("/api/order-ticket/draft/" + encodeURIComponent(pendingAck.draft_id) + "/confirm", {
              confirmed: true,
              confirm_token: pendingAck.confirm_token,
              ack_over_limit: pendingAck.need_over_limit_ack,
              ack_warnings: pendingAck.need_ack,
            });
          } else {
            out = await post("/api/order-ticket/commit", Object.assign({ confirmed: true }, frozenBody));
          }
          if (!out.ok && (out.need_over_limit_ack || out.need_ack) && out.draft_id && out.confirm_token) {
            pendingAck = out;
            const warnEl = document.getElementById("otAckWarn");
            if (warnEl) {
              if (warnEl.style) warnEl.style.display = "block";
              warnEl.textContent = out.message || "需要二次确认后继续";
            }
            b.dataset.m = "ackok";
            b.textContent = "确认继续提交";
            b.disabled = false;
            return;
          }
          if (m.dataset) delete m.dataset.aiPreviewId;
          closeModal(false);
          invalidatePreview();
          toast(out.toast || out.message || "");
          if (out && (out.ok || out.placed || out.draft_id)) {
            if (out.placed) {
              state.draftId = "";
              state.draftShortId = "";
              state.draftBasis = "";
              state.draftExpired = false;
              state.draftState = "";
              state.draftWarning = "";
              if (state.roll && state.roll.active) {
                if (state.roll.step === 1) {
                  state.roll.step = 2;
                  state.roll.leg1DraftId = String(out.draft_id || "");
                  state.roll.leg1OrderId = Number(out.order_id || 0);
                  state.roll.leg1Qty = Number(frozenBody.qty || state.qty || 1);
                  state.roll.leg1Filled = 0;
                  refreshRollFill();
                } else if (state.roll.step === 2 && frozenBody.intent === "open") {
                  state.roll = null;
                }
              }
            }
            syncPanelSnapshot();
            if (typeof window !== "undefined" && window.DeskPanel && window.DeskPanel.onTicketCommitted) {
              window.DeskPanel.onTicketCommitted(state.symbol);
            }
            loadContext({ seedMode: "none" });
          }
        } catch (_err) {
          toast("提交失败");
        } finally {
          state.busy = false;
          if (b) b.disabled = false;
        }
      };
    }

    async function onPreviewOrSubmit(mode) {
      if (state.busy) return;
      if (mode !== "preview" && state.roll && state.roll.active && state.roll.step === 2 && state.intent === "open") {
        if (Number(state.roll.leg1Filled || 0) <= 0) {
          toast("展期第 1 腿尚未成交，暂不允许提交第 2 腿");
          return;
        }
        if (Number(state.qty || 0) > Number(state.roll.leg1Filled || 0)) {
          state.qty = Number(state.roll.leg1Filled);
          render();
          toast("展期第 2 腿数量不得超过第 1 腿实际成交数量");
          return;
        }
      }
      state.busy = true;
      try {
        const bodyPayload = payload();
        const out = await post("/api/order-ticket/preview", bodyPayload);
        if (!out.ok || !out.sheet) {
          toast(out.message || "");
          return;
        }
        state.previewId = String(out.preview_id || "");
        const frozen = Object.assign({}, out.canonical_payload || bodyPayload, state.previewId ? { preview_id: state.previewId } : {});
        showSheet(out.sheet, state.side === "buy", frozen, { previewMode: mode === "preview", aiInitiated: false });
      } catch (_err) {
        toast("预览失败");
      } finally {
        state.busy = false;
      }
    }

    async function onSubmit() {
      return onPreviewOrSubmit("submit");
    }

    function openServerPreview(rec) {
      if (!rec || !rec.sheet) return;
      const p = rec.canonical_payload || {};
      const diff = applyParsedPayload(p, p.utterance || "", {
        source: rec.source || "ai_preview",
        previewId: rec.preview_id || "",
        aiInitiated: !!rec.ai_initiated,
      });
      render();
      if (diff.symChanged || diff.secChanged || !state.last) {
        loadContext({ seedMode: "none" });
      }
      const frozen = Object.assign({}, p, rec.preview_id ? { preview_id: rec.preview_id } : {}, rec.ai_initiated ? { ai_initiated: true } : {});
      showSheet(rec.sheet, String(p.side || rec.sheet.side || "BUY").toUpperCase() === "BUY", frozen, { aiInitiated: !!rec.ai_initiated });
    }

    async function onVoiceParse() {
      const text = (state.voiceText || "").trim();
      if (!text || state.busy) return;
      state.busy = true;
      state.voiceMsg = "";
      render();
      try {
        const out = await post("/api/voice-order/parse", { text, symbol: state.symbol });
        if (!out.ok && out.kind === "range_strategy" && out.range_query && typeof window !== "undefined" && window.DeskRangePricer) {
          const rq = out.range_query;
          if (rq.symbol && rq.symbol !== state.symbol) switchSymbol(rq.symbol);
          const pricerRes = await window.DeskRangePricer.requestRangePricer({
            symbol: rq.symbol || state.symbol,
            low_price: rq.low_price,
            high_price: rq.high_price,
            qty: rq.qty || 1,
            include_0dte: !!rq.include_0dte,
          });
          state.rangeOpen = true;
          state.rangeResult = pricerRes;
          if (pricerRes && pricerRes.ok) {
            const bKey = (rq.direction === "put" ? "put_" : "call_")
              + (rq.execution_plan === "bracket_auto_exit" ? "current_spot" : "range_edge");
            const pickedBucket = (pricerRes.scenarios || {})[bKey] || {};
            if (rq.want_auto_preview && rq.direction !== "both" && rq.qty > 0 && pickedBucket.best_roi) {
              const cand = pickedBucket.best_roi;
              const pvOut = await window.DeskRangePricer.openPreviewForCandidate({
                symbol: cand.symbol,
                plan_id: pricerRes.plan_id,
                candidate_id: cand.candidate_id,
                execution_plan: rq.execution_plan || "conditional_entry",
                qty: rq.qty,
                stop_loss_price: rq.stop_loss_price || undefined,
                utterance: text,
                ai_initiated: true,
              });
              state.voiceMsg = (pvOut && pvOut.ok)
                ? "已弹出服务端锁定预览窗，请核对买卖价并点击「确认提交」"
                : ((pvOut && (pvOut.message || pvOut.error)) || "已生成高低点对比方案，请在下方确认");
            } else {
              state.voiceMsg = rq.direction === "both"
                ? "已计算看涨与看跌最优买卖价方案，请核对方向并点击预览"
                : "已计算最优期权买卖价，请核对张数并点击预览下单";
            }
          } else {
            state.voiceMsg = (pricerRes && (pricerRes.error || pricerRes.message)) || "高低点测算失败";
          }
          render();
          return;
        }
        if (!out.ok || !out.sheet) {
          if (out.partial) {
            const diff = applyParsedPayload(out.partial, text);
            if (diff.symChanged || diff.secChanged) {
              loadContext({ seedMode: "none" });
              if (state.secType === "OPT") loadOptionChain(state.optExpiry, { seedMode: "none" });
            }
          }
          state.voiceMsg = out.message || "未能识别完整下单指令";
          render();
          return;
        }
        applyParsedPayload(out.payload, text);
        render();
        loadContext({ seedMode: "none" });
        if (state.secType === "OPT" && !optHelper()) loadOptionChain(state.optExpiry, { seedMode: "none" });
        showSheet(out.sheet, String(out.payload.side || "BUY").toUpperCase() === "BUY", out.payload);
      } catch (_err) {
        state.voiceMsg = "语音解析请求失败";
        render();
      } finally {
        state.busy = false;
      }
    }

    function toggleVoiceListen() {
      const SR = typeof window !== "undefined" && (window.SpeechRecognition || window.webkitSpeechRecognition);
      if (!SR) {
        state.voiceMsg = "浏览器不支持麦克风识别，可直接输入或使用系统听写";
        render();
        return;
      }
      if (state.voiceListening && recognition) {
        recognition.stop();
        state.voiceListening = false;
        render();
        return;
      }
      recognition = new SR();
      recognition.lang = "zh-CN";
      recognition.interimResults = true;
      recognition.maxAlternatives = 1;
      state.voiceListening = true;
      state.voiceMsg = "";
      render();
      let voiceFinal = "";
      recognition.onresult = (ev) => {
        let interim = "";
        let finalized = "";
        for (let i = 0; i < ev.results.length; i++) {
          const seg = ev.results[i][0].transcript || "";
          if (ev.results[i].isFinal) finalized += seg;
          else interim += seg;
        }
        voiceFinal = finalized.trim();
        state.voiceText = (finalized + interim).trim();
        const inp = el.querySelector("[data-f='voiceText']");
        if (inp) inp.value = state.voiceText;
      };
      recognition.onerror = () => {
        state.voiceListening = false;
        state.voiceMsg = "麦克风识别失败，请检查权限或直接输入";
        render();
      };
      recognition.onend = () => {
        state.voiceListening = false;
        if (voiceFinal) state.voiceText = voiceFinal;
        render();
        if (voiceFinal) onVoiceParse();
      };
      recognition.start();
    }

    function switchSymbol(rawSym) {
      const nextSym = String(rawSym || "").trim().toUpperCase();
      if (!nextSym || nextSym === state.symbol) return;
      invalidatePreview();
      state.symbol = nextSym;
      state.draftId = "";
      state.draftShortId = "";
      state.draftBasis = "";
      state.draftExpired = false;
      state.draftState = "";
      state.draftWarning = "";
      state.optExpiry = "";
      state.optStrike = 0;
      state.optConId = 0;
      clearSymbolQuotes();
      notifySymbolChange(state.symbol);
      loadContext({ seedMode: "default" });
      if (state.secType === "OPT") loadOptionChain("", { seedMode: "default" });
    }

    function selectContract(spec) {
      if (!spec || !spec.symbol) return;
      const nextSym = String(spec.symbol).trim().toUpperCase();
      const nextSec = String(spec.secType || "STK").toUpperCase() === "OPT" ? "OPT" : "STK";
      const action = String(spec.action || "row").toLowerCase();
      const symChanged = nextSym !== state.symbol;

      invalidatePreview();
      state.symbol = nextSym;
      state.secType = nextSec;
      state.open = true;
      state.draftId = "";
      state.draftShortId = "";
      state.draftBasis = "";
      state.draftExpired = false;
      state.draftState = "";
      state.draftWarning = "";
      state.voiceMsg = "";
      state.voiceSource = "ticket";
      state.utterance = "";
      if (symChanged) clearSymbolQuotes();
      if (spec.name) state.name = String(spec.name);
      if (spec.position) {
        state.position = {
          qty: Number(spec.position.qty || 0),
          avg: Number(spec.position.avg || 0),
          pnl: Number(spec.position.pnl || 0),
          sec_type: nextSec,
          multiplier: Number(spec.position.multiplier || (nextSec === "OPT" ? 100 : 1)),
        };
      } else {
        state.position = null;
      }
      const mktPx = Number(spec.marketPrice || 0);
      if (nextSec === "OPT") {
        state.optExpiry = normExpiry(spec.expiry);
        state.optStrike = Number(spec.strike || 0);
        state.optRight = normRight(spec.right);
        state.optConId = Number(spec.conId || spec.con_id || 0);
        state.optChainOpen = false;
        state.rth = false;
        if (spec.optQuote && typeof spec.optQuote === "object") {
          state.optBid = Number(spec.optQuote.bid || 0);
          state.optAsk = Number(spec.optQuote.ask || 0);
          state.optLast = Number(spec.optQuote.last || 0);
          state.optDelta = spec.optQuote.delta != null ? spec.optQuote.delta : null;
          state.optIv = spec.optQuote.iv != null ? spec.optQuote.iv : null;
        }
        const optInitPx = Number(spec.limitPrice || mktPx || 0);
        if (optInitPx > 0) {
          state.optLast = mktPx > 0 ? r2(mktPx) : state.optLast;
          state.lmt = r2(optInitPx);
        }
        if (!["LMT", "STP LMT", "LIT", "TRAIL LIMIT", "OCA"].includes(state.type)) state.type = "LMT";
      } else {
        state.optStrike = 0;
        state.optConId = 0;
        state.optChainOpen = false;
        state.undTrigOn = false;
        if (mktPx > 0) {
          state.last = r2(mktPx);
          state.lmt = r2(mktPx);
        }
      }

      let seedMode = "default";
      if (action === "close") {
        enterCloseMode(Number(spec.limitPrice || mktPx || 0));
        seedMode = "close";
      } else if (action === "oca") {
        enterOcaMode(Number(spec.limitPrice || mktPx || 0));
        seedMode = "oca";
      } else if (action === "roll") {
        enterRollMode(Number(spec.limitPrice || mktPx || 0));
        seedMode = "roll";
      } else if (action === "buy") {
        state.intent = "open";
        state.side = "buy";
        if (state.type === "OCA") state.type = "LMT";
        state.qty = nextSec === "OPT" ? 1 : 100;
        seedMode = Number(spec.limitPrice || mktPx || 0) > 0 && nextSec === "OPT" ? "none" : "default";
      } else if (action === "sell") {
        state.intent = "open";
        state.side = "sell";
        if (state.type === "OCA") state.type = "LMT";
        state.qty = state.position && state.position.qty > 0
          ? Math.max(1, Math.round(Math.abs(state.position.qty)))
          : (nextSec === "OPT" ? 1 : 100);
        seedMode = Number(spec.limitPrice || mktPx || 0) > 0 && nextSec === "OPT" ? "none" : "default";
      } else {
        state.intent = "open";
        if (state.type === "OCA") state.type = "LMT";
        state.side = state.position && state.position.qty > 0 ? "sell" : "buy";
        state.qty = state.position && state.position.qty
          ? Math.max(1, Math.round(Math.abs(state.position.qty)))
          : (nextSec === "OPT" ? 1 : 100);
        seedMode = Number(spec.limitPrice || mktPx || 0) > 0 && nextSec === "OPT" ? "none" : "default";
      }

      root.dataset.symbol = state.symbol;
      if (root.setAttribute) root.setAttribute("data-symbol", state.symbol);
      if (symChanged) notifySymbolChange(state.symbol);
      render();
      loadContext({ seedMode });
      if (nextSec === "OPT" && !optHelper()) loadOptionChain(state.optExpiry, { seedMode });
    }

    function applyDraft(data) {
      if (!data || typeof data !== "object") return;
      invalidatePreview();
      const nextSym = String(data.symbol || state.symbol || "AAPL").trim().toUpperCase();
      if (nextSym !== state.symbol) {
        state.symbol = nextSym;
        clearSymbolQuotes();
      }
      state.secType = String(data.sec_type || "STK").toUpperCase() === "OPT" ? "OPT" : "STK";
      state.open = true;
      state.draftId = String(data.draft_id || "");
      state.draftShortId = String(data.short_id || "");
      state.draftBasis = String(data.price_basis_zh || "");
      state.draftExpired = !!data.expired;
      state.draftState = String(data.state || "");
      state.draftWarning = data.expired
        ? "该草稿已过期，提交前请重新核对预览"
        : (state.draftState && state.draftState !== "DRAFT" && state.draftState !== "PENDING_CONFIRM"
            ? "草稿状态已变更为 " + String(data.state_zh || state.draftState)
            : "");
      state.voiceSource = "ticket";
      state.utterance = "";
      state.side = String(data.side || "BUY").toUpperCase() === "SELL" ? "sell" : "buy";
      state.qty = Math.max(1, Math.round(Number(data.qty || 1)));
      state.type = String(data.order_type || "LMT").toUpperCase();
      state.intent = data.oca_pair || state.type === "OCA" ? "oca_tp_sl" : (data.intent || "open");
      if (data.price != null && !isNaN(Number(data.price))) state.lmt = r2(data.price);
      if (data.stop_price != null && !isNaN(Number(data.stop_price))) state.stp = r2(data.stop_price);
      if (data.trailing_percent != null) {
        state.trailMode = "pct";
        state.trailVal = Number(data.trailing_percent);
      } else if (data.trail_amount != null) {
        state.trailMode = "amt";
        state.trailVal = Number(data.trail_amount);
      }
      if (data.lmt_price_offset != null) state.lmtOffset = Number(data.lmt_price_offset);
      if (data.tif) state.tif = String(data.tif).toUpperCase();
      if (data.good_till_date) state.gtd = String(data.good_till_date);
      state.rth = !!data.outside_rth;
      state.tp = !!data.take_profit;
      state.sl = !!data.stop_loss;
      if (data.take_profit_price != null && !isNaN(Number(data.take_profit_price))) state.tpPx = r2(data.take_profit_price);
      if (data.stop_loss_price != null && !isNaN(Number(data.stop_loss_price))) state.slPx = r2(data.stop_loss_price);
      if (data.stop_loss_limit != null && !isNaN(Number(data.stop_loss_limit))) state.slLmt = r2(data.stop_loss_limit);
      state.condCancel = !!data.conditions_cancel_order;
      state.condIgnoreRth = !!data.conditions_ignore_rth;
      let rawUnd = data.underlying_trigger || null;
      if (state.type === "OCA") {
        state.conds = [];
        state.undTrigOn = false;
      } else if (Array.isArray(data.conditions)) {
        state.conds = [];
        data.conditions.forEach((c) => {
          if (c && c.is_underlying && !rawUnd) {
            rawUnd = { op: c.op || "le", price: c.v };
            return;
          }
          if (c) state.conds.push({ k: c.k || "px", op: c.op || "ge", v: c.v, conj: c.conj || "and" });
        });
      } else {
        state.conds = [];
      }
      if (state.secType === "OPT") {
        state.optExpiry = normExpiry(data.expiry);
        state.optStrike = Number(data.strike || 0);
        state.optRight = normRight(data.right);
        state.optConId = Number(data.con_id || 0);
        if (state.type !== "OCA" && rawUnd && rawUnd.price) {
          state.undTrigOn = true;
          state.undTrigOp = rawUnd.op || "le";
          state.undTrigPx = r2(rawUnd.price);
        } else {
          state.undTrigOn = false;
        }
      } else {
        state.optConId = 0;
        state.undTrigOn = false;
      }
      notifySymbolChange(state.symbol);
      render();
      loadContext({ seedMode: "none" });
      if (state.secType === "OPT") loadOptionChain(state.optExpiry, { seedMode: "none" });
    }

    el.addEventListener("click", (e) => {
      const rpRun = e.target.closest("[data-rp-run]");
      if (rpRun && typeof window !== "undefined" && window.DeskRangePricer) {
        const calcBox = rpRun.closest("[data-rp-calc]");
        const lowIn = calcBox ? calcBox.querySelector("[data-rp-f='low']") : null;
        const highIn = calcBox ? calcBox.querySelector("[data-rp-f='high']") : null;
        const qtyIn = calcBox ? calcBox.querySelector("[data-rp-f='qty']") : null;
        const incIn = calcBox ? calcBox.querySelector("[data-rp-f='inc0']") : null;
        rpRun.disabled = true;
        window.DeskRangePricer.requestRangePricer({
          symbol: state.symbol,
          low_price: lowIn ? Number(lowIn.value) : 0,
          high_price: highIn ? Number(highIn.value) : 0,
          qty: qtyIn ? Math.max(1, Number(qtyIn.value || 1)) : 1,
          include_0dte: !!(incIn && incIn.checked),
        })
          .then((res) => {
            rpRun.disabled = false;
            state.rangeResult = res;
            render();
          })
          .catch(() => {
            rpRun.disabled = false;
          });
        return;
      }
      const b = e.target.closest("[data-o]");
      if (!b || b.disabled) return;
      const k = b.dataset.o;
      if (k === "drawerclose") {
        if (typeof CustomEvent === "function" && root.dispatchEvent) {
          try { root.dispatchEvent(new CustomEvent("ot:drawerclose", { bubbles: true })); } catch (_e) {}
        }
        if (typeof window !== "undefined" && window.DeskBooks && window.DeskBooks.setDrawer) {
          window.DeskBooks.setDrawer(false);
        }
        return;
      }
      if (k === "clrdraft") {
        invalidatePreview();
        state.draftId = "";
        state.draftShortId = "";
        state.draftBasis = "";
        state.draftExpired = false;
        state.draftState = "";
        state.draftWarning = "";
        if (typeof location !== "undefined" && location.hash && location.hash.indexOf("draft=") >= 0) {
          location.hash = "positions";
        }
      } else if (k === "sec") {
        invalidatePreview();
        const next = b.dataset.v === "OPT" ? "OPT" : "STK";
        if (state.secType !== next) {
          state.secType = next;
          state.open = true;
          state.qty = next === "OPT" ? 1 : 100;
          if (next === "OPT") {
            state.rth = false;
            if (!["LMT", "STP LMT", "LIT", "TRAIL LIMIT", "OCA"].includes(state.type)) state.type = "LMT";
            if (!optHelper()) {
              state.optChainOpen = true;
              loadOptionChain(state.optExpiry, { seedMode: "default" });
              return;
            }
            loadContext({ seedMode: "default" });
            return;
          } else {
            stopOptPoller();
            state.undTrigOn = false;
            loadContext({ seedMode: "default" });
            return;
          }
        }
      } else if (k === "openwidechain") {
        if (typeof window !== "undefined" && window.DeskOptions && window.DeskOptions.openStockChain) {
          window.DeskOptions.openStockChain(state.symbol, { expiry: state.optExpiry, centerStrike: state.optStrike });
        }
        return;
      } else if (k === "pickcon") {
        state.optConId = Number(b.dataset.cid || 0);
        state.optAmbiguous = false;
        loadContext({ seedMode: "default" });
        return;
      } else if (k === "rangetoggle") {
        state.rangeOpen = !state.rangeOpen;
      } else if (k === "vtoggle") {
        state.voiceOpen = !state.voiceOpen;
      } else if (k === "vlisten") {
        toggleVoiceListen();
        return;
      } else if (k === "vparse") {
        onVoiceParse();
        return;
      } else if (k === "optchain") {
        state.optChainOpen = !state.optChainOpen;
        if (state.optChainOpen && !state.optRows.length) {
          loadOptionChain(state.optExpiry, { seedMode: "none" });
          return;
        }
      } else if (k === "pickopt") {
        const st = Number(b.dataset.st || 0);
        const r = b.dataset.r === "P" ? "P" : "C";
        const row = state.optRows.find((x) => Math.abs(x.strike - st) < 1e-4);
        const leg = row ? (r === "C" ? row.call : row.put) : {};
        state.optStrike = st;
        state.optRight = r;
        state.optBid = Number((leg && leg.bid) || 0);
        state.optAsk = Number((leg && leg.ask) || 0);
        state.optLast = Number((leg && leg.last) || 0);
        state.optIv = leg && leg.iv != null ? leg.iv : null;
        state.optDelta = leg && leg.delta != null ? leg.delta : null;
        const mid = optMid();
        if (mid > 0) {
          if (state.type === "OCA") seedOcaPrices(mid);
          else state.lmt = mid;
        }
        loadContext({ seedMode: "none" });
      } else if (k === "pxbid" && state.optBid > 0) {
        state.lmt = r2(state.optBid);
      } else if (k === "pxask" && state.optAsk > 0) {
        state.lmt = r2(state.optAsk);
      } else if (k === "pxmid" && state.optBid > 0 && state.optAsk > 0) {
        state.lmt = r2((state.optBid + state.optAsk) / 2);
      } else if (k === "pxmidm1" && state.optBid > 0 && state.optAsk > 0) {
        const m = r2((state.optBid + state.optAsk) / 2);
        const stpSz = activeStepSize("lmt", m);
        state.lmt = optHelper() ? optHelper().roundOptionPrice(m - stpSz, stpSz) : Math.max(stpSz, r2(m - stpSz));
      } else if (k === "pxmidp1" && state.optBid > 0 && state.optAsk > 0) {
        const m = r2((state.optBid + state.optAsk) / 2);
        const stpSz = activeStepSize("lmt", m);
        state.lmt = optHelper() ? optHelper().roundOptionPrice(m + stpSz, stpSz) : r2(m + stpSz);
      } else if (k === "pxnat") {
        const nat = state.side === "buy" ? state.optAsk : state.optBid;
        if (nat > 0) state.lmt = r2(nat);
      } else if (k === "qset") {
        const nextQ = Math.max(1, Math.round(Number(b.dataset.q || 1)));
        state.qty = nextQ;
      } else if (k === "side") {
        if (state.open && state.side === b.dataset.v && state.type !== "OCA") return;
        state.open = true;
        state.intent = "open";
        if (state.type === "OCA") state.type = "LMT";
        state.side = b.dataset.v;
        state.tp = false;
        state.sl = false;
        const sideRef = state.secType === "OPT" ? (optMid() || state.lmt || 0) : (state.last || state.lmt || 0);
        if (sideRef > 0) {
          state.stp = Math.max(activeStepSize("stp", sideRef), r2(sideRef * (state.side === "buy" ? 1.02 : 0.98)));
        }
      } else if (k === "close" && state.position) {
        enterCloseMode(state.secType === "OPT" ? (optMid() || state.lmt) : state.last);
      } else if (k === "oca" && state.position) {
        enterOcaMode(state.secType === "OPT" ? (optMid() || state.lmt) : state.last);
      } else if (k === "roll" && state.secType === "OPT" && state.position) {
        enterRollMode(optMid() || state.lmt);
      } else if (k === "rollcancel") {
        state.roll = null;
      } else if (k === "rollcheck") {
        refreshRollFill();
        return;
      } else if (k === "rollstep2" && state.roll && state.roll.active && state.roll.leg1Filled > 0) {
        state.open = true;
        state.intent = "open";
        state.type = "LMT";
        state.side = state.roll.openSide || "buy";
        state.qty = Math.max(1, Math.min(Number(state.roll.leg1Filled), Number(state.roll.leg1Qty || state.roll.leg1Filled)));
        state.optStrike = 0;
        state.optConId = 0;
        state.lmt = 0;
      } else if (k === "tmode") {
        state.trailMode = b.dataset.v === "amt" ? "amt" : "pct";
      } else if (k === "dec" || k === "inc") {
        const f = b.dataset.f;
        const d = k === "inc" ? 1 : -1;
        if (f === "qty") state.qty = Math.max(1, state.qty + d);
        else {
          const stpSz = activeStepSize(f, state[f]);
          state[f] = Math.max(stpSz, r2((state[f] || 0) + d * stpSz));
        }
      } else if (k === "adv") state.adv = !state.adv;
      else if (k === "tif") {
        state.tif = b.dataset.v;
        if (state.tif === "GTD" && !state.gtd) state.gtd = defaultTime();
      } else if (k === "addcond") {
        if (state.type !== "OCA") state.conds.push(blankCond());
      } else if (k === "rmcond") state.conds.splice(Number(b.dataset.i), 1);
      else if (k === "cinc" || k === "cdec") {
        const row = state.conds[Number(b.dataset.i)];
        if (!row || row.k === "time") return;
        const dir = k === "cinc" ? 1 : -1;
        if (row.k === "vol") row.v = Math.max(0, Math.round(Number(row.v) || 0) + dir * 100);
        else {
          const floor = row.k === "pct" ? -100 : 0.01;
          row.v = Math.max(floor, r2((Number(row.v) || 0) + dir * 0.01));
        }
      } else if (k === "preview") {
        onPreviewOrSubmit("preview");
        return;
      } else if (k === "submit") {
        onPreviewOrSubmit("submit");
        return;
      }
      invalidatePreview();
      render();
    });

    el.addEventListener("keydown", (e) => {
      if (e.key !== "Enter") return;
      const t = e.target;
      const f = t && t.dataset ? t.dataset.f : "";
      if (f === "symInput") {
        e.preventDefault();
        switchSymbol(t.value);
      } else if (f === "voiceText") {
        e.preventDefault();
        state.voiceText = t.value;
        onVoiceParse();
      }
    });

    el.addEventListener("input", (e) => {
      const t = e.target;
      const f = t.dataset.f;
      if (!f || t.type === "checkbox" || t.tagName === "SELECT") return;
      if (f === "voiceText") {
        state.voiceText = t.value;
        return;
      }
      if (f === "symInput") {
        return;
      }
      invalidatePreview();
      if (f === "gtd") {
        state.gtd = t.value;
        return;
      }
      if (f === "cv") {
        const row = state.conds[Number(t.dataset.i)];
        if (!row) return;
        if (row.k === "time") {
          row.v = t.value;
          return;
        }
        const n = parseFloat(t.value);
        if (isNaN(n)) return;
        row.v = row.k === "vol" ? Math.max(0, Math.round(n)) : n;
        return;
      }
      const n = parseFloat(t.value);
      if (isNaN(n)) return;
      state[f] = f === "qty" ? Math.max(1, Math.round(n)) : n;
      const mult = state.secType === "OPT" ? 100 : 1;
      const tot = el.querySelector("[data-d='tot']");
      if (tot) tot.textContent = fMoney(Math.abs(refPrice() * state.qty * mult)) + " USD";
      live();
    });

    el.addEventListener("change", (e) => {
      const t = e.target;
      const f = t.dataset.f;
      if (f === "symInput") {
        switchSymbol(t.value);
        return;
      }
      if (f === "pickDraft") {
        const pickedId = String(t.value || "").trim();
        if (!pickedId) return;
        fetch("/api/order-form?draft_id=" + encodeURIComponent(pickedId), { headers: { Accept: "application/json" }, credentials: "same-origin" })
          .then((r) => r.json())
          .then((body) => {
            if (body && body.ok) applyDraft(body);
            else toast((body && body.error) || "载入草稿失败");
          })
          .catch(() => toast("载入草稿失败"));
        return;
      }
      invalidatePreview();
      if (f === "optExpiry") {
        state.optExpiry = t.value;
        loadOptionChain(state.optExpiry, { seedMode: "none" });
        return;
      }
      if (f === "undTrigOn") {
        state.undTrigOn = state.type === "OCA" ? false : t.checked;
        if (state.undTrigOn && !state.undTrigPx) state.undTrigPx = r2(state.last || 0);
        render();
        return;
      }
      if (f === "undTrigOp") {
        state.undTrigOp = t.value === "ge" ? "ge" : "le";
        return;
      }
      if (f === "condCancel") {
        state.condCancel = t.checked;
        return;
      }
      if (f === "condRth") {
        state.condIgnoreRth = t.checked;
        return;
      }
      if (f === "type") {
        const picked = state.types.find((row) => row.code === t.value);
        if (!picked || !picked.enabled) {
          render();
          return;
        }
        if (t.value === "OCA") {
          enterOcaMode(state.secType === "OPT" ? (optMid() || state.lmt) : state.last);
          render();
          return;
        }
        state.type = t.value;
        if (state.intent === "oca_tp_sl") state.intent = "open";
        if (state.type !== "LMT") {
          state.tp = false;
          state.sl = false;
        }
        if (state.type === "STP LMT") {
          if (state.side === "buy" && state.lmt < state.stp) state.lmt = state.stp;
          if (state.side === "sell" && state.lmt > state.stp) state.lmt = state.stp;
        }
        render();
        return;
      }
      if (f === "rth") {
        state.rth = t.checked;
        return;
      }
      if (f === "tp" || f === "sl") {
        state[f] = t.checked;
        if (t.checked) {
          if (optHelper() && optHelper().seedTpSl) {
            const oldTp = state.tpPx;
            const oldSl = state.slPx;
            const oldSlLmt = state.slLmt;
            optHelper().seedTpSl(state);
            if (f === "tp" && oldSl > 0) { state.slPx = oldSl; state.slLmt = oldSlLmt; }
            if (f === "sl" && oldTp > 0) { state.tpPx = oldTp; }
          } else {
            const base = refPrice() || (state.secType === "OPT" ? optMid() : state.last);
            const stepSz = activeStepSize(f + "Px", base);
            const up = (f === "tp") === (state.side === "buy");
            state[f + "Px"] = Math.max(stepSz, r2(base * (up ? 1.15 : 0.85)));
          }
        }
        render();
        return;
      }
      if (f === "cconj") {
        const row = state.conds[Number(t.dataset.i)];
        if (row) row.conj = t.value === "or" ? "or" : "and";
        return;
      }
      if (f === "ck" || f === "cop") {
        const row = state.conds[Number(t.dataset.i)];
        if (!row) return;
        if (f === "cop") {
          row.op = t.value === "le" ? "le" : "ge";
          return;
        }
        const next = COND_KINDS.some(([k]) => k === t.value) ? t.value : "px";
        row.k = next;
        row.op = "ge";
        if (next === "px") row.v = r2(state.last || state.lmt || 0);
        else if (next === "pct") row.v = 1;
        else if (next === "vol") row.v = 1000;
        else if (next === "margin") row.v = 10;
        else row.v = defaultTime();
        render();
        return;
      }
      if (f === "cv") {
        const row = state.conds[Number(t.dataset.i)];
        if (!row) return;
        if (row.k === "time") {
          row.v = t.value;
          return;
        }
        const n = parseFloat(t.value);
        if (isNaN(n)) return;
        row.v = row.k === "vol" ? Math.max(0, Math.round(n)) : r2(n);
        t.value = row.k === "vol" ? String(row.v) : f2(row.v);
        return;
      }
      if (f && t.tagName === "INPUT" && f !== "voiceText" && f !== "gtd" && f !== "symInput") {
        const n = parseFloat(t.value);
        if (!isNaN(n)) state[f] = f === "qty" ? Math.max(1, Math.round(n)) : r2(n);
        t.value = f === "qty" ? state[f] : f2(state[f]);
        live();
      }
    });

    document.addEventListener("keydown", (e) => {
      const m = document.getElementById("otMask");
      if (m && m.classList.contains("on") && e.key === "Escape") {
        e.preventDefault();
        closeModal(true);
      }
    });

    const api = {
      selectContract,
      applyDraft,
      openServerPreview,
      getState: () => Object.assign({}, state),
      _root: root,
    };
    root._orderTicket = api;

    loadContext({ seedMode: "default" });
    render();
    return api;
  }

  function pickController(symbol) {
    const sym = String(symbol || "").trim().toUpperCase();
    const selectors = [
      "#books-detail-slot [data-order-ticket]",
      "#s-ticket [data-order-ticket]",
      "#desk-ticket-slot [data-order-ticket]",
      "#place-pro-ticket",
      "[data-order-ticket]",
    ];
    const nodes = [];
    selectors.forEach((sel) => {
      const found = document.querySelectorAll ? document.querySelectorAll(sel) : [];
      for (let i = 0; i < found.length; i++) {
        if (nodes.indexOf(found[i]) < 0) nodes.push(found[i]);
      }
    });
    if (sym) {
      const exact = nodes.find((n) => String((n.dataset && n.dataset.symbol) || "").toUpperCase() === sym && n._orderTicket);
      if (exact) return exact._orderTicket;
    }
    const visible = nodes.find((n) => n._orderTicket && n.offsetParent !== null);
    if (visible) return visible._orderTicket;
    const anyCtrl = nodes.find((n) => n._orderTicket);
    if (anyCtrl) return anyCtrl._orderTicket;
    const host = nodes[0] || null;
    return host ? mount(host) : null;
  }

  function openPreviewFromServer(previewRec) {
    if (!previewRec || !previewRec.sheet) return false;
    const p = previewRec.canonical_payload || {};
    const ctrl = pickController(p.symbol || "");
    if (!ctrl || !ctrl.openServerPreview) return false;
    ctrl.openServerPreview(previewRec);
    return true;
  }

  function boot() {
    document.querySelectorAll("[data-order-ticket]").forEach(mount);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
  window.IbkrOrderTicket = {
    mount,
    get: (node) => (node && node._orderTicket) || null,
    openPreviewFromServer,
  };
})();
