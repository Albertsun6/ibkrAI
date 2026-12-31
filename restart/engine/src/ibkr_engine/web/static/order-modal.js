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
  function _notifyModalState() { if (root.DeskAI && typeof root.DeskAI.onOrderModalStateChange === "function") root.DeskAI.onOrderModalStateChange(); }
  function _canReplaceOpen(m, opts) { var ds = m && m.dataset; var cur = ds && (ds.aiPreviewId || ds.aiActionPreviewId || ""); var sup = String((opts && opts.supersedesPreviewId) || ""); return !!(opts && opts.replaceOpen && m && !m._busy && !m._commitStarted && cur && (!sup || cur === sup)); }
  function _guardOrReplaceOpen(m, opts, doDismiss) {
    if (!opts || !opts.aiInitiated || !isModalOpen(m)) return true;
    if (_canReplaceOpen(m, opts)) { if (doDismiss) dismissPendingPreview(m); return true; }
    toast(_m("modal.busy_open", "请先处理当前待核对弹窗"), "warn");
    return false;
  }

  function dismissPendingPreview(m) {
    if (!m || !m.dataset) return;
    var pid = m.dataset.previewId || "", apid = m.dataset.actionPreviewId || "", commitStarted = !!m._commitStarted;
    delete m.dataset.previewId; delete m.dataset.aiPreviewId; delete m.dataset.actionPreviewId; delete m.dataset.aiActionPreviewId;
    if (pid) reqJson("/api/order-ticket/preview-record/" + encodeURIComponent(pid) + "/dismiss", { method: "POST", json: {} }).catch(function () {});
    if (apid && !commitStarted) reqJson("/api/order-ticket/action-preview/" + encodeURIComponent(apid) + "/dismiss", { method: "POST", json: {} }).catch(function () {});
  }

  function close(opts) {
    modalEpoch += 1; clearTimers();
    if (root.DeskCore && root.DeskCore.popEsc) root.DeskCore.popEsc(ESC_ID);
    var m = typeof document !== "undefined" ? document.getElementById(MASK_ID) : null;
    if (!m) return;
    var dismissed = !!(opts && opts.dismissPreview);
    if (dismissed) dismissPendingPreview(m);
    else if (m.dataset) { delete m.dataset.previewId; delete m.dataset.aiPreviewId; delete m.dataset.actionPreviewId; delete m.dataset.aiActionPreviewId; }
    m.classList.remove("on"); m.onclick = null; m._busy = false; m._commitStarted = false;
    if (dismissed && root.OrderHub && typeof root.OrderHub.onModalDismissed === "function") root.OrderHub.onModalDismissed();
    _notifyModalState();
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
    var v7Html = (root.IbkrTicketV7 && root.IbkrTicketV7.buildModalWhatIfHtml)
      ? root.IbkrTicketV7.buildModalWhatIfHtml(w, true)
      : null;
    if (v7Html != null) return v7Html;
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
    if (!_guardOrReplaceOpen(existingMask, options, false)) return false;
    if (!options.sheet && options.previewId) {
      var loadEpoch = modalEpoch;
      reqJson("/api/order-ticket/preview-record/" + encodeURIComponent(options.previewId)).then(function (rec) {
        var curMask = typeof document !== "undefined" ? document.getElementById(MASK_ID) : null;
        if (loadEpoch !== modalEpoch || (options.aiInitiated && isModalOpen(curMask) && !_canReplaceOpen(curMask, options))) return;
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
          replaceOpen: !!options.replaceOpen, supersedesPreviewId: options.supersedesPreviewId || "",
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
    if (!_guardOrReplaceOpen(m, options, true)) return false;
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
    _notifyModalState();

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
        var v7Wi = (!trialOnly && root.IbkrTicketV7 && root.IbkrTicketV7.buildModalWhatIfHtml)
          ? root.IbkrTicketV7.buildModalWhatIfHtml(w, false)
          : null;
        if (v7Wi != null) {
          if (valEl) valEl.innerHTML = v7Wi;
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
          b.textContent = out.reconcile_required ? "正在核对" : "提交被拒";
          var editBtn = m.querySelector("[data-m='edit']");
          if (out.reconcile_required) followUp(out.draft_id, warnBox, b, editBtn, myEpoch);
          else if (editBtn) {
            editBtn.setAttribute("data-m", "editfail");
            editBtn.textContent = "回票据修改";
          }
          var closeBtn = m.querySelector(".otcancel[data-m='no']");
          if (closeBtn) closeBtn.textContent = "关闭";
          toast((out && (out.toast || out.message)) || "提交未成功", "error");
          afterDone(options, Object.assign({}, out || {}, { frozenBody: frozenBody }));
          return;
        }
        close({ dismissPreview: false });
        if (out && (out.ok || out.placed) && root.OrderHub && root.OrderHub.notifyOrderMutation) {
          root.OrderHub.notifyOrderMutation({
            op: "submit", symbol: (frozenBody && frozenBody.symbol) || (sheet && sheet.symbol) || "",
            draftId: out.draft_id || "", orderId: out.order_id || "",
            snapshotSeq: out.snapshot_seq, snapshotEpoch: out.snapshot_epoch,
          });
        }
        var msg = (out && (out.toast || out.message)) || "";
        if (msg) toast(msg, out && out.ok && !out.child_reject ? "info" : "error");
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

  /* 发没发出去说不清：不给改了重下，等引擎核对完再把结果写上 */
  function followUp(draftId, box, btn, editBtn, epoch) {
    if (editBtn) editBtn.style.display = "none";
    var bus = root.__PANEL_LIVE;
    if (!bus || !bus.subscribeSnapshot) return;
    var off = null, over = false;
    var stop = function () { over = true; if (off) off(); };
    off = bus.subscribeSnapshot(function (snap) {
      if (over) return;
      if (epoch !== modalEpoch) { stop(); return; }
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

  function _modalEnv() {
    return {
      ensureMask: ensureMask,
      clearTimers: clearTimers,
      close: close,
      pushEsc: pushEsc,
      afterDone: afterDone,
      reqJson: reqJson,
      toast: toast,
      sideZh: _sideZh,
      typeZh: _typeZh,
      closeBtn: _closeBtn,
      ticketCardHtml: _ticketCardHtml,
      renderKvRows: renderKvRows,
      nextEpoch: function () { return ++modalEpoch; },
      getEpoch: function () { return modalEpoch; },
    };
  }

  function _delegateView(fnName, opts) {
    if (root.OrderModalViews && typeof root.OrderModalViews[fnName] === "function") {
      return root.OrderModalViews[fnName](opts, _modalEnv());
    }
    toast("弹窗视图模块未加载，请刷新页面后重试（本次操作未执行）", "error");
    return false;
  }

  function openCancel(opts) { return _delegateView("openCancel", opts); }
  function openAmend(opts) { return _delegateView("openAmend", opts); }
  function openGlobalCancel(opts) { return _delegateView("openGlobalCancel", opts); }
  function openRuleDraftConfirm(opts) { return _delegateView("openRuleDraftConfirm", opts); }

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
    if (!_guardOrReplaceOpen(existingMask, options, false)) return false;
    if (!options.sheet && options.previewId) {
      var loadEpoch = modalEpoch;
      reqJson("/api/order-ticket/action-preview/" + encodeURIComponent(options.previewId)).then(function (rec) {
        var curMask = typeof document !== "undefined" ? document.getElementById(MASK_ID) : null;
        if (loadEpoch !== modalEpoch || (options.aiInitiated && isModalOpen(curMask) && !_canReplaceOpen(curMask, options))) return;
        if (!rec || !rec.ok || !rec.sheet) {
          toast((rec && rec.message) || _m("modal.action_expired", "改撤预览不存在或已过期"), "error");
          return;
        }
        if (rec.prompt_overrides && root.DeskGlossary && root.DeskGlossary.setPromptOverrides) root.DeskGlossary.setPromptOverrides(rec.prompt_overrides);
        openActionPreview({
          sheet: rec.sheet,
          previewId: rec.preview_id,
          aiInitiated: !!rec.ai_initiated,
          replaceOpen: !!options.replaceOpen, supersedesPreviewId: options.supersedesPreviewId || "",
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
    if (!_guardOrReplaceOpen(m, options, true)) return false;

    var myEpoch = ++modalEpoch;
    clearTimers();
    var pid = String(options.previewId || sheet.preview_id || "");
    var aiMode = !!(options.aiInitiated || sheet.ai_initiated);
    if (m.dataset) {
      delete m.dataset.previewId;
      delete m.dataset.aiPreviewId;
      if (pid) m.dataset.actionPreviewId = pid; else delete m.dataset.actionPreviewId;
      if (aiMode && pid) m.dataset.aiActionPreviewId = pid; else delete m.dataset.aiActionPreviewId;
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
    _notifyModalState();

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
          var apAfter = (sheet && sheet.after) || {};
          var apOp = isCancel ? (out.ack_state !== "pending_ack" && out.status !== "cancel_sent" ? "cancel" : "cancel_pending") : "amend";
          var apEv = {
            op: apOp, symbol: (sheet && sheet.symbol) || "", manual: false,
            draftId: out.draft_id || (sheet && sheet.draft_id) || "",
            orderId: out.ib_order_id || (sheet && sheet.target_order_id) || "",
            affectedOrderIds: out.affected_order_ids || (sheet && sheet.affected_order_ids) || [],
            limitPrice: apAfter.limit_price != null ? apAfter.limit_price : null,
            stopPrice: apAfter.stop_price != null ? apAfter.stop_price : null,
            qty: apAfter.qty != null ? apAfter.qty : null,
            snapshotSeq: out.snapshot_seq, snapshotEpoch: out.snapshot_epoch,
          };
          if (root.OrderHub && root.OrderHub.notifyOrderMutation) root.OrderHub.notifyOrderMutation(apEv);
          else if (root.DeskInspector) {
            if (apOp === "cancel" && root.DeskInspector.applyOptimisticCancel) root.DeskInspector.applyOptimisticCancel(apEv);
            else if (apOp === "cancel_pending" && root.DeskInspector.applyOptimisticCancelPending) root.DeskInspector.applyOptimisticCancelPending(apEv);
            else if (apOp === "amend" && root.DeskInspector.applyOptimisticAmend) root.DeskInspector.applyOptimisticAmend(apEv);
          }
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
    isBusy: function () { var m = typeof document !== "undefined" ? document.getElementById(MASK_ID) : null; return !!(m && (m._busy || m._commitStarted)); },
    activeState: function () { var m = typeof document !== "undefined" ? document.getElementById(MASK_ID) : null; var ds = (m && m.dataset) || {}; return { open: isModalOpen(m), busy: !!(m && (m._busy || m._commitStarted)), previewId: ds.previewId || "", aiPreviewId: ds.aiPreviewId || "", actionPreviewId: ds.actionPreviewId || "", aiActionPreviewId: ds.aiActionPreviewId || "" }; },
    close: close,
  };
})(typeof window !== "undefined" ? window : globalThis);
