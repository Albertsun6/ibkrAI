# 盘中新闻 · 2026-10-27（#134 · 模式：盘中定时 · 部分降级）

接盘前指针：`premarket_news_window_et` ≈ 2026-10-26T15:40 / 2026-10-27T09:40；报告 `reports/2026-10-27/premarket-news.md`（commit `747356c`；state `40981d3`）。

上一档指针：第五档 window ≈ 2026-10-27T13:36 / 2026-10-27T14:34；报告同文件（commit `0520081`；state `7944575`）；本档为今日**第六档**盘中新闻（置顶追加；**OBS-038 同周期六次跑旗标**）。


## 盘中 · 2026-10-27 约 15:39 ET（03:39 HKT 10/28）· 定时 · 盘中新闻 · 第六档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第六档**盘中；slot=`sixth ~15:39 ET / 03:39 HKT 10/28`；**接第五档**；**OBS-038 同周期六次跑旗标**）
时间窗（美东）：**2026-10-27 14:34 – 约 15:39 ET**（港时 02:34 – 约 03:39 HKT 10/28；接第五档终点 ≈ 14:34 ET；触发 UTC `2026-10-27T19:39:46.441Z`）
行情状态：指数/油价/持仓以 Yahoo Finance chart 为准（取样约 **03:40 HKT 10/28 / ~15:40 ET 10/27**）；第一～五档与盘前已报事项只写「续」；**不复用第一～五档新闻正文当本窗新发现**，本窗条目均重新拉源判定。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…`）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected**（`connected=false`、`positions=[]`、port 4001；03:41 HKT 再验）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1；快照后若有成交股数可能不准）；选股复用 GitHub main `stock_picks.json`（64）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebSearch/公开稿为主（**Exa MCP 未用**）
- SEC EDGAR ✅：14:34 ET 起申报，**67/67 读取成功**，本窗 **21** 份（**JPM 424B2 ×17**、**CAT Form 4 ×3**、**MSFT PX14A6G ×1**；Accepted 以 index 页为准，14:39–15:37 ET；已排除第五档末条 14:33:35）；**持仓四标的 0**；无持仓侧 8-K / 6-K
- 公开 RSS ✅：CNBC Top 7 / Markets 0 / Economy 0 / Tech 1；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价（约 03:40 HKT）；WebSearch 核验 Classiq / NOK 除息 / Apollo / Intel–Oracle；Exa 未用

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；引擎峰哥关注 watch=NOK，Mac mini HMAC 可读）。

### 1. 宏观
1. **三大指数尾盘续温和偏强（相对第五档略扩，仍非大幅波动）**：Yahoo chart 约 15:40 ET：道指 **$52427.23（+0.13%）**、标普 **$7732.42（+0.72%）**、纳指 **$26523.91（+1.35%）**（相对第五档约 −0.01% / +0.52% / +1.11%：**道指转正、标普/纳指涨幅再扩**）。CNBC Top **15:33**「S&P 500 rises as chip stocks gain for a second day, oil prices ease: Live updates」。驱动续：芯片/AI、油价回落、**FOMC 两日会进行中（决议 10/28）**。**幅度仍温和，不作重大宏观异动。**
2. **油价续软（续）**：Yahoo futures 约：WTI **$99.76（−1.97%）**、Brent **$109.38（−1.23%）**（相对第五档约 −1.89% / −1.23%：WTI 跌幅略扩、Brent 持平）。GNews oil **14:47–15:33**（中东外交希望、以色列选举旁注、柴油叙事）——相对盘前/第一～五档「油价自高位回落」为续。
3. **利率 / Fed（续）**：Yahoo ^TNX 约 **$4.993（+0.14%）**；FOMC **10/28** 决议日将近；Fed press_all 本窗 **0**。GNews Fed **14:52** FOREX.com「FOMC Meeting Preview: Is Warsh Even Capable of Delivering a Hawkish Hold?」——与第一～五档同题续热；**不作突发政策冲击。**
4. **VIX / 情绪**：Yahoo VIX 约 **$17.62（−4.19%）**（相对第五档约 $17.75 / −3.48%：波动续回落）。
5. **AI / 融资叙事（续）**：Meta / NVDA 认购叙事续（Yahoo NVDA **15:05**「Nvidia Plays Kingmaker Again… Meta Deal」）；Anthropic IPO / SpaceX–Tesla 串题（Yahoo SPCX **15:24–15:25**）——均为第一～五档已报主线续发。**不复述为新宏观冲击**。
6. **企业旁注（非股票池主线）**：CNBC Top Boeing 称 737 Max 至 2027 末前不显著提产 → 股价约 −10%（**15:10**，第三/四档已旁注续发）；Amazon「anti-tokenmaxxing」工程师备忘录（**14:57**）；Margin debt 增长放缓警告（**14:53**）；Workforce Executive Summit AI 旁注（**15:36**）——不进主线。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **Classiq（续）+ Intel×Oracle 软协作稿（续，无金额/无本窗 8-K）+ 财报前价量再扩**：
   - **价量**：Yahoo chart 约 **$93.97（+3.87%）**（第五档约 +3.21% / $93.37：**涨幅再扩**）。
   - **Intel × Oracle（续）**：GNews `INTC_oracle` 本窗 **0**；无本窗新 BusinessWire/8-K → 标「续」，**不抬 material_new**。INTC 本窗 submissions **0** 新申报。
   - **Classiq（续）**：GNews `INTC_classiq` **15:33** Dealroom「5th-largest Talpiot exit」媒体旁注；Yahoo **14:57** IonQ/Rigetti 量子股跟涨叙事转述 ~$2.3B——相对盘后官方 definitive agreement（金额官方未披露、2027H1）**无新官方金额/监管硬变更** → 标「续」。Yahoo **14:46** CoinDesk「Intel, Oracle, IBM…OKX–ICE tokenized stock」旁注（非 Classiq/Oracle 主线）。财报仍 **10/29 盘后**。**无新 EDGAR。**
2. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **除息日价量（续）**：
   - **价量**：Yahoo chart 约 **$8.93（+3.76%）**（第五档约 +3.59% / $8.915：**涨幅略扩**；含除息效应，未拆分）。
   - **除息（续，今日）**：ADR record **10/27**、gross 约 **$0.0337**/ADR、支付约 **11/10**（Citi DR / MarketBeat）；Helsinki 普通股 record **10/27**、€0.03（Nokia IR）。**除息本身按例程通常不算 material_new。**
   - **LTTS / IndeRes / AI-RAN（续）**：GNews `NOK_earn` 本窗 **0**；Yahoo 个股 RSS **0**。GNews `NOK` **15:16–15:20** 交易向「AI/earnings story」情绪稿——**无新公司硬事实**。**无新 EDGAR 6-K。**
3. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **Apollo ~$40B GPU 租赁 + 解禁 / Anthropic 叙事（续）+ 价量略收**：
   - **价量**：Yahoo chart 约 **$149.58（+1.82%）**（第五档约 +1.87% / $149.64：**涨幅略收**）。
   - **Apollo / 解禁 / Anthropic-neocloud**：GNews `SPCX` / `SPCX_lockup` 本窗 **0** 新专稿；Yahoo 个股 RSS 3 条为 Anthropic IPO 对比、SpaceX–Tesla 合并叙事、买不买旁注——**无新 8-K / 承诺函变更**。解禁可交易日程无新硬变更。**本窗无新 EDGAR。**
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **本窗安静偏强略扩**：Yahoo chart 约 **$82.62（+2.51%）**（第五档约 +2.18% / $82.34：**涨幅略扩**）。Yahoo/GNews **0** 新公司专稿。**无新 EDGAR。**

#### 选股 / 关注命中（摘要）
5. **【选股】NVDA / AMD / META** · Meta 融资 / NVDA 认购叙事续（Yahoo NVDA **15:05**）；Yahoo：META **$621.81（−1.39%）**、NVDA **$218.17（+1.01%）**、AMD **$562.45（+5.87%）**（相对第五档 AMD 再扩、META 跌幅略扩）。
6. **【选股】TSLA** · Yahoo 约 **$407.65（+4.09%）**；Yahoo/GNews SpaceX–Tesla 合并叙事旁注续（约 14:50–15:24）。
7. **【选股】MU / TSM / CRWV** · Yahoo：MU **$933.76（+3.33%）**、TSM **$438.29（+3.28%）**、CRWV **$59.70（+8.16%）**（芯片/neocloud 续强；Yahoo CRWV **14:52** Crusoe CEO 辩护旁注续）。
8. **【选股】AAPL / MSFT / GOOGL / AMZN** · Yahoo：AAPL **$346.99（+0.90%）**、MSFT **$532.43（−0.03%）**、GOOGL **$323.16（+2.01%）**、AMZN **$253.92（+1.94%）**；Big Tech 本周财报前瞻续。EDGAR：**MSFT PX14A6G ×1**（**15:31**，豁免征集通知，非持仓实质事件）。
9. **【选股】JPM** · EDGAR 例行 **424B2 ×17**（本窗）；Yahoo 约 **$336.16（+0.63%）**。
10. **【选股】XOM / CVX / NEM / CAT** · Yahoo：XOM **$180.07（−2.42%）**、CVX **$228.48（−1.52%）**、NEM **$112.52（+1.93%）**（油价回落压制能源）。EDGAR：**CAT Form 4 ×3**（**15:26–15:27**，内部人申报，不作持仓实质事件）。
11. **【关注】NOK** · 见持仓条（除息日续）。

#### SEC EDGAR（14:34–约 15:39 ET，67/67）
- JPM：424B2 ×17（Accepted **14:39–15:37** ET，例行定价补充；Accepted 以 index 页为准；已排除第五档末 **14:33:35**）。
- CAT：Form 4 ×3（**15:26–15:27** ET）。
- MSFT：PX14A6G ×1（**15:31:22** ET，豁免征集通知）。
- **持仓公司无新申报；无持仓侧 8-K / 6-K。**

### 3. 盘中突发提示
- 持仓侧：**INTC** 约 **+3.9%**——Classiq 媒体续转 / Intel×Oracle 本窗无新硬稿（无金额/无本窗 8-K）→ **续**；等 **10/29**。**NOK** 约 **+3.8%**（**除息日**续；LTTS/AI-RAN 无新硬进展）。**SPCX** 约 +1.8%（Apollo/解禁/Anthropic 叙事续、本窗无新专稿）。**IBKR** 约 +2.5%（安静）。本窗无持仓公司新 EDGAR。
- 宏观：纳指续强、道指转正、油价续软、**10/28 FOMC**；Boeing/Amazon 工程师备忘录等为窗内旁注，**未达重大宏观异动**。
- **推送判定**：`material_new_holding_event=false`（Classiq/Apollo/LTTS/除息/Intel–Oracle 均为续；价量 alone 不够）；`major_macro=false` → **`should_push_user=false`（静默）**。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（峰哥关注 NOK）；Exa 未用；**OBS-038 同周期六次跑旗标**已写，未复用第一～五档正文当新发现。
- 区间可手动重跑；本档为开盘后约第 6 小时（近收盘）；下一档视例程（收盘区间/盘后另计）。

---
来源：SEC EDGAR（submissions + filing index Accepted ET）、CNBC RSS、Fed press RSS、Yahoo 个股 RSS / chart、Google News RSS、WebSearch（Classiq / Oracle / Apollo / NOK 除息核验）、Citi DR / Nokia IR（除息）。Finnhub 本档不可用；Exa 未用。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-27 约 14:34 ET（02:34 HKT 10/28）· 定时 · 盘中新闻 · 第五档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第五档**盘中；slot=`fifth ~14:34 ET / 02:34 HKT 10/28`；**接第四档**；**OBS-038 同周期五次跑旗标**）
时间窗（美东）：**2026-10-27 13:36 – 约 14:34 ET**（港时 01:36 – 约 02:34 HKT 10/28；接第四档终点 ≈ 13:36 ET；触发 UTC `2026-10-27T18:34:13.648Z`）
行情状态：指数/油价/持仓以 Yahoo Finance chart 为准（取样约 **02:40 HKT 10/28 / ~14:40 ET 10/27**）；第一～四档与盘前已报事项只写「续」；**不复用第一～四档新闻正文当本窗新发现**，本窗条目均重新拉源判定。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…`）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected**（`connected=false`、`positions=[]`、port 4001；02:36 HKT 再验）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1；快照后若有成交股数可能不准）；选股复用 GitHub main `stock_picks.json`（64）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebSearch/公开稿为主（**Exa MCP 429，未用**）
- SEC EDGAR ✅：13:36 ET 起申报，**67/67 读取成功**，本窗 **24** 份（**JPM 424B2 ×24**；Accepted 以 index 页为准，13:38:18–14:33:35 ET；已排除第四档末条 13:36:07）；**无 8-K / 6-K / 10-Q / 非例行**；持仓四标的 **0**
- 公开 RSS ✅：CNBC Top 11 / Markets 0 / Economy 0 / Tech 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo Finance 午后口径、CNBC「Intel's latest deal」评论续核、Yahoo chart 报价（约 02:40 HKT）；WebSearch 核验 Classiq / NOK 除息 / Apollo / Intel–Oracle；Exa 429 跳过

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；引擎峰哥关注 watch=NOK，Mac mini HMAC 可读）。

