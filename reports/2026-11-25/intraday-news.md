# 盘中新闻 · 2026-11-25（#134 · 模式：盘中定时 · 第一档 · 部分降级 · SILENT）

数据时间（美东）：**2026-11-25 约 08:34 ET – 约 09:36 ET**（港时约 **21:34 – 22:36 HKT**；本档触发 **2026-11-25T14:36:36.750Z ≈ 09:36:36 ET / 22:36:36 HKT**，较 :34 目标约 **晚 2 分 37 秒**；与 OBS-036 同类，**仍是盘中第一档，timing exact / lateMinutes 约 3，勿改 cron**；**周三盘中第一档**（感恩节缩短交易周的常规周三全日），含 09:30 ET 开盘后约 6 分钟；**美东冬令时 EST=UTC−5**。上档盘前已覆盖 11/24 约 16:20 ET – 11/25 约 08:34 ET，那段已报项本档标「续」，勿再抬。窗止以触发时刻为准；取样略晚：Yahoo 个股/股指约 **09:40–09:41 ET**，股指期货与油价、黄金约 **09:30 ET**，VIX 与 10 年期约 **09:25 ET**，Finnhub 报价约 **09:42–09:43 ET**，官方页在本档拉取。）
行情状态：文中价位、涨跌幅为 Yahoo Finance 公开页 / Finnhub quote 口径，**非** Gateway 持仓估值。个股与股指相对**周二 RTH 收盘**计算。本窗含开盘价量；**价量单独不够抬**。不要把盘中价写成日 K 收盘。
上次运行：`premarket_news` = 2026-11-25T13:34:01.100Z（11/25 盘前，**SHORT** · BEA 官方 10 月 PCE 与 2026 年三季度 GDP 第二次估值，**本窗起点**；commit 1d5209f / state body a4bcfd5 / tip body d22e2f6 / tip aa6c968 / tip record 79a5905）；`intraday_range` = 2026-11-24 05:00 HKT 收盘后区间（ok_degraded，基于 11/24 收盘、供 11/25，**SILENT**）；11/24 盘中第六档 **SHORT**（贴现利率会议纪要）；11/24 收盘后区间 **SHORT**（Williams《The Economic Mixdown》）；11/23 第四档 **SHORT**（俄勒冈与弗吉尼亚州检对 SpaceX 等的消费者保护诉讼）；11/23 第一档 **SHORT**（英伟达 8-K CEO 更迭）。

数据源状态：
- Mac mini ✅ **在线**（machineId 072d4fa3-…，label Alberts Mac Mini，用户 albert）。合天引擎 **8787 在听**（python3.1 PID 1059），IB Gateway **4001 未监听**，本档探测时 `/tmp/asst_get.py` 不在；**本档未重建助手脚本、未写入密钥，不要硬连**。MacBook ❌ **离线**（`6720f21c-…`），本档未做 HMAC 复核。iPhone Duo 离线。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。4001 未监听，**不能把空结果或未能现场读取当成已清仓**。
- 关注列表 ❌ **关注列表暂不可用**（Mac mini 引擎在听但 Gateway 4001 未监听、`/tmp/asst_get.py` 不在且本档未重建；MacBook 离线，无法经 HMAC 读取 `/assistant/v1/watchlist`）。上次成功为盘前 **2026-11-25 21:37 HKT**（当时 follow 空、watch=NOK，NOK 已在持仓）；**本档不以该缓存当作本档现场读取**。持仓+选股照常分析。
- 选股：64 只，沿用已复核种子的本地副本 `/workspace/tmp/r134/run1125pm/stock_picks.json`（sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，generated_at 2026-10-04T21:09:08+08:00，与 11/21–11/25 盘前种子一致）。本档 MacBook 离线，**本地副本未现场复核**。Mac mini 另有一份 35 只旧名单（sha256 `76bec485…`），**不以它为选股源**。宇宙去重 **67**（持仓∩选股 SPCX；关注未计入本档已读，NOK 已在持仓，去重只数不变）。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（7 只初拉 429：VST / WAL / WMT / WPM / XEL / XOM / ZION，脚本内补成功）；calls **102**；本窗命中 **25**；持仓窗内 **1**（SPCX 1 / IBKR 0 / INTC 0 / NOK 0；**genuine 发行人官方稿 0**，为 Yahoo 第三方评论）；general **1**。源站公司新闻索引最晚约 **11-25 09:00 ET**，general 约 **11-25 09:15 ET**（相对约 09:36 ET 窗止仍有滞后）。报价初拉 66/67（PCG 失败），本档补拉成功后 **67/67**，持仓报价约 09:42 ET。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **1**（DELL Form 4，09:13 ET，例行内部人表格），**持仓新申报 0**，未见本窗新的选股侧非例行 8-K / 6-K。
- 官方页：主抓取约 **200×65、404×237、403×12、500×2**（联邦公报 Public Inspection API 11/25 与 11/26）。Fed press_all / monetary / speeches RSS 本窗 **0** 条新稿（Speeches 最新仍是 Bowman 07:25 ET，在本窗起点之前）。`spacex.com/updates` **403**（Cloudflare 显示盒子出口地区被拒）。Tesla IR 403；newsroom.intel.com 与 intel releases 403；intel.com 新闻室首页 200。Nokia 新闻室 200，另一新闻稿路径 404。CNBC 11/25 live / 日页 404（改用 RSS）。本档另补抓 BEA 两份已刊新闻稿（均 200）、USTR 新闻稿列表与 11/25 两份官网稿、白宫总统行动/新闻页。Exa 未用。
- Yahoo 1 分钟（开盘后，includePrePost）**77/78**（BRK.B 404，已用 `BRK-B` 补到约 09:41 ET、576.71，相对 previousClose 577.375 约 −0.12%）。

