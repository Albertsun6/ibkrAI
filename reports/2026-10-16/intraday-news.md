# 盘中新闻 · 2026-10-16（#134 · 模式：盘中定时 · 部分降级）

接盘前指针：`premarket_news_window_et` = 2026-10-15T15:35 / 2026-10-16T09:32；今日盘中新闻多档追加（首档 10:41 ET / 二档 11:34 ET / 本档 12:41 ET）。

## 盘中 · 2026-10-16 10:41 ET（22:41 HKT 10/16）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日首档盘中）
时间窗（美东）：**2026-10-16 09:32 – 约 10:41 ET**（港时 21:32 – 22:41 HKT 10/16；接今晚盘前 `premarket_news` 终点 ≈ 09:32 ET）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）但引擎端口 **8780/8790/4001 不通**（:5000 有监听但非 assistant HMAC）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股/关注复用盘前种子（`universe.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：09:32 ET 起申报，**67/67 读取成功**，本窗 **22** 份（**JPM 424B2 ×21** + **SIG Form 144 ×1**；**无 8-K**；持仓四标的 **0** 命中）
- 公开 RSS ✅：CNBC Top 8；Markets 1；Tech 4；Economy 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股 37 只）、Google News（SPCX/NOK/IBKR/Fed/Iran/开盘）、WebFetch 核对 CNBC 周五盘中直播页、Reuters 开盘稿、Eutelsat/Starshield 稿

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。**关注列表暂不可用**（面板空；种子保留 NOK）。

### 1. 宏观
1. **开盘段：道指涨、纳指跌（新）**：CNBC 盘中直播约 **10:20 ET** 更新：道指约 **+183 点（+0.4%）**、纳指约 **−0.6%**、标普约 **−0.1%**；开盘时道指约 +188 点 / 纳指约 −0.2% / 标普约 +0.1%。周线：标普约 −0.9%、纳指约 −3%、道指周线仍约 **+1%+**。驱动仍是 **AI/科技轮动出**；SMH 约 −1%+、周线约 −9%（[CNBC 直播](https://www.cnbc.com/2026/10/15/stock-market-today-live-updates.html)）。Reuters 开盘（约 09:34–09:42 ET）：道指开盘约 **+0.25% 至 52,308.28**、标普约 **+0.02% 至 7,745.32**、纳指约 **−0.22% 至 26,652.985**（[Investing/Reuters](https://www.investing.com/news/stock-market-news/wall-st-opens-muted-as-tech-jitters-linger-tesla-gains-4954293)）。
2. **Warsh / 10 月按兵不动押注（续）**：盘前已报「不预判」；本窗 CNBC 称交易员把其解读为 **10/27–28 会议按兵不动**，CME FedWatch 约 **85%** 维持利率不变概率（[CNBC 直播](https://www.cnbc.com/2026/10/15/stock-market-today-live-updates.html)）；Bloomberg 标题「S&P 500 Steady as Warsh Boosts Expectations of Rate Hold」（GNews 约 10:01 ET）。美债收益率盘中回落类标题续现。
3. **进口价格指数（新宏观数据）**：Reuters 约 **09:59 ET**：「US import prices increase; post largest annual gain in more than four years」（GNews）。本窗未逐条核对环比/同比数字，只记题头事实。
4. **AI 融资 / CRWV（续压）**：CNBC 盘前 CRWV 约 **−4%**；Reuters 开盘表 CRWV 约 **−7.3%**；CNBC 约 09:43 ET「CoreWeave 抛售如何影响 OpenAI vs Anthropic 估值」稿（Hyperliquid 永续报价叙事）。Cathie Wood 连续两日买 CRWV（Yahoo 约 09:33 ET）。BofA「未来一个月 risk-off」四理由稿约 10:16 ET（[CNBC](https://www.cnbc.com/2026/10/16/4-reasons-why-bank-of-america-is-in-risk-off-mode-for-the-next-month)）。
5. **油价 / 地缘（续）**：油价回落叙事续（IEA 释储与霍尔木兹风险并读，WSJ/GNews 约 09:43 ET）；盘前档 Brent 高位回落约 1% 口径仍适用。Fed press_all 本窗 **0**。
6. **亚洲（窗外补记）**：Kospi 周跌约 **14.5%**（2008 年来最差周），周五反弹约 +2%；日经周五约 +1.4%（CNBC 亚洲段）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **续（财报后首个常规交易时段）**：盘前档已报 Q3（GAAP EPS $0.69 / adj $0.67、营收 $1.91B、股息→$0.15、8-K）。本窗：**无新 EDGAR**。媒体：GuruFocus 约称盘前约 **−1%**（交易活动降温叙事）；Evercore 目标价 **$100** 短讯（ad-hoc/GNews 约 09:49 ET，非公司公告）；Yahoo 个股 RSS 本窗 **0** 条。开盘后具体涨跌幅本报告不取价，只记「财报后首日反应」待后续档补。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续压，无新硬稿**：Kiryat Gat 产出影响仍未披露 + 芯片抛售主线（盘前已报）。Yahoo 本窗 2 条多为 MU/AMD 评论带签，**无 Intel 公司新公告**；EDGAR **0**；GNews INTC 本窗 **0**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **软稿**：GNews 约 10:17 ET「共识目标价」类评论；**无新 6-K/业绩**（盘前激励过户 6-K 不复述）。EDGAR **0**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **新进展：Roadster 已亮相（SpaceX 推进器）**：CNBC 约 **09:44 ET** 称特斯拉发布长期延宕的第二代 Roadster，使用 **SpaceX 研发推进器**，并燃起合并投机；量产指引 **2028**（[CNBC](https://www.cnbc.com/2026/10/15/tesla-roadster-reveal-what-to-know-about-the-delayed-ev.html)）。盘前已提「Roadster 亮相」前瞻，本窗为开盘后正式稿与合并叙事升温。**续**：Evercore 目标价 **$230→$275**、ahead-of-earnings（盘前已报）；Starshield/乌克兰限制 → 欧洲竞品 **Eutelsat 周五约 +19%**（[CNBC](https://www.cnbc.com/2026/10/16/eutelsat-starshield-ukraine-spacex.html)，乌副部长周五对 CNBC 表态）；Blue Origin 佛罗里达扩建约 **$3.3 亿** 加速 New Glenn（约 10:26 ET）。Reuters 开盘表 SPCX 约 **−2.24%**（与盘前偏强报道并存，只引来源）。EDGAR **无** SPCX 申报。

#### 选股 / 关注命中（摘要）
5. **【选股】TSLA** · Roadster 亮相；CNBC 称盘中约 **+1%**（盘前曾约 +5%）；合并投机续（见 SPCX）。
6. **【选股】CRWV / NVDA / AMD / MU / SNDK** · 见宏观第 1、4 条；芯片链开盘续弱。
7. **【选股】JPM / 金融** · CNBC：JPM 约 +2%、GS 约 +1%+；EDGAR 本窗 JPM 例行 424B2 ×21。
8. **【选股】NFLX** · 盘前领导层变动（内容官 Bajaria 离任）+ 裁员约 6% 余波（CNBC 盘前 movers）；Yahoo 有相关条目。
9. **【选股】MRK / NKE** · CNBC 称各约 +1%+，助力道指。
10. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（09:32 ET 起，67/67）
- **JPM**：424B2 ×21（约 09:56–10:39 ET；定价补充 / 初步定价补充），结构化票据，例行。
- **SIG**：Form **144** ×1（约 10:29 ET）。
- **无持仓公司新申报，无 8-K。**

### 3. 盘中突发提示
- 持仓侧：**SPCX** 开盘段主线是 Roadster/SpaceX 推进器已亮相 + 合并叙事 + Eutelsat 因 Starshield 限制大涨；**IBKR** 为财报后首日（无新申报）；**INTC/NOK** 本窗无新硬公告。均无 8-K。
- 选股侧：AI/芯片续弱（SMH 周线约 −9%）；TSLA 相对抗跌；JPM 等金融偏强。
- 宏观：道指涨、纳指跌；Warsh→10 月按兵不动押注约 85%；进口价格「四年最大同比」题头；CRWV 再压。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini 在线但引擎端口不通；**关注列表暂不可用**（种子 NOK）。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch/WebSearch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-16 11:34 ET（23:34 HKT 10/16）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日第二档盘中）
时间窗（美东）：**2026-10-16 10:41 – 约 11:34 ET**（港时 22:41 – 23:34 HKT 10/16；接今日首档盘中终点 ≈ 10:41 ET）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）但本机 **8780/8790/4001/5000 不通**（盒子侧 Tailscale 亦超时）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股/关注复用种子（`universe.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：10:41 ET 起申报，**67/67 读取成功**，本窗 **5** 份（**JPM 424B2 ×4** + **XOM DEFA14A ×1**；**无 8-K**；持仓四标的 **0** 命中；相对首档新增，未重复 SIG 144）
- 公开 RSS ✅（本窗过滤）：CNBC Top 7；Markets 1；Tech 2；Economy 0；Fed press_all **1**（例行终止执法行动）
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）、Google News（IBKR/INTC/NOK/SPCX/Fed/MKT）、WebFetch 核对 CNBC 周五盘中直播页（约 11:31 ET 更新）、Kalshi 合并赔率稿、Investing.com BMO/IBKR 目标价稿

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。**关注列表暂不可用**（面板空；种子保留 NOK）。

