# 盘中新闻（持仓+选股+关注）· 2026-12-02 周三第六档（常规完整交易日，当日最后一档）

> 降级说明：ListMachines 约 03:36 HKT 开工再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连**。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（`/tmp/finnhub_key.txt` 不存在；三台离线，未从钥匙串或 git 历史恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）符号 **78/78**。本档仍在开盘时段，持仓与主要指数均有 **周三 RTH 1 分钟成交**（主采集最后棒约 **14:37–14:38 ET**），**不能把周二收盘、盘前 1 分钟、或第一至第五档的价写成现价**。EDGAR **67/67**，命中 52（其中约至 13:48 ET 的 22 条为第五档已写或落在其官网收工前后的 JPM 例行稿，标续；本窗 13:50 ET 起新命中 JPM 例行 424B2×28、424B3×1、FWP×1，最晚 14:36 ET），持仓 0，缺失 0、错误 0。官方页主脚本加补抓与额外核页合计 **200×125、404×48、403×14、500×2、503×1、400×1、505×1**（共 192 次）。SpaceX 官方 PDF Last-Modified 仍为 **2026-11-25 19:15:25 GMT**；`spacex.com/updates` 本档 200 但可见正文几乎为空；IR 页 200，未见新的 Trump Account 节点。intel.com 新闻稿列表 200，最新可见仍为 11/23。Nokia 新闻室本档近空/404，已报官网稿标续。IBKR IR 主页 200（12/01 月度指标标续）。MBA.org 本档仍为 Cloudflare 拦截（403）。ISM 服务业日历页仍 400、服务业报告页 404，不以媒体猜测服务业 PMI。BLS 县区工资/都会区就业与 EIA 每周石油库存已在第二档核到官方印发，本档再核数字未变，标续、不升格。AES 私有化交割 8-K 已在第三档详记，本窗无新申报，继续只记选股。白宫许可改革稿已在 **12/01 23:28 ET** 印发（正文为国会通过并送达总统案头，**不是已签署成法**）；本档核到 `dateModified` 14:04 ET，正文仍为送达案头，只记不升格。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 的第六档，亦即当日最后一档；03:34 HKT = 14:34 ET；timing exact / lateMinutes 0）· 运行时刻 2026-12-03 03:36–03:50 HKT / 14:36–14:50 ET
触发：2026-12-02T19:35:58.685Z ≈ 14:35:58 ET / 03:35:58 HKT，较 :34 约晚 **58 秒**（late_seconds=58），仍属盘中第六档，**OBS-036 / SUG-021 勿改 cron**。
窗口：12/02 约 **13:44/13:48 ET → 约 14:37/14:41 ET**（第五档行情约止于 13:44 ET，官网补核约止于 13:48 ET；本档触发 14:35:58 ET，行情主采集约 14:37–14:38 ET，期货约 14:28 ET，VIX/TNX 约 14:23 ET，官方主脚本收工约 14:39 ET / 03:39 HKT，补抓与额外核页约 14:39–14:41 ET / 03:39–03:41 HKT，EDGAR 自 13:26 ET 扫至脚本上限 16:20 ET、本窗新命中最晚 14:36 ET；已写入第五档或落在其收工前后的至约 13:48 ET JPM 例行稿标续，不重抬）。12/02 为**完整常规交易日**，09:30 ET 已开市，16:00 ET 尚未收盘。

行情口径：**2026-12-02 周三为完整常规交易日，不是休市，也不是提前收盘日**。官方日历此前各档已核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 确认 **Thursday, November 26, 2026** 感恩节休市；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘；下一档提前收盘为 **Thursday, December 24, 2026**，圣诞节 **Friday, December 25** 休市；**未见 12/02 假期或提前收盘**。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同口径。盘前档已报周二收：IBKR **76.00**、INTC **62.54**、NOK **8.145**、SPCX **137.50**。第五档约 13:44 ET 对照：IBKR **76.83（+1.09%）**、INTC **61.096（−2.31%）**、NOK **7.975（相对周二收约 −2.09%）**、SPCX **139.26（+1.28%）**。**本档现价用周三 RTH 成交**（Yahoo 1 分钟 includePrePost / regularMarket，约 **14:37–14:38 ET**），不是周二收盘，也不是第一至第五档的价：IBKR **76.985（+1.30%，prev 76.00）**，最后棒约 **14:37 ET**，区间 74.42–77.65，成交量 2,062,452；INTC **61.409（−1.81%）**，最后棒约 **14:37 ET**，区间 58.82–61.74，成交量 63,444,886；NOK **7.992（Yahoo chg −1.82%，prev 8.14；相对周二收 8.145 约 −1.88%）**，最后棒约 **14:38 ET**，区间 7.88–8.02，成交量 33,685,353；SPCX **139.81（+1.68%）**，最后棒约 **14:38 ET**，区间 135.275–140.07，成交量 40,609,539。指数现价约 14:38 ET：道指 **51337.65（+0.79%，prev 50935.33）**，标普 500 **7415.60（+0.15%，prev 7404.20）**，纳斯达克综指 **24742.668（−0.23%，prev 24800.047）**，均为本档 RTH 棒。股指期货最后 1 分钟棒约 **14:28 ET**：YM=F **51393（+0.81%）**，ES=F **7427.00（+0.16%）**，NQ=F **27492.75（−0.26%）**。WTI CL=F **86.97（+0.65%）**，约 **14:28 ET**，区间 86.03–88.08；布伦特 BZ=F **92.64（+0.50%）**，约 **14:28 ET**，Yahoo 日高低（96.55–94.45）与最新价不一致，**不以该高低当作可靠区间**。10 年期美债收益率 TNX **5.072%（+0.36%）**、VIX **18.47（−4.10%）**，最后棒约 **14:23 ET**。黄金 GC=F **3690.8（+1.74%）**，约 **14:28 ET**。价量、期货、VIX 单独不够抬。

## 1. 宏观（本窗；【续】=已 SHORT 或已写入前档，不重抬）

