/* 合天全局统一自然女声朗读播放器（首选服务端 Gemini Aoede / edge-tts 晓晓神经女声，支持自动 CSRF、跨标签原子认领、不打断队列与录音避让）。 */
(function (root) {
  "use strict";

  var AUTO_KEY = "desk.aiAutoTts";
  var CLAIM_LS_KEY = "desk.ttsClaimed.v1";
  var ALERT_QUEUE_MAX = 2;
  var ALERT_DEFAULT_MAX_AGE_MS = 60000;
  var SILENT_WAV_URI = "data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA";

  var ttsSeq = 0;
  var ttsAbort = null;
  var ttsPrefetchAbort = null;
  var ttsAudio = null;
  var ttsAudioUrl = "";
  var ttsActiveBtn = null;
  var sharedAudio = null;
  var audioUnlocked = false;
  var alertQueue = [];
  var claimedLocal = {};
  var bc = null;
  var autoEnabled = false;
  try {
    autoEnabled = !!(root.localStorage && root.localStorage.getItem(AUTO_KEY) === "1");
  } catch (_e) {
    autoEnabled = false;
  }
  try {
    if (typeof root.BroadcastChannel === "function") {
      bc = new root.BroadcastChannel("hetian_tts_claimed");
      bc.onmessage = function (ev) {
        var d = ev && ev.data;
        if (d && d.key) claimedLocal[String(d.key)] = Date.now();
      };
    }
  } catch (_e) {
    bc = null;
  }

  function defaultCsrfToken() {
    if (root.DeskCore && typeof root.DeskCore.csrfToken === "function") {
      var tok = String(root.DeskCore.csrfToken() || "").trim();
      if (tok) return tok;
    }
    if (typeof document !== "undefined" && document.querySelector) {
      var meta = document.querySelector('meta[name="ibkr-csrf"]');
      if (meta) return String(meta.getAttribute("content") || "").trim();
    }
    return "";
  }

  function defaultHeaders() {
    var hdr = { "Content-Type": "application/json" };
    var tok = defaultCsrfToken();
    if (tok) hdr["X-CSRF-Token"] = tok;
    return hdr;
  }

  function defaultRefreshCsrf() {
    if (root.DeskAI && typeof root.DeskAI.refreshCsrfToken === "function") {
      return root.DeskAI.refreshCsrfToken();
    }
    if (!root.fetch) return Promise.resolve("");
    return root.fetch("/api/snapshot", { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) {
        var tok = (r && r.headers && r.headers.get && r.headers.get("X-CSRF-Token")) || "";
        if (tok && typeof document !== "undefined" && document.querySelector) {
          var meta = document.querySelector('meta[name="ibkr-csrf"]');
          if (meta) meta.setAttribute("content", tok);
        }
        return tok;
      })
      .catch(function () { return ""; });
  }

  function isMicBusy() {
    try {
      if (root.VoicePTT && typeof root.VoicePTT.isRecording === "function" && root.VoicePTT.isRecording()) return true;
      if (root.VoicePTT && typeof root.VoicePTT.isActive === "function" && root.VoicePTT.isActive()) return true;
      if (root.DeskAI && typeof root.DeskAI.isLiveOn === "function" && root.DeskAI.isLiveOn()) return true;
      if (typeof document !== "undefined" && document.querySelector) {
        if (document.querySelector(".vptt-bar.is-rec, .ot-mic-btn.is-rec")) return true;
      }
    } catch (_e) {}
    return false;
  }

  function isPlaying() {
    return !!(ttsAbort || (ttsAudio && !ttsAudio.paused) || (root.speechSynthesis && root.speechSynthesis.speaking));
  }

  function pruneClaimed() {
    var now = Date.now();
    for (var k in claimedLocal) {
      if (now - claimedLocal[k] > 900000) delete claimedLocal[k];
    }
  }

  function readClaimMap() {
    try {
      var raw = root.localStorage && root.localStorage.getItem(CLAIM_LS_KEY);
      var parsed = raw ? JSON.parse(raw) : {};
      if (!parsed || typeof parsed !== "object") return {};
      var now = Date.now();
      var out = {};
      for (var k in parsed) {
        if (now - Number(parsed[k] || 0) < 900000) out[k] = Number(parsed[k]);
      }
      return out;
    } catch (_e) {
      return {};
    }
  }

  function markClaimed(key) {
    var now = Date.now();
    claimedLocal[key] = now;
    try {
      if (root.localStorage) {
        var map = readClaimMap();
        map[key] = now;
        root.localStorage.setItem(CLAIM_LS_KEY, JSON.stringify(map));
      }
    } catch (_e) {}
    try {
      if (bc) bc.postMessage({ key: key, ts: now });
    } catch (_e) {}
  }

  function tryClaimAlert(dedupeKey, onClaimed) {
    var key = String(dedupeKey || "").trim();
    if (!key) {
      onClaimed();
      return;
    }
    pruneClaimed();
    if (claimedLocal[key]) return;
    var checkAndClaim = function () {
      if (claimedLocal[key]) return false;
      var map = readClaimMap();
      if (map[key]) {
        claimedLocal[key] = map[key];
        return false;
      }
      markClaimed(key);
      return true;
    };
    if (typeof navigator !== "undefined" && navigator.locks && typeof navigator.locks.request === "function") {
      try {
        navigator.locks.request("hetian_tts_" + key, { ifAvailable: true }, function (lock) {
          if (!lock) return;
          if (checkAndClaim()) onClaimed();
        }).catch(function () {
          if (checkAndClaim()) onClaimed();
        });
        return;
      } catch (_e) {}
    }
    if (checkAndClaim()) onClaimed();
  }

  function pumpAlertQueue() {
    if (isPlaying() || !alertQueue.length) return;
    var now = Date.now();
    while (alertQueue.length) {
      var next = alertQueue.shift();
      if (!next) continue;
      if (now - next.enqueuedAt > next.maxAgeMs) continue;
      if (next.canPlay && !next.canPlay()) continue;
      if (isMicBusy()) continue;
      speak(next.text, {
        auto: true,
        bypassAiAuto: true,
        keepQueue: true,
        canPlay: next.canPlay,
        provider: "auto",
        full: !!next.full,
        onDone: pumpAlertQueue,
      });
      return;
    }
  }

  function enqueueAlert(rawText, opts) {
    var o = opts || {};
    var isFull = !!o.full;
    var summary = isFull ? cleanFullText(rawText) : extractSummary(rawText);
    if (!summary) return;
    var canPlay = typeof o.canPlay === "function" ? o.canPlay : function () { return true; };
    if (!canPlay() || isMicBusy()) return;
    var maxAgeMs = Number(o.maxAgeMs) > 0 ? Number(o.maxAgeMs) : ALERT_DEFAULT_MAX_AGE_MS;
    tryClaimAlert(o.dedupeKey || "", function () {
      if (!canPlay() || isMicBusy()) return;
      if (isPlaying()) {
        alertQueue.push({ text: summary, full: isFull, canPlay: canPlay, enqueuedAt: Date.now(), maxAgeMs: maxAgeMs });
        while (alertQueue.length > ALERT_QUEUE_MAX) alertQueue.shift();
        return;
      }
      speak(summary, {
        auto: true,
        bypassAiAuto: true,
        keepQueue: true,
        canPlay: canPlay,
        provider: "auto",
        full: isFull,
        onDone: pumpAlertQueue,
      });
    });
  }

  function cleanFullText(mdText) {
    return String(mdText || "")
      .replace(/```[\s\S]*?```/g, "")
      .replace(/`([^`]+)`/g, "$1")
      .replace(/\*\*([^*]+)\*\*/g, "$1")
      .replace(/^(?:[#>*\-]+\s+|\d+\.\s+)/gm, "")
      .replace(/\b[0-9a-f]{6,}\.[0-9a-f]{6,}(?:\.\d+)*\b/gi, "")
      .replace(/\s+/g, " ")
      .trim();
  }

  function splitFullChunks(mdText, maxChunkLen) {
    var clean = cleanFullText(mdText);
    if (!clean) return [];
    var cap = Number(maxChunkLen) > 80 ? Number(maxChunkLen) : 560;
    if (clean.length <= cap) return [clean];
    var sentences = clean.split(/(?<=[。！？!?；;\n])/);
    var chunks = [];
    var cur = "";
    for (var i = 0; i < sentences.length; i++) {
      var seg = String(sentences[i] || "").trim();
      if (!seg) continue;
      if (cur && cur.length + seg.length > cap) {
        chunks.push(cur.trim());
        cur = "";
      }
      if (seg.length > cap) {
        for (var pos = 0; pos < seg.length; pos += cap) {
          var slice = seg.slice(pos, pos + cap).trim();
          if (slice) chunks.push(slice);
        }
      } else {
        cur += seg;
      }
    }
    if (cur.trim()) chunks.push(cur.trim());
    return chunks;
  }

  function extractSummary(mdText) {
    var clean = cleanFullText(mdText);
    if (!clean) return "";
    var sentences = clean.split(/(?<=[。！？!?；;\n])/);
    var picked = sentences.slice(0, 3).join("").trim();
    return picked.length > 260 ? picked.slice(0, 260) : picked;
  }

  function syncAutoBtn(btnEl) {
    var btn = btnEl || (typeof document !== "undefined" ? document.getElementById("ai-tts-btn") : null);
    if (!btn) return;
    if (btn.classList) btn.classList.toggle("is-on", autoEnabled);
    btn.textContent = autoEnabled ? "🔊 自动读" : "🔈 自动读";
    if (btn.setAttribute) btn.setAttribute("aria-pressed", autoEnabled ? "true" : "false");
  }

  function isAutoEnabled() {
    return !!autoEnabled;
  }

  function setAutoEnabled(on) {
    autoEnabled = !!on;
    try {
      if (root.localStorage) root.localStorage.setItem(AUTO_KEY, autoEnabled ? "1" : "0");
    } catch (_e) {}
    syncAutoBtn();
    if (autoEnabled) unlockAudio();
    else stop();
    return autoEnabled;
  }

  function toggleAuto() {
    return setAutoEnabled(!autoEnabled);
  }

  function ensureSharedAudio() {
    if (!sharedAudio && typeof Audio !== "undefined") {
      try { sharedAudio = new Audio(); } catch (_e) { sharedAudio = null; }
    }
    return sharedAudio;
  }

  function unlockAudio() {
    if (audioUnlocked) return;
    var a = ensureSharedAudio();
    if (!a || typeof a.play !== "function") return;
    if (ttsAudio && !ttsAudio.paused) {
      audioUnlocked = true;
      return;
    }
    try {
      a.muted = true;
      a.src = SILENT_WAV_URI;
      var p = a.play();
      if (p && typeof p.then === "function") {
        p.then(function () {
          audioUnlocked = true;
          try { a.pause(); a.muted = false; } catch (_e) {}
        }).catch(function () {
          try { a.muted = false; } catch (_e) {}
        });
      } else {
        audioUnlocked = true;
        try { a.pause(); a.muted = false; } catch (_e) {}
      }
    } catch (_e) {
      try { a.muted = false; } catch (_e2) {}
    }
  }

  function captureIdleLabel(btn, explicitLabel) {
    if (!btn) return;
    if (explicitLabel && btn.setAttribute) {
      btn.setAttribute("data-tts-idle-label", String(explicitLabel));
      return;
    }
    if (btn.getAttribute && !btn.getAttribute("data-tts-idle-label")) {
      var cur = String(btn.textContent || "").trim();
      if (cur && cur.indexOf("停止") < 0 && cur.indexOf("合成中") < 0 && btn.setAttribute) {
        btn.setAttribute("data-tts-idle-label", cur);
      }
    }
  }

  function resetBtn(btn, label) {
    if (!btn) return;
    if (btn.classList) btn.classList.remove("is-on");
    var saved = (btn.getAttribute && btn.getAttribute("data-tts-idle-label")) || "";
    btn.textContent = label || saved || "🔈 朗读摘要";
  }

  function stopCurrentPlaybackOnly() {
    ttsSeq += 1;
    if (ttsAbort) {
      try { ttsAbort.abort(); } catch (_e) {}
      ttsAbort = null;
    }
    if (ttsPrefetchAbort) {
      try { ttsPrefetchAbort.abort(); } catch (_e) {}
      ttsPrefetchAbort = null;
    }
    if (ttsAudio) {
      try { ttsAudio.pause(); ttsAudio.onended = null; ttsAudio.onerror = null; ttsAudio.src = ""; } catch (_e) {}
      ttsAudio = null;
    }
    if (ttsAudioUrl && root.URL && root.URL.revokeObjectURL) {
      try { root.URL.revokeObjectURL(ttsAudioUrl); } catch (_e) {}
      ttsAudioUrl = "";
    }
    if (ttsActiveBtn) {
      resetBtn(ttsActiveBtn);
      ttsActiveBtn = null;
    }
    if (root.speechSynthesis) {
      try { root.speechSynthesis.cancel(); } catch (_e) {}
    }
  }

  function stop() {
    alertQueue = [];
    stopCurrentPlaybackOnly();
  }

  function pickFemaleZhVoice(voices, localOnly) {
    var preferred = ["Xiaoxiao", "Xiaoyi", "Meijia", "Sinji", "Shanshan", "Lili", "Tingting"];
    var list = Array.isArray(voices) ? voices : [];
    var zhList = list.filter(function (v) {
      if (!v || !v.lang || v.lang.toLowerCase().indexOf("zh") !== 0) return false;
      if (localOnly && v.localService !== true) return false;
      return true;
    });
    if (!zhList.length) return null;
    for (var p = 0; p < preferred.length; p++) {
      var key = preferred[p].toLowerCase();
      for (var i = 0; i < zhList.length; i++) {
        var nm = String(zhList[i].name || "").toLowerCase();
        if (nm.indexOf(key) >= 0 && (nm.indexOf("natural") >= 0 || nm.indexOf("enhanced") >= 0 || nm.indexOf("premium") >= 0)) {
          return zhList[i];
        }
      }
      for (var j = 0; j < zhList.length; j++) {
        if (String(zhList[j].name || "").toLowerCase().indexOf(key) >= 0) return zhList[j];
      }
    }
    return zhList[0];
  }

  function speakBrowser(summary, mySeq, btnEl, onDone, isAuto, canPlay, localOnly) {
    if (mySeq !== ttsSeq || (isAuto && canPlay && !canPlay()) || (isAuto && isMicBusy())) return;
    if (!root.speechSynthesis || typeof SpeechSynthesisUtterance === "undefined") {
      if (ttsActiveBtn === btnEl) { resetBtn(btnEl); ttsActiveBtn = null; }
      if (onDone) onDone();
      return;
    }
    var voices = root.speechSynthesis.getVoices ? root.speechSynthesis.getVoices() : [];
    var chosen = pickFemaleZhVoice(voices, !!localOnly);
    if (localOnly && !chosen) {
      if (ttsActiveBtn === btnEl) { resetBtn(btnEl); ttsActiveBtn = null; }
      if (onDone) onDone();
      return;
    }
    var utt = new SpeechSynthesisUtterance(summary);
    utt.lang = "zh-CN";
    utt.rate = 1.02;
    if (chosen) utt.voice = chosen;
    if (btnEl) {
      if (btnEl.classList) btnEl.classList.add("is-on");
      btnEl.textContent = "⏹ 停止朗读";
    }
    var finish = function () {
      if (mySeq === ttsSeq && ttsActiveBtn === btnEl) {
        resetBtn(btnEl);
        ttsActiveBtn = null;
      }
      if (onDone) onDone();
    };
    utt.onend = finish;
    utt.onerror = finish;
    root.speechSynthesis.speak(utt);
  }

  function speak(rawMd, opts) {
    var o = opts || {};
    var btnEl = o.btn || null;
    var onDone = typeof o.onDone === "function" ? o.onDone : null;
    var provider = String(o.provider || "auto");
    var isAuto = !!o.auto;
    var isFull = !!o.full;
    var canPlay = typeof o.canPlay === "function"
      ? o.canPlay
      : (o.bypassAiAuto ? function () { return true; } : function () { return autoEnabled; });
    var headersFn = typeof o.headers === "function" ? o.headers : defaultHeaders;
    var refreshCsrf = typeof o.refreshCsrf === "function" ? o.refreshCsrf : defaultRefreshCsrf;

    if (!isAuto && btnEl && ttsActiveBtn === btnEl && isPlaying()) {
      stop();
      return;
    }
    if (isAuto && (!canPlay() || isMicBusy())) {
      if (onDone) onDone();
      return;
    }
    captureIdleLabel(btnEl, o.idleLabel);
    if (o.keepQueue) stopCurrentPlaybackOnly();
    else stop();
    var chunks = isFull ? splitFullChunks(rawMd, 560) : [extractSummary(rawMd)];
    chunks = chunks.filter(function (c) { return !!c; });
    if (!chunks.length) {
      if (onDone) onDone();
      return;
    }
    var mySeq = ttsSeq;
    ttsActiveBtn = btnEl;
    if (provider === "local-fast" || !root.fetch || typeof Audio === "undefined") {
      speakBrowser(chunks.join(" "), mySeq, btnEl, onDone, isAuto, canPlay, provider === "local-fast");
      return;
    }

    function stillAllowed() {
      if (mySeq !== ttsSeq) return false;
      if (isAuto && (!canPlay() || isMicBusy())) return false;
      return true;
    }

    function fetchChunk(chunkText, isPrefetch) {
      var ctrl = root.AbortController ? new root.AbortController() : null;
      if (isPrefetch) ttsPrefetchAbort = ctrl;
      else ttsAbort = ctrl;

      function doReq(retried) {
        return root.fetch("/api/ai/tts", {
          method: "POST",
          credentials: "same-origin",
          headers: headersFn(),
          body: JSON.stringify({ text: chunkText, provider: provider, full: isFull }),
          signal: ctrl ? ctrl.signal : undefined,
        }).then(function (r) {
          if (!stillAllowed()) return null;
          if (r && r.status === 403 && !retried && refreshCsrf) {
            return refreshCsrf().then(function (tok) {
              if (tok && stillAllowed()) return doReq(true);
              return null;
            });
          }
          return r;
        });
      }

      return doReq(false)
        .then(function (resp) {
          if (!resp || !stillAllowed()) return null;
          var ct = String((resp.headers && resp.headers.get && resp.headers.get("content-type")) || "").toLowerCase();
          if (resp.ok && ct.indexOf("audio/") === 0 && typeof resp.blob === "function") {
            return resp.blob().then(function (blob) { return { kind: "audio", blob: blob }; });
          }
          return { kind: "fallback" };
        })
        .catch(function () {
          return { kind: "error" };
        });
    }

    function finishAll(nextLabel) {
      if (mySeq === ttsSeq) {
        if (ttsActiveBtn === btnEl) {
          resetBtn(btnEl, nextLabel);
          ttsActiveBtn = null;
        }
      }
      if (onDone) onDone();
    }

    var prefetched = {};
    function playIndex(idx) {
      if (!stillAllowed()) {
        finishAll();
        return;
      }
      if (idx >= chunks.length) {
        finishAll();
        return;
      }
      var chunkText = chunks[idx];
      if (btnEl) {
        if (btnEl.classList) btnEl.classList.add("is-on");
        if (idx === 0) btnEl.textContent = isAuto ? "⏳ 自动合成中..." : "⏳ 合成中...";
      }
      var prom = prefetched[idx] || fetchChunk(chunkText, false);
      delete prefetched[idx];
      prom.then(function (out) {
        if (!out || !stillAllowed()) {
          if (mySeq === ttsSeq) ttsAbort = null;  // 不清掉就一直算「正在朗读」，旺财叫不醒
          finishAll();
          return;
        }
        ttsAbort = null;
        if (out.kind === "audio" && out.blob && out.blob.size > 0 && root.URL && root.URL.createObjectURL) {
          // 播放当前段的同时后台预取下一段，实现全文零停顿无缝衔接
          if (idx + 1 < chunks.length && !prefetched[idx + 1] && stillAllowed()) {
            prefetched[idx + 1] = fetchChunk(chunks[idx + 1], true);
          }
          var url = root.URL.createObjectURL(out.blob);
          ttsAudioUrl = url;
          var audio = ensureSharedAudio() || new Audio();
          audio.muted = false;
          audio.src = url;
          ttsAudio = audio;
          if (btnEl) {
            if (btnEl.classList) btnEl.classList.add("is-on");
            btnEl.textContent = chunks.length > 1
              ? "⏹ 停止朗读 (" + (idx + 1) + "/" + chunks.length + ")"
              : "⏹ 停止朗读";
          }
          var releaseAudio = function () {
            if (ttsAudio === audio) {
              audio.onended = null;
              audio.onerror = null;
              ttsAudio = null;
            }
            if (ttsAudioUrl === url) {
              try { root.URL.revokeObjectURL(url); } catch (_e) {}
              ttsAudioUrl = "";
            }
          };
          audio.onended = function () {
            releaseAudio();
            if (stillAllowed()) playIndex(idx + 1);
            else finishAll();
          };
          audio.onerror = function () {
            if (mySeq !== ttsSeq) return;
            releaseAudio();
            if (!isAuto) speakBrowser(chunks.slice(idx).join(" "), mySeq, btnEl, onDone, false, canPlay);
            else finishAll();
          };
          var p = audio.play();
          if (p && typeof p.catch === "function") {
            p.catch(function () {
              if (mySeq !== ttsSeq) return;
              releaseAudio();
              if (isAuto) {
                finishAll("🔈 点按秒播");
                return;
              }
              speakBrowser(chunks.slice(idx).join(" "), mySeq, btnEl, onDone, false, canPlay);
            });
          }
          return;
        }
        if (isAuto) {
          finishAll();
          return;
        }
        speakBrowser(chunks.slice(idx).join(" "), mySeq, btnEl, onDone, false, canPlay);
      });
    }

    playIndex(0);
  }

  root.DeskAITts = {
    speak: speak,
    enqueueAlert: enqueueAlert,
    stop: stop,
    isPlaying: isPlaying,
    isMicBusy: isMicBusy,
    isActiveBtn: function (btn) { return !!btn && ttsActiveBtn === btn; },
    extractSummary: extractSummary,
    splitFullChunks: splitFullChunks,
    isAutoEnabled: isAutoEnabled,
    setAutoEnabled: setAutoEnabled,
    toggleAuto: toggleAuto,
    syncAutoBtn: syncAutoBtn,
    unlockAudio: unlockAudio,
  };
})(typeof window !== "undefined" ? window : globalThis);
