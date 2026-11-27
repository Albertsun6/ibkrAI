# 盘前新闻（持仓+选股+关注）· 2026-11-27 周五（感恩节次日，提前收盘 13:00 ET）

> 降级说明：ListMachines 约 21:41 HKT 显示 Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连** MacBook。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**已跑**（盒子已有密钥文件，密钥未写入工作目录/仓库；company-news **67/67**，calls=102，初拉 7 只 429 已补成功：VST/WAL/WMT/WPM/XEL/XOM/ZION，无失败；窗 **16:20 ET 11/26–08:50 ET 11/27** 命中 266、持仓窗内 25、genuine 0；general 12，源站 company 索引最新约 08:06 ET、general 约 08:05 ET）。Yahoo 1 分钟 includePrePost 初拉 BRK.B 将改试 `BRK-B` 后成功，符号 **78/78**。个股与多数指数的 1 分钟最后成交仍停在周三盘后约 **19:50–19:59 ET**（指数收盘棒约 16:00 ET），`preMarketPrice` 为空，**5 日 1 分钟序列中也没有 11/27 个股盘前成交**，不能把周三/节假日盘后最后一笔写成今日盘前。Finnhub quote 初拉 63/67，失败 4 只（PCG/RGLD/SIG/SII，429）已补成功，**67/67**，报价时点为周三 16:00 ET。EDGAR **67/67**，命中 2（均为 JPM 424B2），持仓 0。官方页主脚本在中段 `DONE_E` 处 `exit 0`，假期表、SpaceX IR/PDF、FCC、GDPNow、联邦公报 11/27 与联储 11/27 探测由补抓完成。合计约 **200×147、404×484、403×5、500×2**（含再取；Public Inspection 带 `[is]` 的 11/25、11/26 路径仍为 500，`available_on=2026-11-26` 与 `2026-11-27` 均为 200 且 count=0）。CNBC 11/27 live / 日页本档 **404**（宏观与个股主要改用 RSS）。`spacex.com/updates` 与 IR 列表页 HTTP **200**，但仍是几乎无正文的前端壳页，**没有可引用的新官网更新**。Tesla IR 403；newsroom.intel.com 与 intel releases 403；intel.com 新闻室首页 200，可见最新日期仍为 11/23。商务部新闻页 403。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘前新闻**（定时 Mon–Fri 美东 08:35，OBS-036 / SUG-021，峰哥 2026-10-25 定；timing exact / lateMinutes 0）· 运行时刻 2026-11-27 21:38 HKT / 08:38 ET
触发：2026-11-27T13:38:43.962Z ≈ 08:38:43 ET / 21:38:43 HKT，较 08:35 约晚 **3 分 44 秒**，仍在盘前卡点附近（SUG-021 约 08:37 ET、+2min 为已知延迟），**OBS-036 勿改 cron**。
窗口：11/26 约 **16:20–11/27 约 08:38/08:50 ET**（11/26 虽感恩节休市，仍用 16:20 作为隔夜起点，与既有盘前口径一致；触发 08:38:43 ET，抓取约 08:43 ET 起，脚本截止 08:50 ET；已报事项标续，不重抬）。
行情口径：**2026-11-27 周五为开市日，不是休市**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 确认 **Thursday, November 26, 2026** 感恩节休市；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘（合资格期权 1:15 p.m.）。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同日 Closed，11/27 Early Close **1:00 p.m.**。对照仍为周三 2026-11-25 RTH 收盘（与今早区间档一致：IBKR 74.74、INTC 54.47、NOK 7.30、SPCX 127.44）。个股 1 分钟最后成交停在周三盘后约 **19:50–19:59 ET**（IBKR 75.20、INTC 54.85、NOK 7.36、SPCX 128.96），本档 Yahoo `range=1d` 与 `range=5d` 均无 11/27 个股盘前棒，也无 `preMarketPrice`，**不是今日盘前成交**。指数现价仍停在周三官方收：道指 **50182.95（+0.33%）**，标普 500 **7182.78（−0.25%）**，纳斯达克综指 **23585.80（−0.62%）**。Yahoo 股指期货用 `regularMarketPrice`（`regularMarketTime` 约 **08:33 ET 11/27**）：YM=F **50879（+1.30%）**，ES=F **7305.75（+1.53%）**，NQ=F **26677（+2.21%）**；同一响应里 1 分钟最后成交仍停在 **11/25 23:58 ET**（YM 50415、ES 7247.75、NQ 26389.75），**不以那一笔当成周五价**。十年期美债收益率 1 分钟最后成交仍为周三 14:59 ET **4.848%**；Yahoo `regularMarketPrice` 给出 4.904（时间戳约 08:28 ET 11/27，相对 prev 4.904 为 0.00%），口径不一致，不以该字段当作已确认的周五成交。WTI `regularMarketPrice` **84.49（+0.97%）**、布伦特 **91.41（+0.85%）**，时间约 08:33 ET 11/27；1 分钟最后成交仍为 11/25 23:56–23:58 ET。VIX 本档有周五 1 分钟成交：约 **08:28 ET 11/27** 报 **25.39**，相对 prev 26.80 约 **−5.26%**（今早区间还记过 11/26 假期棒 26.80 与 11/25 结算修订）。期货 / VIX / 油价为普通波动与假期后打印，**不是周五股票日K，不够抬**。媒体所写「SpaceX 盘前涨约 4% / 7.47%」本档 **没有** Yahoo 盘前成交可核，只记媒体标题，不把该百分比写成实测盘前价。区间分析可按既有口径手动重跑，本档只做盘前新闻。

