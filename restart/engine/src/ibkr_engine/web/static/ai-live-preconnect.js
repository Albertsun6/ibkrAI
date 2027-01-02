/* Gemini Live 单活跃页签预连控制器（window.DeskAILivePreconnect）。
   - 仅在可见活跃页签且协议为 interactions 时建立 standby 预连（待命期绝不开麦、绝不推音频）；
   - 切后台超过 5 分钟或关闭页面自动销毁释放配额；
   - 点击通话或唤醒词命中时 0ms 接管已就绪连接并发送 activate，挂断后自动归还 standby。 */
(function (global) {
  "use strict";

  var CHANNEL_NAME = "hetian_live_preconnect";
  var LEASE_KEY = "hetian.livePreconnectOwner";
  var DEFAULT_BG_RELEASE_MS = 300000; // 5 分钟
  var TAB_ID = "tab_" + Math.random().toString(36).slice(2) + "_" + Date.now();

  var enabled = false;
  var deps = null;
  var ws = null;
  var state = "idle"; // idle | connecting | standby | parked
  var standbyMeta = null;
  var bgTimer = null;
  var retryTimer = null;
  var channel = null;
  var listenersBound = false;
  var activeCallCount = 0;

  function bgReleaseMs() {
    var ov = Number(global.__DESK_LIVE_BG_RELEASE_MS);
    return isFinite(ov) && ov > 0 ? ov : DEFAULT_BG_RELEASE_MS;
  }

  function isVisible() {
    var doc = global.document;
    return !doc || !doc.visibilityState || doc.visibilityState === "visible";
  }

  function clearTimers() {
    if (bgTimer) { clearTimeout(bgTimer); bgTimer = null; }
    if (retryTimer) { clearTimeout(retryTimer); retryTimer = null; }
  }

  function closeStandby(sendClose) {
    clearTimers();
    var sock = ws;
    ws = null;
    standbyMeta = null;
    state = "idle";
    if (!sock) return;
    try {
      sock.onmessage = null;
      sock.onerror = null;
      sock.onclose = null;
      if (sendClose && sock.readyState === 1) {
        try { sock.send(JSON.stringify({ type: "close" })); } catch (_e) {}
      }
      sock.close();
    } catch (_e2) {}
  }

  function broadcastClaim() {
    if (channel) {
      try { channel.postMessage({ type: "claim", tabId: TAB_ID }); } catch (_e) {}
    }
    try {
      if (global.localStorage) {
        global.localStorage.setItem(LEASE_KEY, JSON.stringify({ tabId: TAB_ID, ts: Date.now() }));
      }
    } catch (_e2) {}
  }

  function reqTicket(retried) {
    var csrfHeaders = (deps && deps.csrfHeaders) || function () { return { "Content-Type": "application/json" }; };
    var refreshCsrf = (deps && deps.refreshCsrfToken) || function () { return Promise.resolve(""); };
    return fetch("/api/ai/live-ticket", {
      method: "POST",
      credentials: "same-origin",
      headers: csrfHeaders(),
      body: "{}",
    }).then(function (r) {
      if (r && r.status === 403 && !retried) {
        return refreshCsrf().then(function (tok) {
          if (tok) return reqTicket(true);
          return null;
        });
      }
      return r && r.ok ? r.json().catch(function () { return null; }) : null;
    }).then(function (d) {
      return d && d.ok && d.ticket ? d.ticket : null;
    }).catch(function () { return null; });
  }

  function bindStandbyHandlers(sock) {
    sock.onmessage = function (ev) {
      if (ws !== sock || typeof ev.data !== "string") return;
      var msg;
      try { msg = JSON.parse(ev.data); } catch (_e) { return; }
      if (!msg || typeof msg !== "object") return;
      if (msg.type === "standby_ready") {
        state = "standby";
        standbyMeta = msg;
      } else if (msg.type === "error") {
        closeStandby(false);
      }
    };
    sock.onerror = function () {
      if (ws === sock) closeStandby(false);
    };
    sock.onclose = function () {
      if (ws === sock) {
        ws = null;
        standbyMeta = null;
        state = "idle";
      }
    };
  }

  function ensureStandby() {
    if (!enabled || !isVisible() || activeCallCount > 0) return;
    if (state === "connecting" || (state === "standby" && ws && ws.readyState === 1)) return;
    if (typeof fetch !== "function" || typeof global.WebSocket !== "function") return;
    if (global.isSecureContext === false) return;
    clearTimers();
    state = "connecting";
    broadcastClaim();
    reqTicket(false).then(function (ticket) {
      if (!ticket || !enabled || !isVisible() || activeCallCount > 0 || state !== "connecting") {
        if (state === "connecting") state = "idle";
        return;
      }
      var loc = global.location || { protocol: "http:", host: "127.0.0.1" };
      var proto = loc.protocol === "https:" ? "wss:" : "ws:";
      var url = proto + "//" + loc.host + "/api/ai/live-ws?ticket=" + encodeURIComponent(ticket) + "&audio=bin&mode=standby";
      var sock = new global.WebSocket(url);
      sock.binaryType = "arraybuffer";
      ws = sock;
      bindStandbyHandlers(sock);
    });
  }

  function onVisibilityChange() {
    if (!enabled) return;
    if (!isVisible()) {
      if (activeCallCount > 0) return;
      if (bgTimer) clearTimeout(bgTimer);
      bgTimer = setTimeout(function () {
        bgTimer = null;
        if (!isVisible() && activeCallCount === 0) closeStandby(true);
      }, bgReleaseMs());
    } else {
      if (bgTimer) { clearTimeout(bgTimer); bgTimer = null; }
      ensureStandby();
    }
  }

  function bindGlobalListeners() {
    if (listenersBound) return;
    listenersBound = true;
    if (typeof global.BroadcastChannel === "function") {
      try {
        channel = new global.BroadcastChannel(CHANNEL_NAME);
        channel.onmessage = function (ev) {
          var d = ev && ev.data;
          if (d && d.type === "claim" && d.tabId && d.tabId !== TAB_ID && activeCallCount === 0) {
            closeStandby(true);
          }
        };
      } catch (_e) { channel = null; }
    }
    if (global.addEventListener) {
      global.addEventListener("storage", function (ev) {
        if (ev && ev.key === LEASE_KEY && ev.newValue && activeCallCount === 0) {
          try {
            var d = JSON.parse(ev.newValue);
            if (d && d.tabId && d.tabId !== TAB_ID) closeStandby(true);
          } catch (_e) {}
        }
      });
      global.addEventListener("pagehide", function () { closeStandby(true); });
      global.addEventListener("beforeunload", function () { closeStandby(true); });
    }
    if (global.document && global.document.addEventListener) {
      global.document.addEventListener("visibilitychange", onVisibilityChange);
    }
  }

  function configure(status, helpers) {
    deps = helpers || deps;
    enabled = !!(status && status.gemini_live_ready && status.gemini_live_preconnect);
    bindGlobalListeners();
    if (!enabled) {
      closeStandby(true);
      return;
    }
    if (isVisible()) ensureStandby();
  }

  function takeover(contextObj) {
    activeCallCount += 1;
    clearTimers();
    if (!enabled || state !== "standby" || !ws || ws.readyState !== 1) {
      if (ws) closeStandby(false);
      return null;
    }
    var sock = ws;
    var meta = standbyMeta;
    ws = null;
    standbyMeta = null;
    state = "idle";
    sock.onmessage = null;
    sock.onerror = null;
    sock.onclose = null;
    return {
      ws: sock,
      meta: meta,
      sendActivate: function () {
        try {
          sock.send(JSON.stringify({ type: "activate", context: contextObj || null }));
          return true;
        } catch (_e) {
          return false;
        }
      },
    };
  }

  function park(sock, opts) {
    if (activeCallCount > 0) activeCallCount -= 1;
    var keep = !!(enabled && isVisible() && sock && sock.readyState === 1 && !(opts && opts.destroy));
    if (!keep) return false;
    closeStandby(false);
    ws = sock;
    state = "connecting";
    bindStandbyHandlers(sock);
    try {
      sock.send(JSON.stringify({ type: "standby" }));
      return true;
    } catch (_e) {
      closeStandby(false);
      return false;
    }
  }

  function notifyCallEnded() {
    if (activeCallCount > 0) activeCallCount -= 1;
    if (enabled && isVisible() && activeCallCount === 0) {
      retryTimer = setTimeout(function () {
        retryTimer = null;
        ensureStandby();
      }, 1500);
    }
  }

  function boot(helpers) {
    deps = helpers || deps;
    if (typeof fetch !== "function") return Promise.resolve(null);
    return fetch("/api/ai/status", { credentials: "same-origin" })
      .then(function (r) { return r && r.ok ? r.json() : null; })
      .then(function (st) {
        if (st && typeof st === "object") configure(st, deps);
        return st;
      })
      .catch(function () { return null; });
  }

  var api = {
    boot: boot,
    configure: configure,
    ensureStandby: ensureStandby,
    takeover: takeover,
    park: park,
    notifyCallEnded: notifyCallEnded,
    shutdown: function () { closeStandby(true); },
    getState: function () { return { enabled: enabled, state: state, hasWs: !!ws, activeCallCount: activeCallCount, tabId: TAB_ID }; },
  };
  global.DeskAILivePreconnect = api;
  if (typeof window !== "undefined") window.DeskAILivePreconnect = api;
})(typeof window !== "undefined" ? window : globalThis);
