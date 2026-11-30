# 盘前新闻（持仓+选股+关注）· 2026-11-30 周一（常规完整交易日）

> 降级说明：ListMachines 约 21:41 HKT 再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连**。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（盒子已刷新，`/tmp/finnhub_key.txt` 不存在；双机离线，未从钥匙串恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）符号 **78/78**。个股 `regularMarketPrice` 仍为周五提前收盘价（约 13:00 ET 11/27）；本档**有**周一盘前 1 分钟成交（持仓四只均有），Yahoo `preMarketPrice` 字段多为空，**以周一 1 分钟盘前棒为准，不能把周五收盘或周五盘后 last 写成今日盘前**。指数现价仍停在周五官方收，无周一盘前 1 分钟棒。EDGAR **67/67**，命中 17（JPM 424B2×14、JPM FWP×2、NBIS 144×1），持仓 0。官方页主脚本合计 **200×45、403×13、404×35、500×1**；另补抓 Nokia 官网稿与 BEA 三季度 GDP 二次估值页为 200，联邦公报 11/30 其余页为 200。CNBC live / 日页本档 **404**（改用 RSS）。`spacex.com/updates` 本档 **403**（上档曾为无正文壳页），IR 列表 / press-releases **404**，**没有可引用的新官网更新页**。FCC 头条、DA-26-1273 PDF 与 Gomez 声明页/附件本档均 **403**，未能再核 PDF Last-Modified 或 TXT 哈希，不把 403 当成新节点。newsroom.intel.com / releases 403；intel.com 新闻室首页 200，可见最新日期仍为 11/23。BLS 假期表、商务部新闻、普查新闻页 403。BEA 新闻稿索引页仍 404。联邦公报 Public Inspection 带 `[is]` 的 11/30 路径仍为 500；`available_on=2026-11-28/11-29/11-30`（不带 `[is]`）均为 200 且 **count=0**。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘前新闻**（定时 Mon–Fri 美东 08:35，OBS-036 / SUG-021，峰哥 2026-10-25 定；timing exact / lateMinutes 0）· 运行时刻 2026-11-30 21:37 HKT / 08:37 ET
触发：2026-11-30T13:37:51.406Z ≈ 08:37:51 ET / 21:37:51 HKT，较 08:35 约晚 **2 分 51 秒**，仍在盘前卡点附近（SUG-021 约 08:37 ET、+2min 为已知延迟），**OBS-036 勿改 cron**。
窗口：11/27 约 **17:00 ET → 11/30 约 08:37/08:50 ET**（长周末窗；上一档收盘后区间 run1128e 新闻窗约终于 17:00 ET 11/27；触发 08:37:51 ET，抓取约 08:43 ET 起，脚本截止 08:50 ET；已报事项标续，不重抬）。
行情口径：**2026-11-30 周一为下一完整常规交易日，不是休市，也不是提前收盘日**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 确认 **Thursday, November 26, 2026** 感恩节休市；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘（合资格期权 1:15 p.m.）。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同日 Closed，11/27 Early Close **1:00 p.m.**；表中无 11/30 假期。对照仍为周五 2026-11-27 提前收盘（与区间档一致，本档 Yahoo 再核相同）：IBKR **78.23（+4.67%）**、INTC **57.40（+5.38%）**、NOK **7.58（+3.84%）**（结算修订，不用盘中 7.51）、SPCX **133.59（+4.83%）**。周五盘后 last（不是今日盘前）：IBKR 78.56（16:00 ET）、INTC 57.05（16:59 ET）、NOK 7.52（16:55 ET）、SPCX 132.63（16:59 ET）。**周一盘前 1 分钟**（抓取约 08:43 ET）：IBKR **78.9449**（08:21 ET，相对周五收约 **+0.91%**）、INTC **58.0545**（08:43 ET，约 **+1.14%**）、NOK **7.71**（08:42 ET，约 **+1.72%**）、SPCX **130.4529**（08:43 ET，约 **−2.35%**）。指数现价仍停在周五官方收：道指 **50774.94（+1.18%）**，标普 500 **7297.49（+1.60%）**，纳斯达克综指 **24129.50（+2.31%）**，无周一盘前 1 分钟棒。股指期货用约 **08:33 ET 11/30** 的 `regularMarketPrice`（不以 11/29 23:58 ET 周末打印当成周一价）：YM=F **50880（+0.12%）**，ES=F **7332.75（+0.34%）**，NQ=F **26956.75（+0.72%）**。十年期美债收益率约 08:28 ET **4.934%**（相对 prev 4.936 约 −0.04%）。WTI **84.13（+1.26%）**、布伦特 **89.11（+1.20%）**，约 08:33 ET。VIX 约 08:28 ET **23.72**（相对 prev 23.81 约 **−0.38%**）。期货 / VIX / 油价为普通波动与假期后打印，**不是周一股票日K，不够抬**。区间分析可按既有口径手动重跑，本档只做盘前新闻。

