/* 页面数据生命周期（C-13）。切页、关掉详情栏 / 多图 / 个股主页时释放这一页的数据。
   新面板用 scope / release / cache，不要各自留定时器和大数组。
   行情订阅的退订由各页在 disposer 里发；这里负责定时器、SSE、图表实例和大数组。
   缓存上限见 MEASURED，由 scripts/measure_page_lifecycle.py 实测后写入。 */
(function (global) {
  "use strict";

  /* measured-caps:begin */
  var MEASURED = {"bars":12,"news":341,"heap_bytes":1044652,"heap_baseline":674820,"heap_after_release":704036,"switches":36,"growth":0.0169,"bytes_per_symbol":23915,"bytes_per_news":328,"detail_open":1,"detail_after_leave":0,"watchlist_open":1,"watchlist_after_leave":0,"logout_page":0};
  /* measured-caps:end */

  var CAPS = { bars: MEASURED.bars, news: MEASURED.news };
  var scopes = {};
  var caches = {};
  var logoutHooks = [];
  var visibilityHooks = [];
  var hiddenFlag = false;

  function hidden() {
    if (global.document && typeof global.document.hidden === "boolean") return !!global.document.hidden;
    return hiddenFlag;
  }

  function dropValue(val) {
    if (!val) return;
    if (Array.isArray(val)) {
      val.length = 0;
      return;
    }
    if (typeof val !== "object") return;
    ["bars", "ticks", "items", "rows", "news"].forEach(function (key) {
      if (Array.isArray(val[key])) val[key].length = 0;
    });
  }

  function createLru(limit) {
    var cap = Math.max(1, limit | 0);
    var order = [];
    var map = {};

    function touch(key) {
      var index = order.indexOf(key);
      if (index >= 0) order.splice(index, 1);
      order.push(key);
    }

    function evict() {
      while (order.length > cap) {
        var old = order.shift();
        dropValue(map[old]);
        delete map[old];
      }
    }

    return {
      limit: cap,
      get: function (key) {
        if (!Object.prototype.hasOwnProperty.call(map, key)) return undefined;
        touch(key);
        return map[key];
      },
      peek: function (key) {
        return map[key];
      },
      set: function (key, value) {
        map[key] = value;
        touch(key);
        evict();
        return value;
      },
      has: function (key) {
        return Object.prototype.hasOwnProperty.call(map, key);
      },
      delete: function (key) {
        if (!Object.prototype.hasOwnProperty.call(map, key)) return false;
        dropValue(map[key]);
        delete map[key];
        var index = order.indexOf(key);
        if (index >= 0) order.splice(index, 1);
        return true;
      },
      clear: function () {
        order.forEach(function (key) {
          dropValue(map[key]);
        });
        order = [];
        map = {};
      },
      size: function () {
        return order.length;
      },
      keys: function () {
        return order.slice();
      },
      recent: function () {
        var out = [];
        for (var i = order.length - 1; i >= 0; i--) out.push(map[order[i]]);
        return out;
      },
    };
  }

  function Scope(name) {
    this.name = name;
    this.disposers = [];
    this.timers = [];
    this.charts = [];
    this.holds = [];
    this.ssses = [];
    this.paused = false;
  }

  Scope.prototype.track = function (fn) {
    if (typeof fn === "function") this.disposers.push(fn);
    return fn;
  };

  Scope.prototype._arm = function (rec) {
    var self = this;
    if (this.paused || hidden() || rec.done) return;
    if (rec.kind === "timeout") {
      rec.id = global.setTimeout(function () {
        rec.done = true;
        rec.id = 0;
        rec.fn();
      }, rec.ms);
      return;
    }
    rec.id = global.setInterval(function () {
      if (self.paused || hidden()) return;
      rec.fn();
    }, rec.ms);
  };

  Scope.prototype.timeout = function (fn, ms) {
    var rec = { kind: "timeout", fn: fn, ms: ms, id: 0, done: false };
    this.timers.push(rec);
    this._arm(rec);
    rec.clear = function () {
      Scope.prototype.clearTimer.call(scopes[rec._scope] || { timers: [], paused: false }, rec);
    };
    rec._scope = this.name;
    return rec;
  };

  Scope.prototype.interval = function (fn, ms) {
    var rec = { kind: "interval", fn: fn, ms: ms, id: 0, done: false };
    rec._scope = this.name;
    this.timers.push(rec);
    this._arm(rec);
    rec.clear = function () {
      var sc = scopes[rec._scope];
      if (sc) sc.clearTimer(rec);
    };
    return rec;
  };

  Scope.prototype.clearTimer = function (rec) {
    if (!rec) return;
    rec.done = true;
    if (rec.id) {
      if (rec.kind === "interval") global.clearInterval(rec.id);
      else global.clearTimeout(rec.id);
      rec.id = 0;
    }
    var index = this.timers.indexOf(rec);
    if (index >= 0) this.timers.splice(index, 1);
  };

  Scope.prototype.sse = function (source) {
    this.ssses = this.ssses.filter(function (es) {
      return es && es.readyState !== 2;
    });
    this.ssses.push(source);
    return source;
  };

  Scope.prototype.chart = function (chart) {
    this.charts.push(chart);
    return chart;
  };

  Scope.prototype.hold = function (bucket, value) {
    for (var i = 0; i < this.holds.length; i++) {
      if (this.holds[i].bucket === bucket) {
        this.holds[i].value = value;
        return value;
      }
    }
    this.holds.push({ bucket: bucket, value: value });
    return value;
  };

  Scope.prototype.pause = function () {
    this.paused = true;
    this.timers.forEach(function (rec) {
      if (!rec.id) return;
      if (rec.kind === "interval") global.clearInterval(rec.id);
      else global.clearTimeout(rec.id);
      rec.id = 0;
    });
  };

  Scope.prototype.resume = function () {
    var self = this;
    this.paused = false;
    if (hidden()) return;
    this.timers.forEach(function (rec) {
      if (rec.done || rec.id) return;
      self._arm(rec);
    });
  };

  Scope.prototype.release = function () {
    this.pause();
    var fns = this.disposers.splice(0, this.disposers.length);
    fns.forEach(function (fn) {
      try {
        fn();
      } catch (err) {}
    });
    this.ssses.forEach(function (es) {
      try {
        es.close();
      } catch (err) {}
    });
    this.ssses = [];
    this.charts.forEach(function (chart) {
      try {
        if (chart && typeof chart.destroy === "function") chart.destroy();
        else if (chart && typeof chart.remove === "function") chart.remove();
      } catch (err) {}
    });
    this.charts = [];
    this.holds.forEach(function (item) {
      dropValue(item.value);
      item.value = null;
    });
    this.holds = [];
    this.timers = [];
  };

  function scope(name) {
    var key = String(name || "");
    if (!scopes[key]) scopes[key] = new Scope(key);
    return scopes[key];
  }

  function release(name) {
    var key = String(name || "");
    var sc = scopes[key];
    if (!sc) return;
    delete scopes[key];
    sc.release();
  }

  function cache(name, limit) {
    var key = String(name || "");
    var cap = limit || (key === "bars" ? CAPS.bars : key === "news" ? CAPS.news : 32);
    cap = Math.max(1, cap | 0);
    var prev = caches[key];
    if (!prev || prev.limit !== cap) {
      var next = createLru(cap);
      if (prev) {
        prev.keys().forEach(function (item) {
          next.set(item, prev.peek(item));
        });
      }
      caches[key] = next;
    }
    return caches[key];
  }

  function releaseAll() {
    Object.keys(scopes).forEach(release);
    Object.keys(caches).forEach(function (key) {
      caches[key].clear();
      delete caches[key];
    });
    logoutHooks.forEach(function (fn) {
      try {
        fn();
      } catch (err) {}
    });
  }

  function setHiddenClass(on) {
    var root = global.document && global.document.documentElement;
    if (!root || !root.classList) return;
    if (on) root.classList.add("lifecycle-hidden");
    else root.classList.remove("lifecycle-hidden");
  }

  function applyVisibility() {
    var now = hidden();
    hiddenFlag = now;
    setHiddenClass(now);
    Object.keys(scopes).forEach(function (name) {
      if (now) scopes[name].pause();
      else scopes[name].resume();
    });
    visibilityHooks.forEach(function (fn) {
      try {
        fn(now);
      } catch (err) {}
    });
  }

  function bindVisibility() {
    if (!global.document || !global.document.addEventListener) return;
    global.document.addEventListener("visibilitychange", applyVisibility);
  }

  function bindPageHide() {
    if (!global.addEventListener) return;
    global.addEventListener("pagehide", function () {
      releaseAll();
    });
  }

  function configure(next) {
    next = next || {};
    if (next.bars) CAPS.bars = Math.max(1, next.bars | 0);
    if (next.news) CAPS.news = Math.max(1, next.news | 0);
    if (caches.bars) cache("bars", CAPS.bars);
    if (caches.news) cache("news", CAPS.news);
    return { bars: CAPS.bars, news: CAPS.news };
  }

  function stats() {
    var scopeStats = {};
    Object.keys(scopes).forEach(function (name) {
      var sc = scopes[name];
      scopeStats[name] = {
        timers: sc.timers.length,
        charts: sc.charts.length,
        sse: sc.ssses.length,
        holds: sc.holds.length,
        paused: sc.paused,
      };
    });
    var cacheStats = {};
    Object.keys(caches).forEach(function (name) {
      cacheStats[name] = { size: caches[name].size(), limit: caches[name].limit };
    });
    return {
      hidden: hidden(),
      caps: { bars: CAPS.bars, news: CAPS.news },
      measured: MEASURED,
      scopes: scopeStats,
      caches: cacheStats,
    };
  }

  bindVisibility();
  bindPageHide();

  global.PageLifecycle = {
    measured: MEASURED,
    caps: CAPS,
    createLru: createLru,
    scope: scope,
    release: release,
    releaseAll: releaseAll,
    cache: cache,
    configure: configure,
    hidden: hidden,
    onVisibility: function (fn) {
      if (typeof fn === "function") visibilityHooks.push(fn);
    },
    onLogout: function (fn) {
      if (typeof fn === "function") logoutHooks.push(fn);
    },
    stats: stats,
    openView: scope,
    closeView: release,
  };
})(typeof window !== "undefined" ? window : globalThis);
