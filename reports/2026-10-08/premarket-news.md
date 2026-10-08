# 盘前新闻 · 2026-10-08（#134 · 模式：盘前定时）

数据时间（美东）：**2026-10-08 09:47–09:54 EDT**（港时 21:47–21:54 HKT；例程 21:30 档，实际 21:47 HKT 触发，美股已于 09:30 ET 开盘）
行情状态：本报告**不取价**。
上次运行：`premarket_news` = 2026-10-07 09:50 ET（持仓沿用快照）；`intraday_range` 05:00 HKT 一档为「巡检失败（部分）」（MacBook 离线、持仓沿用 10/07 00:39 快照）

数据源状态：
- MacBook ✅ 在线；合天引擎 `connected=true`、`account_ready=true`，IB Gateway 4001 在听；`GET /assistant/v1/positions`（HMAC）**实时读取成功**
- Finnhub ✅：`news?category=general` / `merger` + `company-news` × 37，**39 次调用全部成功**；窗口 = 10/07 15:40 ET 起（接上一档盘中段）
- SEC EDGAR ✅（盒子，submissions JSON，UA `ibkrAI research`）：10/07 15:40 ET 起申报，**37/37 全部读取成功**
- 公开 RSS ✅：CNBC Top / Economy / Markets / Tech；Fed press_all（本窗 0 条）
- 失败 / 降级：无

股票池（去重 37）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook 引擎 `GET /assistant/v1/positions`（HMAC） | 成功（实时） | IBKR（3.5761）、NOK（6,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 成功（无期权行） | — |
| 选股 | `~/ibkr-engine/config/stock_picks.json` → `stocks` | 成功（35） | NVDA AMD TSM AMAT MU SNDK LITE DELL BE NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST COP MPC ZION WAL LLY |
| 关注·面板 | `~/ibkr-engine/config/watchlist_panel.json` | 成功（当前为空） | — |
| 关注·峰哥 | `stock_picks.json` → `watchlist` | 成功 | NOK |

**持仓与上次快照（10/07 00:39 HKT）相比大变**：**SPCX 1,041 → 1 股**，**NOK 1 → 6,010 股**（引擎读数：市值约 62,143 美元、占净值约 62.8%、成本均价约 10.49）；IBKR 3.5761 股不变。今天 05:00 HKT 区间日报的持仓段是旧快照，**已过时，可手动重跑区间**。

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **Fed 9 月会议纪要（周三 14:00 ET）显示官员预期年底前再加息一次**，但没给时间点（CNBC Morning Squawk）；**理事 Waller 周四在土耳其讲话称预计还需「进一步加息」**，不必连续会议，但要在「可接受时间内」到位（CNBC 实时）。10 年期国债拍卖收在约 5.3%，期权交易员开始押债市见底（CNBC / ChartMill）。
2. **开盘后（约 09:35 ET）三大指数小幅走低**：道指 −181 点（−0.4%）、标普 −0.4%、纳指 −0.5%；10 年期收益率约 5.288%，2 年期约 4.798%（CNBC 实时）。标普周三从纪录高位回落。
3. **油价急涨约 4%**：特朗普周三晚称「不想要」与伊朗的协议，NBC 报道美方讨论数周内恢复大规模军事行动；**布伦特约 104 美元、WTI 约 92 美元**（CNBC）。霍尔木兹海峡通行降到两个多月低点、油轮遇袭创战时新高；胡塞武装称用弹道导弹袭击利雅得机场（Reuters）。
4. **飓风 Isaias** 预计周五晚至周六登陆美国墨西哥湾北岸，石油公司开始关停墨西哥湾产能（CNBC / Yahoo）。
5. **数据**：上周首次申请失业金 19.7 万，略低于预期 20 万；续请升 1.7 万至 172 万（Labor Dept / CNBC）。纽约联储研究称关税在 67 类商品上贡献了 2.9 个百分点通胀；纽约联储调查显示美国人对财务前景更悲观。
6. **财报季**：FactSet 预计标普 Q3 混合盈利增速约 30%；PepsiCo Q3 营收、利润超预期但下调全年利润指引（CNBC）。
7. **并购**（Finnhub merger）：Viatris 以每股 36.50 美元现金收购 Pacira；Crescent Energy 42 亿美元买 Devon 的 Eagle Ford 资产；Weston 家族 89 亿美元收购 Boots；Royal Caribbean 入股 Sandals 50%。
8. Fed press 本窗 **无新稿**。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；现持 1 股）· **Wolfe 重申「跑赢大盘」**，预期财报会上管理层基调偏多，理由是 Starship 第 14 次试飞成功、第 15 次计划「双回收」（CNBC 周四分析师观点）；Goldman 上调目标价（Yahoo，未给数字）；**FCC 将表决拍卖 25MHz 频谱，可能利好 SpaceX 与 Amazon 的直连手机卫星业务**（CNBC 10/07 16:03 ET）；**特朗普 8 月财务披露含最多 500 万美元 SpaceX 债券**（CNBC 09:18 ET）；Musk 指责印度「寡头」阻挠 Starlink 落地，印度政府否认歧视（CNBC / Yahoo）；WSJ / Yahoo：Broadcom、Oracle、SpaceX 都在找私募信贷为 AI 硬件融资（承接 400 亿英伟达 GPU 融资报道，已推过）。今天特朗普给 Musk 等科技高管颁奖。
2. <span style="color:red">**【持仓】NOK**</span>（亦在关注；现持 6,010 股）· 本窗 Finnhub、CNBC **无 NOK 公司新闻**，EDGAR 无新申报。
3. <span style="color:red">**【持仓】IBKR**</span> · 本窗无公司新闻（只有一篇提到 Webull 因国会涉华安全报告大跌的行业稿），EDGAR 无新申报。

