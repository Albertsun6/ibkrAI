# 盘中新闻 · 2026-11-06（#134 · 模式：盘中定时 · 部分降级）

接上档：盘前 `premarket_news`（commit `fdeaf77`；state tip `d9ea3c0`；**SHORT** · 十月非农）；第一档盘中（commit `53cbfc5`；state body `1c5d890`；tip `cbd3318`；**SILENT**）；第二档盘中（commit `6e14b07`；state body `257d6c5`；tip `e4fa3d4`；**SILENT**）；第三档盘中（commit `81fb971`；state body `ccaffcc`；tip `cbf3724`；**SILENT**）；第四档盘中（commit `88bb0d7`；state body `6c9e605`；tip `abe8819`；**SILENT**）；第五档盘中（commit `3aed39b`；state body `e03d9ff`；tip `7d158f8`；**SILENT**）。本档为今日**第六档**盘中（置顶 prepend；保留第一/第二/第三/第四/第五档全文）。

## 盘中 · 2026-11-06 约 14:38 ET（03:38 HKT Sat Nov 7）· 定时 · 盘中新闻 · 第六档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第六档**盘中；slot=`sixth ~14:38 ET / 03:38 HKT Sat Nov 7`；触发 UTC `2026-11-06T19:38:51.595Z`；接第五档终点 ≈ **13:35 ET**；**OBS-038 同日第六档盘中旗标**（盘前 **SHORT** 已推十月非农；第一/第二/第三/第四/第五档 **SILENT**；非农/盘中价量、Qualcomm/$40B/选举/QCOM 拖累/INTC Classiq/NOK 软续/IBKR 10-Q 归档/Deutsche Bank dip 稿/FAA 11/05 提案复述/第五档 MS neocloud·OpenAI/Arm/QCOM 高管软/第一–五档 JPM 424B2·ZION 13F·CCJ 6-K·AEP 144·JPM FWP 与价量本档一律标「续」，不把上档正文当本窗新发现）；OBS-036：相对 :34 档约 **+4 分钟**（触发 ~19:38Z），只记**勿改 cron**；本窗条目均重新拉源判定）
时间窗（美东）：**2026-11-06 13:35 – 约 14:38 ET**（港时约 02:35 – 03:38 Sat HKT；EST UTC−5）
行情状态：RTH 已开约 5 小时；Yahoo chart 取样约 **14:3x ET / 03:3x HKT Sat**。盘前已 SHORT 非农；第一～五档 SILENT；本窗指数/芯片较第五档大致持平或再抬一小段（价量延续）。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines `connected=false`）→ Finnhub 钥匙串不可达；**不要硬连**
- ❌ **Mac mini 离线**（`072d4fa3-…`）→ HMAC/Gateway 不可达；**不要硬连**
- 持仓：双机离线 → 回退 **2026-10-10 05:07 HKT 快照**（明确标注）
- 选股：GitHub main `restart/engine/config/stock_picks.json` **64**；universe unique **67**
- Finnhub ❌：双机离线 → **跳过**（`finnhub_news.json={"skipped":true,"reason":"MacBook+Mac mini offline"}`）；calls=0
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **13:35 – 约 14:50 ET**，**67/67 读取成功**，本窗命中 **4**（**JPM 424B2×2**；**JPM FWP×1**；**D SCHEDULE 13G/A×1**）；**持仓四标的 0**（第五档窗外 12:39–13:27 JPM×9 + FWP×1 + AEP 144 不重复计）
- 公开 RSS ✅：CNBC Top **8** / Economy **1** / Markets **0** / Tech **3**；**Fed press_all 0**、**press_monetary 0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（盘中延续、芯片反弹、SPCX/DB/FAA/选举续、Fed Daly 讲话软、非农续、Cathie/ARK 软）
- 关注：**关注列表暂不可用**（双机离线）；watch=NOK 沿用进宇宙
- 失败 / 降级：双机离线；Finnhub 跳过；持仓快照回退；关注面板不可用

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。

| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook+Mac mini 离线 → 快照 10/10 05:07 HKT | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 选股 | GitHub main stock_picks.json | ✅ 64 | （略，同宇宙 67） |
| 关注·面板/峰哥 | 双机离线 → 面板暂不可用；沿用 watch=NOK | ⚠️ 沿用 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

### 1. 宏观
1. **十月非农超预期 · 盘中续播（续；不抬）**：盘前已 SHORT 推 BLS **+165k** / 失业率 **4.1%**。本窗 CNBC Economy/Top 约 **14:25**「employment trend… beneath strong job numbers」、Yahoo Live 仍复述同题与加息押注。→ **盘前已抬 major_macro 并 SHORT → 本档标续；盘中价量 / 就业细项媒体稿 alone 不够再抬**。
2. **盘中延续反弹、较第五档大致持平（价量；不抬）**：Yahoo 约取样：道指 **51453.58（-0.13%）**、标普 **7400.14（+0.63%）**、纳指 **24646.365（+1.36%）**；VIX **24.79（-12.03%）**；^TNX **4.851（+0.29%）**。CNBC Top 约 **14:00**「Nasdaq attempts to recover… AI stocks see some buying」属盘中价量复述。→ **选举余波 + 非农后价量 alone 不够再抬 major_macro**。
3. **AI/芯片较第五档再抬一小段（价量；不抬）**：Yahoo：NVDA **187.185（+3.08%）**、AMD **444.01（+9.79%）**、MU **689.94（+5.11%）**、SNDK **819.44（+1.61%）**、AMAT **332.57（+4.17%）**、QCOM **165.95（+5.87%）**、SOXL **45.57（+11.5%）**。第五档已写 MS neocloud / OpenAI·Arm·QCOM 高管软稿本窗 CNBC Tech 约 **13:35–13:40** 仍见重印 → **续**。QCOM 财报拖累叙事盘前已记 → **板块价量 + 软稿 alone 不够抬**。
4. **Fed Daly 讲话（软；不抬）**：CNBC 约 **14:05** / Investing.com 约 **13:35** SF Fed 主席 Mary Daly：「more rate hikes likely」/「treadmill of high inflation」；无新 FOMC 决议、无系统性政策突变。→ **个体官员采访软稿；与盘前非农后加息押注同题续写，alone 不够抬 major_macro**（非农本身已盘前抬过）。
5. **油价 / 同题续（不抬）**：Yahoo 约 WTI **90.86（+0.38%）**、Brent **98.37（+0.08%）** → **同题 alone 不够再抬**。
6. **人事/旁注（软；不抬）**：CNBC Top 约 **14:39**「Stephen Miller… chief of staff」属政治人事软稿（贴窗沿），**不够抬 major_macro**。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续：选举/Musk 政治溢价媒体 + Deutsche Bank「buy the dip」分析师稿重印 + FAA 11/05 提案媒体复述 + 价量回补再抬 + Qualcomm/$40B 旧题 + ARK/Cathie 软**。
   - **价量**：Yahoo 约 **134.0（+8.4%）**（较第五档约 +7.48% 再抬）。
   - **媒体**：Yahoo/Fool 约 **14:18–14:20**「Why SpaceX Stock Is Up」「Texas Gov.-Elect… Fantastic News」属选举/政治溢价媒体续写；GNews 约 **14:20**「Qualcomm Deal, ARK Buying and FAA Relief」叠旧题；Yahoo 约 **13:58** Cathie/ARK 加仓叙事属机构软稿。**11/04 已短推 Qualcomm；盘前/第一～五档已标续** → **勿再抬**；$40B / DB dip / FAA 续。
   - **EDGAR**：本窗持仓 **0** → **价量/分析师/媒体续写 alone 不够再抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续：芯片板块盘中反弹再抬 + Classiq 旧条款 / CEO 11/02 增持媒体复述**。
   - **价量**：Yahoo 约 **56.59（+8.31%）**（较第五档约 +8.03% 略抬）。
   - **媒体**：Yahoo/GNews 约 **14:20–14:31**「Intel and AMD in Focus」「Trump-backed chip stocks」；TipRanks 约 **14:38** 软评；Classiq 条款与 CEO 增持 **盘前/第一–五档已记** → **CONT，不抬**。
   - **EDGAR**：本窗持仓 **0** → **价量 alone + 旧并购/增持复述不够再抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **续：软**。
   - Yahoo 约 **7.66（+2.68%）**；本窗 Yahoo/GNews **0** 新硬题；Moody Baa3 / Hotwire / FMR 13G/A / AI-RAN 旧稿 **盘前及更早已标续**；无新 6-K/硬申报 → **续，不抬**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· Yahoo 约 **75.78（+4.19%）**；GNews 约 **14:15**「Moved Up by 4.58%… Full Analysis」属价量软稿；盘前已记 **10-Q**（=10/15 已披露业绩归档）→ **续，不算 material_new**。

