# 盘中新闻 · 2026-10-13

## 盘中 · 2026-10-13 10:57 ET（22:57 HKT）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级）
时间窗（美东）：**2026-10-13 09:53 – 10:57 ET**（港时 21:53 – 22:57 HKT；接今晚盘前新闻档结束点）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ⚠️ **MacBook、Mac mini 均离线**（Grok Bot 桌面端未连接）→ 引擎持仓无法实时读取，**持仓沿用 2026-10-10 05:07 HKT 快照**；关注面板无法刷新，用缓存
- ⚠️ **Finnhub 不可用**（密钥只在 MacBook 钥匙串，机器离线）→ 改用公开 RSS + EDGAR
- SEC EDGAR ✅（盒子，submissions JSON）：09:53 ET 起申报，**67/67 读取成功**，本窗 3 份（均为例行）
- 公开 RSS ✅：CNBC Top / Economy / Markets / Tech；Fed press_all（本窗 0 条）；Yahoo 个股 RSS（21 只）；Google News（SPCX / INTC / NOK / IBKR）

股票池（去重 67，缓存同盘前档）：
| 来源 | 状态 | 标的 |
|---|---|---|
| 持仓·股票 | ⚠️ 快照（10/10 05:07 HKT） | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 快照无期权行 | — |
| 选股 | 缓存（64） | 同盘前档 `stock_picks.json` → `stocks` |
| 关注·面板 | 缓存为空，机器离线无法刷新 | — |
| 关注·峰哥 | 缓存 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

