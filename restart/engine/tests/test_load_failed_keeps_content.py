"""读取失败要写「加载失败」加重试，已经显示的内容留着；真的没有才写「暂无」。"""

from test_frontend_interaction_stability import _run_node

FAIL = """
const FAIL_500 = () => Promise.resolve({ ok: false, status: 500, json: () => Promise.resolve({ detail: "Internal Server Error" }) });
const OK = (body) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) });
const settle = async (env) => { for (let i = 0; i < 6; i++) await env.flushMicrotasks(); };
"""


def test_order_archive_load_failure():
    _run_node(
        FAIL
        + r"""
  const env = createDomEnv();
  mountDeskDom(env);
  let archive = FAIL_500;
  env.setFetch((url) => url.startsWith("/api/orders/archive") ? archive() : OK({ ok: true, rows: [] }));
  loadScripts(env, ["page-lifecycle.js", "desk-core.js", "desk-ui.js", "desk-table.js", "desk-books-orders.js", "desk-books.js"]);
  const B = env.win.DeskBooks, tb = env.doc.getElementById("books-tb");
  B.open("orders");
  B.setOrdersView({ order_mode: "archive" }); await settle(env);
  assert(tb.textContent.includes("加载失败"), "first load failed: " + tb.textContent);
  assert(!tb.textContent.includes("暂无"), "a failure is not an empty list");

  archive = () => OK({ ok: true, rows: [{ no: "A1", symbol: "AAPL", ib_order_id: 501, perm_id: 801, side: "BUY", qty: 10, limit_price: 45, status: "Filled" }] });
  tb.querySelector("[data-ord-arch-retry]").click(); await settle(env);
  assert(tb.textContent.includes("AAPL") && !tb.textContent.includes("加载失败"), "retry: " + tb.textContent);

  archive = () => Promise.reject(new Error("offline"));
  B.setOrdersView({ order_mode: "archive" }); await settle(env);
  assert(tb.textContent.includes("AAPL"), "rows already on screen must stay");
  assert(tb.textContent.includes("加载失败") && tb.querySelector("[data-ord-arch-retry]"));

  // 换了筛选再失败：旧的那批不符合新筛选，不能留着
  B.setOrdersView({ order_mode: "archive", order_status: "Cancelled" }); await settle(env);
  assert(!tb.textContent.includes("AAPL") && tb.textContent.includes("加载失败"));

  archive = () => OK({ ok: true, rows: [] });
  B.setOrdersView({ order_mode: "archive" }); await settle(env);
  assert(tb.textContent.includes("暂无") && !tb.textContent.includes("加载失败"));
  console.log("ARCHIVE_OK");
""",
        "ARCHIVE_OK",
    )


def test_order_timeline_load_failure():
    _run_node(
        FAIL
        + r"""
  const env = createDomEnv();
  env.addEl(env.bodyEl, "ASIDE", "books-side");
  env.addEl(env.bodyEl, "DIV", "books-detail-slot");
  env.addEl(env.bodyEl, "DIV", "books-split");
  let history = FAIL_500;
  env.setFetch(() => history());
  loadScripts(env, ["desk-core.js", "desk-ui.js", "desk-books-orders.js"]);
  const H = env.win.DeskOrdersHelper;
  H.openOrderHistoryDrawer({ ib_order_id: 101, perm_id: 1, symbol: "AAPL" }); await settle(env);
  const slot = env.doc.getElementById("books-history-slot");
  assert(slot.textContent.includes("加载失败") && !slot.textContent.includes("暂无"), slot.textContent);

  const good = () => OK({ symbol: "AAPL", ib_order_id: 101, timeline: [{ at: "2026-12-08T10:00:00Z", event: "改价到 190" }] });
  history = good;
  slot.onclick({ target: slot.querySelector(".dui-error [data-ord-h-refresh]") }); await settle(env);
  assert(slot.textContent.includes("改价到 190") && !slot.textContent.includes("加载失败"));

  history = FAIL_500;
  slot.onclick({ target: slot.querySelector("[data-ord-h-refresh]") }); await settle(env);
  assert(slot.textContent.includes("改价到 190"), "records already on screen must stay");
  assert(slot.textContent.includes("加载失败"));

  // 自动重读失败也说出来，恢复后提示消失
  history = good; H.refreshHistoryIfOpen({ symbol: "AAPL" }); await settle(env);
  assert(!slot.textContent.includes("加载失败"));

  history = () => OK({ symbol: "AAPL", timeline: [] });
  H.openOrderHistoryDrawer({ ib_order_id: 102, perm_id: 2, symbol: "AAPL" }); await settle(env);
  assert(slot.textContent.includes("暂无") && !slot.textContent.includes("加载失败"));
  console.log("TIMELINE_OK");
""",
        "TIMELINE_OK",
    )


def test_news_load_failure():
    _run_node(
        FAIL
        + r"""
  const env = createDomEnv();
  env.win.location.hash = "#news";
  const page = env.addEl(env.bodyEl, "SECTION", "page-news");
  const tbl = env.addEl(env.addEl(page, "DIV", "news-scroll"), "TABLE", "news-table");
  const tb = env.addEl(tbl, "TBODY", "news-body");
  let news = FAIL_500;
  env.setFetch((url) => url.startsWith("/api/news") ? news() : OK({ ok: true }));
  loadScripts(env, ["page-lifecycle.js", "desk-core.js", "news.js"]);
  const N = env.win.NewsPage;
  N.onPage("news"); await settle(env);
  assert(tb.textContent.includes("加载失败") && !tb.textContent.includes("暂无"), tb.textContent);

  news = () => OK({ ok: true, items: [{ item_key: "k1", title: "Sample headline", source: "Demo", published_at: "2026-12-08T10:00:00Z" }] });
  tb.querySelector("[data-news-retry]").click(); await settle(env);
  assert(tb.textContent.includes("Sample headline") && !tb.textContent.includes("加载失败"));

  news = () => OK({ ok: false, error: "新闻源没有返回", items: [] });
  N.onPage("picks"); N.onPage("news"); await settle(env);
  assert(tb.textContent.includes("加载失败：新闻源没有返回"), tb.textContent);
  assert(tb.textContent.includes("Sample headline"), "news already read must stay");

  news = () => OK({ ok: true, items: [] });
  env.win.PageLifecycle.cache("news").clear();
  tb.querySelector("[data-news-retry]").click(); await settle(env);
  assert(tb.textContent.includes("暂无新闻") && !tb.textContent.includes("加载失败"), tb.textContent);
  console.log("NEWS_OK");
""",
        "NEWS_OK",
    )
