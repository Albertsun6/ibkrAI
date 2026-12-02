# 盘中新闻（持仓+选股+关注）· 2026-12-02 周三第一档（常规完整交易日）

> 降级说明：ListMachines 约 22:43 HKT 再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连**。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（`/tmp/finnhub_key.txt` 不存在；三台离线，未从钥匙串恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）符号 **78/78**。本档已开盘，持仓与主要指数均有 **周三 RTH 1 分钟成交**（主采集最后棒约 **09:44 ET**），**不能把周二收盘、周二盘后 last 或盘前 1 分钟价写成现价**。Yahoo `regularMarketOpen` 本档为空，不强行编造开盘价；盘前最后 1 分钟棒约 09:29 ET 只作对照。EDGAR **67/67**，命中 18（JPM 例行 424B2/FWP/424B3 共 17，AES 25-NSE 1），持仓 0。官方页主脚本加补抓与关键页再核合计 **200×98、403×10、404×37、500×2、000×1、503×1、400×1、505×1**。SpaceX 官方 PDF Last-Modified 仍为 **2026-11-25 19:15:25 GMT**；`spacex.com/updates` 本档 200 但可见正文几乎为空；IR 详情/列表软 404。newsroom.intel.com 403；intel.com 新闻稿列表 200，最新可见仍为 11/23。Nokia 新闻室/列表 404，已报官网稿 200。IBKR IR 主页 200（可见 12/01 月度指标），press-releases.php 软 404，about 新闻页 Access Denied。MBA.org 本档 403，不能把媒体或空的 PR Newswire 列表壳当成已核官方印发。ISM 服务业日历页 400、部分页像验证码/空壳，不以媒体猜测日期。EIA 每周石油库存官网页日期栏由脚本填充、历史下拉仍止于 11/25，标准印发时刻为 10:30 a.m. ET，**本窗结束时尚未到点，不当作已印发**。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 第一档；timing exact / lateMinutes 0）· 运行时刻 2026-12-02 22:43–22:50 HKT / 09:43–09:50 ET
触发：2026-12-02T14:40:55.801Z ≈ 09:40:55 ET / 22:40:55 HKT，较 :34 约晚 **6 分 55 秒**（late_seconds=415），仍属盘中第一档（约 22–23 点 :34 HKT），**OBS-036 / SUG-021 勿改 cron**。
窗口：12/02 约 **08:35/08:50 ET → 约 09:44/09:46 ET**（盘前档窗口止于约 08:35/脚本截止 08:50 ET；本档触发 09:40:55 ET，行情主采集约 09:44 ET，官方主脚本收工约 09:46 ET / 22:46:28 HKT，EDGAR/RSS 脚本截止 10:00 ET；已报事项标续，不重抬）。12/02 为**完整常规交易日**，09:30 ET 已开市。