### 1. 宏观
1. **大行财报日（续）**：Yahoo 盘面稿称**银行股随摩根大通、高盛财报走高，芯片股下跌**，大盘涨跌互现（[Yahoo AlphaCheck](https://finance.yahoo.com/markets/article/bank-stocks-rise-on-jpmorgan-goldman-earnings-as-chip-stocks-fall-alphacheck-135541160.html) 09:55 ET）；24/7 Wall St 称**高盛靠股票交易创纪录超预期、摩根大通持平、富国跌约 3%**（[24/7 Wall St](https://247wallst.com/investing/2026/10/13/goldman-sachs-rises-on-equities-led-earnings-beat-jpmorgan-chase-treads-water-wells-fargo-declines-3/) 10:07 ET）；CNBC 实时：分析师电话会以 AI 为主（[CNBC](https://www.cnbc.com/2026/10/13/bank-earnings-live-updates.html) 10:50 ET）；大行称消费者在高利率下仍有韧性、但警示利率与通胀风险（[Yahoo](https://finance.yahoo.com/markets/article/jpmorgan-wells-fargo-and-citi-earnings-show-consumers-holding-up-despite-high-rates-142123134.html)、[Euronews](https://www.euronews.com/2026/10/13/us-banks-post-strong-earnings-but-economic-risks-cloud-the-sectors-outlook) 10:21 ET）。
2. **存储芯片续跌**：中国存储新进展再压美光、闪迪、SK 海力士、西部数据（[Yahoo 视频](https://finance.yahoo.com/video/memory-chip-stocks-fall-chinas-141400316.html) 10:14 ET）。
3. 其他：CNBC 称科技与能源巨头利润掩盖了其他行业走弱（[CNBC](https://www.cnbc.com/2026/10/13/huge-profits-at-tech-and-energy-companies-are-masking-this-key-trend.html) 10:23 ET）；白宫要求驻希腊大使 Guilfoyle 辞职（[CNBC](https://www.cnbc.com/2026/10/13/kimberly-guilfoyle-resign-trump-ambassador.html) 10:55 ET）。Fed 本窗无新闻稿。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照持 1 股）· TradingKey 称 **SpaceX 10/13 盘中下跌约 3.43%**（[TradingKey](https://news.google.com/rss/articles/CBMiiwFBVV95cUxPZDI1X2NzYnR0aHp2Z3d2OUpZN0RjaXN1X3J2Ynk4RWZtekZwa2hjQ0J1Nmh2S3ZFQXZ0RkxOcmhRNnhoN052dURfZ204TFpjTTdQQjAwaERLRzNHUVUwdWhtSkpwNjlFaGpJWEtWcnl0UXJSMzJ2cHdiWjNVc3BmNGladlVhdDVnLVNj?oc=5) 10:15 ET）；Forbes 称**马斯克因 SpaceX 股价下滑不再是万亿富翁**（[Forbes](https://news.google.com/rss/articles/CBMivgFBVV95cUxQd2RVci1iVjkzcVVocy1fdVNFRDN4a3BQUjB0VzhRWUw4UF9XTURnN2pCVDVaOVkxNDJVd2JYSkxITWFGekVjcHB0aXZTd3IxSWdnQ0xGMHRqazg1MFBndU5UZGx4aXpVUHB2aDN4ZjlYd2ZDcFMyMlV3eXRhcFpSb3hreG1kUzR5UEZGdmp1MEZHMHJlTGFwWHc0UWk3WUlPcW52SXM2S2lyRnhUWHo0eUtsMk9VeFNlcTJpX2JB?oc=5) 10:39 ET）；Investing.com 把 SpaceX、闪迪列入周二市值异动股（[Investing.com](https://news.google.com/rss/articles/CBMivgFBVV95cUxQblZSR1VzdEdGdnVjT21jQ3kwWXFQUEJERDR3VmdNWG9lQzZBSGwzT1d6b2ZjOWxCZ2E3YXlrSGhVaUxGVWtPb0xhY09Gc0hQRTFCSFE1ZkJuT0ZDS1gyclNxNXRUU0k2T1k2anpDSVB4NHpnMDBRNWprcjB4Qk5zNDdCcFhKdXlXX1JadUdRVzl4NkhBR3J6dkU2aDgtbktBeEdTeUpVSUs3ZS1DOXg2Vy10S0l4NWlmc1V4QWRB?oc=5) 10:40 ET）。同窗相关稿：Fool 称 **SpaceX 为买英伟达芯片大举借债，违约保险价格飙升、债券投资者警惕**（[Fool](https://www.fool.com/investing/2026/10/13/bond-investors-are-wary-of-spacexs-borrowing-binge/) 09:57 ET）；**Bernstein 因 Starlink 手机业务下调 VZ、TMUS、CMCSA、CHTR 目标价**（[Stocktwits](https://stocktwits.com/news-articles/markets/equity/vz-tmus-cmcsa-chtr-stock-price-targets-cut-bernstein-spacex-starlink/cZxBkshRBYT) 10:22 ET）；**Piper Sandler 以 SpaceX 竞争为由下调 AST SpaceMobile**（[Seeking Alpha](https://news.google.com/rss/articles/CBMioAFBVV95cUxPOGhJbE43WHVZWGJWSmlfQjlKSTBDU3dzbF9xUENPY1B5b0tlSWhVNDg3andjZTBVRGgtWllJYk0wUzd5UzktSEFlTG9rallLendITVdCazJZQkFLZWVyNmZkWFF2QnpTRGJubGlFTE4tT1hLcXFwemh1eUZFRm5SdTdLWnJTT09KTmpDZEV2dDZPczkxZHZFMnpSbTZma0JB?oc=5) 10:35 ET）；美银称**美联航 2027 年底前全机队装 Starlink**（[Yahoo 视频](https://finance.yahoo.com/video/united-airlines-gets-a-head-start-as-it-quietly-ramps-up-starlink-installation-140227317.html) 10:02 ET）；SpaceX 同意就 AI 安全传票出席纽约市议会作证（[TIKR](https://www.tikr.com/blog/spacex-testify-new-york-city-council-ai-safety-subpoena?ref=yahoofinance) 10:22 ET，盘前已报事件续）。EDGAR 无新申报。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· ad-hoc-news 称**瑞穗把英特尔目标价上调到 114 美元**（[ad-hoc-news](https://news.google.com/rss/articles/CBMirwFBVV95cUxNMzhwV3FhX0dIUHROU0NQUFRLZWhOanYzS2hSWTdmWENxWENITG1WaE5JX2tLN0ZVWnZwR1FvWTFvQUhFUVVCRjVlQlFUOGpENzVIclZVdjVycmtxNW5Fb181Rlg1akdpVC1iMGxjN0xkSlBoNWVfQjVpREdKNzV5TUtxVHgwX1lBZHNlc2NfdklEYUl6TjByOUt5UHZNYlloUlV5aEtMS25wUHpPQzhj?oc=5) 10:45 ET，未见原始券商稿）；Moomoo 空头追踪稿称多头抛售推低股价（[Moomoo](https://news.google.com/rss/articles/CBMisgFBVV95cUxNOGo4ekkzN0pDTm5FU3MxR2lsRXJJTWlCOE1ZdXpGTHctelVvTk1uRmE4Z0NKT1EtLXZuQUNVNV8tN3JkOXhiNE5sNlF5RzZuSldiaVF5cl8yTVRBM19zSmhuX09ZSC00T19rd1JqMVp6RXpkQUdoTkk4aFRhd1JEZnNxdjRzMXNLS3VjdzdTQjBXZHlUblNXZnRFWHRzV0YyNU0wbXlmUTFtcHZGbi1pc21B?oc=5) 10:03 ET）；列入 AP 最活跃股名单。EDGAR 无新申报。
3. <span style="color:red">**【持仓】IBKR**</span>（3.5761 股）· **盈透推出加密货币质押（以太坊，经 Zerohash，面向合格客户）**（[StreetInsider](https://news.google.com/rss/articles/CBMiwwFBVV95cUxPUy1zbGR5WWluWF9LMnN3QTVMeUhfQUdIbzVzdGFKdXI3Y1NFUzRtdnVkM1dyeDV2dUl5MVlZTmtqbTZzRHF4RURyOEktbThmVUpkMi1ZVmhYNi1NVGFzWXNRdFV2UlF6U1RFZU4wY3drcHlYdHBpVXRJYlE2N0JvdVZVS3pEbVNVMkxUUVk1ekNHR2tCcWdVRFRNem5EM3RZeGFoUU05VVh3UndmV2ZZMVY4RF80bzJKR21YYUtuMUZkelU?oc=5) 10:02 ET；Investing.com、MarketScreener、The Defiant、TradingView 同题）；ad-hoc-news 提示**三季报定于 10/15 发布**（[ad-hoc-news](https://news.google.com/rss/articles/CBMi0AFBVV95cUxOZENtMGhxZlhlM2QzaFVIZE9jWkk4REZkbkktaWtsSjZZZjBPN2xRQUhXR1ExcWd6TzMxRnlrQ1lBaE5FalBxUzQ2Q0QwZG9sUk03U0p6aVZyWlBoTTBGWW9mVkhqRDA3Y0J0cUluUm1UNnBORU9ybEhsTTRlVWdHM1lCcmpPS3laUXlCbmpaYndWOU1yemVlc2phemFDY0FpbVFrWXhOaWVrdlVQa2tHenZCU19WLWRrNXlDZjNvT0lUNTg3dHRJazRTMWRRbXdO?oc=5) 10:02 ET）。EDGAR 无新申报。
4. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· 本窗**无新闻**、EDGAR 无新申报（盘前档已报出售 Enterprise Campus Edge 给 AURELIUS）。

#### 选股 / 关注命中（摘要）
5. **【选股】JPM** · TIKR 称摩根大通**三季度低于预期，且回购缩减更值得关注**（[TIKR](https://www.tikr.com/blog/jpmorgan-misses-q3-estimates-but-dimons-buyback-cut-is-the-bigger-story?ref=yahoofinance) 10:11 ET）；戴蒙关注全球赤字（[Yahoo 视频](https://finance.yahoo.com/video/jpmorgan-ceo-jamie-dimon-has-his-eye-on-global-deficits-bank-earnings-takeaways-141725999.html) 10:17 ET）。EDGAR 2 份 424B2（结构化票据定价补充，例行）。
6. **【选股】NVDA** · **英伟达据报正就收购或增持开源模型初创 Reflection AI 进行深入谈判**（[Yahoo](https://finance.yahoo.com/technology/ai/articles/nvidia-nvda-advanced-talks-acquire-141119409.html) 10:11 ET）；黄仁勋重申 2030 年 AI 基建开支 3–4 万亿美元（Fool 评论）。
7. **【选股】AAPL** · **苹果发布 HomeView 智能家居中枢及新 HomePod mini、Apple TV，股价创历史新高**（[Stocktwits](https://stocktwits.com/news-articles/markets/equity/aapl-stock-hits-record-high-as-apple-unveils-home-view-revamps-smart-home-lineup/cZxBkohRBYb) 10:18 ET）；另有 Fool 稿引述 iPhone 18 需求偏弱、供应链减产报道（10:05 ET）。
8. **【选股】MU、SNDK** · 存储板块续跌（见宏观 2）；SNDK 列入市值异动股。
9. **【选股】META** · 发布新一代 AI 模型家族（Yahoo 视频 10:18 ET）；EDGAR 一份 **Form 144**（内部人拟出售通知，10:22 ET，[EDGAR](https://www.sec.gov/Archives/edgar/data/1326801/000192109426001084/0001921094-26-001084-index.htm)）。
10. **【选股】AMAT** · 50 亿美元 EPIC 研发中心启用后的估值讨论（Simply Wall St/Yahoo 10:10 ET）。
11. **【选股】TSLA、DELL、LLY、CRWV** · 本窗以评论稿为主（TSLA 估值、DELL 一年涨约 274%、LLY 10/29 财报前瞻、CRWV 一个月跌约 18%）。
12. 其他选股（黄金组、电力/核能组、能源组等）本窗无公司级新闻。
13. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（09:53 ET 起，67/67 读取成功）
- JPM 424B2 ×2（09:53、09:55 ET，例行票据定价）；META Form 144（10:22 ET）。**无持仓公司新申报，无 8-K。**

### 3. 盘中突发提示
- 持仓侧：**SPCX 盘中报道跌约 3.4%**（同窗有违约保险走高、电信竞争连带稿）；**IBKR 推出加密质押、10/15 出三季报**；INTC 有瑞穗上调目标价稿（二手来源）。均无 8-K。
- 选股侧：银行财报分化（GS 强、JPM 低于预期且回购缩减、WFC 跌）；存储续跌；AAPL 新高；NVDA 洽购 Reflection AI。
- **两台 Mac 均离线**：持仓为 10/10 快照、Finnhub 未跑；机器恢复后可手动重跑。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS。只读，不下单，不含买卖建议。
