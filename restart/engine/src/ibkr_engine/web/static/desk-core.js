/* 合天前端统一基础底座（window.DeskCore）。
   收敛全站公共能力：5 字符安全 HTML 转义、代码规范化、金融数值格式化、
   统一 JSON 请求封装、LIFO Esc 弹层栈、非侵入式 Toast 与跨页行/标的跳转。 */
(function () {
  "use strict";

  var MISSING = "--";
  var escStack = [];
  var toastTimer = null;
  var memStore = {};

  function loadJson(key, fallback) {
    if (Object.prototype.hasOwnProperty.call(memStore, key)) {
      try { return JSON.parse(memStore[key]); } catch (err) {}
    }
    try {
      if (typeof localStorage !== "undefined" && localStorage && localStorage.getItem) {
        var raw = localStorage.getItem(key);
        if (raw != null) return JSON.parse(raw);
      }
    } catch (err) {}
    return fallback;
  }

  function saveJson(key, value) {
    var encoded;
    try { encoded = JSON.stringify(value); } catch (err) { return false; }
    try {
      if (typeof localStorage !== "undefined" && localStorage && localStorage.setItem) {
        localStorage.setItem(key, encoded);
        delete memStore[key];
        return true;
      }
    } catch (err) {}
    memStore[key] = encoded;
    return true;
  }

  function readScriptJson(id, fallback) {
    if (typeof document === "undefined" || !document.getElementById) return fallback;
    var el = document.getElementById(id);
    if (!el) return fallback;
    try {
      var parsed = JSON.parse(el.textContent || "");
      return parsed == null ? fallback : parsed;
    } catch (err) {
      return fallback;
    }
  }

  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function cleanSymbol(raw) {
    var text = String(raw == null ? "" : raw).trim().toUpperCase().replace(/ /g, ".");
    if (!/^[A-Z][A-Z0-9.]{0,14}$/.test(text)) return "";
    return text;
  }

  var ZH_SUFFIXES = [
    "集团股份有限公司",
    "股份有限公司",
    "控股有限公司",
    "技术有限公司",
    "集团有限公司",
    "技术公司",
    "有限公司",
    "母公司 Alphabet",
    "母公司Alphabet"
  ];
  var EN_NOISE_RE = /\b(?:holdings?|corporation|corp\.?|incorporated|inc\.?|company|co\.?|companies|group|limited|ltd\.?|plc|n\.v\.?|s\.a\.?|s\.e\.?|l\.p\.?|lp|partners|platforms|technologies|technology|common|stock|shares|adr|class\s+[abc])\b/gi;

  function shortName(raw, symbol) {
    var s = String(raw == null ? "" : raw).trim();
    if (!s || s === "--" || s === "—") return String(symbol || s || "").trim();
    var parenZh = s.match(/[（(]([^（）()]*[\u4e00-\u9fff][^（）()]*)[）)]/);
    var zh = parenZh ? parenZh[1].trim() : (/[\u4e00-\u9fff]/.test(s) ? s : "");
    if (zh) {
      zh = zh.replace(/[（(][^（）()]*[）)]/g, "").trim();
      for (var i = 0; i < ZH_SUFFIXES.length; i += 1) {
        var suf = ZH_SUFFIXES[i];
        if (zh.length > suf.length && zh.slice(-suf.length) === suf) {
          zh = zh.slice(0, -suf.length).trim();
        }
      }
      if (zh.length > 3 && zh.slice(-2) === "公司") zh = zh.slice(0, -2).trim();
      return zh || s;
    }
    var en = s.replace(/[（(][^（）()]*[）)]/g, "").split(",")[0].replace(/^the\s+/i, "").trim();
    en = en.replace(EN_NOISE_RE, " ").replace(/[.,&]+$/, "").trim();
    var words = en.split(/\s+/).filter(function (w) { return w && w !== "&" && w !== "-"; });
    if (!words.length) return s;
    return words.slice(0, 2).join(" ");
  }

  function stockHref(raw) {
    var sym = cleanSymbol(raw);
    return sym ? "#stock/" + encodeURIComponent(sym) : "";
  }

  function openStock(raw) {
    var sym = cleanSymbol(raw);
    if (!sym || typeof location === "undefined") return false;
    location.hash = "stock/" + encodeURIComponent(sym);
    return true;
  }

  function num(value) {
    if (value == null || value === "") return null;
    var n = Number(value);
    return isFinite(n) ? n : null;
  }

  function fmtNum(value, digits) {
    var n = num(value);
    if (n === null) return MISSING;
    var d = digits == null ? 2 : digits;
    return n.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  }

  function fmtFixed(value, digits) {
    var n = num(value);
    if (n === null) return MISSING;
    return n.toFixed(digits == null ? 2 : digits);
  }

  function fmtVol(value, suffix) {
    var n = num(value);
    if (n === null) return MISSING;
    var abs = Math.abs(n);
    var body;
    if (abs >= 1e8) body = (n / 1e8).toFixed(2) + " 亿";
    else if (abs >= 1e4) body = (n / 1e4).toFixed(2) + " 万";
    else body = String(Math.round(n));
    return suffix ? body + suffix : body;
  }

  function fmtMoney(value, signed, withDollar) {
    var n = num(value);
    if (n === null) return MISSING;
    var abs = Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    var cur = withDollar ? "$" : "";
    if (n < 0) return "-" + cur + abs;
    if (signed && n > 0) return "+" + cur + abs;
    return cur + abs;
  }

  function fmtTruncMoneyParts(value, opts) {
    var o = opts || {};
    var n = num(value);
    if (n === null) return { shown: MISSING, exact: "", hasFrac: false, tone: "", whole: null };
    var trunc = o.trunc !== false;
    var signed = !!o.signed;
    var cur = o.currency || "";
    var minus = o.minusChar || "-";
    var clean = Math.round(n * 1e8) / 1e8;
    if (Math.abs(clean) < 1e-8) clean = 0;
    if (Math.abs(clean - Math.round(clean)) < 1e-6) clean = Math.round(clean);
    var centsDiff = Math.abs(clean * 100 - Math.round(clean * 100));
    var maxDig = centsDiff > 1e-4 ? 4 : 2;
    var absExact = Math.abs(clean).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: maxDig });
    var exact = clean < 0 ? minus + cur + absExact : (signed && clean > 0 ? "+" + cur + absExact : cur + absExact);
    var whole = clean < 0 ? Math.ceil(clean) : Math.floor(clean);
    if (whole === 0) whole = 0;
    var hasFrac = trunc && Math.abs(clean - whole) >= 1e-6;
    var shown;
    if (!trunc) {
      shown = exact;
    } else if (whole === 0) {
      shown = cur + "0";
    } else {
      var absInt = Math.abs(whole).toLocaleString("en-US");
      shown = whole < 0 ? minus + cur + absInt : (signed && whole > 0 ? "+" + cur + absInt : cur + absInt);
    }
    var toneVal;
    if (trunc && o.zeroNeutral !== false && whole === 0) {
      toneVal = "";
    } else {
      toneVal = clean > 0 ? "up" : (clean < 0 ? "down" : "");
    }
    return { shown: shown, exact: exact, hasFrac: hasFrac, tone: toneVal, whole: whole };
  }

  /* 名字里写着几倍的杠杆基金，保证金也是普通股票的几倍。没有名字的认不出，按三倍算，宁可少报 */
  function leverageOf(name) {
    var s = String(name || "");
    if (!s.trim() || /[三3]倍|\b3x\b|ultrapro/i.test(s)) return 3;
    return /[两二2]倍|\b(2|1\.\d+)x\b|\bultra(short)?\b/i.test(s) ? 2 : 1;
  }

  function fmtTruncMoneyHtml(value, opts) {
    var o = opts || {};
    var parts = fmtTruncMoneyParts(value, o);
    var clsList = [];
    if (o.cls) clsList.push(String(o.cls).trim());
    if (o.autoTone && parts.tone) clsList.push((o.tonePrefix || "") + parts.tone);
    if (parts.hasFrac) clsList.push("trunc-num");
    var clsStr = clsList.filter(Boolean).join(" ");
    var tipText = "";
    if (o.tipText) {
      tipText = String(o.tipText);
    } else if (parts.hasFrac) {
      var prefix = o.tipPrefix != null ? o.tipPrefix : "精确值 ";
      tipText = prefix + parts.exact + (o.tipSuffix || "");
    } else if (o.alwaysTip && parts.exact) {
      var p2 = o.tipPrefix != null ? o.tipPrefix : "精确值 ";
      tipText = p2 + parts.exact + (o.tipSuffix || "");
    }
    var body = esc(parts.shown) + (o.suffix ? esc(o.suffix) : "");
    if (!clsStr && !tipText) return body;
    return "<span"
      + (clsStr ? ' class="' + esc(clsStr) + '"' : "")
      + (tipText ? ' data-tip="' + esc(tipText) + '"' : "")
      + (tipText && o.withTitle ? ' title="' + esc(tipText) + '"' : "")
      + ">" + body + "</span>";
  }

  function fmtSigned(value, digits) {
    var n = num(value);
    if (n === null) return MISSING;
    var d = digits == null ? 2 : digits;
    var abs = Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
    if (n > 0) return "+" + abs;
    if (n < 0) return "-" + abs;
    return abs;
  }

  function fmtPct(value, isRatio, signed) {
    var n = num(value);
    if (n === null) return MISSING;
    var pts = isRatio ? n * 100 : n;
    var rounded = Math.round(pts * 100) / 100;
    if (rounded === 0) return "0.00%";
    var prefix = rounded > 0 ? (signed === false ? "" : "+") : "-";
    return prefix + Math.abs(rounded).toFixed(2) + "%";
  }

  function fmtQty(value) {
    var n = num(value);
    if (n === null) return MISSING;
    if (Math.abs(n - Math.round(n)) < 1e-9) return String(Math.round(n));
    return String(Math.round(n * 10000) / 10000);
  }

  function tone(value) {
    var n = num(value);
    if (n === null || Math.abs(n) < 1e-9) return "";
    return n > 0 ? "up" : "down";
  }

  function csrfToken() {
    if (typeof document === "undefined" || !document.querySelector) return "";
    var meta = document.querySelector('meta[name="ibkr-csrf"]');
    return meta && meta.getAttribute ? String(meta.getAttribute("content") || "").trim() : "";
  }

  function apiJson(url, opts) {
    if (typeof window === "undefined" || !window.fetch) {
      return Promise.resolve({ ok: false, status: 0, error: "fetch 不可用" });
    }
    var cfg = Object.assign({ credentials: "same-origin" }, opts || {});
    var headers = Object.assign({ Accept: "application/json" }, cfg.headers || {});
    var method = String(cfg.method || "GET").toUpperCase();
    if (method !== "GET" && method !== "HEAD" && !headers["X-CSRF-Token"]) {
      var tok = csrfToken();
      if (tok) headers["X-CSRF-Token"] = tok;
    }
    if (cfg.json !== undefined) {
      headers["Content-Type"] = "application/json";
      cfg.body = JSON.stringify(cfg.json);
      delete cfg.json;
    }
    cfg.headers = headers;
    return window.fetch(url, cfg)
      .then(function (res) {
        return res.json()
          .then(function (body) {
            if (body && typeof body === "object") {
              if (body.ok === undefined) body.ok = res.ok;
              body._status = res.status;
              return body;
            }
            return { ok: res.ok, _status: res.status, data: body };
          })
          .catch(function () {
            return { ok: false, _status: res.status, error: "响应解析失败" };
          });
      })
      .catch(function (err) {
        return { ok: false, _status: 0, error: (err && err.message) || "网络异常" };
      });
  }

  /* K 线的美东日期、时间换成顶栏第二个时钟那个时区的钟点。选的就是美东、或换不出来，返回 null */
  function localTime(bar) {
    if (!bar || !bar.time) return null;
    var el = document.getElementById("top-clocks"), get = function (k) { return (el && el.getAttribute && el.getAttribute(k)) || ""; }, tz = get("data-local-tz") || "Asia/Hong_Kong";
    var utc = Date.parse(bar.date + "T" + String(bar.time).slice(0, 5) + ":00Z");
    if (tz === "America/New_York" || !isFinite(utc)) return null;
    try {
      var ny = Date.parse(new Date(utc).toLocaleString("sv-SE", { timeZone: "America/New_York" }).replace(" ", "T") + "Z");
      return { label: get("data-local-label") || "香港", hm: new Date(2 * utc - ny).toLocaleTimeString("en-GB", { timeZone: tz, hour: "2-digit", minute: "2-digit", hour12: false }) };
    } catch (err) { return null; }
  }

  function localText(bar) { var home = localTime(bar); return home ? "（" + home.label + " " + home.hm + "）" : ""; }

  function pushEsc(id, closeFn) {
    if (!id || typeof closeFn !== "function") return;
    popEsc(id);
    escStack.push({ id: id, close: closeFn });
  }

  function popEsc(id) {
    if (!id) return;
    escStack = escStack.filter(function (item) { return item.id !== id; });
  }

  function hasOpenOverlay() {
    return escStack.length > 0;
  }

  /* 屏幕上真有弹窗开着。藏起来的页面里没关的弹窗不算 */
  function modalOpen() {
    return Array.prototype.some.call(document.querySelectorAll(".dui-modal-mask, .otmask.on, .pr-modal-mask.on, dialog[open]"), function (el) { return el.getClientRects().length > 0; });
  }

  function handleEscape(event) {
    if (!event || event.isComposing || event.keyCode === 229) return;
    if (event.key !== "Escape" || !escStack.length) return;
    if (typeof document !== "undefined" && document.querySelector && document.querySelector("dialog[open]")) return;
    var top = escStack.pop();
    if (!top || typeof top.close !== "function") return;
    if (event.preventDefault) event.preventDefault();
    if (event.stopImmediatePropagation) event.stopImmediatePropagation();
    try { top.close(); } catch (err) {}
  }

  function toast(message, kind) {
    if (typeof document === "undefined" || !document.body) return;
    var el = document.getElementById("desk-core-toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "desk-core-toast";
      el.className = "dc-toast";
      el.setAttribute("role", "status");
      el.setAttribute("aria-live", "polite");
      document.body.appendChild(el);
    }
    clearTimeout(toastTimer);
    if (!message) {
      el.classList.remove("on");
      return;
    }
    el.textContent = String(message);
    el.setAttribute("data-kind", kind || "info");
    el.classList.add("on");
    toastTimer = setTimeout(function () {
      el.classList.remove("on");
    }, 2800);
  }

  function bindSymbolRows(containerEl, opts) {
    if (!containerEl || containerEl._dcSymBound) return;
    containerEl._dcSymBound = true;
    var onOpen = opts && typeof opts.onOpen === "function" ? opts.onOpen : openStock;

    containerEl.addEventListener("click", function (event) {
      var target = event && event.target;
      if (!target || !target.closest) return;
      var opener = target.closest("[data-open-stock]");
      if (!opener || opener.disabled) return;
      var sym = cleanSymbol(opener.getAttribute("data-open-stock"));
      if (!sym) return;
      event.preventDefault();
      onOpen(sym);
    });

    containerEl.addEventListener("dblclick", function (event) {
      var target = event && event.target;
      if (!target || !target.closest) return;
      if (target.closest("button, a, input, select, textarea, label, form")) return;
      var tr = target.closest("tr[data-symbol]");
      if (!tr || tr.classList.contains("tot") || tr.classList.contains("empty-row")) return;
      var sym = cleanSymbol(tr.getAttribute("data-symbol"));
      if (!sym) return;
      onOpen(sym);
    });
  }

  if (typeof document !== "undefined" && document.addEventListener) {
    document.addEventListener("keydown", handleEscape, true);
    var autoBind = function () {
      var pages = document.querySelector && document.querySelector(".shell .pages");
      if (pages) bindSymbolRows(pages);
      var bPanel = document.getElementById && document.getElementById("b-panel");
      if (bPanel) bindSymbolRows(bPanel);
    };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", autoBind);
    else autoBind();
  }

  function canonicalOptStrike(v) {
    if (v == null || v === "") return "";
    var n = Number(v);
    return isFinite(n) ? String(n) : String(v).trim();
  }

  function canonicalPosKey(k) {
    var s = String(k || "");
    if (s.indexOf("OPT|") !== 0) return s;
    var p = s.split("|");
    if (p.length >= 5) {
      p[2] = p[2].replace(/-/g, "");
      if (p[3] !== "") p[3] = canonicalOptStrike(p[3]);
    }
    return p.join("|");
  }

  function syncStarButtons(container, attr, isOnFn) {
    if (!container || !container.querySelectorAll) return;
    container.querySelectorAll("[" + attr + "]").forEach(function (btn) {
      var sym = btn.getAttribute(attr);
      var on = !!isOnFn(sym);
      if (btn.classList) btn.classList.toggle("on", on);
      btn.textContent = on ? "★" : "☆";
      btn.title = on ? "取消关注" : "加入关注";
      if (btn.setAttribute) btn.setAttribute("aria-pressed", on ? "true" : "false");
    });
  }

  function _flushDeferred(el) {
    if (!el) return;
    if (el._dcPendingPatch) {
      var pending = el._dcPendingPatch;
      el._dcPendingPatch = null;
      patchTableBody(el, pending.html, Object.assign({}, pending.opts || {}, { immediate: true, force: true }));
    }
    if (el._dcPendingHtml != null) {
      var nextHtml = el._dcPendingHtml;
      var htmlOpts = el._dcPendingHtmlOpts || {};
      el._dcPendingHtml = null;
      el._dcPendingHtmlOpts = null;
      patchHtmlIfChanged(el, nextHtml, Object.assign({}, htmlOpts, { deferWhilePressed: false, force: false }));
    }
  }

  function _hasFocusedFormControl(el) {
    if (!el || typeof document === "undefined") return false;
    var active = document.activeElement;
    if (!active || !el.contains || !el.contains(active)) return false;
    return /^(SELECT|INPUT|TEXTAREA)$/.test(String(active.tagName || "").toUpperCase());
  }

  function patchHtmlIfChanged(el, html, opts) {
    if (!el) return false;
    opts = opts || {};
    var next = String(html == null ? "" : html);
    if (!opts.force && (el._dcLastHtml === next || (el._dcLastHtml == null && el.innerHTML === next))) {
      el._dcLastHtml = next;
      el._dcPendingHtml = null;
      el._dcPendingHtmlOpts = null;
      return false;
    }
    if (opts.deferWhilePressed && el._dcPointerDown && !opts.force) {
      el._dcPendingHtml = next;
      el._dcPendingHtmlOpts = opts;
      return false;
    }
    el._dcPendingHtml = null;
    el._dcPendingHtmlOpts = null;
    el._dcLastHtml = next;
    el.innerHTML = next;
    return true;
  }

  function bindTableInteraction(el, opts) {
    if (!el || !el.addEventListener) return;
    el._dcIntOpts = Object.assign({}, el._dcIntOpts || {}, opts || {});
    if (el._dcIntBound) return;
    el._dcIntBound = true;

    function clearSafety() {
      if (el._dcSafetyTimer) {
        clearTimeout(el._dcSafetyTimer);
        el._dcSafetyTimer = 0;
      }
    }

    function armSafety() {
      clearSafety();
      el._dcSafetyTimer = setTimeout(function () {
        el._dcSafetyTimer = 0;
        if (_hasFocusedFormControl(el)) {
          armSafety();
          return;
        }
        el._dcPointerDown = false;
        el._dcPressedTd = null;
        _flushDeferred(el);
      }, 8000);
    }

    function scheduleRelease() {
      if (!el._dcPointerDown) return;
      clearSafety();
      if (el._dcReleaseTimer) return;
      el._dcReleaseTimer = setTimeout(function () {
        el._dcReleaseTimer = 0;
        el._dcPointerDown = false;
        el._dcPressedTd = null;
        _flushDeferred(el);
        var o = el._dcIntOpts;
        if (o && typeof o.onPointerRelease === "function") o.onPointerRelease();
      }, 0);
    }

    function onPress(event) {
      if (event && event.button != null && event.button !== 0) return;
      if (el._dcReleaseTimer) {
        clearTimeout(el._dcReleaseTimer);
        el._dcReleaseTimer = 0;
      }
      el._dcPointerDown = true;
      _pressedEl = el;
      var t = event && event.target;
      el._dcPressedTd = t && t.closest ? t.closest("td, th") : null;
      armSafety();
    }

    el.addEventListener("pointerdown", onPress);
    el.addEventListener("mousedown", onPress);
    el.addEventListener("pointercancel", scheduleRelease);
    el.addEventListener("focusout", function () {
      if (!el._dcPointerDown) _flushDeferred(el);
    });
    el.addEventListener("mouseenter", function () { el._dcHovering = true; });
    el.addEventListener("mouseleave", function () {
      el._dcHovering = false;
      var o = el._dcIntOpts;
      if (o && typeof o.onHoverLeave === "function") o.onHoverLeave();
    });

    el._dcScheduleRelease = scheduleRelease;
    watchRelease();
  }

  /* 松手可能在表格外面。全站只听一次，只管正按着的那张表；每张表各听各的话，表重建后旧的收不走。 */
  var _pressedEl = null, _releaseWatched = false;
  function watchRelease() {
    if (_releaseWatched || typeof window === "undefined" || !window.addEventListener) return;
    _releaseWatched = true;
    var release = function () {
      var el = _pressedEl;
      _pressedEl = null;
      if (el) el._dcScheduleRelease();
    };
    window.addEventListener("pointermove", function (ev) {
      if (_pressedEl && ev && typeof ev.buttons === "number" && ev.buttons === 0) release();
    });
    ["pointerup", "mouseup", "pointercancel", "blur"].forEach(function (name) { window.addEventListener(name, release); });
    if (typeof document !== "undefined" && document.addEventListener) {
      document.addEventListener("visibilitychange", function () { if (document.hidden) release(); });
    }
  }

  function isTableHovering(el) {
    return !!(el && el._dcHovering);
  }

  function _parseTrList(htmlText) {
    if (typeof document === "undefined" || !document.createElement) return null;
    var rows = null;
    try {
      var tpl = document.createElement("template");
      if (tpl && tpl.content && typeof tpl.innerHTML !== "undefined") {
        tpl.innerHTML = "<table><tbody>" + htmlText + "</tbody></table>";
        var tb = tpl.content.querySelector ? tpl.content.querySelector("tbody") : null;
        if (tb && tb.children) rows = Array.prototype.slice.call(tb.children);
      }
    } catch (_e1) { rows = null; }
    if (!rows) {
      try {
        var tbl = document.createElement("table");
        var tb2 = document.createElement("tbody");
        if (tbl && tb2 && typeof tb2.innerHTML !== "undefined") {
          tbl.appendChild(tb2);
          tb2.innerHTML = htmlText;
          if (tb2.children) rows = Array.prototype.slice.call(tb2.children);
        }
      } catch (_e2) { rows = null; }
    }
    if (!rows) return null;
    if (htmlText.indexOf("<tr") >= 0 && rows.length === 0) return null;
    return rows;
  }

  function _rowKey(tr) {
    if (!tr || !tr.getAttribute) return "";
    var rk = tr.getAttribute("data-row-key");
    if (rk) return "rk:" + rk;
    if (tr.classList && tr.classList.contains("tot")) return "__tot__";
    if (tr.classList && tr.classList.contains("empty-row")) return "__empty__";
    if (tr.classList && tr.classList.contains("grp-parent")) return "grp:" + (tr.getAttribute("data-symbol") || "");
    var execId = tr.getAttribute("data-exec");
    if (execId) return "exec:" + execId;
    var sym = tr.getAttribute("data-symbol");
    if (sym) return "sym:" + sym + (tr.getAttribute("data-opt") === "1" ? ":opt" : "");
    return "";
  }

  function _syncAttrs(dst, src, preserveFlash) {
    if (!dst || !src || !dst.attributes || !src.attributes) return;
    var flash = [];
    if (preserveFlash && dst.classList) {
      if (dst.classList.contains("td-flash-up")) flash.push("td-flash-up");
      if (dst.classList.contains("td-flash-down")) flash.push("td-flash-down");
    }
    var srcMap = {};
    var i;
    for (i = 0; i < src.attributes.length; i += 1) {
      srcMap[src.attributes[i].name] = src.attributes[i].value;
    }
    var dstNames = [];
    for (i = 0; i < dst.attributes.length; i += 1) {
      dstNames.push(dst.attributes[i].name);
    }
    for (i = 0; i < dstNames.length; i += 1) {
      var name = dstNames[i];
      if (!Object.prototype.hasOwnProperty.call(srcMap, name)) dst.removeAttribute(name);
    }
    for (i = 0; i < src.attributes.length; i += 1) {
      var attr = src.attributes[i];
      if (dst.getAttribute(attr.name) !== attr.value) dst.setAttribute(attr.name, attr.value);
    }
    if (typeof document !== "undefined" && document.getElementById) {
      var tipEl = document.getElementById("tipx");
      if (tipEl && tipEl._for === dst && tipEl.classList && tipEl.classList.contains("on")) {
        var nextTip = dst.getAttribute("data-tip") || "";
        if (nextTip) tipEl.textContent = nextTip;
        else tipEl.classList.remove("on");
      }
    }
    if (flash.length && dst.classList) {
      for (i = 0; i < flash.length; i += 1) dst.classList.add(flash[i]);
    }
  }

  function _patchLeafEl(oldEl, newEl) {
    if (!oldEl || !newEl) return false;
    if (oldEl.tagName !== newEl.tagName) return false;
    if (oldEl.tagName === "INPUT") {
      _syncAttrs(oldEl, newEl, false);
      oldEl.checked = !!newEl.checked;
      oldEl.disabled = !!newEl.disabled;
      if (oldEl.value !== newEl.value && (typeof document === "undefined" || document.activeElement !== oldEl)) {
        oldEl.value = newEl.value;
      }
      return true;
    }
    if (oldEl.children.length === 0 && newEl.children.length === 0) {
      _syncAttrs(oldEl, newEl, false);
      var txt = newEl.textContent;
      if (oldEl.textContent !== txt) {
        if (oldEl.childNodes.length === 1 && oldEl.firstChild && oldEl.firstChild.nodeType === 3) {
          oldEl.firstChild.nodeValue = txt;
        } else {
          oldEl.textContent = txt;
        }
      }
      return true;
    }
    return false;
  }

  function _patchCell(oldTd, newTd) {
    _syncAttrs(oldTd, newTd, true);
    if (oldTd.innerHTML === newTd.innerHTML) return;
    if (oldTd.children.length === 0 && newTd.children.length === 0) {
      var txt = newTd.textContent;
      if (oldTd.textContent !== txt) {
        if (oldTd.childNodes.length === 1 && oldTd.firstChild && oldTd.firstChild.nodeType === 3) {
          oldTd.firstChild.nodeValue = txt;
        } else {
          oldTd.textContent = txt;
        }
      }
      return;
    }
    if (oldTd.children.length === 1 && newTd.children.length === 1 && oldTd.childNodes.length === 1 && newTd.childNodes.length === 1) {
      var oc = oldTd.children[0];
      var nc = newTd.children[0];
      if (_patchLeafEl(oc, nc)) return;
      if (oc.classList && oc.classList.contains("nmc") && nc.classList && nc.classList.contains("nmc") && oc.children.length === nc.children.length && oc.children.length >= 1) {
        var oLast = oc.children[oc.children.length - 1];
        var nLast = nc.children[nc.children.length - 1];
        var prefixSame = oc.children.length === 1 || (oc.children[0].innerHTML === nc.children[0].innerHTML && oc.children[0].className === nc.children[0].className);
        if (prefixSame && oLast.classList && oLast.classList.contains("t") && nLast.classList && nLast.classList.contains("t")) {
          _syncAttrs(oc, nc, false);
          _patchLeafEl(oLast, nLast);
          return;
        }
      }
    }
    oldTd.innerHTML = newTd.innerHTML;
  }

  function _patchTr(oldTr, newTr, pressedTd, pointerDown) {
    _syncAttrs(oldTr, newTr, false);
    var oldTds = oldTr.children;
    var newTds = newTr.children;
    if (!oldTds || !newTds || oldTds.length !== newTds.length) {
      if (pointerDown && pressedTd && oldTr.contains && oldTr.contains(pressedTd)) return true;
      oldTr.innerHTML = newTr.innerHTML;
      return false;
    }
    var deferred = false;
    for (var i = 0; i < oldTds.length; i += 1) {
      if (pointerDown && pressedTd && oldTds[i] === pressedTd) {
        if (oldTds[i].innerHTML !== newTds[i].innerHTML) deferred = true;
        continue;
      }
      _patchCell(oldTds[i], newTds[i]);
    }
    return deferred;
  }

  function patchTableBody(tbodyEl, html, opts) {
    if (!tbodyEl) return false;
    opts = opts || {};
    var nextHtml = String(html == null ? "" : html);
    var curCount = tbodyEl.children ? tbodyEl.children.length : -1;
    if (!opts.force && tbodyEl._dcLastHtml === nextHtml && (curCount !== 0 || !nextHtml.trim())) {
      return false;
    }
    var pointerDown = !!(tbodyEl._dcPointerDown && !opts.immediate);
    var nextRows = _parseTrList(nextHtml);
    if (!nextRows) {
      if (pointerDown) {
        tbodyEl._dcPendingPatch = { html: nextHtml, opts: opts };
        return false;
      }
      tbodyEl._dcLastHtml = nextHtml;
      tbodyEl.innerHTML = nextHtml;
      return true;
    }
    var existingRows = tbodyEl.children ? Array.prototype.slice.call(tbodyEl.children) : [];
    if (!existingRows.length || !nextRows.length) {
      if (pointerDown) {
        tbodyEl._dcPendingPatch = { html: nextHtml, opts: opts };
        return false;
      }
      tbodyEl._dcLastHtml = nextHtml;
      tbodyEl.innerHTML = nextHtml;
      return true;
    }
    var oldKeys = [];
    var newKeys = [];
    var oldByKey = {};
    var newByKey = {};
    var hasDup = false;
    var i;
    for (i = 0; i < existingRows.length; i += 1) {
      var ok = _rowKey(existingRows[i]);
      if (!ok || Object.prototype.hasOwnProperty.call(oldByKey, ok)) hasDup = true;
      else oldByKey[ok] = existingRows[i];
      oldKeys.push(ok);
    }
    for (i = 0; i < nextRows.length; i += 1) {
      var nk = _rowKey(nextRows[i]);
      if (!nk || Object.prototype.hasOwnProperty.call(newByKey, nk)) hasDup = true;
      else newByKey[nk] = nextRows[i];
      newKeys.push(nk);
    }
    var sameOrder = !hasDup && oldKeys.length === newKeys.length;
    if (sameOrder) {
      for (i = 0; i < oldKeys.length; i += 1) {
        if (oldKeys[i] !== newKeys[i]) { sameOrder = false; break; }
      }
    }
    if (sameOrder) {
      var anyDeferred = false;
      for (i = 0; i < existingRows.length; i += 1) {
        if (_patchTr(existingRows[i], nextRows[i], tbodyEl._dcPressedTd, pointerDown)) anyDeferred = true;
      }
      if (anyDeferred) {
        tbodyEl._dcPendingPatch = { html: nextHtml, opts: opts };
      } else {
        tbodyEl._dcLastHtml = nextHtml;
      }
      return true;
    }
    if (pointerDown) {
      tbodyEl._dcPendingPatch = { html: nextHtml, opts: opts };
      return false;
    }
    if (hasDup) {
      tbodyEl._dcLastHtml = nextHtml;
      tbodyEl.innerHTML = nextHtml;
      return true;
    }
    for (i = 0; i < existingRows.length; i += 1) {
      if (!Object.prototype.hasOwnProperty.call(newByKey, oldKeys[i]) && existingRows[i].parentNode) {
        existingRows[i].parentNode.removeChild(existingRows[i]);
      }
    }
    for (i = 0; i < nextRows.length; i += 1) {
      var key = newKeys[i];
      var tr = oldByKey[key];
      if (tr) _patchTr(tr, nextRows[i], null, false);
      else tr = nextRows[i];
      var refNode = tbodyEl.children[i] || null;
      if (tr !== refNode) tbodyEl.insertBefore(tr, refNode);
    }
    tbodyEl._dcLastHtml = nextHtml;
    return true;
  }

  /* GLOSSARY:START */
  var GLOSSARY_DATA = {"hash":"69af9e422130f1e189b5cae43c224e1c00da6212d62409e50a9e9fafacf6cf1d","order_source":{"ai":"AI","external_tws":"外部","panel":"面板","voice":"语音"},"order_status":{"ApiCancelled":"已撤单","ApiPending":"待提交","Cancelled":"已撤单","Filled":"已成交","Inactive":"未生效","PendingCancel":"待撤","PendingSubmit":"待提交","PreSubmitted":"预提交","Rejected":"已拒单","Submitted":"已报"},"order_type":{"LIT":"触及限价","LMT":"限价","LOC":"收盘限价","MIT":"触及市价","MKT":"市价","MOC":"收盘市价","OCA":"止盈止损","STP":"止损市价","STP LMT":"止损限价","TRAIL":"追踪止损","TRAIL LIMIT":"追踪止损限价"},"order_type_aliases":{"移动止损限价":"TRAIL LIMIT"},"order_type_short":{"TRAIL LIMIT":"追踪止损限"},"prompts":{"modal.action_expired":"改撤预览不存在或已过期","modal.ai_action_badge":"由 AI 发起 — 挂单改撤核对","modal.ai_badge":"由 AI 发起 — 请核对后确认","modal.busy_open":"请先处理当前待核对弹窗","modal.dismiss_failed":"作废旧预览失败，请关闭重试","modal.max_qty_failed":"最多股数测算失败","modal.max_qty_fallback":"保证金不足，无法测算最多股数","modal.mouse_only":"防误触：请用鼠标或触控点击确认提交","modal.mouse_only_action":"防误触：请用鼠标或触控点击确认","modal.net_unknown":"请求异常，请到订单页核对勿重发","modal.over_limit_tail":"没有不再询问","modal.preview_expired":"预览不存在或已过期","modal.readonly_action_banner":"只读守护状态：仅模拟预检，不真实改撤","modal.readonly_banner":"只读守护状态：禁止真实下单","modal.risk_ack_prompt":"触发风控确认，确认风险后继续提交","modal.timeout_unknown":"请求超时，结果未知，请刷新订单页核对勿重发"},"shorts":{"account.card.day_trades":"日内次数","account.card.ewl":"有贷权益","account.card.full_liquidity":"无折扣流动","account.card.gross_pos":"持仓总值","account.card.lookahead_funds":"预估可用","account.card.post_exp":"到期流动性","account.card.segment":"分段","account.card.sma":"SMA","account.card.whatif_pm":"试算PM","account.cushion":"缓冲","account.init_margin":"初始","account.maint_margin":"维持","account.realized_pnl":"已实现","account.unrealized_pnl":"未实现","ledger_report.avg_fill_price":"均价","ledger_report.perf_report":"绩效","market.bull_bear_facts":"多空对照","market.sigma_bands":"σ 波动带","market.sr_ladder":"支撑阻力","nav_system.ai_audit":"路由审计","nav_system.api_contract":"契约监测","nav_system.changelog_collapse":"收起","nav_system.changelog_expand":"展开","options_risk.chain_hint":"点价下单","options_risk.port_delta":"组合Δ","options_risk.range_pricer_collapse":"收起选权","options_risk.range_pricer_no_strike":"区间选权","options_risk.seed_range":"区间选权 ↗","order_lifecycle.all_archive":"全部","order_lifecycle.all_sources":"全部","order_lifecycle.global_cancel":"全撤","order_lifecycle.partial":"部分成","order_lifecycle.tab_active":"活动","order_lifecycle.tab_archive":"归档","order_lifecycle.tab_fills":"成交","order_lifecycle.vanished":"离开","position.group_by":"合并","position.overview":"概览"},"terms":{"account.available_funds":"可用资金","account.card.accrued_cash":"应计利息","account.card.available_funds":"可用资金","account.card.buying_power":"购买力","account.card.day_trades":"剩余日内交易次数","account.card.dividends":"应计股息","account.card.ewl":"有贷款价值的权益","account.card.full_liquidity":"无折扣流动性","account.card.gross_pos":"证券持仓总值","account.card.leverage":"杠杆","account.card.lookahead_excess":"预估距强平","account.card.lookahead_funds":"预估可用资金","account.card.lookahead_margin":"预估保证金","account.card.option_mv":"期权市值","account.card.other_mv":"其他市值","account.card.post_exp":"到期后流动性","account.card.prev_ewl":"前日权益","account.card.regt":"Reg T","account.card.segment":"证券期货分段","account.card.settled_cash":"已结算现金","account.card.sma":"特别备忘账户","account.card.stock_mv":"股票市值","account.card.total_cash":"现金","account.card.whatif_pm":"试算组合保证金","account.conn":"连接","account.cushion":"保证金缓冲","account.daily_pnl":"当日盈亏","account.equity_with_loan":"含贷权益","account.excess_liquidity":"距强平","account.init_maint":"初始 / 维持","account.init_margin":"初始保证金","account.maint_margin":"维持保证金","account.margin":"保证金","account.nlv":"净值","account.pending_confirm":"待确认","account.realized_pnl":"已实现盈亏","account.unrealized_pnl":"未实现盈亏","ledger_report.avg_fill_price":"成交均价","ledger_report.commission":"佣金","ledger_report.perf_report":"绩效报告","ledger_report.proceeds":"成交额","market.bull_bear_facts":"多空事实对照","market.chg":"涨跌额","market.day_range":"今日范围","market.last":"最新价","market.pct":"涨跌幅","market.sigma_bands":"今日 σ 波动带","market.sr_ladder":"支撑阻力梯队","market.today_news":"当日新闻","nav_system.ai_audit":"AI 路由审计","nav_system.api_contract":"API 契约监测","nav_system.changelog_collapse":"收起更新日志","nav_system.changelog_expand":"展开更新日志","nav_system.self_heal":"自愈同步","options_risk.atm":"平值","options_risk.chain_hint":"点买一卖 · 点卖一买","options_risk.lower_strike":"◀ 更低","options_risk.port_delta":"组合 Delta","options_risk.range_pricer":"区间选权","options_risk.range_pricer_collapse":"收起区间选权","options_risk.range_pricer_no_strike":"区间选权(免填行权价)","options_risk.seed_range":"带入区间选权 ↗","options_risk.upper_strike":"更高 ▶","order_lifecycle.action_amend":"改价","order_lifecycle.action_cancel":"撤单","order_lifecycle.action_history":"追溯","order_lifecycle.all":"全部","order_lifecycle.all_archive":"全部归档","order_lifecycle.all_sources":"全部来源","order_lifecycle.global_cancel":"一键全撤","order_lifecycle.global_cancel_all":"全账户撤单","order_lifecycle.partial":"部分成交","order_lifecycle.tab_active":"活动委托","order_lifecycle.tab_archive":"历史归档","order_lifecycle.tab_fills":"成交明细","order_lifecycle.vanished":"已离开","order_ticket.bring_to_ticket":"带入下单","order_ticket.close_position":"平仓","order_ticket.confirm_submit":"确认提交","order_ticket.preview_bracket":"预览括号单","order_ticket.preview_cond_bracket":"预览联单","order_ticket.qty_all":"全部","order_ticket.submit_order":"提交","order_ticket.whatif_trial":"试算","position.avg":"均价","position.cost":"总成本","position.count":"持仓数","position.dte":"DTE","position.group_by":"合并同一标的","position.hide_locked":"隐藏未解禁","position.market_value":"市值","position.name":"名称","position.overview":"组合概览","position.protect":"保护","position.qty":"持仓","position.symbol":"代码","position.trunc_int":"总额取整","position.weight":"占净值"},"tif":{"DAY":"当日","EARLY + DAY":"24/7 当日","EPD":"早盘+当日","ERL":"早盘","GTC":"撤前有效","GTD":"指定日期","IOC":"即成即撤","OND":"夜盘+当日","OPG":"开盘竞价","OVERNIGHT + DAY":"24/7 当日"}};
  /* GLOSSARY:END */

  function _gTerm(key, fb, useShort) {
    var k = String(key == null ? "" : key).trim();
    if (!k) return fb == null ? "" : String(fb);
    if (useShort && GLOSSARY_DATA.shorts && Object.prototype.hasOwnProperty.call(GLOSSARY_DATA.shorts, k)) {
      return GLOSSARY_DATA.shorts[k];
    }
    if (GLOSSARY_DATA.terms && Object.prototype.hasOwnProperty.call(GLOSSARY_DATA.terms, k)) {
      return GLOSSARY_DATA.terms[k];
    }
    return fb == null ? k : String(fb);
  }

  function _gMapLookup(map, raw, caseMode) {
    var s = String(raw == null ? "" : raw).trim();
    if (!s || !map) return s;
    if (Object.prototype.hasOwnProperty.call(map, s)) return map[s];
    var target = caseMode === "lower" ? s.toLowerCase() : s.toUpperCase();
    var keys = Object.keys(map);
    for (var i = 0; i < keys.length; i += 1) {
      var k = keys[i];
      if ((caseMode === "lower" ? k.toLowerCase() : k.toUpperCase()) === target) return map[k];
    }
    return s;
  }

  var PROMPT_OVERRIDES = {};
  var glossaryApi = {
    hash: String(GLOSSARY_DATA.hash || ""),
    t: function (key, fb) { return _gTerm(key, fb, false); },
    s: function (key, fb) { return _gTerm(key, fb, true); },
    orderStatus: function (code) {
      return _gMapLookup(GLOSSARY_DATA.order_status, code, "lower");
    },
    orderType: function (code, isShort) {
      var raw = String(code == null ? "" : code).trim();
      if (!raw) return "";
      var canonical = _gMapLookup(GLOSSARY_DATA.order_type_aliases, raw, "upper");
      if (isShort && GLOSSARY_DATA.order_type_short) {
        var sh = _gMapLookup(GLOSSARY_DATA.order_type_short, canonical, "upper");
        if (sh !== canonical) return sh;
      }
      return _gMapLookup(GLOSSARY_DATA.order_type, canonical, "upper");
    },
    orderSource: function (src) {
      return _gMapLookup(GLOSSARY_DATA.order_source, src, "lower");
    },
    tif: function (code) {
      return _gMapLookup(GLOSSARY_DATA.tif, code, "upper");
    },
    setPromptOverrides: function (map) {
      var next = {};
      var base = GLOSSARY_DATA.prompts || {};
      if (map && typeof map === "object") {
        Object.keys(map).forEach(function (k) {
          if (Object.prototype.hasOwnProperty.call(base, k) && typeof map[k] === "string" && map[k].trim()) {
            next[k] = map[k].trim();
          }
        });
      }
      PROMPT_OVERRIDES = next;
    },
    msg: function (key, params, fb) {
      var k = String(key == null ? "" : key).trim();
      var tpl = (k && Object.prototype.hasOwnProperty.call(PROMPT_OVERRIDES, k))
        ? String(PROMPT_OVERRIDES[k])
        : ((k && GLOSSARY_DATA.prompts && Object.prototype.hasOwnProperty.call(GLOSSARY_DATA.prompts, k))
          ? String(GLOSSARY_DATA.prompts[k])
          : (fb != null ? String(fb) : k));
      if (!params || typeof params !== "object") return tpl;
      return tpl.replace(/\{([a-zA-Z0-9_]+)\}/g, function (all, name) {
        return Object.prototype.hasOwnProperty.call(params, name) && params[name] != null ? String(params[name]) : all;
      });
    }
  };

  window.DeskCore = {
    MISSING: MISSING,
    glossary: glossaryApi,
    esc: esc,
    cleanSymbol: cleanSymbol,
    canonicalOptStrike: canonicalOptStrike,
    canonicalPosKey: canonicalPosKey,
    syncStarButtons: syncStarButtons,
    shortName: shortName,
    stockHref: stockHref,
    openStock: openStock,
    num: num,
    fmtNum: fmtNum,
    fmtFixed: fmtFixed,
    fmtVol: fmtVol,
    fmtMoney: fmtMoney,
    fmtTruncMoneyParts: fmtTruncMoneyParts,
    leverageOf: leverageOf,
    fmtTruncMoneyHtml: fmtTruncMoneyHtml,
    fmtSigned: fmtSigned,
    fmtPct: fmtPct,
    fmtQty: fmtQty,
    tone: tone,
    csrfToken: csrfToken,
    apiJson: apiJson,
    loadJson: loadJson,
    saveJson: saveJson,
    readScriptJson: readScriptJson,
    localTime: localTime,
    localText: localText,
    pushEsc: pushEsc,
    modalOpen: modalOpen,
    popEsc: popEsc,
    hasOpenOverlay: hasOpenOverlay,
    toast: toast,
    bindSymbolRows: bindSymbolRows,
    patchHtmlIfChanged: patchHtmlIfChanged,
    bindTableInteraction: bindTableInteraction,
    isTableHovering: isTableHovering,
    patchTableBody: patchTableBody
  };
  window.DeskGlossary = glossaryApi;

  /* 可选功能（ADR-0039）：关着的名字由服务端写在 <html data-features-off>。 */
  function featureOn(name) {
    var el = typeof document !== "undefined" && document.documentElement;
    var off = (el && el.getAttribute && el.getAttribute("data-features-off")) || "";
    return String(off).split(" ").indexOf(name) < 0;
  }
  window.featureOn = featureOn;

  /* 旧链接或收藏指到关着的页面：换到还在的页面。先于其他模块注册，它们看到的已是新地址。 */
  function leaveClosedPage() {
    var page = String((window.location && window.location.hash) || "").replace(/^#/, "").split(/[?&/]/)[0];
    if (page === "news" && !featureOn("news")) window.location.replace("#positions");
    if (page === "auto-trade" && !featureOn("grid")) window.location.replace("#positions");
    if ((page === "screener" || page === "watch") && !featureOn("picks")) window.location.replace("#picks");
  }
  if (window.addEventListener) window.addEventListener("hashchange", leaveClosedPage);
  leaveClosedPage();
})();