行情口径：**2026-12-02 周三为完整常规交易日，不是休市，也不是提前收盘日**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 确认 **Thursday, November 26, 2026** 感恩节休市；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘；下一档提前收盘为 **Thursday, December 24, 2026**，圣诞节 **Friday, December 25** 休市；**未见 12/02 假期或提前收盘**。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同列 Thanksgiving Day November 26 Closed，Early Close November 27 **1:00 p.m.**，下一档 Early Close 为 December 24、Christmas Day December 25 Closed。盘前档已报周二收：IBKR **76.00**、INTC **62.54**、NOK **8.145**、SPCX **137.50**；以及周三盘前 1 分钟约 08:40 ET：IBKR **76.05**、INTC **60.745**、NOK **7.9599**、SPCX **136.3984**。本档另见开盘前最后 1 分钟棒约 **09:29 ET**：IBKR **74.86**、INTC **60.85**、NOK **7.96**、SPCX **135.2953**。**本档现价用周三 RTH 成交**（Yahoo 1 分钟 includePrePost / regularMarket，约 **09:44 ET**），不是周二收盘，也不是盘前价：IBKR **75.99（Yahoo chg −0.01%，prev 76.00）**，相对 08:40 ET 盘前约 **−0.08%**，区间 74.42–76.28，成交量 294,979；INTC **59.912（−4.20%）**，相对 08:40 ET 盘前约 **−1.37%**，区间 59.49–61.74，成交量 13,044,205；NOK **7.99（−1.90%，Yahoo prev 8.145）**，相对 08:40 ET 盘前约 **+0.38%**，区间 7.942–8.02，成交量 6,246,197；SPCX **137.29（−0.15%）**，相对 08:40 ET 盘前约 **+0.65%**，区间 135.275–137.32，成交量 6,076,955。指数现价约 09:44 ET：道指 **51233.90 / 最后棒 51235.42（+0.59%，prev 50935.33）**，标普 500 **7398.70 / 最后棒 7399.25（−0.07%，prev 7404.20）**，纳斯达克综指 **24625.16（−0.71%，prev 24800.05）**，均为本档 RTH 棒，不是周二收盘。股指期货最后 1 分钟棒约 **09:35 ET**：YM=F **51199（+0.43%）**，ES=F **7405.75（−0.13%）**，NQ=F **27386.75（−0.64%）**。十年期美债收益率约 **09:29 ET** 报 **5.078%**（相对 prev 5.054 约 +0.47%），本档主采集未见 09:30 后的 1 分钟棒，不以更晚时刻编造。WTI **87.55 / 最后棒 87.64（+1.32%）**，约 09:35 ET，区间 86.03–87.99。布伦特最后棒约 09:35 ET **93.31（相对 prev 92.18 约 +1.14%）**；Yahoo 当日高低 96.55 / 94.45 与最后成交不一致，高低不作可靠区间。VIX 约 **09:25 ET** 报 **19.47**（相对 prev 19.26 约 **+1.09%**），主采集未见开盘后 1 分钟棒。黄金期货约 09:35 ET **3677.0（+1.36%）**。开盘价量、期货、VIX、油价与金价为普通波动，**不够抬**（INTC 约 −4.2% 同样不够单独抬事件）。区间分析可按既有口径手动重跑，本档只做盘中新闻。

