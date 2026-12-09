# 盘前新闻（持仓+选股+关注）· 2026-12-09 周三

> 降级说明：ListMachines 约 **21:58 HKT 2026-12-09** 当场再查：Mac mini（machineId 072d4fa3-50eb-4a0a-9cbe-791dc8dec7e5）**离线**，MacBook（machineId 6720f21c-8259-4c20-8b58-44e78fdb6418）**离线**，iPhone Duo（machineId 5b285246-18d4-4dfa-a0bc-b02f24f652f6）**离线**。三台离线，**未硬连、未 SSH、未重建 /tmp/asst_get.py**，未用 IBKR MCP。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实时持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`），**本档未现场复核**。Mac mini 35 只名单**不用**。关注列表 **暂不可用**；不以 2026-11-25 05:20 HKT 缓存（follow 空、watch=NOK，NOK 已在持仓）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本盒无密钥文件**（/tmp/finnhub_key.txt 不存在；三台离线，未从钥匙串或 git 历史取回），**未跑** company-news / quote，不伪造计数；本档新闻以 **EDGAR + 公开宏观官网** 为准。Yahoo 1 分钟 includePrePost（BRK.B 按 BRK-B）本档 **79/79**（67 + 12 指数/期货/商品）。持仓 `preMarketPrice` 为空，**周三盘前价以 1 分钟 includePrePost 棒为准，不能把周二收盘或周二盘后 last 写成今日盘前，也不能把空的 preMarketPrice 当成报价**。对照分母用**周二 12/08 官方收**（收盘后区间再核）：IBKR 77.98 / INTC 55.35 / NOK 7.84 / SPCX 135.125。EDGAR **67/67**，命中 90，**持仓 0**。官方页主日志合计 **200×70、403×36、404×37、500×3、400×1**（含 7 个 HEAD）。BLS 官网本档全部 **403**，12 月日程改用 Internet Archive 存档核对。

模式：**盘前新闻**（定时 Mon–Fri 美东 08:35，OBS-036）· 运行与成稿约 2026-12-09 21:58–22:10 HKT / 08:58–09:10 ET
触发：2026-12-09T13:35:47.941Z ≈ 08:35:47 ET / 21:35:47 HKT，较计划点 08:35 ET（13:35:00Z）**晚约 48 秒**；late_seconds≈48，lateMinutes=0，仍属盘前（开盘 09:30 ET）。**OBS-036：如实记录迟到秒数，勿改 cron。**
窗口：12/08 **约 16:06/16:36 ET → 12/09 约 08:35/08:50 ET**（隔夜 + 周三盘前；承接上一成功档 2026-12-09 约 05:36 HKT 收盘后区间的新闻窗终点：触发约 16:06 ET、成稿约 16:36 ET）。脚本 EDGAR 窗 12/08 16:06:00–12/09 08:50:00 ET。前档已 SHORT 或已记、且本窗数字/页面指纹未变的事项标「续」，不重抬、不再短推。
日历（本档再核）：NYSE hours-calendars 2026 年假期表未列 12/09；近期为 **12/24 周四提前收盘 13:00 ET**、**12/25 周五圣诞节休市**。Nasdaq 假期表同：12/24 Early Close 1:00 p.m.、12/25 Closed，无 12/09 休市。本档按 **12/09 周三常规全日交易（09:30–16:00 ET）**。Nasdaq Trader 日历页本档 HTTP 500，未采用。

上一成功档：2026-12-09 约 05:36 HKT 收盘后区间（基于 12/08 周二常规收盘·供 12/09 周三，SILENT），报告 `reports/2026-12-09/intraday-range.md`，report `dfca2ea` / state body `898e583` / tip body `30b8931` / tip `1f5d464` / tip record `7b9f7c9`。`intraday_runs` 已为 156，本档盘前**不改**该计数。

---

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 数量 | 说明 |
| --- | --- | --- |
| 持仓 | 4 | 快照 2026-10-10 05:07 HKT：IBKR 3.5761、INTC 401、NOK 11010、SPCX 1（STK，无期权行）。三台离线未现场读取。 |
| 选股 | 64 | 本地副本 sha256 `dad4b148…`，generated_at 2026-10-04T21:09:08+08:00；未现场复核。 |
| 关注 | 暂不可用 | 三台离线；不以 11/25 05:20 HKT 缓存当作本档已读。 |
| 去重合计 | **67** | 4+64−重叠 SPCX。 |

---

## 1. 宏观（本窗；官方节点优先）

- **日历与日程**：本档核 NYSE / Nasdaq 官网，12/09 周三为常规全日交易。BLS 12 月日程（Internet Archive 存档；BLS 官网本档 403）：**12/08 周二 08:30 AM ET 生产率和成本（修订）第三季度 2026** 已过；**12/09 周三无列**；**12/10 周四 08:30 AM ET CPI 与实际收入（11 月）**。日程页 Last Modified Date 仍为 **December 07, 2026**。BEA 发布日程：下一档为 **12/10 8:30 AM**「Real Personal Consumption Expenditures by State and Real Personal Income by State, 2025」，12/09 无列。Fed 12 月日历页仍列 **FOMC 两日会议 December 8–9**，决议发布时间 **2:00 p.m.**、新闻发布会 **2:30 p.m.**，均在 **9 日**。本档抓取约 08:58–09:04 ET，**决议尚未到点，不把未发布的决议写成已发布**。
- **GDPNow 1.6%【续，12/08 盘中第三档已 SHORT，不再短推】**：亚特兰大联储专页当前卡片仍为 **1.6%** Fourth-Quarter GDPNow Estimate for 2026:Q4，**Updated: December 08, 2026**，**Next update: December 09, 2026**。幻灯片 Last-Modified 仍为 **Tue, 08 Dec 2026 15:59:41 GMT**，与收盘后区间档相同。**12/09 更新尚未出现**，标续。
- **FOMC 12/08–12/09【即将，非本窗印发】**：Fed press_all 最新仍为 **Fri, 4 Dec 2026 21:30:00 GMT**（12/04 16:30 ET）First Bancorp 申请批准；货币 RSS 最新仍为 **11/24** 贴现率会议纪要；讲话 RSS 最新仍为 **11/30** Bowman。12/08、12/09 货币/其他/执法/银行监管新闻稿探测路径均 **404**。本窗无新联储决议或讲话印发。
- **BLS 11 月就业形势 USDL-26-1747、白宫 H.R. 2347、ADP 11 月 +76,000、ISM、初请【续，已 SHORT，不再短推】**：BLS 官网本档 403，未能直接再读；未见新官方打印点，标续。
- **EIA NGS【续，只记不抬】**：仍为截至 November 27, 2026 当周，Released December 3, 2026，Next Release December 10, 2026；Last-Modified 仍为 `Thu, 03 Dec 2026 14:36:41 GMT`。
- **H.4.1【续，只记不抬】**：现行页标题仍为 **December 03, 2026**；`h41_20261210.htm` 404（下次 12/10）。Fed CP 仍为 Data as of December 7, 2026 / Posted December 8, 2026。
- **联邦公报【只记不抬】**：12/09 公开审查（PI）count **132**，`regular_filings_updated_at` 为 **2026-12-09 08:45 ET**，`special_filings_updated_at` 仍为 **2026-12-08 16:15 ET**。收盘后区间档当时写 12/09 PI 与 documents 为 0，本档是今早 08:45 ET 例行批次出现之后。新增多为信息收集、适航指令、渔业、反倾销行政复审通知等例行项。前档已记的 **2026-25027** BIS 叙利亚出口管制最终规则（PI filed 15:00 ET 12/08）与 **2026-25135** HHS 期限延长（16:15 ET 12/08）仍在该 PI 列表中，标续。12/09 正式刊登 documents 可见总统文件「National Pearl Harbor Remembrance Day, 2026」、加州地名 John Wayne、CFTC「Prediction Markets; Public Interest Determinations」等，**非 CPI/就业/利率决议级宏观数据**，只记不抬。
- **白宫 / 财政部【续】**：白宫新闻列表最新仍为 **December 8, 2026** 第一夫人儿童医院稿等，前档已记。财政部新闻列表最新仍为 12/08 Bessent「Operation Economic Outcast」讲话稿，标续。
- 指数与风险资产（Yahoo；周二官方收用日K，周三盘前用 1 分钟 includePrePost，时间为抓取所见最后一根）。股指现货无周三盘前棒，停在周二官方收：道指 **50,738.80**、标普 **7,257.08**、纳指 **24,026.11**。股指期货周三约 08:49 ET：YM=F **50,635**（周二 16:00 棒 50,763，约 −0.25%）、ES=F **7,254.0**（周二 16:00 棒 7,258.25，约 −0.06%）、NQ=F **26,644**（周二 16:00 棒 26,691.75，约 −0.18%）。**^VIX** 周三约 08:44 ET **21.83**（周二日K收 21.83）。十年期美债（^TNX）周三约 08:44 ET **4.975**（周二收 5.004）。WTI（CL=F）周三约 08:49 ET **82.84**（周二 16:00 棒 82.22，约 +0.75%）；布伦特（BZ=F）**88.81**（周二 16:00 棒 90.70，约 −2.08%）。CNBC RSS 本窗标题包括 08:48 ET「Stock futures slip as traders await Fed interest rate decision」、08:10 ET「Trump aide Natalie Harp emailed Fed board members to demand interest rate cuts」、22:15 ET 12/08「Trump demands lowest rates…ahead of Fed policy verdict」。均为媒体前瞻或政治表态，**不是联储决议印发，价量单独不够抬**。

---

## 2. 持仓公司（本窗）

- **SPCX（Space Exploration Technologies Corp.）【续，已在 12/07 盘前 SHORT】**：EDGAR SPCX 最新申报仍为 **2026-12-07 07:28:24 ET** 受理的 8-K Item 8.01（`0001628280-26-077534`）：特别委员会终止与特斯拉潜在合并评估；**之后无新申报**。SpaceX IR 首页可见正文无新硬稿；IR 列表/详情 404。Trump Account 官方 PDF Last-Modified 仍为 `Wed, 25 Nov 2026 19:15:25 GMT`。媒体续写合并终止、锁定期到期、BNP Paribas 给予 Underperform 等，**无对应发行人 8-K/IR 新稿**，只作线索不抬。周三盘前 1 分钟棒 **132.6597**（08:59 ET），相对周二官方收 **135.125** 约 **−1.82%**；`preMarketPrice` 空。价量单独不够抬。
- **IBKR**：本窗 EDGAR 无新申报（最新仍为 12/02 Form 4）。IBKR 新闻稿列表最新仍为 **December 7, 2026**「Interactive Brokers Adds US Exchange Routing to Overnight Trading…」（前档已记）。活动页本档 200，仍列 **December 8, 2026 Goldman Sachs Financial Services Conference**，属已过日程，不是新稿。媒体有 Robinhood 对比稿，二手。周三盘前 1 分钟棒 **77.89**（08:25 ET），相对周二官方收 **77.98** 约 **−0.12%**。价量单独不够抬。
- **INTC**：本窗 EDGAR 无新申报（最新仍为 11/16 13F-HR）。intc.com 新闻稿列表最新仍为 **Nov 23, 2026**「Intel Corporation to Participate in Upcoming Investor Conferences」。媒体有 PC 疲软、服务器需求等转述，无新 8-K。周三盘前 1 分钟棒 **54.76**（08:59 ET），相对周二官方收 **55.35** 约 **−1.07%**。价量单独不够抬。
- **NOK**：本窗 EDGAR 无新 6-K（最新仍为 **2026-12-08 12:26:54 ET** 6-K `0001104659-26-135481`，12/08 盘中第二档已只记的自有股例行公告，标续）。媒体 12/09 03:00 ET 起有 Nokia / SK Telecom / NVIDIA RAN Digital Twin 合作转述；Nokia 新闻室本档 403，**未见对应新 6-K**，只作线索不抬。周三盘前 1 分钟棒 **7.91**（08:59 ET），相对周二官方收 **7.84** 约 **+0.89%**。价量单独不够抬。

**持仓四只本窗 EDGAR 申报 0；无新的持仓官方硬事件。**

---

## 3. 选股摘记（不构成持仓短推）

- **FNV 6-K**（2026-12-08 17:30:48 ET 受理，`0001104659-26-135643`，附件新闻稿 12/08）：Franco-Nevada 宣布与 Rio Tinto 签订 **27.5 亿美元**白银流量协议，标的为 Rio Tinto 犹他州 Kennecott 铜矿（含 Bingham Canyon）所产白银，交割时支付预付款。选股侧，只记不抬。
- **D 8-K Item 7.01/8.01/9.01**（2026-12-08 21:21:53 ET 受理，`0001193125-26-491306`）及 **D/NEE 425**（18:49:26 ET `0001104659-26-135665`；21:26:43 ET `0001193125-26-491309`）：NextEra Energy 与 Dominion Energy 就南卡罗来纳达成协议与和解约定，拟在合并完成时提前结束 V.C. Summer 附加费等；股东出资的客户利益 **4.99 亿美元**。选股侧合并进程，只记不抬。
- **CEG 8-K Item 5.02/9.01**（2026-12-09 07:01:13 ET 受理，`0001868275-26-000125`）：任命 Daniel L. Eggers 为总裁兼首席运营官，**2027 年 1 月 1 日**生效；Joe Dominguez 继续任董事长兼首席执行官。选股侧人事，只记不抬。
- **META 8-K Item 5.02**（2026-12-08 16:38:52 ET 受理，`0001628280-26-077948`）：董事会 12/03 决定首席技术官 Andrew Bosworth 不再需要按证券交易法规则被指定为「officer」，即时生效；其仍担任首席技术官。选股侧技术性指定变更，只记不抬。
- **AMD 8-K Item 5.02**（2026-12-08 16:09:08 ET，`0000002488-26-000223`）：收盘后区间档已记 Papermaster 任总裁兼 CTO，标续。
- **内部人/例行（只记）**：TSM Form 4 ×30（12/09 06:19–06:39 ET）；MSFT Form 4 ×12（12/08 18:05–18:10 ET）；JPM 424B2 ×17、424B3 ×18、Form 3 ×1；COST Form 4、ETR Form 4、TSLA Form 4、AMAT Form 5 各 1。均为例行。

---

## 4. 推送判断

- material_new_holding_event = **false**（持仓四只本窗 EDGAR 0；SPCX 8-K 已在 12/07 盘前 SHORT，之后无新官方后续，媒体转述与锁定期/分析师观点标续；NOK 6-K 自有股为第二档已只记；IBKR / INTC / NOK 官网无本窗新硬声明。盘前涨跌单独不够抬。）
- major_macro = **false**（GDPNow 1.6% / Updated Dec 08 / Next Dec 09 尚未更新，第三档已 SHORT，标续；FOMC 决议在 12/09 14:00 ET，本档约 09:04 ET 未发布；BLS 12 月日程 12/09 无列，CPI 在 12/10 08:30 ET；联邦公报今早 08:45 ET 例行批次与 12/09 见报的纪念日/地名/CFTC 预测市场规则不属重大宏观数据；白宫/财政部/EIA/Fed CP 未变。期指小幅走低、布伦特约 −2%、媒体转述特朗普方面要求降息，价量与二手媒体单独不够抬。）
- should_push_user = **false**
- wake_parent = **false**
- 判定：**SILENT**，不短推峰哥，不写「无变化」填充。

盘中突发提示（不构成本档短推）：今日 **FOMC 12/08–12/09** 决议 **2:00 p.m. ET**、新闻发布会 **2:30 p.m. ET**；GDPNow 官网写今日更新，截至本档未出现；BLS **12/10 08:30 ET** CPI。

---

### 数据源与方法备注

- 触发 2026-12-09T13:35:47.941Z ≈ 08:35:47 ET / 21:35:47 HKT，较 08:35 **晚约 48 秒**，lateMinutes=0，仍在盘前；**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑，不伪造计数。
- EDGAR（data.sec.gov submissions；受理时间转 ET；窗 12/08 16:06–12/09 08:50 ET）：读取 **67/67**，缺失 0、错误 0，命中 **90**。持仓 **0**。选股：TSM 4 ×30、JPM 424B3 ×18 / 424B2 ×17 / Form 3 ×1、MSFT 4 ×12、D 425 ×2 / 8-K ×1、NEE 425 ×1、FNV 6-K ×1、CEG 8-K ×1、META 8-K ×1、AMD 8-K ×1、COST 4、ETR 4、TSLA 4、AMAT 5。
- BLS：官网本档 403；12 月日程改用 Internet Archive 存档核对，不把 403 失败页编成事实。
- Yahoo 行情：79/79。周三盘前以 1 分钟 includePrePost 棒为准（约 08:25–08:59 ET）；对照分母为周二 12/08 官方收 IBKR 77.98 / INTC 55.35 / NOK 7.84 / SPCX 135.125。指数现货无周三盘前棒。1 分钟 16:00 棒与日K官方收在 INTC/SPCX 上有细微差别，分母采用日K官方收。
- 官方宏观与持仓 IR 以官网/SEC 为准；媒体只作线索。
- 未改 cron、未合并 main、未下单、密钥未写入仓库或报告。`intraday_runs` 保持 156。

生成：2026-12-09 约 22:10 HKT · #134 盘前新闻（定时·部分降级·三台离线不硬连·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67 持仓 0·GDPNow 1.6% 续·FOMC 决议 12/09 14:00 ET 未发布·SILENT）
