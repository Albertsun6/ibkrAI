(function (global) {
  "use strict";

  var _bound = false;
  var _lastFetch = 0;
  var _lastData = null;
  var _activeTab = "tools";
  var _verBound = false;
  var _verLastFetch = 0;
  var _verLastData = null;
  var _verOpen = false;
  var _presetsBound = false;
  var _presetsData = null;

  function _notify(text, kind) {
    if (global.DeskCore && typeof global.DeskCore.toast === "function") {
      global.DeskCore.toast(text, kind);
      return;
    }
    setText("order-presets-status", text);
  }

  function _apiJson(url, opts) {
    if (global.DeskCore && typeof global.DeskCore.apiJson === "function") {
      return global.DeskCore.apiJson(url, opts);
    }
    var cfg = Object.assign({ credentials: "same-origin" }, opts || {});
    var headers = Object.assign({ Accept: "application/json" }, cfg.headers || {});
    if (cfg.method && cfg.method !== "GET" && global.DeskCore && global.DeskCore.csrfToken) {
      headers["X-CSRF-Token"] = global.DeskCore.csrfToken();
    }
    if (cfg.json !== undefined) {
      headers["Content-Type"] = "application/json";
      cfg.body = JSON.stringify(cfg.json);
      delete cfg.json;
    }
    cfg.headers = headers;
    return global.fetch(url, cfg).then(function (r) { return r.json(); });
  }

  function $(id) {
    return global.document ? global.document.getElementById(id) : null;
  }

  function setText(id, text) {
    var el = $(id);
    if (el) el.textContent = text == null ? "" : String(text);
  }

  function esc(s) {
    if (global.DeskCore && typeof global.DeskCore.esc === "function") {
      return global.DeskCore.esc(s);
    }
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function _fmtTime(isoText) {
    var s = String(isoText || "").trim();
    if (!s) return "—";
    var m = s.match(/T(\d{2}:\d{2}:\d{2})/);
    if (m) return m[1];
    return s.slice(0, 16);
  }

  function _laneLabel(lane) {
    if (lane === "tier0") return "Tier-0";
    if (lane === "local") return "本地";
    if (lane === "live") return "Live";
    if (lane === "codex") return "Codex";
    if (lane === "cloud") return "云端";
    return lane || "其他";
  }

  function _lanePillClass(lane) {
    if (lane === "tier0" || lane === "local") return "on";
    if (lane === "live") return "warn";
    return "";
  }

  function _syncTabButtons() {
    var box = $("ai-audit-box");
    if (!box) return;
    var btns = box.querySelectorAll("[data-audit-tab]");
    for (var i = 0; i < btns.length; i++) {
      var on = btns[i].getAttribute("data-audit-tab") === _activeTab;
      btns[i].classList.toggle("is-active", on);
      btns[i].setAttribute("aria-pressed", on ? "true" : "false");
    }
  }

  function _renderRows(summary, items) {
    var listEl = $("ai-audit-list");
    if (!listEl) return;
    if (_activeTab === "routes") {
      var routes = (summary.routing && summary.recent_routes) || summary.recent_routes || [];
      if (!routes.length) {
        listEl.innerHTML = '<div class="small" style="color:var(--muted)">暂无 Auto 路由记录</div>';
        return;
      }
      var rRows = routes.slice(0, 10).map(function (r) {
        var lane = r.lane || (r.target === "local" ? "local" : r.target === "tier0" ? "tier0" : "cloud");
        var targetZh = _laneLabel(lane);
        var cls = _lanePillClass(lane);
        var fb = r.fallback ? ' <span class="pill warn">本地回退</span>' : "";
        var pin = r.pinned_cloud ? ' <span class="pill">锁定云端</span>' : "";
        return (
          '<div class="small" style="padding:4px 0;border-top:1px solid var(--line)">' +
            '<span class="mono" style="color:var(--muted)">' + esc(_fmtTime(r.created_at)) + "</span> " +
            '<span class="pill ' + esc(cls) + '">' + esc(targetZh) + "</span>" +
            fb +
            " <strong>" + esc(r.reason_zh || r.reason || "常规路由") + "</strong>" +
            ' <span class="mono" style="color:var(--muted)">' + esc(r.provider || "") + "</span>" +
            pin +
          "</div>"
        );
      });
      listEl.innerHTML = rRows.join("");
      return;
    }

    var tools = summary.recent_tools || items || [];
    if (!tools.length) {
      listEl.innerHTML = '<div class="small" style="color:var(--muted)">暂无工具调用记录</div>';
      return;
    }
    var tRows = tools.slice(0, 12).map(function (t) {
      var lane = t.lane || "";
      var laneBadge = lane ? '<span class="pill ' + esc(_lanePillClass(lane)) + '">' + esc(_laneLabel(lane)) + "</span> " : "";
      var okBadge = t.ok ? '<span class="pill on">成功</span>' : '<span class="pill hot">失败</span>';
      var argsTxt = String(t.args_summary || "").trim();
      if (argsTxt.length > 72) argsTxt = argsTxt.slice(0, 72) + "…";
      return (
        '<div class="small" style="padding:4px 0;border-top:1px solid var(--line)">' +
          '<span class="mono" style="color:var(--muted)">' + esc(_fmtTime(t.created_at)) + "</span> " +
          laneBadge +
          okBadge +
          " <strong>" + esc(t.tool_name || "") + "</strong>" +
          (argsTxt && argsTxt !== "{}" ? ' <span class="mono" style="color:var(--muted)">' + esc(argsTxt) + "</span>" : "") +
        "</div>"
      );
    });
    listEl.innerHTML = tRows.join("");
  }

  function render(data) {
    if (!data || !data.ok) return;
    _lastData = data;
    var box = $("ai-audit-box");
    if (!box) return;
    var summary = data.summary || {};
    var tools = summary.tools || {};
    var routing = summary.routing || {};
    var turns = routing.turns_by_lane || {};

    var totalTools = tools.total_all != null ? tools.total_all : (tools.total || 0);
    var okCnt = tools.ok || 0;
    var failCnt = tools.fail || 0;
    var okRate = tools.ok_rate_pct != null ? tools.ok_rate_pct : 100;
    var autoTotal = routing.auto_total_all != null ? routing.auto_total_all : (routing.auto_total || 0);
    var localCnt = routing.local_count || 0;
    var cloudCnt = routing.cloud_count || 0;
    var tier0Cnt = routing.tier0_count || 0;
    var fbCnt = routing.fallback_count || 0;
    var turnTotal = turns.total || 0;

    var badge = $("ai-audit-badge");
    if (badge) {
      if (failCnt > 0) {
        badge.className = "pill warn";
        badge.textContent = "有失败 (" + failCnt + ")";
      } else if (totalTools > 0 || autoTotal > 0 || turnTotal > 0) {
        badge.className = "pill on";
        badge.textContent = "活跃";
      } else {
        badge.className = "pill";
        badge.textContent = "空闲";
      }
    }

    setText(
      "ai-audit-meta",
      "工具调用：" + totalTools + "（成功 " + okCnt + " / 失败 " + failCnt + " · " + okRate + "%）" +
      " · Auto 路由：" + autoTotal + "（本地 " + localCnt + " / 云端 " + cloudCnt + " / Tier-0 " + tier0Cnt +
      (fbCnt > 0 ? " / 回退 " + fbCnt : "") + "）" +
      " · 对话轮次：" + turnTotal
    );

    var lanesEl = $("ai-audit-lanes");
    if (lanesEl) {
      var pills = [];
      [["tier0", "Tier-0"], ["local", "本地"], ["cloud", "云端"], ["live", "Live"], ["codex", "Codex"]].forEach(function (pair) {
        var cnt = turns[pair[0]] || 0;
        if (cnt > 0) {
          pills.push('<span class="pill ' + esc(_lanePillClass(pair[0])) + '">' + esc(pair[1]) + " " + cnt + "</span>");
        }
      });
      var tops = tools.top_tools || [];
      tops.slice(0, 3).forEach(function (tp) {
        pills.push('<span class="pill">' + esc(tp.tool_name) + " ×" + esc(tp.count) + "</span>");
      });
      lanesEl.innerHTML = pills.join(" ");
    }

    _syncTabButtons();
    _renderRows(summary, data.items || []);
  }

  function _bindControls() {
    if (_bound) return;
    var box = $("ai-audit-box");
    if (!box) return;
    _bound = true;
    box.addEventListener("click", function (ev) {
      var target = ev.target;
      if (!target || !target.closest) return;
      var tabBtn = target.closest("[data-audit-tab]");
      if (tabBtn) {
        _activeTab = tabBtn.getAttribute("data-audit-tab") || "tools";
        _syncTabButtons();
        if (_lastData) _renderRows(_lastData.summary || {}, _lastData.items || []);
        return;
      }
      if (target.id === "ai-audit-refresh-btn" || target.closest("#ai-audit-refresh-btn")) {
        refresh(true);
      }
    });
  }

  function refresh(force) {
    _bindControls();
    var box = $("ai-audit-box");
    if (!box || typeof global.fetch !== "function") return;
    var now = Date.now();
    if (!force && _lastData && now - _lastFetch < 15000) return;
    _lastFetch = now;
    global.fetch("/api/ai/audit?limit=50", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) { if (data && data.ok) render(data); })
      .catch(function () {});
  }

  function renderVersion(data) {
    if (!data || !data.ok) return;
    _verLastData = data;
    var disp = data.display || (data.version ? "v" + data.version + (data.git_sha ? " · " + data.git_sha : "") : "");
    if (disp) {
      setText("version-tag-badge", disp);
      setText("status-version-pill", disp);
    }
    var metaParts = [];
    if (data.tag || data.version) metaParts.push("版本：" + (data.tag || ("v" + data.version)));
    if (data.git_sha) metaParts.push("提交：" + data.git_sha + (data.git_dirty ? "*" : ""));
    if (data.git_commit_date) metaParts.push("日期：" + data.git_commit_date);
    if (metaParts.length) setText("version-meta", metaParts.join(" · "));

    var listEl = $("version-changelog-list");
    if (!listEl) return;
    var logs = data.changelog || [];
    if (!logs.length) {
      listEl.innerHTML = '<div class="small" style="color:var(--muted)">暂无更新日志记录</div>';
      return;
    }
    var blocks = logs.map(function (entry) {
      var verTxt = entry.version === "Unreleased" ? "Unreleased" : "v" + String(entry.version || "");
      var dateHtml = entry.date ? ' <span class="mono" style="color:var(--muted)">' + esc(entry.date) + "</span>" : "";
      var secHtml = (entry.sections || []).map(function (sec) {
        var headHtml = sec.heading ? '<div class="small" style="font-weight:600;margin-top:4px">' + esc(sec.heading) + "</div>" : "";
        var itemsHtml = (sec.items || []).map(function (it) {
          return '<div class="small" style="padding:2px 0 2px 10px;color:var(--c-text-2)">· ' + esc(it) + "</div>";
        }).join("");
        return headHtml + itemsHtml;
      }).join("");
      return (
        '<div style="padding:6px 0;border-top:1px solid var(--line)">' +
          '<div class="small"><strong>' + esc(verTxt) + "</strong>" + dateHtml + "</div>" +
          secHtml +
        "</div>"
      );
    });
    listEl.innerHTML = blocks.join("");
  }

  function _bindVersionControls() {
    if (_verBound) return;
    var btn = $("version-toggle-btn");
    if (!btn) return;
    _verBound = true;
    btn.addEventListener("click", function () {
      _verOpen = !_verOpen;
      var listEl = $("version-changelog-list");
      if (listEl) listEl.hidden = !_verOpen;
      btn.setAttribute("aria-expanded", _verOpen ? "true" : "false");
      btn.textContent = _verOpen ? "收起更新日志" : "展开更新日志";
      if (_verOpen && !_verLastData) {
        refreshVersion(true);
      }
    });
  }

  function refreshVersion(force) {
    _bindVersionControls();
    var box = $("version-info-box");
    if (!box || typeof global.fetch !== "function") return;
    var now = Date.now();
    if (!force && _verLastData && now - _verLastFetch < 15000) return;
    _verLastFetch = now;
    global.fetch("/api/version?limit=8", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) { if (data && data.ok) renderVersion(data); })
      .catch(function () {});
  }

  function _renderPresetCard(sec, cur) {
    var isOpt = sec === "OPT";
    var types = isOpt ? ["LMT"] : ["LMT", "STP LMT", "TRAIL", "TRAIL LIMIT", "LOC", "STP"];
    var typeOpts = types.map(function (c) {
      return '<option value="' + c + '"' + (c === cur.order_type ? " selected" : "") + ">" + c + "</option>";
    }).join("");
    var tifOpts = ["DAY", "GTC", "GTD"].map(function (t) {
      return '<option value="' + t + '"' + (t === cur.tif ? " selected" : "") + ">" + t + "</option>";
    }).join("");
    var pmRow = isOpt
      ? '<label style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:6px"><span class="small">默认报价</span><select data-preset-sec="OPT" data-preset-f="price_mode" style="min-width:130px">' +
          [["mid", "Mid"], ["bid", "买一"], ["ask", "卖一"], ["natural", "对手"]].map(function (kv) {
            return '<option value="' + kv[0] + '"' + (cur.price_mode === kv[0] ? " selected" : "") + ">" + kv[1] + "</option>";
          }).join("") +
        "</select></label>"
      : "";
    var curSess = cur.trading_session || (cur.outside_rth === false ? "rth" : (cur.include_early === true && cur.tif === "DAY" ? "24_7" : "extended"));
    var rthRow = !isOpt
      ? '<label style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:6px"><span class="small">默认时段</span><select data-preset-sec="STK" data-preset-f="trading_session" style="min-width:130px">' +
          [["rth", "盘中"], ["extended", "盘外 23/5"], ["24_7", "24/7"]].map(function (kv) {
            return '<option value="' + kv[0] + '"' + (curSess === kv[0] ? " selected" : "") + ">" + kv[1] + "</option>";
          }).join("") +
        "</select></label>"
      : "";
    return (
      '<div class="preset-card" style="padding:10px 12px;border:1px solid var(--line);border-radius:8px;background:var(--bg-soft,transparent)">' +
        '<div style="font-weight:600;margin-bottom:8px">' + (isOpt ? "期权 (OPT)" : "正股 (STK)") + "</div>" +
        '<label style="display:flex;justify-content:space-between;align-items:center;gap:8px"><span class="small">默认数量</span><input class="num" type="number" min="1" max="100000" data-preset-sec="' + sec + '" data-preset-f="default_qty" value="' + esc(cur.default_qty) + '" style="width:130px"></label>' +
        '<label style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:6px"><span class="small">默认类型</span><select data-preset-sec="' + sec + '" data-preset-f="order_type" style="min-width:130px">' + typeOpts + "</select></label>" +
        '<label style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:6px"><span class="small">默认有效期</span><select data-preset-sec="' + sec + '" data-preset-f="tif" style="min-width:130px">' + tifOpts + "</select></label>" +
        pmRow +
        rthRow +
        '<label style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:6px"><span class="small">价格管理算法</span><input type="checkbox" data-preset-sec="' + sec + '" data-preset-f="use_price_mgmt_algo"' + (cur.use_price_mgmt_algo !== false ? " checked" : "") + "></label>" +
      "</div>"
    );
  }

  function renderPresets(presets) {
    _bindPresetControls();
    _bindPresetFormLinkage();
    _presetsData = presets || _presetsData;
    var form = $("order-presets-form");
    if (!form || !_presetsData) return;
    var stk = _presetsData.STK || { default_qty: 100, order_type: "LMT", tif: "GTC", outside_rth: true, include_early: false, trading_session: "extended", use_price_mgmt_algo: true };
    var opt = _presetsData.OPT || { default_qty: 1, order_type: "LMT", tif: "GTC", outside_rth: false, include_early: false, trading_session: "rth", price_mode: "mid", use_price_mgmt_algo: true };
    form.innerHTML = _renderPresetCard("STK", stk) + _renderPresetCard("OPT", opt);
  }

  function _bindPresetFormLinkage() {
    var form = $("order-presets-form");
    if (!form || form._presetLinkBound) return;
    form._presetLinkBound = true;
    form.addEventListener("change", function (ev) {
      var t = ev && ev.target;
      if (!t || t.getAttribute("data-preset-sec") !== "STK") return;
      var f = t.getAttribute("data-preset-f");
      var otypeEl = form.querySelector('[data-preset-sec="STK"][data-preset-f="order_type"]');
      var tifEl = form.querySelector('[data-preset-sec="STK"][data-preset-f="tif"]');
      var sessEl = form.querySelector('[data-preset-sec="STK"][data-preset-f="trading_session"]');
      if (!otypeEl || !tifEl || !sessEl) return;
      if (f === "trading_session" && sessEl.value === "24_7") {
        otypeEl.value = "LMT";
        tifEl.value = "DAY";
      } else if (f === "tif" && (tifEl.value === "GTC" || tifEl.value === "GTD") && sessEl.value === "24_7") {
        sessEl.value = "extended";
      } else if (f === "order_type") {
        if (otypeEl.value === "LOC") {
          tifEl.value = "DAY";
          sessEl.value = "rth";
        } else if (otypeEl.value === "STP LMT" && sessEl.value === "24_7") {
          sessEl.value = "extended";
        } else if (otypeEl.value !== "LMT" && otypeEl.value !== "STP LMT") {
          sessEl.value = "rth";
        }
      }
    });
  }

  function _readPresetsPayload() {
    var form = $("order-presets-form");
    var payload = { STK: {}, OPT: {} };
    if (!form) return payload;
    var fields = form.querySelectorAll("[data-preset-sec][data-preset-f]");
    for (var i = 0; i < fields.length; i++) {
      var el = fields[i];
      var sec = el.getAttribute("data-preset-sec");
      var f = el.getAttribute("data-preset-f");
      if (!payload[sec]) continue;
      payload[sec][f] = el.type === "checkbox" ? !!el.checked : (f === "default_qty" ? Math.max(1, Math.round(Number(el.value || 1))) : el.value);
    }
    return payload;
  }

  function _bindPresetControls() {
    if (_presetsBound) return;
    var saveBtn = $("preset-save-btn");
    var resetBtn = $("preset-reset-btn");
    if (!saveBtn && !resetBtn) return;
    _presetsBound = true;
    if (saveBtn) {
      saveBtn.addEventListener("click", function () {
        saveBtn.disabled = true;
        _apiJson("/api/order-ticket/presets", { method: "PUT", json: _readPresetsPayload() })
          .then(function (out) {
            if (out && out.ok && out.presets) {
              if (global.IbkrOrderTicket && global.IbkrOrderTicket.setPresetsCache) global.IbkrOrderTicket.setPresetsCache(out.presets);
              renderPresets(out.presets);
              _notify("已保存正股与期权交易默认预设", "ok");
            } else _notify((out && out.message) || "保存预设失败", "error");
          })
          .catch(function () { _notify("保存预设失败", "error"); })
          .finally(function () { saveBtn.disabled = false; });
      });
    }
    if (resetBtn) {
      resetBtn.addEventListener("click", function () {
        resetBtn.disabled = true;
        _apiJson("/api/order-ticket/presets/reset", { method: "POST", json: {} })
          .then(function (out) {
            if (out && out.ok && out.presets) {
              if (global.IbkrOrderTicket && global.IbkrOrderTicket.setPresetsCache) global.IbkrOrderTicket.setPresetsCache(out.presets);
              renderPresets(out.presets);
              _notify("已恢复默认预设", "ok");
            } else _notify((out && out.message) || "恢复默认失败", "error");
          })
          .catch(function () { _notify("恢复默认失败", "error"); })
          .finally(function () { resetBtn.disabled = false; });
      });
    }
  }

  function refreshPresets() {
    _bindPresetControls();
    if (!$("order-presets-box") || typeof global.fetch !== "function") return;
    _apiJson("/api/order-ticket/presets", { method: "GET" })
      .then(function (out) { if (out && out.ok && out.presets) renderPresets(out.presets); })
      .catch(function () {});
  }

  /* ---- 报告页的收盘日报弹框 ---- */
  var _dailyState = { list: null, loadingList: false, activeDay: "", docs: {}, loadingDay: "" };

  function _hashDayParam() {
    var h = (global.location && global.location.hash) || "";
    var m = h.match(/[?&]day=([^&]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }

  function _renderMdSafe(md) {
    var lines = String(md || "").replace(/\r\n/g, "\n").split("\n");
    var out = [];
    var inList = false;
    var inCode = false;
    for (var i = 0; i < lines.length; i++) {
      var line = lines[i];
      if (line.trim().indexOf("```") === 0) {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push(inCode ? "</code></pre>" : '<pre class="desk-md-pre"><code>');
        inCode = !inCode;
        continue;
      }
      if (inCode) { out.push(esc(line) + "\n"); continue; }
      var t = line.trim();
      if (!t) {
        if (inList) { out.push("</ul>"); inList = false; }
        continue;
      }
      if (/^#{1,3}\s+/.test(t)) {
        if (inList) { out.push("</ul>"); inList = false; }
        var lvl = t.match(/^(#{1,3})/)[1].length;
        var tag = lvl === 1 ? "h3" : (lvl === 2 ? "h4" : "h5");
        out.push("<" + tag + ' class="desk-md-h">' + esc(t.replace(/^#{1,3}\s+/, "")) + "</" + tag + ">");
        continue;
      }
      if (/^[-*]\s+/.test(t)) {
        if (!inList) { out.push('<ul class="desk-md-ul">'); inList = true; }
        out.push("<li>" + esc(t.replace(/^[-*]\s+/, "")) + "</li>");
        continue;
      }
      if (inList) { out.push("</ul>"); inList = false; }
      out.push('<p class="desk-md-p">' + esc(t) + "</p>");
    }
    if (inList) out.push("</ul>");
    if (inCode) out.push("</code></pre>");
    return out.join("");
  }

  function _fetchDailyDoc(day, onUpdate) {
    if (!day || _dailyState.docs[day] != null || _dailyState.loadingDay === day || typeof global.fetch !== "function") return;
    _dailyState.loadingDay = day;
    _apiJson("/api/reports/daily/" + encodeURIComponent(day), { method: "GET" })
      .then(function (res) {
        _dailyState.loadingDay = "";
        _dailyState.docs[day] = (res && res.ok && typeof res.markdown === "string") ? res.markdown : ("暂无 " + day + " 日报内容");
        if (typeof onUpdate === "function") onUpdate();
      })
      .catch(function () {
        _dailyState.loadingDay = "";
        _dailyState.docs[day] = "读取日报失败，请稍后重试";
        if (typeof onUpdate === "function") onUpdate();
      });
  }

  function _fetchDailyList(onUpdate) {
    if (_dailyState.loadingList || typeof global.fetch !== "function") return;
    _dailyState.loadingList = true;
    _apiJson("/api/reports", { method: "GET" })
      .then(function (res) {
        _dailyState.loadingList = false;
        _dailyState.list = (res && res.ok && Array.isArray(res.reports)) ? res.reports : [];
        if (!_dailyState.activeDay && _dailyState.list.length) {
          _dailyState.activeDay = String(_dailyState.list[0].day_et || "");
        }
        if (_dailyState.activeDay) _fetchDailyDoc(_dailyState.activeDay, onUpdate);
        if (typeof onUpdate === "function") onUpdate();
      })
      .catch(function () {
        _dailyState.loadingList = false;
        _dailyState.list = [];
        if (typeof onUpdate === "function") onUpdate();
      });
  }

  function selectDailyDay(day, onUpdate) {
    var d = String(day || "").trim();
    if (!d) return;
    _dailyState.activeDay = d;
    if (global.history && global.history.replaceState && global.location && String(global.location.hash || "").indexOf("#returns") === 0) {
      try { global.history.replaceState(null, "", "#returns?tab=daily&day=" + encodeURIComponent(d)); } catch (_e) {}
    }
    _fetchDailyDoc(d, onUpdate);
    if (typeof onUpdate === "function") onUpdate();
  }

  function renderDailyReportsTab(onUpdate) {
    var hashDay = _hashDayParam();
    if (hashDay && hashDay !== _dailyState.activeDay) _dailyState.activeDay = hashDay;
    if (_dailyState.list === null) {
      _fetchDailyList(onUpdate);
      return '<div class="lg-empty">正在加载每日日报...</div>';
    }
    if (!_dailyState.list.length) {
      return '<div class="lg-empty">还没有日报</div>';
    }
    if (!_dailyState.activeDay) _dailyState.activeDay = String(_dailyState.list[0].day_et || "");
    var active = _dailyState.activeDay;
    if (_dailyState.docs[active] == null) _fetchDailyDoc(active, onUpdate);
    var navHtml = _dailyState.list.map(function (r) {
      var d = String(r.day_et || "");
      return '<button type="button" class="desk-daily-item' + (d === active ? " on" : "") + '" data-daily-day="' + esc(d) + '">' +
        '<span class="num">' + (r.no ? '<span class="dui-muted">' + esc(r.no) + "</span> " : "") + esc(d) + "</span>" +
        (r.created_at ? '<span class="desk-daily-ts num">' + esc(_fmtTime(r.created_at)) + "</span>" : "") +
        "</button>";
    }).join("");
    var bodyHtml = _dailyState.docs[active] != null
      ? '<div class="desk-daily-head"><strong class="num">' + esc(active) + ' 收盘日报</strong><a class="desk-daily-raw" href="/reports/' + encodeURIComponent(active) + '" target="_blank" rel="noopener">独立页打开 ↗</a></div>' +
        '<div class="desk-daily-md">' + _renderMdSafe(_dailyState.docs[active]) + "</div>"
      : '<div class="lg-empty">正在加载 ' + esc(active) + " 日报...</div>";
    return '<div class="desk-daily-wrap"><div class="desk-daily-nav" role="tablist" aria-label="日报日期">' + navHtml + '</div><div class="desk-daily-body">' + bodyHtml + "</div></div>";
  }

  /* 报告页点「日报」，或网址带 day=，弹出日报；关掉后网址恢复原样 */
  var DAILY_ID = "daily-reader";
  function openDaily() {
    var U = global.DeskUI, core = global.DeskCore, el = $(DAILY_ID), back = global.location.hash.replace(/[?&]day=[^&]+/, "");
    function paint() { el.querySelector(".dui-modal-body").innerHTML = renderDailyReportsTab(paint); }
    function close() {
      el.remove();
      core.popEsc(DAILY_ID);
      if (global.location.hash.indexOf("#returns") === 0) global.history.replaceState(null, "", back);
    }
    if (el) return el._paint();
    el = global.document.createElement("div");
    el.id = DAILY_ID;
    el._paint = paint;
    el.innerHTML = U.modal({ title: "日报", wide: true, maskAttr: 'data-daily-mask="1"', closeAttr: 'data-daily-close="1" data-ai-exempt="pure-visual"' });
    el.addEventListener("click", function (ev) {
      if (ev.target.hasAttribute("data-daily-mask") || ev.target.closest("[data-daily-close]")) return close();
      var day = ev.target.closest("[data-daily-day]");
      if (day) selectDailyDay(day.getAttribute("data-daily-day"), paint);
    });
    global.document.body.appendChild(el);
    paint();
    core.pushEsc(DAILY_ID, close);
    el.querySelector(".dui-modal-x").focus();
  }
  function _openDailyFromHash() {
    if (global.DeskUI && global.DeskUI.modal && _hashDayParam() && global.location.hash.indexOf("#returns") === 0) openDaily();
  }

  function _bindReportLinkInterceptor() {
    if (!global.document || !global.document.addEventListener || global.document._deskDailyBound) return;
    global.document._deskDailyBound = true;
    global.document.addEventListener("click", function (ev) {
      if (!ev || ev.defaultPrevented || ev.button !== 0 || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return;
      if (ev.target && ev.target.closest && ev.target.closest("[data-daily-open]")) return openDaily();
      var a = ev.target && ev.target.closest ? ev.target.closest("a[href]") : null;
      if (!a) return;
      var href = String(a.getAttribute("href") || "");
      if (a.getAttribute("target") === "_blank") return;
      var m = href.match(/^\/reports\/([0-9]{4}-[0-9]{2}-[0-9]{2})\/?$/);
      if (m) {
        ev.preventDefault();
        if (global.location) global.location.hash = "returns?tab=daily&day=" + encodeURIComponent(m[1]);
        return;
      }
      if (href === "/reports") {
        ev.preventDefault();
        if (global.location) global.location.hash = "reports";
      }
    });
  }

  function setAuditTab(tab) {
    var next = tab === "routes" ? "routes" : "tools";
    _activeTab = next;
    _syncTabButtons();
    if (_lastData) _renderRows(_lastData.summary || {}, _lastData.items || []);
    else refresh(true);
    return { ok: true, audit_tab: _activeTab };
  }

  function setChangelogOpen(mode) {
    _bindVersionControls();
    var want = mode === "open" ? true : (mode === "close" ? false : !_verOpen);
    _verOpen = want;
    var listEl = $("version-changelog-list");
    if (listEl) listEl.hidden = !_verOpen;
    var btn = $("version-toggle-btn");
    if (btn) {
      btn.setAttribute("aria-expanded", _verOpen ? "true" : "false");
      btn.textContent = _verOpen ? "收起更新日志" : "展开更新日志";
    }
    if (_verOpen && !_verLastData) refreshVersion(true);
    return { ok: true, changelog_open: _verOpen };
  }

  function controlCard(p) {
    var o = p || {};
    if (o.audit_tab === "tools" || o.audit_tab === "routes") setAuditTab(o.audit_tab);
    if (o.changelog === "open" || o.changelog === "close" || o.changelog === "toggle") setChangelogOpen(o.changelog);
    if (o.refresh_only) {
      refresh(true);
      refreshVersion(true);
      refreshPresets();
      if (global.OwnerSettings && typeof global.OwnerSettings.load === "function") global.OwnerSettings.load();
      if (global.PromptsAdmin && typeof global.PromptsAdmin.reload === "function") global.PromptsAdmin.reload();
    }
    return { ok: true, audit_tab: _activeTab, changelog_open: _verOpen };
  }

  function onPage(pageId) {
    if (pageId === "status") {
      refresh(true);
      refreshVersion(false);
      refreshPresets();
      if (global.DeskAIUIRegistry && global.DeskAIUIRegistry.notifyReady) global.DeskAIUIRegistry.notifyReady("status");
    }
  }

  global.DeskSystemHub = {
    openDaily: openDaily,
    renderDailyReportsTab: renderDailyReportsTab,
    selectDailyDay: selectDailyDay,
    _resetDailyCache: function () { _dailyState = { list: null, loadingList: false, activeDay: "", docs: {}, loadingDay: "" }; }
  };

  global.StatusAudit = {
    refresh: refresh,
    render: render,
    refreshVersion: refreshVersion,
    renderVersion: renderVersion,
    refreshPresets: refreshPresets,
    renderPresets: renderPresets,
    setAuditTab: setAuditTab,
    setChangelogOpen: setChangelogOpen,
    controlCard: controlCard,
    onPage: onPage,
  };

  if (global.document && global.document.addEventListener) {
    var _bootSys = function () {
      _bindControls();
      _bindVersionControls();
      _bindPresetControls();
      _bindReportLinkInterceptor();
      if (global.addEventListener) global.addEventListener("hashchange", _openDailyFromHash);
      _openDailyFromHash();
      var page = $("page-status");
      if (page && (page.classList.contains("is-active") || page.classList.contains("active"))) {
        refresh(true);
        refreshVersion(true);
        refreshPresets();
      }
    };
    if (global.document.readyState === "loading") global.document.addEventListener("DOMContentLoaded", _bootSys);
    else _bootSys();
  }
})(typeof window !== "undefined" ? window : this);
