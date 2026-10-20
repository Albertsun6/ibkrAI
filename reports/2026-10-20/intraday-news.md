# 盘中新闻 · 2026-10-20（#134 · 模式：盘中定时 · 部分降级）

接盘前指针：`premarket_news_window_et` ≈ 2026-10-19T09:35 / 2026-10-20T09:30；报告 `reports/2026-10-20/premarket-news.md`（commit `cbc0abe`）；今日盘中已出**第一档**（约 10:38 ET，commit `b69d13b`）、**第二档**（约 11:41 ET，commit `3043f7f`）、**第三档**（约 12:34 ET，commit `853513d`）、**第四档**（约 13:40 ET，commit `72c6fb0`）、**第五档**（约 14:39 ET，commit `733469e`）；本节为**第六档**置顶追加。

## 盘中 · 2026-10-20 约 15:39 ET（03:39 HKT 10/21）· 定时 · 盘中新闻 · 第六档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日第六档盘中；slot=`sixth ~15:39 ET / 03:39 HKT 10/21`）
时间窗（美东）：**2026-10-20 14:39 – 约 15:39 ET**（港时 02:39 HKT 10/21 – 03:39 HKT 10/21；接今日第五档 `intraday_news` 终点 ≈ 14:39 ET；接近收盘/盘后前）
触发：`2026-10-20T19:39:42.407Z`
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK**（`/tmp/asst_get.py`）但 Gateway **disconnected** → `positions=[]` → 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股/关注复用种子（`universe.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：14:39 ET 起申报，**67/67 读取成功**，本窗 **5** 份（**JPM 424B2 ×5**；**无 8-K / 无 Form 144 / 无 FWP**；持仓四标的 **0** 命中；前五档已报 JPM 424B2/FWP、OKLO 144 **不复述**）
- 公开 RSS ✅：CNBC Top 8；Markets 0；Tech 1；Economy 1；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）、Google News（SPCX/INTC/油价/收盘段/Fed）、WebFetch 核对 CNBC SPCX 财报直播页（更新约 **15:24 ET**）与 CNBC 盘中直播（约 **15:29 ET**）、WebSearch（Reuters/CNBC/Yahoo 等口径）

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。**关注列表暂不可用**（面板 follow=0；引擎 watch=NOK live）。

### 1. 宏观
1. **收盘前段：道指蓝筹续强，口径从「+500」收窄至约 +400～+470（续/刷新）**：第五档已记 AP 约 13:48 道约 **+539**、CNBC 约 14:34「+500 点」/约 **+514**。本窗 CNBC 盘中直播约 **15:29 ET** 标题「Dow jumps **400** points…」；正文道约 **+471（+0.9%）**、标普约 **+0.3%**、纳约 **+0.1%**；WTI 约 **−不到 1% 至 ~$103**/Brent 约 **−1% 至 ~$108**。Reuters 收盘口径（Euronext 转载）道约 **+490.46（+0.94%）至 52,453.89**、标普约 **+0.4% 至 7,721.27**、纳约 **+0.2% 至 26,484.11**（稿时间偏收盘后，作对照）。只记来源数字，不调和。
2. **油价续跌 / 中东外交预期（续）**：CNBC Top 约 **15:40**「Oil prices fall as traders hope for diplomatic progress in Middle East」；油价稿 WTI 约 **−0.9% 至 $102.75**/Brent 约 **−1% 至 $108.31**（自盘中高位回落）。航空股受益油价回落题头（Benzinga 约 14:42，跨窗边界）。
3. **住房 / 利率敏感叙事（续）**：CNBC Top/Economy 约 **15:28**「Housing is flashing warning signs…」；WSJ 约 **14:51**「Treasury Yields Fall on String of Weak Housing Data」。早盘住房开工 −5.2% / pending 低点前档已报，本窗不复述细节。Fed press_all 本窗 **0**。
4. **板块与个股异动（收盘前）**：CNBC 约 15:20 口径：标普 414 涨 / 89 跌；医疗约 **+2%**、房地产近 **+2%**/公用事业 **+1%+** 领涨；通信/科技/能源偏弱。NFLX 盘前约 **−1%+** 等待盘后财报（CNBC 约 15:29 段）；GM 财报题头约 **15:07**（窄指引/通胀成本叙事）；Boeing 获 FAA 737 Max 10 批准约 **15:38**（非股票池核心，记宏观噪声）。
5. **财报日历（临近盘后）**：SPCX / NFLX **今日盘后仍未出**；CNBC SPCX 直播约 **15:24** 再更（「ahead of the report」）；webcast 仍约 **16:30 ET**。TSLA / META 周三。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静（续）**：Yahoo/GNews **0**；**无新 EDGAR**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **媒体续、无新 8-K（续）**：GNews FXLeaders「INTC Stock Revives on JPMorgan Intel Upgrade…」（约 **15:12**）；Yahoo 本窗 **0**。本窗**无新 Kiryat Gat / CXMT 8-K**、无公司新公告。**无新 EDGAR**。前档芯片链综述不复述细节。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **静（续等 10/22）**：Yahoo/GNews **0**；**无新 6-K**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续（盘后三季报前瞻再升温；财报尚未发布）**：CNBC [Q3 直播页](https://www.cnbc.com/2026/10/20/spacex-spcx-earnings-live-updates-q3-2026html.html) 约 **15:24 ET** 更新：「Here's why analysts are bullish ahead of the report」；LSEG 共识仍约 **$12.72B / $0.13**；StreetAccount AI 约 $6.47B / connectivity 约 $4.84B / space 约 $1.41B；页内记股价约 **$147.50**。Yahoo 直播覆盖约 **15:06**「AI Wins, Starlink Growth, Starship Plans」。GNews：股价约 **$148** 前瞻（FXLeaders 约 **15:32**）、Louisiana 养老基金新建仓题头（约 **14:53**）、Deutsche Bank 维持 Buy（约 **15:05**）、赠股 catch 续（约 **15:00**）。**EDGAR 无** SPCX；**三季报仍未出**（约 16:00+ ET / webcast 16:30 ET）。注：第三方「Listen to the call」题头仅为前瞻链接，**不记为已发布**。

#### 选股 / 关注命中（摘要）
5. **【选股】NVDA / AMZN / MU / AMD / CRWV / ASML** · Amazon 增购 Nvidia 硬件传闻（Yahoo 约 15:29）；MU/记忆体周期题头；CRWV「Big Short」WeWork 类比约 15:12；Neocloud 压力叙事续。
6. **【选股】LLY / META / NFLX / AAPL / TSLA** · RBC 医疗 overweight 题头（约 15:27）；META 周三 AI 开支前瞻；NFLX 盘前约 −1% 等盘后；AAPL UBS 毛利率压力题头（约 14:46）。
7. **【选股】JPM** · EDGAR 本窗仅例行 **424B2 ×5**（结构化票据定价补充；前五档大量 424B2/FWP 已过滤）。
8. **【选股】V / GOOGL / TSM** · Yahoo 个股 RSS 有产品/板块题头（非突发 8-K）。
9. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（14:39 ET 起，67/67）
- **JPM**：424B2 ×5，例行（约 14:39–15:01 ET）。
- **无持仓公司新申报，无 8-K，无 Form 144，无 FWP。**（前五档 JPM 大量 424B2/FWP / OKLO 144 已报，不复述）

### 3. 盘中突发提示
- 持仓侧：**SPCX** 盘后财报前瞻在约 15:24 再度升温（分析师偏多直播+股价/机构题头），**财报仍未出**；**INTC** 媒体续（JPM 调升叙事）、无新 8-K；**IBKR/NOK** 无新硬公告（NOK 续等 10/22）。
- 选股侧：NVDA/AMZN AI 硬件传闻；医疗续强；NFLX 盘前偏弱等盘后；CRWV 信用/隐喻压力题头。
- 宏观：收盘前道指约 +400～+470 点口径（CNBC 15:29）；油价外交预期续跌；住房警告+收益率下行；Fed 本窗无官方稿。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（种子 NOK）。
- 区间可手动重跑；下一关注点：**SPCX / NFLX 今日盘后**发布（webcast SPCX 约 16:30 ET）。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch/WebSearch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-20 约 14:39 ET（02:39 HKT 10/21）· 定时 · 盘中新闻 · 第五档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日第五档盘中；slot=`fifth ~14:39 ET / 02:39 HKT 10/21`）
时间窗（美东）：**2026-10-20 13:40 – 约 14:39 ET**（港时 01:40 HKT 10/21 – 02:39 HKT 10/21；接今日第四档 `intraday_news` 终点 ≈ 13:40 ET）
触发：`2026-10-20T18:39:32.070Z`
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK**（`/tmp/asst_get.py`）但 Gateway **disconnected** → `positions=[]` → 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股/关注复用种子（`universe.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：13:40 ET 起申报，**67/67 读取成功**，本窗 **26** 份（**JPM 424B2 ×26**；**无 8-K / 无 Form 144 / 无 FWP**；持仓四标的 **0** 命中；前四档已报 JPM 424B2/FWP、OKLO 144 **不复述**）
- 公开 RSS ✅：CNBC Top 9；Markets 1；Tech 1；Economy 1；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）、Google News（SPCX/INTC/油价/Fed/芯片）、WebFetch 核对 CNBC SPCX 财报直播页（更新约 **13:57 ET**）、WebSearch（AP/Reuters/CNBC/Yahoo 等口径）

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。**关注列表暂不可用**（面板 follow=0；引擎 watch=NOK live）。

