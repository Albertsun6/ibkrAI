/* 合天 Gemini 4 Live 独立音频线程处理器（仅通过 AudioWorklet.addModule 加载，严禁当普通 script 引入）。 */
"use strict";

function resolveWorkletSampleRate(fallbackRate) {
  var sr = typeof sampleRate === "number" && isFinite(sampleRate) && sampleRate > 0 ? sampleRate : fallbackRate;
  return sr || 48000;
}

class HetianCaptureProcessor extends AudioWorkletProcessor {
  constructor(options) {
    super();
    var opts = (options && options.processorOptions) || {};
    this._inRate = resolveWorkletSampleRate(Number(opts.inputSampleRate) || 48000);
    this._outRate = Math.max(8000, Number(opts.targetRate) || 16000);
    this._frameSamples = Math.max(160, Number(opts.frameSamples) || 640);
    this._ratio = this._inRate / this._outRate;
    this._muted = false;
    this._stopped = false;
    this._epoch = 0;

    // 1 阶 DC 阻塞高通滤波状态（消除直流偏置与低频底噪）
    this._dcPrevX = 0;
    this._dcPrevY = 0;
    this._dcAlpha = 0.995;

    // 2 阶 Butterworth 抗混叠低通滤波状态
    this._useLpf = this._inRate > this._outRate;
    this._initLpf();

    // 跨块连续重采样累加/相位状态
    this._boxRem = this._ratio;
    this._boxAcc = 0;
    this._upPhase = 0;
    this._upPrev = 0;

    // 40ms @ 16kHz = 640 采样 Int16LE 帧缓冲
    this._frameBytes = new Uint8Array(this._frameSamples * 2);
    this._frameLen = 0;
    this._rmsAcc = 0;
    this._rmsCount = 0;
    this._meterSamples = 0;
    this._meterInterval = Math.max(1, Math.round(this._inRate * 0.08));

    var self = this;
    this.port.onmessage = function (ev) {
      var msg = ev && ev.data;
      if (!msg || typeof msg !== "object") return;
      if (msg.type === "stop") {
        self._stopped = true;
        self._resetBuffers();
        return;
      }
      if (msg.type === "mute") {
        self._muted = !!msg.muted;
        if (typeof msg.epoch === "number" && isFinite(msg.epoch)) {
          self._epoch = msg.epoch;
        }
        self._resetBuffers();
        self.port.postMessage({ type: "capture_level", rms: 0, epoch: self._epoch });
      }
    };
  }

  _initLpf() {
    var fc = Math.min(7200, this._outRate * 0.45, this._inRate * 0.45);
    var w0 = (2 * Math.PI * fc) / this._inRate;
    var cosW = Math.cos(w0);
    var sinW = Math.sin(w0);
    var alpha = sinW / (2 * Math.SQRT1_2);
    var a0 = 1 + alpha;
    this._b0 = (1 - cosW) / 2 / a0;
    this._b1 = (1 - cosW) / a0;
    this._b2 = this._b0;
    this._a1 = (-2 * cosW) / a0;
    this._a2 = (1 - alpha) / a0;
    this._x1 = 0;
    this._x2 = 0;
    this._y1 = 0;
    this._y2 = 0;
  }

  _resetBuffers() {
    this._boxRem = this._ratio;
    this._boxAcc = 0;
    this._upPhase = 0;
    this._upPrev = 0;
    this._frameLen = 0;
    this._rmsAcc = 0;
    this._rmsCount = 0;
    this._meterSamples = 0;
  }

  _emitResampled(sample) {
    var clamped = sample < -1 ? -1 : sample > 1 ? 1 : sample;
    var iv = clamped < 0 ? Math.round(clamped * 32768) : Math.round(clamped * 32767);
    if (iv < -32768) iv = -32768;
    if (iv > 32767) iv = 32767;
    var off = this._frameLen * 2;
    this._frameBytes[off] = iv & 0xff;
    this._frameBytes[off + 1] = (iv >> 8) & 0xff;
    this._frameLen++;
    this._rmsAcc += clamped * clamped;
    this._rmsCount++;

    if (this._frameLen >= this._frameSamples) {
      var rms = this._rmsCount > 0 ? Math.sqrt(this._rmsAcc / this._rmsCount) : 0;
      var buf = this._frameBytes.buffer;
      this._frameBytes = new Uint8Array(this._frameSamples * 2);
      this._frameLen = 0;
      this._rmsAcc = 0;
      this._rmsCount = 0;
      this.port.postMessage(
        { type: "pcm", buffer: buf, rms: rms, epoch: this._epoch },
        [buf]
      );
    }
  }