### 1. 宏观
1. **三大指数午后续温和（相对第四档略收，仍非大幅波动）**：Yahoo chart 约 14:40 ET：道指 **$52355.95（-0.01%）**、标普 **$7716.70（+0.52%）**、纳指 **$26458.74（+1.11%）**（相对第四档约 +0.04% / +0.58% / +1.17%：**道指转微负、标普/纳指涨幅略收**）。CNBC Top **14:27**「S&P 500 rises as chip stocks gain for a second day, oil prices ease」；**14:35**「What's behind the AI trade comeback — plus, our take on Intel's latest deal」（评论向，非新公司硬事实）。驱动续：芯片/AI、油价回落、**FOMC 两日会进行中（决议 10/28）**。**幅度仍温和，不作重大宏观异动。**
2. **油价续软（续）**：Yahoo futures 约：WTI **$99.84（-1.89%）**、Brent **$109.38（-1.23%）**（相对第四档约 −1.72% / −1.06%：跌幅略扩）。GNews oil **13:40–14:04**（Aramco 欧折价、原油期货回落、AAA 汽油旁注）——相对盘前/第一～四档「油价自高位回落」为续。
3. **利率 / Fed（续）**：Yahoo ^TNX 约 **$4.995（+0.18%）**；FOMC **10/28** 决议日将近；Fed press_all 本窗 **0**。GNews Fed/FOMC **13:45–14:14**（持稳预期、Warsh 新闻发布会预告旁注、PBS「5 things to watch」）——与第一～四档同题续热；**不作突发政策冲击。**
4. **VIX / 情绪**：Yahoo VIX 约 **$17.75（-3.48%）**（相对第四档约 $17.76 / −3.43%：波动仍回落、基本持平）。
5. **AI / 融资叙事（续）**：Meta 融资 / NVDA·AMD 认购叙事续（GNews META **13:43–14:21**「Nvidia…Meta's Muse」「Meta eyes…$97.5 billion」；Yahoo NVDA **14:08**）——均为第一～四档已报主线续发；Anthropic IPO 串题（Yahoo SPCX **14:20–14:32**）续热。**不复述为新宏观冲击**。
6. **企业旁注（非股票池主线）**：CNBC Top Honda 对加 50% 汽车关税警告（**13:53**，第四档已旁注续发）；Oracle 整合 ChatGPT/Codex（**13:36** 边界续）；Workforce Executive Summit AI 旁注（**14:21**）；早盘消费者韧性评论（**14:12**）——不进主线。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **Classiq（续）+ Intel×Oracle 软协作稿（续，无金额/无本窗 8-K）+ 财报前价量略收**：
   - **价量**：Yahoo chart 约 **$93.37（+3.21%）**（第四档约 +3.52% / $93.66：**涨幅略收**）。
   - **Intel × Oracle（续）**：第三/四档已报 BusinessWire / Oracle AI World 联合稿（多年期 Xeon/OCI 扩容**计划**，无合同金额、无本窗 8-K）。本窗 GNews `INTC_oracle` **0**；CNBC **14:11/14:35**「our take on Intel's latest deal」为评论续发——**仍无金额/监管/条款硬变更** → 标「续」，**不抬 material_new**。INTC 本窗 submissions **0** 新申报。
   - **Classiq（续）**：GNews `INTC_classiq` 本窗 **0**；WebSearch 核验官方 definitive agreement（金额官方未披露、媒体 ~$2.3B、2027H1）无新官方金额/监管硬变更 → 标「续」。GNews INTC **14:13** CoinDesk「Intel, Oracle, IBM…OKX–ICE tokenized stock」旁注（非 Classiq/Oracle 主线）。财报仍 **10/29 盘后**。**无新 EDGAR。**
2. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **除息日价量（续）**：
   - **价量**：Yahoo chart 约 **$8.915（+3.59%）**（第四档约 +3.53% / $8.91：**价位持平、涨幅微扩**；含除息效应，未拆分）。
   - **除息（续，今日）**：ADR record **10/27**、gross 约 **$0.0337**/ADR、支付约 **11/10**（Citi DR / MarketBeat）；Helsinki 普通股 record **10/27**、€0.03（Nokia IR）。**除息本身按例程通常不算 material_new。**
   - **LTTS / IndeRes / AI-RAN（续）**：GNews `NOK` / `NOK_earn` 本窗 **0**；Yahoo 个股 RSS **0**。第四档 GS 目标价旁注无新硬跟进。**无新 EDGAR 6-K。**
3. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **Apollo ~$40B GPU 租赁 + 解禁 / Anthropic 叙事（续）+ 价量略收**：
   - **价量**：Yahoo chart 约 **$149.64（+1.87%）**（第四档约 +1.95% / $149.76：**涨幅略收**）。
   - **Apollo / 解禁 / Anthropic-neocloud**：GNews `SPCX` / `SPCX_lockup` 本窗 **0** 新专稿；Yahoo 个股 RSS 3 条为 Anthropic IPO 指引串题、Micron/Musk 记忆体旁注——**无新 8-K / 承诺函变更**。解禁可交易日程无新硬变更。公开检索见 Pimco 参与 Apollo 包切片旁注（同 ~$40B 承诺主线续发，非本窗新 8-K）→ 标「续」。**本窗无新 EDGAR。**
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **本窗安静偏强略收**：Yahoo chart 约 **$82.34（+2.18%）**（第四档约 +2.38% / $82.51：**涨幅略收**）。Yahoo/GNews **0** 新公司专稿；第四档 Rothschild 目标价旁注无新硬跟进。**无新 EDGAR。**

#### 选股 / 关注命中（摘要）
5. **【选股】NVDA / AMD / META** · Meta 融资 / NVDA·AMD 认购叙事续（GNews META **13:43–14:21**；Yahoo NVDA **14:08**）；Yahoo：META **$622.49（-1.28%）**、NVDA **$217.54（+0.72%）**、AMD **$559.54（+5.32%）**（相对第四档 META 跌幅略扩、AMD 仍强）。
6. **【选股】TSLA** · Yahoo 约 **$406.31（+3.75%）**；GNews ARK 长期目标 / SpaceX–Tesla 合并叙事旁注续（约 13:55–14:34）。
7. **【选股】MU / TSM / CRWV** · Yahoo：MU **$932.00（+3.13%）**、TSM **$437.35（+3.06%）**、CRWV **$59.77（+8.30%）**（芯片/neocloud 续强；Yahoo CRWV **14:21** Crusoe CEO「neocloud selloff overblown」旁注）。
8. **【选股】AAPL / MSFT / GOOGL / AMZN** · Yahoo：AAPL **$345.83（+0.56%）**、MSFT **$530.69（-0.36%）**、GOOGL **$321.75（+1.56%）**、AMZN **$254.06（+2.00%）**；Big Tech 本周财报前瞻续。
9. **【选股】JPM** · EDGAR 例行 **424B2 ×24**（本窗）；Yahoo 约 **$336.33（+0.69%）**。
10. **【选股】XOM / CVX / NEM** · Yahoo：XOM **$180.60（-2.14%）**、CVX **$228.61（-1.47%）**、NEM **$112.06（+1.51%）**（油价回落压制能源）。
11. **【关注】NOK** · 见持仓条（除息日续）。

#### SEC EDGAR（13:36–约 14:34 ET，67/67）
- JPM：424B2 ×24（Accepted **13:38:18, 13:38:34, 13:40:48, …, 14:23:48, 14:31:33, 14:33:35** ET，例行定价补充；Accepted 以 index 页为准；已排除第四档末 **13:36:07**）。
- **持仓公司无新申报；无 8-K / 6-K / 非例行。**

### 3. 盘中突发提示
- 持仓侧：**INTC** 约 **+3.2%**——Intel×Oracle 联合稿本窗仅评论续发（无金额/无本窗 8-K，偏软）→ **续**；Classiq 无新硬进展，等 **10/29**。**NOK** 约 **+3.6%**（**除息日**续；LTTS/AI-RAN 无新硬进展）。**SPCX** 约 +1.9%（Apollo/解禁/Anthropic 叙事续、本窗无新专稿）。**IBKR** 约 +2.2%（安静）。本窗无持仓公司新 EDGAR。
- 宏观：纳指续强、道指微负、油价续软、**10/28 FOMC**；Meta/NVDA 融资与 Anthropic IPO 串题为窗内旁注，**未达重大宏观异动**。
- **推送判定**：`material_new_holding_event=false`（Intel–Oracle 无新硬变更标续；Classiq/Apollo/LTTS/除息均为续；价量 alone 不够）；`major_macro=false` → **`should_push_user=false`（静默）**。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（峰哥关注 NOK）；Exa 429 未用；**OBS-038 同周期五次跑旗标**已写，未复用第一～四档正文当新发现。
- 区间可手动重跑；本档为开盘后约第 5 小时；下一档视例程。

