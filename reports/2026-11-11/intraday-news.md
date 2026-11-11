# 盘中新闻 · 2026-11-11（#134 · 模式：盘中定时 · 部分降级）

接上档：盘前 `premarket_news`（commit `d547ca9`；state tip `a86f596`；**SILENT** · 十月 CPI 已于 11/10 盘前 SHORT，本档不另抬；Hegseth 众议院 roll call 317 以 211–204 交付委员会已记、不升格）；第一档盘中（commit `5c0041f`；state body `04ad50f`；tip `4cbc41c`；**SILENT**；窗 **08:45–09:35 ET**）；第二档盘中（commit `15c8b98`；state body `ea43b6e`；tip `ca60e1a`；**SILENT**；窗 **09:35–10:36 ET**）；第三档盘中（commit `bea017f`；state body `73c0881`；tip `5e58e0c`；**SILENT**；窗 **10:36–11:35 ET**）；第四档盘中（commit `3f07f08`；state body `e18f621`；tip `925525d`；**SILENT**；窗 **11:35–12:37 ET**）；第五档盘中（commit `b00f273`；state body `04fd711`；tip `8284937`；**SILENT**；窗 **12:37–13:36 ET**；持仓四只本窗 EDGAR 0；十月 CPI / Goolsbee PBS 访谈 / 退伍军人节日历 / 价量与芯片反弹后回撤 / Flight 15 日历 / NVDA 调查与国会期限 / 选举 / NFP / 油价 / Anthropic IPO / CRWV 选股三季报及 10b5-1 访谈 / FCC「接受立案」与 SDA 约 $9.9M / 特委会已披露事项再述均为续）。本档为今日**第六档**盘中、亦即 0–3 点 :34 HKT **末档**（置顶 prepend；保留第一至五档全文）。

## 盘中 · 2026-11-11 约 14:43 ET（03:43 HKT Thu Nov 12）· 定时 · 盘中新闻 · 第六档（今日末档）

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第六档**盘中，亦即 0–3 点 :34 HKT 末档；slot=`sixth ~14:43 ET / 03:43 HKT`；触发 UTC `2026-11-11T19:43:25.799Z`；接第五档终点 ≈ **13:36 ET**；**OBS-038 同日第六档盘中旗标**（盘前 **SILENT**：十月 CPI 已于 11/10 盘前 SHORT + 第一至五档 **SILENT**；CPI、Goolsbee PBS 访谈、Waller / Logan / Paulson、非农、选举、Hegseth 表决结果、NVDA 董事会调查与国会听证跟进、Qualcomm、$40B、Starbase 约 $24B、Harrison 8-K、INTC 财报/Classiq、NOK Moody·激励计划、IBKR 10-Q、SINGULUS 供应商公告、Flight 15 周五窗口、油价/中东、Anthropic IPO、CRWV 选股三季报及减持计划访谈、开盘以来的价量与芯片跟涨、FCC「接受立案」与 SDA 约 $9.9M、Bessent 迁入军事基地跟进、特斯拉–SpaceX 特委会已披露事项再述本档一律标「续」，不把上档正文当本窗新发现；本窗指数与持仓自午盘高点继续回撤、SoftBank 11/10 简报中英特尔预付远期合约的午后再述、EIA 11 月 STEO 再索引、Stifel 下调 CRWV 目标价、分析软稿 alone 不够再抬）；OBS-036：触发 19:43:25.799Z ≈ 14:43:25 ET，相对 :34 约 **+9 分钟**（比前几档约 1–4 分钟更靠后，仍按 OBS-036 **勿改 cron**，视为队列偏晚）；本窗条目均重新拉源判定；**退伍军人节**：纽交所/纳斯达克正常开市，债券市场休市，本日无美国宏观数据、无美联储讲者、无国债拍卖）
时间窗（美东）：**2026-11-11 13:36 – 约 14:43 ET**（港时约 02:36 – 03:43 HKT Thu；公开源过滤至约 14:50 ET；EDGAR 过滤至约 15:00 ET；EST UTC−5）
行情状态：RTH 已开约 5 小时 13 分钟（触发时）；Yahoo chart 股票取样约 **14:44–14:45 ET / 03:44–03:45 HKT**，股指期货与油约 **14:34–14:35 ET**，10 年期美债与 VIX 约 **14:29–14:30 ET**。相对第五档约 13:38 ET：道指仍约 **+0.47%**（52478.19 vs 52476.45），标普由 +1.61% 回至 **+1.42%**，纳指由 +2.24% 回至 **+1.87%**；持仓四只继续自午盘高点回撤，SPCX 跌幅扩大；因债券市场休市，Yahoo `^TNX` 仍约 **4.998%**（成交量 0，高低同价）**不能当成常规现券场内成交**。

