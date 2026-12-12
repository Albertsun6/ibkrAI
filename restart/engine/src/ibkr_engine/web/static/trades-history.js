/* 兼容层（#trades -> #returns?tab=fills，ADR-0024 v11）：旧链接/函数统一转发至报告页「成交明细」。 */
(function (root) {
  "use strict";

  var state = {
    error: "",
    session: "all",
    trader: "all",
    symbol: "",
    data: null
  };

  function ui() { return root.DeskUI; }

  function render() {
    var host = typeof document !== "undefined" && document.getElementById("trades-root");
    var U = ui();
    if (!host || !U) return "";
    var topHtml = U.topPanel([
      U.inlineStats([{ label: "已合拢至报告", value: "成交明细", tip: "原独立历史页已按 ADR-0024 v11 并入报告页「成交明细」" }]) +
      '<div class="dui-spacer">' +
        U.button({ label: "前往成交明细", primary: true, attr: 'data-th-go="1"', tip: "跳转到 #returns?tab=fills" }) +
      "</div>"
    ]);
    var bodyHtml = state.error
      ? U.errorBlock({ message: state.error, retryAttr: 'data-th-retry="1"' })
      : '<div class="dui-empty">正在跳转到报告页「成交明细」…</div>';
    host.innerHTML = topHtml + bodyHtml;
    return host.innerHTML;
  }

  function openWithFilter(opts) {
    if (root.LedgerPage && typeof root.LedgerPage.openWithFilter === "function") {
      return root.LedgerPage.openWithFilter(opts);
    }
    render();
    if (root.location) root.location.hash = "#returns?tab=fills";
    return Promise.resolve();
  }

  root.TradesHistory = {
    open: function () { return openWithFilter({}); },
    openWithFilter: openWithFilter,
    render: render,
    refresh: function () {
      if (root.LedgerPage && typeof root.LedgerPage.refresh === "function") return root.LedgerPage.refresh();
      return Promise.resolve();
    },
    _state: state
  };
})(typeof window !== "undefined" ? window : globalThis);
