/* 系统状态页：全局提示词热覆写与 IBKR 拒单自定义翻译管理面板（#prompts-admin-box）。 */
(function (root) {
  "use strict";

  function $(id) {
    return typeof document !== "undefined" ? document.getElementById(id) : null;
  }

  function esc(v) {
    if (root.DeskCore && root.DeskCore.esc) return root.DeskCore.esc(v);
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function apiJson(url, opts) {
    if (root.DeskCore && root.DeskCore.apiJson) return root.DeskCore.apiJson(url, opts);
    var cfg = Object.assign({ credentials: "same-origin", headers: {} }, opts || {});
    if (cfg.json !== undefined) {
      cfg.body = JSON.stringify(cfg.json);
      cfg.headers["Content-Type"] = "application/json";
      delete cfg.json;
    }
    var meta = typeof document !== "undefined" ? document.querySelector('meta[name="ibkr-csrf"]') : null;
    if (meta && meta.getAttribute("content")) cfg.headers["X-CSRF-Token"] = meta.getAttribute("content");
    return fetch(url, cfg).then(function (r) {
      return r.json().catch(function () { return { ok: false, error: "响应解析失败" }; });
    });
  }

  var state = {
    tab: root.featureOn && !root.featureOn("ai") ? "ibkr" : "prompts",
    domain: "all",
    onlyModified: false,
    query: "",
    data: null,
    draftRule: { id: "", match: "", code: "", kind: "other", priority: false, zh: "" },
    testSample: "201 Order rejected - reason:We are unable to accept your order. Your Equity with<br> Loan Value [75260.02 USD] must exceed the new total Initial Margin of [75788.12 USD].",
    testResult: null,
  };

  function setMsg(text, isErr) {
    var el = $("prompts-admin-msg");
    if (!el) return;
    el.textContent = text || "";
    el.style.color = isErr ? "var(--c-down, #ef4444)" : "var(--muted)";
  }

  function applyFrontendOverrides(data) {
    if (data && data.frontend_overrides && root.DeskGlossary && root.DeskGlossary.setPromptOverrides) {
      root.DeskGlossary.setPromptOverrides(data.frontend_overrides);
    }
  }

  function renderPromptsTab() {
    var d = state.data || {};
    var domains = d.domains || [];
    var items = (d.items || []).filter(function (it) {
      if (state.domain !== "all" && it.domain !== state.domain) return false;
      if (state.onlyModified && !it.overridden) return false;
      if (state.query) {
        var q = state.query.toLowerCase();
        if (
          it.key.toLowerCase().indexOf(q) < 0 &&
          it.effective_text.toLowerCase().indexOf(q) < 0 &&
          it.default_text.toLowerCase().indexOf(q) < 0
        ) return false;
      }
      return true;
    });

    var domBtns = '<button type="button" class="btn' + (state.domain === "all" ? " is-active" : "") + '" data-pa-dom="all">全部 (' + (d.total || 0) + ")</button>" +
      domains.map(function (dm) {
        return '<button type="button" class="btn' + (state.domain === dm.id ? " is-active" : "") + '" data-pa-dom="' + esc(dm.id) + '">' + esc(dm.label) + "</button>";
      }).join("");

    var rowsHtml = items.length ? items.map(function (it) {
      var ph = it.placeholders && it.placeholders.length
        ? '<span class="small" style="color:var(--muted)">占位符：' + esc(it.placeholders.map(function (p) { return "{" + p + "}"; }).join(" ")) + "</span>"
        : "";
      var modBadge = it.overridden ? '<span class="pill warn">已改</span>' : "";
      var feBadge = it.frontend ? '<span class="pill">前端</span>' : "";
      var resetBtn = it.overridden ? '<button type="button" class="btn" data-pa-reset="' + esc(it.key) + '">还原</button>' : "";
      return '<div class="pa-row" data-pa-key="' + esc(it.key) + '" style="display:flex;flex-direction:column;gap:4px;padding:8px 0;border-bottom:1px solid var(--c-border,rgba(128,128,128,.2))">' +
        '<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">' +
          '<code style="font-size:var(--fs-sm,12px)">' + esc(it.key) + "</code>" +
          '<span class="pill">' + esc(it.domain_zh) + "</span>" + feBadge + modBadge + ph +
        "</div>" +
        '<div style="display:flex;gap:6px;align-items:center">' +
          '<input type="text" data-pa-input="' + esc(it.key) + '" value="' + esc(it.effective_text) + '" style="flex:1;min-width:220px;padding:5px 8px;border-radius:6px;border:1px solid var(--c-border,rgba(128,128,128,.3));background:transparent;color:inherit">' +
          '<button type="button" class="btn is-active" data-pa-save="' + esc(it.key) + '">保存</button>' +
          resetBtn +
        "</div>" +
      "</div>";
    }).join("") : '<div class="small" style="padding:12px 0;color:var(--muted)">无匹配提示词</div>';

    return '<div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:8px">' +
      domBtns +
      '<label class="small" style="display:inline-flex;align-items:center;gap:4px;margin-left:auto"><input type="checkbox" id="pa-only-mod"' + (state.onlyModified ? " checked" : "") + ">仅看已改</label>" +
      '<input type="search" id="pa-search" placeholder="搜索键名或文案" value="' + esc(state.query) + '" style="width:180px;padding:4px 8px;border-radius:6px;border:1px solid var(--c-border,rgba(128,128,128,.3));background:transparent;color:inherit">' +
    "</div>" +
    '<div style="max-height:420px;overflow:auto;padding-right:4px">' + rowsHtml + "</div>";
  }

  function renderIbkrTab() {
    var d = state.data || {};
    var inbox = d.untranslated_inbox || [];
    var rules = d.custom_rules || [];
    var kindOpts = (d.kind_options || []).map(function (k) {
      return '<option value="' + esc(k.id) + '"' + (state.draftRule.kind === k.id ? " selected" : "") + ">" + esc(k.label) + "</option>";
    }).join("");

    var inboxHtml = inbox.length
      ? inbox.map(function (item, idx) {
          return '<div style="display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid var(--c-border,rgba(128,128,128,.2))">' +
            '<span class="pill warn">' + esc(item.code ? ("#" + item.code) : "无码") + " ×" + esc(item.count || 1) + "</span>" +
            '<span class="small" style="flex:1;word-break:break-word">' + esc(item.sample) + "</span>" +
            '<button type="button" class="btn" data-pa-fill-inbox="' + idx + '">一键补录</button>' +
          "</div>";
        }).join("")
      : '<div class="small" style="color:var(--muted);padding:6px 0">暂无未命中翻译的 IBKR 英文拒单</div>';

    var rulesHtml = rules.length
      ? rules.map(function (r) {
          return '<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:6px 0;border-bottom:1px solid var(--c-border,rgba(128,128,128,.2))">' +
            '<span class="pill">' + esc(r.code ? ("#" + r.code) : "任意码") + "</span>" +
            (r.priority ? '<span class="pill warn">优先覆盖</span>' : "") +
            '<code class="small">' + esc(r.match) + "</code>" +
            '<span class="small">→ <b>' + esc(r.zh) + "</b></span>" +
            '<button type="button" class="btn" style="margin-left:auto" data-pa-del-rule="' + esc(r.id) + '">删除</button>' +
          "</div>";
        }).join("")
      : '<div class="small" style="color:var(--muted);padding:6px 0">暂无自定义翻译规则（内置规则已覆盖 25+ 高频拒单与警告）</div>';

    var testOut = state.testResult
      ? '<div class="small" style="margin-top:6px;padding:6px 8px;border-radius:6px;border:1px solid var(--c-border,rgba(128,128,128,.3))"><b>试译结果：</b>' + esc(state.testResult.zh) + ' <span class="pill">' + esc(state.testResult.kind) + "</span></div>"
      : "";

    return '<div style="display:grid;gap:12px">' +
      '<div>' +
        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px"><b>未译英文收件箱 (' + inbox.length + ')</b>' +
          (inbox.length ? '<button type="button" class="btn" id="pa-clear-inbox">清空</button>' : "") +
        "</div>" +
        inboxHtml +
      "</div>" +
      '<div style="padding:10px;border-radius:8px;border:1px solid var(--c-border,rgba(128,128,128,.25))">' +
        '<div style="font-weight:600;margin-bottom:6px">新增 / 修改包含词翻译规则（多关键词用 && 分隔，免写正则）</div>' +
        '<div style="display:grid;grid-template-columns:2fr 90px 120px;gap:6px;margin-bottom:6px">' +
          '<input type="text" id="pa-rule-match" placeholder="英文包含词（如 available funds && margin）" value="' + esc(state.draftRule.match) + '" style="padding:5px 8px;border-radius:6px;border:1px solid var(--c-border,rgba(128,128,128,.3));background:transparent;color:inherit">' +
          '<input type="number" id="pa-rule-code" placeholder="错误码" value="' + esc(state.draftRule.code) + '" style="padding:5px 8px;border-radius:6px;border:1px solid var(--c-border,rgba(128,128,128,.3));background:transparent;color:inherit">' +
          '<select id="pa-rule-kind" style="padding:5px 6px;border-radius:6px;border:1px solid var(--c-border,rgba(128,128,128,.3));background:transparent;color:inherit">' + kindOpts + "</select>" +
        "</div>" +
        '<div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">' +
          '<input type="text" id="pa-rule-zh" placeholder="中文译文（不含句尾句号）" value="' + esc(state.draftRule.zh) + '" style="flex:1;min-width:220px;padding:5px 8px;border-radius:6px;border:1px solid var(--c-border,rgba(128,128,128,.3));background:transparent;color:inherit">' +
          '<label class="small" style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="pa-rule-prio"' + (state.draftRule.priority ? " checked" : "") + ">优先覆盖内置</label>" +
          '<button type="button" class="btn is-active" id="pa-rule-save">保存规则</button>' +
        "</div>" +
      "</div>" +
      '<div><b>已生效自定义规则 (' + rules.length + ")</b>" + rulesHtml + "</div>" +
      '<div style="padding:10px;border-radius:8px;border:1px solid var(--c-border,rgba(128,128,128,.25))">' +
        '<div style="font-weight:600;margin-bottom:6px">在线试译（粘贴任意 IBKR 原始英文立即预览）</div>' +
        '<div style="display:flex;gap:6px">' +
          '<input type="text" id="pa-test-input" value="' + esc(state.testSample) + '" style="flex:1;padding:5px 8px;border-radius:6px;border:1px solid var(--c-border,rgba(128,128,128,.3));background:transparent;color:inherit">' +
          '<button type="button" class="btn is-active" id="pa-test-run">试译</button>' +
        "</div>" +
        testOut +
      "</div>" +
    "</div>";
  }

  function render() {
    var box = $("prompts-admin-box");
    var body = $("prompts-admin-body");
    if (!box || !body) return;
    var d = state.data;
    var badge = $("prompts-admin-badge");
    if (badge && d) {
      badge.textContent = (d.override_count || 0) + " 已改 · " + ((d.custom_rules || []).length) + " 规则";
    }
    var tabs = box.querySelectorAll("[data-pa-tab]");
    for (var i = 0; i < tabs.length; i += 1) {
      var active = tabs[i].getAttribute("data-pa-tab") === state.tab;
      tabs[i].classList.toggle("is-active", active);
      tabs[i].setAttribute("aria-pressed", active ? "true" : "false");
    }
    if (!d) {
      body.innerHTML = '<div class="small" style="color:var(--muted)">加载配置中...</div>';
      return;
    }
    body.innerHTML = state.tab === "ibkr" ? renderIbkrTab() : renderPromptsTab();
  }

  function reload() {
    return apiJson("/api/prompts/config").then(function (res) {
      if (!res || !res.ok) {
        setMsg((res && res.error) || "加载提示词配置失败", true);
        return;
      }
      state.data = res;
      applyFrontendOverrides(res);
      render();
    }).catch(function () {
      setMsg("加载提示词配置失败", true);
    });
  }

  function bindEvents() {
    var box = $("prompts-admin-box");
    if (!box) return;
    box.addEventListener("click", function (e) {
      var t = e.target;
      if (!t || !t.closest) return;
      var tabBtn = t.closest("[data-pa-tab]");
      if (tabBtn) {
        state.tab = tabBtn.getAttribute("data-pa-tab") || "prompts";
        render();
        return;
      }
      var domBtn = t.closest("[data-pa-dom]");
      if (domBtn) {
        state.domain = domBtn.getAttribute("data-pa-dom") || "all";
        render();
        return;
      }
      var saveBtn = t.closest("[data-pa-save]");
      if (saveBtn) {
        var key = saveBtn.getAttribute("data-pa-save");
        var inp = box.querySelector('[data-pa-input="' + key + '"]');
        var val = inp ? inp.value : "";
        var ov = {};
        ov[key] = val;
        apiJson("/api/prompts/override", { method: "PUT", json: { overrides: ov } }).then(function (res) {
          if (!res || !res.ok) { setMsg((res && res.error) || "保存失败", true); return; }
          state.data = res;
          applyFrontendOverrides(res);
          setMsg("已热更新：" + key, false);
          render();
        });
        return;
      }
      var resetBtn = t.closest("[data-pa-reset]");
      if (resetBtn) {
        var rk = resetBtn.getAttribute("data-pa-reset");
        apiJson("/api/prompts/reset", { method: "POST", json: { key: rk } }).then(function (res) {
          if (!res || !res.ok) { setMsg((res && res.error) || "还原失败", true); return; }
          state.data = res;
          applyFrontendOverrides(res);
          setMsg("已还原默认：" + rk, false);
          render();
        });
        return;
      }
      if (t.closest("#prompts-reset-all-btn")) {
        apiJson("/api/prompts/reset", { method: "POST", json: {} }).then(function (res) {
          if (!res || !res.ok) { setMsg((res && res.error) || "重置失败", true); return; }
          state.data = res;
          applyFrontendOverrides(res);
          setMsg("已全部恢复默认提示词", false);
          render();
        });
        return;
      }
      var fillBtn = t.closest("[data-pa-fill-inbox]");
      if (fillBtn && state.data && state.data.untranslated_inbox) {
        var item = state.data.untranslated_inbox[Number(fillBtn.getAttribute("data-pa-fill-inbox"))];
        if (item) {
          state.draftRule = {
            id: "",
            match: String(item.sample || "").slice(0, 60),
            code: item.code ? String(item.code) : "",
            kind: "other",
            priority: false,
            zh: "",
          };
          render();
        }
        return;
      }
      if (t.closest("#pa-clear-inbox")) {
        apiJson("/api/prompts/untranslated/clear", { method: "POST", json: {} }).then(function (res) {
          if (res && res.ok) { state.data = res; setMsg("已清空未译收件箱", false); render(); }
        });
        return;
      }
      if (t.closest("#pa-rule-save")) {
        var rule = {
          match: ($("pa-rule-match") && $("pa-rule-match").value) || "",
          code: ($("pa-rule-code") && $("pa-rule-code").value) || "",
          kind: ($("pa-rule-kind") && $("pa-rule-kind").value) || "other",
          zh: ($("pa-rule-zh") && $("pa-rule-zh").value) || "",
          priority: !!($("pa-rule-prio") && $("pa-rule-prio").checked),
        };
        apiJson("/api/prompts/ibkr-rules", { method: "POST", json: { op: "upsert", rule: rule } }).then(function (res) {
          if (!res || !res.ok) { setMsg((res && res.error) || "保存规则失败", true); return; }
          state.data = res;
          state.draftRule = { id: "", match: "", code: "", kind: "other", priority: false, zh: "" };
          setMsg("自定义英文拒单规则已热生效", false);
          render();
        });
        return;
      }
      var delBtn = t.closest("[data-pa-del-rule]");
      if (delBtn) {
        var rid = delBtn.getAttribute("data-pa-del-rule");
        apiJson("/api/prompts/ibkr-rules", { method: "POST", json: { op: "delete", id: rid } }).then(function (res) {
          if (res && res.ok) { state.data = res; setMsg("已删除自定义规则", false); render(); }
        });
        return;
      }
      if (t.closest("#pa-test-run")) {
        var sample = ($("pa-test-input") && $("pa-test-input").value) || "";
        state.testSample = sample;
        apiJson("/api/prompts/ibkr-rules", { method: "POST", json: { op: "test", sample: sample } }).then(function (res) {
          if (!res || !res.ok) { setMsg((res && res.error) || "试译失败", true); return; }
          state.testResult = res;
          setMsg("", false);
          render();
        });
      }
    });

    box.addEventListener("input", function (e) {
      if (e.target && e.target.id === "pa-search") {
        state.query = e.target.value || "";
        render();
        var s = $("pa-search");
        if (s) { s.focus(); s.setSelectionRange(s.value.length, s.value.length); }
      }
    });
    box.addEventListener("change", function (e) {
      if (e.target && e.target.id === "pa-only-mod") {
        state.onlyModified = !!e.target.checked;
        render();
      }
    });

    if (typeof document !== "undefined") {
      document.addEventListener("click", function (e) {
        var link = e.target && e.target.closest ? e.target.closest('[data-focus-box="prompts-admin-box"]') : null;
        if (!link) return;
        setTimeout(function () {
          var target = $("prompts-admin-box");
          if (target && target.scrollIntoView) target.scrollIntoView({ behavior: "smooth", block: "start" });
          reload();
        }, 80);
      });
    }
  }

  function init() {
    if (!$("prompts-admin-box") || typeof fetch !== "function") return;
    bindEvents();
    reload();
  }

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
    else init();
  }
  function setFilterView(p) {
    var o = p || {};
    if (o.prompts_tab === "prompts" || o.prompts_tab === "ibkr") state.tab = o.prompts_tab;
    if (o.prompts_domain !== undefined) state.domain = String(o.prompts_domain || "all");
    if (typeof o.only_modified === "boolean") state.onlyModified = o.only_modified;
    if (o.query !== undefined) state.query = String(o.query || "");
    render();
    return { ok: true, tab: state.tab, domain: state.domain, only_modified: state.onlyModified, query: state.query };
  }

  root.PromptsAdmin = { reload: reload, render: render, setFilterView: setFilterView };
})(typeof window !== "undefined" ? window : globalThis);
