# 盘中新闻 · 2026-10-21（#134 · 模式：盘中定时 · 部分降级）

接盘前指针：`premarket_news_window_et` ≈ 2026-10-20T15:40 / 2026-10-21T09:32；报告 `reports/2026-10-21/premarket-news.md`（commit `34d0b66`）；今日已有**第一档**（约 10:42 ET）、**第二档**（约 11:36 ET）、**第三档**（约 12:41 ET）、**第四档**（约 13:41 ET）、**第五档**（约 14:34 ET）、**第六档**（约 15:38 ET，置顶）。

## 盘中 · 2026-10-21 约 15:38 ET（03:38 HKT 10/22）· 定时 · 盘中新闻 · 第六档

模式：**盘中新闻 · 定时**（#134 · 部分降级；slot=`sixth ~15:38 ET / 03:38 HKT 10/22`）
时间窗（美东）：**2026-10-21 14:34 – 约 15:38 ET**（港时 02:34 – 03:38 HKT 10/22；接第五档终点；收盘前约 20 分钟）
触发：`2026-10-21T19:38:10.282Z`
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（ListMachines connected=false）；✅ **Mac mini 在线** · 8787 HMAC **OK** 但 Gateway 未连（`positions=[]`）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档无法取钥 → 降级为 EDGAR + 公开源
- SEC EDGAR ✅：14:34 ET 起，**67/67 读取成功**，本窗新 **8** 份，全部为 JPM 例行（424B2 ×7：14:55 / 15:06 / 15:07 / 15:25 / 15:26 / 15:30 / 15:33 ET；FWP ×1：14:43 ET）；**无 8-K / 无 Form 4 / 无 Form 144**；持仓四标的 **0**
- 公开 RSS ✅：CNBC Top 8 / Markets 2 / Tech 2 / Economy 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓 + 34 只焦点选股）、Google News、WebFetch（CNBC 直播 15:32 ET）、WebSearch（Investing.com / TheFly / Benzinga / Barchart）

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注种子 NOK）。**关注列表暂不可用**（面板 follow=0；引擎 watch=NOK）。

### 1. 宏观
1. **指数（尾盘，较第五档略回落）**：CNBC 直播（更新于 **15:32 ET**）：纳指综指 **+1.1%**、标普 500 **+0.6%**、道指 **+271 点（+0.5%）**（第五档 14:26 为 +1.3% / +0.7% / +317 点）。标题「Musk 的 SpaceX 与 Tesla 重燃科技涨势」。NVDA、SpaceX 为纳指前两大贡献者。
2. **芯片**：CNBC 15:32 仍写 AMD 涨近 4%、NVDA 超 2%、MU / MRVL 各超 2%、SMH +2%（续）。CNBC Investing Club 15:01「SpaceX 给 AI 交易打了一针」。
3. **美债 / 债市**：CNBC 早段 10 年期约 5.119%、2 年期约 4.789%（本窗无新收益率数字）；BlackRock Rieder（CNBC 15:32）称高等级债券有「历史性」机会。
4. **原油**：Barchart（GNews 15:25 收录）标题「原油收盘后因美国国务院警告走高」——本档未能读到正文与价位，只记标题；FXEmpire 15:01 称美方尝试重启俄乌谈判、WTI 走低。美油已于 14:30 ET 结算，价位以收盘报为准。
5. **日历**：META（CNBC 15:38 直播已开）、TSLA、IBM、Southwest **今日盘后**，截至本窗终点**均未发布**；NOK 明日 10/22 三季报（约 13:00 HKT 10/22）；Fed press_all 本窗 **0**（议息前静默期）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静**：本窗 Yahoo / GNews 无新稿；**无新 EDGAR**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续**：Columbus Dispatch（GNews 15:01）「Intel 发布 New Albany 芯片厂施工进展」，为俄亥俄厂桁架稿延续；**无新 EDGAR / 无 8-K**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **静**：本窗无新稿；**无新 6-K**，续等 10/22。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续**：CNBC 15:32 仍写 **+7%**（与第五档同；Benzinga 13:49 稿曾引 +9.83%，窗前）。本窗新稿多为点评与转载：Yahoo 14:36 JPM（Anmuth 目标价 $240→$500，「triple」，第一档已报）；Teslarati 14:56「财报电话会后多家上调目标价」汇总稿；各家数字据 Investing.com / TheFly / Benzinga 当日早段稿（窗前）：Goldman $245、Citi $240、Pivotal $260、Mizuho $205、TD Cowen $224、Cantor $345；Stocktwits 14:49 引 Bloomberg：John Malone 称 SpaceX 或向 Skydance 投资约 80–100 亿美元（媒体转述，非公司公告）；Motley Fool 15:25 称 AST SpaceMobile 跌至 52 周低与 SpaceX 80 亿美元频谱交易有关；TIKR 15:19 Musk 称 AI 瓶颈在「电力与冷却」带动 Bloom Energy +8%。**EDGAR 本窗无** SPCX 新申报。

#### 选股 / 关注命中（摘要）
5. **【选股】META** · 新墨西哥 250 亿美元罚款稿续（CNBC 15:20、Yahoo 15:02–15:13，第四档已报）；今日盘后财报，CNBC 直播 15:38 已开。
6. **【选股】TSLA** · CNBC 15:32「涨超 3%」（续）；今日盘后财报。
7. **【选股】NVDA / AMD / MU / ASML** · 见宏观 2；Yahoo 14:45「Nvidia 11 亿美元 KYEC 交易」、14:52 ASML 相关点评（评论稿）。
8. **【选股】NFLX** · CNBC 15:32 跌超 5%（续）。
9. **【选股】BRK.B** · CNBC：A/B 股创 52 周新高（续）。
10. **【选股】NEE** · Q3 2026 业绩电话会文字稿（Yahoo 14:57）。
11. **【选股】JPM** · EDGAR 例行 **424B2 ×7 + FWP ×1**。
12. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（14:34 ET 起，67/67）
- JPM：424B2 ×7（例行初步定价补充，14:55 / 15:06 / 15:07 / 15:25 / 15:26 / 15:30 / 15:33 ET）+ FWP ×1（14:43 ET）。
- **持仓公司无新申报；无 8-K、无 Form 4、无 Form 144。**