#### 选股 / 关注命中（摘要）
5. **【选股】QCOM 相关旁注（非持仓）** · 约 **165.95（+5.87%）**；TIKR/Yahoo 约 **14:25** CEO「data center ramp supply bound」属高管软；指引/手机芯片叙事盘前已记；与 SPCX Qualcomm 协议同题续 → 选股/板块背景，不抬 major。
6. **【选股】NVDA / AMD / MU / SNDK / AMAT / CRWV / NBIS / GEV / TSLA** · 盘中芯片/AI 基建仍偏正且较第五档再抬或持平（AMD 约 **444.01（+9.79%）**、NBIS 约 **129.04（+7.2%）**、TSLA 约 **360.424（+4.87%）**、CRWV 约 **45.46（+4.12%）** 等）→ 选股旁注。
7. **【选股】AAPL / AMZN / GOOGL / MSFT / META** · 分化（GOOGL/META/AMZN 偏正；AAPL 近平；MSFT 约 **533.3（-0.49%）**）；Yahoo 约 **14:26** Google Wyoming 数据中心软稿 → 选股旁注。
8. **【选股】JPM** · 本窗例行 **424B2×2** + **FWP×1**（约 13:50–14:36 ET；第五档 12:39–13:27 不重复）。
9. **【选股】D（Dominion）** · 本窗 Accepted **SCHEDULE 13G/A×1**（约 14:35 ET）→ 例行持股变动申报，选股旁注，不抬。
10. **【关注】NOK** · 见持仓条。

### SEC EDGAR（11/06 13:35 ET – 约 14:50 ET）
- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**4**（JPM **424B2×2**；JPM **FWP×1**；D **SCHEDULE 13G/A×1**；约 13:50–14:36 ET）
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 例行 424B / FWP / 13G/A **不够抬** material_new_holding；第五档窗外命中不重复计

### 行情样本（Yahoo chart ~14:3x ET）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 75.78 | 4.19 |
| INTC | 56.59 | 8.31 |
| NOK | 7.66 | 2.68 |
| SPCX | 134.0 | 8.4 |
| ^DJI | 51453.58 | -0.13 |
| ^GSPC | 7400.14 | 0.63 |
| ^IXIC | 24646.365 | 1.36 |
| CL=F | 90.86 | 0.38 |
| BZ=F | 98.37 | 0.08 |
| ^VIX | 24.79 | -12.03 |
| ^TNX | 4.851 | 0.29 |
| QCOM | 165.95 | 5.87 |

### 盘中突发提示
- 无持仓新硬申报；无 FOMC 决议/突发政策硬冲击。
- **十月非农**盘前已 SHORT → 本档 **续**；盘中对非农的涨跌/就业细项 alone **不抬**。
- **Fed Daly**「更多加息可能」属官员采访软稿 → **不抬** major_macro。
- SPCX Qualcomm 协议（11/04 已 PUSH）、$40B 融资二次营销、民主党翻控众参、QCOM 拖累叙事、Deutsche Bank 分析师 dip 稿、FAA 11/05 提案媒体复述、第五档 MS neocloud·高管软均 **续**；盘中道/纳分化与芯片再抬属价量反应，**不抬短推旗**。
- INTC/NOK/IBKR 无本窗新 EDGAR；Classiq/Hotwire/Moody/IBKR 10-Q 归档/AI-RAN 旧稿复述均续。
- 降级：MacBook+Mac mini 双机离线；Finnhub 跳过；持仓 10/10 快照；关注列表暂不可用。

### 推送判定
- `material_new_holding_event` = **false**（Qualcomm 协议 11/04 已 PUSH→续；$40B 续；Deutsche Bank/FAA/价量/ARK/媒体复述不够；INTC Classiq/NOK/IBKR 软续；持仓 EDGAR 0）
- `major_macro` = **false**（十月非农盘前已 SHORT→续；盘中涨跌/芯片再抬/加息押注/Fed Daly 软稿 alone 不够；油价同题不够；无新 FOMC）
- `should_push_user` = **false** → **SILENT**（不短推峰哥）

---
来源：SEC EDGAR（submissions acceptance→EST）、Finnhub company-news（跳过·双机离线）、CNBC RSS、Fed press RSS、Yahoo/Google News RSS、Yahoo Finance chart、WebSearch（CNBC/Yahoo/Investing.com/Fool/TipRanks/TIKR/StreetInsider 等公开页）。只读，不下单，不含买卖建议。



## 盘中 · 2026-11-06 约 13:35 ET（02:35 HKT Sat Nov 7）· 定时 · 盘中新闻 · 第五档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第五档**盘中；slot=`fifth ~13:35 ET / 02:35 HKT Sat Nov 7`；触发 UTC `2026-11-06T18:35:49.991Z`；接第四档终点 ≈ **12:39 ET**；**OBS-038 同日第五档盘中旗标**（盘前 **SHORT** 已推十月非农；第一/第二/第三/第四档 **SILENT**；非农/盘中价量、Qualcomm/$40B/选举/QCOM 拖累/INTC Classiq/NOK 软续/IBKR 10-Q 归档/Deutsche Bank dip 稿/FAA 11/05 提案复述/第四档 CoreWeave 债息·OpenAI soft/第一–四档 JPM 424B2·ZION 13F·CCJ 6-K 与价量本档一律标「续」，不把上档正文当本窗新发现）；OBS-036：相对 :34 档约 **+1 分钟**（触发 ~18:35Z），只记**勿改 cron**；本窗条目均重新拉源判定）
时间窗（美东）：**2026-11-06 12:39 – 约 13:35 ET**（港时约 01:39 – 02:35 Sat HKT；EST UTC−5）
行情状态：RTH 已开约 4 小时；Yahoo chart 取样约 **13:3x ET / 02:3x HKT Sat**。盘前已 SHORT 非农；第一/二/三/四档 SILENT；本窗指数/芯片较第四档再抬一段（价量延续）。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines `connected=false`）→ Finnhub 钥匙串不可达；**不要硬连**
- ❌ **Mac mini 离线**（`072d4fa3-…`）→ HMAC/Gateway 不可达；**不要硬连**
- 持仓：双机离线 → 回退 **2026-10-10 05:07 HKT 快照**（明确标注）
- 选股：GitHub main `restart/engine/config/stock_picks.json` **64**；universe unique **67**
- Finnhub ❌：双机离线 → **跳过**（`finnhub_news.json={"skipped":true,"reason":"MacBook+Mac mini offline"}`）；calls=0
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **12:39 – 约 13:50 ET**，**67/67 读取成功**，本窗命中 **11**（**JPM 424B2×9**；**JPM FWP×1**；**AEP 144×1**）；**持仓四标的 0**（第四档窗外 11:44–12:40 JPM×15 + CCJ 6-K 不重复计）
- 公开 RSS ✅：CNBC Top **5** / Economy **0** / Markets **1** / Tech **1**；**Fed press_all 0**、**press_monetary 0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（盘中延续、芯片反弹、SPCX/DB/FAA/选举续、MS neocloud 软、OpenAI/Arm/QCOM 高管软、非农续）
- 关注：**关注列表暂不可用**（双机离线）；watch=NOK 沿用进宇宙
- 失败 / 降级：双机离线；Finnhub 跳过；持仓快照回退；关注面板不可用

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。

| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook+Mac mini 离线 → 快照 10/10 05:07 HKT | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 选股 | GitHub main stock_picks.json | ✅ 64 | （略，同宇宙 67） |
| 关注·面板/峰哥 | 双机离线 → 面板暂不可用；沿用 watch=NOK | ⚠️ 沿用 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

