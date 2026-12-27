/* 功能开关（ADR-0039）：「设置 → 功能」的列表，和首次配置向导里的「要用哪些功能」共用。 */
(function (root) {
  "use strict";

  var BOX = "feature-settings-box";
  var LOCKS = { env: "由环境变量固定", file: "由启动时的配置文件固定" };

  function listHtml(features) {
    var esc = root.DeskCore.esc;
    return '<div class="ft-list">' + features.map(function (f) {
      return '<label class="ft-row"><input type="checkbox" data-feature="' + esc(f.name) + '" data-ai-exempt="pure-visual"' + (f.on ? " checked" : "") + (f.locked ? " disabled" : "") + ">" +
        "<span><strong>" + esc(f.label) + "</strong>" + (f.locked ? "<em>" + LOCKS[f.locked] + "</em>" : "") +
        "<span>" + esc(f.what) + "</span>" + (f.needs ? "<small>" + esc(f.needs) + "</small>" : "") + "</span></label>";
    }).join("") + "</div>";
  }

  /* 勾选和现状不一样的那几项。 */
  function changes(box, features) {
    var out = {};
    features.forEach(function (f) {
      var input = box.querySelector('[data-feature="' + f.name + '"]');
      if (input && !f.locked && input.checked !== f.on) out[f.name] = input.checked;
    });
    return out;
  }

  /* 当前页面是按旧的开关出的。 */
  function stale(features) {
    return features.some(function (f) { return f.on !== root.featureOn(f.name); });
  }

  function onPage() {
    var body = document.getElementById("feature-settings-body");
    if (!body) return;
    root.DeskCore.apiJson("/api/setup", {}).then(function (r) {
      if (!r.ok) { body.textContent = "功能列表读取失败：" + (r.error || "请刷新页面重试"); return; }
      body.innerHTML = listHtml(r.features);
      body.onchange = function (ev) {
        if (!ev.target.getAttribute("data-feature")) return;
        var inputs = body.querySelectorAll("input");
        Array.prototype.forEach.call(inputs, function (i) { i.disabled = true; });
        root.DeskCore.apiJson("/api/setup/features", { method: "PUT", json: changes(body, r.features) }).then(function (res) {
          if (!res.ok) { root.DeskCore.toast(res.error || "没有保存成功", "error"); onPage(); return; }
          /* 立即生效；刷新一次，让导航和页面跟上，再回到这里。 */
          try { sessionStorage.setItem("desk.focusBox", BOX); } catch (err) {}
          root.location.reload();
        });
      };
    });
  }

  try {
    if (sessionStorage.getItem("desk.focusBox") === BOX) root.__deskFocusBox = BOX;
    sessionStorage.removeItem("desk.focusBox");
  } catch (err) {}

  root.FeatureSettings = { listHtml: listHtml, changes: changes, stale: stale, onPage: onPage };
  /* 直接打开 #status 时，dashboard.js 已经先切过页了。 */
  if (typeof document !== "undefined" && /^#status/.test(root.location.hash)) {
    onPage();
    if (root.__deskFocusBox === BOX) { root.__deskFocusBox = ""; setTimeout(function () { document.getElementById(BOX).scrollIntoView({ block: "start" }); }, 60); }
  }
})(typeof window !== "undefined" ? window : globalThis);
