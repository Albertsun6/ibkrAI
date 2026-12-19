/* 合天 AI 流式专有词转写客户端（window.DeskAIVoiceStream，ADR-0030）。
 * 严守物理隔离：仅负责 /api/ai/transcribe-ws 16kHz PCM 推流、实时字幕回传与快车道结果转发，绝不触碰报单接口。
 */
(function (root) {
  "use strict";

  var SAMPLE_RATE = 16000;
  var FRAME_SAMPLES = 640;
  var IDLE_CLOSE_MS = 70000;
  var COMMIT_TIMEOUT_MS = 8500;
  var MAX_PENDING_CHUNKS = 250;
  var CORRECTION_CUE_RE = /(?:不对|不是|改成|换成|改一下|重说|错了|等一下|等等)$/;

  var ws = null;
  var wsConnecting = null;
  var idleTimer = null;
  var turnSeq = 0;
  var activeTurn = null;

  function csrfToken() {
    if (root.DeskCore && typeof root.DeskCore.csrfToken === "function") {
      var t = root.DeskCore.csrfToken();
      if (t) return t;
    }
    if (typeof document !== "undefined" && document.querySelector) {
      var m = document.querySelector('meta[name="ibkr-csrf"]');
      if (m) return String(m.getAttribute("content") || "").trim();
    }
    return "";
  }

  function refreshCsrf() {
    if (root.DeskAI && typeof root.DeskAI.refreshCsrfToken === "function") return root.DeskAI.refreshCsrfToken();
    return Promise.resolve("");
  }

  function activeProvider() {
    return (root.DeskAI && typeof root.DeskAI.getActiveProvider === "function") ? String(root.DeskAI.getActiveProvider() || "") : "";
  }

  function isAvailable() {
    if (typeof root.WebSocket !== "function" || typeof root.fetch !== "function") return false;
    if (root.DeskAI && typeof root.DeskAI.canUseCloudDirectAudio === "function" && !root.DeskAI.canUseCloudDirectAudio(true)) return false;
    var p = activeProvider();
    return p !== "local-fast" && p !== "local-llm" && p.indexOf("local:") !== 0;
  }

  function touchIdle() {
    if (idleTimer) { clearTimeout(idleTimer); idleTimer = null; }
    if (ws && ws.readyState === 1 && !activeTurn) {
      idleTimer = setTimeout(function () {
        idleTimer = null;
        if (!activeTurn) closeWs();
      }, IDLE_CLOSE_MS);
    }
  }

  function closeWs() {
    if (idleTimer) { clearTimeout(idleTimer); idleTimer = null; }
    if (ws) {
      try { ws.onopen = ws.onmessage = ws.onerror = ws.onclose = null; ws.close(); } catch (_e) {}
      ws = null;
    }
    wsConnecting = null;
  }

  function failActiveTurn(reason, extra) {
    var t = activeTurn;
    if (!t) return;
    activeTurn = null;
    if (t.timer) { clearTimeout(t.timer); t.timer = null; }
    t.closed = true;
    if (reason === "commit_timeout" && ws && ws.readyState === 1 && t.started) {
      try { ws.send(JSON.stringify({ type: "cancel", turn_id: t.turnId })); } catch (_eC) {}
    }
    touchIdle();
    if (t.resolveCommit) {
      var fn = t.resolveCommit;
      t.resolveCommit = null;
      fn(Object.assign({ viaWs: false, commitSent: !!t.commitSent, heard: t.heard || t.lastInterim || "", error: reason || "ws_closed" }, extra || {}));
    }
  }

  function fetchTicket(retried) {
    var hdrs = { "Content-Type": "application/json" };
    var tok = csrfToken();
    if (tok) hdrs["X-CSRF-Token"] = tok;
    return root.fetch("/api/ai/live-ticket", {
      method: "POST",
      credentials: "same-origin",
      headers: hdrs,
      body: "{}",
    }).then(function (r) {
      if (r && r.status === 403 && !retried) {
        return refreshCsrf().then(function (nt) { return nt ? fetchTicket(true) : null; });
      }
      if (!r || !r.ok) return null;
      return r.json().catch(function () { return null; });
    }).then(function (d) {
      return (d && d.ok && d.ticket) ? String(d.ticket) : "";
    }).catch(function () { return ""; });
  }

  function ensureWs() {
    if (!isAvailable()) return Promise.resolve(null);
    if (ws && ws.readyState === 1) return Promise.resolve(ws);
    if (wsConnecting) return wsConnecting;
    wsConnecting = fetchTicket(false).then(function (ticket) {
      if (!ticket || !isAvailable()) { wsConnecting = null; return null; }
      return new Promise(function (resolve) {
        var proto = (root.location && root.location.protocol === "https:") ? "wss:" : "ws:";
        var host = (root.location && root.location.host) ? root.location.host : "127.0.0.1:8787";
        var prov = encodeURIComponent(activeProvider() || "");
        var sock;
        try {
          sock = new root.WebSocket(proto + "//" + host + "/api/ai/transcribe-ws?ticket=" + encodeURIComponent(ticket) + "&provider=" + prov);
        } catch (_e) {
          wsConnecting = null; resolve(null); return;
        }
        sock.binaryType = "arraybuffer";
        var settled = false;
        var openTimer = setTimeout(function () {
          if (settled) return;
          settled = true;
          try { sock.close(); } catch (_e2) {}
          wsConnecting = null;
          resolve(null);
        }, 2500);

        sock.onopen = function () {
          if (settled) return;
          settled = true;
          clearTimeout(openTimer);
          ws = sock;
          wsConnecting = null;
          touchIdle();
          resolve(sock);
        };
        sock.onmessage = function (ev) {
          var msg = null;
          try { msg = JSON.parse(ev.data); } catch (_e) { return; }
          if (!msg || !msg.type) return;
          var t = activeTurn;
          if (!t || (msg.turn_id && msg.turn_id !== t.turnId)) return;
          if (msg.type === "interim" && msg.text) {
            t.lastInterim = String(msg.text);
            if (typeof t.onInterim === "function") { try { t.onInterim(t.lastInterim); } catch (_eI) {} }
          } else if (msg.type === "heard") {
            t.heard = String(msg.text || "");
            if (typeof t.onHeard === "function") { try { t.onHeard(t.heard); } catch (_eH) {} }
          } else if (msg.type === "fast_done" || msg.type === "escalate_cloud" || msg.type === "final" || msg.type === "error") {
            activeTurn = null;
            if (t.timer) { clearTimeout(t.timer); t.timer = null; }
            t.closed = true;
            touchIdle();
            if (t.resolveCommit) {
              var fn = t.resolveCommit;
              t.resolveCommit = null;
              if (msg.type === "error" && !msg.fatal_only) {
                fn({ viaWs: false, error: String(msg.error || "ws_error") });
              } else {
                fn(Object.assign({ viaWs: true }, msg));
              }
            }
          }
        };
        sock.onerror = function () {
          if (!settled) { settled = true; clearTimeout(openTimer); wsConnecting = null; resolve(null); }
          if (ws === sock) ws = null;
          failActiveTurn("ws_error");
        };
        sock.onclose = function (closeEv) {
          if (!settled) { settled = true; clearTimeout(openTimer); wsConnecting = null; resolve(null); }
          if (ws === sock) ws = null;
          var authDenied = !!(closeEv && closeEv.code === 4403);
          failActiveTurn(authDenied ? "auth_denied" : "ws_closed", { authDenied: authDenied });
        };
      });
    });
    return wsConnecting;
  }

  function prewarm(ctx) {
    if (!isAvailable()) return Promise.resolve(false);
    return ensureWs().then(function (sock) {
      if (!sock || sock.readyState !== 1) return false;
      try {
        sock.send(JSON.stringify({ type: "prewarm", context: ctx || {}, provider: activeProvider() }));
        touchIdle();
        return true;
      } catch (_e) { return false; }
    });
  }

  function toArrayBuffer(chunk) {
    if (!chunk) return null;
    if (chunk instanceof ArrayBuffer) return chunk;
    if (ArrayBuffer.isView(chunk)) return chunk.buffer.slice(chunk.byteOffset, chunk.byteOffset + chunk.byteLength);
    return null;
  }

  function beginTurn(opts) {
    var o = opts || {};
    if (!isAvailable()) return null;
    if (activeTurn) {
      try { activeTurn.cancel(); } catch (_e) {}
    }
    if (idleTimer) { clearTimeout(idleTimer); idleTimer = null; }

    var turnId = "vt_" + (++turnSeq) + "_" + Date.now();
    var state = {
      turnId: turnId,
      started: false,
      committed: false,
      commitSent: false,
      overflowed: false,
      closed: false,
      pendingPcm: [],
      pendingCommit: null,
      resolveCommit: null,
      timer: null,
      lastInterim: "",
      heard: "",
      onInterim: o.onInterim || null,
      onHeard: o.onHeard || null,
      cancel: null,
    };
    activeTurn = state;

    function flushToSock(sock) {
      if (!sock || sock.readyState !== 1 || state.closed || activeTurn !== state) return false;
      if (!state.started) {
        state.started = true;
        try {
          sock.send(JSON.stringify({
            type: "start",
            turn_id: turnId,
            mode: o.mode || "dispatch",
            context: o.context || {},
            read_only: !!o.readOnly,
            probe_id: String(o.probeId || ""),
            allow_cloud_escalate: o.allowCloudEscalate !== false,
            provider: activeProvider(),
            session_id: String(o.sessionId || ""),
          }));
        } catch (_e) { failActiveTurn("send_start_failed"); return false; }
      }
      while (state.pendingPcm.length) {
        var ab = state.pendingPcm.shift();
        try { sock.send(ab); } catch (_e2) { failActiveTurn("send_pcm_failed"); return false; }
      }
      if (state.pendingCommit) {
        var cPayload = state.pendingCommit;
        state.pendingCommit = null;
        try { sock.send(JSON.stringify(cPayload)); state.commitSent = true; } catch (_e3) { failActiveTurn("send_commit_failed"); return false; }
      }
      return true;
    }

    ensureWs().then(function (sock) {
      if (state.closed || activeTurn !== state) return;
      if (!sock || sock.readyState !== 1) { failActiveTurn("ws_unavailable"); return; }
      flushToSock(sock);
    });

    function pushPcm(chunk) {
      if (state.closed || state.committed || state.overflowed || activeTurn !== state) return false;
      var ab = toArrayBuffer(chunk);
      if (!ab || ab.byteLength === 0) return false;
      if (ws && ws.readyState === 1 && state.started && !state.pendingPcm.length) {
        try { ws.send(ab); return true; } catch (_e) { failActiveTurn("send_pcm_failed"); return false; }
      }
      if (state.pendingPcm.length < MAX_PENDING_CHUNKS) state.pendingPcm.push(ab);
      else state.overflowed = true;
      return true;
    }

    function commit(cOpts) {
      if (state.closed || activeTurn !== state) return Promise.resolve({ viaWs: false, commitSent: !!state.commitSent, error: "turn_closed" });
      if (state.committed) return Promise.resolve({ viaWs: false, commitSent: true, error: "already_committed" });
      state.committed = true;
      if (state.overflowed) {
        cancel();
        return Promise.resolve({ viaWs: true, type: "error", fatal_only: true, error: "录音缓冲溢出，已中止本次指令，请精简重说" });
      }
      var co = cOpts || {};
      var payload = {
        type: "commit",
        turn_id: turnId,
        mode: co.mode || o.mode || "dispatch",
        context: co.context || o.context || {},
        read_only: co.readOnly !== undefined ? !!co.readOnly : !!o.readOnly,
        probe_id: String(co.probeId !== undefined ? co.probeId : (o.probeId || "")),
        allow_cloud_escalate: co.allowCloudEscalate !== undefined ? !!co.allowCloudEscalate : (o.allowCloudEscalate !== false),
        provider: activeProvider(),
      };
      return new Promise(function (resolve) {
        state.resolveCommit = resolve;
        state.timer = setTimeout(function () {
          state.timer = null;
          failActiveTurn("commit_timeout");
        }, COMMIT_TIMEOUT_MS);
        state.pendingCommit = payload;
        if (ws && ws.readyState === 1) flushToSock(ws);
      });
    }

    function cancel() {
      if (state.closed) return;
      state.closed = true;
      if (activeTurn === state) activeTurn = null;
      if (state.timer) { clearTimeout(state.timer); state.timer = null; }
      if (ws && ws.readyState === 1 && state.started) {
        try { ws.send(JSON.stringify({ type: "cancel", turn_id: turnId })); } catch (_e) {}
      }
      if (state.resolveCommit) {
        var fn = state.resolveCommit;
        state.resolveCommit = null;
        fn({ viaWs: false, cancelled: true });
      }
      touchIdle();
    }
    state.cancel = cancel;

    return {
      turnId: turnId,
      pushPcm: pushPcm,
      commit: commit,
      cancel: cancel,
      getLastInterim: function () { return state.lastInterim; },
      isAlive: function () { return !state.closed && activeTurn === state; },
    };
  }

  function attachPcmTap(audioCtx, mediaStream, onPcm) {
    if (!audioCtx || !mediaStream || typeof onPcm !== "function" || typeof audioCtx.createScriptProcessor !== "function") {
      return { stop: function () {} };
    }
    var inRate = Number(audioCtx.sampleRate) || 48000;
    var ratio = inRate / SAMPLE_RATE;
    var src = null, proc = null, zero = null;
    var outBuf = new Int16Array(FRAME_SAMPLES), outPos = 0, phase = 0;
    try {
      src = audioCtx.createMediaStreamSource(mediaStream);
      proc = audioCtx.createScriptProcessor(2048, 1, 1);
      zero = audioCtx.createGain();
      zero.gain.value = 0;
      proc.onaudioprocess = function (ev) {
        var ch = ev.inputBuffer.getChannelData(0);
        if (!ch || !ch.length) return;
        while (phase < ch.length) {
          var idx = Math.floor(phase);
          var s = Math.max(-1, Math.min(1, ch[idx] || 0));
          outBuf[outPos++] = s < 0 ? Math.round(s * 32768) : Math.round(s * 32767);
          if (outPos >= FRAME_SAMPLES) {
            onPcm(new Int16Array(outBuf));
            outPos = 0;
          }
          phase += ratio;
        }
        phase -= ch.length;
      };
      src.connect(proc);
      proc.connect(zero);
      zero.connect(audioCtx.destination);
    } catch (_e) {
      return { stop: function () {} };
    }
    return {
      stop: function () {
        if (outPos > 0) {
          try { onPcm(outBuf.slice(0, outPos)); } catch (_eF) {}
          outPos = 0;
        }
        try { if (proc) { proc.onaudioprocess = null; proc.disconnect(); } } catch (_e1) {}
        try { if (zero) zero.disconnect(); } catch (_e2) {}
        try { if (src) src.disconnect(); } catch (_e3) {}
        proc = null; zero = null; src = null;
      },
    };
  }

  root.DeskAIVoiceStream = {
    isAvailable: isAvailable,
    prewarm: prewarm,
    beginTurn: beginTurn,
    attachPcmTap: attachPcmTap,
    isCorrectionCue: function (text) { return CORRECTION_CUE_RE.test(String(text || "").trim()); },
    close: closeWs,
  };
})(typeof window !== "undefined" ? window : globalThis);