上一档：`reports/2026-12-02/premarket-news.md` 盘前新闻 **SHORT**（ADP 11 月全国就业报告官方印发；报告 commit 6c94ef0；state body b1dab9f；tip body 4248d67；tip 085e33d；tip record aec4b91；窗 12/01 约 17:00–12/02 约 08:35/08:50 ET）。同日 `reports/2026-12-02/intraday-range.md` 收盘后区间（基于 12/01 周二常规收盘·供 12/02 周三，**SILENT**；报告 commit 1fa09a9）。上一档盘中新闻为 12/01 第六档（**SILENT**，报告 commit eff3c59）。已 SHORT 且本窗无新节点的事项：今天盘前 ADP 11 月全国就业报告；昨天 ISM 制造业 PMI 55.4 与 S&P 全球美国制造业 PMI 53.8；GDPNow 3.1%（Updated Dec 01，Next Dec 08）；JOLTS 十月职位空缺（官方印发 12/01 10:00 ET，不在本窗）；11/25 SpaceX IR Trump Account 与 FCC DA-26-1273。本窗已报事项标续，无新的抬升节点。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---:|---|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 `stock_picks.json` 副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148…`）；本档未现场复核；mini 35 只用 | 降级·本地副本 | 64 | 见 universe.json |
| 关注 | 三台离线，本档未能读取；不以 11/25 05:20 HKT 缓存当作本档已读 | 暂不可用 | 0 | — |
| 去重后 | 持仓 ∪ 选股（重叠 SPCX） | 67 | 67 | uni67.txt |

## 1. 宏观（本窗；官方节点优先）

- **【续】ADP 全国就业报告（今天盘前已 SHORT，本档不再短推）：** 官方新闻稿 [ADP National Employment Report: Private-Sector Employment Increased by 76,000 Jobs in November](https://mediacenter.adp.com/2026-12-02-ADP-National-Employment-Report-Private-Sector-Employment-Increased-by-76,000-Jobs-in-November) 本档再核 HTTP 200，页面注释仍为 `ITEMDATE: 2026-12-02 08:15:00 EST`，私营部门 11 月 +76,000，10 月由 86,000 下修至 67,000，基本薪酬同比 +3.3%、总薪酬同比 +4.8%，下期 2027-01-06 08:15 ET。印发时点在本窗开始之前。这不是劳工统计局非农，也不是联储利率决议。CNBC RSS 约 08:53 ET 仍见同一转述，不构成新的官方节点。
- **【续】GDPNow 3.1%：** 亚特兰大联储官网仍为 **3.1%** Fourth-Quarter GDPNow Estimate for 2026:Q4，**Updated: December 01, 2026**，**Next update: December 08, 2026**。幻灯片 Last-Modified 仍 **2026-12-01 15:55:09 GMT**，模型表仍 **2026-12-01 16:13:58 GMT**。已在此前短推，本档标续。
- **【续】ISM 制造业 PMI 11 月 55.4、S&P 全球美国制造业 PMI 11 月 53.8：** 昨天已 SHORT。S&P Global PMI 官方发布页本档可见 12/02 07:00 UTC 仅为罗马尼亚制造业 PMI；美国制造业 PMI 仍为 12/01 14:45 UTC 那一档。ISM 服务业目录/日历本档 404 或 400，部分页像验证码或空壳，**不能把媒体转述当成已核官方印发**，也不猜测服务业 PMI 日期。
- **【续】JOLTS 十月职位空缺：** 官方印发为 12/01 10:00 ET，不在本窗。BLS 官方日历再核：12/01 为 JOLTS（10:00 AM ET）。
- **本窗未见新的已核官方宏观印发。** 劳工统计局官方 12 月日历（Last Modified Date: November 09, 2026）写明 **12/02 10:00 AM ET** 为 County Employment and Wages（2026 年第二季度）与 Metropolitan Area Employment and Unemployment（2026 年 10 月）；**11 月就业形势（非农）为 12/04 08:30 AM ET**。EIA 每周石油库存（Weekly Petroleum Status Report）官网写明 Released at **10:30 a.m.**；本档打开的 WPSR 页「Release Date / Next Release Date」由脚本填充、历史下拉仍止于 **November 25, 2026**，`ir.eia.gov` 摘要 PDF 本档 403，**不能把 10:30 常规时刻提前当成已印发**，留给后续档。普查官网日程未见本窗新印发（建筑开支下一档可见为 2027-01-04）；BEA 官网日程下一档为 **12/08 08:30 ET** 货物与服务贸易（2026 年 10 月）。MBA 每周抵押贷款申请通常周三较早印发，但 MBA.org 本档 403，PR Newswire 列表页为脚本壳、未见可引用的 12/02 官方稿，不能核为官方印发；即便其常见时点约 07:00 ET，也落在本窗开始之前。财政部新闻列表可见 `100 Days of Operation Economic Outcast`，时间标记 `2026-12-02T11:00:00Z`（约 06:00 ET），属本窗之前的外交/制裁类新闻稿，不是美国宏观数据印发，只记不抬。联邦公报 publication_date=2026-12-02 第一页为感恩节公告、叙利亚武器资格与人口贩运相关总统文件及例行 Notice，不是利率决议或宏观数据印发；Public Inspection 带 `[is]` 的 12/02 路径仍 500；`available_on=2026-12-02` 现为 116 条、条目日期多为 12/03，只记不抬。Fed RSS 本窗 0 条；12/02 货币政策/其他/执法/银行监管新闻稿探测均为 404。这不是联储利率决议。
- 市场媒体（Buffett 悼念、英伟达国会问询、路透利率调查等）只作线索，无对应官方宏观印发，不够抬。开盘价量不够抬。

## 2. 持仓（本窗；硬事件优先）

- **EDGAR：** 窗口 08:35–10:00 ET（受理时间转到 ET），持仓 IBKR / INTC / NOK / SPCX **0** 条新申报。`material_new_holding_event` = false。
- **IBKR：** IR 主页本档 200，可见 Monthly Brokerage Metrics **December 1, 2026**（11 月指标，已在此前记录，标续）；12/8 高盛预告标续。press-releases.php 软 404，about 新闻页 Access Denied，不把打不开当成新稿或撤稿。
- **INTC：** intel.com 新闻稿列表 200，最新可见仍为 **Nov 23, 2026**「Participate in Upcoming Investor Conferences」；newsroom.intel.com 403，`/news-and-events/newsroom` 404。无新官方稿。RTH 约 −4.2% 为价量，不够抬。
- **NOK：** 新闻室与 releases 列表 404。已报 Utility Connect、2027 财务日历、NeysA、AI-RAN 官网稿本档 200，作续。Yahoo/Google 新闻见 Bell/Nokia 5G 通话媒体转述，无本窗新的可引用官网硬声明或 6-K/8-K。
- **SPCX / SpaceX：** IR Trump Account 官方 PDF Last-Modified 仍为 **Wed, 25 Nov 2026 19:15:25 GMT**（HEAD 与 GET 一致），已 SHORT，标续。`spacex.com` / updates 本档 200，可见正文几乎为空；IR 首页 200（订阅表单），详情/新闻列表软 404。FCC DA-26-1273 已 SHORT；本档 headlines 200 仍指向 11 月授权稿，授权说明页 503，不把 503 当成新节点。媒体侧 Tesla/SpaceX 并购、需求评论无新官方节点，只记不抬。
- 期权只挂在标的下，不单独做期权 ATR。本档快照无期权行。

## 3. 选股（摘记，不抬持仓）

- EDGAR 本窗命中 18：JPM **424B2×15、FWP×1、424B3×1**（例行，只记不抬）；AES **25-NSE**（12/02 09:28 ET，选股，通知从交易所除牌/注销类表格，只记不抬持仓）。
- 盘前档已记的 SIG 8-K/10-Q、GFI 6-K、LITE 425、TSLA DEFA14A 不在本窗，不重抬。
- 媒体侧英伟达国会问询、Berkshire/Buffett 悼念等只作背景，无本窗持仓硬事件，不抬。

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明：EDGAR 持仓新申报 0；SpaceX IR Trump Account 与 PDF Last-Modified 未变，已 SHORT，标续；FCC DA-26-1273 无新可引用官方节点，标续；Tesla/SpaceX 并购等媒体续闻只记不抬；NOK 已报官网稿标续；IBKR 11 月指标与 12/8 预告标续；INTC 新闻稿列表最新可见仍为 11/23；RTH 价量不够抬。）
- `major_macro` = **false**（ADP 11 月全国就业报告已在今天盘前 SHORT，ITEMDATE 仍为 08:15:00 EST，本档标续、不再短推；这不是联储利率决议，也不是 BLS 非农。GDPNow 3.1% / Updated Dec 01 / Next Dec 08 已 SHORT，幻灯片与模型表 Last-Modified 未变，标续。ISM 55.4 与 S&P 53.8、JOLTS、PCE/GDP、EIA PMM、FedNow/Reg J 均标续或只记。本窗无新的已核官方宏观印发。BLS 县区工资与都会区就业、EIA 每周石油库存官方日程均在 **10:00 / 10:30 ET**，落在本窗之后，本档不提前当已印发。MBA.org 403，未核到官方稿。财政部制裁类新闻稿时点在本窗之前，不是宏观数据印发。联邦公报 12/02 文件与 PI 为例行/总统文件，不够抬。Fed RSS 本窗 0。开盘价量、期货、VIX、油价与外围媒体不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）
- `wake_parent` = **false**
- 盘中突发若需区间价量分析，可按既有口径手动重跑区间档；本档只做盘中新闻。10:00 / 10:30 ET 的 BLS 县区与都会区就业、EIA 每周石油库存若出现官方新印发，由后续盘中档再核。

---

### 数据源与方法备注

- 触发 2026-12-02T14:40:55.801Z ≈ 09:40:55 ET / 22:40:55 HKT，较 :34 约晚 6 分 55 秒，late_seconds=415，**lateMinutes=0，OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，08:35–10:00 ET 12/02，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 18 条（JPM 例行 17 + AES 25-NSE 1），读取 67/67，缺失 0、错误 0。
- 官方抓取主脚本加补抓与关键页再核合计 200×98、403×10、404×37、500×2、000×1、503×1、400×1、505×1。SpaceX 官方 PDF Last-Modified 未变；GDPNow 资产头 200；ADP 官网稿再核 200。Exa 未用。
- 个股与指数 1 分钟已见 12/02 开盘后成交（约 09:44 ET），不是 IB Gateway 估值；持仓股数为 10/10 快照。周二收盘与盘前 1 分钟仅作对照。Yahoo 78/78。期货/VIX/国债最后棒时点已在正文标明。
- ADP、GDPNow 3.1%、ISM 55.4 与 S&P 53.8、JOLTS、PCE/GDP、FCC DA-26-1273、SpaceX IR Trump Account、IBKR 11 月指标与 12/8 预告、NOK 已报稿、FedNow/Reg J、EIA PMM → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-02 约 22:50 HKT · #134 盘中新闻第一档（定时·部分降级·三台离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·12/02 周三常规完整交易日·SILENT） · 只读
