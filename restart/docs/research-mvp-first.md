# 调研：个人 AI 美股交易助手的第一个 MVP，做「盘前（事前）」还是「盘后复盘」？

- 调研日期：2026-09-27（香港时间）
- 对象：峰哥（香港，IBKR 交易美股和期权，账户约 10 万美元）
- 范围：只看别人怎么做、有什么证据、能用哪些数据源。**这不是项目计划**，也没有动任何 GitHub 仓库。
- 说明：每条结论都附了来源 URL。标「厂商自述」的是营销口径，没有独立验证。部分页面（Bloomberg 新闻稿、Investopedia）抓取被拦，只引用了搜索结果里的标题/摘要，文中会注明。

---

## 0. 结论先说（TL;DR）

1. **大厂 AI 功能的共同核心是「新闻摘要 + 按持仓/自选股过滤」**，交付形式分两种：
   - **近实时滚动摘要**：IBKR、Benzinga Pro、TradingView。
   - **每日简报 / 盘前日报**：Tiger 自选股日报「美股开盘前推送」、moomoo 日报/周报、Robinhood Portfolio Digests 和 Schwab Portfolio Insights 的「持仓为什么动 + 即将发生的事件」。
   
   没有一家把「收盘复盘」当作唯一的核心。Robinhood 和 Schwab 的「portfolio 为什么动」偏复盘，但也都带了「upcoming events」。专门做 AI 盘前简报的初创产品已经是一个细分品类（Primed、TearSheet、Convexity 等）。
2. **交易员的日程公认是「盘前准备 + 盘后复盘」两段**。新闻/催化剂筛选全部集中在盘前，盘后复盘主要看自己的执行和纪律（Steenbarger 的 daily report card），跟新闻关系不大。
3. **学术证据**：LLM 判断新闻方向的能力真实存在（Lopez-Lira & Tang：GPT-4 对「初始反应」的组合日命中率约 90%），但**这部分初始反应不可交易**。可交易的只是后续漂移，主要在小盘股和负面新闻上，而且会随 LLM 普及而衰减。新闻在秒级甚至更短时间内被算法吃掉（美联储 IFDP 1233）。回测还有记忆/前视偏差。结论：**人工驱动的个人工具不要拼速度，要拼「覆盖全、过滤准、联系到自己持仓和期权」**。
4. **时间结构对盘前有利**：现在只有约 3% 的标普 500 财报在盘中提交到 SEC（2022–2026）。盘前公告的中位时间约 07:02 ET，盘后约 16:16 ET。另有研究发现，盘前公布财报的股票，信息进入价格更慢，波动持续更久，对期权交易者有意义。
5. **（按峰哥补充要求）全时段持续监控**：美股现在盘前、盘中、盘后、隔夜几乎覆盖 24/5（IBKR 隔夜 20:00–03:50 ET；Blue Ocean 20:00–04:00 ET；Robinhood 24 Hour Market 周日 20:00 至周五 20:00 ET；交易所 23/5 计划 2026-12-06 上线）。行业做法是**推送/流式（WebSocket）+ 按重要性过滤**，不是固定频率轮询。个人版建议「定时简报（按时段）+ 持仓高影响事件即时推送 + 睡眠静默」，详见 §5–§7。
6. **数据源**：个人版可以低成本起步，组合用 Finnhub 免费层、Massive（原 Polygon）免费新闻、Alpha Vantage NEWS_SENTIMENT、CNBC RSS、SEC EDGAR、BLS/FRED 日历。Benzinga 原生 API 要找销售报价，但 Massive 上的 Benzinga 数据集是 $99/月。**Seeking Alpha 没有找到官方公开 API**。

---

## 1. 现有产品把什么放在最前面 / 当作核心

### 1.1 券商 AI 工具

