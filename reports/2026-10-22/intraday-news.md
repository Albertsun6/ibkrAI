## 盘中 · 2026-10-22 约 15:40 ET（03:40 HKT 10/23）· 定时 · 盘中新闻 · 第六档

模式：**盘中新闻 · 定时**（#134 · 部分降级；slot=`sixth ~15:40 ET / 03:40 HKT 10/23`）
时间窗（美东）：**2026-10-22 14:42 – 约 15:40 ET**（港时 02:42 – 03:40 HKT 10/23；接第五档终点；收盘前约 20 分钟）
触发：`2026-10-22T19:40:15.649Z`
行情状态：本报告**不取价做交易判断**；下列涨跌幅只引用 Yahoo Finance 盘中面板 / 新闻稿原文（各源时点不一；Yahoo 用近两日收盘序列核对日涨跌）。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC（`/tmp/asst_get.py`）**GET `/assistant/v1/positions` OK 但 `positions=[]`**，status `connected=false` / `connectivity_state=disconnected`（Gateway 断）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1；快照后若有成交，股数可能不准）；选股复用种子（`universe.json` / `stock_picks.json`）；watchlist HMAC 读到峰哥关注 **NOK**（面板 follow=0）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级；公司新闻改走 EDGAR + CNBC/Yahoo/GNews/WebFetch
- SEC EDGAR ✅：14:42 ET 起申报，**67/67 读取成功**，本窗 **8** 份（**JPM 424B2 ×7** + **FWP ×1**，14:51–15:33 ET，例行）；**无 8-K / 6-K / Form 4 / 144**；持仓四标的 **0**
- 公开 RSS ✅：CNBC Top 9 / Tech 3 / Markets 0 / Economy 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓 + 焦点选股）、Google News、WebFetch（CNBC Trump–Musk Starlink / Meta FCF / oil Brent 收盘口径）、Yahoo chart 尾盘报价核对

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；峰哥关注 NOK 本档 Mac mini watchlist HMAC 确认）。

### 1. 宏观
1. **油价尾盘定调（新收盘口径）**：CNBC oil（RSS **15:19 ET** / 稿更新）：**Brent 收盘约 $113.17（+4%）**，为 **5 月 4 日以来最高**；**WTI 结算约 $99.47（+2.4%）**。驱动续：纽时美以拟中期选举后对伊再动手、特朗普称「fairly soon」、胡塞袭击沙特 / 非紧急人员撤离。Yahoo chart 核对：**BZ=F ≈ $113.18（+4.0% vs 昨收）**、**CL=F ≈ $99.37（+2.3%）**。第五档「触及 ~$113」本窗以**收盘价**确认。
2. **Meta / AI 开支抛压（续，尾盘稿）**：CNBC Tech（RSS **15:40 ET**）：**META 约 −7%**，Q3 **FCF −$21.2 亿**、全年 capex **$1350–1450 亿**（下沿上调）、拟发非投票 **Class C**；CDS 利差创新高。Yahoo 尾盘约 **$643.3（−7.8% vs 昨收 $697.52）**——较第五档价量基本持平，属**续**。
3. **指数（尾盘）**：Yahoo：**纳指 ^IXIC ≈ −2.86%**（≈25,938）、**标普 ^GSPC ≈ −1.44%**（≈7,646）、**道指 ^DJI ≈ −0.07%**（≈52,821）——纳/标普与第五档（−2.8% / −1.5%）相近；道指由第五档约 −0.2% **收窄至近平**。
4. **10 年期仍处 5% 下方（续）**：Yahoo **^TNX ≈ 4.953%**（昨收约 5.146%）；本窗无新 Fed 稿（press_all **0**）。
5. **芯片链（续/略加深）**：Yahoo 尾盘：**LRCX ≈ −12.3%**、**SOXX ≈ −7.2%**、**AMAT ≈ −8.0%**、**AMD ≈ −8.9%**、**MU ≈ −6.7%**——较第五档 Lam/SOXX 抛压略加深或持平。
6. **突发（池外续）**：**Moderna（MRNA）** CNBC **15:26 ET** 泄密/暴跌头条仍在 Top（第五档已报，本窗**续一句**）。
7. **其他头条（非并集）**：CNBC 15:34 政治广告/Ramaswamy 等，与股票池无交，不展开。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静（续）**：本窗 Yahoo / GNews **0** 条公司稿；**无新 EDGAR**。Yahoo 尾盘约 **$82.31（−3.5%）**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **跌幅加深至约 −8.4%（新价量）**：本窗无重大新公司新闻；芯片链拖累续。Yahoo 尾盘约 **$85.14（−8.4%）**（第五档约 −7.4%）。**无新 EDGAR**。下周 10/29 盘后财报（续）。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **约 −15% 价量续；本窗无新公司稿**：Yahoo 尾盘约 **$7.86（−15.1%）**。第五档 ICEYE–乌克兰国防部 LOI（Yahoo 13:52）**续一句**；本窗 Yahoo/GNews 持仓窗内 **0** 新条。**无新 6-K**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **约 −8.8%（略收于第五档 −9%）+ Trump 请 Musk 解除 Starlink 限速（新）+ 选举/Skydance 续**：Yahoo 尾盘约 **$145.25（−8.8% vs 昨收 $159.31）**。**新**：CNBC（RSS **15:05 ET**，稿约 14:35 EDT）——据 WSJ，特朗普致电 Musk，要求放宽其对乌克兰所用 **Starshield**（军用级 Starlink）的限速；官员称通话后系统「working more normally」；Blumenthal 参议员对 SpaceX/国防部发函质询。CNBC Tech **15:09** 选举开支约 **$3.66 亿** / SpaceX 联邦合同稿**更新**（第五档 14:37 主题**续**）。CNBC Top **15:34** Musk→**Skydance ~$10 亿**（Semafor；第五档 14:02 已报，本窗 RSS 再推为**续**）。Starlink 替代需求稿（14:55）相对第五档 14:38 **续**。GNews：SpaceX 随科技股下挫复盘（Yahoo 15:20）等。Gerstner 算力主题**续一句**。**无 EDGAR**。

