# 盘中新闻 · 2026-11-05（#134 · 模式：盘中定时 · 部分降级）

接上档盘前：`premarket_news` ≈ **2026-11-04 14:41 – 2026-11-05 约 08:37 ET**；报告 `reports/2026-11-05/premarket-news.md`（commit `a49dd4c`；state tip `3ed3981`；**SILENT** · Qualcomm/$40B/中期选举/QCOM 芯片拖累/INTC·NOK·IBKR 软续均已标续）。本档为今日**第一档**盘中（新建日目录 `intraday-news.md`）。

## 盘中 · 2026-11-05 约 09:40 ET（22:40 HKT Thu Nov 5）· 定时 · 盘中新闻 · 第一档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第一档**盘中；slot=`first ~09:40 ET / 22:40 HKT`；触发 UTC `2026-11-05T14:40:20.953Z`；接盘前终点 ≈ **08:37 ET**；**OBS-038 同日第一档盘中旗标**（盘前 SILENT；Qualcomm/$40B/中期选举/QCOM 拖累/INTC AH/Hotwire·Moody/IBKR 产品稿本档一律标「续」，不把盘前正文当本窗新发现）；OBS-036：相对 :34 档约 **+6 分钟**（触发 ~14:40Z），只记**勿改 cron**；本窗条目均重新拉源判定）
时间窗（美东）：**2026-11-05 08:37 – 约 09:40 ET**（港时约 21:37 – 22:40 HKT；EST UTC−5）
行情状态：RTH 已开约 10 分钟；Yahoo chart 取样约 **09:41 ET / 22:41 HKT**（开盘后首刻）。盘前已记：选举翻盘续、QCOM 指引偏弱拖累芯片、SPCX–Qualcomm 协议与 $40B 融资二次营销均续；INTC/NOK/IBKR 软续。本窗开盘分化（道指近平、纳指偏弱、芯片加深跌）。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines `connected=false`）→ Finnhub 钥匙串不可达；**不要硬连**
- ❌ **Mac mini 离线**（`072d4fa3-…`）→ HMAC/Gateway 不可达；**不要硬连**
- 持仓：双机离线 → 回退 **2026-10-10 05:07 HKT 快照**（明确标注）
- 选股：GitHub main `restart/engine/config/stock_picks.json` **64**；universe unique **67**
- Finnhub ❌：双机离线 → **跳过**（`finnhub_news.json={"skipped":true,"reason":"MacBook+Mac mini offline"}`）；calls=0
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **08:37 – 约 09:50 ET**，**67/67 读取成功**，本窗命中 **13**（**JPM 424B2×11 + JPM FWP×1 + LITE 425×1**）；**持仓四标的 0**
- 公开 RSS ✅：CNBC Top **10** / Economy **1** / Markets **3** / Tech **3**；**Fed press_all 0**、**press_monetary 0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（开盘分化、芯片/QCOM 开盘反应、SPCX、INTC、油价/伊朗、Barkin）
- 关注：**关注列表暂不可用**（双机离线）；watch=NOK 沿用进宇宙
- 失败 / 降级：双机离线；Finnhub 跳过；持仓快照回退；关注面板不可用

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。

| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook+Mac mini 离线 → 快照 10/10 05:07 HKT | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 选股 | GitHub main stock_picks.json | ✅ 64 | （略，同盘前） |
| 关注·面板/峰哥 | 双机离线 → 面板暂不可用；沿用 watch=NOK | ⚠️ 沿用 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

### 1. 宏观
1. **中期选举后开盘分化（续；不抬）**：CNBC/Yahoo/Reuters — 周三大涨后周四早盘「relief rally cools」；Yahoo 约 09:41 ET：道指 **53372.74（+0.03%）**、标普 **7612.29（−0.99%）**、纳指 **25203.617（−2.07%）**；VIX **17.07（+2.77%）**；^TNX **4.917（+0.47%）**。盘前/11/04 已短推选举翻盘 → **开盘涨跌 alone 不够再抬 major_macro**。
2. **AI/芯片轮动加深（价量；不抬）**：CNBC Markets 约 **09:39**「rotation out of tech…」；Reuters 约 **08:51** Nasdaq 低开、芯片与数据中心承压；Yahoo：NVDA **192.22（−3.95%）**、AMD **437.39（−10.51%）**、MU **732.415（−7.9%）**、SNDK **918.49（−11.46%）**、QCOM **155.28（−10.34%）**、SOXL 约 **−18%** 量级。QCOM 财报拖累叙事盘前已记 → **板块价量 alone 不够抬 major_macro**。
3. **油价 / 伊朗同题续（不抬）**：Yahoo 约 WTI **89.56（+1.63%）**、Brent **97.17（+2.69%）**；媒体谈选举后中东和谈预期与 Vance「战争致败选」评论 → **同题加深 alone 不够再抬**（无已落地停火硬政策）。
4. **利率 / Fed（软；不抬）**：Fed Monetary / press_all 本窗 **0**；CNBC Top 约 **09:38 ET** Richmond Fed Barkin「sees interest rate hikes ahead, but at a gradual pace」→ **官员讲话 alone，非新 FOMC 决议，不够抬 major_macro**。
5. **就业软数据旁注（不抬）**：Yahoo/Challenger — 10 月 layoff 计划降至 2023 年以来低位（为周五非农铺垫）→ **例行软数据 alone 不够抬**。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续：Qualcomm Dragonwing/Starlink Mobile 多年期协议（11/04 盘前已 PUSH）+ 开盘价量承压 + 媒体复述**。
   - **价量**：Yahoo 约 **127.92（−5.89%）** vs 周三收约 $135.92。
   - **媒体**：Yahoo 约 **08:43–09:20** QCOM 指引偏弱稿中复述 Starlink Mobile 协议；Axios「Musk take on Big Wireless」问答；Fool 空间股比较软稿。**盘前已标续 / 11/04 已短推** → **勿再抬**；$40B GPU 融资二次营销 **续**（IR 10/26）。
   - **EDGAR**：本窗持仓 **0** → **价量/媒体续写 alone 不够再抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续：AH/指引压力后的开盘加深跌 + 软稿**。
   - **价量**：Yahoo 约 **54.59（−6.32%）** vs 周三收约 $58.27。
   - **媒体**：芯片板块跟跌（QCOM/选举数据中心叙事）；GNews 约 **09:06–09:07** CEO Lip-Bu Tan Form4 / 增持约 $9.7M 媒体复述（成交日约 11/02、签字约 11/04）——**盘前已记软稿；Form4 例行不够抬**。
   - **EDGAR**：本窗持仓 **0** → **价量 alone + 软稿不够再抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **续：软**。
   - Yahoo 约 **7.795（−5.52%）**；Yahoo RSS 约 **09:00** ABI Research Open Line Systems 领导者榜（Ciena/Nokia/Cisco）行业软稿；Moody Baa3 / Hotwire 北卡项目 **盘前已标续**；无新 6-K/硬申报 → **续，不抬**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· Yahoo 约 **76.65（−1.58%）**；本窗 Yahoo/GNews **0**；X Cashtags / Connector 产品稿盘前已软续 → **续，不算 material_new**。