### 3. 盘中突发提示
- 持仓侧：**SPCX** 尾盘仍约 +7%（CNBC 15:32），本窗为目标价汇总 / Skydance / AST 等评论与转载；**INTC** 俄亥俄厂施工稿续；**IBKR**、**NOK** 本窗静。本窗无持仓公司新公告。
- 宏观：指数尾盘维持涨势但较第五档略收（CNBC 15:32 纳 +1.1% / 标普 +0.6% / 道 +271 点）；原油有「收盘后因美国国务院警告走高」标题（Barchart，未读到正文）。本窗无新的重大宏观突发。META / TSLA / IBM 盘后待出。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini Gateway 未连；**关注列表暂不可用**（种子 NOK）。
- 区间可手动重跑。

---
来源：SEC EDGAR、CNBC RSS / 直播（15:32 ET）、Fed press RSS、Yahoo 个股 RSS、Google News RSS（Teslarati / Columbus Dispatch / Barchart / FXEmpire）、Stocktwits、Motley Fool、TIKR、Investing.com / TheFly / Benzinga（经 WebSearch）。Finnhub 本档不可用。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-21 约 14:34 ET（02:34 HKT 10/22）· 定时 · 盘中新闻 · 第五档

模式：**盘中新闻 · 定时**（#134 · 部分降级；slot=`fifth ~14:34 ET / 02:34 HKT 10/22`）
时间窗（美东）：**2026-10-21 13:41 – 约 14:34 ET**（港时 01:41 – 02:34 HKT 10/22；接第四档终点）
触发：`2026-10-21T18:34:55.998Z`
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（ListMachines connected=false）；✅ **Mac mini 在线** · 8787 HMAC **OK** 但 Gateway **disconnected**（`connected=false`，`positions=[]`）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档无法取钥 → 降级为 EDGAR + 公开源
- SEC EDGAR ✅：13:41 ET 起，**67/67 读取成功**，原始 5 份，剔除第四档已报 2 份（13:41 / 13:42 ET）后本窗新 **3** 份（13:52 / 13:59 / 14:18 ET），全部为 JPM 例行 424B2；**无 8-K / 无 Form 4 / 无 Form 144**；持仓四标的 **0**
- 公开 RSS ✅：CNBC Top 7 / Markets 0 / Tech 2 / Economy 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓 + 34 只焦点选股）、Google News、WebFetch（CNBC 直播 14:26 ET、MT Newswires 14:11 ET）、WebSearch（GuruFocus / The Fly / CBS / Nokia / Fierce Network）

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注种子 NOK）。**关注列表暂不可用**（面板 follow=0；引擎 watch=NOK）。

### 1. 宏观
1. **指数（午后，续高位）**：CNBC 直播（更新于 **14:26 ET**）：纳指综指 **+1.3%**、标普 500 **+0.7%**、道指 **+317 点（+0.6%）**（第四档 13:21 ET 为 +234 点）。MT Newswires **14:11 ET**：纳指 +1.3% 至 26,756、标普 +0.7% 至 7,764.6、道指 +0.4% 至 52,722.8；科技板块领涨，通信服务跌幅最大。各源时点不同，只记来源数字，不调和。
2. **芯片**：CNBC 14:26：AMD 涨近 4%，NVDA 涨超 2%，MU、MRVL 各涨超 2%，SMH +2%（SpaceX AI 业务增长九倍带动 AI 交易）。
3. **美债**：MT 14:11：2 年期 **4.79%**、10 年期 **5.11%**，盘中变化不大（第四档已报 20 年期拍卖 5.469%，续）。
4. **原油 / 贵金属**：MT 14:11：WTI −1.3% 至 **$96.58**、Brent −0.3% 至 **$108.50**（第四档 12:53 为 $97.22 / $108.89，小幅回落）；同稿引 CNBC：伊朗革命卫队周二称水雷阻止三艘油轮走霍尔木兹「未授权航线」。现货黄金 +0.2% 至 **$4,131.84**，白银 −0.5% 至 $57.71。
5. **日历**：META、TSLA、IBM、Southwest **今日盘后**（CNBC Meta 直播 14:28 已开）；NOK 明日 10/22 三季报（芬兰时间约 08:00 ≈ 13:00 HKT 10/22）；Fed press_all 本窗 **0**（议息前静默期，下周议息）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静**：本窗 Yahoo / GNews 无新稿；**无新 EDGAR**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续（转载）**：GuruFocus（GNews 14:18 收录）汇总 Susquehanna 目标价 $115→$105、维持 Neutral（第一档已报），并列 TD Cowen $95、JPMorgan 上调至 Neutral（$85）；称 INTC 近期约 $92、10/29 发三季报。Stocktwits（13:41）再发俄亥俄厂桁架稿，称亚利桑那厂目标 2028 年投产。**无新 EDGAR / 无 8-K**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **静**：本窗无新稿（窗前已有 Nokia / T-Mobile / NVIDIA 首次商用网 AI-RAN 通话博文，第一档 GTC Berlin 条已覆盖）；**无新 6-K**，续等 10/22。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续（涨幅较第四档收窄）**：CNBC 14:26：SpaceX **+7%**；MT 14:11：**+8.3%**（第四档 12:53 MT 为 +9.8%）。合并话题续：Yahoo 视频 14:17「Musk 称 SpaceX 与 Tesla 合并说得通」（财报 webcast 发言，续）；TIKR 14:07 引 Gary Black 称合并「不会增加多少价值」、预计约 $420/股全股票报价；Altimeter Gerstner 给 Tesla 合并情景 $420–$550 区间（Yahoo 13:42）；Saxo 估两家合并市值约 3.5 万亿美元（MT）。**Starlink / 乌克兰**：GNews 14:20 收录 CBS 稿「Musk 本人决定限制乌克兰使用 SpaceX 卫星网络」——CBS 首发于 10/20 21:17 ET（窗前，WSJ 首报），本窗为重现，非新事件。**EDGAR 本窗无** SPCX 新申报。

