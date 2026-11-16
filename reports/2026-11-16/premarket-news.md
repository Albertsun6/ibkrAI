# 盘前新闻 · 2026-11-16（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-11-13 约 16:20 ET – 2026-11-16 约 08:4x ET**（港时 11/14 约 05:20 – **约 21:3x HKT**；SUG-021 美东 **08:35** 档，本档触发 **2026-11-16T13:31:27.679Z ≈ 08:31:27 ET / 21:31:27 HKT**，较 08:35 目标约 **早 4 分钟**；与 OBS-036 同类，**仍是盘前档，勿改 cron**；**周一盘前**，距 09:30 ET 开盘约 59 分钟；**美东冬令时 EST=UTC−5**。上档区间已覆盖 11/13 **14:38–16:20 ET**，那段已报项本档标「续」，勿再抬。中间还含周五盘后至周末。）
行情状态：本报告**主体不取价**（文中价位、涨跌幅均为所引媒体报道或 Yahoo Finance 公开页/期货口径，**非** Gateway 持仓估值）。个股 Yahoo chart 的 `regularMarketPrice` 仍是**周五 RTH 收盘锚点**（`preMarketPrice` 字段本档仍为空）；盘前价改用 1 分钟 K（`includePrePost`）约 **08:33 ET** 最后一笔（IBKR 最后一笔停在约 **07:28 ET**），相对周五收盘计算涨跌。股指期货与油价取样约 **08:23 ET**，VIX 约 **08:18 ET**。`^TNX` 本档未见周一盘前成交，仍停在周五约 **14:59 ET** 的 **5.154%**，不以它当作周一盘前收益率。
上次运行：`intraday_range` = 2026-11-14 05:01 HKT 收盘后区间（ok_degraded，基于 11/13 周五收盘，窗 11/13 约 14:38–16:20 ET，**SILENT**，**本窗起点**）；`intraday_news` = 11/13 第六档 ~14:38 ET（SILENT）；`premarket_news` = 2026-11-13T13:31:43Z（11/13 盘前，**SHORT**，官方十月 PPI）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`，约 21:31 HKT `ListMachines`）→ **不要硬连**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能当成已清仓**；**快照后若有成交，股数可能不准**。
- 关注列表 ❌ **暂不可用**（两机离线，无法 HMAC 读取 `/assistant/v1/watchlist`）；上次成功读取 **2026-11-12 21:37 HKT** 盘前档（MacBook HMAC；面板 follow 空，watch=NOK，NOK 已在持仓）。
- 选股：64 只，与 GitHub main `restart/engine/config/stock_picks.json` 及上档区间种子一致（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（初拉后 6 只 429 已补拉成功：VST / WAL / WMT / WPM / XEL / XOM）；calls **101**；本窗命中 **1066**；持仓窗内 **126**（SPCX 100 / INTC 16 / IBKR 4 / NOK 6）；general **53**。源站公司新闻索引最晚约 **07:51 ET**，general 最晚约 **07:00 ET**，本档 08:30 官方帝国制造业调查 **尚未进入** Finnhub 索引，改由纽约联储官网概览页补记。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **41**，持仓新申报 **1**（SPCX **SCHEDULE 13G/A**，投资人申报，见下）；非例行见下。
- 补充：CNBC / Fed RSS（Fed press_all / press_monetary 本窗无新货币政策声明）、Yahoo Finance chart / 期货公开价（BRK.B Yahoo 代码 404，其余 77/78 成功）、Yahoo/Google News RSS、纽约联储帝国调查官网（盒子 curl 成功打开 `https://www.newyorkfed.org/survey/empire/empiresurvey_overview.htm`）、纽联储 Nowcast 官方 CSV `2026Q4.csv`、杰斐逊官网讲稿、美联储 2026 年讲话页 / Recent Postings、十一月金融稳定报告 PDF、WebSearch / WebFetch。Exa 本档未用。`spacex.com/updates` 盒子 curl 为 **403**。

股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表暂不可用，池仍按上次成功读取的 watch=NOK 计入）。

---

## 1. 宏观

