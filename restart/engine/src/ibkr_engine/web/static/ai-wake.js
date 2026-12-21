/* 合天 AI 入口本地常驻语音唤醒控制器（默认「旺财旺财」，AudioWorklet + 18081 KWS-only 离线待机唤醒 + 唤醒后流式转写快车道，待机音频不出本机，ADR-0029/0030）。 */
(function (root) {
  "use strict";

  var MASTER_CH = "hetian_wake_master", MASTER_LS_KEY = "desk.aiWakeMaster";
  var AudioMod = root.DeskAIWakeAudio || {}, UiMod = root.DeskAIWakeUI || {}, EndpointMod = root.DeskAIWakeEndpoint || null;
  var SAMPLE_RATE = AudioMod.SAMPLE_RATE || 16000, FRAME_SAMPLES = 640, MAX_RING_FRAMES = 95, MAX_LIVE_PRE_FRAMES = 75;
  var EARCON_DELAY_MS = 120, DEFAULT_SILENCE_MS = (EndpointMod && EndpointMod.DEFAULT_SILENCE_MS) || 1400, NO_SPEECH_TIMEOUT_MS = (EndpointMod && EndpointMod.NO_SPEECH_MS) || 4500, MAX_LISTEN_MS = 12000;
  var EARCON_EXCLUDE_MS = (EndpointMod && EndpointMod.EARCON_EXCLUDE_MS) || 260;
  var COOLDOWN_MS = 650, ECHO_GUARD_MS = 180, VAD_SPEECH_RMS = AudioMod.VAD_SPEECH_RMS || 0.022;
  var DISPATCH_STEP_MS = 15000, DISPATCH_MAX_MS = 120000;
  var isTradeUtteranceBlockedInFollowup = AudioMod.isTradeUtteranceBlockedInFollowup || function () { return false; };
  var isStopPhrase = AudioMod.isStopPhrase || function () { return false; };
  var isOpenLivePhrase = AudioMod.isOpenLivePhrase || function () { return false; };
  var buildWavBlob = AudioMod.buildWavBlob || function () { return new Blob([], { type: "audio/wav" }); };
  var hasPostWakeCommandSpeech = AudioMod.hasPostWakeCommandSpeech || function () { return false; };
  var queryMicPermissionState = AudioMod.queryMicPermissionState || function () { return Promise.resolve("unknown"); };

  var tabId = "tab_" + Math.random().toString(36).slice(2, 10) + "_" + Date.now();
  var state = "off"; // off | starting | standby | paused | awake | listening | transcribing | dispatching | followup | live_handoff
  var sessionGen = 0, turnGen = 0;
  var config = {
    keyword: "旺财旺财", pinyin: "w àng c ái w àng c ái", mode: "live", sensitivity: "mid",
    reply_enabled: true, followup_enabled: false, followup_sec: 8, allow_cloud_escalate: false,
    cloud_direct_audio: false, auto_start: true, live_idle_timeout_sec: 90,
  };
  var configLoaded = false, saveSeq = 0, appliedSaveSeq = 0, saveQueue = Promise.resolve(true);
  var kwsStatus = { ok: false, ready: false, model: "", error: "" };
  var installCmd = "bash restart/engine/scripts/local_ai_stack.sh install-kws";
  var loopbackOk = true, loopbackReason = "", popoverOpen = false, escPushed = false, ttsEscPushed = false, peerPreempted = false, lastClaimTs = 0;
  var resumeAfterLive = false, restorePetAfterLive = false, customPetWelcome = "";
  var petMode = false, petAutoMinimizeNext = false, petDormantReady = false;
  var autoStartAttempted = false, autoStartDeferred = false, userStoppedManually = false;
  var startPromise = null, currentStartIsAuto = false, wsReadyReceived = false, wsConfigAligning = false;
  var petBubbleTimer = null, petBubbleText = "", petBubbleIsErr = false, petBubbleKind = "", petBubbleKeepMs = 0, petBubbleHover = false, petBubbleReply = false, petHeardText = "";
  var activeProbeId = "", lastProbePrompt = "", lastMissingKey = "", probeSilenceRetries = 0, probeStallCount = 0;
  var cloudFollowupActive = false, cloudClarifyActive = false, petPosHolder = { petPos: null }, stickyBarMsg = "", stickyBarKind = "";

  var ws = null;
  var capGraph = { audioCtx: null, micStream: null, micSource: null, captureNode: null, scriptNode: null, zeroGain: null, downsampler: null };
  var localSamplesTotal = 0, kwsSamplesSent = 0, wsEpoch = 0, kwsAckedEpoch = 0, lastResetSentAt = 0, epochDesyncMisses = 0, ringFrames = [], captureFrames = [];
  var captureStartAt = 0, captureSpeechSeen = false, captureLastSpeechAt = 0, captureMuteUntil = 0;
  var captureVoicedFirstAt = 0, captureLastVoicedSample = 0, earconExcludeUntil = 0, liveChimeExcludeUntil = 0, captureVoicedFrames = 0;
  var noiseFloorRms = 0.008, capturePeakRms = 0, recentRmsWin = [];
  var wakeLocalEndSample = 0, wakeHitArriveSample = 0, listeningFromFollowup = false, frozenCtx = null;
  var cooldownUntil = 0, ttsCooldownUntil = 0, prevTtsPlaying = false, ownTurnSpeaking = false, lastUiTtsPlaying = false;
  var epCtrl = EndpointMod && EndpointMod.createTurnController ? EndpointMod.createTurnController({ AudioMod: AudioMod }) : null;
  var transcribeAbort = null, dispatchAbort = null, activeStreamTurn = null, streamInterimText = "", streamInterimAt = 0, streamInterimChangedAt = 0;
  var splitTimer = null, listenTickTimer = null, followupTimer = null, followupWaitTimer = null;
  var noticeTimer = null, followupSecLeft = 0, dispatchTimer = null, avoidTimer = null;
  var liveWatchTimer = null, liveResumeTimer = null, retry4429Timer = null, retry4429Count = 0;
  var reconnectTimer = null, reconnectCount = 0, reconnecting = false;
  var waveRaf = 0, waveLevels = [], bc = null, obs = null, bound = false;

  function $(id) { return typeof document !== "undefined" ? document.getElementById(id) : null; }
  function esc(v) {
    if (root.DeskCore && root.DeskCore.esc) return root.DeskCore.esc(v);
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (ch) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]; });
  }
  function csrfToken() {
    if (root.DeskCore && typeof root.DeskCore.csrfToken === "function") { var ct = root.DeskCore.csrfToken(); if (ct) return ct; }
    if (typeof document === "undefined" || !document.querySelector) return "";
    var meta = document.querySelector('meta[name="ibkr-csrf"]');
    return meta ? String(meta.getAttribute("content") || "").trim() : "";
  }
  function csrfHeaders() { var h = { "Content-Type": "application/json" }; var t = csrfToken(); if (t) h["X-CSRF-Token"] = t; return h; }
  function refreshCsrf() { return (root.DeskAI && typeof root.DeskAI.refreshCsrfToken === "function") ? root.DeskAI.refreshCsrfToken() : Promise.resolve(""); }
  function isLoopbackOrigin() {
    if (root.isSecureContext === false) return false;
    var hn = String((root.location && root.location.hostname) || "").trim().toLowerCase();
    return hn === "127.0.0.1" || hn === "localhost" || hn === "::1" || hn === "[::1]";
  }

  function ensureOrderModalObserver() {
    if (obs || typeof MutationObserver !== "function") return;
    var m = $("otMask");
    if (!m) return;
    obs = new MutationObserver(syncAvoidance);
    obs.observe(m, { attributes: true, attributeFilter: ["class"] });
  }

  function isOrderModalOpen() {
    var m = $("otMask");
    if (m && !obs) ensureOrderModalObserver();
    return !!(m && m.classList && m.classList.contains("on"));
  }

  function isPendingConfirmOpen() {
    return !!(root.DeskAI && typeof root.DeskAI.hasPendingConfirm === "function" && root.DeskAI.hasPendingConfirm());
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
    if (isOrderModalOpen() || isPendingConfirmOpen() || isPttBusy() || isManualLiveBusy() || peerPreempted) return true;
    if (typeof document !== "undefined" && document.hidden === true) return true;
    return false;
  }

  function isAvoidanceActive() {
    var ttsNow = isTtsBusy();
    if (isExternalAvoidanceActive()) return true;
    if (!ownTurnSpeaking && ttsNow) return true;
    return false;
  }

  function stripLeadingWakePhrase(text, kw) {
    return typeof AudioMod.stripLeadingWakePhrase === "function"
      ? AudioMod.stripLeadingWakePhrase(text, kw || config.keyword)
      : String(text || "").trim();
  }

  function buildUiCtx() {
    return {
      state: state, config: config, kwsStatus: kwsStatus,
      remoteBlocked: !isLoopbackOrigin() || !loopbackOk, loopbackReason: loopbackReason,
      popoverOpen: popoverOpen, petMode: petMode, petDormantReady: petDormantReady,
      petBubbleText: petBubbleText, petBubbleIsErr: petBubbleIsErr, petBubbleKind: petBubbleKind,
      petHeardText: petHeardText, hasReplyBubble: petBubbleReply,
      ttsSpeaking: !!(ownTurnSpeaking && root.DeskAITts && root.DeskAITts.isPlaying && root.DeskAITts.isPlaying()),
      activeProbeId: activeProbeId, lastProbePrompt: lastProbePrompt,
      listeningFromFollowup: listeningFromFollowup, followupSecLeft: followupSecLeft,
      stickyBarMsg: stickyBarMsg, stickyBarKind: stickyBarKind,
      wsReadyReceived: wsReadyReceived, wsConfigAligning: wsConfigAligning,
      peerPreempted: peerPreempted, hasWs: !!ws, reconnecting: reconnecting,
      audioSuspended: !!(capGraph.audioCtx && capGraph.audioCtx.state === "suspended"),
      posHolder: petPosHolder,
    };
  }

  function clearProbeState() {
    activeProbeId = ""; lastProbePrompt = ""; lastMissingKey = "";
    probeSilenceRetries = 0; probeStallCount = 0; cloudFollowupActive = false; cloudClarifyActive = false;
    if (petBubbleKind === "probe") { petBubbleKind = ""; petBubbleText = ""; }
    if (root.DeskAI && typeof root.DeskAI.clearVoiceProbe === "function") {
      try { root.DeskAI.clearVoiceProbe(); } catch (_e) {}
    }
  }

  function clearBubbleMeta() {
    if (petBubbleTimer) { clearTimeout(petBubbleTimer); petBubbleTimer = null; }
    petHeardText = ""; petBubbleReply = false; petBubbleKeepMs = 0; petBubbleText = ""; petBubbleIsErr = false; petBubbleKind = "";
  }

  function armPetBubbleTimer(ms) {
    if (petBubbleTimer) { clearTimeout(petBubbleTimer); petBubbleTimer = null; }
    if (petBubbleText && ms && ms > 0 && !petBubbleHover) {
      petBubbleTimer = setTimeout(function () {
        clearBubbleMeta();
        if (typeof UiMod.renderPetUi === "function") UiMod.renderPetUi(buildUiCtx());
      }, ms);
    }
  }

  function showPetBubble(text, ms, isErr, opts) {
    var o = opts || {};
    if (!o.keepHeard) petHeardText = "";
    var clean = String(text || "").replace(/\s+/g, " ").trim();
    if (clean.length > 160) clean = clean.slice(0, 160) + "…";
    petBubbleText = clean; petBubbleReply = !!o.replyCard;
    petBubbleKind = isErr === "probe" ? "probe" : (isErr ? "err" : "");
    petBubbleIsErr = petBubbleKind === "err";
    petBubbleKeepMs = (clean && ms && ms > 0) ? ms : 0;
    if (typeof UiMod.renderPetUi === "function") UiMod.renderPetUi(buildUiCtx());
    armPetBubbleTimer(petBubbleKeepMs);
  }

  function popTtsEsc() {
    if (ttsEscPushed && root.DeskCore && root.DeskCore.popEsc) { ttsEscPushed = false; root.DeskCore.popEsc("ai-wake-tts"); }
  }

  function stopBubbleTts() {
    if (root.DeskAITts && typeof root.DeskAITts.stop === "function") { try { root.DeskAITts.stop(); } catch (_e) {} }
    popTtsEsc();
    ttsCooldownUntil = 0; prevTtsPlaying = false; ownTurnSpeaking = false; lastUiTtsPlaying = false;
    if (state === "dispatching" || state === "paused" || state === "followup") resumeStandby({ preserveBubble: true });
    else renderUi();
  }

  function enterDormantPetIfEligible(msg, force) {
    if (userStoppedManually || state !== "off") return false;
    if (!isLoopbackOrigin() || !loopbackOk) return false;
    if (!force && (!kwsStatus.ready || config.auto_start === false)) return false;
    var mask = $("ai-mask");
    if (mask && !mask.hidden) return false;
    if (typeof UiMod.ensureMountedDom === "function") UiMod.ensureMountedDom();
    petDormantReady = true; petMode = true;
    if (msg) showPetBubble(msg, reconnecting ? 0 : 3200, false);
    else if (typeof UiMod.renderPetUi === "function") UiMod.renderPetUi(buildUiCtx());
    return true;
  }

  function enterPetMode(welcomeMsg, ms) {
    if (state === "off") return false;
    if (typeof UiMod.ensureMountedDom === "function") UiMod.ensureMountedDom();
    closePopover(); petDormantReady = false; petMode = true;
    if (root.DeskAI && typeof root.DeskAI.setPetCollapsed === "function") root.DeskAI.setPetCollapsed(true, false);
    if (welcomeMsg) showPetBubble(welcomeMsg, ms != null ? ms : 2800, false);
    else if (typeof UiMod.renderPetUi === "function") UiMod.renderPetUi(buildUiCtx());
    return true;
  }

  function exitPetMode(openPanel) {
    petMode = false; petDormantReady = false; petBubbleHover = false; clearBubbleMeta();
    if (typeof UiMod.renderPetUi === "function") UiMod.renderPetUi(buildUiCtx());
    if (openPanel && root.DeskAI && typeof root.DeskAI.setPetCollapsed === "function") root.DeskAI.setPetCollapsed(false, false);
  }

  function onPanelOpened() { petAutoMinimizeNext = false; if (petMode) exitPetMode(false); }

  function summonPetStandby(onCollapse) {
    var AC = root.AudioContext || root.webkitAudioContext;
    if (!isLoopbackOrigin() || !loopbackOk || (kwsStatus.ok && !kwsStatus.ready) || !AC || !root.fetch || typeof root.WebSocket !== "function") return false;
    if (root.VoicePTT && root.VoicePTT.isActive && root.VoicePTT.isActive() && root.VoicePTT.finish) root.VoicePTT.finish("cancel");
    if (root.DeskAITts && root.DeskAITts.stop) { try { root.DeskAITts.stop(); } catch (_eTts) {} }
    if (typeof onCollapse === "function") { try { onCollapse(); } catch (_eCol) {} }
    if (root.DeskAI && root.DeskAI.isLiveOn && root.DeskAI.isLiveOn() && root.DeskAI.stopGeminiLive) {
      userStoppedManually = false; peerPreempted = false;
      root.DeskAI.stopGeminiLive(null, { switchToWake: true });
      return true;
    }
    clearBarNotice(); closePopover(); userStoppedManually = false; autoStartDeferred = false;
    if (reconnectTimer) { clearTimeout(reconnectTimer); reconnectTimer = null; reconnecting = false; reconnectCount = 0; }
    if (typeof UiMod.ensureMountedDom === "function") UiMod.ensureMountedDom();
    var welcomeMsg = "旺财待命中 · 喊「" + (config.keyword || "旺财旺财") + "」或点我展开";
    if (state === "off" || state === "live_handoff" || (state === "paused" && !ws)) {
      if (state !== "off") stop();
      peerPreempted = false; petDormantReady = false; petMode = true; petAutoMinimizeNext = true; customPetWelcome = welcomeMsg;
      if (root.DeskAI && typeof root.DeskAI.setPetCollapsed === "function") root.DeskAI.setPetCollapsed(true, false);
      start();
      if (state === "off") { petMode = false; renderUi(); return false; }
      if (state === "starting") showPetBubble("正在唤醒旺财待命…", 2400, false);
      return true;
    }
    if (capGraph.audioCtx && capGraph.audioCtx.state === "suspended" && typeof capGraph.audioCtx.resume === "function") {
      capGraph.audioCtx.resume().then(function () { renderUi(); }).catch(function () {});
    }
    if (state === "starting") {
      petMode = true; petDormantReady = false; petAutoMinimizeNext = true; customPetWelcome = welcomeMsg;
      if (root.DeskAI && typeof root.DeskAI.setPetCollapsed === "function") root.DeskAI.setPetCollapsed(true, false);
      showPetBubble("正在唤醒旺财待命…", 2400, false);
      return true;
    }
    if (state === "followup" || state === "awake" || state === "listening") resumeStandby();
    else if (state === "paused" && ws) syncAvoidance();
    enterPetMode(welcomeMsg, 2600);
    return true;
  }

  function clearBarNotice() { stickyBarMsg = ""; stickyBarKind = ""; }

  function renderUi(barMsg, barKind) {
    if (typeof barMsg === "string" && barMsg) { stickyBarMsg = String(barMsg); stickyBarKind = barKind || (state === "off" ? "err" : ""); }
    if (typeof UiMod.renderUi === "function") UiMod.renderUi(buildUiCtx(), barMsg, barKind);
  }

  function clearTimers() {
    if (splitTimer) { clearTimeout(splitTimer); splitTimer = null; }
    if (listenTickTimer) { clearInterval(listenTickTimer); listenTickTimer = null; }
    if (followupTimer) { clearInterval(followupTimer); followupTimer = null; }
    if (followupWaitTimer) { clearTimeout(followupWaitTimer); followupWaitTimer = null; }
    if (noticeTimer) { clearTimeout(noticeTimer); noticeTimer = null; }
    if (dispatchTimer) { clearTimeout(dispatchTimer); dispatchTimer = null; }
    if (waveRaf && typeof root.cancelAnimationFrame === "function") { root.cancelAnimationFrame(waveRaf); waveRaf = 0; }
  }

  var replyPlayer = typeof AudioMod.createReplyPlayer === "function"
    ? AudioMod.createReplyPlayer({
        isReplyEnabled: function () { return !!config.reply_enabled; },
        getCsrf: csrfToken, refreshCsrf: refreshCsrf,
        getAudioCtx: function () { return capGraph.audioCtx; },
        setMuteUntil: function (ts) { captureMuteUntil = ts; },
        echoGuardMs: ECHO_GUARD_MS,
      })
    : { prewarm: function () {}, play: function (cb) { if (AudioMod.playChime) AudioMod.playChime("wake", capGraph.audioCtx); if (cb) cb(); } };

  var audioUnlock = typeof AudioMod.createAudioUnlock === "function"
    ? AudioMod.createAudioUnlock({
        getAudioCtx: function () { return capGraph.audioCtx; },
        onUnlocked: function () {
          renderUi();
          if (petMode && state === "standby") showPetBubble("旺财待命中 · 喊「" + config.keyword + "」", 2200, false);
        },
      })
    : { bind: function () {}, unbind: function () {} };

  function closeWakeWsOnly() {
    if (ws) {
      try { ws.onopen = ws.onmessage = ws.onerror = ws.onclose = null; ws.close(); } catch (_e) {}
      ws = null;
    }
  }

  function releaseAudioOnly() {
    audioUnlock.unbind();
    livePreBuf.stopCapturing();
    if (typeof AudioMod.releaseCaptureGraph === "function") AudioMod.releaseCaptureGraph(capGraph);
  }

  function releaseAudioAndWs() {
    closeWakeWsOnly();
    releaseAudioOnly();
  }

  var livePreBuf = AudioMod.createLivePreBuffer({ maxFrames: MAX_LIVE_PRE_FRAMES, releaseAudioAndWs: releaseAudioAndWs });

  function isCaptureGenAlive(gen) {
    return gen === sessionGen || (livePreBuf.isCapturing() && state === "live_handoff" && gen === livePreBuf.getCaptureGen());
  }

  function abortInFlight() {
    if (epCtrl) epCtrl.cancel();
    if (activeStreamTurn) { try { activeStreamTurn.cancel(); } catch (_eS) {} activeStreamTurn = null; }
    streamInterimText = ""; streamInterimAt = 0;
    if (transcribeAbort) { try { transcribeAbort.abort(); } catch (_e) {} transcribeAbort = null; }
    if (dispatchAbort) { try { dispatchAbort.abort(); } catch (_e2) {} dispatchAbort = null; }
  }

  function effectiveVadRms() { return AudioMod.computeDynamicVadRms ? AudioMod.computeDynamicVadRms(VAD_SPEECH_RMS, noiseFloorRms, 0) : Math.max(VAD_SPEECH_RMS, Math.min(0.065, noiseFloorRms * 2.35)); }
  function sendKwsReset() {
    kwsSamplesSent = 0; ringFrames = [];
    if (ws && ws.readyState === 1) { wsEpoch += 1; lastResetSentAt = Date.now(); try { ws.send(JSON.stringify({ type: "reset", epoch: wsEpoch })); } catch (_e) {} }
  }

  function drawListenWave() {
    if (state !== "listening") return;
    if (typeof UiMod.drawListenWave === "function" && UiMod.drawListenWave(waveLevels, captureStartAt)) {
      if (typeof root.requestAnimationFrame === "function") waveRaf = root.requestAnimationFrame(drawListenWave);
    }
  }

  function scheduleFollowupAfterTts(myTurnGen, forProbe) {
    if (myTurnGen !== turnGen || state === "off" || isExternalAvoidanceActive() || isOrderModalOpen()) {
      ownTurnSpeaking = false; popTtsEsc();
      syncAvoidance();
      return;
    }
    if (isTtsBusy()) {
      followupWaitTimer = setTimeout(function () { scheduleFollowupAfterTts(myTurnGen, forProbe); }, 80);
      return;
    }
    followupWaitTimer = null;
    ownTurnSpeaking = false; popTtsEsc();
    if (!forProbe && !config.followup_enabled) {
      resumeStandby({ preserveBubble: !!petBubbleText });
      return;
    }
    enterFollowup(myTurnGen, forProbe);
  }

  function resumeStandby(opts) {
    var preserve = !!(opts && opts.preserveBubble);
    turnGen += 1; ownTurnSpeaking = false; popTtsEsc(); clearProbeState(); clearTimers(); abortInFlight(); captureFrames = [];
    if (!preserve) clearBubbleMeta();
    if (state === "off") return;
    if (isAvoidanceActive()) { state = "paused"; renderUi(); return; }
    state = "standby"; sendKwsReset(); renderUi();
  }

  function handleProbeSilenceOrEmpty(myTurnGen) {
    if (myTurnGen !== turnGen || state === "off") return;
    if (isExternalAvoidanceActive() || isOrderModalOpen()) { ownTurnSpeaking = false; clearProbeState(); syncAvoidance(); return; }
    if ((activeProbeId || cloudClarifyActive) && probeSilenceRetries < 1) {
      probeSilenceRetries += 1; clearTimers();
      var retryTxt = "还在听，" + (lastProbePrompt || "请补充参数");
      state = "dispatching"; ownTurnSpeaking = true;
      if (petMode) showPetBubble(retryTxt, 0, "probe");
      renderUi(retryTxt);
      var afterSpeak = function () { scheduleFollowupAfterTts(myTurnGen, true); };
      if (config.reply_enabled && root.DeskAITts && typeof root.DeskAITts.speak === "function") {
        root.DeskAITts.speak(retryTxt, { auto: true, bypassAiAuto: true, provider: "local-fast", headers: csrfHeaders, refreshCsrf: refreshCsrf, onDone: afterSpeak });
      } else {
        if (AudioMod.playChime) AudioMod.playChime("wake", capGraph.audioCtx);
        captureMuteUntil = Date.now() + ECHO_GUARD_MS; afterSpeak();
      }
      return;
    }
    var wasPet = !!petMode; resumeStandby();
    if (wasPet) showPetBubble("未收到补充，已返回待命", 2600, false);
  }

  function denyVoiceLive() { var m = "当前已关闭云端原声或为纯本地模式，无法语音开启实时通话"; resumeStandby({ preserveBubble: true }); renderUi(m, "warn"); if (petMode) showPetBubble(m, 3200, true); }
  function useCloudDirectAudio(forLive) {
    if (forLive ? (!configLoaded || config.cloud_direct_audio !== true) : config.cloud_direct_audio !== true) return false;
    var p = (root.DeskAI && typeof root.DeskAI.getActiveProvider === "function") ? String(root.DeskAI.getActiveProvider() || "") : "";
    if (p === "local-fast" || p === "local-llm" || p.indexOf("local:") === 0) return false;
    return !(root.DeskAI && typeof root.DeskAI.canUseCloudDirectAudio === "function" && !root.DeskAI.canUseCloudDirectAudio(true));
  }

  function enterFollowup(myTurnGen, forceForProbe) {
    var forProbe = !!(forceForProbe || activeProbeId || cloudClarifyActive);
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
      if (followupSecLeft <= 0) { if (activeProbeId || cloudClarifyActive) handleProbeSilenceOrEmpty(myTurnGen); else resumeStandby(); }
      else renderUi();
    }, 1000);
  }

  function beginListening(myTurnGen, preFrames, fromFollowup, immediateVoiced) {
    if (myTurnGen !== turnGen || isAvoidanceActive()) { syncAvoidance(); return; }
    clearTimers(); if (epCtrl) epCtrl.reset(); popTtsEsc(); clearBubbleMeta();
    state = "listening"; listeningFromFollowup = !!fromFollowup;
    captureFrames = Array.isArray(preFrames) ? preFrames.slice() : [];
    captureStartAt = Date.now(); captureVoicedFirstAt = 0; captureLastVoicedSample = 0; earconExcludeUntil = 0; captureVoicedFrames = 0; capturePeakRms = 0; recentRmsWin = [];
    var initVoiced = false, baseVad = effectiveVadRms();
    if (fromFollowup || immediateVoiced) {
      for (var fi = 0; fi < captureFrames.length; fi++) {
        var cf = captureFrames[fi];
        if (cf && cf.rms > capturePeakRms) capturePeakRms = cf.rms;
        if (cf && cf.rms >= baseVad) { captureVoicedFrames += 1; if (!captureVoicedFirstAt) captureVoicedFirstAt = captureStartAt; captureLastVoicedSample = Math.max(captureLastVoicedSample, Number(cf.localEnd) || 0); }
      }
      initVoiced = !!fromFollowup || captureVoicedFrames >= 4;
    }
    captureSpeechSeen = initVoiced; captureLastSpeechAt = captureStartAt; waveLevels = [];
    streamInterimText = ""; streamInterimAt = 0; streamInterimChangedAt = 0;
    if (activeStreamTurn) { try { activeStreamTurn.cancel(); } catch (_eSt) {} activeStreamTurn = null; }
    if (useCloudDirectAudio() && root.DeskAIVoiceStream && root.DeskAIVoiceStream.isAvailable && root.DeskAIVoiceStream.isAvailable()) {
      var stCtx = frozenCtx || (root.DeskAI && root.DeskAI.currentContext ? root.DeskAI.currentContext() : { page: "positions", symbol: "" });
      activeStreamTurn = root.DeskAIVoiceStream.beginTurn({
        mode: "dispatch", context: stCtx, readOnly: !!(fromFollowup && !activeProbeId && !cloudClarifyActive), probeId: activeProbeId,
        onInterim: function (txt) { if (myTurnGen === turnGen && state === "listening" && txt) { var nI = Date.now(); if (String(txt).trim() !== String(streamInterimText || "").trim()) streamInterimChangedAt = nI; streamInterimText = txt; streamInterimAt = nI; petHeardText = txt; renderUi(); } },
        onHeard: function (ht) { if (myTurnGen === turnGen && ht) { petHeardText = ht; renderUi(); } },
      });
      if (activeStreamTurn) { for (var si = 0; si < captureFrames.length; si++) { if (captureFrames[si] && captureFrames[si].int16) activeStreamTurn.pushPcm(captureFrames[si].int16); } }
    }
    renderUi();
    if (typeof root.requestAnimationFrame === "function") waveRaf = root.requestAnimationFrame(drawListenWave);

    listenTickTimer = setInterval(function () {
      if (myTurnGen !== turnGen || state !== "listening") return;
      if (isAvoidanceActive()) { syncAvoidance(); return; }
      var now = Date.now();
      if (now < captureMuteUntil) { captureStartAt = now; captureLastSpeechAt = now; return; }
      if (!captureSpeechSeen && (now - captureStartAt) >= NO_SPEECH_TIMEOUT_MS) { if (activeProbeId || cloudClarifyActive) handleProbeSilenceOrEmpty(myTurnGen); else resumeStandby(); return; }
      if (captureSpeechSeen) {
        var directMode = useCloudDirectAudio();
        if (epCtrl && !directMode) {
          epCtrl.maybeTriggerSnapshot({
            turnGen: myTurnGen, frames: captureFrames, speechSeen: captureSpeechSeen,
            startAt: captureStartAt, now: now, lastVoicedSample: captureLastVoicedSample,
            keyword: config.keyword, getCsrf: csrfToken, refreshCsrf: refreshCsrf,
            isCancelled: function () { return myTurnGen !== turnGen || state !== "listening" || isAvoidanceActive(); },
            onDraft: function (clean) { if (myTurnGen === turnGen && state === "listening" && clean) { petHeardText = clean; renderUi(); } },
          });
        }
        var hasStreamDraft = !!(directMode && activeStreamTurn && streamInterimText);
        var silMs = ((!directMode || hasStreamDraft) && EndpointMod) ? EndpointMod.computeSilenceThresholdMs({
          draftText: hasStreamDraft ? streamInterimText : (epCtrl ? epCtrl.getDraftClean() : ""),
          draftFresh: hasStreamDraft ? ((now - streamInterimAt) < 2600) : (epCtrl ? epCtrl.isDraftFresh(captureLastVoicedSample) : false),
          voicedDurationMs: captureVoicedFirstAt ? Math.max(0, captureLastSpeechAt - captureVoicedFirstAt) : 0,
        }) : DEFAULT_SILENCE_MS;
        if (hasStreamDraft && root.DeskAIVoiceStream && root.DeskAIVoiceStream.isCorrectionCue && root.DeskAIVoiceStream.isCorrectionCue(streamInterimText)) silMs = Math.max(silMs, (EndpointMod && EndpointMod.DANGLING_SILENCE_MS) || 2200);
        var stagnant = !!(AudioMod.isInterimStagnant && AudioMod.isInterimStagnant({ hasDraft: hasStreamDraft, changedAt: streamInterimChangedAt, lastSpeechAt: captureLastSpeechAt, now: now, startAt: captureStartAt, recentRms: recentRmsWin, effVad: effectiveVadRms(), peakRms: capturePeakRms, silMs: silMs }));
        if ((now - captureLastSpeechAt) >= silMs || stagnant || (now - captureStartAt) >= MAX_LISTEN_MS) { transcribeAndDispatch(myTurnGen); return; }
      }
    }, 120);
  }

  function transcribeAndDispatch(myTurnGen) {
    if (myTurnGen !== turnGen || isAvoidanceActive()) { syncAvoidance(); return; }
    clearTimers();
    var framesCopy = captureFrames.slice();
    captureFrames = [];
    if (!framesCopy.length) { resumeStandby(); return; }
    state = "transcribing";
    renderUi();
    var f0 = framesCopy[0] ? Number(framesCopy[0].localStart) || 0 : 0;
    var fEnd = framesCopy[framesCopy.length - 1] ? Number(framesCopy[framesCopy.length - 1].localEnd) || 0 : 0;
    var reusedRaw = epCtrl ? epCtrl.canReuseAsFinal({ activeProbeId: activeProbeId, turnFirstSample: f0, turnEndSample: fEnd, lastVoicedSample: captureLastVoicedSample }) : "";
    if (epCtrl) epCtrl.cancel();
    var snapCtx = frozenCtx || (root.DeskAI && root.DeskAI.currentContext ? root.DeskAI.currentContext() : { page: "positions", symbol: "" });
    var wasFollowup = listeningFromFollowup;
    var stTurn = activeStreamTurn; activeStreamTurn = null; streamInterimText = ""; streamInterimAt = 0;
    function finishCloudTurn(outcome) {
      if (dispatchTimer) { clearTimeout(dispatchTimer); dispatchTimer = null; } dispatchAbort = null;
      if (state === "live_handoff" || isManualLiveBusy()) return;
      if (myTurnGen !== turnGen || isExternalAvoidanceActive() || isOrderModalOpen()) { ownTurnSpeaking = false; popTtsEsc(); if (isOrderModalOpen() || isPendingConfirmOpen()) clearProbeState(); syncAvoidance(); return; }
      if (outcome && outcome.voiceCtrl === "empty") { if (activeProbeId || cloudClarifyActive) handleProbeSilenceOrEmpty(myTurnGen); else resumeStandby(); return; }
      if (outcome && outcome.voiceCtrl === "stop") { if (AudioMod.playChime) AudioMod.playChime("stop", capGraph.audioCtx); resumeStandby(); return; }
      if (outcome && outcome.ok && outcome.needClarify) { activeProbeId = String(outcome.probeId || ""); cloudClarifyActive = !activeProbeId; probeSilenceRetries = 0; lastProbePrompt = String(outcome.reply || "请补充参数"); if (petMode) showPetBubble(lastProbePrompt, 0, "probe", { keepHeard: true }); scheduleFollowupAfterTts(myTurnGen, true); return; }
      if (outcome && outcome.ok && !outcome.hasModal) { clearProbeState(); if (petMode && outcome.reply && !outcome.panelExpanded) showPetBubble(outcome.reply, 6000, false, { keepHeard: true, replyCard: true }); scheduleFollowupAfterTts(myTurnGen, false); return; }
      var errMsg = (outcome && !outcome.ok && outcome.error) ? outcome.error : "", wasPetE = !!petMode;
      ownTurnSpeaking = false; popTtsEsc(); resumeStandby(); if (wasPetE && errMsg) showPetBubble(errMsg, 4800, true, { keepHeard: true });
    }
    function fallbackCloudAudio() {
      return AudioMod.pcmFramesToWavAudio(framesCopy).then(function (audioObj) {
        if (!audioObj || !audioObj.data || myTurnGen !== turnGen || isAvoidanceActive()) { if (myTurnGen === turnGen) resumeStandby(); return; }
        var curCtx0 = root.DeskAI.currentContext ? root.DeskAI.currentContext() : null;
        if (snapCtx && snapCtx.symbol && curCtx0 && curCtx0.symbol && curCtx0.symbol !== snapCtx.symbol) { renderUi("页面标的已切换，已取消旧语音指令"); noticeTimer = setTimeout(function () { noticeTimer = null; if (myTurnGen === turnGen) resumeStandby(); }, 1200); return; }
        state = "dispatching"; ownTurnSpeaking = true; lastUiTtsPlaying = false; dispatchAbort = typeof root.AbortController === "function" ? new root.AbortController() : null; renderUi();
        var dStart = Date.now();
        (function armCloudWd() { dispatchTimer = setTimeout(function () { dispatchTimer = null; if (myTurnGen !== turnGen || state !== "dispatching") return; if (((root.DeskAI && root.DeskAI.isBusy && root.DeskAI.isBusy()) || isTtsBusy()) && (Date.now() - dStart) < DISPATCH_MAX_MS) { armCloudWd(); return; } resumeStandby(); }, DISPATCH_STEP_MS); })();
        root.DeskAI.sendVoiceAudio(audioObj, snapCtx, {
          quietLocal: !!petMode, forceSpeakClarify: !!config.reply_enabled, readOnly: !!(wasFollowup && !cloudClarifyActive), signal: dispatchAbort ? dispatchAbort.signal : undefined,
          onHeard: function (ht) { if (myTurnGen === turnGen && ht) { petHeardText = ht; renderUi(); } },
          onStreamDelta: function (md) { if (myTurnGen === turnGen && petMode && md) showPetBubble(md, 0, false, { keepHeard: true, replyCard: true }); },
          onTurnDone: finishCloudTurn,
        });
      }).catch(function () { if (myTurnGen === turnGen) { ownTurnSpeaking = false; popTtsEsc(); resumeStandby(); } });
    }
    if (useCloudDirectAudio() && root.DeskAI && typeof root.DeskAI.sendVoiceAudio === "function" && typeof AudioMod.pcmFramesToWavAudio === "function") {
      if (stTurn && stTurn.isAlive()) {
        return stTurn.commit({ context: snapCtx, readOnly: !!(wasFollowup && !activeProbeId && !cloudClarifyActive), probeId: activeProbeId, allowCloudEscalate: !(wasFollowup && !activeProbeId && !cloudClarifyActive) }).then(function (wsRes) {
          if (myTurnGen !== turnGen || isAvoidanceActive()) return;
          if (!wsRes || !wsRes.viaWs) {
            if (wsRes && (wsRes.cancelled || wsRes.authDenied)) { if (wsRes.authDenied) finishCloudTurn({ ok: false, error: "云端语音授权已关闭，已中止本次上传" }); return; }
            if (wsRes && wsRes.commitSent) { finishCloudTurn({ ok: false, error: isTradeUtteranceBlockedInFollowup(String((wsRes && wsRes.heard) || petHeardText || "")) ? "语音指令响应超时（未自动发单），请核对是否已弹出预览窗后再试" : "语音识别响应超时，请重说" }); return; }
            return fallbackCloudAudio();
          }
          if (wsRes.type === "error") { finishCloudTurn({ ok: false, error: wsRes.error || "语音指令已被安全拦截" }); return; }
          if (wsRes.heard) { petHeardText = wsRes.heard; renderUi(); }
          if (wsRes.voice_ctrl === "empty") { finishCloudTurn({ voiceCtrl: "empty" }); return; }
          if (wsRes.voice_ctrl === "stop") { finishCloudTurn({ voiceCtrl: "stop" }); return; }
          if (wsRes.ui_action && wsRes.ui_action.live_dialog === "start") { if (!useCloudDirectAudio(true)) denyVoiceLive(); else handoffToGeminiLive({ fromVoicePhrase: true }); return; }
          state = "dispatching"; ownTurnSpeaking = true; lastUiTtsPlaying = false; renderUi();
          if (wsRes.type === "escalate_cloud" && wsRes.text && typeof root.DeskAI.sendPrompt === "function") {
            root.DeskAI.sendPrompt(wsRes.text, true, { bypassLocalFast: true, ignorePendingImages: true, skipClearInput: true, quietBubble: !!petMode, context: snapCtx, onStreamDelta: function (md) { if (myTurnGen === turnGen && petMode && md) showPetBubble(md, 0, false, { keepHeard: true, replyCard: true }); }, onTurnDone: finishCloudTurn });
            return;
          }
          if (wsRes.type === "fast_done" && wsRes.result && typeof root.DeskAI.applyFastVoiceDispatch === "function") {
            root.DeskAI.applyFastVoiceDispatch(wsRes.heard || petHeardText, wsRes.result, snapCtx, { quietLocal: !!petMode, forceSpeakClarify: !!config.reply_enabled, readOnly: !!(wasFollowup && !activeProbeId), skipClearInput: true, onTurnDone: finishCloudTurn });
            return;
          }
          return fallbackCloudAudio();
        });
      }
      return fallbackCloudAudio();
    }
    var trPromise = reusedRaw
      ? Promise.resolve({ ok: true, text: reusedRaw, cached: true })
      : AudioMod.uploadLocalTranscribe(buildWavBlob(framesCopy.map(function (f) { return f.int16; })), {
          isCancelled: function () { return myTurnGen !== turnGen || isAvoidanceActive(); },
          onAbortCtrl: function (ctrl) { transcribeAbort = ctrl; },
          getCsrf: csrfToken, refreshCsrf: refreshCsrf,
        });

    return trPromise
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
            if (activeProbeId) { handleProbeSilenceOrEmpty(myTurnGen); }
            else { replyPlayer.play(); beginListening(myTurnGen, [], wasFollowup, false); }
            return;
          }
          petHeardText = cleanText;
          if (isStopPhrase(cleanText)) {
            if (AudioMod.playChime) AudioMod.playChime("stop", capGraph.audioCtx);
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
            if (!useCloudDirectAudio(true)) { denyVoiceLive(); return; }
            if (!handoffToGeminiLive({ fromVoicePhrase: true })) resumeStandby({ preserveBubble: !!petMode });
            return;
          }
          var isProbing = !!activeProbeId;
          if (wasFollowup && !isProbing && isTradeUtteranceBlockedInFollowup(cleanText)) {
            renderUi("涉及下单或改撤，请重新喊「" + config.keyword + "」确认");
            noticeTimer = setTimeout(function () { noticeTimer = null; if (myTurnGen === turnGen) resumeStandby(); }, 2000);
            return;
          }
          if (!root.DeskAI || typeof root.DeskAI.sendVoiceCommand !== "function") { resumeStandby(); return; }
          state = "dispatching"; ownTurnSpeaking = true; lastUiTtsPlaying = false;
          dispatchAbort = typeof root.AbortController === "function" ? new root.AbortController() : null;
          renderUi();
          var dispatchStartedAt = Date.now();
          function armDispatchWatchdog() {
            dispatchTimer = setTimeout(function () {
              dispatchTimer = null;
              if (myTurnGen !== turnGen || state !== "dispatching") return;
              var aiStillBusy = !!(root.DeskAI && typeof root.DeskAI.isBusy === "function" && root.DeskAI.isBusy());
              if ((aiStillBusy || isTtsBusy()) && (Date.now() - dispatchStartedAt) < DISPATCH_MAX_MS) { armDispatchWatchdog(); return; }
              resumeStandby();
            }, DISPATCH_STEP_MS);
          }
          armDispatchWatchdog();
          var curProv = (root.DeskAI && typeof root.DeskAI.getActiveProvider === "function") ? String(root.DeskAI.getActiveProvider() || "") : "";
          var baseAllowEsc = curProv ? (curProv !== "local-fast" && curProv !== "local-llm") : !!config.allow_cloud_escalate;
          var allowEsc = isProbing ? false : (!wasFollowup && baseAllowEsc);
          root.DeskAI.sendVoiceCommand(cleanText, snapCtx, {
            allowCloudEscalate: allowEsc, requireBackendEscalate: true, readOnly: !!(wasFollowup && !isProbing),
            interactiveProbe: true, probeId: activeProbeId, cloudFollowup: false,
            forceSpeakClarify: !!config.reply_enabled, quietLocal: !!petMode, skipClearInput: true,
            signal: dispatchAbort ? dispatchAbort.signal : undefined,
            isStale: function () { return myTurnGen !== turnGen || state === "off" || state === "paused"; },
            onStreamDelta: function (md) {
              if (petMode && myTurnGen === turnGen && state === "dispatching" && md) showPetBubble(md, 0, false, { keepHeard: true, replyCard: true });
            },
            onTurnDone: function (outcome) {
              if (dispatchTimer) { clearTimeout(dispatchTimer); dispatchTimer = null; }
              dispatchAbort = null;
              if (myTurnGen !== turnGen || isExternalAvoidanceActive() || isOrderModalOpen()) { ownTurnSpeaking = false; popTtsEsc(); if (isOrderModalOpen() || isPendingConfirmOpen()) clearProbeState(); syncAvoidance(); return; }
              if (outcome && outcome.ok && outcome.needClarify && outcome.probeId) {
                var missKey = Array.isArray(outcome.missingSlots) ? outcome.missingSlots.join(",") : "";
                if (activeProbeId && missKey && missKey === lastMissingKey) {
                  probeStallCount += 1;
                  if (probeStallCount > 2) { var wasPetStall = !!petMode; resumeStandby(); if (wasPetStall) showPetBubble("多次未识别到有效参数，已返回待命", 3200, true); return; }
                } else { probeSilenceRetries = 0; probeStallCount = 0; lastMissingKey = missKey; }
                activeProbeId = String(outcome.probeId); lastProbePrompt = String(outcome.reply || "请补充参数");
                if (petMode) showPetBubble(lastProbePrompt, 0, "probe", { keepHeard: true });
                scheduleFollowupAfterTts(myTurnGen, true); return;
              }
              if (outcome && outcome.cancelled) { var cancelMsg = outcome.reply || "已取消本次指令", wasPetCancel = !!petMode; resumeStandby(); if (wasPetCancel) showPetBubble(cancelMsg, 2400, false); return; }
              if (outcome && outcome.ok && !outcome.hasModal) { activeProbeId = ""; lastProbePrompt = ""; lastMissingKey = ""; probeSilenceRetries = 0; probeStallCount = 0; if (petMode && outcome.reply && !outcome.panelExpanded) showPetBubble(outcome.reply, 6000, false, { keepHeard: true, replyCard: true }); scheduleFollowupAfterTts(myTurnGen, false); return; }
              var errTxt = (outcome && !outcome.ok && outcome.error) ? outcome.error : "", wasPetErr = !!petMode;
              ownTurnSpeaking = false; popTtsEsc(); resumeStandby(); if (wasPetErr && errTxt) showPetBubble(errTxt, 4800, true, { keepHeard: true });
            },
          });
      })
      .catch(function (err) {
        transcribeAbort = null;
        if (myTurnGen !== turnGen || (state !== "transcribing" && state !== "dispatching")) return;
        var wasAbort = !!(err && err.name === "AbortError"), wasPet = !!petMode;
        ownTurnSpeaking = false; popTtsEsc();
        resumeStandby();
        if (!wasAbort) {
          renderUi("本机语音转写失败，请稍后重试", "warn");
          if (wasPet) showPetBubble("语音转写失败，请重试", 3200, true);
        }
      });
  }

  function handoffToGeminiLive(opts) {
    if (!root.DeskAI || typeof root.DeskAI.startGeminiLive !== "function") return false;
    if (typeof root.DeskAI.isLiveOn === "function" && root.DeskAI.isLiveOn()) return true;
    var o = opts || {};
    if ((o.fromWakeHit || o.fromVoicePhrase) && !useCloudDirectAudio(true)) {
      var blkMsg = "当前已关闭云端原声或为纯本地模式，无法语音开启实时通话";
      renderUi(blkMsg, "warn"); if (petMode) showPetBubble(blkMsg, 3200, true); return false;
    }
    var keepCapture = !!(o.fromWakeHit && (capGraph.micStream || capGraph.captureNode || capGraph.scriptNode));
    var prevCaptureGen = sessionGen;
    clearProbeState(); restorePetAfterLive = true; sessionGen += 1; turnGen += 1; ownTurnSpeaking = false;
    clearTimers(); if (liveResumeTimer) { clearTimeout(liveResumeTimer); liveResumeTimer = null; } abortInFlight();
    if (keepCapture) {
      closeWakeWsOnly(); captureMuteUntil = 0; liveChimeExcludeUntil = 0;
      if (!o.skipWakeChime && AudioMod.playChime && AudioMod.playChime("wake", capGraph.audioCtx)) liveChimeExcludeUntil = Date.now() + 360;
      var myPreGen = sessionGen, seed = Array.isArray(o.preFrames) ? o.preFrames : [];
      livePreBuf.startCapture(prevCaptureGen, seed, function () { if (myPreGen === sessionGen && livePreBuf.isCapturing()) releaseAudioOnly(); });
    } else {
      if (o.fromWakeHit && !o.skipWakeChime && AudioMod.playChime) AudioMod.playChime("wake", capGraph.audioCtx);
      livePreBuf.clear(true);
    }
    resumeAfterLive = true;
    if (petMode) exitPetMode(true);
    else if (typeof root.DeskAI.setPetCollapsed === "function") root.DeskAI.setPetCollapsed(false, false);
    state = "live_handoff";
    renderUi();
    root.DeskAI.startGeminiLive();
    var liveStartedSeen = false, startAt = Date.now();
    if (liveWatchTimer) clearInterval(liveWatchTimer);
    liveWatchTimer = setInterval(function () {
      var on = !!(root.DeskAI && root.DeskAI.isLiveOn && root.DeskAI.isLiveOn());
      if (on) liveStartedSeen = true;
      if ((!on && liveStartedSeen) || (!on && Date.now() - startAt > 3000)) {
        clearInterval(liveWatchTimer); liveWatchTimer = null;
        resumeFromLive({ switchToWake: false });
      }
    }, 300);
    return true;
  }

  function resumeFromLive(opts) {
    var o = opts || {};
    var canStartWake = isLoopbackOrigin() && loopbackOk && kwsStatus.ready;
    var forceWakePet = !!(o.switchToWake || (o.manualHangup && !userStoppedManually && (resumeAfterLive || state !== "off" || petDormantReady || canStartWake)));
    var delayMs = Math.max(0, Number(o.cooldownMs) || 0);
    var welcomeMsg = (o.reason === "idle") ? "静音超时 · 旺财待命中" : "已挂断实时对话 · 旺财待命中";
    if (liveWatchTimer) { clearInterval(liveWatchTimer); liveWatchTimer = null; }
    if (liveResumeTimer) { clearTimeout(liveResumeTimer); liveResumeTimer = null; }
    livePreBuf.clear(state === "live_handoff");
    cooldownUntil = Date.now() + 900; captureMuteUntil = Date.now() + Math.max(450, delayMs + 250);

    function launchWakeStart() {
      if (delayMs > 0) {
        if (root.DeskAI && typeof root.DeskAI.setPetCollapsed === "function") root.DeskAI.setPetCollapsed(true, false);
        enterDormantPetIfEligible(welcomeMsg, true);
        var expectedGen = sessionGen;
        liveResumeTimer = setTimeout(function () {
          liveResumeTimer = null;
          if (expectedGen === sessionGen && state === "off" && !userStoppedManually) {
            petAutoMinimizeNext = true; customPetWelcome = welcomeMsg;
            start(false, { resumeLive: true });
          }
        }, delayMs);
      } else {
        start(false, { resumeLive: true });
      }
    }

    if (forceWakePet) {
      resumeAfterLive = false; closePopover();
      if (AudioMod.playChime) AudioMod.playChime("stop", capGraph.audioCtx);
      if (state === "paused" && ws) { syncAvoidance(); enterPetMode(welcomeMsg, 2800); return true; }
      if (state === "live_handoff" || state === "off" || (state === "paused" && !ws)) {
        if (!isLoopbackOrigin()) return false;
        state = "off"; peerPreempted = false; petAutoMinimizeNext = true; customPetWelcome = welcomeMsg;
        launchWakeStart(); return true;
      }
      if (!petMode) enterPetMode(welcomeMsg, 2800);
      return true;
    }
    if (resumeAfterLive && state === "live_handoff") {
      resumeAfterLive = false;
      if (restorePetAfterLive && AudioMod.playChime) AudioMod.playChime("stop", capGraph.audioCtx);
      state = "off"; petAutoMinimizeNext = !!restorePetAfterLive;
      customPetWelcome = restorePetAfterLive ? welcomeMsg : "";
      launchWakeStart(); return true;
    }
    return false;
  }

  function handleWakeHit(ev) {
    if (state !== "standby" || isAvoidanceActive() || Date.now() < cooldownUntil) return;
    if (ev && typeof ev.epoch === "number" && ev.epoch !== wsEpoch) {
      if (kwsAckedEpoch !== wsEpoch && lastResetSentAt > 0 && (Date.now() - lastResetSentAt) > 1200) {
        epochDesyncMisses += 1;
        if (epochDesyncMisses >= 2) scheduleMidSessionReconnect(); else sendKwsReset();
      }
      return;
    }
    var hitKw = String((ev && ev.keyword) || "").trim(), expectedKw = String(config.keyword || "").trim();
    if (hitKw && expectedKw && hitKw !== expectedKw) return;

    cooldownUntil = Date.now() + COOLDOWN_MS;
    var myTurnGen = ++turnGen;
    frozenCtx = root.DeskAI && root.DeskAI.currentContext ? root.DeskAI.currentContext() : { page: "positions", symbol: "" };
    wakeLocalEndSample = AudioMod.mapKwsEndSampleToLocal ? AudioMod.mapKwsEndSampleToLocal(ev && ev.end_sample, ringFrames, localSamplesTotal) : localSamplesTotal;
    wakeHitArriveSample = localSamplesTotal;

    var postRes = AudioMod.collectPostWakeFrames ? AudioMod.collectPostWakeFrames(wakeLocalEndSample, ringFrames) : { frames: [], peak: 0 };
    var hasImmediate = hasPostWakeCommandSpeech(postRes.frames, Math.max(wakeLocalEndSample, wakeHitArriveSample));
    if (config.mode === "live" && useCloudDirectAudio(true)) {
      if (handoffToGeminiLive({ fromWakeHit: true, preFrames: postRes.frames, skipWakeChime: hasImmediate })) return;
    }

    // 0ms 直入聆听不吞首字；仅在确认停顿且开启提示音时并发轻耳标音（零 captureMuteUntil）
    beginListening(myTurnGen, postRes.frames, false, hasImmediate);
    if (!hasImmediate && config.reply_enabled) {
      splitTimer = setTimeout(function () {
        if (myTurnGen !== turnGen || state !== "listening" || isAvoidanceActive() || !config.reply_enabled) return;
        var curRes = AudioMod.collectPostWakeFrames ? AudioMod.collectPostWakeFrames(wakeLocalEndSample, ringFrames) : { frames: [] };
        if (!hasPostWakeCommandSpeech(curRes.frames, Math.max(wakeLocalEndSample, wakeHitArriveSample))) {
          if (replyPlayer.play()) earconExcludeUntil = Date.now() + EARCON_EXCLUDE_MS;
        }
      }, EARCON_DELAY_MS);
    }
  }

  function handleIncomingPcm(buf, rms) {
    if (!buf || state === "off" || state === "paused" || isAvoidanceActive()) return;
    var nSamples = buf.byteLength >> 1;
    if (nSamples <= 0) return;
    var localStart = localSamplesTotal, localEnd = localSamplesTotal + nSamples;
    localSamplesTotal = localEnd;
    var frame = { localStart: localStart, localEnd: localEnd, kwsStart: null, kwsEnd: null, int16: new Int16Array(buf), rms: Number(rms) || 0 };
    ringFrames.push(frame);
    if (ringFrames.length > MAX_RING_FRAMES) ringFrames.shift();

    if (state === "live_handoff" && livePreBuf.isActive() && livePreBuf.isCapturing()) {
      var nowPre = Date.now();
      if (nowPre < captureMuteUntil) return;
      if (nowPre < liveChimeExcludeUntil && frame.rms < Math.max(0.14, effectiveVadRms() * 3)) return;
      livePreBuf.push(frame.int16, frame.rms);
      return;
    }
    if (state === "standby") {
      if (Date.now() < captureMuteUntil) return;
      if (AudioMod.updateNoiseFloor) noiseFloorRms = AudioMod.updateNoiseFloor(noiseFloorRms, frame.rms);
      if (wsReadyReceived && !wsConfigAligning && ws && ws.readyState === 1) { try { ws.send(buf); frame.kwsStart = kwsSamplesSent; frame.kwsEnd = kwsSamplesSent + nSamples; kwsSamplesSent += nSamples; } catch (_e) {} }
      return;
    }
    if (state === "followup" && frame.rms >= effectiveVadRms() && Date.now() >= captureMuteUntil) {
      frozenCtx = root.DeskAI && root.DeskAI.currentContext ? root.DeskAI.currentContext() : { page: "positions", symbol: "" };
      beginListening(++turnGen, [frame], true, true);
      return;
    }
    if (state === "listening") {
      if (Date.now() < captureMuteUntil) return;
      captureFrames.push(frame);
      if (activeStreamTurn && activeStreamTurn.isAlive()) activeStreamTurn.pushPcm(frame.int16);
      waveLevels.push(frame.rms); if (waveLevels.length > 60) waveLevels.shift();
      recentRmsWin.push(frame.rms); if (recentRmsWin.length > 32) recentRmsWin.shift();
      if (frame.rms > capturePeakRms) capturePeakRms = frame.rms;
      var now = Date.now(), dynVad = AudioMod.computeDynamicVadRms ? AudioMod.computeDynamicVadRms(VAD_SPEECH_RMS, noiseFloorRms, capturePeakRms) : effectiveVadRms();
      var voiced = EndpointMod ? EndpointMod.isFrameVoiced(frame.rms, now, earconExcludeUntil, dynVad) : (frame.rms >= dynVad);
      if (voiced) { captureVoicedFrames += 1; if (!captureVoicedFirstAt) captureVoicedFirstAt = now; if (listeningFromFollowup || captureVoicedFrames >= 3 || (now - captureStartAt) >= 220) captureSpeechSeen = true; captureLastSpeechAt = now; captureLastVoicedSample = frame.localEnd; }
    }
  }

  function syncAvoidance() {
    if (autoStartDeferred && typeof document !== "undefined" && !document.hidden && !userStoppedManually && state === "off") {
      autoStartDeferred = false; runAutoStart(); return;
    }
    if (state === "off" || state === "live_handoff") return;
    if (isAvoidanceActive()) {
      if (state !== "paused") {
        turnGen += 1; ownTurnSpeaking = false; popTtsEsc(); clearTimers(); abortInFlight(); captureFrames = [];
        state = "paused"; renderUi();
      }
    } else if (state === "paused" && ws) {
      captureMuteUntil = Date.now() + 300; state = "standby"; sendKwsReset(); renderUi();
    } else if (ownTurnSpeaking) {
      var ttsNow = !!(root.DeskAITts && root.DeskAITts.isPlaying && root.DeskAITts.isPlaying());
      if (ttsNow !== lastUiTtsPlaying) {
        lastUiTtsPlaying = ttsNow;
        if (ttsNow && !ttsEscPushed && root.DeskCore && root.DeskCore.pushEsc) { ttsEscPushed = true; root.DeskCore.pushEsc("ai-wake-tts", stopBubbleTts); }
        else if (!ttsNow) popTtsEsc();
        renderUi();
      }
    }
  }

  function claimMasterTab() {
    peerPreempted = false;
    lastClaimTs = Date.now();
    try { if (root.localStorage) root.localStorage.setItem(MASTER_LS_KEY, tabId); } catch (_e) {}
    if (bc) {
      try { bc.postMessage({ type: "claim", tabId: tabId, ts: lastClaimTs }); } catch (_e2) {}
    }
  }

  function stop() {
    sessionGen += 1; turnGen += 1; ownTurnSpeaking = false; lastUiTtsPlaying = false; popTtsEsc(); clearProbeState();
    resumeAfterLive = false; currentStartIsAuto = false; wsReadyReceived = false; wsConfigAligning = false; startPromise = null;
    clearTimers();
    if (retry4429Timer) { clearTimeout(retry4429Timer); retry4429Timer = null; }
    if (reconnectTimer) { clearTimeout(reconnectTimer); reconnectTimer = null; }
    retry4429Count = 0; reconnectCount = 0; reconnecting = false;
    abortInFlight(); if (epCtrl) epCtrl.reset();
    if (avoidTimer) { clearInterval(avoidTimer); avoidTimer = null; }
    if (liveWatchTimer) { clearInterval(liveWatchTimer); liveWatchTimer = null; }
    if (liveResumeTimer) { clearTimeout(liveResumeTimer); liveResumeTimer = null; }
    livePreBuf.clear(true); releaseAudioAndWs();
    ringFrames = []; captureFrames = []; captureMuteUntil = 0;
    localSamplesTotal = 0; kwsSamplesSent = 0; wakeLocalEndSample = 0; wakeHitArriveSample = 0; wsEpoch = 0; kwsAckedEpoch = 0; lastResetSentAt = 0; epochDesyncMisses = 0;
    noiseFloorRms = 0.008; capturePeakRms = 0; recentRmsWin = []; streamInterimChangedAt = 0;
    state = "off"; petAutoMinimizeNext = false; lastClaimTs = 0;
    if (petMode) exitPetMode(false);
    renderUi();
  }

  function scheduleMidSessionReconnect() {
    if (userStoppedManually || peerPreempted || state === "off" || state === "live_handoff") return false;
    if (reconnectCount >= 3) { stop(); enterDormantPetIfEligible("语音待命中断 · 点我恢复", true); return true; }
    var keepPet = petMode || !$("ai-mask") || !!$("ai-mask").hidden;
    var delay = (root.__DESK_WAKE_RECONNECT_MS || [400, 1200, 2600])[reconnectCount] || 2600;
    reconnectCount += 1; reconnecting = true; sessionGen += 1; turnGen += 1;
    clearProbeState(); clearTimers(); abortInFlight(); releaseAudioAndWs();
    if (avoidTimer) { clearInterval(avoidTimer); avoidTimer = null; }
    state = "off"; wsReadyReceived = false; wsConfigAligning = false;
    if (keepPet) enterDormantPetIfEligible("连接闪断 · 重连中 (" + reconnectCount + "/3)…", true);
    else renderUi("语音唤醒连接闪断 · 正在重连…", "warn");
    var myGen = sessionGen;
    reconnectTimer = setTimeout(function () {
      reconnectTimer = null;
      if (myGen === sessionGen && state === "off" && !userStoppedManually && !peerPreempted) {
        petAutoMinimizeNext = keepPet; start(true, { auto: true, reconnect: true });
      }
    }, delay);
    return true;
  }

  function maybeApplyPetMinimize(isAuto) {
    if (!petAutoMinimizeNext) return;
    var maskEl = $("ai-mask");
    if (isAuto && maskEl && !maskEl.hidden) { petAutoMinimizeNext = false; customPetWelcome = ""; return; }
    if (state !== "standby" && state !== "paused") return;
    if (popoverOpen || (root.DeskAI && root.DeskAI.isBusy && root.DeskAI.isBusy())) {
      petAutoMinimizeNext = false; customPetWelcome = ""; return;
    }
    petAutoMinimizeNext = false;
    if (capGraph.audioCtx && capGraph.audioCtx.state === "suspended") {
      customPetWelcome = ""; enterPetMode("点页面任意处激活旺财收音", 0);
    } else {
      var msgWelcome = customPetWelcome || ("旺财待命中 · 喊「" + config.keyword + "」或点我展开");
      customPetWelcome = ""; enterPetMode(msgWelcome, 2600);
    }
  }

  function manualStop() {
    clearBarNotice();
    userStoppedManually = true; petDormantReady = false; autoStartDeferred = false;
    stop();
  }

  function setupAudioCapture(mySessionGen) {
    var barEl = $("ai-live-bar");
    var workletUrl = (barEl && barEl.getAttribute && barEl.getAttribute("data-worklet-url")) || "/static/ai-live-worklet.js";
    return AudioMod.setupCaptureGraph(capGraph, {
      workletUrl: workletUrl, frameSamples: FRAME_SAMPLES,
      isStillStarting: function () { return mySessionGen === sessionGen && state !== "off"; },
      isCaptureAlive: function () { return isCaptureGenAlive(mySessionGen) && state !== "off"; },
      onTrackEnded: function () { if (!((wsReadyReceived || reconnecting) && scheduleMidSessionReconnect())) stop(); },
      onPcm: handleIncomingPcm,
    });
  }

  function handleStartError(wasAutoErr, wasPet, errMsg, autoMsg, openPop) {
    stop();
    if (wasAutoErr) {
      enterDormantPetIfEligible(autoMsg || "点我开启旺财语音待命");
      return;
    }
    if (!errMsg) return;
    if (wasPet && root.DeskAI && typeof root.DeskAI.setPetCollapsed === "function") root.DeskAI.setPetCollapsed(false, false);
    if (root.DeskCore && typeof root.DeskCore.toast === "function") {
      try { root.DeskCore.toast(errMsg, "err"); } catch (_eToast) {}
    }
    if (openPop) popoverOpen = true;
    renderUi(errMsg);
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
    var isAuto = !!(opts && opts.auto), isReconnect = !!(opts && opts.reconnect), isResumeLive = !!(opts && opts.resumeLive);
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
      capGraph.audioCtx = new AC({ latencyHint: "interactive" });
      if (capGraph.audioCtx.state === "suspended" && typeof capGraph.audioCtx.resume === "function") capGraph.audioCtx.resume().catch(function () {});
    } catch (_e) {
      if (isAuto || isResumeLive) enterDormantPetIfEligible("点我开启旺财语音待命", isResumeLive);
      return Promise.resolve(false);
    }

    if (!isRetry) retry4429Count = 0;
    if (!isReconnect) { reconnectCount = 0; reconnecting = false; if (reconnectTimer) { clearTimeout(reconnectTimer); reconnectTimer = null; } }
    clearBarNotice();
    var mySessionGen = ++sessionGen;
    turnGen += 1; ownTurnSpeaking = false; currentStartIsAuto = isAuto;
    wsReadyReceived = false; wsConfigAligning = false; petDormantReady = false; state = "starting";
    localSamplesTotal = 0; kwsSamplesSent = 0; wakeLocalEndSample = 0; wakeHitArriveSample = 0; wsEpoch = 0;
    ringFrames = []; captureFrames = [];
    if (!isAuto) claimMasterTab();
    replyPlayer.prewarm(false);
    renderUi();

    var p = AudioMod.fetchJsonWithCsrf("/api/ai/wake-ticket", {
      method: "POST",
      getCsrf: csrfToken,
      refreshCsrf: refreshCsrf,
      body: "{}",
    })
      .then(function (r) {
        return r.json().catch(function () { return { ok: false, error: "票据获取失败" }; });
      })
      .then(function (tkRes) {
        if (mySessionGen !== sessionGen || state === "off") return false;
        if (!tkRes || !tkRes.ok || !tkRes.ticket) {
          if (isReconnect && scheduleMidSessionReconnect()) return false;
          stop();
          if (isAuto || isResumeLive) enterDormantPetIfEligible("点我开启旺财语音待命", isResumeLive);
          else renderUi((tkRes && tkRes.error) || "无法建立本机语音唤醒通道");
          return false;
        }
        var proto = root.location && root.location.protocol === "https:" ? "wss:" : "ws:";
        var wsUrl = proto + "//" + root.location.host + "/api/ai/wake-ws?ticket=" + encodeURIComponent(tkRes.ticket) + "&preempt=" + (isAuto ? "0" : "1");
        var wsCapacityError = "", wsPreempted = false, captureReady = false;
        function clearReconnectIfReady() { if (captureReady && wsReadyReceived && !wsConfigAligning) { reconnectCount = 0; reconnecting = false; } }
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
              wsConfigAligning = false; wsReadyReceived = true; currentStartIsAuto = false;
              clearReconnectIfReady();
              kwsSamplesSent = 0; ringFrames = [];
              state = isAvoidanceActive() ? "paused" : "standby";
              renderUi();
              maybeApplyPetMinimize(isAuto);
            }
          } else if (msg.type === "preempted" || msg.code === 4409) {
            wsPreempted = true;
            peerPreempted = true;
          } else if (msg.type === "wake") {
            handleWakeHit(msg);
          } else if (msg.type === "reset_ok") {
            if (typeof msg.epoch === "number") { kwsAckedEpoch = msg.epoch; if (msg.epoch === wsEpoch) epochDesyncMisses = 0; }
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
              wsConfigAligning = false; wsReadyReceived = true; currentStartIsAuto = false;
              kwsStatus.ready = true; clearReconnectIfReady();
              kwsSamplesSent = 0; ringFrames = [];
              state = isAvoidanceActive() ? "paused" : "standby";
            }
            renderUi();
            maybeApplyPetMinimize(isAuto);
          } else if (msg.type === "error") {
            var errMsg = String(msg.message || "本机唤醒引擎不可用");
            var isCapErr = msg.code === 4429 || /(?:并发上限|连接数已达上限)/.test(errMsg);
            if (isCapErr) { wsCapacityError = errMsg; return; }
            var isNonRetryErr = /(?:local_ai\.key|密钥|凭证|回环|汉字|唤醒词|模型|崩溃|未安装|sherpa|4403|4409)/i.test(errMsg);
            if ((wsReadyReceived || reconnecting || wsConfigAligning) && !isNonRetryErr && scheduleMidSessionReconnect()) return;
            var wasAutoStartupErr = currentStartIsAuto && !wsReadyReceived;
            var wasPetOnErr = petMode;
            kwsStatus.ready = false;
            kwsStatus.error = errMsg;
            handleStartError(wasAutoStartupErr, wasPetOnErr, kwsStatus.error, "点我开启旺财语音待命", true);
          }
        };
        ws.onclose = function (closeEv) {
          if (mySessionGen !== sessionGen || state === "off" || state === "live_handoff") return;
          var code = closeEv && closeEv.code;
          if (wsPreempted || code === 4409) {
            peerPreempted = true;
            stop();
            var preMask = $("ai-mask");
            if (!preMask || preMask.hidden) enterDormantPetIfEligible("已在其他页面接管 · 点我切回本页");
            else renderUi("已在其他页面接管语音唤醒（点「唤醒」切回本页）", "warn");
            return;
          }
          if (code === 4429 && retry4429Count < 2) {
            retry4429Count += 1;
            var retryAuto = currentStartIsAuto, keepMinimize = petAutoMinimizeNext;
            sessionGen += 1; releaseAudioAndWs(); state = "off";
            retry4429Timer = setTimeout(function () {
              retry4429Timer = null; petAutoMinimizeNext = keepMinimize;
              start(true, retryAuto ? { auto: true } : undefined);
            }, 220);
            return;
          }
          if ((wsReadyReceived || reconnecting) && code !== 4403 && !wsCapacityError && scheduleMidSessionReconnect()) return;
          var wasAutoStartupClose = (currentStartIsAuto && !wsReadyReceived) || isResumeLive;
          var capErrText = wsCapacityError || (code === 4429 ? "本机语音唤醒通道暂忙，请稍后重试" : "");
          handleStartError(wasAutoStartupClose, petMode, capErrText, capErrText ? "通道暂忙 · 点我重试旺财待命" : "点我开启旺财语音待命", false);
        };
        return setupAudioCapture(mySessionGen).then(function () {
          if (mySessionGen !== sessionGen || state === "off") return false;
          captureReady = true; clearReconnectIfReady();
          if (!avoidTimer) avoidTimer = setInterval(syncAvoidance, 250);
          if (state === "starting" && !wsConfigAligning) {
            state = isAvoidanceActive() ? "paused" : "standby";
          }
          renderUi();
          if (capGraph.audioCtx && capGraph.audioCtx.state === "suspended") audioUnlock.bind();
          maybeApplyPetMinimize(isAuto);
          return true;
        });
      })
      .then(function (ok) {
        if (startPromise === p) startPromise = null;
        return ok;
      }, function (err) {
        if (startPromise === p) startPromise = null;
        if (mySessionGen !== sessionGen || state === "off") return false;
        if (isReconnect && scheduleMidSessionReconnect()) return false;
        handleStartError(isAuto || isResumeLive || (currentStartIsAuto && !wsReadyReceived), petMode, (err && err.message) || "麦克风或本地唤醒服务不可用", "点我开启旺财语音待命", false);
        return false;
      });
    startPromise = p;
    return p;
  }

  function init(opts) {
    if (typeof UiMod.ensureMountedDom === "function") UiMod.ensureMountedDom();
    if (!root.fetch) {
      renderUi();
      return Promise.resolve(null);
    }
    return root.fetch("/api/ai/wake-config", { credentials: "same-origin" })
      .then(function (r) { return r && r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data || !data.ok) return data;
        if (data.config) {
          config = appliedSaveSeq === 0 ? Object.assign({}, config, data.config) : Object.assign({}, data.config, config);
          configLoaded = Object.prototype.hasOwnProperty.call(data.config, "cloud_direct_audio");
        }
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
            enterDormantPetIfEligible();
            runAutoStart();
          }
        }
        return data;
      })
      .catch(function () { renderUi(); return null; });
  }

  function saveConfig(updates, retried) {
    var patch = Object.assign({}, updates || {}), mySeq = ++saveSeq, errEl = $("ai-wake-err");
    if (errEl) errEl.hidden = true;
    function runSave() {
      return AudioMod.fetchJsonWithCsrf("/api/ai/wake-config", {
        method: "PUT", getCsrf: csrfToken, refreshCsrf: retried ? null : refreshCsrf, body: JSON.stringify(patch),
      }).then(function (r) { return r.json().catch(function () { return { ok: false, error: "保存失败" }; }); }).then(function (res) {
        if (!res || !res.ok || !res.config) { if (errEl) { errEl.textContent = (res && res.error) || "配置保存失败"; errEl.hidden = false; } return false; }
        if (mySeq < appliedSaveSeq) return true;
        appliedSaveSeq = mySeq; config = Object.assign({}, config, res.config);
        if (Object.prototype.hasOwnProperty.call(res.config, "cloud_direct_audio")) configLoaded = true;
        var inp = $("ai-wake-word"); if (inp) inp.value = config.keyword;
        if (config.reply_enabled) replyPlayer.prewarm(false);
        if (ws && ws.readyState === 1) { wsEpoch += 1; kwsSamplesSent = 0; ringFrames = []; try { ws.send(JSON.stringify({ type: "config", keyword: config.keyword, sensitivity: config.sensitivity, epoch: wsEpoch })); } catch (_e) {} }
        renderUi(); return true;
      });
    }
    var next = saveQueue.then(runSave, runSave); saveQueue = next; return next;
  }

  function closePopover() { popoverOpen = false; if (escPushed && root.DeskCore && root.DeskCore.popEsc) { escPushed = false; root.DeskCore.popEsc("ai-wake-pop"); } renderUi(); }

  function bind() {
    if (bound) return;
    bound = true;
    if (typeof UiMod.ensureMountedDom === "function") UiMod.ensureMountedDom();
    try {
      if (typeof root.BroadcastChannel === "function") {
        bc = new root.BroadcastChannel(MASTER_CH);
        bc.onmessage = function (ev) {
          var d = ev && ev.data;
          if (d && d.type === "claim" && d.tabId && d.tabId !== tabId) {
            var theirTs = typeof d.ts === "number" ? d.ts : Infinity;
            if (state !== "off" && lastClaimTs > 0 && (theirTs < lastClaimTs || (theirTs === lastClaimTs && String(d.tabId) < tabId))) {
              try { if (root.localStorage) root.localStorage.setItem(MASTER_LS_KEY, tabId); } catch (_eLs) {}
              return;
            }
            peerPreempted = true; lastClaimTs = 0;
            if (state !== "off") {
              sessionGen += 1; turnGen += 1; ownTurnSpeaking = false; clearProbeState(); clearTimers();
              if (avoidTimer) { clearInterval(avoidTimer); avoidTimer = null; }
              abortInFlight(); releaseAudioAndWs(); captureFrames = []; ringFrames = []; kwsSamplesSent = 0; state = "paused";
              renderUi("已由其他标签页接管语音唤醒");
              try { bc.postMessage({ type: "released", tabId: tabId }); } catch (_e2) {}
            }
          }
        };
      }
    } catch (_e) {}
    ensureOrderModalObserver();
    function reclaimOrStart() { state = "off"; peerPreempted = false; userStoppedManually = false; petDormantReady = false; petAutoMinimizeNext = true; start(); }
    if (typeof UiMod.bindUiControls === "function") {
      UiMod.bindUiControls({
        posHolder: petPosHolder, onVisibility: syncAvoidance, isPopoverOpen: function () { return popoverOpen; }, onClosePopover: closePopover,
        onToggleClick: function () { if (state === "off" || (state === "paused" && !ws)) reclaimOrStart(); else manualStop(); },
        onPetMin: function () { if (state === "off") summonPetStandby(); else enterPetMode("旺财已缩至右下角 · 点我随时展开", 2400); }, onFollowupExit: resumeStandby,
        onPetClick: function () { if ((state === "off" && petDormantReady) || (state === "paused" && !ws && peerPreempted)) { reclaimOrStart(); return; } exitPetMode(true); },
        onBubbleClick: function () { if (petBubbleIsErr) { clearBubbleMeta(); if (state !== "standby" && state !== "off") resumeStandby(); else renderUi(); if (petMode && state === "standby") showPetBubble("旺财待命中 · 喊「" + config.keyword + "」", 1800, false); return; } if ((state === "off" && petDormantReady) || (state === "paused" && !ws && peerPreempted)) { reclaimOrStart(); return; } exitPetMode(true); },
        onStopTts: stopBubbleTts,
        onBubbleHover: function (hov) {
          petBubbleHover = !!hov;
          if (hov) { if (petBubbleTimer) { clearTimeout(petBubbleTimer); petBubbleTimer = null; } }
          else if (petBubbleKeepMs > 0 && petBubbleText) armPetBubbleTimer(Math.min(petBubbleKeepMs, 3500));
        },
        onManualStop: manualStop, onPetLive: function () { handoffToGeminiLive({ fromPetBtn: true }); }, isPetMode: function () { return petMode; },
        canAutoResume: function () { return !userStoppedManually && isLoopbackOrigin() && loopbackOk && kwsStatus.ready; }, onUnload: stop,
        onMenuToggle: function () {
          popoverOpen = !popoverOpen;
          if (popoverOpen && !escPushed && root.DeskCore && root.DeskCore.pushEsc) { escPushed = true; root.DeskCore.pushEsc("ai-wake-pop", closePopover); }
          else if (!popoverOpen && escPushed && root.DeskCore && root.DeskCore.popEsc) { escPushed = false; root.DeskCore.popEsc("ai-wake-pop"); }
          renderUi(); if (popoverOpen && !kwsStatus.ready) init();
        },
        onSaveWord: function (val) { saveConfig({ keyword: val || config.keyword }).then(function (ok) { if (ok && state === "off" && isLoopbackOrigin() && loopbackOk) { userStoppedManually = false; petDormantReady = false; start(); } }); },
        onSavePatch: function (patch) { saveConfig(patch); }, getInstallCmd: function () { return installCmd; },
        onWaveCancel: resumeStandby, onWaveSend: function () { if (state === "listening") transcribeAndDispatch(turnGen); },
        onBarAct: function () { clearBarNotice(); if (state === "off") renderUi(); else if (state === "paused") manualStop(); else resumeStandby(); },
      });
    }
    init({ autoStart: true });
  }
  if (typeof document !== "undefined") { if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bind); else bind(); }

  root.DeskAIWake = {
    init: init, start: start, stop: stop, saveConfig: saveConfig,
    getConfig: function () { return Object.assign({}, config); }, getState: function () { return state; },
    getActiveProbeId: function () { return activeProbeId; }, isActive: function () { return state !== "off"; }, isPetMode: function () { return petMode; },
    canAutoResume: function () { return !userStoppedManually && isLoopbackOrigin() && loopbackOk && kwsStatus.ready; },
    enterPetMode: enterPetMode, exitPetMode: exitPetMode, onPanelOpened: onPanelOpened, summonPetStandby: summonPetStandby,
    showPetBubble: showPetBubble, isLoopbackOrigin: isLoopbackOrigin, syncAvoidance: syncAvoidance,
    isTradeUtteranceBlockedInFollowup: isTradeUtteranceBlockedInFollowup, stripLeadingWakePhrase: stripLeadingWakePhrase, isOpenLivePhrase: isOpenLivePhrase,
    handoffToGeminiLive: handoffToGeminiLive, resumeFromLive: resumeFromLive,
    consumeLivePreBuffer: function () { return livePreBuf.consume(state === "live_handoff"); },
    discardLivePreBuffer: function () { livePreBuf.clear(state === "live_handoff"); },
    _buildWavBlob: buildWavBlob, _feedTestPcm: handleIncomingPcm,
    _getCapturedFramesSinceWake: function () { return AudioMod.collectPostWakeFrames ? AudioMod.collectPostWakeFrames(wakeLocalEndSample, ringFrames).frames : []; },
    _resetForTest: function () {
      clearBarNotice(); stop(); peerPreempted = false; lastClaimTs = 0; autoStartAttempted = false; autoStartDeferred = false;
      userStoppedManually = false; petDormantReady = false; startPromise = null; currentStartIsAuto = false; wsReadyReceived = false; wsConfigAligning = false;
      audioUnlock.unbind(); localSamplesTotal = 0; kwsSamplesSent = 0; wakeLocalEndSample = 0; wakeHitArriveSample = 0; wsEpoch = 0; kwsAckedEpoch = 0; lastResetSentAt = 0; epochDesyncMisses = 0;
      noiseFloorRms = 0.008; capturePeakRms = 0; recentRmsWin = []; streamInterimChangedAt = 0;
      configLoaded = false; config.allow_cloud_escalate = false; config.cloud_direct_audio = false; saveSeq = 0; appliedSaveSeq = 0; saveQueue = Promise.resolve(true);
      ringFrames = []; captureFrames = []; cooldownUntil = 0; ttsCooldownUntil = 0; captureVoicedFirstAt = 0; captureLastVoicedSample = 0; earconExcludeUntil = 0; liveChimeExcludeUntil = 0; clearProbeState();
    },
    _triggerTestProbeSilenceTimeout: function () { return handleProbeSilenceOrEmpty(turnGen); },
    _triggerTestTranscribeWithFrozenCtx: function (ctx, fromFollowup) {
      frozenCtx = ctx; state = "listening"; listeningFromFollowup = !!fromFollowup;
      captureFrames = [{ localStart: 0, localEnd: 640, kwsStart: null, kwsEnd: null, int16: new Int16Array(640), rms: 0.2 }];
      return transcribeAndDispatch(turnGen);
    },
  };
})(window);
