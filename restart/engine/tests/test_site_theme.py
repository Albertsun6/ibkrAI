"""全站日间 / 夜间：html[data-theme]，localStorage 迁移，走势图跟着重画。"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
TEMPLATES = WEB / "templates"
STATIC = WEB / "static"


def test_theme_is_one_switch_for_the_whole_site():
    dashboard = (TEMPLATES / "dashboard.html").read_text(encoding="utf-8")
    reports = (TEMPLATES / "reports.html").read_text(encoding="utf-8")
    report = (TEMPLATES / "report.html").read_text(encoding="utf-8")
    notices = (TEMPLATES / "fill_notices.html").read_text(encoding="utf-8")
    boot = (TEMPLATES / "theme_boot.html").read_text(encoding="utf-8")
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    chart_css = (STATIC / "stock-detail.css").read_text(encoding="utf-8")
    chart_js = (STATIC / "stock-detail.js").read_text(encoding="utf-8")

    for text in (dashboard, reports, report):
        assert 'data-theme="dark"' in text
        assert '{% include "theme_boot.html" %}' in text
        assert text.index("theme_boot.html") < text.index('rel="stylesheet"')
    assert 'localStorage.getItem("ibkr-theme")' in boot
    assert 'localStorage.getItem("ibkr-fills-theme")' in boot
    assert 'setAttribute("data-theme", theme)' in boot

    assert 'id="theme-toggle"' in notices
    assert 'aria-label="切换日间或夜间模式"' in notices
    assert 'title="切换日间或夜间模式"' in notices
    assert "theme-icon-sun" in notices and "theme-icon-moon" in notices
    bell = notices.index('id="fill-notices-bell"')
    toggle = notices.index('id="theme-toggle"')
    assert toggle < bell
    assert 'aria-label="消息"' in notices
    assert "<span>消息</span>" not in notices
    assert 'id="fill-notices-badge"' in notices

    for text in (dashboard, reports, report):
        assert 'src="/static/theme.js' in text

    assert 'html[data-theme="light"]' in css
    assert ".page-fills[data-theme" not in css
    assert "data-fills-theme" not in css
    light = css.split('html[data-theme="light"] {', 1)[1].split("}", 1)[0]
    dark = css.split(":root {", 1)[1].split('html[data-theme="light"] {', 1)[0]
    assert "--bg: #f4f7fb" in light
    assert "--ink: #1a2330" in light
    assert "--green: #0d7a32" in light
    assert "--red: #b42318" in light
    assert "--held-bg: #e5f6e8" in light
    assert "--green: #7dbe7a" in dark
    assert "--red: #e06a5c" in dark
    assert "--chart-band-ext:" in dark and "--chart-band-ovn:" in dark
    assert "--chart-band-ext:" in light and "--chart-band-ovn:" in light
    assert "var(--chart-bg)" in chart_css
    assert "var(--chart-grid)" in chart_css
    assert "var(--chart-band-ext)" in chart_css
    assert "var(--chart-band-ovn)" in chart_css
    assert "ibkr-theme-change" in chart_js
    assert "resizeChart(true)" in chart_js
    # 没有按页写一套主题。
    for page in ("overview", "positions", "options", "orders", "fills", "drafts", "picks", "stock"):
        assert f".page-{page}[data-theme" not in css


def test_theme_storage_migrates_legacy_key_and_toggles_without_reload():
    node = shutil.which("node")
    assert node, "需要 node 来跑主题切换"
    script = r"""
const store = {};
const attrs = {};
const listeners = {};
function el() {
  return {
    attrs: {},
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; },
    closest(sel) { return sel === "#theme-toggle" ? this : null; },
  };
}
const btn = el();
const icon = { closest(sel) { return sel === "#theme-toggle" ? btn : null; } };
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
  getElementById(id) { return id === "theme-toggle" ? btn : null; },
  addEventListener(type, fn) { (listeners[type] = listeners[type] || []).push(fn); },
  dispatchEvent(ev) { (listeners[ev.type] || []).forEach(function (fn) { fn(ev); }); },
};
store["ibkr-fills-theme"] = "light";
const api = require(process.argv[1]);
if (api.THEME_KEY !== "ibkr-theme") throw new Error("key");
if (api.LEGACY_KEY !== "ibkr-fills-theme") throw new Error("legacy");
if (attrs["data-theme"] !== "light") throw new Error("migrate attr " + attrs["data-theme"]);
if (store["ibkr-theme"] !== "light") throw new Error("migrate write " + store["ibkr-theme"]);
if (btn.attrs["aria-label"] !== "切换到夜间模式") throw new Error("label " + btn.attrs["aria-label"]);
if (btn.attrs.title !== "切换到夜间模式") throw new Error("title");
if (btn.attrs["aria-pressed"] !== "true") throw new Error("pressed");
store["ibkr-theme"] = "dark";
if (api.readTheme() !== "dark") throw new Error("new key wins");
store["ibkr-theme"] = "light";
let syncToggleChecks = 0;
global.document.addEventListener("ibkr-theme-change", function (ev) {
  syncToggleChecks += 1;
  if (api.readTheme() !== ev.detail.theme) {
    throw new Error("sync toggle readTheme mismatch: " + api.readTheme() + " vs " + ev.detail.theme);
  }
  if (store["ibkr-theme"] !== ev.detail.theme) {
    throw new Error("sync toggle store mismatch: " + store["ibkr-theme"] + " vs " + ev.detail.theme);
  }
});
if (!listeners.click || !listeners.click.length) throw new Error("no click");
listeners.click[0]({ target: icon });
if (syncToggleChecks < 1) throw new Error("sync toggle event not fired");
if (attrs["data-theme"] !== "dark") throw new Error("toggle " + attrs["data-theme"]);
if (store["ibkr-theme"] !== "dark") throw new Error("toggle save");
if (btn.attrs["aria-label"] !== "切换到日间模式") throw new Error("label after");
if (api.applyTheme("nope") !== "dark") throw new Error("invalid");
delete store["ibkr-theme"];
delete store["ibkr-fills-theme"];
if (api.readTheme() !== "dark") throw new Error("default");
const src = require("fs").readFileSync(process.argv[1], "utf8");
if (src.indexOf("location.reload") !== -1) throw new Error("reload");
console.log("ok");
"""
    theme = STATIC / "theme.js"
    proc = subprocess.run([node, "-e", script, str(theme)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout
