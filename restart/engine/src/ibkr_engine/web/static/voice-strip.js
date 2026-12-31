/* 按住空格说话的小条（window.VoiceStrip）：声波、听到的字、回答都在底下这一条里，读完自己收。大对话框开着时不用它。只显示，不碰报单接口。 */
(function (root) {
  "use strict";

  var ASK_MS = 60000;   // 追问等多久没人答就收
  var turnNo = 0;
  var hideTimer = null, readTimer = null;
  var hover = false, hideAt = 0;

  function $(id) { return typeof document !== "undefined" ? document.getElementById(id) : null; }

  function build() {
    var el = $("voice-strip");
    if (el) return el;
    el = document.createElement("div");
    el.id = "voice-strip";
    el.className = "voice-strip";
    el.hidden = true;
    el.innerHTML = '<div class="vs-heard" data-vs="heard"></div><div class="vs-text" data-vs="text"></div>' +
      '<div class="vs-rec" data-vs="rec"><canvas id="voice-strip-wave" width="180" height="28"></canvas><span class="vs-live" data-vs="live"></span><span class="num" data-vs="time"></span></div>' +
      '<div class="vs-acts" data-vs="acts"><span class="vs-bars" data-vs="bars"><i></i><i></i><i></i><i></i><i></i></span><span data-vs="note"></span><span class="vs-gap"></span>' +
      '<button type="button" data-vs-do="stop" data-ai-exempt="ai-input-guard">停</button><button type="button" data-vs-do="cancel" data-ai-exempt="ai-input-guard">取消</button><button type="button" data-vs-do="expand" data-ai-exempt="ai-input-guard">展开</button></div>';
    document.body.appendChild(el);
    el.addEventListener("mousedown", function (ev) { ev.preventDefault(); });  // 焦点留在页面上，下一次按空格才有用
    el.addEventListener("mousemove", function (ev) { if (ev.movementX || ev.movementY) { hover = true; clearTimeout(hideTimer); } });  // 小条弹在鼠标底下不算，动了才算
    el.addEventListener("mouseleave", function () { hover = false; if (hideAt) hideIn(Math.max(1500, hideAt - Date.now())); });
    el.addEventListener("click", function (ev) {
      var btn = ev.target.closest("[data-vs-do]"), act = btn && btn.getAttribute("data-vs-do");
      if (!act) return;
      if (act === "stop") { quiet(); reading(false); hideIn(4000); return; }
      if (act === "expand") { drop(); if (root.DeskAI && root.DeskAI.setPetCollapsed) root.DeskAI.setPetCollapsed(false, true); return; }
      close();
    });
    return el;
  }

  function part(name) { return build().querySelector('[data-vs="' + name + '"]'); }
  function put(name, text) { var el = part(name); el.textContent = text || ""; el.hidden = !text; }
  function button(name, on) { build().querySelector('[data-vs-do="' + name + '"]').hidden = !on; }
  function quiet() { if (root.DeskAI && root.DeskAI.stopSpeaking) root.DeskAI.stopSpeaking(); }

  function reading(on) {
    part("bars").hidden = !on;
    put("note", on ? "正在读" : "");
    button("stop", on);
  }

  function hideIn(ms) {
    clearTimeout(hideTimer);
    hideAt = Date.now() + ms;
    if (!hover) hideTimer = setTimeout(close, ms);
  }

  /* 收起小条，不管朗读（展开成大框、弹出确认框时用） */
  function drop() {
    turnNo += 1;
    clearTimeout(hideTimer); clearInterval(readTimer);
    hideAt = 0; hover = false;
    var el = $("voice-strip");
    if (!el || el.hidden) return;
    if (el.className.indexOf("is-ask") >= 0 && root.DeskAI && root.DeskAI.clearVoiceProbe) root.DeskAI.clearVoiceProbe();
    el.hidden = true;
    if (root.DeskCore && root.DeskCore.popEsc) root.DeskCore.popEsc("voice-strip");
  }
  function close() { if ($("voice-strip") && !$("voice-strip").hidden) quiet(); drop(); }

  /* 浮动的输入条开着时，小条让到它上面 */
  function place(el) {
    var mask = $("ai-mask"), box = mask && !mask.hidden && mask.getAttribute("data-ai-layout") === "floating" && mask.getBoundingClientRect();
    el.style.bottom = box ? Math.max(24, Math.round(root.innerHeight - box.top + 10)) + "px" : "";
  }

  function plain(md) {
    return String(md || "").replace(/```[\s\S]*?```/g, " ").replace(/[`*#>|]/g, "").replace(/\s+/g, " ").trim();
  }

  /* 大对话框的回答区没开，就用小条 */
  function wanted() {
    var mask = $("ai-mask"), sheet = $("ai-sheet");
    return !(mask && !mask.hidden && sheet && !sheet.hidden);
  }

  function begin() {
    var el = build(), my = ++turnNo, shownAt = 0, body = "";
    clearTimeout(hideTimer); clearInterval(readTimer);
    hideAt = 0;
    if (el.hidden && root.DeskCore && root.DeskCore.pushEsc) root.DeskCore.pushEsc("voice-strip", close);
    el.hidden = false;
    el.className = "voice-strip is-rec";
    place(el);
    put("heard", ""); put("text", ""); put("live", ""); reading(false);
    button("cancel", false); button("expand", false);
    part("rec").hidden = false; part("acts").hidden = true;

    function on(fn) { return function (a, b) { if (my === turnNo) fn(a, b); }; }
    function card(kind) {
      el.className = "voice-strip is-card" + (kind ? " " + kind : "");
      part("rec").hidden = true;
      part("acts").hidden = false;
    }
    function answer(md) {
      body = plain(md);
      if (!body) return;
      if (!shownAt) {
        shownAt = Date.now();
        card("");
        button("expand", true);
        readTimer = setInterval(on(function () { reading(!!(root.DeskAITts && root.DeskAITts.isPlaying && root.DeskAITts.isPlaying())); }), 250);
      }
      put("text", body);
    }
    var turn = {
      canvas: $("voice-strip-wave"),
      time: on(function (sec) { put("time", Math.floor(sec / 60) + ":" + ("0" + Math.floor(sec % 60)).slice(-2)); }),
      interim: on(function (text) { put("live", text); }),
      heard: on(function (text) { put("heard", text); }),
      thinking: on(function () { card("is-wait"); put("text", "在想…"); part("acts").hidden = true; }),
      answer: on(answer),
      fail: on(function (msg) { shownAt = 0; clearInterval(readTimer); card("is-err"); reading(false); put("text", plain(msg)); button("expand", false); part("acts").hidden = true; hideIn(6000); }),
      close: on(drop),
      done: on(function (info) {
        var d = info || {};
        if (d.hasModal || d.panelExpanded || d.aborted || d.voiceCtrl === "empty" || d.voiceCtrl === "stop") { drop(); return; }
        if (d.ok === false && !d.cancelled) { turn.fail(d.error || "没听清，再说一遍"); return; }
        answer(d.reply);
        clearInterval(readTimer); reading(false);
        if (!body) { drop(); return; }
        if (d.needClarify) {
          card("is-ask"); put("note", "按住空格回答"); button("cancel", true); button("expand", false);
          hideIn(ASK_MS);
          return;
        }
        // 没读出声时按字数留够看的时间
        hideIn(d.isPureNav ? 2500 : Math.max(5000, Math.min(20000, 3000 + body.length * 150) - (Date.now() - shownAt)));
      }),
    };
    return turn;
  }

  root.VoiceStrip = { begin: begin, wanted: wanted, close: close };
})(typeof window !== "undefined" ? window : globalThis);
