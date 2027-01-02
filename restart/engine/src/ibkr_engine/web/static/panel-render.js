/* 把快照画到 8 页面板。订阅层在 panel-live.js，分页在 dashboard.js。 */
(function (global) {
  "use strict";

  function $(id) {
    return global.document.getElementById(id);
  }

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function money(n) {
    var x = Number(n);
    if (!isFinite(x)) return "0.00";
    return x.toFixed(2);
  }

  function pct100(n, digits) {
    if (n === null || n === undefined || n === "") return null;
    var x = Number(n);
    if (!isFinite(x)) return null;
    return (x * 100).toFixed(digits == null ? 2 : digits);
  }

  function setHtml(id, html, deferWhilePressed) {
    var el = $(id);
    if (!el) return;
    var next = String(html == null ? "" : html);
    if (global.DeskCore && global.DeskCore.patchHtmlIfChanged) {
      if (deferWhilePressed && global.DeskCore.bindTableInteraction) {
        global.DeskCore.bindTableInteraction(el);
      }
      global.DeskCore.patchHtmlIfChanged(el, next, deferWhilePressed ? { deferWhilePressed: true } : undefined);
      return;
    }
    if (el.innerHTML !== next) el.innerHTML = next;
  }

  function setText(id, text) {
    var el = $(id);
    if (!el) return;
    var next = String(text == null ? "" : text);
    if (el.textContent !== next) el.textContent = next;
  }

  function pill(text, cls) {
    return '<span class="pill ' + cls + '">' + esc(text) + "</span>";
  }

  function stampLine(stamps, key, extra) {
    var block = (stamps && stamps[key]) || {};
    var bits = [];
    if (block.source) bits.push(block.source);
    if (block.cadence) bits.push(block.cadence);
    if (block.note) bits.push(block.note);
    if (extra) bits.push(extra);
    return bits.join(" · ");
  }

  function shownContract(p) {
    if (p && String(p.sec_type || "").toUpperCase() === "OPT" && global.ListTable && global.ListTable.optionLabel) {
      var label = global.ListTable.optionLabel(p);
      if (label) return label;
    }
    return (p && (p.local_symbol || p.contract_label || p.symbol)) || "";
  }

  function posRow(p, optCols) {
    var opt = optCols ? esc(p.expiry) + " " + esc(p.strike) + " " + esc(p.right) : "—";
    var rawCode = (p && (p.local_symbol || p.contract_label)) || "";
    var delayed = p.price_label
      ? ' <span class="pill ' + esc(p.price_label_class || "src") + '">' + esc(p.price_label) + "</span>"
      : p.delayed
        ? ' <span class="pill warn">延时</span>'
        : "";
    var upct = pct100(p.unrealized_pnl_pct, 1);
    var w = pct100(p.weight_pct);
    var codeTitle = rawCode ? ' title="' + esc(rawCode) + '"' : "";
    return (
      "<tr><td" +
      codeTitle +
      ">" +
      esc(shownContract(p)) +
      '</td><td class="mono">' +
      esc(p.sec_type) +
      '</td><td class="mono">' +
      opt +
      '</td><td class="mono">' +
      esc(p.multiplier) +
      '</td><td class="mono">' +
      esc(p.qty) +
      '</td><td class="mono">' +
      money(p.market_price) +
      delayed +
      '</td><td class="mono">' +
      money(p.market_value) +
      '</td><td class="mono">' +
      money(p.unrealized_pnl) +
      (upct == null ? "" : ' <span class="muted">' + upct + "%</span>") +
      '</td><td class="mono">' +
      (w == null ? "—" : w + "%") +
      "</td></tr>"
    );
  }

  function syncDeskChromeFromSnap(snap) {
    var st = (snap && snap.status) || {};
    var modeCls = st.account_mode_banner || (st.account_mode === "live" ? "live" : "paper");
    if (modeCls === "live-trading") modeCls = "live";
    var isLive = st.account_mode === "live" || modeCls === "live";
    if (global.document) {
      var modeTitle = isLive || !st.account_mode_zh ? "合天" : "合天 · " + st.account_mode_zh;
      var body = global.document.body;
      var page = "";
      if (body) {
        if (body.getAttribute("data-default-title") !== modeTitle) {
          body.setAttribute("data-default-title", modeTitle);
        }
        page = body.getAttribute("data-page") || "";
      }
      if (!page && global.document.documentElement) {
        page = global.document.documentElement.getAttribute("data-page") || "";
      }
      // 选股、持仓、订单、新闻及个股/关注页保留各自页面标题，不被快照模式名覆盖。
      if (
        page !== "desk" &&
        page !== "picks" &&
        page !== "watch" &&
        page !== "stock" &&
        page !== "follow" &&
        page !== "positions" &&
        page !== "orders" &&
        page !== "news"
      ) {
        if (isLive || !st.account_mode_zh) {
          if (global.document.title !== "合天") global.document.title = "合天";
        } else if (global.document.title !== "合天 · " + st.account_mode_zh) {
          global.document.title = "合天 · " + st.account_mode_zh;
        }
      }
    }
    var acctMasked = st.account_masked || "";
    setText("card-account", "账户 " + (acctMasked || "（未返回）"));
    var verDisp = st.version_display || (st.version ? "v" + st.version : "");
    var statusBar = $("desk-status");
    /* 页面打开时的版本和后台现在的不一样，说明升级过了、这一页还是旧代码 */
    if (statusBar && st.git_sha) {
      if (!statusBar._loadedSha) statusBar._loadedSha = statusBar.getAttribute("data-git-sha") || st.git_sha;
      var staleBar = $("page-stale-bar");
      if (staleBar) {
        staleBar.hidden = statusBar._loadedSha === st.git_sha;
        $("page-stale-reload").onclick = function () { global.location.reload(); };
      }
    }
    if (statusBar && verDisp) {
      var statusSig = (st.version || "") + "|" + (st.git_sha || "") + "|" + verDisp + "|" + acctMasked;
      if (statusBar._prStatusSig !== statusSig) {
        statusBar._prStatusSig = statusSig;
        statusBar.setAttribute("data-version", st.version || "");
        statusBar.setAttribute("data-git-sha", st.git_sha || "");
        statusBar.setAttribute("data-version-display", verDisp);
        if (global.DeskPanel && global.DeskPanel.renderStatus) global.DeskPanel.renderStatus();
      }
    }
    if (global.SetupWizard && global.SetupWizard.account) global.SetupWizard.account(st);
    return { st: st, modeCls: modeCls, isLive: isLive, verDisp: verDisp };
  }

  function renderHeader(snap) {
    var meta = syncDeskChromeFromSnap(snap);
    var st = meta.st;
    var modeCls = meta.modeCls;
    var isLive = meta.isLive;
    var verDisp = meta.verDisp;
    var stats = st.request_stats || {};
    var modeText = isLive ? "" : st.account_mode_zh || "";
    if (modeText.indexOf("可下单") >= 0) modeText = "";
    var html =
      '<span class="mode-banner ' +
      modeCls +
      '" id="mode-badge"' +
      (isLive ? " hidden" : "") +
      ">" +
      esc(modeText) +
      "</span>";
    html += pill(st.panel_access_zh || "内网直接打开", "on");
    html += st.paused ? pill("已暂停", "hot") : pill("运行中", "on");
    html += st.connected ? pill("已连接", "on") : pill("未连接", "hot");
    if (st.quotes_delayed) html += pill("延时行情", "warn");
    if (st.connectivity_state === "degraded") html += pill("连接降级", "warn");
    if (st.in_maintenance) html += pill("维护窗", "warn");
    if (st.needs_owner_2fa) html += pill("需要本人 2FA", "warn");
    if (stats.skip_snapshots) html += pill("节奏告警", "hot");
    var alarms = st.ib_alarms || [];
    var hot = alarms.some(function (a) {
      if (!a) return false;
      if (a.kind === "hint" || a.key === "delayed-354" || a.code === 354) return false;
      return true;
    });
    if (st.ib_alarm_hot || hot) html += pill("IB 告警", "hot");
    if (verDisp) html += '<span class="pill mono" id="status-version-pill">' + esc(verDisp) + "</span>";
    setHtml("pills", html);

    var csrfHidden = '<input type="hidden" name="csrf_token" value="' + esc(_csrfToken()) + '">';
    var actHtml = st.paused
      ? '<form method="post" action="/actions/resume">' + csrfHidden + '<button class="btn" type="submit">恢复运行</button></form>'
      : '<form method="post" action="/actions/pause">' + csrfHidden + '<button class="btn danger" type="submit">暂停运行</button></form>';
    setHtml("row-actions", actHtml, true);
    renderGrokbot(snap);
    renderApiHealth(snap);
  }

  var _apiHealthBound = false;
  var _apiHealthLastFetch = 0;

  function _csrfToken() {
    if (global && global.DeskCore && typeof global.DeskCore.csrfToken === "function") {
      var ct = global.DeskCore.csrfToken();
      if (ct) return ct;
    }
    var doc = global.document;
    if (!doc || !doc.querySelector) return "";
    var meta = doc.querySelector('meta[name="ibkr-csrf"]');
    if (meta && meta.getAttribute) return String(meta.getAttribute("content") || "").trim();
    var inp = doc.querySelector('input[name="csrf_token"]');
    return inp ? String(inp.value || "").trim() : "";
  }

  function renderApiHealthDetails(data) {
    var listEl = $("api-health-list");
    if (!listEl || !data) return;
    var drifts = data.drifts || [];
    var anoms = data.anomalies || [];
    if (!drifts.length && !anoms.length) {
      listEl.innerHTML = '<div class="small" style="color:var(--muted)">暂无未决契约漂移或 API 异常。</div>';
      return;
    }
    var rows = [];
    drifts.slice(0, 5).forEach(function (d) {
      rows.push(
        '<div class="small" style="padding:4px 0;border-top:1px solid var(--line)">' +
          '<span class="pill ' + (d.severity === "alarm" ? "hot" : "warn") + '">漂移</span> ' +
          "<strong>" + esc(d.code) + "</strong> " + esc(d.message) +
          (d.remediation_zh ? ' <span style="color:var(--muted)">建议：' + esc(d.remediation_zh) + "</span>" : "") +
        "</div>"
      );
    });
    anoms.slice(0, 8).forEach(function (a) {
      var resolved = !!a.resolved_at;
      var cls = resolved ? "on" : (a.severity === "alarm" || a.severity === "severe" ? "hot" : "warn");
      rows.push(
        '<div class="small" style="padding:4px 0;border-top:1px solid var(--line)">' +
          '<span class="pill ' + cls + '">' + esc(a.code) + " ×" + esc(a.count || 1) + "</span> " +
          (resolved ? '<span class="pill on">已恢复</span> ' : "") +
          (a.symbol ? "<strong>" + esc(a.symbol) + "</strong> " : "") +
          esc(a.sample_message || a.category) +
          (a.auto_fix_applied ? ' <span class="pill on">' + esc(a.auto_fix_applied) + "</span>" : "") +
          (a.resolution_zh ? ' <span style="color:var(--muted)">· ' + esc(a.resolution_zh) + "</span>" : (a.remediation_zh ? ' <span style="color:var(--muted)">· ' + esc(a.remediation_zh) + "</span>" : "")) +
        "</div>"
      );
    });
    listEl.innerHTML = rows.join("");
  }

  function refreshApiHealthDetails(force) {
    var now = Date.now();
    if (!force && now - _apiHealthLastFetch < 15000) return;
    _apiHealthLastFetch = now;
    if (typeof global.fetch !== "function") return;
    global.fetch("/api/diagnostics/api-health", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) { if (data && data.ok) renderApiHealthDetails(data); })
      .catch(function () {});
  }

  function renderApiHealth(snap) {
    var box = $("api-health-box");
    if (!box) return;
    var ah = (snap.status && snap.status.api_health) || {};
    var badge = $("api-health-badge");
    var st = String(ah.status || "ok");
    if (badge) {
      badge.className = "pill " + (st === "degraded" ? "hot" : st === "watch" ? "warn" : "on");
      badge.textContent = st === "degraded" ? "异常待查" : st === "watch" ? "关注" : "正常";
    }
    var gw = ah.gateway_server_version ? "GW v" + ah.gateway_server_version : "未握手";
    var sdk = (ah.ibapi_version ? "ibapi " + ah.ibapi_version : "ibapi —") + (ah.negotiated_at_client_cap ? " (SDK上限)" : "");
    setText(
      "api-health-meta",
      "握手版本：" + gw + " / " + sdk +
      " · 契约漂移：" + (ah.drift_count || 0) +
      " · 异常台账：" + (ah.anomaly_count || 0) +
      " · 缓存自愈：" + (ah.auto_healed_caches || 0) +
      " · 354 单流隔离：" + (ah.auto_isolated_354 || 0)
    );
    var btn = $("api-health-heal-btn");
    if (btn && !_apiHealthBound) {
      _apiHealthBound = true;
      btn.addEventListener("click", function () {
        btn.disabled = true;
        setText("api-health-msg", "正在执行状态与会话安全自愈...");
        global.fetch("/api/diagnostics/api-health/heal", {
          method: "POST",
          credentials: "same-origin",
          headers: {
            "Content-Type": "application/json",
            "X-CSRF-Token": _csrfToken(),
          },
          body: JSON.stringify({}),
        })
          .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
          .then(function (res) {
            if (res.ok && res.data && res.data.ok) {
              setText("api-health-msg", "自愈完成：" + (res.data.actions || []).join("；"));
              if (res.data.snapshot) renderApiHealthDetails(res.data.snapshot);
            } else {
              setText("api-health-msg", (res.data && res.data.error) || "自愈请求被拒绝");
            }
          })
          .catch(function () { setText("api-health-msg", "自愈请求失败，请检查网络连接"); })
          .finally(function () { btn.disabled = false; });
      });
    }
    var page = $("page-status");
    if (page && (page.classList.contains("is-active") || page.classList.contains("active"))) {
      refreshApiHealthDetails(false);
      if (global.StatusAudit && global.StatusAudit.refresh) global.StatusAudit.refresh(false);
    }
  }

  function renderGrokbot(snap) {
    var box = $("grokbot-box");
    if (!box) return;
    var g = (snap.status && snap.status.grokbot) || {};
    setText("grokbot-configured", g.configured_zh || "未配置");
    setText("grokbot-url", g.url_zh || "未配置");
    setText("grokbot-key", g.key_configured_zh || "未配置");
    var hint = $("grokbot-hint");
    if (hint) {
      hint.textContent = g.hint || "";
      hint.hidden = !g.hint;
    }
  }

  /* 断线红条。所有页面共用，每次推送都更新，不等推迟渲染。
     网关断开立刻显示；网关连着但盈透行情断了、或者页面连不上合天，持续 5 秒才显示，免得闪。 */
  var offline = { snap: "", page: "", timer: null };
  function paintOffline() {
    var bar = $("offline-bar");
    if (!bar) return;
    var text = offline.page || offline.snap;
    if (offline.timer) { global.clearTimeout(offline.timer); offline.timer = null; }
    if (!text) { bar.hidden = true; return; }
    if (text === "网关断线" || !bar.hidden) {
      bar.textContent = text + "，价格不准";
      bar.hidden = false;
      return;
    }
    offline.timer = global.setTimeout(function () {
      offline.timer = null;
      bar.textContent = (offline.page || offline.snap) + "，价格不准";
      bar.hidden = false;
    }, 5000);
  }
  function setOffline(key, text) {
    if (offline[key] === text) return;
    offline[key] = text;
    paintOffline();
  }
  function offlineText(snap) {
    var st = snap.status || {};
    if (st.connected === false) return "网关断线";
    /* 休市时盈透会关行情服务器，价格本来就不动 */
    return st.connectivity_state === "degraded" && !(snap.session && snap.session.closed) ? "行情中断" : "";
  }

  function renderBanners(snap) {
    var st = snap.status || {};
    var parts = [];
    var readonly = global.document && global.document.getElementById("status-readonly");
    if (readonly) readonly.textContent = st.readonly_warning || "";
    if (st.needs_owner_2fa) {
      parts.push('<div class="warnbar">周日维护：需要本人在 IB Gateway 做 2FA，不是合天故障。</div>');
    }
    if (st.in_maintenance && !st.needs_owner_2fa) {
      parts.push('<div class="warnbar">IBKR / Gateway 维护窗内：暂停心跳掉线判定，不刷断开告警。</div>');
    }
    if (st.connected !== false && st.account_ready === false) {
      parts.push('<div class="warnbar">AccountReady=false：账户数值暂不可信。</div>');
    }
    setHtml("status-banners", parts.join(""));
  }

  function moneyTotalHtml(n, signed) {
    if (typeof window !== "undefined" && window.DeskCore && window.DeskCore.fmtTruncMoneyHtml) {
      return window.DeskCore.fmtTruncMoneyHtml(n, { trunc: true, signed: !!signed, tipPrefix: "精确值 " });
    }
    return esc(money(n));
  }

  function renderCards(snap) {
    var pnl = snap.pnl || {};
    var st = snap.status || {};
    var stamps = snap.stamps || {};
    var extra = [];
    if (pnl.updated_at) extra.push(pnl.updated_at);
    if (pnl.account_asof) extra.push("asof " + pnl.account_asof);
    setHtml("card-nlv", moneyTotalHtml(pnl.net_liquidation, false));
    setText("card-nlv-stamp", stampLine(stamps, "account", extra.join(" · ")));
    setHtml("pnl-daily", moneyTotalHtml(pnl.daily, true));
    var pct = pct100(pnl.daily_pct);
    setHtml(
      "pnl-daily-detail",
      esc(pct == null ? "数据不足" : pct + "%") + " · 已实现 " + moneyTotalHtml(pnl.realized, true) + " · 未实现 " + moneyTotalHtml(pnl.unrealized, true)
    );
    setText("pnl-daily-stamp", (pnl.daily_pct_note || "") + " · " + ((stamps.pnl && stamps.pnl.cadence) || ""));
    setHtml("card-excess", moneyTotalHtml(pnl.excess_liquidity, false));
    setText("card-excess-stamp", stampLine(stamps, "account", pnl.updated_at || ""));
    var cush = pct100(pnl.cushion);
    var margin = $("card-margin");
    if (margin) {
      margin.className = "num sev-" + (pnl.severity_level || "ok");
      margin.textContent = cush == null ? "—" : cush + "%";
    }
    setHtml(
      "card-margin-detail",
      "初始 " + moneyTotalHtml(pnl.init_margin, false) + " · 维持 " + moneyTotalHtml(pnl.maint_margin, false) + " · " + esc(pnl.severity_level || "")
    );
    setText("card-margin-stamp", (snap.cushion_thresholds && snap.cushion_thresholds.phrase) || "");
    setText("pending-n", String(st.pending_confirm == null ? 0 : st.pending_confirm));
    setText("card-conn", (st.ib_host || "") + ":" + (st.ib_port == null ? "" : st.ib_port));
    setText("conn-addr", (st.ib_host || "") + ":" + (st.ib_port == null ? "" : st.ib_port));
    setText("conn-account", "账户 " + (st.account_masked || "（未返回）"));
    setText("card-account", "账户 " + (st.account_masked || "（未返回）"));
    renderAccountCards(snap);
  }

  // 勾选存在浏览器 localStorage：刷新和引擎重启都还在，不写引擎数据库。换浏览器要重新勾。
  var CARD_STORE = "ibkr-overview-cards";
  var cardPrefMemory = null;
  var overviewCardsBound = false;
  var lastAppliedCardPrefsRaw = null;

  function peekCardPrefsRaw() {
    var raw = cardPrefMemory;
    try {
      if (global.localStorage) {
        var stored = global.localStorage.getItem(CARD_STORE);
        if (stored != null) raw = stored;
      }
    } catch (err) {
      /* 隐私模式读不了时用内存 */
    }
    return raw || "";
  }

  function loadCardPrefs() {
    var raw = peekCardPrefsRaw();
    if (!raw) return null;
    try {
      var data = JSON.parse(raw);
      if (!data || typeof data !== "object") return null;
      return { hidden: data.hidden || [], shown: data.shown || [] };
    } catch (err2) {
      return null;
    }
  }

  function saveCardPrefs(prefs) {
    var raw = JSON.stringify({ hidden: prefs.hidden || [], shown: prefs.shown || [] });
    cardPrefMemory = raw;
    lastAppliedCardPrefsRaw = raw;
    try {
      if (global.localStorage) global.localStorage.setItem(CARD_STORE, raw);
    } catch (err) {
      /* 只留内存 */
    }
  }

  function clearCardPrefs() {
    cardPrefMemory = null;
    lastAppliedCardPrefsRaw = null;
    try {
      if (global.localStorage) global.localStorage.removeItem(CARD_STORE);
    } catch (err) {
      /* 清不掉就当这次用默认 */
    }
  }

  function eachOverviewCard(fn) {
    if (!global.document) return;
    var nodes = global.document.querySelectorAll("#page-overview [data-card]");
    for (var i = 0; i < nodes.length; i++) fn(nodes[i]);
  }

  function cardIsOn(el, prefs) {
    var id = el.getAttribute("data-card");
    var defOn = el.getAttribute("data-default-on") !== "0";
    if (!prefs) return defOn;
    if ((prefs.hidden || []).indexOf(id) >= 0) return false;
    if ((prefs.shown || []).indexOf(id) >= 0) return true;
    return defOn;
  }

  function applyOverviewCardVisibility() {
    var raw = peekCardPrefsRaw();
    lastAppliedCardPrefsRaw = raw;
    var prefs = loadCardPrefs();
    eachOverviewCard(function (el) {
      el.hidden = !cardIsOn(el, prefs);
    });
    if (!global.document) return;
    var boxes = global.document.querySelectorAll("#overview-card-list input[data-card-key]");
    for (var i = 0; i < boxes.length; i++) {
      var id = boxes[i].getAttribute("data-card-key");
      var card = global.document.querySelector('#cards-row [data-card="' + id + '"]');
      if (card) boxes[i].checked = !card.hidden;
    }
  }

  function prefsFromDom() {
    var hidden = [];
    var shown = [];
    eachOverviewCard(function (el) {
      var id = el.getAttribute("data-card");
      var defOn = el.getAttribute("data-default-on") !== "0";
      var on = !el.hidden;
      if (defOn && !on) hidden.push(id);
      if (!defOn && on) shown.push(id);
    });
    return { hidden: hidden, shown: shown };
  }

  function bindOverviewCards() {
    if (overviewCardsBound || !global.document) return;
    var open = global.document.getElementById("overview-cards-open");
    var panel = global.document.getElementById("overview-card-config");
    var reset = global.document.getElementById("overview-cards-reset");
    var list = global.document.getElementById("overview-card-list");
    if (!open || !panel || !list) return;
    overviewCardsBound = true;
    open.addEventListener("click", function () {
      panel.hidden = !panel.hidden;
      open.setAttribute("aria-expanded", panel.hidden ? "false" : "true");
    });
    if (reset) {
      reset.addEventListener("click", function () {
        clearCardPrefs();
        applyOverviewCardVisibility();
      });
    }
    list.addEventListener("change", function (event) {
      var input = event.target;
      if (!input || !input.getAttribute || !input.getAttribute("data-card-key")) return;
      var id = input.getAttribute("data-card-key");
      var card = global.document.querySelector('#cards-row [data-card="' + id + '"]');
      if (!card) return;
      card.hidden = !input.checked;
      var prefs = prefsFromDom();
      if (!prefs.hidden.length && !prefs.shown.length) clearCardPrefs();
      else saveCardPrefs(prefs);
    });
  }

  function renderAccountCards(snap) {
    var cards = snap.account_cards || [];
    for (var i = 0; i < cards.length; i++) {
      var card = cards[i];
      setText("acct-card-" + card.id, card.primary == null || card.primary === "" ? "—" : String(card.primary));
      var detail = $("acct-card-" + card.id + "-detail");
      if (!detail) continue;
      var nextDetail = card.detail || "";
      if (detail.textContent !== nextDetail) detail.textContent = nextDetail;
      detail.hidden = !nextDetail;
    }
    var wasBound = overviewCardsBound;
    bindOverviewCards();
    if (!wasBound || lastAppliedCardPrefsRaw !== peekCardPrefsRaw()) {
      applyOverviewCardVisibility();
    }
  }

  function renderPacing(snap) {
    var st = snap.status || {};
    var stats = st.request_stats || {};
    setText(
      "pacing-summary",
      "近 1 秒 " +
        (stats.msgs_last_second || 0) +
        " / " +
        (stats.per_sec_budget || 40) +
        " · 近 1 分钟 " +
        (stats.msgs_last_minute || 0) +
        " / " +
        (stats.per_min_budget || 120) +
        " · clientId " +
        (st.view_client_id == null ? "" : st.view_client_id + "（看） " + st.client_id + "（下单）") +
        " · Master API " +
        (st.master_client_id == null ? "" : st.master_client_id)
    );
    var methods = stats.per_method_total || {};
    var keys = Object.keys(methods);
    if (!keys.length) {
      setHtml("pacing-body", '<tr class="empty-row"><td colspan="3" class="muted">还没有出站计数</td></tr>');
      return;
    }
    var last = stats.per_method_last_minute || {};
    setHtml(
      "pacing-body",
      keys
        .map(function (method) {
          return (
            '<tr><td class="mono">' +
            esc(method) +
            '</td><td class="mono">' +
            esc(methods[method]) +
            '</td><td class="mono">' +
            esc(last[method] || 0) +
            "</td></tr>"
          );
        })
        .join("")
    );
  }

  function renderPositions(snap) {
    global.PanelRender.lastSnap = snap;
    if (global.ListTable && global.ListTable.applyPositions) {
      global.ListTable.applyPositions(snap);
      return;
    }
  }

  // #118：Greeks 汇总在持仓页工具栏里（id="positions-greeks"）。写法和 lists.py 的 greeks_toolbar_inner 一致。
  var GREEKS_KEYS = [["delta", "Delta"], ["gamma", "Gamma"], ["theta", "Theta"], ["vega", "Vega"]];

  function greekTotalText(value) {
    if (value == null || value === "") return "—";
    var n = Number(value);
    if (!isFinite(n)) return "—";
    var text = n.toFixed(Math.abs(n) >= 1 ? 2 : 4).replace(/0+$/, "").replace(/\.$/, "");
    return text === "" || text === "-0" ? "0" : text;
  }

  function greeksToolbarInner(gk) {
    gk = gk || {};
    var label = '<span class="toolbar-greeks-label">Greeks 汇总</span>';
    if (!gk.ok) return label + '<span class="toolbar-greeks-empty">' + esc(gk.label || "无数据") + "</span>";
    return (
      label +
      GREEKS_KEYS.map(function (pair) {
        var value = gk[pair[0]];
        var full = value == null ? "—" : String(value);
        return (
          '<span class="toolbar-greek" data-greek="' + pair[0] + '" title="' + esc(pair[1]) + " 合计 " + esc(full) + '">' +
          esc(pair[1]) + ' <span class="num mono">' + esc(greekTotalText(value)) + "</span></span>"
        );
      }).join("")
    );
  }

  function renderGreeks(snap) {
    setHtml("positions-greeks", greeksToolbarInner(snap.greeks));
  }

  function renderOptions(snap) {
    if (global.ListTable && global.ListTable.applyPositions) return;
    var rows = (snap.positions || []).filter(function (p) {
      return p.sec_type === "OPT";
    });
    if (!rows.length) {
      setHtml("options-body", '<tr class="empty-row"><td colspan="9" class="muted">暂无期权持仓快照</td></tr>');
      return;
    }
    setHtml(
      "options-body",
      rows
        .map(function (p) {
          return posRow(p, true);
        })
        .join("")
    );
  }

  function renderOrders(snap) {
    var stamps = snap.stamps || {};
    setText("orders-stamp", stampLine(stamps, "orders"));
    if (global.ListTable && global.ListTable.applyOrders) {
      global.ListTable.applyOrders(snap);
      return;
    }
    var rows = snap.open_orders || [];
    if (!rows.length) {
      setHtml("orders-body", '<tr class="empty-row"><td colspan="10" class="muted">没有观察到未成交单</td></tr>');
      return;
    }
    setHtml(
      "orders-body",
      rows
        .map(function (o) {
          return (
            '<tr><td class="mono">' +
            esc(o.ib_order_id) +
            "</td><td>" +
            esc(o.symbol) +
            "</td><td>" +
            esc(o.side) +
            '</td><td class="mono">' +
            esc(o.qty) +
            '</td><td class="mono">' +
            esc(o.filled) +
            '</td><td class="mono">' +
            esc(o.limit_price) +
            "</td><td>" +
            esc(o.status) +
            "</td><td>" +
            esc(o.source_zh || "") +
            "</td><td>" +
            esc(o.match_zh || "无对应草稿") +
            "</td><td></td></tr>"
          );
        })
        .join("")
    );
  }

  function renderDrafts(snap) {
    var banner = $("draft-banner");
    if (banner) {
      banner.textContent = snap.rules_banner || "";
      banner.hidden = !snap.rules_banner;
    }
    var notice = $("chat-notice");
    if (notice) notice.textContent = snap.chat_notice || "";
    var confirmNotice = $("confirm-notice");
    if (confirmNotice) confirmNotice.textContent = snap.confirm_notice || "";
    var placeNotice = $("place-notice");
    if (placeNotice) placeNotice.textContent = snap.confirm_notice || "";
    var done = snap.drafts_done_today || [];
    if (global.ListTable && global.ListTable.applyDraftsDone) {
      global.ListTable.applyDraftsDone(done);
    } else if (!done.length) {
      setHtml("draft-done", '<tr class="empty-row"><td colspan="6" class="muted">今天还没有已处理的草稿</td></tr>');
    } else {
      setHtml(
        "draft-done",
        done
          .map(function (d) {
            return (
              "<tr><td>" +
              esc(d.state_zh) +
              "</td><td>" +
              esc(d.symbol) +
              "</td><td>" +
              esc(d.side) +
              '</td><td class="mono">' +
              esc(d.qty) +
              '</td><td class="mono">' +
              money(d.limit_price) +
              '</td><td class="small">' +
              esc(d.reason) +
              "</td></tr>"
            );
          })
          .join("")
      );
    }
    var rules = snap.rules || [];
    if (!rules.length) {
      setHtml("draft-rules", '<p class="muted">规则未启用</p>');
      return;
    }
    setHtml(
      "draft-rules",
      "<ul>" +
        rules
          .map(function (r) {
            var state = r.effective ? "生效" : "未生效：" + (r.inactive_reason || "");
            return "<li>" + esc(r.rule_id) + " " + esc(r.symbol) + " " + esc(r.mode) + " " + esc(state) + "</li>";
          })
          .join("") +
        "</ul>"
    );
  }

  function renderExecutions(snap) {
    if (global.ListTable && global.ListTable.applyExecutions) {
      global.ListTable.applyExecutions(snap);
      return;
    }
    var rows = snap.fills || snap.executions_today || [];
    var day = snap.fills_default_day || "";
    if (day) {
      rows = rows.filter(function (e) {
        return !e.us_session || e.us_session === day;
      });
    }
    if (!rows.length) {
      setHtml("executions-body", '<tr class="empty-row"><td colspan="14" class="muted">这一天没有成交</td></tr>');
      return;
    }
    setHtml(
      "executions-body",
      rows
        .map(function (e) {
          return (
            '<tr data-exec="' +
            esc(e.exec_id) +
            '"><td class="mono">' +
            esc(e.time_hkt || e.time || "—") +
            "</td><td>" +
            esc(e.us_session || "—") +
            "</td><td>" +
            esc(e.symbol) +
            "</td><td>" +
            esc(e.side_zh || e.side) +
            '</td><td class="mono">' +
            esc(e.qty) +
            '</td><td class="mono">' +
            money(e.price) +
            '</td><td class="mono">' +
            (e.proceeds == null ? "—" : moneyTotalHtml(e.proceeds, false)) +
            "</td><td>" +
            (e.commission == null ? "—" : money(e.commission)) +
            "</td><td>" +
            (e.realized_pnl == null ? "—" : moneyTotalHtml(e.realized_pnl, true)) +
            "</td><td>" +
            esc(e.exchange || "—") +
            "</td><td>" +
            esc(e.order_id_zh || e.ib_order_id || "—") +
            "</td><td>" +
            esc(e.perm_id_zh || "—") +
            "</td><td>" +
            esc(e.account || "—") +
            "</td><td>" +
            esc(e.source_zh || "—") +
            "</td></tr>"
          );
        })
        .join("")
    );
  }

  var SEVERITY_ZH = { ok: "正常", yellow: "黄", orange: "橙", red: "红" };

  function renderRisk(snap) {
    var pnl = snap.pnl || {};
    var st = snap.status || {};
    var stamps = snap.stamps || {};
    var cush = pct100(pnl.cushion);
    var el = $("risk-cushion");
    if (el) {
      el.className = "num sev-" + (pnl.severity_level || "ok");
      el.textContent = cush == null ? "—" : cush + "%";
    }
    setText("risk-cushion-detail", "档位 " + (SEVERITY_ZH[pnl.severity_level] || "—"));
    setHtml("risk-excess", moneyTotalHtml(pnl.excess_liquidity, false));
    setHtml("risk-init", moneyTotalHtml(pnl.init_margin, false));
    setHtml("risk-maint", moneyTotalHtml(pnl.maint_margin, false));
    if (st.ib_alarms && st.ib_alarms.length) {
      setHtml(
        "risk-alarms",
        '<ul class="alarm-list">' +
          st.ib_alarms
            .map(function (a) {
              return "<li>" + esc(a && a.message ? a.message : "") + "</li>";
            })
            .join("") +
          "</ul>"
      );
    } else {
      setHtml("risk-alarms", '<p class="muted">当前没有 IB 告警。</p>');
    }
    var sev = st.severity_level || pnl.severity_level;
    if (sev === "yellow" || sev === "orange" || sev === "red") {
      setHtml(
        "risk-severity",
        '<p class="alarm-inline sev-' +
          esc(sev) +
          '">保证金警示：' +
          SEVERITY_ZH[sev] +
          "。缓冲 " +
          (cush == null ? "—" : cush + "%") +
          "。</p>"
      );
    } else {
      setHtml("risk-severity", "");
    }
    var threshold = $("risk-threshold");
    if (threshold && snap.cushion_thresholds && snap.cushion_thresholds.phrase) {
      threshold.textContent = snap.cushion_thresholds.phrase;
    }
    setText(
      "risk-stamp",
      (pnl.updated_at ? pnl.updated_at + " · " : "") + stampLine(stamps, "account")
    );
  }

  function renderHistory(snap) {
    var hist = snap.history || {};
    var stamps = snap.stamps || {};
    var labels = [
      ["week_1", "1 周"],
      ["month_1", "1 月"],
      ["month_3", "3 月"],
      ["ytd", "年初至今"],
      ["year_1", "1 年"],
    ];
    if (hist.nav_points) {
      setHtml(
        "nav-chart-wrap",
        '<svg class="nav-chart" viewBox="0 0 240 48" role="img" aria-label="净值曲线">' +
          '<polyline fill="none" stroke-width="1.5" points="' +
          esc(hist.nav_points) +
          '"></polyline></svg>'
      );
    } else {
      setHtml("nav-chart-wrap", '<p class="muted small">数据不足</p>');
    }
    var rows = "";
    labels.forEach(function (pair) {
      var row = (hist.periods || {})[pair[0]] || {};
      rows += "<tr><td>" + pair[1] + "</td>";
      if (row.ok) {
        rows += '<td class="mono" title="金额">' + money(row.amount) + '</td><td class="mono" title="百分比">' + (row.pct == null ? "数据不足" : pct100(row.pct) + "%") + "</td>";
      } else {
        rows += '<td colspan="2" class="muted">' + esc(row.label || "数据不足") + "</td>";
      }
      rows += "</tr>";
    });
    setHtml("history-body", rows);
    var dd = hist.max_drawdown || {};
    var sh = hist.sharpe || {};
    setText(
      "history-risk",
      "最大回撤：" +
        (dd.ok ? pct100(dd.pct) + "%" : "数据不足") +
        " · 夏普（rf=0，年化 √252）：" +
        (sh.ok ? Number(sh.value).toFixed(2) : "数据不足")
    );
    setText("history-stamp", stampLine(stamps, "nav_curve", hist.return_note || ""));
  }

  function renderFlex(snap) {
    var flex = snap.flex || {};
    setText("flex-note", flex.note || "");
    var extra = flex.nav_count ? "（" + flex.nav_count + " 天）" : "";
    setText(
      "flex-stamp",
      "配置：token=" +
        (flex.has_token ? "已配置" : "未配置") +
        " · query=" +
        (flex.query_id ? "已配置" : "未配置") +
        " · 上次成功 " +
        (flex.last_ok_at || "—") +
        " · 结果 " +
        (flex.last_result === "disabled_paper" ? "模拟盘不用" : flex.last_result || "—") +
        " · 覆盖 " +
        (flex.coverage_from || "—") +
        " → " +
        (flex.coverage_to || "—") +
        extra
    );
  }

  function renderReports(snap) {
    var rows = snap.reports || [];
    if (!rows.length) {
      setHtml("reports-body", '<tr class="empty-row"><td colspan="3" class="muted">还没有日报</td></tr>');
      setHtml("reports-list", '<li class="muted">还没有日报</li>');
      return;
    }
    setHtml(
      "reports-body",
      rows
        .map(function (r) {
          return (
            '<tr><td class="mono">' + esc(r.no || "") + '</td><td><a href="/reports/' +
            esc(r.day_et) +
            '">' +
            esc(r.day_et) +
            '</a></td><td class="muted small">' +
            esc(r.created_at) +
            "</td></tr>"
          );
        })
        .join("")
    );
    setHtml(
      "reports-list",
      rows
        .map(function (r) {
          return (
            '<li><a href="/reports/' +
            esc(r.day_et) +
            '">' +
            esc(r.day_et) +
            '</a> <span class="muted small">' +
            esc(r.created_at) +
            "</span></li>"
          );
        })
        .join("")
    );
  }

  var deferredSnap = null;

  function isHiddenLegacyShell() {
    var doc = global.document;
    var body = doc && doc.body;
    if (!body || !body.classList) return false;
    return body.classList.contains("desk-body") && !body.classList.contains("desk-legacy");
  }

  function renderAllSections(snap) {
    renderHeader(snap);
    renderBanners(snap);
    renderCards(snap);
    renderPacing(snap);
    renderPositions(snap);
    renderGreeks(snap);
    renderOptions(snap);
    renderOrders(snap);
    renderDrafts(snap);
    renderExecutions(snap);
    renderRisk(snap);
    renderHistory(snap);
    renderFlex(snap);
    renderReports(snap);
  }

  function flushDeferred() {
    if (!deferredSnap) return;
    var snap = deferredSnap;
    deferredSnap = null;
    renderAllSections(snap);
  }

  function apply(snap) {
    if (!snap) return;
    global.PanelRender.lastSnap = snap;
    setOffline("snap", offlineText(snap));
    if (isHiddenLegacyShell()) {
      deferredSnap = snap;
      syncDeskChromeFromSnap(snap);
      renderBanners(snap);
      if ($("margin-detail")) renderRisk(snap);
      return;
    }
    deferredSnap = null;
    renderAllSections(snap);
  }

  function setStreamStatus(info) {
    var el = $("stream-status");
    if (!el) return;
    info = info || {};
    /* 正在重连不算恢复，拿到数据才清 */
    if (info.state !== "reconnecting") setOffline("page", info.state === "offline" ? "合天断线" : "");
    if (info.state === "live" || info.state === "offline") {
      el.hidden = true;
      el.classList.remove("is-fallback");
      el.textContent = "";
      return;
    }
    el.hidden = false;
    el.classList.toggle("is-fallback", info.state === "fallback");
    el.textContent = info.message || "推送断开，正在重连";
  }

  global.PanelRender = {
    apply: apply,
    flushDeferred: flushDeferred,
    lastSnap: null,
    setStreamStatus: setStreamStatus,
    renderHeader: renderHeader,
    renderGrokbot: renderGrokbot,
    renderBanners: renderBanners,
    renderCards: renderCards,
    renderPacing: renderPacing,
    renderPositions: renderPositions,
    renderGreeks: renderGreeks,
    greeksToolbarInner: greeksToolbarInner,
    greekTotalText: greekTotalText,
    renderOptions: renderOptions,
    renderOrders: renderOrders,
    renderDrafts: renderDrafts,
    renderExecutions: renderExecutions,
    renderRisk: renderRisk,
    renderHistory: renderHistory,
    renderFlex: renderFlex,
    renderReports: renderReports,
    refreshStatusDiagnostics: function (force) {
      refreshApiHealthDetails(!!force);
    },
  };
  if (global.document && global.document.getElementById("overview-cards-open")) {
    bindOverviewCards();
    applyOverviewCardVisibility();
  }
  if (global.PageLifecycle) {
    global.PageLifecycle.onLogout(function () {
      global.PanelRender.lastSnap = null;
      if (!global.document || !global.document.getElementById) return;
      ["list-rows-positions", "list-rows-picks", "list-columns"].forEach(function (id) {
        var el = global.document.getElementById(id);
        if (el) el.textContent = "";
      });
    });
  }
})(typeof window !== "undefined" ? window : this);
