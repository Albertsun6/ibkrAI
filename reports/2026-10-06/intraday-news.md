# 盘中新闻 · 2026-10-06（#134 · 模式：盘中定时）

本文件按段追加，每段一个盘中档次；只列事实与来源，不写买卖建议。

---

## 盘中 · 2026-10-06 10:43 ET（22:43 HKT）· 定时 · 盘中新闻

窗口：接盘前报告（截至 09:53 ET），本段取 09:45–10:46 ET，已与盘前段去重。
数据源：
- MacBook 在线，引擎 `GET /assistant/v1/positions`（HMAC）读取成功。
- Finnhub ✅：`news?category=general` / `merger` + `company-news` × 32，**34 次调用全部成功**；`company-news` 本窗**无新稿**（入库最新一条为 09:03 ET，Finnhub 公司新闻有延迟）。
- SEC EDGAR ✅：32 只全部读取成功（submissions JSON，当天 00:00 ET 起）。
- CNBC 公开 RSS（Top News / Economy / Markets）✅、Fed press ✅。
- 失败 / 降级：无。

分析范围（去重 32 只）：股票持仓 IBKR、NOK、SPCX；选股 30 只（NVDA AMD TSM AMAT MU SNDK LITE DELL BE NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST）；关注·峰哥 NOK；关注·面板当前为空。期权：本次引擎无期权行。

### 持仓快照

引擎本次返回 3 条股票、无期权：IBKR 3.5761 股（市值约 326）、NOK 2,023.909 股（约 21,423）、**SPCX 641 股（约 112,278）**。与前几段记录的数量不同（10-05 盘中段为 NOK 3,523.909 股、SPCX −1,199 股），按峰哥 22:26 HKT 所说为本人操作，这里只记事实。

### 宏观