#### 选股 / 关注命中（摘要）
5. **【选股】META** · 见宏观；Yahoo ≈ −7.8%；CNBC 15:40 FCF/Class C 尾盘更新稿。
6. **【选股】NVDA / AMD / AMAT / MU / TSM / LRCX** · 芯片抛压续；NVDA Yahoo ≈ −4.6%；见宏观 5。
7. **【选股】TSLA** · 与 SPCX/Skydance / 合并 buzz 评论续（Yahoo/GNews）；Yahoo ≈ −2.4%。
8. **【选股】JPM** · EDGAR 例行 **424B2 ×7 + FWP ×1**（14:51–15:33 ET）。
9. **【选股】IBM** · Yahoo 尾盘约 **$251.8（≈平）**；本窗无新重大公司稿（盘后窗口若有更新未在本档截止前出现）。
10. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（14:42 ET 起，67/67）
- JPM：424B2 ×7（15:33 / 15:33 / 15:24 / 15:17 / 15:08 / 14:58 / 14:54 ET）+ FWP ×1（14:51 ET）。
- **持仓公司无新申报；无 8-K / 6-K。**

### 3. 盘中突发提示
- 持仓侧：**SPCX** 尾盘约 **−8.8%**（Yahoo）+ **Trump→Musk 解除 Starlink/Starshield 限速**（CNBC/WSJ 15:05）+ Skydance/选举**续**；**NOK** 约 **−15%** 价量续、本窗无新稿；**INTC** 约 **−8.4%**（加深）；**IBKR** 静约 −3.5%。本窗无持仓公司新 EDGAR。
- 宏观：**Brent 收盘 ~$113.17**（CNBC）；**META 约 −7–8%** FCF/AI 开支续；纳指约 −2.9%、标普 −1.4%、道指近平；10 年期仍 ~4.95%；Lam/SOXX 续挫。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 positions 空（Gateway 断）；**关注列表暂不可用**（峰哥关注 NOK 本档 HMAC 确认）。
- 今日盘后 NEM / BE（续）；下周 Intel 10/29 盘后（续）。

---
来源：SEC EDGAR、CNBC RSS（Trump–Musk Starlink / Meta FCF / oil Brent 收盘 / Skydance 续 / 选举续 / Moderna）、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch（CNBC Trump–Starlink / Meta / oil）、Yahoo chart。Finnhub 本档不可用。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-22 约 14:42 ET（02:42 HKT 10/23）· 定时 · 盘中新闻 · 第五档

模式：**盘中新闻 · 定时**（#134 · 部分降级；slot=`fifth ~14:42 ET / 02:42 HKT 10/23`）
时间窗（美东）：**2026-10-22 13:41 – 约 14:42 ET**（港时 01:41 – 02:42 HKT 10/23；接第四档终点）
触发：`2026-10-22T18:42:13.453Z`
行情状态：本报告**不取价做交易判断**；下列涨跌幅只引用 Yahoo Finance 盘中面板 / 新闻稿原文（各源时点不一）。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 `healthz` `connected=false` / `account_ready=false`，HMAC（`/tmp/asst_get.py`）**GET `/assistant/v1/positions` OK 但 `positions=[]`**（Gateway 断）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1；快照后若有成交，股数可能不准）；选股复用种子（`universe.json` / `stock_picks.json`）；watchlist HMAC 读到峰哥关注 **NOK**（面板 follow=0）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级；公司新闻改走 EDGAR + CNBC/Yahoo/GNews/WebFetch
- SEC EDGAR ✅：13:41 ET 起申报，**67/67 读取成功**，本窗 **14** 份，均为 **JPM 424B2**（13:42–14:37 ET，例行定价补充）；**无 8-K / 6-K / Form 4 / 144**；持仓四标的 **0**
- 公开 RSS ✅：CNBC Top 11 / Tech 3 / Markets 1 / Economy 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓 + 焦点选股）、Google News、WebFetch（CNBC Meta FCF / Skydance $1B / Starlink 替代更新 / 选举开支 / Moderna 泄密 / oil Brent $113；Yahoo ICEYE–Nokia LOI）、Yahoo chart 盘中报价核对

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；峰哥关注 NOK 本档 Mac mini watchlist HMAC 确认）。

### 1. 宏观
1. **Meta / AI 开支担忧加深（新）**：CNBC（RSS/稿约 **14:38 ET**，初发午前）：**META 约 −7%**，Q3 **自由现金流 −$21.2 亿**、全年 capex 区间下沿上调至 **$1350–1450 亿**、拟发非投票 **Class C**；CDS 利差创新高。Yahoo 盘中约 **$642.9（−7.8%）**。IBD/Yahoo 复盘「AI spending fears reignite」（约 14:29）。第四档已报的 FCF/CDS 主题**本窗以价量与更新稿加深**。
2. **油价再冲高（新价）**：CNBC oil（RSS **14:08 ET**）：**Brent 触及约 $113.40**（5 月来高）、稿称现约 **$113.25（+4%）**；WTI 约 **$100**。Yahoo chart：**BZ=F ≈ $112.98（+3.8%）**、**CL=F ≈ $99.31（+2.2%）**。驱动续：纽时美以拟中期选举后对伊再动手、特朗普称「fairly soon」、胡塞袭击沙特；第四档沙特撤离**不复述**。
3. **指数（续/略加深）**：Yahoo 盘中约 **纳指 ^IXIC −2.77%**（≈25,963）、**标普 ^GSPC −1.45%**（≈7,645）、**道指 ^DJI −0.22%**（≈52,738）——较第四档（纳 −2.4% / 标普 −1.3% / 道指近平）略加深。
4. **10 年期仍处 5% 下方（续）**：Yahoo **^TNX ≈ 4.949%**（较昨收 5.146% 约 −20 bp）；第四档「跌破 5% / 逾两年最大单日跌幅」**续**，本窗无新 Fed 稿（press_all **0**）。
5. **芯片链抛压（续）**：Yahoo：**LRCX ≈ −11.6%**、**SOXX ≈ −6.5%**、**SOXL ≈ −19.5%**；Yahoo 13:50「Chip rebound undone after Lam」。GE Vernova 等 AI 基建名随 Meta 再挫（Yahoo/IBD 约 13:41–14:39，GEV 约 −10% 量级）。
6. **突发（池外但头条）**：**Moderna（MRNA）** CNBC **14:28/14:41 ET**：个性化癌症疫苗 III 期部分数据提前泄露，盘中曾跌约 **25%**（尽管完整数据看似阳性）；Yahoo 约 **−23%**。不在并集，仅作盘中突发记录。
7. **其他**：CNBC **14:02** Elon Musk 向 **Skydance** 注资约 **$10 亿**（Semafor 首报；与 SPCX 条交叉）；Ackman 称 2027 看好（13:53，评论）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静（续）**：本窗 Yahoo / GNews **0** 条公司稿；**无新 EDGAR**。Yahoo 盘中约 **$82.24（−3.6%）**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **跌幅续（约 −7.4%）**：本窗无重大新公司新闻；Yahoo 13:50 Lam 抛压复盘、14:25 Nvidia 进军 CPU/agent 评论提及 Intel。Yahoo 盘中约 **$86.06（−7.4%）**。**无新 EDGAR**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **跌幅加深至约 −15%（新价量）+ ICEYE/乌克兰主权卫星通信 LOI（新）**：Yahoo 盘中约 **$7.87（−15.0%）**。**新**：Nokia 稿（Yahoo **13:52 ET**）——ICEYE 与 Nokia 同乌克兰国防部签署 **Letter of Intent**，探索主权卫星通信（芬兰总理访乌期间宣布）；本月初 ICEYE–Nokia 已宣布政府 LEO 宽带合作。另有 Agentic AI 推进评论（Yahoo 14:12）。第三档结构性成本/六个月低位**续**。**无新 6-K**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **跌幅扩至约 −9.0%（新价量）+ Musk→Skydance $10 亿（新）+ 选举/Starlink 替代更新（新/续）**：Yahoo 盘中约 **$144.93（−9.0%）**（昨收 $159.31）。**新**：CNBC **14:02 ET**——Musk 向 David Ellison 的 **Skydance** 注资约 **$10 亿**（Semafor 首报；Paramount–WBD 合并后实体）。CNBC Tech **14:37**——Musk 本选举周期投入约 **$3.66 亿**，SpaceX 今年联邦合同约 **$67.8 亿**。CNBC **14:38** Starlink 替代需求稿**更新**（乌克兰冲突/Starshield 限速；第四档已报主题**续**）。Yahoo/GNews：Diamandis 称帝国收入或 2028–29 达万亿（14:20，评论）；CLSA 谈合并 buzz（13:53–56）；BofA 上调目标价（13:57）。第四档 Gerstner $4000 亿算力 / 月装 20 万 GB300 **续一句**。**无 EDGAR**。

