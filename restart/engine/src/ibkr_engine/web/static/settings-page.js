/* 设置页：左边六类，右边是这一类的框。框都在 #page-status 里，用 data-set 标明归哪一类；
   出站节奏（#pacing）和说明（#help）是单独的页，共用左边这一栏。旧网址 #risk、#reports 在这里转走。 */
(function (root) {
  "use strict";

  var CATS = [
    { id: "features", label: "功能" },
    { id: "trade", label: "交易" },
    { id: "account", label: "账户" },
    { id: "text", label: "文字" },
    { id: "system", label: "系统" },
    { id: "diag", label: "诊断" }
  ];
  /* 一类里不止一页的，右边顶上再分两格 */
  var SUBS = {
    system: [{ page: "status", label: "常规", hash: "#status?tab=system" }, { page: "help", label: "说明", hash: "#help" }],
    diag: [{ page: "status", label: "状态", hash: "#status?tab=diag" }, { page: "pacing", label: "出站节奏", hash: "#pacing" }]
  };

  function hash() { return String((root.location && root.location.hash) || ""); }
  function pageOf(h) { return h.replace(/^#/, "").split(/[?&\/]/)[0]; }
  /* 只写 #status 的旧链接看的是状态，归诊断 */
  function catOf(page) {
    if (page === "pacing") return "diag";
    if (page === "help") return "system";
    var m = hash().match(/^#status\?(?:.*&)?tab=(\w+)/);
    return m && CATS.some(function (c) { return c.id === m[1]; }) ? m[1] : "diag";
  }

  function link(on, h, label) {
    return '<a href="' + h + '"' + (on ? ' class="on" aria-current="page"' : "") + ">" + label + "</a>";
  }

  function part(sec, host, cls, tag) {
    var el = sec.querySelector("." + cls);
    if (!el) {
      el = root.document.createElement(tag);
      el.className = cls;
      host.insertBefore(el, host.firstChild);
    }
    return el;
  }

  function render() {
    ["status", "pacing", "help"].forEach(function (page) {
      var sec = root.document.getElementById("page-" + page);
      if (!sec) return;
      var cat = catOf(page), subs = SUBS[cat];
      var nav = part(sec, sec, "set-nav", "nav");
      nav.setAttribute("aria-label", "设置");
      nav.innerHTML = CATS.map(function (c) { return link(c.id === cat, "#status?tab=" + c.id, c.label); }).join("");
      var sub = part(sec, sec.querySelector(".panel"), "set-sub", "div");
      sub.hidden = !subs;
      sub.innerHTML = subs ? '<div class="pr-seg">' + subs.map(function (s) { return link(s.page === page, s.hash, s.label); }).join("") + "</div>" : "";
      Array.prototype.forEach.call(sec.querySelectorAll("[data-set]"), function (box) {
        box.classList.toggle("set-off", box.getAttribute("data-set") !== cat);
      });
    });
  }

  /* 打开某个框：先切到它那一类，再滚过去。AI、语音和旧链接都走这里 */
  function showBox(id) {
    var el = root.document.getElementById(id);
    var home = el && el.closest("[data-set]");
    if (!home) return false;
    if (pageOf(hash()) === "status" && catOf("status") !== home.getAttribute("data-set")) {
      root.history.replaceState(null, "", "#status?tab=" + home.getAttribute("data-set"));
      render();
    }
    el.scrollIntoView({ behavior: "smooth", block: "start" });
    return true;
  }

  function whenReady(fn) {
    if (root.document.readyState === "loading") root.document.addEventListener("DOMContentLoaded", fn);
    else setTimeout(fn, 0);
  }

  /* 比别的脚本先听到换页，它们读到的已经是新网址 */
  function route() {
    var page = pageOf(hash());
    if (page === "risk") {
      root.history.replaceState(null, "", "#positions");
      whenReady(function () { root.DeskBooksOverview.openMargin(); });
    } else if (page === "reports") {
      root.history.replaceState(null, "", "#returns");
      whenReady(function () { root.DeskSystemHub.openDaily(); });
    }
    render();
  }

  root.SettingsPage = { showBox: showBox, render: render };
  root.addEventListener("hashchange", route);
  route();
})(typeof window !== "undefined" ? window : globalThis);
