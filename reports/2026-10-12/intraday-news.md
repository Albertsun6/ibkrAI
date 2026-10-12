# 盘中新闻 · 2026-10-12

## 盘中 · 2026-10-12 11:04 ET（23:04 HKT）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级）
时间窗（美东）：**2026-10-12 10:08 – 11:04 ET**（港时 22:08 – 23:04 HKT；接今晚盘前新闻档结束点）
行情状态：本报告**不取价**；今天是美国哥伦布日，股市照常交易，债市休市。

数据源状态：
- MacBook ✅ 在线，合天引擎在跑；⚠️ **IB Gateway 仍未连接**：`connected=false`、`account_ready=false`，最后心跳 **2026-10-11 14:19 HKT**；`GET /assistant/v1/positions`（HMAC，`/tmp/asst_get.py`）返回空列表 → **持仓非实时，沿用 2026-10-10 05:07 HKT 快照**
- Finnhub ✅（MacBook 钥匙串，前台跑）：`general` / `merger` + `company-news` × 67，**69 次调用全部成功**（200=69，429=0）；本窗命中很少（general 1 条，公司 4 个标的同一条 ChartMill 跳空稿）
- SEC EDGAR ✅（盒子，submissions JSON）：10:08 ET 起申报，**67/67 读取成功，本窗 0 份新申报**
- 公开 RSS ✅：CNBC Top / Economy / Markets / Tech；Fed press_all（本窗 0 条）；补充 Yahoo 个股 RSS（21 只）、Google News（SPCX / INTC / NOK / IBKR）
- 失败 / 降级：持仓非实时（Gateway 离线）

股票池（去重 67）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook 引擎 `GET /assistant/v1/positions` | ⚠️ 实时为空（Gateway 离线），沿用 10/10 05:07 HKT 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | `~/ibkr-engine/config/stock_picks.json` → `stocks` | 成功（64） | NVDA AMD TSM AMAT MU SNDK LITE DELL NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST COP MPC ZION WAL LLY NEM AEM B AU GFI KGC WPM FNV RGLD SIG SII CEG VST TLN NRG NEE ETR BEP D AEP SO DUK XEL PCG AES OKLO SMR CCJ GEV BE |
| 关注·面板 | `~/ibkr-engine/config/watchlist_panel.json` | 成功（当前为空） | — |
| 关注·峰哥 | `stock_picks.json` → `watchlist` | 成功 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

