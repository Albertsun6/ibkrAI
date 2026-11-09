# 盘中新闻 · 2026-11-09（#134 · 模式：盘中定时 · 部分降级）

接上档盘前：`premarket_news` ≈ **2026-11-06 14:38 – 2026-11-09 约 08:45 ET**；报告 `reports/2026-11-09/premarket-news.md`（commit `25bbe4a`；state tip `27fb3eb`；**SILENT** · SPCX 8-K 5.02 Harrison 无分歧董事离任已记入、不够抬；NVDA 董事会调查记入选股、不升格宏观；十月非农/选举/Qualcomm/$40B/油价与期指价量均已标续）。本档为今日**第一档**盘中（新建 `intraday-news.md`）。

## 盘中 · 2026-11-09 约 09:34 ET（22:34 HKT Mon Nov 9）· 定时 · 盘中新闻 · 第一档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第一档**盘中；slot=`first ~09:34 ET / 22:34 HKT`；触发 UTC `2026-11-09T14:34:40.999Z`；接盘前终点 ≈ **08:45 ET**；**OBS-038 同日第一档盘中旗标**（盘前 **SILENT**；十月非农、民主党翻控众参、SPCX 8-K Harrison、SPCX–Qualcomm、$40B GPU / Anthropic 旧协议 / Baron 营收展望、INTC Classiq / NOK Moody·FMR·AI-RAN / IBKR 10-Q、NVDA 董事会调查、油价/中东谈判 + 期指反弹、选股盘前已列 EDGAR 本档一律标「续」，不把盘前正文当本窗新发现；开盘价量 / NVDA 开盘反应 alone 不够再抬）；OBS-036：相对 :34 档**几乎卡点**（触发 ~14:34:41Z ≈ 09:34 ET），只记**勿改 cron**；本窗条目均重新拉源判定）
时间窗（美东）：**2026-11-09 08:45 – 约 09:34 ET**（港时约 21:45 – 22:34 HKT；公开源过滤至约 09:45 ET；EST UTC−5）
行情状态：RTH 已开约 4 分钟（触发时）；Yahoo chart 取样约 **09:38 ET / 22:38 HKT**（开盘后首刻）。盘前已 SILENT；本窗三大指数开盘上涨、油价续跌、VIX 回落，**NVDA 开盘约 −6.5%**，其他多数科技/芯片分化偏强；持仓四只均收红。

数据源状态：
- ✅ **MacBook 在线**（`6720f21c-…` ListMachines `connected=true`）：合天引擎 8787 在听、HMAC 可读；**IB Gateway 4001 未监听**，`status.connected=false`，`/assistant/v1/positions` 返回空数组（**不能当成已清仓**）
- ❌ **Mac mini 离线**（`072d4fa3-…` ListMachines `connected=false`）→ 默认现役 HMAC/Gateway **不可达**；**不要硬连**
- 持仓：无 live positions → 回退 **2026-10-10 05:07 HKT 快照**（明确标注）
- 选股：GitHub main `restart/engine/config/stock_picks.json` **64**；universe unique **67**
- Finnhub ✅（MacBook `/tmp/finnhub_key.txt`，未把密钥拷出）：company-news **67/67**、fail 0（PCG/AES 初遇 429，重试成功）；本窗命中 **27**；持仓窗内 **2**（SPCX 1 / INTC 1 / IBKR 0 / NOK 0）；general **0**
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **08:45 – 约 10:00 ET**，**67/67 读取成功**，本窗命中 **5**（**JPM 424B3×3 + JPM 424B2×1 + SO Form 4×1**）；**持仓四标的 0**
- 公开 RSS ✅：CNBC Top **9** / Economy **0** / Markets **1** / Tech **4**；**Fed press_all 0**、**press_monetary 0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch / 原文页（Yahoo 开盘直播、CNBC NVDA / 油价、Reuters/AP 期指与开盘）
- 关注：引擎 `/assistant/v1/watchlist` **可读**（`follow_ok=true` 面板 follow 空；`watch_ok=true` watch=NOK）
- 失败 / 降级：Mac mini 离线；MacBook 引擎在、Gateway 断 → 无 live positions；持仓快照回退

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。

| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook 引擎 HMAC 通但 Gateway 断（positions=[]）；Mac mini 离线；沿用 10/10 05:07 HKT 快照 | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 选股 | GitHub main stock_picks.json | ✅ 64 | （略，同盘前） |
| 关注·面板/峰哥 | 引擎 watchlist 可读；面板 follow 空；watch=NOK | ✅ | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

