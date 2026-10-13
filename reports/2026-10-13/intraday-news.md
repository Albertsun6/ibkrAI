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


## 盘中 · 2026-10-13 11:47 ET（23:47 HKT）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级）
时间窗（美东）：**2026-10-13 10:57 – 11:47 ET**（港时 22:57 – 23:47 HKT；接上一档）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ⚠️ **MacBook、Mac mini 仍均离线** → 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；关注面板用缓存
- ⚠️ **Finnhub 不可用**（密钥只在 MacBook 钥匙串）→ 公开 RSS + EDGAR
- SEC EDGAR ✅：10:57 ET 起申报，**67/67 读取成功**，本窗 7 份（均为 JPM 424B2 例行票据定价）
- 公开 RSS ✅：CNBC Top/Economy/Markets/Tech；Fed press_all（本窗 0 条）；Yahoo 个股 RSS（21 只）；Google News（SPCX/INTC/NOK/IBKR）

股票池：去重 67，同上一档缓存（持仓 4 快照 + 选股 64 + 关注 NOK）。关注面板缓存为空，**关注列表暂不可用**（仅峰哥关注 NOK 计入）。

### 1. 宏观
1. **美股午盘走弱**：CNBC 称大行财报潮后股市下跌、芯片股下滑（[CNBC](https://www.cnbc.com/2026/10/12/stock-market-today-live-updates.html) 11:01 ET）；Yahoo/IBD 称道指走平、纳指收窄跌幅，美光、闪迪、SK 海力士遭抛售（[IBD/Yahoo](https://finance.yahoo.com/m/53f0b0da-d3c5-3ed1-b95b-353bb359f22f/stock-market-today%3A-dow.html?.tsrc=rss) 10:58 ET）。
2. **地缘**：CNBC 引述报道称**伊朗加固核设施，为美国中期选举后可能的打击做准备**（[CNBC](https://www.cnbc.com/2026/10/13/iran-us-war-houthis-saudi-arabia-airport.html) 11:24 ET）。
3. **医疗大票财报**：**联合健康三季度超预期并上调全年利润指引**（[CNBC](https://www.cnbc.com/2026/10/13/unitedhealth-group-unh-earnings-q3-2026.html) 11:04 ET）；**强生超预期，计划 2027 年中分拆髋膝关节业务**（[CNBC](https://www.cnbc.com/2026/10/13/jnj-earnings-q3-2026.html) 11:45 ET）；花旗电话会进行中（[CNBC](https://www.cnbc.com/2026/10/13/bank-earnings-live-updates.html) 11:19 ET）。
4. 其他：Paul Tudor Jones 称 2027 年股票供给增加可能令市场承压（[Investing.com/Yahoo](https://finance.yahoo.com/markets/stocks/articles/paul-tudor-jones-warns-2027-151936443.html?.tsrc=rss) 11:19 ET）；Character.ai 申请破产保护（[CNBC](https://www.cnbc.com/2026/10/13/character-ai-chapter-11-disney-bid.html) 11:45 ET）。Fed 本窗无新闻稿。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· 两篇稿件称 **SpaceX 盘中跌约 4%**：TradingKey 归因 Falcon 9 发射后回落、下一催化剂为星舰第 15 次试飞（[TradingKey](https://news.google.com/rss/articles/CBMiuAFBVV95cUxNSjgycVBEbk5uT1dabUIwcGJfZlhkVzAxRVNnMFdjV1lPbjJVRnV4VzlYZFpsS2xSTjJxTEJqWVF1NXR2VWkzNlFWYkMyaXVnWGZxMTgxQlpkWko0cHFQMFpKYmo3elprdU45Y0N3clVmVHhUQXRiaGNVM1ViMjMwMnNWM0xZVGJHWXRvRmZ0ZUxVQXVkQXJwMmV4cnVPTkg3cWx6VnpoazQzUmQ0SXdJM2pzZ2dqNTZf?oc=5) 11:10 ET）；24/7 Wall St 归因**同意就 AI 安全调查出席纽约市议会作证**（[24/7 Wall St](https://news.google.com/rss/articles/CBMigwJBVV95cUxQNjZrMmN0d1QwWW5oNzZONGVBd0M3T3p4X25nSXhqUTJuTzlQM21xLVl4N2t2ZFFqbHJBWmpuemhiUVVfM3AzVW1uUEstUlJ0aWdkVHc4SUNNOHFKUC1VLTRaa1J0ZlVadWZvak1wakRfVWZhRVdmSzBVMERySWhDRTdVMVFiRjNGSXpqTFh3bm1XTl9CRjZqdkRLeTVZeFp4RWRsaDB5TDZpN0ZiM2xkSFhsLWxZTFp1cW5UYUh5LW9RUnIyWjlzdENlZU5WWks3MExnTF9DckRxTnZ0QTl4VWtTVENFSk5QclQ2dkZnUDE4SmdTY2FWMmRVekplRlVzMVlv?oc=5) 11:42 ET）。竞争连带：**Piper Sandler 以 SpaceX 直连手机威胁下调 AST SpaceMobile 至中性，ASTS 跌约 9%**（[24/7 Wall St](https://247wallst.com/investing/2026/10/13/ast-spacemobile-sinks-9-as-piper-sandler-cuts-to-neutral-on-spacex-direct-to-cell-threat-planet-labs-drops-4-rocket-lab-slips/?.tsrc=rss) 10:59 ET）；**T-Mobile CTO 反驳 SpaceX 争夺其用户**（[TheStreet](https://www.thestreet.com/retail/t-mobile-cto-challenges-spacex-wireless-ambitions?.tsrc=rss) 11:17 ET）；Barron's 称 AT&T 虽因 SpaceX 竞争遭下调仍上涨（[Barron's](https://news.google.com/rss/articles/CBMid0FVX3lxTE1fb3VyY1pjQVdfRWhneTRUdGp4TmRqeFRNNjlZUEhkcWd5a1Z2SlM4VkZqZVlUWS1TVnVDaERLNWFka0s2Q0kyX0tPbk5EREp2TGVrcm9JV0tLMGpHTUlaVXZuUXRVRTdfRlBQRXB5WDJmQlJuXzlv?oc=5) 11:34 ET）。EDGAR 无新申报。
2. <span style="color:red">**【持仓】IBKR**</span>（3.5761 股）· **以太坊质押上线续报**（[National Law Review](https://news.google.com/rss/articles/CBMiswFBVV95cUxNMERLenozaEg5WXY0YzdCd3FWeGJXbXVxSHRDWXBUQ2NtYlFINGNGQ2RsZXVrcjhrLWhSMEZVQnoyWm5uWmtzZEtGR210M2tfU3dDUkF0VXk5eTRzMGVqeEl0OFRDMU1hdUNPbjdFd1hHTzlnT082SXJyaWtyZUJsaWJ3ZEdlYjNSV245RUlCdEcwRG1tTXRGWXpRUWZRLWhidVpvTjAyQnhScllLN01zZDIzVQ?oc=5)、[GuruFocus](https://news.google.com/rss/articles/CBMitwFBVV95cUxNTldONEN2ZUhNcFplSDFpUUIyYll1ZFh5OWlpSjE1cGZBUGEwZVNVdS1acG9xSHFKb0h3UEhQcWxnekhSY2kyUjBTX2xyX2FUUU5GX3cyeU9SNkVWbkN6czdZU3RUVmJPT3JjOGE2LUxBZmtDbDZONXBrQmdLZGh4Y0NxMDk1NGNLY2tuRTIwdTNiWmEzTTd5NG03blZZMmVzNFptakFZeTlEWDBxTlRHVXVRVU8zUjQ?oc=5)、[FX News Group](https://news.google.com/rss/articles/CBMipAFBVV95cUxOXzBpYWEtV0lsUG9VNi1xX1lHMUlQb0h5ZFlUMlN0Q3ZBZGtaaHJJWGJVRm8wLWpIZGhCRXFId1B5MXVCdU5PUVRFZHRHdU9Ld1FYRmNnbkJsYS1PYmJGeE5LUjVCYmMwQk8wUnY0anBNSER4YzVwY1JJbXdjX1NQU25ERjgta3lyM0Y5US00STd3YVIwcHd4dnREZ25PLXVtMkFiZw?oc=5) 11:11–11:31 ET），GuruFocus 标题称市场反应不一。三季报 10/15（上一档已报）。EDGAR 无新申报。
3. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· 本窗仅评论稿（Globe and Mail：英特尔对比 Sanmina），无公司事件；EDGAR 无新申报。
4. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· 本窗**无新闻**、EDGAR 无新申报。

#### 选股 / 关注命中（摘要）
5. **【选股】UNH** · 三季度超预期、上调利润指引（见宏观 3）。
6. **【选股】JNJ** · 三季度超预期、计划 2027 年中分拆骨科髋膝业务（见宏观 3）。
7. **【选股】META** · **Truist 给出华尔街最高 1,000 美元目标价，META 涨约 4%**（[24/7 Wall St](https://247wallst.com/investing/2026/10/13/social-media-stocks-rally-as-truist-sets-1000-street-high-meta-target-on-muse-adoption-meta-and-snap-climb-4-reddit-ticks-up/?.tsrc=rss) 11:04 ET；[IBD](https://finance.yahoo.com/m/70351b88-65ff-3ce3-b6ff-6a2fa8c91c85/meta-stock-rallies-again-as.html?.tsrc=rss) 11:23 ET）。
8. **【选股】LITE** · **Lumentum 跌约 8.8%**，Simply Wall St 稿称长期 AI 光学承诺引发需求疑问（[Yahoo](https://finance.yahoo.com/technology/ai/articles/lumentum-lite-down-8-8-151309863.html?.tsrc=rss) 11:13 ET）。
9. **【选股】MU、SNDK** · 存储续跌，Fool 归因长鑫存储（CXMT）威胁（[Fool](https://www.fool.com/investing/2026/10/13/why-micron-stock-dropped-again-on-tuesday/?.tsrc=rss) 11:00 ET）。
10. **【选股】AMZN** · 据报**亚马逊拟以约 70 亿美元收购一家 AI 推理加速初创**（[24/7 Wall St](https://247wallst.com/investing/2026/10/13/amazon-wants-to-pay-7-billion-for-a-3-year-old-ai-startup-that-makes-ai-run-faster-on-nvidias-chips-and-its-own/?.tsrc=rss) 11:32 ET）。
11. **【选股】JPM** · 任命 Rob Sweeney 为全球投行主席（[Yahoo](https://finance.yahoo.com/markets/stocks/articles/jpmorgan-chase-jpm-taps-rob-151544363.html?.tsrc=rss) 11:15 ET）；市场传闻摩根大通、高盛限制对 AI 初创 Volta 50 亿美元贷款的敞口（[Yahoo](https://finance.yahoo.com/markets/stocks/articles/market-chatter-jpmorgan-goldman-limit-153026290.html?.tsrc=rss) 11:30 ET）；EDGAR 7 份 424B2（例行）。
12. **【选股】AMD** · 与 Fermi 达成信用支持协议，FRMI 反弹（[Stocktwits](https://stocktwits.com/news-articles/markets/equity/frmi-stock-rallies-amd-credit-support-deal-evercore-flags-hurdle/cZxBZ5FRBYI?.tsrc=rss) 11:12 ET）。
13. **【选股】WMT、LLY** · 沃尔玛据报将为员工免费覆盖 GLP-1 与胰岛素（[Investing.com/Yahoo](https://finance.yahoo.com/healthcare/articles/walmart-cover-glp-1s-insulin-153659647.html?.tsrc=rss) 11:36 ET）。
14. 其他选股（黄金、电力/核能、能源组等）本窗无公司级新闻。**【关注】NOK** 见持仓条。

#### SEC EDGAR（10:57 ET 起，67/67）
- JPM 424B2 ×7（11:04–11:42 ET，结构化票据定价/初步定价补充，例行）。**无持仓公司新申报，无 8-K。**

### 3. 盘中突发提示
- 持仓侧：**SPCX 报道跌约 4%**（归因说法不一：Falcon 9 后回落 / 纽约市议会 AI 安全作证），卫星直连竞争连带 ASTS、T-Mobile、AT&T；IBKR 以太坊质押续报；INTC、NOK 无事件。均无 8-K。
- 选股侧：UNH、JNJ 财报超预期；META 获 1,000 美元最高目标价涨约 4%；LITE 跌约 8.8%；存储续跌。宏观：伊朗核设施加固报道。
- **两台 Mac 仍离线**：持仓为 10/10 快照、Finnhub 未跑；机器恢复后可手动重跑。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-13 12:57 ET（00:57 HKT）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级）
时间窗（美东）：**2026-10-13 11:47 – 12:57 ET**（港时 23:47 – 00:57+1 HKT；接上一档 run1013j）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ✅ **MacBook 已连接**；⚠️ 引擎 `connected=false`（Gateway 断线，`positions=[]`，心跳停于 2026-10-11）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）
- ⚠️ **Mac mini 离线**（不影响本档密钥与公开源）
- ✅ **Finnhub**：MacBook 钥匙串取钥，company-news 对股票池 67/67 成功，本窗有命中（见持仓/选股）
- SEC EDGAR ✅：11:47 ET 起申报，**67/67 读取成功**，本窗 13 份（JPM 424B2 ×12 例行；**MRK 8-K Item 5.02**）
- 公开 RSS ✅：CNBC Top/Economy/Markets/Tech；Fed press_all（本窗 0 条）；Yahoo 个股 RSS（21 只）；Google News（SPCX/INTC/NOK/IBKR）

股票池：去重 **67**（持仓 4 快照 + 选股 64 自 MacBook `stock_picks.json` 刷新 + 关注 NOK）。关注面板 `watchlist_panel.json` 为空；引擎 `/assistant/v1/watchlist` 读到峰哥关注 **NOK**（可用）。

### 1. 宏观
1. **午盘走弱、芯片承压**：CNBC 实时称大行财报潮后股市下跌、芯片股下滑（[CNBC](https://www.cnbc.com/2026/10/12/stock-market-today-live-updates.html) 12:49 ET）；另文梳理大行三季报要点（[CNBC](https://www.cnbc.com/2026/10/13/bank-earnings-live-updates.html) 12:36 ET）；Yahoo/IBD 盘面稿称纳指领跌、存储遭抛售（Finnhub/Yahoo 11:48 ET 稿摘要：美光、闪迪、SK 海力士卖压）。
2. **中国存储冲击续报**：CNBC 专题称长鑫存储（CXMT）等进展引发全球存储股抛售（[CNBC](https://www.cnbc.com/2026/10/13/cxmt-memory-chip-stock-rout.html) 12:28 ET）。
3. **地缘 / 能源**：伊朗加固核设施报道续见（[CNBC](https://www.cnbc.com/2026/10/13/iran-us-war-houthis-saudi-arabia-airport.html) 11:57 ET）；Paul Tudor Jones 称油价或因伊朗冲突再涨约 20–25 美元、并预警 2027 年股市承压（[CNBC 油](https://www.cnbc.com/2026/10/13/paul-tudor-jones-oil-iran.html)、[CNBC 2027](https://www.cnbc.com/2026/10/13/paul-tudor-jones-2027-really-challenging-year.html) 11:52 ET）；特朗普与俄柴油协议量级报道（[CNBC](https://www.cnbc.com/2026/10/13/trump-putin-zelenskyy-russia-ukraine-diesel-oil-price.html) 12:53 ET）。
4. 其他：午盘异动股含 Apple、Meta、Bumble、Fermi、高盛等（[CNBC](https://www.cnbc.com/2026/10/13/stocks-making-the-biggest-moves-midday-aapl-meta-bmbl-frmi-gs.html) 12:25 ET）；Character.ai 申请第 11 章破产（[CNBC](https://www.cnbc.com/2026/10/13/character-ai-chapter-11-disney-bid.html) 12:13 ET）。Fed 本窗无新闻稿。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· Yahoo/Finnhub：**SpaceX 股价因韩国 AI 存储交易崩盘遭重挫**，称回吐自 4 月初以来大部分涨幅（[Yahoo](https://finance.yahoo.com/markets/stocks/article/spacex-stock-slammed-as-ai-memory-trade-crumbles-in-south-korea-155356794.html) 11:53 ET）。Google News 续见「同意出席纽约市议会 AI 安全调查后跌约 4%」类稿（[Pluang/GNews](https://news.google.com/rss/articles/CBMipAFBVV95cUxNbm42RWpoTG8ya3ExSTFfdktmWkFnNDdhZVJVN2tlVFUyV2NoT2UzV3lzT29QZWFXdk1aS2xpNlczUVJwREdjNm9zZ1R2VU9VWlZ1SUpxR1ZEUmJqbk5uTGx5UTdwQmd0ejNldUczNURwWlVudnNRZV9feXp4SHh4WEZITFNBcjliNC1jWGlwVDdreVljSHUtWVdlZllDZTJZS2tzQQ?oc=5) 11:54 ET）。**CNBC：SpaceX 对电信威胁真实、路径分析**（[CNBC](https://www.cnbc.com/2026/10/13/spacex-wireless-telecom-threat.html) 11:59 ET）；Benzinga 分析师称 SpaceX 在发射准入与定价上挤压 AST SpaceMobile（[Benzinga/GNews](https://news.google.com/rss/articles/CBMi0AFBVV95cUxNV0pRcWhLZHNpazRsQzdaU2JCd3lMRzg2MTBndkFkVG53ZzJ3eGY5Nk9KNHpxaVFvY0sxR08yOE5VUFhzbWR1Q0RWd1BRTDV6NlA3djlIM3lpbjU3ajVIWnlrNF9QejEzdFFOVEZXRHgwUm8zUHpNaUs4OVVlM3M4RUdESURhWXRjLUgteGFXdlI4c2pucUxiVnU1T2JCeXhtWjM0ejNWWWxqUzFaeGJiWGZCN0JOTkFfTlg1ZFN4VS12U0pkVDJueHFzbXE0ZW1Q?oc=5) 12:12 ET）；Seeking Alpha 称 SpaceX 申请每年 456 次可复用星舰发射许可（[SA/GNews](https://news.google.com/rss/articles/CBMitAFBVV95cUxQcE1mcVdtbGtWalhMNDE1OGVJNDRFMlRiMkRvNlB4Wml6bnEyUUxremo4SnViQXBscXh0TG1QZk1oV2hqcTlDcDYxRG8zd0N5OHdqMEhyOG5kcnZFem1MLXF0ajdMazRTbEpZbnhUSkZWYXFlMWQwSjB6VmZYZXJ0dlFUNHJraUZSUjdzdkV5ejZ2Wms5SXNDYXlxWDM4QkpOVjVJemNKLUFSUFBEejVIWXRhNHY?oc=5) 11:54 ET）。EDGAR 无新申报。
2. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· 以太坊质押上线续报；GuruFocus 标题称**加入加密质押后股价下跌**（[GuruFocus/GNews](https://news.google.com/rss/articles/CBMitgFBVV95cUxQVWhHRWRPcXd1V3h0LURiV0RzMUpmLWdsUnpvbGFlMUd1MmVKOXMyczg0YmhrcUFELUQ1emY2SEdteHJaQVJnN1ZMbmV4Yjg4NTdZMHBKbm9SUFAxcjBLSnFKQW5WandDZjhBNE1SVllkWk9lUXFHS3lZZWJsMnRtLXY3VGZTaE0zNzZRaXU0YS1PUHFGMlNhVDlBd19vOFBzYzV6NS1DaVVsOXBHRmFRVGtqUXFYdw?oc=5) 12:03 ET；[Cryptonews/GNews](https://news.google.com/rss/articles/CBMiV0FVX3lxTE55aUp6TW1QNDhPX25GVzh6X21HdWpObGUtUmdFbUJMcDdFYzVYR0hSTWVXb2VNSXFSRjl3YVpMdERGTUhLNUhQM1M2SUgyLTR4dFo4VEdMYw?oc=5) 11:47 ET）。三季报日程 10/15（此前已报）。EDGAR 无新申报。
3. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· Simply Wall St 评论稿称在 AI 资本开支预警后**或被高估约 31%**（[SWS/GNews](https://news.google.com/rss/articles/CBMiygFBVV95cUxNeU9vSFZ0bUJlVDNmU2VLS3EtNVlrVDVlM0NZMG5FaTVGbzUtSXQtaXZFZ21DdGZRSWp3dldZR25fYUduZkdOaWtFNXM0NThTTGJwUEtaY0ZUSEpBRUhRR0ZmN3diZ1N5T2hhWTFmVndTdVJPa3NWY0VrbE96NEI4ZU9hS0M4bDJ1NnJLMUlQMVYtUmhRU19oVEdIVDZsdU03Nm9CX0xHZ2ZWYW1IcnZCeDQwb1Fyb0lmM2ZIeEU2SWR1dXhXNlZBUV9R0gHPAUFVX3lxTFBLYWRlM0JmLURMZ0wzTEdnVThBeWhUelVkdjRPM0w4cjJvLTg4clRVa0RmazlfQTFJai1XSS1GNTJVaDJfWjBjQV9hNVAxTjRzeTFkelE1QmdQMEJiamxRUjhON000akJTZVJfOUR6NDFQd0ROOWNaV1doNDFVLVdVS2xlUkJMWEJfV2ZuNVNBcXJoMVFxQzk2azJBTEdVSFcybnE1ZXJaUHdSekltRm1qSkhsYmwxeDlyNkhuQ0pLeHNGRWpxVHhWTUo1RXFUTQ?oc=5) 12:35 ET）；另有成交活跃度评论稿。无公司事件级公告；EDGAR 无新申报。
4. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· Kalkine 标题称**股价下滑、成交约 6,900 万股**（[Kalkine/GNews](https://news.google.com/rss/articles/CBMilAFBVV95cUxPQ01pZGFpcjBiWVJ6MGxYaExDeTNJVTBjQmR3c1J1ZUwtR0pHOTBrUFRSZUc0SXdtS3hFa0psN0lxM1VocnZGUDBsdTJSYWgzSzdtWTlSaWQyNmpmcFRsdFlzNFVIZFdLanVjLW8tZG1EbVlmZTRIOTJRVkRrWUlpTEM4UVlHa0pKZXl2eXphU19JemR2?oc=5) 12:03 ET）。Yahoo 另见 Inseego 宽带射频稿（弱相关）。EDGAR 无新申报。

#### 选股 / 关注命中（摘要）
5. **【选股】JNJ** · CNBC：医疗器械销售偏弱，股价下跌（[CNBC](https://www.cnbc.com/2026/10/13/jnj-earnings-q3-2026.html) 12:41 ET）；Yahoo 午间综述称 EPS 指引不及预期（[Yahoo](https://finance.yahoo.com/markets/stocks/articles/top-midday-stories-jpmorgan-shares-160059935.html?.tsrc=rss) 12:00 ET）。
6. **【选股】JPM** · 三季报电话会要点续报；CEO Dimon 警告客户面临 AI「责任转移」（[Banking Dive](https://www.bankingdive.com/news/jpmorgan-dimon-ai-agents-bank-customers-liability-transfer/832870/?.tsrc=rss) 11:59 ET）；Yahoo 称尽管三季报未达预期股价仍上涨（同上午间综述）。EDGAR **424B2 ×12**（例行票据定价）。
7. **【选股】MRK** · **EDGAR 8-K Item 5.02（12:36 ET）**：公告 Paul J. Diaz（Cressey & Company）自 2026-11-01 起加入默沙东董事会，2027 年 5 月股东会选举（[8-K 索引](https://www.sec.gov/Archives/edgar/data/310158/000031015826000237/0000310158-26-000237-index.htm)；[Exhibit 99.1](https://www.sec.gov/Archives/edgar/data/310158/000031015826000237/exhibit9911.htm)）。
8. **【选股】AAPL** · 发布 HomeView 智能家居屏端、展示 Siri AI（[CNBC](https://www.cnbc.com/2026/10/13/apple-homeview-smart-home-siri-ai.html) 12:52 ET）；Independent 称欧洲暂不销售（[Independent](https://www.independent.co.uk/tech/homeview-apple-europe-eu-siri-ai-b3066085.html?.tsrc=rss) 12:18 ET）。
9. **【选股】META** · Muse 相关财富效应稿；挑战英国在线安全监管费计算（[Yahoo](https://finance.yahoo.com/media-advertising/articles/meta-challenges-uk-media-regulator-161125967.html?.tsrc=rss) 12:11 ET）；Frontier 模型扩 AI 布局稿（[IBTimes](https://www.ibtimes.com/meta-unveiled-new-frontier-model-it-expands-its-ai-footprint-its-stock-climbing-3808529?.tsrc=rss) 12:03 ET）。
10. **【选股】AMAT** · 24/7 Wall St 称半导体设备股获利了结，**Applied Materials 跌约 7%**（[24/7 Wall St](https://247wallst.com/investing/2026/10/13/semiconductor-equipment-stocks-slide-as-investors-take-profits-on-a-huge-year-applied-materials-sinks-7-lam/) 12:53 ET）。
11. **【选股】AMD** · Fermi 因 AMD 支持其德州 222 MW AI 租约报道大涨约 16%（[TIKR](https://www.tikr.com/blog/fermi-soars-16-as-amd-backs-its-222-mw-texas-ai-lease-an-important-step?ref=yahoofinance&.tsrc=rss) 11:57 ET）。
12. **【选股】MU、SNDK** · 存储抛售与 SPCX/韩国 AI 存储叙事同框（见宏观 2、Finnhub 交叉命中）。
13. **【选股】AMZN** · 据报权衡 Decart 交易（[Yahoo](https://finance.yahoo.com/markets/stocks/articles/amazon-com-amzn-weighs-decart-160953253.html?.tsrc=rss) 12:09 ET）。
14. **【选股】OKLO、GEV** · Fool 评论稿（拆股关注 / 核燃料叙事），无公司公告。**【关注】NOK** 见持仓条。

#### SEC EDGAR（11:47 ET 起，67/67）
- JPM 424B2 ×12（11:53–12:47 ET，结构化票据定价/初步定价补充，例行）。
- **MRK 8-K Item 5.02**（12:36 ET，董事会增补 Paul J. Diaz）。**无持仓公司新申报。**

### 3. 盘中突发提示
- 持仓侧：**SPCX** 存储/韩国 AI 交易叙事下遭重挫报道，并续见电信竞争与星舰发射许可申请；**IBKR** 加密质押续报（有「股价下跌」类标题）；**NOK** 大成交下滑标题；**INTC** 仅估值评论。均无 8-K。
- 选股侧：JNJ 器械偏弱/指引；AAPL HomeView；AMAT 设备股获利了结（稿称跌约 7%）；**MRK 8-K 董事会人选**；AMD–Fermi；存储续压。
- 降级说明：Gateway 未连 → 持仓为 10/10 快照；Finnhub/选股/关注（NOK）已从 MacBook 刷新。

---
来源：Finnhub company-news、SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-13 13:49 ET（01:49 HKT）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级）
时间窗（美东）：**2026-10-13 12:57 – 13:49 ET**（港时 00:57 – 01:49 HKT；接上一档 run1014a）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ✅ **MacBook 已连接**；⚠️ 引擎 `connected=false`（Gateway 断线，`positions=[]`，心跳停于 2026-10-11）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）
- ⚠️ **Mac mini 离线**（不影响本档密钥与公开源）
- ⚠️ **Finnhub**：MacBook 钥匙串取钥，company-news 调用 67（HTTP 200×60 / 429×7），**本窗时间过滤后命中 0**（尾部 PCG–BE 等 7 只限流）；正文以 Yahoo/GNews/EDGAR/CNBC 为主
- SEC EDGAR ✅：12:57 ET 起申报，**67/67 读取成功**，本窗 9 份（JPM 424B2×2 + SCHEDULE 13G/13G/A×6；**ETR SCHEDULE 13G/A**）
- 公开 RSS ✅：CNBC Top（本窗 5 条）；Economy/Markets/Tech 本窗 0；Fed press_all 本窗 0；Yahoo 个股 RSS（21 只）；Google News（SPCX/INTC/NOK/IBKR）

股票池：去重 **67**（持仓 4 快照 + 选股 64 自 MacBook `stock_picks.json` 刷新 + 关注 NOK）。关注面板 follow=0；引擎 `/assistant/v1/watchlist` 读到峰哥关注 **NOK**（可用）。

### 1. 宏观
1. **午后续弱、芯片承压**：CNBC 实时更新称大行财报潮后股市下跌、芯片股下滑，并提及韩国隔夜重挫对存储的压力（[CNBC](https://www.cnbc.com/2026/10/12/stock-market-today-live-updates.html) 13:18 ET）。
2. **员工福利 / 医疗**：沃尔玛扩大员工福利，覆盖部分 GLP-1、吸入剂与胰岛素（含诺和诺德 Ozempic、礼来 Mounjaro 等，须事先授权）（[CNBC](https://www.cnbc.com/2026/10/13/walmart-glp-1s-inhalers-insulin-employee-benefits.html) 13:07 ET）——与选股 **WMT / LLY** 相关。
3. **政策与社安**：社安 2027 年 COLA 或高于平均的讨论稿（[CNBC](https://www.cnbc.com/2026/10/13/social-security-cola-2027.html) 13:34 ET）；大使人事变动（[CNBC](https://www.cnbc.com/2026/10/13/kimberly-guilfoyle-resign-trump-ambassador.html) 13:29 ET）。
4. 其他：波音 9 月交付 57 架（[CNBC](https://www.cnbc.com/2026/10/13/boeing-deliveries-september.html) 13:09 ET）。Fed 本窗无新闻稿。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· Yahoo/Stocktwits：**稿称 SPCX 跌约 5%**，因 **FAA 启动对 SpaceX 南德州拟扩至每年约 456 次星舰发射（及相应着陆）的环境审查（PEIS/公开征求意见）**（[Stocktwits/Yahoo](https://stocktwits.com/news-articles/markets/equity/spcx-stock-drops-5-faa-begins-environmental-review-of-space-x-s-ambitious-456-starships-a-year-expansion/cZxBoTuRBYj) 13:40 ET；[Bloomberg Law](https://news.bloomberglaw.com/environment-and-energy/spacex-plan-to-launch-456-starships-a-year-in-texas-under-review)；[Seeking Alpha](https://seekingalpha.com/news/4652557-spacex-seeks-approval-for-456-yearly-starship-launches-with-reusable-rockets)）。公开征求意见期至约 2026-11-30；现授权仍约 25 次发射/年量级——**审查≠批准**。Google News 本窗 SPCX 查询 0 条新链（Yahoo 已覆盖）。EDGAR 无新申报。
2. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· Google News 续报：**以太坊质押上线**（[Benzinga/GNews](https://news.google.com/rss/articles/CBMixwFBVV95cUxQYU9jc2JqREFQbGFDdUhPVGVGRnB3aWxyenFMcFdpQVo4OHVyZnp6ZERqdzd6NlRHaUNaWUZuWVNyVGdPdjVycEIzS3hLSU41S) 13:14 ET）；TradingView/Yahoo 标题称**加入加密质押后股价下跌**、临近 10/15 财报（[TradingView/GNews](https://news.google.com/rss/articles/CBMi0gFBVV95cUxNR01ERzNaakptNGx0Tk1wdVdnc0lhdGdfNkFaU1dDZk5hNGhzOFk1dXlBNGxBYXZBckZfb3kyMzd6eGQ4MGZSdmFiMDhNRFpfM) 12:58 ET；[Yahoo](https://finance.yahoo.com/markets/crypto/articles/interactive-brokers-stock-falls-adds-165843673.html)）。EDGAR 无新申报。
3. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· MarketBeat/GNews：机构 Fragasso 增持相关标题（[MarketBeat/GNews](https://news.google.com/rss/articles/CBMi0AFBVV95cUxQRTRoX0ZBWXU3WTF5NVBHS2tHUmdhSkVaQXdpM0dYVFU4RUQ2UzgyNHJ2UjJ3ZFNyOThxd251YTVHMTZTd3pHSWJ4RGNSQWFkd) 13:28 ET），属持股披露类，无公司事件级公告。EDGAR 无新申报。
4. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· 本窗 **Yahoo/GNews/EDGAR 均无新实质稿**。

#### 选股 / 关注命中（摘要）
5. **【选股】AMAT** · Investing.com/Yahoo：半导体设备前景不确定，**Applied Materials 股价大幅下滑**（稿称公司未给出行业开支展望）（[Yahoo](https://finance.yahoo.com/markets/stocks/articles/applied-materials-shares-slide-chip-170346016.html?.tsrc=rss) 13:03 ET）。
6. **【选股】DELL** · Dell CEO 否认 AI 泡沫担忧，称芯片供应紧张或延至 2030（[Stocktwits](https://stocktwits.com/news-articles/markets/equity/dell-ceo-rejects-ai-bubble-fears-says-chip-supply-could-stay-tight-through-2030) 13:19 ET）。
7. **【选股】WMT、LLY** · 见宏观 2（沃尔玛员工 GLP-1/胰岛素福利）；另 Prelude 与礼来合作乳腺癌试验 Phase 1 标题（[Stocktwits](https://stocktwits.com/news-articles/markets/equity/prelude-therapeutics-teams-up-with-lilly-to-test-experimental-breast-cancer-drug-in-phase-1-trial) 13:11 ET）。
8. **【选股】JPM** · 大行财报语境下财富收入等综述（[Yahoo 视频](https://finance.yahoo.com/video/why-jpmorgan-can-do-well-in-any-rate-environment-171201795.html?.tsrc=rss) 13:12 ET；[WealthManagement](https://www.wealthmanagement.com/wirehouse-news/wealth-revenues-climb-at-major-firms-masking-weaknesses-in-divisions) 13:39 ET）。EDGAR：**424B2×2** + **SCHEDULE 13G/13G/A×6**（例行/持股披露）。
9. **【选股】GOOGL** · Alphabet 与 Unity 合作 AI 游戏创作平台 Unity Spark（计划 2026 年晚些时候推出）（[Yahoo](https://finance.yahoo.com/technology/ai/articles/alphabet-googl-backs-ai-game-171359787.html?.tsrc=rss) 13:13 ET）。
10. **【选股】META、AAPL、NVDA、MU、AMD** · 评论/展望稿为主（Muse/$1,000 目标价讨论、苹果隐私与 AI 手机、Nvidia 牛市论点、美光对照等），无本窗公司 8-K。
11. **【选股】ETR** · EDGAR **SCHEDULE 13G/A**（13:46 ET，持股披露修订）。**【关注】NOK** 见持仓条（本窗无稿）。

#### SEC EDGAR（12:57 ET 起，67/67）
- JPM：424B2 ×2（13:14、13:32 ET，初步定价补充，例行）；SCHEDULE 13G/13G/A ×6（13:37 ET）。
- **ETR SCHEDULE 13G/A**（13:46 ET）。**无持仓公司新申报，无 8-K。**

### 3. 盘中突发提示
- 持仓侧：**SPCX** 本窗实质新料——FAA 对每年约 456 次星舰发射扩容启动环境审查，稿称股价跌约 5%；**IBKR** 加密质押续报（有「股价下跌」标题，临近 10/15 财报）；**INTC** 仅机构持股披露类；**NOK** 无新料。均无 8-K。
- 选股侧：AMAT 设备股下滑续报；DELL CEO 供应紧张至 2030；WMT/LLY 员工 GLP-1 福利；GOOGL–Unity Spark；JPM/ETR 例行 EDGAR。
- 降级说明：Gateway 未连 → 持仓为 10/10 快照；Finnhub 本窗过滤命中 0 且 7 只 429 → 以公开 RSS/EDGAR 为主；选股/关注（NOK）已从 MacBook 刷新。

---
来源：Finnhub company-news（本窗过滤 0 命中）、SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebSearch 核实。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-13 14:45 ET（02:45 HKT）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级）
时间窗（美东）：**2026-10-13 13:49 – 14:45 ET**（港时 01:49 – 02:45 HKT；接上一档 run1014b）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ✅ **MacBook 已连接**；⚠️ 引擎 `connected=false`（Gateway 断线，`positions=[]`，心跳停于 2026-10-11）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）
- ⚠️ **Mac mini 离线**（不影响本档密钥与公开源）
- ⚠️ **Finnhub**：MacBook 钥匙串取钥，company-news 调用 67（HTTP 200×60 / 429×7），**本窗时间过滤后命中 20**（尾部 PCG–BE 等 7 只限流）；正文以 Yahoo/GNews/EDGAR/CNBC 为主，Finnhub 作补充
- SEC EDGAR ✅：13:49 ET 起申报，**67/67 读取成功**，本窗 9 份（均为 JPM 424B2 例行定价补充）
- 公开 RSS ✅：CNBC Top（本窗 8 条）；Economy 1；Markets 2；Tech 0；Fed press_all 1（贴现率会议纪要）；Yahoo 个股 RSS（27 只）；Google News（SPCX/INTC/NOK/IBKR）

股票池：去重 **67**（持仓 4 快照 + 选股 64 自 MacBook `stock_picks.json` 刷新 + 关注 NOK）。关注面板 follow=0；引擎 `/assistant/v1/watchlist` 读到峰哥关注 **NOK**（可用）。

### 1. 宏观
1. **午后大盘平淡、芯片续弱**：CNBC 实时更新称标普大致持平、交易者消化银行财报，**芯片股下滑**（[CNBC](https://www.cnbc.com/2026/10/12/stock-market-today-live-updates.html) 14:45 ET）。
2. **通胀预期**：9 月 CPI 前瞻稿称物价涨幅或加速（[CNBC](https://www.cnbc.com/2026/10/13/september-consumer-price-index-inflation.html) 14:05 ET）。
3. **芯片诉讼**：特拉华州陪审团认定 **Arm 违反与高通许可协议**，仅判名义赔偿 **2 美元**，并认定干涉高通与 Meta 业务关系（[CNBC](https://www.cnbc.com/2026/10/13/delaware-jury-qualcomm-arm-license-agreement.html) 约 13:58–14:39 ET）——与选股 **META** 相关语境。
4. **Fed**：发布 8/17、9/9、9/16 贴现率会议纪要（[Fed](https://www.federalreserve.gov/newsevents/pressreleases/monetary20261013a.htm) 14:00 ET）。其他：共和党反对柴油交易、机场地缘冲突、高盛获投行俱乐部上调等。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· Google News **以太坊质押续报细节**：Finance Magnates 称费用合计上限为奖励的 **30%**、zerohash 托管不在 SIPC 保护内（[Finance Magnates/GNews](https://www.financemagnates.com/forex/interactive-brokers-adds-ether-staking-with-fees-capped-at-30-of-rewards/) 14:00 ET）；Crypto News / marketscreener 同步「9000 亿美元经纪商扩加密」「为合格客户上线加密质押」（14:05 ET）。三季报仍定 **10/15**。Yahoo 本窗 0；EDGAR 无新申报。
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· 本窗 **无 FAA 扩容新料**（上一档 13:40 ET 已报）。Yahoo 连锁稿：Bernstein 下调 AT&T 等电信目标，归因 **SpaceX 扩大无线野心**（[Yahoo/Barron's](https://finance.yahoo.com/m/31ea68fa-e047-3319-9bd7-5c6dbb28260b/at%26t-stock-got-downgraded..html) 14:35 ET）；另 Musk 评论中国存储芯片牵连美光标题（[Yahoo](https://finance.yahoo.com/m/2090cc23-fb93-31af-93ed-5e8f238b941d/micron-stock-is-falling.-elon.html) 14:29 ET，属 Musk/存储语境，非 SPCX 公司公告）。GNews/EDGAR 本窗 SPCX 0。
3. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· Finnhub 仅「最活跃股」列表类标题（14:00–14:05）；Yahoo MSI/OCP 数据中心展会稿与 INTC 共现弱相关。**无公司事件级公告**；EDGAR 无新申报。
4. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· Finnhub 仅「最活跃」列表共现；Yahoo/GNews/EDGAR **无新实质稿**。

#### 选股 / 关注命中（摘要）
5. **【选股】UNH** · 上调全年盈利展望、三季报超预期续报；稿称盘前曾涨约 3.9%（[Yahoo](https://finance.yahoo.com/) 14:07 / 13:55 ET 标题）。
6. **【选股】MSFT** · Barron's/Yahoo：微软股价冲向纪录高位、华尔街上调 AI 赢家叙事（[Yahoo](https://finance.yahoo.com/) 14:23 ET）。
7. **【选股】META** · Truist 续看多：Muse 提振后仍可再涨约 35% 类标题（[Yahoo](https://finance.yahoo.com/) 14:25 ET）；宏观条 Arm–高通案提及 Meta。
8. **【选股】MU、AMAT、SNDK** · 存储/设备续弱：稿称美光早盘跌约 4.1%、应用材料遭重挫；盘中直播「芯片下滑」（[Yahoo](https://finance.yahoo.com/) 14:11–14:29 ET）。
9. **【选股】NVDA** · Les Echos/Investing：英伟达拟入股四家法国科技初创；另少数股权入股法国医疗站 Doctolib（[Yahoo](https://finance.yahoo.com/) 13:53–14:26 ET）。
10. **【选股】AAPL、GOOGL、AMZN** · 苹果传闻约 299–350 美元 Siri 智能家居设备挑战亚马逊/谷歌（多稿 13:50–14:13 ET）。
11. **【选股】JPM** · 杰米·戴蒙预警下一轮信用周期（[Yahoo](https://finance.yahoo.com/) 14:03 ET）；银行信贷「干净」但投资者担忧后续。EDGAR：**424B2 ×9**（14:02–14:41 ET，例行定价补充）。
12. **【选股】WMT、DELL、NEE** · 沃尔玛 AI 聊天机器人助业务；戴尔估值/积压讨论；NextEra 估值相对历史便宜类评论。**【关注】NOK** 见持仓条（本窗无实质稿）。

#### SEC EDGAR（13:49 ET 起，67/67）
- JPM：424B2 ×9（14:02–14:41 ET，定价/初步定价补充，例行）。**无持仓公司新申报，无 8-K。**

### 3. 盘中突发提示
- 持仓侧：**IBKR** 质押续报（费率上限 30%、临近 10/15 财报）；**SPCX** 本窗无 FAA 新料，仅电信竞争/Musk 语境连带；**INTC/NOK** 无实质新料。均无 8-K。
- 选股侧：UNH 展望上调续；MSFT 冲高叙事；META/Muse；MU/AMAT 芯片承压；NVDA 法国投资；JPM 信用周期警示 + 例行 EDGAR。
- 宏观：芯片股下滑、CPI 前瞻、Arm–高通名义赔偿、Fed 贴现率纪要。
- 降级说明：Gateway 未连 → 持仓为 10/10 快照；Finnhub 7 只 429（PCG–BE）→ 公开 RSS/EDGAR 已覆盖重点；选股/关注（NOK）已从 MacBook 刷新。

---
来源：Finnhub company-news（本窗过滤 20 命中）、SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebSearch 核实。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-13 15:44 ET（03:44 HKT）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级）
时间窗（美东）：**2026-10-13 14:45 – 15:44 ET**（港时 02:45 – 03:44 HKT；接上一档 run1014c）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ✅ **MacBook 已连接**；⚠️ 引擎 `connected=false`（Gateway 断线，`positions=[]`，心跳停于 2026-10-11）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）
- ⚠️ **Mac mini 离线**（不影响本档密钥与公开源）
- ⚠️ **Finnhub**：MacBook 钥匙串取钥，company-news 调用 67（HTTP 200×60 / 429×7），**本窗时间过滤后命中 12**（多为「盘中活跃股」列表共现，无持仓实质稿）；正文以 Yahoo/GNews/EDGAR/CNBC 为主
- SEC EDGAR ✅：14:45 ET 起申报，**67/67 读取成功**，本窗 17 份（JPM 424B2×13 + FWP×2；COST 144×1；FNV 6-K×1 例行财报日程）
- 公开 RSS ✅：CNBC Top 9；Economy/Markets/Fed 0；Tech 2；Yahoo 个股 RSS（持仓+焦点）；Google News（SPCX/INTC/NOK/IBKR）

股票池：去重 **67**（持仓 4 快照 + 选股 64 自 MacBook `stock_picks.json` + 关注 NOK）。关注面板 follow=0；引擎 `/assistant/v1/watchlist` 读到峰哥关注 **NOK**（可用）。

### 1. 宏观
1. **尾盘大盘大致持平、芯片续弱**：CNBC 实时更新称标普变动不大、交易者消化银行财报，**芯片股下滑**（[CNBC](https://www.cnbc.com/2026/10/12/stock-market-today-live-updates.html) 15:38 ET）。
2. **银行财报收束**：CNBC 汇总摩根大通、高盛、富国、花旗三季报要点（[CNBC](https://www.cnbc.com/2026/10/13/bank-earnings-live-updates.html) 15:12 ET）；**杰米·戴蒙称摩根大通阻断 Muse、Instinct 等外部 AI 代理直接操作用户账户**（[CNBC](https://www.cnbc.com/2026/10/13/jpmorgan-ai-agents-account-access.html) 14:46 ET），并试点内部 Smart Cash。
3. **Paul Tudor Jones** 称 2027 年可能对股市「非常艰难」（[CNBC](https://www.cnbc.com/2026/10/13/paul-tudor-jones-2027-really-challenging-year.html) 15:21 ET）。
4. 其他：社保 2027 年 COLA 或高于均值的讨论稿（[CNBC](https://www.cnbc.com/2026/10/13/social-security-cola-2027.html) 14:51 ET）。Fed 本窗无新闻稿。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· Yahoo 解读稿：**SpaceX/Tesla 德州 Terafab 芯片园区**（Grimes County；一期刊约 **168 亿美元**、远期四期申请合计可达约 **1194 亿美元** 量级，属激励申请口径）（[Yahoo](https://finance.yahoo.com/technology/ai/articles/spacex-spcx-building-texas-chip-191455161.html) 15:14 ET；[SpaceX Updates](https://www.spacex.com/updates/terafab)）。Google News：**SpaceX 股价回落致马斯克身家再次跌破 1 万亿美元**，稿称 SpaceX 跌逾约 3%、财富蒸发约 **263 亿美元**量级（[bloomingbit/GNews](https://en.bloomingbit.io/feed/news/122154) 约 15:01 ET；另有稿称跌约 4.3%/Forbes 估约 9720 亿美元）。EDGAR 无新申报。
2. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· Google News **以太坊质押续报**（Altcoin Buzz 等，[GNews](https://news.google.com/rss/search?q=Interactive%20Brokers%20OR%20IBKR&hl=en-US&gl=US&ceid=US:en) 14:46 ET）；Finance Magnates 等同日细节（费用合计上限奖励 **30%**、zerohash 托管、非 SIPC）上一档已报。三季报仍定 **10/15**。Finnhub/Yahoo 本窗 0 实质新稿；EDGAR 无新申报。
3. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· Yahoo 仅弱相关/列表类（最高法院案评论、美光连带标题）；**无公司事件级公告**；EDGAR 无新申报。
4. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· Yahoo/GNews/Finnhub/EDGAR **无新实质稿**。

#### 选股 / 关注命中（摘要）
5. **【选股】AAPL** · **发布 HomeView 智能家居中枢**（约 **299 美元**、7 寸屏、Siri AI；预售即日起、约 11/13 发货）；CNBC/Apple Newsroom（[CNBC](https://www.cnbc.com/2026/10/13/apple-homeview-smart-home-siri-ai.html) 15:23 ET；[Apple](https://www.apple.com/newsroom/2026/10/meet-apple-homeview-a-new-way-to-enjoy-entertainment-and-manage-the-home/)）。独立报称欧洲暂不销售。
6. **【选股】JPM** · 阻断外部 AI 代理直连账户（见宏观 2）；EDGAR：**424B2 ×13 + FWP ×2**（14:46–15:41 ET，例行票据/定价补充）。
7. **【选股】META** · CNBC 称 Muse 家族发布后连续第二日上涨（[CNBC Investing Club](https://www.cnbc.com/investingclub/2026/10/13/meta-shares-rise-for-a-second-straight-day-as-new-ai-model-family-impresses.html) 14:55 ET）；TheStreet/Yahoo：Cathie Wood 在发布后卖出 META 类标题（14:48 ET）。
8. **【选股】DELL** · Michael Dell 称 AI 需要保障与政府角色（[CNBC](https://www.cnbc.com/2026/10/13/michael-dell-ai-safeguards-government.html) 15:08 ET）。
9. **【选股】MU、AMAT、LITE** · 美光续跌叙事（Rosenblatt 看涨空间类评论；Trefis）；Lumentum/光模块涨幅对比稿；尾盘「科技股走软」（[Yahoo](https://finance.yahoo.com/markets/stocks/articles/sector-tech-stocks-softer-afternoon-1941) 约 15:41 ET）。
10. **【选股】WMT** · 为员工免费覆盖部分 GLP-1、吸入剂与胰岛素（[CNBC](https://www.cnbc.com/2026/10/13/walmart-glp-1s-inhalers-insulin-employee-benefits.html) 14:48 ET）。
11. **【选股】FNV** · EDGAR **6-K**：宣布 **11/11 盘后**发布三季报、**11/12 08:00 ET** 电话会（[SEC](https://www.sec.gov/Archives/edgar/data/1456346/000110465926115442/0001104659-26-115442-index.htm) 15:25 ET）——例行日程，非经营公告。
12. **【选股】COST** · Form **144**（15:26 ET，例行）。**【关注】NOK** 见持仓条（本窗无实质稿）。Finnhub 12 条本窗命中均为指数活跃股列表，未单列。

#### SEC EDGAR（14:45 ET 起，67/67）
- JPM：424B2 ×13、FWP ×2（例行）。
- FNV：6-K（三季报日程）。
- COST：144。
- **无持仓公司新申报，无 8-K。**

### 3. 盘中突发提示
- 持仓侧：**SPCX** Terafab 芯片园区续解读 + 多稿称股价回落拖累马斯克身家；**IBKR** 质押续报、临近 10/15 财报；**INTC/NOK** 无实质新料。均无 8-K。
- 选股侧：AAPL HomeView 正式发布；JPM 阻断外部 AI 代理；META/Muse 续；MU/科技尾盘走软；WMT 员工 GLP-1 福利；FNV 例行财报日程 6-K。
- 宏观：尾盘平淡、芯片续弱；PTJ 看淡 2027；银行财报收束。
- 降级说明：Gateway 未连 → 持仓为 10/10 快照；Finnhub 7 只 429 且本窗实质命中弱 → 公开 RSS/EDGAR/WebSearch 已覆盖重点；选股/关注（NOK）已从 MacBook 刷新。

---
来源：Finnhub company-news（本窗过滤 12 命中，多为列表共现）、SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebSearch 核实。只读，不下单，不含买卖建议。