上一档：`reports/2026-11-27/intraday-range.md` 收盘后区间（基于 11/25 收盘·供 11/27 周五，因 11/26 感恩节休市，**SILENT**；报告 commit f2c8bac）。11/26 盘中第六档 `reports/2026-11-26/intraday-news.md` 约 13:40–14:40 ET、抓取至 14:45 ET **SILENT**（commit fc7d416）。11/26 盘前 `reports/2026-11-26/premarket-news.md` **SILENT**（commit a1af96b）。11/25 盘中第六档 SHORT（SpaceX IR Trump Account 出资承诺）；第五档 SHORT（FCC DA-26-1273）；第四档 SHORT（GDPNow 2.9%）；盘前 SHORT（BEA 10 月 PCE 与三季度 GDP 二次估值）。本窗已报事项标续，无新的抬升节点。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---|---:|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 64 只副本（sha256 `dad4b148…`，generated_at 2026-10-04），本档未现场复核 | 本地副本 | 64 | 见既有名单 |
| 关注 | 三台离线，HMAC 关注列表本档不可读；不以 11/25 05:20 HKT 缓存当作本档已读 | **暂不可用** | — | — |
| **去重合计** | — | — | **67** | 重叠：持仓∩选股 SPCX；关注不可用，不计入新票 |

---

## 1. 宏观（本窗；官方节点优先）

- **交易日历（官方再核，写入口径而非短推）**：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 再确认 **Thursday, November 26, 2026** 感恩节休市（表内 `***`）；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘（合资格期权 1:15 p.m.）。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule)：**Thanksgiving Day November 26, 2026 Closed**；**Early Close November 27, 2026 1:00 p.m.**。今日开市、提前收盘，是已知日历，**不够抬**。
- **【标续，不重抬】美国经济分析局：10 月 PCE 与 2026 年三季度 GDP 第二次估值**。已在 11/25 盘前 SHORT。官网两份解禁稿与 BEA 首页本档再取仍为 200，内容与已报节点相同（PCE 同比等既有数字；实际 GDP 折年率 4.3%）。BEA 新闻稿索引页本档仍 **404**。**续、不重抬**。
- **【标续，不重抬】亚特兰大联储 GDPNow**：官网专页仍给出 **2026:Q4 现估值 2.9%**，**Updated: November 25, 2026**，下次 **December 01, 2026**，与第四档已 SHORT、其后各档（含今早区间）再核的打印点一致。这是模型现估值，不是联储或 FOMC 的官方预测。**标续、不重抬**。
- **【标续，不重抬】联储 / CFPB / OCC：2027 年消费信贷与租赁门槛例行调整**（bcreg20261125a/b，解禁 11/25 15:00 ET）。已在 11/26 盘前补记、不抬。本档 11/27 bcreg 探测为 404，未见新稿。
- **【标续，不重抬】USTR 11/25 两份官网稿**（14 个经济体 301 调查认定与拟议应对；巴西既有 301 行动征求意见）。已补记、其后各档标续。本档再取仍为这两份 11/25 节点，**未见第三份新稿**。仅媒体跟进不够抬。
- **联储官网**：本窗 Fed press_all / monetary / speeches RSS **0** 条。11/26 与 11/27 理事会讲稿、货币政策/其他/执法/bcreg 新闻稿探测均为 **404**。无新的重大官方宏观打印。
- **联邦公报**：11/26 感恩节当日公示 API **count=0**。11/27 公示 API **count=137**（抽样为总统文件、例行 Notice、银行控制权变更、信息征收与空域等），与今早区间档已见的 137 件计数相同，**不是新的 PCE/利率决议类宏观打印**。Public Inspection 11/26、11/27 均为 200 且 **count=0**。不抬。
- **外围与价量（不够抬）**：CNBC 记期货走高、科技股反弹以结束波动一周；路透一般新闻有「美国推动委内瑞拉、伊拉克考虑退出 OPEC」（sources say，不是美国官方宏观印发）、油价止跌与供给担忧等。中国芯片股大涨、SAP 传裁员、西班牙候选人接掌欧央行、挪威大西洋航空欧洲破产等只记。Yahoo 期货、VIX 与油价为假期后普通波动，**不够抬 major_macro**。

