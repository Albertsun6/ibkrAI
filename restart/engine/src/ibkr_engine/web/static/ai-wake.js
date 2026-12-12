/* 合天 AI 入口本地常驻语音唤醒控制器（默认「小金小金」，复用 AudioWorklet + 18081 KWS/ASR，严禁远端回传待机音频）。 */
(function (root) {
  "use strict";

  var MASTER_CH = "hetian_wake_master";
  var MASTER_LS_KEY = "desk.aiWakeMaster";
  var SAMPLE_RATE = 16000;
  var FRAME_SAMPLES = 640;
  var MAX_RING_FRAMES = 95;
  var POST_WAKE_WINDOW_MS = 350;
  var SILENCE_STOP_MS = 1100;
  var NO_SPEECH_TIMEOUT_MS = 5500;
  var MAX_LISTEN_MS = 12000;
  var COOLDOWN_MS = 1800;
  var ECHO_GUARD_MS = 180;
  var VAD_SPEECH_RMS = 0.022;

  var TRADE_FOLLOWUP_RE = /(?:买|卖|做多|做空|开仓|建仓|平仓|清仓|全平|加仓|减仓|下单|发单|报单|撤单|撤销|撤掉|全撤|取消(?:挂单|委托|订单|第)?|改价|改单|调整|修改|挂单|委托|止盈|止损|市价|限价|\d+(?:\.\d+)?\s*(?:股|张|手)|buy|sell|cancel|amend|mkt|lmt|oca)/i;
  var STOP_PHRASE_RE = /^(?:退下|没事了|不用了|算了|闭嘴|结束对话|结束唤醒)[吧啊呀嘛呢\s,，。.!！?？~～]*$/;

  var tabId = "tab_" + Math.random().toString(36).slice(2, 10) + "_" + Date.now();
  var state = "off"; // off | starting | standby | paused | awake | listening | transcribing | dispatching | followup | live_handoff
  var sessionGen = 0;
  var turnGen = 0;
  var config = {
    keyword: "小金小金",
    pinyin: "x iǎo j īn x iǎo j īn",
    mode: "smart",
    sensitivity: "mid",
    reply_enabled: true,
    followup_enabled: true,
    followup_sec: 8,
    allow_cloud_escalate: false,
  };
  var kwsStatus = { ok: false, ready: false, model: "", error: "" };
  var installCmd = "bash restart/engine/scripts/local_ai_stack.sh install-kws";
  var loopbackOk = true;
  var loopbackReason = "";
  var popoverOpen = false;
  var escPushed = false;
  var peerPreempted = false;
  var resumeAfterLive = false;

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
    return TRADE_FOLLOWUP_RE.test(String(text || "").trim());
  }

  function stripLeadingWakePhrase(text, kw) {
    var raw = String(text || "").trim();
    var w = String(kw || config.keyword || "").trim();
    if (!raw || !w || raw.indexOf(w) !== 0) return raw;
    return raw.slice(w.length).replace(/^[\s,，。.!！?？:：;；、]+/, "").trim();
  }

  function isStopPhrase(text) {
    var clean = String(text || "").trim();
    return !!clean && STOP_PHRASE_RE.test(clean);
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
    if (dock && !$("ai-wake-bar")) {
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
      if (liveBar && liveBar.parentNode === dock) dock.insertBefore(bar, liveBar);
      else dock.insertBefore(bar, dock.firstChild);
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
            '<input id="ai-wake-word" type="text" maxlength="8" autocomplete="off" spellcheck="false" placeholder="小金小金" />' +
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
        '<div class="ai-wake-foot">' +
          '<span id="ai-wake-foot-msg">本机 sherpa-onnx 3.3M</span>' +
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
        '<div class="ai-wcanvas-wrap">' +
          '<canvas id="ai-wake-wave-canvas" height="28"></canvas>' +
          '<span class="ai-wtime num" id="ai-wake-wave-time">0:00</span>' +
        "</div>" +
        '<button type="button" class="ai-wbtn ai-wsend" id="ai-wake-wave-send" title="结束并立即发送">↑</button>';
      shell.appendChild(wave);
    }
  }

  function renderUi(barMsg) {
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
      else if (state === "followup") lbl.textContent = "追问中";
      else if (state === "live_handoff") lbl.textContent = "Live";
      else if (state === "off") lbl.textContent = "唤醒";
      else lbl.textContent = config.keyword || "唤醒";
    }

    var isRecUi = state === "listening";
    if (shell && shell.classList) shell.classList.toggle("is-wake-recording", isRecUi);
    if (wave) wave.hidden = !isRecUi;

    if (bar) {
      bar.classList.remove("is-paused", "is-error");
      var showBar = false;
      var txt = barMsg || "";
      var actLabel = "结束";
      var showCd = false;
      if (barMsg) {
        showBar = true;
      } else if (state === "awake") {
        showBar = true;
        txt = "已唤醒「" + config.keyword + "」...";
        actLabel = "取消";
      } else if (state === "listening") {
        showBar = true;
        txt = listeningFromFollowup ? "连续追问聆听中..." : "正在聆听指令（静音自动发送）";
        actLabel = "取消";
      } else if (state === "transcribing") {
        showBar = true;
        txt = "本机语音转写中...";
        actLabel = "取消";
      } else if (state === "dispatching") {
        showBar = true;
        txt = "正在执行语音指令...";
        actLabel = "取消";
      } else if (state === "followup") {
        showBar = true;
        txt = "连续追问窗 · 可直接开口（说「退下」关闭）";
        actLabel = "退下";
        showCd = true;
      } else if (state === "paused") {
        showBar = true;
        bar.classList.add("is-paused");
        txt = "⏸ 已暂停唤醒监听（弹窗 / 播报 / 按住空格 / 后台避让）";
        actLabel = "停止";
      }
      bar.hidden = !showBar;
      if (barTxt && txt) barTxt.textContent = txt;
      if (barCd) {
        barCd.hidden = !showCd;
        if (showCd) barCd.textContent = Math.max(0, followupSecLeft) + "s";
      }
      if (barAct) barAct.textContent = actLabel;
    }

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
      if (stPill) { stPill.classList.add("is-ready"); stPill.classList.remove("is-down"); }
      if (stTxt) stTxt.textContent = "就绪";
      if (footMsg) footMsg.textContent = "本机 sherpa-onnx 3.3M";
      if (copyBtn) copyBtn.hidden = true;
    } else {
      if (stPill) { stPill.classList.remove("is-ready"); stPill.classList.add("is-down"); }
      if (stTxt) stTxt.textContent = "未就绪";
      if (footMsg) footMsg.textContent = kwsStatus.error || "缺少 3.3M 唤醒模型";
      if (copyBtn) copyBtn.hidden = false;
    }

    var wordInp = $("ai-wake-word");
    var pyEl = $("ai-wake-pinyin");
    if (wordInp && document.activeElement !== wordInp && !wordInp.value) wordInp.value = config.keyword;
    if (pyEl) pyEl.textContent = config.pinyin || "";
    var replyChk = $("ai-wake-reply");
    var fuChk = $("ai-wake-followup");
    if (replyChk) replyChk.checked = !!config.reply_enabled;
    if (fuChk) fuChk.checked = !!config.followup_enabled;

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
          gain.gain.exponentialRampToValueAtTime(0.07, now + i * 0.08 + 0.015);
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

  function releaseAudioAndWs() {
    if (ws) {
      try { ws.onopen = ws.onmessage = ws.onerror = ws.onclose = null; ws.close(); } catch (_e) {}
      ws = null;
    }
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

  function enterFollowup(myTurnGen) {
    if (myTurnGen !== turnGen || state === "off" || isAvoidanceActive() || !config.followup_enabled) {
      resumeStandby();
      return;
    }
    clearTimers();
    state = "followup";
    followupSecLeft = Math.max(3, Number(config.followup_sec) || 8);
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
        resumeStandby();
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
        resumeStandby();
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
          if (!res.ok || !String(res.text || "").trim()) {
            resumeStandby();
            return;
          }
          var cleanText = stripLeadingWakePhrase(res.text, config.keyword);
          if (!cleanText) {
            resumeStandby();
            return;
          }
          if (isStopPhrase(cleanText)) {
            playChime("stop");
            resumeStandby();
            return;
          }
          if (wasFollowup && isTradeUtteranceBlockedInFollowup(cleanText)) {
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
          root.DeskAI.sendVoiceCommand(cleanText, snapCtx, {
            allowCloudEscalate: !wasFollowup && !!config.allow_cloud_escalate,
            readOnly: !!wasFollowup,
            skipClearInput: true,
            signal: dispatchAbort ? dispatchAbort.signal : undefined,
            isStale: function () { return myTurnGen !== turnGen || state === "off" || state === "paused"; },
            onTurnDone: function (outcome) {
              if (dispatchTimer) { clearTimeout(dispatchTimer); dispatchTimer = null; }
              dispatchAbort = null;
              if (myTurnGen !== turnGen || isExternalAvoidanceActive() || isOrderModalOpen()) {
                ownTurnSpeaking = false;
                syncAvoidance();
                return;
              }
              if (outcome && outcome.ok && !outcome.hasModal && config.followup_enabled) {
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
                  enterFollowup(myTurnGen);
                })();
              } else {
                ownTurnSpeaking = false;
                resumeStandby();
              }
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

    if (config.mode === "live" && root.DeskAI && typeof root.DeskAI.startGeminiLive === "function") {
      sessionGen += 1;
      clearTimers();
      releaseAudioAndWs();
      resumeAfterLive = true;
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
          if (resumeAfterLive && state === "live_handoff") {
            resumeAfterLive = false;
            state = "off";
            start();
          }
        }
      }, 300);
      return;
    }

    state = "awake";
    renderUi();
    splitTimer = setTimeout(function () {
      if (myTurnGen !== turnGen || state !== "awake" || isAvoidanceActive()) {
        syncAvoidance();
        return;
      }
      var res = collectPostWakeFrames(wakeLocalEndSample);
      if (res.peak >= VAD_SPEECH_RMS && res.frames.length > 0) {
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

    if (state === "standby") {
      if (ws && ws.readyState === 1) {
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
    resumeAfterLive = false;
    clearTimers();
    if (retry4429Timer) { clearTimeout(retry4429Timer); retry4429Timer = null; }
    retry4429Count = 0;
    abortInFlight();
    if (avoidTimer) { clearInterval(avoidTimer); avoidTimer = null; }
    if (liveWatchTimer) { clearInterval(liveWatchTimer); liveWatchTimer = null; }
    releaseAudioAndWs();
    ringFrames = [];
    captureFrames = [];
    localSamplesTotal = 0;
    kwsSamplesSent = 0;
    wsEpoch = 0;
    state = "off";
    renderUi();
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
      micStream = stream;
      var tracks = stream.getAudioTracks ? stream.getAudioTracks() : [];
      if (tracks[0]) {
        tracks[0].onended = function () { if (mySessionGen === sessionGen && state !== "off") stop(); };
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
            if (!m || m.type !== "pcm" || mySessionGen !== sessionGen) return;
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
          if (mySessionGen !== sessionGen || state === "off") return;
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

  function start(isRetry) {
    if (state !== "off") return Promise.resolve(true);
    if (!isLoopbackOrigin()) {
      renderUi("语音唤醒仅限本机浏览器访问时启用");
      return Promise.resolve(false);
    }
    var AC = root.AudioContext || root.webkitAudioContext;
    if (!AC || !root.fetch || typeof root.WebSocket !== "function") {
      renderUi("当前浏览器不支持语音唤醒");
      return Promise.resolve(false);
    }
    try {
      audioCtx = new AC({ latencyHint: "interactive" });
      if (audioCtx.state === "suspended" && typeof audioCtx.resume === "function") audioCtx.resume().catch(function () {});
    } catch (_e) {
      return Promise.resolve(false);
    }

    if (!isRetry) retry4429Count = 0;
    var mySessionGen = ++sessionGen;
    turnGen += 1;
    ownTurnSpeaking = false;
    state = "starting";
    localSamplesTotal = 0;
    kwsSamplesSent = 0;
    wsEpoch = 0;
    ringFrames = [];
    captureFrames = [];
    claimMasterTab();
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

    return fetchTicket(false)
      .then(function (r) {
        return r.json().catch(function () { return { ok: false, error: "票据获取失败" }; });
      })
      .then(function (tkRes) {
        if (mySessionGen !== sessionGen || state === "off") return false;
        if (!tkRes || !tkRes.ok || !tkRes.ticket) {
          stop();
          renderUi((tkRes && tkRes.error) || "无法建立本机语音唤醒通道");
          return false;
        }
        var proto = root.location && root.location.protocol === "https:" ? "wss:" : "ws:";
        var wsUrl = proto + "//" + root.location.host + "/api/ai/wake-ws?ticket=" + encodeURIComponent(tkRes.ticket);
        ws = new root.WebSocket(wsUrl);
        ws.binaryType = "arraybuffer";
        ws.onmessage = function (ev) {
          if (mySessionGen !== sessionGen) return;
          var msg = null;
          try { msg = JSON.parse(ev.data); } catch (_e) { return; }
          if (!msg || !msg.type) return;
          if (msg.type === "ready") {
            retry4429Count = 0;
            kwsStatus.ready = true;
            state = isAvoidanceActive() ? "paused" : "standby";
            renderUi();
          } else if (msg.type === "wake") {
            handleWakeHit(msg);
          } else if (msg.type === "config_ok") {
            if (msg.pinyin) config.pinyin = String(msg.pinyin);
            renderUi();
          } else if (msg.type === "error") {
            kwsStatus.ready = false;
            kwsStatus.error = String(msg.message || "本机唤醒引擎不可用");
            stop();
            popoverOpen = true;
            renderUi(kwsStatus.error);
          }
        };
        ws.onclose = function (closeEv) {
          if (mySessionGen !== sessionGen || state === "off" || state === "live_handoff") return;
          var code = closeEv && closeEv.code;
          if (code === 4429 && retry4429Count < 2) {
            retry4429Count += 1;
            releaseAudioAndWs();
            state = "off";
            retry4429Timer = setTimeout(function () {
              retry4429Timer = null;
              start(true);
            }, 220);
            return;
          }
          stop();
        };
        return setupAudioCapture(mySessionGen).then(function () {
          if (mySessionGen !== sessionGen || state === "off") return false;
          if (!avoidTimer) avoidTimer = setInterval(syncAvoidance, 250);
          if (state === "starting") state = isAvoidanceActive() ? "paused" : "standby";
          renderUi();
          return true;
        });
      })
      .catch(function (err) {
        stop();
        renderUi((err && err.message) || "麦克风或本地唤醒服务不可用");
        return false;
      });
  }

  function init() {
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
        if (inp) inp.value = config.keyword || "小金小金";
        renderUi();
        return data;
      })
      .catch(function () { renderUi(); return null; });
  }

  function saveConfig(updates, retried) {
    var payload = Object.assign({}, config, updates || {});
    var errEl = $("ai-wake-err");
    if (errEl) errEl.hidden = true;
    return root.fetch("/api/ai/wake-config", {
      method: "PUT",
      credentials: "same-origin",
      headers: csrfHeaders(),
      body: JSON.stringify(payload),
    })
      .then(function (r) {
        if (r && r.status === 403 && !retried) {
          return refreshCsrf().then(function (nt) { return nt ? saveConfig(updates, true) : r.json(); });
        }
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
        if (state === "off") start();
        else stop();
      });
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
        saveConfig({ keyword: inp ? inp.value : config.keyword });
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
        if (state === "paused") stop();
        else resumeStandby();
      });
    }
    if (root.addEventListener) {
      root.addEventListener("pagehide", stop);
      root.addEventListener("beforeunload", stop);
    }
    init();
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
    getState: function () { return state; },
    isLoopbackOrigin: isLoopbackOrigin,
    syncAvoidance: syncAvoidance,
    isTradeUtteranceBlockedInFollowup: isTradeUtteranceBlockedInFollowup,
    stripLeadingWakePhrase: stripLeadingWakePhrase,
    _buildWavBlob: buildWavBlob,
    _feedTestPcm: handleIncomingPcm,
    _getCapturedFramesSinceWake: function () {
      return collectPostWakeFrames(wakeLocalEndSample).frames;
    },
    _resetForTest: function () {
      stop();
      peerPreempted = false;
      localSamplesTotal = 0;
      kwsSamplesSent = 0;
      wsEpoch = 0;
      ringFrames = [];
      captureFrames = [];
      cooldownUntil = 0;
      ttsCooldownUntil = 0;
    },
    _triggerTestTranscribeWithFrozenCtx: function (ctx) {
      frozenCtx = ctx;
      state = "listening";
      captureFrames = [{ localStart: 0, localEnd: 640, kwsStart: null, kwsEnd: null, int16: new Int16Array(640), rms: 0.2 }];
      return transcribeAndDispatch(turnGen);
    },
  };
})(window);
