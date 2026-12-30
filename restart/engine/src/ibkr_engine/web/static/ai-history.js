/* 合天 AI 副驾引擎状态绿点与 SQLite 历史会话菜单控制器（window.DeskAIHistory）。 */
(function (root) {
  "use strict";

  var lastGeminiReady = null;

  function $(id) {
    return typeof document !== "undefined" ? document.getElementById(id) : null;
  }

  function esc(v) {
    if (root.DeskCore && root.DeskCore.esc) return root.DeskCore.esc(v);
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function refreshStatusMenu(ctx) {
    if (!root.fetch) return;
    fetch("/api/ai/status", { credentials: "same-origin" })
      .then(function (r) { return r && r.ok ? r.json() : null; })
      .then(function (st) {
        if (!st) return;
        lastGeminiReady = !!(st.gemini_ready || st.gemini_live_ready);
        if (st.csrf_token && ctx && ctx.syncCsrfMeta) ctx.syncCsrfMeta(st.csrf_token);
        if (st.prompt_catalog && root.DeskAIPrompts && root.DeskAIPrompts.setCatalog) {
          root.DeskAIPrompts.setCatalog(st.prompt_catalog);
        }
        var menu = $("ai-model-menu");
        if (!menu) return;
        var opts = menu.querySelectorAll("[data-ai-prov]");
        for (var i = 0; i < opts.length; i++) {
          var p = opts[i].getAttribute("data-ai-prov");
          var b = opts[i].querySelector("b");
          if (!b) continue;
          var oldDot = b.querySelector(".ai-dot");
          if (oldDot) oldDot.remove();
          var ready = false;
          if (p.indexOf("gemini") === 0) ready = !!(st.gemini_ready || st.gemini_live_ready);
          else if (p === "codex") ready = !!(st.codex_found && st.auth_present);
          else if (p === "local-fast") ready = !!(st.local_stt && st.local_stt.ready && st.local_intent && st.local_intent.ready);
          else if (p === "local-llm") ready = !!(st.local_llm && st.local_llm.ready);
          else if (p === "auto") ready = !!(st.gemini_ready || st.gemini_live_ready || (st.codex_found && st.auth_present) || (st.local_llm && st.local_llm.ready));
          var dot = document.createElement("span");
          dot.className = "ai-dot " + (ready ? "is-on" : "is-off");
          b.insertBefore(dot, b.firstChild);
          if (p === "local-llm") {
            opts[i].hidden = true;
          }
        }
      })
      .catch(function () {});
  }

  function refreshHistoryMenu() {
    var menu = $("ai-hist-menu");
    if (!menu || !root.fetch) return;
    fetch("/api/ai/sessions?limit=15", { credentials: "same-origin" })
      .then(function (r) { return r && r.ok ? r.json() : null; })
      .then(function (d) {
        var list = (d && Array.isArray(d.sessions)) ? d.sessions : [];
        if (!list.length) {
          menu.innerHTML = '<div class="ai-hist-item"><span>暂无历史会话记录</span></div>';
          return;
        }
        menu.innerHTML = list.map(function (s) {
          return (
            '<button type="button" class="ai-hist-item" data-ai-sid="' + esc(s.session_id) + '" data-ai-sprov="' + esc(s.provider || "") + '">' +
              "<b>" + esc(s.title || "未命名会话") + "</b>" +
              "<span>" + esc((s.provider || "") + " · " + (s.msg_count || 0) + " 条") + "</span>" +
            "</button>"
          );
        }).join("");
      })
      .catch(function () {});
  }

  var loadSeq = 0;
  function loadSessionMessages(sid, provHint, ctx) {
    if (!sid || !root.fetch || !ctx) return;
    if (ctx.stopSpeaking) ctx.stopSpeaking();
    if (root.DeskAIPrompts && root.DeskAIPrompts.close) root.DeskAIPrompts.close();
    var seq = ++loadSeq, turn0 = ctx.turnSeq ? ctx.turnSeq() : 0;
    fetch("/api/ai/sessions/" + encodeURIComponent(sid) + "?limit=40", { credentials: "same-origin" })
      .then(function (r) { return r && r.ok ? r.json() : null; })
      .then(function (d) {
        if (seq !== loadSeq || (ctx.turnSeq && ctx.turnSeq() !== turn0)) return;  // 又点了别的，或已经问了新问题
        if (!d) throw new Error("load");
        var msgs = Array.isArray(d.messages) ? d.messages : [];
        var log = $("ai-log");
        if (!log) return;
        log.innerHTML = "";
        if (!msgs.length && ctx.renderEmptyHint) ctx.renderEmptyHint();
        for (var i = 0; i < msgs.length; i++) {
          var m = msgs[i];
          if (m.role === "user") {
            ctx.appendUserBubble(m.content || "");
          } else {
            var turn = ctx.createAssistantTurn();
            if (!turn) continue;
            var st = turn.querySelector(".ai-status");
            if (st) st.hidden = true;
            var toolsEl = turn.querySelector(".ai-tools");
            if (toolsEl && Array.isArray(m.tools)) {
              for (var j = 0; j < m.tools.length; j++) {
                var tl = m.tools[j];
                var tname = tl.tool || "";
                var tag = document.createElement("span");
                var isAct = !!(ctx.actionTools && ctx.actionTools[tname]);
                tag.className = "ai-tbadge" + (isAct ? " is-act" : "");
                tag.textContent = (isAct ? "⚡ 已执行 " : "✓ 已读取 ") + (tl.label || tname);
                toolsEl.appendChild(tag);
              }
            }
            var bub = turn.querySelector(".ai-bub");
            if (bub && m.content) {
              bub.hidden = false;
              bub.innerHTML = ctx.renderMarkdown(m.content);
            }
          }
        }
        if (ctx.onLoaded) ctx.onLoaded(sid, provHint);
      })
      .catch(function () { if (seq === loadSeq && ctx.onFailed) ctx.onFailed(); });
  }

  root.DeskAIHistory = {
    refreshStatusMenu: refreshStatusMenu,
    refreshHistoryMenu: refreshHistoryMenu,
    loadSessionMessages: loadSessionMessages,
    isGeminiReady: function () { return lastGeminiReady; },
    _setGeminiReadyForTest: function (v) { lastGeminiReady = (v == null ? null : !!v); },
  };
})(window);