| 产品 | 核心 / 首推 AI 功能 | 定位（盘前 / 实时 / 盘后 / 筛选） | 来源 |
|---|---|---|---|
| **IBKR** | **AI News Summaries**：用生成式 AI 摘要所选新闻源，「near real-time updates as news breaks」，按持仓、自选股、板块过滤，自动标出重要文章，有 Hot News feed。TWS 里放在「Daily Overview / Daily Line-up」。香港客户可用。2026-06 起还有 Ask IBKR（用自然语言问自己账户），并接入 Claude/ChatGPT/Grok 等 AI 连接器，可以生成下单指令（覆盖股票、ETF、期权、期货）。 | **近实时新闻摘要为主**，同时以「每日概览」入口呈现 | https://www.interactivebrokers.com/en/trading/news-summaries.php ；https://www.interactivebrokers.com/en/trading/ai-hub.php ；https://www.interactivebrokers.com/en/general/about/mediaRelations/6-22-26.php ；https://www.ibkrguides.com/traderworkstation/ai-summaries.htm |
| **Futu / moomoo** | Moomoo AI 助手（对话）。「Daily and weekly summaries」汇总 200+ 来源的新闻和趋势。AI 公告/财报摘要。AI 财报中心按「财报前 / 财报中（5 分钟抓要点）/ 财报后」全周期组织。付费的 Moomoo Engine 里有 AI Fundamental Briefing、期权异动等。 | 日报/周报 + 事件驱动（财报）+ 对话 | https://invest.us.moomoo.com/ai ；https://www.moomoo.com/us/learn/best-ai-stock-trading-tools ；https://www.moomoo.com/au/learn/detail-how-to-use-moomoo-ai-earnings-analysis-118161-260260004 ；https://www.moomoo.com/us/learn/detail-what-is-moomoo-engine-118320-260799026 |
| **Tiger（老虎）** | TigerGPT 在 2023 年正式上线时，官方定位就是「streamline **pre-investment preparation**」：个性化选股、热点话题、新闻情绪（区分正负面）、财报电话会摘要、经济日历。后来的 Tiger Trade 9.5.0 新增 **AI 自选股分析 + 日报订阅**：「you will receive your watchlist daily report every day **before the U.S. market opens**」。 | **明确的盘前自选股日报** | https://www.prnewswire.com/apac/news-releases/tigergpt-maximizes-pre-investment-preparation-efficiencies-with-new-features-in-official-launch-301885284.html ；https://tigerai.tradeupsilon.com/m/post/523344308851064 |
| **Robinhood** | **Cortex Digests**（Gold 会员）。Stock Digest 回答「why is this stock moving」。Portfolio Digest 包括 market backdrop、return drivers、top movers，**以及 upcoming events（财报、宏观、催化剂）**。数据来自 Benzinga、TipRanks、MT Newswires 等（第三方文章所述）。**不覆盖期权**。 | 「为什么在动」的解释 + 即将发生的事件（偏复盘/实时解释） | https://robinhood.com/us/en/support/articles/cortex-digests/ ；https://magpietrade.app/blog/robinhood-cortex |
| **Schwab** | 2026-05-05 发布的**第一个面向零售客户的生成式 AI 功能**：Portfolio Insights。内容是持仓中变动最大的 5 只股票的表现摘要（对比前一交易日收盘）、相关新闻摘要、Schwab 研究部评论，可以在盘中刷新。2026-06 起还有客服类 AI 助手。 | 「持仓为什么动」（偏复盘/盘中解释） | https://www.nasdaq.com/press-release/charles-schwab-launches-ai-powered-capability-helps-investors-understand-portfolio ；https://www.wealthmanagement.com/ria-news/schwab-makes-ai-push-with-client-facing-agents-to-roll-out-in-june |

**小结**：券商 AI 的第一个功能几乎都是「**新闻摘要，并过滤到你的持仓/自选股**」。在「何时交付」上，IBKR 选近实时，Tiger 选盘前日报，Robinhood/Schwab 选「为什么动 + 即将发生什么」。

### 1.2 新闻 / 研究平台

| 平台 | 核心 | 定位 | 来源 |
|---|---|---|---|
| **Benzinga Pro** | 卖点是「The Fastest Newsfeed」（1000+ 来源）、Audio **Squawk**（美东交易日 6AM–6PM 实时播报）、Signals（异动）、Scanner、日历。2026 年在 Essential 档加入 Benzinga AI（摘要、标出 market-mover）。价格：Basic $37/月，Streamlined $147/月，Essential $197/月，High Beta Squawk 附加 $99/月。「比 Bloomberg/CNBC 快最多 15 分钟」是**厂商自述**。 | **实时新闻警报**（面向日内交易） | https://www.benzinga.com/pro/pricing ；https://www.benzinga.com/pro/blog/best-day-trading-tools-a-complete-platform-guide ；https://www.benzinga.com/pro/blog/live-trading-audio-news-benzinga-pros-squawk ；https://purepowerpicks.com/benzinga-pro-review/ |
| **Bloomberg Terminal** | 已推出 AI 新闻摘要、AI 财报电话会摘要，以及对话式、代理化的 ASKB（本次抓取新闻稿被拦，只依据搜索结果中的新闻稿标题和摘要）。 | 研究效率 / 摘要 | https://www.bloomberg.com/company/press/bloomberg-launches-gen-ai-summarization-for-news-content/ ；https://www.bloomberg.com/company/press/bloomberg-launches-ai-powered-earnings-call-summaries/ ；https://www.bloomberg.com/professional/insights/press-announcement/bloomberg-unveils-askb-roadmap-for-clients-to-augment-their-investment-process-with-agentic-ai/ |
| **Reuters** | 有人工编辑的盘前简报 **Morning Bid U.S.**（邮件 + 播客），典型的「开盘前准备」产品。 | **盘前简报** | https://www.reuters.com/markets/europe/global-markets-view-europe-2026-09-24/ ；https://newslink.reuters.com/public/31259915 |
| **Seeking Alpha** | 第一个 AI 工具是 Virtual Analyst Reports（2024-12），整合 Quant 评级和作者观点，生成个股研究摘要。 | 个股研究（非时效型） | https://www.prnewswire.com/news-releases/seeking-alpha-launches-virtual-analyst-reports-its-first-ai-powered-tool-for-smarter-investment-research-302327635.html |
| **TradingView** | AI 自动监控公告/监管文件，生成「Key facts」式公司新闻摘要，可以设新闻提醒。 | 实时公司新闻 + 提醒 | https://www.tradingview.com/blog/en/ai-powered-news-57454/ |
| **Koyfin** | AI 电话会纪要摘要（关键指标、指引、Q&A）。 | 研究 / 财报 | https://www.koyfin.com/help/release-notes/v3-69-transcript-summaries/ |
| **Finviz** | 在筛选器里加入 Daily Digest 列：直接显示「为什么在动」的一行新闻。 | 筛选 + 催化剂 | https://finviz.com/blog/news-column-and-stock-flags-now-in-the-finviz-screener/ |

