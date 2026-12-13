/* 日内高低点期权选优策略卡片、参数输入条与受保护预览联动。 */
(function (root) {
  "use strict";

  var uiStateByPlan = Object.create(null);

  function getUiState(planId) {
    var key = String(planId || "_default");
    if (!uiStateByPlan[key]) {
      uiStateByPlan[key] = {
        mode: "range_edge",
        exitMode: "executable",
        selectedCid: {},
        slMode: {},
        slOpen: {},
        slInputs: {},
        allowNoStop: {},
      };
    }
    return uiStateByPlan[key];
  }

  function esc(v) {
    if (root.DeskCore && root.DeskCore.esc) return root.DeskCore.esc(v);
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function gT(key, fb) {
    var g = root.DeskGlossary || (root.DeskCore && root.DeskCore.glossary);
    return g && g.t ? g.t(key, fb) : fb;
  }

  function csrfToken() {
    if (root.DeskCore && typeof root.DeskCore.csrfToken === "function") return root.DeskCore.csrfToken();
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
    var headers = { "Content-Type": "application/json" };
    var tok = csrfToken();
    if (tok) headers["X-CSRF-Token"] = tok;
    return fetch("/api/options/range-pricer", {
      method: "POST",
      credentials: "same-origin",
      headers: headers,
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

  function readCalculatorParams(calcBox, symbol) {
    var val = function (f) {
      return calcBox ? calcBox.querySelector("[data-rp-f='" + f + "']") : null;
    };
    var lowIn = val("low");
    var highIn = val("high");
    var qtyIn = val("qty");
    var incIn = val("inc0");
    var dteIn = val("max_dte");
    var stIn = val("strike");
    var out = {
      symbol: symbol || (calcBox && calcBox.getAttribute("data-sym")) || "",
      low_price: lowIn ? Number(lowIn.value) : 0,
      high_price: highIn ? Number(highIn.value) : 0,
      qty: qtyIn ? Math.max(1, Number(qtyIn.value || 1)) : 1,
      include_0dte: !!(incIn && incIn.checked),
    };
    if (dteIn && dteIn.value !== "") {
      out.max_dte = Number(dteIn.value);
      if (out.max_dte === 0) out.include_0dte = true;
    }
    var stVal = stIn ? Number(stIn.value) : 0;
    if (stVal > 0) out.target_strike = stVal;
    return out;
  }

  function pickCandidate(bucket, selectedCid) {
    var b = bucket || {};
    var cands = Array.isArray(b.candidates) ? b.candidates : [];
    if (selectedCid) {
      for (var i = 0; i < cands.length; i += 1) {
        if (cands[i] && cands[i].candidate_id === selectedCid) return cands[i];
      }
      if (b.best_expected && b.best_expected.candidate_id === selectedCid) return b.best_expected;
    }
    return b.best_roi || null;
  }

  function candTableHtml(bucketKey, cands, selectedCid) {
    if (!Array.isArray(cands) || cands.length <= 1) return "";
    var rows = cands.slice(0, 5).map(function (c) {
      var on = c.candidate_id === selectedCid ? " on" : "";
      var sellShow = c.sell_price_executable != null ? c.sell_price_executable : c.sell_price;
      var roiShow = c.scenario_exec_roi_pct != null ? c.scenario_exec_roi_pct : c.scenario_net_roi_pct;
      return '<tr class="rp-cand-row' + on + '" data-rp-pick-cand="' + esc(c.candidate_id) + '" data-rp-bucket="' + esc(bucketKey) + '">' +
        "<td>" + esc(expLabel(c.expiry)) + " (" + esc(c.dte) + "D)</td>" +
        "<td>" + esc(c.strike) + esc(c.right) + "</td>" +
        "<td>" + fmt(c.delta) + "</td>" +
        "<td>$" + fmt(c.buy_price) + "</td>" +
        '<td class="up">$' + fmt(sellShow) + "</td>" +
        '<td class="up">' + fmtSignPct(roiShow) + "</td>" +
        "</tr>";
    }).join("");
    return '<table class="rp-cand-tbl num"><thead><tr><th>到期</th><th>合约</th><th>Δ</th><th>买限</th><th>可成卖</th><th>净ROI</th></tr></thead><tbody>' + rows + "</tbody></table>";
  }

  function candidateCardHtml(planId, bucketKey, label, toneCls, bucket, res, uiState) {
    var b = bucket || {};
    var selMap = (uiState && uiState.selectedCid) || {};
    var best = pickCandidate(b, selMap[bucketKey]);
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
    var exitTrig = best.exit_underlying_trigger;
    var trigText = trig
      ? ("入场：" + esc(best.symbol) + (trig.op === "le" ? " ≤ " : " ≥ ") + fmt(trig.price))
      : ("现价切入 · 目标 " + fmt(best.right === "C" ? res.high_price : res.low_price));
    if (exitTrig) {
      trigText += " ｜ 止盈：" + esc(best.symbol) + (exitTrig.op === "ge" ? " ≥ " : " ≤ ") + fmt(exitTrig.price);
    }
    var exitMode = (uiState && uiState.exitMode === "theoretical") ? "theoretical" : "executable";
    var sellShow = exitMode === "theoretical" ? best.sell_price : (best.sell_price_executable != null ? best.sell_price_executable : best.sell_price);
    var roiShow = exitMode === "theoretical" ? best.scenario_net_roi_pct : (best.scenario_exec_roi_pct != null ? best.scenario_exec_roi_pct : best.scenario_net_roi_pct);
    var netShow = exitMode === "theoretical" ? best.net_profit_usd : (best.net_profit_exec_usd != null ? best.net_profit_exec_usd : best.net_profit_usd);
    var sellSub = best.sell_price_executable != null && Math.abs(Number(best.sell_price_executable) - Number(best.sell_price)) > 1e-4
      ? '<small class="rp-exit-sub">（' + (exitMode === "theoretical" ? "可成 $" + fmt(best.sell_price_executable) : "理论 $" + fmt(best.sell_price)) + "）</small>"
      : "";
    var expBadge = alt
      ? '<div class="rp-alt">稳健期望最佳：<b>' + esc(expLabel(alt.expiry)) + " " + esc(alt.strike) + esc(alt.right) +
        "</b> 买 " + fmt(alt.buy_price) + " / 卖 " + fmt(alt.sell_price_executable != null ? alt.sell_price_executable : alt.sell_price) + " (期望 " + fmtSignPct(alt.expected_roi_pct) + ")</div>"
      : "";
    var refStopHtml = best.suggested_underlying_stop != null
      ? '<div class="rp-alt">参考止损(只读)：正股 $' + fmt(best.suggested_underlying_stop) + " (期权估 ~$" + fmt(best.est_option_at_stop) + ")</div>"
      : "";
    var warnHtml = (best.warnings || []).length
      ? '<div class="rp-warn">' + esc(best.warnings.join("；")) + "</div>"
      : "";
    var unstableBadge = b.ranking_unstable ? '<span class="rp-tag">IV敏感</span>' : "";
    var strikeModeBadge = res && res.target_strike != null ? '<span class="rp-tag">指定行权</span>' : '<span class="rp-tag rp-tag-auto">自动优选</span>';
    var slMode = (uiState && uiState.slMode && uiState.slMode[bucketKey]) || "und_lmt";
    var slOpen = !!(uiState && uiState.slOpen && uiState.slOpen[bucketKey]);
    var slVals = (uiState && uiState.slInputs && uiState.slInputs[bucketKey]) || {};
    var allowNoStop = !!(uiState && uiState.allowNoStop && uiState.allowNoStop[bucketKey]);
    var primaryPlan = trig ? "conditional_bracket" : "bracket_auto_exit";
    var slPlaceholderUnd = best.suggested_underlying_stop != null ? ("止损正股(参考" + fmt(best.suggested_underlying_stop) + ")") : "止损正股价";
    var optNoStopChk = best.is_0dte
      ? '<label class="rp-chk rp-0dte-chk"><input type="checkbox" data-rp-allow-nostop' + (allowNoStop ? " checked" : "") + "> 确认0DTE不设止损</label>"
      : "";
    var slInputs = slMode === "opt_stp"
      ? ('<input type="number" step="0.01" min="0.01" placeholder="期权止损触发价" class="rp-slin" data-rp-sl="opt_stop" value="' + esc(slVals.opt_stop != null ? slVals.opt_stop : "") + '">' +
         '<input type="number" step="0.01" min="0.01" placeholder="止损限价(可选)" class="rp-slin" data-rp-sl="opt_lmt" value="' + esc(slVals.opt_lmt != null ? slVals.opt_lmt : "") + '">' +
         '<button type="button" class="rp-btn primary" data-rp-order="' + esc(primaryPlan) + '" data-rp-with-sl="opt_stp" data-rp-plan="' + esc(planId) + '" data-rp-cid="' + esc(best.candidate_id) + '" data-rp-qty="' + esc(best.qty) + '">带期权止损预览</button>')
      : ('<input type="number" step="0.01" min="0.01" placeholder="' + esc(slPlaceholderUnd) + '" class="rp-slin" data-rp-sl="und_px" value="' + esc(slVals.und_px != null ? slVals.und_px : "") + '">' +
         '<input type="number" step="0.01" min="0.01" placeholder="保护卖限(必填)" class="rp-slin" data-rp-sl="und_lmt" value="' + esc(slVals.und_lmt != null ? slVals.und_lmt : "") + '">' +
         '<button type="button" class="rp-btn primary" data-rp-order="' + esc(primaryPlan) + '" data-rp-with-sl="und_lmt" data-rp-plan="' + esc(planId) + '" data-rp-cid="' + esc(best.candidate_id) + '" data-rp-qty="' + esc(best.qty) + '">带正股止损预览</button>');
    var slWarnTip = slMode === "opt_stp" ? '<div class="rp-warn">注意：期权 STP LMT 触发易受 0DTE 宽价差针刺影响</div>' : "";
    var trigOp = trig && trig.op ? String(trig.op) : (res && res.trigger_op ? String(res.trigger_op) : "");
    var trigPx = trig && trig.price != null ? trig.price : (res && res.trigger_price != null ? res.trigger_price : "");
    var tpPx = sellShow != null && isFinite(Number(sellShow)) && Number(sellShow) > 0 ? Number(sellShow).toFixed(2) : "";
    var drawerBtn = '<button type="button" class="rp-btn" data-rp-drawer="1" data-rp-sym="' + esc(best.symbol) + '" data-rp-exp="' + esc(best.expiry) + '" data-rp-st="' + esc(best.strike) + '" data-rp-rt="' + esc(best.right) + '" data-rp-px="' + esc(best.buy_price) + '" data-rp-qty="' + esc(best.qty || 1) + '" data-rp-trig-op="' + esc(trigOp) + '" data-rp-trig-px="' + esc(trigPx) + '" data-rp-tp="' + esc(tpPx) + '">' + esc(gT("order_ticket.bring_to_ticket", "带入下单")) + "</button>";
    var actBtns = trig
      ? ('<button type="button" class="rp-btn primary" data-rp-order="conditional_bracket" data-rp-plan="' + esc(planId) + '" data-rp-cid="' + esc(best.candidate_id) + '" data-rp-qty="' + esc(best.qty) + '">' + esc(gT("order_ticket.preview_cond_bracket", "预览联单")) + "</button>" +
         '<button type="button" class="rp-btn" data-rp-order="conditional_entry" data-rp-plan="' + esc(planId) + '" data-rp-cid="' + esc(best.candidate_id) + '" data-rp-qty="' + esc(best.qty) + '">仅条件买</button>' +
         drawerBtn +
         '<button type="button" class="rp-btn" data-rp-toggle-sl="' + esc(bucketKey) + '">' + (slOpen ? "收起止损" : "+ 止损保护") + "</button>")
      : ('<button type="button" class="rp-btn primary" data-rp-toggle-sl="' + esc(bucketKey) + '">' + esc(gT("order_ticket.preview_bracket", "预览括号单")) + "</button>" + drawerBtn);

    return '<div class="rp-col" data-rp-cand="' + esc(best.candidate_id) + '" data-rp-bkey="' + esc(bucketKey) + '">' +
      '<div class="rp-chd ' + toneCls + '">' +
        "<span>" + esc(label) + "</span>" +
        '<span class="rp-contract num">' + strikeModeBadge + " " + esc(expLabel(best.expiry)) + " " + esc(best.strike) + esc(best.right) + " (" + esc(best.dte) + "D) " + unstableBadge + "</span>" +
      "</div>" +
      '<div class="rp-prices num">' +
        '<div><span>买入限价</span><b>$' + fmt(best.buy_price) + "</b></div>" +
        '<div><span>' + (exitMode === "theoretical" ? "理论卖价" : "可成交卖价") + '</span><b class="up">$' + fmt(sellShow) + "</b>" + sellSub + "</div>" +
        '<div><span>情景净ROI</span><b class="up">' + fmtSignPct(roiShow) + "</b></div>" +
      "</div>" +
      '<div class="rp-meta num">' +
        "<span>净利 $" + fmt(netShow, 0) + "</span>" +
        "<span>期望ROI " + fmtSignPct(best.expected_roi_pct) + "</span>" +
        "<span>双端概率 " + fmt(best.p_round_trip, 0) + "%</span>" +
        "<span>±3%IV [" + fmt(best.stress_worst_roi_pct, 0) + "%~" + fmt(best.stress_best_roi_pct, 0) + "%]</span>" +
        "<span>Δ " + fmt(best.delta) + " · 价差 " + fmt(best.spread_pct, 1) + "%</span>" +
      "</div>" +
      '<div class="rp-trig">' + trigText + "</div>" +
      candTableHtml(bucketKey, b.candidates, best.candidate_id) +
      expBadge +
      refStopHtml +
      warnHtml +
      '<div class="rp-act">' + actBtns + optNoStopChk + "</div>" +
      '<div class="rp-slbox"' + (slOpen ? "" : " hidden") + ">" +
        '<div class="rp-sl-modes">' +
          '<button type="button" class="rp-mtab' + (slMode === "und_lmt" ? " on" : "") + '" data-rp-sl-mode="und_lmt" data-rp-bucket="' + esc(bucketKey) + '">正股触价止损(LMT)</button>' +
          '<button type="button" class="rp-mtab' + (slMode === "opt_stp" ? " on" : "") + '" data-rp-sl-mode="opt_stp" data-rp-bucket="' + esc(bucketKey) + '">期权止损(STP LMT)</button>' +
        "</div>" +
        '<div class="rp-slrow">' + slInputs + "</div>" +
        slWarnTip +
      "</div>" +
      "</div>";
  }

  function renderHtml(res, viewMode, uiState) {
    if (!res || !res.ok) {
      return '<div class="rp-card rp-err">' + esc((res && (res.error || res.message)) || "未能完成期权区间测算") + "</div>";
    }
    var mode = viewMode === "current_spot" ? "current_spot" : "range_edge";
    var sc = res.scenarios || {};
    var callKey = mode === "current_spot" ? "call_current_spot" : "call_range_edge";
    var putKey = mode === "current_spot" ? "put_current_spot" : "put_range_edge";
    var callBucket = sc[callKey];
    var putBucket = sc[putKey];
    var callTitle = mode === "current_spot" ? "Call 看涨（现价买入 → 日高卖出）" : "Call 看涨（日低条件买 → 日高条件卖）";
    var putTitle = mode === "current_spot" ? "Put 看跌（现价买入 → 日低卖出）" : "Put 看跌（日高条件买 → 日低条件卖）";
    var sigMul = res.range_sigma_multiple != null ? (" · 市场1σ ±$" + fmt(res.implied_1sigma_usd) + " (" + fmt(res.range_sigma_multiple, 1) + "x)") : "";
    var exitMode = (uiState && uiState.exitMode === "theoretical") ? "theoretical" : "executable";
    var notesHtml = (res.notes || []).length
      ? '<div class="rp-notes">' + res.notes.map(function (n) { return "<span>• " + esc(n) + "</span>"; }).join("") + "</div>"
      : "";
    return '<div class="rp-card" data-rp-root data-rp-mode="' + esc(mode) + '">' +
      '<div class="rp-head">' +
        '<div><b>' + esc(res.symbol) + '</b> <span class="num">现价 $' + fmt(res.spot) + " · 估 [" + fmt(res.low_price) + " ~ " + fmt(res.high_price) + "]" + esc(sigMul) + "</span></div>" +
        '<div class="rp-mtabs">' +
          '<button type="button" class="rp-mtab' + (mode === "range_edge" ? " on" : "") + '" data-rp-switch="range_edge">正股双向触发</button>' +
          '<button type="button" class="rp-mtab' + (mode === "current_spot" ? " on" : "") + '" data-rp-switch="current_spot">现价切入</button>' +
          '<button type="button" class="rp-mtab' + (exitMode === "executable" ? " on" : "") + '" data-rp-exit-mode="' + (exitMode === "executable" ? "theoretical" : "executable") + '" title="切换可成交保守价/理论价">' + (exitMode === "theoretical" ? "口径:理论" : "口径:可成交") + "</button>" +
        "</div>" +
      "</div>" +
      notesHtml +
      '<div class="rp-grid">' +
        candidateCardHtml(res.plan_id, callKey, callTitle, "up", callBucket, res, uiState) +
        candidateCardHtml(res.plan_id, putKey, putTitle, "down", putBucket, res, uiState) +
      "</div>" +
      '<div class="rp-msg" hidden></div>' +
      "</div>";
  }

  function bindCard(container, initialRes) {
    if (!container) return;
    container._rpRes = initialRes;
    container._rpUi = getUiState(initialRes && initialRes.plan_id);

    function paint() {
      var st = getUiState(container._rpRes && container._rpRes.plan_id);
      container._rpUi = st;
      container.innerHTML = renderHtml(container._rpRes, st.mode, st);
    }

    if (!container._rpBound) {
      container._rpBound = true;
      container.addEventListener("input", function (e) {
        var inp = e.target.closest("[data-rp-sl]");
        if (!inp) return;
        var colEl = inp.closest(".rp-col");
        var bkey = colEl ? (colEl.getAttribute("data-rp-bkey") || "") : "";
        var field = inp.getAttribute("data-rp-sl") || "";
        if (!bkey || !field) return;
        var st = getUiState(container._rpRes && container._rpRes.plan_id);
        st.slInputs[bkey] = st.slInputs[bkey] || {};
        st.slInputs[bkey][field] = inp.value;
      });
      container.addEventListener("change", function (e) {
        var chk = e.target.closest("[data-rp-allow-nostop]");
        if (!chk) return;
        var colEl = chk.closest(".rp-col");
        var bkey = colEl ? (colEl.getAttribute("data-rp-bkey") || "") : "";
        if (!bkey) return;
        var st = getUiState(container._rpRes && container._rpRes.plan_id);
        st.allowNoStop[bkey] = !!chk.checked;
      });
      container.addEventListener("click", function (e) {
        var currentRes = container._rpRes;
        var st = getUiState(currentRes && currentRes.plan_id);
        container._rpUi = st;
        var sw = e.target.closest("[data-rp-switch]");
        if (sw) {
          st.mode = sw.getAttribute("data-rp-switch") === "current_spot" ? "current_spot" : "range_edge";
          paint();
          return;
        }
        var em = e.target.closest("[data-rp-exit-mode]");
        if (em) {
          st.exitMode = em.getAttribute("data-rp-exit-mode") === "theoretical" ? "theoretical" : "executable";
          paint();
          return;
        }
        var pickRow = e.target.closest("[data-rp-pick-cand]");
        if (pickRow) {
          var bk = pickRow.getAttribute("data-rp-bucket") || "";
          var cidPick = pickRow.getAttribute("data-rp-pick-cand") || "";
          if (bk && cidPick) st.selectedCid[bk] = cidPick;
          paint();
          return;
        }
        var slm = e.target.closest("[data-rp-sl-mode]");
        if (slm) {
          var bkey = slm.getAttribute("data-rp-bucket") || "";
          if (bkey) st.slMode[bkey] = slm.getAttribute("data-rp-sl-mode") === "opt_stp" ? "opt_stp" : "und_lmt";
          paint();
          return;
        }
        var togSl = e.target.closest("[data-rp-toggle-sl]");
        if (togSl) {
          var tKey = togSl.getAttribute("data-rp-toggle-sl") || "";
          if (tKey) {
            st.slOpen[tKey] = !st.slOpen[tKey];
            paint();
          } else {
            var col = togSl.closest(".rp-col");
            var box = col ? col.querySelector(".rp-slbox") : null;
            if (box) box.hidden = !box.hidden;
          }
          return;
        }
        var drBtn = e.target.closest("[data-rp-drawer]");
        if (drBtn && root.OrderHub && root.OrderHub.openGlobalDrawer) {
          var drTrigPx = Number(drBtn.getAttribute("data-rp-trig-px") || 0);
          var drTrigOp = drBtn.getAttribute("data-rp-trig-op") || "";
          var drTpPx = Number(drBtn.getAttribute("data-rp-tp") || 0);
          root.OrderHub.openGlobalDrawer({
            symbol: drBtn.getAttribute("data-rp-sym") || "",
            secType: "OPT",
            expiry: drBtn.getAttribute("data-rp-exp") || "",
            strike: Number(drBtn.getAttribute("data-rp-st") || 0),
            right: drBtn.getAttribute("data-rp-rt") || "C",
            qty: Number(drBtn.getAttribute("data-rp-qty") || 1) || 1,
            action: "buy",
            side: "buy",
            limitPrice: Number(drBtn.getAttribute("data-rp-px") || 0) || undefined,
            undTrigOn: drTrigPx > 0,
            undTrigOp: drTrigOp === "le" ? "le" : "ge",
            undTrigPx: drTrigPx > 0 ? drTrigPx : undefined,
            tp: drTpPx > 0,
            tpPx: drTpPx > 0 ? drTpPx : undefined
          });
          return;
        }
        var btn = e.target.closest("[data-rp-order]");
        if (btn) {
          var plan = btn.getAttribute("data-rp-plan") || "";
          var cid = btn.getAttribute("data-rp-cid") || "";
          var qty = Number(btn.getAttribute("data-rp-qty") || 1) || 1;
          var execPlan = btn.getAttribute("data-rp-order") || "conditional_bracket";
          var withSl = btn.getAttribute("data-rp-with-sl") || "";
          var colEl = btn.closest(".rp-col");
          var msgEl = container.querySelector(".rp-msg");
          var body = {
            symbol: (cid.split(":")[0]) || (currentRes && currentRes.symbol) || "",
            plan_id: plan,
            candidate_id: cid,
            execution_plan: execPlan,
            exit_price_mode: st.exitMode,
            qty: qty,
          };
          var noStopChk = colEl ? colEl.querySelector("[data-rp-allow-nostop]") : null;
          if (noStopChk && noStopChk.checked) body.allow_no_stop_0dte = true;
          if (withSl === "und_lmt" && colEl) {
            var uPxEl = colEl.querySelector("[data-rp-sl='und_px']");
            var uLmtEl = colEl.querySelector("[data-rp-sl='und_lmt']");
            var uPx = uPxEl ? Number(uPxEl.value || 0) : 0;
            var uLmt = uLmtEl ? Number(uLmtEl.value || 0) : 0;
            if (!(uPx > 0) || !(uLmt > 0)) {
              if (msgEl) {
                msgEl.hidden = false;
                msgEl.textContent = "请填写正股止损触发价和保护卖出限价";
              }
              return;
            }
            body.stop_loss_underlying_price = uPx;
            body.stop_loss_limit = uLmt;
          } else if (withSl === "opt_stp" && colEl) {
            var oStpEl = colEl.querySelector("[data-rp-sl='opt_stop']");
            var oLmtEl = colEl.querySelector("[data-rp-sl='opt_lmt']");
            var oStp = oStpEl ? Number(oStpEl.value || 0) : 0;
            var oLmt = oLmtEl ? Number(oLmtEl.value || 0) : 0;
            if (!(oStp > 0)) {
              if (msgEl) {
                msgEl.hidden = false;
                msgEl.textContent = "请先填写明确的期权止损触发价";
              }
              return;
            }
            body.stop_loss_price = oStp;
            if (oLmt > 0) body.stop_loss_limit = oLmt;
          }
          btn.disabled = true;
          openPreviewForCandidate(body)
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
    bindCard(container, res);
  }

  function appendToAiTurn(cardsEl, res) {
    if (!cardsEl || !res) return;
    var box = document.createElement("div");
    box.className = "rp-host";
    cardsEl.appendChild(box);
    renderInto(box, res);
  }

  function inlineCalculatorHtml(symbol, spot, saved, opts) {
    var s = saved || {};
    var base = Number(spot || 0);
    var loHint = s.low !== undefined ? String(s.low) : (base > 0 ? (base * 0.98).toFixed(2) : "");
    var hiHint = s.high !== undefined ? String(s.high) : (base > 0 ? (base * 1.02).toFixed(2) : "");
    var qtyVal = s.qty !== undefined ? String(s.qty) : "1";
    var dteVal = s.max_dte !== undefined ? String(s.max_dte) : "5";
    var strikeVal = s.strike !== undefined && Number(s.strike) > 0 ? String(s.strike) : "";
    var inc0Ck = s.inc0 ? " checked" : "";
    var hostId = (opts && opts.hostId) || "oc-range-res";
    var calcCls = "rp-calc" + (opts && opts.compact ? " rp-calc-compact" : "");
    var dteOpts = [
      ["0", "仅0DTE"],
      ["3", "≤3天"],
      ["5", "≤5天"],
      ["14", "≤14天"],
      ["21", "≤21天"],
    ].map(function (p) {
      return '<option value="' + p[0] + '"' + (p[0] === dteVal ? " selected" : "") + ">" + p[1] + "</option>";
    }).join("");
    var noteHtml = s.note ? '<div class="an-meta rp-seed-note">' + esc(s.note) + "</div>" : "";
    return '<div class="' + calcCls + '" data-rp-calc data-sym="' + esc(symbol || "") + '">' +
      '<span class="rp-clbl">' + esc(gT("options_risk.range_pricer_no_strike", "区间选权(免填行权价)")) + "</span>" +
      '<input type="number" step="0.01" min="0.01" class="rp-in" data-rp-f="low" placeholder="预估日低" value="' + esc(loHint) + '">' +
      '<input type="number" step="0.01" min="0.01" class="rp-in" data-rp-f="high" placeholder="预估日高" value="' + esc(hiHint) + '">' +
      '<select class="rp-sel" data-rp-f="max_dte">' + dteOpts + "</select>" +
      '<input type="number" step="1" min="1" class="rp-in rp-qty" data-rp-f="qty" placeholder="张数" value="' + esc(qtyVal) + '">' +
      '<label class="rp-chk"><input type="checkbox" data-rp-f="inc0"' + inc0Ck + ">含0DTE</label>" +
      '<button type="button" class="b-btn primary" data-rp-run>自动选权测算</button>' +
      '<details class="rp-adv"' + (strikeVal ? " open" : "") + '><summary>指定行权价(可选)</summary>' +
        '<input type="number" step="0.5" min="0.5" class="rp-in rp-strike" data-rp-f="strike" placeholder="行权价" title="留空自动优选行权价，可手动指定覆盖" value="' + esc(strikeVal) + '">' +
      "</details>" +
      "</div>" +
      noteHtml +
      '<div class="rp-host" id="' + esc(hostId) + '"></div>';
  }

  root.DeskRangePricer = {
    requestRangePricer: requestRangePricer,
    readCalculatorParams: readCalculatorParams,
    openPreviewForCandidate: openPreviewForCandidate,
    renderInto: renderInto,
    appendToAiTurn: appendToAiTurn,
    inlineCalculatorHtml: inlineCalculatorHtml,
  };
})(window);