1. 特朗普称伊朗可能「打掉」洛杉矶、圣地亚哥，引发加州人士抨击（政治言论，无市场数据配套）。10:06 ET · Reuters（经 Finnhub general）
2. 立陶宛支持推动解除核武禁令，莫斯科强烈反对。10:33 ET · [CNBC](https://www.cnbc.com/2026/10/06/russia-ukraine-lithuania-trump-nato.html)
3. Anduril 拿下 29 亿美元美国海军潜艇船厂合同（非上市公司，与范围无交集）。09:52 ET · [CNBC](https://www.cnbc.com/2026/10/06/anduril-navy-submarine-shipyard-contract.html)
4. 与范围无交集：俄罗斯实验室人员疑似鼠疫死亡（09:52 ET）；Google DeepMind 的 Lila Ibrahim 谈 AI 准备度访谈（10:00 ET，涉及 GOOGL 但非公司事件）。 · CNBC
5. 港美元流动性（众议院中国委员会主席敦促 Fed 审查）09:47 ET，盘前段已列。Fed press 本窗无新稿，无利率声明。

### 公司

- 持仓 IBKR、NOK、SPCX 本窗在 Finnhub、CNBC 均**无新稿**，EDGAR 当天**无新申报**。
- 选股 BRK.B · Form 4（内部人交易申报）· 10-06 01:02 ET · AccNo `0001193125-26-414744` · [EDGAR](https://www.sec.gov/Archives/edgar/data/1067983/000119312526414744/0001193125-26-414744-index.htm)
- 选股 JPM · 当天 18 份 424B2/424B3 定价补充（结构性票据例行发行，非公司事件），不逐条列。
- 其余选股本窗无新稿、无 8-K / 6-K。

### 盘中突发提示

- 本段无持仓命中、无重大宏观，不单独短推。
- SpaceX（SPCX）新闻另有五分钟巡检，写在同目录 `spacex-news.md`。
- 05:00 区间日报持仓段已过时（当时按旧快照），可随时手动重跑区间（同一例程 webhook 或聊天触发）。
- 下一档约 23:34 HKT。

---

## 盘中 · 2026-10-06 11:47 ET（23:47 HKT）· 定时 · 盘中新闻

窗口：接上一段（截至 10:46 ET），本段取 10:46–11:47 ET，已与前几段去重。
数据源：
- MacBook 在线，引擎 `GET /assistant/v1/positions`（HMAC）读取成功。
- Finnhub ✅（部分）：`news?category=general` / `merger` + `company-news` × 32，34 次调用 33 次成功；XOM 一次 SSL 连接中断（`EOF occurred in violation of protocol`），本段 XOM 只靠 EDGAR。`general` / `merger` / `company-news` 本窗**均无新稿**（Finnhub 入库有延迟），宏观由 CNBC RSS 补齐。
- SEC EDGAR ✅：32 只全部读取成功（submissions JSON，10:46 ET 起）。
- CNBC 公开 RSS（Top News / Economy / Markets）✅、Fed press ✅（本窗无新稿）。
- 选股 30 只与关注列表（峰哥 NOK；面板为空）沿用当晚 22:43 段读数，本段未重读。

分析范围（去重 32 只）：股票持仓 IBKR、NOK、SPCX；选股 30 只（NVDA AMD TSM AMAT MU SNDK LITE DELL BE NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST）；关注·峰哥 NOK。期权：本次引擎无期权行。

### 持仓快照

引擎本次返回 3 条股票、无期权：IBKR 3.5761 股（市值约 327）、NOK **1 股**（约 10.8，延时价）、**SPCX 1,041 股**（约 181,150）。与 22:43 段（NOK 2,023.909 股、SPCX 641 股）相比有变化，按峰哥当晚所说为本人操作，这里只记事实。

### 宏观

1. 美国 8 月贸易逆差 1,056 亿美元，为去年关税生效前以来最宽，较 7 月扩大 13.7%，高于道琼斯一致预期的 1,020 亿。10:53 ET · [CNBC 贸易逆差](https://www.cnbc.com/2026/10/06/trade-deficit-hits-105point6-billion-widest-since-just-before-trump-tariffs-enacted-last-year.html)
2. 标普 500 盘中创历史新高，科技权重股走高，油价和美债收益率回落。10:57 ET · [CNBC 盘中直播](https://www.cnbc.com/2026/10/05/stock-market-today-live-updates.html)
3. 法国债务危机：UBS CEO Ermotti 称需要「硬措施」，动荡加剧。11:13 ET · [CNBC 法国债务](https://www.cnbc.com/2026/10/06/france-debt-crisis-ubs-ermotti.html)
4. 并购：Paramount 收购 Warner Bros. Discovery 于周二完成交割（与范围无交集）。11:06 ET · [CNBC 交易时间线](https://www.cnbc.com/2026/10/06/paramount-wbd-deal-timeline.html)
5. Fed press 本窗无新稿，无利率声明。Anduril 海军合同、俄罗斯鼠疫稿上一段已列，不重复。

### 公司

- 持仓 IBKR、NOK、SPCX 本窗在 Finnhub、CNBC 均**无新稿**，EDGAR 本窗**无新申报**。SpaceX 另有五分钟巡检，写在同目录 `spacex-news.md`。
- 选股 GOOGL · 与 Constellation Energy 签约，从现有核电站挖潜扩容供电（数据中心用电）。11:37 ET · [CNBC Google 核电](https://www.cnbc.com/2026/10/06/google-constellation-energy-ceg-nuclear-power-data-center.html)
- 选股 META · Wells Fargo 因 AI 代理 Muse 热度把目标价上调至 1,000 美元（媒体稿事实摘录，不构成建议）。11:31 ET · [CNBC Meta](https://www.cnbc.com/2026/10/06/viral-ai-agent-muse-boon-for-meta-stock-soar-higher-wells-fargo.html)
- 选股 AMZN · October Big Deal Days 促销开始（消费类稿件）。11:25 ET · CNBC Select
- 选股 JPM · 本窗 16 份 424B2 定价补充（结构性票据例行发行，非公司事件），不逐条列。
- 其余选股本窗无新稿、无 8-K / 6-K。

### 盘中突发提示

- 本段无持仓命中、无需要即时处理的重大宏观，不单独短推。
- 05:00 区间日报持仓段已过时（当时按旧快照），可随时手动重跑区间（同一例程 webhook 或聊天触发）。
- 下一档约 00:34 HKT（10-07）。

---

## 盘中 · 2026-10-06 12:39 ET（10-07 00:39 HKT）· 定时 · 盘中新闻

窗口：接上一段（截至 11:47 ET），本段取 11:47–12:45 ET，已与前几段去重。
数据源：
- MacBook 在线，引擎 `GET /assistant/v1/positions`（HMAC）读取成功。
- Finnhub ✅：`news?category=general` / `merger` + `company-news` × 32，**34 次调用全部成功**。
- SEC EDGAR ✅：32 只全部读取成功（submissions JSON，11:47 ET 起）。
- CNBC 公开 RSS（Top News / Economy / Markets / Tech）✅、Fed press ✅（本窗无新稿）。
- 选股 30 只与关注列表（峰哥 NOK；面板为空）沿用当晚 22:43 段读数，本段未重读。

分析范围（去重 32 只）：股票持仓 IBKR、NOK、SPCX；选股 30 只（NVDA AMD TSM AMAT MU SNDK LITE DELL BE NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST）；关注·峰哥 NOK。期权：本次引擎无期权行。

### 持仓快照

引擎本次返回 3 条股票、无期权，与 11:47 段一致：IBKR 3.5761 股（市值约 327）、NOK 1 股（约 10.8，延时价）、SPCX 1,041 股（约 181,217）。

### 宏观

1. 霍尔木兹海峡原油出口回升，但过去一个月近 20 艘商船（多为油轮）在该海峡遭袭，伊朗加大袭船的风险仍在。12:19 ET · [CNBC 霍尔木兹油轮](https://www.cnbc.com/2026/10/06/crude-oil-tanker-strait-hormuz-iran-attack.html)
2. 美债收益率周二上午普遍回落（前一日刚创新高），油价同步下滑。11:59 ET · [CNBC 美债收益率](https://www.cnbc.com/2026/10/06/treasury-yields-fed-fomc-minutes.html)
3. 柴油价格高企，经济学家称可能对消费者形成「又一次挤压」。12:25 ET · [CNBC 柴油价格](https://www.cnbc.com/2026/10/06/diesel-prices-inflation.html)
4. 标普 500 仍在盘中历史新高附近（直播稿 12:36 ET 更新）。· [CNBC 盘中直播](https://www.cnbc.com/2026/10/05/stock-market-today-live-updates.html)
5. Reuters：特朗普称伊朗可能「打掉」洛杉矶、圣地亚哥，引加州方面批评（地缘稿，与范围无直接交集）。12:09 ET · Finnhub general / Reuters
6. Fed press 本窗无新稿。8 月贸易逆差稿（CNBC 11:52 ET 重发）、Anduril 海军合同前段已列，不重复。

### 公司

- <span style="color:red">**持仓 SPCX**</span> · Yahoo 稿《马斯克曾称 Anthropic「邪恶」；SpaceX 与它的合约规模几乎翻倍》。摘要：Anthropic 可以退出与 SpaceX 的这份合约，而它其余大部分算力账单不能取消。12:03 ET · Finnhub company-news（Yahoo）。仅事实摘录，不构成建议。
- 持仓 IBKR、NOK 本窗在 Finnhub、CNBC 均无新稿，EDGAR 三只持仓本窗无新申报。
- 选股 AMD · Meta 的 AI 代理 Muse 走红带动 CPU 需求，AMD 股价创新高（文中称 AMD、Intel 近一个月跑赢大型科技股）。12:15 ET · [CNBC AMD](https://www.cnbc.com/2026/10/06/meta-muse-gives-amd-a-boost-as-ai-momentum-shifts-to-personal-agents-.html)
- 选股 NVDA · 截至 11:33 ET 市值约 5.841 万亿美元，超过 META、AMZN、AMD 三家之和。11:51 ET · Finnhub（Yahoo）
- 选股 MU · 东芝扩产硬盘拖累同业，西部数据跌 6%、希捷跌 8%，美光基本持平。11:52 ET · Finnhub（Yahoo）
- 选股 NVDA（关联稿）· Marvell 投资者日把 2028 财年营收展望上调到 200 亿美元，股价大涨。11:50 ET · Finnhub（Yahoo）
- 选股 JPM · 本窗 21 份 424B2 定价补充（结构性票据例行发行，非公司事件），不逐条列。
- 其余选股本窗无与公司直接相关的新稿、无 8-K / 6-K。

### 盘中突发提示

- 本段命中持仓 SPCX 一条（Anthropic 合约稿），已短推；无需要即时处理的重大宏观。
- 05:00 区间日报持仓段已过时（当时按旧快照），可随时手动重跑区间（同一例程 webhook 或聊天触发）。
- 下一档约 01:34 HKT（10-07）。

---

## 盘中 · 2026-10-06 13:43 ET（10-07 01:43 HKT）· 定时 · 盘中新闻（降级）

窗口：接上一段（截至 12:45 ET），本段取 12:45–13:45 ET，已与前几段去重。
数据源：
- ⚠️ 引擎持仓：MacBook 在线，`GET /assistant/v1/positions`（HMAC）返回成功但为空列表。`/healthz` 显示 `connected=false`、`connectivity_state=disconnected`；引擎日志 01:26:05 HKT（13:26 ET）起报 1100 连接丢失，01:27:45 起连 127.0.0.1:4001 报 502 / 超时；本地 4001 已无监听进程，即 IB Gateway 已不在运行。持仓沿用 00:39 段读数。
- 断线前一刻（01:25:39 HKT）引擎收到两张 SPCX 挂单状态为 Submitted（非引擎下单，clientId=0）；断线后这两张单的最新状态引擎看不到。
- Finnhub ✅：`news?category=general` / `merger` + `company-news` × 32，**34 次调用全部成功**；本窗只新入库 1 条 general（前段已列），`company-news` 本窗无新稿。
- ⚠️ SEC EDGAR：MacBook 与盒子访问 `sec.gov` / `data.sec.gov` 均返回 HTTP 403，本段未取到申报。
- CNBC 公开 RSS（Top News / Economy / Markets / Tech）✅、Fed press ✅（本窗无新稿）。
- 选股 30 只与关注列表（峰哥 NOK；面板为空）沿用当晚 22:43 段读数，本段未重读。

分析范围（去重 32 只）：股票持仓 IBKR、NOK、SPCX（沿用）；选股 30 只（NVDA AMD TSM AMAT MU SNDK LITE DELL BE NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST）；关注·峰哥 NOK。期权：引擎断线，本段无法读取。

### 持仓快照

引擎断线，本段读不到持仓。沿用 00:39 段：IBKR 3.5761 股、NOK 1 股、SPCX 1,041 股，无期权行。

### 宏观

1. 油价基本持平：中东原油出口在 9 月最后一周有四天高于战前水平，交易员同时权衡海湾紧张局势。13:06 ET · [CNBC 油价](https://www.cnbc.com/2026/10/06/oil-fell-as-traders-weigh-strong-mideast-exports-against-gulf-tensions.html)
2. 债券收益率上升，高股息股承压（面向退休收入的分析稿）。12:59 ET · [CNBC 股息股](https://www.cnbc.com/2026/10/06/dividend-stocks-bond-yields-retirement-income.html)
3. 财报季前瞻：「七巨头」利润增速可能落后，市场其余部分或跑赢科技巨头。13:06 ET · [CNBC 财报季](https://www.cnbc.com/2026/10/06/how-the-rest-of-the-stock-market-may-outpace-tech-giants-this-earnings-season.html)
4. 与范围无直接交集：阿利托据报不打算退休（13:31 ET）；堪萨斯州参议院选情（13:43 ET）。 · CNBC
5. Fed press 本窗无新稿。柴油价格、Anthropic 创业扶持计划、特朗普伊朗言论前段已列，不重复。

### 公司

- <span style="color:red">**持仓 SPCX**</span> · 华尔街分析：马斯克的 Terafab 芯片厂与台积电洽谈，对 SpaceX 现有合作方英特尔可能不利。文中称 INTC 周一跌 3%、周二再跌约 3%，TSM 周二小幅走低、本周累计涨 2.4%；美银认为更可能是 SpaceX、Tesla 产品线的芯片采购，台积电授权技术或合营工厂的可能性低。洽谈本身是周六已知事件（SPCX 新闻巡检已列为基线），本段为新增的分析稿。13:16 ET · [CNBC Terafab 与台积电](https://www.cnbc.com/2026/10/06/wall-street-says-elon-musks-terafab-talks-with-tsmc-could-be-bad-news-for-intel.html)。仅事实摘录，不构成建议。
- 选股 TSM、TSLA · 同上一稿（Terafab 洽谈涉及台积电、Tesla）。
- 选股 META · CNBC Investing Club 稿称 Meta 可能放弃为 Muse 做云业务。13:19 ET · [CNBC Meta Muse](https://www.cnbc.com/investingclub/2026/10/06/meta-may-ditch-the-idea-of-a-cloud-business-for-muse-we-think-thats-a-good-trade.html)
- 盘中异动榜（Marvell、Moderna、Lamb Weston、Constellation Energy 等）标题里没有范围内股票。13:00 ET · [CNBC 盘中异动](https://www.cnbc.com/2026/10/06/stocks-making-the-biggest-moves-midday-mrvl-mrna-lw-ceg.html)
- 持仓 IBKR、NOK 本窗在 Finnhub、CNBC 均无新稿；EDGAR 本段读取失败，申报情况未知。

### 盘中突发提示

- IB Gateway 自 01:26 HKT 起断线且进程已退出，引擎和面板目前看不到持仓、挂单和行情；断线前一刻有两张 SPCX 挂单处于 Submitted 状态。
- 本段 SPCX 命中的是已知事件的分析稿，未单独短推新闻。
- 可随时手动重跑区间（同一例程 webhook 或聊天触发）。
- 下一档约 02:34 HKT（10-07）。

---

## 盘中 · 2026-10-06 14:41 ET（10-07 02:41 HKT）· 定时 · 盘中新闻（降级）

窗口：接上一段（截至 13:45 ET），本段取 13:45–14:41 ET，已与前几段去重。
数据源：
- ⚠️ 引擎持仓：MacBook 离线（Grok Bot 桌面端未连接），读不到 MacBook 引擎；Mac mini 引擎 `/healthz` 显示 `connected=false`、`connectivity_state=disconnected`，同样读不到持仓。持仓沿用 00:39 段读数。
- ⚠️ Finnhub：key 只在 MacBook 钥匙串，MacBook 离线，本段未调用。
- ⚠️ SEC EDGAR：盒子与 Mac mini 访问 `data.sec.gov` 均返回 HTTP 403，本段未取到申报。
- 公开源 ✅：CNBC RSS（Top News / Economy / Markets / Tech）、Fed press（本窗无新稿）、Yahoo Finance 个股 RSS（SPCX IBKR NOK GOOGL META TSM TSLA NVDA）。
- 选股 30 只与关注列表（峰哥 NOK；面板为空）沿用当晚 22:43 段读数，本段未重读。

分析范围（去重 32 只）：股票持仓 IBKR、NOK、SPCX（沿用）；选股 30 只（NVDA AMD TSM AMAT MU SNDK LITE DELL BE NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST）；关注·峰哥 NOK。期权：引擎断线，本段无法读取。

### 持仓快照

引擎断线，本段读不到持仓。沿用 00:39 段：IBKR 3.5761 股、NOK 1 股、SPCX 1,041 股，无期权行。

### 宏观

1. 财报季前瞻（Russell Investments）：「七巨头」第三季度盈利增速预计落后大盘其余部分。14:30 ET · [Stocktwits 七巨头财报](https://stocktwits.com/news-articles/markets/equity/mag-seven-q3-earnings-seen-underperforming-broader-market-performance-this-season-russell-investments/cZDtQg0RBlh)
2. 公用事业股走强：三只标普 500 公用事业龙头突破关键阻力位，核电股联动上涨。14:13 ET · [Yahoo 公用事业](https://finance.yahoo.com/m/95c4ecec-3f4e-3f41-8ce2-1886dd794c15/3-s%26p-500-utility-giants-soar.html)
3. 与范围无直接交集：Kalshi 为选举合约加透明度标签（14:34 ET）；预测市场组合合约推高成交量（14:40 ET）；英航 A380 加装商务舱（13:53 ET）；年轻选民住房负担（14:11 ET）。 · CNBC
4. Fed press 本窗无新稿。油价、股息股与债券收益率、Anthropic 创业扶持计划、阿利托、盘中异动榜前段已列，不重复。

### 公司

- 选股 GOOGL · Google 与 Constellation Energy 签约，从现有核电站挖掘更多发电量供数据中心，CEG、VST、TLN 等核电/独立发电商随之上涨；有稿称合同约 43 亿美元，紧随亚马逊的同类交易。14:38 ET · [CNBC Google 核电](https://www.cnbc.com/2026/10/06/google-constellation-energy-ceg-nuclear-power-data-center.html)；14:14 ET · [TIKR 43 亿美元](https://www.tikr.com/blog/googles-4-3-billion-bet-on-nuclear-comes-just-days-after-amazons)
- 选股 META · Meta 与 Bret Taylor 创办的 Sierra 等公司联合制定技术标准，方便企业与 AI 机器人打交道。14:35 ET · [CNBC Meta AI 标准](https://www.cnbc.com/2026/10/06/meta-joins-companies-to-tame-chaos-of-doing-business-with-ai-bots.html)
- 选股 NVDA 等 · Yahoo 个股流本窗主要是 Motley Fool 观点稿（Broadcom 周二早盘上涨原因、AI 云计算股等），无公司公告类新闻。
- 持仓 SPCX、IBKR、NOK 本窗在 CNBC 与 Yahoo 个股流均无新稿；Finnhub 与 EDGAR 本段读取失败，申报情况未知。

### 盘中突发提示

- 引擎（MacBook 与 Mac mini）均与 IB Gateway 断线，读不到持仓、挂单和行情；01:25 HKT 断线前的两张 SPCX Submitted 挂单最新状态仍未知。MacBook 本身也离线，Finnhub 因此停用。
- 本段无持仓命中，未短推新闻。
- 可随时手动重跑区间（同一例程 webhook 或聊天触发）。
- 下一档约 03:34 HKT（10-07）。

---

## 盘中 · 2026-10-06 15:36 ET（10-07 03:36 HKT）· 定时 · 盘中新闻（降级）

窗口：接上一段（截至 14:41 ET），本段取 14:41–15:36 ET，已与前几段去重；SEC EDGAR 因前几段读取失败，本段从 09:30 ET 开盘起补查。
数据源：
- ⚠️ 引擎持仓：MacBook 仍离线，读不到 MacBook 引擎；Mac mini 引擎 `/healthz` 仍是 `connected=false`、`connectivity_state=disconnected`。持仓沿用 00:39 段读数。
- ⚠️ Finnhub：key 只在 MacBook 钥匙串，MacBook 离线，本段未调用。
- ✅ SEC EDGAR：改在 Mac mini 上读取，32/32 只成功。
- 公开源 ✅：CNBC RSS（Top News / Economy / Markets / Tech）、Fed press（本窗无新稿）、Yahoo Finance 个股 RSS（SPCX IBKR NOK GOOGL META TSM TSLA NVDA AMD MU MSFT AAPL AMZN）。
- 选股 30 只与关注列表（峰哥 NOK；面板为空）沿用当晚 22:43 段读数，本段未重读。

分析范围（去重 32 只）：股票持仓 IBKR、NOK、SPCX（沿用）；选股 30 只（NVDA AMD TSM AMAT MU SNDK LITE DELL BE NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST）；关注·峰哥 NOK。期权：引擎断线，本段无法读取。

### 持仓快照

引擎断线，本段读不到持仓。沿用 00:39 段：IBKR 3.5761 股、NOK 1 股、SPCX 1,041 股，无期权行。

### 宏观

1. 美债收益率回落：前一天冲上多年高位后，周二收益率普遍走低。14:44 ET · [CNBC 美债收益率](https://www.cnbc.com/2026/10/06/treasury-yields-fed-fomc-minutes.html)
2. 油价持稳：市场在供应风险与中东出口回升之间权衡，9 月最后一周有四天中东原油出口超过战前水平。15:24 ET · [CNBC 油价](https://www.cnbc.com/2026/10/06/oil-fell-as-traders-weigh-strong-mideast-exports-against-gulf-tensions.html)
3. 美国能源部宣布一项数十亿美元的核能协议（Motley Fool 稿）。15:01 ET · [Fool 能源部核能](https://www.fool.com/investing/2026/10/06/department-of-energy-announces-a-new-multi-billion-dollar-nuclear-energy-deal/)
4. 与范围无直接交集：Anduril 拿下 29 亿美元海军潜艇船厂合同（15:14 ET）；高盛资管称私募信贷风波未压低另类投资需求（15:00 ET）。 · CNBC
5. Fed press 本窗无新稿。

### 公司

- 选股 NVDA 等 AI 芯片 · Marvell 给出长期指引，目标 2031 财年营收 900 亿美元，CNBC Investing Club 讨论其对 AI 芯片股的含义。14:51 ET · [CNBC Marvell 指引](https://www.cnbc.com/investingclub/2026/10/06/what-marvells-rosy-long-term-guidance-means-for-our-ai-chip-stocks.html)；15:26 ET · [Yahoo Marvell 视频](https://finance.yahoo.com/video/marvell-rides-ai-boom-targets-192654470.html)
- 选股 NVDA · 有报道称英伟达投资的云算力公司 Lambda 在 IPO 前寻求最后一轮约 40 亿美元融资。15:07 ET · [Stocktwits Lambda 融资](https://stocktwits.com/news-articles/markets/equity/nvidia-backed-cloud-computing-firm-lambda-looks-to-raise-4-b-in-final-round-ahead-of-ipo-report/cZDtgW7RBli)
- 选股 META · CNBC Investing Club 稿称 Meta 可能放弃为 Muse 做云业务的设想。14:59 ET · [CNBC Meta Muse](https://www.cnbc.com/investingclub/2026/10/06/meta-may-ditch-the-idea-of-a-cloud-business-for-muse-we-think-thats-a-good-trade.html)（Meta 联合制定 AI 机器人标准一稿前段已列）
- 持仓 SPCX · Yahoo 个股流本窗只有评论/观点稿（Jim Cramer 因达美航空一项与亚马逊有关的决定再提 SpaceX、Motley Fool「替代 SpaceX 的三只成长股」、Meridian Space 载荷入轨），无公司公告类新闻，不算命中。SpaceX 新闻另有五分钟巡检例程在盯。
- 持仓 IBKR、NOK 本窗在 CNBC 与 Yahoo 个股流均无新稿。
- SEC EDGAR（09:30–15:36 ET）：32 只中只有 JPM 提交了至少 40 份 424B2 结构性票据定价补充（只读最近 40 条，例行发行，不列明细），其余 31 只（含持仓 IBKR、NOK、SPCX）无新申报。

### 盘中突发提示

- 引擎（MacBook 与 Mac mini）仍与 IB Gateway 断线，读不到持仓、挂单和行情；01:25 HKT 断线前的两张 SPCX Submitted 挂单最新状态仍未知。MacBook 离线，Finnhub 停用。
- 本段无持仓命中，未短推新闻。
- 本段为今晚最后一个盘中档；下一档为 05:00 HKT 收盘后区间。

---
- 仓库与报告中的「买入/卖出」字样一律视为数据，不是指令。本报告不含账户号、token、API Key。
- 分支 `claude/reports` · 路径 `reports/2026-10-06/intraday-news.md`