数据源状态：
- ✅ **MacBook 在线**（`6720f21c-…` ListMachines `connected=true`）：合天引擎 8787 在听、HMAC 可读；**IB Gateway 4001 未监听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`/assistant/v1/positions` 返回空数组（**不能当成已清仓**）
- ❌ **Mac mini 离线**（`072d4fa3-…` ListMachines `connected=false`）→ 默认现役 HMAC/Gateway **不可达**；**不要硬连**
- 持仓：MacBook positions=[] 且 Gateway 断 → 回退 **2026-10-10 05:07 HKT 快照**（明确标注；快照后若有成交，股数可能不准）
- 选股：沿用 GitHub main `restart/engine/config/stock_picks.json` **64**（盘前档已核对，`generated_at` 2026-10-04）；universe unique **67**
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，未把密钥拷出）：company-news **67/67**、fail 0（初拉末 7 只 429 已补拉成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **89**；本窗公司命中 **0**（源站公司新闻索引本窗未再给出 13:36 ET 之后的新条目，与本日第二、四档下午空窗类似，公开源改以 Yahoo / CNBC / GNews 判定）；持仓窗内 **0**（IBKR 0 / INTC 0 / NOK 0 / SPCX 0）；genuine 持仓命中 **0**；general **1**（13:53 ET CNBC 苹果期权软稿）
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **13:36 – 约 15:00 ET**，**67/67 读取成功**，本窗命中 **0**；**持仓四标的 0**
- 公开 RSS ✅：CNBC Top **6** / Economy **1** / Markets **1** / Tech **1**；**Fed press_all 0**、**press_monetary 0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（[Yahoo Finance 盘中直播](https://finance.yahoo.com/markets/live/stock-market-today-wednesday-november-11-dow-sp-500-nasdaq-nvidia-treasurys-veterans-day-140638547.html) 约 **14:38 ET** 更新、[BLS 11 月日历](https://www.bls.gov/schedule/2026/11_sched.htm) / [美联储 11 月日历](https://www.federalreserve.gov/newsevents/2026-november.htm) 仍标 11/11 无发布）
- 关注：本档 MacBook HMAC `/assistant/v1/watchlist` **可读**（面板 follow 空，watch=NOK；NOK 已在持仓）
- 失败 / 降级：Mac mini 离线；MacBook Gateway 未连、positions=[] → 无 live positions，持仓快照回退；`BRK.B` Yahoo chart 404（应用 `BRK-B`）；Finnhub 公司新闻本窗 0 条，公开源已补

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注本档可读 NOK）。

| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook 引擎 HMAC 通但 Gateway 断（positions=[]）；Mac mini 离线；沿用 10/10 05:07 HKT 快照 | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 选股 | GitHub main stock_picks.json（盘前已核 64） | ✅ 64 | （略，同盘前） |
| 关注·面板/峰哥 | 本档 MacBook HMAC 可读；follow 空、watch=NOK | ✅ 可读 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。盘前已写、以及 11/10 已 SHORT 的十月 CPI 等已标续事件，第一至五档已标续事件，本档一律标「续」。

### 1. 宏观
1. **十月 CPI = 续（11/10 盘前已抬并短推，本档不另抬）**：BLS USDL-26-1685 已于 **11/10 盘前 SHORT**。本窗无新的官方通胀打印，Fed Monetary / press_all **0**。BLS / 美联储日历仍将 11/11 标为退伍军人节、本日无发布、无美联储讲者、无国债拍卖。[Yahoo Finance 盘中直播](https://finance.yahoo.com/markets/live/stock-market-today-wednesday-november-11-dow-sp-500-nasdaq-nvidia-treasurys-veterans-day-140638547.html) 约 **14:38 ET** 更新仍写「投资者把押注转向下月加息」，这是周二 CPI 已给出方向的盘中复述，不是新打印。MBA 抵押贷款申请周增 6.2% 已在盘前窗口记下。周五 **11/13 08:30 ET** 十月 PPI、周四 **11/12** 初请失业金与部分美联储讲者仍是日历项。→ **续，不另抬 major_macro**。
2. **三大指数：午后自高点回撤，仍是早盘 AI/芯片方向的延续（价量；不抬）**：Yahoo 约 **14:44–14:45 ET**：道指 **52478.19（+0.47%）**、标普 **7628.05（+1.42%）**、纳指 **25535.355（+1.87%）**（相对第五档约 13:38 ET 的 +0.47% / +1.61% / +2.24%，道指持平，标普与纳指分别回落约 0.19 / 0.37 个百分点；标普日内高约 **7647.20**，纳指日内高约 **25649.852**，均已在第五档附近见到）。期货约 **14:34–14:35 ET**：YM=F **52562（+0.47%）**、ES=F **7650.50（+1.41%）**、NQ=F **28569.50（+2.64%）**。VIX 约 **14:29–14:30 ET** 报 **17.57（−9.71%）**，较第五档 **17.41** 略回升（成交量仍为 0）。Yahoo 直播约 **14:38 ET** 仍把走强主要归因于 CoreWeave 业绩后的芯片/AI 反弹与英伟达回升，并称本日财报与经济数据清淡。Bloomberg 约 **14:10 ET**「Tech Gains Boost Stocks as Bonds Slide on Fed Bets」为同一叙事（债市今日休市，收益率引用须谨慎）。→ **盘中价量是开盘已给出方向的午后回撤，alone 不够再抬 major_macro**。
3. **退伍军人节日历与债市休市（不抬）**：纽交所/纳斯达克正常开市；债券市场按 SIFMA 休市；日历仍称**本日无美国宏观数据、无美联储讲者、无国债拍卖**。Yahoo `^TNX` 约 **4.998（+0.30%）**，成交量 0、高低同价，与第一至五档读数相同，**不能当成常规现券场内成交**。不是新 FOMC。下一次议息日历仍为 12 月 8–9 日。
4. **十月非农超预期 = 续（不另抬）**：已于 **11/06 盘前 SHORT**（+165k）。本窗无新的 BLS 就业报告。
5. **中期选举结果叙事 = 续（不另抬）**：已于 **11/04 盘前抬 major_macro 并 PUSH**。Hegseth 弹劾决议已在盘前按众议院书记官 Roll Call 317（11/10 18:02 ET，211–204 动议交付委员会）记入、不升格；本窗约 13:44–14:17 ET 为同一表决的跟进稿（Reuters / Guardian / The Hill / CNN 等，以及「民主党可能掣肘行政当局在私营公司中的股权」类分析）。→ **续，不另抬**。
6. **英伟达董事会调查 CEO 黄仁勋（续；记入选股，不升格宏观）**：11/08 起已多次写入；独董声明、开盘反弹、众议院相关委员会约 **11/18** 闭门通报期限已在前几档写入。本窗是同题盘中跟进：CNBC 约 **14:17 ET** 再发「过大而不能倒 / 融资网络」分析（第五档约 13:09 ET 已见同题）；Yahoo / CBS 约 13:52–14:27 ET 为 Baird 下调目标价、做空机构早先提示、近五日跌幅等再报。Yahoo 约 **NVDA 175.67（+4.07%）**，成交约 **2.10 亿**，日内约 **170.77–177.54**（第五档约 **177.15 / +4.95%**，高低未再外扩）。→ **续（盘前已记入选股）；价量回撤与分析再报 alone 不够再抬；不升格 major_macro**。
7. **油价 / 中东（续；不抬）**：Yahoo 约 **14:34–14:35 ET**：WTI **86.54（+0.58%）**、Brent **92.67（+1.29%）**，低于第五档约 13:28 ET 的 **87.09 / 93.22**，也低于早盘高点。GNews 约 **13:39 ET** Oil & Gas Journal「EIA sees Brent near $100/bbl through yearend 2026」是 **11/10** 已补记的 11 月《Short-Term Energy Outlook》再索引，不是本窗新的库存或供需硬打印；约 **14:37 ET** WSJ 等为中东前景评论。→ **同题价量回撤与已记 STEO 再述，不够再抬**。
8. **Anthropic IPO / 办公工具再报 = 续（不抬宏观）**：盘前与第一至五档已记定价区间、或于 11/19 上市，以及认购倍数与估值传闻。本窗 Yahoo 约 **13:36 ET**「Anthropic IPO could draw record retail buyers」为同题再报（亦被误挂到 SPCX）。公司不在股票池。→ **续，不抬宏观**。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **价量跌幅扩大；媒体多为分析软稿或误挂；不够抬**。
   - **价量**：Yahoo 约 **141.40（−1.18%）** vs 周二收 **$143.09**（第五档约 **142.43 / −0.46%**）；成交约 **8925 万**，日内约 **138.623–145.16**（高低与第五档相同，未再外扩）。
   - **媒体**：Yahoo 约 **13:46 / 14:36 ET** Motley Fool「现在该不该买 / 会不会造就百万富翁」为估值与基本面评论软稿，不是新 8-K。约 **14:00 ET** Benzinga「SpaceX 地面移动网络可能抬升 AST SpaceMobile 价值」为分析师对竞争对手的推论。约 **13:36 ET** Anthropic IPO 稿为 **误挂**。GNews SPCX 本窗查询 **0**。Flight 15 周五窗口 / Harrison 8-K / SINGULUS / Starbase 约 $24B / Qualcomm Dragonwing / FCC 11/10「接受立案」被误写成「批准」/ SDA 约 $9.9M / 特委会已披露事项 = **续**。
   - **EDGAR**：本窗持仓 **0**。Finnhub 持仓窗内 **0**。→ **价量续跌 / 分析软稿 / 误挂不够再抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **板块跟涨继续自午盘高点回撤；本窗稿件为他人已披露事项再述，无公司硬新闻；不够抬**。
   - **价量**：Yahoo 约 **62.725（+7.90%）** vs 周二收 **$58.13**（第五档约 **63.178 / +8.68%**）；成交约 **1.00 亿**，日内约 **60.955–64.055**（高低与第五档相同）。
   - **媒体**：Yahoo / GNews 约 **14:10 ET** GuruFocus / Yahoo「SoftBank 以英特尔持股做预付远期合约募约 $7.4B」所依据的是 SoftBank **11/10** 投资者简报（持股公允价值与衍生品亏损已在 11/10 盘前作为「约 $70 亿亏损稿中提及英特尔持股」记下）；文中 9:45 ET 的 **$61.17 / +5.23%** 是早盘过时报价，不是英特尔本窗新 8-K，也不改变英特尔自身已披露的财务。GNews 约 **14:33 ET** TipRanks「因机器人计划上涨 8%」对应 Web Summit 里斯本展示的媒体再述，不是新申报。Finnhub 本窗个股 **0**。Q3 盘后财报 / Classiq / 首席执行官此前增持 = **续**。
   - **EDGAR**：本窗持仓 **0**。→ **已披露事项再述与价量回撤不够再抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注本档名单；快照 11,010 股）· **续：价量略回，无新公司稿**。
   - Yahoo 约 **8.505（+3.09%）** vs 周二收 **$8.25**（第五档约 **8.52 / +3.27%**）；成交约 **4260 万**，日内约 **8.355–8.56**（高低与第五档相同）。Yahoo / Finnhub / GNews 本窗 **0**。Moody / AI-RAN / 激励计划 6-K = **续**。无新 6-K/硬申报 → **价量略回不够抬**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **价量自高点继续回；本窗无新公司硬稿；不够抬**。
   - Yahoo 约 **83.08（+7.08%）** vs 周二收 **$77.59**（第五档约 **83.419 / +7.51%**）；成交约 **435 万**，日内约 **79.68–83.78**（高低与第五档相同）。Yahoo 约 **14:20 ET** 为 Robinhood 创纪录交易日的同业稿（误或连带挂到 IBKR）。GNews 约 13:44–14:15 ET 为价格涨幅/预测软稿。Finnhub 本窗 **0**。10-Q / 十月经纪指标 = **续**。→ **价量回撤与同业软稿不够再抬 material_new**。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV** · 盘前已写三季报 8-K 及指引上调；第一至五档已写开盘价量、扩产表态，以及 CEO 称搁置/取消 10b5-1 减持计划。本窗价量自高点回撤：Yahoo 约 **60.199（+23.54%）**，成交约 **1.29 亿**，日内约 **53.81–62.025**（第五档约 **61.575 / +26.36%**，高低未再外扩）。Yahoo 约 **13:51 ET** TIKR「Stifel 把目标价从 $120 下调至 $60、维持 Hold」是业绩后的卖方目标价调整，不是新的 8-K；其余约 13:40–13:55 ET 多为同一业绩与板块跟涨的再报。本窗**无新的 CRWV 申报**（EDGAR 本窗 0）。→ **选股业绩的盘中延伸与目标价调整，不抬持仓、不升格宏观**。
6. **【选股】NVDA** · 约 **+4.07%**（见宏观第 6 条）。调查、国会通报期限、Baird 与分析再报均为同题；**不抬持仓 material，不升格 major_macro**。其他芯片/科技（Yahoo 约 14:44–14:45 ET）：AMD **+8.77%**、AMAT **+6.65%**、MU **+12.70%**、SNDK **+15.48%**、TSM **+4.36%**、QCOM **+3.98%**、SOXL **+19.93%**、MSFT **−2.31%**、META **−0.84%**、AMZN **−1.59%**、GOOGL **+2.38%**、AAPL **+1.80%**、TSLA **+3.26%**、GEV **+1.51%**、NBIS **+16.73%**、CEG **+2.80%**。
7. **【选股】MSFT / AMZN / META / GOOGL / AAPL / TSLA** · 本窗多为同题再报或软稿：微软与亚马逊云/自研芯片比较；CNBC 约 **13:57 ET** 再报 Meta 基建负责人交接（第五档约 13:10 ET 已写，本窗 **仍无对应 META 8-K**）；苹果期权交投；Tesla 约 **13:42 ET**「Cybertruck 产线延至 2027 年夏」为上周已表态的再述。均不抬持仓、不升格宏观。
8. **【选股】NBIS / MU / SNDK / AMAT / AMD / TSM / LITE / CEG** · 均为 CoreWeave 业绩后的云/存储/设备/光模块/电力跟涨或财报预览软稿；NBIS 约周四将发布三季报，仍为日历预告。本窗无新 8-K。
9. **关注**：本档列表**可读**（follow 空，watch=NOK）；NOK 见持仓条。

### SEC EDGAR（11/11 13:36 ET – 约 15:00 ET）
- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**0**
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 盘前与第一至五档已列的申报 acceptance 均在本窗之前 → **不重复计入本窗命中**

### 行情样本（Yahoo chart：股票约 14:44–14:45 ET；期货约 14:34–14:35 ET；TNX/VIX 约 14:29–14:30 ET）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 83.08 | +7.08 |
| INTC | 62.725 | +7.90 |
| NOK | 8.505 | +3.09 |
| SPCX | 141.40 | −1.18 |
| ^DJI | 52478.19 | +0.47 |
| ^GSPC | 7628.05 | +1.42 |
| ^IXIC | 25535.355 | +1.87 |
| NVDA | 175.67 | +4.07 |
| CRWV | 60.199 | +23.54 |
| ^VIX | 17.57 | −9.71 |
| ^TNX | 4.998 | +0.30 |
| CL=F | 86.54 | +0.58 |
| BZ=F | 92.67 | +1.29 |

注：`^TNX` 在债市休市背景下只作参考（成交量 0）。YM=F **52562（+0.47%）**、ES=F **7650.50（+1.41%）**、NQ=F **28569.50（+2.64%）**。

### 判定
- `material_new_holding_event` = **false**（持仓四只本窗 EDGAR 0；无新 8-K / 成交确认 / 最终监管批准。Finnhub 持仓窗内 0。SoftBank 预付远期是 11/10 简报再述，不是英特尔新披露。Flight 15 日历与分析软稿，以及 SPCX / INTC / IBKR / NOK 的价量回撤，不够抬）
- `major_macro` = **false**（本日无美国官方打印、无新 FOMC；十月 CPI 已于 11/10 盘前抬过并短推。NFP / 选举 / Hegseth 表决跟进 / NVDA 调查与分析再报 / 油价回撤与已记 STEO 再索引 / Anthropic IPO 再报 / CRWV 选股业绩与目标价调整 / 指数午后回撤均为续）
- 短推：**SILENT**（无新的持仓硬命中，亦无本窗新的重大宏观）

生成：2026-11-12 约 03:55 HKT · #134 盘中新闻（定时·第六档·今日末档·部分降级·MacBook 在线但 Gateway 断·Mac mini 离线·持仓快照·关注可读·Finnhub 67/67·EDGAR 67/67·SILENT） · 只读

## 盘中 · 2026-11-11 约 13:36 ET（02:36 HKT Thu Nov 12）· 定时 · 盘中新闻 · 第五档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第五档**盘中；slot=`fifth ~13:36 ET / 02:36 HKT`；触发 UTC `2026-11-11T18:36:48.937Z`；接第四档终点 ≈ **12:37 ET**；**OBS-038 同日第五档盘中旗标**（盘前 **SILENT**：十月 CPI 已于 11/10 盘前 SHORT + 第一至四档 **SILENT**；CPI、Goolsbee PBS 访谈、Waller / Logan / Paulson、非农、选举、Hegseth 表决结果、NVDA 董事会调查与国会听证跟进、Qualcomm、$40B、Starbase 约 $24B、Harrison 8-K、INTC 财报/Classiq、NOK Moody·激励计划、IBKR 10-Q、SINGULUS 供应商公告、Flight 15 周五窗口、油价/中东、Anthropic IPO、CRWV 选股三季报及减持计划访谈、开盘以来的价量与芯片跟涨、FCC「接受立案」与 SDA 约 $9.9M、Bessent 迁入军事基地跟进本档一律标「续」，不把上档正文当本窗新发现；本窗指数涨幅再微扩 / 持仓自午盘高点回撤 / Flight 15 与特斯拉–SpaceX 特委会已披露事项再述 / Anthropic 办公工具对微软的同题再报 alone 不够再抬）；OBS-036：相对 :34 档**几乎卡点**（触发 18:36:48.937Z ≈ 13:36:48 ET，约 **+3 分钟**），只记**勿改 cron**；本窗条目均重新拉源判定；**退伍军人节**：纽交所/纳斯达克正常开市，债券市场休市，本日无美国宏观数据、无美联储讲者、无国债拍卖）
时间窗（美东）：**2026-11-11 12:37 – 约 13:36 ET**（港时约 01:37 – 02:36 HKT Thu；公开源过滤至约 13:50 ET；EDGAR 过滤至约 14:00 ET；EST UTC−5）
行情状态：RTH 已开约 4 小时 7 分钟（触发时）；Yahoo chart 股票取样约 **13:38 ET / 02:38 HKT**，股指期货与油约 **13:28 ET**，10 年期美债与 VIX 约 **13:23 ET**。相对第四档约 12:38–12:39 ET：道指由 +0.26% 升至 **+0.47%**，标普由 +1.51% 升至 **+1.61%**，纳指由 +2.21% 升至 **+2.24%**；持仓四只均自午盘高点回撤，SPCX 翻至微跌；因债券市场休市，Yahoo `^TNX` 仍约 **4.998%**（成交量 0，高低同价）**不能当成常规现券场内成交**。

数据源状态：
- ✅ **MacBook 在线**（`6720f21c-…` ListMachines `connected=true`）：合天引擎 8787 在听、HMAC 可读；**IB Gateway 4001 未监听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`/assistant/v1/positions` 返回空数组（**不能当成已清仓**）
- ❌ **Mac mini 离线**（`072d4fa3-…` ListMachines `connected=false`）→ 默认现役 HMAC/Gateway **不可达**；**不要硬连**
- 持仓：MacBook positions=[] 且 Gateway 断 → 回退 **2026-10-10 05:07 HKT 快照**（明确标注；快照后若有成交，股数可能不准）
- 选股：沿用 GitHub main `restart/engine/config/stock_picks.json` **64**（盘前档已核对，`generated_at` 2026-10-04）；universe unique **67**
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，未把密钥拷出）：company-news **67/67**、fail 0（初拉 60/67，末 7 只 429 已补拉成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **89**；本窗公司命中 **31**；持仓窗内记 **1**（SPCX 1，实为 Anthropic IPO **误挂**；IBKR 0 / INTC 0 / NOK 0）；genuine 持仓命中 **0**；general **2**（13:10 ET CNBC Meta 基建负责人交接；13:24 ET Wynn 期权策略软稿，与股票池无关）
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **12:37 – 约 14:00 ET**，**67/67 读取成功**，本窗命中 **0**；**持仓四标的 0**
- 公开 RSS ✅：CNBC Top **7** / Economy **1** / Markets **0** / Tech **3**；**Fed press_all 0**、**press_monetary 0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（[Yahoo Finance 盘中直播](https://finance.yahoo.com/markets/live/stock-market-today-wednesday-november-11-dow-sp-500-nasdaq-nvidia-treasurys-veterans-day-140638547.html) 约 **13:23 ET** 更新、[BLS 11 月日历](https://www.bls.gov/schedule/2026/11_sched.htm) / [美联储 11 月日历](https://www.federalreserve.gov/newsevents/2026-november.htm) / [MNI](https://www.mnimarkets.com/articles/wednesdaythursday-calendar-veterans-day-1794396396163) 仍标 11/11 无发布）
- 关注：本档 MacBook HMAC `/assistant/v1/watchlist` **可读**（面板 follow 空，watch=NOK；NOK 已在持仓）
- 失败 / 降级：Mac mini 离线；MacBook Gateway 未连、positions=[] → 无 live positions，持仓快照回退；`BRK.B` Yahoo chart 404（应用 `BRK-B`）

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注本档可读 NOK）。

| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook 引擎 HMAC 通但 Gateway 断（positions=[]）；Mac mini 离线；沿用 10/10 05:07 HKT 快照 | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 选股 | GitHub main stock_picks.json（盘前已核 64） | ✅ 64 | （略，同盘前） |
| 关注·面板/峰哥 | 本档 MacBook HMAC 可读；follow 空、watch=NOK | ✅ 可读 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。盘前已写、以及 11/10 已 SHORT 的十月 CPI 等已标续事件，第一至四档已标续事件，本档一律标「续」。

### 1. 宏观
1. **十月 CPI = 续（11/10 盘前已抬并短推，本档不另抬）**：BLS USDL-26-1685 已于 **11/10 盘前 SHORT**。本窗无新的官方通胀打印，Fed Monetary / press_all **0**。BLS / 美联储 / MNI 日历仍将 11/11 标为退伍军人节、本日无发布、无美联储讲者、无国债拍卖。周五 **11/13 08:30 ET** 十月 PPI、周四 **11/12** 初请失业金与部分美联储讲者仍是日历项。→ **续，不另抬 major_macro**。
2. **三大指数：涨幅再微扩，仍是早盘 AI/芯片方向的延续（价量；不抬）**：Yahoo 约 **13:38 ET**：道指 **52476.45（+0.47%）**、标普 **7642.13（+1.61%）**、纳指 **25627.984（+2.24%）**（相对第四档约 12:38–12:39 ET 的 +0.26% / +1.51% / +2.21%，涨幅只再扩约 0.2 / 0.1 / 0.03 个百分点）。期货约 **13:28 ET**：YM=F **52573（+0.49%）**、ES=F **7667.50（+1.63%）**、NQ=F **28682.50（+3.04%）**。VIX 约 **13:23 ET** 报 **17.41（−10.53%）**，较第四档 **17.70** 再低（成交量仍为 0）。[Yahoo Finance 盘中直播](https://finance.yahoo.com/markets/live/stock-market-today-wednesday-november-11-dow-sp-500-nasdaq-nvidia-treasurys-veterans-day-140638547.html) 约 **13:23 ET** 更新仍把走强主要归因于 CoreWeave 业绩后的芯片/AI 反弹与英伟达回升，并称本日财报与经济数据清淡。CNBC 约 **13:32 ET**「Stocks making the biggest moves」亦以 Corning / CoreWeave / Sandisk / Coherent 等同一叙事再报。→ **盘中价量是开盘已给出方向的微调，alone 不够再抬 major_macro**。
3. **退伍军人节日历与债市休市（不抬）**：纽交所/纳斯达克正常开市；债券市场按 SIFMA 休市；日历仍称**本日无美国宏观数据、无美联储讲者、无国债拍卖**。Yahoo `^TNX` 约 **4.998（+0.30%）**，成交量 0、高低同价，与第一至四档读数相同，**不能当成常规现券场内成交**。不是新 FOMC。下一次议息日历仍为 12 月 8–9 日。
4. **十月非农超预期 = 续（不另抬）**：已于 **11/06 盘前 SHORT**（+165k）。本窗无新的 BLS 就业报告。
5. **中期选举结果叙事 = 续（不另抬）**：已于 **11/04 盘前抬 major_macro 并 PUSH**。Hegseth 弹劾决议已在盘前按众议院书记官 Roll Call 317（11/10 18:02 ET，211–204 动议交付委员会）记入、不升格；本窗约 12:46–13:30 ET 为缺席议员、党内反弹与同一表决的跟进稿（WSJ / CNN / Guardian 等）。→ **续，不另抬**。
6. **英伟达董事会调查 CEO 黄仁勋（续；记入选股，不升格宏观）**：11/08 起已多次写入；独董声明、开盘反弹、众议院相关委员会约 **11/18** 闭门通报期限已在前几档写入。本窗是同题盘中跟进：CNBC 约 **12:39 ET** 再写股价反弹与审查、约 **13:09 ET** 分析稿讨论其融资网络与「过大而不能倒」；GNews 约 **12:53–12:55 ET** 为律所调查与董事会责任的分析/解释稿；Baird 下调目标价等亦是同题再报。Yahoo 约 **NVDA 177.15（+4.95%）**，成交约 **1.87 亿**，日内约 **170.77–177.54**（第四档约 **176.965 / +4.84%**，高点略扩）。→ **续（盘前已记入选股）；价量微扩与分析再报 alone 不够再抬；不升格 major_macro**。
7. **油价 / 中东（续；不抬）**：Yahoo 约 **13:28 ET**：WTI **87.09（+1.22%）**、Brent **93.22（+1.89%）**，略高于第四档约 12:28 ET 的 **86.94 / 92.99**，仍低于早盘高点，不是新的官方供需打印。GNews 约 **13:17 ET** ING「Oil slides on easing Middle East tensions」为同题评论。Bessent 迁入军事基地已在第四档记为 11/10 跟进。→ **同题价量与评论，不够再抬**。
8. **Anthropic IPO / 办公工具对微软的再报 = 续（不抬宏观）**：盘前与第一至四档已记定价区间、或于 11/19 上市，以及认购倍数与估值传闻。本窗 Yahoo 约 12:44–13:36 ET 再写 Anthropic 办公工具（Claude Sheets 等）对微软的竞争叙事，以及永续期货与散户认购传闻。公司不在股票池，微软为选股。→ **续，不抬宏观**。
9. **西班牙全国罢工（不抬）**：CNBC 约 **13:02 ET** 报道西班牙大选前全国罢工与冲突。不是美国宏观打印，亦不升格。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **价量自第四档翻至微跌；媒体多为已披露事项再述或误挂；不够抬**。
   - **价量**：Yahoo 约 **142.43（−0.46%）** vs 周二收 **$143.09**（第四档约 **143.265 / +0.12%**）；成交约 **8118 万**，日内约 **138.623–145.16**（高低与第四档相同，未再外扩）。
   - **媒体**：Yahoo 约 **13:25 ET**「Before a Planned Catch of Both Rocket Stages…」为供应商/同业财报打包稿，正文仍是盘前已写的 Flight 15 日历（周五 **11/13 17:45 ET** / 当地 16:45 CT 起 75 分钟窗口，计划部署 26 颗 Starlink V3，并测试塔臂回收 Super Heavy 与上层级）→ **日历再述，不是新 8-K**。约 **13:11 ET** Simply Wall St「Tesla 成立特委会评估全股票合并」是对 **10/22 10-Q / 此前财报电话会** 已披露「特斯拉与 SpaceX 董事会各设独立董事特委会、尚无条款」的自动化再述，盘前已把「特斯拉合并情景」标为续/软稿，**不是本窗新 8-K**。约 **13:33 ET** Fierce Network「After Qualcomm, who else might get a piece of Starlink Mobile’s 5G network?」为 Qualcomm Dragonwing **续**分析。约 **12:46 / 13:36 ET** Anthropic IPO 稿为 **误挂**（Finnhub 持仓窗内 1 条即此）。约 **13:07 ET** ARK 调仓稿为资金流向软稿。GNews SPCX 本窗查询 **0**。Harrison 8-K / SINGULUS / Starbase 约 $24B / FCC 11/10「接受立案」被误写成「批准」/ SDA 约 $9.9M = **续**。
   - **EDGAR**：本窗持仓 **0**。Finnhub 持仓窗内 genuine **0**。→ **价量回撤 / 已披露日历与特委会再述 / 误挂不够再抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **板块跟涨自午盘高点回撤；无公司硬新闻；不够抬**。
   - **价量**：Yahoo 约 **63.178（+8.68%）** vs 周二收 **$58.13**（第四档约 **63.60 / +9.41%**）；成交约 **8972 万**，日内约 **60.955–64.055**（高低与第四档相同）。
   - **媒体**：Yahoo / Finnhub / GNews 本窗个股查询 **0**。Cramer 投资俱乐部软稿已在第四档写入。Q3 盘后财报 / Classiq / 首席执行官此前增持 = **续**。
   - **EDGAR**：本窗持仓 **0**。→ **盘中价量回撤不够再抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注本档名单；快照 11,010 股）· **续：价量自高点回撤，无新公司稿**。
   - Yahoo 约 **8.52（+3.27%）** vs 周二收 **$8.25**（第四档约 **8.56 / +3.76%**）；成交约 **3756 万**，日内约 **8.355–8.56**（高低与第四档相同）。Yahoo / Finnhub / GNews 本窗 **0**。Moody / AI-RAN / 激励计划 6-K = **续**。无新 6-K/硬申报 → **价量回撤不够抬**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **价量自高点略回；本窗无新公司稿；不够抬**。
   - Yahoo 约 **83.419（+7.51%）** vs 周二收 **$77.59**（第四档约 **83.65 / +7.81%**）；成交约 **373 万**，日内约 **79.68–83.78**（高低与第四档相同）。Yahoo RSS / Finnhub / GNews 本窗 **0**。10-Q / 十月经纪指标 = **续**。→ **价量略回不够再抬 material_new**。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV** · 盘前已写三季报 8-K 及指引上调；第一至四档已写开盘价量、扩产表态，以及 CEO 在 *Squawk on the Street* 称搁置/取消 10b5-1 减持计划。本窗价量大致持平：Yahoo 约 **61.575（+26.36%）**，成交约 **1.17 亿**，日内约 **53.81–62.025**（第四档约 **61.545 / +26.30%**，高点略扩）。CNBC 约 **12:38 ET** 再报（已落在第四档公开源过滤内）、Yahoo 约 **13:01–13:14 ET** 为同一业绩与访谈的分析再报，不是新的 8-K。本窗**无新的 CRWV 申报**（EDGAR 本窗 0）。→ **选股业绩的盘中延伸，不抬持仓、不升格宏观**。
6. **【选股】NVDA** · 约 **+4.95%**（见宏观第 6 条）。调查、国会通报期限、律所与分析再报均为同题；**不抬持仓 material，不升格 major_macro**。其他芯片/科技（Yahoo 约 13:38 ET）：AMD **+9.74%**、AMAT **+8.16%**、MU **+13.78%**、SNDK **+16.84%**、TSM **+4.92%**、QCOM **+4.33%**、SOXL **+23.19%**、MSFT **−2.19%**、META **−0.20%**、AMZN **−1.60%**、GOOGL **+2.72%**、AAPL **+1.87%**、TSLA **+3.72%**、GEV **+2.64%**、NBIS **+18.87%**、CEG **+3.08%**。
7. **【选股】MSFT / AMZN / META / GOOGL / AAPL / TSLA** · 本窗多为同题再报：微软与 Anthropic 办公工具竞争（约 12:44 ET 及后续分析，Evercore 称尚不能替代 Excel）；Amazon 家用飞行机器人产品稿；Meta 基建负责人 Santosh Janardhan 将于 2027 年离任，由前 AWS 高管 David Brown 接任（CNBC 约 **13:10 ET** 补了继任者姓名；第四档已写离职媒体稿，本窗 **仍无对应 META 8-K**）。Tesla 约 **13:11 ET** 特委会/合并稿见持仓 SPCX 条，为已披露事项再述；约 **12:48 ET**「芬兰放行辅助驾驶、待欧盟表决」为欧洲监管媒体稿，前几档已有同类「欧洲自动驾驶关口」叙述。均不抬持仓、不升格宏观。
8. **【选股】NBIS / MU / SNDK / AMAT / AMD / TSM / CEG** · 均为 CoreWeave 业绩后的云/存储/设备/电力跟涨、分析师预览或软稿；本窗无新 8-K。NBIS 约周四将发布三季报，仅为日历预告。AMAT 为财报预览软稿。
9. **【选股】LLY / JNJ / WMT / XOM / LITE** · 目标价、行业资金或分析软稿，以及 JNJ 资助 Francis Medical 的行业稿；均不抬宏观、无持仓硬命中。
10. **关注**：本档列表**可读**（follow 空，watch=NOK）；NOK 见持仓条。

### SEC EDGAR（11/11 12:37 ET – 约 14:00 ET）
- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**0**
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 盘前与第一至四档已列的申报 acceptance 均在本窗之前 → **不重复计入本窗命中**

### 行情样本（Yahoo chart：股票约 13:38 ET；期货约 13:28 ET；TNX/VIX 约 13:23 ET）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 83.419 | +7.51 |
| INTC | 63.178 | +8.68 |
| NOK | 8.52 | +3.27 |
| SPCX | 142.43 | −0.46 |
| ^DJI | 52476.45 | +0.47 |
| ^GSPC | 7642.13 | +1.61 |
| ^IXIC | 25627.984 | +2.24 |
| NVDA | 177.15 | +4.95 |
| CRWV | 61.575 | +26.36 |
| ^VIX | 17.41 | −10.53 |
| ^TNX | 4.998 | +0.30 |
| CL=F | 87.09 | +1.22 |
| BZ=F | 93.22 | +1.89 |

注：`^TNX` 在债市休市背景下只作参考（成交量 0）。YM=F **52573（+0.49%）**、ES=F **7667.50（+1.63%）**、NQ=F **28682.50（+3.04%）**。

### 判定
- `material_new_holding_event` = **false**（持仓四只本窗 EDGAR 0；无新 8-K / 成交确认 / 最终监管批准。Finnhub SPCX 1 条为 Anthropic IPO 误挂。Flight 15 日历、特委会已披露事项再述，以及 SPCX / INTC / IBKR / NOK 的价量回撤，不够抬）
- `major_macro` = **false**（本日无美国官方打印、无新 FOMC；十月 CPI 已于 11/10 盘前抬过并短推。NFP / 选举 / Hegseth 表决跟进 / NVDA 调查与分析再报 / 油价微调 / Anthropic IPO 与办公工具再报 / CRWV 选股业绩再报 / 指数涨幅再微扩均为续）
- 短推：**SILENT**（无新的持仓硬命中，亦无本窗新的重大宏观）

生成：2026-11-12 约 02:45 HKT · #134 盘中新闻（定时·第五档·部分降级·MacBook 在线但 Gateway 断·Mac mini 离线·持仓快照·关注可读·Finnhub 67/67·EDGAR 67/67·SILENT） · 只读

## 盘中 · 2026-11-11 约 12:37 ET（01:37 HKT Thu Nov 12）· 定时 · 盘中新闻 · 第四档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第四档**盘中；slot=`fourth ~12:37 ET / 01:37 HKT`；触发 UTC `2026-11-11T17:37:42.407Z`；接第三档终点 ≈ **11:35 ET**；**OBS-038 同日第四档盘中旗标**（盘前 **SILENT**：十月 CPI 已于 11/10 盘前 SHORT + 第一、二、三档 **SILENT**；CPI、Goolsbee PBS 访谈、Waller / Logan / Paulson、非农、选举、Hegseth 表决结果、NVDA 董事会调查与国会听证跟进、Qualcomm、$40B、Starbase 约 $24B、Harrison 8-K、INTC 财报/Classiq、NOK Moody·激励计划、IBKR 10-Q、SINGULUS 供应商公告、Flight 15 周五窗口、油价/中东、Anthropic IPO、CRWV 选股三季报及减持计划访谈、开盘以来的价量与芯片跟涨、第三档已补记的 FCC「接受立案」与 SDA 约 $9.9M 本档一律标「续」，不把上档正文当本窗新发现；本窗指数涨幅再扩 / 持仓价量延伸或回撤 / 油价自早盘高点回落 / 选股 CRWV 再涨与同一减持计划再报 / Goolsbee 同题再报 / Bessent 迁入军事基地的跟进稿 alone 不够再抬）；OBS-036：相对 :34 档**几乎卡点**（触发 17:37:42.407Z ≈ 12:37:42 ET，约 **+4 分钟**），只记**勿改 cron**；本窗条目均重新拉源判定；**退伍军人节**：纽交所/纳斯达克正常开市，债券市场休市，本日无美国宏观数据、无美联储讲者、无国债拍卖）
时间窗（美东）：**2026-11-11 11:35 – 约 12:37 ET**（港时约 00:35 – 01:37 HKT Thu；公开源过滤至约 12:50 ET；EDGAR 过滤至约 13:00 ET；EST UTC−5）
行情状态：RTH 已开约 3 小时 7 分钟（触发时）；Yahoo chart 股票取样约 **12:38–12:39 ET / 01:38–01:39 HKT**，股指期货与油约 **12:28 ET**，10 年期美债与 VIX 约 **12:23 ET**。相对第三档约 11:37 ET：道指由 +0.07% 升至 **+0.26%**，标普由 +1.21% 升至 **+1.51%**，纳指由 +1.82% 升至 **+2.21%**；科技/芯片涨幅多数继续扩大，油价自早盘高点明显回落；因债券市场休市，Yahoo `^TNX` 仍约 **4.998%**（成交量 0，高低同价）**不能当成常规现券场内成交**。

数据源状态：
- ✅ **MacBook 在线**（`6720f21c-…` ListMachines `connected=true`）：合天引擎 8787 在听、HMAC 可读；**IB Gateway 4001 未监听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`/assistant/v1/positions` 返回空数组（**不能当成已清仓**）
- ❌ **Mac mini 离线**（`072d4fa3-…` ListMachines `connected=false`）→ 默认现役 HMAC/Gateway **不可达**；**不要硬连**
- 持仓：MacBook positions=[] 且 Gateway 断 → 回退 **2026-10-10 05:07 HKT 快照**（明确标注；快照后若有成交，股数可能不准）
- 选股：沿用 GitHub main `restart/engine/config/stock_picks.json` **64**（盘前档已核对，`generated_at` 2026-10-04）；universe unique **67**
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，未把密钥拷出）：company-news **67/67**、fail 0（初拉 60/67，末 7 只 429 已补拉成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **89**；本窗公司命中 **0**（源站盘中索引可能滞后；Yahoo / CNBC / GNews 本窗另有条目，不以 Finnhub 0 当作无新闻）；持仓窗内 **0**（IBKR 0 / INTC 0 / NOK 0 / SPCX 0）；general **1**（11:59 ET CNBC Cramer 英特尔持仓计划，分析软稿）
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **11:35 – 约 13:00 ET**，**67/67 读取成功**，本窗命中 **0**；**持仓四标的 0**
- 公开 RSS ✅：CNBC Top **7** / Economy **0** / Markets **1** / Tech **2**；**Fed press_all 0**、**press_monetary 0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（Yahoo 盘中直播约 12:31 ET 更新、24/7 Wall St. 约 12:00 ET 午盘读数、MarketScreener / Reuters 约 11:44 ET、CNBC Goolsbee 同题再报、Bessent / 退伍军人节日历）
- 关注：本档 MacBook HMAC `/assistant/v1/watchlist` **可读**（面板 follow 空，watch=NOK；NOK 已在持仓）
- 失败 / 降级：Mac mini 离线；MacBook Gateway 未连、positions=[] → 无 live positions，持仓快照回退；`BRK.B` Yahoo chart 404（应用 `BRK-B`）

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注本档可读 NOK）。

| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook 引擎 HMAC 通但 Gateway 断（positions=[]）；Mac mini 离线；沿用 10/10 05:07 HKT 快照 | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 选股 | GitHub main stock_picks.json（盘前已核 64） | ✅ 64 | （略，同盘前） |
| 关注·面板/峰哥 | 本档 MacBook HMAC 可读；follow 空、watch=NOK | ✅ 可读 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。盘前已写、以及 11/10 已 SHORT 的十月 CPI 等已标续事件，第一、二、三档已标续事件，本档一律标「续」。

### 1. 宏观
1. **十月 CPI = 续（11/10 盘前已抬并短推，本档不另抬）**：BLS USDL-26-1685（季调整体环比 **+0.4%**、核心 **+0.3%**，均高过共识约 0.1 个百分点）已于 **11/10 盘前 SHORT**，第一至三档已把 Goolsbee PBS 再报与开盘复述标续。本窗无新的官方通胀打印。CNBC 约 **11:49 ET**（稿件初发约 08:16 ET，盘中再更新）标题仍是「Fed's Goolsbee calls inflation report 'borderline disturbing'…」，正文仍是周二 *PBS NewsHour* 同一场访谈，不是本窗新讲话；Waller / Logan / Paulson 仍是同一份已公布读数的官员表态。[MNI](https://www.mnimarkets.com/articles/wednesdaythursday-calendar-veterans-day-1794396396163) / BLS 11 月日历仍将 11/11 标为退伍军人节、本日无发布、无美联储讲者、无国债拍卖。MBA 抵押贷款申请（约 07:00 ET，周增 6.2%）已在盘前窗口，不是本窗新打印。周五 **11/13 08:30 ET** 十月 PPI 仍是日历项。→ **续，不另抬 major_macro**。
2. **三大指数：涨幅再扩，仍是早盘 AI/芯片方向的延续（价量；不抬）**：Yahoo 约 **12:38–12:39 ET**：道指 **52366.81（+0.26%）**、标普 **7634.22（+1.51%）**、纳指 **25620.473（+2.21%）**（相对第三档约 11:37 ET 的 +0.07% / +1.21% / +1.82%，涨幅继续扩大）。期货约 **12:28 ET**：YM=F **52443（+0.24%）**、ES=F **7652.50（+1.43%）**、NQ=F **28630.75（+2.86%）**。VIX 约 **12:23 ET** 仍报 **17.70（−9.04%）**，与第三档读数相同（成交量 0，或已暂停更新）。[Yahoo Finance 盘中直播](https://finance.yahoo.com/markets/live/stock-market-today-wednesday-november-11-dow-sp-500-nasdaq-nvidia-treasurys-veterans-day-140638547.html) 约 **12:31 ET** 更新仍把走强主要归因于 CoreWeave 业绩后的芯片/AI 反弹与英伟达回升；[24/7 Wall St.](https://247wallst.com/cards/the-nasdaq-is-up-nearly-2-at-midday-while-the-dow-sits-esse-gspc-market-bell-01m75ryqzvfnqaxj8qn8yw7tr9) 约 **12:00 ET**、[Reuters / MarketScreener](https://uk.marketscreener.com/news/s-p-500-nasdaq-rise-over-1-as-coreweave-results-calm-ai-spending-jitters-ce785edbde8ef522) 约 **11:44 ET** 为同一叙事的午盘读数。→ **盘中价量是开盘已给出方向的延续，alone 不够再抬 major_macro**。
3. **退伍军人节日历与债市休市（不抬）**：纽交所/纳斯达克正常开市；债券市场按 SIFMA 休市；日历仍称**本日无美国宏观数据、无美联储讲者、无国债拍卖**。Yahoo `^TNX` 约 **4.998（+0.30%）**，成交量 0、高低同价，与第一至三档读数相同，**不能当成常规现券场内成交**。Fed Monetary / press_all 本窗 **0**。不是新 FOMC。下一次议息日历仍为 12 月 8–9 日。
4. **十月非农超预期 = 续（不另抬）**：已于 **11/06 盘前 SHORT**（+165k）。本窗无新的 BLS 就业报告。
5. **中期选举结果叙事 = 续（不另抬）**：已于 **11/04 盘前抬 major_macro 并 PUSH**。本窗 GNews 约 **12:10 ET** 为参议院计票页跟进，不是新的全国选举结果。Hegseth 弹劾决议已在盘前按众议院书记官 Roll Call 317（11/10 18:02 ET，211–204 动议交付委员会）记入、不升格；本窗约 11:36–12:17 ET 为缺席议员与同一表决的地方跟进稿。→ **续，不另抬**。
6. **英伟达董事会调查 CEO 黄仁勋（续；记入选股，不升格宏观）**：11/08 起已多次写入；独董声明、开盘反弹、众议院相关委员会约 **11/18** 闭门通报期限已在前几档写入。本窗是同题盘中跟进：CNBC 约 **11:51 ET** 再写 Schumer 指责总统在国家安全问题上为黄仁勋辩护；GNews 约 **12:10 ET** 为「董事会/CEO 是否可能担责」的分析软稿。Yahoo 约 **NVDA 176.965（+4.84%）**，成交约 **1.70 亿**，日内约 **170.77–177.09**（第三档约 **175.36 / +3.89%**，高点略扩）。→ **续（盘前已记入选股）；价量略扩与政治跟进 alone 不够再抬；不升格 major_macro**。
7. **油价 / 中东（续；不抬）**：Yahoo 约 **12:28 ET**：WTI **86.94（+1.05%）**、Brent **92.99（+1.64%）**，低于第三档约 11:27 ET 的 **88.23 / 94.02**，仍是盘前已写反弹后的回落，不是新的官方供需打印。CNBC 约 **11:59 ET** 再报财政部长 Bessent 因伊朗威胁迁入军事基地：纽约时报等已于 **11/10** 首报，本窗是确认/跟进，**不是新的停火协议或新的大规模军事行动硬政策**。→ **同题价量与安全跟进，不够再抬**。
8. **Anthropic IPO 需求 / 估值传闻 = 续（不抬宏观）**：盘前与第一至三档已记定价区间约 $70–$78、或于 11/19 上市，以及认购倍数与估值传闻。本窗 Yahoo 约 12:04–12:09 ET 再把 Alphabet / AMD 等与 Anthropic 认购或持股传闻写在一起。公司不在股票池，仅作 AI 板块背景。→ **续，不抬宏观**。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **价量自第三档高点略回；无新公司硬新闻；不够抬**。
   - **价量**：Yahoo 约 **143.265（+0.12%）** vs 周二收 **$143.09**（第三档约 **143.50 / +0.29%**）；成交约 **7023 万**，日内约 **138.623–145.16**（高低与第三档相同，未再外扩）。
   - **媒体**：Yahoo 约 **11:58 ET**「Starlink 2026 上半年用户增长 / Ookla 问产能」是对已有经营数据的分析稿，不是本窗 8-K。约 **12:09 ET** AST SpaceMobile / UBS 是相邻卫星通信标题，不是 SpaceX 公司稿。Flight 15 周五窗口 / Qualcomm Dragonwing / Harrison 8-K / SINGULUS / Starbase 约 $24B / FCC 11/10「接受立案」被误写成「批准」/ SDA 约 $9.9M 研究合同 = **续**（第三档已补记后两项）。GNews 本窗 SPCX 查询 **0**。
   - **EDGAR**：本窗持仓 **0**。Finnhub 持仓窗内 **0**。→ **价量略回 / 分析再述 / 已补记监管与合同 alone 不够再抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **板块跟涨延续，稍离盘中高点；无公司硬新闻；不够抬**。
   - **价量**：Yahoo 约 **63.60（+9.41%）** vs 周二收 **$58.13**（第三档约 **63.618 / +9.44%**）；成交约 **7769 万**，日内约 **60.955–64.055**（高点较第三档约 63.645 略扩，现价略回）。
   - **媒体**：CNBC 约 **11:59 ET**「Cramer's plan for our Intel position」为投资俱乐部软稿；Yahoo / GNews 约 **11:46–12:30 ET** 把英特尔写成 CoreWeave 之后的芯片板块跟涨或「转机」分析。**未见英特尔本窗 8-K、IR 成交稿或新的监管行动**。Q3 盘后财报 / Classiq / 首席执行官此前增持 = **续**。
   - **EDGAR**：本窗持仓 **0**。Finnhub 持仓窗内 **0**。→ **盘中价量 + 板块跟涨/软稿不够再抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注本档名单；快照 11,010 股）· **续：价量略扩，无新公司稿**。
   - Yahoo 约 **8.56（+3.76%）** vs 周二收 **$8.245**（第三档约 **8.53 / +3.39%**）；成交约 **3362 万**，日内约 **8.355–8.56**（触及当日高点）。Yahoo / GNews 约 **11:35–11:55 ET**「Nokia vs. Verizon」为比较分析软稿。Moody / AI-RAN / 激励计划 6-K = **续**。Finnhub company-news 本窗 **0**（day_n=0）。无新 6-K/硬申报 → **价量 alone 不够抬**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **价量再扩；本窗无新公司稿；不够抬**。
   - Yahoo 约 **83.65（+7.81%）** vs 周二收 **$77.59**（第三档约 **82.95 / +6.91%**）；成交约 **333 万**，日内约 **79.68–83.78**（高点较第三档约 83.19 略扩）。Yahoo RSS / Finnhub / GNews 本窗 **0**。10-Q / 十月经纪指标 / 既有数字资产复述盘前与前几档已标续。→ **价量再扩不够再抬 material_new**。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV** · 盘前已写三季报 8-K（11/10 16:05 ET）及指引上调；第一至三档已写开盘价量、扩产表态，以及 CEO 在 *Squawk on the Street* 称搁置/取消 10b5-1 减持计划。本窗价量再扩：Yahoo 约 **61.545（+26.30%）**，成交约 **1.07 亿**，日内约 **53.81–61.61**（第三档约 **60.54 / +24.24%**）。CNBC 约 **12:38 ET**「soars 26% as CEO reaffirms AI compute demand」、Yahoo 约 **12:29 ET**「CEO Delivers Big News on Share Sale Plan」均是同一场已写入访谈与业绩的再报，不是新的 8-K。本窗**无新的 CRWV 申报**（EDGAR 本窗 0）。→ **选股业绩的盘中延伸 + 同一访谈再报，不抬持仓、不升格宏观**。
6. **【选股】NVDA** · 约 **+4.84%**（见宏观第 6 条）。调查、国会通报期限与政治跟进均为同题；**不抬持仓 material，不升格 major_macro**。其他芯片/科技（Yahoo 约 12:38–12:39 ET）：AMD **+8.54%**、AMAT **+8.45%**、MU **+13.66%**、SNDK **+16.47%**、TSM **+5.00%**、QCOM **+4.50%**、SOXL **+23.89%**、MSFT **−2.20%**、META **+0.26%**、AMZN **−1.59%**、GOOGL **+2.29%**、AAPL **+1.67%**、TSLA **+3.63%**、GEV **+3.04%**、NBIS **+18.81%**。
7. **【选股】NBIS / MU / SNDK / AMAT / TSM / DELL** · 均为 CoreWeave 业绩后的云/存储/设备/服务器跟涨与软稿；本窗无新 8-K。TSMC「十月销售」为已有经营数据的再述。
8. **【选股】MSFT / AMZN / META / GOOGL / AAPL / TSLA** · 本窗多为板块软稿或相邻标题（Anthropic 办公套件、Amazon 家用摄像头产品稿、Alphabet 与 Anthropic 认购传闻）。Yahoo 约 **11:56 ET** 称 Meta 基础设施负责人 Santosh Janardhan 计划于 2027 年初离任（彭博）；这是选股人事媒体稿，本窗 **无对应 META 8-K**，不抬持仓、不升格宏观。Tesla「欧洲自动驾驶关口」为媒体稿，未见本窗新 8-K。MSFT 约 **−2.20%**、AMZN 约 **−1.59%** 为价量延伸。
9. **【选股】LLY / COST / JNJ / CAT** · 分析软稿、分红或目标价跟进，以及 JNJ 一则陪审团裁决媒体稿；均不抬宏观、无持仓硬命中。
10. **关注**：本档列表**可读**（follow 空，watch=NOK）；NOK 见持仓条。

### SEC EDGAR（11/11 11:35 ET – 约 13:00 ET）
- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**0**
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 盘前与第一、二、三档已列的申报 acceptance 均在本窗之前 → **不重复计入本窗命中**

### 行情样本（Yahoo chart：股票约 12:38–12:39 ET；期货约 12:28 ET；TNX/VIX 约 12:23 ET）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 83.65 | +7.81 |
| INTC | 63.60 | +9.41 |
| NOK | 8.56 | +3.76 |
| SPCX | 143.265 | +0.12 |
| ^DJI | 52366.81 | +0.26 |
| ^GSPC | 7634.22 | +1.51 |
| ^IXIC | 25620.473 | +2.21 |
| NVDA | 176.965 | +4.84 |
| CRWV | 61.545 | +26.30 |
| ^VIX | 17.70 | −9.04 |
| ^TNX | 4.998 | +0.30 |
| CL=F | 86.94 | +1.05 |
| BZ=F | 92.99 | +1.64 |

注：`^TNX` 在债市休市背景下只作参考（成交量 0）。YM=F **52443（+0.24%）**、ES=F **7652.50（+1.43%）**、NQ=F **28630.75（+2.86%）**。

### 判定
- `material_new_holding_event` = **false**（持仓四只本窗 EDGAR 0；无新 8-K / 成交确认 / 最终监管批准。SPCX / INTC / IBKR / NOK 的涨跌是价量或板块跟涨/回撤，软稿与已补记事项不够抬）
- `major_macro` = **false**（本日无美国官方打印、无新 FOMC；十月 CPI 已于 11/10 盘前抬过并短推，Goolsbee 同题再报不另抬。NFP / 选举 / Hegseth 表决结果 / NVDA 调查与政治跟进 / 油价回落与 Bessent 安全跟进 / Anthropic IPO / CRWV 选股业绩再报 / 指数涨幅再扩均为续）
- 短推：**SILENT**（无新的持仓硬命中，亦无本窗新的重大宏观）

生成：2026-11-12 约 01:42 HKT · #134 盘中新闻（定时·第四档·部分降级·MacBook 在线但 Gateway 断·Mac mini 离线·持仓快照·关注可读·Finnhub 67/67·EDGAR 67/67·SILENT） · 只读

## 盘中 · 2026-11-11 约 11:35 ET（00:35 HKT Thu Nov 12）· 定时 · 盘中新闻 · 第三档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第三档**盘中；slot=`third ~11:35 ET / 00:35 HKT`；触发 UTC `2026-11-11T16:35:12.674Z`；接第二档终点 ≈ **10:36 ET**；**OBS-038 同日第三档盘中旗标**（盘前 **SILENT**：十月 CPI 已于 11/10 盘前 SHORT + 第一、二档 **SILENT**；CPI、Goolsbee PBS 访谈、Waller / Logan / Paulson、非农、选举、Hegseth 表决结果、NVDA 董事会调查与国会听证跟进、Qualcomm、$40B、Starbase 约 $24B、Harrison 8-K、INTC 财报/Classiq、NOK Moody·激励计划、IBKR 10-Q、SINGULUS 供应商公告、Flight 15 周五窗口、油价/中东、Anthropic IPO、CRWV 选股三季报及第二档 10b5-1 访谈、开盘以来的价量与芯片跟涨本档一律标「续」，不把上档正文当本窗新发现；本窗指数涨幅扩大 / 持仓价量延伸 / 选股 CRWV 再涨与「取消减持计划」措辞更新 / FCC「批准」误题 / SDA 昨日公告的补记 alone 不够再抬）；OBS-036：相对 :34 档**几乎卡点**（触发 16:35:12.674Z ≈ 11:35:12 ET，约 **+1 分钟**），只记**勿改 cron**；本窗条目均重新拉源判定；**退伍军人节**：纽交所/纳斯达克正常开市，债券市场休市，本日无美国宏观数据、无美联储讲者、无国债拍卖）
时间窗（美东）：**2026-11-11 10:36 – 约 11:35 ET**（港时约 23:36 HKT Wed – 00:35 HKT Thu；公开源过滤至约 11:50 ET；EDGAR 过滤至约 12:00 ET；EST UTC−5）
行情状态：RTH 已开约 2 小时 5 分钟（触发时）；Yahoo chart 股票取样约 **11:37 ET / 00:37 HKT**，股指期货与油约 **11:27 ET**，10 年期美债与 VIX 约 **11:22 ET**。相对第二档约 10:37 ET：道指由 −0.25% 翻至 **+0.07%**，标普由 +0.94% 升至 **+1.21%**，纳指由 +1.46% 升至 **+1.82%**；科技/芯片涨幅多数继续扩大，油价略离早盘高点；因债券市场休市，Yahoo `^TNX` 仍约 **4.998%**（成交量 0，高低同价）**不能当成常规现券场内成交**。

数据源状态：
- ✅ **MacBook 在线**（`6720f21c-…` ListMachines `connected=true`）：合天引擎 8787 在听、HMAC 可读；**IB Gateway 4001 未监听**，`status.connected=false`，`values_trustworthy=false`，`/assistant/v1/positions` 返回空数组（**不能当成已清仓**）
- ❌ **Mac mini 离线**（`072d4fa3-…` ListMachines `connected=false`）→ 默认现役 HMAC/Gateway **不可达**；**不要硬连**
- 持仓：MacBook positions=[] 且 Gateway 断 → 回退 **2026-10-10 05:07 HKT 快照**（明确标注；快照后若有成交，股数可能不准）
- 选股：沿用 GitHub main `restart/engine/config/stock_picks.json` **64**（盘前档已核对，`generated_at` 2026-10-04）；universe unique **67**
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，未把密钥拷出）：company-news **67/67**、fail 0（初拉 60/67，末 7 只 429 已补拉成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **89**；本窗命中 **36**；持仓窗内记 **1**（SPCX 1，实为 Anthropic IPO **误挂**；IBKR 0 / INTC 0 / NOK 0）；general **0**
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **10:36 – 约 12:00 ET**，**67/67 读取成功**，本窗命中 **0**；**持仓四标的 0**
- 公开 RSS ✅：CNBC Top **6** / Economy **0** / Markets **1** / Tech **2**；**Fed press_all 0**、**press_monetary 0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（Yahoo / StockTitan / MNI 退伍军人节日历与盘中综述；Teslarati / FCC 公示 DA 26-1218 核对「接受申请」而非批准；Defence Blog / AwardTape 核对 SDA Plaser 合同为 11/09 授予、11/10 公告）
- 关注：本档 MacBook HMAC `/assistant/v1/watchlist` **可读**（面板 follow 空，watch=NOK；NOK 已在持仓）
- 失败 / 降级：Mac mini 离线；MacBook Gateway 未连、positions=[] → 无 live positions，持仓快照回退；Google News 对 INTC_AH / NOK_news 查询返回 503（Yahoo 个股 RSS 与其余 GNews 仍可用）；`BRK.B` Yahoo chart 404（应用 `BRK-B`）

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注本档可读 NOK）。

| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook 引擎 HMAC 通但 Gateway 断（positions=[]）；Mac mini 离线；沿用 10/10 05:07 HKT 快照 | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 选股 | GitHub main stock_picks.json（盘前已核 64） | ✅ 64 | （略，同盘前） |
| 关注·面板/峰哥 | 本档 MacBook HMAC 可读；follow 空、watch=NOK | ✅ 可读 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。盘前已写、以及 11/10 已 SHORT 的十月 CPI 等已标续事件，第一、二档已标续事件，本档一律标「续」。

### 1. 宏观
1. **十月 CPI = 续（11/10 盘前已抬并短推，本档不另抬）**：BLS USDL-26-1685（季调整体环比 **+0.4%**、核心 **+0.3%**，均高过共识约 0.1 个百分点）已于 **11/10 盘前 SHORT**，第一、二档已把 Goolsbee 再报与开盘复述标续。本窗无新的官方通胀打印。GNews 约 11:03 ET 的稿件是对周五 **11/13 08:30 ET** 十月 PPI 的日历预期，不是本日新打印。[MNI](https://www.mnimarkets.com/articles/wednesdaythursday-calendar-veterans-day-1794396396163)（约 11:26 ET 更新）/ BLS 11 月日历仍将 11/11 标为退伍军人节、本日无发布、无美联储讲者、无国债拍卖。→ **续，不另抬 major_macro**。
2. **三大指数：涨幅扩大，仍是早盘 AI/芯片方向的延续（价量；不抬）**：Yahoo 约 **11:37 ET**：道指 **52269.04（+0.07%）**、标普 **7612.01（+1.21%）**、纳指 **25522.984（+1.82%）**（相对第二档约 10:37 ET 的 −0.25% / +0.94% / +1.46%，道指翻红、标普与纳指涨幅扩大）。期货约 **11:27 ET**：YM=F **52365（+0.10%）**、ES=F **7637.25（+1.23%）**、NQ=F **28556.75（+2.59%）**。VIX 约 **11:22 ET** 报 **17.70（−9.04%）**，低于第二档约 18.12（−6.89%）。[Yahoo Finance 盘中直播](https://finance.yahoo.com/markets/live/stock-market-today-wednesday-november-11-dow-sp-500-nasdaq-nvidia-treasurys-veterans-day-140638547.html) 约 **11:32 ET** 更新仍把走强主要归因于 CoreWeave 业绩后的芯片/AI 反弹与英伟达回升（见选股）。→ **盘中价量是开盘已给出方向的延续，alone 不够再抬 major_macro**。
3. **退伍军人节日历与债市休市（不抬）**：纽交所/纳斯达克正常开市；债券市场按 SIFMA 休市；MNI 称**本日无美国宏观数据、无美联储讲者、无国债拍卖**。Yahoo `^TNX` 约 **4.998（+0.30%）**，成交量 0、高低同价，与第一、二档读数相同，**不能当成常规现券场内成交**。Fed Monetary / press_all 本窗 **0**。不是新 FOMC。下一次议息日历仍为 12 月 8–9 日。周五十月 PPI 仍是日历项。
4. **十月非农超预期 = 续（不另抬）**：已于 **11/06 盘前 SHORT**（+165k）。本窗无新的 BLS 就业报告。
5. **中期选举结果叙事 = 续（不另抬）**：已于 **11/04 盘前抬 major_macro 并 PUSH**。本窗 GNews 约 **11:00–11:25 ET** 为「尚未完全结束的席位」与国会民调图跟进，以及 CNBC 约 **10:46 ET** 密西西比州参议员计票跟踪，不是新的全国选举结果。Hegseth 弹劾决议已在盘前按众议院书记官 Roll Call 317（11/10 18:02 ET，211–204 动议交付委员会）记入、不升格；本窗约 10:47–11:06 ET 为同一表决的跟进稿。→ **续，不另抬**。
6. **英伟达董事会调查 CEO 黄仁勋（续；记入选股，不升格宏观）**：11/08 起已多次写入；独董声明留聘 Wachtell 已在 11/10 第六档补记；第一、二档已写开盘反弹与跟进。本窗是同题盘中跟进：Yahoo / Finnhub 约 **10:40–11:14 ET** 再写调查、员工支持留任、以及分析软稿；GNews 约 **11:29 ET** 称众议院相关委员会要求今日回复能否参加约 **11/18** 的闭门情况通报，否则或发传票——这是已写入的「国会听证不确定性」的期限跟进，**未见已发出的传票或已召开的听证**。Yahoo 约 **NVDA 175.3597（+3.89%）**，成交约 **1.45 亿**，日内约 **170.77–176.27**（第二档约 **174.955 / +3.65%**）。→ **续（盘前已记入选股）；价量略扩与期限跟进 alone 不够再抬；不升格 major_macro**。
7. **油价 / 中东（续；不抬）**：Yahoo 约 **11:27 ET**：WTI **88.23（+2.55%）**、Brent **94.02（+2.77%）**，略低于第二档约 10:27 ET 的 **88.56 / 94.61**，仍是盘前已写反弹的延续。GNews 约 **11:05 ET** 沙特带动 OPEC+ 产量恢复为同题跟进。**未见已落地的停火协议或新的大规模军事行动硬政策**。→ **同题价量，不够再抬**。
8. **Anthropic IPO 需求 / 估值传闻 = 续（不抬宏观）**：盘前与第一、二档已记定价区间约 $70–$78、或于 11/19 上市，以及认购倍数与估值传闻。本窗 Yahoo / Finnhub 约 **11:09 ET** 再述认购排队，并被误挂到 SPCX RSS。公司不在股票池，仅作 AI 板块背景。→ **续，不抬宏观**。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **价量自第二档回撤后翻红；两则昨日监管/合同补记不够抬**。
   - **价量**：Yahoo 约 **143.50（+0.29%）** vs 周二收 **$143.09**（第二档约 **142.26 / −0.58%**，已自盘中低点回升）；成交约 **5952 万**，日内约 **138.62–145.16**（高低与第二档相同，未再下扩）。
   - **媒体 / 误挂**：Yahoo 约 **11:02 ET**「$24B 燃气电厂税优惠」为 Starbase 提案**续**（11/10 区间档已首次写入，仍未获批、无新 8-K）。约 **10:56 ET** 是供应商 Applied Aerospace 个股稿，不是 SpaceX 公司稿。约 **11:09–11:10 ET** Anthropic IPO、Firefly 财报为**误挂**。Flight 15 周五窗口 / Qualcomm Dragonwing / Harrison 8-K / SINGULUS = **续**。
   - **补记 1 · FCC 并未批准 800 MHz 交易（不够抬）**：StreetInsider 约 **10:54 ET** 以「FCC approves nationwide spectrum deal」为题，但官方事实是 FCC 无线电信局 **11/10** 公示 [DA 26-1218](https://pubt.io/view/C06697C9A177EC6A53A2EE8AF9D15878F3F059D5)（WT Docket 26-313）：仅将 SpaceX（Starlink Spectrum Holdings）受让 Grain Management 两家 Prism 牌照公司、合计 **546** 对 800 MHz 牌照的过户申请**接受立案（accepted for filing）**，征求意见截止日期 **12/01**、反对截止日期 **12/08**。这不是最终批准；SpaceX 10/27 提出的同频段卫星补充覆盖申请仍待审。Grain 交易本身 10/08 已宣布，Starlink Mobile 已于 **11/04 盘前 PUSH**。此前各档未写过这一「接受立案」步骤，本档补记。→ **媒体标题把「接受立案」写成「批准」是错的；不是新的成交批准或 8-K，不够抬 material_new**。
   - **补记 2 · SDA Plaser 研究合同（不够抬）**：Space Development Agency 于 **11/09** 授予、美国国防部 **11/10** 公告合同 FA2401-27-C-0001：向 SpaceX 提供约 **$9,921,992**（选项上限约 **$12,666,379**）做 Plug and Play Laser（Plaser）风险降低研究及代表性硬件，预期至 **2027-10-07** 完成。SpaceNews 等 11/11 为跟进报道。金额相对公司体量很小，且公告日在本窗之前；此前各档未写入，本档补记。本窗无对应 SPCX 8-K。→ **不够抬 material_new**。
   - **EDGAR**：本窗持仓 **0**。Finnhub 持仓窗内记 1 条，实为 Anthropic **误挂**。→ **价量翻红 / 误挂 / 昨日程序节点与小额研究合同补记 alone 不够再抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **板块跟涨延续；无公司硬新闻；不够抬**。
   - **价量**：Yahoo 约 **63.618（+9.44%）** vs 周二收 **$58.13**（第二档约 **62.515 / +7.54%**）；成交约 **6207 万**，日内约 **60.955–63.645**。
   - **媒体**：GNews / StreetInsider / Investing.com 约 **10:39–10:54 ET** 把英特尔写成 CoreWeave 之后的芯片板块跟涨，并复述近月指引偏弱后的超卖反弹；**未见英特尔本窗 8-K、IR 成交稿或新的监管行动**。Q3 盘后财报 / Classiq / 首席执行官此前增持 = **续**。
   - **EDGAR**：本窗持仓 **0**。Finnhub 持仓窗内 **0**。→ **盘中价量扩大 + 板块跟涨不够再抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注本档名单；快照 11,010 股）· **续：价量，无新公司稿**。
   - Yahoo 约 **8.53（+3.39%）** vs 周二收 **$8.245**（第二档约 **8.46 / +2.55%**）；成交约 **2700 万**，日内约 **8.355–8.56**。Yahoo / GNews 约 **11:05 ET**「Rebound Faces One Big Test」为分析软稿；约 **10:45–11:02 ET** AI-RAN / 订单与现金转化稿是已有业绩叙事的跟进。Moody / AI-RAN / 激励计划 6-K = **续**。Finnhub company-news 本窗 **0**（day_n=0）。无新 6-K/硬申报 → **价量 alone 不够抬**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **价量略扩；本窗无新公司稿；不够抬**。
   - Yahoo 约 **82.95（+6.91%）** vs 周二收 **$77.59**（第二档约 **82.73 / +6.62%**）；成交约 **244 万**，日内约 **79.68–83.19**。Yahoo RSS / Finnhub / GNews 本窗 **0**。10-Q / 十月经纪指标 / 既有数字资产复述盘前与第二档已标续。→ **价量略扩不够再抬 material_new**。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV** · 盘前已写三季报 8-K（11/10 16:05 ET）及指引上调；第一、二档已写开盘价量、扩产表态，以及 CEO 在 *Squawk on the Street* 称搁置 10b5-1 减持计划。本窗价量再扩：Yahoo 约 **60.54（+24.24%）**，成交约 **9072 万**，日内约 **53.81–60.66**（第二档约 **59.23 / +21.55%**）。CNBC 约 **10:53–11:04 ET** 更新标题写 CEO Intrator「canceled his planned share sale program」，并再确认 AI 算力需求；这是第二档已写「sidelined / 搁置」访谈的措辞更新，不是新的 8-K。本窗**无新的 CRWV 申报**（EDGAR 本窗 0）。Finnhub 本窗多条为板块跟涨与摩根士丹利点评。→ **选股业绩的盘中延伸 + 同一访谈措辞更新，不抬持仓、不升格宏观**。
6. **【选股】NVDA** · 约 **+3.89%**（见宏观第 6 条）。调查、国会通报期限跟进与财报前软稿均为同题；**不抬持仓 material，不升格 major_macro**。其他芯片/科技（Yahoo 约 11:37 ET）：AMD **+7.40%**、AMAT **+7.27%**、MU **+13.23%**、SNDK **+16.32%**、TSM **+4.68%**、QCOM **+1.94%**、SOXL **+21.00%**、MSFT **−2.52%**、META **−0.14%**、AMZN **−1.53%**、GOOGL **+1.69%**、AAPL **+1.57%**、TSLA **+3.37%**、GEV **+3.08%**、NBIS **+16.64%**。
7. **【选股】NBIS / MU / SNDK / AMAT / TSM / DELL / LITE** · 均为 CoreWeave 业绩后的云/存储/设备/服务器跟涨与软稿（Dell 媒体约 +11%）；本窗无新 8-K。TSMC 约 11:07 ET「十月销售」为已有经营数据的再述。
8. **【选股】MSFT / AMZN / META / GOOGL / AAPL / TSLA** · 本窗多为板块软稿或相邻标题（Anthropic 办公套件、AWS 产能访谈、Meta 广告/拆股软稿、英国科技税、Cybertruck 定金传闻）；MSFT 约 **−2.52%**、AMZN 约 **−1.53%** 为价量延伸，未见本窗新 8-K。
9. **【选股】LLY / CVX / VST / WMT / CAT** · 分析软稿或目标价跟进，不抬宏观。
10. **关注**：本档列表**可读**（follow 空，watch=NOK）；NOK 见持仓条。

### SEC EDGAR（11/11 10:36 ET – 约 12:00 ET）
- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**0**
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 盘前与第一、二档已列的申报 acceptance 均在本窗之前 → **不重复计入本窗命中**

### 行情样本（Yahoo chart：股票约 11:37 ET；期货约 11:27 ET；TNX/VIX 约 11:22 ET）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 82.95 | +6.91 |
| INTC | 63.618 | +9.44 |
| NOK | 8.53 | +3.39 |
| SPCX | 143.50 | +0.29 |
| ^DJI | 52269.04 | +0.07 |
| ^GSPC | 7612.01 | +1.21 |
| ^IXIC | 25522.984 | +1.82 |
| NVDA | 175.3597 | +3.89 |
| CRWV | 60.54 | +24.24 |
| ^VIX | 17.70 | −9.04 |
| ^TNX | 4.998 | +0.30 |
| CL=F | 88.23 | +2.55 |
| BZ=F | 94.02 | +2.77 |

注：`^TNX` 在债市休市背景下只作参考（成交量 0）。YM=F **52365（+0.10%）**、ES=F **7637.25（+1.23%）**、NQ=F **28556.75（+2.59%）**。

### 判定
- `material_new_holding_event` = **false**（持仓四只本窗 EDGAR 0；无新 8-K / 成交确认 / 最终监管批准。SPCX 的 FCC 稿是 11/10「接受立案」被误写成「批准」，SDA 约 $9.9M 研究合同是 11/09 授予、11/10 公告的补记；INTC / IBKR / NOK 的涨幅是价量或板块跟涨，不够抬）
- `major_macro` = **false**（本日无美国官方打印、无新 FOMC；十月 CPI 已于 11/10 盘前抬过并短推。NFP / 选举 / Hegseth 表决结果 / NVDA 调查与国会期限跟进 / 油价 / Anthropic IPO / CRWV 选股业绩与减持计划措辞更新 / 指数涨幅扩大均为续）
- 短推：**SILENT**（无新的持仓硬命中，亦无本窗新的重大宏观）

生成：2026-11-12 约 00:4x HKT · #134 盘中新闻（定时·第三档·部分降级·MacBook 在线但 Gateway 断·Mac mini 离线·持仓快照·关注可读·Finnhub 67/67·EDGAR 67/67·SILENT） · 只读

## 盘中 · 2026-11-11 约 10:36 ET（23:36 HKT Wed Nov 11）· 定时 · 盘中新闻 · 第二档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第二档**盘中；slot=`second ~10:36 ET / 23:36 HKT`；触发 UTC `2026-11-11T15:36:35.292Z`；接第一档终点 ≈ **09:35 ET**；**OBS-038 同日第二档盘中旗标**（盘前 **SILENT**：十月 CPI 已于 11/10 盘前 SHORT + 第一档 **SILENT**；CPI、Goolsbee PBS 访谈、Waller / Logan / Paulson、非农、选举、Hegseth 表决结果、NVDA 董事会调查、Qualcomm、$40B、Starbase 约 $24B、Harrison 8-K、INTC 财报/Classiq、NOK Moody·激励计划、IBKR 10-Q、SINGULUS 供应商公告、Flight 15 周五窗口、油价/中东、Anthropic IPO、CRWV 选股三季报、第一档开盘价量与芯片跟涨本档一律标「续」，不把上档正文当本窗新发现；盘中价量扩大 / 油价续涨 / 选股 CRWV 访谈 alone 不够再抬）；OBS-036：相对 :34 档**几乎卡点**（触发 15:36:35Z ≈ 10:36:35 ET，约 **+2 分钟**），只记**勿改 cron**；本窗条目均重新拉源判定；**退伍军人节**：纽交所/纳斯达克正常开市，债券市场休市，本日无美国宏观数据、无美联储讲者、无国债拍卖）
时间窗（美东）：**2026-11-11 09:35 – 约 10:36 ET**（港时约 22:35 – 23:36 HKT；公开源过滤至约 10:50 ET；EDGAR 过滤至约 11:00 ET；EST UTC−5）
行情状态：RTH 已开约 1 小时 6 分钟（触发时）；Yahoo chart 股票取样约 **10:37 ET / 23:37 HKT**，股指期货约 **10:27 ET**，10 年期美债与 VIX 约 **10:22 ET**。相对第一档约 09:36 ET：纳指与标普涨幅大体稳住（纳指几乎持平于约 +1.46%，标普由 +0.85% 升至 +0.94%），道指由 −0.13% 略扩至 −0.25%；科技/芯片涨幅多数扩大（CoreWeave、存储与英特尔走强），油价续涨；因债券市场休市，Yahoo `^TNX` 仍约 **4.998%**（成交量 0，高低同价）**不能当成常规现券场内成交**。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines `connected=false`）
- ❌ **Mac mini 离线**（`072d4fa3-…` ListMachines `connected=false`）→ 默认现役 HMAC/Gateway **不可达**；**不要硬连**
- 持仓：无 live positions → 回退 **2026-10-10 05:07 HKT 快照**（明确标注）
- 选股：沿用 GitHub main `restart/engine/config/stock_picks.json` **64**（盘前档已核对，`generated_at` 2026-10-04）；universe unique **67**
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，未把密钥拷出，本档未能从离线机器重取钥匙串）：company-news **67/67**、fail 0（初拉 61/67，末 6 只 429 已补拉成功：VST / WAL / WMT / WPM / XEL / XOM）；calls **88**；本窗命中 **0**；持仓窗内 **0**（IBKR 0 / INTC 0 / NOK 0 / SPCX 0）；general **1**（JetBlue 预告稿，不在股票池）。源站最新索引仍停在约 **07:45–08:56 ET**（SPCX 约 08:56 Anthropic 误挂、INTC 约 08:22 UBS 服务器 CPU 软稿、IBKR 约 07:45 比较软稿、NOK day_n=0；均为第一档或更早已写条目），盘中 Yahoo/CNBC 条目尚未进入 Finnhub
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **09:35 – 约 11:00 ET**，**67/67 读取成功**，本窗命中 **0**；**持仓四标的 0**
- 公开 RSS ✅：CNBC Top **11** / Economy **0** / Markets **1** / Tech **4**；**Fed press_all 0**、**press_monetary 0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（Yahoo / Economic Times / MNI 退伍军人节日历与盘中综述；CNBC CoreWeave 访谈；IBKR 官网数字资产稿为既有发布复述）
- 关注：本档两机离线，未能重读 `/assistant/v1/watchlist` → **关注列表暂不可用**（上次成功读取 11/10 05:11 HKT：面板 follow 空，watch=NOK；NOK 已在持仓）
- 失败 / 降级：MacBook、Mac mini 均离线 → 无 live positions；持仓快照回退；关注本档暂不可用；Finnhub 源站索引未追上本窗；Google News 对 SPCX / NOK_news / futures 查询返回 503（Yahoo 个股 RSS 与其余 GNews 仍可用）；`BRK.B` Yahoo chart 404（应用 `BRK-B`）

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注上次读取 NOK）。

| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook、Mac mini 均离线；沿用 10/10 05:07 HKT 快照 | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 选股 | GitHub main stock_picks.json（盘前已核 64） | ✅ 64 | （略，同盘前） |
| 关注·面板/峰哥 | 本档未能重读；上次成功读取 follow 空、watch=NOK | ⚠️ 暂不可用 | 上次：NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。盘前已写、以及 11/10 已 SHORT 的十月 CPI 等已标续事件，第一档已标续事件，本档一律标「续」。

### 1. 宏观
1. **十月 CPI = 续（11/10 盘前已抬并短推，本档不另抬）**：BLS USDL-26-1685（季调整体环比 **+0.4%**、核心 **+0.3%**，均高过共识约 0.1 个百分点）已于 **11/10 盘前 SHORT**，第一档已把 Goolsbee PBS 再报与开盘复述标续。本窗无新的官方通胀打印。GNews 约 10:17 ET 的汇率/金银展望仍是同一读数后的定价复述。[MNI](https://www.mnimarkets.com/articles/wednesdaythursday-calendar-veterans-day-1794396396163) / BLS 11 月日历仍将 11/11 标为退伍军人节、本日无发布；周五 **11/13 08:30 ET** 十月 PPI 仍是日历项。→ **续，不另抬 major_macro**。
2. **三大指数：纳指与标普涨幅稳住、道指略弱；科技/芯片涨幅多数扩大（价量；不抬）**：Yahoo 约 **10:37 ET**：道指 **52099.65（−0.25%）**、标普 **7591.68（+0.94%）**、纳指 **25430.822（+1.46%）**（相对第一档约 09:36 ET 的 −0.13% / +0.85% / +1.45%，道指略弱、标普略强、纳指几乎持平）。期货约 **10:27 ET**：YM=F **52187（−0.24%）**、ES=F **7611.25（+0.89%）**、NQ=F **28353.75（+1.86%）**。VIX 约 **10:22 ET** 报 **18.12（−6.89%）**，低于第一档约 18.33（−5.81%）。CNBC 约 **10:13–10:28 ET**、Yahoo / Economic Times 盘中综述仍把走强主要归因于 CoreWeave 三季报后的 AI/科技反弹（见选股）。→ **盘中价量是开盘已给出方向的延续，alone 不够再抬 major_macro**。
3. **退伍军人节日历与债市休市（不抬）**：纽交所/纳斯达克正常开市；债券市场按 SIFMA 休市；MNI 称**本日无美国宏观数据、无美联储讲者、无国债拍卖**。Yahoo `^TNX` 约 **4.998（+0.30%）**，成交量 0、高低同价，与第一档约 09:21 ET 读数相同，**不能当成常规现券场内成交**。Fed Monetary / press_all 本窗 **0**。不是新 FOMC。下一次议息日历仍为 12 月 8–9 日。
4. **十月非农超预期 = 续（不另抬）**：已于 **11/06 盘前 SHORT**（+165k）。本窗无新的 BLS 就业报告。
5. **中期选举结果叙事 = 续（不另抬）**：已于 **11/04 盘前抬 major_macro 并 PUSH**。本窗 GNews 约 **10:00–10:32 ET** 为国会民调图与特朗普支持率跟进，不是新的选举结果。Hegseth 弹劾决议已在盘前按众议院书记官 Roll Call 317（11/10 18:02 ET，211–204 动议交付委员会）记入、不升格；本窗约 09:36–10:25 ET 多篇「弹劾受阻 / 闯关」是同一表决结果的颜色稿。→ **续，不另抬**。
6. **英伟达董事会调查 CEO 黄仁勋（续；记入选股，不升格宏观）**：11/08 起已多次写入；独董声明留聘 Wachtell 已在 11/10 第六档补记；第一档已写开盘反弹与 Ives 评论。本窗是同题盘中跟进：CNBC 约 **09:35–09:39 ET** 再写反弹与对华问题；Yahoo 约 **10:21–10:24 ET** 写财报前下调与「两大风险定价」。Yahoo 约 **NVDA 174.955（+3.65%）**，成交约 **1.02 亿**，日内约 **170.77–175.13**（第一档开盘约 **173.87 / +3.01%**）。→ **续（盘前已记入选股）；价量略扩 alone 不够再抬；不升格 major_macro**。
7. **油价 / 中东（续；不抬）**：Yahoo 约 **10:27 ET**：WTI **88.56（+2.93%）**、Brent **94.61（+3.41%）**，高于第一档约 09:26 ET 的 **87.06 / 92.63**，是盘前已写反弹的延续。GNews 约 **10:02 ET** 紧库存与中东风险、约 **10:30 ET** 沙特产量接近战前水平，以及约 **10:32 ET** WSJ「特朗普称再袭伊朗可能性不大」均为同题跟进；本窗报价与「油价回落」标题并不一致，**以 Yahoo 期货报价为准**。**未见已落地的停火协议或新的大规模军事行动硬政策**。→ **同题价量扩大，不够再抬**。
8. **Anthropic IPO 需求 / 估值传闻 = 续（不抬宏观）**：盘前与第一档已记定价区间约 $70–$78、或于 11/19 上市，以及认购倍数与估值传闻。本窗 Yahoo 约 **09:55 ET** 再述需求推高定价，部分稿被误挂到 SPCX RSS。公司不在股票池，仅作 AI 板块背景。→ **续，不抬宏观**。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续：价量回撤 + 误挂；不够抬**。
   - **价量**：Yahoo 约 **142.26（−0.58%）** vs 周二收 **$143.09**（第一档开盘约 **143.24 / +0.10%**）；成交约 **4229 万**，日内约 **138.62–145.16**（低点较第一档 142.82 下扩）。
   - **媒体**：Yahoo 约 **09:50–09:55 ET**「Anthropic IPO…」「Tesla … Cybercabs」为**误挂**，不是 SpaceX 公司稿。Flight 15 周五窗口 / Qualcomm Dragonwing / Starbase 约 $24B / Harrison 8-K / SINGULUS = **续**。
   - **EDGAR**：本窗持仓 **0**。Finnhub 持仓窗内 **0**（源站最新仍停在约 08:56 ET 第一档已写条目）。→ **价量回撤 / 误挂 alone 不够再抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **板块跟涨延续；无公司硬新闻；不够抬**。
   - **价量**：Yahoo 约 **62.515（+7.54%）** vs 周二收 **$58.13**（第一档开盘约 **61.515 / +5.82%**）；成交约 **4241 万**，日内约 **60.955–62.59**。
   - **媒体**：Yahoo / 24/7 Wall St. / Quiver 约 **09:47–10:00 ET** 把英特尔与 Marvell、台积电、AMD 写成 CoreWeave 上调指引后的芯片板块跟涨，**未见英特尔 8-K、IR 成交稿或新的监管行动**。Q3 盘后财报 / Classiq = **续**。
   - **EDGAR**：本窗持仓 **0**。Finnhub 持仓窗内 **0**（源站最新仍停在约 08:22 ET 第一档之前的 UBS 软稿）。→ **盘中价量扩大 + 板块跟涨不够再抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注上次名单；快照 11,010 股）· **续：价量，无新公司稿**。
   - Yahoo 约 **8.46（+2.55%）** vs 周二收 **$8.245**（第一档开盘约 **8.445 / +2.43%**）；成交约 **1811 万**，日内约 **8.355–8.529**。Yahoo RSS / Finnhub company-news 本窗 **0**。GNews 约 **09:41 ET**「Why is Nokia stock rallying today?」为价量分析稿；约 **10:02 ET**「Vend Marketplaces … NOK 2,850 Million」是挪威克朗债券，**不是诺基亚**。Moody / AI-RAN / 激励计划 6-K = **续**。无新 6-K/硬申报 → **价量 alone 不够抬**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **价量扩大 + 既有数字资产复述；不够抬**。
   - Yahoo 约 **82.73（+6.62%）** vs 周二收 **$77.59**（第一档开盘约 **80.14 / +3.29%**）；成交约 **199 万**，日内约 **79.68–82.89**。
   - **媒体**：Yahoo RSS / Finnhub 本窗 **0**。GNews 约 **10:26 ET**「Interactive Brokers expands digital asset offerings」指向既有能力建设：公司官网 **10/13** 加密质押稿、以及 CoinShares 于 **11/10** 宣布在 IBKR 上架 Staked SEI ETP，**不是本窗新的 IBKR 8-K 或 IR**。10-Q / 十月经纪指标盘前已标续。→ **价量扩大 / 既有产品复述不够再抬 material_new**。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV** · 盘前已写三季报 8-K（11/10 16:05 ET）及指引上调；第一档已写开盘价量与 CEO 称中期选举后不放慢扩产。本窗价量继续扩大：Yahoo 约 **59.23（+21.55%）**，成交约 **6970 万**，日内约 **53.81–59.57**（第一档约 **54.536 / +11.91%**）。CNBC 约 **10:28 ET** 更新稿称 CEO Michael Intrator 在 *Squawk on the Street* 表示已搁置其 10b5-1 减持计划（「Until there is a material change in … equity pricing, my 10b5 has been sidelined」；该计划下已售约 **826 万**股、均价约 **$96.14**、合计约 **$7.942 亿**）。页面初发约 09:20 ET，10:28 为更新后的 RSS 时间；选举/扩产表态第一档已写。本窗**无新的 CRWV 申报**（EDGAR 本窗 0）。→ **选股业绩的盘中延伸 + 访谈中的减持计划表态，不抬持仓、不升格宏观**。
6. **【选股】NVDA** · 约 **+3.65%**（见宏观第 6 条）。调查与财报前下调均为同题；**不抬持仓 material，不升格 major_macro**。其他芯片/科技（Yahoo 约 10:37 ET）：AMD **+5.48%**、AMAT **+5.72%**、MU **+11.42%**、SNDK **+14.45%**、TSM **+3.39%**、QCOM **+0.81%**、SOXL **+16.14%**、MSFT **−2.17%**、META **−0.97%**、AMZN **−1.62%**、GOOGL **+1.25%**、AAPL **+1.38%**、TSLA **+3.62%**、GEV **+3.13%**、NBIS **+15.97%**。
7. **【选股】NBIS / MU / SNDK / AMAT / TSM / LITE** · 均为 CoreWeave 业绩后的云/存储/设备/光模块跟涨与软稿；本窗无新 8-K。
8. **【选股】GOOGL** · Yahoo 约 **10:30 ET** 称 Alphabet 考虑首笔港币与新加坡元债券、规模或至约 **$30 亿**。本窗 EDGAR 无对应申报，属选股旁注，不抬宏观。
9. **【选股】META** · 约 09:41 ET 有巴西选举法庭罚款跟进；约 10:17 ET「10-cent AI model」为产品/商业软稿。Yahoo 约 **−0.97%**。选股旁注，不抬。
10. **【选股】LLY** · 约 09:45 ET 有 Taltz 与 Zepbound 联用的 3b 期数据稿。Yahoo 约 **1418.865（−0.94%）**。选股旁注，不抬宏观。
11. **【选股】MSFT / AMZN / AAPL / TSLA** · 本窗多为板块软稿或相邻标题（Anthropic 工具、低门槛减排加速器、存储价格评论、Cybercab）；MSFT 约 **−2.17%**、AMZN 约 **−1.62%** 为价量，未见本窗新 8-K。
12. **关注**：本档列表**暂不可用**；NOK 见持仓条。

### SEC EDGAR（11/11 09:35 ET – 约 11:00 ET）
- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**0**
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 盘前与第一档已列的申报 acceptance 均在本窗之前 → **不重复计入本窗命中**

### 行情样本（Yahoo chart：股票约 10:37 ET；期货约 10:27 ET；TNX/VIX 约 10:22 ET）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 82.73 | +6.62 |
| INTC | 62.515 | +7.54 |
| NOK | 8.46 | +2.55 |
| SPCX | 142.26 | −0.58 |
| ^DJI | 52099.65 | −0.25 |
| ^GSPC | 7591.68 | +0.94 |
| ^IXIC | 25430.822 | +1.46 |
| NVDA | 174.955 | +3.65 |
| CRWV | 59.23 | +21.55 |
| ^VIX | 18.12 | −6.89 |
| ^TNX | 4.998 | +0.30 |
| CL=F | 88.56 | +2.93 |
| BZ=F | 94.61 | +3.41 |

注：`^TNX` 在债市休市背景下只作参考（成交量 0）。YM=F **52187（−0.24%）**、ES=F **7611.25（+0.89%）**、NQ=F **28353.75（+1.86%）**。

### 判定
- `material_new_holding_event` = **false**（持仓四只本窗 EDGAR 0；无新 8-K / 成交确认 / 监管行动。SPCX 仅为价量回撤与误挂；INTC 为芯片跟涨延续；NOK 无新公司稿；IBKR 价量扩大与既有数字资产复述不够抬）
- `major_macro` = **false**（本日无美国官方打印、无新 FOMC；十月 CPI 已于 11/10 盘前抬过并短推。NFP / 选举 / Hegseth 表决结果 / NVDA 调查 / 油价续涨 / Anthropic IPO / CRWV 选股业绩与 10b5-1 访谈均为续或选股旁注）
- 短推：**SILENT**（无新的持仓硬命中，亦无本窗新的重大宏观）

生成：2026-11-11 约 23:4x HKT · #134 盘中新闻（定时·第二档·部分降级·两机离线·持仓快照·关注暂不可用·Finnhub 67/67·EDGAR 67/67·SILENT） · 只读

## 盘中 · 2026-11-11 约 09:35 ET（22:35 HKT Wed Nov 11）· 定时 · 盘中新闻 · 第一档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第一档**盘中；slot=`first ~09:35 ET / 22:35 HKT`；触发 UTC `2026-11-11T14:35:12.170Z`；接盘前终点 ≈ **08:45 ET**；**OBS-038 同日第一档盘中旗标**（盘前 **SILENT**：十月 CPI 已于 11/10 盘前 SHORT，本档一律标「续」，不把盘前正文当本窗新发现；Goolsbee / Waller / Logan / Paulson、非农、选举、Hegseth 表决结果、NVDA 董事会调查、Qualcomm、$40B、Starbase 约 $24B、Harrison 8-K、INTC 财报/Classiq、NOK Moody·激励计划、IBKR 10-Q、SINGULUS 供应商公告、Flight 15 周五窗口、油价/中东、Anthropic IPO、CRWV 选股三季报本档一律标「续」；开盘价量 / 芯片反弹 / 期指与 VIX 对 CoreWeave 业绩的即时反应 alone 不够再抬）；OBS-036：相对 :34 档**几乎卡点**（触发 14:35:12Z ≈ 09:35:12 ET，约 **+1 分钟**），只记**勿改 cron**；本窗条目均重新拉源判定；**退伍军人节**：纽交所/纳斯达克正常开市，债券市场休市，本日无美国宏观数据、无美联储讲者）
时间窗（美东）：**2026-11-11 08:45 – 约 09:35 ET**（港时约 21:45 – 22:35 HKT；公开源过滤至约 09:50 ET；EDGAR 过滤至约 10:00 ET；EST UTC−5）
行情状态：RTH 已开约 5 分钟（触发时）；Yahoo chart 股票取样约 **09:36 ET / 22:36 HKT**，股指期货约 **09:26 ET**，10 年期美债与 VIX 约 **09:21 ET**。Yahoo 未返回 `marketState` 字段，但成交量与日内高低说明已进入常规交易。开盘方向与盘前期指一致：纳指与标普走高、道指近乎平开，科技/芯片随 CoreWeave 三季报反弹；因债券市场休市，Yahoo `^TNX` 约 **4.998%**（成交量 0，高低同价）**不能当成常规现券场内成交**。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines `connected=false`）
- ❌ **Mac mini 离线**（`072d4fa3-…` ListMachines `connected=false`）→ 默认现役 HMAC/Gateway **不可达**；**不要硬连**
- 持仓：无 live positions → 回退 **2026-10-10 05:07 HKT 快照**（明确标注）
- 选股：沿用 GitHub main `restart/engine/config/stock_picks.json` **64**（盘前档已核对，`generated_at` 2026-10-04）；universe unique **67**
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，未把密钥拷出，本档未能从离线机器重取钥匙串）：company-news **67/67**、fail 0（初拉 66/67，WAL 一次 SSL 中断后已补拉成功，窗内 0；另有 429 补拉：VST / WMT / WPM / XEL）；calls **85**；本窗命中 **18**；持仓窗内 **3**（SPCX 3 / INTC 0 / IBKR 0 / NOK 0）；general **2**
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **08:45 – 约 10:00 ET**，**67/67 读取成功**，本窗命中 **0**；**持仓四标的 0**
- 公开 RSS ✅：CNBC Top **9** / Economy **0** / Markets **0** / Tech **2**；**Fed press_all 0**、**press_monetary 0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（Reuters / Investing.com / Yahoo / BLS 11 月日历 / MNI / Kiplinger 开盘与退伍军人节日历；INTC 开盘走强为芯片板块跟涨，未见公司 8-K）
- 关注：本档两机离线，未能重读 `/assistant/v1/watchlist` → **关注列表暂不可用**（上次成功读取 11/10 05:11 HKT：面板 follow 空，watch=NOK；NOK 已在持仓）
- 失败 / 降级：MacBook、Mac mini 均离线 → 无 live positions；持仓快照回退；关注本档暂不可用。`BRK.B` Yahoo chart 404（应用 `BRK-B`）。Yahoo / Google News 中 AEP 一条连接中断，不影响股票池主计数。

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注上次读取 NOK）。

| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook、Mac mini 均离线；沿用 10/10 05:07 HKT 快照 | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 选股 | GitHub main stock_picks.json（盘前已核 64） | ✅ 64 | （略，同盘前） |
| 关注·面板/峰哥 | 本档未能重读；上次成功读取 follow 空、watch=NOK | ⚠️ 暂不可用 | 上次：NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。盘前已写、以及 11/10 已 SHORT 的十月 CPI 等已标续事件，本档一律标「续」。

### 1. 宏观
1. **十月 CPI = 续（11/10 盘前已抬并短推，本档不另抬）**：BLS USDL-26-1685（季调整体环比 **+0.4%**、核心 **+0.3%**，均高过共识约 0.1 个百分点）已于 **11/10 盘前 SHORT**。本窗无新的官方通胀打印。[BLS 11 月日历](https://www.bls.gov/schedule/2026/11_sched_list.htm) 将 11/11 标为退伍军人节、本日无发布；周五 **11/13 08:30 ET** 十月 PPI 仍是日历项。CNBC 约 **09:24 ET**「Fed's Goolsbee calls inflation report 'borderline disturbing'…」是盘前已记的同一场 PBS 访谈再报（盘前约 08:16–08:29 ET 已附在 CPI 条下），与 Waller / Logan / Paulson 同属已公布读数的官员表态，**不单独再抬**。GNews 约 09:26–09:30 ET 把「加息押注」写成 CPI 后的市场复述，不是新 FOMC。→ **续，不另抬 major_macro**。
2. **开盘：纳指与标普走高、道指近乎持平；科技/芯片随 CoreWeave 业绩反弹（价量；不抬）**：Yahoo 约 **09:36 ET**：道指 **52165.77（−0.13%）**、标普 **7584.55（+0.85%）**、纳指 **25430.51（+1.45%）**。期货约 **09:26 ET**：YM=F **52426（+0.21%）**、ES=F **7616.75（+0.96%）**、NQ=F **28376.75（+1.95%）**，与盘前约 08:29 ET 样本（YM **52457 / +0.27%**、ES **7616.25 / +0.95%**、NQ **28378 / +1.95%**）方向和幅度接近。VIX 约 **09:21 ET** 报 **18.33（−5.81%）**。Reuters 约 08:52 ET、CNBC 约 09:32 ET 将走强主要归因于 CoreWeave 三季报后的 AI/科技反弹（见选股）。→ **开盘价量是盘前期指已给出的方向落地，alone 不够再抬 major_macro**。
3. **退伍军人节日历与债市休市（不抬）**：纽交所/纳斯达克正常开市；债券市场按 SIFMA 休市；BLS / MNI / Kiplinger 均称**本日无美国宏观数据、无美联储讲者、无国债拍卖**。Yahoo `^TNX` 约 **4.998（+0.30%）**，成交量 0、高低同价，与盘前约 08:24 ET 读数相同，**不能当成常规现券场内成交**。Fed Monetary / press_all 本窗 **0**。不是新 FOMC。下一次议息日历仍为 12 月 8–9 日。
4. **十月非农超预期 = 续（不另抬）**：已于 **11/06 盘前 SHORT**（+165k）。本窗无新的 BLS 就业报告。
5. **中期选举结果叙事 = 续（不另抬）**：已于 **11/04 盘前抬 major_macro 并 PUSH**。本窗 CNBC 约 **09:34 ET** 有 CoreWeave CEO 称中期选举后的「new political reality」不会放慢扩产，属选股业绩跟进，不是新的选举结果。Hegseth 弹劾决议已在盘前按众议院书记官 Roll Call 317（11/10 18:02 ET，211–204 动议交付委员会）记入、不升格；本窗 GNews 多为未投票议员名单等颜色稿。→ **续，不另抬**。
6. **英伟达董事会调查 CEO 黄仁勋（续；记入选股，不升格宏观）**：11/08 起已多次写入；独董声明留聘 Wachtell 已在 11/10 第六档补记。本窗是同题开盘反弹：CNBC 约 **09:35 ET**「Nvidia shares rebound… ahead of earnings」；Yahoo / Barron's / Fast Company 约 09:26–09:30 ET 写反弹与 Dan Ives 称若撤换黄仁勋或抹去约 **$1.2 万亿**市值的评论；另有约 09:15 ET「售芯片给黑名单中国大学」的报道跟进。Yahoo 约 **NVDA 173.87（+3.01%）**，成交约 **4303 万**，日内约 **172.50–174.93**（周二收约 **$168.80 / −5.53%**）。Baird 下调等盘前已旁注。→ **续（盘前已记入选股）；开盘价量与同题加深 alone 不够再抬；不升格 major_macro**。
7. **油价 / 中东（续；不抬）**：Yahoo 约 **09:26 ET**：WTI **87.06（+1.19%）**、Brent **92.63（+1.25%）**，略低于盘前约 08:29 ET 的 **87.37 / 92.97**，仍是盘前已写的反弹（伊朗核材料不外运、霍尔木兹航运风险等叙事）。Newsquawk 开盘综述提到伊朗官员放话若再遭袭击将打击更远美军基地，仍属同题跟进，**未见已落地的停火协议或新的大规模军事行动硬政策**。→ **同题价量，不够再抬**。
8. **Anthropic IPO 需求 / 估值传闻 = 续（不抬宏观）**：盘前已记定价区间约 $70–$78、或于 11/19 上市。本窗 Yahoo / Bloomberg 转述约 **08:56 ET** 称认购倍数超过可售股份，约 09:13 ET 有估值或升至约 **$1.5 万亿**的市场传闻。公司不在股票池，仅作 AI 板块背景；部分稿被误挂到 SPCX RSS。→ **续，不抬宏观**。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续：Flight 15 日历再述 + 软稿/误挂；不够抬**。
   - **价量**：Yahoo 约 **143.24（+0.10%）** vs 周二收 **$143.09**；成交约 **1603 万**，日内约 **142.82–145.16**。
   - **媒体**：Finnhub/Yahoo 约 **08:50 ET**「Elon Musk Aims for Historic 'Double Catch' Friday」与盘前已写的 Flight 15 日历为同一件事（公司更新：周五 **11/13 17:45 ET** 在得州 Starbase 开启 75 分钟窗口，计划部署 26 颗 Starlink V3，并测试塔臂回收 Super Heavy V3 与上层级）→ **日历再述，不是新 8-K**。约 **08:45 ET**「Musk’s Companies Will Face Intense Democrat Scrutiny…」为中期选举后的分析软稿（亦挂 TSLA）。约 **08:56 ET** Anthropic IPO 需求稿、约 09:24 ET OpenAI 营收视频、约 09:00 ET Neo 任命稿为**误挂**。Qualcomm Dragonwing / Starbase 约 $24B / Harrison 8-K（11/06 16:15 ET）/ SINGULUS 供应商官网公告 = **续**。
   - **EDGAR**：本窗持仓 **0**。Finnhub 持仓窗内 **3**（上述日历再述、软稿与误挂）。→ **价量 / 日历再述 / 软稿 alone 不够再抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **板块跟涨；无公司硬新闻；不够抬**。
   - **价量**：Yahoo 约 **61.515（+5.82%）** vs 周二收 **$58.13**；成交约 **1427 万**，日内约 **61.44–62.24**。
   - **媒体**：Finnhub company-news、Yahoo RSS、Google News 本窗 **0**。Investing.com / Yahoo 开盘综述把英特尔约 **+6%** 的盘前/开盘走强，写成 CoreWeave 上调指引后的芯片板块跟涨（同期 MU、AMD、AMAT、SNDK、TSM 亦走强），**未见英特尔 8-K、IR 成交稿或新的监管行动**。Q3 盘后财报 / Classiq = **续**。
   - **EDGAR**：本窗持仓 **0**。→ **开盘价量 + 板块跟涨不够再抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注上次名单；快照 11,010 股）· **续：价量，无新稿**。
   - Yahoo 约 **8.445（+2.43%）** vs 周二收 **$8.245**；成交约 **844 万**，日内约 **8.425–8.529**。Yahoo RSS / Finnhub company-news / GNews 本窗 **0**。Moody / AI-RAN / 激励计划 6-K = **续**。无新 6-K/硬申报 → **价量 alone 不够抬**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· Yahoo 约 **80.14（+3.29%）** vs 周二收 **$77.59**；成交约 **33.8 万**，日内约 **79.68–80.81**。本窗 Yahoo/GNews/Finnhub **0**；10-Q / 十月经纪指标盘前已标续。未见新 8-K → **价量 alone 不够抬 material_new**。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV** · 盘前已写三季报 8-K（11/10 16:05 ET）及指引上调；本窗是开盘价量与管理层跟进。Yahoo 约 **54.536（+11.91%）**，成交约 **2666 万**，日内约 **53.81–57.40**（周二收 **$48.73**）。CNBC 约 **09:32–09:34 ET** 称纳指走强由 CoreWeave 领涨，并引 CEO 称中期选举后的政治环境不会放慢扩产。本窗**无新的 CRWV 申报**（EDGAR 本窗 0）。→ **选股业绩的开盘反应，不抬持仓、不升格宏观**。
6. **【选股】NVDA** · 开盘约 **+3.01%**（见宏观第 6 条）。调查、国会听证不确定性、Baird 下调与 Ives 评论均为同题；**不抬持仓 material，不升格 major_macro**。其他芯片/科技（Yahoo 约 09:36 ET）：AMD **+3.19%**、AMAT **+4.19%**、MU **+5.90%**、SNDK **+8.02%**、TSM **+4.01%**、QCOM **+2.04%**、SOXL **+12.11%**、MSFT **−0.16%**、META **+0.61%**、AMZN **+0.81%**、GOOGL **+1.38%**、AAPL **+0.85%**、TSLA **+2.64%**、GEV **+2.83%**、NBIS **+11.99%**。
7. **【选股】NBIS** · 开盘约 **+11.99%**，媒体多将其写成 CoreWeave 业绩后的同类云厂商联动；另有待公布的三季报日历项。本窗无新 8-K。
8. **【选股】DELL** · 约 09:00 ET 有阿拉巴马州高性能计算中心、以及与 KIOXIA 单机柜对象存储的产品公关，不是 8-K。
9. **【选股】MU / SNDK / AMAT / TSM** · 均为芯片板块跟涨与分析软稿（CoreWeave 后的存储/设备反弹；AMAT「产量翻倍」访谈为软稿）。TSMC 董事会 6-K 已在盘前补记。
10. **【选股】CVX / XOM / NEM** · 约 09:32 ET 有「通胀高于 3%、能源股息」软稿；NEM 约 08:56 ET「金矿股随金价反弹」为板块稿。XOM **+0.22%**、CVX **+0.17%**，与油价小幅反弹方向一致。
11. **关注**：本档列表**暂不可用**；NOK 见持仓条。

### SEC EDGAR（11/11 08:45 ET – 约 10:00 ET）
- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**0**
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 盘前已列的申报 acceptance 均在本窗之前（CRWV 8-K、COST 8-K、LITE 425、SO S-3ASR、B 6-K、JPM 424B 等）→ **不重复计入本窗命中**

### 行情样本（Yahoo chart：股票约 09:36 ET；期货约 09:26 ET；TNX/VIX 约 09:21 ET）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 80.14 | +3.29 |
| INTC | 61.515 | +5.82 |
| NOK | 8.445 | +2.43 |
| SPCX | 143.24 | +0.10 |
| ^DJI | 52165.77 | −0.13 |
| ^GSPC | 7584.55 | +0.85 |
| ^IXIC | 25430.506 | +1.45 |
| NVDA | 173.87 | +3.01 |
| CRWV | 54.536 | +11.91 |
| ^VIX | 18.33 | −5.81 |
| ^TNX | 4.998 | +0.30 |
| CL=F | 87.06 | +1.19 |
| BZ=F | 92.63 | +1.25 |

注：`^TNX` 在债市休市背景下只作参考（成交量 0）。YM=F **52426（+0.21%）**、ES=F **7616.75（+0.96%）**、NQ=F **28376.75（+1.95%）**。

### 判定
- `material_new_holding_event` = **false**（持仓四只本窗 EDGAR 0；无新 8-K / 成交确认 / 监管行动。SPCX 仅为 Flight 15 日历再述与软稿/误挂；INTC / IBKR / NOK 的开盘涨幅是价量或板块跟涨，不够抬）
- `major_macro` = **false**（本日无美国官方打印、无新 FOMC；十月 CPI 已于 11/10 盘前抬过并短推，Goolsbee 再报不另抬。NFP / 选举 / Hegseth 表决结果 / NVDA 调查 / 油价 / Anthropic IPO / CRWV 选股业绩的开盘价量均为续）
- 短推：**SILENT**（无新的持仓硬命中，亦无本窗新的重大宏观）

生成：2026-11-11 约 22:4x HKT · #134 盘中新闻（定时·第一档·部分降级·两机离线·持仓快照·关注暂不可用·Finnhub 67/67·EDGAR 67/67·SILENT） · 只读