#### 选股 / 关注命中（摘要）
5. **【选股】TSLA** · CNBC 14:26 涨超 3%、MT 14:11 +3.6%；今日盘后财报，合并 / Robotaxi / Optimus / 资本开支为焦点（Yahoo 14:10 直播）。
6. **【选股】META** · 新墨西哥 250 亿美元罚款稿多家转载（Yahoo 13:44 / 14:01 / 14:23，第四档已报，续）；今日盘后财报。
7. **【选股】AMD / NVDA / MU** · 见宏观 2（CNBC 14:26）。
8. **【选股】AMZN / NVDA** · Business Insider（Yahoo 14:06 转）：亚马逊部分 Nvidia 芯片因缺电闲置在仓库。
9. **【选股】NFLX** · MT 14:11 −4.4%、CNBC 14:26 跌超 5%（四季度指引偏弱、下调广告收入指引，续）。
10. **【选股】BRK.B** · CNBC 直播：B 股 +0.5% 至 $543，创 52 周新高。
11. **【选股】CAT** · IronSight AI 与 Fast Iron 合作，为 Caterpillar 等经销商提供 AI 库存采集（Yahoo 13:50，非公司公告）。
12. **【选股】JPM** · EDGAR 例行 **424B2 ×3**。
13. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（13:41 ET 起，67/67）
- JPM：424B2 ×3（例行结构化票据，13:52 / 13:59 / 14:18 ET；另 13:41 / 13:42 两份第四档已报，已剔除）。
- **持仓公司无新申报；无 8-K、无 Form 4、无 Form 144。**

### 3. 盘中突发提示
- 持仓侧：**SPCX** 仍涨但幅度收窄（CNBC 14:26 +7% / MT 14:11 +8.3%，第四档约 +10%），合并评论续，乌克兰 Starlink 稿为旧闻重现；**INTC** 目标价 / 工厂稿转载；**IBKR**、**NOK** 本窗静。本窗无持仓公司新公告。
- 宏观：指数午后维持高位（CNBC 14:26 纳 +1.3% / 标普 +0.7% / 道 +317 点）；10 年期约 5.11%；WTI 跌至约 $96.6、Brent 约 $108.5；金价约 $4,132。本窗无新的重大宏观突发。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini Gateway 断；**关注列表暂不可用**（种子 NOK）。
- 区间可手动重跑。

---
来源：SEC EDGAR、CNBC RSS / 直播（14:26 ET）、Fed press RSS、Yahoo 个股 RSS、Google News RSS、MT Newswires（14:11 ET）、TIKR、Business Insider、GuruFocus / The Fly、Stocktwits、CBS News、Nokia / Fierce Network（经 WebSearch / WebFetch）。Finnhub 本档不可用。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-21 约 13:41 ET（01:41 HKT 10/22）· 定时 · 盘中新闻 · 第四档

模式：**盘中新闻 · 定时**（#134 · 部分降级；slot=`fourth ~13:41 ET / 01:41 HKT 10/22`）
时间窗（美东）：**2026-10-21 12:41 – 约 13:41 ET**（港时 00:41 – 01:41 HKT 10/22；接第三档终点）
触发：`2026-10-21T17:41:26.754Z`
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（ListMachines connected=false）；✅ **Mac mini 在线** · 8787 HMAC **OK** 但 Gateway **disconnected**（`connected=false`，`connectivity_state=disconnected`，`positions=[]`）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档无法取钥 → 降级为 EDGAR + 公开源
- SEC EDGAR ✅：12:41 ET 起，**67/67 读取成功**，本窗 **5** 份（13:09–13:42 ET），全部为 JPM 例行 424B2；**无 8-K / 无 Form 4 / 无 Form 144**；持仓四标的 **0**；与第三档 15 份无重复
- 公开 RSS ✅：CNBC Top 8 / Markets 0 / Tech 3 / Economy 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓 + 34 只焦点选股）、Google News、WebSearch / WebFetch（CNBC 直播 / 午盘异动、MT Newswires、AP、RTTNews、investingLive、Nokia IR、Panke 解禁表、Motley Fool）

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注种子 NOK）。**关注列表暂不可用**（面板 follow=0；引擎 watch=NOK）。

