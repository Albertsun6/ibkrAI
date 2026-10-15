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

## 盘中 · 2026-10-15 11:54 ET（23:54 HKT 10/15）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日第二档盘中）
时间窗（美东）：**2026-10-15 11:00 – 约 11:54 ET**（港时 23:00 – 23:54 HKT 10/15；接上一档盘中 `intraday_news_window_et` 终点 11:00 ET）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**、❌ **Mac mini 离线**（ListMachines 约 23:56 HKT connected=false）→ 引擎 `/assistant/v1/positions` 不可达，持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股/关注复用今晚种子（`universe_seed.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：11:00 ET 起申报，**67/67 读取成功**，本窗 **2** 份新申报（均为 **JPM 424B2**；**无 8-K**；持仓四标的 **0** 命中；与上一档 26 份无重叠）
- 公开 RSS ✅：CNBC Top 6；Economy 1；Markets 1；Tech 2；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股 37 只）；Google News（SPCX/NOK/INTC/IBKR/TSM/宏观/芯片；INTC/IBKR/伊朗三组首轮 503，重试成功）；WebFetch 核对 CNBC 盘中直播（11:49 ET 更新）、CNBC PPI/PCE 稿、CNBC 台积电产能稿、Motley Fool SpaceX 稿、MT Newswires 欧洲 ADR 稿；WebSearch 核对台积电法说会 EMIB-T 问答、Musk/Starshield 报道、Barclays 合并时间表

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。**关注列表暂不可用**（机器离线；种子保留 NOK）。

### 1. 宏观
1. **指数（新进展）**：CNBC 盘中直播 **11:49 ET** 更新：道指约 **+553 点（+1.1%）**、标普 500 约 **+0.2%**、纳指约 **−0.2%**（较 11:00 ET 档的纳指 −0.5% 收窄，标普由持平转小涨）；资金从科技股轮动至非科技板块，**NKE 涨逾 5%**、**Crocs 约 +6%**（Barclays 上调至增持，目标价 139 美元），WMT 约 +4%、MRK 涨逾 3% 续（[CNBC](https://www.cnbc.com/2026/10/14/stock-market-today-live-updates.html)）。Barchart 约 11:27 ET 标题「指数反弹，资金轮出芯片股」。
2. **PPI → 加息预期（新进展）**：CNBC 约 **11:37 ET**：7 家华尔街机构据 CPI+PPI 估算 9 月**核心 PCE 环比约 +0.32%**（8 月 0.25%；区间 Barclays 0.35% – Oxford 0.29%），核心 PCE 同比将升至约 **3.1%**；Fed 期货显示**月底会议加息概率约 29%**、**12 月前至少加息一次约 91%**；PPI 剔除食品/能源/贸易服务后仍 **+0.5%**，汽油价格 +20% 领涨；Nationwide 首席经济学家称「两周后再加息有真实风险」，Mizuho 称「仅看数据，美联储没有理由犹豫」（[CNBC](https://www.cnbc.com/2026/10/15/pce-ppi-september-fed-reserve-rate-hike.html)）。FOREX.com 约 11:22 ET 称美元指数与美债收益率回落。
3. **Anthropic 营收引发 AI 担忧（新进展）**：CNBC 直播：DA Davidson 分析师 Gil Luria 称 Anthropic 三季度营收约 **168 亿美元**（二季度 116 亿、一季度 47 亿）「不是任何人想看到的」，增速放缓；但 FT 报道其三季度**现金流为正**；Luria 认为整体 AI 支出仍将陡升（CNBC 直播）。Yahoo 约 11:24 ET「Anthropic 营收报道为何加重 AI 股跌势」。（营收数上一档已报，本条只补分析师观点与现金流。）
4. **芯片抛售续**：Stocktwits 约 11:28 ET 援引 Saxo 称 AI 融资收紧或波及供应链，AMD/NVDA 等续跌；Morningstar 约 11:32 ET「芯片股抛售由亚洲蔓延至欧美」；Yahoo 约 11:34 ET「NVDA 领跌芯片股」。具体跌幅本窗无新的权威数，不复述上一档。
5. **能源/伊朗**：本窗未见伊朗/霍尔木兹新的官方事件；The Independent 约 11:16 ET 称美国汽油均价高于 4 美元的天数创年度纪录；OilPrice 约 11:30 ET 称若霍尔木兹 LNG 持续受阻、巴基斯坦冬季将缺气。油价无新的盘中报价（CNBC 直播仍为早段 Brent 约 104.31 / WTI 约 94.05 美元口径）。
6. **其他**：参议员 Warren 与众议员 Garcia 推动立法，要求与爱泼斯坦有关的银行及部分高管公开记录（CNBC 约 11:30 ET；未逐一核实点名机构）。Fed press_all 本窗 **0**。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **新进展：盘中走弱，媒体归因 Musk 涉乌言论**：Motley Fool（约 10:58 ET 发稿，Yahoo 11:18 ET 转载）称 SpaceX 截至 **10:50 ET 约跌 3.5%**（早盘低点后有所回升），归因于 Musk 在 X 上称 Starshield（军用版）限速「由美军、最终由总统决定」、并发文「**Time for Zelensky to go**」，或疏远 Starlink 客户群；稿内称截至 Q2 Starlink 在轨卫星逾 1 万颗、服务 167 国约 1,200 万用户，为 SpaceX 唯一盈利板块、上半年约占营收 60%（[Motley Fool](https://www.fool.com/investing/2026/10/15/why-spacex-stock-is-sinking-today/)；言论另见 [BBC](https://www.bbc.co.uk/news/articles/c8wy9veedgygo)、[AFP](https://www.afp.com/en/musk-calls-ukraines-zelensky-go-after-satellite-slowdown-row)）。**乌克兰连接状态**：Al Jazeera（10/15 发稿）援引乌国防部消息人士称 **Starshield 连接已恢复**；前防长 Fedorov 称时速 160 km/h 以内的 Starlink 连接正在恢复，并要求完全解除 Starshield 限速（[Al Jazeera](https://www.aljazeera.com/news/2026/10/15/what-is-starshield-and-who-limited-ukraines-access-to-it)）——**非 SpaceX/美方官方确认**。其他：Seeking Alpha 约 11:27 ET「SpaceX 的乌克兰动作将加剧 Starlink 竞争」；Guardian 约 11:42 ET Starshield 解读稿；TradingKey 约 10:57 ET 转述 Barclays 合并时间表细节（**10 月下旬至 11 月初**宣布亦有可能，但会增加在股东大会上获批的难度）——续上一档，属分析师情景。EDGAR **无** SPCX 申报。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **新进展（同业表态）**：台积电董事长魏哲家在 10/15 法说会被问及「若客户先选 Intel **EMIB-T** 封装但供应不足，台积电是否支援」时表示，首要任务是确保客户产品顺利上市，「这个暗示已经很足够了」；称台积电已量产 5 倍光罩尺寸先进封装、良率优异，CoWoS 仍是客户首选（Stocktwits 约 **11:19 ET**；[Investing.com 法说会实录](https://www.investing.com/news/transcripts/earnings-call-transcript-tsmc-beats-q3-2026-estimates-as-stock-slips-93CH-4950695)、[镜报](https://www.mirrordaily.news/story/91784)）。镜报另提「近期传出 Google 下一代 TPU 将改用 Intel EMIB-T」——**传闻，台积电/Google/Intel 均未证实**。CNBC 约 11:04 ET（11:51 更新）台积电产能稿引 TechInsights 称大型芯片商「都在 Intel 测试」，Intel 或成第二供应源（[CNBC](https://www.cnbc.com/2026/10/15/nvidia-apple-broadcom-in-fierce-battle-to-make-chips-at-tsmc.html)）。盘中跌幅本窗无新的权威数（上一档约 −6.5%，不复述）。**Intel 无新公告**，EDGAR 无。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **ADR 走弱、同业分化**：MT Newswires 约 **11:19 ET**：S&P 欧洲精选 ADR 指数 +1.3%，**Nokia ADR 约 −1.3%**、为欧洲大陆 ADR 跌幅之首，同业 **Ericsson ADR 约 +9.1%**（Q3 好于预期，上一档已报业绩细节）（[Yahoo/MT Newswires](https://finance.yahoo.com/markets/stocks/articles/european-equities-traded-us-american-151951049.html)）。本窗**无 Nokia 新公告**（10:00 ET 的例行股权激励公告上一档已报）。EDGAR 无。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **续，无新事实**：今日盘后约 **16:00 ET** 发稿、**16:30 ET** 电话会（公司 9/24 公告，即港时 10/16 04:00 / 04:30）；MarketBeat 共识 **EPS 0.668 / 营收约 18.6 亿美元**（与上一档 Investing.com 口径一致）。注：搜索结果中 ORTEX 一篇称「昨日已公布 Q3」的稿件与公司公布日程矛盾，判为错误稿，**不采信**。EDGAR 无。

#### 选股 / 关注命中（摘要）
5. **【选股】TSM** · CNBC 约 11:04/11:51 ET：台积电连续第六个季度创纪录利润，指引 **Q4 营收同比约 +58%**；北美 CEO Sajiv Dalal 称每天至少接 10 通产能电话，NVDA/AAPL/AVGO/AMD 争抢产能；Mizuho 称若算力需求维持现速，未来 12–18 个月产能约束或威胁部分 AI 基建计划（[CNBC](https://www.cnbc.com/2026/10/15/nvidia-apple-broadcom-in-fierce-battle-to-make-chips-at-tsmc.html)）。EMIB-T 表态见 INTC 条。
6. **【选股】NVDA / AMD / MU / SNDK** · 见宏观第 4 条；德国据报将与 NVIDIA 合作 AI 发展计划（Yahoo 约 11:28 ET）；Fool 约 11:15 ET「Micron 为何仍在跌」。
7. **【选股】CRWV / NBIS** · CNBC 直播 11:49 版：CRWV 约 **−7%**（续跌）；247wallst 约 11:19 ET「Cramer：内部人抛售」评论稿。前档已报的债券/CEO 备忘录不复述。
8. **【选股】MSFT** · Stocktwits 约 11:13 ET：财报前获多家上调目标价，TD Cowen 称 Azure 超预期潜力「高于往常」；247wallst 称据报仍在寻求 20% 成本削减。
9. **【选股】META / NFLX** · Oppenheimer：META 投资者关注 AI 助手 Muse 的回报（约 11:44 ET）；NFLX 因定价与内容片单情绪改善（约 11:43 ET）。
10. **【选股】NEE** · Yahoo 约 11:36 ET：拟议 **670 亿美元**收购面临不确定性（评论稿）。
11. **【选股】GOOGL / AAPL** · 小鹏扩大与 Google 合作、座舱接入 Google Play（约 11:33 ET）；Yahoo 约 11:04 ET「AI 股暴跌之际苹果走强」。Google TPU 改用 EMIB-T 为传闻（见 INTC 条）。
12. **【选股】WMT / MRK** · CNBC 直播：WMT 约 +4%、MRK 涨逾 3%（续）。
13. **【选股】CAT** · 公司公告投资北卡制造业人才培训（约 11:00 ET，例行）。
14. **【选股】JPM** · EDGAR 本窗例行 424B2 ×2（见下）。
15. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（11:00 ET 起，67/67）
- **JPM**：424B2 ×2（11:31 ET 定价补充；11:43 ET 初步定价补充），结构化票据，例行；与上一档 26 份不重复。
- **无持仓公司新申报，无 8-K。**

### 3. 盘中突发提示
- 持仓侧：**SPCX** 盘中约跌 3–3.5%，媒体归因 Musk「Time for Zelensky to go」与 Starshield 由美方控制的言论；乌方消息称 Starshield 已恢复（非官方确认）。**INTC** 无公司新闻，台积电 CEO 暗示可在 Intel EMIB-T 供应不足时支援客户（同业表态）。**NOK** ADR 约 −1.3%，Ericsson ADR 约 +9.1%，无 Nokia 新公告。**IBKR** 今日盘后财报不变。均无 8-K。
- 选股侧：芯片/新云续弱（CRWV 约 −7%）；非科技板块轮动走强（NKE、WMT、MRK）；TSM 产能争夺稿。
- 宏观：道指约 +1.1%、纳指约 −0.2%（跌幅收窄）；核心 PCE 预估 +0.32%，Fed 期货 12 月前加息概率约 91%（月底约 29%）；DA Davidson 称 Anthropic 营收令人失望但 FT 称现金流为正。
- 降级说明：MacBook、Mac mini 均离线 → 持仓为 10/10 快照、Finnhub 不可用、关注列表暂不可用（种子 NOK）。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch/WebSearch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-15 12:51 ET（00:51 HKT 10/16）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日第三档盘中）
时间窗（美东）：**2026-10-15 11:54 – 约 12:51 ET**（港时 23:54 HKT 10/15 – 00:51 HKT 10/16；接上一档盘中 `intraday_news_window_et` 终点 11:54 ET）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**、❌ **Mac mini 离线**（ListMachines 约 00:52 HKT connected=false）→ 引擎 `/assistant/v1/positions` 不可达，持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股/关注复用今晚种子（`universe_seed.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：11:54 ET 起申报，**67/67 读取成功**，本窗 **11** 份新申报（均为 **JPM** 例行 424B2×4 / 424B3×4 / FWP×3；**无 8-K**；持仓四标的 **0** 命中；与上一档 2 份无重叠）
- 公开 RSS ✅：CNBC Top 9；Economy 1；Markets 2；Tech 1；Fed press_all **0**（含约 12:52 ET 标题，正文以窗内更新为准）
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股 37 只）；Google News（NOK/INTC/TSM/FED/chips 等；SPCX/IBKR/伊朗三组首轮 503，重试部分成功）；WebFetch 核对 CNBC 盘中直播（12:08 ET 更新）、CNBC IEA 柴油稿（12:37 ET）、Motley Fool 午盘稿；WebSearch 核对 Huang/CoreWeave、IEA 声明、IBKR 盘后日程

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。**关注列表暂不可用**（机器离线；种子保留 NOK）。

