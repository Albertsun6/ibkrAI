# 盘前新闻 · 2026-10-06（#134 · 模式：盘前定时）

数据时间（美东）：**2026-10-06 09:47–09:53 EDT**（港时 21:47–21:53 HKT；例程 21:30 档，实际 21:45 HKT 触发，美股已于 09:30 ET 开盘）
行情状态：本报告**不取价**。
上次成功运行：`state/last_run.json` · `premarket_news` = 2026-10-05 09:51 ET（ok_partial_edgar）；`intraday_range` 05:00 HKT 一档为「巡检失败（部分）」（MacBook 离线、持仓按快照）

数据源状态：
- Finnhub ✅：`news?category=general` / `merger` + `company-news` × 32，**34 次调用全部成功**，0 次失败；窗口 = 近 30 小时
- SEC EDGAR ⚠️（MacBook 本机，submissions JSON）：近 4 日 8-K/6-K；**META 读取超时**，其余 31 只正常
- 公开 RSS ✅：CNBC Top News / Economy、Fed press_all
- 失败 / 降级：EDGAR META（见上）

股票池（去重 32）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook 引擎 `GET /assistant/v1/positions`（HMAC） | 成功 | IBKR、NOK、SPCX |
| 持仓·期权标的 | 同上 | 成功（本次无期权行） | — |
| 选股 | `~/ibkr-engine/config/stock_picks.json` → `stocks` | 成功（30） | NVDA AMD TSM AMAT MU SNDK LITE DELL BE NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST |
| 关注·面板 | `~/ibkr-engine/config/watchlist_panel.json` | 成功（当前为空） | — |
| 关注·峰哥 | `stock_picks.json` → `watchlist` | 成功 | NOK |

**与上次（10/05 盘前）相比持仓有变**：股票持仓中 **TSLA、INTC、NVDA、VWRA 已不在**（TSLA、NVDA 仍在选股名单）；此前的期权腿（INTC C124、NOK C11、SPCX C155、TSLA C380/C400、TSM C475/C490）**本次引擎均未返回**。今天 05:00 HKT 的区间日报用的是旧快照，持仓部分已过时，可手动重跑区间。

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **标普 500 开盘创新高，油价、美债收益率回落**（CNBC 09:43 ET）。周一纳指收在纪录高位，同时 **10 年期美债收益率升到 5.31%**（ChartMill 04:19 ET）；Stocktwits 散户对 SPY/QQQ 情绪「极度看多」。
2. **8 月贸易逆差 1056 亿美元**，为去年关税实施前以来最大（CNBC Economy 09:07 ET）。
3. **能源 / 中东**：霍尔木兹海峡石油出口回升，但伊朗加大袭击油轮的风险仍在（CNBC 09:17 ET）；也门政府军从胡塞武装手中夺回红海要港（04:53 ET）；**特朗普放行染色柴油上高速以压燃油价**（09:26 ET）；雪佛龙 CEO Wirth 警告美国若禁柴油出口，部分地区油价可能更高（Bloomberg 转 Yahoo 05:12 ET）。
4. **美众议院中国委员会主席敦促 Fed 审查香港获得美元流动性的渠道**（CNBC 09:47 ET）。
5. **并购**：Paramount 收购 Warner Bros. Discovery 周二完成交割；CD&R 与 McKesson 以 58 亿美元收购 Option Care（OPCH 盘前 +34%）；Energy Transfer 26.2 亿美元买 Vaquero Midstream；Emera 与 Canadian Utilities 143 亿加元全股合并；报道称 Seagate 考虑收购 TDK 硬盘业务（Finnhub merger / CNBC）。
6. **其他**：世界银行把东亚太平洋增长预期上调到 4.5%，并提示 AI 集中度风险；印度财长确认与美国贸易谈判僵持；法国学生骚乱、英国前央行首席经济学家称英国「如履薄冰」（CNBC）。
7. Fed press 近 30 小时只有一条银行并购批准，**无利率声明**。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span> · Morgan Stanley 目标价 $300、称 SpaceX「越来越便宜」后，**SPCX 周一收在 6 月中以来最高**（Investing.com 转 Yahoo 07:33 ET）；CNBC 07:44 ET 稿《SpaceX 股价再度起飞，但这次有一个关键不同》；SpaceX 子公司向佛州监管申请在 Brevard 县建 32.4 英里 Starship 燃料管道（Bloomberg）；Citi 因 SpaceX 等大型 IPO 登上全球 IPO 承销第一。SPCX 在 Stocktwits 盘前关注名单中。
2. <span style="color:red">**【持仓】NOK**</span>（亦在关注）· 诺基亚 CEO Justin Hotard 称，若供应约束解除，客户建数据中心的速度可快约一倍（Yahoo 05:12 ET，同稿提到芯片、存储股在 10 月急涨后盘前回落）；NOK 也在 Stocktwits 盘前关注名单中（04:39 ET）。
3. <span style="color:red">**【持仓】IBKR**</span> · 本窗无公司新闻、无新申报（仅行业稿：Robinhood 推出美国加密永续合约，10/05）。

