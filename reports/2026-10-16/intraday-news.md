# 盘中新闻 · 2026-10-16（#134 · 模式：盘中定时 · 部分降级）

接盘前指针：`premarket_news_window_et` = 2026-10-15T15:35 / 2026-10-16T09:32；本档为今日**首档**盘中新闻。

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