### 1. 宏观
1. **午后段：道指蓝筹续强，约 +500～+540 点口径仍在（续/刷新）**：第四档已记 Reuters 约 12:06 道约 **+502（+0.97%）**、CNBC 约 13:24「+500 点」。本窗 AP 约 **13:48 ET（1:48 p.m.）**：道约 **+539（+1%）**、标普约 **+0.4%**、纳约 **+0.2%**；CNBC Top RSS 约 **14:34**「Dow jumps 500 points as solid earnings, falling crude oil stir rebound」；CNBC 直播页约 **14:34** 更新口径道约 **+514（+1%）**/标普约 **+0.4%**/纳约 **+0.2%**。只记来源数字，不调和。
2. **油价续跌 / 中东外交预期（续）**：CNBC 直播：WTI 约 **−1% 至 ~$103**/Brent 约 **−1% 至 ~$108**；Reuters 另口径 WTI 约 **−0.89% 至 $102.74**/Brent 约 **−1.2% 至 $108.23**（午后时段稿）。油价回落继续支撑蓝筹。
3. **住房 / 利率敏感叙事（新时间戳）**：CNBC Top/Economy 约 **14:03**「Housing is flashing warning signs just as the Fed weighs more interest rate hikes」；早盘住房开工 −5.2% / pending home sales 低点前档已报，本窗不复述细节。Fed press_all 本窗 **0**。
4. **板块与个股异动（续）**：医疗避险/healthcare 突破叙事续（CNBC Markets 约 **14:25**）；Eli Lilly 前档约 +4.7%～+5% 续强口径仍在媒体盘中综述；NFLX 交易员「drama may be coming to an end」前瞻（CNBC 约 **14:10**）；Qnity 获 Apple iPhone 业务题头（CNBC 约 **14:09**）。芯片午后媒体口径分化（部分稿记芯片回软/轮动至价值，Yahoo/GNews「Chip Stocks Sell Off…」约 14:11；另有早中段回升稿）。
5. **财报日历（续升温）**：SPCX / NFLX **今日盘后仍未出**；UAL 盘后；TSLA / META 周三。CNBC SPCX 直播约 **13:57** 再更（「ahead of the report」）；Musk 赠股「catch」评论约 **14:36**。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静（续）**：Yahoo/GNews **0**；**无新 EDGAR**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **媒体续、无新 8-K（续）**：Yahoo「Not Even Rumors of a Big China Chip Purchase Can Lift Nvidia Stock」（约 **14:21**，芯片链综述命中）；GNews MarketBeat 机构增持题头（约 **14:10**）。本窗**无新 Kiryat Gat 8-K**、无公司新公告。**无新 EDGAR**。前档 CXMT/JPM 调升叙事不复述细节。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **静（续等 10/22）**：Yahoo **0**；GNews 2 条为挪威克朗「NOK」误匹配（Arctic/DNB、Aker）；**无新 6-K**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续（盘后三季报前瞻再升温；财报尚未发布）**：CNBC [Q3 直播页](https://www.cnbc.com/2026/10/20/spacex-spcx-earnings-live-updates-q3-2026html.html) 约 **13:57 ET** 更新：「Here's why analysts are bullish ahead of the report」；LSEG 共识仍约 **$12.72B / $0.13**；StreetAccount AI 约 $6.47B / connectivity 约 $4.84B / space 约 $1.41B。Yahoo：关键数字前瞻（约 **14:25**）、「Stock Turns Higher Ahead of Earnings」（约 **14:18**）。GNews：Motley Fool 关键数字（约 **14:08**）、Benzinga Starship/AI spending（约 **14:11**）。CNBC Top：赠股「catch」评论（约 **14:36**）。**EDGAR 无** SPCX；**三季报仍未出**（约 16:00+ ET / webcast 16:30 ET）。注：个别第三方稿把共识数字写成「已报」口径，与 CNBC「ahead of the report」冲突——本档以 CNBC/公司 IR（盘后）为准，**不记为已发布**。

#### 选股 / 关注命中（摘要）
5. **【选股】NVDA / AMD / MU / ASML / CRWV** · 中国大单传闻/芯片轮动/Neocloud 压力题头（Yahoo/GNews 约 14:10–14:28）；非持仓突发 8-K。
6. **【选股】LLY / UNH / META / NFLX / AMZN / GOOGL / AAPL** · 医疗续强综述命中 LLY/UNH；META 盘后前瞻（约 14:41，略出窗边界）；NFLX 今日盘后噪声；AMZN 假日招聘/AI 交易题头。
7. **【选股】JPM** · EDGAR 本窗仅例行 **424B2 ×26**（结构化票据定价补充；前四档大量 424B2/FWP 已过滤）。
8. **【选股】V / WMT / SNDK / CEG / NEE / TSLA** · Yahoo 个股 RSS 有产品/板块题头（非突发 8-K）。
9. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（13:40 ET 起，67/67）
- **JPM**：424B2 ×26，例行（约 13:49–14:39 ET）。
- **无持仓公司新申报，无 8-K，无 Form 144，无 FWP。**（前四档 JPM 大量 424B2/FWP / OKLO 144 已报，不复述）

### 3. 盘中突发提示
- 持仓侧：**SPCX** 盘后财报前瞻在约 13:57 再度升温（分析师偏多直播+关键数字/股价前瞻题头），**财报仍未出**；**INTC** 媒体续（芯片链综述/机构题头）、无新 8-K；**IBKR/NOK** 无新硬公告（NOK 续等 10/22）。
- 选股侧：NVDA 中国大单传闻与芯片轮动并存；医疗续强；NFLX/META 盘后临近。
- 宏观：午后道指约 +500～+540 点口径续（AP 13:48 / CNBC 14:34）；油价续跌；住房警告题头；Fed 本窗无官方稿。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（种子 NOK）。
- 区间可手动重跑；下一关注点：**SPCX / NFLX 今日盘后**发布。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch/WebSearch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-20 约 13:40 ET（01:40 HKT 10/21）· 定时 · 盘中新闻 · 第四档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日第四档盘中；slot=`fourth ~13:40 ET / 01:40 HKT 10/21`）
时间窗（美东）：**2026-10-20 12:34 – 约 13:40 ET**（港时 00:34 HKT 10/21 – 01:40 HKT 10/21；接今日第三档 `intraday_news` 终点 ≈ 12:34 ET）
触发：`2026-10-20T17:40:08.939Z`
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected** → `positions=[]` → 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股/关注复用种子（`universe.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：12:34 ET 起申报，**67/67 读取成功**，本窗 **18** 份（**JPM 424B2 ×18**；**无 8-K / 无 Form 144 / 无 FWP**；持仓四标的 **0** 命中；前三档已报 JPM 424B2/FWP、OKLO 144 **不复述**）
- 公开 RSS ✅：CNBC Top 7；Markets 0；Tech 2；Economy 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）、Google News（SPCX/INTC/油价/盘中/Fed）、WebFetch 核对 CNBC SPCX 财报直播页（更新约 **13:03 ET**）、WebSearch（Reuters/Quartz/CNBC/Yahoo 等口径）

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。**关注列表暂不可用**（面板 follow=0；引擎 watch=NOK live）。

### 1. 宏观
1. **午后段：道指蓝筹续强，约 +500 点口径仍在（续/刷新）**：第三档已记午盘多源约 **+500～+700**。本窗 Reuters 约 **12:06 ET**（稿约 12:38）：道约 **+502（+0.97%）至 52,468**、标普约 **+0.42% 至 7,723**、纳约 **+0.22% 至 26,490**；CNBC Top RSS 约 **13:24**「Dow jumps 500 points as solid earnings, falling crude oil stir rebound」；Quartz 约 **13:23**「Dow rises 500 points…」。只记来源数字，不调和。
2. **油价续跌 / 中东外交预期（续）**：CNBC 油价稿：WTI 约 **−0.9% 至 ~$102.75**、Brent 约 **−1% 至 ~$108.31**（早盘曾冲高后回落）；Reuters：Brent 约 **−1.1%**（曾近五个月高位）。油价回落继续支撑蓝筹。
3. **板块与个股异动（新时间戳）**：医疗领涨、healthcare 创纪录高（Reuters）；Eli Lilly 约 **+4.7%～+5%** 续；金融约 **+1.2%**；能源领跌；Meta 约 **−2%** 拖累通信。CNBC「biggest moves midday」约 **12:45**：Hasbro / Northrop / Equifax / GM 等。Equifax 财报后约 **+11%**、Hasbro 约 **+5.6%**、3M 约 **+5%**（Amazon 数据中心合作续）、GM 约 **−6.9%**（成本压力叙事）。
4. **AI / 芯片 / 数据中心（续）**：芯片午后偏谨慎；Yahoo「Sector Update: Tech Stocks Mixed」（约 13:28）；INTC/MU「CXMT 进度」对比稿（约 12:45）；GNews/媒体记 JPM 对 INTC 调升叙事仍在发酵；韩国 Elice 约 −30% 余波第三档已报，本窗不复述。AI IPO 疲劳/Neocloud 承压题头续（Yahoo CRWV 约 12:35–13:39）。
5. **财报日历（续升温）**：SPCX / NFLX **今日盘后仍未出**；UAL 盘后；TSLA / META 周三。CNBC SPCX 直播约 **13:03** 再更；Fed press_all 本窗 **0**。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静（续）**：Yahoo/GNews **0**；**无新 EDGAR**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **媒体续、无新 8-K（续）**：Yahoo/GNews「Intel Vs. Micron…CXMT」（约 12:45）；「INTC Stock Revives…JPMorgan Upgrade」（约 12:51，调升叙事发酵）。本窗**无新 Kiryat Gat 8-K**、无公司新公告。**无新 EDGAR**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **静（续等 10/22）**：Yahoo **0**；GNews 1 条为挪威克朗「NOK」误匹配（Aker BP）；**无新 6-K**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续（盘后三季报前瞻再升温；财报尚未发布）**：CNBC [Q3 直播页](https://www.cnbc.com/2026/10/20/spacex-spcx-earnings-live-updates-q3-2026html.html) 约 **13:03 ET** 更新：「Here's why analysts are bullish…」；LSEG 共识仍约 **$12.72B / $0.13**；StreetAccount AI 约 $6.47B / connectivity 约 $4.84B / space 约 $1.41B。CNBC Top：期权预期（约 12:34，跨窗边界）、分析师偏多直播（约 13:03）、Musk 赠股「catch」评论（约 13:29）。GNews：Quartz 期权偏多（约 13:35）、Fool 营收预期质疑（约 12:55–13:10）、Starshield/乌克兰国会问询（约 12:39）、AI 债务警告题头（约 13:36）。**EDGAR 无** SPCX；**三季报仍未出**（约 16:00+ ET / webcast 16:30 ET）。

#### 选股 / 关注命中（摘要）
5. **【选股】LLY** · 约 **+4.7%～+5%** / 纪录高叙事续；Goldman 目标价上调媒体（Yahoo 约 12:44）。
6. **【选股】CRWV / NVDA / MU / META / MSFT / AMZN** · AI/Neocloud/IPO 疲劳叙事；META 约 −2%；MSFT–Boeing AI 合作题头（约 13:34）；AMZN 目标价上调媒体。
7. **【选股】NFLX / TSLA / META** · NFLX 今日盘后临近（Yahoo 约 13:39「More Netflix woes」前瞻噪声）；TSLA/META 周三。
8. **【选股】JPM** · EDGAR 本窗仅例行 **424B2 ×18**（结构化票据定价补充；前三档大量 424B2/FWP 已过滤）。
9. **【选股】JNJ / UNH / AAPL / WMT / XOM** · Yahoo 个股 RSS 有产品/板块题头（非突发 8-K）。
10. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（12:34 ET 起，67/67）
- **JPM**：424B2 ×18，例行（约 12:34–13:39 ET）。
- **无持仓公司新申报，无 8-K，无 Form 144，无 FWP。**（前三档 JPM 大量 424B2/FWP / OKLO 144 已报，不复述）

### 3. 盘中突发提示
- 持仓侧：**SPCX** 盘后财报前瞻在约 13:03 再度升温（分析师偏多直播+期权/赠股评论），**财报仍未出**；**INTC** 媒体续（CXMT/JPM 调升叙事）、无新 8-K；**IBKR/NOK** 无新硬公告（NOK 续等 10/22）。
- 选股侧：LLY/医疗续强；芯片谨慎；AI/Neocloud 压力题头续；NFLX 盘后临近。
- 宏观：午后道指约 +500 点口径续（Reuters 12:06 / CNBC 13:24）；油价外交预期续跌；医疗创纪录高；Fed 本窗无官方稿。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（种子 NOK）。
- 区间可手动重跑；下一关注点：**SPCX / NFLX 今日盘后**发布。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch/WebSearch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-20 约 12:34 ET（00:34 HKT 10/21）· 定时 · 盘中新闻 · 第三档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日第三档盘中；slot=`third ~12:34 ET / 00:34 HKT 10/21`）
时间窗（美东）：**2026-10-20 11:41 – 约 12:34 ET**（港时 23:41 HKT 10/20 – 00:34 HKT 10/21；接今日第二档 `intraday_news` 终点 ≈ 11:41 ET）
触发：`2026-10-20T16:34:23.636Z`
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines 本档末次 connected=false；短暂曾 true 但 Shell 不可达）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected** → `positions=[]` → 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股/关注复用种子（`universe.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：11:41 ET 起申报，**67/67 读取成功**，本窗 **4** 份（**JPM 424B2 ×4**；**无 8-K / 无 Form 144 / 无 FWP**；持仓四标的 **0** 命中；前两档已报 JPM 424B2/FWP、OKLO 144 **不复述**）
- 公开 RSS ✅：CNBC Top 11；Markets 0；Tech 1；Economy 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）、Google News（SPCX/油价/盘中/Fed）、WebFetch 核对 CNBC SPCX 财报直播页（更新约 **12:28 ET**）与 Motley Fool 午盘综述（约 **12:17 ET**）、WebSearch（AP/WSJ/TradingNEWS/RTT 等口径）

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。**关注列表暂不可用**（面板 follow=0；引擎 watch=NOK live）。

### 1. 宏观
1. **午盘段：道指蓝筹续强、口径区间约 +500～+700 点（新）**：第二档约 11:21 记道指约 **+523（+1%）**/标普约 **+0.4%**/纳指约 **+0.2%**。本窗多源午盘：AP 约 **11:45 ET** 道指约 **+518（+1%）**/标普约 **+0.4%**/纳约 **+0.2%**；Motley Fool 约 **11:36 ET**（文约 12:17）：道约 **+0.91% 至 52,437**、标普约 **+0.31%**、纳约 **+0.08%**（公用/医疗领涨，通信偏弱）；CNBC Top RSS 约 **12:37**「Dow jumps 500 points…」；TradingNEWS 约 **12:00** 另口径道约 **+714（+1.4%）至 ~52,680**/标普约 **+0.7%**/纳约 **+0.25%**；RTTNews 约 **11:09** 道约 **+718 至 52,684**/标普约 **+0.7%**/纳约 **+0.6%**。只记来源数字，不调和。
2. **油价续跌 / 中东外交预期（续）**：CNBC RSS「Oil prices fall as traders hope for diplomatic progress in Middle East」（约 12:19）；GNews/WSJ：Brent 早盘曾上 **$111** 一带后回落；Yahoo 另口径 Brent 约 **$108**、WTI 约 **<$98**（时间略早于本窗中段）。Motley Fool：油价回落支撑蓝筹。
3. **板块与个股异动（新）**：Motley Fool：Eli Lilly 约 **+5%**（代谢管线叙事）；3M 财报/数据中心–Amazon 合作叙事续强；GM 成本压力叙事下仍弱（约 −6% 量级，非股票池）；Equifax/Hasbro/Northrop 等午盘异动（CNBC「biggest moves midday」约 12:05）。Goldman：「risk appetite」为 **3 月以来最差**（CNBC 约 11:58）。
4. **AI / 芯片 / 数据中心（续）**：数据中心股在韩国 Elice IPO 约 **−30%** 后**仍承压**（CNBC 约 11:45，跨入本窗）；Yahoo「Chip stocks shrug off a scary morning…」（约 11:42）命中 AMD/TSM/MU/AMAT/INTC。Motley Fool：芯片午盘小幅回升、仍谨慎。CRWV/AI 债务叙事媒体续（Yahoo）。
5. **财报日历（续升温）**：SPCX / NFLX **今日盘后**；UAL 盘后；TSLA / META 周三。CNBC NFLX 前瞻（约 12:00）；Fed press_all 本窗 **0**。住房开工前档已报，本窗不复述。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静（续）**：Yahoo 1 条与 ChatGPT/Claude 加密合约相关（非 IBKR 公司硬稿）；GNews **0**；**无新 EDGAR**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **芯片回升叙事续（续）**：Yahoo PIC 行业报告命中 + 「Chip stocks shrug off…」综述；本窗**无新 Kiryat Gat 8-K**、无公司新公告。第二档伤亡媒体已报，本窗不复述细节。**无新 EDGAR**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **静（续等 10/22）**：Yahoo/GNews **0**；**无新 6-K**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续（盘后三季报前瞻再升温）**：CNBC [Q3 直播页](https://www.cnbc.com/2026/10/20/spacex-spcx-earnings-live-updates-q3-2026html.html) 约 **12:28 ET** 更新：「Here's why analysts are bullish…」；LSEG 共识仍约 **$12.72B / $0.13**；StreetAccount AI 约 $6.47B / connectivity 约 $4.84B / space 约 $1.41B；Mizuho/Cantor/RBC/Oppenheimer 等前瞻转述；赠股/合并/Starshield–乌克兰/Cursor $60B 叙事媒体续。CNBC Top RSS：期权交易员盘后预期（约 12:34）、分析师偏多直播（约 12:28）。GNews：国会成员持仓关注（Benzinga 约 12:28）、赠股评论续。TipRanks 等媒体称盘中股价承压叙事（约 −2% 量级题头，**不取自营价**）。**EDGAR 无** SPCX；财报尚未发布。

#### 选股 / 关注命中（摘要）
5. **【选股】LLY** · Motley Fool/IBD：约 **+5%** / 突破叙事（代谢管线）。
6. **【选股】CRWV / NVDA / AMD / MU / AMAT / TSM** · 见宏观第 4 条；芯片回升谨慎；AI IPO/债务叙事续。
7. **【选股】NFLX / TSLA / META** · NFLX 今日盘后前瞻升温（CNBC 约 12:00）；TSLA/META 周三；TSLA–SPCX 合并猜测题头（Yahoo）。
8. **【选股】JPM** · EDGAR 本窗仅例行 **424B2 ×4**（结构化票据定价补充；前两档大量 424B2/FWP 已过滤）。
9. **【选股】JNJ / UNH / AAPL / AMZN** · Yahoo 个股 RSS 有产品/分析师题头（非突发 8-K）。
10. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（11:41 ET 起，67/67）
- **JPM**：424B2 ×4，例行（约 11:59 / 12:02 / 12:31 / 12:34 ET）。
- **无持仓公司新申报，无 8-K，无 Form 144，无 FWP。**（前两档 JPM×23+×44+FWP / OKLO 144 已报，不复述）

### 3. 盘中突发提示
- 持仓侧：**SPCX** 盘后财报前瞻在约 12:28 再度升温（分析师偏多直播+期权预期）；**INTC** 跟芯片叙事续、无新 8-K；**IBKR/NOK** 无新硬公告（NOK 续等 10/22）。
- 选股侧：LLY 午盘强；芯片谨慎回升；数据中心/Elice 压力仍在；NFLX 盘后临近。
- 宏观：午盘道指蓝筹仍领涨（口径约 +500～+700）；油价外交预期续跌；Goldman 风险偏好偏弱提示；Fed 本窗无官方稿。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（种子 NOK）。
- 区间可手动重跑；关注 SPCX / NFLX 盘后发布。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch/WebSearch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-20 约 11:41 ET（23:41 HKT 10/20）· 定时 · 盘中新闻 · 第二档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日第二档盘中；slot=`second ~11:41 ET / 23:41 HKT 10/20`）
时间窗（美东）：**2026-10-20 10:38 – 约 11:41 ET**（港时 22:38 – 23:41 HKT 10/20；接今日第一档 `intraday_news` 终点 ≈ 10:38 ET）
触发：`2026-10-20T15:41:08.065Z`
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected** → `positions=[]` → 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股/关注复用种子（`universe.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：10:38 ET 起申报，**67/67 读取成功**，本窗 **45** 份（**JPM 424B2 ×44** + **JPM FWP ×1**；**无 8-K / 无 Form 144**；持仓四标的 **0** 命中；第一档已报 JPM 424B2×23 / OKLO 144 **不复述**）
- 公开 RSS ✅：CNBC Top 7；Markets 0；Tech 1；Economy 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）、Google News（SPCX/INTC/NOK/油价/盘中）、WebFetch 核对 CNBC 直播页（更新约 **11:21 ET**）与 SPCX 财报直播页（约 **11:42 ET**）、WebSearch

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。**关注列表暂不可用**（面板 follow=0；引擎 watch=NOK live）。

### 1. 宏观
1. **盘中段：道指仍领涨但幅度较约 10:40 回落（新）**：第一档约 10:40 记道指约 **+618（+1.2%）**/标普约 **+0.7%**/纳指约 **+0.6%**。本窗 CNBC 直播更新约 **11:21 ET**：道指约 **+523 点（+1%）**、标普约 **+0.4%**、纳指约 **+0.2%**（工业/国防财报 + 油价回落；[CNBC 直播](https://www.cnbc.com/2026/10/19/stock-market-today-live-updates.html)）。Reuters 约 **10:31 ET** 口径仍接近第一档高点（道约 +1.22% / 标普约 +0.70% / 纳约 +0.59%）。只记来源数字，不调和。
2. **油价续跌 / 外交预期（新）**：CNBC 约 11:21：WTI 约 **−1% 弱至 ~$103**、Brent 约 **−1%+ 至 ~$107**；RSS「Oil prices fall as traders hope for diplomatic progress in Middle East」（约 11:32）。Reuters：Brent 约 **−1.3%**（早盘曾近五个月高位后回落）。
3. **板块轮动（新）**：Reuters：医疗约 **+1.8%**（纪录高）、金融约 **+1%**；能源领跌；Meta 约 **−2%** 拖累通信。3M 财报后约 **+5%+**（数据中心/Amazon 合作叙事）；Northrop 约 **+6%**；GM 虽 beat 但仍弱（盘前约 −7% 叙事续）。CNBC Tech/Top：数据中心股在韩国 Elice IPO 约 **−30%** 后**仍承压**（约 11:41）。
4. **AI / 芯片：回升大致延续（续）**：CNBC 约 11:21 仍记 MU/INTC/SNDK 约 **+1%**、AMD 约 **+1%+**、Seagate 约 **+2%**、SMH 约 **+1%**、CRWV 约 **+2%+**；CRWV CDS 约 **>1,121** 压力续。Yahoo「Chip stocks shrug off a scary morning…」约 11:42。
5. **财报日历（续）**：SPCX / NFLX 今日盘后；UAL 盘后；TSLA / META 周三。NFLX：Yahoo 称电影部门负责人 Dan Lin 离职（约 11:16，管理层变动叙事）。Fed press_all 本窗 **0**。住房开工第一档已报，本窗不复述。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静（续）**：Yahoo/GNews **0**；**无新 EDGAR**。开盘后第二小时无新硬稿。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **芯片回升续 + Kiryat Gat 事故媒体（续）**：CNBC 盘中仍约 **+1%**（随 MU/SNDK）。GNews：Kiryat Gat 工厂气体爆炸、两名工人死亡题头（约 10:53；盘前/第一档已有 Kiryat Gat NF3 线索，本窗为伤亡报道，**无公司 8-K**）。Yahoo 芯片板块综述命中。**无新 EDGAR**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **静（续等 10/22）**：GNews 命中为 Equinor 目标价（挪威克朗 NOK 误匹配）；Yahoo **0**；**无新 6-K**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续（盘后三季报前瞻升温）**：CNBC [Q3 直播页](https://www.cnbc.com/2026/10/20/spacex-spcx-earnings-live-updates-q3-2026html.html) 约 **11:42** 更新：LSEG 共识仍约 **$12.72B / $0.13**；StreetAccount AI 约 $6.47B / connectivity 约 $4.84B / space 约 $1.41B；分析师前瞻（Mizuho $200、Cantor $246、RBC $225 等转述）；赠股/合并/Starshield–乌克兰叙事媒体续。Yahoo/GNews 多条「What to expect / prediction market / Zelenskyy Starlink」题头。**EDGAR 无** SPCX；财报尚未发布。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV / NVDA / AMD / MU / SNDK** · 见宏观第 3–4 条；芯片回升续；数据中心叙事仍紧；CRWV CDS 仍高。
6. **【选股】NFLX / TSLA / META** · NFLX 今日盘后 + 管理层变动媒体；TSLA/META 周三；META 盘中约 −2%（Reuters）。
7. **【选股】AMZN / 3M 相关** · 3M–Amazon 数据中心合作/权证叙事推升 3M（宏观背景）。
8. **【选股】JPM** · EDGAR 本窗仅例行 **424B2 ×44 + FWP ×1**（结构化票据）。
9. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（10:38 ET 起，67/67）
- **JPM**：424B2 ×44 + FWP ×1，例行。
- **无持仓公司新申报，无 8-K，无 Form 144。**（第一档 JPM×23 / OKLO 144 已报，不复述）

### 3. 盘中突发提示
- 持仓侧：**SPCX** 盘后财报前瞻是本窗最高可见度续篇；**INTC** 跟芯片约 +1% 且 Kiryat Gat 伤亡媒体升温（无 8-K）；**IBKR/NOK** 无新硬公告（NOK 续等 10/22）。
- 选股侧：芯片回升大致延续；数据中心/Elice 压力仍在；NFLX 管理层变动 + 今日盘后。
- 宏观：约 11:21 道指仍约 +1% 但低于约 10:40 峰值；油价因外交预期续跌；医疗/金融领涨；Fed 本窗无官方稿。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（种子 NOK）。
- 区间可手动重跑；关注 SPCX / NFLX 盘后发布。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch/WebSearch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。

## 盘中 · 2026-10-20 约 10:38 ET（22:38 HKT 10/20）· 定时 · 盘中新闻 · 第一档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日首档盘中；slot=`first ~10:38 ET / 22:38 HKT 10/20`）
时间窗（美东）：**2026-10-20 09:30 – 约 10:38 ET**（港时 21:30 – 22:38 HKT 10/20；接今晚盘前 `premarket_news` 终点 ≈ 09:30 ET）
触发：`2026-10-20T14:38:17.801Z`
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected** → `positions=[]` → 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股/关注复用盘前种子（`universe.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：09:30 ET 起申报，**67/67 读取成功**，本窗 **24** 份（**JPM 424B2 ×23** + **OKLO Form 144 ×1**；**无 8-K**；持仓四标的 **0** 命中；盘前已报 ZION/WAL/RGLD/AES 8-K **不复述**）
- 公开 RSS ✅：CNBC Top 12；Markets 1；Tech 3；Economy 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）、Google News（SPCX/INTC/NOK/油价/开盘）、WebFetch 核对 CNBC 直播页（更新约 **10:40 ET**）、WebSearch

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注种子 NOK）。**关注列表暂不可用**（面板 follow=0；引擎 watch=NOK live）。

### 1. 宏观
1. **开盘段先弱后强（新）**：CNBC 称约 **09:30 ET** 标普约 **−0.2%**、纳指约 **−0.4%**、道指接近平盘；约 **10:40 ET** 更新：道指约 **+618 点（+1.2%）**、标普约 **+0.7%**、纳指约 **+0.6%**（工业/国防财报 + 油价回落支撑；[CNBC 直播](https://www.cnbc.com/2026/10/19/stock-market-today-live-updates.html)）。Yahoo 另口径（更新约 PDT 07:25 ≈ 10:25 ET）：道指约 +0.8%、标普约 +0.4%、纳指约 +0.2%（[Yahoo](https://finance.yahoo.com/markets/live/copy-stock-market-today-dow-sp-500-nasdaq-futures-mixed-amid-volatile-week-111612062.html)）。只记来源数字，不调和。
2. **AI / 芯片：早盘卖压后回升（新）**：开盘段 CNBC 称 MU/INTC/SNDK 约 **−2%**、AMD/Seagate 约 **−1%+**、CRWV 约 **−3%+**（韩国 Elice IPO 约 **−30%** 续压）。同直播约 10:40：MU/INTC/SNDK 约 **+1%**、AMD 约 **+1%+**、Seagate 约 **+2%**、SMH 约 **+1%**、CRWV 约 **+2%+**。CRWV 五年 CDS 约 **>1,121**（日约 +2.22%、周约 +17%）。Anthropic–Nscale 据称磋商第二笔数十亿美元数据中心协议（CNBC 约 10:12 ET）。
3. **油价：冲高后回落（新）**：早盘媒体称 Brent/WTI 冲高（中东供应担忧）；CNBC 约 10:40：WTI 约 **−1%+ 至 ~$102**、Brent 约 **−2%+ 至 ~$106**。Yahoo 另口径 Brent ~$109 / WTI ~$98（时间略早）。
4. **住房开工（新）**：商务部：9 月住房开工年化 **122 万**（环比 **−5.2%**，低于共识约 130 万）；单户约 85.9 万（−4.6%）；许可约 140 万（略好于预期）。CNBC 另篇称销售/开工/情绪均弱于预期。
5. **财报日历（续）**：SPCX / NFLX 今日盘后；UAL 盘后；TSLA / META 周三。GM 盘前报 Q3 过预期并宣布约 **$200 亿**回购计划，盘前约 −7%（非股票池，宏观背景）。Fed press_all 本窗 **0**。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静（续）**：盘前已报周一约 $81.35（−1.6%）、Jefferies~$118 / Barclays $117 / BMO $100。本窗：Yahoo/GNews **0**；**无新 EDGAR**。开盘段具体涨跌幅本报告不取价。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **开盘段跟芯片：先弱后回升（JPM 上调续）**：盘前已报周一 JPM→Neutral 后收约 $92.03（+2.4%）+ Kiryat Gat NF3。本窗 CNBC：早盘约 **−2%**，约 10:40 约 **+1%**；GNews 另有欧股约 −6.5% 题头（Xetra 口径，非美股主盘）。**无新 EDGAR**；无公司新公告。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **静（续等 10/22）**：盘前已报 FactSet 约 €5.06B / €462M adj EBIT。本窗 GNews：Inderes 预测营收约 **€5.00B** 题头；另有「管线延至 2027、市场等 10/22」叙事。Yahoo **0**；**无新 6-K**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续（今日盘后三季报前瞻升温）**：盘前已报 AMC + webcast **16:30 ET**、LSEG 共识约 **$12.72B / $0.13**、Musk 赠股叙事。本窗：CNBC 开设 [Q3 直播页](https://www.cnbc.com/2026/10/20/spacex-spcx-earnings-live-updates-q3-2026html.html)（Starlink / AI 收入 / 合并猜测）；期权交易员预期盘后（CNBC 约 10:01）；Yahoo「SpaceX earnings: Live updates」约 09:32；赠股叙事媒体续转。StreetAccount 口径：AI 收入共识约 $6.47B、connectivity 约 $4.84B、space 约 $1.41B（CNBC 直播页）。**EDGAR 无** SPCX 申报。无新公司硬公告（财报尚未发布）。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV / NVDA / AMD / MU / SNDK** · 见宏观第 2 条；芯片早盘卖压后回升；CRWV CDS 仍处压力区。
6. **【选股】NFLX / TSLA / META** · 本周财报日历：NFLX 今日盘后；TSLA+META 周三。
7. **【选股】AAPL** · Yahoo：有分析师下调题头；CNBC 期权/估值讨论（约 09:43）。
8. **【选股】MSFT** · Yahoo：Boeing/Microsoft AI 飞机平台题头；数据中心扩张（Sturtevant）叙事。
9. **【选股】OKLO** · EDGAR 本窗 **Form 144** ×1（约 09:42 ET）；非 8-K。
10. **【选股】JPM** · EDGAR 本窗仅例行 **424B2 ×23**（结构化票据定价补充）。
11. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（09:30 ET 起，67/67）
- **JPM**：424B2 ×23，例行。
- **OKLO**：Form 144 ×1。
- **无持仓公司新申报，无 8-K。**（盘前 ZION/WAL/RGLD/AES 8-K 已报，不复述）

### 3. 盘中突发提示
- 持仓侧：**SPCX** 今日盘后财报+webcast 是本窗最高可见度前瞻；**INTC** 开盘段跟芯片先弱后回升；**IBKR/NOK** 本窗无新硬公告（NOK 续等 10/22）。
- 选股侧：AI/芯片早盘卖压后反弹；CRWV CDS 仍紧；NFLX 今日盘后。
- 宏观：开盘弱 → 约 10:40 道指领涨；油价冲高后回落；住房开工偏弱；Fed 本窗无官方稿。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（种子 NOK）。
- 区间可手动重跑；关注 SPCX 盘后发布。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch/WebSearch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。