### 1.3 AI 交易助手 / 初创产品

- **Primed**：「AI Pre-Market Briefing for Active Traders」。每个交易日开盘前，只针对你的持仓和自选股，覆盖隔夜变动、技术面、财报、宏观，5 分钟读完，涨跌 ≥2% 的股票做重点解读，可以追问。有免费档和 14 天 Pro 试用。https://www.primedmarkets.com/
- 同类还有 TearSheet（「Your morning edge, automated」）、Convexity 的 AI 盘前研究摘要（带引用）、FN2 的 Morning Briefing agent（这几个只看了搜索摘要）：https://tearsheet.xyz/ ；https://convexityos.com/morning-brief ；https://fn2.ai/agents/morning-briefing
- **Perplexity Finance**：以财报中心为主，和 Quartr 合作提供实时电话会和纪要。https://quartr.com/newsroom/press-release/quartr-and-perplexity-deepen-partnership-bringing-live-earnings-calls-to-perplexity-users

→ 「AI 盘前简报」已经是初创公司明确切入的细分市场，痛点表述几乎一样：「每天早上开 10 个标签页，信息不针对我的持仓」。

### 1.4 开源项目

| 项目 | 核心 | 与「盘前新闻」的关系 | 来源 |
|---|---|---|---|
| **TradingAgents**（TauricResearch，约 10.9 万 star） | 多智能体「模拟交易公司」：基本面、情绪（新闻标题 + StockTwits + Reddit）、新闻（全球新闻 + 宏观）、技术面分析师 → 多空研究员辩论 → 交易员 → 风控 → 组合经理。输入 `propagate("NVDA","2026-09-01")`，输出一个决策。近期版本重点修复了**前视偏差（point-in-time）**。 | 按单个标的、单个日期出决策，不是按时间表推送的简报；但「新闻分析师」这个模块可以参考 | https://github.com/TauricResearch/TradingAgents |
| **ai-hedge-fund**（virattt，约 6.4 万 star） | 教育用 PoC，多个「投资人人格」agent 基于基本面等做决策，可以回测，**不会真实下单**。README 专门提醒 LLM 记忆会污染回测。 | 偏基本面/人格投票，不是新闻时效型 | https://github.com/virattt/ai-hedge-fund |
| **FinGPT**（AI4Finance，约 2.1 万 star） | 开源金融 LLM：金融情绪分析微调模型（新闻/推文情绪），FinGPT-Forecaster 用过去几周的新闻预测下周涨跌（Dow30）。 | 「新闻情绪 / 影响」模型组件 | https://github.com/AI4Finance-Foundation/FinGPT |
| **OpenBB**（约 7.3 万 star） | 开源数据集成层（ODP）：Python、REST、**MCP 服务器**给 AI agent 用，接各种数据源。 | 可以作为数据接入层 | https://github.com/OpenBB-finance/OpenBB |

→ 开源界的主流是「**给一个标的/日期，多 agent 出买卖决策**」，核心不是盘前简报，也不是实时警报。这正好说明「每日盘前简报 + 持仓关联」在开源里是空白，但也意味着要自己拼装。

---

## 2. 交易员怎么安排一天（盘前准备 vs 盘后复盘）

- **盘前**（很多交易教育来源的共识，下面以一篇结构清晰的指南为例）：开盘前 60–90 分钟分四段：
  1. 身心准备；
  2. 「Read the room」：看指数期货、**经济日历（8:30 ET 的 CPI/非农等在开盘前 60 分钟公布）**、隔夜新闻；
  3. 扫描跳空股 + **逐个确认催化剂**（财报、FDA、评级变动等；「没有新闻的跳空更容易回落」），把 8000 只股票缩到 3–5 只并标出关键价位；
  4. 写交易计划（入场、止损、目标、仓位）。
  
  兼职交易者可以压缩成 15–20 分钟。可以前一晚做的只有日历和日线价位，watchlist 必须用早上的实时盘前数据来建。来源：https://daytradingtoolkit.com/beginners-guide/pre-market-routine-step-by-step （引用 CME 经济日历、SEC、Steenbarger 等）。Investopedia 也有《Pre-Market Routine Sets Stage for the Trading Day》（本次抓取被付费墙拦，只列出处）：https://www.investopedia.com/articles/active-trading/012915/premarket-routine-sets-stage-trading-day.asp
