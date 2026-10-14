# 盘前新闻 · 2026-10-14（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-10-13 15:44 ET – 2026-10-14 约 09:36 ET**（港时 10/14 03:44 – 约 21:36 HKT；例程 21:30 档，实际约 21:36 HKT 触发，美股已于 09:30 ET 开盘）
行情状态：本报告**不取价**。
上次运行：`intraday_news` = 2026-10-13 15:44 ET（ok_degraded，本窗起点）；`intraday_range` = 2026-10-13 21:11 UTC ≈ 10/14 05:11 HKT（ok_degraded）；`premarket_news` 上次 = 2026-10-13 13:57 UTC

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`）；Mac mini ❌ **离线**
- Finnhub ✅ **部分可用**（钥匙串 `ibkr-engine.finnhub-api-key` 自 MacBook 读取；公司新闻 **60/67 HTTP 200**，尾部 **7×429**：PCG/AES/OKLO/SMR/CCJ/GEV/BE；窗内命中约 **487** 条 / **44** 标的有稿；另拉 general/merger 宏观）
- SEC EDGAR ✅（盒子，submissions JSON）：10/13 15:44 ET 起申报，**67/67 全部读取成功**；非例行 **MRK 8-K（5.02）**、**FNV 6-K**；其余多为 JPM 424B2/FWP 等
- 公开 RSS ✅：CNBC Top / Economy / Markets / Tech；Fed press_all（本窗 **0** 条）
- 补充 ✅：Yahoo Finance RSS（持仓+重要选股）、Google News RSS（SpaceX/NOK/INTC/IBKR + 宏观关键词）、WebSearch 核对 CPI/Starlink/Intel 工厂事故/IBKR 财报与质押、BofA 等硬事实
- 失败 / 降级：IB Gateway **断开**（`connected=false`，positions=[]）→ 持仓沿用 **2026-10-10 05:07 HKT** 快照；面板关注空（follow=0）；Finnhub 尾部 7 标的 429；Mac mini 离线

股票池（去重 67）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook 引擎 GET /assistant/v1/positions | ⚠️ Gateway 断，沿用 10/10 05:07 HKT 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | MacBook `config/stock_picks.json` → `stocks` | ✅ 64 | NVDA AMD TSM AMAT MU SNDK LITE DELL NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST COP MPC ZION WAL LLY NEM AEM B AU GFI KGC WPM FNV RGLD SIG SII CEG VST TLN NRG NEE ETR BEP D AEP SO DUK XEL PCG AES OKLO SMR CCJ GEV BE |
| 关注·面板 | `watchlist_panel.json` / API follow | 空（follow=0） | — |
| 关注·峰哥 | 引擎 `/assistant/v1/watchlist` + `stock_picks.json` → `watchlist` | ✅ | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **9 月 CPI 超预期**：劳工部公布 9 月同比 **3.7%**（8 月 3.4%；华尔街预期约 3.6%），环比约 **0.6%**（约五个月最大月增）；汽油费用大涨是主因之一；核心同比约 **2.6%**（略高于预期约 2.5%）（BLS / AP / WSJ / CNBC 10/14）。
2. **社安 2027 COLA**：**3.6%** 上调正式公布，平均约每月 +$75 量级报道（SSA / AP / CBS / CNBC）。
3. **大行财报日续演**：**摩根士丹利** 超预期（股票交易收入强）；**美国银行** 三季报收入约 **299.6 亿美元** 逊于约 305.8 亿共识，净利约 **69 亿美元** / EPS **0.91**；计入约 **12 亿美元** 不可抵税监管和解（反洗钱/制裁合规相关）后拖累约 **0.17** EPS；剔除后约 1.08 vs 共识约 1.11；媒体称股价盘初大跌约 7%（CNBC / 公司 IR / 24/7 Wall St.）。**贝莱德** 季报利润超预期、客户资金流入约 **2050 亿美元**（CNBC）。
4. **ASML 季报**：利润大超预期、称订单兴趣延至约 **2030**；但 Q3 营收不及预期引发卖压，外溢至存储/设备链（MU/SNDK 等评论稿）（CNBC Tech / Yahoo）。
5. **地缘与能源**：也门胡塞袭击沙特阿美设施相关报道；伊朗称「倒数」打击美舰；油价因 IEA 约束警告与中东扰动走高（CNBC / Reuters）。乌克兰方面同步报道俄方打击能源设施与 Starlink/Starshield 限速（见持仓 SPCX）。
6. **联储**：Fed press_all 本窗 **0** 条新稿；公开讨论仍围绕通胀升温与加息路径（Bloomberg/Reuters 评论）。
7. **其他**：FBI 逮捕一名沙特籍 OpenAI 员工（会议室窃听装置指控）；存储/芯片抛售叙事延续（中国存储竞争/CXMT 等）（CNBC Tech）。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照持 1 股）· **乌克兰指控 SpaceX 对军用 Starshield/Starlink 终端施加约 100 mph（约 160 km/h）移动速度上限**，未提前通知，导致部分无人机任务中断、前线通信/后勤受影响；乌国防部称正与美方、SpaceX、北约伙伴沟通（Reuters / NBC / DW / Ukrinform / CNBC 10/14）。另：媒体续写 **Grain 800 MHz 频谱收购约 80 亿美元**（Musk 称「最后关键频谱拼图」）及对运营商竞争叙事；Ron Baron 称 SpaceX 远期或值数万亿美元量级（评论稿，非公司公告）（WSJ / Ars / Motley Fool / Yahoo）。EDGAR 无 SPCX 新申报。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **以色列南部 Kiryat Gat 英特尔工厂爆炸**：至少 **3 人重伤**；警方称疑似气瓶爆炸起火，并排查危化品（含半导体用气体如三氟化氮）泄漏；消防控制火源，市长呼吁避开工业区（Jerusalem Post / AA / Ynet / Walla 10/14）。另有 ASML 季报外溢、与 Marvell 对比等评论稿；**10/29 财报**临近。EDGAR 无新申报。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **Enterprise Campus Edge 出售给 AURELIUS** 后续报道：预计 2027 上半年交割；RCR Wireless 称无人机等单元仍留公司、MPW 方案仍在菜单；SDxCentral / The Fast Mode 等跟进（Google News / 公司侧稿）。Seeking Alpha 窄幅震荡评论。EDGAR 无新申报。
4. <span style="color:red">**【持仓】IBKR**</span>（3.5761 股）· **三季报定于 10/15（周四）盘后**，电话会约 16:30 ET（MarketBeat / 公司日程）。**10/13** 宣布经 **zerohash** 为合格客户上线 **以太坊质押**（Client Portal 质押面板；奖励以加仓形式计入）（Nasdaq 新闻稿 / Investing.com）。Motley Fool 等有「明日财报」前瞻稿。EDGAR 无新申报。

### 选股 / 关注命中（摘要）
5. **【选股】JPM** · 昨日财报余波仍在；本窗大量 **424B2/FWP** 结构性票据补充（EDGAR 约 40 份量级）；媒体续写消费银行与投行业务、2027 警示等评论（Yahoo / CNBC）。
6. **【选股】UNH / JNJ** · 昨日超预期季报后的深潜与目标价评论（UNH 利润率/AI；JNJ「beat and raise」后股价仍跌等）（Yahoo）。
7. **【选股】MRK** · **8-K Item 5.02**（10/13 16:36 ET）：选举 **Paul J. Diaz** 入董事会，自 **2026-11-01** 生效，并任审计委员会与研究委员会成员（SEC AccNo `0000310158-26-000237`）。
8. **【选股】MU / SNDK** · 存储链续压：ASML 营收不及预期外溢；Musk 称美光定价「合理」、指部分同行「敲诈」的评论广泛转载；CXMT/中国竞争「纸老虎」等对立稿（Yahoo / CNBC）。
9. **【选股】TSM** · 财报前夕亚洲交易走强/波动预期稿；ASML 指引与晶圆代工链联动讨论（Yahoo）。
10. **【选股】NVDA / AMD / MSFT / META / AAPL / GOOGL** · AI 轮动与集中度评论；Meta Muse Wonder 叙事；Apple 智能家居/Home 硬件策略稿；NVDA 回购与「大到不能倒」评论（Yahoo / CNBC）。
11. **【选股】CRWV** · CoreWeave 债券收益率约 **15%**、Musk「Yikes」与私人信贷泡沫讨论；另有保险资金扩表 AI 基建稿；EDGAR **Form 144** 1 份（本窗）。
12. **【选股】CEG / OKLO** · Constellation 与既有反应堆购电/核电合作相关报道带动小型堆名评论；OKLO 另有约 **10 亿美元** 增发稀释讨论（Yahoo；OKLO Finnhub 本轮 429）。
13. **【选股】FNV** · EDGAR **6-K**（10/13 19:25 ET，AccNo `0001104659-26-115442`）。
14. **【关注】NOK** · 见持仓条（ECE→AURELIUS 后续）。
15. 其他选股（黄金组、电力/核能其余、能源 XOM/CVX/COP/MPC、银行 ZION/WAL、WMT/COST/LLY 等）本窗以宏观/评论稿为主，无集中新硬公告。

### SEC EDGAR（10/13 15:44 ET 起，67/67 读取成功）
- **MRK** **8-K** Item **5.02** · 10/13 16:36 ET · AccNo `0000310158-26-000237`（董事选举 Paul J. Diaz，11/1 生效）
- **FNV** **6-K** · 10/13 19:25 ET · AccNo `0001104659-26-115442`
- 例行：JPM **424B2** ×37 + **FWP** ×3；CRWV / COST Form **144**；NVDA 4/A；NBIS / OKLO Form 4；ETR Schedule 13G/A
- **持仓四标的本窗无 EDGAR 命中**

## 3. 盘中突发提示

- 持仓硬新闻：**SPCX/Starshield 对乌军终端限速**；**INTC Kiryat Gat 工厂爆炸致 3 人重伤**；NOK ECE 出售后续；**IBKR 10/15 盘后财报 + ETH 质押上线**。
- 宏观主线：**9 月 CPI 3.7%** + **COLA 3.6%**；**BofA 收入逊预期 + 约 12 亿监管罚金**；MS/BlackRock 偏强；ASML 好坏参半外溢芯片链。
- **Gateway 仍断开**：持仓仍为 10/10 快照；若已有成交，持仓段可能过时。Finnhub 尾部 7 标的 429，机器上线/配额恢复后可补。
- 下一档盘中新闻（约 22:34 HKT / 10:34 ET 起）会继续接这个窗口。

---
来源：Finnhub company-news（MacBook 钥匙串）、SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo Finance RSS、Google News RSS、WebSearch（BLS/AP/WSJ/Reuters/公司 IR）。只读，不下单，不含买卖建议。