#### 选股 / 关注命中（摘要）
5. **【选股】QCOM 相关旁注（非持仓）** · 开盘约 **−10%**；指引/手机芯片叙事盘前已记 → 选股/板块背景，不抬 major。
6. **【选股】NVDA / AMD / MU / SNDK / AMAT / CRWV / NBIS / GEV / TSLA** · 开盘芯片/AI 基建价量偏弱（AMD 约 **−10.5%**、TSLA 约 **−7.4%** 等）→ 选股旁注。
7. **【选股】AAPL / AMZN / GOOGL / MSFT / META** · 分化（AAPL/AMZN 偏正；MSFT/META 小负）→ 选股旁注。
8. **【选股】JPM** · 本窗例行 **424B2×11 + FWP×1**。
9. **【选股】LITE** · 本窗 **425** · 11/05 **08:41 ET**（业务合并相关披露口径）→ 选股旁注，非持仓。
10. **【选股】COP/RGLD/DUK/SO/VST/MSFT 等** · 盘前窗外已列 EDGAR → **本窗 Accepted 08:37–09:50 ET 无新增命中**（不重复抬）。
11. **【关注】NOK** · 见持仓条。

### SEC EDGAR（11/05 08:37 ET – 约 09:50 ET）
- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**13**（JPM **424B2×11**、JPM **FWP×1**、LITE **425×1**；约 08:41–09:36 ET）
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 例行 424B / FWP / 425 **不够抬** material_new_holding

### 行情样本（Yahoo chart ~09:41 ET）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 76.65 | −1.58 |
| INTC | 54.59 | −6.32 |
| NOK | 7.795 | −5.52 |
| SPCX | 127.92 | −5.89 |
| ^DJI | 53372.74 | +0.03 |
| ^GSPC | 7612.29 | −0.99 |
| ^IXIC | 25203.617 | −2.07 |
| CL=F | 89.56 | +1.63 |
| BZ=F | 97.17 | +2.69 |
| ^VIX | 17.07 | +2.77 |
| ^TNX | 4.917 | +0.47 |
| QCOM | 155.28 | −10.34 |

### 盘中突发提示
- 无持仓新硬申报；无 FOMC 决议/突发政策硬冲击（Barkin 讲话属软）。
- SPCX Qualcomm 协议（11/04 已 PUSH）、$40B 融资二次营销、民主党翻控众参、QCOM 拖累叙事均 **续**；开盘道/纳分化与芯片加深跌属价量反应，**不抬短推旗**。
- INTC/NOK/IBKR 无本窗新 EDGAR；Hotwire/Moody/Form4/产品稿均续。
- 降级：MacBook+Mac mini 双机离线；Finnhub 跳过；持仓 10/10 快照；关注列表暂不可用。

### 推送判定
- `material_new_holding_event` = **false**（Qualcomm 协议 11/04 已 PUSH→续；$40B 续；本窗仅价量/媒体复述；INTC/NOK/IBKR 软续；持仓 EDGAR 0）
- `major_macro` = **false**（选举翻盘已 PUSH→续；开盘涨跌/芯片轮动 alone 不够；油价同题+Barkin 讲话不够；无新 FOMC）
- `should_push_user` = **false** → **SILENT**（不短推峰哥）

---
来源：SEC EDGAR（submissions acceptance→EST）、Finnhub company-news（跳过·双机离线）、CNBC RSS、Fed press RSS、Yahoo/Google News RSS、Yahoo Finance chart、WebSearch（CNBC/Yahoo/Reuters/Barron's/24/7 Wall St. 等公开页）。只读，不下单，不含买卖建议。
