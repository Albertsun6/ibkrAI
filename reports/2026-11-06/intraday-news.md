# 盘中新闻 · 2026-11-06（#134 · 模式：盘中定时 · 部分降级）

接上档盘前：`premarket_news` ≈ **2026-11-05 14:41 – 2026-11-06 约 08:45 ET**；报告 `reports/2026-11-06/premarket-news.md`（commit `fdeaf77`；state tip `d9ea3c0`；**SHORT 已推** · 十月非农 +165k 超预期抬 major_macro；material=false；Qualcomm/$40B/选举/Classiq/IBKR 10-Q 归档均标续）。本档为今日**第一档**盘中（新建 `intraday-news.md`）。

## 盘中 · 2026-11-06 约 09:49 ET（22:49 HKT Fri Nov 6）· 定时 · 盘中新闻 · 第一档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第一档**盘中；slot=`first ~09:49 ET / 22:49 HKT`；触发 UTC `2026-11-06T14:49:05.777Z`；接盘前终点 ≈ **08:45 ET**；**OBS-038 同日第一档盘中旗标**（盘前 **SHORT** 已推十月非农；非农/开盘价量反应、Qualcomm/$40B/选举/QCOM 拖累/INTC Classiq/NOK 软续/IBKR 10-Q 归档本档一律标「续」，不把盘前正文当本窗新发现）；OBS-036：相对 :34 档约 **+15 分钟**（触发 ~14:49Z），只记**勿改 cron**；本窗条目均重新拉源判定）
时间窗（美东）：**2026-11-06 08:45 – 约 09:49 ET**（港时约 21:45 – 22:49 HKT；EST UTC−5）
行情状态：RTH 已开约 19 分钟；Yahoo chart 取样约 **09:5x ET / 22:5x HKT**（开盘后首刻）。盘前已 SHORT 非农；本窗开盘分化（道指偏弱、标普/纳指反弹、芯片大幅回补周四抛售）。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines `connected=false`）→ Finnhub 钥匙串不可达；**不要硬连**
- ❌ **Mac mini 离线**（`072d4fa3-…`）→ HMAC/Gateway 不可达；**不要硬连**
- 持仓：双机离线 → 回退 **2026-10-10 05:07 HKT 快照**（明确标注）
- 选股：GitHub main `restart/engine/config/stock_picks.json` **64**；universe unique **67**
- Finnhub ❌：双机离线 → **跳过**（`finnhub_news.json={"skipped":true,"reason":"MacBook+Mac mini offline"}`）；calls=0
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **08:45 – 约 10:00 ET**，**67/67 读取成功**，本窗命中 **6**（**JPM 424B2×6**）；**持仓四标的 0**
- 公开 RSS ✅：CNBC Top **10** / Economy **1** / Markets **0** / Tech **1**；**Fed press_all 0**、**press_monetary 0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（开盘对非农反应、芯片反弹、SPCX、INTC、Fed 加息押注、油价）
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
1. **十月非农超预期 · 开盘反应（续；不抬）**：盘前已 SHORT 推 BLS **+165k** / 失业率 **4.1%** / 时薪环比 **+0.4%**、同比 **+3.1%**。本窗 CNBC Top/Economy 约 **09:41 ET** 继续播报同题；Reuters/BNN — 交易员上调 12 月加息押注（约 **80%** vs 报前约 **75%**）；Yahoo/IBD — 开盘道指承压、纳指反弹。→ **盘前已抬 major_macro 并 SHORT → 本档标续；开盘涨跌 / 加息赔率微调 alone 不够再抬**。
2. **开盘分化：纳指回补、道指偏弱（价量；不抬）**：Yahoo 约取样：道指 **51431.04（−0.18%）**、标普 **7433.12（+1.08%）**、纳指 **24809.625（+2.03%）**；VIX **26.34（−6.53%）**；^TNX **4.868（+0.64%）**。周四 AI/科技抛售后周五早盘「dip buy」叙事（Bloomberg/Yahoo）。→ **选举余波 + 非农后价量 alone 不够再抬 major_macro**。
3. **AI/芯片大幅反弹（价量；不抬）**：Yahoo：NVDA **194.72（+7.22%）**、AMD **457.77（+13.2%）**、MU **723.081（+10.16%）**、SNDK **907.77（+12.57%）**、AMAT **347.44（+8.83%）**、QCOM **162.81（+3.87%）**、SOXL 约 **+20%**；24/7 Wall St. 约 **09:05**「chip rebound from worst sell-off since 2020」。QCOM 财报拖累叙事盘前已记 → **板块价量反弹 alone 不够抬**。
4. **油价 / 伊朗同题续（不抬）**：Yahoo 约 WTI **90.41（−0.12%）**、Brent **97.79（−0.51%）**；媒体谈选举后中东和谈预期与周线承压续 → **同题 alone 不够再抬**。
5. **利率 / Fed（软；不抬）**：Fed Monetary / press_all 本窗 **0**；无新 FOMC 决议；仅有非农后加息押注媒体稿 → **软，不够抬 major_macro**（非农本身已盘前抬过）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续：Qualcomm Dragonwing/Starlink Mobile（11/04 盘前已 PUSH）+ $40B GPU 融资二次营销 + 开盘价量回补 + 媒体复述**。
   - **价量**：Yahoo 约 **131.86（+6.67%）** vs 周四收约 $123.62。
   - **媒体**：Yahoo 约 **08:55–09:32** 市值蒸发复述、Tesla/Cybertruck 产线软稿、Musk 背书方减持敞口（CNBC 约 **08:51**）；SDxCentral 约 **09:17** Starlink Mobile 基站计划媒体复述；Baron 会议前瞻软稿。**盘前已标续 / 11/04 已短推** → **勿再抬**；$40B 续。
   - **EDGAR**：本窗持仓 **0** → **价量/媒体续写 alone 不够再抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续：周四深跌后的开盘反弹 + Classiq 条款媒体复述**。
   - **价量**：Yahoo 约 **56.435（+8.01%）** vs 周四收约 $52.25。
   - **媒体**：24/7 Wall St. 约 **09:05** 芯片反弹稿含 Intel；CTech/MoneyShow Classiq **$1.9B + 至多 $350M** 或有对价条款复述（10/26 公告、前窗 10-Q 已披露）→ **CONT，不抬**。
   - **EDGAR**：本窗持仓 **0** → **价量 alone + 旧并购条款复述不够再抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **续：软**。
   - Yahoo 约 **7.775（+4.22%）**；本窗 Yahoo/GNews **0** 实质性新硬稿；Moody Baa3 / Hotwire / FMR 13G/A **盘前及更早已标续**；无新 6-K/硬申报 → **续，不抬**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· Yahoo 约 **76.25（+4.84%）**；本窗 Yahoo/GNews **0**；盘前已记 **10-Q**（=10/15 已披露业绩归档，不够抬 material）→ **续，不算 material_new**。

