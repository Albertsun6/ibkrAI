# 盘中新闻（持仓+选股+关注）· 2026-11-30 周一第六档（常规完整交易日）

> 降级说明：ListMachines 约 03:40 HKT / 14:40 ET（2026-12-01）再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连**。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（盒子已刷新，`/tmp/finnhub_key.txt` 不存在；双机离线，未从钥匙串恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）符号 **78/78**。本档已开盘，持仓与主要指数均有 **周一 RTH 1 分钟成交**（最后棒约 **14:38/14:39 ET**），**不能把周五收盘、周五盘后 last、盘前 1 分钟、第一档约 09:43 ET、第二档约 10:49 ET、第三档约 11:46 ET、第四档约 12:43/12:44 ET 或第五档约 13:37/13:38 ET 的旧价写成现价**。EDGAR **67/67**，本档新命中 13（JPM 424B2×9，13:52–14:33 ET；XOM Form 4×4，14:21–14:27 ET），与上一档脚本截止 13:50 ET 无重叠；持仓 0。官方抓取去重 URL 合计 **200×64、403×17、404×145、500×2**（404 多数为联储 11/27–11/30 新闻稿/讲稿路径探测，以及 CNBC 11/30 live/日页等）。相对第五档，`press-releases.php` 由 403 变为 **200**，可见最新仍为已报的 11/30 高盛会议预告；`investors.interactivebrokers.com/ir/main.php` 亦由 403 变为 **200**。`index.php?f=55551` 本档仍为 HTTP 200 但正文为 IBKR **404 页面**。Yahoo 转载的 IBKR 12/8 高盛会议预告页本档仍为 200，`datePublished` / `dateModified` 仍为 **2026-11-30T14:00:00+00:00**。Nokia Utility Connect 官网稿 200，可见正文与日期未变。12/01 联邦公报 documents 与 Public Inspection 均为 200 且 **count=0**。CNBC live / 日页本档仍 **404**（改用 RSS）。Fed press_all / monetary / speeches RSS 本档均为 **200**，本窗条目 **0**，RSS 正文哈希与第五档相同；11/27–11/30 新闻稿/讲稿路径探测仍为 404，不把路径探测失败写成「官方无更新」。`spacex.com/updates` 本档 **403**，IR 列表 / press-releases **404**，已报 Trump Account IR 页与 PDF 为 200。FCC 头条、DA-26-1273 PDF、授权文件页与 Gomez 声明页/附件本档均 **403**，不把 403 当成新节点。intel.com 新闻室首页、newsroom.intel.com 与 releases 本档均 **403**（第五档 intel.com 新闻室曾为 200、可见最新 11/23），本档未能再核新闻室日期，不把 403 当成新节点。BLS 假期表、商务部新闻、普查新闻页 403。BEA `/news/releases` 仍 404；`/news` 与 PCE、GDP 二次估值正确路径 200，正文哈希与第五档相同。联邦公报 Public Inspection 带 `[is]` 的 11/30 路径仍为 500；Nasdaq Trader 日历页本档 **500**。`available_on=2026-11-28/11-29` 为 200 且 **count=0**，`available_on=2026-11-30` 本档为 200 且 **count=46**（与第五档相同，条目与 updated_at 均未变）；`available_on=2026-12-01` 为 200 且 **count=0**，12/01 正式刊发 documents 亦 **count=0**。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 第六档/末档）· 运行时刻 2026-12-01 03:36 HKT / 14:36 ET
触发：2026-11-30T19:36:24.472Z ≈ 14:36:24 ET / 03:36:24 HKT，较 :34 约晚 **2 分 24 秒**，仍属盘中第六档（约 0–3 点 :34 HKT 的最后一拍，也是 11/30 周一 RTH 本例程最后一档盘中新闻），**OBS-036 勿改 cron**。
窗口：11/30 约 **13:35/13:38 ET → 约 14:38/14:39 ET**（第五档窗口止于约 13:35/13:38 ET，脚本截止 13:50 ET；本档触发 14:36:24 ET，抓取约 14:38/14:39 ET，脚本截止 14:50 ET；已报事项标续，不重抬）。本档不是收盘后区间。11/30 为感恩节与周五提前收盘后的**完整常规交易日**，09:30–16:00 ET 常规交易中。

行情口径：**2026-11-30 周一为完整常规交易日，不是休市，也不是提前收盘日**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 确认 **Thursday, November 26, 2026** 感恩节休市；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘（合资格期权 1:15 p.m.）。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同日 Closed / Early Close 1:00 p.m.。11/30 不在假期表内。Yahoo 涨跌相对上一个常规交易日（11/27 提前收盘）计算。持仓与主要指数现价取本档约 **14:38/14:39 ET** 的 1 分钟成交；期货最后棒约 **14:29 ET**，国债与 VIX 约 **14:24 ET**，早于触发后的现金指数最后棒，**不编造更晚的棒**。第五档约 13:37/13:38 ET 的价仅作对照。

---

## 1. 宏观与日历

