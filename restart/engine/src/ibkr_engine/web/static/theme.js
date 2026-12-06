/* 全站日间 / 夜间。挂在 <html data-theme="light|dark"> 上，各页共用。
   新选择写 ibkr-theme。读不到时沿用成交页旧键 ibkr-fills-theme。
   两个键都没有时跟随系统 prefers-color-scheme（Q-17）。手动切一次就记住，不再跟系统。 */
(function (root) {
  "use strict";

  var THEME_KEY = "ibkr-theme";
  var LEGACY_KEY = "ibkr-fills-theme";
  var memory = {};

  function storageGet(key) {
    try {
      if (root.localStorage) return root.localStorage.getItem(key);
    } catch (err) {
      /* 隐私模式读不了时用内存 */
    }
    return Object.prototype.hasOwnProperty.call(memory, key) ? memory[key] : null;
  }

  function storageSet(key, value) {
    memory[key] = value;
    try {
      if (root.localStorage) root.localStorage.setItem(key, value);
    } catch (err) {
      /* 只留内存 */
    }
  }

  function explicitTheme() {
    var saved = storageGet(THEME_KEY);
    if (saved === "light" || saved === "dark") return saved;
    var legacy = storageGet(LEGACY_KEY);
    if (legacy === "light" || legacy === "dark") return legacy;
    return "";
  }

  function systemTheme() {
    try {
      if (root.matchMedia && root.matchMedia("(prefers-color-scheme: light)").matches) return "light";
      if (root.matchMedia && root.matchMedia("(prefers-color-scheme: dark)").matches) return "dark";
    } catch (err) {
      /* 没有 matchMedia 时用深色 */
    }
    return "dark";
  }

  function readTheme() {
    return explicitTheme() || systemTheme();
  }

  function paintToggle(theme) {
    var btn = root.document && root.document.getElementById("theme-toggle");
    if (!btn) return;
    var label = theme === "light" ? "切换到夜间模式" : "切换到日间模式";
    btn.setAttribute("aria-label", label);
    btn.setAttribute("title", label);
    btn.setAttribute("aria-pressed", theme === "light" ? "true" : "false");
  }

  function paint(theme) {
    if (theme !== "light" && theme !== "dark") theme = "dark";
    if (root.document && root.document.documentElement) {
      root.document.documentElement.setAttribute("data-theme", theme);
    }
    paintToggle(theme);
    if (root.document && root.document.dispatchEvent) {
      var ev;
      try {
        ev = new root.CustomEvent("ibkr-theme-change", { detail: { theme: theme } });
      } catch (err) {
        ev = root.document.createEvent("Event");
        ev.initEvent("ibkr-theme-change", true, true);
        ev.detail = { theme: theme };
      }
      root.document.dispatchEvent(ev);
    }
    return theme;
  }

  function applyTheme(theme) {
    theme = paint(theme);
    storageSet(THEME_KEY, theme);
    return theme;
  }

  function bindSystem() {
    if (!root.matchMedia) return;
    var mq;
    try {
      mq = root.matchMedia("(prefers-color-scheme: dark)");
    } catch (err) {
      return;
    }
    var onChange = function () {
      if (explicitTheme()) return;
      paint(systemTheme());
    };
    if (mq.addEventListener) mq.addEventListener("change", onChange);
    else if (mq.addListener) mq.addListener(onChange);
  }

  function onClick(event) {
    var target = event && event.target;
    if (!target || !target.closest) return;
    if (!target.closest("#theme-toggle")) return;
    var cur = root.document.documentElement.getAttribute("data-theme");
    applyTheme(cur === "light" ? "dark" : "light");
  }

  function boot() {
    if (!root.document || !root.document.documentElement) return;
    var chosen = explicitTheme();
    if (chosen) applyTheme(chosen);
    else {
      paint(systemTheme());
      bindSystem();
    }
    if (root.document.addEventListener) root.document.addEventListener("click", onClick);
  }

  var api = {
    THEME_KEY: THEME_KEY,
    LEGACY_KEY: LEGACY_KEY,
    readTheme: readTheme,
    applyTheme: applyTheme,
  };
  root.SiteTheme = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;

  if (root.document && root.document.readyState !== "loading") boot();
  else if (root.document) root.document.addEventListener("DOMContentLoaded", boot);
})(typeof window !== "undefined" ? window : globalThis);
