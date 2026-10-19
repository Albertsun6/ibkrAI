# 盘中新闻 · 2026-10-19（#134 · 模式：盘中新闻 · 部分降级）

接盘前指针：`premarket_news` 终点 ≈ 09:35 ET；首档约 **10:42 ET**；第二档约 **11:59 ET / 23:59 HKT**（commit `bf9f262`）；第三档约 **12:43 ET / 00:43 HKT 10/20**（blob `22a37c0`）。本档为 **1 点 :34 HKT** 柔性窗触发（例程开火约 **01:43 HKT 10/20**）· **第四档**盘中新闻。

## 盘中 · 2026-10-19 约 13:43 ET（01:43 HKT 10/20）· 定时 · 盘中新闻 · 第四档

模式：**盘中新闻**（#134 · 部分降级；约 0–3 点 :34 HKT 档 · 第四档）
时间窗（美东）：**2026-10-19 约 12:43 – 13:43 ET**（港时 00:43 – 01:43 HKT 10/20；接第三档终点）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected**（`connectivity_state=disconnected`，`positions=[]`）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）
- ❌ **Finnhub**：钥匙串 `ibkr-engine.finnhub-api-key` 只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：本窗 universe **38/38** 读取成功；命中 **5**（**JPM 424B2 ×3 + FWP ×1**、**WMT 424B5 ×1**；**无 8-K**；持仓四标的 **0** 命中）
- 公开 RSS ✅：CNBC Top 本窗 **9**；Tech **3**；Markets **1**；Economy **0**；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）、Google News RSS、WebSearch / CNBC 直播页（更新至约 **13:27 ET**）

股票池：去重 **38**（持仓快照 4 + 选股 live `stock_picks.json` **35** + 关注 watch **NOK**；SPCX 已在选股）。**关注列表暂不可用**（面板 follow=0）；峰哥关注栏 watch=NOK 引擎 live 可读。

