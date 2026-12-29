"""新闻页开着时自己更新，不打断正在看的；AI 解读没成要说原因。"""

from types import SimpleNamespace

import pytest

from ibkr_engine.news.analyze import LlmAnalyzer
from ibkr_engine.news.items import NewsItem
from ibkr_engine.news.match import build_universe
from ibkr_engine.news.monitor import NewsMonitor
from ibkr_engine.news.service import NewsService
from test_frontend_interaction_stability import _run_node

SETUP = r"""
  const env = createDomEnv();
  env.win.location.hash = "#news";
  const page = env.addEl(env.bodyEl, "SECTION", "page-news");
  const scroller = env.addEl(page, "DIV", "news-scroll");
  scroller.scrollTop = 0;
  const tb = env.addEl(env.addEl(scroller, "TABLE", "news-table"), "TBODY", "news-body");
  env.doc.createTextNode = (text) => new env.TextNode(text);
  Object.defineProperty(env.ElementNode.prototype, "nextElementSibling", { get() {
    const kids = this.parentNode ? this.parentNode.children : [];
    return kids[kids.indexOf(this) + 1] || null;
  } });
  // 每行高 30，隐藏的不占地方
  env.ElementNode.prototype.getBoundingClientRect = function () {
    let y = 0;
    if (this.parentNode === tb) {
      y = -scroller.scrollTop;
      for (const el of tb.children) { if (el === this) break; if (!el.hidden) y += 30; }
    }
    return { top: y };
  };
  const OK = (body) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) });
  const settle = async () => { for (let i = 0; i < 6; i++) await env.flushMicrotasks(); };
  const story = (n, more) => Object.assign({ item_key: "k" + n, id: "k" + n, title: "Headline " + n, title_zh: "标题" + n, source: "Demo", published_at: "2026-12-08T10:00:00Z",
    analysis: { via: "rule", stance: "neutral", reason: "规则理由" + n, ai_stage: "done" } }, more || {});
  let items = [story(1), story(2), story(3)];
  const urls = [];
  let news = () => OK({ ok: true, items: JSON.parse(JSON.stringify(items)) });
  let analyze = null, article = null;
  env.setFetch((url) => {
    urls.push(url);
    if (url.startsWith("/api/news/analyze")) return analyze();
    if (url.startsWith("/api/news/article")) return article();
    return url.startsWith("/api/news") ? news() : OK({ ok: true });
  });
  loadScripts(env, ["page-lifecycle.js", "desk-core.js", "news.js"]);
  const N = env.win.NewsPage;
  const row = (k) => tb.querySelectorAll(".news-row").find((r) => r.getAttribute("data-news-item-key") === k);
  const open = (k) => row(k).getAttribute("aria-expanded") === "true" && !row(k).nextElementSibling.hidden;
  const detail = (k) => row(k).nextElementSibling;
  const feeds = () => urls.filter((u) => u.split("?")[0] === "/api/news").length;
  N.onPage("news"); await settle();
"""


def test_news_page_refreshes_itself_without_disturbing_reading():
    _run_node(
        SETUP
        + r"""
  row("k2").click();
  detail("k2").querySelector(".news-en-toggle").click();
  article = () => OK({ ok: true, full_available: true, content_zh: "全文内容".repeat(20) });
  detail("k2").querySelector("[data-news-load-full]").click(); await settle();
  const speak = detail("k2").querySelector("[data-news-row-speak-key]");
  row("k2").focus();
  scroller.scrollTop = 35;
  assert.strictEqual(feeds(), 1);

  // 没变化：一个节点都不换
  const same = tb.children.slice();
  env.advanceTime(30000); await settle();
  assert.strictEqual(feeds(), 2, "should reread after 30s");
  assert(!urls.some((u) => u.includes("refresh=1")), "the timer must not force the sources");
  assert(tb.children.every((el, i) => el === same[i]));

  // 上面来了一条，正在看的这条内容也变了
  items = [story(4), story(1), story(2, { title_zh: "标题2 更新" }), story(3)];
  env.advanceTime(30000); await settle();
  assert(tb.textContent.includes("标题4") && row("k2").textContent.includes("标题2 更新"), tb.textContent);
  assert(open("k2") && !open("k1"));
  assert(!detail("k2").querySelector(".news-en").hidden, "English stays open");
  assert(detail("k2").textContent.includes("全文内容"), "loaded full text stays");
  assert(detail("k2").querySelector("[data-news-load-full]").textContent.includes("收起"));
  assert.strictEqual(detail("k2").querySelector("[data-news-row-speak-key]"), speak, "a playing button must stay usable");
  assert.strictEqual(env.doc.activeElement, row("k2"));
  assert.strictEqual(scroller.scrollTop, 65, "the row being read must not move");

  // 自动更新失败：说一声，内容还在
  news = () => Promise.reject(new Error("offline"));
  env.advanceTime(30000); await settle();
  assert(tb.textContent.includes("加载失败") && open("k2"));

  // 看不见时停，回来接着；离开这一页也停；再进来只有一个定时器
  const flip = (hidden) => { env.doc.hidden = hidden; env.dispatchEvent(env.doc.documentElement, { type: "visibilitychange" }); };
  news = () => OK({ ok: true, items });
  let n = feeds();
  flip(true); env.advanceTime(120000); await settle();
  assert.strictEqual(feeds(), n, "hidden page must not poll");
  flip(false); env.advanceTime(30000); await settle();
  assert.strictEqual(feeds(), n + 1);
  N.onPage("picks"); n = feeds(); env.advanceTime(120000); await settle();
  assert.strictEqual(feeds(), n);
  N.onPage("news"); await settle(); N.onPage("news"); await settle();
  n = feeds(); env.advanceTime(30000); await settle();
  assert.strictEqual(feeds(), n + 1);
  console.log("LIVE_OK");
""",
        "LIVE_OK",
    )


