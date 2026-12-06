/* 右上角消息。铃铛和列表面板是消息中心；新消息另起固定在视口右上角的一条条提示。
   成交、报错、严重项只能手动关。普通提醒约 5 秒后自行收起。
   关掉提示不标已读。不发声音，不申请系统通知。 */
(function (global) {
  "use strict";

  var TOAST_MAX = 3;
  var TOAST_GAP = 8;
  var TOAST_TOP = 12;
  var TOAST_EDGE_PAD = 8;
  var TOAST_AUTO_MS = 5000;

  var seeded = false;
  var known = {};
  var openIds = {};
  var queue = [];
  var timers = {};
  var lastById = {};
  var panelOpen = false;

  function $(id) {
    return global.document.getElementById(id);
  }

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function root() {
    return $("fill-notices");
  }

  function isSticky(n) {
    if (!n) return true;
    var kind = String(n.kind || "fill");
    if (n.severe || n.pinned) return true;
    if (kind === "fill" || kind === "error" || kind === "severe" || kind === "alarm") return true;
    if (kind === "hint" || kind === "info" || kind === "reminder" || n.hint) return false;
    return true;
  }

  function visibleSlice(ids, measure) {
    var cap = [];
    var i;
    for (i = 0; i < ids.length && cap.length < TOAST_MAX; i++) cap.push(ids[i]);
    if (!measure || !measure.heights) return cap;
    var edge = measure.edge;
    var top = measure.top == null ? TOAST_TOP : measure.top;
    var gap = measure.gap == null ? TOAST_GAP : measure.gap;
    var chosen = [];
    var y = top;
    var j;
    for (j = 0; j < cap.length; j++) {
      var h = measure.heights[cap[j]];
      if (h == null) break;
      var bottom = y + h;
      if (chosen.length > 0 && bottom > edge) break;
      chosen.push(cap[j]);
      y = bottom + gap;
    }
    if (!chosen.length && cap.length) chosen.push(cap[0]);
    return chosen;
  }

  function line(n) {
    if (n && n.kind && n.kind !== "fill") {
      return "<p>" + esc(n.text || n.message || "") + "</p>";
    }
    var meta = esc(n.time_hkt || "") + " 香港";
    if (n.source_zh) meta += " · " + esc(n.source_zh);
    var fee = "";
    if (n.commission != null && n.commission !== "") {
      fee = '<p class="fill-notices-meta">佣金 ' + esc(n.commission_text || n.commission);
      if (n.currency) fee += " " + esc(n.currency);
      fee += "</p>";
    }
    return (
      "<p>" +
      esc(n.symbol) +
      " " +
      esc(n.side_zh || n.side) +
      " " +
      esc(n.qty_text || n.qty) +
      " @ " +
      esc(n.price_text || n.price) +
      "</p><p class=\"fill-notices-meta\">" +
      meta +
      "</p>" +
      fee
    );
  }

  function renderList(notices) {
    var list = $("fill-notices-list");
    if (!list) return;
    if (!notices.length) {
      list.innerHTML = '<li class="fill-notices-empty">还没有消息</li>';
      return;
    }
    list.innerHTML = notices
      .map(function (n) {
        var cls = n.pinned ? "is-pinned" : n.hint ? "is-hint" : "";
        return (
          '<li data-notice-id="' +
          esc(n.id) +
          '" data-read="' +
          (n.read ? "1" : "0") +
          (cls ? '" class="' + cls : "") +
          '">' +
          line(n) +
          '<p class="fill-notices-item-actions"><button type="button" class="btn" data-notice-read="' +
          esc(n.id) +
          '">已读</button><button type="button" class="btn" data-notice-dismiss="' +
          esc(n.id) +
          '">关闭</button></p></li>'
        );
      })
      .join("");
  }

  function renderBadge(unread) {
    var badge = $("fill-notices-badge");
    if (!badge) return;
    var n = Number(unread) || 0;
    if (n <= 0) {
      badge.hidden = true;
      badge.textContent = "0";
      return;
    }
    badge.hidden = false;
    badge.textContent = n > 99 ? "99+" : String(n);
  }

  function toastClass(n) {
    var cls = "fill-notices-bubble";
    if (!n) return cls;
    var kind = String(n.kind || "");
    if (n.pinned || n.severe || kind === "severe" || kind === "error") cls += " is-pinned";
    if (n.hint || kind === "hint" || kind === "info" || kind === "reminder") cls += " is-hint";
    return cls;
  }

  function paint(pop, ids, byId) {
    if (!ids.length) {
      pop.hidden = true;
      pop.innerHTML = "";
      return;
    }
    pop.hidden = false;
    pop.innerHTML = ids
      .map(function (id) {
        var n = byId[id];
        if (!n) return "";
        var sticky = isSticky(n);
        return (
          '<div class="' +
          toastClass(n) +
          '" data-bubble-id="' +
          esc(id) +
          '" data-sticky="' +
          (sticky ? "1" : "0") +
          '"><div class="fill-notices-toast-body" data-toast-body="1">' +
          line(n) +
          '</div><button type="button" class="btn" data-notice-close="' +
          esc(id) +
          '">关闭</button></div>'
        );
      })
      .join("");
  }

  function ensurePop() {
    var pop = $("fill-notices-pop");
    if (!pop) return null;
    var body = global.document && global.document.body;
    if (body && pop.parentNode !== body && body.appendChild) body.appendChild(pop);
    return pop;
  }

  function viewportEdge() {
    var h = global.innerHeight;
    if (typeof h !== "number" || !(h > 0)) return null;
    return h - TOAST_EDGE_PAD;
  }

  function measureBubbles(pop) {
    if (!pop || !pop.querySelectorAll) return null;
    var nodes = pop.querySelectorAll(".fill-notices-bubble");
    if (!nodes || !nodes.length) return {};
    var map = {};
    var i;
    for (i = 0; i < nodes.length; i++) {
      var node = nodes[i];
      if (!node.getBoundingClientRect) return null;
      var rect = node.getBoundingClientRect();
      if (!rect || typeof rect.top !== "number" || typeof rect.bottom !== "number") return null;
      map[node.getAttribute("data-bubble-id")] = rect.bottom - rect.top;
    }
    return map;
  }

  function covers(ids, heights) {
    var i;
    for (i = 0; i < ids.length; i++) {
      if (heights[ids[i]] == null) return false;
    }
    return true;
  }

  function layoutToasts(pop, ids, byId) {
    var cap = visibleSlice(ids, null);
    paint(pop, cap, byId);
    var edge = viewportEdge();
    var measured = measureBubbles(pop);
    if (edge == null || !measured || !covers(cap, measured)) return cap;
    var next = visibleSlice(ids, { edge: edge, heights: measured, top: TOAST_TOP, gap: TOAST_GAP });
    if (next.join("|") !== cap.join("|")) paint(pop, next, byId);
    return next;
  }

  function syncTimers(visible, byId) {
    var show = {};
    visible.forEach(function (id) {
      show[id] = 1;
    });
    Object.keys(timers).forEach(function (id) {
      if (!show[id] || !byId[id] || isSticky(byId[id])) {
        global.clearTimeout(timers[id]);
        delete timers[id];
      }
    });
    visible.forEach(function (id) {
      var n = byId[id];
      if (!n || timers[id] || isSticky(n)) return;
      timers[id] = global.setTimeout(function () {
        delete timers[id];
        dismissToast(id);
      }, TOAST_AUTO_MS);
    });
  }

  function renderBubbles(byId) {
    lastById = byId || {};
    var pop = ensurePop();
    if (!pop) return;
    queue = queue.filter(function (id) {
      return openIds[id] && lastById[id];
    });
    var visible = layoutToasts(pop, queue.slice(), lastById);
    syncTimers(visible, lastById);
  }

  function dismissToast(id) {
    id = id == null ? "" : String(id);
    if (!id) return;
    delete openIds[id];
    var at = queue.indexOf(id);
    if (at >= 0) queue.splice(at, 1);
    if (timers[id]) {
      global.clearTimeout(timers[id]);
      delete timers[id];
    }
    renderBubbles(lastById);
  }

  function setPanel(open) {
    panelOpen = open;
    var panel = $("fill-notices-panel");
    var bell = $("fill-notices-bell");
    if (panel) panel.hidden = !open;
    if (bell) bell.setAttribute("aria-expanded", open ? "true" : "false");
    if (typeof window !== "undefined" && window.DeskCore) {
      if (open && window.DeskCore.pushEsc) {
        window.DeskCore.pushEsc("fill-notices", function () { setPanel(false); });
      } else if (!open && window.DeskCore.popEsc) {
        window.DeskCore.popEsc("fill-notices");
      }
    }
  }

  function rawNotices(snap) {
    return ((snap && (snap.messages || snap.fill_notices)) || []).slice();
  }

  function noticeList(snap) {
    return rawNotices(snap).sort(function (a, b) {
      return (b && b.pinned ? 1 : 0) - (a && a.pinned ? 1 : 0);
    });
  }

  function renderPin(notices) {
    var bell = $("fill-notices-bell");
    if (!bell) return;
    var pinned = (notices || []).some(function (n) {
      return n && n.pinned;
    });
    bell.classList.toggle("has-severe", pinned);
  }

  function onSnapshot(snap) {
    if (!root() || !snap) return;
    var incoming = rawNotices(snap);
    var notices = noticeList(snap);
    var byId = {};
    incoming.forEach(function (n) {
      if (n && n.id != null) byId[String(n.id)] = n;
    });
    renderList(notices);
    renderPin(notices);
    var unread = snap.message_unread;
    if (unread == null) unread = snap.fill_notice_unread;
    renderBadge(unread);
    if (!seeded) {
      incoming.forEach(function (n) {
        if (n && n.id != null) known[String(n.id)] = 1;
      });
      seeded = true;
    } else {
      // 列表是新的在前。从旧到新入队，新的才排在下面。
      var i;
      for (i = incoming.length - 1; i >= 0; i--) {
        var n = incoming[i];
        if (!n || n.id == null) continue;
        var id = String(n.id);
        if (!known[id] && !n.read) {
          if (!openIds[id]) {
            openIds[id] = 1;
            queue.push(id);
          }
        }
        known[id] = 1;
      }
    }
    var alive = {};
    incoming.forEach(function (n) {
      if (n && n.id != null) alive[String(n.id)] = 1;
    });
    queue = queue.filter(function (id) {
      return alive[id] && openIds[id];
    });
    Object.keys(openIds).forEach(function (id) {
      if (!alive[id]) delete openIds[id];
    });
    renderBubbles(byId);
  }

  function post(path, id) {
    var fetchFn = global.fetch;
    if (!fetchFn) return;
    fetchFn(path, {
      method: "POST",
      credentials: "same-origin",
      headers: { Accept: "application/json", "Content-Type": "application/json" },
      body: JSON.stringify(id ? { id: id } : {}),
    })
      .then(function (res) {
        if (res.status === 401 || res.status === 403) {
          return null;
        }
        if (!res.ok) return null;
        return res.json();
      })
      .then(function (data) {
        if (!data) return;
        onSnapshot({ messages: data.notices || [], message_unread: data.unread || 0 });
      })
      .catch(function () {});
  }

  function bind() {
    var box = root();
    if (!box || box.getAttribute("data-bound") === "1") return;
    box.setAttribute("data-bound", "1");
    ensurePop();
    var bell = $("fill-notices-bell");
    if (bell) {
      bell.addEventListener("click", function () {
        setPanel(!panelOpen);
      });
    }
    global.document.addEventListener("click", function (event) {
      var target = event.target;
      if (!target || !target.closest) return;
      if (target.closest("[data-notices-read]")) {
        post("/api/fill-notices/read");
        return;
      }
      var oneRead = target.closest("[data-notice-read]");
      if (oneRead) {
        post("/api/fill-notices/read", oneRead.getAttribute("data-notice-read"));
        return;
      }
      var dismiss = target.closest("[data-notice-dismiss]");
      if (dismiss) {
        var gone = dismiss.getAttribute("data-notice-dismiss");
        delete openIds[gone];
        var at = queue.indexOf(gone);
        if (at >= 0) queue.splice(at, 1);
        post("/api/fill-notices/clear", gone);
        return;
      }
      if (target.closest("[data-notices-clear]")) {
        openIds = {};
        queue = [];
        Object.keys(timers).forEach(function (id) {
          global.clearTimeout(timers[id]);
          delete timers[id];
        });
        post("/api/fill-notices/clear");
        return;
      }
      var close = target.closest("[data-notice-close]");
      if (close) {
        dismissToast(close.getAttribute("data-notice-close"));
        return;
      }
      if (target.closest("[data-toast-body]")) {
        setPanel(true);
        return;
      }
      if (
        panelOpen &&
        !target.closest("#fill-notices") &&
        !target.closest("#fill-notices-pop")
      ) {
        setPanel(false);
      }
    });
    global.document.addEventListener("keydown", function (event) {
      var target = event.target;
      if (!target || !target.closest) return;
      if (event.key !== "Enter" && event.key !== " ") return;
      if (target.closest("[data-notice-close]")) return;
      if (!target.closest("[data-toast-body]")) return;
      if (event.preventDefault) event.preventDefault();
      setPanel(true);
    });
  }

  function poll() {
    if (!root()) return;
    var fetchFn = global.fetch;
    if (!fetchFn) return;
    fetchFn("/api/fill-notices", { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (res) {
        if (!res.ok) return null;
        return res.json();
      })
      .then(function (data) {
        if (!data) return;
        onSnapshot({ messages: data.notices || [], message_unread: data.unread || 0 });
      })
      .catch(function () {});
  }

  function install() {
    bind();
    if (global.addEventListener) {
      global.addEventListener("resize", function () {
        renderBubbles(lastById);
      });
    }
    if (global.PanelRender && global.PanelRender.apply && !global.PanelRender.apply._fillNotices) {
      var orig = global.PanelRender.apply;
      function wrapped(snap) {
        orig(snap);
        onSnapshot(snap);
      }
      wrapped._fillNotices = true;
      global.PanelRender.apply = wrapped;
      return;
    }
    poll();
    if (global.PageLifecycle) global.PageLifecycle.scope("notices").interval(poll, 5000);
    else global.setInterval(poll, 5000);
  }

  if (global.document && global.document.readyState === "loading") {
    global.document.addEventListener("DOMContentLoaded", install);
  } else if (global.document) {
    install();
  }

  global.FillNotices = {
    onSnapshot: onSnapshot,
    isSticky: isSticky,
    visibleSlice: visibleSlice,
    TOAST_MAX: TOAST_MAX,
    TOAST_AUTO_MS: TOAST_AUTO_MS,
  };
})(typeof window !== "undefined" ? window : globalThis);
