"""Wave 3 单一壳层大合并（L1）与双通道反馈/顶栏统一（L5）回归测试。"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.web.app import create_app

WEB = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"
STATIC = WEB / "static"


def _run_node(script: str, *files: str) -> str:
    node = shutil.which("node")
    assert node, "需要 node"
    args = [node, "-e", script] + [str(STATIC / f) for f in files]
    proc = subprocess.run(args, capture_output=True, text=True)
    assert proc.returncode == 0, f"node failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    return proc.stdout


def test_wave3_daily_report_json_api(engine):
    engine.store.save_daily_report("2026-12-08", "# 12-08 收盘日报\n- 净值稳健增长")
    client = TestClient(create_app(engine))
    r_list = client.get("/api/reports")
    assert r_list.status_code == 200
    assert any(x.get("day_et") == "2026-12-08" for x in r_list.json().get("reports", []))

    r_ok = client.get("/api/reports/daily/2026-12-08")
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["ok"] is True
    assert body["day_et"] == "2026-12-08"
    assert "净值稳健增长" in body["markdown"]

    r_miss = client.get("/api/reports/daily/2099-01-01")
    assert r_miss.status_code == 404
    assert r_miss.json()["ok"] is False


def test_wave3_screener_keeps_list_nav_active_and_preserves_group():
    nav_src = (STATIC / "desk-nav.js").read_text(encoding="utf-8")
    assert 'if (nav === "list") on = list || screener || !!sym;' in nav_src
    assert 'viewKey !== "screener"' in nav_src
    grid_src = (STATIC / "desk-grid.js").read_text(encoding="utf-8")
    assert 'class="dui-seg scr-vseg"' in grid_src


def test_wave3_system_tabs_daily_reader_and_report_link_interception():
    out = _run_node(
        r"""
const fs = require("fs");
const vm = require("vm");
const nodes = {};
const docListeners = {};
function makeEl(id, tag) {
  const attrs = {};
  const cls = new Set();
  const children = [];
  const el = {
    id: id || "", tagName: tag || "DIV", _inner: "", children, attrs,
    get firstChild() { return children[0] || null; },
    get innerHTML() { return this._inner; },
    set innerHTML(v) { this._inner = String(v); },
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; },
    insertBefore(ch, ref) { children.unshift(ch); ch.parentNode = el; return ch; },
    appendChild(ch) { children.push(ch); ch.parentNode = el; return ch; },
    querySelector(sel) {
      if (sel === ".desk-sys-tabs") return children.find((c) => c.className === "desk-sys-tabs") || null;
      return null;
    },
    classList: {
      add(...a) { a.forEach((x) => cls.add(x)); },
      contains(x) { return cls.has(x); },
    },
  };
  if (id) nodes[id] = el;
  return el;
}
["page-status", "page-risk", "page-pacing", "page-help"].forEach((id) => makeEl(id, "SECTION"));

const loc = { hash: "#returns?tab=daily&day=2026-12-08" };
const win = {
  location: loc,
  history: { replaceState() {} },
  document: {
    readyState: "complete",
    getElementById(id) { return nodes[id] || null; },
    createElement(tag) { return makeEl("", tag.toUpperCase()); },
    addEventListener(n, fn) { (docListeners[n] = docListeners[n] || []).push(fn); },
  },
  fetch(url) {
    if (url === "/api/reports") {
      return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, reports: [{ day_et: "2026-12-08", created_at: "2026-12-08T21:05:00Z" }] }) });
    }
    if (url.indexOf("/api/reports/daily/2026-12-08") === 0) {
      return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, day_et: "2026-12-08", markdown: "# 12-08 日报\n- 净值创新高" }) });
    }
    return Promise.resolve({ ok: false, json: () => Promise.resolve({ ok: false }) });
  },
};
win.window = win;
vm.createContext(win);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), win);

// 1) 4 个系统页均已幂等注入统一页签栏
["page-status", "page-risk", "page-pacing", "page-help"].forEach((id) => {
  const bar = nodes[id].querySelector(".desk-sys-tabs");
  if (!bar || bar.innerHTML.indexOf("#risk") < 0 || bar.innerHTML.indexOf("#returns?tab=daily") < 0) {
    throw new Error("missing unified system tabs on " + id);
  }
});

