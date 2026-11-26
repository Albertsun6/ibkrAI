# 盘中新闻（持仓+选股+关注）· 2026-11-26 周四第六档（感恩节休市）

> 降级说明：ListMachines 约 03:41 HKT 显示 Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连** MacBook。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`），**本档未现场复核**。关注列表 **暂不可用**。股票池去重 **67**（沿用第三档 universe，本档未读到新名单）。Finnhub：**已跑**（盒子已有密钥文件，密钥未写入工作目录/仓库；company-news **67/67**，calls=102，初拉 7 只 429 已补成功：VST/WAL/WMT/WPM/XEL/XOM/ZION，无失败；窗 **13:40–14:45 ET 11/26** 命中 **0**、持仓窗内 **0**、genuine **0**；general **0**，源站本窗无新的 company / general 索引时点）。Yahoo 1 分钟 includePrePost 初拉 BRK.B 404，已用 `BRK-B` 补成功，CEG 一次成功，补后符号 **78/78**（另写入 BRK-B 别名，共 79 条记录）。Finnhub quote 初拉 60/67，失败 7 只（VST/WAL/WMT/WPM/XEL/XOM/ZION）已补成功，**67/67**，报价时点为周三 16:00 ET，对照仍用 Yahoo 周三收，不把 Finnhub 报价写成周四成交。EDGAR **67/67**，命中 **0**。本档官方主脚本无中段 `exit 0`，假期表、SpaceX IR、FCC、GDPNow、联邦公报与联储 11/26–11/27 探测随主清单跑完，并另补本档关键官方页与 IR/PDF 头信息。合计 **200×210、404×377、403×11、500×2、000×1**（Public Inspection 带 `[is]` 的 11/25 与 11/26 路径仍为 500，`available_on=2026-11-26` 与 `2026-11-27` 均为 200 且 count=0；CNBC 11/26 / 11/27 live 404；NTIA 新闻页 404；Tesla IR 403；商务部新闻稿页 403；`musalem20261124a` 一次 000）。`spacex.com/updates` 与 IR 列表页本档仍是几乎无正文的前端壳页。intel.com 新闻室首页 200，可见最新日期仍为 11/23，未见本窗新官方稿。Nokia 新闻室可见最新条目仍是 11/25 欧洲时间的 Foundation / Kaisa Nyberg 表彰稿，CMC Networks 走廊稿仍为 11/18，与上档条目相同（响应头 Last-Modified 落在本窗约 14:42 ET，按动态页处理，不以响应头当作新稿）。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT；本档为 11/26 第六档）· 运行时刻 2026-11-27 03:40 HKT / 14:40 ET
触发：2026-11-26T19:40:54.504Z ≈ 14:40:54 ET / 03:40:54 HKT，较 :34 约晚 **6 分 54 秒**，仍属第六档窗口，**OBS-036 勿改 cron**。
窗口：11/26 约 **13:40–14:40 ET**（接第五档 13:40 收口；抓取至 14:45 ET；已报事项标续，不重抬）。
行情口径：**2026-11-26 感恩节，NYSE / Nasdaq 官方确认全日休市**；11/27 周五提前于 **13:00 ET** 收盘（合资格期权 13:15 ET）。不要把本档价位写成周四日 K 或已开盘的美股成交。对照仍为周三 2026-11-25 RTH 收盘（IBKR 74.74、INTC 54.47、NOK Yahoo 7.30、SPCX 127.44）。个股 1 分钟最后成交仍停在周三盘后约 **19:50–19:59 ET**（IBKR 75.20、INTC 54.85、NOK 7.36、SPCX 128.96），**不是周四盘中或盘前成交**。指数现价仍停在周三官方收：道指 **50182.95（+0.33%）**，标普 500 **7182.78（−0.25%）**，纳斯达克综指 **23585.80（−0.62%）**。Yahoo 股指期货 regularMarketTime 仍约 **12:59 ET 11/26**（与第五档相同）：YM=F **50443（+0.43%）**，ES=F **7234.50（+0.54%）**，NQ=F **26221.25（+0.46%）**；1 分钟最后成交仍约 **11/25 23:58 ET**（NQ 最后 26389.75，相对 prev 约 +1.11%）。十年期美债收益率仍停在周三 14:59 ET 收盘 **4.848%（−1.14%）**。WTI Yahoo 现价约 **84.91**（regularMarketTime 约 14:29 ET；1 分钟最后约 84.42，11/25 23:58 ET）；布伦特现价约 **91.73**（约 14:29 ET；最后约 91.17，23:56 ET）；黄金现价约 **3593.4**（约 14:29 ET；最后约 3620.4，23:58 ET）。相对第五档约 13:32 ET 的 WTI 84.90 / 布伦特 91.62 / 黄金 3596.9，油价略高、黄金略低，**不够抬**。VIX Yahoo 仍给出 11/26 11:30 ET **26.80**，previousClose **28.29**（约 −5.27%；与第四、第五档相同）。假期打印与分母或有修正，**不以期货、油价或 VIX 单独抬升**。

上一档：`reports/2026-11-26/intraday-news.md` 盘中第五档（感恩节休市，**SILENT**；commit 9dc306a / state body f4a65bb / tip body d0cea8c / tip 4dc8a87 / tip record 7866c90）。盘中第四档（感恩节休市，**SILENT**；commit 8add929）。盘中第三档（感恩节休市，**SILENT**；commit bbfe9cd）。盘中第二档（感恩节休市，**SILENT**；commit bf0e662）。盘中第一档（感恩节休市，**SILENT**；commit 99bf294）。盘前新闻（感恩节休市，**SILENT**；commit a1af96b）。11/25 盘中第六档 SHORT（SpaceX IR Trump Account 出资承诺）；第五档 SHORT（FCC DA-26-1273）；第四档 SHORT（GDPNow 2.9%）；盘前 SHORT（BEA 10 月 PCE 与三季度 GDP 二次估值）。本窗已报事项标续，无新的抬升节点。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---|---:|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 64 只副本（sha256 `dad4b148…`，generated_at 2026-10-04），本档未现场复核 | 本地副本 | 64 | 见既有名单 |
| 关注 | 双机离线，HMAC 关注列表本档不可读 | **暂不可用** | — | — |
| **去重合计** | 沿用第三档 universe.json，本档未读到新名单 | — | **67** | 重叠：持仓∩选股 SPCX；关注不可用，不计入新票 |

---

## 1. 宏观（本窗；官方节点优先）

- **交易日历（官方，写入口径而非短推）**：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 再确认 **Thursday, November 26, 2026** 感恩节休市（表内 `***`）；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘（合资格期权 1:15 p.m.）。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同日 Closed，11/27 Early Close 1:00 p.m.。这是已知日历，**不够抬**。
- **【标续，不重抬】美国经济分析局：10 月 PCE 与 2026 年三季度 GDP 第二次估值**。已在 11/25 盘前 SHORT。官方稿仍写 **EMBARGOED UNTIL RELEASE AT 8:30 a.m. EST, Wednesday, November 25, 2026**：GDP 二次估值稿为 **BEA 26–50**，三季度实际 GDP 二次估值折年率 **+4.3%**；PCE 稿为 **BEA 26–51**。本档再取首页、日程与两份解禁稿均为 200，内容与已报节点相同。**续、不重抬**。不把媒体对加息路径的评论写成官方表述，也不写政策预测。
- **【只记，不抬】总统社交帖评论已公布的 GDP 二次估值，并要求调查**。Truth Social 帖时间为 **11/26 09:24 ET**（落在第一档窗口内），前档已只记不抬。本窗 CNBC Top RSS 约 **13:44 ET** 仍是同一条「Trump demands probe into ‘record setting error’ after third-quarter GDP data gets massive revision higher」（与第五档约 13:32 ET 的同一链接续写）。**GDP 4.3% 本身已 SHORT 并标续**；这不是本窗新的 BEA / 商务部官方统计打印，本档也未检索到商务部就「调查」发布的新官方稿（商务部新闻稿页 403）。按既有口径只记、不作为本窗抬升理由。不把社交帖或媒体对修订原因的定性写成官方结论。
- **【标续，不重抬】亚特兰大联储 GDPNow**：官网专页仍给出 **2026:Q4 现估值 2.9%**，**Updated: November 25, 2026**，下次 **December 01, 2026**，与 11/25 第四档已 SHORT 的打印点一致。这是模型现估值，不是联储或 FOMC 的官方预测。**标续、不重抬**。
- **联储官网**：本窗 Fed press_all / monetary / speeches RSS **0** 条新稿。最新新闻稿仍是已补记的 11/25 15:00 ET 两份 bcreg 门槛调整；最新讲稿仍是 Bowman 11/25 07:25 ET 监管稿，已只记不抬。11/26 与 11/27 理事会讲稿与货币政策/bcreg 新闻稿探测均为 **404**。**无新的官方打印点，不抬**。
- **USTR**：新闻稿列表仍停在 **2026-11-25** 的 14 项 301 调查与巴西 301 征求意见，未见 11/26 新稿。**标续、不重抬**。
- **联邦公报**：11/26 感恩节当日公示 API **count=0**；Public Inspection 按 `available_on=2026-11-26` 与 `available_on=2026-11-27` 均为 200 且 **count=0**。newest 与 11/27 日期条目仍是总统文件、Sunshine Act、地方铁道申请、ITC 更正通知、评论期延长等（count=137），与上档已见的 11/27 预告条目同类，不是本窗新的宏观数据打印，**不抬**。
- **【只记，不抬】本窗媒体续写中东炼厂遇袭传闻、科威特无人机报道，以及布伦特「上涨约 3.5%」的标题**。Yahoo / Google News 约 13:40–14:12 ET 可见 Chevron / Exxon 配稿与 FXEmpire、CNA 等转述。本档未取到白宫、EIA 或可引用的美国官方新稿来交叉确认；WTI / 布伦特 Yahoo 现价相对第五档仅分别约 84.90→84.91、91.62→91.73，股指期货与 VIX 未变。按既有口径只记、不以媒体战事稿或油价微动抬升。不把未经官方确认的袭击细节写成事实。
- **外围与价量（不够抬）**：Finnhub general 本窗 **0** 条。股指期货 regularMarketTime 仍停在约 12:59 ET，与第五档相同；VIX 仍为 11:30 ET 的 26.80，不够抬。

## 2. 持仓（红标仅用于新的硬事件；本窗无新抬升）

- **SPCX【标续，不重抬】FCC DA-26-1273（授权约 100 万颗轨道数据中心卫星）**。已在 11/25 第五档 SHORT。本档再取 FCC 头条与 DA-26-1273 PDF 均为 200，头条仍是 11/25 新闻稿，未见新的命令编号或补充授权。Yahoo 约 **14:10 ET**「SpaceX Stocks Rise 1.3% as FCC Approves 1 Million Orbital Data Center Satellites」、Google News / Union Leader 约 **14:40 ET** 同类稿，都是对已 SHORT 官方节点的媒体复述。假期里不要把「上涨 1.3%」写成周四成交（周三收已是 +1.3%）。**续、不重抬**。
- **SPCX【标续，不重抬】SpaceX IR：Trump Account 出资承诺**。已在 11/25 第六档 SHORT。本档再取 IR 详情页与 PDF 均为 200；官方正文仍是向每个当前有效 Trump Account 出资 **一股新发行 Class A**，并由 Musk 个人配捐同等数量。PDF **Last-Modified 仍为 2026-11-25 19:15:25 GMT**，与上档相同。Yahoo Finance 约 **14:00 ET**、Dealroom 约 **14:18 ET**「两股 / 约 180 亿美元」等稿是对同一官方节点的媒体概括或复述，不是新的 IR / 8-K。**续、不重抬**。
- **SPCX【只记，不抬】第三方组合评论**：Google News / Barchart 约 **14:30 ET** 称 Nvidia 减持英特尔、加仓 SpaceX，以及 Cathie Wood 相关持仓与「12 月 8 日大考」评论。上档已只记同类第三方组合评论。本窗 EDGAR 0、无发行人官网/8-K 新节点。只记、不抬。
- **SPCX Yahoo RSS 约 13:41 ET 误挂一条高盛股价稿**，与 SpaceX 无关，忽略。
- **INTC【只记，不抬】**：Yahoo 约 **13:45 ET**「Intel Stocks Slip After Erasing a 10.3% Plunge Below $50」是对周三已走出的价格路径的媒体复述（Finnhub 周三报价低点约 49.16），不是本窗新的官网稿或 8-K。Intel 新闻室可见最新日期仍为 **11/23**。只记、不抬。不要把假期媒体标题写成周四成交。
- **NOK**：新闻室可见最新条目仍是 11/25 欧洲时间的 Foundation / Kaisa Nyberg 表彰稿，以及 11/18 的 CMC Networks 走廊稿，与上档相同。无新官方稿，不抬。
- **IBKR**：投资者关系页本窗未见新的 11/26 官方稿。无新 8-K，不抬。
- **续 · 墨西哥领空、GPU 租金/对华租户限制、Tesla–SpaceX 无 8-K 的媒体合并稿、NTIA BEAD、州检诉讼、Chad Gibbs 离职**：均无本窗新的官网/8-K 或可引用官方节点，**维持只记，不重抬**。

## 3. 选股（摘记，不抬持仓）

- **TSM / MSFT / AAPL 等（选股只记）**：Yahoo 窗内可见台股连带、微软股价与自研模型、苹果相对芯片抛售等媒体稿，不是持仓硬事件。只记，不抬持仓。
- **TSLA（选股只记）**：Yahoo 约 14:03 ET 称欧盟将自动驾驶表决推迟至 12 月 15 日。TSLA 不在持仓，只记、不抬持仓。
- **DELL / XOM / CVX / CAT / WMT / COST 等（选股只记）**：可见目标价调整、油价配稿、积压订单与假期零售等媒体稿，未见本窗持仓 8-K。只记，不抬持仓。
- 其他媒体（假期购物、Buffett Indicator 评论等）选股侧只记，不抬持仓。

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 0、genuine 0；SpaceX IR Trump Account 与 FCC DA-26-1273 已 SHORT，本档再核官方稿与 PDF 无新节点，Last-Modified 未变；Yahoo / Union Leader / Dealroom 等均为已报节点的媒体复述或第三方评论，只记不抬；墨西哥领空、GPU、BEAD、并购传闻、州检诉讼、Gibbs 离职无新官方节点；INTC/NOK/IBKR 无新官方稿；假期价量不够抬。）
- `major_macro` = **false**（十月 PCE 与第三季度 GDP 二次估值 4.3% 已在 11/25 盘前 SHORT 并标续；总统 09:24 ET 社交帖及本窗 CNBC 约 13:44 ET 同一链接续写不是新的 BEA 打印，只记不抬；GDPNow 2.9% / Updated Nov 25 / Next Dec 01 已在 11/25 第四档 SHORT，本档无新打印点；11/26 与 11/27 理事会讲稿与货币政策新闻稿探测为 404，Fed RSS 0 条；USTR 列表仍停在 11/25，无 11/26 新稿；联邦公报 11/26 与当日及 11/27 Public Inspection 均为 count=0，11/27 预告条目 count=137 与上档同类；感恩节休市与周五提前收盘为已公布日历；中东炼厂/无人机媒体稿无新的美国官方节点，油价微动不够抬；期货、VIX 不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）

---

### 数据源与方法备注

- 持仓：双机离线，未读 Gateway / HMAC；沿用 2026-10-10 05:07 HKT 快照；不能把读不到的实盘当成已清仓。
- 选股：本地 64 只副本，本档未现场复核。关注列表暂不可用。
- Finnhub company-news 67/67（calls=102；7 只 429 已补），窗 13:40–14:45 ET 命中 0 / 持仓 0 / genuine 0 / general 0。Yahoo RSS / Google News 仅作交叉，不替代官方节点。
- EDGAR submissions 67/67，本窗 0 条。
- Yahoo 报价 78/78（BRK-B 已补）；Finnhub quote 67/67（7 只初拉失败已补）。个股 1 分钟最后成交为周三盘后，不是周四盘中，也不是 IB Gateway 估值；持仓股数为 10/10 快照。
- PCE/GDP 4.3%、GDPNow 2.9%、FCC DA-26-1273、SpaceX IR Trump Account、贴现纪要、Williams 讲稿、英伟达官方 8-K、州检诉讼、Tesla–SpaceX 无 8-K 的媒体合并稿、USTR 301、NTIA 11/23 BEAD、Bowman 讲稿、bcreg 门槛调整、Gibbs 离职、ECB 人事、总统社交帖与本窗 CNBC 同一链接续写、墨西哥领空媒体稿、CBS/Dealroom「两股 / 加倍」媒体概括、Cathie Wood / Nvidia 组合评论、中东炼厂/无人机媒体稿 → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

生成：2026-11-27 约 03:50 HKT · #134 盘中新闻第六档（定时·部分降级·双机离线·持仓快照·关注暂不可用·选股本地副本未现场复核·Finnhub 67/67·EDGAR 67/67·11/26 感恩节休市·SILENT） · 只读

---

# 盘中新闻（持仓+选股+关注）· 2026-11-26 周四第五档（感恩节休市）

> 降级说明：ListMachines 约 02:40 HKT 显示 Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连** MacBook。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`），**本档未现场复核**。关注列表 **暂不可用**。股票池去重 **67**（沿用第三档 universe，本档未读到新名单）。Finnhub：**已跑**（盒子已有密钥文件，密钥未写入工作目录/仓库；company-news **67/67**，calls=102，初拉 7 只 429 已补成功：VST/WAL/WMT/WPM/XEL/XOM/ZION，无失败；窗 **12:42–13:45 ET 11/26** 命中 **6**、持仓窗内 **1**（SPCX，Yahoo「Tesla / SpaceX 合并」媒体稿，**genuine 0**）；general **1**，源站 company 索引最晚约 12:47 ET、general 约 12:57 ET）。Yahoo 1 分钟 includePrePost 初拉 BRK.B 404，已用 `BRK-B` 补成功，CEG 一次成功，补后符号 **78/78**（另写入 BRK-B 别名，共 79 条记录）。Finnhub quote 初拉 64/67，失败 3 只（XEL/XOM/ZION）已补成功，**67/67**，报价时点为周三 16:00 ET，对照仍用 Yahoo 周三收，不把 Finnhub 报价写成周四成交。EDGAR **67/67**，命中 **0**。本档官方主脚本无中段 `exit 0`，假期表、SpaceX IR、FCC、GDPNow、联邦公报与联储 11/26–11/27 探测随主清单跑完，另补 IR 头信息、白宫/发行人页与路透页（路透 401）。合计 **200×184、404×365、403×10、500×2、401×3**（Public Inspection 带 `[is]` 的 11/25 与 11/26 路径仍为 500，`available_on=2026-11-26` 与 `2026-11-27` 均为 200 且 count=0；CNBC 11/26 live 404；NTIA 新闻页 404；Tesla IR 403；商务部新闻稿页 403）。`spacex.com/updates` 与 IR 列表页本档仍是几乎无正文的前端壳页。intel.com 新闻室首页 200，可见最新日期仍为 11/23，未见本窗新官方稿。Nokia 新闻室可见最新条目仍是 11/25 欧洲时间的 Foundation / Kaisa Nyberg 表彰稿，CMC Networks 走廊稿仍为 11/18，与上档条目相同（可见正文长度相同；响应头 Last-Modified 落在本窗，按动态页处理，不以响应头当作新稿）。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT；本档为 11/26 第五档）· 运行时刻 2026-11-27 02:40 HKT / 13:40 ET
触发：2026-11-26T18:40:26.564Z ≈ 13:40:26 ET / 02:40:26 HKT，较 :34 约晚 **6 分 26 秒**，仍属第五档窗口，**OBS-036 勿改 cron**。
窗口：11/26 约 **12:42–13:40 ET**（接第四档 12:42 收口；抓取至 13:45 ET；已报事项标续，不重抬）。
行情口径：**2026-11-26 感恩节，NYSE / Nasdaq 官方确认全日休市**；11/27 周五提前于 **13:00 ET** 收盘（合资格期权 13:15 ET）。不要把本档价位写成周四日 K 或已开盘的美股成交。对照仍为周三 2026-11-25 RTH 收盘（IBKR 74.74、INTC 54.47、NOK Yahoo 7.30、SPCX 127.44）。个股 1 分钟最后成交仍停在周三盘后约 **19:50–19:59 ET**（IBKR 75.20、INTC 54.85、NOK 7.36、SPCX 128.96），**不是周四盘中或盘前成交**。指数现价仍停在周三官方收：道指 **50182.95（+0.33%）**，标普 500 **7182.78（−0.25%）**，纳斯达克综指 **23585.80（−0.62%）**。Yahoo 股指期货 regularMarketTime 约 **12:59 ET 11/26**：YM=F **50443（+0.43%）**，ES=F **7234.50（+0.54%）**，NQ=F **26221.25（+0.46%）**；1 分钟最后成交仍约 **11/25 23:58 ET**（NQ 最后 26389.75，相对 prev 约 +1.11%）。相对上档约 12:36 ET 的 50456 / 7236.00 / 26236.75，本档期货略回吐，**不够抬**。十年期美债收益率仍停在周三 14:59 ET 收盘 **4.848%（−1.14%）**。WTI Yahoo 现价约 **84.90**（regularMarketTime 约 13:32 ET；1 分钟最后约 84.42，11/25 23:58 ET）；布伦特现价约 **91.62**（约 13:31 ET；最后约 91.17，23:56 ET）；黄金现价约 **3596.9**（约 13:32 ET；最后约 3620.4，23:58 ET）。VIX Yahoo 仍给出 11/26 11:30 ET **26.80**，previousClose **28.29**（约 −5.27%；与第四档相同）。假期打印与分母或有修正，**不以期货或 VIX 单独抬升**。