### 1. 宏观
1. **指数（午后）**：CNBC 直播（更新于 **13:21 ET**）：纳指综指 **+1.3%**、标普 500 **+0.7%**、道指 **+234 点（+0.5%）**，较第三档（12:38 ET 纳 +1% / 标普 +0.5% / 道 +142 点）进一步走高。MT Newswires **12:53 ET**：纳指 +1.2% 至 26,739.1、标普 +0.6% 至 7,757.9、道指 +0.4% 至 52,681.9。AP 约 12:50「SpaceX 带动 AI 股，华尔街走高」。各源时点不同，只记来源数字，不调和。
2. **美债**：**13:00 ET 20 年期国债增发 130 亿美元**：中标利率 **5.469%**（前次 5.420%），尾差 **0.9bp**（均值 0.2bp），投标倍数 **2.73**（前次 2.57），间接认购 58.2%（均值 65.2%）；investingLive 评级 C（RTTNews 13:12、investingLive 13:03）。同稿 10 年期约 **5.106%**、30 年期约 5.413%。本窗无新 VIX 口径（第二档 11:15 ET：16.79）。
3. **原油**：MT Newswires 12:53：WTI −0.6% 至 **$97.22**、Brent +0.1% 至 **$108.89**；EIA 原油库存降 310 万桶（预期降 34 万桶，第一档已报，续）。CNBC 13:27 专题：乌克兰无人机打击令俄罗斯柴油出口受重创，Trump 把柴油涨价归咎乌克兰（续）。
4. **加密 / 风险偏好**：CNBC 午盘异动（12:48）：比特币涨超 2%、站上 $84,000，Strategy +7%、MARA +3%；Quartz 13:11 称比特币逼近 $85,000。
5. **日历**：TSLA、META、IBM、Southwest **今日盘后**；NOK 明日 10/22 三季报（Nokia IR：芬兰时间约 08:00 ≈ 01:00 ET / 13:00 HKT 10/22）；SPCX 10/22 解禁（见持仓条）；Fed press_all 本窗 **0**（议息前静默期）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静**：本窗无新稿；Autonomous Trading（10:00 ET 发布，第一档已报）仅有转载（Investing.com 10:07、StockTitan）；Yahoo 13:30 一篇 Coinbase 稿被挂到 IBKR 标签，内容与 IBKR 无关。**无新 EDGAR**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续（媒体）**：CNBC 12:55 第三次重发俄亥俄晶圆厂首个主体桁架稿（「较计划至少晚 5 年、尚无大型外部客户」）；StocksToTrade 称 INTC 周三约 +2.3%（AI 押注与 Terafab 担忧交织）；MarketBeat：Susquehanna 目标价降至 $105、维持 Neutral（第一档已报的续）。**无新 EDGAR / 无 8-K**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **静**：本窗无新稿；Nokia IR 页 18:48 EEST（11:48 ET，窗前）显示纽交所 $9.20 +2.00%、赫尔辛基 €8.23 +1.13%；共识仍为 GAAP EPS €0.05、营收 €50.6 亿（Seeking Alpha，窗前）。**无新 6-K**，续等 10/22。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续（财报后大涨）**：MT Newswires 12:53：SpaceX **+9.8%**，领涨市值超 2000 亿美元的大盘股及纳指；CNBC 午盘异动 12:48：+10%，持有 SpaceX 股份的 EchoStar +8%，Rocket Lab +4%、Firefly +5%；Yahoo 13:01：Tesla 涨 4%，因 Musk 支持合并设想。**解禁口径分歧**：Yahoo 13:08 视频标题「23 亿股退出锁定」；Panke 按 424B4 时间表列 10/22 **至多约 13.1 亿股**（180 天组 28%）；Motley Fool（10/21）写约 9.115 亿股 + 10/26 约 3.19 亿股。各源不一致，以招股书为准，此处只列出处。**EDGAR 本窗无** SPCX 新申报。

#### 选股 / 关注命中（摘要）
5. **【选股】META** · **新**：新墨西哥州法院判 Meta 就 Cambridge Analytica 数据隐私案支付 **250 亿美元**罚款（州方获判 2195 亿美元后被减至 250 亿美元，年息 15%；CNBC 13:21 / Yahoo 13:18）；Meta 午盘涨 2%，今日盘后财报（CNBC 直播 13:42 开）。
6. **【选股】TSLA** · 午后约 +3~4%，今日盘后财报，合并 / Robotaxi / Optimus / 资本开支为焦点（Yahoo 13:01 / 13:30）。
7. **【选股】GOOGL** · 约 −2%：OpenAI 称其模型将通过 Google Cloud 向开发者开放（CNBC 12:48）。
8. **【选股】DELL** · 受 SMCI 上调指引带动，近 +5%（HPE +3%，SMCI +9%）（CNBC 12:48）。
9. **【选股】NFLX** · 近 −5%（全年营收收窄至 511 亿美元）；UBS 称基本面定位未变（Yahoo 12:55）。
10. **【选股】BE** · 涨超 6%，周四三季报前（CNBC 12:48；第三档已报，续）。
11. **【选股】NVDA / MU / CRWV / NBIS** · 黄仁勋谈 OpenShell 保护 AI 代理（Yahoo 13:30）；Micron 发布 HBM / DRAM / NAND 路线图（13:04）；Yahoo 13:01 称 SpaceX 定价或助新云厂商回升（CRWV 一周跌近 25%）。
12. **【选股】JPM** · EDGAR 例行 **424B2 ×5**。
13. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（12:41 ET 起，67/67）
- JPM：424B2 ×5（例行结构化票据，13:09 / 13:25 / 13:27 / 13:41 / 13:42 ET）。
- **持仓公司无新申报；无 8-K、无 Form 4、无 Form 144。**

