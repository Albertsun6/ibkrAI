# 盘中新闻 · 2026-10-19（#134 · 模式：盘中定时 · 部分降级）

接盘前指针：`premarket_news_window_et` ≈ 2026-10-16T15:43 / 2026-10-19T09:35；本档为今日**首档**盘中新闻。

## 盘中 · 2026-10-19 10:42 ET（22:42 HKT 10/19）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日首档盘中）
时间窗（美东）：**2026-10-19 09:35 – 约 10:42 ET**（港时 21:35 – 22:42 HKT 10/19；接今晚盘前 `premarket_news` 终点 ≈ 09:35 ET）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected** → `positions=[]` → 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股/关注复用盘前种子（`universe.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：09:35 ET 起申报，**67/67 读取成功**，本窗 **11** 份（**JPM 424B2 ×11**；**无 8-K**；持仓四标的 **0** 命中；盘前已报 COST 8-K 不复述）
- 公开 RSS ✅：CNBC Top 4；Markets 1；Tech 2；Economy 1；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）、Google News（SPCX/INTC/Fed/开盘/油价）、WebFetch 核对 Yahoo Finance 盘中直播页、CNBC CoreWeave 升级稿

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。**关注列表暂不可用**（面板 follow=0；引擎 watch=NOK live）。

### 1. 宏观
1. **开盘段：纳指涨、AI 买跌反弹（新）**：CNBC 直播约 **10:41 ET** 更新：纳指约 **+1.4%**、标普约 **+0.7%**、道指约 **+52 点（+0.1%）**；开盘时标普约 +0.5% / 纳指约 +1% / 道指约 −0.1%（[CNBC 直播](https://www.cnbc.com/2026/10/18/stock-market-today-live-updates.html)）。Yahoo Finance 约 **10:04 ET** 口径：纳指约 +1%、标普约 +0.5%、道指约 −0.2%（[Yahoo](https://finance.yahoo.com/markets/live/stock-market-today-dow-sp-500-nasdaq-futures-mixed-amid-volatile-week-112734828.html)）。上周：标普近 −2%、纳指 −4.5%、IT 板块周线超 −6%。本周财报日历：NFLX 周二盘后；TSLA/META 周三。
2. **AI 信用：CRWV 高盛升至 Buy，但盘中翻绿（新）**：CNBC 约 **08:45 ET**：高盛 **Neutral→Buy**，目标价 **$139→$106**；盘前约 +3%–+6%；上周约 −25%。同直播约 **10:09 ET** 称 CRWV **盘中翻绿、接近平盘**（[CNBC CoreWeave](https://www.cnbc.com/2026/10/19/buy-neocloud-stock-coreweave-goldman-sachs-says.html)；[直播](https://www.cnbc.com/2026/10/18/stock-market-today-live-updates.html)）。高盛交易台周五仍称 AI 信用利差处年内最宽。与盘前「AI 信用买跌」对照，只记事实。
3. **油价（续+新数字）**：CNBC 约 10:41：Brent 跌超 **1%** 至约 **$108**、WTI 约跌 **1%** 至约 **$100**（乌克兰周日袭圣彼得堡油码头 + 波斯湾油轮受袭并读）。Yahoo 同期 Brent ~$108 / WTI ~$98。
4. **国债收益率回落 + 住房信心（新）**：CNBC：10 年期约 **5.085%（−1bp）**、30 年约 **5.424%（−1bp）**、2 年约 **4.732%** 持平。NAHB/Wells Fargo HMI 10 月降至 **29**（2012-06 以来最低）。Fed press_all 本窗 **0**。
5. **欧洲 / 中国（窗外补记）**：法国抗议 → 欧元走弱、欧股开盘偏弱（Stoxx 600 开盘约 −0.55%）；中国 Q3 GDP 约 **4.5%**（盘前已报，续）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **续（财报后第二个交易日）**：盘前已报 Q3 后周五约 −3.9%、BMO $100 / Barclays $117。本窗：**无新 EDGAR**；Yahoo / GNews **0** 条公司硬稿。开盘段具体涨跌幅本报告不取价。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **开盘段跟涨（JPM 上调续）**：盘前已报周一 JPM Underweight→Neutral、盘前约 +4% + Kiryat Gat 危化警报。本窗 CNBC 约 10:41 称 Intel 约 **+5%**（AMD 约 +3%、MU 约 +4%）；Yahoo/GNews 大量跟进「Intel leads chip stocks higher」等（约 09:57–10:43 ET）。**无新 EDGAR**；无公司新公告。只记开盘段跟涨描述。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **静**：本窗 Yahoo/GNews **0**；**无新 6-K**。盘前已报 10/22 财报临近（FactSet 约 €5.06B / €462M adj EBIT）——一句「续」。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续（赠股叙事开盘段扩散 + 10/20 财报前瞻）**：盘前已报 Musk「明年给每名美国儿童一股」+ IR 确认 **10/20 盘后**三季报（webcast 16:30 ET）。本窗：Yahoo/GNews 大量转发赠股（Fortune/Verge/Globe 等约 10:12–10:35 ET）；TipRanks/Benzinga 题头称盘前约 +0.45% 至约 $146.69、共识营收约 **$12.89B** / EPS 约 **$0.14**；另有「share unlock 10/24 约 3.284 亿股可交易」叙事（媒体，非公司新申报）。**EDGAR 无** SPCX 申报。无新公司硬公告。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV / NVDA / AMD / MU** · 见宏观第 1–2 条；芯片开盘段反弹；CNBC/Yahoo 称 NVDA、AMD 领涨半导体；CRWV 高盛上调主导叙事。
6. **【选股】TSLA / META / NFLX** · 本周财报日历（Yahoo）：NFLX 周二盘后；TSLA+META 周三。
7. **【选股】AMZN** · Yahoo 约 10:08 ET：摩根士丹利上调目标并列 5 催化剂（题头「pops」）。
8. **【选股】MSFT** · IBD/Yahoo：高盛升 CRWV 同稿提及 Microsoft shelves Nscale project（题头事实）。
9. **【选股】JPM** · EDGAR 本窗仅例行 424B2 ×11；媒体侧主要为 INTC 上调发布方。
10. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（09:35 ET 起，67/67）
- **JPM**：424B2 ×11（结构化票据定价补充），例行。
- **无持仓公司新申报，无 8-K。**（盘前 COST 8-K 已报，不复述）

### 3. 盘中突发提示
- 持仓侧：**INTC** 开盘段对 JPM 上调的跟涨是本窗主可见度；**SPCX** 赠股+10/20 财报前瞻续扩散、无新申报；**IBKR/NOK** 本窗无新硬公告。
- 选股侧：AI/芯片买跌反弹（纳指约 +1.4%）；**CRWV** 高盛 Buy 后盘中翻绿；本周财报密集（NFLX/TSLA/META）。
- 宏观：纳强道平；油价回落；10 年期约 5.085%；HMI 14 年低；Fed 本窗无官方稿。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（种子 NOK）。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch/WebSearch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。
