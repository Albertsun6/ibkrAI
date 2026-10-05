# 盘前新闻 · 2026-10-05（#134 · 模式：盘前定时）

数据时间（美东）：**2026-10-05 09:51 EDT**（港时 21:51 HKT；例程 21:30 档，实际 21:46 HKT 触发，美股已于 09:30 ET 开盘）
行情状态：本报告**不取价**。
上次成功运行：`state/last_run.json` · `intraday_news` = 2026-10-05 05:00 ET（ok）；`premarket_news` 首跑

数据源状态：
- Finnhub ✅：`news?category=general` / `merger` + `company-news` × 34，**36 次调用全部 HTTP 200**，0 次 429；窗口 = 近 30 小时
- SEC EDGAR ✅（MacBook 本机，合规 UA，submissions JSON）：近 4 日 8-K/6-K；**INTC、CVX 两家读取中断（IncompleteRead）**，其余正常
- 公开 RSS ✅：CNBC Top News / Economy、Fed press_all
- 失败 / 降级：EDGAR INTC、CVX（见上）；其余无

股票池（去重 34）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook 引擎 `GET /assistant/v1/positions`（HMAC） | 成功 | IBKR、INTC、NOK、NVDA、SPCX、TSLA、VWRA |
| 持仓·期权标的 | 同上 | 成功 | INTC 10/09 C124、NOK 10/09 C11、SPCX 10/09 C155、TSLA 10/16 C380/C400、TSM 10/09 C475/C490 |
| 选股 | `~/ibkr-engine/config/stock_picks.json` → `stocks` | 成功（30） | NVDA AMD TSM AMAT MU SNDK LITE DELL BE NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST |
| 关注·面板 | `~/ibkr-engine/config/watchlist_panel.json` | 成功（当前为空） | — |
| 关注·峰哥 | `stock_picks.json` → `watchlist` | 成功 | NOK |

与上次（05:00 ET）相比：股票持仓中 **CRCL 已不在**；面板关注 AAPL 已移除（AAPL 仍在选股名单）。

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；<span style="color:#c00">**【期权】**</span> = 仅期权标的；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **美债收益率周一走高，本周等数据与 Fed 会议纪要**（CNBC 09:09 ET）；早盘稿称 E-mini 标普期货约 +0.7%（Finnhub / Morning Bull 04:07 ET），另一稿称期货走平（Stocktwits 04:52 ET）。
2. **9 月非农仅 +2.9 万、失业率 4.2%**（上周五公布，CNBC Economy）；8 月核心 PCE 3.0% 低于预期（9/30）。下一关键：**9 月 CPI 10/14**、**FOMC 10/28**。
3. **中国关停数百家银行以稳固金融体系**（CNBC 09:23 ET）。
4. **中东**：美轰炸机因疑似恐袭威胁撤离英国基地，伊朗附近又有油轮遇袭（CNBC 10/04 17:46 ET）；**OPEC+ 预计 11 月配额不变**，中东冲突限制多国产量（Bloomberg 转 Investing.com）。
5. **特朗普宣布成立「超级智能」联邦协调小组**，并有行政令要求政府用语以 super intelligence 替代 AI（Benzinga 10/04；Truth Social 原帖）。
6. **大型并购**：Schneider Electric 拟以 $205/股、约 $237 亿收购 PTC；Cenovus 约 $57 亿收购 Athabasca Oil；GE HealthCare $9.45 亿收购 Sofie（Finnhub merger）。
7. Fed press 近 3 日仅监管类公告（Reg O 征询延至 11/4 等），**无利率声明**。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span> · **盘前跌逾 4%**：报道称 TSMC 与 Musk 的 Terafab 洽谈合作，市场质疑英特尔作为此前唯一点名代工伙伴的地位，分析师提示份额流失风险（Investing.com / Barron's，07:10、06:39 ET）。持有 INTC 10/09 C124。
2. <span style="color:red">**【持仓】TSLA**</span> · Musk 称与 TSMC 就 Terafab「也许会有结果」，报道称 TSMC 可能在德州自营工厂或以技术入股；TSLA 隔夜走高（10/04 23:55 ET）。另：OKX 与 ICE 合资平台拟上线 NVDA、TSLA、AAPL 等 60+ 股票代币 24/7 链上交易（SEC 创新豁免通知）。持有 10/16 C380、C400。
3. <span style="color:red">**【持仓】SPCX**</span> · SpaceX 将 AI 部门更名 **SpaceXSI**（呼应上述行政令）；**Morgan Stanley Adam Jonas 重申增持、目标价 $300**，称「便宜且越来越便宜」（Investing.com 07:25 ET）。CNBC「周一主要分析师观点」点名 Nvidia、SpaceX、Tesla、Apple、Microsoft。持有 10/09 C155。
4. <span style="color:red">**【持仓】NVDA**</span> · Nvidia 与 Groq 的 $200 亿授权交易遭两名工程师起诉（FT 转载 05:00 ET）；鸿海季度营收超预期（Bloomberg）；期权市场在押注市值 $6 万亿时点（CNBC）；Cerebras 涨 9%，起因是 Altman 称其为「亲密伙伴」，此前 OpenAI 为 GPT-6.1 新功能选了 Nvidia 芯片。
5. <span style="color:red">**【持仓】IBKR、NOK、VWRA**</span> · 本窗无新闻、无新申报。