### 3. 盘中突发提示
- 持仓侧：**SPCX** 续涨约 10%（MT Newswires 12:53 +9.8%），10/22 解禁股数各源不一；**INTC** 工厂进度稿续；**IBKR**、**NOK** 本窗静。本窗无持仓公司新公告。
- 宏观：午后指数续走高（CNBC 13:21 纳 +1.3% / 标普 +0.7% / 道 +0.5%）；20 年期国债拍卖尾差 0.9bp、中标利率 5.469%；Brent 约 $109、WTI 约 $97；比特币站上 $84k。选股侧新事件：Meta 被判 250 亿美元罚款（盘后财报前）。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini Gateway 断；**关注列表暂不可用**（种子 NOK）。
- 区间可手动重跑。

---
来源：SEC EDGAR、CNBC RSS / 直播 / 午盘异动、Fed press RSS、Yahoo 个股 RSS、Google News RSS、MT Newswires / AP / RTTNews / investingLive / Nokia IR / Panke / Motley Fool / StocksToTrade / MarketBeat（经 WebSearch / WebFetch）。Finnhub 本档不可用。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-21 约 12:41 ET（00:41 HKT 10/22）· 定时 · 盘中新闻 · 第三档

模式：**盘中新闻 · 定时**（#134 · 部分降级；slot=`third ~12:41 ET / 00:41 HKT 10/22`）
时间窗（美东）：**2026-10-21 11:36 – 约 12:41 ET**（港时 23:36 HKT 10/21 – 00:41 HKT 10/22；接第二档终点）
触发：`2026-10-21T16:41:10.896Z`
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（ListMachines connected=false）；✅ **Mac mini 在线** · 8787 HMAC **OK** 但 Gateway **disconnected**（`connectivity_state=disconnected`，`positions=[]`）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档无法取钥 → 降级为 EDGAR + 公开源
- SEC EDGAR ✅：11:36 ET 起，**67/67 读取成功**，本窗 **15** 份（11:42–12:38 ET），全部为 JPM 例行 424B2；**无 8-K / 无 Form 4 / 无 Form 144**；持仓四标的 **0**；与第二档 18 份无重复
- 公开 RSS ✅：CNBC Top 11 / Markets 2 / Tech 4 / Economy 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓 + 34 只焦点选股）、Google News、WebSearch / WebFetch（CNBC 直播、Reuters、AP、Radiocor、Investing.com、Inderes）

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注种子 NOK）。**关注列表暂不可用**（面板 follow=0；引擎 watch=NOK）。

### 1. 宏观
1. **指数（午盘）**：CNBC 直播 **12:38 ET** 口径：纳指综指 **+1%**、标普 500 **+0.5%**、道指 **+142 点（+0.3%）**；科技回流由 SpaceX / Tesla 带动。较早口径对照：AP 11:30 ET 标普 +0.4% / 道 +127 点 / 纳 +1%；Radiocor 15:18 GMT（11:18 ET）道 +0.07% / 标普 +0.34% / 纳 +0.86%。各源时点不同，只记来源数字，不调和。本窗**无新的 10 年美债 / VIX 盘中口径**（第二档 11:15 ET：10 年 5.111%、VIX 16.79）。
2. **芯片链**：CNBC 12:38：AMD 约 +3%、NVDA 近 +2%、MU / MRVL 各约 +2%、SMH 近 +1%；Moody's 把 TSMC 评级上调至 **Aa2**（Yahoo 约 12:16）；Micron 称对手 DRAM 设计有「根本问题」、2027 年推 3D DRAM（约 12:18）。
3. **原油 / 地缘**：Reuters（稿件更新约 11:41 ET）：Brent 10:50 ET **$109.04（+0.2%）**、WTI **$97.72（−0.1%）**，两者日内一度涨约 $2、Brent 仍近五个月高；克里姆林宫称普京同意最早下月恢复美方斡旋的俄乌谈判；霍尔木兹船只遇袭续。IBD 11:43：WTI 约 $97。United Airlines 因燃油成本下调 Q4 利润指引（预计 Q4 燃油均价 $4.80/加仑），股价仍约 +4%（CNBC）。CNBC 12:18：乌克兰无人机重创俄柴油出口（第二档已报，续）。
4. **突发 / 其他**：CNBC **12:17**：PHP 语言曝严重漏洞，欧洲多国政府网站等下线，修复已部署。CNBC 12:16：「市场脆弱平静将从周五起受考验」。Netflix 跌超 5%（CNBC 12:38）；Berkshire B 创新高约 $543（CNBC）。
5. **日历**：TSLA、META、IBM、Southwest **今日盘后**；NOK 明日 10/22 三季报（Inderes：芬兰时间 08:00 发布 ≈ 01:00 ET / 13:00 HKT 10/22）；Fed press_all 本窗 **0**（下周议息前静默期）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **旧闻转载**：AD HOC NEWS 约 11:55「BMO 目标价降至 $100」——经核为 **10/16** 旧稿（BMO 105→100、维持 Outperform；TheFly / Investing.com 10/16 原稿）。本窗**无新公司公告、无新 EDGAR**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续（媒体）**：CNBC 12:03 重发俄亥俄晶圆厂首个主体桁架稿（第二档 11:00 已报）；Yahoo 约 11:46「Intel 推进亚利桑那、俄亥俄工厂项目，芯片需求前景改善」；Seeking Alpha 12:07 观点文。**无新 EDGAR / 无 8-K**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **静**：本窗无新稿；财报前共识（Seeking Alpha 09:51 ET，窗前）GAAP EPS €0.05、营收 €50.6 亿；MarketWatch 10/20 前瞻：焦点为是否上调全年指引与元件供给。**无新 6-K**，续等 10/22。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续（财报后大涨）**：CNBC 12:08 / 12:38「SpaceX 涨约 10%」，Q3 营收 +161%、AI 业务增长九倍，与 Tesla 已成立特委会商议合并；Proactive 11:58「AI 基础设施带动扭亏，但资本开支攀升」；StockTwits 11:44 解读 JPM $500 目标价（第一档已报的续）；CNBC 12:01 Musk 称合并是「好主意」、Tesla 盘后财报；CNBC 11:58 Gerstner 谈 Musk 经 Trump Accounts 赠股；Decrypt 12:16 合并后约 3 万枚比特币持仓题头。**EDGAR 本窗无** SPCX 新申报；10/22 约 13 亿股解禁（盘前档已报）。