### 1. 宏观
1. **十月非农超预期 · 盘中续播（续；不抬）**：盘前已 SHORT 推 BLS **+165k** / 失业率 **4.1%**。本窗 GNews/TipRanks/Yahoo Live 仍复述同题与「加息押注」媒体稿。→ **盘前已抬 major_macro 并 SHORT → 本档标续；盘中价量 / 加息押注媒体稿 alone 不够再抬**。
2. **盘中延续反弹、较第四档再抬（价量；不抬）**：Yahoo 约取样：道指 **51502.08（-0.04%）**、标普 **7403.26（+0.67%）**、纳指 **24644.082（+1.35%）**；VIX **25.71（-8.77%）**；^TNX **4.839（+0.04%）**。Yahoo/TipRanks midday 属盘中价量复述。→ **选举余波 + 非农后价量 alone 不够再抬 major_macro**。
3. **AI/芯片较第四档再抬（价量；不抬）**：Yahoo：NVDA **187.055（+3.0%）**、AMD **440.418（+8.91%）**、MU **686.995（+4.66%）**、SNDK **825.51（+2.37%）**、AMAT **332.105（+4.03%）**、QCOM **164.795（+5.13%）**、SOXL **45.097（+10.34%）**。CNBC Top 约 **13:31** Microsoft「用更少 neocloud」/AI 建设承压、Tech 约 **13:35** OpenAI/Arm/Qualcomm 高管回应选举后 AI 抛售属 AI 基建/高管软稿续写（第四档已有 CoreWeave 债息·OpenAI soft）。QCOM 财报拖累叙事盘前已记 → **板块价量 + 软稿 alone 不够抬**。
4. **油价 / 同题续（不抬）**：Yahoo 约 WTI **89.93（-0.65%）**、Brent **97.3（-1.01%）**；GNews OilPrice 钻机/油价软稿 → **同题 alone 不够再抬**。
5. **利率 / Fed（软；不抬）**：Fed Monetary / press_all 本窗 **0**；无新 FOMC 决议；仅有非农后加息押注 + AI 软稿 → **软，不够抬 major_macro**（非农本身已盘前抬过；MS neocloud/高管软稿 alone 不算系统性硬冲击）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续：选举/Musk 政治溢价媒体 + Deutsche Bank「buy the dip」分析师稿重印 + FAA 11/05 提案媒体复述 + 价量回补再抬 + Qualcomm/$40B 旧题**。
   - **价量**：Yahoo 约 **132.87（+7.48%）**（较第四档约 +5.98% 再抬）。
   - **媒体**：CNBC Top/Markets 约 **12:43**「Dem retribution… Deutsche Bank says buy the dip」（**第二/三/四档已写**同题重印）；Yahoo 约 **13:21**「chip rebound live」含 SPCX 旁注；Investing.com/Yahoo/BeInCrypto Musk 合同/选举叙事属媒体续写（**非本窗新硬申报**）。**11/04 已短推 Qualcomm；盘前/第一/二/三/四档已标续** → **勿再抬**；$40B 续。
   - **EDGAR**：本窗持仓 **0** → **价量/分析师/媒体续写 alone 不够再抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续：芯片板块盘中反弹再抬 + Classiq 旧条款 / CEO 11/02 增持媒体复述**。
   - **价量**：Yahoo 约 **56.447（+8.03%）**（较第四档约 +5.95% 再抬）。
   - **媒体**：GNews/Beinsure 约 **13:30**「AI stocks rebound… Intel」；Yahoo Live 含 Intel 领涨芯片；Classiq 条款与 CEO 增持 **盘前/第一–四档已记** → **CONT，不抬**。
   - **EDGAR**：本窗持仓 **0** → **价量 alone + 旧并购/增持复述不够再抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **续：软**。
   - Yahoo 约 **7.675（+2.88%）**；本窗 Yahoo/GNews **0** 新硬题；Moody Baa3 / Hotwire / FMR 13G/A / AI-RAN 旧稿 **盘前及更早已标续**；无新 6-K/硬申报 → **续，不抬**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· Yahoo 约 **75.94（+4.41%）**；本窗 Yahoo/GNews **0**；盘前已记 **10-Q**（=10/15 已披露业绩归档）→ **续，不算 material_new**。

#### 选股 / 关注命中（摘要）
5. **【选股】QCOM 相关旁注（非持仓）** · 约 **164.795（+5.13%）**；CNBC Tech 高管回应属软；指引/手机芯片叙事盘前已记；与 SPCX Qualcomm 协议同题续 → 选股/板块背景，不抬 major。
6. **【选股】NVDA / AMD / MU / SNDK / AMAT / CRWV / NBIS / GEV / TSLA** · 盘中芯片/AI 基建仍偏正且较第四档再抬（AMD 约 **440.418（+8.91%）**、NBIS 约 **128.601（+6.84%）**、TSLA 约 **359.9（+4.72%）**、CRWV 约 **45.07（+3.23%）** 等）；MS neocloud 软稿见宏观 → 选股旁注。
7. **【选股】AAPL / AMZN / GOOGL / MSFT / META** · 分化（GOOGL/META/AMZN 偏正；AAPL 近平；MSFT 约 **532.605（-0.62%）**）→ 选股旁注。
8. **【选股】JPM** · 本窗例行 **424B2×9** + **FWP×1**（约 12:39–13:27 ET；第四档 11:44–12:40×15 不重复）。
9. **【选股】AEP** · 本窗 Accepted **144×1**（约 12:53 ET）→ 例行拟售申报，选股旁注，不抬。
10. **【关注】NOK** · 见持仓条。

### SEC EDGAR（11/06 12:39 ET – 约 13:50 ET）
- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**11**（JPM **424B2×9**；JPM **FWP×1**；AEP **144×1**；约 12:39–13:27 ET）
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 例行 424B / FWP / 144 **不够抬** material_new_holding；第四档窗外命中不重复计

### 行情样本（Yahoo chart ~13:3x ET）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 75.94 | 4.41 |
| INTC | 56.447 | 8.03 |
| NOK | 7.675 | 2.88 |
| SPCX | 132.87 | 7.48 |
| ^DJI | 51502.08 | -0.04 |
| ^GSPC | 7403.26 | 0.67 |
| ^IXIC | 24644.082 | 1.35 |
| CL=F | 89.93 | -0.65 |
| BZ=F | 97.3 | -1.01 |
| ^VIX | 25.71 | -8.77 |
| ^TNX | 4.839 | 0.04 |
| QCOM | 164.795 | 5.13 |

### 盘中突发提示
- 无持仓新硬申报；无 FOMC 决议/突发政策硬冲击。
- **十月非农**盘前已 SHORT → 本档 **续**；盘中对非农的涨跌/加息押注 alone **不抬**。
- SPCX Qualcomm 协议（11/04 已 PUSH）、$40B 融资二次营销、民主党翻控众参、QCOM 拖累叙事、Deutsche Bank 分析师 dip 稿、FAA 11/05 提案媒体复述、第四档 CoreWeave 债息·OpenAI soft 均 **续**；盘中道/纳分化与芯片再抬属价量反应，**不抬短推旗**。
- MS neocloud 整合 / OpenAI·Arm·QCOM 高管软稿属 AI 基建/高管续写，**alone 不够抬 major_macro**。
- INTC/NOK/IBKR 无本窗新 EDGAR；Classiq/Hotwire/Moody/IBKR 10-Q 归档/AI-RAN 旧稿复述均续。
- 降级：MacBook+Mac mini 双机离线；Finnhub 跳过；持仓 10/10 快照；关注列表暂不可用。

### 推送判定
- `material_new_holding_event` = **false**（Qualcomm 协议 11/04 已 PUSH→续；$40B 续；Deutsche Bank/FAA/价量/媒体复述不够；INTC Classiq/NOK/IBKR 软续；持仓 EDGAR 0）
- `major_macro` = **false**（十月非农盘前已 SHORT→续；盘中涨跌/芯片再抬/加息押注/MS neocloud·高管软稿 alone 不够；油价同题不够；无新 FOMC）
- `should_push_user` = **false** → **SILENT**（不短推峰哥）

---
来源：SEC EDGAR（submissions acceptance→EST）、Finnhub company-news（跳过·双机离线）、CNBC RSS、Fed press RSS、Yahoo/Google News RSS、Yahoo Finance chart、WebSearch（CNBC/Yahoo/Investing.com/TipRanks/Beinsure/BeInCrypto/OilPrice 等公开页）。只读，不下单，不含买卖建议。


