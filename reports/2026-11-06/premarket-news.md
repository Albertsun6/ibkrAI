# 盘前新闻 · 2026-11-06（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-11-05 约 14:41 ET – 2026-11-06 约 08:4x ET**（港时 11/06 约 03:41 – **约 21:4x HKT**；SUG-021 美东 **08:35** 档，本档触发约 **08:35 ET / 21:35 HKT**，**几乎卡点**（约晚 0–几分钟量级），与 OBS-036 同类；**勿改 cron**；**周五盘前**，距 09:30 ET 开盘约 45–50 分钟；**美东冬令时 EST=UTC−5**；中间含 11/05 盘中第六档（~14:43 ET，SILENT）与 11/06 05:07 HKT 收盘后区间档（基于 11/05 周四收盘，SILENT）；本档为 **11/06 首次盘前**）
行情状态：本报告**主体不取价**（文中价位、涨跌幅均为所引媒体报道或 Yahoo Finance 公开页/期货口径，**非** Gateway 持仓估值）。持仓四只 Yahoo chart 取样多为**周四 RTH 收盘锚点**（盘前 preMarket 字段未统一刷新）；期货为盘前取样。
上次运行：`intraday_news` = 2026-11-05T19:43:36Z ≈ 11/05 **约 14:43 ET**（第六档，**本窗起点附近**，SILENT）；`intraday_range` = 2026-11-06 05:07 HKT 收盘后区间（ok_degraded，基于 11/05 周四收盘，SILENT）；`premarket_news` = 2026-11-05T13:37:09Z（11/05 盘前，**SILENT**）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`）→ Finnhub 钥匙串不可达；Mac mini ❌ **离线**（`072d4fa3-…`）→ HMAC/Gateway **不可达**（ListMachines 核实；**不要硬连**）
- Finnhub ❌（双机离线；本轮 **跳过** company-news / general；calls=0）
- SEC EDGAR ✅（盒子，submissions 粗筛；acceptance→**EST −5h**）：自 11/05 **14:41 ET** 至约 11/06 **08:45 ET**，**67/67 读取成功**，miss 0；命中 **72**；非例行/值得单列含 **IBKR 10-Q**（持仓）、**MU/META/GOOGL/SIG/VST/NEE/XEL/SMR 8-K**、**V 10-K**、**ZION/OKLO/SMR 10-Q**、**WPM 6-K×2** 等；**持仓 filings=1（仅 IBKR 10-Q）**；INTC/NOK/SPCX 本窗 **0**
- 公开 RSS ✅：CNBC Top（25，另刷新命中 08:47 ET 非农正文）/ Economy（1）/ Markets（2）/ Tech（11）；Fed press_all **本窗 0**；Fed Monetary **0**
- 补充 ✅：Yahoo Finance chart / 期货公开价；Yahoo / Google News RSS；WebSearch（十月非农、IBKR 10-Q vs 10/15 业绩稿、INTC Classiq 条款续、SPCX/选举/芯片反弹）
- 失败 / 降级：双机离线 → 无 live positions / 无 Finnhub；持仓沿用 **2026-10-10 05:07 HKT** 快照（快照后若有成交，股数可能不准）；**关注列表暂不可用**（面板；watch=NOK 沿用并入宇宙）；OBS-036 几乎卡点（**仍判盘前，非盘中第一档**）

股票池（去重 67）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook+Mac mini 离线 → 无法 HMAC/Gateway；沿用 10/10 05:07 HKT 快照 | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | GitHub main `restart/engine/config/stock_picks.json`（本档种子 64） | ✅ 64 | AAPL AEM AEP AES AMAT AMD AMZN AU B BE BEP BRK.B CAT CCJ CEG COP COST CRWV CVX D DELL DUK ETR FNV GEV GFI GOOGL JNJ JPM KGC LITE LLY META MPC MRK MSFT MU NBIS NEE NEM NFLX NRG NVDA OKLO PCG RGLD SIG SII SMR SNDK SO SPCX TLN TSLA TSM UNH V VST WAL WMT WPM XEL XOM ZION |
| 关注·面板 | 引擎 watchlist follow / 面板 | 空 · **关注列表暂不可用**（双机离线） | — |
| 关注·峰哥 | 沿用上次 watch=NOK（非 live） | ⚠️ 沿用 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **十月非农大幅超预期（新；抬 major_macro）**：BLS 约 **08:30 ET** / CNBC 约 **08:31–08:47 ET** — 非农就业 **+165,000**（道琼斯预期约 **+59,000** / 市场常见口径约 **+65,000**）；失业率 **4.1%**（预期约 4.2%）；平均时薪环比 **+0.4%**、同比 **+3.1%**（预期约 +0.3% / +2.9%）；8 月上修至 **186k**、9 月上修至 **60k**。→ **本窗新重大宏观数据，抬 major_macro**（非 CONT）。
2. **中期选举结果叙事续（不另抬）**：CNBC / CNN / Guardian — 民主党翻控众参后的席位收尾、政策调查预期、AI/数据中心监管顾虑；周四科技大跌后周五盘前消化。→ **已于 11/04 盘前抬 major_macro 并 PUSH → 本档标续，不另抬**。
3. **周四科技/AI 抛售余波 + 周五盘前反弹（价量 alone）**：周四 RTH Yahoo 锚点约 道指 **51523（−3.44%）**、标普 **7353.73（−4.36%）**、纳指 **24315（−5.52%）**、VIX **26.81**；CNBC Tech「Magnificent 7 蒸发约 $1T」「Tesla+SpaceX 合计市值蒸发超 $420B」属周四复盘。本档盘前 Yahoo 期货取样约 **YM −0.9% / ES +0.1% / NQ +1.3%**（非农前后芯片期货偏反弹）。→ **选举余波价量 / 隔夜亚股芯片跌后反弹 alone 不够再抬**（非农已单独抬）。
4. **油价 / 伊朗同主题续**：CNBC/Reuters/WSJ — 选举后中东和谈预期令油价周线承压；Yahoo 取样约 **CL $91.09（+0.63%）**、**BZ $98.67（+0.39%）**。→ **同主题续**，不另抬。
5. **利率 / Fed**：本窗 Fed Monetary **0**、press_all **0**；媒体谈 Warsh/议息频次属软叙事；Hammack/Barkin 渐进口径多为前窗复述。→ **无新 FOMC 决议；不另抬**（非农已抬）。
6. **周四收盘回顾（区间日报）**：IBKR **$72.73（−6.61%）**、INTC **$52.25（−10.33%）**、NOK **$7.46（−9.69%）**、SPCX **$123.62（−9.05%）**（Yahoo；区间档 SILENT）。
7. **日历**：本档为**周五盘前**；**今日尚无盘中新闻档**；非农已出。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续：Qualcomm Dragonwing / Starlink Mobile（11/04 盘前已 PUSH）+ $40B GPU 融资二次营销 + 选举/市值蒸发复述**。本窗 GNews/Yahoo 多为协议复述、监管路线图、Cathie/资金流软稿、Musk 背书方减持 SpaceX 敞口媒体稿。**无本窗新 SPCX EDGAR**。周四收约 **$123.62（−9.05%）**；盘前媒体谈反弹。→ **Qualcomm / $40B / 价量 / 软稿均标续，不抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续：AH/指引压力后的芯片抛售 + Classiq 条款媒体复述**。Classiq 收购约 **10/26** 公告，约 **$1.9B + 至多 $350M** 或有对价及现金/股票结算选项已在 **10/30 前后 10-Q** 披露；本窗 CTech 等为股价大跌背景下的条款复述 → **CONT，不抬**。Yahoo 周四锚点 **$52.25（−10.33%）**。**本窗无新 INTC EDGAR**。→ **价量 / 旧并购条款复述 alone 不够抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **软续**：估值/AI-RAN 与 NVIDIA 合作媒体稿、Moody’s 前窗续；本窗 **无新 NOK EDGAR**。Yahoo 周四锚点约 **$7.46（−9.69%）**。→ **不抬 material_new**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **本窗 EDGAR：10-Q** · Accepted 约 **11/05 16:01 ET** · `0001381197-26-000163`（季报期截至 2026-09-30）。数字与公司 **2026-10-15** 已发布的 3Q2026 业绩稿一致（GAAP 净营收约 **$1.91B**、稀释 EPS **$0.69** 等）→ **属已披露业绩的正式 10-Q 归档，非本窗新业绩惊喜**；媒体 Stock Titan/ad-hoc 为 10-Q 跟读。另有金融股抛售软稿。Yahoo 周四锚点 **$72.73（−6.61%）**。→ **记入 holdings_filings=1；不够单独抬 material_new**。

### 选股 / 关注命中（摘要）
5. **【选股】MU** · 本窗 **8-K** Item **5.02/9.01** · 11/05 **16:33 ET**（旁注）。
6. **【选股】META** · 本窗 **8-K** Item **8.01/9.01** · 11/05 **16:58 ET**；另有例行 424B5。
7. **【选股】GOOGL** · 本窗 **8-K** Item **8.01/9.01** · 11/05 **16:10 ET**；另 13F-HR。
8. **【选股】V** · 本窗 **10-K** · 11/05 **16:07 ET**。
9. **【选股】VST** · 本窗 **8-K** Item **2.02/9.01** · 11/06 **07:01 ET**。
10. **【选股】NEE** · 本窗 **8-K** Item **8.01/9.01** · 11/05 **16:58 ET**；另 425。
11. **【选股】XEL** · 本窗 **8-K** Item **2.03/3.02/9.01** · 11/05 **16:24 ET**。
12. **【选股】SMR** · 本窗 **8-K** Item **2.02/9.01** · 11/05 **16:29 ET**；**10-Q** · 11/05 **17:11 ET**。
13. **【选股】OKLO** · 本窗 **10-Q** · 11/06 **07:32 ET**。
14. **【选股】SIG / ZION / WPM** · SIG **8-K** 5.02；ZION **10-Q**；WPM **6-K×2**。
15. **【选股】NVDA / AMD / MU / SNDK / AMAT / CRWV / NBIS / TSLA 等** · 周四深跌后周五盘前媒体谈反弹（Yahoo 周四锚点示例：NVDA −9.26%、AMD −17.26%、MU −17.46%、SNDK −22.26%、TSLA −10.77%）；属板块价量，不抬持仓 material。
16. **【选股】JPM** · 本窗大量例行 **424B2 / FWP** → 过滤。
17. **【关注】NOK** · 见持仓条。

### SEC EDGAR（11/05 14:41 ET – 11/06 约 08:45 ET，67/67 读取成功，命中 72；时间取 submissions acceptance→EST）
- **持仓：IBKR 10-Q ×1（11/05 16:01 ET）；INTC / NOK / SPCX 本窗 0**
- **MU** **8-K** · 11/05 16:33 ET
- **META** **8-K** · 11/05 16:58 ET
- **GOOGL** **8-K** · 11/05 16:10 ET
- **V** **10-K** · 11/05 16:07 ET
- **VST** **8-K** · 11/06 07:01 ET
- **NEE** **8-K** · 11/05 16:58 ET
- **XEL** **8-K** · 11/05 16:24 ET
- **SMR** **8-K** + **10-Q** · 11/05 16:29 / 17:11 ET
- **OKLO** **10-Q** · 11/06 07:32 ET
- **SIG** **8-K** · 11/05 17:01 ET；**ZION** **10-Q** · 11/05 15:00 ET；**WPM** **6-K×2**
- 例行：**JPM 424B2×23 + FWP×11**、Form **4** 多份、**144/425/13F-HR/SUPPL** 等
- **SPCX Qualcomm 协议与 $40B GPU 融资本窗均无新 8-K**；**INTC Classiq 无本窗新 8-K**（条款已在前窗 10-Q）

## 3. 盘中突发提示

- 仍为**盘前**（约 08:4x ET）：**十月非农大幅超预期**为开盘前主导宏观；期货分化（纳指期货偏强、道指期货偏弱）。
- **SPCX / INTC / NOK**：续闻与价量 **alone 不够抬 material_new**。
- **IBKR**：正式 **10-Q** 归档（数字已于 10/15 业绩稿披露）→ **不够单独抬 material_new**。
- **双机离线**：持仓为 10/10 快照；若已有成交，持仓段可能过时；Finnhub 本轮缺失；**OBS-036：本档为盘前几乎卡点，勿记 no_premarket_2026-11-06 / 勿改写成盘中第一档 / 勿改 cron**。

---
来源：SEC EDGAR（submissions acceptance→EST）、CNBC RSS/原文（jobs-report-october-2026）、BLS 十月就业报告媒体口径、Reuters/AP/Yahoo/Google News、IBKR 2026-10-15 业绩稿与 11/05 10-Q、Intel Classiq 前窗披露、区间日报 reports/2026-11-06/intraday-range.md、盘中第六档 reports/2026-11-05/intraday-news.md、11/05 盘前 reports/2026-11-05/premarket-news.md。Finnhub 本轮不可用。只读，不下单，不含买卖建议。
