# 盘前新闻 · 2026-11-09（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-11-06 约 14:38 ET – 2026-11-09 约 08:4x ET**（港时 11/07 约 03:38 – **约 21:4x HKT**；SUG-021 美东 **08:35** 档，本档触发约 **08:35 ET / 21:35 HKT**，**几乎卡点**（约晚 0–几分钟量级），与 OBS-036 同类；**勿改 cron**；**周一盘前**，距 09:30 ET 开盘约 45–50 分钟；**美东冬令时 EST=UTC−5**；中间含 11/06 盘中第六档（~14:38 ET，SILENT）与 11/07 05:06 HKT 收盘后区间档（基于 11/06 周五收盘，SILENT；当时写「无 SPCX 8-K」，因 8-K 受理约 16:15 ET，略晚于该档触发）；本档为 **11/09 首次盘前**，窗口覆盖周末）
行情状态：本报告**主体不取价**（文中价位、涨跌幅均为所引媒体报道或 Yahoo Finance 公开页/期货口径，**非** Gateway 持仓估值）。持仓四只 Yahoo chart 的 `regularMarketPrice` 仍是**周五 RTH 收盘锚点**（`preMarketPrice` 未刷新）；期货、油价、VIX、10 年期美债收益率为周一盘前取样。
上次运行：`intraday_news` = 2026-11-06T19:38:51Z ≈ 11/06 **约 14:38 ET**（第六档，**本窗起点**，SILENT）；`intraday_range` = 2026-11-07 05:06 HKT 收盘后区间（ok_degraded，基于 11/06 周五收盘，SILENT）；`premarket_news` = 2026-11-06T13:35:38Z（11/06 盘前，**SHORT**，十月非农）

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`）：合天引擎 8787 在听、HMAC 可读；**IB Gateway 4001 未监听**，`status.connected=false`，`/assistant/v1/positions` 返回空数组（**不能当成已清仓**）。Mac mini ❌ **离线**（`072d4fa3-…`）→ 默认 HMAC/Gateway **不可达**（ListMachines 核实；**不要硬连**）
- Finnhub ✅（MacBook `/tmp/finnhub_key.txt`，未把密钥拷出）：company-news **67/67**、fail 0；本窗命中 **1470**（周末宽窗 + 相关标签噪音偏多）；持仓窗内 **104**（SPCX 72 / INTC 31 / IBKR 1 / NOK 0）；general **55**
- SEC EDGAR ✅（盒子，submissions 粗筛；acceptance→**EST −5h**）：自 11/06 **14:38 ET** 至约 11/09 **08:45 ET**，**67/67 读取成功**，miss 0；命中 **70**；**持仓 filings=1（仅 SPCX 8-K Item 5.02）**；IBKR / INTC / NOK 本窗 **0**
- 公开 RSS ✅：CNBC Top（30）/ Economy（2）/ Markets（7）/ Tech（24）；Fed press_all **本窗 0**；Fed Monetary **0**
- 补充 ✅：Yahoo Finance chart / 期货公开价；Yahoo / Google News RSS；WebSearch / 原文页（Nvidia 董事会声明、SPCX 8-K 与 IR、CEG 公司稿、Berkshire/CNBC）
- 失败 / 降级：Mac mini 离线；MacBook 引擎在、Gateway 断 → 无 live positions；持仓沿用 **2026-10-10 05:07 HKT** 快照（快照后若有成交，股数可能不准）。关注列表**本档可读**（不再写「暂不可用」）

股票池（去重 67）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook 引擎 HMAC 通但 Gateway 断（positions=[]）；Mac mini 离线；沿用 10/10 05:07 HKT 快照 | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | GitHub main `restart/engine/config/stock_picks.json`（本档种子 64，`generated_at` 仍为 2026-10-04） | ✅ 64 | AAPL AEM AEP AES AMAT AMD AMZN AU B BE BEP BRK.B CAT CCJ CEG COP COST CRWV CVX D DELL DUK ETR FNV GEV GFI GOOGL JNJ JPM KGC LITE LLY META MPC MRK MSFT MU NBIS NEE NEM NFLX NRG NVDA OKLO PCG RGLD SIG SII SMR SNDK SO SPCX TLN TSLA TSM UNH V VST WAL WMT WPM XEL XOM ZION |
| 关注·面板 | 引擎 `/assistant/v1/watchlist`（`follow_ok=true`，面板 follow） | ✅ 可读·空 | — |
| 关注·峰哥 | 同上 `watch_ok=true`（选股页顶层 watchlist） | ✅ | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **期指反弹、油价回落（价量 / 同主题续，不另抬）**：Yahoo 周一盘前取样约 **YM +1.11%（51953）**、**ES +0.77%（7458.75）**、**NQ +0.73%（27282.75）**；**CL $87.55（−3.61%）**、**BZ $94.41（−3.98%）**；VIX 约 **23.42（−8.66%）**、10 年期美债收益率约 **4.843%（−0.33%）**。CNBC 约 08:34 ET 写「Dow futures rally 600 points as oil prices drop」。原油回落与 Reuters 等转述的特朗普称若谈判推进则「高度不太可能」再袭伊朗同主题；CNBC 另有 Rubio 对中东外交偏悲观的采访。→ **油价/中东主题续 + 期指价量 alone 不够抬 major_macro**。
2. **英伟达董事会调查 CEO 黄仁勋（公司事件，见选股；不升格宏观）**：11/08（周日）Nvidia 董事会声明启动独立调查，称黄仁勋可能是「外国情报活动」的目标；独立董事委员会外聘律师主持；董事会表示目前没有理由认为国家安全或公司机密已泄露，并对黄仁勋及其团队表示信任。黄仁勋向员工致歉并称将配合调查；公司对 CNBC 表示他将继续担任 CEO。CNBC/AP/Yahoo 写盘前股价约 **−5%**（Yahoo `regularMarketPrice` 仍停在周五收盘约 **$186.64 / +2.78%**，未反映盘前）。期指仍上涨。→ **记入【选股】NVDA，不升格 major_macro**（非央行决议 / 非农 / CPI / 选举结果）。
3. **十月非农超预期 = 续（不另抬）**：已于 **11/06 盘前 SHORT**（+165k vs 预期约 59–65k 等）。本窗无新的 BLS 就业报告。
4. **中期选举结果叙事 = 续（不另抬）**：已于 **11/04 盘前抬 major_macro 并 PUSH**。本窗仍有民主党翻控后的 AI/数据中心监管、政策调查软稿。
5. **利率 / Fed**：本窗 Fed Monetary **0**、press_all **0**。媒体预告本周将有 **CPI / PPI**，并讨论上周非农之后 12 月加息的不确定性。→ **无新 FOMC 决议、无新通胀读数；日历项不另抬**。
6. **周五收盘回顾（区间日报）**：IBKR **$75.82（+4.25%）**、INTC **$56.28（+7.71%）**、NOK **$7.66（+2.61%）**、SPCX **$134.27（+8.62%）**（Yahoo；区间档 SILENT）。
7. **日历**：本档为**周一盘前**；今日随后还有盘中新闻档。本周关注通胀数据和部分科技/电力财报（选股里的 CRWV、CEG 已出等）。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **本窗 EDGAR：8-K Item 5.02** · Accepted 约 **11/06 16:15 ET** · `0001628280-26-071689`（最早事项日 2026-11-04）。董事 **Donald Harrison**（Google 全球合作与企业发展总裁，约 2015 年起任董事）通知辞职，即时生效；公司称**并非**因运营、政策或实务分歧。IR 新闻稿（11/06）致谢其十余年服务；CNBC（约 17:24–17:30 ET）与随后 Yahoo/Finnhub（11/07「Google’s Man on SpaceX’s Board Just Quit After 11 Years」）跟进。媒体转述马斯克称与 Alphabet 存在利益冲突；Google 声明仍支持与 SpaceX 的长期合作。Alphabet 仍是公开报道中的最大机构持有人。→ **记入 holdings_filings=1；属无分歧的董事离任 8-K，合作口径仍在，不够单独抬 material_new**（11/07 区间档未写入该 8-K，因其受理略晚于该档触发）。
   另：**续** Qualcomm Dragonwing / Starlink Mobile（11/04 盘前已 PUSH）；**续** Apollo ~$40B GPU 融资；**续** Anthropic 约 $45B 算力协议（Bloomberg 2026-05-20 IPO 文件已披露，周末 Yahoo 二次营销稿不构成新成交）；周五 Baron 投资人大会上马斯克重申年底年化营收或超 **$1000 亿**、2027 年 12 月「最佳估计」或超 **$5000 亿**（Tesla North / 多家媒体；稿件亦写这些数字此前已在三季报沟通中浮现）——区间档已列「Musk Says SpaceX Will Hit a Revenue Number…」（11/06 15:26 ET）→ **标续，不另抬**。Stifel 维持买入、目标价 $190 等属分析师软稿。Yahoo 周五收 **$134.27（+8.62%）**；盘前媒体写偏强，Yahoo 未给出独立 `preMarketPrice`。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **软续**：本窗 **无新 INTC EDGAR**。Finnhub 31 条多为 NVDA/AMD 板块稿误挂或估值复盘（Cramer「暴跌约 30%」复述、政府持股、Classiq/指引余波）。Classiq 条款与 10/30 前后 10-Q 已披露口径 = **续**。Yahoo 周五锚点 **$56.28（+7.71%）**。→ **不抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **软续**：本窗 **无新 NOK EDGAR**，Finnhub company-news 本窗 **0**，Yahoo RSS **0**。GNews/ad-hoc 再述 Moody’s 恢复投资级、AI-RAN / 卫星切换等，区间档已写「NOK Moody/FMR 续」。注意一条 TradingView「EX. DIVIDEND NOK 0.50」是挪威克朗计价的其他公司，**不是**诺基亚。Yahoo 周五锚点约 **$7.66（+2.68%）**。→ **不抬 material_new**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **软续**：本窗 **无新 IBKR EDGAR**。Finnhub/Yahoo 仅有券商股与利率环境的软稿；德语媒体复述三季报创纪录与加息，数字已于 **10/15** 业绩稿披露，11/05 的 10-Q 归档已在 11/06 盘前写过。StreetInsider 有 Form ATS-N/MA 提示，属例行。Yahoo 周五锚点 **$75.82（+4.25%）**。→ **不抬 material_new**。

### 选股 / 关注命中（摘要）
5. **【选股】NVDA** · **新：董事会独立调查 CEO**（见宏观第 2 条）。CNBC/AP 引董事会 11/08 声明与黄仁勋致员工信；国会两党监督叙事、商务部对客户 Megaspeed 的既有关切被媒体并读。盘前约 −5%（媒体），指数期货仍涨。→ **选股公司事件，不抬持仓 material，不升格 major_macro**。
6. **【选股】BRK.B** · 公司 **11/07**（周六）新闻稿 / CNBC：三季度经营利润约 **$127.05 亿（−5.8%）**，净利润约 **$221.12 亿（−28%）**，回购约 **$96 亿**（上季约 $45 亿）；保险承保利润约 $13.52 亿（−43%）。本窗 EDGAR：**10-Q** 11/09 **06:01 ET**、**8-K** Item **2.02/9.01** 11/09 **06:10 ET**（正式归档）。
7. **【选股】CEG** · 公司 11/09 稿：三季度 GAAP EPS **$5.19**、调整后经营 EPS **$5.06**（上年同期调整后 $3.04）；上调并收窄全年调整后指引至 **$12.50–$12.80**；另列收购 Rhode Island State Energy Center（约 $7.15 亿，待批）、与 Amazon / Google 的长期核电相关协议、以及最高 **$50 亿** 的有条件 DOE 贷款承诺等。本窗 **8-K** Item **2.02/7.01/9.01** · 11/09 **06:53 ET**。Yahoo/媒体写盘前约 **+4%**。
8. **【选股】NRG** · 本窗 **8-K** Item **2.02** · 11/09 **06:45 ET**；**8-K** Item **7.01/9.01** · 11/09 **07:02 ET**（业绩/展示类归档）。
9. **【选股】VST** · 本窗 **10-Q** · 11/06 **17:46 ET**。
10. **【选股】CRWV** · 本周将发财报；CNBC 写「doom cycle」/信贷风险叙事；Yahoo 另有与 Wayve 的多年期合作稿。非本窗持仓事件。
11. **【选股】NEE / D** · 本窗各一份 **425**（同一受理 11/06 16:28 ET，合并相关）。
12. **【选股】TSLA** · **DEFA14A** · 11/06 17:00 ET；另有 Cybertruck 停产等马斯克周五发言的媒体复述（区间档已列标题）。
13. **【选股】AMD / MU / AMAT / QCOM 等** · 周五反弹后的板块复盘；媒体写 AMD 盘前偏强、与 NVDA 分化。属价量/软稿。
14. **【选股】JPM** · 本窗大量例行 **424B2 / 424B3 / FWP** → 过滤。
15. **【关注】NOK** · 见持仓条。

### SEC EDGAR（11/06 14:38 ET – 11/09 约 08:45 ET，67/67 读取成功，命中 70；时间取 submissions acceptance→EST）
- **持仓：SPCX 8-K Item 5.02 ×1（11/06 16:15 ET）；IBKR / INTC / NOK 本窗 0**
- **BRK.B** **10-Q** · 11/09 06:01 ET；**8-K** 2.02/9.01 · 11/09 06:10 ET
- **CEG** **8-K** 2.02/7.01/9.01 · 11/09 06:53 ET
- **NRG** **8-K** 2.02 · 11/09 06:45 ET；**8-K** 7.01/9.01 · 11/09 07:02 ET
- **VST** **10-Q** · 11/06 17:46 ET
- **TSLA** **DEFA14A** · 11/06 17:00 ET
- **NEE / D** **425** · 11/06 16:28 ET
- 例行：**JPM 424B2×28 + 424B3×21 + FWP×2**、Form **4**、**13G/A**、**144**、**13F-HR** 等

## 3. 盘中突发提示

- 仍为**盘前**（约 08:4x ET）：主导叙事是 **NVDA 董事会调查** 对单一股票的压力，与 **期指反弹 + 油价回落** 并存；开盘后可对照 NVDA 实际成交价（Yahoo 盘前字段本档未刷新）。
- **SPCX**：新 8-K 为 Harrison 董事离任（无分歧表述）→ **不够抬 material_new**；Qualcomm / $40B / Anthropic 旧协议 / Baron $5000 亿展望均为续。
- **INTC / NOK / IBKR**：本窗无新公司实质披露。
- 本周仍有 CPI/PPI 与部分选股财报（CRWV 等），不在本档预判。

## 4. 推送判断

- `material_new_holding_event` = **false**（SPCX 8-K 5.02 = 无分歧董事离任，记入 filings、不够单独抬；Qualcomm/$40B/Anthropic/$5000 亿展望/选举价量均为续；INTC/NOK/IBKR 无新实质）
- `major_macro` = **false**（NVDA 调查记入选股、不升格宏观；NFP/选举已短推→续；油价与期指价量 alone 不够；无新 FOMC/CPI）
- 结论：**SILENT**（不短推峰哥）
