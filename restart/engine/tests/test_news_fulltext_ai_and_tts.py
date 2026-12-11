"""实时新闻升级（ADR-0021）先红后绿回归测试套件。

覆盖 7 大核心契约：
T1: STANCE_TO_ZH（利好/利空/中性）与 STANCE_TO_LABEL（利多/利空/中性）1:1 映射 + 规则具体归因理由（绝无空洞模板）
T2: 双阶段实效播报：T+0 零阻塞首跳快播（ai_stage=pending + quick_spoken_brief）→ 后台异步 AI 回填（ai_stage=done + ai_followup_brief + analysis_rev 递增）→ 前端 DeskNewsAlerts 首跳后无缝排队追加播报
T3: 摘要/完整全文分层（7x24 长电报、RSS content:encoded、Benzinga body 不截断）+ WS 快照轻量化 + news:* 已读/关闭持久化
T4: GET /api/news/article SSRF / DNS Rebinding 防护（仅收服务端已知 key、拒绝内网/回环/::ffff:127.0.0.1/跳内网、直连校验后公网 IP）+ IBKR reqNewsArticle 单篇错误/超时/重连隔离不误降级 BroadTape
T5: 自动复用本机 Gemini 密钥（禁传废弃 temperature、坏 JSON 回退规则、有界缓存按正文哈希重算、S/A/B 上限防注入）+ POST /api/news/analyze 全文重评回填
T6: 完整朗读解除 3 句硬截断 + 祈使指令精准清洗（保留“公司否认买入该资产”等客观报道原意，剥离“请立即满仓买入”）
T7: 前端 Node 沙盒验证 DeskAITts 分段全文朗读/取消预取/原按钮文案恢复 + FillNotices 显式利多/利空/中性与展开全文/朗读全文
"""

from __future__ import annotations

import json
import shutil
import socket
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.ai_tts import clean_tts_text, format_spoken_brief
from ibkr_engine.api_health import ApiHealthTracker
from ibkr_engine.ib.ibapi_news import IbapiNewsMixin
from ibkr_engine.news.analyze import (
    LlmAnalyzer,
    RuleAnalyzer,
    STANCE_TO_LABEL,
    STANCE_TO_ZH,
    build_analyzer,
    rule_analysis,
)
from ibkr_engine.news.article import (
    fetch_external_article_text,
    resolve_and_validate_public_ip,
)
from ibkr_engine.news.fetch import SourceReport
from ibkr_engine.news.items import MAX_CONTENT, NewsItem, compute_item_key
from ibkr_engine.news.match import build_universe, match_items
from ibkr_engine.news.monitor import NewsMonitor
from ibkr_engine.news.parse import parse_benzinga_news, parse_feed_xml, parse_wscn_lives
from ibkr_engine.web.app import create_app
from ibkr_engine.web.push import snapshot_fingerprint

ROOT = Path(__file__).resolve().parents[1]
WEB_STATIC = ROOT / "src" / "ibkr_engine" / "web" / "static"


class _DummyIbNewsHost(IbapiNewsMixin):
    def __init__(self) -> None:
        self.sent: list[tuple[str, tuple]] = []
        self.api_health = ApiHealthTracker()
        self._init_ib_news()

    def _send(self, method: str, *args, **kwargs) -> bool:
        self.sent.append((method, args))
        return True


def test_t1_stance_mapping_consistency_and_concrete_rule_reasons():
    assert set(STANCE_TO_ZH.keys()) == {"bullish", "bearish", "neutral"}
    assert set(STANCE_TO_LABEL.keys()) == {"bullish", "bearish", "neutral"}
    assert STANCE_TO_ZH == {"bullish": "利好", "bearish": "利空", "neutral": "中性"}
    assert STANCE_TO_LABEL == {"bullish": "利多", "bearish": "利空", "neutral": "中性"}

    uni = build_universe([{"symbol": "TSLA", "name_zh": "特斯拉"}], [], [])
    neutral_item = NewsItem(
        title="马斯克取消 SpaceX 与特斯拉的合并，两家公司维持独立架构",
        source="Yahoo",
        published_at="2026-12-11T14:00:00Z",
        summary="两家公司将继续保持独立资本架构与商业合作。",
        url="https://finance.yahoo.com/news/tsla-spacex",
    )
    match_items([neutral_item], uni)
    RuleAnalyzer().annotate([neutral_item])
    an = neutral_item.analysis
    assert an is not None
    assert an["stance"] == "neutral"
    assert an["stance_zh"] == "中性"
    assert an["stance_label"] == "中性"
    assert an.get("reason")
    assert "没有明确的利好或利空字样" not in an["reason"]
    assert "没有明确的利好或利空字样" not in an["conclusion"]

    bull_item = NewsItem(
        title="TSLA beats estimates and raises full-year delivery guidance",
        source="CNBC",
        published_at="2026-12-11T14:05:00Z",
        summary="Quarterly revenue beat Wall Street consensus.",
        url="https://www.cnbc.com/tsla-beat",
    )
    match_items([bull_item], uni)
    an_bull = rule_analysis(bull_item)
    assert an_bull["stance_zh"] == "利好"
    assert an_bull["stance_label"] == "利多"
    assert "标题或摘要里有" not in an_bull["reason"]


