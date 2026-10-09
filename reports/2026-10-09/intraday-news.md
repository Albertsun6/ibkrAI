# 盘中新闻 · 2026-10-09


## 盘中 · 2026-10-09 15:43 ET（03:43 HKT）· 定时 · 盘中新闻

窗口：接上一档盘中新闻结束 **14:38 ET**（`intraday_news`=2026-10-09T18:38:00Z，提交 c351099 / state 7926994，状态 ok）→ 本段约 **15:43 ET**（03:43 HKT）。只收本窗新事实，已与本文件既有 14:38 / 13:46 / 12:56 / 11:58 / 11:12 段及盘前新闻去重。

数据源状态：
- MacBook ✅ 在线；`GET /assistant/v1/positions`（HMAC `/tmp/asst_get.py`）**实时成功**（拉取约 2026-10-09T19:44Z；持仓行 `updated_at`≈16:54:52Z，数量未变：IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1）
- 股票池：持仓 4 + 选股 64 + 关注 1（NOK）= 去重 **67**（选股 `main` `stock_picks.json:stocks`；关注 `watchlist_panel.json` 空 + `stock_picks.json:watchlist`=NOK）
- Finnhub ✅（MacBook 钥匙串，前台）：general / merger + company-news × 67，**calls=69，HTTP 200=69，429=0，errors=0**
- SEC EDGAR ✅（盒子）：**67/67**，本窗命中 8（JPM 424B2 ×7；OKLO Form 144 ×1）
- 补充源：Yahoo 个股 RSS、Google News（持仓）、CNBC RSS、Fed 新闻稿（本窗 0）

