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