---
来源：SEC EDGAR（submissions + filing index Accepted ET）、CNBC RSS、Fed press RSS、Yahoo 个股 RSS / chart、Google News RSS、WebSearch（Classiq / Oracle / Apollo / NOK 除息核验）、Citi DR / Nokia IR（除息）。Finnhub 本档不可用；Exa 429。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-27 约 13:36 ET（01:36 HKT 10/28）· 定时 · 盘中新闻 · 第四档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第四档**盘中；slot=`fourth ~13:36 ET / 01:36 HKT 10/28`；**接第三档**；**OBS-038 同周期四次跑旗标**）
时间窗（美东）：**2026-10-27 12:37 – 约 13:36 ET**（港时 00:37 – 约 01:36 HKT 10/28；接第三档终点 ≈ 12:37 ET；触发 UTC `2026-10-27T17:36:54.157Z`）
行情状态：指数/油价/持仓以 Yahoo Finance chart 为准（取样约 **01:40 HKT 10/28 / ~13:40 ET 10/27**）；第一～三档与盘前已报事项只写「续」；**不复用第一～三档新闻正文当本窗新发现**，本窗条目均重新拉源判定。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…`）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected**（`connected=false`、`positions=[]`、port 4001；01:38 HKT 再验）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1；快照后若有成交股数可能不准）；选股复用 GitHub main `stock_picks.json`（64）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebSearch/公开稿为主（**Exa MCP 429，未用**）
- SEC EDGAR ✅：12:37 ET 起申报，**67/67 读取成功**，本窗 **6** 份（**JPM 424B2 ×6**；Accepted 以 index 页为准，12:48:06–13:36:07 ET）；**无 8-K / 6-K / 10-Q / 非例行**；持仓四标的 **0**
- 公开 RSS ✅：CNBC Top 8 / Markets 2 / Economy 0 / Tech 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo Finance / Reuters / WSJ / FXEmpire 午后口径、BusinessWire/Oracle/Intel 新闻室（Intel×Oracle 续核）、Yahoo chart 报价（约 01:40 HKT）；WebSearch 核验 Classiq / NOK 除息 / Apollo / Intel–Oracle；Exa 429 跳过

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；引擎峰哥关注 watch=NOK，Mac mini HMAC 可读）。

### 1. 宏观
1. **三大指数午后续温和偏强（新口径相对第三档，仍非大幅波动）**：Yahoo chart 约 13:40 ET：道指 **$52382.60（+0.04%）**、标普 **$7720.92（+0.58%）**、纳指 **$26475.56（+1.17%）**（相对第三档约 +0.02% / +0.59% / +1.20%：**道指仍近平略扩、标普/纳指基本持平略收**）。CNBC Top **13:16**「S&P 500 rises as chip stocks gain for a second day, oil prices ease」；Yahoo/FXEmpire 午后：芯片续推、**FOMC 两日会进行中（决议 10/28）**、本周 Big Tech 财报前瞻。**幅度仍温和，不作重大宏观异动。**
2. **油价续软（续）**：Yahoo futures 约：WTI **$100.01（−1.72%）**、Brent **$109.57（−1.06%）**（相对第三档约 −1.91% / −1.24%：跌幅略收）。GNews oil **13:29**「US Equity Indexes Rise… While Crude Oil Drops」。相对盘前/第一～三档「油价自高位回落」为续。
3. **利率 / Fed（续）**：Yahoo ^TNX 约 **$4.990（+0.08%）**；FOMC **10/28** 决议日将近；Fed press_all 本窗 **0**。GNews Fed/FOMC 本窗多条前瞻（Investopedia **13:07**、IBD hawkish signals **12:49**、Yahoo TS Lombard 终端利率旁注 **13:28**）——与第一～三档同题续热；市场仍偏周三持稳、十二月加息定价旁注。**不作突发政策冲击。**
4. **VIX / 情绪**：Yahoo VIX 约 **$17.76（−3.43%）**（相对第三档约 $17.55 / −4.57%：波动仍回落、幅度略收）。
5. **AI / 融资叙事（续）**：Anthropic IPO 口径续热（CNBC Top **13:26**「speculative fiction or generational moment」）；Meta 融资 / AMD·NVDA 认购叙事续（GNews META **12:45–13:21**；Yahoo NVDA/AMD 串题）——均为第一～三档已报主线续发，**不复述为新宏观冲击**。
6. **企业旁注（非股票池主线）**：CNBC Top Honda 对加 50% 汽车关税警告（**13:35**）；Oracle 整合 ChatGPT/Codex 并扩云端芯片阵容（**13:36**，与第三档同题续发）；midday movers SoFi/Pentair 等（**13:02**）；Boeing 737 提产叙事为早前已报旁注——不进主线。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **Classiq（续）+ Intel×Oracle 软协作稿（续，无金额/无本窗 8-K）+ 财报前价量**：
   - **价量**：Yahoo chart 约 **$93.66（+3.52%）**（第三档约 +3.59% / $93.72：**涨幅略收、价位基本持平**）。
   - **Intel × Oracle（续）**：第三档已报 BusinessWire / Oracle AI World 联合稿（多年期 Xeon/OCI 扩容**计划**，无合同金额、无本窗 8-K）。本窗 GNews `INTC_oracle` **12:38** Investing.com 转载、公开新闻室同稿续发——**仍无金额/监管/条款硬变更** → 标「续」，**不抬 material_new**。INTC 本窗 submissions **0** 新申报。
   - **Classiq（续）**：GNews `INTC_classiq` **13:20** World Israel News 等媒体 ~$2.3B 转载；相对盘后官方 definitive agreement（金额官方未披露、2027H1）——**无新官方金额披露、无新监管/条款硬变更** → 标「续」。GNews INTC **13:21** StockStory 半导体板块涨幅旁注、**12:41** Finbold 价预旁注记来源。财报仍 **10/29 盘后**。**无新 EDGAR。**
2. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **除息日价量（续）**：
   - **价量**：Yahoo chart 约 **$8.91（+3.53%）**（第三档约 +3.47% / $8.91：**价位持平、涨幅微扩**；含除息效应，未拆分）。
   - **除息（续，今日）**：ADR record **10/27**、gross 约 **$0.0337**/ADR、支付约 **11/10**（Citi DR / MarketBeat）；Helsinki 普通股 record **10/27**、€0.03（Nokia IR）。**除息本身按例程通常不算 material_new。**
   - **LTTS / IndeRes / AI-RAN（续）**：GNews `NOK` / `NOK_earn` 本窗 **0**；Yahoo 个股 RSS **0**。第三档 GS 目标价旁注无新硬跟进。**无新 EDGAR 6-K。**
3. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **Apollo ~$40B GPU 租赁 + 解禁 / Anthropic 叙事（续）+ 价量略收**：
   - **价量**：Yahoo chart 约 **$149.76（+1.95%）**（第三档约 +2.52% / $150.60：**涨幅回落**）。
   - **Apollo / 解禁 / Anthropic-neocloud**：GNews `SPCX` / `SPCX_lockup` 本窗 **0** 新专稿；Yahoo 个股 RSS 3 条为 Alphabet–Anthropic 股东旁注、Tesla/ARK、United Starlink 串题——**无新 8-K / 承诺函变更**。解禁可交易日程无新硬变更。**本窗无新 EDGAR。**
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **本窗安静偏强**：Yahoo chart 约 **$82.51（+2.38%）**（第三档约 +2.17% / $82.34）。Yahoo/GNews **0** 新公司专稿；第三档 Rothschild 目标价旁注无新硬跟进。**无新 EDGAR。**

#### 选股 / 关注命中（摘要）
5. **【选股】NVDA / AMD / META** · Meta 融资 / AMD·NVDA 认购叙事续（GNews META **12:45–13:21**；Yahoo AMD **12:44**）；Yahoo：META **$623.20（−1.17%）**、NVDA **$217.75（+0.81%）**、AMD **$560.04（+5.41%）**（相对第三档 AMD 约 +5.15% 再扩；META 跌幅略扩）。
6. **【选股】TSLA** · Yahoo 约 **$406.50（+3.80%）**；GNews Robotaxi / SpaceX–Tesla 董事会叙事旁注续（约 12:46–13:36）。
7. **【选股】MU / TSM / CRWV** · Yahoo：MU **$932.89（+3.23%）**、TSM **$437.38（+3.07%）**、CRWV **$59.37（+7.57%）**（芯片/neocloud 续强；MU Yahoo **13:00** 爱达荷社区投资旁注）。
8. **【选股】AAPL / MSFT / GOOGL / AMZN** · Yahoo：AAPL **$346.01（+0.61%）**、MSFT **$532.44（−0.03%）**、GOOGL **$321.53（+1.49%）**、AMZN **$253.24（+1.66%）**；Big Tech 本周财报前瞻续。
9. **【选股】JPM** · EDGAR 例行 **424B2 ×6**（本窗）；Yahoo 约 **$336.49（+0.73%）**。
10. **【选股】XOM / CVX / NEM** · Yahoo：XOM **$180.55（−2.16%）**、CVX **$228.16（−1.66%）**、NEM **$112.22（+1.65%）**（油价回落压制能源）。
11. **【关注】NOK** · 见持仓条（除息日续）。

#### SEC EDGAR（12:37–约 13:36 ET，67/67）
- JPM：424B2 ×6（Accepted **12:48:06**、**13:00:57**、**13:16:31**、**13:28:25**、**13:34:45**、**13:36:07** ET，例行定价补充；Accepted 以 index 页为准）。
- **持仓公司无新申报；无 8-K / 6-K / 非例行。**

### 3. 盘中突发提示
- 持仓侧：**INTC** 约 **+3.5%**——Intel×Oracle 联合稿本窗仅转载续发（无金额/无本窗 8-K，偏软）→ **续**；Classiq 续转，等 **10/29**。**NOK** 约 **+3.5%**（**除息日**续；LTTS/AI-RAN 无新硬进展）。**SPCX** 约 +2.0%（Apollo/解禁/Anthropic 叙事续、本窗无新专稿）。**IBKR** 约 +2.4%（安静）。本窗无持仓公司新 EDGAR。
- 宏观：纳指续强、道指近平、油价续软、**10/28 FOMC**；Anthropic/Meta 融资与 Honda/Oracle 云芯片阵容为窗内旁注，**未达重大宏观异动**。
- **推送判定**：`material_new_holding_event=false`（Intel–Oracle 无新硬变更标续；Classiq/Apollo/LTTS/除息均为续；价量 alone 不够）；`major_macro=false` → **`should_push_user=false`（静默）**。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（峰哥关注 NOK）；Exa 429 未用；**OBS-038 同周期四次跑旗标**已写，未复用第一～三档正文当新发现。
- 区间可手动重跑；本档为开盘后约第 4 小时；下一档视例程。

---
来源：SEC EDGAR（submissions + filing index Accepted ET）、CNBC RSS、Fed press RSS、Yahoo 个股 RSS / chart、Google News RSS、Reuters/WSJ/FXEmpire 午后口径、BusinessWire / Oracle / Intel 新闻室（Intel×Oracle 续核）、Citi DR / Nokia IR（除息）、WebSearch。Finnhub 本档不可用；Exa 429。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-27 约 12:37 ET（00:37 HKT 10/28）· 定时 · 盘中新闻 · 第三档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第三档**盘中；slot=`third ~12:37 ET / 00:37 HKT 10/28`；**接第二档**；**OBS-038 同周期三次跑旗标**）
时间窗（美东）：**2026-10-27 11:40 – 约 12:37 ET**（港时 23:40 10/27 – 约 00:37 HKT 10/28；接第二档终点 ≈ 11:40 ET；触发 UTC `2026-10-27T16:37:45.291Z`）
行情状态：指数/油价/持仓以 Yahoo Finance chart 为准（取样约 **00:41 HKT 10/28 / ~12:41 ET 10/27**）；第一/二档与盘前已报事项只写「续」；**不复用第一/二档新闻正文当本窗新发现**，本窗条目均重新拉源判定。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…`）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected**（`connected=false`、`positions=[]`、port 4001；00:40 HKT 再验）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1；快照后若有成交股数可能不准）；选股复用 GitHub main `stock_picks.json`（64）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebSearch/公开稿为主（**Exa MCP 429，未用**）
- SEC EDGAR ✅：11:40 ET 起申报，**67/67 读取成功**，本窗 **2** 份（**JPM 424B2 ×2**；Accepted 以 index 页为准，11:43:36–12:31:09 ET）；**无 8-K / 6-K / 10-Q / 非例行**；持仓四标的 **0**
- 公开 RSS ✅：CNBC Top 12 / Markets 1 / Economy 2 / Tech 2；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo Finance / AP / WSJ / Reuters 午盘口径、BusinessWire/Oracle 新闻室（Intel×Oracle）、Yahoo chart 报价（约 00:41 HKT）；WebSearch 核验 Classiq / NOK 除息 / Apollo / Intel–Oracle；Exa 429 跳过

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；引擎峰哥关注 watch=NOK，Mac mini HMAC 可读）。

