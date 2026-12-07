(function (global) {
  "use strict";

  var _bound = false;
  var _lastFetch = 0;
  var _lastData = null;
  var _activeTab = "tools";

  function $(id) {
    return global.document ? global.document.getElementById(id) : null;
  }

  function setText(id, text) {
    var el = $(id);
    if (el) el.textContent = text == null ? "" : String(text);
  }

  function esc(s) {
    if (global.DeskCore && typeof global.DeskCore.esc === "function") {
      return global.DeskCore.esc(s);
    }
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function _fmtTime(isoText) {
    var s = String(isoText || "").trim();
    if (!s) return "—";
    var m = s.match(/T(\d{2}:\d{2}:\d{2})/);
    if (m) return m[1];
    return s.slice(0, 16);
  }

  function _laneLabel(lane) {
    if (lane === "tier0") return "Tier-0";
    if (lane === "local") return "本地";
    if (lane === "live") return "Live";
    if (lane === "codex") return "Codex";
    if (lane === "cloud") return "云端";
    return lane || "其他";
  }

  function _lanePillClass(lane) {
    if (lane === "tier0" || lane === "local") return "on";
    if (lane === "live") return "warn";
    return "";
  }

  function _syncTabButtons() {
    var box = $("ai-audit-box");
    if (!box) return;
    var btns = box.querySelectorAll("[data-audit-tab]");
    for (var i = 0; i < btns.length; i++) {
      var on = btns[i].getAttribute("data-audit-tab") === _activeTab;
      btns[i].classList.toggle("is-active", on);
      btns[i].setAttribute("aria-pressed", on ? "true" : "false");
    }
  }

  function _renderRows(summary, items) {
    var listEl = $("ai-audit-list");
    if (!listEl) return;
    if (_activeTab === "routes") {
      var routes = (summary.routing && summary.recent_routes) || summary.recent_routes || [];
      if (!routes.length) {
        listEl.innerHTML = '<div class="small" style="color:var(--muted)">暂无 Auto 路由记录</div>';
        return;
      }
      var rRows = routes.slice(0, 10).map(function (r) {
        var lane = r.lane || (r.target === "local" ? "local" : r.target === "tier0" ? "tier0" : "cloud");
        var targetZh = _laneLabel(lane);
        var cls = _lanePillClass(lane);
        var fb = r.fallback ? ' <span class="pill warn">本地回退</span>' : "";
        var pin = r.pinned_cloud ? ' <span class="pill">锁定云端</span>' : "";
        return (
          '<div class="small" style="padding:4px 0;border-top:1px solid var(--line)">' +
            '<span class="mono" style="color:var(--muted)">' + esc(_fmtTime(r.created_at)) + "</span> " +
            '<span class="pill ' + esc(cls) + '">' + esc(targetZh) + "</span>" +
            fb +
            " <strong>" + esc(r.reason_zh || r.reason || "常规路由") + "</strong>" +
            ' <span class="mono" style="color:var(--muted)">' + esc(r.provider || "") + "</span>" +
            pin +
          "</div>"
        );
      });
      listEl.innerHTML = rRows.join("");
      return;
    }

    var tools = summary.recent_tools || items || [];
    if (!tools.length) {
      listEl.innerHTML = '<div class="small" style="color:var(--muted)">暂无工具调用记录</div>';
      return;
    }
    var tRows = tools.slice(0, 12).map(function (t) {
      var lane = t.lane || "";
      var laneBadge = lane ? '<span class="pill ' + esc(_lanePillClass(lane)) + '">' + esc(_laneLabel(lane)) + "</span> " : "";
      var okBadge = t.ok ? '<span class="pill on">成功</span>' : '<span class="pill hot">失败</span>';
      var argsTxt = String(t.args_summary || "").trim();
      if (argsTxt.length > 72) argsTxt = argsTxt.slice(0, 72) + "…";
      return (
        '<div class="small" style="padding:4px 0;border-top:1px solid var(--line)">' +
          '<span class="mono" style="color:var(--muted)">' + esc(_fmtTime(t.created_at)) + "</span> " +
          laneBadge +
          okBadge +
          " <strong>" + esc(t.tool_name || "") + "</strong>" +
          (argsTxt && argsTxt !== "{}" ? ' <span class="mono" style="color:var(--muted)">' + esc(argsTxt) + "</span>" : "") +
        "</div>"
      );
    });
    listEl.innerHTML = tRows.join("");
  }

  function render(data) {
    if (!data || !data.ok) return;
    _lastData = data;
    var box = $("ai-audit-box");
    if (!box) return;
    var summary = data.summary || {};
    var tools = summary.tools || {};
    var routing = summary.routing || {};
    var turns = routing.turns_by_lane || {};

    var totalTools = tools.total_all != null ? tools.total_all : (tools.total || 0);
    var okCnt = tools.ok || 0;
    var failCnt = tools.fail || 0;
    var okRate = tools.ok_rate_pct != null ? tools.ok_rate_pct : 100;
    var autoTotal = routing.auto_total_all != null ? routing.auto_total_all : (routing.auto_total || 0);
    var localCnt = routing.local_count || 0;
    var cloudCnt = routing.cloud_count || 0;
    var tier0Cnt = routing.tier0_count || 0;
    var fbCnt = routing.fallback_count || 0;
    var turnTotal = turns.total || 0;

    var badge = $("ai-audit-badge");
    if (badge) {
      if (failCnt > 0) {
        badge.className = "pill warn";
        badge.textContent = "有失败 (" + failCnt + ")";
      } else if (totalTools > 0 || autoTotal > 0 || turnTotal > 0) {
        badge.className = "pill on";
        badge.textContent = "活跃";
      } else {
        badge.className = "pill";
        badge.textContent = "空闲";
      }
    }

    setText(
      "ai-audit-meta",
      "工具调用：" + totalTools + "（成功 " + okCnt + " / 失败 " + failCnt + " · " + okRate + "%）" +
      " · Auto 路由：" + autoTotal + "（本地 " + localCnt + " / 云端 " + cloudCnt + " / Tier-0 " + tier0Cnt +
      (fbCnt > 0 ? " / 回退 " + fbCnt : "") + "）" +
      " · 对话轮次：" + turnTotal
    );

    var lanesEl = $("ai-audit-lanes");
    if (lanesEl) {
      var pills = [];
      [["tier0", "Tier-0"], ["local", "本地"], ["cloud", "云端"], ["live", "Live"], ["codex", "Codex"]].forEach(function (pair) {
        var cnt = turns[pair[0]] || 0;
        if (cnt > 0) {
          pills.push('<span class="pill ' + esc(_lanePillClass(pair[0])) + '">' + esc(pair[1]) + " " + cnt + "</span>");
        }
      });
      var tops = tools.top_tools || [];
      tops.slice(0, 3).forEach(function (tp) {
        pills.push('<span class="pill">' + esc(tp.tool_name) + " ×" + esc(tp.count) + "</span>");
      });
      lanesEl.innerHTML = pills.join(" ");
    }

    _syncTabButtons();
    _renderRows(summary, data.items || []);
  }

  function _bindControls() {
    if (_bound) return;
    var box = $("ai-audit-box");
    if (!box) return;
    _bound = true;
    box.addEventListener("click", function (ev) {
      var target = ev.target;
      if (!target || !target.closest) return;
      var tabBtn = target.closest("[data-audit-tab]");
      if (tabBtn) {
        _activeTab = tabBtn.getAttribute("data-audit-tab") || "tools";
        _syncTabButtons();
        if (_lastData) _renderRows(_lastData.summary || {}, _lastData.items || []);
        return;
      }
      if (target.id === "ai-audit-refresh-btn" || target.closest("#ai-audit-refresh-btn")) {
        refresh(true);
      }
    });
  }

  function refresh(force) {
    _bindControls();
    var box = $("ai-audit-box");
    if (!box || typeof global.fetch !== "function") return;
    var now = Date.now();
    if (!force && _lastData && now - _lastFetch < 15000) return;
    _lastFetch = now;
    global.fetch("/api/ai/audit?limit=50", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) { if (data && data.ok) render(data); })
      .catch(function () {});
  }

  function onPage(pageId) {
    if (pageId === "status") {
      refresh(true);
    }
  }

  global.StatusAudit = {
    refresh: refresh,
    render: render,
    onPage: onPage,
  };

  if (global.document && global.document.addEventListener) {
    global.document.addEventListener("DOMContentLoaded", function () {
      _bindControls();
      var page = $("page-status");
      if (page && (page.classList.contains("is-active") || page.classList.contains("active"))) {
        refresh(true);
      }
    });
  }
})(typeof window !== "undefined" ? window : this);
