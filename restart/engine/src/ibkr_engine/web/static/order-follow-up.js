/* 提交后说不清发没发出去时，确认框跟着核对结果变（window.OrderFollowUp） */
(function (root) {
  "use strict";

  /* 发没发出去说不清：不给改了重下，等引擎核对完再把结果写上 */
  function followUp(draftId, box, btn, editBtn, alive) {
    if (editBtn) editBtn.style.display = "none";
    var bus = root.__PANEL_LIVE;
    if (!bus || !bus.subscribeSnapshot) return;
    var off = null, over = false;
    var stop = function () { over = true; if (off) off(); };
    off = bus.subscribeSnapshot(function (snap) {
      if (over) return;
      if (!alive()) { stop(); return; }
      var d = ((snap && snap.drafts) || []).find(function (x) { return x.id === draftId; });
      if (!d || d.unsure || d.state === "SUBMITTING") return;
      var gone = d.state === "CANCELLED" && !(Number(d.filled_qty) > 0);
      box.className = "otack";
      box.textContent = gone ? "核对完了：没生效，可以重新下单" : "核对完了：" + (d.state === "SUBMITTED" ? "已挂上" : d.state_zh);
      btn.textContent = gone ? "没生效" : "已核对";
      stop();
    });
    if (over && off) off();
  }

  root.OrderFollowUp = { start: followUp };
})(typeof window !== "undefined" ? window : globalThis);
