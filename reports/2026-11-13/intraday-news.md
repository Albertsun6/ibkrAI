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
