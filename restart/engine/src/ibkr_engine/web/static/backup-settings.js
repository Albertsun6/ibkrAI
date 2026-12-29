/* 备份与恢复（ADR-0040）：只有安装包装出来的合天才有这一块。 */
(function (root) {
  "use strict";

  var busy = false;
  function $(id) { return document.getElementById(id); }
  function esc(v) { return root.DeskCore.esc(v); }
  function say(text, bad) { var n = $("backup-msg"); n.textContent = text || ""; n.style.color = bad ? "var(--danger, #c33)" : "var(--muted)"; }
  function size(n) { return n >= 1048576 ? (n / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1024)) + " KB"; }

  function paint(data) {
    $("backup-folder").textContent = data.folder;
    $("backup-list").innerHTML = data.backups.length ? data.backups.map(function (b) {
      return '<div class="bk-row"><span class="mono">' + esc(b.created_at) + "</span><span>" + esc(b.kind_zh) + '</span><span class="mono">' + size(b.size) + "</span>" +
        '<a class="btn" href="/api/backups/file/' + encodeURIComponent(b.name) + '" download data-ai-exempt="pure-visual">存到别处</a>' +
        '<button type="button" class="btn" data-restore="' + esc(b.name) + '" data-when="' + esc(b.created_at) + '" data-ai-exempt="destructive">恢复</button></div>';
    }).join("") : '<p class="small">还没有备份。</p>';
  }

  function load() {
    return root.DeskCore.apiJson("/api/backups", {}).then(function (r) { r.ok ? paint(r) : say(r.error || "备份列表读取失败", true); });
  }

  function run(text, work, done) {
    if (busy) return;
    busy = true;
    say(text);
    work().then(function (r) {
      busy = false;
      if (!r.ok) { say(r.error || "没有成功，请重试。", true); return; }
      done(r);
    });
  }

  function pick(file) {
    if (!file) return;
    var form = new FormData();
    form.append("file", file);
    run("正在检查这份备份…", function () {
      var csrf = document.querySelector('meta[name="ibkr-csrf"]').getAttribute("content");
      return fetch("/api/backups/import", { method: "POST", body: form, headers: { "X-CSRF-Token": csrf }, credentials: "same-origin" })
        .then(function (r) { return r.json(); }).catch(function () { return { ok: false, error: "没有传上去，请重试。" }; });
    }, function (r) { paint(r); say("已放进列表最上面，点它右边的「恢复」就会换上。"); });
  }

  function restore(btn) {
    root.DeskUI.confirm({
      title: "恢复备份", okLabel: "确认恢复", warn: true,
      bodyHtml: '<b class="dlg-hero-main">' + root.DeskCore.esc(btn.getAttribute("data-when")) + '</b><div class="dui-muted">现在的账本和设置会先备份；面板重启约半分钟。</div>',
      onOk: function () {
        run("正在恢复，请不要关电脑…", function () {
          return root.DeskCore.apiJson("/api/backups/restore", { method: "POST", json: { name: btn.getAttribute("data-restore") } });
        }, function (r) { busy = true; root.DeskUpdater.waitForPackage(r.old_boot_id, "正在恢复备份"); });
      }
    });
  }

  if (typeof document === "undefined" || !$("backup-box")) return;
  $("backup-now-btn").addEventListener("click", function () {
    run("正在备份…", function () { return root.DeskCore.apiJson("/api/backups", { method: "POST", json: {} }); }, function (r) { paint(r); say("备份好了。"); });
  });
  $("backup-import-btn").addEventListener("click", function () { $("backup-file").click(); });
  $("backup-file").addEventListener("change", function () { pick(this.files[0]); this.value = ""; });
  $("backup-list").addEventListener("click", function (ev) {
    var btn = ev.target.closest("[data-restore]");
    if (btn) restore(btn);
  });
  // 已经在这一页时再点菜单，地址没变，页面不会自己滚过去。
  document.querySelectorAll('[data-focus-box="backup-box"], [data-focus-box="version-info-box"]').forEach(function (link) {
    link.addEventListener("click", function () {
      setTimeout(function () { $(link.getAttribute("data-focus-box")).scrollIntoView({ behavior: "smooth", block: "start" }); }, 80);
    });
  });
  load();
})(typeof window !== "undefined" ? window : globalThis);
