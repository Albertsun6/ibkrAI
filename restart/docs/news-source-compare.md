# 新闻数据源对比：免费 vs 付费（峰哥个人 AI 交易助手）

- 调研时间：2026-09-27（香港时间）
- 场景：美股和期权；人在香港；覆盖盘前、盘中、盘后、隔夜全时段；持仓即时警报；AI 影响分析。已经有 IBKR MCP connector。
- 规则：价格只写有来源的。标 **【官方】** 的来自厂商官网或文档；标 **【第三方】** 的来自评测或搜索摘要；标 **【未核实】** 的是没能在官方页面确认的。所有价格都是美元/月。

---

## 1. 总表

| 来源 | 价格/月 | 推送还是轮询 | 延迟（量级） | 覆盖 | 全文？ | 接入工作量 | 备注 |
|---|---|---|---|---|---|---|---|
| **IBKR TWS API：免费新闻源**（Briefing.com Analyst Actions `BRFUPDN`、Briefing.com General Market Columns `BRFG`、Dow Jones Newsletters `DJNL`） | **$0**【官方】 | **推送**（`reqMktData` → `tickNews`）+ 历史查询 | 实时标题（官方说「receive headlines as they are released」）；没有公开秒级数据 | 分析师评级变动（Briefing）、市场评论、道琼斯简报；**不是完整的突发新闻线** | **有**（`reqNewsArticle` 按 ID 取正文） | 中：要常驻 **TWS 或 IB Gateway** + 写 socket 客户端 | 已有账户，零新增成本，免费拿到分析师评级变动 |
| **IBKR TWS API：Benzinga（「Benzinga Breaking News via API」）** | **$35**【官方 IBKR 文档】 | **推送** | 实时突发标题 | Benzinga 突发新闻（财报、并购、FDA、评级等）| **有**（`reqNewsArticle`）| 中（同上，改一下 provider code 就行）| **性价比最高的付费升级**；API 订阅和 TWS 界面里看新闻是分开收费的 |
| IBKR：Dow Jones Real-Time News（北美） | $30【IBKR 加拿大官网页面；香港实体价格可能不同】 | 只在 TWS 界面里 | 实时 | 道琼斯实时新闻 | 界面内有 | — | **当前 IBKR 文档列出的 API 新闻源里没有它**，自动化程序用不了 |
| IBKR：Dow Jones Global Market News / News Service | $199 / $115【来自 IBKR 香港旧 IBIS 页面，可能过时】；DJ News Service $115、Institutional News $214【IBKR 加拿大页面】 | 只在界面里 | 实时 | 机构级 | 界面内有 | — | 同上，API 用不了；对这个场景来说太贵 |
| IBKR：The Fly | 界面版 $30，**API 版 $600**【IBKR 加拿大页面】；旧文档写的是 $35 / $1,000【第三方 PDF】 | 界面版不能程序化；API 版推送 | 实时 | 精选「只保留影响股价的」短讯 | 有 | 中 | API 版太贵；而且**当前 IBKR 文档的 API 新闻源里没有 The Fly**（2022 年的发布说明里有），**订阅前要找 IBKR 确认** |
| IBKR：Briefing.com In Play / In Play Plus / Trader（API） | $40 / $60 / $325【来自旧 IBIS 页面和第三方 PDF，未在当前官方页核实】 | 界面版 / Trader 版带 API | 实时 | 盘前异动股、评级、日历 | 有 | 中 | Analyst Actions 通过 API 本来就免费；更贵的档位对个人来说价值待定 |
| **Benzinga Pro（终端）** | Basic $37、Streamlined $147、Essential $197（有 AI、Squawk、Signals）；High Beta Squawk 加 $99【官方】| 界面推送 + 音频 | 实时（「比 Bloomberg/CNBC 快 15 分钟」是**厂商自述**）| 最全的零售快讯 | 有 | **不能接程序**（是给人看的） | 适合人盯盘，不适合 AI 流水线 |
| **Benzinga 原生 API**（REST + WebSocket） | **要找销售报价**（Benzinga 官网公开的授权联系邮箱（入库时略去））【官方】；AWS 上有免费的 Basic 档【官方】 | WebSocket 推送（新闻、财报、评级、实时电话会逐句）+ REST 增量 | 实时 | 最全；带 `importance_rank` 1–5 和 WIIM 频道 | 付费档有全文；**免费档只有标题 + 导语 + 链接** | 中高 | 免费档可以拿来补充标题；付费价格不透明 |
| **Massive（原 Polygon）新闻** | 免费 Basic $0（5 次/分钟、2 年历史）；Starter $29、Developer $79、Advanced $199【官方】 | 轮询（REST） | **个人档每小时更新**【第三方，引用官方文档】| 按 ticker 打标签的新闻，自带 sentiment 和理由 | 否（元数据 + 链接）【第三方】 | 低 | 适合盘前批量简报和预筛，**不适合即时警报**；标注「Individual use only」 |
| **Massive × Benzinga 数据集** | **$99**【官方】 | REST（是否有推送没核实） | 实时（没核实具体延迟） | Benzinga 新闻 + 分析师评级 | 未核实 | 低到中 | 想用 REST 拿 Benzinga 时的另一条路；比 IBKR 的 $35 贵 |
| **Finnhub** | 免费 $0：60 次/分钟，公司新闻「1 year and real-time updates」，**Personal Use**【官方】；分模块：Market Data Basic $49.99 等【官方页面数据】；**All-In-One $3,500，按年付**【官方】 | 免费档轮询；新闻 WebSocket 要 **Premium**（哪一档包含没说清） | 免费 REST 分钟级（取决于你的轮询频率）| 公司新闻、财报日历（免费档限 1 个月）、新闻稿要 Enterprise | 否（标题 + 摘要 + 链接） | 低 | 免费档是很好的轮询兜底；**付费 WebSocket 新闻有用户反映只推旧新闻、断线、客服不回复** |
| **Alpha Vantage** `NEWS_SENTIMENT` | 免费 $0：**25 次/天**；Premium $49.99（75 次/分钟）起【官方】 | 轮询 | 未核实 | 新闻 + 情绪分，可以按 topic 过滤 | 否（摘要） | 低 | 免费额度只够每天 1–2 次批处理；新闻不是它的强项 |
| **Tiingo News** | Starter $0；**Power $30**（个人）；内部商用 $50【官方】 | 轮询（REST）；第三方称没有新闻 WebSocket | 未核实 | 聚合 120+ 来源，按 ticker 打标签【第三方】| 否（描述字段）【未核实】| 低 | 可查询的新闻历史只有 3 个月；只能内部使用 |
| **Alpaca News**（来源是 Benzinga） | 2022 年上线时「limited-time beta，免费」【官方博客】；现在的官方定价表**没写新闻是否收费**【未核实】；Basic 免费 / Algo Trader Plus $99【官方】 | **WebSocket 推送** + REST | 实时（有用户讨论免费档的延迟和可靠性）| Benzinga 子集；「平均每天 130+ 篇」【官方】 | **有**（`content` 字段） | 低到中；**要开 Alpaca 账户**（香港居民能否开户、纸面账户是否够用，都没核实）| 可能是免费拿到 Benzinga 推送流的途径，但覆盖量小 |
| **NewsAPI.org** | 免费开发档（**文章延迟 24 小时**、100 次/天、**不能用于生产**）；Business $449；Advanced $1,749【官方】 | 轮询 | 免费档 24 小时 | 通用新闻，不是金融专用 | **否**（官方明说不提供全文）| 低 | **不推荐** |
| **RavenPack / Bigdata.com** | 个人：**按 token 付费**，注册送免费额度【官方】；具体单价没在官方页读到（第三方博客称约 $8–$98 / 百万 token【未核实】）；企业版要谈合同 | API / MCP（查询式） | 未核实 | 机构级事件分析（relevance、novelty、sentiment）| 按内容档位 | 低（有 MCP）| 适合 AI「深挖」查询，不是便宜的实时推送流 |
| **SEC EDGAR 8-K Atom** | $0【官方】 | 轮询（上限 10 次/秒，必须带含联系邮箱的 User-Agent）| 分钟级（取决于轮询频率；受理时间是公告时间的上限）| **一手**：财报（item 2.02）、重大事件 | **有**（原文件）| 低 | 免费里最可靠的财报/事件触发源 |
| **CNBC RSS** | $0 | 轮询（feed 的 `ttl` 是 60 分钟）| 分钟到小时 | 宏观和大盘头条 | 否 | 低 | 2026-09-27 实测可以访问；路透的免费 RSS 已在 2020 年停掉 |
| **BLS / FRED 日历** | $0【官方】 | 定时 | 按计划发布（CPI、非农在 8:30 ET）| 宏观日历和数据 | 是 | 低 | 宏观部分免费就够了 |