#### 选股 / 关注命中（摘要）
5. **【选股】QCOM 相关旁注（非持仓）** · 开盘约 **+3.9%**；指引/手机芯片叙事盘前已记 → 选股/板块背景，不抬 major。
6. **【选股】NVDA / AMD / MU / SNDK / AMAT / CRWV / NBIS / GEV / TSLA** · 开盘芯片/AI 基建价量大幅回补（AMD 约 **+13%**、NBIS 约 **+13%**、TSLA 约 **+3.5%** 等）→ 选股旁注。
7. **【选股】AAPL / AMZN / GOOGL / MSFT / META** · 分化（GOOGL/META/AMZN 偏正；AAPL/MSFT 小负）→ 选股旁注。
8. **【选股】JPM** · 本窗例行 **424B2×6**（约 09:12–09:47 ET）。
9. **【选股】其他** · 盘前窗外已列 EDGAR（MU/META/GOOGL/V/VST/NEE/XEL/SMR/OKLO 等）→ **本窗 Accepted 08:45–约 10:00 ET 无新增命中**（不重复抬）。
10. **【关注】NOK** · 见持仓条。

### SEC EDGAR（11/06 08:45 ET – 约 10:00 ET）
- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**6**（JPM **424B2×6**；约 09:12–09:47 ET）
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 例行 424B **不够抬** material_new_holding

### 行情样本（Yahoo chart ~09:5x ET）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 76.25 | +4.84 |
| INTC | 56.435 | +8.01 |
| NOK | 7.775 | +4.22 |
| SPCX | 131.86 | +6.67 |
| ^DJI | 51431.04 | −0.18 |
| ^GSPC | 7433.12 | +1.08 |
| ^IXIC | 24809.625 | +2.03 |
| CL=F | 90.41 | −0.12 |
| BZ=F | 97.79 | −0.51 |
| ^VIX | 26.34 | −6.53 |
| ^TNX | 4.868 | +0.64 |
| QCOM | 162.81 | +3.87 |

### 盘中突发提示
- 无持仓新硬申报；无 FOMC 决议/突发政策硬冲击。
- **十月非农**盘前已 SHORT → 本档 **续**；开盘对非农的涨跌/加息押注 alone **不抬**。
- SPCX Qualcomm 协议（11/04 已 PUSH）、$40B 融资二次营销、民主党翻控众参、QCOM 拖累叙事均 **续**；开盘道/纳分化与芯片大幅反弹属价量反应，**不抬短推旗**。
- INTC/NOK/IBKR 无本窗新 EDGAR；Classiq/Hotwire/Moody/IBKR 10-Q 归档均续。
- 降级：MacBook+Mac mini 双机离线；Finnhub 跳过；持仓 10/10 快照；关注列表暂不可用。

### 推送判定
- `material_new_holding_event` = **false**（Qualcomm 协议 11/04 已 PUSH→续；$40B 续；本窗仅价量/媒体复述；INTC Classiq/NOK/IBKR 软续；持仓 EDGAR 0）
- `major_macro` = **false**（十月非农盘前已 SHORT→续；开盘涨跌/芯片反弹/加息押注 alone 不够；油价同题不够；无新 FOMC）
- `should_push_user` = **false** → **SILENT**（不短推峰哥）

---
来源：SEC EDGAR（submissions acceptance→EST）、Finnhub company-news（跳过·双机离线）、CNBC RSS、Fed press RSS、Yahoo/Google News RSS、Yahoo Finance chart、WebSearch（CNBC/Yahoo/Reuters/BNN/IBD/24/7 Wall St./SDxCentral/CTech 等公开页）。只读，不下单，不含买卖建议。
