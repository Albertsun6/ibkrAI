## 盘中 · 2026-11-20 约 14:35 ET（03:35 HKT Sat Nov 21）· 定时 · 盘中新闻 · 第六档 · 部分降级 · SILENT

数据时间（美东）：**2026-11-20 约 13:43 ET – 约 14:35 ET**（港时约 **02:43 – 03:35 HKT Sat Nov 21**；本档触发 **2026-11-20T19:35:45.329Z ≈ 14:35:45 ET / 03:35:45 HKT**，较 :34 目标约 **晚 1 分 45 秒**；与 OBS-036 同类，**仍是盘中第六档（周五盘中最后一档），timing exact / lateMinutes 约 2，勿改 cron**；**美东冬令时 EST=UTC−5**。上档第五档已覆盖 11/20 约 12:36 – 约 13:43 ET，那段已报项本档标「续」，勿再抬。窗止以本档实际取样为准：Yahoo 个股/股指约 **14:37 ET**，期货与油价/黄金约 **14:27 ET**，VIX / 10 年期约 **14:22 ET**，官方页约 **03:37–03:40 HKT**，Finnhub 持仓/主要报价约 **14:39–14:40 ET**。）
行情状态：文中价位、涨跌幅为 Yahoo Finance 公开页 / Finnhub quote 口径，**非** Gateway 持仓估值。个股与股指 Yahoo chart 取样约 **14:37 ET**（相对周四收盘）。SNDK 本档 Yahoo 约 **79.63（−15.64%）**，只作样本、不另抬。
上次运行：`intraday_news` = 11/20 第五档 ~13:43 ET（**SILENT** · 无新官方宏观打印、无新理事会讲稿，库克讲稿已由第四档 SHORT，特朗普海外数据中心口头表态只记不抬，Barr 14:15 ET 讨论当时尚未公布）；`premarket_news` = 2026-11-20T13:38:56.715Z（11/20 盘前，**SILENT**）；`intraday_range` = 2026-11-20 05:00 HKT 收盘后区间（ok_degraded，基于 11/19 周四收盘、供 11/20 周五，**SILENT**）

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`，约 03:37 HKT `ListMachines`）：合天引擎 **8787** 在听（Python PID 2692），`/tmp/asst_get.py` HMAC 可读；IB Gateway **4001 未在听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`/assistant/v1/positions=[]`。**不能把空持仓当成已清仓**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。
- 关注列表 ✅ **可读**（本档 MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。
- 选股：64 只，与 MacBook `/Users/yongqian/ibkr-engine/config/stock_picks.json` 及上档第五档 / 第四档 / 第三档 / 第二档 / 第一档 / 盘前 / 05:00 区间种子一致（sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，generated_at 2026-10-04；本档对该机文件再核 checksum）。宇宙去重 **67**。
- Finnhub ✅（本档在 MacBook 前台用钥匙串 `ibkr-engine.finnhub-api-key` 拉取，密钥只写入该机 `/tmp/finnhub_key.txt`，跑完已删除；**密钥未写入工作目录/仓库**）：company-news **67/67**、fail 0、calls **81**（本档无 429 补拉）；本窗公司新闻命中 **0**；持仓窗内 **0**（genuine **0**）；general **1**。源站公司新闻本窗索引最晚为空（上档第五档窗内最晚约 **13:06 ET**，本窗 13:43 ET 之后的公司条目可能仍滞后；已用 Yahoo RSS / Google News / CNBC RSS 补记）。general 最晚约 **13:55 ET**。Finnhub 持仓与主要个股报价本档 **13/13** 成功（约 14:39–14:40 ET）。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **5**，**持仓新申报 0**；全部为选股侧例行 JPM **424B2**（约 14:17–14:32 ET），见下。
- 补充：CNBC / Fed RSS（press_all / press_monetary / speeches 本窗 **0** 条新官方条目——库克稿 `pubDate` 仍为 **12:15 ET**，已由第四档 SHORT）、Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS（Yahoo MPC / AEP 本档 SSL 超时）、联邦公报 API、持仓官网新闻室、白宫简报室/声明/行政行动/讲稿列表页。`spacex.com/updates` HTTP **200** 但正文过短，无可引用新官方更新；`newsroom.intel.com` 与英特尔 releases URL **403**（intel.com 新闻室 200，仍是上档已记的两篇 11/20 稿，见持仓 INTC）；IBKR press URL HTTP 200 但正文是站点 **404** 页；商务部新闻/新闻稿为站点挑战页；特斯拉 IR **403**；BLS 日程页、BIS press、CNBC 11/20 live / 日页 URL **404**。白宫列表页未见 `2026/11/20` 书面稿链接。Exa 本档未用。

股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表可读，watch=NOK）。

---

## 1. 宏观

1. **Barr 14:15 ET 讨论：日程已过，官网稿仍未挂出，不预判、不抬**：联储 11 月日历仍列 **11/20 2:15 p.m. ET** 理事 Barr 在华盛顿 FinRegLab 2026 AI Symposium 作「Artificial Intelligence」讨论（`Watch Live`）。本窗已覆盖该时点（窗止约 14:35 ET）。本档核 `barr20261120a/b/c`、证词页、会议电话 / 公开会议探测页均为 **404**；讲稿与新闻稿 RSS 本窗 **0** 条新条目，最新讲稿仍是第四档已 SHORT 的库克稿（RSS `pubDate` 12:15 ET）。**讨论时间已过，但官方讨论稿/讲稿仍未挂出；不根据媒体预告或日程臆测内容，不抬成 major_macro。**
2. **特朗普海外数据中心口头表态（续，只记不抬）**：CNBC 同一篇 [Trump vows to stop U.S. companies from building data centers abroad](https://www.cnbc.com/2026/11/20/trump-data-centers-ai-companies-tax.html) 本窗 RSS 约 **14:15 ET** 再现（上档第五档已按约 13:35 ET 只记不抬；Yahoo 约 14:04 ET 亦有转载）。本档再核白宫简报室、声明稿、总统行政行动与讲稿列表页，**仍未见**对应的 11/20 书面事实清单、行政令或新闻稿（列表页无 `2026/11/20` 新链接）。按未成文口头表态、且无白宫书面稿可核的口径，**续、不重抬**。不预判后续是否会有正式文件。
3. **CNBC：特朗普称与习近平谈到黄仁勋、以及仍信任 Lutnick（媒体，只记不抬）**：CNBC 约 **14:15 ET** 头条 [Trump says he discussed Jensen Huang with Xi, apparently contradicting Bessent](https://www.cnbc.com/2026/11/20/treasury-secretary-scott-bessent.html) 所用链接与上档已记的 Bessent 采访页为同一地址；约 **14:16 ET** 另有 [Trump says he still has confidence in Lutnick](https://www.cnbc.com/2026/11/20/trump-lutnick-commerce-china-ai.html)。这是媒体对总统口头表态 / 采访的标题，**不是**白宫或财政部本窗新挂的书面新闻稿（财政部新闻稿页可见条目仍止于更早日期，未见 11/20 新稿）。**只记不抬**，不把媒体标题写成已公布的对华芯片或商务部长人事政策。
4. **库克讲稿、密歇根终值、SFOS、Waller 开场致辞、Bessent 采访（续，不重抬）**：库克官网讲稿 `cook20261120a.htm` 本档仍为 **200**，RSS 时间仍是 **12:15 ET**，已由第四档 SHORT，**续、不重抬**。密歇根 11 月情绪终值与联储 SFOS `other20261120a`（10:00 ET）已由第二档只记不抬；Waller 开场致辞 `waller20261120a.htm` 本档仍为 **200**，RSS 仍是 **08:25 ET**。`other20261120b/c/d`、`monetary20261120a/b/c/d`、`enforcement20261120a`、`bcreg20261120a` 以及 `cook20261120b` / `waller20261120b` 均为 **404**。Fed press_all / press_monetary / speeches RSS 本窗 **0** 条新条目。
5. **已 SHORT 或已处理的宏观（续）**：BIS 临时最终规则 RIN 0694-AK50（11/19 盘前 SHORT）；杰斐逊 11/19 讲稿；巴尔 11/18 讲稿；10 月 27–28 日 FOMC 纪要；NVDA 8-K CEO 更迭、十月 PPI/CPI/NFP、初请失业金、费城联储、十月 LEI、FinCEN 拟议规则、白宫三边声明、Davies 任国家网络主任人事稿等已处理口径 = **续**。11/20 联邦公报可见公务员规则、信息征集等例行文件，AK50 条目日期仍为 **11/19**，未见新的该出口管制规则节点或理事会/FOMC 级打印。
6. **盘中股指与波动（媒体 + 价量，续，只记不抬）**：Yahoo 约 14:37 ET 报标普 500 **6961.56（−2.99%）**、纳斯达克 **22812.16（−4.47%）**、道指 **48454.90（−1.31%）**；VIX 约 **33.25（+16.91%，14:22 ET）**，10 年期美债收益率 `^TNX` 约 **4.938（−2.26%，14:22 ET）**；WTI `CL=F` 约 **83.41（+1.18%，14:27 ET）**，布伦特 `BZ=F` 约 **89.94（+0.56%）**；COMEX 黄金 `GC=F` 约 **3514.10（−4.65%，14:27 ET）**，只作样本。相对上档第五档约 13:46 ET 的取样（标普约 −2.24%、纳指约 −3.70%、道指约 −0.70%、VIX 约 32.27），本窗股指跌幅与波动率继续扩大。CNBC 约 14:25 ET 继续以 [S&P 500 and Dow enter correction, Nasdaq wipes out 2026 gain](https://www.cnbc.com/2026/11/19/stock-market-today-live-updates.html) 作盘中直播标题，另有约 14:33 ET「芯片股出现大规模看空交易」等市场稿。第四、第五档已记「进入回调 / 纳指抹去 2026 年涨幅 / Anthropic 带动 AI 抛售」这类标题，**价量与媒体标题单独不够另抬**。
7. **黄仁勋将出席参议院银行委员会公开听证（媒体转述，只记不抬）**：CNBC 约 **14:27 ET** [Jensen Huang to testify publicly before Senate banking panel, Chairman Scott says](https://www.cnbc.com/2026/11/20/jensen-huang-nvidia-senate-testimony.html)，称委员会主席 Scott 表示黄仁勋将公开作证。NVDA 在选股名单、不在持仓；这不是英伟达 IR / 8-K，也不是联储或白宫宏观打印，**只记不抬**。
8. **Finnhub general 本窗 1 条（媒体评论，不抬）**：约 13:55 ET CNBC Make It「pent-up quits」劳动力市场评论，不是官方就业打印。

---

## 2. 公司（并集命中）

### 持仓

1. **【持仓】SPCX** · 本窗 **无 8-K**。`spacex.com/updates` HTTP 200 但正文过短，无可引用新官方更新。Finnhub 持仓窗内 **0** 条。Yahoo RSS 本窗 3 条均为第三方标题（约 13:50 ET Fool「Forget SpaceX…」空间股比较；约 13:47 ET Cramer 谈其他航天股；约 14:01 ET 加密货币资金流向 Anthropic），**不是**发行人官网或 8-K。Google News 约 13:44 ET 仍有特斯拉与 SpaceX 并购的分析师评论，第五档已记同类标题，**续、不抬**。第三档已核的 Apollo / 高盛约 **440 亿美元** GPU 融资、第四档已记的 Fool/FT 约 **320 亿美元**债券/芯片地点，均不是 SpaceX 官网或 8-K，**续、不重抬**。Yahoo 约 14:37 ET 报 **$129.20（−6.67%）**，日内高/低约 133.84 / 127.95；Finnhub 约 14:39 ET 报 129.75 / 前收 138.43（−6.27%）。价量 alone 不够抬。
2. **【持仓】INTC** · 本窗 **无 8-K**。intel.com 新闻室 HTTP 200，11/20 可见条目仍是上档已记的两篇：意见栏 *Post-Quantum Cryptography Performance*（第三档已有，**续、不抬**）与 *Supercomputing 2026*（第五档已记，展会/产品演示稿，**不是 8-K 或 IR 硬声明**，续、不抬）。本档新闻室**未见**新的第三篇 11/20 稿。`newsroom.intel.com` 与 releases URL 本档仍 **403**。Finnhub 持仓窗内 **0** 条。Google News 约 13:47 ET 有一条转述总统谈 Lutnick 并提及「买过英特尔股票」的社交媒体标题，不是英特尔官网或 8-K，**不写成发行人官方硬声明，不抬**。Yahoo 约 14:37 ET 报 **$52.88（−5.10%）**，日内高/低约 56.48 / 52.29；Finnhub 约 14:39 ET 报 53.04 / 前收 55.72（−4.81%）。价量 alone 不够抬。
3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。诺基亚新闻室 / 新闻稿页 HTTP 200，可见日期仍止于 **18 Nov 2026** 及更早，**未见 11/20 新官方稿**。Yahoo / Google News 本窗无新的持仓官方稿。Yahoo 约 14:37 ET 报 **$6.91（−7.83%）**，日内高/低约 7.32 / 6.86；Finnhub 约 14:39 ET 报 6.94 / 前收 7.50（−7.47%）。价量 alone 不够抬。
4. **【持仓】IBKR** · Finnhub 本窗 0 条，本窗无新申报。IR 页 HTTP 200，未见 11/20 新稿；press URL 是站点 404 页。Yahoo / Google News 本窗无新的持仓官方稿。Yahoo 约 14:37 ET 报 **$71.32（−5.72%）**，日内高/低约 75.37 / 71.02；Finnhub 约 14:39 ET 报 71.51 / 前收 75.65（−5.47%）。价量 alone 不够抬。

#### 选股 / 关注命中（摘要）

- **AI / 芯片板块媒体**：大量挂在 NVDA / AMD / MU / SNDK 等第三方索引或 Yahoo 标题下（如约 14:13 ET「有报道称 Google 削减 Broadcom AI 芯片计划」致 AVGO 大跌的媒体稿、SemiAnalysis 下调预测等），属市场与板块稿，不是持仓发行人官方声明。芯片与存储股本窗继续走弱（如 NVDA Yahoo 约 129.63、−11.20%；MU 约 601.62、−12.86%；AMD 约 423.90、−13.35%；SNDK 约 79.63、−15.64%），价量不另抬。黄仁勋参议院听证见宏观第 7 条，只记不抬。
- Finnhub general 本窗 1 条，见宏观第 8 条。
- 关注列表本档可读，watch=NOK，无超出持仓的新关注代码。

### SEC EDGAR（11/20 约 13:43 ET – 约 14:35 ET；检索上沿用至 14:50 ET，实际命中均在 14:32 ET 或更早）

读取 **67/67**，本窗命中 **5**，**持仓新申报 0**。全部为选股侧例行 JPM：**424B2** 五份（受理约 14:17、14:29、14:31、14:31、14:32 ET，均为初步定价补充）。无 8-K / 6-K / 10-Q / 新的持仓申报。

### 行情样本（Yahoo chart，约 14:37 ET；期货/油价/黄金约 14:27 ET；VIX / TNX 约 14:22 ET；相对周四收盘。Finnhub 持仓报价约 14:39 ET：IBKR 71.51、INTC 53.04、NOK 6.94、SPCX 129.75，与 Yahoo 最后一笔略有差异）

| 代码 | Yahoo | 涨跌 | 日内高/低 |
| --- | ---: | ---: | --- |
| IBKR | 71.32 | −5.72% | 75.37 / 71.02 |
| INTC | 52.88 | −5.10% | 56.48 / 52.29 |
| NOK | 6.91 | −7.83% | 7.32 / 6.86 |
| SPCX | 129.20 | −6.67% | 133.84 / 127.95 |
| NVDA | 129.63 | −11.20% | 143.73 / 128.75 |
| ^GSPC | 6961.56 | −2.99% | 7198.67 / 6944.72 |
| ^IXIC | 22812.16 | −4.47% | 23837.76 / 22741.77 |
| ^DJI | 48454.90 | −1.31% | 49594.90 / 48357.11 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 0 条；SPCX 融资与并购评论均为已记第三方稿，续不重抬；INTC 新闻室两篇 11/20 稿均为续；NOK / IBKR 无 11/20 官方稿；价量单独不够抬。）
- `major_macro` = **false**（本窗无新的官方宏观打印，亦无理事会/主席新挂出的政策立场级讲稿；库克讲稿已由第四档 SHORT → 续；Barr 14:15 ET 讨论时间已过但官网稿仍未挂出，不预判、不抬；特朗普海外数据中心口头表态白宫书面稿仍未见，续只记不抬；黄仁勋/习近平/Lutnick 相关为 CNBC 媒体标题，财政部/白宫本窗无新书面新闻稿，只记不抬；Bessent 采访、密歇根终值、SFOS、Waller 开场致辞均续、不重抬；BIS IFR、杰斐逊 / 巴尔讲稿与 FOMC 纪要已 SHORT 标续；股指/VIX/油价为媒体+价量，不够抬。）
- 推送：**SILENT**（material_new 与 major_macro 均为假；不向峰哥短推「无变化」。库克讲稿已在第四档短推，不重复。）本档部分降级原因见数据源状态（Gateway 未连、持仓快照、Mac mini 离线、Finnhub 公司新闻本窗 0 条且索引可能滞后、部分官网 403、CNBC 11/20 live 页 404、Yahoo BRK.B 404、Yahoo MPC/AEP RSS 超时、SpaceX updates 正文过短、IBKR press 为站点 404 页、白宫列表页为重前端渲染但未见 11/20 新书面链接）。

---

生成：2026-11-21 03:45 HKT · #134 盘中新闻（定时·第六档·部分降级·MacBook在线但Gateway未连、Mac mini离线·持仓快照·关注可读·Finnhub 67/67·EDGAR 67/67·SILENT·无新持仓硬事件、无新官方宏观打印；Barr 14:15 讨论稿仍未挂出，不预判） · 只读

只报事实，不构成买卖建议。

## 盘中 · 2026-11-20 约 13:43 ET（02:43 HKT Sat Nov 21）· 定时 · 盘中新闻 · 第五档 · 部分降级 · SILENT

数据时间（美东）：**2026-11-20 约 12:36 ET – 约 13:43 ET**（港时约 **01:36 – 02:43 HKT Sat Nov 21**；本档触发 **2026-11-20T18:43:21.856Z ≈ 13:43:21 ET / 02:43:21 HKT**，较 :34 目标约 **晚 9 分 22 秒**；与 OBS-036 同类，**仍是盘中第五档，timing exact / lateMinutes 约 9，勿改 cron**；**周五盘中第五档**；**美东冬令时 EST=UTC−5**。上档第四档已覆盖 11/20 约 11:40 – 约 12:36 ET，那段已报项本档标「续」，勿再抬。窗止以本档实际取样为准：Yahoo 个股/股指约 **13:46 ET**，期货与油价/黄金约 **13:36 ET**，VIX / 10 年期约 **13:31 ET**，官方页约 **02:46–02:49 HKT**，Finnhub 持仓/主要报价约 **13:47–13:49 ET**。）
行情状态：文中价位、涨跌幅为 Yahoo Finance 公开页 / Finnhub quote 口径，**非** Gateway 持仓估值。个股与股指 Yahoo chart 取样约 **13:46 ET**（相对周四收盘）。SNDK 本档 Yahoo 约 **80.07（−15.18%）**，只作样本、不另抬。
上次运行：`intraday_news` = 11/20 第四档 ~12:36 ET（**SHORT** · 联储理事库克讲稿 cook20261120a 本窗挂出，个人观点非 FOMC 声明，Barr 14:15 ET 讨论当时尚未公布，**本窗起点**）；`premarket_news` = 2026-11-20T13:38:56.715Z（11/20 盘前，**SILENT**）；`intraday_range` = 2026-11-20 05:00 HKT 收盘后区间（ok_degraded，基于 11/19 周四收盘、供 11/20 周五，**SILENT**）

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`，约 02:46 HKT `ListMachines`）：合天引擎 **8787** 在听（Python PID 2692），`/tmp/asst_get.py` HMAC 可读；IB Gateway **4001 未在听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`/assistant/v1/positions=[]`。**不能把空持仓当成已清仓**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。
- 关注列表 ✅ **可读**（本档 MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。
- 选股：64 只，与 MacBook `/Users/yongqian/ibkr-engine/config/stock_picks.json` 及上档第四档 / 第三档 / 第二档 / 第一档 / 盘前 / 05:00 区间种子一致（sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，generated_at 2026-10-04；本档对该机文件再核 checksum）。宇宙去重 **67**。
- Finnhub ✅（本档沿用盒子 `/tmp/finnhub_key.txt`，该文件此前自 MacBook 钥匙串 `ibkr-engine.finnhub-api-key` 拉取；本档再核钥匙串条目仍在；**密钥未写入工作目录/仓库**）：company-news **67/67**、fail 0、calls **102**（含 429 补拉 7 只后全部成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；本窗命中 **34**；持仓窗内 **3**（全部 SPCX，genuine **0**）；general **1**。源站公司新闻窗内最晚约 **13:06 ET**，general 最晚约 **12:51 ET**。本窗稍后的总统口头表态与部分 CNBC 头条，Finnhub general 未收入，改由 CNBC RSS 与原文页补记。Finnhub 全宇宙报价本档另拉 **61/67**（CEG / WAL / WMT / WPM / XEL / XOM 报价失败或为空，改用 Yahoo 交叉）。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **6**，**持仓新申报 0**；全部为选股侧例行 JPM **424B2 / FWP**（约 12:44–13:32 ET），见下。
- 补充：CNBC / Fed RSS（press_all / press_monetary 本窗 **0** 条新货币政策声明；讲稿 RSS 本窗 **0** 条新条目——库克稿 `pubDate` 仍为 **12:15 ET**，落在本窗起点之前，已由第四档 SHORT）、Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS、联邦公报 API、持仓官网新闻室。`spacex.com/updates` HTTP **200** 但正文过短，无可引用新官方更新；`newsroom.intel.com` 与英特尔 releases URL **403**（intel.com 新闻室 200，见持仓 INTC）；IBKR press URL HTTP 200 但正文是站点 **404** 页；商务部新闻/新闻稿 **403**；特斯拉 IR **403**；BLS 日程页、BIS press、Conference Board 领先指标页、CNBC 11/20 live / 日页 URL **404**（11/19 live 页 200，RSS 头条链到该页）。Exa 本档未用。

