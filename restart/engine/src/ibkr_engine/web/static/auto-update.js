/* 合天自动升级与人工检测升级前端控制器（window.DeskUpdater）。
   覆盖：每次打开新会话自动检测/升级、#status 版本卡交互、底栏快捷检测/升级胶囊、Cmd+K 联动与 /healthz boot_id 探活刷新。 */
(function (root) {
  "use strict";

  var BOOT_KEY = "hetian_auto_boot_v1";
  var RECEIPT_KEY = "hetian_upd_receipt_v1";
  var _state = null;
  var _busy = false;
  var _pollTimer = null;
  var _bound = false;

  function $(id) {
    return typeof document !== "undefined" && document.getElementById ? document.getElementById(id) : null;
  }

  function esc(v) {
    if (root.DeskCore && root.DeskCore.esc) return root.DeskCore.esc(v);
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function toast(msg, kind) {
    if (!msg) return;
    if (root.DeskCore && root.DeskCore.toast) {
      root.DeskCore.toast(msg, kind || "info");
    }
  }

  function apiJson(url, opts) {
    if (root.DeskCore && root.DeskCore.apiJson) return root.DeskCore.apiJson(url, opts);
    var cfg = Object.assign({ credentials: "same-origin" }, opts || {});
    var hdrs = Object.assign({ Accept: "application/json" }, cfg.headers || {});
    var method = String(cfg.method || "GET").toUpperCase();
    if (method !== "GET" && method !== "HEAD" && !hdrs["X-CSRF-Token"]) {
      var meta = typeof document !== "undefined" && document.querySelector ? document.querySelector('meta[name="ibkr-csrf"]') : null;
      var tok = meta && meta.getAttribute ? String(meta.getAttribute("content") || "").trim() : "";
      if (tok) hdrs["X-CSRF-Token"] = tok;
    }
    if (cfg.json !== undefined) {
      hdrs["Content-Type"] = "application/json";
      cfg.body = JSON.stringify(cfg.json);
      delete cfg.json;
    }
    cfg.headers = hdrs;
    return root.fetch(url, cfg).then(function (r) {
      return r.json().then(function (b) {
        if (b && typeof b === "object") {
          if (b.ok === undefined) b.ok = r.ok;
          b._status = r.status;
          return b;
        }
        return { ok: r.ok, _status: r.status };
      }).catch(function () {
        return { ok: false, _status: r.status, error: "响应解析失败" };
      });
    }).catch(function () {
      return { ok: false, _status: 0, error: "网络请求失败" };
    });
  }

  function isClientTradingBusy() {
    var mask = $("otMask");
    if (!mask) return false;
    return !!(mask.classList && mask.classList.contains("on")) || !!mask._busy;
  }

  function _readSession(k) {
    try {
      return root.sessionStorage ? root.sessionStorage.getItem(k) : null;
    } catch (_e) {
      return null;
    }
  }

  function _writeSession(k, v) {
    try {
      if (root.sessionStorage) root.sessionStorage.setItem(k, String(v));
    } catch (_e) {}
  }

  function _fmtCheckedAt(iso) {
    if (!iso) return "";
    var s = String(iso);
    var m = s.match(/(\d{2}-\d{2})T(\d{2}:\d{2}:\d{2})/);
    return m ? (m[1] + " " + m[2] + " UTC") : s;
  }

  function _setBanner(active, titleText, stepIdx) {
    var banner = $("upd-boot-banner");
    if (!banner) return;
    banner.hidden = !active;
    var titleEl = $("upd-boot-title");
    if (titleEl && titleText) titleEl.textContent = titleText;
    if (banner.querySelectorAll) {
      var nodes = banner.querySelectorAll("[data-upd-step]");
      for (var i = 0; i < nodes.length; i++) {
        var idx = Number(nodes[i].getAttribute("data-upd-step"));
        nodes[i].classList.toggle("is-done", idx < stepIdx);
        nodes[i].classList.toggle("is-active", idx === stepIdx);
      }
    }
  }

  function _notifyReceiptOnce(receipt) {
    if (!receipt || !receipt.upgraded_at) return;
    var sig = String(receipt.upgraded_at) + ":" + String(receipt.to_sha || "");
    if (_readSession(RECEIPT_KEY) === sig) return;
    if (receipt.kind) { _notifyPackageReceipt(receipt, sig); return; }
    var ts = Date.parse(receipt.upgraded_at);
    if (!isNaN(ts) && (Date.now() - ts) > 180000) return;
    _writeSession(RECEIPT_KEY, sig);
    if (receipt.rolled_back) {
      toast("新版本启动异常，已自动回滚至 " + (receipt.to_sha || "旧版"), "error");
    } else if (receipt.to_version || receipt.to_sha) {
      toast("已升级至 v" + (receipt.to_version || "") + (receipt.to_sha ? " · " + receipt.to_sha : ""), "ok");
    }
  }

  /* 安装版：升级或恢复结束后，页面刷新回来说一声结果。 */
  function _notifyPackageReceipt(receipt, sig) {
    _writeSession(RECEIPT_KEY, sig);
    if (Date.now() - Date.parse(receipt.upgraded_at) > 180000) return;
    var what = receipt.kind === "restore" ? "恢复" : "升级";
    if (receipt.rolled_back) toast(what + "没有成功，已自动退回，数据没有变。原因：" + receipt.reason, "error");
    else toast(receipt.kind === "restore" ? "已恢复成备份时的样子" : "已升级到 v" + receipt.to_version, "ok");
  }

  function render(data) {
    if (!data || typeof data !== "object") return;
    _state = Object.assign({}, _state || {}, data);

    var pill = $("update-state-pill");
    var toggle = $("auto-open-toggle");
    var upBtn = $("version-upgrade-btn");
    var guardBox = $("upd-guard-notice");
    var guardTitle = $("upd-guard-title");
    var guardDesc = $("upd-guard-desc");
    var inBox = $("upd-incoming-box");
    var inVer = $("upd-incoming-ver");
    var inDeps = $("upd-incoming-deps");
    var inCommits = $("upd-incoming-commits");
    var chkMeta = $("upd-checked-meta");

    var st = String(_state.state || "up_to_date");
    var hasUpd = !!_state.update_available;
    var depsChanged = !!_state.deps_changed;
    var targetVer = String(_state.remote_version || "");
    var targetSha = String(_state.remote_sha || "");

    if (toggle && _state.settings && typeof _state.settings.auto_upgrade_on_open === "boolean") {
      toggle.checked = !!_state.settings.auto_upgrade_on_open;
      toggle.disabled = !!_state.settings.env_disabled;
    }

    if (chkMeta) {
      var chkTxt = _fmtCheckedAt(_state.checked_at);
      chkMeta.textContent = chkTxt ? ("上次检测：" + chkTxt) : "";
    }

    if (pill) {
      var pillText = "已是最新";
      var tone = "muted";
      if (_state.restarting) {
        pillText = "平滑重启中…";
        tone = "brand";
      } else if (_state.deferred && _state.code === "trading_busy") {
        pillText = "待升级（交易暂缓）";
        tone = "warn";
      } else if (hasUpd && depsChanged) {
        pillText = "发现新版（含依赖）";
        tone = "warn";
      } else if (hasUpd) {
        pillText = "发现新版" + (targetVer ? " v" + targetVer : "");
        tone = "brand";
      } else if (st === "quarantined") {
        pillText = "坏提交已封禁";
        tone = "err";
      } else if (st === "ineligible") {
        pillText = "受保护分支";
        tone = "muted";
      } else if (st === "no_source") {
        pillText = "没有设置更新地址";
      } else if (st === "fetch_failed") {
        pillText = "检测失败";
        tone = "err";
      }
      pill.textContent = pillText;
      pill.className = "pill upd-pill is-" + tone;
    }

    if (upBtn) {
      upBtn.hidden = !hasUpd || !!_state.restarting;
      upBtn.disabled = _busy || !!_state.restarting;
      upBtn.textContent = depsChanged
        ? ("立即升级 v" + (targetVer || "") + "（含依赖）")
        : ("立即升级" + (targetVer ? " v" + targetVer : ""));
    }

    if (guardBox) {
      var showGuard = false;
      var gTitle = "";
      var gDesc = "";
      var gTone = "warn";
      if (_state.deferred && _state.code === "trading_busy") {
        showGuard = true;
        gTitle = "交易安全护栏已暂缓自动重启";
        gDesc = _state.message || "存在活跃下单核对预览或在途委托，完成后可点击立即升级。";
      } else if ((hasUpd && depsChanged) || _state.code === "deps_changed") {
        showGuard = true;
        gTitle = "检测到第三方 PyPI 依赖变更";
        gDesc = "打开时不静默执行 pip 安装，请核对后点击「立即升级」。";
      } else if (_state.package) {
        if (st === "no_source") {
          showGuard = true;
          gTitle = "怎么升级";
          gDesc = _state.message;
        } else if (_state.last_receipt && _state.last_receipt.rolled_back && _state.last_receipt.kind === "upgrade") {
          showGuard = true;
          gTone = "err";
          gTitle = "上次升级到 v" + _state.last_receipt.tried_version + " 没有成功，已自动退回";
          gDesc = "数据没有变。原因：" + _state.last_receipt.reason;
        }
      } else if (st === "quarantined" || (_state.last_receipt && _state.last_receipt.rolled_back)) {
        showGuard = true;
        gTone = "err";
        gTitle = st === "quarantined" ? "远端提交预检失败已安全封禁" : "上次升级已自动回滚保活";
        gDesc = _state.message || (_state.last_receipt && _state.last_receipt.reason) || "引擎保持原版本稳定运行。";
      } else if (st === "ineligible" && _state.eligibility_reason) {
        showGuard = true;
        gTitle = "当前工作区未启用自动覆盖";
        gDesc = _state.eligibility_reason;
      }
      guardBox.hidden = !showGuard;
      guardBox.className = "upd-guard is-" + gTone;
      if (guardTitle) guardTitle.textContent = gTitle;
      if (guardDesc) guardDesc.textContent = gDesc;
    }

    if (inBox) {
      inBox.hidden = !hasUpd;
      if (hasUpd) {
        if (inVer) {
          inVer.textContent = "v" + targetVer + (targetSha ? " · " + targetSha : "") +
            (_state.commits_behind ? ("（落后 " + _state.commits_behind + " 个提交）") : "");
        }
        if (inDeps) {
          inDeps.hidden = !!_state.package;
          inDeps.textContent = depsChanged ? "新增 PyPI 依赖" : "免 pip";
          inDeps.className = "pill mono upd-deps-tag " + (depsChanged ? "is-warn" : "is-ok");
        }
        if (inCommits) {
          var list = Array.isArray(_state.commits) ? _state.commits : [];
          inCommits.innerHTML = _state.package ? (_state.notes || []).map(function (n) {
            return '<div class="upd-commit-row">· ' + esc(n) + "</div>";
          }).join("") : list.map(function (c) {
            return '<div class="upd-commit-row mono">· ' + esc(c.sha || "") + " · " + esc(c.date || "") + " · " + esc(c.subject || "") + "</div>";
          }).join("");
        }
      }
    }

    if (root.DeskPicksData && typeof root.DeskPicksData.renderStatus === "function") {
      root.DeskPicksData.renderStatus();
    }
  }

  function footerHtml() {
    var html = '<button type="button" class="ver-upd-check" data-upd-action="check" title="人工检测更新" aria-label="检查更新">↻</button>';
    if (_state && _state.restarting) {
      html += '<span class="ver-upd-pill is-busy">升级重启中…</span>';
    } else if (_state && _state.update_available) {
      var v = _state.remote_version ? (" v" + _state.remote_version) : "";
      html += '<button type="button" class="ver-upd-pill" data-upd-action="apply" title="点击立即升级">↑ 升级' + esc(v) + "</button>";
    }
    return html;
  }

  function waitForRestart(oldBootId, targetDisplay, targetSha) {
    if (_pollTimer) {
      root.clearInterval(_pollTimer);
      _pollTimer = null;
    }
    var step = 2;
    var done = false;
    _setBanner(true, "正在平滑升级至 " + (targetDisplay || "新版本"), step);
    var tries = 0;
    var maxTries = 60;
    _pollTimer = root.setInterval(function () {
      if (done) return;
      tries += 1;
      if (step < 3) {
        step = 3;
        _setBanner(true, "等待新进程就绪（/healthz boot_id 探活）…", step);
      }
      if (tries > maxTries) {
        done = true;
        root.clearInterval(_pollTimer);
        _pollTimer = null;
        _setBanner(false);
        _busy = false;
        toast("升级重启探活超时，请手动刷新页面确认版本", "error");
        return;
      }
      if (typeof root.fetch !== "function") return;
      root.fetch("/healthz?t=" + Date.now(), { credentials: "same-origin", cache: "no-store" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (hz) {
          if (done || !hz || !hz.ok || !hz.boot_id) return;
          if (oldBootId && hz.boot_id === oldBootId) return;
          done = true;
          root.clearInterval(_pollTimer);
          _pollTimer = null;
          _setBanner(true, "新进程已就绪，正在刷新页面…", 4);
          if (targetSha && hz.git_sha && String(hz.git_sha).indexOf(String(targetSha).slice(0, 7)) !== 0) {
            toast("新版本启动异常，已自动回滚保活", "error");
          }
          if (root.location && typeof root.location.reload === "function") {
            root.location.reload();
          }
        })
        .catch(function () {});
    }, 500);
  }

  /* 安装版：旧版本会先备份、再试运行新版本，约半分钟到两分钟。等它定下来（换好或退回）再刷新。 */
  function waitForPackage(oldBootId, title) {
    _busy = true;
    _setBanner(true, title + "，请不要关电脑…", 2);
    var started = Date.now();
    var timer = root.setInterval(function () {
      if (Date.now() - started > 330000) {
        root.clearInterval(timer);
        _setBanner(false);
        _busy = false;
        toast("等了很久还没好。请刷新页面看看；打不开就重启电脑。", "error");
        return;
      }
      apiJson("/api/system/update/status", { method: "GET" }).then(function (s) {
        if (!s || !s.ok || s.boot_id === oldBootId) return;
        _setBanner(true, title + "，正在试运行…", 3);
        if (s.pending_upgrade || s.draining) return;
        root.clearInterval(timer);
        root.location.reload();
      });
    }, 1000);
  }

  function refreshStatus() {
    return apiJson("/api/system/update/status", { method: "GET" }).then(function (data) {
      if (data && data.ok) {
        render(data);
        _notifyReceiptOnce(data.last_receipt);
      }
      return data;
    });
  }

  function manualCheck() {
    if (_busy) return Promise.resolve(null);
    _busy = true;
    var chkBtn = $("version-check-btn");
    if (chkBtn) chkBtn.disabled = true;
    toast(_state && _state.package ? "正在检查更新…" : "正在检测 origin/main 更新…", "info");
    return apiJson("/api/system/update/check", { method: "POST", json: {} }).then(function (res) {
      _busy = false;
      if (chkBtn) chkBtn.disabled = false;
      if (!res) return null;
      render(res);
      if (!res.ok) {
        toast(res.message || res.error || "检测更新失败", "error");
      } else if (res.update_available) {
        toast(res.message || ("发现新版本 v" + (res.remote_version || "")), "ok");
      } else {
        toast(res.message || "已是最新版本", "info");
      }
      return res;
    });
  }

  function manualApply() {
    if (_busy) return Promise.resolve(null);
    _busy = true;
    _setBanner(true, _state && _state.package ? "正在下载新版本并检查，可能要几分钟…" : "正在执行离体预检与安全排空…", 0);
    var expectedSha = (_state && _state.remote_sha_full) ? _state.remote_sha_full : "";
    return apiJson("/api/system/update/apply", {
      method: "POST",
      json: { expected_sha: expectedSha, client_busy: isClientTradingBusy() }
    }).then(function (res) {
      if (res && res.ok && res.restarting) {
        render(Object.assign({}, _state || {}, { restarting: true }));
        if (_state.package) {
          waitForPackage(res.old_boot_id, "正在升级到 " + res.target_display);
          return res;
        }
        waitForRestart(res.old_boot_id || (_state && _state.boot_id) || "", res.target_display || "", res.target_sha || "");
        return res;
      }
      _busy = false;
      _setBanner(false);
      if (res) {
        render(res);
        toast(res.message || res.error || "暂未执行升级", res.ok ? "info" : "error");
      }
      return res;
    });
  }

  function bootAutoCheck() {
    if (_busy || (_state && _state.restarting)) return Promise.resolve(null);
    if (_readSession(BOOT_KEY) === "1") {
      return refreshStatus();
    }
    _writeSession(BOOT_KEY, "1");
    return apiJson("/api/system/update/auto-boot", {
      method: "POST",
      json: { client_busy: isClientTradingBusy() }
    }).then(function (res) {
      if (!res || (_state && _state.restarting)) return null;
      render(res);
      _notifyReceiptOnce(res.last_receipt);
      if (res.ok && res.restarting) {
        _busy = true;
        waitForRestart(res.old_boot_id || "", res.target_display || "", res.target_sha || "");
      }
      return res;
    });
  }

  function _bindControls() {
    if (_bound || typeof document === "undefined") return;
    _bound = true;
    var chkBtn = $("version-check-btn");
    if (chkBtn) chkBtn.addEventListener("click", function () { manualCheck(); });
    var upBtn = $("version-upgrade-btn");
    if (upBtn) upBtn.addEventListener("click", function () { manualApply(); });
    var toggle = $("auto-open-toggle");
    if (toggle) {
      toggle.addEventListener("change", function () {
        var on = !!toggle.checked;
        apiJson("/api/system/update/settings", {
          method: "PUT",
          json: { auto_upgrade_on_open: on }
        }).then(function (out) {
          if (out && out.ok && out.settings) {
            render({ settings: out.settings });
            toast(on ? "已开启每次打开自动升级" : "已关闭每次打开自动升级", "ok");
          } else {
            toggle.checked = !on;
            toast((out && (out.error || out.message)) || "保存升级设置失败", "error");
          }
        });
      });
    }
    if (document.addEventListener) {
      document.addEventListener("click", function (ev) {
        var target = ev && ev.target && ev.target.closest ? ev.target.closest("[data-upd-action]") : null;
        if (!target) return;
        ev.preventDefault();
        var act = target.getAttribute("data-upd-action");
        if (act === "check") manualCheck();
        else if (act === "apply") manualApply();
      });
    }
  }

  root.DeskUpdater = {
    render: render,
    footerHtml: footerHtml,
    refreshStatus: refreshStatus,
    manualCheck: manualCheck,
    manualApply: manualApply,
    bootAutoCheck: bootAutoCheck,
    waitForRestart: waitForRestart,
    waitForPackage: waitForPackage,
    isClientTradingBusy: isClientTradingBusy,
  };

  if (typeof document !== "undefined" && document.addEventListener) {
    var _init = function () {
      _bindControls();
      if (typeof root.setTimeout === "function") {
        root.setTimeout(function () { bootAutoCheck(); }, 600);
      }
    };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", _init);
    else _init();
  }
})(typeof window !== "undefined" ? window : globalThis);