上一档：`reports/2026-11-28/intraday-range.md` 收盘后区间（基于 11/27 周五提前收盘·供 11/30 周一，**SILENT**；报告 commit 91b530f；state body 5e8b12c；tip body 0f94151；tip e918352；tip record 38b9499）。上一盘前：`reports/2026-11-27/premarket-news.md` **SILENT**（commit db8154c）。11/27 盘中第六档/末档：`reports/2026-11-27/intraday-news.md` **SILENT**（commit fd18338；window 13:43–约 14:35+ ET，脚本截止 14:50 ET；提前收盘后的盘后窗）。本窗已报事项标续，无新的抬升节点。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---|---:|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 64 只副本（sha256 `dad4b148…`，generated_at 2026-10-04），本档未现场复核 | 本地副本 | 64 | 见既有名单 |
| 关注 | 三台离线，HMAC 关注列表本档不可读；不以 11/25 05:20 HKT 缓存当作本档已读 | **暂不可用** | — | — |
| **去重合计** | — | — | **67** | 重叠：持仓∩选股 SPCX；关注不可用，不计入新票 |

---

## 1. 宏观（本窗；官方节点优先）

- **交易日历（官方再核，写入口径而非短推）**：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 再确认 **Thursday, November 26, 2026** 感恩节休市（表内 `***`）；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘（合资格期权 1:15 p.m.）。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule)：**Thanksgiving Day November 26, 2026 Closed**；**Early Close November 27, 2026 1:00 p.m.**。表中无 11/30 假期。今日为长周末后的完整常规交易日，是已知日历，**不够抬**。
- **【标续，不重抬】美国经济分析局：10 月 PCE 与 2026 年三季度 GDP 第二次估值**。已在 11/25 盘前 SHORT。本档再取官网解禁稿与首页均为 200：GDP 二次估值仍为解禁 **8:30 a.m. EST, Wednesday, November 25, 2026**（BEA 26–50），实际 GDP 折年率 **4.3%**（较初值上修 0.9 个百分点）；PCE 十月稿仍为既有节点。BEA 新闻稿索引页本档仍 **404**。未见本窗新印发。**续、不重抬**。
- **【标续，不重抬】亚特兰大联储 GDPNow**：官网专页仍给出 **2026:Q4 现估值 2.9%**，**Updated: November 25, 2026**，下次 **December 01, 2026**，与第四档已 SHORT、其后各档（含 11/28 区间）再核的打印点一致。这是模型现估值，不是联储或 FOMC 的官方预测。**标续、不重抬**。
- **【标续，不重抬】联储 / CFPB / OCC：2027 年消费信贷与租赁门槛例行调整**（bcreg20261125a/b，解禁 11/25 15:00 ET）。已在 11/26 盘前补记、不抬。本档 Fed press_all 最新仍是这两份 11/25 稿；11/27–11/30 理事会讲稿、货币政策/其他/执法/bcreg 新闻稿探测均为 **404**。联邦公报 **11/30** 刊登对应正式规则（Truth in Lending / Regulation Z、Consumer Leasing / Regulation M、Higher-Priced Mortgage Loans 评估豁免门槛），这是已报 11/25 新闻稿的例行公报印发，**不是新的利率决议或宏观数据节点**。**续、不重抬**。
- **【标续，不重抬】USTR 11/25 官网稿**（14 个经济体 301 调查认定与拟议应对；巴西既有 301 行动征求意见；另有中美 Board of Trade 农业工作组第一次会议 readout）。已补记/标续。本档再取新闻列表仍为这几份 11/25 节点，**未见本窗新稿**。仅媒体跟进不够抬。
- **联储官网**：本窗 Fed press_all / monetary / speeches RSS **0** 条。最新新闻稿仍为 11/25 门槛调整，最新讲稿仍为 11/25 Bowman，均在本窗之前。无新的重大官方宏观打印。
- **联邦公报**：11/28、11/29（周末）公示 API **count=0**。11/30 公示 API **count=143**（11 Rule / 11 Proposed Rule / 121 Notice；抽样为上述门槛调整规则、渔业与濒危物种、邮政资费、FAA 程序、FDA 器械分类、信息征收与 NAGPRA 等），**不是新的 PCE/利率决议类宏观印发**。11/27 仍为区间档已见的 count=137。Public Inspection 11/28、11/29、11/30 均为 200 且 **count=0**。不抬。
- **外围与价量（不够抬）**：CNBC 记纳指期货走高、科技股延续上周五反弹；黄仁勋本周将出席国会听证为日程预告，不是本窗新的官方印发。另有美国联合富达银行（United Fidelity Bank）被关闭、First Citizens 承接资产、霍尔木兹海峡再有油轮触雷、油价与 OPEC+ 分歧等媒体稿。期货、VIX 与油价为假期后普通波动，**不够抬 major_macro**。印度 GDP、日本央行通胀提示等为外围，只记。