#### 选股 / 关注命中（摘要）
5. **【选股】TSLA / META** · 今日盘后财报；TSLA 午盘涨超 3%（CNBC 12:38）；META 盘前上涨、CNBC 开财报直播（12:20）。
6. **【选股】NVDA / AMD / MU / TSM** · 见宏观第 2 条（午盘芯片走强、TSMC 评级上调、Micron 3D DRAM）；黄仁勋谈 RTK Spark（约 12:31）。
7. **【选股】NFLX** · 跌超 5%（全年营收指引低于预期、下调广告营收指引，CNBC）；Wedbush 称广告需求完好（约 12:27）。
8. **【选股】GOOGL / AMZN / MSFT / AAPL** · Alphabet 约 −2%（Pichai 称云业务为 AI 容量让出营收，约 11:48），Amazon 微跌、Microsoft 持平；Morgan Stanley 称 Apple 财报前布局「略具挑战」（约 11:41）。
9. **【选股】BRK.B** · 创 52 周新高约 $543（CNBC）。
10. **【选股】JPM** · EDGAR 例行 **424B2 ×15**。
11. **【选股】BE** · Musk 称电力是 AI 真正瓶颈，Bloom Energy 财报前约 +7%（24/7 Wall St. 约 11:57）。
12. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（11:36 ET 起，67/67）
- JPM：424B2 ×15（例行结构化票据，11:42–12:38 ET）。
- **持仓公司无新申报；无 8-K、无 Form 4、无 Form 144。**

### 3. 盘中突发提示
- 持仓侧：**SPCX** 续涨约 10%（CNBC 午盘口径）+ 合并题材续；**INTC** 工厂进度媒体稿续；**IBKR** 仅 10/16 旧稿转载；**NOK** 静等财报。本窗无持仓公司新公告。
- 宏观：午盘纳指约 +1%、标普 +0.5%（CNBC 12:38），芯片走强；Brent 约 $109、近五个月高；PHP 漏洞致欧洲政府网站下线。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini Gateway 断；**关注列表暂不可用**（种子 NOK）。
- 区间可手动重跑。

---
来源：SEC EDGAR、CNBC RSS / 直播、Fed press RSS、Yahoo 个股 RSS、Google News RSS、Reuters / AP / Radiocor / Investing.com / Inderes / MarketWatch（经 WebSearch / WebFetch）。Finnhub 本档不可用。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-21 约 11:36 ET（23:36 HKT 10/21）· 定时 · 盘中新闻 · 第二档

模式：**盘中新闻 · 定时**（#134 · 部分降级；slot=`second ~11:36 ET / 23:36 HKT 10/21`）
时间窗（美东）：**2026-10-21 10:42 – 约 11:36 ET**（港时 22:42 – 23:36 HKT；接第一档终点）
触发：`2026-10-21T15:36:17.720Z`
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（ListMachines connected=false）；✅ **Mac mini 在线** · 8787 HMAC **OK** 但 Gateway **disconnected**（`connectivity_state=disconnected`，`positions=[]`）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档无法取钥 → 降级为 EDGAR + 公开源
- SEC EDGAR ✅：10:42 ET 起，**67/67 读取成功**，本窗 **18** 份，全部为 JPM 例行 424B2；**无 8-K / 无 Form 4 / 无 Form 144**；持仓四标的 **0**（第一档 JPM 424B2 ×4、AEP Form 4 ×2 已过滤）
- 公开 RSS ✅：CNBC Top 7 / Markets 1 / Tech 1 / Economy 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓 + 34 只焦点选股）、Google News、WebSearch / WebFetch（Reuters、AP、Proactive 直播、SquawkNews、Investing.com）

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注种子 NOK）。**关注列表暂不可用**（面板 follow=0；引擎 watch=NOK）。

