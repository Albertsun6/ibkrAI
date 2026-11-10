# 盘中新闻 · 2026-11-10（#134 · 模式：盘中定时 · 部分降级）

接上档盘前：`premarket_news` ≈ **2026-11-09 14:40 – 2026-11-10 约 08:45 ET**；报告 `reports/2026-11-10/premarket-news.md`（commit `95cff7b`；state tip `15f7e1a`；**SHORT** · BLS 十月 CPI USDL-26-1685 季调整体环比 +0.4%、核心 +0.3%，均高过共识约 0.1 个百分点，已抬 `major_macro` 并短推；持仓四只本窗 EDGAR 0；沃勒 12 月加息表态已附在 CPI 条下、不单独再抬；Starbase 约 $24B / Qualcomm / Harrison / NVDA 调查 / 非农 / 选举 / 油价均为续）。本档为今日**第一档**盘中（新建 `intraday-news.md`）。

## 盘中 · 2026-11-10 约 09:34 ET（22:34 HKT Tue Nov 10）· 定时 · 盘中新闻 · 第一档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第一档**盘中；slot=`first ~09:34 ET / 22:34 HKT`；触发 UTC `2026-11-10T14:34:11.232Z`；接盘前终点 ≈ **08:45 ET**；**OBS-038 同日第一档盘中旗标**（盘前 **SHORT** 已报十月 CPI；沃勒讲话、非农、选举、NVDA 董事会调查、Qualcomm、$40B、Starbase 约 $24B、Harrison 8-K、INTC Classiq / NOK Moody·激励计划 / IBKR 10-Q、油价/中东、Anthropic IPO 区间预告本档一律标「续」，不把盘前正文当本窗新发现；开盘价量 / 国债收益率与 VIX 对 CPI 的即时反应 alone 不够再抬）；OBS-036：相对 :34 档**几乎卡点**（触发 14:34:11Z ≈ 09:34:11 ET），只记**勿改 cron**；本窗条目均重新拉源判定）
时间窗（美东）：**2026-11-10 08:45 – 约 09:34 ET**（港时约 21:45 – 22:34 HKT；公开源过滤至约 09:50 ET；EDGAR 过滤至约 10:00 ET；EST UTC−5）
行情状态：RTH 已开约 4 分钟（触发时）；Yahoo chart 股票取样约 **09:35 ET / 22:35 HKT**，股指期货约 **09:25 ET**，10 年期美债与 VIX 约 **09:20 ET**。盘前已 SHORT 推送 CPI；本窗三大指数开盘小幅低开、油价续跌、美债收益率与 VIX 上行，**NVDA 开盘约 −3.85%**；持仓四只分化（IBKR、NOK 近乎平开，INTC、SPCX 小幅低开）。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines `connected=false`）
- ❌ **Mac mini 离线**（`072d4fa3-…` ListMachines `connected=false`）→ 默认现役 HMAC/Gateway **不可达**；**不要硬连**
- 持仓：无 live positions → 回退 **2026-10-10 05:07 HKT 快照**（明确标注）
- 选股：沿用 GitHub main `restart/engine/config/stock_picks.json` **64**（盘前档已核对，`generated_at` 2026-10-04）；universe unique **67**
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，未把密钥拷出，本档未能从离线机器重取钥匙串）：company-news **67/67**、fail 0（初拉 60/67，末 7 只 429 已补拉成功）；calls **89**；本窗命中 **4**；持仓窗内 **1**（INTC 1 / IBKR 0 / NOK 0 / SPCX 0）；general **0**
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **08:45 – 约 10:00 ET**，**67/67 读取成功**，本窗命中 **1**（**JPM 424B2×1**，约 08:57 ET）；**持仓四标的 0**
- 公开 RSS ✅：CNBC Top **5** / Economy **1** / Markets **0** / Tech **2**；**Fed press_all 0**、**press_monetary 0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（Yahoo/Reuters/IBD 开盘与 CPI 跟进；BLS PPI 日历确认周五 11/13 08:30 ET，本窗无新 PPI）
- 关注：本档两机离线，未能重读 `/assistant/v1/watchlist` → **关注列表暂不可用**（上次成功读取 11/10 05:11 HKT：面板 follow 空，watch=NOK；NOK 已在持仓）
- 失败 / 降级：MacBook、Mac mini 均离线 → 无 live positions；持仓快照回退；关注本档暂不可用

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注上次读取 NOK）。

| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook、Mac mini 均离线；沿用 10/10 05:07 HKT 快照 | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 选股 | GitHub main stock_picks.json（盘前已核 64） | ✅ 64 | （略，同盘前） |
| 关注·面板/峰哥 | 本档未能重读；上次成功读取 follow 空、watch=NOK | ⚠️ 暂不可用 | 上次：NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。盘前已 SHORT 的十月 CPI 及已标续事件，本档一律标「续」。

### 1. 宏观
1. **十月 CPI = 续（盘前已抬并短推，本档不另抬）**：BLS 今天美东 **08:30** 的十月 CPI（USDL-26-1685：季调整体环比 **+0.4%**、核心 **+0.3%**，均高过共识约 0.1 个百分点；多数项目因去年 10 月停摆无同比）已在盘前报告写明并短推峰哥。本窗 CNBC 约 **08:56 ET**「Consumer prices rose 0.4% in October, more than expected…」及 Reuters / Kiplinger 等跟进稿，都是同一官方读数的开盘复述，**不是新的通胀打印**。BLS 日历同日 08:30 还有 Real Earnings，已落在盘前窗内，本档未另见新官方读数。周五 **11/13 08:30 ET** 的十月 PPI 仍是日历项。→ **续，不另抬 major_macro**。
2. **开盘三大指数小幅低开、美债收益率与 VIX 上行、油价续跌（价量；不抬）**：Yahoo 约 **09:35 ET**：道指 **52247.06（−0.27%）**、标普 **7505.75（−0.59%）**、纳指 **25052.72（−0.79%）**。期货约 **09:25 ET**：YM=F **52405（−0.18%）**、ES=F **7529.5（−0.59%）**、NQ=F **27729.5（−1.02%）**。10 年期美债收益率 `^TNX` 约 **09:20 ET** 报 **4.958（+1.93%）**（盘前档 Yahoo 仍停在周一约 4.864%，本档为读数后可见刷新）。VIX **21.03（+5.57%）**。WTI **84.47（−2.74%）**、Brent **89.66（−3.14%）**。Reuters 约 08:47 ET 写标普期货在 CPI 后明显走低，与开盘方向一致。→ **开盘涨跌 / 利率与波动率反应 / 油价价量 alone 不够再抬 major_macro**。
3. **沃勒讲话 = 续（不另抬）**：盘前已记 CNBC 约 **04:00 ET** 报道美联储理事 Waller 倾向 12 月加息、若读数更热可考虑 50 个基点。这是读数公布前的官员表态，本窗无新的 FOMC 决议，Fed Monetary / press_all **0**。媒体把「12 月加息概率上升」写成 CPI 后的市场定价复述。→ **续，不单独再抬**。
4. **十月非农超预期 = 续（不另抬）**：已于 **11/06 盘前 SHORT**（+165k）。本窗无新的 BLS 就业报告。
5. **中期选举结果叙事 = 续（不另抬）**：已于 **11/04 盘前抬 major_macro 并 PUSH**。本窗 CNBC 约 **09:32 ET** 有 Hegseth 就弹劾提案与伊朗战事处理的表态，仍未见表决结果，也不是新的大规模军事行动。
6. **英伟达董事会调查 CEO 黄仁勋（续；记入选股，不升格宏观）**：盘前已写 11/08 起的独立调查与媒体口径。本窗 CNBC 约 **09:13–09:20 ET** 继续写黄仁勋与所谓「中国间谍」关系如何加重英伟达的中国业务问题、股价开盘续跌。Yahoo 约 **NVDA 171.785（−3.85%）**，成交约 **3898 万**，日内约 **170.94–174.65**。→ **续（盘前已记入选股）；开盘价量反应 alone 不够再抬；不升格 major_macro**。
7. **油价 / 中东（续；不抬）**：叙事仍是特朗普称不必再袭伊朗、油价续跌；Bloomberg 约 09:05 ET「Oil Extends Drop as Trump Says Further Iran Strikes Unnecessary」与盘前同题。Brent 本窗样本已在 $90 下方（约 **89.66，−3.14%**）。无已落地的停火协议或新的大规模军事行动硬政策。→ **同题价量，不够再抬**。
8. **Anthropic IPO 路演 / 定价区间 = 续（不抬宏观）**：盘前已记 CNBC 约 07:57 ET 消息人士称定价区间约 $70–$78、或于 11/19 上市。本窗 Yahoo/媒体继续写修订文件、估值约 $1.4 万亿、科技巨头参与等。公司不在股票池，仅作 AI 板块背景。→ **续，不抬宏观**。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续 + 地方资费试验软稿；不够抬**。
   - **价量**：Yahoo 约 **140.47（−1.13%）** vs 周一收 **$142.07**；成交约 **827 万**，日内约 **137.65–140.69**。
   - **媒体**：Yahoo 约 **09:15 ET**「Some Missouri and Kansas Starlink customers could see bills jump as SpaceX tests dynamic pricing」属地方市场动态定价试验报道，**未见公司 8-K / IR 成交稿**。约 09:02 ET Rocket Lab / AST SpaceMobile 板块稿、约 08:45 ET Rocket Lab 分析师目标价稿，属邻板块/软稿或误挂。Qualcomm Dragonwing / Starlink Mobile = **续**（11/04 已 PUSH）。Starbase 约 **$24B** 提案 = **区间档已首次写入、盘前已标续，仍未获批**。Harrison 8-K（11/06 16:15 ET）= **续**。
   - **EDGAR**：本窗持仓 **0**。Finnhub 持仓窗内 **0**。→ **价量 / 地方资费试验 / 续写 alone 不够再抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **软 / 产品公关稿；不够抬**。
   - **价量**：Yahoo 约 **58.367（−1.69%）** vs 周一收 **$59.37**；成交约 **765 万**，日内约 **57.581–58.56**。
   - **媒体**：Finnhub/Yahoo 约 **08:45 ET**「Intel Can Catch Taiwan Semiconductor on Physics, Not Economics」为分析稿；约 **09:12 ET**「AMD vs. Intel…」为选股比较软稿；约 **09:00 ET** DataKrypto 合作稿。Google News / Business Wire 约 **09:00–09:04 ET**「Intel and Altera simplify sensor integration for edge and physical AI」为产品/传感器桥接公关，**不是 8-K**。Classiq / 10-Q 口径盘前已标续。
   - **EDGAR**：本窗持仓 **0**。Finnhub 持仓窗内 **1**（即上述物理学分析稿）。→ **价量 + 软稿 / 产品公关不够再抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注上次名单；快照 11,010 股）· **续：软**。
   - Yahoo 约 **8.19（+0.06%）** vs 周一收约 **$8.19**；成交约 **864 万**。Yahoo RSS / Finnhub company-news 本窗 **0**。GNews 约 **09:11 ET** 再述外部激光 / Moody's 重返投资级——**Moody's 已多次标续**。激励计划库存股转出 / 6-K 已在 11/09 盘中标续。无新 6-K/硬申报 → **续，不抬**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· Yahoo 约 **77.75（+0.23%）** vs 周一收 **$77.57**；成交约 **20.1 万**。本窗 Yahoo/GNews/Finnhub **0**；10-Q（=10/15 三季报归档）盘前已标续 → **续，不算 material_new**。

