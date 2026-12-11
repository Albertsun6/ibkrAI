---
status: Accepted
date: 2026-12-11
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - news
  - ai-sentiment
  - fulltext
  - tts
  - security
---

# ADR-0021：实时新闻摘要与全文分层、双阶段实效播报、分段无截断朗读与 Gemini 多空归因架构

> **一句结论**：在严格只读与零交易触碰约束下，将新闻管线升级为「T+0 毫秒级简明首跳快播 → 后台异步 Gemini 归因回填并无缝追加播报 + 按需防 DNS Rebinding 全文提取 + 无截断分段女声朗读」，放弃同步阻塞大模型与无保护任意 URL 抓取方案。

---

## 1. 背景与问题陈述（Context & Problem Statement）

在 [ADR-0020](0020-realtime-news-ladder-and-unified-neural-tts.md) 落地后，实盘盯盘使用中暴露五类体验与架构缺口：
1. 右上角「消息」中心继承顶栏 `.top-tools { white-space: nowrap; }` 导致长标题单行硬截断，且告警未保留摘要与全文入口；
2. 7×24 长电报与 RSS/Benzinga 正文在 120/800 字被截断，短摘要源与 IBKR `tickNews` 缺少按需查看完整全文能力；
3. 语音朗读在 `analyze.py`（96 字）、`ai-tts.js`（3 句 / 260 字）、`ai_tts.py`（3 句 / 360 字）三处被硬截断，且播完篡改按钮文案为「朗读摘要」；
4. 中性新闻隐藏了定性标签，本地规则理由机械敷衍，且虽已配置本机 Gemini API Key 却仅识别旧 `IBKR_ENGINE_NEWS_LLM_API_KEY`；
5. `news:*` 告警点击已读/关闭未在 `engine_snapshot.py` 持久化回写。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全 / 资金红线**：新闻与 AI 文本严格只读，**AI 输出仅作界面展示与语音播报，绝不进入任何交易/改单/Copilot 动作通道**；S/A/B 分级上限在 AI 合并后强制压回 `<=` 本地规则裁定上限；外部全文提取彻底封堵 DNS Rebinding 与私网/回环/IPv6 映射地址 SSRF；IBKR `reqNewsArticle` 单篇失败绝不误降级整路 BroadTape 订阅或触发 `api_health` 354 全局延时。
- **延迟 / 实效性要求**：盯盘突发消息必须先保证 T+0 毫秒级首跳简明快播，绝不能因等待大模型响应（1~3 秒）或超时拖延第一声提醒。
- **兼容性**：后端保留 `stance_zh`（`利好`/`利空`/`中性`）兼容既有接口与单测，同步输出 1:1 映射的 `stance_label`（`利多`/`利空`/`中性`）供 UI 胶囊与语音播报使用。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）** | T+0 本地规则零阻塞首跳 + 后台有界异步 AI 富化回填并排队追加播报；按服务端已知 `key` 直连已校验公网 IP 拉取全文；前端按句分段预取连播 | 实效性最优、WS 快照轻量化、防 DNS Rebinding、IBKR 单篇错误物理隔离 | 需维护双阶段状态字段（`ai_stage`/`analysis_rev`）与前端追播去重键 | **采纳** |
| **方案 B（否决）** | 采集轮询中同步等待全量翻译 + Gemini 归因后再发告警，且将万字正文直接放入 WS 快照 | 实现简单 | 大模型抖动直接拖慢 S 级突发提醒，WS 快照膨胀 | 否决 |
| **方案 C（否决）** | `GET /api/news/article` 直接接收前端传入的 `url` 参数并用普通 HTTP 客户端抓取 | 路由无状态 | 暴露任意 URL SSRF 探针与 DNS Rebinding 窗口 | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

1. **双阶段实效告警与播报**：`NewsMonitor.step_once()` 仅跑本地缓存与确定性规则，毫秒级发出 `quick_spoken_brief`（`ai_stage="pending"`）；后台有界单工作线程异步完成中译与 Gemini 多空归因，校验 `(item_key, content_hash)` 未过时后原子回填 `stance_label`/`reason`/`ai_followup_brief`，递增 `analysis_rev` 并触发二跳推送，前端 `DeskNewsAlerts` 通过 `DeskAITts.enqueueAlert(..., { dedupeKey: id + ":ai", full: true })` 在首跳播完后无缝追加 AI 解读。
2. **摘要 / 全文分层与防 DNS Rebinding 抓取**：`NewsItem` 区分 `summary`（≤600 字）与 `content`（≤12,000 字），WS `alert_obj` 仅带摘要与 `has_full_content`；`GET /api/news/article?key=...` 仅查服务端已收录条目，IBKR 源经独立 `_news_article_reqs`（在途上限 2）隔离调用 `reqNewsArticle`，外部白名单源单次 `getaddrinfo` 校验公网 IP（含解包 `::ffff:` IPv6 映射）后直连该 IP 并保留 TLS `server_hostname` SNI 证书校验；结果落盘有界缓存 `news_articles_cache.json`（≤120 条 / 48h）。
3. **无截断分段女声朗读与事实词保护**：`ai_tts.py` 与 `/api/ai/tts` 支持 `full=True` 解除 3 句硬截断（单段放宽至 900 字），`_ORDER_INJECT_RE` 精准匹配祈使交易指令短语而不破坏“公司否认买入该资产”等客观事实原意；`ai-tts.js` 按句分段（≤560 字/段）预取连播至文末，`stop()` 立即取消在途预取并恢复原按钮文案 `data-tts-idle-label`。
4. **多空口径与自适应 Gemini 归因**：`STANCE_TO_ZH`（`利好/利空/中性`）与 `STANCE_TO_LABEL`（`利多/利空/中性`）单一真源 1:1 映射；显式 OpenAI 兼容密钥优先，否则自动复用 `news_gemini_api_key()`（`gemini-3.5-flash-lite` → `gemini-4-hydrogen` → `gemini-2.5-flash`，禁传废弃 `temperature` 参数，有界缓存 `news_ai_analysis.json` ≤300 条）；提供 `POST /api/news/analyze` 支持单条全文深度重评。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：盯盘突发消息毫秒级出声不延迟、AI 结论几秒后自动补齐追播、每条新闻均具备完整摘要/全文/显式多空胶囊/具体传导理由与无截断全文朗读。
- **新增复杂度**：新增 `news/article.py` 与 2 个有界 JSON 缓存文件；由 `test_news_fulltext_ai_and_tts.py`（7 组回归用例）与全量门禁持续守护。

---

## 6. 跨模型 / 异构评审结论

写前并发执行 Claude 与 Codex 只读架构审查，已全部吸纳其 4 项核心防线：DNS Rebinding 单次解析直连公网 IP、`reqNewsArticle` 独立 `_news_article_reqs` 隔离防误降级 BroadTape、`clean_tts_text(full=True)` 解除 3 句截断与事实词保护、以及双阶段非阻塞轮询与有界缓存契约。