#### 选股 / 关注命中（摘要）
5. **【选股】META** · 见宏观；Yahoo ≈ −7.8%；Muse/Class C/FCF 更新稿（CNBC/Yahoo 14:xx）。
6. **【选股】NVDA / AMD / AMAT / MU / TSM** · 随芯片抛压；NVDA Yahoo ≈ −4.4%；MU ≈ −5.7%；AMAT ≈ −7.3%；AMD ≈ −7.9%；TSM ≈ −4.7%。
7. **【选股】TSLA** · 与 SPCX 合并 buzz / 财报后波动续（CLSA、Yahoo）。
8. **【选股】JPM** · EDGAR 例行 **424B2 ×14**（13:42–14:37 ET）。
9. **【选股】MRK** · Moderna 癌症疫苗泄密头条关联（MRK 合作方；MRNA 不在池）。
10. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（13:41 ET 起，67/67）
- JPM：424B2 ×14（13:42 / 13:45 / 13:59 / 14:04 / 14:06 / 14:12 / 14:16 / 14:18 / 14:19 / 14:22 / 14:23 / 14:26 / 14:34 / 14:37 ET）。
- **持仓公司无新申报；无 8-K / 6-K。**

### 3. 盘中突发提示
- 持仓侧：**SPCX** 约 **−9%**（Yahoo）+ Musk **Skydance $10 亿**（CNBC 14:02）+ 选举开支/Starlink 替代更新；**NOK** 约 **−15%** + ICEYE–乌克兰国防部 LOI（Yahoo 13:52）；**INTC** 约 **−7.4%**（续）；**IBKR** 静约 −3.6%。本窗无持仓公司新 EDGAR。
- 宏观：**META FCF 转负 / 约 −7–8%** 加深 AI 抛压；**Brent 触及 ~$113**；纳指约 −2.8%、标普 −1.5%、道指 −0.2%；10 年期仍 ~4.95%；Lam/SOXX 续挫；**Moderna** 泄密盘中大跌（池外）。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 positions 空（Gateway 断）；**关注列表暂不可用**（峰哥关注 NOK 本档 HMAC 确认）。
- 今日盘后 NEM / BE（续）；下周 Intel 10/29 盘后（续）。

---
来源：SEC EDGAR、CNBC RSS（Meta FCF / Skydance / Starlink 更新 / 选举 / oil Brent $113 / Moderna）、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch（CNBC / Yahoo ICEYE–Nokia LOI）、Yahoo chart。Finnhub 本档不可用。只读，不下单，不含买卖建议。


# 盘中新闻 · 2026-10-22（#134 · 模式：盘中定时 · 部分降级）

接盘前指针：`premarket_news_window_et` ≈ 2026-10-21T15:38 / 2026-10-22T09:32；报告 `reports/2026-10-22/premarket-news.md`（commit `3001e85`；state `31776bf`）；今日已有**第一档**（约 10:43 ET）、**第二档**（约 11:36 ET）、**第三档**（约 12:43 ET）、**第四档**（约 13:41 ET，置顶）。

## 盘中 · 2026-10-22 约 13:41 ET（01:41 HKT 10/23）· 定时 · 盘中新闻 · 第四档

