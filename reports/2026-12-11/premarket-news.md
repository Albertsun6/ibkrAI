# 盘前新闻（持仓+选股+关注）· 2026-12-11 周五

> 降级说明：ListMachines 约 **21:40 HKT 2026-12-11** 当场再查：Mac mini（machineId 072d4fa3-50eb-4a0a-9cbe-791dc8dec7e5）**离线**，iPhone Duo（machineId 5b285246-18d4-4dfa-a0bc-b02f24f652f6）**离线**，MacBook Pro（machineId 6720f21c-8259-4c20-8b58-44e78fdb6418）**在线**。沿用前档口径「引擎在 mini 上，MacBook 在线也不用 MacBook Gateway」：历史脚本/报告中未见之前档位用过的 MacBook 只读持仓/关注读取路径，**未用 MacBook，未硬连、未 SSH、未重建 /tmp/asst_get.py**，未用 IBKR MCP。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实时持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`），**本档未现场复核**。Mac mini 35 只名单**不用**。关注列表 **暂不可用**；不以 2026-11-25 05:20 HKT 缓存（follow 空、watch=NOK，NOK 已在持仓）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本盒无密钥文件**（/tmp/finnhub_key.txt 不存在；未从钥匙串或 git 历史取回），**未跑** company-news / quote，不伪造计数；本档新闻以 **EDGAR + 公开宏观官网** 为准。Yahoo 1 分钟 includePrePost（BRK.B 按 BRK-B）主采集 **79/79**，约 21:46 HKT 再核 **79/79**（67 + 12 指数/期货/商品）。持仓 `preMarketPrice` 为空，**周五盘前价以 1 分钟 includePrePost 棒为准**。对照分母用**周四 12/10 官方收**（今晨收盘后区间档）：IBKR 77.33 / INTC 53.28 / NOK 7.538 / SPCX 139.22。EDGAR **67/67**，脚本窗命中 33，**持仓 0**；约 21:46 HKT 再核仍 33 条，无新增。官方页主日志合计 **169 行：200×85、403×39、404×42、500×1、400×1、000×1**（含 7 个 HEAD：200×2、403×5；000 为 Fed H.10 页 TLS 失败）。**BLS 官网本档全部 403**（首页、12 月日程、CPI、PPI、就业报告等，加浏览器请求头重试仍 403），不把 403 页编成事实；BLS 12 月日程沿用**今晨 05:00 HKT 收盘后区间档保存的官方快照**（该档 200，Last Modified Date December 07, 2026）。

模式：**盘前新闻**（定时 Mon–Fri 美东 08:35，OBS-036）· 运行与成稿约 2026-12-11 21:39–21:50 HKT / 08:39–08:50 ET
触发：2026-12-11T13:37:54.571Z = 08:37:54 ET / 21:37:54 HKT，较计划点 08:35 ET（13:35:00Z）**晚约 174 秒**；late_seconds≈174，lateMinutes=0，仍属盘前（开盘 09:30 ET）。**OBS-036：如实记录偏差秒数，勿改 cron。**
窗口：12/10 **约 16:03/16:10 ET → 12/11 约 08:35/08:50 ET**（隔夜 + 周五盘前；承接上一成功档 2026-12-11 约 05:00 HKT 收盘后区间的新闻窗终点：触发约 16:03 ET、成稿约 16:10 ET）。脚本 EDGAR 窗 12/10 16:03:00–12/11 08:50:00 ET。前档已 SHORT 或已只记、且本窗数字/页面指纹未变的事项标「续」，不重抬、不再短推。
日历（本档再核）：NYSE hours-calendars（200）未列 12/11 休市；近期为 **12/24 周四提前收盘 13:00 ET**、**12/25 周五圣诞节休市**。Nasdaq 假期表（200）同：12/24 Early Close 1:00 p.m.、12/25 Closed。本档按 **12/11 周五常规全日交易（09:30–16:00 ET）**。

上一成功档：2026-12-11 约 05:00 HKT 收盘后区间（基于 12/10 周四常规收盘·供 12/11 周五，SILENT），报告 `reports/2026-12-11/intraday-range.md`，report `446e659` / state body `566adb8` / tip body `765fdf7` / tip `c1d7490` / tip record `3192fa9`。`intraday_runs` 已为 168，本档盘前**不改**该计数。

---

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 数量 | 说明 |
| --- | --- | --- |
| 持仓 | 4 | 快照 2026-10-10 05:07 HKT：IBKR 3.5761、INTC 401、NOK 11010、SPCX 1（STK，无期权行）。mini 离线，MacBook 在线但无之前档位用过的只读持仓路径，未现场读取。 |
| 选股 | 64 | 本地副本 sha256 `dad4b148…`，generated_at 2026-10-04T21:09:08+08:00；未现场复核。 |
| 关注 | 暂不可用 | mini 离线；不以 11/25 05:20 HKT 缓存当作本档已读。 |
| 去重合计 | **67** | 4+64−重叠 SPCX。 |

---

## 1. 宏观（本窗；官方节点优先）

- **Fed H.4.1 资产负债表【本窗新发布，周四 16:30 ET 例行，只记不抬】**：现行 H.4.1 页已更新为 **Release Date: December 10, 2026**（上一档收盘后区间时仍为 December 03, 2026，当时未到点）。截至 **12/09 周三**当周平均：总资产 **6,695,181**（百万美元，较前周 +5,332）；持有证券 6,471,410（+5,731），其中国债 4,599,472（+5,730）；逆回购 332,328（−2,069）；流通中现金 2,518,550（+2,705）；财政部一般账户（TGA）**867,519（−95,181）**；准备金余额 **2,992,295（+86,873）**。每周例行统计，无政策信号。
- **BLS 周五无印发【按官方日程快照】**：本档 BLS 各页 403；今晨收盘后区间档保存的 BLS 12 月官方日程快照中，**12/11 周五无 BLS 发布**，下一项为 **12/15 周二 08:30 AM PPI（11 月）**，其后 12/16 10:00 AM 雇主成本指数（2026:Q3）。本窗未见 BLS 新印发的官方原文。
- **BEA【无本窗新发布】**：BEA 日程页「Page last modified on 12/11/26」（仅日期刷新），下一档为 **12/18 8:30 AM**「U.S. International Transactions and Investment Position, 3rd Quarter 2026」；BEA 首页仅「Page last modified」由 12/10 变 12/11，当前发布仍为 12/10 州级年度数据（前档已只记）。
- **BLS 11 月 CPI【续，12/10 盘前已 SHORT，不再短推】**：USDL-26-1764；总体环比 −0.1%、同比 +3.7%，核心环比 +0.2%、同比 +2.9%。本档 CPI 页 403，未重读，沿用前档官方数字。
- **FOMC 12/08–12/09 决议【续，12/09 盘中第六档已 SHORT，不再短推】**：12–0 将联邦基金利率目标区间上调 1/4 至 4%–4.25%。Fed press_all、press_monetary、讲稿 RSS 与上一档收盘后区间**逐字节相同**：press_all 最新仍为 12/10 11:45 ET 银行资本最终规则新闻稿（第三档已只记，监管类），其后为 12/09 14:00 ET FOMC 声明与 SEP；讲稿 RSS 最新仍为 11/30 Bowman 监管证词。本窗无新理事会政策讲稿。
- **FOMC 12/09 发布会完整文字稿（含问答）【续，12/10 盘中第三档已读全文判续】**：PDF `/mediacenter/files/FOMCpresconf20261209.pdf` 本档 200，Last-Modified 仍 **Thu, 10 Dec 2026 16:26:59 GMT（11:26:59 ET）**，md5 仍 `62461229…`，18 页「Transcript of Chairman Warsh's Press Conference」，与第三至第五档相同，**本窗无变化**。12/09 会议纪要路径 `fomcminutes20261209.htm` 仍 **404**；Fed 12 月日历列纪要发布为 12/30 2:00 p.m.。
- **Atlanta Fed GDPNow 1.5%【续】**：专页可见文本与上一档相同，当前卡片仍为 **1.5%** Fourth-Quarter GDPNow Estimate for 2026:Q4，**Updated: December 09, 2026**，**Next update: December 16, 2026**；跟踪幻灯片 Last-Modified 仍 `Wed, 09 Dec 2026 15:42:26 GMT`，模型数据表仍 `Wed, 09 Dec 2026 15:42:02 GMT`。
- **Fed H.15 / 12 月日历【例行】**：H.15 已更新为 **December 10, 2026** 版（上一档为 12/09 版），为每日例行利率表。Fed 12 月日历相对上一档新增列出 **12/15** Bowman 两项（07:00 预录视频开场、10:00 参院银行委员会证词）与 **12/16** Bowman 在 Yale CEO Summit 讲稿「Monetary Policy and Supervision and Regulation」09:00；**12/11 周五**当日列 **14:00 ET Waller** 大西洋理事会讨论（Payments）与 **14:15 ET Cook** 讲稿「Continuous Improvement in Financial Stability Analysis」，以及 H.8 16:15 ET，均在本档之后，且按题目属支付/金融稳定类。
- **财政部【本窗新见，监管类，只记不抬】**：财政部新闻列表相对上一档新增 **December 10, 2026**「Financial Stability Oversight Council Issues Guidance on Nonbank Financial Company Designations and Releases 2026 Annual Report」（sb0710；上一档列表无此条）：FSOC 一致投票发布非银金融公司认定的最终解释性指引（取代 2023 年指引与分析框架，恢复 2019 年以活动为基础的方法）并批准 2026 年报。属金融监管框架，非宏观数据印发或货币政策决定。
- **白宫【本窗新见，只记不抬】**：news / briefing-room 列表相对上一档新增两条 12/10 稿：**16:28:29 ET** 公告「Protecting Americans from Foreign Extremism」（Proclamations）与 **16:39:08 ET**「Fact Sheet: President Donald J. Trump Protects Americans from Foreign Extremism Entering Our Country」。移民/边境类，非宏观数据。12/10 15:26 ET H.R. 4624 签署与 15:41 ET 汽油价格稿续（上一档已只记）。
- **USTR【本窗新见，只记不抬】**：新闻列表新增 **2026-12-10**「United States Seeks Mexico's Review of Alleged Denial of Workers' Rights at Hansuh Automotive México」，为 USMCA 劳工条款下的个案审查请求，非宏观数据。
- **联邦公报【例行】**：12/11 正式刊登 documents count **115**；12/10 公开审查 count 由上一档 114 增至 **120**（次日刊登批次）；12/11 公开审查 count **0**。12/11 刊登中财政部 3 条为信息收集通知，无宏观数据印发。
- **劳工部初请【续】**：`dol.gov/ui/data.pdf` 与上一档 md5 相同，仍为 12/10 周四版（初请 193,000），下一次为 12/17 周四。
- 指数与风险资产（Yahoo；周四 16:00 棒/官方收为对照；周五盘前用 1 分钟 includePrePost 棒，约 08:31–08:36 ET）：股指现货无周五盘前棒，停在周四官方收：道指 **49,148.59（−3.13%）**、标普 **7,046.57（−2.91%）**、纳指 **23,334.34（−3.03%）**。股指期货周五约 08:36 ET：ES=F **7,053.75**（周四 16:00 棒 7,043.5，约 +0.15%）、NQ=F **26,083**（周四 16:00 棒 25,967，约 +0.45%）、YM=F **49,149**（周四 16:00 棒 49,136，约 +0.03%）。**^VIX** 周五约 08:31 ET **25.76**（周四日线收 26.23）。十年期美债（^TNX）约 08:31 ET **4.903%**（周四 4.929%）。**原油隔夜明显下跌**：WTI（CL=F）约 08:36 ET **77.51**（周四 16:00 棒 81.42，约 **−4.8%**）；布伦特（BZ=F）**83.37**（周四 16:00 棒 89.65，约 **−7.0%**）。黄金（GC=F）约 08:35 ET **3,754.8**。媒体归因（线索，非官方）：CNBC 05:43 ET「Oil prices fall 4% as political shifts in the U.S. and Israel raise hopes of Iran war de-escalation」、06:51 ET「Tech sell-off hits global stocks and oil plunges to multi-month lows」、08:43 ET 直播「Nasdaq futures tick higher as traders try to recover from massive sell-off spurred by AI funding fears」。选股侧盘前：DELL 约 −7.0%（Yahoo 08:22 ET「Dell falls as Nvidia changes AI server sales model」，媒体）；原油下跌对应能源股 COP/XOM/CVX 盘前约 −3%。**价量与媒体归因单独不够抬**。

---

## 2. 持仓公司（本窗）

- **SPCX（Space Exploration Technologies Corp.）【续，已在 12/07 盘前 SHORT】**：EDGAR SPCX 最新申报仍为 **2026-12-07 07:28:24 ET** 受理的 8-K Item 8.01（`0001628280-26-077534`），**之后无新申报**。spacex.com 首页与 updates 与上一档逐字节相同；SpaceX IR 首页/列表可见文本无实质差异（仅版本号变化）；IR 列表/详情 404；Trump Account 官方 PDF Last-Modified 仍为 `Wed, 25 Nov 2026 19:15:25 GMT`。本窗媒体：亚利桑那 500 亿美元 AI 数据中心「获放行」（Yahoo 08:07 ET，前档已记县批准为媒体/地方程序）、SpaceX-Tesla 合并谈判终止的后续分析（07:15 ET、06:00 ET 等）、股份解禁（TipRanks 07:19 ET）、密西西比发电厂噪音投诉（08:27 ET）。**均为媒体转述，未见对应发行人 8-K/IR 新稿**，只作线索不抬。周五盘前 1 分钟棒 **138.39**（08:46 ET 再核），相对周四官方收 **139.22** 约 **−0.60%**；周四盘后 19:59 ET 棒 136.76。`preMarketPrice` 空。价量单独不够抬。
- **IBKR**：本窗 EDGAR 无新申报（最新仍为 2026-12-02 16:01 ET Form 4 `0001381197-26-000165`）。IBKR 新闻稿列表最新仍为 **December 7, 2026**「Interactive Brokers Adds US Exchange Routing to Overnight Trading…」（前档已记）；IR 首页本档 403，IR 列表（`?f=pressReleases`）本档 200（上一档为 Access Denied），最新月度经纪指标仍为 December 1, 2026；活动页最新仍为 December 8, 2026 高盛金融服务会议。周五盘前 1 分钟棒 **77.453**（08:35 ET，该票最后一根盘前棒较早），相对周四官方收 **77.33** 约 **+0.16%**；周四盘后 19:05 ET 棒 76.82。价量单独不够抬。
- **INTC**：本窗 EDGAR 无新申报（最新仍为 2026-11-16 13F-HR）。intc.com 新闻稿列表与上一档逐字节相同，最新仍为 **Nov 23, 2026**「Intel Corporation to Participate in Upcoming Investor Conferences」；intel 新闻室 403。媒体为 Citi 目标价、出口管制压力、估值评论等，无新 8-K。周五盘前 1 分钟棒 **53.62**（08:46 ET 再核），相对周四官方收 **53.28** 约 **+0.64%**；周四盘后 19:59 ET 棒 53.1066。价量单独不够抬。
- **NOK**：本窗 EDGAR 无新 6-K（最新仍为 **2026-12-08 12:26:54 ET** 6-K `0001104659-26-135481`，12/08 已只记的自有股例行公告，标续）。Nokia 新闻室「Latest news」最新仍为 **December 09, 2026**「Nokia and SK Telecom collaborate on RAN Digital Twin using NVIDIA technology…」（前档已见）；可见文本与上一档无差异。周五盘前 1 分钟棒 **7.5484**（08:45 ET 再核），相对周四官方收 **7.538** 约 **+0.14%**；周四盘后 19:58 ET 棒 7.44。价量单独不够抬。

**持仓四只本窗 EDGAR 申报 0；命中并集的公司新闻中无持仓命中；无新的持仓官方硬事件。**

---

## 3. 选股摘记（不构成持仓短推）

脚本窗口 12/10 16:03 ET 起至 12/11 08:50 ET，**67/67**，命中 **33**，**持仓 0**。上一档收盘后区间脚本窗为 12/10 14:30–20:30 ET，但其 EDGAR 读取约在 16:05 ET，报告所记最晚一条为 16:00:25 ET JPM 424B2；本窗 33 条中，JPM 16:05:19 ET（`0001918704-26-038969`）在上一档读取之前受理但未被上一档列出，其余 32 条均在上一档读取之后；为稳妥起见本档将 33 条全部按「本窗新见」列出，均为选股侧：

- **COST 8-K Items 2.02/9.01**（2026-12-10 16:20:01 ET 受理，`0000909832-26-000181`，附件 99.1 新闻稿）：Costco 公布 2027 财年第一季度（截至 11/22 的 12 周）业绩——净销售 **743.6 亿美元**（上年同期 659.8 亿，**+12.7%**）；同店销售总公司 **+11.0%**（美国 +12.2%、加拿大 +5.9%、其他国际 +9.9%），剔除汽油价格与汇率后总公司 **+7.7%**；数字化销售 +19.6%；净利 **25.14 亿美元**，摊薄每股 **5.66 美元**（上年同期 20.01 亿、4.50 美元），其中含股权激励相关税收优惠 0.13 美元/股、3,010 万美元特别股息可由 401(k) 参与者扣除带来的 0.34 美元/股，以及 IEEPA 关税退款净额 0.26 美元/股。选股侧季报，只记不抬。周五盘前 COST 1,069.5（08:27 ET，对照周四收 1,066.32 约 +0.3%）。
- **NVDA Form 4 ×5**（12/10 17:08:39–17:12:07 ET）：Kress（CFO）12/08 获授 RSU 209,946 股；Teter、Shoquist、Parker 各 89,977 股；Gawel（首席会计官）2,214 + 72,160 股；均为零对价 RSU 授予（对应 12/09 8-K 5.02 已记的高管留任安排），例行。**NVDA Form 144**（17:40:27 ET，`0001958244-26-000786`）：CFO Colette Kress 拟售 **34,912 股**，合计市值约 **438.4 万美元**，拟售日 12/10，股份来自 12/09 取得的业绩奖励与 RSU，经纪商 Goldman Sachs。内部人例行，只记不抬。
- **AAPL Form 4**（12/10 18:30:25 ET，`0001140361-26-047716`）：Newstead（SVP、总法律顾问）12/08 按 10b5-1 计划（2026-05-05 采纳）售 2,398 股，均价 350.37 美元。例行。
- **JNJ Form 4 ×3**（12/10 16:08:29、16:11:26、16:12:34 ET）：董事 Pinto、Hewson、Woods 12/08 以递延现金董事酬金取得递延股份单位（DSU），例行。
- **JPM 424B2 ×22**（12/10 16:05:19 ET–12/11 08:35:15 ET）：结构性产品初步定价/定价补充或费用表，例行，只记不抬。

---

## 4. 推送判断

- material_new_holding_event = **false**（持仓四只本窗 EDGAR 0，四只 submissions 最近条无变化；SPCX 8-K 已在 12/07 盘前 SHORT，之后无新官方后续，亚利桑那数据中心、合并谈判终止等为媒体转述；NOK 6-K 自有股为 12/08 已只记；IBKR / INTC / NOK 官网无本窗新硬声明。盘前涨跌单独不够抬。）
- major_macro = **false**（本窗无新的重大官方宏观印发：Fed H.4.1 12/10 版为本窗新发布但属每周例行统计；BLS 日程快照显示 12/11 周五无 BLS 发布（本档 BLS 页 403，未以 403 页作事实）；BEA 无新发布；Fed RSS 三项与上一档逐字节相同，无新理事会政策讲稿；FOMC 决议 12/09 第六档已 SHORT、发布会完整问答文字稿 12/10 第三档已读后判续且本窗 md5 未变、纪要 404；CPI 12/10 盘前已 SHORT 续；GDPNow 1.5% 续；财政部 FSOC 指引为监管类；白宫两条移民/边境类公告、USTR 个案审查、联邦公报例行批次，均只记不抬。原油隔夜约 −5% 至 −7%、周四收盘指数约 −3% 为行情与媒体归因。）
- should_push_user = **false**
- wake_parent = **false**
- 判定：**SILENT**，不短推峰哥。

盘中提示（不另构成短推）：今日 Fed 14:00 ET Waller 讨论（Payments）、14:15 ET Cook 讲稿（金融稳定）、16:15 ET H.8；BLS **12/15 08:30 ET** PPI（11 月）；GDPNow 下次更新 **12/16**。可按需手动重跑区间。

---

### 数据源与方法备注

- 触发 2026-12-11T13:37:54.571Z = 08:37:54 ET / 21:37:54 HKT，较 08:35 **晚约 174 秒**，lateMinutes=0，仍在盘前；**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑，不伪造计数。
- EDGAR（data.sec.gov submissions；受理时间转 ET；窗 12/10 16:03–12/11 08:50 ET）：读取 **67/67**，缺失 0、错误 0，命中 **33**，持仓 **0**。选股：COST 8-K 2.02,9.01 ×1、NVDA Form 4 ×5 / 144 ×1、AAPL Form 4 ×1、JNJ Form 4 ×3、JPM 424B2 ×22。
- BLS：本档全部 403（重试仍 403），不把 403 失败页编成事实；日程沿用今晨区间档保存的官方快照。
- Yahoo 行情：79/79（主采集与再核）。周五盘前以 1 分钟 includePrePost 棒为准（持仓约 08:35–08:46 ET）；对照分母为周四 12/10 官方收 IBKR 77.33 / INTC 53.28 / NOK 7.538 / SPCX 139.22。
- 与上一档收盘后区间 official/ 快照逐文件可见文本比对：有实质差异的为 Fed H.4.1（12/03 → 12/10 版）、Fed H.15（12/09 → 12/10 版）、Fed 12 月日历（新增 12/15、12/16 Bowman 条目）、财政部（新增 FSOC 稿）、USTR（新增 12/10 稿）、白宫 news/briefing/actions（新增 12/10 16:28/16:39 ET 两条）；Fed RSS、GDPNow、Nokia、Intel 新闻稿列表可见文本相同。不把 403/404/500 页编成事实。
- 官方宏观与持仓 IR 以官网/SEC 为准；媒体只作线索。
- 未改 cron、未合并 main、未下单、密钥未写入仓库或报告。`intraday_runs` 保持 168。

生成：2026-12-11 约 21:50 HKT · #134 盘前新闻（定时·部分降级·mini 离线不硬连·MacBook 在线未用·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·BLS 页 403·EDGAR 67/67 命中 33 持仓 0·Fed H.4.1 12/10 版例行·CPI 盘前已 SHORT 续·FOMC 决议续·发布会完整问答文字稿续·GDPNow 1.5% 续·选股 COST 季报 8-K 只记·SILENT）