  process(inputs) {
    if (this._stopped) return false;
    var input = inputs && inputs[0];
    var ch = input && input[0];
    if (!ch || !ch.length) return true;

    if (this._muted) {
      this._meterSamples += ch.length;
      if (this._meterSamples >= this._meterInterval) {
        this._meterSamples = 0;
        this.port.postMessage({ type: "capture_level", rms: 0, epoch: this._epoch });
      }
      return true;
    }

    var n = ch.length;
    var inRmsSum = 0;
    for (var i = 0; i < n; i++) {
      var raw = ch[i];
      var x = Number.isFinite(raw) ? raw : 0;

      // 1 阶 DC 高通
      var hp = x - this._dcPrevX + this._dcAlpha * this._dcPrevY;
      this._dcPrevX = x;
      this._dcPrevY = hp;
      inRmsSum += hp * hp;

      var v = hp;
      if (this._useLpf) {
        v = this._b0 * hp + this._b1 * this._x1 + this._b2 * this._x2 - this._a1 * this._y1 - this._a2 * this._y2;
        this._x2 = this._x1;
        this._x1 = hp;
        this._y2 = this._y1;
        this._y1 = v;
      }

      if (this._ratio > 1.0001) {
        // 精确分数盒状积分降采样：跨块留余量，零采样率漂移
        var w = 1.0;
        while (w > 1e-9) {
          var take = w < this._boxRem ? w : this._boxRem;
          this._boxAcc += v * take;
          this._boxRem -= take;
          w -= take;
          if (this._boxRem <= 1e-9) {
            this._emitResampled(this._boxAcc / this._ratio);
            this._boxAcc = 0;
            this._boxRem += this._ratio;
          }
        }
      } else if (Math.abs(this._ratio - 1.0) <= 1e-4) {
        this._emitResampled(v);
      } else {
        // 升采样兜底（线性插值）
        while (this._upPhase < 1.0) {
          var interp = this._upPrev + (v - this._upPrev) * this._upPhase;
          this._emitResampled(interp);
          this._upPhase += this._ratio;
        }
        this._upPhase -= 1.0;
        this._upPrev = v;
      }
    }

    this._meterSamples += n;
    if (this._meterSamples >= this._meterInterval) {
      this._meterSamples = 0;
      this.port.postMessage({
        type: "capture_level",
        rms: Math.sqrt(inRmsSum / n),
        epoch: this._epoch,
      });
    }
    return true;
  }
}

class HetianPlaybackProcessor extends AudioWorkletProcessor {
  constructor(options) {
    super();
    var opts = (options && options.processorOptions) || {};
    this._outRate = resolveWorkletSampleRate(Number(opts.outputSampleRate) || 48000);
    this._inRate = Math.max(8000, Number(opts.inputSampleRate) || 24000);
    this._capacity = Math.max(1024, Number(opts.ringCapacity) || 720000); // 默认 30 秒 @ 24kHz
    this._ring = new Float32Array(this._capacity);
    this._readPos = 0;
    this._writePos = 0;
    this._count = 0;
    this._srcPos = 0;

    this._preRollSamples = Math.round(this._inRate * 0.06); // 60ms 预缓冲抗网络抖动
    this._fadeInLen = Math.max(1, Math.round(this._outRate * 0.005)); // 5ms 淡入
    this._fadeInPos = 0;
    this._fadeDecay = Math.exp(-1 / Math.max(1, this._outRate * 0.0025)); // ~8ms 指数衰减去爆音
    this._fadeTail = 0;
    this._lastOut = 0;

    this._playing = false;
    this._draining = false;
    this._stopped = false;
    this._lastActive = false;
    this._overflowDropped = 0;
    this._meterSamples = 0;
    this._meterInterval = Math.max(1, Math.round(this._outRate * 0.08));
    this._turnSpans = [];
    this._lastTurnId = null;
    this._reportedTurnId = null;

    var self = this;
    this.port.onmessage = function (ev) {
      var msg = ev && ev.data;
      if (!msg || typeof msg !== "object") return;
      if (msg.type === "stop") {
        self._stopped = true;
        self._clearImmediate(false);
        return;
      }
      if (msg.type === "clear") {
        self._clearImmediate(true);
        return;
      }
      if (msg.type === "drain") {
        self._draining = true;
        return;
      }
      if (msg.type === "rate") {
        var r = Number(msg.sampleRate);
        if (isFinite(r) && r >= 8000 && r <= 96000) {
          self._inRate = r;
          self._preRollSamples = Math.round(self._inRate * 0.06);
        }
        return;
      }
      if (msg.type === "pcm16" && msg.buffer) {
        self._enqueuePcm16(msg.buffer, msg.turnId);
      } else if (msg.type === "f32" && msg.samples) {
        self._enqueueFloat32(msg.samples, msg.turnId);
      }
    };
  }