#### 选股 / 关注命中（摘要）
5. **【选股】NVDA** · 开盘约 **−3.85%**（见宏观第 6 条）。调查与中国业务跟进稿均为同题加深；**不抬持仓 material，不升格 major_macro**。其他芯片/科技分化（Yahoo：AMD **−0.04%**、AMAT **−0.59%**、MU **−3.23%**、SNDK **−3.86%**、SOXL **−4.98%**、QCOM **−1.27%**、MSFT **−0.54%**、META **−0.31%**、AMZN **+1.27%**、GOOGL **−0.02%**、AAPL **−0.02%**、TSLA **−0.48%**、GEV **−5.69%**）。
6. **【选股】MSFT** · Yahoo 约 09:00 ET「Market Chatter: Microsoft Urges Trump to Scrap Expected Ban on Chinese Data Center Tech」属市场传闻，不是成交或监管决定 → 选股旁注，不抬宏观。
7. **【选股】AAPL** · Yahoo 约 09:19 ET 称苹果面临供应商调查（报道称 3 名工人死亡）→ 选股旁注，非持仓、非宏观。
8. **【选股】XOM / CVX** · 约 08:50 ET「Chevron Is Doubling Venezuela Production. ExxonMobil Says It's Not in a Rush。」属能源板块跟进；开盘 XOM **−2.78%**、CVX **−2.20%**，与油价续跌方向一致 → 旁注，不够抬。
9. **【选股】WMT** · 约 09:22 ET 有业绩前上调评级软稿；Finnhub 窗内 1 条为亚马逊 AWS 稿误挂。
10. **【选股】CRWV** · 盘前已提示今日盘后公布季报，本窗无新业绩稿；开盘约 **−0.22%**。日历项不另抬。
11. **【选股】JPM** · 本窗例行 **424B2×1**（定价补充文件，约 08:57 ET）。
12. **【关注】NOK** · 本档关注列表暂不可用；见持仓条。

