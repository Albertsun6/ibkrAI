/* 合天全站统一订单核对与风控确认弹窗（window.OrderModal）。
   收敛下单预览、风险二次确认、撤单、改价（含期权实时报价与 stop_price）、一键全撤与规则草稿确认。 */
(function (root) {
  "use strict";

  var MASK_ID = "otMask";
  var ESC_ID = "order-modal";
  var modalEpoch = 0;
  var whatifSeq = 0;
  var cooldownTimer = null;

  function esc(v) {
    if (root.DeskCore && root.DeskCore.esc) return root.DeskCore.esc(v);
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  var _TYPE_ZH_MAP = { LMT: "限价", MKT: "市价", STP: "止损", "STP LMT": "止损限价", LIT: "触及限价", MIT: "触及市价", TRAIL: "追踪止损", "TRAIL LIMIT": "追踪限价", MOC: "收盘市价", LOC: "收盘限价", OCA: "止盈止损" };
  function _sideZh(s) { var u = String(s || "").trim().toUpperCase(); return u === "BUY" ? "买入" : (u === "SELL" ? "卖出" : (s == null || s === "" ? "--" : String(s))); }
  function _typeZh(t) {
    var raw = String(t || "").trim(), up = raw.toUpperCase();
    if (!raw) return "--";
    var g = root.IbkrGlossary && typeof root.IbkrGlossary.orderTypeZh === "function" ? root.IbkrGlossary.orderTypeZh(up) : "";
    return (g && g !== up) ? g : (_TYPE_ZH_MAP[up] || raw);
  }
  function _fmtComm(v) { var s = String(v == null ? "" : v).trim(); return !s ? "--" : (/^[+-]?\d[\d,]*(?:\.\d+)?$/.test(s) ? ("$" + s) : s); }
  function _m(k, fb) { return (root.DeskGlossary && typeof root.DeskGlossary.msg === "function") ? root.DeskGlossary.msg(k, null, fb) : fb; }

  function toast(msg, kind) {
    if (root.DeskCore && root.DeskCore.toast) { root.DeskCore.toast(msg, kind); return; }
    if (typeof document === "undefined" || !document.body || !msg) return;
    var node = document.getElementById("otToast");
    if (!node) { node = document.createElement("div"); node.id = "otToast"; node.className = "ottoast"; document.body.appendChild(node); }
    node.textContent = String(msg);
    node.classList.add("on");
    clearTimeout(toast._h);
    toast._h = setTimeout(function () { node.classList.remove("on"); }, 2600);
  }

  function csrfToken() {
    if (root.DeskCore && root.DeskCore.csrfToken) return root.DeskCore.csrfToken();
    if (typeof document === "undefined" || !document.querySelector) return "";
    var meta = document.querySelector('meta[name="ibkr-csrf"]');
    return meta && meta.getAttribute ? String(meta.getAttribute("content") || "").trim() : "";
  }

  function reqJson(url, opts) {
    if (root.DeskCore && root.DeskCore.apiJson) return root.DeskCore.apiJson(url, opts);
    var cfg = Object.assign({ credentials: "same-origin" }, opts || {});
    var hdrs = Object.assign({ Accept: "application/json" }, cfg.headers || {});
    var method = String(cfg.method || "GET").toUpperCase();
    if (method !== "GET" && method !== "HEAD" && !hdrs["X-CSRF-Token"]) {
      var tok = csrfToken();
      if (tok) hdrs["X-CSRF-Token"] = tok;
    }
    if (cfg.json !== undefined) {
      hdrs["Content-Type"] = "application/json";
      cfg.body = JSON.stringify(cfg.json);
      delete cfg.json;
    }
    cfg.headers = hdrs;
    return root.fetch(url, cfg)
      .then(function (r) {
        return r.json().then(function (b) {
          if (b && typeof b === "object") {
            if (b.ok === undefined) b.ok = r.ok;
            b._status = r.status;
            return b;
          }
          return { ok: r.ok, _status: r.status, data: b };
        }).catch(function () {
          return { ok: false, _status: r.status, message: "响应解析失败 (" + r.status + ")" };
        });
      })
      .catch(function () {
        return { ok: false, _status: 0, message: "网络请求失败" };
      });
  }

  function ensureMask() {
    if (typeof document === "undefined" || !document.body) return null;
    var m = document.getElementById(MASK_ID);
    if (!m) { m = document.createElement("div"); m.id = MASK_ID; m.className = "otmask"; document.body.appendChild(m); }
    return m;
  }

  function clearTimers() { if (cooldownTimer) { clearTimeout(cooldownTimer); cooldownTimer = null; } }
  function isModalOpen(m) { return !!(m && m.classList && m.classList.contains("on")); }

  function dismissPendingPreview(m) {
    if (!m || !m.dataset) return;
    var pid = m.dataset.previewId || "", apid = m.dataset.actionPreviewId || "", commitStarted = !!m._commitStarted;
    delete m.dataset.previewId; delete m.dataset.aiPreviewId; delete m.dataset.actionPreviewId;
    if (pid) reqJson("/api/order-ticket/preview-record/" + encodeURIComponent(pid) + "/dismiss", { method: "POST", json: {} }).catch(function () {});
    if (apid && !commitStarted) reqJson("/api/order-ticket/action-preview/" + encodeURIComponent(apid) + "/dismiss", { method: "POST", json: {} }).catch(function () {});
  }

  function close(opts) {
    modalEpoch += 1; clearTimers();
    if (root.DeskCore && root.DeskCore.popEsc) root.DeskCore.popEsc(ESC_ID);
    var m = typeof document !== "undefined" ? document.getElementById(MASK_ID) : null;
    if (!m) return;
    if (opts && opts.dismissPreview) dismissPendingPreview(m);
    else if (m.dataset) { delete m.dataset.previewId; delete m.dataset.aiPreviewId; delete m.dataset.actionPreviewId; }
    m.classList.remove("on"); m.onclick = null; m._busy = false; m._commitStarted = false;
  }

  function pushEsc(onCancel) {
    if (root.DeskCore && root.DeskCore.pushEsc) root.DeskCore.pushEsc(ESC_ID, function () { if (typeof onCancel === "function") onCancel(); else close({ dismissPreview: true }); });
  }

  function afterDone(opts, res) {
    if (root.OrderHub && root.OrderHub.refreshSnapshot) root.OrderHub.refreshSnapshot();
    else if (root.DeskBooks && root.DeskBooks.refreshSnapshot) root.DeskBooks.refreshSnapshot();
    if (opts && typeof opts.onDone === "function") { try { opts.onDone(res); } catch (_e) {} }
  }

  function marginStatesHtml(w) {
    if (root.IbkrTicketV7 && root.IbkrTicketV7.buildModalWhatIfHtml) return root.IbkrTicketV7.buildModalWhatIfHtml(w, true);
    var st = w && w.margin_states;
    if (!st || typeof st !== "object") return esc((w && (w.margin || w.message)) || "拿不到");
    var trs = [["初始保证金", st.init_margin], ["维持保证金", st.maint_margin], ["含贷权益", st.equity_with_loan]].map(function (p) {
      return p[1] && typeof p[1] === "object" ? "<tr><td>" + esc(p[0]) + '</td><td class="num">' + esc(p[1].before || "--") + '</td><td class="num">' + esc(p[1].change || "--") + '</td><td class="num">' + esc(p[1].after || "--") + "</td></tr>" : "";
    }).join("");
    if (!trs) return esc((w && (w.margin || w.message)) || "拿不到");
    var comm = st.commission != null ? '<div class="ot-wi-comm">预估佣金 <b class="num">' + esc(_fmtComm(st.commission)) + "</b></div>" : "";
    var warnHtml = (w && w.warnings && w.warnings.length) ? '<div class="ot-wi-warn">' + esc(w.warnings.join("；")) + "</div>" : "";
    return '<table class="ot-wi-tbl"><thead><tr><th>保证金项</th><th>前</th><th>变化</th><th>后</th></tr></thead><tbody>' + trs + "</tbody></table>" + comm + warnHtml;
  }

  function _closeBtn(attr, val) {
    return '<button type="button" class="dlg-close" ' + attr + '="' + (val || "no") + '" aria-label="关闭" title="关闭">×</button>';
  }

  function _ticketCardHtml(isBuy, badgeTxt, symTxt, subTxt, rightHtml, footerHtml) {
    return '<div class="ot-ticket-card"><div class="dlg-hero num"><div class="dlg-hero-l">' +
      '<div class="dlg-hd-l"><span class="dlg-badge ' + (isBuy ? "buy" : "sell") + '">' + esc(badgeTxt) + '</span><span class="dlg-sym">' + esc(symTxt) + "</span></div>" +
      '<div class="dlg-hero-sub">' + esc(subTxt) + "</div></div>" + (rightHtml || "") + "</div>" + (footerHtml || "") + "</div>";
  }

  function renderKvRows(rows, isBuy) {
    return (rows || []).map(function (pair) {
      var k = String(pair[0] || "");
      var v = pair[1] == null ? "--" : String(pair[1]);
      var valHtml = k === "方向"
        ? '<b class="' + (isBuy ? "cbuy" : "csell") + '">' + esc(v) + "</b>"
        : esc(v);
      return "<div><span>" + esc(k) + '</span><span class="num">' + valHtml + "</span></div>";
    }).join("");
  }

  function openPreview(opts) {
    var options = opts || {};
    var existingMask = typeof document !== "undefined" ? document.getElementById(MASK_ID) : null;
    if (options.aiInitiated && isModalOpen(existingMask)) {
      toast(_m("modal.busy_open", "请先处理当前待核对弹窗"), "warn");
      return false;
    }
    if (!options.sheet && options.previewId) {
      var loadEpoch = modalEpoch;
      reqJson("/api/order-ticket/preview-record/" + encodeURIComponent(options.previewId)).then(function (rec) {
        var curMask = typeof document !== "undefined" ? document.getElementById(MASK_ID) : null;
        if (loadEpoch !== modalEpoch || (options.aiInitiated && isModalOpen(curMask))) return;
        if (!rec || !rec.ok || !rec.sheet) {
          toast((rec && rec.message) || _m("modal.preview_expired", "预览不存在或已过期"), "error");
          return;
        }
        if (rec.prompt_overrides && root.DeskGlossary && root.DeskGlossary.setPromptOverrides) root.DeskGlossary.setPromptOverrides(rec.prompt_overrides);
        openPreview({
          sheet: rec.sheet,
          payload: Object.assign({}, rec.canonical_payload || {}, { preview_id: rec.preview_id, ai_initiated: !!rec.ai_initiated, source: rec.source || (rec.ai_initiated ? "ai_preview" : "ticket") }),
          previewId: rec.preview_id,
          aiInitiated: !!rec.ai_initiated,
          readonly: !!(rec.readonly || rec.can_transmit === false),
          accountMode: rec.account_mode || "",
          accountModeZh: rec.account_mode_zh || "",
          paperAccountError: rec.paper_account_error || "",
          utterance: (rec.sheet && rec.sheet.utterance) || (rec.canonical_payload && rec.canonical_payload.utterance) || "",
          previewMode: !!options.previewMode,
          onDone: options.onDone,
        });
      });
      return;
    }

    var sheet = options.sheet;
    if (!sheet) return;
    var m = ensureMask();
    if (!m) return;
    if (options.aiInitiated && isModalOpen(m)) {
      toast(_m("modal.busy_open", "请先处理当前待核对弹窗"), "warn");
      return false;
    }
    var myEpoch = ++modalEpoch;
    clearTimers();

    var aiMode = !!(options.aiInitiated || (options.payload && options.payload.ai_initiated));
    var frozenBody = JSON.parse(JSON.stringify(options.payload || {}));
    var pid = String(options.previewId || frozenBody.preview_id || "");
    if (pid) frozenBody.preview_id = pid;
    if (aiMode) {
      frozenBody.ai_initiated = true;
      if (!frozenBody.source) frozenBody.source = "ai_preview";
    }
    if (!frozenBody.client_nonce) {
      frozenBody.client_nonce = "n_" + Date.now().toString(36) + "_" + Math.random().toString(36).slice(2, 8);
    }
    if (m.dataset) {
      if (pid) m.dataset.previewId = pid;
      else delete m.dataset.previewId;
      if (aiMode && pid) m.dataset.aiPreviewId = pid;
      else delete m.dataset.aiPreviewId;
    }

    var isBuy = sheet.side ? String(sheet.side).toUpperCase() === "BUY" : true;
    var uttText = String(options.utterance || sheet.utterance || frozenBody.utterance || "").trim();
    var isReadonlyMode = !!(options.readonly || sheet.readonly);
    var accMode = String(options.accountMode || sheet.account_mode || "paper").toLowerCase();
    var paperGuardErr = String(options.paperAccountError || "");
    var roBanner = isReadonlyMode ? '<div class="ot-ro-banner">' + esc(_m("modal.readonly_banner", "只读守护状态：禁止真实下单")) + "</div>" : "";
    var guardBanner = paperGuardErr ? '<div class="otack otack-err" style="display:block">' + esc(paperGuardErr) + "</div>" : "";
    var envBadge = accMode === "live" ? "" : '<span class="otenv paper">模拟盘</span>';
    var submitBlocked = isReadonlyMode || !!paperGuardErr;
    var trialOnly = !!options.previewMode;
    var title = trialOnly ? "保证金与佣金试算（不发单）" : (sheet.intent === "oca_tp_sl" ? "持仓止盈止损确认" : (isBuy ? "买入订单确认" : "卖出订单确认"));
    var aiEditHtml = (aiMode && !trialOnly && pid && Object.keys(frozenBody).length)
      ? '<button type="button" class="ot-ai-edit" data-m="edit">微调 ↗</button>'
      : "";
    var aiStripHtml = (aiMode || uttText)
      ? '<div class="ot-ai-strip"><span class="ot-ai-strip-txt">' +
          (uttText ? ("AI 发起 · 指令原话：" + esc(uttText)) : esc(_m("modal.ai_badge", "由 AI 发起 — 请核对后确认"))) +
        "</span>" + aiEditHtml + "</div>"
      : "";
    var v7Hero = (root.IbkrTicketV7 && root.IbkrTicketV7.buildModalHeroHtml)
      ? root.IbkrTicketV7.buildModalHeroHtml(sheet, isBuy, trialOnly, envBadge)
      : null;
    var dlgDirCls = v7Hero && v7Hero.dirCls ? (" " + v7Hero.dirCls) : "";
    var headerHtml = v7Hero ? v7Hero.headerHtml : ('<div class="otdh"><span>' + esc(title) + '</span><div class="dlg-hd-r">' + envBadge + _closeBtn("data-m", "no") + "</div></div>");
    var heroOnlyHtml = v7Hero ? v7Hero.heroHtml : "";
    var autoCancelHtml = v7Hero ? v7Hero.autoCancelHtml : "";
    var canSkipTif = !!(sheet.tif_zh || String(sheet.tif || "DAY").toUpperCase() !== "GTD");
    var skipKeys = v7Hero && !trialOnly ? { "标的": 1, "方向": 1, "开平": 1, "数量": 1, "类型": 1, "价格": 1, "有效期": canSkipTif ? 1 : 0, "预估金额": 1, "预估权利金": 1, "预估佣金": 1, "提示": 1, "语音指令": uttText ? 1 : 0 } : null;
    var filteredRows = skipKeys
      ? (sheet.rows || []).filter(function (pair) {
          var k = String((pair && pair[0]) || "");
          var v = String((pair && pair[1]) || "");
          if (skipKeys[k]) return false;
          if (k === "价格管理" && v === "开启") return false;
          return true;
        })
      : (sheet.rows || []);
    var rowsHtml = renderKvRows(filteredRows, isBuy);
    var sheetWarns = Array.isArray(sheet.warnings) ? sheet.warnings.filter(Boolean) : [];
    var sheetWarnHtml = !trialOnly && sheetWarns.length ? '<div class="otack" style="display:block">' + esc(sheetWarns.join("；")) + "</div>" : "";
    var okText = (v7Hero && v7Hero.okLabel) || "确认提交";
    var submitBtnHtml = trialOnly ? "" : '<button type="button" class="otok ' + (isBuy ? "tbuy" : "tsell") + '" data-m="ok"' + ((aiMode || submitBlocked) ? " disabled" : "") + ">" + (submitBlocked ? "只读/禁下单" : (aiMode ? "请核对 (1s)" : esc(okText))) + "</button>";
    var skipInitLbl = isReadonlyMode ? "只读跳过" : "已拦截";
    var wiBoxHtml = trialOnly
      ? '<div class="ot-wi-box" id="otWhatIfRow"><div class="ot-wi-hd"><span>IBKR 保证金与佣金试算</span><span class="num" id="otWhatIfShort">' + (submitBlocked ? skipInitLbl : "试算中...") + '</span></div><div id="otWhatIfVal" class="ot-wi-body"></div></div>'
      : '<div class="ot-wi-compact" id="otWhatIfRow"><div id="otWhatIfVal"><div class="ot-wi-compact-hd"><span id="otWhatIfShort">' + (submitBlocked ? skipInitLbl : "保证金试算中...") + "</span></div></div></div>";
    var bodyContentHtml = trialOnly
      ? (aiStripHtml + roBanner + guardBanner + rowsHtml + wiBoxHtml)
      : (aiStripHtml + roBanner + guardBanner +
          '<div class="ot-ticket-card">' +
            heroOnlyHtml +
            (rowsHtml ? '<div class="ot-card-rows">' + rowsHtml + "</div>" : "") +
            wiBoxHtml +
          "</div>" +
          autoCancelHtml + sheetWarnHtml);
    m.innerHTML =
      '<div class="otdlg ot-dlg-wide' + dlgDirCls + '" role="dialog" aria-modal="true">' +
        headerHtml +
        '<div class="otdb">' + bodyContentHtml +
          '<div id="otAckWarn" class="otack" style="display:none"></div>' +
        "</div>" +
        '<div class="otdf"><button type="button" class="otcancel" data-m="no">' + (trialOnly ? "关闭" : "取消") + "</button>" + submitBtnHtml + "</div>" +
      "</div>";
    m._busy = false;
    m.classList.add("on");
    pushEsc(function () { close({ dismissPreview: true }); });

    var okBtnInit = m.querySelector(".otok");
    var cancelBtnInit = m.querySelector(".otcancel");
    if (aiMode && !submitBlocked && okBtnInit) {
      cooldownTimer = setTimeout(function () {
        cooldownTimer = null;
        if (myEpoch !== modalEpoch || !m.classList.contains("on")) return;
        okBtnInit.disabled = false;
        okBtnInit.textContent = "确认提交";
      }, 1000);
      if (cancelBtnInit && cancelBtnInit.focus) cancelBtnInit.focus();
    } else if (okBtnInit && !okBtnInit.disabled && okBtnInit.focus) {
      okBtnInit.focus();
    }

    function runWhatIf() {
      var shortEl = document.getElementById("otWhatIfShort"), valEl = document.getElementById("otWhatIfVal");
      if (submitBlocked) {
        var skipLbl = isReadonlyMode ? "只读跳过" : "已拦截";
        if (trialOnly) { if (shortEl) shortEl.textContent = skipLbl; if (valEl) valEl.innerHTML = ""; }
        else if (valEl) valEl.innerHTML = '<div class="ot-wi-compact-hd"><span id="otWhatIfShort">' + esc(skipLbl) + "</span></div>";
        return;
      }
      var seq = ++whatifSeq, runLbl = "试算中...";
      if (trialOnly) { if (shortEl) shortEl.textContent = runLbl; if (valEl) valEl.innerHTML = ""; }
      else if (valEl) valEl.innerHTML = '<div class="ot-wi-compact-hd"><span id="otWhatIfShort">' + esc(runLbl) + "</span></div>";
      reqJson("/api/order-ticket/whatif", { method: "POST", json: frozenBody }).then(function (w) {
        if (seq !== whatifSeq || myEpoch !== modalEpoch || !m.classList.contains("on")) return;
        if (!trialOnly && root.IbkrTicketV7 && root.IbkrTicketV7.buildModalWhatIfHtml) {
          if (valEl) valEl.innerHTML = root.IbkrTicketV7.buildModalWhatIfHtml(w, false);
          return;
        }
        if (w && !w.ok) {
          if (shortEl) shortEl.textContent = "试算未通过";
          if (valEl) {
            var errText = (w.warnings && w.warnings.length) ? w.warnings.join("；") : (w.message || "试算未获通过");
            valEl.innerHTML = '<div class="otack otack-err" style="display:block">' + esc(errText) + "</div>";
          }
          return;
        }
        if (shortEl) {
          shortEl.textContent = w && w.margin_states && w.margin_states.init_margin
            ? ("初始保证金变化 " + (w.margin_states.init_margin.change || "--"))
            : ((w && w.margin) || "拿不到");
        }
        if (valEl) valEl.innerHTML = marginStatesHtml(w);
      }).catch(function () {
        if (seq === whatifSeq) {
          if (shortEl && trialOnly) shortEl.textContent = "试算失败";
          else if (valEl) valEl.innerHTML = '<div class="ot-wi-compact-hd"><span id="otWhatIfShort">保证金试算失败</span><button type="button" class="dlg-link" data-m="whatif">↻</button></div>';
        }
      });
    }
    runWhatIf();

    var pendingAck = null;
    m.onkeydown = function (e) {
      if (!e || !m.classList.contains("on")) return;
      var k = e.key || e.code;
      if ((k === " " || k === "Space" || k === "Enter") && e.target && e.target.closest && e.target.closest('[data-m="ok"],[data-m="ackok"]')) {
        if (e.preventDefault) e.preventDefault();
        if (e.stopPropagation) e.stopPropagation();
        toast(_m("modal.mouse_only", "防误触：请用鼠标或触控点击确认提交"), "warn");
      }
    };
    m.onclick = function (e) {
      var b = e.target && e.target.closest ? e.target.closest("[data-m]") : null;
      if (e.target === m || (b && b.getAttribute("data-m") === "no")) {
        close({ dismissPreview: true });
        return;
      }
      if (!b || b.disabled || m._busy) return;
      var act = b.getAttribute("data-m");
      if (act === "whatif") {
        runWhatIf();
        return;
      }
      if (act === "edit" || act === "editfail") {
        var backTicket = function () {
          close({ dismissPreview: false });
          if (root.OrderHub && root.OrderHub.openTicketFromPreview) {
            root.OrderHub.openTicketFromPreview(frozenBody, { aiInitiated: !!aiMode, utterance: uttText });
          }
        };
        if (!pid || act === "editfail") { backTicket(); return; }
        m._busy = true;
        b.disabled = true;
        b.textContent = "载入中...";
        reqJson("/api/order-ticket/preview-record/" + encodeURIComponent(pid) + "/dismiss", {
          method: "POST",
          json: {},
        }).then(function () {
          if (myEpoch !== modalEpoch) return;
          m._busy = false;
          backTicket();
        }).catch(function () {
          if (myEpoch !== modalEpoch) return;
          m._busy = false;
          b.disabled = false;
          b.textContent = "回票据微调";
          toast(_m("modal.dismiss_failed", "作废旧预览失败，请关闭重试"), "error");
        });
        return;
      }
      if (act !== "ok" && act !== "ackok") return;
      if (e && typeof e.detail === "number" && e.detail === 0) {
        if (e.preventDefault) e.preventDefault();
        toast(_m("modal.mouse_only", "防误触：请用鼠标或触控点击确认提交"), "warn");
        return;
      }
      m._busy = true;
      b.disabled = true;

      var req = (act === "ackok" && pendingAck)
        ? reqJson("/api/order-ticket/draft/" + encodeURIComponent(pendingAck.draft_id) + "/confirm", {
            method: "POST",
            json: {
              confirmed: true,
              confirm_token: pendingAck.confirm_token,
              ack_over_limit: !!pendingAck.need_over_limit_ack,
              ack_warnings: !!pendingAck.need_ack,
            },
          })
        : reqJson("/api/order-ticket/commit", {
            method: "POST",
            json: Object.assign({ confirmed: true }, frozenBody),
          });

      req.then(function (out) {
        if (myEpoch !== modalEpoch) return;
        m._busy = false;
        if (out && !out.ok && (out.need_over_limit_ack || out.need_ack) && out.draft_id && out.confirm_token) {
          pendingAck = out;
          var warnEl = document.getElementById("otAckWarn");
          if (warnEl) {
            warnEl.style.display = "block";
            warnEl.textContent = out.message || _m("modal.risk_ack_prompt", "触发风控确认，确认风险后继续提交");
          }
          b.setAttribute("data-m", "ackok");
          b.textContent = "确认继续提交";
          b.disabled = false;
          return;
        }
        if (out && !out.ok) {
          var warnBox = document.getElementById("otAckWarn");
          if (warnBox) {
            warnBox.className = "otack otack-err";
            warnBox.style.display = "block";
            warnBox.textContent = (out && (out.message || out.toast)) || "提交未成功";
          }
          b.disabled = true;
          b.textContent = "提交被拒";
          var editBtn = m.querySelector("[data-m='edit']");
          if (editBtn) {
            editBtn.setAttribute("data-m", "editfail");
            editBtn.textContent = "回票据修改";
          }
          var closeBtn = m.querySelector("[data-m='no']");
          if (closeBtn) closeBtn.textContent = "关闭";
          toast((out && (out.toast || out.message)) || "提交未成功", "error");
          afterDone(options, Object.assign({}, out || {}, { frozenBody: frozenBody }));
          return;
        }
        close({ dismissPreview: false });
        var msg = (out && (out.toast || out.message)) || "";
        if (msg) toast(msg, out && out.ok ? "info" : "error");
        afterDone(options, Object.assign({}, out || {}, { frozenBody: frozenBody }));
      }).catch(function () {
        if (myEpoch !== modalEpoch) return;
        m._busy = false;
        b.disabled = false;
        var warnBox = document.getElementById("otAckWarn");
        if (warnBox) {
          warnBox.className = "otack otack-err";
          warnBox.style.display = "block";
          warnBox.textContent = _m("modal.net_unknown", "请求异常，请到订单页核对勿重发");
        }
        toast("提交请求失败", "error");
      });
    };
  }

  function openCancel(opts) {
    var options = opts || {};
    var m = ensureMask();
    var isManual = !!(options.manual && Number(options.permId || 0) > 0 && !options.draftId);
    if (!m || (!options.draftId && !isManual)) return;
    var myEpoch = ++modalEpoch;
    clearTimers();

    var isBlocked = options.canCancel === false;
    var isBuyC = String(options.side || "").toUpperCase() === "BUY";
    var idTag = options.orderId ? ("#" + String(options.orderId)) : (options.shortId || "");
    var sideQtyStr = _sideZh(options.side) + " " + String(options.qty || "--");
    var pxStr = options.limitPrice != null && options.limitPrice !== "" ? String(options.limitPrice) : "市价";
    var childHtml = (options.children && options.children.length)
      ? '<div class="ot-wi-compact"><div class="ot-wi-compact-hd"><span>连带撤销关联子单 <b class="num">' + esc(options.children.join("、")) + "</b></span></div></div>"
      : "";
    var warnHtml = isBlocked
      ? '<div class="otack otack-err" style="display:block">' + esc(options.blockReason || "当前状态不可撤单") + "</div>"
      : "";

    var cardRight = '<div class="dlg-hero-r"><div class="dlg-hero-amt">' + esc(pxStr) + '</div><div class="dlg-hero-sub">委托价</div></div>';
    m.innerHTML =
      '<div class="otdlg dir-sell" role="dialog" aria-modal="true">' +
        '<div class="otdh"><div class="dlg-hd-l"><span>撤销委托</span>' + (idTag ? '<span class="dlg-name num">' + esc(idTag) + "</span>" : "") + '</div><div class="dlg-hd-r">' + _closeBtn("data-mc", "no") + "</div></div>" +
        '<div class="otdb">' + _ticketCardHtml(isBuyC, sideQtyStr, options.symbol || "--", _typeZh(options.orderType || "LMT"), cardRight, childHtml) +
          warnHtml + '<div id="omCancelErr" class="otack otack-err" style="display:none"></div></div>' +
        '<div class="otdf"><button type="button" class="otcancel" data-mc="no">取消</button><button type="button" class="otok tsell" data-mc="ok"' + (isBlocked ? " disabled" : "") + ">确认撤单</button></div>" +
      "</div>";
    m._busy = false;
    m.classList.add("on");
    pushEsc(function () { close(); });

    m.onclick = function (e) {
      var b = e.target && e.target.closest ? e.target.closest("[data-mc]") : null;
      if (e.target === m || (b && b.getAttribute("data-mc") === "no")) {
        close();
        return;
      }
      if (!b || b.getAttribute("data-mc") !== "ok" || b.disabled || m._busy) return;
      m._busy = true;
      b.disabled = true;
      var tokUrl = isManual
        ? ("/api/order-ticket/manual-order/" + encodeURIComponent(String(options.permId)) + "/cancel-token")
        : ("/api/order-ticket/confirm-token/" + encodeURIComponent(options.draftId));
      var cancelUrl = isManual
        ? ("/api/order-ticket/manual-order/" + encodeURIComponent(String(options.permId)) + "/cancel")
        : ("/api/order-ticket/order/" + encodeURIComponent(options.draftId) + "/cancel");
      reqJson(tokUrl, {
        method: "POST",
        json: isManual ? {} : { action: "cancel", order_id: options.orderId || "" },
      }).then(function (tok) {
        if (myEpoch !== modalEpoch) return null;
        if (!tok || !tok.ok || !tok.token) {
          throw new Error((tok && (tok.error || tok.message)) || "无法签发撤单确认令牌");
        }
        return reqJson(cancelUrl, {
          method: "POST",
          json: { confirmed: true, confirm_token: tok.token, order_id: options.orderId || "" },
        });
      }).then(function (out) {
        if (!out || myEpoch !== modalEpoch) return;
        m._busy = false;
        if (!out.ok) {
          var errBox = document.getElementById("omCancelErr");
          if (errBox) { errBox.style.display = "block"; errBox.textContent = out.message || "撤单未成功"; }
          b.disabled = false;
          b.textContent = "重试撤单";
          toast(out.message || "撤单未成功", "error");
          afterDone(options, out);
          return;
        }
        close();
        toast(out.message || "已提交撤单", "info");
        afterDone(options, out);
      }).catch(function (err) {
        if (myEpoch !== modalEpoch) return;
        m._busy = false;
        b.disabled = false;
        toast((err && err.message) || "撤单请求失败", "error");
      });
    };
  }

  function openAmend(opts) {
    var options = opts || {};
    var m = ensureMask();
    var isManual = !!(options.manual || !options.draftId);
    if (!m || (!options.draftId && !(isManual && Number(options.permId) > 0))) return;
    var myEpoch = ++modalEpoch;
    clearTimers();

    var otype = String(options.orderType || "LMT").toUpperCase();
    var needLmt = otype !== "STP" && otype !== "MIT";
    var origQty = Number(options.totalQty || options.qty || 0);
    var filledQty = Math.max(0, Number(options.filled || 0));
    if (root.IbkrTicketV7 && root.IbkrTicketV7.buildAmendModalHtml) {
      m.innerHTML = root.IbkrTicketV7.buildAmendModalHtml(options, { sideZh: _sideZh, typeZh: _typeZh });
    } else {
      var isBuyFb = String(options.side || "").toUpperCase() === "BUY";
      m.innerHTML =
        '<div class="otdlg ' + (isBuyFb ? "dir-buy" : "dir-sell") + '" role="dialog" aria-modal="true">' +
          '<div class="otdh"><span>修改委托</span>' + _closeBtn("data-ma", "no") + "</div>" +
          '<div class="otdb"><div class="ot-amend-box">' +
            '<div class="ot-amend-row"><label for="omAmendQty">委托数量</label><input id="omAmendQty" class="num" type="number" step="1" min="' + (filledQty + 1) + '" value="' + esc(origQty || "") + '"></div>' +
            (needLmt ? '<div class="ot-amend-row"><label for="omAmendLmt">委托限价</label><input id="omAmendLmt" class="num" type="number" step="0.01" min="0.01" value="' + esc(options.limitPrice != null ? options.limitPrice : "") + '"></div>' : "") +
          '</div><div id="omAmendErr" class="otack otack-err" style="display:none"></div></div>' +
          '<div class="otdf"><button type="button" class="otcancel" data-ma="no">取消</button><button type="button" class="otok ' + (isBuyFb ? "tbuy" : "tsell") + '" data-ma="ok">确认修改</button></div>' +
        "</div>";
    }
    m._busy = false;
    m.classList.add("on");
    pushEsc(function () { close(); });
    if (root.DeskInspector && root.DeskInspector.bindAmendDiffAndSpread) root.DeskInspector.bindAmendDiffAndSpread(m, options);
    if ((options.nextLimitPrice != null && options.nextLimitPrice !== "") || (options.nextStopPrice != null && options.nextStopPrice !== "")) {
      var trigInp = document.getElementById("omAmendLmt") || document.getElementById("omAmendStop");
      if (trigInp && typeof trigInp.dispatchEvent === "function" && typeof Event === "function") {
        try { trigInp.dispatchEvent(new Event("input", { bubbles: true })); } catch (_e) {}
      }
    }

    m.onclick = function (e) {
      var stepBtn = e.target && e.target.closest ? e.target.closest("[data-amend-step]") : null;
      if (stepBtn && !stepBtn.disabled) {
        var kind = stepBtn.getAttribute("data-amend-step");
        var delta = parseFloat(stepBtn.getAttribute("data-delta") || "0");
        var targetId = kind === "qty" ? "omAmendQty" : (kind === "stop" ? "omAmendStop" : "omAmendLmt");
        var inpStep = document.getElementById(targetId);
        if (inpStep && !inpStep.disabled && isFinite(delta)) {
          var cur = parseFloat(inpStep.value);
          var base = isFinite(cur) ? cur : (kind === "qty" ? origQty : 0);
          var nextV = base + delta;
          if (kind === "qty") inpStep.value = String(Math.max(filledQty + 1, Math.round(nextV)));
          else inpStep.value = Math.max(0.01, nextV).toFixed(2);
          try { inpStep.dispatchEvent(new Event("input", { bubbles: true })); } catch (_e) {}
        }
        return;
      }
      var fillBtn = e.target && e.target.closest ? e.target.closest("[data-fill-lmt]") : null;
      if (fillBtn && !fillBtn.disabled) {
        var inp = document.getElementById("omAmendLmt");
        if (inp) {
          inp.value = fillBtn.getAttribute("data-fill-lmt") || "";
          try { inp.dispatchEvent(new Event("input", { bubbles: true })); } catch (_e) {}
        }
        return;
      }
      var b = e.target && e.target.closest ? e.target.closest("[data-ma]") : null;
      if (e.target === m || (b && b.getAttribute("data-ma") === "no")) {
        close();
        return;
      }
      if (!b || b.getAttribute("data-ma") !== "ok" || b.disabled || m._busy) return;
      var qtyIn = document.getElementById("omAmendQty");
      var newQty = null;
      if (qtyIn && !qtyIn.disabled && qtyIn.value !== "") {
        var parsedQ = parseFloat(qtyIn.value);
        if (!isFinite(parsedQ) || parsedQ <= 0 || Math.abs(parsedQ - Math.round(parsedQ)) > 1e-6) {
          toast("新委托数量必须为大于 0 的整数", "error");
          return;
        }
        var intQ = Math.round(parsedQ);
        if (filledQty > 0 && intQ <= filledQty) {
          toast("新总数量必须严格大于已成交数量 (" + filledQty + ")", "error");
          return;
        }
        if (!(origQty > 0 && Math.abs(intQ - origQty) < 1e-6)) newQty = intQ;
      }
      var lmtIn = document.getElementById("omAmendLmt");
      var newLmt = null;
      if (needLmt) {
        newLmt = lmtIn ? parseFloat(lmtIn.value) : NaN;
        if (!isFinite(newLmt) || newLmt <= 0) {
          toast("请输入大于 0 的新限价", "error");
          return;
        }
      }
      var stopIn = document.getElementById("omAmendStop");
      var newStop = null;
      if (stopIn && (stopIn.value !== "" || !needLmt)) {
        newStop = parseFloat(stopIn.value);
        if (!isFinite(newStop) || newStop <= 0) {
          toast("止损触发价必须大于 0", "error");
          return;
        }
      }
      m._busy = true;
      b.disabled = true;
      var tokUrl = isManual
        ? ("/api/order-ticket/manual-order/" + encodeURIComponent(String(options.permId)) + "/amend-token")
        : ("/api/order-ticket/confirm-token/" + encodeURIComponent(options.draftId));
      var amendUrl = isManual
        ? ("/api/order-ticket/manual-order/" + encodeURIComponent(String(options.permId)) + "/amend")
        : ("/api/order-ticket/order/" + encodeURIComponent(options.draftId) + "/amend");
      reqJson(tokUrl, {
        method: "POST",
        json: isManual
          ? { limit_price: newLmt, stop_price: newStop, qty: newQty }
          : { action: "amend", order_id: options.orderId || "", limit_price: newLmt, stop_price: newStop, qty: newQty },
      }).then(function (tok) {
        if (myEpoch !== modalEpoch) return null;
        if (!tok || !tok.ok || !tok.token) {
          throw new Error((tok && (tok.error || tok.message)) || "无法签发改单确认令牌");
        }
        return reqJson(amendUrl, {
          method: "POST",
          json: {
            confirmed: true,
            confirm_token: tok.token,
            order_id: options.orderId || "",
            limit_price: newLmt,
            stop_price: newStop,
            qty: newQty,
          },
        });
      }).then(function (out) {
        if (!out || myEpoch !== modalEpoch) return;
        m._busy = false;
        if (!out.ok) {
          var errBox = document.getElementById("omAmendErr");
          if (errBox) { errBox.style.display = "block"; errBox.textContent = out.message || "改单未成功"; }
          b.disabled = false;
          b.textContent = "重试修改";
          toast(out.message || "改单未成功", "error");
          afterDone(options, out);
          return;
        }
        close();
        if (root.DeskInspector && root.DeskInspector.applyOptimisticAmend) {
          root.DeskInspector.applyOptimisticAmend({
            symbol: options.symbol,
            permId: options.permId,
            draftId: options.draftId,
            orderId: options.orderId,
            limitPrice: out.limit_price != null ? out.limit_price : newLmt,
            stopPrice: out.stop_price != null ? out.stop_price : newStop,
            qty: out.qty != null ? out.qty : newQty,
          });
        }
        if (root.OrderHub && root.OrderHub.refreshSnapshot) root.OrderHub.refreshSnapshot();
        toast(out.message || "已提交修改委托", "info");
        afterDone(options, out);
      }).catch(function (err) {
        if (myEpoch !== modalEpoch) return;
        m._busy = false;
        b.disabled = false;
        var msg = (err && err.message) || "改单请求失败";
        var errBox = document.getElementById("omAmendErr");
        if (errBox) { errBox.style.display = "block"; errBox.textContent = msg; }
        b.textContent = "重试修改";
        toast(msg, "error");
      });
    };
  }

  function openGlobalCancel(opts) {
    var options = opts || {};
    var m = ensureMask();
    if (!m) return;
    var myEpoch = ++modalEpoch;
    clearTimers();

    m.innerHTML =
      '<div class="otdlg dir-warn" role="dialog" aria-modal="true">' +
        '<div class="otdh"><span>一键全撤</span>' + _closeBtn("data-mg", "no") + "</div>" +
        '<div class="otdb">' +
          '<div class="otack" style="display:block">将撤销账户内全部活动委托（含 TWS 与移动端手工挂单），此操作不可恢复。</div>' +
        "</div>" +
        '<div class="otdf">' +
          '<button type="button" class="otcancel" data-mg="no">取消</button>' +
          '<button type="button" class="otok tsell" data-mg="ok" disabled>加载安全令牌...</button>' +
        "</div>" +
      "</div>";
    m._busy = false;
    m.classList.add("on");
    pushEsc(function () { close(); });

    var tokenVal = "";
    reqJson("/api/orders/global-cancel-token").then(function (tok) {
      if (myEpoch !== modalEpoch || !m.classList.contains("on")) return;
      var okBtn = m.querySelector("[data-mg='ok']");
      if (!tok || !tok.ok || !tok.token) {
        if (okBtn) okBtn.textContent = "令牌失效";
        return;
      }
      tokenVal = tok.token;
      if (okBtn) {
        okBtn.disabled = false;
        okBtn.textContent = "确认一键全撤";
      }
    }).catch(function () {});

    m.onclick = function (e) {
      var b = e.target && e.target.closest ? e.target.closest("[data-mg]") : null;
      if (e.target === m || (b && b.getAttribute("data-mg") === "no")) {
        close();
        return;
      }
      if (!b || b.getAttribute("data-mg") !== "ok" || b.disabled || m._busy || !tokenVal) return;
      m._busy = true;
      b.disabled = true;
      reqJson("/api/orders/global-cancel", {
        method: "POST",
        json: { token: tokenVal },
      }).then(function (out) {
        if (myEpoch !== modalEpoch) return;
        m._busy = false;
        close();
        toast((out && out.message) || "已执行一键全撤", out && out.ok ? "info" : "error");
        afterDone(options, out);
      }).catch(function () {
        if (myEpoch !== modalEpoch) return;
        m._busy = false;
        b.disabled = false;
        toast("一键全撤失败", "error");
      });
    };
  }

  function openRuleDraftConfirm(opts) {
    var options = opts || {};
    var m = ensureMask();
    if (!m || !options.draftId) return;
    var myEpoch = ++modalEpoch;
    clearTimers();
    var isBuy = String(options.side || "").toUpperCase() === "BUY";
    var sideQtyStr = _sideZh(options.side) + " " + String(options.qty || "--");
    var typePxStr = _typeZh(options.orderType || "LMT") + " " + String(options.limitPrice || "--");
    var extraRows = [];
    if (options.margin) extraRows.push(["保证金影响", String(options.margin)]);
    var needOver = !!options.overLimit;
    var overHtml = needOver
      ? '<div class="otack" style="display:block">' + esc((options.limitReasons || []).join("；") || "超过账户硬限制") + "</div>"
      : "";
    var ruleWarns = (Array.isArray(options.warnings) ? options.warnings : []).filter(function (w) {
      var s = String(w || "").trim();
      return s && s.indexOf("GTC 自动撤销提醒") < 0 && s.indexOf("跳空时止损限价单") < 0;
    });
    var warnHtml = ruleWarns.length
      ? '<div class="otack" style="display:block">' + esc(ruleWarns.join("；")) + "</div>"
      : "";

    var ruleRight = options.notional != null && options.notional !== ""
      ? '<div class="dlg-hero-r"><div class="dlg-hero-amt">' + esc(String(options.notional)) + '</div><div class="dlg-hero-sub">预估金额</div></div>'
      : "";
    var ruleFoot = extraRows.length ? '<div class="ot-card-rows">' + renderKvRows(extraRows, isBuy) + "</div>" : "";
    m.innerHTML =
      '<div class="otdlg ' + (isBuy ? "dir-buy" : "dir-sell") + '" role="dialog" aria-modal="true">' +
        '<div class="otdh"><div class="dlg-hd-l"><span>' + esc(needOver ? "超过硬限制，需二次确认" : "确认策略待办下单") + '</span></div><div class="dlg-hd-r">' + _closeBtn("data-mr", "no") + "</div></div>" +
        '<div class="otdb">' + _ticketCardHtml(isBuy, sideQtyStr, options.symbol || "--", typePxStr + " · " + String(options.tif || "DAY"), ruleRight, ruleFoot) +
          overHtml + warnHtml + '<div id="otRuleAck" class="otack" style="display:none"></div></div>' +
        '<div class="otdf"><button type="button" class="otcancel" data-mr="no">取消</button><button type="button" class="otok ' + (isBuy ? "tbuy" : "tsell") + '" data-mr="ok">' + (needOver ? "确认已知超限风险" : "确认提交") + "</button></div>" +
      "</div>";
    m._busy = false;
    m.classList.add("on");
    pushEsc(function () { close(); });

    var overAcked = false;
    m.onclick = function (e) {
      var b = e.target && e.target.closest ? e.target.closest("[data-mr]") : null;
      if (e.target === m || (b && b.getAttribute("data-mr") === "no")) {
        close();
        return;
      }
      if (!b || b.getAttribute("data-mr") !== "ok" || b.disabled || m._busy) return;
      if (needOver && !overAcked) {
        overAcked = true;
        b.textContent = "最终确认提交";
        var ruleAck = document.getElementById("otRuleAck");
        if (ruleAck) {
          ruleAck.style.display = "block";
          ruleAck.textContent = "已确认超限条件。再点击一次正式向 Gateway 发单。";
        }
        return;
      }
      m._busy = true;
      b.disabled = true;
      reqJson("/api/order-ticket/confirm-token/" + encodeURIComponent(options.draftId), {
        method: "POST",
        json: { action: "submit" },
      }).then(function (tok) {
        if (myEpoch !== modalEpoch) return null;
        if (!tok || !tok.ok || !tok.token) throw new Error((tok && (tok.error || tok.message)) || "获取令牌失败");
        return reqJson("/api/order-ticket/draft/" + encodeURIComponent(options.draftId) + "/confirm", {
          method: "POST",
          json: {
            confirmed: true,
            confirm_token: tok.token,
            ack_over_limit: overAcked,
            ack_warnings: !!(options.warnings && options.warnings.length),
          },
        });
      }).then(function (out) {
        if (!out || myEpoch !== modalEpoch) return;
        m._busy = false;
        close();
        toast(out.message || (out.ok ? "已提交" : "提交失败"), out.ok ? "info" : "error");
        afterDone(options, out);
      }).catch(function (err) {
        if (myEpoch !== modalEpoch) return;
        m._busy = false;
        b.disabled = false;
        toast((err && err.message) || "提交失败", "error");
      });
    };
  }

  function _fmtOptPx(v) {
    if (v == null || v === "") return "--";
    var n = Number(v);
    return isFinite(n) ? String(n) : esc(v);
  }

  function _spreadStatusText(sheet) {
    if (sheet.op !== "amend") return "";
    if (sheet.crosses_spread === true || sheet.spread_check_status === "checked_crossing") {
      return "新限价已穿盘口，提交后可能立即成交";
    }
    return "";
  }

  function _renderActionDiffHtml(sheet) {
    if (sheet.op === "amend") {
      var b = sheet.before || {};
      var a = sheet.after || {};
      var rows = [];
      if (b.stop_price != null || a.stop_price != null) {
        rows.push(["止损触发价", _fmtOptPx(b.stop_price) + " → " + _fmtOptPx(a.stop_price)]);
      }
      if (sheet.conditions_zh) {
        rows.push(["保留触发条件", String(sheet.conditions_zh)]);
      }
      return rows.length ? '<div class="ot-card-rows">' + renderKvRows(rows, false) + "</div>" : "";
    }
    var legs = Array.isArray(sheet.legs) ? sheet.legs : [];
    if (!legs.length) return "";
    var legRows = legs.map(function (item) {
      var pxStr = item.limit_price != null ? _fmtOptPx(item.limit_price) : "--";
      if (item.stop_price != null) pxStr += " / 触发 " + _fmtOptPx(item.stop_price);
      return '<tr><td class="num">#' + esc(item.ib_order_id) + "</td><td>" + esc(item.leg_role_zh || item.leg_role || "--") +
        "</td><td>" + esc(_typeZh(item.order_type)) + '</td><td class="num">' + esc(pxStr) + "</td><td>" + esc(item.status || "--") + "</td></tr>";
    }).join("");
    return '<div class="ot-wi-compact"><table class="ot-wi-tbl"><thead><tr><th>单号</th><th>腿角色</th><th>类型</th><th>价格</th><th>状态</th></tr></thead><tbody>' + legRows + "</tbody></table></div>";
  }

  function openActionPreview(opts) {
    var options = opts || {};
    var existingMask = typeof document !== "undefined" ? document.getElementById(MASK_ID) : null;
    if (options.aiInitiated && isModalOpen(existingMask)) {
      toast(_m("modal.busy_open", "请先处理当前待核对弹窗"), "warn");
      return false;
    }
    if (!options.sheet && options.previewId) {
      var loadEpoch = modalEpoch;
      reqJson("/api/order-ticket/action-preview/" + encodeURIComponent(options.previewId)).then(function (rec) {
        var curMask = typeof document !== "undefined" ? document.getElementById(MASK_ID) : null;
        if (loadEpoch !== modalEpoch || (options.aiInitiated && isModalOpen(curMask))) return;
        if (!rec || !rec.ok || !rec.sheet) {
          toast((rec && rec.message) || _m("modal.action_expired", "改撤预览不存在或已过期"), "error");
          return;
        }
        if (rec.prompt_overrides && root.DeskGlossary && root.DeskGlossary.setPromptOverrides) root.DeskGlossary.setPromptOverrides(rec.prompt_overrides);
        openActionPreview({
          sheet: rec.sheet,
          previewId: rec.preview_id,
          aiInitiated: !!rec.ai_initiated,
          readonly: !!rec.readonly,
          onDone: options.onDone,
        });
      });
      return true;
    }

    var sheet = options.sheet;
    if (!sheet) return false;
    var m = ensureMask();
    if (!m) return false;
    if (options.aiInitiated && isModalOpen(m)) {
      toast(_m("modal.busy_open", "请先处理当前待核对弹窗"), "warn");
      return false;
    }

    var myEpoch = ++modalEpoch;
    clearTimers();
    var pid = String(options.previewId || sheet.preview_id || "");
    var aiMode = !!(options.aiInitiated || sheet.ai_initiated);
    if (m.dataset) {
      delete m.dataset.previewId;
      delete m.dataset.aiPreviewId;
      if (pid) m.dataset.actionPreviewId = pid;
      else delete m.dataset.actionPreviewId;
    }

    var isBuy = String(sheet.side || "BUY").toUpperCase() === "BUY";
    var isCancel = sheet.op === "cancel";
    var sideQtyStr = _sideZh(sheet.side) + " " + String(sheet.qty || "--");
    var subLine = _typeZh(sheet.order_type) + " · " + String(sheet.tif || "DAY") + (sheet.leg_role_zh ? " · " + String(sheet.leg_role_zh) : "");
    var noteStr = String(sheet.ai_note || "").trim().slice(0, 160);
    var aiStripText = noteStr
      ? ("AI 说明：" + esc(noteStr))
      : (aiMode ? esc(_m("modal.ai_action_badge", "由 AI 发起 — 挂单改撤核对")) : "");
    var aiStripHtml = aiStripText ? '<div class="ot-ai-strip"><span class="ot-ai-strip-txt">' + aiStripText + "</span></div>" : "";
    var roBanner = (options.readonly || sheet.readonly)
      ? '<div class="ot-ro-banner">' + esc(_m("modal.readonly_action_banner", "只读守护状态：仅模拟预检，不真实改撤")) + "</div>"
      : "";
    var diffHtml = _renderActionDiffHtml(sheet);
    var rightHeroHtml = "";
    if (!isCancel && sheet.before && sheet.after) {
      var amendSub = sheet.spread_check_status === "unknown_non_realtime" ? "修改限价 · 无实时盘口" : "修改限价";
      rightHeroHtml = '<div class="dlg-hero-r"><div class="dlg-hero-amt"><span class="ot-old-px">' + esc(_fmtOptPx(sheet.before.limit_price)) + "</span>" + esc(_fmtOptPx(sheet.after.limit_price)) + '</div><div class="dlg-hero-sub">' + amendSub + "</div></div>";
    } else if (isCancel && Array.isArray(sheet.affected_order_ids) && sheet.affected_order_ids.length > 1) {
      rightHeroHtml = '<div class="dlg-hero-r"><div class="dlg-hero-amt">' + sheet.affected_order_ids.length + ' 笔</div><div class="dlg-hero-sub">整组撤单</div></div>';
    }
    var warns = Array.isArray(sheet.warnings) ? sheet.warnings.filter(Boolean) : [];
    var spreadWarn = _spreadStatusText(sheet);
    if (spreadWarn && warns.join("；").indexOf("穿盘口") < 0) warns.push(spreadWarn);
    var warnHtml = '<div id="otApvAck" class="otack"' + (warns.length ? ' style="display:block"' : ' style="display:none"') + ">" +
      esc(warns.join("；")) + "</div>";
    var btnText = String(sheet.button_label || (isCancel ? "确认撤单" : "确认改价"));
    var okCls = isCancel ? "tsell" : (isBuy ? "tbuy" : "tsell");
    var dlgDir = isCancel ? "dir-sell" : (isBuy ? "dir-buy" : "dir-sell");

    m.innerHTML =
      '<div class="otdlg ot-dlg-wide ' + dlgDir + '" role="dialog" aria-modal="true">' +
        '<div class="otdh"><div class="dlg-hd-l"><span>' + esc(sheet.title || "既有挂单改撤核对") + '</span><span class="dlg-name num">#' + esc(String(sheet.target_order_id || "--")) + '</span></div><div class="dlg-hd-r">' + _closeBtn("data-apv", "close") + "</div></div>" +
        '<div class="otdb">' + aiStripHtml + roBanner +
          _ticketCardHtml(isBuy, sideQtyStr, String(sheet.contract_label || sheet.symbol || "--"), subLine, rightHeroHtml, diffHtml) +
          warnHtml + "</div>" +
        '<div class="otdf"><button type="button" class="otcancel" data-apv="no">取消</button><button type="button" class="otok ' + okCls + '" data-apv="ok" disabled>请核对 (1s)</button></div>' +
      "</div>";

    m._busy = false;
    m._commitStarted = false;
    m.classList.add("on");
    pushEsc(function () { close({ dismissPreview: !m._commitStarted }); });

    var okBtn = m.querySelector('[data-apv="ok"]');
    var cancelBtn = m.querySelector('[data-apv="no"]');
    if (cancelBtn && cancelBtn.focus) cancelBtn.focus();
    cooldownTimer = setTimeout(function () {
      cooldownTimer = null;
      if (myEpoch !== modalEpoch || !m.classList.contains("on") || m._commitStarted) return;
      if (okBtn) {
        okBtn.disabled = false;
        okBtn.textContent = btnText;
      }
    }, 1000);

    m.onkeydown = function (e) {
      if (!e || !m.classList.contains("on")) return;
      var k = e.key || e.code;
      if ((k === " " || k === "Space" || k === "Enter") && e.target && e.target.closest && e.target.closest('[data-apv="ok"]')) {
        if (e.preventDefault) e.preventDefault();
        if (e.stopPropagation) e.stopPropagation();
        toast(_m("modal.mouse_only_action", "防误触：请用鼠标或触控点击确认"), "warn");
      }
    };
    m.onclick = function (e) {
      var b = e.target && e.target.closest ? e.target.closest("[data-apv]") : null;
      if (e.target === m || (b && (b.getAttribute("data-apv") === "no" || b.getAttribute("data-apv") === "close"))) {
        close({ dismissPreview: !m._commitStarted });
        return;
      }
      if (!b || b.getAttribute("data-apv") !== "ok" || b.disabled || m._busy || m._commitStarted) return;
      if (e && typeof e.detail === "number" && e.detail === 0) {
        if (e.preventDefault) e.preventDefault();
        toast(_m("modal.mouse_only_action", "防误触：请用鼠标或触控点击确认"), "warn");
        return;
      }
      if (!pid) {
        toast("缺少预览凭证，请重新发起预览", "error");
        return;
      }
      m._busy = true;
      m._commitStarted = true;
      b.disabled = true;
      b.textContent = "提交中...";
      reqJson("/api/order-ticket/action-preview/" + encodeURIComponent(pid) + "/commit", {
        method: "POST",
        json: { confirmed: true },
      }).then(function (out) {
        if (myEpoch !== modalEpoch) return;
        m._busy = false;
        if (!out || out._status === 0) {
          b.disabled = true;
          b.textContent = "结果待核对";
          var unkMsg = _m("modal.timeout_unknown", "请求超时，结果未知，请刷新订单页核对勿重发");
          var ackEl = document.getElementById("otApvAck");
          if (ackEl) {
            ackEl.style.display = "block";
            ackEl.textContent = unkMsg;
          }
          toast(unkMsg, "error");
          afterDone(options, out || { ok: false, status: "unknown" });
          return;
        }
        if (out.ok) {
          close({ dismissPreview: false });
          toast(out.message || "已提交指令", "info");
          afterDone(options, out);
          return;
        }
        var errMsg = out.message || "提交被拒绝";
        var ackFail = document.getElementById("otApvAck");
        if (ackFail) {
          ackFail.style.display = "block";
          ackFail.textContent = errMsg;
        }
        b.disabled = true;
        b.textContent = "已拦截";
        toast(errMsg, "error");
        afterDone(options, out);
      }).catch(function () {
        if (myEpoch !== modalEpoch) return;
        m._busy = false;
        b.disabled = true;
        b.textContent = "结果待核对";
        toast(_m("modal.timeout_unknown", "请求超时，结果未知，请刷新订单页核对勿重发"), "error");
      });
    };
    return true;
  }

  root.OrderModal = {
    openPreview: openPreview,
    openActionPreview: openActionPreview,
    openCancel: openCancel,
    openAmend: openAmend,
    openGlobalCancel: openGlobalCancel,
    openRuleDraftConfirm: openRuleDraftConfirm,
    isOpen: function () { return isModalOpen(typeof document !== "undefined" ? document.getElementById(MASK_ID) : null); },
    close: close,
  };
})(typeof window !== "undefined" ? window : globalThis);
