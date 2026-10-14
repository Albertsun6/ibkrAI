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
