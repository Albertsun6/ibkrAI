"""#206：选股列表双击进个股。

浏览器只在两次点击落在同一个元素上时才派发 dblclick。
单击若用 innerHTML 重画整张表，第一次点击就把那一行拆掉，dblclick 不响，hash 不会变成 #stock/代码。
脚本直接派发 dblclick 不受这条规则限制，所以单测必须自己把「同一元素」这条规则做进去。
"""

from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
JS = "\n".join(
    (WEB / "static" / name).read_text(encoding="utf-8")
    for name in ("desk.js", "desk-cmd.js", "desk-nav.js", "desk-stock-view.js", "desk-detail.js")
)

NODE = r"""
const fs = require("fs");
const vm = require("vm");

function fail(msg) { console.error(msg); process.exit(1); }

const ids = {};
const VOID = { IMG: 1, BR: 1, HR: 1, INPUT: 1, META: 1, LINK: 1, SOURCE: 1, WBR: 1 };

function tokens(el) {
  return String(el._class || "").split(/\s+/).filter(Boolean);
}

function setTokens(el, list) {
  el._class = list.join(" ");
  el.attrs.class = el._class;
}

function classListFor(el) {
  return {
    contains(name) { return tokens(el).indexOf(name) >= 0; },
    add(name) {
      const list = tokens(el);
      if (list.indexOf(name) < 0) list.push(name);
      setTokens(el, list);
    },
    remove(name) { setTokens(el, tokens(el).filter((item) => item !== name)); },
    toggle(name, force) {
      const on = tokens(el).indexOf(name) >= 0;
      const next = force == null ? !on : !!force;
      if (next) this.add(name);
      else this.remove(name);
      return next;
    },
  };
}

function matchSimple(el, sel) {
  let i = 0;
  let saw = false;
  while (i < sel.length) {
    if (sel[i] === "[") {
      const end = sel.indexOf("]", i);
      if (end < 0) return false;
      const body = sel.slice(i + 1, end);
      const eq = body.indexOf("=");
      if (eq < 0) {
        if (el.getAttribute(body) == null) return false;
      } else {
        let val = body.slice(eq + 1).trim();
        if ((val[0] === '"' && val[val.length - 1] === '"') || (val[0] === "'" && val[val.length - 1] === "'")) val = val.slice(1, -1);
        if (el.getAttribute(body.slice(0, eq).trim()) !== val) return false;
      }
      i = end + 1;
      saw = true;
    } else if (sel[i] === ".") {
      const m = /^[\w-]+/.exec(sel.slice(i + 1));
      if (!m || !el.classList.contains(m[0])) return false;
      i += 1 + m[0].length;
      saw = true;
    } else if (sel[i] === "#") {
      const m = /^[\w-]+/.exec(sel.slice(i + 1));
      if (!m || el.id !== m[0]) return false;
      i += 1 + m[0].length;
      saw = true;
    } else if (sel[i] === " " || sel[i] === ">") {
      return false;
    } else {
      const m = /^[a-zA-Z][\w-]*/.exec(sel.slice(i));
      if (!m || el.tagName.toLowerCase() !== m[0].toLowerCase()) return false;
      i += m[0].length;
      saw = true;
    }
  }
  return saw;
}

function matchesChain(el, sel) {
  const parts = sel.trim().split(/\s+/);
  if (!matchSimple(el, parts[parts.length - 1])) return false;
  let pi = parts.length - 2;
  let node = el.parentElement;
  while (node && pi >= 0) {
    if (matchSimple(node, parts[pi])) pi -= 1;
    node = node.parentElement;
  }
  return pi < 0;
}

function dropIds(el) {
  if (el.id && ids[el.id] === el) delete ids[el.id];
  (el.children || []).forEach(dropIds);
}

function create(tag) {
  const el = {
    tagName: String(tag || "DIV").toUpperCase(),
    children: [],
    attrs: {},
    parentElement: null,
    id: "",
    hidden: false,
    _class: "",
    _ownText: "",
    _html: "",
    _listeners: {},
    style: { setProperty(key, value) { this[key] = value; } },
    offsetTop: 0,
    offsetHeight: 20,
    offsetWidth: 80,
    clientHeight: 400,
    clientWidth: 800,
    scrollTop: 0,
  };
  el.classList = classListFor(el);
  el.getAttribute = function (name) {
    return Object.prototype.hasOwnProperty.call(el.attrs, name) ? el.attrs[name] : null;
  };
  el.setAttribute = function (name, value) {
    el.attrs[name] = String(value);
    if (name === "class") el._class = String(value);
    if (name === "id") {
      if (el.id && ids[el.id] === el) delete ids[el.id];
      el.id = String(value);
      ids[el.id] = el;
    }
  };
  el.addEventListener = function (type, fn) {
    el._listeners[type] = el._listeners[type] || [];
    el._listeners[type].push(fn);
  };
  el.removeEventListener = function (type, fn) {
    el._listeners[type] = (el._listeners[type] || []).filter((item) => item !== fn);
  };
  el.matches = function (sel) { return matchSimple(el, sel); };
  el.closest = function (sel) {
    let node = el;
    while (node && node.tagName) {
      if (matchSimple(node, sel)) return node;
      node = node.parentElement;
    }
    return null;
  };
  el.querySelector = function (sel) { return queryAll(el).find((node) => matchesChain(node, sel)) || null; };
  el.querySelectorAll = function (sel) { return queryAll(el).filter((node) => matchesChain(node, sel)); };
  el.appendChild = function (child) {
    if (child.parentElement) {
      child.parentElement.children = child.parentElement.children.filter((item) => item !== child);
    }
    child.parentElement = el;
    el.children.push(child);
    if (child.id) ids[child.id] = child;
    return child;
  };
  el.remove = function () {
    if (el.parentElement) el.parentElement.children = el.parentElement.children.filter((item) => item !== el);
    el.parentElement = null;
    dropIds(el);
  };
  Object.defineProperty(el, "textContent", {
    get() {
      return (el._ownText || "") + el.children.map((child) => child.textContent).join("");
    },
    set(value) {
      el.children.forEach((child) => { child.parentElement = null; dropIds(child); });
      el.children = [];
      el._ownText = value == null ? "" : String(value);
      el._html = el._ownText;
    },
  });
  Object.defineProperty(el, "innerHTML", {
    get() { return el._html; },
    set(value) {
      el.children.forEach((child) => { child.parentElement = null; dropIds(child); });
      el.children = [];
      el._ownText = "";
      el._html = value == null ? "" : String(value);
      if (el._html) parseInto(el, el._html);
    },
  });
  Object.defineProperty(el, "isConnected", {
    get() {
      let node = el;
      while (node) {
        if (node === document.body || node === document.documentElement) return true;
        node = node.parentElement;
      }
      return false;
    },
  });
  return el;
}

function queryAll(root) {
  const out = [];
  const start = root === document ? document.documentElement : root;
  function walk(node) {
    (node.children || []).forEach((child) => {
      out.push(child);
      walk(child);
    });
  }
  if (start) walk(start);
  return out;
}

function parseAttrs(el, raw) {
  const re = /([^\s=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"']+)))?/g;
  let match;
  while ((match = re.exec(raw))) {
    const val = match[2] != null ? match[2] : match[3] != null ? match[3] : match[4] != null ? match[4] : "";
    el.setAttribute(match[1], val);
  }
}

function parseInto(parent, html) {
  const stack = [parent];
  const re = /<\/([a-zA-Z0-9]+)\s*>|<([a-zA-Z0-9]+)([^>]*?)(\/?)>|([^<]+)/g;
  let match;
  while ((match = re.exec(html))) {
    if (match[1]) {
      const name = match[1].toUpperCase();
      while (stack.length > 1 && stack[stack.length - 1].tagName !== name) stack.pop();
      if (stack.length > 1 && stack[stack.length - 1].tagName === name) stack.pop();
    } else if (match[2]) {
      const el = create(match[2]);
      parseAttrs(el, match[3] || "");
      stack[stack.length - 1].appendChild(el);
      if (!VOID[el.tagName] && match[4] !== "/") stack.push(el);
    } else if (match[5]) {
      stack[stack.length - 1]._ownText += match[5];
    }
  }
}

function fire(node, type, event) {
  const list = (node._listeners && node._listeners[type]) || [];
  list.slice().forEach((fn) => {
    try { fn(event); }
    catch (err) { fail(type + " 处理抛错 " + (err && err.stack ? err.stack : err)); }
  });
}

function dispatch(type, target) {
  const event = {
    type,
    target,
    currentTarget: null,
    defaultPrevented: false,
    preventDefault() { event.defaultPrevented = true; },
    stopPropagation() { event._stop = true; },
  };
  let node = target;
  while (node && node !== document) {
    event.currentTarget = node;
    fire(node, type, event);
    if (event._stop) return event;
    node = node.parentElement;
  }
  event.currentTarget = document;
  fire(document, type, event);
  return event;
}

function symbolOf(el) {
  const row = el.closest("tr[data-symbol]") || el.closest(".gc");
  return row ? row.getAttribute("data-symbol") : "";
}

function retarget(el) {
  const sym = symbolOf(el);
  if (!sym) return null;
  const key = el.getAttribute("data-k");
  if (key) return document.querySelector('#desk-tb tr[data-symbol="' + sym + '"] td[data-k="' + key + '"]');
  if (el.getAttribute("data-gp") != null || el.closest("[data-gp]")) {
    return document.querySelector('#grid .gc[data-symbol="' + sym + '"] [data-gp]');
  }
  if (el.closest(".gc")) return document.querySelector('#grid .gc[data-symbol="' + sym + '"]');
  return document.querySelector('#desk-tb tr[data-symbol="' + sym + '"]');
}

// 浏览器规则：第一次点击把元素拆掉后，第二次点击落在新元素上，dblclick 不派发。
function browserDoubleClick(el) {
  const first = el;
  dispatch("click", first);
  if (!first.isConnected) {
    const second = retarget(first);
    if (second) dispatch("click", second);
    return false;
  }
  dispatch("click", first);
  dispatch("dblclick", first);
  return true;
}

const payload = {
  rows: [
    { symbol: "NOK", name: "诺基亚", group: "" },
    { symbol: "AAPL", name: "苹果", group: "" },
  ],
  groups: [],
  watch: [],
  catalog: [],
};

const document = {
  readyState: "complete",
  hidden: false,
  _listeners: {},
  addEventListener(type, fn) {
    document._listeners[type] = document._listeners[type] || [];
    document._listeners[type].push(fn);
  },
  removeEventListener(type, fn) {
    document._listeners[type] = (document._listeners[type] || []).filter((item) => item !== fn);
  },
  createElement(tag) { return create(tag); },
  getElementById(id) { return ids[id] || null; },
  querySelector(sel) { return queryAll(document).find((node) => matchesChain(node, sel)) || null; },
  querySelectorAll(sel) { return queryAll(document).filter((node) => matchesChain(node, sel)); },
};

const html = create("HTML");
const body = create("BODY");
html.appendChild(body);
document.documentElement = html;
document.body = body;
document.head = create("HEAD");
html.appendChild(document.head);

function mount(id, tag) {
  const el = create(tag || "DIV");
  el.setAttribute("id", id);
  body.appendChild(el);
  return el;
}

const boot = mount("desk-boot", "SCRIPT");
boot.textContent = JSON.stringify(payload);
const wrap = mount("desk-tablewrap", "DIV");
const table = create("TABLE");
table.setAttribute("id", "desk-tbl");
wrap.appendChild(table);
const thead = create("THEAD");
thead.setAttribute("id", "desk-th");
table.appendChild(thead);
const tbody = create("TBODY");
tbody.setAttribute("id", "desk-tb");
table.appendChild(tbody);
const gridview = mount("gridview", "DIV");
const grid = create("DIV");
grid.setAttribute("id", "grid");
gridview.appendChild(grid);
mount("btn-grid", "BUTTON");
mount("detail", "ASIDE");
mount("desk-mini", "DIV");
mount("splitD", "DIV");
mount("desk-detail-head", "DIV");
mount("desk-ticket-slot", "DIV");
const sideBtn = mount("btn-detail-side", "BUTTON");
sideBtn.setAttribute("data-side", "");

let hash = "#picks";
const urls = [];
const listeners = {};
global.window = global;
global.__DESK_TEST = true;
global.document = document;
global.localStorage = {
  getItem() { return null; },
  setItem() {},
};
global.location = {
  get hash() { return hash; },
  set hash(value) {
    const text = String(value || "");
    hash = !text || text.charAt(0) === "#" ? text : "#" + text;
  },
};
global.navigator = { sendBeacon() { return false; } };
global.fetch = function (url) {
  urls.push(String(url));
  return Promise.resolve({ ok: false, status: 0, json() { return Promise.resolve(null); } });
};
global.PageLifecycle = {
  cache() { return { set() {}, get() { return null; }, clear() {} }; },
  openView() { return { interval() {}, track() {}, hold() {}, chart() {} }; },
  closeView() {},
};
global.addEventListener = function (type, fn) {
  listeners[type] = listeners[type] || [];
  listeners[type].push(fn);
};
global.removeEventListener = function (type, fn) {
  listeners[type] = (listeners[type] || []).filter((item) => item !== fn);
};

const path = require("path");
const staticDir = path.dirname(process.argv[1]);
vm.runInThisContext(fs.readFileSync(process.argv[2], "utf8"), { filename: "desk-chart.js" });
vm.runInThisContext(fs.readFileSync(process.argv[3], "utf8"), { filename: "desk-grid.js" });
vm.runInThisContext(fs.readFileSync(process.argv[4], "utf8"), { filename: "desk-picks-data.js" });
vm.runInThisContext(fs.readFileSync(path.join(staticDir, "desk-detail.js"), "utf8"), { filename: "desk-detail.js" });
vm.runInThisContext(fs.readFileSync(process.argv[5], "utf8"), { filename: "desk-nav.js" });
vm.runInThisContext(fs.readFileSync(path.join(staticDir, "desk-cmd.js"), "utf8"), { filename: "desk-cmd.js" });
vm.runInThisContext(fs.readFileSync(path.join(staticDir, "desk-stock-view.js"), "utf8"), { filename: "desk-stock-view.js" });
vm.runInThisContext(fs.readFileSync(process.argv[1], "utf8"), { filename: "desk.js" });

function cell(sym, key) {
  const node = document.querySelector('#desk-tb tr[data-symbol="' + sym + '"] td[data-k="' + key + '"]');
  if (!node) fail("没有 " + sym + " 的 " + key + " 格");
  return node;
}

function row(sym) {
  const node = document.querySelector('#desk-tb tr[data-symbol="' + sym + '"]');
  if (!node) fail("没有 " + sym + " 这一行");
  return node;
}

const rows = document.querySelectorAll("#desk-tb tr[data-symbol]");
if (rows.length !== 2) fail("表没画出来 " + rows.length + " " + tbody._html.slice(0, 180));
if (cell("AAPL", "last").textContent.trim() !== "--") fail("缺行情应显示 -- ，实际 " + cell("AAPL", "last").textContent);
if (cell("NOK", "pe").textContent.trim() !== "--") fail("缺财务应显示 -- ，实际 " + cell("NOK", "pe").textContent);

const aaplRow = row("AAPL");
const aaplLast = cell("AAPL", "last");
dispatch("click", aaplLast);
if (!aaplRow.isConnected || row("AAPL") !== aaplRow) fail("单击选中把整行拆掉了");
if (!aaplRow.classList.contains("sel")) fail("单击没有标上选中");
if (row("NOK").classList.contains("sel")) fail("另一行不该选中");
if (hash !== "#picks") fail("单击不该进个股 " + hash);
dispatch("click", cell("AAPL", "last"));
if (!row("AAPL").classList.contains("sel")) fail("再单击同一行应该保持选中");
if (hash !== "#picks") fail("慢速第二次单击不该进个股 " + hash);

const nokRow = row("NOK");
const nokName = cell("NOK", "name");
if (!browserDoubleClick(nokName)) fail("第一次单击把行拆掉了，浏览器不会派发 dblclick");
if (hash !== "#stock/NOK") fail("双击没进个股 " + hash);
if (!nokRow.isConnected) fail("双击之后原来的行不该被拆掉");

hash = "#picks";
dispatch("click", document.getElementById("btn-grid"));
const price = document.querySelector('#grid .gc[data-symbol="AAPL"] [data-gp]');
const gcell = document.querySelector('#grid .gc[data-symbol="AAPL"]');
if (!price || !gcell) fail("多图没画出来 " + grid._html.slice(0, 180));
if (price.textContent.indexOf("--") < 0) fail("多图缺行情应显示 -- ，实际 " + price.textContent);
if (!browserDoubleClick(price)) fail("多图第一次单击把格子拆掉了，浏览器不会派发 dblclick");
if (hash !== "#stock/AAPL") fail("多图双击没进个股 " + hash);
if (!gcell.isConnected) fail("多图双击之后原来的格子不该被拆掉");
if (gcell.classList.contains("gc") === false) fail("多图格子 class 丢了");

function stockFetches(sym) {
  return urls.filter((url) => url.indexOf("/api/stock/" + encodeURIComponent(sym)) >= 0);
}

hash = "#picks";
global.DeskPanel.sync();
wrap.scrollTop = 140;
const detail = document.getElementById("detail");
const beforeDbl = urls.length;
const aaplBefore = stockFetches("AAPL").length;
if (!browserDoubleClick(cell("AAPL", "name"))) fail("双击判定失败");
if (hash !== "#stock/AAPL") fail("双击没进个股 " + hash);
if (stockFetches("AAPL").length !== aaplBefore) fail("双击先发了单击的个股请求 " + urls.slice(beforeDbl).join(" "));
if (urls.length !== beforeDbl) fail("双击多发了请求 " + urls.slice(beforeDbl).join(" "));
hash = "#picks";
global.DeskPanel.sync();
if (wrap.scrollTop !== 140) fail("返回后滚动丢了 " + wrap.scrollTop);
if (!row("AAPL").classList.contains("sel")) fail("返回后选中丢了");
if (row("NOK").classList.contains("sel")) fail("返回后另一行不该选中");

const marked = urls.length;
dispatch("click", cell("NOK", "name"));
if (!row("NOK").classList.contains("sel")) fail("单击没有换选中");
if (hash !== "#picks") fail("单击进了个股");
if (urls.length !== marked) fail("单击还在双击窗口里就发了请求 " + urls.slice(marked).join(" "));
dispatch("click", cell("NOK", "name"));
if (!row("NOK").classList.contains("sel")) fail("再点同一行取消了选中");

function press(name) {
  const ev = {
    key: name,
    metaKey: false,
    ctrlKey: false,
    altKey: false,
    isComposing: false,
    keyCode: 0,
    target: document.body,
    preventDefault() { ev.defaultPrevented = true; },
  };
  (document._listeners.keydown || []).forEach((fn) => fn(ev));
}
press("ArrowDown");
if (!row("AAPL").classList.contains("sel")) fail("方向键没有换到下一行");
if (row("NOK").classList.contains("sel")) fail("方向键后上一行还亮着");

dispatch("click", sideBtn);
if (detail.classList.contains("on")) fail("侧栏按钮没有收起");
const hiddenAt = urls.length;
dispatch("click", cell("NOK", "name"));
if (!row("NOK").classList.contains("sel")) fail("收起后单击没有换选中");
if (detail.classList.contains("on")) fail("收起后单击又把详情栏打开了");
if (urls.length !== hiddenAt) fail("收起后单击仍发了请求 " + urls.slice(hiddenAt).join(" "));

setTimeout(function () {
  const nokBefore = stockFetches("NOK").length;
  dispatch("click", sideBtn);
  if (!detail.classList.contains("on")) fail("侧栏按钮没有展开");
  if (stockFetches("NOK").length <= nokBefore) fail("展开后没有补这一只的图 " + urls.join(" "));
  const aaplOpen = stockFetches("AAPL").length;
  dispatch("click", cell("AAPL", "name"));
  if (stockFetches("AAPL").length !== aaplOpen) fail("单击立刻发了个股请求");
  setTimeout(function () {
    if (stockFetches("AAPL").length !== aaplOpen + 1) fail("单击确认后没有恰好发一次 " + stockFetches("AAPL").length);
    dispatch("click", cell("AAPL", "name"));
    setTimeout(function () {
      if (stockFetches("AAPL").length !== aaplOpen + 1) fail("同一只又发了一次 " + stockFetches("AAPL").length);
      if (!row("AAPL").classList.contains("sel")) fail("延迟结束后选中丢了");
      process.exit(0);
    }, 500);
  }, 500);
}, 500);
"""


def test_double_click_opens_stock_without_replacing_row():
    node = shutil.which("node")
    assert node, "需要 node"
    proc = subprocess.run([node, "-e", NODE, str(WEB / "static" / "desk.js"), str(WEB / "static" / "desk-chart.js"), str(WEB / "static" / "desk-grid.js"), str(WEB / "static" / "desk-picks-data.js"), str(WEB / "static" / "desk-nav.js")], capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    select = JS.split("function select(", 1)[1].split("function renderStatus", 1)[0]
    assert "paintSelection()" in select
    assert "renderBody()" not in select
    assert "rowClickTimer" in select
    arrow = JS.split('if (key === "ArrowDown" || key === "ArrowUp")', 1)[1].split('if (key === "Enter"', 1)[0]
    assert "renderBody()" not in arrow
    assert 'select(next, { now: true, fromKey: true })' in arrow
    assert "openListedStock" in JS
    assert 'clearTimeout(rowClickTimer)' in JS.split("function openListedStock", 1)[1].split("function select(", 1)[0]
    subprocess.run([node, "--check", str(WEB / "static" / "desk.js")], check=True)