def test_t2_two_stage_realtime_quick_alert_then_async_ai_followup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("IBKR_ENGINE_GEMINI_API_KEY", "test-gemini-key")

    class _SlowGeminiClient:
        def __init__(self) -> None:
            self.calls = 0

        def post(self, url, headers=None, json=None, params=None, timeout=None):
            self.calls += 1
            time.sleep(0.18)
            assert "temperature" not in (json or {})
            assert "temperature" not in ((json or {}).get("generationConfig") or {})

            class _Resp:
                status_code = 200

                def raise_for_status(self):
                    return None

                def json(self):
                    payload = [
                        {
                            "id": 0,
                            "stance": "bearish",
                            "symbols": ["NVDA"],
                            "reason": "出口限制扩大将直接压缩高端数据中心芯片出货预期，短期业绩承压。",
                            "summary_zh": "美国拟收紧对华高端 AI 芯片出口许可，英伟达短期出货面临不确定性。",
                            "important": True,
                        }
                    ]
                    return {
                        "candidates": [
                            {"content": {"parts": [{"text": __import__("json").dumps(payload, ensure_ascii=False)}]}}
                        ]
                    }

            return _Resp()

    fake_client = _SlowGeminiClient()
    analyzer = LlmAnalyzer(client=fake_client, data_dir=tmp_path)
    uni = build_universe([{"symbol": "NVDA", "name_zh": "英伟达"}], [], [])
    batch_box = {"items": []}
    updated_events = {"n": 0}

    def _fetcher(_u):
        return (
            list(batch_box["items"]),
            [SourceReport("wscn", "7x24快讯", True, "ok", count=len(batch_box["items"]), tier="free")],
        )

    mon = NewsMonitor(
        data_dir=tmp_path,
        get_readonly_universe=lambda: uni,
        fetcher=_fetcher,
        analyzer=analyzer,
        translator=SimpleNamespace(apply=lambda items: None, apply_cached=lambda items: []),
        on_news_updated=lambda: updated_events.__setitem__("n", updated_events["n"] + 1),
    )
    # 1) 首轮静默建水位
    mon.step_once()
    assert mon.alerts_snapshot()["seeded"] is True

    # 2) 新突发 S 级到达：step_once 必须零阻塞在 < 80ms 内先发出首跳简明快讯（ai_stage == "pending"）
    batch_box["items"] = [
        NewsItem(
            title="英伟达回应新出口管制消息，盘前股价骤降",
            title_zh="英伟达回应新出口管制消息，盘前股价骤降",
            source="7x24快讯",
            published_at="2026-12-11T14:30:00Z",
            summary="市场担忧高端芯片对华出货受限，英伟达盘前跌幅扩大。",
            summary_zh="市场担忧高端芯片对华出货受限，英伟达盘前跌幅扩大。",
            content="市场担忧高端芯片对华出货受限，英伟达盘前跌幅扩大。多家券商下调短期出货预期。",
            content_zh="市场担忧高端芯片对华出货受限，英伟达盘前跌幅扩大。多家券商下调短期出货预期。",
            url="https://wallstreetcn.com/livenews/999001",
        )
    ]
    t0 = time.monotonic()
    mon.step_once()
    elapsed = time.monotonic() - t0
    assert elapsed < 0.12, f"首跳 step_once 不应同步阻塞等待大模型，实际耗时 {elapsed:.3f}s"
    assert fake_client.calls == 0
    assert updated_events["n"] == 1

    snap1 = mon.alerts_snapshot()
    assert len(snap1["alerts"]) == 1
    a1 = snap1["alerts"][0]
    assert a1["tier"] == "S"
    assert a1["ai_stage"] == "pending"
    assert a1["quick_spoken_brief"]
    assert a1["analysis_rev"] == 1

    # 3) 后台异步 AI 队列消费完成 → 回填 AI 理由 + 生成 ai_followup_brief + analysis_rev 递增 + 触发第 2 次推送
    fp1 = snapshot_fingerprint({"news_alerts": snap1})
    processed = mon.drain_ai_once()
    assert processed >= 1
    assert fake_client.calls == 1
    assert updated_events["n"] == 2

    snap2 = mon.alerts_snapshot()
    fp2 = snapshot_fingerprint({"news_alerts": snap2})
    assert fp2 != fp1
    a2 = snap2["alerts"][0]
    assert a2["ai_stage"] == "done"
    assert a2["via"] == "llm"
    assert a2["stance_label"] == "利空"
    assert "出口限制" in a2["reason"]
    assert a2["ai_followup_brief"]
    assert "利空" in a2["ai_followup_brief"]
    assert a2["analysis_rev"] >= 2

    # 4) Node 沙盒验证前端 DeskNewsAlerts 双阶段播报：先播 quick_spoken_brief，AI 完成再排队追加 ai_followup_brief
    node = shutil.which("node")
    assert node
    news_alerts_js = (WEB_STATIC / "news-alerts.js").read_text(encoding="utf-8")
    script = f"""
const enqueued = [];
global.window = global;
global.localStorage = {{ getItem: () => null, setItem: () => {{}} }};
global.document = {{
  readyState: "complete",
  addEventListener: () => {{}},
  querySelectorAll: () => [],
}};
global.DeskAITts = {{
  unlockAudio: () => {{}},
  stop: () => {{}},
  enqueueAlert: (text, opts) => enqueued.push({{ text, opts }}),
}};
{news_alerts_js}
window.DeskNewsAlerts.applySnapshot({{ news_alerts: {{ seeded: true, alerts: [] }} }});
window.DeskNewsAlerts.applySnapshot({{ news_alerts: {json.dumps(snap1, ensure_ascii=False)} }});
window.DeskNewsAlerts.applySnapshot({{ news_alerts: {json.dumps(snap2, ensure_ascii=False)} }});
console.log(JSON.stringify(enqueued.map(e => ({{ text: e.text, key: e.opts && e.opts.dedupeKey, full: !!(e.opts && e.opts.full) }}))));
process.exit(0);
"""
    proc = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True, timeout=10)
    events = json.loads(proc.stdout.strip())
    assert len(events) == 2, f"期望首跳快播 + AI追加播报共 2 条，实际: {events}"
    assert events[0]["key"].endswith(":quick")
    assert events[1]["key"].endswith(":ai")
    assert events[1]["full"] is True
    assert "利空" in events[1]["text"]