模式：**盘中新闻 · 定时**（#134 · 部分降级；slot=`fourth ~13:41 ET / 01:41 HKT 10/23`）
时间窗（美东）：**2026-10-22 12:43 – 约 13:41 ET**（港时 00:43 – 01:41 HKT 10/23；接第三档终点）
触发：`2026-10-22T17:41:55.501Z`
行情状态：本报告**不取价做交易判断**；下列涨跌幅只引用 Yahoo Finance 盘中面板 / 新闻稿原文（各源时点不一）。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 Gateway 断，HMAC（`/tmp/asst_get.py`）**GET `/assistant/v1/positions` OK 但 `positions=[]`** → 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1；快照后若有成交，股数可能不准）；选股复用种子（`universe.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级
- SEC EDGAR ✅：12:43 ET 起申报，**67/67 读取成功**，本窗 **2** 份，均为 **JPM 424B2**（12:44 / 13:01 ET，例行定价补充）；**无 8-K / 6-K / Form 4 / 144**；持仓四标的 **0**
- 公开 RSS ✅：CNBC Top 11 / Tech 2 / Economy 0 / Markets 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓 + 焦点选股）、Google News、WebFetch（CNBC Starlink 更新稿 / CNBC midday movers / 24/7 Wall St Gerstner / Yahoo Finance live）、Yahoo chart 盘中报价核对

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；峰哥关注 NOK 沿用第一档 Mac mini 读数）。

### 1. 宏观
1. **美债收益率跌破 5%（新）**：Yahoo Finance live（约窗末）：10 年期 **^TNX ≈ 4.961%**（日内约 −3.6% / −18 bp，稿称「逾两年最大单日跌幅」、重新跌回 5% 以下）；CNBC/Yahoo 侧 10-Yr Bond 约 **4.965**。避险买债与股指/油价背离同现。
2. **指数（续/加深）**：Yahoo 盘中约 **纳指 ^IXIC −2.43%**（≈26,055）、**标普 ^GSPC −1.27%**（≈7,659）、**道指 ^DJI −0.13%**（≈52,786）——较第三档 MT 12:19 口径（纳 −2.2% / 标普 −1.3% / 道指持平）纳指略加深、道指仍近平。
3. **油价（续）**：Yahoo：**Brent BZ=F ≈ $112.56（+3.4%）**、**WTI CL=F ≈ $99.48（+2.4%）**；Yahoo live 稿指中东升级后 Brent 约 $112、WTI 曾近 $100。第三档沙特撤离/阿美总部撤离**不复述**。
4. **芯片抛压（新价量）**：CNBC midday movers（**12:54 ET**）：**Lam Research（LRCX）跌超 11%**（财报后指引）；Yahoo：**SOXX ≈ −6.0%**、**SOXL ≈ −18%**；LRCX Yahoo ≈ −11%。AI/半导体抛压延续第三档 Lam 供应约束主题。
5. **防御（新）**：CNBC midday：**宝洁（PG）约 +6%**（超预期）；Yahoo PG ≈ +5.9%。Fed press_all 本窗 **0**（10/27–28 议息前静默）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静（续）**：本窗 Yahoo / GNews **0** 条；**无新 EDGAR**。Yahoo 盘中约 **$82.34（−3.5%）**，无公司新闻驱动。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **跌幅续（约 −6.8%）**：本窗**无新公司稿**（Yahoo/GNews 仍指向第三档 11:45 的 24/7 Wall St / Lam 供应约束）；Yahoo 盘中约 **$86.61（−6.84%）**。芯片板块随 LRCX/SOXX 加深。**无新 EDGAR**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **跌幅加深至约 −12.7%（新价量）**：本窗**无新公司新闻**（Stocktwits「结构性成本上升 / 六个月低位」属第三档 11:58）；Yahoo 盘中约 **$8.08（−12.7%）**，较第三档「跌超 10%」进一步走弱。**无新 6-K**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **跌幅扩至约 −7.9%（新价量）+ Gerstner/$400B 算力（新）+ Starlink 替代（更新）**：Yahoo 盘中约 **$146.77（−7.87%）**。**新**：24/7 Wall St（**13:08 ET**）引 Altimeter Brad Gerstner：称达超级智能需约 **$4000 亿**级算力资本、SpaceX 现每月装约 **20 万片 GB300**（数月前为全年节奏）。CNBC Tech/Top（RSS 标 **12:54 ET**，初发 11:08、窗内更新）：乌克兰冲突加速对 **Starlink 替代**需求，但 Amazon Kuiper / Eutelsat OneWeb 等尚未追上。24/7 Wall St 13:08 另提 SpaceX 频谱交易与 Verizon 财报对照（第三档 FCC/Tristar **续**）。TSLA–SpaceX 合并猜测视频（Yahoo 13:05）属评论续。**无 EDGAR**。

#### 选股 / 关注命中（摘要）
5. **【选股】META** · Yahoo 盘中约 −7.2%；本窗多条复盘/评论（FCF/CDS 第三档已报，不展开）。
6. **【选股】LRCX / SOXX 链** · CNBC 12:54 Lam 跌超 11%；SOXX/SOXL 见宏观。
7. **【选股】PG** · CNBC midday +6%（超预期）。
8. **【选股】TSLA** · 与 SPCX 合并猜测续（Yahoo 视频）。
9. **【选股】JPM** · EDGAR 例行 **424B2 ×2**（12:44 / 13:01 ET）。
10. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（12:43 ET 起，67/67）
- JPM：424B2 ×2（12:44 / 13:01 ET）。
- **持仓公司无新申报；无 8-K / 6-K。**

### 3. 盘中突发提示
- 持仓侧：**SPCX** 约 **−7.9%**（Yahoo），并有 Gerstner **$400B** 算力建置评论（24/7 13:08）及 Starlink 替代需求稿更新（CNBC）；**NOK** 约 **−12.7%**（价量加深，无新公司稿）；**INTC** 约 **−6.8%**（续）；**IBKR** 静约 −3.5%。本窗无持仓公司新 EDGAR。
- 宏观：**10 年期跌破 5%**（^TNX ≈ 4.96%，Yahoo 称逾两年最大单日跌幅）；纳指约 −2.4%、标普 −1.3%、道指近平；Brent ≈ $112.6；Lam 盘中 −11%、SOXX ≈ −6%。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 positions 空（Gateway 断）；**关注列表暂不可用**（峰哥关注 NOK）。
- 今日盘后 NEM / BE（续）；下周 Intel 10/29 盘后（续）。

---
来源：SEC EDGAR、CNBC RSS（Starlink 更新 / midday movers）、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch（CNBC / 24/7 Wall St Gerstner / Yahoo Finance live）、Yahoo chart。Finnhub 本档不可用。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-22 约 12:43 ET（00:43 HKT 10/23）· 定时 · 盘中新闻 · 第三档

模式：**盘中新闻 · 定时**（#134 · 部分降级；slot=`third ~12:43 ET / 00:43 HKT 10/23`）
时间窗（美东）：**2026-10-22 11:36 – 约 12:43 ET**（港时 23:36 HKT 10/22 – 00:43 HKT 10/23；接第二档终点）
触发：`2026-10-22T16:43:11Z`
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文（各源时点不一）。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 `healthz` `connected=false` / `account_ready=false`，HMAC（`/tmp/asst_get.py`，钥匙串）**GET `/assistant/v1/positions` OK 但 `positions=[]`**（Gateway 断）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1；快照后若有成交，股数可能不准）；选股复用种子（`universe.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级
- SEC EDGAR ✅：11:36 ET 起申报，**67/67 读取成功**，本窗 **2** 份，均为 **JPM 424B2**（11:37 / 12:41 ET，例行定价补充）；**无 8-K / 6-K / Form 4 / 144**；持仓四标的 **0**（前两档已报申报不复述）
- 公开 RSS ✅：CNBC Top 12 / Economy 1 / Markets 0 / Tech 4；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓 + 34 只焦点选股）、Google News、WebFetch（CNBC 油价稿 / MT Newswires / Motley Fool / 24/7 Wall St / Stocktwits / PCMag）、WebSearch（AP / NBC / Motley Fool midday / FCC 背景）

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；峰哥关注 NOK 沿用第一档 Mac mini 读数）。