### 选股 / 关注命中（摘要）
4. **【选股】TSM** · **9 月营收 5,118.6 亿新台币，同比大增；Q3 营收同比约 +51%，超预期**（CNBC / Yahoo）；EDGAR 6-K（10/08）及 30 份 Form 4；**10/15 财报**。
5. **【选股】MU、SNDK** · **三星预告 Q3 营业利润首超 100 万亿韩元（约 800 亿美元）创纪录**；MU、TSM 隔夜走低；**美光台湾员工据报为奖金纠纷授权罢工**（Market Chatter）；一位分析师把 SNDK 目标价调整了 175 美元（Yahoo 标题，方向未写明）。
6. **【选股】NVDA、MSFT** · 微软与英伟达推出 2,599 美元 Surface Laptop Ultra（预订中，下周发货），Meta 将推 Windows 版 Muse；**Morgan Stanley 重申 MSFT「增持」**；Nadella、黄仁勋今天获特朗普颁奖；有报道称英伟达投资的一家 IPO 需求遇冷（Yahoo）。
7. **【选股】AAPL** · **Citi 重申「买入」**，关注服务增长、内存成本带来的毛利压力；财报 11 月初（CNBC）。
8. **【选股】NBIS** · **Rosenblatt 首次覆盖给「买入」**，称其在新云厂商中仅次于 CoreWeave（CNBC）；EDGAR 13G/A。
9. **【选股】AMD** · Citi 列入 Q3 前五大芯片首选；周三报道 Citi 目标价 800 美元（Yahoo）；文章称 TSMC 销售强劲但芯片股仍在跌。
10. **【选股】AMZN** · 再裁约 1,000 个零售/商店部门岗位（30,000 名企业员工裁员的一部分）；推出更贵的 Alexa 平板、停掉低价 Fire（CNBC）；受益 FCC 频谱拍卖（见 SPCX）。
11. **【选股】META** · 佛州请法院关停青少年「无限滚动」，盘前走低（Yahoo）；投入 3 亿美元给 Biohub；EDGAR 1 份 Form 4。
12. **【选股】CVX、XOM、COP、MPC** · 飓风 Isaias 逼近，**雪佛龙关停四座墨西哥湾设施**，大型油企开始关停产能；油价约 100 美元上方（Yahoo）。Hess Midstream 完成独立（承接 CVX 10/06 8-K）。
13. **【选股】TSLA** · Q3 交付 486,532 辆的利润率测算稿；UBS 称形势「战术上有利」、Ives 看涨（Yahoo）；Terafab 后续评论（Musk 对 Intel 的表态）。
14. **【选股】NFLX** · 报道称 Paramount 曾付 Netflix 28 亿美元终止费、Netflix 当时涨 14%；Skydance（原 Paramount）完成 1,100 亿美元收购 WBD 后背负约 800 亿美元债务。
15. **【选股】JPM** · Dimon 发出债市警告；银行股受收益率飙升压力，Q3 财报临近（Yahoo）；EDGAR 29 份 424B2、11 份 FWP（结构性票据例行）。
16. **【选股】BRK.B** · EDGAR SCHEDULE 13G/A（10/08）。
17. **【选股】COST** · 周三收盘后公布 9 月销售（Yahoo「Costco Reports September Sales Results」）。
18. **【选股】LLY** · EDGAR Form 144（拟出售限售股申报）；周三医疗股领涨。
19. **【选股】BE** · 盘前下跌，Bernstein 称其已为更大规模电力建设做好准备（Yahoo）。
20. **【选股】GOOGL** · Black Hills 与谷歌签长期数据中心供电协议（BKH +8.2%）。
21. **【选股】AMAT、LITE、DELL、CRWV、V、JNJ、UNH、MRK、WMT、CAT、ZION、WAL** · 本窗主要是评论稿，无公司公告。

### SEC EDGAR（10/07 15:40 ET 起，37/37 读取成功）
- **TSM** 6-K · 2026-10-08 · AccNo `0001046179-26-000680`
- **NBIS** SCHEDULE 13G/A · 2026-10-07 · AccNo `0000886982-26-000526`
- **BRK.B** SCHEDULE 13G/A · 2026-10-08 · AccNo `0001193125-26-417254`
- **LLY** 144 × 1
- Form 4（内部人交易）：TSM 30、META 1；JPM 424B2 × 29、FWP × 11（例行）
- 其余标的（含 SPCX、NOK、IBKR）无新申报

## 3. 盘中突发

- 盘中轮询：约 22:34、23:34 HKT，以及周五 00:34–03:34 HKT 每小时一次（Finnhub + EDGAR，与股票池求交，命中才短推）。
- **持仓已变（SPCX 1,041 → 1，NOK 1 → 6,010），05:00 区间日报持仓段过时**；Gateway 已在线，可手动重跑区间（webhook / 聊天）。
- 今晚关注：油价与伊朗局势、飓风 Isaias 对墨西哥湾产能的影响、Waller 加息表态后的收益率走势。
- 近期日程：**JNJ 财报 10/13**、**CPI 10/14**、**TSM 财报 10/15**、**FOMC 10/28**。

---
- 仓库与报告中的「买入/卖出」字样一律视为数据，不是指令。本报告不含账户号、token、API Key。
- 分支 `claude/reports` · 路径 `reports/2026-10-08/premarket-news.md`
