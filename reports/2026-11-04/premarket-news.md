# 盘前新闻 · 2026-11-04（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-11-03 约 14:43 ET – 2026-11-04 约 08:33 ET**（港时 11/04 约 03:43 – **21:33 HKT**；SUG-021 美东 **08:35** 档，本档触发约 **08:33 ET / 21:33 HKT**，**几乎卡点**（约早 2 分钟），与 OBS-036 同类；**勿改 cron**；**周三盘前**，距 09:30 ET 开盘约 57 分钟；**美东冬令时 EST=UTC−5**（2026-11-01 起）；中间含 11/04 05:00 HKT 收盘后区间档，**SILENT**；本档为 **11/04 首次盘前**，`last_attempt_premarket` 此前为 11/03）
行情状态：本报告**主体不取价**（文中价位、涨跌幅均为所引媒体报道或 Yahoo Finance 公开页/期货口径，**非** Gateway 持仓估值）。持仓四只 Yahoo chart 取样多为**周二 RTH 收盘锚点**（盘前 preMarket 字段空/未刷新），盘前相对变动以媒体/Public.com 等公开盘前口径为准。
上次运行：`intraday_news` = 2026-11-03T19:43:42Z ≈ 11/03 **约 14:43 ET**（第六档，**本窗起点**，SILENT）；`intraday_range` = 2026-11-04 05:04 HKT 收盘后区间（ok_degraded，基于 11/03 周二收盘，SILENT）；`premarket_news` = 2026-11-03T13:33:34Z（11/03 盘前）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`）→ Finnhub 钥匙串不可达；Mac mini ❌ **离线**（`072d4fa3-…`）→ HMAC/Gateway **不可达**（父代理 ~21:33–21:35 HKT 核实；**不要硬连**）
- Finnhub ❌（MacBook 离线；本轮 **跳过** company-news / general；calls=0）
- SEC EDGAR ✅（盒子，submissions 粗筛；acceptance→**EST −5h**）：自 11/03 **14:43 ET** 至约 11/04 **08:40 ET**，**67/67 读取成功**，miss 0；命中 **106**；非例行/值得单列含 **AMD 8-K+10-Q**、**LITE 10-Q/425**、**UNH 10-Q**、**AES 10-Q**、**NEE/D 425**、**SII/BEP 6-K** 等；持仓仅 **IBKR Form 4**（例行）
- 公开 RSS ✅：CNBC Top（28）/ Economy（2）/ Markets（7）/ Tech（14）；Fed press_all **本窗 0**；Fed Monetary **0**
- 补充 ✅：Yahoo Finance chart / 期货公开价（持仓+部分选股/指数/油价；盘前期货取样）；Yahoo / Google News RSS；WebSearch（中期选举结果、盘前期货、INTC 续、SPCX Qualcomm/Boost、油价/伊朗）；CNBC/Yahoo 原文核验 SPCX–Qualcomm；Exa **未强制**（先验 429）
- 失败 / 降级：双机离线 → 无 live positions / 无 Finnhub；持仓沿用 **2026-10-10 05:07 HKT** 快照（快照后若有成交，股数可能不准）；**关注列表暂不可用**（面板；watch=NOK 沿用并入宇宙）；Exa 跳过；OBS-036 几乎卡点约 −2 分钟（**仍判盘前，非盘中第一档**）

股票池（去重 67）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | Mac mini 离线 → 无法 HMAC/Gateway；沿用 10/10 05:07 HKT 快照 | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | GitHub main `restart/engine/config/stock_picks.json`（本档种子 64） | ✅ 64 | AAPL AEM AEP AES AMAT AMD AMZN AU B BE BEP BRK.B CAT CCJ CEG COP COST CRWV CVX D DELL DUK ETR FNV GEV GFI GOOGL JNJ JPM KGC LITE LLY META MPC MRK MSFT MU NBIS NEE NEM NFLX NRG NVDA OKLO PCG RGLD SIG SII SMR SNDK SO SPCX TLN TSLA TSM UNH V VST WAL WMT WPM XEL XOM ZION |
| 关注·面板 | 引擎 watchlist follow / 面板 | 空 · **关注列表暂不可用**（双机离线） | — |
| 关注·峰哥 | 沿用上次 watch=NOK（非 live） | ⚠️ 沿用 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **中期选举结果落地（本窗硬冲击）**：CNBC / Reuters / Bloomberg / FXStreet — 民主党翻盘拿下**众议院与参议院**（媒体称 blue wave / 横扫）；特朗普称接受结果并愿与民主党合作。盘前期货先深跌后大幅回升：Yahoo chart 取样约 **YM +1.89%**、**ES +0.94%**、**NQ +0.24%**；媒体口径道指期货约 **+800～+935 点 / ~+1.6%～+1.8%**（CNBC「Dow futures surge 900 points」；Markets Insider ~08:15 ET）。国债收益率下行、美元走弱、黄金反弹（媒体）。→ **本窗可核实的重大选举结果 + 系统性市场反应 → 抬 major_macro**（此前各档仅为「选举日历 alone」不够，本档结果已落地）。
2. **政策/板块分化叙事**：德州州长易手等地方结果 → 媒体谈数据中心建设放缓风险；AI/数据中心与 Musk 相关标的盘前承压（CNBC）；医保/补贴预期下保险股盘前偏强（FXStreet 等）。属选举结果后的板块叙事，记入宏观背景。
3. **ADP / 就业**：CNBC — 私营就业 10 月增约 **86,000**（略高于预期口径）· 约 08:15 ET。单独不够抬 major_macro（已由选举结果抬升）。
4. **油价 / 伊朗同主题续**：WTI/Brent 本窗偏弱（Yahoo 取样约 **CL −1.74% / $94.4**、**BZ −1.78% / $101.8**）；Reuters/WSJ/Energies 谈选举结果与伊朗冲突不确定性。→ **油价/伊朗同主题续**，不另抬 major_macro。
5. **利率 / Fed**：本窗 Fed Monetary **0**、press_all **0**；FOMC 10/28、GDP/通胀 10/29 已短推 → **续**。媒体见「是否年内再加息」软讨论。
6. **周二收盘回顾（区间日报）**：IBKR **$77.46（+3.51%）**、INTC **$60.55（+0.97%）**、NOK **$8.48（+2.11%/~+2.17%）**、SPCX **$141.31（+3.62%）**（Yahoo；仓位风险参考合计约 **$8,192**；ATR% IBKR 4.07 / INTC 10.9 / NOK 5.92 / SPCX 5.25）。
7. **日历**：本档为**周三盘前**（触发时仍盘前）；**今日尚无盘中新闻档**。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **本窗新硬事件：与 Qualcomm 多年期地面蜂窝基建协议**。CNBC / Yahoo（约 **08:30 ET**）：Qualcomm 宣布 SpaceX 选用 **Dragonwing Cellular Infrastructure**，为 Starlink Mobile 在美建设地面 5G 基站网络，多年期、明年初起部署；财务条款未披露；Qualcomm 称系其迄今最大 5G 基础设施倡议之一。**本窗无对应 EDGAR 8-K**，但有 Qualcomm 公开声明可核验 → **抬 material_new_holding_event**（区别于此前 Boost Mobile **未确认洽谈**续写）。同窗：**Boost Mobile / EchoStar 媒体洽谈仍为续**（无成交/无 8-K）；盘前价量：Public.com 等约 **$130.18（约 −7.9%）**，媒体归因中期选举监管/德州结果与 Musk 政治押注回潮（Investing.com / CNBC）→ **价量 alone 不够抬 material**，但 Qualcomm 协议单独已抬。Shotwell / Trump Account 媒体叙事续。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续：Q3 AH 财报**（10/30 区间已 **material_new 并短推**）。周二 RTH 收约 **$60.55（+0.97%）**；盘前媒体约 **$58.7–$59.1（约 −2.4%～−3.1%）**（FinanceFeeds / Public.com）。对照 **【选股】AMD** AH 业绩 beat（数据中心近翻倍、Q4 指引偏强）盘前约 **+7%**（Reuters/CNBC）→ 叙事为「AMD 好、INTC 仍承压 PC」复述。本窗 **无新 INTC EDGAR 8-K/指引修正**；SK hynix Ohio 媒体谈续。→ **价量 alone / AMD 对照媒体复述不够抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **续：Moody’s Baa3**（媒体多在 11/03 午前已报，前档已旁注/续；本窗非新硬评级行动）。本窗增量：公司 **Global Network Traffic Report**（AI 2035 流量展望，GlobeNewswire/Yahoo）属展望软稿；Jefferies 维持买入等分析师复述。**无新 EDGAR 6-K/8-K**。Yahoo 周二锚点 **$8.48**。→ **不抬 material_new**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **软续 + 例行 Form 4**。本窗 EDGAR：**Form 4** · 11/03 **16:01 ET** · AccNo `0001381197-26-000158`（**例行，不算 material_new**）。Yahoo/媒体见比较稿、Cashtags 整合等软叙事。Yahoo 周二锚点 **$77.46（+3.51%）**。无新公司级 8-K/业绩硬申报。

### 选股 / 关注命中（摘要）
5. **【选股】AMD** · 本窗 **8-K** Item **2.02/7.01/9.01** · 11/03 **16:16 ET** · `0000002488-26-000188`；**10-Q** · 11/03 **18:00 ET** · `0000002488-26-000191`。媒体：Q3 beat、数据中心收入近翻倍、Q4 指引约 $17B；盘前约 **+7%～+8%**（CNBC/Reuters）。
6. **【选股】LITE** · 本窗 **10-Q** · 11/03 16:53 ET；**425** · 11/03 17:09 ET（并购宣传文件续）。
7. **【选股】UNH** · 本窗 **10-Q** · 11/03 16:04 ET；另有 **S-8 ×3**。
8. **【选股】AES** · 本窗 **10-Q** · 11/03 16:09 ET。
9. **【选股】NEE / D** · 本窗多份 **425**（约 11/03 16:27–17:41 ET；公用事业并购宣传口径）。
10. **【选股】SII / BEP** · 本窗 **6-K**（SII 11/03 16:15 与 11/04 07:00 ET；BEP 11/04 约 06:55–07:13 ET）。
11. **【选股】TSLA** · 盘前随选举/Musk 叙事偏弱（媒体约 −4%+ 量级；与 SPCX 同主题，非持仓硬申报）。
12. **【选股】AAPL / CRWV / NVDA 等** · 分析师点评与盘前分化；无本窗持仓级新硬事件要求。
13. **【选股】JPM** · 本窗大量例行 **424B2**（约 22+ 量级，另有 FWP/424B3）→ 过滤，不单列。
14. **【关注】NOK** · 见持仓条。

### SEC EDGAR（11/03 14:43 ET – 11/04 约 08:40 ET，67/67 读取成功，命中 106；时间取 submissions acceptance→EST）
- **IBKR** Form **4** · 11/03 16:01 ET · AccNo `0001381197-26-000158`（例行）
- **AMD** **8-K** Item **2.02/7.01/9.01** · 11/03 16:16 ET · `0000002488-26-000188`；**10-Q** · 11/03 18:00 ET · `0000002488-26-000191`
- **LITE** **10-Q** · 11/03 16:53 ET；**425** · 11/03 17:09 ET
- **UNH** **10-Q** · 11/03 16:04 ET；**S-8 ×3**
- **AES** **10-Q** · 11/03 16:09 ET
- **NEE / D** **425** 多份 · 11/03 16:27–17:41 ET
- **SII** **6-K** · 11/03 16:15 ET、11/04 07:00 ET
- **BEP** **6-K** · 11/04 06:55 ET、07:13 ET
- 例行：**424B2 ×22**（多为 JPM）、**FWP ×14**、**424B3 ×15**、Form **4 ×31**（含 IBKR/NFLX/LLY 等）、**144 ×1**、**13F-HR / SCHEDULE 13G/A** 各有
- **持仓：INTC / NOK / SPCX 本窗无新申报**；IBKR 仅例行 Form 4；**SPCX Qualcomm 协议未见本窗 8-K**

## 3. 盘中突发提示

- 仍为**盘前**（约 08:33 ET）：选举结果后期货回升；Musk/AI 相关与 SPCX/TSLA 盘前偏弱；AMD 盘前偏强。
- **SPCX**：Qualcomm 多年期基建协议 → **material_new**；Boost 媒体续；盘前大幅低开属价量，alone 不够。
- **INTC**：AH 财报为**续**；盘前跟跌 / AMD 对照 **alone 不够抬 material_new**。
- **NOK / IBKR**：Moody/展望软续；IBKR Form 4 例行。
- **双机离线**：持仓为 10/10 快照；若已有成交，持仓段可能过时；Finnhub 本轮缺失；Exa 未强制；**OBS-036：本档为盘前几乎卡点，勿记 no_premarket_2026-11-04 / 勿改写成盘中第一档 / 勿改 cron**。

---
来源：SEC EDGAR（submissions acceptance→EST）、CNBC RSS/原文（Qualcomm 协议、选举/期货）、Reuters/Bloomberg/FXStreet/Investing.com/Yahoo/FinanceFeeds/Public.com、Yahoo Finance chart/期货、区间日报 reports/2026-11-04/intraday-range.md、周二盘中第六档 reports/2026-11-03/intraday-news.md。Finnhub 本轮不可用；Exa 跳过。只读，不下单，不含买卖建议。

## 推送判定
- `material_new_holding_event` = **true**（**SPCX–Qualcomm** 多年期 Dragonwing/Starlink Mobile 地面基建协议，约 08:30 ET CNBC/Yahoo 可核验；无本窗 8-K。INTC AH/价量续；NOK Moody/展望续；IBKR Form 4 例行；Boost 媒体续）
- `major_macro` = **true**（民主党翻控众参两院的**可核实结果** + 道指期货约 +800～+935 点级系统性反应；油价/伊朗/ADP/Fed 续不另抬）
- `should_push_user` = **true** → **PUSH**