### 1. 宏观
1. **指数分化（新）**：MT Newswires 12:19 ET：纳指 **−2.2%** 至 26,099.2、标普 **−1.3%** 至 7,654.3，**道指转为基本持平**（52,848.7，早盘曾跌近 300 点）；AP 正午：标普 −1%、纳指 −2%、道指 −14 点。科技/通信服务领跌；SOXX **−5.2%**（MT）至 −6%（24/7 Wall St 11:45）；Finviz：市值 >$2,000 亿组别最差 20 只中 15 只为科技股。必需消费/公用事业领涨（Motley Fool 12:27）。
2. **中东升级（新细节）**：CNBC（11:07 ET 价位）：Brent **+2.8% 至 $111.81**（早盘近 $113），WTI **+1.7% 至 $98.83**（早盘曾破 $100）；**美国国务院下令非紧急人员及家属撤离沙特**（仅限沙特，起因胡塞袭击，达曼机场遇袭 2 死 8 伤）；Reuters：**沙特阿美要求达兰总部员工撤离、远程办公**；特朗普称伊朗问题「很快」会有动作。MT 12:19：伊朗革命卫队称若美国再袭，可能进入邻国并打击美军所用基地（Al Jazeera）；WTI $98.90 / Brent $111.68。
3. **美债/黄金（续）**：Motley Fool 11:31 ET 口径 10 年期约 **5.01%**（与第二档 WSJ 一致）；黄金 **−2.1% 至 $4,054**。
4. **AI 资金链（续）**：MT/DA Davidson：META、TSLA 财报未能缓解 AI 开支担忧；CNBC 11:45 META 跌 6%、自由现金流转负，**5 年期 CDS 创历史新高**；Motley Fool：CoreWeave 遭下调。
5. 数据：CNBC 12:40 新稿称初请 **19.4 万**、近 1960 年代以来低位（数据 08:30 ET 发布，属窗前）。Fed press_all 本窗 **0**（10/27–28 议息前静默）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静（续）**：本窗 Yahoo / GNews **0** 条；**无新 EDGAR**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **跌幅扩至约 −7%（新价量）**：24/7 Wall St 11:45 ET：INTC **−7% 至 $86.64**，跌幅大于 SOXX（−6%）；AMD、MRVL 各 −8%。驱动：Lam Research CEO 称洁净室与部分零部件约束将持续限制产能至 **2027 年**、CFO 称 12 月季度指引受供应约束拖累（但称「与疫情短缺不同、很快追上」）；稿件指 Intel 自有晶圆厂所需设备/洁净室/基板与该瓶颈重叠。Quiver 12:16：VOO 当日 −1.1%，INTC 为拖累之一。财报 10/29 盘后（第二档已核实，不复述）。**无新 EDGAR**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **六个月低位（新稿，电话会细节）**：Stocktwits 11:58 ET：股价跌超 10%、创 **6 个月低位**。电话会新信息：CEO Hotard 称 AI 带来的芯片/内存/电路板供应紧张是「**结构性成本上升，不只是短缺**」，传统电信市场预计持平但**将提价**，要求客户给 12–18 个月可见度；CFO Wirén 称 Q3 部分强势来自 **Q4 提前拉货**，亦见 Ericsson 所提 2027 年利润率压力；Q3 FCF 约 **−€9,900 万**，期末净现金约 $29 亿；重申可比经营利润指引并预计高于中值；**首次给出 2027 年**光网络 + IP 网络合计增长 **25–30%**；AI-RAN 与 19 家客户合作（T-Mobile 完成首个商网语音通话）。（FCF 转换率 35–55%、重组费用、AI&Cloud +123% 第二档已报。）**本窗无新 6-K**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **跌幅扩至约 −6%（新价量）+ FCC 新批（新）**：Motley Fool（12:04 ET 发）：**11:45 ET −5.8%**（页面行情 $149.05、−6.44%，时点未标）；前日财报后 +7.8%（Q3 EPS $0.35 vs 预期 $0.16，「Super Intelligence」业务转盈利、季度利润 $4.31 亿）；稿件列跌因：与 TSLA 合并猜测（Morningstar 11:58「估值是合并谈判关键」）、乌克兰 Starlink 降速争议的监管风险、年内现金消耗超 **$350 亿**。24/7 Wall St 11:56：SPCX 与 ASTS −6%、RKLB −5%。**FCC（新）**：PCMag 11:55：FCC 周三批准 SpaceX 收购 Tristar 3 张 **1695–1700 MHz** 上行频谱牌照（8 州 62 县，约覆盖 4% 人口），豁免重新拍卖，要求 2029 年 11 月起达上行指标；另 Grain 800 MHz 14 MHz 交易（10/8 宣布）仍待 FCC 批；FCC 10/29 会议拟扩 SCS 频段。Florida Today 11:39：首次佛州 Starship 发射后塔架将尝试接住助推器。**无 EDGAR**。

#### 选股 / 关注命中（摘要）
5. **【选股】META** · CNBC 11:45 跌 6%、FCF 转负、CDS 创新高；MT：$98.9 亿青少年心理健康诉讼和解费用、capex 指引升至 $1,350–1,450 亿、董事会批准 2027 年 1 月起新设无投票权上市股类；Wedbush：未给 2027 成本/capex 指引。
6. **【选股】NVDA / AMD / MU / TSM / ASML / SNDK** · 见 INTC 条（AMD −8%）；TSM 确认与 SpaceX 洽谈 Terafab（10/15 电话会内容，24/7 Wall St 12:28 回顾，非新公告）。
7. **【选股】TSLA** · Truist：AI 相关投入致经营利润率不及预期；RBC 看好 FSD/Robotaxi；多家上调目标价；Q3 未出售比特币；与 SpaceX 合并猜测升温（Morningstar / Zacks）。
8. **【选股】JNJ** · 防御买盘 **+3%**（P&G +6%，Yahoo 12:01）；与香港 OASES 战略合作（11:50）。
9. **【选股】XOM / CVX** · 近一月分别 +12% / +11%（Motley Fool 12:08，随油价）。
10. **【选股】WMT / COST** · Oppenheimer：沃尔玛联合会员增强价值主张（12:05）。
11. **【选股】AMZN** · 3M 扩大与亚马逊合作（12:02）。
12. **【选股】JPM** · EDGAR 例行 **424B2 ×2**。
13. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（11:36 ET 起，67/67）
- JPM：424B2 ×2（11:37 / 12:41 ET）。
- **持仓公司无新申报；无 8-K / 6-K。**（前两档已报申报已过滤）