- **日历（已公布，标续）**：11/26 感恩节休市、11/27 提前 13:00 ET 收盘、11/30 常规完整交易日，官方页再核未变。
- **【标续，不重抬】十月 PCE 与第三季度 GDP 二次估值**（已在 11/25 盘前 SHORT）。本档再核 BEA [Personal Income and Outlays, October 2026](https://www.bea.gov/news/2026/personal-income-and-outlays-october-2026) 与正确路径 [GDP (Second Estimate) and Corporate Profits, 3rd Quarter 2026](https://www.bea.gov/news/2026/gdp-second-estimate-and-corporate-profits-3rd-quarter-2026) 均为 200，正文哈希与第五档相同，页面仍为 **11/25** 印发（embargo 仍写 Wednesday, November 25, 2026 8:30 a.m. EST）。**不把无正文变化当成新印发**。
- **【标续，不重抬】Atlanta Fed GDPNow**：官方页仍为 **2.9%**，**Updated: November 25, 2026 / Next update: December 01, 2026**。整页哈希与第五档不同，差异只在页面 `RequestVerificationToken`，打印点未变。本档仍为 11/30 ET 下午，未见新打印点。已在此前 SHORT，**标续、不重抬**。
- **【标续】bcreg / 联邦公报**：FR 11/30 documents **count=143**，与前档相同；11/28、11/29 count=0。Public Inspection `available_on=2026-11-30` **count=46**，与第五档相同，条目与 `updated_at` 均未变。`available_on=2026-12-01` **count=0**，12/01 正式刊发 documents **count=0**。下午再核仍无 12/01 Public Inspection 新条目。不把未变的 count 当成新宏观印发。
- **联储**：press_all / monetary / speeches RSS 本档 200，本窗（13:50–14:50 ET）**0** 条，RSS 正文哈希与第五档相同。可见最新新闻稿仍停在 11/25 bcreg 门槛；可见最新讲稿仍为 11/25 Bowman。11/27–11/30 新闻稿/讲稿路径探测多为 404，不把探测失败写成「官方无更新」。
- **USTR 301、FCC DA-26-1273 / Gomez**：USTR 新闻稿页 200，正文哈希与第五档相同，无本窗新硬声明；FCC / Gomez 相关页本档均 403，无新可引用官方节点，**标续、不把 403 当成新节点**。
- 盘中价量（约 14:38/14:39 ET）：道指 **50901.61（+0.25%）**，相对第五档 50907.29 约 **−0.01%**；标普 **7348.17（+0.69%）**，相对第五档 7351.53 约 **−0.05%**；纳指 **24433.48（+1.26%）**，相对第五档 24453.387 约 **−0.08%**。期货最后棒约 14:29 ET：YM=F **50949（+0.25%）**、ES=F **7359.50（+0.70%）**、NQ=F **27130.50（+1.37%）**。TNX **4.934%**（约 14:24 ET），VIX **22.00（−7.60%）**，相对第五档 21.97 约 **+0.14%**。WTI **82.38** / 布伦特 **87.92** / 黄金 **3657.2**（约 14:29 ET）。盘中价量、期货、VIX、油价不够抬。
- 媒体：CNBC 本窗有 Netflix 新电影标签、ACA 补贴政治稿与科技 ETF 评论等标题，不是官方宏观印发，只记不抬。

---

## 2. 持仓

- **【持仓】IBKR**：本窗 **无 8-K**，持仓 EDGAR 0。11/30 官网「将出席 12/8 高盛金融会议」预告已在第一档只记不抬。本档 Interactive Brokers 官网新闻稿列表再核成功：`press-releases.php` **200**，可见最新 2026 条仍为 **November 30, 2026** 高盛会议预告，其后为 November 2 月度指标，无本窗新官方稿。`investors.interactivebrokers.com/ir/main.php` 本档亦为 **200**（第五档为 403）。`index.php?f=55551` HTTP 200 但正文仍为 **404 Page Not Found**，不把该路径失败写成撤稿。Yahoo 转载页仍为 200，`datePublished` / `dateModified` 仍为 **2026-11-30T14:00:00+00:00**，与已报节点一致。**标续、不抬**。约 14:38 ET Yahoo RTH **79.32（+1.39%）**，相对第五档 79.22 约 **+0.13%**。价量不够抬。
- **【持仓】INTC**：本窗 **无 8-K**，持仓 EDGAR 0。intel.com 新闻室首页、newsroom.intel.com 与 releases 本档均 **403**，未能再核第五档所见的 11/23 最新日期；不把 403 当成新节点或撤稿。Yahoo 本窗可见风险评论文（约 13:12 ET），不是官网硬声明。约 14:39 ET Yahoo RTH **58.995（+2.78%）**，相对第五档 59.165 约 **−0.29%**。价量不够抬。
- **【持仓】NOK**：本窗 **无 8-K**，持仓 EDGAR 0。官网 [Utility Connect 多年期 450 MHz 合同](https://www.nokia.com/newsroom/nokia-and-utility-connect-agree-multi-year-deal-to-modernize-the-netherlands-critical-networks-on-450-mhz-band/) 本档再核 200，可见正文与第五档相同，仍是 Espoo，**30 November 2026 | 09:00 AM Europe/Amsterdam ≈ 03:00 ET**（落在盘前窗），`datePublished` / `dateModified` 仍为 **2026-11-30T09:00:34+01:00** / **2026-11-30T09:00:35+01:00**，未变；新闻室列表仍把该稿列为 11/30 条目。整页哈希差异不影响可见正文。**无新的 8-K 或监管决定，标续只记、不抬**。Yahoo 本窗 NOK 标题 0；Google News 可见「为何上涨」类标题（约 13:34 ET），只记不抬。关注列表本档暂不可用。约 14:39 ET Yahoo RTH **7.965（+5.08%）**，相对第五档 7.97 约 **−0.06%**。价量不够抬。
- **【持仓】SPCX**：本窗 **无 8-K**，持仓 EDGAR 0。
  - **续 · SpaceX IR「向每份有效 Trump Account 出资一股新发行 A 类普通股」**：已在 **11/25 盘中第六档 SHORT**。本档再核官方稿 [IR 发布页](https://ir.spacex.com/updates/releases-details/2026/SpaceX-to-Invest-in-the-Next-Generation-of-Americans-2026-r_LYQ5cH94/default.aspx) 与 [官方 PDF](https://s21.q4cdn.com/184289198/files/doc_news/2026/Nov/25/SpaceX-to-Invest-in-the-Next-Generation-of-Americans.pdf) 均为 **200**；IR 页正文哈希与第五档相同；`datePublished` / `dateModified` 仍为 **2026-11-25T08:30:00Z**；PDF `Last-Modified` 仍为 **2026-11-25 19:15:25 GMT**，与上档相同。**标续、不重抬**。
  - **续 · FCC 官方部分授权 SpaceX Orbital Data Center / Starmind（DA-26-1273）**：已在 **11/25 盘中第五档 SHORT**。本档 FCC 头条、附件 PDF、授权文件页与 Gomez 声明页/附件均 **403**，未能再取原文或再核哈希；未见本窗新的可引用官方稿。媒体复述只记不抬。**标续、不重抬**。
  - 本窗 Yahoo / Google News 仍有 Tesla/SpaceX 并购传闻、Trump Account 已报出资的媒体复述、Starlink / 伊朗相关媒体标题，以及「SpaceX 数据中心成本」等，**无 IR / 8-K 可核**，只记不抬。约 14:39 ET Yahoo RTH **136.52（+2.19%）**，相对第五档 136.27 约 **+0.18%**。价量与媒体续闻不够抬。

---

## 3. 选股摘记（不抬持仓）

- 本窗 EDGAR 新命中 13 条：JPM 424B2×9（13:52–14:33 ET，例行定价补充文件）与 XOM Form 4×4（14:21–14:27 ET，所有权文件）。均不是持仓发行人申报，不抬。
- 选股侧本档约 14:38/14:39 ET 波动较大者还包括 CRWV **47.93（+8.56%）**、MU **701.81（+8.48%）**、BE **175.788（+7.83%）**、NBIS **95.77（+7.05%）**、LITE **550.325（+6.94%）**、SIG **113.44（+6.94%）**、GOOGL **292.405（+6.34%）**；SNDK 本档 **90.39（+5.89%）**。只记不抬持仓。
- 媒体侧可见存储/内存股延续涨势、黄仁勋听证前瞻、Broadcom/AMD/Micron 与英伟达敞口比较等标题，不是持仓官网硬声明。黄仁勋职务相关官方 8-K 已 SHORT = **续**。Yahoo Finance MU 新闻 RSS 本档读到 7 条，无握手超时。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明：EDGAR 持仓新申报 0；SpaceX IR Trump Account 与 PDF Last-Modified 未变，已 SHORT，标续；FCC DA-26-1273 与 Gomez 声明本档 403、无新可引用官方节点，标续；Tesla/SpaceX 并购传闻等媒体续闻无新官方节点，只记不抬；NOK Utility Connect 官网合同已在盘前只记，本档再核可见正文与日期未变，标续；IBKR 11/30 官网会议出席预告第一档已只记不抬，本档官网列表再核成功且可见最新仍为该预告、Yahoo 转载页日期未变，标续；INTC 本档新闻室 403、无新可引用官方稿；盘中价量不够抬。）
- `major_macro` = **false**（十月 PCE 与第三季度 GDP 二次估值已在 11/25 盘前 SHORT，本档官网正文与第五档哈希相同，标续；GDPNow 2.9% / Updated Nov 25 / Next Dec 01 已 SHORT，本档无新打印点，整页哈希差异仅验证令牌；11/27–11/30 理事会讲稿与货币政策新闻稿探测为 404，Fed press_all / monetary / speeches RSS 本档 200、本窗 0 条且哈希与第五档相同；bcreg 门槛调整的联邦公报 11/30 正式刊登为已报节点的例行印发，标续；USTR 301 已补记/标续；11/30 Public Inspection count 仍为 46，与第五档相同、无新增条目；12/01 available_on count=0，12/01 documents count=0，下午再核仍无新 PI 条目；感恩节休市、周五提前收盘与周一常规开市为已公布日历；盘中价量、期货、VIX、油价与外围媒体不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）
- `wake_parent` = **false**
- 盘中突发若需区间价量分析，可按既有口径手动重跑区间档；本档只做盘中新闻，不是收盘后区间档。

---

### 数据源与方法备注

- 触发 2026-11-30T19:36:24.472Z ≈ 14:36:24 ET / 03:36:24 HKT，较 :34 约晚 2 分 24 秒，**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，13:50–14:50 ET 11/30，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。本档新命中 13 条（JPM 424B2×9，13:52–14:33 ET；XOM Form 4×4，14:21–14:27 ET），与上一档脚本截止 13:50 ET 无重叠，读取 67/67。
- 官方抓取去重 URL 200×64、403×17、404×145、500×2；另补 BEA GDP 二次估值正确路径、Nokia Utility Connect 官网稿、IBKR 官网新闻稿列表页（本档 press-releases.php 与 IR 列表 200，f=55551 仍为 404 正文）、11/30 讲稿探测、Gomez/FCC 已知页与 PI/documents 12/01。SpaceX IR 已报稿与 PDF 另存 200，Last-Modified 未变；GDPNow、NYSE、Nasdaq 假期页 200。Exa 未用。CNBC 11/30 live/日页 404，改用 RSS。Fed press_all / monetary / speeches RSS 本档 200，本窗 0 条。Yahoo Finance MU 新闻 RSS 本档 7 条。
- 个股与指数 1 分钟已见 11/30 本档时刻成交（约 14:38/14:39 ET），不是 IB Gateway 估值；持仓股数为 10/10 快照。周五提前收盘、盘前 1 分钟、第一档约 09:43 ET、第二档约 10:49 ET、第三档约 11:46 ET、第四档约 12:43/12:44 ET 与第五档约 13:37/13:38 ET 仅作对照。Yahoo 78/78。期货最后棒约 14:29 ET，国债与 VIX 约 14:24 ET，已在正文标明，不编造更晚的棒。
- PCE/GDP、GDPNow 2.9%、FCC DA-26-1273、SpaceX IR Trump Account、USTR 301、Gomez 声明、bcreg 门槛调整（含 11/30 联邦公报刊登）、NOK Utility Connect 官网合同、IBKR 11/30 会议出席预告 → 本档标续或维持只记，勿再抬。11/30 PI count 仍为 46，无相对第五档的新增条目；12/01 PI 与 documents 仍为 0。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-01 约 03:50 HKT · #134 盘中新闻第六档（定时·部分降级·双机离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·11/30 周一常规完整交易日·末档·SILENT） · 只读

# 盘中新闻（持仓+选股+关注）· 2026-11-30 周一第五档（常规完整交易日）

> 降级说明：ListMachines 约 02:37 HKT / 13:37 ET（2026-12-01）再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连**。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（盒子已刷新，`/tmp/finnhub_key.txt` 不存在；双机离线，未从钥匙串恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）符号 **78/78**。本档已开盘，持仓与主要指数均有 **周一 RTH 1 分钟成交**（最后棒约 **13:37/13:38 ET**），**不能把周五收盘、周五盘后 last、盘前 1 分钟、第一档约 09:43 ET、第二档约 10:49 ET、第三档约 11:46 ET 或第四档约 12:43/12:44 ET 的旧价写成现价**。EDGAR **67/67**，本档新命中 6（CAT Form 4×3，12:53–12:54 ET；JPM 424B2×3，13:06–13:20 ET），与上一档脚本截止 12:50 ET 无重叠；持仓 0。官方抓取去重 URL 合计 **200×62、403×19、404×145、500×2**（404 多数为联储 11/27–11/30 新闻稿/讲稿路径探测，以及 CNBC 11/30 live/日页等）。相对第四档，`press-releases.php` 由 200 变为 **403**；`index.php?f=55551` 本档 HTTP 200 但正文为 IBKR **404 页面**，不能当作官网新闻稿列表已再核。investors IR 列表页本档 **403**。Yahoo 转载的 IBKR 12/8 高盛会议预告页本档仍为 200，`datePublished` / `dateModified` 仍为 **2026-11-30T14:00:00+00:00**。另补抓 BEA GDP 二次估值正确路径、Nokia Utility Connect 官网稿均为 200，12/01 联邦公报 documents 与 Public Inspection 亦为 200 且 **count=0**。CNBC live / 日页本档仍 **404**（改用 RSS）。Fed press_all / monetary / speeches RSS 本档均为 **200**，本窗条目 **0**；11/27–11/30 新闻稿/讲稿路径探测仍为 404，不把路径探测失败写成「官方无更新」。`spacex.com/updates` 本档 **403**，IR 列表 / press-releases **404**，已报 Trump Account IR 页与 PDF 为 200。FCC 头条、DA-26-1273 PDF/TXT、授权文件页与 Gomez 声明页/附件本档均 **403**，不把 403 当成新节点。intel.com 新闻室首页本档 **200**，可见最新日期仍为 11/23；newsroom.intel.com / releases 仍 403。BLS 假期表、商务部新闻、普查新闻页 403。BEA `/news/releases` 仍 404；`/news` 与 PCE、GDP 二次估值正确路径 200，正文哈希与第四档相同。联邦公报 Public Inspection 带 `[is]` 的 11/30 路径仍为 500；Nasdaq Trader 日历页本档 **500**。`available_on=2026-11-28/11-29` 为 200 且 **count=0**，`available_on=2026-11-30` 本档为 200 且 **count=46**（与第四档相同，条目与 updated_at 均未变）；`available_on=2026-12-01` 为 200 且 **count=0**，12/01 正式刊发 documents 亦 **count=0**。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 第五档）· 运行时刻 2026-12-01 02:35 HKT / 13:35 ET
触发：2026-11-30T18:35:45.131Z ≈ 13:35:45 ET / 02:35:45 HKT，较 :34 约晚 **1 分 45 秒**，仍属盘中第五档（约 0–3 点 :34 HKT 的第三拍），**OBS-036 勿改 cron**。
窗口：11/30 约 **12:40/12:44 ET → 约 13:35/13:38 ET**（第四档窗口止于约 12:40/12:44 ET，脚本截止 12:50 ET；本档触发 13:35:45 ET，抓取约 13:37/13:38 ET，脚本截止 13:50 ET；已报事项标续，不重抬）。11/30 为感恩节与周五提前收盘后的**完整常规交易日**，09:30 ET 已开市。

行情口径：**2026-11-30 周一为完整常规交易日，不是休市，也不是提前收盘日**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 确认 **Thursday, November 26, 2026** 感恩节休市；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘（合资格期权 1:15 p.m.）。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同日 Closed / Early Close 1:00 p.m.。11/30 不在假期表内。Yahoo 涨跌相对上一个常规交易日（11/27 提前收盘）计算。持仓与主要指数现价取本档约 **13:37/13:38 ET** 的 1 分钟成交；期货最后棒约 **13:28 ET**，国债与 VIX 约 **13:23 ET**，早于触发后的现金指数最后棒，**不编造更晚的棒**。第四档约 12:43/12:44 ET 的价仅作对照。

---

## 1. 宏观与日历

- **日历（已公布，标续）**：11/26 感恩节休市、11/27 提前 13:00 ET 收盘、11/30 常规完整交易日，官方页再核未变。
- **【标续，不重抬】十月 PCE 与第三季度 GDP 二次估值**（已在 11/25 盘前 SHORT）。本档再核 BEA [Personal Income and Outlays, October 2026](https://www.bea.gov/news/2026/personal-income-and-outlays-october-2026) 与正确路径 [GDP (Second Estimate) and Corporate Profits, 3rd Quarter 2026](https://www.bea.gov/news/2026/gdp-second-estimate-and-corporate-profits-3rd-quarter-2026) 均为 200，正文哈希与第四档相同，页面仍为 **11/25** 印发（embargo 仍写 Wednesday, November 25, 2026 8:30 a.m. EST）。本档 HTTP `Last-Modified` 为 **2026-11-30 16:59:52 / 16:59:57 GMT**（约 11:59 ET，落在上一档窗口、早于本档 12:50 ET 截止），因正文未变，**不把无正文变化的头字段当成新印发**。
- **【标续，不重抬】Atlanta Fed GDPNow**：官方页仍为 **2.9%**，**Updated: November 25, 2026 / Next update: December 01, 2026**。本档仍为 11/30 ET 下午，未见新打印点。已在此前 SHORT，**标续、不重抬**。
- **【标续】bcreg / 联邦公报**：FR 11/30 documents **count=143**，与前档相同；11/28、11/29 count=0。Public Inspection `available_on=2026-11-30` **count=46**，与第四档相同，条目与 `updated_at` 均未变（含已记的 Unified Carrier Registration Plan Sunshine Act Notice）。`available_on=2026-12-01` **count=0**，12/01 正式刊发 documents **count=0**。不把未变的 count 当成新宏观印发。
- **联储**：press_all / monetary / speeches RSS 本档 200，本窗（12:50–13:50 ET）**0** 条。可见最新新闻稿仍停在 11/25 bcreg 门槛；可见最新讲稿仍为 11/25 Bowman。11/27–11/30 新闻稿/讲稿路径探测多为 404，不把探测失败写成「官方无更新」。
- **USTR 301、FCC DA-26-1273 / Gomez**：USTR 新闻稿页 200，无本窗新硬声明；FCC / Gomez 相关页本档均 403，无新可引用官方节点，**标续、不把 403 当成新节点**。
- 盘中价量（约 13:37/13:38 ET）：道指 **50907.29（+0.26%）**，相对第四档 50863.38 约 **+0.09%**；标普 **7351.53（+0.74%）**，相对第四档 7344.33 约 **+0.10%**；纳指 **24453.387（+1.34%）**，相对第四档 24431.182 约 **+0.09%**。期货最后棒约 13:28 ET：YM=F **50996（+0.34%）**、ES=F **7369.50（+0.84%）**、NQ=F **27185.00（+1.57%）**。TNX **4.949%**（约 13:23 ET），VIX **21.97（−7.73%）**，相对第四档 22.46 约 **−2.18%**。WTI **83.24** / 布伦特 **88.61** / 黄金 **3666.8**（约 13:27–13:28 ET）。盘中价量、期货、VIX、油价不够抬。
- 媒体：CNBC 本窗有 Anthropic 股价、纳指续涨直播、ACA 补贴政治稿与科技 ETF 评论等标题，不是官方宏观印发，只记不抬。

---

## 2. 持仓

- **【持仓】IBKR**：本窗 **无 8-K**，持仓 EDGAR 0。11/30 官网「将出席 12/8 高盛金融会议」预告已在第一档只记不抬。本档 Interactive Brokers 官网新闻稿列表未能再核：`press-releases.php` **403**；`index.php?f=55551` HTTP 200 但正文为 **404 Page Not Found**；investors IR 列表 **403**。不把这些抓取失败写成新声明或撤稿。Yahoo 转载页仍为 200，`datePublished` / `dateModified` 仍为 **2026-11-30T14:00:00+00:00**，与已报节点一致。**标续、不抬**。约 13:37 ET Yahoo RTH **79.22（+1.27%）**，相对第四档 79.13 约 **+0.11%**。价量不够抬。
- **【持仓】INTC**：本窗 **无 8-K**，持仓 EDGAR 0。intel.com 新闻室首页本档 **200**，可见最新日期仍为 **11/23**（Viettel 等），无 11/24–11/30 新官方稿；newsroom.intel.com / releases 仍 403。Yahoo 本窗可见风险评论文，不是官网硬声明。约 13:38 ET Yahoo RTH **59.165（+3.07%）**，相对第四档 59.397 约 **−0.39%**。价量不够抬。
- **【持仓】NOK**：本窗 **无 8-K**，持仓 EDGAR 0。官网 [Utility Connect 多年期 450 MHz 合同](https://www.nokia.com/newsroom/nokia-and-utility-connect-agree-multi-year-deal-to-modernize-the-netherlands-critical-networks-on-450-mhz-band/) 本档再核 200，正文仍是 Espoo，**30 November 2026 | 09:00 AM Europe/Amsterdam ≈ 03:00 ET**（落在盘前窗），`datePublished` / `dateModified` 仍为 **2026-11-30T09:00:34+01:00** / **2026-11-30T09:00:35+01:00**，未变；**无新的 8-K 或监管决定，标续只记、不抬**。Yahoo 本窗 NOK 标题 0；Google News 可见「为何上涨」类标题，只记不抬。关注列表本档暂不可用。约 13:38 ET Yahoo RTH **7.97（+5.15%）**，相对第四档 7.96 约 **+0.13%**。价量不够抬。
- **【持仓】SPCX**：本窗 **无 8-K**，持仓 EDGAR 0。
  - **续 · SpaceX IR「向每份有效 Trump Account 出资一股新发行 A 类普通股」**：已在 **11/25 盘中第六档 SHORT**。本档再核官方稿 [IR 发布页](https://ir.spacex.com/updates/releases-details/2026/SpaceX-to-Invest-in-the-Next-Generation-of-Americans-2026-r_LYQ5cH94/default.aspx) 与 [官方 PDF](https://s21.q4cdn.com/184289198/files/doc_news/2026/Nov/25/SpaceX-to-Invest-in-the-Next-Generation-of-Americans.pdf) 均为 **200**；IR 页正文哈希与第四档相同；`datePublished` / `dateModified` 仍为 **2026-11-25T08:30:00Z**；PDF `Last-Modified` 仍为 **2026-11-25 19:15:25 GMT**，与上档相同。**标续、不重抬**。
  - **续 · FCC 官方部分授权 SpaceX Orbital Data Center / Starmind（DA-26-1273）**：已在 **11/25 盘中第五档 SHORT**。本档 FCC 头条、附件 PDF/TXT、授权文件页与 Gomez 声明页/附件均 **403**，未能再取原文或再核哈希；未见本窗新的可引用官方稿。媒体复述只记不抬。**标续、不重抬**。
  - 本窗 Yahoo / Google News 仍有 Tesla/SpaceX 并购传闻、Trump Account 已报出资的媒体复述，以及「SpaceX 数据中心成本」等标题，**无 IR / 8-K 可核**，只记不抬。约 13:38 ET Yahoo RTH **136.27（+2.01%）**，相对第四档 136.285 基本持平。价量与媒体续闻不够抬。

---

## 3. 选股摘记（不抬持仓）

- 本窗 EDGAR 新命中 6 条：CAT Form 4×3（12:53–12:54 ET，所有权文件）与 JPM 424B2×3（13:06–13:20 ET，例行定价补充文件）。均不是持仓发行人申报，不抬。
- 选股侧本档约 13:37/13:38 ET 波动较大者还包括 CRWV **47.87（+8.43%）**、NBIS **96.86（+8.27%）**、BE **176.44（+8.23%）**、MU **698.705（+8.00%）**、SIG **114.06（+7.52%）**、LITE **553.33（+7.52%）**、GOOGL **291.77（+6.11%）**；SNDK 本档 **89.505（+4.86%）**。只记不抬持仓。
- 媒体侧可见 Anthropic 股价、黄仁勋/英伟达职务续闻、Broadcom 取代 Nvidia 为某行首选等标题，不是持仓官网硬声明。黄仁勋职务相关官方 8-K 已 SHORT = **续**。Yahoo Finance MU 新闻 RSS 本档读到 3 条，无握手超时。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明：EDGAR 持仓新申报 0；SpaceX IR Trump Account 与 PDF Last-Modified 未变，已 SHORT，标续；FCC DA-26-1273 与 Gomez 声明本档 403、无新可引用官方节点，标续；Tesla/SpaceX 并购传闻等媒体续闻无新官方节点，只记不抬；NOK Utility Connect 官网合同已在盘前只记，本档再核未变，标续；IBKR 11/30 官网会议出席预告第一档已只记不抬，本档官网列表未能再核、Yahoo 转载页日期未变，标续；INTC 无新官方稿；盘中价量不够抬。）
- `major_macro` = **false**（十月 PCE 与第三季度 GDP 二次估值已在 11/25 盘前 SHORT，本档官网正文与第四档哈希相同，标续；GDPNow 2.9% / Updated Nov 25 / Next Dec 01 已 SHORT，本档无新打印点；11/27–11/30 理事会讲稿与货币政策新闻稿探测为 404，Fed press_all / monetary / speeches RSS 本档 200、本窗 0 条；bcreg 门槛调整的联邦公报 11/30 正式刊登为已报节点的例行印发，标续；USTR 301 已补记/标续；11/30 Public Inspection count 仍为 46，与第四档相同、无新增条目；12/01 available_on count=0，12/01 documents count=0；感恩节休市、周五提前收盘与周一常规开市为已公布日历；盘中价量、期货、VIX、油价与外围媒体不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）
- `wake_parent` = **false**
- 盘中突发若需区间价量分析，可按既有口径手动重跑区间档；本档只做盘中新闻。

---

### 数据源与方法备注

- 触发 2026-11-30T18:35:45.131Z ≈ 13:35:45 ET / 02:35:45 HKT，较 :34 约晚 1 分 45 秒，**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，12:50–13:50 ET 11/30，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。本档新命中 6 条（CAT Form 4×3，12:53–12:54 ET；JPM 424B2×3，13:06–13:20 ET），与上一档脚本截止 12:50 ET 无重叠，读取 67/67。
- 官方抓取去重 URL 200×62、403×19、404×145、500×2；另补 BEA GDP 二次估值正确路径、Nokia Utility Connect 官网稿、IBKR 官网新闻稿列表页（本档 403 / 404 正文）、11/30 讲稿探测、Gomez/FCC 已知页与 PI/documents 12/01。SpaceX IR 已报稿与 PDF 另存 200，Last-Modified 未变；GDPNow、NYSE、Nasdaq 假期页 200。Exa 未用。CNBC 11/30 live/日页 404，改用 RSS。Fed press_all / monetary / speeches RSS 本档 200，本窗 0 条。Yahoo Finance MU 新闻 RSS 本档 3 条。
- 个股与指数 1 分钟已见 11/30 本档时刻成交（约 13:37/13:38 ET），不是 IB Gateway 估值；持仓股数为 10/10 快照。周五提前收盘、盘前 1 分钟、第一档约 09:43 ET、第二档约 10:49 ET、第三档约 11:46 ET 与第四档约 12:43/12:44 ET 仅作对照。Yahoo 78/78。期货最后棒约 13:28 ET，国债与 VIX 约 13:23 ET，已在正文标明，不编造更晚的棒。
- PCE/GDP、GDPNow 2.9%、FCC DA-26-1273、SpaceX IR Trump Account、USTR 301、Gomez 声明、bcreg 门槛调整（含 11/30 联邦公报刊登）、NOK Utility Connect 官网合同、IBKR 11/30 会议出席预告 → 本档标续或维持只记，勿再抬。11/30 PI count 仍为 46，无相对第四档的新增条目。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-01 约 02:45 HKT · #134 盘中新闻第五档（定时·部分降级·双机离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·11/30 周一常规完整交易日·SILENT） · 只读

# 盘中新闻（持仓+选股+关注）· 2026-11-30 周一第四档（常规完整交易日）

> 降级说明：ListMachines 约 01:42 HKT / 12:42 ET（2026-12-01）再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连**。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（盒子已刷新，`/tmp/finnhub_key.txt` 不存在；双机离线，未从钥匙串恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）符号 **78/78**。本档已开盘，持仓与主要指数均有 **周一 RTH 1 分钟成交**（最后棒约 **12:43/12:44 ET**），**不能把周五收盘、周五盘后 last、盘前 1 分钟、第一档约 09:43 ET、第二档约 10:49 ET 或第三档约 11:46 ET 的旧价写成现价**。EDGAR **67/67**，本档新命中 11（均为 JPM 424B2，11:57–12:31 ET），与上一档脚本截止 11:50 ET 无重叠；持仓 0。官方抓取去重 URL 合计 **200×64、403×17、404×145、500×2**（404 多数为联储 11/27–11/30 新闻稿/讲稿路径探测，以及 CNBC 11/30 live/日页等）。另补抓 BEA 三季度 GDP 二次估值正确路径、Nokia Utility Connect 官网稿与 IBKR 官网新闻稿列表页均为 200，12/01 联邦公报 documents 与 Public Inspection 亦为 200 且 **count=0**。CNBC live / 日页本档仍 **404**（改用 RSS）。Fed press_all / monetary / speeches RSS 本档均为 **200**，本窗条目 **0**；11/27–11/30 新闻稿/讲稿路径探测仍为 404，不把路径探测失败写成「官方无更新」。`spacex.com/updates` 本档 **403**，IR 列表 / press-releases **404**，已报 Trump Account IR 页与 PDF 为 200。FCC 头条、DA-26-1273 PDF/TXT、授权文件页与 Gomez 声明页/附件本档均 **403**，不把 403 当成新节点。intel.com 新闻室首页本档 **200**，可见最新日期仍为 11/23；newsroom.intel.com / releases 仍 403。BLS 假期表、商务部新闻、普查新闻页 403。BEA `/news/releases` 仍 404；`/news` 与 PCE、GDP 二次估值正确路径 200。联邦公报 Public Inspection 带 `[is]` 的 11/30 路径仍为 500；Nasdaq Trader 日历页本档 **500**。`available_on=2026-11-28/11-29` 为 200 且 **count=0**，`available_on=2026-11-30` 本档为 200 且 **count=46**（与第三档相同，条目与 updated_at 均未变）；`available_on=2026-12-01` 为 200 且 **count=0**，12/01 正式刊发 documents 亦 **count=0**。IBKR `index.php?f=55551` 本档 **403**；官网 [press-releases](https://www.interactivebrokers.com/en/general/about/press-releases.php) 与 investors IR 列表页本档 200。Yahoo Finance MU 新闻 RSS 本档握手超时，不伪造条数。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 第四档）· 运行时刻 2026-12-01 01:40 HKT / 12:40 ET
触发：2026-11-30T17:40:29.986Z ≈ 12:40:29 ET / 01:40:29 HKT，较 :34 约晚 **6 分 30 秒**，仍属盘中第四档（约 0–3 点 :34 HKT 的第二拍），**OBS-036 勿改 cron**。
窗口：11/30 约 **11:42/11:46 ET → 约 12:40/12:44 ET**（第三档窗口止于约 11:42/11:46 ET，脚本截止 11:50 ET；本档触发 12:40:29 ET，抓取约 12:43/12:44 ET，脚本截止 12:50 ET；已报事项标续，不重抬）。11/30 为感恩节与周五提前收盘后的**完整常规交易日**，09:30 ET 已开市。

行情口径：**2026-11-30 周一为完整常规交易日，不是休市，也不是提前收盘日**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 确认 **Thursday, November 26, 2026** 感恩节休市；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘（合资格期权 1:15 p.m.）。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同日 Closed，11/27 Early Close **1:00 p.m.**；表中无 11/30 假期。周五官方提前收盘对照不变：IBKR **78.23**、INTC **57.40**、NOK **7.58**、SPCX **133.59**。第一档约 **09:43 ET** 已报周一 RTH：IBKR **79.264（+1.32%）**、INTC **57.75（+0.61%）**、NOK **7.825（+3.23%）**、SPCX **134.997（+1.05%）**；指数道指 **50905.50（+0.26%）**、标普 500 **7326.19（+0.39%）**、纳斯达克综指 **24297.77（+0.70%）**。第二档约 **10:49 ET** 已报：IBKR **78.905（+0.86%）**、INTC **58.57（+2.04%）**、NOK **7.855（+3.63%）**、SPCX **135.96（+1.77%）**；指数道指 **50904.09（+0.25%）**、标普 500 **7334.71（+0.51%）**、纳斯达克综指 **24362.45（+0.97%）**。第三档约 **11:46 ET** 已报：IBKR **78.88（+0.83%）**，相对第二档约 **−0.03%**；INTC **58.655（+2.19%）**，相对第二档约 **+0.15%**；NOK **7.904（+4.27%）**，相对第二档约 **+0.62%**；SPCX **135.62（+1.52%）**，相对第二档约 **−0.25%**；指数道指 **50780.62（+0.01%）**，相对第二档约 **−0.24%**；标普 500 **7322.86（+0.35%）**，相对第二档约 **−0.16%**；纳斯达克综指 **24320.654（+0.79%）**，相对第二档约 **−0.17%**。**本档现价用周一 RTH 本档时刻成交**（Yahoo 1 分钟 includePrePost / regularMarket，约 **12:43/12:44 ET**），不是周五收盘、不是周五盘后 last，不是盘前 1 分钟，也不是第一档 09:43 ET、第二档 10:49 ET 或第三档 11:46 ET 的旧价：IBKR **79.13（+1.15%）**，相对第三档约 **+0.32%**，区间 78.535–79.887，成交量 1,769,703；INTC **59.397（+3.48%）**，相对第三档约 **+1.26%**，区间 57.52–59.42，成交量 44,812,987；NOK **7.96（+5.01%）**，相对第三档约 **+0.71%**，区间 7.691–7.98，成交量 35,056,046；SPCX **136.285（+2.02%）**，相对第三档约 **+0.49%**，区间 130.06–137.22，成交量 49,598,776。指数现价约 12:44 ET：道指 **50863.38（+0.17%）**，相对第三档约 **+0.16%**；标普 500 **7344.33（+0.64%）**，相对第三档约 **+0.29%**；纳斯达克综指 **24431.182（+1.25%）**，相对第三档约 **+0.45%**，均为本档 RTH 棒。股指期货最后 1 分钟棒约 **12:34 ET**（早于触发 12:40:29 ET，**不编造更晚的棒**）：YM=F **50854（+0.06%）**，ES=F **7348.00（+0.54%）**，NQ=F **27103.25（+1.26%）**。十年期美债收益率约 **12:29 ET** 报 **4.964%**（相对 prev 4.936 约 +0.57%）。WTI **83.62（+0.65%）**、布伦特 **88.88（+0.94%）**，约 12:34 ET。VIX 约 **12:29 ET** 报 **22.46**（相对 prev 23.81 约 **−5.67%**，相对第三档 23.05 约 **−2.56%**）。黄金期货约 12:34 ET **3658.6（−0.27%）**。盘中价量、期货、VIX、油价与金价为普通波动，**不够抬**；alone 不够抬。区间分析可按既有口径手动重跑，本档只做盘中新闻。

上一档：同日 `reports/2026-11-30/intraday-news.md` 盘中第三档 **SILENT**（报告置顶追加提交 07c7013；state body 7e7c99c；tip body 2f3202c；tip 570491a；tip record 7077849；窗 11/30 约 10:49/11:46 ET）。同日第二档 **SILENT**（报告 commit 8399a43；窗 11/30 约 09:38/09:50–10:37/10:49 ET）。同日第一档 **SILENT**（报告 commit bef9aa9；窗 11/30 约 08:37/08:50–09:38/09:43 ET）。同日盘前 `reports/2026-11-30/premarket-news.md` **SILENT**（commit cccb5c8）。同日 `reports/2026-11-28/intraday-range.md` 收盘后区间（基于 11/27 周五提前收盘·供 11/30 周一，**SILENT**；报告 commit 91b530f）。11/25 盘中第六档 SHORT（SpaceX IR Trump Account）；第五档 SHORT（FCC DA-26-1273）；第四档 SHORT（GDPNow 2.9%）；盘前 SHORT（BEA 10 月 PCE 与三季度 GDP 二次估值）。本窗已报事项标续，无新的抬升节点。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---|---:|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 64 只副本（sha256 `dad4b148…`，generated_at 2026-10-04），本档未现场复核 | 本地副本 | 64 | 见既有名单 |
| 关注 | 三台离线，HMAC 关注列表本档不可读；不以 11/25 05:20 HKT 缓存当作本档已读 | **暂不可用** | — | — |
| **去重合计** | — | — | **67** | 重叠：持仓∩选股 SPCX；关注不可用，不计入新票 |

---

## 1. 宏观与日历

- **交易日历再核（标续，不抬）**：NYSE / Nasdaq 官方页确认 11/26 感恩节休市、11/27 提前 13:00 ET 收盘、11/30 **常规全日**，与第一档、第二档、第三档相同。日历本身不是宏观打印。
- **【标续，不重抬】十月 PCE 与第三季度 GDP 二次估值**（已在 11/25 盘前 SHORT）。本档再核 BEA [Personal Income and Outlays, October 2026](https://www.bea.gov/news/2026/personal-income-and-outlays-october-2026) 与正确路径 [GDP (Second Estimate) and Corporate Profits, 3rd Quarter 2026](https://www.bea.gov/news/2026/gdp-second-estimate-and-corporate-profits-3rd-quarter-2026) 均为 200，last modified 仍为 **11/25/26**，未见本窗新印发。
- **【标续，不重抬】亚特兰大联储 GDPNow**：官网专页仍给出 **2026:Q4 现估值 2.9%**，**Updated: November 25, 2026**，下次 **December 01, 2026**，与第四档已 SHORT、其后各档（含今早盘前与第一档、第二档、第三档）再核的打印点一致。这是模型现估值，不是联储或 FOMC 的官方预测。本窗仍是 11/30 ET 下午，官网尚未变为 Updated Dec 01 或新的百分数。**标续、不重抬**。
- **联储**：11/27–11/30 货币政策 / 其他 / 执法 / bcreg 新闻稿探测均为 **404**；本档另探 11/30 主要理事讲稿路径亦全部 **404**。Fed press_all / monetary / speeches RSS 本档均为 **200**，本窗 **0** 条；可见最新讲稿仍为 11/25 Bowman。H.15、H.8、H.4.1 页面 Last Update 仍为 **November 27, 2026**；商业票据（CP）仍为 Data as of November 25 / Posted November 27；G.17 Last Update 仍为 **November 17, 2026**。**无本窗新的重大官方宏观打印**。
- **【标续，不重抬】bcreg 门槛调整**：联邦公报 11/30 公示 API **count=143**，与盘前及第一档、第二档、第三档相同；抽样仍可见 Truth in Lending、Consumer Leasing、Appraisals for Higher-Priced Mortgage Loans Exemption Threshold 等已报规则。这是已报 11/25 新闻稿的例行刊登，**不是新的宏观打印**。
- **USTR**：新闻稿列表仍可见 11/25 的 301 相关条目（含对巴西 301 行动征求意见、14 项结构性产能过剩 301 调查决定与拟议行动），未见 11/30 或本窗新的可引用官方稿。**续、不重抬**。
- **联邦公报 Public Inspection**：11/28、11/29 available_on **count=0**；**11/30 available_on 本档仍为 count=46**（与第三档相同；special_filings_updated_at 仍为 2026-11-30T11:15:00-05:00，regular_filings_updated_at 仍为 2026-11-30T08:45:00-05:00；相对第三档无新增、无删减条目）。其中已在第三档只记的 Unified Carrier Registration Plan Sunshine Act 会议 Notice（document 2026-24404，filed 11:15 ET，预定 **2026-12-02** 见报）维持只记，不重抬。其余 45 条仍为预定 **12/01** 见报的已记 Notice / Proposed Rule。`available_on=2026-12-01` 本档 **count=0**；12/01 正式刊发 documents 亦 **count=0**，未见本窗新的实质宏观印发。带 `[is]` 的 11/30 路径仍为 500。
- 盘中价量、股指期货、VIX、国债、原油与黄金的普通波动**不够抬**。CNBC RSS 本窗可见 Anthropic 推迟下一模型预训练、亚马逊推出 AI 办公应用、黄仁勋本周国会听证，以及能源部长就 OPEC 的媒体评论等标题，不是官方宏观打印，只记不抬。Google News FOMC 检索本档取到 1 条媒体评论（“Why stock-market jitters may not stop Fed rate hikes”），不是官方印发，只记不抬。

---

## 2. 持仓与公司

- **EDGAR（本档窗 11:50–12:50 ET，新命中不含上一档已计入的 acceptance）**：读取 **67/67**，持仓 IBKR / INTC / NOK / SPCX **0** 条新申报。本档新命中 **11**，全部为选股侧 **JPM 424B2**（均为 pricing supplement，11:57、12:00、12:03、12:14、12:22、12:23、12:24、12:25、12:27、12:28、12:31 ET）。窗口起点 11:50 无与第三档边界重叠的申报，无需剔除。
- **【持仓】IBKR**：本窗 **无 8-K**，持仓 EDGAR 0。官网新闻稿列表再核 200，置顶仍是第一档已记的 **November 30, 2026** 条目：董事长 Thomas Peterffy 将于 **12 月 8 日 10:00 a.m. ET** 出席高盛金融服务会议。这是例行会议出席预告，**不是 8-K 或监管决定**，第一档已只记不抬、第二档与第三档已标续，本档**标续、不重抬**。Yahoo / Google News 本窗 IBKR 标题 0。约 12:43 ET Yahoo RTH **79.13（+1.15%）**，相对第三档 78.88 约 **+0.32%**。价量不够抬。
- **【持仓】INTC**：本窗 **无 8-K**，持仓 EDGAR 0。intel.com 新闻室首页 200，可见最新日期仍为 **11/23**，无本窗新官方稿；newsroom.intel.com / releases 本档 403，不把 403 当成新节点。Yahoo 本窗标题为杠杆 ETF / 第三方研究评论，无发行人官网硬声明。约 12:43 ET Yahoo RTH **59.397（+3.48%）**，相对第三档 58.655 约 **+1.26%**。价量不够抬。
- **【持仓】NOK**：本窗 **无 8-K**，持仓 EDGAR 0。本档再取官网稿 [Nokia 与 Utility Connect 达成多年期协议，在 450 MHz 频段现代化荷兰关键网络](https://www.nokia.com/newsroom/nokia-and-utility-connect-agree-multi-year-deal-to-modernize-the-netherlands-critical-networks-on-450-mhz-band/) 为 200，正文仍是 Espoo，**30 November 2026 | 09:00 AM Europe/Amsterdam ≈ 03:00 ET**（落在盘前窗），`datePublished` / `dateModified` 仍为 **2026-11-30T09:00:34+01:00** / **2026-11-30T09:00:35+01:00**，未变；**无新的 8-K 或监管决定，标续只记、不抬**。Yahoo / Google News 本窗 NOK 标题 0。关注列表本档暂不可用。约 12:43 ET Yahoo RTH **7.96（+5.01%）**，相对第三档 7.904 约 **+0.71%**。价量不够抬。
- **【持仓】SPCX**：本窗 **无 8-K**，持仓 EDGAR 0。
  - **续 · SpaceX IR「向每份有效 Trump Account 出资一股新发行 A 类普通股」**：已在 **11/25 盘中第六档 SHORT**。本档再核官方稿 [IR 发布页](https://ir.spacex.com/updates/releases-details/2026/SpaceX-to-Invest-in-the-Next-Generation-of-Americans-2026-r_LYQ5cH94/default.aspx) 与 [官方 PDF](https://s21.q4cdn.com/184289198/files/doc_news/2026/Nov/25/SpaceX-to-Invest-in-the-Next-Generation-of-Americans.pdf) 均为 **200**；`datePublished` / `dateModified` 仍为 **2026-11-25T08:30:00Z**；PDF `Last-Modified` 仍为 **2026-11-25 19:15:25 GMT**，与上档相同。**标续、不重抬**。
  - **续 · FCC 官方部分授权 SpaceX Orbital Data Center / Starmind（DA-26-1273）**：已在 **11/25 盘中第五档 SHORT**。本档 FCC 头条、附件 PDF/TXT、授权文件页与 Gomez 声明页/附件均 **403**，未能再取原文或再核哈希；未见本窗新的可引用官方稿。媒体复述只记不抬。**标续、不重抬**。
  - 本窗 Yahoo / Google News 仍有 Tesla/SpaceX 并购传闻、Starlink / 伊朗相关媒体续闻（例如转述 SpaceX 与五角大楼否认、TheStreet / 24/7 Wall St. 对 Trump Account 已报出资的媒体复述，以及“Musk 称 Google 想要更多 SpaceX 算力”等标题），**无 IR / 8-K 可核**，只记不抬。约 12:44 ET Yahoo RTH **136.285（+2.02%）**，相对第三档 135.62 约 **+0.49%**。价量与媒体续闻不够抬。

---

## 3. 选股摘记（不抬持仓）

- 本窗 EDGAR 新命中均为 JPM 424B2 例行定价补充文件，不是持仓发行人申报，不抬。
- 选股侧本档约 12:43/12:44 ET 波动较大者还包括 CRWV **48.245（+9.28%）**、NBIS **97.625（+9.13%）**、BE **177.485（+8.87%）**、MU **697.97（+7.89%）**、LITE **552.255（+7.31%）**、GOOGL **291.415（+5.98%）**；SNDK 本档 **89.75（+5.14%）**。只记不抬持仓。
- 媒体侧可见黄仁勋国会听证与出口管制、Anthropic 推迟下一模型预训练、亚马逊 AI 办公应用、谷歌搜索“personal knowledge agent”等标题，不是持仓官网硬声明。黄仁勋职务相关官方 8-K 已 SHORT = **续**。Yahoo Finance MU 新闻 RSS 本档握手超时，不伪造条数。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明：EDGAR 持仓新申报 0；SpaceX IR Trump Account 与 PDF Last-Modified 未变，已 SHORT，标续；FCC DA-26-1273 与 Gomez 声明本档 403、无新可引用官方节点，标续；Tesla/SpaceX 并购传闻与 Starlink/伊朗媒体续闻无新官方节点，只记不抬；NOK Utility Connect 官网合同已在盘前只记，本档再核未变，标续；IBKR 11/30 官网会议出席预告第一档已只记不抬，本档再核未变，标续；INTC 无新官方稿；盘中价量不够抬。）
- `major_macro` = **false**（十月 PCE 与第三季度 GDP 二次估值已在 11/25 盘前 SHORT，本档官网稿未变，标续；GDPNow 2.9% / Updated Nov 25 / Next Dec 01 已在第四档 SHORT，本档无新打印点；11/27–11/30 理事会讲稿与货币政策新闻稿探测为 404，Fed press_all / monetary / speeches RSS 本档 200、本窗 0 条，H.15/H.8/H.4.1/CP/G.17 无本窗新印发；bcreg 门槛调整的联邦公报 11/30 正式刊登为已报节点的例行印发，标续；USTR 301 已补记/标续；11/30 Public Inspection count 仍为 46，与第三档相同、无新增条目；12/01 available_on count=0，12/01 documents count=0；感恩节休市、周五提前收盘与周一常规开市为已公布日历；盘中价量、期货、VIX、油价与外围媒体不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）
- `wake_parent` = **false**
- 盘中突发若需区间价量分析，可按既有口径手动重跑区间档；本档只做盘中新闻。

---

### 数据源与方法备注

- 触发 2026-11-30T17:40:29.986Z ≈ 12:40:29 ET / 01:40:29 HKT，较 :34 约晚 6 分 30 秒，**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，11:50–12:50 ET 11/30，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。本档新命中 11 条（均为 JPM 424B2 pricing supplement，11:57–12:31 ET），与上一档脚本截止 11:50 ET 无重叠，读取 67/67。
- 官方抓取去重 URL 200×64、403×17、404×145、500×2；另补 BEA GDP 二次估值正确路径、Nokia Utility Connect 官网稿、IBKR 官网新闻稿列表页、11/30 讲稿探测、Gomez/FCC 已知页与 PI/documents 12/01。SpaceX IR 已报稿与 PDF 另存 200，Last-Modified 未变；GDPNow、NYSE、Nasdaq 假期页 200。Exa 未用。CNBC 11/30 live/日页 404，改用 RSS。Fed press_all / monetary / speeches RSS 本档 200，本窗 0 条。Yahoo Finance MU 新闻 RSS 握手超时。
- 个股与指数 1 分钟已见 11/30 本档时刻成交（约 12:43/12:44 ET），不是 IB Gateway 估值；持仓股数为 10/10 快照。周五提前收盘、盘前 1 分钟、第一档约 09:43 ET、第二档约 10:49 ET 与第三档约 11:46 ET 仅作对照。Yahoo 78/78。期货最后棒约 12:34 ET，国债与 VIX 约 12:29 ET，已在正文标明，不编造更晚的棒。
- PCE/GDP、GDPNow 2.9%、FCC DA-26-1273、SpaceX IR Trump Account、USTR 301、Gomez 声明、bcreg 门槛调整（含 11/30 联邦公报刊登）、NOK Utility Connect 官网合同、IBKR 11/30 会议出席预告 → 本档标续或维持只记，勿再抬。11/30 PI count 仍为 46，无相对第三档的新增条目。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-01 约 01:50 HKT · #134 盘中新闻第四档（定时·部分降级·双机离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·11/30 周一常规完整交易日·SILENT） · 只读

---

# 盘中新闻（持仓+选股+关注）· 2026-11-30 周一第三档（常规完整交易日）

> 降级说明：ListMachines 约 00:45 HKT / 11:45 ET（2026-12-01）再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连**。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（盒子已刷新，`/tmp/finnhub_key.txt` 不存在；双机离线，未从钥匙串恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）符号 **78/78**。本档已开盘，持仓与主要指数均有 **周一 RTH 1 分钟成交**（最后棒约 **11:46 ET**），**不能把周五收盘、周五盘后 last、盘前 1 分钟、第一档约 09:43 ET 或第二档约 10:49 ET 的旧价写成现价**。EDGAR **67/67**，本档新命中 6（均为 JPM 424B2，10:51–11:35 ET），与上一档脚本截止 10:50 ET 无重叠；持仓 0。官方抓取去重 URL 合计 **200×61、403×19、404×146、500×2**（404 多数为联储 11/27–11/30 新闻稿/讲稿路径探测，以及 CNBC 11/30 live/日页等）；另补抓 BEA 三季度 GDP 二次估值正确路径、Nokia Utility Connect 官网稿与 IBKR 官网新闻稿列表页均为 200，12/01 联邦公报 documents 与 Public Inspection 亦为 200 且 **count=0**。CNBC live / 日页本档仍 **404**（改用 RSS）。Fed press_all RSS / 官方源本档 **404**，不把抓取失败写成「官方无更新」。Google News FOMC 检索本档 **429**，不伪造条数。`spacex.com/updates` 本档 **403**，IR 列表 / press-releases **404**，已报 Trump Account IR 页与 PDF 为 200。FCC 头条、DA-26-1273 PDF/TXT、授权文件页与 Gomez 声明页/附件本档均 **403**，不把 403 当成新节点。intel.com 新闻室首页本档 **200**，可见最新日期仍为 11/23；newsroom.intel.com / releases 仍 403。BLS 假期表、商务部新闻、普查新闻页 403。BEA 新闻稿索引页仍 404；初次 GDP 二次估值短路径 404，补用正确路径后 200。联邦公报 Public Inspection 带 `[is]` 的 11/30 路径仍为 500；Nasdaq Trader 日历页本档 **500**。`available_on=2026-11-28/11-29` 为 200 且 **count=0**，`available_on=2026-11-30` 本档为 200 且 **count=46**（上一档为 45；本窗新增 1 条 Unified Carrier Registration Plan 的 Sunshine Act 会议 Notice，filed 11:15 ET，预定 12/02 见报，不是重大宏观打印）；`available_on=2026-12-01` 为 200 且 **count=0**，12/01 正式刊发 documents 亦 **count=0**。IBKR `index.php?f=55551` 与 IR 入口本档 **403**；官网 [press-releases](https://www.interactivebrokers.com/en/general/about/press-releases.php) 列表页 200。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 第三档）· 运行时刻 2026-12-01 00:42 HKT / 11:42 ET
触发：2026-11-30T16:42:31.358Z ≈ 11:42:31 ET / 00:42:31 HKT，较 :34 约晚 **8 分 31 秒**，仍属盘中第三档（约 0–3 点 :34 HKT 的第一拍），**OBS-036 勿改 cron**。
窗口：11/30 约 **10:37/10:49 ET → 约 11:42/11:46 ET**（第二档窗口止于约 10:37/10:49 ET，脚本截止 10:50 ET；本档触发 11:42:31 ET，抓取约 11:46 ET，脚本截止 11:50 ET；已报事项标续，不重抬）。11/30 为感恩节与周五提前收盘后的**完整常规交易日**，09:30 ET 已开市。

行情口径：**2026-11-30 周一为完整常规交易日，不是休市，也不是提前收盘日**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 确认 **Thursday, November 26, 2026** 感恩节休市；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘（合资格期权 1:15 p.m.）。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同日 Closed，11/27 Early Close **1:00 p.m.**；表中无 11/30 假期。周五官方提前收盘对照不变：IBKR **78.23**、INTC **57.40**、NOK **7.58**、SPCX **133.59**。第一档约 **09:43 ET** 已报周一 RTH：IBKR **79.264（+1.32%）**、INTC **57.75（+0.61%）**、NOK **7.825（+3.23%）**、SPCX **134.997（+1.05%）**；指数道指 **50905.50（+0.26%）**、标普 500 **7326.19（+0.39%）**、纳斯达克综指 **24297.77（+0.70%）**。第二档约 **10:49 ET** 已报：IBKR **78.905（+0.86%）**，相对第一档约 **−0.45%**；INTC **58.57（+2.04%）**，相对第一档约 **+1.42%**；NOK **7.855（+3.63%）**，相对第一档约 **+0.38%**；SPCX **135.96（+1.77%）**，相对第一档约 **+0.71%**；指数道指 **50904.09（+0.25%）**，相对第一档约持平；标普 500 **7334.71（+0.51%）**；纳斯达克综指 **24362.45（+0.97%）**。**本档现价用周一 RTH 本档时刻成交**（Yahoo 1 分钟 includePrePost / regularMarket，约 **11:46 ET**），不是周五收盘、不是周五盘后 last，不是盘前 1 分钟，也不是第一档 09:43 ET 或第二档 10:49 ET 的旧价：IBKR **78.88（+0.83%）**，相对第二档约 **−0.03%**，区间 78.535–79.887，成交量 1,460,374；INTC **58.655（+2.19%）**，相对第二档约 **+0.15%**，区间 57.52–59.16，成交量 36,815,883；NOK **7.904（+4.27%）**，相对第二档约 **+0.62%**，区间 7.691–7.92，成交量 29,101,078；SPCX **135.62（+1.52%）**，相对第二档约 **−0.25%**，区间 130.06–137.22，成交量 42,735,674。指数现价约 11:46 ET：道指 **50780.62（+0.01%）**，相对第二档约 **−0.24%**；标普 500 **7322.86（+0.35%）**，相对第二档约 **−0.16%**；纳斯达克综指 **24320.654（+0.79%）**，相对第二档约 **−0.17%**，均为本档 RTH 棒。股指期货最后 1 分钟棒约 **11:36 ET**（早于触发 11:42:31 ET，**不编造更晚的棒**）：YM=F **50816（−0.01%）**，ES=F **7337.00（+0.39%）**，NQ=F **27008.25（+0.91%）**。十年期美债收益率约 **11:31 ET** 报 **4.970%**（相对 prev 4.936 约 +0.69%）。WTI **83.63（+0.66%）**、布伦特 **88.79（+0.84%）**，约 11:36 ET。VIX 约 **11:31 ET** 报 **23.05**（相对 prev 23.81 约 **−3.19%**，相对第二档 23.77 约 **−3.03%**）。黄金期货约 11:36 ET **3655.2（−0.36%）**。盘中价量、期货、VIX、油价与金价为普通波动，**不够抬**；alone 不够抬。区间分析可按既有口径手动重跑，本档只做盘中新闻。

上一档：同日 `reports/2026-11-30/intraday-news.md` 盘中第二档 **SILENT**（报告置顶追加提交 8399a43；state body d4a038f；tip body 85ed34f；tip 5c536ef；tip record 40c4e58；窗 11/30 约 09:38/09:50–10:37/10:49 ET）。同日第一档 **SILENT**（报告 commit bef9aa9；窗 11/30 约 08:37/08:50–09:38/09:43 ET）。同日盘前 `reports/2026-11-30/premarket-news.md` **SILENT**（commit cccb5c8）。同日 `reports/2026-11-28/intraday-range.md` 收盘后区间（基于 11/27 周五提前收盘·供 11/30 周一，**SILENT**；报告 commit 91b530f）。11/25 盘中第六档 SHORT（SpaceX IR Trump Account）；第五档 SHORT（FCC DA-26-1273）；第四档 SHORT（GDPNow 2.9%）；盘前 SHORT（BEA 10 月 PCE 与三季度 GDP 二次估值）。本窗已报事项标续，无新的抬升节点。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---|---:|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 64 只副本（sha256 `dad4b148…`，generated_at 2026-10-04），本档未现场复核 | 本地副本 | 64 | 见既有名单 |
| 关注 | 三台离线，HMAC 关注列表本档不可读；不以 11/25 05:20 HKT 缓存当作本档已读 | **暂不可用** | — | — |
| **去重合计** | — | — | **67** | 重叠：持仓∩选股 SPCX；关注不可用，不计入新票 |

---

## 1. 宏观与日历

- **交易日历再核（标续，不抬）**：NYSE / Nasdaq 官方页确认 11/26 感恩节休市、11/27 提前 13:00 ET 收盘、11/30 **常规全日**，与第一档、第二档相同。日历本身不是宏观打印。
- **【标续，不重抬】十月 PCE 与第三季度 GDP 二次估值**（已在 11/25 盘前 SHORT）。本档再核 BEA [Personal Income and Outlays, October 2026](https://www.bea.gov/news/2026/personal-income-and-outlays-october-2026) 与正确路径 [GDP (Second Estimate) and Corporate Profits, 3rd Quarter 2026](https://www.bea.gov/news/2026/gdp-second-estimate-and-corporate-profits-3rd-quarter-2026) 均为 200，未见本窗新印发。
- **【标续，不重抬】亚特兰大联储 GDPNow**：官网专页仍给出 **2026:Q4 现估值 2.9%**，**Updated: November 25, 2026**，下次 **December 01, 2026**，与第四档已 SHORT、其后各档（含今早盘前与第一档、第二档）再核的打印点一致。这是模型现估值，不是联储或 FOMC 的官方预测。本窗官网尚未变为 Updated Dec 01 或新的百分数。**标续、不重抬**。
- **联储**：11/27–11/30 货币政策 / 其他 / 执法 / bcreg 新闻稿探测均为 **404**；本档另探 11/30 主要理事讲稿路径亦全部 **404**。Fed press_all RSS / 官方源本档 **404**（如实记失败，不以该源断言「无更新」）。Fed monetary RSS 本窗 **0** 条；speeches RSS 本窗 **0** 条，可见最新讲稿仍为 11/25 Bowman。H.15、H.8、H.4.1 页面 Last Update 仍为 **November 27, 2026**；商业票据（CP）仍为 Data as of November 25 / Posted November 27；G.17 Last Update 仍为 **November 17, 2026**。**无本窗新的重大官方宏观打印**。
- **【标续，不重抬】bcreg 门槛调整**：联邦公报 11/30 公示 API **count=143**，与盘前及第一档、第二档相同；抽样仍可见 Truth in Lending、Consumer Leasing、Appraisals for Higher-Priced Mortgage Loans Exemption Threshold 等已报规则。这是已报 11/25 新闻稿的例行刊登，**不是新的宏观打印**。
- **USTR**：新闻稿列表仍可见 11/25 的 301 相关条目，未见本窗新的可引用官方稿。**续、不重抬**。
- **联邦公报 Public Inspection**：11/28、11/29 available_on **count=0**；**11/30 available_on 本档为 count=46**（上一档为 45）。新增 1 条为 Unified Carrier Registration Plan 的 Sunshine Act 会议 Notice（document 2026-24404，filed **2026-11-30T11:15:00-05:00**，预定 **2026-12-02** 见报；special_filings_updated_at 更新为 2026-11-30T11:15:00-05:00，regular_filings_updated_at 仍为 2026-11-30T08:45:00-05:00）。这是例行会议公告，**不是新的重大宏观打印**，只记不抬。其余 45 条仍为预定 **12/01** 见报的已记 Notice / Proposed Rule。`available_on=2026-12-01` 本档 **count=0**；12/01 正式刊发 documents 亦 **count=0**，未见本窗新的实质宏观印发。带 `[is]` 的 11/30 路径仍为 500。
- 盘中价量、股指期货、VIX、国债、原油与黄金的普通波动**不够抬**。CNBC RSS 本窗可见「Nvidia strengthens AI chip export controls as Jensen Huang heads to Congress」等媒体标题，不是官方宏观打印，只记不抬。Google News FOMC 检索本档 429，不把失败写成新事实。

---

## 2. 持仓与公司

- **EDGAR（本档窗 10:50–11:50 ET，新命中不含上一档已计入的 acceptance）**：读取 **67/67**，持仓 IBKR / INTC / NOK / SPCX **0** 条新申报。本档新命中 **6**，全部为选股侧 **JPM 424B2**（均为 pricing supplement，10:51、10:55、10:59、11:12、11:18、11:35 ET）。窗口起点 10:50 无与第二档边界重叠的申报，无需剔除。
- **【持仓】IBKR**：本窗 **无 8-K**，持仓 EDGAR 0。官网新闻稿列表再核 200，置顶仍是第一档已记的 **November 30, 2026** 条目：董事长 Thomas Peterffy 将于 **12 月 8 日 10:00 a.m. ET** 出席高盛金融服务会议。这是例行会议出席预告，**不是 8-K 或监管决定**，第一档已只记不抬、第二档已标续，本档**标续、不重抬**。Yahoo 本窗 IBKR 标题 0；Google News 可见 CNBC 对 Steve Sosnick 的市场评论转述，不是发行人官网硬声明，只记不抬。约 11:46 ET Yahoo RTH **78.88（+0.83%）**，相对第二档 78.905 约 **−0.03%**。价量不够抬。
- **【持仓】INTC**：本窗 **无 8-K**，持仓 EDGAR 0。intel.com 新闻室首页 200，可见最新日期仍为 **11/23**，无本窗新官方稿；newsroom.intel.com / releases 本档 403，不把 403 当成新节点。Yahoo 本窗标题为第三方研究/评论，无发行人官网硬声明。约 11:46 ET Yahoo RTH **58.655（+2.19%）**，相对第二档 58.57 约 **+0.15%**。价量不够抬。
- **【持仓】NOK**：本窗 **无 8-K**，持仓 EDGAR 0。本档再取官网稿 [Nokia 与 Utility Connect 达成多年期协议，在 450 MHz 频段现代化荷兰关键网络](https://www.nokia.com/newsroom/nokia-and-utility-connect-agree-multi-year-deal-to-modernize-the-netherlands-critical-networks-on-450-mhz-band/) 为 200，正文仍是 Espoo，**30 November 2026 | 09:00 AM Europe/Amsterdam ≈ 03:00 ET**（落在盘前窗），未变；**无新的 8-K 或监管决定，标续只记、不抬**。Yahoo 本窗可见欧洲 ADR 行情综述，不是发行人官网硬声明。关注列表本档暂不可用。约 11:46 ET Yahoo RTH **7.904（+4.27%）**，相对第二档 7.855 约 **+0.62%**。价量不够抬。
- **【持仓】SPCX**：本窗 **无 8-K**，持仓 EDGAR 0。
  - **续 · SpaceX IR「向每份有效 Trump Account 出资一股新发行 A 类普通股」**：已在 **11/25 盘中第六档 SHORT**。本档再核官方稿 [IR 发布页](https://ir.spacex.com/updates/releases-details/2026/SpaceX-to-Invest-in-the-Next-Generation-of-Americans-2026-r_LYQ5cH94/default.aspx) 与 [官方 PDF](https://s21.q4cdn.com/184289198/files/doc_news/2026/Nov/25/SpaceX-to-Invest-in-the-Next-Generation-of-Americans.pdf) 均为 **200**；`datePublished` / `dateModified` 仍为 **2026-11-25T08:30:00Z**；PDF `Last-Modified` 仍为 **2026-11-25 19:15:25 GMT**，与上档相同。**标续、不重抬**。
  - **续 · FCC 官方部分授权 SpaceX Orbital Data Center / Starmind（DA-26-1273）**：已在 **11/25 盘中第五档 SHORT**。本档 FCC 头条、附件 PDF/TXT、授权文件页与 Gomez 声明页/附件均 **403**，未能再取原文或再核哈希；未见本窗新的可引用官方稿。媒体复述只记不抬。**标续、不重抬**。
  - 本窗 Yahoo / Google News 仍有 Tesla/SpaceX 并购传闻、Starlink / 伊朗相关媒体续闻（例如转述 SpaceX 否认邮报报道、TheStreet 等标题），**无 IR / 8-K 可核**，只记不抬。约 11:46 ET Yahoo RTH **135.62（+1.52%）**，相对第二档 135.96 约 **−0.25%**。价量与媒体续闻不够抬。

---

## 3. 选股摘记（不抬持仓）

- 本窗 EDGAR 新命中均为 JPM 424B2 例行定价补充文件，不是持仓发行人申报，不抬。
- 选股侧本档约 11:46 ET 波动较大者还包括 NBIS **97.524（+9.01%）**、CRWV **47.775（+8.21%）**、BE **175.11（+7.42%）**、MU **689.46（+6.57%）**、GOOGL **289.91（+5.44%）**；SNDK 本档 **89.28（+4.59%）**。只记不抬持仓。
- 媒体侧可见黄仁勋国会听证与出口管制相关标题等，不是持仓官网硬声明。黄仁勋职务相关官方 8-K 已 SHORT = **续**。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明：EDGAR 持仓新申报 0；SpaceX IR Trump Account 与 PDF Last-Modified 未变，已 SHORT，标续；FCC DA-26-1273 与 Gomez 声明本档 403、无新可引用官方节点，标续；Tesla/SpaceX 并购传闻与 Starlink/伊朗媒体续闻无新官方节点，只记不抬；NOK Utility Connect 官网合同已在盘前只记，本档再核未变，标续；IBKR 11/30 官网会议出席预告第一档已只记不抬，本档再核未变，标续；INTC 无新官方稿；盘中价量不够抬。）
- `major_macro` = **false**（十月 PCE 与第三季度 GDP 二次估值已在 11/25 盘前 SHORT，本档官网稿未变，标续；GDPNow 2.9% / Updated Nov 25 / Next Dec 01 已在第四档 SHORT，本档无新打印点；11/27–11/30 理事会讲稿与货币政策新闻稿探测为 404，Fed press_all 本档 404，monetary/speeches 本窗 0 条，H.15/H.8/H.4.1/CP/G.17 无本窗新印发；bcreg 门槛调整的联邦公报 11/30 正式刊登为已报节点的例行印发，标续；USTR 301 已补记/标续；11/30 Public Inspection count 由 45 增至 46，新增为 Unified Carrier Registration Plan 的 Sunshine Act 会议 Notice（预定 12/02 见报），不是新的 PCE/利率决议；12/01 available_on count=0，12/01 documents count=0；感恩节休市、周五提前收盘与周一常规开市为已公布日历；盘中价量、期货、VIX、油价与外围媒体不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）
- `wake_parent` = **false**
- 盘中突发若需区间价量分析，可按既有口径手动重跑区间档；本档只做盘中新闻。

---

### 数据源与方法备注

- 触发 2026-11-30T16:42:31.358Z ≈ 11:42:31 ET / 00:42:31 HKT，较 :34 约晚 8 分 31 秒，**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，10:50–11:50 ET 11/30，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。本档新命中 6 条（均为 JPM 424B2 pricing supplement，10:51–11:35 ET），与上一档脚本截止 10:50 ET 无重叠，读取 67/67。
- 官方抓取去重 URL 200×61、403×19、404×146、500×2；另补 BEA GDP 二次估值正确路径、Nokia Utility Connect 官网稿、IBKR 官网新闻稿列表页、11/30 讲稿探测、Gomez/FCC 已知页与 PI/documents 12/01。SpaceX IR 已报稿与 PDF 另存 200，Last-Modified 未变；GDPNow、NYSE、Nasdaq 假期页 200。Exa 未用。CNBC 11/30 live/日页 404，改用 RSS。Fed press_all 本档 404；Google News FOMC 检索 429。
- 个股与指数 1 分钟已见 11/30 本档时刻成交（约 11:46 ET），不是 IB Gateway 估值；持仓股数为 10/10 快照。周五提前收盘、盘前 1 分钟、第一档约 09:43 ET 与第二档约 10:49 ET 仅作对照。Yahoo 78/78。期货最后棒约 11:36 ET，国债与 VIX 约 11:31 ET，已在正文标明，不编造更晚的棒。
- PCE/GDP、GDPNow 2.9%、FCC DA-26-1273、SpaceX IR Trump Account、USTR 301、Gomez 声明、bcreg 门槛调整（含 11/30 联邦公报刊登）、NOK Utility Connect 官网合同、IBKR 11/30 会议出席预告 → 本档标续或维持只记，勿再抬。11/30 PI count 45→46 的新增会议 Notice 只记不抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-01 约 00:55 HKT · #134 盘中新闻第三档（定时·部分降级·双机离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·11/30 周一常规完整交易日·SILENT） · 只读

---

# 盘中新闻（持仓+选股+关注）· 2026-11-30 周一第二档（常规完整交易日）

> 降级说明：ListMachines 约 23:43 HKT 再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连**。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（盒子已刷新，`/tmp/finnhub_key.txt` 不存在；双机离线，未从钥匙串恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）符号 **78/78**。本档已开盘，持仓与主要指数均有 **周一 RTH 1 分钟成交**（最后棒约 **10:49 ET**），**不能把周五收盘、周五盘后 last、盘前 1 分钟或第一档约 09:43 ET 的旧价写成现价**。EDGAR **67/67**，本档新命中 11（均为 JPM 424B2，09:46–10:39 ET），另有 1 条 09:38 ET 的 JPM 424B2 与第一档边界重叠、不重复计入；持仓 0。官方页主脚本合计 **200×43、403×15、404×35、500×1**；另补抓 BEA 三季度 GDP 二次估值正确路径、Nokia Utility Connect 官网稿与 IBKR 官网新闻稿列表页均为 200。CNBC live / 日页本档仍 **404**（改用 RSS）。`spacex.com/updates` 本档 **403**，IR 列表 / press-releases **404**，已报 Trump Account IR 页与 PDF 为 200。FCC 头条、DA-26-1273 PDF/TXT、授权文件页与 Gomez 声明页/附件本档均 **403**，不把 403 当成新节点。intel.com 新闻室首页主脚本初取 **403**，补取 **200**，可见最新日期仍为 11/23；newsroom.intel.com / releases 仍 403。BLS 假期表、商务部新闻、普查新闻页 403。BEA 新闻稿索引页仍 404；初次 GDP 二次估值短路径 404，补用正确路径后 200。联邦公报 Public Inspection 带 `[is]` 的 11/30 路径仍为 500；`available_on=2026-11-28/11-29` 为 200 且 **count=0**，`available_on=2026-11-30` 本档为 200 且 **count=45**（与第一档相同，预定 12/01 见报的例行 Notice / Proposed Rule）；`available_on=2026-12-01` 为 200 且 **count=0**。IBKR `index.php?f=55551` 与 IR 入口本档 **403**；官网 [press-releases](https://www.interactivebrokers.com/en/general/about/press-releases.php) 列表页 200。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 第二档；timing exact / lateMinutes 0）· 运行时刻 2026-11-30 23:37 HKT / 10:37 ET
触发：2026-11-30T15:37:40.981Z ≈ 10:37:40 ET / 23:37:40 HKT，较 :34 约晚 **3 分 41 秒**，仍属盘中第二档（约 22–23 点 :34 HKT 的第二拍），**OBS-036 勿改 cron**。
窗口：11/30 约 **09:38/09:50 ET → 约 10:37/10:49 ET**（第一档窗口止于约 09:38/09:43 ET，脚本截止 09:50 ET；本档触发 10:37:40 ET，抓取约 10:49 ET，脚本截止 10:50 ET；已报事项标续，不重抬）。11/30 为感恩节与周五提前收盘后的**完整常规交易日**，09:30 ET 已开市。

行情口径：**2026-11-30 周一为完整常规交易日，不是休市，也不是提前收盘日**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 确认 **Thursday, November 26, 2026** 感恩节休市；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘（合资格期权 1:15 p.m.）。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同日 Closed，11/27 Early Close **1:00 p.m.**；表中无 11/30 假期。周五官方提前收盘对照不变：IBKR **78.23**、INTC **57.40**、NOK **7.58**、SPCX **133.59**。第一档约 **09:43 ET** 已报周一 RTH：IBKR **79.264（+1.32%）**、INTC **57.75（+0.61%）**、NOK **7.825（+3.23%）**、SPCX **134.997（+1.05%）**；指数道指 **50905.50（+0.26%）**、标普 500 **7326.19（+0.39%）**、纳斯达克综指 **24297.77（+0.70%）**。**本档现价用周一 RTH 本档时刻成交**（Yahoo 1 分钟 includePrePost / regularMarket，约 **10:49 ET**），不是周五收盘、不是周五盘后 last，不是盘前 1 分钟，也不是第一档 09:43 ET 的旧价：IBKR **78.905（+0.86%）**，相对第一档约 **−0.45%**，区间 78.55–79.887，成交量 1,120,050；INTC **58.57（+2.04%）**，相对第一档约 **+1.42%**，区间 57.52–58.935，成交量 26,391,852；NOK **7.855（+3.63%）**，相对第一档约 **+0.38%**，区间 7.691–7.88，成交量 16,062,691；SPCX **135.96（+1.77%）**，相对第一档约 **+0.71%**，区间 130.06–137.22，成交量 35,516,492。指数现价约 10:49 ET：道指 **50904.09（+0.25%）**，相对第一档约 **持平（−0.003%）**；标普 500 **7334.71（+0.51%）**，相对第一档约 **+0.12%**；纳斯达克综指 **24362.45（+0.97%）**，相对第一档约 **+0.27%**，均为本档 RTH 棒。股指期货最后 1 分钟棒约 **10:39 ET**：YM=F **50886（+0.13%）**，ES=F **7338.00（+0.41%）**，NQ=F **27010.50（+0.92%）**。十年期美债收益率约 **10:34 ET** 报 **4.974%**（相对 prev 约 +0.77%）。WTI **84.33（+1.50%）**、布伦特 **89.33（+1.45%）**，约 10:39 ET。VIX 约 **10:34 ET** 报 **23.77**（相对 prev 23.81 约 **−0.17%**）。黄金期货约 10:39 ET **3661.9（−0.18%）**。盘中价量、期货、VIX、油价与金价为普通波动，**不够抬**。区间分析可按既有口径手动重跑，本档只做盘中新闻。

上一档：同日 `reports/2026-11-30/intraday-news.md` 盘中第一档 **SILENT**（报告 commit bef9aa9；state body 89d59ca；tip body 268b20c；tip ee16077；tip record c3c2bab；窗 11/30 约 08:37/08:50–09:38/09:43 ET）。同日盘前 `reports/2026-11-30/premarket-news.md` **SILENT**（commit cccb5c8）。同日 `reports/2026-11-28/intraday-range.md` 收盘后区间（基于 11/27 周五提前收盘·供 11/30 周一，**SILENT**；报告 commit 91b530f）。11/25 盘中第六档 SHORT（SpaceX IR Trump Account）；第五档 SHORT（FCC DA-26-1273）；第四档 SHORT（GDPNow 2.9%）；盘前 SHORT（BEA 10 月 PCE 与三季度 GDP 二次估值）。本窗已报事项标续，无新的抬升节点。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---|---:|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 64 只副本（sha256 `dad4b148…`，generated_at 2026-10-04），本档未现场复核 | 本地副本 | 64 | 见既有名单 |
| 关注 | 三台离线，HMAC 关注列表本档不可读；不以 11/25 05:20 HKT 缓存当作本档已读 | **暂不可用** | — | — |
| **去重合计** | — | — | **67** | 重叠：持仓∩选股 SPCX；关注不可用，不计入新票 |

---

## 1. 宏观与日历

- **交易日历再核（标续，不抬）**：NYSE / Nasdaq 官方页确认 11/26 感恩节休市、11/27 提前 13:00 ET 收盘、11/30 **常规全日**，与第一档相同。日历本身不是宏观打印。
- **【标续，不重抬】十月 PCE 与第三季度 GDP 二次估值**（已在 11/25 盘前 SHORT）。本档再核 BEA [Personal Income and Outlays, October 2026](https://www.bea.gov/news/2026/personal-income-and-outlays-october-2026) 与正确路径 [GDP (Second Estimate) and Corporate Profits, 3rd Quarter 2026](https://www.bea.gov/news/2026/gdp-second-estimate-and-corporate-profits-3rd-quarter-2026) 均为 200，未见本窗新印发。
- **【标续，不重抬】亚特兰大联储 GDPNow**：官网专页仍给出 **2026:Q4 现估值 2.9%**，**Updated: November 25, 2026**，下次 **December 01, 2026**，与第四档已 SHORT、其后各档（含今早盘前与第一档）再核的打印点一致。这是模型现估值，不是联储或 FOMC 的官方预测。**标续、不重抬**。
- **联储**：11/27–11/30 货币政策 / 其他 / 执法 / bcreg 新闻稿探测均为 **404**；本档另探 11/30 主要理事讲稿路径（Powell、Williams、Warsh、Jefferson、Kashkari、Waller、Bowman、Cook、Hammack、Musalem、Schmid、Barr）亦全部 **404**。Fed press_all / monetary / speeches RSS 本窗 **0** 条。RSS 可见最新新闻稿仍停在 11/25 门槛调整两则，最新讲稿仍为 11/25 Bowman。H.15、H.8、H.4.1 页面 Last Update 仍为 **November 27, 2026**；商业票据（CP）仍为 Data as of November 25 / Posted November 27；G.17 仍为 11 月中下旬已报印发。**无本窗新的重大官方宏观打印**。
- **【标续，不重抬】bcreg 门槛调整**：联邦公报 11/30 公示 API **count=143**，与盘前及第一档相同；抽样仍可见 Truth in Lending、Consumer Leasing、Appraisals for Higher-Priced Mortgage Loans Exemption Threshold 等已报规则。这是已报 11/25 新闻稿的例行刊登，**不是新的宏观打印**。
- **USTR**：新闻稿列表仍可见 11/25 的 301 相关条目，未见本窗新的可引用官方稿。**续、不重抬**。
- **联邦公报 Public Inspection**：11/28、11/29 available_on **count=0**；**11/30 available_on 仍为 count=45**（预定 **12/01** 见报；抽样为 ICTS 个案决定、NAGPRA 清单等 Notice 42 条，另有 3 条 Proposed Rule；regular_filings_updated_at 仍为 2026-11-30T08:45:00-05:00），与第一档相同，**仍不是新的重大宏观打印**，只记不抬。`available_on=2026-12-01` 本档 **count=0**。带 `[is]` 的 11/30 路径仍为 500。
- 盘中价量、股指期货、VIX、国债、原油与黄金的普通波动**不够抬**。CNBC RSS 本窗可见 Anthropic 训练推迟、黄仁勋国会听证预告、油价月跌等媒体标题，不是官方宏观打印，只记不抬。

---

## 2. 持仓与公司

- **EDGAR（本档窗 09:38–10:50 ET，新命中以 09:50 后/未在第一档计入者为准）**：读取 **67/67**，持仓 IBKR / INTC / NOK / SPCX **0** 条新申报。本档新命中 **11**，全部为选股侧 **JPM 424B2**（10 条 pricing supplement + 1 条 preliminary pricing supplement，09:46–10:39 ET）。窗口起点 09:38 另有 1 条与第一档边界重叠的 JPM 424B2（accession 0001213900-26-124723），不重复计入新命中。
- **【持仓】IBKR**：本窗 **无 8-K**，持仓 EDGAR 0。官网新闻稿列表再核 200，置顶仍是第一档已记的 **November 30, 2026** 条目：董事长 Thomas Peterffy 将于 **12 月 8 日 10:00 a.m. ET** 出席高盛金融服务会议。这是例行会议出席预告，**不是 8-K 或监管决定**，第一档已只记不抬，本档**标续、不重抬**。Yahoo / Google News 本窗 IBKR 标题 0。约 10:49 ET Yahoo RTH **78.905（+0.86%）**，相对第一档 79.264 约 **−0.45%**。价量不够抬。
- **【持仓】INTC**：本窗 **无 8-K**，持仓 EDGAR 0。intel.com 新闻室首页补取 200，可见最新日期仍为 **11/23**，无本窗新官方稿；newsroom.intel.com / releases 本档 403，不把 403 当成新节点。Yahoo 本窗标题多为行业研究报告与内存股跟涨，无发行人官网硬声明。约 10:49 ET Yahoo RTH **58.57（+2.04%）**，相对第一档 57.75 约 **+1.42%**。价量不够抬。
- **【持仓】NOK**：本窗 **无 8-K**，持仓 EDGAR 0。本档再取官网稿 [Nokia 与 Utility Connect 达成多年期协议，在 450 MHz 频段现代化荷兰关键网络](https://www.nokia.com/newsroom/nokia-and-utility-connect-agree-multi-year-deal-to-modernize-the-netherlands-critical-networks-on-450-mhz-band/) 为 200，正文仍是 Espoo，**30 November 2026 | 09:00 AM Europe/Amsterdam ≈ 03:00 ET**（落在盘前窗），未变；**无新的 8-K 或监管决定，标续只记、不抬**。Yahoo / Google News 本窗 NOK 标题 0。关注列表本档暂不可用。约 10:49 ET Yahoo RTH **7.855（+3.63%）**，相对第一档 7.825 约 **+0.38%**。价量不够抬。
- **【持仓】SPCX**：本窗 **无 8-K**，持仓 EDGAR 0。
  - **续 · SpaceX IR「向每份有效 Trump Account 出资一股新发行 A 类普通股」**：已在 **11/25 盘中第六档 SHORT**。本档再核官方稿 [IR 发布页](https://ir.spacex.com/updates/releases-details/2026/SpaceX-to-Invest-in-the-Next-Generation-of-Americans-2026-r_LYQ5cH94/default.aspx) 与 [官方 PDF](https://s21.q4cdn.com/184289198/files/doc_news/2026/Nov/25/SpaceX-to-Invest-in-the-Next-Generation-of-Americans.pdf) 均为 **200**；`datePublished` / `dateModified` 仍为 **2026-11-25T08:30:00Z**；PDF `Last-Modified` 仍为 **2026-11-25 19:15:25 GMT**，与上档相同。**标续、不重抬**。
  - **续 · FCC 官方部分授权 SpaceX Orbital Data Center / Starmind（DA-26-1273）**：已在 **11/25 盘中第五档 SHORT**。本档 FCC 头条、附件 PDF/TXT、授权文件页与 Gomez 声明页/附件均 **403**，未能再取原文或再核哈希；未见本窗新的可引用官方稿。媒体复述只记不抬。**标续、不重抬**。
  - 本窗 Yahoo / Google News 仍有 Tesla/SpaceX 并购传闻、Starlink / 伊朗相关媒体续闻（例如转述 SpaceX 指责华盛顿邮报报道不实），**无 IR / 8-K 可核**，只记不抬。约 10:49 ET Yahoo RTH **135.96（+1.77%）**，相对第一档 134.997 约 **+0.71%**。价量与媒体续闻不够抬。

---

## 3. 选股摘记（不抬持仓）

- 本窗 EDGAR 新命中均为 JPM 424B2 例行定价补充文件，不是持仓发行人申报，不抬。
- 选股侧本档约 10:49 ET 波动较大者还包括 NBIS **95.43（+6.67%）**、CRWV **46.95（+6.34%）**、MU **683.93（+5.72%）**、GOOGL **287.68（+4.63%）**；第一档曾记 SNDK 约 09:43 ET **93.38（+9.40%）**，本档回落至 **88.50（+3.68%）**。只记不抬持仓。
- 媒体侧可见黄仁勋国会听证预告、Anthropic 训练推迟等，不是持仓官网硬声明。黄仁勋职务相关官方 8-K 已 SHORT = **续**。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明：EDGAR 持仓新申报 0；SpaceX IR Trump Account 与 PDF Last-Modified 未变，已 SHORT，标续；FCC DA-26-1273 与 Gomez 声明本档 403、无新可引用官方节点，标续；Tesla/SpaceX 并购传闻与 Starlink/伊朗媒体续闻无新官方节点，只记不抬；NOK Utility Connect 官网合同已在盘前只记，本档再核未变，标续；IBKR 11/30 官网会议出席预告第一档已只记不抬，本档再核未变，标续；INTC 无新官方稿；盘中价量不够抬。）
- `major_macro` = **false**（十月 PCE 与第三季度 GDP 二次估值已在 11/25 盘前 SHORT，本档官网稿未变，标续；GDPNow 2.9% / Updated Nov 25 / Next Dec 01 已在第四档 SHORT，本档无新打印点；11/27–11/30 理事会讲稿与货币政策新闻稿探测为 404，Fed RSS 0 条，H.15/H.8/H.4.1/CP/G.17 无本窗新印发；bcreg 门槛调整的联邦公报 11/30 正式刊登为已报节点的例行印发，标续；USTR 301 已补记/标续；11/30 Public Inspection count=45 仍为预定 12/01 见报的例行稿，12/01 available_on count=0，不是新的 PCE/利率决议；感恩节休市、周五提前收盘与周一常规开市为已公布日历；盘中价量、期货、VIX、油价与外围媒体不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）
- `wake_parent` = **false**
- 盘中突发若需区间价量分析，可按既有口径手动重跑区间档；本档只做盘中新闻。

---

### 数据源与方法备注

- 触发 2026-11-30T15:37:40.981Z ≈ 10:37:40 ET / 23:37:40 HKT，较 :34 约晚 3 分 41 秒，**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，09:38–10:50 ET 11/30，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。本档新命中 11 条（均为 JPM 424B2，09:46–10:39 ET），另 1 条 09:38 与第一档重叠不重复计，读取 67/67。
- 官方抓取主脚本合计 200×43、403×15、404×35、500×1；另补 BEA GDP 二次估值正确路径、Nokia Utility Connect 官网稿、IBKR 官网新闻稿列表页、11/30 讲稿探测、Gomez/FCC 已知页与 PI 12/01。SpaceX IR 已报稿与 PDF 另存 200，Last-Modified 未变；GDPNow、NYSE、Nasdaq 假期页 200。Exa 未用。CNBC 11/30 live/日页 404，改用 RSS。
- 个股与指数 1 分钟已见 11/30 本档时刻成交（约 10:49 ET），不是 IB Gateway 估值；持仓股数为 10/10 快照。周五提前收盘、盘前 1 分钟与第一档约 09:43 ET 仅作对照。Yahoo 78/78。期货最后棒约 10:39 ET，国债与 VIX 约 10:34 ET，已在正文标明，不编造更晚的棒。
- PCE/GDP、GDPNow 2.9%、FCC DA-26-1273、SpaceX IR Trump Account、USTR 301、Gomez 声明、bcreg 门槛调整（含 11/30 联邦公报刊登）、NOK Utility Connect 官网合同、IBKR 11/30 会议出席预告 → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-11-30 约 23:56 HKT · #134 盘中新闻第二档（定时·部分降级·双机离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·11/30 周一常规完整交易日·SILENT） · 只读

---

# 盘中新闻（持仓+选股+关注）· 2026-11-30 周一第一档（常规完整交易日）

> 降级说明：ListMachines 约 22:40 HKT 再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连**。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（盒子已刷新，`/tmp/finnhub_key.txt` 不存在；双机离线，未从钥匙串恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）符号 **78/78**。本档已开盘，持仓与主要指数均有 **周一 RTH 1 分钟成交**（最后棒约 **09:43 ET**），**不能把周五收盘、周五盘后 last 或盘前 1 分钟价写成现价**。EDGAR **67/67**，命中 5（均为 JPM 424B2），持仓 0。官方页主脚本合计 **200×46、403×12、404×35、500×1**；另补抓 BEA 三季度 GDP 二次估值正确路径、Nokia Utility Connect 官网稿与 IBKR 官网新闻稿列表页均为 200。CNBC live / 日页本档 **404**（改用 RSS）。`spacex.com/updates` 本档 **403**，IR 列表 / press-releases **404**，已报 Trump Account IR 页与 PDF 为 200。FCC 头条、DA-26-1273 PDF 与 Gomez 声明页本档均 **403**，不把 403 当成新节点。newsroom.intel.com / releases 403；intel.com 新闻室首页 200，可见最新日期仍为 11/23。BLS 假期表、商务部新闻、普查新闻页 403。BEA 新闻稿索引页仍 404；初次 GDP 二次估值短路径 404，补用正确路径后 200。联邦公报 Public Inspection 带 `[is]` 的 11/30 路径仍为 500；`available_on=2026-11-28/11-29` 为 200 且 **count=0**，`available_on=2026-11-30` 本档为 200 且 **count=45**（预定 12/01 见报的例行 Notice / Proposed Rule）。IBKR `index.php?f=55551` 新闻稿入口本档 HTTP 200 但正文为软 404；官网 [press-releases](https://www.interactivebrokers.com/en/general/about/press-releases.php) 列表页 200。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 第一档；timing exact / lateMinutes 0）· 运行时刻 2026-11-30 22:38 HKT / 09:38 ET
触发：2026-11-30T14:38:09.529Z ≈ 09:38:09 ET / 22:38:09 HKT，较 :34 约晚 **4 分 9 秒**，仍属盘中第一档（约 22–23 点 :34 HKT），**OBS-036 勿改 cron**。
窗口：11/30 约 **08:37/08:50 ET → 约 09:38/09:43 ET**（盘前档窗口止于约 08:37/脚本截止 08:50 ET；本档触发 09:38:09 ET，抓取约 09:43 ET 起，脚本截止 09:50 ET；已报事项标续，不重抬）。11/30 为感恩节与周五提前收盘后的**完整常规交易日**，09:30 ET 已开市。

行情口径：**2026-11-30 周一为完整常规交易日，不是休市，也不是提前收盘日**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 确认 **Thursday, November 26, 2026** 感恩节休市；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘（合资格期权 1:15 p.m.）。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同日 Closed，11/27 Early Close **1:00 p.m.**；表中无 11/30 假期。周五官方提前收盘对照不变：IBKR **78.23**、INTC **57.40**、NOK **7.58**、SPCX **133.59**。盘前档已报周一盘前 1 分钟：IBKR **78.9449**（08:21 ET，相对周五收约 +0.91%）、INTC **58.0545**（08:43 ET，约 +1.14%）、NOK **7.71**（08:42 ET，约 +1.72%）、SPCX **130.4529**（08:43 ET，约 −2.35%）。**本档现价用周一 RTH 成交**（Yahoo 1 分钟 includePrePost / regularMarket，约 **09:43 ET**），不是周五收盘、不是周五盘后 last，也不是盘前 1 分钟价：IBKR **79.264（+1.32%）**，相对盘前约 **+0.40%**，区间 78.70–79.887，成交量 182,080；INTC **57.75（+0.61%）**，相对盘前约 **−0.52%**，区间 57.71–58.935，成交量 9,602,861；NOK **7.825（+3.23%）**，相对盘前约 **+1.49%**，区间 7.691–7.88，成交量 6,830,387；SPCX **134.997（+1.05%）**，相对盘前约 **+3.48%**（自盘前回升），区间 130.06–136.38，成交量 16,483,597。指数现价约 09:43 ET：道指 **50905.50（+0.26%）**，标普 500 **7326.19（+0.39%）**，纳斯达克综指 **24297.77（+0.70%）**，均为本档 RTH 棒，不是周五收盘。股指期货最后 1 分钟棒约 **09:33 ET**：YM=F **50938（+0.23%）**，ES=F **7347.50（+0.54%）**，NQ=F **27023（+0.96%）**。十年期美债收益率约 **09:28 ET** 报 **4.944%**（相对 prev 4.936 约 +0.16%），本档未见 09:30 后的 1 分钟棒，不以更晚时刻编造。WTI **84.63（+1.87%）**、布伦特 **89.46（+1.60%）**，约 09:33 ET。VIX 约 **09:25 ET** 报 **23.60**（相对 prev 23.81 约 **−0.88%**），同样未见开盘后 1 分钟棒。黄金期货约 09:33 ET **3646.1（−0.61%）**。开盘价量、期货、VIX、油价与金价为普通波动，**不够抬**。区间分析可按既有口径手动重跑，本档只做盘中新闻。

上一档：`reports/2026-11-30/premarket-news.md` 盘前新闻 **SILENT**（报告 commit cccb5c8；state body 57f3bfa；tip body d2eb20c；tip 35d247e；tip record 673d3a0；窗 11/27 约 17:00–11/30 约 08:37/08:50 ET）。同日 `reports/2026-11-28/intraday-range.md` 收盘后区间（基于 11/27 周五提前收盘·供 11/30 周一，**SILENT**；报告 commit 91b530f）。上一档盘中新闻为 11/27 第六档（感恩节次日提前收盘后的盘后窗，**SILENT**）。11/25 盘中第六档 SHORT（SpaceX IR Trump Account）；第五档 SHORT（FCC DA-26-1273）；第四档 SHORT（GDPNow 2.9%）；盘前 SHORT（BEA 10 月 PCE 与三季度 GDP 二次估值）。本窗已报事项标续，无新的抬升节点。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---|---:|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 64 只副本（sha256 `dad4b148…`，generated_at 2026-10-04），本档未现场复核 | 本地副本 | 64 | 见既有名单 |
| 关注 | 三台离线，HMAC 关注列表本档不可读；不以 11/25 05:20 HKT 缓存当作本档已读 | **暂不可用** | — | — |
| **去重合计** | — | — | **67** | 重叠：持仓∩选股 SPCX；关注不可用，不计入新票 |

---

## 1. 宏观（本窗；官方节点优先）

- **交易日历（官方再核，写入口径而非短推）**：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 再确认 **Thursday, November 26, 2026** 感恩节休市（表内 `***`）；脚注写明 **Friday, November 27, 2026** 提前于 **1:00 p.m. ET** 收盘（合资格期权 1:15 p.m.）。[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule)：**Thanksgiving Day November 26, 2026 Closed**；**Early Close November 27, 2026 1:00 p.m.**。表中无 11/30 假期。今日为完整常规交易日、09:30 ET 已开市，是已知日历，**不够抬**。
- **【标续，不重抬】美国经济分析局：10 月 PCE 与 2026 年三季度 GDP 第二次估值**。已在 11/25 盘前 SHORT。本档再取 PCE 解禁稿与首页均为 200；GDP 二次估值初次短路径 404，补用正确路径 [gdp-second-estimate-and-corporate-profits-3rd-quarter-2026](https://www.bea.gov/news/2026/gdp-second-estimate-and-corporate-profits-3rd-quarter-2026) 为 200，仍为解禁 **8:30 a.m. EST, Wednesday, November 25, 2026**（BEA 26–50），实际 GDP 折年率 **4.3%**。BEA 新闻稿索引页本档仍 **404**。未见本窗新印发。**续、不重抬**。
- **【标续，不重抬】亚特兰大联储 GDPNow**：官网专页仍给出 **2026:Q4 现估值 2.9%**，**Updated: November 25, 2026**，下次 **December 01, 2026**，与第四档已 SHORT、其后各档（含今早盘前）再核的打印点一致。这是模型现估值，不是联储或 FOMC 的官方预测。**标续、不重抬**。
- **【标续，不重抬】联储 / CFPB / OCC：2027 年消费信贷与租赁门槛例行调整**（bcreg20261125a/b，解禁 11/25）。已在 11/26 盘前补记、不抬。本档 Fed press_all 最新仍是这两份 11/25 稿；11/27–11/30 理事会讲稿、货币政策/其他/执法/bcreg 新闻稿探测均为 **404**。联邦公报 **11/30** 刊登对应正式规则，这是已报 11/25 新闻稿的例行公报印发，**不是新的利率决议或宏观数据节点**。**续、不重抬**。
- **【标续，不重抬】USTR 11/25 官网稿**（14 个经济体 301 调查认定与拟议应对；巴西既有 301 行动征求意见；另有中美 Board of Trade 农业工作组第一次会议 readout）。本档再取新闻列表仍为这几份 11/25 节点，**未见本窗新稿**。仅媒体跟进不够抬。
- **联储官网**：本窗 Fed press_all / monetary / speeches RSS **0** 条。最新新闻稿仍为 11/25 门槛调整，最新讲稿仍为 11/25 Bowman，均在本窗之前。H.15 / H.8 / H.4.1 / CP 最近印发仍为 **11/27**，G.17 最近印发仍为 **11/17**，本窗无新统计印发。11 月日历页只见到感恩节当日统计改在 11/27 发布的既有说明，未见 11/30 新的重大打印点。无新的重大官方宏观打印。
- **联邦公报**：11/28、11/29（周末）公示 API **count=0**。11/30 公示 API **count=143**，与盘前档已见计数相同，抽样仍为上述门槛调整规则及例行 Notice，**不是新的 PCE/利率决议类宏观印发**。Public Inspection：盘前档记 11/28–11/30 available_on **count=0**；本档 11/28、11/29 仍为 0，**11/30 available_on 升为 count=45**（预定 **12/01** 见报；抽样为 ICTS 个案决定、NAGPRA 清单、SBA 灾情、FERC / 美联储银行控制权变更、ITA/USMCA 专家组、SEC 例行稿等 Notice，另有 3 条 Proposed Rule），**仍不是新的重大宏观打印**，只记不抬。带 `[is]` 的 11/30 路径仍为 500。
- **白宫 / 其他官方页**：白宫简报室可见 11/30「First Lady Melania Trump Unveils “America in Bloom”」圣诞布置稿，不是宏观数据或央行声明；「Protect America’s Critical Infrastructure」条目日期仍为 11/25。EIA 汽柴油最近印发仍为 11/24，下次 **December 1, 2026**（预告，未到打印时刻不抬）。DOL 最近可见仍为 11/25 失业金周报。财政部新闻页未见本窗新的重大宏观印发。
- **外围与价量（不够抬）**：CNBC / WSJ / Yahoo 记开盘纳指走高、特斯拉与 Anthropic 带领科技股延续上周反弹；另有 Summit Therapeutics 试验数据大涨、Targa 收购 Kinetik、油价「11 月或录得 6 月以来首次月跌」及 OPEC+ 分歧等媒体稿。媒体「标普仍处回调、Tom Lee 看向 8900」与期货/VIX/油价同属价量或评论，**不够抬 major_macro**。黄仁勋本周国会听证为日程预告，不是本窗新的官方印发。

---

## 2. 持仓（本窗；硬事件优先）

- **续 · SpaceX IR「向每份有效 Trump Account 出资一股新发行 A 类普通股」**：已在 **11/25 盘中第六档 SHORT**。本档再核官方稿 [IR 发布页](https://ir.spacex.com/updates/releases-details/2026/SpaceX-to-Invest-in-the-Next-Generation-of-Americans-2026-r_LYQ5cH94/default.aspx) 与 [官方 PDF](https://s21.q4cdn.com/184289198/files/doc_news/2026/Nov/25/SpaceX-to-Invest-in-the-Next-Generation-of-Americans.pdf) 均为 **200**；`datePublished` / `dateModified` 仍为 2026-11-25T08:30:00Z，页面日期仍为 November 25, 2026。PDF Last-Modified 仍为 **Wed, 25 Nov 2026 19:15:25 GMT ≈ 14:15:25 ET**，与已报节点相同。IR 列表页本档 404；`spacex.com/updates` 本档 403。USA Today / Motley Fool 等对本稿的复述只记不抬。**标续、不重抬**。
- **续 · FCC 官方部分授权 SpaceX Orbital Data Center / Starmind（DA-26-1273）**：已在 **11/25 盘中第五档 SHORT**。本档 FCC 头条、附件 PDF 与 Gomez 声明页均 **403**，未能再取原文或再核哈希；未见本窗新的可引用官方稿。媒体复述只记不抬。**标续、不重抬**。
- **续 · 媒体所传 Tesla / SpaceX 并购**：本窗仍有大量第三方稿（Yahoo / 纽约邮报 / Seeking Alpha 等「年底协议 / 全股票合并 / 给予特斯拉股东溢价 / 1 月 1 日前成交概率」）。未见发行人 8-K 或官网硬声明。**续、不重抬，也不把媒体金额或概率当成事实**。
- **续 · SPCX / 俄勒冈与弗吉尼亚州检诉讼**：本窗未见新的官方起诉、官网回应或 8-K。**续、不重抬。**
- **【持仓·只记不抬】媒体续写 SpaceX 否认《华盛顿邮报》有关伊朗使用 Starlink 的报道，伊朗方面表态及特朗普称「有可能」**（CBS 等，约 09:32 ET）。盘前档已记否认稿。本档仍未见发行人 8-K，亦未见可引用的 SpaceX IR / 官网正文（updates 403、IR 列表 404）。**只记媒体标题，不把转述写成已核官方节点，不抬。**
- **【持仓·只记不抬】Yahoo 等写「SpaceX 与 Northrop Grumman 获 NASA 新任务」**：第三方稿，本档未见 SpaceX IR / 8-K 对应新节点，不抬。
- **【持仓】SPCX**：本窗 **无 8-K**，持仓 EDGAR 0。官方已报稿与 PDF Last-Modified 未变。约 09:43 ET Yahoo RTH **134.997（+1.05%）**，相对盘前 130.4529 约 **+3.48%**。价量与媒体并购/否认/NASA 稿不够抬。
- **【持仓】INTC**：本窗 **无 8-K**，持仓 EDGAR 0。新闻室首页 200，可见最新日期仍为 11/23，未见本窗新官方稿；newsroom.intel.com / releases 403。Yahoo 一条 09:00 ET 实为 **HPE** 发布采用英特尔至强 6 的容错系统，不是英特尔官网新稿，只记不抬。约 09:43 ET Yahoo RTH **57.75（+0.61%）**，相对盘前约 **−0.52%**。价量不够抬。
- **【持仓】NOK**：本窗 **无 8-K**，持仓 EDGAR 0。新闻室首页 200，可见仍是盘前已记的官网稿：[Nokia 与 Utility Connect 达成多年期协议，在 450 MHz 频段现代化荷兰关键网络](https://www.nokia.com/newsroom/nokia-and-utility-connect-agree-multi-year-deal-to-modernize-the-netherlands-critical-networks-on-450-mhz-band/)（Espoo，**30 November 2026 | 09:00 AM Europe/Amsterdam ≈ 03:00 ET**，落在盘前窗）。本档再取该页 200，正文未变；**无新的 8-K 或监管决定，标续只记、不抬**。Foundation / Kaisa Nyberg 表彰稿仍为 11/25，其后更早稿未变。Yahoo / Google News 本窗 NOK 标题 0。关注列表本档暂不可用。约 09:43 ET Yahoo RTH **7.825（+3.23%）**，相对盘前约 **+1.49%**。价量不够抬。
- **【持仓·只记不抬】IBKR 官网新闻稿：董事长 Thomas Peterffy 将于 12 月 8 日 10:00 a.m. ET 在高盛金融服务会议上发言**。[官网新闻稿列表](https://www.interactivebrokers.com/en/general/about/press-releases.php) 置顶 **November 30, 2026** 条目；Yahoo / Business Wire 转载时点约 **09:00 ET**（10:00 PM GMT+8）。稿称可通过公司网站收看网络直播。这是例行会议出席预告，**不是 8-K 或监管决定**；本窗持仓 EDGAR 0。只记、不抬持仓硬事件。
- **【持仓】IBKR**：本窗 **无 8-K**，持仓 EDGAR 0。IR 主页可见条目仍为 11/2 月度经纪指标。约 09:43 ET Yahoo RTH **79.264（+1.32%）**，相对盘前约 **+0.40%**。价量与会议预告不够抬。

---

## 3. 选股（摘记，不抬持仓）

- EDGAR 本窗 **5** 条，全部为 **JPM 424B2** 定价/初步定价补充（约 09:23–09:38 ET），属例行证券发行文件，不是持仓硬事件，亦不抬选股。
- **NVDA / 芯片（选股只记）**：Yahoo 有「英伟达宣布扩大国家安全与出口管制合规项目」等第三方/公司通讯标题，以及黄仁勋本周国会听证预告、Gigabyte 服务器溯源等媒体；未见本窗持仓相关 8-K，亦不把媒体标题写成已确认的新出口管制决定，不抬（NVDA 不在持仓）。约 09:43 ET Yahoo NVDA **147.425（−2.04%）**；AMD **431.81（+1.71%）**；MU **686.42（+6.10%）**。
- 选股侧开盘波动较大者（约 09:43 ET）还包括 SNDK **93.38（+9.40%）**、GOOGL **283.05（+2.94%）**、TSLA **408.40（+2.10%）**，只记不抬持仓。
- 黄仁勋职务相关官方 8-K 已 SHORT = **续**。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明：EDGAR 持仓新申报 0；SpaceX IR Trump Account 与 PDF Last-Modified 未变，已 SHORT，标续；FCC DA-26-1273 与 Gomez 声明本档 403、无新可引用官方节点，标续；Tesla/SpaceX 并购传闻、州检诉讼与 Starlink/伊朗媒体续闻无新官方节点，只记不抬；NOK Utility Connect 官网合同已在盘前只记，本档再核未变，标续；IBKR 11/30 官网会议出席预告为例行新闻稿，只记不抬；INTC 无新官方稿；开盘价量不够抬。）
- `major_macro` = **false**（十月 PCE 与第三季度 GDP 二次估值已在 11/25 盘前 SHORT，本档官网稿未变，标续；GDPNow 2.9% / Updated Nov 25 / Next Dec 01 已在第四档 SHORT，本档无新打印点；11/27–11/30 理事会讲稿与货币政策新闻稿探测为 404，Fed RSS 0 条，H.15/H.8/H.4.1/CP/G.17 无本窗新印发；bcreg 门槛调整的联邦公报 11/30 正式刊登为已报节点的例行印发，标续；USTR 301 已补记/标续；11/30 Public Inspection count=45 为预定 12/01 见报的例行稿，不是新的 PCE/利率决议；感恩节休市、周五提前收盘与周一常规开市为已公布日历；开盘价量、期货、VIX、油价与外围媒体不够抬。）
- `should_push_user` = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）
- `wake_parent` = **false**
- 盘中突发若需区间价量分析，可按既有口径手动重跑区间档；本档只做盘中新闻。

---

### 数据源与方法备注

- 触发 2026-11-30T14:38:09.529Z ≈ 09:38:09 ET / 22:38:09 HKT，较 :34 约晚 4 分 9 秒，**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，08:37–09:50 ET 11/30，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 5 条（均为 JPM 424B2），读取 67/67。
- 官方抓取主脚本合计 200×46、403×12、404×35、500×1；另补 BEA GDP 二次估值正确路径、Nokia Utility Connect 官网稿与 IBKR 官网新闻稿列表页。SpaceX IR 已报稿与 PDF 另存 200，Last-Modified 未变；GDPNow、NYSE、Nasdaq 假期页 200。Exa 未用。CNBC 11/30 live/日页 404，改用 RSS。
- 个股与指数 1 分钟已见 11/30 开盘后成交（约 09:43 ET），不是 IB Gateway 估值；持仓股数为 10/10 快照。周五提前收盘与盘前 1 分钟仅作对照。Yahoo 78/78。期货/VIX/国债最后棒时点已在正文标明。
- PCE/GDP、GDPNow 2.9%、FCC DA-26-1273、SpaceX IR Trump Account、USTR 301、Gomez 声明、bcreg 门槛调整（含 11/30 联邦公报刊登）、NOK Utility Connect 官网合同 → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-11-30 约 22:50 HKT · #134 盘中新闻第一档（定时·部分降级·双机离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·11/30 周一常规完整交易日·SILENT） · 只读
