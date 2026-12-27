/* 首次配置向导（ADR-0038）。新安装第一次打开面板时出现；以后从「设置 → 首次配置向导」重新打开。
   每步点「下一步」才保存，没改过的不保存。密钥输入框提交后清空，页面只显示「已配置 / 未配置」。 */
(function (root) {
  "use strict";

  var STEPS = [
    ["welcome", "开始"], ["mode", "模拟盘或实盘"], ["gateway", "连接 IB Gateway"], ["timezone", "时区"],
    ["people", "人员与分账"], ["flex", "对账单（可选）"], ["ai", "AI 密钥（可选）"], ["finish", "完成"]
  ];
  var CONFIRM_TEXT = "只看实盘";
  var DEFAULT_PORTS = { "paper/ibgateway": 4002, "live/ibgateway": 4001, "paper/tws": 7497, "live/tws": 7496 };
  var COMMON_TZ = ["Asia/Shanghai", "Asia/Hong_Kong", "Asia/Taipei", "Asia/Singapore", "Asia/Tokyo", "Europe/London", "America/New_York", "America/Los_Angeles", "UTC"];
  var state = { at: "welcome", first: false, data: null, form: {}, people: [], owner: "", note: null, probe: null, busy: false };

  function el() { return document.getElementById("setup-wizard"); }
  function esc(v) { return root.DeskCore.esc(v); }
  function api(url, method, json) {
    return root.DeskCore.apiJson(url, method ? { method: method, json: json || {} } : {});
  }
  function fail(res) { state.note = { bad: true, text: (res && res.error) || "没有成功，请重试。" }; return false; }
  function index() { return STEPS.findIndex(function (s) { return s[0] === state.at; }); }

  function open(first) {
    state.first = !!first;
    state.note = state.probe = null;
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
      go(first ? r[0].step : "mode");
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
    state.form = {};
  }

  function take(data) {
    state.data = data;
    state.form = Object.assign({ confirm: "" }, data.settings);
  }

  function takePeople(res) {
    if (!res || !res.ok) return false;
    state.people = (res.people || []).filter(function (p) { return p.active !== false; });
    state.owner = res.default_owner || "me";
    return true;
  }

  function go(step) {
    state.at = step;
    state.probe = null;
    paint();
    var h = el().querySelector("h3");
    if (h) h.focus();
    if (state.first) api("/api/setup/progress", "PUT", { step: step });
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
  function modeName(m) { return m === "live" ? (state.data.settings.live_view_only || state.data.settings.mode !== "live" ? "实盘（只看，不能下单）" : "实盘") : "模拟盘"; }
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

  function pick(value, title, desc) {
    var on = state.form.mode === value;
    return '<label class="sw-pick' + (on ? " is-on" : "") + '"><input type="radio" name="sw-mode" value="' + value + '"' + (on ? " checked" : "") +
      (state.data.locked.mode ? " disabled" : "") + "><span><strong>" + title + "</strong><small>" + desc + "</small></span></label>";
  }

  function tzNames() {
    var all = [];
    try { all = Intl.supportedValuesOf("timeZone"); } catch (err) {}
    return [state.form.timezone, state.data.system_timezone].concat(COMMON_TZ, all).filter(function (n, i, arr) { return n && arr.indexOf(n) === i; });
  }
  function tzTime(tz) {
    try { return new Date().toLocaleString("zh-CN", { timeZone: tz, hour12: false }); } catch (err) { return ""; }
  }

  var VIEWS = {
    welcome: function () {
      return head("欢迎使用合天", "接下来几步把面板配成你自己的。每一步都能跳过，以后在左下角「设置 → 首次配置向导」里随时再改。") +
        note("默认使用模拟盘，下单是关闭的。这个向导不会打开下单。") +
        "<p>建议先在这台电脑上打开 IB Gateway，用模拟盘账户登录。还没装也可以先跳过。</p>";
    },
    mode: function () {
      var askLive = state.form.mode === "live" && state.data.settings.mode !== "live";
      return head("用模拟盘还是实盘？", "拿不准就选模拟盘。") + lockNote(["mode"]) +
        pick("paper", "模拟盘（推荐）", "用 IBKR 的模拟账户，不涉及真钱。") +
        pick("live", state.data.settings.mode === "live" && !state.data.settings.live_view_only ? "实盘" : "实盘，只看不下单", "看真实账户的持仓和盈亏。这样打开的实盘不能下单。") +
        (askLive ? '<label class="sw-field"><span>确认要看实盘，请输入「' + CONFIRM_TEXT + '」</span><input class="sw-in" data-f="confirm" autocomplete="off" value="' + esc(state.form.confirm) + '"></label>' : "") +
        (state.data.switch_problem ? note(esc(state.data.switch_problem)) : "") +
        note("下单开关现在是" + (state.data.trading_enabled ? "打开的，由启动时的环境变量控制" : "关闭的") + "。向导不会改动它。");
    },
    gateway: function () {
      var L = state.data.locked, p = state.probe;
      return head("连接 IB Gateway", "合天通过这台电脑上的 IB Gateway（或 TWS）读取账户。请先打开它并登录" + (state.form.mode === "live" ? "实盘" : "模拟盘") + "账户。") + lockNote(["terminal", "host", "port", "client_id"]) +
        '<div class="sw-grid"><label class="sw-field"><span>用的是哪个程序</span><select class="sw-in" data-f="terminal"' + (L.terminal ? " disabled" : "") + '><option value="ibgateway">IB Gateway</option><option value="tws"' +
        (state.form.terminal === "tws" ? " selected" : "") + ">TWS</option></select></label>" +
        field("地址（只能是本机）", "host", "", L.host) + field("端口", "port", 'inputmode="numeric"', L.port) + field("client id", "client_id", 'inputmode="numeric"', L.client_id) + "</div>" +
        "<p>client id 是给合天的编号，一般不用改。如果有别的程序也连 Gateway，各用各的数字。</p>" +
        '<div class="sw-row"><button type="button" class="sw-btn" data-sw="probe"' + (state.busy ? " disabled" : "") + ">" + (state.busy ? "正在测试…" : "测试连接") + "</button></div>" +
        '<div role="status">' + (p ? note("<strong>" + esc(p.title) + "</strong>" + esc(p.hint || ""), p.passed ? "is-ok" : "is-bad") : "") + "</div>" +
        "<p>建议在 Gateway 的 API 设置里勾选 Read-Only API，多一道保护。</p>";
    },
    timezone: function () {
      return head("你在哪个时区？", "顶栏会显示美东时间和你的本地时间。") + lockNote(["timezone"]) +
        '<label class="sw-field"><span>本地时区</span><select class="sw-in" data-f="timezone"' + (state.data.locked.timezone ? " disabled" : "") + ">" +
        tzNames().map(function (n) {
          return '<option value="' + esc(n) + '"' + (n === state.form.timezone ? " selected" : "") + ">" + esc(n) + (n === state.data.system_timezone ? "（本机）" : "") + "</option>";
        }).join("") + "</select></label>" + note("这个时区现在是 " + esc(tzTime(state.form.timezone))) +
        "<p>成交记录、报告里标着「香港」的时间列暂时不跟着变。</p>";
    },
    people: function () {
      return head("人员与分账", "只有你自己用，直接下一步。和别人合用一个账户时，在这里加人，就能分开算各自的盈亏。") +
        state.people.map(function (p) {
          return '<div class="sw-row"><input class="sw-in" data-person="' + esc(p.id) + '" aria-label="名称" value="' + esc(p.name) + '"><button type="button" class="sw-btn" data-sw="rename" data-id="' + esc(p.id) + '">改名</button><span class="sw-tag">' + (p.id === state.owner ? "默认" : "") + "</span></div>";
        }).join("") +
        '<div class="sw-row"><input class="sw-in" data-new-person aria-label="新成员名称" placeholder="新成员名称"><button type="button" class="sw-btn" data-sw="add-person">添加</button><span class="sw-tag"></span></div>' +
        (state.people.length > 1 ? '<label class="sw-field"><span>新成交默认算谁的</span><select class="sw-in" data-owner>' + state.people.map(function (p) {
          return '<option value="' + esc(p.id) + '"' + (p.id === state.owner ? " selected" : "") + ">" + esc(p.name) + "</option>";
        }).join("") + "</select></label>" : "");
    },
    flex: function () {
      var intro = head("IBKR 对账单（可选）", "填了 Flex 令牌和查询编号，合天会每天自动取官方对账单，补齐历史成交和盈亏。");
      if (state.data.settings.mode !== "live") return intro + note("模拟盘不使用对账单，这一步直接跳过。以后改看实盘时再回来填。");
      var f = state.data.flex;
      return intro + "<p>在 IBKR 网站的 Performance &amp; Reports → Flex Queries 里创建查询、打开 Flex Web Service，就能拿到令牌和编号。</p>" +
        note("令牌：" + secretText("flex-token")) + secretInput("flex-token", "Flex 令牌") +
        '<div class="sw-grid"><label class="sw-field"><span>Activity 查询编号</span><input class="sw-in" data-flex="query_id" inputmode="numeric" autocomplete="off" value="' + esc(f.query_id) + '"></label>' +
        '<label class="sw-field"><span>成交确认查询编号（可空）</span><input class="sw-in" data-flex="trade_confirm_query_id" inputmode="numeric" autocomplete="off" value="' + esc(f.trade_confirm_query_id) + '"></label></div>';
    },
    ai: function () {
      return head("AI 密钥（可选）", "AI 助手、语音和新闻分析用的是 Google Gemini。不填也能用面板的其他功能。") +
        '<p>在 <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener noreferrer">Google AI Studio</a> 登录后可以创建密钥。</p>' +
        note("Gemini 密钥：" + secretText("gemini-api-key")) + secretInput("gemini-api-key", "Gemini 密钥") +
        "<p>密钥只存进这台 Mac 的钥匙串，不写进文件，页面上也不会再显示。</p>";
    },
    finish: function () {
      var s = state.data.settings;
      var rows = [
        ["账户", modeName(s.mode)], ["下单", state.data.trading_enabled && !s.live_view_only ? "已打开（由环境变量控制）" : "关闭"],
        ["连接", (s.terminal === "tws" ? "TWS" : "IB Gateway") + " " + s.host + ":" + s.port + "，client id " + s.client_id],
        ["时区", s.timezone], ["人员", state.people.map(function (p) { return p.name; }).join("、")],
        ["Flex 令牌", secretText("flex-token")], ["AI 密钥", secretText("gemini-api-key")]
      ];
      return head(state.data.restart_needed ? "最后一步：重启面板" : "配好了", state.data.restart_needed ? "设置已经存好，重启后生效，只要几秒钟。" : "可以开始用了。") +
        '<table class="sw-sum"><tbody>' + rows.map(function (r) { return "<tr><th>" + r[0] + "</th><td>" + esc(r[1]) + "</td></tr>"; }).join("") + "</tbody></table>" +
        (state.data.restart_needed && !state.data.restart_supported ? note("当前启动方式不支持自动重启，请手动关掉面板再打开。", "is-bad") : "");
    }
  };

  function head(title, desc) { return '<h3 tabindex="-1">' + title + "</h3><p>" + desc + "</p>"; }

  function footer() {
    var btn = function (act, label, cls) { return '<button type="button" class="sw-btn ' + (cls || "") + '" data-sw="' + act + '"' + (state.busy ? " disabled" : "") + ">" + label + "</button>"; };
    if (state.at === "welcome") return btn("skip-all", "全部跳过，直接进面板", "is-text") + '<span class="sw-sp"></span>' + btn("next", "开始配置", "is-primary");
    var html = btn("back", "上一步") + btn("later", state.first ? "稍后再配" : "关闭", "is-text") + '<span class="sw-sp"></span>';
    if (state.at !== "finish") return (state.at === "mode" && !state.first ? html.replace(/^<button.*?<\/button>/, "") : html) + btn("skip", "跳过这步", "is-text") + btn("next", "下一步", "is-primary");
    return html + (state.data.restart_needed && state.data.restart_supported ? btn("restart", "重启并完成", "is-primary") : btn("done", "进入面板", "is-primary"));
  }

  function paint() {
    var at = index(), box = el().querySelector(".sw-body"), top = box ? box.scrollTop : 0;
    el().innerHTML = '<div class="sw-mask' + (state.first ? "" : " is-over") + '"><div class="sw-card" role="dialog" aria-modal="true" aria-label="首次配置向导"><div class="sw-side"><h2>配置合天</h2><ol>' +
      STEPS.map(function (s, i) { return '<li class="' + (i === at ? "is-on" : i < at ? "is-done" : "") + '"' + (i === at ? ' aria-current="step"' : "") + ">" + (i + 1) + ". " + s[1] + "</li>"; }).join("") +
      '</ol></div><div class="sw-main"><div class="sw-body">' + VIEWS[state.at]() +
      '<div role="alert">' + (state.note ? note(esc(state.note.text), state.note.bad ? "is-bad" : "is-ok") : "") + "</div></div>" +
      '<div class="sw-foot">' + footer() + "</div></div></div></div>";
    if (box) el().querySelector(".sw-body").scrollTop = top;
  }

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
  function secretValue(name) {
    var input = el().querySelector('[data-secret="' + name + '"]');
    return input ? input.value.trim() : "";
  }

  var SAVES = {
    mode: function () {
      return changed(["mode"]) ? put("/api/setup/settings", { mode: state.form.mode, confirm: state.form.confirm }) : true;
    },
    gateway: function () {
      var keys = ["terminal", "host", "port", "client_id"], f = state.form;
      return changed(keys) ? put("/api/setup/settings", { terminal: f.terminal, host: f.host, port: f.port, client_id: f.client_id }) : true;
    },
    timezone: function () {
      return changed(["timezone"]) ? put("/api/setup/settings", { timezone: state.form.timezone }) : true;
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
      if (state.data.settings.mode !== "live") return true;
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
      var key = secretValue("gemini-api-key");
      return key ? put("/api/setup/secret", { name: "gemini-api-key", value: key }) : true;
    }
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
      paint();
      if (!el().contains(document.activeElement)) (act && el().querySelector('[data-sw="' + act + '"]') || el().querySelector("h3")).focus();
    });
  }

  function peopleCall(url, method, body) {
    return api(url, method, body).then(function (r) { return takePeople(r) || fail(r); });
  }

  function renamePerson(id, name) { return peopleCall("/api/bookkeeping/people/" + encodeURIComponent(id), "PUT", { name: name }); }
  function addPerson(name) { return peopleCall("/api/bookkeeping/people", "POST", { name: name, role: "" }); }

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
    return api("/api/setup/test-connection", "POST", { host: f.host, port: f.port, client_id: f.client_id, mode: f.mode }).then(function (r) {
      if (!r.ok) return fail(r);
      state.probe = r;
      return true;
    });
  }

  function move(delta) { state.note = null; go(STEPS[index() + delta][0]); }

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
    done: function () { run(function () { return finish(false); }); },
    restart: function () { run(function () { return finish(true); }); },
    probe: function () { run(probe); },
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
    /* 还是标准端口时才跟着换；自己填过的不动。 */
    var ports = Object.keys(DEFAULT_PORTS).map(function (k) { return DEFAULT_PORTS[k]; });
    if (ports.indexOf(Number(state.form.port)) >= 0 && !state.data.locked.port) state.form.port = DEFAULT_PORTS[state.form.mode + "/" + state.form.terminal];
  }

  function bind() {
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
      if (t.name === "sw-mode") { state.form.mode = t.value; paint(); }
      else if (t.getAttribute("data-f") === "terminal") { state.form.terminal = t.value; autoPort(); state.probe = null; paint(); }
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
  root.SetupWizard = { open: open };
})(typeof window !== "undefined" ? window : globalThis);
