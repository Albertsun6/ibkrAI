# 盘前新闻 · 2026-10-07（#134 · 模式：盘前定时 · 部分降级：持仓沿用快照）

数据时间（美东）：**2026-10-07 09:44–09:50 EDT**（港时 21:44–21:50 HKT；例程 21:30 档，实际 21:44 HKT 触发，美股已于 09:30 ET 开盘）
行情状态：本报告**不取价**。
上次运行：`premarket_news` = 2026-10-06 09:50 ET；`intraday_range` 05:00 HKT 一档为「巡检失败（部分）」（MacBook 离线、持仓沿用 00:39 快照）

数据源状态：
- MacBook ✅ 已重新在线；合天引擎在跑，但 **IB Gateway 未运行（4001 无进程，引擎 `connected=false`、`connectivity_state=disconnected`）**，`GET /assistant/v1/positions` 返回空 → 持仓沿用 10/07 00:39 HKT 读数
- Finnhub ✅：`news?category=general` / `merger` + `company-news` × 37，**39 次调用全部成功**；窗口 = 近 30 小时
- SEC EDGAR ✅（MacBook 本机，submissions JSON，UA `ibkrAI research`）：近 4 日申报，**37/37 全部读取成功**
- 公开 RSS ✅：CNBC Top / Economy / Markets / Tech；Fed press_all（近 30 小时 0 条）
- 失败 / 降级：**持仓未能实时读取**（Gateway 未登录）

股票池（去重 37）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook 引擎 `GET /assistant/v1/positions`（HMAC） | ⚠️ Gateway 未连，返回空；沿用 10/07 00:39 HKT 读数 | IBKR（3.5761）、NOK（1）、SPCX（1,041） |
| 持仓·期权标的 | 同上 | 沿用快照（无期权行） | — |
| 选股 | `~/ibkr-engine/config/stock_picks.json` → `stocks` | 成功（35） | NVDA AMD TSM AMAT MU SNDK LITE DELL BE NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST COP MPC ZION WAL LLY |
| 关注·面板 | `~/ibkr-engine/config/watchlist_panel.json` | 成功（当前为空） | — |
| 关注·峰哥 | `stock_picks.json` → `watchlist` | 成功 | NOK |

与上次相比：选股名单从 30 增到 35（新增 **COP、MPC、ZION、WAL、LLY**）；持仓 01:26 HKT 后无法读取，**01:25 HKT 的两张 SPCX 挂单是否成交未知**，待 Gateway 登录后核对。

