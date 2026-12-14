"""多主题配色下拉菜单、WCAG 2.1 护眼对比度门禁与全时段走势图四时段背景分区回归测试。"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
STATIC = WEB / "static"
TEMPLATES = WEB / "templates"


def _lum(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    rgb = [int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(c1: str, c2: str) -> float:
    hi, lo = sorted((_lum(c1), _lum(c2)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _css_block(text: str, selector: str) -> dict[str, str]:
    needle = selector + " {"
    assert needle in text, f"missing CSS block {selector}"
    body = text.split(needle, 1)[1].split("}", 1)[0]
    return dict(re.findall(r"(--[A-Za-z0-9_-]+)\s*:\s*(#[0-9A-Fa-f]{6})\s*;", body))


def test_theme_dropdown_menu_switches_all_five_palettes_and_persists():
    node = shutil.which("node")
    assert node, "需要 node 运行 theme.js 下拉菜单测试"
    notices = (TEMPLATES / "fill_notices.html").read_text(encoding="utf-8")
    boot = (TEMPLATES / "theme_boot.html").read_text(encoding="utf-8")
    for pal in ("dark", "warm", "slate", "sage", "classic"):
        assert f'data-theme-pick="{pal}"' in notices
    assert 'id="theme-menu"' in notices
    assert 'setAttribute("data-palette", palette)' in boot

    script = r"""
const store = {};
const attrs = {};
const listeners = {};
const events = [];

function mkEl(id, extra) {
  const classes = new Set();
  return Object.assign({
    id,
    hidden: false,
    textContent: "",
    attrs: {},
    classList: {
      toggle(c, on) { if (on) classes.add(c); else classes.delete(c); },
      contains(c) { return classes.has(c); },
    },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    removeAttribute(k) { delete this.attrs[k]; },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; },
    closest(sel) {
      if (sel === "#" + id) return this;
      if (this._parent && this._parent.closest) return this._parent.closest(sel);
      return null;
    },
  }, extra || {});
}

const picker = mkEl("theme-picker");
const btn = mkEl("theme-toggle", { _parent: picker });
const curLbl = mkEl("theme-cur-label", { _parent: btn });
const optEls = ["dark", "warm", "slate", "sage", "classic"].map((p) => {
  const o = mkEl("opt-" + p, { _parent: picker });
  o.setAttribute("data-theme-pick", p);
  o.closest = function (sel) {
    if (sel === "[data-theme-pick]") return this;
    if (sel === "#theme-picker") return picker;
    return null;
  };
  return o;
});
const menu = mkEl("theme-menu", {
  hidden: true,
  _parent: picker,
  querySelectorAll(sel) { return sel === "[data-theme-pick]" ? optEls : []; },
});

global.localStorage = {
  getItem(k) { return Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null; },
  setItem(k, v) { store[k] = String(v); },
};
global.document = {
  readyState: "complete",
  documentElement: {
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; },
    setAttribute(k, v) { attrs[k] = String(v); },
  },
  getElementById(id) {
    return { "theme-toggle": btn, "theme-menu": menu, "theme-cur-label": curLbl, "theme-picker": picker }[id] || null;
  },
  addEventListener(type, fn) { (listeners[type] = listeners[type] || []).push(fn); },
  dispatchEvent(ev) {
    events.push(ev);
    (listeners[ev.type] || []).forEach((fn) => fn(ev));
  },
};

