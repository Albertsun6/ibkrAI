/* 挂单草稿卡片。字段来自快照里的 card_legs / short_id / max_loss_zh，和服务器渲染同一套。 */
(function (global) {
  "use strict";

  function esc(value) {
    if (global && global.DeskCore) return global.DeskCore.esc(value);
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function csrfInput() {
    var tok = "";
    if (global && global.DeskCore && global.DeskCore.csrfToken) tok = global.DeskCore.csrfToken();
    else if (typeof document !== "undefined" && document.querySelector) {
      var meta = document.querySelector('meta[name="ibkr-csrf"]');
      tok = meta && meta.getAttribute ? String(meta.getAttribute("content") || "").trim() : "";
    }
    return '<input type="hidden" name="csrf_token" value="' + esc(tok) + '">';
  }

  function fieldHtml(field, editable) {
    var css = field.origin === "user" ? "draft-field field-user" : "draft-field";
    var box =
      '<div class="' +
      css +
      '"><span class="field-label">' +
      esc(field.label) +
      '</span><span class="field-value">' +
      esc(field.value) +
      '</span><span class="field-mark">' +
      esc(field.origin_zh) +
      "</span>";
    if (editable && field.editable) {
      box +=
        '<input name="' +
        esc(field.name) +
        '" value="' +
        esc(field.raw) +
        '" inputmode="decimal" aria-label="' +
        esc(field.label) +
        '">';
    }
    return box + "</div>";
  }

  function legsHtml(legs, editable) {
    return (legs || [])
      .map(function (leg) {
        if (leg.absent) {
          return (
            '<section class="draft-leg" data-leg="' +
            esc(leg.role) +
            '"><h4>' +
            esc(leg.label) +
            '</h4><p class="small">无</p></section>'
          );
        }
        var fields = (leg.fields || [])
          .map(function (field) {
            return fieldHtml(field, editable);
          })
          .join("");
        return (
          '<section class="draft-leg" data-leg="' +
          esc(leg.role) +
          '"><h4>' +
          esc(leg.label) +
          " " +
          esc(leg.side_zh) +
          " " +
          esc(leg.type_zh) +
          '</h4><div class="draft-fields">' +
          fields +
          '</div><p class="small">数量 ' +
          esc(leg.qty_zh) +
          " · 金额 " +
          esc(leg.amount_zh) +
          (leg.order_id ? " · 订单号 " + esc(leg.order_id) : "") +
          "</p></section>"
        );
      })
      .join("");
  }

  function confirmButton(d, action, label, danger) {
    var children = (d.child_order_ids || []).join("、");
    var reasons = (d.hard_limit_reasons || []).join("；");
    var over = d.over_hard_limit && action === "submit" ? "1" : "0";
    var disabled = d.expired && action === "submit" ? " disabled" : "";
    return (
      '<button type="button" class="btn' +
      (danger ? " danger" : "") +
      '" data-confirm-for="' +
      esc(d.id) +
      '" data-action="' +
      esc(action) +
      '" data-symbol="' +
      esc(d.symbol) +
      '" data-side="' +
      esc(d.side) +
      '" data-qty="' +
      esc(d.qty) +
      '" data-type="' +
      esc(d.order_type) +
      '" data-price="' +
      esc(d.limit_price) +
      '" data-tif="' +
      esc(d.tif || "DAY") +
      '" data-notional="' +
      esc(d.notional_usd) +
      '" data-order-id="' +
      esc(d.ib_order_id || "") +
      '" data-children="' +
      esc(children) +
      '" data-margin="' +
      esc(d.whatif_margin || "提交时做 whatIf，拿不到就写拿不到") +
      '" data-preview="' +
      esc(d.confirm_summary || d.preview_zh || "") +
      '" data-short-id="' +
      esc(d.short_id || "") +
      '" data-over-limit="' +
      over +
      '" data-limit-reasons="' +
      esc(reasons) +
      '" data-limit-note="' +
      esc(d.hard_limit_note || "") +
      '" data-expired="' +
      (d.expired ? "1" : "0") +
      '" data-max-loss="' +
      esc(d.max_loss_zh || "无止损，亏损不封顶") +
      '"' +
      disabled +
      ">" +
      esc(label) +
      "</button>"
    );
  }

  function header(d) {
    var opt = "";
    if (d.sec_type === "OPT") {
      opt = " · " + esc(d.expiry) + " " + esc(d.strike) + " " + esc(d.right) + " × " + esc(d.multiplier);
    }
    return (
      '<article class="draft-card' +
      (d.expired ? " is-expired" : "") +
      '" data-draft-id="' +
      esc(d.id) +
      '" data-short-id="' +
      esc(d.short_id || "") +
      '"><header><strong>' +
      esc(d.symbol) +
      '</strong> <span class="mono">' +
      esc(d.side) +
      " " +
      esc(d.qty) +
      " " +
      esc(d.order_type) +
      " " +
      esc(d.limit_price) +
      " " +
      esc(d.tif || "DAY") +
      '</span> <span class="pill warn">' +
      esc(d.state_zh) +
      "</span>" +
      (d.quote_stale ? ' <span class="pill hot">行情过期</span>' : "") +
      (d.owner_marked_placed ? ' <span class="pill">已标记下单</span>' : "") +
      '</header><p class="small">短号 <strong class="draft-short-id">' +
      esc(d.short_id || "") +
      "</strong>。口头「可以」只确认这一张。草稿 " +
      esc(d.id) +
      " · 规则 " +
      esc(d.rule_id) +
      " · con_id " +
      esc(d.con_id) +
      opt +
      '</p><p class="small draft-expiry" data-expires-in="' +
      esc(d.expires_in_sec || 0) +
      '" data-expired="' +
      (d.expired ? "1" : "0") +
      '">' +
      esc(d.expiry_zh || "") +
      '</p><p class="small draft-max-loss">' +
      esc(d.max_loss_zh || "无止损，亏损不封顶") +
      "</p>"
    );
  }

  function pending(d) {
    var editable = !d.expired;
    var legs = legsHtml(d.card_legs || [], editable);
    var edit = editable
      ? '<form method="post" action="/actions/draft-fields/' +
        esc(d.id) +
        '" class="draft-legs">' +
        csrfInput() +
        legs +
        '<button class="btn" type="submit">保存修改</button></form>'
      : '<div class="draft-legs">' + legs + "</div>";
    var notes =
      '<p class="small">' +
      esc(d.how_to_zh || "峰哥确认后，由合天经 Gateway 下单。预览警告会原文停在这里。交易开关默认关着。") +
      "</p>";
    if (d.gtc_reminder_zh) notes += '<p class="small">' + esc(d.gtc_reminder_zh) + "</p>";
    if (d.gap_warning_zh) notes += '<p class="small">' + esc(d.gap_warning_zh) + "</p>";
    if (d.copy_line) notes += '<p class="small">可复制：' + esc(d.copy_line) + "</p>";
    if (d.reason) notes += '<p class="small">' + esc(d.reason) + "</p>";
    var checks = (d.risk_checks || [])
      .map(function (row) {
        return "<li>" + esc(row.message) + "</li>";
      })
      .join("");
    if (checks) notes += '<ul class="small">' + checks + "</ul>";
    var warn = "";
    if (d.whatif_warnings && d.whatif_warnings.length) {
      warn =
        '<p class="small">whatIf 警告：' +
        esc(d.whatif_warnings.join("；")) +
        "。保证金影响：" +
        esc(d.whatif_margin || "拿不到") +
        '</p><form method="post" action="/actions/confirm/' +
        esc(d.id) +
        '" class="js-confirm-token" data-over-limit="' +
        (d.over_hard_limit ? "1" : "0") +
        '"><input type="hidden" name="ack_warnings" value="1">' +
        '<input type="hidden" name="ack_over_limit" value="0">' +
        '<input type="hidden" name="confirm_token" value="">' +
        '<button class="btn danger" type="submit">我已看到警告，再次确认</button></form>';
    }
    if (d.over_hard_limit) {
      notes +=
        '<p class="small draft-over-limit">' +
        esc((d.hard_limit_reasons || []).join("；")) +
        '</p><p class="small">超过硬限制要再确认一次。没有不再询问。</p><p class="small">' +
        esc(d.hard_limit_note || "") +
        "</p>";
    }
    var snooze =
      d.source === "chat" || d.expired
        ? ""
        : '<form method="post" action="/actions/snooze/' +
          esc(d.id) +
          '" class="inline">' +
          csrfInput() +
          '<input type="number" name="minutes" min="1" max="240" value="30" aria-label="延后分钟">' +
          '<button class="btn" type="submit">延后</button></form>';
    var actions =
      '<div class="draft-actions">' +
      confirmButton(d, "submit", "确认下单", false) +
      '<form method="post" action="/actions/veto/' +
      esc(d.id) +
      '">' +
      csrfInput() +
      '<button class="btn danger" type="submit">否决</button></form>' +
      snooze +
      '<form method="post" action="/actions/mark-placed/' +
      esc(d.id) +
      '">' +
      csrfInput() +
      '<button class="btn" type="submit">我已下单</button></form></div>';
    return header(d) + edit + notes + warn + actions + "</article>";
  }

  function openCard(d) {
    var extra = "";
    if (d.child_order_ids && d.child_order_ids.length) {
      extra = " · 子单号 " + esc(d.child_order_ids.join("、")) + "。撤这张记录会撤整组：主单，以及主单成交后还在的止盈和止损";
    }
    var warns =
      d.ib_warnings && d.ib_warnings.length
        ? '<p class="small">IB 警告：' + esc(d.ib_warnings.join("；")) + "</p>"
        : "";
    return (
      header(d) +
      '<p class="small">订单号 ' +
      esc(d.ib_order_id) +
      " · 预计金额 " +
      esc(d.notional_usd) +
      extra +
      '</p><div class="draft-legs">' +
      legsHtml(d.card_legs || [], false) +
      "</div>" +
      warns +
      '<div class="draft-actions">' +
      confirmButton(d, "cancel", "确认撤单", true) +
      (d.state === "FILLED" ? "" : confirmButton(d, "amend", "确认改价", false)) +
      "</div></article>"
    );
  }

  function paintExpiry(el, sec) {
    var card = el.closest ? el.closest(".draft-card") : null;
    if (sec <= 0) {
      el.textContent = "已过期，不能确认";
      el.setAttribute("data-expired", "1");
      if (card) {
        card.classList.add("is-expired");
        card.querySelectorAll("[data-confirm-for]").forEach(function (button) {
          if ((button.getAttribute("data-action") || "submit") === "submit") button.disabled = true;
          button.setAttribute("data-expired", "1");
        });
        card.querySelectorAll(".draft-legs button").forEach(function (button) {
          button.disabled = true;
        });
      }
      return;
    }
    var minutes = Math.floor(sec / 60);
    var rest = sec % 60;
    var pad = rest < 10 ? "0" + rest : String(rest);
    el.textContent = "还剩 " + minutes + " 分 " + pad + " 秒，满 15 分钟不能确认";
  }

  function tickExpiry() {
    var doc = global.document;
    if (!doc || !doc.querySelectorAll) return;
    doc.querySelectorAll(".draft-expiry").forEach(function (el) {
      if (!el.dataset.armedAt) {
        el.dataset.armedAt = String(Date.now());
        el.dataset.armedLeft = el.getAttribute("data-expires-in") || "0";
      }
      var elapsed = (Date.now() - Number(el.dataset.armedAt)) / 1000;
      var sec = Math.floor(Number(el.dataset.armedLeft) - elapsed);
      paintExpiry(el, sec);
    });
  }

  function bootCountdown() {
    if (global.__draftCountdown) return;
    tickExpiry();
    if (global.PageLifecycle) {
      global.__draftCountdown = global.PageLifecycle.scope("drafts").interval(tickExpiry, 1000);
      return;
    }
    global.__draftCountdown = setInterval(tickExpiry, 1000);
  }

  global.DraftCard = {
    pending: pending,
    openCard: openCard,
    bootCountdown: bootCountdown,
    tickExpiry: tickExpiry,
  };

  bootCountdown();
})(typeof window !== "undefined" ? window : globalThis);