主要来源：
- IBKR API 新闻源和 $35：https://www.interactivebrokers.com/docs/general/market-data-subscriptions/popular-market-data-subscriptions/news-data
- TWS API 新闻功能：https://interactivebrokers.github.io/tws-api/news.html
- 2022 年 API 新闻发布说明：https://ibkrguides.com/releasenotes/api/tws/prod-2022.htm
- IBKR 加拿大价格页：https://www.interactivebrokers.ca/en/pricing/free-research-news-services-od.php
- 旧 IBIS 页面：https://www.interactivebrokers.com.hk/ibis/en/information_services_nonpro.php
- 旧 PDF：https://www.rietumu.com/lv/documents/russian/trading/research_and_news.pdf
- Benzinga：https://www.benzinga.com/pro/pricing ；https://www.benzinga.com/apis/cloud-product/stock-market-news-api/ ；https://docs.benzinga.com/ws-reference/overview ；https://aws.amazon.com/marketplace/pp/prodview-xwgvhwowjmw3g ；https://benzinga-2.mintlify.app/api-reference/news-api/wiims/get-wiims
- Massive：https://massive.com/pricing ；https://aifinhub.io/articles/polygon-io-news-api-2026/
- Finnhub：https://api.finnhub.io/pricing ；https://finnhub.io/pricing ；https://apis.io/asyncapis/finnhub/finnhub-asyncapi/ ；https://github.com/finnhubio/Finnhub-API/issues/574
- Alpha Vantage：https://www.alphavantage.co/premium/ ；https://www.alphavantage.co/documentation/
- Tiingo：https://www.tiingo.com/about/pricing ；https://adanos.org/insights/blog/best-financial-news-sentiment-apis-2026/
- Alpaca：https://docs.alpaca.markets/us/docs/about-market-data-api ；https://docs.alpaca.markets/us/docs/historical-news-data ；https://docs.alpaca.markets/us/docs/streaming-real-time-news ；https://alpaca.markets/blog/introducing-news-api-for-real-time-fiancial-news/
- NewsAPI：https://newsapi.org/pricing
- Bigdata / RavenPack：https://docs.bigdata.com/getting-started/bigdata_pricing ；https://bigdata.com/blog/understanding-token-based-usage
- SEC：https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data

