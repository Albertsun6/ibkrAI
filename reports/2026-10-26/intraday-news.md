# 盘中新闻 · 2026-10-26（#134 · 模式：盘中定时 · 部分降级）

接盘前指针：`premarket_news_window_et` ≈ 2026-10-23T15:40 / 2026-10-26T09:43；报告 `reports/2026-10-26/premarket-news.md`（commit `34d5256`；state `0edba74`）；本档为今日**第一档**盘中新闻（新建本文件）。

## 盘中 · 2026-10-26 约 10:46 ET（22:46 HKT）· 定时 · 盘中新闻 · 第一档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日第一档盘中；slot=`first ~10:46 ET / 22:46 HKT`）
时间窗（美东）：**2026-10-26 09:43 – 约 10:46 ET**（港时 21:43 – 约 22:46 HKT；接盘前终点 ≈ 09:43 ET；触发 UTC `2026-10-26T14:46:44.245Z`，队列略晚于 :34）
行情状态：指数/油价以 Yahoo Finance 公开盘中页 + Yahoo/AP/IBD 早盘稿为准（取样约 **22:49 HKT / ~10:49 ET**）；持仓个股涨跌幅引用 Yahoo chart；盘前已报事项只写「续」。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false，22:47 HKT）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected**（`connected=false`、`positions=[]`、gw4001 refused、`account_ready=false`）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1；快照后若有成交股数可能不准）；选股复用 GitHub main `stock_picks.json`（64）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebSearch/公开 PR 为主（Exa MCP 429，未用）
- SEC EDGAR ✅：09:43 ET 起申报，**67/67 读取成功**，本窗 **13** 份（**JPM 424B2 ×13**；Accepted 以 index 页为准）；**无 8-K / 6-K / 10-Q / 非例行**；持仓四标的 **0**（盘前 SPCX 8-K 08:00 ET / META S-3ASR 已过滤）
- 公开 RSS ✅：CNBC Top 8 / Markets 1 / Economy 0 / Tech 3；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、LTTS 官方 PR（Nokia 印度 R&D）、24/7 Wall St / Business Standard / Mobile World Live、Yahoo Finance 早盘 live、Yahoo chart 报价（约 22:49 HKT）

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；引擎峰哥关注 watch=NOK，Mac mini HMAC 实时读到）。

### 1. 宏观
1. **三大指数早盘偏强（新口径，非大幅波动）**：Yahoo chart 约 10:49 ET：道指 **$52485.64（+0.52%）**、标普 **$7689.41（+0.86%）**、纳指 **$26237.312（+1.09%）**。Yahoo Finance 早盘稿（约 10:08 ET）：道指/标普约 **+0.4%**、纳指约 **+0.3%**；IBD 约 10:29 称道指近 **+400 点 / +0.7%**。驱动：Anthropic S-1 公开、科技财报周、油价回落。**幅度温和，不作重大宏观异动。**
2. **油价自高位续回落（续）**：Yahoo futures 约：WTI **$100.63（-2.56%）**、Brent **$109.66（-1.83%）**。Yahoo 早盘：Brent 跌破约 **$110**（相对盘前「自六月高回落」叙事为续）；中东/伊朗风险仍在背景（CNBC Top **10:36 ET** 特朗普称将很快决定与伊朗「成交或了结」——记来源，不作突发主线）。
3. **利率 / Fed（续）**：Yahoo ^TNX 约 **$4.966（-0.44%）**；FOMC **10/28** 前静默；Fed press_all 本窗 **0**。Yahoo 旁注：预期持稳，Warsh「hawkish pause」讨论续。
4. **VIX / 情绪**：Yahoo VIX 约 **$18.34（-5.71%）**（波动回落）。
5. **AI / 融资叙事（续+窗内传播）**：CNBC Tech/Top **10:05** Meta 约 **$95B** 股票发行扩 AI（盘前 EDGAR S-3ASR 已报，本窗作续）；Anthropic IPO live（CNBC **10:34**）；Musk「逾 200 家 neocloud guppy-level death」盘前已报，本窗 CRWV 等叙事续（Yahoo RSS）。
6. **海外旁注**：CNBC Top 巴西 Lula 胜选股市动荡（**10:09**）；Alaska 参议员诉讼（**10:19**）——不进主线。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **窗内重大新公司事件 + 价量再走强**：
   - **价量**：Yahoo chart 约 **$8.53（+4.79%）**（相对盘前约 +3.7% / $8.44：**涨幅再扩**）。
   - **印度 R&D 五年合同（窗内新）**：L&T Technology Services（LTTS）**2026-10-26** 官方 PR / 印交所披露：与 Nokia 签**五年**工程与研发支持合同；LTTS 将在印度建 **Offshore Development Center（ODC）** 并组建专队，覆盖产品工程、软件、系统集成、产品支持，以及 5G、智能自动化、AI 驱动运维与 AI 基础设施；金额**未披露**。Nokia SVP Engineering Vivek Jaiswal 称印度为重要创新中心。美股侧 24/7 Wall St 约 **10:03 ET**「Nokia Climbs 3%…」、GNews/Pluang 约 **10:08–10:25** 转述涨约 3%。相对盘前已报的 IndeRes 微调 / ICEYE / 除息（**10/27**）：本条为**新催化**，标为持仓侧重大新命中。
   - **无新 EDGAR 6-K**。除息日仍为明日（续）。
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **Apollo ~$40B GPU 租赁 + 解禁日（续）+ 价量转正**：
   - **价量**：Yahoo chart 约 **$148.62（+0.77%）**（盘前约 −0.7% / $146.40 → 本窗转小幅上涨）。
   - **8-K / Apollo**：盘前 08:00 ET 8-K Item 8.01 已详报；本窗 Yahoo/GNews 大量续发「$40B GPU lease / Apollo / 2027 交付」标题（09:59–10:16）——**续，不复述为新申报**。
   - **解禁日（续）**：约至多 3.28 亿股自今日可交易（≠必然卖出）。
   - **旁注**：Yahoo **10:19**「Tesla… Upgraded On SpaceX Prospects」；GNews 合并委员会/数字讨论（记来源）。**本窗无新 EDGAR**。
3. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **财报前续涨**：Yahoo chart 约 **$88.68（+1.98%）**。Seeking Alpha / Motley Fool / Pluang 约 10:06–10:48 服务器 vs PC、与 TSMC 比较等分析稿（记来源，不验证评级）。财报仍 **10/29 盘后**（续）。**无新 EDGAR**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **本窗安静转小涨**：Yahoo chart 约 **$80.97（+0.86%）**。Yahoo/GNews **无**新公司专稿。**无新 EDGAR**。

#### 选股 / 关注命中（摘要）
5. **【选股】META** · 约 $95B 发行叙事窗内续热（CNBC 10:05；Reuters/WSJ/Bloomberg GNews）；Yahoo chart 约 **$646.88（+0.66%）**（盘前约 −1% 后回升）。EDGAR 盘前已报，本窗无新非例行。
6. **【选股】TSLA** · Barclays/SpaceX 合并前景叙事续；Yahoo chart 约 **$395.09（+6.14%）**（约 +6%）。
7. **【选股】NVDA / AMD / MU / TSM / CRWV** · Yahoo：NVDA **$216.53（+2.64%）**、AMD **$522.245（+1.06%）**、MU **$894.89（+1.98%）**、TSM **$423.93（+1.3%）**、CRWV **$56.09（+3.42%）**（neocloud 债保成本/Musk 警告叙事与价量分化续）。
8. **【选股】AAPL** · CNBC「anti-AI trade」盘前/窗沿（09:43）续；Yahoo 约 **$346.39（-0.38%）**。
9. **【选股】JPM** · EDGAR 例行 **424B2 ×13**（本窗）；Yahoo 约 **$334.392（+0.85%）**。
10. **【选股】XOM / CVX / NEM** · Yahoo：XOM **$183.21（+0.0%）**、CVX **$232.095（-0.48%）**、NEM **$109.36（+0.45%）**。
11. **【关注】NOK** · 见持仓条（印度 R&D 新命中）。

#### SEC EDGAR（09:43–10:46 ET，67/67）
- JPM：424B2 ×13（09:48–10:39 ET，例行定价补充；粗筛另有 10:47 一条已落在窗外剔除）。
- **持仓公司无新申报；无 8-K / 6-K / 非例行。**（盘前 SPCX 8-K、META S-3ASR 已过滤）

### 3. 盘中突发提示
- 持仓侧：**NOK** 约 **+4.8%** + **LTTS 五年印度 R&D/ODC 合同（窗内新，金额未披露）**；**SPCX** 约 +0.8%（Apollo/$40B 与解禁日续）；**INTC** 约 +2.0%（等 10/29）；**IBKR** 约 +0.9%、无新稿。本窗无持仓公司新 EDGAR。
- 宏观：三大指数早盘温和上涨、油价续回落、**10/28 FOMC**；Meta $95B / Anthropic S-1 主导 AI 情绪（多为续）。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（峰哥关注 NOK）；Exa 429 未用。
- 区间可手动重跑；本档为开盘后约第 1 小时；下一档视例程。

---
来源：SEC EDGAR（submissions + filing index Accepted ET）、CNBC RSS、Fed press RSS、Yahoo 个股 RSS / chart / 早盘 live、Google News RSS、LTTS 官方 PR、24/7 Wall St、Business Standard、Mobile World Live、Moneycontrol、WebSearch。Finnhub 本档不可用。只读，不下单，不含买卖建议。
