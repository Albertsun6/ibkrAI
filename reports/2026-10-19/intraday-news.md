# 盘中新闻 · 2026-10-19（#134 · 模式：盘中定时 · 部分降级）

接盘前指针：`premarket_news` 终点 ≈ 09:35 ET；**首档**盘中已写于约 **10:42 ET / 22:42 HKT**（commit 指向同路径既有稿）。本档为柔性窗末段触发（例程开火约 **23:59 HKT**）· **第二档**盘中新闻。

## 盘中 · 2026-10-19 约 11:59 ET（23:59 HKT 10/19）· 定时 · 盘中新闻 · 第二档

模式：**盘中新闻 · 定时（第二档）**（#134 · 部分降级；柔性最多晚 15 分钟档，本轮约 23:59 HKT 开火）
时间窗（美东）：**2026-10-19 10:42 – 约 11:59 ET**（港时 22:42 – 23:59 HKT 10/19；接首档终点）
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected**（`connectivity_state=disconnected`，`positions=[]`）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）
- ❌ **Finnhub**：钥匙串 `ibkr-engine.finnhub-api-key` 只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch 为主
- SEC EDGAR ✅：本窗 **39/39** 读取成功；命中 **8**（**JPM 424B2 ×8**；**无 8-K**；持仓四标的 **0** 命中）
- 公开 RSS ✅：CNBC Markets 本窗 recent **6**；Tech **1**；Economy **0**；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+焦点选股）、Google News RSS、WebFetch 核对 CNBC 直播页（更新至约 **11:58 ET**）

股票池：去重 **38**（持仓快照 4 + 选股 live `stock_picks.json` **35** + 关注 watch **NOK**；SPCX 已在选股）。**关注列表暂不可用**（面板 follow=0）；峰哥关注栏 watch=NOK 引擎 live 可读。

（对照首档曾用 universe 种子 67：本档以 Mac mini 引擎现役选股文件为准，主表 35 只。）