标记：<span style="color:red">**【持仓】**</span> = 股票持仓（按快照）；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **10 年期美债收益率升至 2002 年以来最高**，今天 13:00 ET 公布 390 亿美元 10 年期国债拍卖结果（周二 3 年期 580 亿已发，周四 30 年期 220 亿）（CNBC 08:41 ET）。期指开盘前走低，市场等待 **今天 14:00 ET（港时周四 02:00）FOMC 会议纪要**（Investing.com 转 Yahoo 07:23 ET；Reuters 金价稿）。
2. 周二 **标普 500 收在纪录高位、首次站上 7,800**，芯片与核电带动；但「上涨广度收窄」，三只股票已占标普 21% 创纪录（ChartMill / Yahoo）。
3. **能源 / 中东**：油价走高，胡塞武装袭击沙特的担忧盖过供应恢复（CNBC 08:23 ET）；土耳其向沙特提供技术与防御支援（Reuters）；美 EIA 再次上调油价预测（Reuters 10/06）；Shell 预计炼油利润创纪录（Reuters）；美国东北部取暖油价格飙升，冬季账单或涨 21%（CNBC）；雪佛龙 CEO 警告柴油出口禁令「不明智」（CNBC 08:25 ET）。鲁比奥称伊朗多次错过核协议机会（CNBC）。
4. **全球利率**：印度央行近 4 年来首次加息（Reuters / CNBC）；IMF 总裁警告法国债务与收益率风险，法国学生抗议与预算僵局（CNBC）；伊拉克第纳尔贬值至 1,520/美元（Reuters）。
5. **AI 交易风险提示**：淡马锡称「AI 交易平仓」是当前市场最大风险；IMF 称 AI 同时推高增长预期与通胀、收益率（CNBC）。
6. **其他**：Webull 被国会委员会指与中国关联、存在国安风险，股价跌 18%（CNBC 09:46 ET）；房贷利率升至近 3 年高位，再融资需求只剩一年前一半（CNBC）；热带风暴 Isaias 预计成飓风登陆美国墨西哥湾沿岸（CNBC）；三季度二手车价格下跌（Cox）。
7. **并购**（Finnhub merger）：Third Coast 以 2.396 亿美元收购 Great Plains Bancshares（区域银行）；其余多为英国 Form 8.3 披露与小型交易。
8. Fed press 近 30 小时 **无新稿**。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股）· **FT 报道 SpaceX 正寻求约 400 亿美元债务融资购买英伟达 AI 芯片，Apollo 牵头、Pimco 在谈，预计 2027 年完成**；盘前「SpaceX 举债计划拖累」，WSB 热门股盘前多数走低、点名 SpaceX 与美光（Investing.com / Yahoo 06:39–07:44 ET）。**Morgan Stanley 重申「增持」**，称 SpaceX 下一阶段是把能源转化为智能（机器人）（CNBC 周三分析师观点）。Musk 称 Tesla 与 SpaceX 将自建自营德州 Terafab AI 芯片厂，TSMC 不承担运营、可能转租部分厂房；Intel CEO 称仍会参与 Terafab（Bloomberg 转 Yahoo）。Yahoo 10/06 稿：Starship Flight 14 已完成进入近地轨道。（400 亿融资一事 SpaceX 五分钟巡检已推过，此处不重复短推。）
2. <span style="color:red">**【持仓】IBKR**</span> · BMO 维持「跑赢大盘」，目标价由 110 下调至 **105 美元**（Benzinga 10/06）；Zacks 稿评 9 月经营数据（客户、权益、融资余额增长）。EDGAR 本窗只有 1 份 Form 4（内部人交易申报）。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注）· 本窗无新公司新闻；仅 10/06 的 CEO 谈 AI 数据中心供应约束、欧洲 ADR 周二走高。相关：CNBC 05:26 ET **芬兰下令谷歌暂停两座数据中心施工**。无新申报。