1. **纽约州十一月帝国制造业调查（08:30 ET 已公布，官方已核，只记不抬）**：纽约联储官网概览页（[Empire State Manufacturing Survey](https://www.newyorkfed.org/survey/empire/empiresurvey_overview.htm)；说明回收期为 11/2–11/9；Released at or shortly after 8:30 a.m.）。官方表述：上月录得强劲增长后，十一月纽约州商业活动**温和增加**；头条 **general business conditions** 指数**仍为正，但回落十八个点至 7.8**（稿件写明是从「多年高位」回落）。新订单指数降至 **3.0**（订单略增），发货指数 **8.8**（发货温和增加）；未完成订单 **10.3**，交货时间 **13.8**（未完成订单继续增加、交货继续拉长）。供应可得性指数回升六个点但仍为负，报 **−9.2**。雇员人数指数升至 **18.1**，为 **2022 年 6 月以来最高**，平均工时指数升四个点至 **13.5**。投入价格涨势明显放缓但仍偏高：prices paid 回落十四个点至 **45.9**，prices received 回落三个点至 **27.2**。未来经营活动指数升八个点至 **28.9**；资本支出计划指数升九个点至 **23.0**（2022 年 12 月以来最高）。——这是区域软调查、不是全国硬数据（CPI / PPI / NFP 口径）；数字与就业、价格分项喜忧参半，**不把帝国调查单独抬成 major_macro**。媒体期货/预览稿仅作对照，不以共识替代官网。
2. **期指 / 波动 / 利率 / 油价**（Yahoo，约 08:18–08:23 ET）：标普 500 期货 `ES=F` 约 **7532.75（−0.66%）**，纳指 100 期货 `NQ=F` 约 **27637.75（−1.42%）**，道指期货 `YM=F` 约 **52308（−0.21%）**；VIX 约 **20.50（+6.22%，08:18 ET）**。WTI `CL=F` 约 **$87.79（−0.87%）**，Brent `BZ=F` 约 **$94.58（−1.31%）**。10 年期美债收益率 `^TNX` 本档无周一盘前成交，周五约 14:59 ET 报 **5.154%**。价量 alone 不够另抬。周五现货收盘（Yahoo）：标普 500 `^GSPC` **7561.67（−0.40%）**，纳指 `^IXIC` **25136.27（−0.91%）**，道指 `^DJI` **52347.55（+0.10%）**，已在区间档记下。
3. **杰斐逊周五 19:00 ET 讲话（本窗新出官网讲稿，只记不抬）**：理事会官网已发布副主席 Philip N. Jefferson《New Technology, Old Questions: Productivity Puzzles and the Macroeconomy》（加州大学圣迭戈分校经济学圆桌；[官方稿](https://www.federalreserve.gov/newsevents/speech/jefferson20261113a.htm)，Last Update: November 13, 2026）。政策段官方表述要点：今年经济动能增强，扩张大致与潜在产出一致；他引用第三季度 GDP **3.4%**，并预期明年扩张仍大致与潜在产出一致。劳工市场「已稳住」：十月失业率 **4.1%**，他认为接近充分就业，近期限失业率大致停留在这一水平；产出与就业前景风险大致平衡。通胀仍明显高于 2% 目标：九月 PCE 十二个月 **3.6%**、核心 PCE **3.1%**；他提到能源与地缘供应紧张，并写「Data received so far for October remains consistent with well above-target inflation。」上次 FOMC 他加入多数**维持联邦基金利率不变**；会后数据与「活动与劳工市场大体稳健、通胀压力持续」相符，因此他认为**通胀轨迹对政策姿态是更重要的信号**，后续调整要看数据、前景与风险平衡。讲稿声明观点为个人、不一定代表理事会或 FOMC。无新的时点或终点指引，**不单独抬成 major_macro**。
4. **纽联储 Staff Nowcast（周五 12:45 ET 官方打印，本流水线首次用官方 CSV 核到，只记不抬）**：上档区间（约 16:01 ET）时官网专页仍未给出可读的 11/13 打印，当时标「仍缺」。本档下载官方 `2026Q4.csv`（[纽联储 Nowcast 数据](https://www.newyorkfed.org/medialibrary/Research/Interactives/Data/NowCast/data/2026Q4.csv)）：**13-Nov** 行将 2026 年四季度实际 GDP 今值列为 **2.933%**（年率；11/6 行曾为 2.935%），50% 区间约 **1.49–4.24**，80% 区间约 **0.24–5.50**。该日贡献主要是参数修订（影响 0）与数据修订（约 −0.001），以及已在 11/10 公布的十月 CPI。专页 HTML 仍残留 10/30「将于今日晚些时候公布」技术通知横幅，数字以 CSV 为准。变动极小，**不另抬**。
5. **美联储《金融稳定报告》2026 年 11 月号（11/13 官网已挂，只记不抬）**：理事会 Recent Postings 与出版物页列出 November 2026 Financial Stability Report（[报告页](https://www.federalreserve.gov/publications/financial-stability-report.htm)；官方 PDF 注明「generally reflects information that was available as of October 28, 2026」）。概述要点（官方原文结构）：资产估值压力仍高（远期市盈率明显高于历史中位数，部分受「super intelligence」热情推动）；企业债/杠杆贷款利差处于历史区间低端；国债收益率与期限溢价明显上升。企业债务/GDP 略降但仍在历史上限四分位；家庭债务/GDP 低于历史中位数。银行体系整体稳健、监管资本充足，固定利率资产公允价值亏损仍可观；对冲基金杠杆为 2013 年有数据以来最高且集中在大型基金；大型寿险杠杆仍处历史高位。融资风险整体中等。近端风险调查（9–10 月）市场联系人最常提到人工智能、风险资产回调、长期利率走高、网络攻击与财政债务可持续性。这是半年度例行评估、截稿早于本窗多数市场波动，**不另抬**。
6. **鲍曼周五 10:50 ET**：理事会 2026 年讲话页与 Recent Postings **未见** 11/13 康涅狄格银行家协会那场的正式讲稿（此前日程曾标 Text: No）。媒体有转述其监管架构讨论，**不是官网原稿**，不抬。
7. **本日其余日历（尚未到点，不预判）**：纽联储官方指标日历今日还有 **SCE Credit Access Survey 11:00 ET**。理事会讲话页已列巴尔今日《Some Potential Financial Stability Implications of Artificial Intelligence》（米兰会议，页面为 Watch Live），本档触发时未见讲稿。媒体预告还有本周 Anthropic IPO、英伟达财报等，均未在本窗落地，不预判。
8. **续、不另抬**：十月 PPI（11/13 盘前已 SHORT）、十月 CPI（11/10 已 SHORT）、十月 NFP（11/06 已 SHORT）、中期选举（11/04 已推）、霍尔木兹/油轮与周五 FAA 全国地面停飞（区间档已记，CNBC 本窗仍有航班延误余波，不另抬）。日本第三季度 GDP 意外收缩为境外数据，仅作背景。Williams 周四座谈仍无官网讲稿（11/13 已记路透转述）。

---

## 2. 公司（并集命中）

### 持仓

1. **【持仓】SPCX** · Finnhub 窗内 100 条，噪声很多（并购传闻复述、英伟达人事、ETF 流、卫星竞品）。本窗相对新的两条线索：① 媒体广泛报道 **11/14** SpaceX 首次用机械臂（Mechazilla / “chopsticks”）从轨道接住 Starship 上级，同时有报道称助推器落入墨西哥湾（CNBC 11/14 **18:10 ET**「SpaceX catches upper stage of Starship rocket in historic first」及后续转载）。本档盒子 curl `spacex.com/updates` 为 **403**，未见发行人 8-K，**不以媒体稿代替官方声明，不够抬**。② SpaceX–Tesla 并购洽谈继续是媒体在写（如 Bloomberg Law 11/14 关于或可借此回绕进入标普 500），**仍无 8-K、无双方官方确认**，续。EDGAR：11/13 **21:05 ET** 受理 Founders Fund II LP 等（封面含 Peter Thiel）对 Space Exploration Technologies Corp. 的 **SCHEDULE 13G/A**（Amendment No. 1，事件日 **2026-09-30**，Rule 13d-1(d)）；蒂尔本人封面列示受益所有 **314,357,058** 股（单独表决 17,086,097、共同表决 297,270,961）。这是投资人持股申报修正，不是公司官方声明，**不够抬**。Yahoo 1 分钟最后一笔约 **$138.48（相对周五收 $139.11 约 −0.45%，08:33 ET）**。
2. **【持仓】INTC** · Finnhub 16 条。周一盘前多家媒体写投资者就 PC 需求/存货等提起集体诉讼（Yahoo 约 06:38–06:39 ET 等）。英特尔新闻室本窗**无新新闻稿**（最近一条仍为 11/12 15:30 EST，落在上档之前）；本窗 **无 8-K**。诉讼内容未经公司确认，本档只记媒体在报，**不够抬**。Yahoo 1 分钟最后一笔约 **$56.49（相对周五收 $59.66 约 −5.31%，08:33 ET）**。价量 alone 不够抬。
3. **【持仓】NOK** · Finnhub 6 条，主体为板块误挂或 One NZ 扩大合作的复述（11/12–11/13 已记，当时无披露金额、不够抬）。本窗无新申报、无官网新稿核到。Yahoo 1 分钟最后一笔约 **$7.83（相对周五收 $8.07 约 −2.97%，08:33 ET）**。→ **续**。
4. **【持仓】IBKR** · 窗内 4 条，为估值/股息复述、IPO 活动与本周日历预览，不是新的融资或业绩事件。本窗无新 8-K。Yahoo 1 分钟最后一笔约 **$79.75（相对周五收 $81.79 约 −2.49%，07:28 ET）**。→ **不够抬**。

### 选股 / 关注命中（摘要）

5. **【选股】NVDA** · **续，不升格**：官方 8-K CEO 更迭已在 11/12 第一档 SHORT。本窗多为黄仁勋是否回归的媒体跟进、分析师调降与本周将出的财报预热；Yahoo 1 分钟最后一笔约 **$156.84（相对周五收 $162.85 约 −3.69%，08:33 ET）**。财报尚未公布，不预判。
6. **【选股】WMT / CAT** · 沃尔玛 **8-K Item 5.02 / 9.01** Accepted 约 **11/16 07:58 ET**（报告期 11/13）：董事会任命 Caterpillar 董事长兼首席执行官 Joseph E. Creed 为董事，即时生效，进入审计委员会与战略规划及财务委员会；随附 11/16 新闻稿。CAT 亦在选股池。→ 选股董事任命入库，不抬持仓。
7. **【选股】AMD / MU / NBIS / CRWV 等**：半导体与 AI 基建股盘前普遍偏弱（Yahoo 约 08:33 ET，相对周五收：AMD 约 $503.01 / −5.81%；MU 约 $729.02 / −6.33%；SNDK 约 $823.87 / −6.91%；NBIS 约 $106.00 / −8.53%；CRWV 约 $49.21 / −7.38%）。新闻多为上周五抛售复述与本周 NVDA/Anthropic 预热，无持仓级官方硬事件。TSLA 约 **$385.52（−1.21%）**，新闻多与 SpaceX 并购传闻捆绑，无公司 8-K。
8. 关注列表本档**暂不可用**；上次成功读取 watch=NOK，见持仓条。

### SEC EDGAR（11/13 16:20 ET – 11/16 约 08:50 ET，67/67 读取成功，命中 41；时间取 submissions acceptance→EST）
- **持仓：SPCX SCHEDULE 13G/A** · 11/13 21:05 ET（Founders Fund / Thiel 投资人修正，事件日 9/30；不是发行人 8-K）
- **持仓：IBKR / INTC / NOK 本窗 0**
- **WMT 8-K** 5.02/9.01 · 11/16 07:58 ET（任命 CAT CEO Joe Creed 入董事会）
- **XEL SCHEDULE 13G** · 11/13 17:08 ET
- 例行：**JPM 424B2/424B3/FWP/Form 4**（多数）、**NBIS Form 4 / 144**、**UNH Form 3/4**、**CAT / COST / CRWV / JNJ / PCG Form 4**

---

## 3. 盘中突发提示

- 仍为**盘前**（约 08:3x ET，周一常规交易日）：宏观侧硬事实是 **纽约联储已公布十一月帝国制造业调查**（区域软调查，本档不抬）；持仓侧本窗无新的公司 8-K 或官方声明。开盘后应以实际成交价为准（Yahoo 无 `preMarketPrice` 字段，盘前价来自 1 分钟盘前成交）。
- **SPCX / INTC / NOK / IBKR**：本窗无发行人 8-K。SpaceX–Tesla 并购若出现 8-K 或双方官方确认，再评估是否另抬。英特尔诉讼以法院/公司官方披露为准，不以盘前媒体标题定性。
- 今日尚待：纽联储 SCE Credit Access **11:00 ET**；巴尔讲话官网已列今日但本档未见讲稿。不预判未公布内容。本周晚些还有零售销售（周二）等，不提前写入结论。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 官方声明；SPCX 13G/A 为投资人申报修正；Starship 接住上级为媒体报道且官网更新页本档 403；SpaceX–Tesla 仍无官方确认；INTC 诉讼仅为媒体报道、无公司稿；NOK One NZ 与 IBKR 软稿均为续，不够抬。价量单独不够抬。）
- `major_macro` = **false**（帝国调查为官方区域软调查，已核数字但不按 CPI/PPI/NFP 口径抬；杰斐逊官网讲稿为数据依赖、维持利率的个人观点，无新的政策路径；Nowcast 11/13 官方 2.933% 相对 11/6 的 2.935% 几乎未变；十一月金融稳定报告为截稿 10/28 的半年度评估。十月 PPI / CPI / NFP / 选举已短推。）
- `should_push_user` = **false**（**SILENT**：无持仓硬事件且无重大宏观；不发「无变化」填充。）

---

生成：2026-11-16 21:4x HKT · #134 盘前新闻（定时·部分降级·MacBook与Mac mini均离线·持仓快照·关注暂不可用·Finnhub 67/67·EDGAR 67/67·SILENT·官方十一月帝国调查只记不抬） · 只读
