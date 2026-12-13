/* 合天 AI 入口本地常驻语音唤醒控制器（默认「旺财旺财」，复用 AudioWorklet + 18081 KWS/ASR，严禁远端回传待机音频）。 */
(function (root) {
  "use strict";

  var MASTER_CH = "hetian_wake_master";
  var MASTER_LS_KEY = "desk.aiWakeMaster";
  var PET_POS_LS_KEY = "desk.aiWakePetPos";
  var SAMPLE_RATE = 16000;
  var FRAME_SAMPLES = 640;
  var MAX_RING_FRAMES = 95;
  var MAX_LIVE_PRE_FRAMES = 75;
  var POST_WAKE_WINDOW_MS = 350;
  var SILENCE_STOP_MS = 1100;
  var NO_SPEECH_TIMEOUT_MS = 5500;
  var MAX_LISTEN_MS = 12000;
  var COOLDOWN_MS = 650;
  var ECHO_GUARD_MS = 180;
  var VAD_SPEECH_RMS = 0.022;

  var TRADE_FOLLOWUP_RE = /(?:买|卖|做多|做空|开仓|建仓|平仓|清仓|全平|加仓|减仓|下单|发单|报单|撤单|撤销|撤掉|全撤|取消(?:挂单|委托|订单|第)?|改价|改单|调整|修改|挂单|委托|止盈|止损|市价|限价|\d+(?:\.\d+)?\s*(?:股|张|手)|buy|sell|cancel|amend|mkt|lmt|oca)/i;
  var PURE_VIEW_FOLLOWUP_ALLOW_RE = /^(?:请|帮我)?(?:(?:查看|看看|看下|打开|切到|切换到?|跳到)(?:我的)?(?:挂单|委托|订单)(?:页|页面|列表)?|(?:查看|切到|切换)(?:挂单)?历史归档(?:委托)?|(?:只看|切到|切换)活动(?:挂单|委托))[。！？!?\s]*$/;
  var STOP_PHRASE_RE = /^(?:退下|没事了|不用了|算了|闭嘴|结束对话|结束唤醒)[吧啊呀嘛呢\s,，。.!！?？~～]*$/;
  var OPEN_LIVE_NEG_RE = /(?:不要|不用|别|勿|没|关|退|停|挂|结束)/;
  var OPEN_LIVE_PHRASE_RE = /^(?:请|帮我|给我|我要|想)?\s*(?:打开|开启|启动|进入|唤醒|切到|切换(?:到|至|成)?|连上|连接)?\s*(?:gemini\s*)?(?:实时(?:语音)?(?:对话|通话|聊天)|实时语音|语音通话|live\s*(?:对话|通话|模式)?)[吧啊呀嘛呢哈咯\s,，。.!！?？~～]*$/i;

  var tabId = "tab_" + Math.random().toString(36).slice(2, 10) + "_" + Date.now();
  var state = "off"; // off | starting | standby | paused | awake | listening | transcribing | dispatching | followup | live_handoff
  var sessionGen = 0;
  var turnGen = 0;
  var config = {
    keyword: "旺财旺财",
    pinyin: "w àng c ái w àng c ái",
    mode: "live",
    sensitivity: "mid",
    reply_enabled: true,
    followup_enabled: true,
    followup_sec: 8,
    allow_cloud_escalate: false,
    auto_start: true,
    live_idle_timeout_sec: 90,
  };
  var kwsStatus = { ok: false, ready: false, model: "", error: "" };
  var installCmd = "bash restart/engine/scripts/local_ai_stack.sh install-kws";
  var loopbackOk = true;
  var loopbackReason = "";
  var popoverOpen = false;
  var escPushed = false;
  var peerPreempted = false;
  var resumeAfterLive = false;
  var restorePetAfterLive = false;
  var customPetWelcome = "";
  var petMode = false;
  var petAutoMinimizeNext = false;
  var petDormantReady = false;
  var autoStartAttempted = false;
  var autoStartDeferred = false;
  var userStoppedManually = false;
  var startPromise = null;
  var currentStartIsAuto = false;
  var wsReadyReceived = false;
  var wsConfigAligning = false;
  var audioUnlockBound = false;
  var audioUnlockHandler = null;
  var petBubbleTimer = null;
  var petBubbleText = "";
  var petBubbleIsErr = false;
  var petBubbleKind = "";
  var activeProbeId = "";
  var lastProbePrompt = "";
  var lastMissingKey = "";
  var probeSilenceRetries = 0;
  var probeStallCount = 0;
  var cloudFollowupActive = false;
  var petPos = null;
  var petDragState = null;
  var petDragMoved = false;
  var stickyBarMsg = "";
  var stickyBarKind = "";

  var ws = null;
  var audioCtx = null;
  var micStream = null;
  var micSource = null;
  var captureNode = null;
  var scriptNode = null;
  var zeroGain = null;
  var downsampler = null;

  var localSamplesTotal = 0;
  var kwsSamplesSent = 0;
  var wsEpoch = 0;
  var ringFrames = [];
  var captureFrames = [];
  var captureStartAt = 0;
  var captureSpeechSeen = false;
  var captureLastSpeechAt = 0;
  var captureMuteUntil = 0;
  var wakeLocalEndSample = 0;
  var wakeHitArriveSample = 0;
  var listeningFromFollowup = false;
  var frozenCtx = null;
  var cooldownUntil = 0;
  var ttsCooldownUntil = 0;
  var prevTtsPlaying = false;
  var ownTurnSpeaking = false;
  var transcribeAbort = null;
  var dispatchAbort = null;

  var replyAudioUrl = "";
  var replyAudioEl = null;

  var splitTimer = null;
  var listenTickTimer = null;
  var followupTimer = null;
  var followupWaitTimer = null;
  var noticeTimer = null;
  var followupSecLeft = 0;
  var dispatchTimer = null;
  var avoidTimer = null;
  var liveWatchTimer = null;
  var liveResumeTimer = null;
  var livePreBufferActive = false;
  var livePreCapturing = false;
  var livePreCaptureGen = -1;
  var livePreFrames = [];
  var livePreVoicedCount = 0;
  var livePreSafetyTimer = null;
  var retry4429Timer = null;
  var retry4429Count = 0;
  var waveRaf = 0;
  var waveLevels = [];

  var bc = null;
  var obs = null;
  var bound = false;

  function $(id) {
    return typeof document !== "undefined" ? document.getElementById(id) : null;
  }

  function esc(v) {
    if (root.DeskCore && root.DeskCore.esc) return root.DeskCore.esc(v);
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function csrfToken() {
    if (typeof document === "undefined" || !document.querySelector) return "";
    var meta = document.querySelector('meta[name="ibkr-csrf"]');
    return meta ? String(meta.getAttribute("content") || "").trim() : "";
  }

  function csrfHeaders() {
    var h = { "Content-Type": "application/json" };
    var t = csrfToken();
    if (t) h["X-CSRF-Token"] = t;
    return h;
  }

  function refreshCsrf() {
    if (root.DeskAI && typeof root.DeskAI.refreshCsrfToken === "function") return root.DeskAI.refreshCsrfToken();
    return Promise.resolve("");
  }

  function isLoopbackOrigin() {
    if (root.isSecureContext === false) return false;
    var hn = String((root.location && root.location.hostname) || "").trim().toLowerCase();
    return hn === "127.0.0.1" || hn === "localhost" || hn === "::1" || hn === "[::1]";
  }

  function isOrderModalOpen() {
    var m = $("otMask");
    return !!(m && m.classList && m.classList.contains("on"));
  }

  function isTtsBusy() {
    var playing = !!(root.DeskAITts && typeof root.DeskAITts.isPlaying === "function" && root.DeskAITts.isPlaying());
    if (playing) {
      prevTtsPlaying = true;
      ttsCooldownUntil = Date.now() + 300;
      return true;
    }
    if (prevTtsPlaying) {
      prevTtsPlaying = false;
      ttsCooldownUntil = Date.now() + 300;
    }
    return Date.now() < ttsCooldownUntil;
  }

  function isPttBusy() {
    if (!root.VoicePTT) return false;
    return !!(
      (typeof root.VoicePTT.isActive === "function" && root.VoicePTT.isActive()) ||
      (typeof root.VoicePTT.isRecording === "function" && root.VoicePTT.isRecording())
    );
  }

  function isManualLiveBusy() {
    return state !== "live_handoff" && !!(root.DeskAI && typeof root.DeskAI.isLiveOn === "function" && root.DeskAI.isLiveOn());
  }

  function isExternalAvoidanceActive() {
    if (isOrderModalOpen() || isPttBusy() || isManualLiveBusy() || peerPreempted) return true;
    if (typeof document !== "undefined" && document.hidden === true) return true;
    return false;
  }

  function isAvoidanceActive() {
    var ttsNow = isTtsBusy();
    if (isExternalAvoidanceActive()) return true;
    if (!ownTurnSpeaking && ttsNow) return true;
    return false;
  }

  function isTradeUtteranceBlockedInFollowup(text) {
    var s = String(text || "").trim();
    if (!s || PURE_VIEW_FOLLOWUP_ALLOW_RE.test(s)) return false;
    return TRADE_FOLLOWUP_RE.test(s);
  }

  function escapeRegExp(s) {
    return String(s || "").replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  function stripLeadingWakePhrase(text, kw) {
    var raw = String(text || "").trim();
    var w = String(kw || config.keyword || "").trim();
    if (!raw || !w) return raw;
    var sep = "[\\s,，、。.!！?？:：;；~～\\-]*";
    var sepReq = "[\\s,，、。.!！?？:：;；~～\\-]+";
    var parts = [];
    for (var i = 0; i < w.length; i++) parts.push(escapeRegExp(w.charAt(i)));
    var re = new RegExp("^\\s*" + parts.join(sep) + sep);
    var m = raw.match(re);
    if (m) return raw.slice(m[0].length).trim();
    if (w === "旺财旺财") {
      var mHom = raw.match(new RegExp("^\\s*[旺汪王网万]" + sep + "[财才材柴]" + sep + "[旺汪王网万]" + sep + "[财才材柴]" + sep));
      if (mHom) return raw.slice(mHom[0].length).trim();
      if (new RegExp("^\\s*[旺汪]" + sep + "[财才]" + sep + "$").test(raw)) return "";
      var mHalfWc = raw.match(new RegExp("^\\s*[旺汪]" + sep + "[财才]" + sepReq));
      if (mHalfWc) return raw.slice(mHalfWc[0].length).trim();
    }
    if (w.length === 4 && w.slice(0, 2) === w.slice(2, 4)) {
      var halfPat = escapeRegExp(w.charAt(0)) + sep + escapeRegExp(w.charAt(1));
      if (new RegExp("^\\s*" + halfPat + sep + "$").test(raw)) return "";
      var mHalf = raw.match(new RegExp("^\\s*" + halfPat + sepReq));
      if (mHalf) return raw.slice(mHalf[0].length).trim();
    }
    return raw;
  }

  function isStopPhrase(text) {
    var clean = String(text || "").trim();
    return !!clean && STOP_PHRASE_RE.test(clean);
  }

  function isOpenLivePhrase(text) {
    var clean = String(text || "").trim();
    if (!clean || clean.length > 24 || OPEN_LIVE_NEG_RE.test(clean)) return false;
    return OPEN_LIVE_PHRASE_RE.test(clean);
  }

  function buildWavBlob(int16Arrays) {
    var totalSamples = 0;
    for (var i = 0; i < int16Arrays.length; i++) {
      totalSamples += int16Arrays[i] ? int16Arrays[i].length : 0;
    }
    var dataBytes = totalSamples * 2;
    var hdr = new ArrayBuffer(44);
    var dv = new DataView(hdr);
    function writeStr(off, s) {
      for (var k = 0; k < s.length; k++) dv.setUint8(off + k, s.charCodeAt(k));
    }
    writeStr(0, "RIFF");
    dv.setUint32(4, 36 + dataBytes, true);
    writeStr(8, "WAVE");
    writeStr(12, "fmt ");
    dv.setUint32(16, 16, true);
    dv.setUint16(20, 1, true);
    dv.setUint16(22, 1, true);
    dv.setUint32(24, SAMPLE_RATE, true);
    dv.setUint32(28, SAMPLE_RATE * 2, true);
    dv.setUint16(32, 2, true);
    dv.setUint16(34, 16, true);
    writeStr(36, "data");
    dv.setUint32(40, dataBytes, true);
    var parts = [hdr];
    for (var j = 0; j < int16Arrays.length; j++) {
      var arr = int16Arrays[j];
      if (!arr || !arr.length) continue;
      parts.push(new Uint8Array(arr.buffer, arr.byteOffset, arr.byteLength));
    }
    return new Blob(parts, { type: "audio/wav" });
  }

  function ensureMountedDom() {
    if (typeof document === "undefined" || !document.createElement) return;
    var dock = $("ai-dock");
    var shell = $("ai-composer-shell");
    var comp = $("ai-composer");
    var cright = comp ? comp.querySelector(".ai-cright") : null;
    var liveBar = $("ai-live-bar");
    var barHost = shell || dock;
    if (barHost && !$("ai-wake-bar")) {
      var bar = document.createElement("div");
      bar.id = "ai-wake-bar";
      bar.className = "ai-wake-bar";
      bar.hidden = true;
      bar.innerHTML =
        '<div class="ai-wake-bar-left">' +
          '<span class="ai-wake-bar-dot" aria-hidden="true"></span>' +
          '<span class="ai-wake-bar-text" id="ai-wake-bar-text"></span>' +
        "</div>" +
        '<div class="ai-wake-bar-right">' +
          '<span class="ai-wake-bar-cd" id="ai-wake-bar-cd" hidden>8s</span>' +
          '<button type="button" class="ai-wake-bar-act" id="ai-wake-bar-act">结束</button>' +
        "</div>";
      barHost.appendChild(bar);
    }
    if (cright && !$("ai-wake-pill")) {
      var pill = document.createElement("div");
      pill.id = "ai-wake-pill";
      pill.className = "ai-wake-pill";
      pill.innerHTML =
        '<button type="button" class="ai-wake-tbtn" id="ai-wake-toggle" title="点击开启或关闭本机常驻语音唤醒">' +
          '<span class="ai-wake-dot" aria-hidden="true"></span>' +
          '<span class="ai-wake-label" id="ai-wake-label">唤醒</span>' +
        "</button>" +
        '<span class="ai-wake-sep" aria-hidden="true"></span>' +
        '<button type="button" class="ai-wake-mbtn ai-wake-fexit" id="ai-wake-followup-exit" title="结束连续追问" hidden>×</button>' +
        '<button type="button" class="ai-wake-mbtn" id="ai-wake-pet-min" title="收起面板，缩为右下角旺财悬浮小宠物" hidden>' +
          '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 7c.3-2.4 1.4-3.4 3-3.4s2.7 1 3 3.4"/><path d="M2 7.2c2.2.8 4.1 1 6 1s3.8-.2 6-1c-.9 2.9-2.2 5.3-4 5.8H6c-1.8-.5-3.1-2.9-4-5.8z"/></svg>' +
        "</button>" +
        '<button type="button" class="ai-wake-mbtn" id="ai-wake-menu-btn" title="配置唤醒词、模式与灵敏度">' +
          '<svg viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7.5L6 4.5l3 3"/></svg>' +
        "</button>";
      var micBtn = $("ai-mic");
      if (micBtn && micBtn.parentNode === cright) cright.insertBefore(pill, micBtn);
      else cright.appendChild(pill);
    }
    if (shell && !$("ai-wake-pop")) {
      var pop = document.createElement("div");
      pop.id = "ai-wake-pop";
      pop.className = "ai-wake-pop";
      pop.hidden = true;
      pop.innerHTML =
        '<div class="ai-wake-pop-head">' +
          "<strong>语音唤醒</strong>" +
          '<span class="ai-wake-stpill" id="ai-wake-stpill"><i id="ai-wake-status-dot"></i><span id="ai-wake-status-txt">未就绪</span></span>' +
        "</div>" +
        '<div class="ai-wake-field">' +
          '<div class="ai-wake-flabel">' +
            '<label for="ai-wake-word" title="支持 2–8 个常用汉字，保存后热生效">唤醒词</label>' +
            '<span class="ai-wake-pinyin" id="ai-wake-pinyin"></span>' +
          "</div>" +
          '<div class="ai-wake-wrow">' +
            '<input id="ai-wake-word" type="text" maxlength="8" autocomplete="off" spellcheck="false" placeholder="旺财旺财" />' +
            '<button type="button" class="ai-wake-save" id="ai-wake-save">保存</button>' +
          "</div>" +
          '<div class="ai-wake-err" id="ai-wake-err" hidden></div>' +
        "</div>" +
        '<div class="ai-wake-row">' +
          '<span title="智能指令：一句连说或停顿后走本地+云端路由；Live 通话：直连 Gemini 4 Live">唤醒后</span>' +
          '<div class="ai-wake-seg" id="ai-wake-mode-seg">' +
            '<button type="button" data-wake-mode="smart">智能指令</button>' +
            '<button type="button" data-wake-mode="live">Live 通话</button>' +
          "</div>" +
        "</div>" +
        '<div class="ai-wake-row">' +
          '<span title="稳妥：减少环境人声误唤醒；灵敏：低声轻唤更易触发">灵敏度</span>' +
          '<div class="ai-wake-seg" id="ai-wake-sens-seg">' +
            '<button type="button" data-wake-sens="low">稳妥</button>' +
            '<button type="button" data-wake-sens="mid">标准</button>' +
            '<button type="button" data-wake-sens="high">灵敏</button>' +
          "</div>" +
        "</div>" +
        '<label class="ai-wake-chk" title="喊完唤醒词停顿时轻声回复「我在」">' +
          '<span>应答「我在」</span><input id="ai-wake-reply" type="checkbox" checked />' +
        "</label>" +
        '<label class="ai-wake-chk" title="指令完成后保留免唤醒连续追问窗（仅只读/导航）">' +
          '<span>连续追问</span><input id="ai-wake-followup" type="checkbox" checked />' +
        "</label>" +
        '<label class="ai-wake-chk" title="打开页面时自动开启旺财并在右下角待命">' +
          '<span>打开默认待命</span><input id="ai-wake-autostart" type="checkbox" checked />' +
        "</label>" +
        '<div class="ai-wake-foot">' +
          '<span id="ai-wake-foot-msg">本机离线语音已就绪</span>' +
          '<button type="button" class="ai-wake-copy" id="ai-wake-copy-cmd" hidden>复制安装命令</button>' +
        "</div>";
      shell.appendChild(pop);
    }
    if (shell && !$("ai-wake-wave")) {
      var wave = document.createElement("div");
      wave.id = "ai-wake-wave";
      wave.className = "ai-wave-pill ai-wake-wave";
      wave.hidden = true;
      wave.innerHTML =
        '<button type="button" class="ai-wbtn ai-wcancel" id="ai-wake-wave-cancel" title="取消当前语音 (Esc)">×</button>' +
        '<span class="ai-wake-wstatus" id="ai-wake-wave-status">聆听中</span>' +
        '<div class="ai-wcanvas-wrap">' +
          '<canvas id="ai-wake-wave-canvas" height="28"></canvas>' +
          '<span class="ai-wtime num" id="ai-wake-wave-time">0:00</span>' +
        "</div>" +
        '<button type="button" class="ai-wbtn ai-wsend" id="ai-wake-wave-send" title="结束并立即发送">↑</button>';
      shell.appendChild(wave);
    }
    var petHost = (typeof document !== "undefined" && document.body) || (dock && dock.parentNode) || shell;
    if (petHost && !$("ai-wake-pet")) {
      var pet = document.createElement("div");
      pet.id = "ai-wake-pet";
      pet.className = "ai-wake-pet";
      pet.hidden = true;
      pet.innerHTML =
        '<div class="ai-wake-pet-bub" id="ai-wake-pet-bub" hidden role="status">' +
          '<span class="ai-wake-pet-txt" id="ai-wake-pet-txt"></span>' +
          '<span class="ai-wake-pet-cd" id="ai-wake-pet-cd" hidden>8s</span>' +
        "</div>" +
        '<div class="ai-wake-pet-wrap">' +
          '<button type="button" class="ai-wake-pet-orb" id="ai-wake-pet-orb" title="旺财语音助手（点击展开副驾，按住拖动位置）" aria-label="旺财悬浮语音助手">' +
            '<span class="ai-wake-pet-ring" aria-hidden="true"></span>' +
            '<svg class="ai-wake-pet-svg" viewBox="0 0 56 56" fill="none" aria-hidden="true">' +
              "<defs>" +
                '<linearGradient id="xiaojin-crown-grad" x1="20%" y1="0%" x2="80%" y2="100%">' +
                  '<stop offset="0%" stop-color="#FFF9DB"/>' +
                  '<stop offset="36%" stop-color="#FFE066"/>' +
                  '<stop offset="76%" stop-color="#F59E0B"/>' +
                  '<stop offset="100%" stop-color="#B45309"/>' +
                "</linearGradient>" +
                '<linearGradient id="xiaojin-body-grad" x1="15%" y1="10%" x2="85%" y2="95%">' +
                  '<stop offset="0%" stop-color="#FFF0A8"/>' +
                  '<stop offset="32%" stop-color="#FBBF24"/>' +
                  '<stop offset="78%" stop-color="#D97706"/>' +
                  '<stop offset="100%" stop-color="#92400E"/>' +
                "</linearGradient>" +
                '<linearGradient id="xiaojin-rim-grad" x1="0%" y1="0%" x2="100%" y2="0%">' +
                  '<stop offset="0%" stop-color="#E5A00D"/>' +
                  '<stop offset="50%" stop-color="#FFFBEB"/>' +
                  '<stop offset="100%" stop-color="#E5A00D"/>' +
                "</linearGradient>" +
                '<linearGradient id="xiaojin-visor-grad" x1="0%" y1="0%" x2="0%" y2="100%">' +
                  '<stop offset="0%" stop-color="#3D2406"/>' +
                  '<stop offset="100%" stop-color="#1E1103"/>' +
                "</linearGradient>" +
              "</defs>" +
              '<ellipse cx="28" cy="46.2" rx="16.5" ry="2.6" fill="rgba(146,64,14,.22)"/>' +
              '<path d="M16.5 23.8 C16.8 14.8, 21.8 11.2, 28 11.2 C34.2 11.2, 39.2 14.8, 39.5 23.8 Z" fill="url(#xiaojin-crown-grad)" stroke="#B45309" stroke-width="1"/>' +
              '<path d="M20.5 16.2 C23 13.5, 29.5 13.2, 33.8 15.2" stroke="#FFFBEB" stroke-width="1.6" stroke-linecap="round" opacity="0.85"/>' +
              '<circle cx="28" cy="17.6" r="3.4" stroke="#B45309" stroke-width="0.95" fill="rgba(255,251,235,0.28)" opacity="0.82"/>' +
              '<rect x="26.7" y="16.3" width="2.6" height="2.6" rx="0.4" fill="#92400E" opacity="0.72"/>' +
              '<path d="M5.5 20.8 C12.5 23.2, 19.5 23.8, 28 23.8 C36.5 23.8, 43.5 23.2, 50.5 20.8 C52.4 20.1, 53.3 22.6, 51.6 25.4 C48.4 31.2, 44.8 41.2, 37.8 43.2 C34.2 44.2, 21.8 44.2, 18.2 43.2 C11.2 41.2, 7.6 31.2, 4.4 25.4 C2.7 22.6, 3.6 20.1, 5.5 20.8 Z" fill="url(#xiaojin-body-grad)" stroke="#92400E" stroke-width="1.05" stroke-linejoin="round"/>' +
              '<path d="M6.4 21.5 C13.2 23.7, 20 24.3, 28 24.3 C36 24.3, 42.8 23.7, 49.6 21.5" stroke="url(#xiaojin-rim-grad)" stroke-width="1.6" stroke-linecap="round"/>' +
              '<path d="M18.8 40.8 C24.5 42, 31.5 42, 37.2 40.8" stroke="#FDE68A" stroke-width="1.1" stroke-linecap="round" opacity="0.6"/>' +
              '<path class="ai-pet-sparkle" d="M46.5 8.5 L47.6 11.4 L50.5 12.5 L47.6 13.6 L46.5 16.5 L45.4 13.6 L42.5 12.5 L45.4 11.4 Z" fill="#FDE047" stroke="#D97706" stroke-width="0.4"/>' +
              '<circle class="ai-pet-sparkle-dot" cx="10.8" cy="13.8" r="1.4" fill="#FDE047" opacity="0.85"/>' +
              '<rect x="15.5" y="25.8" width="25" height="13.4" rx="6.7" fill="url(#xiaojin-visor-grad)" stroke="#FCD34D" stroke-width="1.15"/>' +
              '<g class="ai-pet-eyes-idle">' +
                '<ellipse class="ai-pet-eye" cx="22.8" cy="31.5" rx="2.1" ry="2.5" fill="#FDE68A"/>' +
                '<ellipse class="ai-pet-eye" cx="33.2" cy="31.5" rx="2.1" ry="2.5" fill="#FDE68A"/>' +
                '<circle cx="23.5" cy="30.6" r="0.75" fill="#FFFFFF"/>' +
                '<circle cx="33.9" cy="30.6" r="0.75" fill="#FFFFFF"/>' +
                '<path d="M25.5 35.4 C26.6 36.4, 29.4 36.4, 30.5 35.4" stroke="#FCD34D" stroke-width="1.35" stroke-linecap="round"/>' +
              "</g>" +
              '<g class="ai-pet-eyes-listen">' +
                '<rect class="ai-pet-bar ai-pet-b1" x="21.2" y="29" width="2.4" height="6.8" rx="1.2" fill="#FEF08A"/>' +
                '<rect class="ai-pet-bar ai-pet-b2" x="26.8" y="27.2" width="2.4" height="10.4" rx="1.2" fill="#FACC15"/>' +
                '<rect class="ai-pet-bar ai-pet-b3" x="32.4" y="29" width="2.4" height="6.8" rx="1.2" fill="#FEF08A"/>' +
              "</g>" +
              '<g class="ai-pet-eyes-sleep">' +
                '<path d="M20.4 32.2 Q22.8 34.2 25.2 32.2" stroke="#FBBF24" stroke-width="1.5" stroke-linecap="round"/>' +
                '<path d="M30.8 32.2 Q33.2 34.2 35.6 32.2" stroke="#FBBF24" stroke-width="1.5" stroke-linecap="round"/>' +
                '<path d="M26.2 35.6 Q28 36.6 29.8 35.6" stroke="#F59E0B" stroke-width="1.2" stroke-linecap="round"/>' +
              "</g>" +
            "</svg>" +
          "</button>" +
          '<button type="button" class="ai-wake-pet-off" id="ai-wake-pet-off" title="关闭旺财语音唤醒" aria-label="关闭旺财语音唤醒">×</button>' +
        "</div>";
      petHost.appendChild(pet);
    }
  }

  function loadPetPos() {
    try {
      var raw = root.localStorage && root.localStorage.getItem(PET_POS_LS_KEY);
      if (!raw) return null;
      var p = JSON.parse(raw);
      if (p && typeof p.left === "number" && isFinite(p.left) && typeof p.bottom === "number" && isFinite(p.bottom)) {
        return { left: Math.round(p.left), bottom: Math.round(p.bottom) };
      }
    } catch (_e) {}
    return null;
  }

  function applyPetPos(petEl) {
    if (!petEl || !petEl.style) return;
    if (!petPos) petPos = loadPetPos();
    if (!petPos) {
      petEl.style.left = "";
      petEl.style.bottom = "";
      petEl.style.right = "";
      petEl.style.top = "";
      if (petEl.classList) petEl.classList.remove("is-left");
      return;
    }
    var vw = Number(root.innerWidth) || 0;
    var vh = Number(root.innerHeight) || 0;
    var margin = 10;
    var size = 56;
    var left = vw > 0 ? Math.min(Math.max(margin, petPos.left), Math.max(margin, vw - size - margin)) : petPos.left;
    var bottom = vh > 0 ? Math.min(Math.max(margin, petPos.bottom), Math.max(margin, vh - size - margin)) : petPos.bottom;
    petPos = { left: Math.round(left), bottom: Math.round(bottom) };
    petEl.style.left = petPos.left + "px";
    petEl.style.bottom = petPos.bottom + "px";
    petEl.style.right = "auto";
    petEl.style.top = "auto";
    if (petEl.classList && vw > 0) petEl.classList.toggle("is-left", petPos.left < vw * 0.42);
  }

  function clearProbeState() {
    activeProbeId = "";
    lastProbePrompt = "";
    lastMissingKey = "";
    probeSilenceRetries = 0;
    probeStallCount = 0;
    cloudFollowupActive = false;
    if (petBubbleKind === "probe") {
      petBubbleKind = "";
      petBubbleText = "";
    }
    if (root.DeskAI && typeof root.DeskAI.clearVoiceProbe === "function") {
      try { root.DeskAI.clearVoiceProbe(); } catch (_e) {}
    }
  }

  function showPetBubble(text, ms, isErr) {
    if (petBubbleTimer) { clearTimeout(petBubbleTimer); petBubbleTimer = null; }
    var clean = String(text || "").replace(/\s+/g, " ").trim();
    if (clean.length > 72) clean = clean.slice(0, 72) + "…";
    petBubbleText = clean;
    petBubbleKind = isErr === "probe" ? "probe" : (isErr ? "err" : "");
    petBubbleIsErr = petBubbleKind === "err";
    renderPetUi();
    if (clean && ms && ms > 0) {
      petBubbleTimer = setTimeout(function () {
        petBubbleTimer = null;
        petBubbleText = "";
        petBubbleIsErr = false;
        petBubbleKind = "";
        renderPetUi();
      }, ms);
    }
  }

  function renderPetUi(barMsg) {
    var pet = $("ai-wake-pet");
    if (!pet) return;
    var dormant = petDormantReady && state === "off";
    var visible = petMode && (state !== "off" || dormant);
    pet.hidden = !visible;
    if (!visible) return;
    applyPetPos(pet);
    if (pet.classList) {
      pet.classList.remove("is-standby", "is-listening", "is-followup", "is-paused", "is-dormant");
      if (dormant) pet.classList.add("is-dormant");
      else if (state === "paused") pet.classList.add("is-paused");
      else if (state === "awake" || state === "listening" || state === "transcribing" || state === "dispatching") pet.classList.add("is-listening");
      else if (state === "followup" || state === "live_handoff") pet.classList.add("is-followup");
      else pet.classList.add("is-standby");
    }
    var orbEl = $("ai-wake-pet-orb");
    if (orbEl && orbEl.setAttribute) {
      orbEl.setAttribute("title", dormant ? "旺财语音助手（点击开启语音待命，按住拖动位置）" : "旺财语音助手（点击展开副驾，按住拖动位置）");
    }
    var bub = $("ai-wake-pet-bub");
    var txtEl = $("ai-wake-pet-txt");
    var cdEl = $("ai-wake-pet-cd");
    var liveTxt = barMsg || "";
    var isErr = false;
    var isProbe = false;
    var showCd = false;
    if (!liveTxt) {
      if (dormant) {
        if (petBubbleText) { liveTxt = petBubbleText; isErr = petBubbleIsErr; isProbe = petBubbleKind === "probe"; }
      } else if (state === "awake") liveTxt = "我在，请说…";
      else if (state === "listening") liveTxt = activeProbeId ? "正在听您补充…" : (listeningFromFollowup ? "请继续说…" : "正在聆听…");
      else if (state === "transcribing") liveTxt = "识别中…";
      else if (state === "dispatching") { liveTxt = activeProbeId && petBubbleText ? petBubbleText : "处理中…"; isProbe = !!activeProbeId; }
      else if (state === "followup") { liveTxt = activeProbeId ? (lastProbePrompt || petBubbleText || "请补充参数…") : (petBubbleText || "可继续追问"); isProbe = !!activeProbeId; showCd = true; }
      else if (state === "paused") liveTxt = "已暂停监听";
      else if (petBubbleText) { liveTxt = petBubbleText; isErr = petBubbleIsErr; isProbe = petBubbleKind === "probe"; }
    } else if (activeProbeId && petBubbleKind === "probe") {
      isProbe = true;
    }
    if (bub) {
      bub.hidden = !liveTxt;
      if (bub.classList) {
        bub.classList.toggle("is-err", isErr);
        bub.classList.toggle("is-probe", !isErr && isProbe);
      }
    }
    if (txtEl && liveTxt) txtEl.textContent = liveTxt;
    if (cdEl) {
      cdEl.hidden = !showCd;
      if (showCd) cdEl.textContent = Math.max(0, followupSecLeft) + "s";
    }
  }

  function enterDormantPetIfEligible(msg) {
    if (userStoppedManually || state !== "off") return false;
    if (!isLoopbackOrigin() || !loopbackOk || !kwsStatus.ready || config.auto_start === false) return false;
    var mask = $("ai-mask");
    if (mask && !mask.hidden) return false;
    ensureMountedDom();
    petDormantReady = true;
    petMode = true;
    if (msg) showPetBubble(msg, 3200, false);
    else renderPetUi();
    return true;
  }

  function enterPetMode(welcomeMsg, ms) {
    if (state === "off") return false;
    ensureMountedDom();
    closePopover();
    petDormantReady = false;
    petMode = true;
    if (root.DeskAI && typeof root.DeskAI.setPetCollapsed === "function") {
      root.DeskAI.setPetCollapsed(true, false);
    }
    if (welcomeMsg) showPetBubble(welcomeMsg, ms != null ? ms : 2800, false);
    else renderPetUi();
    return true;
  }

  function exitPetMode(openPanel) {
    petMode = false;
    petDormantReady = false;
    if (petBubbleTimer) { clearTimeout(petBubbleTimer); petBubbleTimer = null; }
    petBubbleText = "";
    petBubbleIsErr = false;
    petBubbleKind = "";
    renderPetUi();
    if (openPanel && root.DeskAI && typeof root.DeskAI.setPetCollapsed === "function") {
      root.DeskAI.setPetCollapsed(false, false);
    }
  }

  function onPanelOpened() {
    petAutoMinimizeNext = false;
    if (petMode) exitPetMode(false);
  }

  function clearBarNotice() {
    stickyBarMsg = "";
    stickyBarKind = "";
  }

  function renderUi(barMsg, barKind) {
    var pill = $("ai-wake-pill");
    var lbl = $("ai-wake-label");
    var bar = $("ai-wake-bar");
    var barTxt = $("ai-wake-bar-text");
    var barCd = $("ai-wake-bar-cd");
    var barAct = $("ai-wake-bar-act");
    var shell = $("ai-composer-shell");
    var wave = $("ai-wake-wave");

    var remoteBlocked = !isLoopbackOrigin() || !loopbackOk;
    if (pill) {
      pill.classList.remove("is-standby", "is-listening", "is-followup", "is-paused", "is-error");
      if (remoteBlocked || (state === "off" && kwsStatus.ok && !kwsStatus.ready)) {
        pill.classList.add("is-error");
      } else if (state === "standby" || state === "starting") {
        pill.classList.add("is-standby");
      } else if (state === "awake" || state === "listening" || state === "transcribing" || state === "dispatching") {
        pill.classList.add("is-listening");
      } else if (state === "followup" || state === "live_handoff") {
        pill.classList.add("is-followup");
      } else if (state === "paused") {
        pill.classList.add("is-paused");
      }
    }
    if (lbl) {
      if (remoteBlocked) lbl.textContent = "仅本机";
      else if (state === "paused") lbl.textContent = "已避让";
      else if (state === "followup") lbl.textContent = (activeProbeId ? "待补充 " : "追问 ") + Math.max(0, followupSecLeft) + "s";
      else if (state === "live_handoff") lbl.textContent = "实时通话";
      else if (state === "off") lbl.textContent = "唤醒";
      else lbl.textContent = config.keyword || "唤醒";
    }
    var tbtn = $("ai-wake-toggle");
    if (tbtn) {
      if (remoteBlocked) tbtn.title = "仅限本机浏览器访问时启用语音唤醒";
      else if (state === "paused") tbtn.title = "弹窗、播报、通话或后台时自动暂停唤醒（点击关闭唤醒）";
      else if (state === "followup") tbtn.title = "免唤醒连续追问中（点击关闭唤醒，点 × 退回待命）";
      else if (state === "off") tbtn.title = "点击开启本机常驻语音唤醒";
      else tbtn.title = "语音唤醒待命中，点击关闭";
    }
    var fuExit = $("ai-wake-followup-exit");
    if (fuExit) fuExit.hidden = (state !== "followup");
    var qInp = $("ai-q");
    if (qInp) {
      if (state === "followup") {
        var ph = (activeProbeId && lastProbePrompt)
          ? String(lastProbePrompt).slice(0, 28)
          : "直接开口追问，或输入指令";
        qInp.placeholder = ph;
        if (qInp.setAttribute) qInp.setAttribute("data-wake-ph", "1");
      } else if (qInp.getAttribute && qInp.getAttribute("data-wake-ph") === "1") {
        qInp.placeholder = "输入指令";
        if (qInp.removeAttribute) qInp.removeAttribute("data-wake-ph");
      }
    }

    if (typeof barMsg === "string" && barMsg) {
      stickyBarMsg = String(barMsg);
      stickyBarKind = barKind || (state === "off" ? "err" : "");
    }
    var effMsg = barMsg || (state === "off" ? stickyBarMsg : "");
    var effKind = barKind || (state === "off" ? stickyBarKind : "");

    var showBar = Boolean(effMsg);
    if (bar) {
      bar.classList.remove("is-paused", "is-error");
      var txt = effMsg || "";
      var actLabel = state === "off" ? "关闭" : "结束";
      if (showBar) {
        if (effKind === "err") bar.classList.add("is-error");
        else if (effKind === "warn") bar.classList.add("is-paused");
      }
      bar.hidden = !showBar;
      if (barTxt && txt) barTxt.textContent = txt;
      if (barCd) barCd.hidden = true;
      if (barAct) barAct.textContent = actLabel;
    }
    if (shell && shell.classList) shell.classList.toggle("has-wake-notice", showBar);

    var isRecUi = !showBar && (state === "awake" || state === "listening" || state === "transcribing" || state === "dispatching");
    if (shell && shell.classList) shell.classList.toggle("is-wake-recording", isRecUi);
    if (wave) wave.hidden = !isRecUi;
    var wStatus = $("ai-wake-wave-status");
    if (wStatus && isRecUi) {
      if (state === "awake") wStatus.textContent = "已唤醒";
      else if (state === "listening") wStatus.textContent = activeProbeId ? "补充参数" : "聆听中";
      else if (state === "transcribing") wStatus.textContent = "转写中...";
      else if (state === "dispatching") wStatus.textContent = "执行中...";
    }
    var wSendBtn = $("ai-wake-wave-send");
    if (wSendBtn) wSendBtn.hidden = (state !== "listening");

    var pop = $("ai-wake-pop");
    if (pop) {
      pop.hidden = !popoverOpen;
      if (popoverOpen && shell && typeof shell.getBoundingClientRect === "function") {
        try {
          var rect = shell.getBoundingClientRect();
          if (pop.classList) pop.classList.toggle("is-below", rect && rect.top > 0 && rect.top < 320);
        } catch (_e) {}
      }
    }

    var stPill = $("ai-wake-stpill");
    var stTxt = $("ai-wake-status-txt");
    var footMsg = $("ai-wake-foot-msg");
    var copyBtn = $("ai-wake-copy-cmd");
    if (remoteBlocked) {
      if (stPill) { stPill.classList.remove("is-ready"); stPill.classList.add("is-down"); }
      if (stTxt) stTxt.textContent = "仅本机";
      if (footMsg) footMsg.textContent = loopbackReason || "仅限本机浏览器访问时启用";
      if (copyBtn) copyBtn.hidden = true;
    } else if (kwsStatus.ready) {
      var isActListening = (state === "awake" || state === "listening" || state === "followup");
      var isReadyStandby = (state === "standby" && wsReadyReceived && !wsConfigAligning && (!audioCtx || audioCtx.state === "running"));
      var isGreen = (isReadyStandby || isActListening || state === "live_handoff");
      if (stPill) {
        stPill.classList.toggle("is-ready", isGreen);
        stPill.classList.remove("is-down");
      }
      if (stTxt) {
        if (state === "off") stTxt.textContent = "未开启";
        else if (state === "paused") stTxt.textContent = "已暂停";
        else if (state === "live_handoff") stTxt.textContent = "通话中";
        else if (state === "transcribing") stTxt.textContent = "转写中";
        else if (state === "dispatching") stTxt.textContent = "处理中";
        else if (isActListening) stTxt.textContent = "聆听中";
        else if (state === "starting" || wsConfigAligning || !wsReadyReceived) stTxt.textContent = "启动中";
        else if (audioCtx && audioCtx.state === "suspended") stTxt.textContent = "待激活";
        else stTxt.textContent = "待命中";
      }
      if (footMsg) footMsg.textContent = "本机离线语音已就绪";
      if (copyBtn) copyBtn.hidden = true;
    } else {
      if (stPill) { stPill.classList.remove("is-ready"); stPill.classList.add("is-down"); }
      if (stTxt) stTxt.textContent = "未就绪";
      if (footMsg) {
        var rawErr = String(kwsStatus.error || "").toLowerCase();
        if (rawErr.indexOf("18081") >= 0 || rawErr.indexOf("连接") >= 0 || rawErr.indexOf("refused") >= 0 || rawErr.indexOf("timeout") >= 0) {
          footMsg.textContent = "本机语音服务未启动";
        } else if (rawErr.indexOf("key") >= 0 || rawErr.indexOf("密钥") >= 0 || rawErr.indexOf("/") >= 0 || rawErr.indexOf("401") >= 0 || rawErr.indexOf("403") >= 0) {
          footMsg.textContent = "本机语音凭证未就绪";
        } else if (rawErr.indexOf("model") >= 0 || rawErr.indexOf("模型") >= 0 || rawErr.indexOf("sherpa") >= 0) {
          footMsg.textContent = "离线语音模型未安装";
        } else {
          footMsg.textContent = "离线语音暂不可用";
        }
      }
      if (copyBtn) copyBtn.hidden = false;
    }

    var wordInp = $("ai-wake-word");
    var pyEl = $("ai-wake-pinyin");
    if (wordInp && document.activeElement !== wordInp && !wordInp.value) wordInp.value = config.keyword;
    if (pyEl) pyEl.textContent = config.pinyin || "";
    var replyChk = $("ai-wake-reply");
    var fuChk = $("ai-wake-followup");
    var autoChk = $("ai-wake-autostart");
    if (replyChk) replyChk.checked = !!config.reply_enabled;
    if (fuChk) fuChk.checked = !!config.followup_enabled;
    if (autoChk) autoChk.checked = config.auto_start !== false;

    var popEl = $("ai-wake-pop");
    if (popEl && popEl.querySelectorAll) {
      var modeBtns = popEl.querySelectorAll("[data-wake-mode]");
      for (var i = 0; i < modeBtns.length; i++) {
        modeBtns[i].classList.toggle("on", modeBtns[i].getAttribute("data-wake-mode") === config.mode);
      }
      var sensBtns = popEl.querySelectorAll("[data-wake-sens]");
      for (var j = 0; j < sensBtns.length; j++) {
        sensBtns[j].classList.toggle("on", sensBtns[j].getAttribute("data-wake-sens") === config.sensitivity);
      }
    }
    var minBtn = $("ai-wake-pet-min");
    if (minBtn) minBtn.hidden = (state === "off");
    renderPetUi(barMsg);
  }

  function clearTimers() {
    if (splitTimer) { clearTimeout(splitTimer); splitTimer = null; }
    if (listenTickTimer) { clearInterval(listenTickTimer); listenTickTimer = null; }
    if (followupTimer) { clearInterval(followupTimer); followupTimer = null; }
    if (followupWaitTimer) { clearTimeout(followupWaitTimer); followupWaitTimer = null; }
    if (noticeTimer) { clearTimeout(noticeTimer); noticeTimer = null; }
    if (dispatchTimer) { clearTimeout(dispatchTimer); dispatchTimer = null; }
    if (waveRaf && typeof root.cancelAnimationFrame === "function") {
      root.cancelAnimationFrame(waveRaf);
      waveRaf = 0;
    }
  }

  function playChime(kind) {
    try {
      var ctx = audioCtx;
      if (!ctx) {
        var AC = root.AudioContext || root.webkitAudioContext;
        if (!AC) return;
        ctx = new AC();
      }
      if (ctx.state === "suspended" && typeof ctx.resume === "function") ctx.resume().catch(function () {});
      var now = ctx.currentTime || 0;
      var freqs = kind === "stop" ? [523, 392] : [660, 880];
      for (var i = 0; i < freqs.length; i++) {
        var osc = ctx.createOscillator();
        var gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.setValueAtTime(freqs[i], now + i * 0.08);
        gain.gain.setValueAtTime(0.0001, now + i * 0.08);
        if (gain.gain.exponentialRampToValueAtTime) {
          gain.gain.exponentialRampToValueAtTime(0.18, now + i * 0.08 + 0.015);
          gain.gain.exponentialRampToValueAtTime(0.0001, now + i * 0.08 + 0.13);
        }
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now + i * 0.08);
        osc.stop(now + i * 0.08 + 0.14);
      }
    } catch (_e) {}
  }

  function prewarmReplyTts() {
    if (replyAudioUrl || !config.reply_enabled || !root.fetch) return;
    var curProv = (root.DeskAI && typeof root.DeskAI.getActiveProvider === "function") ? String(root.DeskAI.getActiveProvider() || "") : "";
    if (curProv === "local-fast" || curProv === "local-llm") return;
    root.fetch("/api/ai/tts", {
      method: "POST",
      credentials: "same-origin",
      headers: csrfHeaders(),
      body: JSON.stringify({ text: "我在", provider: "auto" }),
    })
      .then(function (r) {
        if (!r || !r.ok) return null;
        var ct = String((r.headers && r.headers.get && r.headers.get("content-type")) || "").toLowerCase();
        if (ct.indexOf("audio/") !== 0) return null;
        return r.blob();
      })
      .then(function (blob) {
        if (blob && root.URL && root.URL.createObjectURL) {
          replyAudioUrl = root.URL.createObjectURL(blob);
        }
      })
      .catch(function () {});
  }

  function playWakeReply(onDone) {
    if (!config.reply_enabled) {
      if (onDone) onDone();
      return;
    }
    if (replyAudioUrl && typeof root.Audio === "function") {
      try {
        if (replyAudioEl) {
          try { replyAudioEl.pause(); } catch (_e) {}
        }
        var el = new root.Audio(replyAudioUrl);
        replyAudioEl = el;
        var finished = false;
        function done() {
          if (finished) return;
          finished = true;
          captureMuteUntil = Date.now() + ECHO_GUARD_MS;
          if (onDone) onDone();
        }
        captureMuteUntil = Date.now() + 2500;
        el.onended = done;
        el.onerror = function () { playChime("wake"); done(); };
        var p = el.play();
        if (p && typeof p.catch === "function") {
          p.catch(function () { playChime("wake"); done(); });
        }
        setTimeout(done, 1600);
        return;
      } catch (_e2) {}
    }
    playChime("wake");
    captureMuteUntil = Date.now() + ECHO_GUARD_MS;
    if (onDone) onDone();
  }

  function unbindAudioUnlock() {
    if (!audioUnlockBound) return;
    audioUnlockBound = false;
    var h = audioUnlockHandler;
    audioUnlockHandler = null;
    if (typeof document !== "undefined" && document.removeEventListener && h) {
      document.removeEventListener("pointerdown", h, true);
      document.removeEventListener("keydown", h, true);
    }
  }

  function bindAudioUnlock() {
    if (audioUnlockBound || !audioCtx || audioCtx.state !== "suspended") return;
    if (typeof document === "undefined" || !document.addEventListener) return;
    audioUnlockBound = true;
    var onUnlocked = function () {
      if (!audioCtx || audioCtx.state !== "running") return;
      unbindAudioUnlock();
      renderUi();
      if (petMode && state === "standby") {
        showPetBubble("旺财待命中 · 喊「" + config.keyword + "」", 2200, false);
      }
    };
    audioUnlockHandler = function () {
      if (!audioCtx) { unbindAudioUnlock(); return; }
      if (audioCtx.state === "running") { onUnlocked(); return; }
      if (typeof audioCtx.resume === "function") {
        audioCtx.resume().then(onUnlocked).catch(function () {});
      }
    };
    try { audioCtx.onstatechange = onUnlocked; } catch (_e) {}
    document.addEventListener("pointerdown", audioUnlockHandler, true);
    document.addEventListener("keydown", audioUnlockHandler, true);
  }

  function closeWakeWsOnly() {
    if (ws) {
      try { ws.onopen = ws.onmessage = ws.onerror = ws.onclose = null; ws.close(); } catch (_e) {}
      ws = null;
    }
  }

  function isCaptureGenAlive(gen) {
    return gen === sessionGen || (livePreCapturing && state === "live_handoff" && gen === livePreCaptureGen);
  }

  function releaseAudioOnly() {
    unbindAudioUnlock();
    livePreCapturing = false;
    livePreCaptureGen = -1;
    if (captureNode) {
      try { if (captureNode.port) captureNode.port.postMessage({ type: "stop" }); captureNode.disconnect(); } catch (_e2) {}
      captureNode = null;
    }
    if (scriptNode) {
      try { scriptNode.onaudioprocess = null; scriptNode.disconnect(); } catch (_e3) {}
      scriptNode = null;
    }
    if (zeroGain) {
      try { zeroGain.disconnect(); } catch (_e4) {}
      zeroGain = null;
    }
    if (micSource) {
      try { micSource.disconnect(); } catch (_e5) {}
      micSource = null;
    }
    if (micStream) {
      try {
        var tracks = micStream.getTracks ? micStream.getTracks() : [];
        for (var i = 0; i < tracks.length; i++) tracks[i].stop();
      } catch (_e6) {}
      micStream = null;
    }
    if (audioCtx) {
      try { audioCtx.close(); } catch (_e7) {}
      audioCtx = null;
    }
    downsampler = null;
  }

  function clearLivePreBuffer(releaseAudio) {
    if (livePreSafetyTimer) {
      clearTimeout(livePreSafetyTimer);
      livePreSafetyTimer = null;
    }
    livePreBufferActive = false;
    livePreCapturing = false;
    livePreCaptureGen = -1;
    livePreFrames = [];
    livePreVoicedCount = 0;
    if (releaseAudio) releaseAudioAndWs();
  }

  function discardLivePreBuffer() {
    clearLivePreBuffer(state === "live_handoff");
  }

  function consumeLivePreBuffer() {
    if (!livePreBufferActive) {
      if (state === "live_handoff") releaseAudioAndWs();
      return [];
    }
    var out = [];
    var firstIdx = -1;
    for (var i = 0; i < livePreFrames.length; i++) {
      if (livePreFrames[i] && livePreFrames[i].rms >= VAD_SPEECH_RMS) {
        firstIdx = i;
        break;
      }
    }
    if (livePreVoicedCount >= 1 && firstIdx >= 0) {
      var startIdx = Math.max(0, firstIdx - 2);
      for (var j = startIdx; j < livePreFrames.length; j++) {
        var fr = livePreFrames[j];
        if (fr && fr.int16 && fr.int16.length > 0) {
          out.push(fr.int16.slice().buffer);
        }
      }
    }
    clearLivePreBuffer(true);
    return out;
  }

  function releaseAudioAndWs() {
    closeWakeWsOnly();
    releaseAudioOnly();
  }

  function abortInFlight() {
    if (transcribeAbort) {
      try { transcribeAbort.abort(); } catch (_e) {}
      transcribeAbort = null;
    }
    if (dispatchAbort) {
      try { dispatchAbort.abort(); } catch (_e2) {}
      dispatchAbort = null;
    }
  }

  function sendKwsReset() {
    wsEpoch += 1;
    kwsSamplesSent = 0;
    ringFrames = [];
    if (ws && ws.readyState === 1) {
      try { ws.send(JSON.stringify({ type: "reset", epoch: wsEpoch })); } catch (_e) {}
    }
  }

  function mapKwsEndSampleToLocal(kwsEnd) {
    var target = Number(kwsEnd);
    if (!isFinite(target) || target <= 0) return localSamplesTotal;
    var lastMappedLocal = null;
    for (var i = 0; i < ringFrames.length; i++) {
      var f = ringFrames[i];
      if (f.kwsStart == null || f.kwsEnd == null) continue;
      lastMappedLocal = f.localEnd;
      if (target <= f.kwsStart) return f.localStart;
      if (target <= f.kwsEnd) return f.localStart + (target - f.kwsStart);
    }
    return lastMappedLocal !== null ? lastMappedLocal : localSamplesTotal;
  }

  function collectPostWakeFrames(boundaryLocal) {
    var post = [];
    var peak = 0;
    for (var i = 0; i < ringFrames.length; i++) {
      var f = ringFrames[i];
      if (f.localEnd <= boundaryLocal) continue;
      if (f.localStart < boundaryLocal) {
        var cut = boundaryLocal - f.localStart;
        var sub = f.int16.subarray(cut);
        if (!sub.length) continue;
        var sumSq = 0;
        for (var k = 0; k < sub.length; k++) { var v = sub[k] / 32768; sumSq += v * v; }
        var subRms = Math.sqrt(sumSq / sub.length);
        post.push({ localStart: boundaryLocal, localEnd: f.localEnd, kwsStart: null, kwsEnd: null, int16: new Int16Array(sub), rms: subRms });
        if (subRms > peak) peak = subRms;
      } else {
        post.push(f);
        if (f.rms > peak) peak = f.rms;
      }
    }
    return { frames: post, peak: peak };
  }

  function drawListenWave() {
    var canvas = $("ai-wake-wave-canvas");
    if (!canvas || state !== "listening") return;
    var ctx = canvas.getContext && canvas.getContext("2d");
    if (!ctx) return;
    var w = (canvas.width = canvas.clientWidth || 200);
    var h = (canvas.height = 24);
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = "#00B8B8";
    var maxBars = Math.max(12, Math.floor(w / 5));
    var slice = waveLevels.slice(-maxBars);
    for (var i = 0; i < slice.length; i++) {
      var bh = Math.max(3, Math.round(Math.min(1, slice[i] * 5) * (h - 4)));
      var y = Math.round((h - bh) / 2);
      ctx.fillRect(i * 5, y, 2.5, bh);
    }
    var tEl = $("ai-wake-wave-time");
    if (tEl && captureStartAt) {
      var sec = Math.max(0, Math.floor((Date.now() - captureStartAt) / 1000));
      tEl.textContent = "0:" + (sec < 10 ? "0" : "") + sec;
    }
    if (typeof root.requestAnimationFrame === "function") {
      waveRaf = root.requestAnimationFrame(drawListenWave);
    }
  }

  function resumeStandby() {
    turnGen += 1;
    ownTurnSpeaking = false;
    clearProbeState();
    clearTimers();
    abortInFlight();
    captureFrames = [];
    if (state === "off") return;
    if (isAvoidanceActive()) {
      state = "paused";
      renderUi();
      return;
    }
    state = "standby";
    sendKwsReset();
    renderUi();
  }

  function handleProbeSilenceOrEmpty(myTurnGen) {
    if (myTurnGen !== turnGen || state === "off") return;
    if (isExternalAvoidanceActive() || isOrderModalOpen()) {
      ownTurnSpeaking = false;
      clearProbeState();
      syncAvoidance();
      return;
    }
    if (activeProbeId && probeSilenceRetries < 1) {
      probeSilenceRetries += 1;
      clearTimers();
      var retryTxt = "还在听，" + (lastProbePrompt || "请补充参数");
      state = "dispatching";
      ownTurnSpeaking = true;
      if (petMode) showPetBubble(retryTxt, 0, "probe");
      renderUi(retryTxt);
      function afterSpeak() {
        if (myTurnGen !== turnGen || state === "off" || isExternalAvoidanceActive() || isOrderModalOpen()) {
          ownTurnSpeaking = false;
          syncAvoidance();
          return;
        }
        if (isTtsBusy()) {
          followupWaitTimer = setTimeout(afterSpeak, 80);
          return;
        }
        followupWaitTimer = null;
        ownTurnSpeaking = false;
        enterFollowup(myTurnGen, true);
      }
      if (config.reply_enabled && root.DeskAITts && typeof root.DeskAITts.speak === "function") {
        root.DeskAITts.speak(retryTxt, {
          auto: true,
          bypassAiAuto: true,
          provider: "local-fast",
          headers: csrfHeaders,
          refreshCsrf: refreshCsrf,
          onDone: afterSpeak,
        });
      } else {
        playChime("wake");
        captureMuteUntil = Date.now() + ECHO_GUARD_MS;
        afterSpeak();
      }
      return;
    }
    var wasPet = !!petMode;
    resumeStandby();
    if (wasPet) showPetBubble("未收到补充，已返回待命", 2600, false);
  }

  function enterFollowup(myTurnGen, forceForProbe) {
    var forProbe = !!(forceForProbe || activeProbeId);
    if (myTurnGen !== turnGen || state === "off" || isAvoidanceActive() || (!forProbe && !config.followup_enabled)) {
      resumeStandby();
      return;
    }
    clearTimers();
    state = "followup";
    followupSecLeft = Math.max(forProbe ? 8 : 3, Number(config.followup_sec) || 8);
    if (forProbe && petMode && lastProbePrompt) showPetBubble(lastProbePrompt, 0, "probe");
    renderUi();
    followupTimer = setInterval(function () {
      if (myTurnGen !== turnGen || state !== "followup") {
        clearTimers();
        return;
      }
      if (isAvoidanceActive()) {
        syncAvoidance();
        return;
      }
      followupSecLeft -= 1;
      if (followupSecLeft <= 0) {
        if (activeProbeId) handleProbeSilenceOrEmpty(myTurnGen);
        else resumeStandby();
      } else {
        renderUi();
      }
    }, 1000);
  }

  function beginListening(myTurnGen, preFrames, fromFollowup) {
    if (myTurnGen !== turnGen || isAvoidanceActive()) {
      syncAvoidance();
      return;
    }
    clearTimers();
    state = "listening";
    listeningFromFollowup = !!fromFollowup;
    captureFrames = Array.isArray(preFrames) ? preFrames.slice() : [];
    captureStartAt = Date.now();
    captureSpeechSeen = captureFrames.length > 0;
    captureLastSpeechAt = Date.now();
    waveLevels = [];
    renderUi();
    if (typeof root.requestAnimationFrame === "function") waveRaf = root.requestAnimationFrame(drawListenWave);

    listenTickTimer = setInterval(function () {
      if (myTurnGen !== turnGen || state !== "listening") return;
      if (isAvoidanceActive()) { syncAvoidance(); return; }
      var now = Date.now();
      if (now < captureMuteUntil) {
        captureStartAt = now;
        captureLastSpeechAt = now;
        return;
      }
      if (!captureSpeechSeen && (now - captureStartAt) >= NO_SPEECH_TIMEOUT_MS) {
        if (activeProbeId) handleProbeSilenceOrEmpty(myTurnGen);
        else resumeStandby();
        return;
      }
      if (captureSpeechSeen && (now - captureLastSpeechAt) >= SILENCE_STOP_MS) {
        transcribeAndDispatch(myTurnGen);
        return;
      }
      if ((now - captureStartAt) >= MAX_LISTEN_MS) {
        transcribeAndDispatch(myTurnGen);
      }
    }, 120);
  }

  function transcribeAndDispatch(myTurnGen) {
    if (myTurnGen !== turnGen || isAvoidanceActive()) { syncAvoidance(); return; }
    clearTimers();
    var framesCopy = captureFrames.slice();
    captureFrames = [];
    if (!framesCopy.length) {
      resumeStandby();
      return;
    }
    state = "transcribing";
    renderUi();
    var wavBlob = buildWavBlob(framesCopy.map(function (f) { return f.int16; }));
    var fd = new FormData();
    fd.append("file", wavBlob, "wake.wav");
    var snapCtx = frozenCtx || (root.DeskAI && root.DeskAI.currentContext ? root.DeskAI.currentContext() : { page: "positions", symbol: "" });
    var wasFollowup = listeningFromFollowup;

    function doUpload(retried) {
      if (myTurnGen !== turnGen || isAvoidanceActive()) return Promise.resolve();
      transcribeAbort = typeof root.AbortController === "function" ? new root.AbortController() : null;
      var hdrs = {};
      var tok = csrfToken();
      if (tok) hdrs["X-CSRF-Token"] = tok;
      return root.fetch("/api/voice-order/local-transcribe", {
        method: "POST",
        credentials: "same-origin",
        headers: hdrs,
        body: fd,
        signal: transcribeAbort ? transcribeAbort.signal : undefined,
      })
        .then(function (r) {
          if (myTurnGen !== turnGen || isAvoidanceActive()) return null;
          if (r && r.status === 403 && !retried) {
            return refreshCsrf().then(function (nt) { return nt ? doUpload(true) : null; });
          }
          return r.json().catch(function () { return { ok: false, text: "" }; });
        })
        .then(function (res) {
          transcribeAbort = null;
          if (!res || myTurnGen !== turnGen || isAvoidanceActive()) return;
          var curCtx = root.DeskAI && root.DeskAI.currentContext ? root.DeskAI.currentContext() : null;
          if (snapCtx && snapCtx.symbol && curCtx && curCtx.symbol && curCtx.symbol !== snapCtx.symbol) {
            renderUi("页面标的已切换，已取消旧语音指令");
            noticeTimer = setTimeout(function () { noticeTimer = null; if (myTurnGen === turnGen) resumeStandby(); }, 1200);
            return;
          }
          var rawText = String(res.text || "").trim();
          if (!res.ok || !rawText) {
            if (activeProbeId) handleProbeSilenceOrEmpty(myTurnGen);
            else resumeStandby();
            return;
          }
          var cleanText = stripLeadingWakePhrase(rawText, config.keyword);
          if (!cleanText) {
            if (activeProbeId) {
              handleProbeSilenceOrEmpty(myTurnGen);
            } else {
              state = "awake";
              renderUi();
              playWakeReply(function () {
                if (myTurnGen === turnGen && !isAvoidanceActive()) beginListening(myTurnGen, [], wasFollowup);
              });
            }
            return;
          }
          if (isStopPhrase(cleanText)) {
            playChime("stop");
            var hadProbe = !!activeProbeId;
            resumeStandby();
            if (hadProbe && petMode) showPetBubble("已取消本次指令", 2400, false);
            return;
          }
          if (isOpenLivePhrase(cleanText)) {
            if (wasFollowup) {
              renderUi("开启实时对话请重新喊「" + config.keyword + "」");
              noticeTimer = setTimeout(function () { noticeTimer = null; if (myTurnGen === turnGen) resumeStandby(); }, 2000);
              return;
            }
            handoffToGeminiLive();
            return;
          }
          var isProbing = !!activeProbeId;
          var isCloudFu = !isProbing && !!cloudFollowupActive && !!wasFollowup;
          if (wasFollowup && !isProbing && !isCloudFu && isTradeUtteranceBlockedInFollowup(cleanText)) {
            renderUi("涉及下单或改撤，请重新喊「" + config.keyword + "」确认");
            noticeTimer = setTimeout(function () { noticeTimer = null; if (myTurnGen === turnGen) resumeStandby(); }, 2000);
            return;
          }
          if (!root.DeskAI || typeof root.DeskAI.sendVoiceCommand !== "function") {
            resumeStandby();
            return;
          }
          state = "dispatching";
          ownTurnSpeaking = true;
          dispatchAbort = typeof root.AbortController === "function" ? new root.AbortController() : null;
          renderUi();
          dispatchTimer = setTimeout(function () {
            if (myTurnGen === turnGen && state === "dispatching") resumeStandby();
          }, 15000);
          var curProv = (root.DeskAI && typeof root.DeskAI.getActiveProvider === "function") ? String(root.DeskAI.getActiveProvider() || "") : "";
          var baseAllowEsc = curProv ? (curProv !== "local-fast" && curProv !== "local-llm") : !!config.allow_cloud_escalate;
          var allowEsc = isProbing ? false : (isCloudFu ? true : (!wasFollowup && baseAllowEsc));
          root.DeskAI.sendVoiceCommand(cleanText, snapCtx, {
            allowCloudEscalate: allowEsc,
            requireBackendEscalate: true,
            readOnly: !!(wasFollowup && !isProbing && !isCloudFu),
            interactiveProbe: true,
            probeId: activeProbeId,
            cloudFollowup: isCloudFu,
            forceSpeakClarify: !!config.reply_enabled,
            quietLocal: !!petMode,
            skipClearInput: true,
            signal: dispatchAbort ? dispatchAbort.signal : undefined,
            isStale: function () { return myTurnGen !== turnGen || state === "off" || state === "paused"; },
            onTurnDone: function (outcome) {
              if (dispatchTimer) { clearTimeout(dispatchTimer); dispatchTimer = null; }
              dispatchAbort = null;
              if (myTurnGen !== turnGen || isExternalAvoidanceActive() || isOrderModalOpen()) {
                ownTurnSpeaking = false;
                if (isOrderModalOpen()) clearProbeState();
                syncAvoidance();
                return;
              }
              if (outcome && outcome.ok && outcome.needClarify && outcome.probeId) {
                var missKey = Array.isArray(outcome.missingSlots) ? outcome.missingSlots.join(",") : "";
                if (activeProbeId && missKey && missKey === lastMissingKey) {
                  probeStallCount += 1;
                  if (probeStallCount > 2) {
                    var wasPetStall = !!petMode;
                    resumeStandby();
                    if (wasPetStall) showPetBubble("多次未识别到有效参数，已返回待命", 3200, true);
                    return;
                  }
                } else {
                  probeSilenceRetries = 0;
                  probeStallCount = 0;
                  lastMissingKey = missKey;
                }
                activeProbeId = String(outcome.probeId);
                lastProbePrompt = String(outcome.reply || "请补充参数");
                cloudFollowupActive = false;
                if (petMode) showPetBubble(lastProbePrompt, 0, "probe");
                (function waitTtsThenProbe() {
                  if (myTurnGen !== turnGen || isExternalAvoidanceActive() || isOrderModalOpen()) {
                    ownTurnSpeaking = false;
                    syncAvoidance();
                    return;
                  }
                  if (isTtsBusy()) {
                    followupWaitTimer = setTimeout(waitTtsThenProbe, 80);
                    return;
                  }
                  followupWaitTimer = null;
                  ownTurnSpeaking = false;
                  enterFollowup(myTurnGen, true);
                })();
                return;
              }
              if (outcome && outcome.cancelled) {
                var cancelMsg = outcome.reply || "已取消本次指令";
                var wasPetCancel = !!petMode;
                resumeStandby();
                if (wasPetCancel) showPetBubble(cancelMsg, 2400, false);
                return;
              }
              if (outcome && outcome.ok && !outcome.hasModal) {
                activeProbeId = "";
                lastProbePrompt = "";
                lastMissingKey = "";
                probeSilenceRetries = 0;
                probeStallCount = 0;
                cloudFollowupActive = !!outcome.escalatedCloud;
                if (petMode && outcome.reply) showPetBubble(outcome.reply, 3800, false);
                if (config.followup_enabled) {
                  (function waitTtsThenFollowup() {
                    if (myTurnGen !== turnGen || isExternalAvoidanceActive() || isOrderModalOpen()) {
                      ownTurnSpeaking = false;
                      syncAvoidance();
                      return;
                    }
                    if (isTtsBusy()) {
                      followupWaitTimer = setTimeout(waitTtsThenFollowup, 80);
                      return;
                    }
                    followupWaitTimer = null;
                    ownTurnSpeaking = false;
                    enterFollowup(myTurnGen, false);
                  })();
                } else {
                  ownTurnSpeaking = false;
                  resumeStandby();
                }
                return;
              }
              var errTxt = (outcome && !outcome.ok && outcome.error) ? outcome.error : "";
              var wasPetErr = !!petMode;
              ownTurnSpeaking = false;
              resumeStandby();
              if (wasPetErr && errTxt) showPetBubble(errTxt, 4800, true);
            },
          });
        })
        .catch(function () {
          transcribeAbort = null;
          if (myTurnGen === turnGen && state === "transcribing") resumeStandby();
        });
    }
    return doUpload(false);
  }

  function handoffToGeminiLive(opts) {
    if (!root.DeskAI || typeof root.DeskAI.startGeminiLive !== "function") return false;
    if (typeof root.DeskAI.isLiveOn === "function" && root.DeskAI.isLiveOn()) return true;
    var o = opts || {};
    var keepCapture = !!(o.fromWakeHit && (micStream || captureNode || scriptNode));
    var prevCaptureGen = sessionGen;
    clearProbeState();
    restorePetAfterLive = state === "off" ? true : !!petMode;
    sessionGen += 1;
    turnGen += 1;
    ownTurnSpeaking = false;
    clearTimers();
    if (liveResumeTimer) { clearTimeout(liveResumeTimer); liveResumeTimer = null; }
    abortInFlight();
    if (keepCapture) {
      clearLivePreBuffer(false);
      closeWakeWsOnly();
      if (o.skipWakeChime) {
        captureMuteUntil = 0;
        var seed = Array.isArray(o.preFrames) ? o.preFrames : [];
        for (var i = 0; i < seed.length; i++) {
          var sf = seed[i];
          if (!sf || !sf.int16) continue;
          livePreFrames.push({ int16: sf.int16, rms: Number(sf.rms) || 0 });
          if ((Number(sf.rms) || 0) >= VAD_SPEECH_RMS) livePreVoicedCount += 1;
        }
        while (livePreFrames.length > MAX_LIVE_PRE_FRAMES) {
          var drp = livePreFrames.shift();
          if (drp && drp.rms >= VAD_SPEECH_RMS && livePreVoicedCount > 0) livePreVoicedCount -= 1;
        }
      } else {
        playChime("wake");
        captureMuteUntil = Date.now() + 220;
      }
      livePreBufferActive = true;
      livePreCapturing = true;
      livePreCaptureGen = prevCaptureGen;
      var myPreGen = sessionGen;
      var safetyMs = (Number(root.__DESK_WAKE_PRE_SAFETY_MS) > 0) ? Number(root.__DESK_WAKE_PRE_SAFETY_MS) : 5000;
      livePreSafetyTimer = setTimeout(function () {
        livePreSafetyTimer = null;
        if (myPreGen === sessionGen && livePreCapturing) {
          releaseAudioOnly();
        }
      }, safetyMs);
    } else {
      if (o.fromWakeHit && !o.skipWakeChime) playChime("wake");
      clearLivePreBuffer(true);
    }
    resumeAfterLive = true;
    if (petMode) exitPetMode(true);
    else if (typeof root.DeskAI.setPetCollapsed === "function") root.DeskAI.setPetCollapsed(false, false);
    state = "live_handoff";
    renderUi();
    root.DeskAI.startGeminiLive();
    var liveStartedSeen = false;
    var startAt = Date.now();
    if (liveWatchTimer) clearInterval(liveWatchTimer);
    liveWatchTimer = setInterval(function () {
      var on = !!(root.DeskAI && root.DeskAI.isLiveOn && root.DeskAI.isLiveOn());
      if (on) liveStartedSeen = true;
      if ((!on && liveStartedSeen) || (!on && Date.now() - startAt > 3000)) {
        clearInterval(liveWatchTimer);
        liveWatchTimer = null;
        resumeFromLive({ switchToWake: false });
      }
    }, 300);
    return true;
  }

  function resumeFromLive(opts) {
    var forceWakePet = !!(opts && opts.switchToWake);
    var delayMs = Math.max(0, Number(opts && opts.cooldownMs) || 0);
    var welcomeMsg = (opts && opts.reason === "idle") ? "静音超时 · 旺财待命中" : "已挂断实时对话 · 旺财待命中";
    if (liveWatchTimer) {
      clearInterval(liveWatchTimer);
      liveWatchTimer = null;
    }
    if (liveResumeTimer) {
      clearTimeout(liveResumeTimer);
      liveResumeTimer = null;
    }
    clearLivePreBuffer(state === "live_handoff");
    cooldownUntil = Date.now() + 900;
    captureMuteUntil = Date.now() + 450;

    function launchWakeStart() {
      if (delayMs > 0) {
        var expectedGen = sessionGen;
        liveResumeTimer = setTimeout(function () {
          liveResumeTimer = null;
          if (expectedGen === sessionGen && state === "off" && !userStoppedManually) {
            start();
          }
        }, delayMs);
      } else {
        start();
      }
    }

    if (forceWakePet) {
      resumeAfterLive = false;
      closePopover();
      playChime("stop");
      if (state === "paused") {
        syncAvoidance();
        enterPetMode(welcomeMsg, 2800);
        return true;
      }
      if (state === "live_handoff" || state === "off") {
        if (!isLoopbackOrigin()) return false;
        state = "off";
        petAutoMinimizeNext = true;
        customPetWelcome = welcomeMsg;
        launchWakeStart();
        return true;
      }
      if (!petMode) enterPetMode(welcomeMsg, 2800);
      return true;
    }
    if (resumeAfterLive && state === "live_handoff") {
      resumeAfterLive = false;
      if (restorePetAfterLive) playChime("stop");
      state = "off";
      petAutoMinimizeNext = !!restorePetAfterLive;
      customPetWelcome = restorePetAfterLive ? welcomeMsg : "";
      launchWakeStart();
      return true;
    }
    return false;
  }

  function hasPostWakeCommandSpeech(frames, arriveSample) {
    if (!frames || !frames.length) return false;
    var voicedTotal = 0;
    var postArriveVoiced = 0;
    var lastPreRms = 0;
    var firstPostRms = 0;
    for (var i = 0; i < frames.length; i++) {
      var f = frames[i];
      if (!f || f.rms < VAD_SPEECH_RMS) continue;
      voicedTotal += 1;
      if (f.localEnd > arriveSample) {
        if (postArriveVoiced === 0) firstPostRms = f.rms;
        postArriveVoiced += 1;
      } else {
        lastPreRms = f.rms;
      }
    }
    if (voicedTotal >= 4) return true;
    if (postArriveVoiced >= 2) return true;
    if (postArriveVoiced === 1 && voicedTotal >= 2 && (lastPreRms <= 0 || firstPostRms >= lastPreRms * 0.75)) {
      return true;
    }
    return false;
  }

  function handleWakeHit(ev) {
    if (state !== "standby" || isAvoidanceActive() || Date.now() < cooldownUntil) return;
    if (ev && typeof ev.epoch === "number" && ev.epoch !== wsEpoch) return;
    var hitKw = String((ev && ev.keyword) || "").trim();
    var expectedKw = String(config.keyword || "").trim();
    if (hitKw && expectedKw && hitKw !== expectedKw) return;

    cooldownUntil = Date.now() + COOLDOWN_MS;
    var myTurnGen = ++turnGen;
    frozenCtx = root.DeskAI && root.DeskAI.currentContext ? root.DeskAI.currentContext() : { page: "positions", symbol: "" };
    wakeLocalEndSample = mapKwsEndSampleToLocal(ev && ev.end_sample);
    wakeHitArriveSample = localSamplesTotal;

    if (config.mode === "live") {
      var livePostRes = collectPostWakeFrames(wakeLocalEndSample);
      var hasImmediate = hasPostWakeCommandSpeech(livePostRes.frames, Math.max(wakeLocalEndSample, wakeHitArriveSample));
      if (handoffToGeminiLive({ fromWakeHit: true, preFrames: livePostRes.frames, skipWakeChime: hasImmediate })) {
        return;
      }
    }

    state = "awake";
    renderUi();
    splitTimer = setTimeout(function () {
      if (myTurnGen !== turnGen || state !== "awake" || isAvoidanceActive()) {
        syncAvoidance();
        return;
      }
      var res = collectPostWakeFrames(wakeLocalEndSample);
      if (hasPostWakeCommandSpeech(res.frames, Math.max(wakeLocalEndSample, wakeHitArriveSample))) {
        beginListening(myTurnGen, res.frames, false);
      } else {
        playWakeReply(function () {
          if (myTurnGen === turnGen && !isAvoidanceActive()) beginListening(myTurnGen, [], false);
        });
      }
    }, POST_WAKE_WINDOW_MS);
  }

  function handleIncomingPcm(buf, rms) {
    if (!buf || state === "off" || state === "paused" || isAvoidanceActive()) return;
    var nSamples = buf.byteLength >> 1;
    if (nSamples <= 0) return;
    var localStart = localSamplesTotal;
    var localEnd = localSamplesTotal + nSamples;
    localSamplesTotal = localEnd;

    var frame = {
      localStart: localStart,
      localEnd: localEnd,
      kwsStart: null,
      kwsEnd: null,
      int16: new Int16Array(buf),
      rms: Number(rms) || 0,
    };
    ringFrames.push(frame);
    if (ringFrames.length > MAX_RING_FRAMES) ringFrames.shift();

    if (state === "live_handoff" && livePreBufferActive && livePreCapturing) {
      if (Date.now() < captureMuteUntil) return;
      livePreFrames.push({ int16: frame.int16, rms: frame.rms });
      if (frame.rms >= VAD_SPEECH_RMS) livePreVoicedCount += 1;
      if (livePreFrames.length > MAX_LIVE_PRE_FRAMES) {
        var dropped = livePreFrames.shift();
        if (dropped && dropped.rms >= VAD_SPEECH_RMS && livePreVoicedCount > 0) livePreVoicedCount -= 1;
      }
      return;
    }

    if (state === "standby") {
      if (Date.now() < captureMuteUntil) return;
      if (wsReadyReceived && !wsConfigAligning && ws && ws.readyState === 1) {
        try {
          ws.send(buf);
          frame.kwsStart = kwsSamplesSent;
          frame.kwsEnd = kwsSamplesSent + nSamples;
          kwsSamplesSent += nSamples;
        } catch (_e) {}
      }
      return;
    }
    if (state === "followup" && frame.rms >= VAD_SPEECH_RMS && Date.now() >= captureMuteUntil) {
      frozenCtx = root.DeskAI && root.DeskAI.currentContext ? root.DeskAI.currentContext() : { page: "positions", symbol: "" };
      beginListening(++turnGen, [frame], true);
      return;
    }
    if (state === "listening") {
      if (Date.now() < captureMuteUntil) return;
      captureFrames.push(frame);
      waveLevels.push(frame.rms);
      if (waveLevels.length > 60) waveLevels.shift();
      if (frame.rms >= VAD_SPEECH_RMS) {
        captureSpeechSeen = true;
        captureLastSpeechAt = Date.now();
      }
    }
  }

  function syncAvoidance() {
    if (autoStartDeferred && typeof document !== "undefined" && !document.hidden && !userStoppedManually && state === "off") {
      autoStartDeferred = false;
      runAutoStart();
      return;
    }
    if (state === "off" || state === "live_handoff") return;
    if (isAvoidanceActive()) {
      if (state !== "paused") {
        turnGen += 1;
        ownTurnSpeaking = false;
        clearTimers();
        abortInFlight();
        captureFrames = [];
        state = "paused";
        renderUi();
      }
    } else if (state === "paused") {
      captureMuteUntil = Date.now() + 300;
      state = "standby";
      sendKwsReset();
      renderUi();
    }
  }

  function claimMasterTab() {
    peerPreempted = false;
    try { if (root.localStorage) root.localStorage.setItem(MASTER_LS_KEY, tabId); } catch (_e) {}
    if (bc) {
      try { bc.postMessage({ type: "claim", tabId: tabId, ts: Date.now() }); } catch (_e2) {}
    }
  }

  function stop() {
    sessionGen += 1;
    turnGen += 1;
    ownTurnSpeaking = false;
    clearProbeState();
    resumeAfterLive = false;
    currentStartIsAuto = false;
    wsReadyReceived = false;
    wsConfigAligning = false;
    startPromise = null;
    clearTimers();
    if (retry4429Timer) { clearTimeout(retry4429Timer); retry4429Timer = null; }
    retry4429Count = 0;
    abortInFlight();
    if (avoidTimer) { clearInterval(avoidTimer); avoidTimer = null; }
    if (liveWatchTimer) { clearInterval(liveWatchTimer); liveWatchTimer = null; }
    if (liveResumeTimer) { clearTimeout(liveResumeTimer); liveResumeTimer = null; }
    clearLivePreBuffer(true);
    ringFrames = [];
    captureFrames = [];
    captureMuteUntil = 0;
    localSamplesTotal = 0;
    kwsSamplesSent = 0;
    wakeLocalEndSample = 0;
    wakeHitArriveSample = 0;
    wsEpoch = 0;
    state = "off";
    petAutoMinimizeNext = false;
    if (petMode) exitPetMode(false);
    renderUi();
  }

  function manualStop() {
    clearBarNotice();
    userStoppedManually = true;
    petDormantReady = false;
    autoStartDeferred = false;
    stop();
  }

  function setupAudioCapture(mySessionGen) {
    var nav = root.navigator || (typeof navigator !== "undefined" ? navigator : null);
    if (!nav || !nav.mediaDevices || !nav.mediaDevices.getUserMedia || !audioCtx) {
      return Promise.reject(new Error("当前浏览器不支持麦克风音频采集"));
    }
    var barEl = $("ai-live-bar");
    var workletUrl = (barEl && barEl.getAttribute && barEl.getAttribute("data-worklet-url")) || "/static/ai-live-worklet.js";
    return nav.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } }).then(function (stream) {
      if (mySessionGen !== sessionGen || state === "off") {
        try { stream.getTracks().forEach(function (t) { t.stop(); }); } catch (_e) {}
        return;
      }
      if (audioCtx && audioCtx.state === "suspended" && typeof audioCtx.resume === "function") {
        audioCtx.resume().catch(function () {});
      }
      micStream = stream;
      var tracks = stream.getAudioTracks ? stream.getAudioTracks() : [];
      if (tracks[0]) {
        tracks[0].onended = function () { if (isCaptureGenAlive(mySessionGen) && state !== "off") stop(); };
      }
      micSource = audioCtx.createMediaStreamSource(stream);
      zeroGain = audioCtx.createGain();
      zeroGain.gain.value = 0;

      function bindWorklet() {
        var AWN = root.AudioWorkletNode;
        if (!AWN || !audioCtx.audioWorklet || typeof audioCtx.audioWorklet.addModule !== "function") {
          return Promise.reject(new Error("no_worklet"));
        }
        return audioCtx.audioWorklet.addModule(workletUrl).then(function () {
          if (mySessionGen !== sessionGen || state === "off") return;
          captureNode = new AWN(audioCtx, "hetian-capture-processor", {
            numberOfInputs: 1,
            numberOfOutputs: 1,
            channelCount: 1,
            processorOptions: { inputSampleRate: audioCtx.sampleRate, targetRate: SAMPLE_RATE, frameSamples: FRAME_SAMPLES },
          });
          captureNode.port.onmessage = function (ev) {
            var m = ev && ev.data;
            if (!m || m.type !== "pcm" || !isCaptureGenAlive(mySessionGen)) return;
            handleIncomingPcm(m.buffer, m.rms);
          };
          micSource.connect(captureNode);
          captureNode.connect(zeroGain);
          zeroGain.connect(audioCtx.destination);
        });
      }

      return bindWorklet().catch(function () {
        if (mySessionGen !== sessionGen || state === "off") return;
        if (!root.DeskAILiveAudio || !root.DeskAILiveAudio._dsp || !audioCtx.createScriptProcessor) {
          throw new Error("缺少音频重采样处理器");
        }
        downsampler = new root.DeskAILiveAudio._dsp.StatefulDownsampler(audioCtx.sampleRate, SAMPLE_RATE, FRAME_SAMPLES);
        scriptNode = audioCtx.createScriptProcessor(2048, 1, 1);
        scriptNode.onaudioprocess = function (ev) {
          if (!isCaptureGenAlive(mySessionGen) || state === "off") return;
          var ch = ev.inputBuffer.getChannelData(0);
          var frames = downsampler.push(ch);
          for (var i = 0; i < frames.length; i++) handleIncomingPcm(frames[i].buffer, frames[i].rms);
        };
        micSource.connect(scriptNode);
        scriptNode.connect(zeroGain);
        zeroGain.connect(audioCtx.destination);
      });
    });
  }

  function queryMicPermissionState() {
    var nav = root.navigator || (typeof navigator !== "undefined" ? navigator : null);
    if (!nav || !nav.permissions || typeof nav.permissions.query !== "function") {
      return Promise.resolve("unknown");
    }
    try {
      return Promise.resolve(nav.permissions.query({ name: "microphone" }))
        .then(function (st) { return (st && st.state) ? String(st.state) : "unknown"; })
        .catch(function () { return "unknown"; });
    } catch (_e) {
      return Promise.resolve("unknown");
    }
  }

  function runAutoStart() {
    if (userStoppedManually || state !== "off") return Promise.resolve(false);
    if (!isLoopbackOrigin() || !loopbackOk || !kwsStatus.ready || config.auto_start === false) {
      return Promise.resolve(false);
    }
    var myGen = sessionGen;
    return queryMicPermissionState().then(function (permState) {
      if (myGen !== sessionGen || userStoppedManually || state !== "off") return false;
      if (!isLoopbackOrigin() || !loopbackOk || !kwsStatus.ready || config.auto_start === false) return false;
      if (typeof document !== "undefined" && document.hidden) {
        autoStartDeferred = true;
        return false;
      }
      if (permState !== "granted") {
        enterDormantPetIfEligible("点我开启旺财语音待命");
        return false;
      }
      var mask = $("ai-mask");
      var shouldPet = !mask || !!mask.hidden;
      petAutoMinimizeNext = shouldPet;
      return start(false, { auto: true });
    });
  }

  function start(isRetry, opts) {
    if (state === "starting" && startPromise) return startPromise;
    if (state !== "off") return Promise.resolve(true);
    var isAuto = !!(opts && opts.auto);
    if (!isLoopbackOrigin()) {
      if (!isAuto) renderUi("语音唤醒仅限本机浏览器访问时启用");
      return Promise.resolve(false);
    }
    var AC = root.AudioContext || root.webkitAudioContext;
    if (!AC || !root.fetch || typeof root.WebSocket !== "function") {
      if (!isAuto) renderUi("当前浏览器不支持语音唤醒");
      return Promise.resolve(false);
    }
    try {
      audioCtx = new AC({ latencyHint: "interactive" });
      if (audioCtx.state === "suspended" && typeof audioCtx.resume === "function") audioCtx.resume().catch(function () {});
    } catch (_e) {
      if (isAuto) enterDormantPetIfEligible("点我开启旺财语音待命");
      return Promise.resolve(false);
    }

    if (!isRetry) retry4429Count = 0;
    clearBarNotice();
    var mySessionGen = ++sessionGen;
    turnGen += 1;
    ownTurnSpeaking = false;
    currentStartIsAuto = isAuto;
    wsReadyReceived = false;
    wsConfigAligning = false;
    petDormantReady = false;
    state = "starting";
    localSamplesTotal = 0;
    kwsSamplesSent = 0;
    wakeLocalEndSample = 0;
    wakeHitArriveSample = 0;
    wsEpoch = 0;
    ringFrames = [];
    captureFrames = [];
    if (!isAuto) claimMasterTab();
    prewarmReplyTts();
    renderUi();

    function fetchTicket(retried) {
      return root.fetch("/api/ai/wake-ticket", {
        method: "POST",
        credentials: "same-origin",
        headers: csrfHeaders(),
        body: "{}",
      }).then(function (r) {
        if (r && r.status === 403 && !retried) {
          return refreshCsrf().then(function (nt) { return nt ? fetchTicket(true) : r; });
        }
        return r;
      });
    }

    var p = fetchTicket(false)
      .then(function (r) {
        return r.json().catch(function () { return { ok: false, error: "票据获取失败" }; });
      })
      .then(function (tkRes) {
        if (mySessionGen !== sessionGen || state === "off") return false;
        if (!tkRes || !tkRes.ok || !tkRes.ticket) {
          stop();
          if (isAuto) {
            enterDormantPetIfEligible("点我开启旺财语音待命");
          } else {
            renderUi((tkRes && tkRes.error) || "无法建立本机语音唤醒通道");
          }
          return false;
        }
        var proto = root.location && root.location.protocol === "https:" ? "wss:" : "ws:";
        var wsUrl = proto + "//" + root.location.host + "/api/ai/wake-ws?ticket=" + encodeURIComponent(tkRes.ticket) + "&preempt=" + (isAuto ? "0" : "1");
        var wsCapacityError = "";
        var wsPreempted = false;
        ws = new root.WebSocket(wsUrl);
        ws.binaryType = "arraybuffer";
        ws.onmessage = function (ev) {
          if (mySessionGen !== sessionGen) return;
          var msg = null;
          try { msg = JSON.parse(ev.data); } catch (_e) { return; }
          if (!msg || !msg.type) return;
          if (msg.type === "ready") {
            retry4429Count = 0;
            wsCapacityError = "";
            wsPreempted = false;
            clearBarNotice();
            kwsStatus.ready = true;
            var readyKw = String(msg.keyword || "").trim();
            var readySens = String(msg.sensitivity || "").trim().toLowerCase();
            if (msg.pinyin && (!readyKw || readyKw === config.keyword)) {
              config.pinyin = String(msg.pinyin);
            }
            if ((readyKw && readyKw !== config.keyword) || (readySens && readySens !== config.sensitivity)) {
              wsConfigAligning = true;
              wsReadyReceived = false;
              wsEpoch += 1;
              kwsSamplesSent = 0;
              ringFrames = [];
              state = "starting";
              try {
                ws.send(JSON.stringify({ type: "config", keyword: config.keyword, sensitivity: config.sensitivity, epoch: wsEpoch }));
              } catch (_eSync) {}
              renderUi();
            } else {
              wsConfigAligning = false;
              wsReadyReceived = true;
              currentStartIsAuto = false;
              kwsSamplesSent = 0;
              ringFrames = [];
              state = isAvoidanceActive() ? "paused" : "standby";
              renderUi();
            }
          } else if (msg.type === "preempted" || msg.code === 4409) {
            wsPreempted = true;
            peerPreempted = true;
          } else if (msg.type === "wake") {
            handleWakeHit(msg);
          } else if (msg.type === "config_ok") {
            var okKw = String(msg.keyword || "").trim();
            var okSens = String(msg.sensitivity || "").trim().toLowerCase();
            var okEpoch = typeof msg.epoch === "number" ? msg.epoch : null;
            if (msg.pinyin && (!okKw || okKw === config.keyword)) config.pinyin = String(msg.pinyin);
            if (
              wsConfigAligning &&
              (!okKw || okKw === config.keyword) &&
              (!okSens || okSens === config.sensitivity) &&
              (okEpoch === null || okEpoch === wsEpoch)
            ) {
              wsConfigAligning = false;
              wsReadyReceived = true;
              currentStartIsAuto = false;
              kwsStatus.ready = true;
              kwsSamplesSent = 0;
              ringFrames = [];
              state = isAvoidanceActive() ? "paused" : "standby";
            }
            renderUi();
          } else if (msg.type === "error") {
            var errMsg = String(msg.message || "本机唤醒引擎不可用");
            var isCapErr = msg.code === 4429 || /(?:并发上限|连接数已达上限)/.test(errMsg);
            if (isCapErr) {
              wsCapacityError = errMsg;
              return;
            }
            var wasAutoStartupErr = currentStartIsAuto && !wsReadyReceived;
            var wasPetOnErr = petMode;
            kwsStatus.ready = false;
            kwsStatus.error = errMsg;
            stop();
            if (wasAutoStartupErr) {
              enterDormantPetIfEligible("点我开启旺财语音待命");
              return;
            }
            if (wasPetOnErr && root.DeskAI && typeof root.DeskAI.setPetCollapsed === "function") {
              root.DeskAI.setPetCollapsed(false, false);
            }
            if (root.DeskCore && typeof root.DeskCore.toast === "function") {
              try { root.DeskCore.toast(kwsStatus.error, "err"); } catch (_eToast) {}
            }
            popoverOpen = true;
            renderUi(kwsStatus.error);
          }
        };
        ws.onclose = function (closeEv) {
          if (mySessionGen !== sessionGen || state === "off" || state === "live_handoff") return;
          var code = closeEv && closeEv.code;
          if (wsPreempted || code === 4409) {
            peerPreempted = true;
            stop();
            var preMask = $("ai-mask");
            if (!preMask || preMask.hidden) {
              enterDormantPetIfEligible("已在其他页面接管 · 点我切回本页");
            } else {
              renderUi("已在其他页面接管语音唤醒（点「唤醒」切回本页）", "warn");
            }
            return;
          }
          if (code === 4429 && retry4429Count < 2) {
            retry4429Count += 1;
            var retryAuto = currentStartIsAuto;
            var keepMinimize = petAutoMinimizeNext;
            sessionGen += 1;
            releaseAudioAndWs();
            state = "off";
            retry4429Timer = setTimeout(function () {
              retry4429Timer = null;
              petAutoMinimizeNext = keepMinimize;
              start(true, retryAuto ? { auto: true } : undefined);
            }, 220);
            return;
          }
          var wasAutoStartupClose = currentStartIsAuto && !wsReadyReceived;
          var capErrText = wsCapacityError || (code === 4429 ? "本机语音唤醒通道暂忙，请稍后重试" : "");
          var wasPetOnClose = petMode;
          stop();
          if (wasAutoStartupClose) {
            enterDormantPetIfEligible(capErrText ? "通道暂忙 · 点我重试旺财待命" : "点我开启旺财语音待命");
          } else if (capErrText) {
            if (wasPetOnClose && root.DeskAI && typeof root.DeskAI.setPetCollapsed === "function") {
              root.DeskAI.setPetCollapsed(false, false);
            }
            if (root.DeskCore && typeof root.DeskCore.toast === "function") {
              try { root.DeskCore.toast(capErrText, "err"); } catch (_eToastCap) {}
            }
            renderUi(capErrText);
          }
        };
        return setupAudioCapture(mySessionGen).then(function () {
          if (mySessionGen !== sessionGen || state === "off") return false;
          if (!avoidTimer) avoidTimer = setInterval(syncAvoidance, 250);
          if (state === "starting" && !wsConfigAligning) state = isAvoidanceActive() ? "paused" : "standby";
          renderUi();
          if (audioCtx && audioCtx.state === "suspended") bindAudioUnlock();
          var maskEl = $("ai-mask");
          var panelVisibleNow = !!(maskEl && !maskEl.hidden);
          var blockMinimizeByPanel = isAuto && panelVisibleNow;
          if (petAutoMinimizeNext && !blockMinimizeByPanel && (state === "standby" || state === "paused") && !popoverOpen && !(root.DeskAI && root.DeskAI.isBusy && root.DeskAI.isBusy())) {
            petAutoMinimizeNext = false;
            if (audioCtx && audioCtx.state === "suspended") {
              customPetWelcome = "";
              enterPetMode("点页面任意处激活旺财收音", 0);
            } else {
              var msgWelcome = customPetWelcome || ("旺财待命中 · 喊「" + config.keyword + "」或点我展开");
              customPetWelcome = "";
              enterPetMode(msgWelcome, 2600);
            }
          } else {
            petAutoMinimizeNext = false;
            customPetWelcome = "";
          }
          return true;
        });
      })
      .then(function (ok) {
        if (startPromise === p) startPromise = null;
        return ok;
      }, function (err) {
        if (startPromise === p) startPromise = null;
        if (mySessionGen !== sessionGen || state === "off") return false;
        var wasAutoStartupCatch = isAuto || (currentStartIsAuto && !wsReadyReceived);
        var wasPetOnCatch = petMode;
        var errMsg = (err && err.message) || "麦克风或本地唤醒服务不可用";
        stop();
        if (wasAutoStartupCatch) {
          enterDormantPetIfEligible("点我开启旺财语音待命");
          return false;
        }
        if (wasPetOnCatch && root.DeskAI && typeof root.DeskAI.setPetCollapsed === "function") {
          root.DeskAI.setPetCollapsed(false, false);
        }
        if (root.DeskCore && typeof root.DeskCore.toast === "function") {
          try { root.DeskCore.toast(errMsg, "err"); } catch (_eToast2) {}
        }
        renderUi(errMsg);
        return false;
      });
    startPromise = p;
    return p;
  }

  function init(opts) {
    ensureMountedDom();
    if (!root.fetch) {
      renderUi();
      return Promise.resolve(null);
    }
    return root.fetch("/api/ai/wake-config", { credentials: "same-origin" })
      .then(function (r) { return r && r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data || !data.ok) return data;
        if (data.config) config = Object.assign({}, config, data.config);
        if (data.kws_status) kwsStatus = Object.assign({}, kwsStatus, data.kws_status);
        if (data.install_cmd) installCmd = String(data.install_cmd);
        loopbackOk = data.loopback_ok !== false;
        loopbackReason = String(data.loopback_reason || "");
        var inp = $("ai-wake-word");
        if (inp) inp.value = config.keyword || "旺财旺财";
        renderUi();
        if (opts && opts.autoStart && !autoStartAttempted && !userStoppedManually && state === "off" && isLoopbackOrigin() && loopbackOk && kwsStatus.ready && config.auto_start !== false) {
          autoStartAttempted = true;
          if (typeof document !== "undefined" && document.hidden) {
            autoStartDeferred = true;
          } else {
            runAutoStart();
          }
        }
        return data;
      })
      .catch(function () { renderUi(); return null; });
  }

  function saveConfig(updates, retried) {
    var payload = Object.assign({}, config, updates || {});
    var errEl = $("ai-wake-err");
    if (errEl) errEl.hidden = true;
    function doPut(alreadyRetried) {
      return root.fetch("/api/ai/wake-config", {
        method: "PUT",
        credentials: "same-origin",
        headers: csrfHeaders(),
        body: JSON.stringify(payload),
      }).then(function (r) {
        if (r && r.status === 403 && !alreadyRetried) {
          return refreshCsrf().then(function (nt) { return nt ? doPut(true) : r; });
        }
        return r;
      });
    }
    return doPut(!!retried)
      .then(function (r) {
        return r.json().catch(function () { return { ok: false, error: "保存失败" }; });
      })
      .then(function (res) {
        if (!res || !res.ok || !res.config) {
          if (errEl) {
            errEl.textContent = (res && res.error) || "配置保存失败";
            errEl.hidden = false;
          }
          return false;
        }
        config = Object.assign({}, config, res.config);
        var inp = $("ai-wake-word");
        if (inp) inp.value = config.keyword;
        if (ws && ws.readyState === 1) {
          wsEpoch += 1;
          kwsSamplesSent = 0;
          ringFrames = [];
          try { ws.send(JSON.stringify({ type: "config", keyword: config.keyword, sensitivity: config.sensitivity, epoch: wsEpoch })); } catch (_e) {}
        }
        renderUi();
        return true;
      });
  }

  function closePopover() {
    popoverOpen = false;
    if (escPushed && root.DeskCore && root.DeskCore.popEsc) {
      escPushed = false;
      root.DeskCore.popEsc("ai-wake-pop");
    }
    renderUi();
  }

  function bind() {
    if (bound) return;
    bound = true;
    ensureMountedDom();
    try {
      if (typeof root.BroadcastChannel === "function") {
        bc = new root.BroadcastChannel(MASTER_CH);
        bc.onmessage = function (ev) {
          var d = ev && ev.data;
          if (d && d.type === "claim" && d.tabId && d.tabId !== tabId) {
            peerPreempted = true;
            if (state !== "off") {
              sessionGen += 1;
              turnGen += 1;
              ownTurnSpeaking = false;
              clearTimers();
              abortInFlight();
              releaseAudioAndWs();
              captureFrames = [];
              ringFrames = [];
              kwsSamplesSent = 0;
              state = "paused";
              renderUi("已由其他标签页接管语音唤醒");
              try { bc.postMessage({ type: "released", tabId: tabId }); } catch (_e2) {}
            }
          }
        };
      }
    } catch (_e) {}

    if (typeof document !== "undefined" && document.addEventListener) {
      document.addEventListener("visibilitychange", syncAvoidance);
      document.addEventListener("click", function (ev) {
        if (!popoverOpen) return;
        var pop = $("ai-wake-pop");
        var btn = $("ai-wake-menu-btn");
        if (pop && pop.contains && pop.contains(ev.target)) return;
        if (btn && btn.contains && btn.contains(ev.target)) return;
        closePopover();
      });
    }
    if (typeof MutationObserver === "function" && $("otMask")) {
      obs = new MutationObserver(syncAvoidance);
      obs.observe($("otMask"), { attributes: true, attributeFilter: ["class"] });
    }

    var tbtn = $("ai-wake-toggle");
    if (tbtn) {
      tbtn.addEventListener("click", function () {
        if (state === "off") {
          userStoppedManually = false;
          petDormantReady = false;
          petAutoMinimizeNext = true;
          start();
        } else {
          manualStop();
        }
      });
    }
    var minBtn = $("ai-wake-pet-min");
    if (minBtn) {
      minBtn.addEventListener("click", function (ev) {
        if (ev && ev.stopPropagation) ev.stopPropagation();
        enterPetMode("旺财已缩至右下角 · 点我随时展开", 2400);
      });
    }
    var fuExitBtn = $("ai-wake-followup-exit");
    if (fuExitBtn) {
      fuExitBtn.addEventListener("click", function (ev) {
        if (ev && ev.stopPropagation) ev.stopPropagation();
        resumeStandby();
      });
    }
    var petOrb = $("ai-wake-pet-orb");
    if (petOrb) {
      petOrb.addEventListener("pointerdown", function (ev) {
        if (ev.button != null && ev.button !== 0) return;
        var petEl = $("ai-wake-pet");
        var rect = petEl && petEl.getBoundingClientRect ? petEl.getBoundingClientRect() : null;
        var vh = Number(root.innerHeight) || 0;
        if (!rect || !vh) return;
        petDragMoved = false;
        petDragState = {
          pid: ev.pointerId,
          startX: ev.clientX,
          startY: ev.clientY,
          baseLeft: rect.left,
          baseBottom: vh - rect.bottom,
        };
        if (petOrb.setPointerCapture && ev.pointerId != null) {
          try { petOrb.setPointerCapture(ev.pointerId); } catch (_e) {}
        }
      });
      petOrb.addEventListener("pointermove", function (ev) {
        if (!petDragState || (ev.pointerId != null && ev.pointerId !== petDragState.pid)) return;
        var dx = ev.clientX - petDragState.startX;
        var dy = ev.clientY - petDragState.startY;
        if (!petDragMoved && (Math.abs(dx) > 4 || Math.abs(dy) > 4)) petDragMoved = true;
        if (!petDragMoved) return;
        petPos = { left: Math.round(petDragState.baseLeft + dx), bottom: Math.round(petDragState.baseBottom - dy) };
        applyPetPos($("ai-wake-pet"));
      });
      var finishPetDrag = function (ev) {
        if (!petDragState) return;
        if (petOrb.releasePointerCapture && ev && ev.pointerId != null) {
          try { petOrb.releasePointerCapture(ev.pointerId); } catch (_e) {}
        }
        petDragState = null;
        if (petDragMoved && petPos) {
          try { if (root.localStorage) root.localStorage.setItem(PET_POS_LS_KEY, JSON.stringify(petPos)); } catch (_e) {}
        }
      };
      petOrb.addEventListener("pointerup", finishPetDrag);
      petOrb.addEventListener("pointercancel", finishPetDrag);
      petOrb.addEventListener("click", function () {
        if (petDragMoved) { petDragMoved = false; return; }
        if (state === "off" && petDormantReady) {
          petDormantReady = false;
          userStoppedManually = false;
          petAutoMinimizeNext = true;
          start();
          return;
        }
        exitPetMode(true);
      });
    }
    var petBub = $("ai-wake-pet-bub");
    if (petBub) {
      petBub.addEventListener("click", function () {
        if (state === "off" && petDormantReady) {
          petDormantReady = false;
          userStoppedManually = false;
          petAutoMinimizeNext = true;
          start();
          return;
        }
        exitPetMode(true);
      });
    }
    var petOff = $("ai-wake-pet-off");
    if (petOff) {
      petOff.addEventListener("click", function (ev) {
        if (ev && ev.stopPropagation) ev.stopPropagation();
        manualStop();
      });
    }
    if (root.addEventListener) {
      root.addEventListener("resize", function () { if (petMode) applyPetPos($("ai-wake-pet")); });
    }
    var mbtn = $("ai-wake-menu-btn");
    if (mbtn) {
      mbtn.addEventListener("click", function (ev) {
        if (ev && ev.stopPropagation) ev.stopPropagation();
        popoverOpen = !popoverOpen;
        if (popoverOpen && !escPushed && root.DeskCore && root.DeskCore.pushEsc) {
          escPushed = true;
          root.DeskCore.pushEsc("ai-wake-pop", closePopover);
        } else if (!popoverOpen && escPushed && root.DeskCore && root.DeskCore.popEsc) {
          escPushed = false;
          root.DeskCore.popEsc("ai-wake-pop");
        }
        renderUi();
        if (popoverOpen && !kwsStatus.ready) init();
      });
    }
    var saveBtn = $("ai-wake-save");
    if (saveBtn) {
      saveBtn.addEventListener("click", function () {
        var inp = $("ai-wake-word");
        saveConfig({ keyword: inp ? inp.value : config.keyword }).then(function (ok) {
          if (ok && state === "off" && isLoopbackOrigin() && loopbackOk) {
            userStoppedManually = false;
            petDormantReady = false;
            start();
          }
        });
      });
    }
    var popEl = $("ai-wake-pop");
    if (popEl) {
      popEl.addEventListener("click", function (ev) {
        var t = ev && ev.target;
        var mNode = t && t.closest ? t.closest("[data-wake-mode]") : null;
        if (mNode) { saveConfig({ mode: mNode.getAttribute("data-wake-mode") }); return; }
        var sNode = t && t.closest ? t.closest("[data-wake-sens]") : null;
        if (sNode) { saveConfig({ sensitivity: sNode.getAttribute("data-wake-sens") }); }
      });
    }
    var rChk = $("ai-wake-reply");
    if (rChk) rChk.addEventListener("change", function () { saveConfig({ reply_enabled: !!rChk.checked }); });
    var fChk = $("ai-wake-followup");
    if (fChk) fChk.addEventListener("change", function () { saveConfig({ followup_enabled: !!fChk.checked }); });
    var aChk = $("ai-wake-autostart");
    if (aChk) aChk.addEventListener("change", function () { saveConfig({ auto_start: !!aChk.checked }); });
    var cpBtn = $("ai-wake-copy-cmd");
    if (cpBtn) {
      cpBtn.addEventListener("click", function () {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(installCmd).catch(function () {});
        }
        cpBtn.textContent = "已复制";
        setTimeout(function () { cpBtn.textContent = "复制安装命令"; }, 1800);
      });
    }
    var wCancel = $("ai-wake-wave-cancel");
    if (wCancel) wCancel.addEventListener("click", resumeStandby);
    var wSend = $("ai-wake-wave-send");
    if (wSend) wSend.addEventListener("click", function () { if (state === "listening") transcribeAndDispatch(turnGen); });
    var barAct = $("ai-wake-bar-act");
    if (barAct) {
      barAct.addEventListener("click", function () {
        if (state === "off") {
          clearBarNotice();
          renderUi();
        } else if (state === "paused") {
          clearBarNotice();
          manualStop();
        } else {
          clearBarNotice();
          resumeStandby();
        }
      });
    }
    if (root.addEventListener) {
      root.addEventListener("pagehide", stop);
      root.addEventListener("beforeunload", stop);
    }
    init({ autoStart: true });
  }

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bind);
    else bind();
  }

  root.DeskAIWake = {
    init: init,
    start: start,
    stop: stop,
    saveConfig: saveConfig,
    getConfig: function () { return Object.assign({}, config); },
    getState: function () { return state; },
    getActiveProbeId: function () { return activeProbeId; },
    isActive: function () { return state !== "off"; },
    isPetMode: function () { return petMode; },
    enterPetMode: enterPetMode,
    exitPetMode: exitPetMode,
    onPanelOpened: onPanelOpened,
    showPetBubble: showPetBubble,
    isLoopbackOrigin: isLoopbackOrigin,
    syncAvoidance: syncAvoidance,
    isTradeUtteranceBlockedInFollowup: isTradeUtteranceBlockedInFollowup,
    stripLeadingWakePhrase: stripLeadingWakePhrase,
    isOpenLivePhrase: isOpenLivePhrase,
    handoffToGeminiLive: handoffToGeminiLive,
    resumeFromLive: resumeFromLive,
    consumeLivePreBuffer: consumeLivePreBuffer,
    discardLivePreBuffer: discardLivePreBuffer,
    _buildWavBlob: buildWavBlob,
    _feedTestPcm: handleIncomingPcm,
    _getCapturedFramesSinceWake: function () {
      return collectPostWakeFrames(wakeLocalEndSample).frames;
    },
    _resetForTest: function () {
      clearBarNotice();
      stop();
      peerPreempted = false;
      autoStartAttempted = false;
      autoStartDeferred = false;
      userStoppedManually = false;
      petDormantReady = false;
      startPromise = null;
      currentStartIsAuto = false;
      wsReadyReceived = false;
      wsConfigAligning = false;
      unbindAudioUnlock();
      localSamplesTotal = 0;
      kwsSamplesSent = 0;
      wakeLocalEndSample = 0;
      wakeHitArriveSample = 0;
      wsEpoch = 0;
      ringFrames = [];
      captureFrames = [];
      cooldownUntil = 0;
      ttsCooldownUntil = 0;
      clearProbeState();
    },
    _triggerTestProbeSilenceTimeout: function () {
      return handleProbeSilenceOrEmpty(turnGen);
    },
    _triggerTestTranscribeWithFrozenCtx: function (ctx, fromFollowup) {
      frozenCtx = ctx;
      state = "listening";
      listeningFromFollowup = !!fromFollowup;
      captureFrames = [{ localStart: 0, localEnd: 640, kwsStart: null, kwsEnd: null, int16: new Int16Array(640), rms: 0.2 }];
      return transcribeAndDispatch(turnGen);
    },
  };
})(window);
