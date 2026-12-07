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

  window.DeskCore = {
    MISSING: MISSING,
    esc: esc,
    cleanSymbol: cleanSymbol,
    shortName: shortName,
    stockHref: stockHref,
    openStock: openStock,
    num: num,
    fmtNum: fmtNum,
    fmtFixed: fmtFixed,
    fmtVol: fmtVol,
    fmtMoney: fmtMoney,
    fmtSigned: fmtSigned,
    fmtPct: fmtPct,
    fmtQty: fmtQty,
    tone: tone,
    csrfToken: csrfToken,
    apiJson: apiJson,
    loadJson: loadJson,
    saveJson: saveJson,
    readScriptJson: readScriptJson,
    pushEsc: pushEsc,
    popEsc: popEsc,
    hasOpenOverlay: hasOpenOverlay,
    toast: toast,
    bindSymbolRows: bindSymbolRows
  };
})();
