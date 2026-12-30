/* 向导里的旺财：说一句或打一句，它把框填上。它只填，保存要本人点或说「下一步」「确认」。
   页面状态归 setup-wizard.js；这里管对话栏、录音，和「一口气说完」时的总览。 */
(function (root) {
  "use strict";

  var ASKS = {
    gateway: "用 IB Gateway 还是 TWS？登录实盘还是模拟盘？",
    trading: "有不明白的可以问我。",
    timezone: "你在哪个城市？",
    features: "想用哪些功能？",
    people: "你怎么称呼？有人和你合用账户吗？",
    flex: "令牌和编号要你自己填。不懂可以问我。",
    news: "密钥要你自己填。不懂可以问我。",
    push: "地址要你自己填。不懂可以问我。",
    finish: "都看一遍，没问题就进入面板。"
  };
  var FIRST = "也可以一口气说完，比如：用 IB Gateway 登录实盘，人在上海，打开新闻和自动交易。";
  var MAX_MS = 15000;
  var ORDERS = [[/^(好的?[，,]?)?(下一步|继续)[。！!]?$/, "next"], [/^跳过(这步|这一步)?[。！!]?$/, "skip"], [/^(返回|上一步)[。！!]?$/, "back"], [/^确认[。！!]?$/, "confirm"]];
  var talk = { said: "", reply: "", bad: false, draft: "", plan: null, busy: false, told: false };
  var rec = null, wiz = null;

  function esc(v) { return root.DeskCore.esc(v); }
  function order(text) {
    var hit = ORDERS.filter(function (o) { return o[0].test(String(text).trim()); })[0];
    return hit ? hit[1] : "";
  }
  function count(fill) { return Object.keys(fill.settings).length + Object.keys(fill.features).length + (fill.me ? 1 : 0) + fill.people.length; }
  /* 这次填的东西落在哪几步。 */
  function touched(fill) {
    var s = fill.settings, out = [];
    if ("terminal" in s || "port" in s) out.push("gateway");
    if ("timezone" in s) out.push("timezone");
    if (Object.keys(fill.features).length) out.push("features");
    if (fill.me || fill.people.length) out.push("people");
    return out;
  }
  function merge(a, b) {
    return { settings: Object.assign({}, a.settings, b.settings), features: Object.assign({}, a.features, b.features), me: b.me || a.me,
      people: a.people.concat(b.people).filter(function (n, i, all) { return all.indexOf(n) === i; }) };
  }

  function rows(fill) {
    var s = fill.settings, on = [], off = [];
    wiz.data().features.forEach(function (f) { if (f.name in fill.features) (fill.features[f.name] ? on : off).push(f.label); });
    return [
      s.terminal && ["程序", s.terminal === "tws" ? "TWS" : "IB Gateway"], s.port && ["端口", s.port + ({ 4001: "（实盘）", 7496: "（实盘）", 4002: "（模拟盘）", 7497: "（模拟盘）" }[s.port] || "")],
      s.timezone && ["时区", s.timezone], on.length && ["打开", on.join("、")], off.length && ["关掉", off.join("、")],
      fill.me && ["你的名字", fill.me], fill.people.length && ["一起分账", fill.people.join("、")]
    ].filter(Boolean);
  }

  function html(step) {
    if (step === "welcome" || step === "ai") return "";
    var line = talk.busy ? "正在想…" : rec ? "在听，说完点「停」" : talk.reply || (ASKS[step] || "") + (talk.told ? "" : " " + FIRST);
    return '<div class="sw-dog">' +
      (talk.plan ? '<div class="sw-plan"><table class="sw-sum"><tbody>' + rows(talk.plan).map(function (r) { return "<tr><th>" + r[0] + "</th><td>" + esc(r[1]) + "</td></tr>"; }).join("") +
        '</tbody></table><div class="sw-row"><span class="sw-sp"></span><button type="button" class="sw-btn is-text" data-dog="drop">不要</button><button type="button" class="sw-btn is-primary" data-dog="confirm">确认</button></div></div>' : "") +
      '<p role="status"' + (talk.bad ? ' class="is-bad"' : "") + "><strong>旺财</strong>" + (talk.said && !talk.busy && !rec ? "<em>「" + esc(talk.said) + "」</em>" : "") + esc(line) + "</p>" +
      '<form class="sw-row" data-dog-form><button type="button" class="sw-btn' + (rec ? " is-rec" : "") + '" data-dog="mic"' + (talk.busy ? " disabled" : "") + ">" + (rec ? "停" : "说话") + "</button>" +
      '<input class="sw-in" data-dog-text aria-label="对旺财说" placeholder="说一句，或在这里打字" autocomplete="off" maxlength="400" value="' + esc(talk.draft) + '"' + (rec || talk.busy ? " disabled" : "") + ">" +
      '<button type="submit" class="sw-btn"' + (rec || talk.busy ? " disabled" : "") + ">发送</button></form></div>";
  }

  function say(text, bad) { talk.reply = text; talk.bad = !!bad; }
  /* 换了一步：上一步的问答收起来，还没确认的总览留着。 */
  function moved() { talk.said = talk.reply = talk.draft = ""; talk.bad = false; }
  function reset() { stopRec(true); moved(); talk.plan = null; talk.busy = talk.told = false; }

  function obey(what) {
    if (what === "confirm") { if (!talk.plan) return false; confirm(); return true; }
    wiz.act(what);
    return true;
  }

  function send(body) {
    talk.busy = true;
    talk.bad = false;
    talk.said = "";
    wiz.paint();
    var from = wiz.step();
    return root.DeskCore.apiJson("/api/setup/assist", { method: "POST", json: Object.assign({ step: from, form: wiz.form() }, body) }).then(function (r) {
      talk.busy = false;
      if (!wiz.isOpen()) return;
      if (!r.ok) { talk.draft = /[\x21-\x7e]{20,}/.test(body.text || "") ? "" : body.text || "";  // 像密钥的不留在框里
        say(r.error || "没有成功，再试一次。", true); wiz.paint(); return; }
      talk.told = true;
      talk.said = r.heard;
      var what = order(r.heard);
      if (what && obey(what)) return;
      take(r, from === wiz.step());
      wiz.paint();
      focus();
    });
  }

  /* 只说了眼前这一步：直接填进框。说了别的步骤：放进总览，确认了再存。 */
  function take(r, same) {
    var fill = r.fill, owners = wiz.data().features.filter(function (f) { return f.name === "owners"; })[0], where;
    /* 说了别人的名字就是要分账。 */
    if (fill.people.length && owners && !owners.on && !owners.locked) fill.features.owners = true;
    where = touched(fill);
    if (!count(fill)) { say(r.reply || "没听明白，换个说法试试。"); return; }
    if (!talk.plan && same && where.length === 1 && where[0] === wiz.step() && fill.people.length < 2) {
      wiz.fill(fill);
      say("填好了，对的话说「下一步」。" + (r.reply || ""));
      return;
    }
    talk.plan = talk.plan ? merge(talk.plan, fill) : fill;
    say("记下了这些，对的话说「确认」。" + (r.reply || ""));
  }

  function confirm() {
    var plan = talk.plan;
    talk.plan = null;
    wiz.save(plan).then(function (ok) {
      if (ok) say("存好了。" + (wiz.step() === "gateway" ? "现在打开 Gateway 登录，再点「测试连接」。" : "")); else talk.plan = plan;
      wiz.paint();
    });
  }

  function focus() { var i = document.querySelector("[data-dog-text]"); if (i) i.focus(); }

  /* ---------- 录音 ---------- */

  function stopRec(drop) {
    if (!rec) return;
    rec.drop = !!drop;
    clearTimeout(rec.timer);
    if (rec.media && rec.media.state !== "inactive") rec.media.stop();
    else rec = null;
  }
  function startRec() {
    var nav = root.navigator;
    if (!nav.mediaDevices || typeof MediaRecorder === "undefined") { say("这个浏览器不能录音，打字也一样。", true); wiz.paint(); return; }
    var mine = rec = { media: null, timer: 0, drop: false };
    wiz.paint();
    nav.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } }).then(function (stream) {
      var off = function () { stream.getTracks().forEach(function (t) { t.stop(); }); };
      if (rec !== mine) { off(); return; }
      var kind = ["audio/webm;codecs=opus", "audio/mp4"].filter(function (m) { return MediaRecorder.isTypeSupported(m); })[0];
      var chunks = [], media = mine.media = kind ? new MediaRecorder(stream, { mimeType: kind }) : new MediaRecorder(stream);
      media.ondataavailable = function (ev) { if (ev.data.size) chunks.push(ev.data); };
      media.onstop = function () {
        off();
        if (rec === mine) rec = null;
        if (mine.drop) return;
        var reader = new FileReader();
        reader.onload = function () { send({ audio: String(reader.result).split(",")[1] || "", mime: media.mimeType }); };
        reader.readAsDataURL(new Blob(chunks, { type: media.mimeType }));
      };
      media.start();
      mine.timer = setTimeout(function () { stopRec(false); }, MAX_MS);
    }).catch(function () {
      if (rec === mine) rec = null;
      say("没有拿到麦克风权限，打字也一样。", true);
      wiz.paint();
    });
  }

  function click(what) {
    if (what === "mic") { if (rec) stopRec(false); else startRec(); }
    else if (what === "drop") { talk.plan = null; say("好，不要了。"); wiz.paint(); }
    else if (what === "confirm") confirm();
  }

  function bind(box, wizard) {
    wiz = wizard;
    box.addEventListener("click", function (ev) {
      var b = ev.target.closest && ev.target.closest("[data-dog]");
      if (b && !b.disabled) click(b.getAttribute("data-dog"));
    });
    box.addEventListener("input", function (ev) { if (ev.target.hasAttribute("data-dog-text")) talk.draft = ev.target.value; });
    box.addEventListener("submit", function (ev) {
      if (!ev.target.hasAttribute("data-dog-form")) return;
      ev.preventDefault();
      var text = talk.draft.trim(), what = order(text);
      if (!text || talk.busy) return;
      talk.draft = "";
      if (!what || !obey(what)) send({ text: text });
    });
  }

  root.SetupAssist = { html: html, bind: bind, moved: moved, reset: reset, order: order, touched: touched, merge: merge };
})(typeof window !== "undefined" ? window : globalThis);