股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表可读，watch=NOK）。

---

## 1. 宏观

1. **特朗普白宫记者会口头表态：限制美国公司在海外建数据中心，否则将加「巨额税」（媒体，只记不抬）**：CNBC 约 **13:35 ET** 发稿 [Trump vows to stop U.S. companies from building data centers abroad](https://www.cnbc.com/2026/11/20/trump-data-centers-ai-companies-tax.html)，称总统周五在白宫记者会上说，美国公司要么将被禁止在其他国家建设数据中心，要么若仍要在海外建设，将面临「tremendous tax」（「巨额税」）。稿中引他的原话称「We're going to fight very hard for the data centers」，并写明这番话「显然连他自己的团队事先也不知情」；他接着说「I don't know if that's a breaking story. I haven't even said that to my people. But I'm telling them now they're here。」稿件还写，这是在周四与习近平、普京在华举行三边会晤的次日。本档核白宫简报室、声明稿与总统行政行动页，**未见**对应的 11/20 书面事实清单、行政令或新闻稿；这是媒体记录的口头表态，总统本人也说尚未向团队布置，**不是**已落地的成文政策。按本流水线对未成文口头表态、且无白宫书面稿可核的口径，**只记不抬，不把该条单独抬成 major_macro**。不预判后续是否会有正式文件。
2. **库克讲稿、密歇根终值、SFOS、Waller 开场致辞（续，不重抬）**：库克官网讲稿 `cook20261120a.htm` 本档仍为 **200**，讲稿 RSS `pubDate` 仍是 **12:15 ET**，早于本窗起点（约 12:36 ET），已由第四档核全文并 SHORT，**续、不重抬**。密歇根 11 月情绪终值与联储 SFOS `other20261120a`（10:00 ET）已由第二档只记不抬；Waller 开场致辞 `waller20261120a.htm` 本档仍为 **200**，RSS 仍是 **08:25 ET**，盘前已核并只记不抬。本窗无新修订或新文本。`other20261120b/c`、`monetary20261120a/b/c`、`enforcement20261120a`、`bcreg20261120a` 以及 `waller20261120b` / `cook20261120b` 均为 **404**。Fed press_all / press_monetary / speeches RSS 本窗 **0** 条新条目。
3. **Barr 14:15 ET 讨论尚未公布，不预判**：11 月日历仍列今日 **14:15 ET** 理事 Barr 在 FinRegLab 2026 AI Symposium 的人工智能讨论。本窗止于约 13:43 ET，**早于该点**。`barr20261120a/b` 与会议电话 / 公开会议探测页本档仍 **404**。**尚未公布，不预判**。
4. **财政部长 Bessent 媒体采访（续，只记不抬）**：CNBC 同一篇 [Jensen Huang wasn't mentioned in latest talks with China, Bessent says](https://www.cnbc.com/2026/11/20/treasury-secretary-scott-bessent.html) 本窗 RSS 约 **13:15 ET** 再现，上档第四档已按约 12:11 ET 稿只记不抬。本档核正文仍是周五 *Squawk Box* 采访：Bessent 称最近对华会谈中没有提到黄仁勋；并称已同意 H200 是可对华销售的门槛水平、「continues as planned」，「I wouldn't anticipate any change in the policy」。另转述会谈中有贸易与人工智能的讨论，以及「重大军事行动应有人介入、超级智能不得自主」的口径。这是媒体采访稿，**不是**财政部 11/20 新闻稿（财政部新闻稿页可见条目仍止于 11/19 及更早）。**续、不重抬**。
5. **已 SHORT 或已处理的宏观（续）**：BIS 临时最终规则 RIN 0694-AK50（11/19 盘前 SHORT）；杰斐逊 11/19 讲稿（11/19 第一档 SHORT）；巴尔 11/18 讲稿（第五档 SHORT）；10 月 27–28 日 FOMC 纪要（11/18 第六档 SHORT）；NVDA 8-K CEO 更迭、十月 PPI/CPI/NFP、初请失业金、费城联储、十月 LEI、FinCEN 拟议规则、白宫三边声明、Davies 任国家网络主任人事稿等已处理口径 = **续**。11/20 联邦公报可见多条公务员规则、信息征集等例行文件，未见新的该出口管制规则节点或理事会/FOMC 级打印。
6. **盘中股指与波动（媒体 + 价量，续，只记不抬）**：Yahoo 约 13:46 ET 报标普 500 **7014.98（−2.24%）**、纳斯达克 **22994.59（−3.70%）**、道指 **48754.89（−0.70%）**；VIX 约 **32.27（+13.47%，13:31 ET）**，10 年期美债收益率 `^TNX` 约 **4.942（−2.18%，13:31 ET）**；WTI `CL=F` 约 **82.96（+0.63%，13:36 ET）**，布伦特 `BZ=F` 约 **89.31（−0.15%）**；COMEX 黄金 `GC=F` 约 **3517.40（−4.56%，13:36 ET）**，只作样本。相对上档第四档约 12:41 ET 的取样（标普约 −2.16%、纳指约 −3.59%、道指约 −0.69%），本窗股指跌幅略扩大。CNBC / 路透 / 市场新闻约 12:38–13:41 ET 继续称标普与道指进入回调、纳指抹去 2026 年涨幅、Anthropic 带动 AI 抛售；第四档已记这类标题，价量与媒体标题单独不够另抬。
7. **Anthropic 上市次日（媒体，续，只记不抬）**：CNBC 约 13:32 ET 称周五跌约 12%，向 IPO 价靠近。不是持仓发行人 8-K，也不是政府宏观打印；前几档已记，**续、不抬**。

---

## 2. 公司（并集命中）

### 持仓

1. **【持仓】SPCX** · 本窗 **无 8-K**。`spacex.com/updates` HTTP 200 但正文过短，无可引用新官方更新。Finnhub 持仓窗内 **3** 条，均为 Yahoo / 第三方标题（约 12:45 ET「SpaceX Vs. Anthropic」估值比较；约 12:48 ET Motley Fool「SpaceX Just Raised $32 Billion for AI Chips. Lenders Want Elon Musk to Keep Them on Earth.」；约 13:06 ET「Could a handful of tech giants control the future of AI?」视频），**genuine 0**。Fool 文（标注 12:28 PM EST）称周四通过信托发行约 **320 亿美元**债券购买英伟达芯片并回租给 SpaceX，最大一档约 **252 亿美元**、收益率 **8.259%**，并转述英国《金融时报》称贷款人希望芯片留在地球、以便违约时处置；文中称 SpaceX 表示这些芯片用于「terrestrial compute build-out」。这与第三档已核的 Apollo / 高盛约 **440 亿美元** GPU 融资定价银行稿数字口径不同，二者都不是 SpaceX 官网或 8-K，第四档已把「至少 320 亿美元 AI 芯片债务 / 债券发行」列为第三方标题不抬，**续、不重抬**。Google News 约 13:44 ET 仍有特斯拉与 SpaceX 并购的分析师评论，同样不是官网硬声明，**不抬**。Yahoo 约 13:46 ET 报 **$129.08（−6.75%）**，日内高/低约 133.84 / 127.95；Finnhub 约 13:49 ET 报 129.13 / 前收 138.43（−6.72%）。价量 alone 不够抬。
2. **【持仓】INTC** · 本窗 **无 8-K**。intel.com 新闻室 HTTP 200，意见栏 *Post-Quantum Cryptography Performance*（标注 November 20, 2026）上档第三档页面已有，**续、不抬**。本档新闻室另可见 *Supercomputing 2026*（标注 November 20, 2026；[新闻室页](https://www.intel.com/content/www/us/en/newsroom/news/client-computing/supercomputing-2026.html)），正文写在 Supercomputing 2026 展示开放、异构计算及 Intel GPU D270 等，属于展会/产品演示新闻室稿，**不是 8-K 或 IR 硬声明**，只记不抬、不把该条写成 material_new。`newsroom.intel.com` 与 releases URL 本档仍 **403**。Finnhub 持仓窗内 **0** 条。Yahoo 约 13:12 ET 仍有反弹/估值评论，约 13:04 ET 仍有 Wedbush「微软或给英特尔关键 AI 芯片订单」等第三方稿，第四档已记同类标题，新闻室未见对应新的 IR 硬声明，**不抬**。Google News 约 13:40 ET 有 Barchart「又一轮裁员」标题，本档未能读到该文完整正文，英特尔新闻室与 EDGAR 亦无对应 8-K，**不写成发行人官方硬声明，不抬**。Yahoo 约 13:46 ET 报 **$52.84（−5.17%）**，日内高/低约 56.48 / 52.38；Finnhub 约 13:48 ET 报 52.96 / 前收 55.72（−4.95%）。价量 alone 不够抬。
3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。诺基亚新闻室 / 新闻稿页 HTTP 200，**未见 11/20 新官方稿**。Yahoo / Google News 本窗无新的持仓官方稿。Yahoo 约 13:46 ET 报 **$6.90（−8.00%）**，日内高/低约 7.32 / 6.86；Finnhub 约 13:49 ET 报 6.91 / 前收 7.50（−7.87%）。价量 alone 不够抬。
4. **【持仓】IBKR** · Finnhub 本窗 0 条，本窗无新申报。IR 页 HTTP 200，未见 11/20 新稿；press URL 是站点 404 页。Yahoo / Google News 本窗无新的持仓官方稿。Yahoo 约 13:46 ET 报 **$72.22（−4.53%）**，日内高/低约 75.37 / 71.96；Finnhub 约 13:48 ET 报 72.22 / 前收 75.65（−4.53%）。价量 alone 不够抬。

#### 选股 / 关注命中（摘要）

- **Anthropic / AI 板块媒体**：大量挂在 NVDA / AMD / MU / SNDK 等第三方索引或 Yahoo 标题下，属市场与板块稿，不是持仓发行人官方声明。芯片与存储股本窗继续走弱（如 NVDA Yahoo 约 135.23、−7.36%；MU 约 605.30、−12.33%；AMD 约 433.70、−11.34%），价量不另抬。
- Finnhub general 本窗 1 条（约 12:51 ET，CNBC Investing Club「We're making another small buy as the market sell-off deepens」），为媒体评论，不够抬。
- 关注列表本档可读，watch=NOK，无超出持仓的新关注代码。

### SEC EDGAR（11/20 约 12:36 ET – 约 13:43 ET；检索上沿用至 13:55 ET，实际命中均在 13:32 ET 或更早）

读取 **67/67**，本窗命中 **6**，**持仓新申报 0**。全部为选股侧例行 JPM：**424B2** 五份（受理约 12:44、12:44、12:46、12:55、13:30 ET；定价补充 2 份、初步定价补充 3 份）及 **FWP** 一份（约 13:32 ET，FACT SHEET）。无 8-K / 6-K / 10-Q / 新的持仓申报。

### 行情样本（Yahoo chart，约 13:46 ET；期货/油价/黄金约 13:36 ET；VIX / TNX 约 13:31 ET；相对周四收盘。Finnhub 持仓报价约 13:48–13:49 ET：IBKR 72.22、INTC 52.96、NOK 6.91、SPCX 129.13，与 Yahoo 最后一笔略有差异）

| 代码 | Yahoo | 涨跌 | 日内高/低 |
| --- | ---: | ---: | --- |
| IBKR | 72.22 | −4.53% | 75.37 / 71.96 |
| INTC | 52.84 | −5.17% | 56.48 / 52.38 |
| NOK | 6.90 | −8.00% | 7.32 / 6.86 |
| SPCX | 129.08 | −6.75% | 133.84 / 127.95 |
| NVDA | 135.23 | −7.36% | 143.73 / 134.82 |
| ^GSPC | 7014.98 | −2.24% | 7198.67 / 7005.66 |
| ^IXIC | 22994.59 | −3.70% | 23837.76 / 22966.65 |
| ^DJI | 48754.89 | −0.70% | 49594.90 / 48664.10 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 3 条均为第三方软稿、genuine 0；SPCX 320 亿美元债券/芯片地点为 Fool/FT 第三方稿，且第四档已记，续不重抬；INTC 新闻室 Supercomputing 2026 为展会演示稿、不是硬声明，量子意见文为续；NOK / IBKR 无 11/20 官方稿；价量单独不够抬。）
- `major_macro` = **false**（本窗无新的官方宏观打印，亦无理事会/主席新挂出的政策立场级讲稿；库克讲稿已由第四档 SHORT，RSS 时间早于本窗起点 → 续；特朗普海外数据中心口头表态为 CNBC 记录、白宫书面稿未见、总统称尚未向团队布置，只记不抬；Bessent 采访、密歇根终值、SFOS、Waller 开场致辞均续、不重抬；BIS IFR、杰斐逊 / 巴尔讲稿与 FOMC 纪要已 SHORT 标续；Anthropic/股指/VIX/油价为媒体+价量，不够抬；Barr 14:15 ET 讨论尚未公布，不预判。）
- 推送：**SILENT**（material_new 与 major_macro 均为假；不向峰哥短推「无变化」。库克讲稿已在第四档短推，不重复。）本档部分降级原因见数据源状态（Gateway 未连、持仓快照、Mac mini 离线、Finnhub 6 只报价失败改用 Yahoo、部分官网 403、CNBC 11/20 live 页 404、Yahoo BRK.B 404、SpaceX updates 正文过短、IBKR press 为站点 404 页）。

---

生成：2026-11-21 02:55 HKT · #134 盘中新闻（定时·第五档·部分降级·MacBook在线但Gateway未连、Mac mini离线·持仓快照·关注可读·Finnhub 67/67·EDGAR 67/67·SILENT·无新持仓硬事件、无新官方宏观打印；特朗普海外数据中心口头表态只记不抬） · 只读

只报事实，不构成买卖建议。

## 盘中 · 2026-11-20 约 12:36 ET（01:36 HKT Sat Nov 21）· 定时 · 盘中新闻 · 第四档 · 部分降级 · SHORT

数据时间（美东）：**2026-11-20 约 11:40 ET – 约 12:36 ET**（港时约 **00:40 – 01:36 HKT Sat Nov 21**；本档触发 **2026-11-20T17:36:36.907Z ≈ 12:36:36 ET / 01:36:36 HKT**，较 :34 目标约 **晚 2 分 37 秒**；与 OBS-036 同类，**仍是盘中第四档，timing exact / lateMinutes 约 2，勿改 cron**；**周五盘中第四档**；**美东冬令时 EST=UTC−5**。上档第三档已覆盖 11/20 约 10:38 – 约 11:40 ET，那段已报项本档标「续」，勿再抬。窗止以本档实际取样为准：Yahoo 个股/股指约 **12:41 ET**，期货与油价/黄金约 **12:31 ET**，VIX / 10 年期约 **12:26 ET**，官方页约 **01:41–01:45 HKT**，Finnhub 报价约 **12:43–12:44 ET**；白宫 Davies 人事稿页本档另核于其后不久。）
行情状态：文中价位、涨跌幅为 Yahoo Finance 公开页 / Finnhub quote 口径，**非** Gateway 持仓估值。个股与股指 Yahoo chart 取样约 **12:41 ET**（相对周四收盘）。SNDK 本档 Yahoo 约 **80.86（−14.34%）**，只作样本、不另抬。
上次运行：`intraday_news` = 11/20 第三档 ~11:40 ET（**SILENT** · Apollo/高盛约 440 亿美元 GPU 融资定价稿已核非发行人官网不抬，密歇根终值 / SFOS / Waller 开场致辞只记不抬，Barr 14:15 ET 讨论当时尚未公布，**本窗起点**）；`premarket_news` = 2026-11-20T13:38:56.715Z（11/20 盘前，**SILENT**）；`intraday_range` = 2026-11-20 05:00 HKT 收盘后区间（ok_degraded，基于 11/19 周四收盘、供 11/20 周五，**SILENT**）

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`，约 01:41 HKT `ListMachines`）：合天引擎 **8787** 在听（Python PID 2692），`/tmp/asst_get.py` HMAC 可读；IB Gateway **4001 未在听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`/assistant/v1/positions=[]`。**不能把空持仓当成已清仓**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。
- 关注列表 ✅ **可读**（本档 MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。
- 选股：64 只，与 MacBook `/Users/yongqian/ibkr-engine/config/stock_picks.json` 及上档第三档 / 第二档 / 第一档 / 盘前 / 05:00 区间种子一致（sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，generated_at 2026-10-04；本档对该机文件再核 checksum）。宇宙去重 **67**。
- Finnhub ✅（本档沿用盒子 `/tmp/finnhub_key.txt`，该文件此前自 MacBook 钥匙串 `ibkr-engine.finnhub-api-key` 拉取；本档再核钥匙串条目仍在；**密钥未写入工作目录/仓库**）：company-news **67/67**、fail 0、calls **101**（含 429 补拉 6 只后全部成功：VST / WAL / WMT / WPM / XEL / XOM）；本窗命中 **0**；持仓窗内 **0**（genuine **0**）；general **1**。源站公司新闻索引最晚仍约 **11:02 ET**（Apollo/高盛 SpaceX GPU 融资定价稿，已由第三档记录；本档复扫确认索引未进入本窗），general 最晚约 **12:22 ET**。开盘后稍晚的官网讲稿、白宫人事页与 CNBC 条目改由 RSS 与官方页补记。Finnhub 全宇宙报价本档另拉 **64/67**（PCG / RGLD / SIG 报价 429，改用 Yahoo 交叉）。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **5**，**持仓新申报 0**；全部为选股侧例行 JPM **424B2**（约 12:00–12:31 ET，定价补充 / 初步定价补充），见下。
- 补充：CNBC / Fed RSS（press_all / press_monetary 本窗 **0** 条新货币政策声明；讲稿 RSS 本窗 **1** 条新条目：Cook《The U.S. Economy in Global Context》，`pubDate` **12:15 ET**，见宏观第 1 条）、Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS、联邦公报 API、持仓官网新闻室。`spacex.com/updates` HTTP **200** 但正文过短，无可引用新更新；`newsroom.intel.com` 与英特尔 releases URL **403**（intel.com 新闻室 200，意见栏 *Post-Quantum Cryptography Performance* 标注 November 20, 2026，上档第三档页面已有，非 8-K / IR 硬声明）；IBKR press URL HTTP 200 但正文是站点 **404** 页；商务部新闻/新闻稿 **403**；特斯拉 IR **403**；BLS 日程页、BIS press、CNBC 11/20 live / 日页 URL **404**。Exa 本档未用。

股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表可读，watch=NOK）。

---

## 1. 宏观

1. **美联储理事库克官网讲稿（12:15 ET 已挂出，本窗新官方文本，抬为 major_macro）**：上档第三档探测 `cook20261120a.htm` 仍为 **404**，并写明 11/20 其余讲稿探测页（含 Cook）尚未挂出。本档同一地址已为 **200**（约 104,808 字节，标题页真实稿，不是 404 壳），讲稿 RSS `pubDate` 为 **Fri, 20 Nov 2026 17:15:00 GMT = 12:15:00 ET**，页顶日期与页底 Last Update：**November 20, 2026**。官方页：[Speech by Governor Cook on the U.S. economy in global context](https://www.federalreserve.gov/newsevents/speech/cook20261120a.htm) / [PDF](https://www.federalreserve.gov/newsevents/speech/files/cook20261120a.pdf)。标题 **《The U.S. Economy in Global Context》**；署名 Governor Lisa D. Cook；场合为智利央行第 29 届年会（XXIX Annual Conference of the Central Bank of Chile），Santiago, Chile。脚注 1 写明：**文中观点是她个人的，不一定代表美联储理事会或 FOMC 同事**。正文要点（据官网全文）：美国经济不处在孤立之中，她的法定职责仍是国内的充分就业与物价稳定，但需关注全球地缘、贸易与人工智能基建。她称总体增长强劲并在加快，劳动力市场仍稳健，同时「通胀远高于美联储 2% 目标，且已持续 67 个月」；她把物价稳定作为当前关注重点，并强调「在需要调整政策时等待是有代价的」。她引用上周发布的美国通胀数据称，10 月 PCE 同比约 **3.8%**、核心约 **3.2%**；并称过去约 18 个月的贸易政策变化、地缘局势与大规模技术基础设施投资，部分扭转了此前通胀回落的进展，「目前几乎没有证据表明通胀在下降」。劳动力市场方面，她引 10 月失业率 **4.1%**、非农就业 **+16.5 万**，9 月职位空缺约 **750 万**、初请四周均值约 **19.5 万**；三季度 GDP 年化约 **3.4%**，并称人工智能基建是加速的重要贡献。货币政策段落：她支持 9 月 FOMC 将联邦基金利率目标区间上调至 **3.75%–4%**；在 10 月最近一次会议上，委员会决定维持利率不变，**她对该决定投了反对票，主张再上调 25 个基点**。她给出的两点理由是：在她看来，金融条件在通胀仍顽固高于目标、且没有明确的通胀回落迹象时过于宽松，维持利率本身也是一种政策行动；以及通胀已高于目标五年半以上，拖延加息可能掉到曲线后面，日后或需更大幅度加息。她写明「对 9 月那一次 25 个基点加息是否足以改变通胀路径持怀疑态度」，并称 9 月加息之后（含上周）收到的通胀数据，未能给她足够证据表明通胀正回到可持续路径。这是理事官网讲稿，**不是 FOMC 声明**（本窗货币政策 RSS 无新声明）；按与 11/19 第一档杰斐逊官网讲稿、11/18 第五档巴尔官网讲稿相同的口径，**抬为 major_macro 并短推**。Google News 约 12:19 ET 已有路透等媒体标题转述该稿，只作交叉，依据以联储官网全文为准。
2. **密歇根大学 11 月消费者情绪终值、联储 SFOS 9 月调查、Waller 开场致辞（续，只记不抬）**：密歇根终值与 SFOS `other20261120a`（10:00 ET）已由第二档只记不抬；Waller 开场致辞 `waller20261120a.htm` 本档仍为 **200**，讲稿 RSS `pubDate` 仍是 **08:25 ET**，早于本窗起点，盘前已核并只记不抬。本窗无新修订或新文本。**续、不重抬**。`other20261120b/c`、`monetary20261120a/b/c`、`enforcement20261120a`、`bcreg20261120a` 以及 `waller20261120b` 均为 **404**。
3. **Barr 14:15 ET 讨论尚未公布，不预判**：11 月日历仍列今日 **14:15 ET** 理事 Barr 在 FinRegLab 2026 AI Symposium 的人工智能讨论。本窗止于约 12:36 ET，早于该点。`barr20261120a/b` 与会议电话 / 公开会议探测页本档仍 **404**。**尚未公布，不预判**。
4. **已 SHORT 或已处理的宏观（续）**：BIS 临时最终规则 RIN 0694-AK50（11/19 盘前 SHORT）；杰斐逊 11/19 讲稿（11/19 第一档 SHORT）；巴尔 11/18 讲稿（第五档 SHORT）；10 月 27–28 日 FOMC 纪要（11/18 第六档 SHORT）；NVDA 8-K CEO 更迭、十月 PPI/CPI/NFP、初请失业金、费城联储、十月 LEI、FinCEN 拟议规则、白宫三边声明等已处理口径 = **续**。白宫 11/18 官方稿 *“No Indication of a Cyberattack”: DNI Clayton and Secretary Rubio on Recent Tech Outages* 本档页仍在，**不是本窗新稿**，= **续**。
5. **财政部长 Bessent 媒体采访（续，只记不抬）**：CNBC 约 12:11 ET 仍可见「Jensen Huang wasn't mentioned in latest talks with China, Bessent says」等采访稿。这是媒体稿，**不是**财政部 11/20 新闻稿（财政部新闻稿页可见条目最晚仍为 **11/19**）。第三档已只记不抬。**续、不重抬**。
6. **白宫任命 Kirsten Davies 为国家网络总监（本窗新挂官方人事稿，只记不抬）**：白宫简报室本档新出现 [President Trump Taps Pentagon Cyber Chief Kirsten Davies as National Cyber Director](https://www.whitehouse.gov/releases/2026/11/president-trump-taps-pentagon-cyber-chief-kirsten-davies-as-national-cyber-director/)（HTTP **200**，`datePublished` **2026-11-20T16:53:12+00:00 = 11:53:12 ET**，`dateModified` 16:53:19Z；上档第三档简报室页尚无此条）。导语称「Yesterday, President Donald J. Trump named Kirsten A. Davies to lead the White House Office of the National Cyber Director」。属白宫人事任命稿，**不是** BLS / BEA / 财政部一类官方宏观打印，也不是理事会/主席政策讲稿或货币政策声明。此前盘中前几档已记过更换网络总监的媒体标题、当时官方页未核到对应新稿；本档官方页已可核，**只记不抬**。同日白宫简报室仍可见「Billions in Economic Growth」「National Rural Health Day」等 11/20 事实清单，上档页面已有，= **续、不抬**。
7. **BLS 分行业全要素生产率（续，只记不抬）**：BLS 首页条目「11/20/2026 Total factor productivity increases in 7 out of 19 major industries in 2025」（`prod5`）在 11/20 第二档官方页上已可见，早于本窗起点；本档页仍在。这是年度分行业生产率稿，不是 CPI / PPI / NFP 或 FOMC 声明，按密歇根 / LEI 一类次级官方口径 **只记不抬**，且非本窗新挂。
8. **期指 / 现货 / 波动 / 利率 / 油价**（Yahoo；相对周四收盘）：约 12:41 ET，标普 500 `^GSPC` 约 **7020.96（−2.16%）**，纳指 `^IXIC` 约 **23022.53（−3.59%）**，道指 `^DJI` 约 **48758.40（−0.69%）**。期货约 12:31 ET：`ES=F` 约 **7043.50（−2.14%）**，`NQ=F` 约 **25598.75（−3.77%）**，`YM=F` 约 **48865（−0.64%）**。VIX 约 **32.15（+13.05%，12:26 ET）**。WTI `CL=F` 约 **$82.38（−0.07%）**，Brent `BZ=F` 约 **$88.93（−0.57%）**。10 年期美债收益率 `^TNX` 约 **4.936%（−2.30%，12:26 ET）**。COMEX 黄金 `GC=F` 约 **3529.60（−4.23%，12:31 ET）**，只作样本。相对上档第三档约 11:42 ET 的取样（标普约 −1.85%、纳指约 −3.14%、道指约 −0.42%、VIX 约 30.34），本窗股指跌幅扩大、波动继续上升。CNBC 约 12:38 ET 等头条称标普与道指进入回调、纳指抹去 2026 年涨幅、Anthropic 带动 AI 抛售；价量与媒体标题单独不够另抬。
9. **Anthropic 上市次日（媒体，续，只记不抬）**：CNBC / Yahoo 等继续报道盘中跌幅与 AI 交易。不是持仓发行人 8-K，也不是政府宏观打印；前几档已记，**续、不抬**。

---

## 2. 公司（并集命中）

### 持仓

1. **【持仓】SPCX** · 本窗 **无 8-K**。`spacex.com/updates` HTTP 200 但正文过短，无可引用新官方更新。Finnhub 持仓窗内 **0** 条（源站公司新闻索引最晚仍约 11:02 ET，未进入本窗）。Apollo / 高盛约 11:02 ET 宣布为 SpaceX 完成约 440 亿美元 GPU 融资定价的银行新闻稿，已由第三档核过并只记不抬（非 SpaceX 官网或 8-K），**续、不重抬**。Yahoo 本窗可见「Cursor 考虑停用中国 AI 模型」「至少 320 亿美元 AI 芯片债务 / 债券发行」、特斯拉与 SpaceX 并购传闻等第三方标题，均不是 SpaceX 官网或 8-K，**不抬**。Yahoo 约 12:41 ET 报 **$128.59（−7.11%）**，日内高/低约 133.84 / 127.95；Finnhub 约 12:44 ET 报 128.60 / 前收 138.43（−7.10%）。价量 alone 不够抬。
2. **【持仓】INTC** · 本窗 **无 8-K**。intel.com 新闻室 HTTP 200，意见栏可见 *Post-Quantum Cryptography Performance*（标注 November 20, 2026），该条在上档第三档新闻室页面已出现，属意见/技术文，不是 8-K 或 IR 硬声明，**续、不抬 material_new**；`newsroom.intel.com` 与 releases URL 本档仍 **403**。Finnhub 持仓窗内 **0** 条。Yahoo 约 12:17–12:22 ET 有「赢得微软 AI 芯片业务 / 18A 代工」等第三方评论，新闻室本窗未见对应新官方稿，**不写成发行人官方硬声明，不抬**。Yahoo 约 12:41 ET 报 **$52.80（−5.24%）**，日内高/低约 56.48 / 52.48；Finnhub 约 12:43 ET 报 52.96 / 前收 55.72（−4.95%）。价量 alone 不够抬。
3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。诺基亚新闻室 / 新闻稿页 HTTP 200，可见日期最晚仍为 **11/18**（CMC Networks 走廊等），**未见 11/20 新官方稿**。Google News 有「CFO 看 2027 年 IP 与光网络增长」等第三方标题，不是本窗新闻室稿，**不抬**。Yahoo 约 12:41 ET 报 **$6.90（−8.00%）**，日内高/低约 7.32 / 6.87；Finnhub 约 12:43 ET 报 6.92 / 前收 7.50（−7.73%）。价量 alone 不够抬。
4. **【持仓】IBKR** · Finnhub 本窗 0 条，本窗无新申报。IR 页 HTTP 200，未见 11/20 新稿；press URL 是站点 404 页。Yahoo / Google News 本窗无新的持仓官方稿。Yahoo 约 12:41 ET 报 **$72.135（−4.65%）**，日内高/低约 75.37 / 71.96；Finnhub 约 12:43 ET 报 72.30 / 前收 75.65（−4.43%）。价量 alone 不够抬。

#### 选股 / 关注命中（摘要）

- **Anthropic / AI 板块媒体**：大量挂在 NVDA / AMD / MU 等第三方索引或 Yahoo 标题下，属市场与板块稿，不是持仓发行人官方声明。芯片与 AI 基础设施股本窗继续走弱（如 NVDA Yahoo 约 135.35、−7.28%；Finnhub 约 135.59、−7.12%），价量不另抬。
- Finnhub general 本窗 1 条（约 12:22 ET，「Here's why we want to buy the sharp decline in this chip stock」），为媒体评论，不够抬。
- 关注列表本档可读，watch=NOK，无超出持仓的新关注代码。

### SEC EDGAR（11/20 约 11:40 ET – 约 12:36 ET；检索上沿用至 12:45 ET，实际命中均在 12:31 ET 或更早）

读取 **67/67**，本窗命中 **5**，**持仓新申报 0**。全部为选股侧例行 JPM **424B2** 五份（受理约 12:00、12:14、12:20、12:25、12:31 ET；定价补充 2 份、初步定价补充 3 份）。无 8-K / 6-K / 10-Q / 新的持仓申报。

### 行情样本（Yahoo chart，约 12:41 ET；期货/油价/黄金约 12:31 ET；VIX / TNX 约 12:26 ET；相对周四收盘。Finnhub 持仓报价约 12:43–12:44 ET：IBKR 72.30、INTC 52.96、NOK 6.92、SPCX 128.60，与 Yahoo 最后一笔略有差异）

| 代码 | Yahoo | 涨跌 | 日内高/低 |
| --- | ---: | ---: | --- |
| IBKR | 72.135 | −4.65% | 75.37 / 71.96 |
| INTC | 52.80 | −5.24% | 56.48 / 52.48 |
| NOK | 6.90 | −8.00% | 7.32 / 6.87 |
| SPCX | 128.59 | −7.11% | 133.84 / 127.95 |
| NVDA | 135.35 | −7.28% | 143.73 / 134.82 |
| ^GSPC | 7020.96 | −2.16% | 7198.67 / 7008.40 |
| ^IXIC | 23022.53 | −3.59% | 23837.76 / 22978.07 |
| ^DJI | 48758.40 | −0.69% | 49594.90 / 48697.41 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 0；Apollo/高盛定价稿为上档已核银行稿、续不重抬；INTC 新闻室 11/20 意见文上档页面已有，不是硬声明；NOK / IBKR 无 11/20 官方稿；价量单独不够抬。）
- `major_macro` = **true**（美联储理事库克官网讲稿 `cook20261120a` 在本窗由第三档 404 转为 200，RSS 12:15 ET；个人观点，不是 FOMC 声明。密歇根终值、SFOS、Waller 开场致辞均续、不重抬；BIS IFR、杰斐逊 / 巴尔讲稿与 FOMC 纪要已 SHORT 标续；Bessent 采访为媒体稿、财政部无 11/20 新闻稿；白宫 Davies 人事稿本窗新挂但属人事任命、不抬；BLS 分行业 TFP 上档之前已可见、只记不抬；Anthropic/股指/VIX/油价为媒体+价量，不够抬；Barr 14:15 ET 讨论尚未公布，不预判。）
- 推送：**SHORT**（本窗新挂出的理事会讲稿，准备给峰哥的短讯见工作目录 `short_push.txt`；只报事实，不构成买卖建议）。本档部分降级原因见数据源状态（Gateway 未连、持仓快照、Mac mini 离线、Finnhub 3 只报价 429 改用 Yahoo、部分官网 403、CNBC 11/20 live 页 404、Yahoo BRK.B 404、SpaceX updates 正文过短、IBKR press 为站点 404 页）。

---

生成：2026-11-21 01:51 HKT · #134 盘中新闻（定时·第四档·部分降级·MacBook在线但Gateway未连、Mac mini离线·持仓快照·关注可读·Finnhub 67/67·EDGAR 67/67·SHORT·联储理事库克讲稿 cook20261120a 本窗挂出，个人观点非 FOMC 声明） · 只读

只报事实，不构成买卖建议。

## 盘中 · 2026-11-20 约 11:40 ET（00:40 HKT Sat Nov 21）· 定时 · 盘中新闻 · 第三档 · 部分降级 · SILENT

数据时间（美东）：**2026-11-20 约 10:38 ET – 约 11:40 ET**（港时约 **23:38 HKT Fri Nov 20 – 00:40 HKT Sat Nov 21**；本档触发 **2026-11-20T16:40:21.950Z ≈ 11:40:21 ET / 00:40:21 HKT**，较 :34 目标约 **晚 6 分 22 秒**；与 OBS-036 同类，**仍是盘中第三档，timing exact / lateMinutes 约 6，勿改 cron**；**周五盘中第三档**；**美东冬令时 EST=UTC−5**。上档第二档已覆盖 11/20 约 09:43 – 约 10:38 ET，那段已报项本档标「续」，勿再抬。窗止以本档实际取样为准：Yahoo 个股/股指约 **11:42 ET**，期货与油价/黄金约 **11:32 ET**，VIX / 10 年期约 **11:27 ET**，官方页约 **00:44–00:45 HKT**，Finnhub 报价约 **11:45 ET**。）
行情状态：文中价位、涨跌幅为 Yahoo Finance 公开页 / Finnhub quote 口径，**非** Gateway 持仓估值。个股与股指 Yahoo chart 取样约 **11:42 ET**（相对周四收盘）。SNDK 本档 Yahoo 约 **80.32（−14.91%）**，只作样本、不另抬。
上次运行：`intraday_news` = 11/20 第二档 ~10:38 ET（**SILENT** · 密歇根大学 11 月情绪终值与联储 SFOS 只记不抬，Barr 14:15 ET 讨论当时尚未公布，**本窗起点**）；`premarket_news` = 2026-11-20T13:38:56.715Z（11/20 盘前，**SILENT**）；`intraday_range` = 2026-11-20 05:00 HKT 收盘后区间（ok_degraded，基于 11/19 周四收盘、供 11/20 周五，**SILENT**）

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`，约 00:42 HKT `ListMachines`）：合天引擎 **8787** 在听（Python PID 2692），`/tmp/asst_get.py` HMAC 可读；IB Gateway **4001 未在听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`/assistant/v1/positions=[]`。**不能把空持仓当成已清仓**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。
- 关注列表 ✅ **可读**（本档 MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。
- 选股：64 只，与 MacBook `/Users/yongqian/ibkr-engine/config/stock_picks.json` 及上档第二档 / 第一档 / 盘前 / 05:00 区间种子一致（sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，generated_at 2026-10-04；本档对该机文件再核 checksum）。宇宙去重 **67**。
- Finnhub ✅（本档沿用盒子 `/tmp/finnhub_key.txt`，该文件此前自 MacBook 钥匙串 `ibkr-engine.finnhub-api-key` 拉取；本档再核钥匙串条目仍在；**密钥未写入工作目录/仓库**）：company-news **67/67**、fail 0、calls **102**（含 429 补拉 7 只后全部成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；本窗命中 **22**；持仓窗内 **2**（均 SPCX，genuine **0**，见下）；general **1**。源站公司新闻索引最晚约 **11:02 ET**，general 最晚约 **10:52 ET**。Finnhub 全宇宙报价本档另拉 **60/67**（上述 7 只报价仍 429，改用 Yahoo 交叉）。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **3**，**持仓新申报 0**；全部为选股侧例行 JPM **424B2**（约 10:38–11:34 ET，定价补充），见下。
- 补充：CNBC / Fed RSS（press_all / press_monetary / speeches 本窗 **0** 条新条目；SFOS `other20261120a` 与 Waller 开场致辞 RSS 仍为 10:00 / 08:25 ET，已由第二档 / 盘前记录）；Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS、联邦公报 API、持仓官网新闻室。`spacex.com/updates` HTTP **200** 但正文过短，无可引用新更新；`newsroom.intel.com` 与英特尔 releases URL **403**（intel.com 新闻室 200，未见可确认的 11/20 新稿）；IBKR press URL HTTP 200 但正文是站点 **404** 页；商务部新闻/新闻稿 **403**；特斯拉 IR **403**；BLS 日程页、BIS press、CNBC 11/20 live / 日页 URL **404**。Google News「Retail」检索本档 **503**。本档另核：`other20261120b/c`、`enforcement20261120a`、`bcreg20261120a`、`monetary20261120c`、Barr 讨论探测页均为 **404**。Exa 本档未用。

股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表可读，watch=NOK）。

---

## 1. 宏观

1. **本窗无新的官方宏观打印，也无新的理事会/主席政策立场级讲稿或货币政策声明**：Fed press_all 本窗 **0** 条（最新仍是 10:00 ET 的 9 月高级财务官调查 `other20261120a`，已由第二档只记不抬）。`other20261120b/c`、`monetary20261120a/b/c`、`enforcement20261120a`、`bcreg20261120a` 均为 **404**。11/20 其余讲稿探测页（Powell / Williams / Warsh / Jefferson / Kashkari / Barr / Bowman / Cook / Hammack / Musalem / Schmid 的 `…20261120a/b`）仍为 **404**。Fed press_monetary / speeches RSS 本窗 **0** 条新条目。11 月日历仍列今日 **14:15 ET** 理事 Barr 在 FinRegLab 2026 AI Symposium 的人工智能讨论；`barr20261120a/b` 与会议电话 / 公开会议探测页本档仍 **404**，**尚未到点，不预判**。
2. **密歇根大学 11 月消费者情绪终值、联储 SFOS 9 月调查（续，只记不抬）**：均在上档第二档 10:00 ET 官方已核并只记不抬。本窗无新修订或新稿。**续、不重抬**。
3. **联储理事 Waller 开场致辞（续，只记不抬）**：官网稿 `waller20261120a.htm` 本档仍为 **200**，讲稿 RSS `pubDate` 仍是 **08:25 ET**，早于本窗起点。盘前已核全文并只记不抬，第一档 / 第二档已标续。本档无新文本，**续、不重抬**。`waller20261120b.htm` 仍 **404**。
4. **已 SHORT 或已处理的宏观（续）**：BIS 临时最终规则 RIN 0694-AK50（11/19 盘前 SHORT）；杰斐逊 11/19 讲稿（11/19 第一档 SHORT）；巴尔 11/18 讲稿（第五档 SHORT）；10 月 27–28 日 FOMC 纪要（11/18 第六档 SHORT）；NVDA 8-K CEO 更迭、十月 PPI/CPI/NFP、初请失业金、费城联储、十月 LEI、FinCEN 拟议规则、白宫三边声明等已处理口径 = **续**。白宫 11/18 官方稿 *“No Indication of a Cyberattack”: DNI Clayton and Secretary Rubio on Recent Tech Outages*（`datePublished` 2026-11-18T15:43:23Z）本档页仍在，**不是本窗新稿**，= **续**。CNBC 关于「白宫更换网络总监 Sean Cairncross」的媒体标题，第一档 / 第二档已写明官方页当时未核到对应新稿；本档白宫简报室 / 声明 / 总统行动页仍未见 11/20 人事公告页，**不写成已公布的官方打印，不抬**。
5. **财政部长 Bessent 媒体采访（约 10:52 ET，只记不抬）**：Finnhub general / CNBC 约 10:52 ET（`datePublished` 2026-11-20T15:52:58Z）标题为「Jensen Huang wasn't mentioned in latest talks with China, Bessent says」。这是 CNBC 采访稿，**不是**财政部 11/20 新闻稿（财政部新闻稿页可见条目最晚仍为 11/19 制裁等）。**只记不抬**。
6. **期指 / 现货 / 波动 / 利率 / 油价**（Yahoo；相对周四收盘）：约 11:42 ET，标普 500 `^GSPC` 约 **7043.13（−1.85%）**，纳指 `^IXIC` 约 **23129.97（−3.14%）**，道指 `^DJI` 约 **48892.60（−0.42%）**。期货约 11:32 ET：`ES=F` 约 **7077.00（−1.67%）**，`NQ=F` 约 **25725.75（−3.29%）**，`YM=F` 约 **49084（−0.20%）**。VIX 约 **30.34（+6.68%，11:27 ET）**。WTI `CL=F` 约 **$81.80（−0.78%）**，Brent `BZ=F` 约 **$88.53（−1.02%）**。10 年期美债收益率 `^TNX` 约 **4.950%（−2.02%，11:27 ET）**。COMEX 黄金 `GC=F` 约 **3544.80（−3.82%，11:32 ET）**，只作样本。相对上档第二档约 10:36 ET 的取样（标普约 −0.79%、纳指约 −1.90%、道指当时约 +0.37%、VIX 约 29.04），本窗股指跌幅扩大、道指转跌、波动上升。CNBC 约 11:23 ET 等头条称纳指跌入 2026 年下跌、Anthropic 带动 AI 抛售；价量与媒体标题单独不够另抬。
7. **Anthropic 上市次日（媒体，续，只记不抬）**：CNBC / Yahoo 等继续报道首个完整交易日跌约 10%、承销商超额配售、Ark 买入等。不是持仓发行人 8-K，也不是政府宏观打印；盘前与前两档已记，**续、不抬**。

---

## 2. 公司（并集命中）

### 持仓

1. **【持仓】SPCX** · 本窗 **无 8-K**。`spacex.com/updates` HTTP 200 但正文过短，无可引用新官方更新。Finnhub 持仓窗内 **2** 条，genuine **0**：
   - **Apollo / 高盛 GlobeNewswire 付费新闻稿（约 11:02 ET，银行官方稿，不是 SpaceX 官网/8-K，不抬 material_new）**：Yahoo 转载 [Apollo and Goldman Sachs Announce Pricing of $44 Billion SpaceX GPU Financing](https://finance.yahoo.com/markets/stocks/articles/apollo-goldman-sachs-announce-pricing-160200875.html)（作者栏为 Apollo Global Management, Inc.；`datePublished` 2026-11-20T16:02:00Z = **11:02 ET**；GlobeNewswire 检索页同样给出 Nov 20, 2026 11:02 ET、来源 Apollo Global Management, Inc.）。正文称：Apollo（NYSE: APO）与高盛（NYSE: GS）**今日**宣布，已成功为 SpaceX（NASDAQ: SPCX）用于购买 GPU 及相关设备的融资完成约 **440 亿美元**优先及次级票据定价；因需求旺盛而超额认购并上调规模；将交付新一代 **NVIDIA Vera Rubin** 芯片，用于 SpaceX 的地面算力建设，并称这是迄今规模最大的 GPU 融资；租赁安排预计在 GPU 及相关设备于 **2027 年上半年**交付后开始。融资由 Apollo 与高盛管理的基金及关联方承诺，BlackRock、Goldman Sachs Asset Management 管理的基金/账户以及 KKR 顾问的资本账户提供锚定承诺；Apollo Global Securities 与高盛任联合全球协调人，高盛任独家结构安排人。此前 10 月起媒体有「约 400 亿美元 / Apollo 牵头、寻求融资或 GPU 租赁」等报道，当时 SpaceX / Apollo 官方回应不足，已按媒体口径记录。**本窗新事实是两家牵头银行自己的定价新闻稿**，但 **SpaceX 官网本窗仍无可引用更新、EDGAR 无持仓新申报**，不把银行稿写成发行人 8-K 或官网硬声明，**不抬 material_new**。
   - Yahoo / Finnhub 约 10:58 ET「FAA Narrows Cause Of Nationwide Outage, Congress Questions $50 Billion Funding Request」为航空监管/拨款媒体稿，不是 SpaceX 官方声明，**不抬**。
   - 另有 Motley Fool 等「Anthropic IPO 后 SpaceX 下跌」「2040 年预测」一类评论稿，**不抬**。已报的超算投资 / Starshield / 并购洽谈媒体 = **续**。Yahoo 约 11:42 ET 报 **$128.95（−6.85%）**，日内高/低约 133.84 / 128.61；Finnhub 约 11:45 ET 报 128.93 / 前收 138.43（−6.86%）。价量 alone 不够抬。
2. **【持仓】INTC** · 本窗 **无 8-K、无新闻室新的官方稿**。intel.com 新闻室 HTTP 200，未见可确认的 11/20 新官方稿 = **续**；`newsroom.intel.com` 与 releases URL 本档 **403**。Finnhub 持仓窗内 **0** 条。Google News 有「Intel earnings」一类第三方评论，不是本窗新闻室稿或 8-K，**不抬 material_new**。Yahoo 约 11:42 ET 报 **$53.61（−3.78%）**，日内高/低约 56.48 / 53.26；Finnhub 约 11:45 ET 报 53.59 / 前收 55.72（−3.82%）。价量 alone 不够抬。
3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。诺基亚新闻室 / 新闻稿页 HTTP 200，**未见 11/20 新官方稿**。Yahoo 约 11:15 ET 有「欧洲 ADR 周五走低、本周跌逾 7%」市场综述，点到 NOK，不是发行人稿，**不抬**。Yahoo 约 11:42 ET 报 **$6.945（−7.40%）**，日内高/低约 7.32 / 6.94；Finnhub 约 11:45 ET 报 6.97 / 前收 7.50（−7.07%）。价量 alone 不够抬。
4. **【持仓】IBKR** · Finnhub 本窗 0 条，本窗无新申报。IR 页 HTTP 200，可见日期仍为 October 15 / November 2, 2026，无 11/20 新稿；press URL 是站点 404 页。Google News 约 10:59 ET 有「BMO 将目标价从 100 美元调至 105 美元」、约 11:29 ET 有「交易活动下降」等第三方标题，IR 页未见对应 11/20 官方稿，**不写成发行人官方硬声明，不抬**。Yahoo 约 11:42 ET 报 **$72.28（−4.45%）**，日内高/低约 75.37 / 72.21；Finnhub 约 11:45 ET 报 72.42 / 前收 75.65（−4.27%）。价量 alone 不够抬。

#### 选股 / 关注命中（摘要）

- **Anthropic / AI 板块媒体**：大量挂在 NVDA / AMD / MU / CRWV / NBIS 等第三方索引下，属市场与板块稿，不是持仓发行人官方声明。芯片与 AI 基础设施股本窗继续走弱（如 NVDA Yahoo 约 135.72、−7.03%；MU 约 604.33、−12.47%；AMD 约 434.07、−11.27%；SNDK 约 80.32、−14.91%；CRWV 约 40.11、−10.70%；NBIS 约 85.69、−11.59%），价量不另抬。
- 关注列表本档可读，watch=NOK，无超出持仓的新关注代码。

### SEC EDGAR（11/20 约 10:38 ET – 约 11:40 ET；检索上沿用至 11:45 ET，实际命中均在 11:34 ET 或更早）

读取 **67/67**，本窗命中 **3**，**持仓新申报 0**。全部为选股侧例行 JPM **424B2** 三份（受理约 10:38、10:54、11:34 ET，定价补充）。无 8-K / 6-K / 10-Q / 新的持仓申报。

### 行情样本（Yahoo chart，约 11:42 ET；期货/油价/黄金约 11:32 ET；VIX / TNX 约 11:27 ET；相对周四收盘。Finnhub 持仓报价约 11:45 ET：IBKR 72.42、INTC 53.59、NOK 6.97、SPCX 128.93，与 Yahoo 最后一笔略有差异）

| 代码 | Yahoo | 涨跌 | 日内高/低 |
| --- | ---: | ---: | --- |
| IBKR | 72.28 | −4.45% | 75.37 / 72.21 |
| INTC | 53.61 | −3.78% | 56.48 / 53.26 |
| NOK | 6.945 | −7.40% | 7.32 / 6.94 |
| SPCX | 128.95 | −6.85% | 133.84 / 128.61 |
| NVDA | 135.72 | −7.03% | 143.73 / 135.62 |
| ^GSPC | 7043.13 | −1.85% | 7198.67 / 7041.96 |
| ^IXIC | 23129.97 | −3.14% | 23837.76 / 23122.31 |
| ^DJI | 48892.60 | −0.42% | 49594.90 / 48884.17 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 2 条均为 SPCX 第三方：Apollo/高盛定价新闻稿不是 SpaceX 官网或 8-K，FAA 出刊为媒体稿，genuine 0；INTC 新闻室未见 11/20 新稿；NOK / IBKR 无 11/20 官方稿；价量单独不够抬。）
- `major_macro` = **false**（本窗无新的官方宏观打印，也无新的理事会/主席政策讲稿或货币政策声明；密歇根终值、SFOS、Waller 开场致辞均续、不重抬；BIS IFR、杰斐逊 / 巴尔讲稿与 FOMC 纪要已 SHORT 标续；Bessent 采访为媒体稿、财政部无 11/20 新闻稿；白宫网络中断声明为 11/18 旧稿续；Anthropic/股指/VIX/油价为媒体+价量，不够抬；Barr 14:15 ET 讨论尚未公布，不预判。）
- 推送：**SILENT**（不向峰哥短推「无变化」）。本档部分降级原因见数据源状态（Gateway 未连、持仓快照、Mac mini 离线、Finnhub 7 只报价 429 改用 Yahoo、部分官网 403、CNBC 11/20 live 页 404、Yahoo BRK.B 404、SpaceX updates 正文过短、IBKR press 为站点 404 页、Google News Retail 检索 503）。

---

生成：2026-11-21 00:5x HKT · #134 盘中新闻（定时·第三档·部分降级·MacBook在线但Gateway未连、Mac mini离线·持仓快照·关注可读·Finnhub 67/67·EDGAR 67/67·SILENT·Apollo/高盛约 440 亿美元 GPU 融资定价稿已核但非 SpaceX 官网/8-K 只记不抬） · 只读

只报事实，不构成买卖建议。

## 盘中 · 2026-11-20 约 10:38 ET（23:38 HKT Fri Nov 20）· 定时 · 盘中新闻 · 第二档 · 部分降级 · SILENT

数据时间（美东）：**2026-11-20 约 09:43 ET – 约 10:38 ET**（港时约 **22:43 – 23:38 HKT**；本档触发 **2026-11-20T15:34:48.649Z ≈ 10:34:48 ET / 23:34:48 HKT**，较 :34 目标约 **晚 48 秒**；与 OBS-036 同类，**仍是盘中第二档，timing exact / lateMinutes 约 0–1，勿改 cron**；**周五盘中第二档**；**美东冬令时 EST=UTC−5**。上档第一档已覆盖 11/20 约 08:38 – 约 09:43 ET，那段已报项本档标「续」，勿再抬。窗止以本档实际取样为准：Yahoo 个股/股指约 **10:36 ET**，期货与油价约 **10:26 ET**，VIX / 10 年期约 **10:21 ET**，官方页约 **10:36–10:40 ET**，Finnhub 报价约 **10:38 ET**。）
行情状态：文中价位、涨跌幅为 Yahoo Finance 公开页 / Finnhub quote 口径，**非** Gateway 持仓估值。个股与股指 Yahoo chart 取样约 **10:36 ET**（相对周四收盘）。SNDK 本档 Yahoo 约 **81.69（−13.46%）**，只作样本、不另抬。
上次运行：`intraday_news` = 11/20 第一档 ~09:43 ET（**SILENT** · Waller 开场致辞续只记不抬，密歇根大学情绪终值与 Barr 14:15 ET 讨论当时尚未公布，**本窗起点**）；`premarket_news` = 2026-11-20T13:38:56.715Z（11/20 盘前，**SILENT**）；`intraday_range` = 2026-11-20 05:00 HKT 收盘后区间（ok_degraded，基于 11/19 周四收盘、供 11/20 周五，**SILENT**）

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`，约 23:36 HKT `ListMachines`）：合天引擎 **8787** 在听（Python PID 2692），`/tmp/asst_get.py` HMAC 可读；IB Gateway **4001 未在听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`/assistant/v1/positions=[]`。**不能把空持仓当成已清仓**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。
- 关注列表 ✅ **可读**（本档 MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。
- 选股：64 只，与 MacBook `/Users/yongqian/ibkr-engine/config/stock_picks.json` 及上档第一档 / 盘前 / 05:00 区间种子一致（sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，generated_at 2026-10-04；本档对该机文件再核 checksum）。宇宙去重 **67**。
- Finnhub ✅（本档从 MacBook 钥匙串 `ibkr-engine.finnhub-api-key` 在该机前台拉取；密钥只写该机 `/tmp` 并在拉取后删除，**未写入工作目录/仓库**）：company-news **67/67**、fail 0、calls **81**（67 只 + general 1 + 持仓/对照报价 13，无 429 补拉）；本窗命中 **0**；持仓窗内 **0**（genuine 0）；general **3**。源站公司新闻本窗无索引条目（`company_index_max_et` 空），general 最晚约 **10:17 ET**；开盘后较晚的媒体条目改由 RSS、Yahoo/Google News 与官方页补记。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **9**，**持仓新申报 0**；全部为选股侧例行 JPM **424B2**（约 10:04–10:35 ET，定价补充 / 初步定价补充），见下。
- 补充：CNBC / Fed RSS（press_all 本窗 1 条：10:00 ET 高级财务官调查；press_monetary / speeches 本窗无新条目；Waller 开场致辞 RSS 仍为 08:25 ET，已由盘前/第一档记录）；Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS、联邦公报 API、持仓官网新闻室。`spacex.com/updates` HTTP **200** 但正文过短，无可引用新更新；`newsroom.intel.com` 与英特尔 releases URL **403**（intel.com 新闻室 200，未见 11/20 新稿，可见日期最晚仍为 11/19）；IBKR press URL HTTP 200 但正文是站点 **404** 页；商务部新闻/新闻稿 **403**；特斯拉 IR **403**；BLS 日程页、BIS press、CNBC 11/20 live / 日页 URL **404**。Google News「Fed」检索本档 **503**。Exa 本档未用。

股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表可读，watch=NOK）。

---

## 1. 宏观

1. **密歇根大学 11 月消费者情绪终值已公布（10:00 ET 官网，只记不抬）**：上档第一档写明官网仍展示 11 月初步值（情绪指数 **51.0** 等），下次发布为 **Friday, November 20, 2026 … Final November data at 10am ET**，当时尚未到点、不预判。本档官网 [Surveys of Consumers](https://www.sca.isr.umich.edu/) 已更新为 **Final Results for November 2026**，并与官网 current CSV（`tbcics.csv` / `tbciccice.csv` / `tbcpx1px5.csv`）交叉核对。官网表：**情绪指数 51.5**（十月 48.0，环比 **+7.3%**；2025 年 11 月 51.0，同比 +1.0%；相对本月初步值 51.0 上修 0.5 点）。**现况指数 49.4**（十月 46.7，环比 +5.8%；同比 −3.3%）。**预期指数 52.9**（十月 48.8，环比 +8.4%；同比 +3.7%）。主任 Joanne Hsu 说明：本月情绪约升 7%，主因中期选举后对短期与长期商业状况的预期明显改善；低财富消费者、以及较小程度上的中等财富消费者称当前个人财务好转，并提到油价回落带来的缓解；持股最多的消费者则称个人财务下降，与股市持续的 AI 相关波动一致。文本还写：在分治政府下，独立选民预期指数明显上升、民主党人更温和上升，共和党人预期下降；情绪仍比 2 月（伊朗冲突开始前）低约 9%。访谈期为 **10 月 20 日至 11 月 16 日**。**一年期通胀预期中位数从十月 4.7% 降至 3.7%**，仍明显高于 2 月的 3.4% 以及 2024 年全部读数；**五年期从 3.5% 降至 3.3%**，仍高于 2024 年 2.8%–3.2% 的区间。说明还写：尽管通胀预期回落，受访者仍普遍认为未来一两年通胀比失业会造成更大困难。下次发布：**Friday, December 04, 2026 … Preliminary December data at 10am ET**。这是密歇根大学民间调查的月度终值，**不是** CPI / PPI / NFP 或 FOMC 声明；口径接近 11/19 第二档已核、只记不抬的 Conference Board 十月 LEI，也与日前请失业金、费城联储调查、NAR 待售住房的处理一致。**只记不抬，不单独抬成 major_macro。**
2. **联储高级财务官调查（SFOS）9 月结果（10:00 ET 官方新闻稿，只记不抬）**：美联储 [other20261120a](https://www.federalreserve.gov/newsevents/pressreleases/other20261120a.htm) 写明 **For release at 10:00 a.m. EST**（RSS `pubDate` 15:00 GMT = 10:00 ET，落在本窗）。新闻稿称，理事会公布银行高级财务官关于准备金余额管理策略与做法的调查结果；调查与纽约联储合作，于 **2026 年 9 月 18–28 日**进行，当时受访银行合计持有全系统约四分之三的准备金。配套 PDF：[Senior Financial Officer Survey Results, September 2026](https://www.federalreserve.gov/data/sfos/files/senior-financial-officer-survey-202609.pdf)。摘要要点：向 100 家银行发放、本摘要计入 **91** 家回复（国内银行 56、外国银行组织 35）。超过一半同时回答了 3 月调查的受访者称，其最低舒适准备金水平（LCLOR）没有变化；有变化的受访者中，上升与下降大致各半。约四分之三表示希望在 LCLOR 之上再持有额外准备金，其中多数称该额外数量相对 3 月调查没有变化。过去几个月，超过一半曾采取行动以维持准备金。在决定合意准备金水平的因素中，相对多数把满足内部流动性压力指标列为最重要约束。在假设的利率情景下，若 SOFR 平均比 IORB 高 5 个基点，近一半受访者预期本行准备金会从当前水平下降；利差再扩大时，预期下降的受访者更多。对未来 12 个月资产负债表规模、存款和合意准备金的主观概率，平均最集中在「持平或温和增长」。约 45% 称本行是联邦基金市场的活跃借款人，一半称是回购市场的活跃现金借款人，两边最常被列为限制因素的都是价格。这是关于准备金管理的例行技术调查，**不是**货币政策声明、利率决议或 CPI / PPI / NFP。**只记不抬。**
3. **本窗无新的理事会/主席政策立场级讲稿，也无新的货币政策声明**：11/20 其余探测页（Powell / Williams / Warsh / Jefferson / Kashkari / Barr / Bowman / Cook / Hammack / Musalem / Schmid 的 `…20261120a/b`）均为 **404**。货币政策稿 `monetary20261120a.htm` / `b` 仍 **404**。Fed press_monetary / speeches RSS 本窗 **0** 条新条目。11 月日历仍列今日 **14:15 ET** 理事 Barr 在 FinRegLab 2026 AI Symposium 的人工智能讨论；`barr20261120a/b` 本档仍 **404**，**尚未到点，不预判**。
4. **联储理事 Waller 开场致辞（续，只记不抬）**：官网稿 `waller20261120a.htm` 本档仍为 **200**，讲稿 RSS `pubDate` 仍是 **08:25 ET**，早于本窗起点。盘前已核全文并只记不抬，第一档已标续。本档无新文本，**续、不重抬**。`waller20261120b.htm` 仍 **404**。
5. **已 SHORT 或已处理的宏观（续）**：BIS 临时最终规则 RIN 0694-AK50（11/19 盘前 SHORT）；杰斐逊 11/19 讲稿（11/19 第一档 SHORT）；巴尔 11/18 讲稿（第五档 SHORT）；10 月 27–28 日 FOMC 纪要（11/18 第六档 SHORT）；NVDA 8-K CEO 更迭、十月 PPI/CPI/NFP、初请失业金、费城联储、十月 LEI（11/19 第二档只记不抬）、FinCEN 拟议规则、联储例行执法处分、白宫三边声明等，一律标续。GDPNow / 纽约联储 Nowcast 本窗未见新的可引用打印点。
6. **11/20 联邦公报例行文件（续，只记不抬）**：API 当日刊登条目仍为人事管理、信息征集等例行文件，**不是**加息/纪要/CPI/PPI 或新的出口管制类宏观规则生效，第一档已只记不抬，**续**。
7. **白宫 / 财政部 / 其他媒体地缘**：白宫简报室本档未见 11/20 新帖。财政部新闻稿未见 11/20 新的宏观数据打印。Finnhub general 本窗 3 条（约 10:17 ET 通用汽车前任首席执行官谈继任；约 10:12 ET Reuters「沙特牵头力量打击也门港口、胡塞警告航空公司远离沙特」；约 10:09 ET 比特币随股市下跌），均为媒体稿，**不是**美国政府或联储官方打印，**不抬**。
8. **期指 / 现货 / 波动 / 利率 / 油价**（Yahoo；相对周四收盘）：约 10:36 ET，标普 500 `^GSPC` 约 **7119.22（−0.79%）**，纳指 `^IXIC` 约 **23424.36（−1.90%）**，道指 `^DJI` 约 **49276.83（+0.37%）**。期货约 10:26 ET：`ES=F` 约 **7129.00（−0.95%）**，`NQ=F` 约 **26000.00（−2.26%）**，`YM=F` 约 **49287（+0.22%）**。VIX 约 **29.04（+2.11%，10:21 ET）**。WTI `CL=F` 约 **$81.33（−1.35%）**，Brent `BZ=F` 约 **$87.98（−1.63%）**。10 年期美债收益率 `^TNX` 约 **4.964%（−1.74%，10:21 ET）**。COMEX 黄金 `GC=F` 约 **3532.00（−4.16%，10:26 ET）**，只作样本。CNBC 约 10:29 ET 等头条多为 Anthropic 次日交易、纳指走弱而道指反弹；价量与媒体标题单独不够另抬。
9. **Anthropic 上市次日（媒体，续，只记不抬）**：CNBC 等继续报道开盘后股价回落、承销商超额配售等。不是持仓发行人 8-K，也不是政府宏观打印；盘前与第一档已记，**续、不抬**。

---

## 2. 公司（并集命中）

### 持仓

1. **【持仓】INTC** · 本窗 **无 8-K、无新闻室新的官方稿**。intel.com 新闻室 HTTP 200，可见日期最晚仍为 **November 19, 2026**（已在前档记入）= **续**；`newsroom.intel.com` 与 releases URL 本档 **403**。Finnhub 持仓窗内 **0** 条。Yahoo / Google News 本窗有第三方稿（约 09:50–09:52 ET：芯片股走弱、以及「英伟达减持英特尔后 SpaceX 成为其最大持股」一类市场评论），不是本窗新闻室稿或 8-K，**不抬 material_new**。Yahoo 约 10:36 ET 报 **$54.22（−2.69%）**，日内高/低约 56.48 / 53.48；Finnhub 约 10:38 ET 报 53.82 / 前收 55.72（−3.41%）。价量 alone 不够抬。
2. **【持仓】SPCX** · 本窗 **无 8-K**。`spacex.com/updates` HTTP 200 但正文过短，无可引用新官方更新。Finnhub 持仓窗内 **0** 条。Yahoo / CNBC / Benzinga 本窗续有贷款方与芯片债务、Cursor 子公司、与特斯拉并购洽谈等媒体稿，均不是本窗官网硬声明；已报的超算投资 / Starshield / 贷款方评论 = **续**。Yahoo 约 10:36 ET 报 **$129.29（−6.61%）**，日内高/低约 133.84 / 128.68；Finnhub 约 10:38 ET 报 129.19 / 前收 138.43（−6.67%）。价量 alone 不够抬。
3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。诺基亚新闻室 / 新闻稿页 HTTP 200，可见条目日期最晚为 **18 November 2026**，**未见 11/20 新官方稿**。Yahoo 约 10:36 ET 报 **$7.09（−5.53%）**，日内高/低约 7.32 / 7.06；Finnhub 约 10:38 ET 报 7.07 / 前收 7.50（−5.73%）。价量 alone 不够抬。
4. **【持仓】IBKR** · Finnhub 本窗 0 条，本窗无新申报。IR 页 HTTP 200，可见日期为 October 15 / November 2, 2026，无 11/20 新稿；press URL 是站点 404 页。Google News 约 10:14 ET 有「Interactive Brokers makes Anthropic available」第三方标题，IR 页未见对应 11/20 官方稿，**不写成发行人官方硬声明，不抬**。Yahoo 约 10:36 ET 报 **$73.45（−2.91%）**，日内高/低约 75.37 / 73.10；Finnhub 约 10:38 ET 报 73.12 / 前收 75.65（−3.34%）。价量 alone 不够抬。

#### 选股 / 关注命中（摘要）

- **Anthropic / AI 板块媒体**：大量挂在 NVDA / AMD / MU / META / SPCX / INTC 等第三方索引下，属市场与板块稿，不是持仓发行人官方声明。芯片股开盘后继续走弱（如 NVDA Yahoo 约 138.01、−5.46%；MU 约 621.03、−10.05%；AMD 约 446.94、−8.64%），价量不另抬。
- 关注列表本档可读，watch=NOK，无超出持仓的新关注代码。

### SEC EDGAR（11/20 约 09:43 ET – 约 10:38 ET；检索上沿用至 10:45 ET，实际命中均在 10:35 ET 或更早）

读取 **67/67**，本窗命中 **9**，**持仓新申报 0**。全部为选股侧例行 JPM **424B2** 九份（受理约 10:04–10:35 ET，定价补充 / 初步定价补充）。无 8-K / 6-K / 10-Q / 新的持仓申报。

### 行情样本（Yahoo chart，约 10:36 ET；期货/油价约 10:26 ET；VIX / TNX 约 10:21 ET；相对周四收盘。Finnhub 持仓报价约 10:38 ET：IBKR 73.12、INTC 53.82、NOK 7.07、SPCX 129.19，与 Yahoo 最后一笔略有差异）

| 代码 | Yahoo | 涨跌 | 日内高/低 |
| --- | ---: | ---: | --- |
| IBKR | 73.45 | −2.91% | 75.37 / 73.10 |
| INTC | 54.22 | −2.69% | 56.48 / 53.48 |
| NOK | 7.09 | −5.53% | 7.32 / 7.06 |
| SPCX | 129.29 | −6.61% | 133.84 / 128.68 |
| NVDA | 138.01 | −5.46% | 143.73 / 137.41 |
| ^GSPC | 7119.22 | −0.79% | 7198.67 / 7102.36 |
| ^IXIC | 23424.36 | −1.90% | 23837.76 / 23358.05 |
| ^DJI | 49276.83 | +0.37% | 49594.90 / 49025.79 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 0 条；INTC 新闻室最晚仍为 11/19；SPCX updates 正文过短，贷款方/芯片债务/并购洽谈仍为媒体续报；NOK / IBKR 无 11/20 官方稿；价量单独不够抬。）
- `major_macro` = **false**（本窗官方新打印是密歇根大学 11 月消费者情绪终值，以及联储 9 月高级财务官调查；前者是大学民间调查终值，后者是准备金管理技术调查，均**不是** CPI / PPI / NFP 或 FOMC / 理事会政策立场级讲稿，按 11/19 第二档 LEI、日前请与费城联储的口径**只记不抬**；无新的理事会/主席政策讲稿或货币政策声明；Waller 开场致辞续；BIS IFR、杰斐逊 / 巴尔讲稿与 FOMC 纪要已 SHORT 标续；Anthropic/股指/VIX/油价为媒体+价量，不够抬；Barr 14:15 ET 讨论尚未公布，不预判。）
- 推送：**SILENT**（不向峰哥短推「无变化」）。本档部分降级原因见数据源状态（Gateway 未连、持仓快照、Mac mini 离线、Finnhub 公司新闻本窗无索引条目、部分官网 403、CNBC 11/20 live 页 404、Yahoo BRK.B 404、SpaceX updates 正文过短、IBKR press 为站点 404 页、Google News Fed 检索 503）。

---

生成：2026-11-20 23:4x HKT · #134 盘中新闻（定时·第二档·部分降级·MacBook在线但Gateway未连、Mac mini离线·持仓快照·关注可读·Finnhub 67/67·EDGAR 67/67·SILENT·密歇根大学 11 月情绪终值与联储 SFOS 官方已核只记不抬） · 只读

只报事实，不构成买卖建议。

# 盘中新闻 · 2026-11-20（#134 · 模式：盘中定时 · 第一档 · 部分降级 · SILENT）

数据时间（美东）：**2026-11-20 约 08:38 ET – 约 09:43 ET**（港时约 **21:38 – 22:43 HKT**；本档触发 **2026-11-20T14:37:20.085Z ≈ 09:37:20 ET / 22:37:20 HKT**，较 :34 目标约 **晚 3 分 20 秒**；与 OBS-036 同类，**仍是盘中第一档，timing exact / lateMinutes 约 3，勿改 cron**；**周五盘中第一档**，含 09:30 ET 开盘后约 13 分钟；**美东冬令时 EST=UTC−5**。上档盘前已覆盖 11/19 约 16:20 – 11/20 约 08:38 ET，那段已报项本档标「续」，勿再抬。窗止以本档实际取样为准：Yahoo 个股/股指约 **09:42 ET**，官方页约 **09:42 ET**，Finnhub 报价约 **09:43:48 ET**。）
行情状态：文中价位、涨跌幅为 Yahoo Finance 公开页 / Finnhub quote 口径，**非** Gateway 持仓估值。个股与股指 Yahoo chart 取样约 **09:42 ET**（相对周四收盘）；股指期货与油价约 **09:32 ET**，VIX 约 **09:25 ET**、10 年期约 **09:27 ET**；Finnhub 持仓报价约 **09:43:48 ET** 作交叉核对。本窗含开盘价量，**价量单独不够抬**。SNDK 本档 Yahoo 约 **86.10（−8.79%）**，相对周四收盘计算，**不是**盘前档出现过的「相对收盘约 −88%」异常序列，仍只作样本、不另抬。
上次运行：`premarket_news` = 2026-11-20T13:38:56.715Z（11/20 盘前，**SILENT** · Waller 开场致辞只记不抬，**本窗起点**）；`intraday_news` = 11/19 第六档 ~14:35 ET（**SILENT**）；11/19 第一档 **SHORT**（杰斐逊讲稿）；`intraday_range` = 2026-11-20 05:00 HKT 收盘后区间（ok_degraded，基于 11/19 周四收盘、供 11/20 周五，**SILENT**）

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`，约 22:41 HKT `ListMachines`）：合天引擎 **8787** 在听（Python PID 2692），`/tmp/asst_get.py` HMAC 可读；IB Gateway **4001 未在听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`/assistant/v1/positions=[]`。**不能把空持仓当成已清仓**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。
- 关注列表 ✅ **可读**（本档 MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。
- 选股：64 只，与 MacBook `/Users/yongqian/ibkr-engine/config/stock_picks.json` 及上档盘前 / 05:00 区间种子一致（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- Finnhub ✅（本档从 MacBook 钥匙串 `ibkr-engine.finnhub-api-key` 在该机前台拉取；密钥只写该机 `/tmp` 并在拉取后删除，**未写入工作目录/仓库**）：company-news **67/67**、fail 0、calls **81**（67 只 + general 1 + 持仓/对照报价 13，无 429 补拉）；本窗命中 **25**；持仓窗内 **3**（INTC 1 / SPCX 2 / NOK 0 / IBKR 0；**genuine 发行人官方稿 0**，均为第三方 ChartMill / Yahoo 或板块误挂）；general **1**。源站公司新闻索引最晚约 **08:55 ET**，general 最晚约 **09:06 ET**，开盘后稍晚的 CNBC / 官网条目改由 RSS、新闻室与官方页补记。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **9**，**持仓新申报 0**；全部为选股侧例行 JPM **424B2**（约 09:11–09:40 ET，定价补充 / 初步定价补充），见下。
- 补充：CNBC / Fed RSS（press_all / press_monetary / speeches 本窗无新条目；Waller 开场致辞 RSS 为 08:25 ET，落在本窗起点之前，已由盘前档记录）；Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS、联邦公报 API、持仓官网新闻室。`spacex.com/updates` HTTP **200** 但正文过短，无可引用新更新；`newsroom.intel.com` 与英特尔 releases URL **403**（intel.com 新闻室 200，未见 11/20 新稿）；IBKR press URL HTTP 200 但正文是站点 **404** 页；商务部新闻/新闻稿 **403**；特斯拉 IR **403**；BLS 日程页、BIS press、Conference Board 领先指标页、CNBC 11/20 live / 日页 URL **404**。Exa 本档未用。

股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表可读，watch=NOK）。

---

## 1. 宏观

1. **联储理事 Waller 开场致辞（续，只记不抬）**：官网稿 `waller20261120a.htm` 本档仍为 **200**，讲稿 RSS `pubDate` 仍是 **08:25 ET**，早于本窗起点（约 08:38 ET）。盘前档已核全文，属于 College Fed Challenge 决赛开场欢迎辞，不含新的利率或经济判断，当时已只记不抬。本档无新文本，**续、不重抬**。`waller20261120b.htm` 仍 **404**。
2. **本窗无新的理事会/主席政策立场级讲稿，也无新的货币政策声明**：11/20 其余探测页（Powell / Williams / Warsh / Jefferson / Kashkari / Barr / Bowman / Cook / Hammack / Musalem / Schmid 的 `…20261120a/b`）均为 **404**。货币政策稿 `monetary20261120a.htm` / `b` 仍 **404**。Fed press_all / press_monetary / speeches RSS 本窗 **0** 条新条目。11 月日历仍列今日 **08:25 ET** Waller 开场致辞，以及 **14:15 ET** 理事 Barr 在 FinRegLab 2026 AI Symposium 的人工智能讨论；后一项讲稿页 `barr20261120a/b` 本档仍 **404**，**尚未到点，不预判**。
3. **密歇根大学 11 月消费者情绪终值（尚未公布，不预判）**：官网仍展示 **11 月初步值**（情绪指数 51.0 等），并写明下次发布为 **Friday, November 20, 2026 … Final November data at 10am ET**。本窗止于约 09:43 ET，**未到点，不写成已公布**。
4. **已 SHORT 或已处理的宏观（续）**：BIS 临时最终规则 RIN 0694-AK50（11/19 盘前 SHORT，联邦公报 API 本档仍是 11/19 那条）；杰斐逊 11/19 讲稿（11/19 第一档 SHORT）；巴尔 11/18 讲稿（第五档 SHORT）；10 月 27–28 日 FOMC 纪要（11/18 第六档 SHORT）；NVDA 8-K CEO 更迭、十月 PPI/CPI/NFP、初请失业金、费城联储、十月 LEI、FinCEN 拟议规则、联储例行执法处分等，一律标续。GDPNow 页仍为既有口径，未见本窗新的可引用打印点；纽约联储 Nowcast 亦未见新点。
5. **11/20 联邦公报例行文件（只记不抬）**：API 记有当日刊登条目（本档取样首页 20 条均为人事管理、海洋哺乳动物、信息征集、希腊文物进口限制延期、HAVANA Act 实施、FTC 提早终止等待期等）。**不是**加息/纪要/CPI/PPI 或新的出口管制类宏观规则生效，**只记不抬**。BIS 新闻页可见「as of November 20, 2026」将部分消音器出口改由 EAR 管辖的既有表述，以及 11/16 远程访问规则宣布（已由 11/19 联邦公报 SHORT 覆盖）= **续**。
6. **白宫 / 财政部**：白宫简报室本档未见 11/20 新帖（可见时间戳最晚约 11/19）；CNBC 约 09:15 ET「White House replaces cyber director…」为媒体标题，官方页本窗未核到对应新稿，**不写成已公布的官方打印，不抬**。财政部新闻稿未见 11/20 新条（可见 11/19 制裁等，为盘前窗外或已报口径，**续**）。劳工部 / 普查局新闻页未见 11/20 新的宏观数据打印。
7. **期指 / 现货 / 波动 / 利率 / 油价**（Yahoo；相对周四收盘）：开盘后约 09:42 ET，标普 500 `^GSPC` 约 **7142.43（−0.47%）**，纳指 `^IXIC` 约 **23559.02（−1.34%）**，道指 `^DJI` 约 **49352.45（+0.52%）**。期货约 09:32 ET：`ES=F` 约 **7156.75（−0.56%）**，`NQ=F` 约 **26209.25（−1.47%）**，`YM=F` 约 **49236（+0.11%）**。VIX 约 **29.46（+3.59%，09:25 ET）**。WTI `CL=F` 约 **$81.86（−0.70%）**，Brent `BZ=F` 约 **$88.64（−0.89%）**。10 年期美债收益率 `^TNX` 约 **4.986%（−1.31%，09:27 ET）**。CNBC / 媒体头条多为 Anthropic 次日交易、开盘涨跌互见与分析师评论；价量与媒体标题单独不够另抬。
8. **Anthropic 上市次日（媒体，只记不抬）**：CNBC 等报道开盘后股价回落、承销商行使超额配售等。这是市场与媒体数字，不是持仓发行人 8-K，也不是政府宏观打印；盘前已记相关媒体与期指/VIX，本窗为开盘后续报，**续、不抬**。

---

## 2. 公司（并集命中）

### 持仓

1. **【持仓】INTC** · 本窗 **无 8-K、无新闻室新的官方稿**。intel.com 新闻室 HTTP 200，可见日期最晚为 **November 19, 2026**（AI PC security / 量子科普 / Azure 合作等已在前档记入）= **续**；`newsroom.intel.com` 与 releases URL 本档 **403**。Finnhub 持仓窗内 1 条：约 08:52 ET ChartMill《Stock Market Today: Anthropic Soars…》，为市场综述误挂，**genuine 0**。Google News 约 09:37 ET 仍有「18A first outside customer」媒体转述，盘前已记，不是本窗新闻室稿或 8-K，**续、不抬 material_new**。Yahoo 约 09:42 ET 报 **$53.87（−3.32%）**，日内高/低约 54.48 / 53.48；Finnhub 约 09:43:48 ET 报 54.38 / 前收 55.72（−2.40%）。价量 alone 不够抬。
2. **【持仓】SPCX** · 本窗 **无 8-K**。`spacex.com/updates` HTTP 200 但正文过短，无可引用新官方更新。Finnhub 持仓窗内 2 条（约 08:54 ET Yahoo 以 SpaceX / Facebook IPO 对照 Anthropic；约 08:43 ET Cathie Wood / Anthropic 评论），均为第三方或误挂，**genuine 0**。Yahoo / CNBC 另有贷款方与芯片、Cursor 子公司、卡梅伦县税收等媒体稿，均不是本窗官网硬声明；已报的超算投资 / Starshield 等 = **续**。Yahoo 约 09:42 ET 报 **$131.19（−5.23%）**，日内高/低约 132.69 / 129.52；Finnhub 约 09:43:48 ET 报 131.55 / 前收 138.43（−4.97%）。价量 alone 不够抬。
3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。诺基亚新闻室 HTTP 200，可见条目日期为 16 November / 12 November 2026 等，**未见 11/20 新官方稿**。Yahoo 约 09:42 ET 报 **$7.14（−4.93%）**，日内高/低约 7.28 / 7.14；Finnhub 约 09:43:48 ET 报 7.18 / 前收 7.50（−4.27%）。价量 alone 不够抬。
4. **【持仓】IBKR** · Finnhub 本窗 0 条，本窗无新申报。IR 页 HTTP 200，可见日期为 October 15 / November 2, 2026，无 11/20 新稿；press URL 是站点 404 页。Yahoo 约 09:42 ET 报 **$74.50（−1.52%）**，日内高/低约 74.77 / 73.72；Finnhub 约 09:43:48 ET 报 74.53 / 前收 75.65（−1.48%）。价量 alone 不够抬。

#### 选股 / 关注命中（摘要）

- **Anthropic / AI 板块媒体**：大量挂在 NVDA / AMD / MU / META / SPCX / INTC 等第三方索引下，属市场与板块稿，不是持仓发行人官方声明。芯片股开盘后普遍走弱（如 NVDA Yahoo 约 139.23、−4.62%；MU 约 636.96、−7.75%），价量不另抬。
- **INTC 18A 客户媒体转述（续）**：见持仓第 1 条。
- 关注列表本档可读，watch=NOK，无超出持仓的新关注代码。

### SEC EDGAR（11/20 约 08:38 ET – 约 09:43 ET；检索上沿用至 09:55 ET，实际命中均在 09:40 ET 或更早）

读取 **67/67**，本窗命中 **9**，**持仓新申报 0**。全部为选股侧例行 JPM **424B2** 九份（受理约 09:11–09:40 ET，定价补充 / 初步定价补充）。无 8-K / 6-K / 10-Q / 新的持仓申报。

### 行情样本（Yahoo chart，约 09:42 ET；期货/油价约 09:32 ET；VIX 约 09:25 ET；TNX 约 09:27 ET；相对周四收盘。Finnhub 持仓报价约 09:43:48 ET：IBKR 74.53、INTC 54.38、NOK 7.18、SPCX 131.55，与 Yahoo 最后一笔略有差异）

| 代码 | Yahoo | 涨跌 | 日内高/低 |
| --- | ---: | ---: | --- |
| IBKR | 74.50 | −1.52% | 74.77 / 73.72 |
| INTC | 53.87 | −3.32% | 54.48 / 53.48 |
| NOK | 7.14 | −4.93% | 7.28 / 7.14 |
| SPCX | 131.19 | −5.23% | 132.69 / 129.52 |
| NVDA | 139.23 | −4.62% | 143.73 / 139.05 |
| ^GSPC | 7142.43 | −0.47% | 7156.23 / 7133.55 |
| ^IXIC | 23559.02 | −1.34% | 23629.60 / 23516.45 |
| ^DJI | 49352.45 | +0.52% | 49358.63 / 49025.79 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 3 条均为第三方媒体，genuine 0；INTC 18A 客户仍为前档已记的会议讲话媒体转述；SPCX / NOK / IBKR 无新官方稿；价量单独不够抬。）
- `major_macro` = **false**（本窗无新的官方宏观打印，亦无理事会/主席新挂出的政策立场级讲稿；Waller 开场致辞已在盘前只记不抬，RSS 时间还早于本窗起点 → 续；BIS IFR、杰斐逊 / 巴尔讲稿与 FOMC 纪要已 SHORT 标续；11/20 联邦公报例行文件与 Anthropic/股指/VIX 价量不够抬；密歇根大学情绪终值约 10:00 ET 与 Barr 14:15 ET 讨论尚未公布，不预判。）
- 推送：**SILENT**（不向峰哥短推「无变化」）。本档部分降级原因见数据源状态（Gateway 未连、持仓快照、Mac mini 离线、Finnhub 公司新闻索引约停在 08:55 ET、部分官网 403、CNBC 11/20 live 页 404、Yahoo BRK.B 404、SpaceX updates 正文过短、IBKR press 为站点 404 页）。

---

生成：2026-11-20 22:5x HKT · #134 盘中新闻第一档（定时·部分降级·MacBook在线但Gateway未连、Mac mini离线·持仓快照·关注可读·Finnhub 67/67·EDGAR 67/67·SILENT） · 只读

只报事实，不构成买卖建议。