- **盘后**：交易心理学家 Brett Steenbarger 推荐「daily report card」式日志：每天按少数几个**过程目标**打 A–F 分，写下当时的市场情况、想法情绪和结果，每周复盘并设定下周目标。重点是**执行和纪律**，不是新闻。来源：http://traderfeed.blogspot.com/2008/03/using-trading-journals-to-improve.html ；https://www.forbes.com/sites/brettsteenbarger/2018/02/25/getting-better-at-getting-better-the-daily-report-card/
- **结论**：新闻采集和影响分析天然属于盘前环节。盘后复盘的价值在「交易日志/纪律」，这一块 AI 的价值主要来自自己的成交数据（可以从 IBKR 拉），跟新闻采集是两件事。

### 与香港时区相关的事实
- 美股盘前时段 4:00–9:30 ET（Nasdaq/NYSE Arca）。**2026-12-06 起**（尚待部分监管批准）NYSE Arca 和 Nasdaq 推出 Overnight 时段 21:00–04:00 ET，形成 23/5 交易。来源：https://www.jonesday.com/en/insights/2026/09/nyse-and-nasdaq-move-to-23hour-trading-day-overnight-session-is-an-evolution-but-not-yet-a-revolution ；https://www.nyse.com/publicdocs/nyse/NYSE_Extended_Hours_Trading_FAQ.pdf
- 换算成香港时间：美国夏令时（到 2026-11-01）ET+12；冬令时 ET+13。

| 事件（ET） | 香港时间（夏令时，至 11/1） | 香港时间（冬令时） |
|---|---|---|
| 盘后财报中位 16:16 | 04:16 | 05:16 |
| 盘前时段开始 04:00 | 16:00 | 17:00 |
| 盘前财报中位 07:02；63.5% 在 08:00 前 | 19:02；20:00 前 | 20:02；21:00 前 |
| 宏观数据 08:30（BLS 的 CPI/非农） | 20:30 | 21:30 |
| 开盘 09:30 | 21:30 | 22:30 |
| Overnight 时段 21:00–04:00（12/6 起） | — | 10:00–17:00 |

财报时间来源：https://quant500.com/blog/2026-09-07-cuando-se-anuncian-los-resultados （EDGAR 受理时间，是公告时间的上限）。BLS 8:30 ET：https://www.bls.gov/schedule/2026/ ；https://blsmon1.bls.gov/about-bls/dissemination.htm

---

## 3. LLM 新闻情绪 / 影响预测有多准：证据和局限

**支持的证据**
- **Lopez-Lira & Tang, "Can ChatGPT Forecast Stock Price Movements?"**：用 GPT-4 知识截止之后的新闻标题，对「**不可交易的初始反应**」的组合日命中率约 90%。GPT-4 评分也能显著预测后续漂移，**尤其是小盘股和负面新闻**。模型越大能力越强。但「**策略收益随 LLM 普及而下降**」，说明价格效率在提高。https://arxiv.org/abs/2304.07619 ；https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4412788
- **Chen, Tang, Zhou & Zhu (2025)**：ChatGPT 从 WSJ 新闻中提取的信息能预测市场和宏观；其他 LLM（包括 DeepSeek）表现更差。可预测性来自投资者对**正面新闻反应不足**，**负面新闻与同期收益相关，但没有预测力**。https://arxiv.org/abs/2502.10008
- FinGPT 的情绪模型在多个金融情绪数据集上得分较高（例如 FinGPT v3.3 在 FPB 上 F1 约 0.88，项目自报）。https://github.com/AI4Finance-Foundation/FinGPT

**局限**
- **速度**：美联储 IFDP 1233（von Beschwitz, Keim, Massa）发现，新闻分析服务会加快股价和成交量对新闻的反应，高频交易者用它做公司新闻的方向性交易，对新闻稿影响最大。https://www.federalreserve.gov/econres/ifdp/files/ifdp1233.pdf → 个人工具在「抢第一秒」上没有胜算。
- **前视偏差 / 记忆**：
  - Lopez-Lira, Tang & Zhu (2025)：LLM 在训练窗口内记住了经济金融数据，指令和遮蔽都挡不住。https://arxiv.org/abs/2504.14765
  - Glasserman & Lin：训练窗口内去掉公司名反而更好（「distraction effect」）。https://arxiv.org/abs/2309.17322
  - Didisheim 等：提出量化这种偏差的方法。https://ideas.repec.org/a/eee/ecolet/v256y2025ics0165176525004392.html
  
  → 任何「LLM 新闻打分很准」的回测，都必须用模型截止日之后的数据。
