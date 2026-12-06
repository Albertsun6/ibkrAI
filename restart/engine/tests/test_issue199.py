"""#199：不在输入框里敲字母或数字就打开命令面板；回车进个股；底栏去掉说明词。"""

from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
HTML = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
JS = (WEB / "static" / "desk.js").read_text(encoding="utf-8")
CMD_JS = (WEB / "static" / "desk-cmd.js").read_text(encoding="utf-8")
NAV_JS = (WEB / "static" / "desk-nav.js").read_text(encoding="utf-8")
CSS = (WEB / "static" / "desk.css").read_text(encoding="utf-8")
TOKENS = (WEB / "static" / "desk-tokens.css").read_text(encoding="utf-8")

NODE = r"""
const fs = require("fs");
const vm = require("vm");

function fail(msg) { console.error(msg); process.exit(1); }

function makeEl(tag) {
  return {
    tagName: tag,
    hidden: true,
    value: "",
    className: "",
    style: {},
    innerHTML: "",
    textContent: "",
    focused: false,
    sel: null,
    isContentEditable: false,
    classList: { toggle() {}, add() {}, remove() {}, contains() { return false; } },
    setAttribute() {},
    getAttribute() { return null; },
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    focus() { this.focused = true; },
    setSelectionRange(a, b) { this.sel = [a, b]; },
    appendChild() {},
  };
}

function boot() {
  const payload = {
    rows: [
      { symbol: "NOK", name: "诺基亚", group: "" },
      { symbol: "AAPL", name: "苹果", group: "科技" },
      { symbol: "INTC", name: "英特尔", group: "" },
    ],
    groups: ["科技"],
    watch: [],
    catalog: [
      { symbol: "MU", name: "美光科技" },
      { symbol: "NOK", name: "诺基亚重复" },
      { symbol: "ARM", name: "Arm" },
    ],
  };
  const mem = {
    "desk.recent": JSON.stringify(["ZZTOP", "NOK"]),
    "desk.watch": JSON.stringify(["AAPL"]),
  };
  const els = {
    "desk-boot": { textContent: JSON.stringify(payload) },
    cmd: makeEl("DIV"),
    cmdq: makeEl("INPUT"),
    cmdl: makeEl("DIV"),
  };
  let fetches = 0;
  global.window = global;
  global.__DESK_TEST = true;
  global.localStorage = {
    getItem(k) { return Object.prototype.hasOwnProperty.call(mem, k) ? mem[k] : null; },
    setItem(k, v) { mem[k] = String(v); },
  };
  let hash = "";
  global.location = {
    get hash() { return hash; },
    set hash(v) {
      const text = String(v || "");
      hash = !text || text.charAt(0) === "#" ? text : "#" + text;
    },
  };
  global.navigator = { sendBeacon() { fetches += 1; return true; } };
  global.fetch = function () { fetches += 1; return Promise.resolve({ ok: false }); };
  global.PageLifecycle = { cache() { return { set() {}, get() { return null; }, clear() {} }; } };
  global.document = {
    readyState: "loading",
    body: makeEl("BODY"),
    head: makeEl("HEAD"),
    hidden: false,
    addEventListener() {},
    removeEventListener() {},
    createElement() { return makeEl("DIV"); },
    getElementById(id) { return els[id] || null; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
  };
  const path = require("path");
  const staticDir = path.dirname(process.argv[1]);
  ["desk-picks-data.js", "desk-detail.js", "desk-grid.js", "desk-nav.js", "desk-cmd.js", "desk-stock-view.js"].forEach((f) => {
    vm.runInThisContext(fs.readFileSync(path.join(staticDir, f), "utf8"), { filename: f });
  });
  vm.runInThisContext(fs.readFileSync(process.argv[1], "utf8"), { filename: "desk.js" });
  if (!global.DeskPanel || !global.DeskPanel.onKey) fail("测试入口没挂上");
  return { api: global.DeskPanel, els, fetches: () => fetches };
}

function ev(key, extra) {
  const e = {
    key,
    metaKey: false,
    ctrlKey: false,
    altKey: false,
    isComposing: false,
    keyCode: 0,
    target: { tagName: "BODY", isContentEditable: false },
    defaultPrevented: false,
    preventDefault() { e.defaultPrevented = true; },
  };
  if (extra) Object.assign(e, extra);
  return e;
}

function names(api, text) {
  return api.cmdItems(text).map((row) => row.symbol + "=" + row.name);
}

const mode = process.argv[2];
const { api, els, fetches } = boot();
const cmd = els.cmd;
const cmdq = els.cmdq;

if (mode === "open") {
  api.openCmd();
  const html = els.cmdl.innerHTML;
  const z = html.indexOf('data-ht="ZZTOP"');
  const n = html.indexOf('data-ht="NOK"');
  const a = html.indexOf('data-ht="AAPL"');
  if (!(z >= 0 && n >= 0 && a >= 0 && z < n && a > n)) fail("最近不在名单里的没排在前面 " + html);
  if (html.indexOf('class="ht" data-ht="ZZTOP"') < 0) fail("未关注不是空心 " + html);
  if (html.indexOf('class="ht on" data-ht="AAPL"') < 0) fail("已关注不是实心 " + html);
  if (html.indexOf(">+<") >= 0 || html.indexOf(">♥<") >= 0 || html.indexOf(">♡<") >= 0) fail("心还是字符");
  api.closeCmd();
  if (!cmd.hidden) fail("关掉后面板还开着");

  const mu = api.cmdItems("美光");
  if (mu.length !== 1 || mu[0].symbol !== "MU" || mu[0].name !== "美光科技") fail("目录名称 " + names(api, "美光"));
  const nok = api.cmdItems("  nok" + String.fromCharCode(0x3000) + ".us ");
  if (nok.length !== 1 || nok[0].symbol !== "NOK" || nok[0].name !== "诺基亚") fail("去空格和 .US 并去重 " + names(api, "nok.us"));
  const arm = api.cmdItems("arm.US");
  if (arm.length !== 1 || arm[0].symbol !== "ARM" || arm[0].name !== "Arm") fail("目录代码 " + names(api, "arm.US"));
  const pg = api.cmdItems("pg");
  if (pg.length !== 1 || pg[0].symbol !== "PG" || pg[0].name !== "PG") fail("拼音不该命中苹果 " + names(api, "pg"));
  if (api.cmdItems("700").length || api.cmdItems("0700.HK").length || api.cmdItems("NOK.HK").length) fail("不收港股");
  if (api.cmdItems("AAPL240119C00190000").length) fail("不收期权");
  const fw = api.cmdItems("MU" + String.fromCharCode(0xFF17));
  if (fw.length) fail("全角数字不该还留在查询里");

  api.onKey(ev("N"));
  if (cmd.hidden) fail("按 N 没打开");
  if (cmdq.value !== "N" || !cmdq.focused) fail("N 没进搜索框 " + cmdq.value);
  if (!cmdq.sel || cmdq.sel[0] !== 1 || cmdq.sel[1] !== 1) fail("光标不在字符后面");
  const typed = api.cmdItems("N").map((row) => row.symbol);
  if (typed[0] !== "NOK" || typed.indexOf("N") < 0 || typed.indexOf("N") < typed.indexOf("NOK")) fail("N 的列表 " + typed.join(","));
  api.closeCmd();

  const fw5 = String.fromCharCode(0xFF15);
  api.onKey(ev(fw5));
  if (cmd.hidden || cmdq.value !== "5") fail("全角数字 " + cmdq.value + " hidden=" + cmd.hidden);
  api.closeCmd();

  api.onKey(ev("7"));
  if (cmd.hidden || cmdq.value !== "7") fail("数字没打开");
  api.closeCmd();

  const blocked = [
    ["A", { target: { tagName: "INPUT", isContentEditable: false, id: "desk-q" } }],
    ["1", { target: { tagName: "INPUT", isContentEditable: false, id: "ai-q" } }],
    ["2", { target: { tagName: "INPUT", isContentEditable: false, id: "order-qty" } }],
    ["3", { target: { tagName: "INPUT", isContentEditable: false, id: "desk-filter" } }],
    ["B", { target: { tagName: "TEXTAREA", isContentEditable: false } }],
    ["C", { target: { tagName: "SELECT", isContentEditable: false } }],
    ["D", { target: { tagName: "DIV", isContentEditable: true } }],
    ["E", { isComposing: true }],
    ["F", { keyCode: 229 }],
    ["G", { altKey: true }],
    ["H", { ctrlKey: true }],
    ["I", { metaKey: true }],
    [fw5, { target: { tagName: "INPUT", isContentEditable: false, id: "order-px" } }],
  ];
  blocked.forEach((pair) => {
    const e = ev(pair[0], pair[1]);
    api.onKey(e);
    if (!cmd.hidden || e.defaultPrevented) fail("不该打开 " + pair[0] + " " + JSON.stringify(pair[1]));
  });

  api.onKey(ev("k", { ctrlKey: true, target: { tagName: "INPUT", isContentEditable: false, id: "desk-q" } }));
  if (cmd.hidden || cmdq.value !== "") fail("Ctrl+K 应该还能打开");
  api.closeCmd();
  api.onKey(ev("K", { metaKey: true }));
  if (cmd.hidden || cmdq.value !== "") fail("Cmd+K 应该还能打开");
  api.closeCmd();
  api.onKey(ev("/", { target: { tagName: "INPUT", isContentEditable: false, id: "desk-q" } }));
  if (cmd.hidden || cmdq.value !== "") fail("斜杠应该还能打开");
  api.closeCmd();
  api.onKey(ev("、"));
  if (cmd.hidden || cmdq.value !== "") fail("顿号应该还能打开");
  api.closeCmd();
  const slashBlocked = [
    ["/", { target: { tagName: "TEXTAREA", isContentEditable: false, id: "ai-q" } }],
    ["、", { target: { tagName: "TEXTAREA", isContentEditable: false, id: "ai-q" } }],
    ["/", { target: { tagName: "INPUT", isContentEditable: false, id: "order-px" } }],
    ["、", { target: { tagName: "INPUT", isContentEditable: false, id: "desk-q" } }],
    ["/", { isComposing: true }],
    ["、", { keyCode: 229 }],
  ];
  slashBlocked.forEach((pair) => {
    const e = ev(pair[0], pair[1]);
    api.onKey(e);
    if (!cmd.hidden || e.defaultPrevented) fail("输入态或组字态斜杠/顿号不该弹命令面板 " + pair[0] + " " + JSON.stringify(pair[1]));
  });

  api.onKey(ev("ArrowDown"));
  if (!cmd.hidden) fail("方向键不该打开面板");

  api.openCmd({ seed: "N" });
  const keep = cmdq.value;
  const more = ev("O", { target: cmdq });
  api.onKey(more);
  if (cmdq.value !== keep || more.defaultPrevented) fail("面板开着不该吃掉后续字母");
  const hash = global.location.hash;
  api.onKey(ev("Enter", { target: cmdq, isComposing: true }));
  api.onKey(ev("Enter", { target: cmdq, keyCode: 229 }));
  if (global.location.hash !== hash || cmd.hidden) fail("组字时回车不该跳转");
  if (fetches()) fail("打开面板不该订行情 " + fetches());
}

if (mode === "enter") {
  api.onKey(ev("N"));
  api.onKey(ev("Enter", { target: cmdq }));
  if (global.location.hash !== "#stock/NOK") fail("回车没进个股 " + global.location.hash);
  if (!cmd.hidden) fail("回车后面板还开着");

  global.location.hash = "#picks";
  let cell = "";
  api.openCmd({ pick(sym) { cell = sym; } });
  api.chooseCmd(api.cmdItems("INTC")[0]);
  if (cell !== "INTC") fail("多图没换格 " + cell);
  if (global.location.hash !== "#picks") fail("多图不该跳转 " + global.location.hash);

  global.location.hash = "#picks";
  api.openCmd({ seed: "QQQX" });
  const miss = api.cmdItems("QQQX");
  if (miss.length !== 1 || miss[0].symbol !== "QQQX") fail("缺表代码没给行 " + names(api, "QQQX"));
  api.onKey(ev("Enter", { target: cmdq }));
  if (global.location.hash !== "#stock/QQQX") fail("缺表代码回车 " + global.location.hash);
  api.openCmd();
  const again = api.cmdItems("").map((row) => row.symbol);
  if (again[0] !== "QQQX") fail("刚看过的不在最近 " + again.join(","));

  global.location.hash = "#picks";
  api.openCmd({ seed: "MU" });
  api.renderCmd();
  api.chooseCmd(api.cmdItems("MU")[0]);
  if (global.location.hash !== "#stock/MU") fail("点行没进个股 " + global.location.hash);
  if (fetches()) fail("跳转前不该订行情 " + fetches());
}
"""


