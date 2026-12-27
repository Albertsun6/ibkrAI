/* 合天 Gemini 4 Live 主线程音频控制器：优先 AudioWorklet 独立线程，异常或旧环境平滑降级；严格隔离代际与静音 epoch。 */
(function (root) {
  "use strict";

  var DEFAULT_WORKLET_URL = "/static/ai-live-worklet.js";
  var INPUT_TARGET_RATE = 16000;
  var CAPTURE_FRAME_SAMPLES = 640; // 40ms @ 16kHz = 1280 字节 Int16LE
  var DEFAULT_OUTPUT_RATE = 24000;

  function clampUnit(v) {
    var n = Number(v);
    if (!isFinite(n) || n <= 0) return 0;
    return n >= 1 ? 1 : n;
  }

  function base64ToArrayBuffer(b64) {
    if (!b64 || typeof b64 !== "string") return new ArrayBuffer(0);
    var bin = atob(b64);
    var len = bin.length;
    var out = new Uint8Array(len);
    for (var i = 0; i < len; i++) out[i] = bin.charCodeAt(i) & 0xff;
    return out.buffer;
  }

  function arrayBufferToBase64(bufOrView) {
    if (!bufOrView) return "";
    var bytes = bufOrView instanceof Uint8Array
      ? bufOrView
      : new Uint8Array(bufOrView.buffer ? bufOrView.buffer : bufOrView);
    var bin = "";
    var chunk = 0x4000;
    for (var i = 0; i < bytes.length; i += chunk) {
      bin += String.fromCharCode.apply(null, bytes.subarray(i, Math.min(bytes.length, i + chunk)));
    }
    return btoa(bin);
  }

  function decodeInt16LEToFloat32(bufOrView) {
    var bytes = bufOrView instanceof Uint8Array
      ? bufOrView
      : new Uint8Array(bufOrView && bufOrView.buffer ? bufOrView.buffer : bufOrView || 0);
    var len = bytes.length >> 1;
    var f32 = new Float32Array(len);
    for (var i = 0; i < len; i++) {
      var lo = bytes[i * 2];
      var hi = bytes[i * 2 + 1];
      var s = (hi << 8) | lo;
      if (s >= 0x8000) s -= 0x10000;
      f32[i] = s / 32768;
    }
    return f32;
  }

  /* 供 ScriptProcessor 回退路径与单测使用的同算法跨块抗混叠降采样器 */
  function StatefulDownsampler(inRate, outRate, frameSamples) {
    this.inRate = Math.max(8000, Number(inRate) || 48000);
    this.outRate = Math.max(8000, Number(outRate) || INPUT_TARGET_RATE);
    this.frameSamples = Math.max(160, Number(frameSamples) || CAPTURE_FRAME_SAMPLES);
    this.ratio = this.inRate / this.outRate;
    this.dcPrevX = 0;
    this.dcPrevY = 0;
    this.useLpf = this.inRate > this.outRate;
    var fc = Math.min(7200, this.outRate * 0.45, this.inRate * 0.45);
    var w0 = (2 * Math.PI * fc) / this.inRate;
    var cosW = Math.cos(w0);
    var sinW = Math.sin(w0);
    var alpha = sinW / (2 * Math.SQRT1_2);
    var a0 = 1 + alpha;
    this.b0 = (1 - cosW) / 2 / a0;
    this.b1 = (1 - cosW) / a0;
    this.b2 = this.b0;
    this.a1 = (-2 * cosW) / a0;
    this.a2 = (1 - alpha) / a0;
    this.x1 = 0;
    this.x2 = 0;
    this.y1 = 0;
    this.y2 = 0;
    this.boxRem = this.ratio;
    this.boxAcc = 0;
    this.upPhase = 0;
    this.upPrev = 0;
    this.frameBytes = new Uint8Array(this.frameSamples * 2);
    this.frameLen = 0;
    this.rmsAcc = 0;
    this.rmsCount = 0;
  }

  StatefulDownsampler.prototype.reset = function () {
    this.boxRem = this.ratio;
    this.boxAcc = 0;
    this.upPhase = 0;
    this.upPrev = 0;
    this.frameLen = 0;
    this.rmsAcc = 0;
    this.rmsCount = 0;
  };

  StatefulDownsampler.prototype._emit = function (sample, framesOut) {
    var clamped = sample < -1 ? -1 : sample > 1 ? 1 : sample;
    var iv = clamped < 0 ? Math.round(clamped * 32768) : Math.round(clamped * 32767);
    if (iv < -32768) iv = -32768;
    if (iv > 32767) iv = 32767;
    var off = this.frameLen * 2;
    this.frameBytes[off] = iv & 0xff;
    this.frameBytes[off + 1] = (iv >> 8) & 0xff;
    this.frameLen++;
    this.rmsAcc += clamped * clamped;
    this.rmsCount++;
    if (this.frameLen >= this.frameSamples) {
      var rms = this.rmsCount > 0 ? Math.sqrt(this.rmsAcc / this.rmsCount) : 0;
      var buf = this.frameBytes.buffer;
      this.frameBytes = new Uint8Array(this.frameSamples * 2);
      this.frameLen = 0;
      this.rmsAcc = 0;
      this.rmsCount = 0;
      framesOut.push({ buffer: buf, rms: rms });
    }
  };

  StatefulDownsampler.prototype.push = function (f32) {
    var frames = [];
    if (!f32 || !f32.length) return frames;
    var n = f32.length;
    for (var i = 0; i < n; i++) {
      var raw = f32[i];
      var x = Number.isFinite(raw) ? raw : 0;
      var hp = x - this.dcPrevX + 0.995 * this.dcPrevY;
      this.dcPrevX = x;
      this.dcPrevY = hp;
      var v = hp;
      if (this.useLpf) {
        v = this.b0 * hp + this.b1 * this.x1 + this.b2 * this.x2 - this.a1 * this.y1 - this.a2 * this.y2;
        this.x2 = this.x1;
        this.x1 = hp;
        this.y2 = this.y1;
        this.y1 = v;
      }
      if (this.ratio > 1.0001) {
        var w = 1.0;
        while (w > 1e-9) {
          var take = w < this.boxRem ? w : this.boxRem;
          this.boxAcc += v * take;
          this.boxRem -= take;
          w -= take;
          if (this.boxRem <= 1e-9) {
            this._emit(this.boxAcc / this.ratio, frames);
            this.boxAcc = 0;
            this.boxRem += this.ratio;
          }
        }
      } else if (Math.abs(this.ratio - 1.0) <= 1e-4) {
        this._emit(v, frames);
      } else {
        while (this.upPhase < 1.0) {
          this._emit(this.upPrev + (v - this.upPrev) * this.upPhase, frames);
          this.upPhase += this.ratio;
        }
        this.upPhase -= 1.0;
        this.upPrev = v;
      }
    }
    return frames;
  };

  function createSession(options) {
    var opts = options || {};
    var workletUrl = String(opts.workletUrl || DEFAULT_WORKLET_URL);
    var audioCtx = null;
    var micStream = null;
    var micSource = null;
    var captureNode = null;
    var playbackNode = null;
    var zeroGain = null;
    var scriptNode = null;
    var playGain = null;
    var playNodes = [];
    var playSchedule = [];
    var fallbackMeterTimer = null;
    var playNextTime = 0;
    var playSampleRate = DEFAULT_OUTPUT_RATE;
    var pendingChunks = [];

    var mode = "pending"; // "worklet" | "fallback" | "stopped"
    var stopped = false;
    var muted = false;
    var muteEpoch = 0;

    function safeDisconnect(node) {
      if (!node) return;
      try { if (node.port) node.port.onmessage = null; } catch (_e) {}
      try { if (node.port) node.port.postMessage({ type: "stop" }); } catch (_e) {}
      try { node.onaudioprocess = null; } catch (_e) {}
      try { node.disconnect(); } catch (_e) {}
    }

    function teardownNodes() {
      clearFallbackPlayback(false);
      safeDisconnect(captureNode);
      safeDisconnect(playbackNode);
      safeDisconnect(scriptNode);
      safeDisconnect(zeroGain);
      safeDisconnect(playGain);
      safeDisconnect(micSource);
      captureNode = null;
      playbackNode = null;
      scriptNode = null;
      zeroGain = null;
      playGain = null;
      micSource = null;
    }

    function emitFallbackLevel() {
      if (stopped || typeof opts.onPlaybackLevel !== "function") return;
      var t = audioCtx ? audioCtx.currentTime : 0;
      while (playSchedule.length && playSchedule[0].endAt <= t) playSchedule.shift();
      if (!playSchedule.length) {
        if (fallbackMeterTimer) { clearInterval(fallbackMeterTimer); fallbackMeterTimer = null; }
        return;
      }
      var cur = null;
      for (var i = 0; i < playSchedule.length; i++) {
        if (playSchedule[i].startAt <= t && t < playSchedule[i].endAt) { cur = playSchedule[i]; break; }
      }
      if (!cur && playSchedule[0].startAt <= t + 0.025) cur = playSchedule[0];
      if (cur) {
        var remainMs = Math.max(0, Math.round((playSchedule[playSchedule.length - 1].endAt - t) * 1000));
        opts.onPlaybackLevel({ active: true, rms: cur.rms, queuedMs: remainMs, overflowDropped: 0, turnId: cur.turnId });
      }
    }

    function clearFallbackPlayback(fade) {
      var oldGain = playGain;
      var oldNodes = playNodes;
      playNodes = [];
      playSchedule = [];
      if (fallbackMeterTimer) { clearInterval(fallbackMeterTimer); fallbackMeterTimer = null; }
      if (audioCtx) playNextTime = audioCtx.currentTime;
      if (fade && oldGain && audioCtx && oldNodes.length) {
        try {
          var now = audioCtx.currentTime;
          oldGain.gain.cancelScheduledValues(now);
          oldGain.gain.setValueAtTime(oldGain.gain.value, now);
          oldGain.gain.linearRampToValueAtTime(0.0, now + 0.008);
          for (var i = 0; i < oldNodes.length; i++) {
            try { oldNodes[i].stop(now + 0.01); } catch (_e) { try { oldNodes[i].stop(); } catch (_e2) {} }
          }
          playGain = audioCtx.createGain();
          playGain.gain.value = 1;
          playGain.connect(audioCtx.destination);
          setTimeout(function () {
            for (var k = 0; k < oldNodes.length; k++) {
              try { oldNodes[k].disconnect(); } catch (_e3) {}
            }
            try { oldGain.disconnect(); } catch (_e4) {}
          }, 30);
          return;
        } catch (_e5) {}
      }
      for (var j = 0; j < oldNodes.length; j++) {
        try { oldNodes[j].stop(); } catch (_e6) {}
        try { oldNodes[j].disconnect(); } catch (_e7) {}
      }
    }

    function stopTracks() {
      if (!micStream) return;
      try {
        var tracks = micStream.getTracks ? micStream.getTracks() : [];
        for (var i = 0; i < tracks.length; i++) {
          try { tracks[i].onended = null; } catch (_e) {}
          try { tracks[i].stop(); } catch (_e) {}
        }
      } catch (_e) {}
      micStream = null;
    }

    function stop() {
      if (stopped) return;
      stopped = true;
      mode = "stopped";
      muteEpoch++;
      teardownNodes();
      stopTracks();
      if (audioCtx) {
        var ctx = audioCtx;
        audioCtx = null;
        try { ctx.close(); } catch (_e) {}
      }
    }

    function unlockAudioContext() {
      if (stopped) return false;
      var AC = root.AudioContext || root.webkitAudioContext;
      if (!AC) return false;
      try {
        if (!audioCtx) {
          audioCtx = new AC({ latencyHint: "interactive" });
          playNextTime = audioCtx.currentTime;
        }
        if (audioCtx.state === "suspended" && typeof audioCtx.resume === "function") {
          var p = audioCtx.resume();
          if (p && typeof p.catch === "function") p.catch(function () {});
        }
        return true;
      } catch (_e) {
        return false;
      }
    }

    function initWorkletNodes() {
      var AWN = root.AudioWorkletNode;
      if (!AWN) throw new Error("缺少 AudioWorkletNode");
      captureNode = new AWN(audioCtx, "hetian-capture-processor", {
        numberOfInputs: 1,
        numberOfOutputs: 1,
        channelCount: 1,
        processorOptions: {
          inputSampleRate: audioCtx.sampleRate,
          targetRate: INPUT_TARGET_RATE,
          frameSamples: CAPTURE_FRAME_SAMPLES,
        },
      });
      playbackNode = new AWN(audioCtx, "hetian-playback-processor", {
        numberOfInputs: 0,
        numberOfOutputs: 1,
        channelCount: 1,
        processorOptions: {
          outputSampleRate: audioCtx.sampleRate,
          inputSampleRate: playSampleRate,
          ringCapacity: 720000,
        },
      });
      zeroGain = audioCtx.createGain();
      zeroGain.gain.value = 0;
      micSource = audioCtx.createMediaStreamSource(micStream);

      captureNode.port.onmessage = function (ev) {
        var msg = ev && ev.data;
        if (!msg || stopped) return;
        if (msg.type === "pcm") {
          if (muted || msg.epoch !== muteEpoch) return;
          if (typeof opts.onCaptureLevel === "function") opts.onCaptureLevel(clampUnit(msg.rms));
          if (typeof opts.onPcmChunk === "function") opts.onPcmChunk(msg.buffer, clampUnit(msg.rms), msg.epoch);
        } else if (msg.type === "capture_level") {
          if (msg.epoch === muteEpoch && typeof opts.onCaptureLevel === "function") {
            opts.onCaptureLevel(muted ? 0 : clampUnit(msg.rms));
          }
        }
      };
      playbackNode.port.onmessage = function (ev) {
        var msg = ev && ev.data;
        if (!msg || stopped || msg.type !== "playback") return;
        if (typeof opts.onPlaybackLevel === "function") {
          opts.onPlaybackLevel({
            active: !!msg.active,
            rms: clampUnit(msg.rms),
            queuedMs: Number(msg.queuedMs) || 0,
            overflowDropped: Number(msg.overflowDropped) || 0,
            turnId: msg.turnId != null ? msg.turnId : null,
          });
        }
      };

      micSource.connect(captureNode);
      captureNode.connect(zeroGain);
      zeroGain.connect(audioCtx.destination);
      playbackNode.connect(audioCtx.destination);

      if (muted) {
        captureNode.port.postMessage({ type: "mute", muted: true, epoch: muteEpoch });
      }
      mode = "worklet";
      if (typeof opts.onCaptureReady === "function") {
        try { opts.onCaptureReady("worklet"); } catch (_eCap) {}
      }
      if (typeof opts.onModeChange === "function") opts.onModeChange("worklet");
      flushPendingChunks();
    }

    function flushPendingChunks() {
      if (!pendingChunks.length || stopped || mode === "pending") return;
      var q = pendingChunks;
      pendingChunks = [];
      for (var i = 0; i < q.length; i++) {
        enqueuePcm24k(q[i].buf, q[i].rate, q[i].turnId);
      }
    }

    function initFallbackNodes() {
      teardownNodes();
      if (stopped || !audioCtx || !micStream) return;
      var downsampler = new StatefulDownsampler(audioCtx.sampleRate, INPUT_TARGET_RATE, CAPTURE_FRAME_SAMPLES);
      micSource = audioCtx.createMediaStreamSource(micStream);
      zeroGain = audioCtx.createGain();
      zeroGain.gain.value = 0;
      playGain = audioCtx.createGain();
      playGain.gain.value = 1;
      playGain.connect(audioCtx.destination);

      scriptNode = audioCtx.createScriptProcessor(2048, 1, 1);
      var myEpochRef = function () { return muteEpoch; };
      scriptNode.onaudioprocess = function (ae) {
        if (stopped || muted) {
          downsampler.reset();
          if (typeof opts.onCaptureLevel === "function") opts.onCaptureLevel(0);
          return;
        }
        var curEpoch = myEpochRef();
        var ch = ae.inputBuffer.getChannelData(0);
        var frames = downsampler.push(ch);
        for (var i = 0; i < frames.length; i++) {
          if (stopped || muted || muteEpoch !== curEpoch) return;
          var fr = frames[i];
          if (typeof opts.onCaptureLevel === "function") opts.onCaptureLevel(clampUnit(fr.rms));
          if (typeof opts.onPcmChunk === "function") opts.onPcmChunk(fr.buffer, clampUnit(fr.rms), curEpoch);
        }
      };
      micSource.connect(scriptNode);
      scriptNode.connect(zeroGain);
      zeroGain.connect(audioCtx.destination);
      mode = "fallback";
      if (typeof opts.onCaptureReady === "function") {
        try { opts.onCaptureReady("fallback"); } catch (_eCapFb) {}
      }
      if (typeof opts.onModeChange === "function") opts.onModeChange("fallback");
      flushPendingChunks();
    }

    function start() {
      if (stopped) return Promise.reject(new Error("会话已停止"));
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        return Promise.reject(new Error("当前浏览器不支持麦克风采集"));
      }
      if (!unlockAudioContext()) {
        return Promise.reject(new Error("当前浏览器不支持 Web Audio"));
      }
      return navigator.mediaDevices
        .getUserMedia({
          audio: {
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
            channelCount: 1,
          },
        })
        .then(function (stream) {
          if (stopped || !audioCtx) {
            var ts = stream.getTracks ? stream.getTracks() : [];
            for (var i = 0; i < ts.length; i++) { try { ts[i].stop(); } catch (_e) {} }
            return { mode: "stopped" };
          }
          micStream = stream;
          var tracks = stream.getAudioTracks ? stream.getAudioTracks() : [];
          for (var j = 0; j < tracks.length; j++) {
            tracks[j].onended = function () {
              if (stopped) return;
              stop();
              if (typeof opts.onEnded === "function") opts.onEnded("麦克风输入已断开");
            };
          }

          if (audioCtx.state === "suspended" && typeof audioCtx.resume === "function") {
            audioCtx.resume().catch(function () {});
          }

          var hasWorklet = !!(audioCtx.audioWorklet && typeof audioCtx.audioWorklet.addModule === "function" && root.AudioWorkletNode);
          if (!hasWorklet) {
            initFallbackNodes();
            return { mode: mode, contextState: audioCtx.state };
          }
          return audioCtx.audioWorklet
            .addModule(workletUrl)
            .then(function () {
              if (stopped || !audioCtx) return { mode: "stopped" };
              try {
                initWorkletNodes();
              } catch (_err) {
                teardownNodes();
                if (!stopped) initFallbackNodes();
              }
              return { mode: mode, contextState: audioCtx ? audioCtx.state : "closed" };
            })
            .catch(function () {
              teardownNodes();
              if (stopped || !audioCtx) return { mode: "stopped" };
              initFallbackNodes();
              return { mode: mode, contextState: audioCtx.state };
            });
        });
    }

    function setMuted(nextMuted) {
      var target = !!nextMuted;
      if (target === muted) return false;
      // 严格静音顺序：先同步提升主线程 epoch 并封死转发，再通知 Worklet，最后发 1 次 stream_end
      muted = target;
      muteEpoch++;
      if (captureNode && captureNode.port) {
        try { captureNode.port.postMessage({ type: "mute", muted: muted, epoch: muteEpoch }); } catch (_e) {}
      }
      if (typeof opts.onCaptureLevel === "function") opts.onCaptureLevel(0);
      if (muted && typeof opts.onStreamEnd === "function") {
        opts.onStreamEnd();
      }
      return true;
    }

    function enqueuePcm24k(dataOrB64, sampleRate, turnId) {
      if (stopped || !audioCtx || !dataOrB64) return;
      if (typeof sampleRate === "number" && isFinite(sampleRate) && sampleRate >= 8000 && sampleRate <= 96000) {
        setOutputSampleRate(sampleRate);
      }
      var buf = typeof dataOrB64 === "string"
        ? base64ToArrayBuffer(dataOrB64)
        : (dataOrB64 instanceof ArrayBuffer ? dataOrB64 : (dataOrB64.buffer ? dataOrB64.buffer.slice(dataOrB64.byteOffset, dataOrB64.byteOffset + dataOrB64.byteLength) : null));
      if (!buf || buf.byteLength < 2) return;

      if (mode === "pending") {
        if (pendingChunks.length < 32) pendingChunks.push({ buf: buf, rate: playSampleRate, turnId: turnId });
        return;
      }

      if (mode === "worklet" && playbackNode && playbackNode.port) {
        try {
          playbackNode.port.postMessage({ type: "pcm16", buffer: buf, turnId: turnId }, [buf]);
        } catch (_e) {}
        return;
      }

      if (mode === "fallback" && playGain) {
        var f32 = decodeInt16LEToFloat32(buf);
        if (!f32.length) return;
        try {
          var now = audioCtx.currentTime;
          if (playGain.gain.value < 0.99) {
            playGain.gain.cancelScheduledValues(now);
            playGain.gain.setValueAtTime(1.0, now);
          }
          var ab = audioCtx.createBuffer(1, f32.length, playSampleRate);
          ab.getChannelData(0).set(f32);
          var src = audioCtx.createBufferSource();
          src.buffer = ab;
          src.connect(playGain);
          var startAt = Math.max(now + 0.015, playNextTime);
          var endAt = startAt + ab.duration;
          var s2 = 0;
          for (var k = 0; k < f32.length; k++) s2 += f32[k] * f32[k];
          var chunkRms = clampUnit(Math.sqrt(s2 / f32.length));
          var schedItem = { startAt: startAt, endAt: endAt, rms: chunkRms, src: src, turnId: turnId != null ? turnId : null };
          src.start(startAt);
          playNextTime = endAt;
          playNodes.push(src);
          playSchedule.push(schedItem);
          src.onended = function () {
            var idx = playNodes.indexOf(src);
            if (idx >= 0) playNodes.splice(idx, 1);
            var sIdx = playSchedule.indexOf(schedItem);
            if (sIdx >= 0) playSchedule.splice(sIdx, 1);
            if (playNodes.length === 0) {
              if (fallbackMeterTimer) { clearInterval(fallbackMeterTimer); fallbackMeterTimer = null; }
              if (!stopped && typeof opts.onPlaybackLevel === "function") {
                opts.onPlaybackLevel({ active: false, rms: 0, queuedMs: 0, overflowDropped: 0 });
              }
            } else {
              emitFallbackLevel();
            }
          };
          if (!fallbackMeterTimer && typeof setInterval === "function") {
            fallbackMeterTimer = setInterval(emitFallbackLevel, 60);
          }
          emitFallbackLevel();
        } catch (_e) {}
      }
    }

    function setOutputSampleRate(rate) {
      var r = Number(rate);
      if (!isFinite(r) || r < 8000 || r > 96000 || r === playSampleRate) return;
      playSampleRate = r;
      if (playbackNode && playbackNode.port) {
        try { playbackNode.port.postMessage({ type: "rate", sampleRate: r }); } catch (_e) {}
      }
    }

    function clearPlayback() {
      pendingChunks = [];
      if (mode === "worklet" && playbackNode && playbackNode.port) {
        try { playbackNode.port.postMessage({ type: "clear" }); } catch (_e) {}
      } else {
        clearFallbackPlayback(true);
      }
      if (typeof opts.onPlaybackLevel === "function") {
        opts.onPlaybackLevel({ active: false, rms: 0, queuedMs: 0, overflowDropped: 0 });
      }
    }

    function drainPlayback() {
      if (mode === "worklet" && playbackNode && playbackNode.port) {
        try { playbackNode.port.postMessage({ type: "drain" }); } catch (_e) {}
      }
    }

    return {
      unlockAudioContext: unlockAudioContext,
      start: start,
      stop: stop,
      setMuted: setMuted,
      enqueuePcm24k: enqueuePcm24k,
      setOutputSampleRate: setOutputSampleRate,
      clearPlayback: clearPlayback,
      drainPlayback: drainPlayback,
      isMuted: function () { return muted; },
      isStopped: function () { return stopped; },
      getMode: function () { return mode; },
      getContextState: function () { return audioCtx ? audioCtx.state : "closed"; },
    };
  }

  function ensureBarDom(bar) {
    if (!bar || (bar.querySelector && bar.querySelector("#ai-live-status"))) return;
    bar.innerHTML =
      '<span class="ai-drag-grip" aria-hidden="true"><svg viewBox="0 0 10 14" fill="currentColor"><circle cx="3" cy="3" r="1.1"/><circle cx="7" cy="3" r="1.1"/><circle cx="3" cy="7" r="1.1"/><circle cx="7" cy="7" r="1.1"/><circle cx="3" cy="11" r="1.1"/><circle cx="7" cy="11" r="1.1"/></svg></span>' +
      '<span class="ai-live-dot" id="ai-live-dot">●</span>' +
      '<span class="ai-live-status" id="ai-live-status"></span>' +
      '<span class="ai-live-meter" id="ai-live-meter" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></span>' +
      '<div class="ai-live-cap" id="ai-live-cap" hidden></div>' +
      '<span class="ai-live-mode" id="ai-live-mode" hidden></span>' +
      '<span class="ai-live-drop" id="ai-live-drop" hidden></span>' +
      '<div class="ai-live-acts">' +
        '<button type="button" id="ai-live-mute">静音</button>' +
        '<button type="button" id="ai-live-expand">记录</button>' +
        '<button type="button" id="ai-live-stop" class="is-hang">挂断</button>' +
      '</div>';
  }

  function updateMeters(bar, meter, dropEl, sess) {
    if (!bar || bar.hidden || !sess) return;
    if (meter) {
      var botTalking = !!sess.playActive;
      var rms = clampUnit(botTalking ? sess.playRms : (sess.muted ? 0 : sess.capRms));
      if (meter.classList) meter.classList.toggle("is-bot", botTalking);
      var bars = meter.children || [];
      var weights = [0.55, 0.85, 1.0, 0.8, 0.5];
      var gain = Math.min(1, rms * 5.2);
      for (var i = 0; i < bars.length; i++) {
        var scale = 0.16 + Math.min(0.84, gain * weights[i % weights.length]);
        if (bars[i] && bars[i].style) bars[i].style.transform = "scaleY(" + scale.toFixed(3) + ")";
      }
    }
    if (dropEl) {
      dropEl.hidden = true;
      dropEl.textContent = "";
    }
  }

  function playReadyChime(tones) {
    try {
      var AC = root.AudioContext || root.webkitAudioContext;
      if (!AC) return false;
      var ctx = new AC();
      if (!ctx || typeof ctx.createOscillator !== "function" || typeof ctx.createGain !== "function") {
        try { if (ctx && typeof ctx.close === "function") ctx.close(); } catch (_ec) {}
        return false;
      }
      if (ctx.state === "suspended" && typeof ctx.resume === "function") ctx.resume().catch(function () {});
      var now = ctx.currentTime || 0;
      var freqs = tones || [523.25, 659.25];
      for (var i = 0; i < freqs.length; i++) {
        var osc = ctx.createOscillator();
        var gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.setValueAtTime(freqs[i], now + i * 0.055);
        gain.gain.setValueAtTime(0.0001, now + i * 0.055);
        if (gain.gain.exponentialRampToValueAtTime) {
          gain.gain.exponentialRampToValueAtTime(0.08, now + i * 0.055 + 0.015);
          gain.gain.exponentialRampToValueAtTime(0.0001, now + i * 0.055 + 0.11);
        }
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now + i * 0.055);
        osc.stop(now + i * 0.055 + 0.12);
      }
      if (typeof setTimeout === "function") {
        setTimeout(function () { try { ctx.close(); } catch (_e) {} }, 260);
      }
      return true;
    } catch (_e2) {
      return false;
    }
  }

  function resolveIdleTimeoutMs() {
    var overrideMs = Number(root.__DESK_LIVE_IDLE_MS);
    if (isFinite(overrideMs) && overrideMs > 0) return overrideMs;
    if (root.DeskAIWake && typeof root.DeskAIWake.getConfig === "function") {
      try {
        var cfg = root.DeskAIWake.getConfig();
        if (cfg && typeof cfg.live_idle_timeout_sec === "number") {
          return cfg.live_idle_timeout_sec <= 0 ? 0 : cfg.live_idle_timeout_sec * 1000;
        }
      } catch (_e) {}
    }
    return 90000;
  }

  function isOrderModalOpen() {
    var m = typeof document !== "undefined" && document.getElementById ? document.getElementById("otMask") : null;
    return !!(m && m.classList && m.classList.contains("on"));
  }

  var LIVE_RESUME_COOLDOWN_MS = 450;

  /* 外放回声门控与防自打断控制器：拦截提示音自拾取、扬声器外放期间回声及播后混响残余，保留近场连续高能量人声打断通道。 */
  function createEchoGuard(options) {
    var o = options || {};
    var nowFn = typeof o.nowFn === "function" ? o.nowFn : function () { return Date.now(); };
    var tailHoldMs = o.tailHoldMs != null ? Math.max(0, Number(o.tailHoldMs) || 0) : 280;
    var chimeHoldMs = o.chimeHoldMs != null ? Math.max(0, Number(o.chimeHoldMs) || 0) : 360;
    var bargeMinRms = o.bargeMinRms != null ? Math.max(0.01, Number(o.bargeMinRms) || 0.055) : 0.055;
    var bargePlayRatio = o.bargePlayRatio != null ? Math.max(0.1, Number(o.bargePlayRatio) || 0.55) : 0.55;
    var bargeConfirmFrames = Math.max(1, Math.round(Number(o.bargeConfirmFrames) || 3));
    var bargeHoldMs = o.bargeHoldMs != null ? Math.max(0, Number(o.bargeHoldMs) || 0) : 900;

    var playActive = false;
    var effectivePlayRms = 0;
    var tailUntil = 0;
    var chimeUntil = 0;
    var bargeUntil = 0;
    var bargeStreak = 0;
    var newTurnPending = false;
    var lastTurnId = null;
    var suppressedFrames = 0;
    var bargeCount = 0;
    var lastReason = "open";

    function resolveNow(ts) {
      return typeof ts === "number" && isFinite(ts) ? ts : nowFn();
    }

    function updatePlayback(info, nowMs) {
      var now = resolveNow(nowMs);
      var active = !!(info && info.active);
      var rms = clampUnit(info && info.rms);
      var hasTurnId = !!(info && info.turnId != null);
      if (active) {
        effectivePlayRms = Math.max(rms, effectivePlayRms * 0.7);
        var isNewTurn = false;
        if (hasTurnId) {
          if (lastTurnId !== null && info.turnId !== lastTurnId) {
            isNewTurn = true;
          } else if (lastTurnId === null && newTurnPending) {
            isNewTurn = true;
          }
          lastTurnId = info.turnId;
          if (isNewTurn) newTurnPending = false;
        } else if (!playActive && newTurnPending) {
          // 无 turnId 的降级/直调路径：仅在停播后重新开播的上升沿消费 newTurnPending，绝不在同轮周期心跳中误消费
          isNewTurn = true;
          newTurnPending = false;
        }
        if (isNewTurn) {
          bargeUntil = 0;
          bargeStreak = 0;
        }
      } else {
        effectivePlayRms *= 0.5;
        if (playActive) tailUntil = Math.max(tailUntil, now + tailHoldMs);
      }
      playActive = active;
    }

    function markChime(holdMs, nowMs) {
      var now = resolveNow(nowMs);
      var dur = holdMs != null ? Math.max(0, Number(holdMs) || 0) : chimeHoldMs;
      if (dur > 0) chimeUntil = Math.max(chimeUntil, now + dur);
    }

    function markTurnEnd() {
      newTurnPending = true;
    }

    function markInterrupted(nowMs) {
      var now = resolveNow(nowMs);
      bargeUntil = Math.max(bargeUntil, now + bargeHoldMs);
      tailUntil = 0;
      bargeStreak = 0;
      newTurnPending = true;
    }

    function resetCapture() {
      bargeStreak = 0;
      bargeUntil = 0;
    }

    function isGuarding(nowMs) {
      var now = resolveNow(nowMs);
      if (now < chimeUntil) return true;
      if (now < bargeUntil) return false;
      return playActive || now < tailUntil;
    }

    function evaluateCapture(rms, nowMs) {
      var now = resolveNow(nowMs);
      var r = clampUnit(rms);
      if (now < chimeUntil) {
        suppressedFrames += 1;
        lastReason = "chime";
        return { allow: false, reason: "chime", bargeTriggered: false, threshold: 1 };
      }
      if (!playActive && now >= tailUntil) {
        bargeStreak = 0;
        effectivePlayRms = 0;
        lastReason = "open";
        return { allow: true, reason: "open", bargeTriggered: false, threshold: 0 };
      }
      var threshold = Math.max(bargeMinRms, effectivePlayRms * bargePlayRatio);
      if (now < bargeUntil) {
        var keepThr = playActive ? threshold : bargeMinRms * 0.6;
        if (r >= keepThr) bargeUntil = Math.max(bargeUntil, now + bargeHoldMs);
        lastReason = "barge_active";
        return { allow: true, reason: "barge_active", bargeTriggered: false, threshold: keepThr };
      }
      if (r >= threshold) {
        bargeStreak += 1;
        if (bargeStreak >= bargeConfirmFrames) {
          bargeStreak = 0;
          bargeCount += 1;
          bargeUntil = Math.max(bargeUntil, now + bargeHoldMs);
          lastReason = "barge_triggered";
          return { allow: true, reason: "barge_triggered", bargeTriggered: true, threshold: threshold };
        }
        suppressedFrames += 1;
        lastReason = "echo_guard";
        return { allow: false, reason: "echo_guard", bargeTriggered: false, threshold: threshold };
      }
      bargeStreak = 0;
      suppressedFrames += 1;
      lastReason = "echo_guard";
      return { allow: false, reason: "echo_guard", bargeTriggered: false, threshold: threshold };
    }

    function stats() {
      return { suppressedFrames: suppressedFrames, bargeCount: bargeCount, lastReason: lastReason };
    }

    return {
      updatePlayback: updatePlayback,
      markChime: markChime,
      markTurnEnd: markTurnEnd,
      markInterrupted: markInterrupted,
      resetCapture: resetCapture,
      isGuarding: isGuarding,
      evaluateCapture: evaluateCapture,
      stats: stats,
    };
  }
  var EXPLICIT_LIVE_EXIT_TARGET_RE = /(?:拜拜|掰掰|白白|再见|bye(?:\s*[-\s]\s*bye)?|goodbye|实时|语音对话|语音通话|语音聊天|语音助手|通话|挂断|挂掉|挂了|退下|去休息|休息去|旺财|小金|待命|standby)/i;

  function isAmbiguousBareCloseTranscript(raw) {
    var clean = String(raw || "").trim();
    if (!clean) return false;
    return !EXPLICIT_LIVE_EXIT_TARGET_RE.test(clean);
  }

  function shouldSuppressGoodbyeWhenModalOpen(raw) {
    return isOrderModalOpen() && isAmbiguousBareCloseTranscript(raw);
  }

  function purgePrePcm(sess) {
    if (!sess) return;
    if (sess.preDrainTimer && typeof clearInterval === "function") {
      clearInterval(sess.preDrainTimer);
      sess.preDrainTimer = null;
    }
    if (sess.prePcmQueue) sess.prePcmQueue = [];
    if (root.DeskAIWake && typeof root.DeskAIWake.discardLivePreBuffer === "function") {
      try { root.DeskAIWake.discardLivePreBuffer(); } catch (_e) {}
    }
  }

  function sendPcmFrame(sess, buf, maxBackpressure, onDrop) {
    if (!sess || sess.muted || sess.endingMuted) {
      if (sess && (sess.muted || sess.endingMuted)) purgePrePcm(sess);
      return false;
    }
    var ws = sess && sess.ws;
    if (!ws || ws.readyState !== 1) return false;
    if (typeof ws.bufferedAmount === "number" && ws.bufferedAmount >= maxBackpressure) {
      sess.droppedFrames++;
      if (typeof onDrop === "function") onDrop();
      return false;
    }
    try {
      if (sess.audioFmt === "bin") {
        ws.send(buf);
      } else {
        var b64 = arrayBufferToBase64(buf);
        if (b64) ws.send(JSON.stringify({ type: "audio", data: b64 }));
      }
      return true;
    } catch (_e) {
      return false;
    }
  }

  function startPrePcmDrain(sess, isCurrentFn, maxBackpressure, onDrop) {
    if (!sess || sess.preDrainTimer) return;
    if (sess.muted || sess.endingMuted) {
      purgePrePcm(sess);
      return;
    }
    if (typeof setInterval !== "function") {
      while (sess.prePcmQueue && sess.prePcmQueue.length > 0) {
        if (sess.muted || sess.endingMuted) { purgePrePcm(sess); return; }
        var b = sess.prePcmQueue.shift();
        if (b) sendPcmFrame(sess, b, maxBackpressure, onDrop);
      }
      return;
    }
    sess.preDrainTimer = setInterval(function () {
      if (!isCurrentFn(sess) || sess.state !== "active" || sess.muted || sess.endingMuted) {
        purgePrePcm(sess);
        return;
      }
      var ws = sess.ws;
      if (!ws || ws.readyState !== 1) return;
      var sent = 0;
      while (sess.prePcmQueue.length > 0 && sent < 8) {
        if (sess.muted || sess.endingMuted) { purgePrePcm(sess); return; }
        if (typeof ws.bufferedAmount === "number" && ws.bufferedAmount >= maxBackpressure) break;
        var nextBuf = sess.prePcmQueue.shift();
        if (nextBuf) sendPcmFrame(sess, nextBuf, maxBackpressure, onDrop);
        sent += 1;
      }
      if (sess.prePcmQueue.length === 0) {
        clearInterval(sess.preDrainTimer);
        sess.preDrainTimer = null;
      }
    }, 25);
  }

  function clearLoopTimers(sess) {
    if (!sess) return;
    var clrTo = typeof clearTimeout === "function" ? clearTimeout : function () {};
    var clrIv = typeof clearInterval === "function" ? clearInterval : function () {};
    if (sess.byeTimer) { clrTo(sess.byeTimer); sess.byeTimer = null; }
    if (sess.byeDebounceTimer) { clrTo(sess.byeDebounceTimer); sess.byeDebounceTimer = null; }
    if (sess.byeNoReplyTimer) { clrTo(sess.byeNoReplyTimer); sess.byeNoReplyTimer = null; }
    if (sess.byeDrainTimer) { clrIv(sess.byeDrainTimer); sess.byeDrainTimer = null; }
    if (sess.preDrainTimer) { clrIv(sess.preDrainTimer); sess.preDrainTimer = null; }
    if (sess.idleTimer) { clrIv(sess.idleTimer); sess.idleTimer = null; }
    if (sess.prePcmQueue) sess.prePcmQueue = [];
  }

  function markByeBotResponded(sess, cb) {
    if (!sess || !sess.byePending) return;
    if (sess.byeBotResponded) return;
    sess.byeBotResponded = true;
    var clrTo = typeof clearTimeout === "function" ? clearTimeout : function () {};
    if (sess.byeNoReplyTimer) { clrTo(sess.byeNoReplyTimer); sess.byeNoReplyTimer = null; }
    if (sess.byeTimer) { clrTo(sess.byeTimer); sess.byeTimer = null; }
    // 告别语音已开始，仅保留 12s 极端硬件卡死兜底，绝不在 2200ms 截断正在播报的尾音
    if (cb && typeof setTimeout === "function") {
      sess.byeTimer = setTimeout(function () {
        sess.byeTimer = null;
        if (cb.isCurrent(sess) && sess.state !== "stopped") {
          sess.byePending = false;
          cb.stop(sess, { switchToWake: sess.endSwitchToWake !== false, cooldownMs: sess.hadAudioStarted ? LIVE_RESUME_COOLDOWN_MS : 0 });
        }
      }, 12000);
    }
  }

  function scheduleGracefulEnd(sess, opts, cb) {
    if (!sess || !cb || !cb.isCurrent(sess) || sess.state === "stopped") return;
    var o = opts || {};
    var switchWake = o.switchToWake !== false;
    var maxWaitMs = Math.max(200, Number(o.maxWaitMs) || 2200);
    sess.byePending = true;
    sess.deferredBareBye = false;
    sess.endSwitchToWake = switchWake;
    sess.endingMuted = true;
    purgePrePcm(sess);
    if (sess.byeDebounceTimer && typeof clearTimeout === "function") {
      clearTimeout(sess.byeDebounceTimer);
      sess.byeDebounceTimer = null;
    }
    sess.statusText = "正在切回待命...";
    if (typeof cb.renderBar === "function") cb.renderBar();
    if (sess.ws && sess.ws.readyState === 1 && !sess.streamEndSentOnBye) {
      sess.streamEndSentOnBye = true;
      try { sess.ws.send(JSON.stringify({ type: "audio_stream_end" })); } catch (_e) {}
    }
    if (sess.byeBotResponded || sess.playActive) {
      markByeBotResponded(sess, cb);
      return;
    }
    if (!sess.byeTimer && typeof setTimeout === "function") {
      sess.byeTimer = setTimeout(function () {
        sess.byeTimer = null;
        if (cb.isCurrent(sess) && sess.state !== "stopped" && !sess.byeBotResponded && !sess.playActive) {
          sess.byePending = false;
          cb.stop(sess, { switchToWake: sess.endSwitchToWake, cooldownMs: sess.hadAudioStarted ? LIVE_RESUME_COOLDOWN_MS : 0 });
        }
      }, maxWaitMs);
    }
    if (o.noReplyMs && !sess.byeNoReplyTimer && !sess.byeBotResponded && typeof setTimeout === "function") {
      sess.byeNoReplyTimer = setTimeout(function () {
        sess.byeNoReplyTimer = null;
        if (cb.isCurrent(sess) && sess.state !== "stopped" && sess.byePending && !sess.byeBotResponded && !sess.playActive) {
          sess.byePending = false;
          cb.stop(sess, { switchToWake: sess.endSwitchToWake, cooldownMs: sess.hadAudioStarted ? LIVE_RESUME_COOLDOWN_MS : 0 });
        }
      }, o.noReplyMs);
    }
  }

  function handleTurnCompleteByeDrain(sess, cb) {
    if (!sess || !cb) return;
    sess.byeTurnComplete = true;
    if (sess.byeDebounceTimer && typeof clearTimeout === "function") { clearTimeout(sess.byeDebounceTimer); sess.byeDebounceTimer = null; }
    if (sess.byeNoReplyTimer && typeof clearTimeout === "function") { clearTimeout(sess.byeNoReplyTimer); sess.byeNoReplyTimer = null; }
    if (!sess.playActive) {
      sess.byePending = false;
      cb.stop(sess, { switchToWake: sess.endSwitchToWake !== false, cooldownMs: sess.hadAudioStarted ? LIVE_RESUME_COOLDOWN_MS : 0 });
      return;
    }
    if (!sess.byeDrainTimer && typeof setInterval === "function") {
      sess.byeDrainTimer = setInterval(function () {
        if (!cb.isCurrent(sess) || sess.state === "stopped") {
          clearInterval(sess.byeDrainTimer);
          sess.byeDrainTimer = null;
          return;
        }
        if (!sess.playActive) {
          clearInterval(sess.byeDrainTimer);
          sess.byeDrainTimer = null;
          sess.byePending = false;
          cb.stop(sess, { switchToWake: sess.endSwitchToWake !== false, cooldownMs: sess.hadAudioStarted ? LIVE_RESUME_COOLDOWN_MS : 0 });
        }
      }, 40);
    } else if (typeof setInterval !== "function") {
      sess.byePending = false;
      cb.stop(sess, { switchToWake: sess.endSwitchToWake !== false, cooldownMs: sess.hadAudioStarted ? LIVE_RESUME_COOLDOWN_MS : 0 });
    }
  }

  function startIdleWatch(sess, cb) {
    var idleMs = resolveIdleTimeoutMs();
    if (!sess || !cb || idleMs <= 0 || typeof setInterval !== "function") return;
    if (sess.idleTimer) { clearInterval(sess.idleTimer); sess.idleTimer = null; }
    sess.lastActivityAt = Date.now();
    sess.idleWarnSec = 0;
    var warnWindowMs = Math.min(10000, Math.max(80, Math.floor(idleMs * 0.25)));
    var tickMs = Math.min(1000, Math.max(40, Math.floor(idleMs / 10)));
    sess.idleTimer = setInterval(function () {
      if (!cb.isCurrent(sess) || sess.state !== "active") {
        if (sess.idleTimer) { clearInterval(sess.idleTimer); sess.idleTimer = null; }
        return;
      }
      var now = Date.now();
      if (sess.playActive || sess.activeTools > 0 || sess.byePending || isOrderModalOpen()) {
        sess.lastActivityAt = now;
        if (sess.idleWarnSec > 0) {
          sess.idleWarnSec = 0;
          sess.statusText = "实时通话";
          if (typeof cb.renderBar === "function") cb.renderBar();
        }
        return;
      }
      var remMs = idleMs - (now - sess.lastActivityAt);
      if (remMs <= 0) {
        clearInterval(sess.idleTimer);
        sess.idleTimer = null;
        cb.stop(sess, { switchToWake: true, cooldownMs: sess.hadAudioStarted ? LIVE_RESUME_COOLDOWN_MS : 0, reason: "idle" });
        return;
      }
      if (remMs <= warnWindowMs) {
        var secLeft = Math.max(1, Math.ceil(remMs / 1000));
        if (secLeft !== sess.idleWarnSec) {
          sess.idleWarnSec = secLeft;
          sess.statusText = secLeft + "s 后回待命";
          if (typeof cb.renderBar === "function") cb.renderBar();
        }
      }
    }, tickMs);
  }

  root.DeskAILiveAudio = {
    LIVE_RESUME_COOLDOWN_MS: LIVE_RESUME_COOLDOWN_MS,
    createSession: createSession,
    createEchoGuard: createEchoGuard,
    ensureBarDom: ensureBarDom,
    updateMeters: updateMeters,
    playReadyChime: playReadyChime,
    isAmbiguousBareCloseTranscript: isAmbiguousBareCloseTranscript,
    shouldSuppressGoodbyeWhenModalOpen: shouldSuppressGoodbyeWhenModalOpen,
    purgePrePcm: purgePrePcm,
    sendPcmFrame: sendPcmFrame,
    startPrePcmDrain: startPrePcmDrain,
    clearLoopTimers: clearLoopTimers,
    markByeBotResponded: markByeBotResponded,
    scheduleGracefulEnd: scheduleGracefulEnd,
    handleTurnCompleteByeDrain: handleTurnCompleteByeDrain,
    startIdleWatch: startIdleWatch,
    _dsp: {
      StatefulDownsampler: StatefulDownsampler,
      decodeInt16LEToFloat32: decodeInt16LEToFloat32,
      base64ToArrayBuffer: base64ToArrayBuffer,
      arrayBufferToBase64: arrayBufferToBase64,
    },
  };
})(typeof window !== "undefined" ? window : globalThis);
