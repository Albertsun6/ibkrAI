/* 合天 AI 语音唤醒实时字幕快照与三档语义动态断句控制器（window.DeskAIWakeEndpoint，ADR-0027）。
 * 严守物理隔离：零交易/报单句柄；仅管理 non-blocking partial=1 字幕草稿与动态静音阈值。
 */
(function (root) {
  "use strict";

  var NO_SPEECH_MS = 4500;
  var FAST_SILENCE_MS = 950;
  var DEFAULT_SILENCE_MS = 1400;
  var DANGLING_SILENCE_MS = 2200;
  var SNAPSHOT_INTERVAL_MS = 700;
  var MIN_SNAPSHOT_AGE_MS = 520;
  var MAX_SNAPSHOTS_PER_TURN = 3;
  var EARCON_EXCLUDE_MS = 260;
  var EARCON_BREAKTHROUGH_RMS = 0.085;
  var SNAPSHOT_MAX_SAMPLES = 40000;
  var SNAPSHOT_TAIL_COVER_SAMPLES = 3840;

  var DANGLING_PUNCT_RE = /[,，、…]+$/;
  var DANGLING_TAIL_RE = /(?:买入?|卖出?|平仓?|清仓|撤单?|撤销|改价?|改单|限价|市价|止损|止盈|切到|切换到?|切去|翻到|打开|调出|看看|看下|查下|帮我|给我|请问|股票|个股|代码|代号|那只|这只|一下|想一想|想想|稍等|等下|按|以|到|在|的|和|跟|或者?|还是|那个|就是|嗯|呃|啊|零|一|二|两|三|四|五|六|七|八|九|十|百|千|万|点|[0-9])$/;
  var NUMERIC_OR_NEG_RE = /(?:\d|[零一二两三四五六七八九十百千万块元美刀股张手]|不要|不用|别|取消|撤)/;
  var READONLY_NAV_ALLOW_RE = /^(?:(?:请|帮我)?(?:查看|看看|看下|查下|打开|切到|切换到?|跳到|今日|今天|当前|最新)?(?:持仓|盈亏|净值|挂单|委托|订单|自选|选股|报告|新闻|资讯|实时新闻|告警|预警|账户|资金|行情|现价|价格|苹果|英伟达|特斯拉|微软|谷歌|亚马逊|脸书|奈飞|博通|超微|台积电)(?:\s*的?(?:现价|价格|行情|走势|页面|列表|页))?|(?:请|帮我)?(?:查看|看看|看下|查下|打开|切到|切换到?|跳到)\s*[A-Za-z]{1,5}(?:\s*的?(?:现价|价格|行情|走势|页面|列表|页))?|[A-Za-z]{1,5}\s*的?(?:现价|价格|行情|走势|页面|列表|页))[。！？!?\s]*$/;

  function isFrameVoiced(rms, nowMs, earconUntilMs, vadRms) {
    var base = Number(vadRms) > 0 ? Number(vadRms) : 0.022;
    var val = Number(rms) || 0;
    if (earconUntilMs && nowMs < earconUntilMs) {
      return val >= Math.max(EARCON_BREAKTHROUGH_RMS, base * 3.2);
    }
    return val >= base;
  }

  function isDanglingUtterance(text) {
    var raw = String(text || "").trim();
    if (!raw) return false;
    if (DANGLING_PUNCT_RE.test(raw)) return true;
    var body = raw.replace(/[。！？!?.\s]+$/, "");
    if (!body) return false;
    return DANGLING_TAIL_RE.test(body);
  }

  function computeSilenceThresholdMs(opts) {
    var o = opts || {};
    var draft = String(o.draftText || "").trim();
    if (!o.draftFresh || !draft) return DEFAULT_SILENCE_MS;
    if (isDanglingUtterance(draft)) return DANGLING_SILENCE_MS;
    if ((Number(o.voicedDurationMs) || 0) >= 420 && draft.length >= 2) return FAST_SILENCE_MS;
    return DEFAULT_SILENCE_MS;
  }

  function sliceTailSamples(frames, maxSamples) {
    if (!Array.isArray(frames) || !frames.length) return { int16s: [], firstSample: 0, endSample: 0 };
    var total = 0;
    var idx = frames.length - 1;
    while (idx >= 0) {
      var len = frames[idx] && frames[idx].int16 ? frames[idx].int16.length : 0;
      if (total > 0 && total + len > maxSamples) break;
      total += len;
      idx -= 1;
    }
    var startIdx = Math.max(0, idx + 1);
    var out = [];
    for (var i = startIdx; i < frames.length; i++) {
      if (frames[i] && frames[i].int16 && frames[i].int16.length) out.push(frames[i].int16);
    }
    return {
      int16s: out,
      firstSample: frames[startIdx] ? Number(frames[startIdx].localStart) || 0 : 0,
      endSample: frames[frames.length - 1] ? Number(frames[frames.length - 1].localEnd) || 0 : 0,
    };
  }

  function createTurnController(deps) {
    var AudioMod = (deps && deps.AudioMod) || root.DeskAIWakeAudio || {};
    var inFlight = false;
    var aborted = false;
    var abortCtrl = null;
    var reqSeq = 0;
    var snapCount = 0;
    var lastAttemptAt = 0;
    var lastDraftRaw = "";
    var lastDraftClean = "";
    var lastCoverStart = 0;
    var lastCoverEnd = 0;
    var lastVoicedAtSnap = 0;

    function reset() {
      cancel(); reqSeq += 1; snapCount = 0; lastAttemptAt = 0;
      lastDraftRaw = ""; lastDraftClean = ""; lastCoverStart = 0; lastCoverEnd = 0; lastVoicedAtSnap = 0;
    }

    function cancel() {
      aborted = true; inFlight = false;
      if (abortCtrl) { try { abortCtrl.abort(); } catch (_e) {} abortCtrl = null; }
    }

    function maybeTriggerSnapshot(ctx) {
      if (!ctx || !ctx.speechSeen || inFlight) return false;
      if (snapCount >= MAX_SNAPSHOTS_PER_TURN) return false;
      var now = Number(ctx.now) || Date.now();
      if ((now - (Number(ctx.startAt) || now)) < MIN_SNAPSHOT_AGE_MS) return false;
      if (lastAttemptAt && (now - lastAttemptAt) < SNAPSHOT_INTERVAL_MS) return false;
      var lastVoiced = Number(ctx.lastVoicedSample) || 0;
      if (lastVoiced && lastCoverEnd >= lastVoiced && lastDraftRaw) return false;
      if (typeof AudioMod.buildWavBlob !== "function" || typeof AudioMod.uploadLocalTranscribe !== "function") return false;

      var sliced = sliceTailSamples(ctx.frames, SNAPSHOT_MAX_SAMPLES);
      if (!sliced.int16s.length) return false;

      aborted = false;
      inFlight = true;
      snapCount += 1;
      lastAttemptAt = now;
      var mySeq = ++reqSeq;
      var wavBlob = AudioMod.buildWavBlob(sliced.int16s);
      var snapStart = sliced.firstSample;
      var snapEnd = sliced.endSample;

      Promise.resolve(AudioMod.uploadLocalTranscribe(wavBlob, {
        partial: true,
        isCancelled: function () { return aborted || mySeq !== reqSeq || (ctx.isCancelled && ctx.isCancelled()); },
        onAbortCtrl: function (c) { abortCtrl = c; },
        getCsrf: ctx.getCsrf,
        refreshCsrf: ctx.refreshCsrf,
      }))
        .then(function (res) {
          if (mySeq !== reqSeq) return;
          inFlight = false;
          abortCtrl = null;
          if (aborted || (ctx.isCancelled && ctx.isCancelled())) return;
          if (!res || !res.ok || res.busy) return;
          var rawText = String(res.text || "").trim();
          if (!rawText) return;
          var stripFn = AudioMod.stripLeadingWakePhrase || function (t) { return String(t || "").trim(); };
          var clean = stripFn(rawText, ctx.keyword);
          lastDraftRaw = rawText;
          lastDraftClean = clean;
          lastCoverStart = snapStart;
          lastCoverEnd = snapEnd;
          lastVoicedAtSnap = lastVoiced;
          if (clean && typeof ctx.onDraft === "function") ctx.onDraft(clean, rawText);
        })
        .catch(function () {
          if (mySeq === reqSeq) { inFlight = false; abortCtrl = null; }
        });
      return true;
    }

    function isDraftFresh(lastVoicedSample) {
      return !!(lastDraftClean && lastCoverEnd >= (Number(lastVoicedSample) || 0) - 3200);
    }

    function canReuseAsFinal(ctx) {
      var o = ctx || {};
      if (o.activeProbeId || !lastDraftRaw || !lastDraftClean || lastDraftClean.length < 2) return "";
      var hasTrade = AudioMod.hasTradeUtteranceCue
        ? AudioMod.hasTradeUtteranceCue(lastDraftClean) || AudioMod.hasTradeUtteranceCue(lastDraftRaw)
        : (AudioMod.isTradeUtteranceBlockedInFollowup
          ? AudioMod.isTradeUtteranceBlockedInFollowup(lastDraftClean) || AudioMod.isTradeUtteranceBlockedInFollowup(lastDraftRaw)
          : true);
      if (hasTrade || NUMERIC_OR_NEG_RE.test(lastDraftClean) || isDanglingUtterance(lastDraftClean)) return "";
      if (!READONLY_NAV_ALLOW_RE.test(lastDraftClean)) return "";
      var firstSample = Number(o.turnFirstSample) || 0;
      var endSample = Number(o.turnEndSample) || 0;
      var lastVoiced = Number(o.lastVoicedSample) || 0;
      if (lastCoverStart > firstSample || (endSample - firstSample) > SNAPSHOT_MAX_SAMPLES) return "";
      if (!lastVoiced || lastCoverEnd < lastVoiced + SNAPSHOT_TAIL_COVER_SAMPLES) return "";
      if (lastVoicedAtSnap && lastVoiced > lastVoicedAtSnap) return "";
      return lastDraftRaw;
    }

    return {
      reset: reset,
      cancel: cancel,
      maybeTriggerSnapshot: maybeTriggerSnapshot,
      isDraftFresh: isDraftFresh,
      getDraftClean: function () { return lastDraftClean; },
      canReuseAsFinal: canReuseAsFinal,
    };
  }

  root.DeskAIWakeEndpoint = {
    NO_SPEECH_MS: NO_SPEECH_MS,
    FAST_SILENCE_MS: FAST_SILENCE_MS,
    DEFAULT_SILENCE_MS: DEFAULT_SILENCE_MS,
    DANGLING_SILENCE_MS: DANGLING_SILENCE_MS,
    EARCON_EXCLUDE_MS: EARCON_EXCLUDE_MS,
    isFrameVoiced: isFrameVoiced,
    isDanglingUtterance: isDanglingUtterance,
    computeSilenceThresholdMs: computeSilenceThresholdMs,
    createTurnController: createTurnController,
  };
})(typeof window !== "undefined" ? window : globalThis);