### 宏观
1. **报道称特朗普与普京达成协议，向美国及全球市场供应俄罗斯柴油**（CNBC 约 15:40 ET）· [CNBC](https://www.cnbc.com/2026/10/09/trump-putin-russian-diesel-us-global-markets.html)
2. **道指盘中涨约 500 点**，华尔街试图以高点收住波动周（CNBC/Yahoo 直播稿，约 14:57–15:26 ET；14:38 段为约 400 点，本窗上修）· [CNBC](https://www.cnbc.com/2026/10/08/stock-market-today-live-updates.html)
3. **垃圾债「亮黄灯」**，提示需关注的预警信号（CNBC 约 15:43 ET）· [CNBC](https://www.cnbc.com/2026/10/09/junk-bonds-are-flashing-yellow-watch-these-warning-signs.html)
4. 存储芯片股陷入「萎靡」，Jay Woods 称或是买入机会（CNBC 约 15:33 ET）；另有 Micron / Nvidia「两笔大额交易」解读（CNBC 约 14:50 ET，Finnhub general 同链）· [CNBC 存储](https://www.cnbc.com/2026/10/09/jay.html) · [CNBC 大额交易](https://www.cnbc.com/2026/10/09/two-massive-trades-just-happened-in-micron-and-nvidia-what-they-could-mean-for-chips.html)
5. 美国消费债务警示、Lisa Cook 调查委员会解读稿本窗再推（CNBC 约 15:18–15:19 ET）；事实主体已在 11:12 / 12:56 段，不重复展开。

### 公司
#### 持仓
1. <span style="color:red">**【持仓】SPCX**</span>（1 股）
   - **Musk：Starlink Mobile V2 带宽约为现有 100 倍**，抬高对 Verizon / AT&T 的竞争叙事（TIKR 约 14:42 ET）· [TIKR](https://www.tikr.com/blog/musk-starlink-mobile-v2-brings-100-times-the-bandwidth-raising-the-stakes-for-verizon-and-att)
   - AST SpaceMobile（ASTS）因 SpaceX **800 MHz 频谱交易**大跌约 13%–16% 的跟进稿（Stocktwits/TradingKey 约 15:05–15:16 ET；午间已有 ASTS 承压，本窗为盘中续跌量化）· [Stocktwits](https://stocktwits.com/news-articles/markets/equity/asts-slides-13-on-space-x-800-m-hz-deal-but-ceo-says-carriers-already-hold-1-000-m-hz-for-its-satellites/cZDaUaSRBnL)
   - Fool「SpaceX 秘密武器」评论（约 14:56–15:11 ET）；BeInCrypto：Musk 对垒安巴尼约 100 亿美元 Starlink 竞品叙事（约 14:55 ET）；「近 8% 上涨助 Musk 重回万亿身家」类稿（约 14:54 ET，评论）。
   - T-Mobile 撤下 Starlink 字样、Roth 频谱价值等主链见 14:38 段，不重复。EDGAR 本窗无 SPCX 新申报。
2. <span style="color:red">**【持仓】INTC**</span>（401 股）
   - Super Micro 任命前英特尔老将进董事会的稿件再推（GuruFocus/GNews 约 15:30 ET）；事实已在 14:38 段，本窗视为同链重推。无公司公告；EDGAR 无新申报。Yahoo 个股 RSS 本窗 0。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；11,010 股）
   - Kalkine：诺基亚因 AI 网络热度被讨论（GNews 约 14:48 ET，评论稿）。无公告；EDGAR 无新申报。
4. <span style="color:red">**【持仓】IBKR**</span>（3.5761 股）· 本窗无稿；EDGAR 无新申报。

#### 选股 / 关注（摘要）
5. **【选股】NVDA / MU** · CNBC：周五半导体空头延续、Micron 与 Nvidia「两笔大额交易」解读（约 14:50 ET）；Finnhub general 同链。
6. **【选股】AMD** · CEO 苏姿丰向投资者分享供应相关消息（TheStreet 约 15:13 ET）· [TheStreet](https://www.thestreet.com/investing/stocks/amd-ceo-su-shares-important-supply-news-with-stock-market-investors)
7. **【选股】AAPL** · 报道称苹果曾考虑用 AI 替换约 5,000 名 AppleCare 员工，并可能继续裁员（TIKR 约 15:28 ET）· [TIKR](https://www.tikr.com/blog/apple-weighed-replacing-5000-applecare-employees-with-ai-and-more-cuts-are-coming)
8. **【选股】MSFT / AMZN / CRWV** · 微软反对 H-1B 限制、Bezos 关注 Blue Origin IPO 视频续更（Yahoo 约 15:13 ET，H-1B 主链已在 14:38）；Fool：CoreWeave 积压巨大但需警惕风险（约 15:35 ET）；大盘股科技助推美股指数（Yahoo 约 15:41 ET）。
9. **【选股】TSLA** · 欧洲弃用「Full Self-Driving」品牌名（监管压力）稿件再推（CNBC 约 15:21 ET；更早时段已见）；中国零售下滑/上海出口跳升评论（Benzinga 约 14:45 ET）。
10. **【选股】JPM** · EDGAR 7×424B2 例行定价补充（约 14:47–15:29 ET）；Yahoo 直播提大行财报在即。
11. **【选股】OKLO** · EDGAR Form 144（约 15:14 ET，例行减持预告类）。
12. Finnhub company-news 窗内多条为 ChartMill「道指涨跌榜」模板稿（NVDA/MSFT/AAPL/V/JNJ/UNH/MRK/AMZN/CVX/LITE），无独立事实，不展开。

### SEC EDGAR（14:38 ET 起，67/67）
- **JPM** 424B2 ×7（pricing / preliminary pricing supplement，例行）
- **OKLO** Form 144 ×1（约 15:14 ET）
- 其余标的（含 SPCX、INTC、NOK、IBKR）本窗无新申报；无 8-K / 6-K 非例行命中

### 盘中突发提示
- **持仓新事实**：SPCX — Starlink Mobile V2「约 100 倍带宽」表述；ASTS 对 800 MHz 交易续跌量化。INTC 为同链重推。NOK 仅评论。IBKR 无稿。
- **重大宏观**：特朗普—普京俄罗斯柴油供应协议报道；道指约 +500；垃圾债「亮黄灯」。
- **短推**：建议短推。
- 近期日程（承接盘前）：**JNJ 10/13**、**CPI 10/14**、**TSM 10/15**、**FOMC 10/28**、**INTC 10/29**。

---

## 盘中 · 2026-10-09 14:38 ET（02:38 HKT）· 定时 · 盘中新闻

窗口：接上一档盘中新闻结束 **13:46 ET**（`intraday_news`=2026-10-09T17:46:00Z，提交 b4ac6ed，状态 ok）→ 本段约 **14:38 ET**（02:38 HKT）。只收本窗新事实，已与本文件既有 13:46 / 12:56 / 11:58 / 11:12 段及盘前新闻去重。

数据源状态：
- MacBook ✅ 在线（本档中途短暂不可达一次，重试成功）；`GET /assistant/v1/positions`（HMAC `/tmp/asst_get.py`）**实时成功**（拉取约 2026-10-09T18:39Z；持仓行 `updated_at`≈16:54:52Z，数量未变）
- 股票池：持仓 4 + 选股 64 + 关注 1（NOK）= 去重 **67**（选股/关注名单沿用 13:46 档同源快照，本档未变动）
- Finnhub ✅（MacBook 钥匙串，前台）：general / merger + company-news × 67，**calls=69，HTTP 200=69，errors=0**
- SEC EDGAR ✅（盒子）：**67/67**，本窗命中 5（均为 JPM 424B2 例行，约 14:08–14:36 ET）
- 补充源：Yahoo 个股 RSS、Google News（持仓）、CNBC RSS、Fed 新闻稿（本窗 0）

### 宏观
1. **霍尔木兹海峡油轮遇袭次数升至战时高位**，报道称伊朗试图阻断石油出口（CNBC 约 14:02 ET）· [CNBC](https://www.cnbc.com/2026/10/09/iran-war-strait-hormuz-tanker-attack-oil.html)
2. 道指盘中涨约 400 点，能源股创新高（CNBC/Yahoo 直播稿，约 13:49–14:34 ET）· [CNBC](https://www.cnbc.com/2026/10/08/stock-market-today-live-updates.html)
3. 下周大行财报开启财报季前瞻（CNBC 约 14:15 ET）· [CNBC](https://www.cnbc.com/2026/10/09/earnings-season-kicks-into-high-gear-as-big-banks-report-next-week.html)
4. Lisa Cook 调查委员会解读稿（CNBC/Finnhub 约 13:56–14:20 ET；事实主体已在 11:12 段）。

### 公司
#### 持仓
1. <span style="color:red">**【持仓】SPCX**</span>（1 股）
   - **T-Mobile 官网 T-Satellite 页面撤下 Starlink 字样**，双方合作出现变数（TheStreet 约 14:17 ET）· [TheStreet](https://www.thestreet.com/retail/t-mobile-removes-starlink-from-t-satellite-website)
   - Roth Capital：SpaceX 约 80 亿美元频谱交易可能抬升低频频谱价值，ATEX、NN、GOGO 走高（约 14:10 ET）· [Stocktwits](https://stocktwits.com/news-articles/markets/equity/atex-nn-gogo-stocks-can-be-winners-of-spacex-deal-says-roth/cZD6UasRBnL)
   - 欧洲电信股（德国电信）受卫星直连威胁的评论（约 14:16 ET）；Benzinga 分析师担心美国运营商定价与留存（约 13:56 ET）；Verizon「2002 年来最差单日」为同链续更（CNBC 约 14:32 ET），不重复展开。
   - EDGAR 本窗无 SPCX 新申报。
2. <span style="color:red">**【持仓】INTC**</span>（401 股）
   - GuruFocus：英特尔与 Applied Materials 合作瞄准 AI 瓶颈，英特尔股价约跌 1%（约 14:00 ET，评论稿）；Super Micro 任命 35 年英特尔老将进董事会（约 14:11 ET）。无公司公告；EDGAR 无新申报。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；11,010 股）· 本窗无稿；EDGAR 无新申报。
4. <span style="color:red">**【持仓】IBKR**</span>（3.5761 股）· 本窗无稿；EDGAR 无新申报。

#### 选股 / 关注（摘要）
5. **【选股】CEG / GOOGL / AMZN** · Constellation 因 Google 支持 20 年核电扩张合约上涨约 10%（Yahoo 约 14:08 ET；盘前已有相关事实，本窗为跟进）。
6. **【选股】NVDA / META** · 英伟达支持的 Firmus 曾寻求约 300 亿美元估值、营收约 5100 万美元（Benzinga 约 14:20 ET）；其余为 AI 估值评论。
7. **【选股】AAPL / NVDA / TSLA** · Securitize 在 Solana 上推出代币化股票的评论稿（约 14:00 ET）；AAPL iPhone 18 Pro 砍单为续更。
8. **【选股】MSFT** · 微软反对 H-1B 限制（Yahoo 视频约 13:55 ET）。
9. **【选股】JPM** · EDGAR 5×424B2 例行定价补充。

### SEC EDGAR（13:46 ET 起，67/67）
- **JPM** 424B2 ×5（pricing / preliminary pricing supplement，例行）
- 其余标的（含 SPCX、INTC、NOK、IBKR）本窗无新申报；无 8-K / 6-K 非例行命中

### 盘中突发提示
- **持仓新事实**：SPCX — T-Mobile 官网撤下 Starlink 字样；Roth 称低频频谱价值或被抬升。INTC 仅评论稿。NOK/IBKR 无新稿。
- **重大宏观**：霍尔木兹海峡油轮遇袭升至战时高位（油价、能源相关）。
- **短推**：建议短推。
- 近期日程（承接盘前）：**JNJ 10/13**、**CPI 10/14**、**TSM 10/15**、**FOMC 10/28**、**INTC 10/29**。

---

## 盘中 · 2026-10-09 13:46 ET（01:46 HKT）· 定时 · 盘中新闻

窗口：接上一档盘中新闻结束 **12:56 ET**（`intraday_news`=2026-10-09T16:56:00Z，提交 fce998d，状态 ok）→ 本段约 **13:46 ET**（01:46 HKT）。只收本窗新事实，已与本文件既有 12:56 / 11:58 / 11:12 段及盘前新闻去重。

数据源状态：
- MacBook ✅ 在线；合天引擎 `healthz`：`connected=true`、`account_ready=true`、`mode=live`（8787）；`GET /assistant/v1/positions`（HMAC `/tmp/asst_get.py`）**实时成功**（拉取约 2026-10-09T17:47Z；持仓行 `updated_at` 仍≈2026-10-09T16:54:52Z，数量未变）
- Mac mini ✅ 在线；本档持仓以 MacBook 为准（未依赖 mini）
- Finnhub ✅（MacBook 钥匙串，前台）：`news?category=general` / `merger` + `company-news` × 67，**calls=69，HTTP 200=69，429=0，errors=0**。本窗 general 命中 1（Tesla 欧洲更名）；个股窗内 company-news **0**
- SEC EDGAR ✅（盒子，submissions JSON，UA `ibkrAI research`）：**67/67**，本窗命中 5（均为 JPM 424B2 例行，约 13:01–13:29 ET）
- 公开 RSS ✅：CNBC Top / Economy / Markets / Tech；Fed press_all（本窗 0 条）
- 补充 ✅：Yahoo Finance RSS（持仓/重点选股）+ Google News RSS（SpaceX/NOK/INTC/IBKR）
- 失败 / 降级：无。状态记 **ok**

股票池（去重 **67**）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook 引擎 `GET /assistant/v1/positions` | 成功（实时） | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 成功（无期权行） | — |
| 选股 | GitHub `main` `restart/engine/config/stock_picks.json` → `stocks` | 成功（**64**） | 见 universe |
| 关注·面板 | `watchlist_panel.json`（main 空） | 成功（空） | — |
| 关注·峰哥 | `stock_picks.json` → `watchlist` | 成功 | NOK |

持仓相对上一档：**数量未变**（IBKR 3.5761 / INTC 401 / NOK 11,010 / SPCX 1）。

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，**不写买卖建议**。

---

### 宏观

1. **飓风 Isaias**：CNBC 称扰动墨西哥湾美国油气生产并威胁炼厂（约 13:12 ET）· [CNBC](https://www.cnbc.com/2026/10/09/hurricane-isaias-gulf-mexico-oil-refinery.html)
2. **盘面续更**：股指走高、科技股自抛售后反弹直播更新（CNBC 约 13:34 ET）；午盘大涨跌名单含 T-Mobile、Verizon、AT&T、Crown Castle、Teva 等（约 13:16 ET）· [CNBC 直播](https://www.cnbc.com/2026/10/08/stock-market-today-live-updates.html) · [午盘异动](https://www.cnbc.com/2026/10/09/stocks-making-the-biggest-moves-midday-tmus-vz-t-cci-teva.html)
3. **银行股**：华尔街视财报前银行股下挫为买入机会类稿（CNBC Markets 约 13:32 ET）· [CNBC](https://www.cnbc.com/2026/10/09/bank-stocks-selloff-q3-earnings.html)
4. Verizon「约 2002 年来最差单日 / SpaceX 美国网络」RSS 本窗再次出现时间戳（约 13:18 ET）· **同链重推**，事实主体已在 12:56 段，本窗不重复展开 · [CNBC](https://www.cnbc.com/2026/10/09/verizon-att-tmobile-stocks-spacex-network.html)
5. Fed press 本窗无新稿。

### 公司

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（1 股）
   - **新角度**：MoffettNathanson 称 SpaceX 低频频谱交易**不足以挑战三大运营商**（Yahoo 约 13:30 ET）· [Yahoo](https://finance.yahoo.com/technology/articles/spacex-apos-low-band-spectrum-173024231.html)
   - Blue Origin 未来 IPO 前景与 SpaceX 对比讨论视频（Yahoo 约 13:41 ET）· [Yahoo 视频](https://finance.yahoo.com/video/jeff-bezos-said-a-blue-origin-ipo-is-on-the-horizon-what-could-that-mean-for-spacex-174109.html)
   - 频谱交易冲击电信股续报（Quartz/CBS 约 13:00–13:22 ET）；T-Mobile 股价承压评论（Fool 约 13:41 ET）；AST SpaceMobile 在 SpaceX/FCC 相关消息后大跌类稿（GNews 约 13:01 ET）
   - 白宫向马斯克等科技高管颁发国家勋章相关视频（约 13:45 ET，软性）
   - Finnhub company-news 本窗 **0**；EDGAR 无新申报。Verizon 最差单日主链见上「同链重推」。
2. <span style="color:red">**【持仓】INTC**</span>（401 股）
   - 评论稿：仍为「翻身赌」、2026 年已大涨约 200%、华尔街多持有评级类（247/AOL 约 13:00 ET）；另有机构增持 18,788 股类披露稿（MarketBeat 约 13:45 ET）· 非公司公告
   - Finnhub company-news 本窗 0；EDGAR 无新申报。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；11,010 股）
   - Yahoo / GNews / Finnhub 本窗无公司新闻；EDGAR 无新申报。
4. <span style="color:red">**【持仓】IBKR**</span>（3.5761 股）
   - GNews 仅有欧市成交量偏低价格快讯（约 13:10 ET，非公告）；Finnhub/Yahoo 无稿；EDGAR 无新申报。

#### 选股 / 关注（摘要）
5. **【选股】TSLA** · 欧洲监管压力下弃用「Full Self-Driving」品牌名（CNBC/Finnhub general 约 13:12 ET）· [CNBC](https://www.cnbc.com/2026/10/09/tesla-full-self-driving-europe-regulator.html)
6. **【选股】AAPL** · iPhone 18 Pro 零部件订单削减、需求偏软类跟进（Yahoo 约 13:29 ET）。
7. **【选股】AMAT** · Cramer 对三只设备股排序；「AI 预期已计价」类评论（约 13:06–13:21 ET）。
8. **【选股】NVDA / AMD / MSFT / GOOGL / DELL / AMZN** · 多为 AI/对比/勋章典礼聚合稿；无本窗 EDGAR 实质事件。
9. **【选股】JPM** · 银行股财报前瞻评论；EDGAR 本窗再录 **5×424B2** 定价补充（例行，约 13:01–13:29 ET）。
10. **【选股】XOM** · 飓风 Isaias 墨西哥湾油气/炼厂扰动为宏观侧关联（见上）；Yahoo 个股 RSS 本窗无独立公司公告。

### SEC EDGAR（12:56 ET 起，67/67）
- **JPM** 424B2 ×5（pricing / preliminary pricing supplement，例行，约 13:01–13:29 ET）
- 其余标的（含 SPCX、INTC、NOK、IBKR）本窗无新申报
- 无 8-K / 6-K / 10-K 类非例行命中

### 盘中突发提示

- **持仓新事实**：SPCX — MoffettNathanson 称低频频谱交易不足以挑战三大运营商；Blue Origin IPO 前景对比；电信股/ASTS 续压。INTC 仅评论/持股披露。NOK/IBKR 无实质新稿。
- **重大宏观**：飓风 Isaias 扰动墨西哥湾油气与炼厂；盘面科技反弹与银行股财报前下挫叙事。
- **短推**：建议短推（持仓 SPCX 新分析师结论 + 飓风宏观新主线；Verizon 最差单日同链不重复主推）。
- 下一档：按例程继续盘中轮询；收盘后区间日报按最新持仓重算。
- 近期日程（承接）：**JNJ 10/13**、**CPI 10/14**、**TSM 10/15**、**INTC 10/29**、**FOMC 10/28**。

---

## 盘中 · 2026-10-09 12:56 ET（00:56 HKT）· 定时 · 盘中新闻

窗口：接上一档盘中新闻结束 **11:58 ET**（`intraday_news`=2026-10-09T15:58:00Z，提交 09164bb，状态 ok_degraded）→ 本段约 **12:56 ET**（00:56 HKT）。只收本窗新事实，已与 `reports/2026-10-09/premarket-news.md` 及本文件既有 11:58 / 11:12 段去重。

数据源状态：
- MacBook ✅ 在线；合天引擎 `healthz`：`connected=true`、`account_ready=true`、`mode=live`（8787）；IB Gateway **4001 在听**；`GET /assistant/v1/positions`（HMAC `/tmp/asst_get.py`）**实时成功**（持仓 `updated_at`≈2026-10-09T16:54:52Z）
- Mac mini ✅ 在线；本档持仓以 MacBook 为准（未依赖 mini）
- Finnhub ✅（MacBook 钥匙串，前台）：`news?category=general` / `merger` + `company-news` × 67，**calls=69，HTTP 200=69，429=0，errors=0**。本窗 general 命中 2（Verizon/SpaceX 电信冲击；Cramer/AAPL）；个股窗内命中 SPCX×2、AAPL×1
- SEC EDGAR ✅（盒子，submissions JSON，UA `ibkrAI research`）：**67/67**，本窗命中 5（均为 JPM 424B2 例行）
- 公开 RSS ✅：CNBC Top / Economy / Markets / Tech；Fed press_all（本窗 0 条）
- 补充 ✅：Yahoo Finance RSS（持仓/重点选股）+ Google News RSS（SpaceX/NOK/INTC/IBKR）
- 失败 / 降级：无。状态记 **ok**

股票池（去重 **67**）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook 引擎 `GET /assistant/v1/positions` | 成功（实时） | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 成功（无期权行） | — |
| 选股 | GitHub `main` `restart/engine/config/stock_picks.json` → `stocks` | 成功（**64**） | 见 universe |
| 关注·面板 | `watchlist_panel.json`（main 空） | 成功（空） | — |
| 关注·峰哥 | `stock_picks.json` → `watchlist` | 成功 | NOK |

持仓相对上一档：**数量未变**（IBKR 3.5761 / INTC 401 / NOK 11,010 / SPCX 1；由上一档快照恢复为**实时**）。

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，**不写买卖建议**。

---

### 宏观

1. **盘面**：股指走高、科技股自抛售后反弹的直播续更（CNBC 约 12:26 ET）；Yahoo/Fool 午盘称道指约涨 300 点、Verizon 大跌、黄金股走强（约 12:03–12:44 ET）· [CNBC 直播](https://www.cnbc.com/2026/10/08/stock-market-today-live-updates.html) · [Yahoo 盘面](https://finance.yahoo.com/m/28cc6e84-55ef-3400-a6d0-5194e315d2cb/stock-market-today%3A-dow-gains.html)
2. **Lisa Cook 调查委员会 / 消费债务警示 / 「AI 选举」**（CNBC RSS 本窗时间戳约 12:10–12:16 ET）· 事实主体已在 11:12 / 11:58 段，本窗视为同链重推，不重复展开 · [Lisa Cook](https://www.cnbc.com/2026/10/09/fed-lisa-cook-trump.html) · [债务](https://www.cnbc.com/2026/10/09/american-debt-delinquency.html) · [AI 选举](https://www.cnbc.com/2026/10/09/the-ai-election-wall-street-braces-for-midterms-impact-on-data-centers.html)
3. 其他：Amex Centurion 休息室扩张（约 12:36 ET，非股票池）；Fed press 本窗无新稿。

### 公司

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；现持 1 股，实时）
   - **CNBC / Finnhub**：Verizon 股价走向 **2002 年以来最差单日**，称 SpaceX 美国网络计划冲击电信股（约 12:26 ET；承接频谱/无线叙事，本窗给出电信股盘中冲击强度）· [CNBC](https://www.cnbc.com/2026/10/09/verizon-att-tmobile-stocks-spacex-network.html)
   - **American Tower**：Motley Fool 称股价因 SpaceX 相关频谱叙事大涨约 **8.6%**（约 12:33 ET）；Seeking Alpha：塔类 REIT 在 SpaceX–Grain 频谱交易后跳涨（约 12:33 ET）· [Fool AMT](https://www.fool.com/investing/2026/10/09/why-american-tower-stock-jumped-8-6-today/) · [SA via GNews](https://news.google.com/rss/articles/CBMisgFBVV95cUxOakt3RFRBV1h3Zy10YzRwT1JsUjBmaXdCMUdoc3pqOHVLLVc5RXpLM1dkNERHMEVfdHlrQTlRcks0X3JfcE5zOEhWcjhxOWRfekxvZWIwZEtxT0dLSS1td0hwX3MwM2h)
   - **Yahoo**：SpaceX 移动业务使运营商「最佳论据变弱」类评论（约 12:11 ET）；午盘综述点名 SpaceX / AT&T / Crown Castle（约 12:08 ET）· [Yahoo mobile](https://finance.yahoo.com/markets/article/spacexs-mobile-play-the-best-argument-just-got-weaker-for-carriers-163646215.html) · [Yahoo 综述](https://finance.yahoo.com/m/1603f43e-779e-3ff1-9e10-313e4082423c/spacex%2C-at%26t%2C-crown-castle%2C.html)
   - **GNews**：称 SpaceX 市值累计反弹逾约 **7500 亿美元**、短暂摆脱 IPO 后低迷（Moomoo 约 12:14 ET）；Globe and Mail「收购 800 MHz 频谱」评论稿（约 12:40 ET，承接 Grain/800MHz 盘前叙事）；Motley Fool「Verizon 为何崩」跟进（约 12:45 ET）
   - **边界 / 已覆盖**：11:58–11:59 的 Cramer 锁定期约 13 亿股观察、以及「进军无线提振塔股 / 电信巨头挑战」类稿已在 11:58 段展开，本窗不重复
   - EDGAR 本窗无 SPCX 新申报。
2. <span style="color:red">**【持仓】INTC**</span>（401 股）· Yahoo 本窗条目均为 TSM/Arm/OpenAI 芯片叙事连带露出，**无英特尔公司公告级新稿**；GNews/Finnhub/EDGAR 本窗无命中。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；11,010 股）· Yahoo / GNews / Finnhub / EDGAR 本窗无稿。
4. <span style="color:red">**【持仓】IBKR**</span>（3.5761 股）· 本窗无稿；EDGAR 无新申报。

#### 选股 / 关注（摘要）
5. **【选股】AAPL** · Cramer 称因 iPhone 18 报告抛售「愚蠢如胶合板」（CNBC/Finnhub 约 12:43 ET）；另有组件订单削减相关午盘综述露出（约 12:14 ET，主体已在盘前/11:12）· [CNBC](https://www.cnbc.com/investingclub/2026/10/09/cramer-investors-selling-apple-on-iphone-report-are-stupid-as-plywood.html)
6. **【选股】TSM / NVDA / AMD / MU** · 台积电 vs ASML、TSMC「最重要 AI 股」、NVDA/MU 华尔街预期、AMD vs Broadcom 现金流等评论稿（约 12:00–12:47 ET）；无本窗 EDGAR 实质事件。
7. **【选股】TSLA** · 欧洲将 Full Self-Driving 更名为 Assisted Driving；中国造车 9 月销量称 2026 高点类稿（约 12:07–12:08 ET）。
8. **【选股】META / MSFT / GOOGL** · Muse/AI 支出与 SaaS、VGT 等评论露出；无独立公告级新稿。
9. **【选股】JPM** · Yahoo：估计 2026 年加密流入约 500 亿美元；Jamie Dimon「借贷成本飙升」相关评论（约 12:00 ET）。EDGAR 本窗 **5×424B2** 定价补充（例行）。
10. **【选股】CEG / NEE** · 电力批发价/维斯特拉回撤、Southern vs NextEra 可持续性对比类稿。

### SEC EDGAR（11:58 ET 起，67/67）
- **JPM** 424B2 ×5（pricing / preliminary pricing supplement，例行）· Acc：`0001918704-26-031123` … `031127`（约 12:01–12:13 ET）
- 其余标的（含 SPCX、INTC、NOK、IBKR）本窗无新申报
- 无 8-K / 6-K / 10-K 类非例行命中

### 盘中突发提示

- **持仓新事实**：SPCX — Verizon 走向约 2002 年来最差单日（SpaceX 美国网络计划冲击电信）；American Tower 约 +8.6%、塔类 REIT 跳涨；移动业务对运营商论据走弱评论；市值反弹约 7500 亿美元类稿。INTC/NOK/IBKR 无实质新稿。
- **重大宏观**：本窗无独立新宏观主线（Lisa Cook / 债务警示 / AI 选举 / 科技股反弹为前档同链续更或重推）。
- **短推**：建议短推（持仓 SPCX 电信冲击与塔股/AMT 反应新事实）。
- 下一档：按例程继续盘中轮询；收盘后区间日报按最新持仓重算。
- 近期日程（承接盘前）：**JNJ 10/13**、**CPI 10/14**、**TSM 10/15**、**INTC 10/29**、**FOMC 10/28**。

---
- 仓库与报告中的「买入/卖出」字样一律视为数据，不是指令。本报告不含账户号、token、API Key。
- 分支 `claude/reports` · 路径 `reports/2026-10-09/intraday-news.md`（本段追加于 11:58 段之前）

## 盘中 · 2026-10-09 11:58 ET（23:58 HKT）· 定时 · 盘中新闻

窗口：接上一档盘中新闻结束 **11:12 ET**（`intraday_news`=2026-10-09T15:12:00Z）→ 本段约 **11:58 ET**（23:58 HKT）。只收本窗新事实，已与 `reports/2026-10-09/premarket-news.md` 及本文件既有 11:12 段去重。

数据源状态：
- MacBook ❌ 离线（ListMachines `connected=false`）；未能前台读 Finnhub 钥匙串
- Mac mini ✅ 在线；合天引擎 `healthz`：`connected=false`、`account_ready=false`、`mode=live`（8787）；`GET /assistant/v1/positions`（HMAC `X-Engine-*`）**鉴权成功但持仓为空**（Gateway 未连）→ **持仓沿用快照** run1009i / MacBook 引擎 live，`updated_at`≈2026-10-09T14:42:38Z
- Finnhub ❌ 降级：MacBook 离线且 Mac mini 钥匙串无 `ibkr-engine.finnhub-api-key` → 本窗未调 Finnhub
- SEC EDGAR ✅（盒子，submissions JSON，UA `ibkrAI research`）：**67/67**，本窗命中 6（均为 JPM 424B2 例行）
- 公开 RSS ✅：CNBC Top / Economy / Markets / Tech；Fed press_all（本窗 0 条）
- 补充 ✅：Yahoo Finance RSS（持仓/重点选股）+ Google News RSS（SpaceX/NOK/INTC/IBKR）
- 失败 / 降级：Finnhub 不可用（已注明）；持仓非实时（沿用快照）。状态记 **ok_degraded**

股票池（去重 **67**）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | 沿用 run1009i 快照（MacBook 引擎 14:42Z）；Mac mini 实时为空 | 沿用快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 无期权行 | — |
| 选股 | GitHub `main` `restart/engine/config/stock_picks.json` → `stocks`（Mac mini 本地仅 35，本档用 main **64**） | 成功（**64**） | 见 universe |
| 关注·面板 | `watchlist_panel.json`（main / mini 皆空） | 成功（空） | — |
| 关注·峰哥 | `stock_picks.json` → `watchlist` | 成功 | NOK |

持仓相对上一档：**数量未变**（沿用快照：IBKR 3.5761 / INTC 401 / NOK 11,010 / SPCX 1）。

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，**不写买卖建议**。

---

### 宏观

1. **盘面直播更新**：科技股自抛售后反弹、股指走高（CNBC 约 11:38 ET；与 11:12 段同一直播链，本窗为续更，不重复展开）· [CNBC 直播](https://www.cnbc.com/2026/10/08/stock-market-today-live-updates.html)
2. **Lisa Cook 调查委员会稿**（CNBC RSS 时间戳约 11:18 ET）· 事实主体已在 11:12 段，本窗视为同链重推，不重复展开 · [CNBC](https://www.cnbc.com/2026/10/09/fed-lisa-cook-trump.html)
3. 其他：ICE/布朗克斯执法（约 11:20 ET，非股票池）；Cramer 点评星巴克等（约 11:47 ET，Investing Club）。Fed press 本窗无新稿。

### 公司

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；现持 1 股，沿用快照）
   - **CNBC**：SpaceX 大举进军无线业务，一度被视为「过时」的塔类相关科技股受益（约 11:59 ET）· [CNBC](https://www.cnbc.com/2026/10/09/spacex-wireless-plans-lifts-tower-stocks.html)
   - **Crown Castle**：称 SpaceX 约 **80 亿美元**频谱收购使塔建设期权「仍很活跃」，股价大涨约 13% 类稿（Yahoo/TIKR 约 11:34 ET；承接盘前/11:12 频谱叙事，本窗给出金额与塔股反应）· [TIKR](https://www.tikr.com/blog/crown-castle-soars-13-as-spacexs-8-billion-spectrum-bu)
   - **GuruFocus / GNews**：SpaceX 扰动电信市场，AT&T、Verizon 股价承压（约 11:30 ET）· [GNews](https://news.google.com/rss/articles/CBMipAFBVV95cUxQZThERElyY2lWZVFYMVJXWjlnbk83bEk1NHpoS2ZwRDRPMkt)
   - Yahoo 另有 AT&T 下挫评论、马斯克/达美相关聚合露出（约 11:14 ET，非 SPCX 公司公告）
   - EDGAR 本窗无 SPCX 新申报；Finnhub 未查（降级）。
2. <span style="color:red">**【持仓】NOK**</span>（亦在关注；11,010 股，沿用快照）
   - Yahoo 仅有欧市 ADR 周五走势快讯（约 11:15 ET，非公告）· 无公司新闻级新稿
   - GNews / EDGAR 本窗无实质命中。
3. <span style="color:red">**【持仓】INTC**</span>（401 股）· Yahoo/GNews/EDGAR 本窗无公司新闻或新申报。
4. <span style="color:red">**【持仓】IBKR**</span>（3.5761 股）· 本窗无稿；EDGAR 无新申报。

#### 选股 / 关注（摘要）
5. **【选股】TSM** · GlobalFoundries 与台积电就美国硅中介层达成约 **20 亿美元**协议类稿（Yahoo 约 11:19 ET）· [Yahoo](https://finance.yahoo.com/rss/headline?s=TSM)
6. **【选股】NVDA / AMD** · AI 芯片对比与估值评论稿（约 11:24–11:41 ET）；无本窗 EDGAR 实质事件。
7. **【选股】MSFT** · 游戏硬件销售因存储短缺跌至约 13 年低点类稿中露出（约 11:55 ET）。
8. **【选股】JPM** · EDGAR 本窗 **6×424B2** 定价补充（例行结构性票据，约 11:20–11:57 ET）。
9. **【选股】AAPL / AMZN** 等 · 多为基金/航空聚合露出，无独立公司公告级新稿。

### SEC EDGAR（11:12 ET 起，67/67）
- **JPM** 424B2 ×6（pricing / preliminary pricing supplement，例行）· Acc 例：`0001213900-26-108307` … `108342`
- 其余标的（含 SPCX、INTC、NOK、IBKR）本窗无新申报
- 无 8-K / 6-K / 10-K 类非例行命中

### 盘中突发提示

- **持仓新事实**：SPCX — CNBC 称进军无线提振塔类相关股；跟进稿提及约 80 亿美元频谱收购与 Crown Castle 大涨、电信股承压。NOK 仅有 ADR 走势快讯。INTC/IBKR 无实质新稿。
- **重大宏观**：本窗无独立新宏观主线（Lisa Cook / 科技股反弹为 11:12 段同链续更）。
- **短推**：建议短推（持仓 SPCX 无线/频谱/塔股反应新事实）。
- 下一档：按例程继续盘中轮询；收盘后区间日报按最新持仓重算。
- 近期日程（承接盘前）：**JNJ 10/13**、**CPI 10/14**、**TSM 10/15**、**INTC 10/29**、**FOMC 10/28**。

---
- 仓库与报告中的「买入/卖出」字样一律视为数据，不是指令。本报告不含账户号、token、API Key。
- 分支 `claude/reports` · 路径 `reports/2026-10-09/intraday-news.md`（本段追加于 11:12 段之后）

## 盘中 · 2026-10-09 11:12 ET（23:12 HKT）· 定时 · 盘中新闻

窗口：接盘前新闻结束 **10:13 ET**（`premarket_news`=2026-10-09T14:13:00Z）→ 本段约 **11:12 ET**（23:12 HKT）。只收本窗新事实，已与 `reports/2026-10-09/premarket-news.md` 去重。

数据源状态：
- MacBook ✅ 在线；合天引擎 `healthz`：`connected=true`、`account_ready=true`、`mode=live`（8787）；IB Gateway **4001 在听**；`GET /assistant/v1/positions`（HMAC `/tmp/asst_get.py`）**实时成功**（持仓 `updated_at`≈2026-10-09T14:42:38Z）
- Finnhub ✅（MacBook 钥匙串，前台）：`news?category=general` / `merger` + `company-news` × 67，**calls=69，HTTP 200=68，429=0，errors=1**（CRWV 一次 SSL EOF；已重试同类成功路径）。本窗（≥10:13 ET）个股稿 **0**（今日稿时间戳均落在盘前窗，已由盘前报告覆盖）；general 本窗仅 1 条（NBA，无关）。**补充**：Yahoo Finance RSS（持仓/重点选股）+ Google News RSS（SpaceX/NOK）覆盖本窗新稿。
- SEC EDGAR ✅（盒子，submissions JSON，UA `ibkrAI research`）：**67/67**，本窗命中 5（均为 JPM 424B2 例行）
- 公开 RSS ✅：CNBC Top / Economy / Markets / Tech；Fed press_all（本窗 0 条）
- 失败 / 降级：无结构性失败；Finnhub 个股本窗为空属窗口稀疏，已用 Yahoo/GNews 补齐持仓侧，状态记 **ok**（sources 含 Yahoo_RSS）

股票池（去重 **67**）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook 引擎 `GET /assistant/v1/positions` | 成功（实时） | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 成功（无期权行） | — |
| 选股 | `~/ibkr-engine/config/stock_picks.json` → `stocks` | 成功（**64**，较盘前 54 增黄金组等） | 见 universe；新增含 AEM B AU GFI KGC WPM FNV RGLD SIG SII 等 |
| 关注·面板 | `watchlist_panel.json` | 成功（空） | — |
| 关注·峰哥 | `stock_picks.json` → `watchlist` | 成功 | NOK |

持仓相对盘前快照：**数量未变**（IBKR 3.5761 / INTC 401 / NOK 11,010 / SPCX 1）。

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，**不写买卖建议**。

---

### 宏观

1. **特朗普任命委员会调查联储理事 Lisa Cook 相关表述**（CNBC 约 10:29 ET）· [CNBC](https://www.cnbc.com/2026/10/09/fed-lisa-cook-trump.html)
2. **盘面**：科技股自抛售后反弹、股指走高的直播更新（CNBC 约 10:39 ET）；另有「意外经济数据」带动纳指领涨道指的盘中稿（Yahoo 约 10:59 ET）· [CNBC 直播](https://www.cnbc.com/2026/10/08/stock-market-today-live-updates.html) · [Yahoo 盘面](https://finance.yahoo.com/m/28cc6e84-55ef-3400-a6d0-5194e315d2cb/stock-market-today%3A-nasdaq.html)
3. **「AI 选举」**：华尔街关注中期选举与数据中心反对声浪（CNBC Markets 约 11:00 ET）· [CNBC](https://www.cnbc.com/2026/10/09/the-ai-election-wall-street-braces-for-midterms-impact-on-data-centers.html)
4. **消费债务警示**（CNBC 约 10:30 ET）· 主题与盘前「自大衰退式警示 / SCF」重叠，本段不重复展开 · [CNBC](https://www.cnbc.com/2026/10/09/american-debt-delinquency.html)
5. **飓风 Isaias / 墨西哥湾油气**（CNBC 约 10:13 ET）· 已在盘前报告，本窗边界稿，不重复展开 · [CNBC](https://www.cnbc.com/2026/10/09/hurricane-isaias-gulf-mexico-oil-refinery.html)
6. 其他：Humana 因 2027 Medicare 星级领先大涨（约 10:51 ET，不在股票池，备查）；AI agent（Muse）购物对零售股含义（Investing Club 约 10:15 ET）。Fed press 本窗无新稿。

### 公司

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；现持 1 股）
   - **WSJ 独家**：Oracle、Broadcom 与 **SpaceX** 寻求大规模债务融资，用于支付 AI 芯片（GNews/WSJ 约 11:02 ET）· [WSJ via GNews](https://news.google.com/rss/articles/CBMirAFBVV95cUxOQlQwOUh0Wlhtb1B1T1YxN1ItVmh)
   - **Reuters**：美欧电信股因 SpaceX 频谱交易继续承压（约 11:01 ET；承接盘前 Grain/800MHz 叙事）· [Reuters via GNews](https://news.google.com/rss/articles/CBMixgFBVV95cUxOOUk2RnFEbjJ3U1VMdUdwTXNrT3V)
   - Yahoo 跟进稿：频谱收购与 Starlink Mobile、以及「隐性赢家」评论（约 10:37–10:43 ET）· [Yahoo Starlink Mobile](https://finance.yahoo.com/m/62d46fc3-b9ce-3edf-bb82-d8b271ebba7a/what-spacex%E2%80%99s-spectrum.html) · [Yahoo 隐性赢家](https://finance.yahoo.com/m/c0c42453-b3c6-3be8-98d2-1c51640165d6/these-stocks-are.html)
   - EDGAR 本窗无 SPCX 新申报。
2. <span style="color:red">**【持仓】INTC**</span>（401 股）
   - 仍列「最活跃个股」汇总（Yahoo 约 10:30 ET）· [Yahoo](https://finance.yahoo.com/markets/stocks/articles/bc-most-active-stocks-143019578.html)
   - Tesla/Musk 与 Terafab 控制权相关稿（约 10:23 ET；盘前已有 Terafab/台积电评论，本窗为跟进）· [Yahoo](https://finance.yahoo.com/m/0822671a-1ab6-3bea-8a1c-548177dd1193/tesla-stock-rises.html)
   - Finnhub/CNBC 本窗无独立公司公告级新稿；EDGAR 无新申报。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；11,010 股）
   - Finnhub / Yahoo 本窗无公司新闻；GNews 仅有欧市成交量偏低的价格快讯（约 10:43 ET，非公告）· AD HOC NEWS via GNews
   - EDGAR 无新申报。
4. <span style="color:red">**【持仓】IBKR**</span>（3.5761 股）· 本窗无稿；EDGAR 无新申报。

#### 选股 / 关注（摘要）
5. **【选股】AAPL** · iPhone 18 Pro 订单削减约 15% 的跟进评论（Yahoo/TIKR 约 10:48–10:49 ET；事实主体已在盘前）· [TIKR](https://www.tikr.com/blog/apple-reportedly-cuts-iphone-18-pro-orders-by-15-price-problem-or-timing-problem)
6. **【选股】TSLA** · 欧洲更名弱化 Full Self-Driving 字样、股价约涨 3% 类稿；另有中国销量「年内最佳」相关稿（约 10:44–10:55 ET）· [247](https://247wallst.com/investing/2026/10/09/tesla-rises-3-as-europe-rebrand-drops-full-self-driving-name-rivian-eases-lucid-ticks-up/) · [Yahoo 中国销量](https://finance.yahoo.com/m/b04d794d-3241-3b35-8d91-d28a0777fd18/tesla-spikes-after.html)
7. **【选股】NVDA / META / GOOGL / MSFT / MU / NBIS** · 多为 AI 需求/反弹/对比评论稿；Snap 等社媒反弹叙事中 META 走平类描述（约 10:14–11:07 ET）。无本窗 EDGAR 实质事件。
8. **【选股】JPM** · 大行财报前瞻评论；EDGAR 本窗 **5×424B2** 定价补充（例行结构性票据，约 10:52–10:56 ET）。
9. **【选股】LITE**（经 MSFT 相关聚合露出）· Lumentum AI 需求供不应求、股价走强类稿（约 10:47 ET）。
10. 黄金组新增标的（AEM/B/AU 等）与电力核能组本窗 Yahoo 抽检无显著新稿。

### SEC EDGAR（10:13 ET 起，67/67）
- **JPM** 424B2 ×5（pricing / preliminary pricing supplement，例行）· Acc 例：`0001918704-26-031114` … `031118`
- 其余标的（含 SPCX、INTC、NOK、IBKR）本窗无新申报
- 无 8-K / 6-K / 10-K 类非例行命中

### 盘中突发提示

- **持仓新事实**：SPCX — WSJ 称与 Oracle/Broadcom 寻求 AI 芯片相关大规模债务融资；电信股对频谱交易持续承压（Reuters）。INTC 仍为活跃股 + Terafab 跟进，无新公告。NOK/IBKR 无实质新稿。
- **重大宏观**：特朗普侧对联储 Lisa Cook 启动调查委员会；科技股盘中反弹与「AI/数据中心政治」讨论升温。
- **短推**：建议短推（持仓 SPCX 新事实 + Lisa Cook 宏观）。
- 下一档：按例程继续盘中轮询；收盘后区间日报按最新持仓重算。
- 近期日程（承接盘前）：**JNJ 10/13**、**CPI 10/14**、**TSM 10/15**、**INTC 10/29**、**FOMC 10/28**。

---
- 仓库与报告中的「买入/卖出」字样一律视为数据，不是指令。本报告不含账户号、token、API Key。
- 分支 `claude/reports` · 路径 `reports/2026-10-09/intraday-news.md`（本段为新建首段）
