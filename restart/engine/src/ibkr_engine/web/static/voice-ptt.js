/* 全局裸空格 / 麦克风 Push-to-Talk 语音输入条（默认云端流式转写快车道 + 离线回退 18081，严守人工确认报单边界，ADR-0029/0030）。 */
(function (root) {
  "use strict";

  var MAX_RECORD_MS = 15000;
  var MIN_RECORD_MS = 200;
  var MAX_LOCAL_AUDIO_BYTES = 2 * 1024 * 1024;

  var recActive = false;
  var recViaKey = false;
  var recGen = 0;
  var recModeAfterStop = "cancel";
  var recStartedAt = 0;
  var recStream = null;
  var recRecorder = null;
  var recChunks = [];
  var recMime = "audio/webm";
  var recTimer = null;
  var recMaxTimer = null;
  var recCtxSnapshot = null;

  var audioCtx = null;
  var analyser = null;
  var sourceNode = null;
  var waveRaf = 0;
  var waveBars = [];
  var waveLastSampleAt = 0;
  var pttStreamTurn = null;
  var pttPcmTap = null;
  var pttFrozenProbeId = "";
  var strip = null;  // 这一次说话用的小条；大对话框开着时为 null

  function $(id) {
    return typeof document !== "undefined" ? document.getElementById(id) : null;
  }

  function esc(v) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.esc) {
      return window.DeskCore.esc(v);
    }
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function csrfToken() {
    if (typeof window !== "undefined" && window.DeskCore && typeof window.DeskCore.csrfToken === "function") return window.DeskCore.csrfToken();
    if (typeof document === "undefined" || !document.querySelector) return "";
    var meta = document.querySelector('meta[name="ibkr-csrf"]');
    return meta ? String(meta.getAttribute("content") || "").trim() : "";
  }

  function isOrderModalOpen() {
    var m = $("otMask");
    return !!(m && m.classList && m.classList.contains("on"));
  }

  function isBlockingTargetOrOverlay(target) {
    if (isOrderModalOpen()) return true;
    var cmd = $("cmd");
    if (cmd && cmd.classList && cmd.classList.contains("on")) return true;
    var col = $("column-config");
    if (col && !col.hidden) return true;
    var drw = $("global-order-drawer");
    if (drw && drw.classList && drw.classList.contains("on")) return true;
    var mm = $("ai-model-menu");
    if (mm && !mm.hidden) return true;
    var hm = $("ai-hist-menu");
    if (hm && !hm.hidden) return true;
    if (typeof document !== "undefined" && document.querySelector) {
      if (document.querySelector(".pr-modal-mask.on")) return true;
    }
    if (window.DeskCore && DeskCore.modalOpen && DeskCore.modalOpen()) return true;
    if (!target) return false;
    var tag = String(target.tagName || "").toUpperCase();
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || tag === "BUTTON" || target.isContentEditable) {
      return true;
    }
    if (tag === "A" && target.getAttribute && target.getAttribute("href")) return true;
    if (target.closest && target.closest('button,a[href],[role="button"],[role="menuitem"],[role="option"],[tabindex]:not([tabindex="-1"]),.otmask.on,.pr-modal-mask.on')) {
      return true;
    }
    return false;
  }

  function isSpaceEvent(ev) {
    return !!(ev && (ev.code === "Space" || ev.key === " " || ev.key === "\u00a0"));
  }

  function isReadingPageOrPanel(target) {
    if (typeof document !== "undefined" && document.body && document.body.classList && document.body.classList.contains("desk-legacy")) {
      return true;
    }
    if (target && target.closest && target.closest(".help-panel, #page-news, #page-reports, #page-returns")) {
      return true;
    }
    return false;
  }

  /* 按住空格说话的录音条在 AI 面板里；AI 助手关着时只留下单票据里的麦克风。 */
  function pttOff() { return !!(root.featureOn && !root.featureOn("ai")); }

  function canTriggerOptionSpace(ev) {
    if (!ev || !isSpaceEvent(ev) || pttOff()) return false;
    if (ev.isComposing || ev.keyCode === 229) return false;
    if (!ev.altKey || ev.ctrlKey || ev.metaKey || ev.shiftKey) return false;
    return !isOrderModalOpen();
  }

  function canTriggerSpaceKey(ev) {
    if (!ev || pttOff()) return false;
    if (ev.code !== "Space" && ev.key !== " ") return false;
    if (ev.isComposing || ev.keyCode === 229) return false;
    if (ev.ctrlKey || ev.metaKey || ev.altKey || ev.shiftKey) return false;
    if (isReadingPageOrPanel(ev.target)) return false;
    return !isBlockingTargetOrOverlay(ev.target);
  }

  function snapshotUiContext() {
    var ctx = (root.DeskAI && root.DeskAI.currentContext) ? root.DeskAI.currentContext() : { page: "positions", symbol: "" };
    var conId = 0;
    try {
      var hash = String((root.location && root.location.hash) || "");
      if (hash.indexOf("stock/") >= 0 && root.StockDetail && root.StockDetail.getConId) {
        conId = Number(root.StockDetail.getConId() || 0);
      }
    } catch (_e) {}
    return {
      page: ctx.page || "positions",
      symbol: String(ctx.symbol || "").trim().toUpperCase(),
      con_id: conId,
      epoch: Date.now(),
    };
  }

  function ensureAiDockVisible() {
    var mask = $("ai-mask");
    if (mask && mask.hidden) {
      mask.hidden = false;
      try { if (root.localStorage) root.localStorage.setItem("desk.aiOpen", "1"); } catch (_e) {}
      if (typeof document !== "undefined" && document.querySelector) {
        var navAi = document.querySelector('.sidenav .nv[data-nav="ai"]');
        if (navAi) navAi.classList.add("on");
      }
      if (root.DeskCore && root.DeskCore.pushEsc) {
        root.DeskCore.pushEsc("ai-dock", function () {
          var closeEl = $("ai-close");
          if (closeEl && closeEl.click) closeEl.click();
          else { mask.hidden = true; if (root.DeskCore.popEsc) root.DeskCore.popEsc("ai-dock"); }
        });
      }
      if (root.DeskAI && root.DeskAI.onOpen) root.DeskAI.onOpen();
    }
  }

  function setWaveUi(active, secElapsed) {
    var shell = $("ai-composer-shell");
    var pill = $("ai-wave-pill");
    var comp = $("ai-composer");
    var micBtn = $("ai-mic");
    var timeEl = $("ai-ptt-time");
    if (shell && shell.classList) shell.classList.toggle("is-recording", !!active);
    if (comp) comp.hidden = !!active;
    if (pill) pill.hidden = !active;
    if (micBtn && micBtn.classList) micBtn.classList.toggle("is-rec", !!active);
    if (timeEl) {
      var s = Math.max(0, Math.floor(secElapsed || 0));
      var mm = Math.floor(s / 60);
      var ss = s % 60;
      timeEl.textContent = mm + ":" + (ss < 10 ? "0" : "") + ss;
    }
    if (strip && active) strip.time(secElapsed || 0);
  }

  function drawBars(canvas, bars) {
    if (!canvas || !canvas.getContext) return;
    var ctx = canvas.getContext("2d");
    if (!ctx) return;
    var w = canvas.width || (canvas.clientWidth ? canvas.clientWidth : 240);
    var h = canvas.height || 28;
    if (canvas.width !== w) canvas.width = w;
    if (canvas.height !== h) canvas.height = h;
    ctx.clearRect(0, 0, w, h);
    var barW = 2;
    var gap = 2;
    var step = barW + gap;
    var maxCount = Math.max(8, Math.floor(w / step));
    var list = (bars || []).slice(-maxCount);
    var startX = Math.max(0, w - list.length * step);
    ctx.fillStyle = (root.getComputedStyle && root.getComputedStyle(canvas).color) || "#7f8794";  // 跟着主题走，浅底上也看得见
    for (var i = 0; i < list.length; i++) {
      var norm = Math.max(0.08, Math.min(1, Number(list[i]) || 0.08));
      var bh = Math.max(3, Math.round(norm * (h - 6)));
      var x = startX + i * step;
      var y = Math.round((h - bh) / 2);
      ctx.fillRect(x, y, barW, bh);
    }
  }

  function stopWavePump() {
    if (pttPcmTap) { try { pttPcmTap.stop(); } catch (_eTap) {} pttPcmTap = null; }
    if (waveRaf && typeof cancelAnimationFrame === "function") {
      cancelAnimationFrame(waveRaf);
    }
    waveRaf = 0;
    try { if (sourceNode && sourceNode.disconnect) sourceNode.disconnect(); } catch (_e) {}
    try { if (audioCtx && audioCtx.close) audioCtx.close(); } catch (_e) {}
    sourceNode = null;
    analyser = null;
    audioCtx = null;
    waveBars = [];
  }

  function startWavePump(stream) {
    stopWavePump();
    var canvas = strip ? strip.canvas : $("ai-ptt-wave");
    var AC = root.AudioContext || root.webkitAudioContext;
    if (!canvas || !AC || !stream) {
      waveBars = [0.2, 0.45, 0.3, 0.6, 0.35];
      if (canvas) drawBars(canvas, waveBars);
      return;
    }
    try {
      audioCtx = new AC();
      sourceNode = audioCtx.createMediaStreamSource(stream);
      analyser = audioCtx.createAnalyser();
      analyser.fftSize = 256;
      sourceNode.connect(analyser);
      var buf = new Uint8Array(analyser.fftSize);
      waveLastSampleAt = 0;
      var tick = function (now) {
        if (!recActive || !analyser) return;
        if (!waveLastSampleAt || now - waveLastSampleAt >= 48) {
          waveLastSampleAt = now;
          analyser.getByteTimeDomainData(buf);
          var sum = 0;
          for (var i = 0; i < buf.length; i++) {
            var v = (buf[i] - 128) / 128;
            sum += v * v;
          }
          var rms = Math.sqrt(sum / buf.length);
          var amp = Math.max(0.1, Math.min(1.0, rms * 3.8));
          waveBars.push(amp);
          if (waveBars.length > 140) waveBars.shift();
          drawBars(canvas, waveBars);
        }
        if (typeof requestAnimationFrame === "function") waveRaf = requestAnimationFrame(tick);
      };
      if (typeof requestAnimationFrame === "function") waveRaf = requestAnimationFrame(tick);
    } catch (_e) {}
  }

  function releaseHardware() {
    clearInterval(recTimer);
    clearTimeout(recMaxTimer);
    recTimer = null;
    recMaxTimer = null;
    stopWavePump();
    if (recStream) {
      recStream.getTracks().forEach(function (t) { try { t.stop(); } catch (_e) {} });
      recStream = null;
    }
    recRecorder = null;
  }

  function reportNotice(msg, to) {
    if (to) { to.fail(msg); return; }
    if (root.DeskAI && root.DeskAI.appendNotice) {
      root.DeskAI.appendNotice(msg);
      return;
    }
    if (root.DeskCore && root.DeskCore.toast) {
      root.DeskCore.toast(msg, "error");
    }
  }

  function pasteIntoInput(text, ctxSnap) {
    ensureAiDockVisible();
    var inp = $("ai-q");
    if (!inp) return;
    var cur = String(inp.value || "");
    var clean = String(text || "").trim();
    if (!clean) return;
    inp.value = cur && !/\s$/.test(cur) ? (cur + " " + clean) : (cur + clean);
    inp._fromVoicePtt = true;
    inp._voiceCtxSnap = ctxSnap || null;
    if (root.DeskAI && root.DeskAI.resizeComposerInput) {
      root.DeskAI.resizeComposerInput();
    } else if (inp.dispatchEvent && typeof Event === "function") {
      inp.dispatchEvent(new Event("input", { bubbles: true }));
    }
    if (inp.focus) inp.focus();
    if (inp.setSelectionRange) {
      var len = inp.value.length;
      try { inp.setSelectionRange(len, len); } catch (_e) {}
    }
  }

  /* 用说的就读出来；有小条时回答进小条，不弹对话框 */
  function replyOpts(to) {
    if (!to) return { speak: true };
    return { speak: true, quietLocal: true, quietBubble: true, onHeard: to.heard, onStreamDelta: to.answer, onReply: to.answer, onTurnDone: to.done };
  }

  function uploadAndHandle(blob, mime, mode, ctxSnap, to, retried) {
    if (!blob || !blob.size) return;
    if (blob.size > MAX_LOCAL_AUDIO_BYTES) {
      reportNotice("语音录音超过 2MB 上限（最长 15 秒），请精简重说。", to);
      return;
    }
    var curProv = (root.DeskAI && typeof root.DeskAI.getActiveProvider === "function") ? String(root.DeskAI.getActiveProvider() || "") : "";
    var canDirect = (root.DeskAI && typeof root.DeskAI.canUseCloudDirectAudio === "function")
      ? root.DeskAI.canUseCloudDirectAudio(true)
      : (curProv !== "local-fast" && curProv !== "local-llm" && curProv.indexOf("local:") !== 0);
    if (mode === "send" && root.DeskAI && typeof root.DeskAI.sendVoiceAudio === "function" && canDirect) {
      var toB64 = (root.DeskAIWakeAudio && typeof root.DeskAIWakeAudio.blobToBase64 === "function")
        ? root.DeskAIWakeAudio.blobToBase64(blob)
        : (typeof blob.arrayBuffer === "function"
          ? blob.arrayBuffer().then(function (ab) {
              var u8 = new Uint8Array(ab);
              if (typeof Buffer === "function") return Buffer.from(u8).toString("base64");
              var ch = [];
              for (var i = 0; i < u8.length; i += 0x8000) ch.push(String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000)));
              return typeof btoa === "function" ? btoa(ch.join("")) : "";
            })
          : Promise.resolve(""));
      toB64.then(function (b64) {
        if (!b64) { reportNotice("音频编码失败，请重试", to); return; }
        root.DeskAI.sendVoiceAudio({ mime_type: mime || "audio/webm", data: b64, bytes: blob.size }, ctxSnap, replyOpts(to));
      }).catch(function () { reportNotice("语音发送失败，请重试", to); });
      return;
    }
    var fd = new FormData();
    var ext = mime.indexOf("mp4") >= 0 ? "m4a" : mime.indexOf("ogg") >= 0 ? "ogg" : mime.indexOf("wav") >= 0 ? "wav" : "webm";
    fd.append("file", blob, "ptt." + ext);
    if (curProv) fd.append("provider", curProv);
    var hdrs = {};
    var tok = csrfToken();
    if (tok) hdrs["X-CSRF-Token"] = tok;
    if (!root.fetch) return;
    root.fetch("/api/voice-order/local-transcribe", {
      method: "POST",
      credentials: "same-origin",
      headers: hdrs,
      body: fd,
    })
      .then(function (r) {
        if (r && r.status === 403 && !retried && root.DeskAI && typeof root.DeskAI.refreshCsrfToken === "function") {
          return root.DeskAI.refreshCsrfToken().then(function (nextTok) {
            if (nextTok) {
              uploadAndHandle(blob, mime, mode, ctxSnap, to, true);
              return null;
            }
            return r.json().catch(function () { return { ok: false, error: "CSRF 校验失败，请刷新页面后重试" }; });
          });
        }
        return r.json().catch(function () { return { ok: false, error: "语音转写响应异常" }; });
      })
      .then(function (res) {
        if (res === null) return;
        if (!res || !res.ok || !String(res.text || "").trim()) {
          reportNotice((res && (res.error || res.message)) || "本机语音转写失败，请检查 18081 服务并重试", to);
          return;
        }
        var cleanText = String(res.text || "").trim();
        if (mode === "send" && root.DeskAI && root.DeskAI.sendVoiceCommand) {
          if (to) to.heard(cleanText);
          root.DeskAI.sendVoiceCommand(cleanText, ctxSnap, replyOpts(to));
        } else {
          if (to) to.close();
          pasteIntoInput(cleanText, ctxSnap);
        }
      })
      .catch(function () {
        reportNotice("语音转写请求失败，请检查网络连接或语音服务后重试", to);
      });
  }

  function start(opts) {
    if (recActive) return false;
    var o = opts || {};
    var useStrip = !!(o.viaKey && root.VoiceStrip && root.VoiceStrip.wanted());
    if (!useStrip) ensureAiDockVisible();
    if (root.DeskAI && root.DeskAI.stopSpeaking) root.DeskAI.stopSpeaking();
    if (root.DeskAI && root.DeskAI.stopGeminiLive) root.DeskAI.stopGeminiLive();

    var nav = root.navigator || (typeof navigator !== "undefined" ? navigator : null);
    if (!nav || !nav.mediaDevices || !nav.mediaDevices.getUserMedia || typeof MediaRecorder === "undefined") {
      reportNotice("当前浏览器不支持录音采集，请手动输入或改用 Chrome。", useStrip ? root.VoiceStrip.begin() : null);
      return false;
    }

    var myGen = ++recGen;
    strip = useStrip ? root.VoiceStrip.begin() : null;
    recActive = true;
    recViaKey = !!o.viaKey;
    recModeAfterStop = "cancel";
    recChunks = [];
    recStartedAt = Date.now();
    recCtxSnapshot = snapshotUiContext();
    pttFrozenProbeId = (root.DeskAI && typeof root.DeskAI.getPendingVoiceProbeId === "function") ? String(root.DeskAI.getPendingVoiceProbeId() || "") : "";
    if (o.symbol && String(o.symbol).trim()) {
      recCtxSnapshot.symbol = String(o.symbol).trim().toUpperCase();
    }
    setWaveUi(true, 0);

    recTimer = setInterval(function () {
      if (!recActive || myGen !== recGen) return;
      setWaveUi(true, (Date.now() - recStartedAt) / 1000);
    }, 200);
    recMaxTimer = setTimeout(function () {
      if (recActive && myGen === recGen) finish(recViaKey ? "send" : "paste");
    }, MAX_RECORD_MS);

    if (root.DeskCore && root.DeskCore.pushEsc) {
      root.DeskCore.pushEsc("ai-voice-ptt", function () { finish("cancel"); });
    }

    nav.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 },
    }).then(function (stream) {
      if (myGen !== recGen || !recActive) {
        stream.getTracks().forEach(function (t) { try { t.stop(); } catch (_e) {} });
        return;
      }
      recStream = stream;
      startWavePump(stream);
      if (audioCtx && root.DeskAIVoiceStream && root.DeskAIVoiceStream.isAvailable && root.DeskAIVoiceStream.isAvailable()) {
        var boundTurn = root.DeskAIVoiceStream.beginTurn({ mode: recViaKey ? "dispatch" : "transcribe_only", context: recCtxSnapshot, probeId: pttFrozenProbeId, onInterim: strip && strip.interim, onHeard: strip && strip.heard });
        pttStreamTurn = boundTurn;
        if (boundTurn) {
          pttPcmTap = root.DeskAIVoiceStream.attachPcmTap(audioCtx, stream, function (i16) {
            if (boundTurn && boundTurn.isAlive()) boundTurn.pushPcm(i16);
          });
        }
      }
      var cands = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"];
      var chosen = "";
      if (typeof MediaRecorder.isTypeSupported === "function") {
        for (var i = 0; i < cands.length; i++) {
          if (MediaRecorder.isTypeSupported(cands[i])) { chosen = cands[i]; break; }
        }
      }
      var recorder = chosen ? new MediaRecorder(stream, { mimeType: chosen }) : new MediaRecorder(stream);
      recMime = String(recorder.mimeType || chosen || "audio/webm").split(";")[0].trim().toLowerCase();
      recRecorder = recorder;
      recorder.ondataavailable = function (ev) {
        if (myGen === recGen && ev.data && ev.data.size > 0) recChunks.push(ev.data);
      };
      recorder.onstop = function () {
        if (myGen !== recGen) return;
        var mode = recModeAfterStop;
        var elapsed = Date.now() - recStartedAt;
        var chunks = recChunks.slice();
        var mime = recMime;
        var ctxSnap = recCtxSnapshot;
        var probeSnap = pttFrozenProbeId;
        var stTurn = pttStreamTurn;
        var to = strip;
        strip = null;
        if (pttPcmTap) { try { pttPcmTap.stop(); } catch (_eFl) {} pttPcmTap = null; }
        pttStreamTurn = null;
        pttFrozenProbeId = "";
        releaseHardware();
        recActive = false;
        recViaKey = false;
        setWaveUi(false, 0);
        if (root.DeskCore && root.DeskCore.popEsc) root.DeskCore.popEsc("ai-voice-ptt");
        if (mode === "cancel" || elapsed < MIN_RECORD_MS || !chunks.length) {
          if (stTurn) stTurn.cancel();
          if (to) to.close();
          return;
        }
        if (to) to.thinking();
        var blob = new Blob(chunks, { type: mime });
        if (stTurn && stTurn.isAlive()) {
          stTurn.commit({ mode: mode === "send" ? "dispatch" : "transcribe_only", context: ctxSnap, probeId: probeSnap, allowCloudEscalate: true }).then(function (wsRes) {
            if (!wsRes || !wsRes.viaWs) {
              if (wsRes && (wsRes.cancelled || wsRes.authDenied)) { if (wsRes.authDenied) reportNotice("云端语音授权已关闭，已中止本次上传", to); else if (to) to.close(); return; }
              if (wsRes && wsRes.commitSent) {
                var pttHeard = String(wsRes.heard || "");
                var hasTradeCue = !!(root.DeskAIWakeAudio && root.DeskAIWakeAudio.isTradeUtteranceBlockedInFollowup && root.DeskAIWakeAudio.isTradeUtteranceBlockedInFollowup(pttHeard));
                reportNotice(hasTradeCue ? "语音指令响应超时（未自动发单），请核对是否已弹出预览窗后再试" : "语音识别响应超时，请重说", to);
                return;
              }
              uploadAndHandle(blob, mime, mode, ctxSnap, to);
              return;
            }
            if (wsRes.type === "error") { reportNotice(wsRes.error || "语音指令已被安全拦截", to); return; }
            if (mode !== "send") {
              if (to) to.close();
              if (wsRes.ok && wsRes.text) pasteIntoInput(wsRes.text, ctxSnap);
              else reportNotice(wsRes.error || "未听清有效语音内容，请重说");
              return;
            }
            if (wsRes.voice_ctrl === "empty" || wsRes.voice_ctrl === "stop") { if (to) to.close(); return; }
            if (wsRes.ui_action && wsRes.ui_action.live_dialog === "start" && root.DeskAI && root.DeskAI.startGeminiLive) {
              if (to) to.close();
              ensureAiDockVisible();
              root.DeskAI.startGeminiLive();
              return;
            }
            if (wsRes.type === "escalate_cloud" && wsRes.text && root.DeskAI && root.DeskAI.sendPrompt) {
              root.DeskAI.sendPrompt(wsRes.text, true, Object.assign(replyOpts(to), { bypassLocalFast: true, ignorePendingImages: true, skipClearInput: true, context: ctxSnap }));
              return;
            }
            if (wsRes.type === "fast_done" && wsRes.result && root.DeskAI && root.DeskAI.applyFastVoiceDispatch) {
              root.DeskAI.applyFastVoiceDispatch(wsRes.heard || "", wsRes.result, ctxSnap, Object.assign(replyOpts(to), { skipClearInput: true }));
              return;
            }
            uploadAndHandle(blob, mime, mode, ctxSnap, to);
          });
          return;
        }
        uploadAndHandle(blob, mime, mode, ctxSnap, to);
      };
      recorder.start(120);
    }).catch(function () {
      if (myGen !== recGen) return;
      releaseHardware();
      recActive = false;
      recViaKey = false;
      setWaveUi(false, 0);
      if (root.DeskCore && root.DeskCore.popEsc) root.DeskCore.popEsc("ai-voice-ptt");
      reportNotice("无法访问麦克风，请允许浏览器麦克风权限。", strip);
      strip = null;
    });
    return true;
  }

  function finish(mode) {
    if (!recActive) return false;
    var nextMode = mode === "send" ? "send" : mode === "paste" ? "paste" : "cancel";
    recModeAfterStop = nextMode;
    if (recRecorder && recRecorder.state !== "inactive") {
      try { recRecorder.stop(); } catch (_e) {}
      return true;
    }
    // getUserMedia 尚未完成时快速松开/取消：使 gen 失效并立刻清理 UI
    if (pttStreamTurn) { try { pttStreamTurn.cancel(); } catch (_eC) {} pttStreamTurn = null; }
    recGen += 1;
    if (strip) { strip.close(); strip = null; }
    releaseHardware();
    recActive = false;
    recViaKey = false;
    setWaveUi(false, 0);
    if (root.DeskCore && root.DeskCore.popEsc) root.DeskCore.popEsc("ai-voice-ptt");
    return true;
  }

  function bind() {
    if (typeof document === "undefined" || !document.addEventListener) return;
    if (document._voicePttBound) return;
    document._voicePttBound = true;

    document.addEventListener("keydown", function (ev) {
      if (isSpaceEvent(ev) && isOrderModalOpen()) {
        ev.preventDefault();
        ev.stopPropagation();
        return;
      }
      if (!canTriggerOptionSpace(ev) && !canTriggerSpaceKey(ev)) return;
      ev.preventDefault();
      if (ev.repeat || recActive) return;
      start({ viaKey: true });
    }, true);

    document.addEventListener("keyup", function (ev) {
      if (isSpaceEvent(ev) && isOrderModalOpen()) {
        if (recActive) finish("cancel");
        ev.preventDefault();
        ev.stopPropagation();
        return;
      }
      if (recActive && recViaKey && isSpaceEvent(ev)) {
        ev.preventDefault();
        finish("send");
      }
    }, true);

    document.addEventListener("click", function (ev) {
      if (!ev || !ev.target || !ev.target.closest) return;
      if (ev.target.closest("#ai-mic")) {
        ev.preventDefault();
        if (recActive) finish("cancel");
        else start({ viaKey: false });
        return;
      }
      if (ev.target.closest("#ai-ptt-cancel")) {
        ev.preventDefault();
        finish("cancel");
        return;
      }
      if (ev.target.closest("#ai-ptt-to-input")) {
        ev.preventDefault();
        finish("paste");
        return;
      }
      if (ev.target.closest("#ai-ptt-send")) {
        ev.preventDefault();
        finish("send");
      }
    });

    if (root.addEventListener) {
      root.addEventListener("blur", function () { if (recActive) finish("cancel"); });
      root.addEventListener("pagehide", function () { if (recActive) finish("cancel"); });
    }
    if (document.addEventListener) {
      document.addEventListener("visibilitychange", function () {
        if (document.hidden && recActive) finish("cancel");
      });
    }
  }

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bind);
    else bind();
  }

  var tkRec = null;
  var tkStream = null;
  var tkTimer = null;

  function _stopTicketMedia() {
    if (tkTimer) { clearTimeout(tkTimer); tkTimer = null; }
    if (tkStream) {
      try { tkStream.getTracks().forEach(function (t) { t.stop(); }); } catch (_e) {}
      tkStream = null;
    }
    tkRec = null;
  }

  function _uploadTicketAudio(blob, mime, opts, startEpoch, retried) {
    if (!blob || !blob.size) { if (opts.onError) opts.onError("录音过短，请重试"); return; }
    if (blob.size > MAX_LOCAL_AUDIO_BYTES) { if (opts.onError) opts.onError("录音超过 2MB 上限（最长 15 秒）"); return; }
    var fd = new FormData();
    var ext = mime.indexOf("mp4") >= 0 ? "m4a" : mime.indexOf("ogg") >= 0 ? "ogg" : mime.indexOf("wav") >= 0 ? "wav" : "webm";
    fd.append("file", blob, "ticket." + ext);
    fd.append("provider", "local-fast");  // 票据里的麦克风只用本机识别，音频不上云
    var hdrs = {};
    var tok = csrfToken();
    if (tok) hdrs["X-CSRF-Token"] = tok;
    if (opts.onStateChange) opts.onStateChange("transcribing");
    root.fetch("/api/voice-order/local-transcribe", { method: "POST", credentials: "same-origin", headers: hdrs, body: fd })
      .then(function (r) {
        if (r && r.status === 403 && !retried && root.DeskAI && typeof root.DeskAI.refreshCsrfToken === "function") {
          return root.DeskAI.refreshCsrfToken().then(function (nt) {
            if (nt) { _uploadTicketAudio(blob, mime, opts, startEpoch, true); return null; }
            return r.json().catch(function () { return { ok: false, error: "CSRF 校验失败，请刷新页面" }; });
          });
        }
        return r.json().catch(function () { return { ok: false, error: "本机转写响应异常" }; });
      })
      .then(function (res) {
        if (res === null) return;
        if (typeof opts.getEpoch === "function" && opts.getEpoch() !== startEpoch) return;
        if (opts.onStateChange) opts.onStateChange("idle");
        if (!res || !res.ok || !String(res.text || "").trim()) {
          if (opts.onError) opts.onError((res && (res.error || res.message)) || "本机 18081 语音服务未就绪，音频未上云");
          return;
        }
        if (opts.onTranscribed) opts.onTranscribed(String(res.text).trim());
      })
      .catch(function () {
        if (typeof opts.getEpoch === "function" && opts.getEpoch() !== startEpoch) return;
        if (opts.onStateChange) opts.onStateChange("idle");
        if (opts.onError) opts.onError("语音识别请求失败，请检查网络或服务后重试");
      });
  }

  function toggleTicketRecord(opts) {
    var o = opts || {};
    if (tkRec && tkRec.state === "recording") {
      try { tkRec.stop(); } catch (_e) { _stopTicketMedia(); if (o.onStateChange) o.onStateChange("idle"); }
      return;
    }
    if (recActive) finish("cancel");
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || typeof MediaRecorder === "undefined") {
      if (o.onError) o.onError("当前浏览器不支持本机麦克风录音");
      return;
    }
    var startEpoch = typeof o.getEpoch === "function" ? o.getEpoch() : 0;
    if (o.onStateChange) o.onStateChange("recording");
    navigator.mediaDevices.getUserMedia({ audio: true }).then(function (stream) {
      if (typeof o.getEpoch === "function" && o.getEpoch() !== startEpoch) {
        try { stream.getTracks().forEach(function (t) { t.stop(); }); } catch (_e) {}
        if (o.onStateChange) o.onStateChange("idle");
        return;
      }
      tkStream = stream;
      var mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus") ? "audio/webm;codecs=opus" : (MediaRecorder.isTypeSupported("audio/mp4") ? "audio/mp4" : "");
      var chunks = [];
      tkRec = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
      tkRec.ondataavailable = function (e) { if (e.data && e.data.size > 0) chunks.push(e.data); };
      tkRec.onstop = function () {
        var useMime = (tkRec && tkRec.mimeType) || mime || "audio/webm";
        _stopTicketMedia();
        if (typeof o.getEpoch === "function" && o.getEpoch() !== startEpoch) return;
        var blob = new Blob(chunks, { type: useMime });
        _uploadTicketAudio(blob, useMime, o, startEpoch, false);
      };
      tkRec.start(150);
      tkTimer = setTimeout(function () {
        if (tkRec && tkRec.state === "recording") { try { tkRec.stop(); } catch (_e) {} }
      }, MAX_RECORD_MS);
    }).catch(function () {
      _stopTicketMedia();
      if (o.onStateChange) o.onStateChange("idle");
      if (o.onError) o.onError("无法访问麦克风，请允许浏览器麦克风权限");
    });
  }

  root.VoicePTT = {
    start: start,
    finish: finish,
    toggleTicketRecord: toggleTicketRecord,
    isActive: function () { return recActive; },
    isRecording: function () {
      return !!(recActive || (recRecorder && recRecorder.state === "recording") || (tkRec && tkRec.state === "recording"));
    },
    canTriggerSpaceKey: canTriggerSpaceKey,
    canTriggerOptionSpace: canTriggerOptionSpace,
    drawBars: drawBars,
    esc: esc,
  };
})(typeof window !== "undefined" ? window : globalThis);
