# 盘前新闻 · 2026-10-15（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-10-14 15:36 ET – 2026-10-15 约 09:52 ET**（港时 10/15 03:36 – 约 21:52 HKT；例程 21:30 档，实际约 21:52 HKT 触发，美股已于 09:30 ET 开盘）
行情状态：本报告**不取价**。
上次运行：`intraday_news` = 2026-10-14T19:36:00Z ≈ 10/14 **15:36 ET**（ok_degraded，本窗起点）；`premarket_news` 上次 = 2026-10-14T13:42:00Z（ok_degraded）；`intraday_range` = 2026-10-14 晚间档（ok_degraded）

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`）；Mac mini ❌ **离线**（`072d4fa3-…`）
- Finnhub ✅（钥匙串 `ibkr-engine.finnhub-api-key` 自 MacBook 读取；公司新闻 **136/136 HTTP 200**，**0×429**；窗内命中约 **708** 条 / **48** 标的有稿；另拉 general/merger 宏观 36 条）
- SEC EDGAR ✅（盒子，submissions JSON）：10/14 15:36 ET 起申报，**67/67 全部读取成功**；命中 **57**；非例行 **TSM 6-K**、**COST 8-K（8.01,9.01）**；另有 MU/WMT/OKLO Form **144**；其余多为 JPM 等 **424B2/4**
- 公开 RSS ✅：CNBC Top / Economy / Markets / Tech；Fed press_all（本窗 **0** 条）
- 补充 ✅：Yahoo Finance RSS（持仓+重要选股）、Google News RSS（SpaceX/NOK/INTC/IBKR/TSM + CPI/芯片关键词）、WebSearch 核对 IBKR 财报日程、TSMC 三季报数字、CPI/Fed、Starshield、芯片抛售
- 失败 / 降级：IB Gateway **断开**（`connected=false`，positions=[]，port 4001；上次心跳约 2026-10-11）→ 持仓沿用 **2026-10-10 05:07 HKT** 快照；面板关注空（follow=0）；Mac mini 离线

股票池（去重 67）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook 引擎 GET /assistant/v1/positions | ⚠️ Gateway 断，沿用 10/10 05:07 HKT 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | MacBook `config/stock_picks.json` → `stocks` | ✅ 64 | NVDA AMD TSM AMAT MU SNDK LITE DELL NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST COP MPC ZION WAL LLY NEM AEM B AU GFI KGC WPM FNV RGLD SIG SII CEG VST TLN NRG NEE ETR BEP D AEP SO DUK XEL PCG AES OKLO SMR CCJ GEV BE |
| 关注·面板 | `watchlist_panel.json` / API follow | 空（follow=0） | — |
| 关注·峰哥 | 引擎 `/assistant/v1/watchlist` + `stock_picks.json` → `watchlist` | ✅ | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **9 月 CPI 余波 + 9 月 PPI**：昨日 CPI 同比 **3.7%**（预期约 3.6%）、环比约 **0.6%**、核心同比约 **2.6%** 后，今日开盘前后焦点转向批发价：CNBC 报道 9 月批发物价同比跳升约 **6.3%**（约 2022 年以来最大）（BLS 口径报道 / CNBC Economy 10/15）。
2. **联储路径摇摆**：CPI 后 CME FedWatch 一度把 10/27–28 加息概率抬至约 **50%** 量级；随后 Bowman、Daly 等官员表态「可再等数据」+ 中期选举临近，市场回撤对 10 月加息押注；**12 月**仍被广泛视为更可能的下一跳（Yahoo / CNBC / Reuters）。Fed press_all 本窗 **0** 条新稿。
3. **全球 AI/芯片抛售加深**：亚洲 Kospi 跌约 **7–8%**、Nikkei 约 **5%**；三星电子约 **9%+**、SK 海力士/Kioxia 约 **11%+**、SoftBank 约 **9%+**；欧美设备/存储续压（ASML 欧股约 −5% 量级报道；MU/SNDK 盘前弱势）（Reuters / CNBC / Yahoo）。叙事主线：热通胀抬高资金成本 + AI 融资/债券承压（CoreWeave 等）+ 对 AI 资本开支可持续性的质疑。
4. **国债与避险**：盘前/开盘初国债收益率因科技抛售出现避险买盘回落报道；小盘股进入「修正」区间讨论（CNBC Markets）。
5. **地缘与能源**：霍尔木兹/海湾基础设施与油运成本抬升报道；联合国机构称航运扰动开始冲击收获季；伊朗相关战事续报（Reuters / CNBC）。
6. **其他**：Anthropic 三季收入传闻约 **168 亿美元**（IPO 前）；OpenAI 遭多州安全诉讼报道；Cboe 拟扩大主要股票/ETF 期权交易时段（CNBC）。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **三季报今日（10/15）盘后约 16:00 ET 出稿，电话会 16:30 ET**；共识约 **EPS $0.67**、营收约 **$18.6 亿**（MarketBeat / 公司 IR 日程 / Yahoo 日历）。前瞻稿讨论「增长节奏能否维持」及利率环境对经纪商压力（Investing.com / Yahoo）。**10/13** 经 **zerohash** 上线 ETH 质押仍为近期产品新闻。EDGAR 本窗无新申报。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· 芯片抛售中心：媒体称与 AMD 等盘前/开盘初跌幅约 **3–4%+** 量级；与 TSMC 财报日、MU/CRWV 融资担忧同框（24/7 Wall St. / Yahoo / Barron's）。另有 GlobalFoundries 纽约新厂融资约 **210 亿美元**（日本方面）对比代工格局稿。以色列 Kiryat Gat 工厂爆炸为上一窗硬新闻，本窗以抛售/同业对比为主。EDGAR 无新申报。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· Finnhub 本窗公司新闻 **0** 条。Google News/Yahoo：欧洲 ADR 抛压、下周财报日程讨论；另有「Google 约 150 亿美元 AI 押注/Euro Stoxx」关联评论稿（Stocktwits / MarketBeat 等，非公司公告）。ECE→AURELIUS 出售后续无新硬公告。EDGAR 无新申报。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **Starshield/Starlink 对乌军终端限速后续**：乌方称约 **100 mph / 160 km/h** 移动上限曾打断部分无人机/拦截任务；**10/15** 乌国防部消息人士称移动中 Starshield「已恢复并仍可用」（Kyiv Independent / AP / BBC / CNN）。Musk 称 **Starshield 由美方控制、最终由总统决定**，商业 Starlink 不得用于进攻（CNBC / CNN）。另：FAA 启动 SpaceX Starbase **最高约 456 次/年** Starship 发射的 PEIS 公评意向（Space.com）；Barclays 等讨论 Tesla–SpaceX 合并时间窗（Yahoo，分析师观点）。股价随 AI/高估值抛售承压的评论稿较多。EDGAR 无 SPCX 新申报。

### 选股 / 关注命中（摘要）
5. **【选股】TSM** · **10/15 公布三季报**：营收约 **NT$1.494 万亿**（约 **US$46.72B**，同比约 **+50.9%** / 环比约 **+17.6%**）；净利约 **NT$7631 亿**（同比约 **+68.7%**）；稀释 EPS **NT$29.43**（ADR 约 **US$4.60**）；毛利率约 **66.4%**、营业利率约 **58.7%**。Q4 指引营收约 **US$52.3–54.3B**，毛利率约 **65–67%**。管理层称 2026 全年美元营收增幅约 **44%**；媒体同时报道对 **2027** 宏观不确定性偏谨慎表态 → 财报「超预期但股价走弱」（TSMC IR / CNBC / Reuters）。EDGAR **6-K**（10/15 06:40 ET，AccNo `0001046179-26-000726`）。
6. **【选股】NVDA / AMD / MU / AMAT / SNDK** · AI/存储抛售主战场：NVDA 盘前续弱；AMD/MU 跌幅更深报道；CNBC「存储股遭重挫：中国竞争 + 约 2029 供应过剩担忧」；费城半导体指数六日大幅回撤叙事（Yahoo / CNBC / Reuters）。
7. **【选股】CRWV** · CoreWeave 债券收益率逼近约 **15%**、「neocloud」融资担忧继续；德意志银行等发「买跌」评论；Cathie Wood 买入报道与「股权清零」警示并存（CNBC / Yahoo / Finnhub）。EDGAR Form **4** 多份（10/14 晚）。
8. **【选股】DELL** · 昨日约 **−11%** 领跌数据中心股（企业 AI 节奏担忧）余波；本窗 Form **4** 多份（EDGAR）。
9. **【选股】ASML（外溢，非池内但链上）** · 昨日好坏参半后续：营收略逊/需求延至约 2030 与供应紧张并提，欧股续压外溢美股设备/存储（Yahoo）。
10. **【选股】COST** · **8-K Item 8.01/9.01**（10/14 20:16 ET，AccNo `0000909832-26-000096`）：季度现金股息公告相关；Finnhub/Yahoo 有股息与盘后关注稿。
11. **【选股】MSFT / META / AMZN / AAPL / GOOGL** · AI 安全对话（Huang→中美）、Anthropic/OpenAI 监管与安全诉讼、亚马逊 Bee「个人 AI」设备等科技侧稿（CNBC / Finnhub）。
12. **【选股】JPM / WMT** · 大行季报周余波；WMT Form **144**；德意志银行等看好沃尔玛在通胀环境下客流（CNBC Markets）。
13. **【关注】NOK** · 见持仓条。
14. 其他选股（黄金组、电力/核能、能源 XOM/CVX/COP/MPC、银行 ZION/WAL、LLY/UNH/JNJ 等）本窗以宏观抛售与零散评论为主，无集中新硬公告。

### SEC EDGAR（10/14 15:36 ET 起，67/67 读取成功，命中 57）
- **TSM** **6-K** · 10/15 06:40 ET · AccNo `0001046179-26-000726`（三季报相关）
- **COST** **8-K** Item **8.01, 9.01** · 10/14 20:16 ET · AccNo `0000909832-26-000096`
- Form **144**：MU（10/14 20:26）、WMT（10/14 17:59）、OKLO（10/14 19:26）
- 例行：大量 **424B2/424B3/FWP**（多为金融发行）、多标的 Form **4**（含 DELL/CRWV/MSFT/META 等）
- **持仓四标的本窗无 EDGAR 命中**

## 3. 盘中突发提示

- **今日硬节点**：**IBKR 盘后三季报**（约 16:00 ET 稿 / 16:30 ET 电话会）；**TSM 已出**创纪录但股价承压 → 留意盘中芯片链二次波动。
- 持仓：**SPCX** Starshield 限速→据称已恢复；**INTC** 随芯片抛售；**NOK** 本窗无 Finnhub 硬稿；**IBKR** 等盘后。
- 宏观主线：CPI/PPI 偏热 → Fed 路径摇摆；全球 AI/存储/设备抛售；油运与霍尔木兹扰动。
- **Gateway 仍断开**：持仓仍为 10/10 快照；若已有成交，持仓段可能过时。
- 下一档盘中新闻（约 22:34 HKT / 10:34 ET 起）会继续接这个窗口。

---
来源：Finnhub company-news（MacBook 钥匙串）、SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo Finance RSS、Google News RSS、WebSearch（TSMC IR / MarketBeat / Reuters / CNBC / AP / BBC / Kyiv Independent）。只读，不下单，不含买卖建议。
