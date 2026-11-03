# 盘前新闻 · 2026-11-03（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-11-02 约 14:42 ET – 2026-11-03 约 08:33 ET**（港时 11/03 约 03:42 – **21:33 HKT**；SUG-021 美东 **08:35** 档，本档触发约 **08:33 ET / 21:33 HKT**，**几乎卡点**（约早 2 分钟），与 OBS-036 同类；**勿改 cron**；**周二盘前**，距 09:30 ET 开盘约 57 分钟；**美东已入冬令时 EST=UTC−5**（2026-11-01 起）；中间含 11/03 05:14 HKT 收盘后区间档，**SILENT**；**10/31（周五）与 11/02（周一）盘前漏跑**，`last_attempt_premarket` 此前停在 10/30）
行情状态：本报告**主体不取价**（文中价位、涨跌幅均为所引媒体报道或 Yahoo Finance 公开页/期货口径，**非** Gateway 持仓估值）。持仓四只 Yahoo chart 取样多为**周一 RTH 收盘锚点**（盘前 preMarket 字段空），盘前相对变动以媒体/期货报道为准。
上次运行：`intraday_news` = 2026-11-02T19:42:33Z ≈ 11/02 **约 14:42 ET**（第七档，**本窗起点**，SILENT）；`intraday_range` = 2026-11-03 05:14 HKT 收盘后区间（ok_degraded，基于 11/02 周一收盘，SILENT）；`premarket_news` = 2026-10-30T13:31:25Z（**10/31 与 11/02 盘前漏跑**）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`）→ Finnhub 钥匙串不可达；Mac mini ❌ **离线**（`072d4fa3-…`）→ HMAC/Gateway **不可达**（父代理 ~21:33 HKT 核实；**不要硬连**）
- Finnhub ❌（MacBook 离线；本轮 **跳过** company-news / general；calls=0）
- SEC EDGAR ✅（盒子，submissions 粗筛；acceptance→**EST −5h**）：自 11/02 **14:42 ET** 至约 11/03 **08:40 ET**，**67/67 读取成功**，miss 0；命中 **86**；非例行/值得单列含 **AAPL 8-K+10-K**、**MPC/TLN/XEL 8-K**、**LITE 425×10**、**META DEF/DEFA14C** 等；持仓仅 **INTC Form 4**（RSU 归属/代扣，例行）
- 公开 RSS ✅：CNBC Top（29）/ Economy（1）/ Markets（2）/ Tech（14）；Fed press_all **本窗 0**；Fed Monetary **0**
- 补充 ✅：Yahoo Finance chart / 期货公开价（持仓+部分选股/指数/油价；盘前期货取样）；Yahoo / Google News RSS；WebSearch（盘前期货、AAPL AH、INTC 续、SPCX Boost/Shotwell、油价/伊朗、中期选举）；Exa **未强制**（先验 429）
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

1. **周二盘前期货分化**：媒体 / Yahoo 期货口径 — 道指期货约 **−0.4%～−0.8%**、标普期货近平/略弱（约 **−0.05%～−0.2%**）、纳指期货约 **+0.1%～+0.5%**（Reuters / TipRanks / Yahoo 盘前综述；Yahoo chart 取样 YM≈51,855、ES≈7,575、NQ≈28,283，相对昨收涨跌幅随取样时刻波动）。主题：中期选举日、Apple / Palantir 财报后盘前承压、AMD 盘后待报。
2. **科技财报余波（选股为主）**：**【选股】AAPL** 本窗 **8-K** Item **2.02/9.01** · 11/02 **16:30 ET** + **10-K** · 11/03 **08:05 ET**；媒体报营收/EPS beat，但假日季毛利率展望偏弱、存储成本压力 → 盘前约 **−4%～−4.5%**（Reuters / Benzinga）。Palantir 业绩 beat 后盘前约 **−6%**（媒体；非股票池核心标的，作盘前情绪）。周一纳指已确认相对高点回撤超 10% 进入修正叙事（Reuters）→ **市场反应 / 日历 alone 不够抬 major_macro**。
3. **油价 / 伊朗同主题续**：CNBC / WSJ / AP：油价自周一急跌后反弹；报道美方对伊朗 **Qeshm Island** 打击及霍尔木兹航运相关表述；同时特朗普称伊朗希望尽快和解、伊朗总统谈授权谈判。Yahoo 取样 WTI 约 **$96.8–$98**、Brent 约 **$104–$107**（随时刻）。→ **油价/伊朗外交同主题续**，不抬 major_macro。
4. **利率 / Fed**：本窗 Fed Monetary **0**、press_all **0**；FOMC 10/28、GDP/通胀 10/29 已短推 → **续，不抬 major_macro**。媒体见 Warsh / 暂停加息讨论属软叙事。
5. **中期选举日历**：CNBC 等见「若民主党横扫或冲击股市」标题；**选举日 alone 不够**抬 major_macro（结果尚未落地为本窗硬冲击）。
6. **周一收盘回顾（区间日报）**：IBKR **$74.83（−2.69%）**、INTC **$59.97（−8.80%）**、NOK **$8.30（−3.10%）**、SPCX **$136.37（+1.22%）**（Yahoo；仓位风险参考合计约 **$8,474**；ATR% IBKR 4.26 / INTC 11.52 / NOK 6.22 / SPCX 5.51）。
7. **日历**：本档为**周二盘前**（触发时仍盘前）；**今日尚无盘中新闻档**；**10/31+11/02 盘前漏跑**已记。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续：Q3 AH 财报**（10/30 区间已 **material_new 并短推**）。周一 RTH 收约 **$59.97（−8.80%）**；分析师目标价下调 / 「10 月最差月」等媒体复述（CNBC / Yahoo / Motley Fool）→ **价量 alone / 媒体复述不够抬 material_new**。本窗 EDGAR：**Form 4** · 11/02 **18:51 ET** · AccNo `0000050863-26-000194`（Chandrasekaran RSU 归属 + 税务代扣 Code F，约 10/30 交易日；**例行，不算 material_new**）。无新 8-K/指引修正/监管硬批准。Social Buzz 等「盘前或涨」属软情绪。
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续：Boost Mobile / Starlink Mobile 媒体洽谈 + Shotwell Trump Account**。本窗增量仍为媒体：WaPo/Reuters 谈 EchoStar Boost 收购或网络接入；Barron's / Light Reading 称 MVNO 变更控制条款或使「走捷径」难成立；CNBC（11/02）Shotwell 捐赠 SPCX 股至 Trump Accounts（12 月发放口径）。**无新 EDGAR 成交/8-K** → **不抬 material_new**。Yahoo 锚点仍约 **$136.37（周一 +1.22%）**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **软续**。本窗 Yahoo RSS 持仓头条稀少；Google News 无公司级硬事件；**无新 EDGAR 6-K/8-K**。除息/LTTS 等前档已记 → 续。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **软续**。Yahoo/AOL 等「CME vs IBKR / Robinhood vs IBKR」比较稿；十月经纪指标前档已记。本窗 **无新公司级 8-K/业绩硬申报**；无持仓 EDGAR。Yahoo 锚点 **$74.83（周一 −2.69%）**。

### 选股 / 关注命中（摘要）
5. **【选股】AAPL** · 本窗 **8-K** Item **2.02/9.01** · 11/02 16:30 ET · `0000320193-26-000024`；**10-K** · 11/03 08:05 ET · `0000320193-26-000026`。AH/盘前因毛利率展望与存储成本承压（媒体约 −4%+）。
6. **【选股】MPC** · 本窗 **8-K** Item **2.02/9.01** · 11/03 08:07 ET · `0001510295-26-000069`；媒体报 Q3 beat，并见炼厂/资产剥离与 CVR 洽购叙事（Yahoo / WSJ 口径）。
7. **【选股】TLN** · 本窗 **8-K** Item **2.02/9.01** · 11/03 08:08 ET · `0001622536-26-000084`（业绩相关条目）。
8. **【选股】XEL** · 本窗 **8-K** Item **8.01/9.01** · 11/03 08:10 ET · `0001193125-26-444394`。
9. **【选股】LITE** · 本窗 **425 ×10** · 11/02 约 16:51–17:12 ET（与 Marvell 交易相关宣传文件口径；媒体见 MRVL 目标价下调 / LITE 交易叙事）。
10. **【选股】META** · 本窗 **DEF 14C / DEFA14C** · 11/02 约 16:54–16:56 ET（信息声明相关；另有 Form 144）。
11. **【选股】AMD / NVDA / MU / SNDK** · 盘前芯片分化：媒体称部分存储/芯片盘前反弹；AMD 待盘后财报；NVDA 媒体见盘前试探反弹。Yahoo 日K锚点仍为周一收（AMD −7.5% 等）。
12. **【选股】JPM** · 本窗大量例行 **424B2**（约 45 笔量级，另有 FWP/424B3/424B5）→ 过滤，不单列。
13. **【选股】OKLO / TSM / V / TSLA 等** · Form **4** / **144** / **DEFA14A**（例行内部人/代理材料）。
14. **【关注】NOK** · 见持仓条。

### SEC EDGAR（11/02 14:42 ET – 11/03 约 08:40 ET，67/67 读取成功，命中 86；时间取 submissions acceptance→EST）
- **INTC** Form **4** · 11/02 18:51 ET · AccNo `0000050863-26-000194`（RSU/代扣例行）
- **AAPL** **8-K** Item **2.02/9.01** · 11/02 16:30 ET · `0000320193-26-000024`；**10-K** · 11/03 08:05 ET · `0000320193-26-000026`
- **MPC** **8-K** Item **2.02/9.01** · 11/03 08:07 ET · `0001510295-26-000069`
- **TLN** **8-K** Item **2.02/9.01** · 11/03 08:08 ET · `0001622536-26-000084`
- **XEL** **8-K** Item **8.01/9.01** · 11/03 08:10 ET · `0001193125-26-444394`
- **LITE** **425 ×10** · 11/02 16:51–17:12 ET
- **META** **DEF 14C / DEFA14C** · 11/02 16:54–16:56 ET
- 例行：**424B2 ×45**（多为 JPM）、**FWP ×6**、**144 ×10**、Form **4 ×5**（含 INTC/OKLO/TSM/V）、**424B3/424B5/DEFA14A** 各有
- **持仓：NOK / SPCX / IBKR 本窗无新申报**；INTC 仅例行 Form 4

## 3. 盘中突发提示

- 仍为**盘前**（约 08:33 ET）：期货分化；AAPL/PLTR 盘前偏弱；油价反弹属伊朗同主题续。
- **INTC**：AH 财报为**续**；Form 4 例行；盘前价量/媒体复述 **alone 不够抬 material_new**。
- **SPCX**：Boost/Shotwell 媒体续，**无 EDGAR 成交** → 不抬 material。
- **NOK / IBKR**：软续，无新硬申报。
- **双机离线**：持仓为 10/10 快照；若已有成交，持仓段可能过时；Finnhub 本轮缺失；Exa 未强制；**OBS-036：本档为盘前几乎卡点，勿记 no_premarket_2026-11-03 / 勿改写成盘中第一档 / 勿改 cron**；并注明 **10/31+11/02 盘前漏跑**。

---
来源：SEC EDGAR（submissions acceptance→EST）、CNBC RSS、Reuters/AP/WSJ/Benzinga/TipRanks/Yahoo/Barron's/Light Reading/CNBC Shotwell、Yahoo Finance chart/期货、区间日报 reports/2026-11-03/intraday-range.md、周一盘中第七档 reports/2026-11-02/intraday-news.md。Finnhub 本轮不可用；Exa 跳过。只读，不下单，不含买卖建议。

## 推送判定
- `material_new_holding_event` = **false**（INTC AH / Form 4 例行 / 价量续；SPCX Boost·Shotwell 媒体续无成交；NOK/IBKR 软续）
- `major_macro` = **false**（期货分化与 AAPL 盘前为财报后市场反应；油价/伊朗同主题续；中期选举日历 alone 不够；GDP/通胀/FOMC 续）
- `should_push_user` = **false** → **SILENT**