上一档：`reports/2026-11-26/intraday-news.md` 盘中第四档（感恩节休市，**SILENT**；commit 8add929 / state body d66d367 / tip body 1b04324 / tip f336428 / tip record 1941f6f）。盘中第三档（感恩节休市，**SILENT**；commit bbfe9cd）。盘中第二档（感恩节休市，**SILENT**；commit bf0e662）。盘中第一档（感恩节休市，**SILENT**；commit 99bf294）。盘前新闻（感恩节休市，**SILENT**；commit a1af96b）。11/25 盘中第六档 SHORT（SpaceX IR Trump Account 出资承诺）；第五档 SHORT（FCC DA-26-1273）；第四档 SHORT（GDPNow 2.9%）；盘前 SHORT（BEA 10 月 PCE 与三季度 GDP 二次估值）。本窗已报事项标续，无新的抬升节点。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---|---:|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 64 只副本（sha256 `dad4b148…`，generated_at 2026-10-04），本档未现场复核 | 本地副本 | 64 | 见既有名单 |
| 关注 | 双机离线，HMAC 关注列表本档不可读 | **暂不可用** | — | — |
| **去重合计** | 沿用第三档 universe.json，本档未读到新名单 | — | **67** | 重叠：持仓∩选股 SPCX；关注不可用，不计入新票 |

---

## 1. 宏观（本窗；官方节点优先）

- **交易日历（官方，写入口径而非短推）**：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 再确认 **Thursday, November 26, 2026** 感恩节休市（表内 `***`）；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘（合资格期权 1:15 p.m.）。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同日 Closed，11/27 Early Close 1:00 p.m.。这是已知日历，**不够抬**。
- **【标续，不重抬】美国经济分析局：10 月 PCE 与 2026 年三季度 GDP 第二次估值**。已在 11/25 盘前 SHORT。官方稿仍写 **EMBARGOED UNTIL RELEASE AT 8:30 a.m. EST, Wednesday, November 25, 2026**：GDP 二次估值稿为 **BEA 26–50**，三季度实际 GDP 二次估值折年率 **+4.3%**；PCE 稿为 **BEA 26–51**。本档再取首页、日程与两份解禁稿均为 200，内容与已报节点相同。**续、不重抬**。不把媒体对加息路径的评论写成官方表述，也不写政策预测。
- **【只记，不抬】总统社交帖评论已公布的 GDP 二次估值，并要求调查**。Truth Social 帖时间为 **11/26 09:24 ET**（落在第一档窗口内），前档已只记不抬。本窗 Finnhub general 约 **12:57 ET**、CNBC Top 约 **13:32 ET** 见「Trump demands probe into ‘record setting error’ after third-quarter GDP data gets massive revision higher」；Google News 约 **13:31 ET** 见 Al Jazeera 同类跟进。**GDP 4.3% 本身已 SHORT 并标续**；这不是本窗新的 BEA / 商务部官方统计打印，本档也未检索到商务部就「调查」发布的新官方稿（商务部新闻稿页 403）。按既有口径只记、不作为本窗抬升理由。不把社交帖或媒体对修订原因的定性写成官方结论。
- **【标续，不重抬】亚特兰大联储 GDPNow**：官网专页仍给出 **2026:Q4 现估值 2.9%**，**Updated: November 25, 2026**，下次 **December 01, 2026**，与 11/25 第四档已 SHORT 的打印点一致。这是模型现估值，不是联储或 FOMC 的官方预测。**标续、不重抬**。
- **联储官网**：本窗 Fed press_all / monetary / speeches RSS **0** 条新稿。最新新闻稿仍是已补记的 11/25 15:00 ET 两份 bcreg 门槛调整；最新讲稿仍是 Bowman 11/25 07:25 ET 监管稿，已只记不抬。11/26 与 11/27 理事会讲稿与货币政策/bcreg 新闻稿探测均为 **404**。联储 11 月日历再确认感恩节当日条目写明：当日安排的每日与每周统计发布顺延至 **11/27**。无新的重大官方宏观打印。
- **联邦公报**：11/26 感恩节当日公示 API **count=0**；Public Inspection 按 `available_on=2026-11-26` 与 `available_on=2026-11-27` 均为 200 且 **count=0**。newest 与 11/27 日期条目仍是总统文件、Sunshine Act、地方铁道申请等（count=137），与上档已见的 11/27 预告条目同类，不是本窗新的宏观数据打印，**不抬**。
- **白宫简报厅**：可见条目的 datetime 仍停在 November 25（最晚约 19:38 ET），未见标注 November 26, 2026 的新官方条目。已在前档只记，本档不重抬。
- **【标续，不重抬】USTR 11/25 官网稿**。新闻列表本档再取，日期仍停在 2026-11-25（含对 14 个经济体的 301 调查认定与拟议应对、就巴西既有 301 行动征求意见等），**未见 11/26 新稿**。**续、不重抬**。不把尚未生效的拟议税率写成已落地事实。
- **外围与价量（不够抬）**：Finnhub general 本窗 **1** 条，即上述 GDP 调查媒体稿。CNBC Top 约 12:52 ET「Semiconductor chips are the new oil…」为特稿，约 13:27 ET Microdrama / 短视频稿不够抬。Google News 约 13:09 ET「Fed December Rate Hike Odds…」是媒体对加息概率的评论，**不写成联储官方立场**。期货较上档略回吐、VIX 仍为 11:30 ET 的 26.80，不够抬。