def test_ai_reading_result_and_reason():
    _run_node(
        SETUP
        + r"""
  const ai = (k) => detail(k).querySelector("[data-news-ai-key]");
  row("k1").click();

  analyze = () => Promise.resolve({ ok: false, status: 429, json: () => Promise.resolve({ ok: false, error: "AI 分析请求过于频繁，请稍后再试" }) });
  ai("k1").click();
  assert(ai("k1").disabled && open("k1"));
  await settle();
  assert(detail("k1").textContent.includes("AI 解读失败：AI 分析请求过于频繁"), detail("k1").textContent);
  assert(open("k1") && !ai("k1").disabled);

  analyze = () => OK({ ok: true, analysis: { via: "rule", stance: "neutral", reason: "规则理由1", ai_stage: "done" }, ai_note: "今天的 AI 次数用完了" });
  ai("k1").click(); await settle();
  assert(open("k1"));
  assert(detail("k1").textContent.includes("改用规则：今天的 AI 次数用完了"), detail("k1").textContent);
  assert(detail("k1").querySelectorAll(".fn-via").some((el) => el.textContent === "规则"));

  analyze = () => OK({ ok: true, analysis: { via: "llm", stance: "bullish", reason: "模型理由", ai_stage: "done" }, ai_note: "" });
  ai("k1").click(); await settle();
  assert(open("k1"), "stays open after success");
  assert(detail("k1").textContent.includes("模型理由") && detail("k1").textContent.includes("AI解读"));
  assert(!detail("k1").textContent.includes("改用规则"));

  analyze = () => Promise.reject(new Error("offline"));
  ai("k1").click(); await settle();
  assert(detail("k1").textContent.includes("AI 解读失败") && !ai("k1").disabled);
  console.log("AI_OK");
""",
        "AI_OK",
    )


def test_failed_reading_keeps_an_earlier_ai_conclusion(tmp_path, monkeypatch):
    monkeypatch.setenv("IBKR_ENGINE_NEWS_LLM_API_KEY", "sk-test-secret")
    monkeypatch.setenv("IBKR_ENGINE_NEWS_LLM_BASE", "https://llm.example/v1")
    monkeypatch.setenv("IBKR_ENGINE_NEWS_LLM_MODEL", "test-model")
    monkeypatch.setenv("IBKR_ENGINE_NEWS_AI_DAILY_MAX", "0")
    monkeypatch.delenv("IBKR_ENGINE_NEWS_FIXTURE", raising=False)
    item = NewsItem("Example Corp files paperwork", "Demo", "", "Plain text.", "https://example.test/1")
    item.analysis = {"via": "llm", "stance": "bullish", "reason": "模型理由"}
    out = LlmAnalyzer(client=object(), data_dir=tmp_path).analyze_single_item(item, full_text="正文")
    assert out["reason"] == "模型理由" and "次数" in out["ai_note"]
    assert item.analysis["via"] == "llm"


@pytest.mark.parametrize("holding", [True, False])
@pytest.mark.parametrize("through", ["monitor", "service"])
def test_requested_ai_reading_survives_the_next_refresh(tmp_path, monkeypatch, holding, through):
    """点出来的 AI 结论要留住：后台每轮重算、页面每 30 秒重读，都不能把它换回规则或清空。"""
    monkeypatch.setenv("IBKR_ENGINE_NEWS_LLM_API_KEY", "sk-test-secret")
    monkeypatch.setenv("IBKR_ENGINE_NEWS_LLM_BASE", "https://llm.example/v1")
    monkeypatch.setenv("IBKR_ENGINE_NEWS_LLM_MODEL", "test-model")
    monkeypatch.setenv("IBKR_ENGINE_NEWS_AI_DAILY_MAX", "1")
    monkeypatch.delenv("IBKR_ENGINE_NEWS_FIXTURE", raising=False)

    class Client:
        def post(self, *_a, **_k):
            body = {"choices": [{"message": {"content": '[{"id": 0, "stance": "bullish", "reason": "样例模型理由。"}]'}}]}
            return SimpleNamespace(raise_for_status=lambda: None, json=lambda: body)

    title = "AAPL opens a new office" if holding else "Local bakery opens a new shop"
    rows = [{"symbol": "AAPL", "name_zh": "苹果"}]
    fetcher = lambda _u: ([NewsItem(title, "Demo", "2026-12-08T10:00:00Z", "Plain text.", "https://example.test/1")], [])  # noqa: E731
    analyzer = LlmAnalyzer(client=Client(), data_dir=tmp_path)
    idle = SimpleNamespace(apply=lambda items: None, apply_cached=lambda items: [])
    if through == "monitor":
        monitor = NewsMonitor(data_dir=tmp_path, get_readonly_universe=lambda: build_universe(rows, [], []), fetcher=fetcher, analyzer=analyzer, translator=idle)
        read, find = monitor.step_once, monitor.find_item
    else:
        monkeypatch.setattr("ibkr_engine.news.service.universe_from_engine", lambda _e: build_universe(rows, [], []))
        service = NewsService(tmp_path, fetcher=fetcher, analyzer=analyzer, translator=idle)
        monitor, read, find = None, (lambda: service.feed(None)), service.find_item
    monkeypatch.setattr(analyzer, "enrich_batch", lambda *_a, **_k: [])
    key = read()["items"][0]["item_key"]
    result = analyzer.analyze_single_item(find(key), full_text="更长的正文")
    assert result["via"] == "llm"
    if monitor is not None:
        monitor.apply_item_analysis(key, result)
    for _ in range(2):
        shown = read()["items"][0]["analysis"]
        assert shown and shown["via"] == "llm" and shown["reason"] == "样例模型理由。", shown