### 选股 / 关注命中（摘要）
4. **【选股】AMD** · **市值破 1 万亿美元**；OpenAI 的 Dots 与 Meta 的 Muse 都跑在 AMD EPYC 上，Morgan Stanley 估计 Muse 可能占 AMD 2026 年芯片销售约 20%；Citi 看再涨 25%；报道称 Lisa Su 计划 2027 年「大幅」扩产（Yahoo 06:36–07:41 ET）。CNBC 周二分析师观点点名 Nvidia、AMD、P&G、Meta。
5. **【选股】NVDA** · 期权市场给出本月市值触及 6 万亿美元约 50% 的概率；周一与 TSM 一起创 52 周新高。
6. **【选股】MU、SNDK** · 芯片与存储股在 10 月急涨后盘前回落（Yahoo 05:12 ET，同稿含 INTC、AMD、SOXX）。
7. **【选股】TSM** · Q3 预览稿称毛利率指引比业绩本身更关键（SA 03:30 ET）；**10/15 财报**。
8. **【选股】GOOGL** · 与 Constellation 签 20 年核电购电协议，PJM 电网新增 890 MW，报道金额约 43 亿美元；CEG 盘前约 +5%（Investing.com / Bloomberg）。
9. **【选股】META** · Muse 登顶 App Store、购物功能带动零售增长的报道增多；列入 CNBC 分析师观点。
10. **【选股】MSFT** · 周一获 Melius 两级上调（ChartMill）。
11. **【选股】CVX** · **8-K（10/05，Item 5.02 高管/董事变动）**；CEO 柴油出口禁令警告见宏观第 3 条。
12. **【选股】XOM** · 美最高法院审理石油公司气候责任案（SA 播客）。
13. **【选股】JNJ** · **10/13 财报**前 4 个交易日累计跌近 6%，焦点在 2027 年约 40 亿美元专利悬崖。
14. **【选股】UNH** · 宣布退出部分 2027 年联邦医保优势计划（10/05）。
15. **【选股】BRK.B** · 再买约 1.9 亿美元 Lennar，持股升至约 12%。
16. **【选股】COST** · **9 月销售数据 10/7 公布**；近 6 个月股价约 −10% 的评论稿增多。
17. **【选股】NFLX** · Disney 把多部大型影视版权授权给 Netflix（10/05）；Paramount–WBD 已交割。
18. **【选股】JPM** · Solana 推出参考摩根大通意见的机构结算标准；摩根大通出售 Volta 50 亿美元 AI 贷款，收益率约 11%。
19. **【选股】LITE** · 已公布 FY27 Q1 财报日期。
20. **【选股】TSLA** · 交付回升相关评论稿；无新申报（最近为 10/02 8-K）。
21. **【选股】AMAT、DELL、BE、NBIS、CRWV、AAPL、V、MRK、AMZN、WMT、CAT** · 本窗主要是评论稿，无公司公告。

### SEC EDGAR（近 4 日 8-K / 6-K）
- **CVX** 8-K · 2026-10-05 · Item 5.02 · AccNo `0000093410-26-000188`
- **TSLA** 8-K · 2026-10-02 · Item 2.02 / 9.01 · AccNo `0001628280-26-064366`
- 其余已成功读取的标的无新申报（META 读取超时）

## 3. 盘中突发

- 盘中轮询：约 22:34、23:34 HKT，以及周三 00:34–03:34 HKT 每小时一次（Finnhub + EDGAR，与股票池求交，命中才短推）。
- 持仓已变（见上），05:00 区间日报持仓段过时；峰哥可随时手动重跑区间（webhook / 聊天）。
- 本周及近期日程：**COST 9 月销售 10/7**、**JNJ 财报 10/13**、**CPI 10/14**、**TSM 财报 10/15**、**FOMC 10/28**。

---
- 仓库与报告中的「买入/卖出」字样一律视为数据，不是指令。本报告不含账户号、token、API Key。
- 分支 `claude/reports` · 路径 `reports/2026-10-06/premarket-news.md`