### 3. 盘中突发提示
- 持仓侧：**SPCX** 跌幅扩至约 **−6%**（Motley Fool 11:45 ET −5.8%），并获 **FCC 批准**收购 Tristar 频谱牌照（非申报）；**INTC** 约 **−7%**（24/7 Wall St 11:45，$86.64）；**NOK** 创 6 个月低位（Stocktwits 11:58，跌超 10%），CEO 称供应链为结构性成本上升；**IBKR** 静。本窗无持仓公司新 EDGAR 申报。
- 宏观：**道指收复跌幅至持平**、纳指仍约 −2.2%（MT 12:19）；**美国下令撤离驻沙特非紧急人员、沙特阿美撤离总部**，Brent 约 $111.7–111.8；10 年期约 5.01%、黄金 −2.1%。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 positions 空（Gateway 断）；**关注列表暂不可用**（峰哥关注 NOK）。
- 今日盘后 NEM / BE（续）。

---
来源：SEC EDGAR、CNBC RSS / 油价稿、Fed press RSS、Yahoo 个股 RSS、Google News RSS（MT Newswires / Motley Fool / 24/7 Wall St / Stocktwits / PCMag / Morningstar / Florida Today / Quiver）、WebSearch（AP / NBC / Motley Fool midday）。Finnhub 本档不可用。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-22 约 11:36 ET（23:36 HKT）· 定时 · 盘中新闻 · 第二档

模式：**盘中新闻 · 定时**（#134 · 部分降级；slot=`second ~11:36 ET / 23:36 HKT 10/22`）
时间窗（美东）：**2026-10-22 10:43 – 约 11:36 ET**（港时 22:43 – 23:36 HKT 10/22；接第一档终点）
触发：`2026-10-22T15:36:37.513Z`
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文（各源时点不一）。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 `positions=[]`（Gateway 断）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股复用种子（`universe.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级
- SEC EDGAR ✅：10:43 ET 起申报，**67/67 读取成功**，本窗 **10** 份，全为 **JPM 424B2**（10:44–11:32 ET，例行定价补充）；**无 8-K / 6-K / Form 4 / 144**；持仓四标的 **0**（第一档已报 JPM 424B2×2、DELL 144 不复述）
- 公开 RSS ✅：CNBC Top 9 / Markets 1 / Tech 2 / Economy 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓 + 34 只焦点选股；SPCX 一次 SSL 失败，GNews 补）、Google News、WebFetch（CNBC 直播页仍停在 10:30 ET 更新、24/7 Wall St）、WebSearch（AP / Investing.com / Reuters / WSJ / Intel IR / Invezz / Kalkine）

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；峰哥关注 NOK 沿用第一档 Mac mini 读数）。

### 1. 宏观
1. **指数跌幅小幅扩大（新）**：AP 10:45 ET：标普 **−1.4%**、纳指 **−2.2%**、道指 **−0.6%（−295 点）**；Investing.com 10:35：标普 −1.4% 至 7,648.23、道指 −0.6% 至 52,535.67。Reuters：VIX 三连跌后回升，11 个板块中 6 个下跌，科技领跌、必需消费/医疗为最强防御板块。（CNBC 10:30 纳指 −2.1% 已报，续）
2. **油价（续，新增口径）**：AP 称原油触及**5 月以来最高**，约 **$111.60**；Reuters 补充胡塞武装再袭沙特加剧供应担忧。AAA：汽油全国均价降 6 美分但原油逼近 $100（WTI）。伊朗打击计划报道（NYT）续。
3. **美债（续）**：WSJ 直播：10 年期收益率 **−11bp 至约 5.01%**（避险买盘；第一档 CNBC 口径 5.048%）。
4. **AI 资金链（新稿）**：Yahoo 11:26「Nvidia CEO 警告 AI 融资放缓，科技股走低」；CNBC 11:35「债券收益率飙升、股价下跌，CoreWeave 市场信心受侵蚀」；Yahoo「投资者撤出科技基金」。
5. Fed press_all 本窗 **0**（10/28 议息前静默）；本窗无新经济数据。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静（续）**：本窗 Yahoo / GNews **0** 条；**无新 EDGAR**。（10/21 推出 AI 自主交易、UBS 目标价降至 $97 属窗前。）
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **财报日核实（新）+ 续跌**：**Intel 官方 IR（10/6 公告）确认 Q3 财报在 10/29（周四）收盘后发布，电话会 14:00 PDT / 17:00 ET** → 第一档「今日盘后」系 StreetInsider 稿误写，**以 10/29 为准，冲突已消**。价量：Invezz（约 10:51 ET 发）称早盘 **−6.17%**（AMD −6.64%，费城半导体约 −4%）；驱动续：Lam Research 称供应链约束压低指引（LRCX −9%、AMAT −6%、ASML −4%，Yahoo 10:44）+ AI 开支疑虑 + 油价。Barchart 10:48：俄亥俄晶圆厂达成建设里程碑。**无新 EDGAR**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **跌幅约 10%（新价量）**：24/7 Wall St 10:57「Nokia 尽管 AI 数据中心驱动利润超预期仍跌 10%」，早盘约 **$8.34**，同期 ERIC 仅 −1%（稿件判断为 NOK 自身因素：FCF 为负、FCF 转换率目标下调至 35–55%、重组费用升至 €11 亿）；Pluang 11:36 亦称 −10%。新细节：AI & Cloud 销售同比 +123%、新获 €15 亿订单、新增 2 家超大规模客户；ADR 股息每股 **$0.0337**，**10/27 登记、11/5 派发**。**本窗无新 6-K**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **解禁首日续弱，无新价位稿**：本窗未见新的盘中价位；最近口径 Reuters 09:41 **−3.9%**（第一档窗内），Kalkine 10:53 复盘：盘前 −3.21% 至约 $154（前收 $159.31、+7.79%）。新稿：CNBC 11:08「Musk 与乌克兰冲突加速对 Starlink 替代方案的需求，但替代者寥寥」；Globe and Mail 11:07 Mizuho 维持买入（10/21 目标价 $200→$205，窗前）；Motley Fool 解读 Musk「2027 年底年化营收 $1 万亿」；Starlink 15-15 发射推迟至 10/22。解禁：今日至多约 13.1 亿股、10/24（10/26 交易）约 3.28 亿股（续）。**无 EDGAR**。

#### 选股 / 关注命中（摘要）
5. **【选股】META** · Yahoo 11:12「Q3 强劲+拆股仍跌超 6%」；Seeking Alpha 11:32：有望连续第三次财报后单日跌超 5%；Morgan Stanley / BofA 维持看多论述（Muse、广告）。
6. **【选股】NVDA / AMD / AMAT / ASML / MU / TSM** · 见 INTC 条：LRCX 供应约束拖累设备股；Needham 称 MU 自 6 月高点跌 25%（Yahoo 11:28）；SOXX ETF 3 拆 1（Yahoo 11:05）。
7. **【选股】CRWV / NBIS** · Yahoo 10:47：NBIS −6%（尽管获 Citi 新融资）、CRWV −5%；CNBC 11:35 CoreWeave 信心受侵蚀。
8. **【选股】TSLA** · Yahoo 11:16「Q3 利润降 43%、运营成本上升」；capex 下调续。
9. **【选股】GOOGL** · OpenAI 模型上架 Google Cloud（Yahoo 11:10）；Eric Schmidt 否认 AI 泡沫（11:04）。
10. **【选股】CEG / NEE** · CEG 与 Google 核电协议估值稿（Simply Wall St 11:15，非新公告）。
11. **【选股】WMT** · 推出 $120/年联合会员套餐（Yahoo 11:11）。
12. **【选股】XOM / CVX / COP / MPC** · CNBC 11:16「油价再涨，能源交易下一程的冷门股」（板块随油价）。
13. **【选股】JPM** · EDGAR 例行 **424B2 ×10**。
14. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（10:43 ET 起，67/67）
- JPM：424B2 ×10（10:44 / 10:46 / 10:49 / 11:00 ×2 / 11:02 / 11:03 / 11:09 / 11:16 / 11:32 ET）。
- **持仓公司无新申报；无 8-K / 6-K。**（第一档已报申报已过滤）

### 3. 盘中突发提示
- 持仓侧：**NOK** 跌幅扩至约 −10%（24/7 Wall St / Pluang）；**INTC** 约 −6%（Invezz），**财报日经 Intel IR 核实为 10/29 盘后**；**SPCX** 解禁首日续弱、本窗无新价位稿；**IBKR** 静。本窗无持仓公司新申报/公告。
- 宏观：纳指约 **−2.2%** / 标普 **−1.4%**（AP 10:45），原油 **5 月以来最高**（约 $111.60），10 年期约 **5.01%**（WSJ）；AI 融资担忧主导。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 positions 空（Gateway 断）；**关注列表暂不可用**（峰哥关注 NOK）。
- 今日盘后 NEM / BE（续）。

---
来源：SEC EDGAR、CNBC RSS / 直播页（10:30 ET）、Fed press RSS、Yahoo 个股 RSS、Google News RSS（24/7 Wall St / Pluang / Barchart / Globe and Mail / Motley Fool / AAA）、WebSearch（AP / Investing.com / Reuters / WSJ / Intel IR intc.com / Invezz / Kalkine）。Finnhub 本档不可用。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-22 约 10:43 ET（22:43 HKT）· 定时 · 盘中新闻 · 第一档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日首档盘中；slot=`first ~10:43 ET / 22:43 HKT 10/22`）
时间窗（美东）：**2026-10-22 09:32 – 约 10:43 ET**（港时 21:32 – 22:43 HKT 10/22；接今晚盘前 `premarket_news` 终点 ≈ 09:32 ET）
触发：`2026-10-22T14:43:21.175Z`
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected**（`connected=false`、`positions=[]`）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股复用盘前种子（`universe.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：09:32 ET 起申报，**67/67 读取成功**，本窗 **3** 份（**JPM 424B2 ×2**：09:48 / 10:28 ET；**DELL Form 144 ×1**：10:10 ET）；**无 8-K / 6-K**；持仓四标的 **0**（盘前已报 NOK/TSM/NBIS 6-K、META/TSLA/PCG 8-K、DELL 8-K 5.02 **不复述**）
- 公开 RSS ✅：CNBC Top 11 / Markets 2 / Economy 1 / Tech 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓 + 34 只焦点选股）、Google News（SPCX/NOK/INTC/油价/大盘）、WebFetch 核对 CNBC 直播页（更新于 **10:30 ET**）、WebSearch（StreetInsider / Investing.com / TradingKey / Reuters / Kauppalehti / Nokia 财报 PDF）

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；引擎峰哥关注 watch=NOK，Mac mini HMAC 实时读到）。