### 1. 宏观
1. **指数（盘中段）**：SquawkNews 约 **11:15 ET**（15:15 UTC）跨资产口径：标普 500 **+0.32%**、纳指 100 **+0.93%**、罗素 2000 **+0.52%**；VIX **16.79（−3%）**；10 年美债 **5.111%（−0.6bp）**、5 年 4.929%、30 年 5.418%；美元指数 +0.08%。较早口径对照：AP 约 10:15 ET 道 −30 点（−0.1%）/ 标普约平 / 纳 +0.4%；Reuters 09:54 ET 道 +0.17% / 标普 +0.23% / 纳 +0.56%，费城半导体 +1.2%。各源时点不同，只记来源数字，不调和。
2. **原油 / 地缘（新）**：Brent **突破 $110**（GreekReporter 约 10:57「Middle East tensions」）、Crux Investor 约 11:18 称 Brent **五个月高位**（霍尔木兹航运威胁、胡塞袭击沙特能源设施）；XTB 约 11:14 EIA 原油库存降幅超预期但馏分油增加；SquawkNews 11:15 口径 WTI 约 −0.04%（日内基本平）。CNBC 约 11:35：乌克兰无人机打击令俄罗斯柴油出口受重创，Trump 把柴油涨价归咎乌克兰（中期选举两周后）。
3. **企业 / 行业面**：Super Micro 上调指引后约 +12%（Reuters），Dell/HPE 跟涨；Netflix 遭多家券商下调目标价（Yahoo 约 11:23）；eBay 裁员 9%（CNBC 约 11:17）；Salesforce 收购 Braze（CNBC 约 11:27）；CNBC 约 11:30：高盛/摩根大通/大摩今年股票交易收入约 $520 亿、占约 80% 份额。
4. **日历**：TSLA、META **今日盘后**财报；NOK 明日 10/22 三季报；Fed press_all 本窗 **0**（下周议息前静默期）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **续**：Autonomous Trading 转载续（Investing.com、StockTitan 原稿复述）；本窗**无新公司公告、无新 EDGAR**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **新（媒体）**：CNBC **11:00 ET**「Intel 俄亥俄晶圆厂完成首个主体桁架安装」，该厂较原计划至少晚 5 年、仍未宣布大型外部客户。另：Susquehanna 芯片目标价调整（Seeking Alpha 约 11:03，第一档已报的续）；24/7 Wall St. 约 11:04「SpaceX 一句话带动 NVDA/INTC/SNDK 反弹」。**无新 EDGAR / 无 8-K**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **静**：GuruFocus 约 11:12 财报前瞻（关注股息可持续性）；本窗**无新 6-K**，续等 10/22。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续（财报后大涨 + 券商点评）**：Morgan Stanley 称 Q3 与算力扩建强化 AI 增长逻辑（Yahoo 约 11:22）；BofA 称 Q3 超预期由 Super Intelligence、Connectivity 分部驱动（约 10:53）；Musk 称 2027 年末营收年化或达 $1 万亿（约 10:50）。Proactive **11:05 ET**：Musk 支持与 Tesla 合并的战略逻辑但称远未确定，需两个特委会谈条款并经 Tesla 股东投票。另：欧盟要求 SpaceX 恢复对乌克兰的完整 Starlink 服务（Anadolu 约 10:52）；Larry Ellison 以所持 Tesla/SpaceX 股票质押融资（24/7 Wall St. 约 11:27）。涨幅口径仍为第一档报的约 +9%～+11%（Reuters 10.7%）。**EDGAR 本窗无** SPCX 新申报；10/22 约 13 亿股解禁（盘前档已报）。

#### 选股 / 关注命中（摘要）
5. **【选股】TSLA / META** · 今日盘后财报；TSLA 随合并题材续涨（Reuters 约 +3.7%）；META「财报前上涨」（IBD 约 11:03）。
6. **【选股】NFLX** · 财报后遭券商集体下调目标价（Yahoo 约 11:23）；BofA 称 Q3「不改变叙事」（约 11:11）。
7. **【选股】NVDA / AMD / DELL / CRWV / NBIS / MU** · 黄仁勋谈 AI 瓶颈「持续转移」（约 11:15）；CrowdStrike 扩大与 NVIDIA AI 智能体安全合作；Dell 随 Super Micro 跳涨；CRWV 债务与客户集中度看空文（约 11:06）；Burry 做空 Nebius 题头（约 11:10）；MU 财报前预期上调榜（约 11:02）。
8. **【选股】JPM** · EDGAR 例行 **424B2 ×18**；CNBC 约 11:30 三大投行股票交易收入题头。
9. **【选股】GOOGL / AMZN / AAPL** · Pichai 称云业务为 AI 竞赛牺牲收入（约 10:49）；Apple 扩大美国 iPhone 供应商网络（约 11:05）。
10. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（10:42 ET 起，67/67）
- JPM：424B2 ×18（例行结构化票据）。
- **持仓公司无新申报；无 8-K、无 Form 4、无 Form 144。**

### 3. 盘中突发提示
- 持仓侧：**INTC** 俄亥俄晶圆厂进度报道（媒体，非公司申报）；**SPCX** 券商点评（MS / BofA）+ 合并「远未确定」表态续；**IBKR / NOK** 本窗无新硬稿。
- 宏观：Brent 破 $110、五个月高位（中东航运风险）；纳指 100 约 +0.9%（11:15 口径），标普小涨、VIX 回落；TSLA / META 盘后。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini Gateway 断；**关注列表暂不可用**（种子 NOK）。
- 区间可手动重跑。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、Reuters / AP / Proactive Investors / SquawkNews / Investing.com（经 WebSearch / WebFetch）。Finnhub 本档不可用。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-21 约 10:42 ET（22:42 HKT）· 定时 · 盘中新闻 · 第一档

模式：**盘中新闻 · 定时**（#134 · 部分降级；slot=`first ~10:42 ET / 22:42 HKT 10/21`）
时间窗（美东）：**2026-10-21 09:32 – 约 10:42 ET**（港时 21:32 – 22:42 HKT；接盘前新闻终点）
触发：`2026-10-21T14:42:20.816Z`
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（ListMachines connected=false）；✅ **Mac mini 在线** · 8787 HMAC **OK** 但 Gateway **disconnected**（`connectivity_state=disconnected`，`positions=[]`）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档无法取钥 → 降级为 EDGAR + 公开源
- SEC EDGAR ✅：09:32 ET 起，**67/67 读取成功**，本窗 **6** 份（JPM 424B2 ×4、AEP Form 4 ×2；**无 8-K / 无 Form 144**；持仓四标的 **0**）
- 公开 RSS ✅：CNBC Top 6 / Markets 1 / Tech 2 / Economy 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+34 只焦点选股）、Google News、WebFetch（IBKR 新闻稿原文）、WebSearch（Reuters / CNBC / WSJ / Bloomberg 开盘口径）

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注种子 NOK）。**关注列表暂不可用**（面板 follow=0；引擎 watch=NOK）。