## 盘中 · 2026-11-06 约 12:39 ET（01:39 HKT Sat Nov 7）· 定时 · 盘中新闻 · 第四档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第四档**盘中；slot=`fourth ~12:39 ET / 01:39 HKT Sat Nov 7`；触发 UTC `2026-11-06T17:39:41.689Z`；接第三档终点 ≈ **11:35 ET**；**OBS-038 同日第四档盘中旗标**（盘前 **SHORT** 已推十月非农；第一/第二/第三档 **SILENT**；非农/盘中价量、Qualcomm/$40B/选举/QCOM 拖累/INTC Classiq/NOK 软续/IBKR 10-Q 归档/Deutsche Bank dip 稿/FAA 11/05 提案复述/第一二三档 JPM 424B2·ZION 13F 与价量本档一律标「续」，不把上档正文当本窗新发现）；OBS-036：相对 :34 档约 **+5 分钟**（触发 ~17:39Z），只记**勿改 cron**；本窗条目均重新拉源判定）
时间窗（美东）：**2026-11-06 11:35 – 约 12:39 ET**（港时约 00:35 – 01:39 Sat HKT；EST UTC−5）
行情状态：RTH 已开约 3 小时；Yahoo chart 取样约 **12:3x ET / 01:3x HKT Sat**。盘前已 SHORT 非农；第一/二/三档 SILENT；本窗指数/芯片仍偏正但较第三档高点回吐一段涨幅（价量延续）。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines `connected=false`）→ Finnhub 钥匙串不可达；**不要硬连**
- ❌ **Mac mini 离线**（`072d4fa3-…`）→ HMAC/Gateway 不可达；**不要硬连**
- 持仓：双机离线 → 回退 **2026-10-10 05:07 HKT 快照**（明确标注）
- 选股：GitHub main `restart/engine/config/stock_picks.json` **64**；universe unique **67**
- Finnhub ❌：双机离线 → **跳过**（`finnhub_news.json={"skipped":true,"reason":"MacBook+Mac mini offline"}`）；calls=0
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **11:35 – 约 12:50 ET**，**67/67 读取成功**，本窗命中 **16**（**JPM 424B2×15**；**CCJ 6-K×1**）；**持仓四标的 0**（第三档窗外 10:44–11:20 JPM×5 + ZION 13F 不重复计）
- 公开 RSS ✅：CNBC Top **7** / Economy **0** / Markets **2** / Tech **1**；**Fed press_all 0**、**press_monetary 0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（盘中延续、芯片/CoreWeave 债息、OpenAI CFO、SPCX/FAA/DB、INTC、NOK AI-RAN 复述、非农续）
- 关注：**关注列表暂不可用**（双机离线）；watch=NOK 沿用进宇宙
- 失败 / 降级：双机离线；Finnhub 跳过；持仓快照回退；关注面板不可用

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。

| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook+Mac mini 离线 → 快照 10/10 05:07 HKT | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 选股 | GitHub main stock_picks.json | ✅ 64 | （略，同宇宙 67） |
| 关注·面板/峰哥 | 双机离线 → 面板暂不可用；沿用 watch=NOK | ⚠️ 沿用 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

### 1. 宏观
1. **十月非农超预期 · 盘中续播（续；不抬）**：盘前已 SHORT 推 BLS **+165k** / 失业率 **4.1%**。本窗 Yahoo Live/Sharecast 等仍复述同题与「加息押注」媒体稿。→ **盘前已抬 major_macro 并 SHORT → 本档标续；盘中价量 / 加息押注媒体稿 alone 不够再抬**。
2. **盘中延续反弹但自第三档高点回吐（价量；不抬）**：Yahoo 约取样：道指 **51450.15（-0.14%）**、标普 **7390.99（+0.51%）**、纳指 **24571.904（+1.06%）**；VIX **24.21（-14.09%）**；^TNX **4.853（+0.33%）**。CNBC Top 约 **12:35**「biggest moves midday」属盘中价量复述。→ **选举余波 + 非农后价量 alone 不够再抬 major_macro**。
3. **AI/芯片涨幅较第三档收窄（价量；不抬）**：Yahoo：NVDA **186.025（+2.44%）**、AMD **435.8（+7.76%）**、MU **684.005（+4.21%）**、SNDK **824.675（+2.26%）**、AMAT **331.61（+3.87%）**、QCOM **163.23（+4.13%）**、SOXL **44.28（+8.34%）**。CNBC 约 **12:09/12:24** CoreWeave 债息逾 **16%**、OpenAI CFO「继续投数据中心」属 AI 信用/高管软稿续写（第三档已有 OpenAI·Hassett 软稿）。QCOM 财报拖累叙事盘前已记 → **板块价量 + 软稿 alone 不够抬**。
4. **油价 / 同题续（不抬）**：Yahoo 约 WTI **90.17（-0.39%）**、Brent **97.56（-0.74%）** → **同题 alone 不够再抬**。
5. **利率 / Fed（软；不抬）**：Fed Monetary / press_all 本窗 **0**；无新 FOMC 决议；仅有非农后加息押注 + AI 信用应力媒体稿 → **软，不够抬 major_macro**（非农本身已盘前抬过；CoreWeave 债息软稿 alone 不算系统性硬冲击）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续：选举/Musk 政治溢价媒体 + Deutsche Bank「buy the dip」分析师稿重印 + FAA 11/05 提案媒体复述 + 价量回补收窄 + Qualcomm/$40B 旧题**。
   - **价量**：Yahoo 约 **131.014（+5.98%）**（较第三档约 +6.01% 略收）。
   - **媒体**：Yahoo 约 **11:35–12:22**「Deutsche Bank says buy…」「Apple/Meta/Musk Face New Threat From Democrats」「AI stocks bounce」属选举叙事与**第二/三档已写** DB 分析师稿重印；MarketWatch/Investing.com FAA 精简许可提案复述（**非本窗新硬申报**）。**11/04 已短推 Qualcomm；盘前/第一/二/三档已标续** → **勿再抬**；$40B 续。
   - **EDGAR**：本窗持仓 **0** → **价量/分析师/媒体续写 alone 不够再抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续：芯片板块盘中反弹收窄 + Classiq 旧条款 / CEO 11/02 增持媒体复述**。
   - **价量**：Yahoo 约 **55.36（+5.95%）**（较第三档约 +6.99% 收窄）。
   - **媒体**：Yahoo/TIKR 约 **11:37–12:33**「chip rebound / Morningstar scorecard」含 Intel；以色列工厂扰动与 CEO 增持属前窗已知 → **CONT，不抬**。Classiq 条款盘前已记。
   - **EDGAR**：本窗持仓 **0** → **价量 alone + 旧并购/增持复述不够再抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **续：软**。
   - Yahoo 约 **7.655（+2.61%）**；GNews 约 **11:59**「AI-RAN partnership… commercial deployment」属 **10/21** 旧稿媒体复述；Moody Baa3 / Hotwire / FMR 13G/A **盘前及更早已标续**；无新 6-K/硬申报 → **续，不抬**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· Yahoo 约 **75.705（+4.09%）**；GNews 约 **11:51**「October DARTs Rebound」属活动量软稿；盘前已记 **10-Q**（=10/15 已披露业绩归档）→ **续，不算 material_new**。

#### 选股 / 关注命中（摘要）
5. **【选股】QCOM 相关旁注（非持仓）** · 约 **163.23（+4.13%）**；指引/手机芯片叙事盘前已记；与 SPCX Qualcomm 协议同题续 → 选股/板块背景，不抬 major。
6. **【选股】NVDA / AMD / MU / SNDK / AMAT / CRWV / NBIS / GEV / TSLA** · 盘中芯片/AI 基建仍偏正但涨幅自第三档收窄（AMD 约 **435.8（+7.76%）**、NBIS 约 **126.96（+5.47%）**、TSLA 约 **358.47（+4.3%）**、CRWV 约 **44.53（+1.99%）** 等）→ 选股旁注；CoreWeave 债息软稿见宏观。
7. **【选股】AAPL / AMZN / GOOGL / MSFT / META** · 分化（GOOGL/META/AMZN 偏正；AAPL/MSFT 近平）→ 选股旁注。
8. **【选股】JPM** · 本窗例行 **424B2×15**（约 11:44–12:40 ET；第三档 10:44–11:12×5 不重复）。
9. **【选股】CCJ** · 本窗 Accepted **6-K×1**（约 11:44 ET）→ 例行外国发行人申报，选股旁注，不抬。
10. **【关注】NOK** · 见持仓条。

### SEC EDGAR（11/06 11:35 ET – 约 12:50 ET）
- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**16**（JPM **424B2×15**；CCJ **6-K×1**；约 11:44–12:40 ET）
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 例行 424B / 6-K **不够抬** material_new_holding；第三档窗外命中不重复计

### 行情样本（Yahoo chart ~12:3x ET）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 75.705 | 4.09 |
| INTC | 55.36 | 5.95 |
| NOK | 7.655 | 2.61 |
| SPCX | 131.014 | 5.98 |
| ^DJI | 51450.15 | -0.14 |
| ^GSPC | 7390.99 | 0.51 |
| ^IXIC | 24571.904 | 1.06 |
| CL=F | 90.17 | -0.39 |
| BZ=F | 97.56 | -0.74 |
| ^VIX | 24.21 | -14.09 |
| ^TNX | 4.853 | 0.33 |
| QCOM | 163.23 | 4.13 |

