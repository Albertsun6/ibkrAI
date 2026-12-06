(function () {
  const PAGES = [
    "overview",
    "positions",
    "orders",
    "fills",
    "drafts",
    "ai-drafts",
    "risk",
    "pacing",
    "returns",
    "reports",
    "news",
    "picks",
    "follow",
    "status",
    "help",
  ];
  // 只走 hash 路由、不在顶部导航里的页：个股详情 #stock/代码（#52）、峰哥关注 #watch（#62）、草稿打开路由 #place?draft=。
  const ROUTE_ONLY = ["stock", "watch", "place"];
  const STORE = "ibkr-panel-page";
  // #145：次要页收进「更多」。hash 仍是这些 id。挂单草稿和 AI 草稿留在顶栏。
  const MORE_LABEL = {
    reports: "日报",
    returns: "收益曲线",
    risk: "保证金提醒",
    pacing: "出站节奏",
    status: "状态",
    help: "说明",
  };

  function known(id) {
    return PAGES.indexOf(id) >= 0 || ROUTE_ONLY.indexOf(id) >= 0;
  }

  function rawPage() {
    return (location.hash || "").replace(/^#/, "").split(/[?&/]/)[0];
  }

  function pageFromHash() {
    // #stock/AAPL?s=options 也算 stock 页（#52）。#names 旧链接打开说明页的名称对照。
    // #options 旧链接打开持仓页的「期权」分段（#111）。
    const raw = rawPage();
    if (raw === "names") return "help";
    if (raw === "options") return "positions";
    return known(raw) ? raw : "";
  }

  function openLegacyOptions() {
    try {
      localStorage.setItem("ibkr-list-seg:positions", "option");
    } catch (err) {
      /* 分段只在这次跳转里生效 */
    }
    if (window.ListTable && ListTable.setSegment) ListTable.setSegment("option");
  }

  function currentId() {
    return document.body.getAttribute("data-page") || "overview";
  }

  function remember(id) {
    // 详情页要带代码，不记住，免得下次无代码打开。关注页同样不记住。
    if (id === "stock" || id === "watch") return;
    try {
      sessionStorage.setItem(STORE, id);
    } catch (err) {
      /* 隐私模式没有 sessionStorage 时只靠 hash */
    }
  }

  function recalled() {
    try {
      return sessionStorage.getItem(STORE) || "";
    } catch (err) {
      return "";
    }
  }

  function show(id, writeHash) {
    if (rawPage() === "names") {
      location.replace("#help?s=names");
      return;
    }
    if (rawPage() === "options") {
      openLegacyOptions();
      id = "positions";
      if (location.replace) location.replace("#positions");
    }
    if (!known(id)) id = "overview";
    var prev = document.body.getAttribute("data-page") || "";
    document.body.setAttribute("data-page", id);
    if (window.PageLifecycle && prev && prev !== id) window.PageLifecycle.release(prev);
    document.documentElement.setAttribute("data-page", id);
    remember(id);
    var pages = document.querySelectorAll(".page");
    for (var i = 0; i < pages.length; i++) {
      pages[i].classList.toggle("is-active", pages[i].getAttribute("data-page") === id);
    }
    var tabs = document.querySelectorAll(".page-nav a[data-page], #nav-more-panel a[data-page]");
    for (var t = 0; t < tabs.length; t++) {
      var on = tabs[t].getAttribute("data-page") === id;
      tabs[t].classList.toggle("is-active", on);
      if (on) tabs[t].setAttribute("aria-current", "page");
      else tabs[t].removeAttribute("aria-current");
    }
    syncMore(id);
    setMoreOpen(false);
    if (writeHash !== false && pageFromHash() !== id && !(document.body.getAttribute("data-initial-page") === id && !location.hash)) {
      location.hash = id;
    }
    if (window.WatchlistPage && WatchlistPage.onPage) WatchlistPage.onPage(id);
    if (window.NewsPage && NewsPage.onPage) NewsPage.onPage(id);
    if (id === "help") {
      // #help?s=picks 直接跳到说明页对应小节。
      var sect = (location.hash || "").match(/[?&]s=([a-z_]+)/);
      var target = sect ? document.getElementById("help-" + sect[1]) : null;
      if (target && target.scrollIntoView) target.scrollIntoView({ block: "start" });
    }
    var baseTitle = document.body.getAttribute("data-default-title") || "";
    if (id === "stock") {
      if (window.StockDetail && window.StockDetail.title) document.title = window.StockDetail.title();
    } else if (id === "picks") {
      document.title = "选股";
    } else if (id === "watch") {
      document.title = "峰哥关注";
    } else if (id === "follow") {
      document.title = "关注";
    } else if (id === "news") {
      document.title = "新闻";
    } else if (id === "positions") {
      document.title = "持仓";
    } else if (id === "orders") {
      document.title = "挂单";
    } else if (id === "place") {
      document.title = "下单";
    } else if (id === "ai-drafts") {
      document.title = "AI 草稿";
    } else {
      document.title = baseTitle || document.title;
    }
  }

  function initPage() {
    var fromHash = pageFromHash();
    var forced = document.body.getAttribute("data-initial-page") || "";
    /* 新面板默认是选股列表。空 hash 和 #picks 不落到旧的账户概览。 */
    if (document.body.classList.contains("desk-body") && (!fromHash || fromHash === "picks") && (!forced || forced === "picks")) {
      document.body.classList.remove("desk-legacy");
      document.documentElement.setAttribute("data-page", "desk");
      return;
    }
    var id = fromHash || (known(forced) ? forced : "") || recalled();
    if (!known(id)) id = "overview";
    show(id, !fromHash && !forced);
  }

  function rowIsEmpty(tr) {
    return tr.classList.contains("empty-row") || tr.getAttribute("data-empty") === "1";
  }

  function setupTable(table) {
    var size = parseInt(table.getAttribute("data-page-size") || "8", 10);
    if (!(size > 0)) size = 8;
    var body = table.tBodies[0];
    if (!body) return;
    var rows = [];
    for (var i = 0; i < body.rows.length; i++) {
      if (!rowIsEmpty(body.rows[i])) rows.push(body.rows[i]);
    }
    if (table.nextElementSibling && table.nextElementSibling.classList.contains("table-pager")) {
      table.nextElementSibling.remove();
    }
    for (var u = 0; u < body.rows.length; u++) body.rows[u].hidden = false;
    if (rows.length <= size) return;
    var nav = document.createElement("nav");
    nav.className = "table-pager";
    nav.setAttribute("aria-label", "表格翻页");
    nav.innerHTML =
      '<button type="button" class="btn table-prev">上页</button>' +
      '<span class="table-indicator"></span>' +
      '<button type="button" class="btn table-next">下页</button>';
    table.insertAdjacentElement("afterend", nav);
    var page = 0;
    var prev = nav.querySelector(".table-prev");
    var next = nav.querySelector(".table-next");
    var label = nav.querySelector(".table-indicator");
    function render() {
      var pages = Math.ceil(rows.length / size);
      if (page < 0) page = 0;
      if (page > pages - 1) page = pages - 1;
      for (var r = 0; r < rows.length; r++) {
        var on = r >= page * size && r < (page + 1) * size;
        rows[r].hidden = !on;
      }
      label.textContent = page + 1 + " / " + pages + " · " + rows.length + " 行";
      prev.disabled = page <= 0;
      next.disabled = page >= pages - 1;
    }
    prev.addEventListener("click", function () {
      page -= 1;
      render();
    });
    next.addEventListener("click", function () {
      page += 1;
      render();
    });
    render();
  }

  function initTables() {
    var tables = document.querySelectorAll("table.paged-table");
    for (var i = 0; i < tables.length; i++) setupTable(tables[i]);
  }

  function syncMore(id) {
    var btn = document.getElementById("nav-more-btn");
    var label = document.getElementById("nav-more-label");
    if (!btn || !label) return;
    var name = MORE_LABEL[id] || "";
    btn.classList.toggle("is-active", !!name);
    label.textContent = name ? "更多 · " + name : "更多";
  }

  function placeMorePanel() {
    var btn = document.getElementById("nav-more-btn");
    var panel = document.getElementById("nav-more-panel");
    if (!btn || !panel) return;
    var rect = btn.getBoundingClientRect();
    var right = Math.round(window.innerWidth - rect.right);
    if (right < 8) right = 8;
    panel.style.top = Math.round(rect.bottom + 4) + "px";
    panel.style.right = right + "px";
    panel.style.left = "auto";
    var box = panel.getBoundingClientRect();
    if (box.left < 8) {
      panel.style.right = "auto";
      panel.style.left = "8px";
    }
  }

  function setMoreOpen(open) {
    var btn = document.getElementById("nav-more-btn");
    var panel = document.getElementById("nav-more-panel");
    var home = document.getElementById("nav-more");
    if (!btn || !panel || !home) return;
    if (open) {
      if (panel.parentNode !== document.body) document.body.appendChild(panel);
      panel.hidden = false;
      placeMorePanel();
      btn.setAttribute("aria-expanded", "true");
      return;
    }
    panel.hidden = true;
    btn.setAttribute("aria-expanded", "false");
    if (panel.parentNode !== home) home.appendChild(panel);
  }

  document.addEventListener("click", function (e) {
    var target = e.target;
    if (!target || !target.closest) return;
    if (target.closest("#nav-more-btn")) {
      e.preventDefault();
      var btn = document.getElementById("nav-more-btn");
      setMoreOpen(!(btn && btn.getAttribute("aria-expanded") === "true"));
      return;
    }
    var tab = target.closest(".page-nav a[data-page], #nav-more-panel a[data-page]");
    if (tab && tab.getAttribute("data-page")) {
      e.preventDefault();
      show(tab.getAttribute("data-page"));
      return;
    }
    var openBtn = document.getElementById("nav-more-btn");
    if (openBtn && openBtn.getAttribute("aria-expanded") === "true" && !target.closest("#nav-more-panel")) {
      setMoreOpen(false);
    }
  });

  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    var btn = document.getElementById("nav-more-btn");
    if (btn && btn.getAttribute("aria-expanded") === "true") setMoreOpen(false);
  });

  window.addEventListener("resize", function () {
    var btn = document.getElementById("nav-more-btn");
    if (btn && btn.getAttribute("aria-expanded") === "true") placeMorePanel();
  });

  document.addEventListener(
    "scroll",
    function () {
      var btn = document.getElementById("nav-more-btn");
      if (btn && btn.getAttribute("aria-expanded") === "true") placeMorePanel();
    },
    true
  );

  // 整页「上一页 / 页码 / 下一页」和左右方向键翻页已去掉（峰哥 2026-10-04 20:11）。
  // 切页只走顶部导航和 hash 路由；方向键留给表格横向滚动。

  window.addEventListener("hashchange", function () {
    show(pageFromHash() || "overview", false);
  });

  document.addEventListener("submit", function () {
    remember(currentId());
  });

  var dialog = document.getElementById("confirm-dialog");
  var confirmForm = document.getElementById("confirm-form");
  function readCsrfToken() {
    var meta = document.querySelector ? document.querySelector('meta[name="ibkr-csrf"]') : null;
    return meta && meta.getAttribute ? String(meta.getAttribute("content") || "").trim() : "";
  }
  function syncCsrfInput(form) {
    if (!form) return;
    var tok = readCsrfToken();
    var inp = form.querySelector("[name=csrf_token]");
    if (!inp && document.createElement) {
      inp = document.createElement("input");
      inp.type = "hidden";
      inp.name = "csrf_token";
      form.appendChild(inp);
    }
    if (inp) inp.value = tok;
  }
  function fillConfirmToken(form, draftId, action, limitPrice) {
    var field = form.querySelector("[name=confirm_token]");
    var button = form.querySelector("[type=submit]");
    if (field) field.value = "";
    if (button) button.disabled = true;
    var query = "?action=" + encodeURIComponent(action || "submit");
    if (action === "amend") query += "&limit_price=" + encodeURIComponent(limitPrice || "");
    return fetch("/actions/confirm-token/" + encodeURIComponent(draftId) + query, {
      headers: { Accept: "application/json" },
    })
      .then(function (res) {
        return res.json();
      })
      .then(function (data) {
        if (!data || !data.token) {
          throw new Error((data && data.error) || "没有拿到确认令牌");
        }
        if (field) field.value = data.token;
        if (button) button.disabled = false;
      })
      .catch(function () {
        if (button) button.disabled = true;
      });
  }

  function confirmLine(open) {
    var shortId = open.getAttribute("data-short-id") || "";
    var line = shortId ? "短号 " + shortId + "。口头「可以」只确认这一张。\n" : "";
    line +=
      (open.getAttribute("data-symbol") || "") +
      " " +
      (open.getAttribute("data-side") || "") +
      " " +
      (open.getAttribute("data-qty") || "") +
      " " +
      (open.getAttribute("data-type") || "") +
      " " +
      (open.getAttribute("data-price") || "") +
      " " +
      (open.getAttribute("data-tif") || "DAY") +
      " 预计金额 " +
      (open.getAttribute("data-notional") || "");
    var orderId = open.getAttribute("data-order-id");
    if (orderId) line += " 订单号 " + orderId;
    var children = open.getAttribute("data-children");
    if (children) line += "。记录里的子单号 " + children + "。撤这张记录会撤整组：主单，以及主单成交后还在的止盈和止损";
    var maxLoss = open.getAttribute("data-max-loss");
    if (maxLoss) line += "\n" + maxLoss;
    var preview = open.getAttribute("data-preview");
    if (preview) line += "\n" + preview;
    return line;
  }

  document.addEventListener("click", function (e) {
    var open = e.target.closest("[data-confirm-for]");
    if (open && dialog && confirmForm) {
      var expiredSubmit =
        open.getAttribute("data-expired") === "1" && (open.getAttribute("data-action") || "submit") === "submit";
      if (open.disabled || expiredSubmit) {
        return;
      }
      var action = open.getAttribute("data-action") || "submit";
      var draftId = open.getAttribute("data-confirm-for");
      var over = action === "submit" && open.getAttribute("data-over-limit") === "1";
      confirmForm.dataset.action = action;
      confirmForm.dataset.draftId = draftId;
      confirmForm.dataset.step = over ? "over" : "final";
      var orderField = document.getElementById("confirm-order-id");
      if (orderField) orderField.value = open.getAttribute("data-order-id") || "";
      var path = "/actions/confirm/";
      var title = "再次确认下单";
      var buttonText = "确认提交";
      if (action === "cancel") {
        path = "/actions/confirm-cancel/";
        title = "再次确认撤单";
        buttonText = "确认撤单";
      } else if (action === "amend") {
        path = "/actions/confirm-amend/";
        title = "再次确认改单";
        buttonText = "确认改价";
      }
      if (over) {
        title = "超过硬限制，再确认一次";
        buttonText = "超过硬限制，再确认一次";
      }
      confirmForm.action = path + draftId;
      var titleNode = document.getElementById("confirm-title");
      if (titleNode) titleNode.textContent = title;
      var submitButton = document.getElementById("confirm-submit");
      if (submitButton) submitButton.textContent = buttonText;
      var shortNode = document.getElementById("confirm-short");
      if (shortNode) {
        var shortId = open.getAttribute("data-short-id") || "";
        shortNode.textContent = shortId ? "这次确认的是短号 " + shortId + "。口头「可以」只确认这一张。" : "";
      }
      var summary = document.getElementById("confirm-summary");
      if (summary) summary.textContent = confirmLine(open);
      var overNode = document.getElementById("confirm-over-limit");
      var ack = document.getElementById("confirm-ack-over");
      if (ack) ack.value = "0";
      if (overNode) {
        overNode.hidden = !over;
        overNode.textContent = over
          ? (open.getAttribute("data-limit-reasons") || "") +
            "\n没有不再询问。\n" +
            (open.getAttribute("data-limit-note") || "")
          : "";
      }
      var margin = document.getElementById("confirm-margin");
      if (margin) margin.textContent = open.getAttribute("data-margin") || "拿不到";
      var priceRow = document.getElementById("confirm-price-row");
      var priceInput = document.getElementById("confirm-limit");
      if (priceRow) priceRow.hidden = action !== "amend";
      if (priceInput) {
        priceInput.disabled = action !== "amend";
        priceInput.value = action === "amend" ? open.getAttribute("data-price") || "" : "";
      }
      var stopRow = document.getElementById("confirm-stop-row");
      var stopInput = document.getElementById("confirm-stop");
      var oType = String(open.getAttribute("data-type") || "").toUpperCase();
      var stopInit = open.getAttribute("data-stop-price") || "";
      var showStop = action === "amend" && (stopInit !== "" || oType === "STP LMT" || oType === "LIT");
      if (stopRow) stopRow.hidden = !showStop;
      if (stopInput) {
        stopInput.disabled = !showStop;
        stopInput.value = showStop ? stopInit : "";
      }
      var optQEl = document.getElementById("confirm-opt-quotes");
      if (optQEl) {
        optQEl.hidden = true;
        optQEl.innerHTML = "";
        if (action === "amend" && String(open.getAttribute("data-sec-type") || "").toUpperCase() === "OPT") {
          var symQ = open.getAttribute("data-symbol") || "";
          var expQ = open.getAttribute("data-expiry") || "";
          var stQ = open.getAttribute("data-strike") || "";
          var rtQ = open.getAttribute("data-right") || "";
          var cidQ = open.getAttribute("data-con-id") || "";
          if (symQ && expQ && stQ && rtQ) {
            fetch("/api/order-ticket/context?symbol=" + encodeURIComponent(symQ) + "&sec_type=OPT&expiry=" + encodeURIComponent(expQ) + "&strike=" + encodeURIComponent(stQ) + "&right=" + encodeURIComponent(rtQ) + (cidQ ? "&con_id=" + encodeURIComponent(cidQ) : ""), { credentials: "same-origin" })
              .then(function (r) { return r.json(); })
              .then(function (ctx) {
                var oq = ctx && ctx.opt_quote;
                if (!oq || !optQEl) return;
                var btns = [];
                if (oq.bid > 0) btns.push('<button type="button" class="btn" data-fill-lmt="' + Number(oq.bid).toFixed(2) + '">买一 ' + Number(oq.bid).toFixed(2) + "</button>");
                if (oq.mid > 0) btns.push('<button type="button" class="btn" data-fill-lmt="' + Number(oq.mid).toFixed(2) + '">Mid ' + Number(oq.mid).toFixed(2) + "</button>");
                if (oq.ask > 0) btns.push('<button type="button" class="btn" data-fill-lmt="' + Number(oq.ask).toFixed(2) + '">卖一 ' + Number(oq.ask).toFixed(2) + "</button>");
                if (btns.length) {
                  optQEl.innerHTML = "<span>实时期权价：</span>" + btns.join(" ");
                  optQEl.hidden = false;
                }
              })
              .catch(function () {});
          }
        }
      }
      fillConfirmToken(confirmForm, draftId, action, priceInput ? priceInput.value : "");
      if (dialog.showModal) dialog.showModal();
    }
    var fillBtn = e.target && e.target.closest ? e.target.closest("[data-fill-lmt]") : null;
    if (fillBtn) {
      var lmtIn = document.getElementById("confirm-limit");
      if (lmtIn && !lmtIn.disabled) lmtIn.value = fillBtn.getAttribute("data-fill-lmt") || "";
      return;
    }
    if (e.target && e.target.id === "confirm-close" && dialog && dialog.close) {
      dialog.close();
      document.querySelectorAll("[data-confirm-for]").forEach(function (button) {
        button.disabled = false;
      });
    }
  });

  if (confirmForm) {
    confirmForm.addEventListener("submit", function (e) {
      if (confirmForm.dataset.step === "over") {
        e.preventDefault();
        confirmForm.dataset.step = "final";
        var ackField = document.getElementById("confirm-ack-over");
        if (ackField) ackField.value = "1";
        var titleNode = document.getElementById("confirm-title");
        if (titleNode) titleNode.textContent = "再次确认下单";
        var submitButton = document.getElementById("confirm-submit");
        if (submitButton) {
          submitButton.textContent = "确认提交";
          submitButton.disabled = false;
        }
        var overNode = document.getElementById("confirm-over-limit");
        if (overNode) overNode.textContent += "\n已看到超限。没有不再询问。再点一次才提交。";
        return;
      }
      if (confirmForm.dataset.armed === "1") {
        confirmForm.dataset.armed = "";
        return;
      }
      e.preventDefault();
      var action = confirmForm.dataset.action || "submit";
      var priceInput = document.getElementById("confirm-limit");
      var stopInput = document.getElementById("confirm-stop");
      var useJsonAmend = action === "amend" && stopInput && !stopInput.disabled && stopInput.value !== "";
      fillConfirmToken(
        confirmForm,
        confirmForm.dataset.draftId,
        action,
        priceInput ? priceInput.value : ""
      ).then(function () {
        var field = confirmForm.querySelector("[name=confirm_token]");
        if (!field || !field.value) return;
        if (useJsonAmend) {
          var draftId = confirmForm.dataset.draftId;
          var oidField = document.getElementById("confirm-order-id");
          var hdrs = { "Content-Type": "application/json", Accept: "application/json" };
          var csrfTok = readCsrfToken();
          if (csrfTok) hdrs["X-CSRF-Token"] = csrfTok;
          fetch("/api/order-ticket/order/" + encodeURIComponent(draftId) + "/amend", {
            method: "POST",
            headers: hdrs,
            credentials: "same-origin",
            body: JSON.stringify({
              confirmed: true,
              confirm_token: field.value,
              order_id: oidField ? oidField.value : "",
              limit_price: priceInput ? priceInput.value : "",
              stop_price: stopInput.value,
            }),
          })
            .then(function (r) { return r.json(); })
            .then(function (out) {
              if (dialog && dialog.close) dialog.close();
              if (window.DeskBooks && DeskBooks.refreshSnapshot) DeskBooks.refreshSnapshot();
              if (out && !out.ok && out.message && typeof alert === "function") alert(out.message);
            })
            .catch(function () {});
          return;
        }
        syncCsrfInput(confirmForm);
        confirmForm.dataset.armed = "1";
        confirmForm.submit();
      });
    });
  }

  document.addEventListener("submit", function (e) {
    var form = e.target;
    if (!form || !form.classList || !form.classList.contains("js-confirm-token")) return;
    if (form.getAttribute("data-over-limit") === "1") {
      var overAck = form.querySelector("[name=ack_over_limit]");
      if (overAck && overAck.value !== "1") {
        e.preventDefault();
        overAck.value = "1";
        var overButton = form.querySelector("[type=submit]");
        if (overButton) overButton.textContent = "超过硬限制，再确认一次后提交";
        return;
      }
    }
    syncCsrfInput(form);
    var field = form.querySelector("[name=confirm_token]");
    if (field && field.value) return;
    e.preventDefault();
    var id = (form.action || "").split("/").pop();
    fillConfirmToken(form, id).then(function () {
      syncCsrfInput(form);
      if (field && field.value) form.submit();
    });
  });

  document.addEventListener("click", function (e) {
    var button = e.target && e.target.closest ? e.target.closest("#orders-refresh") : null;
    if (!button) return;
    var note = document.getElementById("orders-refresh-note");
    button.disabled = true;
    fetch("/api/orders/refresh", { method: "POST", headers: { Accept: "application/json" } })
      .then(function (res) {
        return res.json().then(function (data) {
          return { status: res.status, data: data || {} };
        });
      })
      .then(function (pack) {
        var text = pack.data.message || pack.data.error || "";
        if (note) note.textContent = text;
      })
      .catch(function () {
        if (note) note.textContent = "刷新请求失败";
      })
      .then(function () {
        window.setTimeout(function () {
          button.disabled = false;
        }, 800);
      });
  });

  var watchRange = document.getElementById("watch-range-toggle");
  if (watchRange) {
    function paintWatchRange() {
      var nodes = document.querySelectorAll("#watch-table .watch-range");
      for (var i = 0; i < nodes.length; i++) nodes[i].hidden = !watchRange.checked;
    }
    try {
      watchRange.checked = window.localStorage.getItem("ibkr-watch-day-range") === "1";
    } catch (err) {
      watchRange.checked = false;
    }
    watchRange.addEventListener("change", function () {
      try {
        window.localStorage.setItem("ibkr-watch-day-range", watchRange.checked ? "1" : "0");
      } catch (err) {}
      paintWatchRange();
    });
    paintWatchRange();
  }

  initPage();
  initTables();

  window.PanelPages = {
    pages: PAGES,
    show: show,
    refreshTables: initTables,
  };
})();