// 2) 每日日报异步加载后，重绘直接输出缓存正文
let repaints = 0;
win.DeskSystemHub.renderDailyReportsTab(() => { repaints += 1; });
setTimeout(() => {
  const html = win.DeskSystemHub.renderDailyReportsTab(() => {});
  if (html.indexOf("12-08 日报") < 0 || html.indexOf("净值创新高") < 0) {
    throw new Error("daily report markdown did not render from cache: " + html);
  }
  // 3) 左键普通点击 /reports/2026-12-07 拦截为 SPA hash；metaKey=true 不拦截
  let prev1 = false;
  const linkA = {
    getAttribute(k) { return k === "href" ? "/reports/2026-12-07" : null; },
    closest() { return null; },
  };
  (docListeners.click || []).forEach((fn) => fn({
    button: 0, metaKey: false, ctrlKey: false, shiftKey: false, altKey: false, defaultPrevented: false,
    preventDefault() { prev1 = true; },
    target: { closest(sel) { return sel === "a[href]" ? linkA : null; } },
  }));
  if (!prev1 || loc.hash !== "returns?tab=daily&day=2026-12-07") {
    throw new Error("plain left click on /reports/day was not intercepted: " + loc.hash);
  }
  let prev2 = false;
  (docListeners.click || []).forEach((fn) => fn({
    button: 0, metaKey: true, ctrlKey: false, shiftKey: false, altKey: false, defaultPrevented: false,
    preventDefault() { prev2 = true; },
    target: { closest(sel) { return sel === "a[href]" ? linkA : null; } },
  }));
  if (prev2) throw new Error("meta+click should not be intercepted");
  console.log("SYSTEM_AND_DAILY_OK");
}, 20);
""",
        "status-audit.js",
    )
    assert "SYSTEM_AND_DAILY_OK" in out


def test_wave3_news_filters_keyboard_and_zero_innerhtml():
    news_src = (STATIC / "news.js").read_text(encoding="utf-8")
    assert "innerHTML" not in news_src
    assert "Finnhub" not in news_src and "RSS" not in news_src and "买卖" not in news_src
    out = _run_node(
        r"""
const fs = require("fs");
const vm = require("vm");
const byId = {};
function makeEl(tag, id) {
  const attrs = {};
  const cls = new Set();
  const children = [];
  const listeners = {};
  const el = {
    tagName: (tag || "DIV").toUpperCase(),
    id: id || "",
    className: "",
    textContent: "",
    value: "",
    hidden: false,
    children,
    attrs,
    listeners,
    get firstChild() { return children[0] || null; },
    get nextElementSibling() {
      if (!el.parentNode) return null;
      const idx = el.parentNode.children.indexOf(el);
      return idx >= 0 ? (el.parentNode.children[idx + 1] || null) : null;
    },
    appendChild(ch) { children.push(ch); ch.parentNode = el; if (ch.id) byId[ch.id] = ch; return ch; },
    insertBefore(ch, ref) {
      const i = children.indexOf(ref);
      if (i >= 0) children.splice(i, 0, ch); else children.push(ch);
      ch.parentNode = el;
      if (ch.id) byId[ch.id] = ch;
      return ch;
    },
    removeChild(ch) { const i = children.indexOf(ch); if (i >= 0) children.splice(i, 1); },
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; },
    addEventListener(n, fn) { (listeners[n] = listeners[n] || []).push(fn); },
    focus() { el._focused = true; },
    closest(sel) {
      if (sel === "tr.news-row") return el.className.indexOf("news-row") >= 0 ? el : null;
      if (sel === "[data-news-bucket]") return Object.prototype.hasOwnProperty.call(attrs, "data-news-bucket") ? el : null;
      return null;
    },
    querySelector(sel) {
      if (sel === ".list-head") return listHead;
      return null;
    },
    querySelectorAll(sel) {
      if (sel === "tr.news-row") return children.filter((c) => String(c.className || "").indexOf("news-row") >= 0);
      if (sel === "[data-news-bucket]") return children.filter((c) => Object.prototype.hasOwnProperty.call(c.attrs, "data-news-bucket"));
      return [];
    },
    classList: {
      contains(x) { return String(el.className || "").split(/\s+/).includes(x); },
      toggle(x, f) {
        const set = new Set(String(el.className || "").split(/\s+/).filter(Boolean));
        if (f) set.add(x); else set.delete(x);
        el.className = Array.from(set).join(" ");
      },
    },
  };
  if (id) byId[id] = el;
  return el;
}
const pageNews = makeEl("SECTION", "page-news");
const listHead = makeEl("DIV", "");
const refreshBtn = makeEl("BUTTON", "news-refresh");
listHead.appendChild(refreshBtn);
pageNews.appendChild(listHead);
const newsBody = makeEl("TBODY", "news-body");

