# 盘中新闻 · 2026-11-13（#134 · 模式：盘中定时 · 部分降级）

接上档盘前：`premarket_news` ≈ **2026-11-12 16:07 – 2026-11-13 约 08:40 ET**；报告 [`reports/2026-11-13/premarket-news.md`](https://github.com/Albertsun6/ibkrAI/blob/claude/reports/reports/2026-11-13/premarket-news.md)（commit `d17a343`；state tip `1b77ff4`；**SHORT** · 官方十月 PPI）。本档为今日**第一档**盘中（新建 `intraday-news.md`）。

## 盘中 · 2026-11-13 约 09:39 ET（22:39 HKT Fri Nov 13）· 定时 · 盘中新闻 · 第一档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第一档**盘中；slot=`first ~09:39 ET / 22:39 HKT`；触发 UTC `2026-11-13T14:38:53.360Z`；接盘前终点 ≈ **08:40 ET**；**OBS-038 同日第一档盘中旗标**（盘前已 SHORT 的官方十月 PPI，以及已跟踪的 Starshield、SpaceX–Tesla 媒体并购洽谈、NVDA 8-K 首席执行官更迭、十月 CPI / NFP / 中期选举等一律标「续」，不把盘前正文当本窗新发现）；OBS-036：相对 :34 档约 **+5 分钟**（触发 14:38:53.360Z ≈ 09:38:53 ET），属排队延迟，只记**勿改 cron**；本窗条目均重新拉源判定；周五常规交易日）
时间窗（美东）：**2026-11-13 08:40 – 约 09:39 ET**（港时约 21:40 – 22:39 HKT；公开源 / Finnhub / EDGAR 过滤至约 09:45 ET；EST UTC−5）
行情状态：RTH 已开约 9 分钟（触发时）。Yahoo Finance chart 本档全部 **403**，现金股指 / 期货 / VIX / 10 年期收益率没有 Yahoo 取样。个股与 ETF 改用 Finnhub quote，取样约 **09:41 ET / 22:41 HKT**（相对周四收盘）：道指 ETF `DIA` 约 **+0.26%**，标普 ETF `SPY` 几乎走平，纳指 ETF `QQQ` 约 **−0.30%**；NVDA 约 **$163.37（−1.70%）**，日内高约 $170.00 / 低约 $162.80。CNBC 直播页（[Live updates](https://www.cnbc.com/2026/11/12/stock-market-today-live-updates.html)，文内更新约 **09:32 ET**）当时写道指涨约 **208 点（+0.4%）**、标普约 **+0.3%**、纳指约 **+0.1%**、英伟达「几乎涨 1%」、10 年期美债收益率约 **5.14%（升近 4 个基点）**、油价「变动不大」。约 9 分钟后的 Finnhub ETF / NVDA 报价显示早盘反弹已明显收窄，**两套数字时点不同，不以媒体约 09:32 的股指点位替代 09:41 的 ETF 取样**。

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`），Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。空结果**不能当成已清仓**。
- 选股：64 只，沿用现役 `stock_picks.json` 种子（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- 关注：**关注列表暂不可用**（本档两台机器均离线，无法 HMAC 读取 `/assistant/v1/watchlist`）；上次成功读取 **2026-11-12 21:37 HKT** 盘前档 MacBook HMAC，follow 空、watch=NOK（NOK 已在持仓）。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（429 补拉成功：VST / WAL / WMT / WPM / XEL）；calls **85**；本窗命中 **20**；持仓窗内 **1**（SPCX 1 / IBKR 0 / INTC 0 / NOK 0，且该条为 AI 主题软稿误挂，见持仓）；general **0**。源站公司新闻索引最晚约 **08:53 ET**，09:00 之后的开盘稿主要靠 CNBC RSS 与 Google News，尚未进入 Finnhub 索引。
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **08:40 – 约 09:45 ET**，**67/67 读取成功**，本窗命中 **1**；**持仓四标的新申报 0**。非持仓：JPM **424B2** 预定价补充（09:23 ET，例行结构化票据）。
- 公开 RSS ✅：CNBC Top **9** / Economy **2** / Markets **0** / Tech **4**；**Fed press_all 0**、**press_monetary 0**。Yahoo Finance 个股 RSS 本档全部 **403**；Google News RSS 可用。
- 补充：Finnhub quote（约 09:41 ET；VIX / 10 年期 / WTI 期货代码不可用或需订阅，不以错误代码如股票 `CL` 代替原油）；CNBC 直播与 PPI 稿（媒体对照）；美联储理事会 2026 年讲话页与新闻稿页、纽约联储讲话索引 / Nowcast 专页 / 11 月指标日历（官方，本窗无新讲稿、无新 Nowcast 打印）；BLS 十月 PPI 已在盘前用官网 USDL 26-1687 核过，本档不重抬。WebSearch 仅作交叉。

| 来源 | 用法 | 本档 | 备注 |
|------|------|------|------|
| 持仓 | 两台离线 → 快照 | ⚠️ 4 只快照 | 空仓不当清仓；不硬连 |
| 选股 | stock_picks.json 64 | ✅ 64 | 与 main 种子 sha 一致 |
| 关注 | 两台离线，HMAC 不可读 | ⚠️ 暂不可用 | 上次成功 11/12 21:37 HKT，follow 空、watch=NOK |
| Finnhub | company-news 67 + general | ✅ 67/67 | calls 85；窗内 20；持仓 1（软稿误挂）；general 0；索引最晚约 08:53 ET |
| EDGAR | submissions 67 | ✅ 67/67 | 窗内 1；持仓申报 0 |
| CNBC / Fed RSS | 宏观与突发 | ✅ | Fed 本窗 0；Yahoo chart / 个股 RSS 403 |

### 1. 宏观

1. **【续·不另抬】十月 PPI（盘前已 SHORT）**：BLS 官网新闻稿 [USDL 26-1687](https://www.bls.gov/news.release/ppi.nr0.htm) 已于盘前 08:30 ET 公布：最终需求季调环比 **+0.3%**（媒体口径道琼斯共识 0.4%），未季调同比 **+6.5%**（2022 年 11 月 +7.4% 以来最大十二个月升幅），九月环比由 1.3% 修至 1.4%；官方「扣除食品、能源和贸易服务」环比 **+0.5%**、同比 4.9%。本窗无新的官方修订或第二份印刷。CNBC 在 09:02 ET 与直播页继续复述同一组数字，并写市场「略低于预期」——这是盘前已短推事项的开盘跟进，**不另抬 major_macro**。
2. **开盘价量（Finnhub ETF / 个股约 09:41 ET；CNBC 直播约 09:32 ET）**：见上文行情状态。开盘主叙事仍是「PPI 略低于预期 + 英伟达试图消化周四首席执行官更迭」，属于已跟踪事件的价格反应，不是新的官方宏观打印。CNBC 约 09:32 ET 写 10 年期收益率约 **5.14%、升近 4 个基点**（本档 Finnhub 无可用国债代码，Yahoo `^TNX` 403，该收益率只作媒体对照）。原油期货本档没有可用的官方或 Yahoo 期货报价；CNBC 写油价「变动不大」；原油 ETF `USO` 约 **+0.29%**，只作 ETF 代理，不当作 WTI 点位。
3. **美联储官员（本窗无官网新讲稿，不抬）**：理事会 2026 年讲话页本档最新仍是 11/12 Barr《American Inequality and the Future of AI》、11/10 Bowman 货币政策讲话，**未见 11/13 新条目**；press RSS 与新闻稿页本窗 **0** 条。媒体本窗有芝加哥联储 Goolsbee「has definitely got work to do」一类转述（[CNBC](https://www.cnbc.com/2026/11/13/us-inflation-outlook-federal-reserve-rate-hike.html) 等；Goolsbee 11/12 已有公开活动），以及财政部长 Bessent 谈英伟达芯片「泄漏」并称不应因与伊朗冲突相关的能源冲击而加息——均为**媒体转述，不是美联储或财政部官网原稿**，在已有官方 PPI 的前提下**不另抬**。
4. **本日其余日历（尚未到点，不预判）**：鲍曼今日 **10:50 ET** 虚拟讨论「Supervision and Regulation」（理事会日程，Text: No，尚未开始，官网无新讲稿）。纽约联储 Staff Nowcast 官方日历仍是今日 **12:45 ET**（[纽联储 11 月指标日历](https://www.newyorkfed.org/research/calendars/i-nov26.html)）；Nowcast 专页本档未见新打印（页上「later today」提示日期为 2026-10-30，与今日无关）。杰斐逊今日 **19:00 ET**（理事会日程，Text: Yes）。部分媒体日历还列 Collins 09:10 ET、Logan 09:40 ET、Daly 12:00 ET、EIA 天然气库存 10:30 ET——**理事会讲话页本档没有 Collins / Logan / Daly 的 11/13 条目**，在官网未确认前不把媒体日程当成已发生的官方讲话。成屋销售已在周四发布，不在本窗。
5. **续、不另抬**：十月 CPI（11/10 已 SHORT）、十月 NFP（11/06 已 SHORT）、中期选举（11/04 已推）、NVDA 官方 8-K 首席执行官更迭（11/12 第一档已 SHORT；本窗是开盘消化与媒体复述）、Williams 周四座谈会（盘前已记：无官网讲稿、仅路透转述）。Fed RSS 本窗 0 条。

### 2. 公司（与股票池求交）

#### 持仓命中

1. **【持仓】SPCX** · Finnhub 窗内 1 条为 Yahoo「Why AI job-replacement forecasts are moving up」软稿误挂，不是 SpaceX / SPCX 公司声明。EDGAR **0**。Google News 仍是 SpaceX–Tesla 并购与比特币库存一类媒体跟进（Analytics Insight 约 08:55 ET），盘前已说明：**仍无 8-K、无双方官方确认，不够抬**。Starshield 已在 11/12 盘前 SHORT，本窗无公司或白宫新回应。Finnhub 约 09:41 ET：**$140.79（+0.61%）**，日内高约 $142.24 / 低约 $139.64。→ **不另抬**。
2. **【持仓】INTC** · Finnhub 0、EDGAR 0。Google News 有 24/7 Wall St / Yahoo 转写「CEO 称 AI 对 CPU 的采购已接近 GPU」、以及 TIKR 评论稿，均非本窗 8-K 或公司新闻稿交叉，**不作为硬事件**。Finnhub 约 09:41 ET：**$60.45（−1.23%）**，日内低约 $60.12。→ **不够抬**。
3. **【持仓】NOK** · Finnhub 0、EDGAR 0。Google News 本窗无相关公司稿。Finnhub 约 09:41 ET：**$8.19（−1.09%）**。→ **不够抬**。
4. **【持仓】IBKR** · Finnhub 0、EDGAR 0。Finnhub 约 09:41 ET：**$81.76（+0.53%）**。→ **不够抬**。

#### 选股 / 关注命中（摘要）

1. **【选股】NVDA** · 官方 8-K 首席执行官更迭已在 11/12 第一档 SHORT，本窗无新 8-K。Finnhub 窗内 8 条均为黄仁勋去职后的估值 / 国会传闻 / 板块再分配软稿（索引最晚约 08:53 ET），不是新的公司披露。CNBC 约 09:39 ET 写「试图从辞职抛售后恢复」；Finnhub 约 09:41 ET：**$163.37（−1.70%）**，相对周四收盘回落，盘中高约 $170.00 后回吐——与 CNBC 约 09:32 ET「几乎涨 1%」不是同一时点。关注列表本档暂不可用，上次成功读取也不含 NVDA。→ **开盘消化，不另抬宏观**。
2. **【选股】AMD / TSM / 其他芯片** · 随英伟达叙事的分析软稿（Finnhub 08:45 ET 等）。Finnhub 约 09:41 ET：AMD **$559.03（−4.49%）**，TSM **$406.02（+0.13%）**，MU **$787.85（−1.33%）**。不另抬。
3. **【选股】NBIS / CRWV** · 本窗无新申报。昨日产能 / 指引主线的开盘续跌：Finnhub 约 09:41 ET，NBIS **$116.68（−9.30%）**，CRWV **$53.76（−5.02%）**。标**续**，不另抬。
4. **【选股】MSFT** · CNBC 约 09:23 ET：公司称 Outlook 等服务的邮件队列「接近正常水平」，故障仍在。无本窗 8-K。Finnhub 约 09:41 ET：**$520.23（−0.53%）**。运营事件记入选股，不够抬宏观。
5. 其他选股窗内多为误挂或软稿（GOOGL、AMZN、COST、WMT、JPM、META 等），不逐条展开。关注列表本档暂不可用。

### SEC EDGAR（11/13 08:40 ET – 约 09:45 ET）

- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**1**
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 非持仓要点：
  - **JPM 424B2**（09:23 ET，Preliminary Pricing Supplement，例行结构化票据，不展开）

### 行情样本（Finnhub quote，约 09:41 ET；相对周四收盘。Yahoo chart 本档 403，无现金股指 / 期货 / VIX / TNX 取样）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 81.76 | +0.53 |
| INTC | 60.45 | −1.23 |
| NOK | 8.19 | −1.09 |
| SPCX | 140.79 | +0.61 |
| DIA | 523.82 | +0.26 |
| SPY | 757.13 | +0.00 |
| QQQ | 686.08 | −0.30 |
| NVDA | 163.37 | −1.70 |
| AMD | 559.03 | −4.49 |
| NBIS | 116.68 | −9.30 |
| CRWV | 53.76 | −5.02 |
| MSFT | 520.23 | −0.53 |
| TSM | 406.02 | +0.13 |
| USO | 146.49 | +0.29 |

（`DIA` / `SPY` / `QQQ` / `USO` 为 ETF 代理，不是现金股指或原油期货。10 年期收益率见 CNBC 约 09:32 ET 的 5.14%。）

### 结论与推送

- `material_new_holding_event` = **false**（持仓四标的本窗无新 8-K / 官方声明；SPCX 仅有一条误挂软稿）
- `major_macro` = **false**（本窗无新的美国官方宏观打印或美联储官网新讲稿；十月 PPI 已在盘前 SHORT，开盘复述与价量反应不另抬）
- `should_push_user` = **false**（SILENT：无新的持仓硬事件，也无新的重大宏观；不向峰哥短推「无变化」）

生成：2026-11-13 22:4x HKT · #134 盘中新闻（定时·部分降级·第一档·MacBook与Mac mini均离线·持仓快照·关注暂不可用·Finnhub 67/67·EDGAR 67/67·Yahoo 403·SILENT） · 只读

## 盘中 · 2026-11-13 约 10:43 ET（23:43 HKT Fri Nov 13）· 定时 · 盘中新闻 · 第二档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第二档**盘中；slot=`second ~10:43 ET / 23:43 HKT`；触发 UTC `2026-11-13T15:43:28.635Z`；接第一档终点 ≈ **09:39 ET**；**OBS-038 同日第二档盘中旗标**（盘前已 SHORT 的官方十月 PPI，以及已跟踪的 Starshield、SpaceX–Tesla 媒体并购洽谈、NVDA 8-K 首席执行官更迭、十月 CPI / NFP / 中期选举、11/12 已记不升格的 2027 年 FOMC 日程修订与支付服务定价等一律标「续」，不把上档正文当本窗新发现）；OBS-036：相对 :34 档约 **+9 分钟**（触发 15:43:28.635Z ≈ 10:43:28 ET / 23:43:28 HKT），属排队延迟，只记**勿改 cron**；本窗条目均重新拉源判定；周五常规交易日）
时间窗（美东）：**2026-11-13 09:39 – 约 10:43 ET**（港时约 22:39 – 23:43 HKT；公开源 / Finnhub / EDGAR 过滤至约 10:50 ET；EST UTC−5）
行情状态：RTH 已开约 1 小时 13 分钟（触发时）。Yahoo Finance chart 本档全部 **403**，现金股指 / 期货 / VIX / 10 年期收益率没有 Yahoo 取样。个股与 ETF 用 Finnhub quote，取样约 **10:44 ET / 23:44 HKT**（相对周四收盘）。相对第一档约 09:41 ET：道指 ETF `DIA` 由 +0.26% 转为约 **−0.12%**，标普 ETF `SPY` 由走平转为约 **−0.90%**，纳指 ETF `QQQ` 由 −0.30% 加深至约 **−2.01%**。持仓里英特尔明显转弱：INTC 约 **$57.58（−5.92%）**，日内低约 $57.00（上档约 $60.45 / −1.23%）；NOK 约 **$7.97（−3.74%）**；SPCX 由 +0.61% 转为约 **$137.43（−1.79%）**；IBKR 约 **$80.88（−0.55%）**。NVDA 约 **$160.10（−3.66%）**，日内高仍约 $170.00、低约 $159.04。CNBC 约 **10:40 ET** 写纳指下跌、英伟达继续走弱，但主要平均指数「本周仍上涨」；同时间写 10 年期美债收益率约 **5.15%**（上档媒体对照约 5.14%）。**不以媒体股指点位替代 10:44 的 ETF 取样**。

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`），Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。空结果**不能当成已清仓**。
- 选股：64 只，沿用现役 `stock_picks.json` 种子（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- 关注：**关注列表暂不可用**（本档两台机器均离线，无法 HMAC 读取 `/assistant/v1/watchlist`）；上次成功读取 **2026-11-12 21:37 HKT** 盘前档 MacBook HMAC，follow 空、watch=NOK（NOK 已在持仓）。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（429 补拉成功：VST / WAL / WMT / WPM / XEL / XOM）；calls **88**；本窗公司新闻命中 **0**；持仓窗内 **0**（IBKR / INTC / NOK / SPCX 均为 0）；general **1**（09:59 ET CNBC 投资俱乐部调仓稿，不是宏观打印）。源站公司新闻本窗尚未跟上 09:39 之后的开盘与盘中稿，相关事实以 CNBC RSS、Google News 与官网为准。
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **09:39 – 约 10:50 ET**，**67/67 读取成功**，本窗命中 **3**；**持仓四标的新申报 0**。非持仓：JPM **424B2** 预定价补充两份（10:19、10:37 ET，例行结构化票据）；SII **SCHEDULE 13G**（10:30 ET，例行受益所有权）。
- 公开 RSS ✅：CNBC Top **12** / Economy **2** / Markets **2** / Tech **4**；**Fed press_all 0**、**press_monetary 0**。Yahoo Finance 个股 RSS 本档全部 **403**；Google News RSS 可用。
- 补充：Finnhub quote（约 10:44 ET；VIX / 10 年期 / WTI 期货代码不可用或需订阅，不以错误代码代替）；CNBC 直播仍挂在 [11/12 直播页](https://www.cnbc.com/2026/11/12/stock-market-today-live-updates.html)（11/13 专用 URL 本档 404）；达拉斯联储 Logan 官网讲稿、波士顿联储 Collins 官网讲稿与 PDF、EIA 每周天然气库存官方印刷、美联储理事会讲话页 / 新闻稿页、纽约联储讲话索引 / Nowcast 专页 / 11 月指标日历。BLS PPI 专页本档 **403**（官方数字已在盘前用 USDL 26-1687 核过，不重抬）。WebSearch 仅作交叉。

| 来源 | 用法 | 本档 | 备注 |
|------|------|------|------|
| 持仓 | 两台离线 → 快照 | ⚠️ 4 只快照 | 空仓不当清仓；不硬连 |
| 选股 | stock_picks.json 64 | ✅ 64 | 与 main 种子 sha 一致 |
| 关注 | 两台离线，HMAC 不可读 | ⚠️ 暂不可用 | 上次成功 11/12 21:37 HKT，follow 空、watch=NOK |
| Finnhub | company-news 67 + general | ✅ 67/67 | calls 88；窗内公司 0；持仓 0；general 1；索引未跟上开盘后稿 |
| EDGAR | submissions 67 | ✅ 67/67 | 窗内 3；持仓申报 0 |
| CNBC / Fed RSS | 宏观与突发 | ✅ | Fed 本窗 0；Yahoo chart / 个股 RSS 403 |

### 1. 宏观

1. **【续·不另抬】十月 PPI（盘前已 SHORT）**：BLS 官网新闻稿 [USDL 26-1687](https://www.bls.gov/news.release/ppi.nr0.htm) 已于盘前 08:30 ET 公布（最终需求季调环比 +0.3%，未季调同比 +6.5%）。本窗无新的官方修订或第二份印刷；BLS 专页本档 403，不以抓取失败否定已核过的官网稿。CNBC 约 10:44 ET 的 [批发物价稿](https://www.cnbc.com/2026/11/13/ppi-inflation-report-october-2026.html) 是同一组数字的盘中复述。→ **不另抬 major_macro**。
2. **EIA 每周天然气库存（官方印刷 10:30 a.m. ET；例行周报，不升格）**：[EIA Weekly Natural Gas Storage Report](https://ir.eia.gov/ngs/ngs.html) 写明，截至 2026-11-06（周五）的工作气库存为 **3,862 Bcf**，较前一周净增 **61 Bcf**；较去年同期少 92 Bcf，较五年均值 3,787 Bcf 高 75 Bcf，**仍在五年历史区间内**。下一次发布 11/19。这是例行周度库存，不是 CPI / PPI / NFP / FOMC 一类重大宏观打印。→ **已记官方数字，不升格**。
3. **达拉斯联储 Logan 官网讲稿（本窗官方确认，政策表态为 11/10 续，不另抬）**：达拉斯联储官网已发布 [Operational readiness and bank funding: Considerations for depository institutions and the Federal Reserve](https://www.dallasfed.org/news/speeches/logan/2026/lkl261113)（Lorie Logan，2026-11-13，在达拉斯联储 “Bank Funding in the Age of Instance Finance” 会议上的讲稿）。正文主线是 2023 年银行压力之后的运营就绪、贴现窗口与常备回购，以及把「维护市场功能的购债」与货币政策立场分开。文中写「inflation is currently trending too high. As I discussed in a speech earlier this week, it is necessary to make policy more restrictive, not less」，并指向她 **11/10** 在休斯敦联合能源会议上的经济与货币政策讲话，**不是本窗新的利率路径声明**。Bloomberg / TradingView 约 09:40 ET 的「更清晰隔离市场操作 / 危机前加强运营就绪」是对同一篇讲稿的媒体转述。理事会新闻稿 RSS 本窗 **0** 条。→ **已记官网讲稿，不另抬**。
4. **波士顿联储 Collins 官网讲稿（禁运 09:10 ET，落在上档窗口；本档首次读到官网 PDF，不另抬）**：波士顿联储讲话页与 [Observations on Housing Market Challenges](https://www.bostonfed.org/news-and-events/speeches/2026/observations-on-housing-market-challenges.aspx) 已挂出 11/13 开幕致辞；官网 PDF 标明 **EMBARGOED UNTIL 9:10 A.M. U.S. Eastern Time, Friday, November 13, 2026 – OR UPON DELIVERY**（[讲稿 PDF](https://www.bostonfed.org/-/media/Documents/Speeches/PDF/collins/2026/20261113-text.pdf)）。上档因理事会日历未列、官网未确认，未把媒体日程当成已发生的官方讲话。正文是波士顿联储第 70 届经济会议的住房主题开幕词：住房是货币政策传导渠道之一；「Higher interest rates can slow housing construction and make homes more expensive to buy. But tighter monetary policy is sometimes necessary to achieve stable prices, which benefit housing, and the economy, as a whole, in the long run。」Quartz 约 10:07 ET「抑制通胀值得承受对住房的冲击」是媒体转述，以官网 PDF 为准。禁运时点在本窗之前，本档补官方文本，**不把上档未确认的日程事后升格为新的重大宏观**。
5. **本日其余日历（尚未到点或不另抬）**：鲍曼今日 **10:50 ET** 虚拟讨论「Supervision and Regulation」（理事会日历，Connecticut Bankers Association；触发时约 10:43 ET，**尚未开始**，官网无新讲稿）。纽约联储 Staff Nowcast 官方日历仍是今日 **12:45 ET**；Nowcast 专页仍可见 2026-10-30「later today」的技术故障提示，**本档未见新打印**。杰斐逊今日 **19:00 ET**（理事会日历：New Technology, Old Questions…，加州大学圣地亚哥，Text 将有）。美联储 2027 年 FOMC 日程修订与支付服务定价已在 **11/12 第五档**记下、不升格；本窗 NYT / WSJ / TradingView 的 Warsh「更少利率决定」稿是同一安排的跟进，**续、不另抬**。Bessent / Goolsbee 关于能源冲击与通胀的分歧、以及 Bessent 谈英伟达芯片「泄漏」，均为**媒体转述，不是美联储或财政部官网原稿**，不另抬。
6. **续、不另抬**：十月 CPI（11/10 已 SHORT）、十月 NFP（11/06 已 SHORT）、中期选举（11/04 已推）、NVDA 官方 8-K 首席执行官更迭（11/12 第一档已 SHORT）、Williams 周四座谈会。Fed RSS 本窗 0 条。

### 2. 公司（与股票池求交）

#### 持仓命中

1. **【持仓】INTC** · Finnhub 0、EDGAR 0。Google News 本窗是股价下跌分析（TradingKey、StreetInsider、Traders Union 等），把跌幅与英伟达管理层更迭、市场对双方合作不确定性的讨论联系起来，**均非本窗 8-K 或英特尔公司新闻稿**。Finnhub 约 10:44 ET：**$57.58（−5.92%）**，日内高约 $61.35 / 低约 $57.00，相对上档约 $60.45（−1.23%）明显转弱。→ **价量与板块跟跌不够抬；无新的公司官方事件**。
2. **【持仓】SPCX** · Finnhub 0、EDGAR 0。Google News 约 10:31 ET 起有 Yahoo / Bloomberg 转写「Tesla–SpaceX 并购公告最早可能在 12 月」及类似跟进，仍是媒体对时间表的报道：**仍无 8-K、无双方官方确认，不够抬**。Starshield 已在 11/12 盘前 SHORT，本窗无公司或白宫新回应。Finnhub 约 10:44 ET：**$137.43（−1.79%）**，日内高约 $142.24 / 低约 $136.64（上档约 $140.79 / +0.61%）。→ **不另抬**。
3. **【持仓】NOK** · Finnhub 0、EDGAR 0。Google News 有 11/12 管理人员小额买股的二次转写（Stock Titan / Pluang 等，数量为约 89–1,139 股量级），以及 ad-hoc-news.de 一条「美军研发合同 / 传感能力」稿；后者未经诺基亚新闻稿或本窗 EDGAR 交叉，**不作为硬事件**。Finnhub 约 10:44 ET：**$7.97（−3.74%）**。→ **不够抬**。
4. **【持仓】IBKR** · Finnhub 0、EDGAR 0。Google News 有 ad-hoc-news.de「IPO 通道扩至 Anthropic」一类二次稿，未经盈透官方交叉，不作为硬事件。Finnhub 约 10:44 ET：**$80.88（−0.55%）**。→ **不够抬**。

#### 选股 / 关注命中（摘要）

1. **【选股】NVDA** · 官方 8-K 首席执行官更迭已在 11/12 第一档 SHORT，本窗无新 8-K。Finnhub 公司新闻本窗 0 条。CNBC 本窗多为去职后的估值、融资与「逢低买」评论，以及约 10:40 ET 的盘中价量跟进。Finnhub 约 10:44 ET：**$160.10（−3.66%）**，相对上档约 $163.37（−1.70%）继续走弱，盘中高约 $170.00 后回吐加深。关注列表本档暂不可用。→ **开盘后继续消化，不另抬宏观**。
2. **【选股】AMD / TSM / 其他芯片与硬件** · 随英伟达与科技股抛售的价量，本窗无新申报。Finnhub 约 10:44 ET：AMD **$530.96（−9.28%）**，TSM **$394.47（−2.72%）**，MU **$762.50（−4.50%）**，AMAT **$357.08（−6.27%）**，SNDK **$856.21（−8.67%）**，DELL **$340.64（−8.23%）**，LITE **$577.31（−7.58%）**。不另抬。
3. **【选股】NBIS / CRWV** · 本窗无新申报。昨日产能 / 指引主线的续跌加深：Finnhub 约 10:44 ET，NBIS **$112.13（−12.83%）**，CRWV **$50.44（−10.88%）**。标**续**，不另抬。
4. **【选股】MSFT** · CNBC 约 10:10 ET 再述公司称 Outlook 等服务的邮件队列「接近正常水平」，故障仍在——上档 09:23 ET 已记，属同题跟进。无本窗 8-K。Finnhub 约 10:44 ET：**$523.39（+0.07%）**。不够抬。
5. 其他选股窗内 Finnhub 公司新闻 0 条。OpenAI 约 10:31 ET 推出 ChatGPT Wallet（CNBC），标的不在股票池，不展开。关注列表本档暂不可用。

### SEC EDGAR（11/13 09:39 ET – 约 10:50 ET）

- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**3**
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 非持仓要点：
  - **JPM 424B2**（10:19 ET、10:37 ET，Preliminary Pricing Supplement，例行结构化票据，不展开）
  - **SII SCHEDULE 13G**（10:30 ET，例行受益所有权申报，不展开）

### 行情样本（Finnhub quote，约 10:44 ET；相对周四收盘。Yahoo chart 本档 403，无现金股指 / 期货 / VIX / TNX 取样）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 80.88 | −0.55 |
| INTC | 57.58 | −5.92 |
| NOK | 7.97 | −3.74 |
| SPCX | 137.43 | −1.79 |
| DIA | 521.86 | −0.12 |
| SPY | 750.34 | −0.90 |
| QQQ | 674.35 | −2.01 |
| NVDA | 160.10 | −3.66 |
| AMD | 530.96 | −9.28 |
| NBIS | 112.13 | −12.83 |
| CRWV | 50.44 | −10.88 |
| MSFT | 523.39 | +0.07 |
| TSM | 394.47 | −2.72 |
| MU | 762.50 | −4.50 |
| AMAT | 357.08 | −6.27 |
| SNDK | 856.21 | −8.67 |
| DELL | 340.64 | −8.23 |
| LITE | 577.31 | −7.58 |
| USO | 145.70 | −0.25 |

（`DIA` / `SPY` / `QQQ` / `USO` 为 ETF 代理，不是现金股指或原油期货。10 年期收益率见 CNBC 约 10:40 ET 的 5.15%。）

### 结论与推送

- `material_new_holding_event` = **false**（持仓四标的本窗无新 8-K / 官方声明；Finnhub 持仓窗内 0；INTC 约 −5.9% 为价量，没有公司官方交叉）
- `major_macro` = **false**（本窗无新的美国官方宏观「重大」打印：十月 PPI 已在盘前 SHORT；EIA 天然气库存为例行周报已记不升格；Logan 官网讲稿的政策句是 11/10 讲话的复述；Collins 官网 PDF 禁运在上档 09:10 ET，本档补文本不升格；2027 年 FOMC 日程已在 11/12 记下；鲍曼 10:50 / Nowcast 12:45 / 杰斐逊 19:00 均未到点或未见新打印）
- `should_push_user` = **false**（SILENT：无新的持仓硬事件，也无新的重大宏观；不向峰哥短推「无变化」）

生成：2026-11-13 23:4x HKT · #134 盘中新闻（定时·部分降级·第二档·MacBook与Mac mini均离线·持仓快照·关注暂不可用·Finnhub 67/67·EDGAR 67/67·Yahoo 403·SILENT） · 只读

## 盘中 · 2026-11-13 约 11:38 ET（00:38 HKT Sat Nov 14）· 定时 · 盘中新闻 · 第三档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第三档**盘中；slot=`third ~11:38 ET / 00:38 HKT`；触发 UTC `2026-11-13T16:38:38.170Z`；接第二档终点 ≈ **10:43 ET**；**OBS-038 同日第三档盘中旗标**（盘前已 SHORT 的官方十月 PPI，以及已跟踪的 Starshield、SpaceX–Tesla 媒体并购洽谈、NVDA 8-K 首席执行官更迭、十月 CPI / NFP / 中期选举、11/12 已记不升格的 2027 年 FOMC 日程修订与支付服务定价、第二档已记不升格的 EIA 周度天然气库存 / Logan 官网讲稿 / Collins 09:10 ET 官网 PDF，以及 i1/i2 已记的 Bessent / Goolsbee 媒体转述一律标「续」，不把上档正文当本窗新发现）；OBS-036：相对 :34 档约 **+5 分钟**（触发 16:38:38.170Z ≈ 11:38:38 ET / 00:38:38 HKT），属排队延迟，只记**勿改 cron**；本窗条目均重新拉源判定；周五常规交易日，港时已过午夜）
时间窗（美东）：**2026-11-13 10:43 – 约 11:38 ET**（港时约 23:43 HKT Fri – 00:38 HKT Sat；公开源 / Finnhub / EDGAR 过滤至约 11:50 ET；EST UTC−5）
行情状态：RTH 已开约 2 小时 8 分钟（触发时）。Yahoo Finance chart 本档全部 **403**，现金股指 / 期货 / VIX / 10 年期收益率没有 Yahoo 取样。个股与 ETF 用 Finnhub quote，取样约 **11:39 ET / 00:39 HKT**（相对周四收盘）。相对第二档约 10:44 ET：主要 ETF 几乎走平，道指 ETF `DIA` 约 **−0.16%**（上档 −0.12%），标普 ETF `SPY` 约 **−0.90%**，纳指 ETF `QQQ` 约 **−2.01%**。持仓里英特尔自日内低约 $57 略回升：INTC 约 **$58.02（−5.20%）**（上档 $57.58 / −5.92%）；NOK 仍约 **$7.97（−3.74%）**；SPCX 约 **$137.95（−1.42%）**；IBKR 约 **$81.08（−0.31%）**。选股里半导体与云基建继续偏弱：NVDA 约 **$159.89（−3.79%）**，日内低约 $158.39；AMD 约 **$522.15（−10.79%）**，触及取样时的日内低；DELL 约 **$332.29（−10.48%）**，跌幅较上档加深。CNBC 直播页（[Live updates](https://www.cnbc.com/2026/11/12/stock-market-today-live-updates.html)）约 **11:35 ET** 更新标题为纳指下跌、英伟达继续走弱，但「主要平均指数本周仍上涨」。本档没有可用的 TNX / VIX 取样，**不以媒体股指点位替代 11:39 的 ETF 取样**，也不沿用上档约 10:40 ET 的 10 年期收益率 5.15%。

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`），Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。空结果**不能当成已清仓**。
- 选股：64 只，沿用现役 `stock_picks.json` 种子（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- 关注：**关注列表暂不可用**（本档两台机器均离线，无法 HMAC 读取 `/assistant/v1/watchlist`）；上次成功读取 **2026-11-12 21:37 HKT** 盘前档 MacBook HMAC，follow 空、watch=NOK（NOK 已在持仓）。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（429 补拉成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **89**；本窗公司新闻命中 **20**；持仓窗内 **2**（SPCX 2 / IBKR 0 / INTC 0 / NOK 0，且两条均为 Yahoo 软稿，见持仓）；general **0**。源站公司新闻本窗多为 Yahoo 专题/评论在 10:43–11:04 ET 入索引，CNBC 盘中快讯与分析师稿仍主要靠 RSS / Google News。
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **10:43 – 约 11:50 ET**，**67/67 读取成功**，本窗命中 **5**；**持仓四标的新申报 0**。非持仓见下。
- 公开 RSS ✅：CNBC Top **8** / Economy **2** / Markets **2** / Tech **4**；**Fed press_all 0**、**press_monetary 0**。Yahoo Finance 个股 RSS 本档全部 **403**；Google News RSS 可用。
- 官网：理事会讲话 RSS / 2026 年讲话页最新仍是 11/12 Barr、11/10 Bowman，**未见 11/13 Bowman 新条目**（10:50 ET 的 `bowman20261113a.htm` 为 Page not Found）。达拉斯联储已有 Logan 11/13 官网讲稿页（[lkl261113](https://www.dallasfed.org/news/speeches/logan/2026/lkl261113)，内容属上档 09:40 ET 窗口，本档只见媒体跟进）。财政部新闻稿页可见日期截至 **11/11**，本窗无 11/13 新稿。英特尔新闻稿最新一条为 **11/12 15:30 ET** 的 RadixArk 合作，不在本窗。BLS PPI 页本档 403（官方打印已在盘前核实）。SpaceX / Nokia 官网本档被拦。

### 1. 宏观

1. **美国官方宏观打印**：本窗 **10:43–11:38 ET 无新的重大官方数据**。十月 PPI 已在盘前 SHORT，CNBC 10:44 ET 等为同一打印的跟进稿，**续、不另抬**。EIA 周度天然气库存已在第二档记下、不升格。Baker Hughes 钻机数日历在 **13:00 ET**，尚未到点。
2. **鲍曼 10:50 ET（本窗开始后已到点，官网无讲稿，不抬）**：理事会日历为 Vice Chair for Supervision Michelle W. Bowman 虚拟讨论「Supervision and Regulation」，Connecticut Bankers Association Annual Meeting。理事会讲话 RSS 与 2026 年讲话页截至本档拉源仍无 11/13 新条目，预定 URL 返回 Page not Found。没有官网文本，不把媒体转述当成新的重大宏观。
3. **Collins Bloomberg 10:35 ET / Logan 媒体跟进**：Collins 10:35 ET 彭博电视访谈落在上档末端、本窗开头，波士顿联储与理事会本档仍无新的访谈逐字稿。路透约 11:08 ET 写 Logan 称国债市场运行「非常好」、美联储需要加强支持工具，对应达拉斯联储已在第二档记录的 [11/13 官网讲稿](https://www.dallasfed.org/news/speeches/logan/2026/lkl261113)（银行融资 / 运行就绪；鹰派通胀句复述 11/10），**续、不另抬**。
4. **Bessent / Lutnick（媒体转述，不是财政部或商务部官网原稿，不另抬）**：财政部长 Bessent 谈英伟达芯片「泄漏」、以及不应因与伊朗相关的能源冲击而加息，已在第一、二档记下。CNBC 约 11:03 ET 更新的 [Bessent 稿](https://www.cnbc.com/2026/11/13/us-inflation-outlook-federal-reserve-rate-hike.html)（初稿时间戳约 05:00 ET）补充称，Bessent 对 CNBC 说财政部等长期支持限制 Megaspeed、但主管在商务部。另有 CNBC 约 10:49 ET 更新：商务部长 Lutnick **据 NBC 报道**已同意于 **12 月 10 日**自愿出席参议院银行委员会作证（[稿](https://www.cnbc.com/2026/11/13/nvidia-scandal-lutnick-chip-sales.html)）。财政部新闻稿页本窗无 11/13 新稿；商务部/委员会官网本档未核到对应原文。Al Jazeera 等「美伊冲突 / 能源冲击与加息」一类标题，在没有美国官方文本交叉的情况下**不作为依据、不升格**。
5. **本日其余日历（尚未到点或不另抬）**：旧金山联储 Daly **12:00 ET** 主持讨论尚未到点；纽约联储 Staff Nowcast 官方日历仍是今日 **12:45 ET**，本档未见新打印；杰斐逊今日 **19:00 ET**（理事会日历，加州大学圣地亚哥）。2027 年 FOMC 日程修订已在 11/12 记下、不升格。

### 2. 公司（与股票池求交）

#### 持仓命中

- **无新的持仓硬事件**（无新 8-K / 官网声明 / EDGAR 持仓申报）。
- Finnhub 持仓窗内 2 条均挂在 **SPCX**，来源 Yahoo，**不是 SpaceX 官网或 SEC 申报**：10:43 ET 为 K2 Space 联合创始人访谈（软稿误挂）；10:45 ET 为「30 日跌逾 13%、某卖方展望 12 个月大涨」一类评论。IBKR / INTC / NOK 窗内 0 条。
- 英特尔股价仍弱（约 −5.20%），但公司新闻稿最新一条是 **11/12 15:30 ET** 的 RadixArk 合作，不在本窗；本窗无新的英特尔官网或 8-K。INTC 跌幅是价量，没有公司官方交叉，**不构成** `material_new_holding_event`。
- IBKR / NOK / SPCX 本窗无官网新稿（IBKR 投资人页本档 404；Nokia / SpaceX 官网被拦；Google News 的 IBKR / Anthropic IPO 稿为媒体推测，不是公司公告）。

#### 选股 / 关注命中（摘要）

- 关注列表本档暂不可用，不单独列关注命中。
- **NVDA（选股，续 8-K，不升格为持仓事件）**：CNBC 约 11:24 ET，[HSBC 分析师 Frank Lee 将英伟达由买入下调至持有](https://www.cnbc.com/2026/11/13/hsbc-downgrades-nvidia-says-stock-to-struggle-until-new-ceo-named.html)，目标价由 $365 调至 $170，稿称相对当时股价上行空间约 2.3%。这是卖方评级，不是公司 8-K 或官网新声明。股价取样约 $159.89（−3.79%）。Finnhub/Yahoo 另有多条黄仁勋离职后的评论稿，视为已跟踪事件的跟进。
- **NBIS / CRWV（选股）**：Finnhub 11:04 ET Yahoo 稿写 Nebius 大跌、Baird 与 BofA 因数据中心延期下调目标价，并提到 CoreWeave 与英伟达跟跌。取样：NBIS 约 $115.41（−10.28%，上档曾见 −12.83%），CRWV 约 $51.06（−9.79%）。均为分析师/价量，未见两家公司本窗官方声明。
- **MSFT（选股）**：CNBC 约 11:38 ET 更新称微软表示邮件投递与服务可用性在更多基础设施上「正在改善」（[稿](https://www.cnbc.com/2026/11/12/microsoft-outage-outlook-aws-google.html)；公司约 10:30 ET 已有恢复进展更新，属上档末端）。取样 MSFT 约 $523.53（+0.10%）。运营事件跟进，不是重大宏观。
- **其他价量（不升格）**：AMD 约 −10.79%、DELL 约 −10.48%（跌幅较上档加深）、SNDK 约 −8.60%、LITE 约 −6.93%、AMAT 约 −6.01%、MU 约 −5.18%。AMAT 有 RBC 观点稿（Finnhub 10:52 ET），不是公司官网。AAPL 有 Bernstein「继续买入」一类评论（CNBC 11:31 ET）；Cerebras 财报/微软合作在宇宙之外，不展开。

### SEC EDGAR（11/13 10:43 ET – 约 11:50 ET）

读取 **67/67**，命中 **5**，持仓申报 **0**：

- JPM **424B2** 两份（均 11:11 ET）：例行预定价 / 定价补充，结构化票据。
- B（Barrick Mining）**6-K**（11:19 ET）+ **424B3**（11:23 ET）：修订并重述股息再投资计划，自 2026-11-12 起管理人改为 Computershare Trust Company of Canada；例行计划修订，不是新的经营或储量公告。[6-K 索引](https://www.sec.gov/Archives/edgar/data/756894/000119312526459727/0001193125-26-459727-index.htm)
- SMR（NuScale Power）**SCHEDULE 13G/A**（11:00 ET）：Van Eck Associates Corp（IA）报告受益所有约 28,046,447 股、占类别 **6.8%**；例行 13G 修正。[索引](https://www.sec.gov/Archives/edgar/data/1822966/000086917826000111/0000869178-26-000111-index.htm)

### 行情样本（Finnhub quote，约 11:39 ET；相对周四收盘。Yahoo chart 本档 403，无现金股指 / 期货 / VIX / TNX 取样）

| 代码 | 价 | 涨跌% |
|------|------|------|
| IBKR | 81.08 | −0.31 |
| INTC | 58.02 | −5.20 |
| NOK | 7.97 | −3.74 |
| SPCX | 137.95 | −1.42 |
| DIA | 521.63 | −0.16 |
| SPY | 750.27 | −0.90 |
| QQQ | 674.31 | −2.01 |
| NVDA | 159.89 | −3.79 |
| AMD | 522.15 | −10.79 |
| NBIS | 115.41 | −10.28 |
| CRWV | 51.06 | −9.79 |
| MSFT | 523.53 | +0.10 |
| TSM | 393.99 | −2.84 |
| MU | 757.11 | −5.18 |
| AMAT | 358.04 | −6.01 |
| SNDK | 856.84 | −8.60 |
| DELL | 332.29 | −10.48 |
| LITE | 581.37 | −6.93 |
| META | 632.11 | +1.36 |
| AAPL | 358.41 | +0.99 |
| USO | 145.25 | −0.56 |

（`DIA` / `SPY` / `QQQ` / `USO` 为 ETF 代理，不是现金股指或原油期货。本档无可用的 10 年期收益率取样。）

### 结论与推送

- `material_new_holding_event` = **false**（持仓四标的本窗无新 8-K / 官方声明；Finnhub 持仓窗内 2 条为 SPCX Yahoo 软稿；INTC 约 −5.2% 为价量，没有公司官方交叉）
- `major_macro` = **false**（本窗无新的美国官方宏观「重大」打印：十月 PPI 已在盘前 SHORT；鲍曼 10:50 ET 已到点但官网无讲稿；Logan / Collins / EIA / 2027 FOMC 日程均为续；Bessent / Lutnick 仍为媒体转述，财政部官网无 11/13 新稿）
- `should_push_user` = **false**（SILENT：无新的持仓硬事件，也无新的重大宏观；不向峰哥短推「无变化」）

生成：2026-11-14 00:4x HKT · #134 盘中新闻（定时·部分降级·第三档·MacBook与Mac mini均离线·持仓快照·关注暂不可用·Finnhub 67/67·EDGAR 67/67·Yahoo 403·SILENT） · 只读

## 盘中 · 2026-11-13 约 12:35 ET（01:35 HKT Sat Nov 14）· 定时 · 盘中新闻 · 第四档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第四档**盘中；slot=`fourth ~12:35 ET / 01:35 HKT`；触发 UTC `2026-11-13T17:35:09.504Z`；接第三档终点 ≈ **11:38 ET**；**OBS-038 同日第四档盘中旗标**（盘前已 SHORT 的官方十月 PPI，以及已跟踪的 Starshield、SpaceX–Tesla 媒体并购洽谈、NVDA 8-K 首席执行官更迭、十月 CPI / NFP / 中期选举、11/12 已记不升格的 2027 年 FOMC 日程修订与支付服务定价、第二档已记不升格的 EIA 周度天然气库存 / Logan 官网讲稿 / Collins 09:10 ET 官网 PDF、第三档已记的鲍曼 10:50 ET 官网无讲稿，以及 i1–i3 已记的 Bessent / Goolsbee / Lutnick 媒体转述、HSBC 下调 NVDA 评级、NBIS/CRWV 目标价下调评论、MSFT 邮件/可用性恢复跟进、INTC 价量跌幅无公司官方交叉一律标「续」，不把上档正文当本窗新发现）；OBS-036：相对 :34 档约 **+1 分钟**（触发 17:35:09.504Z ≈ 12:35:09 ET / 01:35:09 HKT），属排队延迟，只记**勿改 cron**；本窗条目均重新拉源判定；周五常规交易日，港时已过午夜）
时间窗（美东）：**2026-11-13 11:38 – 约 12:35 ET**（港时约 00:38 – 01:35 HKT Sat；公开源 / Finnhub / EDGAR 过滤至约 12:50 ET，纽约联储 Staff Nowcast 专页补查至约 **12:51 ET**；EST UTC−5）
行情状态：RTH 已开约 2 小时 35 分钟（触发时）。Yahoo Finance chart 本档全部 **403**，现金股指 / 期货 / VIX / 10 年期收益率没有 Yahoo 取样。个股与 ETF 用 Finnhub quote，取样约 **12:38–12:39 ET / 01:38–01:39 HKT**（相对周四收盘）。相对第三档约 11:39 ET：主要 ETF 略收回，道指 ETF `DIA` 约 **−0.04%**（上档 −0.16%），标普 ETF `SPY` 约 **−0.68%**（上档 −0.90%），纳指 ETF `QQQ` 约 **−1.60%**（上档 −2.01%）。持仓里英特尔自约 −5.20% 收窄：INTC 约 **$58.77（−3.97%）**（上档 $58.02）；NOK 约 **$8.02（−3.14%）**；SPCX 约 **$138.84（−0.79%）**；IBKR 约 **$81.33（0.00%）**。选股里半导体与云基建仍偏弱但较短线低点有所回升：NVDA 约 **$161.09（−3.07%）**，日内低仍约 $158.39；AMD 约 **$524.12（−10.45%）**；DELL 约 **$340.17（−8.35%）**（上档曾见 −10.48%）；CRWV 约 **$52.29（−7.61%）**。CNBC 直播页（[Live updates](https://www.cnbc.com/2026/11/12/stock-market-today-live-updates.html)，11/13 同路径 URL 本档 **404**，仍用 11/12 页；`dateModified` 约 **12:36:49 ET**）当时写纳指约 **−1.2%**、标普约 **−0.7%**、道指跌约 **47 点（−0.1%）**，并称主要平均指数本周仍上涨（纳指约 +2%、标普逾 +2%、道指接近 +2%）。**不以媒体股指点位替代 12:38–12:39 的 ETF 取样**，本档也无可用的 TNX / VIX 取样，不沿用上档约 10:40 ET 的 10 年期收益率。

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`），Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。空结果**不能当成已清仓**。
- 选股：64 只，沿用现役 `stock_picks.json` 种子（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- 关注：**关注列表暂不可用**（本档两台机器均离线，无法 HMAC 读取 `/assistant/v1/watchlist`）；上次成功读取 **2026-11-12 21:37 HKT** 盘前档 MacBook HMAC，follow 空、watch=NOK（NOK 已在持仓）。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（429 补拉成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **89**；本窗公司新闻命中 **0**；持仓窗内 **0**（IBKR 0 / INTC 0 / NOK 0 / SPCX 0）；general **0**。源站公司新闻本窗 0 条入索引，盘中稿主要靠 CNBC RSS、Google News 与官网 / EDGAR。
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **11:38 – 约 12:50 ET**，**67/67 读取成功**，本窗命中 **7**；**持仓申报 1**（NOK **6-K**，12:05 ET，见持仓）。非持仓见下。
- 公开 RSS ✅：CNBC Top **7** / Economy **1** / Markets **2** / Tech **1**；**Fed press_all 0**、**press_monetary 0**。Yahoo Finance 个股 RSS 本档全部 **403**；Google News RSS 可用。
- 官网：理事会讲话 RSS / 2026 年讲话页最新仍是 11/12 Barr、11/10 Bowman，**未见 11/13 Bowman 新条目**（`bowman20261113a.htm` 仍为 Page not Found）。旧金山联储 Daly **12:00 ET / 9:00 a.m. PT** 的 UNLV 对话已到点，活动页在，**官网无讲稿**。纽约联储 Staff Nowcast 官方日历仍是今日 **12:45 ET**，专页补查至约 12:51 ET 仍见 2026-10-30 技术故障「later today」提示，**无 11/13 新打印**。财政部新闻稿页本窗新增 11/13 [sb0689](https://home.treasury.gov/news/press-releases/sb0689/)（约 12:00 ET / 17:00Z）OFAC 制裁危地马拉贩毒组织，见宏观。英特尔新闻稿最新一条仍为 **11/12 15:30 ET** 的 RadixArk 合作，不在本窗（新闻稿 RSS 本档 403）。BLS PPI 页本档 403（官方打印已在盘前核实）。SpaceX / Nokia 官网本档被拦。IBKR 投资人页本档 404。Baker Hughes 钻机数日历在 **13:00 ET**，尚未到点。

### 1. 宏观

1. **美国官方宏观打印**：本窗无新的重大官方数据打印。十月 PPI 已在盘前 SHORT，CNBC 直播与午盘稿继续复述同一组数字，**续、不另抬**。EIA 周度天然气库存已在第二档记下、不升格。Baker Hughes 钻机数日历在 **13:00 ET**，尚未到点，不预判。
2. **财政部官网新稿（12:00 ET，记低、不升格为重大宏观）**：财政部新闻稿页出现 11/13 条目 [Treasury Sanctions Guatemalan Drug Trafficking Organizations Supporting Mexican Narco-Terrorist Cartels](https://home.treasury.gov/news/press-releases/sb0689/)（`datetime` **2026-11-13T17:00:00Z** ≈ 12:00 ET）。OFAC 根据 E.O. 14059 与经修订的 E.O. 13224，制裁危地马拉的 Los Mendoza DTO 与 Los Huistas DTO，指其向锡纳罗亚卡特尔与 CJNG 提供支持；财政部长 Bessent 在稿中有官方引语。上档财政部新闻稿页可见日期截至 11/11，这份是本窗首次核对到的 11/13 官网文本，但属于缉毒 / 制裁行动，**不是利率、通胀或财政的宏观打印**，**不另抬 major_macro**。Bessent 关于英伟达芯片「泄漏」、以及不应因与伊朗相关的能源冲击而加息等，仍只见 CNBC 等媒体转述（约 12:06 ET 更新的同一篇已跟踪稿），财政部此份 sb0689 **并未交叉那些表态**，Lutnick 出席国会一事亦仍无商务部/委员会官网原文，**续、不另抬**。
3. **Daly 12:00 ET（已到点，官网无讲稿，不抬）**：旧金山联储活动页列为 [A Conversation with Mary C. Daly at UNLV’s 2026 Economic Forecast](https://www.frbsf.org/news-and-media/events/2026/11/conversation-mary-c-daly-unlv-2026-economic-forecast/)，时间 **9:00 a.m. PT**（= 12:00 ET），由 UNLV CBER 的 Andrew Woods 主持。活动页正文仍是「will participate」，讲话索引未见 11/13 新讲稿，试探性讲稿路径返回 Page Not Found。没有官网文本，不把媒体转述当成新的重大宏观。
4. **纽约联储 Staff Nowcast 12:45 ET（延伸窗内补查，未见新打印，不抬）**：官方 11 月指标日历仍列今日 **12:45 ET**。专页在约 12:41 ET 与约 **12:51 ET** 两次拉取，均仍显示 2026-10-30 技术故障「将于今日晚些时候发布」的提示，页内不见 11/13 日期或新的 GDP nowcast 数字；纽联储新闻页本档也无对应新稿。**不把日历项当成已发布的官方打印**。
5. **鲍曼 / Collins / Logan（续，不另抬）**：鲍曼 10:50 ET 讨论已在第三档到点，本档理事会讲话 RSS 与 2026 年讲话页仍无 11/13 新条目，`bowman20261113a.htm` 仍为 Page not Found。Seeking Alpha 约 12:02 ET 等媒体稿不是官网文本。Collins「可能再加息」一类标题、Logan 流动性工具表述，均对应已在第二档记录的官网 PDF / 讲稿，**续、不另抬**。杰斐逊今日 **19:00 ET** 尚未到点。

### 2. 公司（与股票池求交）

#### 持仓命中

- **无新的持仓硬事件**（无新 8-K / 公司官网声明；无足以升格的经营或业绩披露）。
- **【持仓】NOK · EDGAR 6-K（12:05:26 ET 受理，记低、不升格）**：诺基亚 [Form 6-K](https://www.sec.gov/Archives/edgar/data/924613/000110465926126794/0001104659-26-126794-index.htm)（主键 [tm2629738d1_6k.htm](https://www.sec.gov/Archives/edgar/data/924613/000110465926126794/tm2629738d1_6k.htm)）包裹七份欧盟市场滥用条例第 19 条「管理人员交易」通知，赫尔辛基交易所新闻稿标注 **2026-11-13 17:00 EET**（≈ 10:00 ET，早于本窗；SEC 受理在本窗）。交易日均为 **2026-11-12**，场所 XHEL，性质均为 **ACQUISITION**，单价均为 **7.6301 欧元**：Fisk, Louise 235 股；Hanrahan, Victoria 6 股；Heard, David 1,139 股；Mahajan, Pallavi 89 股；Owczarek, Konstanty 115 股；Prosi, Stephan 225 股；Sahgal, Raghav 2,590 股。七人均标注 Other senior manager，合计 **4,399** 股。属例行内部人购股通知，不是新的业绩、并购或指引，**不构成** `material_new_holding_event`。Nokia 新闻室本档被拦，未见公司新闻稿页交叉。
- Finnhub 持仓窗内 **0** 条。IBKR / INTC / SPCX 本窗无新申报、无官网新稿（IBKR 投资人页 404；SpaceX 官网被拦）。Google News 约 11:59 ET 仍有 SpaceX–Tesla 并购一类媒体稿（Gadget Review），**仍无 8-K、无双方官方确认，不够抬**。INTC 股价已从约 −5.20% 收窄至约 −3.97%，公司新闻稿最新一条仍是 11/12 RadixArk 合作，本窗无新的英特尔官网或 8-K；价量**不构成**硬事件。
- 取样：IBKR 约 $81.33（0.00%），INTC 约 $58.77（−3.97%），NOK 约 $8.02（−3.14%），SPCX 约 $138.84（−0.79%）。

#### 选股 / 关注命中（摘要）

- 关注列表本档暂不可用，不单独列关注命中。
- **NVDA（选股，续 8-K 与 HSBC 下调，不升格）**：CNBC 直播与约 12:01 ET 顾问调查、12:20 ET 午盘异动稿，仍是黄仁勋去职后的消化；HSBC 下调至持有已在第三档记下。取样约 $161.09（−3.07%），较上档 $159.89 略回升。不是新的公司 8-K 或官网声明。
- **NBIS / CRWV / AMD / DELL 等（选股）**：仍是分析师与价量跟进，未见本窗官方声明。取样：NBIS 约 $116.08（−9.76%），CRWV 约 $52.29（−7.61%），AMD 约 $524.12（−10.45%），DELL 约 $340.17（−8.35%）。标**续**，不另抬。
- **MSFT / AAPL（选股）**：微软邮件与可用性「正在改善」已在上档记下，CNBC 约 11:49 ET 为同一跟进；AAPL 的 Bernstein「继续买入」评论约 12:07 ET 亦为已跟踪卖方观点。取样 MSFT 约 $523.98（+0.19%），AAPL 约 $358.08（+0.90%）。不另抬。

### SEC EDGAR（11/13 11:38 ET – 约 12:50 ET）

读取 **67/67**，命中 **7**，持仓申报 **1**：

- NOK **6-K**（12:05 ET）：管理人员交易通知，详见持仓；例行 MAR 第 19 条披露，不升格。[索引](https://www.sec.gov/Archives/edgar/data/924613/000110465926126794/0001104659-26-126794-index.htm)
- JPM **424B2** 五份（11:44、11:46、11:49、12:19、12:27 ET）：例行预定价 / 定价补充，结构化票据。
- BRK.B **FWP**（11:57 ET）：自由撰写招股说明书，例行票据发行相关沟通（参与方包括 Mizuho Securities USA LLC、Merrill Lynch International），不是新的经营公告。[索引](https://www.sec.gov/Archives/edgar/data/1067983/000119312526459815/0001193125-26-459815-index.htm)

### 行情样本（Finnhub quote，约 12:38–12:39 ET；相对周四收盘。Yahoo chart 本档 403，无现金股指 / 期货 / VIX / TNX 取样）

| 代码 | 价 | 涨跌% |
|------|------|------|
| IBKR | 81.33 | 0.00 |
| INTC | 58.77 | −3.97 |
| NOK | 8.02 | −3.14 |
| SPCX | 138.84 | −0.79 |
| DIA | 522.24 | −0.04 |
| SPY | 751.94 | −0.68 |
| QQQ | 677.13 | −1.60 |
| NVDA | 161.09 | −3.07 |
| AMD | 524.12 | −10.45 |
| NBIS | 116.08 | −9.76 |
| CRWV | 52.29 | −7.61 |
| MSFT | 523.98 | +0.19 |
| TSM | 396.24 | −2.28 |
| MU | 763.69 | −4.35 |
| AMAT | 363.52 | −4.58 |
| SNDK | 863.73 | −7.86 |
| DELL | 340.17 | −8.35 |
| LITE | 591.32 | −5.34 |
| META | 634.85 | +1.80 |
| AAPL | 358.08 | +0.90 |
| USO | 145.27 | −0.55 |

（`DIA` / `SPY` / `QQQ` / `USO` 为 ETF 代理，不是现金股指或原油期货。本档无可用的 10 年期收益率取样。）

### 结论与推送

- `material_new_holding_event` = **false**（持仓四标的本窗无新 8-K / 公司官网声明；NOK 6-K 为例行管理人员购股通知，不升格；Finnhub 持仓窗内 0；INTC 约 −3.97% 为价量，没有本窗公司官方交叉）
- `major_macro` = **false**（本窗无新的美国官方宏观「重大」打印：十月 PPI 已在盘前 SHORT；财政部 sb0689 为 OFAC 制裁稿，已记不升格；Daly 12:00 官网无讲稿；Nowcast 12:45 延伸窗内未见新打印；鲍曼仍无官网讲稿；Logan / Collins / EIA / 2027 FOMC 日程均为续；Bessent 芯片/加息表态仍为媒体转述）
- `should_push_user` = **false**（SILENT：无新的持仓硬事件，也无新的重大宏观；不向峰哥短推「无变化」）

生成：2026-11-14 01:5x HKT · #134 盘中新闻（定时·部分降级·第四档·MacBook与Mac mini均离线·持仓快照·关注暂不可用·Finnhub 67/67·EDGAR 67/67·Yahoo 403·SILENT） · 只读

## 盘中 · 2026-11-13 约 13:35 ET（02:35 HKT Sat Nov 14）· 定时 · 盘中新闻 · 第五档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第五档**盘中；slot=`fifth ~13:35 ET / 02:35 HKT`；触发 UTC `2026-11-13T18:35:56.912Z`；接第四档终点 ≈ **12:35 ET**；**OBS-038 同日第五档盘中旗标**（盘前已 SHORT 的官方十月 PPI，以及已跟踪的 Starshield、SpaceX–Tesla 媒体并购洽谈、NVDA 8-K 首席执行官更迭、十月 CPI / NFP / 中期选举、11/12 已记不升格的 2027 年 FOMC 日程修订与支付服务定价、第二档已记不升格的 EIA 周度天然气库存 / Logan 官网讲稿 / Collins 09:10 ET 官网 PDF、第三档已记的鲍曼 10:50 ET 官网无讲稿、第四档已记不升格的财政部 sb0689 OFAC 制裁与 NOK 6-K 管理人员购股通知，以及 i1–i4 已记的 Bessent / Goolsbee / Lutnick 媒体转述、HSBC 下调 NVDA 评级、NBIS/CRWV 目标价下调评论、MSFT 邮件/可用性恢复跟进、INTC 价量跌幅无公司官方交叉一律标「续」，不把上档正文当本窗新发现）；OBS-036：相对 :34 档约 **+2 分钟**（触发 18:35:56.912Z ≈ 13:35:56 ET / 02:35:56 HKT），属排队延迟，只记**勿改 cron**；本窗条目均重新拉源判定；周五常规交易日，港时已过午夜）
时间窗（美东）：**2026-11-13 12:35 – 约 13:35 ET**（港时约 01:35 – 02:35 HKT Sat；公开源 / Finnhub / EDGAR 过滤至约 13:50 ET；EST UTC−5）
行情状态：RTH 已开约 4 小时 6 分钟（触发时）。Yahoo Finance chart 本档全部 **403**，现金股指 / 期货 / VIX / 10 年期收益率没有 Yahoo 取样；Finnhub 对 `^VIX` / `^TNX` / `CL=F` 等探测也无可用报价（`WTI` 符号返回的 $3.31 **不可用，不引用**）。个股与 ETF 用 Finnhub quote，取样约 **13:36–13:37 ET / 02:36–02:37 HKT**（相对周四收盘）。相对第四档约 12:38–12:39 ET：主要 ETF 几乎走平，道指 ETF `DIA` 约 **−0.05%**（上档 −0.04%），标普 ETF `SPY` 约 **−0.66%**（上档 −0.68%），纳指 ETF `QQQ` 约 **−1.53%**（上档 −1.60%）。持仓：IBKR 约 **$81.54（+0.26%）**（上档 $81.33、0.00%）；INTC 约 **$59.03（−3.55%）**（上档 $58.77、−3.97%）；NOK 约 **$8.02（−3.14%）**，与上档相同；SPCX 约 **$139.92（−0.01%）**（上档 $138.84、−0.79%）。选股里半导体与云基建仍偏弱、较短线低点略回升：NVDA 约 **$161.57（−2.78%）**，日内高约 $170.00 / 低约 $158.39；AMD 约 **$526.42（−10.06%）**；DELL 约 **$342.99（−7.59%）**；CRWV 约 **$52.44（−7.35%）**；NBIS 约 **$118.17（−8.14%）**。CNBC 11/13 直播路径本档仍 **404**；11/12 页 `dateModified` 仍约 **12:36:49 ET**（与上档相同，本窗无更新）。另有 CNBC 12:39 ET 稿写 10 年期美债收益率约 **5.17%**（交易员在消化已公布的十月 PPI），**这是媒体数字，不是本档自己的 TNX 取样，不以之替代 ETF 报价**。CNBC 13:32 ET 「最大变动」稿还写苹果盘中创约 **$360.80** 纪录、市值逾 $5.2 万亿；本档 Finnhub 13:36 ET 取样 AAPL **$357.77（+0.81%）**、日内高 **$360.83**，时点不同，不以媒体点位替代取样。

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`），Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。空结果**不能当成已清仓**。
- 选股：64 只，沿用现役 `stock_picks.json` 种子（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- 关注：**关注列表暂不可用**（本档两台机器均离线，无法 HMAC 读取 `/assistant/v1/watchlist`）；上次成功读取 **2026-11-12 21:37 HKT** 盘前档 MacBook HMAC，follow 空、watch=NOK（NOK 已在持仓）。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（429 补拉成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **89**；本窗命中 **26**；持仓窗内 **2**（SPCX 2 / IBKR 0 / INTC 0 / NOK 0，且两条均为 Anthropic IPO 软稿误挂，见持仓）；general **1**（CNBC Investing Club「股市走低的共同主题」，非官方宏观打印）。源站公司新闻索引最晚约 **12:54 ET**，13:00 之后的午后稿主要靠 CNBC RSS、Google News 与官网 / EDGAR，尚未进入 Finnhub 公司新闻索引。
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **12:35 – 约 13:50 ET**，**67/67 读取成功**，本窗命中 **7**；**持仓四标的新申报 0**。非持仓：JPM **424B2** 六份（例行结构化票据）、OKLO **144**（12:37 ET，拟出售证券通知；索引页本档 403，未展开份数）。
- 其他降级：Yahoo 个股 RSS / chart **403**；SpaceX updates、Nokia 新闻室 / 投资者页、Baker Hughes 钻机数官网（`rigcount.bakerhughes.com` 及 gcs-web）本档 **403**；纽约联储 Nowcast CSV / data 端点返回 HTML 而非数据文件；财政部讲话页超时；CNBC 11/13 直播 URL **404**。

### 1. 宏观

- **续 · 官方十月 PPI / 10 年期收益率媒体数字**：CNBC 12:39 ET 稿称 10 年期美债收益率至约 **5.17%**，并复述已公布的十月 PPI（季调环比 +0.3% 低于共识 0.4%，同比 +6.5%）。官方打印已在盘前 SHORT，本窗无新的 BLS 打印，不升格。
- **续 · 纽约联储 Staff Nowcast**：官方日历仍是今日 **12:45 ET**。专页本档再查，仍见 2026-10-30 技术故障「later today」提示；数据 CSV / JSON 端点返回 HTML，**无 11/13 新打印**。Google News 本窗 Nowcast 查询 0 条。不升格。
- **续 · Daly 12:00 ET / 9:00 a.m. PT UNLV 对话**：旧金山联储活动页仍在，正文仍是「will participate」预告，**官网无讲稿**。讲话索引最新正式讲稿仍看不到今日 UNLV 条目（`bowman20261113a.htm` / `b.htm` 仍为 Page not Found，与鲍曼无关但一并复核）。媒体有「更多加息 / AI 对招工」等转述（FXStreet、Investing.com、Seeking Alpha），**没有官网文本，不升格**。
- **续 · 鲍曼 10:50 ET**：理事会 `bowman20261113a.htm` / `b.htm` 仍为 Page not Found；讲话 RSS 最新仍是 11/12 Barr、11/10 Bowman，未见 11/13 新条目。
- **续 · Logan / Collins / Barr**：Dallas Fed / Boston Fed 新闻页本窗未见新的官方讲稿；媒体对 Logan 危机购债与贴现窗口、Boston Fed 住房成本、Barr 与 AI 的复述，均视为已跟踪讲话的媒体转写，不升格。理事会新闻稿 RSS 本窗 0 条新稿。
- **续 · 财政部**：新闻稿列表最新仍是 11/13 [sb0689](https://home.treasury.gov/news/press-releases/sb0689/)（上档已记、不升格的 OFAC 制裁危地马拉贩毒组织）。未见比 sb0689 更新的官方新闻稿。 Bessent 相关「商务部 / 黑名单」为媒体转述，不升格。
- **Baker Hughes 钻机数（日历约 13:00 ET）**：官方 rig count 页本档 **403**，公司新闻室抓取未见标注今日日期的官方打印。媒体口径冲突（OilPrice.com 称美国油井钻机数「hold at 463」，Investing.com 称「六周来首次下降」），**不以媒体数字当作官方打印，不升格**。
- 理事会付款服务定价、2027 年 FOMC 日程、EIA 周度汽油/柴油专页均为续，不升格。

### 2. 公司（与股票池求交）

#### 持仓命中

- **SPCX（软稿误挂，不升格）**：Finnhub 本窗 2 条均挂在 SPCX，实为 Anthropic IPO 报道（估值目标下修；内地/香港机构认购受限「镜像 SpaceX 做法」）。不是 SpaceX / SPCX 的官方声明或 8-K，按误挂记录。SpaceX updates 本档 403。SpaceX–Tesla 并购洽谈仍为媒体复述，无双方官方确认，标「续」。
- **IBKR / INTC / NOK**：Finnhub 本窗公司新闻 0 条；EDGAR 本窗无持仓新申报。IBKR 投资人新闻稿页本档可读，最新仍是 **11/2** 十月经纪指标，无本窗新稿。英特尔新闻室本窗两条 **11/13** 内容为 Web Summit 现场特写与「hyperscale computing」解释性文章，不是新的经营公告或 8-K；最新新闻稿仍为 **11/12** RadixArk 合作（上档已记）。Nokia 新闻室本档 403。INTC / NOK 的价格跌幅（约 −3.55% / −3.14%）没有本窗公司官方交叉，不升格。NOK 上档 6-K 管理人员购股通知不重提为新事件。

#### 选股 / 关注命中（摘要）

- **NVDA（续）**：CNBC 13:31 ET 稿写股价在黄仁勋辞职余波中下跌（标题称约 4%）；本档 13:36 ET 取样约 **−2.78%**，时点不同。官方 IR 头条仍是已跟踪的 CEO 交接与董事会独立成员声明，无本窗新 8-K。不升格。
- **MSFT（续 · 周四停电的周五跟进）**：CNBC 稿首发于周四 15:54 ET，本窗 **13:18 ET** 更新，标题改为「道歉」；文中引发言人周五称「broad recovery and stability」，并称连通中断来自「此前一次网络扩容」问题、未怀疑恶意活动。news.microsoft.com / 官方博客本档未见对应新闻稿。MSFT 13:36 ET 约 **$524.07（+0.20%）**。已在前档跟踪过邮件/可用性恢复，本窗为跟进，不升格。
- **AMD / CRWV / NBIS / DELL / SNDK / MU / AMAT / LITE**：仍是价量与评论稿（目标价、ETF 杠杆、午盘综述），无本窗公司 8-K / 官网硬事件。NBIS 另有「华尔街再下调目标价」类稿，视为已跟踪评论的延续。
- **AAPL**：CNBC 写盘中创约 $360.80 纪录；本档取样 $357.77（+0.81%），日内高 $360.83。无本窗公司官方新公告。
- **TSLA**：Finnhub 12:51 ET 媒体稿称美国网站下架约 $42K 的 Model Y AWD。不是持仓 SPCX 的官方事件，也未见 TSLA 8-K，仅记录，不升格。
- **关注**：列表暂不可用；上次 watch=NOK 已在持仓段覆盖。

### SEC EDGAR（11/13 12:35 ET – 约 13:50 ET）

- 持仓四标的：**0** 份新申报。
- JPM **424B2** 六份（12:37、12:41、13:12、13:28、13:29、13:30 ET）：例行预定价 / 定价补充，结构化票据。
- OKLO **144**（12:37 ET）：拟出售证券的例行通知；索引页本档 403，未核份数，不升格。

### 行情样本（Finnhub quote，约 13:36–13:37 ET；相对周四收盘。Yahoo chart 本档 403，无现金股指 / 期货 / VIX / TNX 取样）

| 代码 | 价 | 涨跌% |
|------|------|------|
| IBKR | 81.54 | +0.26 |
| INTC | 59.03 | −3.55 |
| NOK | 8.02 | −3.14 |
| SPCX | 139.92 | −0.01 |
| DIA | 522.20 | −0.05 |
| SPY | 752.15 | −0.66 |
| QQQ | 677.66 | −1.53 |
| NVDA | 161.57 | −2.78 |
| AMD | 526.42 | −10.06 |
| NBIS | 118.17 | −8.14 |
| CRWV | 52.44 | −7.35 |
| MSFT | 524.07 | +0.20 |
| TSM | 396.93 | −2.11 |
| MU | 762.63 | −4.49 |
| AMAT | 364.06 | −4.43 |
| SNDK | 864.13 | −7.82 |
| DELL | 342.99 | −7.59 |
| LITE | 594.60 | −4.81 |
| META | 636.83 | +2.12 |
| AAPL | 357.77 | +0.81 |
| USO | 145.40 | −0.46 |

（`DIA` / `SPY` / `QQQ` / `USO` 为 ETF 代理，不是现金股指或原油期货。本档无可用的 10 年期收益率或 VIX 取样；CNBC 12:39 ET 的 5.17% 仅作媒体对照。）

### 结论与推送

- `material_new_holding_event` = **false**（持仓四标的本窗无新 8-K / 公司官网声明；Finnhub 持仓窗内 2 条均为 Anthropic 软稿误挂；INTC / NOK 价量没有本窗公司官方交叉；上档 NOK 6-K 不重提为新事件）
- `major_macro` = **false**（本窗无新的美国官方宏观「重大」打印：十月 PPI 已在盘前 SHORT；Nowcast 12:45 仍无新打印；Daly / 鲍曼官网仍无讲稿；财政部无新于 sb0689 的新闻稿；Baker Hughes 官方页 403、媒体口径冲突，不以媒体数字升格；收益率 5.17% 为媒体数字）
- 推送：**SILENT**（无持仓硬事件、无重大宏观，不向峰哥短推）

## 盘中 · 2026-11-13 约 14:38 ET（03:38 HKT Sat Nov 14）· 定时 · 盘中新闻 · 第六档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第六档**盘中，也是 11/13 交易日最后一档盘中；slot=`sixth ~14:38 ET / 03:38 HKT`；触发 UTC `2026-11-13T19:38:41.829Z`；接第五档终点 ≈ **13:35 ET**；**OBS-038 同日第六档盘中旗标**（盘前已 SHORT 的官方十月 PPI，以及已跟踪的 Starshield、SpaceX–Tesla 媒体并购洽谈、NVDA 8-K 首席执行官更迭、十月 CPI / NFP / 中期选举、11/12 已记不升格的 2027 年 FOMC 日程修订与支付服务定价、第二档已记不升格的 EIA 周度天然气库存 / Logan 官网讲稿 / Collins 09:10 ET 官网 PDF、第三档已记的鲍曼 10:50 ET 官网无讲稿、第四档已记不升格的财政部 sb0689 OFAC 制裁与 NOK 6-K 管理人员购股通知、第五档已记不升格的 Baker Hughes 媒体口径冲突 / Anthropic 软稿误挂 SPCX / INTC 新闻室 Web Summit 与 hyperscale 特写，以及 i1–i5 已记的 Bessent / Goolsbee / Lutnick 媒体转述、HSBC 下调 NVDA 评级、NBIS/CRWV 目标价下调评论、MSFT 邮件/可用性恢复跟进、INTC 价量跌幅无公司官方交叉一律标「续」，不把上档正文当本窗新发现）；OBS-036：相对 :34 档约 **+5 分钟**（触发 19:38:41.829Z ≈ 14:38:41 ET / 03:38:41 HKT），属排队延迟，只记**勿改 cron**；本窗条目均重新拉源判定；周五常规交易日，港时已过午夜）
时间窗（美东）：**2026-11-13 13:35 – 约 14:38 ET**（港时约 02:35 – 03:38 HKT Sat；公开源 / Finnhub / EDGAR 过滤至约 14:50 ET；EST UTC−5）
行情状态：RTH 已开约 5 小时 9 分钟（触发时）。Yahoo Finance chart 本档全部 **403**，现金股指 / 期货 / VIX / 10 年期收益率没有 Yahoo 取样；Finnhub 对 `^VIX` / `^TNX` / `CL=F` 等探测也无可用报价（`WTI` 符号返回的 $3.33 **不可用，不引用**）。个股与 ETF 用 Finnhub quote，取样约 **14:40 ET / 03:40 HKT**（相对周四收盘）。相对第五档约 13:36–13:37 ET：道指 ETF `DIA` 约 **+0.04%**（上档 −0.05%），标普 ETF `SPY` 约 **−0.48%**（上档 −0.66%），纳指 ETF `QQQ` 约 **−1.25%**（上档 −1.53%）。持仓：IBKR 约 **$81.75（+0.52%）**（上档 $81.54、+0.26%）；INTC 约 **$59.26（−3.17%）**（上档 $59.03、−3.55%）；NOK 约 **$8.05（−2.78%）**（上档 $8.02、−3.14%）；SPCX 约 **$140.17（+0.16%）**（上档 $139.92、−0.01%）。选股里半导体与云基建仍偏弱、较短线低点继续回升：NVDA 约 **$162.50（−2.22%）**，日内高约 $170.00 / 低约 $158.39；AMD 约 **$532.41（−9.04%）**（上档 −10.06%）；DELL 约 **$343.93（−7.34%）**；CRWV 约 **$52.93（−6.48%）**；NBIS 约 **$117.30（−8.82%）**。CNBC 11/13 直播路径本档仍不可用（页内元数据仍是旧的 2018/2019 时间戳，视为 **404/无效页**）；11/12 直播页 `dateModified` 更新至约 **14:39:57 ET**（上档仍停在约 12:36:49 ET）。该页导语称纳指约跌 **0.9%**、标普约跌 **0.5%**、道指大致走平，且三大指数仍朝向周线上涨；时点与口径（现金指数 vs 本档 ETF 取样）不同，**不以媒体点位替代本档 ETF 报价**。上档所引 CNBC 12:39 ET「10 年期约 5.17%」仍是媒体数字，该直播页另有更早的「约 5.14%」条目标为数小时前，**本档无自己的 TNX 取样，不以之更新收益率**。

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`），Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。空结果**不能当成已清仓**。
- 选股：64 只，沿用现役 `stock_picks.json` 种子（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- 关注：**关注列表暂不可用**（本档两台机器均离线，无法 HMAC 读取 `/assistant/v1/watchlist`）；上次成功读取 **2026-11-12 21:37 HKT** 盘前档 MacBook HMAC，follow 空、watch=NOK（NOK 已在持仓）。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（429 补拉成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **89**；本窗命中 **0**；持仓窗内 **0**（IBKR 0 / INTC 0 / NOK 0 / SPCX 0）；general **1**（CNBC 13:44 ET「Goldman Sachs looks to cash in on Anthropic's IPO」，不是持仓官方事件，也不当作宏观打印）。源站公司新闻索引最晚仍约 **12:54 ET**（抽查 IBKR / INTC / NOK / SPCX / NVDA / AMD 等），13:00 之后的午后稿主要靠 CNBC RSS、Google News 与官网 / EDGAR，尚未进入 Finnhub 公司新闻索引。
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **13:35 – 约 14:50 ET**，**67/67 读取成功**，本窗命中 **10**；**持仓四标的新申报 0**。非持仓：JPM **424B2** 八份（例行结构化票据）、MPC **144**（14:31 ET）、DUK **144**（14:15 ET），均为例行通知。
- 其他降级：Yahoo 个股 RSS / chart **403**；SpaceX updates 本档仍被 Cloudflare 1009（源站屏蔽本出口地区）挡住；Baker Hughes 北美日报表 xlsx 官方下载 **403**（总览页可读，见宏观）；纽约联储 Nowcast CSV / data 端点返回 HTML 而非数据文件；财政部讲话页本档 404（软 404 页）；CNBC 11/13 直播 URL 无效；IBKR 新闻稿页本档返回 Not Found（投资人关系页仍可读）。Nokia 新闻室 / 投资者页、Baker Hughes 钻机数总览页本档已可读（上档 403）。

### 1. 宏观

- **续 · 官方十月 PPI / 收益率媒体数字**：十月 PPI 官方打印已在盘前 SHORT。本窗无新的 BLS 打印。CNBC 11/12 直播页更新至约 14:39 ET，复述 PPI 并夹带较早的 10 年期收益率媒体数字；本档无 TNX 取样，不升格。
- **续 · 纽约联储 Staff Nowcast**：官方日历仍是今日 **12:45 ET**。专页本档再查，仍见 2026-10-30 技术故障「later today」提示；数据 CSV / JSON 端点返回 HTML，**无 11/13 新打印**。Google News 本窗 Nowcast 查询 0 条。不升格。
- **续 · Daly 12:00 ET / 9:00 a.m. PT UNLV 对话**：旧金山联储活动页仍在，正文仍是「will participate」预告，**官网无讲稿**。讲话索引最新正式讲稿仍看不到今日 UNLV 条目。本窗媒体续有 Reuters 13:48 ET「Fed likely to need to raise rates amid worsening inflation: Daly」等转述，与上档已记的 FXStreet / Investing.com / Seeking Alpha 口径同类，**没有官网文本，不升格**。
- **续 · 鲍曼 10:50 ET**：理事会 `bowman20261113a.htm` / `b.htm` 仍为 Page not Found；讲话 RSS 最新仍是 11/12 Barr、11/10 Bowman，未见 11/13 新条目。
- **续 · Logan / Collins / Barr**：Dallas Fed / Boston Fed 新闻页本窗未见新的官方讲稿；媒体转写不升格。理事会新闻稿 RSS 本窗 0 条新稿。
- **续 · 财政部**：新闻稿列表最新仍是 11/13 [sb0689](https://home.treasury.gov/news/press-releases/sb0689/)（上档已记、不升格的 OFAC 制裁危地马拉贩毒组织）。未见比 sb0689 更新的官方新闻稿。Bessent / Lutnick「商务部 / 黑名单」仍为媒体转述，不升格。
- **Baker Hughes 美国钻机数（官方总览，13 Nov 2026）**：上档官方页 403、仅有媒体口径冲突、未升格。本档 `rigcount.bakerhughes.com` 总览页可读。官方数字：美国 **601（相对 6 Nov 2026 −3，相对 14 Nov 2025 +52）**；加拿大 **233（+10）**；国际口径仍是 **Oct 2026 1111（−11）**。北美分项报表 xlsx 本档 **403**，**没有官方的石油 / 天然气分项**，不以 Newsquawk 等媒体的 463 / 127 当作官方打印。这是例行周度钻机数，比照此前 EIA 周度库存的处理，**记录、不升格**。
- **IEA 《Oil Market Report - November 2026》**：官网标明 Published **13 November 2026**，元数据 `datePublished` 为 **2026-11-13T09:00:00+00:00**（约 04:00 ET，早于本窗）。11/13 此前各档正文未见记录，本档首次核对官方文本。要点：全球石油需求 2026 年预计下降 2.7 mb/d 至 102.3 mb/d、2027 年回升 2 mb/d；10 月供应升至 105.4 mb/d，并对 4Q26 供应做了上修；**供需平衡显示全球市场将在 4Q26 回到过剩、2027 年累积更明显**。Guardian 13:46 ET 稿与此交叉。属国际能源机构月报，不是美国官方宏观「重大」打印，**记录、不升格**。
- 理事会付款服务定价、2027 年 FOMC 日程、EIA 周度汽油/柴油专页均为续，不升格。

### 2. 公司（与股票池求交）

#### 持仓命中

- **NOK（官网新确认的 RAPID 合同，不升格）**：Nokia 新闻室上档 403，本档已可读。官方新闻稿 [Nokia Federal Solutions awarded Department of War RAPID contract…](https://www.nokia.com/newsroom/nokia-federal-solutions-awarded-department-of-war-rapid-contract-to-advance-multi-domain-threat-awareness/) 的 `datePublished` 为 **2026-11-13T14:00:00+01:00**（约 08:00 ET，早于本窗），`dateModified` 为 **16:40:37+01:00**（约 10:40 ET，仍在上几档窗口内）。正文是 FutureG Office 下的 RAPID（Real-World Application Prototyping for ISAC Demonstration）原型/演示合同，用 5G/6G 做探测与跟踪；**未披露合同金额**。因时间戳不在本窗、且无金额或 8-K 财务影响，只作为本档首次核对到的官方稿记录，**不升格、不短推**。同页「Latest news」里 11/13 管理人员交易是上档已记的 6-K，不重提为新事件。本窗 Finnhub / EDGAR 对 NOK 均为 0。约 **−2.78%** 的价格跌幅没有本窗新的财务交叉，不升格。
- **IBKR / INTC / SPCX**：Finnhub 本窗公司新闻 0 条；EDGAR 本窗无持仓新申报。IBKR 投资人关系页仍显示最新经纪指标为 **11/2**；新闻稿页本档 Not Found，未见本窗新稿。英特尔新闻室 11/13 条目仍是 Web Summit 现场特写与 hyperscale 解释性文章（上档已记），不是新的经营公告或 8-K。SpaceX updates 本档仍 1009 无法核。SpaceX–Tesla 并购洽谈仍为窗口前媒体复述（Benzinga / Howl.Link 约 12:39–12:57 ET），无双方官方确认，标「续」。INTC 约 **−3.17%** 没有本窗公司官方交叉，不升格。

#### 选股 / 关注命中（摘要）

- **NVDA（续）**：CNBC RSS 14:28 ET 写股价在黄仁勋辞职余波中下跌约 2%；14:39 ET 另有「董事会告诉 CNBC，尚未为永久接任人选好猎头公司」。本档 14:40 ET 取样约 **−2.22%**。官方 IR 头条除已跟踪的 CEO 交接外，另有 11/13 健康护理博客，不是新 8-K。HSBC 下调至 hold 已在前档记录。不升格。
- **MSFT（续）**：本窗无新的官方新闻稿或停电相关新公告。14:40 ET 约 **$524.54（+0.29%）**。OpenAI 13:56 ET 发布 ChatGPT Wallet，不是 MSFT 官方公告，仅作背景。
- **AMD / CRWV / NBIS / DELL / SNDK / MU / AMAT / LITE**：仍是价量与评论稿，无本窗公司 8-K / 官网硬事件。
- **AAPL**：14:40 ET 取样 **$358.00（+0.88%）**，日内高仍约 $360.83。无本窗公司官方新公告。
- **JPM**：本窗多份例行 424B2，见 EDGAR 段，不升格。
- **关注**：列表暂不可用；上次 watch=NOK 已在持仓段覆盖。

### SEC EDGAR（11/13 13:35 ET – 约 14:50 ET）

- 持仓四标的：**0** 份新申报。
- JPM **424B2** 八份（13:40×2、14:02、14:04、14:07、14:30、14:33、14:38 ET）：例行预定价 / 定价补充，结构化票据。
- MPC **144**（14:31 ET）、DUK **144**（14:15 ET）：拟出售证券的例行通知，不升格。

### 行情样本（Finnhub quote，约 14:40 ET；相对周四收盘。Yahoo chart 本档 403，无现金股指 / 期货 / VIX / TNX 取样）

| 代码 | 价 | 涨跌% |
|------|------|------|
| IBKR | 81.75 | +0.52 |
| INTC | 59.26 | −3.17 |
| NOK | 8.05 | −2.78 |
| SPCX | 140.17 | +0.16 |
| DIA | 522.70 | +0.04 |
| SPY | 753.45 | −0.48 |
| QQQ | 679.57 | −1.25 |
| NVDA | 162.50 | −2.22 |
| AMD | 532.41 | −9.04 |
| NBIS | 117.30 | −8.82 |
| CRWV | 52.93 | −6.48 |
| MSFT | 524.54 | +0.29 |
| TSM | 398.16 | −1.81 |
| MU | 770.30 | −3.52 |
| AMAT | 370.12 | −2.84 |
| SNDK | 873.79 | −6.79 |
| DELL | 343.93 | −7.34 |
| LITE | 594.26 | −4.87 |
| META | 640.90 | +2.77 |
| AAPL | 358.00 | +0.88 |
| USO | 145.13 | −0.64 |

（`DIA` / `SPY` / `QQQ` / `USO` 为 ETF 代理，不是现金股指或原油期货。本档无可用的 10 年期收益率或 VIX 取样；CNBC 直播页里的 5.14% / 上档 5.17% 仅作媒体对照。）

### 结论与推送

- `material_new_holding_event` = **false**（持仓四标的本窗无新 8-K；Finnhub 持仓窗内 0 条；NOK 官方 RAPID 合同时间戳在 08:00/10:40 ET、未披露金额，只作补记不升格；INTC / NOK 价量没有本窗新的财务交叉）
- `major_macro` = **false**（本窗无新的美国官方宏观「重大」打印：十月 PPI 已在盘前 SHORT；Nowcast 12:45 仍无新打印；Daly / 鲍曼官网仍无讲稿；财政部无新于 sb0689 的新闻稿；Baker Hughes 官方总览已得美国 601（−3），属周度钻机数、不升格；IEA 11 月月报官方文本已核、发布于 04:00 ET，不升格）
- 推送：**SILENT**（无持仓硬事件、无重大宏观，不向峰哥短推）