### 1. 宏观
1. **三大指数午盘续温和偏强（新口径相对第二档，仍非大幅波动）**：Yahoo chart 约 12:41 ET：道指 **$52372.26（+0.02%）**、标普 **$7721.75（+0.59%）**、纳指 **$26482.57（+1.20%）**（相对第二档约 +0.21% / +0.61% / +1.08%：**道指涨幅回落近平，标普略收、纳指再扩**）。AP 约正午：道指约 +98 点 / +0.2%、标普约 +0.7%、纳指约 +1.3%；Yahoo live / CNBC Top **12:19**「S&P 500 rises as chip stocks gain… oil prices ease」；Reuters GNews **12:35**「Wall St rises as AI momentum holds…」。驱动续：AI/半导体、油价回落、**FOMC 两日会进行中（决议 10/28）**。**幅度仍温和，不作重大宏观异动。**
2. **油价续软（续）**：Yahoo futures 约：WTI **$99.82（−1.91%）**、Brent **$109.37（−1.24%）**（相对第二档约 −1.54% / −1.10%：WTI 跌幅略扩）。WSJ live / Barchart：Brent 仍约 $109 一带、航运/伊朗叙事旁注续。相对盘前/第一二档「油价自高位回落」为续。
3. **利率 / Fed（续）**：Yahoo ^TNX 约 **$4.993（+0.14%）**；FOMC **10/28** 决议日将近；Fed press_all 本窗 **0**。CNBC Top **11:52**「Fed expected to hold… Warsh may point way to more hikes」；Economy **11:51**「Fed rate hikes are coming, but not this week: CNBC survey」；GNews Fed/FOMC 续（Axios / BNY）——与第一二档同题续热；CME 等口径仍偏持稳（Yahoo live）。**不作突发政策冲击。**
4. **VIX / 情绪**：Yahoo VIX 约 **$17.55（−4.57%）**（相对第二档约 $17.60 / −4.30%：波动续回落）。
5. **AI / 融资叙事（续）**：Anthropic S-1 / IPO 时间线（Yahoo SPCX 串题约 **11:54**「could start trading as soon as Nov. 16」）、Meta ~$95B/$100B 融资叙事（GNews META **11:52**）与芯片情绪续推纳指——均为第一二档已报主线续发，**不复述为新宏观冲击**。
6. **企业旁注（非股票池主线）**：CNBC Top Boeing 称 737 Max 至 2027 末前不显著提产 → 股价约 −9%（**11:45**）；Honda 对加关税警告（**11:48**）；Oracle 整合 ChatGPT/Codex 并扩云端芯片阵容（**12:28**）；Ripple×Robinhood RLUSD（**12:35**）；Lula 巴西选情（**12:12**）——不进主线。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **Classiq（续）+ 窗内新：与 Oracle 多年期 Xeon/OCI 扩容协作稿 + 财报前价量再扩**：
   - **价量**：Yahoo chart 约 **$93.72（+3.59%）**（第二档约 +2.97% / $93.16：**涨幅再扩**）。
   - **Intel × Oracle（窗内新稿，软协作）**：Yahoo 个股 RSS / StockTitan / StreetInsider 约 **12:00–12:01 ET**；BusinessWire / Oracle AI World（拉斯维加斯）联合稿：宣布**计划**多年期协作，扩大 OCI 上 Intel Xeon 算力（企业应用 / agentic AI / 推理）；含规划中的 OCI X14（基于下一代服务器处理器 Diamond Rapids）、AMX FP8/FP16/BF16 与 APX 等能力表述；强调路线图与产能协调。文稿大量 forward-looking /「intended」「plans」措辞；**未披露合同金额、未伴本窗新 8-K**（INTC 近期 submissions 无本窗新申报）。相对 Classiq definitive 级硬事实：**记为窗内新公司稿，但偏软协作意向 → 本档不抬 `material_new_holding_event`**。
   - **Classiq（续）**：GNews `INTC_classiq` 本窗 **0**；媒体 ~$2.3B / 2027H1 口径相对盘后官方 definitive agreement——**无新官方金额披露、无新监管/条款硬变更** → 标「续」。GNews 另有 NVIDIA CPU 叙事旁注（**11:54**）、分析师升级情绪稿（**12:36**）记来源。财报仍 **10/29 盘后**。**无新 EDGAR。**
2. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **除息日价量（续）+ 分析师目标价旁注**：
   - **价量**：Yahoo chart 约 **$8.91（+3.47%）**（第二档约 +2.71% / $8.84：**涨幅再扩**；含除息效应，未拆分）。
   - **除息（续，今日）**：ADR record **10/27**、gross 约 **$0.0337**/ADR、支付约 **11/10**（Citi DR / MarketBeat）；Helsinki 普通股 record **10/27**、€0.03（Nokia IR）。**除息本身按例程通常不算 material_new。**
   - **LTTS / IndeRes / AI-RAN（续）**：GNews `NOK_earn` 本窗 **0**；Yahoo 个股 RSS **0**。GNews `NOK` **12:17** ad-hoc「Goldman Sachs lifts target… EUR 8.80」——**分析师目标价，不作公司硬事件**。**无新 EDGAR 6-K。**
3. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **Apollo ~$40B GPU 租赁 + 解禁 / Anthropic 叙事（续）+ 价量再扩**：
   - **价量**：Yahoo chart 约 **$150.60（+2.52%）**（第二档约 +1.85% / $149.62：**涨幅再扩**）。
   - **Apollo / 解禁 / Anthropic-neocloud**：GNews `SPCX` / `SPCX_lockup` 本窗 **0** 新专稿；Yahoo 个股 RSS 多为同窗杂讯串题（小型航天股反弹、Anthropic IPO 时间线、Starlink/乌克兰卫星等）——**无新 8-K / 承诺函变更**。解禁可交易日程无新硬变更。**本窗无新 EDGAR。**
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **本窗安静偏强 + 目标价旁注**：Yahoo chart 约 **$82.34（+2.17%）**（第二档约 +1.87%）。GNews **12:29** ad-hoc「Rothschild lifts target… USD 94」——**分析师目标价，不作公司硬事件**。Yahoo 个股 RSS **0**。**无新 EDGAR。**

#### 选股 / 关注命中（摘要）
5. **【选股】NVDA / AMD / META** · Meta 融资 / AMD 扩 AI 基建叙事续（GNews META **11:52–12:17**）；Yahoo：META **$624.90（−0.90%）**、NVDA **$217.93（+0.89%）**、AMD **$558.65（+5.15%）**（相对第二档 AMD 约 +4.82% 再扩）。Oracle 多芯片阵容（Yahoo NVDA **12:00**）为云厂商侧旁注。
6. **【选股】TSLA** · Yahoo 约 **$405.23（+3.48%）**；GNews 盈利下滑仍撑股价 / SpaceX–Tesla 合并叙事旁注续（约 12:17–12:38）。
7. **【选股】MU / TSM / CRWV** · Yahoo：MU **$929.63（+2.87%）**、TSM **$436.54（+2.87%）**、CRWV **$59.15（+7.18%）**（芯片/neocloud 续强；Yahoo CRWV **11:43** Oppenheimer 债市评论旁注）。
8. **【选股】AAPL / MSFT / GOOGL** · Yahoo：AAPL **$346.23（+0.67%）**、MSFT **$532.75（+0.03%）**、GOOGL **$321.60（+1.52%）**；MSFT 财报前瞻（Yahoo **12:08**）与 Big Tech 本周财报续。
9. **【选股】JPM** · EDGAR 例行 **424B2 ×2**（本窗）；Yahoo 约 **$336.18（+0.64%）**。
10. **【选股】XOM / CVX / NEM** · Yahoo：XOM **$180.84（−2.00%）**、CVX **$228.07（−1.70%）**、NEM **$112.50（+1.91%）**（油价回落压制能源）。
11. **【关注】NOK** · 见持仓条（除息日续 + GS 目标价旁注）。

#### SEC EDGAR（11:40–约 12:37 ET，67/67）
- JPM：424B2 ×2（Accepted **11:43:36**、**12:31:09** ET，例行定价补充；Accepted 以 index 页为准）。
- **持仓公司无新申报；无 8-K / 6-K / 非例行。**

### 3. 盘中突发提示
- 持仓侧：**INTC** 约 **+3.6%**——**窗内新** Oracle AI World 联合稿（多年期 Xeon/OCI 扩容**计划**，无金额/无本窗 8-K，偏软）；Classiq 续转，等 **10/29**。**NOK** 约 **+3.5%**（**除息日**续；LTTS/AI-RAN 无新硬进展；GS 目标价旁注）。**SPCX** 约 +2.5%（Apollo/解禁/Anthropic 叙事续、本窗无新专稿）。**IBKR** 约 +2.2%（Rothschild 目标价旁注）。本窗无持仓公司新 EDGAR。
- 宏观：纳指续强、道指近平、油价续软、**10/28 FOMC**；Boeing/Oracle 云芯片阵容等为窗内企业旁注，**未达重大宏观异动**。
- **推送判定**：`material_new_holding_event=false`（Intel–Oracle 为窗内新官方协作稿但偏软意向、无金额/无 8-K，未达 Classiq definitive 级硬事件；Classiq/Apollo/LTTS/除息均为续；分析师目标价与价量 alone 不够）；`major_macro=false` → **`should_push_user=false`（静默）**。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（峰哥关注 NOK）；Exa 429 未用；**OBS-038 同周期三次跑旗标**已写，未复用第一/二档正文当新发现。
- 区间可手动重跑；本档为开盘后约第 3 小时；下一档视例程。

