# 盘中新闻 · 2026-11-12（#134 · 模式：盘中定时 · 部分降级）

接上档盘前：`premarket_news` ≈ **2026-11-11 14:43 – 2026-11-12 约 08:36 ET**；报告 [`reports/2026-11-12/premarket-news.md`](https://github.com/Albertsun6/ibkrAI/blob/claude/reports/reports/2026-11-12/premarket-news.md)（commit `25cf2ef`；state tip `79f2a93`；**SHORT** · SPCX Starshield 限速复发；初请 20.0 万已记、不升格；NVDA 当时仍按「董事会讨论去留」记入选股、**不升格宏观**）。本档为今日**第一档**盘中（新建 `intraday-news.md`）。

## 盘中 · 2026-11-12 约 09:41 ET（22:41 HKT Thu Nov 12）· 定时 · 盘中新闻 · 第一档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第一档**盘中；slot=`first ~09:41 ET / 22:41 HKT`；触发 UTC `2026-11-12T14:41:29.943Z`；接盘前终点 ≈ **08:36 ET**；**OBS-038 同日第一档盘中旗标**（盘前已 SHORT 的 Starshield 限速复发、初请 20.0 万、十月 CPI / NFP / 选举、霍尔木兹油轮、Qualcomm / Starbase / Flight 15 周五窗口、Harrison、INTC AH / SoftBank 解禁等一律标「续」，不把盘前正文当本窗新发现）；OBS-036：相对 :34 档约 **+7 分钟**（触发 14:41:29.943Z ≈ 09:41:29 ET），属排队延迟，只记**勿改 cron**；本窗条目均重新拉源判定；周四常规交易日，债市正常开市）
时间窗（美东）：**2026-11-12 08:36 – 约 09:41 ET**（港时约 21:36 – 22:41 HKT；公开源 / Finnhub / EDGAR 过滤至约 09:50 ET；EST UTC−5）
行情状态：RTH 已开约 11 分钟（触发时）；Yahoo chart 股票取样约 **09:43 ET / 22:43 HKT**，股指与原油期货约 **09:33 ET**，10 年期美债约 **09:28 ET**，VIX 约 **09:25 ET**。Yahoo 未返回 `marketState` 字段，但成交量与日内高低说明已进入常规交易。开盘主叙事是英伟达官方确认首席执行官更迭：相对周三收盘，NVDA 约 **−7.47%**（盘前曾约 −9%，本档盘中低见约 $148.80），纳指约 **−0.44%**，标普约 **−0.26%**，道指几乎走平，VIX 约 **18.99（+8.58%）**。

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`，约 22:42 HKT 查）：引擎 `127.0.0.1:8787` 在听（Python PID 2805），HMAC 可读；IB Gateway **4001 未监听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`GET /assistant/v1/positions` 返回 **[]** → **不能当成已清仓**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。
- 选股：64 只，与 MacBook 现役 `/Users/yongqian/ibkr-engine/config/stock_picks.json` 及 GitHub main 种子一致（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- 关注：本档可读（MacBook HMAC `GET /assistant/v1/watchlist`）：面板 follow 空，watch=NOK（NOK 已在持仓）；`follow_ok=true`，`watch_ok=true`。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（429 补拉成功：VST / WAL / WMT / WPM / XEL / XOM）；calls **88**；本窗命中 **56**；持仓窗内 **4**（IBKR 1 / INTC 3 / NOK 0 / SPCX 0）；general **3**。官方「NVIDIA Announces CEO Transition」已进入公司新闻索引（约 08:48 ET）。
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **08:36 – 约 09:50 ET**，**67/67 读取成功**，本窗命中 **17**；**持仓四标的新申报 0**。非持仓要点：NVDA **8-K**（Item 5.02 / 9.01，接受时间 **08:52:41 ET**）；NBIS **6-K**（09:22 ET，附 Exhibit 99.1 / 99.2）；CVX **Form 144**（08:48 ET）；其余多为 JPM **424B2** 定价补充。
- 公开 RSS ✅：CNBC Top **14** / Economy **0** / Markets **2** / Tech **7**；**Fed press_all 0**、**press_monetary 0**。
- 补充：Yahoo Finance chart（开盘价）、Yahoo / Google News RSS、NVIDIA 官方新闻稿与 IR、EDGAR 8-K 原文、WebSearch（AP / TechCrunch 等同向报道，仅作交叉，不以传闻细节代替 8-K 正文）。

| 来源 | 用法 | 本档 | 备注 |
|------|------|------|------|
| 持仓 | MacBook HMAC；Gateway 断 → 快照 | ⚠️ 4 只快照 | 空仓不当清仓；Mac mini 离线不硬连 |
| 选股 | MacBook 现役 stock_picks.json 64 | ✅ 64 | 与 main 种子 sha 一致 |
| 关注 | MacBook HMAC watchlist | ✅ 可读 | follow 空，watch=NOK |
| Finnhub | company-news 67 + general | ✅ 67/67 | calls 88；窗内 56；持仓 4 |
| EDGAR | submissions 67 | ✅ 67/67 | 窗内 17；持仓申报 0；NVDA 8-K 在选股 |
| CNBC / Fed RSS | 宏观与突发 | ✅ | Fed 本窗 0 |

### 1. 宏观

1. **【新·抬】英伟达官方确认首席执行官更迭（8-K 本窗接收，开盘主叙事）**：NVIDIA [Form 8-K](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000082/0001045810-26-000082-index.htm) 于 **2026-11-12 08:52:41 ET** 被 SEC 接收（事件日 11/11，报送日 11/12；Item 5.02 / 9.01）。正文写明：董事会于 11 月 11 日接受 Jen-Hsun Huang（黄仁勋）辞去总裁、首席执行官及董事职务，**即时生效**；任命执行副总裁兼财务总监 Colette M. Kress（59 岁，2013 年起任财务总监）为**临时首席执行官**，并在寻访永久继任期间继续兼任财务总监；同日任命 Harvey C. Jones（73 岁，1993 年起任董事）为**董事会主席**（新闻稿称系公司首位 Chair）。Exhibit 99.1 新闻稿日期为 11 月 12 日，已同步发布在 [NVIDIA Newsroom](https://nvidianews.nvidia.com/news/nvidia-announces-ceo-transition) 与 [投资者关系](https://investor.nvidia.com/news/press-release-details/2026/NVIDIA-Announces-CEO-Transition/)。新闻稿说董事会将考虑内部与外部候选人；三季报（财政 2027）仍按原定 **11 月 17 日约下午 1:20 PT** 发布，随后 **2:00 PT** 业绩电话会。8-K **未陈述辞职原因**；媒体（[CNBC 直播](https://www.cnbc.com/2026/11/12/nvidia-jensen-huang-ceo-live-updates.html)、[AP](https://apnews.com/article/nvidia-megaspeed-china-singapore-huang-5403f152a601cf82ce939f1d24fffa0f)、[TechCrunch](https://techcrunch.com/2026/11/12/nvidias-jensen-huang-resigns-chipmaker-names-cfo-colette-kress-as-interim-ceo/)）继续将其联系到盘前已跟踪的董事会调查，这些背景**不替代** 8-K 正文。盘前档仅把「董事会讨论去留、盘前约 −9%」记入选股、明确不升格宏观；**本档因官方 8-K 已提交、且构成开盘主叙事，升格为 major_macro**。Yahoo 约 09:43 ET：NVDA **$160.75（−7.47%）**，日内低约 **$148.80** / 高约 **$162.33**，成交约 2.27 亿股。
2. **期指 / 股指 / 波动 / 利率 / 油价**（Yahoo；股票约 09:43 ET，期货约 09:33 ET）：标普 500 `^GSPC` 约 **7599.31（−0.26%）**，纳指 `^IXIC` 约 **25354.64（−0.44%）**，道指 `^DJI` 约 **52472.45（−0.03%）**；纳指 100 期货 `NQ=F` 约 **28138（−1.18%）**，标普期货 `ES=F` 约 **7592.50（−0.63%）**，道指期货 `YM=F` 约 **52600（+0.04%）**。VIX 约 **18.99（+8.58%）**。10 年期美债收益率 `^TNX` 约 **5.028%（+0.60%）**，重新站上 5%；今日债市正常开市，该数字可作场内参考（不同于昨日退伍军人节债市休市）。WTI `CL=F` 约 **$86.32（−0.24%）**，Brent `BZ=F` 约 **$93.30（+0.58%）**。CNBC 还报道特朗普称「不需要与伊朗达成协议」、油价盘前一度走高，本档原油已回吐部分涨幅，**单独不够另抬**。
3. **本日其余日历（尚未到点，不预判）**：成屋销售（NAR，十月）**10:00 ET**；纽约联储 Weekly Economic Index **11:30 ET**。**十月 PPI 在周五 11/13 08:30 ET**。本窗无新的美国官方宏观打印，无美联储新闻稿。

### 2. 公司（与股票池求交）

#### 持仓命中

1. **【持仓】SPCX** · 本窗 Finnhub 公司新闻 **0**、EDGAR **0**。Google News 再述周五 Flight 15 上段回收窗口（既有日历，标**续**）；另有「马斯克愿聘请黄仁勋」一类同题花絮，不够抬。Yahoo 约 09:43 ET：**$144.545（+3.43%）**，相对盘前约 $138 已转涨。Starshield 限速复发已在盘前 SHORT，本档无公司或白宫新回应 → **不另抬**。
2. **【持仓】INTC** · Finnhub 窗内 3 条，均为英伟达更迭叙事下的芯片板块标签，无本窗公司官方声明或 8-K。Yahoo 约 09:43 ET：**$61.02（−2.32%）**，较盘前约 −3.4% 略收窄。→ **价量与板块跟跌不够抬**。
3. **【持仓】NOK** · Finnhub 0、EDGAR 0。Google News 有 ad-hoc 站点写「AI 订单簿约 15 亿欧元」，未见公司官方稿交叉，**不作为硬事件**。Yahoo 约 09:43 ET：**$8.27（−1.90%）**。
4. **【持仓】IBKR** · Finnhub 1 条为 Coinbase 软稿误挂，不算公司事件。Business Wire：Vise 扩大多空策略接入并加入 Interactive Brokers，属对手/渠道产品稿，不是 IBKR 自身 8-K。Yahoo 约 09:43 ET：**$81.44（−1.27%）**。→ **不够抬**。

#### 选股 / 关注命中（摘要）

1. **【选股】NVDA** · 见宏观第 1 条（官方 8-K + 新闻稿；本档升格宏观）。Finnhub 窗内 14 条，含「NVIDIA Announces CEO Transition」。关注列表本档仍是 NOK，不含 NVDA。
2. **【选股】AMD** · 随英伟达更迭走强。CNBC：[获上调，理由是将受益于英伟达「领导层空窗」](https://www.cnbc.com/2026/11/12/amd-upgraded-because-it-will-benefit-from-nvidias-leadership-vacuum.html)。Yahoo 约 09:43 ET：**$577.90（+4.52%）**。分析师调级与板块再分配记入选股，不另抬宏观。
3. **【选股】NBIS / CRWV** · NBIS 本窗 EDGAR **6-K**（09:22 ET，Exhibit 99.1 / 99.2），媒体继续写三季报营收大增但产能推迟、指引偏软，股价跟跌；CRWV 同主题跟跌。Yahoo 约 09:43 ET：NBIS **$128.94（−16.65%）**，CRWV **$56.51（−7.02%）**。CoreWeave / Nebius 业绩主线盘前与昨日已跟踪 → 本档以正式 6-K 与开盘价量记**续**，不另抬。
4. 其他选股窗内多为英伟达标签或软稿（SNDK、MU、MSFT、TSM 等），不逐条展开。

### SEC EDGAR（11/12 08:36 ET – 约 09:50 ET）

- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**17**
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 非持仓要点：
  - **NVDA 8-K**（08:52:41 ET，Item 5.02 / 9.01）→ 见宏观第 1 条
  - **NBIS 6-K**（09:22 ET，Exhibit 99.1 / 99.2）
  - **CVX Form 144**（08:48 ET，拟出售证券报告，例行）
  - **JPM 424B2** 定价/预定价补充多份（例行结构化票据，不逐条展开）

### 行情样本（Yahoo chart：股票约 09:43 ET；期货约 09:33 ET；TNX 约 09:28 ET；VIX 约 09:25 ET）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 81.44 | −1.27 |
| INTC | 61.02 | −2.32 |
| NOK | 8.27 | −1.90 |
| SPCX | 144.545 | +3.43 |
| ^DJI | 52472.45 | −0.03 |
| ^GSPC | 7599.31 | −0.26 |
| ^IXIC | 25354.639 | −0.44 |
| NVDA | 160.75 | −7.47 |
| AMD | 577.90 | +4.52 |
| NBIS | 128.935 | −16.65 |
| CRWV | 56.505 | −7.02 |
| ^VIX | 18.99 | +8.58 |
| ^TNX | 5.028 | +0.60 |
| CL=F | 86.32 | −0.24 |
| BZ=F | 93.30 | +0.58 |

注：YM=F **52600（+0.04%）**、ES=F **7592.50（−0.63%）**、NQ=F **28138（−1.18%）**。今日债市开市，`^TNX` 可作参考。

### 判定
- `material_new_holding_event` = **false**（持仓四只本窗 EDGAR 0；Finnhub 持仓 4 条均为板块标签或误挂；SPCX Starshield 已在盘前 SHORT，本档无公司新回应；INTC / NOK / IBKR 的开盘价量不够抬）
- `major_macro` = **true**（NVDA 8-K 于 08:52 ET 被接收，官方确认黄仁勋辞职、Kress 任临时首席执行官、Jones 任首位董事长；相对盘前「董事会讨论、不升格」是新的已完成事件，且为开盘主叙事。本窗无新的美国官方宏观打印、无新 FOMC；初请 / CPI / NFP / 选举标续；特朗普伊朗表态与油价、10 年期重回 5% 单独不够另抬；成屋销售 10:00 ET、PPI 周五均未到点）
- 短推：**SHORT**（因本窗新的重大宏观：英伟达官方 8-K / 首席执行官更迭。无新的持仓硬命中）

生成：2026-11-12 约 22:5x HKT · #134 盘中新闻（定时·第一档·部分降级·Gateway 未连·持仓快照·关注可读·Finnhub 67/67·EDGAR 67/67·SHORT） · 只读
