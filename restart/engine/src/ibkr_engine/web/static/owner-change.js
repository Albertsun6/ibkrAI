/* 归属修改统一流程（报告页与记账页共用）：先预览影响，动到别处时确认，保存后可撤销。 */
(function (root) {
  "use strict";

  var ESC_ID = "owner-change-modal";
  var BASE = "/api/bookkeeping/entries/batch-owner";
  var maskEl = null;
  var undoEl = null;
  var undoTimer = null;
  var busy = false;

  function ui() { return root.DeskUI; }

  /* 已实现行去掉归属后的稳定标识，与后端 round_trip_row_key 一致 */
  function rowKey(roundTripId) {
    var p = String(roundTripId || "").split("|");
    return p.slice(0, 4).concat(p.slice(5)).join("|");
  }
  function lotKey(id) { return String(id || "").split("|").slice(0, -1).join("|"); }

  /* 只改了用户点的那一行（且整行一起改）就直接保存；多选、连带别的行、持仓或拆行都要确认 */
  function needsConfirm(pv, scope) {
    var keys = (scope && scope.keys) || [];
    var hits = (pv.rows || []).concat(pv.lots || []);
    if (!hits.length) return false;
    return keys.length !== 1 || hits.length > 1 || hits[0].key !== keys[0] || !!hits[0].partial;
  }

  function rowsTable(U, title, rows, toName) {
    if (!rows.length) return "";
    return '<div class="small" style="margin:8px 0 4px;color:var(--c-text-2)">' + U.esc(title) + "（" + rows.length + "）</div>" +
      U.expandableTable({
        columns: [{ label: "日期" }, { label: "代码" }, { label: "方向" }, { label: "数量", align: "right" }, { label: "盈亏", align: "right" }, { label: "归属" }],
        rows: rows.map(function (r) {
          return { cells: [
            { html: U.esc(r.trade_date || "--") },
            { html: U.esc(r.symbol) },
            { html: U.esc(r.direction_zh || "--") },
            { html: U.fmtQty(r.qty) + (r.partial ? '<span class="dui-muted">/' + U.fmtQty(r.total_qty) + "</span>" : "") },
            { html: U.fmtNum(r.pnl_usd, true), cls: U.pnlCls(r.pnl_usd) },
            { html: U.esc((r.from_names || []).join("、") || "--") + " → " + U.esc(toName) }
          ] };
        }),
        emptyText: ""
      });
  }

  function renderConfirmHtml(pv) {
    var U = ui();
    var owners = (pv.owners || []).map(function (o) {
      return "<div>" + U.esc(o.name) + "：" + U.fmtNum(o.before_usd, true) + " → <strong>" + U.fmtNum(o.after_usd, true) + "</strong></div>";
    }).join("");
    var split = (pv.rows || []).some(function (r) { return r.partial; });
    return U.modal({
      wide: true,
      cls: "is-confirm",
      title: "改为「" + (pv.owner_name || pv.owner_id) + "」会一起变动",
      maskAttr: 'data-oc-cancel="1"',
      closeAttr: 'data-oc-cancel="1"',
      bodyHtml:
        rowsTable(U, "已实现", pv.rows || [], pv.owner_name) +
        rowsTable(U, "未平持仓", pv.lots || [], pv.owner_name) +
        (split ? '<div class="small dui-muted" style="margin-top:6px">数量带斜杠的行只有一部分换归属，会拆成两行。</div>' : "") +
        (owners ? '<div style="margin-top:10px"><div class="small" style="color:var(--c-text-2)">已实现合计（全部日期）</div>' + owners + "</div>" : "") +
        (pv.fees_change ? '<div class="small dui-muted" style="margin-top:6px">借券费或分红的分摊也会跟着变。</div>' : ""),
      footerHtml: U.button({ label: "取消", attr: 'data-oc-cancel="1"' }) + U.button({ label: "确认修改", primary: true, attr: 'data-oc-ok="1"' })
    });
  }

  function closeConfirm() {
    if (!maskEl) return;
    document.body.removeChild(maskEl);
    maskEl = null;
    if (root.DeskCore && root.DeskCore.popEsc) root.DeskCore.popEsc(ESC_ID);
  }

  function confirmChange(pv, onOk, onCancel) {
    closeConfirm();
    maskEl = document.createElement("div");
    maskEl.innerHTML = renderConfirmHtml(pv);
    maskEl.addEventListener("click", function (ev) {
      var t = ev.target;
      if (t.closest("[data-oc-ok]")) { closeConfirm(); onOk(); return; }
      if (t.hasAttribute("data-oc-cancel")) { closeConfirm(); onCancel(); }
    });
    document.body.appendChild(maskEl);
    if (root.DeskCore && root.DeskCore.pushEsc) root.DeskCore.pushEsc(ESC_ID, function () { closeConfirm(); onCancel(); });
  }

  function hideUndo() {
    clearTimeout(undoTimer);
    if (undoEl) { document.body.removeChild(undoEl); undoEl = null; }
  }

  function showUndo(ctx, message, changeId) {
    hideUndo();
    if (!changeId) { ctx.toast(message); return; }
    undoEl = document.createElement("div");
    undoEl.className = "dc-toast on";
    undoEl.setAttribute("role", "status");
    undoEl.innerHTML = "<span>" + ui().esc(message) + "</span> " + ui().button({ label: "撤销", attr: 'data-oc-undo="1"' });
    undoEl.addEventListener("click", function (ev) {
      if (!ev.target.closest("[data-oc-undo]")) return;
      hideUndo();
      ctx.apiJson(BASE + "/undo", { method: "POST", json: { change_id: changeId } }).then(function (r) {
        if (r && r.ok) { ctx.toast("已撤销，归属恢复到修改前"); ctx.onUndone(); }
        else ctx.toast((r && r.error) || "撤销失败", "error");
      });
    });
    document.body.appendChild(undoEl);
    undoTimer = setTimeout(hideUndo, 15000);
  }

  function savedMessage(pv, targets) {
    var n = (pv.rows || []).length, m = (pv.lots || []).length;
    if (n || m) return "已改为「" + pv.owner_name + "」：" + [n ? "已实现 " + n + " 行" : "", m ? "持仓 " + m + " 项" : ""].filter(Boolean).join("，");
    var onlyOrders = targets.every(function (t) { return t.kind === "exec" || t.kind === "close_leg"; });
    return onlyOrders ? "已改这张单的归属；盈亏跟随开仓单，没有变化" : "归属已更新并同步";
  }

  /* ctx: { apiJson, toast, onSaved(res), onCancel(), onUndone() }；scope.keys 为用户直接点选的行 */
  function submit(ctx, targets, ownerId, scope) {
    if (!targets.length || !ownerId) return Promise.resolve();
    if (busy) { ctx.toast("上一次归属修改还没处理完"); ctx.onCancel(); return Promise.resolve(); }
    busy = true;
    hideUndo();
    ctx.toast("正在核对影响范围…");
    var body = { targets: targets, owner_id: ownerId };
    function done() { busy = false; }
    function fail(r) { ctx.toast((r && r.error) || "改属失败", "error"); ctx.onCancel(); }
    function save(pv) {
      return ctx.apiJson(BASE, { method: "POST", json: body }).then(function (r) {
        if (!r || !r.ok) { fail(r); return; }
        ctx.onSaved(r);
        showUndo(ctx, savedMessage(pv, targets), r.change_id);
      });
    }
    return ctx.apiJson(BASE + "/preview", { method: "POST", json: body }).then(function (pv) {
      ctx.toast("");
      if (!pv || !pv.ok) { fail(pv); return; }
      if (!needsConfirm(pv, scope)) return save(pv);
      return new Promise(function (resolve) {
        confirmChange(pv, function () { resolve(save(pv)); }, function () { ctx.onCancel(); resolve(); });
      });
    }).then(done, function () { done(); fail(null); });
  }

  root.OwnerChange = { submit: submit, rowKey: rowKey, lotKey: lotKey, needsConfirm: needsConfirm, renderConfirmHtml: renderConfirmHtml };
})(typeof window !== "undefined" ? window : globalThis);