---

## 2. 持仓（本窗）

- **续 · SpaceX IR「向每份有效 Trump Account 出资一股新发行 A 类普通股」**：已在 **11/25 盘中第六档 SHORT**。本档再核官方稿 [IR 发布页](https://ir.spacex.com/updates/releases-details/2026/SpaceX-to-Invest-in-the-Next-Generation-of-Americans-2026-r_LYQ5cH94/default.aspx) 与 [官方 PDF](https://s21.q4cdn.com/184289198/files/doc_news/2026/Nov/25/SpaceX-to-Invest-in-the-Next-Generation-of-Americans.pdf) 均为 **200**；`datePublished` / `dateModified` 仍为 2026-11-25T08:30:00Z，页面日期仍为 November 25, 2026。PDF Last-Modified 仍为 **Wed, 25 Nov 2026 19:15:25 GMT ≈ 14:15:25 ET**，与第六档及 11/28 区间再核节点相同。IR 列表页本档 404；`spacex.com/updates` 本档 403。**标续、不重抬**。
- **续 · FCC 官方部分授权 SpaceX Orbital Data Center / Starmind（DA-26-1273）**：已在 **11/25 盘中第五档 SHORT**。本档 FCC 头条页与附件 PDF **403**，未能再取原文；未见本窗新的可引用官方稿。媒体复述（如「FCC 批准约 100 万颗 AI 卫星 / Starmind」）只记不抬。**标续、不重抬**。
- **续 · Gomez 声明**：非官方委员声明，已只记不抬。本档 FCC 声明页与 TXT 附件 **403**，未能再核哈希；不把 403 当成正文已变。**续、不重抬**。
- **续 · 媒体所传 Tesla / SpaceX 并购**：本窗仍有大量第三方稿（WSJ/CLSA 等「全股票合并 / 年底协议 / 给予特斯拉股东溢价」）。未见发行人 8-K 或官网硬声明。**续、不重抬，也不把媒体金额当成事实**。
- **续 · SPCX / 俄勒冈与弗吉尼亚州检诉讼**：已在 11/23 盘中第四档 SHORT。本窗未见新的官方起诉、官网回应或 8-K。**续、不重抬。**
- **【持仓·只记不抬】媒体：SpaceX 否认《华盛顿邮报》有关伊朗使用 Starlink 对美军动武的报道，并要求更正**。CNBC（约 08:35 ET 11/30）及其他多家 11/29–11/30 转述；部分稿并称五角大楼未查到相关 CENTCOM 记录、特朗普称「有可能」。本档未见发行人 8-K，亦未见可引用的 SpaceX IR / 官网正文（updates 403、IR 列表 404）。**只记媒体标题，不把转述写成已核官方节点，不抬。**
- **【持仓】SPCX**：本窗 **无 8-K**，持仓 EDGAR 0。官方已报稿与 PDF Last-Modified 未变。周五收 **133.59（+4.83%）**；周五盘后约 16:59 ET **132.63**；**周一盘前**约 08:43 ET **130.4529**（相对周五收约 **−2.35%**）。价量与媒体并购/否认稿不够抬。
- **【持仓】INTC**：本窗 **无 8-K**，持仓 EDGAR 0。新闻室首页 200，可见最新日期仍为 11/23，未见本窗新官方稿；newsroom.intel.com / releases 403。Yahoo 第三方有「SK 海力士拟使用英特尔推迟的俄亥俄园区」「英特尔扩大与某云客户代工协议」等，均无官网对应新稿，只记不抬。周五收 **57.40（+5.38%）**；周五盘后约 16:59 ET **57.05**；**周一盘前**约 08:43 ET **58.0545**（约 **+1.14%**）。价量不够抬。
- **【持仓】NOK**：本窗 **无 8-K**，持仓 EDGAR 0。新闻室首页 200，本窗有一份**新的官网新闻稿**：[Nokia 与 Utility Connect 达成多年期协议，在 450 MHz 频段现代化荷兰关键网络](https://www.nokia.com/newsroom/nokia-and-utility-connect-agree-multi-year-deal-to-modernize-the-netherlands-critical-networks-on-450-mhz-band/)（Espoo，**30 November 2026 | 09:00 AM Europe/Amsterdam ≈ 03:00 ET**）。Utility Connect 为 Alliander 与 Stedin 的合资企业；稿称在私有 450 MHz 部署新建 LTE-M，2026 年已开始部署，初期可支持 600 万台连接设备。这是区域性商业合同官网稿，**不是 8-K 或监管决定，只记、不抬持仓硬事件**。Foundation / Kaisa Nyberg 表彰稿仍为 11/25，CMC Networks 走廊稿仍为 11/18，与上档相同。关注列表本档暂不可用。周五收 **7.58（+3.84%）**；周五盘后约 16:55 ET **7.52**；**周一盘前**约 08:42 ET **7.71**（约 **+1.72%**）。价量不够抬。
- **【持仓】IBKR**：本窗 **无 8-K**，持仓 EDGAR 0。IR 页可见条目仍为 11/2 月度经纪指标，未见本窗新官方稿。Yahoo RSS 本窗 1 条实为 Robinhood 稿，不是 IBKR 官方。周五收 **78.23（+4.67%）**；周五盘后约 16:00 ET **78.56**；**周一盘前**约 08:21 ET **78.9449**（约 **+0.91%**）。价量不够抬。

---

## 3. 选股（摘记，不抬持仓）

- EDGAR 本窗 17 条，均为选股侧例行文件、持仓 0：JPM 424B2×14、JPM FWP×2（11/27 约 17:01–19:26 ET 与 11/30 约 06:01–08:14 ET 定价/初步定价补充及 fact sheet）；NBIS 144×1（约 07:05 ET 11/30）。不是持仓硬事件，不抬。
- **NVDA / 芯片（选股只记）**：CNBC 续写科技股反弹与黄仁勋本周国会听证预告；Amazon 发布 AI 文档/表格应用等外围媒体。黄仁勋职务相关官方 8-K 已 SHORT = **续**。不把媒体标题写成已确认的评级行动，亦不抬（NVDA 不在持仓）。周五收 NVDA 150.49（+0.80%），周一盘前约 08:43 ET **146.78**（约 −2.47%）；AMD 周五收 424.54（+4.56%），盘前约 **433.77**（约 +2.17%）；MU 周五收 646.95（+7.60%），盘前约 **672.45**（约 +3.94%）。
- SNDK 周五收 85.36，相对 11/25 收 73.61 约 **+15.96%**（与区间档补入口径一致）。周一盘前约 08:43 ET **90.58**（相对周五收约 +6.12%）。选股侧只记，不抬持仓。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明：EDGAR 持仓新申报 0；SpaceX IR Trump Account 与 PDF Last-Modified 未变，已 SHORT，标续；FCC DA-26-1273 本档 403、无新可引用官方节点，标续；Gomez 声明本档 403，按已报口径标续；Tesla/SpaceX 并购传闻与州检诉讼无新官方节点；媒体「SpaceX 否认 Starlink / 伊朗」无 IR/8-K 可核，只记不抬；NOK 11/30 官网 Utility Connect 多年期合同为区域性商业稿，只记不抬；INTC/IBKR 无新官方稿；周一盘前价量不够抬。）
- `major_macro` = **false**（十月 PCE 与第三季度 GDP 二次估值已在 11/25 盘前 SHORT，本档官网稿未变，标续；GDPNow 2.9% / Updated Nov 25 / Next Dec 01 已在第四档 SHORT，本档无新打印点；11/27–11/30 理事会讲稿与货币政策新闻稿探测为 404，Fed RSS 0 条；bcreg 门槛调整的联邦公报 11/30 正式刊登为已报节点的例行印发，标续；USTR 301 已补记/标续；感恩节休市、周五提前收盘与周一常规开市为已公布日历；期货、VIX 与油价日常波动、银行关闭与外围地缘媒体不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）
- `wake_parent` = **false**
- 盘中突发若需区间价量分析，可按既有口径手动重跑区间档；本档只做盘前新闻。

---

### 数据源与方法备注

- 触发 2026-11-30T13:37:51.406Z ≈ 08:37:51 ET / 21:37:51 HKT，较 08:35 约晚 2 分 51 秒，**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，17:00 ET 11/27–08:50 ET 11/30，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。选股侧见上文例行 424B2/FWP 与 NBIS 144。命中 17 条，读取 67/67。
- 官方抓取主脚本合计 200×45、403×13、404×35、500×1；另补 Nokia 官网稿、BEA GDP 二次估值页与联邦公报 11/30 其余页。SpaceX IR 已报稿与 PDF 另存 200，Last-Modified 未变；GDPNow、NYSE、Nasdaq 假期页 200。Exa 未用。
- 个股周一盘前以 1 分钟 includePrePost 棒为准，不是周五收盘，也不是 IB Gateway 估值；持仓股数为 10/10 快照。BRK.B 按 BRK-B，78/78。
- PCE/GDP、GDPNow 2.9%、FCC DA-26-1273、SpaceX IR Trump Account、USTR 301、Gomez 声明、bcreg 门槛调整（含 11/30 联邦公报刊登）→ 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-11-30 约 21:50 HKT · #134 盘前新闻（定时·部分降级·双机离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·11/30 周一常规完整交易日·SILENT） · 只读
