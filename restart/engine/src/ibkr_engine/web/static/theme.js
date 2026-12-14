/* 全站日间 / 夜间及多配色方案。挂在 <html data-theme="light|dark" data-palette="..."> 上，各页共用。
   新选择写 ibkr-theme 与 ibkr-palette。读不到时沿用成交页旧键 ibkr-fills-theme。
   两个键都没有时跟随系统 prefers-color-scheme（Q-17）。手动切一次就记住，不再跟系统。 */
(function (root) {
  "use strict";

  var THEME_KEY = "ibkr-theme";
  var LEGACY_KEY = "ibkr-fills-theme";
  var PALETTE_KEY = "ibkr-palette";
  var DEFAULT_LIGHT_PALETTE = "warm";
  var PALETTES = {
    dark: { theme: "dark", short: "夜间", name: "夜间深色" },
    warm: { theme: "light", short: "暖纸", name: "暖纸护眼" },
    slate: { theme: "light", short: "灰蓝", name: "柔雾灰蓝" },
    sage: { theme: "light", short: "浅绿", name: "豆沙浅绿" },
    classic: { theme: "light", short: "浅白", name: "纯净浅白" },
  };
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

  function savedLightPalette() {
    var p = storageGet(PALETTE_KEY);
    if (p && PALETTES[p] && PALETTES[p].theme === "light") return p;
    return DEFAULT_LIGHT_PALETTE;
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

  function readPalette() {
    return readTheme() === "light" ? savedLightPalette() : "dark";
  }

  function setMenuOpen(open) {
    if (!root.document || !root.document.getElementById) return;
    var menu = root.document.getElementById("theme-menu");
    var btn = root.document.getElementById("theme-toggle");
    if (menu) menu.hidden = !open;
    if (btn && btn.setAttribute) btn.setAttribute("aria-expanded", open ? "true" : "false");
  }

  function paintToggle(theme, palette) {
    if (!root.document || !root.document.getElementById) return;
    var btn = root.document.getElementById("theme-toggle");
    var menu = root.document.getElementById("theme-menu");
    var meta = PALETTES[palette] || PALETTES.dark;
    if (btn) {
      if (menu) {
        var menuLabel = "配色方案：" + meta.short + "（" + meta.name + "）";
        btn.setAttribute("aria-label", menuLabel);
        btn.setAttribute("title", menuLabel);
        if (btn.removeAttribute) btn.removeAttribute("aria-pressed");
      } else {
        var label = theme === "light" ? "切换到夜间模式" : "切换到日间模式";
        btn.setAttribute("aria-label", label);
        btn.setAttribute("title", label);
        btn.setAttribute("aria-pressed", theme === "light" ? "true" : "false");
      }
    }
    var curLbl = root.document.getElementById("theme-cur-label");
    if (curLbl) curLbl.textContent = meta.short;
    if (menu && menu.querySelectorAll) {
      var opts = menu.querySelectorAll("[data-theme-pick]");
      for (var i = 0; i < opts.length; i++) {
        var opt = opts[i];
        var on = opt.getAttribute("data-theme-pick") === palette;
        if (opt.classList) opt.classList.toggle("is-on", on);
        if (opt.setAttribute) opt.setAttribute("aria-checked", on ? "true" : "false");
      }
    }
  }

  function paint(theme, palette) {
    if (theme !== "light" && theme !== "dark") theme = "dark";
    if (!palette || !PALETTES[palette] || PALETTES[palette].theme !== theme) {
      palette = theme === "light" ? savedLightPalette() : "dark";
    }
    if (root.document && root.document.documentElement) {
      root.document.documentElement.setAttribute("data-theme", theme);
      root.document.documentElement.setAttribute("data-palette", palette);
    }
    paintToggle(theme, palette);
    if (root.document && root.document.dispatchEvent) {
      var ev;
      try {
        ev = new root.CustomEvent("ibkr-theme-change", { detail: { theme: theme, palette: palette } });
      } catch (err) {
        ev = root.document.createEvent("Event");
        ev.initEvent("ibkr-theme-change", true, true);
        ev.detail = { theme: theme, palette: palette };
      }
      root.document.dispatchEvent(ev);
    }
    return theme;
  }

  function applyTheme(theme) {
    var nextTheme = theme === "light" || theme === "dark" ? theme : "dark";
    var palette = nextTheme === "light" ? savedLightPalette() : "dark";
    storageSet(THEME_KEY, nextTheme);
    return paint(nextTheme, palette);
  }

  function applyPalette(paletteId) {
    var id = Object.prototype.hasOwnProperty.call(PALETTES, paletteId) ? paletteId : "dark";
    var meta = PALETTES[id];
    if (meta.theme === "light") storageSet(PALETTE_KEY, id);
    storageSet(THEME_KEY, meta.theme);
    paint(meta.theme, id);
    return id;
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
      var sys = systemTheme();
      paint(sys, sys === "light" ? savedLightPalette() : "dark");
    };
    if (mq.addEventListener) mq.addEventListener("change", onChange);
    else if (mq.addListener) mq.addListener(onChange);
  }

  function onClick(event) {
    var target = event && event.target;
    if (!target || !target.closest) return;
    var pickEl = target.closest("[data-theme-pick]");
    if (pickEl) {
      var pick = pickEl.getAttribute && pickEl.getAttribute("data-theme-pick");
      if (pick) applyPalette(pick);
      setMenuOpen(false);
      return;
    }
    if (target.closest("#theme-toggle")) {
      var menu = root.document && root.document.getElementById ? root.document.getElementById("theme-menu") : null;
      if (!menu) {
        var cur = root.document.documentElement.getAttribute("data-theme");
        applyTheme(cur === "light" ? "dark" : "light");
        return;
      }
      setMenuOpen(!!menu.hidden);
      return;
    }
    if (!target.closest("#theme-picker")) {
      var openMenu = root.document && root.document.getElementById ? root.document.getElementById("theme-menu") : null;
      if (openMenu && !openMenu.hidden) setMenuOpen(false);
    }
  }

  function onKeyDown(event) {
    if (!event || event.key !== "Escape") return;
    var menu = root.document && root.document.getElementById ? root.document.getElementById("theme-menu") : null;
    if (menu && !menu.hidden) setMenuOpen(false);
  }

  function boot() {
    if (!root.document || !root.document.documentElement) return;
    var chosen = explicitTheme();
    if (chosen) applyTheme(chosen);
    else {
      var sys = systemTheme();
      paint(sys, sys === "light" ? savedLightPalette() : "dark");
      bindSystem();
    }
    if (root.document.addEventListener) {
      root.document.addEventListener("click", onClick);
      root.document.addEventListener("keydown", onKeyDown);
    }
  }

  var api = {
    THEME_KEY: THEME_KEY,
    LEGACY_KEY: LEGACY_KEY,
    PALETTE_KEY: PALETTE_KEY,
    PALETTES: PALETTES,
    readTheme: readTheme,
    readPalette: readPalette,
    applyTheme: applyTheme,
    applyPalette: applyPalette,
  };
  root.SiteTheme = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;

  if (root.document && root.document.readyState !== "loading") boot();
  else if (root.document) root.document.addEventListener("DOMContentLoaded", boot);
})(typeof window !== "undefined" ? window : globalThis);