def _node(mode: str) -> None:
    node = shutil.which("node")
    assert node, "需要 node"
    proc = subprocess.run([node, "-e", NODE, str(WEB / "static" / "desk.js"), mode], capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")


def _cmd_box() -> str:
    return HTML.split('id="cmd"', 1)[1].split('id="ai-mask"', 1)[0]


def test_type_letter_or_digit_opens_palette():
    _node("open")
    assert 'id="btn-hist"' in HTML
    assert 'if (id === "btn-hist") { ctx.openCmd(); return; }' in NAV_JS
    assert 'if (meta && (key === "k" || key === "K"))' in CMD_JS
    assert 'key === "/" || key === "、"' in CMD_JS
    assert "function addToGroup" in CMD_JS
    assert "/api/picks/groups" in CMD_JS
    enter = CMD_JS.split('if (event.key === "Enter" && suggList[suggIdx])', 1)[1].split('if (event.key === "Escape")', 1)[0]
    assert "takeSugg" in enter
    assert "stock/" not in enter
    assert 'on ? "♥" : "+"' in CMD_JS
    assert "/api/watchlist/search" not in CMD_JS and "/api/watchlist/search" not in JS
    assert "search_contracts" not in CMD_JS and "search_contracts" not in JS
    subprocess.run([shutil.which("node"), "--check", str(WEB / "static" / "desk.js")], check=True)


def test_enter_opens_stock_home_grid_stays_in_cell():
    _node("enter")
    choose = CMD_JS.split("function chooseCmd", 1)[1].split("function onKey", 1)[0]
    assert 'location.hash = "stock/" + row.symbol' in choose
    assert "if (pick) { pick(row.symbol); return; }" in choose
    click = CMD_JS.split('cmdl.addEventListener("mousedown"', 1)[1].split("var cmdClr", 1)[0]
    heart = click.split("chooseCmd", 1)[0]
    assert "toggleWatch" in heart
    assert "stopPropagation" in heart
    assert "return;" in heart
    assert "location.hash" not in heart
    assert 'chooseCmd(ctx.getCmd().list[Number(row.getAttribute("data-i"))], ctx)' in click
    grid = NAV_JS.split('grid.addEventListener("click"', 1)[1].split('grid.addEventListener("dblclick"', 1)[0]
    assert "replaceGridCell" in grid
    assert "location.hash" not in grid
    assert "ctx.openCmd({ anchor: pick, pick: function (sym) { ctx.replaceGridCell" in grid


def test_footer_drops_words_keeps_keys_and_trash():
    box = _cmd_box()
    foot = box.split('class="cmd-f"', 1)[1].split("</div>", 1)[0]
    assert "上一个" not in foot
    assert "下一个" not in foot
    assert "确认" not in foot
    assert "取消" not in foot
    assert "↑" in foot and "↓" in foot and "↵" in foot and "esc" in foot
    assert 'id="cmd-clr"' in foot
    assert 'title="清空最近"' in foot
    assert "<svg" in foot
    assert 'placeholder="输入命令或搜索..."' in box
    for phrase in ("上一个", "下一个", "确认", "取消", "直接输入", "敲字母", "说明"):
        assert phrase not in box
    row = CSS.split(".cmd-r {", 1)[1].split("}", 1)[0]
    assert "font-size" not in row
    assert "--fs-base: 14px" in TOKENS
    assert ".cmd-r .ht.on { color: var(--c-cmd-heart); }" in CSS
    assert "fill: none" in CSS.split(".cmd-r .ht svg {", 1)[1].split("}", 1)[0]
    solid = CSS.split(".cmd-r .ht.on svg {", 1)[1].split("}", 1)[0]
    assert "fill: currentColor" in solid
    assert ".cmd-f .sp { flex: 1; }" in CSS
    assert "font-size: var(--fs-sm)" in CSS.split(".cmd-f {", 1)[1].split("}", 1)[0]
