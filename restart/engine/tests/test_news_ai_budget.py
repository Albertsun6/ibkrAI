"""新闻 AI 不能对处理不了的条目反复花钱：字符串编号照收，同一条失败 3 次停 6 小时，标题原样返回算完成，每天有上限。"""

import json
import logging

import pytest

from ibkr_engine.news.analyze import LlmAnalyzer
from ibkr_engine.news.items import NewsItem
from ibkr_engine.news.translate import NewsTranslator

HOUR = 3600.0


@pytest.fixture(autouse=True)
def _llm(monkeypatch):
    monkeypatch.setenv("IBKR_ENGINE_NEWS_LLM_API_KEY", "sk-test-secret")
    monkeypatch.setenv("IBKR_ENGINE_NEWS_LLM_BASE", "https://llm.example/v1")
    monkeypatch.setenv("IBKR_ENGINE_NEWS_LLM_MODEL", "test-model")
    monkeypatch.delenv("IBKR_ENGINE_NEWS_FIXTURE", raising=False)


class Client:
    """假模型：reply(第几次调用) 给出模型回的文字。"""

    def __init__(self, reply):
        self.reply, self.calls = reply, 0

    def post(self, url, headers, json, timeout):
        self.calls += 1
        content = self.reply(self.calls)
        if isinstance(content, Exception):
            raise content

        class Response:
            status_code = 200

            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "choices": [{"message": {"content": content}}],
                    "candidates": [{"content": {"parts": [{"text": content}]}}],
                }

        return Response()


def held(n=0, title="Example Corp files paperwork"):
    item = NewsItem(f"{title} {n}", "Demo", "", "Plain text.", f"https://example.test/{n}")
    item.relevant = True
    item.buckets = ["position"]
    item.matches = [{"symbol": "AAPL", "buckets": ["position"], "via": "symbol"}]
    return item


def use_gemini(monkeypatch):
    monkeypatch.delenv("IBKR_ENGINE_NEWS_LLM_API_KEY")
    monkeypatch.setenv("IBKR_ENGINE_FEATURE_AI", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "gm-test-secret")


def test_analysis_accepts_string_ids(tmp_path):
    client = Client(lambda _n: '[{"id": "0", "stance": "bearish", "symbols": ["AAPL"], "reason": "样例理由。"}]')
    item = held()
    LlmAnalyzer(client=client, data_dir=tmp_path).annotate([item])
    assert item.analysis["via"] == "llm"


@pytest.mark.parametrize("provider", ["openai", "gemini"])
def test_translation_accepts_string_ids(tmp_path, monkeypatch, provider):
    if provider == "gemini":
        use_gemini(monkeypatch)
    client = Client(lambda _n: '[{"id": "0", "title_zh": "示例公司提交文件", "summary_zh": "普通文字。"}]')
    item = held()
    NewsTranslator(tmp_path, client=client).apply([item])
    assert item.title_zh == "示例公司提交文件"


@pytest.mark.parametrize("reply", ["[]", "sorry, no json"])
def test_analysis_stops_after_three_failures_then_tries_again(tmp_path, reply):
    client = Client(lambda _n: reply)
    analyzer = LlmAnalyzer(client=client, data_dir=tmp_path)
    for _ in range(10):
        item = held()
        analyzer.annotate([item])
        assert item.analysis["via"] == "rule"
        assert item.analysis["ai_stage"] == "done"
        analyzer._down_until = 0.0  # 不等 120 秒的整体暂停
    assert client.calls == 3
    # 别的条目不受影响
    analyzer.annotate([held(1)])
    assert client.calls == 4
    # 重新建一个分析器（单条解读那条路会这样）也记得
    LlmAnalyzer(client=client, data_dir=tmp_path).annotate([held()])
    assert client.calls == 4
    # 过了 6 小时再试
    now = analyzer.budget.now()
    analyzer.budget.now = lambda: now + 6 * HOUR + 60
    analyzer._down_until = 0.0
    analyzer.annotate([held()])
    assert client.calls == 5


@pytest.mark.parametrize("provider", ["openai", "gemini"])
def test_translation_stops_after_three_failures(tmp_path, monkeypatch, provider):
    if provider == "gemini":
        use_gemini(monkeypatch)
    client = Client(lambda _n: "[]")
    translator = NewsTranslator(tmp_path, client=client)
    for _ in range(10):
        translator.apply([held()])
    assert client.calls == 3


