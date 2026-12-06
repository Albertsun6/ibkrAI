/* 合天 AI 右侧停靠副驾（支持拖拽调宽 + 免按键连续语音 STT/TTS + Gemini Live 全双工实时语音流 + 14 项系统操控）。 */
(function (root) {
  "use strict";

  var activeProvider = "gemini-3-flash-preview";
  var threadMap = {};
  var autoThreads = { local: "", gemini: "", codex: "" };
  var autoPinnedCloud = false;
  var activeAutoTarget = "";
  var streamReqSeq = 0;
  var busy = false;
  var abortCtrl = null;
  var DEFAULT_PLACEHOLDER = "问点位、查期权链、AI 预览下单、改自选...";

  var PROVIDER_META = {
    auto: { main: "智能路由", sub: "Auto" },
    "gemini-3-flash-preview": { main: "Gemini 3 Flash", sub: "Medium" },
    "gemini-3.5-flash-lite": { main: "Gemini 3.5 Lite", sub: "Fast" },
    codex: { main: "Codex CLI", sub: "ChatGPT" },
    "local-llm": { main: "本地模型", sub: "llama.cpp" },
  };

  // 语音状态（模式 1：浏览器原生流式 STT + 本地离线 TTS）
  var ttsEnabled = false;
  var micHandsFree = false;
  var recObj = null;
  var recActive = false;

  // 语音状态（模式 2：Gemini Live 全双工实时语音 WebSocket）
  var liveWs = null;
  var liveAudioCtx = null;
  var liveMicStream = null;
  var liveScriptNode = null;
  var livePlayNodes = [];
  var liveNextTime = 0;
  var liveUserTurn = null;
  var liveBotTurn = null;
  var liveBotBuf = "";
  var liveUserBuf = "";

  try {
    ttsEnabled = localStorage.getItem("desk.aiTts") === "1";
    var savedProv = localStorage.getItem("desk.aiProvider") || "";
    if (PROVIDER_META[savedProv]) activeProvider = savedProv;
  } catch (_e) {}

  var ACTION_TOOLS = {
    ui_navigate: 1,
    manage_watchlist: 1,
    manage_op_report: 1,
    manage_lot_pairing: 1,
    manage_draft: 1,
    prepare_order_preview: 1,
    manage_notices_and_sync: 1,
    engine_control: 1,
  };

  var ZH_TICKER_MAP = [
    [/英伟达/g, "NVDA"],
    [/特斯拉/g, "TSLA"],
    [/苹果公司|苹果股票/g, "AAPL"],
    [/微软/g, "MSFT"],
    [/亚马逊/g, "AMZN"],
    [/谷歌/g, "GOOGL"],
    [/台积电/g, "TSM"],
    [/超威半导体|超威/g, "AMD"],
    [/博通/g, "AVGO"],
    [/美光/g, "MU"],
    [/闪迪/g, "SNDK"],
    [/微策|微策略/g, "MSTR"],
    [/奈飞/g, "NFLX"],
  ];

  function $(id) {
    return document.getElementById(id);
  }

  function esc(v) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(v);
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function csrfHeaders() {
    var hdrs = { "Content-Type": "application/json" };
    var meta = document.querySelector ? document.querySelector('meta[name="ibkr-csrf"]') : null;
    var tok = meta ? String(meta.getAttribute("content") || "").trim() : "";
    if (tok) hdrs["X-CSRF-Token"] = tok;
    return hdrs;
  }

  function routeReasonLabel(reason) {
    var map = {
      local_fast_read_nav: "极速只读 / 导航",
      local_offline_fallback_cloud: "本地离线 → 云端",
      local_error_fallback_cloud: "本地异常 → 云端",
      pinned_cloud_thread: "云端会话锁定",
      cloud_only_trigger: "云端投研 / 交易",
      prompt_too_long: "长指令 → 云端",
      cloud_default_complex: "云端综合推理",
    };
    return map[reason] || String(reason || "");
  }

  function formatRoutePill(ev) {
    var target = String((ev && ev.target) || "");
    var targetName = target === "local" ? "本地模型" : target === "codex" ? "Codex" : "Gemini";
    var rText = routeReasonLabel(ev && ev.reason);
    return (
      '<div class="ai-route-pill" data-target="' +
      esc(target) +
      '">' +
      esc(targetName + (rText ? " · " + rText : "")) +
      "</div>"
    );
  }

  function normalizeSpokenTickers(text) {
    var out = String(text || "");
    for (var i = 0; i < ZH_TICKER_MAP.length; i++) {
      out = out.replace(ZH_TICKER_MAP[i][0], ZH_TICKER_MAP[i][1]);
    }
    return out;
  }

  function currentContext() {
    var raw = String(location.hash || "").replace(/^#/, "");
    var page = raw.split("?")[0] || "positions";
    var sym = "";
    if (page.indexOf("stock/") === 0) {
      sym = decodeURIComponent(page.slice(6)).trim().toUpperCase();
      page = "stock";
    }
    return { page: page, symbol: sym };
  }

  /* ---------------- 本地离线精炼语音播报 (TTS) ---------------- */
  function extractSpeakableSummary(mdText) {
    var clean = String(mdText || "")
      .replace(/```[\s\S]*?```/g, "")
      .replace(/`[^`]+`/g, "")
      .replace(/\*\*([^*]+)\*\*/g, "$1")
      .replace(/^[#>*\-\d.]+\s+/gm, "")
      .replace(/\b[0-9a-f]{6,}\.[0-9a-f]{6,}(?:\.\d+)*\b/gi, "")
      .replace(/\s+/g, " ")
      .trim();
    if (!clean) return "";
    // 只取前 2 句精炼结论（最多 110 字），绝不念长表格
    var sentences = clean.split(/(?<=[。！？!?；;\n])/);
    var picked = sentences.slice(0, 2).join("").trim();
    return picked.length > 115 ? picked.slice(0, 115) : picked;
  }

  function stopSpeaking() {
    if (root.speechSynthesis) {
      try { root.speechSynthesis.cancel(); } catch (_e) {}
    }
  }

  function speakText(rawMd, onDone) {
    stopSpeaking();
    if (!root.speechSynthesis || typeof SpeechSynthesisUtterance === "undefined") {
      if (onDone) onDone();
      return;
    }
    var summary = extractSpeakableSummary(rawMd);
    if (!summary) {
      if (onDone) onDone();
      return;
    }
    // 半双工防回声：播报期间暂停 Web Speech 麦克风
    if (recObj && recActive) {
      try { recObj.stop(); } catch (_e) {}
    }
    var utt = new SpeechSynthesisUtterance(summary);
    utt.lang = "zh-CN";
    utt.rate = 1.08;
    var voices = root.speechSynthesis.getVoices ? root.speechSynthesis.getVoices() : [];
    var zhLocal = null;
    for (var i = 0; i < voices.length; i++) {
      var v = voices[i];
      if (v.lang && v.lang.indexOf("zh") === 0) {
        if (v.localService && (!zhLocal || v.name.indexOf("Tingting") >= 0)) zhLocal = v;
        else if (!zhLocal) zhLocal = v;
      }
    }
    if (zhLocal) utt.voice = zhLocal;
    utt.onend = function () { if (onDone) onDone(); };
    utt.onerror = function () { if (onDone) onDone(); };
    root.speechSynthesis.speak(utt);
  }

  function syncProviderUI() {
    var meta = PROVIDER_META[activeProvider] || PROVIDER_META["gemini-3-flash-preview"];
    var mainEl = $("ai-model-main");
    var subEl = $("ai-model-sub");
    if (mainEl) mainEl.textContent = meta.main;
    if (subEl) subEl.textContent = meta.sub;
    var menu = $("ai-model-menu");
    if (menu) {
      var opts = menu.querySelectorAll("[data-ai-prov]");
      for (var i = 0; i < opts.length; i++) {
        opts[i].classList.toggle("on", opts[i].getAttribute("data-ai-prov") === activeProvider);
      }
    }
  }

  function syncSendButton() {
    var btn = $("ai-send");
    var inp = $("ai-q");
    if (!btn) return;
    var isStop = !!(busy || liveWs);
    var hasText = !isStop && !!(inp && String(inp.value || "").trim().length > 0);
    btn.classList.toggle("is-stop", isStop);
    btn.classList.toggle("has-text", hasText);
    btn.title = liveWs ? "挂断实时通话" : busy ? "停止当前指令" : "发送";
  }

  function resizeComposerInput() {
    var inp = $("ai-q");
    if (!inp) return;
    inp.style.height = "auto";
    var nextH = inp.value ? Math.min(112, Math.max(24, inp.scrollHeight)) : 24;
    inp.style.height = nextH + "px";
    syncSendButton();
  }

  /* ---------------- 浏览器流式免按键语音输入 (STT) ---------------- */
  function syncVoiceButtons() {
    var ttsBtn = $("ai-tts-btn");
    if (ttsBtn) {
      ttsBtn.classList.toggle("is-on", ttsEnabled);
    }
    var ttsLbl = $("ai-tts-lbl");
    if (ttsLbl) {
      ttsLbl.textContent = ttsEnabled ? "播报开" : "播报";
    }
    var micBtn = $("ai-mic");
    if (micBtn) {
      micBtn.classList.toggle("is-rec", micHandsFree || recActive);
    }
    var liveBtn = $("ai-live-btn");
    if (liveBtn) {
      var on = !!liveWs;
      liveBtn.classList.toggle("is-on", on);
      liveBtn.title = on ? "点击挂断实时语音通话" : "Gemini 3.8 Live 全双工实时语音对话";
    }
    syncSendButton();
  }

  function startListeningOnce() {
    var SR = root.SpeechRecognition || root.webkitSpeechRecognition;
    if (!SR) {
      appendSysNotice("当前浏览器不支持原生语音识别（建议使用 Chrome 或 Safari）。");
      micHandsFree = false;
      syncVoiceButtons();
      return;
    }
    stopSpeaking(); // 开口立即停播，防回声自激
    if (recActive && recObj) return;

    var rec = new SR();
    recObj = rec;
    rec.lang = "zh-CN";
    rec.continuous = false;
    rec.interimResults = true;
    var finalStr = "";

    rec.onstart = function () {
      recActive = true;
      syncVoiceButtons();
      var inp = $("ai-q");
      if (inp) inp.placeholder = "正在聆听...（说完停顿自动发送）";
    };

    rec.onresult = function (event) {
      var interim = "";
      var finalized = "";
      for (var i = 0; i < event.results.length; i++) {
        var seg = event.results[i][0].transcript || "";
        if (event.results[i].isFinal) finalized += seg;
        else interim += seg;
      }
      finalStr = finalized;
      var inp = $("ai-q");
      if (inp) {
        inp.value = normalizeSpokenTickers(finalized + interim);
        resizeComposerInput();
      }
    };

    rec.onerror = function (ev) {
      recActive = false;
      if (ev && (ev.error === "not-allowed" || ev.error === "service-not-allowed")) {
        micHandsFree = false;
        appendSysNotice("麦克风权限未开启，请在浏览器地址栏允许麦克风访问。");
      }
      syncVoiceButtons();
    };

    rec.onend = function () {
      recActive = false;
      var inp = $("ai-q");
      if (inp) inp.placeholder = DEFAULT_PLACEHOLDER;
      syncVoiceButtons();
      // 仅发送语音识别引擎确认为 final 的转写，不将未定稿或手动输入草稿当作语音终句自动发走
      var spoken = normalizeSpokenTickers(finalStr).trim();
      if (spoken && !busy) {
        if (inp) {
          inp.value = "";
          resizeComposerInput();
        }
        sendPrompt(spoken, true);
      } else if (micHandsFree && !busy) {
        setTimeout(function () {
          if (micHandsFree && !busy && !liveWs) startListeningOnce();
        }, 350);
      }
    };

    try {
      rec.start();
    } catch (_e) {
      recActive = false;
      syncVoiceButtons();
    }
  }

  function toggleHandsFreeMic() {
    if (liveWs) {
      stopGeminiLive();
    }
    micHandsFree = !micHandsFree;
    if (micHandsFree) {
      // 开启连续语音时默认联动开启播报，体验完整对讲闭环
      if (!ttsEnabled) {
        ttsEnabled = true;
        try { localStorage.setItem("desk.aiTts", "1"); } catch (_e) {}
      }
      startListeningOnce();
    } else {
      stopSpeaking();
      if (recObj && recActive) {
        try { recObj.abort(); } catch (_e) {}
      }
      recActive = false;
      var inp = $("ai-q");
      if (inp) inp.placeholder = DEFAULT_PLACEHOLDER;
    }
    syncVoiceButtons();
  }

  /* ---------------- Gemini Live 原生全双工实时双向语音流 ---------------- */
  function setLiveBar(text, show) {
    var bar = $("ai-live-bar");
    if (!bar) return;
    bar.hidden = !show;
    if (show) bar.innerHTML = '<span>● ' + esc(text) + '</span><span class="lg-hk">随时开口可打断</span>';
  }

  function clearLivePlayback() {
    for (var i = 0; i < livePlayNodes.length; i++) {
      try { livePlayNodes[i].stop(); } catch (_e) {}
    }
    livePlayNodes = [];
    if (liveAudioCtx) liveNextTime = liveAudioCtx.currentTime;
  }

  function playPcm24kBase64(b64) {
    if (!liveAudioCtx || !b64) return;
    var bin = atob(b64);
    var len = bin.length >> 1;
    if (len <= 0) return;
    var f32 = new Float32Array(len);
    for (var i = 0; i < len; i++) {
      var lo = bin.charCodeAt(i * 2);
      var hi = bin.charCodeAt(i * 2 + 1);
      var s = (hi << 8) | lo;
      if (s >= 0x8000) s -= 0x10000;
      f32[i] = s / 32768;
    }
    var buf = liveAudioCtx.createBuffer(1, len, 24000);
    buf.getChannelData(0).set(f32);
    var src = liveAudioCtx.createBufferSource();
    src.buffer = buf;
    src.connect(liveAudioCtx.destination);
    var startAt = Math.max(liveAudioCtx.currentTime + 0.01, liveNextTime);
    src.start(startAt);
    liveNextTime = startAt + buf.duration;
    livePlayNodes.push(src);
    src.onended = function () {
      var idx = livePlayNodes.indexOf(src);
      if (idx >= 0) livePlayNodes.splice(idx, 1);
    };
  }

  function floatTo16kPcmBase64(inputF32, inRate) {
    var ratio = inRate / 16000;
    var outLen = Math.floor(inputF32.length / ratio);
    if (outLen <= 0) return "";
    var bytes = new Uint8Array(outLen * 2);
    for (var i = 0; i < outLen; i++) {
      var idx = Math.min(inputF32.length - 1, Math.floor(i * ratio));
      var s = Math.max(-1, Math.min(1, inputF32[idx]));
      var v = s < 0 ? s * 0x8000 : s * 0x7fff;
      var iv = v | 0;
      bytes[i * 2] = iv & 0xff;
      bytes[i * 2 + 1] = (iv >> 8) & 0xff;
    }
    var bin = "";
    for (var j = 0; j < bytes.length; j++) bin += String.fromCharCode(bytes[j]);
    return btoa(bin);
  }

  function stopGeminiLive() {
    clearLivePlayback();
    if (liveScriptNode) {
      try { liveScriptNode.disconnect(); } catch (_e) {}
      liveScriptNode = null;
    }
    if (liveMicStream) {
      liveMicStream.getTracks().forEach(function (t) { try { t.stop(); } catch (_e) {} });
      liveMicStream = null;
    }
    if (liveAudioCtx) {
      try { liveAudioCtx.close(); } catch (_e) {}
      liveAudioCtx = null;
    }
    if (liveWs) {
      var ws = liveWs;
      liveWs = null;
      try { ws.close(); } catch (_e) {}
    }
    liveUserTurn = null;
    liveBotTurn = null;
    liveBotBuf = "";
    liveUserBuf = "";
    setLiveBar("", false);
    syncVoiceButtons();
  }

  function startGeminiLive() {
    if (liveWs) {
      stopGeminiLive();
      return;
    }
    if (micHandsFree) {
      micHandsFree = false;
      if (recObj && recActive) { try { recObj.abort(); } catch (_e) {} }
      recActive = false;
    }
    stopSpeaking();

    var AC = root.AudioContext || root.webkitAudioContext;
    if (!AC || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      appendSysNotice("当前浏览器不支持 Web Audio 实时语音流。");
      return;
    }

    setLiveBar("正在连接 Gemini Live 全双工语音通道...", true);
    var proto = location.protocol === "https:" ? "wss:" : "ws:";
    var ws = new WebSocket(proto + "//" + location.host + "/api/ai/live-ws");
    liveWs = ws;
    syncVoiceButtons();

    ws.onmessage = function (ev) {
      var msg;
      try { msg = JSON.parse(ev.data); } catch (_e) { return; }
      if (msg.type === "ready") {
        setLiveBar("实时语音通话中（直连 14 项系统操控）", true);
        liveAudioCtx = new AC();
        liveNextTime = liveAudioCtx.currentTime;
        navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
        }).then(function (stream) {
          if (!liveWs || !liveAudioCtx) {
            stream.getTracks().forEach(function (t) { t.stop(); });
            return;
          }
          liveMicStream = stream;
          var src = liveAudioCtx.createMediaStreamSource(stream);
          var proc = liveAudioCtx.createScriptProcessor(4096, 1, 1);
          liveScriptNode = proc;
          proc.onaudioprocess = function (ae) {
            if (!liveWs || liveWs.readyState !== 1) return;
            var ch = ae.inputBuffer.getChannelData(0);
            var b64 = floatTo16kPcmBase64(ch, liveAudioCtx.sampleRate);
            if (b64) liveWs.send(JSON.stringify({ type: "audio", data: b64 }));
          };
          src.connect(proc);
          proc.connect(liveAudioCtx.destination);
        }).catch(function () {
          appendSysNotice("无法访问麦克风，请检查系统与浏览器麦克风权限。");
          stopGeminiLive();
        });
      } else if (msg.type === "audio" && msg.data) {
        playPcm24kBase64(msg.data);
      } else if (msg.type === "interrupted") {
        clearLivePlayback();
        liveBotTurn = null;
        liveBotBuf = "";
      } else if (msg.type === "user_transcript" && msg.text) {
        liveUserBuf += msg.text;
        if (!liveUserTurn) {
          appendUserBubble(liveUserBuf);
          var log = $("ai-log");
          liveUserTurn = log ? log.lastElementChild : null;
        } else {
          var ub = liveUserTurn.querySelector(".ai-bub");
          if (ub) ub.textContent = liveUserBuf;
        }
        scrollBottom();
      } else if (msg.type === "bot_transcript" && msg.text) {
        liveUserTurn = null;
        liveUserBuf = "";
        liveBotBuf += msg.text;
        if (!liveBotTurn) {
          liveBotTurn = createAssistantTurn();
          var st = liveBotTurn ? liveBotTurn.querySelector(".ai-status") : null;
          if (st) st.hidden = true;
        }
        var bb = liveBotTurn ? liveBotTurn.querySelector(".ai-bub") : null;
        if (bb) {
          bb.hidden = false;
          bb.innerHTML = renderMarkdown(liveBotBuf);
        }
        scrollBottom();
      } else if (msg.type === "tool_call" && msg.tool) {
        if (!liveBotTurn) liveBotTurn = createAssistantTurn();
        var toolsEl = liveBotTurn ? liveBotTurn.querySelector(".ai-tools") : null;
        if (toolsEl) {
          var tag = document.createElement("span");
          tag.className = "ai-tbadge is-act";
          tag.textContent = "⚡ " + msg.tool;
          toolsEl.appendChild(tag);
        }
      } else if (msg.type === "ui_action") {
        if (!liveBotTurn) liveBotTurn = createAssistantTurn();
        var liveCardsEl = liveBotTurn ? liveBotTurn.querySelector(".ai-cards") : null;
        applyUiAction(msg, liveCardsEl);
      } else if (msg.type === "confirm_card") {
        if (!liveBotTurn) liveBotTurn = createAssistantTurn();
        var cardsEl = liveBotTurn ? liveBotTurn.querySelector(".ai-cards") : null;
        appendConfirmCard(cardsEl, msg);
      } else if (msg.type === "turn_complete") {
        liveUserTurn = null;
        liveUserBuf = "";
        if (liveBotBuf) {
          liveBotTurn = null;
          liveBotBuf = "";
        }
      } else if (msg.type === "error") {
        appendSysNotice(msg.error || "实时语音连接失败");
        stopGeminiLive();
      }
    };

    ws.onerror = function () {
      stopGeminiLive();
    };
    ws.onclose = function () {
      stopGeminiLive();
    };
  }

  /* ---------------- Markdown 与消息气泡 ---------------- */
  function renderMarkdown(text) {
    var safe = esc(text || "");
    safe = safe.replace(/```([\s\S]*?)```/g, function (_m, code) {
      return '<pre class="ai-pre"><code>' + code.trim() + "</code></pre>";
    });
    safe = safe.replace(/`([^`\n]+)`/g, '<code class="ai-code">$1</code>');
    safe = safe.replace(/\*\*([^*\n]+)\*\*/g, "<b>$1</b>");
    var lines = safe.split(/\r?\n/);
    var out = [];
    var inList = false;
    for (var i = 0; i < lines.length; i++) {
      var ln = lines[i];
      if (/^#{1,4}\s+/.test(ln)) {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push('<div class="ai-mh">' + ln.replace(/^#{1,4}\s+/, "") + "</div>");
      } else if (/^\s*[-*]\s+/.test(ln)) {
        if (!inList) { out.push('<ul class="ai-ul">'); inList = true; }
        out.push("<li>" + ln.replace(/^\s*[-*]\s+/, "") + "</li>");
      } else if (/^\s*\d+\.\s+/.test(ln)) {
        if (!inList) { out.push('<ul class="ai-ul">'); inList = true; }
        out.push("<li>" + ln + "</li>");
      } else if (!ln.trim()) {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push('<div class="ai-gap"></div>');
      } else {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push("<div>" + ln + "</div>");
      }
    }
    if (inList) out.push("</ul>");
    return out.join("");
  }

  function quickPrompts() {
    var ctx = currentContext();
    if (ctx.symbol) {
      return [
        "分析 " + ctx.symbol + " 今日 σ 波动带与第一支撑位",
        "假设 " + ctx.symbol + " 今日低高点区间，算收益最高的 Call/Put 买卖价",
        "把 " + ctx.symbol + " 加入我的自选关注",
      ];
    }
    if (ctx.page === "returns") {
      return [
        "复盘近一周盈亏报告与待核对配对缺口",
        "把最近最大一笔卖单归入新建的「重点复盘报告」",
        "查看所有命名操作报告",
      ];
    }
    return [
      "盘点账户净值、持仓与未成交挂单",
      "打开 NVDA 个股详情页看支撑位",
      "打开盈亏报告复盘近一周表现",
    ];
  }

  function renderQuickBar() {
    var bar = $("ai-quick");
    if (!bar) return;
    bar.innerHTML = quickPrompts().map(function (p) {
      return '<button type="button" class="ai-qpill" data-ai-prompt="' + esc(p) + '">' + esc(p) + "</button>";
    }).join("");
  }

  function renderEmptyHint() {
    var log = $("ai-log");
    if (!log || log.children.length) return;
    log.innerHTML = '<div class="ai-welcome">' +
      '<div class="ai-wt">右侧常驻看盘副驾 · 双引擎随心切换</div>' +
      '<div class="ai-ws">• 左下角可一键切换 <b>Gemini 3 Flash / 3.5 Lite</b>（秒回操控）与 <b>Codex CLI</b><br>' +
      '• 右下角点 <b>黑色声波星标</b> 开启 Gemini 3.8 Live 全双工实时语音通话（随时开口打断）<br>' +
      '• 点 <b>麦克风图标</b> 开启浏览器免按键连续语音输入；左边缘可自由拖拽调宽</div>' +
      "</div>";
  }

  function scrollBottom() {
    var log = $("ai-log");
    if (log) log.scrollTop = log.scrollHeight;
  }

  function appendSysNotice(text) {
    var log = $("ai-log");
    if (!log) return;
    var w = log.querySelector(".ai-welcome");
    if (w) w.remove();
    var div = document.createElement("div");
    div.className = "ai-msg ai-bot";
    div.innerHTML = '<div class="ai-bub"><span class="lg-down">' + esc(text) + "</span></div>";
    log.appendChild(div);
    scrollBottom();
  }

  function appendUserBubble(text) {
    var log = $("ai-log");
    if (!log) return;
    var w = log.querySelector(".ai-welcome");
    if (w) w.remove();
    var div = document.createElement("div");
    div.className = "ai-msg ai-user";
    div.innerHTML = '<div class="ai-bub">' + esc(text) + "</div>";
    log.appendChild(div);
    scrollBottom();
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

  function applyUiAction(act, cardsEl) {
    if (!act || typeof act !== "object") return;
    var ref = Array.isArray(act.refresh) ? act.refresh : [];

    if (ref.indexOf("watchlist") >= 0 || ref.indexOf("picks") >= 0) {
      fetch("/api/watchlist", { credentials: "same-origin" })
        .then(function (r) { return r && r.ok ? r.json() : null; })
        .then(function (d) {
          if (d && Array.isArray(d.symbols) && root.DeskPanel && root.DeskPanel.syncFollow) {
            root.DeskPanel.syncFollow(d.symbols);
          }
        })
        .catch(function () {});
    }

    if (act.select_op_id && root.LedgerBoard && root.LedgerBoard.selectOp) {
      root.LedgerBoard.selectOp(act.select_op_id);
    } else if (ref.indexOf("reports") >= 0 && root.LedgerBoard && root.LedgerBoard.load) {
      root.LedgerBoard.load(true);
    }

    if (
      ref.indexOf("drafts") >= 0 ||
      ref.indexOf("positions") >= 0 ||
      ref.indexOf("orders") >= 0 ||
      ref.indexOf("notices") >= 0 ||
      ref.indexOf("status") >= 0
    ) {
      fetch("/api/snapshot", { credentials: "same-origin" })
        .then(function (r) { return r && r.ok ? r.json() : null; })
        .then(function (snap) {
          if (!snap) return;
          if (root.DeskPanel && root.DeskPanel.onSnapshot) root.DeskPanel.onSnapshot(snap);
          if (root.PanelRender && root.PanelRender.apply) root.PanelRender.apply(snap);
        })
        .catch(function () {});
    }

    if (act.range_strategy && root.DeskRangePricer && root.DeskRangePricer.appendToAiTurn) {
      var targetCards = cardsEl;
      if (!targetCards) {
        var fallbackTurn = createAssistantTurn();
        targetCards = fallbackTurn ? fallbackTurn.querySelector(".ai-cards") : null;
      }
      if (targetCards) root.DeskRangePricer.appendToAiTurn(targetCards, act.range_strategy);
    }

    if (act.open_order_preview && act.open_order_preview.preview_id) {
      var previewId = act.open_order_preview.preview_id;
      fetch("/api/order-ticket/preview-record/" + encodeURIComponent(previewId), { credentials: "same-origin" })
        .then(function (r) { return r && r.ok ? r.json() : null; })
        .then(function (rec) {
          if (!rec || !rec.ok) return;
          if (root.OrderHub && root.OrderHub.openPreviewFromServer) {
            root.OrderHub.openPreviewFromServer(rec);
          } else if (root.OrderModal && root.OrderModal.openPreview) {
            root.OrderModal.openPreview({
              sheet: rec.sheet,
              previewId: rec.preview_id,
              aiInitiated: !!rec.ai_initiated,
              payload: rec.canonical_payload,
            });
          }
        })
        .catch(function () {});
    }

    if (act.navigate && typeof act.navigate === "string" && act.navigate.charAt(0) === "#") {
      var nextHash = act.navigate.slice(1);
      if (location.hash.replace(/^#/, "") !== nextHash) {
        location.hash = nextHash;
      } else if (root.PanelPages && root.PanelPages.show) {
        root.PanelPages.show(nextHash.split(/[?&/]/)[0]);
      }
    }
  }

  function appendConfirmCard(cardsEl, ev) {
    if (!cardsEl || !ev || !ev.proposal_id) return;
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
    if (abortCtrl) {
      try { abortCtrl.abort(); } catch (_e) {}
      abortCtrl = null;
    }
    stopSpeaking();
    setBusy(false);
    threadMap[activeProvider] = "";
    autoThreads = { local: "", gemini: "", codex: "" };
    autoPinnedCloud = false;
    activeAutoTarget = "";
    var inp = $("ai-q");
    if (inp) {
      inp.value = "";
      resizeComposerInput();
    }
    var log = $("ai-log");
    if (log) log.innerHTML = "";
    renderEmptyHint();
    renderQuickBar();
  }

  function sendPrompt(rawText, fromVoice) {
    var text = String(rawText || "").trim();
    if (!text) return;
    if (liveWs && liveWs.readyState === 1) {
      appendUserBubble(text);
      liveWs.send(JSON.stringify({ type: "text", text: text }));
      var qIn = $("ai-q");
      if (qIn) {
        qIn.value = "";
        resizeComposerInput();
      }
      return;
    }
    if (busy) {
      streamReqSeq += 1;
      if (abortCtrl) {
        try { abortCtrl.abort(); } catch (_e) {}
        abortCtrl = null;
      }
      setBusy(false);
      return;
    }

    stopSpeaking();
    var inp = $("ai-q");
    if (inp) {
      inp.value = "";
      resizeComposerInput();
    }
    var reqProv = activeProvider;
    var isAutoReq = reqProv === "auto";
    streamReqSeq += 1;
    var mySeq = streamReqSeq;
    appendUserBubble(text);
    var turnEl = createAssistantTurn();
    var statusEl = turnEl ? turnEl.querySelector(".ai-status") : null;
    var toolsEl = turnEl ? turnEl.querySelector(".ai-tools") : null;
    var bubEl = turnEl ? turnEl.querySelector(".ai-bub") : null;
    var spkBtn = turnEl ? turnEl.querySelector("[data-ai-speak]") : null;
    var cardsEl = turnEl ? turnEl.querySelector(".ai-cards") : null;
    var msgChunks = [];
    var routePillHtml = "";

    function renderBubHtml(innerHtml) {
      if (!bubEl) return;
      bubEl.hidden = false;
      bubEl.innerHTML = routePillHtml + innerHtml;
    }

    var reqBody = {
      prompt: text,
      provider: reqProv,
      thread_id: isAutoReq ? "" : (threadMap[reqProv] || ""),
      context: currentContext(),
    };
    if (isAutoReq) {
      reqBody.auto_threads = Object.assign({}, autoThreads);
      reqBody.auto_pinned_cloud = autoPinnedCloud;
    }

    setBusy(true);
    abortCtrl = window.AbortController ? new AbortController() : null;

    fetch("/api/ai/stream", {
      method: "POST",
      credentials: "same-origin",
      headers: csrfHeaders(),
      body: JSON.stringify(reqBody),
      signal: abortCtrl ? abortCtrl.signal : undefined,
    })
      .then(function (res) {
        if (mySeq !== streamReqSeq) return;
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
          if (mySeq !== streamReqSeq) return;
          if (statusEl) statusEl.hidden = true;
          setBusy(false);
          var fullMd = msgChunks.join("\n\n");
          if (fullMd && spkBtn) {
            spkBtn.hidden = false;
            spkBtn.setAttribute("data-raw-md", fullMd);
          }
          if (fullMd && (ttsEnabled || fromVoice)) {
            speakText(fullMd, function () {
              if (micHandsFree && !busy && !liveWs) startListeningOnce();
            });
          } else if (micHandsFree && !busy && !liveWs) {
            startListeningOnce();
          }
        }

        function handleEvent(ev) {
          if (mySeq !== streamReqSeq || !ev || !ev.type) return;
          if (ev.type === "route") {
            activeAutoTarget = String(ev.target || "");
            autoPinnedCloud = !!ev.pinned_cloud;
            routePillHtml = formatRoutePill(ev);
            renderBubHtml(msgChunks.length ? renderMarkdown(msgChunks.join("\n\n")) : "");
            scrollBottom();
          } else if (ev.type === "thread" && ev.thread_id) {
            if (isAutoReq) {
              if (activeAutoTarget) autoThreads[activeAutoTarget] = String(ev.thread_id);
            } else {
              threadMap[reqProv] = String(ev.thread_id);
            }
          } else if (ev.type === "status") {
            if (statusEl) {
              statusEl.hidden = false;
              statusEl.textContent = ev.text || "正在处理...";
            }
          } else if (ev.type === "tool_done") {
            if (toolsEl && ev.label) {
              var tag = document.createElement("span");
              var isAct = !!ACTION_TOOLS[ev.tool || ""];
              tag.className = "ai-tbadge" + (isAct ? " is-act" : "");
              tag.textContent = (isAct ? "⚡ 已执行 " : "✓ 已读取 ") + ev.label;
              toolsEl.appendChild(tag);
            }
          } else if (ev.type === "ui_action") {
            applyUiAction(ev, cardsEl);
          } else if (ev.type === "confirm_card") {
            appendConfirmCard(cardsEl, ev);
          } else if (ev.type === "message" && ev.text) {
            msgChunks.push(String(ev.text));
            renderBubHtml(renderMarkdown(msgChunks.join("\n\n")));
            scrollBottom();
          } else if (ev.type === "error") {
            renderBubHtml('<span class="lg-down">' + esc(ev.error || "调用出错") + "</span>");
          } else if (ev.type === "done") {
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
                try {
                  handleEvent(JSON.parse(jsonStr));
                } catch (_err) {}
              }
            }
            return pump();
          });
        }
        return pump();
      })
      .catch(function (err) {
        if (mySeq !== streamReqSeq) return;
        if (statusEl) statusEl.hidden = true;
        if (err && err.name === "AbortError") {
          if (bubEl && !msgChunks.length) {
            renderBubHtml('<span class="an-meta">已中止本次指令</span>');
          }
        } else if (bubEl) {
          renderBubHtml('<span class="lg-down">' + esc((err && err.message) || "AI 连接异常") + "</span>");
        }
        setBusy(false);
      });
  }

  /* ---------------- 右侧停靠栏拖拽调宽与初始化 ---------------- */
  function bindDockSplit() {
    var split = $("ai-split");
    var mask = $("ai-mask");
    if (!split || !mask || split._bound) return;
    split._bound = true;

    try {
      var savedW = Number(localStorage.getItem("desk.aiDockWidth") || 0);
      if (savedW >= 260 && savedW <= 720) {
        mask.style.setProperty("--ai-dock-w", savedW + "px");
      }
      if (localStorage.getItem("desk.aiOpen") === "1") {
        mask.hidden = false;
        var navAi = document.querySelector('.sidenav .nv[data-nav="ai"]');
        if (navAi) navAi.classList.add("on");
      }
    } catch (_e) {}

    var dragging = false;
    var rafId = 0;

    split.addEventListener("mousedown", function (ev) {
      ev.preventDefault();
      dragging = true;
      split.classList.add("is-drag");
      document.body.style.userSelect = "none";
      document.body.style.cursor = "col-resize";
    });

    split.addEventListener("dblclick", function () {
      mask.style.setProperty("--ai-dock-w", "360px");
      try { localStorage.setItem("desk.aiDockWidth", "360"); } catch (_e) {}
      window.dispatchEvent(new Event("resize"));
    });

    window.addEventListener("mousemove", function (ev) {
      if (!dragging) return;
      var maxAllowed = Math.min(720, Math.max(260, window.innerWidth - 440));
      var w = Math.max(260, Math.min(maxAllowed, window.innerWidth - ev.clientX));
      mask.style.setProperty("--ai-dock-w", w + "px");
      try { localStorage.setItem("desk.aiDockWidth", String(Math.round(w))); } catch (_e) {}
      if (!rafId && typeof requestAnimationFrame === "function") {
        rafId = requestAnimationFrame(function () {
          rafId = 0;
          window.dispatchEvent(new Event("resize"));
        });
      }
    });

    window.addEventListener("mouseup", function () {
      if (!dragging) return;
      dragging = false;
      split.classList.remove("is-drag");
      document.body.style.userSelect = "";
      document.body.style.cursor = "";
      window.dispatchEvent(new Event("resize"));
    });
  }

  function bind() {
    var drawer = $("ai-drawer");
    if (!drawer || drawer._aiBound) return;
    drawer._aiBound = true;
    bindDockSplit();
    syncProviderUI();
    renderEmptyHint();
    renderQuickBar();
    syncVoiceButtons();
    resizeComposerInput();

    function setModelMenu(open) {
      var mEl = $("ai-model-menu");
      if (!mEl) return;
      mEl.hidden = !open;
      if (root.DeskCore) {
        if (open && root.DeskCore.pushEsc) {
          root.DeskCore.pushEsc("ai-model-menu", function () { setModelMenu(false); });
        } else if (!open && root.DeskCore.popEsc) {
          root.DeskCore.popEsc("ai-model-menu");
        }
      }
    }

    document.addEventListener("click", function (ev) {
      var menu = $("ai-model-menu");
      if (menu && !menu.hidden && !ev.target.closest(".ai-mwrap")) {
        setModelMenu(false);
      }
    });

    drawer.addEventListener("click", function (ev) {
      if (ev.target.closest("#ai-close")) {
        stopSpeaking();
        if (micHandsFree) toggleHandsFreeMic();
        if (liveWs) stopGeminiLive();
        setModelMenu(false);
        var mask = $("ai-mask");
        if (mask) mask.hidden = true;
        try { localStorage.setItem("desk.aiOpen", "0"); } catch (_e) {}
        var btn = $("btn-ai");
        if (btn) btn.classList.remove("on");
        var navAi = document.querySelector('.sidenav .nv[data-nav="ai"]');
        if (navAi) navAi.classList.remove("on");
        if (typeof requestAnimationFrame === "function") {
          requestAnimationFrame(function () { window.dispatchEvent(new Event("resize")); });
        }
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
          activeProvider = nextProv;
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
      if (ev.target.closest("#ai-tts-btn")) {
        ttsEnabled = !ttsEnabled;
        try { localStorage.setItem("desk.aiTts", ttsEnabled ? "1" : "0"); } catch (_e) {}
        if (!ttsEnabled) stopSpeaking();
        syncVoiceButtons();
        return;
      }
      if (ev.target.closest("#ai-mic")) {
        toggleHandsFreeMic();
        return;
      }
      if (ev.target.closest("#ai-live-btn")) {
        startGeminiLive();
        return;
      }
      var spk = ev.target.closest("[data-ai-speak]");
      if (spk) {
        var md = spk.getAttribute("data-raw-md") || "";
        speakText(md);
        return;
      }
      if (ev.target.closest("#ai-send")) {
        var inp = $("ai-q");
        if (liveWs) {
          stopGeminiLive();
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
            if (!data || !data.ok) {
              if (card) card.innerHTML = '<div class="lg-down">' + esc((data && data.error) || "操作未能完成") + "</div>";
              return;
            }
            if (card) card.innerHTML = '<div class="lg-up">✓ ' + esc(data.message || "已确认执行") + "</div>";
            if (data.ui_action) applyUiAction(data.ui_action);
          })
          .catch(function () {
            if (card) card.innerHTML = '<div class="lg-down">网络异常，确认失败</div>';
          });
        return;
      }
      var cancelBtn = ev.target.closest("[data-ai-prop-cancel]");
      if (cancelBtn) {
        var cCard = cancelBtn.closest(".ai-ccard");
        if (cCard) cCard.innerHTML = '<div class="lg-hdim">已取消该操作</div>';
        return;
      }
      var qp = ev.target.closest("[data-ai-prompt]");
      if (qp && !busy) {
        sendPrompt(qp.getAttribute("data-ai-prompt"), false);
      }
    });

    var inp = $("ai-q");
    if (inp) {
      inp.addEventListener("input", resizeComposerInput);
      inp.addEventListener("keydown", function (ev) {
        if (ev.isComposing || ev.keyCode === 229) return;
        if (ev.key === "Enter" && !ev.shiftKey) {
          ev.preventDefault();
          if (!busy) sendPrompt(inp.value, false);
        }
      });
    }

    window.addEventListener("hashchange", renderQuickBar);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bind);
  else bind();

  root.DeskAI = {
    sendPrompt: sendPrompt,
    resetChat: resetChat,
    applyUiAction: applyUiAction,
    stopGeminiLive: stopGeminiLive,
  };
})(window);