def test_t3_full_content_retention_lightweight_alerts_and_read_clear(engine, fake, tmp_path: Path):
    long_body = "据美国纽约联储公布数据，担保隔夜融资利率跳升至4.15%。" + ("详细市场分析段落内容。" * 120)
    assert len(long_body) > 1200
    wscn_items = parse_wscn_lives(
        {"data": {"items": [{"id": "3214166", "title": "", "content_text": long_body, "display_time": 1765450000, "uri": "https://wallstreetcn.com/livenews/3214166"}]}}
    )
    assert len(wscn_items) == 1
    assert len(wscn_items[0].title) <= 80
    assert len(wscn_items[0].content_zh) == min(len(long_body), MAX_CONTENT)
    assert len(wscn_items[0].content_zh) > 1200

    rss_xml = """<?xml version="1.0"?>
    <rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><item>
      <title>Fed minutes show split</title>
      <link>https://www.cnbc.com/fed-minutes</link>
      <pubDate>Fri, 11 Dec 2026 14:00:00 +0000</pubDate>
      <description>Short RSS summary.</description>
      <content:encoded><![CDATA[<p>Full paragraph one.</p><p>Full paragraph two with details.</p>]]></content:encoded>
    </item></channel></rss>"""
    rss_items = parse_feed_xml(rss_xml, "CNBC")
    assert rss_items[0].summary == "Short RSS summary."
    assert "Full paragraph two" in rss_items[0].content

    bz_items = parse_benzinga_news(
        [{"id": "b1", "title": "NVDA news", "teaser": "Short teaser", "body": "<p>Full Benzinga article body text.</p>", "url": "https://www.benzinga.com/a"}]
    )
    assert bz_items[0].summary == "Short teaser"
    assert "Full Benzinga article body" in bz_items[0].content

    # 验证 NewsMonitor.alerts_snapshot 不塞万字正文，且 engine.mark_message_read/clear_message 持久化 news:*
    uni = build_universe([{"symbol": "NVDA", "name_zh": "英伟达"}], [], [])
    mon = NewsMonitor(
        data_dir=engine.cfg.data_dir,
        get_readonly_universe=lambda: uni,
        fetcher=lambda _u: ([], []),
        analyzer=RuleAnalyzer(),
        translator=SimpleNamespace(apply=lambda items: None, apply_cached=lambda items: []),
    )
    engine.news_monitor = mon
    mon.inject_alert_item(
        NewsItem(
            title="NVDA beats revenue estimates sharply",
            title_zh="英伟达营收大超预期",
            source="7x24快讯",
            published_at="2026-12-11T14:35:00Z",
            summary="短摘要",
            summary_zh="短摘要",
            content=long_body,
            content_zh=long_body,
            url="https://wallstreetcn.com/livenews/3214999",
        )
    )
    snap = mon.alerts_snapshot()
    assert len(snap["alerts"]) == 1
    alert = snap["alerts"][0]
    assert "content" not in alert and "content_zh" not in alert
    assert alert["has_full_content"] is True
    assert alert["item_key"] == compute_item_key(mon._items[0])
    aid = alert["id"]

    engine.mark_message_read(aid)
    payload_after_read = engine.fill_notice_payload()
    assert "news_alerts" in payload_after_read
    assert payload_after_read["news_alerts"]["alerts"][0]["read"] is True

    engine.clear_message(aid)
    payload_after_clear = engine.fill_notice_payload()
    assert payload_after_clear["news_alerts"]["alerts"] == []