### 1. 宏观
1. **指数开盘走低、科技领跌（新，重大）**：CNBC 开盘段：道指 **−218 点（−0.4%）**、标普 **−0.9%**、纳指 **−1.5%**；更新于 **10:30 ET**：纳指 **−2.1%**、标普 **−1.3%**、道指 **−279 点（−0.5%）**，标题「AI 支出担忧 + 油价跳涨，纳指大跌」（[CNBC 直播](https://www.cnbc.com/2026/10/21/stock-market-today-live-updates.html)）。Wells Fargo 交易台称 Jensen Huang 对 CNBC 说「neocloud 需求爆表但资本稀缺」引发信用端风险偏好担忧；JPM 交易台称隔夜 META 盘前转跌 + 美中期选举后伊朗军事风险传闻使周三涨势「反转」。
2. **原油跳涨（新，重大）**：《纽约时报》援引消息人士称美以计划在下月美国中期选举后再次打击伊朗；Trump 周三晚称美方「没有与德黑兰谈判」、「很快会有事发生」。CNBC 10:30：**Brent +3% 至 $112.45 以上**、**WTI +2% 至 $99.95 以上**；FXEmpire 10:23「WTI 测试 $100」。
3. **美债避险（新）**：CNBC 10:30：10 年期收益率 **下行逾 9bp 至 5.048%**，2 年期 **−9bp 至 4.733%**。
4. **数据（续）**：首申 **19.4 万**（降 6 千，低于共识 20 万），续申升 2.5 万至 173 万（劳工部，盘前档已报首申）。
5. **财报/板块（新）**：P&G 一财季超预期并上调营收指引（约 +3%）；Lockheed 超预期并上调全年指引（+3%）；American Airlines 下调全年指引（燃油）；Comcast 超预期；CME 获 JPM 上调至增持（+3%）。法国 10 年 OAT 约 5.05%（24 年高位续）；亚洲科技重挫（Kospi −3.5%、恒指 −3%、CSI 300 进入熊市）。Fed press_all 本窗 **0**（10/28 议息前静默）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静（续）**：本窗 Yahoo / GNews **0** 条新稿；**无新 EDGAR**。（WebSearch 汇总称 10/21 收约 $85.33、+2.9%，Autonomous Trading 10/21 已报，属窗前。）
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **随芯片大跌（新价量）**：StreetInsider 09:52 / Investing.com：早盘约 **−5.4% 至 $87.96**；TradingKey 约 10:15 ET 写 **−5.06%**；Moomoo「芯片普跌、INTC 跌超 5%」。驱动归因：TSLA 将 2026 capex 降至约 $200 亿、META 发无投票权股融资引发 AI 开支疑虑 + Susquehanna 目标价 $115→$105（Neutral；10/21 首档已报，续）。Investing.com 10:16 期权隐含 **10/29 财报**波动约 ±8.3%（注：StreetInsider/Investing 另一稿写「今日盘后财报」，与 10/29 口径冲突，以公司日程 10/29 为准待核）。**无新 EDGAR / 无 8-K**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **财报后开盘续跌（新价量）**：StreetInsider 10:42「尽管业绩超预期，因现金流担忧股价下跌」；Investing.com 电话会文字稿页面标 NOK **约 −9.6%**（盘前 $8.53/−7.78%，前收 $9.25）；Light Reading 称约 −5%；赫尔辛基开盘约 −1.7%（Kauppalehti），各源时点不一，只记来源数字。电话会/财报补充（新）：Q3 自由现金流 **−€9,900 万**；全年重组费用预期上调至约 **€11 亿**（现金流出 €8–9 亿）；2026 年额外投入营运资金约 **€4 亿**以保供 2027 增长；Q4 销售环比 **+20~24%**；全年可比营业利润 **€21–26 亿**不变；供应链（先进制程、存储、PCB）偏紧；NI 毛利率 41.2%。**本窗无新 6-K**（07:51 ET 6-K 盘前已报）。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **解禁首日走低（新价量）**：TradingKey 09:47「开盘跌 **4.22%**」；ad-hoc-news 汇总称 **−2.3%**；StocksToTrade 称约 **−3.3%**（时点不一）。StreetInsider 10:38「合并担忧与政策风险致 SPCX 下跌」；Reuters 分析（10/22）：SpaceX–Tesla 合并面临更大的政治障碍（Tesla 中国敞口 vs SpaceX 国防承包，Booker 参议员表态将监督）；Bloomberg 称合并宣布目标 2027 上半年、特委会尚未就条款达成一致；Yahoo 09:50 Musk 称 2027 年 SpaceX 营收或达「$5,000 亿至 1 万亿」。解禁：今日至多约 **13 亿股**可卖（可卖≠卖出，盘前已报），**10/24（10/26 交易）再约 3.28 亿股**，180 天主锁定 12/8 到期。**EDGAR 无** SPCX 申报。

#### 选股 / 关注命中（摘要）
5. **【选股】META** · CNBC 10:30 约 **−5%**（营收超预期、指引上调后仍跌，AI 资金需求论述压制）；新墨西哥 $250 亿罚款稿续（Yahoo 10:10/10:24）；NDTV「META 市值蒸发 $1,000 亿」。
6. **【选股】TSLA** · Bloomberg 09:32「capex 下调引发对 AI/机器人目标的疑虑」；IBD 09:45 多家上调目标价；隔夜约 −3%（Yahoo/Benzinga）。
7. **【选股】AMD / MU / NVDA / TSM / SNDK / AMAT** · CNBC 10:30：AMD 跌超 5%、MU −2%、NVDA −1%；TradingKey：TSM 约 −3.2%、SNDK 约 −3.5%、NVDA 约 −2.8%（时点不一）；Yahoo 10:10「芯片 $2.6 万亿抛售后的熊市陷阱」点评。
8. **【选股】CRWV / NBIS** · CNBC：CRWV 近 −4%（债券收益率/CDS 仍高）；Bernstein 目标价降至 $51（Yahoo 09:56/10:01）；Blackstone Jon Gray 称 CoreWeave 能「找到出路」（CNBC 10:11）；做空者在 AI 数据中心抛售中获利约 $60 亿（含 NBIS）。
9. **【选股】XOM / CVX / COP / MPC** · 能源股随油价走高（CNBC 盘前：COP 涨超 1%）。
10. **【选股】V** · 报道称 Visa 拟以约 **$25 亿**收购 Fireblocks（Yahoo 10:33，「据报道」，非公司公告）。
11. **【选股】LLY** · Richmond 新厂奠基（公司稿 10:30）。
12. **【选股】AAPL** · $1,999 iPhone Duo 周五上市、供货有限（Yahoo 09:41）。
13. **【选股】DELL** · EDGAR **Form 144** ×1（10:10 ET，拟售申报）。
14. **【选股】JPM** · EDGAR 例行 **424B2 ×2**。
15. **【选股】NEM / BE** · 今日盘后财报（续）。
16. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（09:32 ET 起，67/67）
- JPM：424B2 ×2（09:48 / 10:28 ET，例行定价补充）。
- DELL：Form 144 ×1（10:10 ET）。
- **持仓公司无新申报；无 8-K / 6-K。**（盘前已报申报已过滤）

### 3. 盘中突发提示
- 持仓侧：**NOK** 财报后开盘续跌（各源约 −5%～−9.6%，焦点在 FCF 转换率下调、Q3 FCF 为负、重组费用约 €11 亿）；**SPCX** 解禁首日开盘约 −4.2%，合并政治风险稿增多；**INTC** 随芯片约 −5%；**IBKR** 本窗静。本窗无持仓公司新申报/公告。
- 宏观：**纳指 −2.1% / 标普 −1.3%（CNBC 10:30）**，AI 开支担忧 + 伊朗打击计划报道致 **Brent >$112（+3%）**，美债收益率下行约 9bp。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（峰哥关注 NOK）。
- 区间可手动重跑；今日盘后 NEM / BE。

---
来源：SEC EDGAR、CNBC RSS / 直播（10:30 ET）、Fed press RSS、Yahoo 个股 RSS、Google News RSS（StreetInsider / TradingKey / Moomoo / FXEmpire / NDTV / Bloomberg）、WebSearch（Investing.com / Reuters / Kauppalehti / Light Reading / Nokia Q3 PDF / ad-hoc-news / StocksToTrade）。Finnhub 本档不可用。只读，不下单，不含买卖建议。
