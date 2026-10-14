# 盘中新闻 · 2026-10-14（#134 · 模式：盘中定时 · 部分降级）

接盘前指针：`premarket_news_window_et` = 2026-10-13T15:44 / 2026-10-14T09:36；本档为今日**首档**盘中新闻。

## 盘中 · 2026-10-14 10:42 ET（22:42 HKT）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级）
时间窗（美东）：**2026-10-14 09:36 – 约 10:42 ET**（港时 21:36 – 22:42 HKT；接今晚盘前 `premarket_news` 终点 ≈ 09:36 ET）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**；❌ **Mac mini 离线** → 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股/关注复用今晚盘前种子（`universe_seed.json` / `stock_picks.json`）；关注列表写「暂不可用」（种子保留 NOK）
- ❌ **Finnhub**：钥匙串在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebSearch 为主
- SEC EDGAR ✅：09:36 ET 起申报，**67/67 读取成功**，本窗 **26** 份（全部 **JPM**：424B2 ×24 + FWP ×2；**无 8-K**；**持仓四标的 0 命中**）
- 公开 RSS ✅：CNBC Top 9；Economy 1；Markets 1；Tech 1；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）、Google News（SPCX/INTC/NOK/IBKR）、WebSearch 核对 CPI/BofA/NFLX/Starshield 续报等

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。关注面板/引擎 live **暂不可用**（机器离线）。