### 盘中突发提示
- 无持仓新硬申报；无 FOMC 决议/突发政策硬冲击。
- **十月非农**盘前已 SHORT → 本档 **续**；盘中对非农的涨跌/加息押注 alone **不抬**。
- SPCX Qualcomm 协议（11/04 已 PUSH）、$40B 融资二次营销、民主党翻控众参、QCOM 拖累叙事、Deutsche Bank 分析师 dip 稿（第二/三档已写）、FAA 11/05 提案媒体复述均 **续**；盘中道/纳分化与芯片涨幅收窄属价量反应，**不抬短推旗**。
- CoreWeave 债息逾 16% / OpenAI CFO 数据中心软稿属 AI 信用/高管续写，**alone 不够抬 major_macro**。
- INTC/NOK/IBKR 无本窗新 EDGAR；Classiq/Hotwire/Moody/IBKR 10-Q 归档/AI-RAN 旧稿复述均续。
- 降级：MacBook+Mac mini 双机离线；Finnhub 跳过；持仓 10/10 快照；关注列表暂不可用。

### 推送判定
- `material_new_holding_event` = **false**（Qualcomm 协议 11/04 已 PUSH→续；$40B 续；Deutsche Bank/FAA/价量/媒体复述不够；INTC Classiq/NOK AI-RAN 旧稿/IBKR DARTs 软续；持仓 EDGAR 0）
- `major_macro` = **false**（十月非农盘前已 SHORT→续；盘中涨跌/芯片回吐/加息押注/CoreWeave 债息·OpenAI 软稿 alone 不够；油价同题不够；无新 FOMC）
- `should_push_user` = **false** → **SILENT**（不短推峰哥）

---
来源：SEC EDGAR（submissions acceptance→EST）、Finnhub company-news（跳过·双机离线）、CNBC RSS、Fed press RSS、Yahoo/Google News RSS、Yahoo Finance chart、WebSearch（CNBC/Yahoo/MarketWatch/Investing.com/AP/Sharecast/TIKR 等公开页）。只读，不下单，不含买卖建议。

## 盘中 · 2026-11-06 约 11:35 ET（00:35 HKT Sat Nov 7）· 定时 · 盘中新闻 · 第三档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第三档**盘中；slot=`third ~11:35 ET / 00:35 HKT Sat Nov 7`；触发 UTC `2026-11-06T16:35:14.559Z`；接第二档终点 ≈ **10:37 ET**；**OBS-038 同日第三档盘中旗标**（盘前 **SHORT** 已推十月非农；第一/第二档 **SILENT**；非农/盘中价量、Qualcomm/$40B/选举/QCOM 拖累/INTC Classiq/NOK 软续/IBKR 10-Q 归档/Deutsche Bank dip 稿/第一二档 JPM 424B2 与价量本档一律标「续」，不把上档正文当本窗新发现）；OBS-036：相对 :34 档约 **+1 分钟**（触发 ~16:35Z），只记**勿改 cron**；本窗条目均重新拉源判定）
时间窗（美东）：**2026-11-06 10:37 – 约 11:35 ET**（港时约 23:37 Fri – 00:35 Sat HKT；EST UTC−5）
行情状态：RTH 已开约 2 小时；Yahoo chart 取样约 **11:3x ET / 00:3x HKT Sat**。盘前已 SHORT 非农；第一/第二档 SILENT；本窗指数/芯片仍偏正，纳指/芯片较第二档再抬一段但属价量延续。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines `connected=false`）→ Finnhub 钥匙串不可达；**不要硬连**
- ❌ **Mac mini 离线**（`072d4fa3-…`）→ HMAC/Gateway 不可达；**不要硬连**
- 持仓：双机离线 → 回退 **2026-10-10 05:07 HKT 快照**（明确标注）
- 选股：GitHub main `restart/engine/config/stock_picks.json` **64**；universe unique **67**
- Finnhub ❌：双机离线 → **跳过**（`finnhub_news.json={"skipped":true,"reason":"MacBook+Mac mini offline"}`）；calls=0
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **10:37 – 约 11:50 ET**，**67/67 读取成功**，本窗命中 **6**（**JPM 424B2×5**；**ZION 13F-HR×1**）；**持仓四标的 0**（第二档窗外 09:49–10:22 JPM×4 不重复计）
- 公开 RSS ✅：CNBC Top **7** / Economy **1** / Markets **1** / Tech **1**；**Fed press_all 0**、**press_monetary 0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（盘中延续、芯片/QCOM、SPCX、INTC、非农/加息押注、油价、OpenAI/Hassett 数据中心软稿）
- 关注：**关注列表暂不可用**（双机离线）；watch=NOK 沿用进宇宙
- 失败 / 降级：双机离线；Finnhub 跳过；持仓快照回退；关注面板不可用

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。

| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook+Mac mini 离线 → 快照 10/10 05:07 HKT | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 选股 | GitHub main stock_picks.json | ✅ 64 | （略，同宇宙 67） |
| 关注·面板/峰哥 | 双机离线 → 面板暂不可用；沿用 watch=NOK | ⚠️ 沿用 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

### 1. 宏观
1. **十月非农超预期 · 盘中续播（续；不抬）**：盘前已 SHORT 推 BLS **+165k** / 失业率 **4.1%**。本窗 CNBC Top/Economy 约 **11:06 ET** 同题续播；GNews/London Insider 约 **10:44**「complicates Fed December」属非农后媒体反应。→ **盘前已抬 major_macro 并 SHORT → 本档标续；盘中价量 / 加息押注媒体稿 alone 不够再抬**。
2. **盘中延续反弹（价量；不抬）**：Yahoo 约取样：道指 **51535.55（+0.02%）**、标普 **7423.79（+0.95%）**、纳指 **24721.877（+1.67%）**；VIX **24.84（-11.85%）**；^TNX **4.853（+0.33%）**。Yahoo/Fox/Benzinga 盘中「chip rebound / after NFP」续写。→ **选举余波 + 非农后价量 alone 不够再抬 major_macro**。
3. **AI/芯片板块仍偏正（价量；不抬）**：Yahoo：NVDA **188.88（+4.01%）**、AMD **442.864（+9.51%）**、MU **697.355（+6.24%）**、SNDK **849.39（+5.33%）**、AMAT **335.82（+5.19%）**、QCOM **166.42（+6.17%）**、SOXL **46.14（+12.89%）**。CNBC Tech 约 **11:36** OpenAI CFO「继续投数据中心」、Hassett「blue wave 不挡 AI 建设」属政策/高管软稿续写。QCOM 财报拖累叙事盘前已记 → **板块价量 + 软稿 alone 不够抬**。
4. **油价 / 同题续（不抬）**：Yahoo 约 WTI **90.77（+0.28%）**、Brent **97.88（-0.42%）**；OilPrice/FXEmpire 约 **10:54–11:30** 库存/可再生软稿 → **同题 alone 不够再抬**。
5. **利率 / Fed（软；不抬）**：Fed Monetary / press_all 本窗 **0**；无新 FOMC 决议；仅有非农后加息押注 + 周二 CPI 预告媒体稿 → **软，不够抬 major_macro**（非农本身已盘前抬过）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续：选举/Musk 政治溢价媒体 + Deutsche Bank「buy the dip」分析师稿重印 + 价量回补 + Qualcomm/$40B 旧题 + FAA 11/05 提案媒体复述**。
   - **价量**：Yahoo 约 **131.05（+6.01%）**（较第二档约 +5.9% 略抬）。
   - **媒体**：CNBC Markets 约 **11:27**「Dem retribution… Deutsche Bank says buy the dip」（**第二档已写**同题重印/续时间戳）；Yahoo 约 **11:16–11:31**「Soars 6%」「Google 旧仓位市值复述」「Tesla–SpaceX 合并更难/德州土地暂停」属选举叙事与旧仓位软稿；Investing.com 约 **10:27** 含 **11/05 FAA** 提案复述（**非本窗新硬申报**）。**11/04 已短推 Qualcomm；盘前/第一/第二档已标续** → **勿再抬**；$40B 续。
   - **EDGAR**：本窗持仓 **0** → **价量/分析师/媒体续写 alone 不够再抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续：芯片板块盘中反弹 + Classiq 旧条款 / CEO 11/02 增持媒体复述**。
   - **价量**：Yahoo 约 **55.9（+6.99%）**（较第二档约 +5.7% 再抬）。
   - **媒体**：Investing.com/StreetInsider/TradingKey 约 **10:23–11:15**「chip rebound / moved up」稿含 Intel；Classiq 条款与 CEO 增持 **盘前/第一二档已记** → **CONT，不抬**。
   - **EDGAR**：本窗持仓 **0** → **价量 alone + 旧并购/增持复述不够再抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **续：软**。
   - Yahoo 约 **7.735（+3.69%）**；本窗 Yahoo 多为欧股 ADR 软稿；Moody Baa3 / Hotwire / FMR 13G/A **盘前及更早已标续**；无新 6-K/硬申报 → **续，不抬**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· Yahoo 约 **76.087（+4.62%）**；本窗 Yahoo **0**；盘前已记 **10-Q**（=10/15 已披露业绩归档）→ **续，不算 material_new**。

