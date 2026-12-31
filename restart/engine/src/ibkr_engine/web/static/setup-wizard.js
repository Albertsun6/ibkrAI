/* 首次配置向导（ADR-0038）。新安装第一次打开面板时出现；以后从「设置 → 账户 → 首次配置向导」重新打开。
   每步点「下一步」才保存，没改过的不保存。密钥输入框提交后清空，页面只显示「已配置 / 未配置」。 */
(function (root) {
  "use strict";

  var STEPS = [
    ["welcome", "开始"], ["ai", "AI 密钥（可选）"], ["gateway", "连接 IB Gateway"], ["trading", "能不能下单"], ["timezone", "时区"], ["features", "要用哪些功能"],
    ["people", "人员与分账"], ["flex", "对账单（可选）"], ["news", "更多新闻源（可选）"], ["push", "消息推送（可选）"], ["finish", "完成"]
  ];
  /* 新闻源：名称、申请密钥的网站、[密钥名, 输入框标签]。 */
  var NEWS = [
    ["Finnhub", "https://finnhub.io/", [["finnhub-api-key", "API key"]]],
    ["Alpaca", "https://alpaca.markets/", [["alpaca-api-key", "Key ID"], ["alpaca-api-secret", "Secret Key"]]],
    ["Polygon（现在叫 Massive）", "https://massive.com/", [["polygon-api-key", "API key"]]],
    ["Benzinga", "https://www.benzinga.com/apis/", [["benzinga-api-key", "API key"]]]
  ];
  /* 同一种账户在两个程序里的默认端口。 */
  var PORT_PAIRS = [[4001, 7496], [4002, 7497]];
  var COMMON_TZ = ["Asia/Shanghai", "Asia/Hong_Kong", "Asia/Taipei", "Asia/Singapore", "Asia/Tokyo", "Europe/London", "America/New_York", "America/Los_Angeles", "UTC"];
  var state = { at: "welcome", first: false, data: null, form: {}, people: [], owner: "", note: null, probe: null, busy: false };

  function el() { return document.getElementById("setup-wizard"); }
  function esc(v) { return root.DeskCore.esc(v); }
  function api(url, method, json) {
    return root.DeskCore.apiJson(url, method ? { method: method, json: json || {} } : {});
  }
  function fail(res) { state.note = { bad: true, text: (res && res.error) || "没有成功，请重试。" }; return false; }
  function isOn(name) { return state.data.features.some(function (f) { return f.name === name && f.on; }); }
  /* 关着的功能用不到的步骤不出现：不分账就不问人员，新闻关着就不问新闻源。AI 密钥排第一，填了旺财就能帮着填后面的。 */
  /* 从旧电脑导入过来的：别的都带来了，只剩登录 Gateway。 */
  function moved() { return state.first && state.data.moved; }
  function steps() {
    if (moved()) return [STEPS[1]];
    return STEPS.filter(function (s) {
      return s[0] === "people" ? isOn("owners") : s[0] === "news" ? isOn("news") : true;
    });
  }
  function index() { return steps().findIndex(function (s) { return s[0] === state.at; }); }

  function open(first) {
    state.first = !!first;
    state.note = state.probe = null;
    state.seen = "";
    root.SetupAssist.reset();
    el().hidden = false;
    freeze(true);
    if (!first) root.DeskCore.pushEsc("setup-wizard", close);
    el().innerHTML = '<div class="sw-mask' + (first ? "" : " is-over") + '"><p>正在读取设置…</p></div>';
    return Promise.all([api("/api/setup"), api("/api/bookkeeping/people")]).then(function (r) {
      if (!r[0].ok) {
        el().innerHTML = '<div class="sw-mask"><p>设置读取失败：' + esc(r[0].error || "") + ' <button type="button" class="sw-btn" data-sw="reopen">重试</button></p></div>';
        return;
      }
      takePeople(r[1]);
      take(r[0]);
      state.at = first ? r[0].step : "gateway";
      go(index() < 0 ? "features" : state.at);
    });
  }

  /* 向导开着时，背后的面板不能点、不能聚焦，也收不到快捷键。 */
  function freeze(on) {
    Array.prototype.forEach.call(document.body.children, function (n) { if (n !== el() && n.tagName !== "SCRIPT") n.inert = on; });
  }
  function swallowKeys(ev) {
    if (el().hidden || (ev.key === "Escape" && !state.first)) return;
    ev.stopImmediatePropagation();
  }

  function close() {
    root.DeskCore.popEsc("setup-wizard");
    el().hidden = true;
    freeze(false);
    el().innerHTML = "";
    root.SetupAssist.reset();
    state.form = {};
    /* 换过功能：导航和页面要重新出。 */
    if (state.data && root.FeatureSettings.stale(state.data.features)) root.location.reload();
  }

  function take(data) {
    state.data = data;
    state.form = Object.assign({}, data.settings);
  }

  function takePeople(res) {
    if (!res || !res.ok) return false;
    state.people = (res.people || []).filter(function (p) { return p.active !== false; });
    state.owner = res.default_owner || "me";
    return true;
  }

  function go(step) {
    if (step !== state.at) root.SetupAssist.moved();
    state.at = step;
    state.probe = null;
    paint();
    var h = el().querySelector("h3");
    if (h) h.focus();
    if (state.first) api("/api/setup/progress", "PUT", { step: step });
    if (moved()) enterWhenConnected();
  }

  /* 导入过来的：Gateway 一连上就进面板，不用再点。 */
  function enterWhenConnected() {
    if (el().hidden) return;
    api("/api/setup").then(function (d) {
      if (!d.ok || !d.connected || d.restart_needed || state.busy) return false;
      return api("/api/setup/read-only", "POST").then(function (r) {
        /* 勾着只读就换成「怎么取消」那一屏，取消了再进。没问出来的不拦。 */
        if (!r.ok || state.busy) return false;
        if (r.read_only === true) { if (!state.locked) { state.locked = true; paint(); } return false; }
        run(function () { return finish(false); });
        return true;
      });
    }).then(function (entered) { if (!entered) setTimeout(enterWhenConnected, 3000); });
  }

  /* ---------- 每一步的内容 ---------- */

  function field(label, name, attrs, locked) {
    return '<label class="sw-field"><span>' + label + '</span><input class="sw-in" data-f="' + name + '" value="' + esc(state.form[name] == null ? "" : state.form[name]) +
      '" autocomplete="off" ' + (attrs || "") + (locked ? " disabled" : "") + "></label>";
  }
  function note(text, cls) { return '<div class="sw-note' + (cls ? " " + cls : "") + '">' + text + "</div>"; }
  function lockNote(keys) {
    return keys.some(function (k) { return state.data.locked[k]; })
      ? note("灰色的项由启动时的环境变量或配置文件固定，网页里不能改。") : "";
  }
  function badge(a) { return '<span class="acct-badge" data-state="' + esc(a.state) + '" data-kind="' + esc(a.kind) + '">' + esc(a.label) + "</span>"; }
  /* 现在是什么账户。这次向导里测过连接就用测出来的，否则用面板自己连着的。 */
  function accountNow() {
    var live = (state.seen || state.data.mode) === "live";
    if (!state.seen && state.data.account) return state.data.account;
    return { state: "ok", kind: live ? "live" : "paper", label: live ? "实盘" : "模拟盘", hint: !state.seen ? "由启动时的设置固定。" : live ? "真实账户，确认后的订单会用真钱成交。" : "模拟账户，不涉及真钱。" };
  }
  function accountCard() { var a = accountNow(); return '<div class="sw-acct">' + badge(a) + "<span>" + esc(a.hint) + "</span></div>"; }
  function tradingText() {
    if (!state.data.trading_enabled) return "不能：启动时的环境变量把下单关掉了";
    if (state.data.readonly_confirmed) return "不能：Gateway 勾着 Read-Only API";
    return "看 Gateway 的 Read-Only API，每一笔都要你确认";
  }
  function secretText(name) {
    var s = state.data.secrets[name];
    return s.configured ? "已配置" + (s.source === "env" ? "（由环境变量提供）" : "") : "未配置";
  }
  function secretInput(name, label) {
    var s = state.data.secrets[name];
    if (s.source === "env") return "";
    if (state.data.secret_problem) return note(esc(state.data.secret_problem), "is-bad");
    return '<label class="sw-field"><span>' + label + '</span><input class="sw-in" type="password" autocomplete="new-password" data-secret="' + name + '" placeholder="' +
      (s.configured ? "已配置，留空就不改" : "粘贴到这里") + '"></label>';
  }

  function newsReady(n) { return n[2].every(function (k) { return state.data.secrets[k[0]].configured; }); }
  function newsText(n) { return newsReady(n) ? secretText(n[2][0][0]) : "未配置"; }

  function tzNames() {
    var all = [];
    try { all = Intl.supportedValuesOf("timeZone"); } catch (err) {}
    return [state.form.timezone, state.data.system_timezone].concat(COMMON_TZ, all).filter(function (n, i, arr) { return n && arr.indexOf(n) === i; });
  }
  function tzTime(tz) {
    try { return new Date().toLocaleString("zh-CN", { timeZone: tz, hour12: false }); } catch (err) { return ""; }
  }

  /* 怎么取消 Read-Only API：盈透只让本人在 Gateway 里取消。 */
  function unlockHtml() {
    var row = function (on, text, extra, here) { return "<div" + (here ? ' class="is-here"' : "") + '><i aria-hidden="true">' + (on ? "✓" : "") + "</i>" + text + "<em>" + extra + "</em></div>"; };
    return '<ol class="sw-steps"><li>在 ' + (state.form.terminal === "tws" ? "TWS 里打开 File → Global Configuration → API → Settings" : "IB Gateway 里打开 Configure → Settings → API → Settings") + "。</li><li>取消勾选 Read-Only API。</li><li>点 Apply，再点 OK。</li></ol>" +
        '<figure class="sw-shot" role="img" aria-label="示意图：API 设置里 Read-Only API 那一项不要打勾"><figcaption>示意图：API → Settings</figcaption>' +
        row(false, "Read-Only API", "这一项不要打勾", true) + row(true, "Allow connections from localhost only", "保持打勾") + "</figure>";
  }

  var VIEWS = {
    welcome: function () {
      if (!state.data.can_import) return head("欢迎使用合天", "每一步都能跳过，以后在「设置」里再改。");
      return head("搬到这台电脑", "旧电脑上点「设置 → 系统 → 导出」，把文件拷过来。") + root.HetianTransfer.fieldsHtml("import");
    },
    gateway: function () {
      if (moved() && state.locked) return head("最后一步：允许下单", "取消后自动进入合天。") + unlockHtml();
      var L = state.data.locked, p = state.probe;
      return head("登录 IB Gateway", moved() ? "打开它并登录，连上后自动进入合天。" : "打开它并登录，再点「测试连接」。") + lockNote(["terminal", "host", "port", "client_id"]) +
        (moved() ? "<details><summary>连不上？改端口</summary>" : "") +
        '<div class="sw-grid"><label class="sw-field"><span>用的是哪个程序</span><select class="sw-in" data-f="terminal"' + (L.terminal ? " disabled" : "") + '><option value="ibgateway">IB Gateway</option><option value="tws"' +
        (state.form.terminal === "tws" ? " selected" : "") + ">TWS</option></select></label>" +
        field("地址（只能是本机）", "host", "", L.host) + field("端口", "port", 'inputmode="numeric"', L.port) + field("client id", "client_id", 'inputmode="numeric"', L.client_id) + "</div>" +
        "<p>默认端口：" + (state.form.terminal === "tws" ? "实盘 7496，模拟盘 7497" : "实盘 4001，模拟盘 4002") + "。</p>" + (moved() ? "</details>" : "") +
        '<div class="sw-row"><button type="button" class="sw-btn" data-sw="probe"' + (state.busy ? " disabled" : "") + ">" + (state.busy ? "正在测试…" : "测试连接") + "</button></div>" +
        '<div role="status">' + (p ? note("<strong>" + esc(p.title) + "</strong>" + esc(p.hint || ""), p.passed ? "is-ok" : "is-bad") + (p.passed && p.account ? accountCard() : "") : "") + "</div>";
    },
    trading: function () {
      return head("能不能下单，看 Gateway", "Gateway 勾着 Read-Only API 就只能看，取消勾选才能下单。") + accountCard() +
        (!state.data.trading_enabled ? note("启动时的设置把下单关掉了（环境变量 IBKR_ENGINE_TRADING_ENABLED）。不管 Gateway 怎么设，现在都不能下单。", "is-bad") : "") +
        unlockHtml() +
        (state.data.readonly_confirmed
          ? note("<strong>Gateway 现在是只读</strong>上一次操作被 Gateway 以只读为由退回了。取消勾选后，要重启一次面板才会重新检查。", "is-bad")
          : "");
    },
    timezone: function () {
      return head("你在哪个时区？", "顶栏会显示美东时间和你的本地时间。") + lockNote(["timezone"]) +
        '<label class="sw-field"><span>本地时区</span><select class="sw-in" data-f="timezone"' + (state.data.locked.timezone ? " disabled" : "") + ">" +
        tzNames().map(function (n) {
          return '<option value="' + esc(n) + '"' + (n === state.form.timezone ? " selected" : "") + ">" + esc(n) + (n === state.data.system_timezone ? "（本机）" : "") + "</option>";
        }).join("") + "</select></label>" + note("这个时区现在是 " + esc(tzTime(state.form.timezone)));
    },
    features: function () {
      return head("要用哪些功能？", "不用的先关着，以后随时能开。") +
        root.FeatureSettings.listHtml(state.data.features);
    },
    people: function () {
      return head("人员与分账", "只有你自己用，直接下一步。") +
        state.people.map(function (p) {
          return '<div class="sw-row"><input class="sw-in" data-person="' + esc(p.id) + '" aria-label="名称" value="' + esc(p.name) + '"><button type="button" class="sw-btn" data-sw="rename" data-id="' + esc(p.id) + '">改名</button><span class="sw-tag">' + (p.id === state.owner ? "默认" : "") + "</span></div>";
        }).join("") +
        '<div class="sw-row"><input class="sw-in" data-new-person aria-label="新成员名称" placeholder="新成员名称"><button type="button" class="sw-btn" data-sw="add-person">添加</button><span class="sw-tag"></span></div>' +
        (state.people.length > 1 ? '<label class="sw-field"><span>新成交默认算谁的</span><select class="sw-in" data-owner>' + state.people.map(function (p) {
          return '<option value="' + esc(p.id) + '"' + (p.id === state.owner ? " selected" : "") + ">" + esc(p.name) + "</option>";
        }).join("") + "</select></label>" : "");
    },
    flex: function () {
      var intro = head("IBKR 对账单（可选）", "填了就每天自动补齐历史成交和盈亏。");
      if (state.data.mode !== "live") return intro + note("只有实盘有对账单。以后登录实盘，再从设置里填。");
      var f = state.data.flex;
      return intro + "<p>在 IBKR 网站的 Performance &amp; Reports → Flex Queries 里创建查询、打开 Flex Web Service，就能拿到令牌和编号。</p>" +
        note("令牌：" + secretText("flex-token")) + secretInput("flex-token", "Flex 令牌") +
        '<div class="sw-grid"><label class="sw-field"><span>Activity 查询编号</span><input class="sw-in" data-flex="query_id" inputmode="numeric" autocomplete="off" value="' + esc(f.query_id) + '"></label>' +
        '<label class="sw-field"><span>成交确认查询编号（可空）</span><input class="sw-in" data-flex="trade_confirm_query_id" inputmode="numeric" autocomplete="off" value="' + esc(f.trade_confirm_query_id) + '"></label></div>';
    },
    ai: function () {
      return head("AI 密钥（可选）", "填了就打开 AI 助手，旺财陪你填后面的。没有就跳过。") +
        '<p>在 <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener noreferrer">Google AI Studio</a> 登录后可以创建密钥。</p>' +
        note("Gemini 密钥：" + secretText("gemini-api-key")) + secretInput("gemini-api-key", "Gemini 密钥");
    },
    news: function () {
      return head("更多新闻源（可选）", "不填也有新闻。有账号的填上，新闻更多。") +
        (state.data.secret_problem ? note(esc(state.data.secret_problem), "is-bad") : "") +
        NEWS.map(function (n) {
          return '<div class="sw-src"><p><a href="' + n[1] + '" target="_blank" rel="noopener noreferrer">' + n[0] + "</a><em>" + newsText(n) + "</em></p>" +
            (state.data.secret_problem ? "" : '<div class="sw-grid">' + n[2].map(function (k) { return secretInput(k[0], n[0].split("（")[0] + " " + k[1]); }).join("") + "</div>") + "</div>";
        }).join("");
    },
    push: function () {
      return head("消息推送（可选）", "成交、断线这类提醒，也发到你填的地址。") +
        note("推送地址：" + secretText("webhook-url")) + secretInput("webhook-url", "推送地址（https:// 开头）") +
        (state.data.secrets["webhook-url"].source === "env" || state.data.secret_problem ? "" : secretInput("webhook-secret", "签名密钥（可空，用来确认消息是合天发的）")) +
        note("消息里有成交明细和账户净值，只填你自己的地址。内容是 JSON，不能直接当手机通知用。");
    },
    finish: function () {
      var s = state.data.settings;
      var rows = [
        ["账户", accountNow().label], ["能不能下单", tradingText()],
        ["连接", (s.terminal === "tws" ? "TWS" : "IB Gateway") + " " + s.host + ":" + s.port + "，client id " + s.client_id],
        ["时区", s.timezone], ["打开的功能", state.data.features.filter(function (f) { return f.on; }).map(function (f) { return f.label; }).join("、") || "都没打开"],
        isOn("owners") && ["人员", state.people.map(function (p) { return p.name; }).join("、")],
        ["Flex 令牌", secretText("flex-token")], ["AI 密钥", secretText("gemini-api-key")],
        isOn("news") && ["更多新闻源", NEWS.filter(newsReady).map(function (n) { return n[0]; }).join("、") || "没有填，用自带的免费来源"],
        ["消息推送", secretText("webhook-url")]
      ].filter(Boolean);
      return head(needRestart() ? "最后一步：重启面板" : "配好了", needRestart() ? "设置已经存好，重启后生效，只要几秒钟。" : "可以开始用了。") +
        '<table class="sw-sum"><tbody>' + rows.map(function (r) { return "<tr><th>" + r[0] + "</th><td>" + esc(r[1]) + "</td></tr>"; }).join("") + "</tbody></table>" +
        (needRestart() && !state.data.restart_supported ? note("当前启动方式不支持自动重启，请手动关掉面板再打开。", "is-bad") : "");
    }
  };

  function needRestart() { return state.data.restart_needed || state.data.readonly_confirmed; }
  function head(title, desc) { return '<h3 tabindex="-1">' + title + "</h3><p>" + desc + "</p>"; }

  function footer() {
    var btn = function (act, label, cls) { return '<button type="button" class="sw-btn ' + (cls || "") + '" data-sw="' + act + '"' + (state.busy ? " disabled" : "") + ">" + label + "</button>"; };
    if (state.at === "welcome" && state.data.can_import) return btn("next", "没有备份，全新开始", "is-text") + '<span class="sw-sp"></span>' + btn("import", "导入", "is-primary");
    if (moved()) return btn("later", state.locked ? "稍后再说" : "稍后再登录", "is-text") + '<span class="sw-sp"></span>' + btn("enter", state.locked ? "只看，不下单" : "进入合天", state.locked ? "" : "is-primary");
    if (state.at === "welcome") return btn("skip-all", "全部跳过，直接进面板", "is-text") + '<span class="sw-sp"></span>' + btn("next", "开始配置", "is-primary");
    var html = btn("back", "上一步") + btn("later", state.first ? "稍后再配" : "关闭", "is-text") + '<span class="sw-sp"></span>';
    if (state.at !== "finish") return (state.at === "ai" && !state.first ? html.replace(/^<button.*?<\/button>/, "") : html) + btn("skip", "跳过这步", "is-text") + btn("next", "下一步", "is-primary");
    return html + (needRestart() && state.data.restart_supported ? btn("restart", "重启并完成", "is-primary") : btn("done", "进入面板", "is-primary"));
  }

  /* 有密钥旺财才能帮忙；导入过来的不用再填。 */
  function dogOn() { return !moved() && state.data.secrets["gemini-api-key"].configured; }

  function paint() {
    var kept = keepInputs();
    var one = moved() || (state.at === "welcome" && state.data.can_import);  // 只有一屏，不要左边的步骤栏
    var at = index(), box = el().querySelector(".sw-body"), top = box ? box.scrollTop : 0;
    el().innerHTML = '<div class="sw-mask' + (state.first ? "" : " is-over") + '"><div class="sw-card' + (one ? " is-one" : "") + '" role="dialog" aria-modal="true" aria-label="首次配置向导">' + (one ? "" : '<div class="sw-side"><h2>配置合天</h2><ol>' +
      steps().map(function (s, i) { return '<li class="' + (i === at ? "is-on" : i < at ? "is-done" : "") + '"' + (i === at ? ' aria-current="step"' : "") + ">" + (i + 1) + ". " + s[1] + "</li>"; }).join("") + "</ol></div>") +
      '<div class="sw-main"><div class="sw-body">' + VIEWS[state.at]() +
      '<div role="alert">' + (state.note ? note(esc(state.note.text), state.note.bad ? "is-bad" : "is-ok") : "") + "</div></div>" +
      (dogOn() ? root.SetupAssist.html(state.at) : "") + '<div class="sw-foot">' + footer() + "</div></div></div></div>";
    if (box) el().querySelector(".sw-body").scrollTop = top;
    kept();
  }

  /* 勾选、人名、密钥只在页面上，重画前记下，同一步里再放回去。 */
  var painted = "";
  function keepInputs() {
    var same = painted === state.at, had = {};
    if (same) el().querySelectorAll(KEEP).forEach(function (i) { had[keyOf(i)] = i.type === "checkbox" ? i.checked : i.value; });
    painted = state.at;
    return function () {
      el().querySelectorAll(KEEP).forEach(function (i) { var v = had[keyOf(i)]; if (v != null) { if (i.type === "checkbox") i.checked = v; else i.value = v; } });
    };
  }
  var KEEP = "[data-feature],[data-person],[data-new-person],[data-secret],[data-flex]";
  function keyOf(i) { return ["data-feature", "data-person", "data-new-person", "data-secret", "data-flex"].map(function (a) { return i.getAttribute(a); }).join("|"); }

  /* ---------- 保存 ---------- */

  function changed(keys) {
    return keys.some(function (k) { return String(state.form[k]) !== String(state.data.settings[k]); });
  }
  function put(url, body) {
    return api(url, "PUT", body).then(function (r) {
      if (!r.ok) return fail(r);
      take(r);
      return true;
    });
  }
  /* 把这一步填了的密钥一次交上去，后端全部检查过才存。 */
  function putSecrets() {
    var body = {};
    el().querySelectorAll("[data-secret]").forEach(function (i) { if (i.value.trim()) body[i.getAttribute("data-secret")] = i.value.trim(); });
    return Object.keys(body).length ? put("/api/setup/secret", { secrets: body }) : true;
  }
  function secretValue(name) {
    var input = el().querySelector('[data-secret="' + name + '"]');
    return input ? input.value.trim() : "";
  }

  var SAVES = {
    gateway: function () {
      var keys = ["terminal", "host", "port", "client_id"], f = state.form;
      return changed(keys) ? put("/api/setup/settings", { terminal: f.terminal, host: f.host, port: f.port, client_id: f.client_id }) : true;
    },
    timezone: function () {
      return changed(["timezone"]) ? put("/api/setup/settings", { timezone: state.form.timezone }) : true;
    },
    features: function () {
      var body = root.FeatureSettings.changes(el(), state.data.features);
      return Object.keys(body).length ? put("/api/setup/features", body) : true;
    },
    people: function () {
      /* 改了名字或填了新成员却没点旁边的按钮，下一步时一并存上。 */
      var extra = el().querySelector("[data-new-person]").value.trim(), work = Promise.resolve(true);
      state.people.map(function (p) {
        return { id: p.id, old: p.name, name: el().querySelector('[data-person="' + p.id + '"]').value.trim() };
      }).filter(function (p) { return p.name !== p.old; }).forEach(function (p) {
        work = work.then(function (ok) { return ok && renamePerson(p.id, p.name); });
      });
      return work.then(function (ok) { return ok && extra ? addPerson(extra) : ok; });
    },
    flex: function () {
      if (state.data.mode !== "live") return true;
      var token = secretValue("flex-token"), body = {}, dirty = false;
      el().querySelectorAll("[data-flex]").forEach(function (i) {
        var k = i.getAttribute("data-flex");
        body[k] = i.value.trim();
        if (body[k] !== state.data.flex[k]) dirty = true;
      });
      return Promise.resolve(dirty ? put("/api/setup/flex-queries", body) : true).then(function (ok) {
        return ok && token ? put("/api/setup/secret", { name: "flex-token", value: token }) : ok;
      });
    },
    ai: function () {
      var typed = !!secretValue("gemini-api-key");
      return Promise.resolve(putSecrets()).then(function (ok) {
        var ai = state.data.features.filter(function (f) { return f.name === "ai"; })[0];
        return ok && typed && ai && !ai.on && !ai.locked ? put("/api/setup/features", { ai: true }) : ok;
      });
    },
    news: putSecrets,
    push: putSecrets
  };

  function run(work) {
    if (state.busy) return;
    state.busy = true;
    state.note = null;
    el().querySelectorAll(".sw-btn").forEach(function (b) { b.disabled = true; });
    Promise.resolve(work()).catch(function () { return fail(); }).then(function () {
      state.busy = false;
      if (el().hidden) return;
      var last = document.activeElement, act = last && last.getAttribute && last.getAttribute("data-sw");
      /* 没存成的话，刚粘贴的密钥留在框里，不用重新粘贴。 */
      var typed = {};
      if (state.note && state.note.bad) el().querySelectorAll("[data-secret]").forEach(function (i) { typed[i.getAttribute("data-secret")] = i.value; });
      paint();
      el().querySelectorAll("[data-secret]").forEach(function (i) { i.value = typed[i.getAttribute("data-secret")] || ""; });
      if (!el().contains(document.activeElement)) (act && el().querySelector('[data-sw="' + act + '"]') || el().querySelector("h3")).focus();
    });
  }

  function peopleCall(url, method, body) {
    return api(url, method, body).then(function (r) { return takePeople(r) || fail(r); });
  }

  function renamePerson(id, name) { return peopleCall("/api/bookkeeping/people/" + encodeURIComponent(id), "PUT", { name: name }); }
  function addPerson(name) {
    return peopleCall("/api/bookkeeping/people", "POST", { name: name, role: "" }).then(function (ok) {
      var input = el().querySelector("[data-new-person]");
      if (ok && input && input.value.trim() === name) input.value = "";  // 存好了就清掉，免得下一步又加一遍
      return ok;
    });
  }

  function finish(restart) {
    return api("/api/setup/progress", "PUT", { done: true }).then(function (r) {
      if (!r.ok) return fail(r);
      if (!restart) { close(); return true; }
      return api("/api/setup/restart", "POST").then(function (res) {
        if (!res.ok) return fail(res);
        el().querySelector(".sw-body").innerHTML = head("正在重启…", "好了会自动刷新，请不要关掉这个页面。");
        return waitBoot(res.old_boot_id, 60);
      });
    });
  }

  function waitBoot(oldId, left) {
    if (!left) return fail({ error: "等了一分钟还没重启好。请手动刷新页面；仍打不开就重新启动面板。" });
    return new Promise(function (ok) { setTimeout(ok, 1000); }).then(function () { return api("/healthz"); }).then(function (h) {
      if (h.boot_id && h.boot_id !== oldId) { root.location.reload(); return new Promise(function () {}); }
      return waitBoot(oldId, left - 1);
    });
  }

  function probe() {
    var f = state.form;
    state.probe = null;
    return api("/api/setup/test-connection", "POST", { host: f.host, port: f.port, client_id: f.client_id }).then(function (r) {
      if (!r.ok) return fail(r);
      state.probe = r;
      state.seen = r.passed ? r.account : "";
      return api("/api/setup").then(function (d) { if (d.ok) state.data = d; return true; });
    });
  }

  function move(delta) { state.note = null; go(steps()[index() + delta][0]); }

  var ACTIONS = {
    next: function () {
      run(function () {
        return Promise.resolve(SAVES[state.at] ? SAVES[state.at]() : true).then(function (ok) { if (ok) move(1); });
      });
    },
    skip: function () { take(state.data); move(1); },
    back: function () { take(state.data); move(-1); },
    later: close,
    reopen: function () { open(state.first); },
    "skip-all": function () { run(function () { return finish(false); }); },
    enter: function () {
      run(function () { return Promise.resolve(SAVES.gateway()).then(function (ok) { return ok && finish(needRestart()); }); });
    },
    done: function () { run(function () { return finish(false); }); },
    restart: function () { run(function () { return finish(true); }); },
    probe: function () { run(probe); },
    "import": function () {
      /* 重画会清掉选好的文件，所以成功前不走 run()。 */
      var box = el().querySelector(".sw-body"), said = box.querySelector('[role="alert"]');
      if (state.busy) return;
      state.busy = true;
      said.innerHTML = note("正在导入…");
      root.HetianTransfer.send("import", box).then(function (r) {
        state.busy = false;
        if (!r.ok) { said.innerHTML = note(esc(r.error || "没有成功，请重试。"), "is-bad"); return; }
        el().querySelector(".sw-foot").innerHTML = "";
        box.innerHTML = head("正在导入…", "大约一分钟，好了会自动刷新，请不要关掉这个页面。");
        root.DeskUpdater.waitForPackage(r.old_boot_id, "正在导入");
      });
    },
    rename: function (b) {
      var id = b.getAttribute("data-id"), name = el().querySelector('[data-person="' + id + '"]').value.trim();
      run(function () { return renamePerson(id, name); });
    },
    "add-person": function () {
      var name = el().querySelector("[data-new-person]").value.trim();
      run(function () { return addPerson(name); });
    }
  };

  function autoPort() {
    /* 还是默认端口时才跟着程序换；自己填过的不动。 */
    var pair = PORT_PAIRS.filter(function (p) { return p.indexOf(Number(state.form.port)) >= 0; })[0];
    if (pair && !state.data.locked.port) state.form.port = pair[state.form.terminal === "tws" ? 1 : 0];
  }

  /* ---------- 旺财填 ---------- */

  function setForm(s) {
    if (s.terminal) { state.form.terminal = s.terminal; if (!s.port) autoPort(); }
    ["port", "timezone"].forEach(function (k) { if (s[k]) state.form[k] = s[k]; });
    if (s.terminal || s.port) state.probe = null;
  }
  function meId() { return (state.people.filter(function (p) { return p.id === "me"; })[0] || state.people[0] || {}).id; }
  /* 只在页面上的框（勾选、人名）：这一步开着才有。 */
  function setInputs(fill) {
    Object.keys(fill.features).forEach(function (n) { var i = el().querySelector('[data-feature="' + n + '"]'); if (i && !i.disabled) i.checked = fill.features[n]; });
    var me = fill.me && el().querySelector('[data-person="' + meId() + '"]');
    if (me) me.value = fill.me;
  }
  function fillBoxes(fill) {
    setForm(fill.settings);
    paint();
    setInputs(fill);
    var extra = fill.people[0] && el().querySelector("[data-new-person]");
    if (extra) extra.value = fill.people[0];
  }
  function savePlan(plan) {
    var s = plan.settings, f = state.form, body = {}, work;
    var known = state.people.map(function (p) { return p.name; });
    setForm(s);
    setInputs(plan);
    if (s.terminal || s.port) ["terminal", "host", "port", "client_id"].forEach(function (k) { body[k] = f[k]; });
    if (s.timezone) body.timezone = s.timezone;
    work = Promise.resolve(Object.keys(body).length ? put("/api/setup/settings", body) : true);
    if (Object.keys(plan.features).length) work = work.then(function (ok) { return ok && put("/api/setup/features", plan.features); });
    if (plan.me && known.indexOf(plan.me) < 0) work = work.then(function (ok) { return ok && renamePerson(meId(), plan.me); });
    plan.people.filter(function (n) { return known.indexOf(n) < 0; }).forEach(function (n) { work = work.then(function (ok) { return ok && addPerson(n); }); });
    return work.then(function (ok) {
      if (ok) go(state.data.connected && !s.terminal && !s.port ? "finish" : "gateway");  // 换了程序或端口，要再测一次
      return ok;
    });
  }
  var FOR_ASSIST = {
    data: function () { return state.data; }, step: function () { return state.at; }, isOpen: function () { return !el().hidden; }, paint: paint, fill: fillBoxes,
    form: function () { return { terminal: state.form.terminal, port: state.form.port, timezone: state.form.timezone }; },
    /* 等于本人点了那个按钮；这一步没有的按钮就不动。 */
    act: function (name) {
      var b = (name === "next" ? ["next", "done", "restart"] : [name]).map(function (n) { return el().querySelector('.sw-foot [data-sw="' + n + '"]'); }).filter(Boolean)[0];
      if (b) b.click();
    },
    save: function (plan) {
      if (state.busy) return Promise.resolve(false);
      return new Promise(function (done) {
        run(function () { return savePlan(plan).catch(function () { return fail(); }).then(function (ok) { setTimeout(function () { done(ok); }, 0); return ok; }); });
      });
    }
  };

  /* 顶栏：现在连的是实盘还是模拟盘。只有跟随账户的新安装有这个标记。 */
  var ledger = "";
  function account(st) {
    var b = document.getElementById("account-badge"), a = st.account_follow;
    if (!b || !a) return;
    if (ledger && ledger !== st.account_mode && el().hidden) { root.location.reload(); return; }
    ledger = ledger || st.account_mode;
    b.setAttribute("data-state", a.state);
    b.setAttribute("data-kind", a.kind);
    b.title = a.hint;
    if (b.textContent !== a.label) b.textContent = a.label;
  }

  function bind() {
    root.SetupAssist.bind(el(), FOR_ASSIST);
    ["keydown", "keyup", "keypress"].forEach(function (t) { root.addEventListener(t, swallowKeys, true); });
    el().addEventListener("click", function (ev) {
      var b = ev.target.closest && ev.target.closest("[data-sw]");
      if (b && !b.disabled) ACTIONS[b.getAttribute("data-sw")](b);
    });
    el().addEventListener("input", function (ev) {
      var f = ev.target.getAttribute("data-f");
      if (f && ev.target.tagName === "INPUT") state.form[f] = ev.target.value;
    });
    el().addEventListener("change", function (ev) {
      var t = ev.target;
      if (t.getAttribute("data-f") === "terminal") { state.form.terminal = t.value; autoPort(); state.probe = null; paint(); }
      else if (t.getAttribute("data-f") === "timezone") { state.form.timezone = t.value; paint(); }
      else if (t.hasAttribute("data-owner")) run(function () { return peopleCall("/api/bookkeeping/default-owner", "PUT", { person_id: t.value }); });
    });
    document.addEventListener("click", function (ev) {
      var a = ev.target.closest && ev.target.closest("[data-open-setup]");
      if (!a) return;
      ev.preventDefault();
      open(false);
    });
  }

  if (typeof document !== "undefined" && el()) {
    bind();
    if (el().getAttribute("data-pending") === "1") open(true);
  }
  root.SetupWizard = { open: open, account: account };
})(typeof window !== "undefined" ? window : globalThis);