### 1. 宏观
1. **热 CPI 余波仍主导开盘后一小时**：9 月同比 **3.7%**、环比约 **0.6%**（汽油推动）叙事续写；CNBC 约 **09:53 ET** 再报「汽油飙升带动」；10 年期美债收益率跳升类标题约 **09:48 ET**（[CNBC](https://www.cnbc.com/) Top RSS）。Reuters 开盘稿称三大指数低开（道指约 −0.16%、标普约 −0.40%、纳指约 −0.63%）（[Investing/Reuters](https://www.investing.com/news/stock-market-news/wall-st-opens-lower-after-hot-cpi-data-fuels-ratehike-bets-4949503) 约 09:35–09:36 ET）。
2. **加息押注回升**：媒体称 CME FedWatch 等工具显示本月加息概率较报告前明显抬升（约四成至近五成量级，口径因稿而异）（US News / AFP / Reuters 10/14）。
3. **美国银行盘初大跌叙事**：CNBC 约 **10:31 ET** 称股价跌约 **8%**（另有稿写约 7%–8.3%），因三季报收入逊预期并计入约 **12 亿美元**监管罚金（[CNBC](https://www.cnbc.com/2026/10/14/bank-of-america-bac-q3-2026-earnings.html)）。
4. **社安 2027 COLA 3.6%** 正式宣布类标题约 **10:29 ET**（[CNBC](https://www.cnbc.com/) Top；盘前窗已预告，本窗媒体再发）。
5. **油价/地缘**：IEA 约束警告 + 沙特官员称阿美设施遭袭相关油价走高稿约 **10:08 ET**（CNBC Top）。Fed press_all 本窗 **0**。
6. **华尔街再劝减持科技**：CNBC Markets 约 **10:14 ET**「本周第二家大行建议客户兑现科技股」类标题。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· 盘前已报的 **Starshield/Starlink ~100 mph 限速** 续有乌方顾问跟进稿（拦截 Shahed、Middle Strike 任务受影响等；乌当地时午后稿，美东仍偏早，本窗以英文转载/评论为主）（Interfax / RBC-Ukraine / Epoch Times 等）。本窗新出：**Morgan Stanley 给出 SpaceX/SPCX 目标价**类标题（[Finbold/GNews](https://news.google.com/rss/search?q=SpaceX%20OR%20SPCX%20stock&hl=en-US&gl=US&ceid=US:en) 约 10:00 ET）；**AST SpaceMobile** 因 SpaceX 竞争被 Piper 下调目标价至 **$54**、ASTS 跌约 8% 叙事（[24/7 Wall St.](https://247wallst.com/investing/2026/10/14/ast-spacemobile-falls-8-as-piper-sandler-cuts-target-to-54-on-spacex-competition/) 约 10:31 ET）；频谱交易投资者反应、政客持仓涨幅等评论稿（Simply Wall Street / Finbold）。Yahoo 另有 Ron Baron「远期或达数万亿美元量级」视频标题（约 10:26 ET，评论非公告）。EDGAR **无** SPCX 申报。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· 盘前 **Kiryat Gat 工厂爆炸**（约 3 人重伤）已报；本窗无新公司事件级公告。GNews：**芯片股随 ASML/中国 CXMT 叙事走弱**（NDTV Profit 约 09:44 ET）；**CEO 谈「够好」的中国模型以价格取胜**（TheStreet 约 10:17 ET）。Yahoo 多为活跃股列表/AMD 连带。EDGAR 无新申报。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· Yahoo 一条 **Eastlink** 核心网升级（加拿大运营商，**非 Nokia 公司事件**）；GNews/EDGAR **无实质新稿**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· Yahoo/GNews/Finnhub(不可用)/EDGAR 本窗 **0** 实质新稿；**三季报仍定 10/15 盘后**、ETH 质押（zerohash）仍为 10/13 已披露事项。

#### 选股 / 关注命中（摘要）
5. **【选股】NFLX** · **裁员约 6% / 约 1,000 人**（2022 年以来最大一轮）；产品、技术、法务、HR 为主；联席 CEO 邮件（[WSJ](https://www.wsj.com/business/media/netflix-eliminates-about-6-of-staff-in-biggest-cuts-since-2022-0a2d8ec3) / [CNBC](https://www.cnbc.com/2026/10/14/netflix-layoffs.html) 约 10:06 ET 上 RSS）。
6. **【选股】JPM** · EDGAR 本窗 **424B2 ×24 + FWP ×2**（09:36–10:42 ET，例行票据/定价补充）；无 8-K。
7. **【选股】DELL** · Barclays **下调评级**类标题（Yahoo 约 09:39 / 10:06 ET）。
8. **【选股】JNJ** · 医疗器械销售逊预期后股价大跌约 **6%** 类标题（Yahoo 约 09:48 ET）。
9. **【选股】MU / SNDK / NVDA / AMD** · CPI/加息叙事下科技与存储评论；Musk 评美光「聪明举措」视频标题；AMD 「AI 教母」约 **82 亿美元** 相关交易评论（Yahoo）。
10. **【选股】BRK.B** · CNBC Tech：**Bending Spoons 大涨约 35%**，称 Berkshire 约 **3.3 亿美元**投资（约 10:39 ET）；另有 Berkshire Megacharger 试点站标题（Yahoo/TSLA 连带）。
11. **【选股】AMZN** · 「关闭 grocery partner 店面」类标题（Yahoo 约 10:39 ET）；AWS backlog 评论稿。
12. **【选股】TSM** · 「10/15 后历史表现」前瞻类标题（Yahoo 约 10:34 ET）。
13. **【选股】META / MSFT / GOOGL / XOM** · AI 开支/估值评论、FBI 逮捕 OpenAI 员工续报、能源分红对比等（多为评论，非硬公告）。
14. **【关注】NOK** · 见持仓条（本窗无实质公司稿）。

#### SEC EDGAR（09:36 ET 起，67/67）
- **JPM**：424B2 ×24、FWP ×2（例行）。
- **无持仓公司新申报，无 8-K，无其他股票池标的命中。**

### 3. 盘中突发提示
- 持仓侧：**SPCX** 目标价/竞争叙事与 Starshield 限速续报；**INTC** 工厂事故无新公告、芯片链评论；**IBKR/NOK** 无实质新料。均无 8-K。
- 选股侧：**NFLX 裁员约 6%**；**DELL 遭 Barclays 下调**；**JNJ 器械逊预期跌约 6%** 叙事；JPM 例行票据海量；BRK 侧 Bending Spoons 投资标题。
- 宏观：热 CPI → 收益率与加息押注抬升 → 开盘走弱；**BofA 盘中大跌约 7–8%** 叙事；COLA 3.6% 再发；油价/地缘扰动。
- 降级说明：MacBook+Mac mini 均离线 → 持仓为 10/10 快照；Finnhub 整档跳过；关注 live 暂不可用（种子 NOK）；公开 RSS/EDGAR/WebSearch 已覆盖重点。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebSearch（Reuters/CNBC/WSJ/公司侧）。Finnhub 本档不可用。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-14 11:41 ET（23:41 HKT）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级）
时间窗（美东）：**2026-10-14 10:42 – 约 11:41 ET**（港时 22:42 – 23:41 HKT；接上一档盘中终点 ≈ 10:42 ET）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**；❌ **Mac mini 离线** → 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股/关注复用种子（`universe_seed.json` / `stock_picks.json`）；关注列表写「暂不可用」（种子保留 NOK）
- ❌ **Finnhub**：钥匙串在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebSearch 为主
- SEC EDGAR ✅：10:42 ET 起申报，**67/67 读取成功**，本窗 **10** 份（全部 **JPM**：424B2 ×9 + FWP ×1；**无 8-K**；**持仓四标的 0 命中**；上一窗已报之 JPM 票据未重复计入）
- 公开 RSS ✅：CNBC Top 10；Economy **0**；Markets 2；Tech **0**；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）、Google News（SPCX/INTC/NOK/IBKR）、WebSearch 核对 Fink/Fannie/MU Genesis/芯片链等

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。关注面板/引擎 live **暂不可用**（机器离线）。

### 1. 宏观
1. **热 CPI 叙事续写（续）**：CNBC 约 **10:56 ET** 再发「9 月通胀拆解一图」（同比 **3.7%** / 环比约 **0.6%** 汽油推动口径仍主导）（[CNBC](https://www.cnbc.com/2026/10/14/cpi-inflation-breakdown-september-2026.html)）。盘中指数走弱与加息押注抬升已在上一档写明，本窗不整段复述。
2. **Larry Fink / 数据中心停建风险**：CNBC 约 **11:19 ET** 称 BlackRock CEO 警告州级数据中心 **moratorium** 可能触发衰退；另有稿称其对数据中心恐惧「基于错误信息」、并强调需加快电力建设（[CNBC](https://www.cnbc.com/2026/10/14/blackrocks-fink-warns-data-center-moratorium-could-spark-a-recession.html)）。（早间财报会上「结构性更高利率更久」属盘前/开盘初，本窗以午间媒体跟进为主。）
3. **房贷利率预期上修**：CNBC 约 **11:20 ET**「Fannie Mae 大幅上调 **2027** 年房贷利率预测」类标题（[CNBC](https://www.cnbc.com/2026/10/14/fannie-mae-sharply-raises-mortgage-rate-forecast-for-2027-.html)）。
4. **BofA / COLA / 地缘（续）**：BofA 股价跌约 **8%**（收入逊预期 + 约 **12 亿美元**监管罚金）与社安 **2027 COLA 3.6%** 本窗仍有 CNBC 再发时间戳（约 11:00 / 11:25 ET）；伊朗/阿美设施遭袭相关标题约 **11:03 ET**。Fed press_all 本窗 **0**。
5. **通胀对冲评论**：CNBC Markets 约 **11:20 ET**「用 TIPS、商品与基建基金对冲通胀」类服务稿。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· 本窗新进展：GNews **Benzinga** 约 **10:57 ET**「东岸火箭发射后 SPCX 跌约 **4%**」类标题；Outlook/估值/成交量评论约 **11:10 ET**（finchannel）。Yahoo：**Alaska Communications 成为 Starlink 授权经销商**约 **11:00 ET**；TMUS「频谱威胁」评论连带约 **11:18 ET**；盘中多股综述（含 MS/BofA/Dell）约 **11:36 ET**。上一档已报的 MS 目标价 / ASTS–Piper / Starshield 限速本窗不整段复述（可视为续评）。EDGAR **无** SPCX 申报。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· 本窗无新公司事件级公告。Yahoo/GNews：约 **10:45 ET**「Qualcomm vs Intel：市场否定双方 AI 改牌叙事」（[24/7 Wall St.](https://247wallst.com/investing/2026/10/14/qualcomm-vs-intel-the-market-is-refuting-both-ai-rebrand-attempts/)）；约 **11:07 ET**「ASML 强财报后芯片股跌势加深」综述（含 INTC/AMD）。Kiryat Gat 工厂事故仍无本窗新公告。EDGAR 无新申报。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· Yahoo/GNews/EDGAR 本窗 **0** 实质公司新稿。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· Yahoo/GNews/EDGAR 本窗 **0** 实质新稿；**三季报仍定 10/15 盘后**（约 16:00 ET 发布口径仍有效）；ETH 质押（zerohash）仍为 10/13 已披露事项。

#### 选股 / 关注命中（摘要）
5. **【选股】NFLX** · 裁员约 **6% / ~1,000 人** 媒体续报（CNBC 约 11:03 ET 再挂；Yahoo/CBS 约 10:50–11:30 ET）。硬事实以上一档 WSJ/CNBC 为准，本窗为跟进。
6. **【选股】MU** · **Manufacturing Dive** 约 **10:52 ET**：美光拟至多 **5,000 万美元**（五年）支持 DOE **Genesis Mission** 研究生奖学金试点及相关研究（[Manufacturing Dive](https://www.manufacturingdive.com/news/micron-doe-genesis-mission-graduate-fellowship-pilot-program/832895/)）。另有存储股连跌三日、Rosenblatt 称 CXMT 驱动抛售「过度」类评论约 **11:03 ET**。
7. **【选股】JPM** · EDGAR 本窗 **424B2 ×9 + FWP ×1**（10:42–11:37 ET，例行票据/定价补充）；无 8-K。
8. **【选股】AMAT** · RBC 称 2030 利润率目标偏「保守」、需求仍强类标题约 **11:28 ET**（Yahoo）。
9. **【选股】JNJ** · Morgan Stanley 称企业复盘有望「理顺前景」类标题约 **10:57 ET**（上一档器械逊预期跌约 6% 叙事之分析师跟进）。
10. **【选股】DELL / CRWV** · 盘中综述标题连带 Dell/CoreWeave/HPE/BofA 等约 **11:36 ET**；上一档 Barclays 下调不复述。
11. **【选股】AMD / TSM / NVDA / SNDK / LITE** · ASML 财报后芯片/AI 需求评论约 **11:07–11:38 ET**；存储/光模块评论稿。
12. **【选股】META** · Muse / AI 开支担忧「暂被股价消化」类评论约 **10:45–11:38 ET**。
13. **【选股】NEE** · MS：清洁能源标的面临更高利率对 Q3 估值影响约 **11:03 ET**。
14. **【选股】XOM / CAT / COST / AAPL** · XOM 估值/Kashagan 风险评论；CAT 股息稿「更正」标题约 **11:06 ET**；COST 限时糖果（轻）；AAPL agentic AI 怀疑论评论。
15. **【关注】NOK** · 见持仓条（本窗无实质公司稿）。

#### SEC EDGAR（10:42 ET 起，67/67）
- **JPM**：424B2 ×9、FWP ×1（例行；本窗新接受，不含上一窗已列票据）。
- **无持仓公司新申报，无 8-K，无其他股票池标的命中。**

### 3. 盘中突发提示
- 持仓侧：**SPCX** 东岸发射后跌约 4% 叙事 + Starlink 经销商；**INTC** 仍无新公司公告、芯片链/对标高通评论；**IBKR/NOK** 无实质新料。均无 8-K。
- 选股侧：**MU Genesis/$50M**；**NFLX 裁员续报**；AMAT/JNJ 分析师跟进；JPM 例行票据 ×10。
- 宏观：CPI 拆解再发；**Fink 警告数据中心停建**；**Fannie 上调 2027 房贷利率预期**；BofA/COLA/地缘续。
- 降级说明：MacBook+Mac mini 均离线 → 持仓为 10/10 快照；Finnhub 整档跳过；关注 live 暂不可用（种子 NOK）；公开 RSS/EDGAR/WebSearch 已覆盖重点。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebSearch（CNBC/Manufacturing Dive/24-7 Wall St. 等）。Finnhub 本档不可用。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-14 12:36 ET（00:36 HKT 10/15）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级）
时间窗（美东）：**2026-10-14 11:41 – 约 12:36 ET**（港时 23:41 – 00:36 HKT；接上一档终点 ≈ 11:41 ET）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ✅ **MacBook 在线**，但 **IB Gateway 断线**（4001 端口未监听，引擎 `/assistant/v1/positions` 返回空）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；❌ Mac mini 离线
- ✅ **Finnhub 恢复**：69 次调用全部 200（429 ×0）；本窗 general 2 条、个股命中 6 只（SPCX/NVDA/AMD/MSFT/GOOGL/AMZN，多为共现评论稿）
- SEC EDGAR ✅：11:41 ET 起申报，**67/67 读取成功**，本窗 **4** 份（全部 **JPM 424B2** 例行定价补充；**无 8-K**；持仓四标的 **0** 命中）
- 公开 RSS ✅：CNBC Top 11；Economy 0；Markets 1；Tech 1；Fed press_all 0
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）、Google News（SPCX/INTC/NOK/IBKR）

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。关注面板 live **暂不可用**（沿用种子 NOK）。

### 1. 宏观
1. **霍尔木兹 / 伊朗升级**：CNBC 约 **11:47 ET**「伊朗加大袭击，一艘集装箱船在霍尔木兹海峡沉没」（[CNBC](https://www.cnbc.com/2026/10/14/container-ship-sinks-strait-hormuz-as-iran-war-attacks.html)）；约 **12:26 ET**「伊朗称『倒数』打击美舰、沙特阿美设施遭袭」（[CNBC](https://www.cnbc.com/2026/10/14/us-iran-war-trump-hormuz-saudi.html)）。能源选股（XOM/CVX/COP/MPC）相关。
2. **Fink / 数据中心停建（续）**：CNBC 约 **12:27 ET** 再挂；Finnhub/Stocktwits 约 **11:44 ET** 同题（[CNBC](https://www.cnbc.com/2026/10/14/blackrocks-fink-warns-data-center-moratorium-could-spark-a-recession.html)）。
3. **大行「去银行化」**：CNBC 约 **12:13 ET**「财政部称美国最大银行让政治影响谁能获得银行服务」；Yahoo 约 **12:06 ET**「联邦监管称 9 家大行因政治/宗教观点拒绝服务客户」（[CNBC](https://www.cnbc.com/2026/10/14/treasury-banks-debanking-trump-reputation-risk.html)）。JPM 在选股池。
4. **财报季**：Morgan Stanley 三季报超预期，股票交易收入高出预期约 **9.09 亿美元**（约 11:49 ET，[CNBC](https://www.cnbc.com/2026/10/14/morgan-stanley-ms-q3-2026-earnings.html)）；UBS 列可能超预期名单（约 12:14 ET）。
5. **通胀/风险偏好评论**：Fool「汽油一月涨 9.1%、CPI 3.7%」消费股解读（约 12:20 ET）；Burry 称股市或 9 个月内见顶、做空纳指与芯片股（247wallst 约 12:32 ET）。Fed press_all 本窗 **0**。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· Finnhub/Yahoo/Fool 约 **11:45–11:50 ET**「SpaceX 股价跌破 **170 美元**：历史怎么说」评论稿（[Motley Fool](https://www.fool.com/investing/2026/10/14/spacex-stock-drops-below-170-here-is-what-history/)）；CoinGape 约 11:50 ET 复述 MS **300 美元**目标价。CNBC 约 **12:34 ET**「乌克兰警告 **Starlink 限制**正干扰军事行动」（[CNBC](https://www.cnbc.com/2026/10/14/russia-ukraine-energy-ceasefire-power-outages.html)），与上一档 Starshield 限速话题相连。EDGAR **无** SPCX 申报。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· GNews：TradingKey 约 **12:15 ET**「INTC 10/14 跌 **4.24%**」驱动分析；Barron's 约 11:47 ET「ASML 强财报后 Intel、AMD 等芯片股下跌」；MarketBeat 约 12:16 ET「Intel 押注更便宜 AI、代工亏损扩大」；Fool AMAT vs INTC 对比稿。本窗**无**新公司公告，EDGAR 无新申报。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· Finnhub/Yahoo/GNews/EDGAR 本窗 **0** 实质新稿。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· 本窗 **0** 实质新稿；**三季报仍定 10/15 盘后**（美东 10/15 约 16:00，即港时 10/16 约 04:00）。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV** · CNBC 约 **12:24 ET**「CoreWeave 股价大跌，债券收益率逼近 **15%**，市场担忧 AI 举债」（[CNBC](https://www.cnbc.com/2026/10/14/coreweave-stock-bond-yields-ai-debt.html)）。
6. **【选股】AAPL** · 市值重回 **5 万亿美元**（Yahoo 约 12:16 ET）；JPMorgan 调整 AAPL 目标价（TheStreet 约 12:03 ET）。
7. **【选股】NFLX** · 裁员约 1,000 人 / 6% 续报，「股价因裁员与流失数据下跌」（Yahoo/IBTimes 约 12:02–12:23 ET），公司称全年指引不变。
8. **【选股】TSLA** · Roadster 发布活动恢复于美东周四晚（Yahoo 约 12:33 ET）。
9. **【选股】NVDA / AMAT / AMD / TSM / MU** · NVIDIA 与半导体厂商 AI 芯片设计/制造合作稿（约 12:10 ET）；存储芯片定价权评论（约 12:05 ET）；Burry 做空芯片股评论连带。
10. **【选股】META** · WhatsApp 非账号访客通话（约 11:59 ET）；Truist 1,000 美元目标价评论（247wallst 约 12:30 ET）。
11. **【选股】JPM** · 「去银行化」监管报告（见宏观 3）；EDGAR 424B2 ×4 例行。
12. **【选股】MSFT / GOOGL / AMZN** · 云厂商对比评论稿（Fool 约 11:43 ET），无实质事件。
13. **【选股】DELL** · 「Dell 下挫」盘中综述（IBD 约 11:45 ET），上一档下调不复述。
14. **【选股】XOM / CVX / COP / MPC** · 无个股新稿；霍尔木兹/阿美袭击属板块相关宏观。
15. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（11:41 ET 起，67/67）
- **JPM**：424B2 ×4（11:51 / 12:05 / 12:08 / 12:22 ET，初步定价补充，例行）。
- **无持仓公司新申报，无 8-K，无其他股票池标的命中。**

### 3. 盘中突发提示
- 持仓侧：**SPCX** 跌破 170 美元评论 + 乌克兰 Starlink 限制；**INTC** 当日跌约 4.24%（媒体口径）、芯片链承压，无新公告；**IBKR** 明天盘后财报；**NOK** 无新料。均无 8-K。
- 选股侧：**CRWV 债券收益率近 15% 股价大跌**；AAPL 重回 5 万亿；NFLX 裁员续；JPM 去银行化报告。
- 宏观：**霍尔木兹沉船 + 伊朗威胁美舰、阿美设施遭袭**；Fink 数据中心；MS 财报超预期；Burry 看空。
- 降级说明：Gateway 断线 → 持仓为 10/10 快照；Mac mini 离线；关注 live 暂不可用（种子 NOK）。Finnhub 已恢复。

---
来源：Finnhub、SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-14 13:38 ET（01:38 HKT 10/15）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级）
时间窗（美东）：**2026-10-14 12:36 – 约 13:38 ET**（港时 00:36 – 01:38 HKT 10/15；接上一档终点 ≈ 12:36 ET）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ✅ **MacBook 在线**，引擎监听 **8787**，但 **IB Gateway 断线**（4001 未监听；`/assistant/v1/positions` 返回空）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；❌ Mac mini 离线
- ✅ **Finnhub**：69 次调用全部 200（429 ×0）；本窗 general 4 条、个股命中 12 只（多为 ChartMill 共现盘中综述，实质事件见 RSS/补充）
- SEC EDGAR ✅：12:36 ET 起申报，**67/67 读取成功**，本窗 **4** 份（全部 **JPM 424B2** 例行定价补充；**无 8-K**；持仓四标的 **0** 命中）
- 公开 RSS ✅：CNBC Top 14；Economy 1；Markets 1；Tech 2；Fed press_all 0
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）、Google News（SPCX/INTC/NOK/IBKR/Hormuz/CRWV）、WebSearch 核对

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。关注面板 live **暂不可用**（symbols=[]；沿用种子 NOK）。

### 1. 宏观
1. **霍尔木兹（续·新进展）**：Reuters/Finnhub 约 **13:22 ET**「两艘船在霍尔木兹附近遭弹体击中后沉没、袭击激增」（上一档已报单艘集装箱船沉没与伊朗威胁，本窗只记「双船沉没」升级）；GNews 约 **13:20 ET** 另有胡塞袭击阿美设施与利雅得机场口径。能源选股（XOM/CVX/COP/MPC）相关。
2. **OpenAI 基建人事**：CNBC 约 **13:25 ET**「Sachin Katti 将卸任基础设施职务、留任顾问」；媒体称前 xAI 的 Uday Ruddarraju 接手基建/算力（含 Stargate）（[CNBC](https://www.cnbc.com/2026/10/14/openais-sachin-katti-to-leave-infrastructure-role-stay-on-as-advisor.html)）。
3. **美银（续）**：CNBC/Yahoo 约 **12:49–12:58 ET** 再挂「跌约 **7–8%**、收入不及预期 + 约 **12 亿美元**监管和解计提」盘中跟进（早盘档已详写，本窗不展开）（[CNBC](https://www.cnbc.com/2026/10/14/bank-of-america-bac-q3-2026-earnings.html)）。
4. **通胀/债市评论**：CNBC 约 **13:20 ET**「高通胀成美国『既成事实』」；盘中综述称热通胀压制科技股（Fool/Yahoo 约 12:41–12:54 ET）。Fannie Mae **上调 2027 房贷利率预期**续挂（约 13:08 ET，11:41 档已报，不展开）。Fed press_all 本窗 **0**。
5. **芯片设备侧写**：CNBC Investing Club 约 **13:04 ET**「『shrink 之力』——芯片厂离不开的约 **250 亿美元**量级公司」导览（ASML 光刻语境；ASML 不在本池）。
6. **默沙东**：Finnhub/CNBC 约 **13:24 ET**「Merck CEO 称预期突破性癌症疫苗将更快量产」。MRK 在选股。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· Stocktwits/Yahoo 约 **13:19 ET**「Starship 扩张叙事下 Raymond James **重申 800 美元**目标价」；Fool 约 **13:20 ET**「SpaceX 对苹果股东『好坏参半』」评论稿。GNews：13F 增持披露、Seeking Alpha「对 AT&T/Verizon/T-Mobile 威胁」问答。**不复述**上一档跌破 170 / 乌克兰 Starlink。EDGAR **无** SPCX 申报。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· TheStreet/Yahoo 约 **13:17 ET** 再挂 CEO Lip-Bu Tan「中国『够用』模型靠价格取胜」言论（原发言约 10/12 新加坡 DBS 面板，本窗为转载）。Fool「2027 前买 Intel 三理由」评论稿。本窗**无**新公司公告，EDGAR 无新申报；**不复述**上一档当日跌约 4.24%。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· MarketBeat 约 **13:12 ET**「Generate Investment Management 新建持仓」13F 类披露；无经营实质新稿。EDGAR 无。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· 本窗实质新稿仍 **0**（仅加密货币推广稿连带提及）；**三季报仍定 10/15 盘后**。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV** · **续**：CNBC Markets 约 **13:10 ET**「交易员涌入 CoreWeave『泡沫看跌期权』，新云股跳水」；Yahoo 约 **13:06 ET**「Gartner AI 展望拖累 CRWV/新云」；盘中综述称股价再挫约 **15–16%**、债收益率近 15%（上一档已报债近 15%，本窗补看跌期权与 Gartner 角度）（[CNBC Tech/Markets](https://www.cnbc.com/2026/10/14/coreweave-stock-bond-yields-ai-debt.html)）。
6. **【选股】MRK** · CEO 癌症疫苗量产预期（见宏观 6）。
7. **【选股】NFLX** · 裁员约 6% 续挂（Yahoo 约 13:11 ET），**不展开**上一档已写内容。
8. **【选股】MSFT** · Maia 300 AI 芯片 rollout 收益评论（Yahoo 约 13:09 ET）。
9. **【选股】GOOGL** · Gemini 4 Argon 会计基准「最准/最稳」稿（约 13:15 ET）；Berkshire Alphabet 仓位评论稿共现。
10. **【选股】META** · Cathie Wood 买入约 **1,730 万美元** META（TheStreet 约 12:47 ET）。
11. **【选股】TSM / AMD / NVDA / AMAT** · TSMC 营收/Terafab 与德州议题前瞻（约 13:00 ET）；Broadcom/台积电评论共现；AMAT vs INTC 对比稿。
12. **【选股】UNH** · 「大行上调目标、称三个月大跌后或有约 40% 空间」评论（247wallst 约 12:45 ET）。
13. **【选股】CEG / VST / TLN** · 核能+AI 需求对照评论（约 12:41 ET）。
14. **【选股】JPM** · 大行对照/「比 JPM 更有上行」视频评论；EDGAR 424B2 ×4 例行。
15. **【选股】AAPL / WMT / COST / CVX** · 多为共现评论；AAPL 5 万亿叙事**不复述**。
16. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（12:36 ET 起，67/67）
- **JPM**：424B2 ×4（13:05 / 13:29 / 13:29 / 13:32 ET，初步定价补充，例行）。
- **无持仓公司新申报，无 8-K，无其他股票池标的命中。**（上一窗 JPM 票据不重复）

### 3. 盘中突发提示
- 持仓侧：**SPCX** RJ 重申 800 目标/Starship 扩张评论稿；**INTC** CEO 中国模型言论转载、无新公告；**IBKR** 仍明天盘后财报；**NOK** 仅 13F 类。均无 8-K。
- 选股侧：**CRWV 续跌 + 泡沫看跌期权 + Gartner 角度**；MRK CEO 疫苗；OpenAI 基建人事（板块相关）；META Cathie 买入。
- 宏观：**霍尔木兹双船沉没升级**；美银跌约 7–8%（罚金+交易收入不及预期）；通胀「既成事实」评论；ASML「shrink」导览。
- 降级说明：Gateway 断线 → 持仓为 10/10 快照；Mac mini 离线；关注 live 暂不可用（种子 NOK）。Finnhub 正常。

---
来源：Finnhub、SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebSearch。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-14 14:41 ET（02:41 HKT 10/15）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级）
时间窗（美东）：**2026-10-14 13:38 – 约 14:41 ET**（港时 01:38 – 02:41 HKT 10/15；接上一档终点 ≈ 13:38 ET）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ✅ **MacBook 在线**，引擎监听 **8787**，但 **IB Gateway 断线**（4001 未监听；`/assistant/v1/positions` 返回空）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；❌ Mac mini 离线
- ✅ **Finnhub**：69 次调用全部 200（429 ×0）；本窗 general **0** 条、个股命中 **15** 只（多为 ChartMill/基金月报/盘中综述共现，实质事件见 RSS/补充）
- SEC EDGAR ✅：13:38 ET 起申报，**67/67 读取成功**，本窗 **11** 份（**JPM** 424B2 ×9 + FWP ×1 例行；**WMT** Form 144 ×1；**无 8-K**；持仓四标的 **0** 命中）
- 公开 RSS ✅：CNBC Top 7；Economy 0；Markets 1；Tech 1；Fed press_all 0
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股 36 只）、Google News（SPCX/INTC/NOK/IBKR/Hormuz/CRWV）、WebFetch/WebSearch 核对（CNBC、Fool、TipRanks/Bloomberg 转述）

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。关注面板 live **暂不可用**（symbols=[]；沿用种子 NOK）。

### 1. 宏观
1. **加息押注再抬升 + 纳指扩大跌幅（新进展）**：CNBC Investing Club 约 **14:41 ET** 称纳指尾盘前跌约 **2%**、标普跌逾 **1%**；CME FedWatch 显示 10 月会议加息 25bp 概率约 **37%**（周二约 22%、一周前约 18%）；资金转向医疗、必选消费防御板块；债收益率早盘急升后略回落（[CNBC](https://www.cnbc.com/investingclub/2026/10/14/ai-infrastructure-stocks-tumble-heres-a-few-reasons-for-the-sell-off-.html)）。IBD 约 **14:26 ET** 同题「纳指跌 2%、Exxon 突破」。热 CPI 数字（同比 3.7%）前几档已写，不复述。
2. **半导体七连跌**：同稿称 SOXX 当日再跌约 **4%**，**连跌 7 个交易日**、累计近 **12%**，为 2025 年 5 月以来最长；Yahoo 约 **13:43 ET**「芯片股约 1 万亿美元市值蒸发」、UBS 称属「预期再校准」。同稿提示 **Anthropic** 预计当日向机构投资者披露最新财务数据。
3. **霍尔木兹（续）**：NYT 约 **14:20 ET**「海峡袭船事件急剧升级」；CNBC 约 **14:18 ET** 再挂集装箱船沉没稿；胡塞袭击阿美总部、油价走高类转载约 **14:01–14:20 ET**（上一档已报双船沉没与阿美遇袭，本窗只记「升级」延续，无新的单一事件）。
4. **美联储人事/政治**：CNBC 约 **14:02 ET**「Lisa Cook 律师质疑特朗普委员会公正性，总统称她是『当然的反对票』」（[CNBC](https://www.cnbc.com/2026/10/14/lisa-cook-trump-committee-hearing.html)）。Fed press_all 本窗 **0**。
5. **其他**：CNBC 约 **14:43 ET**（窗边）特朗普将就「禁止 MS NOW/CNN/Politico 进白宫」被法院阻止一事上诉；社安 2027 COLA 3.6% 再挂（约 13:54 ET，前几档已报）。
6. **明日日程**：周四盘前 TSMC、Schwab、BNY、Prologis 等财报；9 月零售销售与 PPI（CNBC）；Investing.com 约 **14:07 ET** 列出周四发布名单含 **Interactive Brokers**。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续（以色列工厂爆炸后续细节）**：Fool 约 **14:12 ET**（Yahoo/GNews 约 14:16–14:37 ET 转载）称 Kiryat Gat 工厂爆炸约 3 人重伤，当地警消初步怀疑**气瓶爆炸**、起因仍在调查，火已扑灭，正排查危化品泄漏，**无恐袭证据**（[Fool](https://www.fool.com/investing/2026/10/14/why-intel-stock-hit-the-skids-on-wednesday/)）。爆炸本身盘前已报；本窗**无 Intel 公司公告**，EDGAR 无新申报。另有 Trefis「创纪录营收增长」、TradingView「涨 175% 后是否已定价」评论稿。
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· CNBC Pro 专栏约 **13:43 ET**：Capital Wealth Planning 的 Kevin Simpson 称其组合在约 **161 美元**加仓（此前约 121 美元买入），文中援引 Q2 连接业务收入同比约 **+66%**、AI 业务收入约 **25.6 亿美元**、上半年资本开支约 **285 亿美元**（vs 经营现金流约 35 亿），并称股价约 **154 美元**、较 52 周高点 225.64 低约 32%（[CNBC](https://www.cnbc.com/2026/10/14/spacex-stock-starlink-ai-buying-more.html)）。GNews 约 **13:50 ET** TradingView「SpaceX 下跌，Musk 轨道数据中心计划或改变增长叙事」评论。**不复述**跌破 170 / 乌克兰 Starlink / RJ 800 目标。EDGAR **无** SPCX 申报。
3. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· 本窗实质新稿 **0**；Investing.com 周四财报名单再确认（**三季报 10/15 盘后**口径不变）。
4. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· 本窗 Yahoo/GNews/Finnhub **0** 条。EDGAR 无。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV** · **新进展**：Bloomberg 引 CEO **Michael Intrator** 内部邮件（约 **13:43–14:04 ET** 多家转述）：对融资、销售和 backlog 有信心，backlog「**足以覆盖**」债务义务，称其他 IPO 推迟「渗入」了 CoreWeave 叙事、市场「**非理性**」（[TipRanks/TheFly](https://blog.tipranks.com/coreweave-ceo-says-backlog-more-than-supports-debt-obligations-bloomberg-says-thefly-news/)）。Stocktwits 约 **14:10 ET**：Gartner 预测约 **80%** 新云市场到 2030 年将消失，CRWV/NBIS/IREN 同跌。CNBC 约 **14:23 ET** 再挂「跌约 15%、债收益率近 15%」（前档已报，不复述）。
6. **【选股】NBIS** · 随 Gartner 新云预测与 CRWV 同跌（GuruFocus 约 14:17 ET）。
7. **【选股】MU** · 247wallst 约 **14:01 ET**「SK 海力士跌约 5%、Micron 跌约 3%，中国 CXMT 瞄准服务器内存」（CXMT 叙事前档已报，本窗为盘中幅度更新）。
8. **【选股】GEV** · CNBC Investing Club 称 GE Vernova 为其组合当日最大拖累之一（AI 基建/资金成本叙事）。
9. **【选股】NVDA** · Synopsys 采用 NVIDIA CUDA-X 与 cuPotential 库用于 AI 芯片制造流程（Yahoo 约 14:15 ET）。
10. **【选股】MSFT** · Marvell 与 Microsoft、Oracle 组建 OCP 服务器芯片安全工作组（Yahoo 约 14:17 ET）；Trefis「新高」评论稿。
11. **【选股】AMZN** · 约 **3.095 亿美元**消费者集体诉讼和解、部分用户可获赔（Yahoo 约 13:48 ET）。
12. **【选股】WMT / COST** · 247wallst 约 **14:06 ET**「通胀数据推动资金转向防御，Walmart 涨约 3%」；EDGAR：WMT 高管 Latriece Watkins 提交 **Form 144**（拟售 5,000 股、约 57.5 万美元，来源为限制性股票归属）。
13. **【选股】XOM** · IBD「Exxon 突破」盘中综述（约 14:26 ET）。
14. **【选股】DELL** · 「Dell 下跌」再挂（Barclays 下调前档已报，不复述）。
15. **【选股】NFLX** · 裁员约 1,000 人续挂（约 13:45–14:05 ET），**不展开**。
16. **【选股】GOOGL / META / AAPL / V / TSLA / AMD / LLY / AEP** · 多为基金月报、活跃股列表、板块综述共现；无事件级新稿。
17. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（13:38 ET 起，67/67）
- **JPM**：424B2 ×9（13:42 / 13:45 / 13:51 / 14:00 / 14:02 / 14:07 / 14:11 / 14:17 / 14:42 ET）+ FWP ×1（14:09 ET），结构化票据定价补充，例行（上一窗 JPM 票据不重复）。
- **WMT**：Form 144 ×1（13:59 ET，高管拟售限制性股票归属所得股份）。
- **无持仓公司新申报，无 8-K。**

### 3. 盘中突发提示
- 持仓侧：**INTC** 以色列 Kiryat Gat 工厂爆炸续报（疑气瓶、无恐袭、火已灭，公司无新公告）；**SPCX** 仅 CNBC Pro 专栏加仓观点与轨道数据中心评论；**IBKR** 仍明天盘后财报；**NOK** 无。均无 8-K。
- 选股侧：**CRWV CEO 发邮件称 backlog 足以覆盖债务、市场非理性**；Gartner 新云 80% 消失预测拖累 CRWV/NBIS；存储股（MU）因 CXMT 续跌；WMT 防御资金流入。
- 宏观：**10 月加息概率升至约 37%**（CME FedWatch）、纳指跌约 2%；**SOXX 七连跌近 12%**；霍尔木兹袭船急剧升级（续）；Lisa Cook 听证政治化；明日 PPI/零售销售 + TSMC/Schwab/IBKR 财报。
- 降级说明：Gateway 断线 → 持仓为 10/10 快照；Mac mini 离线；关注 live 暂不可用（种子 NOK）。Finnhub 正常。

---
来源：Finnhub、SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch/WebSearch。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-14 15:36 ET（03:36 HKT 10/15）· 定时 · 盘中新闻

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日最后一档盘中，收盘 16:00 ET）
时间窗（美东）：**2026-10-14 14:41 – 约 15:36 ET**（港时 02:41 – 03:36 HKT 10/15；接上一档终点 ≈ 14:41 ET）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ✅ **MacBook 在线**，引擎监听 **8787**，但 **IB Gateway 断线**（4001 未监听；`/assistant/v1/positions` 返回 `positions=[]`）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；❌ Mac mini 离线
- ✅ **Finnhub**：69 次调用全部 200（429 ×0）；本窗 general **2** 条、个股命中 **0** 只（公司新闻本窗时间过滤无命中；实质事件见 RSS/补充）
- SEC EDGAR ✅：14:41 ET 起申报，**67/67 读取成功**，本窗 **11** 份（**JPM** 424B2 ×7 + 424B3 ×3 例行；**OKLO** Form 144 ×1；**无 8-K**；持仓四标的 **0** 命中；上一窗 JPM/WMT 不重复）
- 公开 RSS ✅：CNBC Top 9；Economy 0；Markets 3；Tech 2；Fed press_all 0
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）、Google News（SPCX/INTC/NOK/IBKR/Hormuz/CRWV）、WebFetch/WebSearch 核对（CNBC、Bloomberg 转述、SEC Form 144、MarketBeat）

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。关注面板 live **暂不可用**（symbols=[]；沿用种子 NOK）。

### 1. 宏观
1. **AI 基建尾盘续砸（新进展）**：CNBC 约 **15:04 ET** 更新称 **CRWV** 股债双杀、2032 年 9.625% 债 YTM 约 **14.8%**、2031 年 9.75% 债约 **14.9%**；稿中援引盘中跌幅约 **16%**；同稿称 **ORCL** 约跌 **9%**、**NBIS** 约 **11%**、**DELL** 近 **12%**，纳指约跌 **1.4%**（[CNBC](https://www.cnbc.com/2026/10/14/coreweave-stock-bond-yields-ai-debt.html)）。CNBC Markets 约 **15:03 ET**「交易者涌入 CRWV『泡沫看跌期权』」。前日加息押注/SOXX 七连跌前档已写，不复述。
2. **霍尔木兹（新进展）**：CNBC 约 **15:22 ET**「霍尔木兹集装箱船沉没，伊朗加码袭击」；新加坡海事港口局确认注册船 **GFS Pride** 遭不明投射物击中起火后**已沉没**、21 名船员全部安全撤离；同组 **GFS Giselle** 船体受损后抵安全锚地（BBC/Al Arabiya/WaPo 同日转述）。前档「双船沉没升级」基础上，本窗落锤 Pride 沉没确认。
3. **OCC「去银行化」报告**：CNBC 约 **14:51 ET** 称财政部货币监理署审查九家最大国民银行（含 **JPM**/BofA/Citi 等），称均存在可让政治/宗教/社会因素影响开户的「声誉风险」政策；审查约 10 万投诉、约 42 万页材料；未当日宣布罚款（[CNBC](https://www.cnbc.com/2026/10/14/treasury-banks-debanking-trump-reputation-risk.html)）。
4. **防御资金 / 伯克希尔连涨**：CNBC 约 **14:56 ET** 称 Berkshire Class A 有望录得**连续第 10 个交易日上涨**（若收盘确认，为 2018 年 1 月以来首次 10 连阳）；稿中提及 Abel 接任后现金配置、对 Bending Spoons 追加约 **3.3 亿美元**、Lennar 持股升至逾 **13%**（[CNBC](https://www.cnbc.com/2026/10/14/berkshire-hathaway-stock-winning-streak.html)）。CNBC 约 **15:10 ET**「10 年期美债收益率回落，交易员展望周四经济数据」。
5. **其他**：CNBC 约 **14:48 ET**「美银雇约 1,000 名承包商修补 Anthropic Mythos 暴露的软件漏洞」；约 **15:01 ET** 特朗普就禁止 MS NOW/CNN/Politico 进白宫被法院阻止一事上诉（窗边续）。Fed press_all 本窗 **0**。
6. **明日日程**：周四 PPI、零售销售；盘前 TSMC/Schwab 等；**Interactive Brokers 三季报约 16:00 ET 盘后发布、电话会约 16:30 ET**（MarketBeat/公司新闻稿口径不变）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续（以色列工厂）+ 产品评论**：GNews/Globe and Mail 约 **14:54 ET** 再挂 Fool「为何 Intel 周三走弱」气瓶爆炸稿（细节前档已写）；GuruFocus 约 **15:03 ET**「股价约跌 2.7%，尽管 350 瓦推理 GPU 进入客户测试」；Simply Wall Street 约 **15:12 ET**「新 AI 芯片需证明什么」评论。**无 Intel 公司新公告**，EDGAR 无新申报。
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· Barron's/Yahoo 约 **14:50 ET**「SpaceX 下跌，是 CoreWeave 死亡螺旋」（把 SPCX 拖累与 CRWV 债慌叙事并提）；TradingKey 约 **15:15 ET** 称 SPCX 当日约跌 **3.28%** 并列举驱动因素；Musk 对 Chamath 晒出的 CRWV 债收益率图回「yikes」（CNBC 同稿）。**不复述**跌破 170 / RJ 800 / CNBC Pro 161 加仓。EDGAR **无** SPCX 申报。
3. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· 本窗实质新稿 **0**；MarketBeat/公司口径再确认：**Q3 2026 于 10/15 盘后约 16:00 ET 发布，电话会约 16:30 ET**；共识 EPS 约 **0.67**、营收约 **18.3–18.6 亿美元**量级（只记事实）。Yahoo 约 15:12 经纪同业 Robinhood 评论稿非 IBKR 本体新闻。
4. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· 本窗 Yahoo/GNews/Finnhub **0** 条。EDGAR 无。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV** · **尾盘新进展**：CNBC 约 **15:04 ET** 全文更新债收益率约 14.8%/14.9%、股约跌 16%；Bloomberg/BI/Yahoo 约 **15:10–15:21 ET**「收益率触及/超过 15%、债进入困境区」；CNBC Markets 约 **15:03 ET**「泡沫看跌期权」涌入；Quartz 约 **15:35 ET** 再挂 CEO Intrator 备忘录称抛售「非理性」、backlog「足以覆盖」债务（前档已报邮件主旨，本窗补债价与期权侧）。**不复述** Gartner 80% 新云预测。
6. **【选股】NBIS / DELL** · 随 AI 债慌同跌（CNBC 称约 11% / 近 12%）。
7. **【选股】ORCL** · 非池内核心，但同稿称约跌 9%、2032 年 6.25% 债 YTM 约 7.24%，作板块背景。
8. **【选股】BRK.B / BRK** · 见宏观「10 连阳」条（公司侧）。
9. **【选股】MU** · Yahoo 约 **14:49 ET**「Musk 称 Micron 在存储上是『聪明之举』，股价仍跌」评论。
10. **【选股】NFLX** · Axios/Yahoo 约 **14:58–15:24 ET** 再挂裁员约 1,000 人，**不展开**。
11. **【选股】WMT / COST** · Yahoo 约 **15:34 ET**「防御股突破」盘中综述（窗边）。
12. **【选股】OKLO** · EDGAR **Form 144**（15:26 ET）：高管 **Alexandra Renner** 拟售 Class A **688** 股、约合 **21,155** 美元，来源为 **10/13 限制性股票归属**，经纪 Fidelity（[SEC](https://www.sec.gov/Archives/edgar/data/1849056/000195917326007371/0001959173-26-007371-index.htm)）。
13. **【选股】JPM** · 本窗仅例行 424B2/424B3 票据补充；OCC 去银行化报告点名含 JPM 子品牌 WePay 案例（见宏观）。
14. **【选股】AMZN / MSFT / AAPL / NVDA / CEG** · 多为 AI 基建/评论共现或旧闻改挂（OpenAI 基建人事：前 xAI 高管 Uday Ruddarraju 掌舵算力、Sachin Katti 卸任续挂）；无本窗事件级新申报。
15. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（14:41 ET 起，67/67）
- **JPM**：424B2 ×7（14:42 / 14:48 / 15:10 / 15:18 / 15:20 / 15:30 / 15:33 ET）+ 424B3 ×3（15:02 / 15:07×2 ET），结构化票据定价/补充，例行（上一窗 JPM 票据不重复）。
- **OKLO**：Form 144 ×1（15:26 ET，高管拟售限制性股票归属所得股份，约 688 股 / ~2.1 万美元）。
- **无持仓公司新申报，无 8-K。**

### 3. 盘中突发提示
- 持仓侧：**INTC** 以色列工厂续报+推理 GPU 测试评论，公司仍无新公告；**SPCX** 被 Barron's 等与 CRWV 债慌并提、TradingKey 称约跌 3.28%；**IBKR** 仍明天盘后财报；**NOK** 无。均无 8-K。
- 选股侧：**CRWV 债 YTM 约 14.8–15%、股约跌 16%、泡沫看跌期权**；NBIS/DELL/ORCL 同跌；OKLO Form 144；Berkshire 有望 10 连阳。
- 宏观：**GFS Pride 霍尔木兹沉没确认**；OCC 九大行「去银行化」报告；AI 债慌尾盘延续；10 年期收益率回落、明日 PPI/零售+IBKR 财报。
- 降级说明：Gateway 断线 → 持仓为 10/10 快照；Mac mini 离线；关注 live 暂不可用（种子 NOK）。Finnhub 正常（公司新闻本窗 0 命中，以 RSS/补充为准）。

---
来源：Finnhub、SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch/WebSearch。只读，不下单，不含买卖建议。