  _clearImmediate(fade) {
    var wasActive = this._lastActive;
    this._fadeTail = fade ? this._lastOut : 0;
    this._readPos = 0;
    this._writePos = 0;
    this._count = 0;
    this._srcPos = 0;
    this._playing = false;
    this._draining = false;
    this._fadeInPos = 0;
    this._lastActive = false;
    this._turnSpans = [];
    this._reportedTurnId = null;
    if (wasActive && !this._stopped && this.port) {
      this.port.postMessage({ type: "playback", active: false, rms: 0, queuedMs: 0, overflowDropped: this._overflowDropped, turnId: this._lastTurnId });
    }
  }

  _appendTurnSpan(samples, turnId) {
    if (samples <= 0) return;
    var tid = turnId != null ? turnId : null;
    var n = this._turnSpans.length;
    if (n > 0 && this._turnSpans[n - 1].turnId === tid) {
      this._turnSpans[n - 1].samples += samples;
    } else {
      this._turnSpans.push({ turnId: tid, samples: samples });
    }
    if (this._lastTurnId === null && tid !== null) this._lastTurnId = tid;
  }

  _consumeTurnSpans(samples) {
    var rem = samples;
    while (rem > 0 && this._turnSpans.length > 0) {
      var head = this._turnSpans[0];
      if (head.samples <= rem) {
        rem -= head.samples;
        this._lastTurnId = head.turnId;
        this._turnSpans.shift();
      } else {
        head.samples -= rem;
        this._lastTurnId = head.turnId;
        rem = 0;
      }
    }
    if (this._turnSpans.length > 0) this._lastTurnId = this._turnSpans[0].turnId;
  }

  _pushSample(s) {
    var v = Number.isFinite(s) ? (s < -1 ? -1 : s > 1 ? 1 : s) : 0;
    this._ring[this._writePos] = v;
    this._writePos = (this._writePos + 1) % this._capacity;
    this._count++;
  }

  _prepareRoom(incomingLen) {
    if (incomingLen <= 0) return 0;
    if (incomingLen >= this._capacity) {
      var skipped = this._count + (incomingLen - this._capacity);
      this._overflowDropped += skipped;
      this._readPos = 0;
      this._writePos = 0;
      this._count = 0;
      this._srcPos = 0;
      this._fadeInPos = 0;
      this._turnSpans = [];
      return incomingLen - this._capacity;
    }
    var excess = this._count + incomingLen - this._capacity;
    if (excess > 0) {
      this._overflowDropped += excess;
      this._readPos = (this._readPos + excess) % this._capacity;
      this._count -= excess;
      this._srcPos = Math.max(0, this._srcPos - excess);
      this._consumeTurnSpans(excess);
    }
    return 0;
  }

  _enqueuePcm16(buffer, turnId) {
    var view = new Uint8Array(buffer);
    var totalSamples = view.length >> 1;
    if (totalSamples <= 0) return;
    var start = this._prepareRoom(totalSamples);
    for (var i = start; i < totalSamples; i++) {
      var lo = view[i * 2];
      var hi = view[i * 2 + 1];
      var s = (hi << 8) | lo;
      if (s >= 0x8000) s -= 0x10000;
      this._pushSample(s / 32768);
    }
    this._appendTurnSpan(totalSamples - start, turnId);
  }

  _enqueueFloat32(samples, turnId) {
    var totalSamples = samples.length || 0;
    if (totalSamples <= 0) return;
    var start = this._prepareRoom(totalSamples);
    for (var i = start; i < totalSamples; i++) {
      this._pushSample(samples[i]);
    }
    this._appendTurnSpan(totalSamples - start, turnId);
  }

