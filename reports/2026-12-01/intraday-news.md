# 盘中新闻（持仓+选股+关注）· 2026-12-01 周二第一档（常规完整交易日）

> 降级说明：ListMachines 约 22:37 HKT 再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连**。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（`/tmp/finnhub_key.txt` 不存在；三台离线，未从钥匙串恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）符号 **78/78**。本档已开盘，持仓与主要指数均有 **周二 RTH 1 分钟成交**（最后棒约 **09:38/09:39 ET**），**不能把周一收盘、周一盘后 last 或盘前 1 分钟价写成现价**。EDGAR **67/67**，命中 5（均为 JPM 424B2），持仓 0。官方页主脚本加 12/01 讲稿/证词探测合计 **200×46、403×17、404×90、500×2**。`spacex.com` / `updates` 本档 **403**；IR 首页 200，已报 Trump Account 详情页 / press 列表为软 404，官方 PDF 为 200 且 Last-Modified 未变。FCC 头条、DA-26-1273 PDF 与授权页本档均 **403**，不把 403 当成新节点。newsroom.intel.com 403；intel.com 新闻稿列表 200，正文与盘前档相同。Nokia 新闻室/列表页本档为脚本壳（可见文本不足），Utility Connect 官网稿 200、正文与盘前相同。IBKR IR 主页本档为 Access Denied，press-releases.php 为软 404，未能现场再核列表。BLS 假期表、商务部新闻、普查经济指标 / C30 页 403。联邦公报 Public Inspection 带 `[is]` 的 12/01 路径仍为 500。S&P Global PMI 日历页 200。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 第一档；timing exact / lateMinutes 0）· 运行时刻 2026-12-01 22:35 HKT / 09:35 ET
触发：2026-12-01T14:35:18.318Z ≈ 09:35:18 ET / 22:35:18 HKT，较 :34 约晚 **1 分 18 秒**，仍属盘中第一档（约 22–23 点 :34 HKT），**OBS-036 勿改 cron**。
窗口：12/01 约 **08:38/08:50 ET → 约 09:35/09:39 ET**（盘前档窗口止于约 08:38/脚本截止 08:50 ET；本档触发 09:35:18 ET，行情抓取约 09:38/09:39 ET，脚本截止 09:50 ET；已报事项标续，不重抬）。12/01 为**完整常规交易日**，09:30 ET 已开市。

行情口径：**2026-12-01 周二为完整常规交易日，不是休市，也不是提前收盘日**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 确认 **Thursday, November 26, 2026** 感恩节休市；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘。表中圣诞节为 **Friday, December 25**，另有 **December 24, 2026** 提前收盘；**未见 12/01 假期或提前收盘**。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同列 Thanksgiving Day November 26, 2026 Closed，Early Close November 27, 2026 **1:00 p.m.**，下一档 Early Close 为 December 24、Christmas Day December 25 Closed。盘前档已报周一收：IBKR **79.05**、INTC **59.20**、NOK **7.91**、SPCX **137.92**；以及周二盘前 1 分钟：IBKR **80.7669**（08:40 ET，相对周一收约 +2.17%）、INTC **60.22**（08:42 ET，约 +1.72%）、NOK **8.0493**（08:42 ET，约 +1.76%）、SPCX **138.8423**（08:42 ET，约 +0.67%）。本档另见开盘前最后 1 分钟棒约 **09:29 ET**：IBKR **81.19**、INTC **59.98**、NOK **7.96**、SPCX **139.17**。**本档现价用周二 RTH 成交**（Yahoo 1 分钟 includePrePost / regularMarket，约 **09:38/09:39 ET**），不是周一收盘、不是周一盘后 last，也不是盘前价：IBKR **80.08（Yahoo chg +1.50%，prev 78.90）**，相对盘前档所报周一收 79.05 约 **+1.30%**，相对 08:40 ET 盘前约 **−0.85%**，区间 80.03–81.39，成交量 225,328；INTC **59.95（+1.27%）**，相对 08:42 ET 盘前约 **−0.45%**，区间 59.64–60.515，成交量 8,515,705；NOK **7.945（+0.51%，Yahoo prev 7.905）**，相对 08:42 ET 盘前约 **−1.30%**，区间 7.93–8.009，成交量 6,188,846；SPCX **139.35（+1.04%）**，相对 08:42 ET 盘前约 **+0.37%**，区间 138.26–140.41，成交量 9,002,122。指数现价约 09:39 ET：道指 **50798.60（−0.05%）**，标普 500 **7364.79（+0.27%）**，纳斯达克综指 **24519.75（+0.17%）**，均为本档 RTH 棒，不是周一收盘。股指期货最后 1 分钟棒约 **09:29 ET**：YM=F **50900（+0.10%）**，ES=F **7379.00（+0.38%）**，NQ=F **27220.75（+0.44%）**。十年期美债收益率约 **09:24 ET** 报 **4.994%**（相对 prev 4.923 约 +1.44%），本档未见 09:30 后的 1 分钟棒，不以更晚时刻编造。WTI **85.49（+3.75%）**、布伦特 **91.20（+3.68%）**，约 09:28/09:29 ET。VIX 约 **09:24 ET** 报 **21.01**（相对 prev 21.96 约 **−4.33%**），同样未见开盘后 1 分钟棒。黄金期货约 09:29 ET **3662.7（−0.08%）**。开盘价量、期货、VIX、油价与金价为普通波动，**不够抬**。区间分析可按既有口径手动重跑，本档只做盘中新闻。