#### 选股 / 关注命中（摘要）
5. **【选股】QCOM 相关旁注（非持仓）** · 约 **166.42（+6.17%）**；指引/手机芯片叙事盘前已记；与 SPCX Qualcomm 协议同题续 → 选股/板块背景，不抬 major。
6. **【选股】NVDA / AMD / MU / SNDK / AMAT / CRWV / NBIS / GEV / TSLA** · 盘中芯片/AI 基建仍偏正（AMD 约 **442.864（+9.51%）**、NBIS 约 **129.985（+7.99%）**、TSLA 约 **361.05（+5.05%）** 等）→ 选股旁注。
7. **【选股】AAPL / AMZN / GOOGL / MSFT / META** · 分化（GOOGL/META/AMZN 偏正；AAPL/MSFT 近平）→ 选股旁注。
8. **【选股】JPM** · 本窗例行 **424B2×5**（约 10:44–11:12 ET；第二档 10:03–10:22×4 不重复）。
9. **【选股】ZION** · 本窗 Accepted **13F-HR×1**（约 11:20 ET）→ 例行持仓申报，选股旁注，不抬。
10. **【关注】NOK** · 见持仓条。

### SEC EDGAR（11/06 10:37 ET – 约 11:50 ET）
- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**6**（JPM **424B2×5**；ZION **13F-HR×1**；约 10:44–11:20 ET）
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 例行 424B / 13F **不够抬** material_new_holding；第二档窗外命中不重复计

### 行情样本（Yahoo chart ~11:3x ET）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 76.087 | 4.62 |
| INTC | 55.9 | 6.99 |
| NOK | 7.735 | 3.69 |
| SPCX | 131.05 | 6.01 |
| ^DJI | 51535.55 | 0.02 |
| ^GSPC | 7423.79 | 0.95 |
| ^IXIC | 24721.877 | 1.67 |
| CL=F | 90.77 | 0.28 |
| BZ=F | 97.88 | -0.42 |
| ^VIX | 24.84 | -11.85 |
| ^TNX | 4.853 | 0.33 |
| QCOM | 166.42 | 6.17 |

### 盘中突发提示
- 无持仓新硬申报；无 FOMC 决议/突发政策硬冲击。
- **十月非农**盘前已 SHORT → 本档 **续**；盘中对非农的涨跌/加息押注 alone **不抬**。
- SPCX Qualcomm 协议（11/04 已 PUSH）、$40B 融资二次营销、民主党翻控众参、QCOM 拖累叙事、Deutsche Bank 分析师 dip 稿（第二档已写）、FAA 11/05 提案媒体复述均 **续**；盘中道/纳分化与芯片续涨属价量反应，**不抬短推旗**。
- INTC/NOK/IBKR 无本窗新 EDGAR；Classiq/Hotwire/Moody/IBKR 10-Q 归档均续。
- 降级：MacBook+Mac mini 双机离线；Finnhub 跳过；持仓 10/10 快照；关注列表暂不可用。

### 推送判定
- `material_new_holding_event` = **false**（Qualcomm 协议 11/04 已 PUSH→续；$40B 续；Deutsche Bank/FAA/价量/媒体复述不够；INTC Classiq/NOK/IBKR 软续；持仓 EDGAR 0）
- `major_macro` = **false**（十月非农盘前已 SHORT→续；盘中涨跌/芯片续涨/加息押注/OpenAI·Hassett 软稿 alone 不够；油价同题不够；无新 FOMC）
- `should_push_user` = **false** → **SILENT**（不短推峰哥）

---
来源：SEC EDGAR（submissions acceptance→EST）、Finnhub company-news（跳过·双机离线）、CNBC RSS、Fed press RSS、Yahoo/Google News RSS、Yahoo Finance chart、WebSearch（CNBC/Yahoo/Fox/Benzinga/Investing.com/StreetInsider/Motley Fool/OilPrice 等公开页）。只读，不下单，不含买卖建议。

## 盘中 · 2026-11-06 约 10:37 ET（23:37 HKT Fri Nov 6）· 定时 · 盘中新闻 · 第二档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第二档**盘中；slot=`second ~10:37 ET / 23:37 HKT`；触发 UTC `2026-11-06T15:37:00.030Z`；接第一档终点 ≈ **09:49 ET**；**OBS-038 同日第二档盘中旗标**（盘前 **SHORT** 已推十月非农；第一档 **SILENT**；非农/开盘–盘中价量、Qualcomm/$40B/选举/QCOM 拖累/INTC Classiq/NOK 软续/IBKR 10-Q 归档/第一档 JPM 424B2 与价量本档一律标「续」，不把上档正文当本窗新发现）；OBS-036：相对 :34 档约 **+3 分钟**（触发 ~15:37Z），只记**勿改 cron**；本窗条目均重新拉源判定）
时间窗（美东）：**2026-11-06 09:49 – 约 10:37 ET**（港时约 22:49 – 23:37 HKT；EST UTC−5）
行情状态：RTH 已开约 1 小时；Yahoo chart 取样约 **10:3x ET / 23:3x HKT**。盘前已 SHORT 非农；第一档 SILENT；本窗指数/芯片仍偏正但自开盘高点回吐部分涨幅。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines `connected=false`）→ Finnhub 钥匙串不可达；**不要硬连**
- ❌ **Mac mini 离线**（`072d4fa3-…`）→ HMAC/Gateway 不可达；**不要硬连**
- 持仓：双机离线 → 回退 **2026-10-10 05:07 HKT 快照**（明确标注）
- 选股：GitHub main `restart/engine/config/stock_picks.json` **64**；universe unique **67**
- Finnhub ❌：双机离线 → **跳过**（`finnhub_news.json={"skipped":true,"reason":"MacBook+Mac mini offline"}`）；calls=0
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **09:49 – 约 10:50 ET**，**67/67 读取成功**，本窗命中 **4**（**JPM 424B2×4**）；**持仓四标的 0**（第一档窗外 09:12–09:47 JPM×6 不重复计）
- 公开 RSS ✅：CNBC Top **5** / Economy **1** / Markets **1** / Tech **1**；**Fed press_all 0**、**press_monetary 0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（盘中延续、芯片/QCOM、SPCX Deutsche Bank、INTC、非农反应、油价）
- 关注：**关注列表暂不可用**（双机离线）；watch=NOK 沿用进宇宙
- 失败 / 降级：双机离线；Finnhub 跳过；持仓快照回退；关注面板不可用

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。

| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook+Mac mini 离线 → 快照 10/10 05:07 HKT | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 选股 | GitHub main stock_picks.json | ✅ 64 | （略，同宇宙 67） |
| 关注·面板/峰哥 | 双机离线 → 面板暂不可用；沿用 watch=NOK | ⚠️ 沿用 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