  process(_inputs, outputs) {
    if (this._stopped) return false;
    var output = outputs && outputs[0];
    var out = output && output[0];
    if (!out || !out.length) return true;

    var n = out.length;
    var step = this._inRate / this._outRate;
    var cap = this._capacity;
    var rmsSum = 0;

    var quantumTurnId = this._turnSpans.length > 0 ? this._turnSpans[0].turnId : this._lastTurnId;
    var startedThisQuantum = false;
    if (!this._playing) {
      if (this._count >= this._preRollSamples || (this._draining && this._count > 0)) {
        this._playing = true;
        this._fadeInPos = 0;
        startedThisQuantum = true;
      }
    }

    for (var i = 0; i < n; i++) {
      var sample = 0;
      if (this._playing) {
        var i0 = Math.floor(this._srcPos);
        if (i0 < this._count) {
          var frac = this._srcPos - i0;
          var idx0 = (this._readPos + i0) % cap;
          var idx1 = i0 + 1 < this._count ? (this._readPos + i0 + 1) % cap : idx0;
          var s0 = this._ring[idx0];
          var s1 = this._ring[idx1];
          sample = s0 + (s1 - s0) * frac;
          if (this._fadeInPos < this._fadeInLen) {
            sample *= this._fadeInPos / this._fadeInLen;
            this._fadeInPos++;
          }
          this._srcPos += step;
        } else {
          // 当前队列已播完：清零已消费并退回预缓冲待命，欠载处启用指数平滑防咔哒声
          var hadTail = i > 0 ? this._lastOut : 0;
          this._readPos = (this._readPos + this._count) % cap;
          this._count = 0;
          this._srcPos = 0;
          this._playing = false;
          this._draining = false;
          this._turnSpans = [];
          if (Math.abs(hadTail) > 1e-5) {
            this._fadeTail = hadTail;
          }
        }
      }

      if (this._fadeTail !== 0) {
        this._fadeTail *= this._fadeDecay;
        if (Math.abs(this._fadeTail) < 1e-5) this._fadeTail = 0;
        sample += this._fadeTail;
      }

      if (sample > 1) sample = 1;
      else if (sample < -1) sample = -1;
      out[i] = sample;
      this._lastOut = sample;
      rmsSum += sample * sample;
    }

    // 量子尾消费同步
    if (this._playing) {
      var consumed = Math.floor(this._srcPos);
      if (consumed > 0) {
        if (consumed >= this._count) {
          this._readPos = (this._readPos + this._count) % cap;
          this._count = 0;
          this._srcPos = 0;
          this._playing = false;
          this._draining = false;
          this._turnSpans = [];
        } else {
          this._readPos = (this._readPos + consumed) % cap;
          this._count -= consumed;
          this._srcPos -= consumed;
          this._consumeTurnSpans(consumed);
        }
      }
    }

    // 多声道时复制到其它声道
    for (var chIdx = 1; chIdx < output.length; chIdx++) {
      if (output[chIdx]) output[chIdx].set(out);
    }

    // 仅在真正处于播放输出态时标记 activeNow；预缓冲等待期间扬声器尚未出声，不得提前开启回声门控或刷新空闲计时
    var activeNow = this._playing;
    var effectiveTurnId = (this._playing && this._turnSpans.length > 0) ? this._turnSpans[0].turnId : quantumTurnId;
    var qRms = Math.sqrt(rmsSum / n);
    var qMs = Math.round((this._count / this._inRate) * 1000);
    if (startedThisQuantum && !activeNow) {
      this.port.postMessage({ type: "playback", active: true, rms: qRms, queuedMs: qMs, overflowDropped: this._overflowDropped, turnId: quantumTurnId });
      this._lastActive = false;
      this._reportedTurnId = null;
      this._meterSamples = 0;
      this.port.postMessage({ type: "playback", active: false, rms: 0, queuedMs: 0, overflowDropped: this._overflowDropped, turnId: quantumTurnId });
      return true;
    }
    this._meterSamples += n;
    var turnCrossed = activeNow && effectiveTurnId !== null && effectiveTurnId !== this._reportedTurnId;
    if (activeNow !== this._lastActive || turnCrossed || this._meterSamples >= this._meterInterval) {
      this._lastActive = activeNow;
      this._reportedTurnId = activeNow ? effectiveTurnId : null;
      this._meterSamples = 0;
      this.port.postMessage({
        type: "playback",
        active: activeNow,
        rms: qRms,
        queuedMs: qMs,
        overflowDropped: this._overflowDropped,
        turnId: effectiveTurnId,
      });
    }
    return true;
  }
}

registerProcessor("hetian-capture-processor", HetianCaptureProcessor);
registerProcessor("hetian-playback-processor", HetianPlaybackProcessor);