### 1. 宏观（本窗新/更新）
1. **午盘指数（新数字）**：CNBC 直播约 **11:58 ET** 更新：纳指约 **+1.7%**、标普约 **+0.8%**、道指约 **+66 点（+0.1%）**（[CNBC 直播](https://www.cnbc.com/2026/10/18/stock-market-today-live-updates.html)）。GNews 旁证题头称纳指约 +1.67% / 标普约 +0.85% / 道指约 +0.20%。相对首档约 10:41 的「纳约 +1.4% / 标普约 +0.7%」，午盘科技继续走高。上周：标普近 −2%、纳指 −4.5%、IT 超 −6%（续）。
2. **芯片反弹延续（新）**：CNBC：SOXX 约 **+3.7%**、SMH 约 **+3.2%**，芯片股有望结束约 **9 连阴**；Intel 约 **+5%**（JPM 上调续）、AMD 约 **+4%**、MU 约 **+5%**。Yahoo/GNews：「Micron、Intel lead chip recovery」等约 10:43–11:36 ET。
3. **AI 信用 / CRWV（更新）**：首档约 10:09 称 CRWV 盘中翻绿接近平盘；CNBC 约 11:58 口径改为 CoreWeave **约 +3%**（高盛升至 Buy 后）。并行：Oracle 债券接近 junk、AI 融资担忧（CNBC「Attention turns to Oracle…」）；JPM 维持 CRWV Overweight（Yahoo 约 10:42）；StoneX 等评 Galaxy 数据中心相对 CRWV 债务叙事（GNews）。只记事实，不写建议。
4. **油价 / 住房 / 国债（续）**：Brent 跌超 **1%** 至约 **$108**、WTI 约跌 **1%** 至约 **$100**（CNBC）；HMI 10 月 **29**（2012-06 以来最低）续；10 年期约 **5.085%**、30 年约 **5.424%**（首档已报，本窗无新 Fed 稿）。Fed press_all 本窗 **0**。
5. **本周财报日历（续）**：NFLX 周二盘后；TSLA / META 周三（CNBC）。

### 2. 公司（与股票池求交 · 本窗）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静**：本窗 Yahoo **0** 公司硬稿；GNews 无直接公司公告；**无新 EDGAR**。首档「财报后第二个交易日」续。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **午盘跟涨续**：CNBC 约 11:58 称约 **+5%**（JPM Underweight→Neutral 续）；Motley Fool「Why Intel Stock Popped」约 11:27 ET；Yahoo「Micron, Intel lead chip recovery」约 10:43。**无新 EDGAR**；无公司新硬公告。产出/Kiryat Gat 本窗无新官方披露。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **静**：Yahoo 仅 ADR 欧股普跌类聚合 1 条；GNews 无公司财报硬稿；**无新 6-K**。续盯 **10/22** 三季报（盘前共识约 €5.06B / €462M adj EBIT）。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **赠股叙事午盘续扩散 + 合并投机评论**：CNBC Tech/Markets 约 **12:00 UTC / 16:00Z** 再推 Musk「明年给每个美国孩子一股 SpaceX」；Yahoo/GNews 大量转发（CBS/WaPo/USA Today 等约 11:03–11:40 ET）；另有「SpaceX–Tesla 2026 年底前合并可能」评论稿（Yahoo 约 11:40，媒体推测，**非公司申报**）。公司 IR 仍为 **10/20 盘后**三季报 + webcast **16:30 ET**（首档已报）。**EDGAR 无** SPCX 本窗申报。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV / NVDA / AMD / MU / SNDK** · 见宏观；Sandisk（SNDK）Yahoo 题头午盘大涨叙事；芯片 ETF 反弹。
6. **【选股】AMZN** · Morgan Stanley「Top Pick」/ AWS（Yahoo 约 11:25 ET）。
7. **【选股】META** · MS 上调目标价但提示 DAU；下周财报解读难度评论（Yahoo）。
8. **【选股】NFLX** · Seaport「show-me」期 + 目标价下调评论（Yahoo 约 11:58 ET），明日盘后财报临近。
9. **【选股】MSFT** · 媒体称搁置 Nscale Loughton 数据中心（互联延迟）（Yahoo 约 11:04）。
10. **【选股】JPM** · EDGAR 本窗仅例行 **424B2 ×8**；媒体侧另有 JPM Coin 上以太坊（Yahoo 约 11:29–11:45）。
11. **【选股】TSLA** · 与 SPCX 合并投机评论并列；佛罗里达 Roadster 相关政客表态（媒体）。
12. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（10:42 ET 起，39/39）
- **JPM**：424B2 ×8（结构化票据），例行。
- **无持仓公司新申报，无 8-K。**

### 3. 盘中突发提示
- 持仓侧：**INTC** 仍是本窗可见度最高（JPM 上调 + 芯片反弹）；**SPCX** 赠股叙事午盘再扩散、明日（10/20）盘后财报临近；**IBKR/NOK** 本窗无新硬公告。
- 选股侧：纳指午盘约 +1.7%；**CRWV** 口径从早盘翻绿转为 CNBC 约 +3%；**ORCL** 信用/ junk 叙事仍是 AI 融资敏感轴；NFLX 明日盘后。
- 宏观：油价回落续；HMI/国债首档已报；Fed 本窗无官方稿。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（面板 follow=0；watch=NOK）。
- 首档（10:42 ET）详见本文件上一版内容要点：开盘段纳约 +1.4%、CRWV 约 10:09 翻绿、EDGAR JPM 424B2×11。

---
来源：SEC EDGAR、CNBC RSS/直播页、Fed press RSS、Yahoo 个股 RSS、Google News RSS、WebFetch（Finnhub 本档不可用）。只读，不下单，不含买卖建议。
生成：2026-10-20 00:04 HKT · 例程 #134 盘中新闻第二档