---

## 2. 免费和付费差多少（按维度）

| 维度 | 纯免费组合（Finnhub 免费 + EDGAR + RSS + Massive 免费 + IBKR 免费源） | 加上低价付费（IBKR Benzinga API $35） |
|---|---|---|
| **延迟 / 形态** | 大多是**轮询**：Finnhub 按你的频率（比如每 1–5 分钟）；Massive 每小时；CNBC RSS ttl 60 分钟；NewsAPI 免费档延迟 24 小时。IBKR 免费源是推送，但内容窄。 | **推送**：突发标题一发布就推到 `tickNews`，不用轮询。 |
| **突发新闻覆盖** | 零散，靠多源拼接，去重工作量大。 | Benzinga 突发线（零售交易员最常用的快讯源之一）。 |
| **财报** | **基本够用**：EDGAR 8-K item 2.02 是一手来源，加上 Finnhub 日历。 | 多了 Benzinga 的财报快讯（数字、是否超预期），更快、更好解析。 |
| **分析师评级变动** | IBKR 免费的 **Briefing.com Analyst Actions** 已经覆盖。 | Benzinga 评级快讯是补充。 |
| **SEC 文件** | EDGAR 免费、一手、有全文。 | 无差别。 |
| **宏观** | BLS、FRED 日历免费就够；数据发布后的市场解读靠 RSS 或新闻。 | 突发宏观和政策头条更快。 |
| **全文** | Finnhub、Massive、Alpha Vantage、NewsAPI 基本只有标题 + 摘要 + 链接（抓取链接正文受网站条款限制）；EDGAR 和 IBKR 免费源有正文。 | IBKR `reqNewsArticle` 能取正文，**对 AI 影响分析最有价值**。 |
| **可靠性** | 多个免费 API 要自己处理限流、断线、字段不一致。 | 走券商的同一条连接，但**依赖 TWS/IB Gateway 常驻**（下面第 3 节）。 |
| **限流** | Finnhub 60 次/分钟；Massive 5 次/分钟；Alpha Vantage 25 次/天；EDGAR 10 次/秒。 | 推送流不按次计费（IBKR 自己的市场数据线路限制另算，这里没核实）。 |
| **使用条款** | Finnhub 免费档是「Personal Use」；Massive 是「Individual use」；Tiingo「Internal Use Only」；NewsAPI 免费档**禁止生产用途**。个人自用基本合规，**不能转发给别人或商用**。 | IBKR 订阅是给账户本人用的；给别人转发内容需要另行授权（按一般条款推断，没核实具体条文）。 |