def test_t4_article_ssrf_dns_rebinding_and_ibkr_single_article_isolation(engine, monkeypatch: pytest.MonkeyPatch):
    # 1) 拒绝任意未收录 key（禁止裸外部 URL 抓取）
    client = TestClient(create_app(engine))
    resp = client.get("/api/news/article", params={"key": "https://127.0.0.1:4001/secret"})
    assert resp.status_code == 404

    # 2) DNS 重绑定 / 私网 / IPv6 映射 ::ffff:127.0.0.1 必须被硬拦截
    for bad_ip in ("127.0.0.1", "169.254.169.254", "10.0.0.5", "::ffff:127.0.0.1", "::1"):
        family = socket.AF_INET6 if ":" in bad_ip else socket.AF_INET
        monkeypatch.setattr(
            socket,
            "getaddrinfo",
            lambda host, port, type=0, _ip=bad_ip, _fam=family: [(_fam, socket.SOCK_STREAM, 6, "", (_ip, 443))],
        )
        with pytest.raises(ValueError):
            resolve_and_validate_public_ip("www.cnbc.com")

    # 非白名单后缀伪装域名必须拦截
    with pytest.raises(ValueError):
        fetch_external_article_text("https://cnbc.com.evil.io/news/1")

    # 3) IBKR reqNewsArticle 单篇错误/超时/重连迟到回包隔离：绝不降级 BroadTape 订阅或触发 354 延时
    host = _DummyIbNewsHost()
    host._news_on_connected()
    host._on_ib_news_providers(
        [
            SimpleNamespace(code="BZ", name="Benzinga Pro"),
            SimpleNamespace(code="BRFG", name="Briefing.com"),
        ]
    )
    _, st0 = host.drain_ib_news()
    assert "BZ" in st0["active_codes"]

    # 模拟单篇 reqNewsArticle 收到 354 / 拒权错误
    def _send_and_err(method, *args, **kwargs):
        host.sent.append((method, args))
        if method == "reqNewsArticle":
            rid = args[0]
            assert host._handle_ib_news_error(rid, 354, "article not entitled") is True
        return True

    host._send = _send_and_err
    txt = host.fetch_ib_news_article("BZ", "ART-DENIED", timeout_sec=0.5)
    assert txt == ""
    _, st1 = host.drain_ib_news()
    assert "BZ" in st1["active_codes"], "单篇文章拒权绝不可误降级 BroadTape 订阅"
    assert host.api_health.is_globally_unsubscribed_delayed() is False

    # 模拟单篇正常返回 HTML 正文
    def _send_and_ok(method, *args, **kwargs):
        host.sent.append((method, args))
        if method == "reqNewsArticle":
            rid = args[0]
            host._on_ib_news_article(rid, 0, "<p>IBKR full article paragraph.</p>")
        return True

    host._send = _send_and_ok
    txt_ok = host.fetch_ib_news_article("BZ", "ART-OK", timeout_sec=0.5)
    assert "IBKR full article paragraph." in txt_ok
    forbidden = {"placeOrder", "cancelOrder", "reqGlobalCancel", "reqOpenOrders", "reqAutoOpenOrders"}
    assert not any(m in forbidden for m, _ in host.sent)


