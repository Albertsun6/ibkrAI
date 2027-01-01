"""前端交互稳定与零抖动回归门禁（遵循五大原则）：
1. DOM 节点稳定与悬停冻序（mousedown/mouseup 期间原节点存活、悬停冻序、pointerdown 延后结构性重排）
2. 0ms 本地反馈与网络/布局解耦（已展开详情 0ms 切换且无串标、折叠态保双击窗、盘前 open==null 加 TTL）
3. 首屏与实时态秩序同源（隐藏列按全量 catalog 排序、次级键、期权键规范化与旧手排序兼容、配置去重、HTTP 快照不回退 WS）
4. 共享总线单次 ingest 与单帧单绘（共享批次保留 flashes/bboChanged、单条 tick 最多绘共享详情 1 次、消除三连表体重绘）
5. 异步请求有序性与全站审计（期权链离页防回写、筛选器保焦点、个股表头/交易栏防吞点、追溯/归档/账本防倒序、关注/消息去重）
"""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "ibkr_engine" / "web" / "static"
HTML = (ROOT / "src" / "ibkr_engine" / "web" / "templates" / "dashboard.html").read_text(encoding="utf-8")


_DOM_HARNESS = r"""
const fs = require("fs");
const vm = require("vm");
const path = require("path");
const assert = require("assert");

function createDomEnv() {
  let doc = null;
  const byId = {};
  const winListeners = {};
  const docListeners = {};
  const VOID_TAGS = new Set(["INPUT", "IMG", "BR", "HR", "META", "LINK"]);
  function decodeAttr(s) {
    return String(s || "")
      .replace(/&quot;/g, '"')
      .replace(/&#39;/g, "'")
      .replace(/&lt;/g, "<")
      .replace(/&gt;/g, ">")
      .replace(/&amp;/g, "&");
  }
  function encodeAttr(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/"/g, "&quot;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  class TextNode {
    constructor(text) {
      this.nodeType = 3;
      this._value = String(text == null ? "" : text);
      this.parentNode = null;
      this.ownerDocument = null;
    }
    get nodeValue() { return this._value; }
    set nodeValue(v) { this._value = String(v == null ? "" : v); }
    get textContent() { return this._value; }
    set textContent(v) { this._value = String(v == null ? "" : v); }
    get isConnected() {
      let cur = this.parentNode;
      while (cur) {
        if (cur._isRootDoc) return true;
        cur = cur.parentNode;
      }
      return false;
    }
  }

  function makeClassList(el) {
    const sync = (arr) => { el._attrs["class"] = arr.join(" "); if (!arr.length) delete el._attrs["class"]; };
    const tokens = () => String(el._attrs["class"] || "").trim().split(/\s+/).filter(Boolean);
    return {
      add(...items) {
        const arr = tokens();
        items.forEach((c) => { if (c && arr.indexOf(c) < 0) arr.push(c); });
        sync(arr);
      },
      remove(...items) {
        const drop = new Set(items);
        sync(tokens().filter((c) => !drop.has(c)));
      },
      contains(c) { return tokens().indexOf(c) >= 0; },
      toggle(c, force) {
        const has = this.contains(c);
        const on = force === undefined ? !has : !!force;
        if (on) this.add(c); else this.remove(c);
        return on;
      }
    };
  }

  function matchSingleSelector(el, sel) {
    if (!el || el.nodeType !== 1) return false;
    let rest = sel.trim();
    if (!rest) return false;
    let tagPart = "";
    const tm = rest.match(/^([a-zA-Z0-9_-]+)/);
    if (tm) { tagPart = tm[1].toUpperCase(); rest = rest.slice(tm[0].length); }
    if (tagPart && el.tagName !== tagPart) return false;
    while (rest.length) {
      if (rest[0] === "#") {
        const m = rest.match(/^#([a-zA-Z0-9_-]+)/);
        if (!m || el.id !== m[1]) return false;
        rest = rest.slice(m[0].length);
      } else if (rest[0] === ".") {
        const m = rest.match(/^\.([a-zA-Z0-9_-]+)/);
        if (!m || !el.classList.contains(m[1])) return false;
        rest = rest.slice(m[0].length);
      } else if (rest[0] === "[") {
        const m = rest.match(/^\[([^\]=]+)(?:=(?:"([^"]*)"|'([^']*)'|([^\]]*)))?\]/);
        if (!m) return false;
        const k = m[1].trim();
        if (!el.hasAttribute(k)) return false;
        const val = m[2] !== undefined ? m[2] : (m[3] !== undefined ? m[3] : m[4]);
        if (val !== undefined && el.getAttribute(k) !== val) return false;
        rest = rest.slice(m[0].length);
      } else if (rest.startsWith(":not(")) {
        const end = rest.indexOf(")");
        if (end < 0) return false;
        const inner = rest.slice(5, end);
        if (matchSingleSelector(el, inner)) return false;
        rest = rest.slice(end + 1);
      } else {
        return false;
      }
    }
    return true;
  }

  function matchSelector(el, selectorList) {
    return String(selectorList || "").split(",").some((part) => {
      const tokens = part.trim().split(/\s+/).filter(Boolean);
      if (!tokens.length) return false;
      if (!matchSingleSelector(el, tokens[tokens.length - 1])) return false;
      let cur = el.parentNode;
      for (let i = tokens.length - 2; i >= 0; i--) {
        while (cur && cur.nodeType === 1 && !matchSingleSelector(cur, tokens[i])) cur = cur.parentNode;
        if (!cur || cur.nodeType !== 1) return false;
        cur = cur.parentNode;
      }
      return true;
    });
  }

  class ElementNode {
    constructor(tagName, id = "") {
      this.nodeType = 1;
      this.tagName = String(tagName || "DIV").toUpperCase();
      this._attrs = {};
      if (id) this._attrs.id = id;
      this.childNodes = [];
      this.parentNode = null;
      this.style = {};
      this.listeners = {};
      this.value = "";
      this.checked = false;
      this.disabled = false;
      this.hidden = false;
      this.offsetWidth = 120;
      this.offsetHeight = 28;
      this.clientWidth = 800;
      this.clientHeight = 500;
      this.scrollTop = 0;
      this.scrollLeft = 0;
      this.dataset = {};
      this.classList = makeClassList(this);
      this.ownerDocument = doc;
      if (this.tagName === "TEMPLATE") {
        this.content = new ElementNode("#FRAGMENT");
        this.content.ownerDocument = doc;
      }
    }
    get id() { return this._attrs.id || ""; }
    set id(v) { if (v) { this._attrs.id = String(v); byId[v] = this; } else delete this._attrs.id; }
    get className() { return this._attrs["class"] || ""; }
    set className(v) {
      const s = String(v || "").trim();
      if (s) this._attrs["class"] = s; else delete this._attrs["class"];
    }
    get attributes() {
      return Object.keys(this._attrs).map((name) => ({ name, value: this._attrs[name] }));
    }
    get children() { return this.childNodes.filter((n) => n.nodeType === 1); }
    get firstChild() { return this.childNodes[0] || null; }
    get firstElementChild() { return this.children[0] || null; }
    get nextSibling() {
      if (!this.parentNode) return null;
      const list = this.parentNode.childNodes;
      const idx = list.indexOf(this);
      return idx >= 0 && idx + 1 < list.length ? list[idx + 1] : null;
    }
    get isConnected() {
      if (this._isRootDoc) return true;
      let cur = this.parentNode;
      while (cur) {
        if (cur._isRootDoc) return true;
        cur = cur.parentNode;
      }
      return false;
    }
    getAttribute(k) {
      if (k === "hidden") return this.hidden ? "" : null;
      return Object.prototype.hasOwnProperty.call(this._attrs, k) ? this._attrs[k] : null;
    }
    setAttribute(k, v) {
      const val = String(v == null ? "" : v);
      this._attrs[k] = val;
      if (k === "id") byId[val] = this;
      if (k === "hidden") this.hidden = true;
      if (k.startsWith("data-")) {
        const camel = k.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase());
        this.dataset[camel] = val;
      }
    }
    hasAttribute(k) {
      if (k === "hidden") return !!this.hidden;
      return Object.prototype.hasOwnProperty.call(this._attrs, k);
    }
    removeAttribute(k) {
      delete this._attrs[k];
      if (k === "hidden") this.hidden = false;
      if (k.startsWith("data-")) {
        const camel = k.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase());
        delete this.dataset[camel];
      }
    }
    appendChild(child) {
      if (!child) return child;
      if (child.tagName === "#FRAGMENT") {
        while (child.childNodes.length) this.appendChild(child.childNodes[0]);
        return child;
      }
      if (child.parentNode) child.parentNode.removeChild(child);
      child.parentNode = this;
      child.ownerDocument = doc;
      this.childNodes.push(child);
      return child;
    }
    insertBefore(child, ref) {
      if (!ref) return this.appendChild(child);
      if (child.parentNode) child.parentNode.removeChild(child);
      const idx = this.childNodes.indexOf(ref);
      if (idx < 0) return this.appendChild(child);
      child.parentNode = this;
      child.ownerDocument = doc;
      this.childNodes.splice(idx, 0, child);
      return child;
    }
    removeChild(child) {
      const idx = this.childNodes.indexOf(child);
      if (idx >= 0) {
        this.childNodes.splice(idx, 1);
        child.parentNode = null;
      }
      return child;
    }
    replaceChild(nextNode, oldNode) {
      const idx = this.childNodes.indexOf(oldNode);
      if (idx >= 0) {
        if (nextNode.parentNode) nextNode.parentNode.removeChild(nextNode);
        oldNode.parentNode = null;
        nextNode.parentNode = this;
        nextNode.ownerDocument = doc;
        this.childNodes.splice(idx, 1, nextNode);
      }
      return oldNode;
    }
    remove() {
      if (this.parentNode) this.parentNode.removeChild(this);
    }
    get textContent() {
      return this.childNodes.map((n) => n.textContent).join("");
    }
    set textContent(v) {
      while (this.childNodes.length) {
        const c = this.childNodes.pop();
        c.parentNode = null;
      }
      const txt = String(v == null ? "" : v);
      if (txt !== "") this.appendChild(new TextNode(txt));
    }
    get innerHTML() {
      return this.childNodes.map((n) => {
        if (n.nodeType === 3) return n._value;
        const attrs = Object.keys(n._attrs).map((k) => " " + k + '="' + encodeAttr(n._attrs[k]) + '"').join("");
        const tag = n.tagName.toLowerCase();
        if (VOID_TAGS.has(n.tagName)) return "<" + tag + attrs + ">";
        return "<" + tag + attrs + ">" + n.innerHTML + "</" + tag + ">";
      }).join("");
    }
    set innerHTML(raw) {
      this._innerWriteCount = (this._innerWriteCount || 0) + 1;
      const target = this.tagName === "TEMPLATE" ? this.content : this;
      while (target.childNodes.length) {
        const old = target.childNodes.pop();
        old.parentNode = null;
      }
      const html = String(raw == null ? "" : raw);
      if (!html) return;
      const stack = [target];
      const tokRe = /(<\/?[a-zA-Z0-9_-]+(?:\s+[^<>]*?)?>)|([^<]+)/g;
      let m;
      while ((m = tokRe.exec(html)) !== null) {
        if (m[2] !== undefined) {
          stack[stack.length - 1].appendChild(new TextNode(decodeAttr(m[2])));
          continue;
        }
        const tagToken = m[1];
        if (tagToken.startsWith("</")) {
          const closeName = tagToken.slice(2, -1).trim().toUpperCase();
          for (let s = stack.length - 1; s >= 1; s--) {
            if (stack[s].tagName === closeName) { stack.length = s; break; }
          }
          continue;
        }
        const selfClose = tagToken.endsWith("/>");
        const inner = tagToken.slice(1, selfClose ? -2 : -1).trim();
        const spaceIdx = inner.search(/\s/);
        const tagName = (spaceIdx < 0 ? inner : inner.slice(0, spaceIdx)).toUpperCase();
        const attrText = spaceIdx < 0 ? "" : inner.slice(spaceIdx + 1);
        const node = new ElementNode(tagName);
        const attrRe = /([a-zA-Z0-9_:-]+)(?:=(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?/g;
        let am;
        while ((am = attrRe.exec(attrText)) !== null) {
          const ak = am[1];
          const av = am[2] !== undefined ? decodeAttr(am[2]) : (am[3] !== undefined ? decodeAttr(am[3]) : (am[4] !== undefined ? decodeAttr(am[4]) : ""));
          if (ak === "checked") node.checked = true;
          if (ak === "disabled") node.disabled = true;
          if (ak === "hidden") node.hidden = true;
          if (ak === "value") node.value = av;
          node.setAttribute(ak, av);
        }
        stack[stack.length - 1].appendChild(node);
        if (!selfClose && !VOID_TAGS.has(tagName)) stack.push(node);
      }
    }
    set outerHTML(raw) {
      if (!this.parentNode) return;
      const tmp = new ElementNode("DIV");
      tmp.innerHTML = raw;
      const next = tmp.children[0];
      if (next) this.parentNode.replaceChild(next, this);
    }
    insertAdjacentHTML(pos, raw) {
      const tmp = new ElementNode("DIV");
      tmp.innerHTML = raw;
      if (pos === "beforeend") {
        while (tmp.childNodes.length) this.appendChild(tmp.childNodes[0]);
      }
    }
    querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
    querySelectorAll(sel) {
      const out = [];
      const walk = (node) => {
        for (const ch of node.children) {
          if (matchSelector(ch, sel)) out.push(ch);
          walk(ch);
        }
      };
      walk(this);
      return out;
    }
    closest(sel) {
      let cur = this;
      while (cur && cur.nodeType === 1) {
        if (matchSelector(cur, sel)) return cur;
        cur = cur.parentNode;
      }
      return null;
    }
    contains(other) {
      let cur = other;
      while (cur) {
        if (cur === this) return true;
        cur = cur.parentNode;
      }
      return false;
    }
    matches(sel) { return matchSelector(this, sel); }
    focus() { doc.activeElement = this; }
    addEventListener(t, fn) { (this.listeners[t] = this.listeners[t] || []).push(fn); }
    removeEventListener(t, fn) { if (this.listeners[t]) this.listeners[t] = this.listeners[t].filter((f) => f !== fn); }
    getBoundingClientRect() { return { left: 0, right: 600, top: 0, bottom: 30, width: 600, height: 30 }; }
    click() { dispatchEvent(this, { type: "click" }); }
  }

  doc = {
    readyState: "complete",
    hidden: false,
    activeElement: null,
    documentElement: null,
    body: null,
    createElement(tag) { return new ElementNode(tag); },
    getElementById(id) {
      if (byId[id] && byId[id].isConnected) return byId[id];
      return docEl.querySelector("#" + id) || byId[id] || null;
    },
    querySelector(sel) { return docEl.querySelector(sel); },
    querySelectorAll(sel) { return docEl.querySelectorAll(sel); },
    addEventListener(t, fn, cap) { (docListeners[t] = docListeners[t] || []).push({ fn, cap: !!cap }); },
    removeEventListener(t, fn) { if (docListeners[t]) docListeners[t] = docListeners[t].filter((x) => x.fn !== fn); },
  };
  const docEl = new ElementNode("HTML");
  docEl._isRootDoc = true;
  const bodyEl = new ElementNode("BODY");
  docEl.appendChild(bodyEl);
  doc.documentElement = docEl;
  doc.body = bodyEl;

  function dispatchEvent(target, props) {
    const ev = Object.assign({
      target,
      currentTarget: null,
      button: 0,
      detail: 1,
      defaultPrevented: false,
      _stopped: false,
      preventDefault() { this.defaultPrevented = true; },
      stopPropagation() { this._stopped = true; },
      stopImmediatePropagation() { this._stopped = true; }
    }, props || {});
    const chain = [];
    let cur = target;
    while (cur && cur.nodeType === 1) { chain.push(cur); cur = cur.parentNode; }
    // capture on doc
    (docListeners[ev.type] || []).filter((x) => x.cap).forEach((x) => {
      if (!ev._stopped) { ev.currentTarget = doc; x.fn(ev); }
    });
    for (const node of chain) {
      if (ev._stopped) break;
      ev.currentTarget = node;
      (node.listeners[ev.type] || []).slice().forEach((fn) => { if (!ev._stopped) fn(ev); });
    }
    if (!ev._stopped) {
      ev.currentTarget = doc;
      (docListeners[ev.type] || []).filter((x) => !x.cap).forEach((x) => { if (!ev._stopped) x.fn(ev); });
    }
    if (!ev._stopped) {
      ev.currentTarget = win;
      (winListeners[ev.type] || []).slice().forEach((fn) => { if (!ev._stopped) fn(ev); });
    }
    return ev;
  }

  let nowMs = 1000000;
  let timerSeq = 1;
  let timers = [];
  const ls = {};
  let fetchImpl = () => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, rows: [] }) });

  class FakeDate extends Date {
    constructor(...args) {
      if (!args.length) super(nowMs);
      else super(...args);
    }
    static now() { return nowMs; }
  }

  const win = {
    innerWidth: 1440,
    innerHeight: 900,
    location: { hash: "#positions", protocol: "http:", host: "127.0.0.1:8787", pathname: "/" },
    history: { back() {}, forward() {}, replaceState(s, t, url) { if (url) win.location.hash = url.replace(/^#/, ""); } },
    document: doc,
    Date: FakeDate,
    console,
    encodeURIComponent,
    decodeURIComponent,
    isFinite,
    isNaN,
    Number,
    String,
    Array,
    Object,
    JSON,
    Math,
    RegExp,
    Error,
    Promise,
    Set,
    Map,
    Blob: class { constructor(parts) { this._text = parts.join(""); } },
    navigator: { sendBeacon() { return false; } },
    AbortController: class {
      constructor() { this.signal = { aborted: false }; this.aborted = false; }
      abort() { this.aborted = true; this.signal.aborted = true; }
    },
    localStorage: {
      getItem(k) { return Object.prototype.hasOwnProperty.call(ls, k) ? ls[k] : null; },
      setItem(k, v) { ls[k] = String(v); },
      removeItem(k) { delete ls[k]; }
    },
    setTimeout(fn, ms) {
      const id = timerSeq++;
      timers.push({ id, fn, at: nowMs + Math.max(0, Number(ms) || 0), interval: 0, cleared: false });
      return id;
    },
    clearTimeout(id) { timers.forEach((t) => { if (t.id === id) t.cleared = true; }); },
    setInterval(fn, ms) {
      const id = timerSeq++;
      timers.push({ id, fn, at: nowMs + Math.max(1, Number(ms) || 1), interval: Math.max(1, Number(ms) || 1), cleared: false });
      return id;
    },
    clearInterval(id) { timers.forEach((t) => { if (t.id === id) t.cleared = true; }); },
    requestAnimationFrame(fn) { return win.setTimeout(fn, 16); },
    getComputedStyle() { return { getPropertyValue() { return "8"; } }; },
    addEventListener(t, fn) { (winListeners[t] = winListeners[t] || []).push(fn); },
    removeEventListener(t, fn) { if (winListeners[t]) winListeners[t] = winListeners[t].filter((f) => f !== fn); },
    fetch(url, opts) { return fetchImpl(String(url), opts); },
  };
  win.window = win;
  win.globalThis = win;

  function advanceTime(ms) {
    const target = nowMs + ms;
    for (let guard = 0; guard < 200; guard++) {
      const due = timers.filter((t) => !t.cleared && t.at <= target).sort((a, b) => a.at - b.at);
      if (!due.length) break;
      const next = due[0];
      nowMs = next.at;
      if (next.interval > 0) next.at += next.interval;
      else next.cleared = true;
      next.fn();
    }
    nowMs = target;
  }

  function flushMicrotasks() {
    return Promise.resolve().then(() => Promise.resolve()).then(() => Promise.resolve());
  }

  function addEl(parent, tag, id, attrs) {
    const el = new ElementNode(tag, id || "");
    if (attrs) Object.keys(attrs).forEach((k) => el.setAttribute(k, attrs[k]));
    (parent || bodyEl).appendChild(el);
    return el;
  }

  function w3cClick(downTarget, upTarget, betweenFn, opts) {
    const o = opts || {};
    dispatchEvent(downTarget, { type: "pointerdown", pointerType: "mouse", button: 0, detail: o.detail || 1 });
    dispatchEvent(downTarget, { type: "mousedown", button: 0, detail: o.detail || 1 });
    if (betweenFn) betweenFn();
    dispatchEvent(upTarget, { type: "pointerup", pointerType: "mouse", button: 0, detail: o.detail || 1 });
    dispatchEvent(upTarget, { type: "mouseup", button: 0, detail: o.detail || 1 });
    // W3C 规则：mousedown 和 mouseup 目标都必须仍连接在文档上，才派发 click 到最近公共祖先
    if (!downTarget.isConnected || !upTarget.isConnected) return null;
    let common = downTarget;
    while (common && !common.contains(upTarget)) common = common.parentNode;
    if (!common || !common.isConnected) return null;
    return dispatchEvent(common, { type: "click", button: 0, detail: o.detail || 1 });
  }

  return {
    ElementNode, TextNode, doc, bodyEl, win, ls,
    addEl, dispatchEvent, advanceTime, flushMicrotasks, w3cClick,
    setFetch(fn) { fetchImpl = fn; },
    setNow(ms) { nowMs = ms; },
    getTimers() { return timers.filter((t) => !t.cleared); }
  };
}

function mountDeskDom(env, bootData, initialPos) {
  const { addEl, bodyEl } = env;
  addEl(bodyEl, "SCRIPT", "desk-boot").textContent = JSON.stringify(bootData || {
    rows: [
      { symbol: "AAPL", name: "Apple Inc.（苹果）", group: "科技", extra: [] },
      { symbol: "NOK", name: "Nokia Oyj（诺基亚）", group: "科技", extra: [] },
      { symbol: "CRWV", name: "CoreWeave", group: "AI", extra: [] },
      { symbol: "ANT", name: "Anthropic", group: "AI", extra: [] },
      { symbol: "SNDK", name: "SanDisk", group: "存储", extra: [] },
    ],
    groups: ["科技", "AI", "存储"],
    watch: ["AAPL", "NOK"]
  });
  addEl(bodyEl, "SCRIPT", "list-rows-positions").textContent = JSON.stringify(initialPos || []);
  addEl(bodyEl, "SCRIPT", "books-orders").textContent = JSON.stringify([]);
  addEl(bodyEl, "SCRIPT", "books-executions").textContent = JSON.stringify([]);
  addEl(bodyEl, "SCRIPT", "books-pnl-json").textContent = JSON.stringify({ net_liquidation: 150000, daily: 1000, daily_pct: 0.01, unrealized: 500, realized: 0, excess_liquidity: 20000, cushion: 0.5 });

  addEl(bodyEl, "DIV", "top-quick");
  addEl(bodyEl, "DIV", "desk-status");

  const vList = addEl(bodyEl, "SECTION", "vList");
  addEl(vList, "DIV", "desk-tabs");
  const wrap = addEl(vList, "DIV", "desk-tablewrap");
  const dTbl = addEl(wrap, "TABLE", "desk-tbl");
  addEl(dTbl, "THEAD", "desk-th");
  addEl(dTbl, "TBODY", "desk-tb");
  addEl(vList, "DIV", "grid");
  addEl(vList, "DIV", "desk-filter");
  const detailHome = addEl(vList, "DIV", "detail-home");
  const detail = addEl(detailHome, "ASIDE", "detail");
  addEl(detail, "DIV", "desk-detail-head");
  addEl(detail, "DIV", "desk-ticket-slot");
  addEl(detail, "DIV", "desk-detail-facts");
  addEl(detail, "DIV", "desk-dtabs");
  addEl(detail, "DIV", "desk-detail-body");
  addEl(vList, "DIV", "splitD");

  const vStock = addEl(bodyEl, "SECTION", "vStock");
  addEl(vStock, "DIV", "s-head");
  addEl(vStock, "DIV", "s-tabs");
  addEl(vStock, "DIV", "s-pane");
  const sDetail = addEl(vStock, "ASIDE", "s-detail");
  addEl(sDetail, "DIV", "s-detail-facts");
  addEl(sDetail, "DIV", "s-detail-body");
  addEl(vStock, "DIV", "s-split-d");
  addEl(vStock, "DIV", "s-periods");
  addEl(vStock, "DIV", "s-core");
  addEl(vStock, "DIV", "big-chart");
  addEl(vStock, "DIV", "b-panel");

  addEl(bodyEl, "SECTION", "vScreener");
  addEl(bodyEl, "DIV", "scr");

  const vBooks = addEl(bodyEl, "SECTION", "vBooks");
  addEl(vBooks, "DIV", "books-top-slot");
  addEl(vBooks, "DIV", "books-title");
  addEl(vBooks, "DIV", "books-tabs");
  addEl(vBooks, "INPUT", "books-q");
  addEl(vBooks, "BUTTON", "books-cols");
  addEl(vBooks, "BUTTON", "books-csv");
  addEl(vBooks, "BUTTON", "books-side-btn");
  addEl(vBooks, "DIV", "pos-overview");
  const bWrap = addEl(vBooks, "DIV", "books-wrap");
  const bTbl = addEl(bWrap, "TABLE", "books-tbl");
  addEl(bTbl, "THEAD", "books-th");
  addEl(bTbl, "TBODY", "books-tb");
  addEl(vBooks, "DIV", "books-split");
  const bSide = addEl(vBooks, "ASIDE", "books-side");
  bSide.hidden = true;
  const bSlot = addEl(bSide, "DIV", "books-detail-slot");
  bSlot.hidden = true;
}

function loadScripts(env, names) {
  vm.createContext(env.win);
  for (const name of names) {
    const full = path.join(STATIC_DIR, name);
    vm.runInContext(fs.readFileSync(full, "utf8"), env.win, { filename: name });
  }
}
"""


