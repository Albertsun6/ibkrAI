# 盘前新闻 · 2026-11-05（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-11-04 约 14:41 ET – 2026-11-05 约 08:37 ET**（港时 11/05 约 03:41 – **21:37 HKT**；SUG-021 美东 **08:35** 档，本档触发约 **08:37 ET / 21:37 HKT**，**几乎卡点**（约晚 2 分钟），与 OBS-036 同类；**勿改 cron**；**周四盘前**，距 09:30 ET 开盘约 53 分钟；**美东冬令时 EST=UTC−5**（2026-11-01 起）；中间含 11/05 05:00 HKT 收盘后区间档，**SILENT**；本档为 **11/05 首次盘前**，`last_attempt_premarket_news` 此前为 11/04）
行情状态：本报告**主体不取价**（文中价位、涨跌幅均为所引媒体报道或 Yahoo Finance 公开页/期货口径，**非** Gateway 持仓估值）。持仓四只 Yahoo chart 取样多为**周三 RTH 收盘锚点**（盘前 preMarket 字段未统一刷新），盘前相对变动以媒体/Reuters 等公开盘前口径为准。
上次运行：`intraday_news` = 2026-11-04T19:41:34Z ≈ 11/04 **约 14:41 ET**（第六档，**本窗起点**，SILENT）；`intraday_range` = 2026-11-05 05:11 HKT 收盘后区间（ok_degraded，基于 11/04 周三收盘，SILENT）；`premarket_news` = 2026-11-04T13:33:53Z（11/04 盘前，**PUSH**：SPCX–Qualcomm + 民主党翻控众参）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`）→ Finnhub 钥匙串不可达；Mac mini ❌ **离线**（`072d4fa3-…`）→ HMAC/Gateway **不可达**（ListMachines 核实；**不要硬连**）
- Finnhub ❌（双机离线；本轮 **跳过** company-news / general；calls=0）
- SEC EDGAR ✅（盒子，submissions 粗筛；acceptance→**EST −5h**）：自 11/04 **14:41 ET** 至约 11/05 **08:40 ET**，**67/67 读取成功**，miss 0；命中 **84**；非例行/值得单列含 **COP 8-K+10-Q**、**RGLD 8-K+10-Q**、**DUK/SO 8-K**、**VST 8-K**、**MSFT 8-K**、**AU/CCJ 6-K** 等；**持仓 filings=0**
- 公开 RSS ✅：CNBC Top（29）/ Economy（4）/ Markets（8）/ Tech（12）；Fed press_all **本窗 0**；Fed Monetary **0**
- 补充 ✅：Yahoo Finance chart / 期货公开价；Yahoo / Google News RSS；WebSearch（盘前期货、芯片/QCOM、SPCX Qualcomm 续、Goldman/Apollo $40B 二次营销、NOK Hotwire、INTC/IBKR 软稿）；Qualcomm/SpaceX 原文与 IR 核验（10/26 $40B 为旧闻）
- 失败 / 降级：双机离线 → 无 live positions / 无 Finnhub；持仓沿用 **2026-10-10 05:07 HKT** 快照（快照后若有成交，股数可能不准）；**关注列表暂不可用**（面板；watch=NOK 沿用并入宇宙）；OBS-036 几乎卡点约 +2 分钟（**仍判盘前，非盘中第一档**）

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

1. **中期选举结果叙事续（不另抬）**：CNBC / Reuters / Bloomberg — 民主党翻控众参后的「次日」消化：数据中心地方票选/监管顾虑、AI 基建放缓叙事延续；周三大涨后周四盘前分化。→ **已于 11/04 盘前抬 major_macro 并 PUSH → 本档标续，不另抬**。
2. **盘前期货分化（价量 alone）**：Yahoo chart 取样约 **YM +0.65%**、**ES +0.13%**、**NQ −0.74%**；Reuters ~07:04 ET 口径道指 E-mini 约 **+330 点 / +0.62%**、标普约 **+0.2%**、纳指约 **−0.5%**。芯片/数据中心承压、大盘轮动。→ **混合开盘预期 alone 不够抬 major_macro**。
3. **【选股相关】Qualcomm 财报偏弱拖累芯片（非持仓）**：CNBC/Reuters — QCOM 盘前约 **−9%～−10%**（智能手机芯片销售不及预期、Apple 相关收入承压）；拖累 NVDA/INTC/Marvell 等。→ **板块冲击**，QCOM 不在股票池持仓；**alone 不够抬 major_macro**（记入公司/板块背景）。
4. **油价 / 伊朗同主题续**：周三急跌后本窗偏反弹（Yahoo 取样约 **CL +1.79% / $89.7**、**BZ +2.67% / $97.2**）；媒体谈选举后中东和谈预期与供应扰动并存。→ **同主题续**，不另抬。
5. **利率 / Fed**：本窗 Fed Monetary **0**、press_all **0**；BoE 加息属海外；ADP/ISM 多为前窗或软复述。→ **不抬**。
6. **周三收盘回顾（区间日报）**：IBKR **$77.88（+0.54%）**、INTC **$58.27（−3.77%）**、NOK **$8.25/~$8.26（约 −2.6%～−2.7%）**、SPCX **$135.92（−3.81%）**（Yahoo；仓位风险参考合计约 **$8,031**；ATR% IBKR ~4.0 / INTC ~11.0 / NOK ~6.0 / SPCX ~5.5）。
7. **日历**：本档为**周四盘前**（触发时仍盘前）；**今日尚无盘中新闻档**。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续：Qualcomm Dragonwing / Starlink Mobile 多年期地面 5G 基建协议**（11/04 盘前约 08:30 ET 已 **material_new 并 PUSH**）。本窗为二次转载与技术细节复述（CNBC/Yahoo/Qualcomm 声明口径；部署约 2027、数万站、财务未披露）。**本窗无对应 EDGAR 8-K**。另：**Goldman/Apollo 就约 $40B GPU 融资向投资者分销/寻求买家**（Bloomberg/Reuters 约 11/04 **16:26 ET**）——该融资公司 IR **2026-10-26** 已公告 binding commitment，属**旧闻二次营销**，非新承诺金额。盘前价量：周三收约 **$135.92（−3.81%）**；媒体谈选举/Musk 政治押注与 AI 叙事续。→ **Qualcomm / $40B / 价量均标续，不抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续：Q3 AH 财报与指引压力**（10/30 区间已 material_new 并短推）。本窗：芯片板块跟跌，Reuters 盘前约 **−2%**；Yahoo 盘前口径约 **$56.65（约 −2.8%）**（相对周三收 $58.27）。媒体复述 CEO Lip-Bu Tan 约 **$9.7M** 增持、PC/供应/毛利叙事。本窗 **无新 INTC EDGAR 8-K/指引修正**。→ **价量 / 软稿 alone 不够抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **软续**：Moody’s Baa3 / Global Network Traffic Report 为前窗续；本窗增量媒体：Hotwire Communications 选用 **7750 Service Router**（北卡 AI-ready 网络，运营预期 2027 初；TelecomLead/ad-hoc 11/05 报道，公告口径约 11/03）——**未披露合同金额**，属客户订单软信号。**无新 EDGAR 6-K/8-K**。Yahoo 周三锚点约 **$8.26（−2.59%）**。→ **不抬 material_new**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **软续**：X Cashtags 整合、Connector 1.2.1 / Autonomous Trading 产品稿（公司说明多标 10 月底更新）；机构 13F 例行持仓变动媒体。本窗 **无新公司级 8-K/业绩硬申报**；Yahoo 周三锚点 **$77.88（+0.54%）**。→ **不抬 material_new**。

### 选股 / 关注命中（摘要）
5. **【选股】COP** · 本窗 **8-K** Item **2.02/9.01** · 11/05 **07:13 ET** · `0001163165-26-000043`；**10-Q** · 11/05 **07:24 ET** · `0001163165-26-000045`（业绩/季报口径）。
6. **【选股】RGLD** · 本窗 **8-K** Item **2.02/9.01** · 11/04 **16:47 ET**；**10-Q** · 11/04 **18:25 ET**。
7. **【选股】DUK** · 本窗 **8-K** Item **2.02/9.01** · 11/04 **17:56 ET**。
8. **【选股】SO** · 本窗 **10-Q** · 11/04 **17:38 ET**；**8-K** Item **2.02** · 11/05 **08:09 ET**。
9. **【选股】VST** · 本窗 **8-K** Items **2.01/2.03/3.02/7.01/9.01** · 11/05 **06:02 ET** · `0001140361-26-042013`。
10. **【选股】MSFT** · 本窗 **8-K** · 11/04 **16:01 ET**（8.01/9.01）与 11/05 **06:01 ET**（5.02）。
11. **【选股】MRK** · 本窗 **10-Q** · 11/04 **16:14 ET**。
12. **【选股】AU / CCJ** · 本窗 **6-K** 多份（AU 11/05 约 06:02–06:05 ET；CCJ 11/04 17:29 ET）。
13. **【选股】NVDA / MU / SNDK / CRWV / NBIS / GEV / AMAT 等** · 盘前随芯片/数据中心叙事偏弱（Yahoo 取样示例：MU 约 −7%、SNDK 约 −8%、CRWV 约 −10%、GEV 约 −9%）；属板块价量，无本窗持仓级新硬事件要求。
14. **【选股】AAPL / MSFT / AMZN / GOOGL / META** · 周三大涨后盘前分化；「慢建数据中心利好 hyperscaler」媒体叙事。
15. **【选股】JPM** · 本窗大量例行 **424B2**（约 29 量级口径，另有 FWP 等）→ 过滤，不单列。
16. **【关注】NOK** · 见持仓条。

### SEC EDGAR（11/04 14:41 ET – 11/05 约 08:40 ET，67/67 读取成功，命中 84；时间取 submissions acceptance→EST）
- **持仓：IBKR / INTC / NOK / SPCX 本窗无新申报**
- **COP** **8-K** Item **2.02/9.01** · 11/05 07:13 ET；**10-Q** · 11/05 07:24 ET
- **RGLD** **8-K** Item **2.02/9.01** · 11/04 16:47 ET；**10-Q** · 11/04 18:25 ET
- **DUK** **8-K** Item **2.02/9.01** · 11/04 17:56 ET
- **SO** **10-Q** · 11/04 17:38 ET；**8-K** Item **2.02** · 11/05 08:09 ET
- **VST** **8-K** · 11/05 06:02 ET
- **MSFT** **8-K** ×2 · 11/04 16:01 ET、11/05 06:01 ET
- **MRK** **10-Q** · 11/04 16:14 ET
- **AU / CCJ** **6-K**
- 例行：**424B2 ×29**（多为 JPM）、**FWP ×6**、Form **4 ×27**、**144 ×4**、**424B3/424B5/424B8** 等
- **SPCX Qualcomm 协议与 $40B GPU 融资本窗均无新 8-K**（后者 IR 日期 10/26）

## 3. 盘中突发提示

- 仍为**盘前**（约 08:37 ET）：期货分化（道强纳弱）；芯片/QCOM 拖累；数据中心叙事续。
- **SPCX**：Qualcomm 协议与 $40B 融资二次营销 → **续**；无本窗新硬申报。
- **INTC / NOK / IBKR**：价量与软稿 **alone 不够抬 material_new**。
- **双机离线**：持仓为 10/10 快照；若已有成交，持仓段可能过时；Finnhub 本轮缺失；**OBS-036：本档为盘前几乎卡点，勿记 no_premarket_2026-11-05 / 勿改写成盘中第一档 / 勿改 cron**。

---
来源：SEC EDGAR（submissions acceptance→EST）、CNBC RSS/原文、Reuters/Bloomberg/Yahoo/Investing.com、SpaceX IR（2026-10-26 $40B）、Qualcomm 声明（Dragonwing）、区间日报 reports/2026-11-05/intraday-range.md、盘中第六档 reports/2026-11-04/intraday-news.md、11/04 盘前 reports/2026-11-04/premarket-news.md。Finnhub 本轮不可用。只读，不下单，不含买卖建议。
