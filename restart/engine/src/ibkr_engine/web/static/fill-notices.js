/* 右上角消息。铃铛和列表面板是消息中心；新消息另起固定在视口右上角的一条条提示。
   所有右上角悬浮提示统一约 5 秒后自动收起（鼠标悬停在气泡上时暂停计时，移开继续）。
   自动收起或手动关掉提示均不标已读，消息中心列表与未读角标完整保留。不发声音，不申请系统通知。 */
(function (global) {
  "use strict";

  var TOAST_MAX = 3;
  var TOAST_GAP = 8;
  var TOAST_TOP = 12;
  var TOAST_EDGE_PAD = 8;
  var TOAST_AUTO_MS = 5000;
  var TOAST_NEWS_S_MS = 10000;

  var seeded = false;
  var known = {};
  var openIds = {};
  var queue = [];
  var timers = {};
  var remainMs = {};
  var startedAt = {};
  var hoveredId = "";
  var lastVisible = [];
  var lastById = {};
  var lastNotices = [];
  var activeTab = "all";
  var panelOpen = false;
  var lastRenderFp = "";
  var expandedNews = {};
  var articleCache = {};
  var loadingArticles = {};
  var analyzingNews = {};
  var aiNotes = {};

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
    if (!n) return false;
    return false;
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

  function isFillNotice(n) {
    return !n || !n.kind || n.kind === "fill";
  }

  function isNewsNotice(n) {
    return !!(n && n.kind === "news");
  }

  function toastDurationMs(n) {
    if (isNewsNotice(n) && String(n.tier || "") === "S") return TOAST_NEWS_S_MS;
    return TOAST_AUTO_MS;
  }

  function newsStanceMeta(n) {
    var st = String((n && n.stance) || "neutral").toLowerCase();
    if (st === "bullish" || (n && (n.stance_label === "利多" || n.stance_zh === "利好"))) {
      return { cls: "is-bull", label: "利多" };
    }
    if (st === "bearish" || (n && (n.stance_label === "利空" || n.stance_zh === "利空"))) {
      return { cls: "is-bear", label: "利空" };
    }
    return { cls: "is-neutral", label: "中性" };
  }

  function newsViaBadge(n) {
    if (!n) return "";
    if (String(n.ai_stage || "") === "pending") return '<span class="fn-via is-pending">AI分析中…</span>';
    if (String(n.via || "") === "llm") return '<span class="fn-via is-ai">AI解读</span>';
    return '<span class="fn-via">规则</span>';
  }

  /* 新闻什么时候发的，按顶栏第二个时钟的时区；不是今天的带上日期，秒数和美东时间放提示里 */
  function newsTime(n) {
    var at = new Date(n.published_at || ""), el = document.getElementById("top-clocks");
    if (isNaN(at)) return "";
    var get = function (k) { return (el && el.getAttribute && el.getAttribute(k)) || ""; }, tz = get("data-local-tz") || "Asia/Hong_Kong";
    var show = function (d, zone) { return d.toLocaleString("sv-SE", { timeZone: zone }); };
    var text = show(at, tz), today = text.slice(0, 10) === show(new Date(), tz).slice(0, 10);
    return ' <span class="fn-via" title="' + esc(text + " " + (get("data-local-label") || "香港") + " / " + show(at, "America/New_York") + " 美东") + '">' + esc((today ? "" : text.slice(5, 10) + " ") + text.slice(11, 16)) + "</span>";
  }

  function noticeMetaTag(n) {
    if (isFillNotice(n)) return { cls: "is-fill", label: "成交" };
    if (isNewsNotice(n)) {
      var tier = String(n.tier || "A");
      var dim = String(n.dimension || "");
      if (tier === "S") {
        var lbl = dim === "macro" ? "S级 · 宏观突发" : (dim === "open_order" ? "S级 · 挂单预警" : "S级 · 持仓突发");
        return { cls: "is-pinned is-news-s", label: lbl };
      }
      var albl = dim === "macro" ? "A级 · 宏观动态" : "A级 · 市场催化";
      return { cls: "is-hint is-news-a", label: albl };
    }
    var kind = String(n.kind || "");
    if (n.pinned || n.severe || kind === "severe" || kind === "error") {
      return { cls: "is-pinned", label: "重要告警" };
    }
    if (n.hint || kind === "hint" || kind === "info" || kind === "reminder") {
      return { cls: "is-hint", label: "系统提示" };
    }
    return { cls: "is-alarm", label: "风险提醒" };
  }

  function filteredNotices(notices) {
    var list = notices || [];
    if (activeTab === "fill") return list.filter(isFillNotice);
    if (activeTab === "news") return list.filter(isNewsNotice);
    if (activeTab === "system") return list.filter(function (n) { return !isFillNotice(n) && !isNewsNotice(n); });
    return list;
  }

  function renderTabs(notices) {
    var host = $("fill-notices-tabs");
    if (!host) return;
    var all = notices || [];
    var fills = all.filter(isFillNotice).length;
    var newsCnt = all.filter(isNewsNotice).length;
    var sys = all.length - fills - newsCnt;
    var defs = [
      ["all", "全部", all.length],
      ["fill", "成交", fills],
      ["news", "新闻", newsCnt],
      ["system", "风控与系统", sys],
    ].filter(function (d) { return d[0] !== "news" || !global.featureOn || global.featureOn("news"); });
    host.innerHTML = defs
      .map(function (d) {
        var on = activeTab === d[0] ? " is-on" : "";
        return (
          '<button type="button" class="fn-tab' +
          on +
          '" data-fn-tab="' +
          d[0] +
          '">' +
          d[1] +
          (d[2] > 0 ? ' <span class="fn-tab-cnt">' + d[2] + "</span>" : "") +
          "</button>"
        );
      })
      .join("");
  }

  function buildFullSpeechScript(n, fullText) {
    var st = newsStanceMeta(n);
    var title = String((n && (n.title_zh || n.title)) || "").trim();
    var reason = String((n && (n.reason || n.conclusion)) || "").trim();
    var body = String(fullText || (n && (n.summary_zh || n.summary)) || "").trim();
    var parts = [st.label + "：" + title];
    if (reason) parts.push("判断理由：" + reason);
    if (body && body !== title) parts.push("正文：" + body);
    return parts.join("。");
  }

  function fetchNewsArticle(key, cb) {
    if (!key) { cb(null); return; }
    if (articleCache[key]) { cb(articleCache[key]); return; }
    var fetchFn = global.fetch;
    if (!fetchFn) { cb(null); return; }
    loadingArticles[key] = 1;
    fetchFn("/api/news/article?key=" + encodeURIComponent(key), {
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    })
      .then(function (r) { return r && r.ok ? r.json() : null; })
      .then(function (data) {
        delete loadingArticles[key];
        if (data && data.ok && data.full_available) articleCache[key] = data;
        cb(data && data.ok ? data : null);
      })
      .catch(function () {
        delete loadingArticles[key];
        cb(null);
      });
  }

  function triggerNewsAiAnalyze(key, btnEl) {
    var fetchFn = global.fetch;
    if (!key || !fetchFn || analyzingNews[key]) return;
    analyzingNews[key] = 1;
    delete aiNotes[key];
    if (btnEl) {
      btnEl.disabled = true;
      btnEl.textContent = "⏳ AI分析中…";
    }
    var done = function (note) {
      delete analyzingNews[key];
      if (note) aiNotes[key] = note;
      lastRenderFp = "";
      renderList(lastNotices);
    };
    var tok = (global.DeskCore && global.DeskCore.csrfToken && global.DeskCore.csrfToken()) || "";
    var hdrs = { Accept: "application/json", "Content-Type": "application/json" };
    if (tok) hdrs["X-CSRF-Token"] = tok;
    fetchFn("/api/news/analyze", {
      method: "POST",
      credentials: "same-origin",
      headers: hdrs,
      body: JSON.stringify({ key: key }),
    })
      .then(function (r) { return r.json().catch(function () { return null; }); })
      .then(function (data) {
        if (data && data.ok && data.analysis) {
          for (var i = 0; i < lastNotices.length; i++) {
            var n = lastNotices[i];
            if (n && (String(n.id || "") === key || String(n.item_key || "") === key)) {
              n.stance = data.analysis.stance || n.stance;
              n.stance_zh = data.analysis.stance_zh || n.stance_zh;
              n.stance_label = data.analysis.stance_label || n.stance_label;
              n.reason = data.analysis.reason || data.analysis.conclusion || n.reason;
              n.conclusion = n.reason;
              n.via = data.analysis.via || "llm";
              n.ai_stage = "done";
              n.analysis_rev = Number(n.analysis_rev || 1) + 1;
            }
          }
          if (data.content_zh) {
            articleCache[key] = { ok: true, content_zh: data.content_zh, full_available: !!data.full_available };
          }
          done(data.ai_note ? (data.analysis.via === "llm" ? "AI 解读失败：" : "改用规则：") + data.ai_note : "");
          return;
        }
        done("AI 解读失败" + (data && data.error ? "：" + data.error : ""));
      })
      .catch(function () { done("AI 解读失败：没连上"); });
  }

  function line(n, opts) {
    var compact = !!(opts && opts.compact);
    if (isNewsNotice(n)) {
      var syms = Array.isArray(n.symbols) ? n.symbols : [];
      var symHtml = syms
        .slice(0, 3)
        .map(function (s) {
          var clean = String(s || "").trim().toUpperCase();
          return clean ? '<span class="fn-sym" data-fn-sym="' + esc(clean) + '">' + esc(clean) + "</span>" : "";
        })
        .join(" ");
      var titleRaw = String(n.title_zh || n.title || "");
      var title = esc(titleRaw);
      var sumRaw = String(n.summary_zh || n.summary || "").trim();
      var showSum = !compact && sumRaw && sumRaw !== titleRaw;
      var sumHtml = showSum ? '<p class="fn-news-summary">摘要：' + esc(sumRaw) + "</p>" : "";
      var reasonRaw = String(n.reason || n.conclusion || "").trim();
      var reasonHtml = reasonRaw ? '<p class="fn-news-reason"><strong>理由：</strong>' + esc(reasonRaw) + "</p>" : "";
      var nid = String(n.id || "");
      var artKey = nid || String(n.item_key || "");
      var isExp = !compact && !!expandedNews[nid];
      var fullHtml = "";
      if (isExp) {
        var cached = articleCache[artKey] || articleCache[nid];
        var hasRealFull = !!(cached && cached.full_available);
        var fullTitle = hasRealFull ? "完整全文" : (loadingArticles[artKey] ? "正在加载正文…" : "当前仅含摘要（源站未开放全文）");
        var bodyTxt = cached ? String(cached.content_zh || cached.content || sumRaw || titleRaw) : (loadingArticles[artKey] ? "正在加载完整全文…" : (sumRaw || titleRaw));
        var urlLink = (n.url && /^https?:\/\//i.test(n.url))
          ? ' <a class="fn-ext-link" href="' + esc(n.url) + '" target="_blank" rel="noopener noreferrer">源网页 ↗</a>'
          : "";
        fullHtml = '<div class="fn-news-full"><div class="fn-news-full-hd"><span>' + fullTitle + "</span>" + urlLink + '</div><div class="fn-news-full-body">' + esc(bodyTxt) + "</div></div>";
      }
      var srcTier = n.source_tier === "paid" ? "付费实时" : "免费实时";
      var foldTxt = Number(n.fold_count || 1) > 1 ? " · 合并" + Number(n.fold_count) + "源" : "";
      var meta = esc(srcTier) + " · " + esc(n.source || "") + foldTxt;
      var expBtn = !compact
        ? ' <button type="button" class="btn fn-news-exp" data-news-expand="' + esc(nid) + '" data-news-key="' + esc(artKey) + '">' + (isExp ? "收起全文" : "展开全文") + "</button>"
        : "";
      var aiBtn = (!compact && (!global.featureOn || global.featureOn("ai")) && String(n.via || "") !== "llm" && String(n.ai_stage || "") !== "pending")
        ? ' <button type="button" class="btn fn-news-ai" data-news-ai="' + esc(artKey) + '">✨ AI解读</button>'
        : "";
      return (
        '<p class="fn-news-title">' +
        (symHtml ? symHtml + " " : "") +
        title +
        "</p>" +
        sumHtml +
        reasonHtml +
        fullHtml +
        '<p class="fill-notices-meta fn-news-bar"><span class="fn-news-src">' +
        meta +
        "</span><span class=\"fn-news-btns\">" +
        expBtn +
        ((!global.featureOn || global.featureOn("voice")) ? ' <button type="button" class="btn fn-news-spk" data-news-speak-id="' +
        esc(nid) +
        '" data-news-key="' +
        esc(artKey) +
        '" data-tts-idle-label="🔈 朗读全文">🔈 朗读全文</button>' : "") +
        aiBtn +
        "</span></p>" +
        (!compact && aiNotes[artKey] ? '<p class="fn-news-reason">' + esc(aiNotes[artKey]) + "</p>" : "")
      );
    }
    if (n && n.kind && n.kind !== "fill") {
      return "<p>" + esc(n.text || n.message || "") + "</p>";
    }
    var meta = esc(n.time_hkt || "") + " 香港";
    if (n.source_zh) meta += " · " + esc(n.source_zh);
    var fee = "";
    if (n.commission != null && n.commission !== "") {
      var curCode = String(n.currency || "").trim().toUpperCase();
      var rawComm = String(n.commission_text || n.commission).replace(/^\$/, "");
      if (curCode === "USD") {
        fee = '<p class="fill-notices-meta">佣金 $' + esc(rawComm) + "</p>";
      } else {
        fee = '<p class="fill-notices-meta">佣金 ' + esc(rawComm);
        if (n.currency) fee += " " + esc(n.currency);
        fee += "</p>";
      }
    }
    var sym = String(n.symbol || "").trim();
    var symHtml = sym
      ? '<span class="fn-sym" data-fn-sym="' + esc(sym) + '">' + esc(sym) + "</span>"
      : "";
    return (
      "<p>" +
      symHtml +
      " " +
      esc(n.side_zh || n.side) +
      " " +
      esc(n.qty_text || n.qty) +
      " @ " +
      esc(n.price_text || n.price) +
      '</p><p class="fill-notices-meta">' +
      meta +
      "</p>" +
      fee
    );
  }

  function renderList(notices) {
    var list = $("fill-notices-list");
    if (!list) return;
    var shown = filteredNotices(notices);
    if (!shown.length) {
      list.innerHTML = '<li class="fill-notices-empty">还没有消息</li>';
      return;
    }
    list.innerHTML = shown
      .map(function (n) {
        var tag = noticeMetaTag(n);
        var cls = tag.cls;
        var extraBadges = "";
        if (isNewsNotice(n)) {
          var st = newsStanceMeta(n);
          extraBadges = ' <span class="fn-stance ' + st.cls + '">' + st.label + "</span> " + newsViaBadge(n) + newsTime(n);
        }
        return (
          '<li data-notice-id="' +
          esc(n.id) +
          '" data-read="' +
          (n.read ? "1" : "0") +
          (cls ? '" class="' + cls : "") +
          '"><div class="fn-item-top"><span class="fn-tag-grp"><span class="fn-tag">' +
          tag.label +
          "</span>" +
          extraBadges +
          "</span></div>" +
          line(n, { compact: false }) +
          '<p class="fill-notices-item-actions">' +
          (global.DeskUI && String(n.id).indexOf("alarm:order-desk:unsure:") === 0 ? global.DeskUI.button({ label: "处理", attr: 'data-unsure-open="1"' }) : "") +
          '<button type="button" class="btn" data-notice-read="' +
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
    var tag = noticeMetaTag(n);
    if (tag && tag.cls) cls += " " + tag.cls;
    return cls;
  }

  function paint(pop, ids, byId) {
    if (!ids.length) {
      pop.hidden = true;
      pop.innerHTML = "";
      return;
    }
    pop.hidden = false;
    var bar =
      ids.length >= 2
        ? '<div class="fn-pop-bar"><span class="fn-pop-cnt">' +
          ids.length +
          ' 条新消息</span><button type="button" class="btn fn-collapse-all" data-toasts-collapse="1">全部收起</button></div>'
        : "";
    pop.innerHTML =
      bar +
      ids
        .map(function (id) {
          var n = byId[id];
          if (!n) return "";
          var sticky = isSticky(n);
          var tag = noticeMetaTag(n);
          var stanceHtml = "";
          if (isNewsNotice(n)) {
            var st = newsStanceMeta(n);
            stanceHtml = ' <span class="fn-stance ' + st.cls + '">' + st.label + "</span> " + newsViaBadge(n) + newsTime(n);
          }
          return (
            '<div class="' +
            toastClass(n) +
            '" data-bubble-id="' +
            esc(id) +
            '" data-sticky="' +
            (sticky ? "1" : "0") +
            '"><div class="fn-card-top"><span class="fn-tag-grp"><span class="fn-tag">' +
            tag.label +
            "</span>" +
            stanceHtml +
            '</span><button type="button" class="btn fn-x" data-notice-close="' +
            esc(id) +
            '">关闭</button></div><div class="fill-notices-toast-body" data-toast-body="1">' +
            line(n, { compact: true }) +
            "</div></div>"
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
    var now = Date.now();
    lastVisible = (visible || []).slice();
    lastVisible.forEach(function (id) {
      show[id] = 1;
    });
    if (hoveredId && !show[hoveredId]) hoveredId = "";
    Object.keys(timers).forEach(function (id) {
      if (!show[id] || !byId[id] || isSticky(byId[id])) {
        global.clearTimeout(timers[id]);
        delete timers[id];
        delete remainMs[id];
        delete startedAt[id];
      }
    });
    Object.keys(remainMs).forEach(function (id) {
      if (!show[id] || !byId[id]) {
        delete remainMs[id];
        delete startedAt[id];
      }
    });
    lastVisible.forEach(function (id) {
      var n = byId[id];
      if (!n || isSticky(n)) return;
      if (id === hoveredId) {
        if (timers[id]) {
          global.clearTimeout(timers[id]);
          delete timers[id];
          var elapsed = Math.max(0, now - (startedAt[id] || now));
          var base = remainMs[id] != null ? remainMs[id] : toastDurationMs(n);
          remainMs[id] = Math.max(600, base - elapsed);
          delete startedAt[id];
        } else if (remainMs[id] == null) {
          remainMs[id] = toastDurationMs(n);
        }
        return;
      }
      if (timers[id]) return;
      var ms = remainMs[id] != null ? remainMs[id] : toastDurationMs(n);
      remainMs[id] = ms;
      startedAt[id] = now;
      timers[id] = global.setTimeout(function () {
        delete timers[id];
        delete remainMs[id];
        delete startedAt[id];
        dismissToast(id);
      }, ms);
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
    delete remainMs[id];
    delete startedAt[id];
    if (hoveredId === id) hoveredId = "";
    renderBubbles(lastById);
  }

  function setPanel(open) {
    panelOpen = open;
    var panel = $("fill-notices-panel");
    var bell = $("fill-notices-bell");
    var pop = $("fill-notices-pop");
    if (panel) panel.hidden = !open;
    if (bell) bell.setAttribute("aria-expanded", open ? "true" : "false");
    if (pop && pop.classList && pop.classList.toggle) pop.classList.toggle("is-panel-open", !!open);
    if (typeof window !== "undefined" && window.DeskCore) {
      if (open && window.DeskCore.pushEsc) {
        window.DeskCore.pushEsc("fill-notices", function () { setPanel(false); });
      } else if (!open && window.DeskCore.popEsc) {
        window.DeskCore.popEsc("fill-notices");
      }
    }
  }

  function rawNotices(snap) {
    var base = ((snap && (snap.messages || snap.fill_notices)) || []).slice();
    var newsList = (snap && snap.news_alerts && Array.isArray(snap.news_alerts.alerts)) ? snap.news_alerts.alerts : [];
    return newsList.concat(base);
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

  function snapshotFp(notices, unread) {
    var u = unread == null ? "" : String(unread);
    var head = activeTab + "|" + u + "|" + notices.length;
    var items = notices.map(function (n) {
      if (!n) return "";
      return (
        String(n.id || "") +
        ":" +
        (n.read ? "1" : "0") +
        ":" +
        (n.pinned ? "1" : "0") +
        ":" +
        String(n.kind || "") +
        ":" +
        String(n.stance || "") +
        ":" +
        String(n.ai_stage || "") +
        ":" +
        String(n.analysis_rev || "") +
        ":" +
        String(n.fold_count || "")
      );
    }).join(",");
    return head + "|" + items;
  }

  function onSnapshot(snap) {
    if (!root() || !snap) return;
    var incoming = rawNotices(snap);
    var notices = noticeList(snap);
    var byId = {};
    incoming.forEach(function (n) {
      if (n && n.id != null) byId[String(n.id)] = n;
    });
    var unread = snap.message_unread;
    if (unread == null) unread = snap.fill_notice_unread;
    var fp = snapshotFp(notices, unread);
    lastNotices = notices;
    if (fp !== lastRenderFp) {
      lastRenderFp = fp;
      renderTabs(notices);
      renderList(notices);
      renderPin(notices);
      renderBadge(unread);
    }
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
          var allowPopup = !isNewsNotice(n) || !(global.DeskNewsAlerts && typeof global.DeskNewsAlerts.isPopupEnabled === "function" && !global.DeskNewsAlerts.isPopupEnabled());
          if (allowPopup && !openIds[id]) {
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

  /* 说不清发没发的单：直接撤，或者去盈透核对过后标成已处理 */
  function openUnsure() {
    var U = global.DeskUI, api = global.DeskCore.apiJson, no = 'data-unsure-close="1" data-ai-exempt="pure-visual"';
    var el = document.createElement("div"), rows = [];
    function close() { el.remove(); global.DeskCore.popEsc("order-unsure"); }
    function load() {
      api("/api/order-desk/unsure").then(function (r) {
        if (!r.ok) global.DeskCore.toast(r.message || r.error, "warn");
        rows = r.rows || [];
        if (!rows.length) return close();
        el.innerHTML = U.modal({ title: "说不清的单", maskAttr: 'data-unsure-mask="1"', closeAttr: no,
          bodyHtml: rows.map(function (x, i) {
            return '<div class="unsure-row">' + (i + 1) + ". " + esc((x.side === "SELL" ? "卖 " : "买 ") + x.symbol + " " + x.qty + " 股 @ " + x.price + "（#" + x.order_id + "）") + " " +
              U.button({ label: "撤单", attr: 'data-unsure="cancel" data-tip="按单号直接撤" data-i="' + i + '" data-ai-exempt="destructive"' }) + " " +
              U.button({ label: "已处理", attr: 'data-unsure="done" data-tip="先去盈透里看过再点，之后不再提醒" data-i="' + i + '" data-ai-exempt="destructive"' }) + "</div>";
          }).join("") });
      });
    }
    el.addEventListener("click", function (ev) {
      if (ev.target.hasAttribute("data-unsure-mask") || ev.target.closest("[data-unsure-close]")) return close();
      var b = ev.target.closest("[data-unsure]");
      if (!b) return;
      var x = rows[Number(b.getAttribute("data-i"))], how = b.getAttribute("data-unsure");
      U.confirm({ title: how === "cancel" ? "撤单" : "已处理", okLabel: "确认", warn: true,
        bodyHtml: esc(x.symbol + " #" + x.order_id) + (how === "cancel" ? "" : "，盈透里已核对"),
        onOk: function () {
          api("/api/order-desk/unsure", { method: "POST", json: { cmd_id: x.cmd_id, idx: x.idx, how: how } }).then(function (r) {
            global.DeskCore.toast(r.message || r.error, r.ok ? "ok" : "warn");
            load();
          });
        } });
    });
    document.body.appendChild(el);
    global.DeskCore.pushEsc("order-unsure", close);
    load();
  }

  function post(path, id) {
    var fetchFn = global.fetch;
    if (!fetchFn) return;
    var tok = (global.DeskCore && global.DeskCore.csrfToken && global.DeskCore.csrfToken()) || "";
    var hdrs = { Accept: "application/json", "Content-Type": "application/json" };
    if (tok) hdrs["X-CSRF-Token"] = tok;
    fetchFn(path, {
      method: "POST",
      credentials: "same-origin",
      headers: hdrs,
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
        onSnapshot({
          messages: data.notices || [],
          message_unread: data.unread || 0,
          news_alerts: data.news_alerts,
        });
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
      if (target.closest("[data-unsure-open]")) return openUnsure();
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
        hoveredId = "";
        remainMs = {};
        startedAt = {};
        Object.keys(timers).forEach(function (id) {
          global.clearTimeout(timers[id]);
          delete timers[id];
        });
        post("/api/fill-notices/clear");
        return;
      }
      if (target.closest("[data-toasts-collapse]")) {
        openIds = {};
        queue = [];
        hoveredId = "";
        remainMs = {};
        startedAt = {};
        Object.keys(timers).forEach(function (id) {
          global.clearTimeout(timers[id]);
          delete timers[id];
        });
        renderBubbles(lastById);
        return;
      }
      var tabBtn = target.closest("[data-fn-tab]");
      if (tabBtn) {
        var nextTab = tabBtn.getAttribute("data-fn-tab") || "all";
        if (nextTab === "all" || nextTab === "fill" || nextTab === "news" || nextTab === "system") {
          activeTab = nextTab;
          lastRenderFp = "";
          renderTabs(lastNotices);
          renderList(lastNotices);
        }
        return;
      }
      var expBtn = target.closest("[data-news-expand]");
      if (expBtn) {
        event.stopPropagation();
        var eid = expBtn.getAttribute("data-news-expand") || "";
        var ekey = expBtn.getAttribute("data-news-key") || eid;
        if (expandedNews[eid]) {
          delete expandedNews[eid];
          renderList(lastNotices);
          return;
        }
        expandedNews[eid] = 1;
        renderList(lastNotices);
        if (!articleCache[ekey]) {
          fetchNewsArticle(ekey, function () {
            renderList(lastNotices);
          });
        }
        return;
      }
      var aiBtn = target.closest("[data-news-ai]");
      if (aiBtn) {
        event.stopPropagation();
        triggerNewsAiAnalyze(aiBtn.getAttribute("data-news-ai") || "", aiBtn);
        return;
      }
      var spkBtn = target.closest("[data-news-speak-id], [data-news-speak]");
      if (spkBtn) {
        event.stopPropagation();
        if (global.DeskAITts && typeof global.DeskAITts.isActiveBtn === "function" && global.DeskAITts.isActiveBtn(spkBtn) && global.DeskAITts.isPlaying()) {
          global.DeskAITts.stop();
          return;
        }
        var spkId = spkBtn.getAttribute("data-news-speak-id") || "";
        var spkKey = spkBtn.getAttribute("data-news-key") || spkId;
        var found = null;
        for (var fi = 0; fi < lastNotices.length; fi++) {
          if (lastNotices[fi] && String(lastNotices[fi].id || "") === spkId) {
            found = lastNotices[fi];
            break;
          }
        }
        if (found) {
          var speakNow = function (art) {
            var fullTxt = (art && art.full_available) ? String(art.content_zh || art.content || "") : "";
            var script = buildFullSpeechScript(found, fullTxt);
            if (global.DeskNewsAlerts && typeof global.DeskNewsAlerts.speakFull === "function") {
              global.DeskNewsAlerts.speakFull(script, spkBtn);
            } else if (global.DeskAITts && typeof global.DeskAITts.speak === "function") {
              global.DeskAITts.speak(script, { btn: spkBtn, provider: "auto", full: true, idleLabel: "🔈 朗读全文" });
            }
          };
          if (articleCache[spkKey]) {
            speakNow(articleCache[spkKey]);
          } else if (found.has_full_content && global.fetch) {
            spkBtn.textContent = "⏳ 拉取全文…";
            fetchNewsArticle(spkKey, function (art) {
              speakNow(art);
            });
          } else {
            speakNow(null);
          }
          return;
        }
        var spkTxt = spkBtn.getAttribute("data-news-speak") || "";
        if (global.DeskNewsAlerts && typeof global.DeskNewsAlerts.speakFull === "function") {
          global.DeskNewsAlerts.speakFull(spkTxt, spkBtn);
        } else if (global.DeskAITts && typeof global.DeskAITts.speak === "function") {
          global.DeskAITts.speak(spkTxt, { btn: spkBtn, provider: "auto", full: true, idleLabel: "🔈 朗读全文" });
        }
        return;
      }
      var symJump = target.closest("[data-fn-sym]");
      if (symJump) {
        var sym = String(symJump.getAttribute("data-fn-sym") || "").trim().toUpperCase();
        if (sym) {
          setPanel(false);
          if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.openStock) {
            window.DeskCore.openStock(sym);
          } else if (global.location) {
            global.location.hash = "#stock/" + encodeURIComponent(sym);
          }
          return;
        }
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
    global.document.addEventListener("mouseover", function (event) {
      var target = event && event.target;
      if (!target || !target.closest) return;
      var bub = target.closest("[data-bubble-id]");
      var bid = bub && bub.getAttribute ? String(bub.getAttribute("data-bubble-id") || "") : "";
      if (bid && bid !== hoveredId) {
        hoveredId = bid;
        syncTimers(lastVisible, lastById);
      }
    });
    global.document.addEventListener("mouseout", function (event) {
      if (!hoveredId) return;
      var rel = event && event.relatedTarget;
      var nextBub = rel && rel.closest ? rel.closest("[data-bubble-id]") : null;
      var nextBid = nextBub && nextBub.getAttribute ? String(nextBub.getAttribute("data-bubble-id") || "") : "";
      if (nextBid !== hoveredId) {
        hoveredId = nextBid;
        syncTimers(lastVisible, lastById);
      }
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
        onSnapshot({
          messages: data.notices || [],
          message_unread: data.unread || 0,
          news_alerts: data.news_alerts,
        });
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
    setPanel: setPanel,
    isPanelOpen: function () { return !!panelOpen; },
    TOAST_MAX: TOAST_MAX,
    TOAST_AUTO_MS: TOAST_AUTO_MS,
  };
})(typeof window !== "undefined" ? window : globalThis);
