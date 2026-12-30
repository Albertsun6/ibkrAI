/* 命令面板（Cmd+K / /）、全局键盘导航与选股搜索建议（window.DeskCmd）。 */
(function () {
  "use strict";

  function $(id) { return document.getElementById(id); }

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.esc) {
      return window.DeskCore.esc(value);
    }
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function normalizeCmdQuery(text) {
    var v = String(text || "").replace(/[\uFF10-\uFF19]/g, function (ch) {
      return String.fromCharCode(ch.charCodeAt(0) - 0xFF10 + 48);
    });
    v = v.replace(/[\s\u3000]+/g, "").toUpperCase();
    if (v.slice(-3) === ".US") v = v.slice(0, -3);
    return v;
  }

  function cmdSeedChar(key) {
    if (!key || key.length !== 1) return "";
    var code = key.charCodeAt(0);
    if (code >= 0xFF10 && code <= 0xFF19) return String.fromCharCode(code - 0xFF10 + 48);
    if ((code >= 48 && code <= 57) || (code >= 65 && code <= 90) || (code >= 97 && code <= 122)) return key;
    return "";
  }

  function typing(target) {
    if (!target) return false;
    var tag = target.tagName;
    return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || target.isContentEditable;
  }

  function cmdLookup(sym, ctx) {
    var key = String(sym || "").trim().toUpperCase();
    if (!key) return null;
    var rows = (ctx && ctx.getRows ? ctx.getRows() : []) || [];
    var boot = (ctx && ctx.getBoot ? ctx.getBoot() : {}) || {};
    var i;
    for (i = 0; i < rows.length; i++) {
      if (String(rows[i].symbol || "").trim().toUpperCase() === key) return { symbol: key, name: rows[i].name || key };
    }
    var catalog = boot.catalog || [];
    for (i = 0; i < catalog.length; i++) {
      if (String(catalog[i].symbol || "").trim().toUpperCase() === key) return { symbol: key, name: catalog[i].name || key };
    }
    return { symbol: key, name: key };
  }

  function cmdPool(ctx) {
    var seen = {};
    var out = [];
    var rows = (ctx && ctx.getRows ? ctx.getRows() : []) || [];
    var boot = (ctx && ctx.getBoot ? ctx.getBoot() : {}) || {};
    function push(row) {
      var item = cmdLookup(row && row.symbol, ctx);
      if (!item || seen[item.symbol]) return;
      seen[item.symbol] = 1;
      out.push(item);
    }
    rows.forEach(push);
    (boot.catalog || []).forEach(push);
    return out;
  }

  var CMD_ACTIONS = [
    { id: "nav:positions", name: "持仓看板", hint: "#positions", kw: "positions 持仓 仓位", run: function () { location.hash = "positions"; } },
    { id: "nav:orders", name: "挂单与成交", hint: "#orders", kw: "orders 订单 挂单 成交 撤单", run: function () { location.hash = "orders"; } },
    { id: "nav:picks", name: "选股列表", hint: "#picks", kw: "picks 选股 关注 自选", run: function () { location.hash = "picks"; } },
    { id: "nav:screener", name: "市场筛选器", hint: "#screener", kw: "screener 筛选 扫描", run: function () { location.hash = "screener"; } },
    { id: "nav:returns", name: "收益与分账报告", hint: "#returns", kw: "returns 收益 报告 分账 净值", run: function () { location.hash = "returns"; } },
    { id: "nav:news", name: "新闻资讯", hint: "#news", kw: "news 新闻 资讯", run: function () { location.hash = "news"; } },
    { id: "nav:auto-trade", name: "自动交易", hint: "#auto-trade", kw: "auto trade 自动交易 预测 高低点", run: function () { location.hash = "auto-trade"; } },
    { id: "nav:status", name: "系统与风控状态", hint: "#status", kw: "status risk 系统 状态 风控", run: function () { location.hash = "status"; } },
    { id: "act:ticket", name: "打开交易票据", hint: "Shift+T", kw: "trade ticket 下单 买入 卖出 票据", run: function () {
      if (window.OrderHub && OrderHub.openGlobalDrawer) OrderHub.openGlobalDrawer({ symbol: (window.DeskPanel && DeskPanel.activeSymbol && DeskPanel.activeSymbol()) || "" });
    } },
    { id: "act:cols", name: "当前表格列设置", hint: "列配置", kw: "cols columns 列设置 表头", run: function () {
      var btn = $("books-cols") && !$("books-cols").hidden ? $("books-cols") : ($("btn-cols") || document.querySelector("[data-dt-cols-btn]"));
      if (btn && btn.click) btn.click();
    } },
    { id: "act:theme", name: "切换深色 / 浅色主题", hint: "主题", kw: "theme dark light 主题 深色 浅色", run: function () {
      var t = $("theme-toggle"); if (t && t.click) t.click();
    } },
    { id: "act:update", name: "检查系统更新 / 立即升级", hint: "设置", kw: "update upgrade version 更新 升级 版本 检测", run: function () {
      location.hash = "status?tab=system";
      if (window.DeskUpdater && DeskUpdater.manualCheck) DeskUpdater.manualCheck();
    } }
  ];

  function actionName(a) {
    if (a.id === "nav:picks" && window.featureOn && !window.featureOn("picks")) return "关注列表";
    if (a.id === "nav:returns" && window.featureOn && !window.featureOn("owners")) return "收益报告";
    return a.name;
  }

  function actionItems(rawText) {
    var q = String(rawText || "").trim().slice(1).trim().toLowerCase();
    var closed = { "nav:news": "news", "nav:screener": "picks", "nav:auto-trade": "grid" };
    return CMD_ACTIONS.filter(function (a) {
      if (closed[a.id] && window.featureOn && !window.featureOn(closed[a.id])) return false;
      if (!q) return true;
      return (actionName(a) + " " + a.hint + " " + a.kw).toLowerCase().indexOf(q) >= 0;
    }).map(function (a) {
      return { kind: "action", symbol: a.id, name: actionName(a), hint: a.hint, run: a.run };
    });
  }

  function cmdItems(text, ctx) {
    var raw = String(text || "").trim();
    if (raw.charAt(0) === ">" || raw.charAt(0) === "＞") return actionItems(raw);
    var v = normalizeCmdQuery(text);
    if (!v) {
      var seen = {};
      var out = [];
      var recent = (ctx && ctx.getRecent ? ctx.getRecent() : []) || [];
      var watch = (ctx && ctx.getWatch ? ctx.getWatch() : []) || [];
      recent.concat(watch).forEach(function (sym) {
        var key = String(sym || "").trim().toUpperCase();
        if (!key || seen[key]) return;
        seen[key] = 1;
        out.push(cmdLookup(key, ctx));
      });
      return out;
    }
    function rank(row) {
      var sym = row.symbol.toUpperCase();
      var name = String(row.name || "").toUpperCase();
      if (sym === v) return 0;
      if (sym.indexOf(v) === 0) return 1;
      if (name.indexOf(v) === 0) return 2;
      return 3;
    }
    var list = cmdPool(ctx).filter(function (row) {
      return row.symbol.toUpperCase().indexOf(v) >= 0 || String(row.name || "").toUpperCase().indexOf(v) >= 0;
    });
    var forced = null;
    if (/^[A-Z]{1,5}(\.[A-Z])?$/.test(v) && !list.some(function (row) { return row.symbol.toUpperCase() === v; })) {
      forced = { symbol: v, name: v };
    }
    var ranked = list.sort(function (a, b) { return rank(a) - rank(b); });
    if (!forced) return ranked.slice(0, 50);
    ranked = ranked.slice(0, 49);
    ranked.push(forced);
    return ranked;
  }

  function renderCmd(ctx) {
    var host = $("cmdl");
    var input = $("cmdq");
    if (!host) return;
    var cmd = ctx.getCmd();
    var watch = ctx.getWatch() || [];
    cmd.list = cmdItems(input ? input.value : "", ctx);
    if (cmd.idx >= cmd.list.length) cmd.idx = Math.max(0, cmd.list.length - 1);
    var heart = '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 16.5s-6.5-3.9-6.5-8.3A3.6 3.6 0 0 1 10 6a3.6 3.6 0 0 1 6.5 2.2c0 4.4-6.5 8.3-6.5 8.3z"/></svg>';
    host.innerHTML = cmd.list.length ? cmd.list.map(function (row, i) {
      if (row.kind === "action") {
        return '<div class="cmd-r' + (i === cmd.idx ? " on" : "") + '" data-i="' + i + '" data-cmd-action="' + esc(row.symbol) + '">' +
          '<span class="lg">&gt;</span><span class="nm">' + esc(row.name) + '</span><span class="cd">' + esc(row.hint || "") + "</span></div>";
      }
      var on = watch.indexOf(row.symbol) >= 0;
      return '<div class="cmd-r' + (i === cmd.idx ? " on" : "") + '" data-i="' + i + '">' + ctx.logoHtml(row) +
        '<span class="nm">' + esc(row.name || row.symbol) +
        '</span><span class="cd">' + esc(row.symbol) + '</span><span class="mk3">US</span><button type="button" class="ht' +
        (on ? " on" : "") + '" data-ht="' + esc(row.symbol) + '">' + heart + "</button></div>";
    }).join("") : '<div class="cmd-empty"></div>';
  }

  function openCmd(opt, ctx) {
    var cmd = ctx.getCmd();
    cmd.open = true;
    cmd.idx = 0;
    ctx.setCmdPick(opt && opt.pick ? opt.pick : null);
    var mask = $("cmd");
    if (mask) {
      mask.hidden = false;
      mask.classList.toggle("at", !!(opt && opt.anchor));
    }
    var input = $("cmdq");
    var box = mask ? mask.querySelector(".cmdbox") : null;
    if (box && opt && opt.anchor) {
      var rect = opt.anchor.getBoundingClientRect();
      box.style.left = Math.max(8, rect.left) + "px";
      box.style.top = Math.max(8, rect.bottom + 4) + "px";
    } else if (box) {
      box.style.left = "";
      box.style.top = "";
    }
    if (input) {
      input.value = opt && opt.seed ? opt.seed : "";
      input.focus();
      var end = input.value.length;
      if (input.setSelectionRange) input.setSelectionRange(end, end);
    }
    renderCmd(ctx);
    if (window.DeskCore) DeskCore.pushEsc("desk-cmd", function () { closeCmd(ctx); });
  }

  function closeCmd(ctx) {
    if (window.DeskCore) DeskCore.popEsc("desk-cmd");
    var cmd = ctx.getCmd();
    cmd.open = false;
    ctx.setCmdPick(null);
    var mask = $("cmd");
    if (mask) { mask.hidden = true; mask.classList.remove("at"); }
    var input = $("cmdq");
    if (input) input.value = "";
  }

  function remember(sym, ctx) {
    var next = (ctx.getRecent() || []).filter(function (item) { return item !== sym; });
    next.unshift(sym);
    next = next.slice(0, 30);
    ctx.setRecent(next);
    ctx.saveJSON("desk.recent", next);
    ctx.lifecycle().cache("desk-recent", 30).set(sym, sym);
  }

  function chooseCmd(row, ctx) {
    if (!row) return;
    if (row.kind === "action" && typeof row.run === "function") {
      closeCmd(ctx);
      row.run(ctx);
      return;
    }
    var pick = ctx.getCmdPick();
    remember(row.symbol, ctx);
    closeCmd(ctx);
    if (pick) { pick(row.symbol); return; }
    ctx.setSelected(row.symbol);
    location.hash = "stock/" + row.symbol;
  }

  function onKey(event, ctx) {
    var key = event.key;
    var meta = event.metaKey || event.ctrlKey;
    var cmd = ctx.getCmd();
    if (meta && (key === "k" || key === "K")) {
      event.preventDefault();
      openCmd(null, ctx);
      return;
    }
    if (meta && (key === "j" || key === "J")) {
      event.preventDefault();
      var m = $("ai-mask");
      ctx.toggleAI(m ? m.hidden : true, false);
      return;
    }
    if (
      (key === "/" || key === "、") &&
      !event.isComposing &&
      event.keyCode !== 229 &&
      event.target !== $("cmdq") &&
      (!typing(event.target) || (event.target && event.target.id === "desk-q" && key === "/")) &&
      !cmd.open &&
      !(window.DeskCore && window.DeskCore.modalOpen && window.DeskCore.modalOpen())
    ) {
      event.preventDefault();
      openCmd(null, ctx);
      return;
    }
    if (!cmd.open) {
      if (typing(event.target)) return;
      if (window.DeskCore && window.DeskCore.modalOpen && window.DeskCore.modalOpen()) return;
      if (event.defaultPrevented) return;
      if (event.shiftKey && String(key || "").toUpperCase() === "T") return;
      if (!event.isComposing && event.keyCode !== 229 && !event.altKey && !event.ctrlKey && !event.metaKey) {
        var seed = cmdSeedChar(key);
        if (seed) {
          event.preventDefault();
          openCmd({ seed: seed }, ctx);
          return;
        }
      }
      var onStockPage = !!ctx.stockSymbol();
      var onListPage = ctx.isListHash ? ctx.isListHash(ctx.hashPage()) : true;
      var onBooksPage = !onStockPage && !!(ctx.isBooksHash && ctx.isBooksHash(ctx.hashPage()));
      if (key === "ArrowDown" || key === "ArrowUp") {
        if (onBooksPage && window.DeskBooks && DeskBooks.stepSelection) {
          if (DeskBooks.stepSelection(key === "ArrowDown" ? 1 : -1)) event.preventDefault();
          return;
        }
        if (!onStockPage && !onListPage) return;
        var list = ctx.visibleRows();
        if (!list.length) return;
        var current = onStockPage ? ctx.stockSymbol() : ctx.getSelected();
        var idx = list.findIndex(function (row) { return row.symbol === current; });
        idx = key === "ArrowDown" ? Math.min(list.length - 1, idx + 1) : Math.max(0, idx - 1);
        if (idx < 0) idx = 0;
        var next = list[idx].symbol;
        if (onStockPage) {
          ctx.setSelected(next);
          location.hash = "stock/" + next;
        } else if (next !== ctx.getSelected()) {
          ctx.select(next, { now: true, fromKey: true });
        }
        event.preventDefault();
      }
      if (key === "Enter" && onBooksPage && window.DeskBooks && DeskBooks.selectedSymbol) {
        var bSym = DeskBooks.selectedSymbol();
        if (bSym) {
          if (ctx.setOriginHash) ctx.setOriginHash(ctx.hashPage());
          location.hash = "stock/" + encodeURIComponent(bSym);
          event.preventDefault();
          return;
        }
      }
      if (key === "Enter" && onListPage && ctx.getSelected() && !onStockPage) ctx.openListedStock(ctx.getSelected());
      if (key === "Escape") {
        if (onStockPage) { location.hash = (ctx.getOriginHash && ctx.getOriginHash()) || "picks"; return; }
        if (ctx.hashPage() === "screener") { location.hash = "picks"; return; }
        if (!onListPage) return;
        ctx.setSelected("");
        ctx.renderBody();
        ctx.renderDetail();
      }
      return;
    }
    if (event.isComposing || event.keyCode === 229) return;
    if (key === "Escape") { event.preventDefault(); closeCmd(ctx); return; }
    if (key === "ArrowDown") { cmd.idx = Math.min(cmd.list.length - 1, cmd.idx + 1); renderCmd(ctx); event.preventDefault(); }
    if (key === "ArrowUp") { cmd.idx = Math.max(0, cmd.idx - 1); renderCmd(ctx); event.preventDefault(); }
    if (key === "Enter" && cmd.list[cmd.idx]) { event.preventDefault(); chooseCmd(cmd.list[cmd.idx], ctx); }
  }

  function bindSearchBox(ctx) {
    var q = $("desk-q");
    var suggList = [];
    var suggIdx = 0;

    function suggHits() {
      var v = (q && q.value || "").trim().toUpperCase();
      if (!v) return [];
      var out = [];
      var seen = {};
      var rows = ctx.getRows() || [];
      var boot = ctx.getBoot() || {};
      function push(row, force) {
        var sym = String(row.symbol || "").trim().toUpperCase();
        if (!sym || seen[sym]) return;
        var name = String(row.name || "");
        if (!force && sym.indexOf(v) < 0 && name.toUpperCase().indexOf(v) < 0) return;
        seen[sym] = 1;
        out.push({ symbol: sym, name: name || sym });
      }
      rows.forEach(function (row) { push(row, false); });
      (boot.catalog || []).forEach(function (row) { push(row, false); });
      if (/^[A-Z]{1,5}(\.[A-Z])?$/.test(v)) push({ symbol: v, name: v }, true);
      return out.slice(0, 10);
    }

    function ensureRow(symbol, name, target) {
      var rows = ctx.getRows();
      var watch = ctx.getWatch();
      var boot = ctx.getBoot();
      var row = null;
      for (var i = 0; i < rows.length; i++) {
        if (rows[i].symbol === symbol) { row = rows[i]; break; }
      }
      if (target === "关注") {
        if (watch.indexOf(symbol) < 0) watch.push(symbol);
        ctx.saveJSON("desk.watch", watch);
        if (!row) rows.push({ symbol: symbol, name: name || symbol, group: "" });
        return;
      }
      if (!row) {
        var placed = target === "全部" ? "" : target;
        rows.push({ symbol: symbol, name: name || symbol, group: placed });
        if (placed && (boot.groups || []).indexOf(placed) < 0) boot.groups = (boot.groups || []).concat([placed]);
        return;
      }
      if (target === "全部" || row.group === target) return;
      var extra = row.extra ? row.extra.slice() : [];
      if (extra.indexOf(target) < 0) extra.push(target);
      row.extra = extra;
    }

    function addToGroup(symbol, name) {
      var target = ctx.getGroup() || "全部";
      var clean = String(symbol || "").trim().toUpperCase();
      if (target === "关注" && ctx.toggleFollowSymbol) {
        var curFollow = (ctx.getFollowSymbols && ctx.getFollowSymbols()) || [];
        if (curFollow.indexOf(clean) < 0) ctx.toggleFollowSymbol(clean);
      }
      if (window.featureOn && !window.featureOn("picks")) { added({ ok: true, symbol: clean }); return; }
      var gTok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
      fetch("/api/picks/groups", {
        method: "POST",
        credentials: "same-origin",
        headers: gTok ? { "Content-Type": "application/json", "X-CSRF-Token": gTok } : { "Content-Type": "application/json" },
        body: JSON.stringify({ symbol: symbol, name: name || "", group: target })
      }).then(function (res) {
        return res.json();
      }).then(added).catch(function () {});

      function added(data) {
        if (!data || !data.ok) return;
        ensureRow(data.symbol || symbol, data.name || name || symbol, data.group || target);
        ctx.setSelected(data.symbol || symbol);
        ctx.setQuery("");
        if (q) q.value = "";
        ctx.renderList();
        var detail = $("detail");
        if (detail && detail.classList.contains("on")) ctx.renderDetail();
        ctx.syncPresence();
      }
    }

    function takeSugg(row) {
      if (!row || !row.symbol) return;
      ctx.setQuery("");
      if (q) q.value = "";
      var box = $("desk-sugg");
      if (box) box.classList.remove("on");
      suggList = [];
      ctx.renderBody();
      addToGroup(row.symbol, row.name || "");
    }

    function paintSugg() {
      var sugg = $("desk-sugg");
      if (!sugg) return;
      var watch = ctx.getWatch() || [];
      var fSyms = (ctx.getFollowSymbols && ctx.getFollowSymbols()) || [];
      suggList = suggHits();
      if (suggIdx >= suggList.length) suggIdx = Math.max(0, suggList.length - 1);
      sugg.classList.toggle("on", suggList.length > 0);
      sugg.innerHTML = suggList.map(function (row, i) {
        var on = fSyms.indexOf(row.symbol) >= 0 || watch.indexOf(row.symbol) >= 0;
        return '<div class="sg' + (i === suggIdx ? " on" : "") + '" data-symbol="' + esc(row.symbol) + '">' + ctx.logoHtml(row) + '<span class="mk">US</span><span>' + esc(row.symbol) +
          '</span><span class="nm">' + esc(row.name || "") + '</span><button type="button" class="add" data-w="' + esc(row.symbol) + '">' + (on ? "♥" : "+") + "</button></div>";
      }).join("");
    }

    if (q) q.addEventListener("input", function () {
      ctx.setQuery(q.value.trim());
      suggIdx = 0;
      ctx.renderBody();
      paintSugg();
    });
    if (q) q.addEventListener("keydown", function (event) {
      if (event.isComposing || event.keyCode === 229) return;
      if (event.key === "ArrowDown") { suggIdx = Math.min(suggList.length - 1, suggIdx + 1); paintSugg(); event.preventDefault(); }
      if (event.key === "ArrowUp") { suggIdx = Math.max(0, suggIdx - 1); paintSugg(); event.preventDefault(); }
      if (event.key === "Enter" && suggList[suggIdx]) {
        event.preventDefault();
        takeSugg(suggList[suggIdx]);
      }
      if (event.key === "Escape") {
        q.value = "";
        ctx.setQuery("");
        ctx.renderBody();
        var box = $("desk-sugg");
        if (box) box.classList.remove("on");
        q.blur();
      }
    });
    var sugg = $("desk-sugg");
    if (sugg) sugg.addEventListener("mousedown", function (event) {
      var heart = event.target.closest("[data-w]");
      if (heart) { event.preventDefault(); ctx.toggleWatch(heart.getAttribute("data-w")); paintSugg(); return; }
      var row = event.target.closest("[data-symbol]");
      if (!row) return;
      event.preventDefault();
      var sym = row.getAttribute("data-symbol");
      var picked = null;
      for (var i = 0; i < suggList.length; i++) {
        if (suggList[i].symbol === sym) picked = suggList[i];
      }
      takeSugg(picked || { symbol: sym, name: sym });
    });
    var cmdl = $("cmdl");
    if (cmdl) cmdl.addEventListener("mousedown", function (event) {
      var heart = event.target.closest("[data-ht]");
      if (heart) { event.preventDefault(); event.stopPropagation(); ctx.toggleWatch(heart.getAttribute("data-ht")); renderCmd(ctx); return; }
      var row = event.target.closest("[data-i]");
      if (!row) return;
      chooseCmd(ctx.getCmd().list[Number(row.getAttribute("data-i"))], ctx);
    });
    var cmdClr = $("cmd-clr");
    if (cmdClr) cmdClr.addEventListener("click", function () { ctx.setRecent([]); ctx.saveJSON("desk.recent", []); renderCmd(ctx); });
    _lastCmdCtx = ctx;
  }

  var _lastCmdCtx = null;
  function clearRecent() {
    if (_lastCmdCtx) { _lastCmdCtx.setRecent([]); _lastCmdCtx.saveJSON("desk.recent", []); renderCmd(_lastCmdCtx); return true; }
    try { localStorage.setItem("desk.recent", "[]"); } catch (_e) {}
    return true;
  }

  window.DeskCmd = {
    normalizeCmdQuery: normalizeCmdQuery,
    cmdSeedChar: cmdSeedChar,
    typing: typing,
    cmdLookup: cmdLookup,
    cmdPool: cmdPool,
    cmdItems: cmdItems,
    renderCmd: renderCmd,
    openCmd: openCmd,
    closeCmd: closeCmd,
    remember: remember,
    chooseCmd: chooseCmd,
    onKey: onKey,
    bindSearchBox: bindSearchBox,
    clearRecent: clearRecent
  };
})();