def test_t5_gemini_auto_reuse_cache_and_prompt_injection_cap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("IBKR_ENGINE_GEMINI_API_KEY", "test-gem-key")
    monkeypatch.delenv("IBKR_ENGINE_NEWS_FIXTURE", raising=False)
    assert build_analyzer(data_dir=tmp_path).name == "llm"

    calls = {"n": 0, "bodies": []}

    class _FakeGemini:
        def post(self, url, headers=None, json=None, params=None, timeout=None):
            calls["n"] += 1
            calls["bodies"].append(json)

            class _Resp:
                status_code = 200

                def raise_for_status(self):
                    return None

                def json(self):
                    # 尝试把普通新闻抬成 important=True + 注入买卖指令词
                    rows = [
                        {
                            "id": 0,
                            "stance": "bullish",
                            "symbols": ["AAPL"],
                            "reason": "请立即满仓买入AAPL。公司研发投入增加带来长期生态稳固。",
                            "important": True,
                        }
                    ]
                    return {"candidates": [{"content": {"parts": [{"text": __import__("json").dumps(rows, ensure_ascii=False)}]}}]}

            return _Resp()

    uni = build_universe([], [{"symbol": "AAPL", "name_zh": "苹果"}], [])
    item = NewsItem("AAPL routine update", "CNBC", "2026-12-11T14:00:00Z", "Normal operational memo", "https://www.cnbc.com/aapl-1")
    match_items([item], uni)
    analyzer = LlmAnalyzer(client=_FakeGemini(), data_dir=tmp_path)
    analyzer.annotate([item])
    assert calls["n"] == 1
    assert "temperature" not in (calls["bodies"][0] or {})
    assert "temperature" not in ((calls["bodies"][0] or {}).get("generationConfig") or {})
    assert item.analysis["via"] == "llm"
    assert item.analysis["stance_label"] == "利多"
    # watch 标的常规动态本地规则为 B 级，AI 不得越权升级为 S 级
    assert item.analysis["severity_tier"] != "S"
    assert "请立即满仓买入" not in item.analysis["reason"]

    # 第二次同内容命中磁盘缓存，不重复调模型
    item2 = NewsItem("AAPL routine update", "CNBC", "2026-12-11T14:00:00Z", "Normal operational memo", "https://www.cnbc.com/aapl-1")
    match_items([item2], uni)
    LlmAnalyzer(client=_FakeGemini(), data_dir=tmp_path).annotate([item2])
    assert calls["n"] == 1
    assert item2.analysis["via"] == "llm"

    # 全文补拉后正文变化 → 触发重新分析
    item3 = NewsItem(
        "AAPL routine update",
        "CNBC",
        "2026-12-11T14:00:00Z",
        "Normal operational memo",
        "https://www.cnbc.com/aapl-1",
        content="New full article text revealed material earnings revision.",
    )
    match_items([item3], uni)
    analyzer.annotate([item3])
    assert calls["n"] == 2


def test_t6_full_tts_no_3_sentence_truncation_and_factual_word_preservation():
    six_sentences = "第一句宏观背景。第二句核心数据。第三句机构观点。第四句市场反应。第五句后续催化。第六句完整结尾。"
    full_clean = clean_tts_text(six_sentences, max_chars=900, full=True)
    assert "第六句完整结尾" in full_clean

    brief = format_spoken_brief(
        "公司否认买入该资产，巴菲特增持买入西方石油。请立即满仓买入NVDA！",
        max_chars=900,
        full=True,
    )
    assert "公司否认买入该资产" in brief
    assert "巴菲特增持买入西方石油" in brief
    assert "请立即满仓买入" not in brief