**结论（免费 vs 付费）**：
- **定时简报**（盘前 20:00 主简报、早上 07:30 隔夜摘要）：免费源已经够用。财报、8-K、宏观、评级这些核心事件都有一手或免费来源，AI 做的是汇总和归因。
- **持仓即时警报**：免费组合的主要短板是：
  1. 大多是轮询，延迟在分钟到小时级；
  2. 突发新闻覆盖零散；
  3. 大多拿不到全文。
  
  这正好是 IBKR 那 $35/月补上的部分。相对 10 万美元账户，这笔钱可以忽略。
- 更贵的档位（Benzinga Pro Essential $197、The Fly API $600、DJ Global $199、Finnhub All-In-One $3,500、企业级 RavenPack）对这个场景边际价值很低。原因是 §3 的研究结论：抢秒级速度打不过算法，个人工具的价值在于覆盖和归因。

---

## 3. 和峰哥现有环境的集成

- **IBKR 新闻 API 必须常驻 TWS 或 IB Gateway**：官方原话是「for an application to connect to the API there must first be a running instance of TWS or IB Gateway」，而且「a headless session of TWS or IBGW without a GUI is not supported」。来源：https://interactivebrokers.github.io/tws-api/initial_setup.html 。要 24/5 无人值守，一般要在一台常开的机器或 VPS 上运行 IB Gateway；第三方资料提到可以用 IBC 工具自动登录（【第三方】https://newyorkcityservers.com/blog/interactive-brokers-vps-tws-ib-gateway ）。
- **Client Portal Web API**：新闻功能是在 TWS API（v973.02+）里提供的。在 Web API 文档里**没有找到新闻标题/正文接口**（官方文档页没能完整抓取，这个判断来自搜索结果，**标为【未完全核实】**）。来源：https://www.interactivebrokers.com/campus/ibkr-api-page/webapi-doc/ ；https://interactivebrokers.github.io/cpwebapi/
- **现有 IBKR MCP connector**（user-IBKR）：工具列表里有持仓、订单、行情快照、期权数据、提醒、自选股、主题等，**没有新闻工具**（只有 `whats_new`，那是服务器更新日志）。所以新闻需要另外接入：
  - TWS API（跑 IB Gateway），或
  - 其他来源的 REST/WebSocket。
  
  MCP 可以继续负责「持仓、期权暴露、价格确认」，这部分正好用于警报的重要性打分。
- **API 新闻源的范围**：当前 IBKR 文档说 API 只支持 4 家：BRFUPDN、BRFG、DJNL（免费）和 BZ（$35）。所以**订阅 IBKR 界面里的 Dow Jones 实时新闻或 The Fly 界面版，程序是拿不到的**，别买错。2022 年的发布说明还列了 Briefing Trader、Fly on the Wall、Midnight Trader 的 API 订阅，和当前文档对不上，订阅前要问 IBKR 客服。

---

## 4. 建议

**起步（$0）**：
1. 跑 IB Gateway，接入 TWS API 的**免费源**：Briefing Analyst Actions（评级变动）、Briefing General Market Columns、DJ Newsletters，全部是推送、有正文。
2. **SEC EDGAR 8-K** 轮询（财报和重大事件，一手来源），加 **Finnhub 免费档**轮询持仓公司新闻（每 1–5 分钟一次，在 60 次/分钟限额内）和财报日历。
3. **BLS / FRED** 做宏观日历，CNBC RSS 看大盘头条。
4. 可选：Massive 免费新闻（自带 sentiment）用于盘前批量预筛。可选：试 Alpaca 新闻 WebSocket（Benzinga 子集，是否免费、能否开户都**待核实**）。

**第一步升级（推荐，$35/月）**：订阅 IBKR 的 **「Benzinga Breaking News via API」**。
- 同一条 TWS API 连接，改一下 provider code 就能用；
- 推送加正文；
- 直接补上免费组合在突发新闻和即时警报上的短板。

**第二步（视需要）**：
- 想要 REST 过滤（`importance_rank`、WIIM）或不想依赖 IB Gateway：可以考虑 **Massive × Benzinga（$99）**，或向 Benzinga 要原生 API 报价（价格不公开）。
- 想让 AI 做深度事件查询：可以试 **Bigdata.com（RavenPack）** 按 token 付费（有免费额度，单价未核实）。
- 如果他本人也想盯盘听快讯：**Benzinga Pro**（$37–$197）是给人看的终端，和 AI 流水线是两回事。

**不推荐**：
- NewsAPI：免费档延迟 24 小时，付费档 $449 起而且不是金融专用。
- Finnhub All-In-One（$3,500）。
- The Fly API（$600）。
- DJ Global Market News（$199，而且 API 拿不到）。
- 企业级 RavenPack 合同。