上一档：`reports/2026-12-01/premarket-news.md` 盘前新闻 **SILENT**（报告 commit 5407919；state body 94e6569；tip body 5b152d9；tip 9361055；tip record 8c299f9；窗 11/30 约 17:00–12/01 约 08:38/08:50 ET）。同日 `reports/2026-12-01/intraday-range.md` 收盘后区间（基于 11/30 周一常规收盘·供 12/01 周二，**SILENT**；报告 commit 928cf5e）。上一档盘中新闻为 11/30 第六档（**SILENT**，报告 commit 157dfc4）。已 SHORT 且本窗无新节点的事项：11/25 盘中第六档 SpaceX IR Trump Account；第五档 FCC DA-26-1273；第四档 GDPNow 2.9%；11/25 盘前 BEA 10 月 PCE 与三季度 GDP 二次估值。本窗已报事项标续，无新的抬升节点。
## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---|---:|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 64 只副本（sha256 `dad4b148…`，generated_at 2026-10-04），本档未现场复核 | 本地副本 | 64 | 见既有名单 |
| 关注 | 三台离线，HMAC 关注列表本档不可读；不以 11/25 05:20 HKT 缓存当作本档已读 | **暂不可用** | — | — |
| **去重合计** | — | — | **67** | 重叠：持仓∩选股 SPCX；关注不可用，不计入新票 |

---

## 1. 宏观（本窗；官方节点优先）

