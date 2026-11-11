# 盘前新闻 · 2026-11-11（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-11-10 约 14:40 ET – 2026-11-11 约 08:4x ET**（港时 11/11 约 03:40 – **约 21:3x HKT**；SUG-021 美东 **08:35** 档，本档触发 **2026-11-11T13:37:49Z ≈ 08:37:49 ET / 21:37:49 HKT**，较 08:35 目标约 **晚 3 分钟**；与 OBS-036 同类，**勿改 cron**；**周三盘前**，距 09:30 ET 开盘约 50 分钟；**美东冬令时 EST=UTC−5**；今日为**退伍军人节**：纽交所/纳斯达克**正常开市**，债券市场按 SIFMA 休市，联邦机构与多数银行放假；本日**无**已排定的美国宏观数据或美联储讲者。中间含 11/10 盘中第六档（~14:39 ET，SILENT）与 11/11 05:07 HKT 收盘后区间档（基于 11/10 周二收盘，SILENT））
行情状态：本报告**主体不取价**（文中价位、涨跌幅均为所引媒体报道或 Yahoo Finance 公开页/期货口径，**非** Gateway 持仓估值）。持仓四只与主要个股 Yahoo chart 的 `regularMarketPrice` 仍是**周二 RTH 收盘锚点**（本档拉取**无**可用 `preMarketPrice`）。股指期货与油价取样约 **08:29 ET**，VIX / `^TNX` 约 **08:24 ET**。因债券市场休市，Yahoo `^TNX` 约 **4.998%** **不能当成常规现券场内成交**。
上次运行：`intraday_news` = 2026-11-10T19:39:53Z ≈ 11/10 **约 14:39 ET**（第六档，**本窗起点**，SILENT）；`intraday_range` = 2026-11-11 05:07 HKT 收盘后区间（ok_degraded，基于 11/10 周二收盘，SILENT）；`premarket_news` = 2026-11-10T13:30:43Z（11/10 盘前，**SHORT**，十月 CPI）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`）、Mac mini ❌ **离线**（`072d4fa3-…`）：ListMachines 核实，`connected=false`；**不要硬连**。默认 HMAC/Gateway **不可达**，本档无法刷新持仓或关注。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，未把密钥拷出；本档未能从离线机器重取钥匙串）：company-news **67/67**、fail 0（初拉 60/67，末 7 只 429 已补拉成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **89**；本窗命中 **526**；持仓窗内 **38**（SPCX 30 / INTC 8 / NOK 0 / IBKR 0）；general **23**
- SEC EDGAR ✅（盒子，submissions 粗筛；acceptance→**EST −5h**）：自 11/10 **14:40 ET** 至约 11/11 **08:50 ET**，**67/67 读取成功**，miss 0；命中 **40**；**持仓 filings=0**（IBKR / INTC / NOK / SPCX 本窗均无新申报）
- 公开 RSS ✅：CNBC Top（28）/ Economy（2）/ Markets（3）/ Tech（16）；Fed press_all **本窗 0**；Fed Monetary **0**
- 补充 ✅：Yahoo Finance chart / 期货公开价（约 08:24–08:29 ET）；Yahoo / Google News RSS；[众议院书记官 roll call 317](https://clerk.house.gov/votes/2026317)；[CoreWeave 三季报原文](https://investors.coreweave.com/news/news-details/2026/CoreWeave-Reports-Strong-Third-Quarter-2026-Results/)；[SINGULUS 官网供货合同稿](https://www.singulus.com/2026/11/10/spacex-heterojunction-solar-cells-singulus/)；COST 8-K 正文；TSMC 董事会 6-K（窗前补记）；Yahoo / CNBC / BLS 日历与 WebSearch
- 失败 / 降级：两台机器均离线 → 无 live positions、关注本档未能重读；持仓沿用 **2026-10-10 05:07 HKT** 快照（快照后若有成交，股数可能不准）。关注列表**本档暂不可用**（上次成功读取为 11/10 05:11 HKT：面板 follow 空，watch=NOK；NOK 已在持仓，股票池仍 67）。Yahoo 持仓/个股无盘前价字段。`BRK.B` Yahoo chart 404（应用 `BRK-B`）。

股票池（去重 67）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | 本档 MacBook、Mac mini 均离线；沿用 10/10 05:07 HKT 快照 | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | GitHub main `restart/engine/config/stock_picks.json`（本档对照，仍为 64，`generated_at` 2026-10-04，sha `0147e1f`） | ✅ 64 | AAPL AEM AEP AES AMAT AMD AMZN AU B BE BEP BRK.B CAT CCJ CEG COP COST CRWV CVX D DELL DUK ETR FNV GEV GFI GOOGL JNJ JPM KGC LITE LLY META MPC MRK MSFT MU NBIS NEE NEM NFLX NRG NVDA OKLO PCG RGLD SIG SII SMR SNDK SO SPCX TLN TSLA TSM UNH V VST WAL WMT WPM XEL XOM ZION |
| 关注·面板 | 本档机器离线，未能重读 `/assistant/v1/watchlist` | ⚠️ 暂不可用 | 上次成功读取 follow 空 |
| 关注·峰哥 | 同上 | ⚠️ 暂不可用 | 上次成功读取 watch=NOK（已在持仓） |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。11/10 盘前 SHORT、盘中一–六档、11/11 区间档已写内容一律标「续」。

---

## 1. 宏观

1. **十月 CPI = 续（不另抬）**：已于 **11/10 盘前 SHORT**（BLS USDL-26-1685：季调整体环比 **+0.4%** vs 共识约 +0.3%，核心 **+0.3%** vs 共识约 +0.2%；因 2025-10 停摆多数无同比）。本窗无新的官方通胀打印。CNBC Economy 约 18:53 ET、Reuters 收盘复盘、以及芝加哥联储主席 Goolsbee 对 PBS 的访谈（CNBC 约 08:16–08:29 ET 再报：称该报告「borderline disturbing / distressing」，称「we have got a real inflation issue」；未就 12 月议息给出具体路径）与昨日已记的 Waller（可考虑 50 个基点）/ Logan / 晚间 Paulson（倾向继续渐进加息）同属**同一份已公布读数的官员表态** → **附在 CPI 条下，不单独再抬**。本日无新 FOMC。
2. **期指、油价与波动率（价量不另抬）**：Yahoo 约 **08:29 ET**：**YM=F 52457（约 +0.27%）**、**ES=F 7616.25（约 +0.95%）**、**NQ=F 28378（约 +1.95%）**；**CL=F 约 $87.37（+1.55%）**、**BZ=F 约 $92.97（+1.62%）**；VIX 约 **18.35（−5.70%，约 08:24 ET）**。CNBC 约 07:35–08:37 ET 将纳指期货走强主要归因于 CoreWeave 三季报后的科技反弹（见选股），并称英伟达盘前反弹约 **4%**、CoreWeave 盘前约 **+15%**（Yahoo 个股无 `preMarketPrice`，盘前个股价以媒体口径为准）。油价自周二回落后反弹，Reuters/WSJ 仍与伊朗核材料不外运、霍尔木兹航运风险等中东叙事同主题。→ **价量与油价主题续；不是新的官方打印，不够再抬**。
3. **退伍军人节日历（不抬）**：今日美股正常开市；债券市场休市；BLS / Yahoo 日历与 MNI 均称**本日无美国宏观数据、无美联储讲者**。美联储本日原定的日报/周报统计改周四发布。Yahoo `^TNX` 约 08:24 ET 报 **4.998%**，在债市休市背景下只作参考。CNBC 约 07:38 ET「抵押贷款利率四周回落后明显跳升」不是劳工统计局打印，不另抬。CNBC/NRF Retail Monitor（约 07:27 ET）亦非重大官方打印。周五 **11/13 08:30 ET** 十月 PPI 仍是日历项。
4. **十月非农超预期 = 续（不另抬）**：已于 **11/06 盘前 SHORT**（+165k）。本窗无新的 BLS 就业报告。
5. **中期选举结果叙事 = 续（不另抬）**：已于 **11/04 盘前抬 major_macro 并 PUSH**。本窗仍有国会人事（Jim Jordan 等当选共和党领袖，区间档已旁注）与关税口径跟进。
6. **Hegseth 弹劾程序投票已出结果（新事实，不升格宏观）**：第六档与 11/11 区间档均旁注「或于约 17:30 ET 处理、当时尚未出结果」。众议院书记官 [Roll Call 317](https://clerk.house.gov/votes/2026317)（H. Res. 1655，**11/10 18:02 ET**）：以 **211–204** 通过对该弹劾决议的「动议交付委员会」（On Motion to Refer），Status = Passed（共和党 210 赞成 / 1 反对；民主党 0 赞成 / 203 反对；未投票 18）。媒体（NBC / NPR / CNBC 约 18:46 ET）称此举实际上搁置了弹劾程序。→ **结果已落地，记入选举后政治跟进；不是新的财政打印、FOMC 或已短推过的中期选举本身，不抬 major_macro**。
7. **英伟达董事会调查 CEO 黄仁勋（公司事件，见选股；不升格宏观）**：11/08 起已在 11/09 盘前记入选股；独董声明留聘 Wachtell / Joon H. Kim 已在 11/10 第六档补记。本窗 CNBC / Baird 下调等为同题跟进；新闻室「A Message to Our Company」为 11/08 旧稿被索引。Yahoo 周二收 **$168.80（−5.53%）**，无可用盘前价。→ **续，不升格 major_macro**。
8. **利率 / Fed**：本窗 Fed Monetary **0**、press_all **0**。不是新 FOMC。下一次议息日历仍为 12 月 8–9 日。
9. **周二收盘回顾（区间日报，续）**：道指 **52,231.89（−0.30%）**、标普 **7,520.93（−0.38%）**、纳指 **25,065.88（−0.74%）**；持仓 IBKR **$77.59（+0.03%）**、INTC **$58.13（−2.09%）**、NOK **$8.24（+0.79%）**、SPCX **$143.09（+0.72%）**（Yahoo 日K，区间档 SILENT）。价量 alone 不够再抬。
10. **日历**：本档为**周三盘前（退伍军人节，股市开、债市关）**；随后还有盘中新闻档。周五关注 PPI。Starship Flight 15 公司更新为周五 **11/13 17:45 ET** 窗口（见持仓 SPCX）。

---

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **本窗 EDGAR：0**。最近 8-K 仍为 11/06 16:15 ET Harrison Item 5.02（已记、不够抬）→ **续**；Yahoo 约 06:11 ET「Director Resigns」稿即同一件事（Class B 董事 Donald Harrison，11/04 生效，公司称非因经营/政策分歧）。Qualcomm Dragonwing / Starlink Mobile = **续**（11/04 盘前已 PUSH）。Starbase 约 **$24B** 燃气电厂 + super-compute 听证提案 = **11/10 区间档已首次写入、不够抬** → **续**。**Flight 15** = 更早档已旁注；本窗 Yahoo / GuruFocus 约 06:53 ET 据周二公司更新：发射窗口拟于周五 **11/13 17:45 ET** 在得州 Starbase 开启（75 分钟），计划部署 26 颗 Starlink V3，并测试塔臂回收 Super Heavy V3 与上层级 → **日历更新，不是新 8-K，不够抬**。**SINGULUS 供货合同（新的供应商侧公告，不够抬）**：SINGULUS TECHNOLOGIES 官网 11/10 稿称，已与 SpaceX 签署一套异质结（HJT）太阳能电池整线供货合同，作为战略合作的一部分，并计划再交付多条产线；首条线拟于 **2027 年上半年**交付，产线规模目标是支撑超过 **100 GW** 的生产设备，服务于 Bastrop, Texas 的 Starmind 卫星制造；稿中引用 SpaceX Starlink 高级副总裁 Mike Nicolls 表态。双方合作与对 SINGULUS 的资助，稿称始于 2026 年 3 月、并在 10 月有后续次级担保贷款。→ **这是供应商官方公告且有 SpaceX 高管引言，但本窗无 SPCX 8-K、无 SpaceX IR 成交金额披露，不够抬 material_new**。NASA / 月球基地、Ives「政治折价」、特斯拉合并情景、误挂 Anthropic / NextNav / Rocket Lab 等 = **续或软稿/分析师情景**。Yahoo 周二收 **$143.09（+0.72%）**，无独立盘前价。→ **不抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **本窗 EDGAR：0**。Q3 盘后财报 / Classiq / 指引 = **续**（10/30 区间档已短推）。Finnhub 8 条多为 ETF 调仓、与 AMD/SK Hynix 比较、Seeking Alpha 观点稿，以及区间档已标过的 SQC 高管任命误挂。Yahoo 周二收 **$58.13（−2.09%）**。→ **不抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注口径；快照 11,010 股）· **本窗 EDGAR：0**，Finnhub company-news 本窗 **0**。Moody / AI-RAN / 激励计划 847,057 股 + 6-K = **续，不够抬**。Yahoo 区间档日K **$8.24（+0.79%）**（本档 chart meta 曾显示 8.25，以区间档日K 为准），无独立盘前价。→ **不抬 material_new**。关注列表本档暂不可用，但不影响 NOK 已在持仓。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **本窗 EDGAR：0**，Finnhub company-news **0**。10-Q / 十月经纪指标 = **续**。Yahoo 约 07:45 ET 仅有与 Mastercard 的比较软稿。Yahoo 周二收 **$77.59（+0.03%）**。→ **不抬 material_new**。

### 选股 / 关注命中（摘要）
5. **【选股】CRWV** · **新 8-K Item 2.02/9.01**（业绩）· Accepted 约 **11/10 16:05 ET**，`0001769628-26-000461`（区间档截止约 16:01 ET 时仍为日历项，实绩落在本窗）。公司 IR：[CoreWeave Reports Strong Third Quarter 2026 Results](https://investors.coreweave.com/news/news-details/2026/CoreWeave-Reports-Strong-Third-Quarter-2026-Results/)。三季度营收 **$36.61 亿**（上年同期 $13.65 亿，约 +168%）；经营利润 **$2.07 亿**；净亏损 **$7.09 亿**（基本/稀释每股亏损 **$1.27**）；调整后 EBITDA **$22.56 亿**（利润率约 62%）；调整后经营利润 **$3.79 亿**；期末收入 backlog 约 **$1,325 亿**。全年 2026 指引上调为营收 **$130–133 亿**、调整后经营利润 **$12.75–13.75 亿**；资本开支指引上调低端至 **$370–390 亿**；预计 2026 年底年化经常性收入 **$200–210 亿**。CNBC / LSEG 口径：调整后每股亏损约 **$0.95** vs 预期约 **$1.16**，营收约 **$36.6 亿** vs 预期约 **$35.5 亿**。CNBC 约 08:36 ET 称盘前约 **+15%**。另有 Form 4 · 17:47 ET。→ **选股业绩，不抬持仓、不升格宏观**。
6. **【选股】NVDA** · **续**：董事会独立调查 CEO（11/09 盘前已记，不升格宏观）。本窗 Baird 下调、国会/继任叙事与盘前反弹软稿续写。CNBC 约 08:37 ET 称盘前反弹约 **4%**。周二收 **$168.80（−5.53%）**。
7. **【选股】TSM** · **窗前补记（不计入本窗新申报）**：董事会决议 6-K `0001046179-26-000797` Accepted 约 **11/10 08:41 ET**（落在昨日盘前窗口尾部；昨日盘前 EDGAR 列表只展开了 07:01 的十月营收 6-K `000796`）。[公司董事会决议](https://pr.tsmc.com/english/news/3352) / [6-K 正文](https://www.sec.gov/Archives/edgar/data/1046179/000104617926000797/tsm-boardx202611xx.htm)：核准三季报（合并营收约新台币 **1.49424 兆**、净利约 **7,630.6 亿**、稀释 EPS **29.43**）；每股现金股利 **新台币 9.0 元**；资本支出约 **409.267 亿美元**；设立投资公司不超过 **5 亿美元**；对 Anthropic 普通股（按其 IPO 价格）与 OpenAI 优先股各不超过 **5 亿美元**。十月营收 6-K = **昨日盘前已写**。本窗无新的 TSM 申报。
8. **【选股】COST** · **8-K Item 5.02/8.01/9.01** · 11/10 **16:16 ET**，`0000909832-26-000134`（最早事项日 11/07）：Helena B. Foulkes 辞去董事及委员会职务（11/07 生效，公司称非因经营/政策分歧；稿称其当选罗德岛州长）；董事会宣布普通股**特别现金股息每股 $30**，股权登记日 11/24、支付日 12/04。→ 选股人事与特别股息，不抬持仓。
9. **【选股】LITE** · 本窗再有 **425** 三份（约 16:03–16:07 ET），与昨日盘前已写的合并相关沟通同主题，**续**。
10. **【选股】SO** · **S-3ASR** · 11/10 15:04 ET（自动架上注册）。
11. **【选股】B** · **6-K** · 11/10 17:03 ET。
12. **【选股】UNH** · Yahoo 约 19:16 ET「将在 140 个县停售 Medicare 计划并退出怀俄明」为媒体稿；本窗无新 UNH 8-K（昨日 5.02 独立董事任命已写）。
13. **【选股】NBIS / AMD / MU 等**：本窗多为 CoreWeave 业绩后的板块联动与 ETF 调仓软稿；NBIS 有待公布的三季报日历项，本档未见其本窗 8-K。
14. 其他例行：JPM **424B2×20 + 424B3×3**；MSFT / NFLX / LLY / OKLO / ZION / CRWV / V 等 Form **4 / 144**。Anthropic IPO 定价区间与募资叙事 = **续，公司不在股票池**，仅作 AI 板块背景，不抬宏观。
15. **关注**：本档列表**暂不可用**；NOK 见持仓条。

### SEC EDGAR（11/10 14:40 ET – 11/11 约 08:50 ET，67/67 读取成功，命中 40；时间取 submissions acceptance→EST）
- **持仓：IBKR / INTC / NOK / SPCX 本窗 0**
- **CRWV** **8-K** 2.02/9.01 · 11/10 16:05 ET；Form **4** · 17:47 ET
- **COST** **8-K** 5.02/8.01/9.01 · 11/10 16:16 ET
- **LITE** **425** ×3 · 11/10 16:03–16:07 ET
- **B** **6-K** · 11/10 17:03 ET
- **SO** **S-3ASR** · 11/10 15:04 ET
- 例行：**JPM 424B2/424B3**、Form **4×7**、**144×3** 等

---

## 3. 盘中突发提示

- 仍为**盘前**（约 08:3x ET，退伍军人节，股市开、债市关）：主导事实仍是昨日已短推的 **十月 CPI**，加上选股权 CoreWeave 三季报后的期指/科技反弹。本档个股 Yahoo 无盘前价字段，开盘后应以实际成交价为准。
- **SPCX / INTC / NOK / IBKR**：本窗无新 8-K。SINGULUS 供货合同为供应商官网公告、无 SPCX 申报；Flight 15 为周五 **17:45 ET** 窗口的日历更新；Harrison / Qualcomm / Starbase 等均为续。
- 周五仍有十月 PPI（日历项，不在本档预判）；Flight 15 若按公司更新，也在周五傍晚。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（四只持仓本窗 EDGAR 0；SINGULUS 供货合同无 SPCX 8-K；Flight 15 / Harrison / Qualcomm / Starbase / INTC 财报 / NOK 激励股 / 周二价量 / 分析师情景均为续或不够抬）
- `major_macro` = **false**（十月 CPI 已在 11/10 盘前 SHORT，Goolsbee/Waller/Logan/Paulson 为同一打印的官员表态，不另抬；NFP/选举已短推；Hegseth 投票结果为选举后政治跟进，不升格；退伍军人节/债市休市/本日无数据为日历；期指、油价、VIX 价量不够再抬；无新 FOMC；PPI 仍是周五日历项）
- `should_push_user` = **false**（SILENT：material_new 与 major_macro 均为假；已 SHORT 的十月 CPI 不重复短推）

---

生成：2026-11-11 约 21:5x HKT · #134 盘前新闻（定时·部分降级·两机离线·持仓快照·关注暂不可用·Finnhub 67/67·EDGAR 67/67·SILENT） · 只读