const api = require(process.argv[1]);
let syncChecks = 0;
global.document.addEventListener("ibkr-theme-change", (ev) => {
  syncChecks += 1;
  const d = ev && ev.detail;
  if (!d) throw new Error("missing detail in sync event");
  if (api.readTheme() !== d.theme) {
    throw new Error("sync event readTheme mismatch: got " + api.readTheme() + " want " + d.theme);
  }
  if (api.readPalette() !== d.palette) {
    throw new Error("sync event readPalette mismatch: got " + api.readPalette() + " want " + d.palette);
  }
  if (store["ibkr-theme"] !== d.theme) {
    throw new Error("sync event store ibkr-theme mismatch: got " + store["ibkr-theme"] + " want " + d.theme);
  }
  if (attrs["data-theme"] !== d.theme) {
    throw new Error("sync event data-theme mismatch: got " + attrs["data-theme"] + " want " + d.theme);
  }
  if (attrs["data-palette"] !== d.palette) {
    throw new Error("sync event data-palette mismatch: got " + attrs["data-palette"] + " want " + d.palette);
  }
});
if (attrs["data-theme"] !== "dark" || attrs["data-palette"] !== "dark") {
  throw new Error("initial dark mismatch: " + JSON.stringify(attrs));
}
// 点击按钮展开下拉菜单
listeners.click[0]({ target: btn });
if (menu.hidden !== false || btn.attrs["aria-expanded"] !== "true") {
  throw new Error("menu did not open");
}
// 逐一切换 5 套方案
const cases = [
  ["warm", "light", "暖纸"],
  ["slate", "light", "灰蓝"],
  ["sage", "light", "浅绿"],
  ["classic", "light", "浅白"],
  ["dark", "dark", "夜间"],
];
for (const [pal, expectedTheme, expectedShort] of cases) {
  const opt = optEls.find((o) => o.getAttribute("data-theme-pick") === pal);
  listeners.click[0]({ target: opt });
  if (attrs["data-theme"] !== expectedTheme) throw new Error("theme mismatch for " + pal);
  if (attrs["data-palette"] !== pal) throw new Error("palette mismatch for " + pal);
  if (curLbl.textContent !== expectedShort) throw new Error("label mismatch for " + pal + ": " + curLbl.textContent);
  if (!btn.attrs["aria-label"] || btn.attrs["aria-label"].indexOf(expectedShort) < 0) {
    throw new Error("aria-label should include visible short label: " + btn.attrs["aria-label"]);
  }
  if (Object.prototype.hasOwnProperty.call(btn.attrs, "aria-pressed")) {
    throw new Error("menu button should not keep aria-pressed");
  }
  if (menu.hidden !== true) throw new Error("menu should close after pick " + pal);
  if (store["ibkr-theme"] !== expectedTheme) throw new Error("store theme mismatch for " + pal);
  if (expectedTheme === "light" && store["ibkr-palette"] !== pal) throw new Error("store palette mismatch for " + pal);
}
// 再次展开并用 Escape 关闭
listeners.click[0]({ target: btn });
if (menu.hidden !== false) throw new Error("reopen failed");
listeners.keydown[0]({ key: "Escape" });
if (menu.hidden !== true) throw new Error("escape close failed");
// 最后一个事件包含 palette
const lastDetail = events[events.length - 1] && events[events.length - 1].detail;
if (!lastDetail || lastDetail.palette !== "dark") throw new Error("missing palette event detail");
// 直接调用 applyTheme 也必须在同步事件中暴露最新主题与配色
if (api.applyTheme("light") !== "light") throw new Error("applyTheme light failed");
if (api.applyTheme("dark") !== "dark") throw new Error("applyTheme dark failed");
if (api.applyTheme("invalid-val") !== "dark") throw new Error("applyTheme invalid normalize failed");
if (syncChecks < 8) throw new Error("expected >= 8 syncChecks, got " + syncChecks);
console.log("DROPDOWN_OK");
"""
    proc = subprocess.run([node, "-e", script, str(STATIC / "theme.js")], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "DROPDOWN_OK" in proc.stdout


def test_daytime_palettes_meet_wcag_eye_care_contrast_and_dark_stays_locked():
    tokens = (STATIC / "desk-tokens.css").read_text(encoding="utf-8")
    classic = _css_block(tokens, ":root")
    warm = {**classic, **_css_block(tokens, 'html[data-theme="light"][data-palette="warm"]')}
    slate = {**classic, **_css_block(tokens, 'html[data-theme="light"][data-palette="slate"]')}
    sage = {**classic, **_css_block(tokens, 'html[data-theme="light"][data-palette="sage"]')}
    dark = _css_block(tokens, 'html[data-theme="dark"]')

    # 3 套护眼纸底必须压低纯白眩光：0.80 <= L <= 0.92
    for name, pal in (("warm", warm), ("slate", slate), ("sage", sage)):
        bg_lum = _lum(pal["--c-bg"])
        assert 0.80 <= bg_lum <= 0.92, f"{name} bg luminance {bg_lum:.3f} out of eye-care range"

    # 全部 4 套日间方案均须满足 WCAG AA/AAA 对比度门禁
    for name, pal in (("classic", classic), ("warm", warm), ("slate", slate), ("sage", sage)):
        bg = pal["--c-bg"]
        head = pal["--c-head"]
        assert _contrast(pal["--c-text"], bg) >= 7.0, f"{name} --c-text < AAA"
        assert _contrast(pal["--c-text-2"], bg) >= 7.0, f"{name} --c-text-2 < AAA"
        for key in ("--c-text-meta", "--c-text-3", "--c-up", "--c-down", "--c-brand", "--c-market"):
            assert _contrast(pal[key], bg) >= 4.5, f"{name} {key} on bg < AA"
        for key in ("--c-up", "--c-down", "--c-brand"):
            assert _contrast(pal[key], head) >= 4.5, f"{name} {key} on head < AA"
            assert _contrast("#FFFFFF", pal[key]) >= 4.5, f"{name} white on {key} < AA"

    # 暗色夜间模式关键色值显式锁定不被日间方案污染
    assert dark["--c-bg"].upper() == "#121418"
    assert dark["--c-up"].upper() == "#00ADA2"
    assert dark["--c-down"].upper() == "#FF3874"
    assert dark["--c-brand"].upper() == "#00B8B8"

    # 成交浮窗文字与报告页菜单选中态对比度验证（F1/F2 回归防线）
    desk_css = (STATIC / "desk.css").read_text(encoding="utf-8")
    assert ".c-ft-title { font-weight: var(--fw-semibold); color: var(--c-tip-text); }" in desk_css
    assert ".c-ft-main { color: var(--c-tip-text); }" in desk_css
    assert _contrast(dark["--c-tip-text"], dark["--c-tip-bg"]) >= 7.0
    app_css = (STATIC / "app.css").read_text(encoding="utf-8")
    assert ".theme-opt.is-on { background: var(--hover); color: var(--ink);" in app_css
    app_light = _css_block(app_css, 'html[data-theme="light"]')
    assert _contrast(app_light["--ink"], app_light["--hover"]) >= 7.0


def test_chart_renders_four_distinct_session_bands_in_both_candle_and_line_modes():
    node = shutil.which("node")
    assert node, "需要 node 运行 stock-detail-chart.js 测试"
    script = r"""