- **Alpha 衰减**：常规 LLM 信号容易被复制，寿命在缩短。https://www.interactivebrokers.com/campus/ibkr-quant-news/llms-and-the-shortening-shelf-life-of-copyable-alpha/
- **对期权有用的一条**：Lyle 等（2018）用 2006–2015 年数据发现，约 48% 的非交易时段财报在盘前、52% 在盘后发布。**盘前发布的财报，信息进入价格更慢，之后几天的异常波动和成交量更高**，基于盘前/盘后区分的期权策略有显著收益。https://www.wallstreethorizon.com/upload/SSRN-id3064160.pdf

**对产品定位的含义**：把 LLM 用在「**整理、归因、联系到自己持仓/期权、列出情景和关键价位与事件**」，而不是给出「涨/跌概率」然后抢跑。可以记录每次判断，事后核对，形成自己的准确率统计。

---

## 4. 个人构建可用的盘前数据源

| 数据源 | 内容 | 价格/限制（有来源才写） | 来源 |
|---|---|---|---|
| **Finnhub** | company-news、earnings calendar 等 | 免费档 60 次/分钟。免费用户的财报日历限 1 个月、公司新闻限 1 年历史（来自搜索结果引用的官方定价页，页面是 JS 渲染，没能直接核对） | https://finnhub.io/pricing ；https://finnhub.io/docs/api |
| **Alpha Vantage** `NEWS_SENTIMENT` | 带情绪分数的新闻，可以按 ticker/topic（earnings、M&A 等）过滤 | 免费 25 次/天；Premium $49.99/月（75 次/分钟）起 | https://www.alphavantage.co/documentation/ ；https://www.alphavantage.co/premium/ |
| **Massive（原 Polygon.io）** | `/v2/reference/news`，带 `insights.sentiment` 和 reasoning | 免费 Basic：5 次/分钟、2 年历史；Starter $29、Developer $79、Advanced $199/月；**Benzinga 实时新闻数据集 $99/月**；NYSE 开盘前订单失衡数据 $49/月 | https://massive.com/pricing ；https://massive.com/docs/rest/stocks/news.md ；https://aifinhub.io/articles/polygon-io-news-api-2026/ |
| **Benzinga API（原生）** | 机构级新闻 REST/流 | 定价要联系销售（Benzinga 官网公开的授权联系邮箱（入库时略去））；AWS Marketplace 有免费基础档 | https://www.benzinga.com/apis/cloud-product/stock-market-news-api/ ；https://aws.amazon.com/marketplace/pp/prodview-xwgvhwowjmw3g |
| **NewsAPI.org** | 通用新闻 | 免费开发档：**文章延迟 24 小时**、100 次/天、**不能用于生产**；Business $449/月 → 盘前场景不适用 | https://newsapi.org/pricing |
| **CNBC RSS** | 例如 US Top News | 免费；2026-09-27 实测可访问（HTTP 200） | https://www.cnbc.com/id/100003114/device/rss/rss.html ；https://www.cnbc.com/rss-feeds/ |
| **Reuters RSS** | — | 公开免费 RSS 已于 2020 年 6 月停止，现在只有付费的专业分发 | https://www.fivefilters.org/2021/reuters-rss-feeds/ |
| **SEC EDGAR** | 8-K（item 2.02 = 财报）实时 Atom feed | 免费（要带 User-Agent） | https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=8-K&output=atom |
| **经济日历** | BLS 发布表（CPI/非农 8:30 ET）；FRED API `releases/dates`（可以取未来发布日） | 免费（FRED 要 API key） | https://www.bls.gov/schedule/2026/ ；https://fred.stlouisfed.org/docs/api/fred/releases_dates.html |
| **IBKR 自身** | 账户内新闻、AI News Summaries；本机已有 IBKR MCP，可以取持仓、行情、期权数据 | 随账户，部分新闻源要订阅 | https://www.interactivebrokers.com/en/trading/news-summaries.php |
| **OpenBB ODP** | 统一接入多个数据源，带 MCP | 开源 | https://github.com/OpenBB-finance/OpenBB |
| **Seeking Alpha** | **没有找到官方公开开发者 API**。官方提供 RSS feeds 页面。RapidAPI 上的「Seeking Alpha API」（发布者 apidojo）不是官方的；第三方文章称企业数据授权要单独签合同，价格不公开。 | 无官方价格 | https://about.seekingalpha.com/feeds ；https://rapidapi.com/apidojo/api/seeking-alpha ；https://isetupedia.com/seeking-alpha-api/ |

---

## 5. 各交易时段的香港时间（夏令 / 冬令）

