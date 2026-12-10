# ADR-0020：实时股市突发新闻付费/免费自动降级阶梯与全局统一自然神经语音架构

- **状态**：`Accepted`
- **决策日期**：2026-12-10
- **关联模块**：`ib/ibapi_news.py`、`news/fetch.py`、`news/items.py`、`news/match.py`、`news/analyze.py`、`news/monitor.py`、`ai_tts.py`、`web/static/ai-tts.js`、`web/static/news-alerts.js`、`web/static/fill-notices.js`、`web/static/news.js`
- **承接关系**：承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md)（严格只读安全隔离）、[ADR-0011](0011-ib-gateway-anti-deadlock-and-l7-freeze-guard.md)（网关限流与防死锁）、[ADR-0012](0012-panel-readonly-websocket-and-ondemand-options.md)（WebSocket 推送总控）与 [ADR-0019](0019-desk-ui-kit-trades-time-analytics-and-bookkeeping.md)（`DeskUI` 公共组件库）

---

## 一、背景与问题
原有 `ibkr_engine/news/` 仅在打开 `#news` 页面时被动拉取公开 RSS 与有限个股新闻（`180s` 缓存），存在四个架构缺口：
1. **拉取滞后且无付费/免费平滑升降级**：未接入 IBKR 原生 `tickNews` 实时流，也未支持商业快讯源与零成本免费实时源的自动阶梯切换；
2. **维度缺失**：仅匹配持仓代码，漏掉美联储/CPI/关税等宏观系统性冲击、活跃未成交挂单标的预警与核心产业链传导；
3. **无盯盘主动触达**：缺少右上角实时弹窗、消息中心 `新闻` 分类与可开关语音播报；
4. **全站语音不统一**：AI 本地快车道与外部模块易绕过或 403 跌落浏览器机械音（`speechSynthesis`）。

---

## 二、核心决策
1. **付费优先 → 免费自动降级阶梯（Provider Ladder）**：
   - **IBKR 原生通道（`ib/ibapi_news.py`）**：连接就绪后经只读白名单 `reqNewsProviders()` 探测授权源，优先订阅付费 BroadTape（`BZ`/`FLY`/`DJ-N`/`DJ-RT`/`MT`），无付费或拒权自动降级订阅默认免费源（`BRFG`/`BRFUPDN`/`DJNL`），最多 3 路。
   - **错误与线程绝对隔离**：新闻订阅使用专用 `reqId` 号段（`9_000_000+`）与连接 `epoch`，在 `on_ib_error` 最顶端独立拦截；权限错误单源降级退订，**绝不落入订单错误处理或 `api_health.note_354_and_should_escalate`（防止 3 源拒权把全站股票行情误降级为延时）**；`tickNews` 回调仅 O(1) 入有界队列（`maxlen=200`）。
   - **外部常驻守护（`news/monitor.py`）**：单写入者后台线程，按 `paid`（Benzinga/Polygon/Alpaca/Finnhub，检测到密钥即启用，401/429/超时单源隔离）→ `free`（7×24 中文宏观财经电报 + MarketWatch Realtime / CNBC / Yahoo + SEC `8-K`，条件请求 `ETag`/`If-Modified-Since`，盘中 `25s`/休市 `90s`）运行；状态原子写入独立 `news_alerts_state.json`，零争抢交易 SQLite 锁。
2. **安全与防刷屏硬防线（吸纳 Claude + Codex 写前异构双审）**：
   - **严格窄接口**：`NewsMonitor` 仅接收只读回调（`get_readonly_universe`、`drain_ib_news`），不持有 `Engine` 或任何交易入口；
   - **防 Prompt Injection**：S/A/B 分级上限 100% 由本地确定性规则裁定，播报稿经 `format_spoken_brief()` 清洗并过滤买卖/平仓指令词；
   - **防 SSRF / XSS**：外部抓取强制 HTTPS 域名白名单 + 逐跳重定向校验（禁内网与本机 `4001`/`7497`）+ 2MB 流式截断 + XML 禁实体；前端全字段 `DeskCore.esc()` 转义；
   - **启动静默水位 + 15 分钟指纹冷却 + 更正稿保留**：首帧存量仅建水位防启动轰炸；15 分钟内同事件多源报道折叠合并；同 URL 更晚时间戳更正稿保留新正文，A→S 升级允许新提醒。
3. **全局统一好听自然神经语音（`ai_tts.py` + `web/static/ai-tts.js`）**：
   - 全站所有语音朗读（AI 副驾回答、实时新闻自动播报、弹窗点播、新闻页试播）统一经由 `window.DeskAITts` → `POST /api/ai/tts`（首选 Gemini 3.8 TTS `Aoede` 温润女声，自动回退 `edge-tts` `zh-CN-XiaoxiaoNeural` 晓晓自然原速神经女声），内置自动 CSRF 鉴权与 403 刷新、跨标签 `navigator.locks` + `BroadcastChannel` 原子认领、不打断队列与 `VoicePTT`/`DeskAI` 录音通话避让；严禁其他前端模块直接调用 `speechSynthesis.speak`。

---

## 三、可证伪验收门禁与重开条件
- **门禁**：`test_news_realtime_alerts.py`、`test_news_page.py`、`test_ai_tts.py` 与全量 `pytest` 0 失败；`runtime.py < 2100L`、`desk.js < 1500L`、`code_index.py sync --check` 全绿；沙盒真实服务浏览器 E2E 实测 `/api/ai/tts` 神经音频响应、右上角弹窗、开关持久化与 `DeskUI` 两行顶栏。
- **重开条件**：二期需接入离席手机端强提醒（Bark / Telegram / 企微）或需新增商业 WebSocket 实时快讯专线时，在本 ADR 基础上增量演进。