### 1. 宏观（本窗新/更新）
1. **午后指数（更新）**：CNBC 直播约 **13:27 ET**：纳指约 **+1.3%**、标普约 **+0.6%**、道指约平（[CNBC 直播](https://www.cnbc.com/2026/10/18/stock-market-today-live-updates.html)）。相对第三档约 12:41 的「纳约 +1.4% / 标普约 +0.6%」及第二档约 11:58 的「纳约 +1.7% / 标普约 +0.8%」，午后科技涨幅略回吐但仍为买回叙事。标题口径：「Nasdaq gains as investors buy the dip in the AI trade」。
2. **芯片 / AI 信用（更新）**：CNBC 约 13:27：INTC 约 **+4%**（JPM 上调续）、CRWV 约 **+1%**（高盛 Buy 后续；相对第二档约 +3% / 第三档约 +2.8% 口径继续收敛）、AMD/MU 各约 **+3%**。CNBC 午盘大动作成交约 **12:56 ET**：SNDK / Marvell / Datadog / Cleveland-Cliffs / AMZN 等（[midday movers](https://www.cnbc.com/2026/10/19/stocks-making-the-biggest-moves-midday-sndk-mrvl-ddog-clf-amzn.html)）；SMH 约 **+3%**、记忆体/光学续反弹叙事。Goldman「若担心 AI 牛市失败可打防御」评论约 **13:28 ET**（CNBC Markets）。
3. **油价 / 地缘（新条）**：CNBC Top 约 **13:01 ET**：沙特推迟大型投资者会议至 **2027**（Houthi 对王国袭击升级叙事）。油价：CNBC 约 13:27 称 Brent 约 **$109**、WTI 约 **$102**（变动不大；相对第三档 Brent≈$109 续）。Fed press_all 本窗 **0**。
4. **住房 / 按揭 REIT（续）**：CNBC 称 iShares Mortgage Real Estate ETF（REM）触及约 **2020-04** 以来低位、日内跌超约 3%（住房承压叙事续；HMI 29 首档已报）。
5. **本周财报日历（续）**：NFLX 明日（10/20）盘后；**SPCX 明日（10/20）盘后** + webcast 16:30 ET；TSLA / META 周三（CNBC）。Apple 宣布 **10/28** 产品发布会（CNBC Top 约 13:25 ET）。

### 2. 公司（与股票池求交 · 本窗）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静**：Yahoo/GNews 本窗 **0** 公司硬稿；**无新 EDGAR**。财报后消化续。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **午后跟涨续**：CNBC 约 13:27 口径约 **+4%**（JPM Underweight→Neutral 续）；GNews「Intel Stock Jumps After JPMorgan Upgrade…」约 13:07 ET；Yahoo 持仓窗内公司硬稿 **0**（聚合/评论多在第三档已报）。**无新 EDGAR**；无公司新硬公告。第三档 MarketWatch 怀疑论评论续，本窗无同级新硬稿。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **近静**：GNews MarketBeat 机构增持统计约 **13:34 ET**（非公司公告）；Yahoo **0**；**无新 6-K**。续盯 **10/22** 三季报。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **赠股叙事续扩散 + 明日财报前瞻**：CNBC Tech 约 **12:58 ET** 再推 Musk「明年给每个美国孩子一股 SpaceX」；Bloomberg 评论「Musk’s Promise… Is No Gift」约 13:27 ET（媒体质疑，**非公司申报**）；Yahoo/GNews：RBC「继续分享 ambitious updates / Tesla 合并兴趣」约 **12:46 ET**；Investopedia 财报后预期波动预览约 **13:31 ET**；电信分析师批 Verizon vs Starlink 约 13:34；欧洲电信对 Starlink 叙事约 13:36。公司 IR 仍为 **10/20 盘后**三季报 + webcast **16:30 ET**。**EDGAR 无** SPCX 本窗申报。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV / NVDA / AMD / MU / SNDK / LITE** · 见宏观；CNBC 午盘 movers 突出 SNDK；Yahoo：AMD「Why AMD Stock Popped」约 13:06；LITE/光学财报前反弹约 13:05；CRWV「sell-off = buying opportunity?」评论约 13:05（媒体，非建议）。
6. **【选股】AMZN** · Yahoo 约 13:05：MS「AWS runway under-appreciated」/ 跳涨叙事；另有印州小型核反应堆资助稿约 12:55（媒体）；CNBC 午盘 movers 纳入。
7. **【选股】AAPL** · CNBC：10/28 发布会 + iPhone Duo 预购叙事约 13:25 ET。
8. **【选股】META / NFLX / MSFT / GOOGL / TSLA** · META「Suddenly… second place in AI」评论约 13:16；NFLX Co-CEO 财报前「坏消息」评论约 13:05（明日盘后）；TSLA/RBC 与 SPCX 合并兴趣并列约 12:46–12:50；GOOGL/Marvell 芯片延期评论约 13:08。
9. **【选股】JPM / WMT** · EDGAR 本窗 **JPM 424B2×3 + FWP×1**、**WMT 424B5×1**（均例行）；媒体：JPM Coin 上以太坊约 13:31（Yahoo）。
10. **【选股】CEG** · Yahoo 约 13:26 纳入「AI 电力瓶颈」主题稿（与 MSFT 同列）。
11. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（约 12:43 ET 起，38/38）
- **JPM**：424B2 ×3（`0001918704-26-031771` / `…31774` / `…31775`，约 13:06–13:20 ET）+ FWP ×1（`…31772`，约 13:11 ET），例行结构化票据/定价补充。
- **WMT**：424B5 ×1（`0001193125-26-424989`，约 13:14 ET），例行。
- **无持仓公司新申报，无 8-K。**（过滤第三档已报之 JPM `…31758`）

### 3. 盘中突发提示
- 持仓侧：**SPCX** 本窗可见度最高（赠股续 + Bloomberg 质疑稿 + 明日盘后财报临近）；**INTC** 午后约 +4% 口径续、无新公司硬公告；**IBKR/NOK** 本窗无新硬公告（NOK 仅机构持仓统计）。
- 选股侧：纳指午后约 **+1.3%**（较午盘高点回吐）；**CRWV** 口径收敛至约 +1%；**AMZN/SNDK** 午盘 movers；**AAPL** 10/28 发布会。
- 宏观：沙特会议推迟至 2027（新）；油价变动不大；Fed 本窗 0；REM 多年低位续。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（面板 follow=0；watch=NOK）。
- 第三档（约 12:43 ET）要点：纳约 +1.4%、INTC MarketWatch 怀疑论评论、SPCX 赠股/合并投机、EDGAR JPM 424B2×1。详见下文保留段。

---
来源：SEC EDGAR、CNBC RSS/直播页、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebSearch/WebFetch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。
生成：2026-10-20 01:48 HKT · 例程 #134 盘中新闻 · 第四档

---

## 盘中 · 2026-10-19 约 12:43 ET（00:43 HKT 10/20）· 定时 · 盘中新闻 · 第三档

模式：**盘中新闻**（#134 · 部分降级；约 0–3 点 :34 HKT 档）
时间窗（美东）：**2026-10-19 约 11:59 – 12:43 ET**（港时 23:59 10/19 – 00:43 HKT 10/20；接第二档终点）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected**（`connectivity_state=disconnected`，`positions=[]`）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）
- ❌ **Finnhub**：钥匙串 `ibkr-engine.finnhub-api-key` 只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：本窗 universe **37/38** 读取成功（BE CIK 映射未命中计 1）；命中 **1**（**JPM 424B2 ×1** · `0001918704-26-031758` · 16:03Z；**无 8-K**；持仓四标的 **0** 命中）
- 公开 RSS ✅：CNBC Top 本窗 **4**；Tech **1**；Markets 关键词源 **0**；Economy **0**；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）、Google News RSS、WebSearch / CNBC 直播页（更新至约 **12:41 ET**）

股票池：去重 **38**（持仓快照 4 + 选股 live `stock_picks.json` **35** + 关注 watch **NOK**；SPCX 已在选股）。**关注列表暂不可用**（面板 follow=0）；峰哥关注栏 watch=NOK 引擎 live 可读。

### 1. 宏观（本窗新/更新）
1. **午盘指数（更新）**：CNBC 直播约 **12:41 ET**：纳指约 **+1.4%**、标普约 **+0.6%**、道指约平（[CNBC 直播](https://www.cnbc.com/2026/10/18/stock-market-today-live-updates.html)）。相对第二档约 11:58 的「纳约 +1.7% / 标普约 +0.8%」，数字略回落但仍为科技买回叙事。Motley Fool / Yahoo「Stock Market Midday, Oct. 19: Tech Stocks Rebound」约 16:17–16:37Z；WSJ 约 12:18 ET 称纳指逾 +1.5%、INTC 约 +5%、CRWV 约 +2.8%。AP 约 11:30 ET 旁证：标普约 +0.9%、纳约 +1.7%、道指约 +0.2%。
2. **芯片反弹续**：CNBC：SOXX 约 **+3.7%**、SMH 约 **+3.2%**，有望结束约 **9 连阴**（第二档已报，本窗媒体续推）；Barron's：SOX 约 +2.5%，Sandisk/Marvell/Intel/Micron 领涨叙事。
3. **AI 信用 / CRWV（新评论）**：Business Insider 约 16:36Z「Barclays 称 CoreWeave 引发的 AI 恐慌被夸大」；Seeking Alpha 约 16:37Z「CoreWeave: Why The Market Got It Wrong (Rating Upgrade)」；并行 Oracle 信用/ junk 叙事第二档已报仍在。CNBC Top 约 16:42Z：Anthropic 被写成「今年 AI 交易最后一桩大型 IPO 希望」。
4. **油价 / 住房 / 国债（续）**：CNBC 约 12:41：Brent 约 **$109**、WTI 约 **$102**（变动不大）；HMI / 10Y≈5.085% / 30Y≈5.424% 首档已报；Fed press_all 本窗 **0**。
5. **本周财报日历（续）**：NFLX 周二盘后；TSLA / META 周三（CNBC）。

### 2. 公司（与股票池求交 · 本窗）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静**：Yahoo/GNews 本窗 **0** 公司硬稿；**无新 EDGAR**。财报后消化续。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **午盘跟涨续 + 新评论**：MarketWatch 约 **16:42Z**「Why a former Intel skeptic is giving up his negative call… after four years」；Yahoo「Intel Stock Climbs as JPMorgan Ends Bearish Call」约 16:10Z；Yahoo midday 题头纳入 INTC。CNBC/WSJ 口径仍约 **+4%～+5%**（JPM Underweight→Neutral 续）。**无新 EDGAR**；无公司新硬公告。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **静**：Yahoo/GNews 本窗无新公司硬稿；**无新 6-K**。续盯 **10/22** 三季报。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **赠股叙事续 + 财报预览 + 合并投机**：CNBC Top/Tech 约 **16:00Z** 再推 Musk「明年给每个美国孩子一股 SpaceX」；Yahoo/GNews：earnings preview（ARR/AI 开支叙事）约 16:26Z；RBC「SpaceX Could Buy Tesla for $480/share…」评论约 16:21Z（**非公司申报**）；Tennessee 儿童赠股本地化稿约 16:11Z。公司 IR 仍为 **10/20 盘后**三季报 + webcast **16:30 ET**。**EDGAR 无** SPCX 本窗申报。Yahoo 午盘稿称 SPCX 约 **+2.9%**（媒体数字，本报告不取价）。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV / NVDA / AMD / MU / SNDK / AMAT** · 见宏观；Yahoo midday 科技反弹；NVDA 侧 Huang/Chamath 评论流（Yahoo 约 16:11–16:32Z）；MU「<$900 buy」评论；SNDK 纳入指数反弹稿。
6. **【选股】AMZN** · Yahoo 约 16:15Z：Morgan Stanley Top Pick / AWS，媒体称约 **+5%**；另有 X-Energy / AEP / Amazon 印州核电可行性合作（Yahoo 约 16:14Z）。
7. **【选股】META** · Yahoo 约 16:00Z「Meta Stock Extends Slide As Big Earnings Test Approaches」。
8. **【选股】MSFT / GOOGL** · 与 AMZN 同稿「edge higher」；Nscale/数据中心叙事第二档已报。
9. **【选股】TSLA** · 与 SPCX 合并投机 / Roadster 评论并列（Yahoo 约 16:21–16:28Z）。
10. **【选股】JPM** · EDGAR 本窗 **424B2 ×1**；媒体：JPM Coin、国防投资约 $50 亿、2027 LTCM 假设稿（Yahoo 约 16:00–16:32Z）。
11. **【选股】COST** · Yahoo 估值评论 1 条（约 16:12Z）；无新 8-K（COST 8-K 在盘前窗）。
12. **【选股】NFLX** · 本窗 Yahoo **0**；明日盘后财报临近（续）。
13. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（约 11:59 ET 起，37/38）
- **JPM**：424B2 ×1（`0001918704-26-031758`，acceptance 16:03Z），例行。
- **无持仓公司新申报，无 8-K。**
- BE：本窗 CIK 映射未命中（计 1 次读取缺口，不影响其余 37）。

### 3. 盘中突发提示
- 持仓侧：**INTC** 仍是可见度最高（JPM 上调 + 午盘评论续）；**SPCX** 赠股/合并投机与 **明日（10/20）盘后财报**临近；**IBKR/NOK** 本窗无新硬公告。
- 选股侧：纳指午盘约 +1.4%～+1.7%（不同源口径）；**AMZN** 约 +5% 媒体数字；**CRWV** Barclays「恐慌夸大」新评论；**META** 财报前走弱叙事。
- 宏观：芯片反弹续；Anthropic IPO 希望稿；油价/HMI/国债无重大新官方稿；Fed 本窗 0。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（面板 follow=0；watch=NOK）。
- 第二档（约 11:59 ET）要点：纳约 +1.7%、INTC 约 +5%、CRWV 约 +3%、EDGAR JPM 424B2×8。详见下文保留段。

---
来源：SEC EDGAR、CNBC RSS/直播页、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebSearch/WebFetch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。
生成：2026-10-20 00:43 HKT · 例程 #134 盘中新闻 · 第三档

---


## （上一档原文）

接盘前指针：`premarket_news` 终点 ≈ 09:35 ET；**首档**盘中已写于约 **10:42 ET / 22:42 HKT**（commit 指向同路径既有稿）。本档为柔性窗末段触发（例程开火约 **23:59 HKT**）· **第二档**盘中新闻。

## 盘中 · 2026-10-19 约 11:59 ET（23:59 HKT 10/19）· 定时 · 盘中新闻 · 第二档

模式：**盘中新闻 · 定时（第二档）**（#134 · 部分降级；柔性最多晚 15 分钟档，本轮约 23:59 HKT 开火）
时间窗（美东）：**2026-10-19 10:42 – 约 11:59 ET**（港时 22:42 – 23:59 HKT 10/19；接首档终点）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected**（`connectivity_state=disconnected`，`positions=[]`）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）
- ❌ **Finnhub**：钥匙串 `ibkr-engine.finnhub-api-key` 只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch 为主
- SEC EDGAR ✅：本窗 **39/39** 读取成功；命中 **8**（**JPM 424B2 ×8**；**无 8-K**；持仓四标的 **0** 命中）
- 公开 RSS ✅：CNBC Markets 本窗 recent **6**；Tech **1**；Economy **0**；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）、Google News RSS、WebFetch 核对 CNBC 直播页（更新至约 **11:58 ET**）

股票池：去重 **38**（持仓快照 4 + 选股 live `stock_picks.json` **35** + 关注 watch **NOK**；SPCX 已在选股）。**关注列表暂不可用**（面板 follow=0）；峰哥关注栏 watch=NOK 引擎 live 可读。

（对照首档曾用 universe 种子 67：本档以 Mac mini 引擎现役选股文件为准，主表 35 只。）

### 1. 宏观（本窗新/更新）
1. **午盘指数（新数字）**：CNBC 直播约 **11:58 ET** 更新：纳指约 **+1.7%**、标普约 **+0.8%**、道指约 **+66 点（+0.1%）**（[CNBC 直播](https://www.cnbc.com/2026/10/18/stock-market-today-live-updates.html)）。GNews 旁证题头称纳指约 +1.67% / 标普约 +0.85% / 道指约 +0.20%。相对首档约 10:41 的「纳约 +1.4% / 标普约 +0.7%」，午盘科技继续走高。上周：标普近 −2%、纳指 −4.5%、IT 超 −6%（续）。
2. **芯片反弹延续（新）**：CNBC：SOXX 约 **+3.7%**、SMH 约 **+3.2%**，芯片股有望结束约 **9 连阴**；Intel 约 **+5%**（JPM 上调续）、AMD 约 **+4%**、MU 约 **+5%**。Yahoo/GNews：「Micron、Intel lead chip recovery」等约 10:43–11:36 ET。
3. **AI 信用 / CRWV（更新）**：首档约 10:09 称 CRWV 盘中翻绿接近平盘；CNBC 约 11:58 口径改为 CoreWeave **约 +3%**（高盛升至 Buy 后）。并行：Oracle 债券接近 junk、AI 融资担忧（CNBC「Attention turns to Oracle…」）；JPM 维持 CRWV Overweight（Yahoo 约 10:42）；StoneX 等评 Galaxy 数据中心相对 CRWV 债务叙事（GNews）。只记事实，不写建议。
4. **油价 / 住房 / 国债（续）**：Brent 跌超 **1%** 至约 **$108**、WTI 约跌 **1%** 至约 **$100**（CNBC）；HMI 10 月 **29**（2012-06 以来最低）续；10 年期约 **5.085%**、30 年约 **5.424%**（首档已报，本窗无新 Fed 稿）。Fed press_all 本窗 **0**。
5. **本周财报日历（续）**：NFLX 周二盘后；TSLA / META 周三（CNBC）。

### 2. 公司（与股票池求交 · 本窗）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静**：本窗 Yahoo **0** 公司硬稿；GNews 无直接公司公告；**无新 EDGAR**。首档「财报后第二个交易日」续。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **午盘跟涨续**：CNBC 约 11:58 称约 **+5%**（JPM Underweight→Neutral 续）；Motley Fool「Why Intel Stock Popped」约 11:27 ET；Yahoo「Micron, Intel lead chip recovery」约 10:43。**无新 EDGAR**；无公司新硬公告。产出/Kiryat Gat 本窗无新官方披露。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **静**：Yahoo 仅 ADR 欧股普跌类聚合 1 条；GNews 无公司财报硬稿；**无新 6-K**。续盯 **10/22** 三季报（盘前共识约 €5.06B / €462M adj EBIT）。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **赠股叙事午盘续扩散 + 合并投机评论**：CNBC Tech/Markets 约 **12:00 UTC / 16:00Z** 再推 Musk「明年给每个美国孩子一股 SpaceX」；Yahoo/GNews 大量转发（CBS/WaPo/USA Today 等约 11:03–11:40 ET）；另有「SpaceX–Tesla 2026 年底前合并可能」评论稿（Yahoo 约 11:40，媒体推测，**非公司申报**）。公司 IR 仍为 **10/20 盘后**三季报 + webcast **16:30 ET**（首档已报）。**EDGAR 无** SPCX 本窗申报。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV / NVDA / AMD / MU / SNDK** · 见宏观；Sandisk（SNDK）Yahoo 题头午盘大涨叙事；芯片 ETF 反弹。
6. **【选股】AMZN** · Morgan Stanley「Top Pick」/ AWS（Yahoo 约 11:25 ET）。
7. **【选股】META** · MS 上调目标价但提示 DAU；下周财报解读难度评论（Yahoo）。
8. **【选股】NFLX** · Seaport「show-me」期 + 目标价下调评论（Yahoo 约 11:58 ET），明日盘后财报临近。
9. **【选股】MSFT** · 媒体称搁置 Nscale Loughton 数据中心（互联延迟）（Yahoo 约 11:04）。
10. **【选股】JPM** · EDGAR 本窗仅例行 **424B2 ×8**；媒体侧另有 JPM Coin 上以太坊（Yahoo 约 11:29–11:45）。
11. **【选股】TSLA** · 与 SPCX 合并投机评论并列；佛罗里达 Roadster 相关政客表态（媒体）。
12. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（10:42 ET 起，39/39）
- **JPM**：424B2 ×8（结构化票据），例行。
- **无持仓公司新申报，无 8-K。**

### 3. 盘中突发提示
- 持仓侧：**INTC** 仍是本窗可见度最高（JPM 上调 + 芯片反弹）；**SPCX** 赠股叙事午盘再扩散、明日（10/20）盘后财报临近；**IBKR/NOK** 本窗无新硬公告。
- 选股侧：纳指午盘约 +1.7%；**CRWV** 口径从早盘翻绿转为 CNBC 约 +3%；**ORCL** 信用/ junk 叙事仍是 AI 融资敏感轴；NFLX 明日盘后。
- 宏观：油价回落续；HMI/国债首档已报；Fed 本窗无官方稿。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（面板 follow=0；watch=NOK）。
- 首档（10:42 ET）详见本文件上一版内容要点：开盘段纳约 +1.4%、CRWV 约 10:09 翻绿、EDGAR JPM 424B2×11。

---
来源：SEC EDGAR、CNBC RSS/直播页、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。
生成：2026-10-20 00:04 HKT · 例程 #134 盘中新闻第二档