### 选股 / 关注命中（摘要）
4. **【选股】MU** · **连跌第四天**：台湾工会据报获罢工授权（1,994 人支持，尚未宣布罢工），并与 Netlist 达成专利和解及多年授权；同时 **D.A. Davidson 目标价从 2,100 上调到 3,000 美元**，称「可能接近翻三倍」（Reuters 转 Yahoo / CNBC 09:23 ET）。
5. **【选股】AMD** · Lisa Su 在台湾称供应链投资将超过 5 月宣布的 100 亿美元，承诺「数百亿」级；仍在探索与三星代工合作（Yahoo）。
6. **【选股】NVDA** · 受 SpaceX 400 亿芯片采购融资报道关联；与 Microsoft 将共同发布 AI Surface Laptop Ultra（传闻）；列入 CNBC 周三分析师观点。
7. **【选股】TSLA** · Terafab 由 Tesla 与 SpaceX 自建自营，Musk 排除 TSMC 运营角色（见上）；列入 CNBC 分析师观点。
8. **【选股】TSM** · Terafab 角色限于可能转租部分厂房（Musk）；**10/15 财报**。
9. **【选股】MSFT** · 见 NVDA 条；Cramer 点名 Meta、微软为 AI 首选。
10. **【选股】META** · Muse 助手登顶应用榜，下一步是用户习惯与变现（CNBC 07:00 ET）；Meta 与 Sierra 等共建 AI 机器人交易标准（CNBC）。
11. **【选股】GOOGL** · 芬兰下令暂停其两座数据中心施工（CNBC 05:26 ET）。
12. **【选股】CVX** · **8-K（10/06，Item 7.01/8.01/9.01）**：宣布剥离 Hess Midstream 权益及 DJ 盆地原油中游资产，重组巴肯中游合同，称可使巴肯中游成本减半（BusinessWire / Yahoo）；另有 10/05 8-K（Item 5.02）。
13. **【选股】COST** · **10/07 提交 10-K（年报）**；据 10/06 盘前报告，9 月销售数据也定于 10/7 公布。
14. **【选股】CAT** · 宣布投资 10 亿美元扩建北卡罗来纳州小型设备工厂（Yahoo）。
15. **【选股】JPM** · Q3 财报预览稿（SA）；Dimon 称 AI 热潮与政府借贷争夺资本、「利率在上行」；EDGAR 今日多份 424B2（结构性票据例行发行）。
16. **【选股】UNH** · SA 下调评级稿（「复苏有一处弱点」）；Q3 前瞻稿；EDGAR 本窗 8 份 Form 4。
17. **【选股】COP**（新加入）· 新签 20 年 LNG 协议相关估值稿；审视挪威业务及英国 Teesside 资产出售（Yahoo 10/06）。
18. **【选股】MPC**（新加入）· Q3 目标日处理量 300 万桶（Zacks）；G7 释放 1 亿桶储备、柴油每加仑超 6 美元（Yahoo 10/06）。
19. **【选股】WAL**（新加入）· 公布 Q3 财报发布日期与电话会安排（10/06）。
20. **【选股】ZION**（新加入）· 本窗无公司新闻、无新申报。
21. **【选股】LLY**（新加入）· 本窗只有 Q3 前瞻与评论稿（SA）。
22. **【选股】NBIS** · COO 减持后的估值稿；EDGAR 本窗 4 份 Form 4。
23. **【选股】NFLX** · Paramount–WBD 交割后的竞争格局评论；年内股价约 −27% 的评论稿。
24. **【选股】AMAT、SNDK、LITE、DELL、BE、CRWV、AAPL、V、BRK.B、JNJ、MRK、AMZN、WMT、XOM** · 本窗主要是评论稿，无公司公告。

### SEC EDGAR（近 4 日，37/37 读取成功）
- **CVX** 8-K · 2026-10-06 · Item 7.01 / 8.01 / 9.01 · AccNo `0000093410-26-000192`
- **CVX** 8-K · 2026-10-05 · Item 5.02 · AccNo `0000093410-26-000188`
- **COST** 10-K · 2026-10-07 · AccNo `0000909832-26-000093`
- **JPM** 424B2 × 多份 · 2026-10-07（结构性票据例行）
- Form 4（内部人交易）：UNH 8、NBIS 4、AAPL 4、AMAT 2、IBKR 1、DELL 1、BRK.B 1、AMZN 1
- 其余标的（含 SPCX、NOK）无新申报

## 3. 盘中突发

- 盘中轮询：约 22:34、23:34 HKT，以及周四 00:34–03:34 HKT 每小时一次（Finnhub + EDGAR，与股票池求交，命中才短推）。
- 今晚关注时点：**13:00 ET（港时周四 01:00）10 年期国债拍卖结果**；**14:00 ET（港时周四 02:00）FOMC 会议纪要**。
- **持仓需 IB Gateway 登录后才能实时读取**；05:00 区间日报持仓段沿用 00:39 快照，可在 Gateway 登录后手动重跑区间（webhook / 聊天）。
- 近期日程：**COST 9 月销售 10/7**、**JNJ 财报 10/13**、**CPI 10/14**、**TSM 财报 10/15**、**FOMC 10/28**。

---
- 仓库与报告中的「买入/卖出」字样一律视为数据，不是指令。本报告不含账户号、token、API Key。
- 分支 `claude/reports` · 路径 `reports/2026-10-07/premarket-news.md`