def test_outage_is_not_blamed_on_the_item(tmp_path):
    """连不上是服务的事，恢复后马上能用，不能让每条都停 6 小时。"""
    client = Client(lambda n: RuntimeError("down") if n <= 4 else '[{"id": 0, "stance": "neutral", "reason": "样例理由。"}]')
    analyzer = LlmAnalyzer(client=client, data_dir=tmp_path)
    for _ in range(4):
        analyzer.annotate([held()])
        analyzer._down_until = 0.0
    item = held()
    analyzer.annotate([item])
    assert item.analysis["via"] == "llm"


def test_translation_outage_waits_before_retrying(tmp_path):
    client = Client(lambda _n: RuntimeError("down"))
    translator = NewsTranslator(tmp_path, client=client)
    for _ in range(5):
        translator.apply([held()])
    assert client.calls == 1


@pytest.mark.parametrize("provider", ["openai", "gemini"])
def test_title_returned_as_is_counts_as_done(tmp_path, monkeypatch, provider):
    if provider == "gemini":
        use_gemini(monkeypatch)
    item = NewsItem("NVIDIA GTC 2026", "Demo", "", "Keynote at 10 AM.", "https://example.test/gtc")
    client = Client(lambda _n: '[{"id": 0, "title_zh": "NVIDIA GTC 2026", "summary_zh": "上午 10 点主题演讲。"}]')
    NewsTranslator(tmp_path, client=client).apply([item])
    assert (item.title_zh, item.summary_zh) == ("NVIDIA GTC 2026", "上午 10 点主题演讲。")
    again = NewsItem("NVIDIA GTC 2026", "Demo", "", "Keynote at 10 AM.", "https://example.test/gtc")
    NewsTranslator(tmp_path, client=client).apply([again])
    assert client.calls == 1
    assert again.summary_zh == "上午 10 点主题演讲。"


def test_daily_cap_shared_by_analysis_and_translation(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("IBKR_ENGINE_NEWS_AI_DAILY_MAX", "4")
    ok = Client(lambda _n: '[{"id": 0, "stance": "bullish", "reason": "样例理由。", "title_zh": "示例标题", "summary_zh": "示例。"}]')
    analyzer = LlmAnalyzer(client=ok, data_dir=tmp_path)
    translator = NewsTranslator(tmp_path, client=ok)
    with caplog.at_level(logging.WARNING, logger="ibkr_engine.news"):
        for n in range(6):
            translator.apply([held(n)])
            item = held(n)
            analyzer.annotate([item])
        # 重启后当天的次数还在
        late = held(99)
        LlmAnalyzer(client=ok, data_dir=tmp_path).annotate([late])
    assert ok.calls == 4
    assert item.analysis["via"] == late.analysis["via"] == "rule"
    assert late.analysis["ai_stage"] == "done"
    lines = [r.getMessage() for r in caplog.records if "上限" in r.getMessage()]
    assert len(lines) == 1, lines
    assert "4" in lines[0]
    # 第二天重新计
    now = analyzer.budget.now()
    analyzer.budget.now = lambda: now + 24 * HOUR
    analyzer.annotate([late])
    assert late.analysis["via"] == "llm"


def test_daily_cap_defaults_to_500(tmp_path, monkeypatch):
    monkeypatch.delenv("IBKR_ENGINE_NEWS_AI_DAILY_MAX", raising=False)
    client = Client(lambda _n: '[{"id": 0, "stance": "bullish", "reason": "样例理由。"}]')
    analyzer = LlmAnalyzer(client=client, data_dir=tmp_path)
    for n in range(505):
        analyzer.annotate([held(n)])
    assert client.calls == 500
    assert "sk-test-secret" not in json.dumps([p.read_text(encoding="utf-8") for p in tmp_path.glob("*.json")])


def test_single_analysis_says_why_it_fell_back(tmp_path, monkeypatch):
    monkeypatch.setenv("IBKR_ENGINE_NEWS_AI_DAILY_MAX", "1")
    good = Client(lambda _n: '[{"id": 0, "stance": "bullish", "reason": "样例理由。"}]')
    analyzer = LlmAnalyzer(client=good, data_dir=tmp_path)
    assert "ai_note" not in analyzer.analyze_single_item(held(1), full_text="正文")
    assert "次数" in analyzer.analyze_single_item(held(2), full_text="正文")["ai_note"]
    monkeypatch.setenv("IBKR_ENGINE_NEWS_AI_DAILY_MAX", "9")
    broken = LlmAnalyzer(client=Client(lambda _n: "[]"), data_dir=tmp_path)
    out = broken.analyze_single_item(held(3), full_text="正文")
    assert out["via"] == "rule" and out["ai_note"]
    monkeypatch.delenv("IBKR_ENGINE_NEWS_LLM_API_KEY")
    assert "没配" in LlmAnalyzer(data_dir=tmp_path).analyze_single_item(held(4))["ai_note"]
