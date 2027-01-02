/* 合天 AI 底部悬浮命令胶囊（全线 Gemini 4 原生多模态：文字/贴图 + Option+Space 原生音频直传 + Gemini 4 Live 实时灵动条 + Tier-0 快车道 + 21 项受控系统操控）。 */
(function (root) {
  "use strict";

  var activeProvider = "auto";
  var threadMap = {};
  var autoThreads = { local: "", gemini: "", codex: "" };
  var autoPinnedCloud = false;
  var activeAutoTarget = "";
  var autoSessionId = "";
  var streamReqSeq = 0;
  var busy = false;
  var abortCtrl = null;
  var DEFAULT_PLACEHOLDER = "";
  var sheetOpen = false;
  var wideMode = false;
  var escalatedFromPet = false;

  var PROVIDER_META = {
    "gemini-4-hydrogen": { main: "Gemini 4 Hydrogen", sub: "" }, "gemini-4-carbon": { main: "深度投研 · Carbon", sub: "" },
    codex: { main: "Codex", sub: "" }, "local-fast": { main: "纯本地", sub: "" }, auto: { main: "智能路由", sub: "" }, "local-llm": { main: "本地对话", sub: "" },
  };

  var TOOL_LABELS_ZH = {
    account_overview: "账户总览", picks_and_watchlist: "自选选股", stock_decision_board: "个股看板", option_chain_lookup: "期权链查询", option_range_strategy: "区间期权测算", market_news: "市场新闻", open_orders: "活动挂单", picks_screener_rank: "选股排行", risk_and_alarms: "风控告警", order_history_trace: "委托历史", pnl_and_pairings: "盈亏配对", ops_and_daily_reports: "操作与日报", trades_and_time_analytics: "成交统计", bookkeeping_and_subbook: "账本记账", order_budget_estimate: "预算估算", system_health_and_pacing: "系统状态", ui_navigate: "页面跳转", ui_control: "界面操控", manage_watchlist: "自选管理", manage_op_report: "操作报告", manage_lot_pairing: "批次配对", manage_draft: "草稿管理", prepare_order_preview: "下单核对单", prepare_order_action_preview: "改撤核对单", manage_bookkeeping: "账本管理", manage_notices_and_sync: "通知同步", engine_control: "引擎控制", end_live_session: "结束实时通话", con_id: "合约编号", ib_order_id: "委托单号", attached_legs_zh: "附带保护单", manual_order: "外部手工单",
  };
  var TOOL_KEYS = Object.keys(TOOL_LABELS_ZH);
  var TOOL_NAME_RE = new RegExp("\\b(" + TOOL_KEYS.join("|") + ")(?:=(?:true|false))?\\b", "g");
  function humanizeToolIdentifiers(text, isStreaming) {
    if (!text) return "";
    var out = String(text).replace(TOOL_NAME_RE, function (_m, k) { return TOOL_LABELS_ZH[k] || _m; });
    if (isStreaming) {
      var tail = out.match(/[a-z][a-z0-9_]*$/);
      if (tail && tail[0].length >= 2 && TOOL_KEYS.some(function (k) { return k.indexOf(tail[0]) === 0 && k.length > tail[0].length; })) out = out.slice(0, out.length - tail[0].length);
    }
    return out;
  }

  var NON_TICKERS = {
    AI: 1, US: 1, UK: 1, EU: 1, HK: 1, ETF: 1, SEC: 1, API: 1, CLI: 1, TTS: 1, STT: 1, SSE: 1,
    MCP: 1, WS: 1, IV: 1, HV: 1, PE: 1, PB: 1, PS: 1, EPS: 1, BPS: 1, ROE: 1, ROA: 1, ROI: 1,
    CEO: 1, CFO: 1, CTO: 1, IPO: 1, USD: 1, HKD: 1, CNH: 1, CNY: 1, JPY: 1, EUR: 1, ATM: 1,
    OTM: 1, ITM: 1, DTE: 1, BUY: 1, SELL: 1, BOT: 1, SLD: 1, LMT: 1, MKT: 1, STP: 1, OCA: 1,
    DAY: 1, GTC: 1, IOC: 1, GTD: 1, RTH: 1, STK: 1, OPT: 1, TWR: 1, ADR: 1, ATR: 1, RSI: 1,
    KDJ: 1, MACD: 1, BOLL: 1, EMA: 1, VOL: 1, FIFO: 1, LOW: 1, HIGH: 1, CALL: 1, PUT: 1, HTTP: 1,
    JSON: 1, SQL: 1, CSV: 1, WAL: 1, IBKR: 0,
  };
  var BASE_KNOWN_TICKERS = {
    NVDA: 1, AAPL: 1, TSLA: 1, MSFT: 1, AMZN: 1, GOOGL: 1, GOOG: 1, META: 1, TSM: 1, AMD: 1,
    AVGO: 1, MU: 1, SNDK: 1, MSTR: 1, NFLX: 1, IBKR: 1, ANT: 1, SPCX: 1, CRWV: 1, SPY: 1,
    QQQ: 1, DIA: 1, PLTR: 1, COIN: 1, BABA: 1, ORCL: 1, INTC: 1, ARM: 1, SMCI: 1,
  };

  // 多模态附件 state
  var pendingImages = [];
  var MAX_IMAGES = 2;
  var MAX_IMAGE_BYTES = 4 * 1024 * 1024;
  var MAX_AUDIO_BYTES = 10 * 1024 * 1024;

  // Gemini Live 全双工实时语音 WebSocket 与 AudioWorklet 会话状态
  var liveSessionGen = 0;
  var liveSession = null;
  var liveCaption = "";
  var liveUserTurn = null;
  var liveBotTurn = null;
  var liveBotBuf = "";
  var liveUserBuf = "";
  var pendingVoiceProbeId = "";
  var LIVE_WS_BACKPRESSURE_BYTES = 65536;

  try {
    var savedProv = localStorage.getItem("desk.aiProvider") || "";
    var migAuto = localStorage.getItem("desk.aiProvDefaultV2") || "";
    if (!migAuto) {
      localStorage.setItem("desk.aiProvDefaultV2", "1");
      if (!savedProv || savedProv === "gemini-4-hydrogen" || savedProv === "gemini-3-flash-preview" || savedProv === "gemini-3.5-flash-lite") {
        savedProv = "auto";
        localStorage.setItem("desk.aiProvider", "auto");
      }
    }
    if (savedProv === "gemini-3-flash-preview" || savedProv === "gemini-3.5-flash-lite") {
      savedProv = "auto";
      localStorage.setItem("desk.aiProvider", "auto");
    }
    var mElInit = $("ai-model-menu");
    var mOptInit = mElInit && mElInit.querySelector ? mElInit.querySelector('[data-ai-prov="' + savedProv + '"]') : null;
    if (mOptInit && mOptInit.hidden && savedProv !== "local-llm" && savedProv !== "local-fast") {
      savedProv = "auto";
      localStorage.setItem("desk.aiProvider", "auto");
    }
    if (PROVIDER_META[savedProv]) activeProvider = savedProv;
  } catch (_e) {}

  var ACTION_TOOLS = {
    manage_watchlist: 1, manage_op_report: 1, manage_lot_pairing: 1, manage_draft: 1,
    prepare_order_preview: 1, prepare_order_action_preview: 1, manage_notices_and_sync: 1, engine_control: 1,
  };
  var PURE_UI_TOOLS = { ui_navigate: 1, ui_control: 1 };

  function $(id) {
    return document.getElementById(id);
  }

  function esc(v) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(v);
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function syncCsrfMeta(tok) {
    var clean = String(tok || "").trim();
    if (!clean || !document.querySelector) return;
    var meta = document.querySelector('meta[name="ibkr-csrf"]');
    if (meta && typeof meta.setAttribute === "function") meta.setAttribute("content", clean);
  }

  function refreshCsrfToken() {
    if (!root.fetch) return Promise.resolve("");
    return fetch("/api/ai/status", { credentials: "same-origin" })
      .then(function (r) { return r && r.ok ? r.json() : null; })
      .then(function (st) {
        var tok = st && st.csrf_token ? String(st.csrf_token).trim() : "";
        if (tok) syncCsrfMeta(tok);
        return tok;
      })
      .catch(function () { return ""; });
  }

  function csrfHeaders() {
    var hdrs = { "Content-Type": "application/json" };
    var meta = document.querySelector ? document.querySelector('meta[name="ibkr-csrf"]') : null;
    var tok = meta ? String(meta.getAttribute("content") || "").trim() : "";
    if (tok) hdrs["X-CSRF-Token"] = tok;
    return hdrs;
  }

  function currentContext() {
    var raw = String(location.hash || "").replace(/^#/, "");
    var page = raw.split("?")[0] || "positions";
    var sym = "";
    if (page.indexOf("stock/") === 0) {
      sym = decodeURIComponent(page.slice(6)).trim().toUpperCase();
      page = "stock";
    } else if (root.DeskPanel && typeof root.DeskPanel.rightPaneSymbol === "function") {
      sym = String(root.DeskPanel.rightPaneSymbol() || "").trim().toUpperCase();
    }
    var ctx = { page: page, symbol: sym };
    if (root._sTab) ctx.stock_tab = String(root._sTab);
    if (root.DeskChartConfig && typeof root.DeskChartConfig.getPeriod === "function") ctx.chart_period = String(root.DeskChartConfig.getPeriod() || "");
    if (root.SiteTheme && typeof root.SiteTheme.readPalette === "function") ctx.palette = String(root.SiteTheme.readPalette() || "");
    if (root.DeskInspector && typeof root.DeskInspector.isSideHidden === "function") ctx.inspector_open = !root.DeskInspector.isSideHidden();
    if (root.BookkeepingPage && root.BookkeepingPage._state && root.BookkeepingPage._state.tab) ctx.bookkeeping_tab = String(root.BookkeepingPage._state.tab);
    var mSt = root.OrderModal && typeof root.OrderModal.activeState === "function" ? root.OrderModal.activeState() : null;
    if (mSt) { ctx.order_modal_open = !!mSt.open; if (mSt.open && (mSt.previewId || mSt.actionPreviewId)) ctx.active_preview_id = String(mSt.previewId || mSt.actionPreviewId); }
    return ctx;
  }

  function collectKnownTickers() {
    var set = Object.assign({}, BASE_KNOWN_TICKERS);
    if (document.querySelectorAll) {
      var nodes = document.querySelectorAll("[data-symbol]");
      for (var i = 0; i < nodes.length; i++) {
        var s = String(nodes[i].getAttribute("data-symbol") || "").trim().toUpperCase();
        if (/^[A-Z][A-Z0-9.]{0,14}$/.test(s) && !NON_TICKERS[s]) set[s] = 1;
      }
    }
    return set;
  }

  function routeReasonLabel(reason) {
    var map = {
      tier0_nav: "零模型秒切页",
      tier0_quote: "本地秒查现价",
      tier0_account: "账户快照",
      tier0_alarms: "风控告警",
      tier0_picks_rank: "大盘高波排行",
      local_fast_read_nav: "极速只读 / 导航",
      local_domain_tools: "本地按域受控工具",
      local_offline_fallback_cloud: "本地离线 → 云端",
      local_error_fallback_cloud: "本地异常 → 云端",
      pinned_cloud_thread: "云端会话锁定",
      cloud_only_trigger: "云端投研 / 交易",
      prompt_too_long: "长指令 → 云端",
      cloud_default_complex: "云端综合推理",
      multimodal_cloud: "多模态 → Gemini 4",
    };
    return map[reason] || String(reason || "");
  }

  function formatRoutePill(ev) {
    var target = String((ev && ev.target) || "");
    var targetName =
      target === "tier0"
        ? "⚡ Tier-0"
        : target === "local"
          ? "本地模型"
          : target === "codex"
            ? "Codex"
            : "Gemini";
    var rText = routeReasonLabel(ev && ev.reason);
    return (
      '<div class="ai-route-pill" data-target="' +
      esc(target) +
      '">' +
      esc(targetName + (rText ? " · " + rText : "")) +
      "</div>"
    );
  }

  /* ---------------- 悬浮结果卡与 Esc 逐层收起 ---------------- */
  function showSheet(on) {
    var sheet = $("ai-sheet");
    if (!sheet) return;
    sheetOpen = !!on;
    sheet.hidden = !sheetOpen;
    if (!sheetOpen && wideMode) toggleWide(false);
    if (root.DeskCore) {
      if (sheetOpen && root.DeskCore.pushEsc) {
        root.DeskCore.pushEsc("ai-sheet", function () { showSheet(false); });
      } else if (!sheetOpen && root.DeskCore.popEsc) {
        root.DeskCore.popEsc("ai-sheet");
      }
    }
    if (sheetOpen) scrollBottom();
    if (root.DeskAIDrag && root.DeskAIDrag.sync) { root.DeskAIDrag.sync(); if (root.requestAnimationFrame) root.requestAnimationFrame(root.DeskAIDrag.sync); }
  }

  function toggleWide(force) {
    var mask = $("ai-mask");
    if (!mask) return;
    var isFloat = mask.getAttribute && mask.getAttribute("data-ai-layout") === "floating";
    if (force == null && isFloat && root.DeskAIDrag && root.DeskAIDrag.clearSize) root.DeskAIDrag.clearSize();
    wideMode = force == null ? !wideMode : !!force;
    mask.classList.toggle("is-wide", wideMode);
    var btn = $("ai-wide");
    if (btn) btn.textContent = wideMode ? "⤡ 还原" : "⤢ 宽阅";
    if (root.DeskAIDrag && root.DeskAIDrag.sync) root.DeskAIDrag.sync();
  }

  /* ---------------- 自然女声语音播报 (委托 DeskAITts) ---------------- */
  function stopSpeaking() {
    if (root.DeskAITts && root.DeskAITts.stop) {
      root.DeskAITts.stop();
      return;
    }
    if (root.speechSynthesis) {
      try { root.speechSynthesis.cancel(); } catch (_e) {}
    }
  }

  function speakText(rawMd, btnEl, onDone, extraOpts) {
    if (typeof btnEl === "function") {
      onDone = btnEl;
      btnEl = null;
    }
    var ex = extraOpts && typeof extraOpts === "object" ? extraOpts : {};
    if (root.DeskAITts && root.DeskAITts.speak) {
      root.DeskAITts.speak(rawMd, {
        btn: btnEl, onDone: onDone, auto: !!ex.auto, bypassAiAuto: !!ex.bypassAiAuto,
        provider: ex.provider || "auto", headers: csrfHeaders, refreshCsrf: refreshCsrfToken,
      });
      return;
    }
    if (onDone) onDone();
  }

  function shouldAutoSpeak(fullMd, isPureNav, always) {
    return !!(fullMd && !isPureNav && !isLiveOn() && root.DeskAITts && (always || (root.DeskAITts.isAutoEnabled && root.DeskAITts.isAutoEnabled())));
  }
  function unlockTtsAudio() { if (root.DeskAITts && root.DeskAITts.unlockAudio) root.DeskAITts.unlockAudio(); }

  function syncProviderUI() {
    var meta = PROVIDER_META[activeProvider] || PROVIDER_META["auto"];
    var mainEl = $("ai-model-main");
    var subEl = $("ai-model-sub");
    if (mainEl) mainEl.textContent = meta.main;
    if (subEl) subEl.textContent = meta.sub;
    var menu = $("ai-model-menu");
    if (menu) {
      var opts = menu.querySelectorAll("[data-ai-prov]");
      for (var i = 0; i < opts.length; i++) {
        var opProv = opts[i].getAttribute("data-ai-prov");
        opts[i].classList.toggle("on", opProv === activeProvider);
        if (opProv === "local-fast") opts[i].hidden = activeProvider !== "local-fast";
      }
    }
  }

  function isLiveOn() {
    return !!(liveSession && liveSession.state !== "stopped");
  }

  function isLiveReadyWs() {
    return !!(liveSession && liveSession.ws && liveSession.ws.readyState === 1);
  }

  function syncSendButton() {
    var btn = $("ai-send");
    var inp = $("ai-q");
    if (!btn) return;
    var liveOn = isLiveOn();
    var isStop = !!(busy || liveOn);
    var hasText = !isStop && !!((inp && String(inp.value || "").trim().length > 0) || pendingImages.length > 0);
    btn.classList.toggle("is-stop", isStop);
    btn.classList.toggle("has-text", hasText);
    btn.title = liveOn ? "挂断实时通话" : busy ? "停止当前指令" : "发送";
  }

  function resizeComposerInput() {
    var inp = $("ai-q");
    if (!inp) return;
    var mask = $("ai-mask");
    if (mask && mask.getAttribute && mask.getAttribute("data-ai-layout") === "floating") {
      inp.style.height = "28px";
    } else {
      inp.style.height = "auto";
      inp.style.height = (inp.value ? Math.min(112, Math.max(24, inp.scrollHeight)) : 24) + "px";
    }
    syncSendButton();
  }

  function syncVoiceButtons() {
    var liveBtn = $("ai-live-btn");
    if (liveBtn) {
      var on = isLiveOn();
      liveBtn.classList.toggle("is-on", on);
      liveBtn.title = on ? "点击挂断实时语音通话" : "Gemini 4 Live 全双工实时语音对话";
    }
    syncSendButton();
  }

  /* ---------------- 贴图附件管理 ---------------- */
  function renderAttachments() {
    var box = $("ai-attach");
    if (!box) return;
    if (!pendingImages.length) {
      box.hidden = true;
      box.innerHTML = "";
      syncSendButton();
      return;
    }
    box.hidden = false;
    box.innerHTML = pendingImages
      .map(function (img, idx) {
        return (
          '<div class="ai-attach-chip">' +
          '<img src="' + esc(img.previewUrl) + '" alt="截图">' +
          "<span>" + esc(img.name || "截图") + "</span>" +
          '<button type="button" data-ai-rm-img="' + idx + '" title="移除">×</button>' +
          "</div>"
        );
      })
      .join("");
    syncSendButton();
  }

  function addImageFile(file) {
    if (!file) return;
    var mime = String(file.type || "").toLowerCase();
    if (mime === "image/jpg") mime = "image/jpeg";
    if (mime !== "image/png" && mime !== "image/jpeg" && mime !== "image/webp") {
      appendSysNotice("仅支持 PNG / JPEG / WebP 截图。");
      return;
    }
    if (pendingImages.length >= MAX_IMAGES) {
      appendSysNotice("单轮最多附带 2 张截图。");
      return;
    }
    if (file.size > MAX_IMAGE_BYTES) {
      appendSysNotice("单张截图不能超过 4MB。");
      return;
    }
    var reader = new FileReader();
    reader.onload = function () {
      var url = String(reader.result || "");
      var idx = url.indexOf(",");
      if (idx < 0) return;
      pendingImages.push({
        mime_type: mime,
        data: url.slice(idx + 1),
        previewUrl: url,
        name: file.name || "截图",
      });
      renderAttachments();
    };
    reader.readAsDataURL(file);
  }

  /* ---------------- Gemini 4 Live 全双工实时双向语音流（AudioWorklet + 二进制帧） ---------------- */
  function ensureLiveBarDom(bar) {
    if (root.DeskAILiveAudio && typeof root.DeskAILiveAudio.ensureBarDom === "function") {
      root.DeskAILiveAudio.ensureBarDom(bar);
    }
  }

  function updateLiveMeters() {
    if (root.DeskAILiveAudio && typeof root.DeskAILiveAudio.updateMeters === "function") {
      root.DeskAILiveAudio.updateMeters($("ai-live-bar"), $("ai-live-meter"), $("ai-live-drop"), liveSession);
    }
  }

  function renderLiveBar(statusText) {
    var bar = $("ai-live-bar");
    var shell = $("ai-composer-shell");
    var att = $("ai-attach");
    if (!bar) return;
    var sess = liveSession;
    var active = isLiveOn();
    if (!active && !statusText) {
      bar.hidden = true;
      if (shell && shell.classList) shell.classList.remove("is-live-on");
      if (att && att.classList) att.classList.remove("is-live-hidden");
      return;
    }
    bar.hidden = false;
    if (shell && shell.classList) shell.classList.add("is-live-on");
    if (att && att.classList) att.classList.add("is-live-hidden");
    ensureLiveBarDom(bar);
    var statusEl = $("ai-live-status");
    if (statusEl) statusEl.textContent = statusText || (sess && sess.statusText) || "实时通话";
    var modeEl = $("ai-live-mode");
    if (modeEl) { modeEl.hidden = true; modeEl.textContent = ""; }
    var capEl = $("ai-live-cap");
    if (capEl) {
      var cleanCap = liveCaption ? humanizeToolIdentifiers(liveCaption) : "";
      if (cleanCap) { capEl.hidden = false; if (capEl.classList) capEl.classList.remove("is-hint"); capEl.textContent = cleanCap; }
      else if (sess && sess.state === "active") { capEl.hidden = false; if (capEl.classList) capEl.classList.add("is-hint"); capEl.textContent = "随时开口打断"; }
      else { capEl.hidden = true; capEl.textContent = ""; }
    }
    var muteBtn = $("ai-live-mute");
    if (muteBtn) { var muted = !!(sess && sess.muted); muteBtn.textContent = muted ? "已静音" : "静音"; if (muteBtn.classList) muteBtn.classList.toggle("is-muted", muted); }
    var expBtn = $("ai-live-expand");
    if (expBtn) expBtn.textContent = sheetOpen ? "收起" : "记录";
    updateLiveMeters();
  }

  function pushLiveContext() {
    if (!isLiveReadyWs()) return;
    var ctx = currentContext();
    try {
      liveSession.ws.send(JSON.stringify({ type: "context", page: ctx.page, symbol: ctx.symbol, order_modal_open: !!ctx.order_modal_open, active_preview_id: ctx.active_preview_id || "" }));
    } catch (_e) {}
  }

  var LIVE_GOODBYE_GUARD_RE = /(?:如果|假如|要是|万一|怎么说|怎么讲|英文|英语|翻译|什么意思|意思是|会不会|你会|为什么|为啥|[吗呢]\s*[?？]?$|取消|作废|止损|止盈|挂单|委托|订单|单子|仓位|持仓|平仓|清仓|股票|期权|合约|自选|提醒|通知|告警|引擎|策略|草稿|弹窗|侧边栏|边栏|图表|表格|报告|日报|记录|菜单|设置|历史|提示词|搜索|朗读|播报|(?:不要|别|勿|先别|暂不|不用|不是要)\s*(?:关|退|挂|结束|退出|切|回|停))/i;
  var LIVE_GOODBYE_RE = /^(?:(?:嗯+|噢+|哦+|好(?:的|吧|嘞|呀|啦|了)?|行(?:吧|了)?|可以(?:了|吧)?|那(?:就|先)?|先这样(?:吧|了)?|就先这样(?:吧|了)?|没事(?:了|儿了)?|不用了|聊完了|操作完了|看完了|查完了|谢谢(?:你|啦|旺财|小金)?|多谢|辛苦(?:了|啦)?|旺财(?:旺财)?)[\s,，、。.!！?？~～\-]*)*(?:拜拜|掰掰|白白|再见|bye(?:\s*[-\s]\s*bye)?|goodbye|(?:请|帮我|麻烦)?(?:把)?(?:这个|当前)?(?:实时(?:语音)?(?:对话|通话|聊天|模式)?|语音(?:对话|通话|助手)?|通话|对话)\s*(?:给\s*)?(?:关掉|关闭|关了|挂断|挂掉|挂了|结束|退出|停掉|停止)|(?:请|帮我|麻烦)?(?:关掉|关闭|关了|挂断|挂掉|挂了|结束|退出|停掉)(?:当前|这个)?(?:实时(?:语音)?(?:对话|通话|聊天|模式)?|语音(?:对话|通话)?|通话|对话)?|退下|去休息|休息去|回待命|退回待命|(?:切(?:换)?|退|转|回)(?:回|成|到|去)?\s*(?:(?:旺财|小金)(?:\s*(?:待命|等待|standby|状态))?|(?:待命|standby)(?:\s*状态)?))[吧啦呀啊嘛呢哈咯噢哦了\s,，、。.!！?？~～\-]*$/i;

  function isLiveGoodbyeTranscript(raw) {
    var clean = String(raw || "").trim();
    if (!clean || clean.length > 36) return false;
    if (LIVE_GOODBYE_GUARD_RE.test(clean)) return false;
    if (root.DeskAILiveAudio && typeof root.DeskAILiveAudio.shouldSuppressGoodbyeWhenModalOpen === "function" && root.DeskAILiveAudio.shouldSuppressGoodbyeWhenModalOpen(clean)) return false;
    return LIVE_GOODBYE_RE.test(clean);
  }

  function touchLiveActivity(sess) {
    if (!sess || liveSession !== sess || sess.state === "stopped") return;
    sess.lastActivityAt = Date.now();
    if (sess.idleWarnSec > 0 && !sess.byePending) {
      sess.idleWarnSec = 0;
      sess.statusText = "实时通话";
      renderLiveBar();
    }
  }

  var liveLoopCb = {
    isCurrent: function (s) { return liveSession === s; },
    renderBar: function () { renderLiveBar(); },
    stop: function (s, o) { stopGeminiLive(s, o); },
  };

  function stopGeminiLive(targetSession, opts) {
    var sess = liveSession;
    var la = root.DeskAILiveAudio;
    if (targetSession && sess !== targetSession) {
      if (la && la.clearLoopTimers) la.clearLoopTimers(targetSession);
      if (targetSession.state !== "stopped") {
        targetSession.state = "stopped";
        if (targetSession.audio) { try { targetSession.audio.stop(); } catch (_e) {} targetSession.audio = null; }
        if (targetSession.ws) {
          var staleWs = targetSession.ws;
          targetSession.ws = null;
          try { staleWs.onmessage = null; staleWs.onerror = null; staleWs.onclose = null; staleWs.close(); } catch (_e2) {}
        }
      }
      return;
    }
    if (!sess) { renderLiveBar(""); syncVoiceButtons(); return; }
    var hadAudio = !!sess.hadAudioStarted;
    if (la && la.clearLoopTimers) la.clearLoopTimers(sess);
    liveSession = null;
    sess.state = "stopped";
    if (sess.audio) { try { sess.audio.stop(); } catch (_e3) {} sess.audio = null; }
    if (sess.ws) {
      var ws = sess.ws;
      sess.ws = null;
      var canPark = !!(opts && (opts.manualHangup || opts.reason === "idle" || opts.switchToWake)) && root.DeskAILivePreconnect && typeof root.DeskAILivePreconnect.park === "function";
      if (canPark && root.DeskAILivePreconnect.park(ws)) {
        // 已归还预连池回落待命态，无需关闭 WS
      } else {
        try { ws.onmessage = null; ws.onerror = null; ws.onclose = null; ws.close(); } catch (_e4) {}
        if (root.DeskAILivePreconnect && typeof root.DeskAILivePreconnect.notifyCallEnded === "function") root.DeskAILivePreconnect.notifyCallEnded();
      }
    } else if (root.DeskAILivePreconnect && typeof root.DeskAILivePreconnect.notifyCallEnded === "function") {
      root.DeskAILivePreconnect.notifyCallEnded();
    }
    liveCaption = ""; liveUserTurn = null; liveBotTurn = null; liveBotBuf = ""; liveUserBuf = "";
    escalatedFromPet = false;
    renderLiveBar("");
    syncVoiceButtons();
    if (root.DeskAIWake && typeof root.DeskAIWake.resumeFromLive === "function") {
      var defCd = (root.DeskAILiveAudio && root.DeskAILiveAudio.LIVE_RESUME_COOLDOWN_MS) || 450;
      var cdMs = opts && typeof opts.cooldownMs === "number" ? opts.cooldownMs : (hadAudio ? defCd : 0);
      root.DeskAIWake.resumeFromLive({ switchToWake: !!(opts && opts.switchToWake), manualHangup: !!(opts && opts.manualHangup), cooldownMs: cdMs, reason: (opts && opts.reason) || "" });
    }
  }

  function startGeminiLive() {
    if (isLiveOn()) {
      stopGeminiLive(null, { manualHangup: true });
      return;
    }
    if (root.VoicePTT && root.VoicePTT.isActive && root.VoicePTT.isActive()) root.VoicePTT.finish("cancel");
    stopSpeaking();

    if (root.isSecureContext === false) {
      appendSysNotice("实时语音需在 localhost 或 HTTPS 安全上下文下使用。");
      return;
    }
    var AC = root.AudioContext || root.webkitAudioContext;
    if (!AC || !root.DeskAILiveAudio || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      appendSysNotice("当前浏览器不支持 Web Audio 实时语音流。");
      return;
    }

    var myGen = ++liveSessionGen;
    var barEl = $("ai-live-bar");
    var workletUrl = (barEl && barEl.getAttribute && barEl.getAttribute("data-worklet-url")) || "/static/ai-live-worklet.js";
    var sess = {
      gen: myGen, state: "starting", ws: null, audio: null, audioFmt: "json", muted: false, mode: "",
      toolsCount: 20, statusText: "连接中...", droppedFrames: 0, capRms: 0, playRms: 0, playActive: false,
      byeTimer: null, byeDebounceTimer: null, byeNoReplyTimer: null, byeDrainTimer: null,
      byePending: false, deferredBareBye: false, byeBotResponded: false, byeTurnComplete: false, endingMuted: false,
      streamEndSentOnBye: false, endSwitchToWake: false, prePcmQueue: [], preDrainTimer: null, preConsumed: false,
      lastActivityAt: Date.now(), idleTimer: null, idleWarnSec: 0, activeTools: 0, hadAudioStarted: false,
      echoGuard: (root.DeskAILiveAudio && root.DeskAILiveAudio.createEchoGuard) ? root.DeskAILiveAudio.createEchoGuard() : null,
      playTurnId: 1,
      nextTurnOnAudio: false,
    };
    liveSession = sess;

    function finalizePreBufferHandoff() {
      if (sess.preConsumed || liveSession !== sess || sess.state === "stopped") return;
      sess.preConsumed = true;
      var prePcmList = (root.DeskAIWake && typeof root.DeskAIWake.consumeLivePreBuffer === "function") ? root.DeskAIWake.consumeLivePreBuffer() : [];
      if (sess.muted || sess.endingMuted) return;
      if (prePcmList && prePcmList.length) {
        sess.prePcmQueue = prePcmList.concat(sess.prePcmQueue || []);
        touchLiveActivity(sess);
        if (root.DeskAILiveAudio && root.DeskAILiveAudio.startPrePcmDrain) {
          root.DeskAILiveAudio.startPrePcmDrain(sess, liveLoopCb.isCurrent, LIVE_WS_BACKPRESSURE_BYTES, updateLiveMeters);
        }
      } else if (root.DeskAILiveAudio && root.DeskAILiveAudio.playReadyChime) {
        if (root.DeskAILiveAudio.playReadyChime() && sess.echoGuard) sess.echoGuard.markChime();
      }
    }

    var audio = root.DeskAILiveAudio.createSession({
      workletUrl: workletUrl,
      onCaptureReady: finalizePreBufferHandoff,
      onModeChange: function (m) {
        if (liveSession !== sess || sess.state === "stopped") return;
        sess.mode = m;
        renderLiveBar();
      },
      onCaptureLevel: function (rms) {
        if (liveSession !== sess || sess.state === "stopped") return;
        sess.capRms = rms;
        if (!sess.muted && !sess.endingMuted && rms >= 0.022 && !(sess.echoGuard && sess.echoGuard.isGuarding())) touchLiveActivity(sess);
        updateLiveMeters();
      },
      onPlaybackLevel: function (info) {
        if (liveSession !== sess || sess.state === "stopped") return;
        sess.playActive = !!(info && info.active);
        sess.playRms = info ? info.rms : 0;
        if (sess.echoGuard) sess.echoGuard.updatePlayback(info);
        if (sess.playActive) {
          touchLiveActivity(sess);
          if (sess.byePending && root.DeskAILiveAudio && root.DeskAILiveAudio.markByeBotResponded) root.DeskAILiveAudio.markByeBotResponded(sess, liveLoopCb);
        }
        updateLiveMeters();
      },
      onPcmChunk: function (buf, rms) {
        if (liveSession !== sess || sess.state !== "active" || sess.muted || sess.endingMuted) return;
        if (sess.echoGuard) {
          var gate = sess.echoGuard.evaluateCapture(rms);
          if (!gate.allow) return;
          if (gate.bargeTriggered) touchLiveActivity(sess);
        }
        if (sess.prePcmQueue && sess.prePcmQueue.length > 0) {
          if (sess.prePcmQueue.length < 150) sess.prePcmQueue.push(buf);
          return;
        }
        if (root.DeskAILiveAudio && root.DeskAILiveAudio.sendPcmFrame) {
          root.DeskAILiveAudio.sendPcmFrame(sess, buf, LIVE_WS_BACKPRESSURE_BYTES, updateLiveMeters);
        }
      },
      onStreamEnd: function () {
        if (liveSession !== sess || sess.state !== "active") return;
        var ws = sess.ws;
        if (ws && ws.readyState === 1) {
          try { ws.send(JSON.stringify({ type: "audio_stream_end" })); } catch (_e) {}
        }
      },
      onEnded: function (reason) {
        if (liveSession !== sess || sess.state === "stopped") return;
        if (reason) appendSysNotice(reason);
        stopGeminiLive(sess);
      },
    });
    sess.audio = audio;

    // 必须在点击同步调用栈内创建并唤醒 AudioContext（兼容 Safari/iOS）
    if (!audio.unlockAudioContext()) {
      liveSession = null;
      sess.state = "stopped";
      appendSysNotice("当前浏览器不支持 Web Audio 实时语音流。");
      return;
    }

    var hasPendingCard = hasPendingConfirm();
    if (sheetOpen && !hasPendingCard) showSheet(false);
    syncVoiceButtons();
    renderLiveBar(sess.statusText);

    function attachLiveWs(ws) {
      ws.binaryType = "arraybuffer";
      sess.ws = ws;
      sess.statusText = "连接中...";
      syncVoiceButtons();
      renderLiveBar();

      ws.onmessage = function (ev) {
          if (liveSession !== sess || sess.state === "stopped") return;
          if (ev.data instanceof ArrayBuffer || (typeof ArrayBuffer !== "undefined" && ArrayBuffer.isView && ArrayBuffer.isView(ev.data))) {
            touchLiveActivity(sess);
            if (sess.byePending && root.DeskAILiveAudio && root.DeskAILiveAudio.markByeBotResponded) root.DeskAILiveAudio.markByeBotResponded(sess, liveLoopCb);
            if (sess.nextTurnOnAudio) { sess.playTurnId = (sess.playTurnId || 1) + 1; sess.nextTurnOnAudio = false; }
            audio.enqueuePcm24k(ev.data, undefined, sess.playTurnId);
            return;
          }
          var msg;
          try { msg = JSON.parse(ev.data); } catch (_e) { return; }
          if (!msg || typeof msg !== "object") return;
          if (msg.type === "ready") {
            sess.state = "active";
            sess.audioFmt = msg.audio_fmt === "bin" ? "bin" : "json";
            sess.toolsCount = Number(msg.tools_count) || 20;
            if (msg.output_sample_rate) audio.setOutputSampleRate(msg.output_sample_rate);
            sess.statusText = "实时通话";
            renderLiveBar();
            pushLiveContext();
            if (root.DeskAILiveAudio && root.DeskAILiveAudio.startIdleWatch) root.DeskAILiveAudio.startIdleWatch(sess, liveLoopCb);
            audio.start().then(function (res) {
              if (liveSession !== sess || sess.state === "stopped") return;
              sess.hadAudioStarted = true;
              if (res && res.mode) { sess.mode = res.mode; renderLiveBar(); }
              finalizePreBufferHandoff();
            }).catch(function () {
              if (liveSession !== sess || sess.state === "stopped") return;
              appendSysNotice("无法访问麦克风，请检查系统与浏览器麦克风权限。");
              stopGeminiLive(sess);
            });
          } else if (msg.type === "audio_meta") {
            if (msg.sample_rate) audio.setOutputSampleRate(msg.sample_rate);
          } else if (msg.type === "audio" && msg.data) {
            touchLiveActivity(sess);
            if (sess.byePending && root.DeskAILiveAudio && root.DeskAILiveAudio.markByeBotResponded) root.DeskAILiveAudio.markByeBotResponded(sess, liveLoopCb);
            if (sess.nextTurnOnAudio) { sess.playTurnId = (sess.playTurnId || 1) + 1; sess.nextTurnOnAudio = false; }
            audio.enqueuePcm24k(msg.data, msg.sample_rate, sess.playTurnId);
          } else if (msg.type === "session_end") {
            if (root.DeskAILiveAudio && root.DeskAILiveAudio.scheduleGracefulEnd) {
              root.DeskAILiveAudio.scheduleGracefulEnd(sess, { switchToWake: msg.switch_to_wake !== false, maxWaitMs: 2200 }, liveLoopCb);
            }
          } else if (msg.type === "interrupted") {
            if (sess.echoGuard) sess.echoGuard.markInterrupted();
            sess.nextTurnOnAudio = true;
            audio.clearPlayback();
            liveBotTurn = null;
            liveBotBuf = "";
          } else if (msg.type === "user_transcript" && msg.text) {
            touchLiveActivity(sess);
            liveUserBuf += msg.text;
            liveCaption = "你: " + liveUserBuf.slice(-48);
            renderLiveBar();
            if (!liveUserTurn) {
              appendUserBubble(liveUserBuf);
              var log = $("ai-log");
              liveUserTurn = log ? log.lastElementChild : null;
            } else {
              var ub = liveUserTurn.querySelector(".ai-bub");
              if (ub) ub.textContent = liveUserBuf;
            }
            scrollBottom();
            if (!sess.endingMuted) {
              if (sess.byeDebounceTimer) { clearTimeout(sess.byeDebounceTimer); sess.byeDebounceTimer = null; }
              var matchedBye = isLiveGoodbyeTranscript(liveUserBuf);
              var bareClose = matchedBye && !!(root.DeskAILiveAudio && root.DeskAILiveAudio.isAmbiguousBareCloseTranscript && root.DeskAILiveAudio.isAmbiguousBareCloseTranscript(liveUserBuf));
              sess.deferredBareBye = bareClose;
              sess.byePending = matchedBye && !bareClose;
              if (sess.byePending) {
                sess.byeDebounceTimer = setTimeout(function () {
                  sess.byeDebounceTimer = null;
                  if (liveSession === sess && sess.state !== "stopped" && sess.byePending && !sess.endingMuted && root.DeskAILiveAudio && root.DeskAILiveAudio.scheduleGracefulEnd) {
                    root.DeskAILiveAudio.scheduleGracefulEnd(sess, { switchToWake: true, maxWaitMs: 2200, noReplyMs: 900 }, liveLoopCb);
                  }
                }, 380);
              }
            }
          } else if (msg.type === "bot_transcript" && msg.text) {
            touchLiveActivity(sess);
            if (sess.deferredBareBye && !sess.endingMuted && isLiveGoodbyeTranscript(liveUserBuf) && root.DeskAILiveAudio && root.DeskAILiveAudio.scheduleGracefulEnd) {
              root.DeskAILiveAudio.scheduleGracefulEnd(sess, { switchToWake: true, maxWaitMs: 2200 }, liveLoopCb);
            }
            sess.deferredBareBye = false;
            if (sess.byePending && root.DeskAILiveAudio && root.DeskAILiveAudio.markByeBotResponded) root.DeskAILiveAudio.markByeBotResponded(sess, liveLoopCb);
            liveUserTurn = null;
            liveUserBuf = "";
            liveBotBuf += msg.text;
            var cleanBotBuf = humanizeToolIdentifiers(liveBotBuf, true);
            liveCaption = cleanBotBuf.slice(-56);
            renderLiveBar();
            if (!liveBotTurn) {
              liveBotTurn = createAssistantTurn();
              var st = liveBotTurn ? liveBotTurn.querySelector(".ai-status") : null;
              if (st) st.hidden = true;
            }
            var bb = liveBotTurn ? liveBotTurn.querySelector(".ai-bub") : null;
            if (bb) { bb.hidden = false; bb.innerHTML = renderMarkdown(cleanBotBuf); }
            scrollBottom();
          } else if (msg.type === "tool_call" && msg.tool) {
            touchLiveActivity(sess);
            if (msg.tool !== "end_live_session") sess.activeTools += 1;
            if (!liveBotTurn) liveBotTurn = createAssistantTurn();
            var toolsEl = liveBotTurn ? liveBotTurn.querySelector(".ai-tools") : null;
            if (toolsEl) {
              var tag = document.createElement("span");
              tag.className = "ai-tbadge is-act";
              tag.textContent = "⚡ " + (TOOL_LABELS_ZH[msg.tool] || msg.tool);
              toolsEl.appendChild(tag);
            }
          } else if (msg.type === "ui_done") {
            // 界面操作成功：模型不出声，响一声单音提示。静默后上游可能不发回合结束，这里就地收尾
            sess.activeTools = Math.max(0, sess.activeTools - 1);
            liveUserTurn = null;
            liveUserBuf = "";
            if (root.DeskAILiveAudio.playReadyChime([880]) && sess.echoGuard) sess.echoGuard.markChime();
            if (liveBotTurn && !liveBotBuf) {
              var doneBub = liveBotTurn.querySelector(".ai-bub");
              if (doneBub) { doneBub.hidden = false; doneBub.textContent = "✓ 已完成"; }
              var doneSt = liveBotTurn.querySelector(".ai-status");
              if (doneSt) doneSt.hidden = true;
              liveBotTurn = null;
            }
          } else if (msg.type === "unbacked_claim") {
            appendSysNotice("没查到刚才这句对应的操作记录，请以屏幕显示为准，或再说一遍。");
          } else if (msg.type === "ui_action") {
            touchLiveActivity(sess);
            if (!liveBotTurn) liveBotTurn = createAssistantTurn();
            var liveCardsEl = liveBotTurn ? liveBotTurn.querySelector(".ai-cards") : null;
            applyUiAction(msg, liveCardsEl);
          } else if (msg.type === "confirm_card") {
            touchLiveActivity(sess);
            if (!liveBotTurn) liveBotTurn = createAssistantTurn();
            var cardsEl = liveBotTurn ? liveBotTurn.querySelector(".ai-cards") : null;
            showSheet(true);
            appendConfirmCard(cardsEl, msg);
          } else if (msg.type === "turn_complete") {
            sess.activeTools = 0;
            if (sess.deferredBareBye && !sess.endingMuted && isLiveGoodbyeTranscript(liveUserBuf) && root.DeskAILiveAudio && root.DeskAILiveAudio.scheduleGracefulEnd) {
              root.DeskAILiveAudio.scheduleGracefulEnd(sess, { switchToWake: true, maxWaitMs: 2200 }, liveLoopCb);
            }
            sess.deferredBareBye = false;
            sess.nextTurnOnAudio = true;
            audio.drainPlayback();
            liveUserTurn = null;
            liveUserBuf = "";
            if (liveBotBuf) {
              var finalBotBuf = humanizeToolIdentifiers(liveBotBuf, false);
              liveCaption = finalBotBuf.slice(-56);
              var finalBb = liveBotTurn ? liveBotTurn.querySelector(".ai-bub") : null;
              if (finalBb) finalBb.innerHTML = renderMarkdown(finalBotBuf);
              renderLiveBar();
              liveBotTurn = null;
              liveBotBuf = "";
            }
            if (sess.byePending) {
              if (root.DeskAILiveAudio && root.DeskAILiveAudio.handleTurnCompleteByeDrain) {
                root.DeskAILiveAudio.handleTurnCompleteByeDrain(sess, liveLoopCb);
              }
              return;
            }
          } else if (msg.type === "go_away") {
            var tl = msg.time_left ? "（剩余 " + msg.time_left + "）" : "";
            appendSysNotice("实时语音连接即将到达上游会话时长上限" + tl + "，断开后请重新点击通话。");
          } else if (msg.type === "rate_limit" && msg.message) {
            appendSysNotice(msg.message);
          } else if (msg.type === "error") {
            appendSysNotice(msg.error || "实时语音连接失败");
            stopGeminiLive(sess);
          }
        };

        ws.onerror = ws.onclose = function (ev) {
          if (!sess.byePending) appendSysNotice("通话断了" + (ev && ev.reason ? "：" + ev.reason : "，可能是网络或服务断开") + "。要接着说请重新点通话。");
          stopGeminiLive(sess);
        };
    }

    var preHand = (root.DeskAILivePreconnect && typeof root.DeskAILivePreconnect.takeover === "function")
      ? root.DeskAILivePreconnect.takeover(currentContext())
      : null;
    if (preHand && preHand.ws) {
      attachLiveWs(preHand.ws);
      if (preHand.sendActivate()) return;
      try { preHand.ws.close(); } catch (_ePre) {}
    }

    (function reqLiveTicket(retried) {
      return fetch("/api/ai/live-ticket", { method: "POST", credentials: "same-origin", headers: csrfHeaders(), body: "{}" }).then(function (r) {
        if (r && r.status === 403 && !retried) return refreshCsrfToken().then(function (tok) { if (tok) return reqLiveTicket(true); throw new Error("会话已过期，请刷新页面重试"); });
        return r.json().catch(function () { return null; }).then(function (d) {
          if (!r.ok || !d || !d.ok || !d.ticket) throw new Error((d && d.error) || "获取实时语音票据失败");
          return d.ticket;
        });
      });
    })(false)
      .then(function (ticket) {
        if (liveSession !== sess || sess.state === "stopped") return;
        var proto = location.protocol === "https:" ? "wss:" : "ws:";
        attachLiveWs(new WebSocket(proto + "//" + location.host + "/api/ai/live-ws?ticket=" + encodeURIComponent(ticket) + "&audio=bin"));
      })
      .catch(function (err) {
        if (liveSession !== sess || sess.state === "stopped") return;
        appendSysNotice((err && err.message) || "实时语音初始化失败");
        stopGeminiLive(sess);
      });
  }

  /* ---------------- Markdown（委托 ai-prompts.js） ---------------- */
  function renderMarkdown(text) {
    if (root.DeskAIPrompts && typeof root.DeskAIPrompts.renderMarkdown === "function") {
      return root.DeskAIPrompts.renderMarkdown(text, collectKnownTickers(), NON_TICKERS, esc);
    }
    return "<div>" + esc(text).replace(/\r?\n/g, "<br>") + "</div>";
  }

  function renderQuickBar() {
    if (root.DeskAIPrompts && root.DeskAIPrompts.isOpen && root.DeskAIPrompts.isOpen()) root.DeskAIPrompts.render();
  }

  function renderEmptyHint() {
    var log = $("ai-log");
    if (!log || log.children.length) return;
    var voice = !root.featureOn || root.featureOn("voice");
    log.innerHTML = '<div class="ai-welcome">' +
      '<div class="ai-wt">AI 副驾' + (voice ? " · 本机语音 + 多模态" : "") + "</div>" +
      '<div class="ai-ws">' + (voice ? "• <b>全局空格按住说</b>：在非输入区按住 <b>Space</b> 说话，松开即自动发送执行<br>" : "") +
      "• <b>文字与贴图</b>：支持 Cmd+V 粘贴或点左 <b>+</b> 上传截图" +
      (voice ? "<br>• <b>实时双工通话</b>：点 <b>✦</b> 启动 Gemini 4 Live" : "") + "</div>" +
      "</div>";
  }

  function scrollBottom() {
    var log = $("ai-log");
    if (log) log.scrollTop = log.scrollHeight;
  }

  function appendSysNotice(text) {
    showSheet(true);
    var log = $("ai-log");
    if (!log) return;
    var w = log.querySelector(".ai-welcome");
    if (w) w.remove();
    var div = document.createElement("div");
    div.className = "ai-msg ai-bot";
    div.innerHTML = '<div class="ai-bub"><span class="lg-down">' + esc(text) + "</span></div>";
    log.appendChild(div);
    scrollBottom();
    return div;
  }

  function appendUserBubble(text, attCount) {
    var log = $("ai-log");
    if (!log) return;
    var w = log.querySelector(".ai-welcome");
    if (w) w.remove();
    var label = text || (attCount ? "[原生多模态提问]" : "");
    var div = document.createElement("div");
    div.className = "ai-msg ai-user";
    div.innerHTML = '<div class="ai-bub">' + esc(label) + "</div>";
    log.appendChild(div);
    scrollBottom();
    return div;
  }

  function createAssistantTurn() {
    var log = $("ai-log");
    if (!log) return null;
    var w = log.querySelector(".ai-welcome");
    if (w) w.remove();
    var div = document.createElement("div");
    div.className = "ai-msg ai-bot";
    div.innerHTML =
      '<div class="ai-tools"></div>' +
      '<div class="ai-status">正在思考...</div>' +
      '<div class="ai-bub" hidden></div>' +
      '<button type="button" class="ai-spk" data-ai-speak hidden>🔈 朗读摘要</button>' +
      '<div class="ai-cards"></div>';
    log.appendChild(div);
    scrollBottom();
    return div;
  }

  function handleAiPanelMode(ap) {
    var wk = root.DeskAIWake;
    if (ap === "open") { if (wk && wk.isPetMode && wk.isPetMode() && wk.exitPetMode) wk.exitPetMode(true); setPetCollapsed(false, true); }
    else if (ap === "close" || ap === "minimize_to_pet") { if (wk && wk.isActive && wk.isActive() && wk.enterPetMode) wk.enterPetMode("已收起 AI 对话 · 旺财待命中", 2400); else setPetCollapsed(true, false); }
    else if (ap === "new_chat") { setPetCollapsed(false, true); resetChat(); }
    else if (ap === "wide_on" || ap === "wide_off" || ap === "toggle_wide") { setPetCollapsed(false, true); toggleWide(ap === "wide_on" ? true : (ap === "wide_off" ? false : undefined)); }
    else if (ap === "open_prompts") { setPetCollapsed(false, true); if (root.DeskAIPrompts && root.DeskAIPrompts.open) root.DeskAIPrompts.open(); else if (root.DeskAIPrompts && root.DeskAIPrompts.toggle) root.DeskAIPrompts.toggle(); }
    else if (ap === "close_prompts") { if (root.DeskAIPrompts && root.DeskAIPrompts.close) root.DeskAIPrompts.close(); }
    else if (ap === "tts_on" || ap === "tts_off") { if (root.DeskAITts && root.DeskAITts.setAutoEnabled) root.DeskAITts.setAutoEnabled(ap === "tts_on"); }
    else if (ap === "collapse_sheet") { showSheet(false); }
    else if (ap === "open_history" || ap === "close_history" || ap === "toggle_history") { var hm = $("ai-hist-menu"); if (hm) { var openH = ap === "open_history" ? true : (ap === "close_history" ? false : !!hm.hidden); if (openH) { setPetCollapsed(false, true); refreshHistoryMenu(); } hm.hidden = !openH; } }
  }

  function handleLiveDialogMode(mode) {
    if (mode === "start" && !isLiveOn()) {
      var wk = root.DeskAIWake;
      if (wk && wk.handoffToGeminiLive && (wk.isActive() || (wk.canAutoResume && wk.canAutoResume()))) wk.handoffToGeminiLive();
      else startGeminiLive();
    } else if ((mode === "stop" || mode === "stop_to_wake") && isLiveOn()) {
      stopGeminiLive(null, { switchToWake: mode === "stop_to_wake" });
    }
  }

  if (root.DeskAIUIRegistry) {
    if (root.DeskAIUIRegistry.setAiPanelHandler) root.DeskAIUIRegistry.setAiPanelHandler(handleAiPanelMode);
    if (root.DeskAIUIRegistry.setLiveDialogHandler) root.DeskAIUIRegistry.setLiveDialogHandler(handleLiveDialogMode);
  }

  function applyUiAction(act, cardsEl) {
    if (!act || typeof act !== "object") return { ok: false, code: "invalid_event" };
    // 物理双轨互斥隔离（ADR-0025 B-F1）：含 ui_control 的事件严禁进入交易桥，仅入纯视图总线并做混合载荷整包拒绝
    function handleUiSettlement(res) {
      if (res && res.ok === false && res.error) {
        appendSysNotice("界面操控未执行：" + res.error);
      }
    }
    if (act.ui_control) {
      if (root.DeskAIUIRegistry && typeof root.DeskAIUIRegistry.applyPureUiEvent === "function") {
        var ucRes = root.DeskAIUIRegistry.applyPureUiEvent(act, handleUiSettlement);
        if (ucRes && !ucRes.deferred) handleUiSettlement(ucRes);
        return ucRes;
      }
      return { ok: false, code: "registry_unavailable" };
    }
    if (root.DeskAIOrderBridge && typeof root.DeskAIOrderBridge.applyOrderOrDataEvent === "function") {
      root.DeskAIOrderBridge.applyOrderOrDataEvent(act, cardsEl, {
        showSheet: showSheet,
        createAssistantTurn: createAssistantTurn,
      });
    }
    if (root.DeskAIUIRegistry && typeof root.DeskAIUIRegistry.applyPureUiEvent === "function") {
      var legRes = root.DeskAIUIRegistry.applyPureUiEvent(act, handleUiSettlement);
      if (legRes && !legRes.deferred) handleUiSettlement(legRes);
      return legRes;
    }
    return { ok: true };
  }

  var pendingConfirmCards = [];
  function syncWakeAvoid() { if (root.DeskAIWake && root.DeskAIWake.syncAvoidance) root.DeskAIWake.syncAvoidance(); }
  function hasPendingConfirm() {
    var log = $("ai-log");
    if (log && !log.innerHTML && (!log.children || !log.children.length)) pendingConfirmCards = [];
    pendingConfirmCards = pendingConfirmCards.filter(function (c) { return c && c.isConnected !== false && !c._removed && String(c.innerHTML || "").indexOf("data-ai-prop-ok") >= 0; });
    return pendingConfirmCards.length > 0 || !!(log && log.querySelector && log.querySelector(".ai-ccard [data-ai-prop-ok]"));
  }

  function appendConfirmCard(cardsEl, ev) {
    if (!cardsEl || !ev || !ev.proposal_id) return;
    showSheet(true);
    var box = document.createElement("div");
    box.className = "ai-ccard";
    box.innerHTML =
      '<div class="ai-ctitle">' + esc(ev.title || "请确认操作") + "</div>" +
      '<div class="ai-cdesc">' + esc(ev.detail || "") + "</div>" +
      '<div class="ai-cact">' +
        '<button type="button" class="b-btn" data-ai-prop-cancel>取消</button>' +
        '<button type="button" class="lg-wbtn" data-ai-prop-ok="' + esc(ev.proposal_id) + '">确认执行</button>' +
      "</div>";
    cardsEl.appendChild(box);
    pendingConfirmCards.push(box);
    syncWakeAvoid();
    scrollBottom();
  }

  function setBusy(on) {
    busy = !!on;
    var inp = $("ai-q");
    if (inp) inp.disabled = false;
    syncSendButton();
  }

  function resetChat() {
    streamReqSeq += 1;
    if (abortCtrl) { try { abortCtrl.abort(); } catch (_e) {} abortCtrl = null; }
    stopSpeaking(); setBusy(false);
    threadMap[activeProvider] = ""; threadMap["voice-direct"] = ""; autoThreads = { local: "", gemini: "", codex: "" };
    autoPinnedCloud = false; activeAutoTarget = ""; autoSessionId = "";
    pendingImages = []; pendingVoiceProbeId = ""; renderAttachments();
    var inp = $("ai-q");
    if (inp) { inp.value = ""; resizeComposerInput(); }
    var log = $("ai-log");
    if (log) log.innerHTML = "";
    pendingConfirmCards = []; syncWakeAvoid();
    renderEmptyHint();
    if (root.DeskAIPrompts && root.DeskAIPrompts.close) root.DeskAIPrompts.close();
    renderQuickBar();
  }

  /* ---------------- 引擎状态绿点与 SQLite 历史恢复（委托 DeskAIHistory） ---------------- */
  function refreshStatusMenu() { if (root.DeskAIHistory && root.DeskAIHistory.refreshStatusMenu) root.DeskAIHistory.refreshStatusMenu({ syncCsrfMeta: syncCsrfMeta }); }
  function refreshHistoryMenu() { if (root.DeskAIHistory && root.DeskAIHistory.refreshHistoryMenu) root.DeskAIHistory.refreshHistoryMenu(); }

  function loadSessionMessages(sid, provHint) {
    streamReqSeq += 1;
    if (abortCtrl) { try { abortCtrl.abort(); } catch (_e) {} abortCtrl = null; }
    setBusy(false);
    if (root.DeskAIHistory && root.DeskAIHistory.loadSessionMessages) {
      root.DeskAIHistory.loadSessionMessages(sid, provHint, {
        stopSpeaking: stopSpeaking,
        renderEmptyHint: renderEmptyHint,
        appendUserBubble: appendUserBubble,
        createAssistantTurn: createAssistantTurn,
        renderMarkdown: renderMarkdown,
        actionTools: ACTION_TOOLS,
        turnSeq: function () { return streamReqSeq; },
        onFailed: function () { appendSysNotice("这段对话没打开，再点一次。"); },
        onLoaded: function (loadedSid, hint) {
          pendingConfirmCards = []; syncWakeAvoid();
          threadMap[activeProvider] = loadedSid;
          if (hint && PROVIDER_META[hint]) threadMap[hint] = loadedSid;
          showSheet(true);
        },
      });
    }
  }

  function onOpen() {
    refreshStatusMenu();
    refreshHistoryMenu();
    if (root.DeskAIPrompts && root.DeskAIPrompts.cancelPetReturn) root.DeskAIPrompts.cancelPetReturn();
    if (root.DeskAIWake && root.DeskAIWake.onPanelOpened) root.DeskAIWake.onPanelOpened();
    if (root.DeskAIDrag && root.DeskAIDrag.sync) root.DeskAIDrag.sync();
  }
  function setPetCollapsed(collapsed, openSheet) {
    var mask = $("ai-mask"), btn = $("btn-ai"), navAi = document.querySelector('.sidenav .nv[data-nav="ai"]');
    if (mask) mask.hidden = !!collapsed;
    if (collapsed) { escalatedFromPet = false; if (root.DeskAIPrompts && root.DeskAIPrompts.cancelPetReturn) root.DeskAIPrompts.cancelPetReturn(); showSheet(false); if (root.DeskCore && root.DeskCore.popEsc) root.DeskCore.popEsc("ai-dock"); }
    else { if (root.DeskCore && root.DeskCore.pushEsc) root.DeskCore.pushEsc("ai-dock", function () { setPetCollapsed(true, false); if (root.DeskAIWake && root.DeskAIWake.isActive && root.DeskAIWake.isActive()) root.DeskAIWake.enterPetMode(); }); if (openSheet) showSheet(true); onOpen(); }
    if (btn) btn.classList.toggle("on", !collapsed); if (navAi) navAi.classList.toggle("on", !collapsed);
    try { localStorage.setItem("desk.aiOpen", collapsed ? "0" : "1"); } catch (_e) {}
  }

  function renderFastVoiceOutcome(text, res, reqCtx, o, els, fireDone) {
    var quiet = !!o.quietLocal, allowEsc = o.allowCloudEscalate !== undefined ? !!o.allowCloudEscalate : activeProvider !== "local-fast";
    var readOnly = !!o.readOnly, isCloudFu = !!o._isCloudFu;
    if (els.statusEl) els.statusEl.hidden = true;
    if (res && res.status === "escalate_cloud" && allowEsc && !readOnly) {
      pendingVoiceProbeId = "";
      if (els.turnEl && els.turnEl.parentNode) els.turnEl.parentNode.removeChild(els.turnEl);
      sendPrompt(res.utterance || text, true, { bypassLocalFast: true, ignorePendingImages: true, skipUserBubble: true, skipClearInput: true, quietBubble: quiet, onStreamDelta: o.onStreamDelta, speak: o.speak, context: reqCtx, signal: o.signal, onTurnDone: fireDone });
      return;
    }
    if (res && res.ok) {
      if (res.status === "ignored" && res.voice_ctrl === "empty") {
        pendingVoiceProbeId = ""; if (els.turnEl && els.turnEl.parentNode) els.turnEl.parentNode.removeChild(els.turnEl);
        fireDone({ ok: true, voiceCtrl: "empty", reply: "" }); return;
      }
      var isClarify = res.status === "need_clarify" && !!res.probe_id;
      pendingVoiceProbeId = isClarify ? String(res.probe_id) : "";
      var tierTag = res.tier ? '<div class="ai-route-pill" data-target="local">' + esc(res.tier === "tier0" ? "极速快车道" : "本地语义") + "</div>" : "";
      var bodyMd = res.reply || res.message || "已受理";
      if (res.preview_ref) bodyMd += "\n\n预览编号 `" + res.preview_ref + "`";
      if (els.bubEl) { els.bubEl.hidden = false; els.bubEl.innerHTML = tierTag + renderMarkdown(bodyMd); }
      if (els.spkBtn) { els.spkBtn.hidden = false; els.spkBtn.setAttribute("data-raw-md", bodyMd); if (res.local_only_tts) els.spkBtn.setAttribute("data-local-tts", "1"); }
      if (typeof o.onReply === "function") o.onReply(bodyMd);
      if (res.confirm_card) { if (quiet) { escalatedFromPet = true; setPetCollapsed(false, true); } appendConfirmCard(els.cardsEl, res.confirm_card); }
      var seqActs = Array.isArray(res.panel_actions) && res.panel_actions.length ? res.panel_actions : (res.panel_action ? [res.panel_action] : []);
      for (var ai = 0; ai < seqActs.length; ai++) applyUiAction(seqActs[ai], els.cardsEl);
      var isPureNavLocal = !!(res.panel_action && (res.panel_action.navigate || res.panel_action.ui_control || res.panel_action.ai_panel || res.panel_action.live_dialog || res.panel_action.chart_period || res.panel_action.chrome_action) && !res.preview_ref);
      var hasModal = !!(res.panel_action && (res.panel_action.open_order_preview || res.panel_action.open_order_action_preview));
      var doneInfo = { ok: true, needClarify: isClarify, probeId: pendingVoiceProbeId, missingSlots: res.missing_slots || [], hasModal: hasModal, isPureNav: isPureNavLocal, reply: bodyMd };
      if (hasModal && !isClarify) {
        if (root.DeskAIWakeAudio && typeof root.DeskAIWakeAudio.playChime === "function") root.DeskAIWakeAudio.playChime("wake");
        fireDone(doneInfo);
      } else if ((isClarify && o.forceSpeakClarify) || shouldAutoSpeak(bodyMd, isPureNavLocal, o.speak)) {
        speakText(bodyMd, els.spkBtn, function () { fireDone(doneInfo); }, { auto: true, bypassAiAuto: !!(o.speak || (isClarify && o.forceSpeakClarify)), provider: res.local_only_tts ? "local-fast" : "auto" });
      } else fireDone(doneInfo);
      scrollBottom();
      return;
    }
    if (isCloudFu && allowEsc && !readOnly && (!res || (!res.safety_block && (res.too_short || res.tier !== "safety")))) {
      pendingVoiceProbeId = "";
      if (els.turnEl && els.turnEl.parentNode) els.turnEl.parentNode.removeChild(els.turnEl);
      sendPrompt(text, true, { bypassLocalFast: true, ignorePendingImages: true, skipUserBubble: true, skipClearInput: true, quietBubble: quiet, onStreamDelta: o.onStreamDelta, speak: o.speak, context: reqCtx, signal: o.signal, onTurnDone: fireDone });
      return;
    }
    if (!res || res.probe_cleared || res.status === "probe_cancelled" || res.status === "rejected") pendingVoiceProbeId = "";
    var errMsg = (res && (res.message || res.error)) || "未能识别或已被安全门禁拦截";
    var isCancelled = !!(res && res.status === "probe_cancelled");
    if (els.bubEl) { els.bubEl.hidden = false; els.bubEl.innerHTML = isCancelled ? renderMarkdown(errMsg) : '<span class="lg-down">' + esc(errMsg) + "</span>"; }
    fireDone(isCancelled ? { ok: false, cancelled: true, reply: errMsg } : { ok: false, error: errMsg });
    scrollBottom();
  }

  function applyFastVoiceDispatch(rawText, res, ctxSnapshot, opts) {
    var text = String(rawText || "").trim(), o = opts || {};
    var doneCb = typeof o.onTurnDone === "function" ? o.onTurnDone : null;
    function fireDone(info) { if (doneCb) { var cb = doneCb; doneCb = null; cb(info || {}); } }
    if (!text) { fireDone({ ok: false }); return; }
    stopSpeaking(); unlockTtsAudio();
    if (!o.skipClearInput) { var inp = $("ai-q"); if (inp) { inp.value = ""; resizeComposerInput(); } }
    var reqCtx = ctxSnapshot || currentContext();
    if (!o.quietLocal) showSheet(true);
    appendUserBubble(text, 0);
    var turnEl = createAssistantTurn();
    var els = { turnEl: turnEl, statusEl: turnEl ? turnEl.querySelector(".ai-status") : null, bubEl: turnEl ? turnEl.querySelector(".ai-bub") : null, cardsEl: turnEl ? turnEl.querySelector(".ai-cards") : null, spkBtn: turnEl ? turnEl.querySelector("[data-ai-speak]") : null };
    renderFastVoiceOutcome(text, res, reqCtx, o, els, fireDone);
  }

  function sendVoiceCommand(rawText, ctxSnapshot, opts) {
    var text = String(rawText || "").trim(), o = opts || {};
    var doneCb = typeof o.onTurnDone === "function" ? o.onTurnDone : null;
    function fireDone(info) { if (doneCb) { var cb = doneCb; doneCb = null; cb(info || {}); } }
    if (!text) { fireDone({ ok: false }); return; }
    stopSpeaking(); unlockTtsAudio();
    if (busy) { streamReqSeq += 1; if (abortCtrl) { try { abortCtrl.abort(); } catch (_e) {} abortCtrl = null; } setBusy(false); }
    if (!o.skipClearInput) { var inp = $("ai-q"); if (inp) { inp.value = ""; resizeComposerInput(); } }
    var quiet = !!o.quietLocal, reqCtx = ctxSnapshot || currentContext();
    if (!quiet) showSheet(true);
    appendUserBubble(text, 0);
    var turnEl = createAssistantTurn();
    var els = { turnEl: turnEl, statusEl: turnEl ? turnEl.querySelector(".ai-status") : null, bubEl: turnEl ? turnEl.querySelector(".ai-bub") : null, cardsEl: turnEl ? turnEl.querySelector(".ai-cards") : null, spkBtn: turnEl ? turnEl.querySelector("[data-ai-speak]") : null };
    if (els.statusEl) { els.statusEl.hidden = false; els.statusEl.textContent = "本地固定意图解析中..."; }
    var allowEsc = o.allowCloudEscalate !== undefined ? !!o.allowCloudEscalate : (activeProvider !== "local-fast" && activeProvider !== "local-llm" && String(activeProvider || "").indexOf("local:") !== 0);
    var readOnly = !!o.readOnly, reqProbeId = o.probeId !== undefined ? String(o.probeId || "") : pendingVoiceProbeId;
    var isCloudFu = !!(o.cloudFollowup && !reqProbeId), interactiveProbe = isCloudFu ? false : (o.interactiveProbe !== false);
    o._isCloudFu = isCloudFu;
    function stale() { return !!((o.signal && o.signal.aborted) || (typeof o.isStale === "function" && o.isStale())); }
    function abortCleanup() { if (els.statusEl) els.statusEl.hidden = true; if (turnEl && turnEl.parentNode) turnEl.parentNode.removeChild(turnEl); fireDone({ ok: false, aborted: true }); }
    function doDispatch(retried) {
      if (stale()) { abortCleanup(); return; }
      fetch("/api/voice-order/local-dispatch", {
        method: "POST", credentials: "same-origin", headers: csrfHeaders(), signal: o.signal || undefined,
        body: JSON.stringify({ text: text, context: reqCtx, provider: activeProvider || "", allow_cloud_escalate: allowEsc, read_only: readOnly, interactive_probe: interactiveProbe, probe_id: reqProbeId }),
      })
        .then(function (r) {
          if (stale()) return null;
          if (r && r.status === 403 && !retried) {
            return refreshCsrfToken().then(function (tok) {
              if (stale()) return null;
              if (tok) { doDispatch(true); return null; }
              return r.json().catch(function () { return { ok: false, status: "rejected", message: "CSRF 校验失败，请刷新页面后重试" }; });
            });
          }
          return r.json().catch(function () { return { ok: false, status: "rejected", message: "本地意图请求失败" }; });
        })
        .then(function (res) {
          if (stale()) { abortCleanup(); return; }
          if (res === null) return;
          renderFastVoiceOutcome(text, res, reqCtx, o, els, fireDone);
        })
        .catch(function () {
          if (stale()) { abortCleanup(); return; }
          if (els.statusEl) els.statusEl.hidden = true;
          var hasTradeCue = /(?:买|卖|做多|做空|平仓|清仓|全平|下单|撤|改价|改单|调整|修改|挂单|委托|止盈|止损|市价|限价|\d+\s*[股张手]|buy|sell|short|cancel|amend|mkt|lmt)/i.test(text);
          if (allowEsc && !readOnly && !o.requireBackendEscalate && !hasTradeCue) {
            if (turnEl && turnEl.parentNode) turnEl.parentNode.removeChild(turnEl);
            sendPrompt(text, true, { bypassLocalFast: true, ignorePendingImages: true, skipUserBubble: true, skipClearInput: true, quietBubble: quiet, onStreamDelta: o.onStreamDelta, speak: o.speak, context: reqCtx, signal: o.signal, onTurnDone: fireDone });
            return;
          }
          if (els.bubEl) { els.bubEl.hidden = false; els.bubEl.innerHTML = '<span class="lg-down">本地语义服务请求失败</span>'; }
          fireDone({ ok: false, error: "本地语义服务请求失败" });
        });
    }
    doDispatch(false);
  }

  /* ---------------- 核心 SSE 真流式对话发送 ---------------- */
  function sendPrompt(rawText, fromVoice, mediaOpts) {
    var text = String(rawText || "").trim();
    var opts = mediaOpts && typeof mediaOpts === "object" ? mediaOpts : {};
    var audioPayload = opts.audio || null;
    var imagesPayload = opts.ignorePendingImages ? [] : pendingImages.map(function (img) {
      return { mime_type: img.mime_type, data: img.data };
    });

    if (!text && !audioPayload && !imagesPayload.length) { if (opts.onTurnDone) opts.onTurnDone({ ok: false }); return; }

    if (isLiveReadyWs() && text && !audioPayload && !imagesPayload.length) {
      if (!opts.quietBubble) showSheet(true);
      if (!opts.skipUserBubble) appendUserBubble(text);
      liveSession.ws.send(JSON.stringify({ type: "text", text: text }));
      if (!opts.skipClearInput) { var qIn = $("ai-q"); if (qIn) { qIn.value = ""; resizeComposerInput(); } }
      if (opts.onTurnDone) opts.onTurnDone({ ok: true });
      return;
    }

    var qEl = $("ai-q");
    var fromPttPaste = !!(qEl && qEl._fromVoicePtt);
    var pttCtx = qEl && qEl._voiceCtxSnap ? qEl._voiceCtxSnap : null;
    if (qEl) {
      qEl._fromVoicePtt = false;
      qEl._voiceCtxSnap = null;
    }

    if (opts.bypassLocalFast) pendingVoiceProbeId = "";  // 交给模型后旧追问作废，免得下一句报超时
    if (!opts.bypassLocalFast && (activeProvider === "local-fast" || fromPttPaste || pendingVoiceProbeId) && !audioPayload && !imagesPayload.length && text !== "stop" && !busy) {
      sendVoiceCommand(text, opts.context || pttCtx || currentContext(), { allowCloudEscalate: activeProvider !== "local-fast" });
      return;
    }

    if (busy) {
      streamReqSeq += 1;
      if (abortCtrl) {
        try { abortCtrl.abort(); } catch (_e) {}
        abortCtrl = null;
      }
      setBusy(false);
      if (!opts.skipUserBubble && !opts.preemptBusy) { if (opts.onTurnDone) opts.onTurnDone({ ok: false }); return; }
    }

    stopSpeaking();
    unlockTtsAudio();
    if (root.DeskAIPrompts && root.DeskAIPrompts.close) root.DeskAIPrompts.close();
    if (!opts.skipClearInput) {
      var inp = $("ai-q");
      if (inp) { inp.value = ""; resizeComposerInput(); }
    }
    if (!opts.ignorePendingImages) {
      pendingImages = [];
      renderAttachments();
    }

    var reqProv = opts.providerOverride ? String(opts.providerOverride) : activeProvider;
    var threadKey = opts.threadKey ? String(opts.threadKey) : reqProv;
    var isAutoReq = reqProv === "auto";
    if (root.DeskAIPrompts && root.DeskAIPrompts.cancelPetReturn) root.DeskAIPrompts.cancelPetReturn();
    streamReqSeq += 1;
    var mySeq = streamReqSeq;

    if (!opts.quietBubble) showSheet(true);
    var userBubEl = null;
    if (!opts.skipUserBubble) {
      var userLabel = text || (audioPayload ? "[原生语音指令 · 直传 Gemini 4]" : "[截图提问]");
      if (text && audioPayload) userLabel = text + " [语音]";
      else if (text && imagesPayload.length) userLabel = text + " [" + imagesPayload.length + " 图]";
      userBubEl = appendUserBubble(userLabel, audioPayload || imagesPayload.length);
    }

    var turnEl = createAssistantTurn();
    var statusEl = turnEl ? turnEl.querySelector(".ai-status") : null;
    var toolsEl = turnEl ? turnEl.querySelector(".ai-tools") : null;
    var bubEl = turnEl ? turnEl.querySelector(".ai-bub") : null;
    var spkBtn = turnEl ? turnEl.querySelector("[data-ai-speak]") : null;
    var cardsEl = turnEl ? turnEl.querySelector(".ai-cards") : null;

    var msgChunks = [], streamBuf = "", routePillHtml = "", lastRouteTarget = "";
    var sawToolNames = [], sawUiNavigate = false, sawConfirmOrWrite = false;
    var streamErrMsg = "", rafPending = false, heardText = "", voiceCtrl = "";

    function revealFromBubble() {
      sawConfirmOrWrite = true;
      if (opts.quietBubble) {
        opts.quietBubble = false;
        escalatedFromPet = true;
        setPetCollapsed(false, true);
      }
    }

    function combinedMarkdown() {
      var parts = msgChunks.slice();
      if (streamBuf) parts.push(streamBuf);
      return parts.join("\n\n");
    }

    function renderBubHtml(innerHtml) {
      if (!bubEl) return;
      bubEl.hidden = false;
      bubEl.innerHTML = routePillHtml + innerHtml;
    }

    function flushStreamPaint() {
      rafPending = false;
      if (mySeq !== streamReqSeq || streamErrMsg) return;
      var md = combinedMarkdown();
      if (md || routePillHtml) {
        if (statusEl) statusEl.hidden = true;
        renderBubHtml(md ? renderMarkdown(md) : "");
        if (md && typeof opts.onStreamDelta === "function") { try { opts.onStreamDelta(md); } catch (_eD) {} }
        scrollBottom();
      }
    }

    var activeTid = isAutoReq ? "" : (threadMap[threadKey] || "");
    var reqBody = { prompt: text, provider: reqProv, thread_id: activeTid, session_id: isAutoReq ? (autoSessionId || autoThreads.gemini || "") : activeTid, context: opts.context || currentContext() };
    if (isAutoReq) { reqBody.auto_threads = Object.assign({}, autoThreads); reqBody.auto_pinned_cloud = autoPinnedCloud; }
    if (audioPayload) reqBody.audio = audioPayload;
    if (imagesPayload.length) reqBody.images = imagesPayload;
    if (opts.readOnly) reqBody.read_only = true;

    setBusy(true);
    var myCtrl = window.AbortController ? new AbortController() : null;
    abortCtrl = myCtrl;
    var onExtAbort = null;
    function detachExtAbort() {
      if (onExtAbort && opts.signal && typeof opts.signal.removeEventListener === "function") {
        try { opts.signal.removeEventListener("abort", onExtAbort); } catch (_eRm) {}
      }
      onExtAbort = null;
    }
    if (opts.signal && myCtrl) {
      if (opts.signal.aborted) {
        myCtrl.abort();
      } else if (typeof opts.signal.addEventListener === "function") {
        onExtAbort = function () {
          try { myCtrl.abort(); } catch (_eSig) {}
        };
        opts.signal.addEventListener("abort", onExtAbort, { once: true });
      }
    }

    function startStream(retried) {
      return fetch("/api/ai/stream", {
        method: "POST",
        credentials: "same-origin",
        headers: csrfHeaders(),
        body: JSON.stringify(reqBody),
        signal: myCtrl ? myCtrl.signal : undefined,
      }).then(function (res) {
        if (mySeq !== streamReqSeq) return null;
        if (res && res.status === 403 && !retried) {
          return refreshCsrfToken().then(function (tok) {
            if (tok && mySeq === streamReqSeq) return startStream(true);
            return res;
          });
        }
        return res;
      });
    }

    startStream(false)
      .then(function (res) {
        if (!res || mySeq !== streamReqSeq) { detachExtAbort(); if (opts.onTurnDone) opts.onTurnDone({ ok: false }); return; }
        if (!res || !res.ok || !res.body) {
          if (res && typeof res.json === "function") {
            return res.json().catch(function () { return null; }).then(function (errBody) {
              var errMsg = (errBody && (errBody.error || errBody.message)) || ("请求失败（HTTP " + res.status + "）");
              throw new Error(errMsg);
            });
          }
          throw new Error("请求失败（HTTP " + (res ? res.status : "0") + "）");
        }
        var reader = res.body.getReader();
        var decoder = new TextDecoder("utf-8");
        var buf = "";

        function finishTurn() {
          detachExtAbort();
          if (mySeq !== streamReqSeq) { if (opts.onTurnDone) opts.onTurnDone({ ok: false }); return; }
          if (streamBuf && !streamErrMsg) flushStreamPaint();
          if (statusEl) statusEl.hidden = true;
          setBusy(false);
          var fullMd = combinedMarkdown();
          if (streamErrMsg) {
            if (opts.onTurnDone) opts.onTurnDone({ ok: false, error: streamErrMsg, reply: fullMd, panelExpanded: sawConfirmOrWrite, heardText: heardText });
            return;
          }
          if ((voiceCtrl === "empty" || voiceCtrl === "stop") && !fullMd && !sawToolNames.length) {
            if (turnEl && turnEl.parentNode) turnEl.parentNode.removeChild(turnEl);
            if (userBubEl && userBubEl.parentNode) userBubEl.parentNode.removeChild(userBubEl);
            if (opts.onTurnDone) opts.onTurnDone({ ok: true, voiceCtrl: voiceCtrl, heardText: heardText, reply: "" });
            return;
          }
          if (fullMd && spkBtn) { spkBtn.hidden = false; spkBtn.setAttribute("data-raw-md", fullMd); }
          var isPureNavStream = sawUiNavigate && (sawToolNames.length === 0 || sawToolNames.every(function (t) { return t === "ui_navigate" || t === "ui_control"; }));
          var hasModal = sawToolNames.indexOf("prepare_order_preview") >= 0 || sawToolNames.indexOf("prepare_order_action_preview") >= 0;
          var isCloudTurn = reqProv !== "local-fast" && reqProv !== "local-llm" && lastRouteTarget !== "local" && lastRouteTarget !== "tier0";
          var isNeedClarify = voiceCtrl === "need_clarify";
          var donePayload = { ok: true, hasModal: hasModal, panelExpanded: sawConfirmOrWrite, escalatedCloud: isCloudTurn, reply: fullMd, heardText: heardText, voiceCtrl: voiceCtrl, needClarify: isNeedClarify };
          var forceClarifyTts = !!(isNeedClarify && opts.forceSpeakClarify);
          if (hasModal && !isNeedClarify) {
            if (fromVoice && root.DeskAIWakeAudio && typeof root.DeskAIWakeAudio.playChime === "function") root.DeskAIWakeAudio.playChime("wake");
            if (opts.onTurnDone) opts.onTurnDone(donePayload);
          } else if (forceClarifyTts || shouldAutoSpeak(fullMd, isPureNavStream, opts.speak)) speakText(fullMd, spkBtn, function () { if (opts.onTurnDone) opts.onTurnDone(donePayload); }, { auto: true, bypassAiAuto: forceClarifyTts || !!opts.speak });
          else if (opts.onTurnDone) opts.onTurnDone(donePayload);
          if (escalatedFromPet && !hasModal && !hasPendingConfirm() && root.DeskAIPrompts && root.DeskAIPrompts.schedulePetReturn) root.DeskAIPrompts.schedulePetReturn(function () { var q = $("ai-q"); if (mySeq === streamReqSeq && !busy && !(q && String(q.value || "").trim()) && escalatedFromPet && !hasPendingConfirm()) { escalatedFromPet = false; setPetCollapsed(true, false); if (root.DeskAIWake && root.DeskAIWake.enterPetMode) root.DeskAIWake.enterPetMode("已完成 · 旺财待命中", 2000); } });
        }

        function handleEvent(ev) {
          if (mySeq !== streamReqSeq || !ev || !ev.type) return;
          if (ev.type === "route") {
            lastRouteTarget = String(ev.target || "");
            if (lastRouteTarget !== "tier0") {
              activeAutoTarget = lastRouteTarget;
              autoPinnedCloud = !!ev.pinned_cloud;
            }
            routePillHtml = formatRoutePill(ev);
            if (!streamErrMsg) { renderBubHtml(combinedMarkdown() ? renderMarkdown(combinedMarkdown()) : ""); scrollBottom(); }
          } else if (ev.type === "thread" && (ev.session_id || ev.thread_id)) {
            var sid = String(ev.session_id || ev.thread_id);
            var evTarget = String(ev.target || lastRouteTarget || "");
            if (opts.threadKey) {
              threadMap[threadKey] = sid;
            } else if (evTarget === "tier0") {
              if (isAutoReq) {
                autoSessionId = sid;
                if (!autoThreads.gemini) autoThreads.gemini = sid;
              } else {
                if (!threadMap[reqProv]) threadMap[reqProv] = sid;
                if (reqProv.indexOf("gemini") === 0) {
                  threadMap["gemini-4-hydrogen"] = threadMap["gemini-4-hydrogen"] || sid;
                  threadMap["gemini-4-carbon"] = threadMap["gemini-4-carbon"] || sid;
                }
              }
            } else if (isAutoReq) {
              autoSessionId = sid;
              if (activeAutoTarget) autoThreads[activeAutoTarget] = String(ev.thread_id || sid);
            } else {
              threadMap[reqProv] = sid;
              if (reqProv.indexOf("gemini") === 0) {
                threadMap["gemini-4-hydrogen"] = threadMap["gemini-4-hydrogen"] || sid;
                threadMap["gemini-4-carbon"] = threadMap["gemini-4-carbon"] || sid;
              }
            }
          } else if (ev.type === "status") {
            if (statusEl) { statusEl.hidden = false; statusEl.textContent = ev.text || "正在处理..."; }
          } else if (ev.type === "tool_done") {
            if (streamBuf) { msgChunks.push(streamBuf); streamBuf = ""; }
            if (ev.tool) {
              sawToolNames.push(String(ev.tool));
              if (ACTION_TOOLS[ev.tool]) revealFromBubble();
            }
            if (toolsEl && ev.label) {
              var tag = document.createElement("span"), isAct = !!(ACTION_TOOLS[ev.tool || ""] || PURE_UI_TOOLS[ev.tool || ""]);
              tag.className = "ai-tbadge" + (isAct ? " is-act" : "");
              tag.textContent = (isAct ? "⚡ 已执行 " : "✓ 已读取 ") + ev.label;
              toolsEl.appendChild(tag);
            }
          } else if (ev.type === "ui_action") {
            if (ev.navigate || ev.ui_control) sawUiNavigate = true;
            if (ev.open_order_preview || ev.open_order_action_preview || ev.open_order_ticket || ev.open_ai_instructions_draft) revealFromBubble();
            applyUiAction(ev, cardsEl);
          } else if (ev.type === "confirm_card") {
            revealFromBubble();
            appendConfirmCard(cardsEl, ev);
          } else if (ev.type === "delta" && ev.text) {
            if (streamErrMsg) return;
            streamBuf += String(ev.text);
            if (typeof root.requestAnimationFrame === "function") {
              if (!rafPending) {
                rafPending = true;
                root.requestAnimationFrame(flushStreamPaint);
              }
            } else {
              flushStreamPaint();
            }
          } else if (ev.type === "message" && ev.text) {
            if (streamErrMsg) return;
            if (streamBuf) { msgChunks.push(streamBuf); streamBuf = ""; }
            msgChunks.push(String(ev.text));
            flushStreamPaint();
          } else if (ev.type === "heard") {
            heardText = String(ev.text || "").trim();
            if (userBubEl && heardText) { var ub = userBubEl.querySelector(".ai-bub"); if (ub) ub.textContent = heardText + " [语音]"; }
            if (typeof opts.onHeard === "function") { try { opts.onHeard(heardText); } catch (_eH) {} }
          } else if (ev.type === "voice_ctrl") {
            voiceCtrl = String(ev.action || "");
          } else if (ev.type === "error") {
            streamErrMsg = String(ev.error || "调用出错");
            renderBubHtml('<span class="lg-down">' + esc(streamErrMsg) + "</span>");
          } else if (ev.type === "done") {
            if (streamBuf && !streamErrMsg) flushStreamPaint();
            if (statusEl) statusEl.hidden = true;
          }
        }

        function pump() {
          if (mySeq !== streamReqSeq) return;
          return reader.read().then(function (step) {
            if (mySeq !== streamReqSeq) return;
            if (step.done) {
              finishTurn();
              return;
            }
            buf += decoder.decode(step.value, { stream: true });
            var parts = buf.split("\n\n");
            buf = parts.pop() || "";
            for (var i = 0; i < parts.length; i++) {
              var block = parts[i].trim();
              if (block.indexOf("data:") === 0) {
                var jsonStr = block.slice(5).trim();
                try { handleEvent(JSON.parse(jsonStr)); } catch (_err) {}
              }
            }
            return pump();
          });
        }
        return pump();
      })
      .catch(function (err) {
        detachExtAbort();
        if (mySeq !== streamReqSeq) { if (opts.onTurnDone) opts.onTurnDone({ ok: false }); return; }
        if (statusEl) statusEl.hidden = true;
        if (err && err.name === "AbortError") {
          if (bubEl && !msgChunks.length && !streamBuf) renderBubHtml('<span class="an-meta">已中止本次指令</span>');
        } else if (bubEl) {
          renderBubHtml('<span class="lg-down">' + esc((err && err.message) || "AI 连接异常") + "</span>");
        }
        setBusy(false);
        if (opts.onTurnDone) opts.onTurnDone({ ok: false, cancelled: !!(err && err.name === "AbortError"), error: (err && err.message) || "AI 连接异常" });
      });
  }

  /* ---------------- 悬浮胶囊初始化与事件绑定 ---------------- */
  function initDockVisibility() {
    var mask = $("ai-mask");
    if (!mask) return;
    if (mask.hidden) {
      try { localStorage.setItem("desk.aiOpen", "0"); } catch (_e) {}
    } else {
      if (root.DeskCore && root.DeskCore.pushEsc) {
        root.DeskCore.pushEsc("ai-dock", function () {
          var closeEl = $("ai-close");
          if (closeEl && closeEl.click) closeEl.click();
          else { mask.hidden = true; if (root.DeskCore.popEsc) root.DeskCore.popEsc("ai-dock"); }
        });
      }
      onOpen();
    }
  }

  function isOtherInputTyping(target) {
    if (!target) return false;
    if (target.id === "ai-q") return false;
    var tag = target.tagName;
    return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || !!target.isContentEditable;
  }

  function bind() {
    var drawer = $("ai-drawer");
    if (!drawer || drawer._aiBound) return;
    drawer._aiBound = true;
    initDockVisibility();
    if (root.DeskAIDrag && root.DeskAIDrag.init) root.DeskAIDrag.init();
    syncProviderUI();
    renderEmptyHint();
    if (root.DeskAITts && root.DeskAITts.syncAutoBtn) root.DeskAITts.syncAutoBtn();
    if (root.DeskAIPrompts && root.DeskAIPrompts.init) {
      root.DeskAIPrompts.init({
        getContext: currentContext,
        onShowSheet: showSheet,
        onSend: function (t) {
          var q = $("ai-q");
          if (q && String(q.value || "").charAt(0) === "/") { q.value = ""; resizeComposerInput(); }
          if (!busy) sendPrompt(t, false);
        },
        onFill: function (t) {
          var q = $("ai-q");
          if (!q) return;
          q.value = t;
          q._fromVoicePtt = false;
          q._voiceCtxSnap = null;
          resizeComposerInput();
          if (typeof q.focus === "function") q.focus();
        },
      });
    }
    renderQuickBar();
    syncVoiceButtons();
    resizeComposerInput();
    if (root.DeskAILivePreconnect && typeof root.DeskAILivePreconnect.boot === "function") root.DeskAILivePreconnect.boot({ csrfHeaders: csrfHeaders, refreshCsrfToken: refreshCsrfToken });

    function setModelMenu(open) {
      var mEl = $("ai-model-menu");
      if (!mEl) return;
      mEl.hidden = !open;
      if (open) {
        refreshStatusMenu();
        if (mEl.classList) {
          var maskEl = $("ai-mask");
          var isFloat = !!(maskEl && maskEl.getAttribute && maskEl.getAttribute("data-ai-layout") === "floating");
          var mr = isFloat && mEl.parentElement && mEl.parentElement.getBoundingClientRect ? mEl.parentElement.getBoundingClientRect() : null;
          mEl.classList.toggle("is-below", !!(isFloat && mr && mr.top < 280));
        }
      }
      if (root.DeskCore) {
        if (open && root.DeskCore.pushEsc) {
          root.DeskCore.pushEsc("ai-model-menu", function () { setModelMenu(false); });
        } else if (!open && root.DeskCore.popEsc) {
          root.DeskCore.popEsc("ai-model-menu");
        }
      }
    }

    function setHistMenu(open) {
      var hEl = $("ai-hist-menu");
      if (!hEl) return;
      hEl.hidden = !open;
      if (open) refreshHistoryMenu();
      if (root.DeskCore) {
        if (open && root.DeskCore.pushEsc) {
          root.DeskCore.pushEsc("ai-hist-menu", function () { setHistMenu(false); });
        } else if (!open && root.DeskCore.popEsc) {
          root.DeskCore.popEsc("ai-hist-menu");
        }
      }
    }

    document.addEventListener("click", function (ev) {
      var menu = $("ai-model-menu");
      if (menu && !menu.hidden && ev.target.closest && !ev.target.closest(".ai-mwrap")) {
        setModelMenu(false);
      }
      var hMenu = $("ai-hist-menu");
      if (hMenu && !hMenu.hidden && ev.target.closest && !ev.target.closest(".ai-hwrap")) {
        setHistMenu(false);
      }
    });

    drawer.addEventListener("click", function (ev) {
      if (ev.target.closest("#ai-collapse")) {
        if (root.DeskAIPrompts && root.DeskAIPrompts.close) root.DeskAIPrompts.close();
        showSheet(false); setHistMenu(false);
        if (escalatedFromPet && root.DeskAIWake && root.DeskAIWake.isActive && root.DeskAIWake.isActive()) {
          escalatedFromPet = false;
          root.DeskAIWake.enterPetMode("已收起 · 旺财待命中", 2200);
        }
        return;
      }
      if (ev.target.closest("#ai-prompts-btn") || ev.target.closest("#ai-dock-prompts")) { setHistMenu(false); if (root.DeskAIPrompts && root.DeskAIPrompts.toggle) root.DeskAIPrompts.toggle(); return; }
      if (ev.target.closest("#ai-tts-btn")) { if (root.DeskAITts && root.DeskAITts.toggleAuto) root.DeskAITts.toggleAuto(); return; }
      if (ev.target.closest("#ai-prompts-panel") && root.DeskAIPrompts && root.DeskAIPrompts.handlePanelClick && root.DeskAIPrompts.handlePanelClick(ev.target)) return;
      if (ev.target.closest("#ai-wide")) { toggleWide(); return; }
      if (ev.target.closest("#ai-close") || ev.target.closest("#ai-dock-close")) {
        stopSpeaking();
        if (root.VoicePTT && root.VoicePTT.isActive && root.VoicePTT.isActive()) root.VoicePTT.finish("cancel");
        if (isLiveOn()) stopGeminiLive();
        setModelMenu(false); setHistMenu(false); showSheet(false);
        var mask = $("ai-mask"); if (mask) mask.hidden = true;
        if (root.DeskCore && root.DeskCore.popEsc) root.DeskCore.popEsc("ai-dock");
        try { localStorage.setItem("desk.aiOpen", "0"); } catch (_e) {}
        var btn = $("btn-ai"); if (btn) btn.classList.remove("on");
        var navAi = document.querySelector('.sidenav .nv[data-nav="ai"]'); if (navAi) navAi.classList.remove("on");
        if (root.DeskAIWake && root.DeskAIWake.isActive && root.DeskAIWake.isActive()) root.DeskAIWake.enterPetMode();
        return;
      }
      if (ev.target.closest("#ai-hist-btn")) { var hEl = $("ai-hist-menu"); if (hEl) setHistMenu(hEl.hidden); return; }
      var histItem = ev.target.closest("[data-ai-sid]");
      if (histItem) {
        var sid = histItem.getAttribute("data-ai-sid");
        var sprov = histItem.getAttribute("data-ai-sprov");
        setHistMenu(false);
        loadSessionMessages(sid, sprov);
        return;
      }
      if (ev.target.closest("#ai-model-btn")) {
        var mEl = $("ai-model-menu");
        if (mEl) setModelMenu(mEl.hidden);
        return;
      }
      var provBtn = ev.target.closest("[data-ai-prov]");
      if (provBtn) {
        var nextProv = provBtn.getAttribute("data-ai-prov") || "";
        if (PROVIDER_META[nextProv]) {
          var prevTid = threadMap[activeProvider] || "";
          activeProvider = nextProv;
          if (prevTid && !threadMap[activeProvider] && nextProv !== "auto") {
            threadMap[activeProvider] = prevTid;
          }
          try { localStorage.setItem("desk.aiProvider", activeProvider); } catch (_e) {}
          syncProviderUI();
        }
        setModelMenu(false);
        return;
      }
      if (ev.target.closest("#ai-new")) {
        resetChat();
        return;
      }
      if (ev.target.closest("#ai-attach-btn")) {
        var fIn = $("ai-img-file");
        if (fIn) fIn.click();
        return;
      }
      var rmImg = ev.target.closest("[data-ai-rm-img]");
      if (rmImg) {
        var idx = Number(rmImg.getAttribute("data-ai-rm-img"));
        if (!isNaN(idx) && idx >= 0 && idx < pendingImages.length) {
          pendingImages.splice(idx, 1);
          renderAttachments();
        }
        return;
      }
      if (ev.target.closest("#ai-live-stop")) {
        stopGeminiLive(null, { manualHangup: true });
        return;
      }
      if (ev.target.closest("#ai-live-btn")) {
        var wkBtn = root.DeskAIWake;
        if (!isLiveOn() && wkBtn && wkBtn.handoffToGeminiLive && (wkBtn.isActive() || (wkBtn.canAutoResume && wkBtn.canAutoResume()))) {
          wkBtn.handoffToGeminiLive({ fromWakeHit: false });
        } else {
          startGeminiLive();
        }
        return;
      }
      if (ev.target.closest("#ai-live-mute")) {
        if (liveSession) {
          liveSession.muted = !liveSession.muted;
          if (liveSession.echoGuard && liveSession.echoGuard.resetCapture) liveSession.echoGuard.resetCapture();
          if (liveSession.muted && root.DeskAILiveAudio && root.DeskAILiveAudio.purgePrePcm) root.DeskAILiveAudio.purgePrePcm(liveSession);
          if (liveSession.audio) liveSession.audio.setMuted(liveSession.muted);
          renderLiveBar();
        }
        return;
      }
      if (ev.target.closest("#ai-live-expand")) {
        showSheet(!sheetOpen);
        renderLiveBar();
        return;
      }
      var symPill = ev.target.closest("[data-ai-sym]");
      if (symPill) {
        var targetSym = symPill.getAttribute("data-ai-sym");
        if (targetSym) {
          if (root.DeskCore && root.DeskCore.openStock) root.DeskCore.openStock(targetSym);
          else location.hash = "stock/" + encodeURIComponent(targetSym);
        }
        return;
      }
      var spk = ev.target.closest("[data-ai-speak]");
      if (spk) {
        if (root.DeskAITts && root.DeskAITts.isActiveBtn && root.DeskAITts.isActiveBtn(spk)) {
          stopSpeaking();
        } else {
          speakText(spk.getAttribute("data-raw-md") || "", spk, null, spk.getAttribute("data-local-tts") === "1" ? { provider: "local-fast" } : null);
        }
        return;
      }
      if (ev.target.closest("#ai-send")) {
        var inp = $("ai-q");
        if (isLiveOn()) {
          stopGeminiLive(null, { manualHangup: true });
        } else if (busy) {
          sendPrompt("stop");
        } else if (inp) {
          sendPrompt(inp.value, false);
        }
        return;
      }
      var okBtn = ev.target.closest("[data-ai-prop-ok]");
      if (okBtn) {
        var pid = okBtn.getAttribute("data-ai-prop-ok");
        var card = okBtn.closest(".ai-ccard");
        okBtn.disabled = true;
        okBtn.textContent = "执行中...";
        fetch("/api/ai/confirm-proposal", {
          method: "POST",
          credentials: "same-origin",
          headers: csrfHeaders(),
          body: JSON.stringify({ proposal_id: pid }),
        })
          .then(function (r) { return r.json().catch(function () { return { ok: false, error: "确认失败" }; }); })
          .then(function (data) {
            if (!data || !data.ok) { if (card) card.innerHTML = '<div class="lg-down">' + esc((data && data.error) || "操作未能完成") + "</div>"; syncWakeAvoid(); return; }
            if (card) card.innerHTML = '<div class="lg-up">✓ ' + esc(data.message || "已确认执行") + "</div>";
            syncWakeAvoid();
            if (data.ui_action) applyUiAction(data.ui_action);
            if (escalatedFromPet && !hasPendingConfirm() && root.DeskAIPrompts && root.DeskAIPrompts.schedulePetReturn) { var okSeq = streamReqSeq; root.DeskAIPrompts.schedulePetReturn(function () { var q = $("ai-q"); if (okSeq === streamReqSeq && !busy && !(q && String(q.value || "").trim()) && escalatedFromPet && !hasPendingConfirm()) { escalatedFromPet = false; setPetCollapsed(true, false); if (root.DeskAIWake && root.DeskAIWake.enterPetMode) root.DeskAIWake.enterPetMode("已执行 · 旺财待命中", 2200); } }); }
          })
          .catch(function () { if (card) card.innerHTML = '<div class="lg-down">网络异常，确认失败</div>'; syncWakeAvoid(); });
        return;
      }
      var cancelBtn = ev.target.closest("[data-ai-prop-cancel]");
      if (cancelBtn) {
        var cCard = cancelBtn.closest(".ai-ccard");
        if (cCard) cCard.innerHTML = '<div class="lg-hdim">已取消该操作</div>';
        syncWakeAvoid();
        if (escalatedFromPet && !hasPendingConfirm() && root.DeskAIPrompts && root.DeskAIPrompts.schedulePetReturn) { var ccSeq = streamReqSeq; root.DeskAIPrompts.schedulePetReturn(function () { var q = $("ai-q"); if (ccSeq === streamReqSeq && !busy && !(q && String(q.value || "").trim()) && escalatedFromPet && !hasPendingConfirm()) { escalatedFromPet = false; setPetCollapsed(true, false); if (root.DeskAIWake && root.DeskAIWake.enterPetMode) root.DeskAIWake.enterPetMode("已取消 · 旺财待命中", 2000); } }); }
        return;
      }
    });

    document.addEventListener("input", function (ev) {
      if (ev && ev.target && ev.target.id === "ai-prompts-q" && root.DeskAIPrompts && root.DeskAIPrompts.handlePanelInput) {
        root.DeskAIPrompts.handlePanelInput(ev.target);
      }
    });

    var imgFile = $("ai-img-file");
    if (imgFile) {
      imgFile.addEventListener("change", function () {
        var files = imgFile.files || [];
        for (var i = 0; i < files.length; i++) addImageFile(files[i]);
        imgFile.value = "";
      });
    }

    var inp = $("ai-q");
    if (inp) {
      inp.addEventListener("input", function () {
        if (root.DeskAIPrompts && root.DeskAIPrompts.cancelPetReturn) root.DeskAIPrompts.cancelPetReturn();
        if (!String(inp.value || "").trim()) {
          inp._fromVoicePtt = false;
          inp._voiceCtxSnap = null;
        }
        if (root.DeskAIPrompts && root.DeskAIPrompts.handleComposerInput) {
          root.DeskAIPrompts.handleComposerInput(inp.value);
        }
        resizeComposerInput();
      });
      inp.addEventListener("paste", function (ev) {
        var items = ev.clipboardData && ev.clipboardData.items;
        if (!items) return;
        for (var i = 0; i < items.length; i++) {
          if (items[i].kind === "file" && String(items[i].type || "").indexOf("image/") === 0) {
            ev.preventDefault();
            addImageFile(items[i].getAsFile());
          }
        }
      });
      inp.addEventListener("keydown", function (ev) {
        if (ev.isComposing || ev.keyCode === 229) return;
        if (ev.key === "Enter" && !ev.shiftKey) {
          ev.preventDefault();
          if (!busy) sendPrompt(inp.value, false);
        }
      });
    }

    if (root.addEventListener) {
      root.addEventListener("pagehide", function () { if (isLiveOn()) stopGeminiLive(); });
      root.addEventListener("beforeunload", function () { if (isLiveOn()) stopGeminiLive(); });
      root.addEventListener("hashchange", function () { renderQuickBar(); pushLiveContext(); });
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bind); else bind();

  function canUseCloudDirectAudio(cfgFlag) {
    if (cfgFlag === false) return false;
    var p = String(activeProvider || "");
    if (p === "local-fast" || p === "local-llm" || p.indexOf("local:") === 0) return false;
    if (root.DeskAIHistory && typeof root.DeskAIHistory.isGeminiReady === "function" && root.DeskAIHistory.isGeminiReady() === false) return false;
    return true;
  }

  function sendVoiceAudio(audioObj, ctx, vOpts) {
    var o = vOpts && typeof vOpts === "object" ? vOpts : {};
    return sendPrompt("", true, { audio: audioObj, providerOverride: "gemini-4-hydrogen", threadKey: "voice-direct", preemptBusy: true, readOnly: !!o.readOnly, bypassLocalFast: true, ignorePendingImages: true, skipClearInput: true, quietBubble: !!o.quietLocal, forceSpeakClarify: !!o.forceSpeakClarify, context: ctx, signal: o.signal, onHeard: o.onHeard, onStreamDelta: o.onStreamDelta, speak: o.speak, onTurnDone: o.onTurnDone });
  }

  root.DeskAI = {
    sendPrompt: sendPrompt, sendVoiceCommand: sendVoiceCommand, applyFastVoiceDispatch: applyFastVoiceDispatch, sendVoiceAudio: sendVoiceAudio, canUseCloudDirectAudio: canUseCloudDirectAudio, appendNotice: appendSysNotice,
    resizeComposerInput: resizeComposerInput, currentContext: currentContext, refreshCsrfToken: refreshCsrfToken,
    stopSpeaking: stopSpeaking, stopGeminiLive: stopGeminiLive, isLiveOn: isLiveOn,
    isLiveGoodbyeTranscript: isLiveGoodbyeTranscript, resetChat: resetChat, applyUiAction: applyUiAction, onOrderModalStateChange: pushLiveContext,
    startGeminiLive: startGeminiLive, isBusy: function () { return busy; },
    getActiveProvider: function () { return activeProvider; }, setPetCollapsed: setPetCollapsed,
    clearVoiceProbe: function () { pendingVoiceProbeId = ""; },
    getPendingVoiceProbeId: function () { return pendingVoiceProbeId; },
    humanizeToolIdentifiers: humanizeToolIdentifiers, setPanelMode: handleAiPanelMode,
    hasPendingConfirm: hasPendingConfirm, onOpen: onOpen, showSheet: showSheet, toggleWide: toggleWide,
  };
})(window);
