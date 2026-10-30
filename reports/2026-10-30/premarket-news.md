# 盘前新闻 · 2026-10-30（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-10-29 15:41 ET – 2026-10-30 约 09:31 ET**（港时 10/30 03:41 – 约 21:31 HKT；SUG-021 美东 08:35 档，本档队列延迟至约 **09:31 ET / 21:31 HKT** 触发，晚约 **56 分钟**，与 OBS-036 同类；**勿改 cron**；**周五，美股已于 09:30 ET 开盘**约 1 分钟；中间含 10/30 05:14 HKT 收盘后区间档，已短推 INTC AH）
行情状态：本报告**主体不取价**（文中价位、涨跌幅均为所引媒体报道或 Yahoo Finance 公开盘中页口径，**非** Gateway 持仓估值）。
上次运行：`intraday_news` = 2026-10-29T19:41:13Z ≈ 10/29 **15:41 ET**（第七档，**本窗起点**）；`intraday_range` = 2026-10-30 05:14 HKT 收盘后区间（ok_degraded，基于 10/29 周四收盘，已短推 INTC AH）；`premarket_news` = 2026-10-28T13:38:13Z（周三盘前；**10/29 盘前漏跑**）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`）→ Finnhub 钥匙串不可达；Mac mini ✅ **在线**（`072d4fa3-…`）：引擎 **8787 HMAC 可读**（status / positions / watchlist 均可达），但 Gateway **disconnected**（connectivity_state=disconnected），`GET /assistant/v1/positions` → **[]**（父代理 ~21:32 HKT 核实）
- Finnhub ❌（MacBook 离线；本轮 **跳过** company-news / general；calls=0）
- SEC EDGAR ✅（盒子，submissions 粗筛；时间按 acceptance→ET）：自 10/29 **15:41 ET** 至约 10/30 **09:31 ET**，**67/67 读取成功**，miss 0；命中 **66**；非例行/值得单列含 **INTC 8-K+10-Q**（AH 财报已区间短推）、**AMZN 8-K+10-Q**、**SNDK 8-K**、**CVX/XOM/D 8-K**、**META 8-K**、**MPC 8-K**、**CCJ 6-K** 等；持仓另有 **IBKR Form 4**（例行内部人）、**INTC IRANNOTICE**
- 公开 RSS ✅：CNBC Top（29）/ Economy（1）/ Markets（6）/ Tech（16）；Fed press_all **本窗 1**（Scotia 批准，非 monetary）；Fed Monetary **0**
- 补充 ✅：Yahoo Finance chart 公开价（持仓+部分选股/指数/油价，开盘后约 09:35–09:36 ET 取样）；Yahoo / Google News RSS；WebSearch（INTC AH 开盘反应、AMZN、纳指、油价、持仓三只）；Exa **未强制**（先验 429）
- 失败 / 降级：Gateway 断 → positions 空；持仓沿用 **2026-10-10 05:07 HKT** 快照（快照后若有成交，股数可能不准）；Finnhub 不可用；面板关注 follow=0（**关注列表暂不可用**；峰哥关注 watch=NOK 引擎 live 可读）；Exa 跳过；OBS-036 队列延迟约 56 分钟（**仍判盘前，非盘中第一档**）

股票池（去重 67）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | Mac mini 8787 HMAC GET /assistant/v1/positions | ⚠️ Gateway disconnected → positions=[]；沿用 10/10 05:07 HKT 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | GitHub main `restart/engine/config/stock_picks.json`（本档现拉 64） | ✅ 64 | NVDA AMD TSM AMAT MU SNDK LITE DELL NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST COP MPC ZION WAL LLY NEM AEM B AU GFI KGC WPM FNV RGLD SIG SII CEG VST TLN NRG NEE ETR BEP D AEP SO DUK XEL PCG AES OKLO SMR CCJ GEV BE |
| 关注·面板 | 引擎 watchlist follow / watchlist_panel.json | 空（follow=0）·**关注列表暂不可用** | — |
| 关注·峰哥 | 引擎 `/assistant/v1/watchlist` live | ✅ NOK | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **周五开盘科技承压**：Yahoo chart 约 09:35 ET 取样 — 道指约 **52,209（约 −0.26%）**、标普约 **7,620（约 −1.3%）**、纳指约 **25,527（约 −2.51%）**。盘前 Reuters / Sharecast：道指期货近平/略弱，标普期货约 **−1.1%**、纳指期货约 **−2.6%**，主因 Amazon / Intel 财报后 AI 开支与回报时点担忧（媒体口径）。
2. **AI 开支叙事续压科技**：CNBC：Amazon 盘前约 **−7%**（Q3 营收/EPS miss；维持 2026 资本开支约 **$220B**；连续两季负自由现金流）；Alphabet 周四 RTH 约 **−13%** 叙事仍在；芯片链开盘偏弱（Yahoo 约 NVDA **−3.6%**、AMD **−10%**、MU **−5%**）。
3. **油价偏强**：Yahoo 期货约 WTI **$103.93（约 +1.9%）**、Brent **$113.02（约 +2.0%）**；媒体见 Hormuz / Houthi 供应担忧标题（WSJ / Reuters 等）。
4. **利率 / Fed**：本周 FOMC **已结束**（声明与记者会在窗外）；本窗 Fed Monetary **0**；press_all 仅 Scotia 银行申请批准（例行）。GDP / 通胀 **10/29 第一档已短推 → 续，不抬 major_macro**。
5. **加密**：CNBC 报 Binance 遭窃约 **$6.3B**（标题口径）→ 偏加密板块，**不按股票系统性硬冲击抬 major_macro**。
6. **周四收盘回顾（区间日报）**：IBKR **$81.77（−2.12%）**、INTC **$92.07（−3.62%）**、NOK **$9.31（+0.98%）**、SPCX **$143.89（−0.92%）**（Yahoo；仓位风险参考合计约 **$7,500**）。
7. **日历**：本档为周五盘前（延迟触发时已开盘约 1 分钟）；今日尚无盘中新闻档。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续：Q3 AH 财报**（区间档 05:14 HKT 已 **material_new 并短推**）。公司稿 / 8-K Item **2.02/9.01** · 10/29 **16:08 ET** · AccNo `0000050863-26-000188`：Q3 营收约 **$16.5B** / nGAAP EPS 约 **$0.52** beat；Q4 指引营收约 **$15–16B** / EPS 约 **$0.25** miss；以色列工厂影响与现金消耗/PC 疲软叙事（CNBC / Reuters）；另有 **10-Q** · 10/29 **18:50 ET** · `…000191`、**IRANNOTICE** · 10/29 **19:01 ET** · `…000193`（附随申报）。本窗增量主要为开盘/盘前价格反应与分析师调降复述（Yahoo / Seeking Alpha：盘前约 **−25%**；Yahoo 开盘后取样约 **$65.27（约 −29%）** vs 周四收 $92.07）→ **价量 alone / 媒体复述 AH 不够抬 material_new**，标「续」。Classiq 并购、Intel×Oracle 软稿亦标续（无新官方金额/监管硬进展）。
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续：Apollo ~$40B GPU 租赁 / 解禁 / Starlink Mobile**。本窗增量偏软：Barron's / Yahoo 等「科技财报拖累 SpaceX」情绪稿；CNBC 分析师名单含 SpaceX；无新 Apollo 条款硬变更、无新 EDGAR。Yahoo 约 **$137.72（约 −4.3%）** vs 周四收 $143.89。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **续：LTTS 五年印度 R&D/ODC + AI-RAN**；**除息日 10/27（已过）**。本窗无新公司级硬申报/重大合作变更；Kalkine 等 AI 需求分析属软续；BofA Starlink 地面 RAN 开支惠及 Nokia 叙事前档已记。Yahoo 约 **$8.59（约 −7.6%）** vs 周四收约 $9.31（开盘科技/风险偏好拖累口径）。本窗 **无新 EDGAR 6-K**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· 本窗 **Form 4** · 10/29 **16:01 ET** · AccNo `0001381197-26-000156`（内部人交易，例行；媒体报董事售股约 **$2M** 口径）→ **不算 material_new**。无新公司级 8-K/业绩硬申报。Yahoo 约 **$77.22（约 −5.6%）** vs 周四收 $81.77。

### 选股 / 关注命中（摘要）
5. **【选股】AMZN** · 本窗 **8-K** Item **2.02/9.01** · 10/29 **16:05 ET** + **10-Q** · 10/29 **18:20 ET**：Q3 miss；AWS 约 **+39%**；维持 2026 capex 约 **$220B**；负 FCF 叙事（CNBC）。Yahoo 约 **$233.84（约 −4.1%）**。
6. **【选股】SNDK** · 本窗 **8-K** Item **2.02/8.01/9.01** · 10/29 **16:13 ET**：财年 Q1 beat + 上修展望 + **8-for-1** 拆股（媒体）；开盘仍偏弱（Yahoo 约 **−8%**）。
7. **【选股】XOM / CVX** · 本窗 **8-K** · 10/30 约 **06:16–06:32 ET**（Item 2.02 等）：炼油利润抬升、业绩 beat（CNBC / Yahoo）；Yahoo 约 XOM **+2.2%**、CVX **+1.5%**。
8. **【选股】D** · 本窗 **8-K** Item **2.02/9.01** · 10/30 **07:31 ET** · AccNo `0001193125-26-439883`（业绩口径，待公司稿细读）。
9. **【选股】META** · 本窗 **8-K** Item **1.01/3.03/5.03/9.01** · 10/29 **17:08 ET**（融资/治理相关条目口径）；Yahoo 约 **−2%**。
10. **【选股】MPC** · 本窗 **8-K** Item **5.02/8.01/9.01** · 10/29 **16:59 ET**。
11. **【选股】CCJ** · 本窗 **6-K** · 10/30 **06:57 ET**。
12. **【选股】NVDA / AMD / MU / DELL / AMAT** · 开盘芯片/服务器偏弱：Yahoo 约 NVDA **−3.6%**、AMD **−10%**、MU **−5%**、AMAT **−4.9%**；媒体报 DELL 盘前大幅低开（Intel PC 疲软外溢）。
13. **【选股】GOOGL / MSFT** · Alphabet 周四大跌叙事续；MSFT 相对抗跌但仍弱（Yahoo 约 MSFT **−2%**、GOOGL **−0.9%**）。
14. **【选股】JPM** · 本窗大量例行 **424B2 ×39 + FWP ×6**（过滤，不单列）。
15. **【选股】AAPL / BRK.B / NFLX** · 本窗 Form **4**（例行内部人）。
16. **【关注】NOK** · 见持仓条。

### SEC EDGAR（10/29 15:41 ET – 10/30 约 09:31 ET，67/67 读取成功，命中 66；时间取 submissions acceptance→ET）
- **INTC** **8-K** Item **2.02/9.01** · 10/29 16:08 ET · AccNo `0000050863-26-000188`（Q3 业绩；区间已短推）；（**10-Q** · 10/29 18:50 ET · `…000191`；**IRANNOTICE** · 10/29 19:01 ET · `…000193`）
- **AMZN** **8-K** Item **2.02/9.01** · 10/29 16:05 ET · `0001018724-26-000038`；**10-Q** · 10/29 18:20 ET · `…000040`
- **SNDK** **8-K** Item **2.02/8.01/9.01** · 10/29 16:13 ET · `0001628280-26-068243`
- **CVX** **8-K** Item **2.02/9.01** · 10/30 06:16 ET · `0000093410-26-000196`
- **XOM** **8-K** Item **2.02/7.01** · 10/30 06:32 ET · `0002115436-26-000018`
- **D** **8-K** Item **2.02/9.01** · 10/30 07:31 ET · `0001193125-26-439883`
- **META** **8-K** Item **1.01/3.03/5.03/9.01** · 10/29 17:08 ET · `0001193125-26-438017`
- **MPC** **8-K** Item **5.02/8.01/9.01** · 10/29 16:59 ET · `0001510295-26-000063`
- **CCJ** **6-K** · 10/30 06:57 ET · `0001193125-26-439858`
- **IBKR** Form **4** · 10/29 16:01 ET · `0001381197-26-000156`（例行）
- 例行：**424B2 ×39**（多为 JPM）、**FWP ×6**、Form **4 ×4**（含 IBKR/AAPL/BRK.B/NFLX）、**144 ×2**、CERT / 8-A12B / DEFA14A 各 1
- **持仓：NOK / SPCX 本窗无新申报**；INTC 申报为 AH 财报附随（已短推）；IBKR 仅 Form 4

## 3. 盘中突发提示

- **INTC**：AH 财报为**续**（区间已短推）；开盘大幅低开（Yahoo 约 −29%）属价格反应，**价量 alone 不够抬 material_new**；留意分析师目标价下调与芯片链外溢。
- **SPCX / NOK / IBKR**：本窗无新公司硬申报（IBKR 仅例行 Form 4）；开盘随科技/风险偏好偏弱（Yahoo）。
- 宏观：纳指开盘约 −2.5%（Yahoo）；油价偏强；Binance 黑客案偏加密；GDP/通胀续。
- **Gateway/引擎 positions 仍空**：持仓为 10/10 快照；若已有成交，持仓段可能过时。
- Finnhub 本轮缺失（MacBook 离线），公司新闻以 EDGAR + 公开 RSS/Web 为主；Exa 未强制；**OBS-036：本档为盘前延迟，勿记 no_premarket_2026-10-30 / 勿改写成盘中第一档**。

---
来源：SEC EDGAR（submissions acceptance→ET）、Intel/Amazon 等公司 8-K 稿、CNBC RSS、Reuters/Yahoo/Sharecast/Seeking Alpha/Barron's、Yahoo Finance chart、区间日报 reports/2026-10-30/intraday-range.md、周四盘中第七档 reports/2026-10-29/intraday-news.md。Finnhub 本轮不可用；Exa 跳过。只读，不下单，不含买卖建议。

## 推送判定
- `material_new_holding_event` = **false**（INTC AH / Classiq / Apollo / LTTS / NOK除息 / Intel×Oracle 均为续；IBKR Form 4 例行；开盘价量 alone 不够）
- `major_macro` = **false**（GDP/通胀续；AMZN/纳指为财报后市场反应；Binance 偏加密；油价偏强非突发政策硬冲击）
- `should_push_user` = **false** → **SILENT**