- **ADP 11 月全国就业报告【续】：** 官网稿 200，ITEMDATE 仍为 **2026-12-02 08:15:00 EST**，+76,000（10 月修正为 67,000），基本薪酬 +3.3%、总薪酬 +4.8%。已在今天盘前 SHORT，本档标续、不再短推。下次印发 **January 6, 2027 at 8:15 a.m. ET**。这不是 BLS 非农。
- **BLS Employment Situation（11 月）**：官方日历仍为 **December 4, 2026 08:30 AM**，尚未印发。
- **Atlanta Fed GDPNow 3.1%【续】：** 官方页仍为 Fourth-Quarter 2026:Q4 **3.1%**，Updated **December 01, 2026**，Next update **December 08, 2026**。幻灯片 Last-Modified 仍为 **Tue, 01 Dec 2026 15:55:09 GMT**，模型表 Last-Modified 仍为 **Tue, 01 Dec 2026 16:13:58 GMT**。已 SHORT，标续。
- **ISM 制造业 55.4 / S&P 全球 53.8、JOLTS【续】**，无本窗新官方印发。ISM 服务业日历页本档 400、服务业报告页 404，**不能把媒体转述当成 12/02 官方服务业 PMI 已印发**。S&P Global 日历本档可见 12/02 07:00 UTC 为罗马尼亚制造业 PMI，不是美国服务业 PMI。
- **BLS 县区就业与工资 Q2 2026（USDL-26-1745）【续，只记不升格】：** 已在第二档核到官方印发。这不是非农。
- **BLS 都会区就业 2026 年 10 月（USDL-26-1746）【续，只记不升格】：** 同日 10:00 a.m. ET 印发，已在第二档核过。这不是非农。
- **EIA 每周石油库存（WPSR，Week Ending 11/27/2026）【续，只记不升格】：** ir.eia.gov/wpsr/overview.pdf 200，CreationDate / ModDate 仍为 **Wed Dec 2 05:34:12 2026 HKT**。Table 1：商业原油 422.2（+3.3）、SPR 270.5（−3.0）、汽油 218.8（+1.1）、馏分油 106.8（+1.2）（百万桶）。数字未变。wpsrsummary.pdf 本档 403；highlights.pdf 仍可能是更早一周，**不以它覆盖 overview**。媒体转述“紧急石油储备降至 1982 年以来最低”是对已报 SPR 数字的再传播，不升格。这不是库存突发，不够抬。
- **EIA PMM【续】：** 仍为 With Data for September 2026，Release Date December 1, 2026，Next January 4, 2027。
- **白宫许可改革（窗前已印发，只记不升格）：** 白宫稿 [“Most Significant Bipartisan Victory in Decades”: Congress Sends Landmark Permitting Reform to President Trump’s Desk](https://www.whitehouse.gov/releases/2026/12/most-significant-bipartisan-victory-in-decades-congress-sends-landmark-permitting-reform-to-president-trumps-desk/) 页面可见日期为 **December 1, 2026**，`datePublished` **2026-12-02T04:28:28+00:00**（即 **12/01 23:28 ET**），正文写国会当晚通过 *Bipartisan American Affordability and Jobs Act of 2026*，并将法案**送达总统案头**；多名议员表态是“期待总统签署”，**不是已经签署成法**。本档核到 `dateModified` **2026-12-02T19:04:42+00:00（14:04 ET）**，落在本窗，但正文口径仍为送达案头。总统行动页本档未见 12/02 签署令。12/01 另有一篇立法说明稿（`datePublished` 12/01 12:09 ET）。印发时点不在本窗，**不当作本档新的重大宏观节点**，只记不升格。CNBC 约 14:20 ET 所谓“政府将停止阻拦可再生能源”是对已发稿件的媒体转述，不以媒体措辞替代官网正文。
- **联邦公报：** 12/02 正式文件 count 仍为 **68**（抽样可见 Thanksgiving Day, 2026 等总统文件与例行通知），与第五档一致，不够抬。12/02 路径带 `[is]` 的 public-inspection 本档仍 500；`available_on=2026-12-02` 的 PI count=120（条目日期多为 12/03 预刊），为例行公示，不升格。
- **美联储：** Fed RSS（press_all / monetary / speeches）本窗 **0**。12/02 演讲、作证、monetary 新闻稿探测均为 404。Beige Book 目录页 403、2026 年目录 404，**不能把未打开的页面当成今天已印发褐皮书**。H.15 页面标题仍为 **December 01, 2026**，属例行利率表，不是利率决议。12 月议息会仍在 **12/09**，未到点。
- **财政部：** 新闻稿列表可见 12/02《Operation Economic Outcast》执法稿，属定向制裁/执法，不是利率或就业类宏观印发，只记不抬。
- **BEA 日程：** 本窗无新印发；近期可见 12/08 国际贸易、12/10 分州 PCE、12/18 国际投资头寸、12/23 GDP 第三次估计与 11 月个人收入，均未到点。
- 第一夫人 12/02 12:15 ET 圣诞捐赠谈话与本窗股市宏观无关，不记为宏观节点。

## 2. 持仓公司（IBKR / INTC / NOK / SPCX）

- **EDGAR 持仓新申报 0。** 四只均无本窗 8-K / 6-K。
- **IBKR【续】：** IR 主页 200，可见 Brokerage Metrics **December 1, 2026**，与已报 11 月指标及 12/8 预告口径一致，标续。press-releases.php 此前软 404，本档未当作新稿。
- **INTC【续】：** intel.com 新闻稿列表 200，最新可见仍为 11/23；无本窗官网硬声明。价约 14:37 ET 为 61.409（−1.81%），价量不够抬。媒体侧“特斯拉代工芯片传闻”等无官网/8-K 对应，不抬。
- **NOK【续】：** 新闻室本档近空或 404，已报官网稿标续。价约 14:38 ET 为 7.992（相对周二收约 −1.88%），价量不够抬。
- **SPCX【续】：** 官方 PDF Last-Modified 仍为 **2026-11-25 19:15:25 GMT**；Trump Account 承诺稿已 SHORT，标续。updates 页 200 但可见正文几乎为空。价约 14:38 ET 为 139.81（+1.68%），价量不够抬。FCC DA-26-1273 无新可引用官方节点，标续。

## 3. 选股与其他（只记，不抬持仓）

- **JPM（选股，例行结构化票据，不抬）：** EDGAR 本档共 52 条，全部为 JPM 424B2 / 424B3 / FWP。第五档已写至约 13:40 ET 的条目标续；13:41 / 13:43 / 13:48 ET 的 424B3×2、424B2×1 落在第五档官网收工前后，同为例行定价补充，标续。本窗 13:50 ET 起新命中 30 条（424B2×28、424B3×1、FWP×1，最晚 14:36 ET），均为定价补充 / FACT SHEET，只记不抬。持仓 0。
- **AES（选股，不抬持仓）：** 第三档已详记私有化交割 8-K。本窗 EDGAR 无 AES 新申报。Yahoo 本档仍**没有** AES 周三 1 分钟成交棒，`regularMarketTime` 仍为 **2026-12-01 16:00 ET**（15.04 / prev 15.03），**不能当成周三现价**。继续只记选股，**不抬持仓、不短推**。
- **Berkshire / Buffett（选股，窗前已印发，不抬）：** 伯克希尔官网 2026 新闻页与首页仍列 **December 1, 2026** 公告 *Berkshire Hathaway Announces the Passing of Warren E. Buffett, its Chairman Emeritus*（[dec0126.pdf](https://www.berkshirehathaway.com/news/dec0126.pdf)）。这是 12/01 已刊登的官网稿，不在本窗。此前各档已将媒体悼念当作背景。BRK.B 约 14:37 ET 为 **576.33（+0.45%）**，仅为价量，不够抬，不构成持仓硬事件。
- 选股价量摘记：SNDK 约 **90.369（−3.73%）**，SIG 约 **104.105（−3.58%）**，AMAT 约 **334.502（−3.20%）**，NVDA 约 **152.64（−2.42%）**，仅为价量，不够抬。
- 媒体侧英伟达国会问询、黄仁勋 GTC 露面、参议员质询会计处理等只作背景；**周四 12/03 10:00 ET 参议院公开听证尚未开始**，不能把明天的听证当成已经发生。无本窗持仓硬事件，不抬。

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明：EDGAR 持仓新申报 0；SpaceX IR Trump Account 与 PDF Last-Modified 未变，已 SHORT，标续；FCC DA-26-1273 无新可引用官方节点，标续；NOK 已报官网稿标续；IBKR 11 月指标与 12/8 预告及 12/01 已见新闻稿标续；INTC 新闻稿列表最新可见仍为 11/23；RTH 价量不够抬。AES 此前私有化交割 8-K 属于选股，本窗无新申报，不构成持仓硬事件。Buffett 12/01 官网讣告属选股、且在窗前，不构成持仓硬事件。）
- `major_macro` = **false**（ADP 11 月全国就业报告已在今天盘前 SHORT，ITEMDATE 仍为 08:15:00 EST，本档标续、不再短推；这不是联储利率决议，也不是 BLS 非农。GDPNow 3.1% / Updated Dec 01 / Next Dec 08 已 SHORT，幻灯片与模型表 Last-Modified 未变，标续。ISM 55.4 与 S&P 53.8、JOLTS、PCE/GDP、EIA PMM 均标续或只记。第二档已核的 BLS 县区/都会区就业与 EIA 例行每周石油库存本档再核未变，继续只记、不升格。白宫许可改革官网稿印发于 12/01 23:28 ET，正文为送达总统案头、未见签署成法，不在本窗，只记不升格。联邦公报 12/02 文件 count 仍为 68，为例行/总统文件，不够抬。Fed RSS 本窗 0。开盘后价量、期货、VIX、油价与外围媒体不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）
- `wake_parent` = **false**
- 盘中突发若需区间价量分析，可按既有口径手动重跑区间档；本档只做盘中新闻。这是 12/02 盘中最后一档。

---

### 数据源与方法备注

- 触发 2026-12-02T19:35:58.685Z ≈ 14:35:58 ET / 03:35:58 HKT，较 :34 约晚 58 秒，late_seconds=58，**lateMinutes=0，OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，13:26–16:20 ET 12/02，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 52 条（约至 13:48 ET 的 22 条标续 + 本窗 13:50 ET 起新 JPM 例行 424B2 28、424B3 1、FWP 1 条），读取 67/67，缺失 0、错误 0。
- 官方抓取主脚本加补抓与额外核页合计 200×125、404×48、403×14、500×2、503×1、400×1、505×1（共 192 次）。SpaceX 官方 PDF Last-Modified 未变；GDPNow 资产头 200、LM 未变；ADP 官网稿再核 200，ITEMDATE 未变。Exa 未用。Google News 部分查询 429，不以残缺计数冒充完整。
- 个股与指数 1 分钟已见 12/02 开盘后成交（约 14:37–14:38 ET），不是 IB Gateway 估值；持仓股数为 10/10 快照。周二收盘与第一至第五档价仅作对照。Yahoo 78/78。期货约 14:28 ET，VIX/TNX 约 14:23 ET，时点已在正文标明。
- ADP、GDPNow 3.1%、ISM 55.4 与 S&P 53.8、JOLTS、PCE/GDP、FCC DA-26-1273、SpaceX IR Trump Account、IBKR 11 月指标与 12/8 预告、NOK 已报稿、EIA PMM、第二档已核 BLS 县区/都会区与 EIA WPSR、第三档已记 AES 私有化 8-K、12/01 已刊 Buffett 官网讣告与 12/01 23:28 ET 白宫许可改革送达案头稿 → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-03 约 03:50 HKT · #134 盘中新闻第六档（定时·当日最后一档·部分降级·三台离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·12/02 周三常规完整交易日·SILENT） · 只读

# 盘中新闻（持仓+选股+关注）· 2026-12-02 周三第五档（常规完整交易日）

> 降级说明：ListMachines 约 02:39–02:40 HKT 开工再查、约 02:48 HKT 成稿前再核：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连**。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（`/tmp/finnhub_key.txt` 不存在；三台离线，未从钥匙串或 git 历史恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）符号 **78/78**。本档已开盘，持仓与主要指数均有 **周三 RTH 1 分钟成交**（主采集最后棒约 **13:44 ET**），**不能把周二收盘、盘前 1 分钟、第一档约 09:44 ET、第二档约 10:39 ET、第三档约 11:46–11:48 ET 或第四档约 12:41 ET 的价写成现价**。EDGAR **67/67**，命中 20（其中 1 条为第四档已写入的 JPM 424B2 12:23 ET，标续；本窗新命中 JPM 例行 424B2×1、FWP×1、424B3×17），持仓 0，缺失 0、错误 0。官方页主脚本加补抓与 FR/AES 补核合计 **200×114、404×42、403×11、500×2、503×2、000×2、400×1、505×1**（共 175 次）。SpaceX 官方 PDF Last-Modified 仍为 **2026-11-25 19:15:25 GMT**；`spacex.com/updates` 本档 200 但可见正文几乎为空；IR 详情/列表软 404。newsroom.intel.com 403；intel.com 新闻稿列表 200，最新可见仍为 11/23。Nokia 新闻室/列表仍近空/404，已报官网稿标续。IBKR IR 主页 200（12/01 月度指标标续），press-releases.php 软 404。MBA.org 本档仍为 Cloudflare 拦截（403）。ISM 服务业日历页仍 400、服务业报告页 404，不以媒体猜测服务业 PMI。BLS 县区工资/都会区就业与 EIA 每周石油库存已在第二档核到官方印发，本档再核数字未变，标续、不升格。AES 私有化交割 8-K 已在第三档详记，本窗无新申报，继续只记选股（本档补核上述索引页 200，不改变第三档已核结论）。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 的第五档；02:34 HKT = 13:34 ET；timing exact / lateMinutes 0）· 运行时刻 2026-12-03 02:39–02:50 HKT / 13:39–13:50 ET
触发：2026-12-02T18:39:09.574Z ≈ 13:39:09 ET / 02:39:09 HKT，较 :34 约晚 **5 分 9 秒**（late_seconds=309），仍属盘中第五档，**OBS-036 / SUG-021 勿改 cron**。
窗口：12/02 约 **12:41/12:43 ET → 约 13:44/13:48 ET**（第四档行情/官网约止于 12:41/12:43 ET，其 EDGAR 脚本上限曾到 13:20 ET、实际最晚新命中 12:23 ET；本档触发 13:39:09 ET，行情主采集约 13:44 ET，官方主脚本收工约 13:43:11 ET / 02:43:11 HKT，补抓约 13:44:55 ET / 02:44:55 HKT，FR/AES 补核约 13:48 ET / 02:48 HKT，EDGAR 自 12:23 ET 扫至脚本上限 15:20 ET、本窗新命中最晚 13:40 ET；已写入第四档的 12:23 ET JPM 424B2 标续，不重抬）。12/02 为**完整常规交易日**，09:30 ET 已开市。

行情口径：**2026-12-02 周三为完整常规交易日，不是休市，也不是提前收盘日**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 确认 **Thursday, November 26, 2026** 感恩节休市；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘；下一档提前收盘为 **Thursday, December 24, 2026**，圣诞节 **Friday, December 25** 休市；**未见 12/02 假期或提前收盘**。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同列 Thanksgiving Day November 26 Closed，Early Close November 27 **1:00 p.m.**，下一档 Early Close 为 December 24、Christmas Day December 25 Closed。盘前档已报周二收：IBKR **76.00**、INTC **62.54**、NOK **8.145**、SPCX **137.50**。第四档约 12:41 ET 对照：IBKR **77.15（+1.52%）**、INTC **60.765（−2.84%）**、NOK **7.975（相对周二收约 −2.09%）**、SPCX **138.37（+0.63%）**。**本档现价用周三 RTH 成交**（Yahoo 1 分钟 includePrePost / regularMarket，约 **13:44 ET**），不是周二收盘，也不是第一至第四档的价：IBKR **76.83（+1.09%，prev 76.00）**，最后棒约 **13:44 ET**，区间 74.42–77.65，成交量 1,787,434；INTC **61.096（−2.31%）**，最后棒约 **13:44 ET**，区间 58.82–61.74，成交量 57,835,760；NOK **7.975（Yahoo chg −2.03%，prev 8.14；相对周二收 8.145 约 −2.09%）**，最后棒约 **13:44 ET**，区间 7.88–8.02，成交量 29,628,119；SPCX **139.26（+1.28%）**，最后棒约 **13:44 ET**，区间 135.275–139.55，成交量 34,490,733。指数现价约 13:44 ET：道指 **51296.66（+0.71%，prev 50935.33）**，标普 500 **7413.71（+0.13%，prev 7404.20）**，纳斯达克综指 **24725.625（−0.30%，prev 24800.05）**，均为本档 RTH 棒。股指期货最后 1 分钟棒约 **13:33–13:34 ET**：YM=F **51372（+0.77%）**，ES=F **7422.25（+0.09%）**，NQ=F **27454.75（−0.39%）**。WTI CL=F **86.73（+0.37%）**，约 **13:34 ET**，区间 86.03–88.08；布伦特 BZ=F **92.43（+0.27%）**，约 **13:33 ET**，Yahoo 日高低与最新价不一致，**不以该高低当作可靠区间**。10 年期美债收益率 TNX **5.072%（+0.36%）**、VIX **18.52（−3.84%）**，最后棒约 **13:29 ET**。黄金 GC=F **3681.5（+1.48%）**，约 **13:34 ET**。价量、期货、VIX 单独不够抬。

## 1. 宏观（本窗；【续】=已 SHORT 或已写入前档，不重抬）

- **ADP 11 月全国就业报告【续】：** 官网稿 200，ITEMDATE 仍为 **2026-12-02 08:15:00 EST**，+76,000（10 月修正为 67,000），基本薪酬 +3.3%、总薪酬 +4.8%。已在今天盘前 SHORT，本档标续、不再短推。下次印发 **January 6, 2027 at 8:15 a.m. ET**。这不是 BLS 非农。
- **BLS Employment Situation（11 月）**：官方日历仍为 **December 4, 2026 08:30 AM**，尚未印发。
- **Atlanta Fed GDPNow 3.1%【续】：** 官方页仍为 Fourth-Quarter 2026:Q4 **3.1%**，Updated **December 01, 2026**，Next update **December 08, 2026**。幻灯片 Last-Modified 仍为 **Tue, 01 Dec 2026 15:55:09 GMT**，模型表 Last-Modified 仍为 **Tue, 01 Dec 2026 16:13:58 GMT**。已 SHORT，标续。
- **ISM 制造业 55.4 / S&P 全球 53.8、JOLTS【续】**，无本窗新官方印发。ISM 服务业日历页本档 400、服务业报告页 404，**不能把媒体转述当成 12/02 官方服务业 PMI 已印发**。
- **BLS 县区就业与工资 Q2 2026（USDL-26-1745）【续，只记不升格】：** For release 10:00 a.m. ET Wednesday, December 2；Last Modified December 02, 2026。6 月就业 1.573 亿，同比 +0.5%；平均周薪 1,500 美元，同比 +4.5%。数字未变。这不是非农。
- **BLS 都会区就业 2026 年 10 月（USDL-26-1746）【续，只记不升格】：** 同日 10:00 a.m. ET 印发，Last Modified December 02, 2026。全国 NSA 失业率 3.9%；387 个都会区中 228 个低于全国、151 个高于、8 个持平；非农就业 16 个都会区上升、371 个基本持平。数字未变。这不是非农。
- **EIA 每周石油库存（WPSR，Week Ending 11/27/2026）【续，只记不升格】：** ir.eia.gov/wpsr/overview.pdf 200，CreationDate / ModDate 仍为 **Wed Dec 2 05:34:12 2026 HKT**。Table 1：商业原油 422.2（+3.3）、SPR 270.5（−3.0）、汽油 218.8（+1.1）、馏分油 106.8（+1.2）（百万桶）。数字未变。wpsrsummary.pdf 本档 403；highlights.pdf 仍可能是更早一周，**不以它覆盖 overview**。这不是库存突发，不够抬。
- **EIA PMM【续】：** 仍为 With Data for September 2026，Release Date December 1, 2026，Next January 4, 2027。
- **联邦公报：** 12/02 正式文件 count 仍为 **68**（抽样可见 Thanksgiving Day, 2026 总统文件）；Public Inspection `available_on=2026-12-02` count 仍为 **120**（本档可见 publication_date 12/03×118、12/04×2，多为 Notice）；带 `[is]` 的 PI 路径仍 **500**。无利率决议或新的重大宏观打印。
- **联储：** press_all / monetary / speeches 本窗 **0** 条。可见最新新闻稿仍为 **Tue, 1 Dec 2026 21:00 GMT** 的 FedNow 中介规则（本窗之前，已在前档处理）。可见最新讲话仍为 **Mon, 30 Nov** Bowman。12/02 新闻稿/讲话/证词 URL 抽查为 404。12 月日程可见例行统计（含 Commercial Paper、H.15 等按日印发），不是 FOMC 决议；FOMC 会议为 **12/08–12/09**。Bowman 证词日程条目对应 **12/01 10:00 a.m.**，已过。这不是联储利率决议。MBA.org 本档仍被 Cloudflare 拦截，不能把媒体转述当官方印发。
- 市场媒体（英伟达国会问询 / DOJ 传票转述、油价、零售、巴菲特悼念直播等）只作线索，无对应新的重大官方宏观印发，不够抬。价量不够抬。

## 2. 持仓（本窗；硬事件优先）

- **EDGAR：** 本档脚本窗口 12:23–15:20 ET（受理时间转到 ET；起点覆盖第四档最晚命中之后、及其脚本上限 13:20 ET 前后可能漏写的申报）。持仓 IBKR / INTC / NOK / SPCX **0** 条新申报。`material_new_holding_event` = false。
- **IBKR：** IR 主页本档 200，可见 Monthly Brokerage Metrics **December 1, 2026**（11 月指标，已报，标续）；12/8 高盛金融会议预告标续。press-releases.php 软 404。无本窗新官方稿。
- **INTC：** intel.com 新闻稿列表 200，最新可见仍为 **Nov 23, 2026 4:30 PM EST**「Participate in Upcoming Investor Conferences」；newsroom.intel.com 403 / 部分页 Not Found。无新官方稿。RTH 约 −2.31% 为价量，不够抬。Yahoo/Google 新闻见「Musk 芯片业务延期」等媒体转述，无本窗可引用的官网硬声明或 8-K。
- **NOK：** 新闻室与 releases 列表仍近空/404。已报 Utility Connect、2027 财务日历、NeysA、AI-RAN 官网稿标续。无本窗新的可引用官网硬声明或 6-K/8-K。
- **SPCX / SpaceX：** IR Trump Account 官方 PDF Last-Modified 仍为 **Wed, 25 Nov 2026 19:15:25 GMT**（HEAD 与 GET 一致），已 SHORT，标续。`spacex.com/updates` 本档 200，可见正文几乎为空；IR 首页 200，详情/新闻列表软 404。FCC DA-26-1273 已 SHORT，标续（headlines 仍可见 November 25, 2026 条目，本档无 December 2 新头条；单独 DA 页本档为软 404）。无新官方 8-K 或硬声明。媒体侧 Bloom Energy / 发射传闻只记不抬。
- 期权只挂在标的下，不单独做期权 ATR。本档快照无期权行。

## 3. 选股（摘记，不抬持仓）

- EDGAR 本档命中 20：第四档已写入的 JPM 424B2（12:23 ET，0001918704-26-038059）标续、不重抬；本窗新命中 JPM 例行 **424B2×1**（13:26 ET，0001213900-26-125859，preliminary pricing supplement）、**FWP×1**（13:31 ET，0001918704-26-038082）、**424B3×17**（13:31–13:40 ET，0001918704-26-038083 至 038104）。均为结构化票据补充，只记不抬。持仓 0。
- **AES（选股，不抬持仓）：** 第三档已详记私有化交割 8-K [0001140361-26-046489](https://www.sec.gov/Archives/edgar/data/874761/000114036126046489/0001140361-26-046489-index.htm)（10:53 ET，每股 15.00 美元现金，交割 2026-12-02）与 [0001140361-26-046491](https://www.sec.gov/Archives/edgar/data/874761/000114036126046491/0001140361-26-046491-index.htm)（11:11 ET，NYSE Form 25，预计 2026-12-12 摘牌、2026-12-14 Form 15）。本窗 EDGAR 无 AES 新申报；本档补核上述索引页返回 **200**，不改变第三档已核结论。Yahoo 本档仍**没有** AES 周三 1 分钟成交棒，`regularMarketTime` 仍为 **2026-12-01 16:00 ET**（15.04 / prev 15.03），**不能当成周三现价**。继续只记选股，**不抬持仓、不短推**。
- 选股价量摘记：SIG 约 **102.20（−5.34%）**，SNDK 约 **89.355（−4.81%）**，AMAT 约 **334.72（−3.14%）**，仅为价量，不够抬。
- 媒体侧英伟达国会问询、DOJ 传票转述等只作背景，无本窗持仓硬事件，不抬。

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明：EDGAR 持仓新申报 0；SpaceX IR Trump Account 与 PDF Last-Modified 未变，已 SHORT，标续；FCC DA-26-1273 无新可引用官方节点，标续；NOK 已报官网稿标续；IBKR 11 月指标与 12/8 预告及 12/01 已见新闻稿标续；INTC 新闻稿列表最新可见仍为 11/23；RTH 价量不够抬。AES 此前私有化交割 8-K 属于选股，本窗无新申报，不构成持仓硬事件。）
- `major_macro` = **false**（ADP 11 月全国就业报告已在今天盘前 SHORT，ITEMDATE 仍为 08:15:00 EST，本档标续、不再短推；这不是联储利率决议，也不是 BLS 非农。GDPNow 3.1% / Updated Dec 01 / Next Dec 08 已 SHORT，幻灯片与模型表 Last-Modified 未变，标续。ISM 55.4 与 S&P 53.8、JOLTS、PCE/GDP、EIA PMM 均标续或只记。第二档已核的 BLS 县区/都会区就业与 EIA 例行每周石油库存本档再核未变，继续只记、不升格。联邦公报 12/02 文件与 PI 为例行/总统文件，不够抬。Fed RSS 本窗 0。开盘后价量、期货、VIX、油价与外围媒体不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）
- `wake_parent` = **false**
- 盘中突发若需区间价量分析，可按既有口径手动重跑区间档；本档只做盘中新闻。

---

### 数据源与方法备注

- 触发 2026-12-02T18:39:09.574Z ≈ 13:39:09 ET / 02:39:09 HKT，较 :34 约晚 5 分 9 秒，late_seconds=309，**lateMinutes=0，OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，12:23–15:20 ET 12/02，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 20 条（第四档已写 JPM 424B2 1 条标续 + 本窗新 JPM 例行 424B2 1、FWP 1、424B3 17 条），读取 67/67，缺失 0、错误 0。
- 官方抓取主脚本加补抓与 FR/AES 补核合计 200×114、404×42、403×11、500×2、503×2、000×2、400×1、505×1（共 175 次）。SpaceX 官方 PDF Last-Modified 未变；GDPNow 资产头 200、LM 未变；ADP 官网稿再核 200，ITEMDATE 未变。Exa 未用。
- 个股与指数 1 分钟已见 12/02 开盘后成交（约 13:44 ET），不是 IB Gateway 估值；持仓股数为 10/10 快照。周二收盘与第一至第四档价仅作对照。Yahoo 78/78。期货约 13:33–13:34 ET，VIX/TNX 约 13:29 ET，时点已在正文标明。
- ADP、GDPNow 3.1%、ISM 55.4 与 S&P 53.8、JOLTS、PCE/GDP、FCC DA-26-1273、SpaceX IR Trump Account、IBKR 11 月指标与 12/8 预告、NOK 已报稿、EIA PMM、第二档已核 BLS 县区/都会区与 EIA WPSR、第三档已记 AES 私有化 8-K → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-03 约 02:50 HKT · #134 盘中新闻第五档（定时·部分降级·三台离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·12/02 周三常规完整交易日·SILENT） · 只读

# 盘中新闻（持仓+选股+关注）· 2026-12-02 周三第四档（常规完整交易日）

> 降级说明：ListMachines 约 01:39 HKT 开工再查、约 01:46 HKT 成稿前再核：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连**。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（`/tmp/finnhub_key.txt` 不存在；三台离线，未从钥匙串或 git 历史恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）符号 **78/78**。本档已开盘，持仓与主要指数均有 **周三 RTH 1 分钟成交**（主采集最后棒约 **12:41 ET**），**不能把周二收盘、盘前 1 分钟、第一档约 09:44 ET、第二档约 10:39 ET 或第三档约 11:46–11:48 ET 的价写成现价**。EDGAR **67/67**，命中 5（其中 1 条为第三档已写入的 JPM FWP 11:38 ET，标续；本窗新命中 JPM 例行 424B2×4），持仓 0，缺失 0、错误 0。官方页主脚本加补抓与 FR/AES 补核合计 **200×116、403×15、404×43、500×3、503×1、400×1、505×1**（共 180 次）。SpaceX 官方 PDF Last-Modified 仍为 **2026-11-25 19:15:25 GMT**；`spacex.com/updates` 本档 200 但可见正文几乎为空；IR 详情/列表软 404。newsroom.intel.com 403；intel.com 新闻稿列表 200，最新可见仍为 11/23。Nokia 新闻室/列表仍近空/404，已报官网稿标续。IBKR IR 主页 200（12/01 月度指标标续），press-releases.php 软 404。MBA.org 本档仍为 Cloudflare 拦截。ISM 服务业日历页仍 400，不以媒体猜测服务业 PMI。BLS 县区工资/都会区就业与 EIA 每周石油库存已在第二档核到官方印发，本档再核数字未变，标续、不升格。AES 私有化交割 8-K 已在第三档详记，本窗无新申报，继续只记选股。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 的第四档；01:34 HKT = 12:34 ET；timing exact / lateMinutes 0）· 运行时刻 2026-12-03 01:39–01:46 HKT / 12:39–12:46 ET
触发：2026-12-02T17:36:58.694Z ≈ 12:36:58 ET / 01:36:58 HKT，较 :34 约晚 **2 分 58 秒**（late_seconds=178），仍属盘中第四档，**OBS-036 / SUG-021 勿改 cron**。
窗口：12/02 约 **11:48/11:50 ET → 约 12:41/12:43 ET**（第三档行情/官网约止于 11:48/11:50 ET，其 EDGAR 脚本上限曾到 12:20 ET、实际最晚命中 11:38 ET；本档触发 12:36:58 ET，行情主采集约 12:41 ET，官方主脚本收工约 12:42:24 ET / 01:42:24 HKT，补抓约 12:42:53 ET / 01:42:53 HKT，FR/AES 补核约 12:43:31 ET / 01:43:31 HKT，EDGAR 自 11:38 ET 扫至脚本上限 13:20 ET、本窗新命中最晚 12:23 ET；已写入第三档的 11:38 ET JPM FWP 标续，不重抬）。12/02 为**完整常规交易日**，09:30 ET 已开市。

行情口径：**2026-12-02 周三为完整常规交易日，不是休市，也不是提前收盘日**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 确认 **Thursday, November 26, 2026** 感恩节休市；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘；下一档提前收盘为 **Thursday, December 24, 2026**，圣诞节 **Friday, December 25** 休市；**未见 12/02 假期或提前收盘**。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同列 Thanksgiving Day November 26 Closed，Early Close November 27 **1:00 p.m.**，下一档 Early Close 为 December 24、Christmas Day December 25 Closed。盘前档已报周二收：IBKR **76.00**、INTC **62.54**、NOK **8.145**、SPCX **137.50**。第二档约 10:39 ET 对照：IBKR **77.07（+1.41%）**、INTC **59.10（−5.50%）**、NOK **7.895（相对周二收约 −3.07%）**、SPCX **137.29（−0.15%）**。第三档约 11:46–11:48 ET 对照：IBKR **77.13（+1.49%）**、INTC **59.985（−4.09%）**、NOK **7.93（相对周二收约 −2.64%）**、SPCX **137.94（+0.32%）**。**本档现价用周三 RTH 成交**（Yahoo 1 分钟 includePrePost / regularMarket，约 **12:41 ET**），不是周二收盘，也不是第一、二、三档的价：IBKR **77.15（+1.52%，prev 76.00）**，最后棒约 **12:41 ET**，区间 74.42–77.65，成交量 1,491,670；INTC **60.765（−2.84%）**，最后棒约 **12:41 ET**，区间 58.82–61.74，成交量 50,385,045；NOK **7.975（Yahoo chg −2.03%，prev 8.14；相对周二收 8.145 约 −2.09%）**，最后棒约 **12:41 ET**，区间 7.88–8.02，成交量 24,403,297；SPCX **138.37（+0.63%）**，最后棒约 **12:41 ET**，区间 135.275–138.78，成交量 27,910,601。指数现价约 12:41 ET：道指 **51337.32（+0.79%，prev 50935.33）**，标普 500 **7416.81（+0.17%，prev 7404.20）**，纳斯达克综指 **24725.06（−0.30%，prev 24800.05）**，均为本档 RTH 棒。股指期货最后 1 分钟棒约 **12:31 ET**：YM=F **51364（+0.75%）**，ES=F **7422.75（+0.10%）**，NQ=F **27461.75（−0.37%）**。十年期美债收益率约 **12:26 ET** 报 **5.070%**（相对 prev 5.054 约 +0.32%）。WTI 约 12:31 ET **86.70（+0.34%）**，区间 86.03–88.08。布伦特最后棒约 12:30 ET **92.28（相对 prev 92.18 约 +0.11%）**；Yahoo 当日高低 96.55 / 94.45 与最后成交不一致，高低不作可靠区间。VIX 约 **12:26 ET** 报 **18.60**（相对 prev 19.26 约 **−3.43%**）。黄金期货约 12:31 ET **3673.4（+1.26%）**。开盘后价量、期货、VIX、油价与金价为普通波动，**不够抬**（INTC 约 −2.8%、选股 SNDK 约 −4.9% 同样不够单独抬事件）。现价不是 IB Gateway 估值。区间分析可按既有口径手动重跑，本档只做盘中新闻。

上一档：同日 `reports/2026-12-02/intraday-news.md` 盘中第三档 **SILENT**（报告 commit 91605ec；state body a4bd18f；tip body a22968d；tip 7a1ac54；tip record 509d163；窗 12/02 约 10:39/10:41–11:48/11:50 ET；intraday_runs=129）。再上一档盘中第二档 **SILENT**（报告 commit dd3592a；tip record 1f809a4）。盘中第一档 **SILENT**（报告 commit 88079f5；tip record 859e328）。盘前新闻 **SHORT**（ADP 11 月全国就业报告官方印发；报告 commit 6c94ef0；tip record aec4b91；窗 12/01 约 17:00–12/02 约 08:35/08:50 ET）。同日 `reports/2026-12-02/intraday-range.md` 收盘后区间（基于 12/01 周二常规收盘·供 12/02 周三，**SILENT**；报告 commit 1fa09a9）。已 SHORT 或已核只记且本窗无新节点的事项：今天盘前 ADP 11 月全国就业报告；GDPNow 3.1%（Updated Dec 01，Next Dec 08）；昨天 ISM 制造业 PMI 55.4 与 S&P 全球美国制造业 PMI 53.8；JOLTS 十月职位空缺（官方印发 12/01 10:00 ET）；第二档已核的 BLS 县区工资/都会区就业（10:00 ET）与 EIA 每周石油库存（约 10:30 ET，周截止 11/27）；11/25 SpaceX IR Trump Account 与 FCC DA-26-1273；IBKR 11 月经纪业务指标（12/01 已短推）；第三档已详记的 AES 私有化交割 8-K（只记选股）。本窗已报事项标续，无新的抬升节点。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---:|---|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 `stock_picks.json` 副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148…`）；本档未现场复核；mini 35 只用 | 降级·本地副本 | 64 | 见 universe.json |
| 关注 | 三台离线，本档未能读取；不以 11/25 05:20 HKT 缓存当作本档已读 | 暂不可用 | 0 | — |
| 去重后 | 持仓 ∪ 选股（重叠 SPCX） | 67 | 67 | uni67.txt |

## 1. 宏观（本窗；官方节点优先）

- **【续】ADP 全国就业报告（今天盘前已 SHORT，本档不再短推）：** 官方新闻稿 [ADP National Employment Report: Private-Sector Employment Increased by 76,000 Jobs in November](https://mediacenter.adp.com/2026-12-02-ADP-National-Employment-Report-Private-Sector-Employment-Increased-by-76,000-Jobs-in-November) 本档再核 HTTP 200，页面注释仍为 `ITEMDATE: 2026-12-02 08:15:00 EST`，私营部门 11 月 +76,000，10 月由 86,000 下修至 67,000，基本薪酬同比 +3.3%、总薪酬同比 +4.8%，下期 2027-01-06 08:15 ET。数字与节点未变。这不是劳工统计局非农，也不是联储利率决议。禁止因同一印发再短推。
- **【续】GDPNow 3.1%：** 亚特兰大联储官网仍为 **3.1%**，**Updated: December 01, 2026**，**Next update: December 08, 2026**。幻灯片 Last-Modified 仍 **2026-12-01 15:55:09 GMT**，模型表仍 **2026-12-01 16:13:58 GMT**（HEAD / GET 一致）。已在此前短推，本档标续。
- **【续，不升格】BLS 县区就业与工资（2026 年第二季度，USDL-26-1745）与都会区就业失业（2026 年 10 月，USDL-26-1746）：** 已在第二档 10:00 ET 核到官方印发并记录数字。本档再核官方稿仍在（For release 10:00 a.m. ET Wednesday, December 2, 2026；Last Modified Date 仍为 December 02, 2026）：县区就业 157.3 million、平均周薪 $1,500；都会区 10 月未季调全国失业率 3.9%，387 个都会区中 228 个低于、151 个高于、8 个持平，非农就业同比升于 16 个都会区、371 个基本持平。不是非农。非农（Employment Situation）官方日程仍为 **12/04 08:30 ET**（`empsit.htm` 写明 November 2026 于 Dec. 04, 2026 08:30 AM），本档未到点，不能当成已印发。标续，不升格。
- **【续，不升格】EIA 每周石油库存（WPSR）：** 已在第二档核到 [`ir.eia.gov/wpsr/overview.pdf`](https://ir.eia.gov/wpsr/overview.pdf) HTTP 200，Table 1 为 **Week Ending 11/27/2026**（商业原油 422.2，+3.3；战略石油储备 270.5，−3.0；汽油 218.8，+1.1；馏分油 106.8，+1.2，百万桶）。本档再开同一 PDF，周截止与库存数字未变（PDF CreationDate 仍为 2026-12-02 05:34:12 HKT）。官网页 `highlights.pdf` 仍非本周文件（可见文本仍为周截止 11/20），dnav / 登陆页日期栏问题与此前档相同，不以过期 highlights 覆盖已核 overview；`wpsrsummary.pdf` 仍 403。例行周报，标续，不升格。媒体转述库存或油价，不够单独抬。
- **【续】ISM 制造业 PMI 11 月 55.4、S&P 全球美国制造业 PMI 11 月 53.8：** 12/01 已 SHORT，标续。ISM 服务业日历页本档仍 400，部分页为空壳/拦截，**不能把媒体猜测的服务业 PMI 当成已印发**。
- **【续】JOLTS 十月职位空缺：** 官方印发为 12/01 10:00 ET（USDL-26-1744，职位空缺 7.7 million），不在本窗新节点，不抬。
- **【续】EIA PMM：** 官网页仍为 With Data for September 2026，Release Date: December 1, 2026，Next Release Date: January 4, 2027，续看不抬。
- 联邦公报 publication_date=2026-12-02 仍为感恩节公告、叙利亚武器资格与人口贩运相关总统文件及例行 Notice（documents count=68，与第三档相同），不是利率决议或宏观数据印发；Public Inspection 带 `[is]` 的 12/02 路径本档仍失败（500）；`available_on=2026-12-02` 现为 120 条，条目日期多为 12/03，只记不抬。Fed RSS 本窗 0 条；12/02 货币政策/其他/执法/银行监管新闻稿与讲稿/证词探测均为 404。联储 12 月日程可见例行统计（含 Commercial Paper、H.15 等按日印发），不是 FOMC 决议；FOMC 会议为 **12/08–12/09**。这不是联储利率决议。MBA.org 本档仍被 Cloudflare 拦截，不能把媒体转述当官方印发。
- 市场媒体（英伟达国会问询、油价、零售指引等）只作线索，无对应新的重大官方宏观印发，不够抬。价量不够抬。

## 2. 持仓（本窗；硬事件优先）

- **EDGAR：** 本档脚本窗口 11:38–13:20 ET（受理时间转到 ET；起点覆盖第三档最晚命中之后、及其脚本上限 12:20 ET 前后可能漏写的申报）。持仓 IBKR / INTC / NOK / SPCX **0** 条新申报。`material_new_holding_event` = false。
- **IBKR：** IR 主页本档 200，可见 Monthly Brokerage Metrics **December 1, 2026**（11 月指标，已报，标续）；12/8 高盛金融会议预告标续。press-releases.php 软 404。无本窗新官方稿。
- **INTC：** intel.com 新闻稿列表 200，最新可见仍为 **Nov 23, 2026 4:30 PM EST**「Participate in Upcoming Investor Conferences」；newsroom.intel.com 403。无新官方稿。RTH 约 −2.84% 为价量，不够抬。Yahoo/Google 新闻见股价评论等媒体转述，无本窗可引用的官网硬声明或 8-K。
- **NOK：** 新闻室与 releases 列表仍近空/404。已报 Utility Connect、2027 财务日历、NeysA、AI-RAN 官网稿标续。无本窗新的可引用官网硬声明或 6-K/8-K。
- **SPCX / SpaceX：** IR Trump Account 官方 PDF Last-Modified 仍为 **Wed, 25 Nov 2026 19:15:25 GMT**（HEAD 与 GET 一致），已 SHORT，标续。`spacex.com/updates` 本档 200，可见正文几乎为空；IR 首页 200，详情/新闻列表软 404。FCC DA-26-1273 已 SHORT，标续（headlines 仍可见 November 25, 2026 条目；单独 DA 页本档为软 404）。无新官方 8-K 或硬声明。媒体侧发射、并购传闻只记不抬。
- 期权只挂在标的下，不单独做期权 ATR。本档快照无期权行。

## 3. 选股（摘记，不抬持仓）

- EDGAR 本档命中 5：第三档已写入的 JPM FWP（11:38 ET，0001918704-26-038043）标续、不重抬；本窗新命中 JPM **424B2×4**（11:56、12:12、12:21、12:23 ET，例行定价补充/预初步定价补充，只记不抬）。持仓 0。
- **AES（选股，不抬持仓）：** 第三档已详记私有化交割 8-K [0001140361-26-046489](https://www.sec.gov/Archives/edgar/data/874761/000114036126046489/0001140361-26-046489-index.htm)（10:53 ET，每股 15.00 美元现金，交割 2026-12-02）与 [0001140361-26-046491](https://www.sec.gov/Archives/edgar/data/874761/000114036126046491/0001140361-26-046491-index.htm)（11:11 ET，NYSE Form 25，预计 2026-12-12 摘牌、2026-12-14 Form 15）。本窗 EDGAR 无 AES 新申报；本档补核上述索引页返回 403，不改变第三档已核结论。Yahoo 本档仍**没有** AES 周三 1 分钟成交棒，`regularMarketTime` 仍为 **2026-12-01 16:00 ET**（15.04 / prev 15.03），**不能当成周三现价**。继续只记选股，**不抬持仓、不短推**。
- 选股价量摘记：SNDK 约 **89.31（−4.86%）**，NVDA 约 **152.03（−2.81%）**，仅为价量/媒体背景，不够抬。
- 媒体侧英伟达国会问询等只作背景，无本窗持仓硬事件，不抬。

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明：EDGAR 持仓新申报 0；SpaceX IR Trump Account 与 PDF Last-Modified 未变，已 SHORT，标续；FCC DA-26-1273 无新可引用官方节点，标续；NOK 已报官网稿标续；IBKR 11 月指标与 12/8 预告及 12/01 已见新闻稿标续；INTC 新闻稿列表最新可见仍为 11/23；RTH 价量不够抬。AES 此前私有化交割 8-K 属于选股，本窗无新申报，不构成持仓硬事件。）
- `major_macro` = **false**（ADP 11 月全国就业报告已在今天盘前 SHORT，ITEMDATE 仍为 08:15:00 EST，本档标续、不再短推；这不是联储利率决议，也不是 BLS 非农。GDPNow 3.1% / Updated Dec 01 / Next Dec 08 已 SHORT，幻灯片与模型表 Last-Modified 未变，标续。ISM 55.4 与 S&P 53.8、JOLTS、PCE/GDP、EIA PMM 均标续或只记。第二档已核的 BLS 县区/都会区就业与 EIA 例行每周石油库存本档再核未变，继续只记、不升格。联邦公报 12/02 文件与 PI 为例行/总统文件，不够抬。Fed RSS 本窗 0。开盘后价量、期货、VIX、油价与外围媒体不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）
- `wake_parent` = **false**
- 盘中突发若需区间价量分析，可按既有口径手动重跑区间档；本档只做盘中新闻。

---

### 数据源与方法备注

- 触发 2026-12-02T17:36:58.694Z ≈ 12:36:58 ET / 01:36:58 HKT，较 :34 约晚 2 分 58 秒，late_seconds=178，**lateMinutes=0，OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，11:38–13:20 ET 12/02，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 5 条（第三档已写 JPM FWP 1 条标续 + 本窗新 JPM 例行 424B2 4 条），读取 67/67，缺失 0、错误 0。
- 官方抓取主脚本加补抓与 FR/AES 补核合计 200×116、403×15、404×43、500×3、503×1、400×1、505×1（共 180 次）。SpaceX 官方 PDF Last-Modified 未变；GDPNow 资产头 200、LM 未变；ADP 官网稿再核 200，ITEMDATE 未变。Exa 未用。
- 个股与指数 1 分钟已见 12/02 开盘后成交（约 12:41 ET），不是 IB Gateway 估值；持仓股数为 10/10 快照。周二收盘与第一、第二、第三档价仅作对照。Yahoo 78/78。期货约 12:30–12:31 ET，VIX/TNX 约 12:26 ET，时点已在正文标明。
- ADP、GDPNow 3.1%、ISM 55.4 与 S&P 53.8、JOLTS、PCE/GDP、FCC DA-26-1273、SpaceX IR Trump Account、IBKR 11 月指标与 12/8 预告、NOK 已报稿、EIA PMM、第二档已核 BLS 县区/都会区与 EIA WPSR、第三档已记 AES 私有化 8-K → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-03 约 01:46 HKT · #134 盘中新闻第四档（定时·部分降级·三台离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·12/02 周三常规完整交易日·SILENT） · 只读

# 盘中新闻（持仓+选股+关注）· 2026-12-02 周三第三档（常规完整交易日）

> 降级说明：ListMachines 约 00:47 HKT 开工再查、约 00:52 HKT 成稿前再核：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连**。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（`/tmp/finnhub_key.txt` 不存在；三台离线，未从钥匙串或 git 历史恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）符号 **78/78**。本档已开盘，持仓与主要指数均有 **周三 RTH 1 分钟成交**（主采集最后棒约 **11:46–11:48 ET**），**不能把周二收盘、盘前 1 分钟、第一档约 09:44 ET 或第二档约 10:39 ET 的价写成现价**。EDGAR **67/67**，命中 19（JPM 例行 424B2×10、FWP×5、424B3×2，共 17；AES 8-K×2），持仓 0，缺失 0、错误 0。官方页主脚本加补抓与 FR/AES 补核合计 **200×123、403×11、404×42、500×3、503×1、400×1、505×1**（共 182 次）。SpaceX 官方 PDF Last-Modified 仍为 **2026-11-25 19:15:25 GMT**；`spacex.com/updates` 本档 200 但可见正文几乎为空；IR 详情/列表软 404。newsroom.intel.com 403；intel.com 新闻稿列表 200，最新可见仍为 11/23。Nokia 新闻室/列表仍近空/404，已报官网稿标续。IBKR IR 主页 200（12/01 月度指标标续），press-releases.php 软 404。MBA.org 本档仍为 Cloudflare 拦截。ISM 服务业日历页仍 400，不以媒体猜测服务业 PMI。BLS 县区工资/都会区就业与 EIA 每周石油库存已在第二档核到官方印发，本档再核数字未变，标续、不升格。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 第三档；timing exact / lateMinutes 0）· 运行时刻 2026-12-03 00:47–00:53 HKT / 11:47–11:53 ET
触发：2026-12-02T16:41:46.283Z ≈ 11:41:46 ET / 00:41:46 HKT，较 :34 约晚 **7 分 46 秒**（late_seconds=466），仍属盘中第三档（约 0–3 点 :34 HKT 的第一小时），**OBS-036 / SUG-021 勿改 cron**。
窗口：12/02 约 **10:39/10:41 ET → 约 11:48/11:50 ET**（第二档行情/官网约止于 10:39/10:41 ET，其 EDGAR 脚本截止曾用到 11:20 ET、实际最晚命中 10:34 ET；本档触发 11:41:46 ET，行情主采集约 11:46–11:48 ET，官方主脚本收工约 11:49:29 ET / 00:49:29 HKT，补抓约 11:50:22 ET / 00:50:22 HKT，EDGAR 扫至脚本上限 12:20 ET、实际最晚命中 11:38 ET；已报事项标续，不重抬）。12/02 为**完整常规交易日**，09:30 ET 已开市。

行情口径：**2026-12-02 周三为完整常规交易日，不是休市，也不是提前收盘日**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 确认 **Thursday, November 26, 2026** 感恩节休市；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘；下一档提前收盘为 **Thursday, December 24, 2026**，圣诞节 **Friday, December 25** 休市；**未见 12/02 假期或提前收盘**。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同列 Thanksgiving Day November 26 Closed，Early Close November 27 **1:00 p.m.**，下一档 Early Close 为 December 24、Christmas Day December 25 Closed。盘前档已报周二收：IBKR **76.00**、INTC **62.54**、NOK **8.145**、SPCX **137.50**。第二档约 10:39 ET 对照：IBKR **77.07（+1.41%）**、INTC **59.10（−5.50%）**、NOK **7.895（相对周二收约 −3.07%）**、SPCX **137.29（−0.15%）**。**本档现价用周三 RTH 成交**（Yahoo 1 分钟 includePrePost / regularMarket，约 **11:46–11:48 ET**），不是周二收盘，也不是第二档约 10:39 ET 的价：IBKR **77.13（+1.49%，prev 76.00）**，最后棒约 **11:46 ET**，区间 74.42–77.65，成交量 1,261,796；INTC **59.985（−4.09%）**，最后棒约 **11:48 ET**，区间 58.82–61.74，成交量 44,088,562；NOK **7.93（Yahoo chg −2.58%，prev 8.14；相对周二收 8.145 约 −2.64%）**，最后棒约 **11:48 ET**，区间 7.88–8.02，成交量 21,288,314；SPCX **137.94（+0.32%）**，最后棒约 **11:48 ET**，区间 135.275–138.78，成交量 23,514,853。指数现价约 11:48 ET：道指 **51284.66（+0.69%，prev 50935.33）**，标普 500 **7401.27（−0.04%，prev 7404.20）**，纳斯达克综指 **24637.23（−0.66%，prev 24800.05）**，均为本档 RTH 棒。股指期货最后 1 分钟棒约 **11:38 ET**：YM=F **51362（+0.75%）**，ES=F **7408.75（−0.09%）**，NQ=F **27348（−0.78%）**。十年期美债收益率约 **11:33 ET** 报 **5.066%**（相对 prev 5.054 约 +0.24%）。WTI 约 11:38 ET **86.59（+0.21%）**，区间 86.03–88.08。布伦特最后棒约 11:38 ET **92.41（相对 prev 92.18 约 +0.25%）**；Yahoo 当日高低 96.55 / 94.45 与最后成交不一致，高低不作可靠区间。VIX 约 **11:33 ET** 报 **18.80**（相对 prev 19.26 约 **−2.39%**）。黄金期货约 11:38 ET **3667.8（+1.11%）**。开盘后价量、期货、VIX、油价与金价为普通波动，**不够抬**（INTC 约 −4.1%、选股 SNDK 约 −6.7% 同样不够单独抬事件）。区间分析可按既有口径手动重跑，本档只做盘中新闻。

上一档：同日 `reports/2026-12-02/intraday-news.md` 盘中第二档 **SILENT**（报告 commit dd3592a；state body a88d6bc；tip body 6abf8b9；tip b36f463；tip record 1f809a4；窗 12/02 约 09:44/09:46–10:39/10:41 ET）。再上一档盘中第一档 **SILENT**（报告 commit 88079f5；tip record 859e328）。盘前新闻 **SHORT**（ADP 11 月全国就业报告官方印发；报告 commit 6c94ef0；tip record aec4b91；窗 12/01 约 17:00–12/02 约 08:35/08:50 ET）。同日 `reports/2026-12-02/intraday-range.md` 收盘后区间（基于 12/01 周二常规收盘·供 12/02 周三，**SILENT**；报告 commit 1fa09a9）。已 SHORT 或已核只记且本窗无新节点的事项：今天盘前 ADP 11 月全国就业报告；GDPNow 3.1%（Updated Dec 01，Next Dec 08）；昨天 ISM 制造业 PMI 55.4 与 S&P 全球美国制造业 PMI 53.8；JOLTS 十月职位空缺（官方印发 12/01 10:00 ET）；第二档已核的 BLS 县区工资/都会区就业（10:00 ET）与 EIA 每周石油库存（约 10:30 ET，周截止 11/27）；11/25 SpaceX IR Trump Account 与 FCC DA-26-1273。本窗已报事项标续，无新的抬升节点。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---:|---|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 `stock_picks.json` 副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148…`）；本档未现场复核；mini 35 只用 | 降级·本地副本 | 64 | 见 universe.json |
| 关注 | 三台离线，本档未能读取；不以 11/25 05:20 HKT 缓存当作本档已读 | 暂不可用 | 0 | — |
| 去重后 | 持仓 ∪ 选股（重叠 SPCX） | 67 | 67 | uni67.txt |

## 1. 宏观（本窗；官方节点优先）

- **【续】ADP 全国就业报告（今天盘前已 SHORT，本档不再短推）：** 官方新闻稿 [ADP National Employment Report: Private-Sector Employment Increased by 76,000 Jobs in November](https://mediacenter.adp.com/2026-12-02-ADP-National-Employment-Report-Private-Sector-Employment-Increased-by-76,000-Jobs-in-November) 本档再核 HTTP 200，页面注释仍为 `ITEMDATE: 2026-12-02 08:15:00 EST`，私营部门 11 月 +76,000，10 月由 86,000 下修至 67,000，基本薪酬同比 +3.3%、总薪酬同比 +4.8%，下期 2027-01-06 08:15 ET。数字与节点未变。这不是劳工统计局非农，也不是联储利率决议。禁止因同一印发再短推。
- **【续】GDPNow 3.1%：** 亚特兰大联储官网仍为 **3.1%**，**Updated: December 01, 2026**，**Next update: December 08, 2026**。幻灯片 Last-Modified 仍 **2026-12-01 15:55:09 GMT**，模型表仍 **2026-12-01 16:13:58 GMT**（HEAD / GET 一致）。已在此前短推，本档标续。
- **【续，不升格】BLS 县区就业与工资（2026 年第二季度，USDL-26-1745）与都会区就业失业（2026 年 10 月，USDL-26-1746）：** 已在第二档 10:00 ET 核到官方印发并记录数字。本档再核官方稿仍在，数字未变；不是非农。非农（Employment Situation）官方日程仍为 **12/04 08:30 ET**，本档 `empsit.htm` HTTP 200，未到点。标续，不升格。
- **【续，不升格】EIA 每周石油库存（WPSR）：** 已在第二档核到 [`ir.eia.gov/wpsr/overview.pdf`](https://ir.eia.gov/wpsr/overview.pdf) HTTP 200，Table 1 为 **Week Ending 11/27/2026**（商业原油 422.2，+3.3；战略石油储备 270.5，−3.0；汽油 218.8，+1.1；馏分油 106.8，+1.2，百万桶）。本档再开同一 PDF，周截止与库存数字未变。官网页 `highlights.pdf` 仍非本周文件（可见文本仍为更早周次），dnav / 登陆页日期栏问题与第二档相同，不以过期 highlights 覆盖已核 overview。例行周报，标续，不升格。媒体转述库存或海湾航运/油价，不够单独抬。
- **【续】ISM 制造业 PMI 11 月 55.4、S&P 全球美国制造业 PMI 11 月 53.8：** 12/01 已 SHORT，标续。ISM 服务业日历页本档仍 400，部分页为空壳/拦截，**不能把媒体猜测的服务业 PMI 当成已印发**。
- **【续】JOLTS 十月职位空缺：** 官方印发为 12/01 10:00 ET，不在本窗，不抬。
- **【续】EIA PMM：** 官网页仍为 With Data for September 2026，Release Date: December 1, 2026，Next Release Date: January 4, 2027，续看不抬。
- 联邦公报 publication_date=2026-12-02 仍为感恩节公告、叙利亚武器资格与人口贩运相关总统文件及例行 Notice（documents count=68，与第二档相同），不是利率决议或宏观数据印发；Public Inspection 带 `[is]` 的 12/02 路径本档仍失败（500）；`available_on=2026-12-02` 现为 120 条（第二档为 116），条目日期多为 12/03，只记不抬。Fed RSS 本窗 0 条；12/02 货币政策/其他/执法/银行监管新闻稿与讲稿/证词探测均为 404。联储 12 月日程可见例行统计（含 Commercial Paper、H.15 等按日印发），不是 FOMC 决议；FOMC 会议为 **12/08–12/09**。这不是联储利率决议。MBA.org 本档仍被 Cloudflare 拦截，不能核为官方印发。
- 市场媒体（英伟达国会问询、油价/航运、Buffett 投资语录等）只作线索，无对应新的重大官方宏观印发，不够抬。价量不够抬。

## 2. 持仓（本窗；硬事件优先）

- **EDGAR：** 本档脚本窗口 10:39–12:20 ET（受理时间转到 ET）。持仓 IBKR / INTC / NOK / SPCX **0** 条新申报。`material_new_holding_event` = false。
- **IBKR：** IR 主页本档 200，可见 Monthly Brokerage Metrics **December 1, 2026**（11 月指标，已报，标续）；12/8 高盛预告标续。press-releases.php 软 404。无本窗新官方稿。
- **INTC：** intel.com 新闻稿列表 200，最新可见仍为 **Nov 23, 2026**「Participate in Upcoming Investor Conferences」；newsroom.intel.com 403。无新官方稿。RTH 约 −4.1% 为价量，不够抬。Yahoo/Google 新闻见 Tesla/Intel 代工等媒体转述，无本窗可引用的官网硬声明或 8-K。
- **NOK：** 新闻室与 releases 列表仍近空/404。已报 Utility Connect、2027 财务日历、NeysA、AI-RAN 官网稿标续。无本窗新的可引用官网硬声明或 6-K/8-K。
- **SPCX / SpaceX：** IR Trump Account 官方 PDF Last-Modified 仍为 **Wed, 25 Nov 2026 19:15:25 GMT**（HEAD 与 GET 一致），已 SHORT，标续。`spacex.com/updates` 本档 200，可见正文几乎为空；IR 首页 200，详情/新闻列表软 404。FCC DA-26-1273 已 SHORT，标续。无新官方 8-K 或硬声明。媒体侧 Trump Account、轨道数据中心、并购传闻只记不抬。
- 期权只挂在标的下，不单独做期权 ATR。本档快照无期权行。

## 3. 选股（摘记，不抬持仓）

- EDGAR 本档命中 19：JPM **424B2×10、FWP×5、424B3×2**（例行定价补充/事实说明书，只记不抬）。
- **AES 8-K（选股，不抬持仓）：** 第一档已记 12/02 09:28 ET 的 **25-NSE**。本窗官方 8-K 两份，确认私有化交割，不是持仓事件。[0001140361-26-046489](https://www.sec.gov/Archives/edgar/data/874761/000114036126046489/0001140361-26-046489-index.htm) 受理 **10:53 ET**，事项 2.01 / 3.01 / 3.03 / 5.01 / 5.02 / 5.03 / 7.01 / 9.01：2026-12-02 交割，Horizon Merger Sub 并入 The AES Corporation；每份普通股兑换 **15.00 美元现金**（不计息）；另有已披露的 stub period 股息 **0.06369 美元/股**，2026-12-07 派发、股权登记日 2026-12-01。买方财团为 Global Infrastructure Partners（BlackRock 旗下）、EQT Infrastructure VI、CalPERS 与 Qatar Investment Authority。新董事会任命 Ricardo Manuel Falú 为总裁兼首席执行官，Andrés Gluski 改任董事长。公司已通知纽交所并请其提交 Form 25；8-K 写明交割日开盘前已暂停交易，摘牌于 Form 25 提交后 10 日生效。附件新闻稿宣布 AES 成为私有公司。[0001140361-26-046491](https://www.sec.gov/Archives/edgar/data/874761/000114036126046491/0001140361-26-046491-index.htm) 受理 **11:11 ET**，事项 7.01：纽交所已提交 Form 25，公司预计 **2026-12-12** 摘牌，并拟于 **2026-12-14** 提交 Form 15 中止报告义务；在 Form 15 与 2026 年 10-K 之后不再向 SEC 定期报告，拟在 aes.com 提供类似披露；子公司 IPALCO、DPL、AES Ohio 拟继续自愿提交定期报告。Yahoo 本档 **没有** AES 周三 1 分钟成交棒，`regularMarketTime` 仍为 **2026-12-01 16:00 ET**（15.04 / prev 15.03），**不能当成周三现价**，与「开盘前暂停交易」的官方表述一致。选股记入，**不抬持仓、不短推**。
- 选股价量摘记：SNDK 约 **87.56（−6.73%）**，NVDA 约 **151.41（−3.20%）**，仅为价量/媒体背景，不够抬。
- 媒体侧英伟达国会问询、Buffett 投资语录等只作背景，无本窗持仓硬事件，不抬。

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明：EDGAR 持仓新申报 0；SpaceX IR Trump Account 与 PDF Last-Modified 未变，已 SHORT，标续；FCC DA-26-1273 无新可引用官方节点，标续；NOK 已报官网稿标续；IBKR 11 月指标与 12/8 预告及 12/01 已见新闻稿标续；INTC 新闻稿列表最新可见仍为 11/23；RTH 价量不够抬。AES 私有化交割 8-K 属于选股，不构成持仓硬事件。）
- `major_macro` = **false**（ADP 11 月全国就业报告已在今天盘前 SHORT，ITEMDATE 仍为 08:15:00 EST，本档标续、不再短推；这不是联储利率决议，也不是 BLS 非农。GDPNow 3.1% / Updated Dec 01 / Next Dec 08 已 SHORT，幻灯片与模型表 Last-Modified 未变，标续。ISM 55.4 与 S&P 53.8、JOLTS、PCE/GDP、EIA PMM 均标续或只记。第二档已核的 BLS 县区/都会区就业与 EIA 例行每周石油库存本档再核未变，继续只记、不升格。联邦公报 12/02 文件与 PI 为例行/总统文件，不够抬。Fed RSS 本窗 0。开盘后价量、期货、VIX、油价与外围媒体不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）
- `wake_parent` = **false**
- 盘中突发若需区间价量分析，可按既有口径手动重跑区间档；本档只做盘中新闻。

---

### 数据源与方法备注

- 触发 2026-12-02T16:41:46.283Z ≈ 11:41:46 ET / 00:41:46 HKT，较 :34 约晚 7 分 46 秒，late_seconds=466，**lateMinutes=0，OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，10:39–12:20 ET 12/02，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 19 条（JPM 例行 17 + AES 8-K 2），读取 67/67，缺失 0、错误 0。
- 官方抓取主脚本加补抓与 FR/AES 补核合计 200×123、403×11、404×42、500×3、503×1、400×1、505×1（共 182 次）。SpaceX 官方 PDF Last-Modified 未变；GDPNow 资产头 200、LM 未变；ADP 官网稿再核 200，ITEMDATE 未变。Exa 未用。
- 个股与指数 1 分钟已见 12/02 开盘后成交（约 11:46–11:48 ET），不是 IB Gateway 估值；持仓股数为 10/10 快照。周二收盘与第一、第二档价仅作对照。Yahoo 78/78。期货约 11:38 ET，VIX/TNX 约 11:33 ET，时点已在正文标明。
- ADP、GDPNow 3.1%、ISM 55.4 与 S&P 53.8、JOLTS、PCE/GDP、FCC DA-26-1273、SpaceX IR Trump Account、IBKR 11 月指标与 12/8 预告、NOK 已报稿、EIA PMM、第二档已核 BLS 县区/都会区与 EIA WPSR → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-03 约 00:53 HKT · #134 盘中新闻第三档（定时·部分降级·三台离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·12/02 周三常规完整交易日·SILENT） · 只读

# 盘中新闻（持仓+选股+关注）· 2026-12-02 周三第二档（常规完整交易日）

> 降级说明：ListMachines 约 23:38 HKT 开工再查、约 23:45 HKT 成稿前再核：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连**。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（`/tmp/finnhub_key.txt` 不存在；三台离线，未从钥匙串或 git 历史恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）符号 **78/78**。本档已开盘，持仓与主要指数均有 **周三 RTH 1 分钟成交**（主采集最后棒约 **10:39 ET**），**不能把周二收盘、盘前 1 分钟或第一档约 09:44 ET 的价写成现价**。EDGAR **67/67**（NRG 首次超时，同窗重试成功、本窗 0 条），命中 25（全部为 JPM 例行 424B2/424B3；其中 09:46–10:00 ET 复核 16 条、10:00 之后 9 条），持仓 0。官方页主脚本加补抓合计 **200×112、403×12、404×42、500×2、000×1、503×1、400×1、505×1**（共 172 次）。SpaceX 官方 PDF Last-Modified 仍为 **2026-11-25 19:15:25 GMT**；`spacex.com/updates` 本档 200 但可见正文几乎为空；IR 详情/列表软 404。newsroom.intel.com 403；intel.com 新闻稿列表 200，与第一档字节相同，最新可见仍为 11/23。Nokia 新闻室/列表 404，已报官网稿 200。IBKR IR 主页 200（12/01 月度指标标续），press-releases.php 软 404；about 新闻页本档 200（第一档曾 Access Denied），最新仍为已报 12/01 稿。MBA.org 本档 403。ISM 服务业日历页 400、部分页为空壳/404，不以媒体猜测 12/02 服务业 PMI。BLS 县区工资与都会区就业 **已核到官方印发**（10:00 ET，USDL-26-1745 / USDL-26-1746），记录数字但**不升格为 major_macro**。EIA 每周石油库存：**已核到官方 PDF**（`ir.eia.gov/wpsr/overview.pdf` 本档 200，数据周截止 11/27/2026；第一档同址 403），例行周报记录、**不升格**；WPSR 登陆页日期栏仍由脚本填充、历史归档链接仍止于 11/25，dnav 表仍写 Release Date 11/25、Next 12/2。本窗无新的持仓硬事件、无新的重大官方宏观（例行县区/都会区就业与例行石油周报不够升格），故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 第二档；timing exact / lateMinutes 0）· 运行时刻 2026-12-02 23:38–23:46 HKT / 10:38–10:46 ET
触发：2026-12-02T15:35:09.502Z ≈ 10:35:09 ET / 23:35:09 HKT，较 :34 约晚 **69 秒**（late_seconds=69），仍属盘中第二档（约 22–23 点 :34 HKT 的第二小时），**OBS-036 / SUG-021 勿改 cron**。
窗口：12/02 约 **09:44/09:46 ET → 约 10:39/10:41 ET**（第一档行情/官网约止于 09:44/09:46 ET，其 EDGAR/RSS 脚本截止曾用到 10:00 ET；本档触发 10:35:09 ET，行情主采集约 10:39 ET，官方主脚本收工约 10:41:42 ET / 23:41:42 HKT，EDGAR 扫至脚本上限 11:20 ET、实际最晚命中 10:34 ET；09:46–10:00 ET 已复核，已报事项标续，不重抬）。12/02 为**完整常规交易日**，09:30 ET 已开市。

行情口径：**2026-12-02 周三为完整常规交易日，不是休市，也不是提前收盘日**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 确认 **Thursday, November 26, 2026** 感恩节休市；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘；下一档提前收盘为 **Thursday, December 24, 2026**，圣诞节 **Friday, December 25** 休市；**未见 12/02 假期或提前收盘**。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同列 Thanksgiving Day November 26 Closed，Early Close November 27 **1:00 p.m.**，下一档 Early Close 为 December 24、Christmas Day December 25 Closed。盘前/第一档已报周二收：IBKR **76.00**、INTC **62.54**、NOK **8.145**、SPCX **137.50**。第一档 RTH 约 09:44 ET：IBKR **75.99（−0.01%）**、INTC **59.912（−4.20%）**、NOK **7.99（−1.90%）**、SPCX **137.29（−0.15%）**；指数约 09:44 ET 道指 **51233.90（+0.59%）**、标普 **7398.70（−0.07%）**、纳指 **24625.16（−0.71%）**。**本档现价用周三 RTH 成交**（Yahoo 1 分钟 includePrePost / regularMarket，约 **10:39 ET**），不是周二收盘，不是盘前价，也不是第一档约 09:44 ET 的价：IBKR **77.07（Yahoo chg +1.41%，prev 76.00）**，相对第一档 75.99 约 **+1.42%**，区间 74.42–77.34，成交量 915,509；INTC **59.10（−5.50%）**，相对第一档 59.912 约 **−1.36%**，区间 58.82–61.74，成交量 31,686,108；NOK **7.895（相对周二收盘 8.145 约 −3.07%；Yahoo chg −3.01%，prev 8.14）**，相对第一档 7.99 约 **−1.19%**，区间 7.88–8.02，成交量 13,712,633；SPCX **137.29（−0.15%）**，与第一档约 09:44 ET 的 137.29 四舍五入相同，但本档高点已至 138.78（第一档高点 137.32），区间 135.275–138.78，成交量 16,633,796。指数现价约 10:39 ET：道指 **51200.05（+0.52%，prev 50935.33）**，相对第一档约 **−0.07%**；标普 500 **7386.88（−0.23%，prev 7404.20）**，相对第一档约 **−0.16%**；纳斯达克综指 **24569.67（−0.93%，prev 24800.05）**，相对第一档约 **−0.23%**；均为本档 RTH 棒。股指期货最后 1 分钟棒约 **10:29 ET**：YM=F **51290（+0.61%）**，ES=F **7397.75（−0.24%）**，NQ=F **27267.75（−1.07%）**。十年期美债收益率约 **10:24 ET** 报 **5.064%**（相对 prev 5.054 约 +0.20%）。VIX 约 **10:24 ET** 报 **19.47**（相对 prev 19.26 约 **+1.09%**；本档已见到 09:30 后的 1 分钟棒，价格与第一档约 09:25 ET 的 19.47 相同）。WTI 约 10:29 ET **87.63（+1.41%）**，区间 86.03–88.08。布伦特约 10:29 ET **93.16（+1.06%）**；Yahoo 当日高低 96.55 / 94.45 与最后成交不一致，高低不作可靠区间。黄金期货约 10:29 ET **3665.9（+1.05%）**。开盘后价量、期货、VIX、油价与金价为普通波动，**不够抬**（INTC 约 −5.5% 同样不够单独抬事件）。区间分析可按既有口径手动重跑，本档只做盘中新闻。

上一档：同日 `reports/2026-12-02/intraday-news.md` 盘中第一档 **SILENT**（报告 commit 88079f5 / 全 sha 88079f5df22737f6e8898bc0bee91ba75dd83335；state body 7f9559c；tip body c3d15aa；tip 5ba84e7；tip record 859e328；窗 12/02 约 08:35/08:50–09:44/09:46 ET，EDGAR/RSS 脚本截止曾用到 10:00 ET）。同日盘前新闻 **SHORT**（ADP 11 月全国就业报告官方印发；报告 commit 6c94ef0；tip record aec4b91；窗 12/01 约 17:00–12/02 约 08:35/08:50 ET）。同日 `reports/2026-12-02/intraday-range.md` 收盘后区间（基于 12/01 周二常规收盘·供 12/02 周三，**SILENT**；报告 commit 1fa09a9）。已 SHORT 且本窗无新节点的事项：今天盘前 ADP 11 月全国就业报告（ITEMDATE 仍 08:15:00 EST）；昨天 ISM 制造业 PMI 55.4 与 S&P 全球美国制造业 PMI 53.8；GDPNow 3.1%（Updated Dec 01，Next Dec 08，幻灯片/模型表 Last-Modified 未变）；JOLTS 十月职位空缺（官方印发 12/01 10:00 ET，不在本窗）；11/25 SpaceX IR Trump Account 与 FCC DA-26-1273。本窗已报事项标续，无新的抬升节点。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---:|---|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 `stock_picks.json` 副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148…`）；本档未现场复核；mini 35 只用 | 降级·本地副本 | 64 | 见 universe.json |
| 关注 | 三台离线，本档未能读取；不以 11/25 05:20 HKT 缓存当作本档已读 | 暂不可用 | 0 | — |
| 去重后 | 持仓 ∪ 选股（重叠 SPCX） | 67 | 67 | uni67.txt |

## 1. 宏观（本窗；官方节点优先）

- **【已核官方印发，不升格短推】BLS 县区就业与工资（2026 年第二季度）与都会区就业失业（2026 年 10 月），12/02 10:00 ET：** 第一档时尚未到点。本档打开劳工统计局官方新闻稿均为 HTTP 200，不是媒体转述。[County Employment and Wages — Second Quarter 2026](https://www.bls.gov/news.release/cewqtr.nr0.htm) / [归档 cewqtr_12022026](https://www.bls.gov/news.release/archives/cewqtr_12022026.htm) 文首为 `For release 10:00 a.m. (ET) Wednesday, December 2, 2026 USDL-26-1745`，Last Modified Date: **December 02, 2026**。官方数字：2025 年 6 月至 2026 年 6 月，376 个最大县中 214 个县就业增加；2026 年 6 月全国就业 **1.573 亿**，同比 **+0.5%**（QCEW）；平均周薪全国升至 **1,500 美元**，同比 **+4.5%**。就业同比升幅最大为 Licking, OH（**+4.5%**），降幅最大为 Washington, DC（**−4.1%**）；周薪升幅最大为 Santa Clara, CA（**+19.8%**），降幅最大为 Olmsted, MN（**−6.3%**）。下期 2026 年第三季度定于 **2027-03-03 10:00 ET**。[Metropolitan Area Employment and Unemployment — October 2026](https://www.bls.gov/news.release/metro.nr0.htm) / [归档 metro_12022026](https://www.bls.gov/news.release/archives/metro_12022026.htm) 文首为 `For release 10:00 a.m. (ET) Wednesday, December 2, 2026 USDL-26-1746`，Last Modified Date: **December 02, 2026**。官方数字：10 月全国失业率（未季调）**3.9%**；387 个都会区中 228 个低于该水平、151 个高于、8 个持平；48 个低于 3.0%，4 个至少 8.0%。非农就业同比增加的都会区 **16** 个，基本持平 **371** 个。最低失业率：Cleveland, OH **1.6%**、Bismarck, ND **1.7%**；最高：El Centro, CA **19.5%**、Yuma, AZ **15.2%**。同比就业增加最多：Dallas-Fort Worth-Arlington, TX（**+68,900**）、Los Angeles-Long Beach-Anaheim, CA（**+55,000**）、Minneapolis-St. Paul-Bloomington, MN-WI（**+30,100**）。官方稿另有说明框：因拨款空窗，**2025 年 10 月住户调查未采集且未事后补采**，故本篇不提供通常的 2025-10 至 2026-10 失业率同比变动分析。下期都会区 11 月数据定于 **2026-12-30 10:00 ET**；州就业 11 月数据定于 **2026-12-18 10:00 ET**。这不是劳工统计局就业形势（非农），非农日程仍为 **12/04 08:30 ET**，未到点。**判断：** 已核官方印发并记录数字，但县区工资/都会区就业属于例行细项数据，不像 NFP / CPI / FOMC / ADP 全国就业 / JOLTS / ISM / GDP 那样构成「重大宏观」，**不升格为 major_macro，不短推**。
- **【已核官方印发，不升格短推】EIA 每周石油库存（WPSR），常规约 10:30 ET：** 第一档时登陆页「Release Date / Next Release Date」由脚本填充、历史归档链接止于 **November 25, 2026**，`ir.eia.gov` 摘要 PDF 403，不当作已印发。本档再打开官方页与 PDF：[`ir.eia.gov/wpsr/overview.pdf`](https://ir.eia.gov/wpsr/overview.pdf) **HTTP 200**（第一档同址 403），PDF 标题 Weekly Petroleum Status Report，Creation/ModDate **2026-12-02 05:34:12 HKT**（= 12/01 16:34 ET，符合周三例行预置），Table 1 为 **Week Ending 11/27/2026**。官方库存（百万桶）：商业原油（不含战略石油储备）**422.2**，较上周 418.9 **+3.3（+0.8%）**；战略石油储备 **270.5**，较上周 273.5 **−3.0（−1.1%）**；成品油汽油合计 **218.8**，较上周 217.7 **+1.1（+0.5%）**；馏分油 **106.8**，较上周 105.6 **+1.2（+1.1%）**。同期 [eia.gov WPSR 登陆页](https://www.eia.gov/petroleum/supply/weekly/) 日期栏仍由脚本填充、可见归档链接仍止于 November 25, 2026（未见 12/02 归档页）；官网页 `highlights.pdf` / `table1.pdf` 的 PDF 时间戳仍为 2026-11-26 00:00:07 HKT、Table 1 仍写 Week Ending **11/20/2026**，视为上周文件未替换；dnav 周表仍写 **Release Date: 11/25/2026、Next Release Date: 12/2/2026**，尚未滚动；`ir.eia.gov/wpsr/wpsrsummary.pdf` 本档仍 403。以能打开的官方 overview PDF 为准，确认本窗已有官方周报印发。未见需要单独说明的官方异常声明。**判断：** 例行周报，已记录，**不升格为 major_macro，不短推**。
- **【续】ADP 全国就业报告（今天盘前已 SHORT，本档不再短推）：** 官方新闻稿 [ADP National Employment Report: Private-Sector Employment Increased by 76,000 Jobs in November](https://mediacenter.adp.com/2026-12-02-ADP-National-Employment-Report-Private-Sector-Employment-Increased-by-76,000-Jobs-in-November) 本档再核 HTTP 200，页面注释仍为 `ITEMDATE: 2026-12-02 08:15:00 EST`，私营部门 11 月 +76,000，10 月由 86,000 下修至 67,000，基本薪酬同比 +3.3%、总薪酬同比 +4.8%，下期 2027-01-06 08:15 ET。数字与节点未变。这不是劳工统计局非农，也不是联储利率决议。CNBC RSS 约 10:25 ET 仍见同一转述，不构成新的官方节点，禁止因同一印发再短推。
- **【续】GDPNow 3.1%：** 亚特兰大联储官网仍为 **3.1%** Fourth-Quarter GDPNow Estimate for 2026:Q4，**Updated: December 01, 2026**，**Next update: December 08, 2026**。幻灯片 Last-Modified 仍 **2026-12-01 15:55:09 GMT**，模型表仍 **2026-12-01 16:13:58 GMT**（HEAD / GET 一致）。已在此前短推，本档标续。
- **【续】ISM 制造业 PMI 11 月 55.4、S&P 全球美国制造业 PMI 11 月 53.8：** 12/01 已 SHORT，标续。ISM 服务业通常为每月第 3 个工作日（2026-12-03），本档日历页仍 400，部分页为空壳/404，**不能把媒体猜测的 12/02 服务业 PMI 当成已印发**。
- **【续】JOLTS 十月职位空缺：** 官方印发为 12/01 10:00 ET，不在本窗，不抬。
- **【续】EIA PMM：** 官网页仍为 With Data for September 2026，Release Date: December 1, 2026，Next Release Date: January 4, 2027，续看不抬。
- 非农（BLS Employment Situation）官方日程仍为 **12/04 08:30 ET**，未到点。`bls.gov/schedule/news_release/empsit.htm` 本档请求失败（HTTP 000），不把打不开当成已印发或改期。普查官网日程未见本窗新印发（建筑开支下一档可见为 2027-01-04）；BEA 官网日程下一档仍为 **12/08 08:30 ET** 货物与服务贸易（2026 年 10 月）。MBA.org 本档 403，不能核为官方印发。联邦公报 publication_date=2026-12-02 仍见感恩节公告、叙利亚武器资格与人口贩运相关总统文件及例行 Notice（count=68），不是利率决议或宏观数据印发；Public Inspection 带 `[is]` 的 12/02 路径仍 500；`available_on=2026-12-02` 现为 116 条、条目日期多为 12/03，只记不抬。Fed RSS 本窗 0 条（press_all 最近一条为 12/01 16:00 ET，在本窗之前）；12/02 讲稿/证词探测均为 404。这不是联储利率决议。
- 市场媒体（Buffett 悼念、英伟达国会问询、盘中涨跌直播等）只作线索，无对应新的重大官方宏观印发，不够抬。价量不够抬。

## 2. 持仓（本窗；硬事件优先）

- **EDGAR：** 本档脚本窗口 09:46–11:20 ET（受理时间转到 ET）。持仓 IBKR / INTC / NOK / SPCX **0** 条新申报。`material_new_holding_event` = false。09:46–10:00 ET 复核得 JPM 例行 424B2×16（09:51–09:59 ET）；这些不在第一档正文（第一档实际采集约 09:44，当时最新为 09:43），按本档新见记录，但不抬。10:00 ET 之后另有 JPM 424B2×8 + 424B3×1（10:16–10:34 ET），例行只记。
- **IBKR：** IR 主页本档 200，可见 Monthly Brokerage Metrics **December 1, 2026**（11 月指标，已报，标续）；12/8 高盛预告标续。press-releases.php 软 404。about 新闻页本档 200（第一档曾 Access Denied），可见 12/01 Prediction Markets / Cboe KPI 与 11 月指标，均落在本窗之前、已报，标续。不把本档打得开当成新稿。
- **INTC：** intel.com 新闻稿列表 200，文件与第一档相同，最新可见仍为 **Nov 23, 2026**「Participate in Upcoming Investor Conferences」；newsroom.intel.com 403，`/news-and-events/newsroom` 404。无新官方稿。RTH 约 −5.5% 为价量，不够抬。
- **NOK：** 新闻室与 releases 列表 404。已报 Utility Connect、2027 财务日历、NeysA、AI-RAN 官网稿本档 200，作续。无本窗新的可引用官网硬声明或 6-K/8-K。
- **SPCX / SpaceX：** IR Trump Account 官方 PDF Last-Modified 仍为 **Wed, 25 Nov 2026 19:15:25 GMT**（HEAD 与 GET 一致），已 SHORT，标续。`spacex.com/updates` 本档 200，可见正文几乎为空；IR 首页 200，详情/新闻列表软 404。FCC DA-26-1273 已 SHORT，标续。无新官方 8-K 或硬声明。
- 期权只挂在标的下，不单独做期权 ATR。本档快照无期权行。

## 3. 选股（摘记，不抬持仓）

- EDGAR 本档命中 25，全部为 JPM：**424B2×24、424B3×1**（例行定价补充/初步定价补充，只记不抬）。09:46–10:00 ET 的 16 条不在第一档正文，本档记入但不抬；10:00 之后 9 条同上。第一档已报的 AES 25-NSE（09:28 ET）不在本窗，不重计。
- 媒体侧英伟达国会问询、Berkshire/Buffett 悼念等只作背景，无本窗持仓硬事件，不抬。

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明：EDGAR 持仓新申报 0；SpaceX IR Trump Account 与 PDF Last-Modified 未变，已 SHORT，标续；FCC DA-26-1273 无新可引用官方节点，标续；NOK 已报官网稿标续；IBKR 11 月指标与 12/8 预告及 12/01 已见新闻稿标续；INTC 新闻稿列表最新可见仍为 11/23；RTH 价量不够抬。）
- `major_macro` = **false**（ADP 11 月全国就业报告已在今天盘前 SHORT，ITEMDATE 仍为 08:15:00 EST，本档标续、不再短推；这不是联储利率决议，也不是 BLS 非农。GDPNow 3.1% / Updated Dec 01 / Next Dec 08 已 SHORT，幻灯片与模型表 Last-Modified 未变，标续。ISM 55.4 与 S&P 53.8、JOLTS、PCE/GDP、EIA PMM 均标续或只记。本窗已核到的 BLS 县区工资/都会区就业与 EIA 例行每周石油库存均为官方印发，但属于例行细项/周报，默认记录、不升格为重大宏观；未见需要例外升格的官方异常声明。联邦公报 12/02 文件与 PI 为例行/总统文件，不够抬。Fed RSS 本窗 0。开盘后价量、期货、VIX、油价与外围媒体不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）
- `wake_parent` = **false**
- 盘中突发若需区间价量分析，可按既有口径手动重跑区间档；本档只做盘中新闻。

---

### 数据源与方法备注

- 触发 2026-12-02T15:35:09.502Z ≈ 10:35:09 ET / 23:35:09 HKT，较 :34 约晚 69 秒，late_seconds=69，**lateMinutes=0，OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，09:46–11:20 ET 12/02，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 25 条（JPM 例行 424B2×24 + 424B3×1），读取 67/67（NRG 首次超时后重试成功），缺失 0、错误 0。09:46–10:00 ET 复核 16 条未写入第一档正文，本档记入、不抬。
- 官方抓取主脚本加补抓合计 200×112、403×12、404×42、500×2、000×1、503×1、400×1、505×1（共 172 次）。SpaceX 官方 PDF Last-Modified 未变；GDPNow 资产头 200、LM 未变；ADP 官网稿再核 200，ITEMDATE 未变；BLS 县区/都会区官方稿与 PDF 200；EIA overview PDF 200（第一档 403）。Exa 未用。
- 个股与指数 1 分钟已见 12/02 开盘后成交（约 10:39 ET），不是 IB Gateway 估值；持仓股数为 10/10 快照。周二收盘与第一档约 09:44 ET 仅作对照。Yahoo 78/78。期货约 10:29 ET，VIX/TNX 约 10:24 ET，时点已在正文标明。
- ADP、GDPNow 3.1%、ISM 55.4 与 S&P 53.8、JOLTS、PCE/GDP、FCC DA-26-1273、SpaceX IR Trump Account、IBKR 11 月指标与 12/8 预告、NOK 已报稿、EIA PMM → 本档标续或维持只记，勿再抬。BLS 县区/都会区与 EIA WPSR 已核官方印发，记录但不升格。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-02 约 23:46 HKT · #134 盘中新闻第二档（定时·部分降级·三台离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·12/02 周三常规完整交易日·SILENT） · 只读

---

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
