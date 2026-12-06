(function () {
  var root = typeof window !== "undefined" ? window : globalThis;

  function esc(value) {
    if (typeof window !== "undefined" && window.DeskCore) return window.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function money(value) {
    var number = Number(value);
    if (!isFinite(number)) return "—";
    return number.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function sideCell(side) {
    if (side === "BUY") return "买";
    if (side === "SELL") return "卖";
    return side || "";
  }

  function typeCell(orderType) {
    if (orderType === "MKT") return "市价";
    if (orderType === "STP LMT") return "止损限价";
    if (orderType === "LMT") return "限价";
    return orderType || "限价";
  }

  function priceCell(row) {
    if (row.order_type === "MKT") return "市价";
    return money(row.limit_price);
  }

  function moneyCell(row) {
    var amount = Number(row.notional_usd);
    if (row.order_type === "MKT" && !(amount > 0)) return "市价";
    if (!(amount >= 0)) return "—";
    return money(amount);
  }

  function remainCell(row) {
    if (row.state !== "DRAFT" && row.state !== "PENDING_CONFIRM") return "—";
    return row.expiry_zh || "—";
  }

  function csrfInput() {
    var tok = "";
    if (root.DeskCore && root.DeskCore.csrfToken) tok = root.DeskCore.csrfToken();
    else if (typeof document !== "undefined" && document.querySelector) {
      var meta = document.querySelector('meta[name="ibkr-csrf"]');
      tok = meta && meta.getAttribute ? String(meta.getAttribute("content") || "").trim() : "";
    }
    return '<input type="hidden" name="csrf_token" value="' + esc(tok) + '">';
  }

  function pendingActions(row, returnPage) {
    if (row.state !== "DRAFT" && row.state !== "PENDING_CONFIRM") return "—";
    var id = esc(row.id);
    return (
      '<div class="draft-row-actions"><button type="button" class="btn" data-confirm-for="' +
      id +
      '" data-symbol="' +
      esc(row.symbol) +
      '" data-side="' +
      esc(row.side) +
      '" data-qty="' +
      esc(row.qty) +
      '" data-type="' +
      esc(row.order_type) +
      '" data-price="' +
      esc(row.limit_price) +
      '" data-notional="' +
      esc(row.notional_usd) +
      '" data-short-id="' +
      esc(row.short_id) +
      '" data-action="submit">确认</button><form method="post" action="/actions/veto/' +
      id +
      '" class="inline">' +
      csrfInput() +
      '<input type="hidden" name="return_page" value="' +
      esc(returnPage || "orders") +
      '"><button class="btn" type="submit">否决</button></form></div>'
    );
  }

  function openActions(row) {
    var common =
      ' data-confirm-for="' +
      esc(row.id) +
      '" data-symbol="' +
      esc(row.symbol) +
      '" data-side="' +
      esc(row.side) +
      '" data-qty="' +
      esc(row.qty) +
      '" data-type="' +
      esc(row.order_type) +
      '" data-price="' +
      esc(row.limit_price) +
      '" data-notional="' +
      esc(row.notional_usd) +
      '" data-order-id="' +
      esc(row.ib_order_id || "") +
      '" data-short-id="' +
      esc(row.short_id) +
      '" data-tif="' +
      esc(row.tif || "DAY") +
      '"';
    var amend = row.state === "FILLED" ? "" : '<button type="button" class="btn"' + common + ' data-action="amend">确认改价</button>';
    return (
      '<div class="draft-row-actions"><button type="button" class="btn"' +
      common +
      ' data-action="cancel">确认撤单</button>' +
      amend +
      "</div>"
    );
  }

  function rowHtml(row, mode, returnPage) {
    var actions = mode === "open" ? openActions(row) : pendingActions(row, returnPage);
    var cells = [
      row.short_id || "",
      row.symbol || "",
      sideCell(row.side),
      row.qty,
      typeCell(row.order_type),
      priceCell(row),
      moneyCell(row),
      remainCell(row),
      row.state_zh || "",
    ];
    return (
      '<tr data-draft-id="' +
      esc(row.id) +
      '">' +
      cells
        .map(function (cell) {
          return "<td>" + esc(cell) + "</td>";
        })
        .join("") +
      "<td>" +
      actions +
      "</td></tr>"
    );
  }

  function bodyHtml(rows, mode, returnPage, empty) {
    if (!rows || !rows.length) {
      return '<tr class="empty-row"><td colspan="10" class="muted">' + esc(empty) + "</td></tr>";
    }
    return rows
      .map(function (row) {
        return rowHtml(row, mode, returnPage);
      })
      .join("");
  }

  function setBody(id, html) {
    var node = document.getElementById(id);
    if (node) node.innerHTML = html;
  }

  function fillBodies(pending, openRows, aiRows, rulesBanner) {
    var pendingEmpty = rulesBanner ? "规则未启用，没有待确认草稿。" : "没有待确认草稿。";
    setBody("draft-pending", bodyHtml(pending, "pending", "drafts", pendingEmpty));
    setBody("draft-open", bodyHtml(openRows, "open", "drafts", "没有已提交、还可以撤或改的单。"));
    setBody("ai-draft-body", bodyHtml(aiRows, "ai", "ai-drafts", "没有 AI 草稿"));
  }

  function boot() {
    var cancelAllBtn = document.getElementById("orders-global-cancel");
    if (cancelAllBtn) {
      cancelAllBtn.addEventListener("click", function () {
        if (root.OrderHub && root.OrderHub.globalCancel) {
          root.OrderHub.globalCancel();
        } else if (root.OrderModal && root.OrderModal.openGlobalCancel) {
          root.OrderModal.openGlobalCancel();
        }
      });
    }
  }

  root.OrderPage = {
    fillBodies: fillBodies,
    tableRows: function (rows, mode) {
      return bodyHtml(rows, mode, "orders", "");
    },
    estimated: function (qty, price, multiplier) {
      var mult = Number(multiplier || 1);
      if (!(mult > 0)) mult = 1;
      if (!(qty > 0) || !(price > 0)) return null;
      return Math.abs(qty) * price * mult;
    },
  };

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
    else boot();
  }
})();