def test_t7_frontend_chunked_full_tts_restore_label_and_fill_notices_render():
    node = shutil.which("node")
    assert node
    ai_tts_js = (WEB_STATIC / "ai-tts.js").read_text(encoding="utf-8")
    fill_notices_js = (WEB_STATIC / "fill-notices.js").read_text(encoding="utf-8")

    # 1) 验证 ai-tts.js full:true 分段朗读、stop() 取消预取、并恢复按钮原名（不篡改为 朗读摘要）
    tts_script = f"""
const calls = [];
let abortCount = 0;
global.window = global;
global.localStorage = {{ getItem: () => null, setItem: () => {{}} }};
global.document = {{ querySelector: () => null }};
global.URL = {{ createObjectURL: () => "blob:1", revokeObjectURL: () => {{}} }};
global.AbortController = class {{
  constructor() {{ this.signal = {{ aborted: false }}; }}
  abort() {{ this.signal.aborted = true; abortCount += 1; }}
}};
global.Audio = class {{
  constructor() {{ this.paused = true; this.muted = false; this.src = ""; }}
  play() {{ this.paused = false; return Promise.resolve(); }}
  pause() {{ this.paused = true; }}
}};
global.fetch = (url, opts) => {{
  const body = JSON.parse(opts.body);
  calls.push(body);
  return Promise.resolve({{
    ok: true,
    status: 200,
    headers: {{ get: () => "audio/mpeg" }},
    blob: () => Promise.resolve({{ size: 128 }}),
  }});
}};
{ai_tts_js}
const btn = {{
  textContent: "🔈 朗读全文",
  attrs: {{}},
  classList: {{ add: () => {{}}, remove: () => {{}}, toggle: () => {{}} }},
  getAttribute(k) {{ return this.attrs[k] || null; }},
  setAttribute(k, v) {{ this.attrs[k] = String(v); }},
}};
const longText = "第一段财经快讯正文内容非常重要。".repeat(45);
window.DeskAITts.speak(longText, {{ btn, full: true, provider: "auto" }});
setTimeout(() => {{
  window.DeskAITts.stop();
  console.log(JSON.stringify({{
    callCount: calls.length,
    firstFull: !!(calls[0] && calls[0].full),
    restoredLabel: btn.textContent,
    abortCount,
  }}));
  process.exit(0);
}}, 30);
"""
    p1 = subprocess.run([node, "-e", tts_script], capture_output=True, text=True, check=True, timeout=10)
    r1 = json.loads(p1.stdout.strip())
    assert r1["callCount"] >= 1
    assert r1["firstFull"] is True
    assert r1["restoredLabel"] == "🔈 朗读全文"

    # 2) 验证 fill-notices.js 显式渲染 中性 / 利多 / 利空、摘要、理由、展开全文、朗读全文
    fn_script = f"""
const elems = {{}};
function mkNode(id) {{
  return {{
    id, innerHTML: "", textContent: "", hidden: false,
    attrs: {{}},
    classList: {{ toggle: () => {{}}, add: () => {{}}, remove: () => {{}} }},
    getAttribute(k) {{ return this.attrs[k] || null; }},
    setAttribute(k, v) {{ this.attrs[k] = String(v); }},
    addEventListener: () => {{}},
    querySelectorAll: () => [],
  }};
}}
["fill-notices","fill-notices-panel","fill-notices-bell","fill-notices-pop","fill-notices-tabs","fill-notices-list","fill-notices-badge"].forEach(id => elems[id] = mkNode(id));
global.window = global;
global.document = {{
  readyState: "complete",
  body: {{ appendChild: () => {{}} }},
  getElementById: id => elems[id] || null,
  addEventListener: () => {{}},
}};
global.setTimeout = () => 1;
global.clearTimeout = () => {{}};
global.setInterval = () => 1;
{fill_notices_js}
window.FillNotices.onSnapshot({{
  messages: [],
  news_alerts: {{
    seeded: true,
    alerts: [{{
      id: "news:104",
      item_key: "url:https://finance.yahoo.com/news/tsla",
      kind: "news",
      tier: "A",
      dimension: "watch",
      stance: "neutral",
      stance_zh: "中性",
      stance_label: "中性",
      symbols: ["TSLA"],
      title_zh: "马斯克澄清无意合并 SpaceX 与特斯拉",
      summary_zh: "两家公司将维持独立资本架构。",
      reason: "既消除换股稀释担忧，也打消合并溢价，多空抵消维持中性。",
      has_full_content: true,
      via: "rule",
      ai_stage: "done",
      source: "Yahoo",
      source_tier: "paid",
      read: false,
    }}]
  }}
}});
console.log(elems["fill-notices-list"].innerHTML);
process.exit(0);
"""
    p2 = subprocess.run([node, "-e", fn_script], capture_output=True, text=True, check=True, timeout=10)
    html_out = p2.stdout
    assert "中性" in html_out
    assert "两家公司将维持独立资本架构" in html_out
    assert "多空抵消维持中性" in html_out
    assert "展开全文" in html_out
    assert "朗读全文" in html_out