---

## 2. 持仓（本窗）

- **续 · SpaceX IR「向每份有效 Trump Account 出资一股新发行 A 类普通股」**：已在 **11/25 盘中第六档 SHORT**。本档再核官方稿 [IR 发布页](https://ir.spacex.com/updates/releases-details/2026/SpaceX-to-Invest-in-the-Next-Generation-of-Americans-2026-r_LYQ5cH94/default.aspx) 与 [官方 PDF](https://s21.q4cdn.com/184289198/files/doc_news/2026/Nov/25/SpaceX-to-Invest-in-the-Next-Generation-of-Americans.pdf) 均为 **200**；PDF **Last-Modified 仍为 Wed, 25 Nov 2026 19:15:25 GMT ≈ 14:15:25 ET**，与已报节点相同。官方 PDF 正文仍写公司向每份有效 Trump Account **出资一股新发行 A 类普通股**，并由 Musk **个人配捐相同数量的股份**（另述 Shotwell 个人赠股等），不是本窗新的加码声明。IR 更新列表页 200，但是前端壳，未见新标题。本窗 Google News 约 **13:22 ET** CBS「Elon Musk and SpaceX pledge two shares per U.S. child… doubling his commitment」是对同一已 SHORT 节点的媒体概括（把公司一股与个人配捐写成「两股 / 加倍」），**不以媒体标题当作新的官方加码**。**标续、不重抬**。
- **续 · FCC 官方部分授权 SpaceX Orbital Data Center / Starmind（DA-26-1273）**：已在 **11/25 盘中第五档 SHORT**。FCC 标题页本档最新可见条目仍是 11/25 新闻稿「FCC Authorizes 1 Million Satellites for Data Centers in Space」，附件仍指向既有授权文件；DA-26-1273 PDF 再取 200。本窗 Google News 约 12:49 ET「SpaceX Gets Approval to Launch 1 Million Data Center Satellites」与约 13:30 ET「European Southern Observatory criticizes approval of SpaceX’s one-million-satellite plan」是对已 SHORT 节点的媒体复述或第三方评论，**不是新的命令编号或补充授权**。**标续、不重抬**。
- **【只记，不抬】墨西哥总统寻求与美方讨论 SpaceX 使用墨西哥领空及发射场位置**：已在第三档只记（路透约 11:11 ET 等媒体转述，无 IR/8-K）。本窗未见新的发行人官网硬声明或 8-K。路透页本档仍为 401，未取得新正文。**维持只记，不重抬**。
- **【只记，不抬】媒体续写 Tesla / SpaceX 并购及其他第三方评论**。本窗 Finnhub / Yahoo 约 **12:46 ET**「Tesla: A SpaceX Merger Could Turn $5,000 Into $10,000」为 Yahoo 转载的媒体稿，不是发行人 8-K 或官网硬声明，**不计为 genuine 持仓命中**。Yahoo 约 **13:11 ET**「SpaceX Gets a Fresh Vote of Confidence From Cathie Wood」、约 **13:12 ET** TIKR「Nvidia Now Has 41% of Its Stock Portfolio in SpaceX…」，以及约 13:04 ET National Interest 评论稿，均为第三方评论。**只记、不抬**，也不把稿中测算或持仓比例写成官方事实。
- **【只记，不抬】媒体称 SpaceX 下调 Nvidia Blackwell 短期租用价格、以及 GPU 对华租户限制的媒体稿**。上档 SemiAnalysis / Stocks Down Under 与第四档 CNBC 约 12:04 ET 稿已只记。本窗未见新的官网/8-K 或可引用的商务部/BIS 新打印点（商务部新闻稿页 403）。**维持只记，不重抬**。
- **【标续，不重抬】媒体续写 SpaceX 与 NTIA BEAD / 约 7.38 亿美元补助**：已在前档只记。本窗未见新的 NTIA / 商务部官方稿（NTIA 新闻页仍 404）。**续、不重抬**。
- **续 · 媒体所传 Tesla / SpaceX 并购、俄勒冈与弗吉尼亚州检诉讼、Chad Gibbs 离职**：本窗未见新的发行人 8-K、官网硬声明或新的官方起诉/人事确认。**续、不重抬**。
- **【持仓】SPCX**：本窗 **无 8-K**，持仓 EDGAR 0。Finnhub 持仓窗内 **1** 条（上述 Yahoo 合并媒体稿，**genuine 0**）。Yahoo / Google News 窗内稿主要为 Trump Account 的媒体概括、Cathie Wood / Nvidia 组合等第三方评论，以及误挂到 SPCX 的 Alphabet 稿。价量仍是周三收 **127.44（+1.30%）**、盘后约 19:59 ET **128.96**，不够抬。
- **【持仓】INTC**：本窗 **无 8-K**，持仓 EDGAR 0。intel.com 新闻室首页 200，可见最新日期仍为 11/23，未见本窗新官方稿。Finnhub 窗内 0。Yahoo 窗内可见上述 TIKR 稿误挂到 INTC，不是英特尔官网声明。周三收 **54.47（−0.60%）**；盘后约 19:59 ET **54.85**。价量不够抬。
- **【持仓】NOK**：本窗 **无 8-K**，持仓 EDGAR 0。新闻室页 200，可见较新条目仍是 11/25 欧洲时间的 Foundation / Kaisa Nyberg 表彰稿，CMC Networks 走廊稿仍为 11/18，与上档条目相同（可见正文长度相同；不以本窗 Last-Modified 响应头当作新稿）。Finnhub 窗内 0。关注列表本档暂不可用。周三收 **7.30（−0.41%）**；盘后约 19:59 ET **7.36**。价量不够抬。
- **【持仓】IBKR**：本窗 **无 8-K**，持仓 EDGAR 0。Finnhub 窗内 0。IR 页 200，可见较新条目仍是既有三季度业绩（约 10/15）与 11/2 披露，未见本窗新官方稿。周三收 **74.74（+0.04%）**；盘后约 19:50 ET **75.20**。价量不够抬。

---

## 3. 选股（摘记，不抬持仓）

- EDGAR 本窗 **0** 条，无选股侧新申报。
- Finnhub 窗内公司新闻 **6** 条：除上述 SPCX/TSLA 合并媒体稿外，还有 AMZN/NFLX 感恩节转播、GOOGL/NVDA 转载的 Alphabet / Anthropic 评论稿，均不是持仓 8-K。
- **NVDA（选股只记）**：黄仁勋职务相关官方 8-K 已 SHORT = **续**。英伟达新闻室可见 11/26 一篇 GeForce NOW 社区博客（「Come for the Games, Stay for the Community」），上档已见，不是持仓硬事件，也不构成新的重大官方宏观。本窗 Yahoo 还有评级/催化剂类评论稿。**不抬**（NVDA 不在持仓）。
- **META / AMZN / MU / AMD / AAPL 等（选股只记）**：Yahoo 窗内可见基金持仓评论、Meta 印度诉讼、Micron / 华为、AMD 股份转售注册、Apple 下架 Talkie 等媒体稿。本窗 EDGAR 宇宙命中为 0，这些不是本窗可引用的新申报节点。只记，不抬持仓。
- 其他媒体（假期「市场关闭、期货涨跌」、加密永续、购物与开门指南等）选股侧只记，不抬持仓。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 1 条为 Yahoo 合并媒体稿，genuine 0；SpaceX IR Trump Account 与 FCC DA-26-1273 已 SHORT，本档再核官方稿与 PDF 无新节点，Last-Modified 未变，官方正文仍是一股加个人配捐；CBS「两股 / 加倍」是媒体概括，只记不抬；墨西哥领空、GPU 租金/对华租户限制、Cathie Wood / Nvidia 组合评论均为媒体转述，无官网/8-K，只记不抬；BEAD / 并购传闻 / 州检诉讼 / Gibbs 离职无新官方节点；INTC/NOK/IBKR 无新官方稿；假期价量不够抬。）
- `major_macro` = **false**（十月 PCE 与第三季度 GDP 二次估值 4.3% 已在 11/25 盘前 SHORT 并标续；总统 09:24 ET 社交帖及本窗 CNBC / Al Jazeera 媒体续写是对同一已公布修订的政治评论，不是新的 BEA 打印，只记不抬；GDPNow 2.9% / Updated Nov 25 / Next Dec 01 已在 11/25 第四档 SHORT，本档无新打印点；11/26 与 11/27 理事会讲稿与货币政策新闻稿探测为 404，Fed RSS 0 条；USTR 列表仍停在 11/25，无 11/26 新稿；联邦公报 11/26 与当日及 11/27 Public Inspection 均为 count=0；感恩节休市与周五提前收盘为已公布日历；期货、VIX 与外围新闻不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）

---

### 数据源与方法备注

- 触发 2026-11-26T18:40:26.564Z ≈ 13:40:26 ET / 02:40:26 HKT，较 :34 约晚 6 分 26 秒，**OBS-036 勿改 cron**。
- Finnhub：已跑，company-news **67/67**（calls=102，初拉 7 只 429 已补，无失败）；窗 12:42–13:45 ET 11/26 命中 6、持仓窗内 1（genuine 0）；general 1。密钥未写入工作目录或仓库。Finnhub quote 初拉 64/67，3 只已补，终为 67/67；报价时点为周三 16:00 ET 收盘。
- EDGAR 抽查（data.sec.gov，12:42–13:45 ET 11/26）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 0 条，读取 67/67。
- 官方抓取：本档主脚本无中段 `exit 0`，假期表与 IR 等随主清单跑完，另有第五档补抓与头信息；合计 200×184、404×365、403×10、500×2、401×3。Exa 未用。路透页 401，墨西哥领空一条维持上档已公开转载口径，本窗无新官网/8-K。
- 个股 1 分钟最后成交为周三盘后，不是周四盘中，也不是 IB Gateway 估值；持仓股数为 10/10 快照。BRK.B 日线图 404，已用 BRK-B 补到；CEG 一次成功。
- PCE/GDP 4.3%、GDPNow 2.9%、FCC DA-26-1273、SpaceX IR Trump Account、贴现纪要、Williams 讲稿、英伟达官方 8-K、州检诉讼、Tesla–SpaceX 无 8-K 的媒体合并稿、USTR 301、NTIA 11/23 BEAD、Bowman 讲稿、bcreg 门槛调整、Gibbs 离职、ECB 人事、总统社交帖与本窗 CNBC / Al Jazeera 媒体跟进、墨西哥领空媒体稿、CBS「两股 / 加倍」媒体概括 → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-11-27 约 02:50 HKT · #134 盘中新闻第五档（定时·部分降级·双机离线·持仓快照·关注暂不可用·选股本地副本未现场复核·Finnhub 67/67·EDGAR 67/67·11/26 感恩节休市·SILENT） · 只读

---

# 盘中新闻（持仓+选股+关注）· 2026-11-26 周四第四档（感恩节休市）

> 降级说明：ListMachines 约 01:45 HKT 显示 Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连** MacBook。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`），**本档未现场复核**。关注列表 **暂不可用**。股票池去重 **67**（沿用第三档 universe，本档未读到新名单）。Finnhub：**已跑**（盒子已有密钥文件，密钥未写入工作目录/仓库；company-news **67/67**，calls=102，初拉 7 只 429 已补成功：VST/WAL/WMT/WPM/XEL/XOM/ZION，无失败；窗 **11:36–12:45 ET 11/26** 命中 **0**、持仓窗内 **0**、genuine 0；general 0，源站 company / general 索引本窗无新时点）。Yahoo 1 分钟 includePrePost 初拉 BRK.B 404，已用 `BRK-B` 补成功，CEG 一次成功，补后符号 **78/78**（另写入 BRK-B 别名，共 79 条记录）。Finnhub quote 初拉 60/67，失败 7 只（VST/WAL/WMT/WPM/XEL/XOM/ZION）已补成功，**67/67**，报价时点为周三 16:00 ET，对照仍用 Yahoo 周三收，不把 Finnhub 报价写成周四成交。EDGAR **67/67**，命中 **0**。本档官方主脚本无中段 `exit 0`，假期表、SpaceX IR、FCC、GDPNow、联邦公报与联储 11/26 探测随主清单跑完，另补 IR 头信息、白宫/发行人页与路透页（路透 401）。合计 **200×152、404×352、403×8、500×2、401×3、000×1**（`jefferson20261125c` 探针 curl 失败；Public Inspection 带 `[is]` 的 11/25 与 11/26 路径仍为 500，`available_on=2026-11-26` 与 `2026-11-27` 均为 200 且 count=0；CNBC 11/26 live / 日页 404；NTIA 新闻页 404；`ir.spacex.com/news-events/press-releases` 404；Tesla IR 403；商务部新闻稿页 403）。`spacex.com/updates` 与 IR 列表页本档仍是几乎无正文的前端壳页。intel.com 新闻室首页 200，可见最新日期仍为 11/23，未见本窗新官方稿。Nokia 新闻室可见最新条目仍是 11/25 欧洲时间的 CMC Networks 走廊稿（与上档可见正文长度相同）。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT；本档为 11/26 第四档）· 运行时刻 2026-11-27 01:42 HKT / 12:42 ET
触发：2026-11-26T17:42:22.638Z ≈ 12:42:22 ET / 01:42:22 HKT，较 :34 约晚 **8 分 22 秒**，仍属第四档窗口，**OBS-036 勿改 cron**。
窗口：11/26 约 **11:36–12:42 ET**（接第三档 11:36 收口；抓取至 12:45 ET；已报事项标续，不重抬）。
行情口径：**2026-11-26 感恩节，NYSE / Nasdaq 官方确认全日休市**；11/27 周五提前于 **13:00 ET** 收盘（合资格期权 13:15 ET）。不要把本档价位写成周四日 K 或已开盘的美股成交。对照仍为周三 2026-11-25 RTH 收盘（IBKR 74.74、INTC 54.47、NOK Yahoo 7.30、SPCX 127.44）。个股 1 分钟最后成交仍停在周三盘后约 **19:50–19:59 ET**（IBKR 75.20、INTC 54.85、NOK 7.36、SPCX 128.96），**不是周四盘中或盘前成交**。指数现价仍停在周三官方收：道指 **50182.95（+0.33%）**，标普 500 **7182.78（−0.25%）**，纳斯达克综指 **23585.80（−0.62%）**。Yahoo 股指期货 regularMarketTime 约 **12:36 ET 11/26**：YM=F **50456（+0.45%）**，ES=F **7236.00（+0.56%）**，NQ=F **26236.75（+0.52%）**；1 分钟最后成交仍约 **11/25 23:58 ET**（NQ 最后 26389.75，相对 prev 约 +1.11%）。十年期美债收益率仍停在周三 14:59 ET 收盘 **4.848%（−1.14%）**。WTI Yahoo 现价约 **84.82**（1 分钟最后约 84.42，11/25 23:58 ET）；布伦特现价约 **91.63**（最后约 91.17，23:56 ET）；黄金现价约 **3594.9**（最后约 3620.4，23:58 ET）。VIX Yahoo 给出 11/26 11:30 ET **26.80**，previousClose **28.29**（约 −5.27%；上档约 11:25 ET 为 26.68）。假期打印与分母或有修正，**不以期货或 VIX 单独抬升**。

上一档：`reports/2026-11-26/intraday-news.md` 盘中第三档（感恩节休市，**SILENT**；commit bbfe9cd / state body d59e92a / tip body 121da60 / tip eee6a2a / tip record a977311）。盘中第二档（感恩节休市，**SILENT**；commit bf0e662）。盘中第一档（感恩节休市，**SILENT**；commit 99bf294）。盘前新闻（感恩节休市，**SILENT**；commit a1af96b）。11/25 盘中第六档 SHORT（SpaceX IR Trump Account 出资承诺）；第五档 SHORT（FCC DA-26-1273）；第四档 SHORT（GDPNow 2.9%）；盘前 SHORT（BEA 10 月 PCE 与三季度 GDP 二次估值）。本窗已报事项标续，无新的抬升节点。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---|---:|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 64 只副本（sha256 `dad4b148…`，generated_at 2026-10-04），本档未现场复核 | 本地副本 | 64 | 见既有名单 |
| 关注 | 双机离线，HMAC 关注列表本档不可读 | **暂不可用** | — | — |
| **去重合计** | 沿用第三档 universe.json，本档未读到新名单 | — | **67** | 重叠：持仓∩选股 SPCX；关注不可用，不计入新票 |

---

## 1. 宏观（本窗；官方节点优先）

- **交易日历（官方，写入口径而非短推）**：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 再确认 **Thursday, November 26, 2026** 感恩节休市（表内 `***`）；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘（合资格期权 1:15 p.m.）。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同日 Closed，11/27 Early Close 1:00 p.m.。这是已知日历，**不够抬**。
- **【标续，不重抬】美国经济分析局：10 月 PCE 与 2026 年三季度 GDP 第二次估值**。已在 11/25 盘前 SHORT。官方稿仍写 **EMBARGOED UNTIL RELEASE AT 8:30 a.m. EST, Wednesday, November 25, 2026**：GDP 二次估值稿为 **BEA 26–50**，三季度实际 GDP 二次估值折年率 **+4.3%**；PCE 稿为 **BEA 26–51**。本档再取首页、日程与两份解禁稿均为 200，内容与已报节点相同。**续、不重抬**。不把媒体对加息路径的评论写成官方表述，也不写政策预测。
- **【只记，不抬】总统社交帖评论已公布的 GDP 二次估值**。Truth Social 帖时间为 **11/26 09:24 ET**（落在第一档窗口内）。第三档已写 BNN/AP 跟进只记不抬。本窗 Google News 约 **11:39 ET** 仍有《New Hampshire Union Leader》等对同一条的媒体续写。**GDP 4.3% 本身已 SHORT 并标续**；这不是本窗新的 BEA / 商务部官方统计打印，本档也未检索到商务部就「调查」发布的新官方稿（商务部新闻稿页 403）。按既有口径只记、不作为本窗抬升理由。不把社交帖对修订原因的定性写成官方结论。
- **【标续，不重抬】亚特兰大联储 GDPNow**：官网专页仍给出 **2026:Q4 现估值 2.9%**，**Updated: November 25, 2026**，下次 **December 01, 2026**，与 11/25 第四档已 SHORT 的打印点一致。这是模型现估值，不是联储或 FOMC 的官方预测。**标续、不重抬**。
- **联储官网**：本窗 Fed press_all / monetary / speeches RSS **0** 条新稿。最新新闻稿仍是已补记的 11/25 15:00 ET 两份 bcreg 门槛调整；最新讲稿仍是 Bowman 11/25 07:25 ET 监管稿，已只记不抬。11/26 理事会讲稿与货币政策/其他/执法/bcreg 新闻稿探测均为 **404**（含本档补探测）。联储 11 月日历再确认感恩节当日条目写明：当日安排的每日与每周统计发布顺延至 **11/27**。无新的重大官方宏观打印。
- **联邦公报**：11/26 感恩节当日公示 API **count=0**；Public Inspection 按 `available_on=2026-11-26` 与 `available_on=2026-11-27` 均为 200 且 **count=0**。newest 索引已出现 11/27 日期条目（总统文件、Sunshine Act、地方铁道申请等，count=137），与上档已见的 11/27 预告条目同类，不是本窗新的宏观数据打印，**不抬**。
- **白宫简报厅**：可见条目仍停在 November 25（含 Thanksgiving Day, 2026 公告等），未见标注 November 26, 2026 的新官方条目。已在前档只记，本档不重抬。
- **【标续，不重抬】USTR 11/25 官网稿**。新闻列表本档再取，日期仍停在 2026-11-25（含对 14 个经济体的 301 调查认定与拟议应对、就巴西既有 301 行动征求意见，以及中美 Board of Trade 农业工作组第一次会议读出），**未见 11/26 新稿**。**续、不重抬**。不把尚未生效的拟议税率写成已落地事实。
- **外围与价量（不够抬）**：Finnhub general 本窗 **0** 条。CNBC Top 约 12:39 ET「Microdrama apps…」与假期「何地开门」类稿不够抬。加拿大股市、金价媒体评论、期货与 VIX 不够抬。

---

## 2. 持仓（本窗）

- **续 · SpaceX IR「向每份有效 Trump Account 出资一股新发行 A 类普通股」**：已在 **11/25 盘中第六档 SHORT**。本档再核官方稿 [IR 发布页](https://ir.spacex.com/updates/releases-details/2026/SpaceX-to-Invest-in-the-Next-Generation-of-Americans-2026-r_LYQ5cH94/default.aspx) 与 [官方 PDF](https://s21.q4cdn.com/184289198/files/doc_news/2026/Nov/25/SpaceX-to-Invest-in-the-Next-Generation-of-Americans.pdf) 均为 **200**；PDF **Last-Modified 仍为 Wed, 25 Nov 2026 19:15:25 GMT ≈ 14:15:25 ET**，与已报节点相同。IR 更新列表页 200，但是前端壳，未见新标题。本窗 Yahoo / Google News 约 11:40–12:15 ET 的「每名美国儿童获赠股份 / SpaceX President Joins Musk in $18 billion Share Donation」等，是对同一官方节点的媒体复述或加料标题，**不以媒体测算金额或未由官网确认的「总裁加入」表述当作新的官方节点**。**标续、不重抬**。
- **续 · FCC 官方部分授权 SpaceX Orbital Data Center / Starmind（DA-26-1273）**：已在 **11/25 盘中第五档 SHORT**。FCC 标题页本档最新可见条目仍是 11/25 新闻稿「FCC Authorizes 1 Million Satellites for Data Centers in Space」，附件仍指向既有授权文件；DA-26-1273 PDF 再取 200。无新的命令编号或补充授权。**标续、不重抬**。
- **【只记，不抬】墨西哥总统寻求与美方讨论 SpaceX 使用墨西哥领空及发射场位置**：已在第三档只记（路透约 11:11 ET 等媒体转述，无 IR/8-K）。本窗未见新的发行人官网硬声明或 8-K。路透页本档仍为 401，未取得新正文。**维持只记，不重抬**。不把尚未举行的双边会议或「搬迁发射场」写成已决定事实。
- **【只记，不抬】媒体称 SpaceX 下调 Nvidia Blackwell 短期租用价格、以及本窗 GPU 对华租户限制的媒体稿**。上档 SemiAnalysis / Stocks Down Under 转述已只记。本窗 CNBC 约 **12:04 ET**「Nvidia chip buyers told to rule out Chinese renters to purchase GPUs, sources say」属消息源转述，摘要提到 USTR Greer 周三在电视节目中谈及 BIS 规则旨在堵住漏洞；这不是本窗新的官网/8-K 或可引用的商务部/BIS 新打印点（商务部新闻稿页 403）。只记、不抬，也不把未由官方确认的报价或执行细节写成事实。
- **【标续，不重抬】媒体续写 SpaceX 与 NTIA BEAD / 约 7.38 亿美元补助**：已在前档只记。本窗未见新的 NTIA / 商务部官方稿（NTIA 新闻页仍 404）。**续、不重抬**。
- **续 · 媒体所传 Tesla / SpaceX 并购、俄勒冈与弗吉尼亚州检诉讼**：本窗未见新的发行人 8-K、官网硬声明或新的官方起诉节点。Yahoo 约 12:00 ET「Elon Musk didn’t sell a single share in SpaceX’s record $85.7B IPO…」是媒体评论/对比稿，不是本窗新的官方节点，**不以稿中金额当作官方事实**。**续、不重抬**。
- **续 · 媒体称 Starlink 商务运营副总裁 Chad Gibbs 离职**：已在第二档只记（无官网/8-K）。本窗无新的官方确认。**维持只记，不重抬**。
- **【持仓】SPCX**：本窗 **无 8-K**，持仓 EDGAR 0。Finnhub 持仓窗内 **0**。Yahoo / Google News 窗内稿主要为 Trump Account 的第三方复述。价量仍是周三收 **127.44（+1.30%）**、盘后约 19:59 ET **128.96**，不够抬。
- **【持仓】INTC**：本窗 **无 8-K**，持仓 EDGAR 0。intel.com 新闻室首页 200，可见最新日期仍为 11/23（Upcoming investor conferences / Viettel 等），未见本窗新官方稿。Finnhub 窗内 0。周三收 **54.47（−0.60%）**；盘后约 19:59 ET **54.85**。价量不够抬。
- **【持仓】NOK**：本窗 **无 8-K**，持仓 EDGAR 0。新闻室页 200，可见较新条目仍是 11/25 欧洲时间的 CMC Networks 走廊稿与学术表彰，不是本窗新的发行人硬声明（响应头 Last-Modified 为抓取前后的动态时点，可见正文与上档长度相同，不以响应头当作新稿）。Finnhub 窗内 0。关注列表本档暂不可用。周三收 **7.30（−0.41%）**；盘后约 19:59 ET **7.36**。价量不够抬。
- **【持仓】IBKR**：本窗 **无 8-K**，持仓 EDGAR 0。Finnhub 窗内 0。IR 页 200，可见较新条目仍是既有三季度业绩与 11/2 月度指标，未见本窗新官方稿。周三收 **74.74（+0.04%）**；盘后约 19:50 ET **75.20**。价量不够抬。

---

## 3. 选股（摘记，不抬持仓）

- EDGAR 本窗 **0** 条，无选股侧新申报。
- Finnhub 窗内公司新闻 **0** 条。
- **NVDA（选股只记）**：黄仁勋职务相关官方 8-K 已 SHORT = **续**。英伟达新闻室可见 11/26 一篇 GeForce NOW 社区博客，不是持仓硬事件，也不构成新的重大官方宏观。本窗 Yahoo / 媒体还有信用评级审视、对华租户限制（见持仓只记）等评论稿。**不抬**（NVDA 不在持仓）。
- **META / AMZN / MU 等（选股只记）**：Yahoo 窗内可见 Meta 与 Amazon 谈判、云流量、存储预测等媒体稿，未见本窗持仓 8-K。只记，不抬持仓。
- 其他媒体（假期「市场关闭、期货涨跌」、购物与开门指南等）选股侧只记，不抬持仓。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 0 genuine 0；SpaceX IR Trump Account 与 FCC DA-26-1273 已 SHORT，本档再核官方稿与 PDF 无新节点，Last-Modified 未变；墨西哥领空、GPU 租金/对华租户限制、IPO 评论均为媒体转述，无官网/8-K，只记不抬；BEAD / 并购传闻 / 州检诉讼 / Gibbs 离职无新官方节点；INTC/NOK/IBKR 无新官方稿；假期价量不够抬。）
- `major_macro` = **false**（十月 PCE 与第三季度 GDP 二次估值 4.3% 已在 11/25 盘前 SHORT 并标续；总统 09:24 ET 社交帖及本窗媒体续写是对同一已公布修订的政治评论，不是新的 BEA 打印，只记不抬；GDPNow 2.9% / Updated Nov 25 / Next Dec 01 已在 11/25 第四档 SHORT，本档无新打印点；11/26 理事会讲稿与货币政策新闻稿探测为 404，Fed RSS 0 条；USTR 列表仍停在 11/25，无 11/26 新稿；联邦公报 11/26 与当日及 11/27 Public Inspection 均为 count=0；感恩节休市与周五提前收盘为已公布日历；期货、VIX 与外围新闻不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）

---

### 数据源与方法备注

- 触发 2026-11-26T17:42:22.638Z ≈ 12:42:22 ET / 01:42:22 HKT，较 :34 约晚 8 分 22 秒，**OBS-036 勿改 cron**。
- Finnhub：已跑，company-news **67/67**（calls=102，初拉 7 只 429 已补，无失败）；窗 11:36–12:45 ET 11/26 命中 0、持仓窗内 0（genuine 0）；general 0（源站本窗无新索引时点）。密钥未写入工作目录或仓库。Finnhub quote 初拉 60/67，7 只已补，终为 67/67；报价时点为周三 16:00 ET 收盘。
- EDGAR 抽查（data.sec.gov，11:36–12:45 ET 11/26）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 0 条，读取 67/67。
- 官方抓取：本档主脚本无中段 `exit 0`，假期表与 IR 等随主清单跑完，另有第四档补抓与头信息；合计 200×152、404×352、403×8、500×2、401×3、000×1。Exa 未用。路透页 401，墨西哥领空一条维持上档已公开转载口径，本窗无新官网/8-K。
- 个股 1 分钟最后成交为周三盘后，不是周四盘中，也不是 IB Gateway 估值；持仓股数为 10/10 快照。BRK.B 日线图 404，已用 BRK-B 补到；CEG 一次成功。
- PCE/GDP 4.3%、GDPNow 2.9%、FCC DA-26-1273、SpaceX IR Trump Account、贴现纪要、Williams 讲稿、英伟达官方 8-K、州检诉讼、Tesla–SpaceX 无 8-K 的媒体合并稿、USTR 301、NTIA 11/23 BEAD、Bowman 讲稿、bcreg 门槛调整、Gibbs 离职、ECB 人事、总统社交帖与媒体跟进、墨西哥领空媒体稿 → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-11-27 约 01:53 HKT · #134 盘中新闻第四档（定时·部分降级·双机离线·持仓快照·关注暂不可用·选股本地副本未现场复核·Finnhub 67/67·EDGAR 67/67·11/26 感恩节休市·SILENT） · 只读

---

# 盘中新闻（持仓+选股+关注）· 2026-11-26 周四第三档（感恩节休市）

> 降级说明：ListMachines 约 00:37 HKT 显示 Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连** MacBook。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`），**本档未现场复核**。关注列表 **暂不可用**。股票池去重 **67**。Finnhub：**已跑**（盒子已有密钥文件，密钥未写入工作目录/仓库；company-news **67/67**，calls=101，初拉 6 只 429 已补成功：VST/WAL/WMT/WPM/XEL/XOM，无失败；窗 **10:40–11:45 ET 11/26** 命中 **9**、持仓窗内 **0**、genuine 0；general 1，源站 company 索引最新约 10:50 ET、general 约 10:40 ET）。Yahoo 1 分钟 includePrePost 初拉 BRK.B 404，已用 `BRK-B` 补成功，CEG 一次成功，补后 **78/78**。Finnhub quote 初拉 60/67，失败 7 只（PCG/RGLD/SIG/SII/SMR/SNDK/SO）已补成功，**67/67**。EDGAR **67/67**，命中 **0**。本档已去掉官方主脚本中段 `exit 0`，假期表、SpaceX IR、FCC、GDPNow、联邦公报与联储 11/26 探测随主清单跑完，另补 IR 头信息、白宫/发行人页与路透页（路透 401）。合计约 **200×126、404×358、403×6、500×2、401×2**（Public Inspection 带 `[is]` 的 11/25 与 11/26 路径仍为 500，`available_on=2026-11-26` 为 200 且 count=0；CNBC 11/26 live / 日页 404；NTIA 新闻页 404；`ir.spacex.com/news-events/press-releases` 404；Tesla IR 403；商务部新闻稿页 403）。`spacex.com/updates` 与 IR 列表页本档仍是几乎无正文的前端壳页。intel.com 新闻室首页 200，可见最新日期仍为 11/23，未见本窗新官方稿。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT；本档为 11/26 第三档）· 运行时刻 2026-11-27 00:36 HKT / 11:36 ET
触发：2026-11-26T16:36:31.030Z ≈ 11:36:31 ET / 00:36:31 HKT，较 :34 约晚 **2 分 31 秒**，仍属第三档窗口，**OBS-036 勿改 cron**。
窗口：11/26 约 **10:40–11:36 ET**（接第二档 10:40 收口；抓取至 11:45 ET；已报事项标续，不重抬）。
行情口径：**2026-11-26 感恩节，NYSE / Nasdaq 官方确认全日休市**；11/27 周五提前于 **13:00 ET** 收盘（合资格期权 13:15 ET）。不要把本档价位写成周四日 K 或已开盘的美股成交。对照仍为周三 2026-11-25 RTH 收盘（IBKR 74.74、INTC 54.47、NOK Yahoo 7.30、SPCX 127.44）。个股 1 分钟最后成交仍停在周三盘后约 **19:50–19:59 ET**（IBKR 75.20、INTC 54.85、NOK 7.36、SPCX 128.96），**不是周四盘中或盘前成交**。指数现价仍停在周三官方收：道指 **50182.95（+0.33%）**，标普 500 **7182.78（−0.25%）**，纳斯达克综指 **23585.80（−0.62%）**。Yahoo 股指期货 regularMarketTime 约 11:30 ET 11/26：YM=F **50483（+0.51%）**，ES=F **7246.75（+0.71%）**，NQ=F **26273.25（+0.66%）**；1 分钟最后成交仍约 **11/25 23:58 ET**（NQ 最后 26389.75，相对 prev 约 +1.11%）。十年期美债收益率仍停在周三 14:59 ET 收盘 **4.848%（−1.14%）**。WTI Yahoo 现价约 **84.96**（1 分钟最后约 84.42，11/25 23:58 ET）；布伦特现价约 **91.39**（最后约 91.17，23:56 ET）；黄金现价约 **3599.1**（最后约 3620.4，23:58 ET）。VIX Yahoo 给出 11/26 11:25 ET **26.68**，previousClose **28.29**（约 −5.69%；上档约 10:27 ET 同为 26.68）。假期打印与分母或有修正，**不以期货或 VIX 单独抬升**。

上一档：`reports/2026-11-26/intraday-news.md` 盘中第二档（感恩节休市，**SILENT**；commit bf0e662 / state body a6afdb9 / tip body 388a762 / tip ff30aa0 / tip record 1ed9cca）。盘中第一档（感恩节休市，**SILENT**；commit 99bf294）。盘前新闻（感恩节休市，**SILENT**；commit a1af96b）。11/25 盘中第六档 SHORT（SpaceX IR Trump Account 出资承诺）；第五档 SHORT（FCC DA-26-1273）；第四档 SHORT（GDPNow 2.9%）；盘前 SHORT（BEA 10 月 PCE 与三季度 GDP 二次估值）。本窗已报事项标续，无新的抬升节点。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---|---:|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 64 只副本（sha256 `dad4b148…`，generated_at 2026-10-04），本档未现场复核 | 本地副本 | 64 | 见既有名单 |
| 关注 | 双机离线，HMAC 关注列表本档不可读 | **暂不可用** | — | — |
| **去重合计** | — | — | **67** | 重叠：持仓∩选股 SPCX；关注不可用，不计入新票 |

---

## 1. 宏观（本窗；官方节点优先）

- **交易日历（官方，写入口径而非短推）**：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 再确认 **Thursday, November 26, 2026** 感恩节休市（表内 `***`）；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘（合资格期权 1:15 p.m.）。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同日 Closed，11/27 Early Close 1:00 p.m.。这是已知日历，**不够抬**。
- **【标续，不重抬】美国经济分析局：10 月 PCE 与 2026 年三季度 GDP 第二次估值**。已在 11/25 盘前 SHORT。官方稿仍写 **EMBARGOED UNTIL RELEASE AT 8:30 a.m. EST, Wednesday, November 25, 2026**（BEA 26–50）：三季度实际 GDP 二次估值折年率 **+4.3%**，较预估值上修 0.9 个百分点（预估 3.4%）。本档再取首页、日程与两份解禁稿均为 200，内容与已报节点相同。**续、不重抬**。不把媒体对加息路径的评论写成官方表述，也不写政策预测。
- **【只记，不抬】总统社交帖评论已公布的 GDP 二次估值**。[Truth Social / 转载](https://www.trumpstruth.org/statuses/43743) 显示时间为 **11/26 09:24 ET**（落在第一档窗口内，本窗之外）；本窗 BNN Bloomberg 约 **11:24 ET**、AP 等为同一条的媒体跟进。帖文称预估值是「假的」，要求立即调查商务部，并把二次估值 4.3% 写成「更正」。**GDP 4.3% 本身已 SHORT 并标续**；这不是本窗新的 BEA / 商务部官方统计打印，本档也未检索到商务部就「调查」发布的新官方稿。按既有口径只记、不作为本窗抬升理由。不把社交帖对修订原因的定性写成官方结论。
- **【标续，不重抬】亚特兰大联储 GDPNow**：官网专页仍给出 **2026:Q4 现估值 2.9%**，**Updated: November 25, 2026**，下次 **December 01, 2026**，与第四档已 SHORT 的打印点一致。这是模型现估值，不是联储或 FOMC 的官方预测。**标续、不重抬**。
- **联储官网**：本窗 Fed press_all / monetary / speeches RSS **0** 条新稿。最新新闻稿仍是已补记的 11/25 15:00 ET 两份 bcreg 门槛调整；最新讲稿仍是 Bowman 11/25 07:25 ET 监管稿，已只记不抬。11/26 理事会讲稿与货币政策/其他/执法/bcreg 新闻稿探测均为 **404**（含本档补探测）。纽约联储按日期探测的 `wil261126` 页面 200，但与 11/25 探测页体积相同，是站点壳页而不是新讲稿。联储 11 月日历写明感恩节当日统计发布顺延至 11/27。无新的重大官方宏观打印。
- **联邦公报**：11/26 感恩节当日公示 API **count=0**；Public Inspection 按 `available_on=2026-11-26` 为 200 且 **count=0**（`available_on=2026-11-27` 亦为 count=0）。newest 索引已出现 11/27 日期条目（总统文件、Sunshine Act、地方铁道申请等），不是本窗新的宏观数据打印，**不抬**。
- **白宫简报厅**：可见条目仍停在 November 25，未见标注 November 26, 2026 的新官方条目。11/25「Thanksgiving Day, 2026」公告等已在前档只记，本档不重抬。
- **【标续，不重抬】USTR 11/25 官网稿**。新闻列表本档再取，日期仍停在 2026-11-25（含对 14 个经济体的 301 调查认定与拟议应对、就巴西既有 301 行动征求意见，以及中美 Board of Trade 农业工作组第一次会议读出），**未见 11/26 新稿**。**续、不重抬**。不把尚未生效的拟议税率写成已落地事实。
- **【只记，不抬】特朗普与北约秘书长 Rutte 就乌克兰发表联合表述**。[CNBC](https://www.cnbc.com/2026/11/26/trump-nato-rutte-russia-ukraine-war.html) 稿写双方敦促俄罗斯避免扩大战争，并提及国防生产。页面显示首发约 05:45 ET，之后有更新；这是地缘政治与外交表述，**不是美国官方宏观数据或联储/FOMC 文本**，只记、不抬。
- **外围与价量（不够抬）**：Finnhub general 仅 1 条：路透约 10:40 ET「Hamas weighs response after Israel kills 10 people in Gaza」。TheStreet 约 11:17 ET「Scott Bessent sends the Fed a stern warning」属媒体评论，不是财政部或联储官网稿。加拿大央行加息预期、霍尔木兹油轮动态等不够抬。假期期货与 VIX 不够抬。

---

## 2. 持仓（本窗）

- **续 · SpaceX IR「向每份有效 Trump Account 出资一股新发行 A 类普通股」**：已在 **11/25 盘中第六档 SHORT**。本档再核官方稿 [IR 发布页](https://ir.spacex.com/updates/releases-details/2026/SpaceX-to-Invest-in-the-Next-Generation-of-Americans-2026-r_LYQ5cH94/default.aspx) 与 [官方 PDF](https://s21.q4cdn.com/184289198/files/doc_news/2026/Nov/25/SpaceX-to-Invest-in-the-Next-Generation-of-Americans.pdf) 均为 **200**；PDF **Last-Modified 仍为 Wed, 25 Nov 2026 19:15:25 GMT ≈ 14:15:25 ET**，与已报节点相同。IR 更新列表页 200，但是前端壳，未见新标题。本窗 Axios 约 **10:54 ET**「Musk makes $18 billion SpaceX stock pledge for every kid in America」是对同一官方节点的媒体复述，**不以媒体测算金额当作新的官方节点**。**标续、不重抬**。
- **续 · FCC 官方部分授权 SpaceX Orbital Data Center / Starmind（DA-26-1273）**：已在 **11/25 盘中第五档 SHORT**。FCC 标题页本档最新可见条目仍是 11/25 新闻稿「FCC Authorizes 1 Million Satellites for Data Centers in Space」，附件仍指向既有授权文件；DA-26-1273 PDF 再取 200。无新的命令编号或补充授权。本窗 Google News / DNE Africa 等「100 万颗卫星 / 太空数据中心获批」均为对同一节点的媒体跟进。**标续、不重抬**。
- **【只记，不抬】墨西哥总统寻求与美方讨论 SpaceX 使用墨西哥领空及发射场位置**。[Reuters](https://www.streetinsider.com/Reuters/Mexico+seeking+talks+with+US+on+SpaceX+airspace+use/27404751.html) 约 **11:11 ET**、Anadolu 等引述 Claudia Sheinbaum 在周四记者会上表示，墨西哥希望通过使馆安排与美国空间主管机关开会，讨论使用墨西哥领空的许可、频次，以及「如有必要」是否调整发射区；背景是上周 Starship 残骸出现在 Tamaulipas 沿岸、Profepa 仍在调查。稿件写美国使馆与 SpaceX 未立即置评。这是外国政府公开表态的媒体转述，**不是本窗发行人 8-K 或 SpaceX IR 官网新硬声明**（本窗持仓 EDGAR 0、IR 列表页无新标题、官方 Trump Account 稿 Last-Modified 未变）。按既有口径只记、不抬。不把尚未举行的双边会议或「搬迁发射场」写成已决定事实。
- **【只记，不抬】媒体称 SpaceX 下调 Nvidia Blackwell 短期租用价格最多约 35%**。本窗 Stocks Down Under / SemiAnalysis 转述等称，小规模现货集群租金大约从每 GPU 小时 15–15.50 美元调至 10–12 美元。这是第三方研究/媒体转述，**未见本窗 SpaceX IR 或 8-K**。只记、不抬，也不把未由官方确认的报价写成事实。
- **【标续，不重抬】媒体续写 SpaceX 与 NTIA BEAD / 约 7.38 亿美元补助**：已在前档只记。本窗未见新的 NTIA / 商务部官方稿（NTIA 新闻页仍 404）。**续、不重抬**。
- **续 · 媒体所传 Tesla / SpaceX 并购、俄勒冈与弗吉尼亚州检诉讼**：本窗未见新的发行人 8-K、官网硬声明或新的官方起诉节点。**续、不重抬，也不把媒体金额当成事实**。
- **续 · 媒体称 Starlink 商务运营副总裁 Chad Gibbs 离职**：已在第二档只记（无官网/8-K）。本窗无新的官方确认。**维持只记，不重抬**。
- **【持仓】SPCX**：本窗 **无 8-K**，持仓 EDGAR 0。Finnhub 持仓窗内 **0**。Yahoo / Google News 窗内稿主要为 Trump Account、FCC 授权的第三方复述，以及墨西哥领空讨论与 GPU 租金媒体稿，genuine 0。价量仍是周三收 **127.44（+1.30%）**、盘后约 19:59 ET **128.96**，不够抬。
- **【持仓】INTC**：本窗 **无 8-K**，持仓 EDGAR 0。intel.com 新闻室首页 200，可见最新日期仍为 11/23（Upcoming investor conferences / Viettel 等），未见本窗新官方稿。Finnhub 窗内 0。周三收 **54.47（−0.60%）**；盘后约 19:59 ET **54.85**。价量不够抬。
- **【持仓】NOK**：本窗 **无 8-K**，持仓 EDGAR 0。新闻室页 200，可见较新条目仍是 11/25 欧洲时间的 CMC Networks 走廊稿与学术表彰，不是本窗新的发行人硬声明。Finnhub 窗内 0。Google News 有欧洲交易时段涨跌与旧「AI 订单 / Nvidia 减持」复述，不当成本窗官方节点。关注列表本档暂不可用。周三收 **7.30（−0.41%）**；盘后约 19:59 ET **7.36**。价量不够抬。
- **【持仓】IBKR**：本窗 **无 8-K**，持仓 EDGAR 0。Finnhub 窗内 0。IR 页 200，未见本窗新官方稿。Yahoo RSS 约 11:25 ET 误挂「Fidelity Files For Spot Chainlink ETF On Nasdaq」，与 IBKR 无关，忽略。周三收 **74.74（+0.04%）**；盘后约 19:50 ET **75.20**。价量不够抬。

---

## 3. 选股（摘记，不抬持仓）

- EDGAR 本窗 **0** 条，无选股侧新申报。
- Finnhub 窗内公司新闻 **9** 条，分布在 NVDA（3）、CRWV（2）、META（2）、AMD（1）、NBIS（1），均为评论或 co-mention，不是持仓硬事件。
- **NVDA（选股只记）**：黄仁勋职务相关官方 8-K 已 SHORT = **续**。本窗 247wallst 等「一个月跌约 31% / S&P 治理警告」属媒体评论。**不抬**（NVDA 不在持仓）。
- **CRWV / META（选股只记）**：Yahoo 约 11:31 ET「CoreWeave Seeks $4.5 Billion Meta-Backed Loan」、247wallst 约 10:48 ET 利率评论等，是选股侧融资/信贷媒体稿，未见本窗持仓 8-K。只记，不抬持仓。
- 其他媒体（假期「市场关闭、期货上涨」、沃尔玛/亚马逊购物、BJ’s 感恩节关门等）选股侧只记，不抬持仓。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 0 genuine 0；SpaceX IR Trump Account 与 FCC DA-26-1273 已 SHORT，本档再核官方稿与 PDF 无新节点，Last-Modified 未变；墨西哥总统谈领空许可与发射场位置、以及 GPU 租金下调，均为媒体转述，无官网/8-K，只记不抬；BEAD / 并购传闻 / 州检诉讼 / Gibbs 离职无新官方节点；INTC/NOK/IBKR 无新官方稿；假期价量不够抬。）
- `major_macro` = **false**（十月 PCE 与第三季度 GDP 二次估值 4.3% 已在 11/25 盘前 SHORT 并标续；总统 09:24 ET 社交帖及本窗媒体复述是对同一已公布修订的政治评论，不是新的 BEA 打印，只记不抬；GDPNow 2.9% / Updated Nov 25 / Next Dec 01 已在第四档 SHORT，本档无新打印点；11/26 理事会讲稿与货币政策新闻稿探测为 404，Fed RSS 0 条；USTR 列表仍停在 11/25，无 11/26 新稿；联邦公报 11/26 与当日 Public Inspection 均为 count=0；特朗普–北约联合表述只记不抬；感恩节休市与周五提前收盘为已公布日历；期货、VIX 与外围新闻不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）

---

### 数据源与方法备注

- 触发 2026-11-26T16:36:31.030Z ≈ 11:36:31 ET / 00:36:31 HKT，较 :34 约晚 2 分 31 秒，**OBS-036 勿改 cron**。
- Finnhub：已跑，company-news **67/67**（calls=101，初拉 6 只 429 已补，无失败）；窗 10:40–11:45 ET 11/26 命中 9、持仓窗内 0（genuine 0）；general 1（源站 company 索引最新约 10:50 ET、general 约 10:40 ET）。密钥未写入工作目录或仓库。Finnhub quote 初拉 60/67，7 只已补，终为 67/67；报价时点为周三 16:00 ET 收盘。
- EDGAR 抽查（data.sec.gov，10:40–11:45 ET 11/26）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 0 条，读取 67/67。
- 官方抓取：本档去掉主脚本中段 `exit 0`，假期表与 IR 等随主清单跑完，另有第三档补抓；合计约 200×126、404×358、403×6、500×2、401×2。Exa 未用。路透页 401，改用已公开的转载与其他来源交叉核对墨西哥领空一条。
- 个股 1 分钟最后成交为周三盘后，不是周四盘中，也不是 IB Gateway 估值；持仓股数为 10/10 快照。BRK.B 日线图 404，已用 BRK-B 补到；CEG 一次成功。
- PCE/GDP 4.3%、GDPNow 2.9%、FCC DA-26-1273、SpaceX IR Trump Account、贴现纪要、Williams 讲稿、英伟达官方 8-K、州检诉讼、Tesla–SpaceX 无 8-K 的媒体合并稿、USTR 301、NTIA 11/23 BEAD、Bowman 讲稿、bcreg 门槛调整、Gibbs 离职、ECB 人事 → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-11-27 约 00:45 HKT · #134 盘中新闻第三档（定时·部分降级·双机离线·持仓快照·关注暂不可用·选股本地副本未现场复核·Finnhub 67/67·EDGAR 67/67·11/26 感恩节休市·SILENT） · 只读

---

# 盘中新闻（持仓+选股+关注）· 2026-11-26 周四第二档（感恩节休市）

> 降级说明：ListMachines 约 23:41 HKT 显示 Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连** MacBook。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`），**本档未现场复核**。关注列表 **暂不可用**。股票池去重 **67**。Finnhub：**已跑**（盒子已有密钥文件，密钥未写入工作目录/仓库；company-news **67/67**，calls=97，初拉 5 只 429 已补成功：WAL/WMT/WPM/XEL/XOM；CVX 初拉 SSL 失败后已补成功，无失败；窗 **09:42–10:50 ET 11/26** 命中 **0**、持仓窗内 **0**、genuine 0；general 1，源站 general 索引最新约 09:50 ET，公司索引本窗无新的窗内时间戳）。Yahoo 1 分钟 includePrePost 初拉 **76/78**（BRK.B 404、CEG 超时），本档已用 `BRK-B` 与 CEG 补成功，补后 **78/78**。EDGAR **67/67**，命中 **0**。官方页主抓取后因脚本中段 `exit 0` 提前结束，本档另补 NYSE / Nasdaq 假期表、SpaceX IR 已报稿与 PDF、FCC 标题页与 DA-26-1273、GDPNow、联邦公报 11/26 与 Public Inspection、USTR、联储 RSS 与 11/26 新闻稿探测、CNBC ECB 稿等；合计约 **200×115、404×252、403×6、500×3**（Public Inspection 带 `[is]` 的路径仍为 500，改用 `available_on=2026-11-26` 为 200 且 count=0；CNBC 11/26 live / 日页 404；NTIA 新闻页 404；`ir.spacex.com/news-events/press-releases` 404；商务部新闻稿页 403）。`spacex.com/updates` 与 IR 列表页本档仍是几乎无正文的前端壳页。Tesla IR 本档未再作为必要项强取。intel.com 新闻室首页 200，可见最新日期仍为 11/23，未见本窗新官方稿。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT；本档为 11/26 第二档）· 运行时刻 2026-11-26 23:39 HKT / 10:39 ET
触发：2026-11-26T15:39:58.043Z ≈ 10:39:58 ET / 23:39:58 HKT，较 :34 约晚 **5 分 58 秒**，仍属第二档窗口，**OBS-036 勿改 cron**。
窗口：11/26 约 **09:42–10:40 ET**（接第一档 09:42 收口；抓取至 10:50 ET；已报事项标续，不重抬）。
行情口径：**2026-11-26 感恩节，NYSE / Nasdaq 官方确认全日休市**；11/27 周五提前于 **13:00 ET** 收盘（合资格期权 13:15 ET）。不要把本档价位写成周四日 K 或已开盘的美股成交。对照仍为周三 2026-11-25 RTH 收盘（IBKR 74.74、INTC 54.47、NOK Yahoo 7.30、SPCX 127.44）。个股 1 分钟最后成交仍停在周三盘后约 **19:50–19:59 ET**（IBKR 75.20、INTC 54.85、NOK 7.36、SPCX 128.96），**不是周四盘中或盘前成交**。指数现价仍停在周三官方收：道指 **50182.95（+0.33%）**，标普 500 **7182.78（−0.25%）**，纳斯达克综指 **23585.80（−0.62%）**。Yahoo 股指期货 regularMarketTime 约 10:32 ET 11/26：YM=F **50508（+0.56%）**，ES=F **7248.25（+0.73%）**，NQ=F **26272（+0.66%）**；1 分钟最后成交仍约 **11/25 23:58 ET**（NQ 最后 26389.75，相对 prev 约 +1.11%）。十年期美债收益率仍停在周三 14:59 ET 收盘 **4.848%（−1.14%）**。WTI Yahoo 现价约 **84.95**（1 分钟最后约 84.42，11/25 23:58 ET）；布伦特现价约 **91.50**（最后约 91.17，23:56 ET）；黄金现价约 **3598.7**（最后约 3620.4，23:58 ET）。VIX Yahoo 给出 11/26 10:27 ET **26.68**，previousClose **28.29**（约 −5.69%；上档约 09:29 ET 为 27.04）。假期打印与分母或有修正，**不以期货或 VIX 单独抬升**。

上一档：`reports/2026-11-26/intraday-news.md` 盘中第一档（感恩节休市，**SILENT**；commit 99bf294 / state body c0c0ef2 / tip body 7e6136d / tip f5d3088 / tip record 1d9c6d9）。盘前新闻（感恩节休市，**SILENT**；commit a1af96b）。11/25 盘中第六档 SHORT（SpaceX IR Trump Account 出资承诺）；第五档 SHORT（FCC DA-26-1273）；第四档 SHORT（GDPNow 2.9%）；盘前 SHORT（BEA 10 月 PCE 与三季度 GDP 二次估值）。本窗已报事项标续，无新的抬升节点。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---|---:|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 64 只副本（sha256 `dad4b148…`，generated_at 2026-10-04），本档未现场复核 | 本地副本 | 64 | 见既有名单 |
| 关注 | 双机离线，HMAC 关注列表本档不可读 | **暂不可用** | — | — |
| **去重合计** | — | — | **67** | 重叠：持仓∩选股 SPCX；关注不可用，不计入新票 |

---

## 1. 宏观（本窗；官方节点优先）

- **交易日历（官方，写入口径而非短推）**：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 再确认 **Thursday, November 26, 2026** 感恩节休市（表内 `***`）；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘（合资格期权 1:15 p.m.）。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同日 Closed，11/27 Early Close 1:00 p.m.。这是已知日历，**不够抬**。
- **【标续，不重抬】美国经济分析局：10 月 PCE 与 2026 年三季度 GDP 第二次估值**。已在 11/25 盘前 SHORT。官方稿仍写 **EMBARGOED UNTIL RELEASE AT 8:30 a.m. EST, Wednesday, November 25, 2026**（BEA 26–50）：三季度实际 GDP 二次估值折年率 **+4.3%**，较预估值上修 0.9 个百分点（预估 3.4%）。本档再取首页与两份解禁稿均为 200，内容与已报节点相同。本窗 247wallst 约 **10:28 ET**「Q3 GDP Revised Up to 4.3%」是对同一官方打印的媒体复述，**不是本窗新的官方数据**。**续、不重抬**。不把媒体对加息路径的评论写成官方表述，也不写政策预测。
- **【标续，不重抬】亚特兰大联储 GDPNow**：官网专页仍给出 **2026:Q4 现估值 2.9%**，**Updated: November 25, 2026**，下次 **December 01, 2026**，与第四档已 SHORT 的打印点一致。这是模型现估值，不是联储或 FOMC 的官方预测。**标续、不重抬**。
- **联储官网**：本窗 Fed press_all / monetary / speeches RSS **0** 条新稿。最新新闻稿仍是已补记的 11/25 15:00 ET 两份 bcreg 门槛调整；最新讲稿仍是 Bowman 11/25 07:25 ET 监管稿，已只记不抬。11/26 理事会讲稿与货币政策/其他/执法/bcreg 新闻稿探测均为 **404**。无新的重大官方宏观打印。
- **联邦公报**：11/26 感恩节当日公示 API **count=0**；Public Inspection 按 `available_on=2026-11-26` 补抓为 200 且 **count=0**。无本窗新的宏观打印。
- **白宫简报厅**：未见标注 November 26, 2026 的新条目。11/25「Thanksgiving Day, 2026」公告等已在前档只记，本档不重抬。
- **【标续，不重抬】USTR 11/25 两份官网稿**（对 14 个经济体的 301 调查认定与拟议应对；就巴西既有 301 行动提出修改并征求意见）。新闻列表本档再取仍是这两份 11/25 节点，**未见第三份新稿**。**续、不重抬**。不把尚未生效的拟议税率写成已落地事实。
- **【只记，不抬】欧元区人事：西班牙前央行行长 Pablo Hernández de Cos 获支持出任欧洲央行下任行长**。已在第一档按 [CNBC](https://www.cnbc.com/2026/11/26/pablo-hernandez-de-cos-ecb-president.html) 约 09:20 ET 稿只记。本窗 CNBC 置顶约 **10:28 ET** 为同一条人事进展的更新，**不是美国官方宏观数据打印，也不是联储或 FOMC 文本**，继续只记、不作为本窗抬升理由。不把尚未完成的任命写成已生效事实。
- **外围与价量（不够抬）**：Finnhub general 仅 1 条：路透约 09:50 ET「Israel's Eisenkot reaches deal with left-wing faction as coalition talks gain steam」。CNBC 约 09:47 ET「Altria explores takeover of UK's Imperial Brands」（不在股票池）。假期期货与 VIX、原油地缘稿均不够抬。

---

## 2. 持仓（本窗）

- **续 · SpaceX IR「向每份有效 Trump Account 出资一股新发行 A 类普通股」**：已在 **11/25 盘中第六档 SHORT**。本档再核官方稿 [IR 发布页](https://ir.spacex.com/updates/releases-details/2026/SpaceX-to-Invest-in-the-Next-Generation-of-Americans-2026-r_LYQ5cH94/default.aspx) 与 [官方 PDF](https://s21.q4cdn.com/184289198/files/doc_news/2026/Nov/25/SpaceX-to-Invest-in-the-Next-Generation-of-Americans.pdf) 均为 **200**；日期仍为 November 25, 2026，正文仍是向每份当前有效 Trump Account 出资一股新发行 A 类普通股，Musk 个人配捐同等数量。PDF **Last-Modified 仍为 Wed, 25 Nov 2026 19:15:25 GMT ≈ 14:15:25 ET**，与已报节点相同。IR 更新列表页 200，但是前端壳，未见新标题。本窗 The Times 约 **10:30 ET** 续写「每个美国孩子、约 180 亿美元」等，**以官网为准，不把媒体复述当成新的官方节点**。**标续、不重抬**。
- **续 · FCC 官方部分授权 SpaceX Orbital Data Center / Starmind（DA-26-1273）**：已在 **11/25 盘中第五档 SHORT**。FCC 标题页本档最新可见条目仍是 11/25 新闻稿「FCC Authorizes 1 Million Satellites for Data Centers in Space」，附件仍指向既有授权文件；DA-26-1273 PDF 再取 200。无新的命令编号或补充授权。本窗 247wallst 约 **10:08 ET**、CBC 约 **10:31 ET** 等「100 万颗卫星 / 太空数据中心获批」均为对同一节点的媒体跟进。**标续、不重抬**。
- **【只记，不抬】媒体称 Starlink 商务运营副总裁 Chad Gibbs 离职**。[Business Insider](https://www.businessinsider.com/spacex-exec-chad-gibbs-leaves-starlink-2026-11) 约 **10:27 ET** 报道，称其依据一份内部通知：Gibbs 在职十余年，分管 Starlink 供应链、销售、客户支持与 Mobile 业务增长；稿件写 Starlink 负责人 Michael Nicolls 在**上周五**发给员工的邮件中感谢其贡献。这是媒体对内部邮件的转述，**不是本窗发行人 8-K 或 SpaceX IR 官网新硬声明**（本窗持仓 EDGAR 0、IR 列表页无新标题、官方 Trump Account 稿 Last-Modified 未变）。按既有口径只记、不抬。不把尚未由官方确认的职级变动或去向写成事实。
- **【标续，不重抬】媒体续写 SpaceX 与 NTIA BEAD / 约 7.38 亿美元补助**：已在第一档只记。本窗未见新的 NTIA / 商务部官方稿（NTIA 新闻页仍 404）。**续、不重抬**。
- **续 · 媒体所传 Tesla / SpaceX 并购、俄勒冈与弗吉尼亚州检诉讼**：本窗未见新的发行人 8-K、官网硬声明或新的官方起诉节点。**续、不重抬，也不把媒体金额当成事实**。
- **【持仓】SPCX**：本窗 **无 8-K**，持仓 EDGAR 0。Finnhub 持仓窗内 **0**。Yahoo / Google News 窗内稿均为 FCC / Trump Account 的第三方复述，以及上述 BI 人事稿，genuine 0。价量仍是周三收 **127.44（+1.30%）**、盘后约 19:59 ET **128.96**，不够抬。
- **【持仓】INTC**：本窗 **无 8-K**，持仓 EDGAR 0。intel.com 新闻室首页 200，可见最新日期仍为 11/23，未见本窗新官方稿。Finnhub 窗内 0。周三收 **54.47（−0.60%）**；盘后约 19:59 ET **54.85**。价量不够抬。
- **【持仓】NOK**：本窗 **无 8-K**，持仓 EDGAR 0。新闻室页 200，未见可引用的本窗新官方稿。Finnhub 窗内 0。关注列表本档暂不可用。周三收 **7.30（−0.41%）**；盘后约 19:59 ET **7.36**。价量不够抬。
- **【持仓】IBKR**：本窗 **无 8-K**，持仓 EDGAR 0。Finnhub 窗内 0。IR 页 200，未见本窗新官方稿。周三收 **74.74（+0.04%）**；盘后约 19:50 ET **75.20**。价量不够抬。

---

## 3. 选股（摘记，不抬持仓）

- EDGAR 本窗 **0** 条，无选股侧新申报。
- Finnhub 窗内公司新闻 **0** 条。
- **NVDA（选股只记）**：黄仁勋职务相关官方 8-K 已 SHORT = **续**。英伟达新闻室本档可见 11/26 「Come for the Games, Stay for the Community With GeForce NOW」博客，属消费/云游戏稿，不是新的发行人 8-K 或职务节点。**不抬**（NVDA 不在持仓）。
- **LLY（选股只记）**：Yahoo 约 10:10 ET 稿写 Eli Lilly 在 GLP-1 标签中加入视力相关警示。FDA 官方 Drug Safety Communication 日期为 **2026-11-09**，不是本窗新的官方打印。只记，不抬持仓。
- 其他媒体（CRWV 信贷压力评论、假期「市场关闭、期货上涨」等）选股侧只记，不抬持仓。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 0；SpaceX IR Trump Account 与 FCC DA-26-1273 已 SHORT，本档再核官方稿与 PDF 无新节点，Last-Modified 未变；BI 所传 Starlink 副总裁离职是对内部邮件的媒体转述，无官网/8-K，只记不抬；BEAD / 并购传闻与州检诉讼无新官方节点；INTC/NOK/IBKR 无新官方稿；假期价量不够抬。）
- `major_macro` = **false**（十月 PCE 与第三季度 GDP 二次估值 4.3% 已在 11/25 盘前 SHORT 并标续，本窗 247wallst 复述不构成新打印；GDPNow 2.9% / Updated Nov 25 / Next Dec 01 已在第四档 SHORT，本档无新打印点；11/26 理事会讲稿与货币政策新闻稿探测为 404，Fed RSS 0 条；USTR 301 两份 11/25 官网稿无第三份新稿；联邦公报 11/26 与当日 Public Inspection 均为 count=0；ECB 人事为第一档已记条目的更新，只记不抬；感恩节休市与周五提前收盘为已公布日历；期货、VIX 与外围新闻不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）

---

### 数据源与方法备注

- 触发 2026-11-26T15:39:58.043Z ≈ 10:39:58 ET / 23:39:58 HKT，较 :34 约晚 5 分 58 秒，**OBS-036 勿改 cron**。
- Finnhub：已跑，company-news **67/67**（calls=97，初拉 5 只 429 已补，CVX SSL 失败后已补，无失败）；窗 09:42–10:50 ET 11/26 命中 0、持仓窗内 0（genuine 0）；general 1（源站 general 索引最新约 09:50 ET，公司索引本窗无窗内时间戳）。密钥未写入工作目录或仓库。Finnhub quote 覆盖持仓与主要对照票，报价时点为周三 16:00 ET 收盘。
- EDGAR 抽查（data.sec.gov，09:42–10:50 ET 11/26）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 0 条，读取 67/67。
- 官方抓取主清单因中段 `exit 0` 提前结束，本档补抓假期表、SpaceX IR、FCC、GDPNow、联邦公报 11/26、联储 11/26 探测、CNBC ECB 等；合计约 200×115、404×252、403×6、500×3。Exa 未用。
- 个股 1 分钟最后成交为周三盘后，不是周四盘中，也不是 IB Gateway 估值；持仓股数为 10/10 快照。BRK.B 日线图 404，已用 BRK-B 补到；CEG 初拉超时后已补。
- PCE/GDP 4.3%、GDPNow 2.9%、FCC DA-26-1273、SpaceX IR Trump Account、贴现纪要、Williams 讲稿、英伟达官方 8-K、州检诉讼、Tesla–SpaceX 无 8-K 的媒体合并稿、USTR 301、NTIA 11/23 BEAD、Bowman 讲稿、bcreg 门槛调整 → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-11-26 约 23:47 HKT · #134 盘中新闻第二档（定时·部分降级·双机离线·持仓快照·关注暂不可用·选股本地副本未现场复核·Finnhub 67/67·EDGAR 67/67·11/26 感恩节休市·SILENT） · 只读

---

# 盘中新闻（持仓+选股+关注）· 2026-11-26 周四第一档（感恩节休市）

> 降级说明：ListMachines 约 22:42 HKT 显示 Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连** MacBook。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`），**本档未现场复核**。关注列表 **暂不可用**。股票池去重 **67**。Finnhub：**已跑**（盒子已有密钥文件，密钥未写入工作目录/仓库；company-news **67/67**，calls=102，初拉 7 只 429 已补成功：VST/WAL/WMT/WPM/XEL/XOM/ZION，无失败；窗 **08:37–09:50 ET 11/26** 命中 17、持仓窗内 **0**、genuine 0；general 1，源站 company 索引最新约 08:56 ET、general 约 08:58 ET）。Yahoo 1 分钟 includePrePost **77/78**（BRK.B 404，本档未再补 BRK-B）。Finnhub quote **67/67**（初拉 4 只失败后已补：PCG/RGLD/SIG/SII）。EDGAR **67/67**，命中 **0**。官方页主抓取约 **200×80、404×243、403×6、500×2**；随后补抓 NYSE / Nasdaq 假期表、SpaceX IR 已报稿与 PDF、FCC 标题页与 DA-26-1273、联邦公报 11/26 与 Public Inspection、CNBC ECB 稿等多为 200（CNBC 11/26 live / 日页 404，NTIA 新闻页 404，`ir.spacex.com/news-events/press-releases` 404；联邦公报按日 Public Inspection 主抓取曾 500，补抓 `available_on=2026-11-26` 为 200 且 count=0）。`spacex.com/updates` 与 IR 列表页本档仍是几乎无正文的前端壳页。Tesla IR 403；newsroom.intel.com 与 intel releases 403；intel.com 新闻室首页 200，最新可见日期仍为 11/23，未见本窗新官方稿。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT；本档为 11/26 第一档）· 运行时刻 2026-11-26 22:41 HKT / 09:41 ET
触发：2026-11-26T14:41:49.343Z ≈ 09:41:49 ET / 22:41:49 HKT，较 :34 约晚 **7 分 49 秒**，仍属第一档窗口，**OBS-036 勿改 cron**。
窗口：11/26 约 **08:37–09:42 ET**（接收盘前 08:37 收口；抓取至 09:50 ET；已报事项标续，不重抬）。
行情口径：**2026-11-26 感恩节，NYSE / Nasdaq 官方确认全日休市**；11/27 周五提前于 **13:00 ET** 收盘（合资格期权 13:15 ET）。不要把本档价位写成周四日 K 或已开盘的美股成交。对照仍为周三 2026-11-25 RTH 收盘（IBKR 74.74、INTC 54.47、NOK Yahoo 7.30、SPCX 127.44）。个股 1 分钟最后成交仍停在周三盘后约 **19:50–19:59 ET**（IBKR 75.20、INTC 54.85、NOK 7.36、SPCX 128.96），**不是周四盘中或盘前成交**。指数现价仍停在周三官方收：道指 **50182.95（+0.33%）**，标普 500 **7182.78（−0.25%）**，纳斯达克综指 **23585.80（−0.62%）**。Yahoo 股指期货 regularMarketTime 约 09:34 ET 11/26：YM=F **50465（+0.47%）**，ES=F **7246.25（+0.70%）**，NQ=F **26292（+0.73%）**；1 分钟最后成交仍约 **11/25 23:58 ET**（NQ 最后 26389.75，相对 prev 约 +1.11%）。十年期美债收益率仍停在周三 14:59 ET 收盘 **4.848%（−1.14%）**。WTI Yahoo 现价约 **84.74**（1 分钟最后约 84.42，11/25 23:58 ET）；布伦特现价约 **91.51**（最后约 91.17，23:56 ET）；黄金现价约 **3609.7**（最后约 3620.4，23:58 ET）。VIX Yahoo 给出 11/26 09:29 ET **27.04**，previousClose **28.29**（约 −4.42%）。假期打印与分母或有修正，**不以期货或 VIX 单独抬升**。

上一档：`reports/2026-11-26/premarket-news.md` 盘前新闻（感恩节休市，**SILENT**；commit a1af96b / state body 6e104ce / tip body dc9fe65 / tip f1d539e / tip record 0e3e41c）。11/25 盘中第六档 SHORT（SpaceX IR Trump Account 出资承诺）；第五档 SHORT（FCC DA-26-1273）；第四档 SHORT（GDPNow 2.9%）；盘前 SHORT（BEA 10 月 PCE 与三季度 GDP 二次估值）。本窗已报事项标续，无新的抬升节点。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---|---:|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 64 只副本（sha256 `dad4b148…`，generated_at 2026-10-04），本档未现场复核 | 本地副本 | 64 | 见既有名单 |
| 关注 | 双机离线，HMAC 关注列表本档不可读 | **暂不可用** | — | — |
| **去重合计** | — | — | **67** | 重叠：持仓∩选股 SPCX；关注不可用，不计入新票 |

---

## 1. 宏观（本窗；官方节点优先）

- **交易日历（官方，写入口径而非短推）**：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 再确认 **Thursday, November 26, 2026** 感恩节休市（表内 `***`）；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘（合资格期权 1:15 p.m.）。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同日 Closed，11/27 Early Close 1:00 p.m.。这是已知日历，**不够抬**。
- **【标续，不重抬】美国经济分析局：10 月 PCE 与 2026 年三季度 GDP 第二次估值**。已在 11/25 盘前 SHORT。BEA 首页与两份解禁稿本档再取仍为 200，内容与已报节点相同。本窗未见新的解禁。**续、不重抬**。不把媒体对加息路径的评论写成官方表述，也不写政策预测。个别日历类媒体稿仍写「PCE 待公布」，与已发布的官方打印不符，只记。
- **【标续，不重抬】亚特兰大联储 GDPNow**：官网专页仍给出 **2026:Q4 现估值 2.9%**，**Updated: November 25, 2026**，下次 **December 01, 2026**，与第四档已 SHORT 的打印点一致。这是模型现估值，不是联储或 FOMC 的官方预测。**标续、不重抬**。
- **联储官网**：本窗 Fed press_all / monetary / speeches RSS **0** 条。11/26 理事会讲稿与货币政策/其他/执法新闻稿探测均为 **404**。最新新闻稿仍是已补记的 11/25 15:00 ET 两份 bcreg 门槛调整；最新讲稿仍是 Bowman 11/25 07:25 ET 监管稿，已只记不抬。纽联储 `wil261126` 路径 200，但正文为站点壳页，**不是新的官方讲稿**。无新的重大官方宏观打印。
- **联邦公报**：11/26 感恩节当日公示 API **count=0**；Public Inspection 按 11/26 补抓为 200 且 **count=0**。无本窗新的宏观打印。
- **白宫简报厅**：未见标注 November 26, 2026 的新条目。11/25「Thanksgiving Day, 2026」公告等已在前档只记，本档不重抬。
- **【标续，不重抬】USTR 11/25 两份官网稿**（对 14 个经济体的 301 调查认定与拟议应对；就巴西既有 301 行动提出修改并征求意见）。新闻列表本档再取仍是这两份 11/25 节点，**未见第三份新稿**。**续、不重抬**。不把尚未生效的拟议税率写成已落地事实。
- **【只记，不抬】欧元区人事：西班牙前央行行长 Pablo Hernández de Cos 获支持出任欧洲央行下任行长**。[CNBC](https://www.cnbc.com/2026/11/26/pablo-hernandez-de-cos-ecb-president.html) 约 **09:20 ET** 报道，称欧元区领导人已支持其接替 Lagarde（稿件同时引述路透外交消息）。这是欧洲央行人事进展，**不是美国官方宏观数据打印，也不是联储或 FOMC 文本**，按既有口径只记、不作为本窗抬升理由。不把尚未完成的任命写成已生效事实。
- **外围与价量（不够抬）**：Google News 见 Ibiza 附近柴油船沉没、个别「PCE 待公布 / 美元」评论，以及假期外围股市稿。Finnhub general 仅 1 条：路透约 08:58 ET「Airline Norse Atlantic flags bankruptcy risk as flights suspended」。均不是美国官方宏观打印。假期期货与 VIX 不够抬。

---

## 2. 持仓（本窗）

- **续 · SpaceX IR「向每份有效 Trump Account 出资一股新发行 A 类普通股」**：已在 **11/25 盘中第六档 SHORT**。本档再核官方稿 [IR 发布页](https://ir.spacex.com/updates/releases-details/2026/SpaceX-to-Invest-in-the-Next-Generation-of-Americans-2026-r_LYQ5cH94/default.aspx) 与 [官方 PDF](https://s21.q4cdn.com/184289198/files/doc_news/2026/Nov/25/SpaceX-to-Invest-in-the-Next-Generation-of-Americans.pdf) 均为 **200**；日期仍为 November 25, 2026，正文仍是向每份当前有效 Trump Account 出资一股新发行 A 类普通股，Musk 个人配捐同等数量。PDF **Last-Modified 仍为 Wed, 25 Nov 2026 19:15:25 GMT ≈ 14:15:25 ET**，与已报节点相同。IR 更新列表页 200，但是前端壳，未见新标题。本窗媒体续写「每个孩子两股」或「184 亿美元」等，**以官网为准，不把媒体复述当成新的官方节点**。**标续、不重抬**。
- **续 · FCC 官方部分授权 SpaceX Orbital Data Center / Starmind（DA-26-1273）**：已在 **11/25 盘中第五档 SHORT**。FCC 标题页本档可见 11/25 新闻稿「FCC Authorizes 1 Million Satellites for Data Centers in Space」，附件仍指向既有授权文件；DA-26-1273 PDF 再取 200。无新的命令编号或补充授权。本窗 Yahoo / Newsweek 等「太空数据中心获批 / 100 万颗卫星」均为对同一节点的媒体跟进。**标续、不重抬**。
- **【只记，不抬】媒体续写 SpaceX 放弃约 7.38 亿美元联邦补助、向农村用户提供免费 Starlink 设备**。Yahoo / Moneywise 约 **09:00 ET** 稿把来源指向 **周一** NTIA 就 BEAD 发布的示范协议（稿件写 NTIA 未点名 SpaceX，而用 LEO provider 表述），并写商务部发言人让记者去看 **原来的 NTIA 声明**；SpaceX 未对 Moneywise 置评。这是对已在前档标续的 **NTIA 11/23 BEAD** 节点的媒体复述与评论，**不是本窗新的发行人 8-K 或 NTIA / 商务部新官方稿**（本档 NTIA 新闻页 404）。只记不抬。
- **续 · 媒体所传 Tesla / SpaceX 并购、俄勒冈与弗吉尼亚州检诉讼**：本窗未见新的发行人 8-K、官网硬声明或新的官方起诉节点。**续、不重抬，也不把媒体金额当成事实**。
- **【持仓】SPCX**：本窗 **无 8-K**，持仓 EDGAR 0。Finnhub 持仓窗内 **0**。Yahoo / Google News 窗内稿均为 FCC / Trump Account / BEAD 的第三方复述，genuine 0。价量仍是周三收 **127.44（+1.30%）**、盘后约 19:59 ET **128.96**，不够抬。
- **【持仓】INTC**：本窗 **无 8-K**，持仓 EDGAR 0。intel.com 新闻室首页 200，可见最新日期仍为 11/23，未见本窗新官方稿；newsroom.intel.com / releases 403。Finnhub 窗内 0。周三收 **54.47（−0.60%）**；盘后约 19:59 ET **54.85**。价量不够抬。
- **【持仓】NOK**：本窗 **无 8-K**，持仓 EDGAR 0。新闻室页未能取得可引用正文（403 / 短壳页）。Finnhub 窗内 0。关注列表本档暂不可用。周三收 **7.30（−0.41%）**；盘后约 19:59 ET **7.36**。价量不够抬。
- **【持仓】IBKR**：本窗 **无 8-K**，持仓 EDGAR 0。Finnhub 窗内 0。周三收 **74.74（+0.04%）**；盘后约 19:50 ET **75.20**。价量不够抬。

---

## 3. 选股（摘记，不抬持仓）

- EDGAR 本窗 **0** 条，无选股侧新申报。
- Finnhub 窗内 17 条均为 Yahoo 第三方，分布在 MU / NVDA / AMZN / GOOGL / MSFT / AAPL / DELL / META / LLY / CRWV / DUK 等选股标的，不是持仓硬事件。主题多为假期「市场关闭、期货上涨」、内存与 AI 基础设施评论、英伟达估值/黄仁勋职务的媒体复述。
- **NVDA / 芯片（选股只记）**：黄仁勋职务相关官方 8-K 已 SHORT = **续**。本窗 Yahoo 续写「特朗普认为黄仁勋回归是好决定」、信用评级与倍数重置等，未见新的发行人 8-K 或评级机构官方行动页。**不把媒体标题写成已确认的评级行动**，亦不抬（NVDA 不在持仓）。
- 其他媒体（Cramer 评美光、戴尔积压、Broadcom 目标等）选股侧只记，不抬持仓。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 0；SpaceX IR Trump Account 与 FCC DA-26-1273 已 SHORT，本档再核官方稿与 PDF 无新节点，Last-Modified 未变；BEAD / 7.38 亿美元稿是对已报 NTIA 节点的媒体复述，商务部指向原声明，不抬；INTC/NOK/IBKR 无新官方稿；合并传闻与州检诉讼无新官方节点；假期价量不够抬。）
- `major_macro` = **false**（十月 PCE 与第三季度 GDP 二次估值已在 11/25 盘前 SHORT 并标续；GDPNow 2.9% / Updated Nov 25 / Next Dec 01 已在第四档 SHORT，本档无新打印点；11/26 理事会讲稿与货币政策新闻稿探测为 404，Fed RSS 0 条；USTR 301 两份 11/25 官网稿无第三份新稿；联邦公报 11/26 与当日 Public Inspection 均为 count=0；ECB 人事只记不抬；感恩节休市与周五提前收盘为已公布日历；期货、VIX 与外围新闻不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）

---

### 数据源与方法备注

- 触发 2026-11-26T14:41:49.343Z ≈ 09:41:49 ET / 22:41:49 HKT，较 :34 约晚 7 分 49 秒，**OBS-036 勿改 cron**。
- Finnhub：已跑，company-news **67/67**（calls=102，初拉 7 只 429 已补，无失败）；窗 08:37–09:50 ET 11/26 命中 17、持仓窗内 0（genuine 0）；general 1（源站 general 索引最新约 08:58 ET，company 约 08:56 ET）。密钥未写入工作目录或仓库。Finnhub quote **67/67**（初拉 4 只失败后已补），报价时点为周三 16:00 ET 收盘。
- EDGAR 抽查（data.sec.gov，08:37–09:50 ET 11/26）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 0 条，读取 67/67。
- 官方抓取主清单约 200×80、404×243、403×6、500×2；假期表、SpaceX IR、FCC、联邦公报 11/26、CNBC ECB 等为补抓。Exa 未用。
- 个股 1 分钟最后成交为周三盘后，不是周四盘中，也不是 IB Gateway 估值；持仓股数为 10/10 快照。BRK.B 日线图 404，本档未再补 BRK-B。
- PCE/GDP、GDPNow 2.9%、FCC DA-26-1273、SpaceX IR Trump Account、贴现纪要、Williams 讲稿、英伟达官方 8-K、州检诉讼、Tesla–SpaceX 无 8-K 的媒体合并稿、USTR 301、NTIA 11/23 BEAD、Bowman 讲稿、bcreg 门槛调整 → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-11-26 约 22:50 HKT · #134 盘中新闻第一档（定时·部分降级·双机离线·持仓快照·关注暂不可用·选股本地副本未现场复核·Finnhub 67/67·EDGAR 67/67·11/26 感恩节休市·SILENT） · 只读
