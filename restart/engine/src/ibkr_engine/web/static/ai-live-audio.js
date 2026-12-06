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

    function clearFallbackPlayback(fade) {
      var oldGain = playGain;
      var oldNodes = playNodes;
      playNodes = [];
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
      if (typeof opts.onModeChange === "function") opts.onModeChange("worklet");
      flushPendingChunks();
    }

    function flushPendingChunks() {
      if (!pendingChunks.length || stopped || mode === "pending") return;
      var q = pendingChunks;
      pendingChunks = [];
      for (var i = 0; i < q.length; i++) {
        enqueuePcm24k(q[i].buf, q[i].rate);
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

    function enqueuePcm24k(dataOrB64, sampleRate) {
      if (stopped || !audioCtx || !dataOrB64) return;
      if (typeof sampleRate === "number" && isFinite(sampleRate) && sampleRate >= 8000 && sampleRate <= 96000) {
        setOutputSampleRate(sampleRate);
      }
      var buf = typeof dataOrB64 === "string"
        ? base64ToArrayBuffer(dataOrB64)
        : (dataOrB64 instanceof ArrayBuffer ? dataOrB64 : (dataOrB64.buffer ? dataOrB64.buffer.slice(dataOrB64.byteOffset, dataOrB64.byteOffset + dataOrB64.byteLength) : null));
      if (!buf || buf.byteLength < 2) return;

      if (mode === "pending") {
        if (pendingChunks.length < 32) pendingChunks.push({ buf: buf, rate: playSampleRate });
        return;
      }

      if (mode === "worklet" && playbackNode && playbackNode.port) {
        try {
          playbackNode.port.postMessage({ type: "pcm16", buffer: buf }, [buf]);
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
          src.start(startAt);
          playNextTime = startAt + ab.duration;
          playNodes.push(src);
          src.onended = function () {
            var idx = playNodes.indexOf(src);
            if (idx >= 0) playNodes.splice(idx, 1);
          };
          if (typeof opts.onPlaybackLevel === "function") {
            var s2 = 0;
            for (var k = 0; k < f32.length; k++) s2 += f32[k] * f32[k];
            opts.onPlaybackLevel({ active: true, rms: clampUnit(Math.sqrt(s2 / f32.length)), queuedMs: 0, overflowDropped: 0 });
          }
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

  root.DeskAILiveAudio = {
    createSession: createSession,
    _dsp: {
      StatefulDownsampler: StatefulDownsampler,
      decodeInt16LEToFloat32: decodeInt16LEToFloat32,
      base64ToArrayBuffer: base64ToArrayBuffer,
      arrayBufferToBase64: arrayBufferToBase64,
    },
  };
})(typeof window !== "undefined" ? window : globalThis);