### 1. 宏观
1. **盘中段更新：道指仍涨、纳指跌幅加深（新）**：CNBC 直播约 **11:31 ET** 更新：道指约 **+129 点（+0.3%）**、纳指约 **−1.1%**、标普约 **−0.4%**（相对今日首档约 10:20 ET 的道 +0.4% / 纳 −0.6% / 标普 −0.1%，纳指与标普跌幅加深）。周线：标普约 −1%、纳指约 −3%、道指周线仍约 **+1%+**。SMH 约 **−1%**、周线约 **−8%**（[CNBC 直播](https://www.cnbc.com/2026/10/15/stock-market-today-live-updates.html)）。Investopedia 约 11:18 ET「纳指或结束连周上涨」题头（GNews）。
2. **芯片→软件轮动（新稿）**：CNBC 约 **11:09 ET**「Semiconductors are out, software is in」论述轮动未结束（[CNBC](https://www.cnbc.com/2026/10/16/software-stocks-semiconductor-rotation.html)）。
3. **Warsh / 10 月按兵不动押注（续）**：CME FedWatch 约 **85%** 维持不变口径仍见于 CNBC 直播；本窗无新 Fed 利率路径声明。Fed press_all：约 **11:00 ET** 终止对 Gardner Bancshares / Small Business Bank 的执法行动（例行机构处置，非利率决议）。
4. **AI 融资 / CRWV（续压加深）**：CNBC 称 CoreWeave 周五约 **−9%**、周线约 **−22%+**（首档开盘表约 −7% 之后的盘中口径）；债务叙事与「是否系统性」评论续现。BofA「未来一个月 risk-off」四理由稿首档已报，本窗不复述。
5. **进口价格 / PPI / 地缘油价（续）**：首档已报进口价格「四年最大同比」与 PPI 偏热；本窗无新官方数据稿，只记盘中仍在消化通胀与中东油价溢价（CNBC 直播叙述）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **新：BMO 下调目标价**：Investing.com 约 **10:42–10:49 ET** 称 BMO Capital 将目标价 **$105→$100**，维持 **Outperform**；理由为佣金收入逆风（Q3 平均佣金率偏低拖累佣金项约 3 美分 vs 共识），利息净收入仍超预期（[Investing.com](https://uk.investing.com/news/stock-market-news/bmo-cuts-interactive-brokers-stock-price-target-on-commission-headwinds-93CH-4914834)）。财报后首日反应续（首档已报盘前约 −1% / Evercore $100 短讯）；本窗 **无新 EDGAR**；Yahoo 个股 RSS 本窗 **0** 条。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续压，媒体盘中跌幅叙事**：247 Wall St. 约 10:54 ET「Intel and AMD Drop **3%**…NVIDIA Holds Steady」；TradingKey 约 11:15 ET 称 INTC 约 **−4.38%**（只引来源，本报告不取价）；BeInCrypto 约 11:00 ET「芯片股连跌 8 日」类题头。Kiryat Gat 产出影响仍未披露主线首档已报。EDGAR **0**；无公司新公告硬稿。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **软稿**：GNews 约 11:21 ET「Nokia's October Playbook: AI Field Trial…」类评论（ad-hoc）；**无新 6-K/业绩**。EDGAR **0**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **新：预测市场合并赔率升破 50%**：CNBC 约 **11:10 ET** 称 Kalshi「Tesla–SpaceX 于 2027 年 3 月前合并」合约赔率约 **56%**（周五早间自约 **29%** 跳升）；4 月/5 月前合约同步抬升；Roadster/SpaceX 推进器亮相与 Barclays 合并情景为首档已报背景（[CNBC Kalshi](https://www.cnbc.com/2026/10/16/tesla-spacex-merger-odds-rise-on-kalshi.html)）。**续**：Evercore $275 / 87% upside 类稿再传播（Yahoo/GNews 约 10:45 ET）；IBTimes 约 10:55 ET 称 Roadster 亮相后 TSLA/SPCX「股价变动不大」。**侧翼**：CNBC 约 11:18 ET SpaceX AI 政策负责人就 Grok 安全/性化图像在纽约市议会接受质询（非公司财务 8-K）。EDGAR **无** SPCX 申报。

#### 选股 / 关注命中（摘要）
5. **【选股】TSLA** · 与 SPCX 合并赔率/Roadster 同主题；首档盘中约 +1% 口径后，本窗以合并叙事与「股价变动不大」类稿为主。
6. **【选股】CRWV / NVDA / AMD / MU / SNDK / ASML** · 见宏观第 1、4 条；芯片链盘中续弱；Yahoo NVDA 多条（Nemotron / Texas supply / Super Micro 台湾芯片法评论等），多为二级评论。
7. **【选股】JPM / 金融** · CNBC：JPM 约 +2%、GS 约 +1%；EDGAR 本窗 JPM 例行 424B2 ×4。
8. **【选股】XOM** · EDGAR **DEFA14A** ×1（约 11:24 ET；额外代理材料），非 8-K。
9. **【选股】NFLX / UNH / META / GOOGL 等** · Yahoo 有条目，无本窗硬公司公告优先项。
10. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（10:41 ET 起，67/67）
- **JPM**：424B2 ×4（约 10:44–10:45 ET；定价补充），结构化票据，例行。
- **XOM**：DEFA14A ×1（约 11:24 ET）。
- **无持仓公司新申报，无 8-K。**（首档已报之 SIG Form 144 不复述。）

### 3. 盘中突发提示
- 持仓侧：**IBKR** 本窗新硬事实是 BMO 目标价 $105→$100（佣金逆风，评级仍 Outperform）；**SPCX** 新进展是 Kalshi 合并赔率升破 50% + NYC 议会 Grok 安全质询侧翼；**INTC** 媒体跌幅叙事加深但仍无公司新申报；**NOK** 仅软评。均无持仓 8-K。
- 选股侧：纳指跌幅加深、SMH 周线约 −8%、CRWV 周五约 −9%；软件相对芯片轮动稿出现。
- 宏观：道+/纳− 格局延续且纳指加深；Warsh→10 月按兵不动约 85% 续；Fed 例行终止两家银行执法行动。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini 在线但引擎端口不通；**关注列表暂不可用**（种子 NOK）。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch/WebSearch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-16 12:41 ET（00:41 HKT 10/17）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日第三档盘中；例程约 0–3 点 :34–:41 HKT 窗）
时间窗（美东）：**2026-10-16 11:34 – 约 12:41 ET**（港时 23:34 HKT 10/16 – 00:41 HKT 10/17；接今日第二档盘中终点 ≈ 11:34 ET）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines `connected=false`）
- ✅ **Mac mini 在线**（`072d4fa3-…`）：合天引擎 **8787** `healthz` 可达（`mode=live`，**`connected=false` / `account_ready=false`**）；HMAC（钥匙串 `ibkr-engine.assistant-hmac`，头 `X-Engine-*`）**GET `/assistant/v1/positions` 成功但返回 `positions=[]`** → 持仓**仍沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）。选股：Mac mini `config/stock_picks.json`（35）∪ 既有种子（64）= **64**；关注面板 `watchlist_panel.json` **symbols=[]**
- ❌ **Finnhub**：Mac mini `.env`/钥匙串**无** Finnhub key（历史 key 在 MacBook 钥匙串）→ 本档未调 company-news；正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：自 **11:34 ET** 起，**67/67**，本窗命中 **1**（**JPM 424B2 ×1** 约 11:54 ET；**无 8-K**；持仓四标的 **0**）
- 公开 RSS ✅（窗滤 11:34 ET 起）：CNBC Top 11；Markets 2；Tech 4；Economy 1；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS、Google News（SPCX/Fed/油价等）、WebFetch CNBC 直播页（页标更新约 **12:17 ET**）

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注种子 NOK）。**关注列表暂不可用**（面板空；种子保留 NOK）。

### 1. 宏观
1. **盘中段更新：纳指/标普续弱、道指仍相对抗跌（新口径）**：CNBC 直播页约 **12:17 ET** 更新：标普约 **−0.4%**、纳指约 **−1.1%**、道指仍在平盘上方；SMH 约 **−1%**、周线约 **−8%**（自 7 月来最差周节奏）。周线：标普约 **−1.4%**、纳指约 **−3.6%**、道指周线仍约 **+1%+**（[CNBC 直播](https://www.cnbc.com/2026/10/15/stock-market-today-live-updates.html)）。相对第二档约 11:31 ET（道 +0.3% / 纳 −1.1% / 标普 −0.4%），三大指数点位叙事大体同向，周线跌幅口径略加深。
2. **「非 AI」相对走强 / 轮动续（新稿）**：CNBC Markets 约 **12:38 ET**「Anything not tied to artificial intelligence took off this week」；金融等相对科技占优叙述续（JPM 约 +2% 等仍见直播页）。
3. **CRWV / AI 融资压力加深（新口径）**：CNBC 称 CoreWeave 约 **−10%**、周线约 **−23%+**（第二档约 −9% / −22%+ 之后的盘中加深）；约 **12:42 ET**「买被打压 CRWV 的鼓点变响」评论稿；Yahoo  midday 题头提联合创始人 IPO 以来约售 **$33 亿**股（二级评论）。债务「是否系统性」问答续（Angeles Rosen 等，直播页）。
4. **Warsh / 10 月按兵不动（续+分析）**：CME FedWatch 约 **85%** 按兵不动口径仍在直播页；CNBC 约 **12:27 ET** 分析稿称「人人预期 10 月按兵不动，Warsh 仍可能让市场意外」（非新利率决议）。Fed press_all 本窗 **0**。
5. **其他**：美方在曼谷双边谈及 Mastercard / 花旗对华市场准入（CNBC 约 12:46 ET）；OpenAI 相关「沙特籍雇员窃听案」与美国 AI 领导力评论（约 12:27 ET，非池内硬公告）。进口价格「四年最大同比」与 PPI 偏热主线第二档已报，本窗不重复展开。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· 本窗 **Yahoo/GNews 0 条新稿**；BMO 目标价 **$105→$100**（仍 Outperform）事实已在第二档；本窗无新 EDGAR。财报后首日盘中续压为媒体价格叙事（本报告不取价）。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· 本窗 **Yahoo/GNews 0**；芯片链弱势见宏观第 1 条（SMH/MU/AMD 题头）。无新公司公告；EDGAR **0**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· 本窗 **0** 新稿；EDGAR **0**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **本窗新进展**：
   - **Starshield / 乌克兰限制续更**：Yahoo/GNews 约 **12:00–12:23 ET**「Starshield 服务放缓/突然限制乌克兰使用」类更新稿（盘前/早盘已有相关叙事，本窗为 midday 续推）。
   - **合并叙事分化**：Yahoo 约 **11:43 ET**「There's no point」——Roadster 高调亮相**不代表**与 SpaceX 合并；Fool 约 12:15–12:20 ET 仍写「飞行车/SpaceX 技术」与长期预测评论；Kalshi 赔率升破 50% / Evercore $275 已在第二档，本窗不复述数字。
   - **侧翼**：AST SpaceMobile 大跌与 SpaceX 直连手机竞争叙事（GNews 约 12:37 ET）；频谱交易后仍难比肩电信巨头的分析（约 12:02 ET）；Benzinga「Q3 财报倒计时五大争议」（约 11:48 ET）。
   - EDGAR **无** SPCX 申报。NYC 议会 Grok 安全质询已在第二档，本窗 RSS 再推不展开。

#### 选股 / 关注命中（摘要）
5. **【选股】TSLA** · 与 SPCX Roadster/合并同主题；Yahoo 多条 midday「飞行 Roadster」评论；首档/二档已覆盖主链。
6. **【选股】CRWV / NVDA / AMD / MU / SNDK** · 见宏观第 1、3 条；Yahoo：MU  pledges **$50M** 美国存储研究（约 12:17 ET）；CoreWeave CEO 回应支出账单担忧（约 12:03 ET）。
7. **【选股】JPM** · 直播页称约 +2%；EDGAR 本窗 **424B2 ×1**（约 11:54 ET，例行定价补充）。
8. **【选股】AAPL / META / MSFT / GOOGL / LLY / NFLX 等** · Yahoo 有条目（AAPL 对英监管 Apple Pay；LLY Foundayo 获欧监管背书类；META 营收/AI 广告前瞻等），无本窗优先硬公告。
9. **【关注】NOK** · 见持仓条（本窗无新事实）。

#### SEC EDGAR（11:34 ET 起，67/67）
- **JPM**：424B2 ×1（约 11:54 ET；PRELIMINARY PRICING SUPPLEMENT），例行。
- **无持仓公司新申报，无 8-K。**

### 3. 盘中突发提示
- 持仓侧：本窗**无** IBKR/INTC/NOK 新硬稿；**SPCX** 主新事实为 Starshield/乌克兰限制 midday 续更 + 合并叙事出现「亮相≠合并」反向评论；均无持仓 8-K。
- 选股侧：CRWV 盘中跌幅口径加深至约 −10%/周 −23%+；「非 AI」相对走强稿；MU $50M 研究承诺。
- 宏观：12:17 ET 口径标普 −0.4%/纳 −1.1%/道相对抗跌；Warsh→10 月按兵不动约 85% 续；中美金融准入谈及。
- 降级说明：MacBook 离线；Mac mini 引擎 HMAC 通但 Gateway 未连→持仓快照；Finnhub 不可用；**关注列表暂不可用**（种子 NOK）。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS（0）、Yahoo 个股 RSS、Google News RSS、WebFetch/WebSearch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-16 13:43 ET（01:43 HKT 10/17）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日第四档盘中；例程约 0–3 点 :34–:43 HKT 窗）
时间窗（美东）：**2026-10-16 12:41 – 约 13:43 ET**（港时 00:41 – 01:43 HKT 10/17；接今日第三档盘中终点 ≈ 12:41 ET）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines `connected=false`）
- ✅ **Mac mini 在线**（`072d4fa3-…`）：合天引擎 **8787** `healthz` 可达（`mode=live`，**`connected=false` / `account_ready=false`**）；HMAC（钥匙串 `ibkr-engine.assistant-hmac`）**GET `/assistant/v1/positions` → `positions=[]`** → 持仓**仍沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）。选股：既有种子 **64**；关注面板 **symbols=[]**
- ❌ **Finnhub**：Mac mini 无 Finnhub key（历史 key 在 MacBook 钥匙串）→ 本档未调 company-news；正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：自 **12:41 ET** 起，**67/67**，本窗命中 **3**（**JPM 424B2 ×3** 约 12:51 / 13:33 / 13:35 ET；**无 8-K**；持仓四标的 **0**）
- 公开 RSS ✅（窗滤 12:41 ET 起）：CNBC Top 7；Markets 2；Tech 0；Economy 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS、Google News（SPCX/Fed/油价等）、WebFetch CNBC 直播页（页标更新约 **13:35 ET**）

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注种子 NOK）。**关注列表暂不可用**（面板空；种子保留 NOK）。

### 1. 宏观
1. **午后加深：标普/纳指跌幅扩大（新口径）**：CNBC 直播页约 **13:35 ET** 更新：标普约 **−1%**、纳指约 **−1.9%**、道指约 **−241 点 / −0.5%**；周线：标普约 **−2%**、纳指逾 **−4%**、道指周线仍约 **+1% 以内**。相对第三档约 12:17 ET（标普 −0.4% / 纳 −1.1% / 道相对抗跌），午后三大指数跌幅口径加深，道指由相对抗跌转为小幅下跌（[CNBC 直播](https://www.cnbc.com/2026/10/15/stock-market-today-live-updates.html)）。
2. **芯片 / AI 续压**：SMH 约 **−1%**、周线约 **−8%**（自 7 月来最差周节奏，与上档同口径）；MU/AMD/SNDK 领跌叙述续。CRWV 约 **−10%**、周线约 **−23%+**；CNBC 约 **13:36 ET**「买被打压 CRWV 的鼓点变响」续推（上档已有同题，本窗为午后再推）。
3. **油价午后上冲（新硬印）**：直播页称 WTI 约 **+2.9% 至 $100.78**、Brent 约 **+3.3% 至 $109.37**（能源股如 CVX 支撑道指叙述）；GNews/CNBC 题头亦见「原油上破 $100 / 霍尔木兹与俄乌炼厂」类 midday 稿。另有独立油评早些时仍写 WTI 约 **$99** 一带——以直播页 **13:35 ET** 口径为本窗主引用。
4. **美银短期 risk-off（新稿）**：CNBC 称 BofA Michael Hartnett 列未来约一个月「risk-off」四点：更高收益率与「10/28 需加息」叙述、中东/乌克兰推高油价、民主党「浪潮式」中期选举风险、AI 相关价格动作。Warsh/FedWatch 约 **85%** 10 月按兵不动口径仍在直播页（续，非新决议）。Fed press_all 本窗 **0**。
5. **其他**：CNBC 约 **13:02 ET** 预测市场 Tesla–SpaceX 合并赔率「高于 50%、指向 2027 年初」（Kalshi/Evercore 主链见更早档，本窗为 midday 再推）；美方曼谷谈及 Mastercard/花旗对华准入上档已报，RSS 再推不展开。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· 本窗 **Yahoo/GNews 0 条新稿**；BMO $105→$100 与财报后首日叙事见更早档。无新 EDGAR。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· Yahoo 约 **13:01 ET**「Chip Stocks Continue Downward Streak…」二级评论（非公司公告）；芯片链弱势见宏观第 2 条。EDGAR **0**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· 本窗 **0** 新稿；EDGAR **0**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **本窗新进展**：
   - **乌克兰 / Starshield 叙事续乱**：Yahoo/Barron's 约 **12:43 ET**「The SpaceX-Ukraine Situation Gets More Confusing」；白宫下令限速主链与 Zelenskyy「尚未完全恢复」等已在更早/上档，本窗为 midday 再梳理，不复述数字。
   - **财报/合并 buzz**：IBD 约 **13:32 ET**「SpaceX Earnings Due Amid AI Revenue Surge, Tesla Merger Buzz」；CNBC/Briefs 约 **13:02–13:28 ET** 预测市场合并赔率「高于 50%」（上档 Kalshi≈56%/Evercore $275 主链见更早，本窗只记 midday 再推）。
   - **侧翼**：Rocket Lab 目标下调/Planet Labs 下滑连带「SpaceX 小跌」叙述（约 12:51 ET）；SpaceX 直连手机 vs Verizon 牛案讨论（约 13:14 ET）；TSLA「飞行 Roadster 后回落、Musk 称 SpaceX 协作」约 12:41 ET 边界稿。
   - EDGAR **无** SPCX 申报。

#### 选股 / 关注命中（摘要）
5. **【选股】TSLA** · 与 SPCX Roadster/合并同主题；见持仓 SPCX 条。
6. **【选股】CRWV / NVDA / AMD / MU / SNDK / ASML** · 见宏观第 2 条；Yahoo：MU Netlist **$6 亿**和解类（约 13:24 ET）；SNDK 营收/存储定价评论；ASML「三要点」评论约 13:36 ET。
7. **【选股】JPM** · EDGAR 本窗 **424B2 ×3**（约 12:51 / 13:33 / 13:35 ET，例行定价补充）；Yahoo 长期投资者评论约 12:51 ET。
8. **【选股】NFLX** · CNBC 约 **13:02 ET**「新内容负责人到任」人事稿（非持仓）。
9. **【选股】AAPL / META / MSFT / GOOGL / AMZN / XOM / CVX 等** · Yahoo 有条目（白宫球室捐赠叙事、Mag7 财报前瞻、亚马逊距高点约 11% 等），无本窗优先硬公告；能源见宏观油价条。
10. **【关注】NOK** · 见持仓条（本窗无新事实）。

#### SEC EDGAR（12:41 ET 起，67/67）
- **JPM**：424B2 ×3（约 12:51 / 13:33 / 13:35 ET；PRELIMINARY/PRICING SUPPLEMENT），例行。上档 11:54 ET 那份不在本窗。
- **无持仓公司新申报，无 8-K。**

### 3. 盘中突发提示
- 持仓侧：本窗**无** IBKR/NOK 新硬稿；**INTC** 仅芯片链二级评论；**SPCX** 主新事实为乌克兰叙事 midday 再梳理 + 财报/合并赔率再推；均无持仓 8-K。
- 选股侧：CRWV 鼓点稿再推；MU $6 亿和解类；NFLX 内容负责人人事。
- 宏观：13:35 ET 口径标普 −1%/纳 −1.9%/道 −0.5%（较 12:17 加深）；WTI≈$100.78 / Brent≈$109.37；BofA 短期 risk-off；Warsh→10 月按兵不动约 85% 续。
- 降级说明：MacBook 离线；Mac mini 引擎 HMAC 通但 Gateway 未连→持仓快照；Finnhub 不可用；**关注列表暂不可用**（种子 NOK）。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS（0）、Yahoo 个股 RSS、Google News RSS、WebFetch/WebSearch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-16 14:43 ET（02:43 HKT 10/17）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日第五档盘中；例程约 0–3 点 :34–:43 HKT 窗）
时间窗（美东）：**2026-10-16 13:43 – 约 14:43 ET**（港时 01:43 – 02:43 HKT 10/17；接今日第四档盘中终点 ≈ 13:43 ET）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines `connected=false`）
- ✅ **Mac mini 在线**（`072d4fa3-…`）：合天引擎 **8787** `healthz` 可达（`mode=live`，**`connected=false` / `account_ready=false`**）；HMAC（钥匙串 `ibkr-engine.assistant-hmac`）**GET `/assistant/v1/positions` → `positions=[]`** → 持仓**仍沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）。选股：既有种子 **64**；关注面板 **symbols=[]**
- ❌ **Finnhub**：Mac mini 无 Finnhub key（历史 key 在 MacBook 钥匙串）→ 本档未调 company-news；正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch 为主
- SEC EDGAR ✅：自 **13:43 ET** 起，**67/67**，本窗命中 **11**（**JPM 424B2 ×5** 约 13:54 / 14:14 / 14:26 / 14:29 / 14:32 ET + **JPM SCHEDULE 13G/A ×6** 约 14:01 ET；**无 8-K**；持仓四标的 **0**）
- 公开 RSS ✅（窗滤约 12:41 ET 起、本窗重点 13:43+）：CNBC Top 10；Markets 2；Tech 1；Economy 2；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS、Google News（SPCX/IBKR/NOK/Fed/chips）、WebFetch CNBC 直播页（页标更新约 **14:38 ET / 2:38 PM EDT**）

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注种子 NOK）。**关注列表暂不可用**（面板空；种子保留 NOK）。

### 1. 宏观
1. **午后加深：纳指跌约 2%、标普约 −1.2%（新口径）**：CNBC 直播页约 **14:38 ET** 更新：标普约 **−1.2%**、纳指约 **−2.2%**、道指约 **−268 点 / −0.5%**；周线：标普约 **−2%**、纳指逾 **−4%**（自 6 月来最差周节奏）、道指周线仍约 **+1% 以内**。相对第四档约 13:35 ET（标普 −1% / 纳 −1.9% / 道 −0.5%），午后纳指与标普跌幅口径再加深（[CNBC 直播](https://www.cnbc.com/2026/10/15/stock-market-today-live-updates.html)）。通信服务 / 信息技术领跌标普板块约 **−2.7% / −2.4%**（CNBC 板块段）。
2. **芯片 / AI 续压 + 做空获利题头（新）**：SMH 约 **−1%**、周线约 **−8%**（与上档同口径）；Bloomberg/GNews 约 **13:44 ET**「自 2006 年来最长芯片抛售、空头约赚 **$320 亿**」题头；Yahoo 约 **14:35 ET**「芯片设备股创历史连跌纪录」类。CRWV 约 **−10%**、周线约 **−23%+**（与上档同口径续）；CNBC 约 **14:24 ET**「Austin Powers steamroller」CRWV 慢危机交易稿。
3. **油价硬印续（同口径）**：直播页仍写 WTI 约 **+2.9% 至 $100.78**、Brent 约 **+3.3% 至 $109.37**（上档已引，本窗直播页 14:38 仍保留同数）；GNews 亦见「油价跳至近 $110」类题头。
4. **财政赤字近 $2 万亿（新硬稿）**：CNBC 约 **14:00 ET**「美国 2026 财年预算赤字膨胀至近 **$2 万亿**，一年内升约 **12%**」；同窗分析稿把「近 $2T 赤字 + 美债收益率约 5%」并列为挑战题头。收益率续扰：CNBC 约 **14:26 ET**「Yields continue to rattle investors…」；WSJ/GNews 约 14:21 ET 美欧国债收益率略升。
5. **Warsh / FedWatch 约 85% 续；BofA risk-off 续**：直播页仍写 CME FedWatch 约 **85%** 10/27–28 按兵不动；BofA Hartnett 四点 risk-off 上档已报，本窗 RSS 再推不展开。Fed press_all 本窗 **0**。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **本窗软稿**：GNews/TradingKey 约 **14:15 ET** 称 IBKR 10/16 约 **−3.67%** 全日分析（只引来源，本报告不取价）；Simply Wall Street 约 **13:43 ET**「上调股息、Q3 利润与账户增长」复述类（财报主链见更早档）。BMO $105→$100 见第二档。无新 EDGAR。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· 本窗 Yahoo/GNews **0** 条公司级新稿；芯片链弱势见宏观第 2 条。EDGAR **0**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· GNews 约 **14:04 ET**「9 月空头兴趣报告」类软稿；无新 6-K/业绩。EDGAR **0**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **本窗新硬稿**：
   - **白宫澄清 Starlink 限制**：CNBC/GNews 约 **14:27 ET**「Trump says White House didn't order Starlink restrictions in Ukraine」——相对早盘/midday「白宫指令/限速」主链，本窗为官方否认口径（[CNBC](https://www.cnbc.com/2026/10/16/)；RSS Tech 同步）。
   - **合并叙事续**：Investopedia/GNews 约 **13:47 ET**「Wall Street Can’t Stop Sizing Up A Tesla-SpaceX Merger」；Kalshi≈56%/Evercore $275 见更早档，本窗不复述数字。
   - Yahoo 约 14:19–14:23 ET 多为 TSLA Roadster/财报日历带签，非 SPCX 公司公告。
   - EDGAR **无** SPCX 申报。

#### 选股 / 关注命中（摘要）
5. **【选股】TSLA** · Roadster「飞行演示后交付赔率下滑」类 Yahoo 稿约 14:19 ET；与 SPCX 合并同题见上。
6. **【选股】CRWV / NVDA / AMD / MU / TSM / ASML 等** · 见宏观第 2 条；Yahoo：Arm/AMD 约 −5% + Qualcomm 裁决加深抛售、TSM 跟跌（约 14:10 ET）；芯片设备连跌纪录（约 14:35 ET）；TSM 分析师 CapEx/Buy 评级再确认类（GNews）。
7. **【选股】JPM** · EDGAR 本窗 **424B2 ×5** + **SCHEDULE 13G/A ×6**（约 13:54–14:32 ET；例行定价补充与 13G/A），无 8-K。
8. **【选股】其他** · Yahoo 有 NFLX/TSLA 财报日历、XOM/CVX 能源跟涨叙述等，无本窗优先硬公告。
9. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（13:43 ET 起，67/67）
- **JPM**：424B2 ×5（约 13:54 / 14:14 / 14:26 / 14:29 / 14:32 ET；PRELIMINARY/PRICING SUPPLEMENT）+ SCHEDULE 13G/A ×6（约 14:01 ET），例行。上档 12:41–13:43 之 424B2×3 不在本窗。
- **无持仓公司新申报，无 8-K。**

### 3. 盘中突发提示
- 持仓侧：**SPCX** 本窗主新事实为 Trump/白宫否认下令限制乌克兰 Starlink（约 14:27 ET）；**IBKR** 仅全日跌幅分析软稿；**INTC/NOK** 无新硬公告；均无持仓 8-K。
- 选股侧：纳指约 −2.2% 口径再加深；芯片抛售「自 2006 最长」+ 空头约 $320 亿题头；CRWV 慢危机交易稿。
- 宏观：14:38 ET 口径标普 −1.2%/纳 −2.2%/道 −0.5%；财年赤字近 $2T（新）；油价 WTI≈$100.78 / Brent≈$109.37 续；Warsh→10 月按兵不动约 85% 续。
- 降级说明：MacBook 离线；Mac mini 引擎 HMAC 通但 Gateway 未连→持仓快照；Finnhub 不可用；**关注列表暂不可用**（种子 NOK）。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS（0）、Yahoo 个股 RSS、Google News RSS、WebFetch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-16 15:43 ET（03:43 HKT 10/17）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日第六档盘中；例程约 0–3 点 :34–:43 HKT 窗）
时间窗（美东）：**2026-10-16 14:43 – 约 15:43 ET**（港时 02:43 – 03:43 HKT 10/17；接今日第五档盘中终点 ≈ 14:43 ET）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines `connected=false`）
- ✅ **Mac mini 在线**（`072d4fa3-…`）：合天引擎 **8787** `healthz` 可达（`mode=live`，**`connected=false` / `account_ready=false`**）；HMAC（钥匙串 `ibkr-engine.assistant-hmac`，头 `X-Engine-Timestamp/Nonce/Signature`）**GET `/assistant/v1/positions` → `positions=[]`** → 持仓**仍沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）。选股：既有种子 **64**（mini `config/stock_picks.json` 现 35，并集仍按种子 64）；关注面板 **symbols=[]**
- ❌ **Finnhub**：Mac mini 钥匙串 **无** `ibkr-engine.finnhub-api-key`；MacBook 离线不可取钥 → 本档未调 company-news；正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch 为主
- SEC EDGAR ✅：自 **14:43 ET** 起，**67/67**，本窗命中 **1**（**JPM 424B2 ×1** 约 15:42 ET；**无 8-K**；持仓四标的 **0**）
- 公开 RSS ✅（本窗 14:43+）：CNBC Top 12；Markets 2；Tech 3；Economy 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS、Google News（SPCX/INTC/Fed/Iran-oil）、WebFetch CNBC 直播页（页标更新约 **15:45 ET / 3:45 PM EDT**）

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注种子 NOK）。**关注列表暂不可用**（面板空；种子保留 NOK）。

### 1. 宏观
1. **尾盘前再加深：纳指约 −2.4%、SMH 周线约 −10%（新口径）**：CNBC 直播页约 **15:45 ET** 更新：标普约 **−1.2%**、纳指约 **−2.4%**、道指约 **−266 点 / −0.5%**；周线：标普逾 **−2%**、纳指近 **−5%**（自 2025 年 4 月来最差周节奏）、道指周线仍约 **+1% 以内**。相对第五档约 14:38 ET（标普 −1.2% / 纳 −2.2% / 道 −0.5%），纳指跌幅口径再加深。SMH 约 **−3%**、周线约 **−10%**（第五档曾约 −1% / −8%）。CRWV 约 **−13%**、周线逾 **−26%**（第五档约 −10% / −23%+）（[CNBC 直播](https://www.cnbc.com/2026/10/15/stock-market-today-live-updates.html)）。
2. **VIX 升至约 21.32（新）**：CNBC 约 **15:10 ET** 段：Cboe VIX 约 **21.32**（相对当日约 **+4.8** 点），为约 6 月 10 日收盘水平以来最高收盘节奏；通常 >20 视为恐惧升温。RSS「fear gauge is ripping」约 15:28 ET 同题。
3. **油价结算口径更新（新）**：直播页写 WTI 结算约 **$101.41（+3.51%）**、Brent 约 **$109.86（+3.72%）**（相对第五档盘中约 $100.78 / $109.37）。CNBC Top 约 **15:45 ET**「Brent oil touches $110…」；GNews 亦见「Oil surges to $110…」（约 14:46 ET 起）。地缘：伊朗霍尔木兹 / 乌克兰打击俄炼厂叙事续。
4. **Warsh / FedWatch 约 82%（口径微调）**：直播页仍写 Warsh 曼谷 IMF「不预判」；CME FedWatch 约 **82%** 10/27–28 按兵不动（第五档约 85%）。GNews：Warsh「经济韧性、下步利率仍暧昧」（约 14:54 ET）。Fed press_all 本窗 **0**。
5. **下周财报季担忧（新题头）**：CNBC Markets/Top 约 **15:39 ET**「Major earnings reports are due next week, but strong results may not be enough…」。政治旁支：Katie Zacharia 卸任白宫新闻秘书（约 14:55 ET），与持仓无直接求交。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **本窗软稿**：Yahoo 约 **15:15 ET**「Ethereum Staking Launch 对客户意味」评论类；无新 EDGAR；财报后跌幅分析见第五档，本窗不复述。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· GNews/StockStory 约 **15:09 ET**「Intel、Lam、Amkor… 下跌」芯片链二级评论；无公司新公告、无 EDGAR。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· 本窗 Yahoo/GNews **0**；无新 6-K。EDGAR **0**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）·
   - **白宫否认 Starlink 限制（续）**：CNBC Tech/Top 约 **15:28 ET** 再推「Trump says White House didn't order Starlink restrictions in Ukraine」（第五档约 14:27 已报硬口径，本窗为媒体再推）。
   - **新旁支**：CNBC 约 **15:30 ET**「SpaceX AI policy leader grilled by NYC Council on Grok safety, sexualized images」——公司政策/舆情侧，非 SEC 申报。
   - TradingKey/GNews 约 **15:15 ET** 称 SPCX 10/16 约 **−3.36%** 驱动分析（只引来源）。EDGAR **无** SPCX 申报。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV / NVDA / AMD / TSM / ASML 等** · 见宏观第 1 条；Yahoo：CRWV/Nebius「neoclouds 下挫 + fear index」（约 15:37 ET）；「非 NVDA/TSM、设备商才是瓶颈」类（约 15:15 ET）；NVDA 市值蒸发叙事多条（约 14:51–15:15 ET）。
6. **【选股】AAPL / Mag7** · Yahoo 约 **15:34 ET**「Apple 成 2026 Mag7 年内表现最佳」；CNBC Tech 约 14:55 ET iPhone Duo $1,999 题头。
7. **【选股】JPM** · EDGAR 本窗 **424B2 ×1**（约 15:42 ET，定价补充），例行；无 8-K。
8. **【选股】XOM / 能源** · Yahoo 炼油利润叙事约 15:05 ET；能源板块跟涨见宏观油价。
9. **【关注】NOK** · 见持仓条（本窗静默）。

#### SEC EDGAR（14:43 ET 起，67/67）
- **JPM**：424B2 ×1（约 15:42 ET），结构化票据定价补充，例行。
- **无持仓公司新申报，无 8-K。**

### 3. 盘中突发提示
- 持仓侧：<span style="color:red">SPCX</span> 以白宫否认续推 + NYC Council/Grok 安全听证旁支为主；<span style="color:red">IBKR</span> 仅 staking 软稿；<span style="color:red">INTC</span> 芯片链二级；<span style="color:red">NOK</span> 静默。均无 8-K。
- 选股侧：AI/芯片尾盘前再压（SMH 周约 −10%、CRWV 约 −13%）；油价结算抬升；AAPL 相对抗跌叙事。
- 宏观：纳指近 −2.4% / 周近 −5%；**VIX≈21.32**；WTI/Brent 结算约 **$101.41 / $109.86**；FedWatch 约 82%。
- 降级说明：MacBook 离线；Mac mini 引擎 HMAC 通但 Gateway 未连→持仓快照；Finnhub 不可用；**关注列表暂不可用**（种子 NOK）。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS（0）、Yahoo 个股 RSS、Google News RSS、WebFetch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。