### 1. 宏观
1. **开盘：SpaceX 财报带动 AI 交易回暖**：Reuters 开盘口径道 **+157（+0.30%）至 52,652.85**、标普 **+0.31% 至 7,736.43**、纳 **+0.67% 至 26,601.73**。CNBC 直播约 **10:19 ET** 口径收窄：纳 **+0.4%**、标普约**平**、道 **−26 点（−0.1%）**；AMD、NVDA 各约 +2%，SMH 约 +1%+。Bloomberg 记芯片指数约 **+1.4%**。只记来源数字，不调和。
2. **风险提示类**：WSJ 约 10:08 记法国借贷成本升至 **24 年高位**；Ken Griffin 称 AI 行情中「almost certainly bubbles」；Bloomberg 记 BlackRock Fink 提数据中心建设放缓的通胀风险；CNBC 约 09:44 neocloud 商业模式质疑（Nebius 回应算力价格上涨）。
3. **原油 / 地缘**：Yahoo 盘前口径 Brent 约 **$109**、WTI 约 **$98**；EIA 原油库存降幅超预期题头（约 10:36）。CNBC 约 10:30 俄乌和谈（Witkoff 奥斯陆言论）。Fed press_all 本窗 **0**（10/28 前静默期）。
4. **日历**：TSLA、META **今日盘后**财报；NOK 明日 10/22 约 08:00 芬兰时间（≈13:00 HKT）三季报；SPCX 约 13 亿股 10/22 解禁（盘前档已报）；美国中期选举 11/3（Alpine Macro 题头）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **新：公司发布「IBKR Autonomous Trading」**（Business Wire **10:00 ET**）：合资格客户可授权已连接的 AI 平台，在独立的「AI Partition」子账户内按客户自定规则监控 75,000+ 股票/期权/ETF 并**无需逐笔确认**提交订单；资金从主账户划入，上线初期有资金和资格限制。原有 AI Integration（MCP 接 ChatGPT/Claude/Grok 等，生成指令后人工审核提交）保留。**无新 EDGAR**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **新：目标价下调**：TD Cowen 目标价 **$115 → $95**（AD HOC NEWS 约 10:26）；Susquehanna 芯片财报前瞻调高 AMD/QCOM、**下调 INTC/COHR**（Stocktwits 约 10:30）。Musk 在 SpaceX 电话会谈 Terafab（SpaceX/Tesla/Intel 合作芯片项目）目标，媒体口径分化：Yahoo 约 09:39「Intel Stock Rises」、Barron's 约 10:05「Intel Stock Is Under Pressure」。财报 10/29 盘后。**无新 EDGAR**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **静、等明日财报**：BofA 维持 €16 目标价（AD HOC NEWS 约 09:46）；NVIDIA GTC Berlin AI-RAN 题头（约 10:04）。**无新 6-K**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续（财报后首个交易日大涨）**：CNBC 约 10:19 记约 **+11%**、CNBC Top 约 10:21「jumps 8%」、Forbes 约 10:35「Surges 10%」、Yahoo 约 10:14「best day in 2 months」。JPMorgan 称股价「will triple」（CNBC Markets 约 09:52；目标价 $500 盘前档已报）。Musk 确认 SpaceX/Tesla 已设特别委员会讨论合并（NYT 约 09:53）。**EDGAR 本窗无** SPCX 新申报（8-K 业绩盘前档已报）。

#### 选股 / 关注命中（摘要）
5. **【选股】TSLA / META** · 今日盘后财报；TSLA 随合并题材盘中约 +2%（CNBC 10:19），Optimus/Robotaxi 前瞻；META CapEx 前瞻（多篇 Yahoo 约 09:33–10:33）。
6. **【选股】NFLX** · 财报后约 **−5%+**（Yahoo 约 10:05）；广告收入预期下调约 10%；DB 称「buy the dip」、另有券商下调（Yahoo 约 09:43）。
7. **【选股】NVDA / AMD / CRWV / NBIS / DELL** · NVDA 约 +2%，GTC Berlin 发布模块化 AI 工厂；AMD 约 +2%，Susquehanna 调高目标；CRWV/NBIS neocloud 商业模式争论续。
8. **【选股】JPM** · EDGAR 仅例行 **424B2 ×4**；CNBC 约 09:30 三大投行 AI 行情股票交易收入题头。
9. **【选股】AEP** · EDGAR **Form 4 ×2**（内部人持股变动申报，例行）。
10. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（09:32 ET 起，67/67）
- JPM：424B2 ×4（09:39–10:28 ET），例行。
- AEP：Form 4 ×2（09:42、09:48 ET）。
- **持仓公司无新申报；无 8-K、无 Form 144。**

### 3. 盘中突发提示
- 持仓侧：**IBKR** 发布 AI 自主交易新功能（公司新闻稿）；**INTC** 遭 TD Cowen（$115→$95）、Susquehanna 下调目标价；**SPCX** 财报后首日约 +8%～+11%（各源口径）；**NOK** 明日财报前平静。
- 宏观：AI/芯片带动纳指走强，道指开盘小涨后约 10:19 转小跌；法债收益率 24 年高、Griffin 泡沫警告；TSLA/META 盘后。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini Gateway 断；**关注列表暂不可用**（种子 NOK）。
- 区间可手动重跑。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、Business Wire（经 Yahoo）、Reuters/CNBC/WSJ/Bloomberg（经 WebSearch）。Finnhub 本档不可用。只读，不下单，不含买卖建议。
