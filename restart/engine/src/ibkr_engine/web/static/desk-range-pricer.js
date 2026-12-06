/* 日内高低点期权选优策略卡片、参数输入条与受保护预览联动。 */
(function (root) {
  "use strict";

  function esc(v) {
    if (root.DeskCore && root.DeskCore.esc) return root.DeskCore.esc(v);
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function csrfToken() {
    var m = document.querySelector ? document.querySelector('meta[name="ibkr-csrf"]') : null;
    return m ? String(m.getAttribute("content") || "").trim() : "";
  }

  function fmt(v, d) {
    var n = Number(v);
    if (v == null || v === "" || !isFinite(n)) return "--";
    return n.toFixed(d == null ? 2 : d);
  }

  function fmtSignPct(v) {
    var n = Number(v);
    if (v == null || v === "" || !isFinite(n)) return "--";
    return (n > 0 ? "+" : "") + n.toFixed(1) + "%";
  }

  function expLabel(exp) {
    var s = String(exp || "").replace(/-/g, "");
    if (s.length !== 8) return s || "--";
    return s.slice(4, 6) + "-" + s.slice(6, 8);
  }

  function requestRangePricer(params) {
    return fetch("/api/options/range-pricer", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params || {}),
    }).then(function (r) {
      return r.json().catch(function () {
        return { ok: false, error: "区间测算接口返回非 JSON (" + r.status + ")" };
      });
    });
  }

  function openPreviewForCandidate(opts) {
    var headers = { "Content-Type": "application/json" };
    var tok = csrfToken();
    if (tok) headers["X-CSRF-Token"] = tok;
    return fetch("/api/options/range-preview", {
      method: "POST",
      credentials: "same-origin",
      headers: headers,
      body: JSON.stringify(opts || {}),
    })
      .then(function (r) {
        return r.json().catch(function () {
          return { ok: false, message: "下单预览接口异常 (" + r.status + ")" };
        });
      })
      .then(function (rec) {
        if (rec && rec.ok) {
          if (root.OrderHub && root.OrderHub.openPreviewFromServer) {
            root.OrderHub.openPreviewFromServer(rec);
          } else if (root.OrderModal && root.OrderModal.openPreview) {
            root.OrderModal.openPreview({
              sheet: rec.sheet,
              previewId: rec.preview_id,
              aiInitiated: !!rec.ai_initiated,
              payload: rec.canonical_payload,
            });
          }
        }
        return rec;
      });
  }

  function candidateCardHtml(planId, label, toneCls, bucket, res) {
    var b = bucket || {};
    var best = b.best_roi || null;
    if (!b.ok || !best) {
      var rejParts = Object.keys(b.rejected || {}).slice(0, 3).map(function (k) {
        return k + "×" + b.rejected[k];
      });
      return '<div class="rp-col">' +
        '<div class="rp-chd ' + toneCls + '">' + esc(label) + "</div>" +
        '<div class="rp-empty">' + esc(b.message || "无合格合约") +
        (rejParts.length ? "<br><small>" + esc(rejParts.join(" · ")) + "</small>" : "") +
        "</div></div>";
    }
    var alt = b.best_expected && b.best_expected.candidate_id !== best.candidate_id ? b.best_expected : null;
    var trig = best.underlying_trigger;
    var trigText = trig
      ? ("当 " + esc(best.symbol) + (trig.op === "le" ? " ≤ " : " ≥ ") + fmt(trig.price) + " 触发")
      : ("现价切入 · 目标 " + fmt(best.right === "C" ? res.high_price : res.low_price));
    var expBadge = alt
      ? '<div class="rp-alt">稳健期望最佳：<b>' + esc(expLabel(alt.expiry)) + " " + esc(alt.strike) + esc(alt.right) +
        "</b> 买 " + fmt(alt.buy_price) + " / 卖 " + fmt(alt.sell_price) + " (期望 " + fmtSignPct(alt.expected_roi_pct) + ")</div>"
      : "";
    var warnHtml = (best.warnings || []).length
      ? '<div class="rp-warn">' + esc(best.warnings.join("；")) + "</div>"
      : "";
    var unstableBadge = b.ranking_unstable ? '<span class="rp-tag">IV敏感</span>' : "";
    return '<div class="rp-col" data-rp-cand="' + esc(best.candidate_id) + '">' +
      '<div class="rp-chd ' + toneCls + '">' +
        "<span>" + esc(label) + "</span>" +
        '<span class="rp-contract num">' + esc(expLabel(best.expiry)) + " " + esc(best.strike) + esc(best.right) + " (" + esc(best.dte) + "D) " + unstableBadge + "</span>" +
      "</div>" +
      '<div class="rp-prices num">' +
        '<div><span>买入限价</span><b>$' + fmt(best.buy_price) + "</b></div>" +
        '<div><span>卖出目标</span><b class="up">$' + fmt(best.sell_price) + "</b></div>" +
        '<div><span>情景净ROI</span><b class="up">' + fmtSignPct(best.scenario_net_roi_pct) + "</b></div>" +
      "</div>" +
      '<div class="rp-meta num">' +
        "<span>净利 $" + fmt(best.net_profit_usd, 0) + "</span>" +
        "<span>期望ROI " + fmtSignPct(best.expected_roi_pct) + "</span>" +
        "<span>双端概率 " + fmt(best.p_round_trip, 0) + "%</span>" +
        "<span>±3%IV [" + fmt(best.stress_worst_roi_pct, 0) + "%~" + fmt(best.stress_best_roi_pct, 0) + "%]</span>" +
        "<span>Δ " + fmt(best.delta) + " · 价差 " + fmt(best.spread_pct, 1) + "%</span>" +
      "</div>" +
      '<div class="rp-trig">' + trigText + "</div>" +
      expBadge +
      warnHtml +
      '<div class="rp-act">' +
        (trig
          ? '<button type="button" class="rp-btn primary" data-rp-order="conditional_entry" data-rp-plan="' + esc(planId) + '" data-rp-cid="' + esc(best.candidate_id) + '" data-rp-qty="' + esc(best.qty) + '">到点条件买 (预览)</button>'
          : '<button type="button" class="rp-btn primary" data-rp-toggle-sl>立即买+止盈止损括号 (预览)</button>') +
      "</div>" +
      '<div class="rp-slbox" hidden>' +
        '<input type="number" step="0.01" min="0.01" placeholder="必填止损触发价" class="rp-slin">' +
        '<button type="button" class="rp-btn" data-rp-order="bracket_auto_exit" data-rp-plan="' + esc(planId) + '" data-rp-cid="' + esc(best.candidate_id) + '" data-rp-qty="' + esc(best.qty) + '">确认止损并预览</button>' +
      "</div>" +
      "</div>";
  }

  function renderHtml(res, viewMode) {
    if (!res || !res.ok) {
      return '<div class="rp-card rp-err">' + esc((res && (res.error || res.message)) || "未能完成期权区间测算") + "</div>";
    }
    var mode = viewMode === "current_spot" ? "current_spot" : "range_edge";
    var sc = res.scenarios || {};
    var callBucket = mode === "current_spot" ? sc.call_current_spot : sc.call_range_edge;
    var putBucket = mode === "current_spot" ? sc.put_current_spot : sc.put_range_edge;
    var callTitle = mode === "current_spot" ? "Call 看涨（现价买入 → 日高卖出）" : "Call 看涨（日低条件买 → 日高目标卖）";
    var putTitle = mode === "current_spot" ? "Put 看跌（现价买入 → 日低卖出）" : "Put 看跌（日高条件买 → 日低目标卖）";
    var sigMul = res.range_sigma_multiple != null ? (" · 市场1σ ±$" + fmt(res.implied_1sigma_usd) + " (" + fmt(res.range_sigma_multiple, 1) + "x)") : "";
    var notesHtml = (res.notes || []).length
      ? '<div class="rp-notes">' + res.notes.map(function (n) { return "<span>• " + esc(n) + "</span>"; }).join("") + "</div>"
      : "";
    return '<div class="rp-card" data-rp-root data-rp-mode="' + esc(mode) + '">' +
      '<div class="rp-head">' +
        '<div><b>' + esc(res.symbol) + '</b> <span class="num">现价 $' + fmt(res.spot) + " · 估 [" + fmt(res.low_price) + " ~ " + fmt(res.high_price) + "]" + esc(sigMul) + "</span></div>" +
        '<div class="rp-mtabs">' +
          '<button type="button" class="rp-mtab' + (mode === "range_edge" ? " on" : "") + '" data-rp-switch="range_edge">高低点条件单</button>' +
          '<button type="button" class="rp-mtab' + (mode === "current_spot" ? " on" : "") + '" data-rp-switch="current_spot">现价切入</button>' +
        "</div>" +
      "</div>" +
      notesHtml +
      '<div class="rp-grid">' +
        candidateCardHtml(res.plan_id, callTitle, "up", callBucket, res) +
        candidateCardHtml(res.plan_id, putTitle, "down", putBucket, res) +
      "</div>" +
      '<div class="rp-msg" hidden></div>' +
      "</div>";
  }

  function bindCard(container, initialRes) {
    if (!container) return;
    var currentRes = initialRes;
    var curMode = "range_edge";

    function paint() {
      container.innerHTML = renderHtml(currentRes, curMode);
    }

    if (!container._rpBound) {
      container._rpBound = true;
      container.addEventListener("click", function (e) {
        var sw = e.target.closest("[data-rp-switch]");
        if (sw) {
          curMode = sw.getAttribute("data-rp-switch") === "current_spot" ? "current_spot" : "range_edge";
          paint();
          return;
        }
        var togSl = e.target.closest("[data-rp-toggle-sl]");
        if (togSl) {
          var col = togSl.closest(".rp-col");
          var box = col ? col.querySelector(".rp-slbox") : null;
          if (box) box.hidden = !box.hidden;
          return;
        }
        var btn = e.target.closest("[data-rp-order]");
        if (btn) {
          var plan = btn.getAttribute("data-rp-plan") || "";
          var cid = btn.getAttribute("data-rp-cid") || "";
          var qty = Number(btn.getAttribute("data-rp-qty") || 1) || 1;
          var execPlan = btn.getAttribute("data-rp-order") || "conditional_entry";
          var msgEl = container.querySelector(".rp-msg");
          var slPx = 0;
          if (execPlan === "bracket_auto_exit") {
            var slCol = btn.closest(".rp-col");
            var slIn = slCol ? slCol.querySelector(".rp-slin") : null;
            slPx = slIn ? Number(slIn.value || 0) : 0;
            if (!(slPx > 0)) {
              if (msgEl) {
                msgEl.hidden = false;
                msgEl.textContent = "请先填写明确的期权止损触发价";
              }
              return;
            }
          }
          var parts = cid.split(":");
          var sym = parts[0] || (currentRes && currentRes.symbol) || "";
          btn.disabled = true;
          openPreviewForCandidate({
            symbol: sym,
            plan_id: plan,
            candidate_id: cid,
            execution_plan: execPlan,
            qty: qty,
            stop_loss_price: slPx > 0 ? slPx : undefined,
            ai_initiated: true,
          })
            .then(function (out) {
              btn.disabled = false;
              if (!out || !out.ok) {
                if (msgEl) {
                  msgEl.hidden = false;
                  msgEl.textContent = (out && (out.message || out.error)) || "生成预览失败";
                }
              } else if (msgEl) {
                msgEl.hidden = true;
              }
            })
            .catch(function () {
              btn.disabled = false;
              if (msgEl) {
                msgEl.hidden = false;
                msgEl.textContent = "预览请求网络异常";
              }
            });
        }
      });
    }
    paint();
  }

  function renderInto(container, res) {
    if (!container) return;
    container._rpRes = res;
    bindCard(container, res);
  }

  function appendToAiTurn(cardsEl, res) {
    if (!cardsEl || !res) return;
    var box = document.createElement("div");
    box.className = "rp-host";
    cardsEl.appendChild(box);
    renderInto(box, res);
  }

  function inlineCalculatorHtml(symbol, spot, saved) {
    var s = saved || {};
    var base = Number(spot || 0);
    var loHint = s.low !== undefined ? String(s.low) : (base > 0 ? (base * 0.98).toFixed(2) : "");
    var hiHint = s.high !== undefined ? String(s.high) : (base > 0 ? (base * 1.02).toFixed(2) : "");
    var qtyVal = s.qty !== undefined ? String(s.qty) : "1";
    var inc0Ck = s.inc0 ? " checked" : "";
    return '<div class="rp-calc" data-rp-calc data-sym="' + esc(symbol || "") + '">' +
      '<span class="rp-clbl">日内高低点选权</span>' +
      '<input type="number" step="0.01" min="0.01" class="rp-in" data-rp-f="low" placeholder="预估低点" value="' + esc(loHint) + '">' +
      '<input type="number" step="0.01" min="0.01" class="rp-in" data-rp-f="high" placeholder="预估高点" value="' + esc(hiHint) + '">' +
      '<input type="number" step="1" min="1" class="rp-in rp-qty" data-rp-f="qty" placeholder="张数" value="' + esc(qtyVal) + '">' +
      '<label class="rp-chk"><input type="checkbox" data-rp-f="inc0"' + inc0Ck + ">含0DTE</label>" +
      '<button type="button" class="b-btn" data-rp-run>算最优买卖价</button>' +
      "</div>" +
      '<div class="rp-host" id="oc-range-res"></div>';
  }

  root.DeskRangePricer = {
    requestRangePricer: requestRangePricer,
    openPreviewForCandidate: openPreviewForCandidate,
    renderInto: renderInto,
    appendToAiTurn: appendToAiTurn,
    inlineCalculatorHtml: inlineCalculatorHtml,
  };
})(window);