const win = {
  document: {
    getElementById(id) { return byId[id] || null; },
    createElement(tag) { return makeEl(tag, ""); },
    createTextNode(t) { return { nodeType: 3, textContent: t }; },
  },
  fetch() {
    return Promise.resolve({
      status: 200,
      json: () => Promise.resolve({
        ok: true,
        items: [
          { id: "1", title_zh: "英伟达财报超预期", summary_zh: "摘要一", buckets: ["position"], analysis: { important: true, conclusion: "利好" } },
          { id: "2", title_zh: "苹果新品发布", summary_zh: "摘要二", buckets: ["watch"], analysis: { important: false } },
        ],
      }),
    });
  },
};
win.window = win;
vm.createContext(win);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), win);

if (!byId["news-filters"] || !byId["news-q"]) throw new Error("news toolbar controls not mounted");
win.NewsPage.onPage("news");
setTimeout(() => {
  const rows = newsBody.querySelectorAll("tr.news-row");
  if (rows.length !== 2) throw new Error("expected 2 news rows, got " + rows.length);
  // ArrowDown 跳过 detail 行并聚焦第 2 条新闻行
  (newsBody.listeners.keydown || []).forEach((fn) => fn({ key: "ArrowDown", target: rows[0], preventDefault() {} }));
  if (!rows[1]._focused) throw new Error("ArrowDown did not focus second news row");
  // 点击「持仓」过滤胶囊，仅剩 1 条
  const posBtn = byId["news-filters"].querySelectorAll("[data-news-bucket]").find((b) => b.getAttribute("data-news-bucket") === "position");
  (byId["news-filters"].listeners.click || []).forEach((fn) => fn({ target: posBtn }));
  const filteredRows = newsBody.querySelectorAll("tr.news-row");
  if (filteredRows.length !== 1) throw new Error("position bucket filter failed, got " + filteredRows.length);
  console.log("NEWS_WAVE3_OK");
}, 20);
""",
        "news.js",
    )
    assert "NEWS_WAVE3_OK" in out


def test_wave3_toast_stream_topbar_css_and_ledger_ratchet():
    css = (STATIC / "desk.css").read_text(encoding="utf-8")
    toast_block = css.split(".dc-toast {", 1)[1].split("}", 1)[0]
    assert "top: 36px;" in toast_block and "bottom: auto;" in toast_block
    stream_block = css.split(".desk-body #stream-status {", 1)[1].split("}", 1)[0]
    assert "right: auto;" in stream_block and "top: auto;" in stream_block
    assert ".desk-body .top-tools .theme-toggle,\n.desk-body .top-tools .fill-notices-bell" in css
    assert len((STATIC / "ledger.js").read_text(encoding="utf-8").splitlines()) < 1230
    follow_src = (STATIC / "desk-follow.js").read_text(encoding="utf-8")
    assert 'window.DeskCore.toast(msg, "error")' in follow_src


def test_top_clocks_and_notices_panel_switches():
    tpl = (STATIC.parent / "templates" / "fill_notices.html").read_text(encoding="utf-8")
    before_panel, panel_part = tpl.split('id="fill-notices-panel"', 1)
    assert 'id="top-clocks"' in before_panel
    assert 'id="news-popup-toggle"' not in before_panel
    assert 'id="news-voice-toggle"' not in before_panel
    assert 'id="news-popup-toggle"' in panel_part
    assert 'id="news-voice-toggle"' in panel_part
    out = _run_node(
        """
const els = {};
function mk(id) {
  els[id] = {
    id, innerHTML: "", textContent: "", attrs: {},
    getAttribute(k) { return this.attrs[k] == null ? null : this.attrs[k]; },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    querySelector() { return null; }
  };
  return els[id];
}
mk("desk-status").setAttribute("data-connected", "1");
mk("top-clocks");
global.window = global;
global.document = {
  hidden: false,
  getElementById(id) { return els[id] || null; },
  querySelector() { return null; },
  querySelectorAll() { return []; },
};
global.__DESK_TEST = true;
require(process.argv[1]);
window.DeskPicksData.renderStatus();
const topHtml = els["top-clocks"].innerHTML;
const botHtml = els["desk-status"].innerHTML;
if (!topHtml.includes('tc-pill is-us') || !topHtml.includes('美东')) throw new Error("missing US clock pill: " + topHtml);
if (!topHtml.includes('tc-pill is-hk') || !topHtml.includes('香港')) throw new Error("missing HK clock pill: " + topHtml);
if (botHtml.includes('美东') || botHtml.includes('香港')) throw new Error("duplicate clocks in statusbar: " + botHtml);
console.log("TOP_CLOCKS_OK");
""",
        "desk-picks-data.js",
    )
    assert "TOP_CLOCKS_OK" in out