const fs = require("fs");
const vm = require("vm");
const win = {
  document: {
    readyState: "loading",
    hidden: false,
    addEventListener() {},
    getElementById() { return null; },
    createElement() { return { innerHTML: "", firstElementChild: null }; },
  },
  location: { hash: "" },
  addEventListener() {},
  setTimeout() { return 1; },
  clearTimeout() {},
  localStorage: { getItem() { return null; }, setItem() {} },
  sessionStorage: { getItem() { return null; }, setItem() {} },
};
win.window = win;
const ctx = vm.createContext(win);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);

const bars = [];
const sessions = [
  ["overnight", "夜盘", "02:00"],
  ["pre", "盘前", "07:00"],
  ["rth", "盘中", "11:00"],
  ["post", "盘后", "17:30"],
];
let px = 350;
for (const [sess, zh, baseT] of sessions) {
  for (let i = 0; i < 15; i++) {
    px += (i % 2 === 0 ? 0.3 : -0.2);
    bars.push({
      date: "2026-12-10",
      time: baseT.slice(0, 3) + String(i).padStart(2, "0"),
      open: px - 0.1,
      high: px + 0.5,
      low: px - 0.5,
      close: px,
      volume: 10000 + i * 500,
      session: sess,
      session_zh: zh,
    });
  }
}

for (const [w, h] of [[1000, 480], [1000, 120]]) {
  for (const style of ["candle", "line", "area"]) {
    const svg = ctx.StockDetailChart.chartSvg(
      bars,
      { view: "1min", style: "candle", prev_close: 349.0 },
      0,
      { w, h, chartStyle: style }
    );
    for (const cls of ["sd-band-ovn", "sd-band-pre", "sd-band-rth", "sd-band-post"]) {
      if (!svg.includes(cls)) throw new Error("missing " + cls + " in " + w + "x" + h + " style=" + style);
    }
    for (const zh of ["夜盘", "盘前", "盘中", "盘后"]) {
      if (!svg.includes(zh)) throw new Error("missing label " + zh + " in " + w + "x" + h + " style=" + style);
    }
  }
}
console.log("SESSIONS_OK");
"""
    proc = subprocess.run(
        [node, "-e", script, str(STATIC / "stock-detail-chart.js")],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "SESSIONS_OK" in proc.stdout