交易日历（已核，相关时提及）：**11/25 周三全日**；**11/26 周四感恩节休市**；**11/27 周五 13:00 ET 提前收盘**。

---

## 1. 宏观

- **【标续，不重抬】美国经济分析局：10 月 PCE 与 2026 年三季度 GDP 第二次估值**。已在 11/25 盘前 SHORT。官网两份解禁稿本档再取仍为 200，内容与盘前已报节点相同：10 月 PCE 物价指数同比 **3.8%**、核心同比 **3.3%**，环比均为 **0.3%**；三季度实际 GDP 折年率 **4.3%**，较预估 3.4% 上修 0.9 个百分点。本窗 CNBC / Yahoo 等媒体跟进（如 09:18 ET「联储主要通胀指标升至 3.8%」）属同一官方打印的评论，**续、不重抬**。不把媒体对加息路径的评论写成官方表述，也不写政策预测。
- **【官方贸易政策，补记不抬】USTR：对 14 个经济体的 301 调查作出认定并提出应对方案（征求意见）**。美国贸易代表办公室官网稿 [USTR Makes Determinations and Proposes Actions in 14 Section 301 Investigations Relating to Structural Excess Capacity and Production in Manufacturing Sectors](https://ustr.gov/about/policy-offices/press-office/press-releases/2026/november/ustr-makes-determinations-and-proposes-actions-14-section-301-investigations-relating-structural)，标注 **November 25, 2026**。官网要点：贸易代表认定中国、欧盟、新加坡、瑞士、印度尼西亚、马来西亚、柬埔寨、泰国、韩国、越南、台湾、孟加拉国、日本、印度等 **14** 个经济体与制造业结构性过剩产能相关的做法不合理且负担或限制美国商务，因而可依 Section 301(b) 采取行动；对墨西哥、挪威暂未作出认定。稿件提出应对方案供公众评论，并指向各经济体预公布联邦公报通知，例如中国最高约 20%（部分清单约 10%）、欧盟在扣除最惠国税率等后约 15%、印度最高约 25%、越南最高约 35%，以及日本/韩国/台湾约 15%、部分经济体最高约 18% 等，**具体以官网正文与附件为准**。书面意见与听证申请截止 **2027-01-05**，听证 **2027-01-25**。同日另有 [就巴西既有 301 行动拟议修改征求意见](https://ustr.gov/about/policy-offices/press-office/press-releases/2026/november/ustr-invites-public-comment-proposed-modifications-section-301-action-regarding-brazils-unreasonable) 的官网稿。CNBC 该条 datePublished **2026-11-25T13:11:09Z ≈ 08:11 ET**（早于本窗起点 08:34 ET），dateModified ≈ 08:37 ET。盘前报告未覆盖（当时官方抓取清单不含 USTR 页）。时间上看属于盘前窗内已出现的官方节点，本档 **补记**；这不是新的宏观数据打印，也不是货币政策声明或 FOMC 文本，按既有口径 **只记、不作为本窗抬升理由**。不把媒体标题或尚未生效的拟议税率写成已落地事实，也不写政策预测。
- **【官方讲稿，只记不抬】Bowman 监管讲稿**。理事会稿仍是 11/25 07:25 ET 的《Modernizing Banking Supervision: A Shared Agenda for the Americas》，已在盘前只记不抬。本窗 Fed Speeches RSS **无新稿**，`bowman20261125b/c.htm` 404。维持只记、不抬。
- **【标续，不重抬】贴现利率会议纪要 / Williams《The Economic Mixdown》**：分别已在 11/24 盘中第六档、11/24 收盘后区间 SHORT。本窗 Fed 新闻/货币 RSS 最新仍是 11/24 14:00 ET 的贴现纪要；`monetary20261125a/b.htm` 与 `williams20261125a/b/c.htm` 均为 404。纽联储 `wil261125` / `wil261126` 路径虽 200，但是通用壳页，**不是新的官方讲稿**。
- **白宫 / 联邦公报**：11/25 联邦公报已刊登的总统文件「Protecting the Executive's Privileges and Enhancing Efficiencies in Federal Contracting」以及「National Adoption Month, 2026」已在盘前补记、不抬，本档续。白宫简报厅本档可见 11/25「Thanksgiving Day, 2026」公告，以及第一夫人相关简报等，属仪式性或非货币政策文本，**只记不抬**。Public Inspection API 本档仍 500，未用作依据。未见本窗新的 FOMC / 就业 / 通胀官方打印。
- **GDPNow / Nowcast**：亚特兰大联储 GDPNow 页本档仍显示 2026 年四季度估计 **3.2%**，标注更新于 **11/18**、下次更新列为 **11/25**；约 09:41 ET 取样时未见新的可引用打印点。纽联储 Nowcast 页未见本窗新的可引用点。**续、不抬**。
- **开盘后价量**：Yahoo 约 09:40 ET，标普 500 **6993.47（−2.88%）**，纳斯达克综指 **22741.39（−4.18%）**，道指 **49043.25（−1.95%）**，相对周二收盘。约 09:25–09:30 ET：YM=F **49321（−1.48%）**，ES=F **7055（−2.25%）**，NQ=F **25383.75（−3.39%）**，VIX **31.72（+20.33%）**，10 年期 **4.834%（−1.43%）**，WTI **82.81（+0.93%）**，布伦特 **89.56（+0.88%）**，黄金 **3492.6（−2.74%）**。媒体把回吐同时归因于通胀数据和关税传闻等，属评论与价量。**价量与媒体评论不够抬**。

---

## 2. 股票池（持仓优先）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---|---:|---|
| 持仓 | Mac mini 在线、引擎 8787 在听、Gateway 4001 未监听、本档无 asst_get 且未重建；MacBook 离线无 HMAC → 快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地已复核种子副本（sha256 `dad4b148…`）；MacBook 离线，本档未现场复核。Mini 35 只旧名单不用 | 本地副本未现场复核 | 64 | 见既有名单 |
| 关注 | 本档未能读取 `/assistant/v1/watchlist` | 暂不可用 | — | 不以盘前缓存当作本档已读 |
| **去重合计** | — | — | **67** | 重叠：持仓∩选股 SPCX |

### 选股（摘记，不抬持仓）

- **GOOGL 加元债 8-K、TSM 两份 6-K、LITE 425、MU 委托书、DELL 已报 8-K**：均已在盘前或更早档记录。本窗 EDGAR 仅见 DELL Form 4（11/25 09:13 ET），属例行内部人表格。**续、选股侧不抬持仓。**
- **NVDA / 芯片开盘**：官网新闻室最新仍是 11/23 黄仁勋职务相关稿，已 SHORT = **续**。本窗未见 NVDA 新的 8-K。媒体续写员工会讲话、特朗普或考虑赦免等，不是发行人官方硬节点，只记。Yahoo 约 09:40 ET：NVDA **142.06（−8.57%）**，AMD **374.31（−9.43%）**，MU **561.97（−10.81%）**，TSM **324.20（−7.28%）**。选股侧只记，不抬持仓。
- Finnhub 窗内 25 条均为 Yahoo / ChartMill 等第三方；持仓 genuine 0。开盘价量不够抬。

---

## 3. 持仓四点（本窗）

- **【持仓】IBKR**：本窗 **无 8-K**，EDGAR 持仓新申报 0。IR / 新闻页本档 200，可见日期仍是 11/2 月度经纪指标等，未见本窗新的可引用官方稿。Finnhub 持仓窗内 **0**。Yahoo 1 分钟约 **09:40 ET、71.625**，相对周二收盘 74.71 约 **−4.13%**（Finnhub 约 09:42 ET、71.65，−4.10%）。**价量不够抬**。
- **【持仓】INTC**：本窗 **无 8-K**，持仓 EDGAR 0。intel.com 新闻室首页 200，最新可见条目仍是 11/23 投资者会议预告与 Viettel 案例等；newsroom.intel.com 与 news-releases 镜像 403。未见本窗新的发行人官网硬声明。Finnhub 持仓窗内 **0**。Yahoo 约 **09:40 ET、50.195**，相对周二收盘 54.80 约 **−8.40%**（Finnhub 约 09:42 ET、50.20，−8.39%）。**开盘跌幅与媒体稿不够抬**。
- **【持仓】NOK**：本窗 **无 8-K**，持仓 EDGAR 0。新闻室页 200，未见本窗新官方稿；另一新闻稿路径本档 404。Finnhub 持仓窗内 **0**。关注列表本档暂不可用，不以盘前 watch=NOK 当作本档已读。Yahoo 约 **09:40 ET、6.925**，相对周二收 7.32 约 **−5.40%**（Finnhub 约 09:42 ET、6.94，相对 pc 7.33 约 −5.32%）。**不够抬**。
- **【持仓】SPCX**：本窗 **无 8-K**，持仓 EDGAR 0。`spacex.com/updates` 本档 **403**（地区限制），没有可引用的新官方更新。特斯拉 IR 403。Finnhub 窗内 1 条为 Yahoo 第三方评论（「Not SpaceX, Not Anthropic…」），**genuine 0**。
- **续 · 媒体所传 Tesla / SpaceX 并购**：本窗仍有第三方稿（如 Gary Black 评论等）。未见发行人 8-K，SpaceX 官网本档 403。按既有口径（无官网/8-K 硬节点只记不抬），**续、不重抬，也不把媒体金额当成事实**。
- **续 · SPCX / 俄勒冈与弗吉尼亚州检诉讼**：已在 11/23 盘中第四档 SHORT。本窗未见新的官方起诉、官网回应或 8-K。**续、不重抬。**
- Yahoo 约 **09:40 ET、114.435**，相对周二收盘 125.81 约 **−9.04%**（Finnhub 约 09:42 ET、114.53，−8.97%）。**价量不够抬**。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 1 条为第三方媒体，genuine 0；INTC/NOK/IBKR 无新官方稿；SPCX 官网 403，合并传闻与州检诉讼无新官方节点，标续；开盘价量单独不够抬。GOOGL 加元债 8-K、TSM 6-K 与 DELL 已报 8-K 在选股侧，不计入持仓硬事件。）
- `major_macro` = **false**（BEA 10 月 PCE 与 Q3 GDP 二次估值已在盘前 SHORT → 续，不重抬；本窗 Fed RSS 无新稿，11/25 货币/Williams 探测页 404，无新的货币政策声明；Bowman 监管讲稿已在盘前只记不抬；贴现纪要 / Williams 讲稿已 SHORT 标续；联邦公报总统文件与白宫感恩节公告只记不抬；USTR 14 经济体 301 认定与拟议行动虽为官网稿，但 CNBC 首发约 08:11 ET，早于本窗起点 08:34 ET，属盘前窗内已出现、盘前报告未覆盖的节点，本档补记；它不是新的宏观数据打印或货币政策声明，不作为本窗抬升理由；GDPNow 本档取样仍停在 11/18 的 3.2%，未见新打印点；开盘回吐与价量不够抬；NVDA 8-K / SpaceX 州检诉讼已 SHORT → 续。）
- `should_push_user` = **false**（**SILENT**：material_new 与 major_macro 均为假；已 SHORT 的 PCE/GDP、贴现纪要、Williams 讲稿、NVDA 8-K、州检诉讼不重复短推；USTR 301 与 Bowman / 公报总统文件维持只记不抬；开盘价量不够抬；不向峰哥短推「无变化」。）

---

### 数据源与方法备注

- 触发 2026-11-25T14:36:36.750Z ≈ 09:36:36 ET / 22:36:36 HKT，较 :34 约晚 2 分 37 秒，**OBS-036 勿改 cron**。
- Finnhub：已跑，company-news **67/67**（calls=102，初拉 7 只 429 已补，无失败）；窗 08:34–09:50 ET 取样、报告窗止以触发约 09:36 ET 为准，命中 25、持仓窗内 1（genuine 0；IBKR 0 / INTC 0 / NOK 0 / SPCX 1）；general 1（源站 general 索引最新约 09:15 ET，company 约 09:00 ET）。密钥未写入工作目录或仓库。
- EDGAR 抽查（data.sec.gov，08:34–09:50 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 1 条（DELL Form 4），读取 67/67。
- 官方主抓取合计约 200×65、404×237、403×12、500×2。另补抓 BEA 已刊稿、USTR 11/25 官网稿与白宫行动/新闻页。Exa 未用。
- 开盘后价来自 Yahoo 常规交易时段 1 分钟成交与 Finnhub quote，不是 IB Gateway 估值；持仓股数为 10/10 快照。BRK.B 日线图 404，已用 BRK-B 补取样。
- PCE/GDP、贴现纪要、Williams 讲稿、英伟达官方 8-K、州检诉讼、Tesla–SpaceX 无 8-K 的媒体合并稿、DELL 已报 8-K、GOOGL/TSM 选股侧文件 → 本档标续，勿再抬。

---

生成：2026-11-25 约 22:50 HKT · #134 盘中新闻第一档（定时·部分降级·Mac mini 在线但 Gateway 未连·MacBook 离线·持仓快照·关注列表暂不可用·选股本地副本未现场复核·Finnhub 67/67·EDGAR 67/67·SILENT） · 只读

只报事实，不构成买卖建议。
