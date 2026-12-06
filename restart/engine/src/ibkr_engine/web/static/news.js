/* 新闻页。只读列表：时间倒序，点行展开摘要和分析。不写说明。 */
(function () {
  var loading = false;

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

  function tags(buckets) {
    var labels = { position: "持仓", watch: "关注", pick: "选股" };
    var out = [];
    var order = ["position", "watch", "pick"];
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

  function render(items, emptyText) {
    var body = document.getElementById("news-body");
    if (!body) return;
    while (body.firstChild) body.removeChild(body.firstChild);
    if (!items || !items.length) {
      var empty = document.createElement("tr");
      empty.className = "empty-row";
      empty.setAttribute("data-empty", "1");
      var td = document.createElement("td");
      td.colSpan = 4;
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
      var row = document.createElement("tr");
      row.className = "news-row" + (important ? " news-important" : "");
      row.setAttribute("data-news-row", "1");
      row.tabIndex = 0;
      var mark = tags(item.buckets);
      var titleText = item.title_zh || item.title || "—";
      var translated = !!(item.title_zh || item.summary_zh);
      var summaryText = item.summary_zh || (translated ? "" : (item.summary || ""));
      var showEn = translated && ((item.title && item.title !== item.title_zh) || (item.summary && item.summary !== item.summary_zh));
      var hasDetail = !!(summaryText || showEn || (analysis && analysis.conclusion) || item.url);
      if (hasDetail) row.setAttribute("aria-expanded", "false");
      row.appendChild(cell(formatTime(item.published_at), "news-time mono"));
      row.appendChild(cell(item.source || "—", "news-source"));
      row.appendChild(cell(titleText, "news-title"));
      row.appendChild(cell(mark.join(" ") || "—", "news-tags"));
      body.appendChild(row);
      if (!hasDetail) continue;
      var detail = document.createElement("tr");
      detail.className = "news-detail-row";
      detail.hidden = true;
      var box = document.createElement("td");
      box.colSpan = 4;
      if (analysis && (analysis.stance_zh || analysis.conclusion)) {
        var stance = document.createElement("p");
        stance.className = "news-stance";
        if (analysis.stance_zh) {
          stance.appendChild(document.createTextNode(String(analysis.stance_zh)));
        }
        var syms = analysis.symbols || [];
        for (var si = 0; si < syms.length; si++) {
          var s = String(syms[si] || "").trim().toUpperCase();
          if (!s) continue;
          if (stance.childNodes.length) stance.appendChild(document.createTextNode(" "));
          var a = document.createElement("a");
          a.className = "an-link";
          a.href = "#stock/" + encodeURIComponent(s);
          a.setAttribute("data-open-stock", s);
          a.textContent = s;
          stance.appendChild(a);
        }
        box.appendChild(stance);
        if (analysis.conclusion) {
          var conclusion = document.createElement("p");
          conclusion.className = "news-conclusion";
          conclusion.textContent = analysis.conclusion;
          box.appendChild(conclusion);
        }
      }
      if (summaryText) {
        var summary = document.createElement("p");
        summary.className = "news-summary";
        summary.textContent = summaryText;
        box.appendChild(summary);
      }
      if (showEn) {
        var enBtn = document.createElement("button");
        enBtn.type = "button";
        enBtn.className = "btn news-en-toggle";
        enBtn.textContent = "英文";
        box.appendChild(enBtn);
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
      if (item.url && /^https?:\/\//i.test(item.url)) {
        var linkp = document.createElement("p");
        var link = document.createElement("a");
        link.href = item.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = "原文";
        linkp.appendChild(link);
        box.appendChild(linkp);
      }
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
          render([], data.error || "暂无新闻");
          return;
        }
        render(storeNews(data.items || []), "暂无新闻");
      })
      .catch(function () {
        render([], "暂无新闻");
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

  var body = document.getElementById("news-body");
  if (body) {
    body.addEventListener("click", function (event) {
      var enBtn = event.target && event.target.closest ? event.target.closest(".news-en-toggle") : null;
      if (enBtn) {
        event.preventDefault();
        event.stopPropagation();
        var box = enBtn.parentNode;
        var block = box && box.querySelector ? box.querySelector(".news-en") : null;
        if (block) block.hidden = !block.hidden;
        return;
      }
      if (event.target && event.target.closest && event.target.closest("a")) return;
      var row = event.target && event.target.closest ? event.target.closest("tr.news-row") : null;
      if (row) toggle(row);
    });
    body.addEventListener("keydown", function (event) {
      if (event.key !== "Enter" && event.key !== " ") return;
      var row = event.target && event.target.closest ? event.target.closest("tr.news-row") : null;
      if (!row) return;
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
    armNews();
    load(false);
  }

  window.NewsPage = { onPage: onPage, render: render };

  if (document.body && document.body.getAttribute("data-page") === "news") onPage("news");
})();