---
来源：SEC EDGAR（submissions + filing index Accepted ET）、CNBC RSS、Fed press RSS、Yahoo 个股 RSS / chart / live、Google News RSS、AP/WSJ/Reuters 午盘口径、BusinessWire / Oracle 新闻室（Intel×Oracle）、Citi DR / Nokia IR（除息）、WebSearch。Finnhub 本档不可用；Exa 429。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-27 约 11:40 ET（23:40 HKT）· 定时 · 盘中新闻 · 第二档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第二档**盘中；slot=`second ~11:40 ET / 23:40 HKT`；**接第一档**，OBS-038 同周期二次跑）
时间窗（美东）：**2026-10-27 10:45 – 约 11:40 ET**（港时 22:45 – 约 23:40 HKT；接第一档终点 ≈ 10:45 ET；触发 UTC `2026-10-27T15:39:19.113Z`）
行情状态：指数/油价/持仓以 Yahoo Finance chart 为准（取样约 **23:42 HKT / ~11:42 ET**）；第一档已报事项只写「续」；**不复用第一档新闻正文当本窗新发现**，本窗条目均重新拉源判定。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…`）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected**（`connected=false`、`positions=[]`、port 4001）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1；快照后若有成交股数可能不准）；选股复用 GitHub main `stock_picks.json`（64）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebSearch/公开稿为主（**Exa MCP 429，未用**）
- SEC EDGAR ✅：10:45 ET 起申报，**67/67 读取成功**，本窗 **12** 份（**JPM 424B2 ×12**；Accepted 以 index 页为准，10:48:14–11:34:40 ET）；**无 8-K / 6-K / 10-Q / 非例行**；持仓四标的 **0**
- 公开 RSS ✅：CNBC Top 7 / Markets 1 / Economy 0 / Tech 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo Finance live / AP / Seeking Alpha / WSJ live 午盘口径、Yahoo chart 报价（约 23:42 HKT）；WebSearch 核验 Classiq / NOK 除息 / Apollo；Exa 429 跳过

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；引擎峰哥关注 watch=NOK，Mac mini HMAC 可读）。

### 1. 宏观
1. **三大指数午盘转偏强（新口径相对第一档，仍非大幅波动）**：Yahoo chart 约 11:42 ET：道指 **$52469.65（+0.21%）**、标普 **$7723.25（+0.61%）**、纳指 **$26451.37（+1.08%）**（相对第一档约 −0.10% / +0.33% / +0.74%：**道指由微跌翻红，标普与纳指涨幅再扩**）。Yahoo live 约 11:15：道指略偏、标普约 +0.5%、纳指约 +0.9%；AP 约 11:00：标普约 +0.5%、道指约 +0.1%、纳指约 +0.9%；CNBC Top **11:31**「S&P 500 rises as chip stocks gain… oil prices ease」。驱动续：AI/半导体、油价回落、**FOMC 两日会进行中（决议 10/28）**。**幅度仍温和，不作重大宏观异动。**
2. **油价续软（续）**：Yahoo futures 约：WTI **$100.19（−1.54%）**、Brent **$109.52（−1.10%）**（与第一档约 −1.53% / −1.24% 基本持平）。WSJ live：Brent 仍约 $109 一带、航运风险背景续。相对盘前/第一档「油价自高位回落」叙事为续。
3. **利率 / Fed（续）**：Yahoo ^TNX 约 **$4.990（+0.08%）**；FOMC **10/28** 决议日将近；Fed press_all 本窗 **0**。CNBC Top **11:12**「Fed expected to hold… Warsh may point way to more hikes」——与第一档同题续热；CME 等口径仍偏持稳（Yahoo live）。**不作突发政策冲击。**
4. **VIX / 情绪**：Yahoo VIX 约 **$17.60（−4.30%）**（相对第一档约 $17.77 / −3.37%：波动续回落）。
5. **AI / 融资叙事（续）**：Meta ~$95B/$98B 股权融资与 NVDA/AMD 认购规模为第一档已报窗内传播——本窗 GNews/Yahoo 续发 AMD $1B / Meta 超订等标题（约 10:59–11:27），**不复述为新公司事件**。Anthropic S-1 / 芯片情绪续推纳指。
6. **企业旁注（非股票池主线）**：CNBC Top Boeing 称 737 Max 至 2027 末前不显著提产 → 股价约 −9%（**11:28**）；UPS 季报超预期并上调全年指引（**11:29**）；Costco 动能评论（**11:27**）——不进主线。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **除息日价量（续）**：
   - **价量**：Yahoo chart 约 **$8.84（+2.71%）**（第一档约 +2.26% / $8.80：**涨幅略扩**；含除息效应，未拆分）。
   - **除息（续，今日）**：ADR record **10/27**、gross 约 **$0.0337**/ADR、支付约 **11/10**（Citi DR / MarketBeat）；Helsinki 普通股 ex **10/26**、record **10/27**、€0.03（Nokia IR）。**除息本身按例程通常不算 material_new。**
   - **LTTS 五年印度 R&D/ODC、IndeRes、AI-RAN**：GNews `NOK` / `NOK_earn` 本窗命中 **0**；Yahoo 个股 RSS 3 条为 ADR 泛欧摘要 / 光学股评论 / 企业转型名单旁注——**无新公司硬进展 → 续**。**无新 EDGAR 6-K。**
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **Apollo ~$40B GPU 租赁 + 解禁叙事（续）+ 价量持稳偏强**：
   - **价量**：Yahoo chart 约 **$149.62（+1.85%）**（第一档约 +1.82% / $149.58：基本持平）。
   - **Apollo / 解禁 / Anthropic-neocloud**：Yahoo/GNews `SPCX` / `SPCX_lockup` 本窗命中 **0** 新专稿；无新 8-K / 承诺函变更。解禁可交易日程无新硬变更。**本窗无新 EDGAR。**
3. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **Classiq 最终协议（续）+ 财报前价量再扩**：
   - **价量**：Yahoo chart 约 **$93.16（+2.97%）**（第一档约 +2.43% / $92.66：**涨幅再扩**）。
   - **Classiq（续）**：GNews 约 **11:07** MarketScreener「Intel strengthens… Classiq」等转载；相对盘后官方 definitive agreement（金额官方未披露、媒体约 $2.3B、2027H1）——**无新官方金额披露、无新监管/条款硬变更** → 标「续」，**不算 material_new**。StoneX 重申评级（约 **10:51**）、财报前瞻稿（Yahoo **11:22** Microsoft/Amazon/Intel 本周）记来源。财报仍 **10/29 盘后**。**无新 EDGAR。**
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **本窗安静偏强**：Yahoo chart 约 **$82.10（+1.87%）**（第一档约 +1.15%）。Yahoo/GNews **无**新公司专稿。**无新 EDGAR。**

#### 选股 / 关注命中（摘要）
5. **【选股】NVDA / AMD / META** · Meta 融资超订 / AMD $1B 认购叙事续（Yahoo/GNews 约 10:59–11:27）；Yahoo：META **$624.44（−0.97%）**、NVDA **$217.79（+0.83%）**、AMD **$556.87（+4.82%）**（相对第一档 AMD 约 +3.67% 再扩）。
6. **【选股】TSLA** · Yahoo 约 **$405.37（+3.51%）**；GNews Tesla/SpaceX 合并叙事旁注续（约 10:47）。
7. **【选股】MU / TSM / CRWV** · Yahoo：MU **$924.91（+2.35%）**、TSM **$436.37（+2.83%）**、CRWV **$58.25（+5.54%）**（芯片/neocloud 续强）。
8. **【选股】AAPL / MSFT / GOOGL** · Yahoo：AAPL **$347.26（+0.97%）**、MSFT **$533.90（+0.24%）**、GOOGL **$320.65（+1.22%）**；本周 Big Tech 财报前瞻续。
9. **【选股】JPM** · EDGAR 例行 **424B2 ×12**（本窗）；Yahoo 约 **$336.15（+0.63%）**。
10. **【选股】XOM / CVX / NEM** · Yahoo：XOM **$181.44（−1.68%）**、CVX **$228.56（−1.49%）**、NEM **$112.68（+2.07%）**（油价回落压制能源；Yahoo **11:16** XOM 哈萨克索赔驳回旁注）。
11. **【关注】NOK** · 见持仓条（除息日续）。

#### SEC EDGAR（10:45–11:40 ET，67/67）
- JPM：424B2 ×12（10:48:14–11:34:40 ET，例行定价补充；Accepted 以 index 页为准）。
- **持仓公司无新申报；无 8-K / 6-K / 非例行。**

### 3. 盘中突发提示
- 持仓侧：**NOK** 约 **+2.7%**（**除息日**，续；LTTS/AI-RAN 无新硬进展）；**SPCX** 约 +1.9%（Apollo/解禁/Anthropic 叙事续、本窗无新专稿）；**INTC** 约 +3.0%（Classiq 续转，等 **10/29**）；**IBKR** 约 +1.9%、无新稿。本窗无持仓公司新 EDGAR。
- 宏观：道指翻红、标普/纳指涨幅再扩、油价续软、**10/28 FOMC**；Boeing/UPS 为窗内企业旁注，**未达重大宏观异动**。
- **推送判定**：`material_new_holding_event=false`（持仓侧本窗无新实质公司事件；Classiq/Apollo/LTTS/除息均为续；价量变化 alone 不够）；`major_macro=false` → **`should_push_user=false`（静默）**。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（峰哥关注 NOK）；Exa 429 未用。
- 区间可手动重跑；本档为开盘后约第 2 小时；下一档视例程。

---
来源：SEC EDGAR（submissions + filing index Accepted ET）、CNBC RSS、Fed press RSS、Yahoo 个股 RSS / chart / live、Google News RSS、AP/Seeking Alpha/WSJ live 午盘口径、Citi DR / Nokia IR（除息）、WebSearch。Finnhub 本档不可用；Exa 429。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-27 约 10:45 ET（22:45 HKT）· 定时 · 盘中新闻 · 第一档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日第一档盘中；slot=`first ~10:45 ET / 22:45 HKT`）
时间窗（美东）：**2026-10-27 09:40 – 约 10:45 ET**（港时 21:40 – 约 22:45 HKT；接盘前终点 ≈ 09:40 ET；触发 UTC `2026-10-27T14:44:38.011Z`）
行情状态：指数/油价以 Yahoo Finance 公开盘中 chart + CNBC/Yahoo/Reuters/AP 早盘稿为准（取样约 **22:47 HKT / ~10:47 ET**）；持仓个股涨跌幅引用 Yahoo chart；盘前已报事项只写「续」。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…`）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected**（`connected=false`、`positions=[]`、port 4001）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1；快照后若有成交股数可能不准）；选股复用 GitHub main `stock_picks.json`（64）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebSearch/公开稿为主（**Exa MCP 429，未用**）
- SEC EDGAR ✅：09:40 ET 起申报，**67/67 读取成功**，本窗 **30** 份（**JPM 424B2 ×30**；Accepted 以 index 页为准，09:40:30–10:39:50 ET）；**无 8-K / 6-K / 10-Q / 非例行**；持仓四标的 **0**
- 公开 RSS ✅：CNBC Top 11 / Markets 2 / Economy 0 / Tech 2；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo Finance live / Investing.com / AP / Reuters 开盘稿、Yahoo chart 报价（约 22:47 HKT）；WebSearch 核验 NVDA/AMD→Meta 认购与 NOK 除息口径

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；引擎峰哥关注 watch=NOK，Mac mini HMAC 可读）。

