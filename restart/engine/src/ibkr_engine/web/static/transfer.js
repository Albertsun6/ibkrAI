/* 导出、导入：把合天整个搬到另一台电脑，密钥也带上。文件用密码加密。
   导入窗口和首次配置向导的第一步共用 fieldsHtml / send。密码只发给本机的合天，发完就清空。 */
(function (root) {
  "use strict";

  var ID = "hetian-transfer", MIN = 8;
  var off = 'data-ai-exempt="destructive"';

  function pass(name, label) {
    return '<label class="tf-row"><span>' + label + '</span><input class="dui-inp" type="password" autocomplete="new-password" data-tf="' + name + '" ' + off + "></label>";
  }
  function fieldsHtml(dir) {
    return dir === "import"
      ? '<label class="tf-row"><span>文件</span><input type="file" accept=".hetian" data-tf="file" ' + off + "></label>" + pass("pw", "密码")
      : pass("pw", "密码") + pass("again", "再输一次");
  }
  function val(box, name) { return box.querySelector('[data-tf="' + name + '"]'); }

  /* 返回 Promise，结果 {ok, error, ...}。不合格的不发出去 */
  function send(dir, box) {
    var pw = val(box, "pw").value, bad = "";
    if (dir === "import") bad = !val(box, "file").files[0] ? "先选文件" : !pw ? "先输密码" : "";
    else bad = pw.length < MIN ? "密码至少 " + MIN + " 位" : pw !== val(box, "again").value ? "两次密码不一样" : "";
    if (bad) return Promise.resolve({ ok: false, error: bad });
    if (dir !== "import") return root.DeskCore.apiJson("/api/transfer/export", { method: "POST", json: { password: pw } });
    var form = new FormData();
    form.append("password", pw);
    form.append("file", val(box, "file").files[0]);
    return root.fetch("/api/transfer/import", { method: "POST", body: form, headers: { "X-CSRF-Token": root.DeskCore.csrfToken() }, credentials: "same-origin" })
      .then(function (r) { return r.json(); }).catch(function () { return { ok: false, error: "没有传上去，请重试。" }; });
  }

  function canImport() { return document.getElementById("transfer-link").getAttribute("data-import") === "1"; }

  function open(dir) {
    dir = dir === "import" ? "import" : "export";
    if (dir === "import" && !canImport()) {
      root.DeskCore.toast("导入要在新电脑装好的合天里做", "warn");
      return { ok: false, error: "这台电脑上的合天不能导入，要在新电脑装好的合天里做" };
    }
    var U = root.DeskUI, core = root.DeskCore, old = document.getElementById(ID), el = document.createElement("div"), busy = false;
    if (old) old._close();
    function close() { if (busy) return; el.remove(); core.popEsc(ID); }
    var no = 'data-tf-no="1" data-ai-exempt="pure-visual"';
    el.id = ID;
    el._close = close;
    el.innerHTML = U.modal({
      title: dir === "import" ? "导入" : "导出", maskAttr: "data-tf-mask", closeAttr: no,
      bodyHtml: fieldsHtml(dir) + '<p class="dui-muted" role="status" data-tf-say>' + (dir === "import" ? "会换掉这台电脑上现有的数据，原来的先备份" : "忘了密码就打不开这个文件") + "</p>",
      footerHtml: U.button({ label: "取消", attr: no }) + U.button({ label: dir === "import" ? "导入" : "导出", primary: true, attr: "data-tf-yes " + off })
    });
    function say(text, bad) { var n = el.querySelector("[data-tf-say]"); n.textContent = text; n.className = bad ? "dui-warn-text" : "dui-muted"; }
    function go() {
      if (busy) return;
      busy = true;
      say(dir === "import" ? "正在导入…" : "正在导出…");
      send(dir, el).then(function (r) {
        busy = false;
        if (!r.ok) return say(r.error || "没有成功，请重试。", true);
        if (dir === "import") { close(); return root.DeskUpdater.waitForPackage(r.old_boot_id, "正在导入"); }
        el.querySelector(".dui-modal-body").innerHTML = '<p>已存到' + core.esc(r.folder) + "</p><b>" + core.esc(r.name) + "</b>";
        el.querySelector(".dui-modal-foot").innerHTML = U.button({ label: "好", primary: true, attr: no });
      });
    }
    el.addEventListener("click", function (ev) {
      if (ev.target.closest("[data-tf-yes]")) return go();
      if (ev.target.closest("[data-tf-no]") || ev.target.hasAttribute("data-tf-mask")) close();
    });
    el.addEventListener("keydown", function (ev) { if (ev.key === "Enter" && ev.target.getAttribute("data-tf")) go(); });
    document.body.appendChild(el);
    core.pushEsc(ID, close);
    el.querySelector("[data-tf]").focus();
    return { ok: true };
  }

  root.HetianTransfer = { open: open, fieldsHtml: fieldsHtml, send: send };
  document.addEventListener("click", function (ev) {
    var a = ev.target.closest && ev.target.closest("[data-open-transfer]");
    if (!a) return;
    ev.preventDefault();
    open(a.getAttribute("data-open-transfer"));
  });
})(typeof window !== "undefined" ? window : globalThis);