- **交易日历（官方再核，写入口径而非短推）**：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 再确认 11/26 感恩节休市、11/27 提前于 1:00 p.m. ET 收盘；下一档注明的提前收盘为 **December 24, 2026**，圣诞节 **December 25**。表中无 12/01 假期。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 口径相同。今日为完整常规交易日、09:30 ET 已开市，是已知日历，**不够抬**。
- **【标续，不重抬】美国经济分析局：10 月 PCE 与 2026 年三季度 GDP 第二次估值**。已在 11/25 盘前 SHORT。本档再取 PCE 解禁稿与 GDP 二次估值页均为 200，**正文哈希与盘前档相同**，仍为解禁 11/25 节点。未见本窗新印发。**续、不重抬**。
- **【标续，不重抬】亚特兰大联储 GDPNow**：官网专页仍给出 **2026:Q4 现估值 2.9%**，**Updated: November 25, 2026**，下次 **December 01, 2026**。可见正文与盘前档、11/30 第六档、12/01 区间档相同（整页文件哈希有差，去掉校验/令牌后文本一致），**本档约 09:39 ET 仍无新的打印点**。这是模型现估值，不是联储或 FOMC 的官方预测。若今日稍后更新，后续盘中档再核。**标续、不重抬**。
- **【标续，不重抬】联储 Bowman 监督证词预备稿**。盘前档已记、不抬：[Testimony by Vice Chair for Supervision Bowman on supervision and regulation](https://www.federalreserve.gov/newsevents/testimony/bowman20261201a.htm)（RSS 时点 11/30 17:00 ET；听证会 12/01 **10:00 ET** 众院金融服务委员会「Oversight of Prudential Regulators」，落在本窗之后）。本档再取该页 200，可见正文与盘前档相同；`bowman20261201b/c` 与其他 12/01 理事会讲稿/证词探测均为 **404**。这是监督证词预备稿，**不是利率决议或数据印发**。听证会若有新的可引用节点，下一档再核。**续、只记不抬**。
- **联储官网本窗**：press_all / press_monetary / speeches_and_testimony 在 08:38–09:50 ET **0 条新项**。12/01 货币政策 / 其他 / 执法 / bcreg 新闻稿探测与 Powell、Williams、Warsh、Jefferson、Kashkari、Waller、Cook、Barr、Musalem 等讲稿探测均为 **404**。未见本窗新的理事会印发。
- **【只记不抬】联邦公报 Public Inspection `available_on=2026-12-01`**：盘前档 count=**0**；本档 count=**65**（`regular_filings_updated_at=2026-12-01T08:45:00-05:00`，落在本窗）。类型为 Notice×50、Rule×9、Proposed Rule×6，主要为渔业配额、FDA 器械分类、交通项目、信息征集等例行稿。与宏观关键词相交的两条为：FDA 心血管器械分类规则；以及联储例行 Notice「Formations of, Acquisitions by, and Mergers of Bank Holding Companies」（[2026-24417](https://www.federalregister.gov/public-inspection/2026-24417/formations-of-acquisitions-by-and-mergers-of-bank-holding-companies)）。**都不是利率决议、FOMC 声明或新的宏观数据印发，只记不抬**。已刊登的 12/01 documents 仍为 count=**45**，与盘前档相同；11/30 documents count=143、PI 11/30 count=50，亦与盘前相同。带 `[is]` 的 12/01 PI 路径仍为 500。
- **【标续，不重抬】联储 / CFPB / OCC：2027 年消费信贷与租赁门槛例行调整**（bcreg 11/25 新闻稿，11/30 联邦公报刊登）。已报。**续、不重抬**。
- **【标续，不重抬】USTR 11/25 官网稿**。本档再取新闻列表，正文与盘前档相同，**未见本窗新稿**。
- **ISM / 普查建筑开支 / S&P Global PMI**：媒体日历写今日稍后有 ISM 制造业与 JOLTS 等（常见时点 10:00 ET，落在本窗之后）。ISM 官网 Report on Business 页 200；December PMI 路径本档 HTTP 200 但可见正文为空，**不能当成已印发的 12 月 ISM 数据**。普查经济指标与 C30 页本档 **403**，未能用官网再核建筑开支是否已印发。S&P Global PMI 日历可见 12/01 已列加拿大（14:30 UTC ≈ 09:30 ET）、巴西、英国、欧元区等制造业 PMI；首页可见的美国制造业 PMI 仍标注为 **Nov: 54.5**，**本档未见可引用的美国官方新印发**。若 10:00 ET 前后有官方印发或 GDPNow 随后更新，后续盘中档再核。
- **纽约联储 Nowcast / H.15 等**：Nowcast 页可见正文与盘前档相同。未见本窗新的官方宏观数据印发。
- 油价约 +3.7% 为期货波动，媒体有中东供应风险等第三方标题；本档未见可引用的 EIA / 官方新印发，**价量与媒体不够抬**。

---

## 2. 持仓（本窗；硬事件优先）

- **续 · SpaceX IR Trump Account**：已 SHORT。本档 IR 详情页仍为软 404；官方 PDF Last-Modified 仍为 **2026-11-25 19:15:25 GMT**。IR 首页 200，可见正文与盘前档相同。**续、不重抬**。
- **续 · FCC DA-26-1273 / Gomez 声明**：已 SHORT / 只记不抬。本档头条、PDF 与授权页均 **403**，不把 403 当成新节点。**续、不重抬**。
- **续 · 媒体所传 Tesla / SpaceX 并购**：本窗仍有第三方稿（股东会 / 合并传闻等）。未见发行人 8-K 或官网硬声明。**续、不重抬，也不把媒体金额当成事实**。
- **续 · 媒体：SpaceX 否认华盛顿邮报有关伊朗使用 Starlink 的报道**：已在 11/30 盘前只记不抬。本窗仍有转述。未见 8-K 或可引用的 SpaceX IR / 官网正文。**续、不重抬**。
- **【持仓·只记不抬】媒体续写 SpaceX 与 Bloom Energy / 轨道算力 / Nvidia Kyber Galaxy**：Yahoo / 其他第三方写 SpaceX 为得州 AI 园区选用 Bloom Energy（有稿称 4.3 GW）、以及「Nvidia 与 SpaceX 合作轨道数据中心」等。本档未见 SpaceX IR / 8-K。Bloom Energy（BE）在选股名单，约 09:38 ET Yahoo RTH **218.485（+12.95%）**。另有墨西哥寻求就 SpaceX 空域使用与美方会谈、以及 SpaceX 发射日程等媒体标题。**只记媒体标题，不把转述写成已核官方节点，不抬持仓硬事件**。
- **【持仓】SPCX**：本窗 **无 8-K**。官方已报稿与 PDF Last-Modified 未变。约 09:39 ET Yahoo RTH **139.35（+1.04%）**，相对盘前档 08:42 ET 约 **+0.37%**。价量与媒体并购/否认/Bloom/轨道算力稿不够抬。
- **【持仓】INTC**：本窗 **无 8-K**，持仓 EDGAR 0。新闻稿列表 200，正文与盘前档相同，未见本窗新官方稿；newsroom.intel.com 403。约 09:38 ET Yahoo RTH **59.95（+1.27%）**，相对 08:42 ET 盘前约 **−0.45%**。价量不够抬。
- **续 · NOK 6-K / 官网 2027 年财务日历，以及 Neysa、AI-RAN 商业官网稿**：已在盘前档只记不抬。本档持仓 EDGAR 0，无新的 6-K/8-K。Utility Connect 多年期合同官网稿本档 200，可见正文与盘前相同，**标续**。新闻室列表页本档为脚本壳，未能再抓可见目录，不把抓取失败当成新稿或撤稿。**续、不重抬**。
- **【持仓】NOK**：除已报日历 6-K 与商业官网稿外，本窗无其他 8-K。关注列表本档暂不可用。约 09:39 ET Yahoo RTH **7.945（+0.51%）**，相对 08:42 ET 盘前约 **−1.30%**。价量与例行日历/商业稿不够抬。
- **续 · IBKR 12/8 高盛会议预告**：已在 11/30 各档只记。本档 IR 主页 Access Denied，press-releases.php 软 404，**未能现场再核列表**，不把访问失败当成新稿或撤稿。持仓 EDGAR 0。**标续、不重抬**。
- **【持仓】IBKR**：本窗 **无 8-K**。约 09:38 ET Yahoo RTH **80.08（Yahoo chg +1.50%）**，相对盘前档所报周一收 79.05 约 **+1.30%**，相对 08:40 ET 盘前约 **−0.85%**。价量不够抬。
---

## 3. 选股（摘记，不抬持仓）

- EDGAR 本窗 **5** 条，全部为 **JPM 424B2** 定价/初步定价补充（约 08:59–09:35 ET），属例行证券发行文件，不是持仓硬事件，亦不抬选股。
- **NVDA / 芯片（选股只记）**：约 09:39 ET Yahoo RTH **156.80（+2.79%）**。本窗媒体写黄仁勋国会听证、以及「特朗普考虑美国政府入股 Nvidia」等转述，均无本窗可引用的官方印发，不抬（NVDA 不在持仓）。AMD 约 **438.35（+2.47%）**，MU 约 **696.45（+0.87%）**，SNDK 约 **86.27（−3.96%）**。
- **BE / Bloom Energy（选股只记）**：约 09:38 ET **218.485（+12.95%）**。媒体将涨幅与「SpaceX 数据中心订单」挂钩。无 SpaceX IR/8-K 可核，选股侧只记，不抬持仓。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明：EDGAR 持仓新申报 0；SpaceX IR Trump Account 与 PDF Last-Modified 未变，已 SHORT，标续；FCC DA-26-1273 本档 403、无新可引用官方节点，标续；Tesla/SpaceX 并购、Starlink/伊朗与 Bloom/轨道算力媒体续闻无新官方节点，只记不抬；NOK 6-K 日历与商业官网稿已在盘前只记，本档无新 6-K，Utility Connect 正文未变，标续；IBKR 12/8 会议预告本档未能再核列表，标续不抬；INTC 新闻稿列表与盘前相同，无新官方稿；开盘价量不够抬。）
- `major_macro` = **false**（十月 PCE 与第三季度 GDP 二次估值已在 11/25 盘前 SHORT，本档官网正文未变，标续；GDPNow 2.9% / Updated Nov 25 / Next Dec 01 已 SHORT，本档约 09:39 ET 仍无新打印点；12/01 理事会讲稿与货币政策新闻稿探测为 404，Fed RSS 本窗 0 条；Bowman 监督证词预备稿已在盘前只记，听证会 10:00 ET 尚未开始，正文未变，不抬；bcreg 门槛调整与 USTR 301 标续；联邦公报 12/01 PI 从 0 增至 65 为 08:45 ET 挂出的例行 Notice/Rule/Proposed Rule，不是利率决议或新的宏观数据印发，只记不抬；ISM / 建筑开支 / 美国 PMI 本档未见可引用官方新印发；周二常规开市为已公布日历；开盘价量、期货、VIX、油价与外围媒体不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）
- `wake_parent` = **false**
- 盘中突发若需区间价量分析，可按既有口径手动重跑区间档；本档只做盘中新闻。10:00 ET 前后的 ISM / JOLTS / 建筑开支或 GDPNow 若出现官方新印发，由后续盘中档再核。

---

### 数据源与方法备注

- 触发 2026-12-01T14:35:18.318Z ≈ 09:35:18 ET / 22:35:18 HKT，较 :34 约晚 1 分 18 秒，**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，08:38–09:50 ET 12/01，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 5 条（均为 JPM 424B2），读取 67/67。
- 官方抓取主脚本加 12/01 讲稿探测合计 200×46、403×17、404×90、500×2。SpaceX IR 已报 PDF Last-Modified 未变；GDPNow、NYSE、Nasdaq 假期页、Bowman 证词页 200。Exa 未用。
- 个股与指数 1 分钟已见 12/01 开盘后成交（约 09:38/09:39 ET），不是 IB Gateway 估值；持仓股数为 10/10 快照。周一收盘与盘前 1 分钟仅作对照。Yahoo 78/78。期货/VIX/国债最后棒时点已在正文标明。
- PCE/GDP、GDPNow 2.9%、FCC DA-26-1273、SpaceX IR Trump Account、USTR 301、bcreg 门槛调整、NOK 6-K 日历与商业官网稿、IBKR 12/8 会议预告、Bowman 预备稿 → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-01 约 22:45 HKT · #134 盘中新闻第一档（定时·部分降级·三台离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·12/01 周二常规完整交易日·SILENT） · 只读
