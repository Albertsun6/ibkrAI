/* 合天 AI 语音唤醒音频管线与纯口令工具模块（window.DeskAIWakeAudio，ADR-0023）。
 * 严守物理隔离：零交易/报单句柄，纯音频编解码、提示音生命周期、样本对齐与口令判定。
 */
(function (root) {
  "use strict";

  var SAMPLE_RATE = 16000;
  var VAD_SPEECH_RMS = 0.022;
  var TRADE_FOLLOWUP_RE = /(?:买|卖|做多|做空|开仓|建仓|平仓|清仓|全平|加仓|减仓|下单|发单|报单|撤单|撤销|撤掉|全撤|取消(?:挂单|委托|订单|第)?|改价|改单|调整|修改|挂单|委托|止盈|止损|市价|限价|\d+(?:\.\d+)?\s*(?:股|张|手)|\b(?:short|cover|close|long|trade|order|limit|stop|put|call|option)\b|buy|sell|cancel|amend|mkt|lmt|oca)/i;
  var PURE_VIEW_FOLLOWUP_ALLOW_RE = /^(?:请|帮我)?(?:(?:查看|看看|看下|打开|切到|切换到?|跳到)(?:我的)?(?:挂单|委托|订单)(?:页|页面|列表)?|(?:查看|切到|切换)(?:挂单)?历史归档(?:委托)?|(?:只看|切到|切换)活动(?:挂单|委托))[。！？!?\s]*$/;
  var STOP_PHRASE_RE = /^(?:退下|没事了|不用了|算了|闭嘴|结束对话|结束唤醒)[吧啊呀嘛呢\s,，。.!！?？~～]*$/;
  var OPEN_LIVE_NEG_RE = /(?:不要|不用|别|勿|没|关|退|停|挂|结束)/;
  var OPEN_LIVE_PHRASE_RE = /^(?:(?:请|帮我|给我|我要|想|陪我|咱俩|我们)?\s*(?:聊聊(?:天)?|语音聊聊)|(?:请|帮我|给我|我要|想)?\s*(?:打开|开启|启动|进入|唤醒|切到|切换(?:到|至|成)?|连上|连接)\s*(?:gemini\s*)?(?:(?:即时|实时|连续|持续)(?:语音)?(?:对话|通话|聊天|模式|对话框)|即时聊天|实时语音|语音通话|语音聊天|语音对话|语音对话框|全双工(?:语音|对话|通话)?|live(?:\s*(?:对话|通话|模式))?)|(?:gemini\s*)?(?:即时聊天|实时(?:语音)?(?:对话|通话|聊天)|连续对话|持续对话|live\s*(?:对话|通话|模式)))[吧啊呀嘛呢哈咯\s,，。.!！?？~～]*$/i;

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
    var w = String(kw || "").trim();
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
    if (w === "小金小金") {
      var mXj = raw.match(new RegExp("^\\s*[小晓肖]" + sep + "[金今津斤]" + sep + "[小晓肖]" + sep + "[金今津斤]" + sep));
      if (mXj) return raw.slice(mXj[0].length).trim();
      if (new RegExp("^\\s*[小晓肖]" + sep + "[金今津斤]" + sep + "$").test(raw)) return "";
      var mHalfXj = raw.match(new RegExp("^\\s*[小晓肖]" + sep + "[金今津斤]" + sepReq));
      if (mHalfXj) return raw.slice(mHalfXj[0].length).trim();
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

  function bytesToBase64(u8) {
    if (typeof Buffer === "function") return Buffer.from(u8).toString("base64");
    var chunks = [];
    for (var i = 0; i < u8.length; i += 0x8000) {
      chunks.push(String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000)));
    }
    return typeof btoa === "function" ? btoa(chunks.join("")) : "";
  }

  function blobToBase64(blob) {
    if (!blob) return Promise.resolve("");
    if (typeof blob.arrayBuffer === "function") {
      return blob.arrayBuffer().then(function (ab) { return bytesToBase64(new Uint8Array(ab)); });
    }
    if (typeof FileReader === "function") {
      return new Promise(function (resolve, reject) {
        var fr = new FileReader();
        fr.onload = function () {
          var s = String(fr.result || "");
          var i = s.indexOf(",");
          resolve(i >= 0 ? s.slice(i + 1) : s);
        };
        fr.onerror = function () { reject(new Error("音频读取失败")); };
        fr.readAsDataURL(blob);
      });
    }
    return Promise.resolve("");
  }

  function pcmFramesToWavAudio(frames) {
    var list = [];
    for (var i = 0; i < (frames || []).length; i++) {
      if (frames[i] && frames[i].int16) list.push(frames[i].int16);
    }
    var wavBlob = buildWavBlob(list);
    return blobToBase64(wavBlob).then(function (b64) {
      return { mime_type: "audio/wav", data: b64, bytes: wavBlob.size || 0 };
    });
  }

  function playChime(kind, existingCtx) {
    var ctx = existingCtx || null;
    var createdTemp = false;
    var tempClosed = false;
    var closeTimer = null;
    function closeTempCtx() {
      if (!createdTemp || tempClosed) return;
      tempClosed = true;
      if (closeTimer) { clearTimeout(closeTimer); closeTimer = null; }
      if (ctx && typeof ctx.close === "function") {
        try {
          var cp = ctx.close();
          if (cp && typeof cp.catch === "function") cp.catch(function () {});
        } catch (_eClose) {}
      }
    }
    try {
      if (!ctx) {
        var AC = root.AudioContext || root.webkitAudioContext;
        if (!AC) return false;
        ctx = new AC();
        createdTemp = true;
      }
      if (ctx.state === "suspended" && typeof ctx.resume === "function") ctx.resume().catch(function () {});
      var now = ctx.currentTime || 0;
      var freqs = kind === "stop" ? [523, 392] : [660, 880];
      var lastOsc = null;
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
        lastOsc = osc;
      }
      if (createdTemp) {
        if (lastOsc) lastOsc.onended = closeTempCtx;
        if (typeof setTimeout === "function") closeTimer = setTimeout(closeTempCtx, 420);
      }
      return !!lastOsc;
    } catch (_e) {
      closeTempCtx();
      return false;
    }
  }

  function mapKwsEndSampleToLocal(kwsEnd, ringFrames, localSamplesTotal) {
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

  function collectPostWakeFrames(boundaryLocal, ringFrames) {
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

  function fetchJsonWithCsrf(url, opts) {
    var o = opts || {};
    function attempt(retried) {
      var hdrs = Object.assign({}, o.headers || {});
      if (o.json !== false && !hdrs["Content-Type"]) hdrs["Content-Type"] = "application/json";
      var tok = typeof o.getCsrf === "function" ? o.getCsrf() : "";
      if (tok) hdrs["X-CSRF-Token"] = tok;
      return root.fetch(url, {
        method: o.method || "POST",
        credentials: "same-origin",
        headers: hdrs,
        body: o.body,
        signal: o.signal,
      }).then(function (r) {
        if (r && r.status === 403 && !retried && typeof o.refreshCsrf === "function") {
          return o.refreshCsrf().then(function (nt) { return nt ? attempt(true) : r; });
        }
        return r;
      });
    }
    return attempt(false);
  }

  function releaseCaptureGraph(g) {
    if (!g) return;
    if (g.captureNode) {
      try { if (g.captureNode.port) g.captureNode.port.postMessage({ type: "stop" }); g.captureNode.disconnect(); } catch (_e2) {}
      g.captureNode = null;
    }
    if (g.scriptNode) {
      try { g.scriptNode.onaudioprocess = null; g.scriptNode.disconnect(); } catch (_e3) {}
      g.scriptNode = null;
    }
    if (g.zeroGain) {
      try { g.zeroGain.disconnect(); } catch (_e4) {}
      g.zeroGain = null;
    }
    if (g.micSource) {
      try { g.micSource.disconnect(); } catch (_e5) {}
      g.micSource = null;
    }
    if (g.micStream) {
      try {
        var tracks = g.micStream.getTracks ? g.micStream.getTracks() : [];
        for (var i = 0; i < tracks.length; i++) tracks[i].stop();
      } catch (_e6) {}
      g.micStream = null;
    }
    if (g.audioCtx) {
      try { g.audioCtx.close(); } catch (_e7) {}
      g.audioCtx = null;
    }
    g.downsampler = null;
  }

  function setupCaptureGraph(g, opts) {
    var nav = root.navigator || (typeof navigator !== "undefined" ? navigator : null);
    if (!nav || !nav.mediaDevices || !nav.mediaDevices.getUserMedia || !g.audioCtx) {
      return Promise.reject(new Error("当前浏览器不支持麦克风音频采集"));
    }
    var frameSamples = opts.frameSamples || 640;
    return nav.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } }).then(function (stream) {
      if (!opts.isStillStarting()) {
        try { stream.getTracks().forEach(function (t) { t.stop(); }); } catch (_e) {}
        return;
      }
      if (g.audioCtx && g.audioCtx.state === "suspended" && typeof g.audioCtx.resume === "function") {
        g.audioCtx.resume().catch(function () {});
      }
      g.micStream = stream;
      var tracks = stream.getAudioTracks ? stream.getAudioTracks() : [];
      if (tracks[0]) {
        tracks[0].onended = function () { if (opts.isCaptureAlive()) opts.onTrackEnded(); };
      }
      g.micSource = g.audioCtx.createMediaStreamSource(stream);
      g.zeroGain = g.audioCtx.createGain();
      g.zeroGain.gain.value = 0;

      function bindWorklet() {
        var AWN = root.AudioWorkletNode;
        if (!AWN || !g.audioCtx.audioWorklet || typeof g.audioCtx.audioWorklet.addModule !== "function") {
          return Promise.reject(new Error("no_worklet"));
        }
        return g.audioCtx.audioWorklet.addModule(opts.workletUrl).then(function () {
          if (!opts.isStillStarting()) return;
          g.captureNode = new AWN(g.audioCtx, "hetian-capture-processor", {
            numberOfInputs: 1,
            numberOfOutputs: 1,
            channelCount: 1,
            processorOptions: { inputSampleRate: g.audioCtx.sampleRate, targetRate: SAMPLE_RATE, frameSamples: frameSamples },
          });
          g.captureNode.port.onmessage = function (ev) {
            var m = ev && ev.data;
            if (!m || m.type !== "pcm" || !opts.isCaptureAlive()) return;
            opts.onPcm(m.buffer, m.rms);
          };
          g.micSource.connect(g.captureNode);
          g.captureNode.connect(g.zeroGain);
          g.zeroGain.connect(g.audioCtx.destination);
        });
      }

      return bindWorklet().catch(function () {
        if (!opts.isStillStarting()) return;
        if (!root.DeskAILiveAudio || !root.DeskAILiveAudio._dsp || !g.audioCtx.createScriptProcessor) {
          throw new Error("缺少音频重采样处理器");
        }
        g.downsampler = new root.DeskAILiveAudio._dsp.StatefulDownsampler(g.audioCtx.sampleRate, SAMPLE_RATE, frameSamples);
        g.scriptNode = g.audioCtx.createScriptProcessor(2048, 1, 1);
        g.scriptNode.onaudioprocess = function (ev) {
          if (!opts.isCaptureAlive()) return;
          var ch = ev.inputBuffer.getChannelData(0);
          var frames = g.downsampler.push(ch);
          for (var i = 0; i < frames.length; i++) opts.onPcm(frames[i].buffer, frames[i].rms);
        };
        g.micSource.connect(g.scriptNode);
        g.scriptNode.connect(g.zeroGain);
        g.zeroGain.connect(g.audioCtx.destination);
      });
    });
  }

  function createReplyPlayer(opts) {
    function prewarm() {}
    function play(onDone) {
      // 废除播报「我在」及其静音屏蔽窗，改为零静音轻耳标音避免抢话吞首字（ADR-0027）
      var played = false;
      if (opts.isReplyEnabled()) {
        played = !!playChime("wake", opts.getAudioCtx());
      }
      if (onDone) onDone();
      return played;
    }
    return { prewarm: prewarm, play: play };
  }

  function createAudioUnlock(opts) {
    var bound = false;
    var handler = null;
    function unbind() {
      if (!bound) return;
      bound = false;
      var h = handler;
      handler = null;
      if (typeof document !== "undefined" && document.removeEventListener && h) {
        document.removeEventListener("pointerdown", h, true);
        document.removeEventListener("keydown", h, true);
      }
    }
    function bind() {
      var ctx = opts.getAudioCtx();
      if (bound || !ctx || ctx.state !== "suspended") return;
      if (typeof document === "undefined" || !document.addEventListener) return;
      bound = true;
      var onUnlocked = function () {
        var c = opts.getAudioCtx();
        if (!c || c.state !== "running") return;
        unbind();
        if (opts.onUnlocked) opts.onUnlocked();
      };
      handler = function () {
        var c = opts.getAudioCtx();
        if (!c) { unbind(); return; }
        if (c.state === "running") { onUnlocked(); return; }
        if (typeof c.resume === "function") c.resume().then(onUnlocked).catch(function () {});
      };
      try { ctx.onstatechange = onUnlocked; } catch (_e) {}
      document.addEventListener("pointerdown", handler, true);
      document.addEventListener("keydown", handler, true);
    }
    return { bind: bind, unbind: unbind };
  }

  function uploadLocalTranscribe(wavBlob, opts) {
    var fd = new FormData();
    fd.append("file", wavBlob, "wake.wav");
    var isPartial = !!(opts && opts.partial);
    if (isPartial) fd.append("partial", "1");
    var endpoint = "/api/voice-order/local-transcribe" + (isPartial ? "?partial=1" : "");
    function attempt(retried) {
      if (opts.isCancelled && opts.isCancelled()) return Promise.resolve(null);
      var ctrl = typeof root.AbortController === "function" ? new root.AbortController() : null;
      if (opts.onAbortCtrl) opts.onAbortCtrl(ctrl);
      var hdrs = {};
      var tok = opts.getCsrf ? opts.getCsrf() : "";
      if (tok) hdrs["X-CSRF-Token"] = tok;
      return root.fetch(endpoint, {
        method: "POST",
        credentials: "same-origin",
        headers: hdrs,
        body: fd,
        signal: ctrl ? ctrl.signal : undefined,
      }).then(function (r) {
        if (opts.isCancelled && opts.isCancelled()) return null;
        if (r && r.status === 403 && !retried && opts.refreshCsrf) {
          return opts.refreshCsrf().then(function (nt) {
            if (opts.isCancelled && opts.isCancelled()) return null;
            if (!nt) throw new Error("csrf_refresh_failed");
            return attempt(true);
          });
        }
        return r.json().catch(function () { return { ok: false, text: "" }; });
      });
    }
    return attempt(false);
  }

  function createLivePreBuffer(opts) {
    var maxFrames = (opts && opts.maxFrames) || 75;
    var active = false, capturing = false, captureGen = -1, frames = [], voicedCount = 0, safetyTimer = null;
    function clear(releaseAudio) {
      if (safetyTimer) { clearTimeout(safetyTimer); safetyTimer = null; }
      active = false; capturing = false; captureGen = -1; frames = []; voicedCount = 0;
      if (releaseAudio && opts.releaseAudioAndWs) opts.releaseAudioAndWs();
    }
    function push(int16, rms) {
      if (!active || !capturing) return;
      frames.push({ int16: int16, rms: rms });
      if (rms >= VAD_SPEECH_RMS) voicedCount += 1;
      while (frames.length > maxFrames) {
        var dropped = frames.shift();
        if (dropped && dropped.rms >= VAD_SPEECH_RMS && voicedCount > 0) voicedCount -= 1;
      }
    }
    function startCapture(prevCaptureGen, seedFrames, armSafetyFn) {
      clear(false);
      if (Array.isArray(seedFrames)) {
        for (var i = 0; i < seedFrames.length; i++) {
          var sf = seedFrames[i];
          if (!sf || !sf.int16) continue;
          var r = Number(sf.rms) || 0;
          frames.push({ int16: sf.int16, rms: r });
          if (r >= VAD_SPEECH_RMS) voicedCount += 1;
        }
        while (frames.length > maxFrames) {
          var drp = frames.shift();
          if (drp && drp.rms >= VAD_SPEECH_RMS && voicedCount > 0) voicedCount -= 1;
        }
      }
      active = true; capturing = true; captureGen = prevCaptureGen;
      if (armSafetyFn) {
        var ms = (Number(root.__DESK_WAKE_PRE_SAFETY_MS) > 0) ? Number(root.__DESK_WAKE_PRE_SAFETY_MS) : 5000;
        safetyTimer = setTimeout(function () { safetyTimer = null; armSafetyFn(); }, ms);
      }
    }
    function consume(isLiveHandoff) {
      if (!active) {
        if (isLiveHandoff && opts.releaseAudioAndWs) opts.releaseAudioAndWs();
        return [];
      }
      var out = [], firstIdx = -1;
      for (var i = 0; i < frames.length; i++) {
        if (frames[i] && frames[i].rms >= VAD_SPEECH_RMS) { firstIdx = i; break; }
      }
      if (voicedCount >= 1 && firstIdx >= 0) {
        for (var j = Math.max(0, firstIdx - 2); j < frames.length; j++) {
          var fr = frames[j];
          if (fr && fr.int16 && fr.int16.length > 0) out.push(fr.int16.slice().buffer);
        }
      }
      clear(true);
      return out;
    }
    return {
      isCapturing: function () { return capturing; },
      isActive: function () { return active; },
      getCaptureGen: function () { return captureGen; },
      stopCapturing: function () { capturing = false; captureGen = -1; },
      clear: clear,
      push: push,
      startCapture: startCapture,
      consume: consume,
    };
  }

  function updateNoiseFloor(floor, rms) {
    var f = Number(floor) > 0 ? Number(floor) : 0.008, r = Number(rms) || 0;
    return (r > 0 && r < 0.08) ? (f * 0.94 + r * 0.06) : f;
  }
  function computeDynamicVadRms(baseVad, noiseFloor, peakRms) {
    var base = Math.max(Number(baseVad) || 0.022, Math.min(0.065, (Number(noiseFloor) || 0.008) * 2.35)), pk = Number(peakRms) || 0;
    return pk > 0.06 ? Math.max(base, Math.min(0.065, pk * 0.25)) : base;
  }
  function isInterimStagnant(opts) {
    var o = opts || {}, win = o.recentRms || [], avg = 0, mn = 1, mx = 0, eff = Number(o.effVad) || 0.022;
    if (!win.length || (o.now - o.startAt) < 1600) return false;
    for (var i = 0; i < win.length; i++) { avg += win[i]; if (win[i] < mn) mn = win[i]; if (win[i] > mx) mx = win[i]; }
    avg /= win.length;
    var spread = mx - mn, steadyNoise = win.length >= 28 && spread < 0.010 && mn >= eff && o.lastSpeechAt && (o.now - o.lastSpeechAt) < 420 && mx < Math.min(0.042, Math.max(eff * 1.65, (Number(o.peakRms) || 0) * 0.45));
    if (steadyNoise) return true;
    if (!o.hasDraft || !o.changedAt || (o.now - o.changedAt) < 1650 || (o.now - o.startAt) < 2000) return false;
    if (o.lastSpeechAt && (o.now - o.lastSpeechAt) < 420 && (avg >= eff || spread >= 0.012)) return false;
    if (mn < eff && (o.now - o.changedAt) < Math.max(2400, (Number(o.silMs) || 1400) + 300)) return false;
    return avg < Math.max(eff * 1.4, (Number(o.peakRms) || 0) * 0.38);
  }

  root.DeskAIWakeAudio = {
    SAMPLE_RATE: SAMPLE_RATE,
    VAD_SPEECH_RMS: VAD_SPEECH_RMS,
    updateNoiseFloor: updateNoiseFloor, computeDynamicVadRms: computeDynamicVadRms, isInterimStagnant: isInterimStagnant,
    isTradeUtteranceBlockedInFollowup: isTradeUtteranceBlockedInFollowup,
    hasTradeUtteranceCue: function (text) { return TRADE_FOLLOWUP_RE.test(String(text || "").trim()); },
    escapeRegExp: escapeRegExp,
    stripLeadingWakePhrase: stripLeadingWakePhrase,
    isStopPhrase: isStopPhrase,
    isOpenLivePhrase: isOpenLivePhrase,
    buildWavBlob: buildWavBlob,
    blobToBase64: blobToBase64,
    pcmFramesToWavAudio: pcmFramesToWavAudio,
    playChime: playChime,
    mapKwsEndSampleToLocal: mapKwsEndSampleToLocal,
    collectPostWakeFrames: collectPostWakeFrames,
    hasPostWakeCommandSpeech: hasPostWakeCommandSpeech,
    queryMicPermissionState: queryMicPermissionState,
    fetchJsonWithCsrf: fetchJsonWithCsrf,
    setupCaptureGraph: setupCaptureGraph,
    releaseCaptureGraph: releaseCaptureGraph,
    createReplyPlayer: createReplyPlayer,
    createAudioUnlock: createAudioUnlock,
    uploadLocalTranscribe: uploadLocalTranscribe,
    createLivePreBuffer: createLivePreBuffer,
  };
})(typeof window !== "undefined" ? window : globalThis);