### 1. 宏观
1. **开盘三大指数上涨、油价续跌（价量；不抬）**：Yahoo 约 **09:38 ET**：道指 **51842.05（+1.08%）**、标普 **7465.85（+1.21%）**、纳指 **24965.709（+1.57%）**；VIX **23.21（−9.48%）**；^TNX **4.835（−0.49%）**；WTI **86.75（−4.49%）**、Brent **93.32（−5.09%）**。Yahoo Finance 直播约 09:34 ET 亦写道指约 +1.1%～+1.2%、NVDA 约 −6%，指数「shrug off」单一股票压力。CNBC Top 约 **09:37 ET**「Dow rallies 600 points as oil slides, tech stocks outside of Nvidia gain」与盘前期指「Dow futures rally 600 points as oil prices drop」同题落地。→ **开盘涨跌 / 油价价量 alone 不够抬 major_macro**。
2. **英伟达董事会调查 CEO 黄仁勋（续；记入选股，不升格宏观）**：盘前已写 11/08 董事会独立调查与盘前约 −5% 媒体口径。本窗 CNBC（约 08:46–08:51 ET）复述调查、黄仁勋致员工信，并引中国外交部发言人郭嘉昆周一称「所谓中国间谍叙事」缺乏依据；另有分析师（Ives 等）评论领导层不确定性、以及周日特朗普称黄仁勋「honorable guy」的复述。Yahoo/Finnhub 大量同题稿（含 Gensler 关于是否误导股东的评论，**非正式 SEC 执法行动**）。Yahoo 开盘约 **NVDA 174.43（−6.54%）**，成交约 **9079 万**，日内低见约 **170.24**。→ **续（盘前已记入选股）；开盘价量反应 alone 不够再抬；不升格 major_macro**。
3. **十月非农 +165k 超预期 = 续（不另抬）**：已于 **11/06 盘前 SHORT**。本窗无新的 BLS 就业报告；个别转载稿仍复述 +165k，不构成新读数。
4. **中期选举结果叙事 = 续（不另抬）**：已于 **11/04 盘前抬 major_macro 并 PUSH**。本窗无新的选举计票结果。
5. **油价 / 中东谈判（续；不抬）**：叙事仍是特朗普称若谈判推进则「高度不太可能」再袭伊朗、霍尔木兹海峡航运风险仍在；CNBC 油价稿（周日夜已发、周一更新）同题。本窗 Yahoo 油价跌幅较盘前期货样本加深，但仍是**同题价量，不够再抬**。无已落地的停火或新的大规模军事行动硬政策。
6. **利率 / Fed（无新决议；不抬）**：Fed Monetary / press_all 本窗 **0**。媒体继续预告本周 **CPI / PPI** 与部分官员讲话（日历项）；**无新 FOMC 决议、无新通胀读数 → 日历项不另抬**。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续：Qualcomm Dragonwing/Starlink Mobile（11/04 盘前已 PUSH）+ $40B GPU 融资二次营销 + Harrison 8-K（盘前已记、不够抬）+ 开盘价量偏强 + 分析师/媒体软稿**。
   - **价量**：Yahoo 约 **139.71（+4.05%）** vs 周五收 **$134.27**；成交约 **1393 万**，日内约 **135.37–139.86**。
   - **媒体**：Yahoo 约 **08:45**「SpaceX Cratered 20%… Predicts 500% Returns」属估值/目标价软稿；GNews 约 **08:52** 再述 Qualcomm / Starlink Mobile 全美 5G（**11/04 已 PUSH → 续**）。Stifel 维持买入、目标价 $190 / Flight 15（约 11/13）/ 数据中心「接盘」论述见盘前窗外稿（约 07:37 ET），盘前已写「Stifel…软稿」→ **勿再当本窗新发现**。Harrison 8-K（Accepted 11/06 16:15 ET）在盘前窗外 → **续**。
   - **EDGAR**：本窗持仓 **0**。Finnhub 持仓窗内 **1**（即上述 500% 软稿）。→ **价量/软稿/续写 alone 不够再抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续：软**。
   - **价量**：Yahoo 约 **56.62（+0.60%）** vs 周五收 **$56.28**；成交约 **1405 万**，日内约 **55.83–57.11**。
   - **媒体**：Yahoo 约 **09:09**「Why Is Intel Pushing Deeper Into Industrial AI With New Edge Tools?」属产品/工业 AI 边缘工具软稿；另有 Micron 估值稿误挂。Classiq / 10-Q 口径 **盘前已标续**。
   - **EDGAR**：本窗持仓 **0**。Finnhub 持仓窗内 **1**（Micron 误挂）。→ **价量 + 软稿不够再抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **续：软**。
   - Yahoo 约 **7.975（+4.18%）** vs 周五收约 **$7.66**；成交约 **658 万**。Yahoo RSS / Finnhub company-news 本窗 **0**。GNews 约 **09:31** 再述 Hotwire / Jefferies 目标价 13.80 欧元——**Hotwire 已多次标续**。Moody / FMR / AI-RAN **续**。无新 6-K/硬申报 → **续，不抬**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· Yahoo 约 **77.00（+1.56%）** vs 周五收 **$75.82**；成交约 **16.6 万**。本窗 Yahoo/GNews/Finnhub **0**；10-Q（=10/15 三季报归档）盘前已标续 → **续，不算 material_new**。

