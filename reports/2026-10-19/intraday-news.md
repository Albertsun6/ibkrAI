# 盘中新闻 · 2026-10-19（#134 · 模式：盘中新闻 · 部分降级）

接盘前指针：`premarket_news` 终点 ≈ 09:35 ET；首档约 **10:42 ET**；第二档约 **11:59 ET**；第三档约 **12:43 ET**；第四档约 **13:43 ET / 01:43 HKT 10/20**（commit `fc8ed06`）；第五档约 **14:36 ET / 02:36 HKT 10/20**（commit `085b6be`）。本档为 **3 点 :34 HKT** 柔性窗触发（例程开火约 **03:43 HKT 10/20**）· **第六档**盘中新闻。

## 盘中 · 2026-10-19 约 15:43 ET（03:43 HKT 10/20）· 定时 · 盘中新闻 · 第六档

模式：**盘中新闻**（#134 · 部分降级；约 0–3 点 :34 HKT 档 · 第六档）
时间窗（美东）：**2026-10-19 约 14:36 – 15:43 ET**（港时 02:36 – 03:43 HKT 10/20；接第五档终点；接近美股尾盘）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected**（`connectivity_state=disconnected`，`positions=[]`）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）
- ❌ **Finnhub**：钥匙串 `ibkr-engine.finnhub-api-key` 只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：本窗 universe **34/38** 读取成功（**MRK / SNDK / SPCX / WAL** CIK 映射 404 计 4）；命中 **7**（**JPM 424B2 ×6** + **LLY SCHEDULE 13G/A ×1**；**无 8-K**；持仓四标的 **0** 命中）
- 公开 RSS：CNBC device RSS **403**；Fed press_all 本窗 **0**；Yahoo 个股 RSS ✅；Google News RSS ✅
- 补充 ✅：CNBC 直播页 WebFetch（更新至约 **15:37 ET**）、WebSearch/Reuters 午后稿、IBD 直播题头

股票池：去重 **38**（持仓快照 4 + 选股 live `stock_picks.json` **35** + 关注 watch **NOK**；SPCX 已在选股）。**关注列表暂不可用**（面板 follow=0）；峰哥关注栏 watch=NOK 引擎 live 可读。