def _run_node(script: str, expected_marker: str) -> None:
    node = shutil.which("node")
    assert node, "需要 node"
    full_script = (
        f"const STATIC_DIR = {repr(str(STATIC))};\n"
        f"{_DOM_HARNESS}\n"
        f"(async () => {{\n{script}\n}})().then(() => process.exit(0)).catch((err) => {{ console.error(err); process.exit(1); }});"
    )
    proc = subprocess.run([node, "-e", full_script], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert expected_marker in proc.stdout, f"Missing marker {expected_marker} in STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"


def test_click_and_dblclick_survive_quote_ticks_in_dom():
    _run_node(r"""
  const env = createDomEnv();
  const pos = [
    { symbol: "SNDK", sec_type: "STK", qty: 600, avg_cost: 97.17, market_price: 93.35, market_value: 56010, unrealized_pnl: -2294, unrealized_pnl_pct: -0.04, daily_pnl: 1512, weight_pct: 0.4, display_name: "闪迪" },
    { symbol: "ANT", sec_type: "STK", qty: 400, avg_cost: 122.18, market_price: 117.39, market_value: 46956, unrealized_pnl: -1916, unrealized_pnl_pct: -0.04, daily_pnl: 684, weight_pct: 0.3, display_name: "安索普" },
    { symbol: "CRWV", sec_type: "STK", qty: 600, avg_cost: 50.87, market_price: 47.55, market_value: 28530, unrealized_pnl: -1993, unrealized_pnl_pct: -0.06, daily_pnl: 1392, weight_pct: 0.2, display_name: "CoreWeave" }
  ];
  mountDeskDom(env, null, pos);
  loadScripts(env, [
    "page-lifecycle.js", "desk-core.js", "desk-table.js", "desk-logos.js",
    "desk-longbridge.js", "desk-detail.js", "desk-picks-data.js", "desk-follow.js",
    "desk-nav.js", "desk-cmd.js", "desk-stock-view.js", "desk-screener-data.js", "desk-books.js", "desk.js"
  ]);

  // 1) 持仓页：mousedown 落在 CRWV 内层 span -> 高频 quotes + snapshot 推送 -> mouseup -> 原节点仍存活且 click 必达
  env.win.location.hash = "#positions";
  env.win.DeskPanel.sync();
  if (!env.doc.getElementById("books-side").hidden) env.win.DeskBooks.toggleDetail();
  assert(env.doc.getElementById("books-side").hidden, "start with drawer closed");
  const crwvTr = env.doc.getElementById("books-tb").querySelector('tr[data-symbol="CRWV"]');
  const crwvSpan = crwvTr.querySelector('.nmc .t');
  assert(crwvTr && crwvSpan, "CRWV row and inner span must exist");
  let clickCount = 0;
  env.doc.getElementById("books-tb").addEventListener("click", () => { clickCount += 1; });

  env.w3cClick(crwvSpan, crwvSpan, () => {
    env.win.DeskBooks.onQuotes({ rows: [{ symbol: "CRWV", last: 48.12, pct: 6.1, chg: 2.89, label: "盘前" }] });
    env.win.DeskBooks.apply({ positions: pos.map((r) => r.symbol === "CRWV" ? Object.assign({}, r, { market_price: 48.12, market_value: 28872 }) : r), pnl: { net_liquidation: 150000 } });
  });
  assert.strictEqual(crwvTr.isConnected, true, "CRWV <tr> destroyed during click");
  assert.strictEqual(crwvSpan.isConnected, true, "CRWV inner <span> destroyed during click");
  assert.strictEqual(clickCount, 1, "click was swallowed during quote/snapshot burst");
  assert(crwvTr.classList.contains("sel"), "selection missing on press");
  env.win.DeskBooks.onQuotes({ rows: [{ symbol: "CRWV", last: 48.17, pct: 6.2 }] });
  env.advanceTime(300);
  assert(crwvTr.classList.contains("sel"), "tick erased selection during double-click window");
  assert.strictEqual(env.doc.getElementById("books-side").hidden, true, "300ms double-click must still be possible");
  env.advanceTime(150);
  assert.strictEqual(env.doc.getElementById("books-side").hidden, false, "clicking CRWV row must open detail drawer");

  // 2) 选股页：两次点击之间注入行情 + snapshot，双击仍必中进入 #stock/NOK 且期间零 /api/stock 请求
  let fetches = [];
  env.setFetch((url) => { fetches.push(url); return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, rows: [] }) }); });
  env.win.location.hash = "#picks";
  env.win.DeskPanel.sync();
  env.win.DeskPanel.syncFollow(["AAPL", "NOK"]);
  const nokTr = env.doc.getElementById("desk-tb").querySelector('tr[data-symbol="NOK"]');
  const nokSpan = nokTr.querySelector(".nmc .t");
  assert(nokTr && nokSpan, "NOK row must exist in picks");
  const beforeFetches = fetches.length;
  env.w3cClick(nokSpan, nokSpan, null, { detail: 1 });
  env.win.DeskPanel.onQuotes({ rows: [{ symbol: "NOK", last: 4.92, pct: 2.1, chg: 0.1 }] });
  env.win.DeskPanel.onSnapshot({ watchlist: { symbols: ["AAPL", "NOK"], rows: [{ symbol: "AAPL", name: "苹果" }, { symbol: "NOK", name: "诺基亚" }] } });
  assert.strictEqual(nokSpan.isConnected, true, "NOK inner span destroyed between dblclick taps");
  assert.strictEqual(env.doc.getElementById("desk-tb").querySelector('tr[data-symbol="NOK"]'), nokTr, "NOK <tr> identity changed between dblclick taps");
  env.advanceTime(300);
  env.w3cClick(nokSpan, nokSpan, null, { detail: 2 });
  env.dispatchEvent(nokSpan, { type: "dblclick", detail: 2 });
  assert.strictEqual(env.win.location.hash, "stock/NOK", "dblclick did not navigate to #stock/NOK");
  const stockHits = fetches.slice(beforeFetches).filter((u) => u.includes("/api/stock/NOK"));
  assert.strictEqual(stockHits.length, 0, "dblclick fired premature /api/stock/NOK inside window");
  console.log("OK_CLICK_AND_DBLCLICK");
""", "OK_CLICK_AND_DBLCLICK")


def test_hover_freezes_reorder_and_pointerdown_defers_structural_patch():
    _run_node(r"""
  const env = createDomEnv();
  const pos = [
    { symbol: "SNDK", sec_type: "STK", qty: 600, avg_cost: 97, market_price: 93, market_value: 56000, unrealized_pnl: -2000, unrealized_pnl_pct: -0.03, daily_pnl: 1000, weight_pct: 0.4, display_name: "闪迪" },
    { symbol: "ANT", sec_type: "STK", qty: 400, avg_cost: 122, market_price: 117, market_value: 46000, unrealized_pnl: -1900, unrealized_pnl_pct: -0.04, daily_pnl: 600, weight_pct: 0.3, display_name: "安索普" },
    { symbol: "CRWV", sec_type: "STK", qty: 600, avg_cost: 50, market_price: 47, market_value: 28000, unrealized_pnl: -1800, unrealized_pnl_pct: -0.06, daily_pnl: 1300, weight_pct: 0.2, display_name: "CoreWeave" }
  ];
  mountDeskDom(env, null, pos);
  loadScripts(env, ["page-lifecycle.js", "desk-core.js", "desk-table.js", "desk-logos.js", "desk-books.js"]);
  env.win.DeskBooks.open("positions");
  const tb = env.doc.getElementById("books-tb");
  const keys = () => Array.from(tb.querySelectorAll("tr[data-row-key]")).map((tr) => tr.getAttribute("data-row-key"));
  assert.deepStrictEqual(keys(), ["STK|SNDK", "STK|ANT", "STK|CRWV"]);

  // 1) 悬停冻序：mouseenter -> CRWV 市值涨超 SNDK -> 数值原地更新，但行序保持不变直到 mouseleave
  env.dispatchEvent(tb, { type: "mouseenter" });
  const upgraded = pos.map((r) => r.symbol === "CRWV" ? Object.assign({}, r, { market_value: 99000, market_price: 165 }) : r);
  env.win.DeskBooks.apply({ positions: upgraded, pnl: { net_liquidation: 180000 } });
  assert.deepStrictEqual(keys(), ["STK|SNDK", "STK|ANT", "STK|CRWV"], "row reordered while mouse hovering");
  assert(tb.querySelector('tr[data-symbol="CRWV"] td[data-k="mv"]').textContent.includes("99,000"), "hovering row mv text not updated in place");

  env.dispatchEvent(tb, { type: "mouseleave" });
  assert.deepStrictEqual(keys(), ["STK|CRWV", "STK|SNDK", "STK|ANT"], "row did not reorder after mouseleave");

  // 2) pointerdown 暂缓结构性新增行，pointerup 后 setTimeout(..., 0) 冲刷，pointercancel/blur 也能释放
  const targetSpan = tb.querySelector('tr[data-symbol="SNDK"] .nmc .t');
  env.dispatchEvent(targetSpan, { type: "pointerdown", pointerType: "mouse", button: 0 });
  const withNvda = upgraded.concat([{ symbol: "NVDA", sec_type: "STK", qty: 10, avg_cost: 100, market_price: 120, market_value: 1200, display_name: "英伟达" }]);
  env.win.DeskBooks.apply({ positions: withNvda, pnl: { net_liquidation: 180000 } });
  assert.strictEqual(tb.querySelector('tr[data-symbol="NVDA"]'), null, "structural insert executed during pointerdown");
  env.dispatchEvent(targetSpan, { type: "pointerup", pointerType: "mouse", button: 0 });
  // 紧随的同步 click 在 pointerup 后立刻发生，不应被同步拆表阻断
  assert.strictEqual(tb.querySelector('tr[data-symbol="NVDA"]'), null, "flush ran synchronously inside pointerup before click");
  env.advanceTime(5);
  assert(tb.querySelector('tr[data-symbol="NVDA"]'), "deferred structural patch did not flush after pointerup macrotask");

  // pointercancel / blur 兜底释放
  env.dispatchEvent(tb.querySelector('tr[data-symbol="ANT"]'), { type: "pointerdown", pointerType: "mouse", button: 0 });
  env.win.DeskBooks.apply({ positions: upgraded, pnl: { net_liquidation: 180000 } });
  assert(tb.querySelector('tr[data-symbol="NVDA"]'), "structural delete executed during pointerdown");
  env.dispatchEvent(env.win, { type: "blur" });
  env.advanceTime(5);
  assert.strictEqual(tb.querySelector('tr[data-symbol="NVDA"]'), null, "blur did not release pointer guard");
  console.log("OK_HOVER_AND_POINTER_GUARD");
""", "OK_HOVER_AND_POINTER_GUARD")


def test_positions_refresh_order_determinism_and_unique_keys():
    _run_node(r"""
  const posSsr = [
    { symbol: "SNDK", sec_type: "STK", qty: 600, avg_cost: 97, market_price: 93, market_value: 56010, display_name: "闪迪" },
    { symbol: "ANT", sec_type: "STK", qty: 400, avg_cost: 122, market_price: 117, market_value: 46956, display_name: "安索普" },
    { symbol: "CRWV", sec_type: "STK", qty: 600, avg_cost: 50, market_price: 47, market_value: 28530, display_name: "CoreWeave" }
  ];
  const posWs = [posSsr[1], posSsr[2], posSsr[0]]; // ANT, CRWV, SNDK (alphabetical)

  // 1) 隐藏 mv 列时，SSR 与 WS 反序输入渲染完全一致（均按 mv DESC：SNDK -> ANT -> CRWV）
  const env = createDomEnv();
  mountDeskDom(env, null, posSsr);
  loadScripts(env, ["page-lifecycle.js", "desk-core.js", "desk-table.js", "desk-logos.js", "desk-books.js", "desk-books-orders.js"]);
  const DB = env.win.DeskBooks;
  const DT = env.win.DeskTable;
  const allHidden = DB.posSchema.columns.filter((c) => c.k !== "symbol" && c.k !== "name").map((c) => c.k);
  DT.setState("positions", { hidden: allHidden }, DB.posSchema);
  DB.open("positions");
  const tb = env.doc.getElementById("books-tb");
  const keys = () => Array.from(tb.querySelectorAll("tr[data-row-key]")).map((tr) => tr.getAttribute("data-row-key"));
  assert.deepStrictEqual(keys(), ["STK|SNDK", "STK|ANT", "STK|CRWV"], "SSR hidden-mv order wrong");

  DB.apply({ positions: posWs, pnl: { net_liquidation: 150000 } });
  assert.deepStrictEqual(keys(), ["STK|SNDK", "STK|ANT", "STK|CRWV"], "WS reversed order jumped when mv hidden!");

  // 2) 手工排序 posRowOrder 含部分已登记项 + 未登记项，正序与反序 WS 到达顺序均一致，且兼容旧期权 strike 键
  env.ls["desk.posRowOrder"] = JSON.stringify(["STK|CRWV", "OPT|AAPL|20261218|10.50|C"]);
  const env2 = createDomEnv();
  Object.assign(env2.ls, env.ls);
  const posWithOptA = [
    posSsr[0], posSsr[1], posSsr[2],
    { symbol: "AAPL", sec_type: "OPT", expiry: "2026-12-18", strike: 10.5, right: "C", qty: 1, avg_cost: 100, market_value: 200 },
  ];
  const posWithOptB = [
    posSsr[2],
    { symbol: "AAPL", sec_type: "OPT", expiry: "20261218", strike: "10.50", right: "C", qty: 1, avg_cost: 100, market_value: 200 },
    posSsr[1], posSsr[0],
  ];
  mountDeskDom(env2, null, posWithOptA);
  loadScripts(env2, ["page-lifecycle.js", "desk-core.js", "desk-table.js", "desk-logos.js", "desk-books.js"]);
  env2.win.DeskBooks.open("positions");
  const keys2 = () => Array.from(env2.doc.getElementById("books-tb").querySelectorAll("tr[data-row-key]")).map((tr) => tr.getAttribute("data-row-key"));
  const firstOrder = keys2();
  assert.strictEqual(firstOrder[0], "STK|CRWV");
  assert.strictEqual(firstOrder[1], "OPT|AAPL|20261218|10.5|C", "legacy 10.50 posRowOrder key not matched canonically");
  env2.win.DeskBooks.apply({ positions: posWithOptB, pnl: { net_liquidation: 150000 } });
  assert.deepStrictEqual(keys2(), firstOrder, "manual mode unregistered rows jumped on WS reverse order");

  // 3) DeskTable.sortRows 等值/空值次级排序确定性
  const col = { k: "mv", sort: (r) => r.mv };
  const rowsA = [{ symbol: "SNDK", mv: 100 }, { symbol: "ANT", mv: 100 }, { symbol: "CRWV", mv: null }];
  const rowsB = [{ symbol: "ANT", mv: 100 }, { symbol: "CRWV", mv: null }, { symbol: "SNDK", mv: 100 }];
  const sA = DT.sortRows(rowsA, col, { key: "mv", dir: -1, mode: "val" }).map((r) => r.symbol);
  const sB = DT.sortRows(rowsB, col, { key: "mv", dir: -1, mode: "val" }).map((r) => r.symbol);
  assert.deepStrictEqual(sA, sB, "sortRows not deterministic on equal/null values");

  // 4) 活动委托多单不撞键 & 历史归档行带 data-symbol / data-row-key
  const orders = [
    { ib_order_id: 101, perm_id: 901, symbol: "CRWV", side: "SELL", order_type: "LMT", qty: 600, limit_price: 55, status: "Submitted" },
    { ib_order_id: 102, perm_id: 902, symbol: "CRWV", side: "SELL", order_type: "STP", qty: 600, stop_price: 40, status: "PreSubmitted" },
  ];
  env.win.DeskBooks.apply({ open_orders: orders, positions: posSsr, pnl: { net_liquidation: 150000 } });
  env.win.DeskBooks.open("orders");
  const ordKeys = Array.from(tb.querySelectorAll("tr[data-row-key]")).map((tr) => tr.getAttribute("data-row-key"));
  assert.strictEqual(ordKeys.length, 2);
  assert.notStrictEqual(ordKeys[0], ordKeys[1], "same-symbol active orders collided on rowKey");
  const archHtml = env.win.DeskOrdersHelper.archiveBodyHtml([{ ib_order_id: 501, perm_id: 801, symbol: "CRWV", side: "BUY", qty: 10, limit_price: 45, status: "Filled" }], "");
  assert(archHtml.includes('data-symbol="CRWV"'), "archive row missing data-symbol");
  assert(archHtml.includes('data-row-key="'), "archive row missing data-row-key");
  console.log("OK_ORDER_DETERMINISM");
""", "OK_ORDER_DETERMINISM")


def test_hydrate_remote_dedup_and_stale_http_snapshot_guard():
    _run_node(r"""
  const env = createDomEnv();
  const pos = [{ symbol: "CRWV", sec_type: "STK", qty: 100, avg_cost: 50, market_price: 47, market_value: 4700, display_name: "CoreWeave" }];
  mountDeskDom(env, null, pos);

  let resolveSnap = null;
  env.setFetch((url) => {
    if (url.includes("/api/desk-tables")) {
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve({
          ok: true,
          tables: {
            positions: { order: [], hidden: ["cost"], widths: {}, preset: "standard", trunc_int: false, group_by: "flat", hide_locked: true }
          }
        })
      });
    }
    if (url.includes("/api/snapshot")) {
      return new Promise((res) => { resolveSnap = res; });
    }
    return Promise.resolve({ ok: true, json: () => Promise.resolve({ rows: [] }) });
  });

  // 预先设置本地与远程一致的配置
  env.ls["desk.tbl:positions"] = JSON.stringify({ order: [], hidden: ["cost"], widths: {}, preset: "standard", trunc_int: false, group_by: "flat", hide_locked: true });
  loadScripts(env, ["page-lifecycle.js", "desk-core.js", "desk-table.js", "desk-logos.js", "desk-books.js"]);
  let emitCount = 0;
  env.win.DeskTable.subscribe("positions", () => { emitCount += 1; });
  await env.flushMicrotasks();
  assert.strictEqual(emitCount, 0, "hydrateRemote emitted even when normalized remote config equaled local");

  // 2) refreshSnapshot 在途时收到更新 WS snapshot，晚到的 HTTP 快照不得覆盖
  env.win.DeskBooks.open("orders");
  await env.flushMicrotasks();
  const newerSnap = { open_orders: [{ ib_order_id: 202, symbol: "SNDK", side: "BUY", qty: 5, limit_price: 90, status: "Submitted" }], positions: pos };
  const staleSnap = { open_orders: [{ ib_order_id: 101, symbol: "OLD", side: "BUY", qty: 1, limit_price: 10, status: "Submitted" }], positions: pos };
  env.win.DeskBooks.apply(newerSnap);
  assert(env.doc.getElementById("books-tb").innerHTML.includes("SNDK"));
  resolveSnap({ ok: true, json: () => Promise.resolve(staleSnap) });
  await env.flushMicrotasks();
  assert(env.doc.getElementById("books-tb").innerHTML.includes("SNDK"), "stale HTTP /api/snapshot overwrote newer WS snapshot");
  assert(!env.doc.getElementById("books-tb").innerHTML.includes("OLD"), "stale HTTP order leaked into DOM");
  console.log("OK_HYDRATE_AND_STALE_SNAP");
""", "OK_HYDRATE_AND_STALE_SNAP")


def test_single_ingest_and_single_paint_per_tick():
    _run_node(r"""
  const env = createDomEnv();
  const pos = [{ symbol: "CRWV", sec_type: "STK", qty: 600, avg_cost: 50.87, market_price: 47.55, market_value: 28530, display_name: "CoreWeave" }];
  mountDeskDom(env, null, pos);
  loadScripts(env, [
    "page-lifecycle.js", "desk-core.js", "desk-table.js", "desk-logos.js",
    "desk-longbridge.js", "desk-detail.js", "desk-picks-data.js", "desk-follow.js",
    "desk-nav.js", "desk-cmd.js", "desk-stock-view.js", "desk-screener-data.js", "desk-books.js", "desk.js"
  ]);

  env.win.location.hash = "#positions";
  env.win.DeskPanel.sync();
  env.advanceTime(300);

  const factsEl = env.doc.getElementById("desk-detail-facts");
  const bodyEl = env.doc.getElementById("desk-detail-body");
  const booksTb = env.doc.getElementById("books-tb");

  const msg1 = { rows: [{ symbol: "CRWV", last: 47.55, pct: 5.13, chg: 2.32, bid: 47.40, ask: 47.55, bid_size: 2500, ask_size: 800, label: "盘前" }] };
  const batch1 = env.win.DeskTable.ingestQuotes(msg1);
  env.win.DeskPanel.onQuotes(msg1, batch1);
  env.win.DeskBooks.onQuotes(msg1, batch1);

  factsEl._innerWriteCount = 0;
  bodyEl._innerWriteCount = 0;
  // 纯价跳（触发 flashes）经过 shared batch：DeskBooks 也必须拿到 flashes，且共享详情每条 tick 至多画 1 次
  const msg2 = { rows: [{ symbol: "CRWV", last: 47.88, pct: 5.86, chg: 2.65, bid: 47.40, ask: 47.55, bid_size: 2500, ask_size: 800, label: "盘前" }] };
  const batch2 = env.win.DeskTable.ingestQuotes(msg2);
  assert.strictEqual(batch2.flashes.length, 1);
  env.win.DeskPanel.onQuotes(msg2, batch2);
  env.win.DeskBooks.onQuotes(msg2, batch2);
  const lastTd = booksTb.querySelector('tr[data-symbol="CRWV"] td[data-k="last"]');
  assert(lastTd && lastTd.classList.contains("td-flash-up"), "DeskBooks missed price flash after shared ingest");
  assert(factsEl._innerWriteCount <= 1, "shared detail facts painted multiple times on single tick: " + factsEl._innerWriteCount);
  assert(bodyEl._innerWriteCount <= 1, "shared detail body painted multiple times on single tick: " + bodyEl._innerWriteCount);

  // 纯 BBO 变化（last 未变）必须设置 bboChanged=true 并刷新共享右侧盘口
  const msg3 = { rows: [{ symbol: "CRWV", last: 47.88, pct: 5.86, chg: 2.65, bid: 47.60, ask: 47.70, bid_size: 1200, ask_size: 900, label: "盘前" }] };
  const batch3 = env.win.DeskTable.ingestQuotes(msg3);
  assert.strictEqual(batch3.bboChanged, true, "BBO-only update must set bboChanged=true");
  env.win.DeskPanel.onQuotes(msg3, batch3);
  env.win.DeskBooks.onQuotes(msg3, batch3);
  assert(bodyEl.innerHTML.includes("47.60"), "BBO-only update did not refresh shared detail BBO");

  // 持仓页收到相同 watchlist 的 snapshot，books-tb 不应重复写入（或 <=1 次在结构未变时保持 0 次全量覆盖）
  const snap = { positions: pos, watchlist: { symbols: ["AAPL", "NOK"], rows: [{ symbol: "AAPL", name: "苹果" }, { symbol: "NOK", name: "诺基亚" }] }, pnl: { net_liquidation: 150000 } };
  env.win.DeskBooks.apply(snap);
  env.win.DeskPanel.onSnapshot(snap);
  const writesBefore = booksTb._innerWriteCount || 0;
  env.win.DeskBooks.apply(snap);
  env.win.DeskPanel.onSnapshot(snap);
  assert.strictEqual(booksTb._innerWriteCount || 0, writesBefore, "unchanged snapshot rewrote #books-tb");
  console.log("OK_SINGLE_INGEST_AND_PAINT");
""", "OK_SINGLE_INGEST_AND_PAINT")


def test_zero_ms_detail_preview_no_cross_contamination_and_premarket_ttl():
    _run_node(r"""
  const env = createDomEnv();
  const fetches = [];
  env.setFetch((url) => {
    fetches.push(url);
    if (url.includes("/api/stock/")) {
      const sym = decodeURIComponent(url.split("/api/stock/")[1].split("?")[0]);
      // 盘前返回 open: null
      return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, symbol: sym, quote: { last: 47.55, open: null, prev_close: 45.23 }, analysis: { valuation: { pe_ttm: 20 } }, company: { rows: [] } }) });
    }
    if (url.includes("/api/picks/metrics")) {
      return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, rows: [{ symbol: "ANT", mcap: 98000000000, pe: 35.5 }, { symbol: "NOK", mcap: 55000000000, pe: 12.3 }] }) });
    }
    return Promise.resolve({ ok: true, json: () => Promise.resolve({ rows: [] }) });
  });

  const pos = [
    { symbol: "CRWV", sec_type: "STK", qty: 1200, avg_cost: 50.87, market_price: 47.55, market_value: 57060, unrealized_pnl: -1993, display_name: "CoreWeave" },
    { symbol: "ANT", sec_type: "STK", qty: 400, avg_cost: 122.18, market_price: 117.39, market_value: 46956, unrealized_pnl: -1916, display_name: "Anthropic" }
  ];
  mountDeskDom(env, null, pos);
  loadScripts(env, [
    "page-lifecycle.js", "desk-core.js", "desk-table.js", "desk-logos.js",
    "desk-longbridge.js", "desk-detail.js", "desk-ui.js", "desk-picks-data.js", "desk-follow.js",
    "desk-nav.js", "desk-cmd.js", "desk-stock-view.js", "desk-screener-data.js", "desk-books.js", "desk.js"
  ]);

  // 1) 持仓页右侧默认展开 CRWV -> 点击 ANT：0ms 本地切详情且清掉 CRWV 盘口 reason/pending，450ms 内零 fetch
  env.win.location.hash = "#positions";
  env.win.DeskPanel.sync();
  env.win.DeskBooks.onQuotes({
    rows: [{ symbol: "CRWV", last: 47.55, pct: 5.13, chg: 2.32 }],
    book: { symbol: "CRWV", available: false, pending: true, reason: "CRWV 盘口等待中", ticks: [] }
  });
  assert(env.doc.getElementById("desk-detail-body").innerHTML.includes("CRWV 盘口等待中"));

  const antCell = env.doc.getElementById("books-tb").querySelector('tr[data-symbol="ANT"] .nmc .t');
  const beforePosClick = fetches.length;
  env.w3cClick(antCell, antCell);
  // 0ms 即时检验
  assert(env.doc.getElementById("books-tb").querySelector('tr[data-symbol="ANT"]').classList.contains("sel"), "0ms .sel highlight missing on ANT");
  assert(env.doc.getElementById("desk-detail-head").innerHTML.includes("ANT"), "0ms detail header did not switch to ANT");
  assert.strictEqual(env.doc.getElementById("desk-ticket-slot").innerHTML, "", "quote tab must not render redundant trade bar");
  assert(!env.doc.getElementById("desk-detail-body").innerHTML.includes("CRWV 盘口等待中"), "CRWV book reason leaked into ANT preview");
  env.advanceTime(449);
  assert.strictEqual(fetches.length, beforePosClick, "positions row click fetched before 450ms window");
  env.advanceTime(1);
  await env.flushMicrotasks();

  // 2) loadMetrics 应刷新持仓共享详情 sharedDetailSym (ANT)
  await env.flushMicrotasks();
  assert(env.doc.getElementById("desk-detail-facts").innerHTML.includes("980.00 亿"), "loadMetrics completion did not refresh sharedDetailSym facts");
  env.win.DeskPanel.onQuotes({ rows: [{ symbol: "ANT", last: 118.00, pct: 1.5 }] });
  assert(env.doc.getElementById("desk-detail-head").innerHTML.includes("118.00"));

  // 3) 选股页右侧已展开 AAPL -> 点击 NOK：0ms 切 .sel 与 #detail 头为 NOK，450ms 内零 fetch，来行情不串标
  env.win.location.hash = "#picks";
  env.win.DeskPanel.sync();
  env.win.DeskPanel.syncFollow(["AAPL", "NOK"]);
  env.advanceTime(500);
  await env.flushMicrotasks();
  const nokSpan = env.doc.getElementById("desk-tb").querySelector('tr[data-symbol="NOK"] .nmc .t');
  const beforePickClick = fetches.length;
  env.w3cClick(nokSpan, nokSpan);
  assert(env.doc.getElementById("desk-tb").querySelector('tr[data-symbol="NOK"]').classList.contains("sel"));
  assert(env.doc.getElementById("desk-detail-head").innerHTML.includes("NOK"), "0ms #detail header did not switch to NOK");
  env.win.DeskPanel.onQuotes({ rows: [{ symbol: "AAPL", last: 230.00, pct: 3.0 }, { symbol: "NOK", last: 5.12, pct: 1.8 }] });
  assert(env.doc.getElementById("desk-detail-head").innerHTML.includes("NOK"), "tick caused detail cross-contamination back to AAPL");
  assert.strictEqual(fetches.length, beforePickClick, "picks click inside 450ms window fired network request");

  // 盘前 open == null 30s TTL：切去 AAPL 再回 NOK，不应重打 /api/stock/NOK
  env.advanceTime(500);
  await env.flushMicrotasks();
  const nokHits1 = fetches.filter((u) => u.includes("/api/stock/NOK")).length;
  assert.strictEqual(nokHits1, 1);
  const aaplSpan = env.doc.getElementById("desk-tb").querySelector('tr[data-symbol="AAPL"] .nmc .t');
  env.w3cClick(aaplSpan, aaplSpan);
  env.advanceTime(500);
  await env.flushMicrotasks();
  env.w3cClick(nokSpan, nokSpan);
  env.advanceTime(500);
  await env.flushMicrotasks();
  const nokHits2 = fetches.filter((u) => u.includes("/api/stock/NOK")).length;
  assert.strictEqual(nokHits2, 1, "premarket open==null caused duplicate /api/stock/NOK within 30s TTL");

  // 4) 选股组切换仅清非持仓报价、保留基本面 metrics；详情 allowLast 覆盖不得保留前日收盘 bar_close/price_date/stale 悬浮提示
  env.win.DeskTable.ingestMetrics({ ANT: { mcap: 98000000000, pe: 35.5 }, AAPL: { mcap: 3000000000000, pe: 30.0 } });
  const prevMetrics = { mcap: 3000000000000, pe: 30.0 };
  const fakeQuotes = { AAPL: { symbol: "AAPL", last: 110, label: "收盘", price_source: "bar_close", price_date: "2026-12-09", stale: true, quote_ts: 100 } };
  const fakeMetrics = { AAPL: prevMetrics };
  env.win.DeskDetail.mergeStockDetailPayload("AAPL", { quote: { last: 115, display_label: "盘中", status: "live", quote_ts: 200 } }, {
    getStockDetails: () => ({}), getQuotes: () => fakeQuotes, getMetrics: () => fakeMetrics, onStockMerged: () => {}
  });
  assert.strictEqual(fakeQuotes.AAPL.last, 115);
  // 成交量变了，成交额要跟着算，不能停在旧数
  const fqAmt = { VOLX: { symbol: "VOLX", last: 50, vol: 1000, amt: 50000, quote_ts: 100 } };
  env.win.DeskDetail.mergeStockDetailPayload("VOLX", { quote: { last: 50, volume: 9000, status: "live", quote_ts: 200 } }, {
    getStockDetails: () => ({}), getQuotes: () => fqAmt, getMetrics: () => ({}), onStockMerged: () => {}
  });
  assert.strictEqual(fqAmt.VOLX.amt, 450000);
  assert.strictEqual(fakeQuotes.AAPL.price_source, "");
  assert.strictEqual(fakeQuotes.AAPL.price_date, undefined);
  assert.strictEqual(fakeQuotes.AAPL.stale, false);
  // 无 display_label 的实时详情 110 覆盖旧“收盘”时必须清空旧收盘 label 与 delayed/frozen 标志；last=null 不得破坏原 110 收盘标记；持仓 5.00 市价兜底允许入场而非变 --
  const fqNoLbl = { MSFT: { symbol: "MSFT", last: 100, label: "收盘", price_source: "bar_close", price_date: "2026-12-09", delayed: true, frozen: true, quote_ts: 100 } };
  env.win.DeskDetail.mergeStockDetailPayload("MSFT", { quote: { last: 110, last_ts: 1796944020, status: "live", quote_ts: 200 } }, {
    getStockDetails: () => ({}), getQuotes: () => fqNoLbl, getMetrics: () => ({}), onStockMerged: () => {}
  });
  assert.strictEqual(fqNoLbl.MSFT.label, "");
  assert.strictEqual(fqNoLbl.MSFT.delayed, false);
  assert.strictEqual(fqNoLbl.MSFT.frozen, false);
  assert(!env.win.DeskTable.cells.quotePriceTip(fqNoLbl.MSFT).includes("官方收盘"));
  const fqNullLast = { NVDA: { symbol: "NVDA", last: 110, label: "收盘", price_source: "bar_close", price_date: "2026-12-09", quote_ts: 100 } };
  env.win.DeskDetail.mergeStockDetailPayload("NVDA", { quote: { last: null, status: "none", quote_ts: 200 } }, {
    getStockDetails: () => ({}), getQuotes: () => fqNullLast, getMetrics: () => ({}), onStockMerged: () => {}
  });
  assert.strictEqual(fqNullLast.NVDA.last, 110);
  assert.strictEqual(fqNullLast.NVDA.label, "收盘");
  assert.strictEqual(fqNullLast.NVDA.price_date, "2026-12-09");
  const fqPos = {};
  env.win.DeskDetail.mergeStockDetailPayload("HLD", { quote: { last: 5.00, status: "none", price_note: "没有行情，显示持仓里 IB 给的市价（约 3 分钟更新）", quote_ts: 50 } }, {
    getStockDetails: () => ({}), getQuotes: () => fqPos, getMetrics: () => ({}), onStockMerged: () => {}
  });
  assert.strictEqual(fqPos.HLD.last, 5.00);
  const fqOff = {};
  env.win.DeskDetail.mergeStockDetailPayload("OFFC", { quote: { last: 110.0, status: "none", stale: true, price_note: "未连接 IB Gateway，显示最近一根日 K 的收盘价（2026-12-10）", quote_ts: 60 } }, {
    getStockDetails: () => ({}), getQuotes: () => fqOff, getMetrics: () => ({}), onStockMerged: () => {}
  });
  assert.strictEqual(fqOff.OFFC.last, 110.0);
  const fqExpiredOnline = { CBRS: { symbol: "CBRS", last: null, price_source: "none", quote_ts: 65 } };
  env.win.DeskDetail.mergeStockDetailPayload("CBRS", { quote: { last: 100.69, status: "none", stale: false, price_note: "没有最新成交价（休市或还没开盘），显示最近一根日 K 的收盘价（2026-12-04）", quote_ts: 70 } }, {
    getStockDetails: () => ({}), getQuotes: () => fqExpiredOnline, getMetrics: () => ({}), onStockMerged: () => {}
  });
  assert.strictEqual(fqExpiredOnline.CBRS.last, null);
  const fqDropLive = { CBRS: { symbol: "CBRS", last: 101.50, label: "盘中", price_source: "session", stale: false, quote_ts: 7200 } };
  env.win.DeskDetail.mergeStockDetailPayload("CBRS", { quote: { last: null, price_source: "none", status: "none", quote_ts: 7300 } }, {
    getStockDetails: () => ({}), getQuotes: () => fqDropLive, getMetrics: () => ({}), onStockMerged: () => {}
  });
  assert.strictEqual(fqDropLive.CBRS.last, null, "newer price_source=none must clear live 101.50 in DeskDetail");
  assert.strictEqual(fqDropLive.CBRS.price_source, "none");
  const fqFirstLoadCbrs = {};
  env.win.DeskDetail.mergeStockDetailPayload("CBRS", { quote: { last: 100.69, status: "none", stale: false, price_note: "没有最新成交价（休市或还没开盘），显示最近一根日 K 的收盘价（2026-12-04）", quote_ts: 70 } }, {
    getStockDetails: () => ({}), getQuotes: () => fqFirstLoadCbrs, getMetrics: () => ({}), onStockMerged: () => {}
  });
  assert.strictEqual(fqFirstLoadCbrs.CBRS.last, undefined, "first-load DeskDetail leaked expired online CBRS 100.69");
  assert.strictEqual(fqFirstLoadCbrs.CBRS.price_source, "none");
  const fqSvCbrs = {};
  const savedDD = env.win.DeskDetail;
  env.win.DeskDetail = null;
  env.win.DeskStockView.applyStockDetailData("CBRS", { quote: { last: 100.69, status: "none", stale: false, price_note: "没有最新成交价（休市或还没开盘），显示最近一根日 K 的收盘价（2026-12-04）", quote_ts: 70 } }, {
    getStockDetails: () => ({}), getQuotes: () => fqSvCbrs, detailModuleCtx: () => ({ onStockMerged: () => {} })
  });
  env.win.DeskDetail = savedDD;
  assert.strictEqual(fqSvCbrs.CBRS.last, undefined, "first-load DeskStockView leaked expired online CBRS 100.69");
  env.win.DeskPanel.syncFollow(["AAPL", "NOK"]);
  env.win.DeskPanel.onQuotes({ rows: [{ symbol: "AAPL", last: 229.0, quote_ts: 300 }, { symbol: "NOK", last: 5.25, quote_ts: 300 }] });
  const metricsHitsBefore = fetches.filter((u) => u.includes("/api/picks/metrics")).length;
  const quoteHitsBefore = fetches.filter((u) => u.includes("/api/picks/quotes")).length;
  env.win.__PANEL_LIVE = { isWsReady: () => true, syncView: () => true };
  const clickTab = (g) => {
    const tabs = env.doc.getElementById("desk-tabs");
    const b = Array.from(tabs.children).find((x) => x.getAttribute("data-g") === g) || env.doc.querySelector("#desk-tabs [data-g]");
    assert(b, "missing group tab " + g);
    b.setAttribute("data-g", g);
    env.w3cClick(b, b);
  };
  clickTab("存储");
  assert.strictEqual(env.win.DeskTable.getQuote("AAPL"), null, "group switch to 存储 did not clear unheld AAPL quote");
  env.win.DeskPanel.onQuotes({ rows: [{ symbol: "AAPL", last: 199.0, quote_ts: 299 }] });
  assert.strictEqual(env.win.DeskTable.getQuote("AAPL"), null, "in-flight older AAPL quote_ts revived cleared quote");
  await env.flushMicrotasks();
  assert(fetches.filter((u) => u.includes("/api/picks/quotes")).length > quoteHitsBefore, "WS-active group switch skipped quote refresh");
  env.win.DeskPanel.onQuotes({ rows: [{ symbol: "AAPL", last: 229.0, quote_ts: 300 }] });
  clickTab("科技");
  env.win.DeskPanel.syncFollow(["AAPL", "NOK"]);
  env.win.DeskPanel.onQuotes({ rows: [{ symbol: "AAPL", last: 230.0, quote_ts: 301 }] });
  const qHits2 = fetches.filter((u) => u.includes("/api/picks/quotes")).length;
  clickTab("关注");
  assert.strictEqual(env.win.DeskTable.getQuote("AAPL").last, 230.0, "shared AAPL lost immediately when switching 科技->关注");
  await env.flushMicrotasks();
  assert(fetches.filter((u) => u.includes("/api/picks/quotes")).length > qHits2, "WS-active shared-symbol group switch skipped forced refresh");
  env.win.__PANEL_LIVE = null;
  env.win.DeskPanel.onQuotes({ rows: [{ symbol: "NOK", last: 5.30, quote_ts: 301 }] });
  const nokPickSpan2 = env.doc.getElementById("desk-tb").querySelector('tr[data-symbol="NOK"] .nmc .t');
  assert(nokPickSpan2, "NOK row missing after group switch back to 关注");
  env.w3cClick(nokPickSpan2, nokPickSpan2);
  env.advanceTime(500);
  await env.flushMicrotasks();
  assert.strictEqual(fetches.filter((u) => u.includes("/api/picks/metrics")).length, metricsHitsBefore, "group switch unexpectedly re-fetched metrics");
  assert(env.doc.getElementById("desk-detail-facts").innerHTML.includes("550"), "group switch cleared fundamental metrics");
  console.log("OK_ZERO_MS_AND_TTL");
""", "OK_ZERO_MS_AND_TTL")


def test_sitewide_audit_races_and_stability():
    _run_node(r"""
  // 1) 期权链：切离期权链后晚到 /api/options/chain 不覆写新页签也不重订 WS；点选原子读属性
  {
    const env = createDomEnv();
    const sInfo = env.addEl(env.bodyEl, "DIV", "s-info");
    const syncFrames = [];
    let resolveChain = null;
    env.win._sTab = "期权链";
    env.win.DeskPanel = { stockSymbol: () => "AAPL" };
    env.win.__PANEL_LIVE = { syncView(x) { syncFrames.push(x.option_chain ? x.option_chain.symbol : null); return true; }, subscribeOptions() {} };
    env.setFetch(() => new Promise((r) => { resolveChain = r; }));
    loadScripts(env, ["desk-core.js", "desk-options.js"]);
    env.win.DeskOptions.renderInto(sInfo, "AAPL");
    env.win._sTab = "财务";
    env.win.DeskOptions.releaseIfOwned();
    sInfo.innerHTML = "财务内容";
    resolveChain({
      json: () => Promise.resolve({
        ok: true, symbol: "AAPL", selected_expiry: "20270115", underlying_last: 220, atm_strike: 220,
        expirations: [{ value: "20270115", label: "01-15" }],
        rows: [{ strike: 220, call: { bid: 3.1, ask: 3.3, mid: 3.2, con_id: 777 }, put: { bid: 2.9, ask: 3.1, mid: 3.0, con_id: 778 } }]
      })
    });
    await env.flushMicrotasks();
    assert.strictEqual(sInfo.innerHTML, "财务内容", "late option chain response overwrote 财务 tab");
    assert.deepStrictEqual(syncFrames, ["AAPL", null], "late option chain response re-subscribed AAPL after release");
  }

  // 2) 筛选器：行情刷新仅更新 #scr-tb 与计数，不销毁聚焦中的筛选 <input>
  {
    const env = createDomEnv();
    mountDeskDom(env, null, []);
    loadScripts(env, ["desk-core.js", "desk-table.js", "desk-logos.js", "desk-grid.js"]);
    let scrState = { source: "picks", sectors: [], cap: ["", ""], pe: ["", ""], dy: ["", ""], adr20: ["", ""], ivr: ["", ""], spread: ["", ""], rs: ["", ""], liq: ["", ""], mine: [], sort: { key: "pct", dir: -1 }, page: 0 };
    const quotes = { AAPL: { last: 220, pct: 1.2 } };
    const ctx = {
      rows: [{ symbol: "AAPL", name: "苹果", group: "科技" }, { symbol: "NOK", name: "诺基亚", group: "科技" }],
      quotes, metrics: {},
      getScrState: () => scrState,
      derived: () => null, fmtNum: (v, d) => Number(v).toFixed(d), fmtPct: (v) => v == null ? "--" : v.toFixed(2) + "%",
      fVol: (v) => String(v), priceTone: (q) => (q.pct || 0) > 0 ? "up" : ""
    };
    env.doc.getElementById("scr")._advOpen = true;
    env.win.DeskGrid.renderScreener(ctx);
    const capInput = env.doc.getElementById("scr").querySelector('input[data-r="cap"][data-i="0"]');
    capInput.focus();
    quotes.AAPL = { last: 225, pct: 3.5 };
    env.win.DeskGrid.renderScreener(ctx, { liveOnly: true });
    assert.strictEqual(env.doc.activeElement, capInput, "screener live quote update stole input focus");
    assert(env.doc.getElementById("scr-tb").innerHTML.includes("225.00"), "screener live quote did not patch #scr-tb");
  }

  // 3) 个股页表头与交易栏：行情与快照刷新不销毁返回/关注/买卖按钮节点
  {
    const env = createDomEnv();
    mountDeskDom(env, null, [{ symbol: "AAPL", sec_type: "STK", qty: 10, avg_cost: 180, unrealized_pnl: 400 }]);
    loadScripts(env, ["page-lifecycle.js", "desk-core.js", "desk-table.js", "desk-logos.js", "desk-longbridge.js", "desk-detail.js", "desk-picks-data.js", "desk-follow.js", "desk-nav.js", "desk-cmd.js", "desk-stock-view.js", "desk-books.js", "desk.js"]);
    env.win.location.hash = "#stock/AAPL";
    env.win.DeskPanel.sync();
    const backBtn = env.doc.getElementById("s-back");
    const starBtn = env.doc.getElementById("s-head").querySelector("[data-follow-toggle]");
    assert(backBtn && starBtn, "stock head buttons missing");
    env.win.DeskPanel.onQuotes({ rows: [{ symbol: "AAPL", last: 221.5, pct: 2.1, chg: 4.5 }] });
    env.win.DeskPanel.onSnapshot({ positions: [{ symbol: "AAPL", sec_type: "STK", qty: 10, avg_cost: 180, unrealized_pnl: 415 }], watchlist: { symbols: ["AAPL", "NOK"], rows: [] } });
    assert.strictEqual(backBtn.isConnected, true, "#s-back destroyed on quote/snapshot");
    assert.strictEqual(starBtn.isConnected, true, "follow toggle button destroyed on quote/snapshot");
  }

  // 4) 订单追溯、归档、账本 A->B 倒序，关注搜索 Esc/blur 保护，消息抽屉去重
  {
    const env = createDomEnv();
    const bSide = env.addEl(env.bodyEl, "ASIDE", "books-side");
    env.addEl(env.bodyEl, "DIV", "books-detail-slot");
    env.addEl(env.bodyEl, "DIV", "books-split");
    const pending = {};
    env.setFetch((url) => new Promise((r) => { pending[url] = r; }));
    loadScripts(env, ["desk-core.js", "desk-books-orders.js"]);
    env.win.DeskOrdersHelper.openOrderHistoryDrawer({ ib_order_id: 101, perm_id: 1, symbol: "AAA" });
    env.win.DeskOrdersHelper.openOrderHistoryDrawer({ ib_order_id: 202, perm_id: 2, symbol: "BBB" });
    pending["/api/orders/history?perm_id=2&ib_order_id=202&draft_id=&symbol=BBB"]({ ok: true, json: () => Promise.resolve({ symbol: "BBB", ib_order_id: 202, timeline: [{ at: "2026-12-08T10:00:00Z", event: "B-event" }] }) });
    await env.flushMicrotasks();
    pending["/api/orders/history?perm_id=1&ib_order_id=101&draft_id=&symbol=AAA"]({ ok: true, json: () => Promise.resolve({ symbol: "AAA", ib_order_id: 101, timeline: [{ at: "2026-12-08T09:00:00Z", event: "A-stale" }] }) });
    await env.flushMicrotasks();
    const hslot = env.doc.getElementById("books-history-slot");
    assert(hslot.innerHTML.includes("BBB") && !hslot.innerHTML.includes("A-stale"), "stale order history A overwrote B");
  }

  // Ledger A->B
  {
    const env = createDomEnv();
    env.win.location.hash = "#returns";
    env.addEl(env.bodyEl, "DIV", "ledger-root");
    const pending = [];
    env.setFetch((url) => new Promise((r) => { pending.push({ url, r }); }));
    loadScripts(env, ["desk-core.js", "ledger.js"]);
    // boot 发出第 1 个请求，切到 fills 发第 2 个请求
    const fillsBtn = env.doc.getElementById("ledger-root");
    env.win.LedgerPage.refresh(); // req 2
    assert(pending.length >= 2);
    pending[1].r({ ok: true, json: () => Promise.resolve({ ok: true, active_trader: "partner", start_date: "2026-12-01", end_date: "2026-12-08", cards: { partner: { net_pnl_usd: 999 } }, fills: [], round_trips: [], positions: [], settlements: [] }) });
    await env.flushMicrotasks();
    pending[0].r({ ok: true, json: () => Promise.resolve({ ok: true, active_trader: "partner", start_date: "2026-12-01", end_date: "2026-12-08", cards: { partner: { net_pnl_usd: -111 } }, fills: [], round_trips: [], positions: [], settlements: [] }) });
    await env.flushMicrotasks();
    assert(!env.doc.getElementById("ledger-root").innerHTML.includes("-111"), "stale ledger response overwrote newer response");
  }

  // Watchlist Esc/blur & inactive skip
  {
    const env = createDomEnv();
    env.addEl(env.bodyEl, "SPAN", "watchlist-count");
    const tbl = env.addEl(env.bodyEl, "TABLE", "watchlist-table");
    const tbody = env.addEl(tbl, "TBODY", "watchlist-body");
    const inp = env.addEl(env.bodyEl, "INPUT", "watchlist-symbol");
    const resBox = env.addEl(env.bodyEl, "DIV", "watchlist-results");
    resBox.hidden = true;
    let resolveSearch = null;
    env.setFetch(() => new Promise((r) => { resolveSearch = r; }));
    loadScripts(env, ["desk-core.js", "watchlist.js"]);
    // inactive page skip DOM write
    env.win.WatchlistPage.apply({ watchlist: { symbols: ["AAPL"], rows: [{ symbol: "AAPL", name: "苹果", last_text: "220.00" }], limit: 30, count: 1 } });
    assert.strictEqual(tbody._innerWriteCount || 0, 0, "inactive watchlist page wrote #watchlist-body DOM");

    // active search then Escape -> late response must not reopen dropdown
    env.win.WatchlistPage.onPage("follow");
    inp.value = "NV";
    env.dispatchEvent(inp, { type: "input" });
    env.advanceTime(350);
    env.dispatchEvent(inp, { type: "keydown", key: "Escape" });
    resolveSearch({ status: 200, json: () => Promise.resolve({ ok: true, rows: [{ symbol: "NVDA", name: "英伟达" }] }) });
    await env.flushMicrotasks();
    assert.strictEqual(resBox.hidden, true, "late search response reopened #watchlist-results after Escape");
  }

  // FillNotices dedup
  {
    const env = createDomEnv();
    const fnRoot = env.addEl(env.bodyEl, "DIV", "fill-notices");
    env.addEl(fnRoot, "DIV", "fill-notices-tabs");
    const fnList = env.addEl(fnRoot, "UL", "fill-notices-list");
    env.addEl(fnRoot, "SPAN", "fill-notices-badge");
    env.addEl(fnRoot, "DIV", "fill-notices-pop");
    env.setFetch(() => Promise.resolve({ ok: true, json: () => Promise.resolve({ notices: [], unread: 0 }) }));
    loadScripts(env, ["desk-core.js", "fill-notices.js"]);
    const msgSnap = { messages: [{ id: 1, kind: "fill", symbol: "CRWV", side_zh: "买入", qty_text: "100", price_text: "47.55", time_hkt: "17:00", read: false }], message_unread: 1 };
    env.win.FillNotices.onSnapshot(msgSnap);
    const w1 = fnList._innerWriteCount || 0;
    env.win.FillNotices.onSnapshot(msgSnap);
    assert.strictEqual(fnList._innerWriteCount || 0, w1, "identical snapshot rewrote #fill-notices-list");
  }

  // 5) 持仓页默认展开详情 & 手动收起后 apply 不弹回 & 订单页保持默认收起；切回选股页对齐关注组首行
  {
    const env = createDomEnv();
    const pos = [
      { symbol: "SNDK", sec_type: "STK", qty: 600, avg_cost: 97.17, market_price: 93.35, market_value: 56010, unrealized_pnl: -2294, unrealized_pnl_pct: -0.04, daily_pnl: 1512, weight_pct: 0.4, display_name: "闪迪" },
      { symbol: "CRWV", sec_type: "STK", qty: 600, avg_cost: 50.87, market_price: 47.55, market_value: 28530, unrealized_pnl: -1993, unrealized_pnl_pct: -0.06, daily_pnl: 1392, weight_pct: 0.2, display_name: "CoreWeave" }
    ];
    mountDeskDom(env, null, []);
    loadScripts(env, [
      "page-lifecycle.js", "desk-core.js", "desk-table.js", "desk-logos.js",
      "desk-longbridge.js", "desk-detail.js", "desk-ui.js", "desk-picks-data.js", "desk-follow.js",
      "desk-nav.js", "desk-cmd.js", "desk-stock-view.js", "desk-screener-data.js", "desk-books.js", "desk.js"
    ]);
    env.win.location.hash = "#positions";
    env.win.DeskPanel.sync();
    assert.strictEqual(env.doc.getElementById("books-side").hidden, true, "empty positions should stay closed until data arrives");
    env.win.DeskBooks.apply({ positions: pos, pnl: { net_liquidation: 150000 } });
    assert.strictEqual(env.doc.getElementById("books-side").hidden, false, "positions should auto-open detail drawer once snapshot arrives");
    assert.strictEqual(env.doc.getElementById("detail").getAttribute("data-sym"), "SNDK", "positions should select first row by default");
    env.win.DeskBooks.toggleDetail();
    assert.strictEqual(env.doc.getElementById("books-side").hidden, true, "manual toggleDetail must close drawer");
    env.win.DeskBooks.apply({ positions: pos, pnl: { net_liquidation: 151000 } });
    assert.strictEqual(env.doc.getElementById("books-side").hidden, true, "snapshot apply must respect manual close");
    env.win.location.hash = "#orders";
    env.win.DeskPanel.sync();
    assert.strictEqual(env.doc.getElementById("books-side").hidden, true, "orders page must keep detail drawer closed by default");

    // 切组选中非关注股 CRWV 后进入 #stock/CRWV，再返回 #picks 时左表切回「关注」，右侧必须对齐「关注」首行而非残留 CRWV
    env.win.location.hash = "#picks";
    env.win.DeskPanel.sync();
    env.win.DeskPanel.syncFollow(["AAPL", "NOK"]);
    const tabsEl = env.doc.getElementById("desk-tabs");
    const aiPill = tabsEl.querySelector('[data-g="AI"]');
    assert(aiPill, "AI group pill must exist");
    env.w3cClick(aiPill, aiPill);
    const crwvCell = env.doc.getElementById("desk-tb").querySelector('tr[data-symbol="CRWV"] .nmc .t');
    assert(crwvCell, "CRWV row must exist in AI group");
    env.w3cClick(crwvCell, crwvCell);
    env.advanceTime(500);
    assert.strictEqual(env.win.DeskPanel.activeSymbol(), "CRWV", "clicking CRWV in AI group should select CRWV");
    env.win.location.hash = "#stock/CRWV";
    env.win.DeskPanel.sync();
    env.win.location.hash = "#picks";
    env.win.DeskPanel.sync();
    assert.strictEqual(env.win.DeskPanel.activeSymbol(), "AAPL", "returning to #picks did not realign selected row to 关注 list");
    assert.strictEqual(env.doc.getElementById("detail").getAttribute("data-sym"), "AAPL", "detail drawer stayed on stale CRWV instead of AAPL");
  }

  console.log("OK_SITEWIDE_AUDIT");
""", "OK_SITEWIDE_AUDIT")


def test_panel_render_and_books_toolbar_hotspots():
    panel_render_src = (STATIC / "panel-render.js").read_text(encoding="utf-8")
    for dead_fn in (
        "function draftPill",
        "function confirmButton",
        "function stockPositionRow",
        "function sortCell",
        "function pnlClass",
    ):
        assert dead_fn not in panel_render_src, f"panel-render.js still contains dead function: {dead_fn}"

    _run_node(r"""
  // 1) Desk 隐藏壳层（desk-body 无 desk-legacy）：静默不写 .shell 内 #pills/#row-actions，不覆写 #list-rows-positions，且版本未变时不重调 renderStatus
  {
    const env = createDomEnv();
    env.bodyEl.classList.add("desk-body");
    const initJson = '[{"symbol":"INIT"}]';
    const holder = env.addEl(env.bodyEl, "SCRIPT", "list-rows-positions");
    holder.textContent = initJson;
    const pills = env.addEl(env.bodyEl, "DIV", "pills");
    const rowActions = env.addEl(env.bodyEl, "DIV", "row-actions");
    const cardAcct = env.addEl(env.bodyEl, "P", "card-account");
    const deskStatus = env.addEl(env.bodyEl, "DIV", "desk-status");
    deskStatus.setAttribute("data-git-sha", "abc1234");
    const staleBar = env.addEl(env.bodyEl, "DIV", "page-stale-bar");
    staleBar.hidden = true;
    env.addEl(staleBar, "BUTTON", "page-stale-reload");
    let renderStatusCalls = 0;
    env.win.DeskPanel = { renderStatus() { renderStatusCalls += 1; } };
    loadScripts(env, ["desk-core.js", "panel-render.js"]);

    const snap1 = {
      status: { account_mode: "live", connected: true, paused: false, version: "1.29.0", git_sha: "abc1234", version_display: "v1.29.0 · abc1234", account_masked: "U1***88" },
      positions: [{ symbol: "NVDA", sec_type: "STK", qty: 10 }]
    };
    env.win.PanelRender.apply(snap1);
    assert.strictEqual(holder.textContent, initJson, "hidden Desk shell must not JSON.stringify snap.positions into #list-rows-positions");
    assert.strictEqual(pills._innerWriteCount || 0, 0, "hidden Desk shell must not rewrite #pills");
    assert.strictEqual(rowActions._innerWriteCount || 0, 0, "hidden Desk shell must not rewrite #row-actions");
    assert.strictEqual(cardAcct.textContent, "账户 U1***88", "#card-account must stay updated in Desk mode");
    assert.strictEqual(deskStatus.getAttribute("data-version"), "1.29.0", "#desk-status data-version must update");
    assert.strictEqual(renderStatusCalls, 1, "first version sync should call DeskPanel.renderStatus once");

    // 再次喂入版本与账户未变的新快照，renderStatus 不应重复触发
    env.win.PanelRender.apply(Object.assign({}, snap1, { positions: [{ symbol: "NVDA", sec_type: "STK", qty: 20 }] }));
    assert.strictEqual(renderStatusCalls, 1, "identical version/account snapshot must not re-invoke DeskPanel.renderStatus");
    assert.strictEqual(holder.textContent, initJson, "second snapshot must not overwrite #list-rows-positions");

    // 后台换了版本：旧页面一直提示刷新；退回原版本就收起
    assert.strictEqual(staleBar.hidden, true, "same version must not ask for a refresh");
    const upgraded = Object.assign({}, snap1, { status: Object.assign({}, snap1.status, { git_sha: "def5678", version_display: "v1.29.0 · def5678" }) });
    env.win.PanelRender.apply(upgraded);
    env.win.PanelRender.apply(upgraded);
    assert.strictEqual(staleBar.hidden, false, "stale page must keep asking for a refresh");
    env.win.PanelRender.apply(snap1);
    assert.strictEqual(staleBar.hidden, true, "rollback to the loaded version must hide the notice");
    renderStatusCalls = 1;

    // 切入 .desk-legacy 后 flushDeferred 立即补绘 #pills 与 #row-actions
    env.bodyEl.classList.add("desk-legacy");
    env.win.PanelRender.flushDeferred();
    assert(pills.innerHTML.includes("已连接"), "flushDeferred must render #pills");
    assert(rowActions.innerHTML.includes("暂停运行"), "flushDeferred must render #row-actions");

    // 2) .desk-legacy 下同快照零写入 + #row-actions 按下期间防吞点击
    const pillsWrites = pills._innerWriteCount || 0;
    const actWrites = rowActions._innerWriteCount || 0;
    env.win.PanelRender.apply(snap1);
    assert.strictEqual(pills._innerWriteCount || 0, pillsWrites, "identical snapshot must not rewrite #pills");
    assert.strictEqual(rowActions._innerWriteCount || 0, actWrites, "identical snapshot must not rewrite #row-actions");

    const pauseBtn = rowActions.querySelector("button");
    assert(pauseBtn, "#row-actions button missing");
    env.dispatchEvent(pauseBtn, { type: "pointerdown", button: 0 });
    env.win.PanelRender.apply(Object.assign({}, snap1, { status: Object.assign({}, snap1.status, { paused: true }) }));
    assert.strictEqual(pauseBtn.isConnected, true, "#row-actions button destroyed while pointerdown");
    env.dispatchEvent(env.win, { type: "pointerup" });
    env.advanceTime(10);
    assert(rowActions.innerHTML.includes("恢复运行"), "deferred #row-actions HTML must flush after pointerup");
  }

  // 3) #pos-overview / #books-tabs / #orders-mode-bar 差量去重、指针保护与订单状态计数实时刷新
  {
    const env = createDomEnv();
    const pos = [
      { symbol: "NVDA", sec_type: "STK", qty: 100, avg_cost: 120, market_price: 135, market_value: 13500, unrealized_pnl: 1500, unrealized_pnl_pct: 0.125, daily_pnl: 200, weight_pct: 0.5, display_name: "英伟达" }
    ];
    mountDeskDom(env, null, pos);
    const topSlot = env.doc.getElementById("books-top-slot") || env.addEl(env.doc.getElementById("vBooks"), "DIV", "books-top-slot");
    if (!topSlot.querySelector(".tools")) {
      const tools = env.addEl(topSlot, "DIV");
      tools.className = "tools";
    }
    env.win.localStorage.setItem("desk.posOvCollapsed", "0");
    loadScripts(env, [
      "page-lifecycle.js", "desk-core.js", "desk-table.js", "desk-logos.js",
      "desk-longbridge.js", "desk-detail.js", "desk-picks-data.js", "desk-follow.js",
      "desk-nav.js", "desk-cmd.js", "desk-stock-view.js", "desk-ui.js", "desk-books-overview.js",
      "desk-books-orders.js", "desk-books.js", "desk.js"
    ]);

    // 从用户保存的展开状态开始，验证按下折叠按钮时的推送。
    // #positions 页：同快照不重写 #pos-overview 与 #books-tabs；按下折叠按钮期间插帧不销毁节点
    env.win.location.hash = "#positions";
    env.win.DeskPanel.sync();
    const posSnap = { positions: pos, pnl: { net_liquidation: 150000, daily: 1000, daily_pct: 0.01, unrealized: 1500, realized: 0, excess_liquidity: 20000, init_margin: 5000, maint_margin: 4000, cushion: 0.5 }, greeks: { ok: true, delta: 12.5, gamma: 0.1, theta: -2.3, vega: 4.1 } };
    env.win.DeskBooks.apply(posSnap);
    const ovBox = env.doc.getElementById("pos-overview");
    const tabsBox = env.doc.getElementById("books-tabs");
    const ovWrites1 = ovBox._innerWriteCount || 0;
    const tabsWrites1 = tabsBox._innerWriteCount || 0;
    env.win.DeskBooks.apply(posSnap);
    assert.strictEqual(ovBox._innerWriteCount || 0, ovWrites1, "identical snapshot must not rewrite #pos-overview");
    assert.strictEqual(tabsBox._innerWriteCount || 0, tabsWrites1, "identical snapshot must not rewrite #books-tabs");

    const toggleBtn = ovBox.querySelector("[data-pos-ov-toggle]");
    assert(toggleBtn, "#pos-overview toggle button missing");
    env.dispatchEvent(toggleBtn, { type: "pointerdown", button: 0 });
    env.win.DeskBooks.apply(Object.assign({}, posSnap, { pnl: Object.assign({}, posSnap.pnl, { net_liquidation: 152000 }) }));
    assert.strictEqual(toggleBtn.isConnected, true, "#pos-overview toggle button destroyed mid-press");
    env.dispatchEvent(env.win, { type: "pointerup" });
    env.dispatchEvent(toggleBtn, { type: "click" });
    env.advanceTime(10);
    assert.strictEqual(ovBox.classList.contains("is-collapsed"), true, "toggle click must collapse #pos-overview");
    assert(ovBox.innerHTML.includes("152,000"), "updated net_liquidation must be reflected in #pos-overview");

    // #orders 页：总单数不变但状态从 PreSubmitted -> Submitted 时必须刷新 #books-tabs 计数；#orders-mode-bar 按下保护
    env.win.location.hash = "#orders";
    env.win.DeskPanel.sync();
    const ordSnap1 = {
      open_orders: [
        { ib_order_id: 1, perm_id: 1001, symbol: "NVDA", side: "BUY", qty: 10, filled: 0, limit_price: 130, status: "PreSubmitted" },
        { ib_order_id: 2, perm_id: 1002, symbol: "AAPL", side: "SELL", qty: 5, filled: 0, limit_price: 220, status: "Submitted" }
      ],
      fills: [{ exec_id: "e1", symbol: "NVDA", side: "BUY", qty: 1, price: 130 }]
    };
    env.win.DeskBooks.apply(ordSnap1);
    assert(tabsBox.innerHTML.includes("预提交") && tabsBox.innerHTML.includes("已报"), "initial order status pills missing");
    const modeBar = env.doc.getElementById("orders-mode-bar");
    assert(modeBar, "#orders-mode-bar missing");
    const ordTabsWrites = tabsBox._innerWriteCount || 0;
    const modeBarWrites = modeBar._innerWriteCount || 0;
    env.win.DeskBooks.apply(ordSnap1);
    assert.strictEqual(tabsBox._innerWriteCount || 0, ordTabsWrites, "identical orders snapshot must not rewrite #books-tabs");
    assert.strictEqual(modeBar._innerWriteCount || 0, modeBarWrites, "identical orders snapshot must not rewrite #orders-mode-bar");

    // 同一总数(2笔)下 PreSubmitted -> Submitted 必须刷新药丸，不再漏刷
    const ordSnap2 = {
      open_orders: [
        { ib_order_id: 1, perm_id: 1001, symbol: "NVDA", side: "BUY", qty: 10, filled: 0, limit_price: 130, status: "Submitted" },
        { ib_order_id: 2, perm_id: 1002, symbol: "AAPL", side: "SELL", qty: 5, filled: 0, limit_price: 220, status: "Submitted" }
      ],
      fills: ordSnap1.fills
    };
    env.win.DeskBooks.apply(ordSnap2);
    assert(!tabsBox.innerHTML.includes('data-ord-st="PreSubmitted"'), "status transition PreSubmitted->Submitted must refresh #books-tabs even when total count is unchanged");

    // #orders-mode-bar 按下期间：场景 A 相同快照零写入；场景 B 变化后恢复原值零写入；场景 C 长按 2500ms(>1200ms) 节点不被销毁且松手后冲刷
    const statusPill = tabsBox.querySelector("button");
    assert(statusPill, "#books-tabs button missing");
    const tabsWritesBeforePress = tabsBox._innerWriteCount || 0;
    env.dispatchEvent(statusPill, { type: "pointerdown", button: 0 });
    env.win.DeskBooks.apply(ordSnap2);
    env.advanceTime(1500);
    assert.strictEqual(statusPill.isConnected, true, "#books-tabs button destroyed during press on identical snapshot");
    env.dispatchEvent(env.win, { type: "pointerup" });
    env.advanceTime(20);
    assert.strictEqual(tabsBox._innerWriteCount || 0, tabsWritesBeforePress, "identical snapshot during press must not rewrite #books-tabs on release");
    assert.strictEqual(statusPill.isConnected, true, "#books-tabs button destroyed on release after identical snapshot");

    const fillsTabBtn = modeBar.querySelector('[data-ord-mode="fills"]');
    assert(fillsTabBtn, "#orders-mode-bar fills button missing");
    const modeBarWritesBeforeRevert = modeBar._innerWriteCount || 0;
    const ordSnap2Fills = Object.assign({}, ordSnap2, {
      fills: [
        { exec_id: "e1", symbol: "NVDA", side: "BUY", qty: 1, price: 130 },
        { exec_id: "e2", symbol: "AAPL", side: "SELL", qty: 2, price: 220 }
      ]
    });
    // 场景 B：按压期间内容变化（1 -> 2）后又恢复原值（2 -> 1），松手后零写入
    env.dispatchEvent(fillsTabBtn, { type: "pointerdown", button: 0 });
    env.win.DeskBooks.apply(ordSnap2Fills);
    env.win.DeskBooks.apply(ordSnap2);
    env.dispatchEvent(env.win, { type: "pointerup" });
    env.advanceTime(20);
    assert.strictEqual(modeBar._innerWriteCount || 0, modeBarWritesBeforeRevert, "A->B->A revert during press must not rewrite #orders-mode-bar on release");
    assert.strictEqual(fillsTabBtn.isConnected, true, "#orders-mode-bar button destroyed after A->B->A revert");

    // 场景 C：长按超过 1200ms（2500ms）期间内容变化（1 -> 2），松手前节点仍存活，松手后冲刷生效
    env.dispatchEvent(fillsTabBtn, { type: "pointerdown", button: 0 });
    env.win.DeskBooks.apply(ordSnap2Fills);
    env.advanceTime(2500);
    assert.strictEqual(fillsTabBtn.isConnected, true, "#orders-mode-bar tab button destroyed during 2500ms long press");
    env.dispatchEvent(env.win, { type: "pointerup" });
    env.advanceTime(20);
    assert(modeBar.innerHTML.includes("2"), "deferred #orders-mode-bar update must flush after pointerup");
    const books = env.win.DeskBooks, tbody = env.doc.getElementById("books-tb");
    const today = [{ exec_id: "e1", symbol: "NVDA", side: "BOT", qty: 1, price: 130, ib_order_id: 12 }];
    const fills = [
      { exec_id: "old", symbol: "OLD", ib_order_id: 12, exchange: "XNAS" },
      { exec_id: "e1", symbol: "NVDA", ib_order_id: 12, exchange: "XNAS", commission: 1.23, side_zh: "买入" }
    ];
    books.apply({ executions_today: [], fills });
    books.setOrdersView({ order_mode: "fills" });
    assert.strictEqual(tbody.querySelectorAll("tr[data-exec]").length, 0, "历史成交不能回填空的当日列表");
    books.apply({ executions_today: today, fills });
    assert(tbody.innerHTML.includes("XNAS") && tbody.innerHTML.includes("买入") && tbody.innerHTML.includes("1.23"));
    assert(!tbody.innerHTML.includes("OLD") && !today[0].exchange);
    const firstFill = () => tbody.querySelector('tr[data-exec="e1"]');
    env.w3cClick(firstFill(), firstFill());
    books.setOrdersView({ order_mode: "active" });
    env.advanceTime(451);
    assert(env.doc.getElementById("books-side").hidden, "切换页签后旧行不能打开详情");
    books.setOrdersView({ order_mode: "fills" });
    env.w3cClick(firstFill(), firstFill());
    env.advanceTime(451);
    assert(!env.doc.getElementById("books-side").hidden);
    books.apply({ executions_today: today.concat([{ exec_id: "e2", symbol: "TEST", price: 140 }]), fills });
    books.setOrdersView({ sortCol: "price", sortDir: -1 });
    assert(firstFill().classList.contains("sel"), "新成交和排序不能清除当前高亮");
    env.w3cClick(firstFill(), firstFill());
    books.toggleDetail();
    env.advanceTime(451);
    assert(env.doc.getElementById("books-side").hidden, "手动关闭后延迟点击不能重开详情");
  }

  console.log("OK_PANEL_RENDER_HOTSPOTS");
""", "OK_PANEL_RENDER_HOTSPOTS")


def test_stability_rule_doc_and_exports_exist():
    rule_path = ROOT.parents[1] / ".agents" / "rules" / "frontend-interaction-stability.md"
    assert rule_path.exists(), f"missing rule file: {rule_path}"
    txt = rule_path.read_text(encoding="utf-8")
    for keyword in ("patchTableBody", "ingestQuotes", "排序", "0ms", "seq"):
        assert keyword in txt, f"rule missing key principle: {keyword}"
