/* 全站图表统一配置中心（window.DeskChartConfig）。
 * 个股详情主图（#big-chart）与关注/选股多图宫格（#grid .gch）共用同一份周期目录、
 * 指标/图型/时段/坐标偏好与持久化存储，变更按「仅重绘」与「重拉数据」分层广播。
 */
(function () {
  "use strict";

  var PREFS_KEY = "desk.chartPrefs";
  var LEGACY_GRID_PERIOD_KEY = "desk.gPeriod";
  var PREFS_VER = 4;
  var DEFAULT_PERIOD = "1min";
  var DAILY_VIEWS = { day: 1, week: 1, month: 1, quarter: 1, year: 1 };
  var MIN_VIEWS = { "1min": 1, "2min": 1, "3min": 1, "5min": 1, "10min": 1, "15min": 1, "30min": 1, "60min": 1 };
  var ALL_PERIODS = [
    ["intraday", "分时"], ["d5", "5 日"], ["day", "日 K"], ["week", "周 K"], ["month", "月 K"],
    ["quarter", "季 K"], ["year", "年 K"], ["1min", "1 分"], ["2min", "2 分"], ["3min", "3 分"],
    ["5min", "5 分"], ["10min", "10 分"], ["15min", "15 分"], ["30min", "30 分"], ["60min", "1 小时"]
  ];
  var CORE_PERIODS = [
    ["intraday", "分时"], ["d5", "5 日"], ["day", "日 K"], ["week", "周 K"], ["month", "月 K"],
    ["1min", "1 分"], ["5min", "5 分"], ["15min", "15 分"], ["60min", "1 小时"]
  ];
  var EXTRA_PERIODS = [
    ["quarter", "季 K"], ["year", "年 K"], ["2min", "2 分"], ["3min", "3 分"], ["10min", "10 分"], ["30min", "30 分"]
  ];
  var OVERLAY_ITEMS = [["ma", "MA"], ["ema", "EMA"], ["boll", "BOLL"], ["none", "无"]];
  var SUB_ITEMS = [["vol", "VOL"], ["macd", "MACD"], ["kdj", "KDJ"], ["rsi", "RSI"], ["none", "无"]];
  var STYLE_ITEMS = [["auto", "默认图型"], ["candle", "实心蜡烛"], ["hollow", "空心蜡烛"], ["ohlc", "美国线"], ["line", "折线"], ["area", "面积图"]];
  var RANGE_ITEMS = [["5d", "5日"], ["1m", "1月"], ["3m", "3月"], ["6m", "6月"], ["ytd", "YTD"], ["1y", "1年"], ["2y", "2年"], ["5y", "5年"], ["all", "全部"], ["custom", "自定义 ▾"]];
  var FETCH_KEYS = { period: 1, rthOnly: 1 };
  var REDRAW_KEYS = { overlay: 1, sub: 1, chartStyle: 1, logScale: 1, showHoldings: 1, showBands: 1 };

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function isValidPeriod(p) {
    return ALL_PERIODS.some(function (pair) { return pair[0] === p; });
  }

  function readLegacyPeriod() {
    try {
      if (typeof localStorage === "undefined") return "";
      var raw = JSON.parse(localStorage.getItem(LEGACY_GRID_PERIOD_KEY) || "null");
      return isValidPeriod(raw) ? raw : "";
    } catch (err) {
      return "";
    }
  }

  function persistState(st) {
    try {
      if (typeof localStorage !== "undefined") {
        localStorage.setItem(PREFS_KEY, JSON.stringify(st));
        localStorage.setItem(LEGACY_GRID_PERIOD_KEY, JSON.stringify(st.period));
      }
    } catch (err) {}
    try {
      if (typeof sessionStorage !== "undefined") {
        var cur = {};
        try { cur = JSON.parse(sessionStorage.getItem("ibkr-chart-pref") || "{}"); } catch (e) {}
        cur.overlay = st.overlay;
        cur.sub = st.sub;
        sessionStorage.setItem("ibkr-chart-pref", JSON.stringify(cur));
      }
    } catch (err) {}
  }

  function load() {
    var def = { ver: PREFS_VER, period: DEFAULT_PERIOD, overlay: "ma", sub: "vol", chartStyle: "auto", logScale: false, rthOnly: false, showHoldings: true, showBands: false };
    var hadPeriod = false;
    var rawVer = PREFS_VER;
    var hadRaw = false;
    var needsPersist = false;
    try {
      if (typeof localStorage !== "undefined") {
        var raw = JSON.parse(localStorage.getItem(PREFS_KEY) || "null");
        if (raw && typeof raw === "object") {
          hadRaw = true;
          rawVer = Number(raw.ver || 0);
          if (isValidPeriod(raw.period)) { def.period = raw.period; hadPeriod = true; }
          if (["ma", "ema", "boll", "none"].indexOf(raw.overlay) >= 0) def.overlay = raw.overlay;
          if (["vol", "macd", "kdj", "rsi", "none"].indexOf(raw.sub) >= 0) def.sub = raw.sub;
          if (["auto", "candle", "hollow", "ohlc", "line", "area"].indexOf(raw.chartStyle) >= 0) def.chartStyle = raw.chartStyle;
          if (typeof raw.showHoldings === "boolean") def.showHoldings = raw.showHoldings;
          if (rawVer >= 2) {
            def.logScale = !!raw.logScale;
            def.rthOnly = !!raw.rthOnly;
            def.showBands = !!raw.showBands;
          }
          if (rawVer < PREFS_VER) needsPersist = true;
        }
      }
    } catch (err) {}
    if (!hadPeriod) {
      var legacy = readLegacyPeriod();
      if (legacy) {
        def.period = legacy;
        if (!hadRaw || rawVer < PREFS_VER) needsPersist = true;
      } else {
        needsPersist = true;
      }
    }
    if ((!hadRaw || rawVer < PREFS_VER) && def.period === "intraday") {
      def.period = DEFAULT_PERIOD;
      needsPersist = true;
    }
    def.ver = PREFS_VER;
    if (needsPersist) persistState(def);
    return def;
  }

  var state = load();
  var listeners = [];

  function save() {
    persistState(state);
  }

  function sanitizePatch(patch) {
    var out = {};
    if (!patch || typeof patch !== "object") return out;
    if (patch.period != null && isValidPeriod(patch.period)) out.period = patch.period;
    if (["ma", "ema", "boll", "none"].indexOf(patch.overlay) >= 0) out.overlay = patch.overlay;
    if (["vol", "macd", "kdj", "rsi", "none"].indexOf(patch.sub) >= 0) out.sub = patch.sub;
    if (["auto", "candle", "hollow", "ohlc", "line", "area"].indexOf(patch.chartStyle) >= 0) out.chartStyle = patch.chartStyle;
    if (typeof patch.logScale === "boolean") out.logScale = patch.logScale;
    if (typeof patch.rthOnly === "boolean") out.rthOnly = patch.rthOnly;
    if (typeof patch.showHoldings === "boolean") out.showHoldings = patch.showHoldings;
    if (typeof patch.showBands === "boolean") out.showBands = patch.showBands;
    return out;
  }

  function update(patch) {
    var clean = sanitizePatch(patch);
    var changed = {};
    var needsFetch = false;
    var needsRedraw = false;
    var any = false;
    Object.keys(clean).forEach(function (k) {
      if (state[k] !== clean[k]) {
        state[k] = clean[k];
        changed[k] = true;
        any = true;
        if (FETCH_KEYS[k]) needsFetch = true;
        if (REDRAW_KEYS[k]) needsRedraw = true;
      }
    });
    if (!any) return { changed: changed, needsFetch: false, needsRedraw: false, prefs: Object.assign({}, state) };
    state.ver = PREFS_VER;
    save();
    var ev = { changed: changed, needsFetch: needsFetch, needsRedraw: needsRedraw, prefs: Object.assign({}, state) };
    listeners.slice().forEach(function (fn) { try { fn(ev); } catch (e) {} });
    return ev;
  }

  function resolvedStyle(view) {
    if (state.chartStyle && state.chartStyle !== "auto") return state.chartStyle;
    return (view === "intraday" || view === "d5") ? "area" : "candle";
  }

  function renderPeriodsBarHtml(activePeriod, btnAttr, includeReset) {
    var attr = btnAttr || "data-p";
    var cur = isValidPeriod(activePeriod) ? activePeriod : state.period;
    var coreHtml = CORE_PERIODS.map(function (pair) {
      return '<button type="button" class="pd' + (pair[0] === cur ? " on" : "") + '" ' + attr + '="' + pair[0] + '">' + pair[1] + "</button>";
    }).join("");
    var extraMatch = EXTRA_PERIODS.filter(function (p) { return p[0] === cur; })[0];
    var moreBtn = '<button type="button" class="pd' + (extraMatch ? " on" : "") + '" data-more-min="1">' + esc(extraMatch ? (extraMatch[1] + " ▾") : "更多 ▾") + "</button>";
    var resetBtn = includeReset ? '<button type="button" class="pd pz" data-zoom="reset" title="重置缩放 (双击图表)" hidden>重置</button>' : "";
    return coreHtml + moreBtn + resetBtn;
  }

  function renderCtoolsHtml(allowDraw) {
    return '<button type="button" class="ct-btn" data-ct="rth" title="盘前盘后夜盘 / 仅盘中">全时段</button>' +
      '<button type="button" class="ct-btn" data-ct="ind-menu" title="主副图指标、图型、持仓线与波动带">指标 ▾</button>' +
      (allowDraw ? '<button type="button" class="ct-btn ct-act" data-ct="draw-menu" title="测距、水平线、趋势线、预警线与清线">画线 ▾</button>' : "");
  }

  function renderIndMenuHtml(isLine, view) {
    var curView = view || state.period;
    var bandsOk = curView === "intraday";
    return '<div class="c-pop-sec"><div class="c-pop-lbl">主图指标</div><div class="c-pop-row">' +
      OVERLAY_ITEMS.map(function (p) { return '<button type="button" class="ct-btn' + (state.overlay === p[0] ? " on" : "") + '" data-ov="' + p[0] + '">' + p[1] + "</button>"; }).join("") +
      '</div></div><div class="c-pop-sec"><div class="c-pop-lbl">副图指标</div><div class="c-pop-row">' +
      SUB_ITEMS.map(function (p) { return '<button type="button" class="ct-btn' + (state.sub === p[0] ? " on" : "") + '" data-sub="' + p[0] + '">' + p[1] + "</button>"; }).join("") +
      '</div></div><div class="c-pop-sec"><div class="c-pop-lbl">图型</div><div class="c-pop-row">' +
      STYLE_ITEMS.map(function (p) { return '<button type="button" class="ct-btn' + (state.chartStyle === p[0] ? " on" : "") + '" data-style="' + p[0] + '">' + p[1] + "</button>"; }).join("") +
      '</div></div><div class="c-pop-sec"><div class="c-pop-row">' +
      '<button type="button" class="ct-btn' + (state.showHoldings ? " on" : "") + '" data-ct="holdings">持仓/挂单线</button>' +
      '<button type="button" class="ct-btn' + (bandsOk && state.showBands ? " on" : "") + '" data-ct="bands"' + (bandsOk ? "" : ' disabled title="仅分时周期可用"') + '>±1σ波动带</button>' +
      (isLine ? "" : '<button type="button" class="ct-btn' + (state.logScale ? " on" : "") + '" data-ct="log">对数坐标</button>') +
      "</div></div>";
  }

  function renderDrawMenuHtml(toolMode) {
    return '<button type="button" class="c-pop-item' + (toolMode === "measure" ? " on" : "") + '" data-ct="measure">区间测距 (Shift+拖)</button>' +
      '<button type="button" class="c-pop-item' + (toolMode === "hline" ? " on" : "") + '" data-ct="hline">水平参考线</button>' +
      '<button type="button" class="c-pop-item' + (toolMode === "trend" ? " on" : "") + '" data-ct="trend">两点趋势线</button>' +
      '<button type="button" class="c-pop-item" data-ct="alert">价格预警线</button>' +
      '<button type="button" class="c-pop-item c-pop-danger" data-ct="clear-draw">清除当前画线</button>';
  }

  function renderRangebarHtml() {
    return '<span class="cr-lbl">区间</span>' + RANGE_ITEMS.map(function (p) {
      return '<button type="button" class="cr-btn" data-range="' + p[0] + '">' + p[1] + "</button>";
    }).join("") + '<span class="cr-meta num" id="cr-meta">--</span>';
  }

  function syncCtoolsBar(ctools, view, isMain, toolMode) {
    if (!ctools) return;
    var isDaily = !!DAILY_VIEWS[view], isLine = view === "intraday" || view === "d5";
    var rthBtn = ctools.querySelector('[data-ct="rth"]');
    if (rthBtn) {
      rthBtn.disabled = isDaily;
      rthBtn.classList.toggle("on", !isDaily && !state.rthOnly);
      rthBtn.textContent = isDaily ? "常规日线" : (state.rthOnly ? "仅盘中" : "全时段");
    }
    var indBtn = ctools.querySelector('[data-ct="ind-menu"]');
    if (indBtn) {
      var tags = [];
      if (!isLine && state.overlay !== "none") tags.push(state.overlay.toUpperCase());
      if (state.sub !== "none") tags.push(state.sub.toUpperCase());
      indBtn.textContent = (tags.length ? ("指标 " + tags.join("·")) : "指标") + " ▾";
      indBtn.classList.toggle("on", tags.length > 0 || (view === "intraday" && !!state.showBands));
    }
    if (isMain) {
      var drawBtn = ctools.querySelector('[data-ct="draw-menu"]');
      if (drawBtn) {
        var dm = { measure: "测距", hline: "水平线", trend: "趋势线" }[toolMode] || "";
        drawBtn.textContent = (dm ? (dm + " ●") : "画线") + " ▾";
        drawBtn.classList.toggle("on", !!dm);
      }
    }
  }

  function positionPopover(pop, anchor, preferUp) {
    if (!pop || !anchor || !anchor.getBoundingClientRect) return;
    var r = anchor.getBoundingClientRect();
    var vw = typeof window !== "undefined" ? (window.innerWidth || 1280) : 1280;
    var vh = typeof window !== "undefined" ? (window.innerHeight || 800) : 800;
    var pw = pop.offsetWidth || 160;
    var ph = pop.offsetHeight || 140;
    var left = Math.max(8, Math.min(vw - pw - 8, r.left));
    var canUp = r.top - ph - 4 >= 8;
    var canDown = r.bottom + 4 + ph <= vh - 8;
    var top = (preferUp && canUp) || (!canDown && canUp) ? (r.top - ph - 4) : (r.bottom + 4);
    pop.style.left = Math.round(left) + "px";
    pop.style.top = Math.round(top) + "px";
  }

  function createMenuPopover(anchor, tag, items, current, onPick, preferUp, closePopups) {
    var pop = document.createElement("div");
    pop.className = "c-pop";
    pop._tag = tag;
    pop.innerHTML = items.map(function (pair) {
      return '<button type="button" class="c-pop-item' + (pair[0] === current ? " on" : "") + '" data-pop-val="' + esc(pair[0]) + '">' + esc(pair[1]) + "</button>";
    }).join("");
    pop.addEventListener("click", function (ev) {
      var btn = ev.target && ev.target.closest ? ev.target.closest("[data-pop-val]") : null;
      if (!btn) return;
      var val = btn.getAttribute("data-pop-val");
      closePopups();
      onPick(val);
    });
    document.body.appendChild(pop);
    positionPopover(pop, anchor, !!preferUp);
    return pop;
  }

  function createCustomDatePopover(anchor, el, closePopups, onReset, onApply) {
    var full = (el && el._fullBars) || [];
    var win = (el && el._win) || { start: 0, end: full.length };
    var defStart = full[win.start] ? String(full[win.start].date || "") : "";
    var defEnd = full[Math.max(0, win.end - 1)] ? String(full[Math.max(0, win.end - 1)].date || "") : "";
    var pop = document.createElement("div");
    pop.className = "c-pop c-pop-dates";
    pop._tag = "custom-dates";
    pop.innerHTML =
      '<div class="c-date-row"><span>开始</span><input type="date" id="c-date-s" value="' + esc(defStart) + '"></div>' +
      '<div class="c-date-row"><span>结束</span><input type="date" id="c-date-e" value="' + esc(defEnd) + '"></div>' +
      '<div class="c-date-acts"><button type="button" class="ct-btn" data-cd="clear">重置</button><button type="button" class="ct-btn on" data-cd="apply">应用</button></div>';
    pop.addEventListener("click", function (ev) {
      var btn = ev.target && ev.target.closest ? ev.target.closest("[data-cd]") : null;
      if (!btn) return;
      var act = btn.getAttribute("data-cd");
      if (act === "clear") { closePopups(); onReset(); return; }
      var sIn = pop.querySelector("#c-date-s"), eIn = pop.querySelector("#c-date-e");
      var sVal = sIn ? String(sIn.value || "").trim() : "";
      var eVal = eIn ? String(eIn.value || "").trim() : "";
      if (!sVal && !eVal) return;
      if (sVal && eVal && sVal > eVal) { var tmp = sVal; sVal = eVal; eVal = tmp; }
      closePopups();
      onApply(sVal, eVal);
    });
    document.body.appendChild(pop);
    positionPopover(pop, anchor, true);
    return pop;
  }

  function decoratePeriodsBar(periodsEl, activePeriod) {
    if (!periodsEl) return;
    var extraMatch = EXTRA_PERIODS.filter(function (p) { return p[0] === activePeriod; })[0];
    var moreBtn = '<button type="button" class="pd' + (extraMatch ? " on" : "") + '" data-more-min="1">' + esc(extraMatch ? (extraMatch[1] + " ▾") : "更多 ▾") + "</button>";
    var resetBtn = '<button type="button" class="pd pz" data-zoom="reset" title="重置缩放 (双击图表)" hidden>重置</button>';
    var html = periodsEl.innerHTML;
    var zoomIdx = html.indexOf('<span class="pbar-zoom">');
    periodsEl.innerHTML = (zoomIdx >= 0 ? html.slice(0, zoomIdx) : html) + moreBtn + resetBtn;
  }

  window.DeskChartConfig = {
    PREFS_KEY: PREFS_KEY,
    DAILY_VIEWS: DAILY_VIEWS,
    MIN_VIEWS: MIN_VIEWS,
    ALL_PERIODS: ALL_PERIODS,
    CORE_PERIODS: CORE_PERIODS,
    EXTRA_PERIODS: EXTRA_PERIODS,
    OVERLAY_ITEMS: OVERLAY_ITEMS,
    SUB_ITEMS: SUB_ITEMS,
    STYLE_ITEMS: STYLE_ITEMS,
    RANGE_ITEMS: RANGE_ITEMS,
    isValidPeriod: isValidPeriod,
    get: function () { return Object.assign({}, state); },
    getRef: function () { return state; },
    getPeriod: function () { return state.period; },
    setPeriod: function (p) { return update({ period: p }); },
    update: update,
    save: save,
    resolvedStyle: resolvedStyle,
    renderPeriodsBarHtml: renderPeriodsBarHtml,
    renderCtoolsHtml: renderCtoolsHtml,
    renderIndMenuHtml: renderIndMenuHtml,
    renderDrawMenuHtml: renderDrawMenuHtml,
    renderRangebarHtml: renderRangebarHtml,
    syncCtoolsBar: syncCtoolsBar,
    positionPopover: positionPopover,
    createMenuPopover: createMenuPopover,
    createCustomDatePopover: createCustomDatePopover,
    decoratePeriodsBar: decoratePeriodsBar,
    subscribe: function (fn) {
      if (typeof fn !== "function") return function () {};
      listeners.push(fn);
      return function () { listeners = listeners.filter(function (item) { return item !== fn; }); };
    }
  };
})();