美国夏令时（EDT，ET+12）：2026-03-08 至 **2026-11-01**，以及 2027-03-14 起。美国标准时间（EST，ET+13）：2026-11-01 至 2027-03-14。香港没有夏令时。换算用 IANA 时区库（Python zoneinfo）验证过。

| 时段 | 美东时间（ET） | 香港时间：美国夏令时 | 香港时间：美国冬令时 | 来源 |
|---|---|---|---|---|
| **隔夜** — IBKR Overnight（IBEOS + Blue Ocean） | 周日 20:00 起，每晚 20:00–03:50，最后一段到周五 03:50 | **08:00–15:50**（周一 08:00 开始，周五 15:50 结束） | **09:00–16:50** | https://www.interactivebrokers.com/en/trading/us-overnight-trading.php |
| 隔夜 — Blue Ocean ATS | 周日至周四 20:00–04:00 | 08:00–16:00 | 09:00–17:00 | https://www.blueocean-tech.io/faq/ |
| 隔夜 — Robinhood 24 Hour Market | 周日 20:00 至周五 20:00（Robinhood 定义的隔夜段为 20:00–07:00） | 周一 08:00 至周六 08:00 | 周一 09:00 至周六 09:00 | https://robinhood.com/us/en/support/articles/24hour-market/ ；https://robinhood.com/us/en/support/articles/extendedhours-trading/ |
| 隔夜 — 交易所 23/5（NYSE Arca / Nasdaq，计划 **2026-12-06** 上线，尚有待批细则） | 21:00–04:00；20:00–21:00 暂停 | （上线时已是冬令时） | **10:00–17:00**；暂停 09:00–10:00 | https://www.jonesday.com/en/insights/2026/09/nyse-and-nasdaq-move-to-23hour-trading-day-overnight-session-is-an-evolution-but-not-yet-a-revolution |
| **盘前**（交易所） | 04:00–09:30（Robinhood 从 07:00 开始） | **16:00–21:30** | **17:00–22:30** | https://www.nyse.com/publicdocs/nyse/NYSE_Extended_Hours_Trading_FAQ.pdf |
| 关键宏观数据（CPI / 非农） | 08:30 | 20:30 | 21:30 | https://www.bls.gov/schedule/2026/ |
| **常规交易** | 09:30–16:00 | **21:30–次日 04:00** | **22:30–次日 05:00** | 同上 |
| **盘后** | 16:00–20:00 | **04:00–08:00** | **05:00–09:00** | 同上 |

- 注 1：IBKR 隔夜时段 20:00–24:00 ET 成交的交易，记为下一交易日（来源同上）。美国假期和半日市会改变这些时段，要单独读取交易所日历。
- 注 2：**唯一真正的「全市场休市」是周末**：周五 20:00 ET 到周日 20:00 ET，即香港时间周六 08:00 到周一 08:00（冬令时顺延 1 小时）。美股交易日内几乎没有空档。IBKR 的 03:50–04:00 ET（香港 15:50–16:00）只有 10 分钟空档。

## 6. 别人怎么做持续监控：轮询 vs 推送/流式

