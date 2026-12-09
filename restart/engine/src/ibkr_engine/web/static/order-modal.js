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
    var accModeZh = accMode === "live" ? "实盘" : "模拟盘";
    var paperGuardErr = String(options.paperAccountError || "");
    var aiBadge = aiMode ? '<div class="ot-ai-badge">' + esc(_m("modal.ai_badge", "由 AI 发起 — 请核对后确认")) + "</div>" : "";
    var roBanner = isReadonlyMode ? '<div class="ot-ro-banner">' + esc(_m("modal.readonly_banner", "只读守护状态：禁止真实下单")) + "</div>" : "";
    var guardBanner = paperGuardErr ? '<div class="otack otack-err" style="display:block">' + esc(paperGuardErr) + "</div>" : "";
    var envBadge = '<span class="otenv ' + (accMode === "live" ? "live" : "paper") + '">' + accModeZh + "</span>";
    var submitBlocked = isReadonlyMode || !!paperGuardErr;
    var uttBanner = uttText ? '<div class="ot-ai-utterance">指令原话：' + esc(uttText) + "</div>" : "";
    var trialOnly = !!options.previewMode;
    var title = trialOnly ? "保证金与佣金试算（不发单）" : (sheet.intent === "oca_tp_sl" ? "持仓止盈止损确认" : (isBuy ? "买入订单确认" : "卖出订单确认"));
    var editBtnHtml = !trialOnly && pid && Object.keys(frozenBody).length
      ? '<button type="button" class="dlg-link" data-m="edit">' + (aiMode ? "微调" : "修改") + "</button>"
      : "";
    var v7Hero = (root.IbkrTicketV7 && root.IbkrTicketV7.buildModalHeroHtml)
      ? root.IbkrTicketV7.buildModalHeroHtml(sheet, isBuy, trialOnly, envBadge, editBtnHtml)
      : null;
    var dlgDirCls = v7Hero && v7Hero.dirCls ? (" " + v7Hero.dirCls) : "";
    var headerHtml = v7Hero ? v7Hero.headerHtml : ('<div class="otdh"><span>' + esc(title) + '</span><div class="dlg-hd-r">' + editBtnHtml + envBadge + "</div></div>");
    var heroHtml = v7Hero ? (v7Hero.heroHtml + v7Hero.autoCancelHtml) : "";
    var canSkipTif = !!(sheet.tif_zh || String(sheet.tif || "DAY").toUpperCase() !== "GTD");
    var skipKeys = v7Hero && !trialOnly ? { "标的": 1, "方向": 1, "开平": 1, "数量": 1, "类型": 1, "价格": 1, "有效期": canSkipTif ? 1 : 0, "预估金额": 1, "预估权利金": 1, "预估佣金": 1, "提示": 1 } : null;
    var filteredRows = skipKeys ? (sheet.rows || []).filter(function (pair) { return !skipKeys[String(pair[0] || "")]; }) : (sheet.rows || []);
    var rowsHtml = renderKvRows(filteredRows, isBuy);
    var sheetWarns = Array.isArray(sheet.warnings) ? sheet.warnings.filter(Boolean) : [];
    var sheetWarnHtml = !trialOnly && sheetWarns.length ? '<div class="otack" style="display:block">' + esc(sheetWarns.join("；")) + "</div>" : "";
    var okText = (v7Hero && v7Hero.okLabel) || "确认提交";
    var submitBtnHtml = trialOnly ? "" : '<button type="button" class="otok ' + (isBuy ? "tbuy" : "tsell") + '" data-m="ok"' + ((aiMode || submitBlocked) ? " disabled" : "") + ">" + (submitBlocked ? "只读/禁下单" : (aiMode ? "请核对 (1s)" : esc(okText))) + "</button>";
    var wiBoxHtml = trialOnly
      ? '<div class="ot-wi-box" id="otWhatIfRow"><div class="ot-wi-hd"><span>IBKR 保证金与佣金试算</span><span class="num" id="otWhatIfShort">' + (submitBlocked ? "已跳过" : "试算中...") + '</span></div><div id="otWhatIfVal" class="ot-wi-body"></div></div>'
      : '<div class="ot-wi-compact" id="otWhatIfRow"><div id="otWhatIfVal"><div class="ot-wi-compact-hd"><span>' + (submitBlocked ? "保证金试算已跳过" : "保证金试算中...") + "</span></div></div></div>";
    m.innerHTML =
      '<div class="otdlg ot-dlg-wide' + dlgDirCls + '" role="dialog" aria-modal="true">' +
        headerHtml +
        '<div class="otdb">' + aiBadge + roBanner + guardBanner + uttBanner + heroHtml + rowsHtml + sheetWarnHtml +
          wiBoxHtml +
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
    var pairs = [
      ["标的", options.symbol || "--"],
      ["方向 / 数量", _sideZh(options.side) + " " + String(options.qty || "--")],
      ["订单类型", _typeZh(options.orderType || "LMT")],
      ["价格", options.limitPrice != null && options.limitPrice !== "" ? String(options.limitPrice) : "--"],
      ["订单号", options.orderId ? String(options.orderId) : (options.shortId || "--")],
    ];
    if (options.children && options.children.length) {
      pairs.push(["关联子单", options.children.join("、") + "（主单及仍在活动子单将一并撤单）"]);
    }
    var warnHtml = isBlocked
      ? '<div class="otack" style="display:block">' + esc(options.blockReason || "当前状态不可撤单") + "</div>"
      : "";

    m.innerHTML =
      '<div class="otdlg" role="dialog" aria-modal="true">' +
        '<div class="otdh">确认撤销委托</div>' +
        '<div class="otdb">' + renderKvRows(pairs, false) + warnHtml + '<div id="omCancelErr" class="otack otack-err" style="display:none"></div></div>' +
        '<div class="otdf">' +
          '<button type="button" class="otcancel" data-mc="no">取消</button>' +
          '<button type="button" class="otok tsell" data-mc="ok"' + (isBlocked ? " disabled" : "") + ">确认撤单</button>" +
        "</div>" +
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
    var showStop = options.stopPrice != null && options.stopPrice !== ""
      || otype === "STP LMT" || otype === "LIT" || otype === "STP" || otype === "MIT";
    var isOpt = String(options.secType || "STK").toUpperCase() === "OPT";
    var isBlocked = options.canAmend === false;

    var pairs = [
      ["标的", String(options.symbol || "--") + (isOpt ? " " + [options.expiry, options.strike, options.right].filter(Boolean).join(" ") : "")],
      ["方向 / 数量", _sideZh(options.side) + " " + String(options.qty || "--")],
      ["订单类型", _typeZh(otype) + (options.legRole ? " · " + options.legRole : "")],
    ];
    if (isManual) pairs.push(["委托来源", "TWS / 外部手动单 (#" + String(options.permId) + ")"]);
    if (needLmt) pairs.push(["原限价", options.limitPrice != null && options.limitPrice !== "" ? String(options.limitPrice) : "--"]);
    if (options.orderId) pairs.push(["子/主单号", String(options.orderId)]);

    var initLmtVal = options.nextLimitPrice != null && options.nextLimitPrice !== "" ? options.nextLimitPrice : options.limitPrice;
    var initStopVal = options.nextStopPrice != null && options.nextStopPrice !== "" ? options.nextStopPrice : options.stopPrice;
    var inputsHtml =
      '<div class="ot-amend-box">' +
        (needLmt
          ? '<div class="ot-amend-row"><label for="omAmendLmt">新限价</label>' +
              '<input id="omAmendLmt" class="num" type="number" step="0.01" min="0.01" value="' + esc(initLmtVal != null ? initLmtVal : "") + '"></div>'
          : "") +
        (showStop
          ? '<div class="ot-amend-row"><label for="omAmendStop">新触发价</label>' +
              '<input id="omAmendStop" class="num" type="number" step="0.01" min="0.01" value="' + esc(initStopVal != null ? initStopVal : "") + '"></div>'
          : "") +
        '<div id="omAmendOptQ" class="ot-opt-q" hidden></div>' +
      "</div>";
    var warnHtml = isBlocked
      ? '<div class="otack" style="display:block">' + esc(options.blockReason || "当前订单不可改价") + "</div>"
      : "";

    m.innerHTML =
      '<div class="otdlg" role="dialog" aria-modal="true">' +
        '<div class="otdh">确认修改委托价格</div>' +
        '<div class="otdb">' + renderKvRows(pairs, String(options.side || "").toUpperCase() === "BUY") + inputsHtml + warnHtml + '<div id="omAmendErr" class="otack otack-err" style="display:none"></div></div>' +
        '<div class="otdf">' +
          '<button type="button" class="otcancel" data-ma="no">取消</button>' +
          '<button type="button" class="otok tbuy" data-ma="ok"' + (isBlocked ? " disabled" : "") + ">确认改价</button>" +
        "</div>" +
      "</div>";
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

    if (isOpt && options.symbol && options.expiry && options.strike && options.right) {
      var qUrl = "/api/order-ticket/context?symbol=" + encodeURIComponent(options.symbol) +
        "&sec_type=OPT&expiry=" + encodeURIComponent(options.expiry) +
        "&strike=" + encodeURIComponent(String(options.strike)) +
        "&right=" + encodeURIComponent(options.right) +
        (options.conId ? "&con_id=" + encodeURIComponent(String(options.conId)) : "");
      reqJson(qUrl).then(function (ctx) {
        if (myEpoch !== modalEpoch || !m.classList.contains("on")) return;
        var oq = ctx && ctx.opt_quote;
        var box = document.getElementById("omAmendOptQ");
        if (!oq || !box) return;
        var btns = [];
        if (oq.bid > 0) btns.push('<button type="button" class="otqbtn" data-fill-lmt="' + Number(oq.bid).toFixed(2) + '">买一 ' + Number(oq.bid).toFixed(2) + "</button>");
        if (oq.mid > 0) btns.push('<button type="button" class="otqbtn" data-fill-lmt="' + Number(oq.mid).toFixed(2) + '">Mid ' + Number(oq.mid).toFixed(2) + "</button>");
        if (oq.ask > 0) btns.push('<button type="button" class="otqbtn" data-fill-lmt="' + Number(oq.ask).toFixed(2) + '">卖一 ' + Number(oq.ask).toFixed(2) + "</button>");
        if (btns.length) {
          box.innerHTML = "<span>实时期权价：</span>" + btns.join("");
          box.hidden = false;
        }
      }).catch(function () {});
    }

    m.onclick = function (e) {
      var fillBtn = e.target && e.target.closest ? e.target.closest("[data-fill-lmt]") : null;
      if (fillBtn) {
        var inp = document.getElementById("omAmendLmt");
        if (inp) inp.value = fillBtn.getAttribute("data-fill-lmt") || "";
        return;
      }
      var b = e.target && e.target.closest ? e.target.closest("[data-ma]") : null;
      if (e.target === m || (b && b.getAttribute("data-ma") === "no")) {
        close();
        return;
      }
      if (!b || b.getAttribute("data-ma") !== "ok" || b.disabled || m._busy) return;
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
          ? { limit_price: newLmt, stop_price: newStop }
          : { action: "amend", order_id: options.orderId || "", limit_price: newLmt, stop_price: newStop },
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
          },
        });
      }).then(function (out) {
        if (!out || myEpoch !== modalEpoch) return;
        m._busy = false;
        if (!out.ok) {
          var errBox = document.getElementById("omAmendErr");
          if (errBox) { errBox.style.display = "block"; errBox.textContent = out.message || "改价未成功"; }
          b.disabled = false;
          b.textContent = "重试改价";
          toast(out.message || "改价未成功", "error");
          afterDone(options, out);
          return;
        }
        close();
        toast(out.message || "已提交改价", "info");
        afterDone(options, out);
      }).catch(function (err) {
        if (myEpoch !== modalEpoch) return;
        m._busy = false;
        b.disabled = false;
        toast((err && err.message) || "改价请求失败", "error");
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
      '<div class="otdlg" role="dialog" aria-modal="true">' +
        '<div class="otdh">危险操作：一键全撤</div>' +
        '<div class="otdb">' +
          '<div class="otack" style="display:block">确认向 IB Gateway 发送 reqGlobalCancel()，撤销账户内全部活动挂单（含 TWS / App 手工单）？</div>' +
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
    var pairs = [
      ["标的", options.symbol || "--"],
      ["方向 / 数量", _sideZh(options.side) + " " + String(options.qty || "--")],
      ["类型 / 价格", _typeZh(options.orderType || "LMT") + " " + String(options.limitPrice || "--")],
      ["有效期", options.tif || "DAY"],
    ];
    if (options.notional != null && options.notional !== "") pairs.push(["预计金额", String(options.notional)]);
    if (options.margin) pairs.push(["保证金影响", String(options.margin)]);
    var needOver = !!options.overLimit;
    var overHtml = needOver
      ? '<div class="otack" style="display:block">' + esc((options.limitReasons || []).join("；") || "超过账户硬限制") + " · 没有不再询问</div>"
      : "";
    var warnHtml = (options.warnings && options.warnings.length)
      ? '<div class="otack" style="display:block">' + esc(options.warnings.join("；")) + "</div>"
      : "";

    m.innerHTML =
      '<div class="otdlg" role="dialog" aria-modal="true">' +
        '<div class="otdh">' + esc(needOver ? "超过硬限制，需二次确认" : "确认策略待办下单") + "</div>" +
        '<div class="otdb">' + renderKvRows(pairs, isBuy) + overHtml + warnHtml + '<div id="otRuleAck" class="otack" style="display:none"></div></div>' +
        '<div class="otdf">' +
          '<button type="button" class="otcancel" data-mr="no">取消</button>' +
          '<button type="button" class="otok ' + (isBuy ? "tbuy" : "tsell") + '" data-mr="ok">' + (needOver ? "确认已知超限风险" : "确认提交") + "</button>" +
        "</div>" +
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
      return '<span class="ot-apv-cross">已穿盘口（报出可能立即成交）</span>';
    }
    if (sheet.crosses_spread === false && sheet.spread_check_status === "checked_ok") {
      return "未穿盘口（实时L1已检）";
    }
    return "无法判断（当前无实时L1盘口）";
  }

  function _renderActionDiffHtml(sheet) {
    if (sheet.op === "amend") {
      var b = sheet.before || {};
      var a = sheet.after || {};
      var rows = '<tr><td>限价</td><td class="num">' + esc(_fmtOptPx(b.limit_price)) + '</td><td class="num"><b>' + esc(_fmtOptPx(a.limit_price)) + "</b></td></tr>";
      if (b.stop_price != null || a.stop_price != null) {
        rows += '<tr><td>止损触发价</td><td class="num">' + esc(_fmtOptPx(b.stop_price)) + '</td><td class="num"><b>' + esc(_fmtOptPx(a.stop_price)) + "</b></td></tr>";
      }
      var spreadText = _spreadStatusText(sheet);
      if (spreadText) {
        rows += '<tr><td>穿盘口检查</td><td colspan="2">' + spreadText + "</td></tr>";
      }
      return '<table class="ot-wi-tbl"><thead><tr><th>条款</th><th>原挂单</th><th>修改后</th></tr></thead><tbody>' + rows + "</tbody></table>";
    }
    var legs = Array.isArray(sheet.legs) ? sheet.legs : [];
    if (!legs.length) return "";
    var legRows = legs.map(function (item) {
      var pxStr = item.limit_price != null ? _fmtOptPx(item.limit_price) : "--";
      if (item.stop_price != null) pxStr += " / 触发 " + _fmtOptPx(item.stop_price);
      return '<tr><td class="num">#' + esc(item.ib_order_id) + "</td><td>" + esc(item.leg_role_zh || item.leg_role || "--") +
        "</td><td>" + esc(_typeZh(item.order_type)) + '</td><td class="num">' + esc(pxStr) + "</td><td>" + esc(item.status || "--") + "</td></tr>";
    }).join("");
    return '<table class="ot-wi-tbl"><thead><tr><th>单号</th><th>腿角色</th><th>类型</th><th>价格</th><th>状态</th></tr></thead><tbody>' + legRows + "</tbody></table>";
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
    var kv = [
      ["操作", String(sheet.op_zh || (isCancel ? "撤单" : "改价")) + (sheet.leg_role_zh ? " · " + String(sheet.leg_role_zh) : "")],
      ["目标单号", "#" + String(sheet.target_order_id || "--")],
      ["标的", String(sheet.contract_label || sheet.symbol || "--")],
      ["方向 / 数量", _sideZh(sheet.side) + " " + String(sheet.qty || "--")],
      ["单型 / 有效期", _typeZh(sheet.order_type) + " · " + String(sheet.tif || "DAY")],
    ];
    if (isCancel && Array.isArray(sheet.affected_order_ids) && sheet.affected_order_ids.length > 1) {
      kv.push(["整组单号", sheet.affected_order_ids.map(function (id) { return "#" + String(id); }).join("、")]);
    }
    var aiBadge = aiMode ? '<div class="ot-ai-badge">' + esc(_m("modal.ai_action_badge", "由 AI 发起 — 挂单改撤核对")) + "</div>" : "";
    var roBanner = (options.readonly || sheet.readonly)
      ? '<div class="ot-ro-banner">' + esc(_m("modal.readonly_action_banner", "只读守护状态：仅模拟预检，不真实改撤")) + "</div>"
      : "";
    var diffHtml = _renderActionDiffHtml(sheet);
    var noteStr = String(sheet.ai_note || "").trim().slice(0, 160);
    var noteHtml = noteStr
      ? '<div class="ot-apv-note"><b>AI 说明（只读）：</b><span>' + esc(noteStr) + "</span></div>"
      : "";
    var warns = Array.isArray(sheet.warnings) ? sheet.warnings.filter(Boolean) : [];
    var warnHtml = '<div id="otApvAck" class="otack"' + (warns.length ? ' style="display:block"' : ' style="display:none"') + ">" +
      esc(warns.join("；")) + "</div>";
    var btnText = String(sheet.button_label || (isCancel ? "确认撤单" : "确认改价"));
    var okCls = isCancel ? "tsell" : (isBuy ? "tbuy" : "tsell");

    m.innerHTML =
      '<div class="otdlg ot-dlg-wide" role="dialog" aria-modal="true">' +
        '<div class="otdh">' + esc(sheet.title || "既有挂单改撤核对") + "</div>" +
        '<div class="otdb">' +
          aiBadge +
          roBanner +
          renderKvRows(kv, isBuy) +
          diffHtml +
          noteHtml +
          warnHtml +
        "</div>" +
        '<div class="otdf">' +
          '<button type="button" class="otcancel" data-apv="no">取消</button>' +
          '<button type="button" class="otok ' + okCls + '" data-apv="ok" disabled>请核对 (1s)</button>' +
        "</div>" +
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
      if (e.target === m || (b && b.getAttribute("data-apv") === "no")) {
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
    close: close,
  };
})(typeof window !== "undefined" ? window : globalThis);