### SEC EDGAR（11/10 08:45 ET – 约 10:00 ET）
- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**1**（JPM **424B2×1**；约 08:57 ET，定价补充文件）
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 例行 424B **不够抬** material_new_holding
- 盘前已列的申报 acceptance 均在本窗之前 → **不重复计入本窗命中**

### 行情样本（Yahoo chart：股票约 09:35 ET；期货约 09:25 ET；TNX/VIX 约 09:20 ET）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 77.75 | +0.23 |
| INTC | 58.367 | −1.69 |
| NOK | 8.19 | +0.06 |
| SPCX | 140.47 | −1.13 |
| ^DJI | 52247.06 | −0.27 |
| ^GSPC | 7505.75 | −0.59 |
| ^IXIC | 25052.72 | −0.79 |
| NVDA | 171.785 | −3.85 |
| ^VIX | 21.03 | +5.57 |
| ^TNX | 4.958 | +1.93 |
| CL=F | 84.47 | −2.74 |
| BZ=F | 89.66 | −3.14 |

### 判定
- `material_new_holding_event` = **false**（持仓四只本窗 EDGAR 0；无新 8-K / 成交确认 / 监管行动。SPCX 地方 Starlink 动态定价试验、INTC 分析稿与 Altera 产品公关、NOK Moody's 复述、开盘价量均不够抬）
- `major_macro` = **false**（十月 CPI 已在盘前抬过并短推，本窗只是同一读数的开盘复述与价量反应；无新 FOMC、无新 PPI、沃勒讲话已在盘前记下。NFP / 选举 / NVDA 调查 / 油价 / Anthropic IPO 预告均为续）
- 短推：**SILENT**（无新的持仓硬命中，亦无本窗新的重大宏观）

生成：2026-11-10 约 22:4x HKT · #134 盘中新闻（定时·第一档·部分降级·两机离线·持仓快照·关注暂不可用·Finnhub 67/67·EDGAR 67/67·SILENT） · 只读