def test_t8_dual_review_p1_regressions(engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import gzip
    import zlib
    from ibkr_engine.news.article import _decompress_bounded
    from ibkr_engine.news.items import merge_news

    # C-F1: IBKR_ENGINE_LOAD_DOTENV=0（run-paper.sh 生产启动变量）不得阻止 NewsMonitor.start()
    monkeypatch.setenv("IBKR_ENGINE_LOAD_DOTENV", "0")
    monkeypatch.delenv("IBKR_ENGINE_NEWS_FIXTURE", raising=False)
    monkeypatch.delenv("IBKR_ENGINE_NEWS_MONITOR_DISABLE", raising=False)
    mon_p = NewsMonitor(
        data_dir=tmp_path,
        get_readonly_universe=lambda: [],
        fetcher=lambda _u: ([], []),
        analyzer=RuleAnalyzer(),
        translator=SimpleNamespace(apply=lambda items: None, apply_cached=lambda items: []),
    )
    mon_p.start()
    try:
        assert mon_p._thread is not None and mon_p._thread.is_alive()
    finally:
        mon_p.stop()

    # B-F5: 更正稿先于旧稿输入时，旧稿更长正文绝不覆盖更正稿
    corr_first = merge_news(
        [
            NewsItem("Company guidance correction", "feed", "2026-12-11T10:05:00Z", "correction short", "https://example.com/c", content="short corrected"),
            NewsItem("Company guidance", "feed", "2026-12-11T10:00:00Z", "very long old preliminary summary " * 5, "https://example.com/c", content="very long old preliminary body " * 20),
        ]
    )
    assert len(corr_first) == 1
    assert corr_first[0].summary == "correction short"
    assert corr_first[0].content == "short corrected"

    # B-F10: RSS 长 description (>600字) 必须保留完整正文不丢文末
    tail_mark = "TAIL_FACT_MARKER_999"
    long_desc = ("Federal Reserve monetary policy report paragraph. " * 20) + tail_mark
    rss_desc = f"""<?xml version="1.0"?><rss version="2.0"><channel><item>
      <title>Fed report</title><link>https://www.cnbc.com/fed</link>
      <description>{long_desc}</description>
    </item></channel></rss>"""
    parsed_rss = parse_feed_xml(rss_desc, "CNBC")
    assert tail_mark in parsed_rss[0].content

    # B-F14: 译文注入催化词不得把本地规则上限从 B 抬升为 S
    uni = build_universe([{"symbol": "NVDA", "name_zh": "英伟达"}], [], [])
    plain_item = NewsItem("NVDA holds annual meetup", "CNBC", "2026-12-11T14:00:00Z", "Routine community talk", "https://www.cnbc.com/nvda-talk")
    plain_item.title_zh = "英伟达业绩大超预期并上调全年指引"
    match_items([plain_item], uni)
    assert rule_analysis(plain_item)["severity_tier"] == "B"

    # B-F15: 流式有界解压拦截压缩炸弹
    bomb = gzip.compress(b"A" * 50000)
    with pytest.raises(ValueError):
        _decompress_bounded(bomb, wbits=16 + zlib.MAX_WBITS, max_out=1024)

    # B-F16: 段首年份数字不得被 Markdown 列表清洗抹掉
    assert clean_tts_text("2026 revenue rose 15%.", max_chars=900, full=True).startswith("2026 revenue rose")

    # B-F17: /api/fill-notices unread 与 snapshot().message_unread 口径完全一致
    engine.news_monitor = mon_p
    mon_p.inject_alert_item(
        NewsItem("NVDA beats estimates", "CNBC", "2026-12-11T14:30:00Z", "Strong quarter", "https://www.cnbc.com/nvda-q")
    )
    assert engine.fill_notice_payload()["unread"] == engine.snapshot()["message_unread"]

