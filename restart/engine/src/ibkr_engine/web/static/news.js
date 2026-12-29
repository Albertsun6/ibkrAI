/* 新闻页（ADR-0020）。100% 复用 window.DeskUI 紧凑两行顶栏，支持付费/免费源状态、S/A/B 分级筛选与统一自然女声试播。 */
(function () {
  var loading = false;
  var loadError = "";
  var allItems = [];
  var lastChannel = null;
  var bucketFilter = "all";
  var newsQuery = "";
  var newsArticleCache = {};
  var FILTER_OPTS = [
    { id: "all", label: "全部" },
    { id: "important", label: "重大突发" },
    { id: "macro", label: "宏观" },
    { id: "position", label: "持仓/挂单" },
    { id: "watch", label: "关注" }
  ];

  function filterItems(items) {
    var src = Array.isArray(items) ? items : [];
    var q = String(newsQuery || "").trim().toLowerCase();
    return src.filter(function (item) {
      if (!item) return false;
      var buckets = item.buckets || [];
      var analysis = item.analysis || null;
      if (bucketFilter === "important" && !(analysis && (analysis.severity_tier === "S" || analysis.important))) return false;
      if (bucketFilter === "macro" && !(analysis && analysis.dimension === "macro")) return false;
      if (bucketFilter === "position" && buckets.indexOf("position") < 0 && buckets.indexOf("open_order") < 0) return false;
      if (bucketFilter === "watch" && buckets.indexOf("watch") < 0 && buckets.indexOf("chain") < 0) return false;
      if (!q) return true;
      var hay = [item.title_zh, item.title, item.summary_zh, item.summary, item.source, analysis && analysis.conclusion, analysis && (analysis.symbols || []).join(" ")].join(" ").toLowerCase();
      return hay.indexOf(q) >= 0;
    });
  }

  function mkEl(tag, cls, text, attrs) {
    var el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = String(text);
    if (attrs) {
      for (var k in attrs) {
        if (attrs[k] != null && attrs[k] !== "") el.setAttribute(k, String(attrs[k]));
      }
    }
    return el;
  }

  function renderDeskUiBar() {
    var host = document.getElementById("news-dui-bar");
    if (!host || !window.DeskUI) return;
    while (host.firstChild) host.removeChild(host.firstChild);
    var ch = lastChannel || {};
    var isPaid = ch.active_tier === "paid";
    var tierZh = ch.active_tier_zh || (isPaid ? "付费实时" : "免费实时");
    var activeSrc = Array.isArray(ch.active_sources) && ch.active_sources.length ? ch.active_sources.slice(0, 3).join(" · ") : "IBKR / 7×24 / 财经快讯";
    var tipParts = (Array.isArray(ch.sources) ? ch.sources : []).map(function (s) {
      return (s.name || s.id) + " [" + (s.tier === "paid" ? "付费" : "免费") + "]：" + (s.ok ? "正常(" + (s.count || 0) + ")" : (s.status || "降级"));
    });
    var tierTip = tipParts.length ? tipParts.join("；") : "配置付费源密钥或 IBKR 付费源时自动升级，否则平滑降级免费实时源";

    var top = mkEl("div", "dui-top");
    var row1 = mkEl("div", "dui-top-row");
    var stats = mkEl("div", "dui-stats");
    var statDefs = [
      { label: "当前通道", value: tierZh, cls: isPaid ? "dui-up" : "", badge: activeSrc, tip: tierTip },
      { label: "重大突发", value: String(ch.today_s_count || 0), cls: (ch.today_s_count || 0) > 0 ? "dui-down" : "", tip: "S 级宏观重磅与持仓/挂单突发" },
      { label: "持仓/挂单", value: String(ch.position_hit_count || 0), tip: "命中持仓或活跃挂单标的的新闻数" },
      { label: "15m 折叠", value: String(ch.folded_count || 0), tip: "15 分钟冷却窗内折叠的重复报道" }
    ];
    for (var i = 0; i < statDefs.length; i++) {
      var st = statDefs[i];
      var sp = mkEl("span", "dui-stat", null, { "data-tip": st.tip });
      sp.appendChild(mkEl("span", "dui-stat-lbl", st.label));
      sp.appendChild(mkEl("span", "dui-stat-val" + (st.cls ? " " + st.cls : ""), st.value));
      if (st.badge) sp.appendChild(mkEl("span", "dui-stat-badge", st.badge));
      stats.appendChild(sp);
    }
    var acts = mkEl("div", "dui-spacer");
    acts.appendChild(stats);
    acts.appendChild(mkEl("button", "dui-btn news-sw", "🔔 弹窗", { type: "button", "data-news-popup-toggle": "1" }));
    acts.appendChild(mkEl("button", "dui-btn news-sw", "🔊 播报", { type: "button", "data-news-voice-toggle": "1" }));
    acts.appendChild(mkEl("button", "dui-btn", "🔈 试播", { type: "button", "data-news-tts-test": "1", "data-tip": "试听全局统一自然女声播报" }));
    acts.appendChild(mkEl("button", "dui-btn", "刷新", { id: "news-refresh-dui", type: "button", "data-news-refresh": "1", "data-tip": "立即刷新新闻源" }));
    row1.appendChild(mkEl("h1", "dui-page-title", "新闻"));
    row1.appendChild(mkEl("span", "dui-muted", allItems.length, { "data-tip": "总条数" }));
    row1.appendChild(acts);
    top.appendChild(row1);

    var row2 = mkEl("div", "dui-top-row");
    var seg = mkEl("div", "dui-seg", null, { id: "news-filters" });
    for (var j = 0; j < FILTER_OPTS.length; j++) {
      var opt = FILTER_OPTS[j];
      seg.appendChild(mkEl("button", opt.id === bucketFilter ? "is-on" : "", opt.label, { type: "button", "data-news-bucket": opt.id }));
    }
    row2.appendChild(seg);
    var tools = mkEl("div", "dui-spacer");
    var inp = mkEl("input", "dui-inp dui-inp-find", null, { id: "news-q", type: "search", placeholder: "代码/关键词", value: newsQuery });
    inp.value = newsQuery;
    tools.appendChild(inp);
    row2.appendChild(tools);
    top.appendChild(row2);
    host.appendChild(top);
    if (window.DeskNewsAlerts && window.DeskNewsAlerts.syncButtons) window.DeskNewsAlerts.syncButtons();
  }

  function ensureNewsToolbar() {
    var page = document.getElementById("page-news");
    if (!page || !page.querySelector) return;
    if (window.DeskUI) {
      var bar = document.getElementById("news-dui-bar");
      if (!bar) {
        bar = document.createElement("div");
        bar.id = "news-dui-bar";
        bar.className = "news-dui-bar";
        var head = page.querySelector(".list-head");
        if (head && head.parentNode) {
          head.style.display = "none";
          head.parentNode.insertBefore(bar, head.nextSibling);
        } else {
          page.insertBefore(bar, page.firstChild);
        }
        bar.addEventListener("click", function (ev) {
          var btn = ev.target && ev.target.closest ? ev.target.closest("[data-news-bucket]") : null;
          if (btn) {
            bucketFilter = btn.getAttribute("data-news-bucket") || "all";
            renderDeskUiBar();
            repaintFiltered();
            return;
          }
          if (ev.target && ev.target.closest && ev.target.closest("[data-news-refresh]")) {
            load(true);
          }
        });
        bar.addEventListener("input", function (ev) {
          if (ev.target && ev.target.id === "news-q") {
            newsQuery = ev.target.value || "";
            repaintFiltered();
          }
        });
      }
      renderDeskUiBar();
      return;
    }
    var headOld = page.querySelector(".list-head");
    if (!headOld || document.getElementById("news-filters")) return;
    var seg = document.createElement("div");
    seg.id = "news-filters";
    seg.className = "pr-seg";
    seg.setAttribute("role", "group");
    seg.setAttribute("aria-label", "新闻筛选");
    for (var i = 0; i < FILTER_OPTS.length; i++) {
      var opt = FILTER_OPTS[i];
      var b = document.createElement("button");
      b.type = "button";
      b.setAttribute("data-news-bucket", opt.id);
      b.setAttribute("aria-pressed", opt.id === bucketFilter ? "true" : "false");
      if (opt.id === bucketFilter) b.className = "on";
      b.textContent = opt.label;
      seg.appendChild(b);
    }
    seg.addEventListener("click", function (ev) {
      var btn = ev.target && ev.target.closest ? ev.target.closest("[data-news-bucket]") : null;
      if (!btn) return;
      bucketFilter = btn.getAttribute("data-news-bucket") || "all";
      var btns = seg.querySelectorAll ? seg.querySelectorAll("[data-news-bucket]") : [];
      for (var k = 0; k < btns.length; k++) {
        var on = btns[k].getAttribute("data-news-bucket") === bucketFilter;
        btns[k].classList.toggle("on", on);
        btns[k].setAttribute("aria-pressed", on ? "true" : "false");
      }
      repaintFiltered();
    });
    var inpOld = document.createElement("input");
    inpOld.id = "news-q";
    inpOld.type = "search";
    inpOld.className = "pr-sym";
    inpOld.placeholder = "代码/关键词";
    inpOld.setAttribute("aria-label", "筛选新闻");
    inpOld.addEventListener("input", function () {
      newsQuery = inpOld.value || "";
      repaintFiltered();
    });
    headOld.appendChild(seg);
    headOld.appendChild(inpOld);
  }

  function pad(n) {
    return n < 10 ? "0" + n : String(n);
  }

  function formatTime(iso) {
    if (!iso) return "—";
    var date = new Date(iso);
    if (isNaN(date.getTime())) return iso.slice(0, 16).replace("T", " ");
    try {
      var parts = new Intl.DateTimeFormat("en-US", {
        timeZone: "America/New_York",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        hourCycle: "h23",
      }).formatToParts(date);
      var bag = {};
      for (var i = 0; i < parts.length; i++) bag[parts[i].type] = parts[i].value;
      return bag.month + "-" + bag.day + " " + bag.hour + ":" + bag.minute;
    } catch (err) {
      return pad(date.getUTCMonth() + 1) + "-" + pad(date.getUTCDate()) + " " + pad(date.getUTCHours()) + ":" + pad(date.getUTCMinutes());
    }
  }

  function repaintFiltered(emptyText) {
    var list = filterItems(allItems);
    var msg = emptyText || ((bucketFilter !== "all" || newsQuery) ? "当前筛选无匹配新闻" : "暂无新闻");
    render(list, msg);
  }

  function tags(buckets, analysis) {
    var labels = { position: "持仓", open_order: "挂单", watch: "关注", chain: "产业链", pick: "选股" };
    var out = [];
    if (analysis && analysis.severity_tier === "S") out.push("S级");
    else if (analysis && analysis.severity_tier === "A") out.push("A级");
    if (analysis && analysis.dimension === "macro") out.push("宏观");
    var order = ["position", "open_order", "watch", "chain", "pick"];
    for (var i = 0; i < order.length; i++) {
      if (buckets && buckets.indexOf(order[i]) >= 0) out.push(labels[order[i]]);
    }
    return out;
  }

  function cell(text, className) {
    var td = document.createElement("td");
    if (className) td.className = className;
    td.textContent = text;
    return td;
  }

  function stanceMeta(analysis) {
    var st = String((analysis && analysis.stance) || "neutral").toLowerCase();
    if (st === "bullish" || (analysis && (analysis.stance_label === "利多" || analysis.stance_zh === "利好"))) {
      return { cls: "is-bull", label: "利多" };
    }
    if (st === "bearish" || (analysis && (analysis.stance_label === "利空" || analysis.stance_zh === "利空"))) {
      return { cls: "is-bear", label: "利空" };
    }
    return { cls: "is-neutral", label: "中性" };
  }

  function buildNewsSpeech(item, fullText) {
    var analysis = (item && item.analysis) || null;
    var st = stanceMeta(analysis);
    var title = String((item && (item.title_zh || item.title)) || "").trim();
    var reason = String((analysis && (analysis.reason || analysis.conclusion)) || "").trim();
    var body = String(fullText || (item && (item.content_zh || item.content || item.summary_zh || item.summary)) || "").trim();
    var parts = [st.label + "：" + title];
    if (reason) parts.push("判断理由：" + reason);
    if (body && body !== title) parts.push("正文：" + body);
    return parts.join("。");
  }

  function fetchRowArticle(key, cb) {
    if (!key) { cb(null); return; }
    if (newsArticleCache[key]) { cb(newsArticleCache[key]); return; }
    fetch("/api/news/article?key=" + encodeURIComponent(key), {
      credentials: "same-origin",
      headers: { Accept: "application/json" }
    })
      .then(function (r) { return r && r.ok ? r.json() : null; })
      .then(function (data) {
        if (data && data.ok && data.full_available) newsArticleCache[key] = data;
        cb(data && data.ok ? data : null);
      })
      .catch(function () { cb(null); });
  }

  function newsKey(item, i) { return String(item.item_key || item.article_id || item.url || item.title || i).slice(0, 300); }

  var COLUMNS = [
    { k: "no", t: "编号", l: 1, w: 76 }, { k: "time", t: "时间", l: 1, w: 110 }, { k: "source", t: "来源", l: 1, w: 150 },
    { k: "title", t: "标题", l: 1, w: 520 }, { k: "tags", t: "相关", l: 1, w: 180 }
  ];

  function failRow() {
    var tr = mkEl("tr", "empty-row", null, { "data-empty": "1" });
    var td = mkEl("td", "", null, { colspan: 5 });
    var box = mkEl("div", "dui-error", null, { role: "alert" });
    box.appendChild(mkEl("span", "", loadError));
    box.appendChild(mkEl("button", "dui-btn", "重试", { type: "button", "data-news-retry": "1", "data-ai-exempt": "pure-visual" }));
    td.appendChild(box);
    tr.appendChild(td);
    return tr;
  }

  function render(items, emptyText) {
    var body = document.getElementById("news-body");
    if (!body) return;
    if (window.DeskUI && window.DeskUI.fixedHead) window.DeskUI.fixedHead(document.getElementById("news-table"), "news", COLUMNS);
    while (body.firstChild) body.removeChild(body.firstChild);
    if (loadError) body.appendChild(failRow());
    if (!items || !items.length) {
      if (loadError) return;
      var empty = document.createElement("tr");
      empty.className = "empty-row";
      empty.setAttribute("data-empty", "1");
      var td = document.createElement("td");
      td.colSpan = 5;
      td.className = "muted";
      td.textContent = emptyText || "暂无新闻";
      empty.appendChild(td);
      body.appendChild(empty);
      return;
    }
    for (var i = 0; i < items.length; i++) {
      var item = items[i] || {};
      var analysis = item.analysis || null;
      var important = analysis && analysis.important;
      var itemKey = newsKey(item, i);
      var row = document.createElement("tr");
      row.className = "news-row" + (important ? " news-important" : "");
      row.setAttribute("data-news-row", "1");
      row.setAttribute("data-news-item-key", itemKey);
      row.tabIndex = 0;
      var mark = tags(item.buckets, analysis);
      var titleText = item.title_zh || item.title || "—";
      var translated = !!(item.title_zh || item.summary_zh);
      var summaryText = item.summary_zh || (translated ? "" : (item.summary || ""));
      var contentText = item.content_zh || item.content || "";
      var showEn = translated && ((item.title && item.title !== item.title_zh) || (item.summary && item.summary !== item.summary_zh));
      row.setAttribute("aria-expanded", "false");
      row.appendChild(cell(window.DeskUI && window.DeskUI.rowNo ? window.DeskUI.rowNo("NW", itemKey) : "", "news-no mono"));
      row.appendChild(cell(formatTime(item.published_at), "news-time mono"));
      var srcText = (item.source || "—") + (item.source_tier === "paid" ? " · 付费" : "");
      row.appendChild(cell(srcText, "news-source"));
      row.appendChild(cell(titleText, "news-title"));

      var tagTd = document.createElement("td");
      tagTd.className = "news-tags";
      if (analysis) {
        var stInfo = stanceMeta(analysis);
        tagTd.appendChild(mkEl("span", "fn-stance " + stInfo.cls, stInfo.label));
        if (analysis.via === "llm") {
          tagTd.appendChild(document.createTextNode(" "));
          tagTd.appendChild(mkEl("span", "fn-via is-ai", "AI"));
        }
        if (mark.length) tagTd.appendChild(document.createTextNode(" " + mark.join(" ")));
      } else {
        tagTd.appendChild(mkEl("span", "fn-stance is-neutral", "未评估"));
        if (mark.length) tagTd.appendChild(document.createTextNode(" " + mark.join(" ")));
      }
      row.appendChild(tagTd);
      body.appendChild(row);

      var detail = document.createElement("tr");
      detail.className = "news-detail-row";
      detail.hidden = true;
      detail.setAttribute("data-detail-key", itemKey);
      var box = document.createElement("td");
      box.colSpan = 5;

      var stance = document.createElement("p");
      stance.className = "news-stance";
      if (analysis) {
        var stRow = stanceMeta(analysis);
        stance.appendChild(mkEl("span", "fn-stance " + stRow.cls, stRow.label));
      } else {
        stance.appendChild(mkEl("span", "fn-stance is-neutral", "未评估"));
      }
      if (analysis && analysis.via === "llm") {
        stance.appendChild(document.createTextNode(" "));
        stance.appendChild(mkEl("span", "fn-via is-ai", "AI解读"));
      } else if (analysis && analysis.ai_stage === "pending") {
        stance.appendChild(document.createTextNode(" "));
        stance.appendChild(mkEl("span", "fn-via is-pending", "AI分析中…"));
      } else if (analysis) {
        stance.appendChild(document.createTextNode(" "));
        stance.appendChild(mkEl("span", "fn-via", "规则"));
      }
      var syms = (analysis && analysis.symbols) || [];
      for (var si = 0; si < syms.length; si++) {
        var s = String(syms[si] || "").trim().toUpperCase();
        if (!s) continue;
        stance.appendChild(document.createTextNode(" "));
        var a = document.createElement("a");
        a.className = "an-link";
        a.href = "#stock/" + encodeURIComponent(s);
        a.setAttribute("data-open-stock", s);
        a.textContent = s;
        stance.appendChild(a);
      }
      box.appendChild(stance);

      var reasonText = (analysis && (analysis.reason || analysis.conclusion)) || "未命中持仓/关注/宏观自动归因范围，可点击「✨ AI解读」按需分析。";
      var conclusion = document.createElement("p");
      conclusion.className = "news-conclusion";
      conclusion.textContent = "判断理由：" + reasonText;
      box.appendChild(conclusion);

      if (summaryText) {
        var summary = document.createElement("p");
        summary.className = "news-summary";
        summary.textContent = "摘要：" + summaryText;
        box.appendChild(summary);
      }

      var fullBox = mkEl("div", "news-full-box", null, { "data-news-full-box": itemKey });
      if (contentText && contentText.length > summaryText.length + 24) {
        fullBox.appendChild(mkEl("div", "news-full-hd", "完整全文"));
        fullBox.appendChild(mkEl("div", "news-full-body", contentText));
      } else {
        fullBox.hidden = true;
      }
      box.appendChild(fullBox);

      if (showEn) {
        var en = document.createElement("div");
        en.className = "news-en";
        en.hidden = true;
        if (item.title) {
          var enTitle = document.createElement("p");
          enTitle.className = "news-en-title";
          enTitle.textContent = item.title;
          en.appendChild(enTitle);
        }
        if (item.summary) {
          var enSummary = document.createElement("p");
          enSummary.className = "news-en-summary";
          enSummary.textContent = item.summary;
          en.appendChild(enSummary);
        }
        box.appendChild(en);
      }

      var actRow = document.createElement("p");
      actRow.className = "news-actions-row";
      if (!contentText || contentText.length <= summaryText.length + 24) {
        var loadFullBtn = mkEl("button", "btn news-load-full", "展开全文", { type: "button", "data-news-load-full": itemKey });
        actRow.appendChild(loadFullBtn);
      }
      var spkBtn = mkEl("button", "btn news-speak-row", "🔈 朗读全文", {
        type: "button",
        "data-news-row-speak-key": itemKey,
        "data-tts-idle-label": "🔈 朗读全文"
      });
      if (!window.featureOn || window.featureOn("voice")) actRow.appendChild(spkBtn);
      var aiBtn = mkEl("button", "btn news-ai-row", "✨ AI解读", { type: "button", "data-news-ai-key": itemKey });
      if (!window.featureOn || window.featureOn("ai")) actRow.appendChild(aiBtn);
      if (showEn) {
        var enBtn = mkEl("button", "btn news-en-toggle", "英文", { type: "button" });
        actRow.appendChild(enBtn);
      }
      if (item.url && /^https?:\/\//i.test(item.url)) {
        var link = document.createElement("a");
        link.href = item.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = "原文 ↗";
        actRow.appendChild(link);
      }
      box.appendChild(actRow);
      detail.appendChild(box);
      body.appendChild(detail);
    }
  }

  function load(force) {
    if (loading) return;
    loading = true;
    var button = document.getElementById("news-refresh");
    if (button) button.disabled = true;
    var url = "/api/news" + (force ? "?refresh=1" : "");
    fetch(url, { headers: { Accept: "application/json" } })
      .then(function (res) {
        return res.json().then(function (data) {
          return { status: res.status, data: data || {} };
        });
      })
      .then(function (pack) {
        var data = pack.data;
        if (!data.ok) {
          loadError = data.error ? "加载失败：" + data.error : "加载失败";
          repaintFiltered();
          return;
        }
        loadError = "";
        allItems = storeNews(data.items || []);
        if (window.DeskUI && window.DeskUI.loadRowNos) {
          window.DeskUI.loadRowNos("NW", allItems.map(newsKey).reverse(), function () { repaintFiltered(); });
        }
        if (data.channel_status) {
          lastChannel = data.channel_status;
        }
        renderDeskUiBar();
        repaintFiltered("暂无新闻");
      })
      .catch(function () {
        loadError = "加载失败";
        repaintFiltered();
      })
      .then(function () {
        loading = false;
        if (button) button.disabled = false;
      });
  }

  function toggle(row) {
    var detail = row.nextElementSibling;
    if (!detail || !detail.classList.contains("news-detail-row")) return;
    var open = row.getAttribute("aria-expanded") === "true";
    row.setAttribute("aria-expanded", open ? "false" : "true");
    detail.hidden = open;
  }

  function findItemByKey(key) {
    for (var i = 0; i < allItems.length; i++) {
      var it = allItems[i] || {};
      var k = newsKey(it, i);
      if (k === key) return it;
    }
    return null;
  }

  var body = document.getElementById("news-body");
  if (body) {
    body.addEventListener("click", function (event) {
      if (event.target && event.target.closest && event.target.closest("[data-news-retry]")) { load(true); return; }
      var enBtn = event.target && event.target.closest ? event.target.closest(".news-en-toggle") : null;
      if (enBtn) {
        event.preventDefault();
        event.stopPropagation();
        var tdBox = enBtn.closest ? enBtn.closest("td") : enBtn.parentNode;
        var block = tdBox && tdBox.querySelector ? tdBox.querySelector(".news-en") : null;
        if (block) block.hidden = !block.hidden;
        return;
      }
      var loadBtn = event.target && event.target.closest ? event.target.closest("[data-news-load-full]") : null;
      if (loadBtn) {
        event.preventDefault();
        event.stopPropagation();
        var lkey = loadBtn.getAttribute("data-news-load-full") || "";
        var tdCell = loadBtn.closest ? loadBtn.closest("td") : null;
        var fbox = tdCell && tdCell.querySelector ? tdCell.querySelector("[data-news-full-box]") : null;
        if (fbox && !fbox.hidden) {
          fbox.hidden = true;
          loadBtn.textContent = "展开全文";
          return;
        }
        loadBtn.disabled = true;
        loadBtn.textContent = "⏳ 加载全文…";
        fetchRowArticle(lkey, function (art) {
          loadBtn.disabled = false;
          if (!fbox) return;
          while (fbox.firstChild) fbox.removeChild(fbox.firstChild);
          var hasFull = !!(art && art.full_available);
          var txt = (art && (art.content_zh || art.content)) || (findItemByKey(lkey) && (findItemByKey(lkey).summary_zh || findItemByKey(lkey).summary)) || "暂无更多正文，请点右侧原文链接阅读。";
          fbox.appendChild(mkEl("div", "news-full-hd", hasFull ? "完整全文" : "当前仅含摘要（源站未开放全文）"));
          fbox.appendChild(mkEl("div", "news-full-body", txt));
          fbox.hidden = false;
          loadBtn.textContent = "收起全文";
        });
        return;
      }
      var aiRowBtn = event.target && event.target.closest ? event.target.closest("[data-news-ai-key]") : null;
      if (aiRowBtn) {
        event.preventDefault();
        event.stopPropagation();
        var akey = aiRowBtn.getAttribute("data-news-ai-key") || "";
        aiRowBtn.disabled = true;
        aiRowBtn.textContent = "⏳ AI分析中…";
        var tok = (window.DeskCore && window.DeskCore.csrfToken && window.DeskCore.csrfToken()) || "";
        var hdrs = { Accept: "application/json", "Content-Type": "application/json" };
        if (tok) hdrs["X-CSRF-Token"] = tok;
        fetch("/api/news/analyze", {
          method: "POST",
          credentials: "same-origin",
          headers: hdrs,
          body: JSON.stringify({ key: akey })
        })
          .then(function (r) { return r && r.ok ? r.json() : null; })
          .then(function (data) {
            aiRowBtn.disabled = false;
            aiRowBtn.textContent = "✨ AI解读";
            if (data && data.ok && data.analysis) {
              var targetItem = findItemByKey(akey);
              if (targetItem) {
                targetItem.analysis = data.analysis;
                if (data.content_zh) targetItem.content_zh = data.content_zh;
              }
              repaintFiltered("暂无新闻");
            }
          })
          .catch(function () {
            aiRowBtn.disabled = false;
            aiRowBtn.textContent = "✨ AI解读";
          });
        return;
      }
      var spkRowBtn = event.target && event.target.closest ? event.target.closest("[data-news-row-speak-key]") : null;
      if (spkRowBtn) {
        event.preventDefault();
        event.stopPropagation();
        if (window.DeskAITts && typeof window.DeskAITts.isActiveBtn === "function" && window.DeskAITts.isActiveBtn(spkRowBtn) && window.DeskAITts.isPlaying()) {
          window.DeskAITts.stop();
          return;
        }
        var skey = spkRowBtn.getAttribute("data-news-row-speak-key") || "";
        var it = findItemByKey(skey);
        var runSpeak = function (fullTxt) {
          var spkText = buildNewsSpeech(it, fullTxt);
          if (window.DeskNewsAlerts && window.DeskNewsAlerts.speakFull) {
            window.DeskNewsAlerts.speakFull(spkText, spkRowBtn);
          } else if (window.DeskAITts && window.DeskAITts.speak) {
            window.DeskAITts.speak(spkText, { btn: spkRowBtn, provider: "auto", full: true, idleLabel: "🔈 朗读全文" });
          }
        };
        if (it && (it.content_zh || it.content) && String(it.content_zh || it.content).length > String(it.summary_zh || it.summary || "").length + 24) {
          runSpeak(it.content_zh || it.content);
        } else if (newsArticleCache[skey]) {
          runSpeak(newsArticleCache[skey].content_zh || newsArticleCache[skey].content || "");
        } else {
          spkRowBtn.textContent = "⏳ 拉取全文…";
          fetchRowArticle(skey, function (art) {
            runSpeak((art && art.full_available) ? (art.content_zh || art.content || "") : "");
          });
        }
        return;
      }
      if (event.target && event.target.closest && event.target.closest("a")) return;
      var row = event.target && event.target.closest ? event.target.closest("tr.news-row") : null;
      if (row) toggle(row);
    });
    body.addEventListener("keydown", function (event) {
      var row = event.target && event.target.closest ? event.target.closest("tr.news-row") : null;
      if (!row) return;
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        var rows = body.querySelectorAll ? Array.prototype.slice.call(body.querySelectorAll("tr.news-row")) : [];
        var idx = rows.indexOf(row);
        if (idx >= 0) {
          var nextIdx = event.key === "ArrowDown" ? Math.min(rows.length - 1, idx + 1) : Math.max(0, idx - 1);
          if (rows[nextIdx] && rows[nextIdx].focus) rows[nextIdx].focus();
          event.preventDefault();
        }
        return;
      }
      if (event.key !== "Enter" && event.key !== " ") return;
      event.preventDefault();
      toggle(row);
    });
  }
  var refresh = document.getElementById("news-refresh");
  if (refresh) {
    refresh.addEventListener("click", function () {
      load(true);
    });
  }

  function storeNews(list) {
    var life = window.PageLifecycle;
    var src = list || [];
    if (!life) return src;
    var box = life.cache("news");
    for (var i = src.length - 1; i >= 0; i--) {
      var item = src[i] || {};
      var key = String(item.id || item.url || item.title || i);
      box.set(key, item);
    }
    return box.recent().slice(0, box.limit);
  }

  function dropNewsDom() {
    var body = document.getElementById("news-body");
    if (!body) return;
    while (body.firstChild) body.removeChild(body.firstChild);
  }

  function armNews() {
    var life = window.PageLifecycle;
    if (!life) return;
    var sc = life.scope("news");
    if (sc._armed) return;
    sc._armed = true;
    sc.track(dropNewsDom);
  }

  function onPage(id) {
    if (id !== "news") {
      dropNewsDom();
      if (window.PageLifecycle) window.PageLifecycle.release("news");
      return;
    }
    ensureNewsToolbar();
    armNews();
    load(false);
    if (window.DeskAIUIRegistry && DeskAIUIRegistry.notifyReady) DeskAIUIRegistry.notifyReady("news");
  }

  function bootNews() {
    ensureNewsToolbar();
    if (document.body && document.body.getAttribute("data-page") === "news") onPage("news");
  }
  function setFilter(p) {
    var o = p || {};
    if (o.clear) { bucketFilter = "all"; newsQuery = ""; }
    if (o.bucket && ["all", "important", "macro", "position", "watch"].indexOf(o.bucket) >= 0) bucketFilter = o.bucket;
    if (o.symbol) newsQuery = String(o.symbol).trim().toUpperCase();
    else if (o.query !== undefined) newsQuery = String(o.query || "").trim();
    renderDeskUiBar();
    repaintFiltered();
    return true;
  }

  function readArticleByIndex(idx, opts) {
    var list = filterItems(allItems);
    var n = Math.max(1, Number(idx || 1)) - 1;
    var item = list[n];
    if (!item) return false;
    var body = typeof document !== "undefined" && document.getElementById ? document.getElementById("news-body") : null;
    if (body && body.querySelectorAll) {
      var cards = body.querySelectorAll(".news-item, article");
      if (cards[n] && typeof cards[n].scrollIntoView === "function") {
        cards[n].scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    }
    if (opts && opts.speak && window.DeskNewsAlerts && typeof window.DeskNewsAlerts.speakFull === "function") {
      var spkText = buildNewsSpeech(item, "");
      if (spkText) window.DeskNewsAlerts.speakFull(spkText);
    }
    return true;
  }

  window.NewsPage = { onPage: onPage, render: render, ensureNewsToolbar: ensureNewsToolbar, setFilter: setFilter, readArticleByIndex: readArticleByIndex };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bootNews);
  else bootNews();
})();