---

## 2. 持仓（本窗）

- **续 · SpaceX IR「向每份有效 Trump Account 出资一股新发行 A 类普通股」**：已在 **11/25 盘中第六档 SHORT**。本档再核官方稿 [IR 发布页](https://ir.spacex.com/updates/releases-details/2026/SpaceX-to-Invest-in-the-Next-Generation-of-Americans-2026-r_LYQ5cH94/default.aspx) 与 [官方 PDF](https://s21.q4cdn.com/184289198/files/doc_news/2026/Nov/25/SpaceX-to-Invest-in-the-Next-Generation-of-Americans.pdf) 均为 **200**；日期仍为 November 25, 2026，正文仍是向每份目前有效的 Trump Account 出资一股新发行 A 类普通股、马斯克个人等额匹配、Shotwell 另行宣布个人赠与超过 200 万股。官网页未见 “annually / another share / 每年再捐一股” 的新表述。PDF Last-Modified 仍为 **Wed, 25 Nov 2026 19:15:25 GMT ≈ 14:15:25 ET**，与第六档及今早区间再核节点相同。IR 更新列表页 200，但是前端壳，未见新标题。`spacex.com/updates` 仍是无正文壳页。本窗新出现的媒体跟进（CNBC 约 05:20 ET「马斯克称将扩大 Trump Account 持股捐赠」；Forbes 约 04:08 ET「 pledges a share to every child each year」；Yahoo 约 19:01 ET 11/26「donate another SpaceX share … annually」、约 06:30 ET「Stock Jumps 7.47% as Musk Expands Share Donation Pledge」）属于对同一承诺的媒体复述或社交媒体转述，**以官网为准，不把媒体复述当成新的官方节点**。这与已记录的 CBS「两股/加倍」口径一致，只记不抬。未见新的发行人 8-K。**标续、不重抬**。
- **续 · FCC 官方部分授权 SpaceX Orbital Data Center / Starmind（DA-26-1273）**：已在 **11/25 盘中第五档 SHORT**。本档再核附件 PDF **200**；FCC 头条页仍列出 November 25, 2026「FCC Authorizes 1 Million Satellites for Data Centers in Space」，无 11/26 或 11/27 新稿。**标续、不重抬**。
- **续 · 媒体所传 Tesla / SpaceX 并购**：本窗仍有第三方稿。未见发行人 8-K 或官网硬声明。**续、不重抬，也不把媒体金额当成事实**。
- **续 · SPCX / 俄勒冈与弗吉尼亚州检诉讼**：已在 11/23 盘中第四档 SHORT。本窗未见新的官方起诉、官网回应或 8-K。**续、不重抬。**
- **【持仓】SPCX**：本窗 **无 8-K**，持仓 EDGAR 0。Finnhub 持仓窗内 20 条均为 Yahoo 第三方（捐赠承诺复述/FCC/合并传闻/价量评论/ETF 流向），**genuine 0**。周三收 **127.44（+1.30%）**；盘后约 19:59 ET **128.96**（相对收盘约 +1.19%），**不是今日盘前**。媒体所写盘前涨幅本档无 Yahoo 成交可核。价量不够抬。
- **【持仓】INTC**：本窗 **无 8-K**，持仓 EDGAR 0。新闻室首页 200，可见最新日期仍为 11/23，未见本窗新官方稿；newsroom.intel.com / releases 403。Finnhub 窗内 5 条均为 Yahoo 第三方（估值/诉讼评论、ETF 流向、把英特尔写进其他标的稿），**genuine 0**。Yahoo「Why Is Intel Stock Rallying Today」只记，本档无今日盘前成交可核。周三收 **54.47（−0.60%）**；盘后约 19:59 ET **54.85**（约 +0.70%）。价量不够抬。
- **【持仓】NOK**：本窗 **无 8-K**，持仓 EDGAR 0。新闻室页 200，可见最新条目仍是 11/25 欧洲时间的 Foundation / Kaisa Nyberg 表彰稿，CMC Networks 走廊稿仍为 11/18，与上档相同。Finnhub 与 Yahoo RSS 本窗 **0** 条。关注列表本档暂不可用。周三收 **7.30（−0.41%）**；盘后约 19:59 ET **7.36**（约 +0.82%）。价量不够抬。
- **【持仓】IBKR**：本窗 **无 8-K**，持仓 EDGAR 0。Finnhub 与 Yahoo RSS 本窗 **0** 条。周三收 **74.74（+0.04%）**；盘后约 19:50 ET **75.20**（约 +0.62%）。价量不够抬。

---

## 3. 选股（摘记，不抬持仓）

- EDGAR 本窗 2 条，均为选股侧例行文件、持仓 0：JPM 424B2×2（约 06:04、06:23 ET 11/27，定价补充）。不是持仓硬事件，不抬。
- **NVDA / 芯片（选股只记）**：本窗 Finnhub 窗内最多（NVDA 62 条）。CNBC 续写黄仁勋复职能否带动科技股、期货走高；另有中国芯片股大涨等外围媒体。黄仁勋职务相关官方 8-K 已 SHORT = **续**。不把媒体标题写成已确认的评级行动，亦不抬（NVDA 不在持仓）。周三收 NVDA 149.30（−3.91%）、AMD 406.03（−1.75%）、MU 601.25（−4.57%）。
- SNDK 周三收 73.61，相对 prev 77.95 约 **−5.57%**（与今早区间档补入口径一致，不是相对 11/19 的假涨跌）。选股侧只记，不抬持仓。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 25 条均为 Yahoo 第三方，genuine 0；SpaceX IR Trump Account 与 FCC DA-26-1273 已 SHORT，本档再核官方稿与 PDF Last-Modified 无新节点，媒体「扩大捐赠 / 每年再捐一股 / 盘前涨 X%」等复述不抬；INTC/NOK/IBKR 无新官方稿；合并传闻与州检诉讼无新官方节点；周三盘后价量与假期后期货不够抬。）
- `major_macro` = **false**（十月 PCE 与第三季度 GDP 二次估值已在 11/25 盘前 SHORT 并标续；GDPNow 2.9% / Updated Nov 25 / Next Dec 01 已在第四档 SHORT，本档无新打印点；11/26–11/27 理事会讲稿与货币政策新闻稿探测为 404，Fed RSS 0 条；bcreg 门槛调整与 USTR 301 已补记/标续；联邦公报 11/27 count=137 与今早区间相同且非宏观印发；感恩节休市与周五提前收盘为已公布日历；期货、VIX 与油价日常波动不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）

---

### 数据源与方法备注

- 触发 2026-11-27T13:38:43.962Z ≈ 08:38:43 ET / 21:38:43 HKT，较 08:35 约晚 3 分 44 秒，**OBS-036 勿改 cron**。
- Finnhub：已跑，company-news **67/67**（calls=102，初拉 7 只 429 已补，无失败）；窗 16:20 ET 11/26–08:50 ET 11/27 命中 266、持仓窗内 25（genuine 0；IBKR 0 / INTC 5 / NOK 0 / SPCX 20）；general 12（源站 general 索引最新约 08:05 ET，company 约 08:06 ET）。密钥未写入工作目录或仓库。Finnhub quote **67/67**（初拉 4 只 429 已补），报价时点为周三 16:00 ET。
- EDGAR 抽查（data.sec.gov，16:20 ET 11/26–08:50 ET 11/27，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。选股侧见上文例行 424B2。命中 2 条，读取 67/67。
- 官方抓取合计约 200×147、404×484、403×5、500×2（含补抓再取）。SpaceX IR 已报稿与 PDF 另存 200，Last-Modified 未变；GDPNow、NYSE、Nasdaq 假期页 200。Exa 未用。
- 个股 1 分钟最后成交为周三盘后，不是今日盘前，也不是 IB Gateway 估值；持仓股数为 10/10 快照。BRK.B 日线图 404，已用 BRK-B 补成功，78/78。
- PCE/GDP、GDPNow 2.9%、FCC DA-26-1273、SpaceX IR Trump Account、贴现纪要、Williams 讲稿、英伟达官方 8-K、州检诉讼、Tesla–SpaceX 无 8-K 的媒体合并稿、USTR 301、NTIA 11/23 BEAD、Bowman 讲稿、bcreg 门槛调整 → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-11-27 约 21:50 HKT · #134 盘前新闻（定时·部分降级·双机离线·持仓快照·关注暂不可用·选股本地副本未现场复核·Finnhub 67/67·EDGAR 67/67·11/27 开市并提前收盘 13:00 ET·SILENT） · 只读
