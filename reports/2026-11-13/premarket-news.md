# 盘前新闻 · 2026-11-13（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-11-12 约 16:07 ET – 2026-11-13 约 08:4x ET**（港时 11/13 约 05:07 – **约 21:3x HKT**；SUG-021 美东 **08:35** 档，本档触发 **2026-11-13T13:31:43.162Z ≈ 08:31:43 ET / 21:31:43 HKT**，较 08:35 目标约 **早 3 分钟**；与 OBS-036 同类，**仍是盘前档，勿改 cron**；**周五盘前**，距 09:30 ET 开盘约 50 分钟；**美东冬令时 EST=UTC−5**。区间档已覆盖 11/12 **14:39–16:07 ET**，那段已报项本档标「续」，勿再抬。中间还含 11/12 盘中第六档 ~14:39 ET SILENT）
行情状态：本报告**主体不取价**（文中价位、涨跌幅均为所引媒体报道或 Yahoo Finance 公开页/期货口径，**非** Gateway 持仓估值）。个股 Yahoo chart 的 `regularMarketPrice` 仍是**周四 RTH 收盘锚点**（`preMarketPrice` 字段本档仍为空）；盘前价改用 1 分钟 K（`includePrePost`）约 **08:38 ET** 最后一笔（IBKR 最后一笔停在约 **07:56 ET**），相对周四收盘计算涨跌。股指期货与油价取样约 **08:28–08:29 ET**，VIX / `^TNX` 约 **08:23–08:24 ET**（PPI 08:30 打印后，期货 1 分钟条可能略滞后）。
上次运行：`intraday_range` = 2026-11-13 05:14 HKT 收盘后区间（ok_degraded，基于 11/12 周四收盘，窗 11/12 约 14:39–16:07 ET，**SILENT**，**本窗起点**）；`intraday_news` = 11/12 第六档 ~14:39 ET（SILENT）；`premarket_news` = 2026-11-12T13:36:09Z（11/12 盘前，**SHORT**，Starshield 限速再现）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`，约 21:35 HKT `ListMachines`）→ **不要硬连**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能当成已清仓**；**快照后若有成交，股数可能不准**。
- 关注列表 ❌ **暂不可用**（两机离线，无法 HMAC 读取 `/assistant/v1/watchlist`）；上次成功读取 **2026-11-12 21:37 HKT** 盘前档（MacBook HMAC；面板 follow 空，watch=NOK，NOK 已在持仓；区间档曾记 11/12 05:05 HKT）。
- 选股：64 只，与 GitHub main `restart/engine/config/stock_picks.json` 及上档区间种子一致（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（初拉 60/67，末 7 只 429 已补拉成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **89**；本窗命中 **581**；持仓窗内 **42**（SPCX 25 / INTC 10 / IBKR 5 / NOK 2）；general **14**。源站公司新闻索引最晚约 **08:06 ET**，general 最晚约 **08:15 ET**，本档 08:30 官方 PPI **尚未进入** Finnhub 索引，改由 BLS 官网新闻稿（WebFetch）及 CNBC 补记。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **33**，**持仓新申报 0**；非例行见下。
- 补充：CNBC / Fed RSS（Fed press_all / press_monetary 本窗 **0** 条）、Yahoo Finance chart / 期货公开价、Yahoo/Google News RSS、BLS 官网 PPI 新闻稿（盒子直接 curl 为 **403 Access Denied**，改由 WebFetch 打开 `https://www.bls.gov/news.release/ppi.nr0.htm` 成功，USDL 26-1687）、纽联储讲话索引与 Nowcast 页、美联储 11 月日历、路透/U.S. News 转述 Williams（非官方讲稿）、WebSearch。Exa 本档未用。

股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表暂不可用，池仍按上次成功读取的 watch=NOK 计入）。

---

## 1. 宏观