#### 选股 / 关注命中（摘要）
5. **【选股】NVDA** · 开盘约 **−6.54%**（见宏观第 2 条）。董事会调查、员工信、中国外交部否认、分析师/Gensler 评论、特朗普周日表态均为同题加深；**不抬持仓 material，不升格 major_macro**。其他芯片/科技多数与 NVDA 分化（Yahoo：AMD **+5.67%**、AMAT **+6.62%**、MU **+1.95%**、SOXL **+8.01%**、META **+5.25%**、AMZN **+5.72%**、GOOGL **+3.41%**、MSFT **+2.36%**、TSLA **+3.99%**、QCOM **−0.18%**）。
6. **【选股】CEG / NRG / BRK.B / VST / TSLA / NEE / D 等** · 盘前已列的业绩 8-K/10-Q/425/DEFA14A，acceptance 均在 **08:45 ET 之前** → **本窗不重复当新命中**。CEG「上调指引」类稿（约 08:53–09:00）是盘前 8-K 的开盘复述。
7. **【选股】JPM** · 本窗例行 **424B3×3 + 424B2×1**。
8. **【选股】SO** · 本窗 **Form 4** · 11/09 **08:59 ET** → 例行内部人表格，选股旁注，不够抬。
9. **【选股】LLY** · CNBC 约 **09:30 ET** 称 Foundayo 减肥药在后期试验中改善睡眠呼吸暂停（为审批铺路）→ 选股旁注，非持仓、非宏观。
10. **【关注】NOK** · 见持仓条。

### SEC EDGAR（11/09 08:45 ET – 约 10:00 ET）
- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**5**（JPM **424B3×3**、JPM **424B2×1**、SO **Form 4×1**；约 08:59–09:33 ET）
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 例行 424B / Form 4 **不够抬** material_new_holding
- 盘前已列的 BRK.B 10-Q/8-K、CEG 8-K、NRG 8-K、VST 10-Q、TSLA DEFA14A、NEE/D 425、SPCX 8-K 5.02 等 acceptance 均在本窗之前 → **不重复计入本窗命中**

### 行情样本（Yahoo chart ~09:38 ET）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 77.00 | +1.56 |
| INTC | 56.62 | +0.60 |
| NOK | 7.975 | +4.18 |
| SPCX | 139.71 | +4.05 |
| ^DJI | 51842.05 | +1.08 |
| ^GSPC | 7465.85 | +1.21 |
| ^IXIC | 24965.709 | +1.57 |
| CL=F | 86.75 | −4.49 |
| BZ=F | 93.32 | −5.09 |
| ^VIX | 23.21 | −9.48 |
| ^TNX | 4.835 | −0.49 |
| NVDA | 174.43 | −6.54 |
| AMD | 474.48 | +5.67 |
| QCOM | 165.105 | −0.18 |

### 盘中突发提示
- 无持仓新硬申报；无 FOMC 决议 / 无新 CPI·PPI 读数 / 无突发政策硬冲击。
- NVDA 董事会调查（盘前已写）+ 开盘约 −6.5% 属选股价量反应，**不升格、不因开盘再抬**。
- SPCX Qualcomm 协议（11/04 已 PUSH）、$40B 融资、Harrison 8-K、十月非农（11/06 已 SHORT）、民主党翻控众参（11/04 已 PUSH）、油价/中东同题均 **续**；三大指数开盘上涨与持仓四只收红属价量，**不抬短推旗**。
- INTC/NOK/IBKR 无本窗新 EDGAR；工业 AI 软稿 / Hotwire / 10-Q 归档均续。
- 降级：Mac mini 离线；MacBook 引擎在、Gateway 断；持仓 10/10 快照。关注列表本档可读。

### 推送判定
- `material_new_holding_event` = **false**（Harrison 8-K 盘前已记→续；Qualcomm/$40B 续；本窗仅价量/软稿；INTC/NOK/IBKR 软续；持仓 EDGAR 0）
- `major_macro` = **false**（非农/选举已短推→续；NVDA 调查盘前已写、开盘价量不够再抬且不升格；油价同题+指数开盘不够；无新 FOMC/CPI）
- `should_push_user` = **false** → **SILENT**（不短推峰哥）

---
来源：SEC EDGAR（submissions acceptance→EST）、Finnhub company-news（MacBook 钥匙、未把密钥拷出；general 本窗 0）、CNBC RSS、Fed press RSS、Yahoo/Google News RSS、Yahoo Finance chart、WebSearch（Yahoo Finance 开盘直播、CNBC NVDA/油价、Reuters/AP 等公开页）。只读，不下单，不含买卖建议。