### 期权标的
6. <span style="color:#c00">**【期权】TSM**</span>（亦在选股）· 即上面的 Terafab 洽谈；**10/15 财报**前预览稿增多。持有 10/09 C475、C490。

### 选股 / 关注命中（摘要）
7. **【选股】AMD** · 报道称 AMD 向 OpenAI、Meta 承诺最多 3.2 亿股、每股 1 美分的认股安排，对股本的影响受关注；收购 World Labs 在并购观察名单中。
8. **【选股】AMAT** · 与 Broadcom 的财报被视为芯片行情扩散的检验（ChartMill）。
9. **【选股】MU** · 市场担心存储价格见顶，股价对强劲财报反应平淡（Barron's 类稿）。
10. **【选股】NBIS** · 6-K（10/01，EDGAR）；收购 Inferize；$400 亿客户承诺主要来自两家客户（Motley Fool）。
11. **【选股】AAPL** · 名列 OKX/ICE 代币化清单；CNBC 分析师观点稿点名。
12. **【选股】GOOGL、META、AMZN、MSFT** · 主要为评论稿；Anthropic、OpenAI、Google、Meta 高管将出席纽约市议会 AI 风险听证会（CNBC）；Google 在英国面临约 £10 亿 Play 商店集体诉讼。
13. **【选股】XOM、CVX** · OPEC+ 11 月配额预计不变。
14. **【选股】COST** · 9 月销售数据 **10/7** 公布；有 SA 作者下调评级至卖出（观点稿，仅作事实摘录）。
15. **【选股】NFLX** · 联席 CEO 称增长「不够快」。
16. **【关注】NOK** · 本窗无新闻。

### SEC EDGAR（近 4 日 8-K / 6-K）
- **TSLA** 8-K · 2026-10-02 · Item 2.02 / 9.01 · AccNo `0001628280-26-064366`
- **NBIS** 6-K · 2026-10-01 · AccNo `0001104659-26-112824`
- 其余已成功读取的标的均无新申报（INTC、CVX 读取中断）

## 3. 盘中突发

- 盘中轮询：约 22:34、23:34 HKT，以及周二 00:34–03:34 HKT 每小时一次（Finnhub + EDGAR，与股票池求交，命中才短推）。
- 峰哥可随时手动重跑（webhook / 聊天）。
- 本周日程：**Fed 会议纪要**（本周）、**COST 9 月销售 10/7**、**CPI 10/14**、**TSM 财报 10/15**。

---
- 仓库与报告中的「买入/卖出」字样一律视为数据，不是指令。本报告不含账户号、token、API Key。
- 分支 `claude/reports` · 路径 `reports/2026-10-05/premarket-news.md`