### 1. 宏观
1. **三大指数早盘分化偏温和（新口径，非大幅波动）**：Yahoo chart 约 10:47 ET：道指 **$52311.27（−0.10%）**、标普 **$7702.38（+0.33%）**、纳指 **$26362.71（+0.74%）**。开盘附近 Reuters/Investing：道指约 −0.16%、标普约 +0.30%、纳指约 +0.45%；Yahoo live 约 10:40 ET 口径道指约 −0.1%、标普约 +0.1%、纳指约 +0.4%。驱动：AI/芯片续强、油价回落、**FOMC 两日会已开（决议 10/28）**。**幅度温和，不作重大宏观异动。**
2. **油价续软（续）**：Yahoo futures 约：WTI **$100.20（−1.53%）**、Brent **$109.37（−1.24%）**。媒体旁注中东外交/缓和预期与油价回落（Reuters/CNBC 早盘）；相对盘前「油价自高位回落」叙事为续。
3. **利率 / Fed（续）**：Yahoo ^TNX 约 **$4.997（+0.22%）**；FOMC **10/28** 决议前夜；Fed press_all 本窗 **0**。CNBC Top **10:33 ET**「Fed expected to hold… Warsh may point way to more hikes」——记来源；CME 等口径仍偏持稳（Yahoo live）。**不作突发政策冲击。**
4. **VIX / 情绪**：Yahoo VIX 约 **$17.77（−3.37%）**（波动续回落）。
5. **AI / 融资叙事（续 + 窗内传播）**：Meta ~$95B/$97.5B 股权融资为盘前/周一主线续；本窗 CNBC Top **10:19 ET** 转 NVDA 拟认购约 **$3B**、AMD 约 **$1B**（合计约 $4B）入 Meta 发售（公司新闻/CNBC；NVDA 新闻稿时点偏凌晨，本窗作**窗内传播/确认**，非持仓事件）。Anthropic S-1 / IPO 叙事 Yahoo/CNBC 续热。
6. **企业旁注（非股票池主线）**：CNBC Top Coca-Cola 上调展望（**10:25**）、Boeing 收窄亏损（**09:42**）、JetBlue 展望后约 +19%（**10:08**）——不进主线。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **除息日价量（续）**：
   - **价量**：Yahoo chart 约 **$8.80（+2.26%）**（盘前约 $8.73 / +1.5% → 本窗续偏强；含除息效应，未拆分）。
   - **除息（续，今日）**：ADR record **10/27**、gross 约 **$0.0337**/ADR、支付约 **11/10**（Citi DR / MarketBeat）；Helsinki 普通股 ex **10/26**、record **10/27**、€0.03（Nokia IR）。**除息本身按例程通常不算 material_new。**
   - **LTTS 五年印度 R&D/ODC、IndeRes、AI-RAN / BofA RAN 旁注**：无新硬进展 → **续**。Yahoo 本窗个股 RSS 几乎无 NOK 专稿（1 条实为 SPCX/Starlink 串题）。**无新 EDGAR 6-K。**
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **Apollo ~$40B GPU 租赁 + 解禁叙事（续）+ 价量偏强**：
   - **价量**：Yahoo chart 约 **$149.58（+1.82%）**。
   - **Apollo / 解禁 / Anthropic-neocloud**：GNews 约 **09:48** Morningstar 再转 $40B GPU 租赁；Yahoo RSS 多条 Anthropic–SpaceX 交织、Starlink Mobile / Musk–电信口径——均为**续发**，无新 8-K / 承诺函变更。解禁可交易日程无新硬变更。**本窗无新 EDGAR。**
3. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **Classiq 最终协议（续）+ 财报前价量**：
   - **价量**：Yahoo chart 约 **$92.66（+2.43%）**（相对盘前约 +3.5% / $93.61：**涨幅略收敛仍偏强**）。
   - **Classiq（续）**：Yahoo/GNews 本窗大量转载「acquire Classiq / ~$2.3B」标题（约 09:47–10:25）；相对盘后官方 definitive agreement（金额官方未披露、媒体约 $2.3B、2027H1）——**无新官方金额披露、无新监管/条款硬变更** → 标「续」，**不算 material_new**。Wedbush Neutral 等评级转载记来源。财报仍 **10/29 盘后**。**无新 EDGAR。**
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **本窗安静偏强**：Yahoo chart 约 **$81.52（+1.15%）**。Yahoo/GNews **无**新公司专稿。**无新 EDGAR。**

#### 选股 / 关注命中（摘要）
5. **【选股】NVDA / AMD / META** · 窗内传播：NVDA 拟约 **$3B**、AMD 约 **$1B** 认购 Meta 股权发售（CNBC **10:19**；公司新闻时点偏凌晨）；META Yahoo 约 **$624.27（−1.0%）**（融资稀释叙事续）、NVDA **$217.07（+0.5%）**、AMD **$550.77（+3.67%）**。相对盘前 Meta ~$95B 主线为续+确认认购规模。
6. **【选股】TSLA** · Yahoo 约 **$402.03（+2.66%）**；SpaceX/AI 情绪交叉续。
7. **【选股】MU / TSM / CRWV** · Yahoo：MU **$925.29（+2.39%）**、TSM **$432.52（+1.92%）**、CRWV **$57.70（+4.55%）**（芯片/neocloud 续强）。
8. **【选股】AAPL / MSFT / GOOGL** · Yahoo：AAPL **$346.17（+0.66%）**、MSFT **$532.92（+0.06%）**、GOOGL **$319.75（+0.93%）**；本周 Big Tech 财报前瞻续。
9. **【选股】JPM** · EDGAR 例行 **424B2 ×30**（本窗）；Yahoo 约 **$335.66（+0.48%）**。
10. **【选股】XOM / CVX / NEM** · Yahoo：XOM **$182.22（−1.26%）**、CVX **$229.42（−1.12%）**、NEM **$111.65（+1.14%）**（油价回落压制能源）。
11. **【关注】NOK** · 见持仓条（除息日续）。

#### SEC EDGAR（09:40–10:45 ET，67/67）
- JPM：424B2 ×30（09:40:30–10:39:50 ET，例行定价补充；Accepted 以 index 页为准）。
- **持仓公司无新申报；无 8-K / 6-K / 非例行。**

### 3. 盘中突发提示
- 持仓侧：**NOK** 约 **+2.3%**（**除息日**，续；LTTS/AI-RAN 无新硬进展）；**SPCX** 约 +1.8%（Apollo/解禁/Anthropic 叙事续）；**INTC** 约 +2.4%（Classiq 续，等 **10/29**）；**IBKR** 约 +1.2%、无新稿。本窗无持仓公司新 EDGAR。
- 宏观：道指小幅回落、标普/纳指温和上涨、油价续软、**10/28 FOMC**；NVDA/AMD→Meta 认购为窗内传播（选股侧，非持仓 material_new）。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（峰哥关注 NOK）；Exa 429 未用。
- 区间可手动重跑；本档为开盘后约第 1 小时 15 分；下一档视例程。

---
来源：SEC EDGAR（submissions + filing index Accepted ET）、CNBC RSS、Fed press RSS、Yahoo 个股 RSS / chart / live、Google News RSS、Investing.com/Reuters/AP 开盘稿、Citi DR / Nokia IR（除息）、NVDA/AMD/CNBC（Meta 认购）、WebSearch。Finnhub 本档不可用；Exa 429。只读，不下单，不含买卖建议。

- `material_new_holding_event` = **false**（Classiq/Apollo/LTTS/除息均为续；价量波动 alone 不够）
- `major_macro` = **false**（温和开盘 + FOMC 前夜，无突发政策/地缘系统性冲击）
- `should_push_user` = **false** → **SILENT**