| 方式 | 谁在用 / 怎么用 | 要点 | 来源 |
|---|---|---|---|
| **WebSocket 推送（新闻）** | **Benzinga**：`wss://api.benzinga.com/api/v1/news/stream`，可以按 tickers 或 channels 过滤，消息分 created/updated/deleted，客户端每 30–60 秒发 ping，支持 `replay` 最近 100 条（断线补漏）。另有财报、分析师评级、实时电话会逐句等流。官方原话：「Instead of repeatedly polling a REST endpoint, you open a single persistent connection」。 | 行业标准做法；原生 API 要销售报价 | https://docs.benzinga.com/ws-reference/overview ；https://docs.benzinga.com/ws-reference/data-websocket/get-news-stream |
| WebSocket 推送 | **Finnhub**：`wss://ws.finnhub.io`，`subscribe-news` 需要 **Premium**；一个 key 只能开一个连接。GitHub issue 里有用户反映新闻 WS 只收到旧新闻、连接会无故断开（1006），需要自己写重连。 | 要付费，稳定性有争议 | https://apis.io/asyncapis/finnhub/finnhub-asyncapi/ ；https://github.com/finnhubio/Finnhub-API/issues/574 ；https://github.com/finnhubio/Finnhub-API/issues/520 |
| WebSocket 推送 | **Alpaca**：`wss://stream.data.alpaca.markets/v1beta1/news`，可以订阅指定股票或 `*`，来源是 Benzinga。Basic（免费）和 Algo Trader Plus（$99/月）都有新闻流（第三方搜索摘要，未在官方定价页核实）。Reddit 上有用户讨论免费档的延迟和可靠性。 | 低成本拿到 Benzinga 流的途径之一；要注册 Alpaca | https://docs.alpaca.markets/us/docs/streaming-real-time-news ；https://docs.alpaca.markets/us/docs/about-market-data-api ；https://www.reddit.com/r/algotrading/comments/1laaa6w/whats_the_latency_and_reliability_of_the_alpaca/ |
| **券商 API 推送** | **IBKR TWS API**：通过 `reqMktData` 订阅合约新闻或 BroadTape 实时标题，`reqHistoricalNews` 和 `reqNewsArticle` 取历史和正文。API 只支持 4 家新闻源：Briefing.com Analyst Actions、Briefing.com General Market Columns、Dow Jones Newsletters（免费），以及 **Benzinga（「Benzinga Breaking News via API」研究订阅 USD 35/月）**。 | **对峰哥最省事**：账户已有，$35/月就能通过 API 拿到 Benzinga 实时标题 | https://www.interactivebrokers.com/docs/general/market-data-subscriptions/popular-market-data-subscriptions/news-data ；https://interactivebrokers.github.io/tws-api/classIBApi_1_1EClient.html |
| **REST 增量轮询** | Benzinga REST `/api/v2/news` 支持 `updatedSince` / `publishedSince` 拉增量，最多 50 个 tickers，**带 `importance_rank` 1–5**。Massive（Polygon）新闻在个人档是**每小时更新**。Finnhub 免费 60 次/分钟。Alpha Vantage 免费只有 25 次/天。 | 轮询适合免费源；Massive 的每小时更新不适合做即时警报 | https://benzinga-2.mintlify.app/api-reference/news-api/wiims/get-wiims ；https://aifinhub.io/articles/polygon-io-news-api-2026/ ；https://www.alphavantage.co/premium/ |
| **一手源轮询** | SEC EDGAR 8-K Atom feed：公平访问上限 **10 次/秒**，必须带含联系邮箱的 User-Agent。CNBC RSS 的 `ttl` 是 60 分钟。 | 8-K（item 2.02 财报 / 重大事件）是可靠的一手触发源 | https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data ；https://www.cnbc.com/id/100003114/device/rss/rss.html |
| **产品侧呈现** | IBKR：「near real-time」摘要 + Hot News + 自动标出重要文章。Benzinga Pro：Squawk（6AM–6PM ET 全量播报，不过滤）+ 按自选股、技术条件过滤的 newsfeed + WIIM（Why Is It Moving）。Tiger：盘前日报。 | 实时流和每日简报两种形态**并存** | 见 §1 |

## 7. 建议：分时段节奏 + 即时警报 + 防刷屏（研究结论，不是项目计划）

### 7.1 架构原则（来自上面的证据）
- **两条流水线**：
  - **事件流（推送）**：只处理「持仓 + 自选股」和少数宏观关键词，命中高影响条件就立即通知；
  - **定时简报（批处理）**：按时段汇总、去重、做影响分析。

  这对应 IBKR/Benzinga 的实时形态和 Tiger/Primed 的日报形态（§1、§6）。
- **不拼速度**：新闻在秒级被算法吸收（§3，Fed IFDP 1233）。即时警报的目标是「几分钟内知道持仓出事了、期权要不要处理」，而不是抢第一秒。
- **推送优先、轮询兜底**：有 WebSocket 就用 WebSocket（IBKR API 的 Benzinga 源 $35/月，或 Alpaca 新闻流）。免费 REST/RSS/EDGAR 定时轮询，作为补充和交叉验证。

### 7.2 各时段建议节奏（夏令时香港时间；冬令时全部 +1 小时）

| 时段（香港时间） | 定时简报 / 轮询频率 | 即时警报 | 说明 |
|---|---|---|---|
| **盘后 04:00–08:00**（峰哥在睡觉） | 不推送。后台每 5–10 分钟轮询 EDGAR、RSS，事件流照常收集 | **只有「持仓 + 极高影响」才突破静默**（例如持仓财报大幅偏离预期、盘后 ±8% 以上、停牌、8-K 重大事件、期权临近到期且价内/价外翻转）。阈值由峰哥自己定 | 盘后财报中位约 04:16 HKT（§2） |
| **早上 07:30–08:00 「隔夜摘要」** | 1 份简报 | — | 汇总盘后财报和新闻，为 08:00 开始的隔夜时段做准备 |
| **隔夜 08:00–15:50**（IBKR；与港股交易时段重叠） | 每 30–60 分钟一次增量摘要（没有新东西就不发），另加 12:00 午间小结 | 持仓高影响事件即时推送 | 隔夜流动性差、价差大（Robinhood、Blue Ocean 均有风险提示） |
| **盘前 16:00–21:30** | 16:00 一份「盘前开场」；**20:00 主盘前简报**；数据日 20:40 补充宏观结果 | 持仓 / 自选股的财报、评级、跳空即时推送 | 约 63.5% 的盘前财报在 20:00 HKT 前提交（§2） |
| **常规盘 21:30–04:00** | 开盘后 22:00 一份；此后每 60 分钟一份增量（可选），交易日跟踪 FOMC 等 | 高影响即时推送；**峰哥就寝后自动转为静默模式** | 他很可能只会看前半段 |

