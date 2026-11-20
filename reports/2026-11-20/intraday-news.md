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
