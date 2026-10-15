# 盘中新闻 · 2026-10-15（#134 · 模式：盘中定时 · 部分降级）

接盘前指针：`premarket_news_window_et` = 2026-10-14T15:36 / 2026-10-15T09:52；本档为今日**首档**盘中新闻。

## 盘中 · 2026-10-15 11:00 ET（23:00 HKT 10/15）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日首档盘中）
时间窗（美东）：**2026-10-15 09:52 – 约 11:00 ET**（港时 21:52 – 23:00 HKT 10/15；接今晚盘前 `premarket_news` 终点 ≈ 09:52 ET）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**、❌ **Mac mini 离线**（ListMachines 23:01 / 约 23:08 HKT 两次均 connected=false）→ 引擎 `/assistant/v1/positions` 不可达，持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股/关注复用今晚盘前种子（`universe_seed.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：09:52 ET 起申报，**67/67 读取成功**，本窗原始 28 份，扣除盘前档已收的 2 份后 **26** 份新申报（全部 **JPM 424B2** 结构化票据定价/初步定价补充；**无 8-K**；持仓四标的 **0** 命中）
- 公开 RSS ✅：CNBC Top 10；Economy 1；Markets 1；Tech 3；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股 37 只）、Google News（SPCX/NOK/INTC/IBKR/TSM/开盘/芯片）、WebFetch 核对 CNBC 盘中直播与全球科技抛售稿、Barclays 特斯拉-SpaceX 报告转述、Nokia 公告原文

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。**关注列表暂不可用**（机器离线；种子保留 NOK）。

### 1. 宏观
1. **开盘段：道指强、纳指弱**：CNBC 盘中直播 **11:02 ET** 更新：标普 500 基本持平、纳指约 **−0.5%**、道指约 **+473 点（+0.9%）**；开盘时标普约 −0.5%、纳指约 −1.3%、道指约 +269 点。支撑来自科技外板块：**WMT 约 +4%**（德银上调至买入）、**MRK 约 +3%**；罗素 2000 周三收盘较 8/14 高点跌 **11%**、进入回调区（[CNBC](https://www.cnbc.com/2026/10/14/stock-market-today-live-updates.html)）。
2. **PPI（续，补细节）**：9 月 PPI 环比 **+1.3%**（预期 0.6%）、同比 **+6.3%**（预期 5.5%），月/年涨幅均为 2022 年以来最大；CNBC 约 **10:43 ET** 发经济稿（[CNBC](https://www.cnbc.com/2026/10/15/september-producer-price-index-retail-sales-data.html)）。盘前档已报，本窗只补环比与预期对比。
3. **全球 AI/芯片抛售加深（新进展）**：CNBC 约 **10:40 ET** 更新：全球市值最大的 20 只 AI/半导体股本周合计蒸发逾 **1 万亿美元**；美股盘中 **NVDA 约 −2.5%、MU 约 −3.5%、AMD 约 −6%、INTC 约 −6.5%、DELL 超 −8%、CRWV 约 −10%、NBIS 近 −8%**；欧洲 ASML 约 −5.2%。驱动叙事：美债收益率逾 5%、AI 融资成本、2029 年前后存储过剩担忧（CXMT 架构突破、Musk 称「中国 2028 年将造大量 RAM」）（[CNBC](https://www.cnbc.com/2026/10/15/sk-hynix-samsung-softbank-stocks-asia-tech-rout-ai-funding-worries.html)）。同一直播援引消息人士称 **Anthropic 三季度营收约 168 亿美元**，部分交易员担心增速不足以支撑芯片股涨幅。Kospi 收跌 **7.57%**、日经 **−4.9%**（盘前档已报，本处只作收盘数确认）。
4. **伊朗（新进展）**：CNN 援引美方官员称，若恢复对伊朗打击，美军方案包括可能使用 **GBU-43/B「炸弹之母」**；CNBC 未独立核实；特朗普 10/8 称中期选举（11/3）前不恢复打击；伊朗议长称将军事与谈判并用（CNBC 约 **10:51 ET**，[CNBC](https://www.cnbc.com/2026/10/15/us-iran-war-trump-hormuz.html)）。油价：直播稿称 Brent 12 月合约约 **−1.66% 至 104.31 美元**、WTI 约 **−1.09% 至 94.05 美元**（盘前段口径）。
5. **其他**：欧元区 8 月工业产出同比 −1.1%（预期 −0.1%）；英国 8 月 GDP +0.1% 好于预期（直播稿，窗外早盘补记）。Fed press_all 本窗 **0**。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **盘中跌幅扩大（新进展）**：CNBC 约 10:40 ET 称 Intel 约跌 **6.5%**；TradingKey 约 **10:15 ET** 标题称约 **−6.66%**，并把驱动归于：**Musk 的 Terafab 据报与台积电洽谈专属产能**（市场此前预期 Intel 代工承接部分 Terafab 需求）、Kiryat Gat 工厂事故的生产风险、代工亏损与资本开支（[TradingKey](https://www.tradingkey.com/news/market-movers/262218931-market-movers-intc-20261015)）；StreetInsider 约 10:16 ET「代工风险与板块压力」、Investing.com 约 10:18 ET「Intel 为何下跌」。CNBC 稿另提 **Intel 与 Broadcom CEO 周一警告融资可能成 AI 热潮主要逆风**。Terafab-台积电为媒体报道，**Intel 无新公告**，EDGAR 无新申报。
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **新进展：Barclays 称特斯拉-SpaceX 合并或在 12 月前宣布**（Investing.com/Yahoo 约 **10:02 ET**）：分析师 Dan Levy 认为 SpaceX 更可能作为收购方、全股票交易；一种情形是在特斯拉 2026 年股东大会（须在 **12/6** 前召开）前宣布，另一种是未来 6–12 个月单独公布；按约 **2.1 万亿 / 1.5 万亿美元**市值估算，Musk 合并后约持股 37%、投票权约 56%；需双方董事会与股东批准、反垄断审查，并可能涉及国家安全审查（[Yahoo/Investing.com](https://finance.yahoo.com/markets/stocks/articles/tesla-spacex-merger-could-announced-140210982.html)）——**分析师情景推演，非公司公告**。其他：Starlink 上线 **United Airlines** 近半航班（Stocktwits 约 10:49 ET）；乌克兰 Starlink 限速续（Barron's 约 09:54 ET「SpaceX 的乌克兰问题」、Seeking Alpha 约 10:20 ET「与特朗普裂痕加深」、Yahoo 视频约 10:11 ET），盘前已报的「10/15 恢复」本窗未见新官方确认；特斯拉 Roadster 今晚发布据 Barclays 将展示 SpaceX 研制的冷气推进器。同业 Rocket Lab 因 Neutron 推迟至 2027 年大跌（CNBC/Barron's）。EDGAR **无** SPCX 申报。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **例行公告**：Nokia 10:00 ET（17:00 EEST）发布多份《管理层交易》通知——高管 **David Heard 获授 35,110 股**、另有 Mahajan / Hammarén / Owczarek 等人，性质均为「**股权激励发放**」（场外、无单价），并发布《自有股份变动》公告（[Nokia via Yahoo](https://finance.yahoo.com/markets/stocks/articles/nokia-corporation-managers-transactions-heard-140000508.html)；Stock Titan/Pluang 转述）。**属例行激励发放，非公司业务事件**。同业背景：直播稿称 **Ericsson Q3 好于预期**，净销售 595 亿瑞典克朗（同比 +6%）、调整后 EBITA 101 亿瑞典克朗（预期 78.7 亿），伦敦早盘约 +7.5%（CNBC 直播，窗外早盘补记）。EDGAR 无。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **续（财报前瞻）**：Investing.com 约 **09:47–09:52 ET** 前瞻稿：今日盘后发布三季报，共识 **EPS 0.67 美元、营收约 18.7 亿美元**（同比约 +17.8% / +12.7%，但略低于 Q2 的 0.69 / 18.8 亿）；近 60 天 EPS 预期下修约 3.6%；9 月末客户账户 **557.6 万**（同比 +35%）（[Investing.com](https://www.investing.com/news/earnings/interactive-brokers-earnings-up-next-can-growth-pace-hold-93CH-4952062)）。时间仍为约 16:00 ET 发稿 / 16:30 ET 电话会（盘前档已报）。同业：Robinhood、Cboe 在 SEC 胜诉后扩充预测市场产品（Barron's 约 10:51 ET）。EDGAR 无。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV / NBIS** · 盘中第二天续跌（CNBC 直播约 −7%、全球稿约 −10% / NBIS 近 −8%）；Yahoo 约 10:07–10:45 ET 多篇：AI 信用违约保险成本上升、ARK 买入 CRWV、分析师称黄仁勋「想说时才会谈 CoreWeave」、「为何仍相对安全」评论。前档已报的债券收益率/CEO 备忘录不复述。
6. **【选股】NVDA / AMD / MU / SNDK / DELL** · 见宏观第 3 条；NVDA 约 **11:00 ET** 发布三款开放 AI 模型（Yahoo）。
7. **【选股】TSM** · 续：IBD 约 09:59 ET「超预期并上调」稿；Barron's 约 10:18 ET「台积电财报亮眼后下跌，Musk 洽谈或抵消 AI 芯片担忧」（对应 Terafab 报道）；TipRanks 称 Q4 营收指引 **523–543 亿美元**。CNBC 称台股 TSMC 收跌 1.81%。
8. **【选股】TSLA** · Barclays 合并情景（见 SPCX 条）；Roadster 今晚发布前股价走弱类标题（Barron's 约 09:53 ET）。
9. **【选股】WMT / MRK** · CNBC 直播：WMT 约 +4%（德银上调至买入）、MRK 约 +3%。
10. **【选股】AMAT** · 开设 **50 亿美元**半导体创新中心（Yahoo 约 10:45 ET）。
11. **【选股】LLY** · 确认三季报发布日期与电话会安排（Yahoo 约 10:00 ET，公司公告）。
12. **【选股】AMZN / GOOGL / META / MSFT / AAPL** · AWS/Anthropic 争建「前线部署工程师」团队（CNBC 约 10:10 ET）；日本拟向 GlobalFoundries 纽约新厂投入最多 **210 亿美元**（Yahoo 约 10:46 ET，AAPL 标签）；其余多为评论稿。
13. **【选股】JPM** · EDGAR 本窗例行 424B2 ×26（见下）。
14. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（09:52 ET 起，67/67）
- **JPM**：424B2 ×26（09:56 – 10:42 ET；定价补充 ×18、初步定价补充 ×7、424B2 ×1），结构化票据，例行；09:52 / 09:55 两份已在盘前档，不重复。
- **无持仓公司新申报，无 8-K。**

### 3. 盘中突发提示
- 持仓侧：**INTC 盘中约跌 6.5–6.66%**，新增驱动为 Terafab 据报与台积电洽谈（媒体报道，公司无公告）；**SPCX** 出现 Barclays「特斯拉-SpaceX 合并或 12 月前宣布」情景报告（分析师观点，非公告）；**NOK** 仅例行股权激励公告；**IBKR** 今日盘后财报不变（共识 0.67 / 约 18.7 亿）。均无 8-K。
- 选股侧：AI 硬件/新云续跌（AMD −6%、DELL −8%+、CRWV −7~−10%）；WMT/MRK 逆势走强。
- 宏观：PPI 同比 6.3%/环比 1.3%；全球 AI 芯片股本周蒸发逾 1 万亿美元；美方据报考虑对伊朗动用「炸弹之母」；道指涨、纳指跌。
- 降级说明：MacBook、Mac mini 均离线 → 持仓为 10/10 快照、Finnhub 不可用、关注列表暂不可用（种子 NOK）。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch/WebSearch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。