### 7.3 成本与限流要点（有来源的数字）
- **免费组合**：Finnhub 免费 60 次/分钟（REST 公司新闻），Massive 免费 5 次/分钟（每小时更新），Alpha Vantage 免费 25 次/天（**只适合每天 1–2 次**），EDGAR ≤10 次/秒，CNBC RSS。粗算：监控约 30 个 ticker，每 5 分钟轮询 Finnhub 一次，平均约 6 次/分钟，在免费限额内（只是按上面限额推算，不是实测）。
- **低价推送**：IBKR「Benzinga Breaking News via API」**$35/月**；Massive 的 Benzinga 数据集 $99/月；Alpha Vantage Premium $49.99/月起；Benzinga Pro 终端 $37–$197/月（人看的界面，不是 API）；Finnhub 新闻 WS 要 Premium（官方价格页是 JS 渲染，没能读到具体价格）。
- **LLM 成本**：控制方法是**先用规则和元数据过滤，再调用 LLM**。例如只对「命中持仓 + Benzinga importance_rank 高 / 有 8-K / 价格异动」的新闻做深度分析，其余只做批量摘要。Massive 新闻自带 sentiment 字段，可以用来预筛（§4）。具体 token 单价取决于所选模型，这里没有给出估算。

### 7.4 防刷屏：重要性评分、去重、静默时段
- **行业先例**：
  - RavenPack 用 **Relevance（0–100，实体在报道中的中心程度）+ Event Novelty Score（首次报道 = 100，用来过滤重复报道）+ Event Sentiment Score**：https://instituteforautomatedresearch.org/wiki/licensed/ravenpack/ ；https://www.ravenpack.com/research/composite-sentiment-score/
  - Benzinga 给每条新闻 `importance_rank` 1–5，有 WIIM 频道：https://benzinga-2.mintlify.app/api-reference/news-api/wiims/get-wiims
  - IBKR 会「important articles flagged automatically」（§1）。
- **去重**：新闻聚合的常见做法是两级：
  1. 精确去重（hash）；
  2. 近重复聚类（MinHash / SimHash + LSH，或 embedding 增量聚类），把同一事件的多篇报道合成一个「故事」，只在有**新信息**时更新。

  来源：https://feedly.com/engineering/posts/reducing-clustering-latency ；https://aws.amazon.com/blogs/industries/near-real-time-news-clustering-and-summarization-for-fsi/ ；https://www.newshound.co/blog/2020/04/09/clustering-news-stories-scale 。Benzinga 流本身也会对同一 id 发 updated 事件，要按 id 合并（§6）。
- **建议的打分维度**（是设计建议，没有外部验证）：
  - 相关性：持仓 > 自选股 > 板块 / 宏观；
  - 新颖度：该故事是否首次出现；
  - 事件类型权重：财报 / 指引、8-K、并购、FDA、评级变动、停牌 > 一般评论；
  - 价格确认：是否伴随异常涨跌或放量；
  - 持仓暴露：仓位大小，期权的 delta、到期日。

  只有总分过阈值才即时推送，其余进下一份定时简报。
- **静默时段**：峰哥在香港睡觉的时间段（例如 00:30–07:30 HKT，由他自己设定）只放行「持仓 + 极高分」事件，其余合并进 07:30 的隔夜摘要。另外设每小时推送上限、同一故事冷却时间（例如 60 分钟内不重复推送），并提供「一键静音某 ticker 到明天」。这些阈值都应该让他自己配置，并在前几周回看误报和漏报后再调整。

---

## 8. 对「MVP 先做什么」的判断（更新版，研究结论，不是项目计划）

1. **峰哥「先做事前」的判断有依据**：
   - 交易员的新闻工作集中在盘前（§2）；
   - Tiger 和一批初创产品的核心就是盘前/自选股日报（§1）；
   - 财报几乎都在非交易时段发布，盘前财报消化更慢，对期权有意义（§2、§3）；
   - LLM 的强项是整理和归因，不是抢速度（§3）。
2. **按他的补充要求，「一天一次」不够**：美股已接近 24/5（§5），大厂的核心形态之一就是近实时（IBKR、Benzinga、TradingView）。合理的形态是 **「按时段的定时简报」+「持仓高影响事件即时推送」+「重要性评分、去重、静默」**（§7）。「盘前主简报」仍然是其中价值最高的一份。
3. **关键香港时间点（夏令时；11/1 后 +1 小时）**：
   - 07:30 隔夜摘要（覆盖盘后财报，为 08:00 开始的隔夜时段做准备）；
   - 16:00 盘前开场；
   - **20:00 主盘前简报**；
   - 20:40 数据日补充；
   - 22:00 开盘后更新；
   - 其余时间事件驱动推送，睡眠时段只放行极高分的持仓事件。
