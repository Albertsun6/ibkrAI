/* 合天 AI 副驾「指令库」收纳抽屉（消费后端 ai_prompt_catalog 单一真源，支持分类过滤、/ 唤起与 send/fill 双模式）。 */
(function (root) {
  "use strict";

  var DEFAULT_CATEGORIES = [
    { id: "all", label: "推荐" },
    { id: "stock", label: "个股·期权" },
    { id: "order", label: "下单·改撤" },
    { id: "acct", label: "账户·风控" },
    { id: "ledger", label: "复盘·秒切" },
  ];

  var DEFAULT_ITEMS = [
    { id: "t0_quote", category: "stock", template: "{SYM} 现在的价格是多少？", action_mode: "send", capability_type: "tier0", capability_id: "quote", badge: "0ms 秒查" },
    { id: "tool_stock_board", category: "stock", template: "分析 {SYM} 今日 σ 波动带与支撑阻力阶梯", action_mode: "send", capability_type: "tool", capability_id: "stock_decision_board", badge: "决策看板" },
    { id: "tool_option_range", category: "stock", template: "假设 {SYM} 今日低点 115 高点 125，算净收益最高的 Call/Put", action_mode: "fill", capability_type: "tool", capability_id: "option_range_strategy", badge: "区间测算" },
    { id: "act_order_preview", category: "order", template: "限价 118 买入 100 股 {SYM}", action_mode: "fill", capability_type: "tool", capability_id: "prepare_order_preview", badge: "下单预览" },
    { id: "tool_account_overview", category: "acct", template: "盘点账户净值、保证金安全垫与当前持仓", action_mode: "send", capability_type: "tool", capability_id: "account_overview", badge: "账户总览" },
    { id: "tool_pnl_pairings", category: "ledger", template: "复盘近一周盈亏报告与待核对配对缺口", action_mode: "send", capability_type: "tool", capability_id: "pnl_and_pairings", badge: "盈亏配对" },
    { id: "t0_nav", category: "ledger", template: "打开 {SYM} 页面", action_mode: "send", capability_type: "tier0", capability_id: "nav", badge: "0ms 秒切" },
  ];

  var categories = DEFAULT_CATEGORIES.slice();
  var items = DEFAULT_ITEMS.slice();
  var activeCat = "all";
  var localOnly = false;
  var searchText = "";
  var opened = false;
  var catalogSummary = null;
  var petReturnTimer = null;
  var hooks = {
    getContext: function () { return { page: "", symbol: "" }; },
    onSend: function () {},
    onFill: function () {},
    onShowSheet: function () {},
  };

  function $(id) {
    return typeof document !== "undefined" ? document.getElementById(id) : null;
  }

  function esc(v) {
    if (root.DeskCore && root.DeskCore.esc) return root.DeskCore.esc(v);
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (ch) {
      return ch === "&" ? "&amp;" : ch === "<" ? "&lt;" : ch === ">" ? "&gt;" : ch === '"' ? "&quot;" : "&#39;";
    });
  }

  function currentSymbol() {
    var ctx = (hooks.getContext && hooks.getContext()) || {};
    var sym = String(ctx.symbol || "").trim().toUpperCase();
    return sym || "NVDA";
  }

  function resolveTemplate(tpl) {
    return String(tpl || "").replace(/\{SYM\}/g, currentSymbol());
  }

  function syncBtn() {
    var cnt = items.length;
    var btn = $("ai-prompts-btn");
    if (btn) {
      if (btn.classList) btn.classList.toggle("is-on", opened);
      btn.textContent = opened ? "能力库 ▴" : ("能力库 " + cnt + " ▾");
      if (btn.setAttribute) btn.setAttribute("aria-expanded", opened ? "true" : "false");
    }
    var dockBtn = $("ai-dock-prompts");
    if (dockBtn && dockBtn.classList) dockBtn.classList.toggle("on", opened);
  }

  function filteredItems() {
    var ctx = (hooks.getContext && hooks.getContext()) || {};
    var hasSym = !!String(ctx.symbol || "").trim();
    var q = String(searchText || "").replace(/^\/+/, "").trim().toLowerCase();
    var out = [];
    for (var i = 0; i < items.length; i++) {
      var it = items[i];
      if (!it || !it.template) continue;
      if (activeCat !== "all" && it.category !== activeCat) continue;
      if (localOnly && it.local_tier === "cloud" && it.live_supported !== "1") continue;
      var text = resolveTemplate(it.template);
      if (q) {
        var hay = (text + " " + (it.badge || "") + " " + (it.capability_id || "")).toLowerCase();
        if (hay.indexOf(q) < 0) continue;
      }
      out.push({ item: it, text: text });
    }
    if (activeCat === "all" && !q) {
      var prio = hasSym ? { stock: 0, order: 1, acct: 2, ledger: 3 } : { acct: 0, ledger: 1, stock: 2, order: 3 };
      out.sort(function (a, b) {
        var pa = prio[a.item.category] != null ? prio[a.item.category] : 9;
        var pb = prio[b.item.category] != null ? prio[b.item.category] : 9;
        return pa - pb;
      });
    }
    return out;
  }

  function render() {
    var panel = $("ai-prompts-panel");
    if (!panel) return;
    panel.hidden = !opened;
    syncBtn();
    if (!opened) return;

    var tabsHtml = categories.map(function (c) {
      var cls = "ai-ptab" + (c.id === activeCat ? " on" : "");
      return '<button type="button" class="' + cls + '" data-ai-pcat="' + esc(c.id) + '">' + esc(c.label) + "</button>";
    }).join("");

    var rows = filteredItems();
    function rowHtml(row) {
      var it = row.item;
      var mode = it.action_mode === "fill" ? "fill" : "send";
      var actTxt = mode === "fill" ? "填入 ✎" : "直发 ↵";
      var chanTag = it.local_tier === "0ms" ? (it.channel_tag === "界面纯视图" ? "界面纯视图" : "本机0ms") : (it.channel_tag || (it.local_tier === "local" ? "本机" : ""));
      return (
        '<button type="button" class="ai-prow" data-ai-pmode="' + esc(mode) + '" data-ai-ptext="' + esc(row.text) + '" data-ai-pcap="' + esc(it.capability_id || "") + '">' +
          '<span class="ai-ptext">' + esc(row.text) + "</span>" +
          '<span class="ai-pmeta">' +
            (chanTag ? '<span class="ai-pbadge">' + esc(chanTag) + "</span>" : "") +
            (it.badge ? '<span class="ai-pbadge">' + esc(it.badge) + "</span>" : "") +
            '<span class="ai-pact' + (mode === "fill" ? " is-fill" : "") + '">' + esc(actTxt) + "</span>" +
          "</span>" +
        "</button>"
      );
    }
    var listHtml = rows.length ? rows.map(rowHtml).join("") : '<div class="ai-pempty">无匹配能力</div>';

    var capSummary = catalogSummary ? ("共 " + Number(catalogSummary.unique_capabilities || rows.length) + " 项 · 自动注册同源") : ("共 " + items.length + " 项");
    panel.innerHTML =
      '<div class="ai-pbar">' +
        '<div class="ai-ptabs">' + tabsHtml + "</div>" +
        '<button type="button" class="ai-ptab' + (localOnly ? " on" : "") + '" style="flex:0 0 auto" data-ai-plocal="1" title="仅显示本机与实时语音直达能力">🎙 语音/Live</button>' +
        '<span class="ai-pbadge" style="flex:0 0 auto">' + esc(capSummary) + "</span>" +
        '<input type="text" class="ai-psearch" id="ai-prompts-q" value="' + esc(searchText) + '" placeholder="筛选" autocomplete="off" spellcheck="false">' +
      "</div>" +
      '<div class="ai-plist">' + listHtml + "</div>";
  }

  function toggle(force) {
    var next = force == null ? !opened : !!force;
    opened = next;
    if (opened) { cancelPetReturn(); if (hooks.onShowSheet) hooks.onShowSheet(true); }
    if (!opened) searchText = "";
    render();
    if (opened && root.DeskCore && root.DeskCore.pushEsc) {
      root.DeskCore.pushEsc("ai-prompts", function () { toggle(false); });
    } else if (!opened && root.DeskCore && root.DeskCore.popEsc) {
      root.DeskCore.popEsc("ai-prompts");
    }
    return opened;
  }

  function setCatalog(payload) {
    if (!payload || typeof payload !== "object") return;
    if (Array.isArray(payload.categories) && payload.categories.length) {
      categories = payload.categories.slice();
    }
    if (Array.isArray(payload.items) && payload.items.length) {
      items = payload.items.slice();
    }
    if (payload.summary && typeof payload.summary === "object") {
      catalogSummary = payload.summary;
    }
    syncBtn();
    if (opened) render();
  }

  function schedulePetReturn(cb, delayMs) {
    if (petReturnTimer) { clearTimeout(petReturnTimer); petReturnTimer = null; }
    if (typeof cb !== "function") return;
    petReturnTimer = setTimeout(function () {
      petReturnTimer = null;
      cb();
    }, delayMs == null ? 900 : Number(delayMs));
  }

  function cancelPetReturn() {
    if (petReturnTimer) { clearTimeout(petReturnTimer); petReturnTimer = null; }
  }

  function handleComposerInput(val) {
    var s = String(val || "");
    if (s.charAt(0) === "/") {
      searchText = s.slice(1);
      if (!opened) toggle(true);
      else render();
      return true;
    }
    if (opened && searchText) {
      searchText = "";
      render();
    }
    return false;
  }

  function handlePanelClick(target) {
    if (!target || !target.closest) return false;
    var locBtn = target.closest("[data-ai-plocal]");
    if (locBtn) {
      localOnly = !localOnly;
      render();
      return true;
    }
    var catBtn = target.closest("[data-ai-pcat]");
    if (catBtn) {
      activeCat = catBtn.getAttribute("data-ai-pcat") || "all";
      render();
      return true;
    }
    var row = target.closest("[data-ai-ptext]");
    if (row) {
      var mode = row.getAttribute("data-ai-pmode") || "send";
      var text = row.getAttribute("data-ai-ptext") || "";
      toggle(false);
      if (mode === "fill") {
        if (hooks.onFill) hooks.onFill(text);
      } else {
        if (hooks.onSend) hooks.onSend(text);
      }
      return true;
    }
    return false;
  }

  function handlePanelInput(target) {
    if (!target || target.id !== "ai-prompts-q") return false;
    searchText = String(target.value || "");
    var panel = $("ai-prompts-panel");
    var listEl = panel ? panel.querySelector(".ai-plist") : null;
    if (!listEl) {
      render();
      return true;
    }
    var rows = filteredItems();
    listEl.innerHTML = rows.length
      ? rows.map(function (row) {
          var it = row.item;
          var mode = it.action_mode === "fill" ? "fill" : "send";
          var actTxt = mode === "fill" ? "填入 ✎" : "直发 ↵";
          return (
            '<button type="button" class="ai-prow" data-ai-pmode="' + esc(mode) + '" data-ai-ptext="' + esc(row.text) + '" data-ai-pcap="' + esc(it.capability_id || "") + '">' +
              '<span class="ai-ptext">' + esc(row.text) + "</span>" +
              '<span class="ai-pmeta">' +
                (it.badge ? '<span class="ai-pbadge">' + esc(it.badge) + "</span>" : "") +
                '<span class="ai-pact' + (mode === "fill" ? " is-fill" : "") + '">' + esc(actTxt) + "</span>" +
              "</span>" +
            "</button>"
          );
        }).join("")
      : '<div class="ai-pempty">无匹配指令</div>';
    return true;
  }

  function init(opts) {
    if (opts && typeof opts === "object") {
      if (typeof opts.getContext === "function") hooks.getContext = opts.getContext;
      if (typeof opts.onSend === "function") hooks.onSend = opts.onSend;
      if (typeof opts.onFill === "function") hooks.onFill = opts.onFill;
      if (typeof opts.onShowSheet === "function") hooks.onShowSheet = opts.onShowSheet;
    }
    syncBtn();
  }

  /* ---------------- Markdown（含表格与可点击标的胶囊，从 ai-chat.js 抽离） ---------------- */
  function highlightTickersHtml(escapedLine, knownSet, nonTickers) {
    var known = knownSet || {};
    var skip = nonTickers || {};
    var segs = String(escapedLine || "").split(/(<[^>]+>)/g);
    for (var i = 0; i < segs.length; i++) {
      var seg = segs[i];
      if (!seg || seg.charAt(0) === "<") continue;
      seg = seg.replace(/(\$?)([A-Z][A-Z0-9.]{0,14})\b/g, function (full, dollar, sym) {
        if (!dollar) {
          if (sym.length < 2 || sym.length > 6 || !known[sym] || skip[sym]) return full;
        } else if (skip[sym]) {
          return full;
        }
        return '<button type="button" class="ai-sym" data-ai-sym="' + sym + '">' + full + "</button>";
      });
      segs[i] = seg;
    }
    return segs.join("");
  }

  function formatInlineMd(escapedText, knownSet, nonTickers) {
    var out = String(escapedText || "");
    out = out.replace(/`([^`\n]+)`/g, '<code class="ai-code">$1</code>');
    out = out.replace(/\*\*([^*\n]+)\*\*/g, "<b>$1</b>");
    return highlightTickersHtml(out, knownSet, nonTickers);
  }

  function splitTableCells(line) {
    var s = String(line || "").trim();
    if (s.charAt(0) === "|") s = s.slice(1);
    if (s.charAt(s.length - 1) === "|") s = s.slice(0, -1);
    return s.split("|").map(function (c) { return c.trim(); });
  }

  function isTableSep(line) {
    var s = String(line || "").trim();
    return /^\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?$/.test(s);
  }

  function renderMarkdown(text, knownSet, nonTickers, escFn) {
    var escapeIt = typeof escFn === "function" ? escFn : esc;
    var codeBlocks = [];
    var rawWithTokens = String(text || "").replace(/```([\s\S]*?)```/g, function (_m, code) {
      var idx = codeBlocks.length;
      codeBlocks.push('<pre class="ai-pre"><code>' + escapeIt(code.trim()) + "</code></pre>");
      return "\u0000CODE_" + idx + "\u0000";
    });
    var safe = escapeIt(rawWithTokens);
    var lines = safe.split(/\r?\n/);
    var out = [];
    var inList = false;

    for (var i = 0; i < lines.length; i++) {
      var ln = lines[i];
      var tokMatch = ln.match(/^\u0000CODE_(\d+)\u0000$/);
      if (tokMatch) {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push(codeBlocks[Number(tokMatch[1])] || "");
        continue;
      }
      if (ln.indexOf("|") >= 0 && i + 1 < lines.length && isTableSep(lines[i + 1])) {
        if (inList) { out.push("</ul>"); inList = false; }
        var hdrs = splitTableCells(ln);
        var rowsHtml = [];
        i += 2;
        while (i < lines.length && lines[i].indexOf("|") >= 0 && lines[i].trim() !== "") {
          var cells = splitTableCells(lines[i]);
          rowsHtml.push(
            "<tr>" +
              cells.map(function (c) { return "<td>" + formatInlineMd(c, knownSet, nonTickers) + "</td>"; }).join("") +
            "</tr>"
          );
          i++;
        }
        i -= 1;
        out.push(
          '<table class="ai-tbl"><thead><tr>' +
            hdrs.map(function (h) { return "<th>" + formatInlineMd(h, knownSet, nonTickers) + "</th>"; }).join("") +
          "</tr></thead><tbody>" + rowsHtml.join("") + "</tbody></table>"
        );
        continue;
      }
      if (/^#{1,4}\s+/.test(ln)) {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push('<div class="ai-mh">' + formatInlineMd(ln.replace(/^#{1,4}\s+/, ""), knownSet, nonTickers) + "</div>");
      } else if (/^\s*[-*]\s+/.test(ln)) {
        if (!inList) { out.push('<ul class="ai-ul">'); inList = true; }
        out.push("<li>" + formatInlineMd(ln.replace(/^\s*[-*]\s+/, ""), knownSet, nonTickers) + "</li>");
      } else if (/^\s*\d+\.\s+/.test(ln)) {
        if (!inList) { out.push('<ul class="ai-ul">'); inList = true; }
        out.push("<li>" + formatInlineMd(ln, knownSet, nonTickers) + "</li>");
      } else if (!ln.trim()) {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push('<div class="ai-gap"></div>');
      } else {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push("<div>" + formatInlineMd(ln, knownSet, nonTickers) + "</div>");
      }
    }
    if (inList) out.push("</ul>");
    return out.join("");
  }

  root.DeskAIPrompts = {
    init: init,
    setCatalog: setCatalog,
    toggle: toggle,
    close: function () { return toggle(false); },
    isOpen: function () { return !!opened; },
    render: render,
    renderMarkdown: renderMarkdown,
    handleComposerInput: handleComposerInput,
    handlePanelClick: handlePanelClick,
    handlePanelInput: handlePanelInput,
    schedulePetReturn: schedulePetReturn,
    cancelPetReturn: cancelPetReturn,
    getItems: function () { return items.slice(); },
    getSummary: function () { return catalogSummary ? Object.assign({}, catalogSummary) : null; },
  };
})(typeof window !== "undefined" ? window : globalThis);
