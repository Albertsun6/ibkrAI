/* 合天全站非下单纯视图声明式注册总线（window.DeskAIUIRegistry，ADR-0025）。
 * 安全铁律：
 * 1. 严禁引用任何下单/改撤/确认弹窗句柄，严禁调用任意选择器模拟点击或派发合成 DOM 事件。
 * 2. 仅接受封闭白名单纯视图信封，一旦载荷混入交易预览键即整包拒绝。
 * 3. 内置 action_instance_id 幂等去重、页面代际号 viewGen 防串台与交易中导航前置守卫钩子。
 */
(function (root) {
  "use strict";

  var handlers = Object.create(null);
  var seenIds = Object.create(null);
  var seenQueue = [];
  var MAX_SEEN = 256;
  var navGuard = null;
  var viewGen = 0;
  var readyListeners = [];
  var liveDialogHandler = null;
  var aiPanelHandler = null;

  var ALLOWED_UC_KEYS = {
    action_id: 1,
    params: 1,
    navigate_first: 1,
    action_instance_id: 1,
    seq: 1,
  };
  var FORBIDDEN_ENVELOPE_KEYS = [
    "open_order_preview",
    "open_order_ticket",
    "open_order_action_preview",
    "open_order_modal",
    "range_strategy",
  ];
  var SAFE_HASH_RE = /^#[a-z0-9_/?=&.%:-]{1,120}$/i;

  function toast(msg, kind) {
    if (root.DeskCore && typeof root.DeskCore.toast === "function") {
      root.DeskCore.toast(msg, kind || "info");
    }
  }

  function currentFullHash() {
    return "#" + String((root.location && root.location.hash) || "").replace(/^#/, "");
  }

  function currentHashPage() {
    var raw = String((root.location && root.location.hash) || "").replace(/^#/, "");
    return raw.split(/[?&/]/)[0].toLowerCase() || "positions";
  }

  function bumpViewGen() {
    viewGen += 1;
    return viewGen;
  }

  if (root.addEventListener) {
    root.addEventListener("hashchange", function () {
      bumpViewGen();
      notifyReady(currentHashPage());
    });
  }

  function rememberInstanceId(id) {
    if (!id) return false;
    var key = String(id);
    if (seenIds[key]) return true;
    seenIds[key] = 1;
    seenQueue.push(key);
    if (seenQueue.length > MAX_SEEN) {
      var oldest = seenQueue.shift();
      if (oldest) delete seenIds[oldest];
    }
    return false;
  }

  function register(actionId, fn) {
    var id = String(actionId || "").trim();
    if (!id) throw new Error("DeskAIUIRegistry.register: 缺少 actionId");
    if (typeof fn !== "function") throw new Error("DeskAIUIRegistry.register: handler 必须为函数 (" + id + ")");
    if (Object.prototype.hasOwnProperty.call(handlers, id)) {
      throw new Error("DeskAIUIRegistry.register: 禁止重复注册动作 " + id);
    }
    handlers[id] = fn;
    return true;
  }

  function listActionIds() {
    return Object.keys(handlers);
  }

  function setNavigationGuard(fn) {
    navGuard = typeof fn === "function" ? fn : null;
  }

  function setLiveDialogHandler(fn) {
    liveDialogHandler = typeof fn === "function" ? fn : null;
  }

  function setAiPanelHandler(fn) {
    aiPanelHandler = typeof fn === "function" ? fn : null;
  }

  function notifyReady(scope) {
    var sc = String(scope || "").toLowerCase();
    if (!readyListeners.length) return;
    var keep = [];
    for (var i = 0; i < readyListeners.length; i++) {
      var item = readyListeners[i];
      if (!item.scope || item.scope === sc) {
        try {
          item.fn(sc);
        } catch (_e) {}
      } else {
        keep.push(item);
      }
    }
    readyListeners = keep;
  }

  function checkNavGuard(targetHash, meta) {
    if (!navGuard) return { blocked: false };
    try {
      var res = navGuard(targetHash, meta || {});
      if (res && res.blocked) {
        if (res.reason) toast(res.reason, "warn");
        return { blocked: true, reason: String(res.reason || "当前存在活跃交易操作，已阻止切页") };
      }
    } catch (_e) {}
    return { blocked: false };
  }

  function performSafeNavigate(targetHash, meta) {
    var h = String(targetHash || "").trim();
    if (!SAFE_HASH_RE.test(h)) {
      return { ok: false, code: "invalid_hash", error: "非法导航哈希" };
    }
    var guard = checkNavGuard(h, meta);
    if (guard.blocked) {
      return { ok: false, code: "blocked_by_active_trade", error: guard.reason };
    }
    var nextHash = h.slice(1);
    var cur = String((root.location && root.location.hash) || "").replace(/^#/, "");
    if (cur !== nextHash && root.location) {
      root.location.hash = nextHash;
    } else if (root.PanelPages && typeof root.PanelPages.show === "function") {
      root.PanelPages.show(nextHash.split(/[?&/]/)[0]);
    }
    return { ok: true, targetHash: h };
  }

  function waitForTargetReady(targetFullHash, expectedGen, onReady, onAbort) {
    var wantHash = String(targetFullHash || "").toLowerCase();
    var targetPage = wantHash.replace(/^#/, "").split(/[?&/]/)[0];
    var done = false;
    var timer = null;

    function sameTarget() {
      return currentFullHash().toLowerCase() === wantHash;
    }

    function finish(ok, code, errMsg) {
      if (done) return;
      done = true;
      if (timer) clearTimeout(timer);
      if (ok) onReady();
      else onAbort({ ok: false, code: code, error: errMsg || "页面尚未就绪，已取消后续操作" });
    }

    readyListeners.push({
      scope: targetPage,
      fn: function () {
        if (!sameTarget()) {
          finish(false, "aborted_by_user_navigation", "检测到用户已切换至其他页面，已中止原操作");
          return;
        }
        finish(true, "ready", "");
      },
    });
    if (typeof setTimeout === "function") {
      var quickDelay = sameTarget() ? 40 : 2500;
      timer = setTimeout(function () {
        if (sameTarget() && viewGen <= expectedGen + 1) {
          finish(true, "ready", "");
        } else if (!sameTarget()) {
          finish(false, "aborted_by_user_navigation", "检测到用户已切换至其他页面，已中止原操作");
        } else {
          toast("页面尚未就绪，请稍后重试", "warn");
          finish(false, "page_not_ready", "页面尚未就绪，请稍后重试");
        }
      }, quickDelay);
    } else {
      finish(sameTarget(), sameTarget() ? "ready" : "page_not_ready", "");
    }
  }

  function hasForbiddenOrderKey(obj) {
    if (!obj || typeof obj !== "object") return false;
    for (var i = 0; i < FORBIDDEN_ENVELOPE_KEYS.length; i++) {
      if (Object.prototype.hasOwnProperty.call(obj, FORBIDDEN_ENVELOPE_KEYS[i]) && obj[FORBIDDEN_ENVELOPE_KEYS[i]]) {
        return true;
      }
    }
    return false;
  }

  function dispatch(actionId, params, meta) {
    var id = String(actionId || "").trim();
    var fn = handlers[id];
    if (typeof fn !== "function") {
      return { ok: false, code: "unregistered_action", error: "前端未注册界面动作：" + id };
    }
    try {
      var out = fn(params || {}, meta || {});
      return out && typeof out === "object" ? out : { ok: true, action_id: id };
    } catch (err) {
      return { ok: false, code: "handler_error", error: String((err && err.message) || err || "执行失败") };
    }
  }

  function applyPureUiEvent(act, onSettled) {
    var settle = typeof onSettled === "function" ? onSettled : function () {};
    if (!act || typeof act !== "object") return { ok: false, code: "invalid_event" };

    // 严格隔离：若 ui_control 信封混入任何交易预览键，整包拒绝
    if (act.ui_control) {
      if (hasForbiddenOrderKey(act) || hasForbiddenOrderKey(act.ui_control)) {
        return { ok: false, code: "mixed_order_payload_rejected", error: "纯视图通道拒绝混合交易载荷" };
      }
      var uc = act.ui_control;
      if (!uc || typeof uc !== "object") {
        return { ok: false, code: "invalid_ui_control" };
      }
      var keys = Object.keys(uc);
      for (var k = 0; k < keys.length; k++) {
        if (!ALLOWED_UC_KEYS[keys[k]]) {
          return { ok: false, code: "unexpected_ui_control_key", error: "拒绝未授权信封键：" + keys[k] };
        }
      }
      if (uc.action_instance_id && rememberInstanceId(uc.action_instance_id)) {
        return { ok: true, deduplicated: true, action_id: uc.action_id };
      }
      if (uc.navigate_first) {
        var navRes = performSafeNavigate(uc.navigate_first, { source: "ui_control", action_id: uc.action_id });
        if (!navRes.ok) return navRes;
        var expectedGen = viewGen;
        waitForTargetReady(
          uc.navigate_first,
          expectedGen,
          function () {
            var res = dispatch(uc.action_id, uc.params || {}, { navigate_first: uc.navigate_first, seq: uc.seq || 1 });
            settle(res);
          },
          function (abortRes) {
            settle(abortRes);
          }
        );
        return { ok: true, deferred: true, action_id: uc.action_id, navigate_first: uc.navigate_first };
      }
      return dispatch(uc.action_id, uc.params || {}, { seq: uc.seq || 1 });
    }

    // 向后兼容旧纯视图字段（全部走安全导航与注册 API，绝不模拟点击）
    if (act.navigate && typeof act.navigate === "string" && act.navigate.charAt(0) === "#") {
      var legacyNav = performSafeNavigate(act.navigate, { source: "ui_navigate" });
      if (!legacyNav.ok) return legacyNav;
    }
    if (act.focus_box && typeof act.focus_box === "string") {
      dispatch("global.focus_section", { box_id: act.focus_box }, { legacy: true });
    }
    if (act.live_dialog && liveDialogHandler) {
      liveDialogHandler(String(act.live_dialog));
    }
    if (act.ai_panel && aiPanelHandler) {
      aiPanelHandler(String(act.ai_panel));
    }
    if (act.chart_period && typeof act.chart_period === "string") {
      dispatch("chart.set_config", { period: act.chart_period }, { legacy: true });
    }
    if (act.chrome_action === "open_search") {
      dispatch("global.set_layout", { target: "search", mode: "open" }, { legacy: true });
    } else if (act.chrome_action === "refresh_page") {
      dispatch("global.refresh_view", {}, { legacy: true });
    } else if (
      act.chrome_action === "toggle_sidebar" ||
      act.chrome_action === "collapse_sidebar" ||
      act.chrome_action === "expand_sidebar"
    ) {
      var mode = act.chrome_action === "collapse_sidebar" ? "close" : (act.chrome_action === "expand_sidebar" ? "open" : "toggle");
      dispatch("global.set_layout", { target: "sidebar", mode: mode }, { legacy: true });
    }
    return { ok: true };
  }

  var api = {
    register: register,
    dispatch: dispatch,
    applyPureUiEvent: applyPureUiEvent,
    listActionIds: listActionIds,
    setNavigationGuard: setNavigationGuard,
    setLiveDialogHandler: setLiveDialogHandler,
    setAiPanelHandler: setAiPanelHandler,
    notifyReady: notifyReady,
    getViewGen: function () { return viewGen; },
  };
  root.DeskAIUIRegistry = api;

  // 消费早于本脚本初始化的预注册队列
  var preQ = root.__DESK_AI_UI_QUEUE;
  if (Array.isArray(preQ) && preQ.length) {
    root.__DESK_AI_UI_QUEUE = [];
    for (var qi = 0; qi < preQ.length; qi++) {
      var entry = preQ[qi];
      if (entry && entry.id && typeof entry.fn === "function") {
        register(entry.id, entry.fn);
      }
    }
  }
})(typeof window !== "undefined" ? window : globalThis);