### 1. 宏观
1. **盘面**：S&P 500 开局基本持平，**美光领跌科技**；道指在特朗普「能源停火」消息下走高、盘面分化，油价上涨（[CNBC 实时](https://www.cnbc.com/2026/10/11/stock-market-today-live-updates.html) 10:48 ET；[IBD 实时](https://finance.yahoo.com/m/f6194faa-ca8b-383a-a9ab-a53b13d91fd1/stock-market-today%3A-dow-rises.html) 10:24 ET）。
2. **市场宽度**：Yahoo 称 S&P 500 内多数个股已较高点回落约 10%（[Yahoo 视频](https://finance.yahoo.com/video/underneath-sp-500-most-stocks-are-down-10-from-highs-141145529.html) 10:11 ET）；**银行股普遍回调、多只大行进入修正区间**，本周起大行三季报（[Yahoo](https://finance.yahoo.com/markets/stocks/article/why-bank-stocks-shocked-everyone-by-getting-thrashed-141552354.html) 10:15 ET）。
3. **中东 / 俄乌（续）**：FAA 就沙特遇袭向美国航司发出空域安全警告（[CNBC](https://www.cnbc.com/2026/10/12/faa-saudi-arabia-flight-risks.html) 10:31 ET）；泽连斯基指俄方违反特朗普能源停火、无人机袭击持续（[CNBC](https://www.cnbc.com/2026/10/12/russia-ukraine-energy-ceasefire-trump.html) 10:21 ET）。均为盘前已报事件的更新稿。
4. 其他：星巴克否认收购 Chipotle（[CNBC](https://www.cnbc.com/2026/10/12/starbucks-denies-chipotle-takeover.html)）；德银把 AST SpaceMobile 上调至买入（SpaceX 直连手机竞争对手，[CNBC](https://www.cnbc.com/2026/10/12/ast-spacemobile-deutsche-bank-upgrade.html) 10:09 ET）；IREN 据报成为 Anthropic 云服务商（[IBD/Yahoo](https://finance.yahoo.com/m/04ab5ce8-c2c2-3b1c-952c-5ea1b7a9d653/iren-reportedly-joins.html) 10:08 ET）。Fed 本窗无新闻稿。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照持 1 股）· **摩根士丹利称下一次星舰发射可能是重要催化剂**（[Seeking Alpha](https://news.google.com/rss/articles/CBMirwFBVV95cUxQZFNSN24zeTFwY1dBa2wyd01SMnRJMEdDQmRIYXc0b0syMnJFb3hmTmxXZDhCOHNkNlo0UEVzWWVCYW5JbGczRm14NDNfT3J4UHlsZWcwaXJpbXdYUVRCVDN5cGtqZGVYNWI4OHU0QkQ0TV9VcmdqUjJUd1BtUUcxTldJX1Jvdm5pelR6d3h2ZnR2Z2dza0JHaWcydTFoOTdkeTRpUUpmRmJFS2VNSG5B?oc=5) 10:43 ET）；Finbold 称有机构因 Starlink 进军美国电信**上调 SpaceX 目标价**（[Finbold](https://news.google.com/rss/articles/CBMilgFBVV95cUxQQXpxa28wR2JNRnBlM2RaYXNrUFR5NnhzSS1JNVdDaFdvaDZpNTZJVmx2QXVQUldzZENIVkVoN21SSDNBNXZncXBOdlZOWldDMzJTVTd6Z2J0SGdXY1p5ZjNGNEx6MHdkTFJYeDVwRnZLbnZqZl9jRmsyS3hReXBYRFRSVEJuQmNScnhLTS1zbjlPZkFSQXc?oc=5) 11:00 ET）；Benzinga 称 SpaceX 两个月涨约 22%、同期 S&P 500 约 1%（[Benzinga](https://news.google.com/rss/articles/CBMivAFBVV95cUxQUzNWdGlXd01IRXNfS0JFbjZULWpEb0pibGZqakZPRklaMDJoX1VvbE9WOXN0QlBlSXlqMWw5alhQdnluZzVPVGd0NzJ4dTZleHBZTEdTbkw1cEpMVW5SWkJzVnR0ejFZaTdSZ3oxOWpEdHBhWGZ1NHhpU3lwekZ3bVZJR2lVaDRHSTlJRm1DX2V5TEFsbTZtLUNXSE9hT1d0cktmaFhHbTgwUnotNEhZNWtSTG05Q2FhUkNfcA?oc=5) 10:24 ET）；24/7 Wall St 复盘 **ARK 在频谱公告当天卖出 SpaceX**（[链接](https://247wallst.com/investing/2026/10/12/cathie-wood-sold-spacex-stock-the-same-day-it-dropped-its-spectrum-bombshell/) 10:25 ET）；TradingKey 讨论 SpaceX 手机业务对 T-Mobile 的威胁（[TradingKey](https://news.google.com/rss/articles/CBMiswFBVV95cUxQM0RxUkF1NGNKTTFQVWtnaGhHU25McTNseVNTbW5QQmd0UGtHSnp5ZUJhbV9PMlRTaHZaZnBXZ2VQd091ckw3dmVMcm5ZTHdmR0FucGkwRnR5blRzTVNfTFk4RU9OVTJlalFxSktURkxRUlZHcmNEYWFmTkNTNHRKMDBqZFNHcmpmbXhFZTJqUjVKTEFObUdfRDZTRkpuWFBBVTg5T3V1YWlGNTlmb1Y2UTNrbw?oc=5) 11:03 ET）。EDGAR 无新申报。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· TradingKey 稿称英特尔 10/12 盘中**下跌约 3%**（[TradingKey](https://news.google.com/rss/articles/CBMiiwFBVV95cUxOYU1iWUZQR3hlZlVfVllsV0JVUHI3S3F0WVQzZlQySUs3RkxtWkdVWmVjTnEwc0hSRWJ6bUY5LWh0WVNmWnFKaVpfMnNUM3JqOTgtM3VqWmhaNEstUmhwT1JZN2IwblhtX2t4S05fenh6QzZJTXphX0p1TnM2V2tVdlVrSWJ3S3FEMENN?oc=5) 10:15 ET）；评论稿「英特尔失去护城河」「AMD 挑战英特尔」（[Yahoo](https://finance.yahoo.com/markets/stocks/articles/intel-intc-lost-competitive-moat-141529785.html) 10:15 ET）；列入 Most Active 名单。无公司公告，EDGAR 无新申报。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· 本窗**无新闻**、EDGAR 无新申报。
4. <span style="color:red">**【持仓】IBKR**</span>（3.5761 股）· 仅 ad-hoc-news 报价类稿件；EDGAR 无新申报。

#### 选股 / 关注命中（摘要）
5. **【选股】MU、SNDK** · **长鑫存储（CXMT）称将推出更高密度 DRAM、年底前面向 AI 市场**，美光、SK 海力士跌约 4%，闪迪跟跌（[24/7 Wall St](https://247wallst.com/investing/2026/10/12/memory-stocks-slide-as-chinas-cxmt-flags-denser-chip-design-micron-and-sk-hynix-fall-4-western-digital-drops-2/) 10:41 ET；[Fool](https://www.fool.com/investing/2026/10/12/why-sandisk-stock-dropped-on-monday/) 10:56 ET）；**美光 10-K 披露董事会把回购授权提高到 351.6 亿美元**（公司史上最大，受《芯片法案》补贴协议限制，**12/9 后才可执行**；[Investing.com/Yahoo](https://finance.yahoo.com/markets/stocks/articles/micron-board-raises-buyback-ceiling-142057806.html) 10:20 ET）。MU、SNDK、LITE、BE 同列 ChartMill「S&P 500 跳空股」名单（Finnhub 10:35 ET）。
6. **【选股】NVDA、AMD、GOOGL、META** · **英伟达、AMD、谷歌、Meta 在 OCP 2026 联合推动数据中心设计全球标准**（[Yahoo](https://finance.yahoo.com/technology/article/nvidia-amd-google-and-meta-team-up-on-global-blueprint-for-data-center-design-150000023.html) 11:00 ET）；**英伟达与思科发布新型可插拔光模块规格**（[新闻稿](https://finance.yahoo.com/technology/ai/articles/nvidia-cisco-introduce-pluggable-optics-150000935.html) 11:00 ET）。
7. **【选股】MSFT** · **微软市值重回 4 万亿美元**（[Yahoo](https://finance.yahoo.com/technology/article/microsoft-reclaims-4-trillion-market-cap-142243356.html) 10:22 ET）。
8. **【选股】TSLA** · **NHTSA 对 Cybercab 开启第二项调查**（校区超速，[IBD/Yahoo](https://finance.yahoo.com/m/e693b5b3-98df-3921-aac9-6213b918f04b/tesla-cybercabs-face.html) 10:49 ET）；**Jefferies 把特斯拉目标价从 350 美元上调到 400 美元**（[Proactive](https://www.proactiveinvestors.com/companies/news/1099972/jefferies-raises-tesla-price-target-as-resilient-deliveries-support-automotive-outlook-1099972.html) 10:44 ET）。
9. **【选股】AMZN** · 多家分析师三季报前下调目标价，富国称 AWS 四季度继续加速（[Stocktwits](https://stocktwits.com/news-articles/markets/equity/amazon-analysts-slash-price-targets-ahead-of-q3-wells-fargo-sees-aws-acceleration-to-continue-in-q4/) 10:38 ET）。
10. **【选股】XOM** · IBD 称埃克森美孚随油价上涨走强（10:24 ET）。
11. **【选股】JPM** · 银行板块回调，本周大行财报（见宏观 2）。
12. **【选股】CRWV** · 「1040 亿美元积压订单，资产负债表能否跟上」评论（10:28 ET）。
13. 其他选股（AAPL、TSM、AMAT、DELL、CEG、NEE 等）本窗以评论稿为主；黄金组、电力/核能组无公司级新闻。
14. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（10:08 ET 起，67/67 读取成功）
- 本窗**0 份新申报**。

### 3. 盘中突发提示
- 本窗**无持仓公司的 8-K / 重大公告**；SPCX 为分析师和评论稿（摩根士丹利星舰催化剂、目标价上调稿），INTC 为盘中走弱的报道和评论。
- 选股侧值得留意：存储板块（MU/SNDK）因 CXMT 继续走弱、美光同时披露 351.6 亿美元回购授权；TSLA 新增 NHTSA 调查。
- **IB Gateway 离线**：持仓为 10/10 快照；Gateway 重新登录后可手动重跑。

---
来源：Finnhub、SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、合天引擎（MacBook）。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-12 13:50 ET（01:50 HKT 10/13）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级）
时间窗（美东）：**2026-10-12 11:04 – 13:50 ET**（港时 23:04 HKT 10/12 – 01:50 HKT 10/13；接上一档 run1012i）
行情状态：本报告**不取价**；美国哥伦布日股市照常交易。

数据源状态：
- MacBook ❌ **离线**（`connected: false`）；Mac mini ❌ **离线** → **Finnhub 不可用**（钥匙串在 MacBook，本档无 key）
- 合天引擎 / 关注页：无法刷新；**关注列表**沿用上次缓存（`universe.json` / run1012i）
- Finnhub ❌ **不可用**（机器离线）
- SEC EDGAR ✅（盒子，submissions JSON）：11:04 ET 起，**67/67 读取成功，本窗 0 份新申报**
- 公开 RSS ✅：CNBC Top（15）/ Markets（3）/ Tech（1）/ Economy（0）；Fed press_all（本窗 0）
- Yahoo 个股 RSS ✅：持仓 + 重点选股 21 只；Google News ✅：SPCX / INTC / NOK / IBKR
- 失败 / 降级：Finnhub 缺；持仓非实时（10/10 05:07 HKT 快照）；关注页无法刷新

股票池（去重 67；来自上次缓存）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | 上次快照（机器离线无法读引擎） | ⚠️ 非实时，沿用 10/10 05:07 HKT | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | 缓存 `stock_picks.json` → `stocks` | 缓存（64） | NVDA AMD TSM AMAT MU SNDK LITE DELL NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST COP MPC ZION WAL LLY NEM AEM B AU GFI KGC WPM FNV RGLD SIG SII CEG VST TLN NRG NEE ETR BEP D AEP SO DUK XEL PCG AES OKLO SMR CCJ GEV BE |
| 关注·面板 | 缓存 `watchlist_panel.json` | 缓存为空 | — |
| 关注·峰哥 | 缓存 `watchlist` | 缓存 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

### 1. 宏观
1. **盘面（午后）**：S&P 500 基本持平、美光领跌科技；CNBC 实时稿至约 13:46 ET 仍称标普变动不大、本周大行财报与通胀数据在前（[CNBC 实时](https://www.cnbc.com/2026/10/11/stock-market-today-live-updates.html)）。午间报道称能源与银行相对走强、科技偏弱的轮动（公开午间综述）。
2. **Fed 官员**：克利夫兰联储主席 Hammack 称可能需要更高利率，以免「通胀思维」固化（[CNBC](https://www.cnbc.com/2026/10/12/beth-hammack-fed-inflation-policy.html) 13:15 ET）。Fed press_all 本窗无新闻稿。
3. **午间个股异动（CNBC）**：存储股因 CXMT 继续走弱——美光约 −3%、闪迪（SNDK）跌逾 5%、西数跌逾 2%；光模块回吐——Lumentum 约 −9%、Ciena 跌逾 8%；Meta 午间曾涨逾 3%（新模型传闻）；eBay 因摩根士丹利上调大涨逾 5%（[CNBC midday](https://www.cnbc.com/2026/10/12/midday-stock-movers-ebay-meta-ionq-lumentum.html) 约 12:35–12:43 ET）。
4. **地缘 / 航空（续）**：FAA 沙特空域安全警告、达美推迟利雅得航线至明年 3 月等仍有更新稿（[CNBC](https://www.cnbc.com/2026/10/12/faa-saudi-arabia-flight-risks.html) 12:50 ET；[Delta](https://www.cnbc.com/2026/10/12/delta-riyadh-nonstop-service-delay.html) 11:48 ET）。
5. **银行财报前瞻**：摩根大通、高盛、花旗、富国等明日（10/13）起报三季报（多家 Yahoo / 公开稿，约 13:07 ET）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照持 1 股）· Barron's 称 SpaceX 股价上涨并列举三点驱动（[Barron's via GNews](https://news.google.com/rss/articles/CBMidEFVX3lxTFBMN1ltTDE3NW1LeFNPWWt2QUIxYVg1QWd5T3QwM1BwaDYtVUd0SkZaVnZzb2dkT1dTckk1UzZINWk1d3lyelp2elFLcXR5VHFkSUJsVjJ4dEdXZl9ZU29tTnVBMXozc2dDUFpkajRkX2) 13:12 ET）；摩根士丹利星舰催化剂稿继续流转（[TipRanks/GNews](https://news.google.com/rss/articles/CBMirwFBVV95cUxQWndjUDZlY2VPOGw4cXFtZG9aV2gzVEdhT1ZXSFc4ajR5UE84eE8wX1pCTnBjcXFydmVWMG9mbE9MWVNkenowY0V2bUNUV09YcDlDZTBBNEV5SFNVSXF0WTV5VXh3djh) 12:41 ET）；Pivotal 称 Starlink 或至 2036 年占美国无线市场约 13%，并有目标价上调至 230 美元的稿件（[Seeking Alpha](https://news.google.com/rss/articles/CBMiswFBVV95cUxQcnpEMmlaQ05FY0tBZVAxTzA2ejhpdFdBNUlGbXRTRURoaUlNNDg2UGU1MUFTYzJGZU5HMWhEbkU2QjIxLVh6clhrNkhZc0k1LWdSWnNSQW40N193NlZ6QVpEejVNNEZ) 11:34 ET；[CoinGape](https://news.google.com/rss/articles/CBMitgFBVV95cUxPcDJJQXc1X0JVY3Z1cnNEblpvWkFjZUxwR2lUMDMwcE4tamFCQ3ZhZ09qWkc4Wm5fX2ZkYmozcDczYnJTQWdOREc5bG5Cb09kVnZrZEdEWjBsSGlITHoyUHZqWlVfMmZ) 11:27 ET）；TheStreet 称 SpaceX 再融资债以支持大额订单（[TheStreet](https://news.google.com/rss/articles/CBMimwFBVV95cUxNS29aeUswVUlvNVZad2h3cjI0aWM1dmxoYTY1dl9idWZQd0d3RkYzU0VMZVl6am1LSDhIUnBiS2pnV3kyRTdJQkZ1RmJLd0dCa016SzNwZzU1V3piMWtNZ19ORHJybWt) 13:23 ET）。无公司 8-K；EDGAR 无新申报。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· 多篇稿称英特尔随 AI 芯片板块回落：TradingView 称跌约 3.6%、归因于廉价中国型号扩散更快（[TradingView/GNews](https://news.google.com/rss/articles/CBMiuwFBVV95cUxOcUtUY2Q0MXU2eU1HcGFsQXZUZkVYbUZRSEZ4dGlZaFNEdkFSYzRkcDBkR3puVWpaaDVjTUJ5VjliNGcwU0RSWjRSLUNOVGk2bXVKaVJfUWlBb3FSZjFRZmlMRnRiSmR) 12:31 ET）；午后「Nvidia / AMD / Intel 齐跌」类综述（[Stocks Down Under](https://news.google.com/rss/articles/CBMiekFVX3lxTFBwQjkyMXh0YndVRlJhS3FBSll4dVB4akV2TWoyclpKWEE3RXEzODUwYWxtczdwdV9PUFFLUnVfenNtSWpZWnlGRUMzbGJiVHpaOVA0WEVmQ3RzSHFOalAzWENZWFVJeW1) 13:16 ET）。无公司公告；EDGAR 无新申报。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· Benzinga / Quiver 称周一跌逾约 3%（约 10.02 美元附近），主因科技板块抛压、三季报约 10/22，非公司突发公告（[Benzinga](https://www.benzinga.com/markets/tech/26/10/62303624/nokia-stock-is-falling-monday-whats-going-on) 11:42 ET；[Quiver](https://www.quiverquant.com/news/Why+Nokia+Corporation+%28NOK%29+Stock+Is+Down+Today) 11:32 ET）；Zacks 前瞻三季报（[Zacks/GNews](https://news.google.com/rss/articles/CBMipAFBVV95cUxPOS1iMk9FOFl1cXE0N3QwWXhOcGJlM0g4S21YMGNYcTc5a2ZvOUNxcmp4UmFYVnBON0JWYTc1ZkI5bkJMNDNnd0pHYTFpdnBOb3I4TWFIN0hvZ2tlSG43ZDh4c2NnZll) 11:39 ET）。EDGAR 无新申报。
4. <span style="color:red">**【持仓】IBKR**</span>（3.5761 股）· Google News 本窗出现 Evercore ISI **给予 Outperform、目标价 100 美元**的覆盖稿（[GuruFocus/GNews](https://news.google.com/rss/articles/CBMipAFBVV95cUxPNFB0REVtdGhQVW5VTDgzeHRzaVJOb2tGaEQ5dWYyM1o0V2MtX1RDMjZtLTc4NWppVlgzd3hGX2VWWTJVenZVdzlib2hkdDg5cXBqcE5jYmdJWVhNXzBnaFhfYWFEbW9) 13:11 ET；公开稿称强调净利息收入引擎与超 75% 营业利润率）。Yahoo 个股 RSS 本窗 0 条。EDGAR 无新申报。

#### 选股 / 关注命中（摘要）
5. **【选股】MU、SNDK、LITE** · CXMT 更高密度存储芯片消息续压存储：MU 多篇午后跌幅稿（[Yahoo](https://finance.yahoo.com/rss/headline?s=MU) 至 13:33 ET）；CNBC 午间称 SNDK 跌逾 5%、MU 约 −3%；光模块 LITE / Ciena 大幅回吐（见宏观 3）。
6. **【选股】MSFT、NVDA、AMD** · **微软公布自研 Maia 300 AI 芯片**，称部署约 2027 年起、目标明年扩至最多约 100 万颗量级报道；Nadella 称是「自家硅片最大赌注」；多篇稿称 NVDA 盘中受压约 1%（[Yahoo MSFT/NVDA RSS](https://finance.yahoo.com/rss/headline?s=MSFT) 11:39–13:35 ET）。
7. **【选股】META** · **推出 Muse Wonder AI 模型**（订阅访问，[CNBC](https://www.cnbc.com/2026/10/12/meta-muse-wonder-ai-model-agent.html) 13:34 ET）；扎克伯格称已达 AI「前沿」并拒放缓开支（Yahoo 约 13:00 ET）；午间曾因新模型传闻走强（CNBC midday）。
8. **【选股】TSM** · 月度营收相关「强季度」解读稿与历史高位讨论（Yahoo 13:07 / 13:20 ET）。
9. **【选股】JPM** · 明日大行财报前瞻；Jamie Dimon 企业信贷紧缩警告类稿（Yahoo 13:05–13:07 ET）。
10. **【选股】AAPL** · 摩根大通上调目标价、看好假日季与智能家居（Yahoo 12:14 ET）。
11. **【选股】XOM** · 报道称阻拦与哈萨克斯坦 Kashagan 约 52 亿美元环境罚款和解相关安排（[Yahoo](https://finance.yahoo.com/rss/headline?s=XOM) 13:08 ET）。
12. **【选股】UNH** · CNBC 称财报前期权/股价异动（[CNBC](https://www.cnbc.com/2026/10/12/unitedhealth-shares-are-doing-something-unusual-ahead-of-earnings.html) 12:42 ET）。
13. **【选股】AMZN、GOOGL、TSLA、LLY、NEE、DELL** 等本窗以评论或板块综述为主，无公司级突发公告。
14. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（11:04 ET 起，67/67 读取成功）
- 本窗**0 份新申报**。

### 3. 盘中突发提示
- 本窗**无持仓公司的 8-K / 重大 EDGAR 申报**。
- 持仓侧：NOK / INTC 随科技抛压走弱的盘中报道；SPCX 分析师与融资评论续出；IBKR 出现 Evercore ISI 覆盖稿流转。
- 选股侧：微软 Maia 300、Meta Muse Wonder、存储/光模块继续承压、明日大行财报。
- **降级**：MacBook / Mac mini 均离线 → Finnhub 不可用；持仓与关注均为缓存/快照，Gateway 重新登录且机器上线后可补跑。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、公开网页（Finnhub 本档不可用）。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-12 14:48 ET（02:48 HKT 10/13）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级）
时间窗（美东）：**2026-10-12 13:50 – 14:48 ET**（港时 01:50 – 02:48 HKT 10/13；接上一档 run1013a）
行情状态：本报告**不取价**；美国哥伦布日股市照常交易；临近美股尾盘。

数据源状态：
- MacBook ❌ **离线**（`connected: false`）；Mac mini ❌ **离线** → **Finnhub 不可用**（钥匙串在 MacBook，本档无 key）
- 合天引擎 / 关注页：无法刷新；**关注列表**沿用上次缓存（`universe.json` / run1013a←run1012i）
- Finnhub ❌ **不可用**（机器离线）
- SEC EDGAR ✅（盒子，submissions JSON）：13:50 ET 起，**67/67 读取成功，本窗 0 份新申报**
- 公开 RSS ✅：CNBC Top（6）/ Markets（1）/ Tech（1）/ Economy（0）；Fed press_all（本窗 0）
- Yahoo 个股 RSS ✅：持仓 + 重点选股 21 只；Google News ✅：SPCX / INTC / NOK / IBKR
- 失败 / 降级：Finnhub 缺；持仓非实时（10/10 05:07 HKT 快照）；关注页无法刷新（缓存可用，面板为空、峰哥关注 NOK）

股票池（去重 67；来自上次缓存）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | 上次快照（机器离线无法读引擎） | ⚠️ 非实时，沿用 10/10 05:07 HKT | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | 缓存 `stock_picks.json` → `stocks` | 缓存（64） | NVDA AMD TSM AMAT MU SNDK LITE DELL NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST COP MPC ZION WAL LLY NEM AEM B AU GFI KGC WPM FNV RGLD SIG SII CEG VST TLN NRG NEE ETR BEP D AEP SO DUK XEL PCG AES OKLO SMR CCJ GEV BE |
| 关注·面板 | 缓存 `watchlist_panel.json` | 缓存为空 | — |
| 关注·峰哥 | 缓存 `watchlist` | 缓存 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

### 1. 宏观
1. **盘面（尾盘前）**：CNBC 实时稿至约 14:16 ET 仍称 **S&P 500 基本持平、美光领跌科技**；投资者关注本周大行财报与通胀数据（[CNBC 实时](https://www.cnbc.com/2026/10/11/stock-market-today-live-updates.html) 14:16 ET）。
2. **牛市满 4 年**：CNBC 称自 2022-10-12 收盘低点以来 S&P 500 累计涨约近 120%，并讨论迈向第 5 年的难度（[CNBC](https://www.cnbc.com/2026/10/12/the-bull-market-just-turned-four-after-climbing-a-wall-of-worry.html) 14:18 ET）。
3. **地缘 / 能源（续）**：特朗普就俄罗斯柴油相关安排回应两党批评（[CNBC](https://www.cnbc.com/2026/10/12/trump-russia-diesel-putin.html) 14:32 ET）；前窗 Hammack「或需更高利率」稿仍在流转（见上一档）。
4. **异动 / 并购（非并集核心）**：Snap 盘中大额期权交易、押注约 30% 涨幅（[CNBC](https://www.cnbc.com/2026/10/12/a-massive-trade-just-happens-in-surging-shares-of-snap.html) 14:43 ET）；IonQ 拟全股票收购网络安全公司 Elisity，最高约 13 亿美元（[CNBC](https://www.cnbc.com/2026/10/12/ionq-elisity-acquisition-cybersecurity.html) 14:14 ET）。
5. **银行财报前瞻**：摩根大通、高盛、花旗、富国等 **明日（10/13）** 起报三季报（多家 CNBC / 公开稿；期权隐含约 2.5%–3.5% 波动量级）。Fed press_all 本窗无新闻稿。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照持 1 股）· 美银警告 **Starlink 或对苹果构成三大风险**（[Yahoo](https://finance.yahoo.com/technology/article/spacexs-starlink-could-pose-3-big-risks-to-apple-bofa-warns-175500290.html) 13:55 ET）；24/7 Wall St 称 **T-Mobile 在 Starlink 频谱冲击后反弹约 3%**、SpaceX 小幅走高、Verizon 略升（[链接](https://247wallst.com/investing/2026/10/12/t-mobile-rebounds-3-after-record-drop-on-starlink-spectrum-move-spacex-ticks-up-verizon-edges-higher/) 13:51 ET）；GuruFocus 称 SpaceX 上涨并有分析师抛出 Starlink 移动业务大胆预测（[GNews](https://news.google.com/rss/articles/CBMipgFBVV95cUxNWUxWa1RTZHRiZUx2Sl9VNXpObzg1TW05Y3BtQWN4T25ra18tdjVDMmlVeTVVQVpNam9rUFc0a0l6ZC1KM0E1NTF) 14:01 ET）；Barchart 评论稿讨论 SpaceX 内部人卖出（[GNews](https://news.google.com/rss/articles/CBMingFBVV95cUxPRFp6MHFoQzdUM3UxOVhwQnNGOXp6dTBYUE9oSnpMUFZ1ZF9FYkR3dFFjUW9CREdBeHlBZmdOaVZfT0tMOEdDQ2R) 13:53 ET）。无公司 8-K；EDGAR 无新申报。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· IBD/Yahoo 称 **芯片股下跌，Broadcom、英特尔 CEO 警告 AI 融资**（[Yahoo](https://finance.yahoo.com/m/f5aa1d57-d78a-3377-89e8-88d6bebd9938/chip-stocks-fall-as-broadcom%2C.html) 13:52 ET）；Motley Fool / Yahoo 评论「不是闪迪、不是英特尔，谁将领跑明年 S&P 500」（[Fool](https://www.fool.com/investing/2026/10/12/not-sandisk-not-intel-this-stock-will-lead-the-sp/) 14:05 ET）。无公司公告；EDGAR 无新申报。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· 本窗 **Yahoo / Google News 无新稿**；EDGAR 无新申报。（上一档已报科技抛压与约 −3% 盘中报道。）
4. <span style="color:red">**【持仓】IBKR**</span>（3.5761 股）· 本窗 **Yahoo / Google News 无新稿**；EDGAR 无新申报。（上一档 Evercore ISI 覆盖稿本窗未再出现。）

#### 选股 / 关注命中（摘要）
5. **【选股】NVDA、AMD、MU** · 芯片/存储续压：多篇「芯片股」综述点名 AI 融资担忧；美光相关评论与「Micron 说了可能改变投资者看法的话」类稿（Yahoo MU RSS 13:50–14:19 ET）；Fool 称「不是闪迪/英特尔」的领跑讨论亦命中 NVDA/AMD RSS。
6. **【选股】MSFT** · 「微软加大自研 AI 芯片推进」续报（[Yahoo](https://finance.yahoo.com/rss/headline?s=MSFT) 14:05 ET；接上一档 Maia 300）。
7. **【选股】META** · Muse Wonder AI 模型家族续报；「Meta 股价随扎克伯格称 Muse Wonder 达前沿而走高」类稿（Yahoo 13:55 / 14:08 ET）。
8. **【选股】AAPL** · **美银 Starlink 对苹果三大风险**（见 SPCX）；另有「苹果削减 iPhone 18 Pro 订单、AI 抬高成本」类稿（Yahoo 14:17 ET）。
9. **【选股】GOOGL、AMZN、TSLA、XOM** · 评论/板块稿为主（巴菲特 AI 股回顾、网络安全、油价相关买点讨论等）；无公司级突发公告。
10. **【选股】JPM、TSM、AMAT、DELL、CEG、NEE、LLY** · 本窗 Yahoo RSS **0 条**新稿（JPM 明日财报前瞻见宏观）。
11. **【关注】NOK** · 见持仓条（本窗无新稿）。

#### SEC EDGAR（13:50 ET 起，67/67 读取成功）
- 本窗**0 份新申报**。

### 3. 盘中突发提示
- 本窗**无持仓公司的 8-K / 重大 EDGAR 申报**。
- 持仓侧：SPCX 以 Starlink/频谱外溢与分析师评论为主（含美银对苹果风险稿）；INTC 随芯片股 AI 融资担忧走弱的报道；**NOK、IBKR 本窗无新命中**。
- 选股侧：微软自研芯片、Meta Muse Wonder、存储/芯片板块续压、苹果订单/Starlink 交叉；**明日大行财报**为下一交易日主线。
- **降级**：MacBook / Mac mini 均离线 → Finnhub 不可用；持仓与关注均为缓存/快照，Gateway 重新登录且机器上线后可补跑。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、公开网页（Finnhub 本档不可用）。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-12 15:49 ET（03:49 HKT 10/13）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级）
时间窗（美东）：**2026-10-12 14:48 – 15:49 ET**（港时 02:48 – 03:49 HKT 10/13；接上一档 run1013b）
行情状态：本报告**不取价**；美国哥伦布日股市照常交易；临近美股收盘。

数据源状态：
- MacBook ❌ **离线**（`connected: false`）；Mac mini ❌ **离线** → **Finnhub 不可用**（钥匙串在 MacBook，本档无 key）
- 合天引擎 / 关注页：无法刷新；**关注列表**沿用上次缓存（`universe.json` / run1013b←run1013a←run1012i）
- Finnhub ❌ **不可用**（机器离线）
- SEC EDGAR ✅（盒子，submissions JSON）：14:48 ET 起，**67/67 读取成功，本窗 0 份新申报**
- 公开 RSS ✅：CNBC Top（2）/ Markets（1）/ Tech（1）/ Economy（0）；Fed press_all（本窗 0）
- Yahoo 个股 RSS ✅：持仓 + 重点选股 21 只；Google News ✅：SPCX / INTC / NOK / IBKR
- 失败 / 降级：Finnhub 缺；持仓非实时（10/10 05:07 HKT 快照）；关注页无法刷新（缓存可用，面板为空、峰哥关注 NOK）

股票池（去重 67；来自上次缓存）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | 上次快照（机器离线无法读引擎） | ⚠️ 非实时，沿用 10/10 05:07 HKT | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | 缓存 `stock_picks.json` → `stocks` | 缓存（64） | NVDA AMD TSM AMAT MU SNDK LITE DELL NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST COP MPC ZION WAL LLY NEM AEM B AU GFI KGC WPM FNV RGLD SIG SII CEG VST TLN NRG NEE ETR BEP D AEP SO DUK XEL PCG AES OKLO SMR CCJ GEV BE |
| 关注·面板 | 缓存 `watchlist_panel.json` | 缓存为空 | — |
| 关注·峰哥 | 缓存 `watchlist` | 缓存 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

### 1. 宏观
1. **零售反弹讨论**：Katie Stockton 称零售股或迎逆势反弹、部分标的或领涨（[CNBC](https://www.cnbc.com/2026/10/12/katie-stockton-says-retail-stocks-could-be-primed-for-a-counter-trend-rally-these-stocks-may-lead-the-bounce.html) 15:09 ET）。
2. **尾盘科技偏弱（续）**：Yahoo 实时/板块稿称 **Nasdaq 下跌、Lumentum 大跌、美光因竞争担忧走弱**；科技板块午后偏弱（[Yahoo 盘面](https://finance.yahoo.com/m/f6194faa-ca8b-383a-a9ab-a53b13d91fd1/stock-market-today%3A-nas) 15:37 ET；[Sector Update](https://finance.yahoo.com/markets/stocks/articles/sector-tech-stocks-fall-afternoon-194546) 15:45 ET）。
3. **并购（续）**：IonQ 拟全股票收购 Elisity、最高约 13 亿美元 —— 本窗 CNBC RSS 再发（[CNBC](https://www.cnbc.com/2026/10/12/ionq-elisity-acquisition-cybersecurity.html) 15:35 ET；上一档已报）。
4. **银行财报前瞻（续）**：摩根大通、高盛、花旗、富国等 **明日（10/13）** 起报三季报（见上一档）。Fed press_all 本窗无新闻稿。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照持 1 股）· Google News：TradingView/分析师 **Starlink 移动业务大胆预测、SpaceX 走高**（[GNews](https://news.google.com/rss/articles/CBMiwgFBVV95cUxOUXJrUTljN1otRHFjSm1zNHZiYUNoNXAtT0I4QjY5MUoxek00RnZvNC1WSEZrMlhtV1pfSklPU0cxVGRTcXVQMEtHYnZob09UQVFjLTNJUVo5elpRdk5rUGI4LTZiYlQzbEUtcHRQYncxc2RMR1Y) 14:55 ET，接上一档同类稿）；Seeking Alpha 称 **SpaceX 不太可能实质冲击 Verizon**（[GNews](https://news.google.com/rss/articles/CBMikAFBVV95cUxQN1FyanVnSlNGZldZcGZaZWdPc0ZOZEIwNm1FYWRaTFZoZGxMSzR3dlh2WGlteEZaeHRtWlVDSVlYRWRINE5UVVp6aWMxX0lmMV9nZjZldGZDYWpSVWs1Q1l5bXpkR2lNMDRsN2lCb1NHckZ3NFh) 15:10 ET）；Benzinga 独家称 **Starship 货运保险约 6.5 亿美元缺口、承保方覆盖不足**（[GNews](https://news.google.com/rss/articles/CBMimAFBVV95cUxOeUxNeE5XMFdCTUZCUFNWemdDdzM5V3BPd0ZwSGltQVlNQkswX0dSS0Q3djF2RnRBNV92aTVhcXNuOXg1RzdSRFVSTTZ4WDdUeTFOMFBDZDBTNXhCUVM0MnZmaEgwVlYtWXpDdl85THhuVll1MXV) 15:12 ET）。Yahoo 个股 RSS 本窗 0 条；无公司 8-K；EDGAR 无新申报。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· Yahoo：Intel **推出新 AI GPU 欲对标 Nvidia、推进 AI 转机**（[Yahoo](https://finance.yahoo.com/technology/article/intel-aims-to-boost-ai-turnaround-with-new-gpu-chips-to-take-on-nvidia-192916083.html?.tsrc=rss) 15:29 ET）；公司稿称加速面向 Agentic AI 的开放基础设施（GPU D-series / Xeon 等）（[Yahoo](https://finance.yahoo.com/technology/ai/articles/intel-accelerates-open-infrastructure-agentic-193200979.html?.tsrc=rss) 15:32 ET）；24/7 Wall St 评论 **英特尔年内约 +174%、AMD 约 +175%**（[247](https://247wallst.com/investing/2026/10/12/intel-is-up-174-in-2026-and-amd-is-up-175-take-profits-or) 15:05 ET）。GNews 另有「测试约 $100 支撑、中美/微软芯片竞争」「与 Broadcom CEO AI 警告致股价承压（续）」「Applied Materials 因与 Intel 合作走弱约 1.5%」等（15:08–15:32 ET）。无公司 8-K；EDGAR 无新申报。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· Google News：Timothy Sykes / StocksToTrade 称 **NOK 随欧洲 ADR 走弱下滑、反复抛压**（[GNews Sykes](https://news.google.com/rss/articles/CBMiigFBVV95cUxPcTREQnBOUVNxZmdTRy1jOThvUU5zcm1kRExGRm1rOHVfeW5pcEJYTzdiVUtMWmtNV1JrLTlqdi05SUZiQ1BjTUhWaUhEV2tUYnI3aWlFNlVuY3VKNVpuM0szelJQeTVUMTRfVnZmdDRtUjFycWR) 15:02 ET；[GNews STT](https://news.google.com/rss/articles/CBMihgFBVV95cUxNRkpnVnRrX3RqcndhQXZIQk9OZmtsTUszNHJhYnhkWUJhOWZyemIwb244ZnU1RnpEd3NaWDB2bklyRG1wb18xRllXdG5WOVNESGtDa3NhUWJoZEdHSmJzUzl6YThOSFAxVjh3VTQ4X21kZEJRRUl) 15:04 ET）。Yahoo 个股 RSS 本窗 0 条；EDGAR 无新申报。
4. <span style="color:red">**【持仓】IBKR**</span>（3.5761 股）· 本窗 **Yahoo / Google News 无新稿**；EDGAR 无新申报。

#### 选股 / 关注命中（摘要）
5. **【选股】NVDA** · Intel 新 GPU「对标 Nvidia」交叉稿；另有「Nvidia 股权投资约占自由现金流一半」类评论（Yahoo 15:29 ET）；与 Marvell 对比 AI 数据中心开支（Trefis 15:11 ET）。
6. **【选股】MSFT** · Maia 300 / 自研芯片续报；Yahoo 视频称 **微软凭 Maia 300 重回约 4 万亿美元市值**（[Yahoo](https://finance.yahoo.com/video/microsoft-just-reclaimed-its-4t-market-cap-thanks-to-its-maia-300-ai-chip-194708647.html?.tsrc=rss) 15:47 ET；[Maia 300 文](https://finance.yahoo.com/technology/ai/articles/maia-300-microsoft-builds-exit-193001930) 15:30 ET）。
7. **【选股】META** · Muse Wonder 前沿模型续报（Yahoo 视频 15:35 ET）；Fool「为何 Meta 周一早盘走高」（15:28 ET）；同时命中尾盘科技偏弱盘面稿。
8. **【选股】AMD、TSM、DELL** · AMD 与 Intel 年内涨幅对比稿；TSM vs ASML 买点评论（Fool 15:20 ET）；DELL RSS 命中 Intel GPU 交叉稿。
9. **【选股】AAPL、GOOGL、AMZN** · 本窗多为交叉/板块评论（Netflix 估值、微软 4T 视频等）；无公司级突发公告。
10. **【选股】JPM、MU、AMAT、CEG、NEE、LLY、XOM、TSLA** · 本窗 Yahoo RSS **0 条**新稿（JPM 明日财报见宏观；AMAT 见 INTC GNews 交叉）。
11. **【关注】NOK** · 见持仓条（本窗 ADR 走弱评论命中）。

#### SEC EDGAR（14:48 ET 起，67/67 读取成功）
- 本窗**0 份新申报**。

### 3. 盘中突发提示
- 本窗**无持仓公司的 8-K / 重大 EDGAR 申报**。
- 持仓侧：SPCX 见 Starlink 移动预测续报、Verizon 冲击有限评论、Starship 货运保险缺口独家；INTC 见新 AI GPU / 开放基础设施公司侧稿与年内大涨评论；**NOK 本窗有 ADR 走弱评论命中**；**IBKR 本窗无新命中**。
- 选股侧：微软 Maia 300 与约 4T 市值、Meta Muse Wonder、Intel–Nvidia GPU 竞争叙事、尾盘科技偏弱；**明日大行财报**仍为下一交易日主线。
- **降级**：MacBook / Mac mini 均离线 → Finnhub 不可用；持仓与关注均为缓存/快照，Gateway 重新登录且机器上线后可补跑。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、公开网页（Finnhub 本档不可用）。只读，不下单，不含买卖建议。