1. **美国十月 PPI（08:30 ET 已公布，官方已核，抬 major_macro）**：BLS 新闻稿 USDL 26-1687（embargo 至 11/13 08:30 ET；[官方稿](https://www.bls.gov/news.release/ppi.nr0.htm)，Last Modified Date: November 13, 2026）。**最终需求**季节调整后 **10 月环比 +0.3%**（9 月现列为 +1.4%，8 月 +0.4%）。未季调 **十二个月 +6.5%**，为 2022 年 11 月 +7.4% 以来最大十二个月升幅。最终需求商品 +0.5%、服务 +0.2%；食品 +1.3%，能源 −0.1%，商品（扣除食品和能源）+0.5%。官方口径「**最终需求扣除食品、能源和贸易服务**」10 月环比 **+0.5%**（与 9 月相同），十二个月 **+4.9%**。稿件脚注写明 **6–9 月数据已因迟报与更正修订**：9 月环比由 10/15 原稿的 **+1.3% 修订为 +1.4%**（9 月十二个月仍列 6.3%）。下一次 PPI（11 月数据）定于 **2026-12-15 08:30 ET**。——媒体对照（**不是** BLS 原稿数字）：[CNBC](https://www.cnbc.com/2026/11/13/ppi-inflation-report-october-2026.html) 08:31 ET 称环比 0.3%「略低于预期」，并写道路琼斯共识为 **0.4%**；该稿还称「扣除食品和能源的核心 PPI」环比 **+0.3%、符合预期**。注意：CNBC 所说「核心（扣食品和能源）」与 BLS 表 A 首推的「扣食品、能源**和贸易服务**」（官方 +0.5% / 同比 4.9%）**不是同一口径**，本档不以媒体核心数替代官方定义。TradingEconomics / Investing.com 发布前亦列共识环比约 **0.4%**、同比约 **6.6%**（官方同比实际为 6.5%）。
2. **期指 / 波动 / 利率 / 油价**（Yahoo，约 08:23–08:29 ET）：标普 500 期货 `ES=F` 约 **7643.25（+0.37%）**，纳指 100 期货 `NQ=F` 约 **28440.75（+0.20%）**，道指期货 `YM=F` 约 **52567（+0.34%）**；VIX 约 **18.23（−2.51%）**；10 年期美债收益率 `^TNX` 约 **5.141%**（前值约 5.103%）。WTI `CL=F` 约 **$88.55（−0.21%）**，Brent `BZ=F` 约 **$96.13（+0.32%）**。价量 alone 不够另抬。
3. **Williams 周四 18:30 ET 讲话（本窗必查）**：场合为纽约 **UC Berkeley Alumni Salon** 座谈（日历站记为小组讨论，不是一篇事先印发的政策讲稿）。纽约联储官网讲话索引本档仍以 2026-09-29《Unwavering Dedication》为 Williams 最近一条，**未见 11/12 正式讲稿或记者会文本**；联邦储备理事会 2026 年讲话页与 press RSS 本窗也无对应条目。路透稿（U.S. News 转载，11/12 **20:35 ET**）引述他说：「The economy is strong, labor market continues to strengthen, and inflation is persistent。」「We'll need to take actions over time that will ensure that we get inflation back to our 2% goal in a timely manner and on a sustained basis。」并称「We still have work to do … to get monetary policy to the right place。」路透概括为更多加息「likely」，但写明他**未说**下次时点或终点。以上为**媒体转述，不是官网原稿**；在已有官方 PPI 硬数据的前提下，不把路透转述再单独抬成另一件宏观硬事件。
4. **本日其余日历（尚未到点，不预判）**：纽约联储 Staff Nowcast，官方日历为今日 **12:45 ET**（[纽联储 11 月指标日历](https://www.newyorkfed.org/research/calendars/i-nov26.html)）；Nowcast 专页本档未见新打印，**不以非官方转载数字代替**。鲍曼：今日 **10:50 ET** 虚拟讨论「Supervision and Regulation」（康涅狄格银行家协会年会；理事会日程，Text: No）。杰斐逊：今日 **19:00 ET** 在加州大学圣迭戈分校经济学圆桌「New Technology, Old Questions…」（理事会日程，Text: Yes）。这两场本档触发时均未开始，官网无新讲稿。
5. **续、不另抬**：十月 CPI（11/10 盘前已 SHORT）、十月 NFP（11/06 已 SHORT）、中期选举（11/04 已推）、初请/成屋销售/EIA/WEI/Fed 支付定价与 2027 FOMC 日历（已在盘中或区间档只记不抬）、霍尔木兹油轮（区间/盘前已记；本窗 general 另有路透约 02:00 ET「伊朗称一艘 LNG 船在霍尔木兹触雷」媒体稿，仍不够另抬）、无新 FOMC 声明。Fed RSS 本窗 0 条。NVDA 官方 8-K CEO 更迭已在 11/12 第一档 SHORT，收盘复述与盘前反弹记入选股、**不升格宏观**。

---

## 2. 公司（与股票池求交）

### 持仓命中

1. **【持仓】SPCX** · **续，不抬**：本窗无新 8-K、无公司官方确认。SpaceX–Tesla 并购洽谈仍是媒体跟进（Yahoo/247 等写「最早或于 12 月宣布」「董事会与顾问在谈条款与治理」），区间档已记 Bloomberg 约 15:22 ET 首报且当时无 8-K、无官方确认、无条款 → **本窗仍无 8-K / 双方官方确认，不够抬**。[CNBC](https://www.cnbc.com/2026/11/12/starlink-starshield-ukraine-restrictions-spacex.html) 约 03:17 ET「乌克兰警告新的 Starshield 干扰」与 11/12 盘前 SHORT 为**同一篇文章**，属已短推事项续写，不另抬。另有「Market Chatter：Flight 15 拟在得州发射场首次尝试捕捉星舰」等日历/传闻，以及联合航空管理层称 Starlink 为竞争要素的访谈，均非本窗新的公司披露。Yahoo 1 分钟盘前最后一笔约 **$141.50（相对周四收 $139.94 约 +1.11%，08:38 ET）**。Finnhub 窗内 25 条多为并购传闻、分析软稿与 ETF 流。
2. **【持仓】INTC** · 窗内 10 条，主要是 ETF 流入统计（如称 11/11 净买入约 $7920 万）以及英伟达叙事下的芯片板块标签；未见本窗新的公司官方声明或 8-K（最近仍为既有 10/30 财报与 11/04 Form 4 等续项）。Yahoo 1 分钟最后一笔约 **$61.59（相对周四收 $61.20 约 +0.64%，08:38 ET）**。→ **价量与板块软稿不够抬**。
3. **【持仓】NOK** · Finnhub 2 条：一条仍是 One NZ 扩大 Nokia 自主网络合作的复述（已在 11/12 盘前/区间记下，当时无披露金额、不够抬），一条为板块综述误标。本窗无新申报。Yahoo 1 分钟最后一笔约 **$8.28（与周四收盘持平，08:38 ET）**。→ **续**。
4. **【持仓】IBKR** · 窗内 5 条，主体仍是 Interactive Brokers (U.K.) Limited **作为经纪商**参与 Anthropic, PBC 英国零售发行（11/12 盘前已记 Business Wire；本档出现 11/13 都柏林电头的再分发，不是新的融资或业绩事件），其余为估值/ETF 流软稿。本窗无新 8-K（最近仍为 11/05 10-Q）。Yahoo 1 分钟最后一笔约 **$82.45（相对周四收 $81.33 约 +1.38%，07:56 ET）**。→ **不够抬**。

### 选股 / 关注命中（摘要）

5. **【选股】NVDA** · **续，不升格宏观**：官方 8-K CEO 更迭已在 11/12 第一档 SHORT。本窗多为盘后复述、继任与调查跟进、分析师评论；Yahoo 1 分钟最后一笔约 **$169.86（相对周四收 $166.19 约 +2.21%，08:38 ET）**。期指本档小幅上涨，仍按既有口径记入选股。
6. **【选股】TSM** · **6-K** `0001046179-26-000801` Accepted 约 **11/13 06:02 ET**，报告期 2026-09-30：入库截至 2026 年 9 月 30 日九个月的合并财务报表及按台湾 IFRS 的核阅报告（Exhibit 99.1）。与昨日 08:03 ET 员工个人数据声明 6-K 不是同一份。→ 选股例行/季报文本入库，不抬持仓。
7. **【选股】META** · **8-K Item 8.01 / 9.01** Accepted 约 **11/12 16:27 ET**（落在区间档截止 16:07 之后，故本窗记新）：11/12 完成欧元高级票据发行，本金合计 **€90 亿**（4.300% 2031 €17.5 亿；4.650% 2033 €12.5 亿；4.900% 2035 €10 亿；5.400% 2038 €17.5 亿；6.050% 2044 €17.5 亿；6.400% 2065 €15 亿）。招股补充说明书日期为 11/4（11/6 已报备），本档为交割入库；另有 8-A12B / CERT 及多份 Form 4。→ 选股债务发行完成，不抬持仓。
8. **【选股】NBIS** · **6-K** Accepted 约 **11/12 16:10 ET**：入库 2026 年三季度/前九个月经营与财务评述及未经审计合并报表（此前盈亏/资本开支叙事已在 11/12 盘后与盘中写下）。Yahoo 盘前约 **$127.44（相对周四收 $128.64 约 −0.93%）**。
9. **【选股】NEE / D** · 同一份 **425** Accepted 约 **11/12 20:55 ET**：NextEra 把 11/12 社交媒体帖及副总裁访谈文字记录按拟议与 Dominion Energy 合并作 425 备案；访谈中媒体提及约 **$670 亿**交易、弗吉尼亚州公司委员会听证、决定或在 1 月。这是已在推进的合并沟通备案，不是本窗新宣布的交易。
10. **【选股】TSLA / CRWV 等**：特斯拉盘前约 **$403.10（相对周四收 $397.45 约 +1.42%）**，新闻多与 SpaceX 并购传闻捆绑，无公司 8-K。CoreWeave 等仍是财报次日价量与分析软稿。关注列表本档**暂不可用**；上次成功读取 watch=NOK，见持仓条。

### SEC EDGAR（11/12 16:07 ET – 11/13 约 08:50 ET，67/67 读取成功，命中 33；时间取 submissions acceptance→EST）
- **持仓：IBKR / INTC / NOK / SPCX 本窗 0**
- **TSM** **6-K** · 11/13 06:02 ET（Q3/前九个月合并报表核阅）
- **META** **8-K** 8.01/9.01 · 11/12 16:27 ET（€90 亿欧元票据交割）；另 8-A12B / CERT / Form 4
- **NBIS** **6-K** · 11/12 16:10 ET（三季报文本入库）
- **NEE / D** **425** · 11/12 20:55 ET（拟议合并沟通备案）
- **AMZN SCHEDULE 13G** · 11/12 16:16 ET；**OKLO SCHEDULE 13G / Form 3** · 11/12 16:08–16:17 ET
- 例行：**JPM 424B2/424B3/FWP**、**GOOGL / MRK 144**、**MSFT / AAPL / V / CVX / COST / AMZN / META Form 4**、**SO FWP** 等

---

## 3. 盘中突发提示

- 仍为**盘前**（约 08:3x–08:4x ET，周五常规交易日）：宏观侧硬事实是 **BLS 已公布十月 PPI**；持仓侧本窗无新的官方声明或申报。开盘后应以实际成交价为准（Yahoo 无 `preMarketPrice` 字段，盘前价来自 1 分钟盘前成交）。
- **SPCX / INTC / NOK / IBKR**：本窗无新 8-K。SpaceX–Tesla 并购若出现 8-K 或双方官方确认，再评估是否另抬。
- 今日尚待：纽联储 Nowcast **12:45 ET**，鲍曼 **10:50 ET**，杰斐逊 **19:00 ET**。不预判未公布内容。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无新 8-K / 官方声明 / 申报；Starshield 为 11/12 盘前已 SHORT 的同一篇续写；SpaceX–Tesla 并购洽谈仍无官方确认；IBKR Anthropic 中介角色与 NOK One NZ、INTC 价量软稿均为续，不够抬）
- `major_macro` = **true**（BLS 官网已公布十月 PPI 硬数据：最终需求环比 +0.3%、同比 +6.5%，并修订 6–9 月；属窗内新增的重大宏观硬数据。Williams 无官网讲稿、Nowcast/Bowman/Jefferson 尚未到点，不单独另抬；十月 CPI / NFP / 选举已短推）
- `should_push_user` = **true**（SHORT：因官方十月 PPI 抬 major_macro；持仓无新硬事件，短推先说 PPI 数字，再说明快照与关注列表暂不可用。已 SHORT 的 Starshield / $74B Updates / NVDA 8-K / CPI / NFP 不重复作为短推理由）

---

生成：2026-11-13 21:4x HKT · #134 盘前新闻（定时·部分降级·MacBook与Mac mini均离线·持仓快照·关注暂不可用·Finnhub 67/67·EDGAR 67/67·SHORT·官方十月PPI） · 只读
