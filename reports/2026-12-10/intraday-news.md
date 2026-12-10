# 盘中新闻（持仓+选股+关注）· 2026-12-10 周四第一档

> 降级说明：ListMachines 本档再查：Mac mini（machineId 072d4fa3-50eb-4a0a-9cbe-791dc8dec7e5）**离线**，iPhone Duo（machineId 5b285246-18d4-4dfa-a0bc-b02f24f652f6）**离线**，MacBook Pro（machineId 6720f21c-8259-4c20-8b58-44e78fdb6418）**在线**。沿用前档口径「引擎在 mini 上，MacBook 在线也不用 MacBook Gateway」：历史脚本/报告中未见之前档位用过的 MacBook 只读持仓/关注读取路径，**未用 MacBook，未硬连、未 SSH、未重建 /tmp/asst_get.py**，未用 IBKR MCP。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实时持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`），**本档未现场复核**。Mac mini 35 只名单**不用**。关注列表 **暂不可用**；不以 2026-11-25 05:20 HKT 缓存（follow 空、watch=NOK，NOK 已在持仓）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本盒无密钥文件**（/tmp/finnhub_key.txt 不存在），**未跑** company-news / quote，不伪造计数；本档新闻以 **EDGAR + 公开宏观官网** 为准，媒体只作线索。Yahoo 1 分钟 includePrePost 本档取到持仓 **周四 RTH 棒（约 09:37–09:38 ET）**；AU / GEV / SIG 行情价为空，不补造。对照分母用**周三 12/09 官方收**（日K）：IBKR **79.73**、INTC **57.55**、NOK **7.99**、SPCX **137.98**。**不用** Yahoo 打印的 `chg_pct`（分母不是周三官方收）。EDGAR 主脚本 **63/67**，AU / MPC / SII / WPM 首次 SSL 超时，单独重试均成功且脚本窗内 **0** 条，合计 **67/67**；脚本窗 08:35–10:15 ET 命中 **4**，**持仓 0**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 的第一档；timing exact / lateMinutes 0）· 采集与成稿约 2026-12-10 22:36–22:45 HKT / 09:36–09:45 ET
触发：2026-12-10T14:35:25.208Z = 09:35:25 ET / 22:35:25 HKT，较计划点 22:34 HKT / 09:34 ET（14:34:00Z）约晚 **85.208 秒（1 分 25 秒）**，仍属盘中第一档，**OBS-036 勿改 cron**。
窗口：12/10 约 **08:35/08:50 ET → 约 09:38 ET（本档行情最后棒）**（承接盘前新闻窗口终点约 08:35/08:50 ET；本档 EDGAR 脚本窗 08:35–10:15 ET）。已在盘前 SHORT 或已只记、且本窗数字/页面指纹未变的事项标「续」，不重抬、不再短推。12/10 周四为**完整常规交易日**，09:30 ET 已开市。NYSE / Nasdaq 假期表未列 12/10 休市；近期仍为 **12/24 周四提前收盘 13:00 ET**、**12/25 周五圣诞节休市**。

上一档：2026-12-10 约 21:42 HKT 盘前新闻（ok_degraded SHORT，BLS 11 月 CPI 官方发布），报告 `reports/2026-12-10/premarket-news.md`，report `5c7a66c` / state body `318d69c` / tip body `48043fb` / tip `30e96ec` / tip record `d608246`。origin/claude/reports 与本地一致，为 `d608246`。`intraday_runs` 盘前未改，仍为 162；本档盘中记为 **163**。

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

- **BLS 11 月 CPI【续，盘前已 SHORT，不再短推】**：BLS `news.release/cpi.htm` 本档与盘前**逐字节相同**（md5 `441162833dbdbc62e74c9d55c6e6fa43`）。发布号仍为 **USDL-26-1764**。数字不变：总体 CPI-U 11 月环比 **−0.1%**、同比 **+3.7%**；核心环比 **+0.2%**、同比 **+2.9%**。BLS 首页新闻标题仍为「CPI for all items decreases 0.1% in November; gasoline falls」。首页数据卡片由盘前的「+0.4% in Oct 2026」换成「−0.1% in Nov 2026」，是同一份已发布 CPI 的卡片刷新，**不是新发布**。同日实际收入（USDL-26-1766）盘前已并入，本窗无新稿。CNBC 09:16 ET 仍是「U.S. consumer prices dip in November, but annual rate still 3.7%」，属已报 CPI 的媒体复述。
- **劳工部初请【续，盘前已记例行】**：`dol.gov/ui/data.pdf` 仍为 **8:30 A.M. (ET) Thursday, December 10, 2026** 版。截至 **12/05 当周**季调初请 **193,000**（较前周未修订 181,000 **+12,000**）；4 周均值 **191,750**（−2,250）。劳工部新闻列表本档把该周报提到列表前部，数字与盘前相同，标续。
- **FOMC 12/08–12/09 决议【续，12/09 盘中第六档已 SHORT】**：Fed press_all RSS 与盘前逐字节相同，最新两条仍为 19:00:00 GMT（14:00 ET）的 FOMC 声明与 SEP。讲稿 RSS 与盘前相同，最新仍为 11/30 Bowman。12/09 会议纪要路径 `fomcminutes20261209.htm` 仍 **404**。12/10 货币/其他新闻稿探测路径 `monetary20261210a/b`、`other20261210a` 均 **404**。本窗 Fed / Fed Monetary / Fed Speeches RSS 均为 **0**。
- **FOMC 发布会文字稿【续】**：文字稿 PDF `/mediacenter/files/FOMCpresconf20261209.pdf` 本档 200，Last-Modified 仍为 `Wed, 09 Dec 2026 20:46:44 GMT`，与盘前**逐字节相同**（md5 `d5d772ae31328b22cce3420dcde186b2`）。仍为开场陈述，完整问答未新挂出。
- **Atlanta Fed GDPNow 1.5%【续】**：专页当前卡片仍为 **1.5%** Fourth-Quarter GDPNow Estimate for 2026:Q4，**Updated: December 09, 2026**，**Next update: December 16, 2026**。幻灯片 Last-Modified 仍 `Wed, 09 Dec 2026 15:42:26 GMT`，模型数据表仍 `Wed, 09 Dec 2026 15:42:02 GMT`。
- **特朗普谈联储主席 Warsh【本窗新见媒体，只记不抬】**：CNBC `article:published_time` **2026-12-10T14:24:38Z = 09:24:38 ET**，modified 14:34:22Z = 09:34:22 ET，标题「Trump says Fed Chairman Warsh ‘doesn’t want to take on the board’」。正文为总统周四离开白宫时对记者的口头评论：对周三下午加息表示失望，并说「It's not easy for Kevin. He doesn't want to take on the board」。**不是白宫新闻稿，也不是联储声明或利率决议**。白宫 news / briefing-room 可见文本与盘前相同，最新仍为 12/09。只记不抬。
- **联邦公报公开审查【本窗新见例行批次，只记不抬】**：`available_on=2026-12-10` 的 public-inspection 由盘前 count **0** 变为本档 **112**，112 条的 publication_date 均为 **2026-12-11**（通知 93、规则 14、拟议规则 5），多为会议通知、渔业、能源监管等。12/10 正式刊登 documents count 仍 **132**，与盘前相同。非 CPI / 就业 / 利率决议级数据。
- **BEA / 财政部 / EIA【续】**：BEA 首页可见文本与盘前相同，仍为 12/10 州级实际 PCE 与实际个人收入 2025（盘前已记例行）。财政部新闻列表可见文本与盘前相同，最新仍为 12/09。EIA 首页可见文本与盘前相同。天然气库存：`ir.eia.gov/ngs/ngs.html` 本档 **403**「Access Restricted… may not yet be available, or it may only be accessible during a specific release window」；`eia.gov/naturalgas/weekly/` 可见文本与盘前相同。盘前已记 EIA NGS 下一档为 **12/10 周四 10:30 ET**，本档行情约 09:38 ET，**未到点，不把未发布的库存写成已发布**。
- 指数与风险资产（Yahoo；对照周三 12/09 官方收 / 周三 16:00 棒。价量单独不够抬）：
  - 现金指数 **09:38 ET**：道指 **50,358.29**（周三官方收 50,735.17，约 **−0.74%**，约 −377 点），标普 **7,251.83**（7,258.07，约 **−0.09%**），纳指 **24,125.60**（24,063.38，约 **+0.26%**）。
  - 期货 1 分钟棒最后一根 **09:28 ET**：YM=F **50,245**（周三 16:00 棒 50,843，约 **−1.18%**），ES=F **7,199.75**（7,279.0，约 **−1.09%**），NQ=F **26,561.5**（26,981，约 **−1.55%**）。
  - **^VIX** **22.14**（09:23 ET；周三 16:00 棒 20.56，约 **+7.68%**）。**^TNX** **4.947**（09:23 ET；周三官方收 4.937，约 **+0.20%**）。
  - WTI（CL=F）**82.78**（09:28 ET；周三 16:00 棒 82.29，约 **+0.60%**）；布伦特（BZ=F）**90.53**（周三 16:00 棒 88.08，约 **+2.78%**，与盘前布伦特报价相同）；黄金（GC=F）**3,808.8**（周三 16:00 棒 3,878.1，约 **−1.79%**）。
  - 媒体标题「Dow Sells Off 600 Points On Inflation Data」是对已发布 CPI 之后行情的转述，不是新的官方数据；现金道指本档约 −377 点，不采用媒体点数。

---

## 2. 持仓公司（本窗）

- **IBKR**：本窗 EDGAR 无新申报（最新仍为 **2026-12-02 16:01:05 ET** Form 4 `0001381197-26-000165`）。IBKR 新闻稿列表可见文本与盘前相同，最新仍为 **December 7, 2026** 隔夜交易路由稿（前档已记）。Yahoo / Google 新闻本窗 **0** 条。周四 RTH 1 分钟棒 **79.62**（09:37 ET），相对周三官方收 **79.73** 约 **−0.14%**。价量单独不够抬。
- **INTC**：本窗 EDGAR 无新申报（最新仍为 **2026-11-16** 13F-HR）。intc.com 新闻稿列表可见文本与盘前相同，最新仍为 **Nov 23, 2026** 投资者会议稿。Intel 新闻室本档由盘前 403 恢复 **200**，列表顶部新见 **December 10, 2026**「Etherscape: Breaking Cloud Isolation」（Client Computing，产品说明），**不是 8-K，也不是业绩或指引**，只记不抬。Yahoo 本窗 1 条为代工与 AMD 利润率评论，二手。周四 RTH **56.395**（09:37 ET），相对周三官方收 **57.55** 约 **−2.01%**。价量单独不够抬。
- **NOK**：本窗 EDGAR 无新 6-K（最新仍为 **2026-12-08 12:26:54 ET** 6-K `0001104659-26-135481`，已只记的自有股例行，标续）。Nokia 新闻室可见文本与盘前相同，最新仍为 **December 09, 2026**「Nokia and SK Telecom collaborate on RAN Digital Twin…」。Yahoo / Google 本窗 **0** 条。周四 RTH **7.8815**（09:37 ET），相对周三官方收 **7.99** 约 **−1.36%**。价量单独不够抬。
- **SPCX**：EDGAR 最新申报仍为 **2026-12-07 07:28:24 ET** 8-K Item 8.01（`0001628280-26-077534`），**之后无新申报**；该 8-K 已在 12/07 盘前 SHORT，标续。spacex.com 首页 / updates 与 SpaceX IR 首页可见文本与盘前相同。本窗媒体：Yahoo 评论稿、Florida Today「SpaceX Starship Super Heavy booster to arrive at KSC this weekend」（09:20 ET）。**均为媒体，未见对应发行人 8-K/IR 新稿**，只作线索不抬。周四 RTH **139.976**（09:38 ET），相对周三官方收 **137.98** 约 **+1.45%**。价量单独不够抬。

**持仓四只本窗 EDGAR 申报 0；无新的持仓官方硬事件。**

---

## 3. 选股摘记（不构成持仓短推）

脚本窗 12/10 08:35–10:15 ET，**67/67**（4 只超时后重试成功），命中 **4**，全部为选股 **JPM 424B2**，**持仓 0**：

- JPM 424B2 定价补充（**09:16:32 ET**，`0001918704-26-038871`）
- JPM 424B2（**09:34:46 ET**，`0001193125-26-492755`）
- JPM 424B2 定价补充（**09:35:43 ET**，`0001918704-26-038872`）
- JPM 424B2 初步定价补充（**09:36:15 ET**，`0001918704-26-038873`）

均为结构性产品补充，例行，只记不抬。盘前已记的 NVDA 8-K 5.02 / 10-Q、WAL 8-K 回购、TSM 6-K 月度营收不在本窗，不重复展开。媒体侧 NVDA「黄仁勋 1 美元年薪」是盘前已记 8-K 的转述；「congressional hearing」为媒体前瞻/评论，未见本窗新的发行人申报。

---

## 4. 推送判断

- material_new_holding_event = **false**（持仓四只本窗 EDGAR 0；四只 submissions 最近条无变化。SPCX 8-K 已在 12/07 盘前 SHORT，之后无新官方后续。Intel 新闻室 12/10 Etherscape 为产品说明。开盘后涨跌单独不够抬。）
- major_macro = **false**（BLS 11 月 CPI 已在盘前 SHORT，本档 CPI 发布页与盘前逐字节相同，卡片刷新不是新发布。初请 193,000 续。FOMC 决议第六档已 SHORT，发布会文字稿 PDF 与盘前逐字节相同，纪要仍 404，12/10 联储新闻稿探测 404。GDPNow 1.5% 续，下次更新 12/16。特朗普对记者谈 Warsh 为媒体转述，非官方声明。联邦公报 12/10 公开审查 0→112 为次日刊登的例行批次。EIA 天然气库存 10:30 ET 未到点。）
- should_push_user = **false**
- wake_parent = **false**
- 判定：**SILENT**。无持仓命中、无本窗新的重大宏观，不短推峰哥，不发「无变化」填充。

盘中提示（不另构成短推）：今日 EIA 天然气库存 **10:30 ET**、Fed H.4.1 周四 **16:30 ET**；BLS **12/15 08:30 ET** PPI（11 月）。

---

### 数据源与方法备注

- 触发 2026-12-10T14:35:25.208Z = 09:35:25 ET / 22:35:25 HKT，较 :34 约晚 **85.208 秒**，lateMinutes=0；**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑，不伪造计数。
- EDGAR（data.sec.gov submissions；受理时间转 ET；窗 12/10 08:35–10:15 ET）：主脚本 63/67，重试 AU / MPC / SII / WPM 成功且窗内 0，合计读取 **67/67**，命中 **4**（JPM 424B2 ×4），持仓 **0**。
- BLS CPI 发布页与盘前 md5 相同。FOMC 发布会文字稿 PDF 与盘前 md5 相同。
- Yahoo：股票池 67 只均有返回，其中 AU / GEV / SIG 的 price 为空。持仓周四 RTH 约 09:37–09:38 ET；对照分母为周三 12/09 官方收。
- 官方宏观与持仓 IR 以官网/SEC 为准；媒体只作线索。
- 未改 cron、未合并 main、未下单、密钥未写入仓库或报告。

生成：2026-12-10 约 22:45 HKT · #134 盘中新闻第一档（定时·部分降级·mini 离线不硬连·MacBook 在线未用·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67 命中 4 持仓 0·CPI 盘前已 SHORT 续·FOMC 续·GDPNow 1.5% 续·特朗普谈 Warsh 媒体只记·SILENT）