### 1. 宏观（本窗新/更新）
1. **尾盘指数（更新）**：CNBC 直播约 **15:37 ET**：纳指约 **+1.2%**、标普约 **+0.5%**、道指约平（[CNBC 直播](https://www.cnbc.com/2026/10/18/stock-market-today-live-updates.html)）。相对第五档约 14:39 口径基本持平。Reuters 约 **14:08 ET** 旁证：纳约 **+1.18%**、标普约 **+0.53%**、道指约平。IBD 直播题头约 14:42 ET：「Nasdaq Hits Resistance As Oil Jumps; CoreWeave Falls Despite This」。
2. **板块分化（新条）**：CNBC 称金融板块午后约 **−1%**（WFC 逾 −2%、C/JPM/BAC 各约 −2%）；必需消费等七个板块翻红中落；**可选消费**领涨约 **+3%**（AMZN/TSLA 带动），科技约 **+1%+**。
3. **芯片 / AI 信用（续）**：CNBC 约 15:37：**INTC** 约 **+2%**、**AMD** 约 **+1%**、**MU** 约 **+2%**；**CRWV** 仍约 **−3%**（高盛 Buy 后翻红续）。Reuters 午后口径 CRWV 约 **−1.5%+**、INTC 约 **+3%**（媒体数字，本报告不取价）。Gartner AI/neocloud 回报质疑第五档已报，本窗无同级新硬稿。
4. **油价（续）**：CNBC 约 15:37：Brent 约 **$110**、WTI 约 **$104**（约 +2%）；与第五档接近。Fed press_all 本窗 **0**。
5. **本周财报日历（续）**：**NFLX / SPCX 明日（10/20）盘后**（SPCX webcast 16:30 ET）；TSLA / META 周三。

### 2. 公司（与股票池求交 · 本窗）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静**：Yahoo/GNews 本窗 **0** 公司硬稿；**无新 EDGAR**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **尾盘跟涨续 + 轻量评论**：CNBC 约 15:37 口径约 **+2%**（JPM Neutral 续）；GNews TipRanks「Intel Stock May Factor Into Trump’s Payment Plans」约 **15:01 ET**（媒体，非公司公告）；Yahoo RSS「Tenstorrent…」约 14:37 ET 为噪声关联。**无新 EDGAR**；无公司新硬公告。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **静**：Yahoo 本窗 **0**；GNews 命中为无关「Kiwi Browser」噪声；**无新 6-K**。续盯 **10/22** 三季报。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **赠股叙事全国化续 + 财报前 AI 开支焦点 + 合并投机**：Yahoo/GNews：CBS「Elon Musk pledges… every U.S. child」约 **15:18 ET**；ABC/Mashable/KOLO 同链约 14:36–15:01 ET；Yahoo 视频「The number to watch in SpaceX's earnings: AI spending」约 **14:41 ET**；TIKR/Gary Black「SpaceX Buys Tesla for $420/Share Within Weeks」约 **14:36 ET**（**非公司申报**）；Seeking Alpha「$2 Trillion Conglomerate Built On Fragile Economics」约 **15:07 ET**。公司 IR 仍为 **10/20 盘后**三季报 + webcast **16:30 ET**。**EDGAR 无** SPCX 本窗申报（CIK 映射本窗 404）。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV / NVDA / AMD / MU / SNDK** · CRWV：Motley Fool「What's Wrong With CoreWeave Stock?」约 15:00 ET；Benzinga「Canary in the Coal Mine」约 15:15 ET；Seeking Alpha 多条（neocloud / collapse 叙事）约 14:40–15:18 ET；高盛改评媒体续推约 15:04 ET；CNBC 仍约 **−3%**。NVDA/AMD：对比 R&D/现金流评论约 14:56 ET；MU/SNDK：记忆体/工厂开支对比稿约 14:57–14:58 ET。
6. **【选股】AMZN** · TIKR「Amazon Soars 5%… MS Top Pick / AWS runway」约 **15:18 ET**；Fool「TorchNeuron / CUDA moat」约 15:19 ET；Reuters 午后称 AMZN 约 **+4.8%**。
7. **【选股】MSFT / GOOGL / META / TSLA** · Benzinga「Microsoft Walks Away From AI Data Center Deal… SemiAnalysis 50-GW」约 14:46 ET；GOOGL/Anthropic IPO 评论约 14:54 ET；META Q2 对比稿约 15:04 ET；TSLA 与 SPCX 合并投机同链约 14:36 ET。
8. **【选股】JPM / LLY** · EDGAR：**JPM 424B2 ×6**（约 15:18–15:43 ET，例行）；**LLY SCHEDULE 13G/A ×1**（约 15:09 ET）。媒体：Yahoo「JPM Coin on Ethereum Mainnet」约 **15:41 ET**；Extel 研究排名约 15:17 ET。CNBC：金融板块午后承压、JPM 约 −2% 口径。
9. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（约 14:36 ET 起，34/38）
- **JPM**：424B2 ×6（`0001918704-26-031823` / `…31822` / `0001213900-26-110647` / `…110644` / `…110639` / `…110635`，约 15:18–15:43 ET），例行结构化票据/定价补充。
- **LLY**：SCHEDULE 13G/A ×1（`0000316011-26-000036`，约 15:09 ET）。
- **MRK / SNDK / SPCX / WAL**：CIK 提交 JSON **404**（计 4）。
- **无持仓公司新申报，无 8-K。**（过滤第五档已报之 JPM 条目）

### 3. 盘中突发提示
- 持仓侧：**SPCX** 本窗可见度仍最高（赠股全国化稿 + 明日盘后财报「AI 开支」焦点 + 合并投机）；**INTC** 尾盘约 +2% 口径续、无新公司硬公告；**IBKR/NOK** 静。
- 选股侧：纳指约 **+1.2%** 贴近抵抗；**CRWV** 仍约 −3% 为 AI 信用焦点；**AMZN** 约 +5% 叙事续；金融板块约 −1%（含 **JPM**）。
- 宏观：油价高位续；Fed 本窗 0；财报周临近（明日 SPCX/NFLX）。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（面板 follow=0；watch=NOK）；CNBC device RSS 403。
- 第五档（约 14:36 ET）要点：纳约 +1.2%、INTC 约 +2%、CRWV 转约 −3%、Gartner AI/neocloud、油价 Brent≈$110、EDGAR JPM 例行×6。详见下文保留段。

---
来源：SEC EDGAR、CNBC 直播页 WebFetch、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebSearch/Reuters（Finnhub 本档不可用）。只读，不下单，不含买卖建议。
生成：2026-10-20 03:47 HKT · 例程 #134 盘中新闻 · 第六档

---

## 盘中 · 2026-10-19 约 14:36 ET（02:36 HKT 10/20）· 定时 · 盘中新闻 · 第五档

模式：**盘中新闻**（#134 · 部分降级；约 0–3 点 :34 HKT 档 · 第五档）
时间窗（美东）：**2026-10-19 约 13:43 – 14:36 ET**（港时 01:43 – 02:36 HKT 10/20；接第四档终点）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected**（`connectivity_state=disconnected`，`positions=[]`）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）
- ❌ **Finnhub**：钥匙串 `ibkr-engine.finnhub-api-key` 只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：本窗 universe **37/38** 读取成功（**SNDK** CIK 映射 404 计 1）；命中 **6**（均为 **JPM**：424B2 ×3 + FWP ×2 + 424B3 ×1；**无 8-K**；持仓四标的 **0** 命中）
- 公开 RSS ✅：CNBC Top 本窗 **2**；Tech **1**；Economy **1**；Markets 源部分失败；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）、Google News RSS、WebSearch / CNBC 直播页（更新至约 **14:39 ET**）

股票池：去重 **38**（持仓快照 4 + 选股 live `stock_picks.json` **35** + 关注 watch **NOK**；SPCX 已在选股）。**关注列表暂不可用**（面板 follow=0）；峰哥关注栏 watch=NOK 引擎 live 可读。

### 1. 宏观（本窗新/更新）
1. **午后尾盘指数（更新）**：CNBC 直播约 **14:39 ET**：纳指约 **+1.2%**、标普约 **+0.5%**、道指约平（[CNBC 直播](https://www.cnbc.com/2026/10/18/stock-market-today-live-updates.html)）。相对第四档约 13:27 的「纳约 +1.3% / 标普约 +0.6%」，科技买回继续温和回吐。标题口径仍为「Nasdaq gains as investors buy the dip in the AI trade」。
2. **芯片 / AI 信用（重要更新）**：CNBC 约 14:39：**INTC** 口径收敛至约 **+2%**（第四档约 +4%；JPM Neutral 续）；**AMD** 约 **+1%**、**MU** 约 **+2%**。**CRWV 翻绿转红**：CNBC 称即使有高盛 Buy，仍约 **−3%**（第四档约 +1% / 更早约 +3%）。Gartner 分析师对 CNBC 称 AI 回报「尚未证明」支撑 neocloud 扩建规模，并重申约 **$3.5 万亿** AI 投资承压叙事（[CNBC 直播](https://www.cnbc.com/2026/10/18/stock-market-today-live-updates.html)）。Yahoo/TIKR：Gartner「2030 年前约 80% neocloud 出局」评论约 **13:59 ET**。
3. **油价（上修）**：CNBC 约 14:39：Brent 约 **$110**、WTI 约 **$104**（约 +2%）；相对第四档 Brent≈$109 / WTI≈$102 小幅抬升。Fed press_all 本窗 **0**。
4. **AI 劳动力 / OpenAI（新条）**：CNBC Top/Economy/Tech 约 **14:36 ET**：「Women may be at greater risk of AI job losses…」；另 OpenAI 窃听嫌疑人相关国安警告稿约 **14:00 ET**（宏观/主题，非股票池公司公告）。
5. **本周财报日历（续）**：**NFLX / SPCX 明日（10/20）盘后**（SPCX webcast 16:30 ET）；TSLA / META 周三；AAPL **10/28**「Pro And Tell」发布会（Yahoo 约 13:43 ET 再确认）。

### 2. 公司（与股票池求交 · 本窗）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静**：Yahoo/GNews 本窗 **0** 公司硬稿；**无新 EDGAR**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **跟涨回吐 + 新评论**：CNBC 约 14:39 口径约 **+2%**（较第四档约 +4% 收敛）；Barron's「Intel Stock Is Upgraded. Why Losing $78 Billion in Market Value Is a Good Thing」约 **13:54 ET**（Yahoo/GNews）；TheStreet「Intel stock surges on JPMorgan upgrade after 14% weekly plunge」约 **14:11 ET**；MarketBeat 机构卖出统计约 13:44 ET（非公告）。**无新 EDGAR**；无公司新硬公告。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **轻量**：GNews「Nokia's Capacity Crunch… SoftBank Trial and Q3 Report」约 **14:10 ET**（媒体前瞻，非公司公告）；Yahoo **0**；**无新 6-K**。续盯 **10/22** 三季报。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **赠股叙事高密度续 + 合并难度评论 + 财报前信号**：Yahoo/GNews 多条 Musk「给每个美国孩子一股 SpaceX」续推（约 13:44–14:30 ET，含 Yahoo 视频「wealth building or political play」、Inc「3 unanswered questions」、BeInCrypto、TheStreet、Spokesman-Review 等）；Yahoo「Tesla-SpaceX merger is 'not so easy': Analyst」约 **14:10 ET**；TradingView「Strong Signal Before Major Earnings Test」约 14:05；Benzinga「Giveaway Meets Insider Sales」约 14:06；MarketBeat 机构增持统计约 14:32。公司 IR 仍为 **10/20 盘后**三季报 + webcast **16:30 ET**。**EDGAR 无** SPCX 本窗申报。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV / NVDA / AMD / MU / SNDK** · CRWV：**翻红约 −3%**（CNBC）+ Barron's「Why CoreWeave Stock Is Upgraded to Buy After Falling 25%」约 13:59 + Gartner neocloud 淘汰评论；NVDA：量子容错仿真稿约 14:00、Huang「token 成本每年降 30–40 倍」约 13:49、估值评论多条；AMD/MU 随芯片反弹口径回吐；SNDK 本窗无独立新硬稿（午盘 movers 已在第四档）。
6. **【选股】AMZN / META** · Stocktwits/Yahoo：MS 称 AWS 2027 增长约 **47%**、AMZN「三年最佳单日」叙事约 13:48；Barron's「Amazon 仍有约 40% upside… Meta Muse」约 13:56（媒体，非建议）。
7. **【选股】AAPL** · Yahoo：「Apple Confirms October 28 ‘Pro And Tell’ Event」约 13:43 ET。
8. **【选股】TSLA / GOOGL / MSFT** · TSLA 与 SPCX 合并难度评论同链约 14:10；Mag7 拖累道指回平约 13:48；GOOGL 纳入 neocloud/估值评论流。
9. **【选股】JPM** · EDGAR 本窗 **424B2×3 + FWP×2 + 424B3×1**（约 13:53–14:14 ET，例行）；媒体无重大新硬公告。
10. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（约 13:43 ET 起，37/38）
- **JPM**：424B2 ×3（`0001918704-26-031789` / `0001213900-26-110612` / `0001213900-26-110608`，约 14:07–14:14 ET）+ FWP ×2（`…31786` / `…31784`，约 13:55–13:57 ET）+ 424B3 ×1（`…31782`，约 13:53 ET），例行结构化票据/定价补充。
- **SNDK**：CIK 提交 JSON **404**（计 1 次读取缺口）。
- **无持仓公司新申报，无 8-K。**（过滤第四档已报之 JPM/WMT 条目）

### 3. 盘中突发提示
- 持仓侧：**SPCX** 可见度仍最高（赠股高密度 + 合并「不易」分析师评论 + 明日盘后财报）；**INTC** 从约 +4% 回吐至约 +2%，Barron's/TheStreet 评论续、无新公司硬公告；**NOK** 仅产能/财报前瞻媒体稿；**IBKR** 静。
- 选股侧：纳指约 **+1.2%**（继续回吐）；**CRWV 转约 −3%** 为相对第四档最重要变化；**AMZN** AWS 增长叙事续；**AAPL** 10/28 发布会再确认。
- 宏观：Gartner AI/neocloud 回报质疑（新）；油价 Brent≈$110 / WTI≈$104；AI 就业性别风险稿；Fed 本窗 0。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（面板 follow=0；watch=NOK）。
- 第四档（约 13:43 ET）要点：纳约 +1.3%、INTC 约 +4%、CRWV 约 +1%、沙特会议推迟至 2027、EDGAR JPM/WMT 例行。详见下文保留段。

---
来源：SEC EDGAR、CNBC RSS/直播页、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebSearch/WebFetch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。
生成：2026-10-20 02:42 HKT · 例程 #134 盘中新闻 · 第五档

---

> 更早档（第四档及以前）见 commit `085b6be` / `fc8ed06` 等 blob 历史；本文件只保留最近两档全文。