### 1. 宏观
1. **指数（新进展）**：CNBC 盘中直播 **12:08 ET** 更新：道指约 **+454 点（+0.9%）**、标普 500 约 **+0.2%**、纳指约 **−0.3%**（较 11:54 ET 档 11:49 口径的道指 +1.1%/纳指 −0.2% 略有回吐）；资金续轮出科技，**NKE 涨逾 5%**、WMT 约 +2%、MRK 约 +2% 续（[CNBC](https://www.cnbc.com/2026/10/14/stock-market-today-live-updates.html)）。IBD 约 12:35 ET「道指加强、纳指跌幅收窄」；Fool 约 11:38 ET 午盘稿口径接近（道约 +0.98%、纳约 −0.36%）。10 年期美债收益率 CNBC 约 12:14 ET 称因避险滑落（Yahoo 另有约 5.05% 口径）。
2. **IEA 加速释放柴油库存（本窗新硬事实）**：CNBC 约 **12:37 ET**（标题约 12:47）：国际能源署成员国同意**尽快释放逾 2,000 万桶柴油**（不到全球一日需求、约合美国五日消费）；未给具体日程；G7 此前曾称约 20 日内部署；柴油期货当日约跌逾 1% 至约 **4.86 美元**；AAA 称美国零售柴油均价约 **6.32 美元/加仑**（同比高约 70%）；IEA 称 3 月承诺的 4 亿桶中已释放约 3.3 亿、余约 1 亿将适时释放（[CNBC](https://www.cnbc.com/2026/10/15/iea-diesel-price-ukraine-iran-oil.html)；Reuters/GNews 约 12:09 同向）。分析师称此举**不解决**中东/俄炼厂受损与美国炼厂满负荷的产能问题。
3. **AI 融资/新云信用（新进展）**：CNBC 约 12:01 ET「新云抛售背后」；约 12:19 ET Nvidia/AMD/Dell 全球科技抛售稿。Yahoo/Bloomberg 约 **12:20–12:27 ET**：Nvidia CEO **Jensen Huang** 称 **CoreWeave 不需要（Nvidia）背书/救助**（backstop），并称其财务在改善、资本成本在下降；同期 CRWV 股/债续承压。CNBC Markets 标题约 12:52 ET（窗沿）称 CoreWeave **CDS 触及困境水平**——窗内以 Yahoo 约 11:56「信用风险盘中高点」与 Huang 表态为主，不凭印象报具体利差。
4. **PPI/加息预期**：CNBC Top 约 12:15 ET 再推「批发价同比 +6.3%」头条（数字上一档已报）；本窗无新的权威 PCE/FedWatch 百分比更新，不复述 11:54 档核心 PCE 预估与加息概率。
5. **能源/伊朗**：本窗未见霍尔木兹新的官方袭击事件；宏观焦点转向 IEA 柴油释放（见上）。油价早段 Brent/WTI 口径上一档已引，本窗无新的权威盘中报价。
6. **其他**：Warren/Garcia 盯爱泼斯坦关联银行续（CNBC 约 12:39 ET）；Fed press_all 本窗 **0**。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续，无公司新公告**：盘中走弱与 Musk 涉乌/Starshield 言论、乌方称连接已恢复等上一档已报，本窗不复述跌幅。Yahoo 约 **11:57 ET**「SpaceX 与特斯拉合并」再炒作（分析师情景续）；约 12:25 ET 特斯拉飞行 Roadster 演示相关（非 SPCX 公司公告）。GNews 约 **12:08 ET** 参议员 Blumenthal 谈 Starshield 与对乌施压；约 **12:35 ET** Rocket Lab 将 Neutron 首飞推迟至 2027、竞对 SpaceX 市占受挫的评论稿。Axios 等称乌方官员表示 Starlink/Starshield **已恢复满负荷**（非 SpaceX 官方确认，续）。EDGAR **无** SPCX 申报。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续，无公司新闻**：台积电 CEO EMIB-T 同业表态与产能争夺稿上一档已报。本窗 Yahoo 约 12:30 ET 有 AMD 评论稿顺带提及芯片板块，**非 Intel 公告**；GNews/CNBC 芯片抛售续（NVDA/AMD 等）。未采信与盘中抛售叙事明显矛盾的「INTC 大涨」二手稿。EDGAR 无。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **本窗无新公告**：ECE→AURELIUS 出售为 **10/13** 公告（盘前档已记「后续无新硬公告」）；10:00 ET 股权激励上一档已报；ADR −1.3% vs ERIC +9.1% 上一档已报。Yahoo/GNews 本窗持仓关键词 **0** 条新命中。EDGAR 无。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **续，无新事实**：今日盘后约 **16:00 ET** 发稿、**16:30 ET** 电话会（公司 9/24 公告）；共识口径上一档已引。Yahoo 本窗 **0** 条；GNews IBKR 组仍 503。ORTEX「已公布」类稿与公司日程矛盾，**继续不采信**。EDGAR 无。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV / NBIS / NVDA / AMD / DELL** · Huang「无需 backstop」见宏观第 3 条；CNBC 约 12:01/12:19 新云与芯片抛售；Yahoo 约 12:07「BofA 看好 CoreWeave 营收预测」评论与抛售并存；DELL 约 12:27 ET「什么变了/什么没变」评论稿。
6. **【选股】TSM** · 法说会实录/指引续（Yahoo 约 11:58）；CNBC 产能争夺稿上一档已详写；GNews 约 12:00「德州再增设施」等二手标题，未逐一核实。
7. **【选股】MSFT** · Yahoo 约 12:51 ET（窗沿）UBS：Azure/M365 增长预期上调、财报前瞻。
8. **【选股】WMT** · Yahoo 约 12:25–12:36 ET：扩大员工健康福利（免费处方/GLP-1、NICU 带薪假等）公司侧报道。
9. **【选股】NFLX** · Yahoo 约 12:01 ET：Skydance 反弹语境下 Netflix 约 +3% 的评论稿。
10. **【选股】AAPL** · Yahoo 约 12:47 ET「苹果市值触及约 5 万亿美元」类标题（与 NVDA 市值差距收窄的评论）；不报价凭印象核对。
11. **【选股】JPM** · EDGAR 本窗例行票据/事实清单 ×11（见下）。
12. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（11:54 ET 起，67/67）
- **JPM**：424B2 ×4（12:15–12:23 ET 初步定价补充等）、424B3 ×4（12:30–12:32 ET）、FWP ×3（12:19–12:21 ET），结构化票据/事实清单，例行；与上一档 2 份不重复。
- **无持仓公司新申报，无 8-K。**

### 3. 盘中突发提示
- 持仓侧：**SPCX / INTC / NOK / IBKR** 本窗均**无公司新公告、无 8-K**；SPCX 为合并炒作/Blumenthal/Rocket Lab 评论续；IBKR 盘后财报日程不变。
- 选股侧：Huang 称 CRWV 无需 Nvidia backstop，但新云/芯片抛售与信用担忧续；WMT 员工福利稿；MSFT UBS 前瞻（窗沿）。
- 宏观：**IEA 尽快释放逾 2,000 万桶柴油**为本窗主要新硬事实；指数 12:08 ET 口径道约 +0.9%/纳约 −0.3%；国债收益率回落避险。
- 降级说明：MacBook、Mac mini 均离线 → 持仓为 10/10 快照、Finnhub 不可用、关注列表暂不可用（种子 NOK）；GNews 部分查询 503。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch/WebSearch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-15 13:42 ET（01:42 HKT 10/16）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日第四档盘中）
时间窗（美东）：**2026-10-15 12:51 – 约 13:42 ET**（港时 00:51 – 01:42 HKT 10/16；接上一档盘中 `intraday_news_window_et` 终点 12:51 ET）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**、❌ **Mac mini 离线**（ListMachines 约 01:43 HKT connected=false）→ 引擎 `/assistant/v1/positions` 不可达，持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股/关注复用今晚种子（`universe_seed.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：12:51 ET 起申报，**67/67 读取成功**，本窗 **12** 份新申报（**NOK 6-K×1** 于 13:37 ET；**JPM** 例行 424B2×7 / FWP×1 / SCHEDULE 13G/A×3；**无 8-K**；与上一档 11 份无重叠）
- 公开 RSS ✅：CNBC Top 10；Economy 0；Markets 2；Tech 3；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）；Google News（持仓/宏观关键词）；WebFetch 核对 CNBC 盘中直播（约 13:37 ET 更新）、CNBC CRWV CDS 稿（12:52 ET）、CNBC 午盘异动（约 12:46/更新）、CNBC Apple–Meta Muse 稿（约 13:00 ET）、NOK 6-K 正文、Nokia 交易所公告页

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。**关注列表暂不可用**（机器离线；种子保留 NOK）。

### 1. 宏观
1. **指数（续/微调）**：CNBC 盘中直播约 **13:37 ET** 更新口径仍为道指约 **+454 点（+0.9%）**、标普约 **+0.2%**、纳指约 **−0.3%**（与上一档 12:08 口径同向，未报新的权威盘中点位切换）；Yahoo 约 **13:03 ET** 另称道指涨逾 400 点（约 **+0.8%**）、标普近平、纳指约 **−0.4%**（较早段曾跌逾 1% 后收窄）（[CNBC](https://www.cnbc.com/2026/10/14/stock-market-today-live-updates.html)；[Yahoo](https://finance.yahoo.com/markets/live/stock-market-today-dow-sp-500-rise-nasdaq-trims-losses-as-treasury-yields-sink-153611834.html)）。Reuters/GNews 约 13:09：标普/纳指缩减跌幅、医疗与必需消费偏强。资金续轮出科技、NKE/WMT/MRK 等非科技偏强主题上一档已写，本窗不复述涨幅。
2. **CoreWeave 信用压力加深（本窗硬数字）**：CNBC 约 **12:52 ET**：CRWV **5 年 CDS** 一度逾 **1,140 bp**、最新约 **1,088 bp**（周环比约 +33%、同比约 +177%）；2031 年 9.75% 债到期收益率约 **15.78%**；S&P Global 称 ≥1,000 bp 一般视为困境水平；Evercore 称市场对无经营现金流支撑的 AI 债务说「no mas」；同日 NBIS 约 −5%、IREN 约 −8%；ORCL 5 年 CDS 约 288 bp（周环比逾 +12%）（[CNBC](https://www.cnbc.com/2026/10/15/coreweave-credit-default-swaps-hit-distress-levels-as-investors-sour-on-ai-debt.html)）。Huang「无需 Nvidia backstop」上一档已报；本窗 Yahoo 约 13:25 再推 Huang 称 CRWV 财务改善/资本成本下降的评论稿（续）。
3. **午盘异动（CNBC 约 12:46 ET 稿，页面后续更新）**：SMH 当日约 −2%、拟第八连跌；NVDA 约 −2%、AMD/MRVL 跌逾 3%；软件 IGV 约 +1%（CRM 近 +4%、ADBE 逾 +3%、ORCL 约 +2%）；CRWV 约 −2%、NBIS 约 −5%、IREN 近 −8%、DELL 约 −8%；Rocket Lab 约 −11%（Neutron 推迟至 2027，续）；WMT 逾 +2%（德银上调至买入）；FMC 约 −32%（大幅下调指引）（[CNBC](https://www.cnbc.com/2026/10/15/stocks-making-the-biggest-moves-midday-crwv-crm-rklb-kmb.html)）。
4. **国债/轮动**：Yahoo 约 13:03 称 10 年期收益率滑落至约 **5.10%**；Business Insider/GNews 约 13:19「债市急回」标题（不另报未经核对的点位）。PPI 批发价同比 +6.3% 等上一档/早段已报，本窗不复述。
5. **能源/伊朗**：本窗未见霍尔木兹新的官方袭击事件；GNews 有油轮船龄溢价、海湾经济等评论稿，不报新权威油价。IEA 柴油释放上一档已详写，本窗一句「续」。
6. **其他**：Fed press_all 本窗 **0**；CNBC 约 13:36 美司法部诉加州邮寄选票公民资格核查（非市场主线）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **本窗新申报**：EDGAR **6-K** 于 **13:37 ET** 接受（[索引](https://www.sec.gov/Archives/edgar/data/924613/000110465926116141/0001104659-26-116141-index.htm)）。正文为例行 **Managers’ transactions**（Hammarén 收激励股 8,505；Heard 35,110；Mahajan 35,192；Owczarek 45,275；场外、单价 N/A）及 **Changes in own shares**：当日无偿转让公司库存股 **2,142,361** 股用于股权激励计划交割，转让后库存股约 **81,161,716**（[6-K](https://www.sec.gov/Archives/edgar/data/924613/000110465926116141/tm2627676d1_6k.htm)；Nokia 交易所公告页同日 Managers’ transactions / own shares）。**非业务实质变更**；ECE→AURELIUS 仍为 10/13；Yahoo/GNews 本窗持仓关键词无新商业稿。Q3 中期报告预定 **10/22**（公司 09:02 阿姆斯特丹时区公告，早于本窗，仅备忘）。
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续，无公司新公告/无 EDGAR**：Yahoo 约 13:21 Musk 谈「X Shop」/Amazon 限制 Grok agents（非 SPCX 公告）；GNews 约 13:17 Benzinga「$100T / Starlink Mobile」评论稿。合并炒作、Blumenthal/Starshield、Rocket Lab Neutron 推迟上一档已报，本窗不复述。
3. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续，无公司公告**：Yahoo 约 13:36「FormFactor/Teradyne/AMAT/AMD/**Intel** 大跌」板块评论稿（**非 Intel 公告**）；芯片抛售/同业压力续。EDGAR 无。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **续，无新事实**：今日盘后约 **16:00 ET** 发稿、**16:30 ET** 电话会不变。Yahoo/GNews 本窗 **0** 条。EDGAR 无。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV / NBIS / NVDA / AMD / DELL** · CDS/债收益率硬数字见宏观第 2 条；午盘异动见第 3 条；CNBC 约 13:04「新云抛售背后」；Yahoo 约 13:00 Adobe–NVIDIA 代理创作合作稿；芯片 ETF/个股跌幅见午盘稿。
6. **【选股】AAPL / META** · CNBC 约 **13:00/13:29 ET**：Apple 与 Meta 合作，使 Meta **Muse Spark Open**（约 8160 亿参数 MoE 开源权重）可在高端 **Mac Studio**（文称 M5 Ultra、多机 2–4 台）本地运行；Mac Studio 配置示例起价文称至少约 **$10,799**（256GB）（[CNBC](https://www.cnbc.com/2026/10/15/apple-meta-partner-ai.html)）。Yahoo 约 13:40 视频讨论是否重启换机周期。
7. **【选股】TSM** · CNBC 约 12:56「产能激烈争夺」续（上一档已详写法说会）；GNews 约 12:52 亚利桑那二厂建设完成二手标题。
8. **【选股】MSFT** · Yahoo 约 12:56「2.8 万亿参数模型」评论；约 13:07 Morgan Stanley AI 故事新角度；UBS Azure/M365 前瞻上一档窗沿已提。
9. **【选股】WMT** · 德银上调至买入、股约 +2%（午盘稿）；Yahoo 约 13:20「今日为何上涨」评论。
10. **【选股】JPM** · EDGAR 本窗例行 424B2×7 + FWP×1 + SCHEDULE 13G/A×3（见下）。
11. **【关注】NOK** · 见持仓条（6-K）。

#### SEC EDGAR（12:51 ET 起，67/67）
- **NOK**：6-K ×1（13:37 ET）— Managers’ transactions + own shares 激励交割（见上）；**持仓命中**。
- **JPM**：424B2 ×7（13:12–13:39 ET 定价/初步定价补充）、FWP ×1（13:22 ET 事实清单）、SCHEDULE 13G/A ×3（13:39 ET），例行；与上一档无重叠。
- **无 8-K**；除 NOK 外无其他持仓公司新申报。

### 3. 盘中突发提示
- 持仓侧：**NOK** 本窗有 **6-K**（高管激励收股 + 库存股 214 万股交割，例行）；**SPCX / INTC / IBKR** 无公司新公告、无 8-K；IBKR 盘后财报日程不变。
- 选股侧：CRWV CDS 进入文称困境水平（硬数字见上）；Apple–Meta Muse 本地 Mac 合作；芯片/新云午盘续弱、软件相对偏强。
- 宏观：指数午后仍「道强纳弱」；国债收益率回落避险续；IEA 柴油释放上一档已报。
- 降级说明：MacBook、Mac mini 均离线 → 持仓为 10/10 快照、Finnhub 不可用、关注列表暂不可用（种子 NOK）。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch/WebSearch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-15 14:38 ET（02:38 HKT 10/16）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日第五档盘中）
时间窗（美东）：**2026-10-15 13:42 – 约 14:38 ET**（港时 01:42 – 02:38 HKT 10/16；接上一档盘中 `intraday_news_window_et` 终点 13:42 ET）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**、❌ **Mac mini 离线**（ListMachines 约 02:40 HKT connected=false）→ 引擎 `/assistant/v1/positions` 不可达，持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股/关注复用今晚种子（`universe_seed.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：13:42 ET 起申报，**67/67 读取成功**，本窗 **14** 份新申报（**JPM** 例行 424B2×11 / FWP×2；**ETR** Form 3×1；**无 8-K**；与上一档 NOK 6-K 等无重叠）
- 公开 RSS ✅：CNBC Top 13；Economy 0；Markets 2；Tech 3；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）；Google News（持仓/宏观关键词）；WebFetch 核对 CNBC 盘中直播（约 13:57 ET 更新）、ynetnews Intel 爆炸后续、Fool Ericsson 稿、Blockspace Bernstein/CRWV 稿；WebSearch 核对 Intel 伤亡与 IBKR 财报日程

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。**关注列表暂不可用**（机器离线；种子保留 NOK）。

### 1. 宏观
1. **指数（新口径）**：CNBC 盘中直播约 **13:57 ET** 更新：道指约 **+533 点（+1%）**、标普约 **+0.3%**、纳指约 **−0.1%**（较上一档 13:37 口径道 +454/纳 −0.3% 进一步走强/收窄）；资金续轮出 AI 交易、WMT 约 +2%、MRK 近 +2%、NKE 逾 +5%（轮动主题上一档已写）（[CNBC](https://www.cnbc.com/2026/10/14/stock-market-today-live-updates.html)）。Yahoo/IBD 约 13:49「纳指随收益率下挫收窄跌幅、一药企创历史新高」。
2. **芯片 ETF 连跌纪录（本窗硬数字）**：CNBC 直播：**SOXX 连跌第 8 个交易日**，为 2015 年 9 月以来首次 8 连跌（2006 年 5 月曾 9 连跌），期间累计跌逾 **15%**，最新约 −2%；**SMH** 同为 8 连跌、2006 年 5 月以来最长（上一档仅写「拟第八连跌」）。直播另称 Seagate/WDC 与 SK Hynix 续跌、交易员担心**内存过剩**，Musk 在 X 称「China will be making a LOT of RAM in 2028」（[CNBC](https://www.cnbc.com/2026/10/14/stock-market-today-live-updates.html)）。GNews 约 14:19 二手标题称欧洲芯片股领跌、热通胀重燃加息押注（未逐一核实）。
3. **广度/小盘**：CNBC 直播：标普成分股中逾半数站上 200 日均线（9 月底约 40%），WMT、KR、HCA、UHS 首次在一个月内站上；Russell 2000 周三收盘较 8/14 纪录低约 11%、进入调整区间（[CNBC](https://www.cnbc.com/2026/10/14/stock-market-today-live-updates.html)）。
4. **国债/通胀**：Yahoo 约 13:46「热 PPI 后股指分化、科技跌伴随收益率下滑」；XTB 约 14:15「收益率回落、贵金属与股指反弹」（二手）。PPI 同比 +6.3%/环比 +1.3% 早段已报，本窗不复述。
5. **能源/伊朗（续）**：GNews 约 13:45 WSJ「油价涨跌互现、交易员权衡需求与霍尔木兹航运风险」；约 14:22 The National「IEA 供应承诺将超目标、加大释放剩余库存」（IEA 柴油释放上一档已详写，本条为二手续报，不报未核实油价）。本窗未见霍尔木兹新的官方袭击事件。
6. **其他**：Fed press_all 本窗 **0**；CNBC 约 14:26 Warren/Garcia 推动立法要求与 Epstein 有关银行披露记录（非市场主线）；约 14:16 BNY 财报后电话会推动股价由平转涨逾 3%（非股票池）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **Kiryat Gat 工厂爆炸升级为致死事故（本报告首次纳入；事实发生于窗前，本窗 GNews 约 14:33 GuruFocus「致命工厂爆炸、产量影响仍不明」再推）**：据 ynetnews / Israel National News，**两名 Intel 员工遇难**（一名气体技术员 10/14 当日伤重不治；另一名 49 岁员工 10/15 晨在 Soroka 医院去世），第三名 20 多岁员工仍在 ICU 危重；以色列消防救援局初步认定为一个装约 **8 吨三氟化氮（NF₃）** 储罐颈部的**技术故障**（卸货换车时发生），属罕见事件，是否磨损/可否避免仍在调查；警方称暂无刑事或疏忽嫌疑。**Intel 声明**：对两名员工离世深表哀悼，全力配合调查（[ynetnews](https://www.ynetnews.com/article/r1yz700rjfx)；[INN](https://www.israelnationalnews.com/news/434651)）。**对生产的影响未见公司披露**；EDGAR 无 8-K。另 GNews 约 13:44 MarketBeat 机构持仓稿（例行）；芯片抛售见宏观第 2 条。
2. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **续，未提前发布**：公司日程不变，约 **16:00 ET** 发稿、**16:30 ET** 电话会；Investing.com 约 13:47 ET 前瞻稿；前瞻口径（Zacks）EPS 约 $0.66、营收约 $1.83B（[IBKR IR](https://www.interactivebrokers.com/en/general/about/mediaRelations/7-24-26.php)）。Yahoo 本窗 0 条；EDGAR 无。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **续，无新公告**：13:37 ET 6-K（高管激励+库存股交割）上一档已报。同业背景续：Fool 约 **13:57 ET** 称 Ericsson（ERIC）截至 13:12 ET 约 **+8.2%**（Q3 销售 595 亿瑞典克朗、EPS 1.77 克朗均好于预期；CEO 称 RAN 需求持平、零部件成本上升，2027 为「过渡期」）（[Fool](https://www.fool.com/investing/2026/10/15/why-ericsson-stock-soared-today/)；Yahoo 约 14:17 转载）。Yahoo/GNews 本窗 Nokia 关键词 **0** 条；EDGAR 无。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续，无公司新公告/无 EDGAR**：CNBC 约 14:19 ET 特斯拉今晚 Roadster 发布前瞻稿（自 2017 年概念后屡次跳票）、Yahoo 约 13:51 视频「Roadster 不会推动股价」（SPCX 标签；Barclays 称将展示 SpaceX 冷气推进器为上午档已报）；Fool 约 14:17「Rocket Lab 盘中一度跌 16%」（同业，Neutron 推迟续）。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV / NBIS / NVDA** · CNBC 直播约 13:57 ET 称 **CRWV 当日转涨约 3%**（扭转前日 −15.5% 后的跌势；与上一档午盘稿约 −2% 口径不同，以最新为准）；Blockspace 约 13:52：**Bernstein 维持 CRWV「跑输大盘」、目标价 $74**，指 2032 年 9.625% 票据收益率约 14.8%，二季度经营现金流 6.79 亿 vs 调整后资本开支 94 亿（[Blockspace](https://blockspace.media/insight/coreweave-bond-yields-underperform-target/)）；TheStreet 约 13:47「NBIS 跌破 $200」；Barron's 约 14:12「NVDA 难逃 AI 抛售」；Yahoo 约 14:08「CoreWeave 如何成为 AI 交易最新恐慌点」。
6. **【选股】AMD / MU / SNDK** · Yahoo 约 14:19「Anthropic 让 AI 股担忧更糟」（Anthropic 营收上一档/早段已报，本条为评论）；AMD 约 14:10 AI 基础设施液冷扩展评论稿。
7. **【选股】TSM** · GNews 约 13:58 Business Journals「TSMC 考察德州作为第二个美国晶圆厂选址」（二手标题，未见公司公告）。
8. **【选股】TSLA** · 今晚 Roadster 发布（CNBC 约 14:19）；Yahoo 约 14:00 视频合辑。
9. **【选股】GOOGL / AMZN** · Barron's 约 13:48「J.P. Morgan 称 Alphabet 可涨 22%」（分析师观点，非公司公告）。
10. **【选股】AAPL / META** · Muse Spark Open 本地 Mac 合作上一档已报（CNBC RSS 13:52 再推）；TheStreet 约 14:33 Meta 青少年时限漏洞评论。
11. **【选股】LLY / UNH / JNJ** · Yahoo 约 13:54 医疗板块午后走强；约 14:13 LLY IBD 一年免激素控制数据稿。
12. **【选股】CAT / BE** · 24/7 Wall St. 约 13:47「AI 电力交易退潮：Bloom Energy 约 −4%、Caterpillar 约 −3%」。
13. **【选股】WMT / COST** · IBD 约 13:45「收益率暴跌、AI 资金出逃下折扣零售股走强」。
14. **【选股】JPM / ETR** · EDGAR 例行（见下）。
15. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（13:42 ET 起，67/67）
- **JPM**：424B2 ×11（13:50–14:32 ET 定价/初步定价补充）、FWP ×2（13:47 / 14:00 ET 事实清单），例行结构性票据；与上一档无重叠。
- **ETR**：Form 3 ×1（14:12 ET，内部人初始持股声明），例行。
- **无 8-K**；**无持仓公司新申报**（NOK 13:37 ET 6-K 为上一档已报，已过滤）。

### 3. 盘中突发提示
- 持仓侧：**INTC** Kiryat Gat 爆炸已致 **2 名员工死亡**、1 人危重，初判 NF₃ 储罐技术故障，Intel 发哀悼并配合调查，**产量影响未披露**（本报告首次纳入）；**IBKR** 未提前发布，16:00 ET 发稿/16:30 电话会不变；**NOK / SPCX** 无公司新公告、无 8-K。
- 选股侧：SOXX/SMH 8 连跌（2006/2015 以来纪录级）、内存过剩担忧；CRWV 盘中转涨约 3%，Bernstein 维持跑输/$74；AI 电力链（BE/CAT）走弱。
- 宏观：道指约 +1%、纳指跌幅收窄至约 −0.1%（13:57 ET）；收益率回落续；油价/IEA 为二手续报。
- 降级说明：MacBook、Mac mini 均离线 → 持仓为 10/10 快照、Finnhub 不可用、关注列表暂不可用（种子 NOK）。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch/WebSearch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-15 15:35 ET（03:35 HKT 10/16）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日第六档盘中，收盘前约 25 分钟）
时间窗（美东）：**2026-10-15 14:38 – 约 15:35 ET**（港时 02:38 – 03:35 HKT 10/16；接上一档盘中 `intraday_news_window_et` 终点 14:38 ET）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**、❌ **Mac mini 离线**（ListMachines 约 03:37 HKT connected=false；MacBook Shell 再试一次报「未连接」）→ 引擎 `/assistant/v1/positions` 不可达，持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股/关注复用今晚种子（`universe_seed.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：14:38 ET 起申报，**67/67 读取成功**，本窗 **6** 份新申报（**CAT 8-K**（5.02/8.01/9.01，高管变动）×1；**JPM** 例行 424B2×4；**LLY** Form 144×1；与上一档 JPM/ETR 申报无重叠）
- 公开 RSS ✅：CNBC Top 5；Economy 0；Markets 1；Tech 2；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股 37 只）；Google News（持仓/宏观关键词）；WebFetch 核对 CNBC 盘中直播（**15:29 ET** 更新）、CNBC 全球科技抛售稿与 neocloud 稿、Simply Wall St Intel 稿、CAT 8-K 原文；WebSearch 核对 Intel 遇难者身份、Barclays 合并稿时间、IBKR 财报日程

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。**关注列表暂不可用**（机器离线；种子保留 NOK）。

### 1. 宏观
1. **指数（尾盘新口径）**：CNBC 盘中直播 **15:29 ET** 更新：道指约 **+533 点（+1%）**、**纳指转涨约 +0.1%**、标普约 **+0.4%**（上一档 13:57 口径纳指约 −0.1%、标普约 +0.3%）；资金续轮出 AI 交易，WMT 近 +2%、NKE 逾 +5%（上一档已写）（[CNBC](https://www.cnbc.com/2026/10/14/stock-market-today-live-updates.html)）。IBD 约 14:52 ET 直播标题「道指涨 450 点、**收益率大跌**、LLY 走高」（Yahoo 转载，正文未展开，具体收益率数值本报告不报）。
2. **全球 AI/芯片抛售（新硬数字）**：CNBC 约 **15:07 ET** 更新稿：全球市值最大的 **20 只 AI/半导体股本周合计蒸发逾 1 万亿美元**；美股盘中 **NVDA 约 −2%、AMD 逾 −2%、INTC 约 −4%、DELL 约 −9%**，MU 午后小幅下跌；归因于借贷成本上升压制 AI 资本开支、2029 年起内存或过剩、长鑫存储（CXMT）架构突破、Broadcom/Intel CEO 周一警告融资成为 AI 扩张逆风；Yorkville 的 Dan Ives 称「利率是融资问题、不是需求问题」（[CNBC](https://www.cnbc.com/2026/10/15/sk-hynix-samsung-softbank-stocks-asia-tech-rout-ai-funding-worries.html)）。SOXX/SMH 8 连跌上一档已写（直播仍称 SOXX 约 −2%），本窗续。
3. **Neocloud 回稳（新进展）**：同一 CNBC 稿称 **CRWV 午后转涨近 5%**、NBIS 小幅下跌、IREN 约 −3%；回升与 **NVIDIA CEO 黄仁勋**在斯德哥尔摩对 Bloomberg 表示「不认为需要为 CoreWeave 兜底」「其资本成本实际在下降」有关；直播另记 CRWV **14:53 ET 约 +3.5%**（早盘一度 −9.5%），引 Deutsche Bank 周三「错杀/买入机会」观点。CNBC Markets 约 15:12 ET 专稿：CRWV **2032 年债收益率升至约 15.77%**、5 年期 CDS 约 **1,140 基点**（稿件早盘口径），Gartner 预测 2030 年前逾 80% neocloud 将无法独立经营（[CNBC](https://www.cnbc.com/2026/10/15/whats-behind-the-sell-off-in-ai-neocloud-stocks-like-coreweave-and-nebius-.html)）。
4. **国债/通胀**：PPI 同比 +6.3%/环比 +1.3% 早段已报；GNews 约 14:45 Forbes「CPI 加速提高进一步加息可能」（评论）。CNBC 直播引述：美债收益率约 **5%**、为本世纪初以来最高（MAI Capital 观点）。Fed press_all 本窗 **0**。
5. **能源/伊朗（续）**：本窗 GNews 仅地方油价/汽油价格稿（AAA Texas 称原油「接近每桶 100 美元」），**未见霍尔木兹新官方事件**；早盘 Brent/WTI 口径上一档前已写，不报未核实尾盘油价。
6. **其他**：CNBC 直播 Baird 上调 BAC 至跑赢（目标 $62，非股票池）；约 15:26 ET 美司法部起诉加州邮寄选票公民身份核查（政治，非市场主线）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续（Kiryat Gat 爆炸 + 芯片抛售）**：ynetnews 更新确认两名遇难者身份为 **Yakir Kosashvili（35 岁）** 与 **Ilya Chechulin（49 岁，Be'er Sheva 居民）**；第三名 20 多岁员工仍插管镇静、情况严重（Times of Israel 引 Soroka 医院）；初判 NF₃ 储罐颈部技术故障、暂无刑事/疏忽嫌疑、Intel 哀悼并配合调查均为上一档已报（[ynetnews](https://www.ynetnews.com/article/r1yz700rjfx)；[ToI](https://www.timesofisrael.com/liveblog_entry/second-worker-dies-of-wounds-sustained-in-intel-plant-blast-in-southern-israel/)）。**产量影响仍未见公司披露**（GNews 约 15:09 TradingView 转 GuruFocus「致命爆炸后跌 4.25%、产量影响不明」为 12:52 ET 口径再推）。股价口径：CNBC 约 15:07 ET 称 Intel 约 **−4%**；Simply Wall St 约 15:18 ET 称单日约 −4.56%、7 日约 −8.37%（归因芯片板块、CXMT 进展与利率）（[Yahoo/SWS](https://finance.yahoo.com/markets/stocks/articles/intel-intc-stock-dropped-driving-191808161.html)）；GNews 约 15:02 FXLeaders「自 $90 支撑反弹」、约 14:53 Benzinga 技术信号稿（二手，口径不一，以 CNBC 为准）。Terafab-台积电报道早段已报。EDGAR **无** 8-K。
2. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **续，截至本窗未提前发布**：公司日程仍为约 **16:00 ET** 发稿、**16:30 ET** 电话会（[IBKR IR](https://www.interactivebrokers.com/en/general/about/mediaRelations/7-24-26.php)）；MarketBeat 共识 EPS 约 **$0.668**、营收约 **$18.6 亿**（Zacks 口径 $0.66 / $18.3 亿）。WebSearch 出现一则 ORTEX 自动稿称「已发布、股价跌 3.8%」，与公司日程及时间戳矛盾，**未采信**。Yahoo 本窗 0 条；EDGAR 无。**财报将在本报告之后发布，留待盘后档。**
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **续，无新公告**：Yahoo 本窗 0 条；GNews「NOK」命中仅为挪威克朗计价的 Aker BP 目标价稿（与 Nokia 无关）；Ericsson Q3 好于预期上一档已报。EDGAR 无。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续，无公司新公告/无 EDGAR**：IBD 约 **14:57 ET**「Musk 或在未来几周宣布特斯拉-SpaceX 合并：分析师」——为 **Barclays（Dan Levy）10/14 研报**再推（12/6 前股东大会前宣布情景、SpaceX 全股票收购特斯拉为最可能结构，10:02 ET 档已详写），**分析师情景，非公司公告**；CNBC 约 15:29 ET 特斯拉今晚 Roadster 发布稿再推。

#### 选股 / 关注命中（摘要）
5. **【选股】NVDA / AMD / DELL / MU** · 见宏观第 2 条（CNBC：NVDA 约 −2%、AMD 逾 −2%、DELL 约 −9%、MU 小跌）；Yahoo 约 15:13 Cadence 与 NVIDIA 等合作 AI 芯片设计流程（合作稿）。
6. **【选股】CRWV / NBIS** · 见宏观第 3 条（CRWV 午后近 +5%、黄仁勋称无需兜底；NBIS 小跌）；Yahoo 约 15:16 Moby「Anthropic 寻求 2 万亿美元 IPO、增速放缓」（二手，Anthropic Q3 营收 $168 亿/+45% 早段已报）。
7. **【选股】TSM** · IBD 约 14:59「台积电 Q3 超预期并上调指引、但股价下跌」、约 14:57「芯片股因 AI 投资担忧下挫」（财报早段已报）；CNBC 称台积电台股收跌 1.81%。
8. **【选股】TSLA** · 今晚 Roadster 发布（CNBC 15:29 再推）；Fool 约 15:25「Cybercab 无人出租车奥斯汀车队一个月增至 300 余辆、下一站达拉斯」（评论稿）；合并情景见 SPCX 条。
9. **【选股】CAT** · **EDGAR 8-K（15:31 ET，Item 5.02/8.01/9.01）**：Resource Industries 集团总裁 **Denise Johnson** 将于 2027-02-01 退休，**Derrick York**（现 Solar Turbines 总裁、高级副总裁）自 **2026-11-01** 接任，Johnson 届时转任顾问（[8-K](https://www.sec.gov/Archives/edgar/data/18230/000110465926116198/0001104659-26-116198-index.htm)）——高管交接，非财务事项。
10. **【选股】LLY / UNH** · IBD 直播标题「LLY 走高」（约 14:52）；EDGAR LLY Form 144（14:44 ET，内部人拟售股通知，例行）。
11. **【选股】ASML / MU** · Fool 约 14:40「ASML 给 Micron 投资者带来好消息」（供应紧张评论稿）。
12. **【选股】JPM** · EDGAR 例行（见下）。
13. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（14:38 ET 起，67/67）
- **CAT**：**8-K ×1**（15:31 ET，Item 5.02/8.01/9.01，Resource Industries 集团总裁交接，见上）——本窗唯一非例行申报。
- **JPM**：424B2 ×4（14:52–15:14 ET 定价/初步定价补充），例行结构性票据；与上一档无重叠。
- **LLY**：Form 144 ×1（14:44 ET），例行。
- **无持仓公司新申报**（INTC/IBKR/NOK/SPCX 均无）。

### 3. 盘中突发提示
- 持仓侧：**INTC** 爆炸遇难者身份公布（35 岁、49 岁两名员工），第三人仍危重，**产量影响仍未披露**；盘中约 −4%（CNBC 15:07），叠加全球 AI/芯片抛售；**IBKR** 截至 15:35 ET 未提前发布，约 16:00 ET 发稿/16:30 电话会；**NOK / SPCX** 无公司新公告、无 8-K（SPCX 为 Barclays 合并情景再推）。
- 选股侧：全球前 20 大 AI/芯片股本周蒸发逾 1 万亿美元；DELL 约 −9%；CRWV 午后近 +5%（黄仁勋称无需兜底）；**CAT 8-K** 高管交接。
- 宏观：道指约 +1%、纳指尾盘转涨约 +0.1%、标普约 +0.4%（CNBC 15:29 ET）；收益率回落（IBD 标题）；Fed 本窗无新稿；霍尔木兹无新官方事件。
- 降级说明：MacBook、Mac mini 均离线 → 持仓为 10/10 快照、Finnhub 不可用、关注列表暂不可用（种子 NOK）。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch/WebSearch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。