### 1. 宏观
1. **十月非农超预期 · 盘中续播（续；不抬）**：盘前已 SHORT 推 BLS **+165k** / 失业率 **4.1%**。本窗 CNBC Top/Economy 约 **09:57 ET** 同题续播；GNews/Invezz 约 **10:36** 谈加息押注上调属非农后媒体反应。→ **盘前已抬 major_macro 并 SHORT → 本档标续；盘中价量 / 加息赔率媒体稿 alone 不够再抬**。
2. **盘中延续反弹但自开盘高点回吐（价量；不抬）**：Yahoo 约取样：道指 **51474.66（-0.09%）**、标普 **7406.65（+0.72%）**、纳指 **24640.682（+1.34%）**；VIX **23.65（-16.08%）**；^TNX **4.874（+0.76%）**。Yahoo/Bloomberg/TipRanks 盘中「dip buy / AI 反弹」续写。→ **选举余波 + 非农后价量 alone 不够再抬 major_macro**。
3. **AI/芯片涨幅收窄（价量；不抬）**：Yahoo：NVDA **188.745（+3.93%）**、AMD **439.67（+8.72%）**、MU **683.85（+4.18%）**、SNDK **843.0（+4.53%）**、AMAT **332.71（+4.22%）**、QCOM **163.505（+4.31%）**、SOXL **44.59（+9.1%）**（较第一档开盘高点回吐）。QCOM 财报拖累叙事盘前已记 → **板块价量 alone 不够抬**。
4. **油价 / 伊朗同题续（不抬）**：Yahoo 约 WTI **90.23（-0.32%）**、Brent **97.22（-1.09%）**；OilPrice 约 **10:00** 中东/选举后策略软稿 → **同题 alone 不够再抬**。
5. **利率 / Fed（软；不抬）**：Fed Monetary / press_all 本窗 **0**；无新 FOMC 决议；仅有非农后加息押注媒体稿 → **软，不够抬 major_macro**（非农本身已盘前抬过）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续：选举/Musk 政治溢价媒体 + Deutsche Bank「buy the dip」分析师稿 + 价量回补收窄 + Qualcomm/$40B 旧题**。
   - **价量**：Yahoo 约 **130.92（+5.91%）**（较第一档约 +6.7% 收窄）。
   - **媒体**：CNBC Markets 约 **10:26**「Dem retribution fears… Deutsche Bank says buy the dip」（分析师观点/选举叙事续，非新成交或 8-K）；Yahoo/Motley Fool 约 **10:09–10:32** 反弹复述、Goldman/Apollo 仓位变动软稿、Tesla Cybertruck 产线旁注。**11/04 已短推 Qualcomm；盘前/第一档已标续** → **勿再抬**；$40B 续。
   - **EDGAR**：本窗持仓 **0** → **价量/分析师/媒体续写 alone 不够再抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续：芯片板块盘中反弹收窄 + Classiq 旧条款 / CEO 11/02 增持媒体复述**。
   - **价量**：Yahoo 约 **55.24（+5.72%）**（较第一档约 +8% 收窄）。
   - **媒体**：StreetInsider/Investing.com 约 **10:29–10:32**「chip rebound」稿含 Intel；CEO Lip-Bu Tan **11/02** 购入约 15 万股属前窗已知 → **CONT，不抬**。Classiq 条款盘前已记。
   - **EDGAR**：本窗持仓 **0** → **价量 alone + 旧并购/增持复述不够再抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **续：软**。
   - Yahoo 约 **7.615（+2.08%）**；本窗 Yahoo/GNews 多为泛基金持仓软稿；Moody Baa3 / Hotwire / FMR 13G/A **盘前及更早已标续**；无新 6-K/硬申报 → **续，不抬**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· Yahoo 约 **75.24（+3.45%）**；本窗 Yahoo **0**、GNews 分析师/十月活动软稿；盘前已记 **10-Q**（=10/15 已披露业绩归档）→ **续，不算 material_new**。

#### 选股 / 关注命中（摘要）
5. **【选股】QCOM 相关旁注（非持仓）** · 约 **163.505（+4.31%）**；指引/手机芯片叙事盘前已记 → 选股/板块背景，不抬 major。
6. **【选股】NVDA / AMD / MU / SNDK / AMAT / CRWV / NBIS / GEV / TSLA** · 盘中芯片/AI 基建仍偏正但涨幅自第一档收窄（AMD 约 **439.67（+8.72%）**、NBIS 约 **127.871（+6.23%）**、TSLA 约 **357.32（+3.97%）** 等）→ 选股旁注。
7. **【选股】AAPL / AMZN / GOOGL / MSFT / META** · 分化（GOOGL/META/AMZN 偏正；AAPL/MSFT 近平）→ 选股旁注。
8. **【选股】JPM** · 本窗例行 **424B2×4**（约 10:03–10:22 ET；第一档 09:12–09:47×6 不重复）。
9. **【选股】其他** · 本窗 Accepted 09:49–约 10:50 ET **无新增非 JPM 命中**。
10. **【关注】NOK** · 见持仓条。

### SEC EDGAR（11/06 09:49 ET – 约 10:50 ET）
- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**4**（JPM **424B2×4**；约 10:03–10:22 ET）
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 例行 424B **不够抬** material_new_holding；第一档窗外命中不重复计

### 行情样本（Yahoo chart ~10:3x ET）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 75.24 | 3.45 |
| INTC | 55.24 | 5.72 |
| NOK | 7.615 | 2.08 |
| SPCX | 130.92 | 5.91 |
| ^DJI | 51474.66 | -0.09 |
| ^GSPC | 7406.65 | 0.72 |
| ^IXIC | 24640.682 | 1.34 |
| CL=F | 90.23 | -0.32 |
| BZ=F | 97.22 | -1.09 |
| ^VIX | 23.65 | -16.08 |
| ^TNX | 4.874 | 0.76 |
| QCOM | 163.505 | 4.31 |

### 盘中突发提示
- 无持仓新硬申报；无 FOMC 决议/突发政策硬冲击。
- **十月非农**盘前已 SHORT → 本档 **续**；盘中对非农的涨跌/加息押注 alone **不抬**。
- SPCX Qualcomm 协议（11/04 已 PUSH）、$40B 融资二次营销、民主党翻控众参、QCOM 拖累叙事、Deutsche Bank 分析师 dip 稿均 **续**；盘中道/纳分化与芯片涨幅收窄属价量反应，**不抬短推旗**。
- INTC/NOK/IBKR 无本窗新 EDGAR；Classiq/Hotwire/Moody/IBKR 10-Q 归档均续。
- 降级：MacBook+Mac mini 双机离线；Finnhub 跳过；持仓 10/10 快照；关注列表暂不可用。

### 推送判定
- `material_new_holding_event` = **false**（Qualcomm 协议 11/04 已 PUSH→续；$40B 续；Deutsche Bank 分析师稿/价量/媒体复述不够；INTC Classiq/NOK/IBKR 软续；持仓 EDGAR 0）
- `major_macro` = **false**（十月非农盘前已 SHORT→续；盘中涨跌/芯片回吐/加息押注 alone 不够；油价同题不够；无新 FOMC）
- `should_push_user` = **false** → **SILENT**（不短推峰哥）

---
来源：SEC EDGAR（submissions acceptance→EST）、Finnhub company-news（跳过·双机离线）、CNBC RSS、Fed press RSS、Yahoo/Google News RSS、Yahoo Finance chart、WebSearch（CNBC/Yahoo/Bloomberg/Motley Fool/StreetInsider/Investing.com/OilPrice 等公开页）。只读，不下单，不含买卖建议。

## 盘中 · 2026-11-06 约 09:49 ET（22:49 HKT Fri Nov 6）· 定时 · 盘中新闻 · 第一档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第一档**盘中；slot=`first ~09:49 ET / 22:49 HKT`；触发 UTC `2026-11-06T14:49:05.777Z`；接盘前终点 ≈ **08:45 ET**；**OBS-038 同日第一档盘中旗标**（盘前 **SHORT** 已推十月非农；非农/开盘价量反应、Qualcomm/$40B/选举/QCOM 拖累/INTC Classiq/NOK 软续/IBKR 10-Q 归档本档一律标「续」，不把盘前正文当本窗新发现）；OBS-036：相对 :34 档约 **+15 分钟**（触发 ~14:49Z），只记**勿改 cron**；本窗条目均重新拉源判定）
时间窗（美东）：**2026-11-06 08:45 – 约 09:49 ET**（港时约 21:45 – 22:49 HKT；EST UTC−5）
行情状态：RTH 已开约 19 分钟；Yahoo chart 取样约 **09:5x ET / 22:5x HKT**（开盘后首刻）。盘前已 SHORT 非农；本窗开盘分化（道指偏弱、标普/纳指反弹、芯片大幅回补周四抛售）。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines `connected=false`）→ Finnhub 钥匙串不可达；**不要硬连**
- ❌ **Mac mini 离线**（`072d4fa3-…`）→ HMAC/Gateway 不可达；**不要硬连**
- 持仓：双机离线 → 回退 **2026-10-10 05:07 HKT 快照**（明确标注）
- 选股：GitHub main `restart/engine/config/stock_picks.json` **64**；universe unique **67**
- Finnhub ❌：双机离线 → **跳过**（`finnhub_news.json={"skipped":true,"reason":"MacBook+Mac mini offline"}`）；calls=0
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **08:45 – 约 10:00 ET**，**67/67 读取成功**，本窗命中 **6**（**JPM 424B2×6**）；**持仓四标的 0**
- 公开 RSS ✅：CNBC Top **10** / Economy **1** / Markets **0** / Tech **1**；**Fed press_all 0**、**press_monetary 0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（开盘对非农反应、芯片反弹、SPCX、INTC、Fed 加息押注、油价）
- 关注：**关注列表暂不可用**（双机离线）；watch=NOK 沿用进宇宙
- 失败 / 降级：双机离线；Finnhub 跳过；持仓快照回退；关注面板不可用

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。

| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook+Mac mini 离线 → 快照 10/10 05:07 HKT | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 选股 | GitHub main stock_picks.json | ✅ 64 | （略，同盘前） |
| 关注·面板/峰哥 | 双机离线 → 面板暂不可用；沿用 watch=NOK | ⚠️ 沿用 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

### 1. 宏观
1. **十月非农超预期 · 开盘反应（续；不抬）**：盘前已 SHORT 推 BLS **+165k** / 失业率 **4.1%** / 时薪环比 **+0.4%**、同比 **+3.1%**。本窗 CNBC Top/Economy 约 **09:41 ET** 继续播报同题；Reuters/BNN — 交易员上调 12 月加息押注（约 **80%** vs 报前约 **75%**）；Yahoo/IBD — 开盘道指承压、纳指反弹。→ **盘前已抬 major_macro 并 SHORT → 本档标续；开盘涨跌 / 加息赔率微调 alone 不够再抬**。
2. **开盘分化：纳指回补、道指偏弱（价量；不抬）**：Yahoo 约取样：道指 **51431.04（−0.18%）**、标普 **7433.12（+1.08%）**、纳指 **24809.625（+2.03%）**；VIX **26.34（−6.53%）**；^TNX **4.868（+0.64%）**。周四 AI/科技抛售后周五早盘「dip buy」叙事（Bloomberg/Yahoo）。→ **选举余波 + 非农后价量 alone 不够再抬 major_macro**。
3. **AI/芯片大幅反弹（价量；不抬）**：Yahoo：NVDA **194.72（+7.22%）**、AMD **457.77（+13.2%）**、MU **723.081（+10.16%）**、SNDK **907.77（+12.57%）**、AMAT **347.44（+8.83%）**、QCOM **162.81（+3.87%）**、SOXL 约 **+20%**；24/7 Wall St. 约 **09:05**「chip rebound from worst sell-off since 2020」。QCOM 财报拖累叙事盘前已记 → **板块价量反弹 alone 不够抬**。
4. **油价 / 伊朗同题续（不抬）**：Yahoo 约 WTI **90.41（−0.12%）**、Brent **97.79（−0.51%）**；媒体谈选举后中东和谈预期与周线承压续 → **同题 alone 不够再抬**。
5. **利率 / Fed（软；不抬）**：Fed Monetary / press_all 本窗 **0**；无新 FOMC 决议；仅有非农后加息押注媒体稿 → **软，不够抬 major_macro**（非农本身已盘前抬过）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续：Qualcomm Dragonwing/Starlink Mobile（11/04 盘前已 PUSH）+ $40B GPU 融资二次营销 + 开盘价量回补 + 媒体复述**。
   - **价量**：Yahoo 约 **131.86（+6.67%）** vs 周四收约 $123.62。
   - **媒体**：Yahoo 约 **08:55–09:32** 市值蒸发复述、Tesla/Cybertruck 产线软稿、Musk 背书方减持敞口（CNBC 约 **08:51**）；SDxCentral 约 **09:17** Starlink Mobile 基站计划媒体复述；Baron 会议前瞻软稿。**盘前已标续 / 11/04 已短推** → **勿再抬**；$40B 续。
   - **EDGAR**：本窗持仓 **0** → **价量/媒体续写 alone 不够再抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续：周四深跌后的开盘反弹 + Classiq 条款媒体复述**。
   - **价量**：Yahoo 约 **56.435（+8.01%）** vs 周四收约 $52.25。
   - **媒体**：24/7 Wall St. 约 **09:05** 芯片反弹稿含 Intel；CTech/MoneyShow Classiq **$1.9B + 至多 $350M** 或有对价条款复述（10/26 公告、前窗 10-Q 已披露）→ **CONT，不抬**。
   - **EDGAR**：本窗持仓 **0** → **价量 alone + 旧并购条款复述不够再抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **续：软**。
   - Yahoo 约 **7.775（+4.22%）**；本窗 Yahoo/GNews **0** 实质性新硬稿；Moody Baa3 / Hotwire / FMR 13G/A **盘前及更早已标续**；无新 6-K/硬申报 → **续，不抬**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· Yahoo 约 **76.25（+4.84%）**；本窗 Yahoo/GNews **0**；盘前已记 **10-Q**（=10/15 已披露业绩归档，不够抬 material）→ **续，不算 material_new**。

#### 选股 / 关注命中（摘要）
5. **【选股】QCOM 相关旁注（非持仓）** · 开盘约 **+3.9%**；指引/手机芯片叙事盘前已记 → 选股/板块背景，不抬 major。
6. **【选股】NVDA / AMD / MU / SNDK / AMAT / CRWV / NBIS / GEV / TSLA** · 开盘芯片/AI 基建价量大幅回补（AMD 约 **+13%**、NBIS 约 **+13%**、TSLA 约 **+3.5%** 等）→ 选股旁注。
7. **【选股】AAPL / AMZN / GOOGL / MSFT / META** · 分化（GOOGL/META/AMZN 偏正；AAPL/MSFT 小负）→ 选股旁注。
8. **【选股】JPM** · 本窗例行 **424B2×6**（约 09:12–09:47 ET）。
9. **【选股】其他** · 盘前窗外已列 EDGAR（MU/META/GOOGL/V/VST/NEE/XEL/SMR/OKLO 等）→ **本窗 Accepted 08:45–约 10:00 ET 无新增命中**（不重复抬）。
10. **【关注】NOK** · 见持仓条。

### SEC EDGAR（11/06 08:45 ET – 约 10:00 ET）
- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**6**（JPM **424B2×6**；约 09:12–09:47 ET）
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 例行 424B **不够抬** material_new_holding

### 行情样本（Yahoo chart ~09:5x ET）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 76.25 | +4.84 |
| INTC | 56.435 | +8.01 |
| NOK | 7.775 | +4.22 |
| SPCX | 131.86 | +6.67 |
| ^DJI | 51431.04 | −0.18 |
| ^GSPC | 7433.12 | +1.08 |
| ^IXIC | 24809.625 | +2.03 |
| CL=F | 90.41 | −0.12 |
| BZ=F | 97.79 | −0.51 |
| ^VIX | 26.34 | −6.53 |
| ^TNX | 4.868 | +0.64 |
| QCOM | 162.81 | +3.87 |

### 盘中突发提示
- 无持仓新硬申报；无 FOMC 决议/突发政策硬冲击。
- **十月非农**盘前已 SHORT → 本档 **续**；开盘对非农的涨跌/加息押注 alone **不抬**。
- SPCX Qualcomm 协议（11/04 已 PUSH）、$40B 融资二次营销、民主党翻控众参、QCOM 拖累叙事均 **续**；开盘道/纳分化与芯片大幅反弹属价量反应，**不抬短推旗**。
- INTC/NOK/IBKR 无本窗新 EDGAR；Classiq/Hotwire/Moody/IBKR 10-Q 归档均续。
- 降级：MacBook+Mac mini 双机离线；Finnhub 跳过；持仓 10/10 快照；关注列表暂不可用。

### 推送判定
- `material_new_holding_event` = **false**（Qualcomm 协议 11/04 已 PUSH→续；$40B 续；本窗仅价量/媒体复述；INTC Classiq/NOK/IBKR 软续；持仓 EDGAR 0）
- `major_macro` = **false**（十月非农盘前已 SHORT→续；开盘涨跌/芯片反弹/加息押注 alone 不够；油价同题不够；无新 FOMC）
- `should_push_user` = **false** → **SILENT**（不短推峰哥）

---
来源：SEC EDGAR（submissions acceptance→EST）、Finnhub company-news（跳过·双机离线）、CNBC RSS、Fed press RSS、Yahoo/Google News RSS、Yahoo Finance chart、WebSearch（CNBC/Yahoo/Reuters/BNN/IBD/24/7 Wall St./SDxCentral/CTech 等公开页）。只读，不下单，不含买卖建议。