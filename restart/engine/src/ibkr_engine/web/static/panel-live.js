/* 面板数据订阅。只连推送 / 兜底拉快照，不改 DOM，不发交易指令。
 * 页面用 PanelLive.connect({ onSnapshot, onStatus }) 接到渲染层。
 */
(function (global) {
  "use strict";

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

  function readOpts(opts) {
    opts = opts || {};
    var body = global.document && global.document.body ? global.document.body.dataset : {};
    return {
      url: opts.url || body.streamPath || "/api/stream",
      snapshotUrl: opts.snapshotUrl || body.snapshotPath || "/api/snapshot",
      fallbackSec: Number(opts.fallbackSec || body.fallbackSec || 30),
      onSnapshot: opts.onSnapshot || function () {},
      onStock: opts.onStock || function () {},
      onStatus: opts.onStatus || function () {},
    };
  }

  function connect(opts) {
    var cfg = readOpts(opts);
    var store = createStore();
    var es = null;
    var fallbackTimer = null;
    var fallbackRec = null;
    var stopped = false;
    var live = false;
    var fallbackSec = cfg.fallbackSec;

    store.subscribe(cfg.onSnapshot);

    function emitStatus(state, message) {
      cfg.onStatus({ state: state, message: message, live: state === "live" });
    }

    function applySnap(snap) {
      if (snap && typeof snap === "object") {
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
          if (!res.ok) return null;
          return res.json();
        })
        .then(function (snap) {
          if (snap) applySnap(snap);
        })
        .catch(function () {});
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

    function bindSource(source) {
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
        emitStatus("reconnecting", "推送断开，正在重连");
        startFallback();
      };
    }

    function openStream() {
      if (stopped) return;
      if (typeof global.EventSource !== "function") {
        emitStatus("fallback", "推送断开，已改兜底刷新");
        startFallback();
        return;
      }
      if (es) {
        try {
          es.close();
        } catch (err) {}
      }
      es = new global.EventSource(cfg.url);
      if (global.PageLifecycle) global.PageLifecycle.scope("panel").sse(es);
      bindSource(es);
    }

    openStream();

    return {
      store: store,
      stop: function () {
        stopped = true;
        live = false;
        stopFallback();
        if (es) {
          try {
            es.close();
          } catch (err) {}
          es = null;
        }
      },
      status: function () {
        return { live: live, fallback: !!(fallbackTimer || fallbackRec) };
      },
    };
  }

  global.PanelLive = {
    createStore: createStore,
    connect: connect,
  };
})(typeof window !== "undefined" ? window : this);
