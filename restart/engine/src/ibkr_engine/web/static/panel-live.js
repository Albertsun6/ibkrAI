/* 面板数据订阅：WebSocket 长连接主通道（/api/ws/panel） + SSE/快照兜底。
 * 只负责建连、心跳、断线退避重连与视图声明，不改 DOM、不发交易指令。
 */
(function (global) {
  "use strict";

  // 后端每 10 秒最多收 60 帧（ws_panel.py MAX_INBOUND_PER_WINDOW）；隔 200ms 一帧最多 50，再快按住方向键会撞上限
  var SYNC_GAP_MS = 200;
  var SYNC_RENEW_MS = 25000;

  function createStore() {
    var data = null;
    var listeners = [];
    return {
      get: function () {
        return data;
      },
      set: function (snap) {
        data = snap;
        listeners.forEach(function (fn) {
          fn(snap);
        });
      },
      subscribe: function (fn) {
        listeners.push(fn);
        if (data) fn(data);
        return function () {
          listeners = listeners.filter(function (item) {
            return item !== fn;
          });
        };
      },
    };
  }

  function defaultWsUrl() {
    var loc = global.location;
    if (!loc || !loc.host) return "";
    var proto = String(loc.protocol || "") === "https:" ? "wss:" : "ws:";
    return proto + "//" + loc.host + "/api/ws/panel";
  }

  function getTabId() {
    if (global.__DESK_TAB_ID) return String(global.__DESK_TAB_ID);
    var id = "t_" + Math.random().toString(36).slice(2, 10) + "_" + Date.now().toString(36);
    global.__DESK_TAB_ID = id;
    return id;
  }

  function isVisible() {
    if (global.document && typeof global.document.hidden === "boolean") {
      return !global.document.hidden;
    }
    return true;
  }

  function readOpts(opts) {
    opts = opts || {};
    var body = global.document && global.document.body ? global.document.body.dataset : {};
    return {
      url: opts.url || body.streamPath || "/api/stream",
      wsUrl: opts.wsUrl !== undefined ? opts.wsUrl : (body.wsPath || defaultWsUrl()),
      snapshotUrl: opts.snapshotUrl || body.snapshotPath || "/api/snapshot",
      fallbackSec: Number(opts.fallbackSec || body.fallbackSec || 30),
      transport: opts.transport || "",
      onSnapshot: opts.onSnapshot || function () {},
      onQuotes: opts.onQuotes || function () {},
      onStock: opts.onStock || function () {},
      onOptions: opts.onOptions || function () {},
      onStatus: opts.onStatus || function () {},
    };
  }

  function connect(opts) {
    var cfg = readOpts(opts);
    var store = createStore();
    var ws = null;
    var es = null;
    var fallbackTimer = null;
    var fallbackRec = null;
    var retryTimer = null;
    var watchdogTimer = null;
    var stopped = false;
    var authStopped = false;
    var live = false;
    var wsReady = false;
    var wsFailStreak = 0;
    var syncSeq = 0;
    var syncTimer = null;
    var lastSyncKey = "";
    var lastSyncAt = 0;
    var lastSnapSeq = 0;
    var minValidSnapSeq = 0;
    var lastSnapEpoch = "";
    var fallbackSec = cfg.fallbackSec;
    var optionsListeners = [];
    var viewState = {
      desk: { active: false, symbols: [], indices: false, book: "" },
      watchlist: { active: false },
      detail: null,
      option_chain: null,
    };

    store.subscribe(cfg.onSnapshot);

    function emitStatus(state, message) {
      cfg.onStatus({ state: state, message: message, live: state === "live", ws: wsReady });
    }

    function noteMutationSeq(seq, epoch) {
      var n = Number(seq || 0);
      var ep = String(epoch || "");
      if (ep && lastSnapEpoch && ep !== lastSnapEpoch) {
        lastSnapEpoch = ep;
        lastSnapSeq = 0;
        minValidSnapSeq = 0;
      } else if (ep && !lastSnapEpoch) {
        lastSnapEpoch = ep;
      }
      if (n > minValidSnapSeq) minValidSnapSeq = n;
    }

    function applySnap(snap) {
      if (snap && typeof snap === "object") {
        var incomingEpoch = String(snap.snapshot_epoch || "");
        if (incomingEpoch && lastSnapEpoch && incomingEpoch !== lastSnapEpoch) {
          lastSnapEpoch = incomingEpoch;
          lastSnapSeq = 0;
          minValidSnapSeq = 0;
        } else if (incomingEpoch && !lastSnapEpoch) {
          lastSnapEpoch = incomingEpoch;
        }
        var incomingSeq = Number(snap.snapshot_seq || 0);
        if (incomingSeq > 0) {
          if (minValidSnapSeq > 0 && incomingSeq <= minValidSnapSeq) return;
          if (lastSnapSeq > 0 && incomingSeq < lastSnapSeq) return;
          if (incomingSeq > lastSnapSeq) lastSnapSeq = incomingSeq;
        }
        var prev = store.get();
        if (snap.fills_omitted && prev && Array.isArray(prev.fills)) {
          snap.fills = prev.fills;
        }
        store.set(snap);
      }
    }

    function parseEventData(ev) {
      if (!ev || !ev.data) return null;
      try {
        return JSON.parse(ev.data);
      } catch (err) {
        return null;
      }
    }

    function clearWatchdog() {
      if (watchdogTimer) {
        global.clearTimeout(watchdogTimer);
        watchdogTimer = null;
      }
    }

    function armWatchdog() {
      clearWatchdog();
      if (!wsReady || stopped) return;
      var ms = isVisible() ? 40000 : 105000;
      watchdogTimer = global.setTimeout(function () {
        if (ws && ws.readyState === 1) {
          try { ws.close(); } catch (err) {}
        }
      }, ms);
    }

    function clearRetry() {
      if (retryTimer) {
        global.clearTimeout(retryTimer);
        retryTimer = null;
      }
    }

    function closeEs() {
      if (es) {
        try { es.close(); } catch (err) {}
        es = null;
      }
    }

    function stopFallback() {
      if (fallbackTimer) {
        global.clearInterval(fallbackTimer);
        fallbackTimer = null;
      }
      if (fallbackRec) {
        if (typeof fallbackRec.clear === "function") fallbackRec.clear();
        fallbackRec = null;
      }
    }

    function pollSnapshot() {
      if (stopped || live) return;
      var fetchFn = global.fetch;
      if (!fetchFn) return;
      fetchFn(cfg.snapshotUrl, { credentials: "same-origin", headers: { Accept: "application/json" } })
        .then(function (res) {
          if (res.status === 401 || res.status === 403) {
            if (global.PageLifecycle) global.PageLifecycle.releaseAll();
            return null;
          }
          if (!res.ok) throw new Error("snapshot " + res.status);
          return res.json();
        })
        .then(function (snap) {
          if (!snap || stopped || live) return;
          emitStatus("fallback", "推送断开，已改兜底刷新");
          applySnap(snap);
        })
        .catch(function () { if (!stopped && !live) emitStatus("offline", ""); });
    }

    function startFallback() {
      if (stopped || fallbackTimer || fallbackRec) return;
      emitStatus("fallback", "推送断开，已改兜底刷新");
      pollSnapshot();
      var ms = Math.max(5, fallbackSec) * 1000;
      if (global.PageLifecycle) {
        fallbackRec = global.PageLifecycle.scope("panel").interval(pollSnapshot, ms);
        return;
      }
      fallbackTimer = global.setInterval(pollSnapshot, ms);
    }

    function canSync() {
      return !!(ws && ws.readyState === 1 && wsReady && !stopped);
    }

    function clearSyncTimer() {
      if (syncTimer) {
        global.clearTimeout(syncTimer);
        syncTimer = null;
      }
    }

    function currentView() {
      return {
        visible: isVisible(),
        desk: viewState.desk,
        watchlist: viewState.watchlist,
        detail: viewState.detail,
        option_chain: viewState.option_chain,
      };
    }

    // 马上发当前状态。连上和切前后台用它，其他走 queueSync
    function sendSyncFrame() {
      clearSyncTimer();
      if (!canSync()) return false;
      var view = currentView();
      try {
        ws.send(JSON.stringify(Object.assign({ type: "sync", seq: ++syncSeq, tab_id: getTabId() }, view)));
      } catch (err) {
        return false;
      }
      lastSyncKey = JSON.stringify(view);
      lastSyncAt = Date.now();
      return true;
    }

    function syncUnchanged() {
      return Date.now() - lastSyncAt < SYNC_RENEW_MS && lastSyncKey === JSON.stringify(currentView());
    }

    // 一次按键会引出好几次声明：和上次一样不发，连着变就合并，到点发当时最新的
    function queueSync() {
      if (!canSync()) return false;
      if (syncTimer || syncUnchanged()) return true;
      var wait = lastSyncAt + SYNC_GAP_MS - Date.now();
      if (wait <= 0) return sendSyncFrame();
      syncTimer = global.setTimeout(function () {
        syncTimer = null;
        if (canSync() && !syncUnchanged()) sendSyncFrame();
      }, wait);
      return true;
    }

    function bindSseSource(source) {
      source.addEventListener("hello", function (ev) {
        var hello = parseEventData(ev);
        if (hello && hello.fallback_poll_sec) fallbackSec = Number(hello.fallback_poll_sec);
      });
      source.addEventListener("snapshot", function (ev) {
        applySnap(parseEventData(ev));
      });
      source.addEventListener("stock", function (ev) {
        var msg = parseEventData(ev);
        if (msg) cfg.onStock(msg);
      });
      source.onopen = function () {
        live = true;
        stopFallback();
        emitStatus("live", "");
      };
      source.onerror = function () {
        live = false;
        if (wsReady) return;
        emitStatus("reconnecting", "推送断开，正在重连");
        startFallback();
      };
    }

    function openSse() {
      if (stopped || authStopped) return;
      if (typeof global.EventSource !== "function") {
        emitStatus("fallback", "推送断开，已改兜底刷新");
        startFallback();
        return;
      }
      if (es) return;
      es = new global.EventSource(cfg.url);
      if (global.PageLifecycle) global.PageLifecycle.scope("panel").sse(es);
      bindSseSource(es);
    }

    function scheduleWsReconnect() {
      if (stopped || authStopped || retryTimer) return;
      var step = Math.min(5, Math.max(0, wsFailStreak - 1));
      var base = Math.min(30000, 1000 * Math.pow(2, step));
      var wait = Math.round(base * (0.8 + Math.random() * 0.4));
      retryTimer = global.setTimeout(function () {
        retryTimer = null;
        openWs();
      }, wait);
    }

    function openWs() {
      if (stopped || authStopped) return;
      if (cfg.transport === "sse" || typeof global.WebSocket !== "function" || !cfg.wsUrl) {
        openSse();
        return;
      }
      clearRetry();
      if (ws) {
        try { ws.close(); } catch (err) {}
        ws = null;
      }
      var sep = cfg.wsUrl.indexOf("?") >= 0 ? "&" : "?";
      var sock = new global.WebSocket(cfg.wsUrl + sep + "tab_id=" + encodeURIComponent(getTabId()));
      ws = sock;
      sock.onopen = function () {
        if (ws !== sock || stopped) {
          try { sock.close(); } catch (err) {}
          return;
        }
        wsReady = true;
        live = true;
        wsFailStreak = 0;
        stopFallback();
        closeEs();
        armWatchdog();
        sendSyncFrame();
        emitStatus("live", "");
      };
      sock.onmessage = function (ev) {
        if (ws !== sock || stopped) return;
        armWatchdog();
        var msg = parseEventData(ev);
        if (!msg || typeof msg !== "object") return;
        if (msg.type === "ping") {
          try {
            sock.send(JSON.stringify({ type: "pong", ts: msg.ts || Date.now() }));
          } catch (err) {}
          return;
        }
        if (msg.type === "snapshot") {
          applySnap(msg.data);
          return;
        }
        if (msg.type === "quotes") {
          cfg.onQuotes(msg.data);
          return;
        }
        if (msg.type === "stock") {
          cfg.onStock(msg.data);
          return;
        }
        if (msg.type === "options") {
          cfg.onOptions(msg.data);
          optionsListeners.forEach(function (fn) {
            try { fn(msg.data); } catch (_e) {}
          });
        }
      };
      sock.onerror = function () {};
      sock.onclose = function (ev) {
        if (ws !== sock) return;
        wsReady = false;
        clearWatchdog();
        clearSyncTimer();
        ws = null;
        if (stopped) {
          live = false;
          return;
        }
        var code = ev && typeof ev.code === "number" ? ev.code : 0;
        if (code === 1008 || code === 4403) {
          authStopped = true;
          stopped = true;
          live = false;
          stopFallback();
          closeEs();
          emitStatus("auth_error", "连接鉴权失效，请刷新或重新验证");
          if (global.PageLifecycle && global.PageLifecycle.releaseAll) global.PageLifecycle.releaseAll();
          return;
        }
        live = false;
        wsFailStreak += 1;
        emitStatus("reconnecting", "推送断开，正在重连");
        if (wsFailStreak >= 2) openSse();
        scheduleWsReconnect();
      };
    }

    function onVisibilityChange() {
      if (stopped) return;
      if (wsReady) {
        armWatchdog();
        sendSyncFrame();
      }
    }

    if (global.document && typeof global.document.addEventListener === "function") {
      global.document.addEventListener("visibilitychange", onVisibilityChange);
    }

    function stop() {
      stopped = true;
      live = false;
      wsReady = false;
      clearRetry();
      clearWatchdog();
      clearSyncTimer();
      stopFallback();
      closeEs();
      if (global.document && typeof global.document.removeEventListener === "function") {
        global.document.removeEventListener("visibilitychange", onVisibilityChange);
      }
      if (ws) {
        try { ws.close(); } catch (err) {}
        ws = null;
      }
    }

    if (global.PageLifecycle) {
      global.PageLifecycle.scope("panel").track(function () {
        if (ws) {
          try { ws.close(); } catch (err) {}
          ws = null;
        }
      });
    }

    openWs();

    return {
      store: store,
      stop: stop,
      isWsReady: function () {
        return Boolean(!stopped && !authStopped && ws && ws.readyState === 1 && wsReady);
      },
      syncView: function (patch) {
        if (patch && typeof patch === "object") {
          if (Object.prototype.hasOwnProperty.call(patch, "desk")) viewState.desk = patch.desk || { active: false, symbols: [], indices: false, book: "" };
          if (Object.prototype.hasOwnProperty.call(patch, "watchlist")) viewState.watchlist = patch.watchlist || { active: false };
          if (Object.prototype.hasOwnProperty.call(patch, "detail")) viewState.detail = patch.detail || null;
          if (Object.prototype.hasOwnProperty.call(patch, "option_chain")) viewState.option_chain = patch.option_chain || null;
          // 接管期权链是一次动作，内容没变也要发
          if (patch.option_chain && patch.option_chain.takeover) lastSyncKey = "";
        }
        return queueSync();
      },
      subscribeSnapshot: function (fn) {
        return typeof fn === "function" ? store.subscribe(fn) : function () {};
      },
      ingestSnapshot: function (snap) {
        applySnap(snap);
      },
      noteMutationSeq: noteMutationSeq,
      latestSnapshotSeq: function () {
        return lastSnapSeq;
      },
      subscribeOptions: function (fn) {
        if (typeof fn !== "function") return function () {};
        optionsListeners.push(fn);
        return function () {
          optionsListeners = optionsListeners.filter(function (item) {
            return item !== fn;
          });
        };
      },
      status: function () {
        return { live: live, ws: wsReady, authStopped: authStopped, fallback: !!(fallbackTimer || fallbackRec) };
      },
    };
  }

  global.PanelLive = {
    createStore: createStore,
    connect: connect,
  };
})(typeof window !== "undefined" ? window : this);
